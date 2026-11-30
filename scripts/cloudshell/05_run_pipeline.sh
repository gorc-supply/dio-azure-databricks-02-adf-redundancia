#!/usr/bin/env bash
# 05_run_pipeline: dispara UMA execução de pipeline, espera terminar e coleta as métricas de todas as
# atividades (inclusive das execuções filhas disparadas por Execute Pipeline).
#
# Teto do desafio: 10 execuções de pipeline no total (contando as filhas). O script conta as execuções que já
# existem no factory e se recusa a disparar se a próxima puder estourar o teto.
#
# Uso: bash scripts/cloudshell/05_run_pipeline.sh <pipeline> <rotulo> [parametros-json]
#   bash scripts/cloudshell/05_run_pipeline.sh pl_master carga-completa
#   bash scripts/cloudshell/05_run_pipeline.sh pl_onprem_para_raw perf-base '{"pParallelCopies":1,"pParticionamento":"None"}'
#   bash scripts/cloudshell/05_run_pipeline.sh pl_master falha-proposital '{"pForcarDivergencia":true}'
set -euo pipefail
source "$(dirname "$0")/_common.sh"
require_subscription

PIPE="${1:?informe o pipeline}"; ROTULO="${2:?informe um rótulo}"; PARAMS="${3:-{\}}"
TETO=10
case "$PIPE:$PARAMS" in *pSomenteValidar*true*) CUSTO=1 ;; pl_master:*) CUSTO=3 ;; *) CUSTO=1 ;; esac
DESDE="2026-11-01T00:00:00Z"; ATE="$(date -u -d '+1 day' +%FT%TZ 2>/dev/null || date -u -v+1d +%FT%TZ)"

usadas="$(az datafactory pipeline-run query-by-factory -g "$RG_NAME" --factory-name "$ADF_NAME" \
  --last-updated-after "$DESDE" --last-updated-before "$ATE" --query 'length(value)' -o tsv | tr -d '\r')"
info "Execuções de pipeline já usadas: $usadas de $TETO. Esta custa $CUSTO."
(( usadas + CUSTO <= TETO )) || die "Dispararia além do teto de $TETO execuções. Nada foi disparado."

RUN_ID="$(az datafactory pipeline create-run -g "$RG_NAME" --factory-name "$ADF_NAME" --name "$PIPE" \
  --parameters "$PARAMS" --query runId -o tsv | tr -d '\r')"
ok "Disparado $PIPE ($ROTULO)"

while :; do
  st="$(az datafactory pipeline-run show -g "$RG_NAME" --factory-name "$ADF_NAME" --run-id "$RUN_ID" --query status -o tsv | tr -d '\r')"
  [[ "$st" == "Queued" || "$st" == "InProgress" ]] || break
  sleep 15
done
info "Terminou: $st"

# Árvore de execuções: a principal + as filhas (Execute Pipeline guarda o runId da filha no output)
RAW_DIR="$EVID_DIR/raw"; mkdir -p "$RAW_DIR" "$EVID_DIR/metricas"
runs=("$RUN_ID")
mapfile -t filhas < <(az datafactory activity-run query-by-pipeline-run -g "$RG_NAME" --factory-name "$ADF_NAME" \
  --run-id "$RUN_ID" --last-updated-after "$DESDE" --last-updated-before "$ATE" \
  --query "value[?activityType=='ExecutePipeline'].output.pipelineRunId" -o tsv | tr -d '\r')
runs+=("${filhas[@]}")

rm -f "$RAW_DIR/$ROTULO".*.raw.json
i=0
for r in "${runs[@]}"; do
  [[ -z "$r" ]] && continue
  i=$((i + 1))
  az datafactory pipeline-run show -g "$RG_NAME" --factory-name "$ADF_NAME" --run-id "$r" -o json >"$RAW_DIR/$ROTULO.$i.run.raw.json"
  az datafactory activity-run query-by-pipeline-run -g "$RG_NAME" --factory-name "$ADF_NAME" --run-id "$r"     --last-updated-after "$DESDE" --last-updated-before "$ATE" --query value -o json >"$RAW_DIR/$ROTULO.$i.act.raw.json"
done

# Resumo sanitizado (sem IDs de assinatura/tenant): o que vai para o repositório
"${PYTHON:-python3}" - "$RAW_DIR" "$EVID_DIR/metricas/$ROTULO.json" "$ROTULO" <<'PY'
import glob, json, os, sys, re
raw_dir, out, rotulo = sys.argv[1], sys.argv[2], sys.argv[3]
def ler(caminho):  # no Windows o az grava em cp1252; no Cloud Shell, UTF-8
    b = open(caminho, "rb").read()
    try: return json.loads(b.decode("utf-8"))
    except UnicodeDecodeError: return json.loads(b.decode("cp1252"))
