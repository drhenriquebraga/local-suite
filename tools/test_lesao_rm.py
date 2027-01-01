"""Borda da metástase na T1 com contraste: medida conhecida, vaso, sulco, vizinha, anel, contorno, máscara e a série inteira."""
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parents[1]
os.environ.setdefault("OMP_NUM_THREADS", "2")
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "modulos" / "NEURO_RT" / "code")]
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
import radai_lesao_rm as L
from radai_lung_vasos import reamostrar

FINO, PASSO = .25, .5


def malha(lado, n=None):
    n = n or int(lado / FINO)
    e = ((np.arange(n) + .5) * lado / n - lado / 2).astype(np.float32)
    return np.meshgrid(e, e, e, indexing="ij", sparse=True)


def esfera(lado, raio, centro=(0, 0, 0), n=None):
    return np.sqrt(sum((v - c) ** 2 for v, c in zip(malha(lado, n), centro))).astype(np.float32) - raio


def tubo(lado, raio, x0, n=None):
    z, y, x = malha(lado, n)
    return np.broadcast_to(np.sqrt((x - x0) ** 2 + y ** 2) - raio, (len(z),) * 3).astype(np.float32)


def aquisicao(brilho, borrao=1.2, ruido=30.0, semente=3):
    """O que o aparelho entrega: borrão, voxel de 1 mm, ruído e a reamostragem cúbica para 0,5 mm."""
    a = ndi.gaussian_filter(brilho, borrao / 2.3548 / FINO)
    a = .5 * (a[1::4, 1::4, 1::4] + a[2::4, 2::4, 2::4])
    a = a + np.random.default_rng(semente).normal(0, ruido, a.shape).astype(np.float32)
    return reamostrar(a, tuple(2 * n for n in a.shape), cubica=True)


def pintar(fundo, *pecas):
    for sd, valor in pecas:
        f = np.clip(.5 - sd / FINO, 0, 1)
        fundo = fundo * (1 - f) + valor * f
    return fundo.astype(np.float32)


def volume(sd):
    return L._volume(sd, np.full(3, PASSO))


def distancia(sd, verdade):
    v = L._vertices(sd, np.full(3, PASSO)) / PASSO
    return np.abs(ndi.map_coordinates(verdade, v.T, order=1))


def cheio(lado, valor=1000.0):
    return np.full((int(lado / FINO),) * 3, valor, np.float32)


class Tamanho(unittest.TestCase):
    def test_esfera_de_10_mm_chega_ao_mesmo_lugar_dos_tres_comecos(self):
        h, v = aquisicao(pintar(cheio(24), (esfera(24, 5), 1900))), esfera(24, 5, n=48)
        for desvio in (-1.0, 0.0, 1.0):
            b = L.refinar(h, v - desvio, PASSO, ruido=30)
            self.assertEqual("refinada", b["situacao"])
            self.assertLess(distancia(b["sd"], v).mean(), .15)
            self.assertAlmostEqual(volume(b["sd"]) / 523.6, 1.0, delta=.06)

    def test_lesao_pequena_recupera_o_tamanho_que_o_borrao_tirou(self):
        v, erro = esfera(20, 2, n=40), {}
        h = aquisicao(pintar(cheio(20), (esfera(20, 2), 1900)), ruido=20)
        erro["com"] = volume(L.refinar(h, v, PASSO, ruido=20)["sd"]) / 33.5 - 1
        with patch.object(L, "encolhe", lambda *a: 0.0):
            erro["sem"] = volume(L.refinar(h, v, PASSO, ruido=20)["sd"]) / 33.5 - 1
        self.assertLess(abs(erro["com"]), .15)
        self.assertLess(erro["sem"], -.12)

    def test_medidas_do_elipsoide(self):
        z, y, x = malha(30, 60)
        k = np.sqrt((z / 5) ** 2 + (y / 9) ** 2 + (x / 6) ** 2)
        sd = (k * (k - 1) / np.maximum(np.sqrt((z / 25) ** 2 + (y / 81) ** 2 + (x / 36) ** 2), 1e-6)).astype(np.float32)
        m = L.medidas(sd, PASSO)
        self.assertAlmostEqual(18, m["longo_mm"], delta=.3)
        self.assertAlmostEqual(12, m["curto_mm"], delta=.3)
        self.assertAlmostEqual(18, m["longo_3d_mm"], delta=.3)
        self.assertAlmostEqual(4 / 3 * np.pi * 5 * 9 * 6 / 1000, m["volume_ml"], delta=.03)


