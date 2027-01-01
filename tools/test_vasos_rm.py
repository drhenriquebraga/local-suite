"""Vasos do encéfalo em volta da metástase, provados em imagem sintética de medida conhecida."""
import os
import sys
import unittest

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import radai_lung_vasos as tubo
import radai_vasos_rm as V

SP = (1.0, 0.5, 0.5)
# GUARDA: o módulo mede a partir do centro do primeiro voxel; aqui, da face do cubo
MEIO = .5 * np.array(SP)
SANGUE = 2100.0


def curva(a, b, arco=0.0, para=(0, 0, 1), n=300):
    a, b, t = np.array(a, float), np.array(b, float), np.linspace(0, 1, n)[:, None]
    v = np.cross(b - a, para)
    return a + (b - a) * t + v / max(np.linalg.norm(v), 1e-9) * arco * np.sin(np.pi * t)


def pintar(h, passo, linha, diametro, valor=SANGUE):
    eixo = (np.arange(h.shape[0]) + .5) * passo
    lo = np.maximum(0, ((linha.min(0) - diametro) / passo).astype(int))
    hi = np.minimum(h.shape, ((linha.max(0) + diametro) / passo).astype(int) + 1)
    s = tuple(slice(a, b) for a, b in zip(lo, hi))
    q = np.stack(np.meshgrid(*[eixo[x] for x in s], indexing="ij"), -1)
    h[s][np.isfinite(cKDTree(linha).query(q.reshape(-1, 3), distance_upper_bound=diametro / 2)[0]).reshape(q.shape[:3])] = valor


def distancia_a(h, passo, centro):
    e = (np.arange(h.shape[0]) + .5) * passo
    return np.sqrt((e[:, None, None] - centro[0]) ** 2 + (e[None, :, None] - centro[1]) ** 2 + (e[None, None] - centro[2]) ** 2)


