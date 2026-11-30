#!/usr/bin/env bash
# 02_deploy_infra: cria o grupo com as 7 tags e implanta infra/arm/azuredeploy.json
# (ADF + IR lógico + ADLS Gen2 raw/bronze + Key Vault RBAC + Azure SQL gratuito Entra-only + alerta + budget).
# Sempre roda `validate` e `what-if` antes. Grava parâmetros reais só em *.parameters.local.json (ignorado).
# Uso: bash scripts/cloudshell/02_deploy_infra.sh [--so-validar]
set -euo pipefail
source "$(dirname "$0")/_common.sh"

require_subscription

# Admin do Azure SQL = conta logada (Entra). UPN e object ID ficam só no arquivo local.
ADMIN_OID="$(az ad signed-in-user show --query id -o tsv | tr -d '\r')"
ADMIN_UPN="$(az ad signed-in-user show --query userPrincipalName -o tsv | tr -d '\r')"
[[ -n "$ADMIN_OID" && -n "$ADMIN_UPN" ]] || die "Não consegui ler a conta logada (az ad signed-in-user show)."
EMAIL="$(alert_email)"
START="$(budget_start_date "/subscriptions/$SUB_ID/resourceGroups/$RG_NAME" "$BUDGET_RG_NAME")"

cat >"$PARAMS_LOCAL" <<EOF
{
  "\$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#",
  "contentVersion": "1.0.0.0",
  "parameters": {
    "location": { "value": "$LOCATION" },
    "sqlLocation": { "value": "$SQL_LOCATION" },
    "factoryName": { "value": "$ADF_NAME" },
    "integrationRuntimeName": { "value": "$IR_NAME" },
    "storageAccountName": { "value": "$ST_NAME" },
    "keyVaultName": { "value": "$KV_NAME" },
    "sqlServerName": { "value": "$SQL_SERVER" },
    "sqlDatabaseName": { "value": "$SQL_DB" },
    "sqlAdminLogin": { "value": "$ADMIN_UPN" },
    "sqlAdminObjectId": { "value": "$ADMIN_OID" },
    "actionGroupName": { "value": "$AG_NAME" },
    "alertEmail": { "value": "$EMAIL" },
    "alertName": { "value": "$ALERT_NAME" },
    "budgetName": { "value": "$BUDGET_RG_NAME" },
    "budgetAmount": { "value": $BUDGET_RG_VALOR },
    "budgetStartDate": { "value": "$START" },
    "tags": { "value": $(tags_json arm-template) }
  }
}
EOF
ok "Parâmetros reais em infra/arm/$(basename "$PARAMS_LOCAL") (ignorado pelo Git)"

if [[ "$(az group exists -n "$RG_NAME")" != "true" ]]; then
  info "Criando grupo $RG_NAME em $LOCATION"
  # shellcheck disable=SC2046
  az group create -n "$RG_NAME" -l "$LOCATION" --tags $(tags_cli azure-cli) -o none
fi
ok "Grupo $RG_NAME pronto"

DEPLOY="infra-$(date -u +%Y%m%d%H%M%S)"
info "validate"
az deployment group validate -g "$RG_NAME" -n "$DEPLOY" --template-file "$ARM_DIR/azuredeploy.json" \
  --parameters @"$PARAMS_LOCAL" --query 'properties.provisioningState' -o tsv

info "what-if"
az deployment group what-if -g "$RG_NAME" -n "$DEPLOY" --template-file "$ARM_DIR/azuredeploy.json" \
  --parameters @"$PARAMS_LOCAL" --result-format ResourceIdOnly --no-pretty-print \
  --query 'changes[].{mudanca:changeType, recurso:resourceId}' -o table 2>&1 | tee /dev/stderr | save_evidence "02-what-if.txt"

[[ "${1:-}" == "--so-validar" ]] && { ok "Só validação pedida. Nada foi implantado."; exit 0; }

info "Implantando (modo Incremental)... o Azure SQL costuma levar alguns minutos"
az deployment group create -g "$RG_NAME" -n "$DEPLOY" --template-file "$ARM_DIR/azuredeploy.json" \
  --parameters @"$PARAMS_LOCAL" --mode Incremental \
  --query '{estado:properties.provisioningState, duracao:properties.duration, saidas:properties.outputs}' -o json \
  | tee /dev/stderr | save_evidence "02-deploy.json"

{
  echo "== Recursos do grupo"; list_rg_resources "$RG_NAME"
  echo; echo "== Azure SQL: oferta gratuita"
  az sql db show -g "$RG_NAME" -s "$SQL_SERVER" -n "$SQL_DB" \
    --query '{banco:name, sku:currentSku.name, useFreeLimit:useFreeLimit, aoEsgotar:freeLimitExhaustionBehavior, redundanciaBackup:requestedBackupStorageRedundancy, estado:status}' -o table
  echo; echo "== Azure SQL: autenticação só pelo Microsoft Entra"
  az sql server ad-only-auth get -g "$RG_NAME" -n "$SQL_SERVER" --query '{entraOnly:azureAdOnlyAuthentication}' -o table
  echo; echo "== Storage"
  az storage account show -g "$RG_NAME" -n "$ST_NAME" \
    --query '{nome:name, sku:sku.name, camada:accessTier, hns:isHnsEnabled, chaveCompartilhada:allowSharedKeyAccess, tls:minimumTlsVersion}' -o table
} 2>&1 | tee /dev/stderr | save_evidence "02-recursos.txt"
ok "Infraestrutura implantada."
