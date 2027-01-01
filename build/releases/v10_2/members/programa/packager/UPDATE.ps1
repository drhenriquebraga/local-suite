param([string]$Destino = "", [string]$Python = "", [switch]$SemPerguntar,
      [switch]$SoEncerrar, [switch]$SoDecidir, [int]$EsperarPid = 0,
      [switch]$Reabrir, [string]$SinalPronto = "", [string]$ChavePronto = "", [int]$TetoReabrirS = 300,
      [string]$ReciboDoPreparo = "", [switch]$SomenteLocal, [switch]$PeloPreparo, [switch]$SemAdicionais)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$AQUI = $PSScriptRoot
if (-not $AQUI) { $AQUI = Split-Path -Parent $MyInvocation.MyCommand.Path }
$PACOTE = Split-Path -Parent $AQUI
if (-not (Test-Path -LiteralPath (Join-Path $PACOTE "app"))) { $PACOTE = $AQUI }

$script:ConsoleExtra = $false
$script:ConsoleDisponivel = $false
try {
    if (-not ('RadaiConsoleAtualizacao' -as [type])) {
        Add-Type -TypeDefinition 'using System; using System.Text; using System.Runtime.InteropServices;
public static class RadaiConsoleAtualizacao {
 [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] static extern IntPtr CreateFile(string n,uint a,uint s,IntPtr x,uint c,uint f,IntPtr t);
 [DllImport("kernel32.dll")] static extern IntPtr GetStdHandle(int n);
 [DllImport("kernel32.dll")] static extern uint GetFileType(IntPtr h);
 [DllImport("kernel32.dll", CharSet=CharSet.Unicode)] static extern bool WriteConsole(IntPtr h,string t,uint n,out uint w,IntPtr r);
 [DllImport("kernel32.dll", CharSet=CharSet.Unicode)] static extern bool ReadConsole(IntPtr h,StringBuilder t,uint n,out uint w,IntPtr r);
 [DllImport("shell32.dll", CharSet=CharSet.Unicode)] static extern IntPtr CommandLineToArgvW(string t,out int n);
 [DllImport("kernel32.dll")] static extern IntPtr LocalFree(IntPtr p);
 public static string[] Argumentos(string t) { int n; IntPtr p=CommandLineToArgvW(t,out n); if(p==IntPtr.Zero) return new string[0]; try { var a=new string[n]; for(int i=0;i<n;i++) a[i]=Marshal.PtrToStringUni(Marshal.ReadIntPtr(p,i*IntPtr.Size)); return a; } finally { LocalFree(p); } }
 static IntPtr saida=IntPtr.Zero;
 public static bool Abrir() { saida=CreateFile("CONOUT$",0x40000000,3,IntPtr.Zero,3,0,IntPtr.Zero); return saida!=IntPtr.Zero && saida!=new IntPtr(-1); }
 [DllImport("kernel32.dll")] static extern uint GetConsoleProcessList(uint[] p,uint n);
 public static bool Propria() { return GetConsoleProcessList(new uint[2],2)==1; }
 public static bool Redirecionada() { return GetFileType(GetStdHandle(-11))!=2; }
 public static void Escrever(string t) { uint n; WriteConsole(saida,t,(uint)t.Length,out n,IntPtr.Zero); }
 public static string Ler() { IntPtr h=CreateFile("CONIN$",0xC0000000,3,IntPtr.Zero,3,0,IntPtr.Zero); if(h==IntPtr.Zero || h==new IntPtr(-1)) return ""; uint n; var b=new StringBuilder(256); return ReadConsole(h,b,255,out n,IntPtr.Zero) ? b.ToString().Trim() : ""; }
}' | Out-Null
    }
    # GUARDA: chamado pelo instalador, o console existe mas fica oculto. Escrever ou esperar Enter nele some com o motivo da falha e trava a tela.
    $script:ConsoleDisponivel = (-not $PeloPreparo) -and [RadaiConsoleAtualizacao]::Abrir()
    $script:ConsoleExtra = (-not $SoDecidir) -and $script:ConsoleDisponivel -and [RadaiConsoleAtualizacao]::Propria() -and [RadaiConsoleAtualizacao]::Redirecionada()
} catch { }
$script:LogDoAtualizador = ""
$script:LogManual = $script:ConsoleExtra
$script:LogFalhou = $false
function Anote($txt) {
    if (-not $script:LogDoAtualizador) { return }
    try { [IO.File]::AppendAllText($script:LogDoAtualizador, ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + " " + [string]$txt + "`r`n"), [Text.UTF8Encoding]::new($false)) }
    catch { $script:LogFalhou = $true }
}
function Diga($t) {
    # GUARDA: a console propria nunca escreve no stdout herdado do motor.
    if ($script:ConsoleExtra) { [RadaiConsoleAtualizacao]::Escrever(([string]$t + "`r`n")) }
    else { Write-Host $t }
    if ($script:LogManual) { Anote $t }
}
function Etapa($n, $t) {
    Diga ""
    Diga ("  Step " + $n + " of 5. " + $t)
}
function Andamento($feitos, $total, $oque) {
    if ($total -le 0) { return }
    $agora = [Math]::Floor(4 * $feitos / $total)
    if ($agora -gt [Math]::Floor(4 * ($feitos - 1) / $total)) {
        Diga ("    " + (25 * $agora) + "% (" + $feitos + " of " + $total + " files " + $oque + ")")
    }
}
function MotivoLegivel($m) {
    if ([string]$m -match '^PATCH_BYTES=(\d+)$') {
        return ("additional components, " + [Math]::Ceiling([double]$Matches[1] / 1MB) + " MB")
    }
    return [string]$m
}
$script:CodigoEmTroca = $false
$script:CodigoCompleto = $false
$script:JaReabriu = $false
$script:ProcessoNovo = $null
$script:MotivoReabrir = ""
$script:ProcessosConferidos = @{}
$script:FalhaConferirProcessos = $false

