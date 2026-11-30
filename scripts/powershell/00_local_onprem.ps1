# Parte LOCAL ("on-premises") do Desafio 2, em ordem. Roda num PowerShell comum; os passos que exigem
# administrador abrem o UAC sozinhos (Start-Process -Verb RunAs).
#
#   .\scripts\powershell\00_local_onprem.ps1 -Etapa sql        # 1. SQL Server 2022 Express + banco + dados + login de leitura
#   .\scripts\powershell\00_local_onprem.ps1 -Etapa senha      # 2. (depois do 02_deploy_infra) senha real do login no Key Vault
#   .\scripts\powershell\00_local_onprem.ps1 -Etapa ir         # 3. (depois do 02_deploy_infra) instala e registra o Self-hosted IR
#   .\scripts\powershell\00_local_onprem.ps1 -Etapa parar-ir   # 4. (limpeza, depois do 99_cleanup) para o serviço do IR
#
# Pré-requisitos: winget, Azure CLI logado na "Azure subscription 1", Python 3.12 (para gerar os dados).
param(
  [Parameter(Mandatory)] [ValidateSet('sql', 'senha', 'ir', 'parar-ir')] [string] $Etapa,
  [string] $KeyVault = 'kv-dio-dbx-dev-brs-002'
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $repo
$env:Path = "C:\Program Files\SqlCmd;" + $env:Path

function Invoke-Elevated([string] $script, [string] $extra = '') {
  $f = (Resolve-Path $script).Path
  Start-Process powershell -Verb RunAs -Wait -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$f`" $extra"
}
function Get-Python {
  foreach ($c in @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe", 'py', 'python')) {
    if (Get-Command $c -ErrorAction SilentlyContinue) { return $c }
  }
  throw 'Python não encontrado.'
}

switch ($Etapa) {
  'sql' {
    if (-not (Get-Service 'MSSQL$SQLEXPRESS' -ErrorAction SilentlyContinue)) {
      Write-Host '[info] Baixando a mídia do SQL Server 2022 Express (winget). Em Windows pt-BR o setup do winget falha de propósito; a instalação de verdade vem no passo seguinte.'
      winget install --id Microsoft.SQLServer.2022.Express -e --source winget --accept-package-agreements --accept-source-agreements --silent
      Invoke-Elevated 'onprem\sql\00_install_sqlexpress.ps1' "-SysAdmin `"$env:COMPUTERNAME\$env:USERNAME`""
    }
    if (-not (Get-Command sqlcmd -ErrorAction SilentlyContinue)) {
      winget install --id Microsoft.Sqlcmd -e --source winget --accept-package-agreements --accept-source-agreements --silent
    }
    & (Get-Python) onprem\data\generate.py
    sqlcmd -S 'localhost,1433' -E -C -b -i onprem\sql\01_create_database.sql
    sqlcmd -S 'localhost,1433' -E -C -b -W -i onprem\data\out\03_load_data.sql
    powershell -NoProfile -ExecutionPolicy Bypass -File onprem\sql\rotate-reader-password.ps1
  }
  'senha' { powershell -NoProfile -ExecutionPolicy Bypass -File onprem\sql\rotate-reader-password.ps1 -KeyVault $KeyVault }
  'ir' {
    if (-not (Get-Service DIAHostService -ErrorAction SilentlyContinue)) {
      winget install --id Microsoft.IntegrationRuntime -e --source winget --accept-package-agreements --accept-source-agreements --silent
    }
    Invoke-Elevated 'onprem\ir\register-ir.ps1'
    Get-Content "$env:TEMP\dio2-register-ir.log" -Tail 4
  }
  'parar-ir' { Invoke-Elevated 'onprem\ir\stop-ir.ps1'; Get-Content "$env:TEMP\dio2-stop-ir.log" -Tail 4 }
}
