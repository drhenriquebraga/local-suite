"""Os 7 mm em gordura em volta das ilíacas, em pelve sintética, sem redes nem exame."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "app"), str(Path(__file__).resolve().parent)]
import numpy as np
from scipy import ndimage as nd
import radai_pelve as perfil
import radai_pelve_exec as px
import radai_pelve_margem as margem
import test_pelve_estruturas as pecas

MM = (1.5,) * 3
FORMA = (24, 70, 90)
Z, Y, X = np.ogrid[:FORMA[0], :FORMA[1], :FORMA[2]]
RAIO = 4.5


def cheio(m):
    return np.broadcast_to(m, FORMA).copy()


def raio_mm(y, x):
    """Distância no corte até a parede de um vaso redondo com centro em y, x."""
    return cheio((np.hypot(Y - y, X - x) - RAIO) * 1.5 + 0. * Z)


class Regra(unittest.TestCase):
    def setUp(self):
        self.dist = raio_mm(35, 30)
        self.vaso = self.dist <= 0
        self.nos = (self.dist <= 3) & (Z >= 6) & (Z < 18)
        self.ct = np.full(FORMA, -100, np.int16)
        self.ct[self.vaso] = 45
        self.nada, self.tudo = np.zeros(FORMA, bool), np.ones(FORMA, bool)

    def rodar(self, proibido=None, cavidade=None, vasos=None, nos=None):
        n = self.nos if nos is None else nos
        antes = n.copy()
        novo = margem.completar(n, vasos or [self.vaso, self.nada], self.ct, self.nada if proibido is None else proibido,
                                self.tudo if cavidade is None else cavidade, MM)
        np.testing.assert_array_equal(n, antes)
        self.assertFalse((novo & n).any(), "só o que faltava")
        self.assertFalse(novo[~n.any((1, 2))].any(), "corte novo")
        return novo

    def com_drenagem(self, m):
        return m & (Z >= 6) & (Z < 18)

    def test_gordura_ate_sete_milimetros_da_parede(self):
        tudo = self.nos | self.rodar()
        self.assertTrue(tudo[self.com_drenagem(self.dist <= 6.3)].all())
        self.assertFalse(tudo[self.dist > 7.7].any())
        raio = lambda m: np.sqrt(m[10].sum() / np.pi) * 1.5
        self.assertAlmostEqual(raio(tudo) - raio(self.vaso), 7, delta=.5)

    def pelve(self, esquerda, direita, gira=0.):
        """Uma artéria de cada lado, com a frente descendo o que se pede, em voxels, a cada corte."""
        giro = gira * (X - 45)
        vaso = lambda x, y: np.hypot(Y - giro - 38 - y, X - x) <= RAIO
        e, d = cheio(vaso(68, esquerda)), cheio(vaso(22, direita))
        ct = np.where(e | d, 45, -100).astype(np.int16)
        nos = nd.binary_dilation(e | d, np.ones((1, 3, 3)))
        frente = lambda m, x: np.where(m[:, :, x].any(1), m[:, :, x].argmax(1), -1) - gira * (x - 45)
        rodar = lambda i, proibido=self.nada, mm=MM: nos | margem.completar(nos, [e, d, self.nada, self.nada], ct, proibido, self.tudo, mm, i)
        return rodar, frente, e | d

    def test_a_ponta_a_frente_do_vaso_que_afunda_sai(self):

        e = cheio(np.hypot(Y - 38 - 2 * np.clip(8 - np.abs(Z - 11.5), 0, 6), X - 68) <= RAIO)
        d = cheio(np.hypot(Y - 38, X - 22) <= RAIO)
        frente = lambda m, z, x: int(m[z, :, x].argmax())
        for nome, direita, no_fundo in (("só um lado avança", 30, 30), ("os dois avançam", 20, 26)):
            with self.subTest(nome):
                nos = cheio((np.abs(X - 68) <= 9) & (Y >= 20) & (Y <= 56) | (np.abs(X - 22) <= 9) & (Y >= direita) & (Y <= 56))
                fica = nos & ~margem.avanco(nos, [e, d, self.nada, self.nada], 0., MM)
                self.assertEqual(frente(fica, 11, 68), no_fundo, "na altura do outro lado")
                self.assertEqual(frente(fica, 0, 68), 26, "onde não afunda, até 12 mm do vaso")
                self.assertEqual(frente(fica, 11, 22), max(direita, 26))
                np.testing.assert_array_equal(fica[:, 44:], nos[:, 44:])
                self.assertTrue(fica[e | d].all())
        justa = nd.binary_dilation(e | d, np.ones((1, 9, 9)))
        self.assertFalse(margem.avanco(justa, [e, d, self.nada, self.nada], 0., MM).any())

    def test_a_frente_nao_faz_ponta_fina(self):
        e, d = (raio_mm(35, x) for x in (66, 24))
        nos = np.minimum(e, d) <= 7
        bico = lambda x, y0, y1: cheio((np.abs(X - x) <= 1.5) & (Y >= y0) & (Y <= y1))
        chifre, recuo, ponte = bico(66, 16, 26), bico(66, 46, 58), cheio((np.abs(X - 45) <= 21) & (np.abs(Y - 28) <= 1))
        com = nos | chifre | recuo | ponte
        antes, vasos = com.copy(), [e <= 0, d <= 0, self.nada, self.nada]
        fora = margem.pontas(com, vasos, 0., MM)
        np.testing.assert_array_equal(com, antes)
        self.assertTrue(fora[chifre & (e > 7.7)].all(), "a ponta da frente sai")
        for nome, m in (("o recuo de trás", recuo), ("o que liga as duas bandas", ponte), ("os 7 mm do vaso", np.minimum(e, d) <= 6.3)):
            self.assertFalse((fora & m).any(), nome)
        self.assertFalse(margem.pontas(com, [self.nada] * 4, 0., MM).any(), "sem as ilíacas não mexe")

        acaba = com & ~((e <= 0) & (X > 64))
        self.assertFalse((margem.pontas(acaba, vasos, 0., MM) & (e <= 6.3)).any())

        self.assertFalse((margem.pontas(com, vasos, .5, MM) & recuo).any())

    def test_a_frente_nao_desce_com_o_vaso_que_afunda(self):
        afunda = np.clip(8 - np.abs(Z - 11.5), 0, 6)
        rodar, frente, vasos = self.pelve(afunda, 0)
        velho, novo = rodar(None), rodar(0.)
        self.assertGreaterEqual(frente(velho, 68)[11] - frente(velho, 22)[11], 5)
        for z in range(24):
            self.assertAlmostEqual(frente(novo, 68)[z], frente(novo, 22)[z], delta=1.1)
        self.assertFalse((velho & ~novo).any())
        np.testing.assert_array_equal(novo[..., :45], velho[..., :45], "o outro lado não muda")
        self.assertTrue(novo[vasos].all())

        rodar, frente, _ = self.pelve(2 * afunda, 0)
        a = frente(rodar(None), 68) - frente(rodar(0.), 68)
        self.assertAlmostEqual(a.max() * 1.5, margem.ADIANTE_MM, delta=1.6)

    def test_a_frente_so_muda_onde_um_lado_afunda_mais(self):
        afunda = np.clip(8 - np.abs(Z - 11.5), 0, 6)
        for nome, pelve, i in (("os dois juntos", self.pelve(afunda, afunda), 0.), ("bacia girada", self.pelve(0, 0, .12), .12),
                               ("um lado mais atrás de ponta a ponta", self.pelve(6, 0), 0.)):
            with self.subTest(nome):
                np.testing.assert_array_equal(pelve[0](i), pelve[0](None))

        rodar, frente, _ = self.pelve(afunda, 0)
        longa = frente(rodar(None, mm=(15., 1.5, 1.5)), 68) - frente(rodar(0., mm=(15., 1.5, 1.5)), 68)
        curta = frente(rodar(None), 68) - frente(rodar(0.), 68)
        self.assertGreaterEqual(curta[11], 5)
        self.assertLessEqual(longa[11], 1)

    def test_a_frente_que_avanca_para_na_alca(self):
        rodar, frente, _ = self.pelve(np.clip(8 - np.abs(Z - 11.5), 0, 6), 0)
        alca = cheio((Y < 32) & (X > 45))
        self.assertLess(frente(rodar(0.), 68)[11], 30)
        self.assertEqual(frente(rodar(0., alca), 68)[11], 32)

    def test_nao_entra_em_orgao_osso_musculo_nem_fora_da_cavidade(self):

        bexiga, osso, parede = cheio(Y < 31), cheio(Y > 39), cheio(X < 24)
        novo = self.rodar(proibido=bexiga | osso, cavidade=~parede)
        self.assertFalse((novo & (bexiga | osso | parede)).any())
        livre = self.com_drenagem(self.dist <= 6.3) & ~(bexiga | osso | parede)
        self.assertTrue((self.nos | novo)[livre].all())

    def test_nao_pula_o_musculo(self):
        lamina = cheio((X >= 37) & (X < 39))
        self.assertGreater((self.rodar() & (X >= 39)).sum(), 50)
        self.assertFalse((self.rodar(proibido=lamina) & (X >= 39)).any())

    def test_linfonodo_encostado_no_vaso_entra(self):
        no = ((Z - 12) / 4) ** 2 + ((Y - 35) / 4) ** 2 + ((X - 38.5) / 4) ** 2 <= 1
        self.ct[no & ~self.vaso] = 40
        novo = self.rodar()
        dentro = no & self.com_drenagem(self.dist <= 6.3) & ~self.nos
        self.assertGreater(dentro.sum(), 50)
        self.assertTrue(novo[dentro].all())

    def test_tecido_grosso_sem_rotulo_fica_fora(self):
        alca = cheio(np.hypot(Y - 35, X - 51) <= 14)
        self.ct[alca] = 40
        novo = self.rodar()
        self.assertLess((novo & alca).sum(), .1 * (alca & self.com_drenagem(self.dist <= 7) & ~self.nos).sum())
        self.assertTrue((self.nos | novo)[self.com_drenagem(self.dist <= 6.3) & (X < 34)].all(), "a gordura do outro lado entra")

    def test_ar_nao_e_gordura(self):
        ar = cheio(X > 38)
        self.ct[ar] = -900
        self.assertFalse((self.rodar() & (X > 39)).any())

    def test_a_externa_acaba_onde_acaba(self):

        faixa = cheio((X > 50) & (X < 60) & (Y > 25) & (Y < 45)) & (Z >= 2) & (Z < 18)
        novo = self.rodar(nos=self.nos | faixa)
        self.assertFalse(novo[:6].any())
        self.assertTrue(novo[6:18].any((1, 2)).all())

    def test_o_vaso_que_ficou_para_tras_nao_volta(self):

        arteria = raio_mm(35, 41) <= 0
        nos = self.nos | (raio_mm(35, 41) <= 3) & (Z >= 12) & (Z < 18)
        nos &= ~(arteria & (Z < 12))
        novo = self.rodar(vasos=[self.vaso, arteria & ~self.vaso], nos=nos)
        self.assertFalse((novo & arteria & ~self.vaso)[:12].any())
        self.assertFalse((novo & (X > 47))[:12].any(), "anel em volta da artéria onde ela já acabou")
        self.assertTrue((novo & (X > 47))[12:18].any((1, 2)).all())

    def test_corte_pulado_no_meio_do_vaso(self):

        nos = self.nos & ~((Z >= 10) & (Z < 13) & (X > 27))
        tudo = nos | self.rodar(nos=nos)
        self.assertTrue(tudo[self.com_drenagem(self.dist <= 6.3)].all())

    def test_vaso_de_um_lado_so(self):
        outro = raio_mm(35, 65)
        sozinho = self.rodar()
        self.assertGreater(sozinho.sum(), 0)
        np.testing.assert_array_equal(self.rodar(vasos=[self.vaso, outro <= 0]), sozinho)

    def test_onde_o_vaso_nao_afundou_ele_nao_e_erguido(self):

        e, d = (cheio(np.hypot(Y - 38, X - x) <= RAIO) for x in (68, 22))
        ct = np.where(e | d, 45, -100).astype(np.int16)
        falha = (Z >= 9) & (Z < 15)
        nos = nd.binary_dilation(e | d, np.ones((1, 3, 3))) | cheio((Y >= 26) & (Y <= 38) & ((np.abs(X - 22) <= 6) | (np.abs(X - 68) <= 6) & ~falha))
        novo = nos | margem.completar(nos, [e, d, self.nada, self.nada], ct, self.nada, self.tudo, MM, 0.)
        frente = [int(m.argmax()) for m in novo[9:15, :, 68]]
        vaso = int(e[10, :, 68].argmax())
        self.assertTrue(all(abs(vaso - 7 / 1.5 - f) <= 1 for f in frente), frente)

    def test_sem_drenagem_ou_sem_vaso(self):
        self.assertFalse(self.rodar(nos=self.nada).any())
        self.assertFalse(self.rodar(vasos=[self.nada]).any())


class FossoDasComuns(unittest.TestCase):
    """Entre a ilíaca comum, o psoas e a vértebra a cadeia é o espaço todo."""

    def setUp(self):
        self.vertebra = cheio(np.hypot(Y - 58, X - 45) <= 18)
        self.psoas = cheio(np.hypot(Y - 52, X - 78) <= 11)
        self.vaso = cheio(np.hypot(Y - 32, X - 63) <= 4.5)
        self.comum = cheio(np.hypot(Y - 32, X - 63) <= 4.5 + 7 / 1.5) & ~self.vertebra & ~self.psoas & (Z >= 6) & (Z < 18)
        self.ct = np.full(FORMA, -100, np.int16)
        self.ct[self.vertebra], self.ct[self.psoas], self.ct[self.vaso] = 300, 55, 45
        self.nada = np.zeros(FORMA, bool)

        self.vao = cheio((Y > 41) & (Y < 48) & (X > 62) & (X < 67)) & ~self.vertebra & ~self.psoas

    def rodar(self, proibido=None, ct=None):
        antes = self.comum.copy()
        novo = margem.fosso(self.comum, self.vaso, self.vertebra, self.psoas, self.nada if proibido is None else proibido, self.ct if ct is None else ct, MM)
        np.testing.assert_array_equal(self.comum, antes)
        self.assertFalse((novo & (self.comum | self.vertebra | self.psoas)).any())
        self.assertFalse(novo[~self.comum.any((1, 2))].any(), "corte novo")
        return novo

    def test_enche_o_vao_entre_o_vaso_o_psoas_e_a_vertebra(self):
        dentro = self.vao & (Z >= 6) & (Z < 18)
        self.assertGreater(dentro.sum(), 200)
        self.assertLess((dentro & self.comum).sum(), .2 * dentro.sum())
        self.assertGreater((self.rodar() & dentro).sum(), .75 * (dentro & ~self.comum).sum())

    def test_nao_cresce_para_a_frente_nem_passa_de_quinze_milimetros(self):
        novo = self.rodar()
        self.assertFalse(novo[:, :22].any())
        longe = nd.distance_transform_edt(~self.vaso, sampling=MM)
        self.assertLessEqual(longe[novo].max(), margem.FOSSO_MM)

    def test_disco_intestino_e_alca_sem_rotulo_ficam_fora(self):
        disco = self.vao & (Z >= 10) & (Z < 12)
        self.assertFalse((self.rodar(disco) & disco).any())
        alca = cheio(np.hypot(Y - 47, X - 62) <= 0) | self.nada
        ct = self.ct.copy()
        ct[self.vao] = -300
        self.assertFalse((self.rodar(ct=ct) & self.vao & nd.binary_erosion(self.vao)).any())
        self.assertFalse((self.rodar(alca) & alca).any())

    def test_o_fundo_acaba_na_altura_do_outro_lado(self):
        nos = cheio((np.abs(X - 45) <= 25) & (Y >= 20) & (Y <= 34))
        fundo = lambda ye, yd: cheio((np.abs(X - 66) <= 4) & (Y > 34) & (Y <= ye) | (np.abs(X - 24) <= 4) & (Y > 34) & (Y <= yd))
        ate = lambda m, x: int(np.flatnonzero(m[10, :, x])[-1])
        for ye, yd, fica in ((50, 42, 42), (42, 50, 42), (46, 46, 46)):
            novo = margem.nivelar(fundo(ye, yd), nos, 0.)
            self.assertEqual([ate(novo, 66), ate(novo, 24)], [fica, fica])
        gira = margem.nivelar(fundo(50, 42), nos, .1)
        self.assertEqual([ate(gira, 66), ate(gira, 24)], [47, 42], "a bacia girada desce para um lado")
        self.assertFalse(margem.nivelar(fundo(50, 0), nos, 0.).any(), "o outro lado não tem recuo")
        ao_lado = cheio((np.abs(X - 72) <= 2) & (Y > 34) & (Y <= 44))
        np.testing.assert_array_equal(margem.nivelar(ao_lado, nos | cheio((np.abs(X - 66) <= 3) & (Y > 34) & (Y <= 46)), 0.), ao_lado)

    def test_o_recuo_nao_se_aprofunda_para_cima(self):
        nos = cheio((np.abs(X - 45) <= 25) & (Y >= 20) & (Y <= 34)) & (Z >= 6)
        fundo = np.where(Z < 12, 42, 48)
        novo = margem.nivelar(cheio((np.abs(np.abs(X - 45) - 21) <= 4) & (Y > 34) & (Y <= fundo)) & (Z >= 6), nos, 0.)
        self.assertEqual({int(np.flatnonzero(m.any(1))[-1]) for m in novo[6:]}, {42})

    def test_a_lingueta_sai_e_a_ligacao_entre_os_dois_lados_fica(self):
        nos = cheio((np.abs(np.abs(X - 45) - 21) <= 9) & (Y >= 20) & (Y <= 34))
        psoas = cheio((np.abs(np.abs(X - 45) - 33) <= 8) & (Y >= 24) & (Y <= 39))
        liga = cheio((np.abs(X - 45) < 12) & (Y >= 33) & (Y <= 34))
        recuo = cheio((np.abs(np.abs(X - 45) - 18) <= 4) & (Y > 34) & (Y <= 42))
        lingueta = cheio((np.abs(np.abs(X - 45) - 30) <= 7) & (Y >= 40) & (Y <= 42))
        novo = margem.acertar(liga | recuo | lingueta, nos, psoas, 0., MM)
        self.assertTrue(novo[liga].all())
        self.assertGreater(novo[recuo].mean(), .9)
        self.assertLess(novo[lingueta & ~nd.binary_dilation(recuo, np.ones((1, 3, 3)))].mean(), .02)

    def test_sem_a_cadeia_nao_faz_nada(self):
        self.assertFalse(margem.fosso(self.nada, self.vaso, self.vertebra, self.psoas, self.nada, self.ct, MM).any())

    def test_o_que_entrou_recebe_o_rotulo_da_cadeia_ao_lado(self):
        rot = np.zeros(FORMA, np.uint8)
        rot[self.comum] = 1
        rot[self.comum & (X > 63)] = 2
        antes, novo = rot.copy(), self.rodar()
        px.seguir_a_cadeia(rot, novo)
        self.assertTrue((rot[novo] > 0).all())
        np.testing.assert_array_equal(rot[~novo], antes[~novo])
        self.assertEqual(set(np.unique(rot[novo & (X > 66)])), {2})


class NaAlturaDeL5(unittest.TestCase):
    """Da TC às estruturas: a comum esquerda longe do psoas, a direita encostada nele."""

    @classmethod
    def setUpClass(cls):
        bacia = pecas.Posicoes("rodar")
        pecas.Posicoes.setUpClass()
        z, y, x = np.ogrid[tuple(slice(n) for n in bacia.forma)]
        x = x - pecas.MEIO
        disco = lambda b, a, r: np.hypot(y - b, x - a) <= r
        alto, vertebra = (z >= 84) & (z < 110), disco(126, 0, 20)
        org = {k: np.asarray(m) & ~alto for k, m in bacia.org.items()}
        for lado, s in (("left", 1), ("right", -1)):
            org["iliac_artery_" + lado] |= alto & disco(100, 16 * s, 3)
            org["iliac_vena_" + lado] |= alto & disco(110, 17 * s, 4)
        org["iliopsoas_left"] |= alto & disco(106, 43, 11)
        org["iliopsoas_right"] |= alto & disco(106, -31, 11)
        fresta = (z >= 88) & (z < 92) & (y >= 117) & (y < 119)
        org["vertebrae_L5"] |= alto & (vertebra | (y >= 120) & (np.abs(x) < 50)) & ~(fresta & vertebra)
        org["colon"] |= (z >= 96) & (z < 104) & disco(95, 0, 8)
        massa = (z >= 92) & (z < 96) & disco(90, 32, 6)
        ct = bacia.ct.copy()
        ct[alto & (np.abs(x) < 60) & (y >= 60) & (y < 140)] = -90
        ct[np.broadcast_to(massa, ct.shape)] = 45
        for k, h in (("vertebrae_L5", 700), ("iliopsoas_left", 45), ("iliopsoas_right", 45), ("colon", 35)):
            ct[alto & org[k]] = h
        vasos = np.logical_or.reduce([org[k][84:104] for k in px.ILIACAS])
        perto = nd.distance_transform_edt(~vasos, sampling=(1e3, 1.5, 1.5)) <= 4.5
        ct[84:104][perto & np.isin(ct[84:104], (-90, 60))] = 60
        with patch.object(pecas.Posicoes, "org", org), patch.object(pecas.Posicoes, "ct", ct):
            cls.nos = bacia.rodar("HFS", "loja_prostatica")["LNL_PELVIS_ai"][84:104]
        cls.y, cls.x, cls.gordura = y, x, ct[84:104] == -90
        cls.fresta, cls.massa, cls.colon = fresta[84:104] & vertebra & (np.abs(x) < 12), massa[84:104] & (y < 94), org["colon"][84:104]

    def test_a_frente_vai_reta_da_arteria_ao_psoas(self):
        dentro = self.gordura & (self.x >= 22) & (self.x <= 30) & (self.y >= 100) & (self.y <= 108)
        self.assertGreater(self.nos[dentro].mean(), .98)
        self.assertLess((self.nos & (self.x > 24) & (self.y < 93)).sum(), 60, "nada adiante da reta")
        self.assertFalse((self.nos & self.massa).any(), "a massa à frente fica fora")
        self.assertFalse((self.nos & self.colon).any())

    def test_o_recuo_dos_dois_lados_acaba_na_mesma_altura_e_sem_lingueta(self):
        self.assertFalse((self.nos & (self.x <= -25) & (self.y >= 112)).any(), "atrás do psoas direito")
        self.assertGreater((self.nos & (self.x < -18) & (self.y >= 112)).sum(), 100, "o recuo segue cheio")
        recuo = self.gordura & (self.x > 22) & (self.x < 32) & (self.y >= 108) & (self.y <= 117)
        self.assertGreater(self.nos[recuo].mean(), .85)
        for m in self.nos:
            fundo = [int(np.flatnonzero(lado.any(1))[-1]) for lado in (m[:, :pecas.MEIO], m[:, pecas.MEIO:])]
            self.assertLessEqual(abs(fundo[0] - fundo[1]), 1)

    def test_a_fresta_entre_a_vertebra_e_o_disco_e_osso(self):
        self.assertGreater(self.fresta.sum(), 100)
        self.assertFalse((self.nos & self.fresta).any())


class NaExecucao(unittest.TestCase):
    """Da TC às estruturas, em todos os perfis e no automático, com a drenagem colada nos vasos."""

    @classmethod
    def setUpClass(cls):
        cls.bacia = pecas.Posicoes("rodar")
        pecas.Posicoes.setUpClass()
        org, ct = cls.bacia.org, cls.bacia.ct.copy()
        ct[ct == 60] = -90
        vasos = np.logical_or.reduce([org[k] for k in px.ILIACAS])
        cls.anel = nd.distance_transform_edt(~vasos, sampling=(1e3, 1.5, 1.5)) <= 6
        inteira = np.pad(pecas.linfonodos(pecas.pelve()), ((0, 40), (0, 0), (0, 0)))
        ct[inteira & (nd.distance_transform_edt(~vasos, sampling=MM) <= 3.1)] = 60
        ct[inteira & (np.abs(pecas.X - pecas.MEIO) > 34) & (nd.distance_transform_edt(~vasos, sampling=MM) > 9)] = 60
        faixa = np.pad((np.abs(pecas.X - pecas.MEIO) < 26) & (pecas.Z >= 56) & (pecas.Z < 88) & (pecas.Y > 108 - .35 * (pecas.Z - 40)),
                       ((0, 40), (0, 0), (0, 0)))
        ct[inteira & faixa] = 60
        cls.ct = ct

    def rodar(self, cod):

        with patch.object(pecas.Posicoes, "ct", self.ct), patch("radai_pelve_soma.encaixe", side_effect=lambda rot, *a: rot):

            return self.bacia.rodar("HFS", cod, primario=None if cod in perfil.ALVO_MONTADO else lambda ct: np.zeros(ct.shape, bool))

    def test_a_ponta_da_frente_sai_de_tudo_que_leva_drenagem(self):
        def ponta(lado):
            return lambda nos, *a: nos & (np.arange(nos.shape[1])[None, :, None] < 70) & ((np.arange(nos.shape[2]) > pecas.MEIO) == lado)
        nada = lambda nos, *a: np.zeros(nos.shape, bool)
        for cod in ("pelve_ginecologica", "loja_prostatica"):
            with patch.object(margem, "completar", side_effect=nada):
                with patch.object(margem, "avanco", side_effect=nada), patch.object(margem, "pontas", side_effect=nada):
                    antes = self.rodar(cod)
                with patch.object(margem, "avanco", side_effect=ponta(True)), patch.object(margem, "pontas", side_effect=ponta(False)):
                    r = self.rodar(cod)
            alvo = r.get("ProstateBed_ai", False)
            for nome in r:
                if nome != "ProstateBed_ai":
                    with self.subTest(perfil=cod, estrutura=nome):
                        self.assertFalse((r[nome] & ~alvo)[:, :68].any())
            self.assertGreater(antes["LNL_PELVIS_ai"][:, :68].sum(), 1000)
            np.testing.assert_array_equal(r["LNL_PELVIS_ai"][:, 76:], antes["LNL_PELVIS_ai"][:, 76:])

    def so_a_borda(self, antes, depois):
        """A mesma estrutura depois do contorno liso: muda um voxel de borda aqui e ali, sem degrau e quase sem volume."""
        cruz = nd.generate_binary_structure(2, 1)[None]
        muda = antes ^ depois
        borda = nd.binary_dilation(antes, cruz) & ~nd.binary_erosion(antes, cruz)
        self.assertFalse((muda & ~borda).any(), "mudou além da borda")
        juntos, _ = nd.label(muda, np.ones((3, 3, 3)))
        self.assertLessEqual(np.bincount(juntos.ravel())[1:].max(initial=0), 4, "degrau na borda")
        self.assertLessEqual(muda.sum(), .001 * antes.sum(), "mudou o volume")

    def test_a_conferencia_da_borda_acusa(self):
        m = np.zeros((20, 60, 60), bool)
        m[4:16, 15:45, 15:45] = True
        def muda(onde, valor):
            outra = m.copy()
            outra[onde] = valor
            return outra
        self.so_a_borda(m, m)
        self.so_a_borda(m, muda((8, 14, slice(20, 23)), True))
        for nome, outra in (("degrau", muda((8, 14, slice(20, 26)), True)), ("cortada pela cadeia", muda((slice(4, 7), slice(15, 45), slice(40, 45)), False)),
                            ("furo", muda((8, 30, 30), False)), ("solto", muda((8, 5, 5), True)), ("volume", muda((slice(4, 16), 15, slice(15, 45, 4)), False))):
            with self.subTest(quebra=nome), self.assertRaises(AssertionError):
                self.so_a_borda(m, outra)

    def test_todos_os_perfis(self):
        import radai_pelve_contorno as contorno
        alvos, inteiras = [], contorno.regioes
        def guardar(rot, nos, alvo, uniao):
            alvos.append(None if alvo is None else np.packbits(alvo))
            return inteiras(rot, nos, alvo, uniao)
        guarda = patch.object(contorno, "regioes", side_effect=guardar)
        guarda.start()
        self.addCleanup(guarda.stop)
        for cod in (*perfil.PERFIS, None):
            with self.subTest(perfil=cod):
                sem_pontas = patch.object(margem, "pontas", side_effect=lambda nos, *a: np.zeros(nos.shape, bool))
                with sem_pontas:
                    com = self.rodar(cod)
                bacia, inteira = [], margem.avanco
                def nada(nos, *a):
                    bacia.append(a[-1])
                    return np.zeros(nos.shape, bool)
                with patch.object(margem, "completar", side_effect=nada), patch.object(margem, "avanco", side_effect=inteira) as ponta, \
                        sem_pontas as pontas, patch.object(margem, "nivelar", side_effect=margem.nivelar) as nivel:
                    sem = self.rodar(cod)
                self.assertEqual([i is None for i in bacia], [cod == "reto_pelve"], "no alvo de reto a frente segue o vaso")
                self.assertEqual([m.call_count for m in (ponta, pontas)], [cod != "reto_pelve"] * 2)
                self.assertEqual(nivel.called, cod != "reto_pelve")
                self.assertEqual(tuple(com), tuple(sem))
                for nome in sem:
                    if nome != "ProstateBed_ai":
                        self.assertFalse((sem[nome] & ~com[nome]).any(), nome + " perdeu voxel")
                    cortes = lambda m: np.flatnonzero(m.any((1, 2)))[[0, -1]].tolist()
                    if nome.startswith("LN"):
                        self.assertEqual(cortes(com[nome]), cortes(sem[nome]), nome)
                if "Mesorectum_ai" in com:
                    np.testing.assert_array_equal(com["Mesorectum_ai"], sem["Mesorectum_ai"])
                if "ProstateBed_ai" in com:

                    np.testing.assert_array_equal(*alvos[-2:])
                    self.so_a_borda(sem["ProstateBed_ai"], com["ProstateBed_ai"])
                cadeias = [com[n] for n in com if n in perfil.CADEIAS]
                self.assertEqual(sum(m.astype(np.uint8) for m in cadeias).max(), 1)
                if "LNL_PELVIS_ai" not in com:
                    continue
                nos = com["LNL_PELVIS_ai"]
                np.testing.assert_array_equal(np.logical_or.reduce(cadeias), nos)
                for nome in ("PELVIS_UNION_ai", "BED_UNION_ai"):
                    if nome in com:
                        self.assertFalse((nos & ~com[nome]).any(), nome)
                org = self.bacia.org
                novo = nos & ~sem["LNL_PELVIS_ai"]
                for nome in ("sacrum", "hip_left", "hip_right", "urinary_bladder", "iliopsoas_left", "iliopsoas_right"):
                    self.assertFalse((novo & org[nome]).any(), nome)
                gordura = self.anel & (self.ct == -90) & sem["LNL_PELVIS_ai"].any((1, 2))[:, None, None]
                gordura &= ~np.logical_or.reduce([org[k] for k in ("iliopsoas_left", "iliopsoas_right", "colon")])
                gordura[36:40] = gordura[-60:] = False
                self.assertGreater(gordura.sum(), 3000)
                self.assertGreater((gordura & nos).sum(), .97 * gordura.sum())
                self.assertLess((gordura & sem["LNL_PELVIS_ai"]).sum(), .7 * gordura.sum())


if __name__ == "__main__":
    unittest.main()