class Vizinhanca(unittest.TestCase):
    def test_nao_pula_o_sulco_para_o_cortex_do_outro_lado(self):
        fundo = cheio(24)
        x = np.broadcast_to(malha(24)[2], fundo.shape)
        fundo[(x > 4.2) & (x < 5.6)] = 200
        fundo[(x >= 5.6)] = 950
        h, v = aquisicao(pintar(fundo, (esfera(24, 4), 1400)), ruido=20), esfera(24, 4, n=48)
        b = L.refinar(h, v - 1.0, PASSO, ruido=30)
        self.assertEqual("refinada", b["situacao"])
        self.assertLess(distancia(b["sd"], v).max(), .8)

    def test_corta_no_vaso_encostado_e_marca_o_trecho(self):
        h = aquisicao(pintar(cheio(24), (tubo(24, 1.2, -5.2), 2300), (esfera(24, 4), 1800)))
        v, vaso = esfera(24, 4, n=48), tubo(24, 1.2, -5.2, n=48)
        b = L.refinar(h, v - 1.0, PASSO, vaso, ruido=30)
        self.assertEqual("refinada", b["situacao"])
        self.assertFalse(((b["sd"] < 0) & (vaso < -.3)).any())
        self.assertLess(np.percentile(distancia(b["sd"], v), 95), .8)
        self.assertAlmostEqual(volume(b["sd"]) / 268.1, 1.0, delta=.12)
        self.assertGreater(b["por_que"]["vaso"], .02)
        self.assertLess(np.median(b["onde"][:, 2]), 12 - 2.5)

    def test_vaso_que_passa_dentro_da_marca_da_rede_sai_da_lesao(self):

        h = aquisicao(pintar(cheio(24), (tubo(24, 1.0, -5.0), 2200), (esfera(24, 4), 1300)), ruido=20)
        v, vaso = esfera(24, 4, n=48), tubo(24, 1.0, -5.0, n=48)
        so = lambda b: float(((b["sd"] < 0) & (vaso < -.3)).sum()) / float(((v - 1.5 < 0) & (vaso < -.3)).sum())
        com = L.refinar(h, v - 1.5, PASSO, ruido=20, passagem=vaso)
        self.assertEqual("refinada", com["situacao"])
        self.assertEqual(0, so(com))
        self.assertGreater(so(L.refinar(h, v - 1.5, PASSO, ruido=20)), .3)
        self.assertAlmostEqual(volume(com["sd"]) / 268.1, 1.0, delta=.15)

    def test_o_centro_escuro_volta_ate_o_vaso_que_saiu(self):

        lesao, vaso = esfera(28, 4, n=56), tubo(28, 1.4, -3.6, n=56)
        aberta, cheia = np.maximum(lesao, 1.5 - vaso), np.maximum(lesao, .1 - vaso)
        b = L._fechar_no_vaso(aberta, vaso, lesao - .8, np.full(3, PASSO))
        falta = (lesao < -.5) & (vaso > .5)
        self.assertLess(float((aberta < 0)[falta].mean()), .9)
        self.assertGreater(float((b < 0)[falta].mean()), .97)
        self.assertFalse(((b < 0) & (vaso < 0)).any())
        self.assertLess(volume(b) / float(((lesao < 0) & (vaso > 0)).sum() * PASSO ** 3), 1.1)
        np.testing.assert_array_equal(cheia, L._fechar_no_vaso(cheia, vaso, lesao - .8, np.full(3, PASSO)))

    def test_duas_lesoes_vizinhas_nao_se_tomam(self):
        e1, e2 = esfera(28, 4, (0, 0, -3.4)), esfera(28, 4, (0, 0, 3.4))
        h = aquisicao(pintar(cheio(28), (np.minimum(e1, e2), 1900)))
        a, c = (esfera(28, 4, (0, 0, s), n=56) for s in (-3.4, 3.4))
        ba, bc = L.refinar(h, a - .4, PASSO, outras=c - .4, ruido=30), L.refinar(h, c - .4, PASSO, outras=a - .4, ruido=30)
        self.assertFalse(((ba["sd"] < 0) & (bc["sd"] < 0)).any())
        for b, v in ((ba, a), (bc, c)):
            self.assertEqual("refinada", b["situacao"])
            self.assertAlmostEqual(volume(b["sd"]) / 268.1, .95, delta=.12)

    def test_lesao_na_borda_da_imagem(self):
        h, v = aquisicao(pintar(cheio(24), (esfera(24, 5), 1900))), esfera(24, 5, n=48)
        b = L.refinar(h[:, :, 22:], v[:, :, 22:] - .5, PASSO, ruido=30)
        self.assertEqual("refinada", b["situacao"])
        d = distancia(b["sd"], v[:, :, 22:])
        self.assertLess(np.percentile(d[L._vertices(b["sd"], np.full(3, PASSO))[:, 2] > 1.0], 95), .5)


