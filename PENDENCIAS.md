# Pendências e status

Atualizado em 30/11/2026.

## Status por fase

| Fase | Entrega | Status | Observação |
| --- | --- | --- | --- |
| 0 | Diagnóstico e plano | Concluída | FreeTrial com limite de gastos `On`; Azure SQL bloqueado em Brazil South, liberado em Central US ([ADR-000](docs/decisions/ADR-000-plano.md), [ADR-001](docs/decisions/ADR-001-regioes.md)) |
| 1 | Fundação | Concluída | repo público, `.gitignore` com `Prompt2.md`/`PROMPT.md`, `.env.example`, ferramentas do Desafio 1 |
| 2 | Ambiente local | Concluída | SQL Server 2022 Express (setup manual da mídia: o winget falha em Windows pt-BR), 11.385 linhas sintéticas, login `adf_leitura` |
| 3 | Infraestrutura | Concluída | ARM com `validate` + `what-if` (17 criações); Azure SQL gratuito Entra-only; schema `etl`; firewall temporário removido |
| 4 | Self-hosted IR | Concluída | 5.72 registrado, Online (precisou de `-EnableLocalMachineAccess`) |
| 5 | Artefatos do ADF | Concluída | 4 linked services, 3 datasets, 3 pipelines; "Validate all" sem erros |
| 6 | Execução e validação | Concluída | carga completa com contagens conferidas; falha proposital disparou o alerta |
| 7 | Performance | Concluída | diferença desprezível com esse volume, explicada em [docs/performance.md](docs/performance.md) |
| 8 | Documentação | Concluída | README, arquitetura, redundância, custos, referências, 3 ADRs |
| 9 | Prints | Concluída | 17 prints (01 a 16b) + gráfico, verificados visualmente e por OCR |
| 10 | Limpeza e portfólio | Concluída | grupo apagado, nó do IR removido e serviço parado; rascunhos em [docs/portfolio/](docs/portfolio/) |
| 11 | Relatório | Concluída | este arquivo |
| Bônus | Carga incremental | Não executada | estrutura pronta (`DataAtualizacao` indexada, `UltimaMarcaDagua`); não coube no teto de execuções |
| Bônus | Integração Git do ADF | Não feita | exige autorizar o app do ADF no GitHub (OAuth) |

## Prints

| Print | Resultado |
| --- | --- |
| 01, 05, 08, 09, 11, 12, 14, 15 | capturados na primeira rodada |
| 02, 04 | refeitos (rota errada do Gerenciar no Studio) |
| 03 | refeito (acento quebrado na saída do PowerShell) |
| 06, 07 | refeitos (nome da atividade só existe em `aria-label`) |
| 10 | refeito (botão Details); mostra a Copy de Materiais |
| 13 | refeito (banco em pausa automática + "Nova consulta" no editor novo) |
| 16, 16b | capturados depois da limpeza |
| 17 (custo) | **pendente**: dia seguinte |

Checagem de dados sensíveis: **nenhum achado** em 17 prints (conferência visual + OCR, [images/VERIFICACAO.md](images/VERIFICACAO.md)); `check-secrets.sh` aprovado antes de cada push.

## O que existe agora

**No Azure:**

| Nome | Tipo | Gera custo? |
| --- | --- | --- |
| `budget-dio-dbx-sub-glb-000` | budget da assinatura, R$ 25/mês, permanente | não |
| `budget-dio-dbx-dev-brs-002` | budget de escopo do grupo apagado (órfão) | não |
| `budget-dio-dbx-dev-brs-001` | budget órfão do Desafio 1 | não |
| `kv-dio-dbx-dev-brs-002` | Key Vault em exclusão reversível até 07/12/2026 | não |

O grupo `rg-dio-dbx-dev-brs-002` foi apagado (`az group exists` = `false`); não há nenhum grupo de recursos na assinatura. A assinatura continua em avaliação gratuita, sem upgrade.

**Nesta máquina:** Self-hosted IR 5.72 instalado, serviço `DIAHostService` **parado** (inicialização Manual); SQL Server 2022 Express (`SQLEXPRESS`) instalado e rodando, com o banco `ERP_Almoxarifado`; go-sqlcmd 1.10; ambiente Python em `tools/.venv`. Ficaram de propósito para os próximos desafios.

## Execuções e crédito

- **Execuções de pipeline: 8 de 10.**
- **Crédito estimado: R$ 0,95** para o ADF ([evidencias/06-estimativa-custo-adf.txt](evidencias/06-estimativa-custo-adf.txt)) + centavos de storage e Key Vault; Azure SQL na oferta gratuita. Total esperado: cerca de R$ 1.

## Pendências que dependem de você (em ordem)

| # | O quê | Como | Tempo |
| --- | --- | --- | --- |
| 1 | Conferir o README no GitHub (imagens, legendas, tom) | abrir o link abaixo | 10 min |
| 2 | **Amanhã (01/12):** anotar o custo real | `bash scripts/cloudshell/06_cost_report.sh` ou Portal > Gerenciamento de Custos > Análise de custo, escopo da **assinatura**, filtro de tag `desafio = 02`. Atualizar os trechos marcados `<!-- ATUALIZAR -->` no README e em `docs/custos.md` | 10 min |
| 3 | **Amanhã:** print da análise de custo | mesma tela do item 2, com as tags expandidas; salvar como `images/17-analise-custos.png` e rodar `tools/.venv/Scripts/python.exe tools/screenshots/verify.py --only 17` | 5 min |
| 4 | Revisar e publicar o post e o card | [docs/portfolio/](docs/portfolio/) | 15 min |
| 5 | Entregar na DIO | botão "entregar projeto" com o link abaixo | 1 min |
| 6 | (opcional) Apagar os budgets órfãos de grupo | `az consumption budget delete --budget-name budget-dio-dbx-dev-brs-002 --resource-group rg-dio-dbx-dev-brs-002` (e o mesmo com `-001`); se o CLI recusar por o grupo não existir, apagar pelo portal (Assinatura > Orçamentos) | 2 min |
| 7 | (opcional) Desinstalar o que ficou na máquina | `winget uninstall --id Microsoft.IntegrationRuntime -e`, `winget uninstall --id Microsoft.SQLServer.2022.Express -e`, `winget uninstall --id Microsoft.Sqlcmd -e` | 10 min |
| 8 | (opcional) Integração Git do ADF | Studio > Manage > Git configuration, autorizando o app no GitHub | 15 min |

## Decisões que tomei sozinho

- [ADR-000](docs/decisions/ADR-000-plano.md): plano e orçamento das 10 execuções, contando as filhas
- [ADR-001](docs/decisions/ADR-001-regioes.md): Azure SQL em **Central US** (Brazil South recusa servidor SQL nesta assinatura); o resto em Brazil South
- [ADR-002](docs/decisions/ADR-002-decisoes-tecnicas.md): SQL Express instalado da mídia extraída; senha do login nascendo no Key Vault; papéis de cada identidade; regra "serviços do Azure" no firewall; API versions; linked services na versão recomendada; `-EnableLocalMachineAccess` no IR; formatos da raw e da bronze; modo "só revalidar" no `pl_master`; Git do ADF não integrado; scripts PowerShell só para a parte local + atalho para os Bash

## Repositório

https://github.com/gorc-supply/dio-azure-databricks-02-adf-redundancia
