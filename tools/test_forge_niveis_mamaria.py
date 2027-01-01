"""A mamária interna por código, numa parede de tórax inventada: esterno, cartilagens, pleura e vasos finos, com ruído."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "forge" / "app"), str(RAIZ / "forge" / "treino" / "ctv")]

import numpy as np
from scipy import ndimage as ndi

import radai_axila_mamaria as M
from orgaos import VALOR
from radai_axila_niveis import Lado

SP = np.array([2.0, 1.4, 1.6])
FORMA = (72, 61, 46)
ALTO = 132.0
CIMA = {1: 124.0, 2: 98.0, 3: 70.0, 4: 46.0, 5: 26.0, 6: 6.0}
GROSSA = 12.0
FIM_DA_VEIA = 106.0
DEITADA = 112.0


def parede(z):
    """O y da linha dos vasos: a parede do tórax vai para trás, mais depressa no manúbrio."""
    return 52 - .1 * z - .8 * np.maximum(0, z - 104)


def borda(z):
    """Meia largura do esterno: colo em 80 mm, manúbrio largo em 118."""
    return np.interp(z, [0, 80, 118, ALTO], [17, 12, 26, 18])


def veia(z):
    return 18 + .1 * np.abs(z - 80)


def arteria(z, dificil=False):
    """Ao lado da veia; no alto, onde a veia já saiu, faz uma curva para dentro antes de subir para a subclávia. A difícil se afasta da veia perto dos 52 mm,
    com só gordura entre as duas, e no alto vai para fora e volta 15 mm deitada num corte só."""
    x = veia(z) + 5
    curva = 7 * np.exp(-.5 * ((z - 116) / 7) ** 2)
    if not dificil:
        return x - curva
    return np.where(z < DEITADA, x + 4.5 * np.exp(-.5 * ((z - 52) / 10) ** 2) + 9 * np.exp(-.5 * ((z - DEITADA) / 8) ** 2), x - curva)


def recorte(z, x):
    return (np.abs(z - 88) < 7) & (np.abs(x - 26) < 3)


def eixos():
    """z, y e x de cada voxel, em mm; o x conta do meio do esterno."""
    z, y, x = [g * s for g, s in zip(np.mgrid[tuple(slice(0, n) for n in FORMA)].astype(np.float32), SP)]
    return z, y, x - 4.8


def ossificada():
    z, y, x = eixos()
    return (z <= CIMA[4]) & (z > CIMA[4] - GROSSA) & (y > parede(z) - 1.5) & (y < parede(z) + 9) & (np.abs(x - arteria(z) - 7) < 3)


def clavicula():
    z, y, x = eixos()
    return (np.hypot(y - parede(z) - 9, z - 133 - .1 * x) < 5) & (x > 16)


def intercostais():
    z, y, x = eixos()
    return (y > parede(z) + 3.5) & (y < parede(z) + 12) & (x > borda(z) + 3)


def voxels(cortes, x, *alturas):
    """Índices dos voxels a x mm do meio do esterno, a estas alturas da linha dos vasos."""
    return tuple(np.array([(k, round((parede(k * SP[0]) + a) / SP[1]), round((x(k * SP[0]) + 4.8) / SP[2])) for k in cortes for a in alturas]).T)


SOLTOS = voxels((28, 43, 52), lambda z: veia(z) + 2.5, 0)
CANAL = voxels((37,), lambda z: arteria(z) + 3, -2.8, -1.4, 0)
PONTA_DO_CANAL = tuple(v[-1:] + sobe for v, sobe in zip(CANAL, (1, 0, 0)))


def torax(contraste=130, vasos=150, encosta=False, aperta=False, recua=False, dificil=False, sem=()):
    """(TC, mapa) do lado direito, com uma nesga do outro. Como nas TCs de verdade: a máscara da 3ª cartilagem engole os vasos, a ponta ossificada da 4ª
    não tem rótulo, há um cálcio comprido na face de trás da 2ª, o pulmão tem um recorte estreito e cheio de gordura e uma falha no rótulo junto da parede, e
    o ruído põe voxels escuros entre os vasos, soltos ou ligados ao pulmão por um fio.
    vasos: até que altura eles aparecem, em mm. encosta: a 4ª e a 5ª cartilagens se tocam na frente deles. aperta: perto dos 104 mm, a 1ª costela e o pulmão
    quase se tocam. recua: embaixo o coração afasta o pulmão da parede, e no alto ele fica longe do manúbrio. dificil: a artéria cheia de contraste, que se
    afasta e corre deitada. sem: rótulos que faltam no mapa."""
    z, y, x = eixos()
    w, e, art = parede(z), borda(z), arteria(z, dificil)
    hu, mapa = np.full(FORMA, -95, np.float32), np.zeros(FORMA, np.uint8)

    def por(onde, valor, nome):
        hu[onde] = valor
        mapa[onde] = VALOR[nome]
    alto, dentro = {n: (z <= c) & (z > c - GROSSA) for n, c in CIMA.items()}, (y > w + 2.5) & (y < w + 12)
    if encosta:
        alto[5] |= (z > CIMA[5]) & (z < CIMA[4] - GROSSA + 1) & (y < w + 5)
    hu[intercostais()] = 55
    por((y > w + 14) & (y < w + 24) & (x > 4), 60, "pectoralis_major_right")
    hu[(z > 120) & (y > w + 2.5) & (y < w + 9) & (x > 12) & (x < 40)] = 45
    aperto = aperta & (np.abs(z - 104) < 3)
    longe = recua * (np.maximum(0, z - 112) + 20 * np.exp(-.5 * ((z - 50) / 12) ** 2))
    por((y < w - 3 + 1.6 * aperto - longe) & (x > 8) & (z < 142) & ~recorte(z, x), -850, "lung_upper_lobe_right")
    por((mapa == 0) & (y < w - 3.5) & (z < 90) & (longe > 0), 45, "heart")
    mapa[(mapa == VALOR["lung_upper_lobe_right"]) & (y > w - 7) & (np.abs(z - 78) < 5)] = 0
    for n, k in alto.items():
        por(k & dentro & (x < 44), 110, "costal_cartilages")
        por(k & dentro & (x >= 44), 400, f"rib_right_{n}")
    mapa[alto[3] & (y > w - 1.5) & (y < w + 12) & (x > e) & (x < 44)] = VALOR["costal_cartilages"]
    por((np.abs(x) < e) & (y > w + 2) & (y < w + 13) & (z > 2) & (z <= ALTO), 500, "sternum")
    por(aperto & (y > w + 1) & (y < w + 12) & (x > 4) & (x < 44), 500, "rib_right_1")
    por((np.hypot(x - art + 6, y - w + 5) < 6) & (z > 116), 150, "brachiocephalic_vein_right")
    por((np.hypot(x - art - 6, y - w + 5) < 3.5) & (z > 122), 150, "subclavian_artery_right")
    por(clavicula(), 600, "clavicula_right")
    tubos = [(art, 1.5, 0, vasos, 400 if dificil else contraste), (veia(z), 1.7, 0, min(vasos, FIM_DA_VEIA), contraste),
             (arteria(z) - 7, 1.3, 114, vasos, contraste)]
    for eixo, raio, de, ate, claro in tubos:
        parte = np.clip((raio - np.hypot(x - eixo, y - w)) / 1.5 + .5, 0, 1) * (z >= de) * (z < ate) * (hu < 0) * (hu > -300)
        hu += parte * (claro - hu)
    if dificil:
        hu[(np.abs(z - DEITADA) < 1.5) & (np.abs(y - w) < 1.5) & (x > arteria(DEITADA, True)) & (x < arteria(DEITADA - .1, True))] = 400
    hu[(np.abs(z - 93) < 4) & (np.abs(y - w - 1.5) < 1.6) & (np.abs(x - arteria(z) - 10) < 4)] = 500
    ponta = ossificada() & (hu < 300)
    hu[ponta], mapa[ponta] = 600, 0
    for nome in sem:
        mapa[mapa == VALOR[nome]] = 0
    hu = ndi.gaussian_filter(hu, .4) + np.random.default_rng(7).normal(0, 10, FORMA)
    hu[SOLTOS], hu[CANAL], hu[PONTA_DO_CANAL] = -400, -250, -250
    return hu.astype(np.int16), mapa


def do_outro_lado(hu, mapa):
    """A mesma TC espelhada, com os rótulos do lado esquerdo."""
    novo = mapa.copy()
    for nome, v in VALOR.items():
        if "_right" in nome and nome.replace("_right", "_left") in VALOR:
            novo[mapa == v] = VALOR[nome.replace("_right", "_left")]
    return hu[:, :, ::-1], novo[:, :, ::-1]


def rodar(hu, mapa, lado="right", fim="quinta"):
    notas, L = {}, Lado(hu, mapa, SP, lado)
    return L.volta(M.mamaria_interna(L, notas, fim)), notas


def cortes(m):
    z = np.flatnonzero(m.any((1, 2)))
    return int(z[0]), int(z[-1])


def no_eixo(m, k, x, a=0):
    """O voxel do corte k a x mm do meio do esterno, na linha dos vasos (ou a mm à frente dela), está na peça?"""
    return bool(m[k, int(round((parede(k * SP[0]) + a) / SP[1])), int(round((x + 4.8) / SP[2]))])


def fundura(mapa, nome):
    """A que profundidade cada voxel está dentro da estrutura, em mm."""
    return ndi.distance_transform_edt(mapa == VALOR[nome], sampling=SP)


def ate_os_vasos():
    """Distância em mm de cada voxel à faixa entre os vasos, na grade inteira, e quanto ele fica à frente dela. No alto só há a artéria."""
    z, y, x = eixos()
    de_dentro = np.where(z < FIM_DA_VEIA, veia(z), arteria(z))
    return np.hypot(np.maximum(0, np.maximum(de_dentro - x, x - arteria(z))), y - parede(z)), y - parede(z)


class ComVasos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hu, cls.mapa = torax()
        cls.mapa[70, 5, 6] = VALOR["sternum"]
        cls.m, cls.notas = rodar(cls.hu, cls.mapa)

    def test_segue_os_vasos_mesmo_dentro_da_mascara_da_cartilagem(self):
        """Eles estão a uns 9 mm do esterno, e não nos 13 usuais."""
        base, topo = cortes(self.m)
        for k in range(base + 2, topo + 1):
            for eixo in (arteria, veia) if k * SP[0] < FIM_DA_VEIA - 4 else (arteria,):
                self.assertTrue(no_eixo(self.m, k, eixo(k * SP[0])), f"{eixo.__name__} fora da peça no corte {k}")
        self.assertLess(abs(self.notas["da borda do esterno aos vasos, mm"] - 9), 2)
        self.assertGreater(self.notas["vasos vistos"], .6)

    def test_cinco_mm_em_volta_ate_a_pleura(self):
        """Contra a peça ideal, calculada aqui sem usar o módulo: 5 mm além da parede dos vasos, que têm uns 1,5 mm de raio, e 3 mm dentro da veia braquiocefálica."""
        d, a_frente = ate_os_vasos()
        z = np.arange(FORMA[0])[:, None, None] * SP[0]
        parede_da_veia = (fundura(self.mapa, "brachiocephalic_vein_right") <= 3) & (self.mapa == VALOR["brachiocephalic_vein_right"])
        livre = (self.mapa == 0) | parede_da_veia
        gordura = livre & ((self.hu < 0) | (z > 120)) | (a_frente < 2.5) & (livre | (self.mapa == VALOR["costal_cartilages"]))
        ideal = (d <= 6.5) & (a_frente > -3) & gordura & ~ossificada() & (z >= CIMA[5] - 4) & (z <= ALTO)
        self.assertGreater(2 * (self.m & ideal).sum() / (self.m.sum() + ideal.sum()), .87)
        self.assertLess(np.percentile(d[self.m], 99), 7)
        meio = self.m[int(60 / SP[0]):int(110 / SP[0])]
        largura = meio.any(1).sum(1) * SP[2]
        self.assertLess(abs(np.median(largura) - 18), 1.7)

    def test_nada_de_osso_pulmao_musculo_nem_vaso_grande(self):
        fora = np.isin(self.mapa, [VALOR[n] for n in ("sternum", "clavicula_right", "lung_upper_lobe_right", "pectoralis_major_right", "subclavian_artery_right",
                                                      *(f"rib_right_{n}" for n in range(1, 7)))])
        self.assertEqual(int((self.m & fora).sum()), 0)
        self.assertLess((self.m & ossificada()).sum(), .1 * ossificada().sum())
        musculo = intercostais() & (self.mapa == 0) & (np.arange(FORMA[0])[:, None, None] * SP[0] < 105)
        self.assertLess((self.m & musculo).sum(), .025 * self.m.sum())
        hu = self.hu.copy()
        hu[SOLTOS], hu[PONTA_DO_CANAL] = 0, 0
        self.assertGreater(hu[self.m].min(), M.HU_PLEURA)
        dentro = fundura(self.mapa, "brachiocephalic_vein_right")[self.m]
        self.assertGreater((dentro > 0).sum(), 0)
        self.assertLessEqual(dentro.max(), 3)

    def test_uma_peca_lisa_sem_furo(self):
        m, (base, topo) = self.m, cortes(self.m)
        self.assertEqual(ndi.label(m, np.ones((3, 3, 3)))[1], 1)
        self.assertTrue(m[base:topo + 1].any((1, 2)).all())
        area = m[base:topo + 1].sum((1, 2)) * SP[1] * SP[2]
        for k in range(base, topo + 1):
            self.assertEqual(ndi.label(~np.pad(m[k], 1))[1], 1, f"furo no corte {k}")
            self.assertEqual(ndi.label(m[k], np.ones((3, 3)))[1], 1, f"duas peças no corte {k}")
        meio = np.array([ndi.center_of_mass(k) for k in m[base + 1:topo + 1]]) * SP[1:]
        self.assertLess(np.abs(np.diff(meio[:, 1])).max(), 1.6)
        tras = np.array([np.flatnonzero(k.any(1))[0] for k in m[base + 1:topo + 1]])
        self.assertLessEqual(np.abs(np.diff(tras)).max(), 2)
        self.assertLess((area[3:-1] / area[2:-2]).max(), 1.5)
        self.assertGreater((area[3:-1] / area[2:-2]).min(), .66)
        self.assertLess(area[0], .7 * np.median(area))

    def test_do_ultimo_corte_com_esterno_para_baixo(self):
        self.assertEqual(cortes(self.m)[1], int(ALTO / SP[0]))
        self.assertEqual(self.notas["cortes"]["topo"], int(ALTO / SP[0]))

    def test_acima_da_primeira_cartilagem_segue_a_arteria_para_tras(self):
        d = ate_os_vasos()[0]
        alto = slice(int(122 / SP[0]), int(ALTO / SP[0]) + 1)
        self.assertLess(np.percentile(d[alto][self.m[alto]], 95), 7)
        self.assertLess(abs(np.nonzero(self.m[alto])[1].mean() * SP[1] - parede(127)), 2.5)
        for k in range(int(120 / SP[0]), int(126 / SP[0]) + 1):
            self.assertGreater(np.flatnonzero(self.m[k].any(1))[-1] * SP[1] - parede(k * SP[0]), 3, k)

    def test_acaba_na_borda_de_cima_da_cartilagem_pedida(self):
        """A ponta redonda desce até 5 mm na frente da cartilagem. Na segunda peça a primeira passada conta errado, e a seguinte começa onde aquela acabou."""
        conta, vezes = M.onde_acaba, []

        def erra_a_primeira(c, cart, n):
            vezes.append(1)
            return (conta(c, cart, n)[0] + 20, None) if len(vezes) < 2 else conta(c, cart, n)
        with mock.patch.object(M, "onde_acaba", erra_a_primeira):
            quarta, notas = rodar(self.hu, self.mapa, fim="quarta")
        for n, m, nota in ((5, self.m, self.notas), (4, quarta, notas)):
            self.assertAlmostEqual(nota["cortes"]["fim"] * SP[0], CIMA[n], delta=2.1)
            baixo = cortes(m)[0] * SP[0]
            self.assertTrue(CIMA[n] - 7 <= baixo <= CIMA[n], (n, baixo))
            self.assertNotIn("embaixo", nota)
        corpo = slice(int(CIMA[4] / SP[0]) + 4, None)
        self.assertGreater(2 * (quarta[corpo] & self.m[corpo]).sum() / (quarta[corpo].sum() + self.m[corpo].sum()), .97)


class NoCasoDificil(unittest.TestCase):
    """Do lado esquerdo, para que os dois lados sejam provados."""
    @classmethod
    def setUpClass(cls):
        cls.hu, cls.mapa = torax(dificil=True)
        m, cls.notas = rodar(*do_outro_lado(cls.hu, cls.mapa), "left")
        cls.m = m[:, :, ::-1]

    def test_a_arteria_que_se_afasta_e_volta_deitada_fica_dentro(self):
        for k in range(cortes(self.m)[0] + 2, int(ALTO / SP[0]) + 1):
            self.assertTrue(no_eixo(self.m, k, arteria(k * SP[0], True)), f"artéria fora da peça no corte {k}")
        k = int(DEITADA / SP[0])
        for x in np.arange(arteria(DEITADA, True), arteria(DEITADA - .1, True), 1.6):
            self.assertTrue(no_eixo(self.m, k, x), f"fora da peça a {x:.0f} mm do meio do esterno, no corte em que ela corre deitada")

    def test_cinco_mm_alem_do_vaso_mais_de_dentro(self):
        for k in range(int(47 / SP[0]), int(58 / SP[0])):
            self.assertTrue(no_eixo(self.m, k, veia(k * SP[0]) - 4), f"o vaso de dentro ficou sem margem no corte {k}")
        self.assertEqual(ndi.label(self.m, np.ones((3, 3, 3)))[1], 1)


class QuandoFalta(unittest.TestCase):
    def test_conta_as_cartilagens_que_se_tocam_e_as_que_faltam(self):
        hu, mapa = torax(encosta=True, sem=["rib_right_1"])
        mapa[int((CIMA[2] + 2) / SP[0]):][mapa[int((CIMA[2] + 2) / SP[0]):] == VALOR["costal_cartilages"]] = 0
        _, notas = rodar(hu, mapa)
        self.assertAlmostEqual(notas["cortes"]["fim"] * SP[0], CIMA[5], delta=4.1)
        self.assertNotIn("embaixo", notas)

    def test_sem_vaso_visivel_fica_a_treze_mm_do_esterno_e_avisa(self):
        m, notas = rodar(*torax(vasos=0))
        self.assertIn("só aparecem em", notas["vasos"])
        self.assertLess(abs(notas["da borda do esterno aos vasos, mm"] - 13), 1.5)
        self.assertEqual(ndi.label(m, np.ones((3, 3, 3)))[1], 1)

    def test_onde_os_vasos_somem_volta_a_distancia_usual_e_o_trecho_fica_anotado(self):
        """Vistos só embaixo, a inclinação deles não se prolonga até o alto. O esterno vem em dois pedaços, e o de cima ainda vale."""
        hu, mapa = torax(vasos=84)
        meio = mapa[int(74 / SP[0]):int(96 / SP[0])]
        meio[meio == VALOR["sternum"]] = 0
        m, notas = rodar(hu, mapa)
        for k in range(int(110 / SP[0]), int(ALTO / SP[0]) + 1):
            usual = borda(80) + .1 * (k * SP[0] - 80) + 13
            self.assertLess(abs(np.nonzero(m[k])[1].mean() * SP[2] - 4.8 - usual), 4.5, k)
        self.assertEqual(cortes(m)[1], int(ALTO / SP[0]))
        self.assertIn("2 pedaços", notas["esterno"])
        self.assertRegex(notas["vasos"], r"^não aparecem nos cortes .*4\d a \d\d")

    def test_sem_contraste_os_vasos_aparecem_na_gordura_e_a_tc_curta_vai_ate_o_primeiro_corte(self):
        hu, mapa = torax(contraste=45)
        k = int(58 / SP[0])
        m, notas = rodar(hu[k:], mapa[k:])
        self.assertNotIn("só aparecem", notas.get("vasos", ""))
        self.assertLess(np.percentile(ate_os_vasos()[0][k:][m], 95), 6.6)
        self.assertIn("a TC acaba antes", notas["embaixo"])
        self.assertEqual(cortes(m), (0, int(ALTO / SP[0]) - k))

    def test_onde_o_pulmao_recua_ou_encosta_no_osso(self):
        """Onde ele recua, a peça não vai atrás dele nem entra no coração; onde encosta no osso, ela não se parte nem estrangula."""
        hu, mapa = torax(recua=True, aperta=True)
        m, _ = rodar(hu, mapa)
        base, topo = cortes(m)
        for k in range(int(CIMA[5] / SP[0]) + 1, int(ALTO / SP[0]) + 1):
            self.assertTrue(no_eixo(m, k, arteria(k * SP[0])), f"artéria fora da peça no corte {k}")
        self.assertEqual((ndi.label(m, np.ones((3, 3, 3)))[1], topo), (1, int(ALTO / SP[0])))
        self.assertLessEqual(base * SP[0], CIMA[5])
        self.assertEqual(int((m & (mapa == VALOR["heart"])).sum()), 0)
        area = m[base + 3:topo].sum((1, 2))
        self.assertGreater((area[1:] / area[:-1]).min(), .35)

    def test_com_quase_nada_no_mapa_ainda_ha_peca_e_as_faltas_ficam_anotadas(self):
        """Só o esterno e o peitoral maior: o ar, a veia larga e o osso saem da imagem, e o fim, da altura usual."""
        hu, inteiro = torax()
        mapa = np.where(np.isin(inteiro, [VALOR["sternum"], VALOR["pectoralis_major_right"]]), inteiro, 0).astype(np.uint8)
        m, notas = rodar(hu, mapa)
        for falta in ("pulmão", "veia braquiocefálica", "clavícula"):
            self.assertIn(falta, notas["faltam"])
        self.assertIn("operada", notas["parede"])
        self.assertIn("nenhuma cartilagem", notas["embaixo"])
        self.assertAlmostEqual(notas["cortes"]["fim"] * SP[0], ALTO - M.ALTURA_MM[5], delta=2.1)
        self.assertEqual(ndi.label(m, np.ones((3, 3, 3)))[1], 1)
        self.assertEqual(int((m & (inteiro == VALOR["lung_upper_lobe_right"])).sum()), 0)
        self.assertLessEqual(fundura(inteiro, "brachiocephalic_vein_right")[m].max(), 4.5)
        self.assertLess((m & (inteiro == VALOR["clavicula_right"])).sum(), .01 * m.sum())

    def test_sem_a_cartilagem_do_fim_a_altura_vem_da_vizinha(self):
        corte, nota = M.onde_acaba(SimpleNamespace(topo=66, sp=SP), {2: (43, 49), 4: (17, 23)}, 5)
        self.assertIn("a partir da 4ª", nota)
        self.assertAlmostEqual(corte * SP[0], CIMA[4] - (M.ALTURA_MM[5] - M.ALTURA_MM[4]), delta=1.1)

    def test_sem_esterno_nao_ha_peca(self):
        m, notas = rodar(*torax(sem=["sternum"]))
        self.assertFalse(m.any())
        self.assertEqual(notas["vazio"], "sem esterno")


if __name__ == "__main__":
    unittest.main(verbosity=2)
