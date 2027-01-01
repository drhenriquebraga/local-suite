"""O nível IV por código, num pescoço inventado: cada borda na estrutura que manda nela, e o que acontece quando uma delas falta."""
import sys
import unittest
from functools import lru_cache
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "forge" / "app"), str(RAIZ / "forge" / "treino" / "ctv")]

import numpy as np
from scipy import ndimage as ndi

from orgaos import VALOR
from radai_axila_iv import alturas, divisa_iii_iv, nivel_4
from radai_axila_niveis import Lado

SP = np.array([1.5, 1.5, 1.5])
FORMA = (66, 76, 74)
ESTERNO, ARCO, CRICOIDE, TIREOIDE = 14, 26, 50, 54
GORDURA, CARNE, SANGUE, OSSO, AR = -100, 55, 160, 500, -1000
Z, Y, X = np.meshgrid(*[np.arange(n) * 1.5 + .75 for n in FORMA], indexing="ij")
U, V = (X - Y) / 2 ** .5, (X + Y) / 2 ** .5
REDE = "internal_jugular_vein_ sternocleidomastoid_ anterior_scalene_ middle_scalene_ trapezius_".split()


@lru_cache(None)
def tubo(raio, *pontos):
    """Um cano pela linha quebrada; ponto: (corte, y, x), com y e x em mm."""
    perto = np.full(FORMA, np.inf)
    for a, b in zip(pontos, pontos[1:]):
        a, b = (np.array([(p[0] + .5) * 1.5, *p[1:]]) for p in (a, b))
        t = np.clip(((Z - a[0]) * (b - a)[0] + (Y - a[1]) * (b - a)[1] + (X - a[2]) * (b - a)[2]) / ((b - a) ** 2).sum(), 0, 1)
        q = [a[i] + t * (b - a)[i] for i in range(3)]
        perto = np.minimum(perto, (Z - q[0]) ** 2 + (Y - q[1]) ** 2 + (X - q[2]) ** 2)
    return perto <= raio ** 2


def coluna(y, x, ry, rx, de=0, ate=FORMA[0] - 1):
    """Um cilindro em pé, de seção elíptica, entre dois cortes."""
    return (((Y[:1] - y) / ry) ** 2 + ((X[:1] - x) / rx) ** 2 <= 1) & entre(de, ate)


def entre(de, ate):
    k = np.arange(FORMA[0])[:, None, None]
    return np.broadcast_to((k >= de) & (k <= ate), FORMA)


def ecm(de=-48, ate=-14):
    return (abs(V - 87) < 4.5) & (U > de) & (U < ate) & entre(17, FORMA[0])


def clavicula(dentro=16):
    return tubo(5.5, (18, 90, dentro), (22, 86, 44), (32, 66, 90))


def pescoco(**troca):
    """(TC, mapa) dos dois lados, espelhados. troca: a máscara que substitui a da peça, ou None para tirá-la."""
    pecas = dict(
        vertebrae_T1=(coluna(32, 0, 16, 15), OSSO),
        prevertebral=((Y > 47) & (Y < 53) & (X < 30), CARNE),
        solta=(None, 130), linfonodo=(None, 40), cartilagem=(None, 450), peitoral=(None, CARNE), fino=(None, CARNE),
        vizinha=(None, SANGUE), pedaco=(None, SANGUE),
        lung_upper_lobe=((Z / 30) ** 2 + ((Y - 44) / 20) ** 2 + ((X - 38) / 20) ** 2 <= 1, -850),
        parede=(coluna(68, 0, 12, 12, 0, CRICOIDE - 1), CARNE),
        trachea=(coluna(68, 0, 9.5, 9.5, 0, CRICOIDE - 1), AR),
        cricoid_cartilage=(coluna(70, 0, 15, 14, CRICOIDE, CRICOIDE + 7), 300),
        laringe=(coluna(70, 0, 8, 8, CRICOIDE, CRICOIDE + 7), AR),
        esophagus=(None, 40),
        thyroid_gland=(coluna(72, 15, 10, 5.5, 28, TIREOIDE), 130),
        sternocleidomastoid=(ecm(), CARNE),
        trapezius=((U > 22) & (V > 60) & (V < 96) & entre(24, FORMA[0]), CARNE),
        middle_scalene=(coluna(41, 48, 7, 5, 22), CARNE),
        anterior_scalene=(coluna(52, 38, 5, 5.5, 22), CARNE),
        rib_right_1=(tubo(4.5, (30, 28, 24), (22, 50, 60), (14, 74, 48), (6, 92, 24)), OSSO),
        subclavian_artery=(tubo(4, (17, 62, 26), (24, 49, 32), (ARCO - 3, 45, 44), (20, 50, 54), (12, 62, 74)), SANGUE),
        brachiocephalic_trunk=(None, SANGUE),
        common_carotid_artery=(coluna(62, 24, 3.6, 3.6), SANGUE),
        internal_jugular_vein=(tubo(5, (18, 70, 32), (65, 70, 32)), SANGUE),
        brachiocephalic_vein=(tubo(5.5, (0, 74, 14), (17, 72, 32)), SANGUE),
        clavicula=(clavicula(), OSSO),
        sternum=((X < 16) & (Y > 86) & (Y < 98) & entre(0, ESTERNO), OSSO))
    hu, m, corpo = np.full(FORMA, GORDURA, np.int16), np.zeros(FORMA, np.uint8), (Y < 108) & (Y > 4) & (X < 106)
    hu[~corpo] = AR
    for nome, (onde, hounsfield) in pecas.items():
        onde = troca.get(nome, onde)
        if onde is None:
            continue
        hu[onde & corpo] = hounsfield
        m[onde & corpo] = VALOR.get(nome, VALOR.get(nome + "_right", 0))
    outro = {VALOR[n]: VALOR[n.replace("right", "left")] for n in VALOR if n.replace("right", "left") in VALOR}
    esquerda = m.copy()
    for a, b in outro.items():
        esquerda[m == a] = b
    esquerda[m == VALOR["brachiocephalic_trunk"]] = VALOR["common_carotid_artery_left"]
    return np.concatenate([hu[:, :, ::-1], hu], 2), np.concatenate([esquerda[:, :, ::-1], m], 2)


