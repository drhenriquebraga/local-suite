"""A cópia igual à publicada mostra a identidade visual; a alterada funciona neutra e não se atualiza sozinha."""
import ast
import asyncio
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import radai_original as O

DIFERENTE = {"original": False, "lista": True, "diferentes": ["radai_batch.py"]}


def alterada():
    return patch.dict(O._CACHE, estado=DIFERENTE)


class Conferencia(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="radai_original_")
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name) / "app"
        (self.raiz / "data").mkdir(parents=True)
        (self.raiz / "a.py").write_bytes(b"x = 1\n")
        (self.raiz / "b.css").write_bytes(b"a{color:red}")

    def lista(self, **muda):
        dados = {"schema": 1, "versao": "9.9", "arquivos": {
            n: hashlib.sha256((self.raiz / n).read_bytes()).hexdigest() for n in ("a.py", "b.css")}}
        dados.update(muda)
        (self.raiz / O.LISTA).write_text(json.dumps(dados), encoding="utf-8")

    def test_copia_igual_e_original(self):
        self.lista()
        self.assertEqual(O.conferir(self.raiz), {"original": True, "lista": True, "diferentes": []})

    def test_um_byte_ou_um_arquivo_a_menos_ja_e_alterada(self):
        self.lista()
        (self.raiz / "a.py").write_bytes(b"x = 2\n")
        self.assertEqual(O.conferir(self.raiz)["diferentes"], ["a.py"])
        (self.raiz / "b.css").unlink()
        self.assertEqual(O.conferir(self.raiz)["diferentes"], ["a.py", "b.css"])

    def test_sem_lista_ou_com_lista_quebrada_e_alterada(self):
        self.assertFalse(O.conferir(self.raiz)["original"])
        for muda in ({"schema": 2}, {"arquivos": {}}, {"arquivos": ["a.py"]}):
            self.lista(**muda)
            self.assertFalse(O.conferir(self.raiz)["original"], muda)
        (self.raiz / O.LISTA).write_text("{", encoding="utf-8")
        self.assertFalse(O.conferir(self.raiz)["original"])

    def test_a_arvore_de_desenvolvimento_conta_como_original(self):
        forge = self.raiz.parent / "forge" / "app"
        forge.mkdir(parents=True)
        (forge / "forge_servidor.py").write_bytes(b"")
        self.assertTrue(O.conferir(self.raiz)["original"])


class Aparencia(unittest.TestCase):
    def test_a_cor_vira_cinza_e_o_aviso_continua_vermelho(self):
        css = O.neutralizar_css("a{color:#3b82f6;background:rgba(20,80,200,.4)}b{color:#d32f2f;--warn:#e1b23b}")
        self.assertNotIn("3b82f6", css)
        self.assertIn("rgba(", css)
        self.assertIn("#d32f2f", css)
        self.assertIn("--warn:#e1b23b", css)

    def test_a_fonte_fica_generica_e_o_tamanho_nao_muda(self):
        css = O.neutralizar_css("h1{font:400 61px/1.08 Anton,'Arial Narrow',sans-serif}p{font-family:Outfit}code{font-family:Consolas}")
        self.assertIn("400 61px/1.08 Arial,sans-serif", css)
        self.assertNotIn("Anton", css)
        self.assertNotIn("Outfit", css)
        self.assertIn("monospace", css)

    def test_foto_arte_e_avatar_somem_e_o_resto_passa(self):
        for caminho in ("/porta/henrique-braga.jpg", "/porta/local-suite-vidros-v2.png",
                        "/api/roteiro/avatar/avatar", "/img/forge-hero.png"):
            self.assertEqual(O.substituto(caminho)[0], 404, caminho)
        self.assertEqual(O.substituto("/favicon.svg")[:2], (200, "image/svg+xml"))
        self.assertIsNone(O.substituto("/api/ajuda-tasks/heart.png"))

    def test_json_script_e_imagem_medica_voltam_iguais(self):
        for tipo in ("application/json", "text/javascript", "image/png", ""):
            self.assertEqual(O.neutralizar(tipo, b"color:#3b82f6"), b"color:#3b82f6")

    def resposta(self, tipo, corpo, caminho="/x", extra=()):
        async def app(scope, receive, send):
            await send({"type": "http.response.start", "status": 200, "headers": [
                (b"content-type", tipo), (b"content-length", str(len(corpo)).encode()), (b"etag", b"1"), *extra]})
            await send({"type": "http.response.body", "body": corpo[:5], "more_body": True})
            await send({"type": "http.response.body", "body": corpo[5:]})
        fora = []

        async def send(m):
            fora.append(m)
        asyncio.run(O.Neutro(app)({"type": "http", "method": "GET", "path": caminho, "headers": []}, None, send))
        return dict(fora[0]["headers"]), b"".join(m.get("body", b"") for m in fora[1:])

    def test_a_camada_troca_a_pagina_e_deixa_o_download_intacto(self):
        pagina = b"<html><head><style>a{color:#3b82f6}</style></head><body>ok</body></html>"
        cab, corpo = self.resposta(b"text/html; charset=utf-8", pagina)
        self.assertNotIn(b"3b82f6", corpo)
        self.assertIn(b"display:none", corpo)
        self.assertEqual(int(cab[b"content-length"]), len(corpo))
        self.assertNotIn(b"etag", cab)
        baixa = [(b"content-disposition", b"attachment; filename=relatorio.html")]
        self.assertEqual(self.resposta(b"text/html", pagina, extra=baixa)[1], pagina)
        self.assertEqual(self.resposta(b"application/json", b'{"a":"#3b82f6"}')[1], b'{"a":"#3b82f6"}')

    def test_a_camada_so_entra_na_copia_alterada(self):
        class App:
            camadas = []

            def add_middleware(self, c):
                self.camadas.append(c)
        with patch.dict(O._CACHE, estado={"original": True}):
            self.assertFalse(O.montar(App()))
        with alterada():
            self.assertTrue(O.montar(App()))
        self.assertEqual(App.camadas, [O.Neutro])


