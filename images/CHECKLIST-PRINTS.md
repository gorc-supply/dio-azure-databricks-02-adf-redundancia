# Checklist dos prints

Capturados por [tools/screenshots/capture.py](../tools/screenshots/capture.py). Resultado da conferência em [VERIFICACAO.md](VERIFICACAO.md).

| Arquivo | Tela | O que precisa aparecer |
|---|---|---|
| `01-grupo-recursos-tags.png` | Portal > grupo de recursos | os 7 recursos e as 7 tags expandidas, com `expira-em` |
| `02-ir-self-hosted.png` | ADF Studio > Manage > Integration runtimes | `shir-erp-almoxarifado`, Self-Hosted, **Running** |
| `03-ir-local.png` | saída local renderizada | serviço `DIAHostService` rodando e nó Online no factory, sem chave |
| `04-linked-services.png` | ADF Studio > Manage > Linked services | os 4 linked services e os tipos |
| `05-datasets.png` | ADF Studio > Author > `ds_lake_delimitado` | aba Parameters com camada, pasta, arquivo, delimitador, codificação |
| `06-pipeline-onprem-raw.png` | canvas do `pl_onprem_para_raw` | Lookup, Set Variable, ForEach com Copy dentro |
| `07-pipeline-master.png` | canvas do `pl_master` | If (carga), Lookup, ForEach de validação, Lookup de contagens, If de divergência |
| `08-validar-tudo.png` | Validate all | "Your factory has been validated. No errors were found." |
| `09-monitor-execucoes.png` | Monitor > Pipeline runs | as execuções, com sucesso e as duas falhas |
| `10-detalhe-copy.png` | detalhe de uma Copy | linhas, throughput, duração, fila no IR |
| `11-datalake-raw.png` | Storage browser > raw | pastas `ano=/mes=/dia=` e os `.txt` |
| `12-datalake-bronze.png` | Storage browser > bronze | `movimentos_estoque.txt` |
| `13-azure-sql-log.png` | Azure SQL > Editor de consultas | `SELECT` em `etl.LogExecucao` com resultado |
| `14-sql-onprem.png` | saída local renderizada | tabelas do `ERP_Almoxarifado` com contagens e amostra |
| `15-cloud-shell.png` | Cloud Shell (sessão efêmera) | clone do repo, `01_setup.sh`, status do IR |
| `16-limpeza.png` | Portal > grupos de recursos (depois da limpeza) | `rg-dio-dbx-dev-brs-002` ausente |
| `16b-budget-assinatura.png` | Portal > assinatura > budgets | `budget-dio-dbx-sub-glb-000` ainda existe |
| *(dia seguinte)* `17-analise-custos.png` | Gerenciamento de Custos, escopo da assinatura, tag `desafio = 02` | custo real do desafio |
| `performance-copia-raw.png` | gráfico gerado por `tools/performance/analisar.py` | duração da Copy por tabela nas 3 amostras |
