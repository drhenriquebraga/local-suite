"""O pacote de novidades: gerado com a página inteira, buscado só quando deve e recusado quando não confere."""
import base64
import copy
import datetime
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from PIL import Image

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "build")]
import novidades_pacote as gerador
import preparar_espelho
import radai_languages
import radai_version as V

LINGUAS = [i[0] for i in radai_languages.IDIOMAS]
VERSAO = "10.2"


def imagem(formato="WEBP", medida=(640, 400), modo="RGB", **opcoes):
    saida = io.BytesIO()
    Image.effect_noise(medida, 18).convert(modo).save(saida, formato, **opcoes)
    return saida.getvalue()


WEBP = imagem(quality=5, method=0)


def esticada(tamanho):
    """A mesma imagem, num arquivo com o tamanho pedido."""
    return WEBP[:4] + (tamanho - 8).to_bytes(4, "little") + WEBP[8:] + bytes(tamanho - len(WEBP))


def em_linguas(texto):
    return {lingua: "%s (%s)" % (texto, lingua) for lingua in LINGUAS}


def pagina():
    return {"versao": VERSAO, "data": "2026-12-31", "itens": [
        {"id": "10.2-loja", "clinico": True, "imagem": "10.2-loja.webp", "onde": "/lote",
         "titulo": em_linguas("Loja prostática"), "texto": em_linguas("A loja sai com a drenagem."),
         "alt": em_linguas("Corte axial da pelve")},
        {"id": "10.2-aviso", "clinico": False, "titulo": em_linguas("Aviso de versão"),
         "texto": em_linguas("O aviso volta a aparecer ao abrir.")}]}


class Dados:
    """Uma pasta de dados de mentira, com a página e as imagens que o gerador lê."""
    def __init__(self, teste, versao=None, imagens=None):
        pasta = tempfile.TemporaryDirectory()
        teste.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        (self.pasta / "novidades").mkdir()
        for nome, conteudo in (imagens or {"10.2-loja.webp": WEBP}).items():
            (self.pasta / "novidades" / nome).write_bytes(conteudo)
        self.gravar(versao or pagina())

    def gravar(self, versao):
        antiga = dict(pagina(), versao="10.1.2")
        (self.pasta / "novidades.json").write_text(json.dumps(
            {"esquema": "local-suite-novidades/1", "versoes": [versao, antiga]}, ensure_ascii=False), encoding="utf-8")


class Casa:
    """Servidor de mentira em 127.0.0.1. Cada caminho tem a sua resposta, e todo pedido fica anotado."""
    def __init__(self, teste):
        self.pedidos, self.respostas, self.enviados, casa = [], {}, 0, self

        class Porta(BaseHTTPRequestHandler):
            def do_GET(self):
                casa.pedidos.append(self.path)
                try:
                    casa.respostas[self.path](self)
                except KeyError:
                    self.send_error(404)
                except OSError:
                    pass

            def log_message(self, *a):
                pass

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Porta)
        self.servidor.daemon_threads = True
        self.url = "http://127.0.0.1:%d/atualizacoes" % self.servidor.server_port
        threading.Thread(target=self.servidor.serve_forever, args=(.02,), daemon=True).start()
        teste.addCleanup(self.servidor.server_close)
        teste.addCleanup(self.servidor.shutdown)

    def servir(self, caminho, corpo, declarado=None):
        def responder(porta):
            porta.send_response(200)
            if declarado is not False:
                porta.send_header("Content-Length", str(declarado or len(corpo)))
            porta.end_headers()
            for i in range(0, len(corpo), 65536):
                porta.wfile.write(corpo[i:i + 65536])
                self.enviados = i
        self.respostas[caminho] = responder

    def desviar(self, caminho, destino):
        def responder(porta):
            porta.send_response(302)
            porta.send_header("Location", destino)
            porta.end_headers()
        self.respostas[caminho] = responder

    def pingar(self, caminho, corpo):
        def responder(porta):
            porta.send_response(200)
            porta.send_header("Content-Length", str(len(corpo)))
            porta.end_headers()
            for byte in corpo[:100]:
                porta.wfile.write(bytes([byte]))
                time.sleep(.05)
        self.respostas[caminho] = responder


CAMINHO = "/atualizacoes/v%s/%s" % (VERSAO, V.NOME_DO_PACOTE)


