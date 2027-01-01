"""As peças que se somam ao alvo da pelve, no app e na Forja: encaixe sem reta, sem vão, sem invadir o que não é alvo."""
import sys
import unittest
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "forge" / "treino" / "ctv")]

import numpy as np
from scipy import ndimage as ndi

import radai_pelve_soma as S
import soma as forja

MM = (3.0, 2.0, 2.0)
FORMA = (110, 110, 130)


def tubo(z0, z1, y, x, r):
    zz, yy, xx = np.ogrid[tuple(slice(0, n) for n in FORMA)]
    return (zz >= z0) & (zz < z1) & (((yy - y) * 2.0) ** 2 + ((xx - x) * 2.0) ** 2 <= r * r)


def pelve():
    """Pelve inventada: alvo em ferradura arredondada, ilíacas e femorais retas, sacro, bacia e a pele em volta."""
    ct = np.full(FORMA, -1000, np.int16)
    corpo = tubo(0, 110, 55, 65, 104)
    ct[corpo] = -100
    vazio = np.zeros(FORMA, bool)
    org = {k: vazio.copy() for k in ("sacrum", "hip_left", "hip_right", "femur_left", "femur_right", "spine", "iliopsoas_left", "iliopsoas_right",
                                     "urinary_bladder", "small_bowel", "colon", "duodenum", "prostate")}
    org["sacrum"] = tubo(50, 80, 88, 65, 18)
    org["spine"] = tubo(80, 110, 80, 65, 20)
    org["hip_right"] = tubo(20, 85, 60, 24, 14)
    org["hip_left"] = tubo(20, 85, 60, 106, 14)
    org["iliopsoas_right"] = tubo(40, 110, 58, 40, 12)
    org["iliopsoas_left"] = tubo(40, 110, 58, 90, 12)
    org["urinary_bladder"] = tubo(40, 56, 40, 65, 20)
    vaso = dict(D=tubo(48, 105, 44, 44, 7), E=tubo(48, 105, 44, 86, 7))
    for l, lado in (("D", "right"), ("E", "left")):
        org["iliac_artery_" + lado], org["iliac_vena_" + lado] = vaso[l].copy(), vaso[l].copy()
    femoral = tubo(20, 48, 44, 44, 7) | tubo(20, 48, 44, 86, 7)
    for m in (*org.values(), femoral):
        ct[m] = 45
    for k in ("sacrum", "spine", "hip_left", "hip_right"):
        ct[org[k]] = 400
    reto = tubo(18, 60, 72, 65, 16)
    ct[reto | tubo(4, 18, 72, 65, 14)] = 40
    alvo = ndi.gaussian_filter((tubo(24, 78, 66, 65, 40) & ~org["urinary_bladder"] & ~org["sacrum"]).astype(np.float32), 1.5) > .5
    alvo &= ~(org["sacrum"] | org["urinary_bladder"] | org["iliopsoas_left"] | org["iliopsoas_right"])
    rede = np.zeros(FORMA, np.uint8)
    for v, l in ((1, "D"), (2, "E")):
        perto = ndi.distance_transform_edt(~vaso[l], sampling=MM) <= 7
        for z0, z1, base in ((48, 82, 2), (82, 105, 0)):
            faixa = np.zeros(FORMA, bool)
            faixa[z0:z1] = True
            rede[perto & faixa & ~org["iliopsoas_left"] & ~org["iliopsoas_right"]] = base + v
    marcos = dict(promontorio=80, lados=dict(D=dict(fim_da_externa=48), E=dict(fim_da_externa=48)))
    musculo = tubo(20, 48, 60, 44, 10) | tubo(20, 48, 60, 86, 10)
    sartorio = dict(D=tubo(20, 48, 40, 26, 6), E=tubo(20, 48, 40, 104, 6))
    return ct, org, alvo, rede, vaso, musculo | sartorio["D"] | sartorio["E"], sartorio, marcos, reto


