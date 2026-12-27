"""Patch adicional nas Configurações: as rotas locais e a tela, no navegador, com respostas fictícias."""
import io, json, os, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
sys.path.insert(0, str(Path(__file__).absolute().parent))
import _componentes
_componentes.ligar_caminho()
import _cleanup
_cleanup.adotar_prefixo('radai_patch_tela_')
BASE = Path(_cleanup.temporaria('radai_patch_tela_'))
os.environ['RADAI_CALIB_DIR'] = str(BASE / 'calib')
os.environ['RADAI_REGISTRO_DIR'] = str(BASE / 'registro')
os.environ['RADAI_NAVEGADOR'] = '0'
from fastapi import FastAPI
from fastapi.testclient import TestClient
import radai_atualizar
import radai_config
import radai_patch_adicional as motor
import radai_patch_tela as T
import radai_plugin_bootstrap as plugins
import radai_plugin_setup as externo
import radai_queue_state as fila

LIVRE = {'active': False, 'pending': 0}


class Rotas(unittest.TestCase):
    def trocar(self, alvo, nome, valor):
        p = patch.object(alvo, nome, valor)
        p.start()
        self.addCleanup(p.stop)

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(dir=BASE))
        self.fila, self.neuro_aceito, self.gravados, self.lancados, self.devolvidas = dict(LIVRE), False, [], [], []
        self.trocar(externo, 'install_queue_status', lambda: self.fila)
        self.trocar(plugins, 'accepted', lambda root: self.neuro_aceito)
        self.trocar(radai_atualizar, 'etapa', lambda: radai_atualizar.LIVRE)
        self.trocar(fila, 'fechando_ao_fim', lambda: False)
        self.trocar(fila, 'reservar_manutencao_ociosa', lambda: True)
        self.trocar(fila, 'pedir_fechar_ao_fim', self.devolvidas.append)
        self.envio = True
        self.trocar(radai_config, 'envio_externo', lambda caminho=None: self.envio)
        teste = self

        class Falso:
            def __init__(self, root, porta, encerrar, plugin_id):
                self.dados = (root, porta, plugin_id)

            def launch(self, plano):
                if teste.erro:
                    raise teste.erro
                teste.lancados.append((self.dados, plano))
                return {'ok': True, 'scheduled': True}
        self.erro = None
        self.trocar(externo, 'ExternalInstaller', Falso)
        app = FastAPI()
        app.state.radai_reabertura = {'encerrar': lambda: None}
        app.state.neuro_plugin_entry = {'update_provider': type('P', (), {'accept_consent': staticmethod(self.aceite)})}
        self.entry = T.montar(app, {'suite_root': self.root, 'port': 8781})

        async def da_estacao(scope, receive, send):
            await app(dict(scope, client=(self.cliente, 5000)) if scope['type'] == 'http' else scope, receive, send)
        self.cliente = '127.0.0.1'
        self.api = TestClient(da_estacao, base_url='http://127.0.0.1:8781')
        self.cab = {'origin': 'http://127.0.0.1:8781', 'x-patch-token': self.entry['token']}

    def aceite(self, dados):
        if not dados.get('accepted'):
            raise ValueError('sem aceite')
        self.gravados.append('neuro-rt')

    def pedir(self, **corpo):
        return self.api.post('/api/patch-adicional/instalar', json=dict({'itens': list(motor.ITENS), 'aceites': {
            'neuro-rt': {'accepted': True}}}, **corpo), headers=self.cab)

    def test_so_a_propria_tela_desta_maquina(self):
        self.assertEqual(self.api.post('/api/patch-adicional/instalar', json={'itens': ['pelve-c19']}).status_code, 403)
        self.assertEqual(self.api.post('/api/patch-adicional/instalar', json={'itens': ['pelve-c19']},
                                       headers=dict(self.cab, origin='http://outro.site')).status_code, 403)
        self.assertEqual(self.api.get('/api/patch-adicional', headers={'sec-fetch-site': 'cross-site'}).status_code, 403)
        self.cliente = '10.0.0.7'
        self.assertEqual(self.api.get('/api/patch-adicional').status_code, 403)
        self.assertEqual(self.pedir().status_code, 403)
        self.assertEqual(self.lancados, [])

    def test_baixa_o_que_foi_pedido_e_grava_o_aceite_que_falta(self):
        r = self.pedir()
        self.assertEqual((r.status_code, r.json()['scheduled']), (200, True))
        self.assertEqual(self.gravados, ['neuro-rt'])
        self.assertEqual(self.lancados, [((self.root, 8781, 'patch-adicional'), {'itens': list(motor.ITENS)})])
        self.assertTrue(self.api.get('/api/patch-adicional').json()['preparando'])
        self.assertEqual(self.pedir().status_code, 409, 'um clique repetido não abre dois instaladores')
        self.assertEqual(self.devolvidas, [], 'com o instalador aberto, a fila segue reservada')

    def test_aceite_ja_gravado_nao_se_repete(self):
        self.neuro_aceito = True
        self.assertEqual(self.pedir(aceites={}).status_code, 200)
        self.assertEqual(self.gravados, [])

    def test_sem_aceite_nada_comeca(self):
        r = self.pedir(aceites={})
        self.assertEqual((r.status_code, r.json()['detail']), (400, 'Leia e aceite os termos dos plugins.'))
        self.assertEqual(self.lancados, [])
        self.assertFalse(self.entry['preparando'])
        self.assertEqual(self.pedir(itens=['pelve-c19'], aceites={}).status_code, 200, 'as drenagens não têm termo próprio')

    def test_fila_ocupada_ou_a_espera(self):
        self.fila = {'active': True, 'pending': 0}
        self.assertEqual(self.pedir().status_code, 409)
        self.fila = {'active': False, 'pending': 2}
        self.assertEqual(self.pedir().status_code, 409)
        self.assertEqual(self.lancados, [])
        self.assertEqual(self.pedir(confirmar_fila=True).status_code, 200)

    def test_falha_ao_abrir_o_instalador_devolve_a_fila(self):
        self.erro = externo.SetupError('INSTALLER_NOT_READY', 'motivo')
        r = self.pedir()
        self.assertEqual((r.status_code, r.json()['detail']['code']), (400, 'INSTALLER_NOT_READY'))
        self.assertEqual(self.devolvidas, [False])
        self.erro = None
        self.assertEqual(self.pedir().status_code, 200)

    def test_pedido_fora_do_formato(self):
        for corpo in ({'itens': []}, {'itens': ['outro']}, {'itens': 'pelve-c19'}, {'aceites': []}, {'aceites': {'pelve-c19': {}}},
                      {'fonte': 'inventada'}, {'fonte': 7}):
            with self.subTest(corpo=corpo):
                self.assertEqual(self.pedir(**corpo).status_code, 400)
        self.assertEqual(self.lancados, [])

    def enviar(self, dado):
        return self.api.post('/api/patch-adicional/upload', content=dado, headers=dict(self.cab, **{'content-type': 'application/zip'}))

    def no_disco(self):
        return [p.read_bytes() for p in sorted((self.root / 'Plugins/PATCH ADICIONAL/staging/local-setup').glob('*/setup.zip'))]

    def test_sem_conexoes_externas_so_o_zip_instala(self):
        for recusa in (False, None):
            self.envio = recusa
            r = self.pedir()
            self.assertEqual((r.status_code, r.json()['detail']), (409, radai_config.FRASE_ENVIO_DESLIGADO))
        self.assertEqual((self.lancados, self.gravados, self.entry['preparando']), ([], [], False))
        self.assertFalse(self.api.get('/api/patch-adicional').json()['envio'])
        with patch.object(motor, 'itens_do', return_value=[{'id': 'pelve-c19'}]):
            fonte = self.enviar(b'conteudo').json()['fonte']
        self.assertEqual(self.pedir(fonte=fonte, itens=['pelve-c19']).status_code, 200)

    def test_estacao_compacta_nao_instala(self):
        self.assertTrue(self.api.get('/api/patch-adicional').json()['completa'])
        (self.root / 'suite-profile.json').write_text(json.dumps({'schema': 'local-suite/profile/1', 'profile': 'lung-rt'}))
        self.assertFalse(self.api.get('/api/patch-adicional').json()['completa'])
        for r in (self.pedir(), self.pedir(itens=['pelve-c19'], aceites={}), self.enviar(b'conteudo')):
            self.assertEqual((r.status_code, r.json()['detail']), (409, 'Disponível na Local Suite completa'))
        self.assertEqual((self.lancados, self.gravados), ([], []))

    def test_uma_copia_do_zip_por_vez(self):
        with patch.object(motor, 'itens_do', return_value=[{'id': 'pelve-c19'}]):
            for dado in (b'um', b'dois', b'tres'):
                fonte = self.enviar(dado).json()['fonte']
                self.assertEqual(self.no_disco(), [dado])
            self.assertEqual(self.api.post('/api/patch-adicional/descartar').status_code, 403)
            self.assertEqual(self.no_disco(), [b'tres'])
            self.assertEqual(self.api.post('/api/patch-adicional/descartar', headers=self.cab).status_code, 200)
            self.assertEqual(self.no_disco(), [])
            self.assertEqual(self.pedir(fonte=fonte, itens=['pelve-c19']).status_code, 400)
            fonte = self.enviar(b'quatro').json()['fonte']
            self.assertEqual(self.pedir(fonte=fonte, itens=['pelve-c19']).status_code, 200)
            self.api.post('/api/patch-adicional/descartar', headers=self.cab)
            self.assertEqual(self.no_disco(), [b'quatro'], 'o ZIP que o instalador externo está lendo fica')

    def test_zip_trazido(self):
        enviar = self.enviar
        with patch.object(motor, 'itens_do', side_effect=motor.PatchInvalido(motor.NAO_E_PATCH)):
            r = enviar(b'nada')
        self.assertEqual((r.status_code, r.json()['detail']['message']), (400, motor.NAO_E_PATCH))
        indice = io.BytesIO()
        with zipfile.ZipFile(indice, 'w') as z:
            z.writestr(motor.MANIFESTO, '[]')
        for ruim in (b'nada', indice.getvalue()):
            r = enviar(ruim)
            self.assertEqual((r.status_code, r.json()['detail']['message']), (400, motor.NAO_E_PATCH))
        with patch.object(motor, 'itens_do', return_value=[{'id': 'pelve-c19'}]):
            r = enviar(b'conteudo')
        self.assertEqual(r.json()['itens'], ['pelve-c19'])
        fonte = r.json()['fonte']
        self.assertEqual(self.pedir(fonte=fonte).status_code, 400, 'o ZIP não traz o NEURO RT')
        self.assertEqual(self.pedir(fonte=fonte, itens=['pelve-c19']).status_code, 200)
        plano = self.lancados[0][1]
        self.assertEqual((plano['itens'], Path(plano['path']).read_bytes()), (['pelve-c19'], b'conteudo'))
        self.assertTrue(Path(plano['path']).is_relative_to(self.root / 'Plugins/PATCH ADICIONAL/staging/local-setup'))


