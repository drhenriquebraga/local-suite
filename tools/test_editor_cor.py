"""A cor escolhida na lista do editor vai para o RTSTRUCT, sem mexer no desenho."""
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import pydicom

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
from radai_contour_edit import EditError, Session
from test_editor_mpr_8315 import phantom


def gravado(pasta, sessao):
    return pydicom.dcmread(pasta / sessao.save()["basename"])


def cores(ds):
    return {int(r.ReferencedROINumber): [int(v) for v in r.ROIDisplayColor] for r in ds.ROIContourSequence}


class CorDaEstrutura(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pasta = Path(self.tmp.name)
        self.uid, self.arquivos = phantom(self.pasta, "CT")
        s = Session(self.pasta, self.uid, self.arquivos)
        for numero, (nome, cor, x) in enumerate([("Aorta_ai", [200, 40, 40], .35), ("Liver_ai", [150, 90, 40], .6)], 1):
            s.new_roi(nome, cor)
            s.stroke(numero, "lps_axial", 5, [[x, .45], [x + .06, .5]], 4)
        self.origem = gravado(self.pasta, s)
        self.mascaras = [s.mask(1).copy(), s.mask(2).copy()]

    def reabrir(self, arquivo=None):
        s = Session(self.pasta, self.uid, self.arquivos)
        s.import_rs(Path((arquivo or self.origem).filename).name)
        return s

    def test_so_a_cor_muda_no_arquivo(self):
        s = self.reabrir()
        estado = s.recolor(2, [10, 200, 90])
        linha = {r["id"]: r for r in estado["rois"]}
        self.assertEqual(linha[2]["color"], [10, 200, 90])
        self.assertTrue(linha[2]["edited"])
        self.assertFalse(linha[1]["edited"])
        novo = gravado(self.pasta, s)
        self.assertEqual(cores(novo), {1: [200, 40, 40], 2: [10, 200, 90]})
        antes = {int(r.ReferencedROINumber): r.ContourSequence for r in self.origem.ROIContourSequence}
        for r in novo.ROIContourSequence:
            self.assertEqual(r.ContourSequence, antes[int(r.ReferencedROINumber)])
        self.assertNotEqual(novo.SOPInstanceUID, self.origem.SOPInstanceUID)

    def test_cor_e_desenho_no_mesmo_arquivo(self):
        s = self.reabrir()
        s.recolor(1, [1, 2, 3])
        s.stroke(1, "lps_axial", 6, [[.35, .45], [.41, .5]], 4)
        novo = gravado(self.pasta, s)
        self.assertEqual(cores(novo), {1: [1, 2, 3], 2: [150, 90, 40]})
        s2 = self.reabrir(novo)
        np.testing.assert_array_equal(s2.mask(2), self.mascaras[1])
        self.assertGreater(s2.mask(1).sum(), self.mascaras[0].sum())

    def test_desfazer_e_refazer(self):
        s = self.reabrir()
        s.recolor(1, [9, 9, 9])
        s.recolor(1, [8, 8, 8])
        s.history()
        self.assertEqual(s.rois[1]["color"], [9, 9, 9])
        estado = s.history()
        self.assertEqual(s.rois[1]["color"], [200, 40, 40])
        self.assertFalse({r["id"]: r for r in estado["rois"]}[1]["edited"])
        with self.assertRaises(EditError):
            s.save()
        s.history(redo=True)
        s.history(redo=True)
        self.assertEqual(cores(gravado(self.pasta, s))[1], [8, 8, 8])

    def test_mesma_cor_nao_conta_como_edicao(self):
        s = self.reabrir()
        self.assertFalse(any(r["edited"] for r in s.recolor(1, [200, 40, 40])["rois"]))
        self.assertFalse(s.undo_stack)

    def test_entradas_invalidas(self):
        s = self.reabrir()
        for numero, cor in ((1, [1, 2]), (1, [1, 2, 300]), (1, "azul"), (1, None), (99, [1, 2, 3])):
            with self.subTest(numero=numero, cor=cor), self.assertRaises(EditError):
                s.recolor(numero, cor)


if __name__ == "__main__":
    unittest.main()
