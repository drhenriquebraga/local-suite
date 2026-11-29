"""Regressões da montagem sem espelho: recursos locais, integridade, espaço e seleção."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'build'), str(ROOT/'app')]
import bundle_portatil as bundle
import pacotes_portateis as pp
import configurar_ambiente as motor
import artefatos


class Portatil(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.sha = hashlib.sha256(b'valido').hexdigest()
        self.row = {'size':6, 'sha256':self.sha}

    def test_destino_sincronizado_recusado_antes_de_ler_pesos(self):
        espelho = self.root / "sincronizada"
        saida = espelho / "pendrive"
        with mock.patch.dict("os.environ", {"RADAI_RAIZES_NUVEM": str(espelho)}), \
             mock.patch.object(bundle, "inventario", side_effect=AssertionError("leu pesos")):
            with self.assertRaisesRegex(ValueError, "sincroniza com a nuvem"):
                bundle.montar(motor, {"preparo": self.root, "saida": saida})
            with self.assertRaisesRegex(ValueError, "sincroniza com a nuvem"):
                bundle.montar(motor, {"preparo": espelho, "saida": self.root})
        self.assertFalse(saida.exists())

    def test_instalador_verifica_cads_558_e_cubero_no_perfil_completo(self):
        import radai_models
        import radai_validar_pesos_instalacao as validador

        ids = ('moose_ribs', 'jhu_rectum', 'cads_558', 'cubero_hn')
        modelos = {i: {'conteudo': [('peso', 6)], 'sha256': {'peso': self.sha}} for i in ids}
        for i in ids:
            pasta = self.root / i
            pasta.mkdir()
            (pasta / 'peso').write_bytes(b'valido')
        def estado(i):
            return {'instalado': True, 'pasta': str(self.root / i)}
        with mock.patch.object(sys, 'path', sys.path.copy()), mock.patch.dict('os.environ'), \
             mock.patch.object(radai_models, 'MODELOS', modelos), mock.patch.object(radai_models, 'estado_do_modelo', estado):
            validador.validar(self.root)
            for i in ('cads_558', 'cubero_hn'):
                arquivo = self.root / i / 'peso'
                arquivo.write_bytes(b'falhou')
                with self.subTest(modelo=i), self.assertRaisesRegex(ValueError, i):
                    validador.validar(self.root)
                arquivo.write_bytes(b'valido')
            (self.root / 'suite-profile.json').write_text('{"profile":"lung-rt"}', encoding='utf8')
            (self.root / 'cubero_hn' / 'peso').unlink()
            validador.validar(self.root)

    def test_temporario_recusa_destino_que_acaba_de_entrar_na_sincronizacao(self):
        import radai_archive as archive
        pasta = str(self.root / 'dados')
        with mock.patch.dict('os.environ', {'RADAI_TMP': pasta, 'RADAI_RAIZES_NUVEM': ''}), \
             mock.patch.object(archive, 'candidatos_temporarios', return_value=[pasta]), \
             mock.patch.object(archive, '_ESCOLHA', {'chave': None, 'alvo': None}):
            self.assertEqual(archive.pasta_temporaria_local(False), pasta)
            with mock.patch.dict('os.environ', {'RADAI_RAIZES_NUVEM': str(self.root)}):
                with self.assertRaisesRegex(OSError, 'RADAI_TMP'):
                    archive.pasta_temporaria_local(False)

    def test_estacao_corrompida_mesmo_tamanho_recupera_do_zip(self):
        f=self.root/'python'/'file'; f.parent.mkdir(); f.write_bytes(b'falhou')
        good=self.root/'anterior.zip'
        with zipfile.ZipFile(good,'w') as out:
            out.writestr('LOCAL_SUITE/python/file',b'valido')
            out.writestr('LOCAL_SUITE/registro/arquivo',b'privado')
        with zipfile.ZipFile(good) as old, zipfile.ZipFile(self.root/'novo.zip','w') as out:
            src=bundle.verificar_local('python/file',(6,self.sha),[self.root],[old],'LOCAL_SUITE')
            self.assertIsInstance(src,tuple)
            bundle.escrever(out,'LOCAL_SUITE/python/file',src,self.sha)
        with zipfile.ZipFile(self.root/'novo.zip') as out:
            self.assertEqual(out.namelist(),['LOCAL_SUITE/python/file'])
            self.assertEqual(out.read(out.namelist()[0]),b'valido')

    def test_arquivo_alterado_durante_montagem_bloqueado(self):
        p=self.root/'peso';p.write_bytes(b'falhou')
        with zipfile.ZipFile(self.root/'teste.zip','w') as z, self.assertRaisesRegex(ValueError,'alterado'):
            bundle.escrever(z,'publico',p,self.sha)

    def test_lung_portatil_inclui_acordo_e_politica_validados_pela_leitora(self):
        import radai_plugin_bootstrap as bootstrap
        # Exercise the actual seed, bundle writer and archive reader. Resources are
        # tested separately without writing several GiB for a license regression.
        with mock.patch.object(pp, 'recursos_lung', return_value=()), mock.patch.object(bundle, 'conferir_espaco'):
            target = pp.montar('lung-rt', self.root)
        self.assertTrue(pp.lung.inspect_local_source(target)['offline'])
        with bootstrap.local_source(target, 'lung-rt') as extracted:
            self.assertTrue(pp.lung.inspect_local_source(extracted)['offline'])
            for name, info in pp.lung.HAI_DEF_NOTICES.items():
                self.assertEqual(hashlib.sha256((extracted/name).read_bytes()).hexdigest(), info['sha256'])
            self.assertIn('HAI-DEF is provided', (extracted/'code/NOTICE').read_text(encoding='utf8'))
            (extracted/'notices/HAI-DEF-Terms.html').write_text('tampered')
            with self.assertRaises(pp.lung.LungInstallError):
                pp.lung.inspect_local_source(extracted)

    def test_corrompido_solicita_um_unico_dataset(self):
        folder='Dataset123_Peso'
        rel='ts_weights/'+folder+'/a'
        info=zipfile.ZipInfo(folder+'/a')
        def transfer(url,dest,progress):
            with zipfile.ZipFile(dest,'w') as z:z.writestr(info,b'valido')
        grupo='ts_weights/'+folder
        with mock.patch.dict(artefatos.PESOS_TS,{folder+'.zip':{'release':'test','bytes':10}}), \
                mock.patch.object(artefatos,'conferir_peso_ts',return_value=(True,'','')), \
                mock.patch.object(motor,'_transferir',side_effect=transfer) as baixar:
            with zipfile.ZipFile(self.root/'novo.zip','w') as out:
                for name,src,sha in bundle.complemento_ts(motor,grupo,{rel:(6,self.sha),rel+'antigo':(6,self.sha)},
                                                          {rel+'antigo':self.root},[],self.root):
                    self.assertEqual(sha,self.sha);bundle.escrever(out,name,src,sha)
            self.assertEqual(baixar.call_count,1)

    def test_disco_mesmo_volume_exige_so_saida_mais_temporarios(self):
        with mock.patch.object(bundle.shutil,'disk_usage',return_value=mock.Mock(free=124)):
            bundle.conferir_espaco(self.root,self.root,123,1)
            with self.assertRaisesRegex(OSError,'insuficiente'):
                bundle.conferir_espaco(self.root,self.root,123,2)

    def test_lung_reutiliza_locais_e_baixa_so_ausente(self):
        path='peso/a'; (self.root/'code/catalog').mkdir(parents=True)
        xray={'revision':'v', **{k:dict(self.row,filename=k,url=k) for k in ('runtime','model','mmproj')}}
        (self.root/'code/catalog/xray_resources.json').write_text(json.dumps(xray))
        rt=self.root/'Plugins/LUNG RT/resources/v'/path
        rt.parent.mkdir(parents=True);rt.write_bytes(b'valido')
        x=self.root/'Plugins/LUNG RT/data/xray/v';x.mkdir(parents=True)
        for k in ('model','mmproj'):(x/k).write_bytes(b'valido')
        def download(urls,dest,*unused):
            dest.write_bytes(b'valido');return dest
        with mock.patch.object(pp.lung,'_download',side_effect=download) as fetch:
            result=[(name,f.read_bytes()) for name,f,*_ in pp.recursos_lung(
                self.root,self.root,{'files':[dict(self.row,path=path,url=path)]},self.root)]
        self.assertEqual(len(result),4)
        self.assertEqual(fetch.call_count,1)
        self.assertEqual(fetch.call_args.args[0],['runtime'])
        self.assertTrue(rt.exists())

    def test_catalogo_cobre_perfil_atual_e_exclui_dados_privados(self):
        rows=bundle.inventario(dict(profile='full',modelos_omitidos={'nv_segment_ct'},so_cpu=False,cuda='cu121'),motor)
        self.assertIn('ts_weights/Dataset299_body_1559subj',rows)
        self.assertIn('modelos/jhu_rectum',rows)
        self.assertNotIn('modelos/nv_segment_ct',rows)
        self.assertNotIn('modelos/rocards',rows)
        self.assertNotIn('registro',rows)
        self.assertGreater(len(rows['python']),20000)

if __name__=='__main__': unittest.main()