class NuncaSome(unittest.TestCase):
    def test_realce_fraco_mantem_a_borda_da_rede(self):
        h, v = aquisicao(pintar(cheio(20), (esfera(20, 3), 1030))), esfera(20, 3, n=40)
        b = L.refinar(h, v, PASSO, ruido=30)
        self.assertEqual(("mantida", "realce_fraco"), (b["situacao"], b["motivo"]))
        np.testing.assert_array_equal(b["sd"], b["rede"])

    def test_um_pedaco_sem_furo(self):
        h = aquisicao(pintar(cheio(28), (esfera(28, 7), 1700), (esfera(28, 5), 500)))
        b = L.refinar(h, esfera(28, 7, n=56) - .5, PASSO, ruido=30)
        m = b["sd"] < 0
        self.assertEqual(1, ndi.label(m)[1])
        self.assertTrue(np.array_equal(m, ndi.binary_fill_holes(m)))
        self.assertAlmostEqual(volume(b["sd"]) / 1436.8, 1.0, delta=.1)

    def test_rede_que_marcou_so_um_lado_do_anel_recebe_o_centro(self):
        h = aquisicao(pintar(cheio(28), (esfera(28, 7), 1700), (esfera(28, 5), 500)))
        v = esfera(28, 7, n=56)
        meia_lua = v.copy()
        meia_lua[np.broadcast_to(malha(28, 56)[2], v.shape) > -3.0] = 9
        b = L.refinar(h, (meia_lua < 0) & (v > -2.5), PASSO, ruido=30)
        self.assertEqual("refinada", b["situacao"])
        self.assertGreater(b["medido"]["completou"], .5)
        self.assertAlmostEqual(volume(b["sd"]) / 1436.8, 1.0, delta=.1)

    def test_parte_que_realca_menos_continua_na_lesao(self):

        fundo, x = cheio(24, 900), np.broadcast_to(malha(24)[2], (96,) * 3)
        tumor = np.where(x > 0, 1700, 1180).astype(np.float32)
        h, v = aquisicao(pintar(fundo, (esfera(24, 4), tumor)), ruido=20), esfera(24, 4, n=48)
        b = L.refinar(h, v - 1.0, PASSO, ruido=20)
        self.assertEqual("refinada", b["situacao"])
        self.assertAlmostEqual(volume(b["sd"]) / 268.1, 1.0, delta=.15)

    def test_centro_escuro_aberto_nao_vira_dobra(self):

        v = esfera(24, 4.5, n=48)
        z = np.broadcast_to(malha(24, 48)[0], v.shape)
        dobra = np.maximum(v, -np.minimum(esfera(24, 1.3, n=48), np.where(z > 0, tubo(24, 1.3, 0, n=48), 9)))
        self.assertGreater(dobra[24, 24, 24], 0)
        c = dict(sp=np.full(3, PASSO), fora=2.0, dentro=3.0, divisa=np.full_like(v, -9), vasos=np.full_like(v, 9))
        m = L._Malha(dobra, c["sp"])
        novo, _ = L._mover(c, m, dobra, np.zeros(len(m.v)), v, da_malha=False)
        self.assertTrue((novo[v < -2.5] < 0).all())

    def test_anel_de_casca_fina_nao_engorda(self):
        h = aquisicao(pintar(cheio(24), (esfera(24, 5), 1700), (esfera(24, 3.5), 550)), ruido=20)
        v = esfera(24, 5, n=48)
        self.assertAlmostEqual(volume(L.refinar(h, v, PASSO, ruido=20)["sd"]) / 523.6, 1.0, delta=.08)

    def test_nao_passa_do_limite_para_fora(self):
        h, v = aquisicao(pintar(cheio(28), (esfera(28, 8), 1900))), esfera(28, 8, n=56)
        torta = esfera(28, 7.2, (0, 0, 1.8), n=56)
        b = L.refinar(h, torta, PASSO, ruido=30)
        self.assertEqual("refinada", b["situacao"])
        self.assertLess(torta[b["sd"] < 0].max(), 2.05)
        self.assertGreater(b["por_que"]["limite"], .03)
        b = L.refinar(h, v + 3.0, PASSO, ruido=30)
        self.assertEqual(("mantida", "passou_do_limite"), (b["situacao"], b["motivo"]))

    def test_tira_o_furo_e_o_pedaco_solto(self):
        sd = np.minimum(np.maximum(esfera(24, 5, n=48), -esfera(24, 2, n=48)), esfera(24, 1.5, (0, 0, 9), n=48))
        limpo, perdido = L._uma_peca(sd)
        self.assertEqual(1, ndi.label(limpo < 0)[1])
        self.assertTrue((limpo[esfera(24, 4, n=48) < 0] < 0).all())
        self.assertGreater(perdido, .01)

    def test_a_peca_que_se_solta_e_devolvida(self):

        a, b = esfera(28, 3, (0, 0, -4)), esfera(28, 3, (0, 0, 4))
        h = aquisicao(pintar(cheio(28), (np.minimum(a, b), 1800)), ruido=20)
        a, b = (esfera(28, 3, (0, 0, x), n=56) for x in (-4, 4))
        r = L.refinar(h, np.minimum(a, b) < 1.2, PASSO, ruido=20)
        self.assertEqual(1, len(r["soltas"]))
        juntas = (r["sd"] < 0) | r["soltas"][0]
        for x in (a, b):
            self.assertGreater(juntas[x < -.5].mean(), .95)
        self.assertEqual([], L.refinar(h, a < 1.0, PASSO, ruido=20)["soltas"])

    def test_mascara_vazia_e_erro_claro(self):
        with self.assertRaises(ValueError):
            L.refinar(cheio(6), np.zeros((24,) * 3, bool), PASSO)


class Contorno(unittest.TestCase):
    def setUp(self):
        z, y, x = malha(24, 48)
        self.sd = np.minimum(esfera(24, 4, n=48), esfera(24, 2.5, (1.5, 3.1, 3.3), n=48))
        self.borda = dict(sd=self.sd, rede=self.sd, passo=np.full(3, PASSO))

    def grade(self, forma, sp0):
        return SimpleNamespace(forma0=forma, sp0=np.array(sp0), forma=(48,) * 3, sp=np.full(3, PASSO))

    def test_mascara_e_contorno_batem_na_conferencia_do_neuro_rt(self):
        from neuro_rt.export import mask_matches_contours
        from radai_rt import PlanoDaImagem
        from pydicom.dataset import Dataset
        for forma, sp0 in (((24, 48, 48), (1, .5, .5)), ((24, 24, 24), (1, 1, 1)), ((12, 40, 40), (2, .6, .6))):
            pacote, mascara = L.contornos(self.borda, self.grade(forma, sp0))
            a = np.deg2rad(9)
            planos, itens = {}, []
            for z in range(forma[0]):
                im = Dataset()
                im.ImagePositionPatient = [-31.7, 12.3 - z * sp0[0] * np.sin(a), 5.1 + z * sp0[0] * np.cos(a)]
                im.ImageOrientationPatient = [1, 0, 0, 0, float(np.cos(a)), float(np.sin(a))]
                im.PixelSpacing = [sp0[1], sp0[2]]
                planos["1.2.%d" % z] = (z, PlanoDaImagem(im), "1.3", forma[1:])
            for z, xy, area in L.desempacotar(pacote):
                self.assertGreater(area, 0)
                c, r = Dataset(), Dataset()
                r.ReferencedSOPInstanceUID, r.ReferencedSOPClassUID = "1.2.%d" % z, "1.3"
                c.ContourImageSequence, c.ContourGeometricType = [r], "CLOSED_PLANAR"
                c.NumberOfContourPoints = len(xy)
                c.ContourData = ["%.3f" % v for v in planos["1.2.%d" % z][1].paciente(xy).ravel()]
                itens.append(c)
            roi = Dataset()
            roi.ContourSequence = itens
            self.assertTrue(mask_matches_contours(roi, mascara, planos))
            troca = mascara.copy()
            troca[tuple(np.argwhere(mascara)[0])] = False
            self.assertFalse(mask_matches_contours(roi, troca, planos))
            self.assertAlmostEqual(mascara.sum() * np.prod(sp0) / volume(self.sd), 1, delta=.08)

    def test_centro_de_pixel_em_cima_da_borda(self):
        from radai_rt import centros_no_poligono
        z, y, x = malha(24, 48)
        caixa = (np.maximum(np.maximum(np.abs(x), np.abs(y)), np.abs(z)) - 3.75).astype(np.float32)
        pacote, mascara = L.contornos(dict(self.borda, sd=caixa), self.grade((48, 48, 48), (.5, .5, .5)))
        for desvio in (-.004, .004):
            relida = np.zeros_like(mascara)
            for z, xy, _ in L.desempacotar(pacote):
                relida[z] |= centros_no_poligono(xy + desvio, 0, 47, 0, 47)
            np.testing.assert_array_equal(mascara, relida)

    def test_canto_do_recorte_leva_ao_indice_da_serie(self):
        g = self.grade((24, 48, 48), (1, .5, .5))
        a, _ = L.contornos(self.borda, g)
        b, _ = L.contornos(self.borda, g, canto=(10, 20, 30))
        np.testing.assert_array_equal(a["z"] + 10, b["z"])
        np.testing.assert_allclose(a["xy"] + [30, 20], b["xy"])

    def test_borda_menor_que_um_pixel_cai_na_da_rede(self):
        nada = np.full_like(self.sd, 5.0)
        _, mascara = L.contornos(dict(self.borda, sd=nada), self.grade((24, 48, 48), (1, .5, .5)))
        self.assertTrue(mascara.any())


