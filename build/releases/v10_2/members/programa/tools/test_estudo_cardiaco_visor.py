"""O botão Estudo cardíaco no Click-AI STUDIO, com série, RTSTRUCT, rotas e WebGL de verdade."""
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
import _cleanup

os.environ.setdefault("RADAI_CALIB_DIR", _cleanup.temporaria("radai_estudo_calib_"))
import engine
import radai_contour_edit as nucleo
import radai_dicom_tools
import radai_estudo_cardiaco as estudo
import radai_prv_da
from radai_output import Saida
from test_editor_cursor_ia_browser import PAGINA, _chromium
from test_estudo_cardiaco import camaras_de_teste, serie_do_coracao


LEGENDA = ["Linha central da DA", "Miocárdio do VE", "Cavidade do VE", "Ventrículo direito", "Átrio esquerdo", "Aorta",
           "Artéria pulmonar"]
CORES = {k: cor for r, k, _f, cor in estudo.ESTRUTURAS if r in (1, 2, 3, 4, 6, 7)}

PONTOS = """([r,g,b,t])=>{const v=RadaiContourEditor.current().sceneViewer;v.draw();
 const c=document.querySelector('.rce-scene-stage canvas'),gl=c.getContext('webgl'),q=new Uint8Array(4*c.width*c.height);
 gl.readPixels(0,0,c.width,c.height,gl.RGBA,gl.UNSIGNED_BYTE,q);let n=0;
 for(let i=0;i<q.length;i+=4)if(Math.abs(q[i]-r)+Math.abs(q[i+1]-g)+Math.abs(q[i+2]-b)<t)n++;return n}"""


