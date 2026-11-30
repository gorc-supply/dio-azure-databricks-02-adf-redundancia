# Arquitetura

```mermaid
flowchart LR
    subgraph PC["Meu PC (simula o ambiente on-premises)"]
        SQL[("SQL Server 2022 Express<br/>ERP_Almoxarifado<br/>4 tabelas · 11.385 linhas")]
        IR["Self-hosted IR<br/>shir-erp-almoxarifado<br/>(nó DIAHostService)"]
        SQL -- "TCP 1433<br/>login adf_leitura (só leitura)" --> IR
    end

    subgraph BRS["Azure · Brazil South"]
        ADF["Data Factory<br/>adf-dio-dbx-dev-brs-002<br/>identidade gerenciada"]
        KV["Key Vault<br/>kv-dio-dbx-dev-brs-002<br/>RBAC"]
        subgraph LAKE["ADLS Gen2 · stdiodbxdevbrs002 · LRS · Hot"]
            RAW["raw/<br/>erp_almoxarifado/&lt;Tabela&gt;/ano=/mes=/dia=/<br/>&lt;Tabela&gt;_&lt;runid&gt;.txt · '|'"]
            BRONZE["bronze/<br/>erp_almoxarifado/&lt;tabela&gt;/&lt;tabela&gt;.txt<br/>';' · UTF-8 sem BOM · snake_case"]
        end
        AL["Alerta de métrica<br/>PipelineFailedRuns &gt; 0"]
        AG["Action Group<br/>e-mail"]
        BUD["Budget do grupo<br/>R$ 15/mês"]
    end

    subgraph CUS["Azure · Central US"]
        ASQL[("Azure SQL Database (oferta gratuita)<br/>etl.ControleTabelas · etl.LogExecucao<br/>Entra-only")]
    end

    IR -- "canal de controle (HTTPS de saída)" --- ADF
    IR == "pl_onprem_para_raw<br/>Copy no Self-hosted IR" ==> RAW
    RAW == "pl_raw_para_bronze<br/>Copy no Azure IR (2 DIU)" ==> BRONZE
    ADF -. "lê a senha do SQL local" .-> KV
    ADF -. "Lookup da tabela de controle<br/>Stored Procedure de log" .-> ASQL
    ADF -. métricas .-> AL --> AG
    BUD --> AG
```

## Os três pipelines

```mermaid
flowchart TD
    M0["pl_master"] --> M1["set_lote / set_data_carga"]
    M1 --> M2{"if_executar_carga<br/>(pula se pSomenteValidar)"}
    M2 -- carga nova --> E1["Execute Pipeline<br/>pl_onprem_para_raw"] --> E2["Execute Pipeline<br/>pl_raw_para_bronze"]
    M2 --> V1["Lookup etl.ControleTabelas"]
    E2 --> V1
    V1 --> V2["ForEach tabela:<br/>Get Metadata raw + bronze<br/>existe e tamanho &gt; 0?"]
    V2 --> V3["Lookup etl.usp_ValidarCarga<br/>lidas x gravadas por camada"]
    V3 --> V4{"divergências &gt; 0?"}
    V4 -- não --> OK["SP: log do lote = Sucesso"]
    V4 -- sim --> F1["SP: log do lote = Divergente"] --> F2["Fail<br/>DIVERGENCIA_CONTAGEM"]
```

`pl_onprem_para_raw` e `pl_raw_para_bronze` têm o mesmo esqueleto: Lookup na tabela de controle → ForEach paralelo (4) → Copy → Stored Procedure de log (sucesso ou falha). No caminho de falha, depois de registrar o erro, uma atividade Fail derruba o pipeline de propósito (senão o "try/catch" do ADF terminaria verde).

## Onde fica cada coisa

| Componente | Região | Por quê |
|---|---|---|
| SQL Server + Self-hosted IR | meu PC | é o "on-premises" do desafio |
| Data Factory, Storage, Key Vault | Brazil South | região da série ([ADR-001 do Desafio 1](https://github.com/gorc-supply/dio-azure-databricks-01-adf-custos/blob/main/docs/decisions/ADR-001-regiao.md)); os dados do ERP ficam no Brasil |
| Azure SQL (controle e log) | Central US | Brazil South recusa servidor SQL nesta assinatura ([ADR-001](decisions/ADR-001-regioes.md)); só metadado técnico atravessa a fronteira |
| Action Group, alerta | global | recursos globais por natureza |

## Segurança, em uma tabela

| Ponto | Como ficou |
|---|---|
| Senha do SQL local | gerada em memória, gravada só no Key Vault; o ADF lê pela identidade gerenciada |
| Azure SQL | autenticação **só Microsoft Entra**; o ADF entra como usuário `FROM EXTERNAL PROVIDER` com `SELECT`/`EXECUTE` no schema `etl` |
| Storage | chave compartilhada **desligada**; acesso só por Entra (ADF: Contributor; eu: Reader) |
| Firewall do Azure SQL | "serviços do Azure" liberado (o Azure IR precisa); meu IP entra só durante cada script e sai no fim |
| Chave do IR | lida pelo `az` dentro do processo que registra o nó; nunca impressa nem gravada |
| Repositório | `check-secrets.sh` antes de cada push; parâmetros reais em `*.local.json` ignorados |
