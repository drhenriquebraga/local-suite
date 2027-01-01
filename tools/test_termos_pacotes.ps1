Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$base=Split-Path -Parent $PSScriptRoot
. (Join-Path $base 'packager/TERMOS_SUITE.ps1')
. (Join-Path $base 'packager/PLUGIN_OPTIONS.ps1')
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.IO.Compression.FileSystem
function T([string]$Texto) { return $Texto }
function Verificar([bool]$ok,[string]$mensagem) { if (-not $ok) { throw $mensagem } }
$temp=[IO.Directory]::CreateDirectory((Join-Path ([IO.Path]::GetTempPath()) ('suite-termos-teste-'+[guid]::NewGuid().ToString('N')))).FullName
function Caminho-ReciboInstalador($Catalogo) { return (Join-Path $temp ($Catalogo.perfil+'/vigente/LICENCAS_COMPONENTES.json')) }
function UsuarioDosTermos { return 'TEST-SID' }
function IdiomaDosTermos { return $script:idioma }
function CarregarFuncaoPreparador([string]$Nome) {
    $def=$script:ast.Find({ param($no) $no -is [Management.Automation.Language.FunctionDefinitionAst] -and $no.Name -eq $Nome },$true)
    if (-not $def) { throw "Missing function: $Nome" }
    $fonte=$def.Extent.Text -replace ('^function '+[regex]::Escape($Nome)),('function script:'+$Nome)
    . ([scriptblock]::Create($fonte))
}
$arquivo=Join-Path $base 'app/data/licencas_suite.json'
try {
    $script:idioma='pt-BR'
    $catalogos=@(foreach ($perfil in @('full','plugin-neuro')) { Ler-CatalogoSuite $arquivo $perfil })
    $ctx=@(ContextosDosTermos $catalogos)
    Verificar (-not (RecibosDosContextos $ctx)) 'Aceite concedido antes da confirmação.'
    $p=Novo-PainelTermosSuite $catalogos[0] $ctx
    $f=[Windows.Forms.Form]::new(); $f.Size=[Drawing.Size]::new(900,620); $f.Controls.Add($p)
    try {
        $cb=$p.Tag.caixas
        Verificar ($cb.Count -eq 4 -and $cb.ContainsKey('nv_segment_ct') -and -not $cb.ContainsKey('prv_da')) 'Condições da seleção incompletas.'
        Verificar ($p.Tag.btn.Enabled -and -not @($cb.Values | Where-Object {-not $_.Checked}).Count) 'Termos devem iniciar marcados.'
        Verificar (@(Get-ChildItem -LiteralPath $temp -Force).Count -eq 0) 'O desenho da tela gravou aceite.'
        $cb['nv_segment_ct'].Checked=$false
        Verificar (-not $p.Tag.btn.Enabled) 'Aceite desmarcado mas o botão prossegue.'
        foreach ($loc in $catalogos[0].politica.ui.PSObject.Properties.Name) {
            $script:idioma=$loc; Desenhar-TermosSuite $p
            Verificar (-not $p.Tag.caixas['nv_segment_ct'].Checked) 'A troca de idioma marcou um aceite recusado.'
            Verificar (@($p.Tag.lista.Controls | Where-Object {$_ -is [Windows.Forms.LinkLabel] -and $_.Tag.Scheme -eq 'https'}).Count -eq 4) 'Link ausente.'
            Verificar ($p.Tag.btn.Text -eq $catalogos[0].politica.ui.$loc.aceitar) 'Botão sem tradução.'
        }
        $p.Tag.caixas['nv_segment_ct'].Checked=$true
        $aceite=$p.Tag.btn.GetType().GetMethod('OnClick',[Reflection.BindingFlags]'NonPublic,Instance')
        $aceite.Invoke($p.Tag.btn,@([EventArgs]::Empty))
        Verificar ($p.Tag.concluido -and -not $p.Tag.btn.Enabled) 'Não encerrou após um clique.'
        Verificar (Testar-ReciboInstalador $ctx[0].recibo $catalogos[0]) 'Recibo inválido.'
        Verificar (-not (Test-Path -LiteralPath (Caminho-ReciboInstalador $catalogos[1]))) 'Registrou aceite fictício do NEURO.'
        Verificar (RecibosDosContextos @(ContextosDosTermos $catalogos)) 'Reabriu condições inalteradas.'
        Verificar (RecibosDosContextos @(ContextosDosTermos @($catalogos[1]))) 'NEURO isolado abriu uma janela vazia.'
        $semNv=Ler-CatalogoSuite $arquivo 'full' @('nv_segment_ct')
        $pSemNv=Novo-PainelTermosSuite $semNv
        try { Verificar (-not $pSemNv.Tag.caixas.ContainsKey('nv_segment_ct')) 'Incluiu comparador ausente do ZIP.' }
        finally { $pSemNv.Dispose() }
    } finally { $f.Dispose() }
    function ZiparTeste([string]$Nome,[hashtable]$Membros) {
        $caminho=Join-Path $temp $Nome
        $zip=[IO.Compression.ZipFile]::Open($caminho,'Create')
        try {
            foreach ($membro in $Membros.Keys) {
                $out=[IO.StreamWriter]::new($zip.CreateEntry($membro).Open())
                try { $out.Write($Membros[$membro]) } finally { $out.Dispose() }
            }
        } finally { $zip.Dispose() }
        return $caminho
    }
    $pelve=@{}
    ([IO.File]::ReadAllText((Join-Path $base 'app/data/pelve-fontes.json')) | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $pelve[$_.Name]='x' }
    $casos=[ordered]@{
        'renomeado.zip'=@(@{'release-manifest.json'='{"plugin_id":"lung-rt"}'},'lung-rt')
        'em-pasta.zip'=@(@{'raiz/release-manifest.json'='{"plugin_id":"neuro-rt"}'},'neuro-rt')
        'pelve.zip'=@($pelve,'pelve-c19')
        'adicional.zip'=@(@{'patch-adicional.json'='{"itens":[{"id":"neuro-rt"},{"id":"pelve-c19"}]}'},'neuro-rt+pelve-c19')
    }
    foreach ($nome in $casos.Keys) {
        $lidos=@(Itens-DoPatchTrazido (ZiparTeste $nome $casos[$nome][0])) -join '+'
        Verificar ($lidos -ceq $casos[$nome][1]) ("$nome não foi reconhecido pelo conteúdo: $lidos")
    }
    $n=0
    foreach ($ruim in @(@{'qualquer.txt'='x'},@{'release-manifest.json'='{"plugin_id":"outro"}'},@{'patch-adicional.json'='{"itens":[{"id":"novo-rt"}]}'},
            @{'patch-adicional.json'='{"itens":[{"id":"lung-rt"}]}'})) {
        $n++; $recusou=$false; $caminho=ZiparTeste "ruim$n.zip" $ruim
        try { [void](Itens-DoPatchTrazido $caminho) } catch { $recusou=$_.Exception.Message -match 'patch da Local Suite' }
        Verificar $recusou "Aceitou um ZIP que não é patch (caso $n)."
    }
    $script:ast=[Management.Automation.Language.Parser]::ParseFile((Join-Path $base 'packager/prepare.ps1'),[ref]$null,[ref]$null)
    foreach ($nome in @('ContinuarComTermos','RetomarAcaoDosTermos','AtualizarRotuloDaPasta')) { CarregarFuncaoPreparador $nome }
    & {
        $fonte=$script:ast.Find({ param($no) $no -is [Management.Automation.Language.FunctionDefinitionAst] -and $no.Name -eq 'InstalarDeArquivo' },$true).Extent.Text
        . ([scriptblock]::Create("class CaixaDeTeste { static [Collections.ArrayList]`$Avisos=@(); static [string] Show([string]`$Texto,[string]`$Titulo,[string]`$Botoes,[string]`$Icone) { [void][CaixaDeTeste]::Avisos.Add(`$Texto); return 'OK' } }`n" +
            $fonte.Replace('[System.Windows.Forms.MessageBox]','[CaixaDeTeste]') + "`nfunction Avisos { return @([CaixaDeTeste]::Avisos) }"))
        function Escolher-PacotesTrazidos { if ($script:rodadas.Count) { $vez=$script:rodadas[0]; $script:rodadas=@($script:rodadas | Select-Object -Skip 1); return @{base='';patch=@($vez)} }; return $null }
        function Registrar { param($Texto,$Estilo) }
        function NomeDoArquivo { param($Caminho) return (Split-Path -Leaf $Caminho) }
        function Nome-PatchAdicional { return 'patch' }
        function GarantirInstalacao { return @{pasta=$temp} }
        function ContinuarComTermos { param($Acao,$Dados,[string[]]$Plugins) $script:seguiu=$Acao+':'+($Plugins -join '+') }
        $script:OpcoesPluginsCarregadas=$true; $abas=@{SelectedTab=''}; $aba0='inicio'; $form=$null
        $antigo=Join-Path $temp 'renomeado.zip'; $neuro=Join-Path $temp 'em-pasta.zip'
        $script:rodadas=@(,@($antigo,$neuro)); $script:seguiu=''
        InstalarDeArquivo 'teste'
        Verificar ($script:seguiu -ceq 'soPatch:neuro-rt' -and "$script:PatchAdicional" -ceq $neuro) "O ZIP antigo do pulmão parou a instalação do resto: $script:seguiu"
        Verificar (@(Avisos).Count -eq 1 -and (Avisos) -match 'saiu da Local Suite.*renomeado\.zip') 'O ZIP antigo do pulmão saiu sem aviso.'
        $script:rodadas=@(,@($antigo)); $script:seguiu=''
        InstalarDeArquivo 'teste'
        Verificar (-not $script:seguiu -and @(Avisos).Count -eq 2) 'Só o ZIP antigo do pulmão não pode iniciar instalação.'
    }
    function ModoDireto { return $false }
    function PerfilParaTermos { return 'full' }
    function IdentificarQuemInstala { return $true }
    function LimparTermosDoPacote($Dados) {}
    function Falhar($Texto) { throw $Texto }
    function MostrarTermosNaAba { param($Arquivo,$Perfil,$Omitidos,$Contextos) $script:pendente=$Contextos }
    function MontarSelecaoPortatil { param($Saida,$Versoes) $script:transportados=$Versoes }
    function VersaoDeixaPreparar { return $true }
    function Preparar { $script:iniciou=$true }
    $script:CatalogoDeTermos=$arquivo; $script:Ocupado=$false; $script:AcaoDosTermos=$null; $script:Modo='2'
    $script:BtRodar=@{Visible=$true}; $script:PainelTermosAtual=$null; $script:pendente=$null
    $abas=@{SelectedTab='home'}; $aba3='progress'; $script:RotuloPasta=@{Text=''}
    AtualizarRotuloDaPasta
    Verificar ($script:RotuloPasta.Text -eq 'Pasta de destino') 'A montagem exibe espaço fixo antes de verificar o destino.'
    ContinuarComTermos 'patchPortatil' @{saida=$temp;versoes=@{adicional=$true}} -Plugins @('neuro-rt')
    Verificar (-not $script:pendente -and $script:transportados.adicional) 'A montagem do patch adicional foi interrompida.'
    $script:iniciou=$false
    ContinuarComTermos 'preparar' -Plugins @('neuro-rt')
    Verificar (-not $script:pendente -and $script:iniciou) 'A montagem não prosseguiu com os aceites vigentes.'
    $reciboTeste=[IO.Path]::GetFullPath($ctx[0].recibo)
    if (-not $reciboTeste.StartsWith(($temp+'\'),[StringComparison]::OrdinalIgnoreCase)) { throw 'Invalid fixture path.' }
    [IO.File]::Delete($reciboTeste)
    $script:iniciou=$false
    ContinuarComTermos 'preparar' -Plugins @('neuro-rt')
    Verificar (-not $script:iniciou -and $script:pendente.Count -eq 2) 'Uma condição inédita deve abrir uma única tela antes de montar.'
    $script:AQUI=Join-Path $temp 'package/packager'
    $pacote=Split-Path -Parent $script:AQUI
    $destino=Join-Path $temp 'station with spaces'
    foreach ($dir in @($script:AQUI,$destino,(Join-Path $pacote 'app/data'),(Join-Path $pacote 'tools'),(Join-Path $pacote 'build'))) {
        [void][IO.Directory]::CreateDirectory($dir)
    }
    Copy-Item -LiteralPath (Join-Path $base 'packager/UPDATE.ps1') -Destination $script:AQUI
    foreach ($nome in @('licencas_suite.json','termos_instalador.json')) {
        Copy-Item -LiteralPath (Join-Path $base ('app/data/'+$nome)) -Destination (Join-Path $pacote 'app/data')
    }
    [IO.File]::WriteAllText((Join-Path $pacote 'entrega.txt'),"PROJETO=LOCAL_SUITE`nVERSAO=8.30.9")
    [IO.File]::WriteAllText((Join-Path $destino 'radai_watcher.py'),'')
    $requisitos=Join-Path $pacote 'build/requisitos.py'
    [IO.File]::WriteAllText($requisitos,'def comparar_estacao(p,i): return True, []')
    $marcador=Join-Path $destino 'passed-consent'
    [IO.File]::WriteAllText((Join-Path $pacote 'build/galeria_publica.py'),"import sys,pathlib`n(pathlib.Path(sys.argv[2])/'passed-consent').touch()`nsys.exit(1)")
    $python=(Get-Command python.exe).Source
    CarregarFuncaoPreparador 'RodarAtualizador'
    function AcompanharProcesso($pr) {
        try {
            $saida=$pr.StandardOutput.ReadToEndAsync(); $erros=$pr.StandardError.ReadToEndAsync()
            if (-not $pr.WaitForExit(30000)) { $pr.Kill(); throw 'Timed out waiting for UPDATE.ps1 (unexpected UI).' }
            $script:saidaUpdate=$saida.Result+' '+$erros.Result
            return $pr.ExitCode
        } finally { $pr.Dispose() }
    }
    $argPython='-Python "'+$python+'"'
    $script:ReciboIndividual=''
    $rc=RodarAtualizador $destino @('-SoDecidir','-SemPerguntar',$argPython)
    Verificar ($rc -eq 0 -and $script:saidaUpdate -match 'only\s+the\s+program\s+files\s+changed') ('Consulta tentou usar o módulo de termos ou recibo: '+$script:saidaUpdate)
    [IO.File]::WriteAllText($requisitos,'def comparar_estacao(p,i): return False, ["different"]')
    $rc=RodarAtualizador $destino @('-SoDecidir','-SemPerguntar',$argPython)
    Verificar ($rc -eq 3 -and $script:saidaUpdate -match 'needs\s+components\s+that\s+are\s+not') ('Consulta de pacote acessou termos: '+$script:saidaUpdate)
    [IO.File]::WriteAllText($requisitos,'def comparar_estacao(p,i): return True, ["current"]')
    $biblioteca=Join-Path $script:AQUI 'TERMOS_SUITE.ps1'
    Copy-Item -LiteralPath (Join-Path $base 'packager/TERMOS_SUITE.ps1') -Destination $biblioteca
    [IO.File]::AppendAllText($biblioteca,"`r`nfunction Solicitar-TermosSuite { throw 'DUPLICATE FORM' }`r`n")
    function UsuarioDosTermos { return [Security.Principal.WindowsIdentity]::GetCurrent().User.Value }
    $script:ReciboIndividual=Gravar-DecisaoSuite $catalogos[0] @() $null
    $hash=(Get-FileHash -LiteralPath $script:ReciboIndividual).Hash
    $rc=RodarAtualizador $destino @('-SemPerguntar',$argPython)
    Verificar ((Test-Path -LiteralPath $marcador) -and $script:saidaUpdate -notmatch 'DUPLICATE FORM' -and
        $hash -eq (Get-FileHash -LiteralPath $script:ReciboIndividual).Hash) ('Execução não usou o recibo confirmado: '+$script:saidaUpdate)
    [IO.File]::WriteAllText((Join-Path $destino 'suite-profile.json'),'{"schema":"local-suite/profile/1","profile":"lung-rt"}')
    [IO.File]::Delete($marcador)
    $rc=RodarAtualizador $destino @('-SemPerguntar',$argPython)
    Verificar ($rc -eq 2 -and -not (Test-Path -LiteralPath $marcador) -and $script:saidaUpdate -notmatch 'DUPLICATE FORM') 'Recibo de outro perfil aceito.'
    Write-Output 'PASS: UPDATE decision code/package without terms; apply reuses the explicit valid receipt, rejects a mismatched profile and never repeats consent.'
    Write-Output 'PASS: 12 languages, unified explicit consent, scoped receipts, unchanged terms, NEURO alone, offline patch identity, destination label and packaging entry point.'
} finally {
    $expected=[IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\')+'\'
    if ([IO.Path]::GetFullPath($temp).StartsWith($expected,[StringComparison]::OrdinalIgnoreCase) -and
        (Split-Path -Leaf $temp) -match '^suite-termos-teste-[a-f0-9]{32}$') { [IO.Directory]::Delete($temp,$true) }
}
