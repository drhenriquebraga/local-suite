"""O acabamento do tórax alto da Forja: peitoral menor por código, vaso sem falha e a troca no mapa de órgãos."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "forge" / "app"), str(RAIZ / "forge" / "treino" / "ctv")]

import nibabel as nib
import numpy as np
from scipy import ndimage as ndi

import montar
import orgaos
import projetos
import radai_axila_vizinhas as A
from comum import gravar_json

SP = np.array([2.0, 2.0, 2.0])
FORMA = (110, 110, 65)


def tubo(p, a, b, raio):
    """Os pontos a menos de raio da reta que liga a a b, tudo em mm."""
    a, b = np.array(a, np.float32), np.array(b, np.float32)
    t = np.clip(sum((g - i) * (j - i) for g, i, j in zip(p, a, b)) / ((b - a) ** 2).sum(), 0, 1)
    return sum((g - i - t * (j - i)) ** 2 for g, i, j in zip(p, a, b)) < raio ** 2


def torax():
    """Meio tórax inventado, do meio do corpo (x = 0) para fora: pulmão, costelas inclinadas, escápula com coracoide, clavícula, artéria, os dois peitorais e os músculos de trás.
    A rede inventada junta o peitoral menor ao maior nos cortes de baixo, onde os dois se encostam."""
    p = z, y, x = [g * 2.0 for g in np.mgrid[tuple(slice(0, n) for n in FORMA)].astype(np.float32)]
    raio, ang = np.hypot((y - 90) / 1.15, x), np.degrees(np.arctan2(y - 90, x))
    t = {}
    t["pulmao"] = (raio < 70) & (z < 165)
    casca = (raio >= 70) & (raio < 80) & (z < 172)
    t["costelas"], cartilagens = {}, np.zeros(FORMA, bool)
    for n in range(1, 8):
        arco = casca & (np.abs(z - (235 - 22 * n - .28 * (ang + 90))) < 6)
        t["costelas"][n] = arco & (ang < 62 - 2 * n)
        cartilagens |= arco & (ang >= 62 - 2 * n)
    t["cartilagens"], t["gaiola"] = cartilagens, t["pulmao"] | casca
    t["ponta"] = np.array([190.0, 130.0, 80.0])
    t["escapula"] = (np.abs(z - 150) < 45) & (np.abs(y - 60) < 6) & (x > 80) & (x < 115) | (np.abs(z - 190) < 6) & (np.abs(x - 80) < 6) & (y >= 60) & (y <= 130)
    t["clavicula"] = tubo(p, (150, 172, 12), (202, 145, 100), 6)
    t["esterno"] = (x < 14) & (np.abs(y - 176) < 6) & (z > 40) & (z < 150)
    osso = t["escapula"] | t["clavicula"] | t["esterno"] | np.logical_or.reduce([*t["costelas"].values(), cartilagens])
    livre = ~t["gaiola"] & ~osso

    fora, dentro = np.interp(z, [92, 192], [77, 82]), np.interp(z, [84, 128, 190], [46, 38, 72])
    t["menor"] = (raio >= 82) & (raio < 92) & (z > np.interp(x, [46, 76], [84, 92])) & (z < 186) & (x < fora) & (x > dentro) & (y > 90) & livre
    colado = z < 130
    t["maior"] = (raio >= np.where(colado, 92, 95)) & (raio < 104) & (ang > 14) & (ang < 86) & (z > 60) & (z < 205) & livre
    t["da_rede"] = t["maior"] | t["menor"] & colado
    t["latissimo"] = (np.abs(x - 106) < 9) & (y > 50) & (y < 96) & (z < 190) & livre & ~t["maior"]
    t["subescapular"] = (np.abs(y - 74) < 8) & (x > 82) & (x < 112) & (z > 100) & (z < 184) & livre & ~t["latissimo"]
    t["arteria"] = tubo(p, (184, 112, 20), (174, 114, 100), 4) & livre
    hu = np.where(raio < 122, -95, -1000).astype(np.int16)
    hu[t["pulmao"]] = -800
    hu[casca] = 45
    for nome in ("menor", "maior", "latissimo", "subescapular", "arteria"):
        hu[t[nome]] = 200 if nome == "arteria" else 55
    hu[osso] = 350
    hu[cartilagens] = 110
    t.update(hu=hu, osso=osso)
    return t


class PeitoralMenor(unittest.TestCase):
    @staticmethod
    def rodar(t, hu):
        return A.peitoral_menor(hu, SP, t["da_rede"], A.coracoide(t["escapula"], SP), t["escapula"], [t["costelas"][n] for n in A.COSTELAS], t["pulmao"], t["osso"] & ~t["escapula"],
                                t["latissimo"] | t["subescapular"])

    @classmethod
    def setUpClass(cls):
        cls.t = torax()
        cls.fez = cls.rodar(cls.t, cls.t["hu"])

    def test_o_coracoide_e_a_ponta_e_nao_a_glenoide(self):
        self.assertLess(np.linalg.norm(A.coracoide(self.t["escapula"], SP) - self.t["ponta"]), 6)

    def test_separa_o_menor_do_maior_colado_e_o_leva_ao_coracoide(self):
        dele = self.t["menor"]
        self.assertGreater(2 * (dele & self.fez).sum() / (dele.sum() + self.fez.sum()), .72)
        self.assertEqual(ndi.label(self.fez, np.ones((3, 3, 3)))[1], 1)
        for baixo, alto in ((90, 128), (132, 170)):
            j = slice(baixo // 2, alto // 2)
            self.assertGreater((dele & self.fez)[j].sum(), .6 * dele[j].sum(), (baixo, alto))
        self.assertGreaterEqual(2 * np.flatnonzero(self.fez.any((1, 2)))[-1], 176)

    def test_nao_entra_em_osso_pulmao_intercostal_nem_no_peitoral_maior(self):
        self.assertFalse((self.fez & (self.t["osso"] | self.t["pulmao"])).any())

        intercostal = self.t["gaiola"] & ~self.t["osso"] & ~self.t["pulmao"] & (ndi.distance_transform_edt(self.t["gaiola"], sampling=SP) > 3)
        self.assertLess((self.fez & intercostal).sum(), .01 * self.fez.sum())
        self.assertLess((self.fez & ndi.binary_erosion(self.t["maior"])).sum(), .06 * self.fez.sum())

    def test_vaso_com_contraste_fica_de_fora(self):
        self.assertLess((self.fez & ndi.binary_erosion(self.t["arteria"])).sum(), 5)

    def test_sem_musculo_atras_do_maior_nao_inventa(self):
        t = dict(self.t, da_rede=self.t["maior"])
        nada = self.rodar(t, np.where(t["menor"], -95, t["hu"]).astype(np.int16))
        self.assertLess(nada.sum(), .1 * t["menor"].sum())


class PeitoralMaior(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """O braço fica em x menor. A rede só viu a metade de baixo e de dentro do músculo."""
        z, y, x = [g * 2.0 for g in np.mgrid[:100, :90, :90].astype(np.float32)]
        corpo = y < 150
        frente = 96 + .16 * x
        cls.musculo = (y <= frente) & (y > frente - 14) & (z > 40) & (z < 158) & (x > 26) & (x < 170)
        cls.clavicula = (np.hypot(z - 166, y - 94) < 6) & (x > 30) & (x < 170)
        cls.umero = (np.hypot(x - 12, y - 84) < 10) & (z > 110)
        cls.menor = (y <= frente - 18) & (y > frente - 26) & (z > 60) & (z < 130) & (x > 40) & (x < 90)
        cls.veia = (np.hypot(y - (frente - 24), z - 146) < 6) & (x > 30) & (x < 120)
        hu = np.where(corpo, -90, -1000).astype(np.int16)
        hu[cls.musculo | cls.menor] = 55
        hu[cls.veia] = 230
        hu[cls.clavicula | cls.umero] = 600
        cls.semente = cls.musculo & (z < 128) & (x > 64)
        cls.fez = A.peitoral_maior(hu, SP, cls.semente, cls.clavicula, cls.umero, np.zeros_like(corpo), cls.clavicula | cls.umero, cls.menor, -1)

    def test_completa_a_cauda_e_a_parte_clavicular(self):
        dice = lambda a: 2 * (a & self.musculo).sum() / (a.sum() + self.musculo.sum())
        self.assertLess(dice(self.semente), .75)
        self.assertGreater(dice(self.fez), .88)
        self.assertEqual(ndi.label(self.fez, np.ones((3, 3, 3)))[1], 1)

    def test_nao_perde_o_que_a_rede_viu_nem_entra_no_vizinho(self):
        self.assertEqual(int((self.semente & ~self.fez).sum()), 0)
        for nome in ("clavicula", "umero", "menor"):
            self.assertFalse((self.fez & getattr(self, nome)).any(), nome)
        self.assertLess((self.fez & ndi.binary_erosion(self.veia)).sum(), 5)


class DuasRedes(unittest.TestCase):
    def test_a_soma_e_uma_peca_so_e_guarda_as_duas_pontas(self):
        a, b = np.zeros((60, 40, 40), bool), np.zeros((60, 40, 40), bool)
        a[4:32, 12:20, 8:32] = True
        b[33:56, 13:21, 8:32] = True
        m = A.juntar(a, b, SP)
        self.assertEqual(ndi.label(m)[1], 1)
        self.assertGreater((m & (a | b)).sum(), .95 * (a | b).sum())
        self.assertLess(m.sum(), 1.08 * (a | b).sum())

    def test_quando_so_uma_viu_vale_ela(self):
        a = np.zeros((20, 20, 20), bool)
        a[4:9, 4:9, 4:9] = True
        self.assertTrue((A.juntar(a, np.zeros_like(a), SP) == a).all() and (A.juntar(np.zeros_like(a), a, SP) == a).all())


class Vasos(unittest.TestCase):
    def test_carotida_que_some_volta_inteira_e_o_pedaco_solto_sai(self):
        forma = (90, 60, 60)
        z, y, x = np.ogrid[tuple(slice(0, n) for n in forma)]
        base = np.zeros(forma, np.uint8)
        hu = np.full(forma, -80, np.int16)
        aorta = (z < 12) & ((y - 30) ** 2 + (x - 30) ** 2 <= 49)
        vaso = (z >= 12) & (z < 85) & ((y - 30) ** 2 + (x - 30) ** 2 <= 6)
        hu[np.broadcast_to(aorta | vaso, forma)] = 60
        base[np.broadcast_to(vaso, forma)] = orgaos.VALOR["common_carotid_artery_left"]
        base[40:52] = 0
        base[46:48, 38:41, 38:41] = orgaos.VALOR["common_carotid_artery_left"]
        base[np.broadcast_to(aorta, forma)] = orgaos.VALOR["aorta"]
        fora, notas = A.vasos(hu, base, None, np.array([1.5, 1.5, 1.5]), lambda _t: None)
        m = fora["common_carotid_artery_left"]
        area = m.sum((1, 2))[14:83]
        self.assertEqual(int((area == 0).sum()), 0)
        self.assertLess(area.max() / max(area.min(), 1), 2.5)
        self.assertFalse(m[46:48, 38:41, 38:41].any())


class NoMapa(unittest.TestCase):
    def test_o_que_foi_refeito_entra_no_lugar_e_o_resto_nao_muda(self):
        V = orgaos.VALOR
        mapa = np.zeros((6, 6, 6), np.uint8)
        mapa[0] = V["common_carotid_artery_left"]
        mapa[1] = V["clavicula_left"]
        mapa[2] = V["breast_left"]
        novo = np.zeros_like(mapa)
        novo[3] = V["common_carotid_artery_left"]
        novo[4] = V["pectoralis_minor_left"]
        fontes = {"common_carotid_artery_left": "gabarito", "clavicula_left": "gabarito", "breast_left": "rede"}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            nib.save(nib.Nifti1Image(novo, np.eye(4)), str(tmp / "axila.nii.gz"))
            gravar_json(tmp / "ficha_axila.json", dict(refeitas=["common_carotid_artery_left", "pectoralis_minor_left"], fontes={"common_carotid_artery_left": "refeita", "pectoralis_minor_left": "código"}))
            montar.da_axila(mapa, fontes, tmp)
        self.assertTrue((mapa[0] == 0).all() and (mapa[3] == V["common_carotid_artery_left"]).all() and (mapa[4] == V["pectoralis_minor_left"]).all())
        self.assertTrue((mapa[1] == V["clavicula_left"]).all() and (mapa[2] == V["breast_left"]).all())
        self.assertEqual(fontes, {"common_carotid_artery_left": "refeita", "clavicula_left": "gabarito", "breast_left": "rede", "pectoralis_minor_left": "código"})

    def test_sem_acabamento_o_mapa_fica_como_estava(self):
        mapa, fontes = np.full((3, 3, 3), 7, np.uint8), {"a": "b"}
        with tempfile.TemporaryDirectory() as tmp:
            montar.da_axila(mapa, fontes, Path(tmp))
        self.assertTrue((mapa == 7).all() and fontes == {"a": "b"})


class Tabela(unittest.TestCase):
    def test_o_numero_de_cada_orgao_e_para_sempre(self):
        for nome, valor in (("spleen", 1), ("costal_cartilages", 117), ("rectum", 118), ("breast_left", 124), ("posterior_scalene_right", 161), ("vastus_medialis_right", 191),
                            ("pectoralis_minor_left", 192), ("longus_colli_right", 207)):
            self.assertEqual(orgaos.VALOR[nome], valor, nome)

    def test_o_projeto_mostra_o_que_ele_pediu(self):
        d = projetos.PROJETOS["ctv_axila"]
        for nome in projetos.pares("common_carotid_artery anterior_scalene middle_scalene posterior_scalene pectoralis_major pectoralis_minor sternocleidomastoid latissimus_dorsi breast"):
            self.assertIn(nome, d["orgaos_visiveis"])
            self.assertNotIn(nome, d["orgaos_ocultos"])
        for pid, p in projetos.PROJETOS.items():
            if pid.startswith("ctv_reto") or pid.startswith("ctv_canal"):
                self.assertIn("deltoid_left", p["orgaos_ocultos"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
