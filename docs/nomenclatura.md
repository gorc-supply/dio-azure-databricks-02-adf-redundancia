# Nomenclatura e tags da série DIO Azure Databricks

## Padrão

```
<tipo>-<projeto>-<ambiente>-<região>-<sequencial>
```

| Parte | Valor | Regra |
|---|---|---|
| `tipo` | abreviação do Cloud Adoption Framework (CAF) | `rg`, `adf`, `ag`, `dbw`, `kv`, `st`… |
| `projeto` | `dio-dbx` | mesma sigla na série inteira |
| `ambiente` | `dev` | é laboratório; `prd` não existe aqui |
| `região` | `brs` (Brazil South) ou `glb` (recursos globais) | ver [ADR-001](decisions/ADR-001-regiao.md) |
| `sequencial` | número do desafio com 3 dígitos | Desafio 1 = `001`, Desafio 2 = `002`… |

Usar o número do desafio como sequencial faz cada desafio ter o seu próprio grupo de recursos (`rg-dio-dbx-dev-brs-002` para o Desafio 2), o que permite apagar um sem encostar no outro.

Tudo em minúsculas, sem acento. Quando o recurso não aceita hífen (Storage Account), as partes são concatenadas.

## Nomes deste desafio

| Recurso | Tipo ARM | Nome |
|---|---|---|
| Grupo de recursos | `Microsoft.Resources/resourceGroups` | `rg-dio-dbx-dev-brs-001` |
| Data Factory | `Microsoft.DataFactory/factories` | `adf-dio-dbx-dev-brs-001` |
| Pipeline | `.../factories/pipelines` | `pl_demo_wait` |
| Action Group | `Microsoft.Insights/actionGroups` | `ag-dio-dbx-dev-glb-001` (nome curto `ag-diodbx`) |
| Alerta de métrica | `Microsoft.Insights/metricAlerts` | `alert-adf-falhas-dio-dbx-dev-brs-001` |
| Dashboard | `Microsoft.Portal/dashboards` | `dash-dio-dbx-dev-brs-001` (limite de 24 caracteres; título exibido via tag `hidden-title`) |
| Budget do grupo | `Microsoft.Consumption/budgets` | `budget-dio-dbx-dev-brs-001` |
| Budget da assinatura (permanente) | `Microsoft.Consumption/budgets` | `budget-dio-dbx-sub-glb-000` |

O budget da assinatura usa sequencial `000` de propósito: ele não pertence a nenhum desafio, é o "teto" da série.

Pipelines, atividades e datasets do ADF seguem o padrão interno do Data Factory com prefixo e underscore (`pl_`, `ds_`, `ls_`), porque não são recursos ARM de primeiro nível e aparecem lado a lado no ADF Studio.

## Nomes reservados para os próximos desafios

| Recurso | Abreviação CAF | Nome reservado | Observação |
|---|---|---|---|
| Storage Account / Data Lake Gen2 | `st` | `stdiodbxdevbrs002` | sem hífen, 3–24 caracteres, único global |
| Workspace Databricks | `dbw` | `dbw-dio-dbx-dev-brs-002` | |
| Grupo gerenciado do Databricks | `rg` | `rg-dio-dbx-dev-brs-002-dbw-managed` | criado pelo próprio Databricks |
| Access Connector do Databricks | `dbac` | `dbac-dio-dbx-dev-brs-002` | |
| Key Vault | `kv` | `kv-dio-dbx-dev-brs-002` | até 24 caracteres, único global |
| Data Factory (se reaproveitado) | `adf` | `adf-dio-dbx-dev-brs-002` | |

O sufixo muda conforme o desafio em que o recurso nascer.

## Tags obrigatórias

| Tag | Exemplo | Para que serve |
|---|---|---|
| `projeto` | `dio-azure-databricks` | agrupa a série inteira na análise de custos |
| `ambiente` | `dev` | separa laboratório de qualquer coisa séria |
| `dono` | `gorc-supply` | quem responde pelo recurso (usei o usuário do GitHub, não o e-mail) |
| `centro-de-custo` | `cc-estudos-dados` | onde o gasto "cai" |
| `desafio` | `01` | qual desafio criou |
| `criado-via` | `arm-template` | ARM, CLI ou portal; ajuda a saber se dá para recriar |
| `expira-em` | `2026-11-29` | data em que o recurso deve ser apagado |

As tags vão no grupo **e** em cada recurso, porque tag de grupo não é herdada automaticamente pelos recursos (só via Azure Policy, que não uso aqui). Budgets não aceitam tags.

## Por que tag é o que permite ver custo por projeto

A fatura do Azure chega por assinatura. Sem tag, o máximo que dá para fazer é filtrar por grupo de recursos ou por serviço. Com a tag `projeto` ou `centro-de-custo`, a Análise de Custos agrupa e filtra o gasto por essas chaves, e um budget pode ser criado com filtro de tag.

No ERP é a mesma lógica do centro de custo. No SAP, uma requisição de compra ou um consumo de material sem centro de custo vira gasto "sem dono": aparece no razão, mas ninguém consegue dizer qual área consumiu. A tag `centro-de-custo` cumpre esse papel no Azure. E a `expira-em` funciona como a data de validade de um lote: ela não apaga nada sozinha, mas deixa visível o que já passou do prazo.
