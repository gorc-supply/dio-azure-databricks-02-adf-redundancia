# Custos

## Resumo

| Item | Valor | Origem |
|---|---|---|
| Estimativa do ADF (8 execuções de pipeline, 107 execuções de atividade) | **R$ 0,95** | [06-estimativa-custo-adf.txt](../evidencias/06-estimativa-custo-adf.txt), calculada com o `billingReference` de cada atividade e os preços oficiais |
| Azure SQL Database | R$ 0,00 esperado | oferta gratuita (`useFreeLimit = true`, `AutoPause` ao esgotar) |
| Storage, Key Vault, alerta | centavos ou zero | alguns MB por algumas horas, dezenas de operações, 1 série de métrica |
| **Custo real medido** | **<!-- ATUALIZAR --> pendente** | Cost Management, no dia seguinte (os dados atrasam horas; em 30/11/2026 01:46 UTC a consulta ainda voltava vazia: [06-custos-*.txt](../evidencias/)) |

A conta é uma avaliação gratuita (`FreeTrial_2014-09-01`, limite de gastos ativo): o consumo sai do crédito, não do cartão.

## Preços usados (Brazil South, BRL, varejo)

Consultados na Azure Retail Prices API em 29/11/2026 ([evidencias/precos-retail-api.txt](../evidencias/precos-retail-api.txt)):

| Medidor | Preço |
|---|---:|
| Orquestração no Azure IR | R$ 5,3758 por 1.000 execuções de atividade |
| Orquestração no Self-hosted IR | R$ 8,0638 por 1.000 execuções de atividade |
| Movimentação de dados no Azure IR | R$ 1,3440 por DIU-hora |
| Movimentação de dados no Self-hosted IR | R$ 0,5376 por hora |
| Atividade de pipeline (Lookup, Get Metadata) no Azure IR | R$ 0,0269 por hora |
| Atividade externa (Stored Procedure) no Azure IR | R$ 0,0013 por hora |
| Pipeline inativo | R$ 4,3007 por pipeline por mês |
| Data Flow, uso geral | R$ 1,5361 por vCore-hora |
| IR gerenciado com VNet, atividade de pipeline | R$ 5,3758 por hora |

## Como a estimativa foi feita

Cada execução de atividade no Monitor traz um `billingReference` com a duração cobrável por medidor. Somei as durações das 107 atividades das 8 execuções e multipliquei pelos preços:

| Componente | Quantidade | Custo |
|---|---:|---:|
| Orquestração no Azure IR | 91 execuções de atividade | R$ 0,4892 |
| Orquestração no Self-hosted IR | 16 execuções de atividade | R$ 0,1290 |
| Movimentação no Azure IR (bronze, 2 DIU) | 0,1333 DIU-hora | R$ 0,1792 |
| Movimentação no Self-hosted IR (raw) | 0,2667 hora | R$ 0,1434 |
| Atividades de pipeline e externas | 0,78 hora | R$ 0,0117 |
| **Total** | | **R$ 0,9525** |

O que mais pesa é a **orquestração**: 65% do total. Cada Set Variable, If, Lookup e Stored Procedure conta como execução de atividade, e o arredondamento por minuto faz uma cópia de 6 segundos custar um minuto. Num pipeline que roda todo dia, o primeiro ajuste de custo seria juntar os quatro Stored Procedures de log em um só por pipeline.

## Como evitei o que custa caro

- **Sem Mapping Data Flow.** A padronização da bronze (renomear colunas, converter tipos, acrescentar colunas de linhagem) foi feita com mapeamento e `additionalColumns` da própria atividade Copy. Um Data Flow sobe um cluster Spark cobrado por vCore-hora (R$ 1,5361 no uso geral), com cluster mínimo de 8 vCores e alguns minutos de inicialização: uma execução de 10 minutos, subida incluída, sairia por volta de R$ 2,05 (8 × 1,5361 × 10/60), mais que o dobro das oito execuções deste desafio juntas.
- **Sem IR gerenciado com VNet.** A atividade de pipeline em VNet gerenciada custa R$ 5,3758 por hora, contra R$ 0,0269 no Azure IR público, 200 vezes mais. A troca foi deixar o Azure SQL com a regra "permitir serviços do Azure" e o storage acessível só por identidade gerenciada (chave compartilhada desligada).
- **Self-hosted IR na minha máquina.** O IR não cobra por existir; a movimentação nele custa R$ 0,5376 por hora, menos da metade de um DIU-hora no Azure IR. E é o único jeito de alcançar um SQL Server que não está exposto na internet.
- **2 DIU fixos** na cópia de nuvem, em vez do automático.
- **Azure SQL na oferta gratuita**, com `AutoPause` ao esgotar a franquia: nunca cobra excedente.
- **Teto de 10 execuções** controlado pelo próprio script de execução, que se recusa a disparar além disso. Usei 8.
- **Limpeza no mesmo dia.** O grupo inteiro é apagado depois dos prints, e com isso não há risco de cobrança de pipeline inativo (R$ 4,30 por pipeline por mês) nem de storage esquecido.

## Budgets

| Budget | Escopo | Valor | Situação |
|---|---|---:|---|
| `budget-dio-dbx-sub-glb-000` | assinatura | R$ 25/mês | permanente, criado no Desafio 1 |
| `budget-dio-dbx-dev-brs-002` | grupo do Desafio 2 | R$ 15/mês | criado pelo ARM; avisa em 50% e 80% do real e em 100% do previsto, por e-mail e pelo Action Group |

## Para atualizar no dia seguinte

```bash
bash scripts/cloudshell/06_cost_report.sh
```

O script consulta o Cost Management na assinatura, filtrando pela tag `desafio = 02` (funciona mesmo depois de o grupo ter sido apagado). No portal: Gerenciamento de Custos > Análise de custo, escopo da assinatura, filtro de tag `desafio = 02`, período "Este mês".
