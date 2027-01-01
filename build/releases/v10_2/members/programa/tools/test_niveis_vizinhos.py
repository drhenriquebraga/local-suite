"""O nível cervical com o vaso já tratado e ligado a ele, e o Ib com a submandibular dentro e a parótida fora."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import ndimage as ndi

sys.stdout.reconfigure(encoding="utf-8")
for pasta in ("app", "tools"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / pasta))
import _componentes  # noqa: E402

_componentes.ligar_caminho()
import radai_geom  # noqa: E402
import radai_hnlnl as H  # noqa: E402

GRADE = radai_geom.Grade((2.5, 1.0, 1.0))
FORMA = (16, 90, 120)
CORTES = range(3, 13)
II, III, IVA, IVB, IB, IA, V, VIB, VIIA = 4, 6, 8, 10, 2, 1, 12, 15, 16
JUGULAR, CAROTIDA = "internal_jugular_vein_left", "common_carotid_artery_left"
GLANDULA, PAROTIDA = "submandibular_gland_left", "parotid_gland_left"


def elipse(cy, cx, ry, rx):
    yy, xx = np.mgrid[:FORMA[1], :FORMA[2]]
    return ((yy - cy) / float(ry)) ** 2 + ((xx - cx) / float(rx)) ** 2 <= 1


def tubo(m2, cortes=CORTES):
    m = np.zeros(FORMA, bool)
    for z in cortes:
        m[z] = m2 if m2.ndim == 2 else m2[z]
    return m


def largura_do_pescoco(m2, a, b):
    """O maior disco, em mm de diâmetro, que passa de a até b sem sair da máscara."""
    d = ndi.distance_transform_edt(m2)
    menor = 0.0
    for raio in np.arange(0.5, 20.0, 0.5):
        lab, _n = ndi.label(d >= raio)
        la, lb = lab[elipse(*a, 3, 3) & m2], lab[elipse(*b, 3, 3) & m2]
        if set(la[la > 0]) & set(lb[lb > 0]):
            menor = 2.0 * raio
    return menor


class Bainha(unittest.TestCase):
    """O nível é uma faixa deitada; o vaso, redondo, encosta nela por fora ou passa a poucos milímetros."""

    def caso(self, folga, nivel=IVA):
        rot = np.zeros(FORMA, "int8")
        rot[tubo(elipse(60, 60, 8, 26))] = nivel
        vaso = np.zeros(FORMA, bool)
        for z in CORTES:
            vaso[z] = elipse(60 - 8 - 6 - (folga[z] if hasattr(folga, "__getitem__") else folga), 60, 6, 6)
        return rot, vaso

    def test_o_vaso_e_o_nivel_formam_um_volume_sem_pescoco(self):
        for folga in (0, 2):
            rot, vaso = self.caso(folga)
            r = H.preencher_cavidade_vascular(rot, {JUGULAR: vaso}, GRADE)
            for z in CORTES:
                m = r[z] == IVA
                self.assertTrue((m | ~vaso[z]).all(), "corte %d: vaso fora do nível" % z)
                self.assertEqual(ndi.label(m)[1], 1)
                self.assertGreaterEqual(largura_do_pescoco(m, (45, 60), (60, 60)), 9.0, "folga %s, corte %d" % (folga, z))

    def test_o_vaso_no_limite_da_distancia_nao_pisca(self):
        folga = dict((z, 2.0 if z % 2 else 5.0) for z in range(FORMA[0]))
        rot, vaso = self.caso(folga)
        r = H.preencher_cavidade_vascular(rot, {JUGULAR: vaso}, GRADE)
        self.assertEqual([z for z in CORTES if (vaso[z] & (r[z] != IVA)).any()], [])

    def test_o_vaso_que_nunca_encosta_fica_fora(self):
        rot, vaso = self.caso(6.0)
        r = H.preencher_cavidade_vascular(rot, {JUGULAR: vaso}, GRADE)
        self.assertTrue((r == rot).all())

    def test_o_vaso_que_o_nivel_ja_contem_nao_muda_o_nivel(self):
        rot, _ = self.caso(0)
        rot[tubo(elipse(42, 40, 18, 6))] = IVA
        r = H.preencher_cavidade_vascular(rot, {JUGULAR: tubo(elipse(59, 52, 5, 5))}, GRADE)
        self.assertTrue((r == rot).all(), "%d voxels a mais" % (r != rot).sum())

    def test_o_pedaco_que_a_rede_soltou_ao_lado_se_junta(self):
        for vao, pedacos in ((4, 1), (12, 2)):
            rot, _ = self.caso(0)
            rot[tubo(elipse(60, 60 + 26 + vao + 8, 6, 7))] = IVA
            r = H.preencher_cavidade_vascular(rot, {}, GRADE)
            for z in CORTES:
                self.assertEqual(ndi.label(r[z] == IVA)[1], pedacos, "vão de %d mm, corte %d" % (vao, z))

    def test_a_ponte_nao_toma_voxel_de_ninguem(self):
        rot, vaso = self.caso(0)
        vizinho = tubo(elipse(47, 70, 5, 5))
        rot[vizinho & (rot == 0)] = V
        parede = tubo(elipse(47, 50, 4, 4)) & ~vaso & (rot == 0)
        r = H.preencher_cavidade_vascular(rot, {JUGULAR: vaso}, GRADE, paredes=parede)
        self.assertTrue((r[rot == V] == V).all())
        self.assertFalse((r[parede] != 0).any())
        self.assertTrue((r[rot == IVA] == IVA).all())

    def test_a_parede_no_meio_da_ponte_nao_deixa_ponto_solto(self):
        rot, vaso = self.caso(0)
        os_dois = vaso[5] | (rot[5] == IVA)
        beirada = (ndi.distance_transform_edt(~os_dois) <= 1.5) & ~os_dois
        parede = tubo(beirada & (np.mgrid[:FORMA[1], :FORMA[2]][1] > 62))
        ponte = H._fechar_no_plano(os_dois, H.RAIO_DA_PONTE_MM, (1.0, 1.0)) & ~parede[5]
        self.assertGreater(ndi.label(ponte, np.ones((3, 3)))[1], 1, "o caso não separa nada")
        r = H.preencher_cavidade_vascular(rot, {JUGULAR: vaso}, GRADE, paredes=parede)
        for z in CORTES:
            self.assertEqual(ndi.label(r[z] == IVA, np.ones((3, 3)))[1], 1, "corte %d" % z)
        self.assertTrue((r[vaso] == IVA).all())
        self.assertFalse((r[parede] != 0).any())

    def test_a_migalha_de_outro_nivel_que_ficaria_cercada_nao_vira_furo(self):
        for com_corpo, dono in ((True, IVA), (False, V)):
            rot, vaso = self.caso(0)
            if com_corpo:
                rot[tubo(elipse(20, 100, 8, 8))] = V
            rot[3:13, 51, 66:68] = V
            r = H.preencher_cavidade_vascular(rot, {JUGULAR: vaso}, GRADE)
            self.assertEqual(set(np.unique(r[3:13, 51, 66:68])), {dono})
            self.assertTrue((r[tubo(elipse(20, 100, 8, 8))] == (V if com_corpo else 0)).all())
            for z in CORTES:
                cheio = ndi.binary_fill_holes(r[z] == IVA)
                self.assertEqual((cheio & (r[z] != IVA)).any(), not com_corpo)

    def test_em_cada_corte_o_vaso_fica_com_o_nivel_daquele_corte(self):
        rot, vaso = self.caso(0)
        rot[8:][rot[8:] == IVA] = III
        r = H.preencher_cavidade_vascular(rot, {CAROTIDA: vaso}, GRADE)
        for z in CORTES:
            self.assertEqual(set(np.unique(r[z])), {0, III if z >= 8 else IVA})
            self.assertTrue((r[z][vaso[z]] != 0).all())

    def test_a_carotida_interna_entra_no_nivel_dois(self):
        rot, vaso = self.caso(0, II)
        r = H.preencher_cavidade_vascular(rot, {"internal_carotid_artery_left": vaso}, GRADE)
        self.assertTrue((r[vaso] == II).all())

    def test_a_carotida_comum_entra_no_ivb(self):
        rot, vaso = self.caso(-6.0, IVB)
        rot[vaso & ~tubo(elipse(56, 60, 6, 60))] = 0
        r = H.preencher_cavidade_vascular(rot, {CAROTIDA: vaso}, GRADE)
        self.assertLess((rot[vaso] == IVB).mean(), 1.0)
        self.assertTrue((r[vaso] == IVB).all())

    def com_vizinho(self, outro):
        """O vaso e a gordura em volta dele com o rótulo do nível do lado, que segue para longe à direita."""
        rot, vaso = self.caso(0)
        yy, xx = np.mgrid[:FORMA[1], :FORMA[2]]
        dele = tubo((yy >= 44) & (yy < 60) & (xx >= 48) & (xx < 112)) & (rot == 0)
        rot[dele] = outro
        return rot, vaso, dele, dele & tubo(xx >= 80)

    def test_o_vib_e_o_viia_nao_ficam_com_a_carotida_nem_com_a_gordura_ate_o_nivel(self):
        for outro in (VIB, VIIA):
            rot, vaso, _dele, longe = self.com_vizinho(outro)
            r = H.preencher_cavidade_vascular(rot, {CAROTIDA: vaso}, GRADE)
            self.assertTrue((r[vaso] == IVA).all())
            self.assertTrue((r[longe] == outro).all())
            for z in CORTES:
                self.assertGreaterEqual(largura_do_pescoco(r[z] == IVA, (45, 60), (60, 60)), 9.0, "corte %d" % z)
                self.assertEqual(ndi.label(r[z] == outro, np.ones((3, 3)))[1], 1, "ponto solto no corte %d" % z)

    def test_o_vaso_que_caiu_no_quinto_nivel_continua_dele(self):
        rot, vaso, dele, _longe = self.com_vizinho(V)
        r = H.preencher_cavidade_vascular(rot, {CAROTIDA: vaso}, GRADE)
        self.assertTrue((r[dele] == V).all())

    def test_na_ponta_em_que_so_resta_migalha_o_vaso_nao_entra(self):
        rot, vaso = self.caso(0, IVB)
        ponta = [3, 4]
        for z in ponta:
            rot[z] = np.where(elipse(60, 60, 5, 4), IVB, 0)
            vaso[z] = elipse(50, 60, 5, 6)
        r = H.preencher_cavidade_vascular(rot, {CAROTIDA: vaso}, GRADE)
        self.assertTrue((r[ponta] == rot[ponta]).all())
        self.assertTrue((r[5:13][vaso[5:13]] == IVB).all())


class SubmandibularNoIb(unittest.TestCase):
    """O Ib da rede corta a beirada da glândula e entra na cauda da parótida; o II começa atrás da glândula."""

    def setUp(self):
        self.rot = np.zeros(FORMA, "int8")
        self.rot[tubo(elipse(46, 58, 16, 14))] = IB
        self.glandula = tubo(elipse(50, 47, 9, 8), range(5, 12))
        self.parotida = tubo(elipse(54, 72, 8, 9), range(6, 13)) & ~self.glandula
        self.rot[tubo(np.mgrid[:FORMA[1], :FORMA[2]][0] >= 60)] = 0
        self.rot[tubo(elipse(70, 50, 10, 20)) & (self.rot == 0)] = II
        self.rot[tubo(elipse(34, 36, 6, 5)) & (self.rot == 0)] = IA

    def ib(self, **k):
        return H.por_a_submandibular_no_ib(self.rot, {GLANDULA: self.glandula, PAROTIDA: self.parotida}, GRADE, **k)

    def test_a_glandula_entra_inteira_menos_o_que_ja_e_de_outro_nivel(self):
        r = self.ib()
        antes = (self.rot[self.glandula] == IB).mean()
        self.assertLess(antes, 0.8)
        self.assertTrue((r[self.glandula & ~np.isin(self.rot, (II, IA))] == IB).all())
        for outro in (II, IA):
            self.assertTrue(((r == outro) == (self.rot == outro)).all())

    def test_o_ib_cede_a_parotida_sem_buraco_e_sem_fio(self):
        r = self.ib()
        self.assertGreater(((self.rot == IB) & self.parotida).sum(), 100)
        self.assertFalse(((r == IB) & self.parotida).any())
        for z in CORTES:
            m = r[z] == IB
            self.assertEqual(ndi.label(m)[1], 1, "corte %d" % z)
            self.assertTrue((ndi.binary_fill_holes(m) == m).all(), "corte %d com buraco" % z)

    def test_a_mandibula_nao_e_tomada(self):
        parede = tubo(elipse(38, 41, 6, 4)) & ~self.glandula & (self.rot == 0)
        r = self.ib(paredes=parede)
        self.assertFalse((r[parede] == IB).any())


class ComOsVizinhos(unittest.TestCase):
    """O acabamento inteiro sobre o que a rede deixou, sem ela: a rede dos níveis não roda de novo."""

    def refazer(self, rot, **vizinhos):
        niveis = H.NiveisDaSerie(H.masks_dos_niveis(rot))
        niveis._rot_publicado = rot
        return H.com_os_vizinhos(niveis, vizinhos, GRADE)

    def test_a_bainha_nao_toma_glandula_nem_musculo(self):
        rot = np.zeros(FORMA, "int8")
        rot[tubo(elipse(60, 60, 8, 26))] = II
        vaso = tubo(elipse(44, 60, 6, 6))
        glandula, musculo = (tubo(elipse(50, x, 4, 5)) & ~vaso & (rot == 0) for x in (69, 51))
        dela = glandula | musculo

        def ii(**k):
            return np.asarray(self.refazer(rot, **dict({JUGULAR: vaso}, **k))["Lvl_II_L"], bool)
        livre, r = ii(), ii(**{PAROTIDA: glandula, "prevertebral_left": musculo})
        self.assertGreater((livre & dela).sum(), 100)
        self.assertLess((r & dela).sum(), 0.1 * (livre & dela).sum())
        self.assertGreater(r[vaso].mean(), 0.95)

    def test_pedaco_solto_da_glandula_nao_vira_ilha_nem_buraco(self):
        rot = np.zeros(FORMA, "int8")
        rot[tubo(elipse(46, 58, 16, 14))] = IB
        glandula, parotida = tubo(elipse(48, 52, 9, 8)), tubo(elipse(50, 80, 9, 9))
        certo = np.asarray(self.refazer(rot, **{GLANDULA: glandula, PAROTIDA: parotida})["Lvl_Ib_L"], bool)
        solto = glandula | tubo(elipse(70, 100, 2, 2), range(6, 8))
        falso = parotida | tubo(elipse(36, 58, 2, 2), range(6, 8))
        r = np.asarray(self.refazer(rot, **{GLANDULA: solto, PAROTIDA: falso})["Lvl_Ib_L"], bool)
        self.assertTrue((r == certo).all())


class Montagem(unittest.TestCase):
    """Na entrega, o nível é refeito depois que o preparo completa o vaso, e com as glândulas já no acabamento final."""

    @classmethod
    def setUpClass(cls):
        import test_full_oar as T
        cls.T = T

        def caixa(z0, z1, y0, y1, x0, x1):
            m = np.zeros((T.Z, T.Y, T.X), bool)
            m[z0:z1, y0:y1, x0:x1] = True
            return m
        cls.vaso = caixa(17, 27, 40, 45, 66, 71)
        falho = cls.vaso.copy()
        falho[21:23] = False
        glandula, cls.parotida = caixa(19, 25, 22, 33, 52, 62), caixa(18, 26, 24, 36, 66, 78)
        cruas = T._cruas_do_pescoco_cubero()
        cruas["cubero_hn"].update({GLANDULA: glandula, PAROTIDA: cls.parotida})
        cruas["headneck_bones_vessels"] = {JUGULAR: falho}
        cls.rot = np.zeros((T.Z, T.Y, T.X), "int8")
        cls.rot[caixa(18, 26, 34, 40, 60, 76)] = II
        cls.rot[caixa(18, 26, 24, 34, 54, 70)] = IB
        da_rede = H.preencher_cavidade_vascular(cls.rot, {JUGULAR: falho}, radai_geom.Grade((3.0, 2.0, 2.0)))
        niveis = H.NiveisDaSerie(H.masks_dos_niveis(da_rede))
        niveis.fixado, niveis._rot_publicado = True, cls.rot
        niveis.extensao = {"ok": True, "desce_mm": 0.0, "motivo": "bateria"}

        def completar(fora, *_a, **_k):
            if JUGULAR in fora:
                fora[JUGULAR] = cls.vaso.copy()
            return {}
        with tempfile.TemporaryDirectory(prefix="radai_t_fulloar_") as base:
            with mock.patch("radai_vasos.na_serie", completar):
                sd, cls.saida, cls.linhas, _ = T._rodar_pescoco(base, T._serie(base), cruas, niveis)
            cls.mascaras = dict((k, np.asarray(v, bool)) for k, v in sd.meta_do_full["mascaras"].items()
                                if k in ("Lvl_II_L", "Lvl_Ib_L", GLANDULA, PAROTIDA))

    def test_o_nivel_inclui_o_vaso_que_o_preparo_completou(self):
        for z in range(18, 26):
            dentro = self.mascaras["Lvl_II_L"][z][self.vaso[z]].mean()
            self.assertGreater(dentro, 0.9, "corte %d" % z)

    def test_o_vaso_lido_pelo_nivel_nao_vira_estrutura_entregue(self):
        self.assertEqual([n for n in self.saida["estruturas"] if "jug" in n.lower()], [])

    def test_a_glandula_final_fica_no_ib_e_a_parotida_final_fora(self):
        ib, ii = self.mascaras["Lvl_Ib_L"], self.mascaras["Lvl_II_L"]
        self.assertTrue(ib[self.mascaras[GLANDULA] & ~ii].all())
        self.assertFalse((ib & self.mascaras[PAROTIDA]).any())
        self.assertGreater((self.rot[self.parotida] == IB).sum(), 100)


if __name__ == "__main__":
    unittest.main()