class Furos(unittest.TestCase):
    def test_o_anel_simplificado_aguenta_o_arredondamento(self):
        """Um centro de pixel a milésimos da linha trocaria de lado quando o contorno é gravado com três casas."""
        from radai_rt import centros_no_poligono
        dentro = np.zeros((20, 20), bool)
        dentro[5:12, 5:12] = True
        anel = lambda x: np.array([[4.5, 4.5], [x, 4.5], [x, 11.5], [4.5, 11.5]])
        self.assertTrue(L._mesmos_centros(anel(11.5), dentro, (.5, .5)))
        self.assertTrue(L._mesmos_centros(anel(11.01), dentro, (.5, .5)))
        self.assertFalse(L._mesmos_centros(anel(11.001), dentro, (.5, .5)))
        self.assertFalse(L._mesmos_centros(anel(12.5), dentro, (.5, .5)))
        self.assertFalse(L._mesmos_centros(anel(10.5), dentro, (.5, .5)))

        f = ndi.gaussian_filter(np.random.default_rng(1).normal(size=[80 * L._sub(q) + 1 for q in (.55, .65)]), 4)
        aneis, m = L._aneis(np.clip(f / f.std() + .6, -2, 2).astype(np.float32), (.55, .65), (0, 0), furos=True, curva_mm=.03)
        sp, origem, soma = np.array([.65, .55]), np.array([-117.3, -88.1]), np.zeros_like(m)
        for xy, _ in L._ligar_furos(aneis):
            soma |= centros_no_poligono((np.round(xy * sp + origem, 3) - origem) / sp, 0, 79, 0, 79)
        np.testing.assert_array_equal(m, soma)

    def test_anel_com_furos_e_ilha_soma_a_mascara(self):
        n, sp = L._sub(.5), (.5, .5)
        y, x = np.meshgrid(*[L._nos(0, 60, .5)] * 2, indexing="ij")
        c = lambda a, b, r: np.hypot(y - a, x - b) - r
        f = np.maximum(np.maximum(c(15, 15, 11), -c(12, 11, 4)), -c(20, 20, 2.5))
        f = np.minimum(np.minimum(f, c(12, 11, 1.5)), c(27, 4, 2)).astype(np.float32)
        aneis, m = L._aneis(f, sp, (0, 0), furos=True)
        self.assertEqual(2, sum(a < 0 for _, a in aneis))
        ligados = L._ligar_furos(aneis)
        self.assertEqual(3, len(ligados))
        self.assertTrue(all(a > 0 for _, a in ligados))
        self.assertAlmostEqual(sum(a for _, a in aneis), sum(a for _, a in ligados))
        np.testing.assert_array_equal(m, refazer(L.empacotar([(0, xy, a) for xy, a in ligados]), (1, 60, 60))[0])


