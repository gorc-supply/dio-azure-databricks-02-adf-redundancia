-- ERP de almoxarifado fictício rodando "on-premises" (SQL Server Express nesta máquina).
-- Uso: sqlcmd -S localhost,1433 -E -C -f 65001 -i onprem/sql/01_create_database.sql
-- Idempotente: recria as tabelas do zero.
SET NOCOUNT ON;
IF DB_ID(N'ERP_Almoxarifado') IS NULL
BEGIN
    CREATE DATABASE ERP_Almoxarifado COLLATE Latin1_General_100_CI_AI_SC_UTF8;
END
GO
USE ERP_Almoxarifado;
GO
DROP TABLE IF EXISTS dbo.MovimentosEstoque;
DROP TABLE IF EXISTS dbo.PedidosCompra;
DROP TABLE IF EXISTS dbo.Fornecedores;
DROP TABLE IF EXISTS dbo.Materiais;
GO
CREATE TABLE dbo.Materiais (
    IdMaterial        INT            NOT NULL CONSTRAINT PK_Materiais PRIMARY KEY,
    CodMaterial       VARCHAR(12)    NOT NULL CONSTRAINT UQ_Materiais_Cod UNIQUE,
    Descricao         NVARCHAR(120)  NOT NULL,
    Unidade           VARCHAR(5)     NOT NULL,
    ClasseABC         CHAR(1)        NOT NULL CONSTRAINT CK_Materiais_ABC CHECK (ClasseABC IN ('A','B','C')),
    PontoPedido       INT            NOT NULL,
    EstoqueSeguranca  INT            NOT NULL,
    DataAtualizacao   DATETIME2(0)   NOT NULL
);
CREATE TABLE dbo.Fornecedores (
    IdFornecedor      INT            NOT NULL CONSTRAINT PK_Fornecedores PRIMARY KEY,
    CodFornecedor     VARCHAR(10)    NOT NULL CONSTRAINT UQ_Fornecedores_Cod UNIQUE,
    RazaoSocial       NVARCHAR(120)  NOT NULL,
    UF                CHAR(2)        NOT NULL,
    LeadTimeMedioDias INT            NOT NULL,
    DataAtualizacao   DATETIME2(0)   NOT NULL
);
CREATE TABLE dbo.PedidosCompra (
    IdPedidoItem        INT            NOT NULL CONSTRAINT PK_PedidosCompra PRIMARY KEY,
    Pedido              BIGINT         NOT NULL,
    Item                INT            NOT NULL,
    IdMaterial          INT            NOT NULL CONSTRAINT FK_Pedidos_Material REFERENCES dbo.Materiais(IdMaterial),
    IdFornecedor        INT            NOT NULL CONSTRAINT FK_Pedidos_Fornecedor REFERENCES dbo.Fornecedores(IdFornecedor),
    Quantidade          DECIMAL(18,3)  NOT NULL,
    PrecoUnitario       DECIMAL(18,4)  NOT NULL,
    DataEmissao         DATE           NOT NULL,
    DataEntregaPrevista DATE           NOT NULL,
    DataAtualizacao     DATETIME2(0)   NOT NULL,
    CONSTRAINT UQ_PedidosCompra_PedidoItem UNIQUE (Pedido, Item)
);
CREATE TABLE dbo.MovimentosEstoque (
    IdMovimento       INT            NOT NULL CONSTRAINT PK_MovimentosEstoque PRIMARY KEY,
    DataMovimento     DATETIME2(0)   NOT NULL,
    IdMaterial        INT            NOT NULL CONSTRAINT FK_Mov_Material REFERENCES dbo.Materiais(IdMaterial),
    TipoMovimento     VARCHAR(7)     NOT NULL CONSTRAINT CK_Mov_Tipo CHECK (TipoMovimento IN ('ENTRADA','SAIDA','AJUSTE')),
    Quantidade        DECIMAL(18,3)  NOT NULL,
    CentroCusto       NVARCHAR(40)   NOT NULL,
    DataAtualizacao   DATETIME2(0)   NOT NULL
);
-- Índices na coluna de marca d'água (carga incremental)
CREATE INDEX IX_Materiais_DataAtualizacao ON dbo.Materiais(DataAtualizacao);
CREATE INDEX IX_Fornecedores_DataAtualizacao ON dbo.Fornecedores(DataAtualizacao);
CREATE INDEX IX_PedidosCompra_DataAtualizacao ON dbo.PedidosCompra(DataAtualizacao);
CREATE INDEX IX_MovimentosEstoque_DataAtualizacao ON dbo.MovimentosEstoque(DataAtualizacao);
GO
PRINT 'Banco ERP_Almoxarifado e tabelas criados.';
