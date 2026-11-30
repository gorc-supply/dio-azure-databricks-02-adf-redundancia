# Redundância de arquivos com Azure Data Factory: do SQL Server local ao Data Lake

> **Série DIO Azure Databricks:** [1 · custos](https://github.com/gorc-supply/dio-azure-databricks-01-adf-custos) · **2 · redundância** (este) · [3 · notebooks e DevOps](https://github.com/gorc-supply/dio-azure-databricks-03-notebooks-devops) · [4 · ADF no Azure DevOps](https://github.com/gorc-supply/dio-azure-databricks-04-adf-devops)

DIO · Azure Databricks · Desafio 2

> **In English.** Second challenge of a DIO series on Azure Databricks. I simulated a warehouse ERP on a local SQL Server (my own PC), connected it to Azure Data Factory through a Self-hosted Integration Runtime and built three metadata-driven pipelines that copy every table into an ADLS Gen2 lake as `.txt` files, first as a faithful raw copy partitioned by date and then as a standardized bronze layer, with row-count validation, an audit log in a free-tier Azure SQL Database, a deliberate failure that fires an alert, and a small performance experiment. Everything is code (ARM, ADF JSON, Bash, PowerShell, T-SQL) and was deployed, run and torn down on the same day, for about R$ 1 of trial credit.

Primeiro desafio da série: [dio-azure-databricks-01-adf-custos](https://github.com/gorc-supply/dio-azure-databricks-01-adf-custos) (Data Factory com governança de custos).

## O desafio e o cenário

A DIO pediu um processo de redundância de arquivos com o Azure Data Factory: conectar um ambiente on-premises por Integration Runtime, usar bancos SQL (local e no Azure), criar linked services, datasets e pipelines que levem uma tabela SQL local para o Data Lake em arquivos `.txt` organizados em camadas, e tratar de validação, publicação, execução e performance.

Eu venho de almoxarifado e MRP na indústria automotiva, então o "on-premises" virou um ERP de almoxarifado fictício: cadastro de materiais com classe ABC, ponto de pedido e estoque de segurança, fornecedores com lead time, pedidos de compra no formato de número do SAP (`45000xxxxx`, itens 10, 20, 30) e movimentos de estoque por centro de custo. São quatro tabelas e 11.385 linhas, geradas em Python com semente fixa ([onprem/data/generate.py](onprem/data/generate.py)). Nenhum nome de empresa é real.

O SQL Server é um SQL Server 2022 Express rodando no meu próprio PC, sem nenhuma porta aberta para a internet. É exatamente a situação em que o Self-hosted Integration Runtime faz sentido: o ADF não alcança o banco, então um agente instalado do lado de dentro faz a ponte, sempre por conexão de saída.

## Arquitetura

```mermaid
flowchart LR
    subgraph PC["Meu PC (on-premises)"]
        SQL[("SQL Server 2022 Express<br/>ERP_Almoxarifado")]
        IR["Self-hosted IR"]
        SQL -- "login só de leitura" --> IR
    end
    subgraph BRS["Azure · Brazil South"]
        ADF["Data Factory<br/>(identidade gerenciada)"]
        KV["Key Vault"]
        RAW["ADLS Gen2 · raw<br/>.txt por lote e por dia"]
        BRONZE["ADLS Gen2 · bronze<br/>.txt padronizado"]
        AL["Alerta: falha de pipeline"] --> AG["Action Group (e-mail)"]
    end
    subgraph CUS["Azure · Central US"]
        ASQL[("Azure SQL gratuito<br/>controle + log")]
    end
    IR == "Copy (Self-hosted IR)" ==> RAW
    RAW == "Copy (Azure IR)" ==> BRONZE
    ADF -. senha .-> KV
    ADF -. "lista de tabelas / log" .-> ASQL
    ADF -. métricas .-> AL
    IR --- ADF
```

O Azure SQL está em Central US porque Brazil South recusa criar servidor SQL nesta assinatura de avaliação ("Subscriptions are restricted from provisioning in this region"). Descobri isso consultando a API de capacidades antes de escrever o template, e não com um deploy quebrado. Como ali só ficam a lista de tabelas e o log, nenhum dado do ERP sai do Brasil ([ADR-001](docs/decisions/ADR-001-regioes.md)). A versão detalhada, com os três pipelines e a tabela de segurança, está em [docs/arquitetura.md](docs/arquitetura.md).

## Passo a passo

Tudo foi feito por código e o portal serviu para conferir. A ordem de execução está em [Como reproduzir](#como-reproduzir).

### 1. O ambiente local

O `winget install Microsoft.SQLServer.2022.Express` falhou: em Windows pt-BR, o instalador baixa a mídia em português e chama o setup em inglês, que recusa. Rodei o setup da mídia já baixada, em modo silencioso ([00_install_sqlexpress.ps1](onprem/sql/00_install_sqlexpress.ps1)), com autenticação mista, TCP na porta 1433 e um `sa` com senha aleatória descartada e depois desabilitado. O banco tem chave primária, chave estrangeira, `CHECK` e um índice na coluna `DataAtualizacao` de cada tabela, pensando em carga incremental.

O ADF entra com o login `adf_leitura`, que só tem `db_datareader` e `DENY` de escrita. A senha desse login nunca existiu em arquivo: ela é gerada em memória, gravada primeiro no Key Vault e só depois aplicada no SQL Server ([rotate-reader-password.ps1](onprem/sql/rotate-reader-password.ps1)).

![Tabelas do banco local com contagem de linhas e uma amostra de movimentos](images/14-sql-onprem.png)
*O "ERP" local: quatro tabelas no SQL Server Express desta máquina, consultadas pelo `sqlcmd`.*

### 2. O Self-hosted Integration Runtime

Instalei o IR 5.72 pelo winget e registrei o nó por script ([register-ir.ps1](onprem/ir/register-ir.ps1)). A chave de autenticação é lida pelo `az` dentro do próprio processo elevado e vai direto para o `dmgcmd`, sem aparecer na tela, em arquivo ou em log. Um detalhe que não estava nos tutoriais antigos: as versões novas do IR bloqueiam conexão com `localhost` por padrão. Como aqui o banco e o IR estão na mesma máquina, liberei com `dmgcmd -EnableLocalMachineAccess`. Em produção, o próprio Microsoft Learn recomenda o IR numa máquina separada da origem.

![Integration runtimes no ADF Studio com o Self-hosted em Running](images/02-ir-self-hosted.png)
*No ADF Studio, o `shir-erp-almoxarifado` aparece como Self-Hosted, Running, versão 5.72.*

![Serviço do IR rodando nesta máquina e status visto pelo Data Factory](images/03-ir-local.png)
*O mesmo IR visto dos dois lados: o serviço `DIAHostService` rodando no PC e o nó Online no Data Factory.*

### 3. A infraestrutura

Um template ARM ([azuredeploy.json](infra/arm/azuredeploy.json)) cria tudo de uma vez: Data Factory com identidade gerenciada, o recurso lógico do IR, a conta ADLS Gen2 (Standard, LRS, Hot, namespace hierárquico) com os contêineres `raw` e `bronze`, o Key Vault com RBAC, o Azure SQL na oferta gratuita (`useFreeLimit = true`, pausa automática ao esgotar a franquia), as atribuições de função, o alerta, o Action Group e um budget de R$ 15 para o grupo. O script roda `validate` e `what-if` antes de criar ([02_deploy_infra.sh](scripts/cloudshell/02_deploy_infra.sh)); o what-if mostrou 17 criações e nenhuma alteração em recurso existente.

![Grupo de recursos com os sete recursos e as sete tags](images/01-grupo-recursos-tags.png)
*O grupo do desafio com as tags da série (inclusive `expira-em`) e os recursos em Brazil South e Central US.*

O Azure SQL tem dois papéis no processo. A `etl.ControleTabelas` diz quais tabelas copiar e como mapear cada coluna para a bronze. A `etl.LogExecucao` guarda uma linha por cópia, com linhas lidas e gravadas, bytes, duração, fila no IR e status. Para criar esse schema, o script abre uma regra de firewall só para o meu IP, roda o T-SQL e remove a regra, mesmo se algo falhar no meio ([03_azure_sql.sh](scripts/cloudshell/03_azure_sql.sh)).

### 4. Linked services

Os artefatos do ADF estão em JSON em [adf/](adf/), na mesma estrutura de pastas que a integração Git do ADF usa, e são implantados por script ([04_deploy_adf.sh](scripts/cloudshell/04_deploy_adf.sh)).

![Linked services no ADF Studio](images/04-linked-services.png)
*Quatro conexões e nenhuma senha nelas: Key Vault, SQL Server local (pelo IR, senha lida do Key Vault), Azure SQL (identidade gerenciada) e ADLS Gen2 (identidade gerenciada).*

### 5. Datasets parametrizados

São só três datasets para quatro tabelas e duas camadas: um para "qualquer tabela do SQL Server" (schema e tabela por parâmetro), um para o banco de controle e um para "qualquer arquivo texto no lake", com camada, pasta, arquivo, delimitador e codificação por parâmetro.

![Dataset ds_lake_delimitado com seus parâmetros](images/05-datasets.png)
*O `ds_lake_delimitado` serve à raw (`|`, UTF-8) e à bronze (`;`, UTF-8 sem BOM) só trocando parâmetros.*

### 6. Pipelines

- **`pl_onprem_para_raw`**: Lookup na tabela de controle, ForEach paralelo e, para cada tabela, uma Copy do SQL Server local para `raw/erp_almoxarifado/<Tabela>/ano=AAAA/mes=MM/dia=DD/<Tabela>_<runid>.txt`, seguida de um Stored Procedure que grava as métricas da cópia no log.
- **`pl_raw_para_bronze`**: lê o arquivo raw do mesmo lote e grava `bronze/erp_almoxarifado/<tabela>/<tabela>.txt`. Sem Data Flow: renomear colunas, converter tipos e acrescentar linhagem é trabalho do mapeamento da própria Copy.
- **`pl_master`**: chama os dois, confere com Get Metadata se cada arquivo raw e bronze existe e não está vazio, compara as contagens e registra o lote. Também tem um modo "só revalidar", que audita um lote já carregado sem copiar de novo.

![Canvas do pl_onprem_para_raw](images/06-pipeline-onprem-raw.png)
*Lookup na tabela de controle e ForEach; dentro dele, Copy, log de sucesso, log de falha e uma atividade Fail.*

![Canvas do pl_master](images/07-pipeline-master.png)
*Orquestração, validação de arquivos, validação de contagens e o desvio para a falha proposital.*

### 7. Validação e publicação

Este factory não tem integração Git, então trabalha no modo **live**: o que é implantado já está publicado. No Studio com Git, as edições ficam num branch (modo de edição) e só viram a versão que roda depois do **Publish**, que gera os templates ARM no branch `adf_publish`. Implantar como código, como fiz, pula o Publish do Studio: o script faz `PUT` de cada artefato na API do Resource Manager. A vantagem é que o repositório é a fonte da verdade, e não o que alguém clicou no navegador. Em troca, a validação vira responsabilidade minha. Antes de qualquer execução, o script relê cada artefato publicado, e o "Validate all" do Studio confirma que não há referência quebrada nem expressão inválida.

![Resultado do Validate all sem erros](images/08-validar-tudo.png)
*"Validate all" no Studio: nenhum erro nos 3 pipelines, 3 datasets e 4 linked services.*

### 8. Execução

O desafio permitia no máximo 10 execuções de pipeline, contando as filhas que o `pl_master` dispara. Para não estourar, o [05_run_pipeline.sh](scripts/cloudshell/05_run_pipeline.sh) conta as execuções que já existem no factory e se recusa a disparar além do teto. Usei 8:

| # | O que | Execuções | Resultado |
|---|---|---:|---|
| 1 | `pl_master`, carga completa | 2 | falhou: a Copy não aceita `quoteAllText = false` no sink |
| 2 | `pl_onprem_para_raw` avulso (linha de base do experimento) | 1 | sucesso |
| 3 | `pl_master`, carga completa | 3 | sucesso, 8 cópias, contagens conferem |
| 4 | `pl_onprem_para_raw` com 4 sessões e partição | 1 | sucesso |
| 5 | `pl_master` revalidando o lote 3 com divergência forçada | 1 | falhou de propósito, alerta disparou |

A primeira falha foi útil. Mesmo errada, ela provou que o caminho inteiro funcionava: o IR alcançou o SQL local, a identidade gerenciada leu o Key Vault e gravou no Azure SQL, e o log registrou as quatro falhas com a mensagem do erro. Depois dela, antes de gastar a carga completa, rodei a raw sozinha e baixei um arquivo para conferir o formato das datas que a bronze ia converter.

![Monitor de execuções do ADF](images/09-monitor-execucoes.png)
*As 8 execuções no Monitor, com as duas falhas (a de configuração e a proposital).*

![Detalhes de uma atividade Copy](images/10-detalhe-copy.png)
*Detalhe da cópia de Materiais pelo Self-hosted IR até o ADLS em Brazil South: 400 linhas lidas e gravadas, 1 sessão paralela, 1 s de fila e 3 s de transferência numa cópia de 7 s. O resto é overhead (ver [performance](#performance)).*

![Contêiner raw com as pastas particionadas](images/11-datalake-raw.png)
*Raw: um arquivo por lote em `ano=2026/mes=11/dia=30`. Os três arquivos de MovimentosEstoque são as três cargas do dia.*

![Contêiner bronze com os arquivos padronizados](images/12-datalake-bronze.png)
*Bronze: um arquivo por tabela, sobrescrito a cada lote.*

![Editor de consultas do Azure SQL com etl.LogExecucao](images/13-azure-sql-log.png)
*O log no Azure SQL: falhas da primeira execução, cópias raw e bronze com métricas e a linha de cada lote do `pl_master`.*

![Cloud Shell rodando o script de setup do projeto](images/15-cloud-shell.png)
*Os mesmos scripts no Cloud Shell, em sessão efêmera sem conta de armazenamento.*

## Camadas raw e bronze

A **raw** é a cópia fiel: as mesmas colunas, com os mesmos nomes da origem, e os valores como saíram do SQL Server. Ela guarda **um arquivo por lote**, numa pasta por dia. Nada é sobrescrito; é o histórico, e é ela que faz o papel de redundância.

A **bronze** é o mesmo dado padronizado para quem vai consumir:

| | raw | bronze |
|---|---|---|
| Delimitador | `\|` | `;` |
| Codificação | UTF-8 com BOM (padrão da Copy) | UTF-8 sem BOM, que Spark e Databricks leem sem tropeçar |
| Colunas | `IdMaterial`, `DataAtualizacao`... | `id_material`, `data_atualizacao`... |
| Tipos | texto | convertidos (Int32, Int64, Decimal, DateTime): o que não converte derruba a cópia |
| Linhagem | no caminho do arquivo | colunas `_run_id`, `_carregado_em_utc`, `_arquivo_raw` |
| Retenção | todos os lotes | só o último (foto atual) |

O mapeamento de cada tabela não está no pipeline: está na coluna `MapeamentoBronze` da tabela de controle, gerada a partir de uma lista de colunas em [02_seed_controle.sql](sql/azure/02_seed_controle.sql). Para mudar um nome ou um tipo, mudo uma linha de SQL, não o pipeline.

## Validação e qualidade

Cada Copy devolve `rowsRead` e `rowsCopied`. Logo depois dela, um Stored Procedure grava esses números (e mais oito métricas) em `etl.LogExecucao`. No fim, o `pl_master` chama `etl.usp_ValidarCarga`, que compara, tabela por tabela:

1. linhas lidas × gravadas na raw;
2. linhas lidas × gravadas na bronze;
3. linhas gravadas na raw × linhas lidas na bronze (se um arquivo for truncado entre as camadas, aparece aqui).

Antes disso, um Get Metadata confere se o arquivo raw do lote e o arquivo bronze existem e têm tamanho maior que zero. Se qualquer coisa divergir, o pipeline grava o lote como `Divergente` e termina numa atividade **Fail**, com o código `DIVERGENCIA_CONTAGEM`. A falha é proposital: um pipeline que registra o problema e termina verde esconde o problema.

Para testar sem estragar dado, o `pl_master` aceita `pForcarDivergencia = true`, que acrescenta uma divergência fictícia na validação. Rodei isso uma vez, sobre o lote da carga completa: o pipeline falhou com a mensagem certa e, cerca de dois minutos depois, o alerta `PipelineFailedRuns > 0` disparou e mandou e-mail pelo Action Group. O alerta também tinha disparado, e se resolvido sozinho, na falha de configuração da primeira execução ([06-execucoes-e-alertas.txt](evidencias/06-execucoes-e-alertas.txt)).

## Performance

Resumo de [docs/performance.md](docs/performance.md). Comparei a cópia raw com 1 sessão sem particionar (duas vezes) e com 4 sessões e partição dinâmica pela chave primária. **Com esse volume, a diferença é desprezível e fica dentro do ruído**: a mesma configuração, rodada duas vezes, variou de 14 para 6 segundos na maior tabela. A transferência em si levou 2 a 4 segundos em todas as cópias, de 60 a 8.000 linhas; o resto é fila no IR, conexão e despacho. Na raw, o pipeline gastou tanto tempo no Lookup e nos Stored Procedures de log quanto nas cópias.

![Duração da Copy por tabela nas três amostras](images/performance-copia-raw.png)

Paralelizar ainda teve efeito colateral: com partição, a Copy passou a pôr aspas em todos os campos (arquivos 8% a 20% maiores) e as linhas chegaram fora de ordem. Para uma raw que promete ser cópia fiel, isso pesa contra. Paralelismo compensa quando a transferência domina, com milhões de linhas, e aí o certo seria gravar vários arquivos numa pasta, de preferência em Parquet.

## Redundância

Resumo de [docs/redundancia.md](docs/redundancia.md). "Redundância" aqui tem dois sentidos. O primeiro é o que construí: a cópia do ERP local para o lake, com histórico por dia, em formato aberto e com prova de integridade. Não substitui backup de banco, mas responde "como estava o cadastro no dia 12?" sem restaurar nada. O segundo é a replicação do próprio storage:

| | LRS | ZRS | GRS | RA-GRS | GZRS | RA-GZRS |
|---|---|---|---|---|---|---|
| Aguenta perder | um disco | um datacenter | a região (com failover) | a região, lendo durante a falha | datacenter + região | idem, lendo durante a falha |
| Preço relativo (Hot, Brazil South) | 1,0× | 1,2× | 2,0× | 2,5× | 2,3× | 2,9× |

Usei **LRS** porque o lake deste desafio é recriável em um minuto a partir da origem e vive algumas horas. Num almoxarifado de verdade, eu poria a raw em **ZRS**, com soft delete e versionamento, porque ela vira o único lugar com o histórico diário, e deixaria em LRS as camadas que podem ser recalculadas a partir dela.

## Segurança

- **Nenhuma senha em arquivo nem em linked service.** A única senha do projeto (a do login de leitura do SQL local) vive no Key Vault, e o ADF lê com a identidade gerenciada, que só tem permissão de ler segredos.
- **Azure SQL só com Microsoft Entra.** Eu sou o admin; o ADF é um usuário criado `FROM EXTERNAL PROVIDER` com `SELECT` e `EXECUTE` apenas no schema `etl`. Não existe login SQL na nuvem.
- **Storage sem chave compartilhada.** A conta foi criada com `allowSharedKeyAccess = false`: o acesso é só por Entra (ADF como Contributor, eu como Reader).
- **Firewall temporário.** O meu IP entrou no firewall do Azure SQL só durante os scripts que precisavam e saiu no fim, inclusive no caminho de erro; a evidência mostra que depois sobra só a regra dos serviços do Azure, que o Azure IR precisa.
- **Repositório limpo.** Parâmetros reais ficam em `*.local.json` ignorados; o [check-secrets.sh](scripts/check-secrets.sh) roda antes de cada push; os prints passam por máscara no DOM e por OCR ([images/VERIFICACAO.md](images/VERIFICACAO.md)).

## Custos

O ADF deste desafio custou, pela estimativa feita com o `billingReference` de cada atividade e os preços oficiais em reais, **R$ 0,95** para 8 execuções de pipeline e 107 execuções de atividade. O Azure SQL ficou na oferta gratuita. <!-- ATUALIZAR --> **Custo real medido pelo Cost Management: pendente (os dados atrasam horas; atualizo no dia seguinte).**

Dois terços do custo foram orquestração, não movimentação de dado: cada Set Variable, If e Stored Procedure conta. As escolhas que mais pesaram a favor:

- **Sem Data Flow.** A bronze inteira foi feita com mapeamento da Copy. Um Data Flow sobe um cluster Spark de no mínimo 8 vCores; dez minutos dele custariam mais que o dobro do desafio todo.
- **Sem IR gerenciado com VNet**, cuja atividade de pipeline custa 200 vezes a do Azure IR público.
- **2 DIU fixos** na cópia de nuvem e o Self-hosted IR, mais barato por hora, na cópia pesada.

Detalhes, preços e a conta linha a linha em [docs/custos.md](docs/custos.md).

## Insights

**A tabela de controle é o MRP do pipeline.** No MRP, ninguém escreve uma ordem de compra para cada material: o sistema lê o cadastro (ponto de pedido, lote, lead time) e gera as necessidades. Aqui é igual. O pipeline não sabe quais tabelas existem; ele lê a `etl.ControleTabelas` e executa o que estiver ativo, com o mapeamento que estiver cadastrado. Incluir uma tabela nova é cadastrar um material novo: um `INSERT`, sem tocar no pipeline. E, como no MRP, o resultado só é tão bom quanto o cadastro.

**O log é a rastreabilidade de lote.** Na indústria automotiva, todo lote recebido carrega um número que liga a peça na linha ao fornecedor, à nota e à inspeção. O `RunIdMaster` faz isso com os dados: cada arquivo raw tem o run id no nome, cada linha da bronze tem a coluna `_run_id`, e cada cópia está no `etl.LogExecucao` com as contagens. Se alguém perguntar de onde veio a linha 4.312 do arquivo de movimentos, a resposta sai de um `SELECT`. As falhas também ficam registradas, como uma não conformidade fica no histórico do lote.

**A bronze é a padronização de cadastro.** Todo almoxarifado conhece o problema do mesmo parafuso cadastrado três vezes com descrições diferentes. A bronze é a primeira barreira contra isso nos dados: um nome de coluna, um delimitador, uma codificação e um tipo validado para todo mundo. Uma quantidade que não converte para número não "entra torta"; ela para a cópia, como a inspeção de recebimento que segura o material fora de especificação.

**Contagem que bate não é dado certo.** As contagens conferem, mas isso só prova que nada se perdeu no caminho, não que o dado de origem está correto. É a diferença entre conferir a quantidade da nota e inspecionar a peça. O próximo nível de qualidade são regras de negócio: estoque nunca negativo, data de entrega depois da emissão, toda movimentação com material cadastrado.

## Possibilidades

- **Databricks em cima da bronze.** O próximo desafio da série é o lugar natural para as camadas seguintes: **silver** em Delta Lake, com tipos, chaves e deduplicação, e **gold** com o que interessa ao almoxarifado, como cobertura de estoque em dias (saldo ÷ consumo médio), materiais abaixo do ponto de pedido, curva ABC recalculada pelo consumo real e lead time real × cadastrado por fornecedor.
- **Carga incremental.** A estrutura já está pronta (a `DataAtualizacao` indexada em todas as tabelas e a coluna `UltimaMarcaDagua` no controle), mas não rodei para não estourar o teto de execuções. O passo seguinte é o padrão de marca d'água: copiar só `DataAtualizacao > UltimaMarcaDagua` e atualizar a marca no fim. Para pegar também exclusões, o caminho é **Change Data Capture** no SQL Server, ou o próprio recurso de CDC do ADF.
- **Parquet na raw**, em vez de texto, quando o volume crescer: colunar, comprimido e com tipo.
- **Integração Git do ADF** com este repositório, para editar no Studio em branch e publicar por pull request. Os JSON já estão na estrutura certa; falta autorizar o app do ADF no GitHub.

## Como reproduzir

Pré-requisitos: Windows com winget, Azure CLI logado na assinatura, Git Bash, Python 3.12. Os scripts de nuvem também rodam no Cloud Shell.

```powershell
# 1. Ambiente local: SQL Server Express, banco, dados sintéticos e login de leitura (pede UAC)
.\scripts\powershell\00_local_onprem.ps1 -Etapa sql
```

```bash
# 2. Nuvem: conferência, infraestrutura (validate + what-if + deploy) e schema etl
bash scripts/cloudshell/01_setup.sh
bash scripts/cloudshell/02_deploy_infra.sh
bash scripts/cloudshell/03_azure_sql.sh
```

```powershell
# 3. Senha real no Key Vault e Self-hosted IR (pede UAC)
.\scripts\powershell\00_local_onprem.ps1 -Etapa senha
.\scripts\powershell\00_local_onprem.ps1 -Etapa ir
```

```bash
# 4. Artefatos do ADF e execuções (o script respeita o teto de 10)
bash scripts/cloudshell/04_deploy_adf.sh
bash scripts/cloudshell/05_run_pipeline.sh pl_master carga-completa
bash scripts/cloudshell/05_run_pipeline.sh pl_master falha-proposital \
  '{"pSomenteValidar":true,"pRunIdLote":"<run id da carga>","pDataLote":"AAAA-MM-DD","pForcarDivergencia":true}'
bash scripts/cloudshell/06_cost_report.sh
```

Do PowerShell, qualquer script de nuvem roda com `.\scripts\powershell\cloud.ps1 <nome> [argumentos]`. Os prints são automáticos ([tools/screenshots/](tools/screenshots/)).

## Como limpar

```bash
bash scripts/cloudshell/99_cleanup.sh        # remove o nó do IR e apaga só o grupo; o budget da assinatura fica
```

```powershell
.\scripts\powershell\00_local_onprem.ps1 -Etapa parar-ir   # para o serviço do IR nesta máquina
```

Deixei o Self-hosted IR e o SQL Server Express **instalados** (parados, não custam nada) porque servem para os próximos desafios. Para remover de vez: `winget uninstall --id Microsoft.IntegrationRuntime -e`, `winget uninstall --id Microsoft.SQLServer.2022.Express -e` e `winget uninstall --id Microsoft.Sqlcmd -e`. O Key Vault apagado fica 7 dias em exclusão reversível, sem custo; para reutilizar o nome antes disso, `az keyvault purge -n kv-dio-dbx-dev-brs-002`.

![Depois da limpeza: o grupo do desafio não existe mais](images/16-limpeza.png)
*Depois da limpeza: o grupo do Desafio 2 não aparece mais na lista.*

![Budget permanente da assinatura](images/16b-budget-assinatura.png)
*O budget permanente da assinatura (R$ 25/mês) continua de vigia. Os outros dois são budgets de escopo de grupo (Desafio 1, R$ 10, e Desafio 2, R$ 15): o Azure não os apaga junto com o grupo. Não custam nada; a remoção ficou como pendência opcional.*

## Estrutura do repositório

```text
onprem/         SQL Server local (instalação, banco, login), gerador de dados, registro e parada do IR
infra/arm/      template ARM + parâmetros de exemplo
adf/            linked services, datasets, pipelines e IR em JSON (estrutura do Git do ADF)
sql/azure/      schema etl: controle, log, procedures, permissões do ADF
scripts/        cloudshell/ (01 a 06 e 99, Bash) · powershell/ (parte local e atalho) · check-secrets.sh
tools/          prints automáticos (Playwright) e análise de performance
evidencias/     saídas sanitizadas de cada script, métricas e preços
images/         prints, checklist e verificação
docs/           arquitetura, redundância, performance, custos, nomenclatura, referências, ADRs, portfólio
```

## Decisões e referências

As decisões que tomei sozinho, com o porquê, estão nos ADRs: [plano e orçamento de execuções](docs/decisions/ADR-000-plano.md), [regiões](docs/decisions/ADR-001-regioes.md) e [decisões técnicas](docs/decisions/ADR-002-decisoes-tecnicas.md). A nomenclatura e as tags seguem o [padrão da série](docs/nomenclatura.md). A documentação consultada está em [docs/referencias.md](docs/referencias.md).
