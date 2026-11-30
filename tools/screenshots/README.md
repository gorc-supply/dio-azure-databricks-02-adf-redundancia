# Automação dos prints

Captura os prints do README no portal do Azure, no ADF Studio e no Cloud Shell com Playwright, mascarando dados sensíveis antes de cada screenshot. Adaptada do [Desafio 1](https://github.com/gorc-supply/dio-azure-databricks-01-adf-custos/tree/main/tools/screenshots).

## Como rodar

```bash
# uma vez (ambiente do projeto: prints, OCR e gráfico de performance)
python -m venv tools/.venv
tools/.venv/Scripts/python.exe -m pip install -r tools/requirements.txt
tools/.venv/Scripts/python.exe -m playwright install chromium

# prints 01 a 15 (abre o navegador e espera o seu login por até 15 minutos)
tools/.venv/Scripts/python.exe tools/screenshots/capture.py

# refazer alguns
tools/.venv/Scripts/python.exe tools/screenshots/capture.py --only 10,13

# depois da limpeza
tools/.venv/Scripts/python.exe tools/screenshots/capture.py --only 16,16b

# otimização (Pillow) + checagem por OCR (Tesseract)
tools/.venv/Scripts/python.exe tools/screenshots/verify.py
```

Pré-requisitos: Azure CLI logado na `Azure subscription 1` e o `infra/arm/azuredeploy.parameters.local.json` gerado pelo `02_deploy_infra` (o script lê os nomes dali).

## O que mudou em relação ao Desafio 1

- **Rotas do ADF Studio.** O menu Gerenciar usa `management/integrationruntimes` e `management/datalinkedservices`; o script tenta a rota e, se não abrir, clica no menu.
- **Nomes de atividades no canvas** só existem em `aria-label` de nós ocultos, não como texto visível. A espera usa `[aria-label='<atividade>']`.
- **Máscara mais ampla:** além de GUID, e-mail e tenant, troca o UPN do admin do Azure SQL e o IP público desta máquina (lido em memória). O e-mail inteiro é mascarado antes das partes, para não sobrar `****@dominio`.
- **Cliques proibidos** ganharam "publicar" e "excluir", além de "atualizar/upgrade".
- **Editor de consultas do Azure SQL (13):** o script abre uma regra de firewall só para este IP, roda um `SELECT` em `etl.LogExecucao` e remove a regra no `finally`.
- **Telas locais (03 e 14)** são renderizadas a partir da saída real dos comandos (`Get-Service`, `az ... get-status`, `sqlcmd`), via `rich` → SVG → PNG, em vez de print de janela do Windows.

## Como funciona (igual ao Desafio 1)

- **Login é do usuário.** O navegador abre visível e o script só espera o portal carregar. Nunca digita, lê ou grava senha, MFA, cookie ou token.
- **Perfil fora do repositório:** `%LOCALAPPDATA%\dio-azure-playwright\chromium\`.
- **Chromium do Playwright.** O Edge herda o SSO do Windows e entra com a conta da universidade.
- **Máscara em duas camadas:** troca de texto no DOM de todos os frames + retângulo "conta ocultada" sobre a área da conta. Depois, conferência visual de cada PNG e OCR ([images/VERIFICACAO.md](../../images/VERIFICACAO.md)).

## Limitações

- O portal e o Studio mudam de layout; um seletor quebrado faz o print falhar (até 3 tentativas) sem travar os demais.
- O OCR erra (confunde `0` com `@`); achado do OCR é sinal para olhar a imagem, não veredito.
