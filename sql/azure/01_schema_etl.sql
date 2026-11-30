-- Azure SQL Database (oferta gratuita): banco de CONTROLE e AUDITORIA do processo.
--   etl.ControleTabelas  -> lista de tabelas que o pipeline copia (dirige o ForEach). É o "MRP" do pipeline.
--   etl.LogExecucao      -> uma linha por cópia (raw, bronze) e uma por execução do pl_master. Rastreabilidade de lote.
-- Idempotente. Rodado por scripts/cloudshell/03_azure_sql.sh com autenticação Microsoft Entra.
SET NOCOUNT ON;
IF SCHEMA_ID(N'etl') IS NULL EXEC (N'CREATE SCHEMA etl AUTHORIZATION dbo;');
GO

IF OBJECT_ID(N'etl.ControleTabelas') IS NULL
CREATE TABLE etl.ControleTabelas (
    IdTabela          INT            IDENTITY(1,1) CONSTRAINT PK_ControleTabelas PRIMARY KEY,
    SchemaOrigem      SYSNAME        NOT NULL,
    TabelaOrigem      SYSNAME        NOT NULL,
    NomeBronze        VARCHAR(64)    NOT NULL,          -- nome padronizado (snake_case) na camada bronze
    ColunaParticao    SYSNAME        NOT NULL,          -- coluna inteira usada no particionamento DynamicRange
    ColunaMarcaDagua  SYSNAME        NOT NULL,          -- DataAtualizacao: base para carga incremental (bônus)
    UltimaMarcaDagua  DATETIME2(0)   NULL,
    Ativa             BIT            NOT NULL CONSTRAINT DF_Controle_Ativa DEFAULT (1),
    Ordem             INT            NOT NULL,
    MapeamentoBronze  NVARCHAR(MAX)  NOT NULL CONSTRAINT CK_Controle_Mapeamento CHECK (ISJSON(MapeamentoBronze) = 1),
    DataAtualizacao   DATETIME2(0)   NOT NULL CONSTRAINT DF_Controle_DataAtualizacao DEFAULT (SYSUTCDATETIME()),
    CONSTRAINT UQ_ControleTabelas_Origem UNIQUE (SchemaOrigem, TabelaOrigem)
);
GO

