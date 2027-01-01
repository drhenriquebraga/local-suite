"""Os níveis I, II e III da axila por código e a montagem dos cinco, num tórax inventado."""
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "tools"), str(RAIZ / "app"), str(RAIZ / "forge" / "app"), str(RAIZ / "forge" / "treino" / "ctv")]

import numpy as np
from scipy import ndimage as ndi

import projetos
import radai_axila_niveis as Q
from niveis_axila import lados
from orgaos import VALOR
from test_forge_axila import SP, torax

QUEM = dict(pulmao="lung_upper_lobe", escapula="scapula", clavicula="clavicula", maior="pectoralis_major", menor="pectoralis_minor", latissimo="latissimus_dorsi", subescapular="subscapularis",
            arteria="subclavian_artery")


def corpo(t):
    """(TC, mapa de órgãos) com o meio tórax espelhado: os dois lados são iguais."""
    meios = []
    for lado in ("left", "right"):
        m = np.zeros(t["hu"].shape, np.uint8)
        for nome, chave in QUEM.items():
            m[t[nome]] = VALOR[f"{chave}_{lado}"]
        for n, c in t["costelas"].items():
            m[c] = VALOR[f"rib_{lado}_{n}"]
        m[t["cartilagens"]], m[t["esterno"]] = VALOR["costal_cartilages"], VALOR["sternum"]
        meios.append(m)
    return np.concatenate([t["hu"][:, :, ::-1], t["hu"]], 2), np.concatenate([meios[0][:, :, ::-1], meios[1]], 2)


def cortes(m):
    z = np.flatnonzero(m.any((1, 2)))
    return int(z[0]), int(z[-1])


