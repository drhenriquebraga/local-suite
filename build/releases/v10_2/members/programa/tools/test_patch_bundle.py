"""Só árvores temporárias, sem servidor nem pesos reais."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ("app", "build")]
import patch_bundle as p
import preparar_espelho as mirror
import radai_setup_offline as offline
import radai_version as versoes
import radai_atualizar as a
import requisitos


def sem_modelos(fonte, idents):
    """O registro de modelos sem as entradas pedidas, com o resto do arquivo igual."""
    import ast
    linhas = fonte.splitlines(keepends=True)
    tabela = next(no.value for no in ast.parse(fonte).body
                  if isinstance(no, ast.Assign) and getattr(no.targets[0], "id", None) == "MODELOS")
    fora = set()
    for chave, valor in zip(tabela.keys, tabela.values):
        if chave.value in idents:
            fora.update(range(chave.lineno - 1, valor.end_lineno))
    return b"".join(x for i, x in enumerate(linhas) if i not in fora)


class Patch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.estacao = self.tmp / "estacao"
        self.estacao.mkdir()
        self.raiz = self.tmp / "preparo" / "programa"
        self.raiz.mkdir(parents=True)
        self.out = self.tmp / "destino"
        for path in ("_requisitos.json", "app/radai_models.py", "app/radai_tasks.py",
                     "app/radai_pacote.py", "build/requirements-demo.txt",
                     "build/configurar_ambiente.py", "build/artefatos.py", "build/requisitos.py", "build/patch_bundle.py",
                     "packager/prepare.ps1", "packager/UPDATE.ps1", "app/radai_watcher.py", "NOTICE"):
            (self.raiz / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, self.raiz / path)

        self.real = dict(p.APROVADOS)
        guarda = patch.dict(p.APROVADOS, clear=True)
        guarda.start()
        self.addCleanup(guarda.stop)
        registro = self.raiz / "app/radai_models.py"
        self.registro_real = registro.read_bytes()
        registro.write_bytes(sem_modelos(self.registro_real, {k.split("/")[1] for k in self.real}))
        requisitos.gravar(self.raiz, self.raiz, "9.6.1")
        self.ini = "PROJETO=LOCAL_SUITE\nPRODUTO=RADIOTERAPIA_AI_LOCAL_SUITE\nBUNDLE_MINIMO=9.0\nVERSAO="
        (self.estacao / "entrega.txt").write_text(self.ini + "9.0")
        (self.estacao / "MANIFESTO.txt").write_text("Versao: 9.0\n")
        (self.estacao / "python").mkdir()
        (self.estacao / "python/python.exe").touch()
        (self.raiz / "entrega.txt").write_text(self.ini + "9.6.1")
        (self.raiz.parent / "START_HERE_TO_INSTALL_LOCAL_SUITE.cmd").write_bytes(b"exit")
        self.base = dict(requisitos.ler(self.raiz), versao="9.0")
        (self.estacao / "_requisitos.json").write_text(json.dumps(self.base))
        self.setup = self.tmp / "RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.6.1.zip"

    def preparar(self):
        with ZipFile(self.setup, "w") as z:
            for arq in self.raiz.parent.rglob("*"):
                if arq.is_file():
                    z.write(arq, arq.relative_to(self.raiz.parent).as_posix())
        p.indexar(self.setup)
        with ZipFile(self.setup) as z:
            z.extract(p.INDICE, self.raiz.parent)

    def test_programa_offline_sem_extras_e_espelho(self):
        self.preparar()
        (self.raiz / "app/diagnostico.json").write_bytes(b"nao copiar")
        (self.raiz / "app/patch_extra.py").write_bytes(b"nao copiar")
        with patch.object(p.urllib.request, "build_opener", side_effect=AssertionError("rede")):
            zipado = p.montar(self.raiz, self.out, "9.0", "9.0", rede=True)
        with ZipFile(zipado) as z:
            p.validar_indice(z)
            linhas = [{"name": n, "sha256": hashlib.sha256(z.read(n)).hexdigest()}
                      for n in z.namelist() if n != p.INDICE]
            self.assertEqual(z.read(p.INDICE), p.indice_da_receita(reversed(linhas)))
            with self.assertRaises(ValueError):
                p.indice_da_receita(linhas + [dict(linhas[0], name="programa/modelos/a/peso.pt")])
            self.assertFalse(any("diagnostico.json" in n or "patch_extra" in n for n in z.namelist()))
        self.assertEqual(offline.conferir(zipado, self.estacao, self.tmp / "descompactado"), ("9.0","9.6.1"))
        pasta, digest = mirror.preparar(self.setup, self.tmp / "site")
        self.assertEqual(p.assinatura(pasta / "v9.6.1" / mirror.LATEST), digest)
        self.assertEqual(json.loads((pasta / "latest.json").read_text())["sha256"], digest)
        self.assertFalse((pasta / "v9.6.1" / "patch").exists())
        with self.assertRaises(FileExistsError):
            p.montar(self.raiz, self.out, "9.0", "9.0")

    def test_recusa_versao_e_arquivo_adulterado(self):
        self.preparar()
        for v, base in [("9.0", "8.9"), ("9.1", "9.2"), ("9.6.1","9.0"), ("10.0","9.0"), ("a","9.0")]:
            with self.assertRaises(ValueError):
                p.montar(self.raiz, self.out, v, base)
        (self.raiz / "packager/prepare.ps1").write_text("alterado")
        with self.assertRaisesRegex(ValueError,"was changed after it was published"):
            p.montar(self.raiz, self.out,"9.4","9.0")
        self.assertFalse(list(self.out.glob("*")))

    def test_github_indisponivel_manifesto_e_download_do_espelho(self):
        self.preparar()
        site, _ = mirror.preparar(self.setup, self.tmp / "site")
        acessos = []
        def resposta(req, **kwargs):
            url = req.full_url
            self.assertTrue(url.startswith(p.ESPELHO + "/"))
            acessos.append(url)
            path = site / url.split(p.ESPELHO + "/")[1].split("?")[0]
            corpo = io.BytesIO(path.read_bytes())
            corpo.geturl = lambda: url
            corpo.headers = {"Content-Length": str(path.stat().st_size)}
            corpo.status = 200
            return corpo
        with patch.object(versoes, "_consultar_primario", return_value={"estado":"erro","erro":"firewall"}), \
                patch("radai_config.exigir_envio_externo"), \
                patch.object(versoes, "envio_externo_permitido", return_value=True), \
                patch.object(versoes, "_entrega_txt", return_value="9.0"), \
                patch.object(versoes, "nome_do_instalador_latest", return_value=mirror.LATEST), \
                patch.object(p.urllib.request, "urlopen", side_effect=resposta):
            info = versoes.consultar(versoes.URL_VERSOES)
            self.assertEqual(info.get("fonte"),"espelho", info)
            recebido = versoes.baixar_instalador(info["instalador"],str(self.out))
            self.assertTrue(recebido["ok"], recebido)
            self.assertEqual(p.assinatura(Path(recebido["arquivo"])),p.assinatura(self.setup))
            self.assertEqual(len(acessos),2)

    def test_app_exibe_adicionais_e_espera_aceite(self):
        self.preparar()
        info = {"estado":"nova","versao":"9.6.1","instalador":{"url":"https://example.org"}}
        arquivo = {"ok": True,"arquivo":str(self.setup)}
        (self.estacao / "radai_lancador.py").touch()
        with patch.dict(a._CTX, {"cancelar":False}), patch.dict(a._E), \
                patch.object(a, "pasta_do_programa",return_value=str(self.estacao)), \
                patch.object(a, "pasta_de_trabalho",return_value=str(self.out)), \
                patch.object(a, "decidir",return_value=("pacote","MOTIVO=PATCH_BYTES=246321000\r\n")), \
                patch.object(a, "_soltar_se_segurei"), patch.object(a, "_log"), \
                patch.object(versoes,"ultima_consulta",return_value=info), \
                patch.object(versoes,"baixar_instalador",return_value=arquivo), \
                patch.object(a, "lancar_preparador") as abrir:
            a._fluxo(False, apenas_codigo=True)
            self.assertEqual(a._E["etapa"], a.BUNDLE, a._E)
            self.assertEqual(a._E["patch_bytes"], 246321000)
            abrir.assert_not_called()

    def recursos(self):
        self.dados = {"modelos/exemplo/peso.onnx": b"objeto teste", "modelos/exemplo/plan.json": b"{}"}
        self.itens = {n: (len(b), hashlib.sha256(b).hexdigest(),"CC-BY-4.0","https://example.org/origem","AUTOR_TESTE")
                      for n,b in self.dados.items()}
        with (self.raiz / "NOTICE").open("a",encoding="utf8") as f:
            f.write("\nAUTOR_TESTE https://example.org/origem CC-BY-4.0\n")
        arquivos = self.raiz / "app/radai_models.py"
        texto = arquivos.read_text(encoding="utf-8-sig")
        self.assertIn("MODELOS = {",texto)
        modelo = {"arquivos": [(Path(k).name, v[0]) for k,v in self.itens.items()],
                  "sha256": {Path(k).name: v[1] for k,v in self.itens.items()}}
        arquivos.write_text(texto.replace("MODELOS = {","MODELOS = {'exemplo': %r," % modelo,1),encoding="utf8")
        guarda = patch.dict(p.APROVADOS, self.itens)
        guarda.start()
        self.addCleanup(guarda.stop)
        requisitos.gravar(self.raiz, self.raiz, "9.6.1")

    def test_completa_faltantes_e_reconfere_a_base(self):
        self.recursos()
        self.assertFalse(requisitos.comparar_estacao(self.raiz,self.estacao)[0])
        self.preparar()
        for n,b in self.dados.items():
            arq = self.tmp / "cache" / n
            arq.parent.mkdir(parents=True,exist_ok=True)
            arq.write_bytes(b)
        pacote = p.montar(self.raiz, self.out,"9.2","9.0", cache=self.tmp / "cache")
        cache = pacote.parent / "patch"
        self.assertEqual(len(list(cache.glob("*.bin"))),2)
        salvo = self.estacao / "modelos/exemplo/plan.json"
        salvo.parent.mkdir(parents=True)
        salvo.write_bytes(b"{}")
        data = salvo.stat().st_mtime_ns
        self.assertEqual(len(p.faltantes(self.estacao)),1)
        p.materializar(self.raiz, self.estacao, p.faltantes(self.estacao),cache=cache)
        self.assertTrue(requisitos.comparar_estacao(self.raiz,self.estacao)[0])
        self.assertEqual(data, salvo.stat().st_mtime_ns)
        salvo.write_bytes(b"xx")
        self.assertFalse(requisitos.comparar_estacao(self.raiz,self.estacao)[0])
        with self.assertRaises(ValueError):
            p.faltantes(self.estacao)

    def test_so_espelho_sem_github(self):
        self.recursos()
        objetos = {self.itens[k][1]: b for k,b in self.dados.items()}
        def servir(url,timeout):
            self.assertTrue(url.startswith("https://drhenriquebraga.com.br/_distribuicao/radioterapia-ai/local-suite/atualizacoes/v9.6.1/patch/"))
            return io.BytesIO(objetos[Path(url).stem])
        with patch.object(p.urllib.request,"build_opener") as cliente:
            cliente.return_value.open.side_effect = servir
            p.materializar(self.raiz, self.estacao, p.faltantes(self.estacao),rede=True)
            p.materializar(self.raiz, self.estacao, p.faltantes(self.estacao),rede=True)
            self.assertEqual(cliente.return_value.open.call_count,2)
        with self.assertRaises(ValueError):
            p.SemRedirecionamento().redirect_request(None,None,None,None,None,"https://outro.test/")

    def test_falha_sem_alterar_arquivos_ou_burlar_licenca(self):
        self.recursos()
        for k, b in self.dados.items():
            (self.tmp / (self.itens[k][1]+".bin")).write_bytes(b)
        (self.tmp / (self.itens[k][1]+".bin")).write_bytes(b"zz")
        with self.assertRaises(ValueError):
            p.materializar(self.raiz,self.estacao,self.itens,cache=self.tmp)
        self.assertFalse((self.estacao/"modelos").exists())
        for lic in ("", "CC-BY-NC-4.0", "desconhecida"):
            item = self.itens[k]
            with patch.dict(p.APROVADOS,{k:(*item[:2],lic,*item[3:])}):
                with self.assertRaises(ValueError):
                    p.catalogo(self.raiz)
        with self.assertRaises(ValueError):
            p.caminho(self.estacao, "modelos/exemplo/../../privado.json")
        with self.assertRaises(ValueError):
            p.materializar(self.raiz,self.estacao,{"modelos/extra/x.pt":item},cache=self.tmp)

    def test_recusa_base_pendente_ou_runtime_distinto(self):
        self.recursos()
        with patch.dict(p.APROVADOS, {"modelos/exemplo/ausente.txt":next(iter(self.itens.values()))}):
            with self.assertRaisesRegex(ValueError, "do not match the patch"):
                p.plano(self.raiz)
        (self.estacao / "bundle-origem.json").write_text('{"source":"pending"}')
        with self.assertRaises(ValueError):
            p.validar_estacao(self.raiz,self.estacao,self.base,requisitos.ler(self.raiz))
        with (self.raiz / "build/requirements-demo.txt").open("a") as f:
            f.write("\nextra==1.0\n")
        with self.assertRaises(ValueError):
            p.plano(self.raiz)

    def test_concorrencia_preserva_arquivo_existente_e_desfaz_criados(self):
        self.recursos()
        for k, b in self.dados.items():
            (self.tmp / (self.itens[k][1]+".bin")).write_bytes(b)
        primeiro, segundo = [self.estacao / k for k in self.dados]
        segundo.parent.mkdir(parents=True)
        segundo.write_bytes(b"outra montagem")
        with self.assertRaises(FileExistsError):
            p.materializar(self.raiz, self.estacao, self.itens, cache=self.tmp)
        self.assertFalse(primeiro.exists())
        self.assertEqual(segundo.read_bytes(), b"outra montagem")

    def test_o_que_esta_aprovado_soma_sobre_a_base_9_0(self):
        """A rede de músculos do ombro chega à estação já instalada, sem trocar nada do que está lá."""
        self.assertTrue(self.real)
        (self.raiz / "app/radai_models.py").write_bytes(self.registro_real)
        requisitos.gravar(self.raiz, self.raiz, "9.6.1")
        with patch.dict(p.APROVADOS, self.real):
            atual, base = p.plano(self.raiz)
            self.assertEqual(base["impressao"], p.IMPRESSAO)
            self.assertNotEqual(atual["impressao"], p.IMPRESSAO)
            ok, motivo = requisitos.comparar_estacao(self.raiz, self.estacao)
            self.assertFalse(ok)
            self.assertEqual(motivo[0], "PATCH_BYTES=%d" % sum(v[0] for v in self.real.values()))
            self.assertEqual(set(p.faltantes(self.estacao)), set(self.real))
            for nome, (n, sha, _lic, fonte, _credito) in self.real.items():
                publica, espelho = p.enderecos(self.raiz, nome, sha)
                self.assertTrue(publica.startswith(fonte + "/files/"), publica)
                self.assertTrue(espelho.startswith(p.ESPELHO + "/v9.6.1/patch/"), espelho)

    def test_fonte_publica_primeiro_e_espelho_quando_ela_falha(self):
        self.recursos()
        nome, dados = next(iter(self.dados.items()))
        n, sha, _lic, fonte, _credito = self.itens[nome]
        publica = fonte + "/files/peso.onnx"
        registro = self.raiz / "app/radai_models.py"
        registro.write_text(registro.read_text(encoding="utf8").replace(
            "MODELOS = {'exemplo': {", "MODELOS = {'exemplo': {'url_por_arquivo': {'peso.onnx': %r}, " % publica, 1),
            encoding="utf8")
        espelho = "%s/v9.6.1/patch/%s.bin" % (p.ESPELHO, sha)
        for respostas, pedidos in (({publica: dados}, [publica]),
                                   ({espelho: dados}, [publica, espelho]),
                                   ({publica: b"x" * n, espelho: dados}, [publica, espelho])):
            vistos = []
            def servir(url, timeout):
                vistos.append(url)
                if url not in respostas:
                    raise OSError("fora do ar")
                return io.BytesIO(respostas[url])
            alvo = self.tmp / ("saida%d" % len(respostas)) / str(len(pedidos))
            with patch.object(p.urllib.request, "build_opener") as cliente:
                cliente.return_value.open.side_effect = servir
                p.materializar(self.raiz, alvo, {nome: self.itens[nome]}, rede=True)
            self.assertEqual(vistos, pedidos)
            self.assertEqual((alvo / nome).read_bytes(), dados)
        with patch.object(p.urllib.request, "build_opener") as cliente:
            cliente.return_value.open.side_effect = OSError("sem internet")
            with self.assertRaises(OSError):
                p.materializar(self.raiz, self.tmp / "nada", {nome: self.itens[nome]}, rede=True)
        self.assertFalse((self.tmp / "nada" / nome).exists())


if __name__ == "__main__":
    unittest.main()
