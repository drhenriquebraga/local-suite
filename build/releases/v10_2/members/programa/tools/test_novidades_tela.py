"""A janela das novidades no navegador: os três momentos, as setas, a imagem ampliada, o teclado, o árabe,
a vez entre guia, novidades e dica, e o que ela mostra quando o servidor não responde."""
import base64
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
import radai_consent
import radai_delivery
import radai_novidades
import radai_original
import radai_roteiro
import radai_version
from test_editor_cursor_ia_browser import _chromium

LINGUAS = ("pt-BR", "en", "es", "de", "fr", "it", "pl", "ja", "zh-CN", "ar", "ko", "bn")
JANELA = "#rv-aviso.vis"
FOCO = "document.activeElement.className||document.activeElement.id||document.activeElement.tagName"
NOVA = {"estado": "nova", "nova": True, "publicada": "9.4", "aqui": "9.3", "link": "https://example.invalid/setup.zip",
        "novidades": ["First change.", "Second change."], "novidades_pt": ["Primeira mudança.", "Segunda mudança."],
        "bytes_instalador": 43200512, "alterada": False}
SEM_VERSAO = {"estado": "atual", "nova": False, "publicada": "", "aqui": "9.3", "link": ""}


def frase(texto, tamanho=0):
    """O mesmo texto nas doze línguas, marcado com a língua e, se pedido, no tamanho exato."""
    return {l: ((texto + " " + l + " ") * 40)[:tamanho - 1].rstrip().ljust(tamanho - 1, ".") + "." if tamanho else texto + " " + l for l in LINGUAS}


def exemplo(pasta):
    """Quatro versões: a 9.4 ainda não está instalada, a 9.3 tem quatro itens, a 9.2 os textos no limite, a 9.1 um item sem imagem."""
    from PIL import Image
    (pasta / "novidades").mkdir()
    figura = io.BytesIO()
    Image.linear_gradient("L").resize((640, 400)).save(figura, "WEBP")

    def item(ident, clinico=True, onde="", limite=False):
        fora = {"id": ident, "clinico": clinico, "onde": onde, "titulo": frase("Título " + ident, 60 * limite),
                "texto": frase("Texto " + ident, 170 * limite)}
        if clinico:
            (pasta / "novidades" / (ident + ".webp")).write_bytes(figura.getvalue())
            fora.update(imagem=ident + ".webp", alt=frase("Figura " + ident))
        return fora
    versoes = [("9.4", "2026-12-31", [item("n1")]),
               ("9.3", "2026-12-28", [item("m0", False), item("m1", onde="/lote"), item("m2", onde="/nao-existe"), item("m3")]),
               ("9.2", "2026-11-02", [item("l%d" % n, n < 3, limite=True) for n in range(4)]),
               ("9.1", "2026-10-15", [item("k1", False)])]
    (pasta / "novidades.json").write_text(json.dumps({"esquema": radai_novidades.ESQUEMA, "versoes": [
        {"versao": v, "data": d, "itens": itens} for v, d, itens in versoes]}), encoding="utf8")
    return figura.getvalue()


def aplicativo(cfg):
    """O app com a tela inicial, as Configurações, o guia e as novidades. Não carrega o motor nem lê exame."""
    from fastapi import FastAPI
    from fastapi.responses import HTMLResponse
    import radai_janela
    import radai_languages
    import radai_menu
    import radai_panel
    import radai_router
    app = FastAPI()
    app.state.janela_do_app = False

    @app.post("/api/janela/registrar")
    def registrar():
        return {"ok": app.state.janela_do_app}
    for modulo in (radai_router, radai_languages, radai_janela):
        modulo.montar(app)
    for modulo in (radai_roteiro, radai_novidades):
        modulo.montar(app, cfg)
    for rota in ("/bridge/laudo", "/lote", "/vigia"):
        app.get(rota, response_class=HTMLResponse)(lambda r=rota: radai_menu.aplicar(
            "<!doctype html><html><head><meta charset='utf-8'><title>%s</title></head><body><p>%s</p></body></html>" % (r, r), "lote"))
    app.get("/config", response_class=HTMLResponse)(lambda: radai_menu.aplicar(radai_panel.PAGINA_CONFIG, "config"))
    return app


def setUpModule():
    if not _chromium():
        raise unittest.SkipTest("Chromium do Playwright ausente")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    unittest.addModuleCleanup(pw.stop)
    Navegador.nav = pw.chromium.launch(executable_path=_chromium(), headless=True)
    unittest.addModuleCleanup(Navegador.nav.close)


