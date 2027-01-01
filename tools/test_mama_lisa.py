# -*- coding: utf-8 -*-
"""A mama entregue sem cauda, sem ilha e sem entalhe na pele."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import engine as E  # noqa: E402
import radai_constructs as C  # noqa: E402
import radai_geom as G  # noqa: E402
import radai_skin as S  # noqa: E402

SP = (2.0, 2.0, 2.0)
FORMA = (60, 80, 140)


def cena():
    """Tórax em arco com uma mama de cada lado; a esquerda com entalhe na frente, cauda para a axila e uma ilha."""
    z, y, x = np.mgrid[:FORMA[0], :FORMA[1], :FORMA[2]].astype(np.float32)
    parede = ((y - 80) / 48) ** 2 + ((x - 70) / 56) ** 2 <= 1
    cupula = lambda cx: ((z - 30) / 22) ** 2 + ((y - 44) / 26) ** 2 + ((x - cx) / 25) ** 2 <= 1
    corpo = parede | cupula(102) | cupula(38)
    esq, dir_ = cupula(102) & ~parede, cupula(38) & ~parede
    entalhe = (np.abs(x - 98) < 4) & (y < 27) & (np.abs(z - 30) < 8)
    cauda = (np.abs(z - 30) < 3) & (np.abs(y - 58 - (x - 118) * 1.5) < 3) & (x > 112) & (x < 127)
    ilha = (z - 30) ** 2 + (y - 70) ** 2 + (x - 132) ** 2 <= 9
    corpo |= cauda | ilha
    return corpo, parede, esq, dir_, entalhe & esq, cauda & ~esq & ~parede, ilha


class Mama(unittest.TestCase):
    def setUp(self):
        self.g = G.Grade(SP)
        self.corpo, self.parede, self.esq, self.dir, self.entalhe, self.cauda, self.ilha = cena()
        self.ruim = (self.esq & ~self.entalhe) | self.cauda | self.ilha

    def test_o_caso_montado_tem_os_tres_defeitos(self):
        self.assertGreater(self.entalhe.sum(), 200)
        self.assertGreater(self.cauda.sum(), 60)
        self.assertGreater((self.ilha & ~self.esq).sum(), 20)

    def test_entalhe_enche_e_cauda_e_ilha_saem(self):
        r, info = C.alisar_a_mama(self.ruim, self.corpo, self.parede, self.g)
        self.assertGreater((r & self.entalhe).sum(), 0.95 * self.entalhe.sum())
        from scipy import ndimage
        longe = ndimage.distance_transform_edt(~self.esq, sampling=SP)
        self.assertGreater(((self.cauda | self.ilha) & (longe > 8)).sum(), 60)
        self.assertFalse((r & (longe > 8)).any())
        self.assertGreater(info["saiu_cm3"], 0.5)
        resto = self.esq & ~self.entalhe
        self.assertGreater((r & resto).sum(), 0.96 * resto.sum())

    def test_mama_boa_quase_nao_muda(self):
        r, _i = C.alisar_a_mama(self.dir, self.corpo, self.parede, self.g)
        self.assertLess((r ^ self.dir).sum(), 0.05 * self.dir.sum())

    def test_nada_entra_no_vizinho_nem_sai_da_pele(self):
        r, _i = C.alisar_a_mama(self.ruim, self.corpo, self.parede | self.dir, self.g)
        self.assertFalse((r & (self.parede | self.dir)).any())
        self.assertFalse((r & ~self.corpo).any())

    def test_mama_fina_nao_some(self):
        z, y, x = np.mgrid[:FORMA[0], :FORMA[1], :FORMA[2]].astype(np.float32)
        fina = (((y - 80) / 52) ** 2 + ((x - 70) / 60) ** 2 <= 1) & ~self.parede & (np.abs(z - 30) < 18) & (x > 80) & (x < 118)
        r, _i = C.alisar_a_mama(fina, self.parede | fina, self.parede, self.g)
        self.assertGreater((r & fina).sum(), 0.85 * fina.sum())

    def test_o_resultado_nao_depende_da_orientacao_da_matriz(self):
        certo, _i = C.alisar_a_mama(self.ruim, self.corpo, self.parede, self.g)
        for sentido in (("inf", "post", "esq"), ("sup", "ant", "dir")):
            g = G.Grade(SP, sentido)
            de = lambda a: S._de_canonico(a, g)
            r, _i = C.alisar_a_mama(de(self.ruim), de(self.corpo), de(self.parede), g)
            np.testing.assert_array_equal(S._para_canonico(r, g), certo)

    def test_sem_a_pele_so_tira_o_que_sobra(self):
        r, _i = C.alisar_a_mama(self.ruim, None, self.parede, self.g)
        self.assertFalse((r & self.ilha & ~self.esq).any())

    def test_a_etapa_do_motor_trata_os_dois_lados(self):
        pulmao = np.zeros(FORMA, bool)
        pulmao[10:50, 60:78, 40:100] = True
        masks = {"breast_left": self.ruim.copy(), "breast_right": self.dir.copy(), "lung_left": pulmao, "rib_left_5": self.parede & ~pulmao}
        frases = []
        self.assertEqual(sorted(E.alisar_as_mamas(masks, self.g, self.corpo, log=frases.append)), ["breast_left", "breast_right"])
        esq, dir_ = (np.asarray(masks[k]) > 0 for k in ("breast_left", "breast_right"))
        self.assertGreater((esq & self.entalhe).sum(), 0.95 * self.entalhe.sum())
        self.assertFalse((esq & dir_).any())
        self.assertFalse((esq & self.parede).any())
        self.assertTrue(any("breast_left" in f for f in frases))

    def test_o_full_chama_o_acabamento(self):
        fonte = Path(E.__file__).read_text(encoding="utf-8")
        passo = fonte.split("def _passo_glandula_por_lado", 1)[1].split("def _passo_fusao", 1)[0]
        self.assertIn("alisar_as_mamas", passo)

    def test_parede_de_dentro_nao_vira_pele(self):

        corpo = self.corpo.copy()
        corpo[:, 2:45, 20:130] = True
        mama = self.esq & (np.mgrid[:FORMA[0], :FORMA[1], :FORMA[2]][1] >= 28)
        barra = np.zeros(FORMA, bool)
        barra[24:36, 20:23, 96:106] = True
        r, info = C.alisar_a_mama(mama, corpo, self.parede | barra, self.g)
        self.assertNotIn("alisada", info)
        self.assertEqual(int(r[:, 23:27, 96:106].sum()), 0)


if __name__ == "__main__":
    unittest.main()
