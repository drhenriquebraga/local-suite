# GUARDA: número e tamanho acompanham NUMERO em app/radai_patch_adicional.py e os catálogos dos dois itens.
$script:GBDoPatch = 2.0
function Nome-PatchAdicional { return (T 'Patch adicional #1') }

function Nova-JanelaDePacotes([string]$Titulo,[int]$Altura) {
    $janela=[Windows.Forms.Form]::new()
    $janela.Text=$Titulo
    $janela.StartPosition='CenterParent'; $janela.FormBorderStyle='FixedDialog'
    $janela.MinimizeBox=$false; $janela.MaximizeBox=$false; $janela.ShowInTaskbar=$false
    $janela.ClientSize=[Drawing.Size]::new(660,$Altura)
    $janela.Font=Fonte 9
    $janela.BackColor=$script:Cor.Painel; $janela.ForeColor=$script:Cor.Texto
    if ((Idioma-Atual) -eq 'ar') { $janela.RightToLeft='Yes'; $janela.RightToLeftLayout=$true }
    return $janela
}

function Novo-TextoDePacotes($Onde,[string]$Texto,[int]$Y,[int]$Altura,[string]$Estilo='Regular',$Cor=$script:Cor.Texto) {
    $rotulo=[Windows.Forms.Label]::new()
    $rotulo.Text=$Texto; $rotulo.Font=Fonte 9 $Estilo; $rotulo.ForeColor=$Cor
    $rotulo.SetBounds(24,$Y,612,$Altura)
    $Onde.Controls.Add($rotulo)
    return $rotulo
}

function Nova-CaixaDePacotes($Onde,[int]$X,[int]$Y,[int]$Largura) {
    $caixa=[Windows.Forms.TextBox]::new()
    $caixa.BackColor=$script:Cor.Fundo; $caixa.ForeColor=$script:Cor.Texto; $caixa.BorderStyle='FixedSingle'
    $caixa.SetBounds($X,$Y,$Largura,26)
    $Onde.Controls.Add($caixa)
    return $caixa
}

function Nova-LinhaDeCaminho($Onde,[string]$Rotulo,[int]$Y) {
    [void](Novo-TextoDePacotes $Onde $Rotulo $Y 20 'Bold')
    $caixa=Nova-CaixaDePacotes $Onde 24 ($Y+24) 488
    $caixa.AccessibleName=$Rotulo
    $botao=NovoBotao 'Procurar…' 522 ($Y+22) 114 28 $script:Cor.Titulo
    $Onde.Controls.Add($botao)
    return @{caixa=$caixa;botao=$botao}
}

function Novos-BotoesDePacotes($Janela,[string]$Seguir) {
    $y=$Janela.ClientSize.Height-52
    $ok=NovoBotao $Seguir 356 $y 280 36 $script:Cor.Ok
    $ok.DialogResult='OK'; $Janela.Controls.Add($ok); $Janela.AcceptButton=$ok
    $sair=NovoBotao 'Cancelar' 24 $y 190 36 $script:Cor.Fraco
    $sair.DialogResult='Cancel'; $Janela.Controls.Add($sair); $Janela.CancelButton=$sair
    return $ok
}