class Navegador(unittest.TestCase):
    def trocar(self, alvo, nome, valor):
        p = patch.object(alvo, nome, valor)
        p.start()
        self.addCleanup(p.stop)

    def estacao(self, marca="GUIA_VISTO=2", instalada="9.3", dados=None, porta=0, alterada=False):
        """Liga uma estação nova, com a configuração e o histórico dela."""
        import uvicorn
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.cfg = Path(pasta.name) / "radai_watcher.config"
        self.cfg.write_text(marca + "\n", encoding="utf8")
        if not dados:
            dados = Path(pasta.name) / "data"
            dados.mkdir()
            exemplo(dados)
        self.versao, self.pacote = SEM_VERSAO, None
        self.trocar(radai_novidades, "DATA", dados)
        self.trocar(radai_version, "para_a_tela", lambda: self.versao)
        self.trocar(radai_version, "pacote_de_novidades", lambda: self.pacote)
        self.instalar(instalada)
        self.trocar(radai_consent, "aceito", lambda *a: True)
        self.trocar(radai_consent, "_caminho", lambda: self.cfg.with_name("aceite") / "atual.json")
        self.app = aplicativo(self.cfg)
        if alterada:
            codigo = patch.dict(radai_original._CACHE, estado={"original": False, "lista": True, "diferentes": ["x"]})
            codigo.start()
            self.addCleanup(codigo.stop)
            radai_original.montar(self.app)
        servidor = uvicorn.Server(uvicorn.Config(self.app, host="127.0.0.1", port=porta, log_level="error"))
        fio = threading.Thread(target=servidor.run, daemon=True)
        fio.start()
        while not servidor.started:
            time.sleep(.02)
        self.addCleanup(fio.join, 10)
        self.addCleanup(setattr, servidor, "should_exit", True)
        self.url = "http://127.0.0.1:%d" % servidor.servers[0].sockets[0].getsockname()[1]

    def instalar(self, versao):
        self.trocar(radai_delivery, "carimbo", lambda *a: {"projeto": "LOCAL_SUITE", "versao": versao, "data": "", "build": "", "origem": "x"})

    def vista(self, esperada=""):
        """A versão guardada como vista. Com uma esperada, dá tempo de o pedido da tela chegar ao servidor."""
        fim = time.monotonic() + 6
        while True:
            guardada = radai_novidades.Registro(self.cfg).vista()
            if guardada == esperada or time.monotonic() > fim:
                return guardada
            time.sleep(.05)

    def abrir(self, rota="/", lingua="pt-BR", largura=1366, altura=768, movimento="reduce"):
        c = self.nav.new_context(viewport=dict(width=largura, height=altura), locale=lingua, reduced_motion=movimento)
        self.addCleanup(c.close)
        c.add_init_script("localStorage.setItem('radai_idioma','%s')" % lingua)
        p = c.new_page()
        p.set_default_timeout(12000)
        erros = []
        p.on("pageerror", lambda e: erros.append(str(e)))
        self.addCleanup(lambda: self.assertEqual(erros, []))
        p.goto(self.url + rota, wait_until="domcontentloaded")
        return p

    def texto(self, p):
        """O que a janela mostra agora: título, versão, linha da data, posição e as versões das setas ligadas."""
        return p.evaluate("""()=>{const c=document.querySelector('#rv-aviso'),t=q=>c.querySelector(q).textContent;
          return {cab:t('.rv-cab'),versao:t('.rv-v'),linha:t('.rv-mb'),posicao:t('.rv-pos'),setas:[...c.querySelectorAll('.rv-ir')].map(b=>b.disabled?null:b.textContent),
           itens:[...c.querySelectorAll('.rv-item h3')].map(h=>h.textContent),botoes:[...c.querySelectorAll('.rv-bts>*')].map(b=>b.textContent)}}""")

    def clicar(self, p, texto):
        p.locator(JANELA).get_by_role("button", name=texto, exact=True).click()

    def rever(self, p):
        p.evaluate("radaiNovidades.abrir({modo:'rever'})&&0")
        p.locator(JANELA).locator(".rv-item").first.wait_for()

    def sumiu(self, p):
        p.locator("#rv-aviso").wait_for(state="detached")

    def nunca_aparece(self, p, ms=1500):
        p.wait_for_timeout(ms)
        self.assertEqual(p.locator("#rv-aviso").count(), 0)


