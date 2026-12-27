"""O anel mais liso separa os mesmos centros de pixel e guarda a área da máscara."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine
import radai_anel
import radai_geom
from radai_rt import centros_no_poligono

Y, X = np.mgrid[:60, :60]


def eixo(p):
    """Fração do perímetro em trechos alinhados ao eixo, que é a assinatura do degrau."""
    d = np.roll(p, -1, 0) - p
    s = np.hypot(*d.T)
    return s[(np.abs(d) < .02).any(1)].sum() / s.sum()


FORMAS = {
    "disco pequeno": np.hypot(Y - 30.2, X - 29.7) < 3,
    "disco": np.hypot(Y - 30.2, X - 29.7) < 8,
    "elipse": ((Y - 30) / 4.3) ** 2 + ((X - 30 + .3 * (Y - 30)) / 11.2) ** 2 < 1,
    "meia lua": (np.hypot(Y - 30, X - 30) < 14) & (np.hypot(Y - 24, X - 30) >= 13),
    "diagonal": (Y == X) & (Y > 20) & (Y < 30),
}


class Anel(unittest.TestCase):
    def test_mesma_mascara_e_mesma_area(self):
        for nome, m in FORMAS.items():
            with self.subTest(nome):
                aneis = radai_anel.mais_liso(m)
                self.assertEqual(len(aneis), 2)
                seguro = aneis[-1]
                np.testing.assert_array_equal(centros_no_poligono(seguro, 0, 59, 0, 59), m)
                self.assertAlmostEqual(radai_geom.area_poligono(seguro), m.sum(), delta=max(1, .02 * m.sum()))

    def test_sem_degrau(self):
        for nome in ("disco pequeno", "disco", "elipse", "meia lua"):
            with self.subTest(nome):
                m = FORMAS[nome]
                usado = next(a for a in radai_anel.mais_liso(m)
                             if np.array_equal(centros_no_poligono(a, 0, 59, 0, 59), m))
                self.assertLess(eixo(usado), .08)

    def test_um_pixel_e_vazio_nao_quebram(self):
        self.assertEqual(radai_anel.mais_liso((Y == 30) & (X == 30)), [])
        self.assertEqual(radai_anel.mais_liso(np.zeros((9, 9), bool)), [])

    def test_o_gravador_usa_o_anel_liso_na_estrutura_fina(self):
        m = FORMAS["elipse"]
        nativo = next(engine._aneis_nativos_plano(m))
        novo = engine._suavizar_anel_subpixel(nativo, m.shape, np.asarray, centros_exatos=True, preservar_area=True, elastico=True)
        np.testing.assert_array_equal(centros_no_poligono(novo, 0, 59, 0, 59), m)
        self.assertLess(eixo(novo), .08)
        self.assertLess(eixo(novo), .5 * eixo(engine._suavizar_anel_subpixel(
            nativo, m.shape, np.asarray, centros_exatos=True, preservar_area=True, elastico=True, nivel=1)))
        self.assertEqual(radai_geom.sentido_poligono(novo), radai_geom.sentido_poligono(nativo))
        self.assertIs(engine._suavizar_anel_subpixel(nativo, m.shape, np.asarray, preservar_area=True, elastico=True, nivel=0), nativo)


if __name__ == "__main__":
    unittest.main()
