"""Fila de cliques do VISTA: agrupamento, compostos, nome e cor da suíte, inserção fora da revisão."""
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'app'), str(ROOT / 'tools')]
sys.stdout.reconfigure(encoding="utf-8")
import numpy as np
import radai_contour_edit as editor
import radai_nv_click as nv
from test_editor_mpr_8315 import phantom

HEART = dict(id=51, key='heart', roi='Heart_ai', label='Heart_ai', name='Coração', color=[190, 40, 40], group='chest')
CORD = dict(id=52, key='spinal_cord', roi='SpinalCord_ai', label='SpinalCord_ai', name='Medula', color=[244, 214, 49], group='anatomy')
LOBE_R = dict(id=61, key='lung_upper_lobe_right', roi='Lung_Upper_R_ai', label='Lung_Upper_R_ai', name='Lobo', color=[1, 2, 3], group='chest')
LOBE_L = dict(id=62, key='lung_upper_lobe_left', roi='Lung_Upper_L_ai', label='Lung_Upper_L_ai', name='Lobo', color=[1, 2, 3], group='chest')
LUNG_R = dict(id=-1, key='lung_right', roi='Lung_R_ai', label='Lung_R_ai', name='Pulmão direito', color=[116, 188, 239], group='chest', parts=[61])
LUNG_L = dict(id=-2, key='lung_left', roi='Lung_L_ai', label='Lung_L_ai', name='Pulmão esquerdo', color=[134, 202, 251], group='chest', parts=[62])
LUNGS = dict(id=-3, key='lungs', roi='Lungs_ai', label='Lungs_ai', name='Pulmões', color=[95, 172, 215], group='chest', parts=[61, 62])
CATALOG = dict(labels=[HEART, CORD, LOBE_R, LOBE_L, LUNG_R, LUNG_L, LUNGS])


def sample(x, y, index=5):
    return dict(plane='axial', index=index, x=x, y=y, label=1)


