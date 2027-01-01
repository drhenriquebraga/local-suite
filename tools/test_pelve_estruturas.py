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


class AlvoDeReto(unittest.TestCase):
    """As regras do alvo neoadjuvante numa pelve inventada: pré-sacral, laterais, alça e obturatória."""
    CANTO = 78

    @classmethod
    def setUpClass(cls):
        cls.org = pelve()

        frente = np.where(Z < cls.CANTO, 118 - .35 * (Z - 40), 118 - .35 * (cls.CANTO - 40) + .3 * (Z - cls.CANTO))
        cls.sacro = cls.org["sacrum"] = (np.abs(X - MEIO) < 30) & (Z >= 40) & (Z < 90) & (Y > frente) & (Y < frente + 22)
        osso = cls.sacro | cls.org["hip_left"] | cls.org["hip_right"]
        cls.cav = (np.abs(X - MEIO) < 46) & (Y > 40) & (Y <= frente) & (Z >= 14) & ~osso
        cls.reto = tubo(96, MEIO, 8, 6, 62)
        ct = np.where(cls.cav, -100, 40).astype(np.int16)
        ct[cls.reto] = 35
        ct[cls.org["urinary_bladder"]] = 5
        cls.ct, cls.osso = ct, osso
        nos = linfonodos(cls.org) & ~cls.reto & ~cls.org["urinary_bladder"]
        cls.rot, cls.marcos = cadeias.separar(nos, cls.org, MM)
        cls.r = cls.montar_com(cls.org["urinary_bladder"])

    @classmethod
    def montar_com(cls, orgaos, rot=None):
        lados = cls.marcos["lados"].values()
        return reto.montar(cls.ct, cls.reto, cls.org["colon"], cls.cav, orgaos, cls.osso, cls.rot if rot is None else rot, MM, 62,
                           max(p["cabeca"] for p in lados) + 7, max(p["bifurcacao"] for p in lados), cls.sacro)

    def test_promontorio_no_canto_da_parede(self):
        self.assertAlmostEqual(reto.promontorio(self.sacro, self.cav, MM, 62), self.CANTO, delta=2)

    def test_faixa_de_dez_milimetros_ate_o_promontorio(self):

        rot = np.where(self.rot == cadeias.NOMES.index("presacral") + 1, 0, self.rot).astype(np.uint8)
        u = self.montar_com(self.org["urinary_bladder"], rot)["uniao"]
        for z in range(65, self.CANTO - 1):
            fim = np.flatnonzero(self.cav[z, :, MEIO])[-1]
            self.assertTrue(u[z, fim - 5:fim + 1, MEIO].all(), f"faixa incompleta no corte {z}")
            self.assertFalse(u[z, fim - 9, MEIO], f"faixa mais grossa que o pedido no corte {z}")
        self.assertFalse(u[self.CANTO + 4:, :, MEIO - 6:MEIO + 7].any(), "nada na linha média acima do promontório")

    def test_faixa_nao_passa_do_sacro_para_baixo_nem_do_psoas_para_o_lado(self):

        sem = reto.uniao(self.r["mesorreto"], self.rot, self.r["cavidade"], self.org["urinary_bladder"], self.osso, MM, 62)
        np.testing.assert_array_equal(self.r["uniao"][:40], sem[:40])
        cav = self.cav.copy()
        cav[:, 80:, MEIO + 34:] = False
        faixa = reto.faixa_presacral(cav, self.sacro, MM, 40, self.CANTO)
        self.assertTrue(faixa[70, :, MEIO + 28].any())
        self.assertFalse(faixa[70, :, MEIO + 36:].any())

    def test_a_lateral_encosta_no_mesorreto(self):
        lat = np.isin(self.rot, [cadeias.NOMES.index(n) + 1 for n in reto.ENTRAM if n != "presacral"])
        meso, u = self.r["mesorreto"], self.r["uniao"]
        vistos = 0
        for z in range(max(p["cabeca"] for p in self.marcos["lados"].values()), 62):
            if not meso[z].any():
                continue
            lab, _ = nd.label(u[z])
            for lado in (np.s_[:, :MEIO], np.s_[:, MEIO:]):
                if lat[z][lado].sum() > 20:
                    vistos += 1
                    self.assertTrue(set(np.unique(lab[lado][lat[z][lado] & u[z][lado]])) & set(np.unique(lab[meso[z]])) - {0}, f"lateral solta no corte {z}")
        self.assertGreater(vistos, 20)

    def test_a_alca_sai_ou_fica_inteira(self):
        alca = np.broadcast_to(tubo(80, MEIO, 8, 50, 62), FORMA)
        for frente, dentro in ((84, True), (92, False)):
            corte = reto._sem_alca(alca, MM, frente, 61)[57]
            self.assertTrue(alca[57, :int(frente - 4 * reto.RAMPA - 1)].any(), "a rampa passa pelo meio da alça")
            np.testing.assert_array_equal(corte, alca[57] if dentro else np.zeros_like(corte))

    def test_cadeia_dentro_de_orgao_sai(self):
        k = cadeias.NOMES.index("obturatoria_E") + 1
        z = int(np.median(np.where(self.rot == k)[0]))
        yy, xx = np.where(self.rot[z] == k)
        orgao = self.org["urinary_bladder"] | tubo(yy.mean(), xx.mean(), 5, z - 6, z + 7)
        self.assertTrue(((self.rot == k) & orgao).any())
        self.assertFalse((self.montar_com(orgao)["uniao"] & orgao).any())

    def test_cadeia_fina_sobrevive_ao_alisamento(self):
        k = cadeias.NOMES.index("obturatoria_E") + 1
        rot = np.where(self.rot == k, 0, self.rot).astype(np.uint8)
        fina = np.zeros(FORMA, bool)
        fina[44:56, 66:92, MEIO + 41:MEIO + 43] = True
        rot[fina & self.cav] = k
        self.assertTrue((self.montar_com(self.org["urinary_bladder"], rot)["uniao"] | ~(fina & self.cav)).all())

    def test_obturatoria_sem_falha_junto_da_parede(self):
        k = cadeias.NOMES.index("obturatoria_E") + 1
        z = int(np.median(np.where(self.rot == k)[0]))
        y = int(np.median(np.where(self.rot[z] == k)[0]))
        falha = np.zeros(FORMA, bool)
        falha[z - 3:z + 4, y - 2:y + 2] = True
        falha &= self.rot == k
        u = self.montar_com(self.org["urinary_bladder"], np.where(falha, 0, self.rot).astype(np.uint8))["uniao"]
        parede = nd.distance_transform_edt(self.cav[z], sampling=1.5) <= 9
        self.assertGreater((falha[z] & parede).sum(), 12)
        self.assertGreater((u[z] & falha[z] & parede).sum(), .9 * (falha[z] & parede).sum(), "a falha entre dois pedaços da mesma faixa é fechada")

    def test_na_linha_media_a_comum_abaixo_do_promontorio_vira_presacral(self):
        comum = cadeias.NOMES.index("comum_E") + 1
        rot = self.rot.copy()
        z = self.CANTO - 4
        fim = np.flatnonzero(self.cav[z, :, MEIO])[-1]
        rot[z - 2:z + 2, fim - 5:fim + 1, MEIO:MEIO + 6] = comum
        rot[z - 2:z + 2, fim - 5:fim + 1, MEIO + 12:MEIO + 16] = comum
        u = self.montar_com(self.org["urinary_bladder"], rot)["uniao"]
        self.assertTrue(u[z, fim - 3, MEIO + 2])
        self.assertFalse(u[z, fim - 3, MEIO + 14], "fora da linha média continua sendo ilíaca comum")


