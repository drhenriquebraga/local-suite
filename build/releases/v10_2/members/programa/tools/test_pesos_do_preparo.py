"""Regressões do preparo de pesos em instalações diretas, portáteis e offline."""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / nome) for nome in ("build", "app", "tools")]
import bundle_portatil
import configurar_ambiente as motor
import pesos_do_preparo as preparo
import radai_config
import radai_models as modelos


class PesosDoPreparo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.estacao = self.base / "estacao"
        self.estacao.mkdir()
        self.config = self.estacao / radai_config.NOME_CONFIG
        self.dados = b"peso oficial para o teste"
        self.sha = hashlib.sha256(self.dados).hexdigest()
        self.info = len(self.dados), self.sha
        self.alvo = self.estacao / "peso.bin"

    def cliente(self):
        modelos._baixar_arquivo("https://github.com/exemplo/peso.bin", self.alvo,
                                len(self.dados), "teste", "peso.bin", sha_esperado=self.sha)

    def test_primeira_escolha_importa_o_arquivo_sem_liberar_http_nem_relato(self):
        salvo = self.base / "peso.bin"
        salvo.write_bytes(self.dados)
        with preparo.fontes_da_estacao(self.config), \
             patch.object(preparo, "selecionar_download", return_value=salvo) as escolha, \
             patch("urllib.request.urlopen", side_effect=AssertionError):
            self.cliente()
        self.assertEqual(escolha.call_count, 1)
        self.assertEqual(self.alvo.read_bytes(), self.dados)
        self.assertFalse(self.config.exists())
        self.assertIsNone(modelos.ARQUIVO_LOCAL_DO_PREPARO.get())

    def test_recusa_configurada_e_cancelamento_bloqueiam_a_rede(self):
        with preparo.fontes_da_estacao(self.config), patch("urllib.request.urlopen", side_effect=AssertionError):
            with patch.object(preparo, "selecionar_download", return_value=None):
                with self.assertRaisesRegex(radai_config.EnvioExternoDesligado, "bundle"):
                    self.cliente()
            self.config.write_text("ENVIO_EXTERNO=0\nRELATOS_FALHA_ESCOPO=0\n", encoding="utf8")
            antes = self.config.read_bytes()
            with patch.object(preparo, "selecionar_download", side_effect=AssertionError):
                with self.assertRaisesRegex(radai_config.EnvioExternoDesligado, "Configurações"):
                    self.cliente()
            self.assertEqual(self.config.read_bytes(), antes)
        self.assertFalse(self.alvo.exists())

    def test_arquivo_alterado_com_mesmo_tamanho_preserva_o_destino(self):
        salvo = self.base / "peso.bin"
        salvo.write_bytes(b"!" * len(self.dados))
        self.alvo.write_bytes(b"anterior")
        with preparo.fontes_da_estacao(self.config), \
             patch.object(preparo, "selecionar_download", return_value=salvo), \
             patch("urllib.request.urlopen", side_effect=AssertionError):
            with self.assertRaisesRegex(OSError, "sha256"):
                self.cliente()
        self.assertEqual(self.alvo.read_bytes(), b"anterior")
        self.assertFalse(self.alvo.with_suffix(".bin.parcial").exists())

    def test_config_real_e_get_unico_so_do_arquivo_faltante(self):
        requisicoes = []
        conteudo = self.dados
        class Servidor(BaseHTTPRequestHandler):
            def do_GET(self):
                requisicoes.append((self.command, self.path))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(conteudo)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Servidor)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.config.write_text("ENVIO_EXTERNO=1\nRELATOS_FALHA_ESCOPO=0\n", encoding="utf8")
        antes = self.config.read_bytes()
        nome = "teste"
        modelo = {"nome": nome, "motor": nome, "licenca": "teste", "uso_permitido": "livre",
                  "arquivos": [("local.bin", len(conteudo)), ("faltante.bin", len(conteudo))],
                  "sha256": {"local.bin": self.sha, "faltante.bin": self.sha},
                  "url_por_arquivo": {p: f"http://127.0.0.1:{server.server_port}/{p}"
                                      for p in ("local.bin", "faltante.bin")}}
        pasta = self.estacao / "modelos" / nome
        pasta.mkdir(parents=True)
        (pasta / "local.bin").write_bytes(conteudo)
        ctx = {"bundle": self.estacao, "instalar": self.estacao, "raiz": ROOT, "projeto": "LOCAL_SUITE"}
        with patch.dict(modelos.MODELOS, {nome: modelo}, clear=True), \
             patch.object(preparo, "selecionar_download", side_effect=AssertionError), \
             patch.object(motor, "log"), patch.dict(os.environ, {"RADAI_CONFIG": str(self.base/"erro.config")}):
            for _ in range(2):
                motor.baixar_modelos_do_registro(ctx, modelos, [], exigidos=[nome])
            self.assertEqual(os.environ["RADAI_CONFIG"], str(self.base/"erro.config"))
        self.assertEqual(requisicoes, [("GET", "/faltante.bin")])
        self.assertEqual((pasta / "faltante.bin").read_bytes(), conteudo)
        self.assertEqual(self.config.read_bytes(), antes)

    def test_cache_selecionado_repara_modelo_e_ts_sem_rede(self):
        arq = self.base / "escolhido.zip"
        modelo = "modelos/teste/peso.bin"
        ts = "ts_weights/Dataset01_teste/fold_0/checkpoint_final.pth"
        with zipfile.ZipFile(arq, "w") as z:
            for rel in (modelo, ts):
                z.writestr("LOCAL_SUITE/" + rel, self.dados)
            z.writestr("LOCAL_SUITE/fora_do_inventario.bin", b"fora")
        ctx = {"bundle": self.estacao, "projeto": "LOCAL_SUITE", "raiz": self.base,
               "cache_portatil": [arq]}
        cache = preparo.CacheDoPreparo(ctx)
        cache.pacotes = [arq]
        cache.pastas = []
        (self.estacao / modelo).parent.mkdir(parents=True)
        (self.estacao / modelo).write_bytes(b"!" * len(self.dados))
        with patch.object(preparo, "arquivos_por_modelo", return_value={"teste": {"peso.bin": self.info}}), \
             patch.object(preparo, "inventario_ts", return_value={"Dataset01_teste": {"fold_0/checkpoint_final.pth": self.info}}), \
             patch("urllib.request.urlopen", side_effect=AssertionError):
            self.assertEqual(cache.restaurar("teste", {}), 1)
            self.assertEqual(cache.restaurar("teste", {}), 0)
            self.assertEqual(cache.restaurar_ts({"pasta":"Dataset01_teste"}), 1)
            self.assertEqual(cache.restaurar_ts({"pasta":"Dataset01_teste"}), 0)
        self.assertEqual((self.estacao/modelo).read_bytes(), self.dados)
        self.assertEqual((self.estacao/ts).read_bytes(), self.dados)
        self.assertFalse((self.estacao/"fora_do_inventario.bin").exists())

    def test_marca_extraida_nao_mascara_checkpoint_corrompido(self):
        pasta = self.estacao / "modelos/moose"
        pasta.mkdir(parents=True)
        alvo = pasta / "checkpoint.pth"
        alvo.write_bytes(self.dados)
        (pasta / "pesos_extraidos.txt").write_text("extraido", encoding="utf8")
        with patch.object(preparo, "arquivos_por_modelo", return_value={"moose":{"checkpoint.pth":self.info}}):
            self.assertFalse(preparo.validar_extraidos(pasta, "moose", {}))
            alvo.write_bytes(b"!" * len(self.dados))
            self.assertEqual(preparo.validar_extraidos(pasta, "moose", {}), ["checkpoint.pth"])

    def test_pacote_portatil_respeita_estacao_bloqueada_antes_de_pedir_um_ts(self):
        nome = "Dataset831_TotalSegmentator_part1_organs_1830subj"
        self.config.write_text("ENVIO_EXTERNO=0\n", encoding="utf8")
        with patch.object(preparo, "selecionar_download", side_effect=AssertionError), \
             patch.object(motor, "_transferir", side_effect=AssertionError):
            with self.assertRaises(radai_config.EnvioExternoDesligado):
                list(bundle_portatil.complemento_ts(motor, "ts_weights/"+nome, {}, {}, [], self.base, self.config))

    def test_moose_repara_apenas_o_zip_com_conteudo_danificado(self):
        pasta = self.estacao / "modelos/moose"
        pasta.mkdir(parents=True)
        m = modelos.MODELOS["moose"]
        arquivos = {"Dataset778_body/checkpoint.pth": self.info, "Dataset888_coracao/checkpoint.pth": self.info}
        for rel in arquivos:
            alvo = pasta / rel
            alvo.parent.mkdir(parents=True)
            alvo.write_bytes(self.dados)
        with patch.object(preparo, "arquivos_por_modelo", return_value={"moose": arquivos}):
            preparo.conferir_marcas(pasta, "moose", m)
            self.assertEqual(modelos._zips_ja_extraidos(m, pasta), set(m["extrair"]))
            (pasta / "Dataset778_body/checkpoint.pth").write_bytes(b"!" * len(self.dados))
            preparo.conferir_marcas(pasta, "moose", m)
            self.assertEqual(modelos._zips_ja_extraidos(m, pasta), {"clin_ct_cardiac_ras_21052025.zip"})

    @unittest.skipUnless(os.name == "nt", "Diálogo nativo do instalador Windows")
    def test_dialogo_so_abre_fonte_oficial_apos_sim(self):
        import ctypes
        from types import SimpleNamespace
        url = "https://github.com/exemplo/releases/download/v1/peso.bin"
        with patch.object(ctypes.windll.user32, "MessageBoxW", return_value=7), patch.object(os, "startfile") as abrir:
            self.assertIsNone(preparo.selecionar_download("teste", "peso.bin", url))
            abrir.assert_not_called()
        with patch.object(ctypes.windll.user32, "MessageBoxW", return_value=6), patch.object(os, "startfile") as abrir, \
             patch("subprocess.run", return_value=SimpleNamespace(stdout=str(self.base / "peso.bin"))):
            self.assertEqual(preparo.selecionar_download("teste", "peso.bin", url), self.base/"peso.bin")
            abrir.assert_called_once_with(url)
        with patch.object(ctypes.windll.user32, "MessageBoxW", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                preparo.selecionar_download("teste", "peso.bin", "http://exemplo.invalid/peso.bin")


class SemMemoriaDeTreino(unittest.TestCase):
    """A instalação direta limpa só o que acabou de chegar. O que já estava na estação não é reescrito."""
    LIMPO, INTEIRO = b"rede", b"rede|estado do otimizador"
    TS = "Dataset123_Peso/fold_0/checkpoint_final.pth"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.estacao = self.base / "estacao"
        self.py = self.estacao / "python/python.exe"
        self.registro, self.recebidos = [], []
        self.limpo, self.inteiro = ((len(b), hashlib.sha256(b).hexdigest()) for b in (self.LIMPO, self.INTEIRO))
        arq = self.base / "LOCAL_SUITE_BUNDLE_v1.zip"
        with zipfile.ZipFile(arq, "w") as z:
            z.writestr("LOCAL_SUITE/modelos/fantoma/novo.pth", self.INTEIRO)
            z.writestr("LOCAL_SUITE/ts_weights/" + self.TS, self.INTEIRO)
        self.antigo = self.estacao / "modelos/fantoma/antigo.pth"
        for alvo, conteudo in ((self.py, b"interprete"), (self.antigo, self.INTEIRO)):
            alvo.parent.mkdir(parents=True)
            alvo.write_bytes(conteudo)
        os.utime(self.antigo, (1e9, 1e9))
        self.ctx = {"bundle": self.estacao, "instalar": self.estacao, "destino": self.base, "py": self.py,
                    "raiz": self.base, "projeto": "LOCAL_SUITE", "cache_portatil": [arq]}
        nomes = "novo.pth", "antigo.pth"
        self.modelo = {"nome": "fantoma", "motor": "fantoma", "licenca": "teste", "uso_permitido": "livre",
                       "arquivos": [(n, self.inteiro[0]) for n in nomes], "sha256": {n: self.inteiro[1] for n in nomes},
                       "enxuto": {n: self.limpo for n in nomes}, "url_por_arquivo": {n: "https://exemplo.invalid/" + n for n in nomes}}
        ambiente = {"SystemDrive": str(self.base), "USERPROFILE": str(self.base), "RADAI_MODELOS_DIR": str(self.estacao / "modelos")}
        for alvo in (patch.dict(os.environ, ambiente),
                     patch.dict(modelos.MODELOS, {"fantoma": self.modelo}, clear=True),
                     patch.object(preparo, "arquivos_por_modelo", return_value={"fantoma": {n: self.limpo for n in nomes}}),
                     patch.object(preparo, "inventario_ts", return_value={"Dataset123_Peso": {self.TS.split("/", 1)[1]: self.limpo}}),
                     patch.object(bundle_portatil, "inteiros", return_value={self.limpo[1]: self.inteiro}),
                     patch("urllib.request.urlopen", side_effect=AssertionError),
                     patch.object(motor, "log", self.registro.append), patch.object(motor, "_rodar_enxugar", self.limpar)):
            alvo.start()
            self.addCleanup(alvo.stop)

    def limpar(self, py, args, timeout):
        """Faz com bytes o que o torch faz com o checkpoint de verdade."""
        arquivo = Path(args[1])
        self.recebidos.append(arquivo.name)
        self.assertEqual((py, arquivo.read_bytes()), (self.py, self.INTEIRO))
        self.assertIn(args[2], ("", self.limpo[1]))
        arquivo.write_bytes(self.LIMPO)
        return dict(zip(("estado", "tensores", "bytes_antes", "sha256_antes", "bytes_depois", "sha256_depois"),
                        ("enxugado", 1, *self.inteiro, *self.limpo)))

    def instalar_modelo(self):
        motor.baixar_modelos_do_registro(self.ctx, modelos, [], exigidos=["fantoma"])
        self.assertTrue(modelos.estado_do_modelo("fantoma")["instalado"])
        self.assertEqual((self.antigo.read_bytes(), self.antigo.stat().st_mtime), (self.INTEIRO, 1e9))
        return (self.antigo.parent / "novo.pth").read_bytes()

    def instalar_ts(self):
        item = {"id": 123, "pasta": "Dataset123_Peso", "zip": "Dataset123_Peso.zip", "url": "https://exemplo.invalid/peso.zip"}
        self.assertEqual(motor.instalar_peso_ts(item, self.estacao / "ts_weights", self.base / "cache", py_do_pacote=self.py,
                                                cache_local=preparo.CacheDoPreparo(self.ctx)), "ja")
        return (self.estacao / "ts_weights" / self.TS).read_bytes()

    def test_limpa_o_que_chegou_e_guarda_o_que_ja_estava(self):
        for _ in range(2):
            self.assertEqual((self.instalar_modelo(), self.instalar_ts()), (self.LIMPO, self.LIMPO))
        self.assertEqual(self.recebidos, ["novo.pth", "checkpoint_final.pth"])
        self.assertEqual(motor._ler_recibo_do_enxugar(self.base)["modelos/fantoma/novo.pth"]["sha256_antes"], self.inteiro[1])

    def test_falha_na_limpeza_deixa_o_arquivo_inteiro_e_a_instalacao_segue(self):
        def disco_cheio(py, args, timeout):
            args[3].write_bytes(b"pela metade")
            return {"estado": "falhou", "detalhe": "disco cheio"}

        with patch.object(motor, "_rodar_enxugar", disco_cheio):
            for _ in range(2):
                self.assertEqual((self.instalar_modelo(), self.instalar_ts()), (self.INTEIRO, self.INTEIRO))
        self.assertEqual(sum("KEPT (disco cheio)" in linha for linha in self.registro), 2)
        self.assertEqual(list(self.base.rglob("*.parcial")), [])

    def test_limpeza_interrompida_some_e_o_download_em_andamento_fica(self):
        pasta = self.estacao / "modelos/fantoma"
        nossos = [pasta / n for n in ("novo.pth.enxuto.parcial", "novo.pth.enxuto-0a1b2c3d.parcial")]
        alheios = [pasta / n for n in ("novo.pth.parcial", "nota.enxuto-x.parcial")]
        for p in nossos + alheios:
            p.write_bytes(b"x")
        motor.limpar_sobras_do_enxugar(self.estacao)
        self.assertEqual([p.exists() for p in nossos + alheios], [False, False, True, True])

    def test_manifesto_confere_o_peso_limpo_e_o_inteiro(self):
        import artefatos
        chave = "fantoma/peso.pth"
        alvo = self.base / "peso.pth"
        tabela = {chave: {"componente": "fantoma", "bytes": self.inteiro[0], "sha256": self.inteiro[1]}}
        recibo = {"sha256_antes": self.inteiro[1], "sha256_depois": "0" * 64}
        with patch.object(artefatos, "ARTEFATOS", tabela), \
                patch.object(bundle_portatil, "limpos", return_value={"modelos/" + chave: self.limpo[1]}):
            for conteudo, info in ((self.LIMPO, self.limpo), (self.INTEIRO, self.inteiro)):
                alvo.write_bytes(conteudo)
                for linha in (artefatos.linha_manifesto(chave, str(alvo), motor._soma_do_limpo(chave)),
                              motor._linha_do_enxuto(artefatos, chave, alvo, recibo)):
                    self.assertNotIn("NAO CONFERE", linha)
                    self.assertIn("bytes %d" % info[0], linha)
                    self.assertIn("sha256     " + info[1], linha)
            alvo.write_bytes(b"outro")
            self.assertIn("NAO CONFERE", artefatos.linha_manifesto(chave, str(alvo), motor._soma_do_limpo(chave)))
            self.assertIn("NAO CONFERE", motor._linha_do_enxuto(artefatos, chave, alvo, recibo))

    def test_extracao_deixa_de_fora_a_rede_que_o_app_nao_abre(self):
        fica = "Dataset831_x/nnUNetTrainer__nnUNetPlans__3d_fullres/fold_0/checkpoint_final.pth"
        sai = fica.replace("nnUNetPlans", "nnUNetResEncUNetLPlans_8"), "Dataset831_x/checkpoint_best.pth"
        pasta = self.base / "extraido"
        for i, extrair in enumerate((lambda arq: motor._extrair_como_a_biblioteca(arq, pasta, "Dataset831_x"),
                                     lambda arq: modelos._extrair_se_preciso("fantoma", {"extrair": arq.name, "sem_uso": sai[1:]}, pasta))):
            arq = pasta / f"pesos{i}.zip"
            pasta.mkdir(exist_ok=True)
            with zipfile.ZipFile(arq, "w") as z:
                for rel in (fica, sai[i]):
                    z.writestr(rel, self.LIMPO)
            extrair(arq)
            self.assertEqual([p.relative_to(pasta).as_posix() for p in pasta.rglob("*.pth")], [fica])


if __name__ == "__main__":
    unittest.main()
