#!/usr/bin/env bash
# Funções e configuração compartilhadas pelos scripts 01-06 e 99 (adaptado do Desafio 1).
# Não execute direto: cada script faz `source` deste arquivo.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
ARM_DIR="$REPO_ROOT/infra/arm"
ADF_DIR="$REPO_ROOT/adf"
EVID_DIR="$REPO_ROOT/evidencias"
mkdir -p "$EVID_DIR"

# Configuração: padrões + .env opcional (ignorado pelo Git)
if [[ -f "$REPO_ROOT/.env" ]]; then
  # shellcheck disable=SC1091
  set -a; source "$REPO_ROOT/.env"; set +a
fi

EXPECTED_SUBSCRIPTION="${EXPECTED_SUBSCRIPTION:-Azure subscription 1}"
PROJETO="${PROJETO:-dio-dbx}"
AMBIENTE="${AMBIENTE:-dev}"
LOCATION="${LOCATION:-brazilsouth}"
REGIAO_CODIGO="${REGIAO_CODIGO:-brs}"
SQL_LOCATION="${SQL_LOCATION:-centralus}"
SQL_REGIAO_CODIGO="${SQL_REGIAO_CODIGO:-cus}"
SEQ="${SEQ:-002}"

TAG_PROJETO="${TAG_PROJETO:-dio-azure-databricks}"
TAG_DONO="${TAG_DONO:-gorc-supply}"
TAG_CENTRO_CUSTO="${TAG_CENTRO_CUSTO:-cc-estudos-dados}"
TAG_DESAFIO="${TAG_DESAFIO:-02}"
TAG_EXPIRA_EM="${TAG_EXPIRA_EM:-}"
[[ -z "$TAG_EXPIRA_EM" ]] && TAG_EXPIRA_EM="$(date +%F)"
BUDGET_RG_VALOR="${BUDGET_RG_VALOR:-15}"

# Nomes (docs/nomenclatura.md): <tipo>-<projeto>-<ambiente>-<região>-<sequencial>
SUFIXO="${PROJETO}-${AMBIENTE}-${REGIAO_CODIGO}-${SEQ}"
SUFIXO_SQL="${PROJETO}-${AMBIENTE}-${SQL_REGIAO_CODIGO}-${SEQ}"
RG_NAME="rg-${SUFIXO}"
ADF_NAME="adf-${SUFIXO}"
IR_NAME="shir-erp-almoxarifado"
ST_NAME="st${PROJETO//-/}${AMBIENTE}${REGIAO_CODIGO}${SEQ}"
KV_NAME="kv-${SUFIXO}"
SQL_SERVER="sql-${SUFIXO_SQL}"
SQL_DB="sqldb-${SUFIXO_SQL}"
AG_NAME="ag-${PROJETO}-${AMBIENTE}-glb-${SEQ}"
ALERT_NAME="alert-adf-falhas-${SUFIXO}"
BUDGET_RG_NAME="budget-${SUFIXO}"
BUDGET_SUB_NAME="budget-${PROJETO}-sub-glb-000"
KV_SECRET_SQLONPREM="sqlonprem-adf-leitura-senha"
PARAMS_LOCAL="$ARM_DIR/azuredeploy.parameters.local.json"

info()  { printf '\033[1;34m[info]\033[0m %s\n' "$*"; }
ok()    { printf '\033[1;32m[ ok ]\033[0m %s\n' "$*"; }
warn()  { printf '\033[1;33m[aviso]\033[0m %s\n' "$*"; }
die()   { printf '\033[1;31m[erro]\033[0m %s\n' "$*" >&2; exit 1; }

# Trava de segurança: só roda na assinatura esperada, habilitada e ainda em avaliação gratuita
require_subscription() {
  command -v az >/dev/null 2>&1 || die "Azure CLI (az) não encontrado. No Cloud Shell ele já vem instalado."
  local acc
  acc="$(az account show --query '{name:name, state:state, id:id, tenant:tenantId, user:user.name}' -o tsv 2>/dev/null)" \
    || die "az não está logado. Rode: az login"
  IFS=$'\t' read -r SUB_NAME SUB_STATE SUB_ID TENANT_ID AZ_USER <<<"$acc"
  export SUB_NAME SUB_STATE SUB_ID TENANT_ID AZ_USER
  [[ "$SUB_NAME" == "$EXPECTED_SUBSCRIPTION" ]] \
    || die "Assinatura ativa é '$SUB_NAME', esperado '$EXPECTED_SUBSCRIPTION'. Use: az account set --subscription \"$EXPECTED_SUBSCRIPTION\""
  [[ "$SUB_STATE" == "Enabled" ]] || die "Assinatura '$SUB_NAME' está '$SUB_STATE' (esperado Enabled)."
  ok "Assinatura conferida: '$SUB_NAME' (Enabled)"
}