class Ferramentas(unittest.TestCase):
    def test_a_ponta_vira_cupula(self):
        t = tubo(20, 70, 50, 60, 12)
        p = S.pontas(t, MM)
        area = p.sum((1, 2))
        n = int(round(S.PONTA_MM / MM[0]))
        cheia = t[40].sum()
        self.assertTrue((np.diff(area[20:20 + n + 1]) >= 0).all() and area[20] < .4 * cheia, area[18:28])
        self.assertTrue((np.diff(area[69 - n:70]) <= 0).all() and area[69] < .4 * cheia, area[62:72])
        self.assertTrue((p[20 + n:70 - n] == t[20 + n:70 - n]).all())
        self.assertFalse((p & ~t).any())

    def test_a_lasca_rente_ao_alvo_sai_e_o_miolo_fica(self):
        m = tubo(30, 60, 50, 60, 12)
        casca = np.zeros(FORMA, bool)
        casca[30:60, 80, 30:100] = True
        self.assertEqual(int((S.sem_lascas(m | casca, MM) & casca).sum()), 0)
        self.assertGreater((S.sem_lascas(m | casca, MM) & m).sum(), .97 * m.sum())

    def test_a_fenda_junto_do_musculo_se_fecha_e_a_ponta_solta_sai(self):
        vaso, peca, musculo = tubo(20, 60, 50, 60, 7), tubo(20, 60, 50, 60, 20), np.zeros(FORMA, bool)
        musculo[20:60, 63:74, 40:80] = True
        ponta = np.zeros(FORMA, bool)
        ponta[20:60, 48:51, 68:84] = True
        livre = ~musculo
        r, _ = S.acertar(peca | ponta, vaso, musculo, livre, MM)
        self.assertTrue(r[30:50, 61:63, 58:63].all(), "a gordura entre a peça e o músculo entra")
        self.assertFalse(r[:, :, 76:].any(), "a ponta fina sai")
        self.assertFalse((r & musculo).any())
        self.assertGreater((r & peca).sum(), .97 * peca.sum())

    def test_o_ramo_atras_do_sartorio_nao_puxa_a_peca(self):
        vaso, sartorio = tubo(20, 60, 50, 60, 7), tubo(20, 60, 46, 46, 8)
        ramo = np.zeros(FORMA, bool)
        ramo[30:34, 53:56, 42:58] = True
        t = S.tronco(vaso | ramo, sartorio, "D", 60)
        self.assertFalse(t[:, :, :50].any())
        self.assertTrue((t & vaso == vaso).all())

    def test_o_fim_da_tc_nao_conta_como_pele(self):
        corpo = np.zeros(FORMA, bool)
        corpo[20:60, 10:90, 10:90] = True
        fundo = S._fundo(corpo, tubo(20, 60, 50, 60, 12), MM)
        self.assertGreater(fundo[20, 50, 60], S.PELE_MM, "o primeiro corte da TC ficaria sem o vaso")
        self.assertLessEqual(fundo[40, 11, 60], S.PELE_MM)

    def test_o_vaso_rente_a_pele_fica(self):
        vaso, corpo, nada = tubo(20, 60, 14, 60, 7), np.zeros(FORMA, bool), np.zeros(FORMA, bool)
        corpo[:, 10:] = True
        m, _ = S.inguinal(None, vaso, nada, nada, nada, corpo, 20, 60, "D", MM)
        self.assertFalse((vaso & ~m).any())
        self.assertFalse((m & ~vaso)[:, 10:12].any(), "em volta do vaso, os 5 mm da pele continuam livres")

    def test_o_furo_de_frente_para_tras_e_achado(self):
        m = np.zeros(FORMA, bool)
        m[40:70, 40:60, 30:100] = True
        m[52:56, 40:60, 62:68] = False
        f = S.tuneis(m, 30, 80, MM)
        self.assertTrue(f[52:56, 40:60, 62:68].all())
        self.assertEqual(int(f.sum()), 4 * 20 * 6)
        m[45:65, 40:60, 40:90] = False
        self.assertFalse(S.tuneis(m, 30, 80, MM).any(), "vão do tamanho da pelve não é furo")