class Momentos(Navegador):
    def test_depois_de_atualizar_abre_uma_vez_na_versao_instalada(self):
        self.estacao()
        p = self.abrir()
        p.locator(JANELA).wait_for()
        t = self.texto(p)
        self.assertEqual((t["cab"], t["versao"], t["linha"], t["posicao"], t["setas"], t["botoes"]),
                         ("O que há de novo", "9.3", "28 de dezembro de 2026", "3 de 3", ["9.2", None], ["Entendi"]))
        self.assertEqual(t["itens"], ["Título m1 pt-BR", "Título m2 pt-BR", "Título m3 pt-BR", "Título m0 pt-BR"], "clínicos primeiro")
        self.assertEqual(p.locator(".rv-item a").evaluate_all("L=>L.map(a=>a.getAttribute('href'))"), ["/lote"], "tela que não existe não vira link")
        self.assertEqual(p.locator(".rv-item").last.locator("img").count(), 0)
        self.assertEqual(p.locator(".rv-nota").inner_text(), "Os contornos são rascunhos e pedem revisão médica.")
        self.clicar(p, "Entendi")
        self.sumiu(p)
        self.assertEqual(self.vista("9.3"), "9.3")
        p.reload(wait_until="domcontentloaded")
        self.nunca_aparece(p)
        self.instalar("9.4")
        p.reload(wait_until="domcontentloaded")
        p.locator(JANELA).wait_for()
        self.assertEqual((self.texto(p)["versao"], self.texto(p)["posicao"]), ("9.4", "4 de 4"))

    def test_espera_o_dicionario_para_falar_uma_lingua_so(self):
        for chega, esperado in ((True, ("28. Dezember 2026", "3 von 3", ["Verstanden"])), (False, ("28 de dezembro de 2026", "3 de 3", ["Entendi"]))):
            self.estacao()
            p = self.abrir("/vigia", "de")
            p.route("**/radai-idiomas.js", lambda r: (time.sleep(1.5), r.continue_()) if chega else r.abort())
            p.goto(self.url + "/", wait_until="commit")
            p.locator(JANELA).wait_for()
            t = self.texto(p)
            self.assertEqual((t["linha"], t["posicao"], t["botoes"]), esperado)

    def test_abre_ja_com_as_imagens_no_lugar(self):
        for chega in (True, False):
            presas = []
            self.estacao()
            p = self.abrir("/vigia")
            p.add_init_script("new MutationObserver(()=>{const c=document.querySelector('#rv-aviso.vis');if(c)window.prontas||=[...c.querySelectorAll('img')].slice(0,4)"
                              ".map(i=>i.complete&&i.naturalWidth>0)}).observe(document,{subtree:true,childList:true,attributes:true})")
            p.route("**/api/novidades/imagem/*", lambda r: (time.sleep(.3), r.continue_()) if chega else presas.append(r))
            p.goto(self.url + "/", wait_until="commit")
            p.locator(JANELA).wait_for()
            self.assertEqual(p.evaluate("prontas"), [True] + [chega] * 3, "imagem que não vem não segura a janela")
            for r in presas:
                r.abort()

    def test_quem_fecha_o_app_sem_ler_ve_de_novo(self):
        self.estacao()
        p = self.abrir("/vigia")
        p.add_init_script("if(location.pathname==='/'&&!sessionStorage.getItem('saiu')){const t=setInterval(()=>{if(document.querySelector('#rv-aviso.vis')){clearInterval(t);sessionStorage.setItem('saiu','1');location.href='/vigia'}},20)}")
        p.goto(self.url + "/", wait_until="domcontentloaded")
        p.wait_for_url("**/vigia")
        p.wait_for_timeout(500)
        self.assertEqual(self.vista(), "", "abrir ainda não é ver")
        p.goto(self.url + "/", wait_until="domcontentloaded")
        p.locator(JANELA).wait_for()
        self.assertEqual(self.vista("9.3"), "9.3")

    def test_instalacao_nova_so_guarda_a_versao(self):
        self.estacao(marca="GUIA_VISTO=")
        p = self.abrir()
        self.nunca_aparece(p, 2500)
        self.assertEqual(self.vista("9.3"), "9.3")

    def test_instalacao_nova_guarda_a_versao_mesmo_sem_a_resposta_chegar(self):
        self.estacao(marca="GUIA_VISTO=")
        p = self.abrir("/vigia")
        p.route("**/api/novidades?*", lambda r: (r.fetch(), r.abort()))
        p.goto(self.url + "/", wait_until="domcontentloaded")
        self.assertEqual(self.vista("9.3"), "9.3", "sem isso, quem é novo vê «O que há de novo» na segunda vez")

    def test_gravacao_que_falha_nao_repete_a_janela_nem_cala_o_aviso(self):
        self.estacao()
        self.versao = NOVA
        p = self.abrir("/vigia")
        p.route("**/api/novidades/vista", lambda r: r.fulfill(status=503, json={"ok": False}))
        p.goto(self.url + "/", wait_until="domcontentloaded")
        self.clicar(p, "Entendi")
        self.sumiu(p)
        p.goto(self.url + "/", wait_until="domcontentloaded")
        p.locator(JANELA).wait_for()
        self.assertEqual((self.texto(p)["botoes"], self.vista()), (["Depois", "Atualizar"], ""))

    def test_so_a_tela_inicial_abre_sozinha(self):
        self.estacao()
        for rota in ("/lote", "/config"):
            self.nunca_aparece(self.abrir(rota))
        self.assertEqual(self.vista(), "")

    def test_versao_nova_com_a_pagina_dela(self):
        self.estacao(marca="GUIA_VISTO=2")
        radai_novidades.Registro(self.cfg).gravar("9.3")
        self.versao, self.pacote = NOVA, {"buscando": True}
        p = self.abrir()
        p.wait_for_timeout(1200)
        self.assertEqual(p.locator("#rv-aviso").count(), 0, "espera a página que está a caminho")
        self.pacote = {"versao": "9.4", "data": "2026-12-31", "itens": [
            {"id": "n1", "clinico": True, "titulo": frase("<b>Loja</b>"), "texto": frase("<i>Texto</i>"), "alt": frase("Figura"),
             "imagem": "data:image/webp;base64,UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA=="}]}
        p.locator(JANELA).wait_for()
        t = self.texto(p)
        self.assertEqual((t["cab"], t["versao"], t["linha"], t["posicao"], t["setas"], t["botoes"]),
                         ("Versão nova disponível", "9.3→9.4", "31 de dezembro de 2026 · Instalador · 41,2 MiB", "4 de 4", ["9.3", None], ["Depois", "Atualizar"]))
        self.assertEqual((t["itens"], p.locator(".rv-item p").text_content(), p.locator("#rv-aviso :is(b,i)").count()),
                         (["<b>Loja</b> pt-BR"], "<i>Texto</i> pt-BR", 0), "texto de fora nunca vira HTML")
        self.assertEqual(p.locator("#rv-aviso .rv-man a").get_attribute("href"), NOVA["link"])
        p.locator(".rv-ir").first.click()
        t = self.texto(p)
        self.assertEqual((t["cab"], t["versao"], t["linha"], t["setas"], t["botoes"]),
                         ("O que há de novo", "9.3", "28 de dezembro de 2026", ["9.2", "9.4"], ["Depois", "Atualizar"]))
        p.evaluate("window.CHAMOU=0;window.radaiAtualizarAgora=()=>{CHAMOU++};0")
        self.clicar(p, "Atualizar")
        self.sumiu(p)
        self.assertEqual(p.evaluate("CHAMOU"), 1)
        self.assertIsNone(p.evaluate("localStorage.getItem('radai_versao_depois')"))

    def test_depois_vale_ate_o_dia_virar_ou_sair_outra_versao(self):
        self.estacao()
        radai_novidades.Registro(self.cfg).gravar("9.3")
        self.versao = NOVA
        p = self.abrir()
        self.clicar(p, "Depois")
        self.sumiu(p)
        p.reload(wait_until="domcontentloaded")
        self.nunca_aparece(p)
        for guardado in ("{versao:'9.4',dia:new Date(Date.now()-864e5).toDateString()}", "{versao:'9.3',dia:new Date().toDateString()}"):
            p.evaluate("localStorage.setItem('radai_versao_depois',JSON.stringify(%s))" % guardado)
            p.reload(wait_until="domcontentloaded")
            p.locator(JANELA).wait_for()
        p.keyboard.press("Escape")
        self.sumiu(p)
        self.assertIn("9.4", p.evaluate("localStorage.getItem('radai_versao_depois')"))

    def test_sem_a_pagina_ou_sem_resposta_ficam_as_tres_linhas(self):
        self.estacao()
        radai_novidades.Registro(self.cfg).gravar("9.3")
        self.versao = NOVA
        for lingua, linhas in (("pt-BR", NOVA["novidades_pt"]), ("de", NOVA["novidades"]), ("ar", NOVA["novidades"])):
            for sem_resposta in (False, True):
                with self.subTest(lingua=lingua, sem_resposta=sem_resposta):
                    p = self.abrir("/vigia", lingua)
                    if sem_resposta:
                        p.route("**/api/novidades?*", lambda r: r.abort())
                    p.goto(self.url + "/", wait_until="domcontentloaded")
                    p.locator(JANELA).wait_for()
                    self.assertEqual(p.locator(".rv-news li").all_inner_texts(), linhas)
                    self.assertEqual(p.locator(".rv-news").evaluate("e=>getComputedStyle(e).direction"), "ltr", "o texto em inglês não segue o sentido do árabe")
                    self.assertEqual(p.locator(".rv-mb bdi").inner_text(), "41.2 MiB" if lingua == "ar" else "41,2 MiB")
                    self.assertEqual(self.texto(p)["setas"], [None if sem_resposta else "9.3", None])
                    self.assertEqual(p.locator(".rv-nav").is_visible(), not sem_resposta)

    def test_as_linhas_da_release_cabem_na_janela(self):
        self.estacao()
        radai_novidades.Registro(self.cfg).gravar("9.3")
        self.versao = dict(NOVA, novidades_pt=["a" * 200, " ", "b", "c", "d"])
        p = self.abrir()
        p.locator(JANELA).wait_for()
        self.assertEqual(p.locator(".rv-news li").all_inner_texts(), ["a" * 130, "b", "c"])

    def test_quem_acabou_de_atualizar_ve_primeiro_o_que_chegou(self):
        self.estacao()
        self.versao = NOVA
        p = self.abrir()
        p.locator(JANELA).wait_for()
        p.wait_for_timeout(1200)
        self.assertEqual(self.texto(p)["botoes"], ["Entendi"])
        self.clicar(p, "Entendi")
        self.sumiu(p)
        self.nunca_aparece(p, 1200)
        p.reload(wait_until="domcontentloaded")
        p.locator(JANELA).wait_for()
        self.assertEqual(self.texto(p)["botoes"], ["Depois", "Atualizar"])

    def test_copia_alterada_ve_o_historico_sem_a_arte(self):
        self.estacao(alterada=True)
        self.versao = dict(NOVA, alterada=True, link=radai_original.LINK_VERSOES)
        p = self.abrir("/lote")
        self.rever(p)
        self.assertEqual(self.texto(p)["posicao"], "3 de 3")
        p.locator(".rv-cover img").wait_for(state="hidden")
        r, g, b = p.locator(".rv-cab").evaluate("e=>getComputedStyle(e).color.match(/\\d+/g).slice(0,3).map(Number)")
        self.assertTrue(r == g == b, (r, g, b))
        self.clicar(p, "Fechar")
        self.sumiu(p)
        p.goto(self.url + "/", wait_until="domcontentloaded")
        p.locator(JANELA).wait_for()
        self.assertEqual(self.texto(p)["botoes"], ["Depois", "Ver no GitHub"])
        self.assertIn(radai_original.M_ATUALIZAR, p.locator(".rv-pe").inner_text())


