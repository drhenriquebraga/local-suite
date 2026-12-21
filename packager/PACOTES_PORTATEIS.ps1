function Novo-FormPacotesPortateis {
    $janela = [Windows.Forms.Form]::new()
    $janela.Text = T 'Montar pacotes do app e dos plugins para levar'
    $janela.StartPosition = 'CenterParent'; $janela.FormBorderStyle = 'FixedDialog'
    $janela.MinimizeBox = $false; $janela.MaximizeBox = $false
    $janela.ClientSize = [Drawing.Size]::new(610,402)
    $janela.BackColor=$script:Cor.Painel; $janela.ForeColor=$script:Cor.Texto
    # GUARDA: o pacote portátil leva só a Local Suite; NEURO, LUNG e as TCs da The Forge se ativam em Configurações.
    $itens=[ordered]@{'core'=(T 'Pacote completo para uma estação nova');'patch'=(T 'Só o patch para uma estação com a Local Suite instalada')}
    $itens['pelve']='Pelve C19 · Preparar apenas os pesos para uso local'
    $y=16; $campos=@()
    foreach ($id in $itens.Keys) {
        $selecionar=[Windows.Forms.RadioButton]::new()
        $selecionar.Text=$itens[$id]; $selecionar.Tag=$id; $selecionar.Checked=($id -eq 'core')
        $selecionar.SetBounds(22,$y,560,32); $y+=39
        $janela.Controls.Add($selecionar); $campos+=$selecionar
    }
    $versoes=@()
    foreach ($texto in @((T 'Versão do programa no destino'),(T 'Versão do bundle no destino'))) {
        $label=[Windows.Forms.Label]::new()
        $label.Text=$texto
        $label.SetBounds(40,$y,347,30); $janela.Controls.Add($label)
        $entrada=[Windows.Forms.TextBox]::new()
        $entrada.SetBounds(400,$y,165,32); $y+=42
        $entrada.Enabled=$false
        $janela.Controls.Add($entrada); $versoes+=$entrada
    }
    if ($script:Instalado -and $script:Instalado.pasta) {
        $versoes[0].Text=VersaoDaPasta $script:Instalado.pasta
        try {
            $base=EstadoBundlePrincipal $script:Instalado.pasta
            if ($base -match '^\d+(\.\d+){1,3}$') { $versoes[1].Text=$base }
        } catch { }
    }
    $nota=[Windows.Forms.Label]::new()
    $nota.Text=(T 'Confira em Configurações > Atualizar o programa. O patch exige a base 9.0 e uma versão anterior do programa.') + '  →  v' + $script:VERSAO_INSTALADOR
    $nota.SetBounds(40,222,530,99); $janela.Controls.Add($nota)
    $pasta=NovoBotao 'Selecionar pasta de destino' 22 338 338 40 $script:Cor.Ok
    $pasta.DialogResult='OK'; $janela.Controls.Add($pasta)
    $sair=NovoBotao 'Cancelar' 387 338 190 40 $script:Cor.Fraco
    $sair.DialogResult='Cancel'; $janela.Controls.Add($sair); $janela.CancelButton=$sair
    $janela.Tag=@{campos=$campos;btn=$pasta;versoes=$versoes;alvo=$script:VERSAO_INSTALADOR}
    $validar={param($sender,$evento)
        $s=$sender.FindForm().Tag
        $patch=$s.campos[1].Checked
        foreach ($v in $s.versoes) { $v.Enabled=$patch }
        $a=$s.versoes[0].Text.Trim(); $b=$s.versoes[1].Text.Trim()
        $s.btn.Enabled=(!$patch -or ($a -match '^[0-9]{1,4}(\.[0-9]{1,4}){1,3}$' -and
            $b -match '^[0-9]{1,4}(\.[0-9]{1,4}){1,3}$' -and
            !(MaisNovaQue '9.0' $b) -and !(MaisNovaQue $b $a) -and (MaisNovaQue $s.alvo $a)))
    }
    $janela.Tag.nota=$nota; $janela.Tag.descricao=$nota.Text
    $campos[2].add_CheckedChanged({param($sender,$evento)
        $s=$sender.FindForm().Tag
        $s.nota.Text=if ($sender.Checked) {
            'Reserve 2,6 GB livres. O ZIP de 1,23 GB reúne arquivos dos autores e exige o motor compatível. Confira os termos de cada fonte antes de usar. Não redistribua este ZIP.'
        } else { $s.descricao }
    })
    $campos[1].add_CheckedChanged($validar)
    foreach ($campo in $versoes) { $campo.add_TextChanged($validar) }
    return $janela
}

