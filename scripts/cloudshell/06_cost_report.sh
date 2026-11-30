#!/usr/bin/env bash
# 06_cost_report: fotografia do desafio para o relatório. Só leitura.
#   1. todas as execuções de pipeline do factory (inclusive as que falharam) e o total usado do teto de 10
#   2. alertas disparados no grupo (o alerta de falha de pipeline)
#   3. custo real pelo Cost Management: por serviço no grupo e pela tag desafio=02 na assinatura
#      (os dados de custo atrasam horas: no mesmo dia costuma vir vazio; rode de novo no dia seguinte)
# Uso: bash scripts/cloudshell/06_cost_report.sh
set -euo pipefail
source "$(dirname "$0")/_common.sh"
require_subscription
STAMP="$(date -u +%Y%m%d-%H%M)"
INI="$(date -u +%Y-%m-01)T00:00:00Z"; FIM="$(date -u -d '+1 day' +%FT%TZ 2>/dev/null || date -u -v+1d +%FT%TZ)"

cost_query() { # <escopo-arm> <filtro-json-ou-vazio>
  local filtro="${2:-}" body
  body="{\"type\":\"ActualCost\",\"timeframe\":\"Custom\",\"timePeriod\":{\"from\":\"$INI\",\"to\":\"$FIM\"},\"dataset\":{\"granularity\":\"None\",\"aggregation\":{\"custo\":{\"name\":\"Cost\",\"function\":\"Sum\"}},\"grouping\":[{\"type\":\"Dimension\",\"name\":\"ServiceName\"}]${filtro:+,\"filter\":$filtro}}}"
  az rest --method post --url "https://management.azure.com$1/providers/Microsoft.CostManagement/query?api-version=2023-11-01" \
    --body "$body" --query 'properties.rows' -o json 2>&1 || echo "(consulta de custo falhou: provavelmente ainda não há dados de custo para o período)"
}

if [[ "$(az group exists -n "$RG_NAME")" == "true" ]]; then
  {
    echo "== Execuções de pipeline no factory $ADF_NAME (teto do desafio: 10)"
    az datafactory pipeline-run query-by-factory -g "$RG_NAME" --factory-name "$ADF_NAME" \
      --last-updated-after 2026-11-01T00:00:00Z --last-updated-before "$FIM" \
      --query 'sort_by(value, &runStart)[].{inicioUtc:runStart, pipeline:pipelineName, status:status, duracaoMs:to_string(durationInMs)}' -o table
    echo
    echo "Total: $(az datafactory pipeline-run query-by-factory -g "$RG_NAME" --factory-name "$ADF_NAME" \
      --last-updated-after 2026-11-01T00:00:00Z --last-updated-before "$FIM" --query 'length(value)' -o tsv) de 10"
    echo; echo "== Mensagens das execuções que falharam"
    az datafactory pipeline-run query-by-factory -g "$RG_NAME" --factory-name "$ADF_NAME" \
      --last-updated-after 2026-11-01T00:00:00Z --last-updated-before "$FIM" \
      --query "sort_by(value[?status=='Failed'], &runStart)[].[runStart, pipelineName, message]" -o tsv | cut -c1-260
    echo; echo "== Alertas disparados no grupo (últimos 7 dias)"
    az rest --method get --url "https://management.azure.com/subscriptions/$SUB_ID/providers/Microsoft.AlertsManagement/alerts?api-version=2019-05-05-preview&targetResourceGroup=$RG_NAME&timeRange=7d" \
      --query 'value[].{regra:name, severidade:properties.essentials.severity, condicao:properties.essentials.monitorCondition, disparoUtc:properties.essentials.startDateTime, resolvidoUtc:properties.essentials.monitorConditionResolvedDateTime}' -o table
  } 2>&1 | tee /dev/stderr | save_evidence "06-execucoes-e-alertas.txt"
fi

{
  echo "== Custo real do mês (Cost Management, ActualCost, moeda da conta)"
  echo "-- Assinatura, filtrado pela tag desafio=$TAG_DESAFIO, por serviço:"
  cost_query "/subscriptions/$SUB_ID" "{\"tags\":{\"name\":\"desafio\",\"operator\":\"In\",\"values\":[\"$TAG_DESAFIO\"]}}"
  if [[ "$(az group exists -n "$RG_NAME")" == "true" ]]; then
    echo "-- Grupo $RG_NAME, por serviço:"
    cost_query "/subscriptions/$SUB_ID/resourceGroups/$RG_NAME" ""
  fi
  echo
  echo "Formato das linhas: [custo, serviço, moeda]. Lista vazia = o Cost Management ainda não publicou o consumo."
} 2>&1 | tee /dev/stderr | save_evidence "06-custos-$STAMP.txt"
