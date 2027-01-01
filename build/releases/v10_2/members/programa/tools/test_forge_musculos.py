"""Os músculos que a rede de corpo inteiro entrega à Forja: montagem corte a corte, lado, grade da TC e a parte que os projetos usam.

A rede daqui é de mentira: cada canal responde ao tom de cinza do ponto. O que se confere é o caminho em volta dela.
"""
import argparse
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "forge/treino/ctv"), str(RAIZ / "app")]

import nibabel as nib  # noqa: E402
import numpy as np  # noqa: E402

import musculos as M  # noqa: E402
from orgaos import VALOR  # noqa: E402

TONS = (20, 120, 220, 320)
NOMES = {1: "piriformis_left", 2: "sartorius_right", 3: "deltoid_left"}


class Falsa:
    """Dá o maior valor ao canal cujo tom é o do ponto, com o tom na escala da normalização do volume inteiro."""
    canais = len(TONS)

    def __init__(self, hu):
        v = hu[hu != 0].astype(np.float64)
        self.tons = ((np.array(TONS) - v.mean()) / v.std()).astype(np.float32)[None, :, None, None]

    def __call__(self, x):
        assert x.shape == (M.LOTE, 1, M.JANELA, M.JANELA) and x.dtype == np.float32
        return -np.abs(x - self.tons)


class ErraNaBeira(Falsa):
    """Troca a resposta perto da beira da janela, onde a rede de verdade vê menos vizinhança."""
    def __call__(self, x):
        y, beira = super().__call__(x), np.ones((M.JANELA, M.JANELA), bool)
        beira[40:-40, 40:-40] = False
        y[..., beira] *= -3
        return y


def corpo(forma, ar=6):
    """Tecido de 20 HU cercado de ar, com o mapa certo ao lado."""
    hu, certo = np.full(forma, -1000, np.int16), np.zeros(forma, np.uint8)
    hu[ar:forma[0] - ar, ar:forma[1] - ar] = TONS[0]
    return hu, certo


def por(hu, certo, k, *caixa):
    hu[caixa] = TONS[k]
    certo[caixa] = k


class Montagem(unittest.TestCase):
    def test_nomes_na_ordem_dos_canais_e_com_o_lado(self):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, f"{M.MODELO}.json").write_text(json.dumps(dict(labels=[
                dict(value=9, anatomy="rectus femoris", side="right"), dict(value=2, anatomy="sacrum", side="no side"), dict(value=5, anatomy="rectus femoris", side="left")])), encoding="utf-8")
            self.assertEqual(M.rotulos(pasta), {1: "sacrum", 2: "rectus_femoris_left", 3: "rectus_femoris_right"})

    def test_volta_a_grade_da_tc_ponto_por_ponto(self):
        hu, certo = corpo((300, 70, 3), 9)
        por(hu, certo, 1, slice(20, 60), slice(20, 50), 0)
        por(hu, certo, 2, slice(200, 280), slice(15, 40), 1)
        por(hu, certo, 3, slice(120, 180), slice(12, 58), 2)
        np.testing.assert_array_equal(M.segmentar(hu, (1.0, 1.0, 3.0), Falsa(hu)), certo)

    def test_janelas_que_se_somam_nao_deixam_emenda(self):
        hu, certo = corpo((420, 300, 1), 4)
        for n, x in enumerate(range(10, 400, 20)):
            por(hu, certo, 1 + n % 3, slice(x, x + 12), slice(8, 290), 0)
        for sobra in (0.5, 0.25):
            np.testing.assert_array_equal(M.segmentar(hu, (1.0, 1.0, 3.0), Falsa(hu), sobra), certo)

    def test_o_meio_da_janela_vale_mais_que_a_beira(self):
        hu, certo = corpo((520, 256, 1), 0)
        for n, x in enumerate(range(20, 500, 24)):
            por(hu, certo, 1 + n % 3, slice(x, x + 14), slice(0, 256), 0)
        dentro = (slice(60, 460), slice(50, 206))
        np.testing.assert_array_equal(M.segmentar(hu, (1.0, 1.0, 3.0), ErraNaBeira(hu))[dentro], certo[dentro])

    def test_corpo_longe_da_borda_do_campo(self):

        hu, certo = np.full((340, 160, 2), -1000, np.int16), np.zeros((340, 160, 2), np.uint8)
        hu[130:260, 60:130] = TONS[0]
        por(hu, certo, 1, slice(140, 170), slice(70, 100), 0)
        por(hu, certo, 3, slice(200, 250), slice(65, 120), 1)
        np.testing.assert_array_equal(M.segmentar(hu, (1.0, 1.0, 3.0), Falsa(hu)), certo)

    def test_corpo_cortado_pelo_fim_do_campo(self):
        hu, certo = np.full((330, 300, 1), -1000, np.int16), np.zeros((330, 300, 1), np.uint8)
        hu[10:, 10:] = TONS[0]
        por(hu, certo, 2, slice(310, 330), slice(20, 280), 0)
        por(hu, certo, 1, slice(20, 300), slice(285, 300), 0)
        np.testing.assert_array_equal(M.segmentar(hu, (1.0, 1.0, 3.0), Falsa(hu)), certo)

    def test_corte_sozinho_usa_a_media_do_volume(self):

        hu, certo = corpo((80, 80, 4), 5)
        por(hu, certo, 3, slice(6, 74), slice(6, 74), 1)
        por(hu, certo, 1, slice(30, 40), slice(30, 40), 3)
        np.testing.assert_array_equal(M.segmentar(hu, (1.0, 1.0, 5.0), Falsa(hu)), certo)

    def test_pixel_que_nao_e_de_um_milimetro(self):
        for passo in (0.7, 1.4):
            hu, certo = corpo((120, 100, 1), 8)
            por(hu, certo, 2, slice(30, 80), slice(25, 75), 0)
            saiu = M.segmentar(hu, (passo, passo, 3.0), Falsa(hu))
            np.testing.assert_array_equal(saiu[33:77, 28:72], certo[33:77, 28:72])
            fora = np.ones(hu.shape, bool)
            fora[27:83, 22:78] = False
            self.assertFalse((saiu[fora] == 2).any(), f"nada do músculo longe dele, pixel de {passo} mm")

    def test_uma_peca_por_musculo(self):
        rot = np.zeros((40, 40, 6), np.uint8)
        rot[2:12, 2:12, 1:4] = 1
        rot[30:33, 30:33, 1:3] = 1
        rot[15:20, 15:20, 2:5] = 2
        certo = rot.copy()
        certo[30:33, 30:33, 1:3] = 0
        np.testing.assert_array_equal(M.so_a_maior(rot), certo)


