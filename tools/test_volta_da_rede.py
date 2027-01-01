"""A volta do mapa de rótulos da grade da rede para a da TC: a conta, o que ela não pode perder e quando vale a da biblioteca."""
import contextlib
import inspect
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import nibabel as nib
import numpy as np
from scipy import ndimage
import radai_cache_tasks as cache
import radai_ts_runner as runner
from totalsegmentator.resampling import change_spacing

REDE = 1.5


def tamanho(rede, passo):
    return tuple(int(round((n - 1) * REDE / p)) + 1 for n, p in zip(rede.shape, passo))


def vizinho(rede, forma):
    return np.asarray(change_spacing(nib.Nifti1Image(rede, np.diag([REDE] * 3 + [1])), [REDE] * 3, forma, order=0,
                                     dtype=np.uint8, force_affine=np.eye(4)).dataobj)


def tubo(passo, forma, raio=3.0):
    """Vaso oblíquo de 6 mm, na régua em que o centro do primeiro voxel é zero."""
    x, y, z = np.meshgrid(*(np.arange(n) * p for n, p in zip(forma, passo)), indexing="ij")
    return (np.hypot(x - 20 - 0.31 * z, y - 24 - 4 * np.sin(z / 14)) < raio).astype(np.uint8)


def dice(a, b):
    return 2 * np.count_nonzero(a & b) / (np.count_nonzero(a) + np.count_nonzero(b))


def biblioteca(resposta):
    """As duas funções do pacote que o remendo troca, com uma rede que já respondeu."""
    def nnUNet_predict_image(file_in, file_out, task_id, task_name=None, forma=None):
        return modulo.change_spacing(resposta, [REDE] * 3, forma, order=0, dtype=np.uint8, nr_cpus=1, force_affine=np.eye(4))
    modulo = types.SimpleNamespace(nnUNet_predict_image=nnUNet_predict_image, change_spacing=change_spacing)
    return modulo


def entregar(rede, forma, saida="saida.nii", afim=None, tarefa=291):
    modulo = biblioteca(nib.Nifti1Image(rede, np.diag([REDE] * 3 + [1.0]) if afim is None else afim))
    runner._remendar_volta(modulo)
    with contextlib.redirect_stdout(io.StringIO()) as registro:
        img = modulo.nnUNet_predict_image("ct.nii", saida, tarefa, forma=forma)
    return np.asarray(img.dataobj), registro.getvalue()


