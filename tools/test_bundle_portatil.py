"""Regressões da montagem sem espelho: recursos locais, integridade, espaço e seleção."""
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'build'), str(ROOT/'app')]
import bundle_portatil as bundle
import configurar_ambiente as motor
import artefatos


class Portatil(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.sha = hashlib.sha256(b'valido').hexdigest()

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
        limpo = 6, hashlib.sha256(b'enxuto').hexdigest()
        modelos = {i: {'conteudo': [('peso', 6)], 'sha256': {'peso': self.sha}, 'enxuto': {'peso': limpo}} for i in ids}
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
                arquivo.write_bytes(b'enxuto')
                validador.validar(self.root)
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

    def test_corrompido_solicita_um_unico_dataset(self):
        folder='Dataset123_Peso'
        rel='ts_weights/'+folder+'/a'
        info=zipfile.ZipInfo(folder+'/a')
        def transfer(url,dest,progress):
            with zipfile.ZipFile(dest,'w') as z:z.writestr(info,b'valido')
        grupo='ts_weights/'+folder
        config = self.root / "radai_watcher.config"
        config.write_text("ENVIO_EXTERNO=1\nRELATOS_FALHA_ESCOPO=0\n", encoding="utf8")
        with mock.patch.dict(artefatos.PESOS_TS,{folder+'.zip':{'release':'test','bytes':10}}), \
                mock.patch.object(artefatos,'conferir_peso_ts',return_value=(True,'','')), \
                mock.patch.object(motor,'_transferir',side_effect=transfer) as baixar:
            with zipfile.ZipFile(self.root/'novo.zip','w') as out:
                for name,src,sha in bundle.complemento_ts(motor,grupo,{rel:(6,self.sha),rel+'antigo':(6,self.sha)},
                                                          {rel+'antigo':self.root},[],self.root,config):
                    self.assertEqual(sha,self.sha);bundle.escrever(out,name,src,sha)
            self.assertEqual(baixar.call_count,1)

    def test_disco_mesmo_volume_exige_so_saida_mais_temporarios(self):
        with mock.patch.object(bundle.shutil,'disk_usage',return_value=mock.Mock(free=124)):
            bundle.conferir_espaco(self.root,self.root,123,1)
            with self.assertRaisesRegex(OSError,'insuficiente'):
                bundle.conferir_espaco(self.root,self.root,123,2)

    def test_catalogo_cobre_perfil_atual_e_exclui_dados_privados(self):
        rows=bundle.inventario(dict(profile='full',modelos_omitidos={'nv_segment_ct'},so_cpu=False,cuda='cu121'),motor)
        self.assertIn('ts_weights/Dataset299_body_1559subj',rows)
        self.assertIn('modelos/jhu_rectum',rows)
        self.assertNotIn('modelos/nv_segment_ct',rows)
        self.assertNotIn('modelos/rocards',rows)
        self.assertNotIn('registro',rows)
        self.assertGreater(len(rows['python']),20000)

    def test_lista_so_pede_a_rede_que_o_app_abre(self):
        import radai_models
        import radai_tasks
        catalogo = bundle.catalogo_runtime()
        arquivos, inteiros = catalogo['files'], catalogo['inteiros']
        sem_uso = {f'modelos/{i}/{rel}' for i, m in radai_models.MODELOS.items() for rel in m.get('sem_uso', ())}
        self.assertEqual(len(sem_uso), 3)
        self.assertEqual([rel for rel in arquivos if radai_tasks.PLANO_MENOR in rel or rel in sem_uso], [])
        for ident, m in radai_models.MODELOS.items():
            publicados = dict(m.get('conteudo') or m.get('arquivos') or ())
            for rel, limpo in m.get('enxuto', {}).items():
                nome = f'modelos/{ident}/{rel}'
                with self.subTest(nome):
                    self.assertEqual(arquivos[nome][:2], list(limpo))
                    if rel in m.get('sha256', {}):
                        self.assertEqual(inteiros[nome], [publicados[rel], m['sha256'][rel]])

        self.assertEqual([rel.split('/')[1] for rel in arquivos if rel not in inteiros
                          and rel.endswith(('/checkpoint_final.pth', '.model'))], ['cubero_hn'])


class SemMemoriaDeTreino(unittest.TestCase):
    """O pacote leva só a rede; o arquivo inteiro continua aceito e nada muda na estação."""
    REDE, TREINO = b'rede', b'|estado do otimizador'
    TS = 'ts_weights/Dataset123_Peso/fold_0/checkpoint_final.pth'
    DO_AUTOR = 'ts_weights/Dataset124_Outro/fold_0/checkpoint_final.pth'
    MODELO = 'modelos/fantoma/fold_all/checkpoint_final.pth'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.registro, self.pedidos = [], []
        self.limpos = {rel: rel.encode() + self.REDE for rel in (self.TS, self.DO_AUTOR, self.MODELO)}
        self.inteiros = {rel: b + self.TREINO for rel, b in self.limpos.items()}
        self.grupos = {'python': {'python/python.exe': self.info(b'interprete')}}
        for rel, b in self.limpos.items():
            self.grupos['/'.join(rel.split('/')[:2])] = {rel: self.info(b)}
        pares = {self.info(self.limpos[rel])[1]: self.info(b) for rel, b in self.inteiros.items()}
        self.estacao = self.root / 'estacao'
        self.gravar(self.estacao / 'python/python.exe', b'interprete')
        self.gravar(self.estacao / self.TS, self.inteiros[self.TS])
        self.caches = self.root / 'caches'
        self.caches.mkdir()
        with zipfile.ZipFile(self.caches / 'LOCAL_SUITE_BUNDLE_v1.zip', 'w') as z:
            z.writestr('LOCAL_SUITE/' + self.MODELO, self.inteiros[self.MODELO])
        with zipfile.ZipFile(self.caches / 'Dataset124_Outro.zip', 'w') as z:
            z.writestr(self.DO_AUTOR.split('/', 1)[1], self.inteiros[self.DO_AUTOR])
        for alvo in (
                mock.patch.object(bundle, 'inventario', side_effect=lambda *a: self.grupos),
                mock.patch.object(bundle, 'inteiros', return_value=pares),
                mock.patch.object(artefatos, 'conferir_peso_ts', return_value=(True, '', '')),
                mock.patch.dict(artefatos.PESOS_TS, {'Dataset124_Outro.zip': {
                    'release': 'teste', 'bytes': (self.caches / 'Dataset124_Outro.zip').stat().st_size}}),
                mock.patch.dict('os.environ', {'SystemDrive': str(self.root), 'USERPROFILE': str(self.root)}),
                mock.patch.multiple(
                    motor, log=self.registro.append, tasks_do_perfil=lambda ctx: ('total_v3',),
                    _montar_codigo=lambda ctx: None, _gravar_selecao_modelos=lambda ctx, pasta: None,
                    _avulsos_do_pacote=lambda ctx: [('MANIFESTO.txt', ctx['destino'] / 'MANIFESTO.txt')],
                    _arquivos_do_bundle=lambda pasta, omitidos: [], etapa_distribuir=lambda ctx: None,
                    _rodar_enxugar=self.limpar)):
            alvo.start()
            self.addCleanup(alvo.stop)

    @staticmethod
    def info(b):
        return len(b), hashlib.sha256(b).hexdigest()

    @staticmethod
    def gravar(arquivo, b):
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_bytes(b)

    def limpar(self, py, args, timeout):
        """Faz com bytes o que o torch faz com o checkpoint de verdade."""
        arquivo, antes = Path(args[1]), Path(args[1]).read_bytes()
        self.pedidos.append((Path(py), Path(py).read_bytes(), antes))
        depois = antes.split(b'|')[0]
        self.assertEqual(self.info(depois)[1], args[2])
        arquivo.write_bytes(depois)
        return dict(estado='enxugado', tensores=1, **{f'{k}_{quando}': v for quando, b in (('antes', antes), ('depois', depois))
                                                    for k, v in zip(('bytes', 'sha256'), self.info(b))})

    def montar(self, estacao):
        ctx = dict(preparo=self.root / 'preparo', saida=self.root / 'saida', projeto='LOCAL_SUITE', produto='LOCAL_SUITE',
                   versao='9.9', modelos_omitidos=set(), profile='full', cuda='cu121')
        with zipfile.ZipFile(bundle.montar(motor, ctx, estacao, [self.caches])) as z:
            self.assertIsNone(z.testzip())
            return {n.removeprefix('LOCAL_SUITE/'): z.read(n) for n in z.namelist()}

    def test_pacote_leva_a_rede_e_o_manifesto_diz_as_duas_somas(self):
        pacote = self.montar(self.estacao)
        for rel, limpo in self.limpos.items():
            self.assertEqual(pacote[rel], limpo)
        componentes, trocados = pacote['MANIFESTO.txt'].decode('utf8').split('Checkpoints sem o estado do otimizador')
        for rel in self.limpos:
            self.assertIn(self.info(self.limpos[rel])[1] + '  ' + rel, componentes)
            self.assertIn(self.info(self.inteiros[rel])[1] + '  ' + rel, trocados)
        self.assertEqual((self.estacao / self.TS).read_bytes(), self.inteiros[self.TS])
        self.assertEqual(sorted(antes for _, _, antes in self.pedidos), sorted(self.inteiros.values()))

    def test_peso_ja_limpo_vai_direto(self):
        for rel, limpo in self.limpos.items():
            self.gravar(self.estacao / rel, limpo)
        pacote = self.montar(self.estacao)
        self.assertEqual([pacote[rel] for rel in self.limpos], list(self.limpos.values()))
        self.assertEqual(self.pedidos, [])

    def test_espaco_pedido_conta_inteiro_so_o_que_esta_inteiro(self):
        def pedido():
            with mock.patch.object(bundle, 'conferir_espaco', wraps=bundle.conferir_espaco) as espaco:
                self.montar(self.estacao)
            return espaco.call_args_list[0].args[2]
        inteiro = pedido()
        for rel, limpo in self.limpos.items():
            self.gravar(self.estacao / rel, limpo)
        self.assertEqual(inteiro - pedido(), len(self.limpos) * len(self.TREINO))

    def test_sem_espaco_ou_com_erro_o_pacote_sai_com_o_arquivo_inteiro(self):
        falha = {'estado': 'falhou', 'detalhe': 'sem memória'}
        cheio = [None] + [OSError('disco cheio')] * 3
        for motivo, alvo in (('sem memória', mock.patch.object(motor, '_rodar_enxugar', return_value=falha)),
                             ('disco cheio', mock.patch.object(bundle, 'conferir_espaco', side_effect=cheio))):
            self.registro.clear()
            with self.subTest(motivo), alvo:
                pacote = self.montar(self.estacao)
                self.assertEqual({rel: pacote[rel] for rel in self.inteiros}, self.inteiros)
                self.assertEqual(sum('KEPT' in linha and motivo in linha for linha in self.registro), 3)
                self.assertNotIn(self.TS, pacote['MANIFESTO.txt'].decode('utf8').split('Checkpoints sem o estado')[1])

    def test_limpa_so_as_pastas_da_montagem_interrompida(self):
        base = self.root / 'temporarios'
        velha, viva, alheia = (base / ('suite-portatil-' + n) for n in ('velha', 'viva', 'alheia'))
        for pasta in (velha, viva, alheia):
            self.gravar(pasta / 'resto.bin', b'x')
        (velha / bundle.MARCA).touch()
        with open(viva / bundle.MARCA, 'x'), bundle.pasta_de_trabalho(base, 'suite-portatil-') as pasta:
            self.assertEqual({p.name for p in base.iterdir()}, {viva.name, alheia.name, Path(pasta).name})
        self.assertEqual({p.name for p in base.iterdir()}, {viva.name, alheia.name})

    def test_tamanho_mostrado_e_o_do_pacote(self):
        import radai_tasks
        soma = {}
        for rel, info in bundle.catalogo_runtime()['files'].items():
            if rel.startswith('ts_weights/'):
                n = int(rel.split('/')[1].split('_')[0][7:])
                soma[n] = soma.get(n, 0) + info[0]
        self.assertEqual(radai_tasks.MB_NO_PACOTE, {n: round(v / 2**20) for n, v in soma.items()})

    def test_sem_estacao_limpa_com_o_python_do_proprio_pacote(self):
        with zipfile.ZipFile(self.caches / 'LOCAL_SUITE_BUNDLE_v1.zip', 'a') as z:
            z.writestr('LOCAL_SUITE/python/python.exe', b'interprete')
            z.writestr('LOCAL_SUITE/' + self.TS, self.inteiros[self.TS])
        pacote = self.montar(None)
        self.assertEqual({rel: pacote[rel] for rel in self.limpos}, self.limpos)
        self.assertEqual({(py.name, conteudo) for py, conteudo, _ in self.pedidos}, {('python.exe', b'interprete')})
        with mock.patch.object(bundle, 'extrair_python', side_effect=OSError('disco cheio')):
            self.pedidos.clear()
            pacote = self.montar(None)
        self.assertEqual({rel: pacote[rel] for rel in self.inteiros}, self.inteiros)
        self.assertEqual(self.pedidos, [])


@unittest.skipUnless(importlib.util.find_spec('torch'), 'A limpeza de verdade precisa do torch.')
class LimpezaDeVerdade(unittest.TestCase):
    def test_a_rede_do_checkpoint_fica_igual_byte_a_byte(self):
        cria = ("import sys, torch; "
                "torch.save({'network_weights': {'a': torch.arange(216.).view(8, 1, 3, 3, 3), 'b': torch.ones(8)}, "
                "'optimizer_state': {'state': {0: torch.zeros(9000)}}, 'init_args': {'fold': 0}}, sys.argv[1])")
        with tempfile.TemporaryDirectory() as tmp:
            origem, conferido, copia = (Path(tmp) / n for n in ('origem.pth', 'conferido.pth', 'peso.pth'))
            subprocess.run([sys.executable, '-c', cria, str(origem)], check=True)
            conferido.write_bytes(origem.read_bytes())
            r = motor.enxugar_checkpoint(sys.executable, conferido)
            self.assertEqual(r['sha256_depois'], 'e76f90a8d6ea97ae7de1d504a18dd69a807dfc2e9f3c26230f25d7886ccbd268',
                             'Mudou o aviso gravado no arquivo ou o torch: meça de novo todas as somas de enxuto do registro e da lista.')
            with mock.patch.object(bundle, 'inteiros', return_value={r['sha256_depois']: (r['bytes_antes'], r['sha256_antes'])}):
                argumentos = motor, sys.executable, 'teste', origem, r['sha256_antes']
                self.assertTrue(bundle.enxugar(*argumentos, r['sha256_depois'], copia))
            self.assertEqual(copia.read_bytes(), conferido.read_bytes())
            self.assertLess(copia.stat().st_size, origem.stat().st_size - 30000)
            igual = motor.comparar_checkpoints(sys.executable, origem, copia)
            self.assertEqual((igual['estado'], igual['tensores'], igual['digest_a']), ('iguais', 2, igual['digest_b']))
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ['conferido.pth', 'origem.pth', 'peso.pth'])
            with mock.patch.object(motor, '_rodar_enxugar', side_effect=AssertionError):
                self.assertEqual(motor.enxugar_checkpoint(sys.executable, copia)['estado'], 'sem_estado_do_otimizador')

if __name__=='__main__': unittest.main()
