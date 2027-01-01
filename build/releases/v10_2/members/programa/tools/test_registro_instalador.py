"""Identificação de quem instala: janela, ordem das etapas, registro, folha e instalação sem tela. Nada é instalado nem enviado."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PRELUDIO = r"""
$ErrorActionPreference='Stop'; Set-StrictMode -Version Latest
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing
. '@RAIZ@\packager\languages.ps1'; [void](Carregar-Idiomas '@RAIZ@\packager'); $script:IdiomaAtual='@IDIOMA@'
. '@RAIZ@\packager\TERMOS_SUITE.ps1'
$arvore=[System.Management.Automation.Language.Parser]::ParseFile('@RAIZ@\packager\prepare.ps1',[ref]$null,[ref]$null)
foreach ($d in $arvore.FindAll({param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst]},$false)) {
    if ('@NOMES@'.Split(',') -contains $d.Name) { Invoke-Expression $d.Extent.Text }
}
"""
ANA = "@{nome='Ana Souza';email='ana@exemplo.com.br';instituicao='Hospital Exemplo';funcao='fisico';cidade='Recife'}"


@unittest.skipUnless(os.name == "nt", "usa o PowerShell e as janelas do Windows")
class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="registro inst ")
        self.addCleanup(t.cleanup)
        self.pasta = Path(t.name)
        self.registros = self.pasta / "local" / "LocalSuite" / "Registro"

    def rodar(self, texto, *argumentos, opcoes=(), **ambiente):
        roteiro = self.pasta / "roteiro.ps1"
        roteiro.write_text(texto, encoding="utf-8-sig")
        base = {k: v for k, v in os.environ.items() if not k.startswith("RADAI_")}
        comando = ["powershell.exe", "-NoProfile", *opcoes, "-STA", "-ExecutionPolicy", "Bypass", "-File", str(roteiro), *argumentos]
        textos = [self.pasta / "saida.txt", self.pasta / "erro.txt"]
        with textos[0].open("wb") as saida, textos[1].open("wb") as erro:
            p = subprocess.Popen(comando, env=dict(base, LOCALAPPDATA=str(self.pasta / "local"), **ambiente),
                                 stdin=subprocess.DEVNULL, stdout=saida, stderr=erro)
            try:
                p.wait(240)
            except subprocess.TimeoutExpired:
                # GUARDA: o PowerShell abre o Python; sem derrubar os dois, o teste fica parado depois do prazo.
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                p.wait(30)
                raise
        return subprocess.CompletedProcess(comando, p.returncode, *(t.read_text(encoding="utf-8", errors="replace") for t in textos))

    def ps(self, corpo, funcoes="", idioma="pt-BR"):
        p = self.rodar(PRELUDIO.replace("@RAIZ@", str(RAIZ)).replace("@NOMES@", funcoes).replace("@IDIOMA@", idioma)
                       + corpo.replace("@PASTA@", str(self.pasta)).replace("@PY@", sys.executable)
                       .replace("@MODULO@", str(RAIZ / "app/radai_registro.py")).replace("@ANA@", ANA))
        self.assertEqual(p.returncode, 0, p.stderr[-1500:])
        return json.loads(p.stdout.strip().splitlines()[-1])


class Janela(Base):
    def test_os_campos_sao_os_do_registro_nas_duas_formas(self):
        import radai_languages as L
        import radai_registro as R
        r = self.ps(r"""
