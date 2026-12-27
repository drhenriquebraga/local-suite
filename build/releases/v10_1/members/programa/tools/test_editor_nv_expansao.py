"""Regressões do Click AI com grades artificiais e um motor local simulado."""
import asyncio
import json
from pathlib import Path
import sys
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import nibabel as nib
import numpy as np

import radai_contour_edit as editor
import radai_nv_click as nv


LABELS = [
    dict(id=3, key="liver", roi="Liver_ai"),
    dict(id=7, key="lung_upper_lobe_right", roi="Upper_R_ai"),
    dict(id=8, key="lung_lower_lobe_right", roi="Lower_R_ai"),
    dict(id=9, key="lung_upper_lobe_left", roi="Upper_L_ai"),
    dict(id=-1, key="lung_right", roi="Lung_R_ai", parts=[7, 8]),
    dict(id=-3, key="lungs", roi="Lungs_ai", parts=[7, 8, 9]),
    dict(id=-101, key="prostate_point", roi="Prostate_ai", parts=[16], point=True),
]


class Expansion(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.hook = None
        self.volume = np.zeros((45, 15, 15), np.float32)
        self.volume[2:43, 5:10, 5:10] = 3
        geo = dict(volume=self.volume, spacing=(1.5,) * 3, origin=np.zeros(3), direction=np.eye(3),
                   files=[], headers=[{}], uid="simulado", frame="local")
        with patch.object(editor, "load_geometry", return_value=geo), patch.object(editor.Session, "_find_rs", return_value={}):
            self.session = editor.Session(Path("."), geo["uid"], [])
        self.auth = dict(csrf=self.session.csrf, revision=0)
        self.sample = dict(plane="axial", index=22, x=.5, y=.5, label=1)
        self.request = dict(self.auth, samples=[self.sample], label=3)

        def run(worker, params):
            image = nib.load(str(worker.folder / "crop.nii.gz"))
            array = np.asarray(image.dataobj, dtype=np.uint8).T.copy()
            self.calls.append((params, image.affine.copy()))
            if self.hook:
                self.hook(array)
            return array, "cpu"

        for mock in (patch.object(nv, "catalog", return_value=dict(labels=LABELS)),
                     patch.object(nv, "LIMIT", 15), patch.object(nv.Worker, "run", run),
                     patch.object(nv, "_measure_crop")):
            mock.start()
            self.addCleanup(mock.stop)
        self.addCleanup(nv.invalidate, self.session)

    def wait(self):
        q = nv._queue_of(self.session.id)
        with q.lock:
            thread = q.thread
        if thread:
            thread.join(10)
            self.assertFalse(thread.is_alive())
        return nv.queue_state(self.session, self.auth)["jobs"]

    def test_manual_suaviza_uma_vez_antes_da_previa_e_preserva_editadas(self):
        s = self.session
        existing = np.zeros_like(self.volume, dtype=bool)
        existing[4, 3, 2] = True
        s.masks[1] = existing.copy()
        s.rois[1] = dict(name="Liver_ai", editable=True, color=[1, 2, 3])
        s.dirty.add(1)
        with patch.object(nv, "suavizar_mascara", wraps=nv.suavizar_mascara) as smooth, \
                patch.object(s, "save", side_effect=AssertionError("gravação indevida")):
            out = nv.infer(s, self.request)
            self.assertEqual(smooth.call_count, 1)
            self.assertEqual(out["smooth_mm"], 1.)
            self.assertEqual(out["blocks"], 5)
            self.assertFalse(out["truncated"])
            self.assertEqual(s.revision, 0)
            self.assertEqual(len(s.rois), 1)
            token = out["preview_id"]
            mask = s.previews[token]["mask"].copy()
            self.assertTrue(np.all(mask[2:43, 7, 7]))
            self.assertTrue(nv.overlay(s, token, "axial", 0, 41)["polygons"])
            with self.assertRaises(editor.EditError):
                nv.apply(s, token, 3)
            state = nv.apply(s, token)
            self.assertEqual(smooth.call_count, 1)
            np.testing.assert_array_equal(s.masks[2], mask)
            np.testing.assert_array_equal(s.masks[1], existing)
            self.assertEqual(state["rois"][1]["name"], "Liver_ai (2)")
            s.history()
            self.assertEqual(list(s.rois), [1])
            s.history(True)
            np.testing.assert_array_equal(s.masks[2], mask)
            self.assertEqual(s.saved, {})

    def test_rotas_http_pedido_previa_e_aceite_sem_gravacao(self):
        from fastapi import FastAPI
        import radai_contour_edit_api as api
        import radai_contour_discovery as discovery
        app = FastAPI()
        with patch.object(discovery, "install"), patch.object(editor, "get_session", return_value=self.session):
            api.montar(app)
            routes = {r.path: r.endpoint for r in app.routes}

            def post(path, data):
                class Request:
                    headers = {}

                    async def stream(self):
                        yield json.dumps(data).encode()

                    async def receive(self):
                        await asyncio.Event().wait()

                return asyncio.run(routes[api.PREFIX + path](Request()))

            result = post("/ai-point", self.request)
            self.assertEqual(result["blocks"], 5)
            token = result["preview_id"]
            overlay = routes[api.PREFIX + "/overlay"](self.session.id, 0, "axial", 22, token)
            self.assertTrue(overlay["polygons"])
            self.assertFalse(self.session.rois)
            accepted = post("/nv-apply", dict(self.auth, preview_id=token))
            self.assertEqual(accepted["revision"], 1)
            queued = post("/nv-queue", dict(self.auth, revision=1, label=3, sample=self.sample))
            self.wait()
            job = post("/nv-queue-state", self.auth)["jobs"][0]
            self.assertEqual(job["job"], queued["job"])
            self.assertEqual(job["state"], "ready")
            self.assertEqual(len(self.session.rois), 1)
            post("/nv-queue-cancel", dict(self.auth, jobs=[job["job"]]))
            self.assertFalse(self.session.nv_results or self.session.saved)

    def test_seis_faces_e_borda_natural(self):
        for axis in range(3):
            for direction in (-1, 1):
                with self.subTest(axis=axis, direction=direction):
                    shape = [15, 15, 15]
                    shape[axis] = 35
                    mask = np.zeros(shape, dtype=np.uint8)
                    slices = [slice(0, 15) for _ in range(3)]
                    slices[axis] = slice(10, 25)
                    mask[tuple(slices)] = 3
                    front = list(nv._frontiers(mask, [tuple(slices)]))
                    self.assertEqual([f[2] for f in front], [-1, 1])
                    source, _, sign, contact = front[int(direction > 0)]
                    target = list(source)
                    target[axis] = slice(0, 15) if sign < 0 else slice(20, 35)
                    covered = [source]
                    candidate = np.full((15,) * 3, 3, dtype=np.uint8)
                    self.assertEqual(nv._extend(mask, covered, tuple(target), candidate,
                                                source, axis, sign, contact), (True, False))
                    self.assertEqual([f[2] for f in nv._frontiers(mask, covered)], [-sign])
                    np.testing.assert_array_equal(mask[tuple(target)], 3)

    def test_sem_expansao_no_limite_natural_ou_sem_contato(self):
        self.volume[:] = 0
        self.volume[:8, 5:10, 5:10] = 3
        out = nv.infer(self.session, dict(self.request, samples=[dict(self.sample, index=2)]))
        self.assertEqual(out["blocks"], 1)
        self.assertFalse(out["truncated"])

    def test_limite_avisa_e_nao_repete_bloco(self):
        with patch.object(nv, "MAX_BLOCKS", 3):
            out = nv.infer(self.session, self.request)
        self.assertEqual(out["blocks"], out["max_blocks"])
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(len({a[2, 3] for _, a in self.calls}), 3)
        self.assertTrue(out["truncated"])

    def test_falta_de_memoria_para_outro_bloco_mantem_aviso_de_corte(self):
        checks = 0

        def reserve(extra):
            nonlocal checks
            checks += 1
            if checks == 3:
                editor.fail("RESOURCE_LIMIT", "Teste")

        with patch.object(self.session, "_memory", side_effect=reserve):
            out = nv.infer(self.session, self.request)
        self.assertEqual(out["blocks"], 1)
        self.assertTrue(out["truncated"])

    def test_sem_continuidade_de_classe_nao_faz_ponte_entre_pulmoes(self):
        self.volume[self.volume == 3] = 7

        def change_side(block):
            if len(self.calls) == 2:
                block[:10, :, :] = np.where(block[:10, :, :] == 7, 9, 0)

        self.hook = change_side
        out = nv.infer(self.session, dict(self.request, label=-3))
        self.assertTrue(out["truncated"])
        self.assertFalse(self.session.previews[out["preview_id"]]["mask"][:10].any())

    def test_corte_de_uma_parte_adjacente_permanece_sinalizado_apos_cobrir_a_face(self):
        source = (slice(0, 9), slice(0, 5), slice(0, 5))
        target = (slice(6, 15), slice(0, 5), slice(0, 5))
        for continued in ((7,), (8,), (7, 8)):
            with self.subTest(continued=continued):
                mask = np.zeros((15, 5, 5), dtype=np.uint8)
                mask[:9, 2, 2] = 7
                mask[:9, 2, 3] = 8
                candidate = np.zeros((9, 5, 5), dtype=np.uint8)
                for code in continued:
                    candidate[:, 2, code - 5] = code
                covered = [source]
                front, = nv._frontiers(mask, covered)
                self.assertEqual(nv._extend(mask, covered, target, candidate, *front),
                                 (True, len(continued) < 2))
                self.assertFalse(list(nv._frontiers(mask, covered)))
                for code in (7, 8):
                    np.testing.assert_array_equal(mask[9:, 2, code - 5], code if code in continued else 0)

    def test_classe_sem_cruzamento_nao_propagada_pela_vizinha(self):
        source = (slice(0, 9), slice(0, 5), slice(0, 5))
        target = (slice(6, 15), slice(0, 5), slice(0, 5))
        mask = np.zeros((15, 5, 5), dtype=np.uint8)
        mask[:9, 2, 2] = 7
        candidate = np.zeros((9, 5, 5), dtype=np.uint8)
        candidate[:, 2, 2] = 7
        candidate[3:, 2, 3] = 9
        candidate[3:, 2, 4] = 7
        covered = [source]
        front, = nv._frontiers(mask, covered)
        self.assertEqual(nv._extend(mask, covered, target, candidate, *front), (True, False))
        np.testing.assert_array_equal(mask[:, 2, 2], 7)
        self.assertFalse(mask[:, 2, 3:].any())

    def test_bloco_sobre_duas_frentes_avisa_se_perder_o_segundo_ramo(self):
        for continue_branch in (False, True):
            with self.subTest(continue_branch=continue_branch):
                mask = np.zeros((15, 15, 3), dtype=np.uint8)
                mask[5:11, 5, 1] = mask[5, 5:13, 1] = 7
                mask[10, 5:9, 1] = mask[5:9, 12, 1] = 7
                covered = [(slice(a, a + 9), slice(b, b + 9), slice(0, 3))
                           for a, b in ((0, 0), (6, 0), (0, 6))]
                target = (slice(6, 15), slice(6, 15), slice(0, 3))
                candidate = np.zeros((9, 9, 3), dtype=np.uint8)
                candidate[4, :7, 1] = 7
                if continue_branch:
                    candidate[:5, 6, 1] = 7
                fronts = list(nv._frontiers(mask, covered))
                self.assertEqual(len(fronts), 2)
                front = next(f for f in fronts if f[0] == covered[1])
                self.assertEqual(nv._extend(mask, covered, target, candidate, *front),
                                 (True, not continue_branch))
                self.assertFalse(list(nv._frontiers(mask, covered)))
                self.assertEqual(mask[9, 12, 1], 7 if continue_branch else 0)

    def test_refinamentos_nos_blocos_expandidos_em_coordenadas_locais(self):
        samples = [self.sample, dict(self.sample, index=35, label=0), dict(self.sample, index=8)]
        out = nv.infer(self.session, dict(self.request, samples=samples))
        self.assertFalse(out["truncated"])
        self.assertEqual(self.calls[0][0]["points"], [[7, 7, 7]])
        observed = []
        for params, affine in self.calls:
            for (x, y, z), fg in zip(params["points"], params["point_labels"]):
                self.assertTrue(all(0 <= v < 15 for v in (x, y, z)))
                observed.append((round(affine[2, 3] / 1.5) + z, fg))
        self.assertIn((35, 0), observed)
        self.assertIn((8, 1), observed)
        self.assertNotIn((35, 1), observed)

    def test_refinamento_fora_dos_blocos_processados_e_recusado(self):
        self.volume[25:] = 0
        samples = [self.sample, dict(self.sample, index=35, label=0)]
        with self.assertRaises(editor.EditError) as exc:
            nv.infer(self.session, dict(self.request, samples=samples))
        self.assertEqual(exc.exception.code, "NV_POINT")
        self.assertTrue(self.calls)
        self.assertFalse(self.session.previews)

    def test_exclusao_na_semente_automatica_tem_prioridade(self):
        samples = [self.sample, dict(self.sample, index=39, label=0)]
        nv.infer(self.session, dict(self.request, samples=samples))
        blocks_with_exclusion = 0
        for params, affine in self.calls:
            prompts = [(x, y, round(affine[2, 3] / 1.5) + z, fg)
                       for (x, y, z), fg in zip(params["points"], params["point_labels"])]
            self.assertNotIn((7, 7, 39, 1), prompts)
            self.assertEqual(prompts[0][-1], 1)
            blocks_with_exclusion += (7, 7, 39, 0) in prompts
        self.assertEqual(blocks_with_exclusion, 2)

    def test_semente_e_exclusao_em_voxels_distintos_apos_reamostragem(self):
        mask = np.zeros((15, 5, 5), dtype=np.uint8)
        mask[:9, 2, 2] = 7
        source = (slice(0, 9), slice(0, 5), slice(0, 5))
        target = (slice(3, 12), slice(0, 5), slice(0, 5))
        seed = np.array([8, 2, 2])
        excluded = np.array([7, 2, 2])
        replacement = nv._avoid_exclusions(seed, [excluded], mask, source, target, (.75, 1.5, 1.5))
        np.testing.assert_array_equal(replacement, [5, 2, 2])
        mask[:6] = 0
        with self.assertRaises(editor.EditError) as exc:
            nv._avoid_exclusions(seed, [excluded], mask, source, target, (.75, 1.5, 1.5))
        self.assertEqual(exc.exception.code, "NV_POINT")

    def test_exclusao_impossivel_em_composto_sem_pontos_e_recusada(self):
        self.volume[self.volume == 3] = 7
        samples = [self.sample, dict(self.sample, index=25, label=0)]
        with self.assertRaises(editor.EditError) as exc:
            nv.infer(self.session, dict(self.request, label=-1, samples=samples))
        self.assertEqual(exc.exception.code, "NV_POINT")
        self.assertFalse(self.calls or self.session.previews)

    def test_passo_fracionario_preserva_contato_no_ultimo_plano(self):
        volume = np.ones((12, 12, 12), dtype=np.float32)
        sampled, _, _, step = nv.model_input(volume, (1, 1, 1), np.eye(4), np.array([[4, 4, 4]]))
        restored = nv.restore_binary(sampled > 0, step, volume.shape)
        self.assertTrue(restored[-1, -1, -1])

    def test_ilhas_desconexas_e_continuidade_ambigua(self):
        self.volume[0:45, :2, :2] = 3
        self.volume[10:15, 5:10, 5:10] = 0
        out = nv.infer(self.session, self.request)
        mask = self.session.previews[out["preview_id"]]["mask"]
        self.assertFalse(mask[:, 0, 0].any())
        self.assertFalse(mask[:10].any())
        self.assertTrue(out["truncated"])

    def test_compostos_separam_lados_e_preservam_partes_desconexas(self):
        self.volume[:] = 0
        self.volume[:, 5:10, 6:9] = 7
        self.volume[:, 5:10, 1:4] = 8
        self.volume[:, 5:10, 11:14] = 9
        for code, expected in ((-1, [7, 8]), (-3, [7, 8, 9])):
            with self.subTest(code=code):
                self.calls.clear()
                out = nv.infer(self.session, dict(self.request, label=code))
                self.assertFalse(out["truncated"])
                self.assertTrue(all(p == {"label_prompt": expected} for p, _ in self.calls))
                mask = self.session.previews[out["preview_id"]]["mask"]
                self.assertTrue(mask[:, 7, 2].all() and mask[:, 7, 7].all())
                self.assertEqual(mask[:, 7, 12].all(), code == -3)

    def test_composto_de_ponto_usa_classe_do_modelo_e_semente_no_recobrimento(self):
        self.volume[self.volume == 3] = 16
        out = nv.infer(self.session, dict(self.request, label=-101))
        self.assertFalse(out["truncated"])
        for params, affine in self.calls:
            self.assertEqual(params["label_prompt"], [16])
            self.assertEqual(params["point_labels"][0], 1)
            x, y, z = params["points"][0]
            self.assertEqual(self.volume[round(affine[2, 3] / 1.5) + z, y, x], 16)

    def test_cancelar_durante_expansao_manual_sem_publicar_previa(self):
        cancelled = threading.Event()

        def cancel(_):
            status = nv.queue_state(self.session, self.auth)
            if status["manual"]["blocks"] == 2:
                cancelled.set()

        self.hook = cancel
        with self.assertRaises(editor.EditError) as exc:
            nv.infer(self.session, self.request, cancelled.is_set)
        self.assertEqual(exc.exception.code, "NV_CANCEL")
        self.assertEqual(len(self.calls), 2)
        self.assertFalse(self.session.previews)
        self.assertIsNone(nv.queue_state(self.session, self.auth)["manual"])

    def test_cancelamento_manual_nao_interrompe_fila_que_aguarda_o_motor(self):
        entered, finish, stop = threading.Event(), threading.Event(), threading.Event()

        def hold(_):
            if len(self.calls) == 1:
                entered.set()
                finish.wait(10)

        s = self.session
        self.hook = hold
        with ThreadPoolExecutor(max_workers=1) as pool:
            job = pool.submit(nv.infer, s, dict(self.request, _execution="manual"), stop.is_set)
            self.assertTrue(entered.wait(10))
            try:
                nv.enqueue(s, dict(self.auth, sample=self.sample, label=3))
                stop.set()
                nv.cancel_manual(s, "manual")
            finally:
                finish.set()
            with self.assertRaises(editor.EditError):
                job.result(10)
        self.assertFalse(s.previews)
        self.assertEqual(self.wait()[0]["state"], "ready")

    def test_desconexao_tardia_invalida_apenas_o_pedido_correspondente(self):
        s = self.session
        preview = nv.infer(s, dict(self.request, _execution="novo"))
        nv.cancel_manual(s, "anterior")
        self.assertIn(preview["preview_id"], s.previews)
        nv.cancel_manual(s, "novo")
        self.assertFalse(s.previews)

    def test_previa_compacta_da_fila_igual_ao_volume_obliquo_e_invertido(self):
        from radai_mpr_geometry import PatientGrid
        a = np.deg2rad(17)
        c, sn = np.cos(a), np.sin(a)
        mask = self.volume == 3
        box = nv._tight_box(mask, [0] * 3)
        for direction in (np.diag([-1., -1., 1.]), [[1, 0, 0], [0, c, -sn], [0, sn, c]]):
            grid = PatientGrid(mask.shape, (2., 1., 1.2), (15., 7., 6.), direction)
            for axis, n in enumerate(grid.shape):
                for k in range(n):
                    plane = nv._sample_queued(grid, dict(slices=box, bits=mask[box]), axis, k)
                    np.testing.assert_array_equal(plane, grid.sample(mask, axis, k))

    def test_sem_ancora_no_composto_nao_recupera_ilha_distante(self):
        self.volume[:] = 0
        self.volume[:, 2:5, 2:5] = 7
        with self.assertRaises(editor.EditError) as exc:
            nv.infer(self.session, dict(self.request, label=-1))
        self.assertEqual(exc.exception.code, "NV_UNKNOWN")

    def test_fila_permite_previa_e_aceite_independente_sem_outra_suavizacao(self):
        s = self.session
        with patch.object(nv, "suavizar_mascara", wraps=nv.suavizar_mascara) as smooth:
            for mm in (1., 1.5):
                nv.enqueue(s, dict(self.auth, sample=self.sample, label=3, smooth_mm=mm))
            jobs = self.wait()
            self.assertFalse(s.rois or s.dirty)
            self.assertEqual(smooth.call_count, 2)
            for job in jobs:
                self.assertEqual(job["state"], "ready")
                self.assertFalse(job["truncated"])
                self.assertGreater(job["blocks"], 1)
                token = job["preview_id"]
                self.assertTrue(nv.overlay(s, token, "axial", 0, 40)["polygons"])
                entry = s.nv_results[token]
                expected = np.zeros(self.volume.shape, dtype=bool)
                expected[entry["slices"]] = entry["bits"]
                nv.apply(s, token)
                np.testing.assert_array_equal(expected, s.mask(max(s.rois)))
                with self.assertRaises(editor.EditError):
                    nv.apply(s, token)
            self.assertEqual(smooth.call_count, 2)
            self.assertFalse(s.nv_results)
            self.assertFalse(s.saved)

    def test_troca_de_fonte_descarta_fila_pronta_e_pedido_em_transito(self):
        s = self.session
        data = dict(self.auth, sample=self.sample, label=3)
        nv.enqueue(s, data)
        token = self.wait()[0]["preview_id"]
        s.import_rs("")
        self.assertFalse(s.nv_results)
        self.assertFalse(nv.queue_state(s, self.auth)["jobs"])
        for op in (lambda: nv.apply(s, token), lambda: nv.enqueue(s, data),
                   lambda: nv.overlay(s, token, "axial", 0, 23)):
            with self.assertRaises(editor.EditError):
                op()

    def test_cancelar_ou_trocar_fonte_durante_expansao_na_fila(self):
        s = self.session
        for cancel in (True, False):
            with self.subTest(cancel=cancel):
                self.calls.clear()
                entered, finish = threading.Event(), threading.Event()

                def hold(_):
                    if len(self.calls) == 2:
                        entered.set()
                        finish.wait(10)

                self.hook = hold
                jid = nv.enqueue(s, dict(self.auth, sample=self.sample, label=3))["job"]
                self.assertTrue(entered.wait(10))
                q = nv._queue_of(s.id)
                thread = q.thread
                try:
                    self.assertEqual(nv.queue_state(s, self.auth)["jobs"][0]["blocks"], 2)
                    if cancel:
                        nv.queue_cancel(s, dict(self.auth, jobs=[jid]))
                    else:
                        with s.lock:
                            s.import_rs("")
                finally:
                    finish.set()
                    thread.join(10)
                self.assertFalse(thread.is_alive())
                self.assertEqual(len(self.calls), 2)
                self.assertFalse(getattr(s, "nv_results", {}))
                self.assertFalse(s.previews or s.rois or s.dirty)

    def test_limite_de_memoria_e_alvo_existente(self):
        for override in (dict(roi=1), dict(mode="replace"), dict(smooth_mm=-1), dict(smooth_mm=True)):
            with self.assertRaises(editor.EditError):
                nv.infer(self.session, dict(self.request, **override))
        with patch.object(editor, "MAX_MEMORY", 1), self.assertRaises(editor.EditError) as exc:
            nv.infer(self.session, self.request)
        self.assertEqual(exc.exception.code, "RESOURCE_LIMIT")
        self.assertFalse(self.calls)

    def test_falta_de_memoria_da_estacao_tem_motivo_proprio(self):
        import radai_cleaner
        from radai_contour_edit_i18n import ERRORS
        livre = dict(livre_mb=2000, commit_livre_mb=3000)
        with patch.object(nv, "memory", return_value=(1, 8 * 1024 ** 3)), \
             patch.object(radai_cleaner, "memoria_da_estacao", return_value=livre), \
             self.assertRaises(editor.EditError) as exc:
            self.session._memory()
        self.assertEqual(exc.exception.code, "LOW_MEMORY")
        self.assertEqual(set(ERRORS["LOW_MEMORY"]), set(ERRORS["RESOURCE_LIMIT"]))


if __name__ == "__main__":
    unittest.main()
