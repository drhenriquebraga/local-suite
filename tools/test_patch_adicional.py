import json, os, re, subprocess, sys, tempfile, time, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).absolute().parent))
import _componentes
_componentes.ligar_caminho()
import _cleanup
_cleanup.adotar_prefixo('radai_patch_adicional_')
BASE = Path(_cleanup.temporaria('radai_patch_adicional_'))
sys.path.insert(0, str(Path(__file__).absolute().parents[1] / 'build'))
import patch_adicional as M
import radai_patch_adicional as P
import radai_pelve_patch as pelve
import radai_plugin_bootstrap as plugins

PELVE = {'a/pesos.bin': (3, 'x', None)}


def zipar(caminho, membros, tipo=zipfile.ZIP_DEFLATED):
    with zipfile.ZipFile(caminho, 'w', tipo) as z:
        for nome, dado in membros.items():
            z.writestr(nome, dado)
    return caminho


class PatchAdicional(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp(dir=BASE))
        self.estacao = self.pasta / 'estacao'
        self.estacao.mkdir()
        catalogo = patch.object(pelve, 'catalogo', return_value=PELVE)
        catalogo.start()
        self.addCleanup(catalogo.stop)
        nomes = M._versoes()
        fontes = self.pasta / 'fontes'
        fontes.mkdir()
        self.avulsos = {
            'neuro-rt': zipar(fontes / nomes['neuro-rt'], {'raiz/release-manifest.json': json.dumps({'plugin_id': 'neuro-rt'}), 'raiz/n': b'n' * 9000}),
            'pelve-c19': zipar(fontes / nomes['pelve-c19'], {'a/pesos.bin': b'abc'})}
        self.fontes = fontes

    def juntar_sem_conferir_espaco(self):
        with patch.object(P.shutil, 'disk_usage', return_value=type('U', (), {'free': 10**12})()):
            return self.juntar()

    def juntar(self, **troca):
        return P.juntar(dict(self.avulsos, **troca), self.pasta / 'saida', log=lambda t: None)

    def test_junta_os_dois_num_zip_sem_nova_compressao(self):
        z = self.juntar()
        self.assertEqual(z.name, 'LOCAL_SUITE_PATCH_ADICIONAL_1.zip')
        indice = P.ler(z)
        self.assertEqual([i['id'] for i in indice['itens']], ['neuro-rt', 'pelve-c19'])
        with zipfile.ZipFile(z) as a:
            for i in indice['itens']:
                self.assertEqual(a.getinfo(i['arquivo']).compress_type, zipfile.ZIP_STORED)
                self.assertEqual(a.read(i['arquivo']), self.avulsos[i['id']].read_bytes())
        self.assertEqual([p.name for p in (self.pasta / 'saida').iterdir()], [z.name])
        self.assertEqual(P.identificar(z), 'adicional')

    def test_identifica_pelo_conteudo_e_recusa_o_resto(self):
        for item, f in self.avulsos.items():
            self.assertEqual(P.identificar(f), item)
        for membros in ({'qualquer.txt': 'x'}, {'release-manifest.json': json.dumps({'plugin_id': 'outro'})}, {'a/b/c/d/release-manifest.json': '{}'}):
            with self.subTest(membros=list(membros)), self.assertRaises(ValueError):
                P.identificar(zipar(self.pasta / 'x.zip', membros))
        with self.assertRaises(ValueError):
            self.juntar(**{'neuro-rt': self.avulsos['pelve-c19']})

    def test_zip_antigo_do_lung_rt_recebe_o_motivo_nas_doze_linguas(self):
        with self.assertRaises(P.PatchInvalido) as erro:
            P.itens_do(zipar(self.pasta / 'antigo.zip', {'release-manifest.json': json.dumps({'plugin_id': 'lung-rt'})}))
        self.assertIn('saiu da Local Suite', str(erro.exception))
        from radai_plugin_setup_i18n import TABELA
        self.assertEqual([len(set(l)) for l in TABELA if l[0] == str(erro.exception)], [12])

    def test_indice_adulterado_e_recusado(self):
        z = self.juntar()
        with zipfile.ZipFile(z) as a:
            partes = {n: a.read(n) for n in a.namelist()}
        indice = json.loads(partes[P.MANIFESTO])
        casos = {
            'falta arquivo': ({k: v for k, v in partes.items() if not k.startswith('NEURO')}, indice),
            'sobra arquivo': (dict(partes, extra=b'1'), indice),
            'item desconhecido': (partes, dict(indice, itens=indice['itens'] + [dict(indice['itens'][0], id='novo-rt')])),
            'item repetido': (partes, dict(indice, itens=indice['itens'] + [indice['itens'][0]])),
            'esquema': (partes, dict(indice, schema='outro')),
            'tamanho': (partes, dict(indice, itens=[dict(i, tamanho=i['tamanho'] + 1) for i in indice['itens']]))}
        for nome, (membros, novo) in casos.items():
            with self.subTest(nome), self.assertRaises(P.PatchInvalido):
                P.ler(zipar(self.pasta / 'mau.zip', dict(membros, **{P.MANIFESTO: json.dumps(novo)}), zipfile.ZIP_STORED))
        fora = dict(indice, itens=[dict(indice['itens'][0], arquivo='../fora.zip')])
        with self.assertRaises(P.PatchInvalido):
            P.ler(zipar(self.pasta / 'mau.zip', {'../fora.zip': partes[indice['itens'][0]['arquivo']], P.MANIFESTO: json.dumps(fora)}, zipfile.ZIP_STORED))

    def test_indice_malformado_vira_recusa_legivel(self):
        bom = dict(id='neuro-rt', arquivo='n.zip', tamanho=3, sha256='a' * 64)
        indice = lambda *itens: json.dumps(dict(schema=P.ESQUEMA, itens=itens))
        self.assertEqual(P.itens_do(zipar(self.pasta / 'bom.zip', {'n.zip': 'abc', P.MANIFESTO: indice(bom)}, zipfile.ZIP_STORED)), [bom])
        casos = {'lista': '[]', 'nulo': 'null', 'fundo': '[' * 50000, 'item nulo': indice(None), 'id em lista': indice(dict(bom, id=['neuro-rt'])),
                 'mesmo arquivo em dois itens': indice(bom, dict(bom, id='pelve-c19'))}
        casos.update(('sem ' + c, indice({k: v for k, v in bom.items() if k != c})) for c in bom)
        casos.update((c + ' trocado', indice(dict(bom, **{c: v}))) for c, v in (('arquivo', ['n.zip']), ('tamanho', '3'), ('tamanho', True), ('sha256', 'z' * 64)))
        for nome, texto in casos.items():
            with self.subTest(nome), self.assertRaises(P.PatchInvalido):
                P.itens_do(zipar(self.pasta / 'mau.zip', {'n.zip': 'abc', P.MANIFESTO: texto}, zipfile.ZIP_STORED))
        for nome, manifesto in {'lista': '[]', 'nulo': 'null', 'texto': 'x', 'id em lista': '{"plugin_id": []}'}.items():
            with self.subTest('avulso ' + nome), self.assertRaises(P.PatchInvalido):
                P.itens_do(zipar(self.pasta / 'mau.zip', {'release-manifest.json': manifesto}))
        (self.pasta / 'nao.zip').write_bytes(b'nada' * 100)
        with self.assertRaises(P.PatchInvalido):
            P.itens_do(self.pasta / 'nao.zip')

    def test_instalador_recusa_indice_malformado_com_a_mesma_frase(self):
        casos = {'bom': json.dumps({'itens': [{'id': 'neuro-rt'}, {'id': 'pelve-c19'}]}), 'lista': '[]', 'texto': 'isto nao e json', 'sem itens': '{"itens": null}',
                 'item nulo': '{"itens": [null]}', 'item repetido': '{"itens": [{"id": "neuro-rt"}, {"id": "neuro-rt"}]}'}
        for n, texto in enumerate(casos.values()):
            zipar(self.pasta / ('caso%d.zip' % n), {P.MANIFESTO: texto})
        (self.pasta / ('caso%d.zip' % len(casos))).write_bytes(b'nada' * 100)
        zipar(self.pasta / ('caso%d.zip' % (len(casos) + 1)), {'release-manifest.json': '[]'})
        roteiro = self.pasta / 'roteiro.ps1'
        roteiro.write_text("""Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
function T([string]$Texto) { return 'RECUSA' }
. '%s'
foreach ($n in 0..%d) { try { @(Itens-DoPatchTrazido ('%s' -f $n)) -join '+' } catch { $_.Exception.Message } }
try { [void](Itens-DoPatchTrazido '%s') } catch { if ($_.Exception.Message -ne 'RECUSA') { 'OUTRO MOTIVO' } }
""" % (Path(__file__).absolute().parents[1] / 'packager' / 'PLUGIN_OPTIONS.ps1', len(casos) + 1, self.pasta / 'caso{0}.zip', self.pasta / 'ausente.zip'), encoding='utf-8-sig')
        saida = subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(roteiro)], capture_output=True, text=True, timeout=120)
        self.assertEqual(saida.stdout.split('\n')[:-1], ['neuro-rt+pelve-c19'] + ['RECUSA'] * (len(casos) + 1) + ['OUTRO MOTIVO'], saida.stderr)

    def test_peso_trocado_com_indice_coerente_nao_e_ativado(self):
        """O índice viaja no mesmo ZIP: quem troca o peso refaz o resumo. Vale a receita que mora no app."""
        import hashlib
        receita = {'a/pesos.bin': (3, hashlib.sha256(b'abc').hexdigest(), None)}
        with patch.object(pelve, 'catalogo', return_value=receita), patch.object(pelve, 'compativel', return_value=True):
            for dado, ok in ((b'abd', False), (b'abc', True)):
                self.avulsos['pelve-c19'] = zipar(self.fontes / 'pelve.zip', {'a/pesos.bin': dado}, zipfile.ZIP_STORED)
                z = P.juntar({'pelve-c19': self.avulsos['pelve-c19']}, self.pasta / 'saida', log=lambda t: None)
                self.assertEqual([i['ok'] for i in P.instalar(z, self.estacao)], [ok])
                self.assertEqual((self.estacao / 'modelos/pelve_c19/a/pesos.bin').exists(), ok)

    def instalar(self, z, falhas=(), termos='installer-v2', chamar=None):
        """Instala com os módulos de cada item trocados por espiões. `chamadas` guarda o conteúdo que chegou a cada um."""
        chamadas, eventos = [], []
        ler = lambda f: f.read() if hasattr(f, 'read') else Path(f).read_bytes()

        def plugin(raiz, selecao, progresso):
            linha = selecao['plugins'][0]
            self.assertEqual(selecao['terms_mode'], termos)
            origem = linha['source']
            chamadas.append((linha['id'], origem if origem == 'online' else
                             {p.relative_to(origem).as_posix(): p.read_bytes() for p in Path(origem).rglob('*') if p.is_file()}))
            return [{'id': linha['id'], 'ok': linha['id'] not in falhas, 'reason': 'motivo'}]

        def extrair(pacote, pasta, item, progress):
            pacote.extractall(pasta)
        with patch.object(plugins, 'install_selection', plugin), patch.object(plugins, '_extract', extrair), \
                patch.object(pelve, 'compativel', return_value=True), \
                patch.object(pelve, 'instalar', lambda f, e: chamadas.append(('pelve-c19', ler(f)))), \
                patch.object(pelve, 'montar', lambda pasta, rede, log: self.avulsos['pelve-c19']):
            fim = chamar(eventos.append) if chamar else P.instalar(z, self.estacao, eventos.append, termos)
        self.assertEqual([p.name for p in self.estacao.iterdir() if p.name.startswith(P.TEMPORARIA)], [], 'nada fica para trás')
        return fim, chamadas, eventos

    def dentro(self, item):
        with zipfile.ZipFile(self.avulsos[item]) as z:
            return {n: z.read(n) for n in z.namelist()}

    def test_instala_cada_item_com_o_proprio_modulo(self):
        fim, chamadas, eventos = self.instalar(self.juntar())
        self.assertEqual(fim, [{'id': i, 'ok': True} for i in P.ITENS])
        self.assertEqual(chamadas, [('neuro-rt', self.dentro('neuro-rt')), ('pelve-c19', self.avulsos['pelve-c19'].read_bytes())])
        self.assertTrue(all(e['plugin_id'] in P.ITENS for e in eventos))
        self.assertEqual([e['plugin_id'] for e in eventos if e['stage'] == 'complete'], list(P.ITENS))

    def test_pacote_avulso_de_antes_continua_servindo(self):
        for item, f in self.avulsos.items():
            trocado = f.rename(f.with_name('baixado (1) %s.zip' % item))
            self.avulsos[item] = trocado
            fim, chamadas, _ = self.instalar(trocado)
            self.assertEqual(fim, [{'id': item, 'ok': True}])
            self.assertEqual([c[0] for c in chamadas], [item])

    def test_pelo_app_instala_so_o_que_foi_pedido(self):
        z = self.juntar()
        plano = {'path': str(z), 'itens': ['pelve-c19']}
        fim, chamadas, eventos = self.instalar(z, termos='app', chamar=lambda ouvir: P.run_external(plano, ouvir, suite_root=self.estacao))
        self.assertEqual(fim, {'state': 'ready', 'active_version': str(P.NUMERO)})
        self.assertEqual([c[0] for c in chamadas], ['pelve-c19'])
        self.assertEqual({e['item'] for e in eventos}, {'Drenagens pélvicas'})
        plano = {'path': str(z), 'itens': ['neuro-rt', 'pelve-c19']}
        with self.assertRaisesRegex(P.PatchInvalido, 'NEURO RT: motivo'):
            self.instalar(z, falhas=('neuro-rt',), termos='app', chamar=lambda ouvir: P.run_external(plano, ouvir, suite_root=self.estacao))
        fim, chamadas, _ = self.instalar(None, termos='app', chamar=lambda ouvir: P.run_external({'itens': ['neuro-rt']}, ouvir, suite_root=self.estacao))
        self.assertEqual(chamadas, [('neuro-rt', 'online')])

    def test_estacao_compacta_recusa_antes_de_baixar(self):
        (self.estacao / 'suite-profile.json').write_text(json.dumps({'schema': 'local-suite/profile/1', 'profile': 'lung-rt'}))
        fim, chamadas, _ = self.instalar('online')
        self.assertEqual([(i['ok'], i['reason']) for i in fim], [(False, 'Disponível na Local Suite completa')] * 2)
        self.assertEqual(chamadas, [])

    def test_sobra_antiga_sai_e_a_de_agora_fica(self):
        velha, nova = self.estacao / (P.TEMPORARIA + 'velha'), self.estacao / (P.TEMPORARIA + 'nova')
        for pasta in (velha, nova):
            pasta.mkdir()
            (pasta / 'pesos.bin').write_bytes(b'x')
        ontem = time.time() - 25 * 3600
        os.utime(velha, (ontem, ontem))
        P._limpar_sobras(self.estacao)
        self.assertEqual((velha.exists(), nova.exists()), (False, True))

    def test_sobra_de_queda_sai_na_hora_e_a_que_tem_dono_fica(self):
        queda = self.estacao / (P.TEMPORARIA + 'queda')
        (queda / 'p').mkdir(parents=True)
        (queda / 'p' / 'pesos.bin').write_bytes(b'x')
        (queda / P.EM_USO).touch()
        with P._temporaria(self.estacao) as pasta:
            (pasta / 'pesos.bin').write_bytes(b'x')
            ontem = time.time() - 25 * 3600
            os.utime(pasta.parent, (ontem, ontem))
            P._limpar_sobras(self.estacao)
            self.assertFalse(queda.exists())
            self.assertTrue((pasta / 'pesos.bin').is_file())
        self.assertEqual(list(self.estacao.iterdir()), [])

    def test_sem_espaco_diz_quanto_falta(self):
        pouco = type('U', (), {'free': 10**6})()
        with patch.object(P.shutil, 'disk_usage', return_value=pouco):
            z = self.juntar_sem_conferir_espaco()
            fim, chamadas, _ = self.instalar(z)
        self.assertEqual(chamadas, [])
        self.assertTrue(all(not i['ok'] and 'reserve' in i['reason'] for i in fim))

    def test_o_numero_do_patch_e_um_so(self):
        raiz = Path(__file__).absolute().parents[1]
        for nome in ('packager/PACOTES_PORTATEIS.ps1', 'packager/prepare.ps1', 'packager/languages.json'):
            numeros = set(re.findall(r'[Pp]atch adicional #(\d+)|[Aa]dd-on patch #(\d+)', (raiz / nome).read_text(encoding='utf-8-sig')))
            self.assertEqual({a or b for a, b in numeros}, {str(P.NUMERO)}, nome)

    def test_falha_num_item_nao_impede_os_outros(self):
        fim, chamadas, eventos = self.instalar(self.juntar(), falhas=('neuro-rt',))
        self.assertEqual([i['ok'] for i in fim], [False, True])
        self.assertEqual(fim[0]['reason'], 'motivo')
        self.assertEqual([c[0] for c in chamadas], list(P.ITENS))

    def test_arquivo_corrompido_nao_chega_ao_instalador(self):
        z = self.juntar()
        i = P.ler(z)['itens'][0]
        with zipfile.ZipFile(z) as a:
            info = a.getinfo(i['arquivo'])
            inicio = info.header_offset + 30 + len(info.filename.encode())
        bruto = bytearray(z.read_bytes())
        onde = bruto.index(self.avulsos['neuro-rt'].read_bytes(), inicio) + 40
        bruto[onde] ^= 255
        z.write_bytes(bruto)
        fim, chamadas, _ = self.instalar(z)
        self.assertEqual([i['ok'] for i in fim], [False, True])
        self.assertIn('corrompido', fim[0]['reason'])
        self.assertNotIn('neuro-rt', [c[0] for c in chamadas])

    def test_online_pede_cada_item_a_sua_fonte(self):
        fim, chamadas, _ = self.instalar('online')
        self.assertTrue(all(i['ok'] for i in fim))
        self.assertEqual(chamadas[0], ('neuro-rt', 'online'))
        self.assertEqual(chamadas[1], ('pelve-c19', b'PK' + self.avulsos['pelve-c19'].read_bytes()[2:]))

    def test_montar_aproveita_o_que_existe_e_diz_o_que_falta(self):
        with patch.object(M, 'pastas', lambda saida, origem=None: [self.fontes]):
            z = M.montar(self.pasta / 'pronto', log=lambda t: None)
            self.assertEqual(len(P.ler(z)['itens']), 2)
            self.avulsos['neuro-rt'].unlink()
            with self.assertRaisesRegex(ValueError, 'NEURO RT'):
                M.montar(self.pasta / 'pronto2', log=lambda t: None)

    def test_montar_prepara_so_o_que_falta(self):
        import pacotes_portateis
        guardado = self.avulsos['neuro-rt'].read_bytes()
        self.avulsos['neuro-rt'].unlink()
        pedidos = []

        def preparar(itens, saida, estacao):
            pedidos.extend(itens)
            f = Path(saida) / 'NEURO_RT_OFFLINE_vX.zip'
            f.write_bytes(guardado)
            return [f]
        with patch.object(M, 'pastas', lambda saida, origem=None: [self.fontes]), patch.object(pacotes_portateis, 'preparar', preparar):
            z = M.montar(self.pasta / 'pronto', rede=True, log=lambda t: None)
        self.assertEqual(pedidos, ['neuro-rt'])
        self.assertEqual([i['id'] for i in P.ler(z)['itens']], list(P.ITENS))


if __name__ == '__main__':
    unittest.main()
