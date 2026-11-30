# Análise de performance

Todos os números saem do Monitor do ADF (output de cada atividade Copy), coletados pelo [05_run_pipeline.sh](../scripts/cloudshell/05_run_pipeline.sh) e resumidos por [tools/performance/analisar.py](../tools/performance/analisar.py). Os dados brutos sanitizados estão em [evidencias/metricas/](../evidencias/metricas/); a tabela por cópia, em [resumo-performance.csv](../evidencias/metricas/resumo-performance.csv). Nada aqui é estimado.

## O que medi

O ADF entrega, para cada Copy: linhas lidas e gravadas, bytes, duração, throughput, sessões paralelas usadas (`usedParallelCopies`), DIUs (no Azure IR) e o detalhamento da duração em fila (`queuingDuration`), tempo até o primeiro byte e transferência (`transferDuration`). Gravo tudo isso também no `etl.LogExecucao`, linha a linha, para consultar por SQL depois.

## O experimento

Uma variável só, na cópia que mais interessa (SQL Server local → raw, pelo Self-hosted IR):

| Amostra | Configuração | Como rodou |
|---|---|---|
| A | `parallelCopies = 1`, `partitionOption = None` | `pl_onprem_para_raw` avulso |
| B | a mesma de A | `pl_onprem_para_raw` chamado pelo `pl_master` (carga completa) |
| C | `parallelCopies = 4`, `partitionOption = DynamicRange` na chave primária de cada tabela | `pl_onprem_para_raw` avulso |

A e B são a mesma configuração rodada duas vezes. Isso não foi luxo: com o teto de 10 execuções, foi a única forma de medir o **ruído** entre duas execuções iguais, e o ruído acabou sendo a informação mais importante do experimento.

![Duração da Copy por tabela nas três amostras](../images/performance-copia-raw.png)

| Amostra | Tabela | Linhas | Bytes gravados | Copy (s) | Fila no IR (s) | Transferência (s) | Atividade (s) | Throughput (KB/s) | Sessões usadas |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | Fornecedores | 60 | 4.387 | 13 | 5 | 2 | 18,4 | 2,7 | 1 |
| A | Materiais | 400 | 38.272 | 13 | 5 | 2 | 18,1 | 24,0 | 1 |
| A | PedidosCompra | 2.925 | 294.024 | 14 | 4 | 3 | 19,3 | 85,8 | 1 |
| A | MovimentosEstoque | 8.000 | 689.647 | 14 | 4 | 3 | 18,8 | 240,3 | 1 |
| B | Fornecedores | 60 | 4.387 | 14 | 8 | 3 | 20,9 | 1,8 | 1 |
| B | Materiais | 400 | 38.272 | 7 | 1 | 2 | 11,4 | 24,0 | 1 |
| B | PedidosCompra | 2.925 | 294.024 | 9 | 1 | 2 | 13,8 | 128,7 | 1 |
| B | MovimentosEstoque | 8.000 | 689.647 | 6 | 1 | 3 | 10,3 | 240,3 | 1 |
| C | Fornecedores | 60 | 4.747 | 16 | 9 | 3 | 25,1 | 1,8 | 4 |
| C | Materiais | 400 | 41.472 | 9 | 3 | 3 | 15,9 | 16,0 | 4 |
| C | PedidosCompra | 2.925 | 352.524 | 8 | 3 | 3 | 13,5 | 85,8 | 4 |
| C | MovimentosEstoque | 8.000 | 769.647 | 11 | 3 | 4 | 16,8 | 180,3 | 4 |

Duração total do `pl_onprem_para_raw`: **A 64,4 s · B 57,4 s · C 62,5 s**.

## O que os números dizem

**1. Com esse volume, a diferença entre as configurações é desprezível e fica dentro do ruído.** A mesma configuração (A e B) variou de 14 s para 6 s na tabela maior. A variante C ficou no meio do caminho. Não dá para afirmar que paralelizar ajudou ou atrapalhou: a variação entre duas execuções idênticas é maior que a variação entre as configurações.

