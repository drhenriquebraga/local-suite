"""O esôfago inteiro: primeiro corte cheio, sem falha no meio e ligado ao estômago, sem entrar no que é de outro órgão."""
import sys
import unittest
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import radai_esofago as X  # noqa: E402
import radai_geom  # noqa: E402

SP = (1.5, 1.0, 1.0)


def elipse(forma, cy, cx, ry, rx):
    yy, xx = np.mgrid[:forma[0], :forma[1]]
    return ((yy - cy) / ry) ** 2 + ((xx - cx) / rx) ** 2 <= 1


class Caso(object):
    """Um tórax de brinquedo: esôfago de 75 cortes, espremido entre o coração e a coluna, com aorta, pulmões e estômago."""

    def __init__(self, desvio=0.0, achata=True, junta=1):
        n, f = 100, (90, 100)
        self.hu = np.full((n,) + f, -90, np.int16)
        self.certo, self.aorta, self.osso, self.pulmao, self.cor, self.est = (np.zeros((n,) + f, bool) for _ in range(6))
        for z in range(n):
            aperto = np.exp(-((z - 50) / 9.0) ** 2) if achata else 0.0
            self.pulmao[z] = ~elipse(f, 48, 50, 40, 30)
            self.osso[z] = elipse(f, 76 - 7.0 * aperto, 50, 12, 14)
            self.aorta[z] = elipse(f, 60, 72, 9, 9)
            if 30 <= z < 70:
                self.cor[z] = elipse(f, 22 + 3.0 * aperto, 50, 24, 26)
            if z < 22:
                self.est[z] = elipse(f, 44, 66, 14, 14) if z > 8 else elipse(f, 44, 60, 16, 24)
            if z >= 20:
                self.certo[z] = elipse(f, 53, 50 + desvio * np.exp(-((z - 50) / 10.0) ** 2), 6 - 2.6 * aperto, 6 + 2.3 * aperto)
        for quem in (self.aorta, self.osso, self.pulmao, self.cor, self.est):
            self.certo &= ~quem
        for quem, v in ((self.pulmao, -850), (self.osso, 500), (self.aorta, 170), (self.cor, 150), (self.est, 45),
                        (self.certo, 40)):
            self.hu[quem] = v
        self.hu = self.hu + np.random.default_rng(7).normal(0, 9, self.hu.shape).astype(np.int16)
        self.sp = (SP[0] * junta,) + SP[1:]
        for k in ("hu", "certo", "aorta", "osso", "pulmao", "cor", "est"):
            setattr(self, k, getattr(self, k)[junta // 2::junta])
        self.rede = self.certo.copy()

    def nunca(self):
        return self.aorta | self.osso | self.pulmao

    def corrige(self, borda=(False, False), rede=None):
        return X.completar(self.rede if rede is None else rede, self.hu, self.sp, self.nunca(), self.cor, self.est, borda)


def dice(a, b):
    return 2.0 * (a & b).sum() / max(1, a.sum() + b.sum())


def afina(corte, parte):
    n = max(1, int(round(corte.sum() * parte)))
    d = ndi.distance_transform_edt(corte)
    d = d + np.linspace(0, 1e-3, d.size).reshape(d.shape)
    d[~corte] = -1
    return d >= np.partition(d.ravel(), -n)[-n]


class Meio(unittest.TestCase):
    def test_falha_atras_do_coracao_volta_achatada(self):
        c = Caso()
        c.rede[43:58] = False
        novo, nota = c.corrige()
        self.assertTrue(novo[20:].any((1, 2)).all())
        self.assertGreater(dice(novo[43:58], c.certo[43:58]), 0.78)
        self.assertTrue((novo[32:43] == c.certo[32:43]).all() and (novo[58:88] == c.certo[58:88]).all())
        volta = [X.circunferencia(novo[z], SP[1:]) for z in range(43, 58)]
        self.assertGreater(min(volta), 0.90 * X.circunferencia(c.certo[35], SP[1:]))
        ys, xs = np.nonzero(novo[50])
        self.assertGreater(np.ptp(xs), 1.4 * np.ptp(ys))
        self.assertAlmostEqual(nota["falhas"][0], 22.5, delta=.1)
        self.assertIn("Esofago completado", X.observacao(nota))

    def test_o_trecho_refeito_segue_o_esofago_deslocado(self):
        c = Caso(desvio=-7.0, achata=False)
        c.rede[42:59] = False
        novo, _ = c.corrige()
        self.assertGreater(dice(novo[42:59], c.certo[42:59]), 0.75)
        self.assertLess(np.nonzero(novo[50])[1].mean(), 46.0)

    def test_nada_entra_em_osso_aorta_e_pulmao(self):
        c = Caso()
        c.rede[40:62] = False
        novo, _ = c.corrige()
        self.assertFalse((novo & (c.nunca() | c.est)).any())

    def test_o_coracao_so_cede_a_borda(self):
        c = Caso(achata=False)
        c.rede[43:58] = False
        c.cor[43:58, :54] |= c.certo[43:58, :54]
        novo, _ = c.corrige()
        for z in (45, 50, 55):
            cedido = ndi.distance_transform_edt(c.cor[z], sampling=SP[1:])[novo[z] & c.cor[z]]
            self.assertGreater(cedido.size, 12)
            self.assertLessEqual(cedido.max(), 3.0 + 1e-6)

    def test_corte_bom_nao_muda(self):
        c = Caso()
        novo, nota = c.corrige()
        self.assertTrue((novo[32:] == c.certo[32:]).all())
        self.assertEqual(nota["refeito_mm"], 0)
        self.assertEqual(X.observacao(nota), "")

    def test_trecho_longo_e_fino_e_da_pessoa(self):
        c = Caso(achata=False)
        for z in range(35, 70):
            c.rede[z] = afina(c.certo[z], 0.4)
        novo, nota = c.corrige()
        self.assertEqual(nota["refeito_mm"], 0)
        self.assertTrue((novo[38:66] == c.rede[38:66]).all())

    def test_corte_murcho_sozinho_enche(self):
        c = Caso(achata=False)
        for z in (54, 55, 56):
            c.rede[z] = afina(c.certo[z], 0.2)
        novo, _ = c.corrige()
        for z in (54, 55, 56):
            self.assertGreater(novo[z].sum(), 0.85 * c.certo[z].sum())

    def test_ilha_ao_lado_nao_esconde_o_corte_murcho(self):
        c = Caso(achata=False)
        for z in (54, 55, 56):
            c.rede[z] = afina(c.certo[z], 0.2)
        c.rede[54:57, 50:56, 26:33] = True
        novo, _ = c.corrige()
        for z in (54, 55, 56):
            self.assertGreater((novo[z] & c.certo[z]).sum(), 0.85 * c.certo[z].sum())
            self.assertFalse(novo[z, :, :36].any())

    def test_falha_longa_demais_fica_aberta_e_avisa(self):
        c = Caso()
        c.rede[32:78] = False
        _, nota = c.corrige()
        self.assertTrue(nota["abertas"])
        self.assertIn("nao foi completada", X.observacao(nota))


class Pontas(unittest.TestCase):
    def test_primeiro_corte_sai_com_a_secao_inteira(self):
        c = Caso()
        c.rede[90:] = False
        for z, parte in ((89, .06), (88, .3), (87, .6), (86, .8)):
            c.rede[z] = afina(c.certo[z], parte)
        novo, nota = c.corrige()
        self.assertFalse(novo[90:].any())
        for z in range(86, 90):
            self.assertGreater(dice(novo[z], c.certo[z]), 0.85)
        self.assertGreater(nota["topo_mm"], 0)

    def test_ponta_que_so_emagrece_tambem_enche(self):
        c = Caso()
        c.rede[90:] = False
        for z, parte in ((89, .55), (88, .65), (87, .75)):
            c.rede[z] = afina(c.certo[z], parte)
        novo, _ = c.corrige()
        for z in range(87, 90):
            self.assertGreater(novo[z].sum(), 0.9 * c.certo[z].sum())

    def test_quando_a_tc_corta_o_esofago_ele_vai_ate_a_borda(self):
        c = Caso()
        c.rede[96:] = False
        novo, _ = c.corrige(borda=(False, True))
        self.assertTrue(novo[96:].any((1, 2)).all())
        novo, _ = c.corrige(borda=(False, False))
        self.assertFalse(novo[96:].any())

    def test_o_fim_entra_no_estomago(self):
        c = Caso()
        c.rede[:28] = False
        solto = X.Tubo(c.rede, c.hu, c.nunca(), c.cor, c.est, SP)
        self.assertEqual(solto.contato(), 0)
        novo, nota = c.corrige()
        self.assertEqual(nota["estomago"], "ligado")
        t = X.Tubo(novo, c.hu, c.nunca(), c.cor, c.est, SP)
        self.assertGreaterEqual(t.contato(), 90)
        self.assertEqual(ndi.label(novo | c.est, X.VIZ)[1], 1)
        for z in range(22, 28):
            self.assertGreater(dice(novo[z], c.certo[z]), 0.8)

    def test_falha_perto_da_ponta_nao_faz_a_ponta_murcha_passar(self):
        c = Caso(achata=False)
        c.rede[:30] = False
        for z, parte in ((30, 0.15), (37, 0.6), (38, 0.5), (39, 0.4), (40, 0.3), (41, 0.2)):
            c.rede[z] = afina(c.certo[z], parte)
        c.rede[42:60] = False
        novo, nota = c.corrige()
        self.assertEqual(nota["estomago"], "ligado")
        cheia = c.certo[30].sum()
        for z in range(24, 60):
            self.assertGreater(novo[z].sum(), 0.8 * cheia, z)

    def test_a_lasca_em_volta_do_estomago_sai(self):
        c = Caso(achata=False)
        t = X.Tubo(c.certo, c.hu, c.nunca(), c.cor, c.est, SP)
        area = float(c.certo[30].sum())
        t.estomago[:] = False
        t.estomago[:20, 40:70, 40:70] = True
        t.m[:20] = False
        inteiro = t.m.copy()
        for z in (17, 18, 19):
            t.m[z, 38:40, 48:54] = True
        self.assertTrue(t.ligado(area))
        t.sem_lasca(40, area)
        self.assertTrue((t.m == inteiro).all())

        t.estomago[:] = False
        t.estomago[:20, 40:70, 60:80] = True
        t.m[14:20, 47:59, 57:60] = True
        so_por_ela = t.m.copy()
        self.assertTrue(t.ligado(area))
        t.sem_lasca(40, area)
        self.assertTrue((t.m == so_por_ela).all())
        t.estomago[:] = False
        t.sem_lasca(40, area)
        self.assertTrue((t.m == so_por_ela).all())

    def test_estomago_ao_lado_liga_com_um_tubo_do_calibre_do_esofago(self):
        for quina in (False, True):
            c = Caso()
            c.est[:] = False
            c.est[10:44] = np.array([elipse((90, 100), 50, 26, 12, 8)] * 34)
            if quina:
                c.osso[:, 53:, 36:42] = True
            novo, nota = c.corrige()
            self.assertEqual(nota["estomago"], "ligado")
            self.assertEqual(ndi.label(novo | c.est, X.VIZ)[1], 1)
            self.assertFalse((novo & (c.nunca() | c.est)).any())

            meio = novo[:, :, 39].sum() * SP[0] * SP[1]
            cheio = np.pi * 36
            self.assertGreater(meio, (0.6 if quina else 0.9) * cheio)
            self.assertLess(meio, 1.8 * cheio)

    def test_sem_estomago_na_tc_o_fim_nao_inventa_caminho(self):
        c = Caso()
        c.est[:] = False
        c.rede[:40] = False
        novo, nota = c.corrige()
        self.assertEqual(nota["estomago"], "sem_estomago")
        self.assertFalse(novo[:40].any())

    def test_estomago_longe_demais_avisa(self):
        c = Caso()
        c.est[:] = False
        c.est[0:3] = elipse((90, 100), 44, 60, 10, 10)
        c.rede[:32] = False
        c.osso[4:24] |= True
        novo, nota = c.corrige()
        self.assertEqual(nota["estomago"], "sem_caminho")
        self.assertIn("nao chega", X.observacao(nota))


class CorteGrosso(unittest.TestCase):
    """A TC de planejamento costuma ter corte de 3 a 5 mm."""

    def test_as_tres_regras_valem_com_corte_de_4_5_mm(self):
        c = Caso(junta=3)
        topo = np.flatnonzero(c.certo.any((1, 2)))[-1] - 2
        meio, fim = slice(15, 18), slice(0, 9)
        c.rede[topo + 1:] = False
        c.rede[topo] = afina(c.certo[topo], .2)
        c.rede[meio] = False
        c.rede[fim] = False
        novo, nota = c.corrige()
        self.assertGreater(dice(novo[topo], c.certo[topo]), 0.85)
        self.assertFalse(novo[topo + 1:].any())
        self.assertGreater(dice(novo[meio], c.certo[meio]), 0.75)
        self.assertEqual(nota["estomago"], "ligado")
        self.assertEqual(ndi.label(novo | c.est, X.VIZ)[1], 1)
        self.assertFalse((novo & (c.nunca() | c.est)).any())


class Limpeza(unittest.TestCase):
    def test_ilha_sai_e_o_tubo_fica_uma_peca(self):
        c = Caso()
        c.rede[60:63, 20:23, 40:43] = True
        c.rede[45:50] = False
        novo, _ = c.corrige()
        self.assertFalse(novo[60:63, 20:23, 40:43].any())
        self.assertEqual(ndi.label(novo, X.VIZ)[1], 1)

    def test_a_luz_de_ar_do_esofago_dilatado_sai_da_traqueia(self):
        f = (90, 100)
        traqueia, parede = np.zeros((40,) + f, bool), np.zeros((40,) + f, bool)
        for z in range(40):
            traqueia[z] = elipse(f, 30, 50, 8, 8)
            if 8 <= z < 30:
                luz = elipse(f, 53, 50, 8, 8)
                traqueia[z] |= luz
                parede[z] = elipse(f, 53, 50, 10, 10) & ~luz
            else:
                parede[z] = elipse(f, 53, 50, 6, 6)
        parede[18:20] &= np.arange(90)[None, :, None] > 60
        parede[17] = parede[20] = elipse(f, 53, 50, 10, 10)
        traqueia[17] &= ~parede[17]
        traqueia[20] &= ~parede[20]
        fora = X.luz_na_traqueia(parede, traqueia, SP)
        self.assertTrue((fora[8:30] == traqueia[8:30] & (np.arange(90)[None, :, None] > 42)).all())
        self.assertFalse(fora[:8].any() or fora[30:].any())
        self.assertFalse(X.luz_na_traqueia(parede, np.where(np.arange(90)[None, :, None] > 42, False, traqueia), SP).any())

    def test_a_luz_sai_mesmo_quando_ocupa_a_tc_inteira(self):
        """Sem um corte de esôfago cheio ao lado, quem mostra que a peça é a luz é a parede em volta dela."""
        f = (90, 100)
        luz = elipse(f, 53, 50, 8, 8)
        traqueia = np.repeat((elipse(f, 30, 50, 8, 8) | luz)[None], 24, 0)
        parede = np.repeat((elipse(f, 53, 50, 10, 10) & ~luz)[None], 24, 0)
        self.assertTrue((X.luz_na_traqueia(parede, traqueia, SP) == luz[None]).all())


class NaSerie(unittest.TestCase):
    def monta(self, sentido, ordem, vira):
        c = Caso()
        c.rede[43:58] = False
        c.rede[:26] = False

        def f(a):
            return np.ascontiguousarray(a[tuple(slice(None, None, v) for v in vira)].transpose(ordem))
        masks = {"esophagus": f(c.rede), "aorta": f(c.aorta), "vertebrae_T7": f(c.osso), "lung_left": f(c.pulmao),
                 "heart_model": f(c.cor | c.certo), "stomach": f(c.est)}
        masks["heart_model"] &= ~masks["esophagus"]
        grade = radai_geom.Grade(tuple(SP[i] for i in ordem), sentido)
        falas = []
        notas = X.na_serie(masks, grade, f(c.hu), log=falas.append)
        return c, {k: v.transpose(np.argsort(ordem))[tuple(slice(None, None, v) for v in vira)] for k, v in masks.items()}, notas, falas

    def test_vale_em_qualquer_orientacao_e_o_coracao_cede(self):
        prontos = [self.monta(*q) for q in ((("sup", "post", "esq"), (0, 1, 2), (1, 1, 1)),
                                            (("inf", "post", "dir"), (0, 1, 2), (-1, 1, -1)),
                                            (("esq", "ant", "sup"), (2, 1, 0), (1, -1, 1)))]
        for c, masks, notas, falas in prontos:
            self.assertTrue((masks["esophagus"] == prontos[0][1]["esophagus"]).all())
            self.assertTrue(masks["esophagus"][22:].any((1, 2)).all())
            self.assertEqual(ndi.label(masks["esophagus"] | masks["stomach"], X.VIZ)[1], 1)
            self.assertFalse((masks["esophagus"] & masks["heart_model"]).any())
            self.assertIn("esophagus", notas)
            self.assertTrue(any("esofago:" in v for v in falas))

    def test_sem_esofago_nada_acontece(self):
        self.assertEqual(X.na_serie({"aorta": np.ones((4, 4, 4), bool)}, None, None), {})

    def test_correcao_que_estouraria_o_volume_se_desfaz(self):
        antes = X.GANHA_ML, X.SAI_NO_MAXIMO
        try:
            X.GANHA_ML = -1e6
            c, masks, notas, falas = self.monta(("sup", "post", "esq"), (0, 1, 2), (1, 1, 1))
        finally:
            X.GANHA_ML, X.SAI_NO_MAXIMO = antes
        self.assertEqual(notas, {})
        self.assertTrue((masks["esophagus"] == c.rede).all())
        self.assertTrue(any("mantido como a rede entregou" in v for v in falas))


class NoMotor(unittest.TestCase):
    """A ligação com a montagem."""

    @classmethod
    def setUpClass(cls):
        import os
        import tempfile
        cls.pasta = tempfile.TemporaryDirectory(prefix="radai_esofago_", ignore_cleanup_errors=True)
        os.environ.setdefault("RADAI_CALIB_DIR", cls.pasta.name)
        import engine
        cls.E = engine

    def test_vem_antes_dos_vasos_das_margens_e_do_coracao(self):
        ordem = [e for e, _ in self.E.ORDEM_DO_FULL]
        self.assertLess(ordem.index("refino"), ordem.index("esofago"))
        for depois in ("vasos", "margens", "coracao_do_modelo", "compostos"):
            self.assertLess(ordem.index("esofago"), ordem.index(depois))
        self.assertIn("radai_esofago", self.E.MODULOS_DO_POS)

    def test_o_que_a_correcao_le_continua_na_memoria(self):
        tem = {"esophagus", "stomach", "aorta", "liver", "trachea", "vertebrae_T8", "lung_lower_lobe_left", "heart", "femur_left"}
        plano = self.E.plano_de_rotulos({"esophagus"}, tem)
        self.assertTrue(tem - {"femur_left"} <= plano)
        self.assertNotIn("femur_left", plano)
        self.assertNotIn("stomach", self.E.plano_de_rotulos({"femur_left"}, tem))

    def test_ler_os_vizinhos_nao_faz_rodar_outra_rede(self):
        E = self.E
        de_outra_rede = {"mediastinum", "thoracic_cavity", "abdominal_cavity", "pericardium", "rectum", "colon", "bag_bowel",
                         "bag_bowel_oar", "anus", "heart_model"}
        catalogo = set(E.TS_MAP) | set(E.COMPOSTOS) | set(E.CONSTRUCOES_POR_SAIDA()) | de_outra_rede
        com = E.plano_de_rotulos({"esophagus"}, catalogo)
        consulta = X.consulta
        X.consulta = lambda _nome: ()
        try:
            sem = E.plano_de_rotulos({"esophagus"}, catalogo)
        finally:
            X.consulta = consulta
        self.assertEqual((com - sem) & de_outra_rede, set())
        self.assertFalse(set(consulta("esophagus")) & de_outra_rede)

    def test_preparo_completa_e_explica(self):
        c = Caso()
        c.rede[43:58] = False
        masks = {"esophagus": c.rede, "aorta": c.aorta, "vertebrae_T7": c.osso, "lung_lower_lobe_left": c.pulmao,
                 "stomach": c.est}
        grade = radai_geom.Grade(SP, ("sup", "post", "esq"))
        fora, meta = self.E.preparar_full(masks, grade=grade, volume_hu=c.hu.astype(np.float32), modalidade="CT",
                                          para={"esophagus"})
        novo = np.asarray(fora["esophagus"], dtype=bool)
        self.assertTrue(novo[43:58].any((1, 2)).all())
        self.assertIn("Esofago completado", meta["observacoes"]["esophagus"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
