param(
  [switch]$Montar,
  [switch]$Instalar,
  [string]$Dados,
  [string]$Destino,
  [string]$Bundle,
  [switch]$Pausar
)
$ErrorActionPreference = 'Stop'
$Utf8 = New-Object System.Text.UTF8Encoding $false

function Sair([int]$codigo) {
  if ($Pausar) { Write-Host ''; Write-Host 'Pressione Enter para fechar esta janela.'; [void][Console]::ReadLine() }
  exit $codigo
}
function Falhar([string]$msg) { Write-Host ''; Write-Host ('FALHOU: ' + $msg) -ForegroundColor Red; Sair 1 }
if ($Montar -eq $Instalar -or -not $Dados) { Falhar 'Informe -Dados e uma operacao.' }
$modo = if ($Montar) { 'montar' } else { 'instalar' }
$pasta = if ($Montar) { $Destino } else { $Bundle }
if (-not $pasta) { Falhar 'Informe a pasta do destino ou bundle.' }
$raizes = @((Split-Path -Parent $PSScriptRoot))
if ($env:RADAI_RAIZ_INSTALACAO) { $raizes += Join-Path $env:RADAI_RAIZ_INSTALACAO 'LOCAL_SUITE' }
$raizes += Join-Path $env:LOCALAPPDATA 'RADIOTERAPIA_AI\LOCAL_SUITE'
foreach ($disco in [IO.DriveInfo]::GetDrives()) {
    if ($disco.DriveType -eq 'Fixed') { $raizes += Join-Path $disco.Name 'RADIOTERAPIA_AI\LOCAL_SUITE' }
}
foreach ($base in $raizes) {
    $python = Join-Path $base 'python\python.exe'
    $app = Join-Path $base 'forge\forge_offline.py'
    if ((Test-Path -LiteralPath $python) -and (Test-Path -LiteralPath $app)) {
        & $python -B $app $modo $Dados $pasta
        Sair $LASTEXITCODE
    }
}
Falhar 'Instale a Local Suite com suporte ao transporte de acervos publicos.'