class Cabeca:
    """Cérebro de brinquedo em mm do paciente (x para a esquerda, y para trás, z para cima), visto por uma série oblíqua.

    A série tem corte de 1 mm invertido (o primeiro é o mais alto) e pixel de 0,55 x 0,65 mm.
    """
    SP = np.array([1.0, .55, .65])
    LADO, F, RAIO = 104.0, .5, 43.0

    LESOES = dict(anel=((-17., -6., 14.), 6.0, 3.8), colada=((17., 8., -3.), 4.0, 0), pequena=((-14., 10., -20.), 2.0, 0))

    @classmethod
    def eixos(cls):
        """Direção LPS de cada eixo da série, uma por linha, na ordem [z, y, x]."""
        a, b = np.deg2rad(14), np.deg2rad(8)
        x = np.array([np.cos(b), 0, -np.sin(b)])
        y = np.array([np.sin(a) * np.sin(b), np.cos(a), np.sin(a) * np.cos(b)])
        return np.stack([-np.cross(x, y), y, x])

    def __init__(self):
        n = int(self.LADO / self.F)
        e = ((np.arange(n) + .5) * self.F - self.LADO / 2).astype(np.float32)
        malha_ = np.meshgrid(e, e, e, indexing="ij", sparse=True)
        d = self.eixos().astype(np.float32)
        self.p = [sum(malha_[k] * d[k, c] for k in range(3)) for c in range(3)]
        h = np.full((n,) * 3, 60, np.float32)
        r = np.sqrt(sum(v ** 2 for v in self.p))
        self.encefalo = r < self.RAIO
        h[self.encefalo] = 1000

        c = self.LESOES["colada"][0]
        lado = c[0] - 4.0 - 1.1
        self.vasos = [(self.curva((-38, -14, -4), (38, -14, 4), 5), 3.0), (self.curva((lado, -15, -4), (lado, 30, -2), 0), 2.2),
                      (self.curva((-12, -13, -1), (-28, 14, 24), 3), 2.0), (self.curva((-30, 22, -14), (30, 24, -10), 3), 2.0)]

        t = np.linspace(0, 2 * np.pi, 200)[:, None]
        self.vasos.append((np.array([-26., -2., -20.]) + 3 * (np.cos(t) * self.eixos()[2] + np.sin(t) * self.eixos()[1]), 2.0))
        for linha, diam in self.vasos:
            self.pintar(h, linha, diam, 2200)
        for centro, raio, escuro in self.LESOES.values():
            s = np.sqrt(sum((v - q) ** 2 for v, q in zip(self.p, centro)))
            for sd, valor in ((s - raio, 1750), (s - escuro, 600)):
                f = np.clip(.5 - sd / self.F, 0, 1)
                h = h * (1 - f) + valor * f
        a = ndi.gaussian_filter(h, 1.2 / 2.3548 / self.F)
        self.forma = tuple(int(self.LADO / s) for s in self.SP)

        self.canto = (.5 * self.SP - self.LADO / 2) @ self.eixos()
        # GUARDA: a leitura linear entre voxels já de 0,5 mm; reamostrar por forma deslocaria a grade, que não fecha em 104 mm.
        q = np.meshgrid(*[((np.arange(m) + .5) * s) / self.F - .5 for m, s in zip(self.forma, self.SP)], indexing="ij", sparse=True)
        ler_ = lambda v, o: ndi.map_coordinates(v, np.stack(np.broadcast_arrays(*q)).reshape(3, -1), order=o, mode="nearest").reshape(self.forma)
        self.img = (ler_(a, 1) + np.random.default_rng(5).normal(0, 25, self.forma)).astype(np.float32)
        self.encefalo = ler_(self.encefalo.astype(np.uint8), 0) > 0
        del h, a

        self.rede = np.zeros(self.forma, bool)
        for centro, raio, _ in self.LESOES.values():
            self.rede |= self.distancia(centro) < raio + .8

    @staticmethod
    def curva(a, b, arco, n=400):
        a, b, t = np.array(a, float), np.array(b, float), np.linspace(0, 1, n)[:, None]
        return a + (b - a) * t + np.array([0, 0, arco]) * np.sin(np.pi * t)

    def pintar(self, h, linha, diam, valor):
        q = (linha @ self.eixos().T + self.LADO / 2) / self.F - .5
        lo = np.maximum(0, np.floor(q.min(0) - 5).astype(int))
        hi = np.minimum(h.shape, np.ceil(q.max(0) + 6).astype(int))
        m = np.ones(hi - lo, bool)
        i = np.round(q).astype(int)
        m[tuple((i[((i >= 0) & (i < h.shape)).all(1)] - lo).T)] = False
        d, onde = ndi.distance_transform_edt(m, return_indices=True)
        perto = np.argwhere(d < 6)
        d = cKDTree(q).query(perto + lo)[0] * self.F - diam / 2
        f = np.clip(.5 - d / self.F, 0, 1).astype(np.float32)
        v = (h[tuple(slice(a, b) for a, b in zip(lo, hi))], tuple(perto.T))
        v[0][v[1]] = v[0][v[1]] * (1 - f) + valor * f

    def paciente(self, indices):
        return np.asarray(indices, float) * self.SP @ self.eixos() + self.canto

    def indice(self, mm):
        return (np.asarray(mm, float) - self.canto) @ self.eixos().T / self.SP

    def distancia(self, centro):
        c = self.indice(centro)
        g = np.ogrid[tuple(slice(0, n) for n in self.forma)]
        return np.sqrt(sum(((v - q) * s) ** 2 for v, q, s in zip(g, c, self.SP)))


def refazer(pacote, forma):
    """A máscara que os anéis contêm, somados como o NEURO RT soma: um furo solto a encheria."""
    from radai_rt import centros_no_poligono
    m = np.zeros(forma, bool)
    for z, xy, _ in L.desempacotar(pacote):
        m[z] |= centros_no_poligono(np.round(xy, 3), 0, forma[2] - 1, 0, forma[1] - 1)
    return m


