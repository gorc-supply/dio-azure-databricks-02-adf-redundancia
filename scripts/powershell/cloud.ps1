# Roda, a partir do PowerShell, os scripts de nuvem de scripts/cloudshell/ pelo Git Bash do Windows.
# Os scripts de nuvem são Bash de propósito: são os mesmos no Cloud Shell e no Windows (Git Bash), e manter
# uma segunda implementação em PowerShell só criaria duas versões para divergir (ver ADR-002, item 13).
#
# Exemplos:
#   .\scripts\powershell\cloud.ps1 01_setup
#   .\scripts\powershell\cloud.ps1 02_deploy_infra --so-validar
#   .\scripts\powershell\cloud.ps1 05_run_pipeline pl_master carga-completa
#   .\scripts\powershell\cloud.ps1 99_cleanup
param([Parameter(Mandatory, Position = 0)] [string] $Script, [Parameter(ValueFromRemainingArguments)] [string[]] $Resto)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$bash = @("$env:ProgramFiles\Git\bin\bash.exe", "${env:ProgramFiles(x86)}\Git\bin\bash.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $bash) { throw 'Git Bash não encontrado. Instale: winget install --id Git.Git -e' }
$alvo = Join-Path $repo "scripts\cloudshell\$($Script -replace '\.sh$','').sh"
if (-not (Test-Path $alvo)) { throw "Script não encontrado: $alvo" }
# Python do sistema para o resumo de métricas do 05_run_pipeline (o python3 do Git Bash não existe no Windows)
$py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
if (Test-Path $py) { $env:PYTHON = $py }
& $bash $alvo @Resto
exit $LASTEXITCODE
