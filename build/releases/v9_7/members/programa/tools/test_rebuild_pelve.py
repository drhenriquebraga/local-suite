"""Teste de rebuild em diretório temporário com arquivos sintéticos."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import radai_pelve_patch as c


class RebuildPelve(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.origem = self.root/"origem"
        self.saida = self.root/"saida"
        self.estacao = self.root/"estacao"
        self.estacao.mkdir()
        self.nome = "umtv/checkpoint_final.pth"
        self.arq = self.origem/self.nome
        self.arq.parent.mkdir(parents=True)
        self.arq.write_bytes(b"ensaio")
        self.rec = {self.nome:[6,hashlib.sha256(b"ensaio").hexdigest(),"https://example.invalid"]}
        mock = patch.object(c,"catalogo",return_value=self.rec)
        mock.start()
        self.addCleanup(mock.stop)

    def test_local_e_repeticao(self):
        with patch.object(c,"_abrir",side_effect=AssertionError):
            z=c.montar(self.saida,self.origem,log=lambda *_:None)
            assert c.montar(self.saida,self.origem)==z
            base=c.instalar(z,self.estacao)
            self.assertEqual((base/self.nome).read_bytes(),b"ensaio")
            self.assertEqual(c.instalar(z,self.estacao),base)
            (base/self.nome).write_bytes(b"outros")
            with self.assertRaises(ValueError):
                c.instalar(z,self.estacao)
            self.assertEqual((base/self.nome).read_bytes(),b"outros")

    def test_troca_de_conteudo(self):
        self.arq.write_bytes(b"falhou")
        with self.assertRaises(ValueError):
            c.montar(self.saida,self.origem,log=lambda *_:None)
        self.assertFalse((self.saida/c.NOME).exists())

    def test_sem_extracao_parcial(self):
        for i,extra in enumerate(("","../../outro","arquivo.py",self.nome)):
            pacote=self.root/f"{i}.zip"
            with zipfile.ZipFile(pacote,"w") as z:
                z.writestr(self.nome,b"ensaio" if extra else b"errado")
                if extra:
                    import warnings
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore",UserWarning)
                        z.writestr(extra,b"x")
            with self.assertRaises(ValueError):
                c.instalar(pacote,self.estacao)
            self.assertEqual(list((self.estacao/"modelos").iterdir()),[])

    def test_caminhos_do_zenodo(self):
        self.rec.clear()
        self.rec["Choi/postprocessing.json"]=[6,hashlib.sha256(b"ensaio").hexdigest(),"https://zenodo.org/arquivo.zip"]
        with zipfile.ZipFile(self.origem/"arquivo.zip","w") as z:
            z.writestr("fold_1/postprocessing.json",b"errado")
            z.writestr("fold_0/postprocessing.json",b"ensaio")
        c.conferir(c.montar(self.saida,self.origem,log=lambda *_:None))

    def test_estacao(self):
        self.assertFalse(c.compativel(self.estacao))
        arquivo=self.estacao/"pacote.json"
        for versao,ok in (("8.9",False),("9.0",True),("9.5",True)):
            arquivo.write_text(json.dumps(dict(schema="local-suite/resource-package/1",component="principal",version=versao)))
            self.assertEqual(c.compativel(self.estacao),ok)
        (self.estacao/"suite-profile.json").write_text(json.dumps({"schema":"local-suite/profile/1","profile":"lung-rt"}))
        self.assertFalse(c.compativel(self.estacao))

    def test_fontes(self):
        for url in ("http://zenodo.org","https://hf.co.example.net","https://fakezenodo.org","https://a:b@hf.co","https://zenodo.org:8888"):
            with self.assertRaises(ValueError):
                c._host(url)
        fontes=json.loads(c.RECEITA.read_text(encoding="utf-8"))
        self.assertEqual(len(fontes),15)
        for n,(tam,h,url) in fontes.items():
            self.assertEqual(len(h),64)
            self.assertGreater(tam,0)
            self.assertEqual(c._host(url),{"umtv":"drive.usercontent.google.com","cervix":"zenodo.org","Choi":"zenodo.org",
                "DRAW720":"huggingface.co","DRAW722":"huggingface.co"}[n.split("/")[0]])


if __name__=="__main__":
    unittest.main()
