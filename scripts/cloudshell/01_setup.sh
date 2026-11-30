#!/usr/bin/env bash
# 01_setup: confere assinatura e oferta, registra providers, instala a extensão datafactory e confere
# se a região do Azure SQL aceita servidor nesta assinatura (ADR-001). Não cria recurso nenhum.
# Uso: bash scripts/cloudshell/01_setup.sh
set -euo pipefail
source "$(dirname "$0")/_common.sh"

require_subscription

{
  echo "== Assinatura"
  az rest --method get --url "https://management.azure.com/subscriptions/$SUB_ID?api-version=2022-12-01" \
    --query '{nome:displayName, estado:state, oferta:subscriptionPolicies.quotaId, limiteDeGastos:subscriptionPolicies.spendingLimit}' -o table

  echo; echo "== Providers"
  for p in Microsoft.DataFactory Microsoft.Storage Microsoft.Sql Microsoft.KeyVault Microsoft.Insights Microsoft.AlertsManagement Microsoft.Consumption; do
    st="$(az provider show -n "$p" --query registrationState -o tsv)"
    if [[ "$st" != "Registered" ]]; then az provider register -n "$p" --wait -o none; st="Registered (agora)"; fi
    printf '%-28s %s\n' "$p" "$st"
  done

  echo; echo "== Extensão datafactory do Azure CLI"
  az extension add --name datafactory --upgrade --only-show-errors -o none
  az extension show --name datafactory --query '{extensao:name, versao:version}' -o table

  echo; echo "== Azure SQL: capacidade por região (Brazil South é recusada nesta assinatura, ver ADR-001)"
  for r in "$LOCATION" "$SQL_LOCATION"; do
    printf '%-14s %s\n' "$r" "$(az rest --method get --url "https://management.azure.com/subscriptions/$SUB_ID/providers/Microsoft.Sql/locations/$r/capabilities?api-version=2023-08-01" --query status -o tsv)"
  done

  echo; echo "== Nomes deste desafio"
  printf '%-16s %s\n' grupo "$RG_NAME" adf "$ADF_NAME" ir "$IR_NAME" storage "$ST_NAME" keyvault "$KV_NAME" \
    sql-servidor "$SQL_SERVER" sql-banco "$SQL_DB" action-group "$AG_NAME" alerta "$ALERT_NAME" budget "$BUDGET_RG_NAME"
} 2>&1 | tee /dev/stderr | save_evidence "01-setup.txt"
