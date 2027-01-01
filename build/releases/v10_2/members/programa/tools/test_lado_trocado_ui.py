"""O aviso de lado na tela: ícone no cartão, frase no detalhe e na lista do sino, no painel de verdade."""
import os
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
from test_editor_cursor_ia_browser import _chromium
import test_pulmao_sem_plugin

LINGUAS = ("pt-BR", "en", "es", "de", "fr", "it", "pl", "ja", "zh-CN", "ar", "ko", "bn")
FRASE = "Conferir o lado: \u2068Kidney_L_ai\u2069 e \u2068Kidney_R_ai\u2069"
PAR = {"tipo": "par", "nomes": ["Kidney_L_ai", "Kidney_R_ai"], "mm": 52.0}
MUITOS = [PAR] + [{"tipo": "par", "nomes": ["Rib_%d_L_ai" % n, "Rib_%d_R_ai" % n], "mm": 90.0} for n in range(1, 6)]
FIGADO = {"tipo": "figado", "nomes": ["Liver_ai", "Spleen_ai"], "mm": 120.0}
CAIXA = "e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]}"
FOCO = "document.activeElement.id||document.activeElement.className"


@unittest.skipUnless(_chromium(), "Chromium do Playwright ausente")
class Tela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import uvicorn
        from playwright.sync_api import sync_playwright
        Painel = test_pulmao_sem_plugin.PainelComPastaAntiga
        Painel.setUpClass()
        cls.addClassCleanup(Painel.doClassCleanups)
        cls.raiz = Painel.raiz
        global F, Q
        import radai_queue as Q
        import radai_queue_state as F
        servidor = uvicorn.Server(uvicorn.Config(Painel.vigia.app, host="127.0.0.1", port=0, log_level="error", lifespan="off"))
        fio = threading.Thread(target=servidor.run, daemon=True)
        fio.start()
        while not servidor.started:
            time.sleep(.05)
        cls.addClassCleanup(fio.join, 10)
        cls.addClassCleanup(setattr, servidor, "should_exit", True)
        cls.url = "http://127.0.0.1:%d/lote" % servidor.servers[0].sockets[0].getsockname()[1]
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.nav = pw.chromium.launch(executable_path=_chromium(), headless=True)
        cls.addClassCleanup(cls.nav.close)

    def setUp(self):
        import radai_models
        real = radai_models.estado_do_modelo
        pesos = patch.object(radai_models, "estado_do_modelo", side_effect=lambda m, *a, **k: dict(real(m, *a, **k), instalado=True))
        pesos.start()
        self.addCleanup(pesos.stop)
        with F._TRAVA:
            del F._CARDS[:]
        agora = time.time()
        for n, (rotulo, lados, estado) in enumerate((("TC de tórax · 120 cortes", None, Q.PRONTO), ("RM de pelve · 40 cortes", None, Q.PARCIAL),
                                                    ("TC de abdome · 210 cortes", [PAR], Q.PRONTO))):
            uid = "1.2.840.99.%d" % n
            F.enfileirar([{"uid": uid, "rotulo": rotulo, "pasta": str(self.raiz)}], origem=Q.RODAR_AGORA)
            with patch.object(F, "_agora", return_value=agora - 600 + n * 60):
                F.marcar(uid, estado, lados=lados)

    def abrir(self, lingua="pt-BR", largura=1366, altura=768, fila=True):
        c = self.nav.new_context(viewport=dict(width=largura, height=altura), locale=lingua, reduced_motion="reduce")
        self.addCleanup(c.close)
        c.add_init_script("if(!localStorage.getItem('radai_idioma')){localStorage.setItem('radai_idioma','%s');localStorage.setItem('radai-lang','%s')}" % (lingua, lingua))
        p = c.new_page()
        p.set_default_timeout(10000)
        self.erros = []
        p.on("pageerror", lambda e: self.erros.append(str(e)))
        self.addCleanup(lambda: self.assertEqual(self.erros, []))
        p.goto(self.url, wait_until="load")
        if fila:
            p.evaluate("radaiFilaAbrir()")
            p.wait_for_selector("#radai_fila .cd-lado")
        return p

    def test_icone_no_cartao_por_foco_ponteiro_e_toque(self):
        p = self.abrir()
        self.assertEqual(p.locator("#radai_fila .cd").count(), 3)
        self.assertEqual(p.locator("#radai_fila .cd-lado").count(), 1)
        com = p.locator("#radai_fila .cd.com-lado")
        self.assertEqual(com.locator(".cd-rot > .ui-feito").inner_text(), "\u2713")
        self.assertEqual(com.evaluate("e=>getComputedStyle(e).opacity"), "1")
        bt, balao = p.locator(".cd-lado"), p.locator(".ui-balao-flutuante")
        self.assertEqual(bt.get_attribute("aria-label"), FRASE)
        self.assertEqual(balao.count(), 0)
        for abrir in (bt.focus, bt.hover, bt.click):
            p.mouse.move(5, 400)
            p.evaluate("document.activeElement.blur()")
            p.keyboard.press("Escape")
            balao.wait_for(state="detached")
            abrir()
            balao.wait_for()
            self.assertEqual(balao.inner_text(), FRASE)
            x0, y0, x1, y1 = balao.evaluate(CAIXA)
            self.assertTrue(x0 >= 0 and y0 >= 0 and x1 <= 1366 and y1 <= 768, (x0, y0, x1, y1))
        p.evaluate("radaiFilaCarregar()")
        p.wait_for_timeout(700)
        self.assertEqual(balao.count(), 1, "a repintura da fila não fecha o balão")
        self.assertIn("cd-lado", p.evaluate(FOCO))

    def test_foco_que_rola_a_pagina_mantem_a_frase(self):
        p = self.abrir(largura=1024)
        bt, balao = p.locator(".cd-lado"), p.locator(".ui-balao-flutuante")
        self.assertGreater(bt.evaluate(CAIXA)[1], 768, "o cartão começa fora da janela")
        bt.focus()
        p.wait_for_timeout(500)
        self.assertEqual(balao.inner_text(), FRASE)
        x0, y0, x1, y1 = balao.evaluate(CAIXA)
        self.assertTrue(x0 >= 0 and y0 >= 0 and x1 <= 1024 and y1 <= 768, (x0, y0, x1, y1))

    def test_frase_inteira_no_detalhe_e_na_recarga(self):
        with F._TRAVA:
            next(c for c in F._CARDS if c.get("lados"))["lados"] = MUITOS + [FIGADO]
        p = self.abrir()
        curta = p.locator(".cd-lado").get_attribute("aria-label")
        self.assertIn("Rib_2_R_ai\u2069 +3", curta)
        self.assertNotIn("Rib_5", curta)
        p.reload(wait_until="load")
        p.evaluate("radaiFilaAbrir()")
        p.locator(".cd.com-lado .ui-mais").click()
        texto = p.locator(".cd-lado-frase").inner_text()
        for parte in ("Kidney_R_ai", "Rib_5_R_ai", "situs inversus"):
            self.assertIn(parte, texto)

    def test_o_aviso_de_lado_fica_em_atencao_na_lista_do_sino(self):
        p = self.abrir()
        sino = p.locator("#ui-sino")
        p.wait_for_selector("#ui-sino .ui-ponto")
        self.assertIn("Atenção: 2", sino.get_attribute("aria-label"))
        sino.click()
        item = p.locator(".ui-avisos li", has_text="TC de abdome")
        item.wait_for()
        self.assertEqual(item.locator("xpath=../preceding-sibling::h3[1]").inner_text(), "Atenção")
        self.assertIn(FRASE, item.inner_text())
        self.assertEqual(item.locator(".ic .ui-ic").count(), 1)
        self.assertEqual(sino.locator(".ui-ponto").count(), 0, "abrir marca como visto")
        item.locator("text=Ver na fila").click()
        p.locator(".cd-lado-frase").wait_for()
        p.reload(wait_until="load")
        p.evaluate("radaiFilaAbrir()")
        p.wait_for_selector("#radai_fila .cd-lado")
        p.wait_for_function("/Atenção: 2/.test(document.getElementById('ui-sino').title)")
        self.assertEqual(sino.locator(".ui-ponto").count(), 0, "o visto fica guardado")

    def test_barra_recolhida_ainda_mostra_o_ponto(self):
        p = self.abrir(fila=False)
        p.evaluate("window.uiDireita('1')")
        p.reload(wait_until="load")
        p.wait_for_selector("#ui-sino .ui-ponto", timeout=8000)
        p.locator("#ui-sino").click()
        p.locator(".ui-avisos li", has_text="TC de abdome").locator("text=Ver na fila").click()
        p.locator(".cd-lado-frase").wait_for()

    def test_a_frase_do_windows_diz_com_aviso(self):
        p = self.abrir()
        p.evaluate("""()=>{window.AVISOS=[];window.Notification=function(t,o){AVISOS.push(o.body)};Notification.permission='granted';
          const c=(e,l)=>({cards:[{id:'n'+l,uid:'9.9.'+l,tipo:'serie',estado:e,lados:l?[{tipo:'par',nomes:['A','B'],mm:9}]:undefined}]});
          for(const l of [1,0]){radaiAvisosDaFila(c('rodando',l));radaiAvisosDaFila(c('pronto',l))}}""")
        com, sem = p.evaluate("AVISOS")
        self.assertIn("RTSTRUCT entregue com aviso. O que conferir está no cartão da fila.", com)
        self.assertTrue(sem.endswith("RTSTRUCT entregue."), sem)

    def test_doze_linguas(self):
        vistos = set()
        for lingua in LINGUAS:
            with self.subTest(lingua=lingua):
                p = self.abrir(lingua)
                frase = p.locator(".cd-lado").get_attribute("aria-label")
                self.assertIn("Kidney_L_ai", frase)
                p.wait_for_selector("#ui-sino .ui-ponto")
                rotulo = p.locator("#ui-sino").get_attribute("aria-label")
                if lingua != "pt-BR":
                    self.assertNotIn("Conferir", frase)
                    self.assertNotIn("Avisos novos", rotulo)
                vistos.add((frase, rotulo))
                p.context.close()
        self.assertEqual(len(vistos), 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