$fora=@{}
foreach ($pacote in @($false,$true)) {
    $f=Nova-JanelaIdentificacaoSuite @{nome='Ana';funcao='fisico'} $pacote
    $campos=@{}
    foreach ($k in $f.Tag.caixas.Keys) {
        $c=$f.Tag.caixas[$k]
        $campos[$k]=if ($c -is [Windows.Forms.ComboBox]) { @{nome=$c.AccessibleName;codigos=@($c.Tag);itens=@($c.Items);escolha=$c.Tag[$c.SelectedIndex]} }
            else { @{nome=$c.AccessibleName;teto=$c.MaxLength;texto=$c.Text} }
    }
    $fora[[string]$pacote]=$campos; $f.Dispose()
}
$fora | ConvertTo-Json -Depth 5 -Compress""", idioma="en")
        en = L.FRASES["en"]
        esperado = {k: {"nome": en[rotulo], "teto": teto, "texto": "Ana" if k == "nome" else ""} for k, rotulo, teto in R.CAMPOS}
        for k, rotulo, opcoes, escolha in (("funcao", "Função", R.FUNCOES, "fisico"), ("finalidade", "Finalidade", R.FINALIDADES, "")):
            esperado[k] = {"nome": en[rotulo], "codigos": ["", *opcoes], "itens": ["", *(en[v] for v in opcoes.values())],
                           "escolha": escolha}
        self.assertEqual(r["False"], esperado)
        for k, rotulo, teto in (("destino_instituicao", "Instituição", 160), ("destino_cidade", "Cidade", 120)):
            esperado[k] = {"nome": en[rotulo], "teto": teto, "texto": ""}
        self.assertEqual(r["True"], esperado)

    def test_continuar_so_com_nome_email_e_instituicao(self):
        r = self.ps(r"""
$casos=@(@{}, @{nome='Ana'}, @{nome='Ana';email='ana@exemplo';instituicao='Hospital'}, @{nome=' ';email='ana@exemplo.org';instituicao='Hospital'},
         @{nome='Ana';email='ana@exemplo.org';instituicao='Hospital'})
ConvertTo-Json -Compress @(foreach ($caso in $casos) {
    $f=Nova-JanelaIdentificacaoSuite @{} $false
    $f.StartPosition='Manual'; $f.Location=[Drawing.Point]::new(-4000,0); $f.Show()
    foreach ($k in $caso.Keys) { $f.Tag.caixas[$k].Text=$caso[$k] }
    $antes=$f.Tag.falta.Visible
    $f.DialogResult='OK'; $f.Close()
    if ($f.IsDisposed) { 'fechou' } else {
        $foco=@($f.Tag.caixas.Keys | Where-Object { $f.ActiveControl -eq $f.Tag.caixas[$_] })
        '{0} {1} {2}' -f $antes,$f.Tag.falta.Visible,$foco[0]; $f.Dispose()
    }
})""")
        self.assertEqual(r, ["False True nome", "False True email", "False True email", "False True nome", "fechou"])

    def test_guarda_o_que_foi_digitado_e_nao_repete_o_destino(self):
        r = self.ps(r"""
$original=${function:Nova-JanelaIdentificacaoSuite}
function Nova-JanelaIdentificacaoSuite($Campos,[bool]$Pacote) {
    $script:veio=$Campos
    $f=& $original $Campos $Pacote
    $f.StartPosition='Manual'; $f.Location=[Drawing.Point]::new(-4000,0)
    $f.add_Shown({ param($quem,$ev)
        foreach ($k in $script:digita.Keys) { $quem.Tag.caixas[$k].Text=$script:digita[$k] }
        $quem.($script:botao).PerformClick()
    })
    $f
}
$script:digita=@{nome='Ana';email='ana@exemplo.org';instituicao='Hospital';destino_cidade='Natal'}; $script:botao='AcceptButton'
$um=Pedir-IdentificacaoSuite $null $true @{cidade='Recife'}
$script:digita=@{nome='Outra'}; $script:botao='CancelButton'
$dois=Pedir-IdentificacaoSuite $null $true @{cidade='Olinda'}
@{um=$um; dois=$dois; veio=$script:veio} | ConvertTo-Json -Depth 4 -Compress""")
        self.assertEqual({k: r["um"][k] for k in ("nome", "email", "instituicao", "cidade", "destino_cidade")},
                         {"nome": "Ana", "email": "ana@exemplo.org", "instituicao": "Hospital", "cidade": "Recife", "destino_cidade": "Natal"})
        self.assertIsNone(r["dois"])
        self.assertEqual((r["veio"]["nome"], r["veio"]["cidade"]), ("Ana", "Olinda"))
        self.assertFalse([k for k in r["veio"] if k.startswith("destino_")])
        guardado = json.loads((self.registros / "identificacao.json").read_text(encoding="utf-8"))["campos"]
        self.assertEqual((guardado["nome"], guardado["cidade"]), ("Ana", "Recife"))


class Folha(Base):
    def test_grava_o_registro_refaz_a_folha_e_para_depois_do_envio(self):
        recibo = {"revisao_finalidade": "sem-finalidade-medica/1", "catalogo_sha256": "ab" * 32}
        (self.pasta / "recibo.json").write_text(json.dumps(recibo), encoding="utf-8")
        r = self.ps(r"""
