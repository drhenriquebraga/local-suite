# -*- coding: utf-8 -*-
"""A soma do ITV contra a conta da esfera que anda, e o nódulo de cada fase: nome, dono, lacuna, cancelar e gravação."""
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

RAIZ = Path(os.getcwd())
sys.path[:0] = [str(RAIZ / 'app'), str(RAIZ / 'tools')]
import _componentes
_componentes.ligar_caminho()
import numpy as np
import pydicom
import SimpleITK as sitk
from pydicom.uid import generate_uid

import radai_lung as L
import radai_lung_4d as F
import radai_lung_itv as I
import radai_lung_screen as S
import serie_4d_sintetica as G

CFG = {'min_cortes': 5, 'maquina': 'TESTE', 'marcadores': {
    'claim': lambda *a: True, 'renovar': lambda *a: True, 'unclaim': lambda *a: None,
    'lock_e_meu': lambda *a: (True, 'TESTE'), 'has_marker': lambda *a: False, 'read_marker': lambda *a: {}}}

POSICOES = {'de costas': (1, 1), 'de brucos': (-1, -1), 'pes primeiro': (-1, 1), 'pes primeiro, de brucos': (1, -1)}
CENTRO = np.array([-80.0, -10.0, 160.0])


def grade(passo, n, lados=(1, 1), desvio=(.3, .2, .4)):
    direcao = np.column_stack([[lados[0], 0, 0], [0, lados[1], 0], [0, 0, lados[0] * lados[1]]]).astype(float)
    passo, n = np.array(passo, float), np.array(n)
    g = sitk.Image([int(v) for v in n], sitk.sitkUInt8)
    g.SetSpacing(passo.tolist())
    g.SetDirection(direcao.ravel().tolist())
    g.SetOrigin((CENTRO - direcao @ ((n - 1) / 2 * passo) + desvio).tolist())
    return g


def esfera(ref, centro, raio):
    k = np.stack(np.meshgrid(*[np.arange(n) for n in ref.GetSize()], indexing='ij'), -1) * ref.GetSpacing()
    p = k @ np.reshape(ref.GetDirection(), (3, 3)).T + ref.GetOrigin()
    return (np.linalg.norm(p - centro, axis=-1) < raio).transpose(2, 1, 0)