def contorno(hu, mapa, lado="right", corte=None):
    """(Lado, a máscara na grade espelhada, notas)"""
    notas, L = {}, Lado(hu, mapa, SP, lado, corte)
    m, cheia = nivel_4(L, notas), np.zeros(mapa.shape, bool)
    cheia[L.cx] = m
    return L, cheia, notas


def cortes(m):
    z = np.flatnonzero(m.any((1, 2)))
    return (int(z[0]), int(z[-1])) if len(z) else None


def dentro_e_fora(m, eixo):
    """Por corte, o primeiro e o último mm da máscara no eixo (1: y, 2: x do meio do corpo para fora)."""
    p, zero = m.any(3 - eixo), FORMA[2] * 1.5 if eixo == 2 else 0
    com = p.any(1)
    return np.where(com, np.argmax(p, 1) * 1.5 - zero, np.nan), np.where(com, (p.shape[1] - np.argmax(p[:, ::-1], 1)) * 1.5 - zero, np.nan)


def salto(m):
    """O quanto a borda mais anda de um corte ao seguinte, em mm."""
    z = np.flatnonzero(m.any((1, 2)))
    return max(max(ndi.distance_transform_edt(~q, sampling=1.5)[p].max() for p, q in ((m[a], m[b]), (m[b], m[a]))) for a, b in zip(z, z[1:]))


def dice(a, b):
    return 2 * (a & b).sum() / (a.sum() + b.sum())


def parte(m, q, de=ESTERNO + 1):
    """Quanto de uma peça do lado de trabalho, do corte de até o alto do nível, está dentro do contorno."""
    nos = slice(de, CRICOIDE + 1)
    return (m[nos, :, FORMA[2]:] & q[nos]).sum() / q[nos].sum()


