"""Experimento de performance da cópia on-premises -> raw (Self-hosted IR).

Lê as métricas que o scripts/cloudshell/05_run_pipeline.sh salvou em evidencias/metricas/*.json e gera:
  - evidencias/metricas/resumo-performance.csv   (uma linha por cópia)
  - images/performance-copia-raw.png             (duração da Copy por tabela, nas 3 amostras)
  - a tabela em Markdown impressa na tela (colada em docs/performance.md)

Uso: tools/.venv/Scripts/python.exe tools/performance/analisar.py
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
MET = REPO / "evidencias" / "metricas"
OUT_PNG = REPO / "images" / "performance-copia-raw.png"
OUT_CSV = MET / "resumo-performance.csv"

# (arquivo de métricas, pipeline com as cópias raw, rótulo no gráfico) - ordem fixa = ordem das cores
AMOSTRAS = [
    ("perf-base", "pl_onprem_para_raw", "A: 1 sessão, sem partição (execução avulsa)"),
    ("carga-completa", "pl_onprem_para_raw", "B: 1 sessão, sem partição (dentro do pl_master)"),
    ("perf-paralelo4-dynamicrange", "pl_onprem_para_raw", "C: parallelCopies 4 + DynamicRange"),
]
TABELAS = ["Fornecedores", "Materiais", "PedidosCompra", "MovimentosEstoque"]
CORES = ["#257de0", "#f47230", "#00b894"]  # paleta de referência validada (slots 1-3)
TEXTO, TEXTO2, GRADE = "#191919", "#666666", "#e7e7e7"


def carregar() -> list[dict]:
    linhas = []
    for arq, pipe, rotulo in AMOSTRAS:
        d = json.loads((MET / f"{arq}.json").read_text(encoding="utf-8"))
        exe = next(e for e in d["execucoes"] if e["pipeline"] == pipe)
        for c in exe["copias"]:
            linhas.append({
                "amostra": rotulo.split(":")[0], "config": rotulo, "tabela": c["tabela"],
                "linhas": c["linhasGravadas"], "bytes_lidos": c["bytesLidos"], "bytes_gravados": c["bytesGravados"],
                "duracao_copia_s": c["duracaoCopiaSeg"], "fila_s": c["filaSeg"], "transferencia_s": c["transferenciaSeg"],
                "duracao_atividade_s": round(c["duracaoAtividadeMs"] / 1000, 1), "throughput_kbps": c["throughputKBps"],
                "parallel_copies_usadas": c["parallelCopiesUsadas"], "pipeline_s": round(exe["duracaoMs"] / 1000, 1),
            })
    return linhas


def grafico(linhas: list[dict]) -> None:
    plt.rcParams.update({"font.family": "Segoe UI", "font.size": 10})
    fig, ax = plt.subplots(figsize=(9, 4.8), dpi=150)
    fig.patch.set_facecolor("#ffffff")
    altura, gap = 0.24, 0.03
    for i, (arq, _, rotulo) in enumerate(AMOSTRAS):
        amostra = rotulo.split(":")[0]
        for j, t in enumerate(TABELAS):
            v = next(l["duracao_copia_s"] for l in linhas if l["amostra"] == amostra and l["tabela"] == t)
            y = j + (i - 1) * (altura + gap)
            ax.barh(y, v, height=altura, color=CORES[i], label=rotulo if j == 0 else None, zorder=2)
            ax.text(v + 0.25, y, f"{v} s", va="center", ha="left", color=TEXTO, fontsize=8.5)
    ax.set_yticks(range(len(TABELAS)), [f"{t}\n({next(l['linhas'] for l in linhas if l['tabela'] == t):,} linhas)".replace(",", ".") for t in TABELAS],
                  color=TEXTO)
    ax.invert_yaxis()
    ax.set_xlabel("Duração da atividade Copy (s)", color=TEXTO2)
    ax.set_xlim(0, 20)
    ax.grid(axis="x", color=GRADE, linewidth=0.8, zorder=0)
    for s in ["top", "right", "left"]:
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRADE)
    ax.tick_params(colors=TEXTO2, length=0)
    ax.set_title("Cópia SQL Server local → raw pelo Self-hosted IR: com 60 a 8.000 linhas,\n"
                 "a duração é dominada por overhead fixo, não pelo volume", loc="left", color=TEXTO, fontsize=11)
    ax.legend(loc="lower right", frameon=False, fontsize=8.5, labelcolor=TEXTO)
    fig.tight_layout()
    OUT_PNG.parent.mkdir(exist_ok=True)
    fig.savefig(OUT_PNG, facecolor="#ffffff")


def main() -> None:
    linhas = carregar()
    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0].keys()))
        w.writeheader()
        w.writerows(linhas)
    grafico(linhas)
    print("| Amostra | Tabela | Linhas | Bytes gravados | Copy (s) | Fila no IR (s) | Transferência (s) | Atividade (s) | Throughput (KB/s) | Sessões usadas |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for l in linhas:
        print(f"| {l['amostra']} | {l['tabela']} | {l['linhas']:,} | {l['bytes_gravados']:,} | {l['duracao_copia_s']} | {l['fila_s']} | "
              f"{l['transferencia_s']} | {l['duracao_atividade_s']} | {l['throughput_kbps']:.1f} | {l['parallel_copies_usadas']} |".replace(",", "."))
    for a, _, r in AMOSTRAS:
        sub = [l for l in linhas if l["config"] == r]
        print(f"\n{r}: pipeline {sub[0]['pipeline_s']} s; soma Copy {sum(l['duracao_copia_s'] for l in sub)} s; "
              f"maior Copy {max(l['duracao_copia_s'] for l in sub)} s; soma fila {sum(l['fila_s'] for l in sub)} s; "
              f"bytes gravados {sum(l['bytes_gravados'] for l in sub):,}".replace(",", "."))
    print(f"\nGravados: {OUT_CSV.relative_to(REPO)} e {OUT_PNG.relative_to(REPO)}")


if __name__ == "__main__":
    main()
