"""TC anonimizada sem data, hora ou número do estudo: o RTSTRUCT do Rodar agora sai ligado à série, sem erro depois das redes."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
import _cleanup

os.environ.setdefault("RADAI_CALIB_DIR", _cleanup.temporaria("radai_anonima_calib_"))
import numpy as np
import pydicom

import engine
from test_copiar_contorno import serie

CAMPOS = ("StudyDate", "StudyTime", "StudyID")


class Anonimizada(unittest.TestCase):
    def rodar(self, tirar):
        with tempfile.TemporaryDirectory() as pasta:
            serie(Path(pasta))
            for arquivo in Path(pasta).glob("*.dcm"):
                ds = pydicom.dcmread(arquivo)
                for campo in tirar:
                    if campo in ds:
                        delattr(ds, campo)
                ds.save_as(arquivo)
            uid = ds.SeriesInstanceUID, ds.StudyInstanceUID
            rt = engine._novo_rt_da_serie(pasta, {})
            mascara = np.zeros((ds.Rows, ds.Columns, len(rt.series_data)), bool)
            mascara[8:16, 8:16, 1:3] = True
            rt.add_roi(mask=mascara, name="PROVA")
            return rt.ds, uid

    def test_falta_um_campo_ou_todos(self):
        for tirar in [(c,) for c in CAMPOS] + [CAMPOS]:
            with self.subTest(sem=tirar):
                ds, (serie_uid, estudo) = self.rodar(tirar)
                self.assertEqual(ds.StudyInstanceUID, estudo)
                quadro = ds.ReferencedFrameOfReferenceSequence[0].RTReferencedStudySequence[0].RTReferencedSeriesSequence[0]
                self.assertEqual(quadro.SeriesInstanceUID, serie_uid)
                self.assertEqual(len(ds.ROIContourSequence[0].ContourSequence), 2)
                self.assertEqual([str(ds[c].value or "") for c in tirar], [""] * len(tirar))

    def test_com_os_campos_eles_seguem_para_o_arquivo(self):
        ds, _ = self.rodar(())
        with tempfile.TemporaryDirectory() as pasta:
            serie(Path(pasta))
            de = pydicom.dcmread(next(Path(pasta).glob("*.dcm")))
        self.assertEqual([str(ds[c].value or "") for c in CAMPOS], [str(getattr(de, c, "") or "") for c in CAMPOS])


if __name__ == "__main__":
    unittest.main()
