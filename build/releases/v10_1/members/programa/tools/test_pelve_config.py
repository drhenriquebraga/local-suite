"""Fluxos locais, sem acessar os autores ou mudar uma instalação."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app'))
import radai_atualizar as update
import radai_config
import radai_pelve_patch as patch_pelve


class Config(unittest.TestCase):
    def test_pesos_locais(self):
        import radai_pelve as motor
        app = FastAPI()
        update.montar(app)
        with TestClient(app) as client, tempfile.TemporaryDirectory() as folder, \
             patch.object(motor, 'disponivel') as ready, patch.object(motor, 'pastas', return_value=(Path(folder)/'patch',)):
            url = '/api/setup-offline/pelve/estado'
            ready.return_value = False
            self.assertEqual(client.get(url).json(), {'estado': 'missing', 'codigo': 'C19'})
            (Path(folder)/'patch').mkdir()
            self.assertEqual(client.get(url).json()['estado'], 'partial')
            ready.return_value = True
            self.assertEqual(client.get(url).json()['estado'], 'ready')

    def test_rede_pelve(self):
        app = FastAPI()
        with patch.dict(update._CTX, {}, clear=True), tempfile.TemporaryDirectory() as tmp, \
             patch.object(update, 'pasta_de_trabalho', return_value=tmp), \
             patch.object(update, '_impedimento_offline', return_value='') as busy, \
             patch.object(patch_pelve, 'compativel', return_value=True), \
             patch.object(patch_pelve, 'montar') as build, patch.object(patch_pelve, 'instalar') as install, \
             patch.object(radai_config, 'envio_externo', return_value=None) as envio, \
             TestClient(app,base_url='http://localhost',client=('127.0.0.1',4321)) as client:
            update.montar(app)
            url='/api/setup-offline/pelve/baixar'
            headers={'origin':'http://localhost','content-type':'application/zip',
                     'x-radai-setup':'local-zip','x-radai-patch':'pelve-c19'}
            self.assertEqual(client.post(url).status_code,403)
            self.assertEqual(client.post(url,headers={**headers,'origin':'http://outro'}).status_code,403)
            recusa=client.post(url,headers=headers)
            self.assertEqual((recusa.status_code,recusa.json()['erro']),(409,radai_config.FRASE_ENVIO_DESLIGADO))
            envio.return_value=True
            busy.return_value='ocupado'
            self.assertEqual(client.post(url,headers=headers).status_code,409)
            build.assert_not_called()
            busy.return_value=''
            build.side_effect=ValueError('PRIVATE_MARKER')
            result=client.post(url,headers=headers)
            self.assertEqual(result.status_code,422)
            self.assertNotIn('PRIVATE_MARKER', result.text)
            self.assertFalse(update._offline_ativo())
            install.assert_not_called()
            build.side_effect=None
            self.assertEqual(client.post(url,headers=headers).json()['modo'],'pelve')
            self.assertTrue(build.call_args.kwargs['rede'])
            install.assert_called_once()
            self.assertFalse(update._offline_ativo())

    def test_picos(self):
        from engine import _LeitorDoLogTS
        import radai_records as rec
        reader=_LeitorDoLogTS('teste')
        for x in ['10/6000','?/6000','4000/6000']:
            reader._radai('RADAI|pulso|vram_mb='+x,1)
        reader._radai('RADAI|pico|ws_mb=123|torch_peak_mib=3200|torch_reserved_peak_mib=3500',2)
        profile={'tasks':{}}
        token=rec._perfil_ativo.set(profile)
        try:
            rec.medir_task('breasts',pico=reader.pico)
        finally:
            rec._perfil_ativo.reset(token)
        task=profile['tasks']['breasts']
        self.assertEqual((task['gpu_samples'],task['gpu_free_min_mib'],task['torch_peak_mib']),(2,2000,3200))


if __name__ == "__main__":
    unittest.main()