runs = []
for f in sorted(glob.glob(os.path.join(raw_dir, f"{rotulo}.*.run.raw.json"))):
    r = ler(f)
    r["atividades"] = ler(f.replace(".run.raw.json", ".act.raw.json"))
    runs.append(r)
def g(d, *ks):
    for k in ks:
        if isinstance(d, list): d = d[k] if len(d) > k else None
        elif isinstance(d, dict): d = d.get(k)
        else: return None
    return d
res = {"rotulo": rotulo, "execucoes": []}
for r in runs:
    e = {"pipeline": r.get("pipelineName"), "runId": r.get("runId"), "status": r.get("status"),
         "inicio": r.get("runStart"), "fim": r.get("runEnd"), "duracaoMs": r.get("durationInMs"),
         "parametros": r.get("parameters"), "mensagem": r.get("message"), "copias": [], "atividades": []}
    for a in sorted(r["atividades"], key=lambda a: a.get("activityRunStart") or ""):
        e["atividades"].append({"nome": a["activityName"], "tipo": a["activityType"], "status": a["status"],
                                "duracaoMs": a.get("durationInMs"), "erro": (a.get("error") or {}).get("message") or None})
        if a["activityType"] == "Copy" and a["status"] == "Succeeded":
            o = a.get("output") or {}
            d = g(o, "executionDetails", 0) or {}
            e["copias"].append({
                "tabela": (a.get("userProperties") or {}).get("tabela"),
                "origem": g(a, "input", "source", "type"), "destino": g(a, "input", "sink", "type"),
                "linhasLidas": o.get("rowsRead"), "linhasGravadas": o.get("rowsCopied"),
                "bytesLidos": o.get("dataRead"), "bytesGravados": o.get("dataWritten"),
                "duracaoCopiaSeg": o.get("copyDuration"), "throughputKBps": o.get("throughput"),
                "parallelCopiesUsadas": o.get("usedParallelCopies"), "diuUsadas": o.get("usedDataIntegrationUnits"),
                "ir": o.get("effectiveIntegrationRuntime"),
                "filaSeg": g(d, "detailedDurations", "queuingDuration"),
                "preCopiaSeg": g(d, "detailedDurations", "preCopyScriptDuration"),
                "tempoAtePrimeiroByteSeg": g(d, "detailedDurations", "timeToFirstByte"),
                "transferenciaSeg": g(d, "detailedDurations", "transferDuration"),
                "duracaoAtividadeMs": a.get("durationInMs"),
                "atividadeRunId": a.get("activityRunId"),
            })
    res["execucoes"].append(e)
txt = json.dumps(res, ensure_ascii=False, indent=2)
txt = re.sub(r"/subscriptions/[0-9a-fA-F-]{36}", "/subscriptions/<subscription-id>", txt)
# run ids e demais GUIDs: só os 8 primeiros caracteres (dá para cruzar com o log sem publicar o ID inteiro)
txt = re.sub(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", lambda m: m.group(0)[:8] + "~", txt)
open(out, "w", encoding="utf-8").write(txt + "\n")
print(f"{rotulo}: {len(res['execucoes'])} execuções, {sum(len(e['copias']) for e in res['execucoes'])} cópias com sucesso")
PY

{
  echo "Rótulo: $ROTULO | pipeline: $PIPE | parâmetros: $PARAMS | status: $st"
  for r in "${runs[@]}"; do
    [[ -z "$r" ]] && continue
    az datafactory pipeline-run show -g "$RG_NAME" --factory-name "$ADF_NAME" --run-id "$r" \
      --query '{pipeline:pipelineName, status:status, duracaoSeg:to_string(durationInMs), mensagem:message}' -o table
  done
  echo; echo "Execuções de pipeline usadas no factory até agora:"
  az datafactory pipeline-run query-by-factory -g "$RG_NAME" --factory-name "$ADF_NAME" \
    --last-updated-after "$DESDE" --last-updated-before "$ATE" --query 'length(value)' -o tsv
} 2>&1 | tee /dev/stderr | save_evidence "05-execucao-$ROTULO.txt"

[[ "$st" == "Succeeded" ]] || { warn "Execução terminou com status $st (ver evidencias/05-execucao-$ROTULO.txt)"; exit 2; }
ok "Execução $ROTULO concluída com sucesso."
