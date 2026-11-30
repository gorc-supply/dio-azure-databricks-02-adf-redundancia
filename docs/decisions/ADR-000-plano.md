# ADR-000 — Diagnóstico inicial e plano de execução

- **Data:** 29/11/2026
- **Status:** aceito

## Diagnóstico (fase 0)

| Item | Resultado |
|---|---|
| Azure CLI | 2.93.0, logado na `Azure subscription 1`, `state = Enabled` |
| Oferta | `quotaId = FreeTrial_2014-09-01`, `spendingLimit = On` (avaliação gratuita com limite de gastos) |
| Budgets existentes | `budget-dio-dbx-sub-glb-000` (R$ 25, assinatura, permanente) e um budget órfão `budget-dio-dbx-dev-brs-001` (R$ 10) que sobrou do Desafio 1. Não apaguei nenhum dos dois: budget não custa nada e o prompt manda não mexer no da assinatura |
| Grupos de recursos | nenhum (o do Desafio 1 foi apagado) |
| Providers | `DataFactory`, `Insights`, `AlertsManagement`, `Consumption` já registrados; registrei `Storage`, `Sql` e `KeyVault` |
| Extensão `datafactory` do CLI | 1.0.4 |
| `gh` | 2.105, logado como `gorc-supply` |
| `git` | 2.56 |
| Python | 3.12.10 instalado em `%LOCALAPPDATA%\Programs\Python\Python312` (fora do PATH; o `python` do PATH é o alias da Microsoft Store) |
| Tesseract (OCR dos prints) | instalado |
| SQL Server local | **não havia**. Instalado nesta sessão (ver ADR-002, item 1) |
| `sqlcmd` | **não havia**. Instalado o go-sqlcmd 1.10 (`winget install Microsoft.Sqlcmd`) |
| Self-hosted IR | **não havia**. Instalado na fase 4 (`winget install Microsoft.IntegrationRuntime`, versão 5.72) |
| Azure SQL em Brazil South | **bloqueado para esta assinatura** (`capabilities`: "Subscriptions are restricted from provisioning in this region"). Ver ADR-001 |
| Oferta gratuita do Azure SQL | confirmada no Microsoft Learn: 100.000 vCore-segundos + 32 GB por mês, `useFreeLimit = true`, `freeLimitExhaustionBehavior = AutoPause`, ARM `Microsoft.Sql/servers/databases@2023-08-01` |

## Plano

| Fase | Entrega |
|---|---|
| 0 | este ADR + ADR-001 (regiões) |
| 1 | repo, `.gitignore` (inclui `Prompt2.md`/`PROMPT.md`), `.env.example`, pastas, ferramentas do Desafio 1 (check-secrets, prints) |
| 2 | SQL Server 2022 Express local, `ERP_Almoxarifado` com dados sintéticos, login `adf_leitura` |
| 3 | ARM validado (`validate` + `what-if`) e implantado; Azure SQL com schema `etl`; firewall do meu IP removido |
| 4 | Self-hosted IR instalado, registrado, "Em execução" |
| 5 | linked services, datasets e pipelines implantados por script a partir de `adf/` |
| 6 | execução, contagens, log no Azure SQL, alerta testado com falha proposital |
| 7 | experimento de performance (`parallelCopies` + particionamento) |
| 8 | documentação |
| 9 | prints automáticos e verificados, push |
| 10 | limpeza e push final, rascunhos de portfólio |
| 11 | relatório |

## Orçamento de execuções (teto: 10 execuções de pipeline)

Conto **toda execução que aparece no Monitor**, inclusive as filhas disparadas por `Execute Pipeline`. Um `pl_master` completo gasta 3 (master + `pl_onprem_para_raw` + `pl_raw_para_bronze`).

| # | O que | Execuções | Acumulado |
|---|---|---|---|
| 1 | `pl_master`, carga completa | 3 | 3 |
| 2 | `pl_onprem_para_raw` sozinho, linha de base do experimento (1 sessão, sem partição) | 1 | 4 |
| 3 | `pl_onprem_para_raw` sozinho, variante (4 sessões, `DynamicRange`) | 1 | 5 |
| 4 | `pl_master` com divergência forçada (falha de propósito, alerta) | 3 | 8 |
| — | reserva para correção | 2 | 10 |

A carga incremental (bônus) fica **desenhada** (coluna `DataAtualizacao` indexada e `UltimaMarcaDagua` na tabela de controle), mas não executada: não cabe no teto sem tirar a reserva.

## Consequências

- Antes de disparar qualquer execução, os artefatos são implantados e conferidos por leitura (`az datafactory pipeline show`) e pelo "Validar tudo" do Studio.
- O custo esperado é de centavos: a cópia no Self-hosted IR é cobrada por hora de movimentação (fracionada por minuto) e a cópia raw → bronze roda no Azure IR com 2 DIU. Detalhes em [docs/custos.md](../custos.md).

## Resultado (30/11/2026)

O orçamento de execuções mudou depois da primeira falha (ver [ADR-002, item 9](ADR-002-decisoes-tecnicas.md)): **8 de 10 usadas**, 2 de reserva. A linha de base do experimento rodou como execução avulsa e também dentro do `pl_master`, e a falha proposital passou a custar 1 execução com o modo "só revalidar". Todas as fases foram concluídas no mesmo dia; o grupo foi apagado às 03h06 UTC de 30/11/2026 ([evidencias/99-limpeza.txt](../../evidencias/99-limpeza.txt)).
