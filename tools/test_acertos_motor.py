"""Acertos do motor em cenas sintéticas: calibre, árvore dos vasos, costelas vizinhas, cóclea e o corte único pelo coração."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

RAIZ = Path(__file__).resolve().parents[1]
_PERFIL = tempfile.TemporaryDirectory(prefix="radai_acertos_", ignore_cleanup_errors=True)
for _k in ("LOCALAPPDATA", "APPDATA", "RADAI_TMP", "RADAI_CALIB_DIR", "RADAI_REGISTRO_DIR"):
    os.environ[_k] = str(Path(_PERFIL.name) / _k)
    Path(os.environ[_k]).mkdir()
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import numpy as np
from scipy import ndimage as ndi
import engine
import radai_geom
import radai_lung_vasos as V
import radai_output
import radai_ribs_posterior as costelas


def tubo(forma, sp, de, ate, raio):
    """Cilindro sem calota, entre dois pontos (z, y, x) em mm."""
    g = np.moveaxis(np.indices(forma), 0, -1) * np.asarray(sp, float)
    de, ate = np.asarray(de, float), np.asarray(ate, float)
    u = (ate - de) / np.linalg.norm(ate - de)
    t = (g - de) @ u
    return (np.linalg.norm(g - de - t[..., None] * u, axis=-1) <= raio) & (t >= 0) & (t <= np.linalg.norm(ate - de))


class Calibre(unittest.TestCase):
    def test_erro_menor_que_meio_pixel(self):
        sorte = np.random.default_rng(5)
        for sp in ((.7, .7, .7), (1.5, .8, .8), (1.5, 1.5, 1.5), (2.5, 2.5, 2.5)):
            for diametro in (7.5, 11.0):
                forma = tuple(int(44 / s) for s in sp)
                for _ in range(3):
                    u, meio = sorte.normal(size=3), np.full(3, 22.0) + sorte.uniform(-.5, .5, 3) * sp
                    u *= 40 / np.linalg.norm(u)
                    m = tubo(forma, sp, meio - u, meio + u, diametro / 2)
                    q = np.argwhere(m & ~ndi.binary_erosion(m))
                    voxel = q[np.argmin(np.linalg.norm(q * sp - meio, axis=1))]
                    with self.subTest(sp=sp, diametro=diametro, direcao=np.round(u / 40, 2).tolist()):
                        self.assertAlmostEqual(V._calibre_do_grosso(m, voxel, sp), diametro, delta=max(sp) / 2)


class Arvore(unittest.TestCase):
    SP, FORMA = (1.0, 1.0, 1.0), (40, 60, 90)

    def cena(self, *trechos):
        return np.any([tubo(self.FORMA, self.SP, *t) for t in trechos], axis=0)

    def test_a_continuacao_do_mesmo_vaso_se_liga(self):
        m = self.cena(((20, 30, 5), (20, 30, 40), 2.5), ((20, 30.5, 43), (20, 34, 80), 2.2))
        self.assertEqual(ndi.label(m, V.VIZ)[1], 2)
        novo, ligados, graos = V.arvore(m, np.zeros_like(m), self.SP)
        self.assertEqual((ndi.label(novo, V.VIZ)[1], ligados, graos), (1, 1, 0))
        self.assertTrue((novo | ~m).all(), "nada do vaso sai")
        x = np.nonzero(novo & ~m)[2]
        self.assertTrue(x.min() >= 38 and x.max() <= 45, "só o vão se enche")

    def test_o_que_chega_de_lado_ou_longe_nao_se_liga(self):
        tronco = ((20, 30, 5), (20, 30, 80), 2.5)
        for nome, outro in (("de lado", ((20, 35, 40), (20, 55, 40), 2)), ("vão de 6 mm", ((20, 30, 86), (20, 30, 89), 2.5)),
                            ("paralelo", ((20, 36, 5), (20, 36, 80), 1.5))):
            with self.subTest(nome):
                m = self.cena(tronco, outro)
                novo, ligados, _ = V.arvore(m, np.zeros_like(m), self.SP)
                self.assertEqual(ligados, 0)
                np.testing.assert_array_equal(novo, m)

    def test_o_outro_vaso_nao_e_tomado_e_a_poeira_sai(self):
        m = self.cena(((20, 30, 5), (20, 30, 40), 2.5), ((20, 30, 43), (20, 30, 80), 2.5))
        parede = np.zeros_like(m)
        parede[:, :, 41:43] = True
        self.assertEqual(V.arvore(m, parede, self.SP)[1], 0)
        m[4:6, 8:10, 40:42] = True
        m[20, 38, 60] = True
        novo, _, graos = V.arvore(m, np.zeros_like(m), self.SP)
        self.assertEqual(graos, 1)
        self.assertFalse(novo[4:6, 8:10].any())
        self.assertTrue(novo[20, 38, 60], "perto da árvore o grão fica")


class CorteUnico(unittest.TestCase):
    def test_a_camada_sai_do_contorno_pronto_e_o_vaso_continua(self):
        forma, sp = (6, 60, 60), (3.0, 1.0, 1.0)
        _, y, x = np.indices(forma)
        r = np.hypot(y - 30, x - 40)
        coracao, casca = r <= 12, (r <= 14) & (r > 9)
        veia = (np.abs(y - 30) <= 2) & (x >= 8) & (x <= 34)
        rede = casca | veia
        fora, inteiro, _ = V.sem_parede(rede, coracao, sp)
        aneis = [(z, p[:-1, ::-1], -radai_geom.area_poligono(p)) for z in range(6)
                 for p in V.find_contours(np.pad(rede[z], 0).astype(float), .5)]
        limpo = V.sem_casca(V.empacotar(aneis), rede & ~inteiro & ~coracao, inteiro, sp)
        ficou = np.zeros(forma, bool)
        for z, p, _ in V.desempacotar(limpo):
            ficou[z] ^= V.draw.polygon2mask(forma[1:], p[:, ::-1])
        ficou &= ~coracao
        self.assertGreater((ficou & fora).sum(), .9 * fora.sum())
        self.assertLess((ficou & ~fora).sum(), .1 * (casca & ~coracao).sum())


class Costelas(unittest.TestCase):
    def test_a_ponte_entre_vizinhas_sai_e_o_pedaco_trocado_volta(self):
        forma = (40, 40, 80)
        a, b = np.zeros(forma, bool), np.zeros(forma, bool)
        a[10:16, 15:22, 5:75], b[24:30, 15:22, 5:75] = True, True
        a[16:20, 17:20, 30:34], b[20:24, 17:20, 30:34] = True, True
        a[30:33, 16:20, 60:64] = True
        masks = {"rib_left_5": engine.MascaraCompacta.de(a), "rib_left_6": engine.MascaraCompacta.de(b),
                 "rib_right_5": engine.MascaraCompacta.de(b)}
        self.assertEqual(ndi.label(a | b, np.ones((3, 3, 3)))[1], 1)
        self.assertEqual(costelas.separar_vizinhas(masks), {"rib_left_5", "rib_left_6"})
        na, nb = (np.asarray(masks["rib_left_%d" % n]) for n in (5, 6))
        self.assertEqual(ndi.label(na | nb, np.ones((3, 3, 3)))[1], 2)
        self.assertTrue(nb[31, 17, 61], "o pedaço que era da vizinha passa para ela")
        self.assertGreater((na & a).sum(), .95 * a[:30].sum())
        self.assertEqual(costelas.separar_vizinhas(masks), set())


    def test_a_tarefa_marcada_entrega_cada_arco_com_numero_e_lado(self):
        import radai_batch as lote
        serie = {"modo": "perso", "modalidade": "CT", "regioes": ["torax"]}
        chaves = lambda s: {x["chave"] for x in lote.previa_da_entrega(s)["oar"]["estruturas"]}
        arcos = set(costelas.COSTELAS)
        self.assertFalse(arcos & chaves(serie), "sem marcar, nada muda")
        marcada = chaves(dict(serie, tasks_marcadas=["moose_ribs"], tasks={"moose_ribs": 1}))
        self.assertTrue(arcos | {"ribs_left", "ribs_right"} <= marcada)
        self.assertEqual({engine.nome_clinico(k) for k in ("rib_left_5", "rib_right_12")}, {"Rib05_L_ai", "Rib12_R_ai"})


class Coclea(unittest.TestCase):
    SP = (1.0, .5, .5)

    def cena(self, m, osso=True):
        hu = np.full((40, 80, 80), 40.0)
        if osso:
            hu[8:32, 15:65, 15:65] = 1100
            hu[18:22, 37:43, 37:43] = 60
        hu[18:22, 37:43, 66:74] = -900
        masks = {"cochlea_left": engine.MascaraCompacta.de(m)}
        avisos = radai_output._coclea_no_osso(masks, radai_geom.Grade(self.SP, ("sup", "post", "esq")), hu)
        return np.asarray(masks["cochlea_left"]), avisos

    def test_no_osso_ela_fica_e_o_que_passa_dele_sai(self):
        certa = np.zeros((40, 80, 80), bool)
        certa[17:23, 34:46, 34:46] = True
        nova, avisos = self.cena(certa)
        np.testing.assert_array_equal(nova, certa)
        self.assertEqual(avisos, {})
        torta = certa.copy()
        torta[19:21, 38:42, 46:72] = True
        nova, avisos = self.cena(torta)
        self.assertFalse(nova[:, :, 66:].any())
        self.assertEqual(avisos, {})

    def test_fora_do_osso_ou_com_volume_errado_sai_com_aviso(self):
        m = np.zeros((40, 80, 80), bool)
        m[17:23, 34:46, 34:46] = True
        self.assertIn("fora do osso petroso", " ".join(self.cena(m, osso=False)[1]["cochlea_left"]))
        grande, pequena = np.zeros_like(m), np.zeros_like(m)
        grande[12:28, 25:55, 25:55] = True
        pequena[20, 40:44, 45:49] = True
        for forma in (grande, pequena):
            nova, avisos = self.cena(forma)
            self.assertTrue(nova.any())
            self.assertIn("fora do esperado", " ".join(avisos["cochlea_left"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
