# Referências

Consultadas em 29/11/2026, a maioria pelo servidor MCP do Microsoft Learn, antes de escrever cada parte. Onde uma versão ou comando foi confirmado direto no Azure (`az provider show`, API de capacidades), isso está anotado.

## Azure Data Factory

- [Create and configure a self-hosted integration runtime](https://learn.microsoft.com/azure/data-factory/create-self-hosted-integration-runtime): download, `dmgcmd -RegisterNewNode`, `-EnableLocalMachineAccess`, portas, recomendação de IR fora da máquina da origem
- [Automating self-hosted IR installation using local PowerShell scripts](https://learn.microsoft.com/azure/data-factory/self-hosted-integration-runtime-automation-scripts)
- [Copy data from a SQL Server database to Azure Blob storage (tutorial híbrido)](https://learn.microsoft.com/azure/data-factory/tutorial-hybrid-copy-powershell)
- [Copy and transform data to and from SQL Server](https://learn.microsoft.com/azure/data-factory/connector-sql-server): linked service na versão recomendada, `partitionOption`
- [Copy and transform data in Azure SQL Database](https://learn.microsoft.com/azure/data-factory/connector-azure-sql-database): autenticação por identidade gerenciada
- [Copy and transform data in Azure Data Lake Storage Gen2](https://learn.microsoft.com/azure/data-factory/connector-azure-data-lake-storage): identidade gerenciada, também via Self-hosted IR
- [Store credentials in Azure Key Vault](https://learn.microsoft.com/azure/data-factory/store-credentials-in-key-vault)
- [Delimited text format](https://learn.microsoft.com/azure/data-factory/format-delimited-text): `encodingName` ("UTF-8 without BOM"), `fileExtension`
- [Copy activity performance and scalability guide](https://learn.microsoft.com/azure/data-factory/copy-activity-performance) e [Copy activity performance optimization features](https://learn.microsoft.com/azure/data-factory/copy-activity-performance-features): `parallelCopies`, DIU, origem particionada gravando em pasta
- [Security considerations for data movement](https://learn.microsoft.com/azure/data-factory/data-movement-security-considerations)
- Referência ARM: [Microsoft.DataFactory factories/integrationRuntimes 2018-06-01](https://learn.microsoft.com/azure/templates/microsoft.datafactory/2018-06-01/factories/integrationruntimes) e [factories/linkedservices 2018-06-01](https://learn.microsoft.com/azure/templates/microsoft.datafactory/2018-06-01/factories/linkedservices)
- [Azure Data Factory pricing](https://azure.microsoft.com/pricing/details/data-factory/data-pipeline/)

## Azure SQL Database

- [Azure SQL Database free offer / free tier](https://learn.microsoft.com/azure/azure-sql/database/free-offer): `useFreeLimit`, `freeLimitExhaustionBehavior = AutoPause`, exemplo ARM com `2023-08-01`, pausa após 15 min sem uso
- [Microsoft.Sql servers/administrators 2023-08-01](https://learn.microsoft.com/azure/templates/microsoft.sql/2023-08-01/servers/administrators) e [servers/databases 2023-08-01](https://learn.microsoft.com/azure/templates/microsoft.sql/2023-08-01/servers/databases)
- Capacidade por região: `GET /subscriptions/<id>/providers/Microsoft.Sql/locations/<região>/capabilities?api-version=2023-08-01` (Brazil South: "Subscriptions are restricted from provisioning in this region")

## Storage

- [Azure Storage redundancy](https://learn.microsoft.com/azure/storage/common/storage-redundancy): LRS, ZRS, GRS, RA-GRS, GZRS, RA-GZRS, durabilidade e cenários
- [Azure storage disaster recovery planning and failover](https://learn.microsoft.com/azure/storage/common/storage-disaster-recovery-guidance) e [Failover FAQ](https://learn.microsoft.com/azure/storage/common/storage-failover-faq)
- [Microsoft.Storage storageAccounts](https://learn.microsoft.com/azure/templates/microsoft.storage/storageaccounts) (versões listadas; usei `2023-05-01`)

## Ferramentas locais

- [winget install](https://learn.microsoft.com/windows/package-manager/winget/install): `--id`, `-e`, `--accept-package-agreements`
- [Cannot install SQL Server 2025 Express with WinGet (Microsoft Q&A)](https://learn.microsoft.com/answers/a/12749454): problema de idioma do instalador em Windows não en-US, o mesmo que apareceu aqui com a 2022
- Pacotes confirmados com `winget search`/`winget show`: `Microsoft.SQLServer.2022.Express` 16.0.1000.6, `Microsoft.Sqlcmd` 1.10.0, `Microsoft.IntegrationRuntime` 5.72.9813.1

## Preços

- [Azure Retail Prices API](https://learn.microsoft.com/rest/api/cost-management/retail-prices/azure-retail-prices), consultada em 29/11/2026 em BRL ([evidencias/precos-retail-api.txt](../evidencias/precos-retail-api.txt))

## Série

- Desafio 1: [gorc-supply/dio-azure-databricks-01-adf-custos](https://github.com/gorc-supply/dio-azure-databricks-01-adf-custos)
