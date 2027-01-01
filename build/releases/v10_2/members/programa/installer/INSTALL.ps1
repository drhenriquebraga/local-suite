param([switch]$AbrirAoFinal, [string]$Nome, [string]$Email, [string]$Funcao, [string]$Instituicao, [string]$Cidade, [string]$Pais, [string]$Finalidade)

$ErrorActionPreference = "Stop"
$QUEM = @{ nome = $Nome; email = $Email; funcao = $Funcao; instituicao = $Instituicao; cidade = $Cidade; pais = $Pais; finalidade = $Finalidade }

$PRESERVAR = @(
    "radai_watcher.config",
    "_dados.txt",
    "_bundle.txt",
    "calibracao",
    "registro",
    "radai_status.json",
    "nomes_proprios.json",
    "protocolos_proprios.json", "protocolos_neuro.json",
    ".personalizacoes-pendentes.json",
    ".suite-config-pendente.json",
    ".suite-config-anterior.json",
    "local-suite-dicas-vistas.json",
    "local-suite-novidades-vista.json",
    "suite-profile.json",
    "Plugins"
)
$PRESERVAR_PADRAO = @("*.log")

$ESSENCIAIS = @(
    "python\python.exe",
    "radai_validar_pesos_instalacao.py",
    "data\licencas_suite.json",
    "data\ajuda-tasks\fontes.json",
    "maintenance\TERMOS_SUITE.ps1",
    "radai_watcher.py",
    "engine.py",
    "radai_geom.py",
    "RADIOTERAPIA_AI_LOCAL_SUITE.cmd",
    "launchers\start_watcher.cmd",
    "ts_weights"
)

if (-not (Get-Command T -ErrorAction SilentlyContinue)) {
    function T { param([AllowEmptyString()][string]$Texto) return $Texto }
}
function Diga($txt)  { Write-Host (T $txt) }
function Anote($txt) { try { Add-Content -LiteralPath $script:LOG -Value $txt -Encoding UTF8 } catch { } }
function Passo($txt) { Diga ""; Diga ("-- " + $txt); Anote ("-- " + $txt) }

function Pare($txt) {
    Diga ""
    Diga "============================================================"
    Diga "  A INSTALACAO PAROU"
    Diga ""
    foreach ($l in ($txt -split "`n")) { Diga ("  " + $l) }
    Diga ""
    Diga ("  Log: " + $script:LOG)
    Diga "============================================================"
    Anote ("ERROR: " + $txt)
    exit 1
}

function GravarOrigemDoBundle([string]$Pasta, [string]$Fonte, [string]$Versao = '') {
    $destinoRecibo = Join-Path $Pasta 'bundle-origem.json'
    $dadosOrigem = [ordered]@{schema='local-suite/installed-bundle/1'; product='principal'; source=$Fonte}
    switch ($Fonte) {
        'offline' {
            if ($Versao -notmatch '^[0-9]+(?:\.[0-9]+){1,3}\z') { throw 'Invalid offline bundle version.' }
            $dadosOrigem.version = $Versao
        }
        'pending' { $dadosOrigem.method = 'offline' }
        'online' { }
        default { throw 'Invalid dependency source.' }
    }
    $tempRecibo = Join-Path $Pasta ('.bundle-origem-' + [Guid]::NewGuid().ToString('N') + '.tmp')
    try {
        [IO.File]::WriteAllText($tempRecibo, ($dadosOrigem | ConvertTo-Json -Compress), [Text.UTF8Encoding]::new($false))
        if ([IO.File]::Exists($destinoRecibo)) {
            [IO.File]::Replace($tempRecibo,$destinoRecibo,[NullString]::Value)
        } else {
            [IO.File]::Move($tempRecibo,$destinoRecibo)
        }
    } finally {
        if ([IO.File]::Exists($tempRecibo)) { [IO.File]::Delete($tempRecibo) }
    }
}

function ConcluirOrigemDoBundle([string]$Pasta, [bool]$NoLugar, [string]$Versao) {
    if (-not $NoLugar) {
        GravarOrigemDoBundle $Pasta 'offline' $Versao
        return
    }
    $destinoRecibo = Join-Path $Pasta 'bundle-origem.json'
    if ([IO.File]::Exists($destinoRecibo)) {
        $reciboAnterior = [IO.File]::ReadAllText($destinoRecibo,[Text.Encoding]::UTF8) | ConvertFrom-Json
        if ($reciboAnterior.schema -ceq 'local-suite/installed-bundle/1' -and $reciboAnterior.product -ceq 'principal' -and
            $reciboAnterior.source -ceq 'pending' -and $reciboAnterior.method -ceq 'online') {
            GravarOrigemDoBundle $Pasta 'online'
        }
    }
}

function PortaDaInstalacao($pasta) {
    $p = 8777
    try {
        $cfg = Join-Path $pasta "radai_watcher.config"
        if (Test-Path -LiteralPath $cfg) {
            foreach ($l in (Get-Content -LiteralPath $cfg -Encoding UTF8)) {
                if ($l -match "^[\s\uFEFF]*PORT\s*=\s*(\d+)") { $p = [int]$Matches[1] }
            }
        }
    } catch { }
    return $p
}

function PortaViva($p) {
    try {
        $s = New-Object System.Net.Sockets.TcpClient
        $s.Connect("127.0.0.1", $p)
        $v = $s.Connected
        $s.Close()
        return $v
    } catch { return $false }
}

function EONossoPainel($p) {
    try {
        $req = [System.Net.WebRequest]::Create("http://127.0.0.1:" + $p + "/api/pulso")
        # GUARDA: sem Proxy nulo o pedido ao 127.0.0.1 vai ao proxy do Windows.
        $req.Proxy = $null
        $req.Timeout = 3000
        $resp = $req.GetResponse()
        try {
            $sr = New-Object System.IO.StreamReader($resp.GetResponseStream())
            $txt = $sr.ReadToEnd()
            $sr.Close()
        } finally { $resp.Close() }
        return ($txt -match '"radai"\s*:\s*true')
    } catch { return $false }
}

function PedirParaEncerrar($p) {
    try {
        $req = [System.Net.WebRequest]::Create("http://127.0.0.1:" + $p + "/api/encerrar")
        # GUARDA: sem Proxy nulo o pedido ao 127.0.0.1 vai ao proxy do Windows.
        $req.Proxy = $null
        $req.Method = "POST"
        $req.ContentType = "application/json"
        $req.Timeout = 5000
        $corpo = [System.Text.Encoding]::UTF8.GetBytes('{"modo":"tudo"}')
        $req.ContentLength = $corpo.Length
        $s = $req.GetRequestStream()
        $s.Write($corpo, 0, $corpo.Length)
        $s.Close()
        $req.GetResponse().Close()
        return $true
    } catch { return $false }
}

