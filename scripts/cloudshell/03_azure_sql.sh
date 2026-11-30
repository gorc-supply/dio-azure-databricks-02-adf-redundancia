#!/usr/bin/env bash
# 03_azure_sql: cria o schema etl (controle + log + procedures), carrega a tabela de controle e cria o
# usuário da identidade gerenciada do ADF no Azure SQL. Autenticação: Microsoft Entra (az CLI), sem senha.
#
# Firewall: abre uma regra TEMPORÁRIA só para o IP público desta máquina, roda os scripts e REMOVE a regra
# no fim (mesmo se algo falhar, via trap). Prova a remoção listando as regras que sobraram.
# Uso: bash scripts/cloudshell/03_azure_sql.sh            (roda tudo)
#      bash scripts/cloudshell/03_azure_sql.sh --consulta "SELECT ..."   (só consulta, mesma lógica de firewall)
set -euo pipefail
source "$(dirname "$0")/_common.sh"
[[ -d "/c/Program Files/SqlCmd" ]] && export PATH="$PATH:/c/Program Files/SqlCmd"
command -v sqlcmd >/dev/null || die "sqlcmd não encontrado (winget install Microsoft.Sqlcmd)."

require_subscription
FQDN="$SQL_SERVER.database.windows.net"
RULE="temp-cliente-$(date -u +%Y%m%d%H%M%S)"

remove_rule() {
  az sql server firewall-rule delete -g "$RG_NAME" -s "$SQL_SERVER" -n "$RULE" -o none 2>/dev/null || true
  ok "Regra de firewall temporária removida ($RULE)"
}
trap remove_rule EXIT

IP="$(my_public_ip)"
az sql server firewall-rule create -g "$RG_NAME" -s "$SQL_SERVER" -n "$RULE" --start-ip-address "$IP" --end-ip-address "$IP" -o none
ok "Regra de firewall temporária criada para o IP desta máquina ($RULE)"

run_sql() { # <arquivo ou -Q consulta>
  sqlcmd -S "tcp:$FQDN,1433" -d "$SQL_DB" --authentication-method ActiveDirectoryAzCli -b -W "$@"
}

# A base gratuita pausa sozinha após 15 min sem uso; a primeira conexão acorda (pode levar ~1 min).
for i in 1 2 3 4 5 6; do
  if run_sql -Q "SELECT 1" >/dev/null 2>&1; then break; fi
  warn "Banco ainda não respondeu (tentativa $i/6; pode estar retomando da pausa automática)"; sleep 20
done

if [[ "${1:-}" == "--consulta" ]]; then
  run_sql -Q "$2"
  exit 0
fi

{
  echo "== 01_schema_etl.sql";    run_sql -i "$REPO_ROOT/sql/azure/01_schema_etl.sql"
  echo; echo "== 02_seed_controle.sql"; run_sql -i "$REPO_ROOT/sql/azure/02_seed_controle.sql"
  echo; echo "== 03_permissoes_adf.sql"; ADF_NAME="$ADF_NAME" run_sql -i "$REPO_ROOT/sql/azure/03_permissoes_adf.sql"
} 2>&1 | tee /dev/stderr | save_evidence "03-azure-sql.txt"

remove_rule
trap - EXIT
{
  echo "Regras de firewall que sobraram no servidor $SQL_SERVER (a temporária não pode aparecer):"
  az sql server firewall-rule list -g "$RG_NAME" -s "$SQL_SERVER" --query '[].{regra:name, inicio:startIpAddress, fim:endIpAddress}' -o table
} 2>&1 | tee /dev/stderr | save_evidence "03-firewall-apos.txt"
