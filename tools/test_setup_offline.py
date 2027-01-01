"""Regressões da atualização por SETUP sem rede. Apenas estações temporárias."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / p) for p in ("app", "tools", "build")]
import radai_setup_offline as offline
import radai_atualizar as update
import requisitos
from test_prepare_profiles import ps_run


class SetupOffline(unittest.TestCase):
    def test_instalacao_existente_sem_rede_entra_na_atualizacao(self):
        body = """
$script:Ocupado=$false
$script:Instalado=@{pasta='C:\\Teste';como='teste'}
function ConferirInstalacao {return $script:Instalado}
function PerfilDaInstalacao {return 'full'}
function Sessao {}
function HaRede {throw 'consulta prematura de rede'}
function IniciarPacoteOffline {throw 'bundle solicitado indevidamente'}
function ContinuarComTermos {param($acao,$dados) if ($acao -ne 'atualizar') {throw $acao}}
$r=InstalarOuAtualizar
@{resultado=$r}|ConvertTo-Json -Compress
"""
        self.assertEqual(ps_run(body, ['InstalarOuAtualizar'])['resultado'], 'atualizar')

    def test_primeira_instalacao_offline_pede_bundle(self):
        body = """
$script:Ocupado=$false
$form=[pscustomobject]@{UseWaitCursor=$false}
function ConferirInstalacao {return $null}
function HaRede {return $false}
function IniciarPacoteOffline {param([switch]$SemRede) if (-not $SemRede) {throw 'offline'}}
$r=InstalarOuAtualizar
@{resultado=$r}|ConvertTo-Json -Compress
"""
        self.assertEqual(ps_run(body, ['InstalarOuAtualizar'])['resultado'], 'offline')

    def test_rede_sem_github_nao_inicia_o_preparo_e_volta_a_tela_1(self):
        body = """
$script:Ocupado=$false
$script:calls=@()
$form=[pscustomobject]@{UseWaitCursor=$false}
function ConferirInstalacao {return $null}
function Sessao {}
function HaRede {return $true}
function AlcancaOrigemDoPacote {return $false}
function SemOrigemDoPacote {$script:calls+='recuo'}
function IniciarPacoteOffline {throw 'abriu o seletor sem avisar'}
function MarcarModo {throw 'iniciou o preparo online'}
function ContinuarComTermos {throw 'pediu os termos'}
$r=InstalarOuAtualizar
@{resultado=$r;calls=$script:calls}|ConvertTo-Json -Compress
"""
        self.assertEqual(ps_run(body, ['InstalarOuAtualizar']),
                         {'resultado': 'sem_origem', 'calls': ['recuo']})

    def test_cascata_com_rede_sem_github_nao_atualiza_tudo(self):
        body = """
$inst=@{pasta='C:\\\\Teste'}
$script:VERSAO_INSTALADOR='9.1'
$script:SetupSemRede=$false
$script:CascataVeioDe='9.1'
$script:TesteLocal=$false
function VersaoDaPasta {return '8.30.21'}
function Registrar {}
function DescreverUnidade {return 'fixture'}
function ConfirmarSeRetrocede {return $true}
function Test-Path {return $false}
function RodarAtualizador {return 3}
function HaRede {return $true}
function AlcancaOrigemDoPacote {return $false}
$r=AtualizarApp $inst
@{resultado=$r}|ConvertTo-Json -Compress
"""
        self.assertEqual(ps_run(body, ['AtualizarApp', 'MaisNovaQue', 'ComoNumero']),
                         {'resultado': 'sem_origem'})

    def test_pacote_trazido_exige_o_runtime(self):
        body = """
$com=@([pscustomobject]@{FullName='INSTALL.ps1'},[pscustomobject]@{FullName='LOCAL_SUITE/python/python.exe'})
$sem=@([pscustomobject]@{FullName='INSTALL.ps1'},[pscustomobject]@{FullName='packager/prepare.ps1'},
       [pscustomobject]@{FullName='LOCAL_SUITE/python/python.exe.txt'})
@{com=(PacoteTemRuntime $com);sem=(PacoteTemRuntime $sem)}|ConvertTo-Json -Compress
"""
        self.assertEqual(ps_run(body, ['PacoteTemRuntime']), {'com': True, 'sem': False})

    def test_decisao_de_codigo_antes_da_rede(self):
        body = """