class Fila(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        uid, paths = phantom(Path(self.tmp.name), 'CT')
        self.session = editor.Session(Path(self.tmp.name), uid, paths)
        self.calls = []

    def tearDown(self):
        nv.close_queue(self.session.id)
        nv.release(self.session.id)
        self.tmp.cleanup()

    def fake_run(self, worker, params):
        import nibabel as nib
        self.calls.append(params)
        shape = nib.load(str(worker.folder / 'crop.nii.gz')).shape[::-1]
        out = np.zeros(shape, dtype=np.uint8)
        wanted = params['label_prompt']

        edges = np.linspace(0, shape[2], len(wanted) + 1).astype(int)
        for c, a, b in zip(wanted, edges[:-1], edges[1:]):
            out[:, :, a:b] = c
        return out, 'cpu'

    def wait_idle(self):
        q = nv._queue_of(self.session.id)
        limit = time.monotonic() + 20
        while time.monotonic() < limit:
            with q.lock:
                idle = q.thread is None and not any(j['state'] in ('queued', 'running') for j in q.jobs)
            if idle:
                return nv.queue_state(self.session, dict(csrf=self.session.csrf))['jobs']
            time.sleep(.05)
        self.fail('a fila não terminou')

    def test_cliques_proximos_saem_numa_inferencia_e_entram_com_nome_e_cor(self):
        gate = threading.Event()

        def slow(worker, params):
            gate.wait(10)
            return self.fake_run(worker, params)
        auth = dict(csrf=self.session.csrf)
        with patch.object(nv, 'catalog', return_value=CATALOG), patch.object(nv.Worker, 'run', slow):

            first = nv.enqueue(self.session, dict(auth, label=52, sample=sample(.5, .5)))['job']
            time.sleep(.3)
            nv.enqueue(self.session, dict(auth, label=51, sample=sample(.45, .5)))
            nv.enqueue(self.session, dict(auth, label=-1, sample=sample(.55, .5)))
            gate.set()
            jobs = self.wait_idle()
        self.assertEqual([(j["state"], j["error_code"]) for j in jobs], [("ready", None)] * 3)
        self.assertEqual(len(self.calls), 2)
        self.assertIn('points', self.calls[0])
        self.assertEqual(self.calls[1], {'label_prompt': [51, 61]})
        self.assertIsNone(next(j for j in jobs if j['job'] == first)['group'])
        self.assertEqual(len({j['group'] for j in jobs if j['job'] != first}), 1)

        self.session.bump()
        for job in jobs:
            nv.apply(self.session, job['preview_id'], 1.0)
        rois = {r['name']: r for r in self.session.state()['rois']}
        self.assertEqual(set(rois), {'SpinalCord_ai', 'Heart_ai', 'Lung_R_ai'})
        self.assertEqual(rois['Heart_ai']['color'], [190, 40, 40])
        self.assertEqual(rois['Lung_R_ai']['color'], [116, 188, 239])
        self.assertEqual(nv.queue_state(self.session, auth)['jobs'], [])
        self.assertEqual(self.session.nv_results, {})

    def test_cliques_distantes_rodam_em_sequencia(self):
        auth = dict(csrf=self.session.csrf)
        gate = threading.Event()

        def slow(worker, params):
            gate.wait(10)
            return self.fake_run(worker, params)
        size = nv.crop_size(self.session)
        with patch.object(nv, 'catalog', return_value=CATALOG), patch.object(nv.Worker, 'run', slow), \
                patch.object(nv, 'crop_size', return_value=np.maximum(size // 4, 2)):
            nv.enqueue(self.session, dict(auth, label=52, sample=sample(.5, .5)))
            time.sleep(.3)
            nv.enqueue(self.session, dict(auth, label=51, sample=sample(.05, .05)))
            nv.enqueue(self.session, dict(auth, label=-2, sample=sample(.95, .95)))
            gate.set()
            jobs = self.wait_idle()
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.calls[2], {'label_prompt': [62]})
        self.assertTrue(all(j['group'] is None for j in jobs))

    def test_cancelar_tira_da_fila_e_descarta_o_resultado(self):
        auth = dict(csrf=self.session.csrf)
        gate = threading.Event()
        started = threading.Event()

        def slow(worker, params):
            started.set()
            gate.wait(10)
            return self.fake_run(worker, params)
        with patch.object(nv, 'catalog', return_value=CATALOG), patch.object(nv.Worker, 'run', slow):
            running = nv.enqueue(self.session, dict(auth, label=52, sample=sample(.5, .5)))['job']
            self.assertTrue(started.wait(10))
            queued = nv.enqueue(self.session, dict(auth, label=51, sample=sample(.45, .5)))['job']
            left = nv.queue_cancel(self.session, dict(auth, jobs=[running, queued]))['jobs']
            self.assertEqual([(j['job'], j['state']) for j in left], [(running, 'cancelled')])
            gate.set()
            jobs = self.wait_idle()
        self.assertEqual(jobs, [])
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(getattr(self.session, 'nv_results', {}))
        self.assertFalse(self.session.rois)

    def test_falta_de_memoria_repete_uma_vez_no_fim_da_fila(self):
        auth = dict(csrf=self.session.csrf)
        falhas, ordem = {51: 1, 62: 9}, []

        def aperta(worker, params):
            classes = params['label_prompt']
            ordem.append(classes)
            for c in classes:
                if falhas.get(c, 0) > 0:
                    falhas[c] -= 1
                    raise MemoryError()
            return self.fake_run(worker, params)
        gate, pegou = threading.Event(), threading.Event()
        real = nv._run_group

        def espera(*a):
            pegou.set()
            gate.wait(10)
            return real(*a)
        with patch.object(nv, 'catalog', return_value=CATALOG), patch.object(nv.Worker, 'run', aperta), \
                patch.object(nv, '_run_group', espera):
            for label, x in ((51, .45), (-2, .5), (52, .55)):
                nv.enqueue(self.session, dict(auth, label=label, sample=sample(x, .5)))
                self.assertTrue(pegou.wait(10), 'a primeira sai sozinha antes de as outras entrarem')
            gate.set()
            jobs = {j['label']: j for j in self.wait_idle()}
        self.assertEqual({k: (j['state'], j['error_code']) for k, j in jobs.items()},
                         {51: ('ready', None), 52: ('ready', None), -2: ('failed', 'LOW_MEMORY')})
        self.assertEqual(ordem, [[51], [52, 62], [51], [62], [52]], 'cada uma repete uma vez, sozinha, depois das outras')

    def test_repeticao_espera_a_memoria_e_aceita_cancelamento(self):
        auth = dict(csrf=self.session.csrf)
        livre = threading.Event()
        pedidos = []

        def memoria(extra=0):
            pedidos.append(extra)
            if not livre.is_set():
                editor.fail('LOW_MEMORY', 'sem memória')
        with patch.object(nv, 'catalog', return_value=CATALOG), patch.object(self.session, '_memory', memoria), \
                patch.object(nv.Worker, 'run', lambda worker, params: self.fake_run(worker, params)):
            nv.enqueue(self.session, dict(auth, label=51, sample=sample(.5, .5)))
            time.sleep(1.2)
            self.assertGreaterEqual(len(pedidos), 2)
            livre.set()
            self.assertEqual([j['state'] for j in self.wait_idle()], ['ready'])
            livre.clear()
            job = nv.enqueue(self.session, dict(auth, label=52, sample=sample(.5, .5)))['job']
            time.sleep(.8)
            nv.queue_cancel(self.session, dict(auth, jobs=[job]))
            self.assertEqual([j['state'] for j in self.wait_idle()], ['ready'])

    def test_token_e_classe_sao_conferidos(self):
        with patch.object(nv, 'catalog', return_value=CATALOG):
            with self.assertRaises(editor.EditError) as bad:
                nv.enqueue(self.session, dict(csrf='x', label=51, sample=sample(.5, .5)))
            self.assertEqual(bad.exception.code, 'INVALID_TOKEN')
            with self.assertRaises(editor.EditError) as bad:
                nv.enqueue(self.session, dict(csrf=self.session.csrf, label=999, sample=sample(.5, .5)))
            self.assertEqual(bad.exception.code, 'NV_POINT')


class NomeECor(unittest.TestCase):
    def test_torax_inclui_esterno_e_deduplica_apenas_modelos_de_fabrica(self):
        import radai_config
        sternum = dict(id=64, key='sternum', roi='Sternum_ai')
        labels = CATALOG['labels'] + [sternum]
        copy = dict(cod='torax_mama', nome='Tórax / Mama', modalidade='CT',
                    estruturas=['Heart_ai', 'Sternum_ai', 'Lung_R_ai', 'Lung_L_ai', 'SpinalCord_ai'])
        exemplo = dict(copy, cod='exemplo_mama_direita', exemplo=True, estruturas=['Heart_ai'])
        with patch.object(radai_config, 'protocolos_padrao_como_proprios', return_value=[copy, exemplo]), \
                patch.object(radai_config, 'protocolos_proprios', return_value=[copy, dict(copy, cod='meu')]):
            out = nv.templates(labels)
        ids = {p['id']: p['labels'] for p in out}
        self.assertEqual(ids['click:torax'], [-1, -2, 51, 52, 64])
        self.assertNotIn('click:mama', ids)
        self.assertNotIn('padrao:torax_mama', ids)
        self.assertNotIn('padrao:exemplo_mama_direita', ids)
        self.assertEqual(ids['proprio:torax_mama'], ids['proprio:meu'])

    def test_nome_tg263_e_cor_da_suite(self):
        import engine
        item = nv._item(5, 'heart', 'Coração', {'modo': 'padrao', 'nomes': {}, 'cores': {}}, {})
        self.assertEqual(item['roi'], 'Heart_ai')
        self.assertEqual(item['label'], 'Heart_ai')
        self.assertEqual(item['color'], [int(v) for v in engine._color('heart')])

    def test_nome_e_cor_proprios_da_estacao(self):
        cfg = {'modo': 'proprios', 'nomes': {'Heart_ai': 'CORACAO'}, 'cores': {'Heart_ai': [10, 20, 30]}}
        item = nv._item(5, 'heart', 'Coração', cfg, {'Heart_ai': 'CORACAO'})
        self.assertEqual(item['label'], 'CORACAO')
        self.assertEqual(item['color'], [10, 20, 30])

    def test_compostos_dos_pulmoes(self):
        import engine
        self.assertEqual(set(nv.compound_parts('lungs')),
                         set(engine.COMPOSTOS['lung_right']) | set(engine.COMPOSTOS['lung_left']))
        self.assertEqual(engine.nome_clinico('lung_right'), 'Lung_R_ai')

    def test_modelo_do_protocolo_pula_o_que_nao_existe_e_a_uniao_dos_pulmoes(self):
        import radai_config
        padrao = [dict(cod='torax', nome='Tórax', modalidade='CT',
                       estruturas=['Breast_L_ai', 'Heart_ai', 'Lung_L_ai', 'Lung_R_ai', 'Lungs_ai', 'SpinalCord_ai']),
                  dict(cod='coluna_rm', nome='Coluna', modalidade='MR', estruturas=['SpinalCord_ai'])]
        proprio = [dict(id='p1', nome='Meu', modalidade='CT', estruturas=['Lungs_ai', 'Heart_ai'])]
        with patch.object(radai_config, 'protocolos_padrao_como_proprios', return_value=padrao), \
                patch.object(radai_config, 'protocolos_proprios', return_value=proprio):
            out = nv.templates(CATALOG['labels'])
        click = [o for o in out if o['origin'] == 'click']
        self.assertTrue(click and all(o['id'].startswith('click:') and o['labels'] for o in click), click)
        self.assertEqual(out[:len(click)], click, 'os protocolos do Click vêm primeiro')
        out = out[len(click):]
        self.assertEqual(out, [
            dict(id='proprio:p1', name='Meu', origin='proprio', labels=[-3, 51]),
        ])


if __name__ == '__main__':
    unittest.main()