function Novo-FormPacotesPortateis {
    $janela=Nova-JanelaDePacotes (T 'Montar pacotes do app e dos plugins para levar') 424
    $principal=T 'Pacote principal da Local Suite'
    $itens=[ordered]@{
        core=$principal
        adicional=Nome-PatchAdicional
        completo=$principal + ' + ' + (Nome-PatchAdicional)
        patch=T 'Só a atualização do programa, para uma estação que já tem a Local Suite'
    }
    $y=16; $campos=@()
    foreach ($id in $itens.Keys) {
        $selecionar=[Windows.Forms.RadioButton]::new()
        $selecionar.Text=$itens[$id]; $selecionar.Tag=$id; $selecionar.Checked=($id -eq 'core')
        $selecionar.SetBounds(24,$y,612,28); $y+=32
        $janela.Controls.Add($selecionar); $campos+=$selecionar
    }
    $quadros=@{}
    foreach ($nome in @('versoes','adicional')) {
        $quadro=[Windows.Forms.Panel]::new()
        $quadro.SetBounds(0,152,660,94); $quadro.Visible=$false
        $janela.Controls.Add($quadro); $quadros[$nome]=$quadro
    }
    $versoes=@(); $y=8
    foreach ($texto in @((T 'Versão do programa no destino'),(T 'Versão do bundle no destino'))) {
        $rotulo=Novo-TextoDePacotes $quadros.versoes $texto ($y+3) 26
        $rotulo.Width=430
        $entrada=Nova-CaixaDePacotes $quadros.versoes 466 $y 170
        $entrada.AccessibleName=$texto; $y+=40
        $versoes+=$entrada
    }
    if ($script:Instalado -and $script:Instalado.pasta) {
        $versoes[0].Text=VersaoDaPasta $script:Instalado.pasta
        $base=[string]$script:BundlesAtuais.principal
        if ($base -match '^\d+(\.\d+){1,3}$') { $versoes[1].Text=$base }
    }
    $origem=Nova-LinhaDeCaminho $quadros.adicional (T 'Pasta com pacotes já prontos (opcional)') 4
    $rede=[Windows.Forms.CheckBox]::new()
    $rede.Text=T 'Baixar o que faltar'; $rede.SetBounds(24,62,612,26)
    $rede.Checked=-not $script:SetupSemRede; $rede.Enabled=-not $script:SetupSemRede
    $quadros.adicional.Controls.Add($rede)
    $nota=Novo-TextoDePacotes $janela '' 254 108 'Regular' $script:Cor.Fraco
    $seguir=Novos-BotoesDePacotes $janela 'Selecionar pasta de destino'
    $doPatch=(T 'O patch reúne NEURO RT e Drenagens pélvicas num ZIP só, de cerca de {0} GB. Reserve o dobro desse espaço para montar. Os pesos vêm das páginas dos autores: confira os termos de cada fonte e não redistribua o ZIP.') -f $script:GBDoPatch
    $doPrincipal=(T 'Um ZIP de cerca de {0} GB para instalar a Local Suite numa estação sem internet.') -f (GBInteiro $script:PacoteGB)
    $janela.Tag=@{campos=$campos;quadros=$quadros;versoes=$versoes;origem=$origem;rede=$rede;nota=$nota;btn=$seguir;alvo=$script:VERSAO_INSTALADOR
        notas=@{core=$doPrincipal; adicional=$doPatch; completo=($doPrincipal + [Environment]::NewLine + [Environment]::NewLine + $doPatch)
            patch=(T 'Veja as duas versões em Configurações > Atualizar o código e remontar, na estação de destino. A atualização exige a base 9.0 ou superior e um programa anterior à v{0}.') -f $script:VERSAO_INSTALADOR}}
    $conferir={param($quem,$evento)
        $s=$quem.FindForm().Tag
        $tipo=[string]@($s.campos | Where-Object {$_.Checked})[0].Tag
        $s.quadros.versoes.Visible=($tipo -eq 'patch')
        $s.quadros.adicional.Visible=($tipo -in @('adicional','completo'))
        $s.nota.Text=$s.notas[$tipo]
        $s.nota.Top=$(if ($tipo -eq 'core') { 158 } else { 254 })
        $a=$s.versoes[0].Text.Trim(); $b=$s.versoes[1].Text.Trim()
        $s.btn.Enabled=($tipo -ne 'patch' -or ($a -match '^[0-9]{1,4}(\.[0-9]{1,4}){1,3}$' -and
            $b -match '^[0-9]{1,4}(\.[0-9]{1,4}){1,3}$' -and
            !(MaisNovaQue '9.0' $b) -and !(MaisNovaQue $b $a) -and (MaisNovaQue $s.alvo $a)))
    }
    foreach ($campo in $campos) { $campo.add_CheckedChanged($conferir) }
    foreach ($campo in $versoes) { $campo.add_TextChanged($conferir) }
    $origem.botao.add_Click({param($quem,$evento)
        $s=$quem.FindForm().Tag
        $pasta=[Windows.Forms.FolderBrowserDialog]::new()
        try {
            $pasta.Description=T 'Pasta com pacotes já prontos (opcional)'
            if ($pasta.ShowDialog($quem.FindForm()) -eq [Windows.Forms.DialogResult]::OK) { $s.origem.caixa.Text=$pasta.SelectedPath }
        } finally { $pasta.Dispose() }
    })
    & $conferir $campos[0] $null
    return $janela
}

