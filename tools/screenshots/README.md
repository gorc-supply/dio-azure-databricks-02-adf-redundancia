# Automação dos prints

Captura os prints do README no portal do Azure, no ADF Studio e no Cloud Shell com Playwright, mascarando dados sensíveis antes de cada screenshot.

## Como rodar

```bash
# uma vez
python -m venv tools/screenshots/.venv
tools/screenshots/.venv/Scripts/python.exe -m pip install -r tools/screenshots/requirements.txt
tools/screenshots/.venv/Scripts/python.exe -m playwright install chromium

# prints 01 a 12 (abre o navegador e espera o seu login por até 10 minutos)
tools/screenshots/.venv/Scripts/python.exe tools/screenshots/capture.py

# refazer um ou mais
tools/screenshots/.venv/Scripts/python.exe tools/screenshots/capture.py --only 02,12

# depois da limpeza
tools/screenshots/.venv/Scripts/python.exe tools/screenshots/capture.py --only 13

# otimização (Pillow) + checagem por OCR (Tesseract, opcional mas recomendado)
tools/screenshots/.venv/Scripts/python.exe tools/screenshots/verify.py
```

Pré-requisitos: Azure CLI logado na `Azure subscription 1` (o script lê nomes e IDs com `az`) e os arquivos `infra/arm/*.parameters.local.json` gerados pelo `04_monitoring`.

## Como funciona

- **Login é do usuário.** O navegador abre visível e o script só espera o portal carregar. Ele nunca digita, lê ou grava senha, MFA, cookie ou token.
- **Perfil fora do repositório:** `%LOCALAPPDATA%\dio-azure-playwright\<navegador>\`, reaproveitável nos próximos desafios.
- **Chromium do Playwright por padrão.** O Edge (`--browser msedge`) herda o SSO do Windows e entrou sozinho com a conta corporativa da universidade, que não é a dona da assinatura. O Chromium pede a conta normalmente.
- **Só olha.** A navegação é por links diretos do portal (mais estável que clicar na busca). Os únicos cliques são para expandir as tags, fechar avisos e passar pelo painel inicial do Cloud Shell.
- **Nunca clica em upgrade.** Qualquer elemento com "Atualizar", "Upgrade", "Paga-Pelo-Uso" ou "Pay-As-You-Go" é recusado pelo `safe_click`. Na avaliação gratuita, o "Atualizar" do topo do portal é o upgrade para Pay-As-You-Go.
- **Cloud Shell:** escolhe Bash, "Não é necessária uma conta de armazenamento" e a assinatura, e só digita depois de detectar o terminal. Se a única opção for criar storage, não cria e gera `12-cli-local.png` com a saída real da CLI local (via `rich`).

## Máscara

1. **DOM, em todos os frames** (o portal usa iframes React): GUID vira `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`, e-mail vira `usuario@****`, `*.onmicrosoft.com` vira `********.onmicrosoft.com`, e o e-mail, o tenant e a parte local do e-mail da conta (lidos de `az account show`, só em memória) viram `****`. Vale para nós de texto, `value` de inputs e atributos `title`, `aria-label` e `placeholder`.
2. **Tela:** retângulo opaco "conta ocultada" sobre a área da conta (seletor descoberto em tempo de execução + região fixa de 380×44 px no canto superior direito).
3. **Conferência:** olhar cada PNG e rodar o `verify.py`. O resultado fica em [images/VERIFICACAO.md](../../images/VERIFICACAO.md).

## Limitações

- O terminal do Cloud Shell desenha o texto que a máscara de DOM não alcança em todos os casos. Por isso o script troca o prompt por `$ ` e só roda comandos cuja saída não tem IDs.
- O OCR erra: confunde `0` com `@` e pode acusar e-mail onde não há. Achado do OCR é sinal para olhar a imagem, não veredito.
- O portal muda de layout com frequência; se um seletor quebrar, o print falha (até 3 tentativas) e é registrado, sem travar os demais.
- `az resource list` demorou a enxergar recursos recém-criados nesta assinatura; no Cloud Shell a lista usa o endpoint REST do grupo.
