import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
import radai_config as config
import radai_failure_report as feedback


_REAL_SEND = feedback._send


class FailureReports(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.config = Path(self.temp.name) / 'radai_watcher.config'
        self.config.write_text('ENVIO_EXTERNO=1\n', encoding='utf8')
        self.enter(patch.dict(os.environ, {'RADAI_CONFIG': str(self.config)}))
        self.enter(patch('radai_archive.em_pasta_sincronizada', return_value=(False, '')))
        self.enter(patch('radai_version._entrega_txt', return_value='9.2'))
        self.sent = self.enter(patch.object(feedback, '_send', return_value=True))
        self.samples = []
        self.card = dict(estado='parcial', id='a01f39b043ed', comecou=144, faltou=['optic_nerve_left'],
                         uid='1.2.3.44.77', pasta='C:/private/patient_name')
        self.collected = self.enter(patch('radai_station_report.collect', side_effect=self.collect))

    def enter(self, manager):
        obj = manager.start()
        self.addCleanup(manager.stop)
        return obj

    def collect(self, *, downloads):
        path = Path(downloads) / 'LocalSuite-Diagnostico-20261210T000000Z-abcd1234.zip'
        report = {'schema': 'local-suite.station-diagnostics/2', 'sensitive': 'private_marker',
                  'incident_signals': {'sources_read': 1, 'matches': {'access_denied': 1, 'disk_full': 0}},
                  'memory': {'physical_total_mib': 24600},
                  'disk': {'installation': {'available_mib': 71000}},
                  'graphics': {'adapters': [{'vendor': 'nvidia', 'registry_vram_mib': 12000, 'serial': 'private_marker'}]},
                  'installation': {'installed_bundle': '9.0', 'lung': {'weight_bundle_version': 'name123'},
                                   'neuro': {'weight_bundle_version': '1.3.0'}}}
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('diagnostico.json', json.dumps(report))
        self.samples.append(path)
        return {'ok': True, 'file': path.name}

    def run_event(self):
        feedback.report_result(self.card, 'batch', {'eventos_motores': [{'task': 'cubero_hn', 'roi': 'patient_name',
            'erro': 'MemoryError C:/private/patient_name', 'uid': '1.2.3.44.77'}],
            'faltou': [{'estrutura': 'cristalino_D'}, {'estrutura': 'unknown-private'}]})
        feedback._QUEUE.join()

    def test_previous_external_permission_and_revocation_never_send(self):
        self.run_event()
        self.assertFalse(self.sent.called or self.collected.called)
        self.assertTrue(config.gravar_relatos(self.config, True)[0])
        first = config.escopo_relatos(self.config)
        self.assertRegex(first, r'^1:[0-9a-f]{32}$')
        self.assertTrue(config.gravar_envio_externo(self.config, False)[0])
        self.assertTrue(config.gravar_envio_externo(self.config, True)[0])
        self.run_event()
        self.assertFalse(self.sent.called or self.collected.called)
        self.assertTrue(config.gravar_relatos(self.config, True)[0])
        self.assertNotEqual(config.escopo_relatos(self.config), first)
        self.assertIn(config.CHAVE_RELATO_FALHA, config.DA_MAQUINA)

    def test_whitelist_real_queue_and_persistent_dedup(self):
        self.assertTrue(config.gravar_relatos(self.config, True)[0])
        self.run_event()
        self.run_event()
        self.sent.assert_called_once()
        self.collected.assert_called_once()
        self.assertFalse(self.samples[0].exists())
        data = self.sent.call_args.args[0]
        self.assertEqual(uuid.UUID(data['event_id']).version, 4)
        self.assertEqual(data['category'], 'memory')
        self.assertEqual(data['tasks'], ['cubero_hn'])
        self.assertEqual(data['structures'], ['lens_right', 'optic_nerve_left'])
        diag = data['diagnostics']
        self.assertEqual((diag['ram_gib_band'], diag['vram_gib_band'], diag['disk_free_gib_band']),
                         ('16-31', '8-15', '64plus'))
        self.assertEqual((diag['write_problem'], diag['lung_bundle'], diag['neuro_bundle']),
                         ('access_denied', 'unknown', '1.3.0'))
        wire = json.dumps(data).lower()
        for private in ('private', 'patient_name', '1.2.3.44.77', 'unknown-private', self.card['id']):
            self.assertNotIn(private, wire)
        self.assertLess(len(wire), 2048)

    def test_revoke_while_collecting_or_remote_failure_never_breaks_job(self):
        self.assertTrue(config.gravar_relatos(self.config, True)[0])
        def revoke(*, downloads):
            config.gravar_relatos(self.config, False)
            return self.collect(downloads=downloads)
        self.collected.side_effect = revoke
        self.run_event()
        self.sent.assert_not_called()
        self.assertTrue(config.gravar_relatos(self.config, True)[0])
        self.collected.side_effect = OSError('private')
        self.sent.side_effect = ConnectionError('private')
        with patch.object(feedback.time, 'sleep'):
            self.run_event()
        self.assertEqual(self.sent.call_count, 2)
        self.assertEqual(self.sent.call_args.args[0]['diagnostics']['collection'], 'unavailable')
        self.assertEqual(self.sent.call_args_list[0].args[0]['event_id'], self.sent.call_args_list[1].args[0]['event_id'])

    def test_recovered_model_and_partial_terminal_are_reported_once_per_attempt(self):
        import radai_records
        import radai_v9_motores as engines
        import radai_batch as batch
        import radai_queue as queue
        import radai_queue_state as state
        config.gravar_relatos(self.config, True)
        result = {'tasks_falharam': []}
        engines.registrar_evento(result, result['tasks_falharam'], 'cubero_hn', MemoryError('private_marker'))
        card = queue.novo_card(queue.SERIE, uid='synthetic')
        card.update(estado=queue.RODANDO, comecou=123)
        with patch.object(state, '_CARDS', [card]), patch.object(state, '_gravar'), patch.object(state, 'copiar_entrega'):
            batch._fila_diz('pronto', 'synthetic', diagnostico=result)
            feedback._QUEUE.join()
            self.assertEqual(state.cards()[0]['estado'], queue.PRONTO)
            self.assertEqual(self.sent.call_args.args[0]['source'], 'engine')
            self.assertEqual(self.sent.call_args.args[0]['category'], 'memory')
            state._CARDS[:] = [dict(card)]
            batch._fila_diz('parcial', 'synthetic', diagnostico=result)
            feedback._QUEUE.join()
            self.assertEqual(state.cards()[0]['estado'], queue.PARCIAL)
            self.sent.assert_called_once()
        self.sent.reset_mock()
        clean = queue.novo_card(queue.SERIE, uid='synthetic2', origem=queue.VIGIA)
        clean.update(estado=queue.RODANDO, comecou=125)
        with patch.object(state, '_CARDS', [clean]), patch.object(state, '_gravar'):
            state.vigia_terminou('synthetic2', 'pronto', diagnostico={'eventos_motores': [{'task':'cubero_hn', 'classe':'inelegivel'}]})
            feedback._QUEUE.join()
            self.sent.assert_not_called()
        with patch.object(state, '_CARDS', [clean]), patch.object(state, '_gravar'):
            missing = radai_records.faltou_da_serie(result['tasks_falharam'], estruturas_da_task=lambda task: ['optic_nerve_left'])
            result['faltou'] = missing
            state.vigia_terminou('synthetic2', 'pronto', faltou=[x['estrutura'] for x in missing], diagnostico=result)
            feedback._QUEUE.join()
            self.sent.assert_called_once()
            payload = self.sent.call_args.args[0]
            self.assertEqual((payload['source'], payload['outcome'], payload['structures']), ('watcher', 'partial', ['optic_nerve_left']))


    def test_codes_and_standard_names_do_not_leak_reason_or_input(self):
        self.assertTrue(config.gravar_relatos(self.config, True)[0])
        for i, (reason, category) in enumerate((
                ('[Errno 28] escrita', 'disk'), ('[WinError 1455]', 'memory'),
                ('[WinError 5]', 'permissions'), ('[Errno 12]', 'memory'),
                ('[WinError 1120]', 'unknown'), ('TimeoutError', 'timeout'),
                ('PesoIncompleto', 'model'), ('[Errno 13]', 'permissions'))):
            with self.subTest(reason=reason):
                self.sent.reset_mock()
                card = dict(self.card, estado='falhou', comecou=1000+i, faltou=[])
                feedback.report_result(card, 'batch', {
                    'erro': reason + ' C:/private/identifier.dcm',
                    'eventos_motores': [
                        {'classe': 'inelegivel', 'task': 'cubero_hn', 'roi': 'eye_left'},
                        {'classe': 'erro_execucao', 'task': 'total_v3'}],
                    'faltou': [{'estrutura': 'OpticNrv_L_ai'}, {'estrutura': 'Lens_R_ai'},
                               {'estrutura': 'Eye_L_other'}, {'estrutura': 'SpinalCord'},
                               {'estrutura': 'OpticChiasm_558'}, {'estrutura': 'SpinalCord_private'}]})
                feedback._QUEUE.join()
                self.sent.assert_called_once()
                body = self.sent.call_args.args[0]
                self.assertEqual(body['category'], category)
                self.assertEqual(body['tasks'], ['total_v3'])
                self.assertEqual(body['structures'], ['lens_right', 'optic_chiasm', 'optic_nerve_left', 'spinal_cord'])
                self.assertNotIn('private', json.dumps(body))
                self.assertNotIn('identifier.dcm', json.dumps(body))
                self.assertLessEqual(len(json.dumps(body).encode('ascii')), 2048)

    def test_structured_errors_take_priority_and_cancelled_tasks_are_excluded(self):
        self.assertTrue(config.gravar_relatos(self.config, True)[0])
        feedback.report_result(dict(self.card, faltou=[]), 'watcher', {
            'categoria_tecnica': 'disk', 'erro': 'MemoryError', 'tasks_falharam': [
                {'task': 'lung', 'classe': 'cancelled'}, {'task': 'total_v3', 'classe': 'falhou'}]})
        feedback._QUEUE.join()
        self.sent.assert_called_once()
        body = self.sent.call_args.args[0]
        self.assertEqual((body['category'], body['tasks']), ('disk', ['total_v3']))
        self.assertEqual(set(body), {'schema','source','outcome','event_id','suite_version','category','tasks','structures','diagnostics'})
        self.assertEqual(body['schema'], 'local-suite/failure-report/1')

    def test_receiver_handshake_is_required_before_any_post(self):
        config.gravar_relatos(self.config, True)
        scope = config.escopo_relatos(self.config)
        for status, header in ((200, None), (204, 'wrong'), (302, '1'), (403, '1')):
            with self.subTest(status=status, header=header), patch.object(feedback.http.client, 'HTTPSConnection') as network:
                connection = network.return_value
                handshake = connection.getresponse.return_value
                handshake.status = status
                handshake.getheader.return_value = header
                self.assertFalse(_REAL_SEND({'test': True}, self.config, scope))
                connection.request.assert_called_once_with('HEAD', feedback._PATH)
        with patch.object(feedback.http.client, 'HTTPSConnection') as network:
            connection = network.return_value
            handshake = Mock(status=204)
            handshake.getheader.return_value = '1'
            connection.getresponse.side_effect = [handshake, Mock(status=202)]
            self.assertTrue(_REAL_SEND({'test': True}, self.config, scope))
            self.assertEqual([c.args[0] for c in connection.request.call_args_list], ['HEAD', 'POST'])

    def test_configuration_requires_specific_local_consent(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import radai_config_estacao
        app = FastAPI()
        radai_config_estacao.montar(app, str(self.config))
        client = TestClient(app)
        path = '/api/config/relatos-falha'
        self.assertFalse(client.get('/api/config/estacao').json()['relatos'])
        choice = {'permitir': True, 'scope': '1'}
        self.assertEqual(client.post(path, json=choice, headers={'Origin': 'https://other.invalid'}).status_code, 403)
        self.assertEqual(client.post(path, json={'permitir': True}).status_code, 400)
        self.assertTrue(client.post(path, json=choice).json()['relatos'])
        self.assertFalse(client.post(path, json=dict(choice, permitir=False)).json()['relatos'])
        self.assertFalse(config.escopo_relatos(self.config))


if __name__ == '__main__':
    unittest.main()
