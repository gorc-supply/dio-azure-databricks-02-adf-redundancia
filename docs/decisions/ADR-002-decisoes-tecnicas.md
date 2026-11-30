# ADR-002 — Decisões técnicas tomadas sem consulta

- **Data:** 29/11/2026
- **Status:** aceito

Cada item foi decidido pela opção recomendada, conforme o modo autônomo do prompt, e registrado aqui.

## 1. SQL Server 2022 Express, instalado a partir da mídia que o winget extraiu

`winget install Microsoft.SQLServer.2022.Express` falhou nesta máquina (código `0x84C4000E`). O log do bootstrapper (`SSEI`) mostra o motivo: em Windows pt-BR ele baixa a mídia em português, mas chama o `SETUP.EXE` com `/ENU`, e o setup recusa ("The English-language version of SQL Server is not supported by this SQL Server media"). O pacote 2025 Express tem um problema parecido documentado no Microsoft Q&A.

Solução: rodar o `SETUP.EXE` da mídia já extraída em `C:\SQL2022\Express_ENU`, sem `/ENU`, em modo silencioso ([onprem/sql/00_install_sqlexpress.ps1](../../onprem/sql/00_install_sqlexpress.ps1)). Escolhas do script:

- **Autenticação mista**, porque o ADF entra com login SQL. A senha do `sa` é aleatória, gerada só em memória e descartada; depois o `sa` é desabilitado.
- **TCP na porta fixa 1433** (o Express vem com porta dinâmica e SQL Browser desligado).
- O usuário do Windows como sysadmin, para administrar sem senha.

## 2. Login de leitura com senha que nasce no Key Vault

O login `adf_leitura` foi criado na fase 2 com uma senha descartável, que ninguém conhece. Na fase 3, com o Key Vault pronto, o [rotate-reader-password.ps1](../../onprem/sql/rotate-reader-password.ps1) gera a senha definitiva em memória, grava no Key Vault **antes** e só então troca no SQL Server. A senha chega ao `sqlcmd` por variável de ambiente do processo, não por argumento nem arquivo. O login tem `db_datareader` e `DENY` de escrita no schema `dbo`.

## 3. Identidade e acesso

| Quem | Onde | Permissão | Por quê |
|---|---|---|---|
| Identidade gerenciada do ADF | Storage | Storage Blob Data Contributor | gravar raw e bronze |
| Identidade gerenciada do ADF | Key Vault | Key Vault Secrets User | só ler a senha do SQL local |
| Identidade gerenciada do ADF | Azure SQL | usuário `FROM EXTERNAL PROVIDER`, `SELECT` e `EXECUTE` no schema `etl` | ler o controle, gravar o log pelas procedures |
| Eu (conta logada) | Azure SQL | admin Microsoft Entra, servidor **Entra-only** | nenhuma senha SQL na nuvem |
| Eu | Key Vault | Key Vault Secrets Officer | gravar/rotacionar o segredo |
| Eu | Storage | Storage Blob Data Reader | conferir os arquivos e tirar os prints |

A chave compartilhada da conta de storage está **desligada** (`allowSharedKeyAccess = false`). Sem chave, não há segredo de storage para vazar; tudo é Entra.

## 4. Firewall do Azure SQL

- `AllowAllWindowsAzureIps` (0.0.0.0) **fica** enquanto o grupo existir, porque o Lookup e o Stored Procedure rodam no Azure IR, que sai por IPs do Azure. A alternativa sem essa regra seria IR gerenciado com VNet e endpoint privado, proibido no desafio por custo.
- O IP desta máquina entra **só durante** cada script que precisa (schema, consultas, print do editor) e sai no fim, inclusive em caso de erro (`trap`). A evidência [03-firewall-apos.txt](../../evidencias/03-firewall-apos.txt) mostra só a regra do Azure depois da remoção.

## 5. API versions

Conferidas na referência de templates do Microsoft Learn e nas versões que o próprio provider lista (`az provider show`).

| Recurso | apiVersion | Motivo |
|---|---|---|
| `Microsoft.DataFactory/*` | `2018-06-01` | única GA |
| `Microsoft.Storage/storageAccounts` (+ containers) | `2023-05-01` | GA madura; as 2025/2026 não acrescentam nada que eu use |
| `Microsoft.KeyVault/vaults` | `2023-07-01` | GA estável com `enableRbacAuthorization` |
| `Microsoft.Sql/servers` e `/databases` | `2023-08-01` | é a versão do exemplo oficial da oferta gratuita (`useFreeLimit`, `freeLimitExhaustionBehavior`) |
| `Microsoft.Authorization/roleAssignments` | `2022-04-01` | última GA (as seguintes são preview) |
| `Microsoft.Insights/actionGroups` / `metricAlerts` | `2023-01-01` / `2018-03-01` | as mesmas do Desafio 1, já validadas |
| `Microsoft.Consumption/budgets` | `2024-08-01` | a mesma do Desafio 1 |

