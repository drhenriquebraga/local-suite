"""Regression checks for the requested central applicator channel field."""
import os
import sys
import unittest
from unittest.mock import patch

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'app'))
import radai_bolus_aplicador as A
import radai_bolus_central as C
import radai_bolus_skin as S


class CentralFieldTests(unittest.TestCase):
    def test_full_box_is_not_reported_covered_when_edge_channels_disappear(self):
        p = A.conferir_parametros(dict(cobertura_central=True))
        lo, hi = np.array([0, 0, 0]), np.array([80, 30, 60])
        report = A.cobertura_central([{'k': 2}, {'k': 3}], lo, hi, 1., 1, 0, p)
        self.assertFalse(report['completa'])
        self.assertEqual(report['planejados'], 5)
        self.assertEqual(report['faltantes'], [0, 1, 4])
        self.assertGreater(report['faixa_sem_canal_mm'], 0)
        self.assertGreater(report['area_central_mm2'], 0)

    def test_centres_leave_ten_mm_on_both_lateral_edges(self):
        p = A.conferir_parametros(dict(cobertura_central=True))
        lo, hi = np.array([0, 0, 0]), np.array([80, 30, 60])
        n, width = A.canais_possiveis(lo, hi, 1., 1, 0, p)
        self.assertEqual(n, 5)
        centres = [width / 2 + (k - (n - 1) / 2) * p['espacamento_mm'] for k in range(n)]
        self.assertGreaterEqual(min(centres), 10.)
        self.assertGreaterEqual(width - max(centres), 10.)
        report = A.cobertura_central([{'k': k} for k in range(n)], lo, hi, 1., 1, 0, p)
        self.assertTrue(report['completa'])

    def test_legacy_channel_grid_remains_available_to_existing_contracts(self):
        p = A.conferir_parametros()
        lo, hi = np.array([0, 0, 0]), np.array([80, 30, 60])
        self.assertEqual(A.canais_possiveis(lo, hi, 1., 1, 0, p)[0], 6)

    def test_new_labels_complete_for_twelve_languages(self):
        self.assertEqual(len(S.TEXT), 12)
        self.assertTrue(all(len(v) == 17 and all(v) for v in S.TEXT.values()))

    def test_non_closed_or_unmeasured_parts_cannot_pass_automatic_work(self):
        result = {'exportavel': True, 'pecas': 1, 'cobertura': {'completa': True},
                  'parede_min_mm': 1.2, 'canais': [{'diametro_medido_mm': 3.}]}
        C._conferir_resultado(result)
        for key, value in [('exportavel', False), ('pecas', 2), ('parede_min_mm', .9),
                           ('canais', [{'diametro_medido_mm': None}])]:
            with self.assertRaises(A.Bloqueio):
                C._conferir_resultado(dict(result, **{key: value}))

    def test_funnel_wall_distance_uses_the_wider_neighbor(self):
        a = {'toda': np.array([[0.,0.,0.],[0.,1.,0.]]),
             'na_caixa': np.array([True,True]), 'raio_corte': np.array([1.,3.])}
        b = {'toda': np.array([[5.,0.,0.]]),
             'na_caixa': np.array([True]), 'raio_corte': np.array([1.])}
        self.assertAlmostEqual(A._menor_folga_entre_canais([a,b]), np.sqrt(26.)-4.)


@unittest.skipUnless(os.environ.get('RADAI_BOLUS_FULL_TEST') == '1', 'set full-test environment for synthetic CT checks')
class RealGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import test_bolus_aplicador as T
        cls.T = T
        cls.s = T.B.abrir(T.cilindro(sentinela=False), 'CT')

    def test_regular_surface_keeps_all_central_channels_and_mesh(self):
        t = self.T
        result = C.gerar(self.s, t.caixa(self.s, (-30,-105,-30),(30,-60,30)),
                         {'eixo':'cc','direcao':'ant'})
        self.assertEqual(len(result['canais']), 5)
        self.assertEqual(result['ajustes_automaticos'], [])
        self.assertTrue(result['malha']['fechada'])
        self.assertGreater(result['dsc_ida_volta'], .97)

    def test_lateral_field_is_recovered_without_shrinking_the_target(self):
        t = self.T
        box = t.caixa(self.s, (40,-105,-20),(100,-20,20))
        legacy = A.gerar(self.s, box, {'eixo':'cc','direcao':'ant'})
        self.assertTrue(legacy['descartados'])
        result = C.gerar(self.s, box, {'eixo':'cc','direcao':'ant'})
        self.assertTrue(result['cobertura']['completa'])
        self.assertEqual(len(result['canais']), 5)
        self.assertEqual(result['descartados'], [])
        self.assertGreaterEqual(result['parede_min_mm'], 1.)
        self.assertGreaterEqual(result['raio_min_mm'], result['piso_mm'])
        self.assertTrue(all(c['diametro_medido_mm'] >= 2 for c in result['canais']))
        for key in ('x0','x1','z0','z1'):
            self.assertEqual(result['caixa'][key], box[key])
        self.assertGreater(result['parametros']['corpo_mm'], 10)
        self.assertIn('Ajuste automático', A.ficha(result, 'phantom.stl'))

    def test_missing_surface_stays_a_visible_refusal(self):
        box = self.T.caixa(self.s, (90,-105,-20),(109,-80,20))
        with self.assertRaises(self.T.B.Recusa):
            C.gerar(self.s, box, {'eixo':'cc','direcao':'ant'})


if __name__ == '__main__':
    unittest.main()