$registro='@PASTA@\estacao\registro\instalacao.json'; $folha=Join-Path (Pasta-DoRegistroSuite) 'folha.html'
$pedido=@{campos=@ANA@;tipo='instalacao';termos=(Termos-DoRecibo '@PASTA@\recibo.json');idioma='pt-BR';versao='10.2'}
$um=Folha-DoRegistroSuite '@PY@' '@MODULO@' $registro $folha $pedido
[IO.File]::Delete($folha)
$dois=Folha-DoRegistroSuite '@PY@' '@MODULO@' $registro $folha
$r=[IO.File]::ReadAllText($registro) | ConvertFrom-Json; $r.enviado_em='2026-12-30T12:00:00-03:00'
[IO.File]::WriteAllText('@PASTA@\enviado.json',($r | ConvertTo-Json -Depth 5))
$tres=Folha-DoRegistroSuite '@PY@' '@MODULO@' '@PASTA@\enviado.json' '@PASTA@\nao.html'
$erro=''
try { Folha-DoRegistroSuite '@PY@' '@MODULO@' '@PASTA@\x\instalacao.json' '@PASTA@\nao.html' @{campos=@{nome='Ana'}} } catch { $erro=$_.Exception.Message }
@{um=$um;dois=$dois;tres=$tres;erro=$erro;sem=(Termos-DoRecibo '')} | ConvertTo-Json -Compress""")
        import radai_registro as R
        folha = self.registros / "folha.html"
        com = str(folha) if R.ENVIO_NO_AR else ""
        self.assertEqual((r["um"], r["dois"], r["tres"], r["sem"]), (com, com, "", ""))
        self.assertIn("email", r["erro"])
        self.assertFalse((self.pasta / "nao.html").exists())
        registro = json.loads((self.pasta / "estacao/registro/instalacao.json").read_text(encoding="utf-8"))
        self.assertEqual((registro["tipo"], registro["versao"], registro["dados"]["nome"], registro["dados"]["termos_instalador"]),
                         ("instalacao", "10.2", "Ana Souza", "sem-finalidade-medica/1 " + "ab" * 32))
        self.assertEqual(folha.exists(), R.ENVIO_NO_AR)
        if R.ENVIO_NO_AR:
            html = folha.read_text(encoding="utf-8")
            self.assertIn('action="https://drhenriquebraga.com.br/local-suite/registro/"', html)
            self.assertIn(registro["id"], html)


CENARIO = r"""
$abas=[pscustomobject]@{SelectedTab=$null}; $aba3='progresso'; $form=$null
$script:fez=@(); $script:perguntas=@()
function Registrar { }
function LimparTermosDoPacote { }
function Falhar($Texto) { throw $Texto }
function MostrarRetentativa { $script:fez+='tentar de novo' }
function VersaoDeixaPreparar { return $true }
function Preparar { $script:fez+='preparar' }
function IniciarAtualizarApp { $script:fez+='atualizar' }
function MontarSelecaoPortatil { $script:fez+='patch' }
function InstalarArquivoSelecionado { $script:fez+='arquivo' }
function PastaQueOPacoteOcupa($Raiz,$Projeto) { return (Join-Path $Raiz $Projeto) }
function Pedir-IdentificacaoSuite($Dono,[bool]$Pacote) { $script:perguntas+=$Pacote; return $script:resposta }
[void][IO.Directory]::CreateDirectory('@PASTA@\com\LOCAL_SUITE\registro')
[IO.File]::WriteAllText('@PASTA@\com\LOCAL_SUITE\registro\instalacao.json','{}')
ConvertTo-Json -Compress -Depth 4 @(foreach ($c in @(
    @{acao='atualizar';modo='7';pasta='@PASTA@\sem';dados=@{inst=@{pasta='@PASTA@\com\LOCAL_SUITE'}};resposta=@ANA@},
    @{acao='atualizar';modo='7';pasta='@PASTA@\sem';dados=@{inst=@{pasta='@PASTA@\sem'}};resposta=@ANA@},
    @{acao='preparar';modo='1';pasta='@PASTA@\sem';dados=@{};resposta=@ANA@},
    @{acao='preparar';modo='1';pasta='@PASTA@\sem';dados=@{};resposta=$null},
    @{acao='preparar';modo='2';pasta='@PASTA@\com\LOCAL_SUITE';dados=@{};resposta=@ANA@},
    @{acao='patchPortatil';modo='2';pasta='@PASTA@\com\LOCAL_SUITE';dados=@{};resposta=@ANA@},
    @{acao='arquivo';modo='1';pasta='@PASTA@\com';dados=@{vz=@{projeto='LOCAL_SUITE'}};resposta=@ANA@})) {
    $script:Ocupado=$false; $script:PainelTermosAtual=$null; $script:Identificacao=$null; $script:fez=@(); $script:perguntas=@()
    $script:Modo=$c.modo; $cxPasta=[pscustomobject]@{Text=$c.pasta}; $script:resposta=$c.resposta
    $script:AcaoDosTermos=@{acao=$c.acao;dados=$c.dados}
    RetomarAcaoDosTermos 'recibo'
    @{fez=($script:fez -join ',');perguntas=($script:perguntas -join ',');temCampos=[bool]($script:Identificacao -and $script:Identificacao.campos)}
})"""


class Ordem(Base):
    def test_pergunta_antes_de_agir_e_quem_ja_se_identificou_nao_repete(self):
        r = self.ps(CENARIO, "IdentificarQuemInstala,RetomarAcaoDosTermos")
        self.assertEqual([(c["fez"], c["perguntas"], c["temCampos"]) for c in r], [
            ("atualizar", "", False),
            ("atualizar", "False", True),
            ("preparar", "False", True),
            ("tentar de novo", "False", False),
            ("preparar", "True", True),
            ("patch", "True", True),
            ("arquivo", "", False)])

    def test_no_fim_grava_uma_vez_e_o_do_pacote_fica_fora_dele(self):
        r = self.ps(r"""