class Encaixe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = pelve()
        ct, org, alvo, rede, vaso, musculo, sartorio, marcos, reto = cls.d
        cls.org, cls.alvo, cls.musculo, cls.vaso = org, alvo, musculo, vaso["D"] | vaso["E"]
        cls.p, cls.avisos = S.montar(ct, org, alvo.copy(), rede, vaso, musculo, sartorio, marcos, MM, reto, np.zeros(FORMA, bool))

    def test_saem_as_pecas(self):
        self.assertEqual(set(self.p), {nome for nome, _ in forja.PECAS.values()})
        self.assertEqual(self.avisos, {})
        for nome in S.MONTADAS:
            self.assertGreater(self.p[nome].sum() * np.prod(MM) / 1000, 3, nome)

    def test_nenhuma_pisa_no_alvo_nem_nas_outras(self):
        soma = sum(m.astype(np.uint8) for m in self.p.values())
        self.assertEqual(int((soma > 1).sum()), 0)
        self.assertEqual(int(((soma > 0) & self.alvo).sum()), 0)

    def test_osso_musculo_e_bexiga_ficam_fora(self):
        tudo = np.any(list(self.p.values()), 0)
        for nome in ("sacrum", "spine", "hip_left", "hip_right", "iliopsoas_left", "iliopsoas_right", "urinary_bladder"):
            self.assertEqual(int((tudo & self.org[nome] & ~self.vaso).sum()), 0, nome)
        self.assertEqual(int((tudo & self.musculo & ~self.vaso).sum()), 0)

    def test_a_divisa_com_a_inguinal_e_curva(self):
        for l in "DE":
            e, i = self.p["externa_" + l], self.p["inguinal_" + l]
            contato = e & ndi.binary_dilation(i)
            zs = np.flatnonzero(contato.any((1, 2)))
            self.assertGreaterEqual(zs[-1] - zs[0] + 1, 3, "a divisa ficou num corte só: é uma reta")

    def test_a_externa_vira_inguinal_sem_prateleira(self):
        for l in "DE":
            area = (self.p["externa_" + l] | self.p["inguinal_" + l]).sum((1, 2)) * MM[1] * MM[2]
            muda = np.abs(np.diff(area[48 - 14:48 + 6])).max() / MM[0]

            self.assertLess(muda, 65, "mm2 por milímetro de altura, em volta da saída da pelve")

    def test_a_divisa_sobe_para_fora_como_o_ligamento(self):
        for l, sinal in (("D", -1), ("E", 1)):
            e, i = self.p["externa_" + l], self.p["inguinal_" + l]
            x = (44 if l == "D" else 86) + sinal * np.array([-4, 4])
            topo = [int(np.flatnonzero(i[:, :, c].any(1) & (e | i)[:, :, c].any(1))[-1]) for c in x]
            self.assertGreater(topo[1], topo[0], "de fora a inguinal vai mais alto que de dentro")

    def test_sete_milimetros_em_volta_do_vaso(self):
        femoral = tubo(20, 48, 44, 44, 7) | tubo(20, 48, 44, 86, 7)
        perto = ndi.distance_transform_edt(~(self.vaso | femoral), sampling=MM) <= 7
        perto[:21] = perto[103:] = False
        barra = np.any([m for k, m in self.org.items() if "iliac_" not in k], 0) | self.musculo
        tudo = np.any(list(self.p.values()), 0) | self.alvo
        self.assertEqual(int(((self.vaso | femoral) & ~tudo).sum()), 0, "vaso de fora")
        self.assertGreater((perto & ~barra & tudo).sum() / (perto & ~barra).sum(), .97)

    def test_as_comuns_saem_da_forma_do_alvo(self):
        tudo = np.any(list(self.p.values()), 0) | self.alvo
        area = tudo.sum((1, 2)) * MM[1] * MM[2]
        topo = int(np.flatnonzero(self.alvo.any((1, 2)))[-1])
        troca = (tudo[topo + 1] ^ tudo[topo]).sum() * MM[1] * MM[2]
        self.assertLess(troca, .25 * area[topo], "o corte logo acima do alvo tem quase a forma dele")

    def test_a_peca_encosta_no_alvo_sem_vao(self):
        for l in "DE":
            e = self.p["externa_" + l]
            junto = self.alvo | e
            _, n = ndi.label(junto)
            fechado = ndi.binary_closing(np.pad(junto, 4), S._bola(3, MM))[4:-4, 4:-4, 4:-4] & ~junto
            barra = np.any([m for k, m in self.org.items() if "iliac_" not in k], 0) | self.musculo
            self.assertLess((fechado & ~barra).sum() / max(1, e.sum()), .05, l)

    def test_sem_a_inguinal_a_externa_vai_inteira_ate_a_cabeca_do_femur(self):
        ct, org, alvo, rede, vaso, musculo, sartorio, marcos, reto = self.d
        so, _ = S.montar(ct, org, alvo.copy(), rede, vaso, musculo, sartorio, marcos, MM, reto, np.zeros(FORMA, bool), ("externa",))
        n = int(round(S.PONTA_MM / MM[0]))
        for l in "DE":
            fim, so_, com = marcos["lados"][l]["fim_da_externa"], so["externa_" + l].sum((1, 2)), self.p["externa_" + l].sum((1, 2))
            self.assertGreater(so_[fim], .8 * so_[fim + 2 * n])
            desce = int(S.DIVISA_MM / MM[0]) + 1
            self.assertLess(com[fim - desce // 2], .8 * com[fim + desce], "com a inguinal, a externa vai cedendo o lugar em volta do topo da cabeça")
            self.assertFalse(com[:fim - desce].any(), "e abaixo do ligamento só há inguinal")
            self.assertTrue(so_[fim - 1] and not so_[:fim - n - 1].any(), "a ponta desce um pouco, e só um pouco")
            self.assertFalse((so["externa_" + l] & self.musculo & ~self.vaso).any())

    def test_os_dois_lados_saem_iguais_na_pelve_simetrica(self):
        for a in ("externa", "inguinal"):
            d, e = self.p[a + "_D"].sum(), self.p[a + "_E"].sum()
            self.assertLess(abs(int(d) - int(e)) / max(d, e), .08, a)


class Passagem(unittest.TestCase):
    """O fim do alvo do reto virando o canal anal. O limite é o que o canal anal já muda de um corte para o outro, longe da divisa, nas TCs públicas: 110 mm2 por milímetro de altura."""
    LIMITE = 110.0

    @classmethod
    def setUpClass(cls):
        cls.feitos = {}
        for nome, raio in (("estreito", 21), ("largo", 32)):
            ct, org, _, rede, vaso, musculo, sartorio, marcos, reto = pelve()

            alvo = tubo(24, 78, 72, 65, raio) & ~org["urinary_bladder"] & ~org["sacrum"]
            org["colon"] = tubo(10, 40, 72, 65, 8)
            fixo = alvo.copy()
            cls.feitos[nome] = (alvo, reto, org, *S.montar(ct, org, alvo, rede, vaso, musculo, sartorio, marcos, MM, reto, np.zeros(FORMA, bool), ("canal",)))
            assert (alvo == fixo).all()

    def test_a_area_muda_por_igual_de_um_corte_para_o_outro(self):
        for nome, (alvo, _, _, p, avisos) in self.feitos.items():
            self.assertFalse(avisos)
            area = (alvo | p["reto"] | p["canal"]).sum((1, 2)) * MM[1] * MM[2]
            sobe, desce = (int(v / MM[0]) + 2 for v in S.PASSA_MM)
            degrau = np.abs(np.diff(area[24 - desce:24 + sobe])).max() / MM[0]
            self.assertLess(degrau, self.LIMITE, nome)

    def test_o_reto_alarga_o_canal_afina_e_nada_fica_de_fora(self):
        for nome, (alvo, reto, org, p, _) in self.feitos.items():
            cresce, canal = p["reto"], p["canal"]
            self.assertFalse((cresce & (alvo | canal)).any())
            self.assertFalse(cresce[:24].any() or cresce[24 + int(S.PASSA_MM[0] / MM[0]):].any(), "o reto só muda no fim dele")
            miolo = reto | tubo(8, 24, 72, 65, 14)
            self.assertFalse((miolo & ~(alvo | cresce | canal))[8:24].any(), "o canal, com o gás que a rede do cólon cobre, fica dentro")
            self.assertFalse(((cresce | canal) & (org["sacrum"] | org["hip_left"] | org["hip_right"] | org["prostate"])).any())
        inteiro = np.pi * (16 + S.CANAL_MM) ** 2
        self.assertLess(self.feitos["estreito"][3]["canal"][23].sum() * MM[1] * MM[2], .95 * inteiro, "junto do reto estreito o canal afina")
        self.assertGreater(self.feitos["estreito"][3]["reto"].sum() * np.prod(MM) / 1000, 1)

    def test_a_divisa_sobe_pela_borda(self):
        alvo, _, _, p, _ = self.feitos["estreito"]
        self.assertTrue(p["canal"][24].any() and not p["canal"][24 + 5:].any())


if __name__ == "__main__":
    unittest.main(verbosity=2)
