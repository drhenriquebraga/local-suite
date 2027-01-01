# -*- coding: utf-8 -*-
"""O alisamento em três dimensões tira espícula, aba e prateleira sem descolar da parede nem mudar o volume."""
from pathlib import Path
import sys
import unittest

import numpy as np
from scipy import ndimage as nd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "tools")]
from radai_alisa3d import abrir, alisar, alisar_rotulos

MM = (1.5, 1.5, 1.5)


def eixos(sp, mm=(120, 120, 120)):
    forma = tuple(int(round(m / s)) for m, s in zip(mm, sp))
    return [i * s for i, s in zip(np.indices(forma), sp)]


def tubo(sp=MM, raio=20.0, de=30, ate=90):
    z, y, x = eixos(sp)
    return (np.hypot(y - 60, x - 60) <= raio) & (z >= de) & (z <= ate), z, y, x


def ml(m, sp=MM):
    return np.count_nonzero(m) * float(np.prod(sp)) / 1000


class Alisar(unittest.TestCase):
    def test_espicula_e_prateleira_somem_e_o_corpo_fica(self):
        for sp in (MM, (3.0, .98, .98)):
            corpo, z, y, x = tubo(sp)
            fio = (abs(y - 60) <= 1.5) & (abs(z - 60) <= 1.5) & (x >= 78) & (x <= 100)
            prateleira = (abs(z - 45) <= sp[0] / 2) & (np.hypot(y - 60, x - 60) <= 34)
            r = alisar(corpo | fio | prateleira, sp)
            longe = nd.distance_transform_edt(~corpo, sampling=sp)
            with self.subTest(sp=sp):
                self.assertGreater(longe[fio].max(), 18)
                self.assertLessEqual(longe[r].max(), 5.0)
                self.assertLess(ml(corpo & ~r, sp), .03 * ml(corpo, sp))
                self.assertLess(abs(ml(r, sp) / ml(corpo, sp) - 1), .08)

    def test_nao_descola_da_parede_nem_entra_nela(self):
        corpo, z, y, x = tubo()
        parede = y >= 66
        m = corpo & ~parede
        r = alisar(m, MM, parede)
        self.assertFalse((r & parede).any())
        encosta = nd.binary_dilation(parede) & ~parede & nd.binary_erosion(corpo, iterations=2) & (z >= 36) & (z <= 84)
        self.assertGreater(np.count_nonzero(encosta), 200)
        self.assertGreater(np.count_nonzero(r & encosta) / np.count_nonzero(encosta), .97)

    def test_a_camada_fina_junto_da_parede_continua(self):

        z, y, x = eixos(MM)
        parede = y >= 60
        camada = (y < 60) & (y >= 55.5) & (abs(x - 60) <= 25) & (z >= 30) & (z <= 90)
        r = alisar(camada, MM, parede)
        self.assertGreater(ml(r), .85 * ml(camada))
        self.assertLess(ml(alisar(camada, MM)), .2 * ml(camada))

    def test_as_pontas_planas_ficam_e_as_redondas_arredondam(self):
        corpo, z, *_ = tubo()
        zs = np.flatnonzero(corpo.any((1, 2)))
        plano, redondo = alisar(corpo, MM), alisar(corpo, MM, planas=False)
        for k in (zs[0], zs[-1]):
            self.assertGreater(plano[k].sum(), .95 * corpo[k].sum())
            self.assertLess(redondo[k].sum(), .9 * corpo[k].sum())
        self.assertFalse(plano[zs[0] - 1].any() or plano[zs[-1] + 1].any())

    def test_a_ponta_que_a_serie_corta_continua_plana(self):
        corpo, *_ = tubo(de=0)
        r = alisar(corpo, MM, planas=False)
        self.assertGreater(r[0].sum(), .95 * corpo[0].sum())

    def test_o_que_tem_de_ficar_fica(self):
        corpo, z, y, x = tubo()
        fio = (abs(y - 60) <= 1.5) & (abs(z - 60) <= 1.5) & (x >= 78) & (x <= 100)
        r = alisar(corpo | fio, MM, sempre=fio)
        self.assertFalse((fio & ~r).any())

    def test_a_peca_com_corpo_fica_e_o_farelo_sai(self):
        corpo, z, y, x = tubo()
        outra = np.sqrt((z - 60) ** 2 + (y - 60) ** 2 + (x - 104) ** 2) <= 10
        farelo = np.sqrt((z - 60) ** 2 + (y - 60) ** 2 + (x - 12) ** 2) <= 3
        r = alisar(corpo | outra | farelo, MM)
        self.assertEqual(nd.label(r)[1], 2)
        self.assertGreater((r & outra).sum(), .7 * outra.sum())
        self.assertFalse((r & farelo).any())

    def test_nao_muda_a_entrada_e_a_mascara_pequena_volta_igual(self):
        corpo, *_ = tubo()
        antes = corpo.copy()
        alisar(corpo, MM)
        self.assertTrue((corpo == antes).all())
        for m in (np.zeros((20, 20, 20), bool), np.pad(np.ones((3, 3, 3), bool), 8)):
            r = alisar(m, MM)
            self.assertTrue((r == m).all())
            self.assertIsNot(r, m)

    def test_abrir_tira_so_o_mais_fino_que_a_bola(self):
        corpo, z, y, x = tubo()
        aba = (abs(y - 60) <= 3) & (abs(z - 60) <= 15) & (x >= 78) & (x <= 96)
        r = abrir(corpo | aba, 5.0, MM)
        self.assertLess((r & aba & ~corpo).sum(), .25 * (aba & ~corpo).sum())
        self.assertGreater(ml(r & corpo), .97 * ml(corpo))


