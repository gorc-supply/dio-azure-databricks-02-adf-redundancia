# ADR-001 — Regiões: Brazil South para tudo, Central US só para o Azure SQL

- **Data:** 29/11/2026
- **Status:** aceito

## Contexto

O Desafio 1 fixou Brazil South (`brs`) como região da série ([ADR-001 do Desafio 1](https://github.com/gorc-supply/dio-azure-databricks-01-adf-custos/blob/main/docs/decisions/ADR-001-regiao.md)). Este desafio precisa de um Azure SQL Database na oferta gratuita.

Antes de escrever o template, consultei a API de capacidades do provider `Microsoft.Sql` para a assinatura:

```text
GET /subscriptions/<id>/providers/Microsoft.Sql/locations/brazilsouth/capabilities?api-version=2023-08-01
status: Visible
reason: "Subscriptions are restricted from provisioning in this region. Please choose a different region..."
```

Brazil South está fechada para criar servidor SQL nesta assinatura de avaliação. Testei outras regiões:

| Região | `status` |
|---|---|
| eastus, eastus2, southcentralus, westus2, northcentralus, canadacentral | `Visible` (restrita) |
| **centralus** | **`Available`** |
| westus3 | `Available` |

## Decisão

- **Data Factory, Storage (ADLS Gen2), Key Vault, alerta, Action Group:** Brazil South (`brs`), como na série.
- **Servidor lógico + Azure SQL Database (controle e log):** **Central US** (`cus`). Entre as duas regiões liberadas, Central US tem latência menor para o Brasil do que West US 3.
- Nomes: `sql-dio-dbx-dev-cus-002` e `sqldb-dio-dbx-dev-cus-002`. O código de região no nome conta a verdade sobre onde o recurso está.

## Consequências

- **Dados do ERP continuam no Brasil.** No Azure SQL só ficam a lista de tabelas (`etl.ControleTabelas`) e o log de execução (`etl.LogExecucao`): metadado técnico, sem dado de material, fornecedor ou pedido.
- O `Lookup` e o `Stored Procedure` do ADF atravessam regiões (Brazil South → Central US). São poucas linhas por execução; a latência extra é de décimos de segundo e não há cobrança de transferência relevante nesse volume.
- A oferta gratuita fixa a região da primeira base gratuita da assinatura **apenas** quando se usa "Configuração avançada" no portal; criando por ARM, nada muda para os próximos desafios. Mesmo assim, fica registrado: se um desafio futuro precisar de Azure SQL gratuito, Central US é o caminho conhecido.
- O template ARM recebe `sqlLocation` como parâmetro separado de `location`.
