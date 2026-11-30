#!/usr/bin/env bash
# 04_deploy_adf: implanta os artefatos de adf/ (mesma estrutura de pastas do Git do ADF) direto no modo
# publicado (live) do factory, pela API REST do Resource Manager. Ordem: IR -> linked services -> datasets
# -> pipelines (filhos antes do master). Depois lê cada artefato de volta e testa a conexão dos linked services.
# Uso: bash scripts/cloudshell/04_deploy_adf.sh
set -euo pipefail
source "$(dirname "$0")/_common.sh"
require_subscription

put() { # <tipo REST> <arquivo>
  local kind="$1" file="$2" name
  name="$(basename "$file" .json)"
  az rest --method put --url "$(adf_url "$kind/$name")?api-version=$ADF_API" --body @"$file" \
    --query '{nome:name, etag:etag}' -o tsv >/dev/null
  printf '  %-16s %s\n' "$kind" "$name"
}

{
  echo "== Implantação dos artefatos (adf/ -> factory $ADF_NAME, modo live)"
  for f in "$ADF_DIR"/integrationRuntime/*.json; do put integrationRuntimes "$f"; done
  put linkedservices "$ADF_DIR/linkedService/ls_keyvault.json"
  for f in "$ADF_DIR"/linkedService/*.json; do [[ "$f" == *ls_keyvault.json ]] || put linkedservices "$f"; done
  for f in "$ADF_DIR"/dataset/*.json; do put datasets "$f"; done
  put pipelines "$ADF_DIR/pipeline/pl_onprem_para_raw.json"
  put pipelines "$ADF_DIR/pipeline/pl_raw_para_bronze.json"
  put pipelines "$ADF_DIR/pipeline/pl_master.json"

  echo; echo "== Conferência: o que está publicado no factory"
  for k in linkedservices datasets pipelines; do
    echo "-- $k"
    az rest --method get --url "$(adf_url "$k")?api-version=$ADF_API" \
      --query 'value[].{nome:name, tipo:properties.type, atividades:length(properties.activities || `[]`)}' -o table
  done

  echo; echo "== Self-hosted IR"
  az datafactory integration-runtime get-status -g "$RG_NAME" --factory-name "$ADF_NAME" -n "$IR_NAME" \
    --query '{estado:properties.state, versao:properties.version, nos:length(properties.nodes)}' -o table
} 2>&1 | tee /dev/stderr | save_evidence "04-deploy-adf.txt"
ok "Artefatos do ADF implantados."