class DoTronco(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = torax()
        cls.hu, cls.mapa = corpo(cls.t)
        cls.notas, cls.r = {}, {}
        for lado in ("right", "left"):
            cls.r[lado] = cls.rodar(lado, cls.notas.setdefault(lado, {}))
        cls.meio = cls.hu.shape[2] // 2

    @classmethod
    def rodar(cls, lado, notas, quarta=False, base_iv=None):
        inteiro = Q.Lado(cls.hu, cls.mapa, SP, lado)
        m = Q.marcos_do_tronco(inteiro)
        tronco = Q.Lado(cls.hu, cls.mapa, SP, lado, Q.recorte_do_tronco(inteiro, m))
        tronco.base_iv = base_iv
        return {k: tronco.volta(v) for k, v in Q.niveis_do_musculo(tronco, m, notas, None, Q.borda_da_costela(inteiro, 4) if quarta else None).items()}

    def test_cada_nivel_e_uma_peca_sem_osso_pulmao_nem_musculo(self):
        fora = np.isin(self.mapa, [VALOR[n] for n in "lung_upper_lobe_right scapula_right clavicula_right latissimus_dorsi_right subscapularis_right sternum costal_cartilages".split()]
                       + [VALOR[f"rib_right_{n}"] for n in range(1, 8)])
        maior = self.mapa == VALOR["pectoralis_major_right"]
        for k, m in self.r["right"].items():
            self.assertGreater(m.sum() * SP.prod() / 1000, 2, k)
            self.assertEqual(ndi.label(m, np.ones((3, 3, 3)))[1], 1, k)
            self.assertEqual(int((m & fora).sum()), 0, k)

            self.assertLessEqual((m & maior).sum(), .06 * m.sum() if k == 2 else 0, k)
            for z in np.flatnonzero(m.any((1, 2))):
                self.assertEqual(ndi.label(~np.pad(m[z], 1))[1], 1, f"furo no nível {k}, corte {z}")

    def test_o_interpeitoral_e_o_menor_inteiro_ficam_no_ii(self):
        um, dois, tres = (self.r["right"][k] for k in (1, 2, 3))
        c = self.notas["right"]["cortes"]
        menor = self.mapa == VALOR["pectoralis_minor_right"]
        menor[:c["base"]] = menor[c["topo"] + 1:] = False
        self.assertGreater((menor & dois).sum(), .97 * menor.sum())
        self.assertFalse((menor & (um | tres)).any())

        meio = np.concatenate([np.zeros_like(self.t["menor"])[:, :, ::-1], ndi.binary_dilation(self.t["menor"], np.ones((1, 5, 1))) & ndi.binary_dilation(self.t["maior"], np.ones((1, 5, 1)))
                               & ~self.t["menor"] & ~self.t["maior"]], 2)
        meio[:68] = meio[80:] = False
        self.assertGreater(meio.sum(), 50)
        self.assertGreater((meio & dois).sum(), .6 * meio.sum())

    def test_alturas_vem_do_coracoide_e_do_fim_do_menor(self):
        c, r = self.notas["right"]["cortes"], self.r["right"]
        self.assertAlmostEqual(cortes(r[2])[1] * SP[0], self.t["ponta"][0] - Q.TOPO_MM, delta=3)
        self.assertLess(cortes(r[1])[1], cortes(r[2])[1] - 2)
        self.assertLessEqual(abs(cortes(r[1])[0] - cortes(r[2])[0]), 1)
        self.assertLessEqual(abs(cortes(r[2])[0] - c["base"]), 1)
        self.assertGreater(cortes(r[3])[0], cortes(r[2])[0] + 10)

    def test_o_i_fica_por_fora_e_o_iii_por_dentro_do_ii(self):
        r = self.r["right"]
        for z in range(*cortes(r[1])):
            x = [np.nonzero(r[k][z])[1].mean() for k in (2, 1)]
            self.assertLess(x[0], x[1], z)
        for z in range(*cortes(r[3])):
            self.assertLess(np.nonzero(r[3][z])[1].mean(), np.nonzero(r[2][z])[1].mean(), z)

    def test_o_fundo_do_i_nao_encosta_no_musculo_de_tras(self):
        tras = np.isin(self.mapa, [VALOR["subscapularis_right"], VALOR["latissimus_dorsi_right"]])
        d = ndi.distance_transform_edt(~tras, sampling=SP)
        self.assertGreater(d[self.r["right"][1]].min(), Q.MUSCULO_MM - 2)

    def test_os_dois_lados_saem_iguais(self):
        for k in (1, 2, 3):
            a, b = self.r["right"][k], self.r["left"][k][:, :, ::-1]
            self.assertGreater(2 * (a & b).sum() / (a.sum() + b.sum()), .98, k)

    def test_o_iii_sobe_ate_encontrar_o_iv(self):
        alto = cortes(self.r["right"][2])[1]
        for acima, o_ii, sobe in ((1, 1, True), (5, 0, True), (30, 0, False)):
            notas = {}
            with mock.patch.object(Q, "SOBE_JUNTO_MM", 2 * SP[0]):
                r = self.rodar("right", notas, base_iv=alto + acima)
            self.assertEqual(cortes(r[2])[1] - alto, o_ii, acima)
            self.assertEqual("topo do III" in notas, sobe, acima)

    def test_o_limite_dos_atlas_so_desce_o_i(self):
        r = self.rodar("right", {}, quarta=True)
        self.assertGreaterEqual(cortes(self.r["right"][1])[0], cortes(r[1])[0])
        self.assertEqual(cortes(self.r["right"][2])[0], cortes(r[2])[0])
        baixo = Q.borda_da_costela(Q.Lado(self.hu, self.mapa, SP, "right"), 4)
        self.assertAlmostEqual(baixo, 235 - 22 * 4 - .28 * 90 - 6, delta=8)


class DaParedeDaMamaEDaReserva(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hu, cls.mapa = corpo(torax())

    def rodar(self, mapa, lado="right"):
        notas = {}
        with mock.patch("radai_axila_iv.nivel_4", side_effect=ValueError("fora deste teste")), mock.patch("radai_axila_mamaria.mamaria_interna", side_effect=ValueError("fora deste teste")):
            return Q.um_lado(self.hu, mapa.copy(), SP, lado, notas=notas), notas["avisos"]

    def test_os_niveis_se_encostam_e_param_fora_do_arco_da_parede(self):
        r, _ = self.rodar(self.mapa)
        inteiro = Q.Lado(self.hu, self.mapa, SP, "right")
        fora = inteiro.volta(Q.arco_da_parede(inteiro, SP) > 0)
        for a, b in ((1, 2), (2, 3)):
            self.assertFalse((r[a] & r[b]).any())
            self.assertGreater((ndi.binary_dilation(r[a]) & r[b]).sum(), 50, (a, b))
        for k in (1, 2, 3):
            self.assertGreater((r[k] & fora).sum(), .97 * r[k].sum(), k)

    def test_a_mama_nao_muda_nivel_nenhum(self):
        antes, _ = self.rodar(self.mapa)
        mapa = self.mapa.copy()
        mama = np.zeros(mapa.shape, bool)
        mama[:, :, int(np.percentile(np.nonzero(antes[1])[2], 70)):] = True
        mama &= mapa == 0
        mapa[mama] = VALOR["breast_right"]
        depois, avisos = self.rodar(mapa)
        self.assertGreater((depois[1] & mama).sum(), 100)
        for k in antes:
            np.testing.assert_array_equal(antes[k], depois[k], str(k))
        self.assertFalse(any("mama" in a for a in avisos))

    def test_sem_o_peitoral_menor_os_tres_saem_com_aviso(self):
        inteiro, avisos = self.rodar(self.mapa)
        self.assertFalse(any("estimadas" in a for a in avisos))
        for some, como in ((("right",), "pelo outro lado, espelhado"), (("right", "left"), "pelas costelas e pelo coracoide")):
            mapa = self.mapa.copy()
            mapa[np.isin(mapa, [VALOR[f"pectoralis_minor_{l}"] for l in some])] = 0
            r, avisos = self.rodar(mapa)
            with self.subTest(como):
                self.assertTrue(all(r[k].any() for k in (1, 2, 3)))
                self.assertTrue(any(a.startswith("Níveis I a III do lado direito") and como in a for a in avisos), avisos)


class DoConjunto(unittest.TestCase):
    """Os níveis em blocos: o III e o IV têm a clavícula na frente e a 1ª costela atrás do vão entre eles; a mama cobre a ponta de fora do I, a traqueia e o esôfago por dentro do IV."""
    TRAQUEIA_MM, ESOFAGO_MM = 7.0, 5.0

    @classmethod
    def setUpClass(cls):
        forma = (40, 60, 110)
        cls.mapa, caixa = np.zeros(forma, np.uint8), lambda z, y, x: np.s_[slice(*z), slice(*y), slice(*x)]
        cls.onde = dict(trachea=caixa((0, 40), (20, 32), (0, 10)), esophagus=caixa((0, 40), (10, 18), (4, 12)), clavicula_right=caixa((15, 40), (40, 48), (20, 42)),
                        rib_right_1=caixa((15, 40), (14, 24), (34, 60)), breast_right=caixa((0, 14), (20, 50), (90, 110)))
        for nome, j in cls.onde.items():
            cls.mapa[j] = VALOR[nome]
        blocos = {1: ((2, 24), (18, 40), (78, 98)), 2: ((6, 27), (24, 40), (62, 80)), 3: ((16, 27), (26, 40), (44, 62)), 4: ((18, 38), (22, 40), (16, 38)), 5: ((4, 20), (30, 36), (12, 18))}
        cls.niveis = {}
        for k, b in blocos.items():
            cls.niveis[k] = np.zeros(forma, bool)
            cls.niveis[k][caixa(*b)] = True
        longe = lambda *nomes: ndi.distance_transform_edt(~np.isin(cls.mapa, [VALOR[n] for n in nomes]), sampling=SP)
        cls.traqueia, cls.esofago = longe("trachea"), longe("esophagus")
        cls.osso, cls.mama = np.isin(cls.mapa, [VALOR["clavicula_right"], VALOR["rib_right_1"]]), cls.mapa == VALOR["breast_right"]
        perto = (cls.traqueia <= cls.TRAQUEIA_MM) | (cls.esofago <= cls.ESOFAGO_MM)
        cls.niveis[4] &= ~perto & ~cls.osso
        L = Q.Lado(np.zeros(forma, np.int16), cls.mapa, SP, "right")
        tudo = tuple(slice(0, n) for n in forma)
        L.fossa = types.SimpleNamespace(J=tudo, fora=cls.osso | perto)
        tronco = types.SimpleNamespace(cx=tudo, duro=cls.osso | perto, linha=np.zeros(forma, bool))
        cls.notas = {}
        cls.r = Q.conjunto(L, tronco, {k: m.copy() for k, m in cls.niveis.items()}, cls.notas)

    def test_o_iii_e_o_iv_se_encostam_em_todo_corte_que_dividem(self):
        dois = [z for z in range(40) if self.r[3][z].any() and self.r[4][z].any()]
        self.assertEqual(len(dois), 9)
        for z in dois:
            self.assertFalse((ndi.binary_dilation(self.niveis[3][z], iterations=2) & self.niveis[4][z]).any())
            self.assertTrue((ndi.binary_dilation(self.r[3][z]) & self.r[4][z]).any(), z)
        self.assertEqual(self.notas["conjunto"]["cortes_em_contato"], 9)

    def test_nenhum_voxel_se_repete_e_do_i_ao_iv_ha_uma_peca_so(self):
        self.assertEqual(int(sum(m.astype(int) for m in self.r.values()).max()), 1)
        self.assertEqual(ndi.label(self.r[1] | self.r[2] | self.r[3] | self.r[4])[1], 1)
        np.testing.assert_array_equal(self.r[5], self.niveis[5] & ~self.niveis[4])

    def test_as_barreiras_ficam_de_pe(self):
        cadeia = self.r[1] | self.r[2] | self.r[3] | self.r[4]
        self.assertGreater(self.traqueia[cadeia].min(), self.TRAQUEIA_MM)
        self.assertGreater(self.esofago[cadeia].min(), self.ESOFAGO_MM)
        self.assertEqual(int((cadeia & self.osso).sum()), 0)

    def test_a_mama_nao_tira_nada_do_i(self):
        na_mama = self.niveis[1] & self.mama
        self.assertGreater(na_mama.sum(), 500)
        self.assertTrue(self.r[1][na_mama].all())

    def test_nenhum_nivel_ganha_corte(self):
        for k in (1, 2, 3, 4):
            self.assertEqual(cortes(self.r[k]), cortes(self.niveis[k]), k)

    def test_o_i_acaba_embaixo_em_ponta(self):
        m = np.zeros((20, 40, 40), bool)
        m[3:, 5:30, 8:20] = True
        area, cheio = Q.afinado(m, SP).sum((1, 2)), 3 + round(Q.AFINA_MM / SP[0])
        self.assertTrue(np.all(np.diff(area[3:cheio + 1]) > 0))
        self.assertLess(area[3], .5 * area[cheio])
        self.assertEqual(int(area[cheio]), int(m[cheio].sum()))
        self.assertEqual(int(area[2]), 0)


class DaBordaDeDentro(unittest.TestCase):
    """Uma parede plana e um nível cuja borda de dentro entra e sai a cada quatro cortes."""
    @classmethod
    def setUpClass(cls):
        z, y, x = np.ogrid[:40, :30, :80]
        cls.s = np.broadcast_to(np.arange(80) * SP[2], (30, 80))
        cls.linha = (y >= 11) & (y <= 12) & (z >= 0) & (x >= 0)
        cls.dente = 30 + 12 * (z // 4 % 2)
        cls.tudo = (y >= 11) & (y <= 16) & (x >= cls.dente) & (x < 70)

    def borda(self, m):
        return np.array([np.flatnonzero(c.any(0))[0] for c in m])

    def test_a_borda_anda_devagar_e_a_espessura_nao_muda(self):
        r = Q.borda_continua(self.tudo, self.s, self.linha, np.broadcast_to(np.arange(80) >= 46, self.tudo.shape), SP)
        self.assertEqual(int(np.abs(np.diff(self.borda(self.tudo))).max()), 12)
        self.assertLessEqual(int(np.abs(np.diff(self.borda(r))).max()), 2)
        self.assertEqual(int((r & ~self.tudo & ~self.linha).sum()), 0)
        np.testing.assert_array_equal(r[:, :, 46:], self.tudo[:, :, 46:])

    def test_a_ponta_estreita_sai_e_o_peitoral_menor_fica(self):
        y, x = np.ogrid[:30, :80]
        m = np.broadcast_to((y >= 11) & (y <= 16) & (x >= 40) & (x < 70), self.tudo.shape).copy()
        m[18:21, 11:14, 15:40] = True
        ponta = m & (np.arange(80) < 30)
        self.assertEqual(int((Q.borda_continua(m, self.s, self.linha, np.zeros_like(m), SP) & ponta).sum()), 0)
        self.assertTrue(Q.borda_continua(m, self.s, self.linha, ponta, SP)[ponta].all())

    def test_o_que_nao_pode_entrar_nao_entra(self):
        linha = self.linha.copy()
        linha[:, :, 34:37] = False
        r = Q.borda_continua(self.tudo, self.s, linha, np.zeros_like(self.tudo), SP)
        self.assertEqual(int((r & ~self.tudo)[:, :, 34:37].sum()), 0)


class DosCinco(unittest.TestCase):
    def setUp(self):
        forma = (12, 10, 20)
        self.hu, self.mapa = np.zeros(forma, np.int16), np.zeros(forma, np.uint8)
        self.mapa[:, :, 9:11] = VALOR["sternum"]

    def rodar(self, tronco, quatro, cinco):
        falso = types.ModuleType("radai_axila_iv"), types.ModuleType("radai_axila_mamaria")
        falso[0].nivel_4, falso[0].divisa_iii_iv, falso[1].mamaria_interna = quatro, lambda L: None, cinco
        marcos = dict(coracoide=np.zeros(3), coracoide_no_campo=False, base=0.0)
        with mock.patch.dict(sys.modules, radai_axila_iv=falso[0], radai_axila_mamaria=falso[1]), mock.patch.object(Q, "marcos_do_tronco", lambda L: marcos), \
                mock.patch.object(Q, "recorte_do_tronco", lambda L, m: L.cx), mock.patch.object(Q, "niveis_do_musculo", tronco):
            return Q.dos_dois_lados(self.hu, self.mapa, SP)

    @staticmethod
    def faixa(L, a, b):
        m = np.zeros(L.img.shape, bool)
        m[a:b, 2:6, 13:18] = True
        return m

    def test_um_nivel_que_falha_vira_aviso_e_os_outros_saem(self):
        def quebra(L, notas):
            raise ValueError("sem cricoide")
        m, notas = self.rodar(lambda L, *a: {1: self.faixa(L, 0, 2), 2: self.faixa(L, 2, 4), 3: self.faixa(L, 4, 6)}, quebra, lambda L, n, fim: self.faixa(L, 8, 10))
        for metade in lados(m, self.mapa).values():
            self.assertEqual(set(np.unique(metade)), {0, 1, 2, 3, 5})
        for lado, qual in (("right", "direito"), ("left", "esquerdo")):
            self.assertTrue(any(f"Nível IV do lado {qual}: não se formou" in a and "cricoide" in a for a in notas[lado]["avisos"]))
            self.assertTrue(any("acaba antes do coracoide" in a for a in notas[lado]["avisos"]))

    def test_nenhum_voxel_fica_em_dois_niveis_e_o_vazio_e_dito(self):
        m, notas = self.rodar(lambda L, *a: {1: self.faixa(L, 0, 4), 2: self.faixa(L, 2, 6), 3: self.faixa(L, 0, 0)}, lambda L, n: self.faixa(L, 5, 9), lambda L, n, fim: self.faixa(L, 9, 11))
        self.assertEqual([int(v) for v in m[:, 3, 15]], [1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 0])
        self.assertTrue(any(a.startswith("Nível III do lado direito: não se formou") for a in notas["right"]["avisos"]))

    def test_o_que_foi_suposto_chega_aos_avisos_da_tela(self):
        def quatro(L, notas):
            notas.update({"provisório": "sem os músculos do pescoço no mapa", "atlas": "não vai à tela", "altura_mm": 30.0})
            return self.faixa(L, 5, 9)

        def cinco(L, notas, fim):
            notas["vasos"] = "não aparecem nos cortes 3 a 9"
            return self.faixa(L, 9, 11)
        _, notas = self.rodar(lambda L, *a: {1: self.faixa(L, 0, 2), 2: self.faixa(L, 2, 4), 3: self.faixa(L, 4, 5)}, quatro, cinco)
        for lado, qual in (("right", "direito"), ("left", "esquerdo")):
            self.assertIn(f"Nível IV do lado {qual}: sem os músculos do pescoço no mapa.", notas[lado]["avisos"])
            self.assertIn(f"Mamária interna do lado {qual}: não aparecem nos cortes 3 a 9.", notas[lado]["avisos"])
            self.assertFalse(any("não vai à tela" in a for a in notas[lado]["avisos"]))


class NoProjeto(unittest.TestCase):

    def test_os_cinco_niveis_abrem_com_o_rascunho_e_o_interpeitoral_saiu(self):
        d = projetos.PROJETOS["ctv_axila"]
        self.assertEqual([e["id"] for e in d["estruturas"]], [Q.NIVEIS[k] for k in range(1, 6)])
        self.assertEqual([e["valor"] for e in d["estruturas"]], [1, 2, 3, 4, 5])
        for e in d["estruturas"]:
            self.assertEqual(e["rascunho"]["arquivos"], {"niveis.nii.gz": [e["valor"]]})
        self.assertIn("interpeitoral", d["aposentadas"])
        self.assertIn("interpeitoral", d["estruturas"][1]["ajuda"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