class Soma(unittest.TestCase):
    """União de uma esfera de raio R que anda A mm: 4/3πR³ + πR²A. No eixo do exame, o corte mais grosso dos dois manda no erro."""

    def montar(self, raio, meia_amplitude, alvo, margem=0.0, lados=(1, 1), fases=20):
        fase = grade((.9766, .9766, 3), (56, 56, 28), lados)
        zs = [meia_amplitude * np.cos(2 * np.pi * f / fases) for f in range(fases // 2 + 1)]
        imagens = [F.recortar(esfera(fase, CENTRO + [0, 0, z], raio), fase)[0]['imagem'] for z in zs]
        m, recorte, info = F.montar_itv(imagens, L.geometria(alvo), margem)
        self.assertEqual(1, info['partes'])
        self.assertEqual(tuple(reversed(alvo.GetSize())), m.shape)
        onde = np.array([alvo.TransformIndexToPhysicalPoint([int(v) for v in i[::-1]]) for i in np.argwhere(m.cheia())])
        r = raio + margem
        formula = 4 / 3 * np.pi * r ** 3 + np.pi * r ** 2 * 2 * meia_amplitude
        return np.count_nonzero(m._sub) * np.prod(alvo.GetSpacing()) / formula - 1, onde

    def test_volume_e_lugar_em_grades_diferentes_da_fase(self):
        for passo, n in (((.9766, .9766, 3), (56, 56, 28)), ((.8, .8, 1), (72, 72, 80)), ((1.2, 1.2, 2), (48, 48, 40)), ((.9766, .9766, 5), (56, 56, 17))):
            for raio, meia in ((14, 0), (14, 12), (8, 12)):
                with self.subTest(passo=passo, raio=raio, amplitude=2 * meia):
                    erro, onde = self.montar(raio, meia, grade(passo, n))
                    self.assertLess(abs(erro), .06)
                    corte = max(3, passo[2])
                    self.assertLess(np.abs(onde.mean(0) - CENTRO)[:2].max(), .7)
                    self.assertLess(abs(onde.mean(0)[2] - CENTRO[2]), corte / 4)
                    erro_mm = np.abs(np.ptp(onde, axis=0) + passo - [2 * raio, 2 * raio, 2 * (raio + meia)])
                    self.assertLess(erro_mm[:2].max(), 1.5 * max(passo[:2]))
                    self.assertLessEqual(erro_mm[2], corte)

    def test_de_brucos_e_com_os_pes_primeiro_o_itv_fica_no_mesmo_lugar(self):
        for nome, lados in POSICOES.items():
            with self.subTest(nome):
                erro, onde = self.montar(14, 12, grade((.8, .8, 1), (72, 72, 80), lados), lados=lados)
                self.assertLess(abs(erro), .03)
                np.testing.assert_allclose(onde.mean(0), CENTRO, atol=.5)

    def test_a_margem_cresce_igual_para_todos_os_lados(self):
        erro, onde = self.montar(14, 12, grade((.8, .8, 1), (88, 88, 90)), margem=5)
        self.assertLess(abs(erro), .10)
        np.testing.assert_allclose(np.ptp(onde, axis=0), [38, 38, 62], atol=2.2)

    def test_na_mesma_grade_a_soma_e_a_uniao_dos_voxels(self):
        fase = grade((.9766, .9766, 3), (56, 56, 28))
        ms = [esfera(fase, CENTRO + [0, 0, z], 9) for z in (0, 6)]
        m, _, _ = F.montar_itv([F.recortar(x, fase)[0]['imagem'] for x in ms], L.geometria(fase))
        np.testing.assert_array_equal(ms[0] | ms[1], m.cheia())

    def test_fora_do_campo_da_referencia_nao_corta_o_itv_calado(self):
        fase = grade((1, 1, 3), (56, 56, 28))
        peca = F.recortar(esfera(fase, CENTRO, 14), fase)[0]['imagem']
        with self.assertRaisesRegex(L.Explicado, 'sai do campo'):
            F.montar_itv([peca], L.geometria(grade((1, 1, 1), (20, 56, 60))))

    def test_poucas_fases_deixam_pedacos_e_isso_e_contado(self):
        fase = grade((1, 1, 3), (56, 56, 28))
        pecas = [F.recortar(esfera(fase, CENTRO + [0, 0, z], 6), fase)[0]['imagem'] for z in (-14, 14)]
        self.assertEqual(2, F.montar_itv(pecas, L.geometria(fase))[2]['partes'])


class NoExame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        casa = tempfile.TemporaryDirectory(prefix='radai_itv_', ignore_cleanup_errors=True)
        cls.addClassCleanup(casa.cleanup)
        cls.casa = Path(casa.name)
        frame, estudo = generate_uid(), generate_uid()
        cls.linhas = []
        cls.fases = (0, 25, 50, 75)

        def por(nome, fase, numero, **kw):
            pasta = str(cls.casa / nome)
            cls.linhas.append({'pasta': pasta, 'uid': G.escrever(
                pasta, G.descricao_da_fase(fase) if fase is not None else kw.pop('desc'), estudo, frame, fase, numero, **kw)})
        for i, f in enumerate(cls.fases):
            por('f%02d' % f, f, i + 2, lado=128, cortes=32, z0=111)
        por('completa', None, 40, desc='VOLUME_TORAX_SBRT', lado=100, cortes=96, passo_mm=1.0, z0=112)
        por('brucos', None, 41, desc='TORAX DE BRUCOS', lado=100, cortes=48, passo_mm=2.0, z0=112, lados=(-1, -1))
        por('pes', None, 42, desc='TORAX PES PRIMEIRO', lado=100, cortes=48, passo_mm=2.0, z0=112, lados=(-1, 1))

    def setUp(self):
        self.series = L.resolver_series(self.linhas, CFG)
        for s in self.series:
            s['_lung_id'] = Path(s['pasta']).name
        self.por = {s['_lung_id']: s for s in self.series}
        self.r = I.Resultado(self.series[:4])

    def procurar(self, rede=G.rede_de_mentira, parar=None, ids=('f00', 'f25', 'f50', 'f75'), **kw):
        dito = []
        with patch.object(L, 'inferir', rede), patch('radai_lung_receipts.ler', return_value=None):
            inteiro = L.rodar_4d([self.por[i] for i in ids], kw.pop('sbrt', None), dict(CFG, log=lambda t: None), parar or threading.Event(),
                                 lambda m, *v: dito.append(m % v if v else m), lambda s, f: self.r.receber(s['_lung_id'], f), **kw)
        return inteiro, dito

    def donos(self):
        return {f: [p['nodulo'] for p in d['pecas']] for f, d in self.r.resumo()['fases'].items()}

    def test_sem_study_acha_nomeia_soma_e_grava_na_serie_completa(self):
        study = Mock()
        with patch.object(L, 'processar_com_protocolo', study):
            inteiro, dito = self.procurar()
        self.assertTrue(inteiro)
        study.assert_not_called()
        self.assertIn('fase 25% · 2 de 4', dito[1])
        self.assertEqual({'f%02d' % f: ['N001'] for f in self.fases}, self.donos())
        for f, d in self.r.resumo()['fases'].items():
            np.testing.assert_allclose(d['pecas'][0]['centro'], G.centro_da_esfera(int(f[1:])), atol=1.6)
        self.r.nomear('N001', 'Língula 1')
        self.r.montar('N001', {'f00', 'f25', 'f50', 'f75'}, 0, self.por['completa'])
        itv = self.r.resumo()['itvs'][0]
        self.assertAlmostEqual(24, itv['amplitude_mm'][2], delta=1.6)
        self.assertLess(max(itv['amplitude_mm'][:2]), .3)
        serie, g, masks, textos, _ = self.r.entrega(com_as_fases=True)
        self.assertEqual({'ITV_Lingula_1', 'F00_Lingula_1', 'F25_Lingula_1', 'F50_Lingula_1', 'F75_Lingula_1'}, set(masks))
        L.exportar(serie, g, masks, CFG, textos)
        ds = pydicom.dcmread(next(Path(serie['pasta']).glob('RS_RadAI_ITV4D_*.dcm')))
        self.assertEqual('UNAPPROVED', ds.ApprovalStatus)
        nomes = {r.ROINumber: str(r.ROIName) for r in ds.StructureSetROISequence}
        self.assertLessEqual(max(map(len, nomes.values())), 16)
        roi = next(c for c in ds.ROIContourSequence if nomes[c.ReferencedROINumber] == 'ITV_Lingula_1_ai')
        p = np.array([list(map(float, c.ContourData)) for c in roi.ContourSequence for _ in [0]], dtype=object)
        p = np.concatenate([np.reshape(np.array(x, float), (-1, 3)) for x in p])
        np.testing.assert_allclose((p.min(0) + p.max(0)) / 2, CENTRO, atol=2.1)
        np.testing.assert_allclose(np.ptp(p, axis=0), [28, 28, 52], atol=3.2)
        notas = [str(o.ROIObservationDescription) for o in ds.RTROIObservationsSequence]
        self.assertTrue(any('Uniao de 4 de 4 fases: 0%, 25%, 50%, 75%.' in n and 'Rascunho para revisao medica' in n for n in notas), notas)

    def test_a_grade_dos_cabecalhos_e_a_da_leitura_em_qualquer_posicao(self):
        for nome in ('f00', 'completa', 'brucos', 'pes'):
            with self.subTest(nome), L.abrir_serie(self.por[nome]) as (_, ref, _):
                self.assertTrue(L.mesma_grade(L.geometria(ref), L.grade_da_serie(self.por[nome])),
                                (L.geometria(ref), L.grade_da_serie(self.por[nome])))

    def test_o_itv_gravado_na_serie_de_brucos_e_na_de_pes_primeiro_fica_no_mesmo_lugar(self):
        self.procurar()
        for nome in ('brucos', 'pes'):
            with self.subTest(nome):
                self.r.montar('N001', set(self.r.ordem), 0, self.por[nome])
                serie, g, masks, textos, _ = self.r.entrega()
                L.exportar(serie, g, masks, CFG, textos)
                ds = pydicom.dcmread(next(Path(serie['pasta']).glob('RS_RadAI_ITV4D_*.dcm')))
                p = np.concatenate([np.reshape(np.array(c.ContourData, float), (-1, 3)) for c in ds.ROIContourSequence[0].ContourSequence])
                np.testing.assert_allclose((p.min(0) + p.max(0)) / 2, CENTRO, atol=2.1)

    def test_fase_sem_nodulo_e_lacuna_a_vista_e_fase_que_falha_nao_derruba_as_outras(self):
        vez = []

        def rede(ref, cfg):
            vez.append(1)
            if len(vez) == 2:
                return None
            if len(vez) == 3:
                raise TimeoutError()
            return G.rede_de_mentira(ref, cfg)
        inteiro, _ = self.procurar(rede)
        self.assertTrue(inteiro)
        d = self.r.resumo()
        self.assertEqual(['positivo', 'vazio', 'falha', 'positivo'], [d['fases'][f]['estado'] for f in self.r.ordem])
        self.assertIn('demorou demais', d['fases']['f50']['motivo'][0])
        self.r.montar('N001', set(self.r.ordem), 0, self.por['completa'])
        itv = self.r.resumo()['itvs'][0]
        self.assertEqual((['f00', 'f75'], ['f25'], ['f50']), (itv['fases'], itv['fora']['sem_contorno'], itv['fora']['falharam']))
        self.assertIn('A busca falhou: 50%. Sem contorno: 25%', next(iter(self.r.entrega()[3].values())))

    def test_cancelar_guarda_o_que_ja_terminou_e_a_segunda_vez_completa(self):
        parar = threading.Event()

        def rede(ref, cfg):
            m = G.rede_de_mentira(ref, cfg)
            if len(self.r.fases) == 1:
                parar.set()
                raise RuntimeError('interrompida')
            return m
        inteiro, _ = self.procurar(rede, parar)
        self.assertFalse(inteiro)
        self.assertEqual({'f00': ['N001']}, self.donos())
        self.r.nomear('N001', 'Alvo')
        self.procurar(ids=('f25', 'f50', 'f75'))
        self.assertEqual({'f%02d' % f: ['N001'] for f in self.fases}, self.donos())
        self.assertEqual('Alvo', self.r.resumo()['nodulos'][0]['nome'])

    def test_a_pessoa_corrige_quem_e_quem(self):
        ref = grade((2, 2, 3), (90, 40, 28))
        def fase(*xs):
            pecas = [F.recortar(esfera(ref, CENTRO + [x, 0, 0], 6), ref)[0] for x in xs]
            return {'estado': 'positivo', 'motivo': None, 'pulmoes': None, 'pecas': [dict(p, componente=i + 1, grupo=i) for i, p in enumerate(pecas)]}

        for f, xs in zip(self.r.ordem, ((-14, 14), (14, -14), (12, -12), (13, -13))):
            self.r.receber(f, fase(*xs))
        self.assertEqual([['N001', 'N002'], ['N002', 'N001'], ['N002', 'N001'], ['N002', 'N001']], list(self.donos().values()))
        self.r.montar('N001', set(self.r.ordem), 0, self.por['completa'])
        self.r.associar('f25', 1, 'N001', em_diante=True, trocar=True)
        self.assertEqual([['N001', 'N002']] * 4, list(self.donos().values()))
        self.assertEqual([], self.r.resumo()['itvs'])
        self.r.associar('f50', 2, '')
        self.assertEqual(['N001', ''], self.donos()['f50'])
        self.r.associar('f75', 1, 'novo')
        self.assertEqual(['N003', 'N002'], self.donos()['f75'])
        self.r.nomear('N001', 'A')
        with self.assertRaisesRegex(L.Explicado, 'já tem o nome'):
            self.r.nomear('N002', 'a')
        with self.assertRaisesRegex(L.Explicado, 'de 1 a 9'):
            self.r.nomear('N002', 'nome comprido')

    def test_nodulo_partido_na_fase_entra_inteiro_e_fase_nova_desfaz_o_itv(self):
        ref = grade((2, 2, 3), (90, 40, 28))
        def fase(*xs):
            pecas = [F.recortar(esfera(ref, CENTRO + [x, 0, 0], 6), ref)[0] for x in xs]
            return {'estado': 'positivo', 'motivo': None, 'pulmoes': None, 'pecas': [dict(p, componente=i + 1, grupo=i) for i, p in enumerate(pecas)]}
        for f, xs in zip(self.r.ordem, ((0,), (-8, 8), (0,))):
            self.r.receber(f, fase(*xs))
        segundo = next(c for (f, c), v in self.r._dono.items() if f == 'f25' and v != 'N001')
        self.r.associar('f25', segundo, 'N001')
        self.assertEqual(['N001', 'N001'], self.donos()['f25'])
        self.r.montar('N001', set(self.r.ordem), 0, self.por['completa'])
        itv = self.r.resumo()['itvs'][0]
        self.assertGreater(itv['volume_ml'], 1.9 * 4 / 3 * np.pi * 6 ** 3 / 1000)
        self.assertEqual(['f75'], itv['fora']['nao_procuradas'])
        self.r.receber('f75', fase(0))
        self.assertEqual(([], True), (self.r.resumo()['itvs'], self.r.resumo()['refazer_itv']))

    def test_o_desenho_do_medico_vale_antes_do_automatico(self):
        com = [{'nodulos': ['Nodulo_1'], 'da_suite': True, 'arquivo': 'a'}, {'nodulos': ['GTV'], 'da_suite': False, 'arquivo': 'b'}]
        self.assertEqual(['b'], [c['arquivo'] for c in L.contornos_do_nodulo({'contornos': com})])
        self.assertEqual(['a'], [c['arquivo'] for c in L.contornos_do_nodulo({'contornos': com[:1]})])
        self.assertEqual(['a'], [c['arquivo'] for c in L.contornos_do_nodulo({'contornos': com}, 0)])

    def test_marca_distante_nao_empurra_o_nome_para_o_vizinho(self):
        pecas = {0: [(1, (0, 0, 0), 500.), (2, (20, 0, 0), 500.)], 1: [(1, (20, 0, 0), 500.), (2, (60, 0, 0), 500.)],
                 2: [(1, (0, 0, 0), 500.), (2, (20, 0, 0), 500.)]}
        dono, _ = F.identificar(pecas, 3)
        self.assertEqual((dono[0, 2], dono[0, 2]), (dono[1, 1], dono[2, 2]))
        self.assertNotIn(dono[1, 2], (dono[0, 1], dono[0, 2]))

    def test_o_nodulo_ja_contornado_vira_ponto_de_partida(self):
        for velho in self.casa.glob('*/RS_RadAI_NOD_*'):
            velho.unlink()
        for f in (0, 50):
            pasta = self.casa / ('f%02d' % f)
            d0 = pydicom.dcmread(next(pasta.glob('CT*.dcm')), stop_before_pixels=True)
            c = G.centro_da_esfera(f)
            G.escrever_rtstruct(str(pasta / 'RS_medico.dcm'), d0, ['GTV LSD', 'ITV velho'], [(c, G.RAIO_MM), (c, 30)], [111 + 3.0 * k for k in range(32)])
            self.addCleanup(os.remove, str(pasta / 'RS_medico.dcm'))
        r = S._acao_local({'acao': 'carregar', 'modo': '4d', 'series': self.linhas, 'raiz': str(self.casa)}, CFG)
        self.addCleanup(S._acao_local, {'acao': 'fechar', 'ficha': r['ficha']}, CFG)
        fases = {s['fase']: s['id'] for s in r['series'] if s['papel'] == 'fase'}
        base = {'ficha': r['ficha'], 'grupo': 1}
        d = S._acao_local(dict(base, acao='contornos', ids=list(fases.values())), CFG)
        self.assertEqual({fases[0], fases[50]}, set(d['fases']))
        self.assertEqual([('N001', 'GTV_LSD')], [(n['id'], n['nome']) for n in d['nodulos']])
        volume = d['fases'][fases[0]]['pecas'][0]['volume_ml']
        self.assertAlmostEqual(1, volume / (4 / 3 * np.pi * G.RAIO_MM ** 3 / 1000), delta=.05)
        completa = next(s['id'] for s in r['series'] if s['papel'] == 'completa' and 'SBRT' in s['descricao'])
        d = S._acao_local(dict(base, acao='montar', nodulo='N001', fases=list(fases.values()), margem=3, alvo=completa), CFG)
        self.assertEqual([fases[25], fases[75]], d['itvs'][0]['fora']['nao_procuradas'])
        self.assertEqual(3, d['itvs'][0]['margem_mm'])

    def test_as_malhas_do_3d_ficam_no_lugar_do_paciente(self):
        self.procurar(ids=('f00', 'f50'))
        for f in (0, 50):
            malhas = {m['peca']: np.array(m['vertices']) for m in self.r.malhas('f%02d' % f)}
            self.assertEqual({'pulmoes', 1}, set(malhas))
            v = malhas[1]
            np.testing.assert_allclose((v.min(0) + v.max(0)) / 2, G.centro_da_esfera(f), atol=1.7)
            self.assertGreater(np.ptp(malhas['pulmoes'][:, 0]), 200)

            self.assertLess(np.abs(np.linalg.norm(v - v.mean(0), axis=1) - G.RAIO_MM).max(), 3.0)

    def test_as_rotas_do_cine_e_dos_nodulos(self):
        from fastapi import FastAPI
        from starlette.testclient import TestClient
        app = FastAPI()
        S.montar(app, dict(CFG, log=lambda *_: None))
        r = S._acao_local({'acao': 'carregar', 'modo': '4d', 'series': self.linhas}, CFG)
        self.addCleanup(S._acao_local, {'acao': 'fechar', 'ficha': r['ficha']}, CFG)
        fase = next(s['id'] for s in r['series'] if s['fase'] == 0)
        with TestClient(app) as cliente:
            q = cliente.get('/api/lung/4d/imagem', params={'ficha': r['ficha'], 'serie': fase, 'plano': 'axial', 'mm': 160})
            h, w = map(int, q.headers['x-forma'].split(','))
            self.assertEqual(h * w, len(q.content))
            self.assertAlmostEqual(160, float(q.headers['x-posicao-mm']), delta=1.6)
            q = cliente.get('/api/lung/4d/nodulos', params={'ficha': r['ficha'], 'grupo': 1})
            self.assertEqual(([], {}), (q.json()['nodulos'], q.json()['fases']))
            q = cliente.get('/api/lung/4d/nodulos', params={'ficha': 'outra', 'grupo': 1})
            self.assertEqual(404, q.status_code)
            self.assertIn('Abra a pasta de novo', q.json()['erro'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
