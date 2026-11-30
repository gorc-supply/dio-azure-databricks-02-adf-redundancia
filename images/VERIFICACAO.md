# Verificação dos prints

Data: 30/11/2026 (UTC). Cada print passou por três camadas:

1. **Máscara no DOM** antes da captura ([capture.py](../tools/screenshots/capture.py)): GUID → `xxxxxxxx-...`, e-mail → `usuario@****`, `*.onmicrosoft.com`, UPN do admin do Azure SQL, parte local do e-mail e IP público desta máquina → `****`; retângulo "conta ocultada" sobre a área da conta.
2. **Conferência visual** de cada PNG, feita por mim, olhando a imagem inteira.
3. **OCR** com Tesseract (`por+eng`, imagem ampliada 2×) procurando GUID, e-mail, tenant, e-mail/tenant/UPN da conta logada (só em memória) e IP ([verify.py](../tools/screenshots/verify.py)).

| Print | Captura | Visual | OCR | Observação |
|---|---|---|---|---|
| `01-grupo-recursos-tags.png` | capturado | OK | OK | ID da assinatura mascarado; 7 tags visíveis |
| `02-ir-self-hosted.png` | refeito | OK | OK | 1ª rodada falhou: a rota `management/datafactory/...` não existe; a certa é `management/integrationruntimes` |
| `03-ir-local.png` | refeito | OK | OK | 1ª versão com acento quebrado (`Servi�o`), saída do PowerShell na página de código do console; corrigido forçando UTF-8. Nome da máquina aparece de propósito (não é dado sensível) |
| `04-linked-services.png` | refeito | OK | OK | mesmo motivo do 02 |
| `05-datasets.png` | capturado | OK | OK | |
| `06-pipeline-onprem-raw.png` | refeito | OK | OK | 1ª rodada esperava o nome da atividade como texto; no canvas ele só existe em `aria-label` |
| `07-pipeline-master.png` | refeito | OK | OK | idem; "zoom to fit" deixa os rótulos pequenos, mas o desenho inteiro aparece |
| `08-validar-tudo.png` | capturado | OK | OK | "Your factory has been validated. No errors were found." |
| `09-monitor-execucoes.png` | capturado | OK | OK | 8 execuções; run ids das filhas mascarados |
| `10-detalhe-copy.png` | refeito | OK | OK | o botão Details fica num `div.hover-button-field`; o seletor pegou a Copy de Materiais (não a de MovimentosEstoque, como era a intenção); legenda do README ajustada ao que o print mostra |
| `11-datalake-raw.png` | capturado | OK | OK | autenticação por conta Microsoft Entra (chave compartilhada desligada) |
| `12-datalake-bronze.png` | capturado | OK | OK | |
| `13-azure-sql-log.png` | refeito | OK | OK | a base gratuita estava em pausa automática e o editor novo exige "Nova consulta"; o script agora acorda o banco antes. Regra de firewall temporária criada e removida pelo próprio script (conferido depois: só `AllowAllWindowsAzureIps`) |
| `14-sql-onprem.png` | capturado | OK | OK | render da saída real do `sqlcmd` |
| `15-cloud-shell.png` | capturado | OK | OK | sessão efêmera; o repositório público foi clonado e o `01_setup.sh` rodou de lá |
| `16-limpeza.png` | capturado depois da limpeza | OK | OK | "Não há grupos de recursos para exibir"; domínio do diretório mascarado (`********.onmicrosoft.com`) |
| `16b-budget-assinatura.png` | capturado depois da limpeza | OK | OK | budget da assinatura (R$ 25) e dois budgets órfãos de escopo de grupo (Desafios 1 e 2), sem custo; ID da assinatura mascarado |

**Resultado: nenhum dado sensível encontrado nos prints 01 a 16b**, nem na conferência visual nem no OCR.
