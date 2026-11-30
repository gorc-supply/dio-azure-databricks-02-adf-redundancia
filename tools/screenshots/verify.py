"""Segunda checagem dos prints: otimiza com Pillow e roda OCR (Tesseract) procurando dados sensíveis.

Uso: tools/screenshots/.venv/Scripts/python.exe tools/screenshots/verify.py [--only 13]

Procura GUID, e-mail, *.onmicrosoft.com e, em memória, o e-mail, o tenant e a parte local do e-mail da
conta logada (lidos com `az account show`). Nunca imprime nem grava o dado encontrado: só o tipo do achado.
A conferência visual de cada PNG continua obrigatória; o OCR é a segunda camada.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import capture as c  # noqa: E402

TESSERACT = shutil.which("tesseract") or r"C:\Program Files\Tesseract-OCR\tesseract.exe"
MAX_BYTES = 500 * 1024


def optimize(png: Path) -> tuple[int, int]:
    before = png.stat().st_size
    img = Image.open(png)
    img.load()
    img.save(png, optimize=True)
    if png.stat().st_size > MAX_BYTES:  # paleta de 256 cores mantém o texto legível
        img.convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT).save(png, optimize=True)
    return before, png.stat().st_size


def ocr(png: Path) -> str:
    # Amplia 2x para o Tesseract ler melhor fonte pequena do portal
    big = png.with_suffix(".ocr.png")
    img = Image.open(png)
    img.resize((img.width * 2, img.height * 2)).save(big)
    try:
        out = subprocess.run([TESSERACT, str(big), "-", "-l", "por+eng"], capture_output=True)
        return out.stdout.decode("utf-8", errors="replace")
    finally:
        big.unlink(missing_ok=True)


def findings(text: str, ctx: dict) -> list[str]:
    hits = []
    if c.GUID_RE.search(text):
        hits.append("GUID")
    if c.EMAIL_RE.search(text):
        hits.append("e-mail")
    # O marcador mascarado "********.onmicrosoft.com" é esperado; só conta domínio com nome visível
    if re.search(r"[A-Za-z0-9-]*[A-Za-z0-9]\.onmicrosoft\.com", text.replace("********.onmicrosoft.com", "")):
        hits.append("tenant")
    low = text.lower()
    for label, term in [("e-mail da conta", ctx["email"]), ("tenant id", ctx["tenant"])] + [("parte local do e-mail", x) for x in ctx["extras"]]:
        if term and term.lower() in low:
            hits.append(label)
    return sorted(set(hits))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    args = ap.parse_args()
    ctx = c.load_context()
    pngs = sorted(c.IMAGES.glob("[0-9][0-9]*-*.png"))
    if args.only:
        keys = args.only.split(",")
        pngs = [p for p in pngs if p.name.split("-")[0] in keys]
    ok = True
    rows = []
    for png in pngs:
        before, after = optimize(png)
        hits = findings(ocr(png), ctx)
        ok &= not hits
        status = "OK" if not hits else "VAZAMENTO: " + ", ".join(hits)
        rows.append((png.name, before, after, status))
        print(f"{png.name:32s} {before/1024:6.0f} KB -> {after/1024:6.0f} KB  OCR: {status}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