**2. O tempo está no overhead fixo, não nos dados.** A transferência propriamente dita levou de 2 a 4 segundos em todas as cópias, de 60 a 8.000 linhas. O resto é fila no Self-hosted IR (1 a 9 s), abertura de conexão, escrita no lake e o ciclo de despacho da atividade. Por isso Fornecedores, com 60 linhas e 4 KB, demorou tanto quanto MovimentosEstoque, com 8.000 linhas e 690 KB.

**3. O pipeline gasta mais fora da Copy do que dentro dela.** Na amostra A, a Copy levou em média 18,7 s por tabela (atividade inteira), o Stored Procedure de log levou 17,2 s e o Lookup na tabela de controle, 11,6 s. Atividades leves como Lookup e Stored Procedure são despachadas pelo Azure IR e cada uma paga alguns segundos de agendamento. O Monitor mostra que o Lookup rodou no `AutoResolveIntegrationRuntime (Central US)`: o Azure IR "auto-resolve" escolhe a região do armazenamento de dados, que aqui é o Azure SQL em outra região ([ADR-001](decisions/ADR-001-regioes.md)), enquanto o factory está em Brazil South. A base gratuita ainda pausa sozinha depois de 15 minutos sem uso, e a primeira conexão depois disso espera a retomada. Num lote pequeno, otimizar a cópia é otimizar a parte menor do problema.

**4. Paralelizar tem efeito colateral no arquivo.** Com `DynamicRange`, o ADF lê a tabela em 4 faixas da chave e junta tudo num arquivo só (porque o dataset tem nome de arquivo), mas:

- passa a colocar **aspas em todos os campos**, inclusive números e datas, e o arquivo cresceu de 8% a 20% (PedidosCompra: 294.024 → 352.524 bytes);
- a **ordem das linhas muda**: as faixas chegam intercaladas, e o arquivo de Fornecedores começa no fornecedor 32.

O conteúdo é o mesmo (contagens batem e a bronze lê os dois formatos), mas para uma camada raw que promete ser "cópia fiel", isso conta contra.

**5. A bronze (Azure IR, 2 DIU) é parecida.** Cópias de 15 a 17 s, das quais 8 a 10 s em fila no Azure IR e 4 s de transferência. Fixei 2 DIU para não deixar o automático escolher mais unidades (e cobrar por elas) para um arquivo de 700 KB. O output confirma `usedDataIntegrationUnits = 2`.

## Quando paralelizar valeria a pena

Pela documentação de performance da Copy, `parallelCopies` com partição dinâmica compensa quando a transferência domina: tabelas na casa de milhões de linhas ou gigabytes. Nesse caso, eu mudaria três coisas:

1. Gravar numa **pasta**, com vários arquivos (um por partição), em vez de forçar arquivo único. É a recomendação do próprio Microsoft Learn para origem particionada.
2. Usar Parquet em vez de texto na raw: colunar, comprimido e com tipo. Aqui o desafio pede `.txt`.
3. Aumentar o número de trabalhos simultâneos do nó do IR ou somar um segundo nó (até 4), se a CPU da máquina do IR virar o gargalo.

## Boas práticas que ficaram no projeto

- **Carga dirigida por tabela de controle**, com `ForEach` paralelo (`batchCount = 4`): uma tabela nova entra com um `INSERT`, sem mexer no pipeline.
- **DIU explícito** na cópia de nuvem (2), em vez do automático.
- **Sem Data Flow**: renomear colunas, converter tipos e acrescentar colunas de linhagem foi feito com mapeamento e `additionalColumns` da própria Copy, que custa uma fração do cluster Spark de um Data Flow (preços em [custos.md](custos.md)).
- **Métricas de cada cópia no log**, para enxergar fila e throughput sem abrir o Monitor.
- **Retry só onde é seguro**: Lookup e Stored Procedure têm `retry`; a Copy não, porque uma cópia que falha no meio deve aparecer como falha e entrar no log, não ser mascarada.
