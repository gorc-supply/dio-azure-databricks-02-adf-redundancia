-- Carrega etl.ControleTabelas: as 4 tabelas do ERP e o mapeamento raw -> bronze de cada uma.
-- O mapeamento é um TabularTranslator do ADF (JSON) montado a partir da lista de colunas abaixo:
--   nome original (PascalCase) -> nome padronizado (snake_case) + tipo usado na conversão.
-- A conversão de tipo é o que "valida" a bronze: um número ou data que não converte faz a Copy falhar.
-- As 3 colunas de linhagem (_run_id, _carregado_em_utc, _arquivo_raw) vêm de additionalColumns da Copy.
-- Idempotente (MERGE). Para desligar uma tabela: UPDATE etl.ControleTabelas SET Ativa = 0 WHERE ...
SET NOCOUNT ON;
DECLARE @col TABLE (Tabela SYSNAME, Ordem INT, Origem SYSNAME, Destino VARCHAR(64), Tipo VARCHAR(20));
INSERT INTO @col VALUES
 ('Materiais',1,'IdMaterial','id_material','Int32'), ('Materiais',2,'CodMaterial','cod_material','String'),
 ('Materiais',3,'Descricao','descricao','String'), ('Materiais',4,'Unidade','unidade','String'),
 ('Materiais',5,'ClasseABC','classe_abc','String'), ('Materiais',6,'PontoPedido','ponto_pedido','Int32'),
 ('Materiais',7,'EstoqueSeguranca','estoque_seguranca','Int32'), ('Materiais',8,'DataAtualizacao','data_atualizacao','DateTime'),

 ('Fornecedores',1,'IdFornecedor','id_fornecedor','Int32'), ('Fornecedores',2,'CodFornecedor','cod_fornecedor','String'),
 ('Fornecedores',3,'RazaoSocial','razao_social','String'), ('Fornecedores',4,'UF','uf','String'),
 ('Fornecedores',5,'LeadTimeMedioDias','lead_time_medio_dias','Int32'), ('Fornecedores',6,'DataAtualizacao','data_atualizacao','DateTime'),

 ('PedidosCompra',1,'IdPedidoItem','id_pedido_item','Int32'), ('PedidosCompra',2,'Pedido','pedido','Int64'),
 ('PedidosCompra',3,'Item','item','Int32'), ('PedidosCompra',4,'IdMaterial','id_material','Int32'),
 ('PedidosCompra',5,'IdFornecedor','id_fornecedor','Int32'), ('PedidosCompra',6,'Quantidade','quantidade','Decimal'),
 ('PedidosCompra',7,'PrecoUnitario','preco_unitario','Decimal'), ('PedidosCompra',8,'DataEmissao','data_emissao','DateTime'),
 ('PedidosCompra',9,'DataEntregaPrevista','data_entrega_prevista','DateTime'), ('PedidosCompra',10,'DataAtualizacao','data_atualizacao','DateTime'),

 ('MovimentosEstoque',1,'IdMovimento','id_movimento','Int32'), ('MovimentosEstoque',2,'DataMovimento','data_movimento','DateTime'),
 ('MovimentosEstoque',3,'IdMaterial','id_material','Int32'), ('MovimentosEstoque',4,'TipoMovimento','tipo_movimento','String'),
 ('MovimentosEstoque',5,'Quantidade','quantidade','Decimal'), ('MovimentosEstoque',6,'CentroCusto','centro_custo','String'),
 ('MovimentosEstoque',7,'DataAtualizacao','data_atualizacao','DateTime');

-- colunas de linhagem, iguais para todas as tabelas
INSERT INTO @col SELECT t.Tabela, 100 + l.n, l.c, l.c, 'String'
FROM (SELECT DISTINCT Tabela FROM @col) t
CROSS JOIN (VALUES (1,'_run_id'), (2,'_carregado_em_utc'), (3,'_arquivo_raw')) l(n, c);

DECLARE @src TABLE (SchemaOrigem SYSNAME, TabelaOrigem SYSNAME, NomeBronze VARCHAR(64), ColunaParticao SYSNAME, Ordem INT);
INSERT INTO @src VALUES
 ('dbo','Materiais','materiais','IdMaterial',1),
 ('dbo','Fornecedores','fornecedores','IdFornecedor',2),
 ('dbo','PedidosCompra','pedidos_compra','IdPedidoItem',3),
 ('dbo','MovimentosEstoque','movimentos_estoque','IdMovimento',4);

WITH m AS (
  SELECT Tabela,
    N'{"type":"TabularTranslator","typeConversion":true,"typeConversionSettings":{"allowDataTruncation":false,'
    + N'"treatBooleanAsNumber":false,"dateTimeFormat":"yyyy-MM-dd HH:mm:ss","culture":"en-US"},"mappings":['
    + STRING_AGG(CAST(CONCAT(N'{"source":{"name":"', Origem, N'","type":"', Tipo, N'"},"sink":{"name":"', Destino, N'"}}') AS NVARCHAR(MAX)), N',')
        WITHIN GROUP (ORDER BY Ordem)
    + N']}' AS Mapeamento
  FROM @col GROUP BY Tabela)
MERGE etl.ControleTabelas AS t
USING (SELECT s.*, m.Mapeamento FROM @src s JOIN m ON m.Tabela = s.TabelaOrigem) AS s
   ON t.SchemaOrigem = s.SchemaOrigem AND t.TabelaOrigem = s.TabelaOrigem
WHEN MATCHED THEN UPDATE SET NomeBronze = s.NomeBronze, ColunaParticao = s.ColunaParticao, ColunaMarcaDagua = 'DataAtualizacao',
     Ordem = s.Ordem, MapeamentoBronze = s.Mapeamento, Ativa = 1, DataAtualizacao = SYSUTCDATETIME()
WHEN NOT MATCHED THEN INSERT (SchemaOrigem, TabelaOrigem, NomeBronze, ColunaParticao, ColunaMarcaDagua, Ordem, MapeamentoBronze)
     VALUES (s.SchemaOrigem, s.TabelaOrigem, s.NomeBronze, s.ColunaParticao, 'DataAtualizacao', s.Ordem, s.Mapeamento);

SELECT IdTabela, SchemaOrigem, TabelaOrigem, NomeBronze, ColunaParticao, Ativa, Ordem,
       (SELECT COUNT(*) FROM OPENJSON(MapeamentoBronze, '$.mappings')) AS ColunasMapeadas
FROM etl.ControleTabelas ORDER BY Ordem;