class Base(unittest.TestCase):
    def setUp(self):
        self.casa = Casa(self)
        consulta, pacote = dict(V._CONSULTA), V._PACOTE

        def devolver():
            V._CONSULTA.clear()
            V._CONSULTA.update(consulta)
            V._PACOTE = pacote
        self.addCleanup(devolver)
        V._PACOTE = ("", None)
        for alvo in (patch.object(V, "ESPELHO", self.casa.url),
                     patch.object(V, "envio_externo_permitido", return_value=True)):
            alvo.start()
            self.addCleanup(alvo.stop)
        self.bom = gerador.montar(VERSAO, Dados(self).pasta)

    def anunciar(self, corpo, **trocas):
        return dict({"size": len(corpo), "sha256": hashlib.sha256(corpo).hexdigest()}, **trocas)

    def buscar(self, anuncio, estado="nova", versao=VERSAO):
        """O que a consulta faz ao terminar: anota a resposta e vai ao pacote que ela anuncia."""
        r = {"estado": estado, "versao": versao, "pacotes": V._pacotes_do_espelho({"news": anuncio}, versao)}
        V._CONSULTA.update(r, quando=datetime.datetime.now())
        V._buscar_pacote(r)
        return V.pacote_de_novidades()


class Busca(Base):
    def test_o_pacote_certo_vira_a_pagina_da_versao(self):
        self.casa.servir(CAMINHO, self.bom)
        p = self.buscar(self.anunciar(self.bom))
        self.assertEqual((p["versao"], p["data"], [i["id"] for i in p["itens"]]),
                         (VERSAO, "2026-12-31", ["10.2-loja", "10.2-aviso"]))
        loja, aviso = p["itens"]
        original = pagina()["itens"][0]
        for campo in ("titulo", "texto", "alt"):
            self.assertEqual(loja[campo], original[campo])
        prefixo, dados = loja["imagem"].split(",")
        self.assertEqual((prefixo, base64.b64decode(dados)), ("data:image/webp;base64", WEBP))
        self.assertEqual(set(aviso), {"id", "clinico", "titulo", "texto"})
        self.assertNotIn("onde", loja, "a tela do item pode não existir na versão instalada")
        json.dumps(p).encode("utf-8")

    def test_so_busca_com_versao_nova_e_conexao_autorizada_e_uma_vez(self):
        self.casa.servir(CAMINHO, self.bom)
        anuncio = self.anunciar(self.bom)
        for estado in ("atual", "erro", "nunca", "sem_endereco"):
            self.assertIsNone(self.buscar(anuncio, estado=estado), estado)
        self.assertIsNone(self.buscar(None))
        with patch.object(V, "envio_externo_permitido", return_value=False):
            self.assertIsNone(self.buscar(anuncio))
        self.assertEqual(self.casa.pedidos, [])
        self.assertTrue(self.buscar(anuncio))
        self.assertTrue(self.buscar(anuncio))
        self.assertEqual(self.casa.pedidos, [CAMINHO], "o pacote que já está na memória não se baixa de novo")
        V._CONSULTA.update(estado="atual")
        self.assertIsNone(V.pacote_de_novidades(), "depois de atualizar não há versão nova para mostrar")

    def test_a_falha_nao_apaga_a_versao_nova_nem_aparece_na_tela(self):
        self.assertIsNone(self.buscar(self.anunciar(self.bom)))
        self.assertEqual(self.casa.pedidos, [CAMINHO])
        with patch.object(V, "_entrega_txt", return_value="10.1.2"):
            tela = V.para_a_tela()
        self.assertTrue(tela["nova"])
        self.assertFalse(tela["erro"])
        self.casa.servir(CAMINHO, self.bom)
        self.assertTrue(self.buscar(self.anunciar(self.bom)), "a consulta seguinte tenta de novo")

    def test_enquanto_vem_diz_que_esta_buscando_e_desiste_no_prazo(self):
        solta = threading.Event()
        self.addCleanup(solta.set)
        self.casa.respostas[CAMINHO] = lambda porta: solta.wait(10)
        r = {"estado": "nova", "versao": VERSAO, "pacotes": V._pacotes_do_espelho({"news": self.anunciar(self.bom)}, VERSAO)}
        V._CONSULTA.update(r, quando=datetime.datetime.now())
        self.assertEqual(V.pacote_de_novidades(), {"buscando": True}, "a janela sabe esperar desde o fim da consulta")
        busca = threading.Thread(target=V._buscar_pacote, args=(r,), daemon=True)
        busca.start()
        self.assertEqual(V.pacote_de_novidades(), {"buscando": True})
        V._CONSULTA["quando"] -= datetime.timedelta(seconds=V.PRAZO_DO_PACOTE_S)
        self.assertIsNone(V.pacote_de_novidades(), "o prazo vale mesmo com o servidor calado")
        solta.set()
        busca.join(10)
        self.assertFalse(busca.is_alive())

    def test_a_segunda_fonte_vale_quando_a_primeira_falha(self):
        outra = Casa(self)
        outra.servir("/release/" + V.NOME_DO_PACOTE, self.bom)
        release = {"assets": [{"name": V.NOME_DO_PACOTE, "size": len(self.bom),
                               "digest": "sha256:" + hashlib.sha256(self.bom).hexdigest(),
                               "browser_download_url": outra.url.replace("atualizacoes", "release/") + V.NOME_DO_PACOTE}]}
        github = {"estado": "nova", "versao": VERSAO, "pacotes": V._pacotes_da_release(release)}
        espelho = {"versao": VERSAO, "pacotes": V._pacotes_do_espelho({"news": self.anunciar(self.bom)}, VERSAO)}
        atrasado = dict(github)
        V._juntar_pacotes(atrasado, dict(espelho, versao="10.1.2"))
        self.assertEqual(len(atrasado["pacotes"]), 1, "o espelho de outra versão não empresta o pacote dele")
        V._juntar_pacotes(github, espelho)
        V._CONSULTA.update(github, quando=datetime.datetime.now())
        with patch.object(V, "_distribuicao_oficial", side_effect=lambda url: url.startswith(outra.url[:-len("atualizacoes")])):
            V._buscar_pacote(github)
        self.assertEqual((len(self.casa.pedidos), len(outra.pedidos)), (1, 1))
        self.assertEqual(V.pacote_de_novidades()["versao"], VERSAO)

    def test_a_consulta_de_verdade_termina_com_o_pacote(self):
        self.casa.servir(CAMINHO, self.bom)
        achada = {"estado": "nova", "versao": VERSAO, "erro": "", "instalador": {},
                  "pacotes": V._pacotes_do_espelho({"news": self.anunciar(self.bom)}, VERSAO)}
        with patch.object(V, "consultar", return_value=achada):
            V.iniciar_consulta(V.URL_VERSOES).join(20)
        self.assertFalse(V.ultima_consulta()["consultando"])
        self.assertEqual(V.pacote_de_novidades()["versao"], VERSAO)