IF OBJECT_ID(N'etl.LogExecucao') IS NULL
CREATE TABLE etl.LogExecucao (
    IdLog             BIGINT         IDENTITY(1,1) CONSTRAINT PK_LogExecucao PRIMARY KEY,
    DataHoraUtc       DATETIME2(3)   NOT NULL CONSTRAINT DF_Log_DataHora DEFAULT (SYSUTCDATETIME()),
    Pipeline          VARCHAR(100)   NOT NULL,
    RunIdPipeline     VARCHAR(64)    NOT NULL,
    RunIdMaster       VARCHAR(64)    NOT NULL,           -- liga todas as cópias de uma mesma carga (o "lote")
    Camada            VARCHAR(10)    NOT NULL CONSTRAINT CK_Log_Camada CHECK (Camada IN ('raw','bronze','master')),
    Tabela            VARCHAR(128)   NULL,
    LinhasLidas       BIGINT         NULL,
    LinhasGravadas    BIGINT         NULL,
    BytesLidos        BIGINT         NULL,
    BytesGravados     BIGINT         NULL,
    DuracaoSeg        INT            NULL,
    ThroughputKBps    DECIMAL(18,3)  NULL,
    ParallelCopies    INT            NULL,
    FilaSeg           INT            NULL,               -- tempo em fila (no Self-hosted IR, na cópia raw)
    TransferenciaSeg  INT            NULL,
    Status            VARCHAR(20)    NOT NULL CONSTRAINT CK_Log_Status CHECK (Status IN ('Sucesso','Falha','Divergente')),
    Mensagem          NVARCHAR(4000) NULL,
    Arquivo           NVARCHAR(400)  NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_Log_RunIdMaster')
    CREATE INDEX IX_Log_RunIdMaster ON etl.LogExecucao (RunIdMaster, Camada, Tabela);
GO

-- Registra o resultado de uma atividade Copy (chamada pela atividade Stored Procedure do ADF)
CREATE OR ALTER PROCEDURE etl.usp_RegistrarCopia
    @Pipeline VARCHAR(100), @RunIdPipeline VARCHAR(64), @RunIdMaster VARCHAR(64), @Camada VARCHAR(10),
    @Tabela VARCHAR(128), @LinhasLidas BIGINT = NULL, @LinhasGravadas BIGINT = NULL,
    @BytesLidos BIGINT = NULL, @BytesGravados BIGINT = NULL, @DuracaoSeg INT = NULL,
    @ThroughputKBps DECIMAL(18,3) = NULL, @ParallelCopies INT = NULL, @FilaSeg INT = NULL,
    @TransferenciaSeg INT = NULL, @Status VARCHAR(20), @Mensagem NVARCHAR(4000) = NULL, @Arquivo NVARCHAR(400) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    INSERT INTO etl.LogExecucao (Pipeline, RunIdPipeline, RunIdMaster, Camada, Tabela, LinhasLidas, LinhasGravadas,
        BytesLidos, BytesGravados, DuracaoSeg, ThroughputKBps, ParallelCopies, FilaSeg, TransferenciaSeg, Status, Mensagem, Arquivo)
    VALUES (@Pipeline, @RunIdPipeline, @RunIdMaster, @Camada, @Tabela, @LinhasLidas, @LinhasGravadas,
        @BytesLidos, @BytesGravados, @DuracaoSeg, @ThroughputKBps, @ParallelCopies, @FilaSeg, @TransferenciaSeg,
        @Status, LEFT(@Mensagem, 4000), @Arquivo);
END
GO

-- Compara, por tabela, linhas lidas x gravadas em cada camada e raw gravado x bronze lido.
-- Devolve 1 linha: Divergencias (int) e Detalhe (texto). @ForcarDivergencia = 1 simula um problema
-- para testar a falha proposital do pipeline e o alerta, sem estragar dado nenhum.
CREATE OR ALTER PROCEDURE etl.usp_ValidarCarga
    @RunIdMaster VARCHAR(64), @ForcarDivergencia BIT = 0
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @r TABLE (Tabela VARCHAR(128), Problema NVARCHAR(400));

    WITH ativas AS (SELECT TabelaOrigem AS Tabela FROM etl.ControleTabelas WHERE Ativa = 1),
    raw AS (SELECT Tabela, SUM(LinhasLidas) AS Lidas, SUM(LinhasGravadas) AS Gravadas, COUNT(*) AS Registros
            FROM etl.LogExecucao WHERE RunIdMaster = @RunIdMaster AND Camada = 'raw' AND Status = 'Sucesso' GROUP BY Tabela),
    bronze AS (SELECT Tabela, SUM(LinhasLidas) AS Lidas, SUM(LinhasGravadas) AS Gravadas, COUNT(*) AS Registros
            FROM etl.LogExecucao WHERE RunIdMaster = @RunIdMaster AND Camada = 'bronze' AND Status = 'Sucesso' GROUP BY Tabela)
    INSERT INTO @r (Tabela, Problema)
    SELECT a.Tabela,
           CASE WHEN r.Tabela IS NULL THEN N'sem cópia raw com sucesso'
                WHEN b.Tabela IS NULL THEN N'sem cópia bronze com sucesso'
                WHEN r.Lidas <> r.Gravadas THEN CONCAT(N'raw: lidas ', r.Lidas, N' x gravadas ', r.Gravadas)
                WHEN b.Lidas <> b.Gravadas THEN CONCAT(N'bronze: lidas ', b.Lidas, N' x gravadas ', b.Gravadas)
                WHEN r.Gravadas <> b.Lidas THEN CONCAT(N'raw gravou ', r.Gravadas, N' mas bronze leu ', b.Lidas)
           END
    FROM ativas a
    LEFT JOIN raw r ON r.Tabela = a.Tabela
    LEFT JOIN bronze b ON b.Tabela = a.Tabela
    WHERE r.Tabela IS NULL OR b.Tabela IS NULL OR r.Lidas <> r.Gravadas OR b.Lidas <> b.Gravadas OR r.Gravadas <> b.Lidas;

    IF @ForcarDivergencia = 1
        INSERT INTO @r VALUES ('(teste)', N'divergência forçada por parâmetro para testar a falha proposital e o alerta');

    SELECT COUNT(*) AS Divergencias,
           COALESCE(STRING_AGG(CONCAT(Tabela, N': ', Problema), N' | '), N'contagens conferem em todas as tabelas') AS Detalhe
    FROM @r;
END
GO

-- Linha-resumo da execução do pl_master (sucesso ou divergência). @RunIdPipeline é a execução do master;
-- @RunIdMaster é o lote validado (igual ao anterior numa carga nova; diferente numa revalidação).
CREATE OR ALTER PROCEDURE etl.usp_RegistrarMaster
    @Pipeline VARCHAR(100), @RunIdPipeline VARCHAR(64), @RunIdMaster VARCHAR(64), @Status VARCHAR(20), @Mensagem NVARCHAR(4000) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    INSERT INTO etl.LogExecucao (Pipeline, RunIdPipeline, RunIdMaster, Camada, Tabela, LinhasLidas, LinhasGravadas, Status, Mensagem)
    SELECT @Pipeline, @RunIdPipeline, @RunIdMaster, 'master', NULL,
           SUM(CASE WHEN Camada = 'raw' THEN LinhasLidas END),
           SUM(CASE WHEN Camada = 'bronze' THEN LinhasGravadas END),
           @Status, LEFT(@Mensagem, 4000)
    FROM etl.LogExecucao WHERE RunIdMaster = @RunIdMaster AND Camada IN ('raw','bronze') AND Status = 'Sucesso';
END
GO
PRINT 'Schema etl pronto.';