class Nivel4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hu, cls.mapa = pescoco()
        cls.L, cls.m, cls.notas = contorno(cls.hu, cls.mapa)
        cls.lados = [Lado(cls.hu, cls.mapa, SP, lado) for lado in ("right", "left")]
        cls.x = (np.arange(cls.m.shape[2]) - FORMA[2]) * 1.5 + .75
        cls.y = Y[0, :, 0]
        cls.u, cls.v = (cls.x[None] - cls.y[:, None]) / 2 ** .5, (cls.x[None] + cls.y[:, None]) / 2 ** .5

    def de(self, *nomes, L=None):
        return np.isin((L or self.L).mapa, self.L.valores(*nomes))

    def fora(self, mapa, *nomes):
        """O mapa sem estas estruturas, dos dois lados. A imagem fica."""
        return np.where(np.isin(mapa, [v for L in self.lados for v in L.valores(*nomes)]), 0, mapa)

    def sem(self, *nomes):
        """O contorno e as notas depois de tirar estruturas do mapa."""
        return contorno(self.hu, self.fora(self.mapa, *nomes))[1:]



    def altura(self, mapa, hu=None):
        notas = {}
        return alturas(Lado(self.hu if hu is None else hu, mapa, SP, "right"), notas), notas

    def test_vai_do_corte_acima_do_esterno_ao_corte_em_que_a_cricoide_aparece(self):
        self.assertEqual(cortes(self.m), (ESTERNO + 1, CRICOIDE))
        self.assertEqual(self.notas["cortes"], dict(base=ESTERNO + 1, topo=CRICOIDE, arco=ARCO))
        self.assertAlmostEqual(self.notas["altura_mm"], 1.5 * (CRICOIDE - ESTERNO))

        mapa = self.mapa.copy()
        mapa[CRICOIDE:CRICOIDE + 2][mapa[CRICOIDE:CRICOIDE + 2] == VALOR["cricoid_cartilage"]] = 0
        mapa[CRICOIDE:CRICOIDE + 2, 62:66, FORMA[2] - 3:FORMA[2] + 3] = VALOR["cricoid_cartilage"]
        mapa[ESTERNO + 4, 64:66, FORMA[2] - 1:FORMA[2] + 1] = VALOR["sternum"]
        self.assertEqual(self.altura(mapa)[0][:2], (ESTERNO + 1, CRICOIDE + 2))

    def test_sem_a_cricoide_o_topo_vem_da_tireoide_ou_do_fim_da_tc(self):
        mapa = self.mapa.copy()
        mapa[45:][mapa[45:] == VALOR["thyroid_gland"]] = 0
        mapa[47, 48:50, FORMA[2] + 10:FORMA[2] + 12] = VALOR["thyroid_gland"]
        curta = mapa[:CRICOIDE + 1]
        (_, topo, _), notas = self.altura(curta, self.hu[:CRICOIDE + 1])
        self.assertEqual((topo, "em cima" in notas), (CRICOIDE, False))
        cricoide = mapa == VALOR["cricoid_cartilage"]
        mapa[cricoide] = 0
        (_, topo, _), notas = self.altura(mapa)
        self.assertEqual(topo, 39)
        self.assertIn("sem a cricoide: 7 mm abaixo do alto da tireoide", notas["em cima"])
        alta = self.fora(self.mapa, "cricoid_cartilage")
        alta[36:][alta[36:] == VALOR["trachea"]] = 0
        for fim in (FORMA[0], TIREOIDE):
            (_, topo, _), notas = self.altura(alta[:fim], self.hu[:fim])
            self.assertEqual(topo, 35 + 4)
            self.assertIn("6 mm acima do fim da traqueia", notas["em cima"])
        cricoide[:CRICOIDE + 5] = cricoide[CRICOIDE + 6:] = False
        mapa[cricoide & (np.cumsum(cricoide, axis=1) < 3)] = VALOR["cricoid_cartilage"]
        (_, topo, _), notas = self.altura(mapa)
        self.assertEqual(topo, 39)
        self.assertIn("incompleta", notas["em cima"])
        vazia, sem_nome = self.hu.copy(), self.mapa.copy()
        vazia[35:], sem_nome[35:] = -1024, 0
        for hu, mapa in ((self.hu[:35], self.mapa[:35]), (vazia, sem_nome)):
            (_, topo, fim), notas = self.altura(mapa, hu)
            self.assertEqual((topo, fim), (34, 34))
            self.assertIn("a TC acaba", notas["em cima"])

    def test_sem_cricoide_nem_tireoide_a_altura_e_a_mediana_de_tres_marcas(self):
        marcas = [ESTERNO + 1 + 30, CRICOIDE - 1 + 4, int(cortes(self.de("clavicula_"))[1])]
        for tirar, ficam in ((), (0, 1, 2)), (("trachea",), (0, 2)), (("clavicula_",), (0, 1)), (("trachea", "clavicula_"), (0,)):
            (_, topo, _), notas = self.altura(self.fora(self.mapa, "cricoid_cartilage", "thyroid_gland", *tirar))
            self.assertEqual(topo, int(np.median([marcas[i] for i in ficam])), tirar)
            self.assertIn("sem marco que a confirme", notas["em cima"])

    def test_sem_o_esterno_comeca_abaixo_do_alto_da_cabeca_da_clavicula(self):
        (baixo, topo, _), notas = self.altura(self.fora(self.mapa, "sternum"))
        self.assertIn("sem esterno: começa 12 mm abaixo", notas["embaixo"])
        dela = self.de("clavicula_") & (self.x < dentro_e_fora(self.de("clavicula_"), 2)[0][18] + 9)
        self.assertLessEqual(abs(baixo - (cortes(dela)[1] - 8 + 1)), 1)
        self.assertLessEqual(abs(baixo - (ESTERNO + 1)), 1)
        self.assertEqual(topo, CRICOIDE)



    def test_por_dentro_vai_ate_a_borda_medial_da_carotida(self):
        dela, dele = dentro_e_fora(self.de("common_carotid_artery_"), 2)[0], dentro_e_fora(self.m, 2)[0]
        self.assertLessEqual(np.nanmax(np.abs(dele - dela + .7)), 1.5)
        dentro = self.de("common_carotid_artery_", "internal_jugular_vein_")
        dentro[:ESTERNO + 1] = dentro[CRICOIDE + 1:] = False
        self.assertGreater((dentro & self.m).sum(), .97 * dentro.sum())

    def test_a_veia_entra_inteira_mesmo_por_dentro_da_carotida_e_com_o_rotulo_errado(self):
        veia = tubo(5, (18, 70, 32), (33, 70, 32), (38, 71, 20.5), (65, 71, 20.5))
        hu, mapa = pescoco(internal_jugular_vein=veia, thyroid_gland=coluna(76, 3, 8, 4, 28, TIREOIDE), vizinha=tubo(3.5, (36, 77.5, 14.3), (65, 77.5, 14.3)))
        for m, x in ((mapa[:, :, FORMA[2]:], X), (mapa[:, :, FORMA[2] - 1::-1], X)):
            coberta, fiapo = veia & entre(24, 29) & (x < 32), veia & entre(47, 49) & ~coluna(71, 20.5, 2, 2)
            m[coberta], m[fiapo] = VALOR["thyroid_gland"], 0
        m = contorno(hu, mapa)[1][:, :, FORMA[2]:]
        for corte in range(ESTERNO + 5, CRICOIDE + 1):
            self.assertGreater((m & veia)[corte].sum(), .85 * veia[corte].sum(), corte)
        self.assertFalse((m & (X < 13.2)).any())

    def test_a_tireoide_nao_corta_a_veia_nem_a_carotida(self):

        veia = tubo(5, (18, 70, 32), (33, 70, 32), (38, 71, 20.5), (65, 71, 20.5))
        nodulo = coluna(76, 3, 8, 4, 28, TIREOIDE) | coluna(74, 30, 7, 2.5, 40, TIREOIDE)
        self.assertGreater(parte(contorno(*pescoco(internal_jugular_vein=veia, thyroid_gland=nodulo))[1], veia, 42), .9)
        self.assertGreater(parte(contorno(*pescoco(thyroid_gland=coluna(62, 24, 9, 9, 28, TIREOIDE)))[1], coluna(62, 24, 3.6, 3.6), 30), .9)

    def test_sem_contraste_a_veia_e_so_o_rotulo_dela(self):
        veia = tubo(5, (18, 70, 32), (33, 70, 32), (38, 71, 20.5), (65, 71, 20.5))
        hu, mapa = pescoco(internal_jugular_vein=veia, thyroid_gland=None, fino=tubo(5, (36, 76, 14), (65, 76, 14)))
        hu[hu == SANGUE] = 45
        m = contorno(hu, mapa)[1][:, :, FORMA[2]:]
        self.assertFalse((m & (X < 13.2)).any())
        self.assertGreater((m & veia)[ESTERNO + 5:CRICOIDE + 1].sum(), .95 * veia[ESTERNO + 5:CRICOIDE + 1].sum())

    def test_a_direita_embaixo_a_referencia_e_o_tronco_e_a_borda_volta_aos_poucos(self):
        hu, mapa = pescoco(brachiocephalic_trunk=coluna(62, 24, 7, 7, 0, 19), common_carotid_artery=coluna(62, 24, 3.6, 3.6, 20))
        direita, esquerda = (dentro_e_fora(contorno(hu, mapa, lado)[1] & (np.abs(self.y[:, None] - 60) < 3), 2)[0] for lado in ("right", "left"))
        self.assertLess(np.abs(direita - 31)[ESTERNO + 1:18].max(), 2.3)
        for z in range(23, 33):
            self.assertAlmostEqual(direita[z], 31 - .75 * (z - 19), delta=1.6)
        self.assertLess(np.abs(direita - 19.7)[37:CRICOIDE].max(), 1.6)
        self.assertLess(np.abs(esquerda - 17 + .7)[ESTERNO + 1:18].max(), 2.3)

    def test_junto_da_traqueia_e_do_esofago_a_carotida_fica_de_fora(self):
        hu, mapa = pescoco(common_carotid_artery=coluna(62, 12, 3.6, 3.6), esophagus=coluna(55, 3, 5, 6))
        medida, dentro = {}, {}
        for lado in ("right", "left"):
            L, m, _ = contorno(hu, mapa, lado)
            medida[lado], dentro[lado] = m, np.nanmedian(dentro_e_fora(m, 2)[0][30:CRICOIDE])
            luz, esofago = (ndi.distance_transform_edt(~self.de(n, L=L), sampling=SP)[m].min() for n in ("trachea", "esophagus"))
            self.assertGreater(luz, 4)
            self.assertLess(luz, 5.6)
            self.assertGreater(esofago, 5)
            self.assertAlmostEqual(dentro[lado], 9.5 + 3, delta=1.5)
        com_parede = mapa.copy()
        com_parede[(mapa == 0) & (ndi.distance_transform_edt(mapa != VALOR["trachea"], sampling=SP) <= 2)] = VALOR["trachea"]
        self.assertTrue((contorno(hu, com_parede, "left")[1] == medida["left"]).all())



    def test_osso_musculo_tireoide_e_pulmao_ficam_fora(self):
        fora = self.de("clavicula_", "sternum", "rib_*", "vertebrae*", "lung*", "thyroid_gland", "cricoid_cartilage", "sternocleidomastoid_", "anterior_scalene_",
                       "middle_scalene_", "trapezius_")
        self.assertEqual(int((self.m & fora).sum()), 0)
        self.assertGreater(ndi.distance_transform_edt(~self.de("lung*"), sampling=SP)[self.m].min(), 1.5)
        self.assertGreaterEqual(ndi.distance_transform_edt(self.L.hu > -300, sampling=SP)[self.m].min(), 1.5)
        self.assertTrue((self.sem("lung*")[0] == self.m).all())
        self.assertLess(ndi.distance_transform_edt(~self.de("lung*"), sampling=SP)[self.m].min(), 3.1)

        hu, mapa = pescoco(thyroid_gland=coluna(63, 18, 12, 5.5, 28, TIREOIDE))
        onde = slice(34, 40), slice(36, 39), slice(FORMA[2] + 15, FORMA[2] + 19)
        self.assertTrue(contorno(hu, mapa)[1][onde].all())
        mapa[onde] = VALOR["longus_colli_right"]
        L, m, _ = contorno(hu, mapa)
        self.assertFalse((m & self.de("thyroid_gland", "longus_colli_", L=L)).any())

    def test_da_subclavia_so_a_frente_entra(self):
        arteria = self.de("subclavian_artery_")
        funda = np.cumsum(arteria, axis=1) / np.maximum(arteria.sum(1, keepdims=True), 1)
        self.assertEqual(int((arteria & (funda <= .3) & self.m).sum()), 0)
        frente = (arteria & (funda > .5) & (np.abs(self.x - 32) < 5))[20:25]
        self.assertGreater((frente & self.m[20:25]).sum(), .6 * frente.sum())

    def test_atras_acaba_no_primeiro_musculo_e_nao_passa_de_um_centimetro_da_carotida(self):
        costas = dentro_e_fora(self.de("common_carotid_artery_"), 1)[0]

        def fundo(m, z0, z1):
            """Quanto o contorno passa para trás da carótida, na coluna dela."""
            return np.mean((costas - dentro_e_fora(m & (np.abs(self.x - 24) < 3), 1)[0])[z0:z1])
        self.assertAlmostEqual(fundo(self.m, 30, CRICOIDE), np.nanmean(costas) - 53, delta=1.5)
        self.assertAlmostEqual(fundo(contorno(*pescoco(prevertebral=None))[1], 30, CRICOIDE), 10.5, delta=1.5)
        self.assertAlmostEqual(fundo(self.m, ESTERNO + 1, 17), 2.5, delta=1.5)

        self.assertGreater(fundo(contorno(*pescoco(prevertebral=(Y > 47) & (Y < 58.5) & (X < 30)))[1], 30, CRICOIDE), 1.4)
        self.assertGreater(fundo(contorno(*pescoco(prevertebral=(Y > 47) & (Y < 57) & (X > 31) & (X < 45)))[1], 30, CRICOIDE), 9)

    def test_com_o_esofago_embaixo_da_fossa_o_fundo_fica_logo_atras_da_carotida(self):
        costas = np.nanmean(dentro_e_fora(self.de("common_carotid_artery_"), 1)[0])
        fundo = {}
        for x in (15, 3):
            m = contorno(*pescoco(prevertebral=None, esophagus=coluna(48, x, 5, 6)))[1]
            fundo[x] = costas - np.mean(dentro_e_fora(m & (np.abs(self.x - 25) < 2), 1)[0][30:CRICOIDE])
            canto = [np.nanmean(dentro_e_fora(m & (np.abs(self.x - a) < .8), 1)[0][30:CRICOIDE]) for a in (21.75, 26.25)]
            self.assertGreater(canto[0] - canto[1], 1, x)
        self.assertAlmostEqual(fundo[15], 2, delta=1.5)
        self.assertAlmostEqual(fundo[3], 10.5, delta=1.5)

    def test_a_veia_braquiocefalica_entra_mesmo_atras_da_carotida(self):
        veia = tubo(5.5, (0, 74, 14), (14, 56, 36), (19, 52, 36))
        self.assertGreater(parte(contorno(*pescoco(brachiocephalic_vein=veia))[1], veia), .45)

    def test_nada_fica_atras_do_escaleno_anterior(self):
        hu, mapa = pescoco(anterior_scalene=coluna(63, 38, 5, 5.5, 22))
        L, m, _ = contorno(hu, mapa)
        escaleno = self.de("anterior_scalene_", L=L)
        atras = np.logical_or.accumulate(escaleno[:, ::-1], axis=1)[:, ::-1]
        self.assertLess((m & atras).sum(), 10)
        self.assertTrue((m & (np.abs(self.x - 28) < 1.5) & (self.y[:, None] < 56))[30:CRICOIDE].any((1, 2)).all())
        ao_lado = m & (self.x > 45) & (self.x < 48)
        self.assertLess(np.abs(dentro_e_fora(ao_lado, 1)[0][22:25] - 60).max(), 1.6)

    def test_risco_escuro_e_rotulo_solto_nao_cortam_o_contorno(self):
        hu, mapa, x = self.hu.copy(), self.mapa.copy(), slice(FORMA[2] + 24, FORMA[2] + 26)
        risco = np.zeros(hu.shape, bool)
        risco[41:43, :, x] = self.m[41:43, :, x]
        hu[risco] = -700
        mapa[18:20, 40:42, x] = VALOR["anterior_scalene_right"]
        m = contorno(hu, mapa)[1]
        self.assertGreater(dice(m[40:44], self.m[40:44]), .98)
        self.assertTrue(self.m[18:20, 38:40, x].any())
        self.assertTrue((m[18:20, :, x] == self.m[18:20, :, x]).all())



    def test_na_frente_encosta_na_face_de_tras_da_clavicula_e_do_esternocleidomastoideo(self):
        musculo, osso = self.de("sternocleidomastoid_"), self.de("clavicula_")
        for z in range(ESTERNO + 5, CRICOIDE):
            for a in range(-43, -18, 3):
                faixa = np.abs(self.u - a) < 1.5
                parede = self.v[(musculo | osso)[z] & faixa].min()
                self.assertLess(abs(self.v[self.m[z] & faixa].max() - parede), 2.2, (z, a))

        m = contorno(*pescoco(sternocleidomastoid=ecm() & entre(25, FORMA[0])))[1]
        for x in (41, 45):
            ali = np.abs(self.x - x) < .8
            self.assertLess(np.abs(dentro_e_fora(m & ali, 1)[1] - dentro_e_fora(osso & ali, 1)[0])[20:24].max(), 2.2, x)
        m = contorno(*pescoco(clavicula=tubo(5.5, (14, 46, 63), (60, 46, 63))))[1]
        self.assertAlmostEqual(np.median([self.v[c & (np.abs(self.u + 2) < 1)].max() for c in m[36:CRICOIDE]]), 82.5, delta=2)

    def test_o_vao_por_dentro_da_clavicula_abre_aos_poucos(self):
        alto = [np.mean(dentro_e_fora(contorno(*pescoco(clavicula=clavicula(x)))[1] & (np.abs(self.x - 21) < 1.5), 1)[1][19:23]) for x in (28.5, 37.5)]
        self.assertAlmostEqual(alto[0], 84.5, delta=1.6)
        self.assertAlmostEqual(alto[1], 89.5, delta=1.6)

        m = contorno(*pescoco(clavicula=clavicula(37.5), sternocleidomastoid=ecm() & entre(27, FORMA[0])))[1]
        self.assertLess(np.max(dentro_e_fora(m & (np.abs(self.x - 21) < 1.5), 1)[1][19:26]), 87)

    def test_onde_a_tireoide_encosta_no_musculo_sobe_uma_ponta_entre_os_dois(self):
        bocio, lobo = coluna(78, 20, 9, 12, 28, 40), coluna(76, 29, 8, 5.5, 44, TIREOIDE)
        veia = tubo(5, (18, 70, 32), (40, 70, 32), (43, 70, 41), (65, 70, 41))
        L, m, _ = contorno(*pescoco(thyroid_gland=bocio | lobo, internal_jugular_vein=veia, sternocleidomastoid=ecm(-34)))
        musculo, tireoide = self.de("sternocleidomastoid_", L=L), self.de("thyroid_gland", L=L)
        z = slice(33, 38)
        canto = dentro_e_fora((musculo & (self.x < 37))[z], 1)[0]
        self.assertGreater((dentro_e_fora(m[z], 1)[1] - canto).min(), 2)
        self.assertLess((dentro_e_fora(m[z], 1)[1] - dentro_e_fora(tireoide[z], 1)[1]).max(), 1.6)
        self.assertLess(ndi.distance_transform_edt(musculo, sampling=SP)[m & musculo].max(), 4.6)
        junto = ndi.binary_dilation(self.de("internal_jugular_vein_", L=L), iterations=2)
        self.assertLess((m & tireoide & ~junto)[z].sum(), 10)

        adiante = m & np.logical_or.accumulate(tireoide, axis=1) & ~tireoide & ~junto
        self.assertGreater(dentro_e_fora(adiante[z], 2)[0].min(), 32 - 3.1)
        self.assertTrue(adiante[z].any())

        self.assertFalse((m & (self.x < 24) & (self.y[:, None] > 67))[45:CRICOIDE].any())

        m, quina = contorno(*pescoco(thyroid_gland=coluna(88, 14, 10, 5.5, 28, TIREOIDE)))[1], (82.5 + 48) / 2 ** .5
        self.assertLess(np.nanmax(dentro_e_fora(m & (self.x < 24), 1)[1][33:CRICOIDE]), quina + 1.6)

    def test_a_cauda_fica_meio_centimetro_abaixo_da_pele(self):
        ar = (self.v > 85) & (self.u > -13)
        hu = self.hu.copy()
        hu[36:, ar | ar[:, ::-1]] = AR
        m = contorno(hu, self.mapa)[1][36:]
        perto = ndi.distance_transform_edt(hu[36:] > -300, sampling=SP)[m].min()
        self.assertGreater(perto, 4.9)
        self.assertLess(perto, 6.5)



    def cauda(self, m, de=36, ate=CRICOIDE):
        """(fim, largura): até que u a cauda vai e quanto ela tem de espessura, em mm, em média dos cortes."""
        fim, largura = [], []
        for z in range(de, ate):
            fim.append(self.u[m[z]].max())
            meio = m[z] & (np.abs(self.u - fim[-1] + 9) < 1)
            largura.append(self.v[meio].max() - self.v[meio].min() + 1.5)
        return np.mean(fim), np.mean(largura)

    def test_a_cauda_tem_um_centimetro_ponta_redonda_e_acaba_alem_do_escaleno(self):
        fim, largura = self.cauda(self.m)
        ponta = self.u[self.de("anterior_scalene_")[40] & (np.abs(self.y[:, None] - 52) < 1.5)].max()
        self.assertAlmostEqual(fim - ponta, 17, delta=2)
        self.assertGreater(largura, 8)
        self.assertLess(largura, 15)
        for z in range(38, CRICOIDE):
            na_ponta = self.m[z] & (np.abs(self.u - self.u[self.m[z]].max() + 1) < .8)
            self.assertLess(self.v[na_ponta].max() - self.v[na_ponta].min(), .75 * largura, z)

    def test_a_cauda_acompanha_o_escaleno_mesmo_onde_o_rotulo_dele_mingua(self):
        medio, anterior = coluna(41, 57, 7, 5, 22), coluna(52, 47, 5, 5.5, 22)
        hu, mapa = pescoco(middle_scalene=medio, anterior_scalene=anterior)
        for m, x in ((mapa[:, :, FORMA[2]:], X), (mapa[:, :, FORMA[2] - 1::-1], X)):
            m[anterior & entre(43, FORMA[0]) & (x > 45.5)] = 0
        m = contorno(hu, mapa)[1]
        antes, depois = self.cauda(m, 36, 42)[0], self.cauda(m, 45)[0]
        self.assertAlmostEqual(antes - self.cauda(self.m)[0], 9 / 2 ** .5, delta=1.2)
        self.assertAlmostEqual(depois, antes, delta=1.2)

    def test_a_cauda_nao_da_a_volta_no_escaleno_medio(self):
        L, m, _ = contorno(*pescoco(middle_scalene=coluna(52, 50, 6, 5, 22)))
        medio = self.de("middle_scalene_", L=L)[40]
        alem = m[36:CRICOIDE] & (self.u > self.u[medio].max())
        self.assertTrue(alem.any((1, 2)).all())
        self.assertGreater(np.broadcast_to(self.v, alem.shape)[alem].min(), self.v[medio].max() - 2.5)

    def test_a_cauda_nasce_aos_poucos_no_alto_do_arco_da_subclavia(self):
        fora = dentro_e_fora(self.m, 2)[1]
        self.assertLess(fora[ARCO - 1], fora[ARCO + 10] - 6)
        self.assertLess(np.abs(np.diff(fora[ESTERNO + 1:CRICOIDE + 1])).max(), 4.6)
        self.assertGreater(fora[ARCO + 4:CRICOIDE + 1].min(), fora[CRICOIDE - 3] - .1)

    def test_a_divisa_com_o_iii_e_o_meio_entre_a_clavicula_e_a_primeira_costela(self):
        divisa = divisa_iii_iv(self.L)
        self.assertEqual(divisa.shape, (FORMA[0],))
        meio = (dentro_e_fora(self.de("clavicula_"), 2)[1] + dentro_e_fora(self.de("rib_right_1"), 2)[0]) / 2
        baixos = slice(ESTERNO + 1, ARCO - 1)
        em_mm = (divisa - FORMA[2]) * 1.5 + .75
        self.assertLess(np.abs(em_mm - meio)[baixos].max(), 4)
        dele = dentro_e_fora(self.m, 2)[1]
        self.assertLessEqual((dele - em_mm)[ESTERNO + 1:ARCO - 9].max(), 1.5)
        self.assertLess((dele - em_mm)[baixos].max(), 6.5)
        self.assertGreater(em_mm[CRICOIDE - 1], dele[CRICOIDE - 1] - 1.5)

        curta = (divisa_iii_iv(Lado(self.hu[:ARCO - 2], self.mapa[:ARCO - 2], SP, "right")) - FORMA[2]) * 1.5 + .75
        self.assertLess(np.abs(curta - meio[:ARCO - 2])[ESTERNO + 1:].max(), 4)



    def test_uma_peca_so_sem_furo_e_sem_degrau_entre_os_cortes(self):
        def confere(m):
            self.assertEqual(ndi.label(m, np.ones((3, 3, 3)))[1], 1)
            for c in m[m.any((1, 2))]:
                self.assertEqual((ndi.label(c)[1], ndi.label(~np.pad(c, 1))[1]), (1, 1))
            self.assertLess(salto(m), 5.01)
        confere(self.m)

        mapa, muro = self.mapa.copy(), (np.abs(self.u + 1) < 1.6) & (self.v > 60) & (self.v < 100)
        mapa[42:, muro] = mapa[47:49] = VALOR["scapula_right"]
        m = contorno(self.hu, mapa)[1]
        confere(m)
        self.assertEqual(cortes(m), (ESTERNO + 1, 46))
        self.assertGreater(dice(m[:38], self.m[:38]), .99)

    def test_rotulo_que_treme_entre_os_cortes_nao_faz_o_contorno_tremer(self):
        mapa, nome = self.mapa.copy(), VALOR["common_carotid_artery_right"]
        for z in np.flatnonzero(np.arange(FORMA[0]) // 4 % 2):
            dela = self.mapa[z] == nome
            mapa[z][dela] = 0
            mapa[z][np.roll(dela, -3, axis=1)] = nome
        mapa[ARCO + 6, 30:32, FORMA[2] + 30:FORMA[2] + 32] = VALOR["subclavian_artery_right"]
        _, m, notas = contorno(self.hu, mapa)
        self.assertLessEqual(np.ptp(dentro_e_fora(m, 2)[0][ARCO + 2:CRICOIDE - 1]), 1.5)
        self.assertEqual(notas["cortes"]["arco"], ARCO)

        hu, mapa = pescoco(anterior_scalene=coluna(63, 38, 5, 5.5, 22))
        antes = contorno(hu, mapa)[1][40]
        mapa[40][mapa[40] == VALOR["anterior_scalene_right"]] = 0
        self.assertLess((contorno(hu, mapa)[1][40] & ~antes).sum(), 25)

    def test_os_dois_lados_sao_espelho_e_o_recorte_nao_muda_o_contorno(self):
        self.assertTrue((contorno(self.hu, self.mapa, "left")[1] == self.m).all())
        corte = (slice(10, 45), slice(22, 70), slice(FORMA[2] + 5, FORMA[2] + 60))
        L, m, _ = contorno(self.hu, self.mapa, corte=corte)
        self.assertTrue((m[corte] == self.m[corte]).all())
        np.testing.assert_allclose(divisa_iii_iv(L), divisa_iii_iv(self.L)[10:45] - FORMA[2] - 5, atol=1e-6)



    def test_sem_a_carotida_a_borda_vem_da_parede_da_traqueia_ou_da_jugular(self):
        costas = dentro_e_fora(self.de("internal_jugular_vein_"), 1)[0][40]
        m, notas = self.sem("common_carotid_artery_")
        self.assertIn("sem a carótida comum: a parede da traqueia", notas["por dentro"])
        self.assertAlmostEqual(np.median(dentro_e_fora(m, 2)[0][28:CRICOIDE]), 9.5 + 4, delta=1.6)

        hu, mapa = pescoco(prevertebral=None, anterior_scalene=None, middle_scalene=None)
        _, m, notas = contorno(hu, self.fora(mapa, "common_carotid_artery_", "trachea"))
        self.assertIn("6 mm por dentro da jugular", notas["por dentro"])
        self.assertAlmostEqual(np.median(dentro_e_fora(m, 2)[0][28:CRICOIDE]), 32 - 5 - 6, delta=1.6)
        self.assertAlmostEqual(np.median(dentro_e_fora(m & (np.abs(self.x - 30) < 2), 1)[0][30:CRICOIDE]), costas - 6 - 10.5, delta=1.6)

    def test_sem_a_subclavia_o_arco_fica_a_uma_altura_fixa(self):
        m, notas = self.sem("subclavian_artery_")
        self.assertIn("sem a artéria subclávia", notas["arco"])
        self.assertEqual(notas["cortes"]["arco"], ESTERNO + 1 + 16)
        self.assertGreater(dice(m, self.m), .85)

    def test_sem_a_clavicula_ou_a_costela_o_osso_sai_da_imagem(self):
        calcio = tubo(3, (38, 66, 43), (38, 66, 43.1))
        encostada = tubo(5.5, (18, 84, 16), (22, 77.5, 44), (32, 56, 90))
        for osso, nome, chave in ((clavicula(), "clavicula_", "clavícula"), (clavicula(), "rib_*", "divisa"), (encostada, "clavicula_", "clavícula")):
            hu, mapa = pescoco(cartilagem=calcio, clavicula=osso)
            certo = contorno(hu, mapa)[1]
            L, m, notas = contorno(hu, self.fora(mapa, nome))
            self.assertIn(chave, notas)
            self.assertLess((m & (L.hu > 300) & ~np.concatenate([calcio[:, :, ::-1], calcio], 2)).sum(), 40, nome)
            self.assertGreater(parte(m, calcio), .8, nome)
            self.assertGreater(dice(m, certo), .93, nome)

    def test_sem_a_clavicula_a_arteria_maior_que_o_rotulo_nao_e_osso(self):
        hu, mapa = self.hu.copy(), self.fora(self.mapa, "clavicula_")
        dela, miolo = coluna(62, 24, 3.6, 3.6), coluna(62, 24, 2, 2)
        hu[np.concatenate([dela[:, :, ::-1], dela], 2)] = 350
        casca = dela & ~miolo
        mapa[np.concatenate([casca[:, :, ::-1], casca], 2)] = 0
        self.assertGreater(parte(contorno(hu, mapa)[1], dela), .65)

    def test_sem_a_rede_do_pescoco_a_veia_e_os_musculos_saem_da_imagem(self):


        alto, x = entre(38, FORMA[0]), np.abs(X - 36.5) < 8.5
        linfonodo, confluencia, fino = tubo(6, (32, 65, 46), (32, 65, 46.1)), coluna(62, 44, 8, 9, 15, 23), (np.abs(V - 78.5) < 4) & (U > -18) & (U < -8) & alto
        hu, mapa = pescoco(linfonodo=linfonodo | confluencia, fino=fino, vertebrae_T1=coluna(32, 0, 16, 15) | (np.abs(Y - 63) < 3) & x & alto,
                           anterior_scalene=(np.abs(Y - 52) < 5) & x & entre(22, FORMA[0]))
        certo = contorno(hu, mapa)[1]
        _, m, notas = contorno(hu, self.fora(mapa, *REDE))
        self.assertIn("conferir corte a corte", notas["provisório"])
        self.assertIn("a jugular", notas["faltam"])
        self.assertGreater(dice(m, certo), .85)
        self.assertGreater(parte(m, tubo(5, (18, 70, 32), (65, 70, 32)), ESTERNO + 3), .97)
        self.assertGreater(parte(m, linfonodo), .8)
        self.assertGreater(parte(m, confluencia), .95 * parte(certo, confluencia))
        self.assertLess(parte(m, fino, 40), .2)
        self.assertLess(parte(m, (np.abs(Y - 58.5) < 1.5) & (X > 31.5) & (X < 37), 41), .1)
        self.assertLess(parte(m, ecm() & (V > 84.5)), .02)
        self.assertLess(salto(m), 5.01)

    def test_sem_rotulo_a_jugular_e_o_vaso_que_corre_ao_lado_da_carotida(self):


        veia, solta = tubo(5, (18, 70, 32), (33, 70, 32), (38, 71, 20.5), (65, 71, 20.5)), tubo(4.5, (38, 72, 27), (46, 83, 17.5), (56, 83, 17.5))
        hu, mapa = pescoco(internal_jugular_vein=veia, brachiocephalic_vein=None, thyroid_gland=None, solta=solta, cartilagem=coluna(90, 23, 3, 3),
                           vizinha=tubo(4, (8, 95, 62), (65, 95, 62)), clavicula=clavicula(40))
        m = contorno(hu, self.fora(mapa, *REDE))[1]
        for corte in range(ESTERNO + 5, CRICOIDE + 1):
            self.assertGreater((m[corte, :, FORMA[2]:] & veia[corte]).sum(), .8 * veia[corte].sum(), corte)
        self.assertLess(parte(m, solta & (X < 18), 47), .05)

        hu, mapa = pescoco(internal_jugular_vein=veia, brachiocephalic_vein=None, thyroid_gland=None)
        mapa = self.fora(mapa, *REDE)
        com_rotulo, falha = mapa.copy(), hu.copy()
        com_rotulo[:, :, FORMA[2]:][veia & entre(18, 44)] = VALOR["brachiocephalic_vein_right"]
        falha[:, :, FORMA[2]:][veia & entre(42, 46)] = 40
        self.assertGreater(parte(contorno(hu, com_rotulo)[1], veia, 38), .8)
        self.assertGreater(parte(contorno(falha, mapa)[1], veia, 49), .8)

        hu, mapa = pescoco(internal_jugular_vein=veia, brachiocephalic_vein=None, thyroid_gland=None, pedaco=tubo(3.5, (8, 50, 22), (65, 50, 22)))
        self.assertGreater(parte(contorno(hu, self.fora(mapa, *REDE))[1], veia, 38), .8)

    def frente(self, m, de=-34, ate=-14):
        """O v da frente do contorno, em mm, mediana dos cortes acima da clavícula, na faixa do esternocleidomastoideo."""
        return np.median([self.v[c & (self.u > de) & (self.u < ate) & (np.abs(self.u - a) < 1)].max() for c in m[36:CRICOIDE] for a in range(de + 2, ate - 1, 3)])

    def test_sem_o_musculo_no_mapa_nem_na_imagem_a_frente_fica_a_uma_distancia_do_vaso(self):


        for contraste, v, meia, de, esperado in ((True, 92, 3, -45, 71.5 + 5), (False, 106, 4, -45, 64.4 + 16), (False, 96.5, 3.5, -29, 100 - 7.5)):
            veia = tubo(5, (18, 60, 34), (65, 60, 34)) if contraste else tubo(5, (18, 70, 32), (65, 70, 32))
            hu, mapa = pescoco(sternocleidomastoid=None, internal_jugular_vein=veia, peitoral=(np.abs(V - v) < meia) & (U > de) & (U < 5),
                               pedaco=tubo(4, (40, 70, 46), (42, 70, 46)))
            if not contraste:
                veias = ("internal_jugular_vein_", "brachiocephalic_vein_")
                hu[np.isin(mapa, self.L.valores(*veias))] = CARNE
                mapa = self.fora(mapa, *veias)
            m = contorno(hu, self.fora(mapa, *REDE))[1]
            self.assertAlmostEqual(self.frente(m), esperado, delta=2, msg=v)
            self.assertGreater(parte(m, veia, ESTERNO + 3), .9, v)

    def test_sem_o_rotulo_do_esternocleidomastoideo_a_frente_e_a_face_dele_na_imagem(self):

        hu, mapa = pescoco(sternocleidomastoid=ecm() & entre(25, FORMA[0]), fino=(np.abs(V - 80) < 2.6) & (U > -38) & (U < -14) & entre(28, FORMA[0]))
        certo, (_, m, notas) = contorno(hu, mapa)[1], contorno(hu, self.fora(mapa, "sternocleidomastoid_"))
        self.assertIn("provisório", notas)
        self.assertAlmostEqual(self.frente(m), self.frente(certo), delta=2.3)
        self.assertGreater(dice(m, certo), .9)
        alto = [dentro_e_fora(q & (np.abs(self.x - 45) < 2.3), 1)[1][19:23] for q in (m, certo)]
        self.assertLess(np.abs(alto[0] - alto[1]).max(), 1.6)

        hu, mapa = pescoco(sternocleidomastoid=(np.abs(V - 80.4) < 2.3) & (U > -48) & (U < -14) & entre(17, FORMA[0]),
                           fino=(np.abs(V - 75.2) < 2.8) & (U > -26) & (U < -10) & entre(17, FORMA[0]))
        certo, m = contorno(hu, mapa)[1], contorno(hu, self.fora(mapa, *REDE))[1]
        self.assertAlmostEqual(self.frente(m, -26), self.frente(certo, -26), delta=1.1)

        alto = (U > -60) & (U < 5) & entre(34, FORMA[0])
        hu, mapa = pescoco(sternocleidomastoid=(np.abs(V - 81.25) < 2.75) & (U > -48) & (U < -14) & entre(17, FORMA[0]), peitoral=(V > 84.5) & (V < 92.1) & alto)
        ar = (V > 92.1) & alto
        hu[np.concatenate([ar[:, :, ::-1], ar], 2)] = AR
        certo, m = contorno(hu, mapa)[1], contorno(hu, self.fora(mapa, "sternocleidomastoid_"))[1]
        self.assertAlmostEqual(self.frente(m), self.frente(certo), delta=2.1)

    def test_sem_o_escaleno_anterior_a_cauda_se_mede_da_carotida(self):
        m, notas = self.sem("anterior_scalene_")
        self.assertIn("34 mm além da carótida", notas["escaleno"])
        self.assertAlmostEqual(self.cauda(m)[0], (24 - 62) / 2 ** .5 + 34, delta=1.5)
        self.assertLess((m & self.de("anterior_scalene_")).sum(), .15 * self.de("anterior_scalene_")[:CRICOIDE + 1].sum())

        hu, mapa = pescoco(anterior_scalene=None)
        funda = contorno(hu, mapa)[1] & (np.abs(self.y[:, None] - 54) < 1) & (self.x < 45)
        self.assertAlmostEqual(np.median(dentro_e_fora(funda, 2)[1][34:40]), 24 - 3.6 - .7 + 18, delta=1.6)

    def test_estrutura_que_falta_nao_derruba_e_fica_anotada(self):
        m, notas = self.sem("trachea", "thyroid_gland")
        self.assertIn("a tireoide, a traqueia", notas["faltam"])
        self.assertGreater(dice(m, self.m), .95)

    def test_sem_referencia_nenhuma_sai_vazio_com_o_motivo(self):
        m, notas = self.sem("sternocleidomastoid_", "anterior_scalene_", "internal_jugular_vein_", "common_carotid_artery_")
        self.assertFalse(m.any())
        self.assertIn("sem carótida", notas["vazio"])
        L, m, notas = contorno(self.hu[:ESTERNO + 1], self.mapa[:ESTERNO + 1])
        self.assertFalse(m.any())
        self.assertIn("não há corte", notas["vazio"])
        self.assertIsNone(divisa_iii_iv(L))
        m, notas = self.sem("sternum", "clavicula_")
        self.assertFalse(m.any())
        self.assertIn("sem esterno", notas["vazio"])


if __name__ == "__main__":
    unittest.main()