class Tela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        import radai_languages
        import radai_menu
        import radai_panel
        import radai_plugins_ui
        cls.pagina = radai_menu.aplicar(radai_languages.aplicar(radai_plugins_ui.config_page(radai_panel.PAGINA_CONFIG)), 'config')
        cls.idiomas = radai_languages.corpo_js()
        cls.motor = sync_playwright().start()
        cls.addClassCleanup(cls.motor.stop)
        chrome = Path(os.environ.get('RADAI_CHROME', r'C:\Program Files\Google\Chrome\Application\chrome.exe'))
        cls.nav = cls.motor.chromium.launch(headless=True, executable_path=str(chrome) if chrome.is_file() else None)
        cls.addClassCleanup(cls.nav.close)

    def setUp(self):
        self.neuro = {'weights': {'state': 'missing'}, 'consent': {'installation_accepted': False, 'policy': {
            'title': 'NEURO RT', 'version': '1.1', 'digest': 'n' * 64, 'clauses': [{'text': 'Cláusula de NEURO RT'}]}}}
        self.pelve = {'codigo': 'C19', 'estado': 'missing'}
        self.geral = {'token': 'TOKEN', 'preparando': False, 'fila': dict(LIVRE), 'anterior': None}
        self.upload = {'fonte': 'FONTE', 'itens': list(motor.ITENS)}
        self.pedidos, self.recusa, self.erros = [], None, []
        self.page = self.nav.new_page(locale='pt-BR', reduced_motion='reduce', viewport={'width': 1366, 'height': 900})
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(8000)
        self.page.add_init_script("localStorage.setItem('radai_idioma', 'pt-BR')")
        self.page.on('pageerror', lambda erro: self.erros.append(str(erro)))
        self.page.route('**/*', self.servir)

    def tearDown(self):
        self.assertEqual(self.erros, [])

    def servir(self, rota):
        pedido = rota.request
        caminho = urlsplit(pedido.url).path
        fixas = {'/api/plugins/neuro-rt': self.neuro,
                 '/api/setup-offline/pelve/estado': self.pelve, '/api/patch-adicional': self.geral}
        if caminho == '/config':
            return rota.fulfill(content_type='text/html; charset=utf-8', body=self.pagina)
        if caminho == '/radai-idiomas.js':
            return rota.fulfill(content_type='application/javascript; charset=utf-8', body=self.idiomas)
        if caminho.endswith('.js'):
            return rota.fulfill(content_type='application/javascript', body='')
        if caminho in fixas:
            return rota.fulfill(json=fixas[caminho])
        if caminho.startswith('/api/patch-adicional/'):
            self.pedidos.append((caminho.rsplit('/', 1)[1], pedido.headers.get('x-patch-token'), pedido.post_data_buffer))
            if self.recusa and caminho.endswith('instalar'):
                return rota.fulfill(status=409, json={'detail': self.recusa})
            return rota.fulfill(json=self.upload if caminho.endswith('upload') else {'ok': True, 'scheduled': True})
        return rota.fulfill(json={})

    def abrir(self, ancora='#ps_patch', pronto=True):
        self.page.goto('http://suite.test/config' + ancora)
        if pronto:
            self.page.wait_for_function("![...document.querySelectorAll('#patch-adicional output')].some(o => /Conferindo/.test(o.textContent))")

    def aceitar(self):
        for marca in self.page.locator('.ui-modal input[type=checkbox]').all():
            self.assertTrue(self.page.locator('#paConfirmar').is_disabled())
            marca.check()
        self.page.locator('#paConfirmar').click()

    def enviado(self):
        self.page.wait_for_function("/PowerShell/.test(document.querySelector('#paAviso').textContent)")
        return json.loads(self.pedidos[-1][2])

    def test_um_ladrilho_so_e_cada_item_dentro_dele(self):
        self.abrir('', pronto=False)
        self.assertEqual(self.page.locator('.plug-tile').all_inner_texts(), ['Patch adicional #1', 'THE FORGE · TCs'])
        self.assertEqual(self.pedidos, [])
        self.abrir()
        self.assertTrue(self.page.locator('#patch-adicional').is_visible())
        self.assertEqual(self.page.locator('#patch-adicional output').all_inner_texts(), ['Pesos não instalados'] * 2)
        for painel in ('ps_neuro', 'ps_pelve'):
            self.page.locator('#patch-adicional a[href="#%s"]' % painel).click()
            self.page.locator('#' + painel).wait_for(state='visible')
            self.assertFalse(self.page.locator('#patch-adicional').is_visible())
            self.assertEqual(self.page.locator('.plug-tile[aria-expanded=true]').all_inner_texts(), ['Patch adicional #1'])
            self.page.locator('#%s .plug-voltar a' % painel).click()
            self.page.locator('#patch-adicional').wait_for(state='visible')
        self.page.locator('.plug-tile').first.click()
        self.assertFalse(self.page.locator('#patch-adicional').is_visible())
        self.abrir('#ps_neuro', pronto=False)
        self.assertTrue(self.page.locator('#ps_neuro').is_visible())

    def test_baixar_pede_o_aceite_e_envia_so_o_que_falta(self):
        self.pelve['estado'] = 'ready'
        self.abrir()
        self.page.locator('#paBaixar').click()
        self.page.locator('.ui-modal').wait_for()
        texto = self.page.locator('.ui-modal').inner_text()
        for trecho in ('NEURO RT', 'Cláusula de NEURO RT'):
            self.assertIn(trecho, texto)
        self.assertNotIn('Drenagens', texto)
        self.aceitar()
        corpo = self.enviado()
        self.assertEqual(corpo['itens'], ['neuro-rt'])
        self.assertEqual(corpo['aceites'], {'neuro-rt': {'accepted': True, 'version': '1.1', 'digest': 'n' * 64}})
        self.assertNotIn('fonte', corpo)
        self.assertEqual([p[:2] for p in self.pedidos], [('instalar', 'TOKEN')])
        self.assertTrue(self.page.locator('#paBaixar').is_disabled() and self.page.locator('#paSoltar').is_disabled())

    def test_cancelar_nao_instala(self):
        self.abrir()
        self.page.locator('#paBaixar').click()
        self.page.locator('.ui-modal .pi-actions .ui-bt').first.click()
        self.page.wait_for_function("!document.querySelector('#paBaixar').disabled")
        self.assertEqual(self.pedidos, [])

    def test_zip_arrastado(self):
        self.neuro['consent']['installation_accepted'] = True
        self.upload['itens'] = ['pelve-c19']
        self.abrir()
        self.page.locator('#paSoltar').evaluate("""el => {
            const dt = new DataTransfer(); dt.items.add(new File(['conteudo'], 'nome trocado.ZIP'));
            el.dispatchEvent(new DragEvent('drop', {bubbles:true, dataTransfer:dt}));}""")
        self.aceitar()
        corpo = self.enviado()
        self.assertEqual(self.pedidos[0], ('upload', 'TOKEN', b'conteudo'))
        self.assertEqual((corpo['fonte'], corpo['itens'], corpo['aceites']), ('FONTE', ['pelve-c19'], {}))

    def soltar(self):
        self.page.locator('#paSoltar').evaluate("""el => {
            const dt = new DataTransfer(); dt.items.add(new File(['conteudo'], 'patch.zip'));
            el.dispatchEvent(new DragEvent('drop', {bubbles:true, dataTransfer:dt}));}""")

    def test_zip_cancelado_sai_do_disco(self):
        self.abrir()
        self.soltar()
        self.page.locator('.ui-modal .pi-actions .ui-bt').first.click()
        self.page.wait_for_function("!document.querySelector('#paBaixar').disabled")
        self.assertEqual([p[:2] for p in self.pedidos], [('upload', 'TOKEN'), ('descartar', 'TOKEN')])

    def test_sem_conexoes_externas_avisa_antes_do_termo(self):
        self.geral['envio'] = False
        self.abrir()
        self.page.locator('#paBaixar').click()
        self.page.wait_for_function("/Conexões externas desligadas/.test(document.querySelector('#paErro').textContent)")
        self.assertEqual((self.page.locator('#paConfirmar').count(), self.pedidos), (0, []))
        self.soltar()
        self.page.locator('#paConfirmar').wait_for()

    def test_estacao_compacta_diz_e_nao_oferece(self):
        self.geral['completa'] = False
        self.abrir()
        self.page.wait_for_function("document.querySelector('#paAviso').textContent === 'Disponível na Local Suite completa'")
        self.assertTrue(self.page.locator('#paBaixar').is_disabled() and self.page.locator('#paSoltar').is_disabled())

    def test_sem_o_estado_de_um_item_nao_pede_termo(self):
        self.neuro['weights'] = {}
        self.abrir(pronto=False)
        self.page.wait_for_function("!document.querySelector('#paBaixar').disabled")
        self.page.locator('#paBaixar').click()
        self.page.wait_for_function("/Não foi possível conferir os pesos/.test(document.querySelector('#paErro').textContent)")
        self.assertEqual((self.page.locator('#paConfirmar').count(), self.pedidos), (0, []))

    def test_tudo_instalado_nao_oferece_nada(self):
        self.neuro['weights']['state'] = self.pelve['estado'] = 'ready'
        self.abrir()
        self.page.wait_for_function("document.querySelector('#paAviso').textContent === 'Tudo instalado.'")
        self.assertTrue(self.page.locator('#paBaixar').is_disabled() and self.page.locator('#paSoltar').is_disabled())

    def test_fila_e_recusas_aparecem_na_tela(self):
        self.geral['fila'] = {'active': True, 'pending': 0}
        self.geral['anterior'] = {'ok': False, 'error_code': 'INSTALL_FAILED', 'log': 'Plugins/PATCH ADICIONAL/x/progress.log'}
        self.abrir()
        erro = self.page.locator('#paErro')
        erro.wait_for()
        self.assertIn('progress.log', erro.inner_text())
        self.page.locator('#paBaixar').click()
        self.page.wait_for_function("/Encerre os processamentos/.test(document.querySelector('#paErro').textContent)")
        self.geral['fila'] = {'active': False, 'pending': 3}
        self.recusa = 'Encerre os processamentos antes de instalar.'
        self.page.locator('#paBaixar').click()
        self.page.get_by_text('Há itens aguardando na fila. Confirme antes de instalar.').wait_for()
        self.page.locator('.pnl-bts .ui-bt.pri').click()
        self.page.locator('#paConfirmar').wait_for()
        self.aceitar()
        self.page.wait_for_function("/Encerre os processamentos/.test(document.querySelector('#paErro').textContent)")
        self.assertTrue(json.loads(self.pedidos[-1][2])['confirmar_fila'])
        self.assertFalse(self.page.locator('#paBaixar').is_disabled())

    def test_a_tela_esta_traduzida(self):
        for codigo, titulo, botao in (('en', 'Add-on patch #1', 'Everything is installed.'), ('ar', 'التصحيح الإضافي #1', 'كل شيء مثبّت.')):
            self.neuro['weights']['state'] = self.pelve['estado'] = 'ready'
            self.page.add_init_script("localStorage.setItem('radai_idioma', '%s')" % codigo)
            self.page.goto('http://suite.test/config?%s#ps_patch' % codigo)
            self.page.wait_for_function("t => document.querySelector('#paAviso').textContent === t", arg=botao)
            self.assertEqual(self.page.locator('.plug-tile').first.inner_text(), titulo)


if __name__ == '__main__':
    unittest.main()
