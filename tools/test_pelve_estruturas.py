"""Cadeias separadas, reto e loja prostática em peças geométricas, sem redes nem exame."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import numpy as np
from scipy import ndimage as nd
import radai_assoalho as assoalho
import radai_pelve as perfil
import radai_pelve_cadeias as cadeias
import radai_pelve_loja as loja
import radai_pelve_reto as reto

MM = (1.5,) * 3
FORMA = (110, 150, 170)
MEIO = 85
Z, Y, X = np.ogrid[:FORMA[0], :FORMA[1], :FORMA[2]]


def tubo(y, x, raio, z0, z1):
    """Cilindro vertical. y e x podem variar com o corte."""
    return (Z >= z0) & (Z < z1) & ((Y - y) ** 2 + (X - x) ** 2 <= raio ** 2)


def pelve():
    """Bacia simplificada: z para a cabeça, y para trás, x para a esquerda do paciente."""
    org = {}
    org["sacrum"] = (np.abs(X - MEIO) < 30) & (Z >= 40) & (Z < 90) & (Y > 118 - .35 * (Z - 40)) & (Y < 140 - .35 * (Z - 40))
    for lado, s in (("right", -1), ("left", 1)):
        x = (X - MEIO) * s
        org["hip_" + lado] = ((x > 48) & (x < 58) & (Z >= 10) & (Z < 90) & (Y > 40) & (Y < 118)) | (
            (x > 2) & (x < 50) & (Z >= 14) & (Z < 34) & (Y > 38) & (Y < 48))
        org["femur_" + lado] = tubo(70, MEIO + 66 * s, 9, 0, 44)

        yv = np.where(Z >= 76, 100, 100 - (76 - Z) * .9)
        xv = MEIO + s * np.where(Z >= 76, 16, 16 + (76 - Z) * .42)
        org["iliac_artery_" + lado] = tubo(yv, xv, 3, 34, 108)
        org["iliac_vena_" + lado] = tubo(yv + 6, xv, 4, 34, 108)
        org["iliopsoas_" + lado] = tubo(yv - 6, xv + 12 * s, 7, 34, 100)
    org["urinary_bladder"] = ((Z - 52) / 20) ** 2 + ((Y - 68) / 18) ** 2 + ((X - MEIO) / 20) ** 2 <= 1
    org["colon"] = tubo(96 - np.clip(Z - 72, 0, 40) * 1.2, MEIO, 8, 70, 100)
    org["small_bowel"] = np.zeros(FORMA, bool)
    org["prostate"] = np.zeros(FORMA, bool)
    return org


def linfonodos(org):
    perto = np.zeros(FORMA, bool)
    for lado in ("right", "left"):
        v = org["iliac_artery_" + lado] | org["iliac_vena_" + lado]
        perto |= nd.distance_transform_edt(~v, sampling=MM) <= 9
        s = 1 if lado == "left" else -1

        perto |= ((X - MEIO) * s > 34) & ((X - MEIO) * s < 46) & (Y > 66) & (Y < 104) & (Z >= 30) & (Z < 78)
    perto |= (np.abs(X - MEIO) < 26) & (Z >= 56) & (Z < 88) & (Y > 108 - .35 * (Z - 40)) & (Y <= 118 - .35 * (Z - 40))
    osso = org["sacrum"] | org["hip_left"] | org["hip_right"]
    return perto & ~osso & (Z >= 30) & (Z < 104)


class Cadeias(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.org = pelve()
        cls.nos = linfonodos(cls.org)
        cls.rot, cls.marcos = cadeias.separar(cls.nos, cls.org, MM)

    def test_reparte_sem_tirar_nem_por(self):
        np.testing.assert_array_equal(self.rot > 0, self.nos)
        self.assertEqual(len(cadeias.NOMES), len(perfil.CADEIAS))
        self.assertEqual(set(np.unique(self.rot)) - {0}, set(range(1, 10)))

    def test_nomes_na_ordem_dos_rotulos(self):
        partes = dict(comum="IliacCom", externa="IliacExt", interna="IliacInt", obturatoria="Obturat")
        for nome, saida in zip(cadeias.NOMES, perfil.CADEIAS):
            if nome == "presacral":
                self.assertEqual(saida, "LN_Presacral_ai")
                continue
            parte, lado = nome.split("_")
            self.assertEqual(saida, "LN_%s_%s_ai" % (partes[parte], {"D": "R", "E": "L"}[lado]))

    def test_lados_e_alturas(self):
        meio = self.marcos["meio"]
        for i, nome in enumerate(cadeias.NOMES, 1):
            z, y, x = np.where(self.rot == i)
            if nome.endswith("_D"):
                self.assertLess(x.mean(), meio, nome)
            elif nome.endswith("_E"):
                self.assertGreater(x.mean(), meio, nome)
        for l in "DE":
            alto = self.marcos["lados"][l]["bifurcacao"]
            media = {p: np.argwhere(self.rot == cadeias.NOMES.index(p + "_" + l) + 1).mean(0) for p in cadeias.CADEIAS}
            self.assertGreater(media["comum"][0], alto - 2)
            self.assertLess(media["externa"][1], media["interna"][1], "a externa fica à frente da interna")
            self.assertLess(media["obturatoria"][0], media["interna"][0], "a obturatória fica abaixo da interna")

    def test_vazio_e_referencia_ausente(self):
        rot, _ = cadeias.separar(np.zeros(FORMA, bool), self.org, MM)
        self.assertFalse(rot.any())
        with self.assertRaises(ValueError):
            cadeias.separar(self.nos, dict(self.org, sacrum=np.zeros(FORMA, bool)), MM)


class Assoalho(unittest.TestCase):
    def test_o_elevador_do_anus_e_o_limite(self):
        """A cavidade da rede invade a fossa isquiorretal; a lâmina clara entre as duas gorduras a detém."""
        ct = np.full(FORMA, -100, np.int16)
        canal = tubo(90, MEIO, 9, 0, 70)
        raio = np.hypot(np.broadcast_to(X - MEIO, FORMA), np.broadcast_to(Y - 90, FORMA))
        funil = 12 + np.clip(np.broadcast_to(Z, FORMA) - 12, 0, 60) * .9
        lamina = np.abs(raio - funil) < 1.4
        ct[lamina] = 45
        ct[canal] = 35
        rede = (raio < funil + 5) & (Z >= 8) & (Z < 62)
        nova, crista = assoalho.refinar(ct, rede, canal, np.zeros(FORMA, bool), MM, 60)
        corte = slice(20, 50)
        fora = (raio > funil + 2.5)[corte]
        dentro = (raio < funil - 3)[corte] & rede[corte]
        self.assertGreater((rede[corte] & fora).sum(), 1000)
        self.assertLess((nova[corte] & fora).sum(), .15 * (rede[corte] & fora).sum())
        self.assertGreater((nova[corte] & dentro).sum(), .97 * dentro.sum())
        self.assertTrue(crista.any())

    def test_sem_orgao_nada_muda(self):
        c = tubo(80, MEIO, 20, 10, 40)
        nova, crista = assoalho.refinar(np.zeros(FORMA, np.int16), c, np.zeros(FORMA, bool), np.zeros(FORMA, bool), MM)
        np.testing.assert_array_equal(nova, c)
        self.assertFalse(crista.any())

    def test_sem_cavidade_ou_com_valor_perdido_nao_ha_contorno(self):
        orgao, vazio, c = tubo(90, MEIO, 9, 0, 70), np.zeros(FORMA, bool), tubo(90, MEIO, 25, 10, 60)
        ct = np.zeros(FORMA, np.int16)
        for cavidade, teto in ((vazio, 60), (vazio, None), (c, 10), (c, -3)):
            with self.subTest(teto=teto), self.assertRaisesRegex(ValueError, "Cavidade pélvica ausente"):
                assoalho.refinar(ct, cavidade, orgao, vazio, MM, teto)
        inteira = ct.astype(np.float32)
        np.testing.assert_array_equal(assoalho.refinar(inteira, c, orgao, vazio, MM, 60)[0], assoalho.refinar(ct, c, orgao, vazio, MM, 60)[0])
        for valor in (np.nan, np.inf):
            furada = inteira.copy()
            furada[30:40] = valor
            with self.subTest(valor=valor), self.assertRaisesRegex(ValueError, "não finitos"):
                assoalho.refinar(furada, c, orgao, vazio, MM, 60)


class Reto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        org = pelve()
        ct = np.full(FORMA, 40, np.int16)
        cav = (np.hypot((X - MEIO) / 40, (Y - 86) / 38) < 1) & (Z >= 14) & ~org["sacrum"] & ~org["hip_left"] & ~org["hip_right"]
        ct[cav] = -100
        cls.reto = tubo(96, MEIO, 8, 6, 72)
        ct[cls.reto] = 35
        ct[org["urinary_bladder"]] = 5
        nos = linfonodos(org) & ~cls.reto & ~org["urinary_bladder"]
        rot, m = cadeias.separar(nos, org, MM)
        cls.org, cls.rot = org, rot
        parede = org["sacrum"] | org["hip_left"] | org["hip_right"]
        cls.topo = 72
        cls.r = reto.montar(ct, cls.reto, org["colon"], cav, org["urinary_bladder"], parede, rot, MM, cls.topo,
                            max(p["cabeca"] for p in m["lados"].values()) + 7, min(p["bifurcacao"] for p in m["lados"].values()) - 1)
        cls.parede = parede

    def test_mesorreto_envolve_o_reto_e_acaba_no_nivel(self):
        m = self.r["mesorreto"]
        corte = slice(30, 60)
        self.assertTrue((m[corte] | ~self.reto[corte]).all(), "o reto fica inteiro dentro do mesorreto")
        self.assertGreater(m[corte].sum(), 1.5 * self.reto[corte].sum())
        self.assertFalse(m[self.topo + 1:].any())
        self.assertEqual(nd.label(m, np.ones((3, 3, 3)))[1], 1)

    def test_uniao_sem_comuns_externas_bexiga_e_osso(self):
        u = self.r["uniao"]
        for i, nome in enumerate(cadeias.NOMES, 1):
            if nome.split("_")[0] in ("comum", "externa"):
                self.assertFalse((u & (self.rot == i)).any(), nome)
        self.assertTrue((u | ~self.r["mesorreto"]).all())
        self.assertFalse((u & self.org["urinary_bladder"]).any())
        self.assertFalse((u & self.parede).any())
        for nome in ("obturatoria_D", "obturatoria_E"):
            c = self.rot == cadeias.NOMES.index(nome) + 1
            self.assertGreater((u & c).sum(), .9 * c.sum(), nome)

    def test_o_sigmoide_que_foge_para_a_frente_nao_entra(self):
        r = reto.retossigmoide(self.reto, self.org["colon"] | tubo(60, MEIO, 9, 72, 90), 84, MM)
        self.assertFalse((r & tubo(60, MEIO, 5, 72, 90)).any())
        self.assertTrue(r[74].any())


class UniaoDoReto(unittest.TestCase):
    """O que é vetado, cadeia de fora, órgão, osso ou trecho cortado, nunca volta ao preencher vão e buraco."""
    def conferir(self, meso, rot, vetada, cavidade=None, orgaos=None, topo=1):
        vazio = np.zeros(rot.shape, bool)
        u = reto.uniao(meso, rot, ~vazio if cavidade is None else cavidade, vazio if orgaos is None else orgaos, vazio, MM, topo)
        self.assertTrue(vetada.any())
        self.assertFalse((u & vetada).any(), "voxel vetado na união")
        self.assertTrue((u | ~meso).all(), "o mesorreto fica inteiro")
        return u

    def peca(self, dentro, fora, buraco):
        """Quadrado de uma cadeia que entra, com outra que não entra em `buraco`."""
        rot = np.zeros((2, 15, 15), np.uint8)
        rot[0, 4:11, 4:11] = cadeias.NOMES.index(dentro) + 1
        rot[(0,) + buraco] = cadeias.NOMES.index(fora) + 1
        meso = np.zeros(rot.shape, bool)
        meso[1, 6:9, 6:9] = True

        meso[0, 9:11, 4:6] = True
        return meso, rot, rot == cadeias.NOMES.index(fora) + 1

    def test_cadeia_de_fora_cercada_pela_que_entra(self):
        meio, borda, canto = np.s_[6:9, 6:9], np.s_[6:9, 4:7], np.s_[4:6, 9:11]
        for lado in "DE":
            for dentro in ("interna_" + lado, "obturatoria_" + lado, "presacral"):
                for fora in ("externa_" + lado, "comum_" + lado):
                    for onde in (meio, borda, canto):
                        with self.subTest(dentro=dentro, fora=fora, onde=onde):
                            meso, rot, vetada = self.peca(dentro, fora, onde)
                            u = self.conferir(meso, rot, vetada)

                            np.testing.assert_array_equal(u, meso | (rot > 0) & ~vetada)

        meso, rot, livre = self.peca("interna_D", "externa_D", borda)
        rot[livre] = 0
        self.assertGreater((reto.uniao(meso, rot, np.ones(rot.shape, bool), *[np.zeros(rot.shape, bool)] * 2, MM, 1) & livre).sum(), 5)

    def test_os_dois_lados_no_mesmo_corte(self):
        rot = np.zeros((2, 15, 30), np.uint8)
        meso = np.zeros(rot.shape, bool)
        meso[:, 5:10, 12:18] = True
        for lado, x in (("D", 2), ("E", 19)):
            rot[0, 4:11, x:x + 9] = cadeias.NOMES.index("interna_" + lado) + 1
            rot[0, 6:9, x + 3:x + 6] = cadeias.NOMES.index("externa_" + lado) + 1
        vetada = np.isin(rot, [cadeias.NOMES.index("externa_" + l) + 1 for l in "DE"])
        u = self.conferir(meso, rot, vetada)
        self.assertTrue(u[0, 6, 11] and u[0, 6, 18], "o vão entre a cadeia e o mesorreto entra")

    def test_orgao_no_buraco_e_vao_fora_da_cavidade(self):
        meso, rot, bexiga = self.peca("interna_D", "externa_D", np.s_[6:9, 6:9])
        rot[bexiga] = 0
        self.conferir(meso, rot, bexiga, orgaos=bexiga)

        meso, rot, recorte = self.peca("interna_D", "externa_D", np.s_[6:9, 4:7])
        rot[recorte] = 0
        self.conferir(meso, rot, recorte, cavidade=~recorte)

    def test_acima_da_bifurcacao_nada_volta(self):
        org = pelve()
        rot, m = cadeias.separar(linfonodos(org), org, MM)

        reto_ = tubo(96, MEIO, 8, 6, 72)
        rot[np.broadcast_to((np.abs(X - MEIO - 13) < 2) & (np.abs(Y - 98) < 2) & (Z >= 40) & (Z < 60), FORMA) & ~reto_] = cadeias.NOMES.index("interna_E") + 1
        entram = [cadeias.NOMES.index(n) + 1 for n in reto.ENTRAM]
        corte = 50
        cortada = np.isin(rot, entram)
        cortada[:corte] = False
        cav = (np.hypot((X - MEIO) / 40, (Y - 86) / 38) < 1) & (Z >= 14) & ~org["sacrum"] & ~org["hip_left"] & ~org["hip_right"]
        ct = np.where(cav, -100, 40).astype(np.int16)
        r = reto.montar(ct, reto_, org["colon"], cav, org["urinary_bladder"],
                        org["sacrum"] | org["hip_left"] | org["hip_right"], rot, MM, 60, 51, corte)
        self.assertTrue(cortada.any())
        self.assertFalse((r["uniao"] & cortada & ~r["mesorreto"]).any())
        self.assertFalse(r["rotulos"][corte:].any())
        self.assertTrue((r["uniao"] | ~r["mesorreto"]).all())


class Loja(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        org = pelve()
        cls.org = org
        cls.reto = tubo(98, MEIO, 9, 4, 80)
        ct = np.full(FORMA, 45, np.int16)
        ct[(np.hypot((X - MEIO) / 34, (Y - 74) / 30) < 1) & (Z >= 16)] = -90

        cls.colo = tubo(72, MEIO, 5, 18, 34)
        ct[org["urinary_bladder"]] = 5
        ct[cls.colo] = 5
        ct[cls.reto] = 35
        cls.osso = org["hip_left"] | org["hip_right"]
        ct[cls.osso] = 700
        cls.ct = ct

        cls.alvo, cls.m = loja.montar(ct, org["urinary_bladder"], cls.reto, org["hip_left"], org["hip_right"], MM, prostata=cls.colo)

    def test_limites_da_loja(self):
        a, m = self.alvo, self.m
        self.assertTrue(a.any())
        self.assertFalse((a & self.reto).any())
        self.assertFalse((a & self.osso).any())
        z = np.flatnonzero(a.any((1, 2)))
        self.assertEqual((z.min(), z.max()), (m["baixo"], m["alto"]))
        self.assertTrue(14 <= m["sinfise"][0] <= 16 and 32 <= m["sinfise"][1] <= 34, m["sinfise"])
        self.assertLessEqual(abs(m["anastomose"] - 18), 2)
        self.assertAlmostEqual((m["alto"] - m["sinfise"][1]) * MM[0], loja.ACIMA_DA_SINFISE_MM, delta=MM[0])
        self.assertAlmostEqual((m["anastomose"] - m["baixo"]) * MM[0], loja.ABAIXO_DA_ANASTOMOSE_MM, delta=MM[0])
        self.assertEqual(nd.label(a, np.ones((3, 3, 3)))[1], 1)

        alto = m["sinfise"][1] + 8
        b = np.where(self.org["urinary_bladder"][alto])[0]
        self.assertGreater(np.where(a[alto])[0].min(), b.min() + 10)

    def test_leito_inteiro_sobe_mais(self):
        a, m = loja.montar(self.ct, self.org["urinary_bladder"], self.reto, self.org["hip_left"], self.org["hip_right"], MM, leito_inteiro=True, prostata=self.colo)
        self.assertGreater(m["alto"], self.m["alto"])
        self.assertGreater(a.sum(), self.alvo.sum())

    def test_obturatoria_e_cavidade_limitam_o_lado(self):
        obt = np.abs(X - MEIO) > 14
        a, _ = loja.montar(self.ct, self.org["urinary_bladder"], self.reto, self.org["hip_left"], self.org["hip_right"], MM,
                           obturatoria=np.broadcast_to(obt, FORMA))
        self.assertFalse((a & obt).any())
        cav = np.broadcast_to(np.abs(X - MEIO) < 12, FORMA)
        a, _ = loja.montar(self.ct, self.org["urinary_bladder"], self.reto, self.org["hip_left"], self.org["hip_right"], MM, cavidade=cav)

        passou = a & ~cav & ~self.org["urinary_bladder"]
        self.assertLess(passou.sum(), .03 * a.sum())
        self.assertLessEqual(np.abs(np.where(passou)[2] - MEIO).max(initial=0), 12 + 4)

    def test_clipe_encostado_entra_e_o_da_parede_nao(self):
        def com_clipe(dx):
            ct = self.ct.copy()
            z = self.m["anastomose"] + 3
            meia = np.abs(np.where(self.alvo[z])[1] - MEIO).max()
            ct[z:z + 3, 80:83, MEIO + meia + dx:MEIO + meia + dx + 2] = 1500
            a, m = loja.montar(ct, self.org["urinary_bladder"], self.reto, self.org["hip_left"], self.org["hip_right"], MM, prostata=self.colo)
            self.assertEqual(max(nd.label(k)[1] for k in a if k.any()), 1, "sem ilha solta")
            return m["clipes"]
        self.assertEqual(com_clipe(0), 1)
        self.assertEqual(com_clipe(7), 0)

    def test_campo_curto_fica_dito(self):
        self.assertEqual(self.m["cortado"], [])
        for corte, lado in ((slice(20, None), ["inferior"]), (slice(None, self.m["alto"]), ["superior"])):
            org = {k: self.org[k][corte] for k in ("urinary_bladder", "hip_left", "hip_right")}
            a, m = loja.montar(self.ct[corte], org["urinary_bladder"], self.reto[corte], org["hip_left"], org["hip_right"], MM,
                               prostata=self.colo[corte])
            with self.subTest(lado=lado):
                self.assertTrue(a.any())
                self.assertEqual(m["cortado"], lado)

    def test_faltas_dao_erro_claro(self):
        vazio = np.zeros(FORMA, bool)
        for troca in (dict(reto=vazio), dict(bexiga=vazio), dict(quadril_e=vazio)):
            k = dict(hu=self.ct, bexiga=self.org["urinary_bladder"], reto=self.reto, quadril_e=self.org["hip_left"],
                     quadril_d=self.org["hip_right"], sp=MM)
            with self.subTest(troca=list(troca)), self.assertRaises(ValueError):
                loja.montar(**{**k, **troca})


class VasosDaDrenagem(unittest.TestCase):
    """A ilíaca partida pela rede chega inteira à montagem da drenagem; a que está inteira chega idêntica."""

    def test_falha_completada_e_resto_igual(self):
        import SimpleITK as sitk
        import radai_pelve_exec as px
        org = {k: np.broadcast_to(m, FORMA).copy() for k, m in pelve().items()}
        org["aorta"] = np.broadcast_to(tubo(100, MEIO, 7, 100, FORMA[0]), FORMA).copy()
        org["aorta"] |= np.broadcast_to((np.abs(X - MEIO) < 16) & (np.abs(Y - 100) < 4) & (Z >= 100) & (Z < 108), FORMA)
        cheio = org["iliac_artery_right"].copy()
        falha = slice(60, 72)
        org["iliac_artery_right"][falha] = False
        ct = np.full(FORMA, -100, np.int16)
        for k in org:
            ct[org[k]] = 40
        ct[cheio] = 45
        ref = sitk.GetImageFromArray(ct)
        ref.SetSpacing(MM)
        base = {k: org.pop(k) if k == "aorta" else org[k] for k in ("aorta",)}
        antes = dict(org)
        linhas = []
        novas = px.iliacas_inteiras(ref, base, ref, ct, org, linhas.append)
        psoas = {"iliopsoas_left", "iliopsoas_right"}
        self.assertEqual(set(novas), {*px.ILIACAS, *psoas}, "o psoas volta junto, sem o que tinha tomado do vaso")
        self.assertFalse(any((novas[p] & novas[v]).any() for p in psoas for v in px.ILIACAS))
        self.assertIs(novas["iliopsoas_left"], antes["iliopsoas_left"], "do lado do vaso inteiro o músculo não muda")
        self.assertTrue(novas["iliac_artery_right"][falha].any((1, 2)).all())
        alvo = cheio[falha]
        self.assertGreater(2 * (novas["iliac_artery_right"][falha] & alvo).sum()
                           / (novas["iliac_artery_right"][falha].sum() + alvo.sum()), .7)
        for k in px.ILIACAS[:1] + px.ILIACAS[2:]:
            self.assertIs(novas[k], antes[k], k)
        self.assertIs(org["iliac_artery_right"], antes["iliac_artery_right"])
        self.assertTrue(any("refinado" in t for t in linhas))


class Glandulas(unittest.TestCase):
    def test_no_homem_as_vesiculas_passam_pela_suavizacao_do_motor(self):
        """É o caminho de Próstata com drenagens, de Reto em homem e do AUTO de pelve masculina, com as funções de verdade do motor."""
        import radai_pelve_exec as px
        forma = (80, 120, 120)
        z, y, x = np.ogrid[:80, :120, :120]
        prostata = ((z - 30) / 14) ** 2 + ((y - 60) / 14) ** 2 + ((x - 60) / 16) ** 2 < 1
        vesiculas = (((z - 46) / 5) ** 2 + ((y - 72) / 6) ** 2 + ((x - 60) / 22) ** 2 < 1) & ~prostata
        reto_ = np.broadcast_to(((y - 86) ** 2 + (x - 60) ** 2 < 81) & (z > 10) & (z < 75), forma).copy()
        r = px.glandulas(dict(prostate=prostata), prostata, vesiculas, np.zeros(forma, bool), reto_)
        for nome, certo in (("pr", prostata), ("sv", vesiculas)):
            self.assertGreater(2 * (r[nome] & certo).sum() / (r[nome].sum() + certo.sum()), .85, nome)
        self.assertFalse((r["pr"] & r["sv"]).any())


class Posicoes(unittest.TestCase):
    """A mesma bacia guardada de costas, de bruços e com os pés primeiro, da TC da série às máscaras na grade dela.

    As redes são trocadas por leituras da TC que chega a elas: orientação errada na entrada estraga o resultado.
    """
    POSICOES = {"HFS": (1, 1, 1), "HFP": (-1, -1, 1), "FFS": (-1, 1, -1), "FFP": (1, -1, -1)}

    @classmethod
    def setUpClass(cls):
        org = {k: np.pad(np.broadcast_to(m, FORMA), ((0, 40), (0, 0), (0, 0))) for k, m in pelve().items()}
        reto_ = np.pad(np.broadcast_to(tubo(98, MEIO, 9, 4, 80), FORMA), ((0, 40), (0, 0), (0, 0)))
        org["vertebrae_L5"] = np.zeros_like(reto_)
        org["vertebrae_L5"][90:110, 95:112, MEIO - 15:MEIO + 15] = True
        cls.org, cls.forma, cls.reto = org, reto_.shape, reto_
        z, y, x = np.ogrid[tuple(slice(n) for n in cls.forma)]
        ct = np.where((((x - MEIO) / 80) ** 2 + ((y - 75) / 72) ** 2 < 1) & (z >= 0), 45, -1000).astype(np.int16)
        ct[(np.hypot((x - MEIO) / 40, (y - 84) / 40) < 1) & (z >= 14) & (z < 110)] = -90
        ct[np.pad(linfonodos(pelve()), ((0, 40), (0, 0), (0, 0)))] = 60
        ct[org["urinary_bladder"]] = 5
        ct[reto_] = 35
        ct[org["sacrum"] | org["hip_left"] | org["hip_right"] | org["femur_left"] | org["femur_right"]] = 700
        cls.ct = ct

    def vira(self, a, posicao):
        """Do paciente para a matriz da série, e de volta."""
        x, y, z = self.POSICOES[posicao]
        return a[::z, ::y, ::x]

    def serie(self, posicao, declarada=None):
        import SimpleITK as sitk
        sentido = np.array(self.POSICOES[declarada or posicao])
        ref = sitk.GetImageFromArray(self.vira(self.ct, posicao))
        ref.SetSpacing(MM)
        ref.SetDirection(np.diag(sentido).astype(float).ravel().tolist())
        ref.SetOrigin((np.array([-127.0, -110.0, -90.0]) + (sentido < 0) * (np.array(ref.GetSize()) - 1) * 1.5).tolist())
        return ref

    def rodar(self, posicao, cod, declarada=None, recusa=None, estimadas=(), rede=None, **avisos):
        import radai_pelve_exec as px
        import radai_rectum_jhu as jhu
        def perto(ct, *valores):

            return np.any([np.abs(ct - v) <= 2 for v in valores], axis=0)
        def compor(q, ct, org, *resto):
            if recusa:
                raise recusa
            q["marco_sacral"] = 72
            nos = perto(ct, 60)
            return nos.copy(), nos, None
        def iliacas(ref, base, caixa, ct, org, log=None, notas=None):
            notas.update(dict.fromkeys(estimadas, "trecho estimado"))
            return {k: org[k] for k in px.ILIACAS}
        zeros = lambda *a: rede(a) if rede and a[1] == "cervix" else np.zeros(a[2].shape, np.uint8)
        base = {k: self.vira(m, posicao).copy() for k, m in self.org.items()}
        with patch.object(perfil, "disponivel", return_value=True), patch.object(perfil, "pastas", return_value=(None,) * 4), \
                patch.object(px.pi, "predizer", zeros), \
                patch.object(px.pi, "predizer_choi", side_effect=lambda *a: np.zeros(a[3], np.uint8)), \
                patch.object(px, "limite", side_effect=lambda pasta, ct, *a: perto(ct, -90, 5, 35, 60)), \
                patch.object(px, "muscular", side_effect=lambda pasta, ct, fem: (np.zeros(ct.shape, bool), 60)), \
                patch.object(px, "iliacas_inteiras", side_effect=iliacas), \
                patch.object(px, "compor19", compor), \
                patch.object(jhu, "segmentar", return_value=(self.vira(self.reto, posicao), {})):
            r = px.processar(self.serie(posicao, declarada), {"total_v3": base}, dict(perfil=cod, avulsa=False), None, "cpu", None, lambda: False, **avisos)
        return {n: self.vira(m.cheia() if hasattr(m, "cheia") else m, posicao) for n, m in r.items()}

    def test_mesmas_estruturas_no_paciente(self):
        for cod in perfil.ALVO_MONTADO:
            certo = self.rodar("HFS", cod)
            self.assertEqual(tuple(certo), perfil.entregas(cod))
            for nome, m in certo.items():
                x = np.where(m)[2].mean() - MEIO
                if "_R_" in nome or "_L_" in nome:
                    self.assertEqual(x < 0, "_R_" in nome, nome)
            alvo = np.argwhere(certo[perfil.PERFIS[cod][4]]).mean(0)
            self.assertGreater(alvo[1], np.where(self.org["urinary_bladder"])[1].mean(), "atrás da bexiga")
            for posicao in ("HFP", "FFS", "FFP"):
                outra = self.rodar(posicao, cod)
                with self.subTest(perfil=cod, posicao=posicao):
                    self.assertEqual(tuple(outra), tuple(certo))
                    for nome in certo:
                        self.assertLessEqual((outra[nome] != certo[nome]).sum(), .001 * certo[nome].sum(), nome)

    def test_composicao_recusada_nao_leva_o_alvo_montado(self):
        for recusa in (ValueError("anatomia sem apoio"), AssertionError()):
            for cod, primario in (("reto_pelve", "Mesorectum_ai"), ("loja_prostatica", "ProstateBed_ai")):
                with self.subTest(perfil=cod, recusa=type(recusa).__name__):
                    motivos = []
                    self.assertEqual(set(self.rodar("HFS", cod, recusa=recusa, motivos=motivos)), {primario})
                    self.assertIn("Drenagens sem confirmação", " ".join(motivos))
        with self.assertRaisesRegex(ValueError, perfil.SEM_COMPOSICAO):
            self.rodar("HFS", "pelve_ginecologica", recusa=AssertionError())

    def com(self, funcao, muda, cod):
        """O perfil com o resultado de uma das montagens trocado: (estruturas, motivos, notas)."""
        import radai_pelve_exec as px
        inteira, motivos, notas = getattr(px, funcao), [], {}
        with patch.object(px, funcao, lambda *a, **k: muda(*inteira(*a, **k))):
            return self.rodar("HFS", cod, motivos=motivos, notas=notas), motivos, notas

    def test_na_mulher_o_reto_nao_leva_o_utero(self):

        import radai_pelve_exec as px
        utero, proprio, vistos = tubo(84, MEIO, 9, 40, 66), self.reto, {}

        def cervix(a):
            ct = a[2].T
            m = np.where(np.abs(ct - 35) <= 2, 3, 0).astype(np.uint8)
            m[np.abs(ct - 44) <= 1] = 1
            return m.T
        original = px.montar_reto

        def montar(ct, org, reto, *resto, **k):
            vistos["reto"], vistos["ct"] = reto.copy(), ct
            return original(ct, org, reto, *resto, **k)
        inteiro = np.pad(np.broadcast_to(utero, FORMA), ((0, 40), (0, 0), (0, 0))) & ~proprio
        ct = np.where(inteiro, 44, self.ct).astype(np.int16)
        avanco = inteiro & (np.pad(np.broadcast_to(tubo(90, MEIO, 9, 40, 66), FORMA), ((0, 40), (0, 0), (0, 0))))
        self.assertGreater(avanco.sum(), 1000)
        for com_utero in (True, False):
            with self.subTest(utero=com_utero), patch.object(self, "ct", ct), patch.object(self, "reto", proprio | avanco), \
                    patch.object(px, "montar_reto", montar), \
                    patch.object(px, "entradas", side_effect=lambda org, u, w, a, ch, f=px.entradas: dict(
                        f(org, u, w, a, ch), rawU=np.ones(u.shape, bool))):
                notas = {}
                self.rodar("HFS", "reto_pelve", rede=cervix if com_utero else None, notas=notas)
                avisa = [k for k, v in notas.items() if "mL sobre o útero" in v and "conferir o reto" in v]
                self.assertEqual(avisa, ["Mesorectum_ai", "RECTUM_UNION_ai"] if com_utero else [])
                sobre = (vistos["reto"] & (np.abs(vistos["ct"] - 44) <= 1)).sum()
                self.assertEqual(sobre == 0, com_utero, sobre)
                self.assertGreater((vistos["reto"] & (np.abs(vistos["ct"] - 35) <= 2)).sum(), .98 * proprio.sum())

    def test_o_que_o_intestino_confirma_fica(self):
        import radai_pelve_exec as px
        reto_, cb, intestino = (np.zeros((1, 40, 40), t) for t in (bool, np.uint8, bool))
        reto_[0, 5:30, 10:20] = True
        intestino[0, 18:30, 10:20] = True
        cb[0, 8:20, 8:22] = 1
        fica = px.reto_sem_utero(reto_, cb, intestino)
        self.assertTrue(fica[0, 18:30, 10:20].all(), "a rede de órgãos vê intestino ali")
        self.assertFalse(fica[0, :18].any(), "nem o útero, nem a lasca que ficou solta na frente dele")
        np.testing.assert_array_equal(px.reto_sem_utero(reto_, np.zeros_like(cb), intestino), reto_)

    def test_mesorreto_vazio_deixa_as_cadeias(self):

        r, motivos, notas = self.com("montar_reto", lambda uniao, meso, resto: (uniao, np.zeros_like(meso), resto), "reto_pelve")
        self.assertEqual(tuple(r), perfil.CADEIAS_DO_RETO)
        self.assertEqual((motivos, notas), (["O mesorreto não se formou nesta TC."], {}))

    def test_alvo_cortado_pela_borda_da_tc_leva_a_nota(self):
        def ate_a_borda(uniao, meso, resto):
            meso = meso.copy()
            meso[0] = meso.any(0)
            return uniao | meso, meso, resto
        casos = (("montar_loja", lambda alvo, m: (alvo, dict(m, cortado=["inferior", "superior"])), "loja_prostatica", "inferior e do superior."),
                 ("montar_reto", ate_a_borda, "reto_pelve", "inferior."))
        for funcao, muda, cod, fim in casos:
            with self.subTest(perfil=cod):
                r, motivos, notas = self.com(funcao, muda, cod)
                self.assertEqual(tuple(r), perfil.entregas(cod))
                self.assertEqual(notas, dict.fromkeys((perfil.PERFIS[cod][4], perfil.ALVO_MONTADO[cod]), perfil.INCOMPLETA + fim))
                self.assertEqual(motivos, [perfil.PERFIS[cod][4] + ". " + perfil.INCOMPLETA + fim])
        self.assertEqual(self.com("montar_loja", lambda alvo, m: (alvo, m), "loja_prostatica")[1:], ([], {}))

    def test_a_borda_da_tc_e_a_da_serie_e_nao_a_da_caixa(self):
        """A TC começa no meio do mesorreto. Inclinada, ou com a rede do reto vazia no primeiro corte, o alvo não encosta na caixa."""
        inteiros, serie = {k: getattr(Posicoes, k) for k in ("org", "ct", "reto", "forma")}, self.serie
        self.addCleanup(lambda: [setattr(Posicoes, k, v) for k, v in inteiros.items()])
        def cortar(z0, vazios=0, graus=0):
            Posicoes.org = {k: v[z0:].copy() for k, v in inteiros["org"].items()}
            Posicoes.ct, Posicoes.reto = inteiros["ct"][z0:].copy(), inteiros["reto"][z0:].copy()
            Posicoes.reto[:vazios] = False
            Posicoes.forma = Posicoes.ct.shape
            def inclinada(*a):
                ref, g = serie(*a), np.deg2rad(graus)
                ref.SetDirection([1, 0, 0, 0, np.cos(g), -np.sin(g), 0, np.sin(g), np.cos(g)])
                return ref
            motivos = []
            with patch.object(self, "serie", inclinada):
                self.rodar("HFS", "reto_pelve", motivos=motivos)
            return motivos
        frase = "Mesorectum_ai. " + perfil.INCOMPLETA + "inferior."
        for nome, corte in (("reta", (18,)), ("reta, sem o primeiro corte", (18, 1)), ("inclinada", (18, 0, 10))):
            with self.subTest(nome):
                self.assertEqual(cortar(*corte), [frase])
        self.assertEqual(cortar(0), [])

    def test_alvo_que_nao_se_monta_deixa_as_cadeias(self):
        import radai_pelve_exec as px
        for cod, funcao, nome in (("loja_prostatica", "montar_loja", "A loja prostática"), ("reto_pelve", "montar_reto", "O mesorreto")):
            with self.subTest(perfil=cod), patch.object(px, funcao, side_effect=ValueError("Sínfise púbica fora do campo.")):
                motivos = []
                r = self.rodar("HFS", cod, motivos=motivos)
                alvo = {perfil.PERFIS[cod][4], perfil.ALVO_MONTADO[cod]}
                self.assertEqual(tuple(r), tuple(n for n in perfil.entregas(cod) if n not in alvo))
                self.assertEqual(motivos, [nome + " não se formou nesta TC. Sínfise púbica fora do campo."])
                with self.assertRaisesRegex(ValueError, "Sínfise púbica"):
                    self.rodar("HFS", cod, recusa=ValueError("anatomia sem apoio"))

    def test_vaso_estimado_avisa_na_drenagem_em_volta(self):
        notas = {}
        r = self.rodar("HFS", "prostata_pelve", estimadas=("iliac_artery_right",), notas=notas)
        self.assertEqual(set(notas), {n for n in r if "_L_" not in n and n != "ProstateSV_ai"})
        self.assertEqual(set(notas.values()), {perfil.VASO_ESTIMADO})

    def test_cabecalho_que_contradiz_a_anatomia_e_recusado(self):
        for posicao, declarada in (("HFP", "HFS"), ("HFS", "HFP"), ("HFS", "FFS"), ("FFP", "HFS")):
            with self.subTest(posicao=posicao, declarada=declarada), self.assertRaisesRegex(ValueError, "posição declarada"):
                self.rodar(posicao, "reto_pelve", declarada)


class Contrato(unittest.TestCase):
    def test_volume_nao_sai_como_orgao(self):
        import engine
        orgaos = {"ProstateSV_ai", "UterusRef_ai"}
        for nome in perfil._NOMES:
            with self.subTest(nome):
                self.assertEqual(engine.tipo_interpretado(nome[:-3]), "ORGAN" if nome in orgaos else "CONTROL")
        self.assertEqual({engine.tipo_interpretado(c) for c in ("rectum", "prostate", "iliopsoas_left", "")}, {"ORGAN"})

    def test_nomes_cabem_no_tps(self):
        self.assertTrue(all(len(n) <= 16 for n in perfil._NOMES))
        self.assertEqual(len(perfil._NOMES), len({n.casefold() for n in perfil._NOMES}))

    def test_reto_e_loja(self):
        nos = np.zeros((6, 20, 20), bool)
        nos[:, 2:18, 2:18] = True
        rot = np.zeros(nos.shape, np.uint8)
        for i in range(1, 10):
            rot[:, 2 + i, 2:18] = i
        alvo = np.zeros_like(nos)
        alvo[2:4, 8:12, 8:12] = True
        for cod, uniao in perfil.ALVO_MONTADO.items():
            for avulsa in (False, True):
                r = perfil.estruturas(cod, avulsa=avulsa, primario_confiavel=True, cadeias=nos, uniao=nos | alvo, primario=alvo, separadas=rot)
                self.assertEqual(tuple(r), perfil.entregas(cod))
                self.assertEqual(next(iter(r)), uniao)
        r = perfil.estruturas("reto_pelve", avulsa=False, primario_confiavel=True, cadeias=nos, uniao=nos, primario=alvo, separadas=rot)
        self.assertFalse(any("Com_" in n or "Ext_" in n or n.startswith("LNL") for n in r))

        torto = rot.copy()
        torto[0, 0, 0] = 1
        r = perfil.estruturas("prostata_pelve", avulsa=False, primario_confiavel=False, cadeias=nos, separadas=torto)
        self.assertEqual(set(r), {"LNL_PELVIS_ai"})

    def test_alvo_montado_sai_sem_as_drenagens(self):
        alvo = np.ones((4, 5, 6), bool)
        for cod, nome in (("loja_prostatica", "ProstateBed_ai"), ("reto_pelve", "Mesorectum_ai")):
            r = perfil.estruturas(cod, avulsa=False, primario_confiavel=True, cadeias=None, primario=alvo)
            self.assertEqual(set(r), {nome})
        for cod in ("prostata_pelve", None):
            self.assertEqual(perfil.estruturas(cod, avulsa=False, primario_confiavel=True, cadeias=None, primario=alvo), {})

    def test_sem_o_alvo_as_cadeias_ficam(self):
        nos = np.zeros((6, 20, 20), bool)
        nos[:, 2:18, 2:18] = True
        rot = np.zeros(nos.shape, np.uint8)
        for i in range(1, 10):
            rot[:, 2 + i, 2:18] = i
        vazio = np.zeros_like(nos)
        for cod, sai in (("reto_pelve", perfil.CADEIAS_DO_RETO), ("loja_prostatica", ("LNL_PELVIS_ai", *perfil.CADEIAS))):
            for primario in (None, vazio):
                r = perfil.estruturas(cod, avulsa=False, primario_confiavel=False, cadeias=nos, uniao=nos, primario=primario, separadas=rot)
                self.assertEqual(tuple(r), sai)

    def test_no_study_automatico_a_cadeia_que_falta_e_dita(self):
        pedido = dict(auto="masculino", avulsa=False)
        self.assertEqual(perfil.faltas(pedido, {"LNL_PELVIS_ai": 1}, ["LN_Presacral"]), list(perfil.CADEIAS[:-1]))
        self.assertEqual(perfil.faltas(pedido, dict.fromkeys(("LNL_PELVIS_ai", *perfil.CADEIAS))), [])

        self.assertEqual(perfil.faltas(pedido, {}), [])
        self.assertEqual(perfil.faltas(dict(destinos={"LN_Presacral_ai": "X"}), {"LNL_PELVIS_ai": 1}), [])

    def test_cadeias_soltas_num_protocolo_proprio(self):
        def pedidos(*nomes):
            return perfil.pedidos_pessoais(dict(id="p", nome="p", modalidade="CT", estruturas=list(nomes), merges=[]))
        p = pedidos("LN_Obturat_R_ai", "LN_Presacral_ai")
        self.assertEqual([(x["perfil"], set(x["destinos"])) for x in p], [(None, {"LN_Obturat_R_ai", "LN_Presacral_ai"})])
        p = pedidos("LNL_PELVIS_F_ai", "LN_IliacCom_L_ai")
        self.assertEqual([(x["perfil"], set(x["destinos"])) for x in p], [("pelve_ginecologica", {"LNL_PELVIS_ai", "LN_IliacCom_L_ai"})])

        p = pedidos("Mesorectum_ai", "LN_IliacCom_L_ai")
        self.assertEqual([x["perfil"] for x in p], ["reto_pelve", None])
        self.assertEqual(len(pedidos("Mesorectum_ai", "RECTUM_UNION_ai", "LN_IliacInt_L_ai")), 1)

    def test_cores_que_se_distinguem_no_mesmo_corte(self):
        import engine
        for cod in perfil.PERFIS:
            cores = {n: np.array(engine._color(n[:-3]), float) for n in perfil.entregas(cod)}
            nomes = list(cores)
            for i, a in enumerate(nomes):
                for b in nomes[i + 1:]:
                    self.assertGreater(np.linalg.norm(cores[a] - cores[b]), 45, (cod, a, b))

    def test_loja_nao_entrega_prostata_nem_vesiculas(self):
        import radai_batch
        def escopo(cod):
            s = dict(uid="x", modalidade="CT", modo="perso", protocolos=[cod], tasks={}, tasks_marcadas=[])
            with patch.object(perfil, "disponivel", return_value=True):
                return radai_batch.escopo_da_escolha(radai_batch.escolha_da_serie(s))
        loja_, pelve_ = escopo("loja_prostatica"), escopo("pelve")
        self.assertIn("prostate", pelve_)
        self.assertEqual(pelve_ - loja_, {"prostate"})
        self.assertFalse({"prostate", "seminal_vesicles"} & loja_)

        self.assertLessEqual({"urinary_bladder", "bag_bowel_oar", "femur_oar_left", "femur_oar_right", "anus"}, escopo("reto_pelve"))

    def test_figura_de_cada_tarefa(self):
        import xml.etree.ElementTree as ET
        for cod, (_, _, chave, _, _) in perfil.PERFIS.items():
            t = " ".join(ET.fromstring(perfil.esquema_de_entrega(chave)).itertext())
            for nome in perfil.entregas(cod):
                self.assertIn(nome if nome not in perfil.CADEIAS else nome[:-3].removesuffix("_R").removesuffix("_L"), t)


if __name__ == "__main__":
    unittest.main()
