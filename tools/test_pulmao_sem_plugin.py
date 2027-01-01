"""O painel numa estação que já teve o plugin LUNG RT; só dados sintéticos."""
import asyncio
from contextlib import ExitStack
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'app'))
ROTAS=('/lung/rastreio','/lung/laudo','/lung/laudo/rx')


def retrato(pasta):
    return {p.relative_to(pasta).as_posix():
            (p.stat().st_mtime_ns,None if p.is_dir() else hashlib.sha256(p.read_bytes()).hexdigest())
            for p in [pasta,*pasta.rglob('*')]}


class PainelComPastaAntiga(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilha=ExitStack();cls.addClassCleanup(cls.pilha.close)
        cls.raiz=Path(cls.pilha.enter_context(tempfile.TemporaryDirectory(prefix='pulmao-antigo-')))
        (cls.raiz/'entrega.txt').write_bytes((ROOT/'entrega.txt').read_bytes())
        cls.antiga=cls.raiz/'Plugins/LUNG RT'
        for nome,conteudo in {
                'module.json':b'{"id":"lung-rt","version":"1.1.4"}',
                'installation.json':b'{"plugin_id":"lung-rt","state":"ready"}',
                'active-code.json':b'{"version":"1.1.4"}',
                'app/lung_rt/__init__.py':b'raise RuntimeError("codigo antigo carregado")\n',
                'data/screening.json':b'{"enabled":true,"folders":["SYNTHETIC"]}',
                'data/lung.sqlite3':bytes(range(256))*64,
                'data/reports/SYNTHETIC.txt':b'SYNTHETIC REPORT',
                'staging/external/SYNTHETIC/plan.json':b'{"plugin_id":"lung-rt"}',
                'staging/external/SYNTHETIC/result.json':b'{truncado',
                'qualquer.bin':b'\x00\xff\x00'}.items():
            arquivo=cls.antiga/nome;arquivo.parent.mkdir(parents=True,exist_ok=True);arquivo.write_bytes(conteudo)
        cls.antes=retrato(cls.antiga)
        config=cls.raiz/'watcher.config';config.write_text('ROOT=\nPORT=8777\n',encoding='ascii')
        cls.pilha.enter_context(patch.dict(os.environ,{'RADAI_CONFIG':str(config),
            **{nome:str(cls.raiz/nome) for nome in ('RADAI_CALIB_DIR','RADAI_REGISTRO_DIR','RADAI_FILA_DIR','TOTALSEG_HOME_DIR','RADAI_TMP')}}))
        cls.pilha.enter_context(patch('http.client.HTTPSConnection.connect',side_effect=AssertionError('rede externa proibida no teste')))
        import radai_panel
        original=radai_panel.montar
        def painel(app,ler_vigia=None,config=None):
            return original(app,ler_vigia,dict(config or {},suite_root=str(cls.raiz),arranque={'PORT':8777}))
        anterior=sys.modules.pop('radai_watcher',None)
        try:
            with patch.object(radai_panel,'montar',side_effect=painel):
                cls.vigia=importlib.import_module('radai_watcher')
        finally:
            if anterior is not None:
                sys.modules['radai_watcher']=anterior
        cls.addClassCleanup(cls.fechar)
        import radai_primeiro_uso
        cls.pilha.enter_context(patch('radai_consent.aceito',return_value=True))
        cls.pilha.enter_context(patch.object(radai_primeiro_uso,'estado',return_value={'rebuild':{'clinica':'SYNTHETIC'},'feito':True}))

    @classmethod
    def fechar(cls):
        if cls.vigia._LOG_FH:
            cls.vigia._LOG_FH.close();cls.vigia._LOG_FH=None

    def abrir(self,*rotas):
        from starlette.testclient import httpx
        async def pedir():
            transporte=httpx.ASGITransport(app=self.vigia.app,client=('127.0.0.1',50000))
            async with httpx.AsyncClient(transport=transporte,base_url='http://127.0.0.1:8777') as cliente:
                return [await cliente.get(rota) for rota in rotas]
        return asyncio.run(pedir())

    def test_o_painel_abre_e_nenhum_byte_da_pasta_antiga_muda(self):
        rotas=('/','/config','/autocontorno','/lung','/lung/4d','/api/plugins/neuro-rt')
        for rota,resposta in zip(rotas,self.abrir(*rotas)):
            with self.subTest(rota=rota):
                self.assertEqual(resposta.status_code,307 if rota=='/lung' else 200,resposta.text[:300])
                for saiu in ROTAS:
                    self.assertNotIn(saiu,resposta.text)
        self.assertEqual(self.abrir('/lung/nodulos')[0].headers['location'],'/lote?achados=lung_nodules')
        self.assertEqual(self.abrir('/api/plugins/lung-rt')[0].status_code,404)
        self.abrir(*ROTAS)
        self.assertEqual(retrato(self.antiga),self.antes)

    def test_as_rotas_que_sairam_respondem_410_nas_doze_linguas(self):
        import re
        import radai_phrases as frases
        tabela={frases.normalizar(linha[0]):linha for linha in frases.TABELA}
        for rota,resposta in zip(ROTAS,self.abrir(*ROTAS)):
            with self.subTest(rota=rota):
                self.assertEqual(resposta.status_code,410)
                corpo=resposta.text.split('<main class="wrap">',1)[1].split('</main>',1)[0]
                self.assertIn('href="/lote?achados=lung_nodules"',corpo); self.assertIn('href="/contourlab/4d"',corpo)
                ditas=[frases.normalizar(re.sub('<[^>]+>','',t)) for t in re.findall(r'data-radai-frase[^>]*>(.*?)</(?:h1|p|a)>',corpo,re.S)]
                for trecho in ('Rastreio Pulmonar','saíram da Local Suite','continuam na pasta do plugin','agora saem no contorno de tórax'):
                    achadas=[f for f in ditas if trecho in f]
                    self.assertEqual(len(achadas),1,(trecho,ditas))
                    self.assertEqual(len({x.strip() for x in tabela[achadas[0]] if x.strip()}),12)


class FilaAntiga(unittest.TestCase):
    def test_card_do_rastreio_nao_impede_a_fila_de_abrir(self):
        import radai_queue as Q
        import radai_queue_state as fila
        with tempfile.TemporaryDirectory(prefix='fila-antiga-') as pasta, \
                patch.dict(os.environ,{'RADAI_FILA_DIR':pasta}), patch.object(fila,'_CARDS',[]), \
                patch.dict(fila._PERSISTIR), patch.dict(fila._GANCHOS):
            serie=dict(Q.novo_card(Q.SERIE,uid='1.2.3'),estado=Q.ESPERANDO)
            antigos=[{'id':'lung-screening','tipo':'lung_screening','estado':estado,'rotulo':'SYNTHETIC'}
                     for estado in Q.ESTADOS]
            Path(fila.arquivo_da_fila()).write_text(json.dumps({'cartoes':[*antigos,serie]}),encoding='utf8')
            fila.carregar(conferir_origens=False)
            self.assertEqual([c['id'] for c in fila.cards()],[serie['id']])
            self.assertEqual(fila.para_tela(fila.cards())[0]['id'],serie['id'])
            fila.estado_publico()


if __name__=='__main__':unittest.main(verbosity=2)