function Selecionar-PacotesPortateis($Owner) {
    $janela=Novo-FormPacotesPortateis
    try {
        if ($janela.ShowDialog($Owner) -ne [Windows.Forms.DialogResult]::OK) { return $null }
        $s=$janela.Tag
        return @{
            tipo=[string]@($s.campos | Where-Object {$_.Checked})[0].Tag
            versoes=@{programa=$s.versoes[0].Text.Trim();bundle=$s.versoes[1].Text.Trim()}
            adicional=@{adicional=$true;origem=$s.origem.caixa.Text.Trim();rede=[bool]$s.rede.Checked}
        }
    } finally { $janela.Dispose() }
}

function Python-DoTransporte {
    if ($script:Instalado -and $script:Instalado.pasta) {
        $local=Join-Path $script:Instalado.pasta 'python/python.exe'
        if (Test-Path -LiteralPath $local -PathType Leaf) {
            $versao = & $local -B -c "import sys;print(sys.version_info[:2]==(3,10))"
            if ($LASTEXITCODE -eq 0 -and $versao -eq 'True') { return $local }
        }
    }
    $basePython=Join-Path ([IO.Path]::GetTempPath()) 'LocalSuite-PythonPreparo310'
    [void][IO.Directory]::CreateDirectory($basePython)
    $python=AcharOuBaixarPython $basePython -Exato310
    if (-not $python) { throw (T 'Falha ao preparar o Python do pacote.') }
    return $python
}

function IniciarPacotePortatil {
    if ($script:Ocupado) { return }
    $escolha=Selecionar-PacotesPortateis $form
    if (-not $escolha) { return }
    $destino=[Windows.Forms.FolderBrowserDialog]::new()
    $destino.ShowNewFolderButton=$true
    $destino.Description=T 'Selecionar pasta de destino'
    try {
        if ($destino.ShowDialog($form) -ne [Windows.Forms.DialogResult]::OK) { return }
        $saida=$destino.SelectedPath
    } finally { $destino.Dispose() }
    $script:UltimaAcao='portatil'
    MarcarModo '2'
    $cxPasta.Text=$saida; $script:PastaEscolhida['2']=$saida
    $script:PatchParaLevar=$null
    switch ($escolha.tipo) {
        'patch' { ContinuarComTermos 'patchPortatil' @{saida=$saida;versoes=$escolha.versoes} }
        'adicional' { ContinuarComTermos 'patchPortatil' @{saida=$saida;versoes=$escolha.adicional} -Plugins @('neuro-rt') }
        'completo' {
            $script:PatchParaLevar=$escolha.adicional
            ContinuarComTermos 'preparar' -Plugins @('neuro-rt')
        }
        default { ContinuarComTermos 'preparar' }
    }
}

function Rodar-PatchSuite([string]$PythonLocal,[string[]]$Opcoes,[string]$Modulo='build/patch_bundle.py') {
    $script:PythonDoPreparo=$PythonLocal
    $psi=[Diagnostics.ProcessStartInfo]::new()
    $psi.FileName=$PythonLocal
    $psi.Arguments=LinhaDeArgumentos (@('-B','-u',(Join-Path (Split-Path -Parent $script:AQUI) $Modulo))+$Opcoes)
    $psi.StandardOutputEncoding=[Text.Encoding]::UTF8
    $psi.StandardErrorEncoding=[Text.Encoding]::UTF8
    $psi.UseShellExecute=$false; $psi.CreateNoWindow=$true
    $psi.RedirectStandardOutput=$true; $psi.RedirectStandardError=$true
    $proc=[Diagnostics.Process]::Start($psi)
    try { return (AcompanharProcesso -Proc $proc -Cancelavel) } finally { $proc.Dispose() }
}

