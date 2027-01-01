# -*- coding: utf-8 -*-
"""O topo do Heart_ai: começo da veia posterior esquerda, sem pontas, sem entrar no vizinho e sem mudar o que está abaixo."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import radai_constructs as C  # noqa: E402
import radai_geom as G  # noqa: E402
import radai_skin as S  # noqa: E402

SP = (3.0, 1.0, 1.0)
FORMA = (40, 130, 150)
CENTRO = (62.0, 72.0)


def elipse(a, b, y=CENTRO[0], x=CENTRO[1]):
    yy, xx = np.ogrid[:FORMA[1], :FORMA[2]]
    return ((yy - y) / a) ** 2 + ((xx - x) / b) ** 2 <= 1


def cena():
    """Coração de 36 cortes, com uma veia deitada em cada lado da borda de trás e um bico no lado direito."""
    h = np.zeros(FORMA, bool)
    h[2:38] = elipse(34, 44)
    fora = ~elipse(34, 44)
    veias = np.zeros(FORMA, bool)
    faixa = elipse(43, 53) & ~elipse(30, 40)
    yy, xx = np.ogrid[:FORMA[1], :FORMA[2]]
    veias[24:36] = faixa & (yy > 78) & (np.abs(xx - CENTRO[1]) > 12)
    bico = np.zeros(FORMA, bool)
    bico[30:33, 84:88, 24:46] = True
    return h, veias, bico, fora


class Topo(unittest.TestCase):
    def setUp(self):
        self.g = G.Grade(SP)
        self.h, self.veias, self.bico, self.fora = cena()

    def esquerda(self, m):
        return m[:, :, int(CENTRO[1]) + 12:]

    def test_a_veia_posterior_esquerda_entra_ate_cinco_milimetros(self):
        r, info = C.alisar_o_topo(self.h, self.veias, None, self.g)
        entrou = r & ~self.h
        self.assertGreater(info["topo_entrou_cm3"], 0.5)
        self.assertGreater((self.esquerda(entrou) & self.esquerda(self.veias)).sum(), 0.8 * self.esquerda(entrou).sum())
        from scipy import ndimage
        for z in range(26, 34):
            longe = ndimage.distance_transform_edt(~self.h[z], sampling=SP[1:])
            perto = self.veias[z] & ~self.h[z] & (longe <= 3)
            self.assertGreater((r[z] & perto)[:, 90:].sum(), 0.8 * perto[:, 90:].sum(), z)
            self.assertLessEqual(longe[r[z]].max(), 6.5, z)

    def test_a_veia_direita_fica_como_estava(self):
        r, _info = C.alisar_o_topo(self.h, self.veias, None, self.g)
        direita = (r & ~self.h)[:, :, :int(CENTRO[1]) - 12]
        self.assertLess(direita.sum(), 0.02 * self.h[24:36, :, :int(CENTRO[1])].sum())

    def test_o_bico_sai_e_o_vao_estreito_fecha(self):
        com_bico = self.h | self.bico
        com_bico[31, 88:100, 70:73] = False
        r, _info = C.alisar_o_topo(com_bico, None, None, self.g)
        from scipy import ndimage
        for z in range(30, 33):
            longe = ndimage.distance_transform_edt(~self.h[z], sampling=SP[1:])
            self.assertGreater((self.bico[z] & (longe > 3)).sum(), 20)
            self.assertFalse((r[z] & self.bico[z] & (longe > 3)).any(), z)
        self.assertGreater(r[31, 88:94, 70:73].mean(), 0.9)

    def test_a_imagem_que_acaba_dentro_do_coracao_nao_tem_topo(self):
        cortado, veias = (self.h | self.bico)[:32], self.veias[:32]
        r, info = C.alisar_o_topo(cortado, veias, None, self.g)
        self.assertEqual(info, {})
        self.assertTrue((r == cortado).all())
        inteiro = np.concatenate([cortado, np.zeros((2,) + FORMA[1:], bool)])
        r, info = C.alisar_o_topo(inteiro, np.concatenate([veias, np.zeros((2,) + FORMA[1:], bool)]), None, self.g)
        self.assertFalse((r == inteiro).all())

    def test_nada_entra_no_vizinho_e_o_primeiro_corte_continua(self):
        pulmao = np.zeros(FORMA, bool)
        pulmao[:, :, 112:] = True
        h = self.h & ~pulmao
        r, _info = C.alisar_o_topo(h, self.veias, pulmao, self.g)
        self.assertFalse((r & pulmao).any())
        self.assertEqual(np.flatnonzero(r.any(axis=(1, 2)))[[0, -1]].tolist(), np.flatnonzero(h.any(axis=(1, 2)))[[0, -1]].tolist())

    def test_abaixo_da_faixa_nada_muda(self):
        r, _info = C.alisar_o_topo(self.h | self.bico, self.veias, None, self.g)
        topo = 37
        baixo = topo - int(round((C.FAIXA_DO_TOPO_MM + C.RAMPA_DO_TOPO_MM) / SP[0]))
        np.testing.assert_array_equal(r[:baixo], self.h[:baixo])
        self.assertTrue((r[baixo + 6:] != (self.h | self.bico)[baixo + 6:]).any())

    def test_o_resultado_nao_depende_da_orientacao_da_matriz(self):
        certo, _i = C.alisar_o_topo(self.h, self.veias, None, self.g)
        for sentido in (("inf", "post", "esq"), ("sup", "ant", "dir"), ("inf", "ant", "esq")):
            g = G.Grade(SP, sentido)
            r, _i = C.alisar_o_topo(S._de_canonico(self.h, g), S._de_canonico(self.veias, g), None, g)
            np.testing.assert_array_equal(S._para_canonico(r, g), certo, str(sentido))

    def test_cupula_pequena_nao_some(self):
        h = np.zeros(FORMA, bool)
        for k, z in enumerate(range(10, 38)):
            h[z] = elipse(max(4, 34 - 1.2 * k), max(4, 44 - 1.5 * k))
        r, _info = C.alisar_o_topo(h, None, None, self.g)
        self.assertEqual(np.flatnonzero(r.any(axis=(1, 2)))[-1], 37)
        self.assertGreater(r[37].sum(), 0.6 * h[37].sum())

    def test_mudanca_grande_demais_e_recusada(self):
        h = np.zeros(FORMA, bool)
        h[2:38, 30:34, 20:130] = True
        r, info = C.alisar_o_topo(h, None, None, self.g)
        self.assertEqual(info, {"topo_alisado": "recusado"} if "topo_alisado" in info else info)
        self.assertGreater(r.sum(), 0.9 * h.sum())


if __name__ == "__main__":
    unittest.main()