class DeUmCorteParaOOutro(unittest.TestCase):
    """O contorno à mão não tem bico de um corte só nem degrau."""

    def setUp(self):
        yy, xx = np.indices((90, 90))
        self.disco = lambda y, x, r: (yy - y) ** 2 + (xx - x) ** 2 <= r * r

    def test_bico_sai_e_o_resto_nao_muda(self):
        m = np.stack([self.disco(60, 45, 12 + z // 3) for z in range(20)])
        antes = m.copy()
        np.testing.assert_array_equal(reto._manso(m, MM), antes)
        m[9] |= self.disco(20, 45, 9) | self.disco(35, 45, 6)
        r = reto._manso(m, MM)
        self.assertFalse(r[:, :30].any())
        np.testing.assert_array_equal(r[[0, -1]], antes[[0, -1]])

    def test_degrau_se_reparte(self):
        m = np.stack([self.disco(55, 45, 10 if z < 10 else 30) for z in range(20)])
        r = reto._manso(m, MM)
        raio = np.sqrt(r.sum((1, 2)) / np.pi) * 1.5
        self.assertLessEqual(float(np.abs(np.diff(raio)).max()), reto.PASSO * 1.5 + 1.5)
        self.assertAlmostEqual(float(raio[0]), 15, delta=1)
        self.assertAlmostEqual(float(raio[-1]), 45, delta=1)
        self.assertGreater(int(r[9].sum()), int(m[9].sum()))
        self.assertLess(int(r[10].sum()), int(m[10].sum()))

    def test_peca_solta_de_um_corte_so(self):
        corpo = np.stack([self.disco(60, 45, 15)] * 8)
        braco = np.zeros_like(corpo)
        braco[4] = self.disco(20, 20, 6)
        np.testing.assert_array_equal(reto._sem_solta(corpo | braco), corpo)
        braco[3:6] = braco[4]
        r = reto._sem_solta(corpo | braco)
        self.assertTrue(r[4, 20, 20], "o braço que continua nos vizinhos é do alvo")
        self.assertFalse(r[3, 20, 20] or r[5, 20, 20])

    def test_vazio_e_curto(self):
        for n in (0, 1, 2):
            m = np.zeros((6, 90, 90), bool)
            m[2:2 + n] = self.disco(45, 45, 10)
            np.testing.assert_array_equal(reto._manso(m, MM), m)

    def test_alca_que_so_aparece_no_corte_mais_alto(self):
        r = np.stack([self.disco(60, 45, 12)] * 20)
        r[14:] |= self.disco(25, 45, 11)
        limpo = reto._sem_alca(r, MM, 45, 14)
        self.assertFalse(limpo[:15, :35].any(), "a alça ficou no corte mais alto do mesorreto")
        self.assertTrue(limpo[:15, 60, 45].all())


class ComoOMedico(unittest.TestCase):
    """O traço de quem desenha à mão: limites no osso, faixa à frente, margem no canal, contorno redondo e sem músculo."""
    FORAME = 20

    @classmethod
    def setUpClass(cls):
        AlvoDeReto.setUpClass()
        cls.p = AlvoDeReto
        cls.s1 = cls.p.sacro & (Z >= 74)
        cls.quadris = []
        for s in (-1, 1):
            x = (X - MEIO) * s
            lado = (x > 30) & (x < 44) & (Z >= 6) & (Z < 60)
            ramo = (Y >= 50) & (Y <= 90) & ((Z < cls.FORAME) | (Z >= 44))
            cls.quadris.append(lado & ((Y > 38) & (Y < 50) | (Y > 90) & (Y < 110) | ramo))
        cls.r = cls.montar(np.zeros(FORMA, bool))
        cls.u, cls.meso = cls.r["uniao"], cls.r["mesorreto"]
        cls.zs = np.flatnonzero(cls.u.any((1, 2)))

    @classmethod
    def montar(cls, alca, parede=None, veias=True, adiante=0):
        p, lados = cls.p, cls.p.marcos["lados"].values()
        parede = p.osso if parede is None else parede
        return reto.montar(p.ct, p.reto, p.org["colon"], p.cav & ~parede, p.org["urinary_bladder"] | alca, parede, p.rot, MM, 62,
                           max(q["cabeca"] for q in lados) + 7, max(q["bifurcacao"] for q in lados), p.sacro, s1=cls.s1, quadris=cls.quadris,
                           veias={k: np.roll(p.org["iliac_vena_" + n], -adiante, 1) for k, n in (("D", "right"), ("E", "left"))} if veias else None, alca=alca)

    def test_vai_do_promontorio_ao_forame_obturado(self):
        self.assertAlmostEqual(int(self.zs[-1]), AlvoDeReto.CANTO, delta=2)
        self.assertEqual(int(self.zs[0]), self.FORAME)
        self.assertEqual(len(self.zs), self.zs[-1] - self.zs[0] + 1, "corte vazio no meio do alvo")

    def test_forame_fechado_ou_cortado(self):
        self.assertEqual(reto.forame_obturado(self.quadris, 60, MM), self.FORAME)
        self.assertIsNone(reto.forame_obturado([np.zeros(FORMA, bool)], 60, MM))
        inteiro = self.quadris[0] | self.quadris[0].any(0)
        self.assertIsNone(reto.forame_obturado([inteiro], 60, MM), "sem forame à vista não há limite")

    def test_o_topo_e_o_ponto_mais_anterior_do_sacro(self):

        sacro, cav = self.p.sacro & (Z < 74), self.p.cav & (Z < 70)
        self.assertAlmostEqual(reto.promontorio(sacro, cav, MM, 62, self.s1), AlvoDeReto.CANTO, delta=1)
        self.assertLess(reto.promontorio(sacro, cav, MM, 62), AlvoDeReto.CANTO - 3)

    def test_osso_e_musculo_ficam_fora_com_folga(self):
        musculo = (np.abs(X - MEIO) > 40) & (Z >= 14) & (Z < 70) & (Y > 60) & (Y < 112)
        parede = self.p.osso | musculo
        r = self.montar(np.zeros(FORMA, bool), parede)
        u, meso = r["uniao"], r["mesorreto"]
        self.assertFalse((u & parede).any())

        encosta = sum(int((u[z] & ~meso[z] & (nd.distance_transform_edt(~parede[z], sampling=1.5) <= 1.5)).sum()) for z in np.flatnonzero(u.any((1, 2))))
        self.assertLess(encosta / (u & ~nd.binary_erosion(u)).sum(), .02, "sem folga na parede")

    def test_uma_peca_por_corte_e_o_mesorreto_inteiro(self):
        for z in self.zs:
            self.assertEqual(nd.label(self.u[z])[1], 1, f"alvo partido no corte {z}")
        self.assertFalse((self.meso & ~self.u).any())

        parede = self.p.osso | (np.abs(X - MEIO) > 24) & (Z >= 14) & (Z < 60) & (Y > 84) & (Y < 112)
        inteiro = self.montar(np.zeros(FORMA, bool), parede, veias=False)["mesorreto"]
        u = self.montar(np.zeros(FORMA, bool), parede)["uniao"]
        falta = (inteiro & ~u)[self.FORAME:]
        self.assertLess(falta.sum(), .001 * inteiro.sum())

    def test_a_faixa_da_frente_passa_sobre_o_vizinho_e_nao_sobre_a_alca(self):
        meio = [z for z in range(44, 56) if self.meso[z, :, MEIO].any()]
        self.assertGreater(len(meio), 8)
        for z in meio:
            avanco = (np.flatnonzero(self.meso[z, :, MEIO])[0] - np.flatnonzero(self.u[z, :, MEIO])[0]) * 1.5
            self.assertTrue(6 <= avanco <= 12, f"{avanco} mm à frente no corte {z}")
        self.assertTrue((self.u & self.p.org["urinary_bladder"]).any())
        alca = self.p.org["urinary_bladder"]
        r = self.montar(alca)
        self.assertLess((r["uniao"] & alca).sum(), .1 * (self.u & alca).sum())

    def test_acima_do_mesorreto_enche_entre_os_vasos(self):

        adiante = 14
        u = self.montar(np.zeros(FORMA, bool), adiante=adiante)["uniao"]
        topo = int(np.flatnonzero(self.meso.any((1, 2)))[-1])
        for z in range(topo + 1, topo + 7):
            meio, antes = (float(m[z][:, MEIO].sum()) * 1.5 for m in (u, self.u))
            self.assertGreater(meio, antes + 2, f"vão entre os vasos no corte {z}")

    def test_acima_do_mesorreto_o_alvo_nao_fica_raso(self):

        topo = int(np.flatnonzero(self.meso.any((1, 2)))[-1])
        parede = self.p.osso | (np.abs(X - MEIO) <= 10) & (Z > topo) & (Y > 101) & (Y < 112)
        u = self.montar(np.zeros(FORMA, bool), parede, adiante=14)["uniao"]
        for z in range(topo + 3, AlvoDeReto.CANTO - 2):
            frente = int(np.flatnonzero(u[z][:, MEIO])[0])
            self.assertGreaterEqual((102 - frente) * 1.5, reto.RETAIS_MM - 5, f"alvo raso no corte {z}")

    def test_a_peca_de_um_corte_so_sai_no_fim(self):
        with patch.object(reto, "_sem_solta", side_effect=lambda m: m & (Z != 40)) as limpa:
            u = self.montar(np.zeros(FORMA, bool))["uniao"]
        self.assertEqual(limpa.call_count, 2, "antes e depois do alisamento em 3D")
        self.assertFalse(u[40].any())

    def com_bico(self):
        """O promontório avança 24 mm nos três cortes de cima, e logo abaixo o sacro recua."""
        canto = AlvoDeReto.CANTO
        return self.montar(np.zeros(FORMA, bool), self.p.osso | (np.abs(X - MEIO) <= 14) & (Z >= canto - 2) & (Y > 86) & (Y < 112), adiante=14)["uniao"]

    def test_o_alto_nao_tem_lingua(self):

        u = self.com_bico()
        frente = [int(np.flatnonzero(u[z][:, MEIO - 3:MEIO + 4].any(1))[0]) for z in range(AlvoDeReto.CANTO, AlvoDeReto.CANTO - 9, -1)]
        for a, b in zip(frente, frente[1:]):
            self.assertLessEqual((b - a) * 1.5, reto.RECUO * 1.5 + 1.6, f"a frente salta: {frente}")
        for z in range(AlvoDeReto.CANTO, AlvoDeReto.CANTO - 9, -1):
            self.assertGreaterEqual(u[z][:, MEIO].sum() * 1.5, 12, f"alvo fino no corte {z}")

    def test_o_alvo_sai_liso_nos_tres_planos(self):
        for u in (self.u, self.com_bico()):
            aberto = nd.binary_opening(np.pad(u, ((4, 4), (0, 0), (0, 0)), mode="edge"), nd.generate_binary_structure(3, 1), iterations=2)[4:-4]
            self.assertLess((u & ~aberto).sum() / u.sum(), .019, "sobra aba ou prateleira no alvo")

    def test_alisar_entre_cortes_nao_entra_na_alca(self):
        topo = int(np.flatnonzero(self.meso.any((1, 2)))[-1])
        alca = (np.abs(X - MEIO) <= 12) & (Z > topo + 2) & (Z < topo + 6) & (Y > 80) & (Y < 102)
        u = self.montar(alca, adiante=14)["uniao"]
        self.assertGreater(int((self.montar(np.zeros(FORMA, bool), adiante=14)["uniao"] & alca).sum()), 250)
        self.assertEqual(int((u & alca).sum()), 0)

    def test_a_borda_anda_aos_poucos_de_um_corte_para_o_outro(self):

        for u in (self.u, self.montar(np.zeros(FORMA, bool), adiante=14)["uniao"]):
            passos = {z: max(float(nd.distance_transform_edt(~a, sampling=1.5)[b].max()) for a, b in ((u[z], u[z + 1]), (u[z + 1], u[z]))) for z in range(self.zs[0], self.zs[-1])}
            self.assertLessEqual(max(passos.values()), 17)
            self.assertLessEqual(len([p for p in passos.values() if p > 10]), 1, f"degraus: { {z: round(p, 1) for z, p in passos.items() if p > 10} }")

    def test_no_canal_so_a_margem(self):
        for z in range(self.FORAME, 28):
            longe = nd.distance_transform_edt(~(self.p.reto[z] | self.meso[z]), sampling=1.5)
            self.assertLessEqual(longe[self.u[z]].max(), reto.CANAL_MM + 1.5, f"passa da margem no corte {z}")
            self.assertGreater(self.u[z].sum(), 1.8 * self.p.reto[z].sum())

    def test_a_externa_nao_entra_na_altura_da_cabeca_do_femur(self):
        externas = np.isin(self.p.rot, [cadeias.NOMES.index("externa_" + lado) + 1 for lado in "DE"])
        self.assertTrue(externas[40:60].any())
        self.assertLess((self.u & externas)[40:60].sum(), .1 * externas[40:60].sum())

    def test_braco_solto_se_liga_e_farelo_sai(self):
        corte = np.zeros((80, 120), bool)
        corte[30:60, 50:80] = True
        corte[30:46, 24:40] = True
        corte[5:9, 5:9] = True
        impede = np.zeros_like(corte)
        ligado = reto._ligar(corte, impede, MM)
        self.assertEqual(nd.label(ligado)[1], 1)
        self.assertTrue(ligado[corte & (np.indices(corte.shape)[0] > 20)].all())
        self.assertFalse(ligado[5:9, 5:9].any())
        longe = corte.copy()
        longe[:, 40:80] = False
        longe[30:60, 80:110] = True
        self.assertEqual(nd.label(reto._ligar(longe, impede, MM))[1], 2, "longe demais para ser a mesma peça")

    def test_sem_as_veias_vale_a_uniao_antiga(self):
        antiga = AlvoDeReto.r["uniao"]
        self.assertGreater((antiga ^ self.u).sum(), 0)
        np.testing.assert_array_equal(AlvoDeReto.montar_com(self.p.org["urinary_bladder"])["uniao"], antiga)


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

                            cadeia = meso | (rot > 0) & ~vetada
                            self.assertTrue((u | ~cadeia).all())
                            if not dentro.startswith("obturatoria"):
                                np.testing.assert_array_equal(u, cadeia)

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

    def montar(self, bexiga=None, **k):
        ct = self.ct.copy()
        ct[bexiga if bexiga is not None else np.zeros(FORMA, bool)] = 5
        return loja.montar(ct, self.org["urinary_bladder"] if bexiga is None else bexiga, self.reto, self.org["hip_left"], self.org["hip_right"], MM, prostata=self.colo, **k)

    def test_a_frente_troca_o_pubis_pela_bexiga_de_um_corte_para_o_outro(self):
        abre = 28
        a, m = self.montar(self.org["urinary_bladder"] | tubo(60, MEIO, 12, abre, 40))
        meio = slice(MEIO - 6, MEIO + 7)
        frente = {z: np.median(a[z].argmax(0)[meio]) * MM[1] for z in range(m["baixo"], m["alto"] + 1)}
        passos = {z: frente[z] - frente[z - 1] for z in list(frente)[1:]}
        self.assertEqual(max(passos, key=passos.get), abre)
        self.assertGreater(passos.pop(abre), 20)
        self.assertLess(max(map(abs, passos.values())), 8, "sem corte intermediário")

    def test_em_cima_vai_de_lado_a_lado_e_entra_pouco_na_bexiga(self):
        a, m = self.alvo, self.m
        largura = lambda z: np.abs(np.where(a[z])[1] - MEIO).max() * MM[2]
        self.assertLessEqual(largura(m["baixo"] + 2), 25)
        self.assertAlmostEqual(largura(m["alto"] - 2), 45, delta=3)
        for z in range(m["sinfise"][1] + 4, m["alto"] - 2):
            b = self.org["urinary_bladder"][z]
            fundo = nd.distance_transform_edt(b, sampling=MM[1:])[a[z] & b].max(initial=0)
            self.assertTrue(3 <= fundo <= 10.5, (z, fundo))

    def test_a_bexiga_encostada_no_reto_nao_parte_a_loja(self):

        anel = tubo(98, MEIO, 13, 4, 80) & ~self.reto
        a, m = self.montar(self.org["urinary_bladder"] | tubo(65, MEIO, 19, 30, 60) & ~anel, intestino=anel)
        self.assertFalse((a & anel).any())
        for z in range(m["sinfise"][1] + 1, m["alto"]):
            self.assertGreaterEqual(a[z][:, MEIO - 3:MEIO + 4].sum(0).min() * MM[1], 12, z)
            self.assertEqual(nd.label(a[z])[1], 1)

    def test_acima_da_sinfise_ha_folga_ate_o_musculo(self):
        a, m = self.montar(parede=np.broadcast_to(np.abs(X - MEIO) >= 28, FORMA))
        largura = lambda z: np.abs(np.where(a[z])[1] - MEIO).max() * MM[2]
        for z in range(m["sinfise"][1] + 8, m["alto"] - 1):
            self.assertAlmostEqual(largura(z), 42 - 8, delta=3)

    def test_acima_da_bexiga_nao_ha_loja(self):
        a, m = self.montar(self.org["urinary_bladder"] & (Z < 42))
        self.assertEqual((m["alto"], np.flatnonzero(a.any((1, 2))).max(), m["cortado"]), (41, 41, []))

    def test_leito_inteiro_sobe_mais(self):
        a, m = loja.montar(self.ct, self.org["urinary_bladder"], self.reto, self.org["hip_left"], self.org["hip_right"], MM, leito_inteiro=True, prostata=self.colo)
        self.assertGreater(m["alto"], self.m["alto"])
        self.assertGreater(a.sum(), self.alvo.sum())

    def test_a_cavidade_limita_o_lado(self):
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

    def rodar(self, posicao, cod, declarada=None, recusa=None, estimadas=(), rede=None, disco_em_tudo=False, primario=None, choi=None, **avisos):
        import radai_pelve_exec as px
        import radai_rectum_jhu as jhu
        def perto(ct, *valores):

            return np.any([np.zeros(ct.shape, bool)] + [np.abs(ct - v) <= 2 for v in valores], axis=0)
        def compor(q, ct, org, *resto):
            self.topos = [int(np.flatnonzero(np.any(org["femur_" + lado], axis=(1, 2)))[-1]) for lado in ("left", "right")]
            if recusa:
                raise recusa
            q["marco_sacral"] = 72
            nos, alvo = perto(ct, 60), primario and primario(ct)
            return nos.copy() if alvo is None else nos | alvo, nos, alvo
        def iliacas(ref, base, caixa, ct, org, log=None, notas=None):
            notas.update(dict.fromkeys(estimadas, "trecho estimado"))
            return {k: org[k] for k in px.ILIACAS}
        def limite(pasta, ct, coluna, disco=False):
            return np.zeros(ct.shape, bool) if disco and not disco_em_tudo else perto(ct, -90, 5, 35, 60)
        zeros = lambda *a: rede(a) if rede and a[1] == "cervix" else np.zeros(a[2].shape, np.uint8)
        base = {k: self.vira(m, posicao).copy() for k, m in self.org.items()}
        with patch.object(perfil, "disponivel", return_value=True), patch.object(perfil, "pastas", return_value=(None,) * 4), \
                patch.object(px.pi, "predizer", zeros), \
                patch.object(px.pi, "predizer_choi", side_effect=lambda *a: np.zeros(a[3], np.uint8) if choi is None else
                             choi[tuple(slice(int(i), int(i) + n) for i, n in zip(a[2], a[3]))].copy()), \
                patch.object(px, "limite", side_effect=limite), \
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

    def test_no_reto_e_na_loja_a_composicao_recusada_entrega_as_cadeias_da_reserva(self):
        import radai_pelve_cadeias as cd
        import radai_pelve_exec as px
        rot, _ = cd.separar(self.ct == 60, self.org, (1.5,) * 3)
        choi = np.zeros(self.forma, np.uint8)
        for canal, nome in px.CADEIAS_DO_CHOI.items():
            choi[rot == cd.NOMES.index(nome) + 1] = canal
        metal = self.ct.copy()
        metal[10:16, 60:68, 20:28] = 3000
        for cod, caso, ct, sem_vaso, causa in (
                ("reto_pelve", "metal", metal, False, "há metal na pelve"),
                ("reto_pelve", "sem causa visível", self.ct, False, "continuidade insuficiente na pelve"),
                ("reto_pelve", "sem a divisão pelos vasos", self.ct, True, "vasos ilíacos externos ausentes"),
                ("loja_prostatica", "metal", metal, False, "há metal na pelve"),
                ("loja_prostatica", "sem a divisão pelos vasos", self.ct, True, "vasos ilíacos externos ausentes")):
            with self.subTest(caso, perfil=cod), patch.object(self, "ct", ct), \
                    patch.object(px, "repartir", side_effect=ValueError("Vasos ilíacos externos ausentes.") if sem_vaso else px.repartir):
                motivos, notas, avisos = [], {}, []
                r = self.rodar("HFS", cod, recusa=ValueError("Continuidade insuficiente na pelve."), choi=choi, motivos=motivos, notas=notas, avisos=avisos)
                primario, prometidas = perfil.PERFIS[cod][4], perfil.CADEIAS_DO_RETO if cod == "reto_pelve" else perfil.CADEIAS
                self.assertTrue({perfil.ALVO_MONTADO[cod], primario} <= set(r))
                self.assertGreaterEqual(len(set(r) & set(prometidas)), 4)
                texto = " ".join(motivos)
                self.assertIn(causa, texto)
                self.assertIn("reserva", texto)
                self.assertEqual({n for n in r if "reserva" in notas.get(n, "")}, set(r) - {primario})
                (do_cartao,) = avisos
                self.assertIn(causa, do_cartao["causas"])
                self.assertEqual(do_cartao["nomes"], [n for n in prometidas if n not in r])
                for n in do_cartao["nomes"]:
                    self.assertIn(n, texto)

    def test_as_duas_externas_acabam_no_mesmo_corte(self):

        for cod, sobe, topos in (("loja_prostatica", 0, [0, 0]), ("loja_prostatica", 6, [0, 0]), ("pelve_ginecologica", 6, [0, 0]),
                                 ("loja_prostatica", 7, [0, 7]), ("reto_pelve", 6, [0, 6])):
            femur = self.org["femur_right"] | np.pad(np.broadcast_to(tubo(70, MEIO - 66, 9, 40, 44 + sobe), FORMA), ((0, 40), (0, 0), (0, 0)))
            with self.subTest(perfil=cod, mm=1.5 * sobe), patch.dict(self.org, femur_right=femur):
                try:
                    self.rodar("HFS", cod, recusa=ValueError("só a entrada interessa"))
                except ValueError:
                    self.assertEqual(cod, "pelve_ginecologica")
                if not sobe:
                    base = self.topos[0]
                self.assertEqual([t - base for t in self.topos], topos)

    def test_a_loja_passa_sobre_a_obturatoria(self):

        faixa = (np.abs(X - MEIO) > 24) & (np.abs(X - MEIO) <= 40) & (Y > 76) & (Y < 104) & (Z >= 36) & (Z < 50)
        ct = np.where(np.pad(np.broadcast_to(faixa, FORMA), ((0, 40), (0, 0), (0, 0))) & (self.ct == -90), 60, self.ct).astype(np.int16)
        sem = self.rodar("HFS", "loja_prostatica")["ProstateBed_ai"]
        with patch.object(self, "ct", ct):
            r = self.rodar("HFS", "loja_prostatica")
        obturatoria = r["LN_Obturat_R_ai"] | r["LN_Obturat_L_ai"]
        self.assertGreater((r["ProstateBed_ai"] & obturatoria).sum(), 300)
        self.assertLess((r["ProstateBed_ai"] != sem).sum(), .02 * sem.sum(), "as cadeias não mudam a loja")

    def test_na_loja_a_drenagem_comeca_no_plato_de_l5(self):
        l5 = np.zeros_like(self.org["vertebrae_L5"])
        l5[84:98, 95:112, MEIO - 15:MEIO + 15] = True
        l5[84:112, 122:130, MEIO - 15:MEIO + 15] = True
        with patch.dict(self.org, vertebrae_L5=l5):
            topo = {cod: int(np.flatnonzero(self.rodar("HFS", cod, primario=lambda ct: np.zeros(ct.shape, bool))["LNL_PELVIS_ai"].any((1, 2)))[-1])
                    for cod in ("loja_prostatica", "pelve_ginecologica")}
        self.assertEqual(topo, dict(loja_prostatica=97, pelve_ginecologica=103))

    def test_a_obturatoria_acaba_onde_o_musculo_cruza(self):
        import radai_pelve_exec as px

        lado = np.where(X < MEIO, 7, 8)
        rot = np.where((np.abs(X - MEIO) > 30) & (np.abs(X - MEIO) <= 44) & (Y > 70) & (Y < 100) & (Z >= 20) & (Z < 60), lado, 0).astype(np.uint8)
        rot[(Z >= 60) & (Z < 80) & (np.abs(X - MEIO) < 5) & (Y > 90) & (Y < 110)] = 9
        solto = (Z == 40) & (Y > 90) & (Y < 93) & (X > MEIO + 50) & (X < MEIO + 53)
        gomo = (Z == 42) & (Y > 103) & (Y < 112) & (X > MEIO + 40) & (X < MEIO + 50)
        rot[solto | gomo] = 8
        canal = (np.abs(X - MEIO) > 34) & ((Z < 30) | (Z < 36) & (Y < 82))
        cavidade = ~np.broadcast_to(canal, FORMA) & (np.abs(X - MEIO) <= 43)
        alem = px.alem_do_obturador(rot, dict(lados={l: dict(cabeca=43) for l in "DE"}), cavidade)
        cadeia = rot >= 7
        self.assertTrue(alem[:30][cadeia[:30]].all(), "não segue abaixo do cruzamento")
        self.assertTrue(alem[30:36][(cadeia & ~cavidade)[30:36] & np.broadcast_to(np.abs(X - MEIO) <= 43, FORMA)[30:36]].all(), "nem entra no canal")
        self.assertFalse((alem & cavidade & ~gomo)[30:].any())
        self.assertTrue(alem[solto].all(), "nem deixa pedaço solto do outro lado")
        self.assertTrue(alem[gomo].all(), "nem a sobra da peça que está quase toda lá")
        self.assertFalse((alem & ~(solto | gomo))[36:].any(), "a faixa fina junto da parede fica")
        for cod in ("pelve_ginecologica", "reto_pelve"):
            tirou = []
            def tirar(rot, *resto):
                tirou.append((rot == 7) & (np.arange(len(rot))[:, None, None] < 45))
                return tirou[0]
            antes = self.rodar("HFS", cod, primario=lambda ct: np.zeros(ct.shape, bool))
            with patch.object(px, "alem_do_obturador", side_effect=tirar):
                depois = self.rodar("HFS", cod, primario=lambda ct: np.zeros(ct.shape, bool))
            with self.subTest(perfil=cod):
                if cod == "reto_pelve":
                    self.assertFalse(tirou)
                    continue
                self.assertTrue(tirou[0].any())
                self.assertFalse(depois["LN_Obturat_R_ai"][:44].any())
                self.assertTrue(antes["LN_Obturat_R_ai"][:44].any())
                np.testing.assert_array_equal(depois["LN_Obturat_L_ai"], antes["LN_Obturat_L_ai"])
                np.testing.assert_array_equal(np.logical_or.reduce([depois[n] for n in perfil.CADEIAS if n in depois]), depois["LNL_PELVIS_ai"])

    def com(self, funcao, muda, cod):
        """O perfil com o resultado de uma das montagens trocado: (estruturas, motivos, notas)."""
        import radai_pelve_exec as px
        inteira, motivos, notas = getattr(px, funcao), [], {}
        with patch.object(px, funcao, lambda *a, **k: muda(*inteira(*a, **k))):
            return self.rodar("HFS", cod, motivos=motivos, notas=notas), motivos, notas

    def test_o_alvo_que_partiu_da_rede_de_reserva_leva_a_nota(self):
        import radai_pelve_exec as px
        motivos, notas = [], {}

        def cervix(a):
            return np.where(np.abs(a[2] - 35) <= 2, 3, 0).astype(np.uint8)
        with patch.object(px, "reto_conferido", side_effect=ValueError("fora do lugar")):
            r = self.rodar("HFS", "reto_pelve", rede=cervix, motivos=motivos, notas=notas)
        self.assertEqual(tuple(r), perfil.entregas("reto_pelve"))
        self.assertEqual(motivos, [perfil.RETO_DE_RESERVA])
        self.assertEqual(notas, dict.fromkeys((perfil.PERFIS["reto_pelve"][4], perfil.ALVO_MONTADO["reto_pelve"]), perfil.RETO_DE_RESERVA))

    def test_na_mulher_o_saco_intestinal_da_rede_nao_corta_o_alvo(self):
        def cervix(saco):
            return lambda a: np.where(np.abs(a[2] - 35) <= 2, 3, 2 * saco).astype(np.uint8)
        certo, outro = (self.rodar("HFS", "reto_pelve", rede=cervix(saco)) for saco in (False, True))
        self.assertEqual(tuple(outro), perfil.entregas("reto_pelve"))
        for nome in certo:
            np.testing.assert_array_equal(outro[nome], certo[nome], nome)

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

    def test_so_o_protocolo_de_reto_guarda_o_que_esta_a_frente(self):
        import radai_pelve_exec as px
        inteira, vistos = px.reto_conferido, []

        def espia(*a):
            vistos.append(a[5])
            return inteira(*a)
        for cod, cortar in (("reto_pelve", False), ("loja_prostatica", True)):
            with self.subTest(perfil=cod), patch.object(px, "reto_conferido", espia):
                vistos.clear()
                self.rodar("HFS", cod)
                self.assertEqual(vistos, [cortar])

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

    def test_a_parede_que_toma_a_pelve_inteira_deixa_as_cadeias(self):

        motivos = []
        r = self.rodar("HFS", "reto_pelve", disco_em_tudo=True, motivos=motivos)
        self.assertEqual(tuple(r), perfil.CADEIAS_DO_RETO)
        self.assertEqual(motivos, ["O mesorreto não se formou nesta TC."])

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

        mais = rot.copy()
        mais[1, 18, 5:9] = perfil.CADEIAS.index("LN_Presacral_ai") + 1
        for cod, n_cadeias in (("reto_pelve", 5), ("loja_prostatica", 0)):
            r = perfil.estruturas(cod, avulsa=False, primario_confiavel=True, cadeias=nos, uniao=nos | alvo | (mais > 0), primario=alvo,
                                  separadas=mais)
            self.assertEqual(sum(n.startswith("LN_") for n in r), n_cadeias, cod)
        r = perfil.estruturas("reto_pelve", avulsa=False, primario_confiavel=True, cadeias=nos, uniao=nos | alvo, primario=alvo, separadas=mais)
        self.assertEqual(sum(n.startswith("LN_") for n in r), 0)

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
        self.assertEqual([(x["perfil"], x["somar"]) for x in p], [("reto_pelve", ["comum"])])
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
