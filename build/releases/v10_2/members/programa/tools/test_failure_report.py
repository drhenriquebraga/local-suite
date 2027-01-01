"""O resumo da falha: só códigos do catálogo, guardado no cartão, e nenhuma conexão."""
import ast
import getpass
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
import radai_failure_report as feedback


class FailureReports(unittest.TestCase):
    def setUp(self):
        self.card = dict(estado='parcial', id='a01f39b043ed', comecou=144, faltou=['optic_nerve_left'],
                         uid='1.2.3.44.77', pasta='C:/private/patient_name')

    def enter(self, manager):
        obj = manager.start()
        self.addCleanup(manager.stop)
        return obj

    def test_nada_sai_nem_da_estacao_que_ja_tinha_autorizado(self):
        fonte = ast.parse((ROOT / 'app/radai_failure_report.py').read_text(encoding='utf-8'))
        usados = {n.names[0].name.split('.')[0] if isinstance(n, ast.Import) else (n.module or '').split('.')[0]
                  for n in ast.walk(fonte) if isinstance(n, (ast.Import, ast.ImportFrom))}
        self.assertFalse(usados & {'http', 'urllib', 'socket', 'ssl', 'requests', 'threading', 'queue', 'subprocess', 'sqlite3'}, usados)
        with tempfile.TemporaryDirectory() as pasta:
            config = Path(pasta) / 'radai_watcher.config'
            config.write_text('ENVIO_EXTERNO=1\nRELATOS_FALHA_ESCOPO=1:' + 'b' * 32 + '\n', encoding='utf8')
            with patch.dict(os.environ, {'RADAI_CONFIG': str(config), 'RADAI_REGISTRO_DIR': pasta}), \
                 patch('socket.socket.connect', side_effect=AssertionError), \
                 patch('threading.Thread.start', side_effect=AssertionError):
                self.assertTrue(feedback.report_result(self.card, {'tasks_falharam': [{'task': 'total_v3'}]}))
            self.assertEqual([p.name for p in Path(pasta).iterdir()], [config.name])

    def test_so_codigos_do_catalogo(self):
        body = feedback.report_result(self.card, {
            'eventos_motores': [{'task': 'cubero_hn', 'roi': 'patient_name', 'uid': '1.2.3.44.77',
                                 'erro': 'MemoryError C:/private/patient_name'}],
            'faltou': [{'estrutura': 'cristalino_D'}, {'estrutura': 'unknown-private'}]})
        self.assertEqual(body, {'desfecho': 'partial', 'categoria': 'memory', 'tarefas': ['cubero_hn'],
                                'estruturas': ['lens_right', 'optic_nerve_left']})

    def test_codes_and_standard_names_do_not_leak_reason_or_input(self):
        for reason, category in (
                ('[Errno 28] escrita', 'disk'), ('[WinError 1455]', 'memory'),
                ('[WinError 5]', 'permissions'), ('[Errno 12]', 'memory'),
                ('[WinError 1120]', 'unknown'), ('TimeoutError', 'timeout'),
                ('PesoIncompleto', 'model'), ('[Errno 13]', 'permissions')):
            with self.subTest(reason=reason):
                body = feedback.report_result(dict(self.card, estado='falhou', faltou=[]), {
                    'erro': reason + ' C:/private/identifier.dcm',
                    'eventos_motores': [
                        {'classe': 'inelegivel', 'task': 'cubero_hn', 'roi': 'eye_left'},
                        {'classe': 'erro_execucao', 'task': 'total_v3'}],
                    'faltou': [{'estrutura': 'OpticNrv_L_ai'}, {'estrutura': 'Lens_R_ai'},
                               {'estrutura': 'Eye_L_other'}, {'estrutura': 'SpinalCord'},
                               {'estrutura': 'OpticChiasm_558'}, {'estrutura': 'SpinalCord_private'}]})
                self.assertEqual((body['desfecho'], body['categoria'], body['tarefas']), ('failed', category, ['total_v3']))
                self.assertEqual(body['estruturas'], ['lens_right', 'optic_chiasm', 'optic_nerve_left', 'spinal_cord'])
                self.assertNotIn('private', json.dumps(body))
                self.assertNotIn('identifier.dcm', json.dumps(body))

    def test_a_falha_de_verdade_leva_o_tipo_o_nome_do_erro_e_a_assinatura(self):
        import radai_archive as archive
        import radai_batch as batch
        import radai_falhas as failures
        def raised(function, *args):
            with self.assertRaises(Exception) as caught:
                function(*args)
            return caught.exception
        temporary = tempfile.TemporaryDirectory(prefix='private_')
        self.addCleanup(temporary.cleanup)
        folder = temporary.name
        with patch('radai_archive._livre_gb', return_value=0.5):
            disk = raised(archive.conferir_espaco_da_serie, [])
        empty = 'nenhuma estrutura gerada'
        moved = 'nao achei a pasta da serie (%s)'
        source = (ROOT / 'app/radai_batch.py').read_text(encoding='utf-8')
        self.assertTrue('"%s"' % empty in source and '"%s"' % moved in source)
        for error, category in (
                (raised(batch._arquivos_para_copia, dict(uid='1.2.3', modalidade='CT'), folder), 'source'),
                (RuntimeError(moved % folder), 'source'), (RuntimeError(empty), 'empty'),
                (disk, 'disk'), (raised(archive.conferir_escrita_no_destino, folder + '/x'), 'permissions'),
                (failures.RecursoPrevisto('total_v3', 9000, 4000, 5000), 'memory'),
                (failures.SerieNaoContornavel('private'), 'unknown')):
            with self.subTest(error=error):
                expected = {'desfecho': 'failed', 'categoria': category, 'tarefas': [], 'estruturas': []}
                details = {'erro': str(error)[:250]}
                if not isinstance(error, (archive.TemporarioCurto, archive.DestinoSemEscrita)):
                    kind = failures.classificar_falha(error)
                    expected.update(erros=[type(error).__name__], assinatura=failures.assinatura_da_falha(error, kind))
                    details = {'erro': batch._motivo_do_erro(error)[:250], 'classe': kind, 'assinatura': expected['assinatura'],
                               'tipo_da_falha': failures.causa_da_falha(error)[0]}
                self.assertEqual(feedback.report_result(dict(estado='falhou', mensagem=details['erro'][:200]), details), expected)

    def test_o_nome_do_erro_so_sai_se_for_de_uma_excecao_do_programa(self):
        for details in ({'tipo_da_falha': 'Silva', 'assinatura': 'C:/private'}, {'erro': 'Silva: private'}, {'assinatura': 'ab' * 6},
                        {'tipo_da_falha': ['RuntimeError'], 'assinatura': 5}):
            self.assertFalse({'erros', 'assinatura'} & set(feedback.report_result(self.card, details)), details)
        partial = feedback.report_result(self.card, {'tasks_falharam': [{'task': 'total_v3', 'erro': 'KeyError: private'}]})
        self.assertEqual((partial['erros'], partial['tarefas']), (['KeyError'], ['total_v3']))
        nothing = feedback.report_result(dict(self.card, estado='falhou'), {
            'tipo_da_falha': 'RuntimeError', 'erro': 'RuntimeError: nenhuma estrutura gerada',
            'tasks_falharam': [{'task': 'total_v3', 'erro': 'MemoryError: private'}, {'task': 'lung_vessels', 'erro': 'MemoryError: private'}]})
        self.assertEqual((nothing['categoria'], nothing['erros'], nothing['tarefas']), ('memory', ['RuntimeError', 'MemoryError'], ['lung_vessels', 'total_v3']))
        old = feedback.report_result(dict(self.card, mensagem='RuntimeError: nenhuma estrutura gerada'))
        self.assertEqual((old['categoria'], old['erros']), ('empty', ['RuntimeError']))

    def test_structured_errors_take_priority_and_cancelled_tasks_are_excluded(self):
        body = feedback.report_result(dict(self.card, faltou=[]), {
            'categoria_tecnica': 'disk', 'erro': 'MemoryError', 'tasks_falharam': [
                {'task': 'lung', 'classe': 'cancelled'}, {'task': 'total_v3', 'classe': 'falhou'}]})
        self.assertEqual((body['categoria'], body['tarefas']), ('disk', ['total_v3']))

    def test_o_cartao_guarda_o_resumo_e_a_nova_tentativa_o_apaga(self):
        import radai_batch as batch
        import radai_queue as queue
        import radai_queue_state as state
        import radai_records
        import radai_v9_motores as engines
        result = {'tasks_falharam': []}
        engines.registrar_evento(result, result['tasks_falharam'], 'cubero_hn', MemoryError('private_marker'))
        card = dict(queue.novo_card(queue.SERIE, uid='synthetic'), estado=queue.RODANDO, comecou=123)
        gravado = self.enter(patch.object(state, '_gravar'))
        self.enter(patch.object(state, 'copiar_entrega'))
        with patch.object(state, '_CARDS', [dict(card)]):
            gravado.side_effect = lambda *a, **k: self.assertIn('relato', state._CARDS[0])
            batch._fila_diz('pronto', 'synthetic', diagnostico=result)
            self.assertTrue(gravado.called)
            gravado.side_effect = None
            self.assertEqual(state.cards()[0]['estado'], queue.PRONTO)
            self.assertEqual(state.cards()[0]['relato'], {'desfecho': 'recovered', 'categoria': 'memory',
                                                          'tarefas': ['cubero_hn'], 'estruturas': []})
            self.assertNotIn('private_marker', json.dumps(state.cards()[0]['relato']))
            self.assertIn('relato', state.CAMPOS_DO_ARQUIVO)
            state._CARDS[0]['estado'] = queue.RODANDO
            batch._fila_diz('pronto', 'synthetic')
            self.assertNotIn('relato', state.cards()[0])
        clean = dict(queue.novo_card(queue.SERIE, uid='synthetic2', origem=queue.VIGIA), estado=queue.RODANDO, comecou=125)
        with patch.object(state, '_CARDS', [dict(clean)]):
            state.vigia_terminou('synthetic2', 'pronto', diagnostico={'eventos_motores': [{'task': 'cubero_hn', 'classe': 'inelegivel'}]})
            self.assertNotIn('relato', state.cards()[0])
        with patch.object(state, '_CARDS', [dict(clean)]):
            missing = radai_records.faltou_da_serie(result['tasks_falharam'], estruturas_da_task=lambda task: ['optic_nerve_left'])
            result['faltou'] = missing
            state.vigia_terminou('synthetic2', 'pronto', faltou=[x['estrutura'] for x in missing], diagnostico=result)
            relato = state.cards()[0]['relato']
            self.assertEqual((relato['desfecho'], relato['estruturas']), ('partial', ['optic_nerve_left']))

    def test_a_copia_alterada_nao_monta_resumo(self):
        with patch('radai_original.alterada', return_value=True):
            self.assertIsNone(feedback.report_result(self.card, {'tasks_falharam': [{'task': 'total_v3'}]}))

    def test_as_medidas_sao_faixas_e_nao_identificam_a_estacao(self):
        with tempfile.TemporaryDirectory() as pasta, \
             patch('radai_station_report.installation_root', return_value=Path(pasta)), \
             patch('radai_cleaner.memoria_da_estacao', return_value={'total_mb': 16077}), \
             patch('radai_devices.placas_do_registro', return_value=[
                 {'nome': 'Placa A', 'vendor': 'intel', 'memoria_mb': 128},
                 {'nome': 'Placa B', 'vendor': 'nvidia', 'memoria_mb': 8188}]):
            vazia = feedback.measures()
            (Path(pasta) / 'pacote.json').write_text('{"component": "principal", "version": "10.0"}', encoding='utf-8')
            neuro = Path(pasta) / 'Plugins/NEURO RT'
            neuro.mkdir(parents=True)
            (neuro / 'installation.json').write_text('{"resource_bundle_version": "1.4.0"}', encoding='utf-8')
            medidas = feedback.measures()
        self.assertEqual((vazia['pacote'], vazia['neuro']), ('unknown', 'unknown'))
        self.assertEqual((medidas['pacote'], medidas['neuro']), ('10.0', '1.4.0'))
        self.assertEqual((medidas['memoria_gb'], medidas['placa'], medidas['placa_gb']), ('16-31', 'nvidia', '8-15'))
        self.assertRegex(medidas['windows'], r'^Windows (10|11) \(\d{5}\)$')
        self.assertEqual(set(medidas), {'windows', 'python', 'memoria_gb', 'disco_gb', 'placa', 'placa_gb', 'pacote', 'neuro'})
        texto = json.dumps(medidas).lower()
        for pessoal in (socket.gethostname(), getpass.getuser(), '%012x' % uuid.getnode(), Path(pasta).name):
            self.assertNotIn(pessoal.lower(), texto)


if __name__ == '__main__':
    unittest.main()
