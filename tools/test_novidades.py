"""A regra que a página de toda versão cumpre, e a segurança das rotas de novidades. Não requer navegador, pesos ou exames."""
import datetime
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))
import radai_consent
import radai_delivery
import radai_languages
import radai_novidades
import radai_roteiro
import radai_version

DADOS = RAIZ / "app/data"
LINGUAS = [i[0] for i in radai_languages.IDIOMAS]
LIMITES = {"titulo": 60, "texto": 170, "alt": 400}
MEDIDA, TETO_DA_IMAGEM, TETO_DAS_IMAGENS = (640, 400), 45 * 1024, 1500 * 1024


def versao_da_arvore():
    return re.search(r"(?m)^VERSION\s+(\S+)", (RAIZ / "VERSION.txt").read_text(encoding="utf8"))[1]


def faltas(dados, versao):
    """O que impede a versão de sair com a página dela; lista vazia quando está tudo certo."""
    from PIL import Image
    fora, fontes, ids = [], {}, set()
    versoes = json.loads((dados / "novidades.json").read_text(encoding="utf8"))["versoes"]
    nomes = [v["versao"] for v in versoes]
    if versao not in nomes:
        fora.append("a versão %s não tem página" % versao)
    if any(not radai_version._maior(a, b) for a, b in zip(nomes, nomes[1:])):
        fora.append("as versões não vão da mais nova para a mais antiga")
    if any(a["data"] < b["data"] or datetime.date.fromisoformat(a["data"]).isoformat() != a["data"] for a, b in zip(versoes, versoes[1:] + versoes[-1:])):
        fora.append("as datas não acompanham as versões")
    for pasta in ("novidades", "ajuda-tasks"):
        arquivo = dados / pasta / "fontes.json"
        fontes[pasta] = json.loads(arquivo.read_text(encoding="utf8")) if arquivo.is_file() else {}
    for v in versoes:
        if not 1 <= len(v["itens"]) <= radai_novidades.ITENS_DA_PAGINA:
            fora.append("%s: a página tem de 1 a 24 itens" % v["versao"])
        for item in v["itens"]:
            ident = item["id"]
            if ident in ids or not re.fullmatch(re.escape(v["versao"]) + r"-[\w-]{1,40}", ident, re.A):
                fora.append("%s: id repetido ou de outra versão" % ident)
            ids.add(ident)
            if not isinstance(item["clinico"], bool) or not re.fullmatch(r"(/[\w./?=&#-]*)?", item.get("onde") or "", re.A):
                fora.append("%s: clinico ou onde fora do formato" % ident)
            for campo in ("titulo", "texto") + ("alt",) * bool(item.get("imagem")):
                textos = item.get(campo) or {}
                for lingua in LINGUAS:
                    t = textos.get(lingua) or ""
                    if not t.strip():
                        fora.append("%s: falta %s em %s" % (ident, campo, lingua))
                    if len(t) > LIMITES[campo]:
                        fora.append("%s: %s em %s passa de %d caracteres" % (ident, campo, lingua, LIMITES[campo]))
                    if re.search("[<>\u2014]", t):
                        fora.append("%s: %s em %s tem marca ou travessão" % (ident, campo, lingua))
            if not item.get("imagem"):
                if item["clinico"]:
                    fora.append("%s: item clínico sem imagem" % ident)
                continue
            nome = radai_novidades.NOME_DA_IMAGEM.fullmatch(item["imagem"])
            arquivo = nome and dados / (nome[1] or "novidades") / nome[2]
            if not arquivo or not arquivo.is_file():
                fora.append("%s: a imagem %s não existe" % (ident, item["imagem"]))
                continue
            fonte = fontes[nome[1] or "novidades"]
            if not (fonte.get(nome[2]) or fonte.get(arquivo.stem)):
                fora.append("%s: a imagem %s não tem fonte" % (ident, item["imagem"]))
            if not nome[1]:
                with Image.open(arquivo) as figura:
                    if (figura.format, figura.size) != ("WEBP", MEDIDA) or arquivo.stat().st_size > TETO_DA_IMAGEM:
                        fora.append("%s: a imagem não é um WebP de 640 x 400 até 45 KB" % ident)
    if sum(p.stat().st_size for p in (dados / "novidades").glob("*.webp")) > TETO_DAS_IMAGENS:
        fora.append("as imagens passam de 1,5 MB")
    return fora


def imagem(lado=(640, 400)):
    import io
    from PIL import Image
    saida = io.BytesIO()
    Image.linear_gradient("L").resize(lado).save(saida, "WEBP")
    return saida.getvalue()