function UnidadesLocais {
    # GUARDA: a mesma variavel do UNINSTALL.ps1; a bateria simula outro disco sem tocar nos discos de quem a roda.
    if ($env:RADAI_UNIDADES_LOCAIS) {
        return @($env:RADAI_UNIDADES_LOCAIS -split ";" | Where-Object { $_ })
    }
    $r = @()
    foreach ($d in [System.IO.DriveInfo]::GetDrives()) {
        try {
            if (-not $d.IsReady) { continue }
            if ($d.DriveType -ne [System.IO.DriveType]::Fixed) { continue }
            $r += $d.RootDirectory.FullName
        } catch { }
    }
    return $r
}
function PublicarProntidao($pronto, $erro = "") {
    if (-not $SinalPronto) { return $true }
    try {
        $caminhoPronto = [IO.Path]::GetFullPath($SinalPronto)
        if (-not $caminhoPronto.StartsWith(([IO.Path]::GetFullPath($PACOTE).TrimEnd('\') + '\'), [StringComparison]::OrdinalIgnoreCase)) { return $false }
        $dadoPronto = @{pronto=[bool]$pronto;pid=$PID;chave=$ChavePronto;erro=[string]$erro} | ConvertTo-Json -Compress
        [IO.File]::WriteAllText($caminhoPronto, $dadoPronto, [Text.UTF8Encoding]::new($false))
        return $true
    } catch { return $false }
}
function PareCom($t, $codigo) {
    [void](PublicarProntidao $false $t)
    Diga ""
    Diga "============================================================"
    Diga "  THE UPDATE DID NOT HAPPEN"
    Diga ""
    foreach ($l in ($t -split "`n")) { Diga ("  " + $l) }
    Diga "============================================================"
    Diga ""
    Sair $codigo
}
function Pare($t) { PareCom $t 1 }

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

$script:PastaAlvo = $Destino
$script:JaReabriu = $false
function ReabrirOApp([switch]$Avulso) {
    if (-not $Reabrir -or ($script:JaReabriu -and -not $Avulso)) { return $false }
    $pasta = $script:PastaAlvo
    if (-not $pasta) { return $false }
    $pyA = $Python
    if (-not $pyA) { $pyA = Join-Path $pasta "python\python.exe" }
    $lanc = Join-Path $pasta "radai_lancador.py"
    if (-not (Test-Path -LiteralPath $pyA) -or -not (Test-Path -LiteralPath $lanc)) {
        $script:MotivoReabrir = "the Python or the launcher of this installation was not found."
        return $false
    }
    $pR = PortaDaInstalacao $pasta
    $lista = @(('"' + $lanc + '"'), "--url", ("http://127.0.0.1:" + $pR + "/"),
               "--log", ('"' + (Join-Path $pasta "radai_lancador.log") + '"'))
    if (-not $Avulso -and $EsperarPid -gt 0) { $lista += @("--sucessor", [string]$EsperarPid, "--abrir-janela") }
    try {
        $script:ProcessoNovo = Start-Process -FilePath $pyA -ArgumentList $lista -WorkingDirectory $pasta -WindowStyle Hidden -PassThru
        $script:JaReabriu = $true
        Diga "  Opening the app in its own window"
        return $true
    } catch {
        $script:MotivoReabrir = $_.Exception.Message
        return $false
    }
}
function PainelNovo($porta, $versao, $antigo) {
    $req = [System.Net.WebRequest]::Create("http://127.0.0.1:" + $porta + "/api/atualizar")
    $req.Proxy = $null
    $req.Timeout = 2000
    $req.Method = "POST"
    $req.ContentType = "application/json"
    $req.Headers.Add("Origin", ("http://127.0.0.1:" + $porta))
    $corpo = [Text.Encoding]::UTF8.GetBytes('{"acao":"estado"}')
    $req.ContentLength = $corpo.Length
    $envio = $req.GetRequestStream()
    try { $envio.Write($corpo, 0, $corpo.Length) } finally { $envio.Dispose() }
    $resp = $req.GetResponse()
    try {
        $leitor = New-Object IO.StreamReader($resp.GetResponseStream())
        try { $d = $leitor.ReadToEnd() | ConvertFrom-Json } finally { $leitor.Dispose() }
    } finally { $resp.Dispose() }
    if ($d.radai -ne $true -or [int]$d.pid -le 0 -or ([int]$antigo -gt 0 -and [int]$d.pid -eq [int]$antigo)) { return $false }
    if (([string]$d.aqui).TrimStart('v') -ne ([string]$versao).TrimStart('v')) {
        $script:MotivoReabrir = "the app answered with another version: " + [string]$d.aqui
        return $false
    }
    return ($d.janela_pronta -eq $true)
}
function AguardarPainelNovo($porta, $versao) {
    $inicio = Get-Date
    $fim = $inicio.AddSeconds([Math]::Max(1, $TetoReabrirS))
    $proximaMensagem = $inicio
    while ((Get-Date) -lt $fim) {
        try { if (PainelNovo $porta $versao $EsperarPid) { return $true } } catch { }
        if ($script:MotivoReabrir) { return $false }
        if ($script:ProcessoNovo) {
            try {
                if ($script:ProcessoNovo.HasExited -and $script:ProcessoNovo.ExitCode -ne 0) {
                    $script:MotivoReabrir = "the launcher ended with code " + $script:ProcessoNovo.ExitCode
                    return $false
                }
            } catch { }
        }
        if ((Get-Date) -ge $proximaMensagem) {
            Diga ("    Waiting for v" + $versao + " to open... " + [int]((Get-Date)-$inicio).TotalSeconds + " s")
            $proximaMensagem = (Get-Date).AddSeconds(5)
        }
        Start-Sleep -Milliseconds 500
    }
    $script:MotivoReabrir = "no answer in " + $TetoReabrirS + " s."
    return $false
}
function Sair($codigo) {
    if ($Reabrir) {
        if ($codigo -eq 0) {
            Diga "  This window closes by itself in 5 s"
            Start-Sleep -Seconds 5
        } else {
            if ($script:CodigoEmTroca -and -not $script:CodigoCompleto) {
                Diga "  The copy did not finish. Do not open a partially updated installation."
                Diga "  Fix the reason shown above and run this installer again."
            } else {
                Diga "  You can open the app again from the desktop shortcut."
            }
            if ($script:LogFalhou -or -not $script:LogDoAtualizador) { Diga "  Could not write the log file; copy the message from this window." }
            else { Diga "  Details were saved to radai_atualizar.log in the program folder." }
            $naoInterativo = [Environment]::GetCommandLineArgs() -contains '-NonInteractive'
            if ($script:ConsoleDisponivel -and -not $naoInterativo) {
                if (-not $script:CodigoEmTroca -or $script:CodigoCompleto) {
                    Diga "  R + Enter: open the app again. Enter: close this window."
                    $resposta = [RadaiConsoleAtualizacao]::Ler()
                    if ($resposta -match '^[Rr]$') { [void](ReabrirOApp -Avulso) }
                } else {
                    Diga "  Press Enter to close this window."
                    [void][RadaiConsoleAtualizacao]::Ler()
                }
            }
        }
    }
    exit $codigo
}

trap {
    [void](PublicarProntidao $false $_.Exception.Message)
    Diga ""
    Diga ("  ERROR: " + $_.Exception.Message)
    Sair 1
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

function QuemAtende($p) {
    try {
        $c = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction Stop | Select-Object -First 1
        $w = Get-CimInstance Win32_Process -Filter ("ProcessId=" + [int]$c.OwningProcess) -ErrorAction Stop
        $linha = [string]$w.CommandLine
        if (-not $linha) { $linha = [string]$w.Name }
        return ([char]10 + [char]10 + "Program using the port (PID " + [int]$c.OwningProcess + "):" + [char]10 + "  " + $linha)
    } catch { return "" }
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

function PythonDaPasta($p, $pasta) {
    if (-not $p) { return $false }
    $nome = ([string]$p.Name).ToLower()
    if ($nome -ne "python.exe" -and $nome -ne "pythonw.exe") { return $false }
    $exe = [string]$p.ExecutablePath
    return ($exe -and $exe.StartsWith((_Prefixo $pasta), [StringComparison]::OrdinalIgnoreCase))
}
function SeloDoProcesso($p) {
    if (-not $p -or -not $p.CreationDate) { return "" }
    try { return ([datetime]$p.CreationDate).ToUniversalTime().Ticks.ToString() } catch { return "" }
}
function EntradaDoApp($p, $pasta) {
    if (-not (PythonDaPasta $p $pasta)) { return $false }
    try { $argumentos = [RadaiConsoleAtualizacao]::Argumentos([string]$p.CommandLine) } catch { return $false }
    for ($i = 1; $i -lt $argumentos.Length; $i++) {
        $a = [string]$argumentos[$i]
        if ($a -eq '-c' -or $a -eq '-m' -or $a -eq '-') { return $false }
        if ($a -eq '-X' -or $a -eq '-W' -or $a -eq '--check-hash-based-pycs') { $i++; continue }
        if ($a.StartsWith('-')) { continue }
        if (-not [IO.Path]::IsPathRooted($a)) { return $false }
        try { $entrada = [IO.Path]::GetFullPath($a) } catch { return $false }
        foreach ($nome in @('radai_watcher.py', 'radai_lancador.py')) {
            if ($entrada.Equals([IO.Path]::GetFullPath((Join-Path $pasta $nome)), [StringComparison]::OrdinalIgnoreCase)) { return $true }
        }
        return $false
    }
    return $false
}
function ProcessoDaPasta($id, $pasta) {
    # GUARDA: runtime compartilhado nao prova propriedade. Exige entrada
    # absoluta do app ou descendencia conferida, com PID e criacao iguais.
    try { $p = Get-CimInstance Win32_Process -Filter ("ProcessId=" + [int]$id) -ErrorAction Stop } catch { return $false }
    if (-not (PythonDaPasta $p $pasta)) { return $false }
    $selo = SeloDoProcesso $p
    if (-not $selo) { return $false }
    if (EntradaDoApp $p $pasta) { return $true }
    $d = $script:ProcessosConferidos[[int]$id]
    return ($d -and $d.selo -eq $selo -and $d.pasta -eq (_Prefixo $pasta))
}

function EstadoDoMotor($porta) {
    if (-not $env:LOCALAPPDATA) { return "" }
    return (Join-Path (Join-Path $env:LOCALAPPDATA "RADIOTERAPIA_AI") ("motor_" + $porta + ".json"))
}

function ProcessosDoApp($pasta, $porta) {
    $script:FalhaConferirProcessos = $false
    try { $todos = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" -ErrorAction Stop) }
    catch { $script:FalhaConferirProcessos = $true; return @() }
    $nossos = @{}
    foreach ($p in $todos) {
        if (-not (PythonDaPasta $p $pasta)) { continue }
        $idp = [int]$p.ProcessId
        $selo = SeloDoProcesso $p
        if (-not $selo) { continue }
        $d = $script:ProcessosConferidos[$idp]
        if (EntradaDoApp $p $pasta) { $nossos[$idp] = $p }
        elseif ($d -and $d.selo -eq $selo -and $d.pasta -eq (_Prefixo $pasta)) { $nossos[$idp] = $p }
        elseif ($d) { $script:ProcessosConferidos.Remove($idp) }
    }
    do {
        $mudou = $false
        foreach ($p in $todos) {
            $idp = [int]$p.ProcessId
            if ($nossos.ContainsKey($idp) -or -not (PythonDaPasta $p $pasta)) { continue }
            if ($nossos.ContainsKey([int]$p.ParentProcessId) -and (SeloDoProcesso $p)) {
                $pai = $nossos[[int]$p.ParentProcessId]
                if ([datetime]$p.CreationDate -ge [datetime]$pai.CreationDate) { $nossos[$idp] = $p; $mudou = $true }
            }
        }
    } while ($mudou)
    foreach ($idp in $nossos.Keys) {
        $script:ProcessosConferidos[$idp] = @{selo=(SeloDoProcesso $nossos[$idp]);pasta=(_Prefixo $pasta)}
    }
    return @($nossos.Keys | Sort-Object)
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
    if ($script:FalhaConferirProcessos) { $script:PidsQueFicaram = @("not verified"); return "resistiu" }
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
        if ($script:FalhaConferirProcessos) { $script:PidsQueFicaram = @("not verified"); return "resistiu" }
        if ($agora.Count -eq 0) { break }
        foreach ($i in $agora) {
            if (-not (ProcessoDaPasta $i $pasta)) { continue }
            try {
                $processoAlvo = Get-Process -Id $i -ErrorAction Stop
                $null = $processoAlvo.Handle
                if (-not (ProcessoDaPasta $i $pasta)) { continue }
                $conferido = $script:ProcessosConferidos[[int]$i]
                if (-not $conferido -or [Math]::Abs($processoAlvo.StartTime.ToUniversalTime().Ticks - [long]$conferido.selo) -ge 10000) { continue }
                Stop-Process -InputObject $processoAlvo -Force -ErrorAction Stop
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
    if ($script:FalhaConferirProcessos) { $script:PidsQueFicaram = @("not verified"); return "resistiu" }
    if ($resto.Count -gt 0) {
        $script:PidsQueFicaram = $resto
        Diga ("  Still open: PID " + ($resto -join ", "))
        return "resistiu"
    }
    Diga ("  The app is closed (PID " + ($ids -join ", ") + ").")
    return "encerrado"
}

if ($SoEncerrar) {
    if (-not $Destino -or -not (Test-Path -LiteralPath (Join-Path $Destino "radai_watcher.py"))) {
        Diga "  There is no installation in this folder, so there is nothing to close."
        exit 0
    }
    $r = EncerrarOApp $Destino
    if ($r -eq "resistiu") { exit 4 }
    $pE = PortaDaInstalacao $Destino
    if (PortaViva $pE) {
        if (EONossoPainel $pE) {
            Diga ("  Port " + $pE + " is still answered by Local Suite, from a")
            Diga "  process that is not from this folder or could not be verified."
            exit 4
        }
        Diga ("  Port " + $pE + " is used by another program, which was left alone.")
    }
    if ($r -eq "nada") { Diga "  The app is not open from this folder." }
    exit 0
}

if ($Reabrir) {
    try { $Host.UI.RawUI.WindowTitle = "Local Suite - updating" } catch { }
    if ($Destino -and (Test-Path -LiteralPath $Destino -PathType Container)) {
        $logA = Join-Path $Destino "radai_atualizar.log"
        $script:LogDoAtualizador = $logA
        try {
            if ((Test-Path -LiteralPath $logA) -and ((Get-Item -LiteralPath $logA).Length -gt 1MB)) {
                Remove-Item -LiteralPath $logA -Force
            }
            if (-not $script:ConsoleExtra) { Start-Transcript -Path $logA -Append | Out-Null }
        } catch { $script:LogManual = $true }
    }
}

if (-not $PeloPreparo) {
    Diga "============================================================"
    Diga "  Local Suite - update"
    Diga "============================================================"
}

foreach ($p in @("app", "tools", "entrega.txt")) {
    if (-not (Test-Path -LiteralPath (Join-Path $PACOTE $p))) {
        Pare ("This package is incomplete. Missing: " + $p + [char]10 +
              "Extract the whole .zip and run START_HERE.cmd from there," + [char]10 +
              "then click Install / Update app on this computer.")
    }
}
$VERSAO_NOVA = ""
$PROJETO_NOVO = ""
foreach ($l in (Get-Content -LiteralPath (Join-Path $PACOTE "entrega.txt") -Encoding UTF8)) {
    if ($l -match "^\s*VERSAO\s*=\s*(.+?)\s*$") { $VERSAO_NOVA = $Matches[1] }
    if ($l -match "^\s*PROJETO\s*=\s*(.+?)\s*$") { $PROJETO_NOVO = $Matches[1] }
}
# GUARDA: o preparador chama uma vez para decidir e outra para copiar; as etapas so aparecem na segunda.
$SoResposta = $PeloPreparo -and $SoDecidir
if (-not $SoResposta) {
    Etapa 1 "Checking the package and the installation"
    Diga ("  Package:   version " + $VERSAO_NOVA)
}

$achados = @()
if ($Destino) {
    if (Test-Path -LiteralPath (Join-Path $Destino "radai_watcher.py")) {
        $achados += $Destino
    }
} else {
    foreach ($u in @(UnidadesLocais)) {
        try {
            $raiz = Join-Path $u "RADIOTERAPIA_AI"
            $reg = Join-Path $raiz "_instalados.json"
            if (Test-Path -LiteralPath $reg) {
                $j = [System.IO.File]::ReadAllText($reg, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
                foreach ($p in $j.PSObject.Properties) {
                    $cands = @()
                    try { if ($p.Value.caminho) { $cands += [string]$p.Value.caminho } } catch { }
                    $cands += (Join-Path $raiz $p.Name)
                    foreach ($c in $cands) {
                        if (Test-Path -LiteralPath (Join-Path $c "radai_watcher.py")) {
                            $achados += $c; break
                        }
                    }
                }
            }
            if (Test-Path -LiteralPath $raiz -PathType Container) {
                foreach ($sub in (Get-ChildItem -LiteralPath $raiz -Directory -ErrorAction SilentlyContinue)) {
                    if ((Test-Path -LiteralPath (Join-Path $sub.FullName "radai_watcher.py")) -and
                        (Test-Path -LiteralPath (Join-Path $sub.FullName "entrega.txt"))) {
                        $achados += $sub.FullName
                    }
                }
            }
        } catch { }
    }
}
$achados = @($achados | Select-Object -Unique)
if ($achados.Count -eq 0) {
    Pare ("No installation was found on this computer." + [char]10 + [char]10 +
          "If the program is in another folder, pass its path:" + [char]10 +
          "  UPDATE.ps1 -Destino D:\Radioterapia_AI\LOCAL_SUITE" + [char]10 + [char]10 +
          "Or open START_HERE.cmd and click Install / Update app on this" + [char]10 +
          "computer: it asks for the folder when it cannot find it." + [char]10 + [char]10 +
          "For a new installation, use START_HERE.cmd from this package." + [char]10 +
          "An update only copies program files; it cannot create the" + [char]10 +
          "Python environment and the models that a new computer needs.")
}
$INST = $achados[0]
$script:PastaAlvo = $INST

if ($achados.Count -gt 1) {
    Diga "  More than one installation was found:"
    foreach ($a in $achados) { Diga ("    " + $a) }
    Diga ("  Using the first one: " + $INST)
}
$VERSAO_VELHA = "(desconhecida)"
$ent = Join-Path $INST "entrega.txt"
if (Test-Path -LiteralPath $ent) {
    foreach ($l in (Get-Content -LiteralPath $ent -Encoding UTF8)) {
        if ($l -match "^\s*VERSAO\s*=\s*(.+?)\s*$") { $VERSAO_VELHA = $Matches[1] }
    }
}
if (-not $SoResposta) { Diga ("  Installed: version " + $VERSAO_VELHA + "  in  " + $INST) }

$py = $Python
if (-not $py) { $py = Join-Path $INST "python\python.exe" }
if (-not (Test-Path -LiteralPath $py)) { $py = "" }
$decisor = Join-Path $PACOTE "build\requisitos.py"
if (-not (Test-Path -LiteralPath $decisor)) {
    Pare ("This package is incomplete: build\requisitos.py is missing. That" + [char]10 +
          "file decides whether the update can run without a download.")
}
if (-not $py) {
    Pare ("The Python of this installation was not found (" + $INST + "\python\python.exe)." + [char]10 +
          "Without it the installer cannot compare the components and" + [char]10 +
          "cannot tell a simple file copy from an update that needs a download.")
}

$script = @'
import json, os, sys
sys.path.insert(0, sys.argv[1])
import requisitos as R
pode, motivos = R.comparar_estacao(sys.argv[2], sys.argv[3])
forge = None
pasta = os.path.join(sys.argv[2], "app", "forge")
if os.path.isdir(pasta) or os.path.isfile(os.path.join(sys.argv[1], "forge_fonte.py")):
    from forge_fonte import carimbo
    os.environ["RADAI_FORGE_FONTE"] = pasta
    if not os.path.isfile(os.path.join(pasta, "web", "index.html")):
        raise RuntimeError("THE FORGE incompleta: falta web/index.html")
    forge = carimbo(sys.argv[2])
print(json.dumps({"pode": pode, "motivos": motivos, "forge": forge}, ensure_ascii=False))
'@
$tmp = Join-Path $env:TEMP ("radai_decidir_" + (Get-Random) + ".py")
[System.IO.File]::WriteAllText($tmp, $script, (New-Object System.Text.UTF8Encoding($false)))
$saida = ""
try {
    $saida = & $py $tmp (Join-Path $PACOTE "build") $PACOTE $INST 2>&1 | Out-String
} catch {
    $saida = ""
} finally {
    Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
}
$pode = $false
$motivos = @()
$linha = ($saida -split "`n" | Where-Object { $_.Trim().StartsWith("{") } |
          Select-Object -Last 1)
if (-not $linha) {
    Pare ("Could not decide whether the update can run without a download." + [char]10 +
          "The check runs with the Python of this installation:" + [char]10 +
          "  " + $py + [char]10 + [char]10 +
          "Its output:" + [char]10 + $saida.Trim())
}
try {
    $j = $linha | ConvertFrom-Json
    $pode = [bool]$j.pode
    $motivos = @($j.motivos)
} catch {
    Pare ("The component check returned an unreadable answer:" + [char]10 + $linha)
}

# GUARDA: PATCH_BYTES so sai quando o resto da estacao ja foi validado. Qualquer outro motivo continua pedindo o pacote.
$adiados = @()
if ($SemAdicionais -and -not $pode -and $motivos.Count -gt 0 -and [string]$motivos[0] -cmatch '^PATCH_BYTES=\d+$') {
    $pode = $true
    $adiados = @(MotivoLegivel $motivos[0])
}

# GUARDA: o mesmo manifesto da instalação completa seleciona a interface inteira, inclusive o HTML que carrega os estilos e scripts.
$arquivosForge = @{}
$manifestoForge = $j.forge
if ($manifestoForge) {
    foreach ($entrada in $manifestoForge.arquivos.PSObject.Properties) {
        $arquivosForge['forge\' + $entrada.Name.Replace('/', '\')] = $entrada.Value
    }
    if (-not $arquivosForge.ContainsKey('forge\web\index.html')) { Pare "The FORGE file list in this package is incomplete." }
}

if ($SoDecidir) {
    # GUARDA: contrato com o botao Atualizar agora do app: 0 so o codigo,
    # 3 precisa de pacote novo; nada e encerrado nem copiado neste modo.
    if ($PeloPreparo) {
        if ($adiados.Count) { Diga ("  Result: the program files can be updated now. Left for later: " + $adiados[0] + ".") }
        elseif ($pode) { Diga "  Result: only the program files changed. Nothing to download." }
        else {
            Diga "  Result: this version needs components that are not on this computer:"
            foreach ($m in $motivos) { Diga ("    - " + (MotivoLegivel $m)) }
        }
    } else {
        if ($pode) { Diga "DECISAO=codigo" } else { Diga "DECISAO=pacote" }
        foreach ($m in $motivos) { Diga ("MOTIVO=" + $m) }
    }
    if ($pode) { exit 0 }
    exit 3
}

if (-not $pode) {
    Diga "  THIS UPDATE NEEDS A DOWNLOAD"
    Diga ""
    Diga "  These components changed and are not on this computer:"
    foreach ($m in $motivos) { Diga ("    - " + (MotivoLegivel $m)) }
    Diga ""
    Diga "  WHAT TO DO: in START_HERE.cmd, click Install / Update app on"
    Diga "    this computer. It continues by itself."
    Diga "    With internet, it updates everything in the installed folder."
    Diga "    Without internet, it asks for the .zip of a complete package:"
    Diga "    1. Take this installer to a computer WITH internet"
    Diga "    2. Run START_HERE.cmd and choose"
    Diga "         Computer with internet: build a package to take to the offline computer"
    Diga "    3. Bring the resulting .zip, run START_HERE.cmd here and click"
    Diga "         Install / Update app on this computer"
    Diga ""
    Diga "  The current installation still works. Nothing was changed."
    Diga ""
    Sair 3
}

. (Join-Path $AQUI 'TERMOS_SUITE.ps1')
$perfilAtual = 'full'
$carimboPerfil = Join-Path $INST 'suite-profile.json'
if (Test-Path -LiteralPath $carimboPerfil) { $perfilAtual = (Get-Content -LiteralPath $carimboPerfil -Raw -Encoding UTF8 | ConvertFrom-Json).profile }
$catalogoTermos = Join-Path $PACOTE 'app/data/licencas_suite.json'
if ($ReciboDoPreparo) {
    $catalogo = Ler-CatalogoSuite $catalogoTermos $perfilAtual
    if (-not (Testar-ReciboInstalador $ReciboDoPreparo $catalogo)) {
        Diga 'The acceptance on file does not match the current terms of this installation.'
        exit 2
    }
} elseif (-not (Solicitar-TermosSuite $catalogoTermos $perfilAtual)) { exit 2 }

if ($adiados.Count) { Diga ("  Only the program files are updated now. Left for later: " + $adiados[0] + ".") }
else { Diga "  Only the program files changed. The update runs with what is already here." }
Diga "  The demo gallery already on this computer is kept when it is up to date."

$novos = 0
$trocados = 0
function _Relativos($de, $so) {
    $fora = @()
    if (-not (Test-Path -LiteralPath $de)) { return $fora }
    $raiz = (Resolve-Path -LiteralPath $de).Path.TrimEnd('\')
    foreach ($f in (Get-ChildItem -LiteralPath $de -File -Recurse -ErrorAction SilentlyContinue)) {
        if ($f.FullName -like '*\__pycache__\*') { continue }
        $rel = $f.FullName.Substring($raiz.Length).TrimStart('\')
        if ($rel.StartsWith('data\fast_previews\', [StringComparison]::OrdinalIgnoreCase)) { continue }
        if ($rel -in @("bundle-origem.json", "pacote.json", "LICENCAS_COMPONENTES.json", "radai_watcher.config", "nomes_proprios.json", "protocolos_proprios.json", "protocolos_neuro.json",
                    ".personalizacoes-pendentes.json", ".suite-config-pendente.json",
                    ".suite-config-anterior.json", "local-suite-dicas-vistas.json", "local-suite-novidades-vista.json")) { continue }
        if ($so -contains '.py' -and $rel.StartsWith('forge\', [StringComparison]::OrdinalIgnoreCase) -and (Split-Path -Leaf $de) -ieq 'app') {
            if ($arquivosForge.ContainsKey($rel)) { $fora += @{ f = $f; rel = $rel } }
            continue
        }
        $iniciadorPlugin = ($rel -in @('maintenance\PLUGIN_INSTALL.ps1','maintenance\TERMOS_SUITE.ps1') -and $so -contains '.cmd')
        $coletor = ($rel -ieq 'Diagnostico-Local-Suite.ps1' -and (Split-Path -Leaf $de) -ieq 'tools')
        $documentoDoApp = ($rel -in @('porta\henrique-braga.jpg','data\LICENCA-JHU-MICA.txt','data\LICENCA-MUSCLEMAP.txt') -and $so -contains '.py')
        $recursoDeAjuda = ($rel.StartsWith('data\ajuda-tasks\', [StringComparison]::OrdinalIgnoreCase) -and $so -contains '.py')
        if ($so -and ($f.Extension -notin $so) -and -not $iniciadorPlugin -and -not $coletor -and -not $documentoDoApp -and -not $recursoDeAjuda) { continue }
        $fora += @{ f = $f; rel = $rel }
    }
    if ((Split-Path -Leaf $de) -ieq 'app' -and $so -contains '.cmd') {
        $legado = Test-Path -LiteralPath (Join-Path $INST 'UNINSTALL.cmd') -PathType Leaf
        foreach ($nome in @('UNINSTALL.cmd', 'UNINSTALL.ps1')) {
            $fonte = Join-Path (Split-Path -Parent $de) ('installer\' + $nome)
            if (-not (Test-Path -LiteralPath $fonte -PathType Leaf)) { continue }
            $arquivo = Get-Item -LiteralPath $fonte
            $fora += @{ f = $arquivo; rel = ('maintenance\' + $nome); desinstalador = $true }
            if ($legado) { $fora += @{ f = $arquivo; rel = $nome; desinstalador = $true } }
        }
    }
    return $fora
}

function Copiar($de, $para, $so) {
    $n = 0; $t = 0
    foreach ($it in (_Relativos $de $so)) {
        if (($it.rel -split "[\\/]")[0] -ieq "Plugins") { throw "The base update cannot change the Plugins folder." }
        $alvo = Join-Path $para $it.rel
        if (-not (Test-Path -LiteralPath $alvo)) { $n++ }
        elseif ((Get-Item -LiteralPath $alvo).Length -ne $it.f.Length -or
                (Get-Item -LiteralPath $alvo).LastWriteTimeUtc -ne $it.f.LastWriteTimeUtc) { $t++ }
    }
    return @($n, $t)
}
$EXT_APP   = @(".py", ".cmd", ".ico", ".png", ".webp", ".svg", ".json", ".js", ".css", ".ttf")
$EXT_TOOLS = @(".py")

$DOCUMENTOS = @("NOTICE", "LICENSE", "VERSION.txt")
function ContarAvulsos($de, $para, $nomes) {
    $n = 0; $t = 0
    foreach ($nm in $nomes) {
        $o = Join-Path $de $nm
        if (-not (Test-Path -LiteralPath $o -PathType Leaf)) { continue }
        $a = Join-Path $para $nm
        if (-not (Test-Path -LiteralPath $a)) { $n++ }
        elseif ((Get-Item -LiteralPath $a).Length -ne (Get-Item -LiteralPath $o).Length -or
                (Get-Item -LiteralPath $a).LastWriteTimeUtc -ne (Get-Item -LiteralPath $o).LastWriteTimeUtc) { $t++ }
    }
    return @($n, $t)
}

function HashArquivoAtualizacao([string]$arquivo) {
    $algoritmo = [Security.Cryptography.SHA256]::Create()
    $leitor = [IO.File]::OpenRead($arquivo)
    try { return ([BitConverter]::ToString($algoritmo.ComputeHash($leitor))).Replace('-', '').ToLowerInvariant() }
    finally { $leitor.Dispose(); $algoritmo.Dispose() }
}
if ($arquivosForge.Count) {
    foreach ($rel in @($arquivosForge.Keys) + @('forge\VERSAO.json')) {
        $p = $INST
        foreach ($parte in $rel.Split('\')) {
            $p = Join-Path $p $parte
            $entrada = Get-Item -LiteralPath $p -Force -ErrorAction SilentlyContinue
            if ($entrada -and ($entrada.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                Pare "The FORGE folder points to a link. No file was replaced."
            }
        }
    }
}
$r1 = Copiar (Join-Path $PACOTE "app") $INST $EXT_APP
$r2 = Copiar (Join-Path $PACOTE "tools") (Join-Path $INST "tools") $EXT_TOOLS
$r3 = ContarAvulsos $PACOTE $INST $DOCUMENTOS
$novos = $r1[0] + $r2[0] + $r3[0]
$trocados = $r1[1] + $r2[1] + $r3[1]
Diga ("  " + $novos + " new files and " + $trocados + " changed files to copy.")
Diga ("  Also copied: entrega.txt, _requisitos.json, " + ($DOCUMENTOS -join ", "))
Diga "  Not touched: radai_watcher.config, _dados.txt, calibracao\, *.log"

if (-not $SemPerguntar) {
    $c = ""
    try { $c = Read-Host "  Update now? (Y/N)" } catch { $c = "" }
    if ($c.Trim().ToUpper() -notin @("Y", "S")) {
        Diga ""
        Diga "  Cancelled. Nothing was changed."
        exit 2
    }
}

$galeria = Join-Path $PACOTE "build\galeria_publica.py"
$opcoesGaleria = @()
if ($SomenteLocal) { $opcoesGaleria += '--somente-local' }
& $py -B $galeria conferir $INST @opcoesGaleria
$conferidaGaleria = $LASTEXITCODE
$adiarGaleria = $SomenteLocal -and $conferidaGaleria -eq 3
if ($adiarGaleria) { Diga "  The demo gallery is not available offline. The update continues without it." }
if ($conferidaGaleria -ne 0 -and -not $adiarGaleria) { Pare "Could not get or verify the public demo gallery. The app was not changed." }

$porta = PortaDaInstalacao $INST
Etapa 2 "Checking that every file can be replaced, then closing the app (about 15 seconds)"
Diga "  Nothing is changed during this check. The app is closed only after it passes."
$conferidos = 0
$fontesDaCopia = @(_Relativos (Join-Path $PACOTE "app") $EXT_APP) + @(_Relativos (Join-Path $PACOTE "tools") $EXT_TOOLS)
foreach ($grupo in @(@((Join-Path $PACOTE "app"), $INST, $EXT_APP), @((Join-Path $PACOTE "tools"), (Join-Path $INST "tools"), $EXT_TOOLS))) {
    foreach ($item in (_Relativos $grupo[0] $grupo[2])) {
        $alvoTeste = Join-Path $grupo[1] $item.rel
        if ($item.desinstalador) {
            foreach ($p in @((Split-Path -Parent $alvoTeste), $alvoTeste)) {
                $entrada = Get-Item -LiteralPath $p -Force -ErrorAction SilentlyContinue
                if ($entrada -and ($entrada.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                    Pare "The uninstaller folder is a link. No file was replaced."
                }
            }
        }
        if (Test-Path -LiteralPath $alvoTeste -PathType Leaf) {
            $testeAcesso = [IO.File]::Open($alvoTeste, [IO.FileMode]::Open, [IO.FileAccess]::ReadWrite, [IO.FileShare]::ReadWrite)
            $testeAcesso.Dispose()
        }
        $conferidos++
        Andamento $conferidos $fontesDaCopia.Count "checked"
    }
}
$provaEscrita = Join-Path $INST ("._radai_atualizar_" + [Guid]::NewGuid().ToString('N') + ".tmp")
try { $testeAcesso = [IO.File]::Open($provaEscrita, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write); $testeAcesso.Dispose() }
finally { if (Test-Path -LiteralPath $provaEscrita) { Remove-Item -LiteralPath $provaEscrita -Force } }
foreach ($nomeAvulso in (@('entrega.txt', '_requisitos.json') + $DOCUMENTOS)) {
    $alvoAvulso = Join-Path $INST $nomeAvulso
    if (Test-Path -LiteralPath $alvoAvulso -PathType Leaf) {
        $testeAcesso = [IO.File]::Open($alvoAvulso, [IO.FileMode]::Open, [IO.FileAccess]::ReadWrite, [IO.FileShare]::ReadWrite)
        $testeAcesso.Dispose()
    }
}
[void](ProcessosDoApp $INST (PortaDaInstalacao $INST))
if ($script:FalhaConferirProcessos) { Pare "Could not check which app processes are running. Nothing was closed and no file was replaced." }
if ($SinalPronto -and -not (PublicarProntidao $false)) { Pare "Could not write the updater status file. The app was not closed and no file was replaced." }
if ($Reabrir) {
    $janelaNova = Join-Path $PACOTE "app\radai_janela.py"
    if (Test-Path -LiteralPath $janelaNova -PathType Leaf) {
        try {
            Diga "  Closing the Local Suite window..."
            $resultadoJanela = & $py $janelaNova --fechar-para-atualizar 2>&1 | Out-String
            Diga ("  " + $resultadoJanela.Trim())
            $fechamentoJanela = $resultadoJanela.Trim() | ConvertFrom-Json
            if ($fechamentoJanela.ok -ne $true) { Pare "The app window did not close. Answer the message it is showing and try again. No file was replaced." }
        } catch { Pare "Could not confirm that the app window closed. No file was replaced." }
    }
}
if ($SinalPronto) {
    $prontoNormal = [IO.Path]::GetFullPath($SinalPronto)
    if (-not $prontoNormal.StartsWith(([IO.Path]::GetFullPath($PACOTE).TrimEnd('\') + '\'), [StringComparison]::OrdinalIgnoreCase)) { Pare "The updater status file is outside the package." }
    if (-not (PublicarProntidao $true)) { Pare "Could not confirm that the updater is ready. No file was replaced." }
}
Diga "  Check passed. Closing the app, if it is open..."
if ($EsperarPid -gt 0) {
    # GUARDA: o app que pediu a atualizacao fecha sozinho, sem o Fechar tudo;
    # so se ele nao fechar em 2 min o encerramento abaixo entra.
    Diga ("  Waiting for the app to close (PID " + $EsperarPid + ")...")
    $inicioEspera = Get-Date
    $proximoAviso = $inicioEspera.AddSeconds(5)
    $fimEspera = $inicioEspera.AddSeconds(120)
    while ((Get-Process -Id $EsperarPid -ErrorAction SilentlyContinue) -and ((Get-Date) -lt $fimEspera)) {
        if ((Get-Date) -ge $proximoAviso) {
            Diga ("  Still waiting for the app to close... " + [int]((Get-Date)-$inicioEspera).TotalSeconds + " s")
            $proximoAviso = (Get-Date).AddSeconds(5)
        }
        Start-Sleep -Milliseconds 300
    }
    if (Get-Process -Id $EsperarPid -ErrorAction SilentlyContinue) {
        if ($SinalPronto) { PareCom "The app is still open. No file was replaced. Try again after it closes." 4 }
        Diga "  The app did not close by itself in 2 minutes, so the updater will end it."
    } else {
        Diga "  The app is closed."
    }
}
while ($true) {
    $enc = EncerrarOApp $INST
    if ($enc -eq "nada") { Diga "  The app is not open from this folder." }
    if ($enc -ne "resistiu") { break }
    if ($SemPerguntar) {
        PareCom ("Could not close the app that is open from this folder (PID " +
                 ($script:PidsQueFicaram -join ", ") + ")." + [char]10 +
                 "Close it from its menu (Close, Close everything) or in" + [char]10 +
                 "Task Manager, and run this again." + [char]10 + [char]10 +
                 "No file was replaced: changing the program while it runs" + [char]10 +
                 "would leave it half old and half new until a restart.") 4
    }
    $c = ""
    try { $c = Read-Host "  Could not close the app. Close it and try again? (Y/N)" } catch { $c = "" }
    if ($c.Trim().ToUpper() -notin @("Y", "S")) {
        Diga ""
        Diga "  Cancelled. Nothing was changed."
        exit 4
    }
}
$viva = PortaViva $porta
if ($viva) {
    $quem = QuemAtende $porta
    if (EONossoPainel $porta) {
        Pare ("Local Suite is RUNNING on port " + $porta + "," + [char]10 +
              "and its process is not from this folder, so it was not closed." + [char]10 +
              "It may have no window: open its panel (http://127.0.0.1:" + $porta + "/)," + [char]10 +
              "click CLOSE APP > Close everything, and run this again." + [char]10 + [char]10 +
              "No file was replaced: changing the program while it runs" + [char]10 +
              "would leave it half old and half new until a restart." + $quem)
    }
    Pare ("Another program is using port " + $porta + ", which belongs to" + [char]10 +
          "this app (PORT in radai_watcher.config), and it does not" + [char]10 +
          "answer as Local Suite." + [char]10 + [char]10 +
          "If it is a frozen Local Suite, end its python.exe in Task" + [char]10 +
          "Manager and run this again. If it is another program, close" + [char]10 +
          "it, or change PORT in radai_watcher.config." + [char]10 + [char]10 +
          "No file was replaced: changing the program while it runs" + [char]10 +
          "would leave it half old and half new until a restart." + $quem)
}

Etapa 3 "Copying the new program files (do not turn off the computer)"
$script:ArquivosCopiados = 0
$script:TotalArquivos = $fontesDaCopia.Count
$script:CachesDoCodigo = @{}
$script:CodigoEmTroca = $true
function Aplicar($de, $para, $so) {
    if (-not (Test-Path -LiteralPath $para)) {
        New-Item -ItemType Directory -Path $para -Force | Out-Null
    }
    foreach ($it in (_Relativos $de $so)) {
        if (($it.rel -split "[\\/]")[0] -ieq "Plugins") { throw "The base update cannot change the Plugins folder." }
        $alvo = Join-Path $para $it.rel
        $pasta = Split-Path -Parent $alvo
        if ($pasta -and -not (Test-Path -LiteralPath $pasta)) {
            New-Item -ItemType Directory -Path $pasta -Force | Out-Null
        }
        Copy-Item -LiteralPath $it.f.FullName -Destination $alvo -Force
        $script:ArquivosCopiados++
        Andamento $script:ArquivosCopiados $script:TotalArquivos "copied"
        if ($it.f.Extension -eq '.py') { $script:CachesDoCodigo[(Join-Path (Split-Path -Parent $alvo) '__pycache__')] = $true }
    }
}
if (-not $adiarGaleria) {
    & $py -B $galeria instalar $INST @opcoesGaleria
    if ($LASTEXITCODE -ne 0) { Pare "Could not install the public demo images of the strain viewer." }
}
Aplicar (Join-Path $PACOTE "app") $INST $EXT_APP
Aplicar (Join-Path $PACOTE "tools") (Join-Path $INST "tools") $EXT_TOOLS

if ($arquivosForge.Count) {
    foreach ($rel in $arquivosForge.Keys) {
        $arquivo = Join-Path $INST $rel
        if (-not (Test-Path -LiteralPath $arquivo -PathType Leaf) -or
            (HashArquivoAtualizacao $arquivo) -ne $arquivosForge[$rel]) {
            Pare "A FORGE file is different after the copy: $rel. Run the update again."
        }
    }
    [IO.File]::WriteAllText((Join-Path $INST 'forge\VERSAO.json'), ($manifestoForge | ConvertTo-Json -Depth 4), (New-Object System.Text.UTF8Encoding($false)))
    Diga ("  FORGE: " + $arquivosForge.Count + " files checked with SHA-256.")
}

Diga "  Clearing the old compiled code of the files that changed."
foreach ($cacheCodigo in $script:CachesDoCodigo.Keys) {
    $cacheNormal = [IO.Path]::GetFullPath($cacheCodigo)
    if (-not $cacheNormal.StartsWith(([IO.Path]::GetFullPath($INST).TrimEnd('\') + '\'), [StringComparison]::OrdinalIgnoreCase)) { Pare "Cache folder outside the installation." }
    if (Test-Path -LiteralPath $cacheNormal -PathType Container) { Remove-Item -LiteralPath $cacheNormal -Recurse -Force -ErrorAction SilentlyContinue }
}

foreach ($nomeNeuroLegado in @("radai_nidus.py", "radai_nidus_screen.py")) {
    $fonteNeuroLegado = Join-Path $INST $nomeNeuroLegado
    if (Test-Path -LiteralPath $fonteNeuroLegado -PathType Leaf) {
        $hashNeuroLegado = (HashArquivoAtualizacao $fonteNeuroLegado)
        $pastaNeuroBackup = Join-Path $INST ".migration-backups\neuro-rt-v1"
        New-Item -ItemType Directory -Path $pastaNeuroBackup -Force | Out-Null
        $arquivoNeuroBackup = Join-Path $pastaNeuroBackup ($hashNeuroLegado + "-" + $nomeNeuroLegado)
        if (-not (Test-Path -LiteralPath $arquivoNeuroBackup)) {
            Copy-Item -LiteralPath $fonteNeuroLegado -Destination $arquivoNeuroBackup -ErrorAction Stop
        }
        if ((HashArquivoAtualizacao $arquivoNeuroBackup) -ne $hashNeuroLegado) {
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
    $p = Join-Path $INST $o
    if (Test-Path -LiteralPath $p) {
        Remove-Item -LiteralPath $p -Force -ErrorAction SilentlyContinue
    }
}
$PASTAS_ORFAS = @("demo")
foreach ($o in $PASTAS_ORFAS) {
    $p = Join-Path $INST $o
    if (Test-Path -LiteralPath $p -PathType Container) {
        try {
            Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction Stop
            Diga ("  Removed the folder " + $o + "\, which the program no longer uses.")
        } catch {
            Diga ("  WARNING: could not remove the folder " + $o + "\ (" + $_.Exception.Message + ")")
        }
    }
}

Copy-Item -LiteralPath (Join-Path $PACOTE "entrega.txt") `
          -Destination (Join-Path $INST "entrega.txt") -Force
$reqPac = Join-Path $PACOTE "_requisitos.json"
if (Test-Path -LiteralPath $reqPac) {
    Copy-Item -LiteralPath $reqPac -Destination (Join-Path $INST "_requisitos.json") -Force
}
foreach ($nm in $DOCUMENTOS) {
    $o = Join-Path $PACOTE $nm
    if (Test-Path -LiteralPath $o -PathType Leaf) {
        $a = Join-Path $INST $nm
        $pa = Split-Path -Parent $a
        if ($pa -and -not (Test-Path -LiteralPath $pa)) {
            New-Item -ItemType Directory -Path $pa -Force | Out-Null
        }
        Copy-Item -LiteralPath $o -Destination $a -Force
    }
}

$RAIZ = Split-Path -Parent $INST
$PROJ = $PROJETO_NOVO
if (-not $PROJ) { $PROJ = Split-Path -Leaf $INST }
# GUARDA: regra unica do registro, a mesma do INSTALL.ps1 e do app: no PAI
# da pasta do programa, nunca dentro dela.
$REG = Join-Path $RAIZ "_instalados.json"
try {
    $j = [ordered]@{}
    $velha = $null
    if (Test-Path -LiteralPath $REG) {
        $lido = [System.IO.File]::ReadAllText($REG, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        foreach ($p in $lido.PSObject.Properties) {
            $j[$p.Name] = $p.Value
            if ($p.Name -eq $PROJ) { $velha = $p.Value }
        }
    }
    $nova = [ordered]@{}
    if ($velha) {
        $ondeVelha = ""
        try { if ($velha.caminho) { $ondeVelha = [string]$velha.caminho } } catch { }
        if ($ondeVelha -and ($ondeVelha.TrimEnd('\') -ine $INST.TrimEnd('\'))) {
            Diga ("  The installation list pointed " + $PROJ + " to " + $ondeVelha + "; it now points to this folder.")
        } else {
            foreach ($p in $velha.PSObject.Properties) { $nova[$p.Name] = $p.Value }
        }
    }
    $nova["versao"] = $VERSAO_NOVA
    $nova["caminho"] = $INST
    $nova["pasta"] = $INST
    $nova["data"] = (Get-Date -Format "yyyy-MM-dd HH:mm")
    $nova["como"] = "atualizacao de codigo (offline)"
    $j[$PROJ] = $nova
    [System.IO.File]::WriteAllText($REG, ($j | ConvertTo-Json -Depth 8),
                                   (New-Object System.Text.UTF8Encoding($false)))
    Diga ("  Installation list: " + $PROJ + " -> " + $VERSAO_NOVA + "  (" + $REG + ")")
    $regDentro = Join-Path $INST "_instalados.json"
    if (Test-Path -LiteralPath $regDentro -PathType Leaf) {
        $jd = [System.IO.File]::ReadAllText($regDentro, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        if ($jd.PSObject.Properties.Name -contains $PROJ) {
            $novoNome = $regDentro + ".antigo"
            if (Test-Path -LiteralPath $novoNome) {
                $novoNome = $regDentro + ".antigo_" + (Get-Date -Format "yyyyMMdd-HHmmss")
            }
            Move-Item -LiteralPath $regDentro -Destination $novoNome
            Diga ("  The old list inside the program folder was renamed to " + (Split-Path -Leaf $novoNome))
            Diga ("  (it is no longer read; the one in use is " + $REG + ")")
        }
    }
} catch { Diga ("  WARNING: could not update " + $REG + " (" + $_.Exception.Message + ")") }

Etapa 4 "Updating the desktop and Start menu shortcuts"
[void](CriarAtalhos $INST $RAIZ)
$icoNovo = Join-Path $INST "favicon.ico"
if (Test-Path -LiteralPath $icoNovo) {
    if ($env:RADAI_ATALHOS_NA_RAIZ) {
        $pastasLnk = @((Join-Path $RAIZ "_atalhos_desktop"),
                       (Join-Path $RAIZ "_atalhos_menu"))
    } else {
        $pastasLnk = @([Environment]::GetFolderPath("Desktop"),
                       (Join-Path ([Environment]::GetFolderPath("Programs")) "Local Suite"))
    }
    $refeitos = 0
    try {
        $ws = New-Object -ComObject WScript.Shell
        foreach ($pl in $pastasLnk) {
            if (-not (Test-Path -LiteralPath $pl)) { continue }
            foreach ($f in (Get-ChildItem -LiteralPath $pl -Filter "*.lnk" -File -ErrorAction SilentlyContinue)) {
                try {
                    $s = $ws.CreateShortcut($f.FullName)
                    $t = [string]$s.TargetPath
                    if (-not $t) { continue }
                    if (-not $t.StartsWith($INST.TrimEnd('\') + '\',
                            [System.StringComparison]::OrdinalIgnoreCase)) { continue }
                    $s.IconLocation = ($icoNovo + ',0')
                    $s.Save()
                    $refeitos++
                    Diga ("  Shortcut icon updated: " + $f.FullName)
                } catch {
                    Diga ("  WARNING: could not update the icon of " + $f.Name +
                          " (" + $_.Exception.Message + ")")
                }
            }
        }
    } catch {
        Diga ("  WARNING: could not read the shortcuts (" + $_.Exception.Message + ")")
    }
    if ($refeitos -eq 0) {
        Diga "  (no shortcut of this installation needed a new icon)"
    }
}

$raizPyc = $INST
$pythonPyc = $py
$tempoPyc = [Diagnostics.Stopwatch]::StartNew()
$tituloFinal = "Preparing the first start, so the app opens faster (about 10 seconds)"
if ($Reabrir) { $tituloFinal = "Preparing and opening the new version" }
Etapa 5 $tituloFinal
if ($Reabrir) { Diga "  Preparing the first start, so the app opens faster (about 10 seconds)..." }
try {
    if (-not (Test-Path -LiteralPath $pythonPyc -PathType Leaf)) { throw 'python' }
    & $pythonPyc -I -m compileall -q -r 0 -j 1 $raizPyc
    if ($LASTEXITCODE -ne 0) { throw 'compileall' }
    Diga ("  Ready ({0:F1} s)." -f $tempoPyc.Elapsed.TotalSeconds)
} catch {
    Diga ("  Not completed ({0:F1} s). The first start will do it and may take longer." -f $tempoPyc.Elapsed.TotalSeconds)
}
$script:CodigoCompleto = $true
if ($Reabrir) {
    Diga "  Opening the new version (up to a few minutes on a slow computer)..."
    if (-not (ReabrirOApp)) { Pare ("The files were updated, but the app could not be started: " + $script:MotivoReabrir) }
    if (-not (AguardarPainelNovo (PortaDaInstalacao $INST) $VERSAO_NOVA)) {
        Pare ("The files were updated, but the new app did not answer: " + $script:MotivoReabrir)
    }
    Diga ("  v" + $VERSAO_NOVA + " is open and answering.")
}
Diga ""
Diga "============================================================"
Diga ("  UPDATED. Version " + $VERSAO_VELHA + " -> " + $VERSAO_NOVA)
Diga "============================================================"
if ($Reabrir) {
    Diga ""
    Diga "  The app opens by itself, with your settings."
    Diga ""
} elseif (-not $PeloPreparo) {
    Diga ""
    Diga "  Your settings were kept. Open the app from the desktop shortcut."
    Diga ""
}
Sair 0