class UmaTC(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.raiz = Path(self.pasta.name)
        self.a = argparse.Namespace(acervo=self.raiz / "dados", saida=self.raiz / "saida", axila=False, acima=0, sobra=50)

    def tc(self, hu, orienta="RAS", sp=(1.0, 1.0, 3.0), **segs):
        """Grava a TC e as segmentações na ordem pedida; hu e segs vêm em RAS."""
        ras = np.diag([*sp, 1.0])
        ornt = nib.orientations.ornt_transform(nib.orientations.axcodes2ornt("RAS"), nib.orientations.axcodes2ornt(orienta))
        pasta = self.a.acervo / "x1"
        (pasta / "segmentations").mkdir(parents=True, exist_ok=True)
        aff = ras @ nib.orientations.inv_ornt_aff(ornt, hu.shape)
        nib.save(nib.Nifti1Image(nib.orientations.apply_orientation(hu, ornt), aff), str(pasta / "ct.nii.gz"))
        for nome, m in segs.items():
            nib.save(nib.Nifti1Image(nib.orientations.apply_orientation(m.astype(np.uint8), ornt), aff), str(pasta / "segmentations" / f"{nome}.nii.gz"))
        return aff

    def roda(self, hu):
        return M.um("x1", self.a, Falsa(hu), NOMES)

    def test_o_lado_e_a_grade_sao_os_da_tc_em_qualquer_ordem_de_matriz(self):
        hu, certo = corpo((90, 60, 5), 5)
        por(hu, certo, 1, slice(10, 25), slice(10, 40), slice(1, 4))
        por(hu, certo, 2, slice(60, 80), slice(12, 30), slice(2, 5))
        for orienta in ("RAS", "LPS", "LAS", "PSR"):
            with self.subTest(orienta):
                aff = self.tc(hu, orienta)
                (self.a.saida / "x1/ficha_musculos.json").unlink(missing_ok=True)
                self.assertIn("2 músculos", self.roda(hu))
                saiu = nib.load(str(self.a.saida / "x1/musculos.nii.gz"))
                np.testing.assert_allclose(saiu.affine, aff)
                self.assertEqual(saiu.get_data_dtype(), np.uint8)
                np.testing.assert_array_equal(np.asarray(nib.as_closest_canonical(saiu).dataobj), certo)
        ficha = json.loads((self.a.saida / "x1/ficha_musculos.json").read_text(encoding="utf-8"))
        self.assertEqual(set(ficha["ml"]), {"piriformis_left", "sartorius_right"})
        self.assertAlmostEqual(ficha["ml"]["piriformis_left"], 4.05, delta=0.06)
        self.assertAlmostEqual(ficha["ml"]["sartorius_right"], 3.24, delta=0.06)
        self.assertEqual(ficha["redes"][0]["licenca"], "MIT")

    def test_o_que_esta_pronto_nao_roda_de_novo(self):
        hu, certo = corpo((60, 60, 2), 5)
        por(hu, certo, 1, slice(20, 30), slice(20, 30), 0)
        self.tc(hu)
        self.roda(hu)
        self.assertEqual(self.roda(hu), "já estava pronto")

    def test_so_a_altura_pedida(self):
        hu, certo = corpo((60, 60, 60), 5)
        por(hu, certo, 1, slice(20, 40), slice(20, 40), slice(None))
        ossos = {n: np.zeros(hu.shape, bool) for n in (*M.DA_AXILA, "sacrum")}
        for n in ossos:
            ossos[n][25:30, 25:30, 30:36] = True
        self.tc(hu, sp=(1.0, 1.0, 5.0), **ossos)
        for pedido, ini, fim in ((dict(axila=True), 22, 44), (dict(acima=50.0), 0, 46)):
            with self.subTest(**pedido):
                vars(self.a).update(dict(axila=False, acima=0), **pedido)
                (self.a.saida / "x1/ficha_musculos.json").unlink(missing_ok=True)
                self.roda(hu)
                zs = np.flatnonzero(np.asarray(nib.load(str(self.a.saida / "x1/musculos.nii.gz")).dataobj).any((0, 1)))
                self.assertEqual((zs[0], zs[-1] + 1), (ini, fim))


class ParteDaForja(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.base = Path(self.pasta.name)
        self.rot = np.zeros((60, 60, 20), np.uint8)
        self.rot[8:26, 10:40, 4:16] = 1
        self.rot[34:52, 12:36, 5:15] = 2
        self.rot[28:32, 45:55, 5:15] = 3
        self.gravar()

    def gravar(self):
        nib.save(nib.Nifti1Image(self.rot, np.diag([1.0, 1.0, 3.0, 1.0])), str(self.base / "musculos.nii.gz"))
        (self.base / "ficha_musculos.json").write_text(json.dumps(dict(rotulos={str(k): v for k, v in NOMES.items()}, redes=[M.REDE])), encoding="utf-8")

    def ler(self):
        return np.asarray(nib.load(str(self.base / "musculos_lisos.nii.gz")).dataobj)

    def test_so_ficam_os_da_pelve_com_o_valor_da_tabela_e_o_volume(self):
        self.assertEqual(M.lisos(self.base), self.base / "musculos_lisos.nii.gz")
        m = self.ler()
        self.assertEqual(set(np.unique(m)), {0, VALOR["piriformis_left"], VALOR["sartorius_right"]}, "o deltoide não é da pelve")
        for k in (1, 2):
            v, antes = VALOR[NOMES[k]], self.rot == k
            self.assertAlmostEqual((m == v).sum() / antes.sum(), 1, delta=0.08)
            self.assertGreater(2 * ((m == v) & antes).sum() / ((m == v).sum() + antes.sum()), 0.94)

    def test_todo_musculo_da_pelve_tem_valor_na_tabela(self):
        for nome in M.FICAM:
            for lado in ("left", "right"):
                self.assertIn(f"{nome}_{lado}", VALOR)
        self.assertLessEqual(set(M.BARRAM), set(M.FICAM))

    def test_refaz_so_quando_a_mascara_muda(self):
        M.lisos(self.base)
        feito = (self.base / "musculos_lisos.nii.gz").stat().st_mtime_ns
        time.sleep(0.05)
        M.lisos(self.base)
        self.assertEqual((self.base / "musculos_lisos.nii.gz").stat().st_mtime_ns, feito)
        self.rot[self.rot == 2] = 0
        self.gravar()
        M.lisos(self.base)
        self.assertNotIn(VALOR["sartorius_right"], np.unique(self.ler()))

    def test_sem_a_rede_nada_barra(self):
        vazia = self.base / "outra"
        vazia.mkdir()
        self.assertIsNone(M.lisos(vazia))
        caixa = type("Caixa", (), dict(GetSize=lambda s: (4, 5, 6)))()
        m = M.na_caixa(vazia, None, caixa)
        self.assertEqual((m.shape, m.dtype, m.any()), ((6, 5, 4), bool, False))


if __name__ == "__main__":
    unittest.main()
