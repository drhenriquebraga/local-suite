"""A fala do ajudante no navegador: lugar do balão, resposta, teclado, árabe, sem o ajudante e com menos movimento;
e as falas do catálogo: ordem, tempo, já visto, painel de ajuda e explicação de um botão."""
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
import radai_roteiro
from test_editor_cursor_ia_browser import _chromium

CAMINHO = "/contourlab/editor"
PAGINA = """<!doctype html><html lang="%s" dir="%s"><meta charset="utf-8"><title>fala</title>
<style>body{margin:0;background:#071425;color:#fff;font-family:system-ui}#origem{position:fixed;right:20px;top:20px}</style>%s
<body><button id="origem">Origem</button></body></html>"""
CURTA = dict(texto="Descartar o rascunho?", respostas=[dict(texto="Descartar", valor="sim", perigo=True), dict(texto="Voltar", valor="nao", foco=True)])
LONGA = dict(texto="Donaudampfschifffahrtsgesellschaftskapitänsmütze: Die Aufbewahrungsfrist der Bestrahlungsplanungsunterlagen ist abgelaufen.",
             detalhe="Die weiß gestrichelte Linie ist die Kontur, die kopiert wird. Vorhandene Konturen dieser Schicht werden dabei ersetzt.",
             respostas=[dict(texto="Vorhandene Kontur ersetzen", valor=1), dict(texto="Zusammenführen", valor=2), dict(texto="Abbrechen", valor=3, foco=True)])
ARABE = dict(texto="هل تريد تجاهل المسودة؟", detalhe="الخط الأبيض المتقطع هو المحيط الذي سيتم نسخه.",
             respostas=[dict(texto="تجاهل", valor="sim"), dict(texto="رجوع", valor="nao", foco=True)])
MEDIDA = """()=>{const b=document.querySelector('dialog.rt-fala'),a=document.querySelector('.rt-launch'),t=b.querySelector('.rt-fala-ponta');
 const r=x=>{if(!x||x.hidden)return null;const q=x.getBoundingClientRect();return [q.left,q.top,q.right,q.bottom]};
 return {balao:r(b),avatar:r(a),ponta:r(t),lado:b.dataset.lado||'',janela:[innerWidth,innerHeight],foco:document.activeElement.textContent,
  corta:[...b.querySelectorAll('p,button')].filter(e=>e.scrollWidth>e.clientWidth+1).length,anima:document.getAnimations().filter(x=>x.playState==='running').length}}"""


