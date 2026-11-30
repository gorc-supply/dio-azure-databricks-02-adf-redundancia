#!/usr/bin/env bash
# 99_cleanup: desfaz o Desafio 2 no Azure.
#   1. remove o nó do Self-hosted IR do factory (desregistra o meu PC do lado da nuvem)
#   2. apaga APENAS o grupo de recursos do desafio (ADF, IR lógico, storage, Key Vault, Azure SQL, alerta,
#      Action Group e budget do grupo). O budget da assinatura (R$ 25) FICA, de propósito.
#   3. confere com `az group exists` e grava a evidência.
# A parte local (parar o serviço do IR) é o onprem/ir/stop-ir.ps1, que roda na máquina do IR.
# NÃO rode antes dos prints e do push. Pede confirmação digitando o nome do grupo (ou use --yes).
# Uso: bash scripts/cloudshell/99_cleanup.sh [--yes]
set -euo pipefail
source "$(dirname "$0")/_common.sh"
require_subscription

if [[ "$(az group exists -n "$RG_NAME")" != "true" ]]; then
  ok "Grupo $RG_NAME já não existe. Nada a fazer."
  exit 0
fi

info "Recursos que serão apagados junto com $RG_NAME:"
list_rg_resources "$RG_NAME"

if [[ "${1:-}" != "--yes" ]]; then
  read -r -p "Digite o nome do grupo para confirmar ($RG_NAME): " answer
  [[ "$answer" == "$RG_NAME" ]] || die "Confirmação não confere. Nada foi apagado."
fi

{
  echo "== Nós do Self-hosted IR antes da limpeza"
  az datafactory integration-runtime get-status -g "$RG_NAME" --factory-name "$ADF_NAME" -n "$IR_NAME" \
    --query 'properties.nodes[].{no:nodeName, estado:status}' -o table 2>/dev/null || echo "(sem nós)"
  for no in $(az datafactory integration-runtime get-status -g "$RG_NAME" --factory-name "$ADF_NAME" -n "$IR_NAME" \
               --query 'properties.nodes[].nodeName' -o tsv 2>/dev/null | tr -d '\r'); do
    az datafactory integration-runtime-node delete -g "$RG_NAME" --factory-name "$ADF_NAME" \
      --integration-runtime-name "$IR_NAME" --node-name "$no" --yes -o none && echo "Nó '$no' removido do IR $IR_NAME"
  done

  echo; echo "== Apagando o grupo $RG_NAME (aguardando terminar)"
  az group delete --name "$RG_NAME" --yes
  exists="$(az group exists -n "$RG_NAME" | tr -d '\r')"
  echo "az group exists -n $RG_NAME -> $exists"
  [[ "$exists" == "false" ]] || { echo "ERRO: o grupo ainda existe"; exit 1; }

  echo; echo "== Grupos de recursos restantes na assinatura"
  az group list --query '[].{nome:name, local:location}' -o table
  echo; echo "== Budget permanente da assinatura (deve continuar existindo)"
  az rest --method get \
    --url "https://management.azure.com/subscriptions/$SUB_ID/providers/Microsoft.Consumption/budgets/$BUDGET_SUB_NAME?api-version=2024-08-01" \
    --query '{nome:name, valor:properties.amount, periodo:properties.timeGrain}' -o json 2>/dev/null \
    || echo "  (budget $BUDGET_SUB_NAME não encontrado)"
  echo; echo "== Key Vault em exclusão reversível (soft delete de 7 dias, sem custo)"
  az keyvault list-deleted --query "[?name=='$KV_NAME'].{nome:name, purgaAgendada:properties.scheduledPurgeDate}" -o table
} 2>&1 | tee /dev/stderr | save_evidence "99-limpeza.txt"

ok "Limpeza no Azure concluída. O budget da assinatura continua como alarme da série."
info "Falta a parte local: onprem/ir/stop-ir.ps1 (para o serviço do IR nesta máquina)."