## 6. Linked services na versão "recomendada"

SQL Server e Azure SQL usam o formato novo (`server`, `database`, `authenticationType`), que o Microsoft Learn chama de *Recommended* e que suporta TLS 1.3, em vez de connection string. O SQL Server local usa `encrypt = mandatory` com `trustServerCertificate = true`, porque o Express usa certificado autoassinado. Num servidor de verdade, o certo é um certificado emitido por uma CA confiável.

## 7. Self-hosted IR: acesso a localhost liberado

As versões recentes do IR bloqueiam por padrão conexões a `localhost` e IP privado (`dmgcmd -EnableLocalMachineAccess` / `-DisableLocalMachineAccess`). Como o "on-premises" deste laboratório é a própria máquina do IR, liberei. Fica registrado como diferença em relação a produção, onde o IR fica num servidor separado da origem (recomendação do próprio Microsoft Learn).

## 8. Formato dos arquivos

| | raw | bronze |
|---|---|---|
| Delimitador | `\|` | `;` |
| Codificação | UTF-8 com BOM (padrão da Copy) | UTF-8 **sem BOM** (melhor para Spark/Databricks) |
| Nomes de coluna | os da origem (PascalCase) | snake_case |
| Tipos | texto como saiu do SQL, datas `yyyy-MM-dd HH:mm:ss` | convertidos pelo mapeamento (Int32, Int64, Decimal, DateTime) |
| Linhagem | caminho com `ano=/mes=/dia=` e run id no nome | colunas `_run_id`, `_carregado_em_utc`, `_arquivo_raw` |
| Histórico | um arquivo por lote (append) | um arquivo por tabela, sobrescrito (foto atual) |

O formato de data da raw é fixado no `typeConversionSettings` da Copy. Conferi o arquivo gerado antes de rodar a bronze, que depende dele.

## 9. Modo "só revalidar" no `pl_master`

A primeira execução falhou por uma configuração que a Copy não aceita (`quoteAllText = false`). Com 2 das 10 execuções gastas, o orçamento do ADR-000 não fechava mais. Acrescentei ao `pl_master` os parâmetros `pSomenteValidar`, `pRunIdLote` e `pDataLote`: com eles, o pipeline pula as cópias e só revalida um lote já carregado (arquivos + contagens). A falha proposital passou a custar 1 execução em vez de 3. Também é uma função útil de verdade: reauditar um lote sem copiar de novo.

O orçamento real ficou assim: 2 (falha de configuração) + 1 (linha de base do experimento) + 3 (carga completa) + 1 (variante do experimento) + 1 (falha proposital) = **8 de 10**.

## 10. Nome do repositório

`gorc-supply/dio-azure-databricks-02-adf-redundancia`, a sugestão do prompt, no mesmo padrão do Desafio 1.

## 11. Integração Git do ADF (bônus)

Não feita. Exige autorizar o app do Azure Data Factory na minha conta do GitHub (OAuth), e isso é decisão minha, não do script. Os JSON em `adf/` já seguem a estrutura de pastas que essa integração usa. Ficou como pendência opcional.

## 12. Commits

Mesmo padrão do Desafio 1: e-mail noreply do GitHub configurado **só neste repositório**; a configuração global do Git não foi alterada.

## 13. Scripts PowerShell: parte local + atalho para os scripts de nuvem

O prompt pedia equivalentes em PowerShell. Os scripts de nuvem (`scripts/cloudshell/`) são Bash e rodam iguais no Cloud Shell e no Windows (Git Bash), como fiz durante todo o desafio. Reescrever os sete em PowerShell só criaria uma segunda implementação para divergir da primeira. Ficou assim:

- [scripts/powershell/00_local_onprem.ps1](../../scripts/powershell/00_local_onprem.ps1): toda a parte local (SQL Server, dados, login, senha no Key Vault, IR, parada do IR), em PowerShell e com UAC onde precisa;
- [scripts/powershell/cloud.ps1](../../scripts/powershell/cloud.ps1): roda qualquer script de `scripts/cloudshell/` pelo Git Bash a partir do PowerShell.