function Montar-PatchAdicional([string]$Saida,[hashtable]$Pedido) {
    $opcoes=@('--saida',$Saida)
    if ($Pedido.origem) { $opcoes+=@('--origem',$Pedido.origem) }
    if ($Pedido.rede -and -not $script:SetupSemRede) { $opcoes+='--rede' }
    if ($script:Instalado -and $script:Instalado.pasta) { $opcoes+=@('--reutilizar-instalacao',$script:Instalado.pasta) }
    if ((Rodar-PatchSuite (Python-DoTransporte) $opcoes 'build/patch_adicional.py') -ne 0) { throw (T 'Falha ao montar os pacotes selecionados.') }
}

function Montar-PatchSuite([string]$Saida,[hashtable]$Versoes) {
    $opcoes=@('--saida',$Saida,'--programa',$Versoes.programa,'--bundle',$Versoes.bundle)
    if ($script:Instalado -and $script:Instalado.pasta) { $opcoes+=@('--cache',$script:Instalado.pasta) }
    if (!$script:SetupSemRede) { $opcoes+='--rede' }
    if ((Rodar-PatchSuite (Python-DoTransporte) $opcoes) -ne 0) { throw (T 'Falha ao montar os pacotes selecionados.') }
}

function MontarSelecaoPortatil([string]$Saida,[hashtable]$Versoes) {
    $script:Ocupado=$true; $script:Cancelar=$false; $script:BtParar.Enabled=$true
    $script:ArquivoLog=Join-Path $saida 'preparar_log.txt'
    try {
        if ($Versoes.ContainsKey('adicional')) {
            Montar-PatchAdicional $saida $Versoes
            $feito=@((Nome-PatchAdicional),$saida,'',(T 'Na estação de destino, aponte este ZIP na segunda linha de «Máquina offline · Instalar o pacote do app». Se a Local Suite já estiver instalada, use Configurações → 8.'))
        } else {
            Montar-PatchSuite $saida $Versoes
            $feito=@(('Local Suite · PATCH 9.0 → ' + $script:VERSAO_INSTALADOR),$saida)
        }
        $script:Trabalho=$saida
        AtualizarConclusao $saida ''
        $txt4.Text=(@((T 'Pacotes preparados'))+$feito) -join [Environment]::NewLine
        $btAbrirPasta.Visible=$true; $btAbrirPasta.Enabled=$true; $abas.SelectedTab=$aba4
    } catch { Falhar $_.Exception.Message }
    finally { $script:Ocupado=$false; $script:BtParar.Enabled=$false; $script:Cancelar=$false }
}

function Arquivos-DaLinha([string]$Texto) {
    $t=$Texto.Trim().Trim('"')
    if (-not $t) { return }
    if (Test-Path -LiteralPath $t -PathType Leaf) { return $t }
    $t.Split(';') | ForEach-Object { $_.Trim().Trim('"') } | Where-Object { $_ }
}

function Patch-AoLado([string]$Base) {
    Get-ChildItem -LiteralPath (Split-Path -Parent $Base) -Filter 'LOCAL_SUITE_PATCH_ADICIONAL_*.zip' -File -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending | Select-Object -First 1 | ForEach-Object { $_.FullName }
}