# Sanitização: troca IDs, e-mail e tenant por marcadores antes de salvar evidência
sanitize() {
  local s=(-e 's/[A-Za-z0-9-]+\.onmicrosoft\.com/<tenant>.onmicrosoft.com/g')
  [[ -n "${SUB_ID:-}" ]]    && s+=(-e "s/${SUB_ID}/<subscription-id>/g")
  [[ -n "${TENANT_ID:-}" ]] && s+=(-e "s/${TENANT_ID}/<tenant-id>/g")
  [[ -n "${AZ_USER:-}" ]]   && s+=(-e "s/$(printf '%s' "$AZ_USER" | sed 's/[][\.*^$/+?(){}|]/\\&/g')/<email>/g")
  s+=(-e 's/[A-Za-z0-9._%+#-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/<email>/g')
  s+=(-e 's/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}/<guid>/g')
  # IPv4 público (ex.: regra de firewall temporária do meu IP); mantém 0.0.0.0 e faixas privadas óbvias
  s+=(-e 's/\b(([1-9][0-9]?|1[0-9]{2}|2[0-4][0-9]|25[0-5])\.){3}([0-9]{1,3})\b/<ip>/g')
  sed -E "${s[@]}"
}

# No Windows (Git Bash) o az escreve em cp1252; no Cloud Shell (Linux) já sai em UTF-8.
to_utf8() {
  if ! command -v iconv >/dev/null 2>&1; then cat; return; fi
  local l
  while IFS= read -r l || [[ -n "$l" ]]; do
    if printf '%s' "$l" | iconv -f UTF-8 -t UTF-8 >/dev/null 2>&1; then printf '%s\n' "$l"
    else printf '%s\n' "$l" | iconv -f CP1252 -t UTF-8; fi
  done
}

# save_evidence <arquivo> : lê stdin, normaliza para UTF-8, sanitiza e grava em evidencias/<arquivo>
save_evidence() {
  local file="$EVID_DIR/$1"
  { echo "# $(date -u +%FT%TZ) | gerado por $(basename "$0") | saída sanitizada"; to_utf8 | sanitize; } >"$file"
  ok "Evidência salva: evidencias/$1"
}

tags_cli() { # formato k=v para --tags
  printf '%s ' "projeto=$TAG_PROJETO" "ambiente=$AMBIENTE" "dono=$TAG_DONO" \
    "centro-de-custo=$TAG_CENTRO_CUSTO" "desafio=$TAG_DESAFIO" "criado-via=$1" "expira-em=$TAG_EXPIRA_EM"
}
tags_json() {
  printf '{"projeto":"%s","ambiente":"%s","dono":"%s","centro-de-custo":"%s","desafio":"%s","criado-via":"%s","expira-em":"%s"}' \
    "$TAG_PROJETO" "$AMBIENTE" "$TAG_DONO" "$TAG_CENTRO_CUSTO" "$TAG_DESAFIO" "$1" "$TAG_EXPIRA_EM"
}

alert_email() {
  local e="${ALERT_EMAIL:-}"
  [[ -z "$e" ]] && e="$(az account show --query user.name -o tsv)"
  [[ "$e" =~ ^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$ ]] || die "Não consegui ler um e-mail válido da conta logada. Defina ALERT_EMAIL no .env."
  printf '%s' "$e"
}

list_rg_resources() { # <nome-do-grupo>
  az rest --method get \
    --url "https://management.azure.com/subscriptions/$SUB_ID/resourceGroups/$1/resources?api-version=2021-04-01" \
    --query 'value[].{nome:name, tipo:type, local:location}' -o table
}

budget_start_date() { # <escopo-arm> <nome>
  local d
  d="$(az rest --method get \
        --url "https://management.azure.com$1/providers/Microsoft.Consumption/budgets/$2?api-version=2024-08-01" \
        --query 'properties.timePeriod.startDate' -o tsv 2>/dev/null || true)"
  if [[ -n "$d" ]]; then printf '%s' "${d%%T*}"; else date -u +%Y-%m-01; fi
}

# IP público desta máquina (para a regra de firewall temporária do Azure SQL). Fica só em memória.
my_public_ip() { curl -fsS https://api.ipify.org; }

ADF_API="2018-06-01"
adf_url() { # <caminho relativo ao factory>
  printf 'https://management.azure.com/subscriptions/%s/resourceGroups/%s/providers/Microsoft.DataFactory/factories/%s/%s' \
    "$SUB_ID" "$RG_NAME" "$ADF_NAME" "$1"
}
