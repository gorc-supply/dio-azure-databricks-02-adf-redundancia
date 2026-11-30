# Registra este PC como nó do Self-hosted IR `shir-erp-almoxarifado` e libera o acesso a localhost.
#
# Instalação (antes, uma vez):  winget install --id Microsoft.IntegrationRuntime -e
# Uso (pede UAC, o dmgcmd exige administrador):
#   Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File onprem\ir\register-ir.ps1'
#
# A chave de autenticação é lida com `az datafactory integration-runtime list-auth-key` DENTRO deste processo,
# vai direto para o dmgcmd e é descartada. Nunca é impressa, gravada em arquivo ou em log.
#
# -EnableLocalMachineAccess: versões recentes do IR bloqueiam por padrão conexões a localhost/IP privado.
# O SQL Server "on-premises" deste laboratório está na mesma máquina, então a liberação é necessária.
param(
  [string] $ResourceGroup = 'rg-dio-dbx-dev-brs-002',
  [string] $Factory = 'adf-dio-dbx-dev-brs-002',
  [string] $IntegrationRuntime = 'shir-erp-almoxarifado',
  [string] $NodeName = $env:COMPUTERNAME,
  [string] $Log = "$env:TEMP\dio2-register-ir.log"
)
$ErrorActionPreference = 'Stop'
function Write-Log($m) { $l = "[$(Get-Date -Format s)] $m"; Write-Host $l; Add-Content -Path $Log -Value $l }
$dmg = 'C:\Program Files\Microsoft Integration Runtime\5.0\Shared\dmgcmd.exe'
if (-not (Test-Path $dmg)) { throw "dmgcmd.exe não encontrado. Instale: winget install --id Microsoft.IntegrationRuntime -e" }

$sub = (& az account show --query name -o tsv)
if ($sub -ne 'Azure subscription 1') { throw "Assinatura ativa inesperada: '$sub'" }

$key = (& az datafactory integration-runtime list-auth-key -g $ResourceGroup --factory-name $Factory -n $IntegrationRuntime --query authKey1 -o tsv)
if ($LASTEXITCODE -ne 0 -or -not $key) { throw 'Não consegui obter a chave do IR (az datafactory integration-runtime list-auth-key).' }
Write-Log "Chave obtida (não exibida). Registrando o nó '$NodeName'..."
try {
  $p = Start-Process -FilePath $dmg -ArgumentList @('-RegisterNewNode', $key, $NodeName) -Wait -PassThru -WindowStyle Hidden
} finally { Remove-Variable key }
Write-Log "dmgcmd -RegisterNewNode terminou com código $($p.ExitCode)"

$p2 = Start-Process -FilePath $dmg -ArgumentList '-EnableLocalMachineAccess' -Wait -PassThru -WindowStyle Hidden
Write-Log "dmgcmd -EnableLocalMachineAccess terminou com código $($p2.ExitCode)"

Start-Sleep -Seconds 20
$st = (& az datafactory integration-runtime get-status -g $ResourceGroup --factory-name $Factory -n $IntegrationRuntime --query "{estado:properties.state, nos:properties.nodes[].{no:nodeName, estado:status, versao:version}}" -o json)
Write-Log "Status no ADF: $($st -join ' ')"
