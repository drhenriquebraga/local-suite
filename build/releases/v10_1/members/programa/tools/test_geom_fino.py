# -*- coding: utf-8 -*-
"""Margem em grade fina (`radai_geom.expandir_fino`), em cilindros e caixas de medida conhecida."""
import os
import sys
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import radai_geom as G

PIXELS = (0.78, 0.98, 1.17, 1.27)
MARGENS = (1.0, 2.0, 3.0, 5.0)


def cilindro(px, corte, raio, folga=7.0, comprimento=6, centro=(0.31, -0.22)):
    """Cilindro ao longo de z com pontas longe do meio; devolve a máscara, a grade e o corte do meio."""
    n = int(np.ceil(2 * (raio + folga) / px))
    y, x = np.meshgrid(np.arange(n) * px, np.arange(n) * px, indexing="ij")
    c = n * px / 2
    disco = (y - c - centro[0]) ** 2 + (x - c - centro[1]) ** 2 <= raio ** 2
    nz = int(np.ceil(5.0 / corte)) * 2 + comprimento
    return np.repeat(disco[None], nz, 0), G.Grade((corte, px, px)), nz // 2


def raio_do_corte(plano, px):
    return float(np.sqrt(np.count_nonzero(plano) * px * px / np.pi))


class MargemNoCilindro(unittest.TestCase):
    def test_raio_nos_quatro_pixels_e_nas_quatro_margens(self):
        for px in PIXELS:
            for mm in MARGENS:
                na_mascara, no_anel = [], []
                for raio in (3.5, 9.0):
                    m, grade, z = cilindro(px, 2.5, raio)
                    aneis = []
                    fora = G.expandir_fino(m, mm, grade, aneis=aneis)
                    base = raio_do_corte(m[z], px)
                    na_mascara.append(abs(raio_do_corte(fora[z], px) - base - mm))
                    area = -sum(a for k, _, a in aneis if k == z) * px * px
                    no_anel.append(abs(np.sqrt(area / np.pi) - base - mm))
                with self.subTest(px=px, mm=mm):
                    self.assertLessEqual(np.mean(na_mascara), 0.3)
                    self.assertLessEqual(np.mean(no_anel), 0.3)

    def test_um_milimetro_existe_onde_o_pixel_e_maior(self):
        for px in (1.17, 1.27):
            m, grade, z = cilindro(px, 2.5, 3.5)
            self.assertTrue(np.array_equal(G.expandir(m, 1.0, grade), m))
            ganho = raio_do_corte(G.expandir_fino(m, 1.0, grade)[z], px) - raio_do_corte(m[z], px)
            self.assertAlmostEqual(ganho, 1.0, delta=0.3)

    def test_o_anel_segue_o_circulo(self):
        m, grade, z = cilindro(1.17, 2.5, 6.0)
        aneis = []
        G.expandir_fino(m, 2.0, grade, aneis=aneis)
        xy = np.concatenate([p for k, p, _ in aneis if k == z]) * 1.17
        d = np.hypot(*(xy - xy.mean(0)).T)
        self.assertLess(d.std(), 0.35)
        self.assertAlmostEqual(d.mean(), 8.0, delta=0.3)


class PorLado(unittest.TestCase):
    def test_cada_lado_ganha_a_sua_margem(self):
        grade = G.Grade((3.0, 1.2, 1.2))
        m = np.zeros((20, 40, 40), bool)
        m[8:12, 15:25, 15:25] = True
        pedido = {"ant": 3.0, "post": 1.0, "esq": 2.0, "dir": 0.0, "sup": 6.0, "inf": 0.0}
        aneis = []
        fora = G.expandir_fino(m, pedido, grade, aneis=aneis)
        self.assertTrue((fora & m == m).all())
        (z0, z1), _, _ = G._limites(fora)
        self.assertEqual((z0, z1), (8, 13))
        xy = np.concatenate([p for k, p, _ in aneis if k == 10])

        for medida, esperado in ((14.5 - xy[:, 1].min(), 3.0), (xy[:, 1].max() - 24.5, 1.0),
                                 (xy[:, 0].max() - 24.5, 2.0), (14.5 - xy[:, 0].min(), 0.0)):
            self.assertAlmostEqual(medida * 1.2, esperado, delta=0.3)

    def test_grade_com_eixo_ao_contrario(self):
        m = np.zeros((9, 31, 31), bool)
        m[3:6, 12:19, 12:19] = True
        normal = G.expandir_fino(m, {"ant": 4.0}, G.Grade((2.0, 1.0, 1.0)))
        virada = G.expandir_fino(m[:, ::-1], {"ant": 4.0}, G.Grade((2.0, 1.0, 1.0), ("sup", "ant", "esq")))
        self.assertTrue(np.array_equal(normal, virada[:, ::-1]))
        self.assertGreater(normal.sum(), m.sum())


class Blocos(unittest.TestCase):
    def test_bloco_pequeno_da_o_mesmo_resultado(self):
        z, y, x = np.meshgrid(np.arange(24) * 2.0, np.arange(60) * 1.1, np.arange(60) * 1.1, indexing="ij")

        d = np.hypot(y - 20 - z * 0.5, x - 33)
        m = (d <= 9) & (d >= 4)
        grade = G.Grade((2.0, 1.1, 1.1))
        pedido = {"todos": 1.0, "esq": 2.5}
        inteiro, pedacos = [], []
        a = G.expandir_fino(m, pedido, grade, aneis=inteiro)
        with mock.patch.object(G, "_VOXELS_FINOS", 60000):
            b = G.expandir_fino(m, pedido, grade, aneis=pedacos)
        self.assertTrue(np.array_equal(a, b))
        self.assertEqual([k for k, _, _ in inteiro], [k for k, _, _ in pedacos])
        np.testing.assert_allclose([v for _, _, v in inteiro], [v for _, _, v in pedacos], atol=1e-6)
        self.assertTrue(any(v > 0 for _, _, v in inteiro))


class Contrato(unittest.TestCase):
    def test_vazia_zero_borda_e_entrada_intacta(self):
        grade = G.Grade((3.0, 1.2, 1.2))
        self.assertFalse(G.expandir_fino(np.zeros((4, 9, 9), bool), 2, grade).any())
        m = np.zeros((5, 20, 20), bool)
        m[:, :6, 4:9] = True
        antes = m.copy()
        self.assertTrue(np.array_equal(G.expandir_fino(m, 0, grade), m))
        fora = G.expandir_fino(m, 2.0, grade)
        self.assertEqual((fora.dtype, fora.shape), (np.dtype(bool), m.shape))
        self.assertTrue(np.array_equal(m, antes))
        self.assertTrue(fora[:, 0, 3].all())

    def test_recusa_grade_fina_par_e_margem_negativa(self):
        m, grade = np.ones((2, 2, 2), bool), G.Grade((1, 1, 1))
        for sub in (0, 2, 2.5):
            with self.assertRaises(ValueError):
                G.expandir_fino(m, 1, grade, sub=sub)
        with self.assertRaises(ValueError):
            G.expandir_fino(m, -1, grade)

    def test_o_contorno_fino_entra_como_contorno_pronto(self):
        from radai_lung_vasos import desempacotar, empacotar
        m, grade, z = cilindro(1.17, 2.5, 5.0)
        aneis = []
        G.expandir_fino(m, 1.0, grade, aneis=aneis)
        volta = list(desempacotar(empacotar(aneis)))
        self.assertEqual(len(volta), len(m))
        np.testing.assert_allclose(volta[z][1], aneis[z][1])


if __name__ == "__main__":
    unittest.main()
