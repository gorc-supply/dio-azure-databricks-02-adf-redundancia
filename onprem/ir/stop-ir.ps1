# Parte local da limpeza: para o serviço do Self-hosted IR e deixa a inicialização em Manual.
# O nó já foi removido do factory pelo scripts/cloudshell/99_cleanup.sh (e o factory foi apagado junto com o grupo).
# O IR e o SQL Server Express CONTINUAM instalados: não custam nada parados e servem para os próximos desafios.
#
# Uso (pede UAC):
#   Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File onprem\ir\stop-ir.ps1'
#
# Para desinstalar de vez, se quiser:
#   winget uninstall --id Microsoft.IntegrationRuntime -e
#   winget uninstall --id Microsoft.SQLServer.2022.Express -e     (ou "Adicionar ou remover programas" > Microsoft SQL Server 2022)
#   winget uninstall --id Microsoft.Sqlcmd -e
param([string] $Log = "$env:TEMP\dio2-stop-ir.log")
$ErrorActionPreference = 'Stop'
function Write-Log($m) { $l = "[$(Get-Date -Format s)] $m"; Write-Host $l; Add-Content -Path $Log -Value $l }
$dmg = 'C:\Program Files\Microsoft Integration Runtime\5.0\Shared\dmgcmd.exe'

if (Test-Path $dmg) {
  $p = Start-Process -FilePath $dmg -ArgumentList '-Stop' -Wait -PassThru -WindowStyle Hidden
  Write-Log "dmgcmd -Stop terminou com código $($p.ExitCode)"
}
foreach ($svc in 'DIAHostService') {
  $s = Get-Service -Name $svc -ErrorAction SilentlyContinue
  if ($s) {
    if ($s.Status -ne 'Stopped') { Stop-Service -Name $svc -Force }
    Set-Service -Name $svc -StartupType Manual
    $s = Get-Service -Name $svc
    Write-Log "Serviço $svc ($($s.DisplayName)): $($s.Status), inicialização $($s.StartType)"
  }
}
$sql = Get-Service -Name 'MSSQL$SQLEXPRESS' -ErrorAction SilentlyContinue
if ($sql) { Write-Log "SQL Server Express continua instalado: $($sql.Status) ($($sql.StartType))" }