function Novo-FormPacotesTrazidos([string]$Titulo,[string]$Base,[string[]]$Patch) {
    $janela=Nova-JanelaDePacotes (T 'Pacotes que você trouxe') 326
    [void](Novo-TextoDePacotes $janela $Titulo 16 40 'Bold' $script:Cor.Titulo)
    $linhaBase=Nova-LinhaDeCaminho $janela (T 'Pacote principal da Local Suite') 64
    $linhaPatch=Nova-LinhaDeCaminho $janela ((T '{0} (opcional)') -f (Nome-PatchAdicional)) 134
    [void](Novo-TextoDePacotes $janela (T 'Se o patch estiver na mesma pasta do pacote principal, a segunda linha se preenche sozinha. Com a Local Suite já instalada, dá para apontar só o patch.') 200 60 'Regular' $script:Cor.Fraco)
    $seguir=Novos-BotoesDePacotes $janela 'Continuar'
    $janela.Tag=@{base=$linhaBase.caixa;patch=$linhaPatch.caixa;btn=$seguir;instalado=[bool]$script:Instalado}
    $conferir={param($quem,$evento)
        $s=$quem.FindForm().Tag
        $s.btn.Enabled=[bool]($s.base.Text.Trim() -or ($s.instalado -and $s.patch.Text.Trim()))
    }
    $linhaBase.caixa.add_TextChanged($conferir); $linhaPatch.caixa.add_TextChanged($conferir)
    $linhaBase.caixa.Text=$Base
    $linhaPatch.caixa.Text=@($Patch | Where-Object { $_ }) -join '; '
    & $conferir $linhaBase.caixa $null
    $linhaBase.botao.add_Click({param($quem,$evento)
        $s=$quem.FindForm().Tag
        $abrir=[Windows.Forms.OpenFileDialog]::new()
        try {
            $abrir.Title=T 'Pacote principal da Local Suite'
            $abrir.Filter=(T 'Qualquer arquivo .zip') + ' (*.zip)|*.zip'
            if ($abrir.ShowDialog($quem.FindForm()) -ne [Windows.Forms.DialogResult]::OK) { return }
            $s.base.Text=$abrir.FileName
            if (-not $s.patch.Text.Trim()) { $s.patch.Text=[string](Patch-AoLado $abrir.FileName) }
        } finally { $abrir.Dispose() }
    })
    $linhaPatch.botao.add_Click({param($quem,$evento)
        $s=$quem.FindForm().Tag
        $abrir=[Windows.Forms.OpenFileDialog]::new()
        try {
            $abrir.Title=Nome-PatchAdicional
            $abrir.Filter=(T 'Qualquer arquivo .zip') + ' (*.zip)|*.zip'
            $abrir.Multiselect=$true
            if ($abrir.ShowDialog($quem.FindForm()) -eq [Windows.Forms.DialogResult]::OK) { $s.patch.Text=$abrir.FileNames -join '; ' }
        } finally { $abrir.Dispose() }
    })
    return $janela
}

function Escolher-PacotesTrazidos($Owner,[string]$Titulo,[string]$Base,[string[]]$Patch) {
    $janela=Novo-FormPacotesTrazidos $Titulo $Base $Patch
    try {
        if ($janela.ShowDialog($Owner) -ne [Windows.Forms.DialogResult]::OK) { return $null }
        return @{base=[string](Arquivos-DaLinha $janela.Tag.base.Text | Select-Object -First 1);patch=@(Arquivos-DaLinha $janela.Tag.patch.Text)}
    } finally { $janela.Dispose() }
}

function Nova-EscolhaDeInstalacao {
    $janela=Nova-JanelaDePacotes (T 'O que instalar nesta máquina?') 262
    [void](Novo-TextoDePacotes $janela (T 'O que instalar nesta máquina?') 18 26 'Bold' $script:Cor.Titulo)
    [void](Novo-TextoDePacotes $janela ((T 'O patch traz NEURO RT e Drenagens pélvicas e baixa cerca de {0} GB a mais. Se preferir, instale-o depois em Configurações → 8.') -f $script:GBDoPatch) 48 44 'Regular' $script:Cor.Fraco)
    $tudo=NovoBotao ('Local Suite + ' + (Nome-PatchAdicional)) 24 100 612 40 $script:Cor.Ok
    $tudo.DialogResult='Yes'
    $so=NovoBotao 'Só a Local Suite' 24 148 612 40 $script:Cor.Titulo
    $so.DialogResult='No'
    $sair=NovoBotao 'Cancelar' 446 210 190 34 $script:Cor.Fraco
    $sair.DialogResult='Cancel'
    $janela.Controls.AddRange(@($tudo,$so,$sair))
    $janela.AcceptButton=$tudo; $janela.CancelButton=$sair
    return $janela
}

function EscolherInstalacaoNova {
    $janela=Nova-EscolhaDeInstalacao
    try { return [string]$janela.ShowDialog($form) } finally { $janela.Dispose() }
}
