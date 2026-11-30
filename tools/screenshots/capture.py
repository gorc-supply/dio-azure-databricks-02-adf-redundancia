"""Captura automática dos prints do Desafio 1 (portal do Azure, ADF Studio e Cloud Shell).

Uso:
    tools/screenshots/.venv/Scripts/python.exe tools/screenshots/capture.py            # todos (01-12)
    tools/screenshots/.venv/Scripts/python.exe tools/screenshots/capture.py --only 05   # refaz um
    tools/screenshots/.venv/Scripts/python.exe tools/screenshots/capture.py --only 13   # depois da limpeza

Regras (ver tools/screenshots/README.md):
- O login é do usuário, na janela visível. O script nunca digita, lê ou grava senha, MFA, cookie ou token.
- O perfil do navegador fica FORA do repositório: %LOCALAPPDATA%\\dio-azure-playwright\\
- O navegador só olha: nada é criado, alterado ou apagado pelo portal.
- Antes de cada screenshot: troca GUID/e-mail/tenant no DOM de todos os frames e cobre a área da conta.
- O e-mail da conta é lido com `az account show` e fica só em memória.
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
        sys.exit(f"Falhou: az {' '.join(args)}")
    return out.stdout.strip()


def load_context() -> dict:
    acc = json.loads(az("account", "show", "-o", "json"))
    if acc["name"] != "Azure subscription 1" or acc["state"] != "Enabled":
        sys.exit("Assinatura ativa não é a 'Azure subscription 1' habilitada.")
    mon = json.loads((ARM / "monitoring.parameters.local.json").read_text(encoding="utf-8"))["parameters"]
    adf = mon["factoryName"]["value"]
    ctx = {
        "sub": acc["id"],
        "tenant": acc["tenantId"],
        "email": acc["user"]["name"],  # só em memória
        "adf": adf,
        "rg": "rg-" + adf.removeprefix("adf-"),
        "pipeline": "pl_demo_wait",
        "alert": mon["alertName"]["value"],
        "dash": mon["dashboardName"]["value"],
    }
    ctx["rg_id"] = f"/subscriptions/{ctx['sub']}/resourceGroups/{ctx['rg']}"
    ctx["adf_id"] = f"{ctx['rg_id']}/providers/Microsoft.DataFactory/factories/{adf}"
    local = ctx["email"].split("@")[0]
    # Termos extras a mascarar além das regex: tenant, parte local do e-mail (aparece em prompts/diretórios)
    ctx["extras"] = [t for t in {ctx["tenant"], local, local.replace(".", "")} if len(t) >= 4]
    return ctx


# --------------------------------------------------------------------------- máscara
MASK_JS = r"""
([email, extras]) => {
  const guid = /[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}/g;
  const mail = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g;
  const tenant = /[A-Za-z0-9-]+\.onmicrosoft\.com/gi;
  const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const fix = s => {
    let t = s;
    if (email) t = t.replace(new RegExp(esc(email), 'gi'), 'usuario@****');
    t = t.replace(tenant, '********.onmicrosoft.com').replace(mail, 'usuario@****')
         .replace(guid, 'xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx');
    for (const x of extras) if (x) t = t.replace(new RegExp(esc(x), 'gi'), '****');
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
    rects = [{"x": VIEWPORT["width"] - 380, "y": 0, "w": 380, "h": top_band}]  # região fixa (fallback)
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


# --------------------------------------------------------------------------- espera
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


def dismiss_popups(page: Page) -> None:
    for _ in range(2):
        page.keyboard.press("Escape")
        time.sleep(0.4)
    for txt in ["Fechar", "Close", "Ignorar", "Dismiss", "Agora não", "Not now", "Talvez mais tarde", "Maybe later"]:
        for f in page.frames:
            try:
                b = f.get_by_role("button", name=txt, exact=True)
                if b.count() and b.first.is_visible():
                    safe_click(b.first)
            except PwError:
                pass


def wait_login(page: Page, timeout_s: int) -> None:
    page.goto("https://portal.azure.com/", wait_until="domcontentloaded")
    end, last = time.time() + timeout_s, 0.0
    while time.time() < end:
        try:
            ready = page.locator(".fxs-topbar, .fxs-portal-main, [role='banner'], input[aria-label*='Pesquisar' i], input[aria-label*='Search' i]")
            if page.url.startswith("https://portal.azure.com") and ready.count() and ready.first.is_visible():
                time.sleep(4)  # confirma: o portal às vezes pisca antes de redirecionar para o login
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
    sys.exit("Tempo de login esgotado (10 min).")


# --------------------------------------------------------------------------- prints
def portal(ctx: dict, path: str) -> str:
    return f"https://portal.azure.com/#@/resource{path}"


def metrics_url(ctx: dict) -> str:
    rid = ctx["adf_id"]
    chart = {"v2charts": [{"metrics": [
        {"resourceMetadata": {"id": rid}, "name": "PipelineSucceededRuns", "aggregationType": 1,
         "namespace": "microsoft.datafactory/factories", "metricVisualization": {"displayName": "Succeeded pipeline runs metrics"}},
        {"resourceMetadata": {"id": rid}, "name": "PipelineFailedRuns", "aggregationType": 1,
         "namespace": "microsoft.datafactory/factories", "metricVisualization": {"displayName": "Failed pipeline runs metrics"}},
    ], "title": "Execuções de pipeline (sucesso x falha)", "titleKind": 2, "visualization": {"chartType": 1}}]}
    timectx = {"relative": {"duration": 86400000}, "showUTCTime": False, "grain": 1}
    q = lambda o: urllib.parse.quote(json.dumps(o, separators=(",", ":")), safe="")
    return ("https://portal.azure.com/#view/Microsoft_Azure_MonitoringMetrics/Metrics.ReactView/Referer/MetricsExplorer"
            f"/ResourceId/{urllib.parse.quote(rid, safe='')}/TimeContext/{q(timectx)}/ChartDefinition/{q(chart)}")


def adf_studio(ctx: dict, route: str) -> str:
    return f"https://adf.azure.com/en/{route}?factory={urllib.parse.quote(ctx['adf_id'], safe='')}"


def expand_tags(page: Page) -> None:
    """Clica em 'Mostrar mais (n)' das tags e confere se `expira-em` ficou visível."""
    # O bloco de tags fica dentro de um iframe React do portal: procurar em todos os frames.
    def visible_expira() -> bool:
        for f in page.frames:
            try:
                loc = f.get_by_text(re.compile(r"expira-em"))
                if any(loc.nth(i).is_visible() for i in range(loc.count())):
                    return True
            except PwError:
                pass
        return False

    for attempt in range(3):
        if visible_expira():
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
                        if visible_expira():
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


def capture_simple(page: Page, ctx: dict, url: str, name: str, after=None, extra: float = 4.0, band: int = 44) -> Path:
    page.goto(url, wait_until="domcontentloaded")
    settle(page, extra)
    dismiss_popups(page)
    if after:
        after(page)
        settle(page, 2.0)
    return shot(page, ctx, name, band)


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


# Nunca clicar em upgrade: na avaliação gratuita, "Atualizar" no topo do portal é o upgrade para Pay-As-You-Go.
FORBIDDEN_CLICK = re.compile(r"(atualizar|upgrade|paga-pelo-uso|pay-as-you-go)", re.I)


def safe_click(loc) -> bool:
    try:
        label = " ".join(filter(None, [loc.inner_text(timeout=2000), loc.get_attribute("aria-label") or ""]))
    except PwError:
        label = ""
    if FORBIDDEN_CLICK.search(label):
        log(f"Clique recusado (upgrade/atualizar): {label[:60]!r}")
        return False
    loc.click(timeout=3000)
    return True


def click_text(page: Page, pattern: str, timeout: float = 5.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        for f in page.frames:
            try:
                loc = f.get_by_text(re.compile(pattern, re.I))
                if loc.count() and loc.first.is_visible():
                    return safe_click(loc.first)
            except PwError:
                pass
        time.sleep(0.5)
    return False


def select_subscription(page: Page) -> None:
    """Escolhe 'Azure subscription 1' no seletor do painel inicial do Cloud Shell."""
    # O seletor fica no iframe ux.console.azure.com; o portal também tem um combobox (a busca global).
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
        if marker and term_text(page).count(marker) >= 2:  # 1x no comando digitado, 1x na saída
            break
        time.sleep(1)
    time.sleep(1.5)


def capture_cloudshell(page: Page, ctx: dict) -> Path | None:
    page.goto("https://shell.azure.com/", wait_until="domcontentloaded")
    settle(page, 3.0)
    click_text(page, r"^\s*Bash\s*$", 15)
    time.sleep(3)
    # Painel inicial: sessão efêmera, sem conta de armazenamento
    if click_text(page, r"(No storage account required|Não é necessária uma conta de armazenamento|não requer.*armazenamento)", 20):
        time.sleep(1)
        select_subscription(page)
        click_button(page, r"^(Apply|Aplicar)$", 15)
    else:
        body = " ".join(f.locator("body").inner_text() for f in page.frames if f.locator("body").count())
        if re.search(r"(Create storage|Criar armazenamento|Mount storage)", body, re.I) and not re.search(r"\$\s*$", term_text(page)):
            log("Cloud Shell só ofereceu criar storage: NÃO criado. Usando a alternativa 12-cli-local.")
            return None
    # Espera o terminal. Sem terminal detectado, NÃO digita nada (falha e tenta de novo).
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
    rg = ctx["rg"]
    type_cmd(page, "export PS1='$ '; clear", None, 3)
    type_cmd(page, "git clone -q https://github.com/gorc-supply/dio-azure-databricks-01-adf-custos.git && cd dio-azure-databricks-01-adf-custos && echo CLONE_OK", "CLONE_OK", 60)
    type_cmd(page, "bash scripts/cloudshell/01_setup.sh 2>&1 | grep -v 'Evidência salva'; echo SETUP_FIM", "SETUP_FIM", 240)
    type_cmd(page, f"az rest --method get --url \"https://management.azure.com/subscriptions/$(az account show --query id -o tsv)/resourceGroups/{rg}/resources?api-version=2021-04-01\" --query \"value[].{{nome:name, tipo:type, local:location}}\" -o table; echo LIST_FIM", "LIST_FIM", 60)
    return shot(page, ctx, "12-cloud-shell.png", band=48)


def capture_cli_local(ctx: dict, page: Page) -> Path:
    """Alternativa honesta: roda os mesmos comandos na CLI local e gera PNG da saída real."""
    from rich.console import Console
    from rich.text import Text

    bash = shutil.which("bash") or r"C:\Program Files\Git\bin\bash.exe"
    cmds = [
        "bash scripts/cloudshell/01_setup.sh 2>&1 | grep -v 'Evidência salva'",
        f"az rest --method get --url \"https://management.azure.com/subscriptions/$(az account show --query id -o tsv)/resourceGroups/{ctx['rg']}/resources?api-version=2021-04-01\" --query \"value[].{{nome:name, tipo:type, local:location}}\" -o table",
    ]
    console = Console(record=True, width=120, force_terminal=True)
    for c in cmds:
        console.print(Text("$ " + c.split(" 2>&1")[0], style="bold green"))
        r = subprocess.run([bash, "-c", c], cwd=REPO, capture_output=True)
        raw = r.stdout.decode("utf-8", errors="replace")
        console.print(Text.from_ansi(raw))
    svg = REPO / "images" / "_cli-local.svg"
    console.save_svg(str(svg), title="CLI local (Git Bash) - mesmos comandos do Cloud Shell")
    page.goto(svg.as_uri())
    time.sleep(1)
    page.evaluate(MASK_JS, [ctx["email"], ctx["extras"]])
    out = IMAGES / "12-cli-local.png"
    page.locator("svg").first.screenshot(path=str(out))
    svg.unlink(missing_ok=True)
    log("Capturado: images/12-cli-local.png (CLI local)")
    return out


# --------------------------------------------------------------------------- main
def build_plan(ctx: dict) -> dict:
    sub, rg_id, adf_id = f"/subscriptions/{ctx['sub']}", ctx["rg_id"], ctx["adf_id"]
    return {
        "01": lambda p: capture_simple(p, ctx, portal(ctx, f"{sub}/overview"), "01-assinatura.png", extra=6),
        "02": lambda p: capture_simple(p, ctx, portal(ctx, f"{rg_id}/overview"), "02-grupo-recursos-tags.png", after=expand_tags, extra=6),
        "03": lambda p: capture_simple(p, ctx, portal(ctx, f"{adf_id}/overview"), "03-adf-visao-geral.png", extra=6),
        "04": lambda p: capture_simple(p, ctx, adf_studio(ctx, f"authoring/pipeline/{ctx['pipeline']}"), "04-adf-studio-pipeline.png", extra=8, band=48),
        "05": lambda p: capture_simple(p, ctx, adf_studio(ctx, "monitoring/pipelineruns"), "05-adf-execucoes.png", extra=8, band=48),
        "06": lambda p: capture_simple(p, ctx, metrics_url(ctx), "06-metricas.png", extra=10),
        "07": lambda p: capture_simple(p, ctx, portal(ctx, f"{rg_id}/providers/Microsoft.Insights/metricAlerts/{ctx['alert']}/overview"), "07-alerta.png", extra=6),
        "08": lambda p: capture_simple(p, ctx, portal(ctx, f"{sub}/budgets"), "08-budget.png", extra=8),
        "09": lambda p: capture_simple(p, ctx, portal(ctx, f"{rg_id}/costanalysis"), "09-analise-custos.png", extra=12),
        "10": lambda p: capture_simple(p, ctx, f"https://portal.azure.com/#@/dashboard/arm{rg_id.lower()}/providers/microsoft.portal/dashboards/{ctx['dash']}", "10-dashboard.png", extra=12),
        "11": lambda p: capture_simple(p, ctx, portal(ctx, f"{rg_id}/deployments"), "11-arm-template.png", extra=6),
        "12": lambda p: capture_cloudshell(p, ctx) or capture_cli_local(ctx, p),
        "13": lambda p: capture_simple(p, ctx, "https://portal.azure.com/#browse/resourcegroups", "13-limpeza.png", extra=8),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="lista separada por vírgula, ex.: 05,06 ou 13")
    ap.add_argument("--login-timeout", type=int, default=600)
    ap.add_argument("--browser", choices=["chromium", "msedge"], default="chromium",
                    help="chromium (padrão): não herda o SSO do Windows. msedge: entra sozinho com a conta corporativa do Windows.")
    args = ap.parse_args()

    ctx = load_context()
    plan = build_plan(ctx)
    keys = args.only.split(",") if args.only else [f"{i:02d}" for i in range(1, 13)]
    IMAGES.mkdir(exist_ok=True)
    PROFILE.mkdir(parents=True, exist_ok=True)
    results: dict[str, str] = {}

    with sync_playwright() as pw:
        kw = dict(headless=False, locale="pt-BR", viewport=VIEWPORT, no_viewport=False)
        # Um perfil por navegador, ambos fora do repositório (%LOCALAPPDATA%\dio-azure-playwright\<navegador>)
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

    (Path(__file__).parent / "_ultimo-resultado.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"Resultado: {results}")
    return 0 if all(v != "falhou" for v in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