$inst=@{pasta='C:\\Teste'}
$script:VERSAO_INSTALADOR='8.30.11'
$script:SetupSemRede=$false
$script:CascataVeioDe=''
$script:aplicou=$false
function VersaoDaPasta {return '8.30.9'}
function Registrar {}
function DescreverUnidade {return 'fixture'}
function VersaoPublicada {throw 'consultou release'}
function HaRede {throw 'consultou a rede'}
function ConfirmarSeRetrocede {return $true}
function PerguntarSeProcessando {return $true}
function RodarAtualizador {param($p,$flags) if ($flags -contains '-SoDecidir') {return 0}
 if ($flags -notcontains '-SomenteLocal') {throw 'modo de galeria incorreto'}; $script:aplicou=$true; return 0}
function FecharJanelasDoApp {return 0}
function AcharInstalacao {return $inst}
function PintarEstado {}
$r=AtualizarApp $inst
@{resultado=$r;aplicou=$script:aplicou}|ConvertTo-Json -Compress
"""
        self.assertEqual(ps_run(body, ['AtualizarApp','MaisNovaQue','ComoNumero']),
                         {'resultado':'codigo','aplicou':True})

    def test_componente_que_nao_veio_nao_segura_o_codigo(self):
        """Sem internet e sem a pasta do complemento, só o código é trocado; a mesma versão, rodada de novo, traz o que faltou."""
        body = """
Add-Type -AssemblyName System.Windows.Forms
$inst=@{pasta='C:\\Teste'}
$script:VERSAO_INSTALADOR='10.2'; $script:FASE=''; $script:AQUI='C:\\Setup\\programa\\packager'
$script:SetupSemRede=$false; $script:CascataVeioDe=''; $script:TesteLocal=$false
function VersaoDaPasta {return $script:instalada}
function Registrar($t,$n) { if ($n -in 'alerta','erro') { $script:log+=$t } }
function DescreverUnidade {return 'fixture'}
function PacoteComCodigoOriginal {return $false}
function HaRede {return $true}
function AlcancaOrigemDoPacote {return $true}
function ConfirmarSeRetrocede {return $true}
function PerguntarSeProcessando {return $true}
function Test-Path {param($LiteralPath,$PathType) return $LiteralPath -notlike '*_motor_comecou.txt'}
function Rodar-PatchSuite($py,$op) { $script:pedidos+=($op -contains '--rede'); return $script:patch }
function RodarAtualizador {param($p,$flags)
 $script:chamadas+=($flags -join ' ')
 if ($flags -notcontains '-SoDecidir') {return 0}
 if ($flags -contains '-SemAdicionais') {return $script:soCodigo}
 if ($script:patch -eq 0 -and $script:pedidos.Count) {return 0}
 return 3}
