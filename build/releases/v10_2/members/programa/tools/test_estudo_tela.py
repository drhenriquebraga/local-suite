"""Estudo de caso na tela: escolha, 3D com os três planos juntos, modos, só leitura e exportação com tudo marcado."""
import io
import json
import os
import threading
import time
import unittest

import _componentes
import test_estudo_leitura as L
import radai_estudo_indice
import radai_estudo_modos as modos
import radai_phrases
from test_editor_cursor_ia_browser import _chromium

ED = "window.RadaiContourEditor.current()"


class Frases(unittest.TestCase):
    def test_modos_grupos_e_faltas_estao_nas_doze_linguas(self):
        tem = {radai_phrases.normalizar(l[0]): l for l in radai_phrases.TABELA}
        for texto in [g[1] for g in modos.GRUPOS] + [m["nome"] for m in modos.MODOS] + [m["falta"] for m in modos.MODOS if m.get("falta")]:
            with self.subTest(texto):
                self.assertEqual(len(tem[radai_phrases.normalizar(texto)]), 12)


class Tela(L.Base):
    def setUp(self):
        super().setUp()
        import uvicorn
        import radai_view
        from playwright.sync_api import sync_playwright
        radai_view.montar(self.app)
        servidor = uvicorn.Server(uvicorn.Config(self.app, host="127.0.0.1", port=0, log_level="error"))
        fio = threading.Thread(target=servidor.run, daemon=True)
        fio.start()
        while not servidor.started:
            time.sleep(.02)
        self.addCleanup(fio.join, 10)
        self.addCleanup(setattr, servidor, "should_exit", True)
        self.url = "http://127.0.0.1:%d" % servidor.servers[0].sockets[0].getsockname()[1]
        pw = sync_playwright().start()
        self.addCleanup(pw.stop)
        nav = pw.chromium.launch(executable_path=_chromium(), headless=True)
        self.addCleanup(nav.close)
        self.p = nav.new_page(viewport=dict(width=1440, height=900), reduced_motion="reduce")
        self.p.set_default_timeout(15000)
        self.erros = []
        self.p.on("pageerror", lambda e: self.erros.append(str(e)))
        self.caso = self.estudo(coracao=True, malhas=True)
        radai_estudo_indice.registrar(self.caso.uid, self.caso.pasta, "x", pid="PRONT778899", modalidade="CT", regioes=["torax"],
                                      modos=["anatomia"], estruturas=5, cortes=12)

    def abre_na_tela(self, modo="anatomia"):
        self.p.goto(self.url + "/estudo/caso?b=%s&modo=%s" % (self.caso.b, modo))
        self.p.wait_for_function("!document.querySelector('#ec_exportar').disabled")
        self.p.wait_for_selector(".ec-monta", state="hidden", timeout=40000)

    def a_vista(self, seletor):
        return self.p.locator(seletor).evaluate_all("l=>l.filter(x=>x.offsetWidth&&x.offsetHeight&&getComputedStyle(x).visibility!=='hidden').length")

    def test_a_escolha_mostra_o_caso_e_leva_a_ele(self):
        self.p.goto(self.url + "/estudo/caso")
        self.p.wait_for_selector("a.ec-cartao")
        self.assertIn("PRONT778899", self.p.inner_text("a.ec-cartao"))
        self.p.click("a.ec-cartao")
        self.p.wait_for_function("!document.querySelector('#ec_exportar').disabled")
        self.assertIn("b=", self.p.url)
        self.assertEqual(self.erros, [])

    def test_o_3d_e_os_tres_planos_juntos_sem_nada_de_edicao(self):
        self.abre_na_tela()
        self.assertEqual(self.a_vista(".rce-pane"), 4)
        self.assertEqual(self.p.get_attribute(".rce-pane[data-slot=main]", "data-plane"), "scene")
        self.assertEqual(self.p.locator(".rdt-toolbar [data-dicom-tool]").evaluate_all("l=>l.map(x=>x.dataset.dicomTool)"),
                         ["pointer", "pan", "measure", "window", "zoomIn", "zoomOut", "fit"])
        self.assertEqual(self.a_vista(".rce-edit-toggle,.rce-nv-toggle,.rce-head,.rce-rois"), 0)
        self.assertLessEqual(self.p.evaluate("document.documentElement.scrollWidth-innerWidth"), 0)
        self.p.click(".rce-pane[data-plane=axial] .rce-promote")
        self.assertEqual(self.p.get_attribute(".rce-pane[data-slot=main]", "data-plane"), "axial")
        self.assertEqual(self.a_vista(".rce-pane"), 4)
        self.assertEqual(self.erros, [])

    def test_modo_realce_e_esc(self):
        self.abre_na_tela("cardiaco")
        self.assertEqual(self.p.get_attribute(".ec-modos [aria-checked=true]", "data-modo"), "cardiaco")
        self.assertEqual(self.p.get_attribute(".ec-modos [data-modo=neuro]", "aria-disabled"), "true")
        self.p.click(".ec-modos [data-modo=vascular]")
        self.assertIn("modo=vascular", self.p.url)
        numero = self.p.evaluate(ED + ".session.rois.find(r=>r.name==='Liver_ai').id")
        self.p.evaluate("()=>[...document.querySelectorAll('.ec-nome')].find(b=>b.title==='Liver_ai').click()")
        self.assertIn("Liver_ai", self.p.inner_text(".ec-ficha"))
        self.assertEqual(self.p.evaluate("[...%s.lit]" % ED), [numero])
        self.p.keyboard.press("Escape")
        self.assertEqual(self.p.locator(".ec-ficha").count(), 0)
        self.assertEqual(self.erros, [])

    def test_a_ajuda_abre_com_a_figura_e_todo_controle_explicado_existe(self):
        self.abre_na_tela()
        with io.open(_componentes.fonte("app/data/falas-suite.json"), encoding="utf-8") as f:
            falas = json.load(f)["falas"]
        alvos = {i: f["alvo"] for i, f in falas.items() if f["tipo"] == "controle" and f["tela"] == "/estudo/caso"}
        self.assertEqual([i for i, a in alvos.items() if not self.p.locator(a).count()], [])
        figura = _componentes.fonte("app/data/ajuda-tasks/estudo-de-caso.webp")
        self.p.route("**/api/lote/ajuda/estudo-de-caso", lambda r: r.fulfill(path=figura, content_type="image/webp"))
        self.p.click("[data-tk-tela]")
        self.assertIn("três planos", self.p.inner_text(".ui-modal"))
        self.assertTrue(self.p.get_attribute(".ui-modal figure img", "src").endswith("/estudo-de-caso"))
        if os.environ.get("FOTO_DA_AJUDA"):
            self.p.wait_for_timeout(700)
            self.p.screenshot(path=os.environ["FOTO_DA_AJUDA"])
        self.assertEqual(self.erros, [])

    def test_exportar_abre_com_tudo_marcado_e_grava(self):
        self.abre_na_tela()
        antes = set(os.listdir(self.caso.pasta))
        self.p.click("#ec_exportar")
        marcas = ".ec-exp-lista label:not(.g) input"
        self.assertEqual(self.p.locator(marcas).evaluate_all("l=>l.map(x=>x.checked)"), [True] * 5)
        self.assertEqual(self.p.locator(marcas).evaluate_all("l=>l.filter(x=>x.disabled).length"), 1)
        self.p.get_by_role("button", name="Nenhuma").click()
        self.assertTrue(self.p.locator(".ec-exp button.pri").is_disabled())
        self.p.get_by_role("button", name="Todas").click()
        self.p.click(".ec-exp button.pri")
        self.p.wait_for_selector(".ec-exp .certo,.ec-exp .erro", timeout=60000)
        self.assertEqual(self.p.locator(".ec-exp .erro").count(), 0, self.p.inner_text(".ec-exp-pe"))
        novos = set(os.listdir(self.caso.pasta)) - antes
        self.assertTrue(any(n.startswith("RS_RadAI_ESTUDO_") for n in novos), novos)
        self.assertEqual(self.erros, [])


if __name__ == "__main__":
    unittest.main()
