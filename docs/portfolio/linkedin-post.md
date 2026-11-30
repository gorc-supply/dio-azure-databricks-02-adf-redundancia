# Rascunho: post no LinkedIn

> Publicar depois de conferir o README no GitHub. Trocar `[VALOR REAL]` pelo custo do Cost Management (rodar `bash scripts/cloudshell/06_cost_report.sh` no dia seguinte) ou manter "menos de R$ 1 de crédito", que é a estimativa. Imagem sugerida: `images/07-pipeline-master.png` ou `images/13-azure-sql-log.png`.

---

Segundo desafio da série de Azure Databricks da DIO: tirar dados de um SQL Server "on-premises" e levar para um Data Lake, com o Azure Data Factory.

O on-premises foi o meu próprio PC, com um ERP de almoxarifado fictício: materiais com classe ABC e ponto de pedido, fornecedores com lead time, pedidos de compra e movimentos de estoque. O banco não tem porta aberta para a internet, então quem faz a ponte é o Self-hosted Integration Runtime, um agente instalado do lado de dentro que só faz conexão de saída.

O que eu quis mostrar não foi "copiei uma tabela", foi o processo em volta:

• uma tabela de controle no Azure SQL decide o que copiar, como o MRP que lê o cadastro e gera as ordens
• cada cópia grava linhas lidas e gravadas num log, como rastreabilidade de lote
• camada raw com um arquivo por lote e por dia, e camada bronze padronizada, como cadastro saneado
• se as contagens não batem, o pipeline falha de propósito e o alerta dispara (testei: chegou em dois minutos)
• nenhuma senha em arquivo: Key Vault, identidade gerenciada e Azure SQL só com login Microsoft Entra

A parte que mais me ensinou foi a de performance. Paralelizei a cópia com 4 sessões e partição dinâmica e... não mudou nada mensurável. Com 8 mil linhas, a transferência leva 3 segundos; o resto é fila e overhead. A mesma configuração, rodada duas vezes, variou mais do que a diferença entre as configurações. Escrevi isso no README em vez de inventar um ganho.

Custo do desafio: [VALOR REAL], tudo apagado no mesmo dia. Sem Data Flow: a padronização foi feita no mapeamento da própria Copy.

Repositório com scripts, templates, evidências e prints: https://github.com/gorc-supply/dio-azure-databricks-02-adf-redundancia

#Azure #DataFactory #EngenhariaDeDados #SupplyChain #DIO