class Ponta(unittest.TestCase):
    """Da série oblíqua, com corte invertido e pixel desigual, até os contornos."""

    @classmethod
    def setUpClass(cls):
        cls.c = Cabeca()
        cls.passos = []

        with patch.object(L.vasos_rm, "LADO_MM", 44.0), patch.object(L.vasos_rm, "EM_VOLTA_MM", 14.0), patch.object(L, "GRUPO_MAX_ML", 200.0):
            cls.p = L.refinar_na_serie(cls.c.img, cls.c.SP, cls.c.rede, cls.c.encefalo, orientacao=cls.c.eixos(),
                                       avisar=lambda feitas, total: cls.passos.append((feitas, total)))
        cls.nomes = ("anel", "colada", "pequena")

    def test_cada_lesao_no_lugar_e_do_tamanho_certo(self):
        self.assertEqual([], self.p["falhas"])
        self.assertEqual("feitos", self.p["vasos"])
        self.assertEqual([1, 2, 3], [d["numero"] for d in self.p["lesoes"]])
        self.assertEqual((3, 3), self.passos[-1])
        self.assertEqual(3, len(self.passos))
        for d, r, nome, folga in zip(self.p["lesoes"], self.p["recortes"], self.nomes, (.08, .12, .2)):
            centro, raio, _ = self.c.LESOES[nome]
            self.assertEqual("refinada", d["situacao"], nome)
            np.testing.assert_allclose(self.c.paciente(np.array(d["centro_mm"]) / self.c.SP), centro, atol=.35)
            self.assertAlmostEqual(d["volume_ml"] / (4 / 3 * np.pi * raio ** 3 / 1000), 1, delta=folga, msg=nome)
            self.assertAlmostEqual(d["longo_mm"], 2 * raio, delta=.6)
            self.assertEqual("axial", d["plano"])

            v = L._vertices(r["lesao"] * np.float32(r["quantum_mm"]), np.array(r["passo_mm"])) + r["canto_mm"]
            v = self.c.paciente(v / self.c.SP) - centro
            self.assertLess(np.linalg.norm((v.min(0) + v.max(0)) / 2), .3, nome)
            v = np.linalg.norm(v, axis=1) - raio
            self.assertLess(abs(float(v.mean())), .2, nome)
            self.assertLess(float(np.percentile(np.abs(v), 90)), .5, nome)

    def test_a_imagem_do_recorte_esta_no_lugar_da_lesao(self):
        for r, nome in zip(self.p["recortes"], self.nomes):
            sd, img = r["lesao"] * r["quantum_mm"], r["imagem"].astype(np.float32)
            casca, fora = (sd < -.25) & (sd > -1.2), (sd > .6) & (sd < 1.5) & (r["vaso"] > 50)
            nota = lambda d: float(np.roll(img, d, (0, 1, 2))[casca].mean() - np.roll(img, d, (0, 1, 2))[fora].mean())
            certa = nota((0, 0, 0))
            for d in np.r_[np.eye(3, dtype=int), -np.eye(3, dtype=int)] * 2:
                self.assertGreater(certa, nota(tuple(d)), (nome, d))

    def test_os_aneis_e_a_mascara_dizem_o_mesmo(self):
        from neuro_rt.export import mask_matches_contours
        from radai_rt import PlanoDaImagem
        from pydicom.dataset import Dataset
        eixos, planos = self.c.eixos(), {}
        for z in range(self.c.forma[0]):
            im = Dataset()
            im.ImagePositionPatient = [float(v) for v in self.c.paciente((z, 0, 0))]
            im.ImageOrientationPatient = [float(v) for v in np.r_[eixos[2], eixos[1]]]
            im.PixelSpacing = [float(self.c.SP[1]), float(self.c.SP[2])]
            planos["1.2.%d" % z] = (z, PlanoDaImagem(im), "1.3", self.c.forma[1:])
        vaso = self.p["estruturas"]["BrainVessels"]["mascara"]
        self.assertTrue(any((ndi.binary_fill_holes(q) != q).any() for q in vaso))
        for nome, e in self.p["estruturas"].items():
            np.testing.assert_array_equal(refazer(e["aneis"], self.c.forma), e["mascara"])
            self.assertTrue((e["aneis"]["area"] > 0).all())
            fora, itens = [], []
            for z, xy, _ in L.desempacotar(e["aneis"]):
                c, r = Dataset(), Dataset()
                r.ReferencedSOPInstanceUID, r.ReferencedSOPClassUID = "1.2.%d" % z, "1.3"
                c.ContourImageSequence, c.ContourGeometricType, c.NumberOfContourPoints = [r], "CLOSED_PLANAR", len(xy)
                mm = planos["1.2.%d" % z][1].paciente(xy)
                c.ContourData = ["%.3f" % v for v in mm.ravel()]
                itens.append(c)
                fora.append(np.min([np.linalg.norm(mm - q[0], axis=1) - q[1] for q in self.c.LESOES.values()], 0))
            roi = Dataset()
            roi.ContourSequence = itens
            self.assertTrue(mask_matches_contours(roi, e["mascara"], planos), nome)
            if nome == "Metastasis":
                self.assertLess(np.abs(np.concatenate(fora)).mean(), .25)

    def test_vaso_nao_entra_na_lesao_e_chega_ate_ela(self):
        les, vas = (self.p["estruturas"][k]["mascara"] for k in ("Metastasis", "BrainVessels"))
        self.assertFalse((les & vas).any())
        for r in self.p["recortes"]:
            self.assertFalse(((r["lesao"] < 0) & (r["vaso"] < 0)).any())
        d = {n: x["vaso"] for n, x in zip(self.nomes, self.p["lesoes"])}
        self.assertTrue(d["colada"]["encosta"])
        self.assertIn("encosta_em_estrutura_que_realca", self.p["lesoes"][1]["avisos"])
        self.assertFalse(d["pequena"]["encosta"])
        centro, raio, _ = self.c.LESOES["pequena"]
        livre = min(np.linalg.norm(linha - centro, axis=1).min() - diam / 2 for linha, diam in self.c.vasos) - raio
        self.assertAlmostEqual(livre, d["pequena"]["distancia_mm"], delta=.7)

        r = self.p["recortes"][1]
        rente = (r["lesao"] >= 0) & (r["lesao"] * r["quantum_mm"] < .5)
        self.assertGreater((rente & (r["vaso"] < 0)).sum(), 8)

    def test_cubos_que_se_cruzam_nao_duplicam_nem_apagam_vaso(self):
        vas = self.p["estruturas"]["BrainVessels"]["mascara"]
        caixas = [[int(round(c / s)) for c, s in zip(r["canto_mm"], self.c.SP)] + [int(n * p / s) for n, p, s in zip(
            r["imagem"].shape, r["passo_mm"], self.c.SP)] for r in self.p["recortes"]]
        quantos = np.zeros(self.c.forma, np.uint8)
        for z, y, x, a, b, c in caixas:
            quantos[max(z, 0) + 1:z + a - 1, max(y, 0) + 1:y + b - 1, max(x, 0) + 1:x + c - 1] += 1
        self.assertGreater((quantos > 1).sum(), 1000)
        dois = 0
        for linha, diam in self.c.vasos:
            q = np.round(self.c.indice(linha)).astype(int)
            fora_da_lesao = np.min([np.linalg.norm(linha - c, axis=1) - r for c, r, _ in self.c.LESOES.values()], 0) > 1
            k = fora_da_lesao & (np.linalg.norm(linha, axis=1) < self.c.RAIO - 3)
            n = quantos[tuple(q.T)]
            self.assertGreater(vas[tuple(q[k & (n > 0)].T)].mean(), .9)
            if (k & (n > 1)).sum() > 20:
                dois += 1
                self.assertGreater(vas[tuple(q[k & (n > 1)].T)].mean(), .9)
        self.assertGreater(dois, 0)

        perto, real = np.zeros(self.c.forma, bool), np.zeros(self.c.forma, bool)
        alvo = np.argwhere(quantos > 1)
        mm = self.c.paciente(alvo)
        for linha, diam in self.c.vasos:
            d = cKDTree(linha).query(mm)[0]
            perto[tuple(alvo[d < diam / 2 + 1.5].T)] = True
            real[tuple(alvo[d < diam / 2].T)] = True
        self.assertAlmostEqual((vas & perto).sum() / real.sum(), 1.0, delta=.35)
        self.assertLess((vas & (quantos > 1) & ~perto).sum(), .15 * real.sum())


