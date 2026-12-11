"""Junção na grade de origem. Todos os volumes deste teste são sintéticos."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from engine import MascaraCompacta
from radai_geom import Grade
from radai_juncao import reconstruir, grade_axial


class TestJuncao(unittest.TestCase):
    def setUp(self):
        self.volumes = [np.zeros((64, 30, 32), bool) for _ in range(5)]
        a, b, c1, c2, cranio = self.volumes
        a[36:60, 11:19, 11:21] = True
        b[2:32, 10:18, 11:21] = True
        c1[33:35, 10:13, 10:14] = True
        c2[20:34, 6:9, 11:19] = True
        cranio[36:40, 21:25, 10:20] = True

    def executar(self, invertida=False):
        volumes = [MascaraCompacta.de(x[::-1] if invertida else x) for x in self.volumes]
        grade = Grade((1.5, .8, 1.2), ("inf" if invertida else "sup", "post", "esq"))
        return reconstruir(*volumes[:2], volumes[2:], grade)

    def test_passo_fisico_osso_e_ordem_invertida(self):
        original, motivo = self.executar()
        self.assertIsNone(motivo)
        invertida, motivo = self.executar(True)
        self.assertIsNone(motivo)
        forma = self.volumes[0].shape
        u, v = [np.asarray(x) for x in original[0]]
        self.assertTrue((u[34] & v[33]).any())
        self.assertFalse((u & v).any())
        novos = (u | v) & ~(self.volumes[0] | self.volumes[1])
        self.assertTrue(novos.any())
        self.assertFalse((novos & np.logical_or.reduce(self.volumes[2:])).any())
        self.assertEqual(invertida[2], forma[0]-1-original[2])
        for m, n in zip(original[0], invertida[0]):
            self.assertTrue(np.array_equal(np.asarray(m), np.asarray(n)[::-1]))
        self.assertEqual({forma[0]-1-z for z in original[1]}, invertida[1])

    def test_particao_original_continua_e_preservada(self):
        a, b = self.volumes[:2]
        b[32:34] = b[31]
        a[34:36] = a[36]
        self.assertIsNone(self.executar()[0])

    def test_marcos_e_ancoras_invalidos_conservam_origens(self):
        self.volumes[2][:] = False
        self.assertIsNone(self.executar()[0])
        self.setUp()
        self.volumes[1][24:] = False
        self.volumes[0][:50] = False
        antes = [x.copy() for x in self.volumes[:2]]
        self.assertIsNone(self.executar()[0])
        for orig, atual in zip(antes, self.volumes):
            self.assertTrue(np.array_equal(orig, atual))

    def test_grade_obliqua_ou_irregular_nao_define_plano_axial(self):
        def imagens(zs, cos=(1,0,0,0,1,0)):
            return [SimpleNamespace(ImagePositionPatient=(0,0,z), ImageOrientationPatient=cos,
                                    PixelSpacing=(.8,1.2)) for z in zs]
        grade = Grade((1.5,.8,1.2))
        self.assertTrue(grade_axial(imagens([0,1.5,3]), grade))
        self.assertFalse(grade_axial(imagens([0,1.5,4]), grade))
        self.assertFalse(grade_axial(imagens([0,1.5,3], (1,0,0,0,.8,.6)), grade))


if __name__ == "__main__":
    unittest.main()
