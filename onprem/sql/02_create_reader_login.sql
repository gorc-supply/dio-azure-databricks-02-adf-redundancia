-- Login SQL só de leitura para o Azure Data Factory (via Self-hosted IR) e desativação do `sa`.
-- A senha NUNCA fica neste arquivo: vem da variável de ambiente SENHA_LEITURA, lida pelo sqlcmd como
-- variável de script $(SENHA_LEITURA). Quem chama é onprem/sql/rotate-reader-password.ps1, que gera a
-- senha em memória, grava no Key Vault e aplica aqui na mesma execução.
-- Uso (não rode direto): pwsh/powershell onprem/sql/rotate-reader-password.ps1
SET NOCOUNT ON;
USE master;
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'adf_leitura')
    CREATE LOGIN adf_leitura WITH PASSWORD = N'$(SENHA_LEITURA)', DEFAULT_DATABASE = ERP_Almoxarifado,
        CHECK_POLICY = ON, CHECK_EXPIRATION = OFF;
ELSE
    ALTER LOGIN adf_leitura WITH PASSWORD = N'$(SENHA_LEITURA)';
ALTER LOGIN adf_leitura ENABLE;

-- O sa foi criado com senha aleatória descartada na instalação; aqui ele é desligado de vez.
ALTER LOGIN sa DISABLE;
GO
USE ERP_Almoxarifado;
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'adf_leitura')
    CREATE USER adf_leitura FOR LOGIN adf_leitura;
ALTER ROLE db_datareader ADD MEMBER adf_leitura;
-- Nada de escrita: o ADF só lê a origem.
DENY INSERT, UPDATE, DELETE, ALTER ON SCHEMA::dbo TO adf_leitura;
GO
SELECT p.name AS login, p.is_disabled, r.name AS papel
FROM sys.database_principals d
JOIN sys.server_principals p ON p.sid = d.sid
LEFT JOIN sys.database_role_members m ON m.member_principal_id = d.principal_id
LEFT JOIN sys.database_principals r ON r.principal_id = m.role_principal_id
WHERE d.name = N'adf_leitura';