class Rotulos(unittest.TestCase):
    def setUp(self):
        z, y, x = eixos(MM)
        corpo = (np.hypot(y - 60, x - 60) <= 20) & (z >= 20) & (z <= 100)

        divisa = 60 + 3 * (-1.0) ** np.round(z / 1.5)
        self.rot = np.where(corpo, np.where(x < divisa, 1, 2), 0).astype(np.uint8)
        self.corpo = corpo

    @staticmethod
    def serra(rot):
        """Quantos voxels trocam de estrutura de um corte para o outro, dentro do que é das duas."""
        a, b = rot[:-1], rot[1:]
        return int(((a != b) & (a > 0) & (b > 0)).sum())

    def test_a_divisa_fica_reta_sem_fresta_nem_sobra(self):
        r = alisar_rotulos(self.rot, MM, onde=self.corpo, sigma_mm=(4.0, 1.5, 1.5))
        self.assertGreater(self.serra(self.rot), 1000)
        self.assertLess(self.serra(r), .05 * self.serra(self.rot))
        self.assertTrue(((r > 0) == self.corpo).all())

    def test_sem_volume_dado_a_borda_de_fora_tambem_e_alisada_e_o_volume_fica(self):
        r = alisar_rotulos(self.rot, MM, sigma_mm=(4.0, 1.5, 1.5))
        self.assertEqual(set(np.unique(r)), {0, 1, 2})
        for v in (1, 2):
            self.assertLess(abs((r == v).sum() / (self.rot == v).sum() - 1), .08)

    def test_o_que_estava_sem_rotulo_dentro_do_volume_recebe_o_vizinho(self):
        rot = self.rot.copy()
        rot[:, :, :36] = 0
        r = alisar_rotulos(rot, MM, onde=self.corpo)
        self.assertTrue((r[self.corpo] > 0).all())
        self.assertTrue((r[:, :, 28:34][self.corpo[:, :, 28:34]] == 1).all())

    def test_vazio_volta_vazio(self):
        self.assertFalse(alisar_rotulos(np.zeros((10, 10, 10), np.uint8), MM).any())


if __name__ == "__main__":
    unittest.main()
