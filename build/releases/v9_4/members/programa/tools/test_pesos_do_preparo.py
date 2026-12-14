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
        self.assertFalse(radai_config.escopo_relatos(self.config))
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
        self.assertFalse(radai_config.escopo_relatos(self.config))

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


if __name__ == "__main__":
    unittest.main()
