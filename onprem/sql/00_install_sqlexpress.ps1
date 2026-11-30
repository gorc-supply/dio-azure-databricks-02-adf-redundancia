# Instala o SQL Server 2022 Express (instância SQLEXPRESS) a partir da mídia que o winget já extraiu.
#
# Por que não só `winget install Microsoft.SQLServer.2022.Express`? Em Windows pt-BR o bootstrapper (SSEI)
# baixa a mídia em português mas chama o setup com /ENU, e o setup recusa ("The English-language version
# of SQL Server is not supported by this SQL Server media"). Rodando o SETUP.EXE da mídia extraída sem /ENU,
# funciona. Ver docs/decisions/ADR-002-decisoes-tecnicas.md.
#
# Precisa de administrador (UAC). Uso, de um PowerShell comum:
#   Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File onprem\sql\00_install_sqlexpress.ps1 -SysAdmin "<MAQUINA>\<USUARIO>"'
#
# Segurança:
# - Autenticação mista (o ADF entra com login SQL de leitura), mas a senha do `sa` é aleatória, gerada só em
#   memória, nunca exibida nem gravada, e o `sa` é DESABILITADO no fim (02_create_reader_login.sql).
# - TCP habilitado na porta fixa 1433, só para o Self-hosted IR desta mesma máquina.
param(
  [Parameter(Mandatory)] [string] $SysAdmin,
  [string] $Media = 'C:\SQL2022\Express_ENU',
  [string] $Instance = 'SQLEXPRESS',
  [string] $Log = "$env:TEMP\dio2-sqlexpress-setup.log"
)
$ErrorActionPreference = 'Stop'
function Write-Log($m) { $l = "[$(Get-Date -Format s)] $m"; Write-Host $l; Add-Content -Path $Log -Value $l }

$svc = Get-Service -Name "MSSQL`$$Instance" -ErrorAction SilentlyContinue
if ($svc) {
  Write-Log "Instância $Instance já existe (status $($svc.Status)). Reaproveitando; setup não será executado."
} else {
  $setup = Join-Path $Media 'SETUP.EXE'
  if (-not (Test-Path $setup)) { throw "Mídia não encontrada em $Media. Rode antes: winget install --id Microsoft.SQLServer.2022.Express -e" }

  # Senha descartável do sa: 32 caracteres com maiúscula, minúscula, número e símbolo. Só em memória.
  $chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!#%*+-=?'
  $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
  $bytes = New-Object byte[] 32; $rng.GetBytes($bytes)
  $sa = 'Aa1!' + (-join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] }))

  $setupArgs = @(
    '/Q', '/ACTION=Install', '/IACCEPTSQLSERVERLICENSETERMS', '/UPDATEENABLED=0',
    '/FEATURES=SQLEngine', "/INSTANCENAME=$Instance", "/INSTANCEID=$Instance",
    '/SECURITYMODE=SQL', "/SAPWD=$sa", "/SQLSYSADMINACCOUNTS=`"$SysAdmin`"",
    '/TCPENABLED=1', '/NPENABLED=0', '/SQLSVCSTARTUPTYPE=Automatic', '/BROWSERSVCSTARTUPTYPE=Disabled'
  )
  Write-Log "Rodando SETUP.EXE (silencioso) para a instância $Instance..."
  $p = Start-Process -FilePath $setup -ArgumentList $setupArgs -Wait -PassThru -WindowStyle Hidden
  Remove-Variable sa, bytes
  Write-Log "SETUP.EXE terminou com código $($p.ExitCode)"
  if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010) { throw "Setup falhou ($($p.ExitCode)). Ver C:\Program Files\Microsoft SQL Server\160\Setup Bootstrap\Log\Summary.txt" }
}

# Porta TCP fixa 1433 (o Express vem com porta dinâmica). Caminho do registro da instância MSSQL16.<instância>.
$instId = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL').$Instance
$tcp = "HKLM:\SOFTWARE\Microsoft\Microsoft SQL Server\$instId\MSSQLServer\SuperSocketNetLib\Tcp"
Set-ItemProperty -Path $tcp -Name Enabled -Value 1
Set-ItemProperty -Path "$tcp\IPAll" -Name TcpDynamicPorts -Value ''
Set-ItemProperty -Path "$tcp\IPAll" -Name TcpPort -Value '1433'
Write-Log "TCP habilitado na porta 1433 ($instId)."

Restart-Service -Name "MSSQL`$$Instance" -Force
Write-Log "Serviço MSSQL`$$Instance reiniciado: $((Get-Service "MSSQL`$$Instance").Status)"
