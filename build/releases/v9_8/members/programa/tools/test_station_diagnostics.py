"""Exercita os dois coletores em estação artificial sem rede nem exames."""
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
import radai_station_report as station


@unittest.skipUnless(os.name == "nt", "Coletor do Windows")
class Diagnostics(unittest.TestCase):
    def setUp(self):
        empty = tempfile.TemporaryDirectory()
        self.addCleanup(empty.cleanup)
        self.root = root = Path(empty.name)
        (root / 'tools').mkdir()
        for name in ('Diagnostico-Local-Suite.ps1', 'DIAGNOSTICO_LOCAL_SUITE.cmd'):
            (root / 'tools' / name).write_bytes((ROOT / 'tools' / name).read_bytes())
        (root / 'entrega.txt').write_text('PROJETO=LOCAL_SUITE\nVERSAO=9.5.1\nBUNDLE_MINIMO=9.0\n')
        (root / 'radai_watcher.config').write_text(
            'ENVIO_EXTERNO=1\nRELATOS_FALHA_ESCOPO=1:' + 'b'*32 + '\nCLINICA_REBUILD=IDENTIFICADOR_TESTE\n')
        record = root / 'registro'
        record.mkdir()
        with sqlite3.connect(record / 'feedback-v1.sqlite3') as db:
            db.execute('CREATE TABLE reports (k TEXT, id TEXT, updated INTEGER, done INTEGER)')
            for days, done in [(1, 0), (2, 1), (48, 1)]:
                db.execute("INSERT INTO reports VALUES ('IDENTIFICADOR_TESTE', 'nao-exportar', ?, ?)",
                           (int(dt.datetime.now().timestamp()) - days*86400, done))
        db.close()
        rows = []
        for i, (days, reason) in enumerate([(0, ''), (1, '[WinError 1455]'), (9, 'erro sem classe'),
                                              (38, 'interrompido'), (2, 'CUDA out of memory')]):
            when = dt.datetime.now().astimezone() - dt.timedelta(days=days)
            case = when.strftime('%Y-%m-%d_%H%M%S_') + f'{i:08x}'
            row = dict(quando=when.isoformat(timespec='seconds'), ok=not reason, pasta=case,
                       pseudonimo='IDENTIFICADOR_TESTE', erro=reason, interrompido=i == 3,
                       app='9.5.1' if i < 2 else '9.4.1', tasks_falharam=int(i == 0))
            rows.append(json.dumps(row))
        (record / 'indice.jsonl').write_text('\n'.join(rows + [rows[-1]]), encoding='utf8')
        (root / 'radai_vigia.log').write_text('Predicted in 3 s\n' * 265 +
            'NV-Segment-CT: gpu, 2.35 s, 1250 MiB\nNV-Segment-CT fila: 3 estrutura(s), cpu, 8.25 s\n',
            encoding='utf8')
        web = root / 'forge/web'
        web.mkdir(parents=True)
        (web / 'index.html').write_text('<link rel="stylesheet" href="forge.css">', encoding='utf8')
        for entry in ('forge.css', 'portal.css', 'portal.js', 'forge.js', 'validacao.js', 'forja.js'):
            (web / entry).write_text('IDENTIFICADOR_TESTE', encoding='utf8')

    def check_archive(self, path):
        with zipfile.ZipFile(path) as z:
            self.assertEqual(z.namelist(), ['diagnostico.json'])
            raw = z.read('diagnostico.json').decode('utf-8-sig')
        for forbidden in ('IDENTIFICADOR_TESTE', 'nao-exportar', 'b'*32, 'erro sem classe', 'WinError', str(self.root)):
            self.assertNotIn(forbidden, raw)
        d = json.loads(raw)
        self.assertEqual(d['schema'], 'local-suite.station-diagnostics/2')
        s = d['incident_signals']
        self.assertEqual((s['records_sampled'], s['recorded_failure']), (5, 4))
        self.assertEqual(s['failure_categories']['gpu_memory'], 1)
        for k in ('memory', 'unknown', 'interrupted'):
            self.assertEqual(s['failure_categories'][k], 1)
        self.assertEqual(sum(s['failure_categories'].values()), 4)
        self.assertEqual(s['age_bands']['previous_6_days']['failure'], 2)
        self.assertEqual(s['records_with_task_failures'], 1)
        self.assertEqual(s['current_version']['failure'], 1)
        self.assertEqual(s['sampled_local_day']['success'], 1)
        events = s['performance_logs'][0]
        self.assertTrue(events['capped'])
        self.assertEqual(len(events['events']), 256)
        self.assertEqual(events['events'][-1], {'kind':'click_ai_queue','device':'cpu','seconds':8.25,'structures':3})
        self.assertEqual(events['events'][-2]['kind'], 'click_ai')
        self.assertEqual(d['installation']['forge']['portal'], 'stale_index')
        self.assertTrue(d['feedback']['automatic_enabled'])
        self.assertTrue(d['feedback']['local_history_present'])
        return d

    def test_click_stats_and_internal_faces(self):
        from unittest.mock import patch
        import numpy as np
        from radai_nv_click import _touches_internal_face
        mask = np.zeros((4, 4, 4), dtype=bool)
        slices = (slice(0, 4), slice(2, 6), slice(0, 4))
        mask[0, 1, 1] = True
        self.assertFalse(_touches_internal_face(mask, slices, (6, 8, 4)))
        for point in [(3, 1, 1), (1, 0, 1), (1, 3, 1)]:
            mask[point] = True
            self.assertTrue(_touches_internal_face(mask, slices, (6, 8, 4)))
            mask[point] = False
        folder = self.root / "calibracao" / "desempenho"
        folder.mkdir(parents=True)
        path = folder / 'click-ai.json'
        path.write_text(json.dumps(dict(schema="local-suite.click-stats/1",
            samples=[dict(mode="single", device="IDENTIFICADOR_TESTE", ms=2, requested=1, edge_contacts=0)])))
        with patch.object(station, 'PROFILE_ROOT', self.root), patch.dict(os.environ, RADAI_DESEMPENHO_DIR=str(folder)):
            station.note_click("single", "cuda:0", 1.5, 1, 1)
            station.note_click("queue", "cpu", 2, 4, 2)
            station.note_click("single", "cuda", 3, 1, 0)
            station.note_click("single", "cuda", 3, 1, 2)
            result = station.collect(root=self.root, downloads=self.root)
            self.assertTrue(result['ok'], result)
            click = self.check_archive(self.root / result['file'])['click_ai']
            self.assertEqual((click['samples'], click['requested'], click['edge_contacts']), (3, 6, 3))
            self.assertEqual(click['groups'][0], dict(mode='single', device='gpu', samples=2,
                requested=2, edge_contacts=1, p50_ms=1500, p95_ms=3000))
            self.assertNotIn('IDENTIFICADOR_TESTE', path.read_text())
            for i in range(68):
                station.note_click("queue", "cpu", i, 1, 0)
            self.assertEqual(len(json.loads(path.read_text())['samples']), 64)

    def test_installed(self):
        perf = self.root / 'calibracao' / 'desempenho'
        perf.mkdir(parents=True, exist_ok=True)
        synthetic = dict(schema='local-suite.performance/2', suite_version='9.7', fila_s=4,
                         segundos_totais=60, modo='auto',
                         serie=dict(modalidade='CT', forma_zyx=[120,512,512], espacamento_zyx_mm=[2,1,1]),
                         tasks={'breasts':dict(dispositivo='gpu', plano='gpu', gpu_samples=3, gpu_total_mib=6144,
                                gpu_free_min_mib=700, torch_peak_mib=3200, torch_reserved_peak_mib=4000,
                                tentativas=[{}], comentario='IDENTIFICADOR_TESTE')})
        (perf / 'serie-teste.json').write_text(json.dumps(synthetic), encoding='utf-8')
        r = station.collect(root=self.root, downloads=self.root)
        self.assertTrue(r['ok'], r)
        d = self.check_archive(self.root / r['file'])
        row, = d['delivery_samples']
        self.assertEqual((row['suite_version'], row['forma_zyx'], row['modality']), ('9.7', [120,512,512], 'CT'))
        task, = row['tasks']
        self.assertEqual((task['gpu_free_min_mib'], task['torch_peak_mib'], task['planned_device']), (700,3200,'gpu'))
        self.assertEqual(task['attempts'], 1)
        self.assertEqual(d['feedback']['last_30_days'], {'receiver_confirmed': 1, 'unconfirmed': 1})

    def test_portable(self):
        cmd = self.root / 'tools/DIAGNOSTICO_LOCAL_SUITE.cmd'
        s = cmd.read_text(encoding='utf8').split('\n#==LOCAL-SUITE-COLETOR==\n')[1]
        self.assertEqual(s, (self.root / 'tools/Diagnostico-Local-Suite.ps1').read_text(encoding='utf-8-sig'))
        subprocess.run([str(cmd), str(self.root), str(self.root), '/quiet'], check=True,
                       timeout=90, capture_output=True, cwd=self.root)
        d = self.check_archive(next(self.root.glob('*.zip')))
        self.assertIsNone(d['feedback']['last_30_days'])

    def test_missing_history_is_unknown_and_no_consent(self):
        (self.root / 'registro/feedback-v1.sqlite3').unlink()
        (self.root / 'radai_watcher.config').write_text('ENVIO_EXTERNO=1\n')
        web = self.root / 'forge/web'
        (web / 'index.html').write_text('<link href="forge.css"><link href="portal.css">' +
            ''.join(f'<script src="{name}.js"></script>' for name in ('validacao','portal','forja','forge')))
        result = station.collect(root=self.root, downloads=self.root)
        self.assertTrue(result['ok'], result)
        with zipfile.ZipFile(self.root / result['file']) as z:
            d = json.loads(z.read('diagnostico.json').decode('utf-8-sig'))
        self.assertFalse(d['feedback']['automatic_enabled'])
        self.assertFalse(d['feedback']['local_history_present'])
        self.assertIsNone(d['feedback']['last_30_days'])
        self.assertFalse((self.root / 'registro/feedback-v1.sqlite3').exists())
        self.assertEqual(d['installation']['forge']['portal'], 'ready')


if __name__ == '__main__':
    unittest.main()