class AtaquesNaEntrega(Base):
    def recusar(self, anuncio, pedidos=1):
        antes = len(self.casa.pedidos)
        inicio = time.monotonic()
        self.assertIsNone(self.buscar(anuncio))
        self.assertEqual(len(self.casa.pedidos) - antes, pedidos)
        return time.monotonic() - inicio

    def test_arquivo_de_outro_tamanho(self):
        anuncio, enorme = self.anunciar(self.bom), self.bom + bytes(60_000_000)
        for nome, corpo, declarado in (("maior", enorme, None), ("maior, sem dizer", enorme, False),
                                       ("menor", self.bom[:-1], None), ("menor do que diz", self.bom[:-1], len(self.bom))):
            with self.subTest(nome):
                self.casa.servir(CAMINHO, corpo, declarado)
                self.recusar(anuncio)
                self.assertLess(self.casa.enviados, 20_000_000, "passou do tamanho anunciado, a leitura para")
        self.casa.servir(CAMINHO, self.bom, False)
        self.assertTrue(self.buscar(anuncio), "sem Content-Length, o arquivo certo passa")

    def test_soma_errada(self):
        trocado = self.bom.replace("Loja".encode(), "Loje".encode(), 1)
        self.assertEqual(len(trocado), len(self.bom))
        self.casa.servir(CAMINHO, trocado)
        self.recusar(self.anunciar(self.bom))

    def test_anuncio_que_nao_presta_nem_vira_pedido(self):
        for troca in ({"size": 0}, {"size": -1}, {"size": V.TETO_DO_PACOTE_BYTES + 1}, {"size": "9"}, {"size": True},
                      {"size": None}, {"sha256": ""}, {"sha256": "g" * 64}, {"sha256": None}, {"sha256": ["a" * 64]}):
            with self.subTest(troca):
                self.recusar(self.anunciar(self.bom, **troca), pedidos=0)
        for anuncio in ("texto", ["lista"], 7):
            self.recusar(anuncio, pedidos=0)

    def test_redirecionamento_para_fora_nao_recebe_nem_o_pedido(self):
        fora = Casa(self)
        fora.servir(CAMINHO, self.bom)
        self.casa.desviar(CAMINHO, fora.url.replace("/atualizacoes", CAMINHO))
        self.recusar(self.anunciar(self.bom))
        self.assertEqual(fora.pedidos, [])

    def test_so_a_entrega_declarada_recebe_o_redirecionamento(self):
        github = "https://github.com/drhenriquebraga/local-suite/releases/download/v10.2/" + V.NOME_DO_PACOTE
        espelho = "https://drhenriquebraga.com.br/_distribuicao/v10.2/" + V.NOME_DO_PACOTE
        entrega = "https://release-assets.githubusercontent.com/"
        for origem, destino, vale in (
                (github, entrega + "github-production-release-asset/1?sig=x", True),
                (github, entrega.replace("https", "http") + "1", False),
                (github, "https://release-assets.githubusercontent.com.exemplo.invalid/1", False),
                (github, "https://release-assets.githubusercontent.com@exemplo.invalid/1", False),
                (github, "https://release-assets.githubusercontent.com:8443/1", False),
                (github, "https://raw.githubusercontent.com/alguem/x/main/p.json", False),
                (github, espelho, False),
                (espelho, espelho.replace("://", "://www."), True),
                (espelho, espelho.replace("https", "http"), False),
                (espelho, espelho.replace("v10.2", "v10.1"), False),
                (espelho, "https://exemplo.invalid/_distribuicao/v10.2/" + V.NOME_DO_PACOTE, False)):
            with self.subTest(destino, origem=origem[:24]):
                self.assertIs(bool(V._entrega_do_pacote(origem, destino)), vale)

    def test_so_se_baixa_da_distribuicao_da_suite(self):
        fora = Casa(self)
        fora.servir(CAMINHO, self.bom)
        anuncio = {"tamanho": len(self.bom), "sha256": hashlib.sha256(self.bom).hexdigest()}
        for url in (fora.url.replace("/atualizacoes", CAMINHO), "https://github.com/outro/local-suite/releases/download/v10.2/x",
                    "file:///C:/Windows/win.ini", "", None):
            with self.subTest(url), self.assertRaisesRegex(ValueError, "distribuição"):
                V._baixar_pacote(dict(anuncio, url=url), time.monotonic() + 5)
        self.assertEqual(fora.pedidos, [])

    def test_resposta_a_conta_gotas_acaba_no_prazo(self):
        self.casa.pingar(CAMINHO, self.bom)
        with patch.object(V, "PRAZO_DO_PACOTE_S", 1.0):
            self.assertLess(self.recusar(self.anunciar(self.bom)), 3)

    def test_servidor_calado_acaba_na_espera_do_silencio(self):
        self.casa.respostas[CAMINHO] = lambda porta: time.sleep(4)
        with patch.object(V, "SILENCIO_DO_PACOTE_S", .5):
            self.assertLess(self.recusar(self.anunciar(self.bom)), 3)