function Selecionar-PacotesPortateis($Owner) {
    $janela=Novo-FormPacotesPortateis
    try {
        if ($janela.ShowDialog($Owner) -ne [Windows.Forms.DialogResult]::OK) { return }
        if ($janela.Tag.campos[1].Checked) {
            $script:DestinoPatch=@{programa=$janela.Tag.versoes[0].Text.Trim();bundle=$janela.Tag.versoes[1].Text.Trim()}
        }
        foreach ($campo in $janela.Tag.campos) { if ($campo.Checked) { $campo.Tag } }
    } finally { $janela.Dispose() }
}

function Montar-PluginsPortateis([string]$Saida,[string[]]$Plugins) {
    if (-not $Plugins.Count) { return }
    $python=$null
    if ($script:Instalado -and $script:Instalado.pasta) {
        $local=Join-Path $script:Instalado.pasta 'python/python.exe'
        if (Test-Path -LiteralPath $local -PathType Leaf) {
            $versao = & $local -B -c "import sys;print(sys.version_info[:2]==(3,10))"
            if ($LASTEXITCODE -eq 0 -and $versao -eq 'True') { $python=$local }
        }
    }
    if (-not $python) {
        $basePython=Join-Path ([IO.Path]::GetTempPath()) 'LocalSuite-PythonPreparo310'
        [void][IO.Directory]::CreateDirectory($basePython)
        $python=AcharOuBaixarPython $basePython -Exato310
    }
    if (-not $python) { throw (T 'Falha ao preparar o Python do pacote.') }
    $scriptPrep=Join-Path (Split-Path -Parent $script:AQUI) 'build/pacotes_portateis.py'
    $psi=[Diagnostics.ProcessStartInfo]::new()
    $argumentos=@('-B',$scriptPrep,'--saida',$Saida)
    if ($script:Instalado -and $script:Instalado.pasta) {
        $argumentos+=@('--reutilizar-instalacao',$script:Instalado.pasta)
    }
    $psi.FileName=$python; $psi.Arguments=LinhaDeArgumentos ($argumentos+$Plugins)
    $psi.UseShellExecute=$false; $psi.CreateNoWindow=$true
    $psi.RedirectStandardOutput=$true; $psi.RedirectStandardError=$true
    $proc=[Diagnostics.Process]::Start($psi)
    try {
        if ((AcompanharProcesso -Proc $proc -Cancelavel) -ne 0) { throw (T 'Falha ao montar os pacotes selecionados.') }
    } finally { $proc.Dispose() }
}

function IniciarPacotePortatil {
    if ($script:Ocupado) { return }
    $selecao=@(Selecionar-PacotesPortateis $form)
    if (-not $selecao.Count) { return }
    $destino=[Windows.Forms.FolderBrowserDialog]::new()
    $destino.ShowNewFolderButton=$true
    $destino.Description=T 'Selecionar pasta de destino'
    try {
        if ($destino.ShowDialog($form) -ne [Windows.Forms.DialogResult]::OK) { return }
        $saida=$destino.SelectedPath
    } finally { $destino.Dispose() }
    $plugins=@($selecao | Where-Object {$_ -notin @('core','patch','pelve')})
    if ($selecao -contains 'pelve') {
        $pedido=@{pelve=$true;origem='';rede=$false}
        if (-not $script:SetupSemRede) {
            $res=[Windows.Forms.MessageBox]::Show($form,'Baixar os arquivos necessários dos autores (UMTVSeg, DRAW, Choi e Cervix)? Serão usados Google Drive dos autores, Hugging Face e Zenodo. Clique em Não para usar arquivos locais.','Pelve C19','YesNoCancel','Question')
            if ($res -eq 'Cancel') { return }
            $pedido.rede=($res -eq 'Yes')
        }
        if (!$pedido.rede -or [Windows.Forms.MessageBox]::Show($form,'Já tem arquivos locais? Selecione a pasta para conferir e baixar apenas o que faltar.','Pelve C19','YesNo','Question') -eq 'Yes') {
            $fonte=[Windows.Forms.FolderBrowserDialog]::new()
            $fonte.Description='Pasta de origem com as subpastas umtv, DRAW720, DRAW722, Choi e cervix ou os ZIPs originais do Zenodo.'
            try {
                if ($fonte.ShowDialog($form) -ne [Windows.Forms.DialogResult]::OK) { return }
                $pedido.origem=$fonte.SelectedPath
            } finally { $fonte.Dispose() }
        }
    }
    $script:UltimaAcao='portatil'
    MarcarModo '2'
    $cxPasta.Text=$saida; $script:PastaEscolhida['2']=$saida
    $script:PluginsParaLevar=$plugins
    if ($selecao -contains 'pelve') {
        ContinuarComTermos 'patchPortatil' @{saida=$saida;versoes=$pedido}
        return
    }
    if ($selecao -contains 'patch') {
        ContinuarComTermos 'patchPortatil' @{saida=$saida;versoes=$script:DestinoPatch}
        return
    }
    if ($selecao -contains 'core') { ContinuarComTermos 'preparar' -Plugins $plugins; return }
    ContinuarComTermos 'pluginsPortateis' @{saida=$saida;plugins=$plugins} -Plugins $plugins
}