def pagina(versao, data, *itens):
    return {"versao": versao, "data": data, "itens": [dict(
        {"id": "%s-%s" % (versao, nome), "clinico": bool(figura), "titulo": {l: nome + " " + l for l in LINGUAS}, "texto": {l: "Texto " + l for l in LINGUAS}},
        **({"imagem": figura, "alt": {l: "Figura " + l for l in LINGUAS}} if figura else {}), **mais) for nome, figura, mais in itens]}


class Pasta(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.dados = Path(pasta.name) / "data"
        for nome in ("novidades", "ajuda-tasks"):
            (self.dados / nome).mkdir(parents=True)
        (self.dados / "novidades/9.3-loja.webp").write_bytes(imagem())
        (self.dados / "novidades/fontes.json").write_text('{"9.3-loja.webp":{"titulo":"Exemplo"}}', encoding="utf8")
        (self.dados / "ajuda-tasks/reto.png").write_bytes(b"png")
        (self.dados / "ajuda-tasks/fontes.json").write_text('{"reto":{"titulo":"Exemplo"}}', encoding="utf8")
        self.versoes = [pagina("9.4", "2026-12-31", ("nova", "", {})),
                        pagina("9.3", "2026-12-28", ("aviso", "", {"onde": "/nao-existe"}), ("loja", "9.3-loja.webp", {"onde": "/lote#mama"}), ("nidus", "", {"onde": "/neuro/nidus"})),
                        pagina("9.2", "2026-11-02", ("reto", "../ajuda-tasks/reto.png", {}))]
        self.gravar()

    def gravar(self, **trocas):
        (self.dados / "novidades.json").write_text(json.dumps(dict({"esquema": radai_novidades.ESQUEMA, "versoes": self.versoes}, **trocas)), encoding="utf8")
        radai_novidades._versoes.cache_clear()


class RegraDeTodaVersao(Pasta):
    def test_a_versao_que_sai_tem_a_pagina_completa(self):
        fora = faltas(DADOS, versao_da_arvore())
        self.assertEqual("\n".join(fora[:40]), "", "%d faltas" % len(fora))

    def test_o_exemplo_certo_passa(self):
        self.assertEqual(faltas(self.dados, "9.4"), [])

    def test_o_que_falta_reprova(self):
        def item(versao, n):
            return self.versoes[versao]["itens"][n]
        casos = (("a versão 9.5 não tem página", lambda: None, "9.5"),
                 ("item clínico sem imagem", lambda: item(1, 1).pop("imagem")),
                 ("falta titulo em bn", lambda: item(1, 0)["titulo"].pop("bn")),
                 ("falta texto em ko", lambda: item(1, 0)["texto"].update(ko=" ")),
                 ("falta alt em ar", lambda: item(1, 1)["alt"].pop("ar")),
                 ("titulo em de passa de 60", lambda: item(0, 0)["titulo"].update(de="x" * 61)),
                 ("texto em fr passa de 170", lambda: item(0, 0)["texto"].update(fr="x" * 171)),
                 ("tem marca ou travessão", lambda: item(0, 0)["texto"].update(it="<b>x</b>")),
                 ("não existe", lambda: item(1, 1).update(imagem="9.3-outra.webp")),
                 ("não existe", lambda: item(1, 1).update(imagem="../../segredo.webp")),
                 ("não tem fonte", lambda: (self.dados / "novidades/fontes.json").write_text("{}")),
                 ("não tem fonte", lambda: (self.dados / "ajuda-tasks/fontes.json").write_text("{}")),
                 ("640 x 400", lambda: (self.dados / "novidades/9.3-loja.webp").write_bytes(imagem((600, 400)))),
                 ("640 x 400", lambda: (self.dados / "novidades/9.3-loja.webp").write_bytes(imagem() + bytes(TETO_DA_IMAGEM))),
                 ("1,5 MB", lambda: (self.dados / "novidades/sobra.webp").write_bytes(bytes(TETO_DAS_IMAGENS))),
                 ("de 1 a 24 itens", lambda: self.versoes[0].update(itens=[])),
                 ("id repetido", lambda: item(1, 0).update(id="9.3-loja")),
                 ("id repetido", lambda: item(1, 0).update(id="9.2-aviso")),
                 ("da mais nova para a mais antiga", lambda: self.versoes.reverse()),
                 ("as datas", lambda: self.versoes[1].update(data="2027-01-01")))
        for esperado, quebrar, *versao in casos:
            with self.subTest(esperado=esperado):
                self.setUp()
                quebrar()
                self.gravar()
                self.assertRegex("\n".join(faltas(self.dados, *(versao or ["9.4"]))), re.escape(esperado))


class Rotas(Pasta):
    def setUp(self):
        super().setUp()
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        self.cfg = self.dados.parent / "radai_watcher.config"
        self.arquivo = self.cfg.with_name(radai_novidades.ARQUIVO_VISTA)
        self.aceite, self.pacote, self.instalada = True, None, "9.3"
        for alvo in (patch.object(radai_novidades, "DATA", self.dados),
                     patch.object(radai_delivery, "carimbo", lambda *a: {"versao": self.instalada}),
                     patch.object(radai_version, "pacote_de_novidades", lambda: self.pacote),
                     patch.object(radai_consent, "aceito", lambda *a: self.aceite),
                     patch.object(radai_consent, "_caminho", lambda: self.dados.parent / "consentimento/atual.json")):
            alvo.start()
            self.addCleanup(alvo.stop)
        self.app = FastAPI()
        self.app.get("/lote")(lambda: "")
        radai_novidades.montar(self.app, self.cfg)
        self.c = TestClient(self.app)

    def ler(self, idioma="pt-BR"):
        r = self.c.get(radai_novidades.ROTA_API, params={"idioma": idioma})
        self.assertEqual((r.status_code, r.headers["cache-control"]), (200, "no-store"))
        return r.json()

    def test_versoes_ate_a_instalada_na_lingua_pedida(self):
        d = self.ler()
        self.assertEqual((d["instalada"], [v["versao"] for v in d["versoes"]]), ("9.3", ["9.3", "9.2"]))
        loja, aviso, nidus = d["versoes"][0]["itens"]
        self.assertEqual(loja, {"id": "9.3-loja", "titulo": "loja pt-BR", "texto": "Texto pt-BR", "alt": "Figura pt-BR",
                                "imagem": "/api/novidades/imagem/9.3-loja", "onde": "/lote#mama"})
        self.assertEqual((aviso["titulo"], aviso["imagem"], aviso["onde"]), ("aviso pt-BR", "", ""), "tela que não existe sai sem endereço")
        self.assertEqual(nidus["onde"], "/config#ps_neuro", "sem o plugin, o item leva ao cartão dele")
        self.assertEqual(self.ler("bn")["versoes"][0]["itens"][0]["titulo"], "loja bn")
        self.versoes[1]["itens"][1]["titulo"].pop("bn")
        self.gravar()
        self.assertEqual(self.ler("bn")["versoes"][0]["itens"][0]["titulo"], "loja en")
        self.assertEqual(self.ler("../../x")["idioma"], radai_languages.padrao_efetivo())

    def test_a_pagina_da_versao_nova_vem_do_pacote(self):
        self.assertIsNone(self.ler()["pacote"])
        self.pacote = {"buscando": True}
        self.assertEqual(self.ler()["pacote"], {"buscando": True})
        self.pacote = pagina("9.4", "2026-12-31", ("nova", "data:image/webp;base64,AA==", {}))
        p = self.ler("ja")["pacote"]
        self.assertEqual((p["versao"], p["itens"][0]["titulo"], p["itens"][0]["imagem"]), ("9.4", "nova ja", "data:image/webp;base64,AA=="))

    def test_quando_a_janela_abre_sozinha(self):
        self.assertEqual((self.ler()["momento"], json.loads(self.arquivo.read_text())), ("estreia", {"versao": "9.3"}), "instalação nova")
        self.assertEqual(self.ler()["momento"], "", "a estreia vale uma vez, mesmo que a tela não receba a resposta")
        self.arquivo.unlink()
        self.cfg.write_text("ROOT=R:\\Exames\nGUIA_VISTO=1\n", encoding="utf8")
        self.assertEqual((self.ler()["momento"], self.ler()["guia"]), ("chegou", True), "quem já usava e não tem registro")
        self.cfg.write_text("GUIA_VISTO=\n", encoding="utf8")
        self.assertEqual(self.ler()["momento"], "estreia")
        for nome in (radai_roteiro.ARQUIVO_DICAS, radai_roteiro.ARQUIVO_FALAS):
            self.arquivo.unlink(missing_ok=True)
            self.cfg.with_name(nome).write_text("[]")
            self.assertEqual(self.ler()["momento"], "chegou", "quem já viu %s" % nome)
            self.cfg.with_name(nome).unlink()
        historico = self.dados.parent / "consentimento/historico"
        historico.mkdir(parents=True)
        (historico / "a.json").write_text("{}")
        self.assertEqual(self.ler()["momento"], "chegou", "quem já aceitou termos antes")
        for versao, momento in (("9.2", "chegou"), ("9.3", ""), ("9.4", "")):
            self.arquivo.write_text('{"versao":"%s"}' % versao)
            self.assertEqual(self.ler()["momento"], momento, versao)
        self.arquivo.write_text("estragado")
        self.assertEqual(self.ler()["momento"], "chegou")
        self.instalada = "9.5"
        self.assertEqual(self.ler()["momento"], "", "versão sem página não abre janela")

    def test_so_a_propria_tela_marca_a_versao_como_vista(self):
        def marcar(status, corpo=None, **cab):
            r = self.c.post(radai_novidades.ROTA_API + "/vista", content=json.dumps({"versao": "9.3"}) if corpo is None else corpo, headers=cab)
            self.assertEqual((r.status_code, self.arquivo.exists()), (status, status == 200), (corpo, cab))
        marcar(403, origin="https://other.example")
        marcar(403, **{"sec-fetch-site": "cross-site"})
        self.aceite = False
        marcar(409)
        self.aceite = True
        for corpo in ('{"versao":"9.4"}', '{"versao":"../x"}', '{"versao":["9.3"]}', "[]", "{", "null", '{"versao":"9.3"%s}' % (" " * 300)):
            marcar(422, corpo)
        with patch.object(radai_novidades.config, "_gravar_bytes", side_effect=PermissionError):
            marcar(503)
            self.assertEqual(self.ler()["momento"], "estreia", "a pasta que não deixa gravar não derruba a janela")
        marcar(200)
        self.assertEqual(json.loads(self.arquivo.read_text()), {"versao": "9.3"})
        self.assertEqual(self.ler()["momento"], "")
        self.instalada = ""
        self.arquivo.unlink()
        marcar(422, '{"versao":""}')

    def test_a_imagem_sai_so_pelo_id_do_item(self):
        r = self.c.get("/api/novidades/imagem/9.3-loja")
        self.assertEqual((r.status_code, r.headers["content-type"], r.content[8:12]), (200, "image/webp", b"WEBP"))
        self.assertEqual(self.c.get("/api/novidades/imagem/9.2-reto").headers["content-type"], "image/png")
        self.cfg.write_text("GUIA_VISTO=1\n", encoding="utf8")
        for ident in ("9.3-loja.webp", "9.3-aviso", "novidades.json", "..%2fnovidades.json", "..%2f..%2fradai_watcher.config", "%2e%2e%2fnovidades.json",
                      "..%5c..%5cradai_watcher.config", "C:%5cWindows%5cwin.ini", "%00", " "):
            self.assertEqual(self.c.get("/api/novidades/imagem/" + ident).status_code, 404, ident)

    def test_o_nome_escrito_no_arquivo_nao_sai_das_duas_pastas(self):
        (self.dados / "segredo.webp").write_bytes(b"x")
        (self.dados.parent / "segredo.webp").write_bytes(b"x")
        for nome in ("../segredo.webp", "../../segredo.webp", "..\\segredo.webp", "../ajuda-tasks/../segredo.webp", "fontes.json", ".webp",
                     str(self.dados / "segredo.webp"), (self.dados / "segredo.webp").as_posix(), "//servidor/pasta/x.webp", "x.webp:fluxo"):
            self.versoes[1]["itens"][1]["imagem"] = nome
            self.gravar()
            self.assertEqual(self.c.get("/api/novidades/imagem/9.3-loja").status_code, 404, nome)

    def test_arquivo_ausente_ou_estragado_nao_derruba_a_rota(self):
        for conteudo in ("", "[]", '{"esquema":"outro/9","versoes":[]}'):
            (self.dados / "novidades.json").write_text(conteudo)
            radai_novidades._versoes.cache_clear()
            self.assertEqual(self.c.get(radai_novidades.ROTA_API).status_code, 503)
            self.assertEqual(self.c.get("/api/novidades/imagem/9.3-loja").status_code, 404)
        self.gravar()
        self.assertEqual(self.ler()["instalada"], "9.3", "a falha não fica guardada")

    def test_a_peca_da_casca_nao_leva_marca_que_feche_o_bloco(self):
        peca = radai_novidades.PARA_A_CASCA
        self.assertEqual([peca.count(m) for m in ("<style", "</style>", "<script", "</script>", "@M_ALTERADA@")], [1, 1, 1, 1, 0])
        with patch.object(radai_novidades, "DATA", self.dados):
            self.assertEqual(radai_novidades._peca(), "", "sem os arquivos a suíte abre do mesmo jeito")


if __name__ == "__main__":
    unittest.main(verbosity=2)
