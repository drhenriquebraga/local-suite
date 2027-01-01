import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
_PROFILE = tempfile.TemporaryDirectory(prefix='radai_lung_test_profile_')
for _key in ('LOCALAPPDATA', 'APPDATA', 'RADAI_TMP', 'RADAI_CALIB_DIR', 'RADAI_REGISTRO_DIR'):
    os.environ[_key] = str(Path(_PROFILE.name) / _key)
    Path(os.environ[_key]).mkdir()
os.environ.update(RADAI_URL_VERSOES='0', RADAI_NOTIFICACAO='0')
sys.path[:0] = [str(ROOT / 'app'), str(ROOT / 'tools')]
import _componentes
_componentes.ligar_caminho()
import numpy as np
import SimpleITK as sitk
import radai_lung as L


class Lung814(unittest.TestCase):
    def test_vigia_busca_nodulos_em_todo_torax_e_o_turno_antigo_abre(self):
        import ast
        import json
        import re
        import radai_queue_state as Q
        import radai_topography as T
        import radai_batch as B
        tree = ast.parse((ROOT / 'app' / 'radai_watcher.py').read_text(encoding='utf-8'))
        names = {'_tasks_pela_anatomia', '_ligar_a_fila_da_estacao', 'conferir_temporarios', 'CHAVES_DO_TURNO'}
        nome = lambda n: getattr(n, 'name', None) or (n.targets[0].id if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) else None)
        selected = ast.Module(body=[n for n in tree.body if nome(n) in names], type_ignores=[])
        ns = {'json': json, 're': re, 'wlog': lambda *a: None, 'tasks_pela_modalidade': lambda tasks, *a, **kw: tasks,
              'soltar_trava_morta': lambda *a: None,
              'serie_da_varredura': lambda *a: (None, None)}
        exec(compile(selected, str(ROOT / 'app' / 'radai_watcher.py'), 'exec'), ns)
        ref = sitk.Image([4, 4, 4], sitk.sitkInt16)
        def tarefas(regiao, modalidade='CT', ja=()):
            anatomia = {'regioes': [regiao], 'laudo': [], 'coracao_cm3': 0}
            with patch.object(T, 'anatomia_da_base', return_value=anatomia), \
                 patch.object(T, 'tasks_da_anatomia', return_value=([], [], 'synthetic')):
                return ns['_tasks_pela_anatomia'](Mock(TASKS_DE_ACHADO=set()), {}, {}, ref, {'modalidade': modalidade}, list(ja))
        self.assertEqual(['lung_nodules'], tarefas('torax'))
        self.assertEqual([], tarefas('torax', ja=['lung_nodules']))
        self.assertEqual([], tarefas('abdome'))
        self.assertEqual([], tarefas('torax', 'MR'))
        self.assertFalse(ns['conferir_temporarios']({'LUNG_NODULES': '1'})[2])
        self.assertIn('XPTO', ns['conferir_temporarios']({'LUNG_NODULES': '1', 'XPTO': '1'})[2])
        Q.carregar(conferir_origens=False)
        Q.overnight(True, temporarios={'LUNG_NODULES':'0'})
        Q.autorizar_turno()
        self.assertTrue(next(c for c in Q.cards() if c['tipo'] == 'overnight')['iniciar_pedido'])
        with patch.object(Q, '_CARDS', []), patch.object(B, 'armar_relogio_do_complemento'):
            ns['_ligar_a_fila_da_estacao']()
            self.assertFalse(next(c for c in Q.cards() if c['tipo'] == 'overnight')['iniciar_pedido'])
            self.assertFalse(ns['conferir_temporarios'](Q.config_do_turno()['temporarios'])[2])
        Q.overnight(False)

    def test_a_folha_do_turno_nao_pergunta_pelo_nodulo(self):
        import json
        import shutil
        import subprocess
        import radai_batch as B
        node = shutil.which('node')
        self.assertIsNotNone(node)
        def fonte(nome):
            inicio = 'function ' + nome + '('
            return inicio + B.JS_VIGIA.split(inicio, 1)[1].split('\nfunction ', 1)[0]
        program = """
let NIGHT_ON=false;
function _ovQ(){return null}
const document={querySelectorAll:()=>[]};
function filaEstadoPintar(){}
function fetch(url,o){console.log(o.body);return Promise.resolve({json:()=>Promise.resolve({})})}
""" + '\n'.join(fonte(n) for n in ('_ovValores','filaOvernight')) + """
filaOvernight(true,_ovValores());
"""
        result = subprocess.run([node, '-e', program], text=True, capture_output=True, check=True)
        self.assertEqual(sorted(json.loads(result.stdout)['temporarios']), ['DAYS_BACK', 'MODALITIES', 'ROOT', 'ROOTS'])
        self.assertNotIn('ov_lung', B._corpo_da_folha_do_turno())
        self.assertNotIn('LUNG_NODULES', B.JS_VIGIA)

    def test_mr_full_study_actual_rtstruct_and_custom_union(self):
        import engine
        import pydicom
        import make_test_series
        import radai_output as O
        from datetime import datetime
        with tempfile.TemporaryDirectory() as folder:
            serie = Path(folder) / 'MR'
            make_test_series.escreve_serie(str(serie), 'SYNTHETIC-MR', datetime(2026, 11, 8), 12)
            for file in serie.glob('*.dcm'):
                ds = pydicom.dcmread(file)
                ds.Modality = 'MR'
                ds.SOPClassUID = pydicom.uid.MRImageStorage
                ds.file_meta.MediaStorageSOPClassUID = pydicom.uid.MRImageStorage
                ds.save_as(file, enforce_file_format=True)
            def box(z, y, x):
                a = np.zeros((12, 128, 128), bool)
                a[z:z+4, y:y+12, x:x+12] = True
                return a
            raw = {'total_mr': {'liver': box(4, 40, 40), 'iliopsoas_left': box(3, 70, 70)},
                   'liver_segments_mr': {'liver_segment_1': box(4, 40, 40)},
                   'liver_lesions_mr': {'liver_lesions': box(5, 43, 43)}}
            out = Path(folder) / 'output'
            out.mkdir()
            sd = O.Saida(engine, str(serie), str(out), 'RS_RadAI_SYNTHETIC.dcm',
                         tasks=list(raw), versao='synthetic', modalidade='MR', suavizar_mm=0)
            sd.full_e_oar(raw, modo='perso', anatomia_geral_full=True,
                          protocolo={'modalidade':'MR', 'estruturas':['liver', 'iliopsoas_left'],
                                          'merges':[{'nome':'CustomUnion','de':['liver','iliopsoas_left']}]})
            files = list(out.glob('*.dcm'))
            full = pydicom.dcmread(next(p for p in files if 'FULL_' in p.name))
            study = pydicom.dcmread(next(p for p in files if 'FULL_' not in p.name))
            names_full = {str(r.ROIName) for r in full.StructureSetROISequence}
            names_study = {str(r.ROIName) for r in study.StructureSetROISequence}
            self.assertTrue(any('Iliops' in n for n in names_full), names_full)
            self.assertFalse(any('Iliops' in n for n in names_study), names_study)
            for name in ('liver_seg', 'liver_lesions'):
                self.assertTrue(any(n.startswith(name) for n in names_full), names_full)
                self.assertTrue(any(n.startswith(name) for n in names_study), names_study)
            self.assertEqual(study.ApprovalStatus, 'UNAPPROVED')

    def test_receipt_copy_to_other_station_and_tampering(self):
        import shutil
        import make_test_series
        import radai_lung_receipts as R
        from datetime import datetime
        with tempfile.TemporaryDirectory() as base:
            folder = Path(base) / 'station_a'
            folder.mkdir()
            make_test_series.escreve_serie(str(folder), 'SYNTHETIC', datetime(2026, 11, 8), 12)
            markers = {k: Mock(return_value=True) for k in ('claim', 'renovar', 'unclaim')}
            markers['lock_e_meu'] = Mock(return_value=(True, 'synthetic'))
            cfg = {'min_cortes': 5, 'marcadores': markers}
            s = L.varrer(str(folder), cfg)[0]
            mask = np.zeros((12, 128, 128), bool)
            mask[4:7, 40:45, 40:45] = True
            with patch.object(L, 'inferir', return_value=mask):
                receipt = L.processar_serie(s, cfg)
            copied = Path(base) / 'station_b'
            shutil.copytree(folder, copied)
            for n, p in enumerate(copied.glob('CT*.dcm')):
                p.rename(p.with_name('renamed_%d.dcm' % n))
            other = L.varrer(str(copied), cfg)[0]
            received = []
            with patch.object(L, 'inferir', side_effect=AssertionError('must reuse')):
                r = L.processar_serie(other, dict(cfg, receber_resultado=lambda ref, m, lungs: received.append(m)))
            self.assertTrue(r['reutilizado'])
            np.testing.assert_array_equal(received[0], mask)
            output = copied / receipt['outputs'][0]['name']
            output.write_bytes(output.read_bytes() + b'tamper')
            self.assertIsNone(R.ler(other, receipt['assinatura']))

    def test_export_individual_itvs_with_gap_is_unapproved_and_referenced(self):
        import pydicom
        import make_test_series
        import radai_lung_4d as F
        import radai_lung_itv as I
        from datetime import datetime
        with tempfile.TemporaryDirectory() as folder:
            make_test_series.escreve_serie(folder, 'SYNTHETIC', datetime(2026, 11, 8), 12)
            markers = {k: Mock(return_value=True) for k in ('claim', 'renovar', 'unclaim')}
            markers['lock_e_meu'] = Mock(return_value=(True, 'synthetic'))
            cfg = {'min_cortes': 5, 'marcadores': markers}
            s = L.varrer(folder, cfg)[0]
            with L.abrir_serie(s) as (_, ref, _):
                a = np.zeros((12, 128, 128), bool)
                a[4:7, 30:35, 30:35] = True
                a[4:7, 70:75, 70:75] = True
                pecas = [F.recortar(m, ref) for m in (a, np.roll(a, 1, axis=2))]
            phases = [dict(s, _lung_id=str(p), fase_respiratoria=p) for p in (0, 50, 80)]
            result = I.Resultado(phases)
            for phase, found in (('0', pecas[0]), ('50', []), ('80', pecas[1])):
                result.receber(phase, {'estado': 'positivo' if found else 'vazio', 'motivo': None, 'pecas': found, 'pulmoes': None})
            for track in ('N001', 'N002'):
                result.montar(track, {'0', '50', '80'}, 0, phases[0])
            reference, grid, masks, notes, _ = result.entrega()
            L.exportar(reference, grid, masks, cfg, notes)
            path = next(Path(folder).glob('RS_RadAI_ITV4D_*.dcm'))
            ds = pydicom.dcmread(path)
            self.assertEqual(ds.ApprovalStatus, 'UNAPPROVED')
            names = {str(r.ROIName) for r in ds.StructureSetROISequence}
            self.assertEqual({'ITV_Nodulo_1_ai', 'ITV_Nodulo_2_ai'}, names)
            refs = ds.ReferencedFrameOfReferenceSequence[0].RTReferencedStudySequence[0].RTReferencedSeriesSequence[0]
            self.assertEqual(str(refs.SeriesInstanceUID), s['uid'])
            notes = [str(getattr(o, 'ROIObservationDescription', '')) for o in ds.RTROIObservationsSequence]
            self.assertTrue(all('Uniao de 2 de 3 fases: 0%, 80%. Sem contorno: 50%' in n for n in notes), notes)

    def test_phase_and_reference_roles_are_separate_and_frame_is_verified(self):
        import pydicom
        import make_test_series
        from datetime import datetime
        with tempfile.TemporaryDirectory() as folder:
            study, frame = pydicom.uid.generate_uid(), pydicom.uid.generate_uid()
            for phase in ('Respiratory 0%', 'Respiratory 50%', 'AVG'):
                path = Path(folder) / phase.replace('%', '')
                make_test_series.escreve_serie(str(path), 'SYNTHETIC', datetime(2026, 11, 8), 12)
                for file in path.glob('*.dcm'):
                    ds = pydicom.dcmread(file)
                    ds.StudyInstanceUID, ds.FrameOfReferenceUID = study, frame
                    ds.SeriesDescription = phase
                    ds.save_as(file, enforce_file_format=True)
            series = L.varrer(folder, {'min_cortes': 5})
            phases = [s for s in series if s['fase_respiratoria'] is not None]
            avg = next(s for s in series if s['fase_respiratoria'] is None)
            self.assertEqual(len(L.validar_grupo(phases, avg['uid'], avg['uid'], [avg])), 3)
            with self.assertRaises(ValueError):
                L.validar_grupo(series, avg['uid'], avg['uid'])
            new_frame = pydicom.uid.generate_uid()
            for file in Path(avg['pasta']).glob('*.dcm'):
                ds = pydicom.dcmread(file)
                ds.FrameOfReferenceUID = new_frame
                ds.save_as(file, enforce_file_format=True)
            with self.assertRaises(ValueError):
                L.validar_grupo(phases, avg['uid'], avg['uid'], [avg])

    def test_receipt_empty_positive_failure_and_reuse_are_independent_of_anatomy(self):
        import make_test_series
        import radai_lung_receipts as R
        from datetime import datetime
        with tempfile.TemporaryDirectory() as folder:
            make_test_series.escreve_serie(folder, 'SYNTHETIC', datetime(2026, 11, 8), 12)
            markers = {k: Mock(return_value=True) for k in ('claim', 'renovar', 'unclaim')}
            markers['lock_e_meu'] = Mock(return_value=(True, 'synthetic'))
            cfg = {'min_cortes': 5, 'marcadores': markers, 'device': 'cpu'}
            s = L.varrer(folder, cfg)[0]
            with patch.object(L, 'inferir', return_value=None) as infer:
                result = L.processar_serie(s, cfg)
                self.assertEqual(result['estado'], 'vazio')
                self.assertTrue(L.processar_serie(s, cfg)['reutilizado'])
                self.assertEqual(infer.call_count, 1)
            self.assertFalse(any('done' in p.name for p in Path(folder).rglob('*')))
            R.caminho(s).unlink()
            mask = np.zeros((12, 128, 128), bool)
            mask[4:7, 60:65, 60:65] = True
            with patch.object(L, 'inferir', return_value=mask):
                result = L.processar_serie(s, cfg)
            self.assertEqual(result['estado'], 'positivo')
            self.assertEqual(len(result['lesoes']), 1)
            output = Path(folder) / result['outputs'][0]['name']
            self.assertTrue(output.exists())
            original = output.read_bytes()
            R.caminho(s).unlink()
            with patch.object(L, 'inferir', side_effect=RuntimeError('synthetic failure')):
                with self.assertRaises(RuntimeError):
                    L.processar_serie(s, cfg)
            self.assertIsNone(R.ler(s, result['assinatura']))
            self.assertEqual(output.read_bytes(), original)

    def test_mr_liver_gate_and_study_exclusion_in_custom_union(self):
        import radai_modes as M
        import radai_output as O
        import radai_sets as S
        mask = np.ones((2, 2, 2), bool)
        cruas = {'total_mr': {'liver': mask}}
        self.assertEqual(M.complementos_hepaticos_mr(cruas, 'MR'), ('liver_segments_mr', 'liver_lesions_mr'))
        self.assertEqual(M.complementos_hepaticos_mr(cruas, 'MR', 'fast'), M.complementos_hepaticos_mr(cruas, 'MR', 'auto'))
        self.assertFalse(M.complementos_hepaticos_mr({'total_mr': {}}, 'MR'))
        allowed, unions = O.filtro_study_modalidade({'liver', 'iliopsoas_left'},
            [{'nome': 'custom', 'de': ['liver', 'iliopsoas_left', 'iliopsoas_right']}], 'MR')
        self.assertEqual(allowed, {'liver'})
        self.assertEqual(unions[0]['de'], ['liver'])
        for task in M.complementos_hepaticos_mr(cruas, 'MR'):
            self.assertTrue(S.task_do_full(task))

    def test_toracic_tasks_reach_delivery(self):
        import radai_batch as B
        tasks, mode = B.tasks_iniciais({'modo': 'perso', 'modalidade': 'CT',
                                      'protocolos_3d': ['anatomia_toracica']})
        required = {'trunk_cavities', 'breasts', 'pleural_pericard_effusion', 'lung_vessels',
                    'abdominal_muscles', 'vertebrae_body', 'lung_nodules'}
        self.assertTrue(required.issubset(set(tasks)))
        cruas = {task: {'synthetic': np.ones((1, 1, 1), bool)} for task in required}
        self.assertEqual(set(B.cruas_do_entregue(cruas, required)), required)

    def test_individual_itv_and_gaps_and_manual_association(self):
        import radai_lung_4d as F
        pecas = {p: [(1, np.array([5. + d, 5, 5]), 64.), (2, np.array([29. + d, 29, 29]), 64.)] for p, d in ((0, 0), (2, 2))}
        dono, tracks = F.identificar(pecas, 3)
        self.assertEqual({(0, 1): 'N001', (0, 2): 'N002', (2, 1): 'N001', (2, 2): 'N002'}, dono)
        self.assertTrue(all(t['lacunas'] == [1] for t in tracks))
        self.assertTrue(all(t['fases'][1] is None for t in tracks))
        self.assertEqual(tracks[0]['fases'][2]['deslocamento_lps_mm'], [2, 0, 0])
        self.assertEqual(tracks[0]['fases'][2]['volume_mm3'], 64)
        dono, _ = F.identificar(pecas, 3, associacoes={'0:1': 'N001', '0:2': 'N002', '2:1': 'N003', '2:2': ''})
        self.assertEqual({(0, 1): 'N001', (0, 2): 'N002', (2, 1): 'N003', (2, 2): ''}, dono)

    def test_phase_classifier_excludes_derived_and_contrast(self):
        import radai_lung_4d as F
        self.assertEqual(F.fase_respiratoria({'SeriesDescription': 'Respiratory 40%'}), 40)
        for name in ('AVG 40%', 'MIP 40%', 'conventional', 'CONTRAST 40%'):
            self.assertIsNone(F.fase_respiratoria({'SeriesDescription': name}))

    def test_lock_tuple_false_never_confirms_or_releases_foreign_lock(self):
        markers = {k: Mock(return_value=True) for k in ('claim', 'renovar', 'unclaim')}
        markers['lock_e_meu'] = Mock(return_value=(False, 'outra-estacao'))
        with tempfile.TemporaryDirectory() as folder, patch('radai_archive.conferir_escrita_no_destino'):
            with L._trava_serie({'pasta': folder, 'uid': '1.2.3'}, {'marcadores': markers}) as confirm:
                with self.assertRaises(RuntimeError):
                    confirm()
        markers['unclaim'].assert_not_called()

    def test_valid_ct_without_preamble_and_sidecars(self):
        import pydicom
        import make_test_series
        from datetime import datetime
        with tempfile.TemporaryDirectory() as folder:
            make_test_series.escreve_serie(folder, 'SYNTHETIC', datetime(2026, 11, 8), 12)
            for path in Path(folder).glob('*.dcm'):
                ds = pydicom.dcmread(path)
                ds.preamble = None
                pydicom.dcmwrite(path, ds, enforce_file_format=False)
            (Path(folder) / 'sidecar.json').write_text('{"SeriesInstanceUID":"1.2.3"}')
            (Path(folder) / 'garbage.dcm').write_bytes(b'not a dicom')
            series = L.varrer(folder, {'min_cortes': 5})
            self.assertEqual(len(series), 1)
            files, identity, signature = L._inspecionar(series[0])
            self.assertEqual(len(files), 12)
            self.assertEqual(len(signature), 64)


if __name__ == '__main__':
    unittest.main(verbosity=2)