function Rodar-PatchSuite([string]$PythonLocal,[string[]]$Opcoes) {
    $modulo=Join-Path (Split-Path -Parent $script:AQUI) 'build/patch_bundle.py'
    if ($Opcoes -contains '--pelve') {
        $modulo=Join-Path (Split-Path -Parent $script:AQUI) 'app/radai_pelve_patch.py'
        $Opcoes=@($Opcoes | Where-Object { $_ -ne '--pelve' })
    }
    $psi=[Diagnostics.ProcessStartInfo]::new()
    $psi.FileName=$PythonLocal
    $psi.Arguments=LinhaDeArgumentos (@('-B','-u',$modulo)+$Opcoes)
    $psi.StandardOutputEncoding=[Text.Encoding]::UTF8
    $psi.StandardErrorEncoding=[Text.Encoding]::UTF8
    $psi.UseShellExecute=$false; $psi.CreateNoWindow=$true
    $psi.RedirectStandardOutput=$true; $psi.RedirectStandardError=$true
    $proc=[Diagnostics.Process]::Start($psi)
    try { return (AcompanharProcesso -Proc $proc -Cancelavel) } finally { $proc.Dispose() }
}

function Montar-PatchSuite([string]$Saida,[hashtable]$Versoes) {
    $python=$null
    $pelve=$Versoes.ContainsKey('pelve')
    $opcoes=@('--saida',$Saida)
    if ($pelve) {
        $opcoes+='--pelve'
        if ($Versoes.origem) { $opcoes+=@('--origem',$Versoes.origem) }
    } else { $opcoes+=@('--programa',$Versoes.programa,'--bundle',$Versoes.bundle) }
    if ($script:Instalado -and $script:Instalado.pasta) {
        $local=Join-Path $script:Instalado.pasta 'python/python.exe'
        if (Test-Path -LiteralPath $local -PathType Leaf) { $python=$local }
        if (!$pelve) { $opcoes+=@('--cache',$script:Instalado.pasta) }
    }
    if (!$python) {
        $basePython=Join-Path ([IO.Path]::GetTempPath()) 'LocalSuite-PythonPreparo310'
        [void][IO.Directory]::CreateDirectory($basePython)
        $python=AcharOuBaixarPython $basePython -Exato310
    }
    if (!$script:SetupSemRede -and (!$pelve -or $Versoes.rede)) { $opcoes+='--rede' }
    if (!$python -or (Rodar-PatchSuite $python $opcoes) -ne 0) { throw (T 'Falha ao montar os pacotes selecionados.') }
}

function MontarSelecaoPortatil([string]$Saida,[string[]]$Plugins,[hashtable]$Versoes) {
    $script:Ocupado=$true; $script:Cancelar=$false; $script:BtParar.Enabled=$true
    $script:ArquivoLog=Join-Path $saida 'preparar_log.txt'
    try {
        if ($Versoes) {
            Montar-PatchSuite $saida $Versoes
            $plugins=@('Local Suite · PATCH 9.0 → ' + $script:VERSAO_INSTALADOR)
            if ($Versoes.ContainsKey('pelve')) {
                $plugins=@('Em Configurações > Atualização offline, arraste LOCAL_SUITE_PELVE_C19.zip para importar os pesos nesta estação ou em outra com a Suite atualizada.')
            }
        } else { Montar-PluginsPortateis $saida $plugins }
        $script:Trabalho=$saida
        AtualizarConclusao $saida ''
        $txt4.Text=(T 'Pacotes preparados') + [Environment]::NewLine + ($plugins -join ', ') + [Environment]::NewLine + $saida
        $btAbrirPasta.Visible=$true; $btAbrirPasta.Enabled=$true; $abas.SelectedTab=$aba4
    } catch { Falhar $_.Exception.Message }
    finally { $script:Ocupado=$false; $script:BtParar.Enabled=$false; $script:Cancelar=$false }
}
