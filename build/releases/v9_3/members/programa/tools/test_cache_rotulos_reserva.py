"""Compatibilidade dos mapas TS de campos que passaram a reter rótulos de reserva."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import SimpleITK as sitk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import engine
import radai_cache_tasks as cache
import radai_v9_ts as campos


class CacheDeReservas(unittest.TestCase):
    def test_mapa_legado_so_e_lido_no_modo_so_acabamento(self):
        task = "head_glands_cavities"
        jid = "teste_cache_de_reservas"
        ref = sitk.Image([8, 8, 8], sitk.sitkInt16)
        forma = (8, 8, 8)
        for ancora, vigiados, reservas in (("olhos_cristalinos", (1, 2, 3, 4), (5, 6)),
                                           ("hipofaringe", (13,), (7, 8, 9, 10))):
            with self.subTest(campo=ancora), tempfile.TemporaryDirectory() as tmp, patch.object(
                    cache, "armado", return_value=True), patch.object(cache, "pasta", return_value=Path(tmp)), patch.object(
                    cache, "conferir_pasta", return_value=(True, "")), patch.object(
                    cache, "impressao_dos_pesos", return_value="pesos-sinteticos"):
                caixa = dict(zyx=((0, 8),) * 3, ancora=ancora, rotulos_vigiados=vigiados)
                antigo = np.zeros(forma, dtype=np.uint8)
                antigo[:len(vigiados), 0, 0] = vigiados
                novo = antigo.copy()
                novo[4, 4, 4] = reservas[0]
                contexto_antigo = engine._contexto_do_cache(ref, task, False, caixa, jid)
                self.assertTrue(cache.gravar(contexto_antigo["chave"], antigo, {}, tmp)[0])

                def executar(ref, task, device, jid, **opcoes):
                    campo = opcoes["caixa"]
                    self.assertEqual(tuple(campo["rotulos_reserva"]), reservas)
                    def consultar(so_cache):
                        return engine._contexto_do_cache(ref, task, False, campo, jid, so_cache=so_cache)
                    normal = consultar(False)
                    self.assertNotEqual(normal["chave"], contexto_antigo["chave"])
                    self.assertIsNone(normal["lido"])
                    legado = consultar(True)
                    self.assertEqual(legado["chave"], contexto_antigo["chave"])
                    np.testing.assert_array_equal(legado["lido"][0], antigo)
                    lidos = {}
                    with patch.object(engine, "conferir_volume_contornavel"), patch(
                            "subprocess.Popen", side_effect=AssertionError("inferência em só acabamento")):
                        engine.run_ts_task(ref, task, device, jid, caixa=campo, cruas=lidos,
                                           suavizar=False, recorte_no_corpo=False, so_cache=True)
                    np.testing.assert_array_equal(lidos[task]._arr, antigo)
                    self.assertTrue(cache.gravar(normal["chave"], novo, {}, tmp)[0])
                    for so_cache in (False, True):
                        atual = consultar(so_cache)
                        self.assertEqual(atual["chave"], normal["chave"])
                        np.testing.assert_array_equal(atual["lido"][0], novo)
                    opcoes["cruas"][task] = engine.MasksCruas(novo, {i: str(i) for i in vigiados + reservas})

                saidas = {}
                campos.rodar_grupos(executar, ref, task, "cpu", jid, {"cruas": saidas, "suavizar": False}, [caixa])
                self.assertEqual(saidas[task]._arr[4, 4, 4], reservas[0])
                self.assertNotIn("rotulos_reserva", caixa)


if __name__ == "__main__":
    unittest.main()