class Vez(Navegador):
    """Uma janela por vez: o guia, depois as novidades, depois a dica."""
    CONTAR = """window.JUNTAS=0;window.ORDEM=[];new MutationObserver(()=>{const L=[...document.querySelectorAll('dialog[open]')].map(d=>d.id==='rv-aviso'?'novidades':d.dataset.type);
      JUNTAS=Math.max(JUNTAS,L.length);for(const t of L) if(ORDEM[ORDEM.length-1]!==t) ORDEM.push(t)}).observe(document,{subtree:true,childList:true,attributes:true,attributeFilter:['open']})"""

    def abrir(self, *a, **k):
        self.app.state.janela_do_app = True
        c = super().abrir("/vigia", *a, **k)
        c.add_init_script(self.CONTAR)
        c.goto(self.url + "/", wait_until="domcontentloaded")
        return c

    def test_guia_depois_novidades_depois_dica(self):
        self.estacao(marca="GUIA_VISTO=1")
        p = self.abrir()
        p.locator(".rt-tour[data-step='0'][open]").wait_for()
        p.wait_for_timeout(1500)
        p.locator(".rt-skip").click()
        p.locator(JANELA).wait_for()
        p.wait_for_timeout(1200)
        self.assertEqual(p.locator(".rt-tour").count(), 0, "a dica espera as novidades")
        self.clicar(p, "Entendi")
        p.locator(".rt-tour[data-type='tip'][open]").wait_for()
        self.assertEqual(p.evaluate("[JUNTAS,ORDEM.join()]"), [1, "guide,novidades,tip"])

    def test_o_guia_que_acaba_em_outra_tela_guarda_a_dica_para_depois(self):
        self.estacao(marca="GUIA_VISTO=1")
        p = self.abrir()
        p.locator(".rt-tour[data-step='0'][open] .rt-next").click()
        p.wait_for_url("**/bridge/laudo")
        p.locator(".rt-tour[data-step='1'][open] .rt-skip").click()
        p.locator(".rt-tour").wait_for(state="detached")
        p.wait_for_timeout(900)
        self.assertEqual(p.locator("dialog[open]").count(), 0)
        p.goto(self.url + "/", wait_until="domcontentloaded")
        self.clicar(p, "Entendi")
        p.locator(".rt-tour[data-tip='fast'][open]").wait_for()
        self.assertEqual(p.evaluate("[JUNTAS,ORDEM.join()]"), [1, "novidades,tip"])

    def test_instalacao_nova_ve_o_guia_e_a_dica_como_antes(self):
        self.estacao(marca="GUIA_VISTO=")
        p = self.abrir()
        p.locator(".rt-tour[data-step='0'][open] .rt-skip").click()
        p.locator(".rt-tour[data-tip='fast'][open]").wait_for()
        self.assertEqual((p.locator("#rv-aviso").count(), self.vista("9.3")), (0, "9.3"))

    def test_o_aviso_de_versao_espera_a_dica_fechar(self):
        self.estacao()
        radai_novidades.Registro(self.cfg).gravar("9.3")
        self.versao = dict(SEM_VERSAO, estado="nunca")
        p = self.abrir()
        p.locator(".rt-tour[data-type='tip'][open]").wait_for()
        self.versao = NOVA
        p.evaluate("document.dispatchEvent(new CustomEvent('radai-versao-consultada'))")
        self.nunca_aparece(p, 1500)
        p.locator(".rt-tour .rt-next").click()
        p.locator(JANELA).wait_for()
        self.assertEqual(p.evaluate("JUNTAS"), 1)

    def test_a_dica_espera_o_aviso_de_versao_fechar(self):
        self.estacao()
        radai_novidades.Registro(self.cfg).gravar("9.3")
        self.versao = NOVA
        p = self.abrir()
        p.locator(JANELA).wait_for()
        p.wait_for_timeout(1800)
        self.assertEqual(p.locator(".rt-tour").count(), 0)
        self.clicar(p, "Depois")
        p.locator(".rt-tour[data-type='tip'][open]").wait_for()
        self.assertEqual(p.evaluate("[JUNTAS,ORDEM.join()]"), [1, "novidades,tip"])

    def dicas_lidas(self):
        return radai_roteiro.Sessao(self.cfg).lidos()

    def test_a_dica_nao_cobre_a_caixa_da_atualizacao(self):
        self.estacao()
        radai_novidades.Registro(self.cfg).gravar("9.3")
        self.versao = NOVA
        p = self.abrir()
        p.route("**/api/atualizar", lambda r: r.fulfill(json={"etapa": "ocupado", "pid": 1, "aqui": "9.3", "publicada": "9.4", "motivo_chave": "Há uma série sendo processada."}))
        self.clicar(p, "Atualizar")
        p.locator(".ui-modal-veu.vis .ra-cx").wait_for()
        self.sumiu(p)
        p.wait_for_timeout(1200)
        self.assertEqual((p.locator(".rt-tour").count(), self.dicas_lidas()), (0, []))
        p.keyboard.press("Escape")
        p.locator(".ui-modal-veu").wait_for(state="detached")
        p.goto(self.url + "/", wait_until="domcontentloaded")
        self.clicar(p, "Depois")
        p.locator(".rt-tour[data-tip='fast'][open]").wait_for()

    def test_quem_vai_para_a_tela_do_item_nao_gasta_a_dica(self):
        self.estacao()
        p = self.abrir()
        p.route("**/lote", lambda r: (time.sleep(1.5), r.continue_()))
        p.locator(JANELA).locator(".rv-item a").first.click()
        p.wait_for_url("**/lote")
        self.assertEqual((self.dicas_lidas(), self.vista("9.3")), ([], "9.3"))

    def test_guia_demorado_ainda_vem_antes_das_novidades(self):
        self.estacao(marca="GUIA_VISTO=1")
        self.app.state.janela_do_app = True
        p = Navegador.abrir(self, "/vigia")
        p.add_init_script(self.CONTAR)
        p.route("**/api/roteiro/interface?*", lambda r: (time.sleep(8), r.continue_()))
        p.goto(self.url + "/", wait_until="domcontentloaded")
        p.locator(".rt-tour[data-step='0'][open]").wait_for(timeout=20000)
        p.wait_for_timeout(600)
        p.locator(".rt-skip").click()
        p.locator(JANELA).wait_for()
        self.assertEqual(p.evaluate("[JUNTAS,ORDEM.join()]"), [1, "guide,novidades"])