@unittest.skipUnless(_chromium(), "Chromium do Playwright ausente")
class Visor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import uvicorn
        from fastapi import FastAPI
        from fastapi.responses import HTMLResponse
        from playwright.sync_api import sync_playwright
        import radai_contour_edit_api
        import radai_languages
        temp = tempfile.TemporaryDirectory(prefix="estudo_visor_")
        cls.addClassCleanup(temp.cleanup)
        cls.serie = Path(temp.name) / "serie"
        cls.serie.mkdir()
        cam, peri = serie_do_coracao(cls.serie)
        import numpy as np
        import SimpleITK as sitk
        total = np.where(peri, 1, 0).astype(np.int16)
        total[cam == 6] = 2
        cruas = {"total_v3": engine.MasksCruas(total, {1: "heart", 2: "aorta"}),
                 "trunk_cavities": engine.MasksCruas(peri.astype(np.int16), {1: "pericardium"})}
        saida = Saida(engine, cls.serie, cls.serie, "RS_RadAI_teste.dcm", tasks=["total_v3"], modalidade="CT")
        # GUARDA: a vista dos pixels so vale enquanto a imagem existe.
        imagem = engine.load_sitk(str(cls.serie))
        with mock.patch.object(radai_prv_da, "_camaras_moose", camaras_de_teste(cam)):
            cls.rs = Path(saida.full_e_oar(cruas, modo="auto", regioes=("torax",), arcos_costais_moose=False, reto_jhu=False,
                                           volume_hu=sitk.GetArrayViewFromImage(imagem))["entregue"])
        cortes = sorted(p for p in cls.serie.glob("CT_*.dcm"))
        import pydicom
        cls.uid = str(pydicom.dcmread(cortes[0], stop_before_pixels=True).SeriesInstanceUID)
        cls.arquivo = Path(estudo.caminho(cls.serie, cls.uid))
        cls.copia = cls.arquivo.read_bytes()
        troca = mock.patch.object(nucleo, "resolve_ticket", lambda *_: (cls.serie, cls.uid, [str(p) for p in cortes]))
        troca.start()
        cls.addClassCleanup(troca.stop)
        app = FastAPI()
        radai_contour_edit_api.montar(app)
        app.get("/", response_class=HTMLResponse)(lambda: radai_dicom_tools.aplicar(PAGINA))
        servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
        fio = threading.Thread(target=servidor.run, daemon=True)
        fio.start()
        while not servidor.started:
            time.sleep(.02)
        cls.addClassCleanup(fio.join, 10)
        cls.addClassCleanup(setattr, servidor, "should_exit", True)
        cls.url = "http://127.0.0.1:%d/" % servidor.servers[0].sockets[0].getsockname()[1]
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.nav = pw.chromium.launch(executable_path=_chromium(), headless=True, args=["--enable-unsafe-swiftshader"])
        cls.addClassCleanup(cls.nav.close)

    def setUp(self):
        self.arquivo.write_bytes(self.copia)
        self.erros = []
        self.p = self.nav.new_page(viewport=dict(width=1500, height=950), locale="pt-BR", reduced_motion="reduce")
        self.addCleanup(self.p.close)
        self.addCleanup(lambda: [nucleo.close_session(k) for k in list(nucleo._SESSIONS)])
        self.p.on("pageerror", lambda e: self.erros.append(str(e)))
        self.pedidos = []
        self.p.on("request", lambda r: self.pedidos.append(r.url.rsplit("/", 1)[-1]))

    def abrir(self):
        self.p.goto(self.url)
        self.p.evaluate("rs=>{RadaiContourEditor.open({inlineRoot:document.getElementById('root'),b:'x'})}", "")
        self.p.wait_for_function("RadaiContourEditor.current()?.initialReady && !RadaiContourEditor.current().busy", timeout=30000)
        chave = self.p.evaluate("n=>RadaiContourEditor.current().session.rs_files.find(f=>f.name===n).id", self.rs.name)
        self.p.locator(".rce-side select").first.select_option(chave)
        self.p.wait_for_function("RadaiContourEditor.current().session.rois.length && !RadaiContourEditor.current().busy", timeout=30000)
        self.botao = self.p.get_by_role("button", name="Estudo cardíaco", exact=True)
        self.recon = self.p.get_by_role("button", name="Reconstrução 3D", exact=True)
        self.legenda = self.p.locator(".rce-legend")

    def abrir_estudo(self):
        self.botao.click()
        self.p.wait_for_function("RadaiContourEditor.current().study3d && RadaiContourEditor.current().sceneComplete", timeout=30000)

    def estilo(self):
        return self.p.locator(".rce-cam-style button[aria-pressed=true]").inner_text()

    def pontos(self, cor, folga=60):
        return self.p.evaluate(PONTOS, [*cor, folga])

    def test_abre_em_contornos_de_frente_com_as_estruturas_e_a_linha(self):
        self.abrir()
        self.assertEqual(self.p.locator(".rce-pane[data-plane=scene]").is_visible(), False)
        self.abrir_estudo()
        self.assertTrue(self.legenda.is_visible())
        self.assertEqual(self.legenda.locator("button").all_inner_texts(), LEGENDA)
        self.assertEqual(self.estilo(), "Contornos")
        self.assertEqual(self.p.locator(".rce-camera [data-view][aria-pressed=true]").inner_text(), "A")
        self.assertEqual(self.p.locator(".rce-pane[data-plane=scene] header span").first.inner_text(), "Estudo cardíaco")

        area = self.p.evaluate("(()=>{const c=document.querySelector('.rce-scene-stage canvas');return c.width*c.height})()")
        for chave, cor in CORES.items():
            n = self.pontos(cor)
            self.assertGreater(n, 60, chave)
            self.assertLess(n, .012 * area, chave)
        self.assertGreater(self.pontos(estudo.COR_DA_LINHA), 60)
        self.assertEqual(self.erros, [])

    def test_legenda_oculta_e_a_linha_volta_a_cada_abertura(self):
        self.abrir()
        self.abrir_estudo()
        linha = self.legenda.get_by_role("button", name="Linha central da DA")
        antes = self.pontos(estudo.COR_DA_LINHA)
        linha.click()
        self.assertEqual(linha.get_attribute("aria-pressed"), "false")
        self.assertLess(self.pontos(estudo.COR_DA_LINHA), antes * .1)
        self.botao.click()
        self.assertEqual(self.botao.get_attribute("aria-expanded"), "false")
        self.assertFalse(self.p.locator(".rce-pane[data-plane=scene]").is_visible())
        self.abrir_estudo()
        self.assertEqual(self.pontos(estudo.COR_DA_LINHA), antes)
        self.assertEqual(self.pedidos.count("cardiac-study"), 1, "o estudo já estava na memória da tela")

    def test_volumes_giro_e_troca_com_a_reconstrucao(self):
        self.abrir()
        self.abrir_estudo()
        self.p.get_by_role("button", name="Volumes", exact=True).click()
        self.assertEqual(self.estilo(), "Volumes")
        self.assertGreater(self.pontos(estudo.COR_DA_LINHA), 60, "a linha precisa ficar visível sobre as superfícies")
        self.p.get_by_role("button", name="Contornos", exact=True).click()
        antes = self.pontos(estudo.ESTRUTURAS[0][3])
        caixa = self.p.locator(".rce-scene-stage canvas").bounding_box()
        self.p.mouse.move(caixa["x"] + 300, caixa["y"] + 300)
        self.p.mouse.down()
        self.p.mouse.move(caixa["x"] + 420, caixa["y"] + 340, steps=4)
        self.p.mouse.up()
        self.assertNotEqual(self.p.locator(".rce-cam-angle output").first.inner_text(), "LAO 0°")
        self.assertNotEqual(self.pontos(estudo.ESTRUTURAS[0][3]), antes, "girar muda os contornos")

        self.recon.click()
        self.p.locator('.rce-scene-refresh').click()
        self.p.wait_for_function("!RadaiContourEditor.current().study3d && RadaiContourEditor.current().sceneComplete", timeout=30000)
        self.assertEqual((self.estilo(), self.legenda.is_visible()), ("Volumes", False))
        self.assertEqual(self.botao.get_attribute("aria-expanded"), "false")
        self.assertEqual(self.p.locator(".rce-pane[data-plane=scene] header span").first.inner_text(), "Estruturas 3D")
        nomes = self.p.evaluate("RadaiContourEditor.current().session.rois.map(r=>r.name)")
        self.assertTrue({"Heart_ai", "PRV_DA_ai"} <= set(nomes))
        self.p.get_by_role("button", name="Contornos", exact=True).click()
        self.assertEqual(self.estilo(), "Contornos")
        self.abrir_estudo()
        self.recon.click()
        self.p.wait_for_function("!RadaiContourEditor.current().study3d && RadaiContourEditor.current().sceneComplete", timeout=30000)
        self.assertEqual(self.estilo(), "Contornos", "a escolha da reconstrução ficou guardada")
        self.assertEqual(self.erros, [])

    def test_sem_arquivo_nao_ha_botao_e_arquivo_ruim_avisa(self):
        self.arquivo.write_bytes(b"estragado")
        self.abrir()
        self.botao.click()
        aviso = self.p.locator(".rce-scene-message")
        self.p.wait_for_function("document.querySelector('.rce-scene-message').textContent.includes('Não foi possível')", timeout=15000)
        self.assertEqual(aviso.inner_text(), "Não foi possível abrir o estudo cardíaco desta série.")
        self.arquivo.write_bytes(self.copia)
        self.p.get_by_role("button", name="Atualizar 3D", exact=True).click()
        self.p.wait_for_function("RadaiContourEditor.current().sceneComplete", timeout=30000)
        self.assertEqual(len(self.legenda.locator("button").all()), len(LEGENDA))
        self.p.evaluate("RadaiContourEditor.current().close()")
        self.arquivo.unlink()
        self.abrir()
        self.assertFalse(self.botao.is_visible())
        self.assertTrue(self.recon.is_visible())


if __name__ == "__main__":
    unittest.main(verbosity=2)