function FecharJanelasDoApp {return 0}
function AcharInstalacao {return $inst}
function PintarEstado {}
ConvertTo-Json -Compress -Depth 4 @(foreach ($c in @(@('10.1.2',0,0),@('10.1.2',2,0),@('10.2',0,0),@('10.1.2',2,3),@('10.1.2',3,0))) {
 $script:instalada=$c[0]; $script:patch=$c[1]; $script:soCodigo=$c[2]
 $script:log=@(); $script:chamadas=@(); $script:pedidos=@()
 $r=AtualizarApp $inst
 @{fim=$r;ultima=$script:chamadas[-1];pediu=$script:pedidos.Count;log=$script:log.Count}
})
"""
        com, sem, mesma, quebrada, outra = ps_run(body, ['AtualizarApp', 'MaisNovaQue', 'ComoNumero'])
        self.assertEqual((com['fim'], com['ultima'], com['pediu']), ('codigo', '-SemPerguntar -SomenteLocal', 1))
        self.assertEqual((sem['fim'], sem['ultima'], sem['log']), ('codigo', '-SemPerguntar -SomenteLocal -SemAdicionais', 2))
        self.assertEqual((mesma['fim'], mesma['pediu'], '-SemAdicionais' in mesma['ultima']), ('codigo', 1, False))
        self.assertEqual((quebrada['fim'], quebrada['ultima']), ('erro', '-SoDecidir -SemPerguntar -SemAdicionais'))
        self.assertEqual((outra['fim'], '-SemAdicionais' in outra['ultima']), ('tudo', False))

    def test_recibo_igual_e_requisitos_divergentes(self):

        import patch_bundle
        with tempfile.TemporaryDirectory() as tmp, patch.dict(patch_bundle.APROVADOS, clear=True):
            station = Path(tmp)
            (station / 'python').mkdir()
            (station / 'python/python.exe').touch()
            (station / 'entrega.txt').write_text('PROJETO=LOCAL_SUITE\nVERSAO=8.30.9\n')
            stamp = dict(requisitos.calcular(ROOT), versao='8.30.9')
            (station / '_requisitos.json').write_text(json.dumps(stamp))
            self.assertEqual(requisitos.comparar_estacao(str(ROOT), tmp), (True, []))
            for bad in (dict(stamp, impressao='outro'), dict(stamp, versao='8.30.8')):
                (station / '_requisitos.json').write_text(json.dumps(bad))
                self.assertFalse(requisitos.comparar_estacao(str(ROOT), tmp)[0])

    def test_selecao_nativa_confere_produto_versao_e_arquivo(self):
        with tempfile.TemporaryDirectory() as tmp:
            station = Path(tmp)
            (station / 'entrega.txt').write_text('PROJETO=LOCAL_SUITE\nVERSAO=8.30.9\n')
            path = station / 'candidato.zip'
            for ver,product,extra,ok in [('8.30.11','LOCAL_SUITE','',True),('8.30.9','LOCAL_SUITE','',False),
                                          ('8.30.1','LOCAL_SUITE','',False),('8.30.11','OUTRO','',False),
                                          ('8.30.11','LOCAL_SUITE','../arquivo',False)]:
                with ZipFile(path,'w') as z:
                    for key in offline.OBRIGATORIOS:
                        z.writestr(key, f'PROJETO={product}\nPRODUTO=RADIOTERAPIA_AI_LOCAL_SUITE\nVERSAO={ver}\n'
                                   if key==offline.ENTREGA else '')
                    if extra: z.writestr(extra,'')
                with self.subTest(ver=ver,product=product,extra=extra):
                    if ok: self.assertEqual(offline.conferir(path, station, station/'out'), ('8.30.9',ver))
                    else:
                        with self.assertRaises(ValueError): offline.conferir(path, station, station/'out')

    def test_zip_local_em_fluxo_sem_rede_sem_sondagem(self):
        import hashlib
        import io
        import shutil
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from radai_watcher import PortaoDoHost
        app = FastAPI()
        app.add_middleware(PortaoDoHost, porta=8765, estado=app.state)
        with patch.object(update, 'limpar_o_baixado'):
            update.montar(app)
        base = 'http://127.0.0.1:8765'
        headers = {'origin': base, 'content-type': 'application/zip', 'x-radai-setup': 'local-zip',
                   'x-radai-idioma': 'fr'}
        pacote = io.BytesIO()
        with ZipFile(pacote, 'w') as z:
            for chave in offline.OBRIGATORIOS:
                z.writestr(chave, ('PROJETO=LOCAL_SUITE\nPRODUTO=RADIOTERAPIA_AI_LOCAL_SUITE\nVERSAO=8.30.11\n'
                                  if chave == offline.ENTREGA else ''))
            z.writestr('exemplo.bin', bytes(17 * 1024**2))
        dados = pacote.getvalue()
        sha = hashlib.sha256(dados).hexdigest()
        with tempfile.TemporaryDirectory() as tmp, TestClient(app, base_url=base, client=('127.0.0.1',1234)) as c:
            raiz = Path(tmp)
            (raiz/'entrega.txt').write_text('PROJETO=LOCAL_SUITE\nVERSAO=8.30.9\n')
            (raiz/'python').mkdir()
            (raiz/'python/python.exe').touch()
            (raiz/'radai_lancador.py').touch()
            url = '/api/setup-offline/pacote'

            def receber(programa, pasta, digest):
                self.assertEqual(programa, tmp)
                self.assertEqual(digest, sha)
                self.assertEqual((Path(pasta)/'setup.zip').stat().st_size, len(dados))
                shutil.rmtree(pasta)
                return {'ativo': True}
            with patch.object(update, 'pasta_do_programa', return_value=tmp), patch.object(
                    update, 'o_que_segura', return_value=None), patch.object(offline, 'confirmar', return_value=True) as confirma, patch.object(
                    update, 'abrir_setup_offline', side_effect=receber) as abre:
                self.assertEqual(c.post('/api/setup-offline',json={'acao':'abrir'}).status_code,404)
                for err in ({'origin': 'http://localhost:8765'}, {'sec-fetch-site':'cross-site'},
                            {'x-radai-setup':'x'}, {'content-type':'application/json'}):
                    self.assertEqual(c.post(url,headers=dict(headers,**err),content=b'abc').status_code,403)
                self.assertEqual(c.post(url,headers=headers,content=b'abc').status_code,422)
                self.assertEqual(c.post(url,headers=dict(headers,**{'content-length':'16'}),content=b'abc').status_code,400)
                with patch.object(shutil,'disk_usage',return_value=Mock(free=0)):
                    self.assertEqual(c.post(url,headers=headers,content=dados).status_code,507)
                self.assertEqual(c.post(url,headers=dict(headers,**{'content-length':str(offline.MAX_ZIP+1)}),
                                        content=b'x').status_code,413)
                with patch.dict(update._CTX,recebendo_setup=True):
                    self.assertEqual(c.post(url,headers=headers,content=b'abc').status_code,409)
                self.assertFalse(confirma.called or abre.called)
                confirma.return_value=False
                self.assertEqual(c.post(url,headers=headers,content=dados).json(),{'cancelado':True})
                self.assertFalse(abre.called)
                confirma.return_value=True
                r=c.post(url,headers=headers,content=dados)
                self.assertEqual((r.status_code,r.json()),(200,{'versao':'8.30.11','sha256':sha}))
                confirma.assert_called_with('8.30.9','8.30.11',sha,'fr')
                self.assertEqual(abre.call_count,1)
                self.assertFalse(update._offline_ativo())

    def test_reconfere_digest_antes_de_extrair_e_preserva_runtime(self):
        import hashlib
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'entrega.txt').write_text('PROJETO=LOCAL_SUITE\nVERSAO=8.30.9\n')
            for digest_correto in (True, False):
                etapa=root/('temp-'+str(digest_correto))
                etapa.mkdir()
                zip_path=etapa/'setup.zip'
                with ZipFile(zip_path,'w') as z:
                    for k in offline.OBRIGATORIOS:
                        z.writestr(k,'PROJETO=LOCAL_SUITE\nPRODUTO=RADIOTERAPIA_AI_LOCAL_SUITE\nVERSAO=8.30.11\n'
                                   if k==offline.ENTREGA else '')
                digest=hashlib.sha256(zip_path.read_bytes()).hexdigest()
                if digest_correto:
                    self.assertEqual(offline.preparar(tmp,str(etapa),digest),
                                     (str(etapa/'extraido'/'programa'), '8.30.9', '8.30.11'))
                    self.assertFalse(zip_path.exists())
                else:
                    with self.assertRaises(ValueError):
                        offline.preparar(tmp,str(etapa),'0'*64)
                    self.assertFalse((etapa/'extraido').exists())

    def test_arraste_chama_o_atualizador_com_o_sinal_e_sem_rede(self):
        self._fluxo('codigo')

    def test_arraste_exige_pacote_abre_interface_sem_rede(self):
        self._fluxo('pacote')

    def test_sem_prontidao_nao_fecha_motor(self):
        for modo in ('codigo','pacote'):
            self._fluxo(modo, pronto=False)

    def test_ocupacao_durante_conferencia_preserva_motor(self):
        self._fluxo('codigo', ocupado=True)

    def test_decisao_inconclusiva_preserva_motor(self):
        self._fluxo(None)

    def _fluxo(self, modo, pronto=True, ocupado=False):
        from contextlib import ExitStack
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            def mock(obj, nome, **kw):
                return stack.enter_context(patch.object(obj, nome, **kw))
            stack.enter_context(patch.dict(update._E, etapa=update.LIVRE))
            stack.enter_context(patch.dict(update._CTX, porta=8876, segurei=False))
            mock(offline,'preparar',return_value=('origem','9.0','9.1'))
            mock(update,'decidir',return_value=(modo,'teste'))
            mock(update,'campo_da_entrega',return_value='9.0')
            mock(update,'_impedimento_offline',return_value='ocupado' if ocupado else None)
            mock(update,'_segurar_a_fila')
            mock(update.threading,'Thread')
            mock(update,'esperar_atualizador_pronto',return_value=pronto)
            processo=Mock(pid=810, radai_resultado_pronto='saiu')
            processo.poll.return_value=None
            abrir=mock(update,'lancar_atualizador',return_value=processo)
            interface=mock(update,'lancar_preparador',return_value=processo)
            fechar=mock(update,'_encerrar_o_motor')
            import radai_pulso
            mock(radai_pulso,'poupar')
            mock(radai_pulso,'poupar_enquanto_vivo')
            resp=update.abrir_setup_offline('instalada',tmp,'teste')
            if ocupado or not modo or not pronto:
                self.assertIn('erro',resp)
                fechar.assert_not_called()
                if ocupado or not modo:
                    abrir.assert_not_called()
                    interface.assert_not_called()
            elif modo=='codigo':
                self.assertEqual(resp['modo'], modo)
                abrir.assert_called_once_with('origem','instalada',update.os.getpid(),offline=True)
                fechar.assert_called_once_with(8876)
                interface.assert_not_called()
            else:
                self.assertEqual(resp['modo'], modo)
                interface.assert_called_once_with('origem','instalada','9.0',offline=True)
                abrir.assert_not_called()
                fechar.assert_not_called()

    def test_aceite_anterior_migra_sem_trocar_data_ou_recriar_decisao(self):
        ps = (ROOT/'packager'/'TERMOS_SUITE.ps1').resolve()
        self.assertEqual(ps.read_bytes(),(ROOT/'app'/'maintenance'/'TERMOS_SUITE.ps1').read_bytes())
        cat = (ROOT/'app'/'data'/'licencas_suite.json').resolve()
        with tempfile.TemporaryDirectory() as tmp:
            body = r"""