class AtaquesNoConteudo(Base):
    def recusar(self, corpo):
        self.casa.servir(CAMINHO, corpo)
        self.assertIsNone(self.buscar(self.anunciar(corpo)))

    def trocar(self, mexer):
        dados = json.loads(self.bom)
        mexer(dados, dados["itens"][0])
        return json.dumps(dados).encode("utf-8")

    def test_campos(self):
        def por(campo, valor, lingua="pt-BR"):
            return lambda d, i: i[campo].__setitem__(lingua, valor)
        casos = {
            "HTML no título": por("titulo", "Loja <img src=x onerror=alert(1)>"),
            "HTML na frase, em outra língua": por("texto", "</p><script>alert(1)</script>", "ko"),
            "HTML na descrição da imagem": por("alt", '"><svg onload=alert(1)>', "ar"),
            "direção invertida": por("titulo", "Loja \u202egpj.exe"),
            "quebra de linha": por("texto", "uma\nduas"),
            "meio caractere": por("texto", "loja \ud83d"),
            "título comprido": por("titulo", "L" * 61),
            "frase comprida": por("texto", "L" * 171, "de"),
            "título vazio": por("titulo", "  "),
            "título que não é texto": por("titulo", 7),
            "língua que falta": lambda d, i: i["texto"].pop("bn"),
            "versão trocada": lambda d, i: d.update(versao="10.9"),
            "versão que falta": lambda d, i: d.pop("versao"),
            "outro esquema": lambda d, i: d.update(esquema="local-suite-novidades-pacote/2"),
            "data que não existe": lambda d, i: d.update(data="2026-02-31"),
            "data com texto": lambda d, i: d.update(data="2026-12-31 <b>"),
            "sem itens": lambda d, i: d.update(itens=[]),
            "itens demais": lambda d, i: d.update(itens=[dict(copy.deepcopy(d["itens"][1]), id="x%d" % n) for n in range(V.ITENS_DA_PAGINA + 1)]),
            "id repetido": lambda d, i: d["itens"][1].update(id=i["id"]),
            "id com caminho": lambda d, i: i.update(id="../10.2-loja"),
            "clínico sem imagem": lambda d, i: i.pop("imagem"),
            "clínico que não é verdadeiro nem falso": lambda d, i: i.update(clinico="false"),
        }
        for nome, mexer in casos.items():
            with self.subTest(nome):
                self.recusar(self.trocar(mexer))
        self.assertTrue(V.pagina_do_pacote(self.trocar(lambda d, i: None), VERSAO), "sem ataque, a página passa")

    def test_o_que_a_imagem_precisa_ser(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)" width="640" height="400"/>'
        for nome, conteudo in {"PNG": imagem("PNG"), "GIF": imagem("GIF"), "SVG": svg, "HTML": b"<html>" + b" " * 40,
                               "WebP cortado": WEBP[:-9], "WebP com sobra": WEBP + b"<script>", "só a assinatura": b"RIFF\0\0\0\0WEBP",
                               "outra medida": imagem(medida=(400, 640)),
                               "medida enorme": WEBP[:26] + (16383).to_bytes(2, "little") * 2 + WEBP[30:],
                               "pesada": esticada(V.TETO_DA_IMAGEM_BYTES + 1)}.items():
            with self.subTest(nome):
                self.recusar(self.trocar(lambda d, i: i.update(imagem=base64.b64encode(conteudo).decode("ascii"))))
        certa = base64.b64encode(WEBP).decode("ascii")
        for nome, texto in {"endereço": "https://exemplo.invalid/x.webp", "aspas": '" onerror="alert(1)',
                            "aspas no meio da imagem certa": certa[:40] + '"> <' + certa[40:], "não é texto": {"url": "x"}}.items():
            with self.subTest(nome):
                self.recusar(self.trocar(lambda d, i: i.update(imagem=texto)))

    def test_as_tres_formas_de_webp(self):
        for nome, opcoes in {"com perda": {"quality": 30}, "sem perda": {"lossless": True}, "com transparência": {"modo": "RGBA"}}.items():
            with self.subTest(nome):
                self.assertEqual(V._medida_do_webp(imagem(medida=(64, 40), **opcoes)), (64, 40))

    def test_corpo_que_nao_e_a_pagina(self):
        for corpo in (b"<html>portal da rede</html>", b"[]", b"null", b'{"esquema":', b"\xff\xfe", b"[" * 100_000):
            with self.subTest(corpo[:12]):
                self.recusar(corpo)