function _Prefixo($pasta) {
    try { $c = [System.IO.Path]::GetFullPath($pasta) } catch { $c = [string]$pasta }
    return ($c.TrimEnd('\') + '\')
}

function ProcessoDaPasta($id, $pasta) {
    # GUARDA: so python.exe ou pythonw.exe cujo executavel mora na pasta
    # instalada; outro Python da maquina nunca e encerrado.
    $p = $null
    try { $p = Get-CimInstance Win32_Process -Filter ("ProcessId=" + [int]$id) -ErrorAction Stop } catch { $p = $null }
    if (-not $p) { return $false }
    $nome = ([string]$p.Name).ToLower()
    if ($nome -ne "python.exe" -and $nome -ne "pythonw.exe") { return $false }
    $exe = [string]$p.ExecutablePath
    if (-not $exe) {
        try { $exe = [string](Get-Process -Id ([int]$id) -ErrorAction Stop).Path } catch { $exe = "" }
    }
    if (-not $exe) { return $false }
    return $exe.StartsWith((_Prefixo $pasta), [System.StringComparison]::OrdinalIgnoreCase)
}

function EstadoDoMotor($porta) {
    if (-not $env:LOCALAPPDATA) { return "" }
    return (Join-Path (Join-Path $env:LOCALAPPDATA "RADIOTERAPIA_AI") ("motor_" + $porta + ".json"))
}

function ProcessosDoApp($pasta, $porta) {
    $ids = @()
    $est = EstadoDoMotor $porta
    if ($est -and (Test-Path -LiteralPath $est -PathType Leaf)) {
        try {
            $j = [System.IO.File]::ReadAllText($est, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
            $idj = 0
            try { $idj = [int]$j.pid } catch { $idj = 0 }
            if ([string]$j.estado -eq "rodando" -and $idj -gt 0) {
                if (ProcessoDaPasta $idj $pasta) { $ids += $idj }
                elseif (Get-Process -Id $idj -ErrorAction SilentlyContinue) {
                    Diga ("  PID " + $idj + " recorded by the app is not the Python of this folder, so it was left alone.")
                }
            }
        } catch { }
    }
    $pfx = _Prefixo $pasta
    try {
        foreach ($p in @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" -ErrorAction Stop)) {
            $exe = [string]$p.ExecutablePath
            if ($exe -and $exe.StartsWith($pfx, [System.StringComparison]::OrdinalIgnoreCase)) {
                if ($ids -notcontains [int]$p.ProcessId) { $ids += [int]$p.ProcessId }
            }
        }
    } catch { }
    return $ids
}

function EsperarSumir($ids, $pasta, $segundos) {
    $fim = (Get-Date).AddSeconds($segundos)
    do {
        $vivos = @($ids | Where-Object { ProcessoDaPasta $_ $pasta })
        if ($vivos.Count -eq 0) { return }
        Start-Sleep -Milliseconds 300
    } while ((Get-Date) -lt $fim)
    return $vivos
}

function MarcarMotorEncerrado($porta, $ids) {
    $est = EstadoDoMotor $porta
    if (-not $est -or -not (Test-Path -LiteralPath $est -PathType Leaf)) { return }
    try {
        $j = [System.IO.File]::ReadAllText($est, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        if ([string]$j.estado -ne "rodando" -or ($ids -notcontains [int]$j.pid)) { return }
        $novo = '{"estado": "encerrado", "pid": ' + [int]$j.pid + ', "hora": "' +
                (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + '", "por": "atualizador"}'
        [System.IO.File]::WriteAllText($est, $novo, (New-Object System.Text.UTF8Encoding($false)))
    } catch { }
}

function EncerrarOApp($pasta) {
    $porta = PortaDaInstalacao $pasta
    $ids = @(ProcessosDoApp $pasta $porta)
    if ($ids.Count -eq 0) { return "nada" }
    Diga ("  The app is open from this folder (PID " + ($ids -join ", ") + "). Closing it now...")
    if ((PortaViva $porta) -and (EONossoPainel $porta)) {
        if (PedirParaEncerrar $porta) {
            Diga "  Asked the app to close, the same as Close everything in its menu. Waiting up to 30 s..."
            $vivos = @(EsperarSumir $ids $pasta 30)
        }
    }
    $aForca = @()
    for ($rodada = 0; $rodada -lt 3; $rodada++) {
        $agora = @(ProcessosDoApp $pasta $porta)
        if ($agora.Count -eq 0) { break }
        foreach ($i in $agora) {
            if (-not (ProcessoDaPasta $i $pasta)) { continue }
            try {
                Stop-Process -Id $i -Force -ErrorAction Stop
                $aForca += $i
                Diga ("  It did not close by itself, so it was ended: PID " + $i)
            } catch {
                Diga ("  Could not end PID " + $i + " (" + $_.Exception.Message + ")")
            }
        }
        $vivos = @(EsperarSumir $agora $pasta 10)
    }
    if ($aForca.Count -gt 0) { MarcarMotorEncerrado $porta $aForca }
    $resto = @(ProcessosDoApp $pasta $porta)
    if ($resto.Count -gt 0) {
        $script:PidsQueFicaram = $resto
        Diga ("  Still open: PID " + ($resto -join ", "))
        return "resistiu"
    }
    Diga ("  The app is closed (PID " + ($ids -join ", ") + ").")
    return "encerrado"
}

function CriarAtalhos($DESTINO, $RAIZ) {
    # GUARDA: a mesma no INSTALL.ps1 e no UPDATE.ps1, letra a letra; o
    # atalho que a pessoa apagou volta, e o nome antigo sai.
    $alvo = Join-Path $DESTINO "RADIOTERAPIA_AI_LOCAL_SUITE.cmd"
    if (-not (Test-Path -LiteralPath $alvo)) {
        $alvo = Join-Path $DESTINO "ABRIR_AUTO_CONTORNO.cmd"
    }
    if (-not (Test-Path -LiteralPath $alvo)) {
        $alvo = Join-Path $DESTINO "start_watcher.cmd"
    }
    if (-not (Test-Path -LiteralPath $alvo)) {
        Diga "   WARNING: start_watcher.cmd is not in the package, so no shortcut was created."
        return 0
    }
    $icone = ""
    foreach ($n in @("favicon.ico", "radioterapia_ai.ico")) {
        $c = Join-Path $DESTINO $n
        if (Test-Path -LiteralPath $c) { $icone = $c; break }
    }
    $temIcone = [bool]$icone

    if ($env:RADAI_ATALHOS_NA_RAIZ) {
        $menu = Join-Path $RAIZ "_atalhos_menu"
        $destinos = @(
            @{ pasta = (Join-Path $RAIZ "_atalhos_desktop"); rotulo = "Desktop (test mode)" },
            @{ pasta = $menu;                                rotulo = "Start menu (test mode)" }
        )
    } else {
        $menu = Join-Path ([Environment]::GetFolderPath("Programs")) "Local Suite"
        $destinos = @(
            @{ pasta = [Environment]::GetFolderPath("Desktop"); rotulo = "Desktop" },
            @{ pasta = $menu;                                   rotulo = "Start menu" }
        )
    }

    $feitos = 0
    foreach ($d in $destinos) {
        try {
            if (-not (Test-Path -LiteralPath $d.pasta)) {
                New-Item -ItemType Directory -Path $d.pasta -Force | Out-Null
            }
            $lnk = Join-Path $d.pasta "Local Suite.lnk"

            $ws = New-Object -ComObject WScript.Shell
            $s = $ws.CreateShortcut($lnk)
            $s.TargetPath       = $alvo
            $s.WorkingDirectory = $DESTINO
            $s.Description      = "Local Suite - codigo original: Henrique Braga (abre em http://127.0.0.1:8777/)"
            if ($temIcone) { $s.IconLocation = ($icone + ',0') }
            $s.Save()
            $feitos++
            $pastasAntigas = @($d.pasta)
            if (-not $env:RADAI_ATALHOS_NA_RAIZ -and $d.pasta -eq $menu) {
                $pastasAntigas += Join-Path ([Environment]::GetFolderPath("Programs")) "Radioterapia.AI"
            }
            foreach ($pastaAntiga in $pastasAntigas) {
                foreach ($nomeAntigo in @("Radioterapia.ai Local Suite.lnk", "Auto Contorno - Radioterapia.ai.lnk")) {
                    $antigo = Join-Path $pastaAntiga $nomeAntigo
                    if (Test-Path -LiteralPath $antigo -PathType Leaf) {
                        try {
                            $anterior = $ws.CreateShortcut($antigo)
                            if ($anterior.TargetPath -and
                                [string]::Equals([IO.Path]::GetDirectoryName($anterior.TargetPath), $DESTINO.TrimEnd('\'), [StringComparison]::OrdinalIgnoreCase)) {
                                Remove-Item -LiteralPath $antigo -Force -ErrorAction Stop
                            }
                        } catch { Anote ("old shortcut kept: " + $_.Exception.Message) }
                    }
                }
            }
            Diga ("   " + $d.rotulo + ": " + $lnk)
        } catch {
            Diga ("   WARNING: could not create the shortcut in " + $d.rotulo + ".")
            Anote ("shortcut " + $d.rotulo + " failed: " + $_.Exception.Message)
        }
    }
    if (-not $temIcone) {
        Diga "   (no icon file in the package: the shortcuts use the default icon)"
        Anote "no icon"
    }
    if ($feitos -eq 0) {
        Diga ("   Open it directly: " + $alvo)
    }
    return $feitos
}

$AQUI = $env:RADAI_PASTA_PACOTE
if (-not $AQUI) {
    try { if ($MyInvocation.MyCommand.Path) { $AQUI = Split-Path -Parent $MyInvocation.MyCommand.Path } } catch { }
}
if (-not $AQUI) { $AQUI = $PSScriptRoot }
if (-not $AQUI) { $AQUI = (Get-Location).Path }
$AQUI = $AQUI.TrimEnd('\')
# GUARDA: no lugar (instalacao direta), a carga JA e o destino; nada se copia e nada se apaga.
$NO_LUGAR = ''
if ($env:RADAI_INSTALAR_NO_LUGAR) { $NO_LUGAR = $env:RADAI_INSTALAR_NO_LUGAR.Trim().TrimEnd('\') }

try {
    $mod = Join-Path $AQUI 'languages.ps1'
    if (Test-Path -LiteralPath $mod) {
        . $mod
        [void](Carregar-Idiomas $AQUI)
        $idi = ''
        if ($env:RADAI_IDIOMA) {
            $idi = $env:RADAI_IDIOMA
        } else {
            $f = Join-Path $AQUI 'idioma.txt'
            if ($NO_LUGAR) { $f = Join-Path $NO_LUGAR 'idioma.txt' }
            if (Test-Path -LiteralPath $f) {
                $idi = (Get-Content -LiteralPath $f -Raw -Encoding UTF8).Trim()
            }
        }
        if ($idi) { Idioma-Definir $idi }
    }
} catch { }
$script:LOG = Join-Path $AQUI "INSTALL_LOG.txt"
if ($NO_LUGAR) { $script:LOG = Join-Path $NO_LUGAR "INSTALL_LOG.txt" }
Set-Content -LiteralPath $script:LOG -Value ("install " + (Get-Date -Format "dd/MM/yyyy HH:mm:ss")) -Encoding UTF8
Anote ("folder: " + $AQUI)

$folha = Split-Path -Leaf $AQUI
if ($folha -match '^Temp\d+_') {
    Pare ("You are running this from inside the .zip file.`n" +
          "Windows extracted only this file to a temporary folder,`n" +
          "and the rest of the package did not come with it.`n`n" +
          "WHAT TO DO: close this window. Right-click the .zip,`n" +
          "choose 'Extract all...', and only then run the INSTALL.cmd`n" +
          "inside the extracted folder.")
}

Passo "Reading the package information"
$arqEntrega = Join-Path $AQUI "entrega.txt"
if ($NO_LUGAR) { $arqEntrega = Join-Path $NO_LUGAR "entrega.txt" }
if (-not (Test-Path -LiteralPath $arqEntrega)) {
    Pare ("entrega.txt was not found in this folder:`n  " + $AQUI + "`n`n" +
          "It says which program and version this package installs.`n" +
          "The .zip was probably not fully extracted.")
}
$campos = @{}
foreach ($linha in [System.IO.File]::ReadAllLines($arqEntrega, [System.Text.Encoding]::UTF8)) {
    $l = $linha.Trim()
    if ($l -eq "" -or $l.StartsWith("#") -or (-not $l.Contains("="))) { continue }
    $i = $l.IndexOf("=")
    $campos[$l.Substring(0, $i).Trim().ToUpper()] = $l.Substring($i + 1).Trim()
}
$PROJETO = $campos["PROJETO"]
$VERSAO  = $campos["VERSAO"]
if (-not $PROJETO) { Pare "entrega.txt has no PROJETO= line." }
if (-not $VERSAO)  { Pare "entrega.txt has no VERSAO= line." }
$versaoBundleOrigem = $VERSAO
if (-not $NO_LUGAR -and $env:RADAI_PASTA_PACOTE -and $env:RADAI_BUNDLE_ORIGEM) {
    $versaoBundleOrigem = $env:RADAI_BUNDLE_ORIGEM
}
if (-not $NO_LUGAR -and $versaoBundleOrigem -notmatch '^[0-9]+(?:\.[0-9]+){1,3}\z') { Pare 'Invalid offline bundle version.' }
Diga ("   Program: " + $PROJETO + "   version: " + $VERSAO)
Anote ("project=" + $PROJETO + " version=" + $VERSAO)

Passo "Checking the package contents (this may take a minute)"
$CARGA = Join-Path $AQUI $PROJETO
if ($NO_LUGAR) { $CARGA = $NO_LUGAR }
if (-not (Test-Path -LiteralPath $CARGA)) {
    Pare ("The folder '" + $PROJETO + "' was not found here:`n  " + $AQUI + "`n`n" +
          "It contains the program. Extract the WHOLE .zip before installing.")
}
$faltando = @()
foreach ($e in $ESSENCIAIS) {
    if (-not (Test-Path -LiteralPath (Join-Path $CARGA $e))) { $faltando += $e }
}
if ($faltando.Count -gt 0) {
    Pare ("The package is incomplete. Not found:`n  " + ($faltando -join "`n  ") + "`n`n" +
          "This usually means an interrupted download or a partial extraction.`n" +
          "Download it again and extract the whole .zip.")
}
$n = (Get-ChildItem -LiteralPath $CARGA -Recurse -File -ErrorAction SilentlyContinue).Count
Diga ("   " + $n + " files. Everything required is here.")

Passo "Terms of use"
$catalogoArquivo = Join-Path $CARGA 'data/licencas_suite.json'
$helperTermos = Join-Path (Split-Path -Parent $PSScriptRoot) 'packager/TERMOS_SUITE.ps1'
if ((Split-Path -Leaf $PSScriptRoot) -ne 'installer' -or -not (Test-Path -LiteralPath $helperTermos -PathType Leaf)) {
    $helperTermos = Join-Path $CARGA 'maintenance/TERMOS_SUITE.ps1'
}
. $helperTermos
$politicaSetup = Join-Path (Split-Path -Parent $PSScriptRoot) 'app/data/termos_instalador.json'
if ((Split-Path -Leaf $PSScriptRoot) -eq 'installer' -and (Test-Path -LiteralPath $politicaSetup -PathType Leaf)) {
    $script:PoliticaDoSetup = $politicaSetup
}
$perfilPacote = 'full'
$perfilArquivo = Join-Path $CARGA 'suite-profile.json'
if (Test-Path -LiteralPath $perfilArquivo) { $perfilPacote = (Get-Content -LiteralPath $perfilArquivo -Raw -Encoding UTF8 | ConvertFrom-Json).profile }
$ausentes = @('cads_open','moose','nv_segment_ct' | Where-Object { -not (Test-Path -LiteralPath (Join-Path (Join-Path $CARGA 'modelos') $_)) })
$reciboEstacao = Solicitar-TermosSuite $catalogoArquivo $perfilPacote -Omitidos $ausentes
if (-not $reciboEstacao) { Diga 'Installation cancelled.'; exit 2 }
$decisao = [IO.File]::ReadAllText($reciboEstacao,[Text.Encoding]::UTF8) | ConvertFrom-Json
$script:OmitirModelos = @(@($ausentes) + @($decisao.omitidos) | Sort-Object -Unique)

$validadorBase = Join-Path (Split-Path -Parent $PSScriptRoot) 'app/radai_validar_pesos_instalacao.py'
if ((Split-Path -Leaf $PSScriptRoot) -ne 'installer' -or -not (Test-Path -LiteralPath $validadorBase -PathType Leaf)) {
    $validadorBase = Join-Path $CARGA 'radai_validar_pesos_instalacao.py'
}
& (Join-Path $CARGA "python\python.exe") -B $validadorBase $CARGA
if ($LASTEXITCODE -ne 0) { Pare "The required models did not pass the check. See the error above and check the package." }

$PADRAO_RAIZ = "C:\RADIOTERAPIA_AI"

$PRECISA = 0
if (-not $NO_LUGAR) { try {
    $PRECISA = [int64](((Get-ChildItem -LiteralPath $CARGA -Recurse -File `
                          -ErrorAction SilentlyContinue) |
                        Measure-Object -Property Length -Sum).Sum * 1.10)
} catch { $PRECISA = 0 } }

function _Livre($caminho) {
    try {
        $q = [System.IO.Path]::GetPathRoot($caminho)
        if (-not $q) { return -1 }
        return (New-Object System.IO.DriveInfo($q)).AvailableFreeSpace
    } catch { return -1 }
}
function _GB($b) { if ($b -lt 0) { return "?" } return ("{0:N1} GB" -f ($b / 1GB)) }

$RAIZ = $env:RADAI_RAIZ_INSTALACAO
if ($NO_LUGAR) {
    $RAIZ = Split-Path -Parent $NO_LUGAR
    Diga "   instalacao direta: o programa ja esta na pasta final"
} elseif ($RAIZ) {
    Diga "   (folder defined by RADAI_RAIZ_INSTALACAO)"
} else {
    if ($PRECISA -gt 0) { Diga ("   The package needs " + (_GB $PRECISA) + " installed") }

    $unidades = @()
    foreach ($d in [System.IO.DriveInfo]::GetDrives()) {
        try {
            if (-not $d.IsReady) { continue }
            if ($d.DriveType -ne [System.IO.DriveType]::Fixed) { continue }
            $unidades += [pscustomobject]@{
                Raiz  = (Join-Path $d.Name "RADIOTERAPIA_AI")
                Livre = $d.AvailableFreeSpace
                Cabe  = ($PRECISA -le 0 -or $d.AvailableFreeSpace -gt $PRECISA)
            }
        } catch { }
    }
    $sugestao = $null
    $pad = $unidades | Where-Object { $_.Raiz -eq $PADRAO_RAIZ -and $_.Cabe }
    if ($pad) { $sugestao = $PADRAO_RAIZ }
    else {
        $m = $unidades | Where-Object { $_.Cabe } |
             Sort-Object Livre -Descending | Select-Object -First 1
        if ($m) { $sugestao = $m.Raiz }
    }
    if (-not $sugestao) { $sugestao = $PADRAO_RAIZ }

    foreach ($u in $unidades) {
        $marca = "   "
        if ($u.Raiz -eq $sugestao) { $marca = " > " }
        $cabe = ""
        if (-not $u.Cabe) { $cabe = "   (not enough space)" }
        Diga ($marca + $u.Raiz + "   free: " + (_GB $u.Livre) + $cabe)
    }

    if ($env:RADAI_DESTINO_AUTO) {
        $RAIZ = $sugestao
        Diga "   Chosen automatically by RADAI_DESTINO_AUTO"
    } else {
        try {
            $r = Read-Host ("   Where to install? ENTER for " + $sugestao)
        } catch {
            $r = ""
            Diga "   (no console: using the suggested folder)"
        }
        if ($r) { $r = $r.Trim().Trim([char]34) }
        if (-not $r) { $RAIZ = $sugestao }
        elseif ($r.Length -le 3 -and $r -match "^[A-Za-z]:?\\?$") {
            $RAIZ = Join-Path ($r.Substring(0,1) + ":\") "RADIOTERAPIA_AI"
        } else { $RAIZ = $r }
    }
}

$livre = _Livre $RAIZ
if ((-not $NO_LUGAR) -and $PRECISA -gt 0 -and $livre -ge 0 -and $livre -lt $PRECISA) {
    Diga ""
    Diga ("   WARNING: " + $RAIZ + " has " + (_GB $livre) + " free and the package")
    Diga ("   needs " + (_GB $PRECISA) + ". The copy may stop before the end.")
    Diga ""
    Anote ("not enough space: free=" + $livre + " needed=" + $PRECISA)
}
if (-not $NO_LUGAR) {
  try {
    if (-not (Test-Path -LiteralPath $RAIZ)) { New-Item -ItemType Directory -Path $RAIZ -Force | Out-Null }
    $teste = Join-Path $RAIZ ("_escrita_" + $PID + ".tmp")
    [System.IO.File]::WriteAllText($teste, "x")
    Remove-Item -LiteralPath $teste -Force
  } catch {
    Diga ("   WARNING: no permission to write in " + $RAIZ + ".")
    $RAIZ = Join-Path $env:LOCALAPPDATA "RADIOTERAPIA_AI"
    Diga ("   Using the folder of this user: " + $RAIZ)
    Anote "using LOCALAPPDATA instead"
    if (-not (Test-Path -LiteralPath $RAIZ)) { New-Item -ItemType Directory -Path $RAIZ -Force | Out-Null }
  }
}
$folha = Split-Path -Leaf $RAIZ
$instalacaoDetectada = $env:RADAI_RAIZ_INSTALACAO -and
    (Test-Path -LiteralPath (Join-Path $RAIZ 'radai_watcher.py') -PathType Leaf) -and
    ((Test-Path -LiteralPath (Join-Path $RAIZ 'entrega.txt') -PathType Leaf) -or
     (Test-Path -LiteralPath (Join-Path $RAIZ 'python\python.exe') -PathType Leaf))
if ($NO_LUGAR) {
    $DESTINO = $NO_LUGAR
    Anote ("destination=in place")
} elseif ($instalacaoDetectada -or ($folha -and ($folha -eq $PROJETO))) {
    $DESTINO = $RAIZ
    Anote ('destination=root')
} else {
    $DESTINO = Join-Path $RAIZ $PROJETO
}
Diga ("   " + $DESTINO)
Anote ("destination=" + $DESTINO)

Passo "Looking for a previous installation"
# GUARDA: regra unica do registro: no PAI da pasta do programa, nunca dentro dela.
$REGISTRO = Join-Path (Split-Path -Parent $DESTINO) "_instalados.json"
$anterior = $null
if (Test-Path -LiteralPath $REGISTRO) {
    try {
        $j = [System.IO.File]::ReadAllText($REGISTRO, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        if ($j.PSObject.Properties.Name -contains $PROJETO) { $anterior = $j.$PROJETO.versao }
    } catch { Anote "installation list unreadable; it will be created again" }
}
if ((-not $anterior) -and (Test-Path -LiteralPath $DESTINO)) { $anterior = "(desconhecida)" }

if ($anterior) {
    Diga ("   Already installed: version " + $anterior + ". Now installing " + $VERSAO)
    Anote ("previous=" + $anterior)
    $cmp = $null
    try { $cmp = ([version]$VERSAO).CompareTo([version]$anterior) } catch { }
    if ((-not $NO_LUGAR) -and $cmp -ne $null -and $cmp -lt 0) {
        Diga ""
        Diga ("   ATTENTION: the installed version (" + $anterior + ") is NEWER than the")
        Diga ("   one in this package (" + $VERSAO + "). Installing will bring back an older version.")
        Diga ""
        $r = ""
        try { $r = Read-Host "   Continue anyway? (type YES to continue)" }
        catch { Diga "   (no console to ask)" }
        if ($r -notin @("YES", "SIM")) { Diga ""; Diga "   Cancelado. Nada foi alterado."; Anote "downgrade refused"; exit 2 }
    } elseif ($cmp -ne $null -and $cmp -eq 0) {
        Diga "   Same version: the program files will be written again."
    }
} else {
    Diga "   None. This is a new installation."
}

$REGISTRO_DE_QUEM = Join-Path $DESTINO 'registro\instalacao.json'
# GUARDA: quem chama com RADAI_IDENTIFICACAO, ou no lugar, ja perguntou quem instala e grava o registro.
$perguntar = -not $NO_LUGAR -and -not $env:RADAI_IDENTIFICACAO
$semTela = $env:RADAI_DESTINO_AUTO -or -not [Environment]::UserInteractive -or [Environment]::GetCommandLineArgs() -contains '-NonInteractive'
if ($perguntar -and -not (Test-Path -LiteralPath $REGISTRO_DE_QUEM -PathType Leaf)) {
    Passo "Who is installing"
    if (@(Falta-NaIdentificacao $QUEM).Count) {
        if ($semTela) {
            Pare ("The installer has to record who is installing. Without a screen, use:`n`n" +
                  "  INSTALL.ps1 -Nome `"...`" -Email `"...`" -Instituicao `"...`"`n`n" +
                  "Optional: -Funcao medico|fisico|dosimetrista|ti|pesquisa|outro`n" +
                  "          -Cidade `"...`" -Pais `"...`" -Finalidade ensino|pesquisa|avaliacao")
        }
        $QUEM = Pedir-IdentificacaoSuite $null $false $QUEM
        if (-not $QUEM) { Diga 'Installation cancelled.'; Anote 'identification cancelled'; exit 2 }
    }
    Diga "   It stays on this computer. At the end you check it and decide whether to send it."
} else { $QUEM = $null }

$guardados = @()
if (Test-Path -LiteralPath $DESTINO) {
    Passo "Local data that will be kept"
    foreach ($nome in $PRESERVAR) {
        if (Test-Path -LiteralPath (Join-Path $DESTINO $nome)) { $guardados += $nome }
    }
    foreach ($padrao in $PRESERVAR_PADRAO) {
        foreach ($f in (Get-ChildItem -LiteralPath $DESTINO -Filter $padrao -File -ErrorAction SilentlyContinue)) {
            $guardados += $f.Name
        }
    }
    if ($guardados.Count -gt 0) {
        foreach ($g in $guardados) { Diga ("   Kept: " + $g) }
    } else {
        Diga "   Nothing to keep (the previous installation has no local data)"
    }
    Anote ("kept: " + ($guardados -join ", "))
}

if ((-not $NO_LUGAR) -and (Test-Path -LiteralPath (Join-Path $DESTINO "radai_watcher.py"))) {
    Passo "Checking whether the app is open from this folder"
    # GUARDA: copiar por cima do app aberto prende arquivo e deixa codigo velho
    # em memoria; a regra e a do atualizador, que so encerra o Python da pasta.
    while ($true) {
        $enc = EncerrarOApp $DESTINO
        $preso = ($enc -eq "resistiu")
        if (-not $preso) {
            $pE = PortaDaInstalacao $DESTINO
            if (PortaViva $pE) {
                if (EONossoPainel $pE) {
                    Diga ("  Port " + $pE + " is still answered by Local Suite, from a")
                    Diga "  process that is not from this folder or could not be verified."
                    $preso = $true
                } else {
                    Diga ("  Port " + $pE + " is used by another program, which was left alone.")
                }
            }
        }
        if (-not $preso) {
            if ($enc -eq "nada") { Diga "  The app is not open from this folder." }
            Anote ("app open: " + $enc)
            break
        }
        Anote "app open: could not close it"
        Diga ""
        Diga "  Could not close the app that is open from this folder. Close it from"
        Diga "  its menu (Close, Close everything) or in Task Manager."
        $c = $null
        try { $c = Read-Host "  Try again? (Y/N)" } catch { $c = $null }
        if ($null -eq $c) {
            Pare ("The app is open from this folder and could not be closed:`n  " + $DESTINO + "`n`n" +
                  "Nothing was copied. Close it from its menu (Close, Close everything)`n" +
                  "or in Task Manager, and run INSTALL.cmd again.")
        }
        if ($c.Trim().ToUpper() -notin @("Y", "S")) {
            Diga ""
            Diga "   Cancelado. Nada foi alterado."
            Anote "app open: cancelled"
            exit 2
        }
    }
}

Passo "Copying the program"
if ($NO_LUGAR) {
    Diga "   instalacao direta: o programa ja esta na pasta final, nada a copiar"
    Anote "copy=none (in place)"
} else {
Diga "   sao varios GB. Pode demorar. NAO feche esta janela."
if (-not (Test-Path -LiteralPath $DESTINO)) { New-Item -ItemType Directory -Path $DESTINO -Force | Out-Null }
GravarOrigemDoBundle $DESTINO 'pending'
$rcLog = Join-Path $AQUI "INSTALAR_COPIA_LOG.txt"
function ArgumentosCopiaDoPacote([string]$origem, [string]$destino) {
    @($origem, $destino, "/E", "/R:2", "/W:2", "/NFL", "/NDL", "/NP",
      "/XD", (Join-Path $origem "Plugins"), (Join-Path $destino "Plugins"), (Join-Path $origem "registro"), (Join-Path $origem "modelos/rocards"),
      "/XF", "bundle-origem.json", "pacote.json", "LICENCAS_COMPONENTES.json", "radai_watcher.config", "nomes_proprios.json", "protocolos_proprios.json", "protocolos_neuro.json",
                    ".personalizacoes-pendentes.json", ".suite-config-pendente.json",
                    ".suite-config-anterior.json", "local-suite-dicas-vistas.json", "local-suite-novidades-vista.json")
}
$argsDaCopia = @(ArgumentosCopiaDoPacote $CARGA $DESTINO)
if ($script:OmitirModelos.Count) {
    $argsDaCopia += '/XD'
    foreach ($modelo in $script:OmitirModelos) { $argsDaCopia += (Join-Path (Join-Path $CARGA 'modelos') $modelo) }
}
$rcArgs = @($argsDaCopia | ForEach-Object { '"' + $_ + '"' })
$proc = Start-Process -FilePath "robocopy.exe" -ArgumentList $rcArgs `
        -RedirectStandardOutput $rcLog -NoNewWindow -PassThru
try { $null = $proc.Handle } catch { }
$t0 = Get-Date
while (-not $proc.HasExited) {
    Start-Sleep -Seconds 15
    if ($proc.HasExited) { break }
    $gb = 0.0
    try {
        $soma = (Get-ChildItem -LiteralPath $DESTINO -Recurse -File `
                 -ErrorAction SilentlyContinue |
                 Measure-Object -Property Length -Sum).Sum
        if ($soma) { $gb = $soma / 1GB }
    } catch { }
    $seg = [int]((Get-Date) - $t0).TotalSeconds
    Diga ("   Copying... {0:N1} GB  ({1}m{2:00}s)" -f $gb,
          [int][math]::Floor($seg / 60), ($seg % 60))
}
$proc.WaitForExit()
$rc = $null
try { $rc = $proc.ExitCode } catch { }
if ($null -eq $rc) {
    Diga "   WARNING: the copy tool did not return a result code."
    Diga "   The file check below is what counts."
    Anote "robocopy without ExitCode"
} elseif ($rc -ge 8) {
    Pare ("The copy failed (robocopy " + $rc + ").`n" +
          "Details in: " + $rcLog + "`n`n" +
          "Usual causes: full disk, antivirus holding a file,`n" +
          "or the USB drive removed during the copy.")
}
if ($null -eq $rc) { Diga "   Copy finished (no result code)" }
else { Diga ("   Copy finished (robocopy " + $rc + ")") }
Anote ("robocopy=" + $rc)
}

$raizCachesBase = [IO.Path]::GetFullPath($DESTINO).TrimEnd('\') + '\'
$ajudaPublica = Join-Path $DESTINO 'data\ajuda-tasks'
foreach ($nomeRetirado in @('costelas-modelos.png','costelas-complemento.png','da-rocards.png','pulmoes.png')) {
    $obsoleto = Join-Path $ajudaPublica $nomeRetirado
    if ([IO.File]::Exists($obsoleto)) { [IO.File]::Delete($obsoleto) }
}
$raizPluginsPreservados = [IO.Path]::GetFullPath((Join-Path $DESTINO 'Plugins')).TrimEnd('\') + '\'
foreach ($pc in (Get-ChildItem -LiteralPath $DESTINO -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue)) {
    $cacheBaseAtual = [IO.Path]::GetFullPath($pc.FullName)
    if (-not $cacheBaseAtual.StartsWith($raizCachesBase, [StringComparison]::OrdinalIgnoreCase)) { throw 'Cache folder outside the installation.' }
    if ($cacheBaseAtual.StartsWith($raizPluginsPreservados, [StringComparison]::OrdinalIgnoreCase)) { continue }
    try { Remove-Item -LiteralPath $cacheBaseAtual -Recurse -Force } catch { }
}

function HashCodigoNeuroLegado([string]$arquivo) {
    $algoritmo = [Security.Cryptography.SHA256]::Create()
    $leitor = [IO.File]::OpenRead($arquivo)
    try { return ([BitConverter]::ToString($algoritmo.ComputeHash($leitor))).Replace('-', '').ToLowerInvariant() }
    finally { $leitor.Dispose(); $algoritmo.Dispose() }
}
foreach ($nomeNeuroLegado in @("radai_nidus.py", "radai_nidus_screen.py")) {
    $fonteNeuroLegado = Join-Path $DESTINO $nomeNeuroLegado
    if (Test-Path -LiteralPath $fonteNeuroLegado -PathType Leaf) {
        $hashNeuroLegado = (HashCodigoNeuroLegado $fonteNeuroLegado)
        $pastaNeuroBackup = Join-Path $DESTINO ".migration-backups\neuro-rt-v1"
        New-Item -ItemType Directory -Path $pastaNeuroBackup -Force | Out-Null
        $arquivoNeuroBackup = Join-Path $pastaNeuroBackup ($hashNeuroLegado + "-" + $nomeNeuroLegado)
        if (-not (Test-Path -LiteralPath $arquivoNeuroBackup)) {
            Copy-Item -LiteralPath $fonteNeuroLegado -Destination $arquivoNeuroBackup -ErrorAction Stop
        }
        if ((HashCodigoNeuroLegado $arquivoNeuroBackup) -ne $hashNeuroLegado) {
            throw "The backup of the old Nidus module does not match, so the file was not removed."
        }
    }
}

$ORFAOS = @(
    "radai_lung_plugin.py",
    "radai_lung_install.py",
    "data\licencas_lung\HAI-DEF-Terms.html",
    "data\licencas_lung\HAI-DEF-Prohibited-Use-Policy.html",
    "tools\test_lung_install.py",
    "tools\test_large_lung_bundle_v819.py",
    "tools\test_plugin_optional_resources.py",
    "tools\test_weight_operations_v819.py",
    "data\ajuda-tasks\costelas-modelos.png",
    "data\ajuda-tasks\costelas-complemento.png",
    "data\ajuda-tasks\da-rocards.png",
    "data\ajuda-tasks\pulmoes.png",
    "data\requirements-rocards.txt",
    "data\wheels-rocards-win64.json",
    "radai_plugin_coronarias.py",
    "radai_coronarias_ui.py",
    "radai_coronarias_ui_i18n.py",
    "radai_rocards.py",
    "radai_rocards_dependencies.py",
    "radai_rocards_gap.py",
    "radai_rocards_offline.py",
    "radai_rocards_worker.py",
    "radai_nidus.py",
    "radai_nidus_screen.py",
    "radai_calibrator.py",
    "radai_compiler.py",
    "radai_crosscheck.py",
    "radai_studio.py",
    "tools\test_calibrator.py",
    "maintenance\verify.cmd",
    "ferramentas\iniciar_vigia.cmd",
    "ferramentas\abrir_janela.cmd",
    "iniciar_motor.cmd",
    "ferramentas\iniciar_motor.cmd",
    "launchers\start_engine.cmd",
    "radai_breast.py",
    "radai_anatomy_base.py",
    "docs\literature\anatomy_base.json",
    "radai_corpus.py",
    "radai_deface.py",
    "radai_delivery_tps.py",
    "radai_demo.py",
    "radai_internal.py",
    "radai_nninteractive.py",
    "radai_pelvis.py",
    "radai_png.py",
    "radai_policy.py",
    "radai_reference.py",
    "radai_roadmap.py",
    "radai_suggestion.py",
    "radai_suite.py",
    "radai_thorax.py",
    "radai_thorax_screen.py",
    "radai_thorax_session.py",
    "radai_training.py",
    "radai_wanted.py",
    "radai_weights.py",
    "data\results_all_classes_v1.json",
    "data\results_all_classes_mr.json",
    "tools\test_breast.py",
    "tools\test_anatomy_base.py",
    "tools\test_corpus.py",
    "tools\test_deface.py",
    "tools\test_pelvis.py",
    "tools\test_thorax.py",
    "tools\test_training.py",
    "tools\test_wanted.py",
    "tools\demos.py",
    "tools\notice_da_demo.py",
    "tools\test_demo_app.py",
    "tools\test_demos.py",
    "tools\test_dicom_editor_bridge.py",
    "tools\compare_deliveries.py",
    "tools\extract_corsair.py",
    "tools\index_atlas.py",
    "tools\measure_cads_orientation.py",
    "tools\prova_conjunto_mse.py",
    "tools\read_literature.py",
    "tools\repair_rtstruct.py",
    "tools\resegment.py",
    "tools\scan_literature.py"
)
foreach ($o in $ORFAOS) {
    $po = Join-Path $DESTINO $o
    if (Test-Path -LiteralPath $po) {
        try { Remove-Item -LiteralPath $po -Force } catch { }
    }
}
$PASTAS_ORFAS = @("demo")
foreach ($o in $PASTAS_ORFAS) {
    $po = Join-Path $DESTINO $o
    if (Test-Path -LiteralPath $po -PathType Container) {
        try {
            Remove-Item -LiteralPath $po -Recurse -Force
            Diga ("   Removed the folder " + $o + "\, which the program no longer uses.")
            Anote ("unused folder removed: " + $o)
        } catch {
            Diga ("   WARNING: could not remove the folder " + $o + "\ (" + $_.Exception.Message + ")")
        }
    }
}

Passo "Checking the installation"
$faltando = @()
foreach ($e in $ESSENCIAIS) {
    if (-not (Test-Path -LiteralPath (Join-Path $DESTINO $e))) { $faltando += $e }
}
if ($faltando.Count -gt 0) {
    Pare ("The copy finished but files are missing in the destination:`n  " + ($faltando -join "`n  ") + "`n`n" +
          "The installation can NOT be used. See " + $rcLog)
}
foreach ($g in $guardados) {
    if (-not (Test-Path -LiteralPath (Join-Path $DESTINO $g))) {
        Pare ("The local data '" + $g + "' disappeared during the installation.`n" +
              "This is an installer defect. Do not continue.`n" +
              "Tell whoever manages this installation and keep the log.")
    }
}
Diga ("   " + $ESSENCIAIS.Count + " required files in place")
if ($guardados.Count -gt 0) { Diga ("   " + $guardados.Count + " local data item(s) unchanged") }

Passo "Creating the desktop and Start menu shortcuts"
[void](CriarAtalhos $DESTINO $RAIZ)

Passo "Updating the installation list"
$ok = $false
for ($tentativa = 1; $tentativa -le 5; $tentativa++) {
    try {
        $dados = New-Object System.Collections.Specialized.OrderedDictionary
        if (Test-Path -LiteralPath $REGISTRO) {
            try {
                $j = [System.IO.File]::ReadAllText($REGISTRO, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
                foreach ($prop in $j.PSObject.Properties) { $dados[$prop.Name] = $prop.Value }
            } catch {
                $bak = $REGISTRO + ".corrompido"
                Copy-Item -LiteralPath $REGISTRO -Destination $bak -Force
                Diga ("   WARNING: the installation list was unreadable. Copy saved in " + $bak)
                Anote "installation list damaged; starting again"
            }
        }
        $dados[$PROJETO] = [pscustomobject]@{
            versao  = $VERSAO
            data    = (Get-Date -Format "yyyy-MM-dd")
            caminho = $DESTINO
        }
        $txt = ($dados | ConvertTo-Json -Depth 5)
        [System.IO.File]::WriteAllText($REGISTRO, $txt, (New-Object System.Text.UTF8Encoding($false)))
        $ok = $true
        break
    } catch {
        Start-Sleep -Milliseconds (200 * $tentativa)
    }
}
if ($ok) {
    Diga ("   " + $PROJETO + " " + $VERSAO + " added to " + $REGISTRO)
} else {
    Diga "   WARNING: could not write the installation list."
    Diga "   The program works; only the remote diagnosis will not list it."
    Anote "installation list not written"
}
$regDentro = Join-Path $DESTINO "_instalados.json"
if ($ok -and (Test-Path -LiteralPath $regDentro -PathType Leaf)) {
    try {
        $jd = [System.IO.File]::ReadAllText($regDentro, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        if ($jd.PSObject.Properties.Name -contains $PROJETO) {
            $novoNome = $regDentro + ".antigo"
            if (Test-Path -LiteralPath $novoNome) {
                $novoNome = $regDentro + ".antigo_" + (Get-Date -Format "yyyyMMdd-HHmmss")
            }
            Move-Item -LiteralPath $regDentro -Destination $novoNome
            Diga ("   The old list inside the program folder was renamed to " + (Split-Path -Leaf $novoNome))
            Diga ("   (it is no longer read; the one in use is " + $REGISTRO + ")")
            Anote ("inner list renamed: " + $novoNome)
        }
    } catch {
        Diga ("   WARNING: could not rename the old list " + $regDentro)
        Anote ("inner list: " + $_.Exception.Message)
    }
}

Diga ""
Diga "============================================================"
$raizPyc = $DESTINO
$pythonPyc = Join-Path $DESTINO "python\python.exe"
$tempoPyc = [Diagnostics.Stopwatch]::StartNew()
Diga "  Preparing the first start, so the app opens faster (about 10 seconds)..."
try {
    if (-not (Test-Path -LiteralPath $pythonPyc -PathType Leaf)) { throw 'python' }
    & $pythonPyc -I -m compileall -q -r 0 -j 1 $raizPyc
    if ($LASTEXITCODE -ne 0) { throw 'compileall' }
    Diga ("  Ready ({0:F1} s)." -f $tempoPyc.Elapsed.TotalSeconds)
} catch {
    Diga ("  Not completed ({0:F1} s). The first start will do it and may take longer." -f $tempoPyc.Elapsed.TotalSeconds)
}
if (-not $NO_LUGAR -and [IO.File]::Exists((Join-Path $CARGA 'pacote.json'))) {
    $origemRecibo = Join-Path $CARGA 'pacote.json'
    $receita = [IO.File]::ReadAllText($origemRecibo) | ConvertFrom-Json
    if ($receita.schema -cne 'local-suite/resource-package/1' -or $receita.version -cne $versaoBundleOrigem) { Pare 'Invalid package identity.' }
    $alvoRecibo = Join-Path $DESTINO 'pacote.json'
    $temporario = Join-Path $DESTINO ('.pacote-' + [guid]::NewGuid().ToString('N') + '.tmp')
    try {
        [IO.File]::Copy($origemRecibo,$temporario)
        if ([IO.File]::Exists($alvoRecibo)) { [IO.File]::Replace($temporario,$alvoRecibo,[NullString]::Value) }
        else { [IO.File]::Move($temporario,$alvoRecibo) }
    } finally { if ([IO.File]::Exists($temporario)) { [IO.File]::Delete($temporario) } }
}
ConcluirOrigemDoBundle $DESTINO ([bool]$NO_LUGAR) $versaoBundleOrigem
Anote ("Python cache: {0:F2} s" -f $tempoPyc.Elapsed.TotalSeconds)
Diga ("  DONE. " + $PROJETO + " " + $VERSAO + " installed in:")
Diga ("  " + $DESTINO)
Diga ""
Diga "  PROXIMOS PASSOS:"
Diga "    1) Open the suite from the 'Local Suite' shortcut on the"
Diga "       desktop. The first time, it asks you to accept the terms."
Diga "    2) In Settings, Diagnostics and Records, click Diagnose:"
Diga "       it must show 0 missing."
Diga "    3) On the first start, after the terms, the program asks for"
Diga "       a favorite folder, which is optional. In ContourLab, open the"
Diga "       Watcher & Automatic Rounds card to choose the folders that"
Diga "       Automatic Rounds will read. The rings use the Eclipse / Monaco"
Diga "       pattern; for Xio / Focal, go to Settings, General."
Diga ""
Diga "  As estruturas entram no TPS como SUGESTAO NAO APROVADA"
Diga "  (sufixo _ai). Revisar e aprovar continua sendo ato medico."
Diga "============================================================"
if ($perguntar) {
    try {
        $pedido = $null
        if ($QUEM) { $pedido = @{ campos = $QUEM; tipo = 'instalacao'; termos = (Termos-DoRecibo $reciboEstacao); idioma = (IdiomaDosTermos); versao = $VERSAO } }
        $folhaDeQuem = Folha-DoRegistroSuite $pythonPyc (Join-Path $DESTINO 'radai_registro.py') $REGISTRO_DE_QUEM (Join-Path (Pasta-DoRegistroSuite) 'registro-local-suite.html') $pedido
        if ($folhaDeQuem) {
            Diga "  Record of the installation, to check and send from any browser:"
            Diga ("  " + $folhaDeQuem)
            if (-not $semTela) { Oferecer-FolhaSuite $folhaDeQuem }
        }
    } catch {
        Diga ("  The record of who installed was not saved: " + $_.Exception.Message)
        Anote ("installation record: " + $_.Exception.Message)
    }
}
Anote "OK"
if ($AbrirAoFinal -and -not $NO_LUGAR -and -not $env:RADAI_ATALHOS_NA_RAIZ -and
    -not $env:RADAI_PREPARADOR_AUTOTESTE -and -not $env:RADAI_DESTINO_AUTO -and
    [Environment]::UserInteractive -and -not [Console]::IsInputRedirected -and
    -not [Console]::IsOutputRedirected) {
    try {
        $lancador = Join-Path $DESTINO 'RADIOTERAPIA_AI_LOCAL_SUITE.cmd'
        Start-Process -FilePath $lancador -WorkingDirectory $DESTINO -WindowStyle Hidden -ErrorAction Stop
    } catch {
        Diga ("   " + $_.Exception.Message)
        Anote ("Could not open the suite: " + $_.Exception.Message)
    }
}
exit 0
