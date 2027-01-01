"""Registro de quem instala e relato de erro: arquivo da estação, folha HTML, rotas e chamada do instalador. Nada é enviado."""
from datetime import datetime
import getpass
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))

import radai_languages as L
import radai_registro as R
import radai_registro_i18n as I

ANA = {"nome": "Ana <b>Souza</b>", "email": "ana@exemplo.com.br", "instituicao": 'Hospital "Exemplo"', "funcao": "fisico",
       "finalidade": "ensino", "cidade": "São Paulo", "pais": "Brasil"}
FALHA = {"desfecho": "failed", "categoria": "memory", "erros": ["RuntimeError", "MemoryError"], "assinatura": "197832accf",
         "tarefas": ["total_v3"], "estruturas": ["optic_nerve_left"],
         "maquina": {"windows": "Windows 11 (26200)", "python": "3.10", "memoria_gb": "16-31", "disco_gb": "64plus",
                     "placa": "nvidia", "placa_gb": "8-15", "pacote": "10.0", "neuro": "unknown"}}
JA_ENVIOU = "Você já enviou este registro. A correção precisa ser enviada de novo."


class Folha(HTMLParser):
    """O que o navegador veria: marcas, formulários, campos, o que já está escrito na caixa e texto."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.marcas, self.formularios, self.campos, self.texto, self.escrito, self.caixa = [], [], {}, "", "", False
        self.feed(html)

    def handle_starttag(self, marca, atributos):
        a = dict(atributos)
        self.marcas.append((marca, a))
        self.caixa = marca == "textarea"
        if marca == "form":
            self.formularios.append(a)
        if marca in ("input", "textarea", "select") and len(self.formularios) == 1:
            self.campos[a["name"]] = a.get("value")

    def handle_endtag(self, marca):
        self.caixa = False

    def handle_data(self, texto):
        if self.caixa:
            self.escrito += texto[texto.startswith("\n"):]
        self.texto += texto + "\n"


class Base(unittest.TestCase):
    envio = True

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.pasta = Path(t.name) / "registro"
        for p in (patch.dict(os.environ, {"RADAI_REGISTRO_DIR": str(self.pasta), "RADAI_CONFIG": t.name + "/t.config"}),
                  patch("radai_original.alterada", side_effect=lambda: self.alterada),
                  patch("radai_archive.em_pasta_sincronizada", side_effect=lambda p: (self.nuvem, "")),
                  patch.object(R, "ENVIO_NO_AR", self.envio)):
            p.start()
            self.addCleanup(p.stop)
        self.alterada = self.nuvem = False


class ArquivoDaEstacao(Base):
    def test_grava_o_contrato_e_nada_que_identifique_o_computador(self):
        r = R.registrar(ANA, termos="sem-finalidade-medica/1 abc", idioma="pt-BR", versao="10.2")
        self.assertEqual(json.loads((self.pasta / "instalacao.json").read_text(encoding="utf-8")), r)
        self.assertEqual(set(r), {"formato", "tipo", "id", "criado_em", "versao", "dados", "enviado_em"})
        self.assertEqual((r["formato"], r["tipo"], r["versao"], r["enviado_em"]), ("local-suite/registro/1", "instalacao", "10.2", None))
        self.assertEqual(uuid.UUID(r["id"]).version, 4)
        self.assertIsNotNone(datetime.fromisoformat(r["criado_em"]).utcoffset())
        self.assertEqual(set(r["dados"]), set(ANA) | {"termos_instalador", "instalador_sha256", "maquina"})
        self.assertEqual(set(r["dados"]["maquina"]), {"windows", "cpu", "ram_gb", "placa", "disco_livre_gb", "idioma"})
        texto = json.dumps(r["dados"]["maquina"]).lower()
        for pessoal in (socket.gethostname(), getpass.getuser(), "%012x" % uuid.getnode(), str(self.pasta)):
            self.assertNotIn(pessoal.lower(), texto)
        self.assertEqual([p.name for p in self.pasta.iterdir()], ["instalacao.json"])

    def test_corrigir_so_troca_quem_instalou(self):
        r = R.registrar(ANA, termos="sem-finalidade-medica/1 abc", idioma="pt-BR", versao="10.2")
        self.assertEqual(R.corrigir(ANA), r)
        for enviado in (False, True):
            if enviado:
                R.marcar_enviado()
            antes = R.ler()
            novo = R.corrigir(dict(ANA, email="ana%d@novo.com.br" % enviado))
            self.assertEqual({k for k in novo["dados"] if novo["dados"][k] != r["dados"].get(k)}, {"email", "corrigido_em"})
            self.assertEqual({k: novo[k] for k in ("formato", "tipo", "id", "criado_em", "versao")},
                             {k: r[k] for k in ("formato", "tipo", "id", "criado_em", "versao")})
            self.assertEqual((R.ler(), bool(R.pendente()), novo.get("enviado_antes_em")), (novo, True, antes["enviado_em"]))
        with self.assertRaises(ValueError):
            R.corrigir(dict(ANA, email="ana"))

    def test_exige_nome_email_e_instituicao(self):
        for falta in (dict(ANA, nome=" "), dict(ANA, email="ana"), dict(ANA, email=""), dict(ANA, instituicao="\n")):
            with self.assertRaises(ValueError):
                R.registrar(falta)
        self.assertFalse(self.pasta.exists())
        d, faltam = R.identificacao(dict(ANA, nome="x" * 500, funcao="<script>", cidade="São\x00\nPaulo"))
        self.assertEqual((len(d["nome"]), d["funcao"], d["cidade"], faltam), (120, "", "São Paulo", []))

    def test_a_pasta_que_vai_para_a_nuvem_nao_recebe_o_registro(self):
        self.nuvem = True
        with self.assertRaises(OSError):
            R.registrar(ANA)
        self.assertFalse(self.pasta.exists())

    def test_pendente_ate_a_pessoa_confirmar_o_envio(self):
        self.assertEqual((R.quem_instalou(), R.pendente()), ({}, "falta"))
        r = R.registrar(ANA)
        self.assertEqual(R.quem_instalou(), {"nome": ANA["nome"], "instituicao": ANA["instituicao"], "criado_em": r["criado_em"]})
        self.assertEqual(R.pendente(), "enviar")
        self.alterada = True
        self.assertFalse(R.pendente())
        self.alterada = False
        self.assertTrue(R.marcar_enviado())
        self.assertFalse(R.pendente())
        self.assertEqual(R.ler()["id"], r["id"])
        (self.pasta / "instalacao.json").write_text('{"formato": "outro"}', encoding="utf-8")
        self.assertEqual((R.ler(), R.pendente(), R.marcar_enviado()), ({}, "falta", False))


class FolhaParaEnviar(Base):
    def registros(self):
        pacote = R.registrar(dict(ANA, destino_instituicao="Clínica & Cia", destino_cidade="Belém"), str(self.pasta / "p.json"), "pacote", "sem-finalidade-medica/1")
        ana = R.registrar(ANA, termos="sem-finalidade-medica/1")
        ana = dict(ana, enviado_antes_em=ana["criado_em"], dados=dict(ana["dados"], termos="3.15 · 2026-12-30 18:22 · abc", corrigido_em=ana["criado_em"]))
        return [("instalacao", ana), ("pacote", pacote), ("relato", R.envelope("relato", FALHA))]

    def test_formulario_comum_sem_programa_e_sem_nada_de_fora(self):
        for tipo, r in self.registros():
            with self.subTest(tipo=tipo):
                html = R.folha(tipo, r["dados"], r)
                f = Folha(html)
                self.assertFalse({m for m, _a in f.marcas} & {"script", "link", "img", "iframe", "object", "embed", "base", "b"})
                self.assertFalse([a for _m, a in f.marcas if any(k == "src" or k.startswith("on") for k in a)])
                self.assertEqual(re.findall(r"https?://[^\s\"']+", html.replace(R.ENDERECO, "")), [])
                self.assertEqual(len(f.formularios), 1)
                self.assertEqual((f.formularios[0]["method"], f.formularios[0]["action"]),
                                 ("post", "https://drhenriquebraga.com.br/local-suite/registro/"))
                regra = next(a["content"] for m, a in f.marcas if a.get("http-equiv") == "Content-Security-Policy")
                self.assertIn("default-src 'none'", regra)
                self.assertIn("form-action https://drhenriquebraga.com.br/local-suite/registro/", regra)

    def test_a_folha_mostra_tudo_o_que_vai_no_formulario(self):
        for tipo, r in self.registros():
            f = Folha(R.folha(tipo, r["dados"], r, idioma="pt-BR"))
            esperados = {"formato", "tipo", "id", "criado_em", "versao", "dados", "idioma", "site"} | ({"texto"} if tipo == "relato" else set())
            self.assertEqual(set(f.campos), esperados)
            self.assertEqual({k: f.campos[k] for k in ("formato", "tipo", "id", "criado_em", "versao", "site")},
                             {**{k: r[k] for k in ("formato", "tipo", "id", "criado_em", "versao")}, "site": ""})
            dados = json.loads(f.campos["dados"])
            self.assertEqual(dados, r["dados"])
            self.assertLess(len(f.campos["dados"].encode()), 16384)
            for grupo in (dados, dados.get("maquina"), dados.get("destino") or {}):
                for chave, valor in grupo.items():
                    if isinstance(valor, dict) or valor in ("", "unknown", 0):
                        continue
                    visto = {"funcao": R.FUNCOES, "finalidade": R.FINALIDADES, "desfecho": R.DESFECHOS, "placa": R.MARCAS,
                             "categoria": R.CATEGORIAS, "memoria_gb": R.FAIXAS, "disco_gb": R.FAIXAS, "placa_gb": R.FAIXAS
                             }.get(chave, {}).get(valor if not isinstance(valor, list) else "", valor)
                    if chave == "corrigido_em":
                        visto = valor[:16].replace("T", " ")
                    for parte in visto if isinstance(visto, list) else [str(visto).replace("-", "–") if chave.endswith("_gb") else str(visto)]:
                        self.assertIn(parte, f.texto, (tipo, chave))

    def test_doze_linguas(self):
        vistas = set()
        for linha in I.FRASES:
            self.assertEqual(len(linha), 12, linha[0])
            self.assertTrue(all(t.strip() and t.count("%s") == linha[0].count("%s") for t in linha), linha[0])
        original = R._tradutor
        def anota(idioma):
            t = original(idioma)
            return lambda frase: vistas.add(frase) or t(frase)
        with patch.object(R, "_tradutor", anota):
            for tipo, r in self.registros():
                for cod, _s, _n, rtl in L.IDIOMAS:
                    html = R.folha(tipo, r["dados"], r, idioma=cod)
                    self.assertIn('<html lang="%s" dir="%s">' % (cod, "rtl" if rtl else "ltr"), html)
                    R._formulario(ANA, "Preencha nome, e-mail e instituição.", cod, True)
                with patch.object(R, "ENVIO_NO_AR", False):
                    R.folha(tipo, r["dados"], r, idioma="en", local=True)
                    R._formulario(ANA, "", "en", True)
                for chave, rotulos in (("categoria", R.CATEGORIAS), ("desfecho", R.DESFECHOS)):
                    for valor in rotulos if tipo == "relato" else ():
                        R.folha(tipo, dict(r["dados"], **{chave: valor}), idioma="en")
            self.alterada = True
            for tipo, r in self.registros():
                R.folha(tipo, r["dados"], r, idioma="en")
        vistas -= {"Windows", "Python"}
        self.assertGreater(len(vistas), 50)
        self.assertEqual([f for f in sorted(vistas) if L.normalizar(f) not in L.FRASES["en"]], [])
        self.assertNotIn("—", "".join(sum(I.FRASES, ())))

    def test_a_copia_alterada_nao_oferece_envio(self):
        self.alterada = True
        for tipo, r in self.registros():
            html = R.folha(tipo, r["dados"], r, idioma="pt-BR")
            self.assertEqual(Folha(html).formularios, [])
            self.assertIn("Esta cópia foi modificada.", html)
            self.assertNotIn("drhenriquebraga", html.split("</head>")[1])


class Rotas(Base):
    def setUp(self):
        super().setUp()
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        lingua = patch("radai_languages.padrao_efetivo", return_value="pt-BR")
        lingua.start()
        self.addCleanup(lingua.stop)
        app = FastAPI()
        R.montar(app)
        self.c = TestClient(app)

    def post(self, dados, **cabecalhos):
        return self.c.post("/registro", data=dados, headers=cabecalhos, follow_redirects=False)

    def test_preencher_conferir_salvar_e_confirmar(self):
        self.assertIn('name="instituicao"', self.c.get("/registro").text)
        falta = self.post(dict(ANA, email="ana"))
        self.assertEqual(falta.status_code, 422)
        self.assertIn('role="alert"', falta.text)
        self.assertIn("São Paulo", falta.text)
        self.assertNotIn("<b>Souza", falta.text)
        self.assertEqual(self.post(ANA).status_code, 303)
        r = R.ler()
        tela = self.c.get("/registro")
        self.assertEqual(tela.headers["cache-control"], "no-store")
        self.assertIn(r["id"], tela.text)
        self.assertIn('target="_blank"', tela.text)
        arquivo = self.c.get("/registro?arquivo=1")
        self.assertEqual(arquivo.headers["content-disposition"], 'attachment; filename="registro-local-suite.html"')
        self.assertFalse(arquivo.headers["content-type"].startswith("text/html"))
        self.assertEqual(Folha(arquivo.text).campos["id"], r["id"])
        self.assertTrue(R.pendente())
        self.assertEqual(self.post({"acao": "enviado"}).status_code, 303)
        self.assertFalse(R.pendente())
        self.assertIn('role="status"', self.c.get("/registro").text)
        self.assertNotIn(JA_ENVIOU, self.c.get("/registro").text)
        corrigir = self.c.get("/registro?corrigir=1").text
        self.assertIn('value="ana@exemplo.com.br"', corrigir)
        self.assertIn(JA_ENVIOU, corrigir)
        self.assertIn(JA_ENVIOU, self.post(dict(ANA, email="ana")).text)
        self.post(ANA)
        self.assertFalse(R.pendente())
        self.post(dict(ANA, nome="Ana Souza"))
        self.assertEqual((R.ler()["id"], R.ler()["dados"]["nome"], bool(R.pendente())), (r["id"], "Ana Souza", True))
        for endereco in ("/registro", "/registro?arquivo=1", "/registro?corrigir=1"):
            self.assertIn(JA_ENVIOU, self.c.get(endereco).text, endereco)
        self.post({"acao": "enviado"})
        self.assertNotIn(JA_ENVIOU, self.c.get("/registro").text)

    def test_a_folha_acompanha_os_termos_aceitos_no_app_ate_ser_enviada(self):
        import radai_consent as C
        import radai_termos_catalogo as catalogo
        def aceita():
            return C.registrar_aceite("Ana", [p[0] for p in C.PONTOS], catalogo.catalogo()[0], True, catalogo.grupos_opcionais())
        def linhas():
            return dict(re.findall(r"<dt>([^<]+)</dt><dd><bdi><span translate=\"no\">([^<]*)<", self.c.get("/registro").text))
        with tempfile.TemporaryDirectory() as t, patch("radai_archive.raiz", return_value=Path(t)):
            R.registrar(ANA, termos="sem-finalidade-medica/1 abc")
            self.assertEqual((linhas().get("Termos aceitos"), linhas()["Condições aceitas no instalador"]), (None, "sem-finalidade-medica/1 abc"))
            aceita()
            a = C.aceite()
            esperado = "%s · %s · %s" % (C.VERSAO_DOCS, a["quando"][:16], C.impressao_dos_documentos())
            self.assertEqual((linhas()["Termos aceitos"], linhas()["Condições aceitas no instalador"]), (esperado, "sem-finalidade-medica/1 abc"))
            self.assertIn(esperado, Folha(self.c.get("/registro?arquivo=1").text).campos["dados"])
            self.post({"acao": "enviado"})
            self.assertEqual(R.ler()["dados"]["termos"], esperado)
            with patch.object(C, "VERSAO_DOCS", "99.9"):
                aceita()
                self.assertEqual(linhas()["Termos aceitos"], esperado)
                self.post(dict(ANA, nome="Ana Souza"))
                self.assertEqual(linhas()["Termos aceitos"], esperado)

    def test_outro_site_nao_grava(self):
        for cab in ({"Origin": "https://outro.invalid"}, {"Sec-Fetch-Site": "cross-site"}, {"Host": "outro.invalid"}):
            self.assertEqual(self.post(ANA, **cab).status_code, 403, cab)
        self.assertEqual(R.ler(), {})

    def test_relato_da_serie_e_relato_geral(self):
        cartao = {"id": "c1", "uid": "1.2.3.4", "estado": "falhou", "rotulo": "NOME DO PACIENTE", "pasta": "C:/privada",
                  "relato": {k: v for k, v in FALHA.items() if k != "maquina"}}
        antigo = {"id": "c2", "uid": "1.2.3.5", "estado": "parcial", "mensagem": "MemoryError C:/privada", "faltou": ["OpticNrv_L_ai"]}
        with patch("radai_queue_state.cards", return_value=[cartao, antigo]), \
             patch("radai_failure_report.measures", return_value=FALHA["maquina"]):
            for de, desfecho, estruturas in (("c1", "failed", ["optic_nerve_left"]), ("1.2.3.4", "failed", ["optic_nerve_left"]),
                                             ("c2", "partial", ["optic_nerve_left"]), ("", None, None), ("nao-existe", None, None)):
                html = self.c.get("/relato", params={"de": de}).text
                dados = json.loads(Folha(html).campos["dados"])
                self.assertEqual((dados.get("desfecho"), dados.get("estruturas")), (desfecho, estruturas), de)
                for privado in ("PACIENTE", "privada", "1.2.3.4\"", "1.2.3.5"):
                    self.assertNotIn(privado, json.dumps(dados))
            html = self.c.get("/relato", params={"de": '"><script>x</script>'}).text
            self.assertNotIn("<script>x", html)
        self.assertFalse(self.pasta.exists())

    def test_o_relato_salvo_e_o_que_esta_na_tela(self):
        texto = 'Protocolo de próstata, <b>2ª série</b>.\n\n"Parou" no fim & não voltou.'
        with patch("radai_queue_state.cards", return_value=[{"id": "c1", "estado": "falhou", "relato": {k: v for k, v in FALHA.items() if k != "maquina"}}]), \
             patch("radai_failure_report.measures", return_value=FALHA["maquina"]):
            tela = self.c.get("/relato?de=c1")
        f = Folha(tela.text)
        salvar = next(a for m, a in f.marcas if m == "button" and a.get("formaction"))
        self.assertEqual((salvar["form"], salvar["formaction"], salvar["formtarget"]), (f.formularios[0]["id"], "/relato", "_self"))
        self.assertNotIn("noreferrer", f.formularios[0]["rel"])
        self.assertIn(("meta", {"name": "referrer", "content": "same-origin"}), f.marcas)
        for escrito in ("", texto, "\n começa em branco", "ক" * 2000):
            campos = dict(f.campos, texto=escrito.replace("\n", "\r\n"))
            arquivo = self.c.post("/relato", data=campos)
            self.assertEqual(arquivo.headers["content-disposition"], 'attachment; filename="relato-local-suite.html"')
            self.assertFalse(arquivo.headers["content-type"].startswith("text/html"))
            salvo = Folha(arquivo.text)
            self.assertEqual({k: v for k, v in salvo.campos.items() if k != "texto"}, {k: v for k, v in f.campos.items() if k != "texto"})
            self.assertEqual(salvo.escrito.replace("\r\n", "\n"), escrito)
            self.assertNotIn("<b>", arquivo.text)
        for troca in ({"id": "<b>"}, {"dados": "{"}, {"dados": "1"}, {"tipo": "instalacao"}, {"formato": "x"}, {"criado_em": None}):
            quebrado = {k: v for k, v in dict(campos, **troca).items() if v is not None}
            self.assertEqual(self.c.post("/relato", data=quebrado).status_code, 400, troca)
        for cab in ({"Origin": "https://outro.invalid"}, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(self.c.post("/relato", data=campos, headers=cab).status_code, 403, cab)


class EnvioForaDoAr(Base):
    """Enquanto a página de recebimento não existe: guarda, mostra e salva, sem botão Enviar nem endereço de destino."""

    envio = False

    def setUp(self):
        super().setUp()
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        for p in (patch("radai_languages.padrao_efetivo", return_value="pt-BR"), patch("radai_queue_state.cards", return_value=[]),
                  patch("radai_failure_report.measures", return_value=FALHA["maquina"])):
            p.start()
            self.addCleanup(p.stop)
        app = FastAPI()
        R.montar(app)
        self.c = TestClient(app)

    def sem_envio(self, html):
        f = Folha(html)
        self.assertNotIn("drhenriquebraga", html)
        self.assertIn("form-action 'none'" if "http-equiv" in html else "", html)
        self.assertNotIn("Enviar", f.texto)
        self.assertNotIn("Já enviei", f.texto)
        self.assertIn("ainda não está disponível nesta versão", f.texto)
        return f

    def test_sai_desligado_de_fabrica(self):
        texto = (RAIZ / "app/radai_registro.py").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^ENVIO_NO_AR = (\w+)$", texto, re.M), ["False"])

    def test_o_registro_se_guarda_se_mostra_e_se_salva(self):
        self.assertEqual(R.pendente(), "falta")
        self.assertIn("Nada é enviado.", self.c.get("/registro").text)
        self.assertEqual(self.c.post("/registro", data=ANA, follow_redirects=False).status_code, 303)
        r = R.ler()
        self.assertEqual((r["dados"]["nome"], r["enviado_em"], R.pendente()), (ANA["nome"], None, ""))
        tela = self.c.get("/registro").text
        self.assertEqual(self.sem_envio(tela).formularios, [])
        self.assertIn('href="/registro?arquivo=1"', tela)
        self.assertIn('href="/registro?corrigir=1"', tela)
        arquivo = self.c.get("/registro?arquivo=1")
        self.assertEqual(arquivo.headers["content-disposition"], 'attachment; filename="registro-local-suite.html"')
        self.assertEqual(self.sem_envio(arquivo.text).formularios, [])
        self.assertIn(r["id"], arquivo.text)

    def test_o_relato_se_le_e_se_salva_com_o_texto_escrito(self):
        f = self.sem_envio(self.c.get("/relato").text)
        self.assertEqual([(a["method"], a["action"]) for a in f.formularios], [("post", "/relato")])
        arquivo = self.c.post("/relato", data=dict(f.campos, texto="Parou no fim."))
        self.assertEqual(arquivo.headers["content-disposition"], 'attachment; filename="relato-local-suite.html"')
        salvo = self.sem_envio(arquivo.text)
        self.assertEqual((salvo.formularios, salvo.escrito), ([], "Parou no fim."))
        self.assertIn(f.campos["id"], arquivo.text)


class ChamadaDoInstalador(Base):
    def roda(self, *args):

        return subprocess.run([sys.executable, "-I", "-B", str(RAIZ / "app/radai_registro.py"), *map(str, args)],
                              capture_output=True, text=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def test_grava_o_registro_e_a_folha_por_arquivo(self):
        self.pasta.mkdir()
        pedido, registro, folha = (self.pasta / n for n in ("pedido.json", "pacote.json", "folha.html"))
        pedido.write_text(json.dumps({"campos": dict(ANA, destino_instituicao="Clínica", destino_cidade="Belém"), "tipo": "pacote",
                                      "termos": "sem-finalidade-medica/1", "idioma": "es", "versao": "10.2"}), encoding="utf-8-sig")
        p = self.roda("gravar", pedido, registro, folha)
        self.assertEqual(p.returncode, 3, p.stderr)
        r = R.ler(registro)
        self.assertEqual((r["tipo"], r["versao"], r["dados"]["destino"]), ("pacote", "10.2", {"instituicao": "Clínica", "cidade": "Belém"}))
        self.assertEqual((r["dados"].get("termos"), r["dados"]["termos_instalador"]), (None, "sem-finalidade-medica/1"))
        self.assertFalse(folha.exists())
        self.assertEqual(R.main(["folha", str(registro), str(folha)]), 0)
        html = folha.read_text(encoding="utf-8")
        self.assertIn('<html lang="es"', html)
        self.assertEqual(Folha(html).campos["id"], r["id"])
        folha.unlink()
        R.marcar_enviado(str(registro))
        self.assertEqual(R.main(["folha", str(registro), str(folha)]), 3)
        self.assertFalse(folha.exists())
        self.assertNotIn("ana@exemplo", p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
