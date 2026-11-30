# Gera (ou troca) a senha do login SQL de leitura `adf_leitura` e, se houver Key Vault, grava lá primeiro.
#
# A senha existe só em memória: é passada ao sqlcmd por variável de ambiente do processo (não aparece em
# arquivo, log nem na linha de comando do sqlcmd) e ao Key Vault pelo `az keyvault secret set`.
# Nada é impresso além do resultado.
#
# Uso:
#   powershell -File onprem/sql/rotate-reader-password.ps1                       # fase 2: cria o login com senha descartável
#   powershell -File onprem/sql/rotate-reader-password.ps1 -KeyVault kv-dio-dbx-dev-brs-002   # fase 3: senha real no Key Vault
param(
  [string] $KeyVault = '',
  [string] $SecretName = 'sqlonprem-adf-leitura-senha',
  [string] $Server = 'localhost,1433'
)
$ErrorActionPreference = 'Stop'
$env:Path = "C:\Program Files\SqlCmd;" + $env:Path
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

# 28 caracteres: maiúscula, minúscula, dígito e símbolo (atende CHECK_POLICY). Só símbolos que não quebram
# o cmd.exe por trás do az.cmd (nada de % ! ^ & | < > " e sem @ no início, que o az lê como arquivo).
$chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789-_.#+'
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
$bytes = New-Object byte[] 24; $rng.GetBytes($bytes)
$senha = 'Kv9-' + (-join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] }))

if ($KeyVault) {
  # Grava no Key Vault ANTES de trocar no SQL: se o az falhar, o login continua com a senha anterior.
  & az keyvault secret set --vault-name $KeyVault --name $SecretName --value $senha `
      --content-type 'senha do login SQL adf_leitura (ERP local)' --tags desafio=02 --query 'attributes.updated' -o tsv | Out-Null
  if ($LASTEXITCODE -ne 0) { Remove-Variable senha; throw "Falhou ao gravar o segredo no Key Vault $KeyVault" }
  Write-Host "[ ok ] Segredo '$SecretName' gravado no Key Vault $KeyVault"
} else {
  Write-Host "[info] Sem -KeyVault: o login recebe uma senha descartável (ninguém a conhece). Rode de novo com -KeyVault na fase 3."
}

$env:SENHA_LEITURA = $senha
try {
  & sqlcmd -S $Server -E -C -b -W -i (Join-Path $repo 'onprem\sql\02_create_reader_login.sql')
  if ($LASTEXITCODE -ne 0) { throw 'sqlcmd falhou ao criar/alterar o login adf_leitura' }
} finally {
  Remove-Item Env:SENHA_LEITURA -ErrorAction SilentlyContinue
  Remove-Variable senha, bytes -ErrorAction SilentlyContinue
}
Write-Host '[ ok ] Login adf_leitura pronto (db_datareader, sem escrita) e sa desabilitado.'