class Gerador(unittest.TestCase):
    def test_refaz_os_mesmos_bytes_e_cabe(self):
        dados = Dados(self)
        corpo = gerador.montar(VERSAO, dados.pasta)
        self.assertEqual(corpo, gerador.montar(VERSAO, dados.pasta))

    def test_recusa_o_que_falta_e_o_que_passa(self):
        def item(mexer):
            p = pagina()
            mexer(p["itens"][0])
            return p
        for nome, versao, motivo in (
                ("imagem que não está na pasta", item(lambda i: i.update(imagem="outra.webp")), "falta a imagem outra.webp"),
                ("item clínico sem imagem", item(lambda i: i.pop("imagem")), "clínico sem imagem"),
                ("língua", item(lambda i: i["titulo"].pop("ko")), "titulo em ko falta"),
                ("descrição da imagem", item(lambda i: i.pop("alt")), "alt em de falta"),
                ("título comprido", item(lambda i: i["titulo"].update(fr="T" * 61)), "titulo em fr passa de 60"),
                ("frase comprida", item(lambda i: i["texto"].update(it="T" * 171)), "texto em it passa de 170"),
                ("versão sem página", dict(pagina(), versao="10.3"), "não tem a página da versão 10.2")):
            with self.subTest(nome), self.assertRaisesRegex(ValueError, motivo):
                gerador.montar(VERSAO, Dados(self, versao).pasta)
        for conteudo, motivo in ((imagem("PNG"), "WebP de 640 x 400"), (esticada(V.TETO_DA_IMAGEM_BYTES + 1), "passa de 46080 bytes")):
            with self.assertRaisesRegex(ValueError, motivo):
                gerador.montar(VERSAO, Dados(self, imagens={"10.2-loja.webp": conteudo}).pasta)
        with patch.object(V, "TETO_DO_PACOTE_BYTES", 500), self.assertRaisesRegex(ValueError, "aceita até 500"):
            gerador.montar(VERSAO, Dados(self).pasta)

    def espelho(self, destaques, versao=VERSAO):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        raiz = Path(pasta.name)
        (raiz / ("v" + versao)).mkdir()
        manifesto = {"schema": "local-suite-update/1", "version": versao, "size": 268435456, "sha256": "a" * 64,
                     "highlights": destaques}
        (raiz / "latest.json").write_text(json.dumps(manifesto, separators=(",", ":")) + "\n", encoding="ascii")
        return raiz, manifesto

    def test_anuncio_no_espelho(self):
        corpo = gerador.montar(VERSAO, Dados(self).pasta)
        raiz, antes = self.espelho(["ã" * 130] * 3)
        self.assertEqual(gerador.anunciar(raiz, VERSAO, corpo).read_bytes(), corpo)
        cru = (raiz / "latest.json").read_bytes()
        self.assertLess(len(cru), 4096, "três destaques no limite, todos com acento")
        self.assertEqual(json.loads(cru), dict(antes, news={"size": len(corpo), "sha256": hashlib.sha256(corpo).hexdigest()}))
        gerador.anunciar(raiz, VERSAO, corpo)
        self.assertEqual((raiz / "latest.json").read_bytes(), cru)

        class Resposta(io.BytesIO):
            def geturl(self):
                return V.ESPELHO_LATEST
        with patch("urllib.request.urlopen", return_value=Resposta(cru)), patch.object(V, "_entrega_txt", return_value="10.1.2"), \
                patch.object(V, "nome_do_instalador_latest", return_value=preparar_espelho.LATEST), \
                patch("radai_config.exigir_envio_externo"):
            r = V.consultar_espelho()
        self.assertEqual((r["estado"], r["versao"]), ("nova", VERSAO), r["erro"])
        self.assertEqual(r["pacotes"], [{"url": "%s/v%s/%s" % (V.ESPELHO, VERSAO, V.NOME_DO_PACOTE),
                                        "tamanho": len(corpo), "sha256": hashlib.sha256(corpo).hexdigest()}])

    def test_anuncio_que_os_apps_instalados_recusariam_nao_sai(self):
        corpo = gerador.montar(VERSAO, Dados(self).pasta)
        for destaques, versao, motivo in ((["\U0001f49a" * 130] * 3, VERSAO, "passaria de 4096"), ([], "10.1.2", "anuncia a 10.1.2")):
            raiz, antes = self.espelho(destaques, versao)
            (raiz / ("v" + VERSAO)).mkdir(exist_ok=True)
            with self.subTest(motivo), self.assertRaisesRegex(ValueError, motivo):
                gerador.anunciar(raiz, VERSAO, corpo)
            self.assertEqual(json.loads((raiz / "latest.json").read_bytes()), antes)
            self.assertFalse((raiz / ("v" + VERSAO) / V.NOME_DO_PACOTE).exists())

    def test_a_pagina_da_versao_que_esta_saindo_cabe_no_pacote(self):
        versoes = json.loads((RAIZ / "app/data/novidades.json").read_text(encoding="utf-8"))["versoes"]
        corpo = gerador.montar(versoes[0]["versao"])
        p = V.pagina_do_pacote(corpo, versoes[0]["versao"])
        self.assertEqual([i["id"] for i in p["itens"]], [i["id"] for i in versoes[0]["itens"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
