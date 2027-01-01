# -*- coding: utf-8 -*-
"""O 4D abre com o que o tomógrafo costuma exportar, e todo defeito vira uma frase que diz o que houve."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(os.getcwd())
sys.path[:0] = [str(RAIZ / 'app'), str(RAIZ / 'tools')]
import _componentes
_componentes.ligar_caminho()
import numpy as np
import pydicom
from pydicom.uid import generate_uid

import radai_lung as L
import radai_lung_4d as F
import radai_lung_screen as S
import serie_4d_sintetica as G

CFG = {'min_cortes': 5, 'maquina': 'TESTE', 'marcadores': {
    'claim': lambda *a: True, 'renovar': lambda *a: True, 'unclaim': lambda *a: None,
    'lock_e_meu': lambda *a: (True, 'TESTE'), 'has_marker': lambda *a: False, 'read_marker': lambda *a: {}}}
ORIGEM = {'origin': 'http://127.0.0.1:9010'}


class Abrir(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        casa = tempfile.TemporaryDirectory(prefix='radai_4d_', ignore_cleanup_errors=True)
        cls.addClassCleanup(casa.cleanup)
        cls.casa = Path(casa.name)

    def estudo(self, nome, **kw):
        pasta = self.casa / nome
        ids = G.estudo(pasta, **dict(dict(fases=(0, 30, 60), cortes=12, lado=32, cortes_das_outras=12), **kw))
        onde = {pydicom.dcmread(next(d.glob('*.dcm')), stop_before_pixels=True).SeriesInstanceUID: str(d)
                for d in pasta.iterdir() if d.is_dir()}
        return ids, [{'uid': u, 'pasta': onde.get(u, str(pasta))} for u in ids.values()], str(pasta)

    def abrir(self, nome, **kw):
        ids, linhas, pasta = self.estudo(nome, **kw)
        r = S._acao_local({'acao': 'carregar', 'modo': '4d', 'series': linhas, 'raiz': pasta}, CFG)
        return r, ids

    def fases(self, r):
        return [s['fase'] for s in r['series'] if s['papel'] == 'fase']

    def avisos(self, r):
        return ' '.join(m % tuple(v) for e in r['estudos'] for m, v in e['avisos'])

    def test_tudo_na_mesma_pasta_com_topograma_le_cada_arquivo_poucas_vezes(self):
        ids, linhas, pasta = self.estudo('juntas', juntas=True, topograma=True)
        n = len(list(Path(pasta).glob('*.dcm')))
        original, vezes = pydicom.dcmread, []
        with patch.object(pydicom, 'dcmread', lambda *a, **k: vezes.append(1) or original(*a, **k)):
            r = S._acao_local({'acao': 'carregar', 'modo': '4d', 'series': linhas, 'raiz': pasta}, CFG)
        self.addCleanup(S._acao_local, {'acao': 'fechar', 'ficha': r['ficha']}, CFG)
        self.assertLess(len(vezes), 3 * n)
        self.assertEqual([0, 30, 60], self.fases(r))
        self.assertEqual(['fase'] * 3 + ['media', 'completa'], [s['papel'] for s in r['series']])

    def test_numero_de_cortes_diferente_por_fase(self):
        r, _ = self.abrir('104a106', cortes=lambda i: 11 + i, espessura_mm=3.29)
        self.assertEqual([0, 30, 60], self.fases(r))
        self.assertTrue(all(s['regular'] and s['problema'] is None for s in r['series']))

    def test_corte_que_falta_na_fase_abre_e_avisa(self):
        furo = [i * 3.0 for i in range(14) if i not in (5, 9)]
        r, _ = self.abrir('furo', posicoes=furo)
        self.assertEqual([0, 30, 60], self.fases(r))
        self.assertTrue(all(s['problema'] is None for s in r['series']))
        self.assertEqual([False] * 3 + [True] * 2, [s['regular'] for s in r['series']])
        self.assertIn('Faltam cortes nestas fases: 0%, 30%, 60%', self.avisos(r))

    def test_serie_ruim_nao_derruba_as_outras(self):
        ids, linhas, pasta = self.estudo('ruim')
        ruim = Path(next(l['pasta'] for l in linhas if l['uid'] == ids['30']))
        arquivo = sorted(ruim.glob('*.dcm'))[1]
        ds = pydicom.dcmread(arquivo)
        ds.ImagePositionPatient = [*ds.ImagePositionPatient[:2], 0.0]
        ds.save_as(arquivo)
        r = S._acao_local({'acao': 'carregar', 'modo': '4d', 'series': linhas}, CFG)
        com = {s['fase']: s['problema'] for s in r['series'] if s['papel'] == 'fase'}
        self.assertIn('dois cortes na mesma posição', com[30][0])
        self.assertIsNone(com[0])
        self.assertIsNone(com[60])

    def test_numero_de_serie_vazio_e_contraste(self):
        r, _ = self.abrir('contraste', contraste=True, extra={'SeriesNumber': None})
        self.assertEqual([0, 30, 60], self.fases(r))

    def test_fase_que_falta_e_fase_repetida(self):
        fases = (0, 10, 20, 30, 50, 60, 70, 80, 90)
        r, _ = self.abrir('falta', fases=fases, cortes=6)
        self.assertIn('Faltam fases neste 4D: 40%', self.avisos(r))
        ids, linhas, pasta = self.estudo('repetida')
        primeira = pydicom.dcmread(next(Path(linhas[0]['pasta']).glob('*.dcm')), stop_before_pixels=True)
        copia = os.path.join(pasta, 'copia')
        uid = G.escrever(copia, G.descricao_da_fase(0), primeira.StudyInstanceUID, primeira.FrameOfReferenceUID, 0, 50, 9, 32)
        r = S._acao_local({'acao': 'carregar', 'modo': '4d', 'series': linhas + [{'uid': uid, 'pasta': copia}]}, CFG)
        zeros = [s for s in r['series'] if s['fase'] == 0]
        self.assertEqual([(12, True), (9, False)], [(s['cortes'], s['marcada']) for s in zeros])
        self.assertIn('Fase repetida', zeros[1]['nota'][0])

    def test_inspiracao_e_expiracao_sao_fases_diferentes(self):
        nomes = ['4D 50%% %s' % x for x in ('In', 'Ex')] + ['4D 0% In', '4D 100% In', '4D 25% Ex']
        series = [{'fase_respiratoria': F.fase_respiratoria({'SeriesDescription': n}), 'sentido': F.sentido_da_fase({'SeriesDescription': n}),
                   'papel': 'fase', 'desc': n, 'referencial': 'R', 'cortes': 10, 'arquivos': [('a', 0), ('b', 30)]} for n in nomes]
        fora, avisos = F.organizar(series)
        self.assertEqual(['0% In', '50% In', '100% In', '50% Ex', '25% Ex'], [F.rotulo_da_fase(s) for s in fora])
        self.assertTrue(all(s['marcada'] for s in fora))
        self.assertFalse([a for a in avisos if 'mais de uma' in a[0]])

    def test_todas_as_fases_com_vao_tocam_no_cine(self):
        posicoes = [105 + i * 3.0 for i in range(24) if i not in (8, 9, 10, 11, 12)]
        r, _ = self.abrir('vao', completa=False, posicoes=posicoes)
        fases = [s for s in r['series'] if s['papel'] == 'fase']
        self.assertEqual([(True, False)] * 3, [(s['no_cine'], s['marcada'] and not s['problema']) for s in fases])
        self.assertEqual(3, len([s for s in fases if s['id'] in r['estudos'][0]['cine']['series']]))

    def test_completa_com_outro_referencial_abre_e_e_marcada(self):
        r, _ = self.abrir('referencial', referencial_da_completa=generate_uid())
        completa = next(s for s in r['series'] if s['papel'] == 'completa')
        self.assertIn('Outra referência espacial', completa['nota'][0])
        self.assertNotIn(completa['id'], r['estudos'][0]['cine']['series'])

    def test_contorno_ja_gravado_aparece_na_serie(self):
        ids, linhas, pasta = self.estudo('contornado')
        d0 = pydicom.dcmread(next(Path(linhas[0]['pasta']).glob('*.dcm')), stop_before_pixels=True)
        G.escrever_rtstruct(os.path.join(linhas[0]['pasta'], 'RS.dcm'), d0, ['NODULO_1', 'Heart'])
        d30 = pydicom.dcmread(next(Path(linhas[1]['pasta']).glob('*.dcm')), stop_before_pixels=True)
        os.mkdir(os.path.join(pasta, 'rs'))
        G.escrever_rtstruct(os.path.join(pasta, 'rs', 'RS.dcm'), d30, ['GTV p'])
        r = S._acao_local({'acao': 'carregar', 'modo': '4d', 'series': linhas, 'raiz': pasta}, CFG)
        com = {s['fase']: [{k: c[k] for k in ('nomes', 'nodulos')} for c in s['contornos']] for s in r['series'] if s['papel'] == 'fase'}
        self.assertEqual([{'nomes': ['NODULO_1', 'Heart'], 'nodulos': ['NODULO_1']}], com[0])
        self.assertEqual([{'nomes': ['GTV p'], 'nodulos': ['GTV p']}], com[30])
        self.assertEqual([], com[60])

    def test_fase_com_corte_faltando_e_contornada_no_lugar_e_sem_rtstruct_proprio(self):
        import threading
        from unittest.mock import Mock
        import SimpleITK as sitk
        posicoes = [105 + i * 3.0 for i in range(32) if i not in (4, 14, 24)]
        ids, linhas, _ = self.estudo('processar', fases=(0, 30, 50), completa=False, media=False, posicoes=posicoes)
        d0 = pydicom.dcmread(next(Path(linhas[0]['pasta']).glob('*.dcm')), stop_before_pixels=True)
        media = str(self.casa / 'processar' / 'media')
        uid = G.escrever(media, '4D AVG CTA 3.0', d0.StudyInstanceUID, d0.FrameOfReferenceUID, None, 40, 32, 32, z0=105)
        series = L.resolver_series(linhas + [{'uid': uid, 'pasta': media}], CFG)

        def esfera(ref, cfg):
            z = [ref.TransformIndexToPhysicalPoint((0, 0, k))[2] for k in range(ref.GetSize()[2])]
            i, j, _ = ref.TransformPhysicalPointToIndex((-80.0, -10.0, z[0]))
            m = np.zeros(tuple(reversed(ref.GetSize())), bool)
            caixa = np.s_[:, j - 2:j + 3, i - 2:i + 3]
            m[caixa] = sitk.GetArrayFromImage(ref)[caixa] > -200
            m[(np.array(z) < 130) | (np.array(z) > 190)] = False
            return m
        with patch.object(L, 'inferir', esfera), patch.object(L, 'processar_com_protocolo', Mock(return_value=True)):
            fases = {}
            L.rodar_4d(series[:3], uid, CFG, threading.Event(), lambda *_: None, lambda s, r: fases.update({s['fase_respiratoria']: r}), [series[3]])
        for fase in (0, 30, 50):
            self.assertEqual('positivo', fases[fase]['estado'])
            self.assertLess(abs(fases[fase]['pecas'][0]['centro'][2] - G.centro_da_esfera(fase)[2]), 3.1)
        self.assertEqual([], [f.name for l in linhas for f in Path(l['pasta']).glob('NOD_*')])
        with self.assertRaisesRegex(ValueError, 'Faltam cortes'):
            L.validar_grupo(series[:3], ids['0'], uid, [series[3]])

    def test_a_frase_do_processo_separado_chega_a_tela(self):
        from fastapi import FastAPI
        from starlette.testclient import TestClient
        app = FastAPI()
        S.montar(app, {'log': lambda *_: None})
        with TestClient(app, base_url=ORIGEM['origin']) as cliente:
            r = cliente.post('/api/lung/acao', headers=ORIGEM, json={
                'acao': 'carregar', 'modo': '4d', 'series': [{'uid': '1.2.3', 'pasta': str(self.casa / 'nao_existe')}]})
        self.assertEqual(400, r.status_code)
        self.assertEqual('A pasta não está disponível.', r.json()['erro'])

    def test_todo_erro_diz_o_que_houve_e_o_que_fazer(self):
        def de(exc):
            try:
                raise exc
            except Exception as e:
                return S._erro(e)
        for exc, trecho in ((TimeoutError(), 'demorou demais'), (PermissionError(), 'permissão'), (OSError(), 'não abriu'),
                            (MemoryError(), 'Feche outros programas'), (KeyError('x'), 'informe este código: KeyError')):
            dito = de(exc)
            self.assertIn(trecho, dito['erro'])
            self.assertNotIn('Falha durante o processamento', dito['erro'])
            self.assertEqual(dito['erro'], dito['erro_molde'] % tuple(dito['erro_valores']) if dito['erro_valores'] else dito['erro_molde'])

    def test_a_tela_mora_no_contourlab_e_a_rota_antiga_abre(self):
        from fastapi import FastAPI
        from starlette.testclient import TestClient
        import radai_breadcrumb
        import radai_modules
        import radai_release
        self.assertEqual('/autocontorno', radai_breadcrumb.pai('lung_4d')[1])
        self.assertIn('href="/contourlab/4d"', radai_modules.pagina('autocontorno'))
        self.assertNotIn('href="/lung/4d"', radai_modules.pagina('lung'))
        app = FastAPI()
        S.montar(app, {})
        cliente = TestClient(app)
        telas = [cliente.get(rota).text for rota in ('/contourlab/4d', '/lung/4d')]
        self.assertEqual(*telas)
        self.assertNotIn('id="nova_serie"', telas[0])
        self.assertNotIn('Acervo Local', telas[0])
        self.assertIn('Exames deste computador', telas[0])
        self.assertIn('radai-soltar-js', telas[0])
        self.assertEqual('Clique para procurar, ou arraste aqui a pasta ou o .zip do exame', radai_release.TITULO)


if __name__ == '__main__':
    unittest.main(verbosity=2)
