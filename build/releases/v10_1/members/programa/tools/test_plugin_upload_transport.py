"""Real panel middleware plus the plugin route; synthetic streamed ZIP transport only."""
import asyncio
from contextlib import ExitStack
import importlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
CONTOUR=Path(os.environ.get('CONTOURLAB_SOURCE',ROOT.parent/'CONTOURLAB'))
HOST_VERSION=next(line.split('=',1)[1].strip() for line in (ROOT/'entrega.txt').read_text(encoding='utf-8-sig').splitlines() if line.startswith('VERSAO='))
sys.path[:0]=[str(ROOT/'app'),str(CONTOUR/'app')]


class PanelPluginUploadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory=tempfile.TemporaryDirectory(prefix='panel-upload-synthetic-')
        cls.root=Path(cls.directory.name)
        (cls.root/'entrega.txt').write_bytes((ROOT/'entrega.txt').read_bytes())
        cls.stack=ExitStack()
        for name in ('RADAI_CALIB_DIR','RADAI_REGISTRO_DIR','TOTALSEG_HOME_DIR','RADAI_TMP'):
            cls.stack.enter_context(patch.dict(os.environ,{name:str(cls.root/name)}))
        config=cls.root/'watcher.config';config.write_text('ROOT=\nPORT=8777\n',encoding='ascii')
        cls.stack.enter_context(patch.dict(os.environ,{'RADAI_CONFIG':str(config)}))
        import radai_panel,radai_plugins,radai_neuro_install
        cls.neuro=radai_neuro_install
        cls.stack.enter_context(patch('radai_plugin_bootstrap.ensure_base',return_value=False))
        cls.stack.enter_context(patch('http.client.HTTPSConnection.connect',side_effect=AssertionError('External network forbidden in fixture')))
        cls.stack.enter_context(patch.object(radai_plugins,'_host_info',return_value={'contract':radai_plugins.HOST_CONTRACT,'version':HOST_VERSION,'python_executable':sys.executable}))
        original_panel=radai_panel.montar
        def panel(app,ler_vigia=None,config=None):
            return original_panel(app,ler_vigia,dict(config or {},suite_root=str(cls.root),arranque={'PORT':8777}))


        anterior = sys.modules.pop('radai_watcher', None)
        try:
            with patch.object(radai_panel,'montar',side_effect=panel):
                cls.watcher=importlib.import_module('radai_watcher')
        finally:
            if anterior is not None:
                sys.modules['radai_watcher'] = anterior
        if (CONTOUR/'app/radai_watcher.py').is_file():
            assert Path(cls.watcher.__file__).resolve()==(CONTOUR/'app/radai_watcher.py').resolve()
        cls.app=cls.watcher.app
        cls.app.state.radai_reabertura={'encerrar':lambda:None}
        cls.entry=radai_plugins.montar(cls.app,{'suite_root':str(cls.root),'arranque':{'PORT':8777}})
        from fastapi import Request
        @cls.app.post('/api/transport-test/read')
        async def read(request:Request):
            count=0
            async for chunk in request.stream():count+=len(chunk)
            return {'bytes':count}
        cls.watcher.montar_portao_do_host(cls.app,porta=8777)

    @classmethod
    def tearDownClass(cls):
        cls.entry['closed'].set()
        if cls.watcher._LOG_FH:
            cls.watcher._LOG_FH.close();cls.watcher._LOG_FH=None
        cls.stack.close();cls.directory.cleanup()

    def request(self,path,*,data=b'',headers=None,client_host='127.0.0.1'):
        from starlette.testclient import httpx
        async def send():
            transport=httpx.ASGITransport(app=self.app,client=(client_host,50000))
            async with httpx.AsyncClient(transport=transport,base_url='http://127.0.0.1:8777') as client:
                return await client.post(path,content=data,headers=headers or {})
        return asyncio.run(send())

    def headers(self,**extra):
        return {'Content-Type':'application/zip','X-Neuro-Plugin-Token':self.entry['token'],**extra}

    def test_authenticated_weight_route_streams_more_than_global_16mib(self):
        count=17*1024**2
        async def chunks():
            for _ in range(17):yield b'x'*1024**2
        seen=[]
        def neuro(path,**kwargs):
            seen.append((path.stat().st_size,kwargs))
            return {'source_folder':str(path),'version':'1.3.0','kind':'offline_bundle','offline_ready':True}
        with patch.object(self.neuro,'inspect_local_zip',side_effect=neuro):
            response=self.request('/api/plugins/neuro-rt/local/upload?operation=weights',data=chunks(),headers=self.headers(**{'Content-Length':str(count)}))
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['operation'],'weights')
        self.assertEqual([row[0] for row in seen],[count])
        self.assertTrue(seen[0][1]['resources_only'])
        self.assertTrue(any((self.root/'Plugins/NEURO RT/staging/local-setup').glob('setup-*/setup.zip')))

    def test_json_and_unauthorized_requests_keep_small_limit(self):
        count=17*1024**2
        response=self.request('/api/transport-test/read',headers={'Content-Type':'application/json','Content-Length':str(count)})
        self.assertEqual(response.status_code,413,response.text)
        headers=self.headers(**{'Content-Length':str(count)})
        headers['X-Neuro-Plugin-Token']='wrong-token'
        response=self.request('/api/plugins/neuro-rt/local/upload?operation=weights',headers=headers)
        self.assertIn(response.status_code,(403,413),response.text)
        self.assertEqual(self.watcher.TETO_DO_CORPO_BYTES,16*1024**2)

    def test_weight_header_above_16gib_is_rejected_before_receiving(self):
        response=self.request('/api/plugins/neuro-rt/local/upload?operation=weights',headers=self.headers(**{'Content-Length':str(16*1024**3+1)}))
        self.assertEqual(response.status_code,413,response.text)

    def test_only_same_origin_local_weight_operation_gets_the_large_allowance(self):
        count=17*1024**2
        async def chunks():
            for _ in range(17):yield b'x'*1024**2
        path='/api/plugins/neuro-rt/local/upload'
        for query in ('?operation=code','?operation=weights&operation=weights','?operation=','?operation=unknown'):
            response=self.request(path+query,headers=self.headers(**{'Content-Length':str(count)}))
            self.assertEqual(response.status_code,413,response.text)
        response=self.request(path+'?operation=weights',data=b'x',headers=self.headers(Origin='https://outside.invalid'))
        self.assertEqual(response.status_code,403,response.text)
        response=self.request(path+'?operation=weights',data=b'x',headers=self.headers(),client_host='192.0.2.10')
        self.assertEqual(response.status_code,403,response.text)
        description={'source_folder':'synthetic','version':'1.3.0','kind':'offline_bundle','offline_ready':True}
        with patch.object(self.neuro,'inspect_local_zip',return_value=description):
            response=self.request(path,data=chunks(),headers=self.headers(**{'Content-Length':str(count),'Origin':'http://127.0.0.1:8777'}))
        self.assertEqual(response.status_code,200,response.text)

    def test_chunked_json_still_enforces_real_byte_limit(self):
        async def chunks():
            for _ in range(17):yield b'x'*1024**2
        response=self.request('/api/transport-test/read',data=chunks(),headers={'Content-Type':'application/json'})
        self.assertEqual(response.status_code,413,response.text)

    def test_additional_patch_zip_gets_the_large_allowance(self):
        import radai_patch_adicional as motor
        count=17*1024**2
        async def chunks():
            for _ in range(17):yield b'x'*1024**2
        path='/api/patch-adicional/upload'
        headers={'X-Patch-Token':self.app.state.patch_adicional['token'],'Content-Type':'application/zip','Content-Length':str(count)}
        with patch.object(motor,'itens_do',return_value=[{'id':'pelve-c19'}]) as seen:
            response=self.request(path,data=chunks(),headers=headers)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['itens'],['pelve-c19'])
            response=self.request(path,headers=dict(headers,**{'Content-Length':str(motor.LIMITE+1)}))
            self.assertEqual(response.status_code,413,response.text)
            response=self.request(path,headers=dict(headers,**{'X-Patch-Token':'wrong-token'}))
            self.assertIn(response.status_code,(403,413),response.text)
        self.assertEqual(seen.call_count,1)

    def test_weight_stream_overflow_is_413_and_partial_upload_is_removed(self):
        async def chunks():
            for _ in range(3):yield b'x'*1024**2
        inbox=self.root/'Plugins/NEURO RT/staging/local-setup'
        before=set(inbox.glob('setup-*')) if inbox.exists() else set()
        with patch.object(self.watcher,'TETO_UPLOAD_PESOS_BYTES',2*1024**2):
            response=self.request('/api/plugins/neuro-rt/local/upload?operation=weights',data=chunks(),headers=self.headers())
        self.assertEqual(response.status_code,413,response.text)
        self.assertEqual(set(inbox.glob('setup-*')),before)


if __name__=='__main__':unittest.main(verbosity=2)
