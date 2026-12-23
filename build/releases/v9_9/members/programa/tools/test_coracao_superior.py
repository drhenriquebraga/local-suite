"""Contorno superior do Heart_ai, bordas arteriais e recorte no traçado."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import radai_constructs as rc  # noqa: E402
import radai_geom  # noqa: E402


def cena(sp=(1.5, 1.5, 1.5)):
    """Coração, pericárdio e vasos sintéticos em (sup, post, esq)."""
    forma = [int(round(v / s)) for v, s in zip((150, 150, 150), sp)]
    z, y, x = [(np.arange(n) + 0.5) * s for n, s in zip(forma, sp)]
    z, y, x = np.meshgrid(z, y, x, indexing="ij")
    corpo = (((z - 60) / 45) ** 2 + ((y - 75) / 42) ** 2
             + ((x - 75) / 48) ** 2) <= 1
    crossa = ((abs(z - 101) < 9) & (abs(y - 72) < 12) & (abs(x - 75) < 38))
    aorta = ((y - 60) ** 2 + (x - 60) ** 2 < 12 ** 2) & (z > 70) & (z < 140)
    descendente = (y - 130) ** 2 + (x - 90) ** 2 < 11 ** 2
    modelo = corpo | crossa
    peri = (((z - 58) / 51) ** 2 + ((y - 75) / 44) ** 2
            + ((x - 75) / 50) ** 2) <= 1
    coracao = (corpo | crossa | aorta) & (z < 107)
    return dict(m=coracao, modelo=modelo, aorta=aorta, peri=peri,
                descendente=descendente, grade=radai_geom.Grade(sp))


class Arredondar(unittest.TestCase):
    def test_so_retira_e_so_na_parte_superior(self):
        for sp in ((1.5, 1.5, 1.5), (3.0, 1.0, 1.0), (5.0, 1.2, 1.2)):
            c = cena(sp)
            novo, info = rc.arredondar_coracao(
                c["m"], c["peri"], c["modelo"], c["grade"], aorta=c["aorta"])
            self.assertNotIn("arredondamento", info, sp)
            self.assertFalse((novo & ~c["m"]).any())
            self.assertGreater(info["arredondado_cm3"], 1.0)
            topo = np.flatnonzero(c["m"].any(axis=(1, 2)))[-1]
            abaixo = topo - int(np.ceil(62.0 / sp[0]))
            np.testing.assert_array_equal(novo[:abaixo], c["m"][:abaixo])
            self.assertLessEqual(info["topo_retirado_mm"],
                                 rc.RECUO_MAXIMO_DO_TOPO_MM + 1e-6)

    def test_sem_pericardio_ou_sem_modelo_nada_muda(self):
        c = cena()
        for peri, modelo in ((None, c["modelo"]), (c["peri"], None),
                             (np.zeros_like(c["peri"]), c["modelo"])):
            novo, info = rc.arredondar_coracao(c["m"], peri, modelo, c["grade"])
            np.testing.assert_array_equal(novo, c["m"])
            self.assertEqual(info, {})

    def test_pericardio_truncado_nao_come_o_coracao(self):
        c = cena()
        curto = c["peri"].copy()
        curto[45:] = False
        novo, info = rc.arredondar_coracao(c["m"], curto, c["modelo"],
                                           c["grade"], aorta=c["aorta"])
        self.assertEqual(info["arredondamento"], "recusado")
        np.testing.assert_array_equal(novo, c["m"])

    def test_a_orientacao_da_grade_nao_muda_o_resultado(self):
        c = cena()
        certo, _ = rc.arredondar_coracao(c["m"], c["peri"], c["modelo"],
                                         c["grade"], aorta=c["aorta"])
        lascas = rc.lascas_das_arterias(c["aorta"], certo, c["grade"])
        vira = lambda a: a[::-1, ::-1, ::-1].copy()  # noqa: E731
        grade = radai_geom.Grade((1.5, 1.5, 1.5), ("inf", "ant", "dir"))
        outro, _ = rc.arredondar_coracao(
            vira(c["m"]), vira(c["peri"]), vira(c["modelo"]), grade,
            aorta=vira(c["aorta"]))
        np.testing.assert_array_equal(vira(outro), certo)
        np.testing.assert_array_equal(
            vira(rc.pericardio_do_topo(outro, vira(c["peri"]),
                                       vira(c["aorta"]), grade)),
            rc.pericardio_do_topo(certo, c["peri"], c["aorta"], c["grade"]))
        np.testing.assert_array_equal(
            vira(rc.lascas_das_arterias(vira(c["aorta"]), outro, grade)),
            lascas)


class JuntoDaVeiaPulmonar(unittest.TestCase):
    def setUp(self):
        self.c = c = cena()
        z, y, x = np.mgrid[:100, :100, :100] * 1.5

        c["m"] = (((z - 58) / 54) ** 2 + ((y - 75) / 47) ** 2
                  + ((x - 75) / 53) ** 2 <= 1) & (z < 100)
        self.veia = (abs(z - 80) < 8) & (abs(x - 95) < 8) & (y > 100)
        self.sem, _ = rc.arredondar_coracao(c["m"], c["peri"], c["modelo"],
                                            c["grade"])
        self.com, self.info = rc.arredondar_coracao(
            c["m"], c["peri"], c["modelo"], c["grade"], veias=self.veia)

    def test_so_a_borda_junto_da_veia_recua_e_para_no_pericardio(self):
        saiu = self.sem & ~self.com
        self.assertGreater(int(saiu.sum()), 50)
        self.assertFalse((self.com & ~self.sem).any())
        self.assertFalse((saiu & self.c["peri"]).any())
        from scipy import ndimage
        longe = ndimage.distance_transform_edt(~self.veia, sampling=1.5)
        self.assertLessEqual(float(longe[saiu].max()),
                             3 * rc.CAMPO_DA_VEIA_PULMONAR_MM * 3 ** 0.5)
        dentro = self.veia & (longe == 0) & self.sem & ~self.c["peri"]
        self.assertLess(int((dentro & self.com).sum()),
                        0.5 * int(dentro.sum()))

    def test_abaixo_da_parte_arredondada_a_veia_nao_muda_nada(self):
        baixa = np.roll(self.veia, -35, axis=0)
        novo, _ = rc.arredondar_coracao(
            self.c["m"], self.c["peri"], self.c["modelo"], self.c["grade"],
            veias=baixa)
        np.testing.assert_array_equal(novo, self.sem)


class TopoCheio(unittest.TestCase):
    def test_o_pericardio_enche_so_os_cortes_de_cima(self):
        c = cena()
        menor = c["peri"] & np.roll(c["peri"], 4, 1) & np.roll(c["peri"], 4, 2)
        menor[62:] = False
        solto = np.zeros_like(menor)
        solto[60, 5:8, 5:8] = True
        proibido = np.zeros_like(menor)
        proibido[:, 90:] = True
        novo, info = rc.completar_coracao(
            menor, np.zeros_like(menor), proibido, c["grade"],
            pericardio=c["peri"] | solto, aorta=c["aorta"])
        entrou = novo & ~menor
        cortes = np.flatnonzero(entrou.any(axis=(1, 2)))
        self.assertEqual((cortes[0], cortes[-1]), (56, 61))
        self.assertGreater(info["topo_cheio_cm3"], 0)
        for fora in (proibido, solto, c["aorta"], ~c["peri"]):
            self.assertFalse((entrou & fora).any())
        falta = c["peri"][61] & ~novo[61] & ~proibido[61] & ~c["aorta"][61]
        self.assertEqual(int(falta.sum()), 0)


class Lascas(unittest.TestCase):
    def setUp(self):
        self.grade = radai_geom.Grade((1.5, 1.5, 1.5))
        y, x = np.mgrid[:90, :90] * 1.5
        self.cor = np.zeros((5, 90, 90), bool)
        self.cor[:] = (y - 60) ** 2 + (x - 65) ** 2 < 30 ** 2
        anel = (y - 60) ** 2 + (x - 65) ** 2 < 33 ** 2
        self.filme = np.zeros_like(self.cor)
        self.filme[:] = anel & (y < 45)
        self.filme &= ~self.cor
        self.vaso = np.zeros_like(self.cor)
        self.vaso[:] = (y - 101) ** 2 + (x - 80) ** 2 < 12 ** 2
        self.vaso &= ~self.cor

    def test_a_pelicula_entra_e_o_vaso_encostado_fica_de_fora(self):
        l = rc.lascas_das_arterias(self.filme | self.vaso, self.cor, self.grade)
        np.testing.assert_array_equal(l & self.filme, self.filme)
        self.assertFalse((l & self.vaso).any())

    def test_completar_respeita_o_vizinho(self):
        proibido = np.zeros_like(self.cor)
        proibido[:, :, :40] = True
        novo, info = rc.completar_coracao(self.cor, self.filme, proibido,
                                          self.grade)
        self.assertGreater(info["borda_arterial_cm3"], 0)
        self.assertEqual(info["topo_cheio_cm3"], 0)
        self.assertFalse((novo & ~self.cor & proibido).any())
        np.testing.assert_array_equal(novo & self.cor, self.cor)

    def test_a_espessura_maior_so_vale_na_face_anterior(self):
        y, x = np.mgrid[:90, :90] * 1.5
        coroa = (y - 60) ** 2 + (x - 65) ** 2 < 36 ** 2
        frente, atras = np.zeros_like(self.cor), np.zeros_like(self.cor)
        frente[:] = coroa & (y < 40)
        atras[:] = coroa & (y > 80)
        frente &= ~self.cor
        atras &= ~self.cor
        l = rc.lascas_das_arterias(frente | atras, self.cor, self.grade)
        self.assertEqual(int((l & frente).sum()), int(frente.sum()))
        self.assertLess(int((l & atras).sum()), 0.5 * int(atras.sum()))


class SemPericardio(unittest.TestCase):
    def test_a_borda_so_sai_das_arterias_se_o_coracao_a_recebeu(self):
        import engine as E
        grade = radai_geom.Grade((1.5, 1.5, 1.5))
        modelo = np.zeros((20, 40, 40), bool)
        modelo[4:16, 8:32, 8:32] = True
        coracao = np.zeros_like(modelo)
        coracao[4:16, 9:31, 9:31] = True

        def arterias(receita):
            m = {"heart": coracao.copy(), "heart_model": modelo.copy()}
            E.acabamentos_terminais(m, grade, {"heart": receita})
            return E._bool_seguro(m["great_arteries"])
        np.testing.assert_array_equal(arterias({}), modelo & ~coracao)
        self.assertFalse(arterias({"pericardio_bruto": modelo}).any())


class CederNoTracado(unittest.TestCase):
    @staticmethod
    def circulo(cx, cy, r, n=120):
        t = np.linspace(0, 2 * np.pi, n, endpoint=False)
        return np.column_stack((cx + r * np.cos(t), cy + r * np.sin(t)))

    def test_a_curva_acompanha_o_vizinho_sem_entrar_nele(self):
        cor, eso = self.circulo(0, 0, 40), self.circulo(0, 49.4, 10)
        novo, desvio = radai_geom.ceder_borda(cor, [[eso]], 0.5, 2.0)
        self.assertAlmostEqual(desvio, 0.6, delta=0.05)
        self.assertFalse(radai_geom._dentro_dos_aneis(novo, [eso]).any())
        meio = (novo + np.roll(novo, -1, axis=0)) / 2
        _q, d = radai_geom._na_borda_mais_proxima(meio, [eso])
        dentro = radai_geom._dentro_dos_aneis(meio, [eso])
        self.assertLess(float(d[dentro].max(initial=0.0)), 0.02)
        longe = np.linalg.norm(novo - [0, 49.4], axis=1) > 12
        self.assertAlmostEqual(
            float(np.linalg.norm(novo[longe], axis=1).min()), 40, places=6)

    def test_sem_contato_o_anel_e_o_mesmo(self):
        cor = self.circulo(0, 0, 40)
        novo, desvio = radai_geom.ceder_borda(cor, [[self.circulo(0, 60, 10)]])
        self.assertEqual(desvio, 0.0)
        np.testing.assert_array_equal(novo, cor)

    def test_invasao_funda_nao_e_corrigida_no_tracado(self):
        novo, desvio = radai_geom.ceder_borda(
            self.circulo(0, 0, 40), [[self.circulo(0, 42, 10)]], 0.5, 2.0)
        self.assertIsNone(novo)
        self.assertEqual(desvio, 0.0)

    def test_o_furo_do_vizinho_nao_e_vizinho(self):
        cor = self.circulo(0, 0, 40)
        pulmao = [self.circulo(0, 0, 60), self.circulo(0, 0, 39.5)]
        novo, desvio = radai_geom.ceder_borda(cor, [pulmao], 0.5, 2.0)
        self.assertGreater(desvio, 0.4)
        self.assertLess(float(np.linalg.norm(novo, axis=1).max()), 39.51)

    def test_o_que_mora_no_coracao_nao_passa_da_borda_dele(self):
        cor = self.circulo(0, 0, 40)
        novo, desvio = radai_geom.ceder_borda(
            self.circulo(30.5, 0, 10), [[cor]], 0.5, 2.0, conter=True)
        self.assertAlmostEqual(desvio, 0.5, delta=0.05)
        self.assertTrue(radai_geom._dentro_dos_aneis(novo, [cor]).all())
        meio = (novo + np.roll(novo, -1, axis=0)) / 2
        _q, d = radai_geom._na_borda_mais_proxima(meio, [cor])
        fora = ~radai_geom._dentro_dos_aneis(meio, [cor])
        self.assertLess(float(d[fora].max(initial=0.0)), 0.02)
        dentro = self.circulo(10, 0, 10)
        igual, desvio = radai_geom.ceder_borda(dentro, [[cor]], conter=True)
        self.assertEqual(desvio, 0.0)
        np.testing.assert_array_equal(igual, dentro)
        novo, _d = radai_geom.ceder_borda(
            self.circulo(60, 0, 10), [[cor]], conter=True)
        self.assertIsNone(novo)


if __name__ == "__main__":
    unittest.main(verbosity=2)
