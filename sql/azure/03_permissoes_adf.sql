-- Usuário de banco para a identidade gerenciada do Data Factory (sem senha: autenticação Microsoft Entra).
-- O nome do usuário é o nome do factory. O script 03_azure_sql.sh substitui $(ADF_NAME) via variável do sqlcmd.
-- Permissão mínima: ler e executar o que está no schema etl. Nada em dbo, nada de DDL.
SET NOCOUNT ON;
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'$(ADF_NAME)')
    CREATE USER [$(ADF_NAME)] FROM EXTERNAL PROVIDER;
GRANT SELECT, EXECUTE ON SCHEMA::etl TO [$(ADF_NAME)];
GO
SELECT dp.name AS usuario, dp.type_desc AS tipo, pe.permission_name AS permissao, pe.class_desc AS escopo, SCHEMA_NAME(pe.major_id) AS schema_
FROM sys.database_principals dp
JOIN sys.database_permissions pe ON pe.grantee_principal_id = dp.principal_id
WHERE dp.name = N'$(ADF_NAME)' AND pe.class_desc = 'SCHEMA';