def adquirir(h, passo, ruido=30.0, borrao=1.0, semente=0):
    """Aquisição de 1 mm com borrão e ruído, interpolada para a grade do arquivo."""
    k = int(round(1 / passo))
    a = ndi.gaussian_filter(h, borrao / 2.355 / passo)
    a = .5 * (a[k // 2::k, k // 2::k, k // 2::k] + a[k // 2 - 1::k, k // 2 - 1::k, k // 2 - 1::k])
    a = a + np.random.default_rng(semente).normal(0, ruido, a.shape)
    n = a.shape[0]
    return tubo.reamostrar(a.astype(np.float32), (n, 2 * n, 2 * n), cubica=True)


def bola_na_serie(forma, centro, raio):
    q = [(np.arange(n) + .5) * s - c for n, s, c in zip(forma, SP, centro)]
    return q[0][:, None, None] ** 2 + q[1][None, :, None] ** 2 + q[2][None, None] ** 2 <= raio ** 2


def rodar(a, lesoes, encefalo=None):
    m = V.medir(a, SP, lesoes, np.ones(a.shape, bool) if encefalo is None else encefalo, sangue=SANGUE)
    v = V.tracar(m)
    return m, v, V.campo(v)


def ler(sd, g, mm):
    return ndi.map_coordinates(sd, g.indice(np.asarray(mm) - MEIO).T, order=1, mode="nearest")


class Arvore(unittest.TestCase):
    """Ramos de 1 a 6 mm, curva, bifurcação, uma lesão com vaso que entra nela e outra lesão ao lado."""
    LADO, F = 48, .25
    LESAO, OUTRA = ((25., 23., 31.), 4.5), ((38., 33., 12.), 3.0)

    @classmethod
    def setUpClass(cls):
        h = np.full((int(cls.LADO / cls.F),) * 3, 1000, np.float32)
        a = curva((-2, 11, 10), (50, 12, 14), 4)
        b = curva(a[120], (24, 32, 22), 3, (1, 0, 0))
        c = curva(b[220], (44, 38, 34), -3, (0, 1, 0))
        d = curva(b[-1], (8, 34, 40), 4, (1, 0, 0))
        e = curva(c[150], (42, 22, 43), 2)
        entra = curva(c[60], np.array(cls.LESAO[0]) + (0, 1.5, 0), 1.5, (0, 1, 0))
        cls.ramos = dict(seio=(curva((-2, 42, 24), (50, 43, 26), 2), 6.0), tronco=(a, 3.0), dois=(b, 2.0), dois_b=(c, 2.0),
                         meio=(d, 1.5), fino=(e, 1.0), entra=(entra, 2.0))
        for centro, raio, miolo in (cls.LESAO + (1.8,), cls.OUTRA + (0,)):
            d_ = distancia_a(h, cls.F, centro)
            h[d_ < raio] = 1700
            h[d_ < miolo] = 700
        dentro = [distancia_a(h, cls.F, c) < r for c, r in (cls.LESAO, cls.OUTRA)]
        guarda = [h[x] for x in dentro]
        for linha, diam in cls.ramos.values():
            pintar(h, cls.F, linha, diam)
        for x, y in zip(dentro, guarda):
            h[x] = y
        cls.a = adquirir(h, cls.F)
        cls.les = bola_na_serie(cls.a.shape, *cls.LESAO)
        cls.todas = cls.les | bola_na_serie(cls.a.shape, *cls.OUTRA)
        cls.m, cls.v, cls.sd = rodar(cls.a, cls.todas)
        cls.g = cls.m["g"]

    def livres(self, nome):
        linha = self.ramos[nome][0]
        k = ((linha > 2) & (linha < self.LADO - 2)).all(1)
        for c, r in (self.LESAO, self.OUTRA):
            k &= np.linalg.norm(linha - c, axis=1) > r
        return linha[k]

    def test_acha_o_comprimento_e_o_calibre(self):
        e = self.v["linhas"]
        perto = cKDTree(e[:, :3] + MEIO)
        for nome in ("tronco", "dois", "dois_b", "meio", "entra", "seio"):
            q, diam = self.livres(nome), self.ramos[nome][1]
            self.assertGreaterEqual((ler(self.sd, self.g, q) <= .3).mean(), .95, nome)
            if nome == "seio":
                continue
            d, i = perto.query(q)
            erro = e[i[d < 1], 3] - diam / 2
            self.assertLess(abs(float(np.median(erro))), .2, nome)
            self.assertLess(float(np.percentile(np.abs(erro), 90)), .3, nome)
        d, i = perto.query(self.livres("fino"))
        self.assertGreater((d < 1).mean(), .8)
        self.assertLess(abs(float(np.median(e[i[d < 1], 3])) - .5), .2)

    def test_o_seio_sai_como_regiao_do_tamanho_certo(self):
        dentro = self.v["sd_grossos"] <= 0
        q = self.livres("seio")
        ml = np.pi * 9 * self.LADO / 1000
        self.assertGreater((ler(self.v["sd_grossos"], self.g, q) < -1.5).mean(), .97)
        self.assertLess(abs(float(dentro.sum()) * self.g.passo ** 3 / 1000 / ml - 1), .15)

    def test_quase_nada_de_falso(self):
        e, t = self.v["linhas"], self.v["trecho"]
        alvo = np.concatenate([np.c_[x, np.full(len(x), d / 2)] for x, d in self.ramos.values()])
        d, i = cKDTree(alvo[:, :3]).query(e[:, :3] + MEIO)
        passo = np.r_[np.linalg.norm(np.diff(e[:, :3], axis=0), axis=1) * (np.diff(t) == 0), 0]
        falso = (d > alvo[i, 3] + .8) & (np.linalg.norm(e[:, :3] + MEIO - self.LESAO[0], axis=1) > self.LESAO[1])
        self.assertLess(passo[falso].sum(), .05 * passo.sum())

    def test_nenhuma_lesao_sai_como_vaso(self):
        self.assertFalse(((self.sd < 0) & (self.m["sd_les"] < 0)).any())
        casca = self.g.sinal(bola_na_serie(self.a.shape, *self.OUTRA))
        self.assertFalse(((self.sd < 0) & (casca < 2.5)).any())

    def test_o_vaso_que_entra_encosta_sem_buraco(self):
        c, r = self.LESAO
        q = self.ramos["entra"][0]
        for recuo in (0.0, 1.0):
            sd_les = np.minimum(self.g.sinal(self.les) + recuo, self.g.sinal(self.todas & ~self.les))
            sd = V.campo(self.v, sd_lesoes=sd_les)
            d = np.linalg.norm(q - c, axis=1)
            beira = q[(d > r - recuo + .3) & (d < r + 3)]
            self.assertLess(float(ler(sd, self.g, beira).max()), .3)
            self.assertFalse(((sd < 0) & (sd_les < 0)).any())
        p = V.perto(self.v, self.g.sinal(self.les))
        self.assertTrue(p["encosta"])
        self.assertLess(np.linalg.norm(np.array(p["ponto_mm"]) + MEIO - c), r + 2.5)


def bloco(lado=36, f=.5):
    return np.full((int(lado / f),) * 3, 1000, np.float32)


class Casos(unittest.TestCase):
    def test_continua_no_trecho_fraco_e_nao_inventa_ponte(self):
        for valor, liga in ((1650, True), (1000, False)):
            h = bloco(f=.25)
            linha = curva((2, 18, 18), (34, 18, 18))
            pintar(h, .25, linha, 1.6)
            vao = (linha[:, 0] > 15) & (linha[:, 0] < 21)
            pintar(h, .25, linha[vao], 1.6, valor)
            _m, v, sd = rodar(adquirir(h, .25, 20), np.zeros((36, 72, 72), bool))
            z = np.linspace(16.5, 19.5, 13)
            tem = ler(sd, v["grade"], np.c_[z, np.full(13, 18.), np.full(13, 18.)]) <= .3
            self.assertEqual(bool(tem.all()) if liga else bool(tem.any()), liga)

    def test_vao_curto_e_escuro_fica_aberto(self):
        h = bloco(f=.25)
        pintar(h, .25, curva((2, 18, 18), (34, 18, 18)), 1.6)
        h[66:78] = 1000
        _m, v, sd = rodar(adquirir(h, .25, 20), np.zeros((36, 72, 72), bool))
        z = np.linspace(17, 19, 9)
        self.assertFalse((ler(sd, v["grade"], np.c_[z, np.full(9, 18.), np.full(9, 18.)]) <= 0).any())

    def test_vaso_encostado_na_lesao_continua_inteiro(self):
        h = bloco(f=.25)
        h[distancia_a(h, .25, (18, 18, 18)) < 5] = 1600
        pintar(h, .25, curva((2, 23.8, 18), (34, 23.8, 18)), 1.6)
        m, v, sd = rodar(adquirir(h, .25, 20), bola_na_serie((36, 72, 72), (18, 18, 18), 5))
        z = np.linspace(4, 32, 57)
        self.assertGreater((ler(sd, v["grade"], np.c_[z, np.full(57, 23.8), np.full(57, 18.)]) <= .3).mean(), .95)
        self.assertEqual(v["info"]["trechos"], 1)
        self.assertTrue(V.perto(v, m["sd_les"])["encosta"])

    def test_faixa_de_dura_nao_e_vaso(self):
        for largura in (6, 8, 10):
            h = bloco(f=.25)
            h[:, 62:83] = 500
            h[:, 70:75, 72 - 2 * largura:72 + 2 * largura] = 1600
            _m, v, _sd = rodar(adquirir(h, .25, 25), np.zeros((36, 72, 72), bool))
            self.assertLess(v["info"]["comprimento_mm"], 12, largura)

    def test_largo_e_apagado_nao_e_vaso(self):

        h = bloco(f=.25)
        pintar(h, .25, curva((-2, 10, 12), (38, 10, 13)), 3.4, 1420)
        pintar(h, .25, curva((-2, 26, 12), (38, 26, 13)), 1.3)
        _m, v, _sd = rodar(adquirir(h, .25, 25), np.zeros((36, 72, 72), bool))
        y = v["linhas"][:, 1] + MEIO[1]
        self.assertGreater((y > 22).sum(), 50)
        self.assertLess((y < 16).sum(), 10)

    def test_dura_nao_e_vaso(self):
        h = bloco(f=.25)
        h[:, 70:75] = 1600
        h[:, 64:70] = h[:, 75:81] = 500
        pintar(h, .25, curva((2, 30, 10), (34, 30, 12)), 2.0)
        _m, v, _sd = rodar(adquirir(h, .25, 25), np.zeros((36, 72, 72), bool))
        y = v["linhas"][:, 1] + MEIO[1]
        self.assertGreater((y > 28).sum(), 50)
        self.assertLess((y < 25).sum(), 10)

    def test_fora_do_encefalo_so_a_veia_da_superficie_e_o_seio(self):
        h = bloco(40, .5)
        h[:, :36] = 300
        h[:, :12] = 1500
        for y, d in ((3, 3.), (9.5, 2.), (17, 2.)):
            pintar(h, .5, curva((1, y, 12), (39, y, 12)), d)
        pintar(h, .5, curva((1, 15.5, 30), (39, 15.5, 30)), 6.0)
        enc = np.zeros((40, 80, 80), bool)
        enc[:, 37:] = True                
        m, _v, sd = rodar(adquirir(h, .5, 25), np.zeros(enc.shape, bool), enc)
        z = np.linspace(4, 36, 40)
        em = lambda y, x: float((ler(sd, m["g"], np.c_[z, np.full(40, y), np.full(40, x)]) <= .3).mean())
        self.assertEqual((em(3., 12.), em(9.5, 12.)), (0, 0))
        self.assertGreater(em(17., 12.), .95)
        self.assertGreater(em(15.5, 30.), .95)

    def test_a_veia_que_sai_do_cranio_para_perto_do_encefalo(self):
        h = bloco(40, .5)
        h[:, :28] = 300
        pintar(h, .5, curva((1, 11.5, 20), (39, 11.5, 20)), 5.0)
        pintar(h, .5, curva((20, 11, 20), (20, 0, 20)), 5.0)
        enc = np.zeros((40, 80, 80), bool)
        enc[:, 24:] = True
        m, v, sd = rodar(adquirir(h, .5, 25), np.zeros(enc.shape, bool), enc)
        y = (np.arange(sd.shape[1]) + .5) * m["g"].sp[1]
        self.assertTrue((sd[:, (y > 6) & (y < 8)] < 0).any())
        self.assertFalse((sd[:, y < 4] < 0).any())

    def test_couro_cabeludo_que_brilha_como_sangue_nao_e_vaso(self):

        h = bloco(40, .5)
        y, x = np.indices(h.shape[1:]) * .5
        osso = 14 - 2 - x * 3 / 40
        h[:, y < 14] = 300
        h[:, (y < osso) & (y > osso - 7)] = SANGUE
        pintar(h, .5, curva((1, 11.5, 34), (39, 11.5, 34)), 5.0)

        pintar(h, .5, curva((20, 11, 34), (20, 0, 34)), 5.0)
        enc = np.zeros((40, 80, 80), bool)
        enc[:, 28:] = True
        m, v, sd = rodar(adquirir(h, .5, 25), np.zeros(enc.shape, bool), enc)
        dentro = sd < 0
        y, x = ((np.arange(n) + .5) * s for n, s in zip(sd.shape[1:], m["g"].sp[1:]))
        pele = (y[:, None] < 14 - 2 - x[None] * 3 / 40 - .5) & (x[None] < 28)
        self.assertLess(float(dentro[:, pele].mean()), .01)
        z = np.r_[np.linspace(3, 14, 12), np.linspace(26, 37, 12)]
        self.assertGreater(float((ler(sd, m["g"], np.c_[z, np.full(24, 11.5), np.full(24, 34.)]) <= .3).mean()), .9)
        self.assertGreater(float(ler(sd, m["g"], [[20, 3., 34.]])[0]), 0)

    def test_vaso_que_passa_por_dentro_da_marca_da_rede_continua_vaso(self):

        centro, x = (18, 18, 18), 18 + 4 + 1.0
        for valor in (1300, 1800):
            h = bloco(f=.25)
            h[distancia_a(h, .25, centro) < 4] = valor
            pintar(h, .25, curva((2, x, 18), (34, x, 18)), 2.0)
            a, rede = adquirir(h, .25, 20), bola_na_serie((36, 72, 72), centro, 5)
            m, v, _sd = rodar(a, rede)
            self.assertEqual(1, v["info"]["passagens"], valor)
            passa = V.passagens(v)
            z = np.linspace(14.5, 21.5, 15)
            self.assertLess(float(ler(passa, v["grade"], np.c_[z, np.full(15, x), np.full(15, 18.)]).max()), .1)
            self.assertGreater(float(ler(passa, v["grade"], [centro])[0]), 2)

    def test_vasos_que_terminam_na_lesao_nao_a_atravessam(self):

        h = bloco(f=.25)
        pintar(h, .25, curva((2, 18, 18), (34, 18, 18)), 1.8)
        h[distancia_a(h, .25, (18, 18, 18)) < 3.5] = 1900
        _m, v, _sd = rodar(adquirir(h, .25, 20), bola_na_serie((36, 72, 72), (18, 18, 18), 4.3))
        z = v["linhas"][:, 0] + MEIO[0]
        self.assertGreater(min((z < 13).sum(), (z > 23).sum()), 10)
        self.assertIsNone(V.passagens(v))

    def test_lesao_que_a_rede_perdeu_com_vaso_ao_lado_nao_vira_vaso(self):
        h = bloco(f=.25)
        h[distancia_a(h, .25, (18, 18, 18)) < 3] = 1800
        pintar(h, .25, curva((2, 21.9, 18), (34, 21.9, 18)), 1.8)
        _m, v, sd = rodar(adquirir(h, .25, 20), np.zeros((36, 72, 72), bool))
        g = v["grade"]
        bola = np.argwhere(np.ones(g.forma, bool))
        bola = g.mm(bola[np.linalg.norm(g.mm(bola) + MEIO - 18, axis=1) < 2.7])
        self.assertLess(float((ler(sd, g, bola + MEIO) < 0).mean()), .1)
        self.assertEqual(1, len(v["conferir"]))
        self.assertLess(np.linalg.norm(np.array(v["conferir"][0]["centro_mm"]) + MEIO - 18), 1.5)
        self.assertAlmostEqual(v["conferir"][0]["diametro_mm"], 6, delta=1.5)
        z = np.r_[np.linspace(3, 11, 9), np.linspace(25, 33, 9)]
        self.assertGreater(float((ler(sd, g, np.c_[z, np.full(18, 21.9), np.full(18, 18.)]) <= .3).mean()), .9)

    def test_vaso_apagado_perto_da_lesao_aparece(self):

        def acha(com_lesao):
            h = bloco(f=.25)
            h[:] = 850
            h[distancia_a(h, .25, (18, 14, 18)) < 4] = 1250
            pintar(h, .25, curva((2, 21, 16), (34, 22, 18), 1.5), 1.0, 1750)
            rede = bola_na_serie((36, 72, 72), (18, 14, 18), 4.8) if com_lesao else np.zeros((36, 72, 72), bool)
            _m, v, sd = rodar(adquirir(h, .25, 25), rede)
            q = curva((8, 21.2, 16.4), (28, 21.8, 17.6), 1.2)
            return float((ler(sd, v["grade"], q) <= .5).mean())
        self.assertGreater(acha(True), .8)

    def test_caroco_que_ninguem_marcou_nao_vira_vaso(self):
        h = bloco(f=.5)
        h[distancia_a(h, .5, (18, 18, 12)) < 4] = 2000
        pintar(h, .5, curva((2, 28, 28), (34, 28, 28)), 2.0)
        _m, v, sd = rodar(adquirir(h, .5, 25), np.zeros((36, 72, 72), bool))
        self.assertGreater(float(ler(sd, v["grade"], [[18, 18, 12]])[0]), 0)
        self.assertEqual(v["info"]["carocos"], 1)

    def test_sem_vaso(self):
        a = adquirir(bloco(24), .5, 25)
        _m, v, sd = rodar(a, bola_na_serie(a.shape, (12, 12, 12), 3))
        self.assertEqual((len(v["linhas"]), bool((sd <= 0).any())), (0, False))
        self.assertIsNone(V.perto(v, sd))

    def test_distancia_e_calibre(self):
        h = bloco(f=.5)
        pintar(h, .5, curva((1, 18, 10), (35, 18, 10)), 4.0)
        h[distancia_a(h, .5, (18, 18, 22)) < 5] = 1700
        les = bola_na_serie((36, 72, 72), (18, 18, 22), 5)
        m, v, _sd = rodar(adquirir(h, .5, 25), les)
        p = V.perto(v, m["sd_les"])
        self.assertAlmostEqual(p["distancia_mm"], 5.0, delta=.6)
        self.assertAlmostEqual(p["calibre_mm"], 4.0, delta=.7)
        self.assertFalse(p["encosta"])

    def test_tubo_reto_de_qualquer_largura_tem_linha(self):
        for n in range(2, 11):
            for eixo in range(3):
                a = np.zeros((40, 20, 20), bool)
                a[:, 5:5 + n, 5:5 + n] = True
                a = np.moveaxis(a, 0, eixo)
                e = V._esqueleto(a, .5)
                self.assertGreater(len(np.unique(np.argwhere(e)[:, eixo])), 25, (n, eixo))

    def test_cubo(self):
        les = np.zeros((200, 300, 300), bool)
        les[90:100, 140:160, 140:160] = True
        self.assertEqual([s.stop - s.start for s in V.cubo(les, SP)], [60, 120, 120])
        les[60:110, 140:160, 100:200] = True
        self.assertEqual([s.stop - s.start for s in V.cubo(les, SP)], [90, 120, 180])
        borda = np.zeros((200, 300, 300), bool)
        borda[0:4, 0:4, 0:4] = True
        self.assertEqual([s.start for s in V.cubo(borda, SP)], [0, 0, 0])


class Brilho(unittest.TestCase):
    """Cabeça simples: encéfalo de duas substâncias, líquor, osso, ar e, nos oito cantos, vasos."""

    @classmethod
    def setUpClass(cls):
        cls.sp, n = (1.25,) * 3, 104
        r = np.sqrt(sum(((np.indices((n,) * 3, np.float32)[i] - n / 2) * 1.25 / f) ** 2 for i, f in enumerate((50, 60, 50))))
        h = np.zeros((n,) * 3, np.float32)
        h[r < 1.15] = 1300
        h[r < 1.1] = 60
        cls.enc = r < 1
        h[cls.enc] = 800
        h[r < .85] = 1000
        h[r < .2] = 350
        cls.seco = h.copy()
        for a in (-1, 1):
            for b in (-1, 1):
                h[(slice(52, 88) if a > 0 else slice(16, 52)), 52 + 16 * b - 1:52 + 16 * b + 1, 40:42] = 2100
                h[(slice(52, 88) if a > 0 else slice(16, 52)), 52 + 16 * b - 1:52 + 16 * b + 1, 62:64] = 2100
        cls.h = h
        cls.ruido = np.random.default_rng(3).normal(0, 25, h.shape).astype(np.float32)

    def confere(self, img):
        x, info = V.brilho(img, self.sp, self.enc)
        self.assertEqual(x.dtype, np.float32)
        c = np.indices(self.h.shape)[1]
        branca = (self.seco == 1000) & (self.h == 1000)
        for lado in (c < 35, c > 69):
            self.assertAlmostEqual(float(np.median(x[branca & lado])), 1000, delta=40)
        self.assertAlmostEqual(float(np.median(x[self.h == 2100])), 2100, delta=130)
        return info

    def test_vale_para_qualquer_aparelho(self):
        a = self.h + self.ruido
        self.confere(a)
        self.confere(np.rint(a * .31 + 70).astype(np.int16))
        self.confere(a * 1e-3)
        preenchida = a * .5 + 40
        preenchida[:, :, :6] = -2000
        self.confere(preenchida)

    def test_tolera_a_variacao_da_bobina(self):
        y = np.linspace(-1, 1, self.h.shape[1], dtype=np.float32)[None, :, None]
        info = self.confere((self.h + self.ruido) * (1 + .3 * y))
        self.assertGreater(info["bobina"][1] / info["bobina"][0], 1.25)

    def recusa(self, codigo, *a):
        with self.assertRaises(V.SemVasos) as e:
            V.brilho(*a)
        self.assertEqual(e.exception.codigo, codigo)

    def test_recusas(self):
        a = self.h + self.ruido
        self.recusa("corte_grosso", a, (2.0, 1.0, 1.0), self.enc)
        self.recusa("encefalo_vazio", a, self.sp, np.zeros(a.shape, bool))
        self.recusa("sem_contraste", self.seco + self.ruido, self.sp, self.enc)
        escuro = np.where(self.h == 2100, 200, self.h) + self.ruido
        self.recusa("sem_contraste", escuro, self.sp, self.enc)
        g = np.indices(a.shape)
        escuro[(g[0] - 40) ** 2 + (g[1] - 50) ** 2 + (g[2] - 50) ** 2 < 14 ** 2] = 2000
        self.recusa("sem_contraste", escuro, self.sp, self.enc)

    def test_lesoes_que_realcam_nao_passam_por_vasos(self):

        a = np.where(self.h == 2100, 1000, self.h)
        g, lesoes = np.indices(a.shape), np.zeros(a.shape, bool)
        for c in np.argwhere(np.ones((2, 2, 2))) * 30 + 37:
            d = np.sqrt(sum((g[k] - c[k]) ** 2 for k in range(3)))
            a[(d < 5) & (d > 3.4)] = 1900
            lesoes |= d < 5.6
        a = a + self.ruido
        V.escala(a, self.sp, self.enc)
        with self.assertRaises(V.SemVasos) as e:
            V.escala(a, self.sp, self.enc, lesoes)
        self.assertEqual("sem_contraste", e.exception.codigo)
        self.assertIsNotNone(e.exception.info)
        V.escala(self.h + self.ruido, self.sp, self.enc, lesoes)

    def test_encefalo_que_cobre_a_imagem_toda_e_recusado(self):
        self.recusa("encefalo_invalido", self.h + self.ruido, self.sp, np.ones(self.h.shape, bool))

    def test_o_recorte_e_igual_a_serie_inteira(self):
        a = self.h + self.ruido
        x, info = V.brilho(a, self.sp, self.enc)
        s = (slice(20, 60), slice(31, 80), slice(0, 50))
        self.assertLess(float(np.abs(V.aplicar(a, info, s) - x[s]).max()), .5)


if __name__ == "__main__":
    unittest.main()
