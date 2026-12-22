"""A TC entra no Dataset888 em RAS e as câmaras voltam à grade da série."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np
import SimpleITK as sitk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import radai_prv_da as da
import radai_moose_engine as moose


class OrientacaoCardiaca(unittest.TestCase):
    def test_camaras_na_grade_original(self):
        a = np.zeros((9, 10, 17), dtype=np.uint8)
        a[1:5, 3:5, 12:14] = 4
        a[2:5, 6:7, 4:7] = 5
        a[2, 4, 15] = 1
        tc = sitk.GetImageFromArray(a)
        tc.SetOrigin((-32.5, 10, 110))
        tc.SetSpacing((0.75, 0.9, 2.5))

        def executar(_, entrada, saida, **kw):
            recebido = sitk.ReadImage(entrada)
            self.assertEqual(sitk.DICOMOrientImageFilter_GetOrientationFromDirectionCosines(
                recebido.GetDirection()), "RAS")
            np.testing.assert_array_equal(sitk.GetArrayFromImage(recebido), a[:, ::-1, ::-1])
            sitk.WriteImage(recebido, saida)
            return True, ""

        def sem_cache(motor, caixa, forma, dispositivo, versao, fontes, prever, **kw):
            self.assertIn("RAS", versao)
            return prever()

        with patch.object(moose, "disponivel", return_value=(True, "")), \
             patch.object(moose, "rotulos", return_value={i:k for k,i in da.CAMARAS.items()}), \
             patch.object(moose, "rodar", side_effect=executar), \
             patch("radai_cache_tasks.rotulos_de_motor", side_effect=sem_cache):
            for ori in ("LPS", "RAS", "RPI", "LSA"):
                with self.subTest(orientacao=ori):
                    ref = sitk.DICOMOrient(tc, ori)
                    caixa = tuple(slice(0, n) for n in reversed(ref.GetSize()))
                    arr, _ = da._camaras_moose(ref, caixa, "cpu", sys.executable, None)
                    np.testing.assert_array_equal(arr, sitk.GetArrayFromImage(ref))

    def test_nao_entrega_prv_sem_as_duas_camaras(self):
        a = np.ones((10, 11, 20), dtype=np.uint8)
        a[:, :, 5:] = 4
        with patch.object(da, "_camaras_moose", return_value=(a, False)), \
             self.assertRaises(da.SemPRV):
            da.tracar(sitk.GetImageFromArray(a), {"heart": a > 0, "pericardium": a > 0})


if __name__ == "__main__":
    unittest.main()