$btFolha=[pscustomobject]@{Visible=$false}; $rotFolha=[pscustomobject]@{Visible=$false;Text='';LinkArea=$null}
$txt4=[pscustomobject]@{Height=400}; $btFechar=[pscustomobject]@{Top=440}
$script:AQUI='@PASTA@\setup\packager'; $script:VERSAO_INSTALADOR='10.2'; $script:PythonDoPreparo='py do preparo'; $script:ReciboIndividual=''
function Registrar($Texto,$Nivel) { $script:log+=$Texto }
function VersaoDaPasta { return '10.1' }
function Folha-DoRegistroSuite($Python,$Modulo,$Registro,$Folha,$Pedido) {
    $script:chamadas+=@{python=$Python;modulo=$Modulo;registro=$Registro;folha=$Folha;tipo=$(if ($Pedido) {$Pedido.tipo+' '+$Pedido.versao} else {''})}
    if ($script:falha) { throw 'sem disco' }
    return $Folha
}
ConvertTo-Json -Compress -Depth 5 @(foreach ($c in @(
    @{quem=@{campos=@ANA@;pacote=$false};instalada='@PASTA@\estacao';falha=$false},
    @{quem=@{campos=$null;pacote=$false};instalada='@PASTA@\estacao';falha=$false},
    @{quem=@{campos=@ANA@;pacote=$true};instalada='';falha=$false},
    @{quem=@{campos=@ANA@;pacote=$false};instalada='';falha=$false},
    @{quem=@{campos=@ANA@;pacote=$false};instalada='@PASTA@\estacao';falha=$true})) {
    $script:Identificacao=$c.quem; $script:PastaInstalada=$c.instalada; $script:falha=$c.falha; $script:chamadas=@(); $script:log=@(); $script:FolhaDoRegistro=''
    ConcluirRegistro; ConcluirRegistro
    @{chamadas=@($script:chamadas);visivel=$btFolha.Visible;altura=$txt4.Height;texto=$rotFolha.Text;pendente=[bool]$script:Identificacao;log=@($script:log)}
})""", "ConcluirRegistro")
        instala, refaz, pacote, falhou, erro = r
        estacao = str(self.pasta / "estacao")
        self.assertEqual([len(c["chamadas"]) for c in r], [1, 1, 1, 0, 1])
        self.assertEqual(instala["chamadas"][0], {
            "python": estacao + r"\python\python.exe", "modulo": str(self.pasta / "setup/app/radai_registro.py"),
            "registro": estacao + r"\registro\instalacao.json", "folha": str(self.registros / "registro-local-suite.html"),
            "tipo": "instalacao 10.1"})
        self.assertEqual((refaz["chamadas"][0]["tipo"], refaz["visivel"]), ("", True))
        feito = pacote["chamadas"][0]
        self.assertEqual((feito["python"], feito["tipo"]), ("py do preparo", "pacote 10.2"))
        for caminho, fim in ((feito["registro"], ".json"), (feito["folha"], ".html")):
            self.assertEqual(Path(caminho).parent, self.registros)
            self.assertRegex(Path(caminho).name, r"^pacote-\d{8}-\d{6}\%s$" % fim)
        self.assertTrue(instala["texto"].endswith(instala["chamadas"][0]["folha"]))
        self.assertEqual([(c["visivel"], c["altura"]) for c in r], [(True, 338), (True, 338), (True, 338), (False, 400), (False, 400)])
        self.assertEqual([c["pendente"] for c in r], [False, False, False, True, False])
        self.assertIn("sem disco", erro["log"][0])


class SemTela(Base):
    """O trecho do INSTALL.ps1 que pergunta quem instala, com a linha de parâmetros de verdade."""

    def setUp(self):
        super().setUp()
        self.texto = (RAIZ / "installer/INSTALL.ps1").read_text(encoding="utf-8-sig")
        self.cabeca = self.texto.split("\n$PRESERVAR", 1)[0] + r"""
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$DESTINO=$env:TESTE_DESTINO; $NO_LUGAR=''; $reciboEstacao=''; $VERSAO='10.2'
function T($Texto) { return $Texto }
function Diga($Texto) { [Console]::Out.WriteLine($Texto) }
function Passo($Texto) { Diga $Texto }
function Anote($Texto) { }
function Pare($Texto) { Diga $Texto; exit 1 }
. '@TERMOS@'
function Pedir-IdentificacaoSuite { Diga 'JANELA'; return $null }
function Oferecer-FolhaSuite { Diga 'OFERTA' }
""".replace("@TERMOS@", str(RAIZ / "packager/TERMOS_SUITE.ps1"))

    def pergunta(self, *argumentos, opcoes=("-NonInteractive",), **ambiente):
        bloco = self.texto[self.texto.index("$REGISTRO_DE_QUEM ="):self.texto.index("\n$guardados = @()")]
        p = self.rodar(self.cabeca + bloco + "\nDiga ('QUEM ' + ($QUEM | ConvertTo-Json -Compress))", *argumentos, opcoes=opcoes,
                       TESTE_DESTINO=str(self.pasta / "estacao"), **ambiente)
        return p.returncode, p.stdout

    def test_parametros_bastam_e_sem_eles_a_mensagem_diz_quais(self):
        codigo, saida = self.pergunta("-Nome", "Ana Souza", "-Email", "ana@exemplo.com.br", "-Instituicao", "Hospital Exemplo", "-Pais", "Brasil")
        self.assertEqual(codigo, 0, saida)
        quem = json.loads(saida.split("QUEM ", 1)[1])
        self.assertEqual((quem["nome"], quem["email"], quem["instituicao"], quem["pais"]),
                         ("Ana Souza", "ana@exemplo.com.br", "Hospital Exemplo", "Brasil"))
        for argumentos, opcoes, ambiente in (((), ("-NonInteractive",), {}), ((), (), {"RADAI_DESTINO_AUTO": "1"}),
                                             (("-Nome", "Ana", "-Email", "ana", "-Instituicao", "H"), ("-NonInteractive",), {})):
            codigo, saida = self.pergunta(*argumentos, opcoes=opcoes, **ambiente)
            self.assertEqual(codigo, 1, saida)
            for parametro in ("-Nome", "-Email", "-Instituicao", "-Funcao", "-Cidade", "-Pais", "-Finalidade"):
                self.assertIn(parametro, saida)
            self.assertNotIn("JANELA", saida)

    def test_com_tela_abre_a_janela_e_quem_ja_se_identificou_segue(self):
        self.assertEqual(self.pergunta(opcoes=())[0], 2)
        self.assertEqual(self.pergunta(RADAI_IDENTIFICACAO="1")[0], 0)
        registro = self.pasta / "estacao/registro/instalacao.json"
        registro.parent.mkdir(parents=True)
        registro.write_text("{}", encoding="utf-8")
        self.assertEqual(self.pergunta()[0], 0)

    def test_pergunta_antes_de_mudar_a_estacao_e_grava_no_fim(self):
        self.assertLess(self.texto.index('Passo "Who is installing"'), self.texto.index('Passo "Local data that will be kept"'))
        bloco = self.texto[self.texto.index("\nif ($perguntar) {\n    try {"):self.texto.index('\nAnote "OK"')]
        registro = self.pasta / "registro/instalacao.json"
        p = self.rodar(self.cabeca + "$perguntar=$true; $semTela=$true; $pythonPyc='%s'; $REGISTRO_DE_QUEM='%s'" % (sys.executable, registro)
                       + bloco, "-Nome", "Ana Souza", "-Email", "ana@exemplo.com.br", "-Instituicao", "Hospital Exemplo",
                       TESTE_DESTINO=str(RAIZ / "app"))
        folha = self.registros / "registro-local-suite.html"
        self.assertEqual(p.returncode, 0, p.stderr)
        import radai_registro as R
        self.assertEqual((str(folha) in p.stdout, folha.exists()), (R.ENVIO_NO_AR, R.ENVIO_NO_AR))
        self.assertNotIn("OFERTA", p.stdout)
        self.assertEqual(json.loads(registro.read_text(encoding="utf-8"))["dados"]["nome"], "Ana Souza")
        if R.ENVIO_NO_AR:
            self.assertIn("Ana Souza", folha.read_text(encoding="utf-8"))


class Frases(unittest.TestCase):
    def test_a_janela_fala_as_doze_linguas_com_as_palavras_do_app(self):
        import radai_languages as L
        d = json.loads((RAIZ / "packager/languages.json").read_text(encoding="utf-8"))
        termos = (RAIZ / "packager/TERMOS_SUITE.ps1").read_text(encoding="utf-8-sig")
        novo = termos[termos.index("function Pasta-DoRegistroSuite"):]
        frases = set(re.findall(r"\(T '([^']+)'\)|\br='([^']+)'|(?:=|;|\{)(?:\w+|'')='([^']+)'", novo))
        frases = {x for grupo in frases for x in grupo if x and x[0].isupper() and x not in ("Cancel", "OK")}
        frases |= set(re.findall(r"\{ '(A Local Suite guarda[^']+)' \}", novo)) | {"Abrir a folha de registro"}
        self.assertGreaterEqual(len(frases), 25)
        for frase in sorted(frases):
            with self.subTest(frase=frase):
                self.assertEqual(sorted(d["frases"].get(frase, {})), sorted(d["codigos"][1:]))
                for lingua in d["codigos"][1:]:
                    self.assertEqual(d["frases"][frase][lingua], L.FRASES[lingua].get(L.normalizar(frase), d["frases"][frase][lingua]))


if __name__ == "__main__":
    unittest.main()
