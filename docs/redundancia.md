# Redundância: os dois sentidos da palavra neste projeto

O desafio fala em "redundância de arquivos". No projeto, a palavra tem dois significados, e vale separar: um é o que **eu construí** (a cópia dos dados do ERP para o lake) e o outro é o que **o Azure oferece** para proteger esse lake (as opções de replicação do storage).

## 1. A cópia do ERP local para o lake

O SQL Server do almoxarifado roda numa máquina só. Se o disco dela morre ou alguém apaga uma tabela, o histórico vai junto. O pipeline cria uma segunda cópia, fora dessa máquina, com três propriedades que um backup comum de banco não dá:

- **Histórico por data.** A raw guarda um arquivo por tabela **por lote**, em `raw/erp_almoxarifado/<tabela>/ano=AAAA/mes=MM/dia=DD/<tabela>_<runid>.txt`. Rodando todo dia, dá para responder "como estava o cadastro de materiais no dia 12?" sem restaurar backup nenhum. O banco de origem só sabe responder "como está agora".
- **Formato aberto.** Texto delimitado, legível por qualquer ferramenta, sem depender da versão do SQL Server. A bronze é o mesmo dado padronizado (UTF-8 sem BOM, `;`, nomes em snake_case, tipos validados), pronto para Spark/Databricks.
- **Prova de integridade.** Cada cópia registra linhas lidas e gravadas em `etl.LogExecucao`, e o `pl_master` só termina verde se as contagens baterem em todas as camadas. Uma cópia de segurança que ninguém confere é só uma esperança.

O que essa cópia **não** é: ela não substitui o backup do banco (não guarda índices, permissões, log de transações nem permite point-in-time restore) e, como roda uma vez por lote, o que mudar no ERP entre dois lotes não está protegido. É a mesma diferença entre o inventário rotativo e o livro de movimentação no almoxarifado: um tira a foto, o outro registra cada lançamento.

## 2. A redundância do próprio storage

Dentro do Azure, cada conta de storage escolhe quantas cópias físicas dos dados manter e onde. Pelo Microsoft Learn ([Azure Storage redundancy](https://learn.microsoft.com/azure/storage/common/storage-redundancy)):

| Opção | Onde ficam as cópias | Durabilidade anual | Aguenta perder... | Preço Hot, Brazil South (R$/GB/mês) | Relativo ao LRS |
|---|---|---|---|---:|---:|
| **LRS** | 3 cópias num único datacenter da região | ≥ 11 noves | um disco ou servidor | 0,1774 | 1,0× |
| **ZRS** | 3 cópias em 3 zonas de disponibilidade da região | ≥ 12 noves | um datacenter inteiro | 0,2188 | 1,2× |
| **GRS** | LRS na região + 3 cópias assíncronas na região pareada | ≥ 16 noves | a região inteira (com failover) | 0,3494 | 2,0× |
| **RA-GRS** | como GRS, com leitura na secundária a qualquer hora | ≥ 16 noves | a região, e ainda lê durante a falha | 0,4462 | 2,5× |
| **GZRS** | ZRS na região + cópia assíncrona na pareada | ≥ 16 noves | um datacenter sem failover; a região com failover | 0,4166 | 2,3× |
| **RA-GZRS** | como GZRS, com leitura na secundária | ≥ 16 noves | tudo acima, com leitura durante a falha | 0,5172 | 2,9× |

Preços: Azure Retail Prices API, consultada em 29/11/2026, primeira faixa de armazenamento de conta com namespace hierárquico ([evidencias/precos-retail-api.txt](../evidencias/precos-retail-api.txt)). Não incluem transações nem a transferência de geo-replicação, que as opções GRS/GZRS também cobram.

Três detalhes que a tabela esconde:

- **Replicação geográfica é assíncrona.** Numa falha da região primária, o que foi gravado nos últimos minutos e ainda não chegou à secundária pode se perder (o RPO não tem SLA). E, sem a variante RA-, a secundária só fica acessível depois de um failover, que converte a conta para LRS na nova região.
- **A região secundária não é escolhida por mim**, é a região pareada da primária.
- **Redundância não protege contra erro humano.** Se o pipeline sobrescrever um arquivo errado, a sobrescrita é replicada para todas as cópias. Para isso existem soft delete, versionamento de blobs e políticas de imutabilidade, que são outra camada de proteção.

## Por que usei LRS aqui

1. **Os dados são recriáveis.** A origem ainda existe e o pipeline recria raw e bronze em um minuto. Perder o lake custaria uma execução, não informação.
2. **O lake vive algumas horas.** O grupo é apagado no mesmo dia. Pagar o dobro por proteção geográfica de um laboratório que não vai durar até o fim da tarde não faz sentido.
3. **O prompt proíbe GRS/RA-GRS**, justamente por custo.
4. **LRS ainda são 3 cópias.** Um disco que falhar não leva nada.

## O que eu escolheria num ambiente de verdade

Para um lake com o histórico de movimentação de um almoxarifado real, onde a raw vira a memória da empresa:

- **ZRS** na camada raw, porque ela passa a ser o único lugar com o histórico diário (a origem só tem o estado atual). Custa 20% a mais e aguenta a perda de um datacenter sem intervenção.
- **Soft delete e versionamento** de blobs ligados na raw, contra apagamento e sobrescrita acidental.
- **LRS** na bronze e nas camadas seguintes, que podem ser recalculadas a partir da raw.
- **GZRS** só se houver exigência formal de continuidade diante da perda da região inteira. Para dados de estoque, um RTO de algumas horas costuma ser aceitável, e a ZRS cobre a falha mais provável.

É a lógica do estoque de segurança: o tamanho da proteção depende do custo da falta, não do medo dela. Material classe A, com ruptura cara, ganha estoque de segurança maior; um item C fácil de repor, não. Aqui a raw é o item A e a bronze é o item C.