class Falhas(unittest.TestCase):
    """O que sai quando uma parte do cálculo não dá certo. Cubo pequeno, voxel de 1 mm."""
    N = 44

    def setUp(self):
        n = self.N
        g = np.indices((n,) * 3).astype(np.float32)
        d = lambda *c: np.sqrt(sum((v - q) ** 2 for v, q in zip(g, c)))
        h = np.full((n,) * 3, 1000, np.float32)
        for z, y in ((10, 10), (10, 34), (34, 10), (34, 34)):
            h[np.hypot(g[0] - z, g[1] - y) < 1.5] = 2300
        self.rede = np.zeros((n,) * 3, bool)
        for c, r in (((30, 22, 14), 4), ((14, 22, 30), 4)):
            h[d(*c) < r] = 1800
            self.rede |= d(*c) < r + .7
        self.enc = np.zeros((n,) * 3, bool)
        self.enc[2:-2, 2:-2, 2:-2] = True
        h[~self.enc] = 40
        self.img = (ndi.gaussian_filter(h, .5) + np.random.default_rng(1).normal(0, 20, h.shape)).astype(np.float32)

    def rodar(self, rede=None, sp=(1, 1, 1), **k):
        return L.refinar_na_serie(self.img, sp, self.rede if rede is None else rede, k.pop("encefalo", self.enc), **k)

    def conferir(self, p):
        for e in p["estruturas"].values():
            if e:
                np.testing.assert_array_equal(refazer(e["aneis"], self.img.shape), e["mascara"])

    def test_marca_da_rede_que_junta_duas_lesoes_sai_como_duas(self):
        g = np.indices((self.N,) * 3).astype(np.float32)
        a, b = (np.sqrt((g[0] - 22) ** 2 + (g[1] - 22) ** 2 + (g[2] - x) ** 2) - 3.5 for x in (17, 27))
        ponte = (np.hypot(g[0] - 22, g[1] - 22) < 1.3) & (g[2] > 17) & (g[2] < 27)
        rede = (a < .8) | (b < .8) | ponte
        self.assertEqual(1, ndi.label(rede)[1])
        h = np.where((g[0] < 32) & (g[0] > 12) & self.rede, 1000, self.img)
        self.img = np.where(np.minimum(a, b) < 0, 1800, h).astype(np.float32)
        p = self.rodar(rede)
        self.assertEqual([1, 2], [d["numero"] for d in p["lesoes"]])
        self.assertEqual([], p["falhas"])
        m = p["estruturas"]["Metastasis"]["mascara"]
        for x in (a, b):
            self.assertGreater(m[x < -.5].mean(), .95)
        for d in p["lesoes"]:
            self.assertIn("separada_de_outra", d["avisos"])
            self.assertAlmostEqual(d["volume_ml"], .18, delta=.05)
        self.assertAlmostEqual(sum(d["volume_rede_ml"] for d in p["lesoes"]), rede.sum() / 1000, places=3)
        self.assertEqual(2, len(p["recortes"]))
        self.conferir(p)

    def test_voxel_sem_valor_nao_estraga_nada(self):
        self.img[30, 22, 21] = np.nan
        self.img[14, 22, 23] = np.inf
        self.img[0] = np.nan
        p = self.rodar()
        self.assertEqual("feitos", p["vasos"])
        for d in p["lesoes"]:
            self.assertEqual("refinada", d["situacao"])
            self.assertAlmostEqual(d["volume_ml"], .268, delta=.04)
            self.assertIsNotNone(d["vaso"])
        self.assertEqual(1, len([f for f in p["falhas"] if f.startswith("imagem")]))

    def test_nenhum_vaso_visto_e_dito(self):
        certo = L.vasos_rm.tracar

        def nada(m):
            v = certo(m)
            return dict(v, linhas=v["linhas"][:0], trecho=v["trecho"][:0], sd_grossos=np.full_like(v["sd_grossos"], 4.0))
        with patch.object(L.vasos_rm, "tracar", nada):
            p = self.rodar()
        self.assertEqual(("sem_vasos", "nenhum_visto"), (p["vasos"], p["motivo_vasos"]))
        self.assertTrue(all("nenhum_vaso_visto" in d["avisos"] for d in p["lesoes"]))

    def test_sem_os_vasos_a_lesao_sai(self):
        with patch.object(L.vasos_rm, "medir", side_effect=MemoryError):
            p = self.rodar()
        self.assertEqual(["refinada"] * 2, [d["situacao"] for d in p["lesoes"]])
        self.assertEqual(("sem_vasos", None), (p["vasos"], p["estruturas"]["BrainVessels"]))
        self.assertTrue(all("sem_vasos" in d["avisos"] and d["vaso"] is None for d in p["lesoes"]))
        self.assertAlmostEqual(p["lesoes"][0]["volume_ml"], .268, delta=.04)
        self.assertIn("vasos:MemoryError", p["falhas"])
        self.conferir(p)

    def test_erro_numa_lesao_nao_derruba_a_outra(self):
        certo, vezes = L.refinar, []

        def quebra(*a, **k):
            vezes.append(1)
            if len(vezes) == 1:
                raise RuntimeError("de propósito")
            return certo(*a, **k)
        with patch.object(L, "refinar", quebra):
            p = self.rodar()
        self.assertEqual([("mantida", "erro"), ("refinada", "")], [(d["situacao"], d["motivo"]) for d in p["lesoes"]])
        self.assertIsNone(p["recortes"][0])
        self.assertIsNotNone(p["recortes"][1])
        self.assertEqual("parciais", p["vasos"])

        metade = np.s_[22:]
        np.testing.assert_array_equal(self.rede[metade], p["estruturas"]["Metastasis"]["mascara"][metade])
        self.assertAlmostEqual(p["lesoes"][0]["volume_ml"], p["lesoes"][0]["volume_rede_ml"])
        self.conferir(p)

    def test_avisa_quando_a_borda_depende_da_partida(self):
        certo, vezes = L.refinar, []

        def outra(h, inicio, *a, **k):
            vezes.append(inicio)
            b = certo(h, inicio, *a, **k)
            return dict(b, sd=b["sd"] + .5) if len(vezes) == 2 else b
        with patch.object(L, "refinar", outra):
            a, b = self.rodar()["lesoes"]
        self.assertGreater(vezes[1].min(), vezes[0].min() + .8)
        self.assertGreater(a["partida_muda"], .2)
        self.assertIn("depende_da_partida", a["avisos"])
        self.assertLess(b["partida_muda"], .1)
        self.assertNotIn("depende_da_partida", b["avisos"])

    def test_muitas_lesoes_usam_cubo_menor(self):
        def lado(n):
            rede = np.zeros((90,) * 3, bool)
            for i in range(n):
                rede[10 + 20 * (i // 16), 10 + 20 * (i // 4 % 4), 10 + 20 * (i % 4)] = True
            s = L._Serie(np.zeros(rede.shape, np.float32), 1.0, rede, None)
            s.grupos()
            return max(c.stop - c.start for o in s.lesoes for c in o.cubo)
        self.assertEqual((60, 40), (lado(L.MUITAS), lado(L.MUITAS + 1)))

    def test_recusas_da_serie(self):
        p = self.rodar(sp=(2, 1, 1))
        self.assertEqual("corte_grosso", p["motivo_vasos"])
        self.assertEqual(["corte_grosso"] * 2, [d["motivo"] for d in p["lesoes"]])
        np.testing.assert_array_equal(self.rede, p["estruturas"]["Metastasis"]["mascara"])
        p = self.rodar(encefalo=None)
        self.assertEqual("encefalo_vazio", p["motivo_vasos"])
        np.testing.assert_array_equal(self.rede, p["estruturas"]["Metastasis"]["mascara"])

        uma = self.rede.copy()
        uma[22:] = False
        self.img = np.where(uma, self.img, np.minimum(self.img, 1100))
        p = self.rodar(uma)
        self.assertEqual(("sem_vasos", "sem_contraste"), (p["vasos"], p["motivo_vasos"]))
        self.assertEqual(["refinada"], [d["situacao"] for d in p["lesoes"]])

    def test_lesao_de_um_voxel_nao_some(self):
        rede = self.rede.copy()
        rede[40, 40, 40] = True
        p = self.rodar(rede)
        self.assertEqual(3, len(p["lesoes"]))
        self.assertEqual([], p["falhas"])
        m = p["estruturas"]["Metastasis"]["mascara"]
        self.assertTrue(m[37:44, 37:44, 37:44].any())
        self.conferir(p)

    def test_ordem_segue_a_cabeca_e_nao_o_corte(self):
        for cima, alto in ((1, 30), (-1, 14)):
            lista = L._separar(self.rede, np.ones(3), [[0, 0, cima], [0, 1, 0], [1, 0, 0]])
            self.assertAlmostEqual(alto, lista[0].dados["centro_mm"][0], delta=.1)
            self.assertEqual([1, 2], [o.dados["numero"] for o in lista])

    def test_cancelar_para_no_meio(self):
        vezes = []
        with self.assertRaises(L.Cancelado):
            self.rodar(cancelar=lambda: vezes.append(1) or len(vezes) > 1)
        self.assertEqual(2, len(vezes))

    def test_sem_lesao(self):
        p = self.rodar(np.zeros_like(self.rede))
        self.assertEqual(([], "sem_vasos", None), (p["lesoes"], p["vasos"], p["estruturas"]["Metastasis"]))

    def test_forma_de_vaso_so_avisa(self):
        z, y, x = malha(24, 48)
        haste = (np.sqrt(y ** 2 + x ** 2 + np.maximum(np.abs(z) - 5, 0) ** 2) - 1.2).astype(np.float32)
        self.assertTrue(L._forma_de_vaso(haste, np.full(3, PASSO)))
        self.assertFalse(L._forma_de_vaso(esfera(24, 3, n=48), np.full(3, PASSO)))

        curta = (np.sqrt(y ** 2 + x ** 2 + np.maximum(np.abs(z) - 2, 0) ** 2) - 1.6).astype(np.float32)
        self.assertFalse(L._forma_de_vaso(curta, np.full(3, PASSO)))
        g = L.vasos_rm.Grade((48,) * 3, (PASSO,) * 3)
        eixo = np.r_[np.arange(2, 7, .5), np.arange(18, 22, .5)]
        linhas = np.c_[eixo, np.full((len(eixo), 2), 12), np.ones(len(eixo)), np.ones(len(eixo))]
        for sd, brilho, quais, vale in ((curta, 2000, linhas, True), (curta, 1300, linhas, False), (curta, 2000, linhas[:10], False),
                                        (esfera(24, 3, n=48), 2000, linhas, False)):
            h = np.full((48,) * 3, 1000, np.float32)
            h[np.broadcast_to(np.hypot(y, x) < 1.2, h.shape)] = 2000
            h[sd < 0] = brilho
            self.assertEqual(vale, L._continua_vaso(dict(linhas=quais), sd, h, g))
        ovo = np.sqrt((z / 1.6) ** 2 + y ** 2 + x ** 2).astype(np.float32) - 2.5
        self.assertFalse(L._forma_de_vaso(ovo, np.full(3, PASSO)))


if __name__ == "__main__":
    unittest.main()