$script:teste='__TMP__'
$fonte=[IO.File]::ReadAllText('__PS__').Replace("[Environment]::GetFolderPath('LocalApplicationData')",'$script:teste')
if ($fonte -match 'GetFolderPath') {throw 'perfil externo'}
. ([scriptblock]::Create($fonte))
function UsuarioDosTermos {return $script:operador}
$script:operador='QA'
$arquivo='__CAT__'
foreach($perfil in 'full','lung-rt','plugin-neuro') {
 $c=Ler-CatalogoSuite $arquivo $perfil
 $recibo=Gravar-DecisaoSuite $c @($c.opcionais.Keys)
 $antigo=Join-Path $script:teste ('Radioterapia.AI\LocalSuite\Termos\instalador\'+$perfil+'\vigente\LICENCAS_COMPONENTES.json')
 [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($antigo))
 [IO.File]::Move($recibo,$antigo)
 $original=[IO.File]::ReadAllText($antigo)
 $script:operador='QA-OUTRO'
 if (Obter-ReciboVigente $arquivo $perfil) {throw 'operador incorreto'}
 $script:operador='QA'
 $ctx=@(ContextosDosTermos @($c))
 if ($perfil -eq 'full') {
   if (-not (RecibosDosContextos $ctx)) {throw 'migração de contexto'}
   if ($ctx[0].recibo -ne $recibo) {throw 'destino incorreto'}
 }
 if ((Obter-ReciboVigente $arquivo $perfil) -ne $recibo) {throw 'sem migração'}
 if (-not (Testar-ReciboInstalador $recibo $c)) {throw 'recibo inválido'}
 if ([IO.File]::ReadAllText($antigo) -cne $original) {throw 'origem alterada'}
 $a=$original | ConvertFrom-Json
 $b=[IO.File]::ReadAllText($recibo) | ConvertFrom-Json
 if ($a.utc -ne $b.utc -or @(Compare-Object @($a.omitidos) @($b.omitidos)).Count) {throw 'seleção ou data alterada'}
 [IO.File]::WriteAllText($recibo,'{}')
 if (Obter-ReciboVigente $arquivo $perfil) {throw 'recibo inválido foi ignorado'}
}
@{ok=$true}|ConvertTo-Json -Compress
"""
            for tag, path in [('__TMP__', tmp), ('__PS__', ps), ('__CAT__', cat)]:
                body=body.replace(tag,str(path).replace("'","''"))
            self.assertTrue(ps_run(body,['PerfilParaTermos'])['ok'])

    def test_bundle_abaixo_do_minimo_nao_pode_receber_so_codigo(self):
        with tempfile.TemporaryDirectory() as tmp:
            station=Path(tmp)
            (station/'entrega.txt').write_text('PROJETO=LOCAL_SUITE\nVERSAO=8.30.9\n')
            (station/'python').mkdir()
            (station/'python/python.exe').touch()
            (station/'_requisitos.json').write_text(json.dumps(dict(requisitos.calcular(ROOT),versao='8.30.9')))
            r={'schema':'local-suite/resource-package/1','component':'principal','version':'1.0'}
            (station/'pacote.json').write_text(json.dumps(r))
            self.assertFalse(requisitos.comparar_estacao(str(ROOT),tmp)[0])


if __name__=='__main__':unittest.main()
