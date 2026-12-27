function Itens-DoPatchTrazido([string]$Caminho) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip=$null; $achados=@()
    try {
        $zip=[IO.Compression.ZipFile]::OpenRead($Caminho)
        $ler={param($entrada,$limite)
            if ($entrada.Length -gt $limite) { return $null }
            $leitor=[IO.StreamReader]::new($entrada.Open())
            try { return ($leitor.ReadToEnd() | ConvertFrom-Json) } finally { $leitor.Dispose() }
        }
        $indice=$zip.GetEntry('patch-adicional.json')
        $manifestos=@($zip.Entries | Where-Object {$_.FullName -match '^(?:[^/]+/){0,2}release-manifest\.json$'})
        if ($indice) {
            $ids=@(@((& $ler $indice 64KB).itens) | ForEach-Object { [string]$_.id })
            if (@($ids | Select-Object -Unique).Count -eq $ids.Count) { $achados=$ids }
        }
        elseif ($manifestos.Count -eq 1) { $achados=@([string](& $ler $manifestos[0] 8MB).plugin_id) }
        else {
            $fontes=Join-Path (Split-Path -Parent $PSScriptRoot) 'app/data/pelve-fontes.json'
            $nomes=@(([IO.File]::ReadAllText($fontes) | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $_.Name })
            if ($zip.Entries.Count -eq $nomes.Count -and -not @($zip.Entries | Where-Object { $nomes -cnotcontains $_.FullName }).Count) { $achados=@('pelve-c19') }
        }
    } catch [IO.IOException] { throw } catch [UnauthorizedAccessException] { throw
    } catch { $achados=@()
    } finally { if ($zip) { $zip.Dispose() } }
    # GUARDA: o pacote avulso do LUNG RT ainda é reconhecido para que o instalador o deixe de lado e siga com os outros.
    if ("$achados" -ceq 'lung-rt' -and -not $indice) { return $achados }
    if (-not $achados.Count -or @($achados | Where-Object { $_ -notin @('neuro-rt','pelve-c19') }).Count) {
        throw (T 'Este ZIP não é um patch da Local Suite.')
    }
    return $achados
}

function Nome-DoItemDoPatch([string]$Id) {
    switch ($Id) {
        'neuro-rt'  { 'NEURO RT' }
        'pelve-c19' { T 'Drenagens pélvicas' }
        default     { 'Local Suite' }
    }
}

function Texto-ProgressoPluginsSuite {
    param([AllowEmptyString()][string]$Linha)
    if (-not $Linha.StartsWith('{')) { return $Linha }
    try { $evento = $Linha | ConvertFrom-Json } catch { return $Linha }
    if (Get-Command Sessao -ErrorAction SilentlyContinue) { Sessao ('plugin: ' + $Linha) }
    $valores = @{}
    foreach ($prop in $evento.PSObject.Properties) { $valores[$prop.Name] = $prop.Value }
    if ($valores.ContainsKey('plugins')) {
        return (@($valores.plugins | ForEach-Object {
            $nome = Nome-DoItemDoPatch $_.id
            if ($_.ok) { $nome + ': ' + (T 'Preparo concluído.') }
            else { $nome + ': ' + (T 'Não foi possível concluir o preparo.') + ' ' + [string]$_.reason }
        }) -join ' | ')
    }
    $etapa = [string]$valores.stage
    if ($etapa -eq 'resources' -and $valores.resource_stage) { $etapa = [string]$valores.resource_stage }
    if ($valores.state -eq 'failed') { $etapa = 'failed' }
    $texto = switch ($etapa) {
        'checking' { T 'Conferindo o plugin e os recursos já instalados.' }
        'preparing' { T 'Preparando os recursos que faltam.' }
        'downloading' { T 'Baixando os recursos que faltam.' }
        'extracting' { T 'Extraindo os recursos do pacote.' }
        'verifying' { T 'Conferindo a integridade dos arquivos.' }
        'validating' { T 'Conferindo a integridade dos arquivos.' }
        'activating' { T 'Ativando o plugin nesta suíte.' }
        'complete' { T 'Preparo concluído.' }
        'failed' { T 'Não foi possível concluir o preparo.' }
        default { T 'Preparando o plugin e seus recursos.' }
    }
    $nome = Nome-DoItemDoPatch $valores.plugin_id
    $rotulo = [string]$valores.resource_label
    if (-not $rotulo) { $rotulo = [string]$valores.label }
    if (-not $rotulo) { $rotulo = [string]$valores.component }
    if ($rotulo) { $texto += ' ' + $rotulo }
    $total = $valores.total_bytes; $baixado = $valores.downloaded_bytes
    if ($valores.resource_total_bytes) { $total = $valores.resource_total_bytes; $baixado = $valores.resource_downloaded_bytes }
    if ($total) {
        $texto += ' ' + ((T '{0}/{1} MB') -f ([math]::Round([double]$baixado / 1000000, 1)),
            ([math]::Round([double]$total / 1000000, 1)))
    }
    $arquivos = $valores.total_files; $prontos = $valores.completed_files
    if ($valores.resource_total_files) { $arquivos = $valores.resource_total_files; $prontos = $valores.resource_completed_files }
    if ($arquivos) { $texto += ' ' + ((T '{0}/{1} arquivos') -f $prontos, $arquivos) }
    if ($valores.reason) { $texto += ' ' + [string]$valores.reason }
    return ($nome + ': ' + $texto)
}

function Instalar-PatchAdicional([string]$SuiteRoot,[string]$Pacote) {
    $python = Join-Path $SuiteRoot 'python\python.exe'
    # GUARDA: vale o módulo deste instalador, que mostrou os termos, mesmo sobre um pacote montado por versão anterior.
    $motor = Join-Path (Split-Path -Parent $PSScriptRoot) 'app/radai_patch_adicional.py'
    if (-not (Test-Path -LiteralPath $motor -PathType Leaf)) { $motor = Join-Path $SuiteRoot 'radai_patch_adicional.py' }
    if (-not (Test-Path -LiteralPath $python -PathType Leaf) -or -not (Test-Path -LiteralPath $motor -PathType Leaf)) {
        throw (T 'O preparo dos plugins não está disponível nesta instalação. A suíte pode ser aberta normalmente.')
    }
    $pi = New-Object System.Diagnostics.ProcessStartInfo
    $pi.FileName = $python
    $pi.Arguments = LinhaDeArgumentos @('-I', '-B', '-u', $motor, '--suite-root', $SuiteRoot, '--pacote', $Pacote)
    $pi.WorkingDirectory = $SuiteRoot; $pi.UseShellExecute = $false; $pi.CreateNoWindow = $true
    $pi.RedirectStandardOutput = $true; $pi.RedirectStandardError = $true
    $pi.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8:replace'
    $pi.EnvironmentVariables['PYTHONUNBUFFERED'] = '1'
    $pi.StandardOutputEncoding = New-Object System.Text.UTF8Encoding($false)
    $pi.StandardErrorEncoding = New-Object System.Text.UTF8Encoding($false)
    $proc = New-Object System.Diagnostics.Process
    try {
        $proc.StartInfo = $pi; [void]$proc.Start()
        return (AcompanharProcesso -Proc $proc -FormatarLinha { param($linha) Texto-ProgressoPluginsSuite $linha })
    } finally { $proc.Dispose() }
}