class Atualizacao(unittest.TestCase):
    def test_a_copia_alterada_nao_baixa_nem_instala(self):
        import radai_atualizar as A
        with alterada(), patch.object(A, "_mudar") as mudar, patch.object(A, "estado_publico", return_value={}):
            for acao in A.SO_DO_ORIGINAL:
                A.agir(acao)
        self.assertEqual(len(mudar.call_args_list), len(A.SO_DO_ORIGINAL))
        for c in mudar.call_args_list:
            self.assertEqual(c.kwargs["motivo_chave"], O.M_ATUALIZAR)
        with alterada():
            self.assertIn("erro", A.abrir_setup_offline("programa", "pasta", ""))

    def test_a_versao_nova_aparece_com_o_link_do_github(self):
        import radai_version as V
        dado = {"estado": "nova", "versao": "9.99", "link": "https://exemplo/x.zip", "instalador": {"tamanho": 9}}
        with alterada(), patch.object(V, "ultima_consulta", return_value=dado):
            tela = V.para_a_tela()
        self.assertTrue(tela["nova"])
        self.assertTrue(tela["alterada"])
        self.assertEqual(tela["link"], O.LINK_VERSOES)
        self.assertFalse(tela.get("bytes_instalador"))

    def test_a_copia_alterada_nao_envia_relato_de_falha(self):
        import radai_failure_report as F
        fonte = ast.parse((RAIZ / "app/radai_failure_report.py").read_text(encoding="utf-8"))
        report = next(n for n in fonte.body if isinstance(n, ast.FunctionDef) and n.name == "report")
        guarda = [i for i, n in enumerate(report.body) if "alterada" in ast.dump(n)]
        self.assertTrue(guarda and guarda[0] <= 2)
        self.assertTrue(callable(F.report))

    def test_o_instalador_confere_o_pacote_antes_de_baixar(self):
        ps = (RAIZ / "packager/prepare.ps1").read_text(encoding="utf-8-sig")
        self.assertLess(ps.index("function PacoteComCodigoOriginal"), ps.index("function BaixarInstaladorNovo"))
        self.assertIn("} elseif (-not (PacoteComCodigoOriginal)) {", ps)
        self.assertIn(O.LISTA.replace("/", "\\"), ps)


class Sobre(unittest.TestCase):
    def test_a_foto_viaja_no_pacote_e_o_avatar_nao_ganha_legenda(self):
        import radai_panel as P
        self.assertIn("/porta/henrique-braga.jpg", P.SOBRE_CARTAO + P.SOBRE_SECAO)
        self.assertNotIn("avatars.githubusercontent", P.SOBRE_CARTAO + P.SOBRE_SECAO)
        self.assertNotIn("avatar", P.SOBRE_CARTAO + P.SOBRE_SECAO)

    def test_as_frases_novas_tem_os_doze_idiomas(self):
        import radai_original_i18n as T
        for frase in T.FRASES:
            self.assertEqual(len(frase), 12, frase[0])
            self.assertTrue(all(frase), frase[0])

    def test_nenhum_texto_da_suite_fala_em_build_oficial(self):
        import re
        for pasta, filtro in (("app", "*.py"), ("packager", "*.*"), (".", "*.md")):
            for p in (RAIZ / pasta).glob(filtro):
                if p.is_file() and p.suffix in (".py", ".json", ".txt", ".ps1", ".cmd", ".md"):
                    self.assertIsNone(re.search(r"(?i)build oficial|official build", p.read_text(encoding="utf-8-sig")), p.name)


if __name__ == "__main__":
    unittest.main()
