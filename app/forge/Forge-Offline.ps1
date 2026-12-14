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
function LerJson([string]$p) { return ([IO.File]::ReadAllText($p, $Utf8) | ConvertFrom-Json) }
function GravarJson([string]$p, $obj) { [IO.File]::WriteAllText($p, ($obj | ConvertTo-Json -Depth 12), $Utf8) }
function Tamanho([string]$p) {
  $s = (Get-ChildItem -LiteralPath $p -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
  if ($s) { return [int64]$s } else { return [int64]0 }
}
function NaNuvem([string]$p) {
  $c = [IO.Path]::GetFullPath($p).ToLower()
  foreach ($r in @('\ai_projetos', 'google drive', 'googledrive', 'meu drive', 'my drive', 'onedrive', 'dropbox')) {
    if ($c.Contains($r)) { return $r }
  }
  return $null
}
function Livre([string]$p) {
  try {
    $raiz = [IO.Path]::GetPathRoot([IO.Path]::GetFullPath($p))
    return [int64](New-Object System.IO.DriveInfo $raiz).AvailableFreeSpace
  } catch { return [int64]-1 }
}
function Copiar([string]$de, [string]$para) {
  & robocopy $de $para /E /MT:8 /R:2 /W:2 /NFL /NDL /NJH /NJS /NP | Out-Null
  if ($LASTEXITCODE -ge 8) { Falhar ('robocopy terminou com codigo ' + $LASTEXITCODE + ' ao copiar ' + $de) }
}

if ($Montar -eq $Instalar) { Falhar 'use -Montar ou -Instalar, um dos dois.' }
if (-not $Dados) { Falhar 'informe -Dados, a raiz de dados da The Forge.' }

if ($Montar) {
  if (-not $Destino) { Falhar 'informe -Destino, a pasta onde o bundle sera montado (de preferencia um disco externo).' }
  $nuvem = NaNuvem $Destino
  if ($nuvem) { Falhar ('o destino fica numa pasta sincronizada com a nuvem (' + $nuvem + ').') }
  $regArq = Join-Path $Dados 'acervo\acervos.json'
  if (-not (Test-Path -LiteralPath $regArq)) { Falhar ('sem registro de acervos em ' + $regArq + '. Baixe os acervos pela The Forge, online, antes.') }
  $reg = LerJson $regArq
  $alvo = Join-Path $Destino ('TheForge_Offline_' + (Get-Date -Format 'yyyyMMdd'))
  $acervos = @()
  $total = [int64]0
  foreach ($a in @($reg.acervos)) {
    if (-not (Test-Path -LiteralPath $a.raiz)) { Write-Host ('Acervo ' + $a.id + ': pasta ausente, fica de fora.'); continue }
    $t = Tamanho $a.raiz
    $total += $t
    $acervos += $a
    Write-Host ('Acervo ' + $a.id + ': ' + [math]::Round($t / 1GB, 2) + ' GB')
  }
  if ($acervos.Count -eq 0) { Falhar 'nenhum acervo com pasta presente para levar.' }
  $livre = Livre $Destino
  Write-Host ('Total ' + [math]::Round($total / 1GB, 2) + ' GB; livres no destino: ' + [math]::Round($livre / 1GB, 1) + ' GB')
  if ($livre -ge 0 -and $livre -lt [int64]($total * 1.05)) { Falhar 'espaco livre insuficiente no destino.' }
  New-Item -ItemType Directory -Force -Path (Join-Path $alvo 'acervos') | Out-Null
  $levados = @()
  foreach ($a in $acervos) {
    Write-Host ('Copiando ' + $a.id + ' ...')
    Copiar $a.raiz (Join-Path $alvo ('acervos\' + $a.id))
    $copia = $a.PSObject.Copy()
    $copia.raiz = 'acervos/' + $a.id
    $levados += $copia
  }
  GravarJson (Join-Path $alvo 'acervos_bundle.json') ([pscustomobject]@{ acervos = @($levados) })
  $indice = Join-Path $Dados 'acervo\indice.json'
  if (Test-Path -LiteralPath $indice) { Copy-Item -LiteralPath $indice -Destination (Join-Path $alvo 'indice.json') }
  Copy-Item -LiteralPath $PSCommandPath -Destination (Join-Path $alvo 'Forge-Offline.ps1')
  $man = [pscustomobject]@{
    bundle = 'The Forge Offline'; montado_em = (Get-Date -Format 's'); bytes = $total
    acervos = @($levados | ForEach-Object { [pscustomobject]@{ id = $_.id; licenca = $_.licenca; atribuicao = $_.atribuicao; fonte = $_.fonte } })
    instalar = 'powershell -ExecutionPolicy Bypass -File Forge-Offline.ps1 -Instalar -Bundle <esta pasta> -Dados <raiz de dados da The Forge>'
  }
  GravarJson (Join-Path $alvo 'manifesto.json') $man
  Write-Host ''
  Write-Host ('Bundle offline pronto em ' + $alvo) -ForegroundColor Green
  Write-Host 'Leve a pasta inteira. Na estacao sem internet, rode o Forge-Offline.ps1 que esta dentro dela, com -Instalar.'
  Sair 0
}

if ($Instalar) {
  if (-not $Bundle) { Falhar 'informe -Bundle, a pasta TheForge_Offline_... trazida no disco.' }
  $bArq = Join-Path $Bundle 'acervos_bundle.json'
  if (-not (Test-Path -LiteralPath $bArq)) { Falhar ('esta pasta nao e um bundle da The Forge: falta ' + $bArq) }
  $b = LerJson $bArq
  $imagens = Join-Path $Dados 'acervo\imagens'
  $total = Tamanho (Join-Path $Bundle 'acervos')
  $livre = Livre $Dados
  if ($livre -ge 0 -and $livre -lt [int64]($total * 1.05)) { Falhar 'espaco livre insuficiente na raiz de dados.' }
  New-Item -ItemType Directory -Force -Path $imagens | Out-Null
  $regArq = Join-Path $Dados 'acervo\acervos.json'
  $reg = if (Test-Path -LiteralPath $regArq) { LerJson $regArq } else { [pscustomobject]@{ acervos = @() } }
  $ids = @($b.acervos | ForEach-Object { $_.id })
  $novos = @(@($reg.acervos) | Where-Object { $_ -and ($ids -notcontains $_.id) })
  foreach ($a in @($b.acervos)) {
    $dest = Join-Path $imagens $a.id
    Write-Host ('Instalando ' + $a.id + ' ...')
    Copiar (Join-Path $Bundle ($a.raiz -replace '/', '\')) $dest
    $copia = $a.PSObject.Copy()
    $copia.raiz = $dest
    $copia | Add-Member -NotePropertyName origem -NotePropertyValue 'bundle offline da The Forge' -Force
    $novos += $copia
  }
  GravarJson $regArq ([pscustomobject]@{ acervos = @($novos) })
  $bIndice = Join-Path $Bundle 'indice.json'
  if (Test-Path -LiteralPath $bIndice) {
    $idx = Join-Path $Dados 'acervo\indice.json'
    $vem = LerJson $bIndice
    $fica = @()
    if (Test-Path -LiteralPath $idx) { $fica = @((LerJson $idx).imagens | Where-Object { $ids -notcontains $_.acervo }) }
    $todas = @($fica) + @(@($vem.imagens) | Where-Object { $ids -contains $_.acervo })
    $vem.imagens = $todas
    $vem.total = $todas.Count
    GravarJson $idx $vem
  }
  Write-Host ''
  Write-Host ('Acervos instalados em ' + $imagens + ': ' + ($ids -join ', ')) -ForegroundColor Green
  Sair 0
}