class Conta(unittest.TestCase):
    def test_igual_a_interpolar_cada_rotulo_e_cortar_em_meio(self):
        sorte = np.random.default_rng(3)
        rede = ndimage.gaussian_filter(sorte.normal(size=(5, 17, 15, 12)), (0, 1.5, 1.5, 1.5)).argmax(0).astype(np.uint8)
        forma = (31, 22, 9)
        peso = np.stack([ndimage.zoom((rede == r).astype(float), np.divide(forma, rede.shape), order=1, mode="nearest") for r in range(5)])
        ordem = np.sort(peso, 0)
        claro = ordem[-1] - ordem[-2] > 1e-3
        self.assertGreater(claro.mean(), 0.9)
        np.testing.assert_array_equal(runner.volta_linear(rede, forma)[claro], peso.argmax(0)[claro])

    def test_vaso_volta_mais_perto_da_forma_dele(self):
        for passo in ((0.98, 0.98, 2.0), (1.17, 1.17, 2.5), (1.25, 1.25, 3.0)):
            with self.subTest(passo=passo):
                rede = tubo((REDE,) * 3, (41, 41, 61))
                forma = tamanho(rede, passo)
                certo = tubo([(n - 1) * REDE / (f - 1) for n, f in zip(rede.shape, forma)], forma)
                antes, depois = dice(vizinho(rede, forma), certo), dice(runner.volta_linear(rede, forma), certo)
                self.assertGreater(depois, antes + 0.02)
                self.assertGreater(depois, 0.9)

    def test_nenhum_rotulo_perde_corte_nem_pedaco(self):
        rede = np.zeros((40, 40, 40), np.uint8)
        rede[5, 5, 5] = 1
        rede[10:12, 10, 3:30] = 2
        rede[4:30, 20, 20] = 3
        rede[25:33, 25:33, 10:21] = 4
        rede[28, 28, 21] = 4
        rede[36, 36, 36:38] = 4
        for passo in ((0.8, 0.8, 1.0), (1.0, 1.0, 2.0), (1.25, 1.25, 3.0), (1.46, 1.46, 5.0)):
            forma = tamanho(rede, passo)
            antes, depois = vizinho(rede, forma), runner.volta_linear(rede, forma)
            for r in range(1, 5):
                with self.subTest(passo=passo, rotulo=r):
                    cortes = [set(np.flatnonzero((m == r).any((0, 1)))) for m in (antes, depois)]
                    self.assertFalse(cortes[0] - cortes[1])
                    pedacos, n = ndimage.label(antes == r, np.ones((3, 3, 3)))
                    self.assertEqual(set(np.unique(pedacos[depois == r])) - {0}, set(range(1, n + 1)))

    def test_rotulos_que_se_encostam_seguem_sem_fresta(self):
        x, y, z = np.indices((30, 30, 30))
        rede = (1 + (x > 13) + 2 * (y + z // 3 > 19) + 4 * (z > 14)).astype(np.uint8)
        for passo in ((0.8, 0.8, 1.0), (1.17, 1.17, 2.5), (1.46, 1.46, 5.0)):
            self.assertTrue(runner.volta_linear(rede, tamanho(rede, passo)).all())


class Remendo(unittest.TestCase):
    def setUp(self):
        self.rede = tubo((REDE,) * 3, (41, 41, 41))
        self.rede[30:36, 30:36, 5:30] = 2
        self.forma = tamanho(self.rede, (1.17, 1.17, 2.5))
        self.antigo = vizinho(self.rede, self.forma)

    def test_so_a_entrega_muda(self):
        entrega, registro = entregar(self.rede, self.forma)
        np.testing.assert_array_equal(entrega, runner.volta_linear(self.rede, self.forma))
        self.assertTrue((entrega != self.antigo).any())
        self.assertIn("RADAI|remendo|volta=linear|segundos=", registro)

        localizador, registro = entregar(self.rede, self.forma, saida=None)
        np.testing.assert_array_equal(localizador, self.antigo)
        self.assertEqual(registro, "")

    def test_o_que_segue_pela_biblioteca_diz_o_motivo(self):
        girada = np.diag([REDE] * 3 + [1.0])
        girada[0, 1], girada[1, 0] = 0.2, -0.2
        muitos = self.rede.astype(np.int16)
        muitos[0, 0, 0] = 300
        casos = {"girada": (self.rede, self.forma, girada), "um rótulo só": (np.minimum(self.rede, 1), self.forma, None),
                 "ou nenhum": (self.rede * 0, self.forma, None), "255 rótulos": (muitos, self.forma, None),
                 "um corte só": (self.rede[:, :, 9:10], self.forma[:2] + (1,), None), "inteiros": (self.rede + 0.5, self.forma, None)}
        for motivo, (rede, forma, afim) in casos.items():
            with self.subTest(motivo=motivo):
                saida, registro = entregar(rede, forma, afim=afim)
                np.testing.assert_array_equal(saida, np.asarray(change_spacing(
                    nib.Nifti1Image(rede, np.eye(4)), [REDE] * 3, forma, order=0, dtype=np.uint8, force_affine=np.eye(4)).dataobj))
                self.assertIn("RADAI|remendo|volta=vizinho|motivo=", registro)
                self.assertIn(motivo, registro)

    def test_craniofacial_que_acha_os_dentes_nao_muda(self):
        with patch.dict(os.environ, {"RADAI_REUSAR_CRANIOFACIAL": "1"}):
            saida, registro = entregar(self.rede, self.forma, tarefa=115)
        np.testing.assert_array_equal(saida, self.antigo)
        self.assertIn("recorte dos dentes", registro)
        self.assertTrue((entregar(self.rede, self.forma, tarefa=115)[0] != self.antigo).any())

    def test_a_biblioteca_instalada_ainda_volta_como_o_remendo_espera(self):
        import ast
        import totalsegmentator.nnunet as pacote
        prever, reamostrar = pacote.nnUNet_predict_image, pacote.change_spacing
        self.assertLessEqual({"file_out", "task_id"}, set(inspect.signature(prever).parameters))
        self.assertEqual(list(inspect.signature(reamostrar).parameters)[:4], ["img_in", "new_spacing", "target_shape", "order"])
        voltas = [n for n in ast.walk(ast.parse(inspect.getsource(prever)))
                  if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "change_spacing" and len(n.args) == 3
                  and {k.arg: getattr(k.value, "value", None) for k in n.keywords}.get("order") == 0
                  and "force_affine" in {k.arg for k in n.keywords}]
        self.assertEqual(len(voltas), 1)
        with patch.multiple(pacote, nnUNet_predict_image=prever, change_spacing=reamostrar):
            runner._remendar_volta()
            self.assertIsNot(pacote.change_spacing, reamostrar)
            self.assertEqual(inspect.signature(pacote.nnUNet_predict_image), inspect.signature(prever))


class Registro(unittest.TestCase):
    def test_o_modo_entra_na_chave_do_cache(self):
        def ler(**amb):
            with patch.dict(os.environ, amb):
                rec = cache.receita("total_v3", envelope=runner.__file__)
                return rec["volta"], cache.chave("v", "total_v3", rec)
        os.environ.pop("RADAI_VOLTA_DA_REDE", None)
        (novo, a), (velho, b) = ler(), ler(RADAI_VOLTA_DA_REDE="vizinho")
        self.assertEqual((novo, velho), ("linear", "vizinho"))
        self.assertNotEqual(a, b)
        self.assertEqual(cache.receita("total_v3")["volta"], "vizinho")

    def test_o_modo_chega_a_ficha(self):
        import engine
        with tempfile.TemporaryDirectory() as pasta:
            log = Path(pasta) / "ts.log"
            log.write_text("Predicting part 1 of 2 ...\nPredicting part 2 of 2 ...\nRADAI|remendo|volta=linear|segundos=6.5\n", encoding="utf-8")
            leitor = engine._LeitorDoLogTS(log)
            leitor.ler()
            with patch.dict(engine._JOBS, {"volta": {}}):
                engine._guardar_etapas("volta", "total_v3", leitor, 1, "cpu")
                partes = engine._JOBS["volta"]["partes"]
        self.assertNotIn("volta", partes[0])
        self.assertEqual(partes[-1]["volta"], {"volta": "linear", "segundos": "6.5"})

    def test_mascara_de_outra_versao_nao_oferece_refazer_so_o_acabamento(self):
        import engine
        import radai_batch
        rec = cache.receita("total_v3", envelope=engine.RUNNER_TS, codigo=engine.codigo_da_volta_a_grade())
        feito = {"modo": "auto", "cache_das_tasks": {"total_v3": "a" * 64}}
        with tempfile.TemporaryDirectory() as pasta, patch.dict(os.environ, {"RADAI_CACHE_TASKS_DIR": pasta}), patch.object(cache, "_ARMADO", [True]):
            meta = Path(pasta) / ("a" * 64) / cache.ARQUIVO_DA_META
            meta.parent.mkdir()
            meta.write_text(json.dumps({"receita": rec}), encoding="utf-8")
            self.assertTrue(radai_batch.pos_refazivel(feito)["refazivel"])
            antiga = {k: v for k, v in rec.items() if k != "volta"}
            meta.write_text(json.dumps({"receita": antiga}), encoding="utf-8")
            resposta = radai_batch.pos_refazivel(feito)
        self.assertFalse(resposta["refazivel"])
        self.assertIn("total_v3", resposta["motivo"])


if __name__ == "__main__":
    unittest.main()