TELA = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>tela</title>
<style>body{margin:0;background:#071425;color:#fff;font-family:system-ui;height:100vh}#origem{position:fixed;right:20px;top:20px}
#barra{position:fixed;right:20px;top:90px}#radai_pipe_can{pointer-events:none}.corte{position:fixed;background:#234}</style>%s
<body><button id="origem">Origem</button><div id="barra"><button id="radai_pipe_ini" onclick="N++">Iniciar</button>
<button id="radai_pipe_pau" disabled>Pausar</button><button id="radai_pipe_can" disabled>Cancelar</button><button id="outro" onclick="N++">Outro</button></div>
<script>var N=0;for(const c of new URLSearchParams(location.search).getAll('corte')){const [x,y,w,h]=c.split(',').map(Number),k=document.createElement('canvas');
k.className='corte';Object.assign(k.style,{left:x+'px',top:y+'px',width:w+'px',height:h+'px'});document.body.prepend(k)}
if(location.search.includes('campo')){const i=document.createElement('input');i.id='campo';i.autofocus=location.search.includes('campo=auto');document.body.append(i);i.focus()}</script></body></html>"""


@unittest.skipUnless(_chromium(), "Chromium do Playwright ausente")
class Navegador(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import uvicorn
        from fastapi import FastAPI, Request
        from fastapi.responses import HTMLResponse
        from playwright.sync_api import sync_playwright
        app = FastAPI()
        pasta = tempfile.TemporaryDirectory()
        cls.addClassCleanup(pasta.cleanup)
        cls.cfg = Path(pasta.name) / "radai_watcher.config"
        aceite = patch("radai_consent.aceito", return_value=True)
        aceite.start()
        cls.addClassCleanup(aceite.stop)
        radai_roteiro.montar(app, cls.cfg)

        @app.get(CAMINHO, response_class=HTMLResponse)
        def pagina(request: Request):
            lingua = request.query_params.get("l", "pt-BR")
            if request.query_params.get("tela"):
                return TELA % radai_roteiro.PARA_A_CASCA
            return PAGINA % (lingua, "rtl" if lingua == "ar" else "ltr", radai_roteiro.PARA_A_CASCA)

        @app.get("/{resto:path}", response_class=HTMLResponse)
        def outra(resto: str):
            return TELA % radai_roteiro.PARA_A_CASCA

        servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
        fio = threading.Thread(target=servidor.run, daemon=True)
        fio.start()
        while not servidor.started:
            time.sleep(.02)
        cls.addClassCleanup(fio.join, 10)
        cls.addClassCleanup(setattr, servidor, "should_exit", True)
        cls.base = "http://127.0.0.1:%d" % servidor.servers[0].sockets[0].getsockname()[1]
        cls.url = cls.base + CAMINHO
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.nav = pw.chromium.launch(executable_path=_chromium(), headless=True)
        cls.addClassCleanup(cls.nav.close)


class Fala(Navegador):
    def abrir(self, largura=1440, altura=900, lingua="pt-BR", movimento="reduce", oculto=False, css=""):
        p = self.nav.new_page(viewport=dict(width=largura, height=altura), reduced_motion=movimento)
        self.addCleanup(p.close)
        p.set_default_timeout(8000)
        self.erros = []
        p.on("pageerror", lambda e: self.erros.append(str(e)))
        if oculto:
            p.add_init_script("localStorage.setItem('suite.ajudante.oculto','1')")
        p.goto(self.url + "?l=" + lingua)
        p.wait_for_selector(".rt-launch", state="attached")
        if css:
            p.add_style_tag(content=css)
        self.p = p
        return p

    def perguntar(self, pedido):
        self.p.evaluate("q=>{document.getElementById('origem').focus();window.R='pendente';radaiFala.perguntar(q).then(v=>{window.R=v===undefined?'nada':v})}", pedido)
        self.p.wait_for_selector("dialog.rt-fala[open]")
        return self.p.evaluate(MEDIDA)

    def resposta(self):
        self.p.wait_for_function("window.R!=='pendente'")
        return self.p.evaluate("[window.R,document.querySelectorAll('dialog.rt-fala').length,document.activeElement.id]")

    def dentro(self, m, folga=0):
        x0, y0, x1, y1 = m["balao"]
        w, h = m["janela"]
        self.assertTrue(x0 >= folga and y0 >= folga and x1 <= w - folga and y1 <= h - folga, m)
        self.assertEqual(m["corta"], 0, m)

    def test_o_balao_cabe_ao_lado_do_ajudante(self):
        for lingua, pedido in (("pt-BR", CURTA), ("de", LONGA), ("ar", ARABE)):
            p = self.abrir(1920, 1080, lingua)
            for largura, altura in ((1920, 1080), (1440, 900), (1366, 768), (1100, 700), (800, 600), (390, 800)):
                with self.subTest(tela=(largura, altura), lingua=lingua):
                    p.set_viewport_size(dict(width=largura, height=altura))
                    m = self.perguntar(pedido)
                    p.keyboard.press("Escape")
                    self.assertEqual(self.resposta()[:2], ["nada", 0])
                    self.dentro(m, 5)
                    x0, y0, x1, y1 = m["balao"]
                    ax0, ay0, ax1, ay1 = m["avatar"]
                    self.assertFalse(x0 < ax1 and ax0 < x1 and y0 < ay1 and ay0 < y1, ("cobre o ajudante", m))
                    px, py = (m["ponta"][0] + m["ponta"][2]) / 2, (m["ponta"][1] + m["ponta"][3]) / 2
                    if m["lado"] == "acima":
                        self.assertAlmostEqual(py, y1, delta=2)
                        self.assertTrue(ax0 <= px <= ax1, m)
                    else:
                        self.assertAlmostEqual(px, x0, delta=2)
                        self.assertTrue(ay0 <= py <= ay1, m)
                    self.assertEqual(self.erros, [])

    def test_a_fala_sai_de_cima_do_que_precisa_ser_visto(self):
        p = self.abrir()
        for area, lado in (("null", "acima"), ("new DOMRect(0,400,420,330)", "direita"), ("new DOMRect(180,600,420,290)", "acima")):
            with self.subTest(area=area):
                p.evaluate("""area=>{document.querySelector('#caixa')?.remove();const b=document.createElement('dialog');b.id='caixa';b.textContent='O corte já tem contorno.';
                 document.body.append(b);b.showModal();window.OK=radaiFala.falar(b,{evitar:()=>eval(area)})}""", area)
                self.assertTrue(p.evaluate("window.OK"))
                m = p.evaluate(MEDIDA)
                self.assertEqual(m["lado"], lado, m)
                self.dentro(m, 5)

    def test_resposta_teclado_e_foco(self):
        p = self.abrir()
        self.assertEqual(self.perguntar(CURTA)["foco"], "Voltar")
        p.keyboard.press("Enter")
        self.assertEqual(self.resposta(), ["nao", 0, "origem"])
        self.perguntar(CURTA)
        p.keyboard.press("Tab")
        p.keyboard.press("Tab")
        p.get_by_role("button", name="Descartar").click()
        self.assertEqual(self.resposta(), ["sim", 0, "origem"])
        self.perguntar(CURTA)
        p.keyboard.press("Escape")
        self.assertEqual(self.resposta(), ["nada", 0, "origem"])

    def test_a_pergunta_nova_encerra_a_anterior(self):
        p = self.abrir()
        p.evaluate("q=>{window.A='pendente';radaiFala.perguntar(q).then(v=>{window.A=v===undefined?'nada':v})}", LONGA)
        m = self.perguntar(CURTA)
        self.assertEqual((p.evaluate("window.A"), p.locator("dialog.rt-fala").count(), m["foco"]), ("nada", 1, "Voltar"))
        p.keyboard.press("Enter")
        self.assertEqual(self.resposta()[:2], ["nao", 0])

    def test_as_teclas_nao_passam_para_a_tela(self):
        p = self.abrir()
        p.evaluate("()=>{window.T=[];document.addEventListener('keydown',e=>window.T.push(e.key))}")
        self.perguntar(CURTA)
        for tecla in ("ArrowUp", "z", "Delete"):
            p.keyboard.press(tecla)
        self.assertEqual(p.evaluate("window.T"), [])
        p.keyboard.press("Escape")
        self.resposta()
        p.keyboard.press("a")
        self.assertEqual(p.evaluate("window.T"), ["a"])

    def test_sem_o_ajudante_a_pergunta_vai_ao_centro(self):
        p = self.abrir(oculto=True)
        m = self.perguntar(CURTA)
        self.assertEqual((m["avatar"], m["ponta"], m["foco"]), (None, None, "Voltar"))
        x0, y0, x1, y1 = m["balao"]
        self.assertAlmostEqual((x0 + x1) / 2, 720, delta=2)
        self.assertAlmostEqual((y0 + y1) / 2, 450, delta=2)
        self.assertFalse(p.evaluate("()=>{const b=document.createElement('dialog');document.body.append(b);b.showModal();const r=radaiFala.falar(b);b.remove();return r}"))
        p.keyboard.press("Escape")
        self.assertEqual(self.resposta()[:2], ["nada", 0])

    def test_o_balao_abre_a_partir_do_ajudante_e_respeita_menos_movimento(self):
        self.abrir()
        self.assertEqual(self.perguntar(CURTA)["anima"], 0)
        p = self.abrir(movimento="no-preference")
        self.perguntar(CURTA)
        quadros = p.evaluate("""()=>{const b=document.querySelector('dialog.rt-fala'),r=[];
         for(const t of [0,120,440]){document.getAnimations().forEach(a=>{a.pause();a.currentTime=t});const q=b.getBoundingClientRect();r.push([q.width,q.left+q.width/2,q.top+q.height/2])}
         const a=document.querySelector('.rt-launch').getBoundingClientRect();return {r,a:[a.left+a.width/2,a.top+a.height/2]}}""")
        larguras = [q[0] for q in quadros["r"]]
        self.assertLess(larguras[0], .2 * larguras[2])
        self.assertLess(larguras[0], larguras[1])
        longe = [((x - quadros["a"][0]) ** 2 + (y - quadros["a"][1]) ** 2) ** .5 for _, x, y in quadros["r"]]
        self.assertLess(longe[0], .75 * longe[2])

    def test_o_balao_acompanha_a_janela(self):
        p = self.abrir()
        self.perguntar(LONGA)
        p.set_viewport_size(dict(width=900, height=640))
        p.wait_for_function("()=>{const q=document.querySelector('dialog.rt-fala').getBoundingClientRect();return q.right<=innerWidth-5&&q.bottom<=innerHeight-5}")
        self.dentro(p.evaluate(MEDIDA), 5)

    def test_na_copia_alterada_a_fala_funciona_igual(self):
        import radai_original
        self.abrir(css=radai_original.CSS)
        m = self.perguntar(CURTA)
        self.dentro(m, 5)
        self.p.keyboard.press("Enter")
        self.assertEqual(self.resposta(), ["nao", 0, "origem"])

    def test_o_ajudante_ficou_dez_por_cento_menor(self):
        for tela, antes in (((1440, 900), 121.6), ((1100, 500), 88), ((800, 300), 60.8)):
            with self.subTest(tela=tela):
                m = self.abrir(*tela).evaluate("()=>document.querySelector('.rt-launch').getBoundingClientRect().width")
                self.assertAlmostEqual(m / antes, .9, delta=.005)

    def com_barra(self, *tela, **modo):
        import radai_menu
        p = self.abrir(*tela, **modo)
        p.evaluate("h=>document.body.insertAdjacentHTML('afterbegin',h)", radai_menu.folha_do_trilho() + radai_menu.html("editor_contornos"))
        return p

    def barra(self, aberta):
        self.p.evaluate("v=>{const r=document.documentElement;v?r.setAttribute('data-trilho','aberto'):r.removeAttribute('data-trilho')}", aberta)

    def test_com_a_barra_recolhida_e_a_pagina_cheia_o_ajudante_cabe_nela(self):
        caixas = "s=>[...document.querySelectorAll(s)].filter(e=>e.getClientRects().length).map(e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]})"
        for tela in ((1366, 768), (1920, 1080), (1366, 620), (910, 512)):
            p = self.com_barra(*tela)
            p.evaluate("()=>document.body.insertAdjacentHTML('beforeend','<p style=\"position:fixed;inset:0;margin:0;z-index:0\">'+'texto da página '.repeat(4000)+'</p>')")
            for aberta in (False, True):
                with self.subTest(tela=tela, aberta=aberta):
                    self.barra(aberta)
                    p.evaluate("()=>dispatchEvent(new Event('resize'))")
                    if not aberta:
                        p.wait_for_function("()=>document.querySelector('.rt-launch').getBoundingClientRect().right<=document.querySelector('.radai-menu').getBoundingClientRect().right")
                    (x0, y0, x1, y1), = p.evaluate(caixas, ".rt-launch")
                    (b0, _, b1, _), = p.evaluate(caixas, ".radai-menu")
                    self.assertTrue(b0 <= x0 and x1 <= b1, (x0, x1, b1))

                    self.assertGreaterEqual(x1 - x0, 80 if aberta and not p.locator(".rt-menu-cheio").count() else 44)
                    if not aberta:
                        for i0, j0, i1, j1 in p.evaluate(caixas, ".radai-menu a"):
                            self.assertTrue(i1 <= x0 or i0 >= x1 or j1 <= y0 or j0 >= y1, "cobre um botão da barra")

    def test_o_balao_acompanha_o_ajudante_quando_a_barra_muda(self):
        for movimento in ("reduce", "no-preference"):
            p = self.com_barra(1366, 768, movimento=movimento)
            p.wait_for_timeout(700)
            self.perguntar(CURTA)
            for aberta in (True, False):
                with self.subTest(movimento=movimento, aberta=aberta):
                    self.barra(aberta)
                    p.wait_for_timeout(700)
                    m = p.evaluate(MEDIDA)
                    (x0, y0, x1, _), (p0, _, p1, _) = m["avatar"], m["ponta"]
                    self.assertGreaterEqual(x1 - x0, 80 if aberta else 44)
                    self.assertEqual(m["lado"], "acima", m)
                    self.assertLessEqual(m["balao"][3], y0, "o balão cobre o ajudante")
                    self.assertTrue(x0 <= (p0 + p1) / 2 <= x1, m)



ABERTA = "()=>{const b=document.querySelector('.rt-balao');return b&&b.querySelector('.rt-fala-texto').textContent.replace(/[\\u2068\\u2069]/g,'')}"
PONTO = "()=>document.querySelector('.rt-launch').classList.contains('rt-ponto')"
LIVRE = """()=>{const b=document.querySelector('.rt-fala').getBoundingClientRect();
 return b.left>=5&&b.top>=5&&b.right<=innerWidth-5&&b.bottom<=innerHeight-5&&[...document.querySelectorAll('.corte')].every(c=>{const r=c.getBoundingClientRect();
 return b.right<=r.left||b.left>=r.right||b.bottom<=r.top||b.top>=r.bottom})}"""


class Catalogo(Navegador):
    def setUp(self):
        self.vistas = self.cfg.with_name(radai_roteiro.ARQUIVO_FALAS)
        self.vistas.unlink(missing_ok=True)
        self.cfg.write_text("DICAS_AO_INICIAR=1\n", encoding="utf8")
        self.pt = json.loads((radai_roteiro.DATA / "falas-suite.json").read_text(encoding="utf8"))["textos"]["pt-BR"]
        self.texto = {i: t["texto"] for i, t in self.pt.items()}

    def abrir(self, rota, largura=1440, altura=900, lingua="pt-BR", relogio=True, antes="", espera=True, css=""):
        p = self.nav.new_page(viewport=dict(width=largura, height=altura), reduced_motion="reduce")
        self.addCleanup(p.close)
        p.set_default_timeout(8000)
        erros = []
        p.on("pageerror", lambda e: erros.append(str(e)))
        self.addCleanup(lambda: self.assertEqual(erros, []))
        p.add_init_script("localStorage.setItem('radai_idioma','%s');%s" % (lingua, antes))
        self.p, self.relogio = p, relogio
        if relogio:
            p.clock.install()
        self.ir(rota, espera)
        if css:
            p.add_style_tag(content=css)
        return p

    def ir(self, rota, espera=True):
        self.p.goto(self.base + rota + ("&" if "?" in rota else "?") + "tela=1")
        if espera:
            self.p.wait_for_selector(".rt-launch", state="attached")
            self.p.evaluate("fetch('/api/roteiro/falas').then(r=>r.text())")
            self.p.wait_for_function("radaiFala.dizer('nao.existe').then(()=>true)")

    def passar(self, ms):
        self.p.clock.run_for(ms)

    def aberta(self):
        return self.p.evaluate(ABERTA)

    def dizer(self, ident, valores=None, **opcoes):
        return self.p.evaluate("([i,v,o])=>radaiFala.dizer(i,v,o)", [ident, valores, opcoes])

    def pedir(self, ident, valores=None, **opcoes):
        self.p.evaluate("([i,v,o])=>{window.R='pendente';radaiFala.pedir(i,v,o).then(x=>{window.R=x===undefined?'nada':x},e=>{window.R='recusa'})}", [ident, valores, opcoes])
        self.p.wait_for_selector("dialog.rt-fala[open]")

    def resposta(self):
        self.p.wait_for_function("window.R!=='pendente'")
        return self.p.evaluate("window.R")

    def test_primeira_vez_abre_sozinha_uma_vez_e_nao_tira_o_foco(self):
        p = self.abrir("/lote")
        p.focus("#origem")
        self.passar(1200)
        self.assertIsNone(self.aberta())
        self.passar(900)
        self.assertEqual(self.aberta(), self.texto["tela.lote"])
        self.assertEqual(p.evaluate("[document.activeElement.id,document.querySelector('.rt-balao').getAttribute('role'),!!document.querySelector('dialog[open]')]"), ["origem", "status", False])
        self.passar(1000)
        p.evaluate("fetch('/api/roteiro/falas').then(r=>r.text())")
        self.assertFalse(self.vistas.exists())
        with p.expect_response("**/api/roteiro"):
            self.passar(1300)
        self.assertEqual(json.loads(self.vistas.read_text()), ["tela.lote"])
        self.ir("/lote")
        self.passar(6000)
        self.assertIsNone(self.aberta())

    def test_fechar_antes_de_dois_segundos_conta_como_vista_e_trocar_de_tela_nao(self):
        p = self.abrir("/lote")
        self.passar(2000)
        self.assertIsNotNone(self.aberta())
        self.ir("/vigia")
        self.assertFalse(self.vistas.exists())
        self.passar(2000)
        self.assertEqual(self.aberta(), self.texto["tela.vigia"])
        with p.expect_response("**/api/roteiro"):
            p.click(".rt-balao")
        self.assertIsNone(self.aberta())
        self.assertEqual(json.loads(self.vistas.read_text()), ["tela.vigia"])

    def test_sem_gravar_a_pagina_lembra_e_segue(self):
        p = self.abrir("/lote")
        with patch("radai_config._gravar_bytes", side_effect=PermissionError("sem escrita")):
            self.assertTrue(self.dizer("lote.fila_parada"))
            with p.expect_response("**/api/roteiro") as r:
                p.keyboard.press("Escape")
            self.assertEqual(r.value.status, 503)
        self.assertFalse(self.dizer("lote.fila_parada"))
        self.assertTrue(self.dizer("vigia.falta_iniciar"))
        self.ir("/lote")
        self.assertTrue(self.dizer("lote.fila_parada"))

    def test_boas_vindas_uma_por_abertura_e_aviso_a_cada_ocorrencia(self):
        self.abrir("/lote")
        self.assertTrue(self.dizer("fila.falta_memoria", ocorrencia="cartao-1"))
        self.passar(3000)
        self.assertEqual(self.aberta(), self.texto["fila.falta_memoria"])
        self.p.keyboard.press("Escape")
        self.passar(6000)
        self.assertIsNone(self.aberta())
        self.assertTrue(self.dizer("fila.em_espera", {"n": 3}, ocorrencia="causa"))
        self.p.keyboard.press("Escape")
        self.assertFalse(self.dizer("fila.em_espera", {"n": 3}, ocorrencia="causa"))
        self.ir("/lote")
        self.assertFalse(self.dizer("fila.falta_memoria", ocorrencia="cartao-1"))
        self.passar(2000)
        self.assertEqual(self.aberta(), self.texto["tela.lote"])
        self.assertTrue(self.dizer("fila.falta_memoria", ocorrencia="cartao-2"))
        self.assertEqual(self.aberta(), self.texto["fila.falta_memoria"])

    def test_ordem_de_quem_fala(self):
        p = self.abrir("/vigia")
        self.passar(2000)
        self.assertEqual(self.aberta(), self.texto["tela.vigia"])
        self.assertTrue(self.dizer("vigia.falta_iniciar"))
        self.assertEqual((self.aberta(), p.locator(".rt-balao").count()), (self.texto["vigia.falta_iniciar"], 1))
        self.assertFalse(self.dizer("lote.personalizado"))
        self.assertFalse(self.p.evaluate(PONTO))
        self.pedir("vigia.encerrar_turno")
        self.assertEqual((p.locator(".rt-balao").count(), p.locator(".rt-fala").count()), (0, 1))
        self.assertFalse(self.dizer("vigia.falta_iniciar"))
        self.assertEqual(p.locator(".rt-fala").count(), 1)
        p.keyboard.press("Escape")
        self.assertEqual(self.resposta(), "nada")
        self.ir("/vigia")
        self.assertTrue(self.dizer("vigia.falta_iniciar"))
        self.assertFalse(self.dizer("fila.falta_memoria", ocorrencia="x"))
        self.assertEqual(self.aberta(), self.texto["vigia.falta_iniciar"])

    def test_dicas_desligadas_calam_so_a_primeira_vez(self):
        self.cfg.write_text("DICAS_AO_INICIAR=0\n", encoding="utf8")
        self.abrir("/lote")
        self.passar(4000)
        self.assertIsNone(self.aberta())
        self.assertFalse(self.dizer("lote.personalizado"))
        self.assertFalse(self.p.evaluate(PONTO))
        self.assertTrue(self.dizer("fila.falta_memoria", ocorrencia="1"))
        self.pedir("lote.refazer_acabamento")
        self.p.keyboard.press("Enter")
        self.assertEqual(self.resposta(), "manter")

    def test_primeira_vez_espera_janela_campo_e_guia(self):
        p = self.abrir("/lote?campo=1")
        self.passar(4000)
        self.assertIsNone(self.aberta())
        p.evaluate("document.activeElement.blur();var d=document.createElement('dialog');document.body.append(d);d.showModal()")
        self.passar(4000)
        self.assertIsNone(self.aberta())
        p.evaluate("d.close()")
        self.passar(1000)
        self.assertIsNone(self.aberta())
        self.passar(1000)
        self.assertEqual(self.aberta(), self.texto["tela.lote"])
        self.ir("/vigia?campo=auto")
        self.passar(2000)
        self.assertEqual(self.aberta(), self.texto["tela.vigia"])
        self.ir("/bolus/gerar?campo=auto")
        p.keyboard.type("a")
        self.passar(4000)
        self.assertIsNone(self.aberta())

    def test_tempo_na_tela_e_pausa(self):
        p = self.abrir("/vigia")
        total = min(16, max(8, .06 * sum(len(self.pt["vigia.falta_iniciar"].get(k, "")) for k in ("texto", "detalhe"))))
        self.assertTrue(self.dizer("vigia.falta_iniciar"))
        self.passar(int(total * 1000) - 600)
        self.assertIsNotNone(self.aberta())
        self.passar(1200)
        self.assertIsNone(self.aberta())
        for pausa in ("p.hover('.rt-balao')", "p.focus('.rt-fala-x')"):
            self.assertTrue(self.dizer("vigia.falta_iniciar"))
            eval(pausa)
            self.passar(20000)
            self.assertIsNotNone(self.aberta(), pausa)
            p.mouse.move(1300, 20)
            p.focus("#origem")
            self.passar(17000)
            self.assertIsNone(self.aberta(), pausa)
        self.assertTrue(self.dizer("vigia.falhou", {"motivo": "x" * 400}))
        self.passar(60000)
        self.assertIsNotNone(self.aberta())
        p.click(".rt-fala-x")
        self.assertIsNone(self.aberta())

    def test_nao_cobre_a_imagem(self):
        for largura, altura in ((1366, 768), (1440, 900)):
            with self.subTest(tela=(largura, altura)):
                p = self.abrir("/contourlab/editor?corte=250,60,%d,%d" % (largura - 270, altura - 80), largura, altura)
                self.assertTrue(self.dizer("tela.editor"))
                self.assertTrue(p.evaluate(LIVRE))
                p.evaluate("document.querySelector('.corte').style.left='10px'")
                self.passar(600)
                self.assertIsNone(self.aberta())
                self.assertFalse(self.dizer("editor.rascunho"))
                self.assertTrue(p.evaluate(PONTO))
                self.assertEqual(p.locator(".rt-balao").count(), 0)
                self.pedir("editor.descartar")
                p.get_by_role("button", name=self.pt["editor.descartar"]["respostas"][1]).click()
                self.assertEqual(self.resposta(), "descartar")

    def test_avatar_coberto_ausente_ou_escondido(self):
        janela = "var d=document.createElement('dialog');d.style.cssText='width:95vw;height:95vh';document.body.append(d);d.showModal()"
        camada = "var d=document.createElement('div');d.style.cssText='position:fixed;inset:0;z-index:4000;background:#000a';document.body.append(d)"
        esconder = "localStorage.setItem('suite.ajudante.oculto','1')"
        for nome, rota, antes, ato in (("janela", "/lote", "", janela), ("camada", "/lote", "", camada), ("escondido", "/lote", esconder, ""), ("sem avatar", "/neuro", "", "")):
            with self.subTest(caso=nome):
                p = self.abrir(rota, antes=antes, espera=nome != "sem avatar")
                if ato:
                    p.evaluate(ato)
                self.assertFalse(self.dizer("vigia.falhou", {"motivo": "m"}))
                self.assertIsNone(self.aberta())
                self.pedir("neuro.sem_modelos")
                x, y, foco = p.evaluate("(()=>{const r=document.querySelector('.rt-fala').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2,document.activeElement.textContent]})()")
                self.assertAlmostEqual(x, 720, delta=2)
                self.assertAlmostEqual(y, 450, delta=2)
                self.assertEqual(foco, self.pt["neuro.sem_modelos"]["respostas"][1])
                p.keyboard.press("Enter")
                self.assertEqual(self.resposta(), "abrir")
        p = self.abrir("/lote")
        p.evaluate(janela)
        self.assertFalse(p.evaluate("()=>{const b=document.createElement('dialog');d.append(b);b.showModal();const r=radaiFala.falar(b);b.remove();return r}"))

    def test_a_janela_que_abre_depois_cala_a_fala(self):
        p = self.abrir("/lote")
        self.assertTrue(self.dizer("vigia.falta_iniciar"))
        p.evaluate("var d=document.createElement('dialog');document.body.append(d);d.showModal()")
        self.passar(600)
        self.assertIsNone(self.aberta())
        self.assertTrue(p.evaluate(PONTO))

    def test_sem_o_catalogo_a_pergunta_e_recusada(self):
        p = self.abrir("/neuro", espera=False)
        p.route("**/api/roteiro/falas?*", lambda r: r.fulfill(status=500, body=""))
        self.assertEqual(p.evaluate("radaiFala.pedir('editor.descartar').then(()=>'abriu',()=>'recusa')"), "recusa")
        self.assertFalse(self.dizer("vigia.falta_iniciar"))
        self.assertEqual(p.locator(".rt-fala").count(), 0)
        p.unroute("**/api/roteiro/falas?*")
        self.assertEqual(p.evaluate("radaiFala.pedir('nao.existe').then(()=>'abriu',()=>'recusa')"), "recusa")
        self.pedir("editor.descartar")
        p.keyboard.press("Enter")
        self.assertEqual(self.resposta(), "ficar")

    def test_lacunas_isoladas_e_lista_com_rolagem(self):
        itens = ["Série %02d — TC de tórax com contraste e reconstrução fina" % i for i in range(80)]
        for lingua, tela in (("pt-BR", (1366, 768)), ("pt-BR", (375, 667)), ("ar", (375, 667)), ("ar", (1440, 900))):
            with self.subTest(lingua=lingua, tela=tela):
                p = self.abrir("/lote", *tela, lingua=lingua)
                self.pedir("lote.refazer_series", {"n": 80, "arquivos": "RTSTRUCT_STUDY.dcm"}, itens=itens)
                m = p.evaluate("""()=>{const b=document.querySelector('.rt-fala'),r=b.getBoundingClientRect(),c=b.querySelector('.rt-fala-miolo');
                 return {dentro:r.left>=5&&r.top>=5&&r.right<=innerWidth-5&&r.bottom<=innerHeight-5,rola:(c.scrollTop=40,c.scrollTop)===40,itens:b.querySelectorAll('li').length,
                  botoes:[...b.querySelectorAll('.rt-fala-acoes button')].every(x=>{const q=x.getBoundingClientRect();return q.bottom<=r.bottom&&q.right<=r.right&&q.left>=r.left}),t:b.textContent}}""")
                self.assertTrue(m["dentro"] and m["rola"] and m["botoes"], m)
                self.assertEqual(m["itens"], 80)
                self.assertIn("\u206880\u2069", m["t"])
                self.assertIn("\u2068RTSTRUCT_STUDY.dcm\u2069", m["t"])
                p.locator(".rt-perigo").click()
                self.assertEqual(self.resposta(), "substituir")

    def test_painel_traz_a_fala_da_tela_e_o_ultimo_aviso(self):
        p = self.abrir("/lote?corte=0,0,1440,900")
        self.assertFalse(self.dizer("vigia.falhou", {"motivo": "disco cheio"}))
        self.assertTrue(p.evaluate(PONTO))
        with p.expect_response("**/api/roteiro"):
            p.click(".rt-launch")
        self.assertFalse(p.evaluate(PONTO))
        self.assertEqual(json.loads(self.vistas.read_text()), ["tela.lote"])
        partes = p.evaluate("[...document.querySelectorAll('.rt-help-fala')].map(e=>e.textContent.replace(/[\u2068\u2069]/g,''))")
        self.assertEqual(len(partes), 2)
        self.assertIn(self.texto["tela.lote"], partes[0])
        self.assertIn(self.texto["vigia.falhou"], partes[1])
        self.assertIn("disco cheio", partes[1])
        self.assertEqual(p.evaluate("[...document.querySelectorAll('.rt-help article>*')].map(e=>e.tagName).slice(0,5)"), ["DIV", "SECTION", "SECTION", "OL", "H3"])
        self.assertTrue(p.evaluate("()=>{const q=s=>document.querySelector(s).getBoundingClientRect();return q('.rt-hide').bottom<=q('.rt-help').bottom&&q('.rt-explicar').top>=q('.rt-help').top}"))
        self.assertEqual(p.locator(".rt-help .rt-actions button").all_inner_texts(), ["Explicar um botão", "Voltar à tela", "Ocultar Escudeiro"])

    def test_aviso_com_lista_e_botoes(self):
        aviso = """()=>radaiFala.dizer('vigia.falhou',{motivo:'m'},{itens:['um','dois'],acoes:[{texto:'Ver',ao:()=>{window.viu=(window.viu||0)+1}},{texto:'Entendi'}]})"""
        self.cfg.write_text("DICAS_AO_INICIAR=0\n", encoding="utf8")
        p = self.abrir("/vigia")
        p.focus("#origem")
        for vezes, ato in ((1, lambda: p.click(".rt-balao .rt-fala-acoes button >> nth=0")), (2, lambda: (p.focus(".rt-balao .rt-fala-acoes button"), p.keyboard.press("Enter"))),
                           (2, lambda: p.click(".rt-balao .rt-fala-acoes button >> nth=1")), (2, lambda: p.keyboard.press("Escape"))):
            p.focus("#origem")
            self.assertTrue(p.evaluate(aviso))
            self.assertEqual(p.evaluate("[document.activeElement.id,...[...document.querySelectorAll('.rt-balao li,.rt-balao button')].map(n=>n.textContent)]"),
                             ["origem", "um", "dois", "Ver", "Entendi", "×"])
            self.assertTrue(p.evaluate(LIVRE))
            ato()
            self.assertEqual([p.evaluate("window.viu"), p.locator(".rt-balao").count()], [vezes, 0])
        p.click(".rt-launch")
        self.assertEqual(p.locator(".rt-help-fala li").all_inner_texts(), ["um", "dois"])
        p.keyboard.press("Escape")

    def test_o_que_deixou_de_valer_sai_da_ajuda(self):
        p = self.abrir("/lote?corte=0,0,1440,900")
        self.assertFalse(self.dizer("vigia.falhou", {"motivo": "disco cheio"}))
        self.assertTrue(p.evaluate(PONTO))
        p.evaluate("radaiFala.calar('vigia.falta_iniciar')")
        self.assertTrue(p.evaluate(PONTO))
        p.evaluate("radaiFala.calar('vigia.falhou')")
        self.assertFalse(p.evaluate(PONTO))
        p.click(".rt-launch")
        self.assertEqual(p.locator(".rt-help-fala").count(), 1)

    def test_painel_abre_no_comeco_em_tela_pequena(self):
        p = self.abrir("/lote", 375, 560)
        self.dizer("fila.em_espera", {"n": 3}, ocorrencia="c")
        p.click(".rt-launch")
        self.assertEqual(p.evaluate("()=>{const h=document.querySelector('.rt-help');return [h.scrollTop,h.scrollHeight>h.clientHeight]}"), [0, True])

    def test_explicar_um_botao_nao_aciona(self):
        p = self.abrir("/lote")
        for alvo, ident in (("#radai_pipe_ini", "fila.iniciar"), ("#radai_pipe_pau", "fila.pausar"), ("#radai_pipe_can", "fila.cancelar"), ("#outro", None)):
            with self.subTest(alvo=alvo):
                p.click(".rt-launch")
                p.get_by_text("Explicar um botão", exact=True).click()
                caixa = p.locator(alvo).bounding_box()
                p.mouse.click(700, 500)
                self.assertEqual(p.locator(".rt-apontar").count(), 1)
                p.mouse.move(caixa["x"] + 9, caixa["y"] + 9)
                self.assertEqual(p.evaluate("document.querySelector('.rt-tour-target').id"), alvo[1:])
                p.mouse.click(caixa["x"] + caixa["width"] / 2, caixa["y"] + caixa["height"] / 2)
                self.assertEqual(self.aberta(), self.texto[ident] if ident else "Ainda não há explicação para este controle.")
                self.assertEqual(p.evaluate("[N,document.querySelectorAll('.rt-apontar,.rt-tour-target').length]"), [0, 0])
                self.passar(30000)
                self.assertIsNotNone(self.aberta())
                p.keyboard.press("Escape")
                self.assertIsNone(self.aberta())
        p.click("#radai_pipe_ini")
        self.assertEqual(p.evaluate("N"), 1)

    def test_explicar_pelo_teclado_e_sair_com_esc(self):
        p = self.abrir("/lote")
        p.click(".rt-launch")
        p.get_by_text("Explicar um botão", exact=True).click()
        p.keyboard.press("Escape")
        self.assertEqual((p.locator(".rt-apontar").count(), self.aberta()), (0, None))
        for tecla in ("Enter", " "):
            p.click(".rt-launch")
            p.get_by_text("Explicar um botão", exact=True).click()
            p.focus("#radai_pipe_ini")
            p.keyboard.press(tecla)
            self.assertEqual((self.aberta(), p.evaluate("N")), (self.texto["fila.iniciar"], 0))
        self.ir("/lote?corte=0,0,1000,900")
        p.click(".rt-launch")
        p.get_by_text("Explicar um botão", exact=True).click()
        p.focus("#radai_pipe_ini")
        p.keyboard.press("Enter")
        self.assertIn(self.texto["fila.iniciar"], p.locator(".rt-help-fala").first.inner_text())

    def test_enderecos_que_abrem_a_mesma_tela(self):
        telas = json.loads((radai_roteiro.DATA / "guias-telas.json").read_text(encoding="utf8"))
        p = self.abrir("/lote")
        for rota, chave in (("/neuro/?category=glioma", "/neuro/anatomia"), ("/nidus/projecao", "/neuro/nidus"), ("/ver", "/contourlab/editor"),
                            ("/ver?comparar=1", "/contourlab/editor"), ("/recon3d/anatomia?modo=vascular", "/recon3d/vascular"), ("/recon3d/anatomia", "/recon3d/anatomia"),
                            ("/contourlab/4d", "/contourlab/4d"), ("/lung/4d", "/contourlab/4d")):
            with self.subTest(rota=rota):
                if chave not in telas and rota == chave:
                    self.skipTest("guia ainda no endereço antigo")
                self.ir(rota)
                self.assertTrue(p.locator(".rt-launch").get_attribute("title").endswith(telas.get(chave, telas.get(rota))[0]))
                fala = next((i for i, f in radai_roteiro._falas()["falas"].items() if f["tela"] == chave and f.get("quando") == "abrir"), None)
                self.passar(2000)
                self.assertEqual(self.aberta(), fala and self.texto[fala])
                self.vistas.unlink(missing_ok=True)
        for rota in ("/", "/suite", "/neuro", "/neuro/", "/bolus", "/termos", "/estudo"):
            with self.subTest(rota=rota):
                pedidos = []
                p.on("request", lambda r: pedidos.append(r.url))
                self.ir(rota, espera=False)
                p.wait_for_load_state("networkidle")
                self.assertEqual(p.locator(".rt-launch").count(), 0)
                self.assertFalse([u for u in pedidos if u.endswith("/falas") or "/falas?" in u])

    def test_o_guia_segue_o_idioma_sem_recarregar_a_pagina(self):
        telas, _ = radai_roteiro._guias()
        nome, passo, pergunta = telas[CAMINHO][0], telas[CAMINHO][1], telas[CAMINHO][4]
        linguas = {"ar": {passo: "افتح السلسلة وتأكد من أن المستويات الثلاثة تعرض الحالة نفسها."}, "en": {passo: "Open the series."}}
        with patch("radai_roteiro._guias", return_value=(telas, linguas)):
            p = self.nav.new_page(viewport=dict(width=1440, height=900))
            self.addCleanup(p.close)
            p.goto(self.base + CAMINHO + "?tela=1")
            p.locator(".rt-launch").wait_for()
            p.evaluate("window.MARCA=1")
            ajuda = p.locator("#suite-page-help")
            for lingua, frase, lado in (("ar", linguas["ar"][passo], "rtl"), ("en", "Open the series.", "ltr"), ("fr", passo, "ltr")):
                with self.subTest(lingua=lingua):
                    p.evaluate("l=>{localStorage.setItem('radai_idioma',l);document.documentElement.lang=l}", lingua)
                    if not ajuda.count():
                        p.wait_for_timeout(300)
                        p.locator(".rt-launch").click()
                    p.locator("#suite-page-help li").filter(has_text=frase).wait_for()
                    self.assertEqual((ajuda.count(), ajuda.get_attribute("dir")), (1, lado))
                    self.assertIn(pergunta, ajuda.locator("summary").all_inner_texts()[0])
                    self.assertTrue(p.locator(".rt-launch").get_attribute("title").endswith(nome))
                    if ajuda.locator(".rt-help-fala").count():
                        falas = radai_roteiro.falas_na_lingua(lingua)
                        self.assertIn(ajuda.locator(".rt-help-fala p").first.inner_text(), [f["texto"] for f in falas.values()])
                    self.assertEqual(p.evaluate("window.MARCA"), 1)

    def test_passo_do_guia_leva_a_comparacao(self):
        p = self.abrir("/lote")
        p.evaluate("fetch('/api/roteiro/interface').then(r=>r.json()).then(d=>sessionStorage.setItem('suite.guia.passo',JSON.stringify({sessao:d.sessao,index:4,manual:true})))")
        p.wait_for_function("sessionStorage.getItem('suite.guia.passo')")
        p.reload()
        p.wait_for_url("**/contourlab/editor?comparar=1")
        p.wait_for_selector(".rt-tour[data-step='4']")

        p.click(".rt-next")
        p.wait_for_selector(".rt-tour[data-step='5']")

    def test_na_copia_alterada_o_ponto_e_a_fala_aparecem(self):
        import radai_original
        p = self.abrir("/lote", css=radai_original.CSS)
        self.assertTrue(self.dizer("vigia.falta_iniciar"))
        self.assertTrue(p.evaluate(LIVRE))
        self.assertEqual(p.evaluate("()=>{radaiFala.calar('outra');const a=!!document.querySelector('.rt-balao');radaiFala.calar('vigia.falta_iniciar');return [a,!!document.querySelector('.rt-balao')]}"), [True, False])


del Navegador


if __name__ == "__main__":
    unittest.main(verbosity=1)
