# -*- coding: utf-8 -*-
"""O catálogo das falas do ajudante: textos nas doze línguas, respostas, alvos, entrega e o já visto."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "build")]
import radai_languages as idiomas
import radai_roteiro as guia

LACUNA = re.compile(r"\{\w+\}")


class Catalogo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        dados = guia._falas()
        cls.falas, cls.textos = dados["falas"], dados["textos"]

    def test_doze_linguas_com_as_mesmas_falas_respostas_e_lacunas(self):
        self.assertEqual(set(self.textos), {i[0] for i in idiomas.IDIOMAS})
        pt = self.textos["pt-BR"]
        for lingua, textos in self.textos.items():
            self.assertEqual(set(textos), set(self.falas), lingua)
            for ident, texto in textos.items():
                with self.subTest(lingua=lingua, fala=ident):
                    self.assertTrue(texto["texto"].strip())
                    self.assertEqual(bool(texto.get("detalhe")), bool(pt[ident].get("detalhe")))
                    self.assertEqual(len(texto.get("respostas", [])), len(self.falas[ident].get("respostas", [])))
                    self.assertTrue(all(r.strip() for r in texto.get("respostas", [])))
                    for campo in ("texto", "detalhe"):
                        self.assertEqual(sorted(LACUNA.findall(texto.get(campo, ""))), sorted(LACUNA.findall(pt[ident].get(campo, ""))))

    def test_texto_curto_e_sem_o_que_saiu_do_produto(self):
        for ident, texto in self.textos["pt-BR"].items():
            with self.subTest(fala=ident):
                self.assertLessEqual(max(len(texto["texto"]), len(texto.get("detalhe", ""))), 160)
        for lingua, textos in self.textos.items():
            inteiro = json.dumps(textos, ensure_ascii=False)
            self.assertNotRegex(inteiro, r"\bFULL\b|/lung|[!！¡]", lingua)

    def test_regras_de_cada_tipo(self):
        for ident, f in self.falas.items():
            with self.subTest(fala=ident):
                self.assertFalse(ident.startswith("forge."))
                self.assertFalse({"prova", "marcar"} & set(f))
                self.assertIn(f["tipo"], ("pergunta", "momento", "primeira_vez", "controle"))
                if f["tipo"] == "pergunta":
                    foco = [r for r in f["respostas"] if r["valor"] == f["foco"]]
                    self.assertEqual(len(foco), 1)
                    self.assertFalse(foco[0].get("perigo"))
                    self.assertEqual(len({r["valor"] for r in f["respostas"]}), len(f["respostas"]))
                elif f["tipo"] == "controle":
                    self.assertTrue(f["alvo"])
                else:
                    self.assertIn(f["vez"], ("unica", "ocorrencia", "abertura", "sempre"))
        self.assertEqual(sum(bool(f.get("espontanea")) for f in self.falas.values()), 19)

    def test_uma_fala_de_abertura_por_tela(self):
        telas = [f["tela"] for f in self.falas.values() if f.get("quando") == "abrir"]
        self.assertEqual(len(telas), len(set(telas)))


class Entrega(unittest.TestCase):
    def setUp(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.cfg = Path(pasta.name) / "config"
        self.cfg.write_text("DICAS_AO_INICIAR=1\n", encoding="utf8")
        self.vistas = self.cfg.with_name(guia.ARQUIVO_FALAS)
        aceite = patch("radai_consent.aceito", return_value=True)
        aceite.start()
        self.addCleanup(aceite.stop)

        def subir():
            app = FastAPI()
            guia.montar(app, self.cfg)
            return TestClient(app)
        self.subir = subir

    def marcar(self, c, ident):
        sessao = c.get("/api/roteiro/falas").json()["sessao"]
        return c.post(guia.ROTA_API, json={"acao": "fala_vista", "valor": ident, "sessao": sessao}).status_code

    def test_uma_lingua_por_vez_e_ingles_sem_traducao(self):
        dados = {"versao": 1, "falas": {"a": {"tipo": "pergunta", "respostas": [{"valor": "x", "perigo": True}]}, "b": {"tipo": "momento"}},
                 "textos": {"pt-BR": {"a": {"texto": "pt", "respostas": ["p"]}, "b": {"texto": "só pt"}}, "en": {"a": {"texto": "en", "respostas": ["e"]}}, "ar": {}}}
        with patch.object(guia, "_falas", return_value=dados):
            falas = guia.falas_na_lingua("ar")
            self.assertEqual((falas["a"]["texto"], falas["a"]["idioma"]), ("en", "en"))
            self.assertEqual(falas["a"]["respostas"], [{"valor": "x", "perigo": True, "texto": "e"}])
            self.assertEqual(falas["b"]["texto"], "só pt")
            self.assertEqual(guia.falas_na_lingua("pt-BR")["a"]["texto"], "pt")
            self.assertNotIn("texto", dados["falas"]["a"])

    def test_ja_visto_fica_no_servidor_e_vale_para_outra_abertura(self):
        with self.subir() as c:
            self.assertEqual(c.get("/api/roteiro/falas").json()["vistas"], [])
            self.assertEqual([self.marcar(c, i) for i in ("tela.lote", "tela.lote", "fila.comecou")], [200] * 3)
            for errado in ("nao.existe", "editor.descartar", "vigia.falhou", None, ["tela.lote"], 3):
                self.assertEqual(self.marcar(c, errado), 422, errado)
        self.assertEqual(json.loads(self.vistas.read_text()), ["tela.lote", "fila.comecou"])
        with self.subir() as c:
            d = c.get("/api/roteiro/falas?idioma=en").json()
            self.assertEqual((d["vistas"], d["dicas"]), (["tela.lote", "fila.comecou"], True))
            self.assertEqual(d["falas"]["tela.lote"]["texto"], guia._falas()["textos"]["en"]["tela.lote"]["texto"])

    def test_arquivo_estragado_ou_sem_escrita_nao_derruba_a_rota(self):
        for conteudo in (b"{", b"\xff\xfe", b"3", b'["nao.existe", 4]'):
            self.vistas.write_bytes(conteudo)
            with self.subir() as c:
                self.assertEqual(c.get("/api/roteiro/falas").json()["vistas"], [])
        with self.subir() as c:
            with patch("radai_config._gravar_bytes", side_effect=PermissionError()):
                self.assertEqual(self.marcar(c, "tela.lote"), 503)
            with patch.object(guia.Sessao, "falas_vistas", side_effect=PermissionError()):
                self.assertEqual(c.get("/api/roteiro/falas").status_code, 200)
            with patch.object(guia, "_falas", side_effect=OSError()):
                self.assertEqual(c.get("/api/roteiro/falas").status_code, 503)

    def test_marcar_como_vista_pede_a_sessao_atual_e_o_aceite(self):
        with self.subir() as c:
            pedido = {"acao": "fala_vista", "valor": "tela.lote", "sessao": "anterior"}
            self.assertEqual(c.post(guia.ROTA_API, json=pedido).status_code, 409)
            pedido["sessao"] = c.get("/api/roteiro/falas").json()["sessao"]
            self.assertEqual(c.post(guia.ROTA_API, json=pedido, headers={"origin": "https://other.example"}).status_code, 403)
            with patch("radai_consent.aceito", return_value=False):
                self.assertEqual(c.post(guia.ROTA_API, json=pedido).status_code, 409)
        self.assertFalse(self.vistas.exists())

    def test_o_instalador_leva_o_catalogo_e_nao_o_que_a_estacao_viu(self):
        import empacotar_instalador as pacote
        self.assertIn(guia.ARQUIVO_FALAS, pacote.ARQUIVOS_DA_ESTACAO)
        self.assertIn('"app/data/falas-suite.json"', (RAIZ / "build/empacotar_instalador.py").read_text(encoding="utf8"))
        self.assertTrue(pacote.entra("programa/app/data/falas-suite.json"))

    def test_guia_inicial_leva_a_comparacao_e_ao_editor(self):
        rotas = [p["rota"] for p in guia.PASSOS]
        self.assertEqual(rotas[4:6], ["/contourlab/editor?comparar=1", "/contourlab/editor"])
        self.assertEqual((guia.DESTINOS["compare"], guia.DESTINOS["video"]), ("/contourlab/editor?comparar=1", "/contourlab/editor"))
        self.assertFalse([r for r in rotas + list(guia.DESTINOS.values()) if "/lung/nodulos" in r])


if __name__ == "__main__":
    unittest.main(verbosity=1)
