"""Captura automática dos prints do Desafio 2 (portal do Azure, ADF Studio, Cloud Shell e telas locais).

Adaptado do Desafio 1 (mesma máscara, mesmo perfil de navegador, mesmas travas).

Uso:
    tools/.venv/Scripts/python.exe tools/screenshots/capture.py              # 01 a 15
    tools/.venv/Scripts/python.exe tools/screenshots/capture.py --only 08,10  # refaz alguns
    tools/.venv/Scripts/python.exe tools/screenshots/capture.py --only 16     # depois da limpeza

Regras (ver tools/screenshots/README.md):
- O login é do usuário, na janela visível. O script nunca digita, lê ou grava senha, MFA, cookie ou token.
- O perfil do navegador fica FORA do repositório: %LOCALAPPDATA%\\dio-azure-playwright\\
- O navegador só olha. Cliques permitidos: expandir tags, fechar avisos, abrir abas/pastas/detalhes,
  "Validar tudo" do ADF Studio, o painel inicial do Cloud Shell e o "Executar" de um SELECT no editor de
  consultas. Nunca clica em upgrade/atualizar nem em publicar.
- Antes de cada screenshot: troca GUID/e-mail/tenant/IP público/UPN no DOM de todos os frames e cobre a conta.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import BrowserContext, Error as PwError, Page, sync_playwright

REPO = Path(__file__).resolve().parents[2]
IMAGES = REPO / "images"
ARM = REPO / "infra" / "arm"
PROFILE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "dio-azure-playwright"
VIEWPORT = {"width": 1600, "height": 900}
LOGIN_MSG = "Faça login na janela do navegador que abriu (use a conta pessoal, não a da UPE)"
LOGIN_HINT = ("Se aparecer a conta da UPE já selecionada, clique em 'Usar uma conta diferente' "
              "e entre com a conta pessoal (Outlook).")
SQLCMD = r"C:\Program Files\SqlCmd\sqlcmd.exe"

GUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
TENANT_RE = re.compile(r"[A-Za-z0-9-]+\.onmicrosoft\.com")


def log(msg: str) -> None:
    print(f"[prints] {msg}", flush=True)


# --------------------------------------------------------------------------- contexto (nomes e IDs)
def az(*args: str) -> str:
    exe = shutil.which("az") or shutil.which("az.cmd")
    if not exe:
        sys.exit("Azure CLI (az) não encontrado.")
    out = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if out.returncode != 0:
        raise RuntimeError(f"Falhou: az {' '.join(args[:3])}...")
    return out.stdout.strip()


def public_ip() -> str:
    try:
        return urllib.request.urlopen("https://api.ipify.org", timeout=10).read().decode().strip()
    except Exception:  # noqa: BLE001
        return ""


def load_context() -> dict:
    acc = json.loads(az("account", "show", "-o", "json"))
    if acc["name"] != "Azure subscription 1" or acc["state"] != "Enabled":
        sys.exit("Assinatura ativa não é a 'Azure subscription 1' habilitada.")
    p = json.loads((ARM / "azuredeploy.parameters.local.json").read_text(encoding="utf-8"))["parameters"]
    v = {k: x["value"] for k, x in p.items()}
    adf = v["factoryName"]
    ctx = {
        "sub": acc["id"], "tenant": acc["tenantId"], "email": acc["user"]["name"],  # só em memória
        "upn": v["sqlAdminLogin"], "ip": public_ip(),
        "adf": adf, "rg": "rg-" + adf.removeprefix("adf-"), "ir": v["integrationRuntimeName"],
        "st": v["storageAccountName"], "sql": v["sqlServerName"], "db": v["sqlDatabaseName"],
        "kv": v["keyVaultName"], "alert": v["alertName"],
    }
    ctx["rg_id"] = f"/subscriptions/{ctx['sub']}/resourceGroups/{ctx['rg']}"
    ctx["adf_id"] = f"{ctx['rg_id']}/providers/Microsoft.DataFactory/factories/{adf}"
    ctx["st_id"] = f"{ctx['rg_id']}/providers/Microsoft.Storage/storageAccounts/{ctx['st']}"
    ctx["db_id"] = f"{ctx['rg_id']}/providers/Microsoft.Sql/servers/{ctx['sql']}/databases/{ctx['db']}"
    local = ctx["email"].split("@")[0]
    # Termos extras a mascarar além das regex: tenant, UPN, parte local do e-mail, IP público
    extras = {ctx["tenant"], ctx["upn"], ctx["upn"].split("@")[0], ctx["upn"].split("#")[0], local, local.replace(".", ""), ctx["ip"]}
    ctx["extras"] = sorted((t for t in extras if t and len(t) >= 4), key=len, reverse=True)
    return ctx


# --------------------------------------------------------------------------- máscara
MASK_JS = r"""
([email, extras]) => {
  const guid = /[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}/g;
  const mail = /[A-Za-z0-9._%+#-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g;
  const tenant = /[A-Za-z0-9-]+\.onmicrosoft\.com/gi;
  const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const fix = s => {
    let t = s;
    // e-mail inteiro primeiro (senão a parte local vira **** e sobra "@dominio" sem casar com a regex)
    if (email) t = t.replace(new RegExp(esc(email), 'gi'), 'usuario@****');
    t = t.replace(tenant, '********.onmicrosoft.com').replace(mail, 'usuario@****');
    for (const x of extras) if (x) t = t.replace(new RegExp(esc(x), 'gi'), '****');
    t = t.replace(/\*{4}@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g, 'usuario@****')
         .replace(guid, 'xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx');
    return t;
  };
  let changed = 0;
  const walk = root => {
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = w.nextNode())) {
      const v = n.nodeValue;
      if (v && v.trim().length > 3) { const f = fix(v); if (f !== v) { n.nodeValue = f; changed++; } }
    }
    root.querySelectorAll && root.querySelectorAll('*').forEach(el => { if (el.shadowRoot) walk(el.shadowRoot); });
  };
  if (document.body) walk(document.body);
  document.querySelectorAll('input, textarea').forEach(i => {
    if (i.value) { const f = fix(i.value); if (f !== i.value) { i.value = f; changed++; } }
  });
  document.querySelectorAll('[title], [aria-label], [placeholder]').forEach(el => {
    for (const a of ['title', 'aria-label', 'placeholder']) {
      const v = el.getAttribute(a); if (v) { const f = fix(v); if (f !== v) el.setAttribute(a, f); }
    }
  });
  return changed;
}
"""

ACCOUNT_SELECTORS = [
    '[aria-label*="Account manager" i]', '[aria-label*="Gerenciador de contas" i]',
    '.fxs-avatarmenu-header', '.fxs-avatarmenu', '[data-testid*="account" i]',
    'button[aria-label*="conta" i]', 'button[aria-label*="account" i]',
]

OVERLAY_JS = r"""
(rects) => {
  document.querySelectorAll('.dio-mask-overlay').forEach(e => e.remove());
  for (const r of rects) {
    const d = document.createElement('div');
    d.className = 'dio-mask-overlay';
    Object.assign(d.style, {position: 'fixed', left: r.x + 'px', top: r.y + 'px', width: r.w + 'px',
      height: r.h + 'px', background: '#3b3a39', zIndex: 2147483647, color: '#f3f2f1',
      font: '12px Segoe UI, sans-serif', display: 'flex', alignItems: 'center', justifyContent: 'center'});
    d.textContent = 'conta ocultada';
    document.body.appendChild(d);
  }
}
"""


def apply_masks(page: Page, ctx: dict, top_band: int = 44) -> None:
    for frame in page.frames:
        try:
            frame.evaluate(MASK_JS, [ctx["email"], ctx["extras"]])
        except PwError:
            pass
    rects = [{"x": VIEWPORT["width"] - 380, "y": 0, "w": 380, "h": top_band}] if top_band else []
    for sel in ACCOUNT_SELECTORS:
        try:
            loc = page.locator(sel).first
            if loc.count() and loc.is_visible():
                b = loc.bounding_box()
                if b and b["y"] < 120:
                    rects.append({"x": b["x"] - 6, "y": max(0, b["y"] - 4), "w": b["width"] + 12, "h": b["height"] + 8})
        except PwError:
            pass
    page.evaluate(OVERLAY_JS, rects)


# --------------------------------------------------------------------------- espera e cliques
SPINNERS = (".fxs-progress, .fxs-blade-progress, .fxs-part-progress, .azc-progress, [role='progressbar'], "
            ".msportalfx-shimmer, .fxs-blade-loading-status, .ms-Shimmer-container, .ms-Spinner")


def settle(page: Page, extra: float = 4.0, timeout: float = 60.0) -> None:
    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except PwError:
        pass
    end, quiet = time.time() + timeout, 0
    while time.time() < end and quiet < 3:
        busy = 0
        for f in page.frames:
            try:
                busy += f.locator(SPINNERS).filter(visible=True).count()
            except PwError:
                pass
        quiet = quiet + 1 if busy == 0 else 0
        time.sleep(1)
    time.sleep(extra)


# Nunca clicar em upgrade (na avaliação gratuita, "Atualizar" no topo do portal é o upgrade para Pay-As-You-Go)
# nem em publicar (o factory já está no modo live; publicar não é papel dos prints).
FORBIDDEN_CLICK = re.compile(r"(atualizar|upgrade|paga-pelo-uso|pay-as-you-go|publicar|publish|excluir|delete)", re.I)


def safe_click(loc, force: bool = False) -> bool:
    try:
        label = " ".join(filter(None, [loc.inner_text(timeout=2000), loc.get_attribute("aria-label") or ""]))
    except PwError:
        label = ""
    if FORBIDDEN_CLICK.search(label):
        log(f"Clique recusado (proibido): {label[:60]!r}")
        return False
    loc.click(timeout=4000, force=force)
    return True


def dismiss_popups(page: Page) -> None:
    for _ in range(2):
        page.keyboard.press("Escape")
        time.sleep(0.4)
    for txt in ["Fechar", "Close", "Ignorar", "Dismiss", "Agora não", "Not now", "Talvez mais tarde", "Maybe later", "Got it", "Entendi"]:
        for f in page.frames:
            try:
                b = f.get_by_role("button", name=txt, exact=True)
                if b.count() and b.first.is_visible():
                    safe_click(b.first)
            except PwError:
                pass


def visible_text(page: Page, pattern: str) -> bool:
    for f in page.frames:
        try:
            loc = f.get_by_text(re.compile(pattern, re.I))
            if any(loc.nth(i).is_visible() for i in range(min(loc.count(), 10))):
                return True
        except PwError:
            pass
    return False


def wait_text(page: Page, pattern: str, timeout: float = 60.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        if visible_text(page, pattern):
            return
        time.sleep(1)
    raise RuntimeError(f"texto esperado não apareceu: {pattern}")


def wait_label(page: Page, name: str, timeout: float = 90.0) -> None:
    """Canvas do ADF Studio: o nome das atividades fica só em aria-label (nós ocultos), não como texto."""
    end = time.time() + timeout
    while time.time() < end:
        for f in page.frames:
            try:
                if f.locator(f"[aria-label='{name}']").count():
                    return
            except PwError:
                pass
        time.sleep(1)
    raise RuntimeError(f"atividade {name} não apareceu no canvas")


def click_text(page: Page, pattern: str, timeout: float = 10.0, exact_role: str | None = None, dbl: bool = False) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        for f in page.frames:
            try:
                loc = f.get_by_role(exact_role, name=re.compile(pattern, re.I)) if exact_role else f.get_by_text(re.compile(pattern, re.I))
                for i in range(min(loc.count(), 10)):
                    el = loc.nth(i)
                    if el.is_visible():
                        if dbl:
                            el.dblclick(timeout=4000)
                            return True
                        return safe_click(el)
            except PwError:
                pass
        time.sleep(0.5)
    return False


def wait_login(page: Page, timeout_s: int) -> None:
    page.goto("https://portal.azure.com/", wait_until="domcontentloaded")
    end, last = time.time() + timeout_s, 0.0
    while time.time() < end:
        try:
            ready = page.locator(".fxs-topbar, .fxs-portal-main, [role='banner'], input[aria-label*='Pesquisar' i], input[aria-label*='Search' i]")
            if page.url.startswith("https://portal.azure.com") and ready.count() and ready.first.is_visible():
                time.sleep(4)
                if page.url.startswith("https://portal.azure.com"):
                    log("Portal carregado (sessão ativa).")
                    return
        except PwError:
            pass
        if time.time() - last > 30:
            log(LOGIN_MSG)
            log(LOGIN_HINT)
            last = time.time()
        time.sleep(2)
    sys.exit("Tempo de login esgotado.")


# --------------------------------------------------------------------------- URLs
def portal(path: str) -> str:
    return f"https://portal.azure.com/#@/resource{path}"


def adf_studio(ctx: dict, route: str) -> str:
    sep = "&" if "?" in route else "?"
    return f"https://adf.azure.com/en/{route}{sep}factory={urllib.parse.quote(ctx['adf_id'], safe='')}"


def expand_tags(page: Page) -> None:
    """Clica em 'Mostrar mais (n)' das tags e confere se `expira-em` ficou visível."""
    for attempt in range(3):
        if visible_text(page, r"expira-em"):
            return
        for f, pat in [(f, pat) for f in page.frames for pat in [r"^\s*Mostrar mais", r"^\s*Ver mais", r"^\s*Show more", r"^\s*See more"]]:
            try:
                loc = f.get_by_text(re.compile(pat, re.I))
                n = loc.count()
            except PwError:
                continue
            for i in range(n):
                el = loc.nth(i)
                try:
                    if el.is_visible():
                        el.scroll_into_view_if_needed(timeout=2000)
                        el.click(timeout=3000, force=attempt > 0)
                        time.sleep(2)
                        if visible_text(page, r"expira-em"):
                            return
                except PwError:
                    pass
    raise RuntimeError("tags não expandiram: expira-em não ficou visível")


def shot(page: Page, ctx: dict, name: str, band: int = 44) -> Path:
    apply_masks(page, ctx, band)
    time.sleep(0.6)
    apply_masks(page, ctx, band)  # segunda passada: o portal re-renderiza alguns textos
    out = IMAGES / name
    page.screenshot(path=str(out), full_page=False)
    log(f"Capturado: images/{name}")
    return out


def capture(page: Page, ctx: dict, url: str, name: str, expect: str | None = None, after=None,
            extra: float = 4.0, band: int = 44) -> Path:
    page.goto(url, wait_until="domcontentloaded")
    settle(page, extra)
    dismiss_popups(page)
    if expect:
        wait_text(page, expect, 90)
    if after:
        after(page)
        settle(page, 2.0)
    return shot(page, ctx, name, band)


# --------------------------------------------------------------------------- ADF Studio
def adf_manage(page: Page, ctx: dict, route: str, menu: str, expect: str, name: str) -> Path:
    """Gerenciar > Integration runtimes | Linked services. Rota direta; se não abrir, clica no menu."""
    page.goto(adf_studio(ctx, f"management/{route}"), wait_until="domcontentloaded")
    settle(page, 8)
    dismiss_popups(page)
    if not visible_text(page, expect):
        page.goto(adf_studio(ctx, "home"), wait_until="domcontentloaded")
        settle(page, 8)
        page.locator("[aria-label='Manage'], [aria-label='Gerenciar']").first.click(timeout=5000)
        settle(page, 4)
        page.get_by_text(menu, exact=True).first.click(timeout=5000)
        settle(page, 6)
    wait_text(page, expect, 60)
    return shot(page, ctx, name, 48)


def adf_dataset(page: Page, ctx: dict) -> Path:
    def show_params(p: Page) -> None:
        click_text(p, r"^Parameters$", 10)
    return capture(page, ctx, adf_studio(ctx, "authoring/dataset/ds_lake_delimitado"), "05-datasets.png",
                   expect=r"ds_lake_delimitado", after=show_params, extra=8, band=48)


def adf_pipeline(page: Page, ctx: dict, pipe: str, atividade: str, name: str) -> Path:
    page.goto(adf_studio(ctx, f"authoring/pipeline/{pipe}"), wait_until="domcontentloaded")
    settle(page, 8)
    dismiss_popups(page)
    wait_label(page, atividade)
    for lbl in [r"Zoom to fit", r"Fit to screen", r"Ajustar"]:  # "Zoom to fit" do canvas, se existir
        try:
            b = page.get_by_role("button", name=re.compile(lbl, re.I))
            if b.count() and b.first.is_visible():
                safe_click(b.first)
                break
        except PwError:
            pass
    settle(page, 2)
    return shot(page, ctx, name, 48)


def adf_validate_all(page: Page, ctx: dict) -> Path:
    page.goto(adf_studio(ctx, "authoring/pipeline/pl_master"), wait_until="domcontentloaded")
    settle(page, 8)
    dismiss_popups(page)
    wait_label(page, "if_contagens_divergentes")
    if not (click_text(page, r"^\s*(Validate all|Validar tudo)\s*$", 15, exact_role="button") or click_text(page, r"^\s*(Validate all|Validar tudo)\s*$", 10)):
        raise RuntimeError("botão Validate all não encontrado")
    settle(page, 6)
    wait_text(page, r"(validated|no errors|validado|nenhum erro)", 60)
    return shot(page, ctx, "08-validar-tudo.png", 48)


def raw_child_run_id(ctx: dict) -> str:
    """runId do pl_onprem_para_raw disparado pelo pl_master da carga completa (consulta ao Monitor)."""
    q = json.loads(az("datafactory", "pipeline-run", "query-by-factory", "-g", ctx["rg"], "--factory-name", ctx["adf"],
                      "--last-updated-after", "2026-11-01T00:00:00Z", "--last-updated-before", "2027-01-01T00:00:00Z", "-o", "json"))
    master = [r for r in q["value"] if r["pipelineName"] == "pl_master" and r["status"] == "Succeeded"]
    filhos = [r for r in q["value"] if r["pipelineName"] == "pl_onprem_para_raw" and r.get("invokedBy", {}).get("invokedByType") == "PipelineActivity"
              and r["status"] == "Succeeded"]
    if master and filhos:
        return filhos[0]["runId"]
    raise RuntimeError("execução filha da carga completa não encontrada")


def adf_copy_details(page: Page, ctx: dict, tabela: str = "MovimentosEstoque") -> Path:
    rid = raw_child_run_id(ctx)
    page.goto(adf_studio(ctx, f"monitoring/pipelineruns/{rid}"), wait_until="domcontentloaded")
    settle(page, 10)
    dismiss_popups(page)
    nomes = page.get_by_text("cp_sql_para_raw", exact=True)
    end = time.time() + 60
    while time.time() < end and nomes.count() < 4:
        time.sleep(2)
    alvo = None
    for i in range(nomes.count()):
        linha = nomes.nth(i).locator("xpath=ancestor::*[contains(., 'cp_sql_para_raw')][.//*[contains(text(), '%s')]][1]" % tabela)
        if linha.count() and linha.first.inner_text(timeout=3000).count("cp_sql_para_raw") == 1:
            alvo = nomes.nth(i)
            break
    alvo = alvo or nomes.first
    alvo.scroll_into_view_if_needed(timeout=5000)
    campo = alvo.locator("xpath=ancestor::div[contains(@class,'hover-button-field')][1]")
    campo.hover()
    time.sleep(1)
    campo.locator("[aria-label='Details']").first.click(timeout=5000)
    settle(page, 4)
    wait_text(page, r"(Throughput|Rows read|Data read)", 40)
    return shot(page, ctx, "10-detalhe-copy.png", 48)


# --------------------------------------------------------------------------- Storage (lake)
def lake_folder(page: Page, ctx: dict, container: str, path_parts: list[str], expect_file: str, name: str) -> Path:
    """Navegador de armazenamento do portal: contêiner > pastas, por cliques (só abre pastas)."""
    page.goto(portal(f"{ctx['st_id']}/storagebrowser"), wait_until="domcontentloaded")
    settle(page, 8)
    dismiss_popups(page)
    for pat in [r"^(Blob containers|Contêineres de blob|Contêineres)$"]:
        click_text(page, pat, 20)
        settle(page, 4)
    for part in [container, *path_parts]:
        if not click_text(page, rf"^\s*{re.escape(part)}/?\s*$", 30, dbl=False):
            raise RuntimeError(f"pasta {part} não encontrada")
        settle(page, 4)
    wait_text(page, expect_file, 40)
    return shot(page, ctx, name)


# --------------------------------------------------------------------------- Azure SQL (editor de consultas)
QUERY_LOG = ("SELECT IdLog, Camada, Tabela, LinhasLidas, LinhasGravadas, DuracaoSeg, ParallelCopies, FilaSeg, Status, LEFT(Mensagem, 60) AS Mensagem "
             "FROM etl.LogExecucao ORDER BY IdLog;")


def sql_query_editor(page: Page, ctx: dict) -> Path:
    """Abre o editor de consultas com uma regra de firewall TEMPORÁRIA para este IP, roda um SELECT e remove a regra."""
    regra = "temp-prints-editor"
    az("sql", "server", "firewall-rule", "create", "-g", ctx["rg"], "-s", ctx["sql"], "-n", regra,
       "--start-ip-address", ctx["ip"], "--end-ip-address", ctx["ip"], "-o", "none")
    try:
        # A base gratuita pausa sozinha após 15 min sem uso: acorda com um SELECT 1 (Entra via az CLI) antes do portal
        for _ in range(6):
            r = subprocess.run([SQLCMD, "-S", f"tcp:{ctx['sql']}.database.windows.net,1433", "-d", ctx["db"],
                                "--authentication-method", "ActiveDirectoryAzCli", "-Q", "SELECT 1", "-b"], capture_output=True)
            if r.returncode == 0:
                break
            log("Banco retomando da pausa automática; nova tentativa em 20 s")
            time.sleep(20)
        page.goto(portal(f"{ctx['db_id']}/queryEditor"), wait_until="domcontentloaded")
        settle(page, 10)
        dismiss_popups(page)
        # Entra-only: "Conectar-se como <conta>" (o nome é mascarado no print)
        for _ in range(4):
            if visible_text(page, r"^\s*(Nova consulta|New query)\s*$"):
                break
            click_text(page, r"^(Conectar-se como|Connect as|Continuar como|Continue as)", 20)
            settle(page, 12)
        if not click_text(page, r"^\s*(Nova consulta|New query)\s*$", 20, exact_role="button"):
            raise RuntimeError("botão Nova consulta não apareceu")
        settle(page, 6)
        ed = None
        end = time.time() + 40
        while ed is None and time.time() < end:
            for f in page.frames:
                try:
                    m = f.locator(".monaco-editor .view-lines, .monaco-editor textarea, .cm-content, textarea, [role='textbox']")
                    for k in range(m.count()):
                        if m.nth(k).is_visible():
                            ed = m.nth(k)
                            break
                except PwError:
                    pass
                if ed is not None:
                    break
            time.sleep(1)
        if ed is None:
            raise RuntimeError("editor de consultas não apareceu")
        ed.click()
        time.sleep(1)
        page.keyboard.press("Control+A")
        page.keyboard.type(QUERY_LOG, delay=5)
        if not click_text(page, r"^\s*(Executar|Run)\s*$", 10, exact_role="button"):
            page.keyboard.press("Control+Enter")
        settle(page, 6)
        wait_text(page, r"^\s*(Sucesso|Divergente|Falha)\s*$", 90)  # valores da coluna Status na grade de resultado
        return shot(page, ctx, "13-azure-sql-log.png")
    finally:
        az("sql", "server", "firewall-rule", "delete", "-g", ctx["rg"], "-s", ctx["sql"], "-n", regra, "-o", "none")
        log("Regra de firewall temporária do editor removida.")


# --------------------------------------------------------------------------- telas locais (render da saída real)
def render_terminal(page: Page, ctx: dict, title: str, cmds: list[tuple[str, list[str]]], name: str, width: int = 120) -> Path:
    from rich.console import Console
    from rich.text import Text

    console = Console(record=True, width=width, force_terminal=True)
    for shown, argv in cmds:
        console.print(Text("PS> " + shown, style="bold green"))
        r = subprocess.run(argv, cwd=REPO, capture_output=True)
        try:
            raw = r.stdout.decode("utf-8")
        except UnicodeDecodeError:  # az/powershell no Windows podem sair na página de código do console
            raw = r.stdout.decode("cp1252", errors="replace")
        console.print(Text.from_ansi(raw.rstrip()))
        console.print()
    svg = IMAGES / f"_{name}.svg"
    console.save_svg(str(svg), title=title)
    page.goto(svg.as_uri())
    time.sleep(1)
    page.evaluate(MASK_JS, [ctx["email"], ctx["extras"]])
    out = IMAGES / name
    page.locator("svg").first.screenshot(path=str(out))
    svg.unlink(missing_ok=True)
    log(f"Capturado: images/{name} (render da saída local)")
    return out


def sql_onprem(page: Page, ctx: dict) -> Path:
    q = ("SET NOCOUNT ON; SELECT t.name AS tabela, SUM(p.rows) AS linhas, MAX(c.colunas) AS colunas "
         "FROM sys.tables t JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0,1) "
         "CROSS APPLY (SELECT COUNT(*) AS colunas FROM sys.columns c WHERE c.object_id = t.object_id) c "
         "GROUP BY t.name ORDER BY t.name; "
         "SELECT TOP 5 IdMovimento, DataMovimento, IdMaterial, TipoMovimento, Quantidade, CentroCusto FROM dbo.MovimentosEstoque ORDER BY IdMovimento;")
    return render_terminal(page, ctx, "SQL Server 2022 Express local (on-premises) - banco ERP_Almoxarifado", [
        ("sqlcmd -S localhost,1433 -E -Q \"SELECT @@VERSION\"", [SQLCMD, "-S", "localhost,1433", "-E", "-C", "-W", "-h", "-1", "-Q", "SET NOCOUNT ON; SELECT REPLACE(LEFT(@@VERSION, 60), CHAR(10), ' ')"]),
        ("sqlcmd -S localhost,1433 -E -d ERP_Almoxarifado -Q \"<tabelas, linhas e amostra de dbo.MovimentosEstoque>\"",
         [SQLCMD, "-S", "localhost,1433", "-E", "-C", "-d", "ERP_Almoxarifado", "-W", "-Q", q]),
    ], "14-sql-onprem.png")


def ir_local(page: Page, ctx: dict) -> Path:
    ps = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; $s = Get-Service DIAHostService; "
          "\"Serviço local: $($s.DisplayName) [$($s.Name)] = $($s.Status) ($($s.StartType))\"; "
          "\"Versão instalada: \" + (Get-ItemProperty 'C:\\Program Files\\Microsoft Integration Runtime\\5.0\\Shared\\diahost.exe').VersionInfo.ProductVersion")
    st = ["az", "datafactory", "integration-runtime", "get-status", "-g", ctx["rg"], "--factory-name", ctx["adf"], "-n", ctx["ir"],
          "--query", "{estado:properties.state, versao:properties.version, no:properties.nodes[0].nodeName, statusNo:properties.nodes[0].status, "
                     "ultimoContato:properties.nodes[0].lastConnectTime, maxJobs:properties.nodes[0].maxConcurrentJobs}", "-o", "table"]
    azexe = shutil.which("az") or shutil.which("az.cmd")
    st[0] = azexe
    return render_terminal(page, ctx, "Self-hosted IR neste PC: serviço local e status visto pelo Data Factory", [
        ("Get-Service DIAHostService  (serviço do Integration Runtime nesta máquina)", ["powershell", "-NoProfile", "-Command", ps]),
        (f"az datafactory integration-runtime get-status -n {ctx['ir']} ...", st),
    ], "03-ir-local.png", width=110)


# --------------------------------------------------------------------------- Cloud Shell
def term_text(page: Page) -> str:
    txt = ""
    for f in page.frames:
        try:
            if f.locator(".xterm-rows").count():
                txt += f.locator(".xterm-rows").first.inner_text()
        except PwError:
            pass
    return txt


def select_subscription(page: Page) -> None:
    for f in page.frames:
        try:
            dd = f.locator('[role="combobox"][aria-label*="Assinatura" i], [role="combobox"][aria-label*="Subscription" i]')
            if dd.count() and dd.first.is_visible():
                dd.first.click(timeout=3000)
                time.sleep(1.5)
                opt = f.get_by_role("option", name=re.compile("Azure subscription 1"))
                if not opt.count():
                    opt = f.get_by_text("Azure subscription 1", exact=True)
                opt.first.click(timeout=3000)
                time.sleep(1)
                return
        except PwError:
            pass
    raise RuntimeError("não consegui selecionar a assinatura no Cloud Shell")


def click_button(page: Page, name_pattern: str, timeout: float = 10.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        for f in page.frames:
            try:
                b = f.get_by_role("button", name=re.compile(name_pattern, re.I))
                if b.count() and b.first.is_visible() and b.first.is_enabled():
                    if safe_click(b.first):
                        return
            except PwError:
                pass
        time.sleep(0.5)
    raise RuntimeError(f"botão {name_pattern} não ficou disponível")


def type_cmd(page: Page, cmd: str, marker: str | None, wait_s: float) -> None:
    page.keyboard.type(cmd, delay=15)
    page.keyboard.press("Enter")
    end = time.time() + wait_s
    while time.time() < end:
        if marker and term_text(page).count(marker) >= 2:
            break
        time.sleep(1)
    time.sleep(1.5)


def capture_cloudshell(page: Page, ctx: dict) -> Path | None:
    page.goto("https://shell.azure.com/", wait_until="domcontentloaded")
    settle(page, 3.0)
    click_text(page, r"^\s*Bash\s*$", 15)
    time.sleep(3)
    if click_text(page, r"(No storage account required|Não é necessária uma conta de armazenamento|não requer.*armazenamento)", 20):
        time.sleep(1)
        select_subscription(page)
        click_button(page, r"^(Apply|Aplicar)$", 15)
    term_frame = None
    end = time.time() + 180
    while time.time() < end and term_frame is None:
        for f in page.frames:
            try:
                if f.locator(".xterm").count() and f.locator(".xterm").first.is_visible():
                    term_frame = f
                    break
            except PwError:
                pass
        time.sleep(2)
    if term_frame is None:
        raise RuntimeError("terminal do Cloud Shell não apareceu; nada foi digitado")
    end = time.time() + 120
    while time.time() < end and not re.search(r"(\$\s*$|PS /)", term_text(page).strip() + " ", re.M):
        time.sleep(2)
    term_frame.locator(".xterm").first.click()
    if "PS /" in term_text(page):
        type_cmd(page, "bash", None, 5)
    type_cmd(page, "export PS1='$ '; clear", None, 3)
    type_cmd(page, "git clone -q https://github.com/gorc-supply/dio-azure-databricks-02-adf-redundancia.git && cd dio-azure-databricks-02-adf-redundancia && echo CLONE_OK", "CLONE_OK", 60)
    type_cmd(page, "bash scripts/cloudshell/01_setup.sh 2>&1 | grep -vE 'Evidência salva|Registered$' | tail -16; echo SETUP_FIM", "SETUP_FIM", 240)
    type_cmd(page, f"az datafactory integration-runtime get-status -g {ctx['rg']} --factory-name {ctx['adf']} -n {ctx['ir']} --query '{{ir:name, estado:properties.state}}' -o table; echo IR_FIM", "IR_FIM", 60)
    return shot(page, ctx, "15-cloud-shell.png", band=48)


# --------------------------------------------------------------------------- main
def build_plan(ctx: dict) -> dict:
    return {
        "01": lambda p: capture(p, ctx, portal(f"{ctx['rg_id']}/overview"), "01-grupo-recursos-tags.png", expect=ctx["adf"], after=expand_tags, extra=6),
        "02": lambda p: adf_manage(p, ctx, "integrationruntimes", "Integration runtimes", ctx["ir"], "02-ir-self-hosted.png"),
        "03": lambda p: ir_local(p, ctx),
        "04": lambda p: adf_manage(p, ctx, "datalinkedservices", "Linked services", "ls_sqlserver_onprem_erp", "04-linked-services.png"),
        "05": lambda p: adf_dataset(p, ctx),
        "06": lambda p: adf_pipeline(p, ctx, "pl_onprem_para_raw", "fe_tabelas", "06-pipeline-onprem-raw.png"),
        "07": lambda p: adf_pipeline(p, ctx, "pl_master", "if_contagens_divergentes", "07-pipeline-master.png"),
        "08": lambda p: adf_validate_all(p, ctx),
        "09": lambda p: capture(p, ctx, adf_studio(ctx, "monitoring/pipelineruns"), "09-monitor-execucoes.png", expect=r"pl_master", extra=10, band=48),
        "10": lambda p: adf_copy_details(p, ctx),
        "11": lambda p: lake_folder(p, ctx, "raw", ["erp_almoxarifado", "MovimentosEstoque", "ano=2026", "mes=11", "dia=30"], r"MovimentosEstoque_.*\.txt", "11-datalake-raw.png"),
        "12": lambda p: lake_folder(p, ctx, "bronze", ["erp_almoxarifado", "movimentos_estoque"], r"movimentos_estoque\.txt", "12-datalake-bronze.png"),
        "13": lambda p: sql_query_editor(p, ctx),
        "14": lambda p: sql_onprem(p, ctx),
        "15": lambda p: capture_cloudshell(p, ctx),
        "16": lambda p: capture(p, ctx, "https://portal.azure.com/#browse/resourcegroups", "16-limpeza.png", extra=8),
        "16b": lambda p: capture(p, ctx, portal(f"/subscriptions/{ctx['sub']}/budgets"), "16b-budget-assinatura.png", expect=r"budget-dio-dbx-sub-glb-000", extra=8),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="lista separada por vírgula, ex.: 05,06 ou 16,16b")
    ap.add_argument("--login-timeout", type=int, default=900)
    ap.add_argument("--browser", choices=["chromium", "msedge"], default="chromium")
    args = ap.parse_args()

    ctx = load_context()
    plan = build_plan(ctx)
    keys = args.only.split(",") if args.only else [f"{i:02d}" for i in range(1, 16)]
    IMAGES.mkdir(exist_ok=True)
    PROFILE.mkdir(parents=True, exist_ok=True)
    results: dict[str, str] = {}

    with sync_playwright() as pw:
        kw = dict(headless=False, locale="pt-BR", viewport=VIEWPORT, no_viewport=False)
        prof = PROFILE / args.browser
        prof.mkdir(parents=True, exist_ok=True)
        if args.browser == "msedge":
            browser: BrowserContext = pw.chromium.launch_persistent_context(str(prof), channel="msedge", **kw)
        else:
            browser = pw.chromium.launch_persistent_context(str(prof), **kw)
        page = browser.pages[0] if browser.pages else browser.new_page()
        wait_login(page, args.login_timeout)
        for k in keys:
            for attempt in range(1, 4):
                try:
                    plan[k](page)
                    results[k] = "capturado" if attempt == 1 else f"capturado na tentativa {attempt}"
                    break
                except Exception as e:  # noqa: BLE001 - registra e tenta de novo
                    log(f"Print {k} falhou (tentativa {attempt}/3): {type(e).__name__}: {str(e)[:160]}")
                    results[k] = "falhou"
        browser.close()

    res_file = Path(__file__).parent / "_ultimo-resultado.json"
    old = json.loads(res_file.read_text(encoding="utf-8")) if res_file.exists() else {}
    old.update(results)
    res_file.write_text(json.dumps(old, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"Resultado: {results}")
    return 0 if all(v != "falhou" for v in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