class Uso(Navegador):
    def test_rever_pelo_cartao_de_atualizacao(self):
        self.estacao()
        p = self.abrir("/config#ps_atualizar")
        botao = p.locator("#ps_atualizar [data-radai-novidades]")
        for fechar in (lambda: p.keyboard.press("Escape"), lambda: self.clicar(p, "Fechar"), lambda: p.mouse.click(20, 400)):
            botao.click()
            p.locator(".rv-item").first.wait_for()
            self.assertEqual((self.texto(p)["versao"], self.texto(p)["botoes"]), ("9.3", ["Fechar"]))
            self.assertTrue(p.evaluate("document.querySelector('#rv-aviso').matches(':modal')&&document.querySelector('#rv-aviso').contains(document.activeElement)"))
            fechar()
            self.sumiu(p)
            self.assertTrue(botao.evaluate("e=>e===document.activeElement"), "o foco volta para o botão")
        self.assertEqual(self.vista("9.3"), "9.3")

    def test_rever_mostra_tambem_a_versao_que_ainda_nao_foi_instalada(self):
        self.estacao()
        self.pacote = json.loads((radai_novidades.DATA / "novidades.json").read_text(encoding="utf8"))["versoes"][0]
        p = self.abrir("/lote")
        self.rever(p)
        self.assertEqual((self.texto(p)["versao"], self.texto(p)["posicao"], self.texto(p)["setas"]), ("9.3", "3 de 4", ["9.2", "9.4"]))
        p.keyboard.press("ArrowRight")
        t = self.texto(p)
        self.assertEqual((t["cab"], t["versao"], t["linha"], t["botoes"]), ("Versão nova disponível", "9.3→9.4", "31 de dezembro de 2026", ["Fechar"]))
        self.clicar(p, "Fechar")
        self.sumiu(p)
        p.evaluate("document.body.insertAdjacentHTML('beforeend','<button id=novas data-radai-novidades=9.4>x</button>')")
        p.locator("#novas").click()
        p.locator(JANELA).locator(".rv-item").first.wait_for()
        self.assertEqual(self.texto(p)["versao"], "9.3→9.4")

    def test_quem_ia_clicar_no_cartao_nao_clica_na_janela(self):
        self.estacao()
        p = self.abrir("/vigia")
        p.add_init_script("new MutationObserver((_,o)=>{const c=document.querySelector('#rv-aviso');if(c){window.TOQUE=getComputedStyle(c).pointerEvents;o.disconnect()}}).observe(document,{subtree:true,childList:true})")
        p.goto(self.url + "/", wait_until="domcontentloaded")
        p.locator(JANELA).wait_for()
        self.assertEqual(p.evaluate("TOQUE"), "none")
        p.wait_for_function("getComputedStyle(document.querySelector('#rv-aviso')).pointerEvents==='auto'")

    def test_o_menu_do_topo_abre_na_frente_da_janela(self):
        self.estacao()
        radai_novidades.Registro(self.cfg).gravar("9.3")
        self.versao = NOVA
        p = self.abrir()
        p.locator(JANELA).wait_for()
        p.locator("[data-radai-engrenagem] summary").click()
        self.assertTrue(p.evaluate("""async()=>{const m=document.querySelector('[data-radai-engrenagem] .ls-menu');await Promise.all(m.getAnimations().map(a=>a.finished));
          const r=m.getBoundingClientRect(),j=document.querySelector('#rv-aviso').getBoundingClientRect(),y=(Math.max(r.top,j.top)+r.bottom)/2;
          return y>j.top&&m.contains(document.elementFromPoint((r.left+r.right)/2,y))}"""))

    def test_na_tela_baixa_a_lista_continua_util(self):
        """150% e 200% de aumento num monitor de 1366 x 768."""
        self.estacao()
        for largura, altura, lista, imagem in ((911, 512, 260, 380), (683, 384, 130, 300)):
            p = self.abrir("/", largura=largura, altura=altura)
            p.locator(JANELA).wait_for()
            self.assertGreaterEqual(p.locator(".rv-corpo").bounding_box()["height"], lista)
            c = p.locator("#rv-aviso").bounding_box()
            self.assertTrue(c["y"] >= 0 and c["y"] + c["height"] <= altura, c)
            p.locator(".rv-mini").first.click()
            p.wait_for_function("document.querySelector('.rv-grande img').naturalWidth===640")
            self.assertGreaterEqual(p.locator(".rv-grande img").bounding_box()["width"], imagem)

    def test_clique_duplo_abre_uma_janela_so(self):
        self.estacao()
        p = self.abrir()
        p.locator(JANELA).wait_for()
        p.evaluate("()=>{for(let i=0;i<3;i++) radaiNovidades.abrir({modo:'rever'})}")
        p.locator("#rv-aviso[data-modo=rever] .rv-item").first.wait_for()
        p.wait_for_timeout(700)
        self.assertEqual(p.locator(".rv-aviso").count(), 1)

    def test_rever_sem_resposta_deixa_tentar_de_novo(self):
        self.estacao()
        p = self.abrir("/lote")
        p.route("**/api/novidades?*", lambda r: r.abort())
        p.evaluate("radaiNovidades.abrir({modo:'rever'})&&0")
        p.locator(JANELA).get_by_text("O app não respondeu.").wait_for()
        self.assertFalse(p.locator(".rv-nav").is_visible())
        p.unroute("**/api/novidades?*")
        self.clicar(p, "Tentar de novo")
        p.locator(".rv-item").first.wait_for()
        self.assertEqual(self.texto(p)["versao"], "9.3")

    def test_setas_teclas_e_pontas(self):
        self.estacao()
        p = self.abrir("/lote")
        self.rever(p)
        p.keyboard.press("ArrowRight")
        self.assertEqual(self.texto(p)["versao"], "9.3", "na ponta a tecla não faz nada")
        for esperado in ("9.2", "9.1", "9.1"):
            p.keyboard.press("ArrowLeft")
            self.assertEqual(self.texto(p)["versao"], esperado)
        self.assertEqual((self.texto(p)["posicao"], self.texto(p)["setas"]), ("1 de 3", [None, "9.2"]))
        p.locator(".rv-ir").last.click()
        p.locator(".rv-ir").last.click()
        self.assertEqual((self.texto(p)["versao"], self.texto(p)["setas"]), ("9.3", ["9.2", None]))
        self.assertTrue(p.locator(".rv-ir").first.evaluate("e=>e===document.activeElement"), "o foco sai da seta que se desligou")
        p.keyboard.press("ArrowLeft")
        self.assertEqual(self.texto(p)["versao"], "9.2")
        p.locator(".rv-mini").first.focus()
        p.keyboard.press("ArrowRight")
        p.keyboard.press("ArrowLeft")
        self.assertEqual(self.texto(p)["versao"], "9.2", "trocar a página com o foco num item não perde o teclado")

    def test_no_arabe_o_sentido_espelha(self):
        self.estacao()
        p = self.abrir("/lote", "ar")
        self.rever(p)
        x = p.locator(".rv-ir").evaluate_all("L=>L.map(b=>b.getBoundingClientRect().left)")
        self.assertGreater(x[0], x[1], "a mais antiga fica à direita")
        p.keyboard.press("ArrowLeft")
        self.assertEqual(self.texto(p)["versao"], "9.3")
        p.keyboard.press("ArrowRight")
        self.assertEqual((self.texto(p)["versao"], self.texto(p)["posicao"]), ("9.2", "2 من 3"))

    def test_a_imagem_amplia_dentro_da_janela_e_volta(self):
        self.estacao()
        p = self.abrir("/lote")
        self.rever(p)
        for voltar in (lambda: p.keyboard.press("Escape"), lambda: self.clicar(p, "Voltar"), lambda: p.locator(".rv-grande img").click()):
            p.locator(".rv-mini").nth(1).click()
            grande = p.locator(".rv-grande img")
            grande.wait_for()
            p.wait_for_function("document.querySelector('.rv-grande img').naturalWidth===640")
            self.assertGreaterEqual(grande.bounding_box()["width"], 560)
            self.assertEqual(grande.get_attribute("alt"), "Figura m2 pt-BR")
            self.assertTrue(p.evaluate("""()=>{const c=document.querySelector('#rv-aviso').getBoundingClientRect(),g=document.querySelector('.rv-grande').getBoundingClientRect();
              return g.left>=c.left&&g.right<=c.right&&g.top>=c.top&&g.bottom<=c.bottom}"""))
            p.keyboard.press("ArrowLeft")
            self.assertEqual(self.texto(p)["versao"], "9.3", "ampliada, a tecla não troca de versão")
            voltar()
            grande.wait_for(state="detached")
            self.assertEqual(p.locator("#rv-aviso").count(), 1, "voltar não fecha a janela")
            self.assertTrue(p.locator(".rv-mini").nth(1).evaluate("e=>e===document.activeElement"))

    def test_imagem_que_nao_abre_sai_e_o_texto_fica(self):
        self.estacao()
        p = self.abrir("/lote")
        p.route("**/api/novidades/imagem/m2", lambda r: r.abort())
        self.rever(p)
        p.wait_for_function("document.querySelectorAll('.rv-mini').length===2")
        self.assertEqual(len(self.texto(p)["itens"]), 4)

    def test_tres_itens_sem_rolar_e_a_altura_nao_muda(self):
        """Na janela do app em 1366 x 768 sobram uns 690 de altura; a página 9.2 tem os textos no limite."""
        self.estacao()
        figura = "data:image/webp;base64," + base64.b64encode((radai_novidades.DATA / "novidades/l0.webp").read_bytes()).decode()
        pagina = json.loads((radai_novidades.DATA / "novidades.json").read_text(encoding="utf8"))["versoes"][2]
        self.pacote = dict(pagina, versao="9.4", itens=[dict(i, imagem=figura) if i["clinico"] else i for i in pagina["itens"]])
        for largura, altura in ((1366, 690), (1920, 1080)):
            for lingua in ("pt-BR", "de", "ar", "bn"):
                p = self.abrir("/lote", lingua, largura, altura)
                for modo in ("rever", "aviso"):
                    with self.subTest(modo=modo, lingua=lingua, largura=largura):
                        p.evaluate("([modo,aviso])=>{radaiNovidades.abrir({modo,aviso})}", [modo, NOVA])
                        p.locator("#rv-aviso.vis[data-modo=%s] .rv-item" % modo).first.wait_for()
                        p.wait_for_timeout(300)
                        medidas = []
                        for _ in range(3):
                            medidas.append(p.evaluate("""()=>{const c=document.querySelector('#rv-aviso'),r=c.getBoundingClientRect(),b=c.querySelector('.rv-corpo').getBoundingClientRect(),I=[...c.querySelectorAll('.rv-item')];
                              return {caixa:[r.left,r.top,r.right,r.bottom],falta:I[2]?Math.round(Math.max(0,I[2].getBoundingClientRect().bottom-b.bottom)):0,
                               corta:[...c.querySelectorAll('h2,h3,p,button,code')].filter(e=>e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).display!=='inline').map(e=>e.className||e.textContent)}}"""))
                            p.locator(".rv-ir").first.click(force=True)
                        self.assertEqual([(m["falta"], m["corta"]) for m in medidas], [(0, [])] * 3)
                        self.assertEqual([m["caixa"] for m in medidas], [medidas[0]["caixa"]] * 3)
                        x0, y0, x1, y1 = medidas[0]["caixa"]
                        self.assertTrue(x0 >= 0 and y0 >= 0 and x1 <= largura and y1 <= altura, medidas[0])
                        p.keyboard.press("Escape")
                        self.sumiu(p)

    def test_nao_tira_o_foco_de_quem_digita(self):
        self.estacao()
        radai_novidades.Registro(self.cfg).gravar("9.3")
        p = self.abrir()
        p.evaluate("""()=>{const i=document.createElement('input');i.id='campo';i.oninput=()=>{window.TECLA=performance.now()};document.body.append(i);i.focus();
          new MutationObserver((_,o)=>{if(document.querySelector('#rv-aviso')){window.ESPEROU=performance.now()-TECLA;o.disconnect()}}).observe(document.body,{childList:true})}""")
        p.keyboard.type("ab")
        self.versao = NOVA
        p.evaluate("document.dispatchEvent(new CustomEvent('radai-versao-consultada'))")
        p.keyboard.type("c")
        p.locator(JANELA).wait_for()
        self.assertGreater(p.evaluate("ESPEROU"), 2400, "espera a pessoa parar de digitar")
        self.assertEqual(p.evaluate(FOCO), "campo")
        p.keyboard.type("d")
        self.assertEqual(p.locator("#campo").input_value(), "abcd")
        p.keyboard.press("Escape")
        p.wait_for_timeout(400)
        self.assertEqual(p.locator("#rv-aviso").count(), 1, "o Esc de quem está noutro campo não fecha a janela")

    def test_menos_movimento(self):
        self.estacao()
        for movimento, esperado in (("reduce", 0), ("no-preference", 1)):
            p = self.abrir("/lote", movimento=movimento)
            self.rever(p)
            p.wait_for_function("!document.querySelector('#rv-aviso').getAnimations({subtree:true}).length")
            n = p.evaluate("""()=>{document.querySelector('.rv-ir').click();return document.querySelector('#rv-aviso').getAnimations({subtree:true}).length}""")
            self.assertEqual(n, esperado, movimento)


if __name__ == "__main__":
    unittest.main(verbosity=2)
