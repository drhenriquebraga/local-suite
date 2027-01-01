"""Copiar o contorno para o corte vizinho no navegador, com série, RTSTRUCT e rotas de verdade."""
import os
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

os.environ.setdefault("RADAI_CALIB_DIR", _cleanup.temporaria("radai_copiar_calib_"))
import numpy as np
import pydicom

import radai_contour_edit as nucleo
import radai_dicom_tools
import radai_nv_click
import radai_thumbnail
from radai_contour_edit_i18n import LANGUAGES, TEXT
from test_copiar_contorno import PLANOS, corte, serie
from test_editor_cursor_ia_browser import PAGINA, _chromium

FORMA = (40, 96, 96)
E = "RadaiContourEditor.current()"
PASSO = {"axial": 1, "coronal": -1, "sagittal": -1}
ATRASO = """([alvo,ms])=>{const f=window.fetch;window.fetch=async(u,o)=>{
 if(String(u).includes(alvo))await new Promise(r=>setTimeout(r,ms));return f(u,o)}}"""
UP, DOWN = '[data-dicom-tool="copyUp"]', '[data-dicom-tool="copyDown"]'
# GUARDA: palavra partida entre duas linhas; japonês e chinês quebram dentro da frase por regra da escrita.
PARTIDAS = """box=>{const out=[],w=document.createTreeWalker(box,NodeFilter.SHOW_TEXT);
 while(w.nextNode()){const n=w.currentNode;for(const m of n.data.matchAll(/\\S+/g)){const r=document.createRange();
  r.setStart(n,m.index);r.setEnd(n,m.index+m[0].length);if(new Set([...r.getClientRects()].map(c=>Math.round(c.top))).size>1)out.push(m[0]);}}
 return out}"""


def coracao():
    z, y, x = np.ogrid[:40, :96, :96]
    return ((z - 18.8) / 8.4) ** 2 + ((y - 50) / 15) ** 2 + ((x - 54) / 19) ** 2 <= 1


def imagem():
    z, y, x = np.ogrid[:40, :96, :96]
    hu = np.full(FORMA, -1000.)
    hu[np.broadcast_to(((y - 48) / 36) ** 2 + ((x - 48) / 44) ** 2 <= 1, FORMA)] = 20
    for lado in (24, 73):
        hu[np.broadcast_to(((y - 46) / 24) ** 2 + ((x - lado) / 14) ** 2 <= 1, FORMA)] = -780
    hu[coracao()] = 55
    hu[np.broadcast_to(((y - 74) / 6) ** 2 + ((x - 48) / 8) ** 2 <= 1, FORMA)] = 380
    return hu + np.random.default_rng(1).normal(0, 9, FORMA)


class Estudio(unittest.TestCase):
    """O editor aberto numa série de verdade, com os gestos que os testes repetem."""
    movimento = "reduce"

    @classmethod
    def setUpClass(cls):
        import uvicorn
        from fastapi import FastAPI, Request
        from fastapi.responses import HTMLResponse
        from playwright.sync_api import sync_playwright
        import radai_contour_edit_api
        temp = tempfile.TemporaryDirectory(prefix="copiar_tela_")
        cls.addClassCleanup(temp.cleanup)
        cls.pasta = Path(temp.name)
        cls.uid, arquivos = serie(temp.name, FORMA, (3., 2.5, 2.5), pixels=imagem())
        s = nucleo.Session(cls.pasta, cls.uid, arquivos)
        for n, nome, cor in ((1, "Heart_ai", [255, 70, 70]), (2, "Lung_L_ai", [70, 170, 255]), (3, "Clip_ai", [250, 210, 80])):
            s.new_roi(nome, cor)
        s.mask(1)[:] = coracao()
        s.mask(2)[12:28, 40:52, 66:80] = True
        s.mask(3)[18:22, 70:78, 40:56] = True
        for n in (1, 2, 3):
            s.bump(n)
        rs = cls.pasta / s.save()["basename"]
        # GUARDA: a terceira estrutura fica entre os cortes, para o editor só a mostrar.
        ds = pydicom.dcmread(rs)
        for c in ds.ROIContourSequence[2].ContourSequence:
            c.ContourData = [float(v) + (1.4 if i % 3 == 2 else 0) for i, v in enumerate(c.ContourData)]
        ds.save_as(rs)
        cls.rs = rs.name
        # GUARDA: só o catálogo do Click AI é simulado, porque depende do aceite de termos da estação.
        for nome, valor in (("catalog", lambda *_: dict(labels=[dict(id=5, name="Liver", roi="Liver_ai", group="anatomy")])), ("templates", lambda *_: [])):
            troca = mock.patch.object(radai_nv_click, nome, valor)
            troca.start()
            cls.addClassCleanup(troca.stop)
        app = FastAPI()
        radai_contour_edit_api.montar(app)

        @app.get("/", response_class=HTMLResponse)
        def pagina(request: Request):
            lingua = request.query_params.get("l", "pt-BR")
            return radai_dicom_tools.aplicar(PAGINA.replace('lang="pt-BR"', 'lang="%s" dir="%s"' % (lingua, "rtl" if lingua == "ar" else "ltr")))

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
        cls.nav = pw.chromium.launch(executable_path=_chromium(), headless=True)
        cls.addClassCleanup(cls.nav.close)

    def abrir(self, lingua="pt-BR", janela=False, largura=1500, altura=950, com_rs=True):
        self.fechar()
        self.p = self.nav.new_page(viewport=dict(width=largura, height=altura), reduced_motion=self.movimento)
        self.p.set_default_timeout(8000)
        self.erros, self.pedidos = [], []
        self.p.on("pageerror", lambda e: self.erros.append(str(e)))
        self.p.on("request", lambda r: self.pedidos.append(r.url.rsplit("/", 1)[-1]))
        self.p.goto(self.url + "?l=" + lingua)
        self.p.evaluate("([b,rs,janela])=>{RadaiContourEditor.open({inlineRoot:janela?null:document.getElementById('root'),b,rs})}",
                        [radai_thumbnail.bilhete(str(self.pasta), self.uid), self.rs if com_rs else "", janela])
        self.p.wait_for_function(E + "?.initialReady && !%s.busy && !%s.toolbar.element.querySelector('.rce-nv-toggle').disabled" % (E, E), timeout=15000)
        if com_rs:
            self.bits(1)
        self.s = next(iter(nucleo._SESSIONS.values()))

    def fechar(self):
        if getattr(self, "p", None):
            self.p.close()
            self.p = None
        for k in list(nucleo._SESSIONS):
            nucleo.close_session(k)

    def tearDown(self):
        erros = getattr(self, "erros", [])
        self.fechar()
        self.assertEqual(erros, [])

    def bits(self, roi):
        self.p.wait_for_function("n=>{const E=%s;return E.bits.get(n)?.geometry===E.session.rois.find(r=>r.id===n).geometry}" % E, arg=roi)

    def livre(self):
        self.p.wait_for_function("!%s.busy" % E)

    def perguntar(self, indice=20, tecla="ArrowUp"):
        self.ir("axial", indice)
        self.p.keyboard.press("Control+" + tecla)
        self.p.wait_for_selector(".rce-copy-ask")

    def ir(self, plano, indice, zoom=None):
        self.p.evaluate("([k,i,z])=>{const E=%s,p=E.planes[k];if(z){p.zoom=z;p.pan=[11,-7]}p.range.value=i;"
                        "p.range.dispatchEvent(new Event('input',{bubbles:true}))}" % E, [plano, indice, zoom])

    def plano(self, plano):
        return self.p.evaluate("k=>{const p=%s.planes[k];return {i:p.index,z:p.zoom,pan:p.pan,n:p.n,txt:p.count.textContent,barra:Number(p.range.value)}}" % E, plano)

    def ativar(self, plano):
        """Põe o plano na posição principal, como a pessoa faz pelo botão de ampliar."""
        painel = self.p.locator('.rce-pane[data-plane="%s"]' % plano)
        if painel.get_attribute("data-slot") != "main":
            painel.locator(".rce-promote").click()
        self.assertEqual(self.p.evaluate(E + ".active"), plano)

    def meio(self, plano):
        c = self.p.locator('.rce-pane[data-plane="%s"] canvas' % plano).bounding_box()
        return c["x"] + c["width"] / 2, c["y"] + c["height"] / 2

    def rodar(self, plano, para_cima):
        self.p.mouse.move(*self.meio(plano))
        self.p.mouse.wheel(0, -100 if para_cima else 100)
        self.p.wait_for_timeout(60)

    def estado(self):
        return self.p.locator(".rce-main>.rce-status").inner_text()

    def esperar_estado(self, trecho):
        self.p.wait_for_function("t=>document.querySelector('.rce-main>.rce-status').textContent.includes(t)", arg=trecho)
        self.livre()

    def mascara(self):
        return self.s.mask(1).copy()

    def branco(self, plano):
        """Pontos do tracejado branco no visor."""
        return self.p.evaluate("k=>{const c=%s.planes[k].canvas,d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let n=0;"
                               "for(let i=0;i<d.length;i+=4)if(d[i]>250&&d[i+1]>250&&d[i+2]>250)n++;return n}" % E, plano)


@unittest.skipUnless(_chromium(), "Chromium do Playwright ausente")
class Tela(Estudio):
    def test_botoes_ao_lado_de_interpolar_com_o_lado_do_paciente_na_dica(self):
        self.abrir()
        ordem = self.p.evaluate("[...document.querySelectorAll('.rdt-toolbar [data-dicom-tool]')].map(b=>b.dataset.dicomTool)")
        i = ordem.index("interpolate")
        self.assertEqual(ordem[i:i + 4], ["interpolate", "copyUp", "copyDown", "undo"])
        self.assertEqual(self.p.locator('[data-dicom-tool="undo"]').get_attribute("aria-label"), "Desfazer")
        self.assertIn("Diâmetro", self.p.locator(".rdt-size input").get_attribute("aria-label"))
        espera = {"axial": ("acima (cranial)", "abaixo (caudal)"), "coronal": ("à frente (anterior)", "atrás (posterior)"),
                  "sagittal": ("à direita do paciente", "à esquerda do paciente")}
        for plano, (cima, baixo) in espera.items():
            self.ativar(plano)
            for botao, lado, seta in ((UP, cima, "Ctrl+↑"), (DOWN, baixo, "Ctrl+↓")):
                dica = self.p.locator(botao).get_attribute("aria-label")
                self.assertIn("corte " + lado, dica)
                self.assertIn(seta, dica)
                self.assertEqual(self.p.locator(botao + " .rdt-tip").text_content(), dica)

    def test_direcao_da_rodinha_nos_tres_planos_com_o_mesmo_zoom(self):
        self.abrir()
        for plano, eixo in PLANOS.items():
            self.ativar(plano)
            meio = self.plano(plano)["n"] // 2
            for cima in (True, False):
                for atalho in (False, True):
                    with self.subTest(plano=plano, cima=cima, atalho=atalho):
                        self.ir(plano, meio)
                        self.rodar(plano, cima)
                        destino = self.plano(plano)["i"]
                        # GUARDA: o índice cresce para a cabeça, para as costas e para a esquerda do paciente; a dica promete o lado.
                        self.assertEqual(destino - meio, PASSO[plano] if cima else -PASSO[plano])
                        self.ir(plano, meio, 2.2)
                        antes, visto, outra = self.mascara(), self.plano(plano), self.s.mask(2).copy()
                        if atalho:
                            self.p.keyboard.press("Control+ArrowUp" if cima else "Control+ArrowDown")
                        else:
                            self.p.locator(UP if cima else DOWN).click()
                        self.p.wait_for_selector(".rce-copy-ask")
                        tracejado = [nucleo._polygons(np.flipud(corte(antes, plano, k)) if eixo else corte(antes, plano, k)) for k in (meio, destino)]
                        self.assertNotEqual(*tracejado)
                        self.assertEqual(self.p.evaluate("[%s.copying.plane,%s.copying.polygons]" % (E, E)), [plano, tracejado[0]])
                        self.p.get_by_role("button", name="Substituir", exact=True).click()
                        self.esperar_estado("corte %d para o corte %d" % (meio + 1, destino + 1))
                        depois = self.plano(plano)
                        self.assertEqual((depois["i"], depois["barra"], depois["z"], depois["pan"]), (destino, destino, visto["z"], visto["pan"]))
                        esperado = antes.copy()
                        corte(esperado, plano, destino)[:] = corte(antes, plano, meio)
                        np.testing.assert_array_equal(self.mascara(), esperado)
                        np.testing.assert_array_equal(self.s.mask(2), outra)
                        self.p.locator('[data-dicom-tool="undo"]').click()
                        self.livre()
                        np.testing.assert_array_equal(self.mascara(), antes)

    def test_sequencia_em_cortes_livres_sem_pergunta_e_um_desfazer_por_copia(self):
        self.abrir()
        topo = int(np.flatnonzero(self.s.mask(1).any(axis=(1, 2)))[-1])
        self.ir("axial", topo)
        antes, inicio = [self.mascara()], self.s.revision
        for n in range(1, 4):
            self.p.keyboard.press("Control+ArrowUp")
            self.esperar_estado("para o corte %d." % (topo + n + 1))
            antes.append(self.mascara())
            np.testing.assert_array_equal(antes[-1][topo + n], antes[0][topo])
        self.assertEqual(self.p.locator(".rce-copy-ask").count(), 0)
        self.bits(1)
        self.assertTrue(self.p.evaluate(E + ".planes.axial.layers.find(l=>l.roi===1).polygons.length"))
        for n in (2, 1, 0):
            self.p.locator('[data-dicom-tool="undo"]').click()
            self.p.wait_for_function("n=>{const s=%s.session;return !%s.busy&&s.can_undo===(n>0)&&s.revision===%d+%d-n}" % (E, E, inicio, 6), arg=n)
            np.testing.assert_array_equal(self.mascara(), antes[n])

    def test_pergunta_mostra_o_destino_e_cada_resposta_faz_o_que_diz(self):
        self.abrir()
        self.ir("axial", 24, 1.5)
        antes, visto = self.mascara(), self.plano("axial")
        self.assertFalse(np.array_equal(antes[24], antes[23]))
        rev, limpo = self.s.revision, self.branco("axial")

        def perguntar():
            self.p.locator(DOWN).click()
            self.p.wait_for_function(E + ".copying?.polygons.length")
            caixa = self.p.locator(".rce-copy-ask")
            self.assertEqual(self.p.evaluate("document.activeElement.textContent"), "Cancelar")
            self.assertEqual(caixa.locator("button").all_inner_texts(), ["Substituir", "Somar", "Cancelar"])
            texto = caixa.inner_text()
            self.assertIn("Heart_ai", texto)
            self.assertIn("corte 24 ", texto)
            self.assertEqual(self.plano("axial")["i"], 23)
            self.assertTrue(self.p.evaluate(E + ".planes.axial.layers.find(l=>l.roi===1).polygons.length"))
            self.assertGreater(self.branco("axial"), limpo + 60)
            np.testing.assert_array_equal(self.mascara(), antes)

        def voltou():
            self.assertEqual(self.p.locator(".rce-copy-ask").count(), 0)
            self.assertEqual(self.plano("axial"), visto)
            self.assertLess(self.branco("axial"), limpo + 20)
            np.testing.assert_array_equal(self.mascara(), antes)
            self.assertEqual((self.s.revision, len(self.s.undo_stack)), (rev, 0))
            self.assertFalse(self.p.evaluate(E + ".dirty"))

        perguntar()
        # GUARDA: com a pergunta aberta nada mais anda, nem rodinha, nem atalho, nem lista, nem barra de cortes.
        self.rodar("axial", True)
        self.p.keyboard.press("Control+ArrowUp")
        self.assertEqual(self.plano("axial")["i"], 23)
        self.assertTrue(self.p.locator('[data-dicom-tool="brush"]').is_disabled())
        self.assertTrue(self.p.locator('.rce-rois [data-roi="2"]').is_disabled())
        for botao in (".rce-nv-toggle", ".rce-recon-toggle"):
            self.p.locator(botao).evaluate("b=>b.click()")
            self.assertEqual(self.p.locator(botao).get_attribute("aria-expanded"), "false")
        self.p.keyboard.press("Escape")
        self.p.wait_for_function("!" + E + ".copying")
        voltou()
        perguntar()
        self.p.keyboard.press("Enter")
        self.p.wait_for_function("!" + E + ".copying")
        voltou()
        for nome, esperado in (("Substituir", antes[24]), ("Somar", antes[24] | antes[23])):
            perguntar()
            self.p.get_by_role("button", name=nome, exact=True).click()
            self.esperar_estado("corte 25 para o corte 24") if nome == "Substituir" else self.esperar_estado("já tem este contorno")
            np.testing.assert_array_equal(self.mascara()[23], esperado)
            if nome == "Substituir":
                self.assertTrue(self.p.evaluate(E + ".dirty"))
                self.assertFalse(self.p.get_by_role("button", name="Salvar novo RTSTRUCT").is_disabled())
                self.p.locator('[data-dicom-tool="undo"]').click()
                self.livre()
                self.ir("axial", 24, 1.5)
                self.bits(1)
                limpo = self.branco("axial")

    def test_somar_junta_os_dois_contornos(self):
        self.abrir()
        with self.s.lock:
            self.s.mask(1)[21, 10:16, 10:16] = True
            self.s.mask(1)[21, 50:80, 50:] = False
            self.s.dirty.add(1)
            self.s.bump(1)
        self.p.evaluate("r=>{%s.session.revision=r}" % E, self.s.revision)
        self.ir("axial", 20)
        antes = self.mascara()
        self.p.keyboard.press("Control+ArrowUp")
        self.p.get_by_role("button", name="Somar", exact=True).click()
        self.esperar_estado("corte 21 para o corte 22")
        np.testing.assert_array_equal(self.mascara()[21], antes[20] | antes[21])

    def test_segurar_a_tecla_copia_uma_vez(self):
        self.abrir()
        topo = int(np.flatnonzero(self.s.mask(1).any(axis=(1, 2)))[-1])
        self.ir("axial", topo)
        self.p.keyboard.down("Control")
        for _ in range(6):
            self.p.keyboard.down("ArrowUp")
            self.p.wait_for_timeout(90)
        self.p.keyboard.up("ArrowUp")
        self.p.keyboard.up("Control")
        self.livre()
        self.assertEqual((self.pedidos.count("copy-slice"), self.plano("axial")["i"]), (1, topo + 1))

    def test_atalho_respeita_campos_de_texto_e_vale_na_barra_de_cortes(self):
        self.abrir()
        topo = int(np.flatnonzero(self.s.mask(1).any(axis=(1, 2)))[-1])
        self.ir("axial", topo)
        for campo in (".rce-filter", ".rdt-size input", ".rce-window-presets", ".rce-side select"):
            self.p.locator(campo).first.focus()
            self.p.keyboard.press("Control+ArrowUp")
        for combinacao in ("ArrowUp", "Control+Shift+ArrowUp", "Control+Alt+ArrowUp"):
            self.p.locator('.rce-pane[data-plane=axial] canvas').focus()
            self.p.keyboard.press(combinacao)
        self.p.wait_for_timeout(150)
        self.assertEqual(self.pedidos.count("copy-slice"), 0)
        barra = self.p.locator('.rce-pane[data-plane=axial] input[type=range]')
        barra.focus()
        self.p.keyboard.press("Control+ArrowUp")
        self.esperar_estado("para o corte %d." % (topo + 2))
        self.p.wait_for_function("document.activeElement.type==='range'")
        self.assertEqual((self.plano("axial")["i"], barra.input_value()), (topo + 1, str(topo + 1)))
        self.p.keyboard.press("Control+ArrowUp")
        self.esperar_estado("para o corte %d." % (topo + 3))

    def test_avisos_no_primeiro_no_ultimo_e_no_corte_vazio(self):
        self.abrir()
        for indice, botao in ((39, UP), (0, DOWN)):
            self.ir("axial", indice)
            self.assertFalse(self.p.locator(botao).is_disabled())
            self.p.locator(botao).click()
            self.esperar_estado("Não há corte vizinho deste lado.")
            self.assertEqual(self.plano("axial")["i"], indice)
        self.p.locator(UP).click()
        self.esperar_estado("Este corte não tem contorno desta estrutura.")
        self.assertEqual((self.plano("axial")["i"], self.s.revision), (0, 1))
        self.assertFalse(self.p.evaluate(E + ".dirty"))

    def test_destino_igual_leva_ao_corte_sem_criar_desfazer(self):
        self.abrir()
        self.ir("sagittal", 0)
        self.ativar("coronal")
        with self.s.lock:
            self.s.mask(1)[:, 41] = self.s.mask(1)[:, 40]
            rev = self.s.revision
        self.ir("coronal", 40)
        self.p.keyboard.press("Control+ArrowDown")
        self.esperar_estado("O corte 42 já tem este contorno")
        self.assertEqual((self.plano("coronal")["i"], self.s.revision, self.s.undo_stack), (41, rev, []))
        self.assertTrue(self.p.locator('[data-dicom-tool="undo"]').is_disabled())
        self.assertFalse(self.p.evaluate(E + ".dirty"))

    def test_botoes_desligados_quando_nao_se_pode_editar(self):
        self.abrir()

        def desligados(quantos):
            self.p.wait_for_function("([a,b,v])=>document.querySelector(a).disabled===v&&document.querySelector(b).disabled===v",
                                     arg=[UP, DOWN, quantos])
            self.p.keyboard.press("Control+ArrowUp") if quantos else None
        desligados(False)
        self.p.locator('.rce-rois [data-roi="3"]').click()
        desligados(True)
        self.p.locator('.rce-rois [data-roi="1"]').click()
        desligados(False)
        self.p.locator(".rce-nv-toggle").click()
        desligados(True)
        self.p.locator(".rce-nv-toggle").click()
        desligados(False)
        self.p.locator(".rce-recon-toggle").click()
        desligados(True)
        self.p.locator(".rce-recon-toggle").click()
        desligados(False)
        self.p.wait_for_timeout(100)
        self.assertEqual(self.pedidos.count("copy-slice"), 0)
        self.abrir(com_rs=False)
        desligados(True)
        self.assertEqual(self.pedidos.count("copy-slice"), 0)

    def test_estrutura_escondida_volta_a_aparecer(self):
        self.abrir()
        self.p.locator(".rce-roi-row .rce-eye").first.click()
        self.ir("axial", 20)
        self.p.keyboard.press("Control+ArrowUp")
        self.p.wait_for_function(E + ".copying?.polygons.length")
        self.p.wait_for_function(E + ".planes.axial.layers.some(l=>l.roi===1&&l.polygons.length)")
        self.assertEqual(self.p.locator(".rce-roi-row .rce-eye").first.get_attribute("aria-pressed"), "true")

    def test_na_janela_o_esc_cancela_a_copia_e_nao_fecha_o_editor(self):
        self.abrir(janela=True)
        self.assertTrue(self.p.evaluate("document.querySelector('dialog.rce-dialog').open"))
        self.ir("axial", 20)
        self.p.keyboard.press("Control+ArrowUp")
        self.p.wait_for_selector(".rce-copy-ask")
        self.assertEqual(self.p.evaluate("document.activeElement.textContent"), "Cancelar")
        self.p.keyboard.press("Escape")
        self.p.wait_for_function("!document.querySelector('.rce-copy-ask')")
        self.assertTrue(self.p.evaluate("document.querySelector('dialog.rce-dialog').open"))
        self.assertEqual(self.plano("axial")["i"], 20)
        self.p.locator(UP).click()
        self.p.get_by_role("button", name="Substituir", exact=True).click()
        self.esperar_estado("corte 21 para o corte 22")

    def test_fechar_com_a_pergunta_aberta_nao_prende_o_editor(self):
        self.abrir()
        self.ir("axial", 20)
        self.p.keyboard.press("Control+ArrowUp")
        self.p.wait_for_selector(".rce-copy-ask")
        self.p.evaluate(E + ".close(true)")
        self.p.wait_for_function("!" + E)
        self.p.keyboard.press("Control+ArrowUp")
        self.p.wait_for_timeout(100)
        self.assertEqual(self.pedidos.count("copy-slice"), 1)

    def test_a_pergunta_e_uma_caixa_modal_com_nome_e_fica_fora_do_contorno(self):
        self.abrir()
        for plano in PLANOS:
            with self.subTest(plano=plano):
                self.p.locator('.rce-pane[data-plane="%s"] canvas' % plano).click(position=dict(x=4, y=4))
                self.assertEqual(self.p.evaluate(E + ".active"), plano)
                self.ir(plano, self.plano(plano)["n"] // 2)
                self.p.keyboard.press("Control+ArrowUp")
                caixa = self.p.get_by_role("alertdialog", name="já tem contorno de")
                caixa.wait_for()
                self.assertTrue(caixa.evaluate("b=>b.matches(':modal')"))
                self.assertIn("tracejado", caixa.evaluate("b=>document.getElementById(b.getAttribute('aria-describedby')).textContent"))
                a, b = caixa.bounding_box(), self.p.locator('.rce-pane[data-plane="%s"] canvas' % plano).bounding_box()
                self.assertFalse(a["x"] < b["x"] + b["width"] and b["x"] < a["x"] + a["width"] and a["y"] < b["y"] + b["height"] and b["y"] < a["y"] + a["height"], (a, b))
                for _ in range(8):
                    self.p.keyboard.press("Tab")
                    self.assertTrue(self.p.evaluate("()=>{const a=document.activeElement;return a===document.body||!!a.closest('.rce-copy-ask')}"))
                x, y = self.meio("coronal" if plano != "coronal" else "axial")
                layout = "()=>[%s.active,...document.querySelectorAll('.rce-planes,.rce-pane')].map(e=>e.dataset?[e.dataset.solo,e.dataset.slot]:e)" % E
                antes = self.p.evaluate(layout)
                self.p.mouse.click(x, y, button="right")
                self.p.mouse.dblclick(x, y)
                self.assertEqual((self.p.evaluate(layout), self.p.locator(".rce-radial").count()), (antes, 0))
                self.p.keyboard.press("Escape")
                caixa.wait_for(state="detached")

    def test_a_pergunta_cabe_na_janela_quando_o_editor_passa_dela(self):
        self.abrir(largura=1366, altura=700)
        self.perguntar()
        r = self.p.locator(".rce-copy-ask").bounding_box()
        self.assertTrue(r["x"] >= 0 and r["y"] >= 0 and r["x"] + r["width"] <= 1366 and r["y"] + r["height"] <= 700, r)

    def clique_duplo(self, resposta, espera):
        """Clica duas vezes na resposta com o pincel na mão. Devolve a máscara anterior, o ponto e o intervalo entre os cliques."""
        self.abrir()
        self.p.locator('[data-dicom-tool="brush"]').click()
        self.p.evaluate(E + ".planes.coronal.zoom=2.5")
        self.perguntar()
        # GUARDA: a página ocupada entre o aperto e o dblclick imita a estação lenta, em que o dblclick chega depois do prazo.
        self.p.evaluate("""()=>{window.duplo=0;window.apertos=[];window.addEventListener('dblclick',()=>duplo++,true);
         window.addEventListener('pointerdown',e=>{apertos.push(e.timeStamp);
          if(apertos.length===2){const t=performance.now();while(performance.now()-t<800);}},true)}""")
        antes = self.mascara()
        b = self.p.get_by_role("button", name=resposta, exact=True).bounding_box()
        ponto = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        self.p.mouse.click(*ponto)
        if espera:
            self.p.wait_for_timeout(espera)
        self.p.mouse.down(click_count=2)
        self.p.mouse.up(click_count=2)
        self.p.wait_for_function("duplo&&!%s.copying" % E)
        self.livre()
        self.p.wait_for_timeout(150)
        return antes, ponto, self.p.evaluate("apertos[1]-apertos[0]")

    def test_o_segundo_clique_na_resposta_nao_desenha_no_visor_de_tras(self):
        for resposta in ("Cancelar", "Substituir"):
            for espera in (0, 120, 300):
                with self.subTest(resposta=resposta, espera=espera):
                    # GUARDA: numa máquina disputada o navegador do teste atrasa o segundo clique e ele deixa de ser um clique duplo; aí a tentativa não conta.
                    for _ in range(5):
                        antes, ponto, intervalo = self.clique_duplo(resposta, espera)
                        if intervalo < 650:
                            break
                    self.assertLess(intervalo, 650, "máquina lenta demais para simular o clique duplo")
                    self.assertEqual((self.pedidos.count("stroke"), self.p.evaluate(E + ".active")), (0, "axial"), intervalo)
                    mudou = np.flatnonzero((antes != self.mascara()).any(axis=(1, 2)))
                    self.assertEqual(set(mudou), set() if resposta == "Cancelar" else {21})
        self.p.wait_for_timeout(700)
        self.p.mouse.click(*ponto)
        self.p.wait_for_function("%s.active==='coronal'" % E)
        self.livre()
        self.assertEqual(self.pedidos.count("stroke"), 1)

    def test_apertos_rapidos_viram_uma_copia_cada_e_param_na_pergunta(self):
        self.abrir()
        topo = int(np.flatnonzero(self.s.mask(1).any(axis=(1, 2)))[-1])
        self.p.evaluate(ATRASO, ["copy-slice", 200])
        self.ir("axial", topo)
        for _ in range(5):
            self.p.keyboard.press("Control+ArrowUp")
        self.esperar_estado("para o corte %d." % (topo + 6))
        self.assertEqual((self.pedidos.count("copy-slice"), len(self.s.undo_stack)), (5, 5))
        self.ir("axial", 20)
        for _ in range(3):
            self.p.keyboard.press("Control+ArrowUp")
        self.p.wait_for_selector(".rce-copy-ask")
        self.p.get_by_role("button", name="Substituir", exact=True).click()
        self.esperar_estado("corte 21 para o corte 22")
        self.p.wait_for_timeout(400)
        self.assertEqual((self.pedidos.count("copy-slice"), self.plano("axial")["i"]), (7, 21))

    def test_o_contorno_nao_some_enquanto_a_mascara_nova_nao_chega(self):
        self.abrir()
        topo = int(np.flatnonzero(self.s.mask(1).any(axis=(1, 2)))[-1])
        self.ir("axial", topo)
        velha = self.p.evaluate(E + ".bits.get(1).geometry")
        self.p.evaluate(ATRASO, ["roi-bits", 1200])
        self.p.keyboard.press("Control+ArrowUp")
        self.esperar_estado("para o corte %d." % (topo + 2))
        visto = self.p.evaluate("()=>{const E=%s;return [E.bits.get(1).geometry,...['axial','coronal','sagittal'].map(k=>E.planes[k].layers.find(l=>l.roi===1)?.polygons||[])]}" % E)
        self.assertEqual(visto[0], velha)
        self.assertEqual(visto[1], nucleo._polygons(self.mascara()[topo + 1]))
        self.assertTrue(visto[2] and visto[3])
        self.bits(1)

    def test_o_foco_volta_para_onde_estava(self):
        self.abrir()
        for lugar in (UP, '.rce-pane[data-plane=axial] canvas', '.rce-rois [data-roi="1"]', ".rce-roi-row .rce-eye"):
            for resposta in ("Escape", "Cancelar", "Substituir"):
                with self.subTest(lugar=lugar, resposta=resposta):
                    self.ir("axial", 20)
                    self.p.locator(lugar).first.focus()
                    self.p.keyboard.press("Control+ArrowUp")
                    self.p.wait_for_selector(".rce-copy-ask")
                    if resposta == "Escape":
                        self.p.keyboard.press("Escape")
                    else:
                        self.p.get_by_role("button", name=resposta, exact=True).click()
                    self.p.wait_for_function("!%s.copying" % E)
                    self.livre()
                    self.assertTrue(self.p.evaluate("s=>document.querySelector(s)===document.activeElement", lugar),
                                    self.p.evaluate("document.activeElement.outerHTML.slice(0,120)"))
                    if resposta == "Substituir":
                        self.p.locator('[data-dicom-tool="undo"]').click()
                        self.livre()

    def test_com_menu_aberto_o_atalho_nao_copia(self):
        self.abrir()
        self.ir("axial", 20)
        self.p.mouse.click(*self.meio("axial"), button="right")
        self.p.wait_for_selector(".rce-radial")
        self.p.keyboard.press("Control+ArrowUp")
        self.p.wait_for_timeout(150)
        self.assertEqual(self.pedidos.count("copy-slice"), 0)

    def test_falha_ao_substituir_volta_ao_corte_de_origem(self):
        self.abrir()
        self.perguntar()
        self.p.route("**/copy-slice", lambda r: r.abort())
        antes = self.mascara()
        self.p.get_by_role("button", name="Substituir", exact=True).click()
        self.p.wait_for_function("document.querySelector('.rce-main>.rce-status').dataset.error==='true'")
        self.livre()
        self.assertEqual((self.plano("axial")["i"], self.p.evaluate(E + ".dirty")), (20, False))
        np.testing.assert_array_equal(self.mascara(), antes)
        self.p.unroute("**/copy-slice")
        self.perguntar()

    def test_plano_fora_da_tela_nao_copia(self):
        self.abrir()
        self.ir("axial", 20)
        self.fechar_editor()
        self.p.evaluate("([b,rs])=>{RadaiContourEditor.open({inlineRoot:document.getElementById('root'),b,rs,externalScene:{element:document.createElement('div')}})}",
                        [radai_thumbnail.bilhete(str(self.pasta), self.uid), self.rs])
        self.p.wait_for_function(E + "?.initialReady && !%s.busy" % E)
        self.p.locator('.rce-pane[data-plane=scene] .rce-promote').click()
        self.assertFalse(self.p.locator('.rce-pane[data-plane=axial] canvas').is_visible())
        self.assertEqual(self.p.evaluate(E + ".active"), "axial")
        self.p.keyboard.press("Control+ArrowUp")
        self.p.wait_for_timeout(150)
        self.assertEqual(self.pedidos.count("copy-slice"), 0)
        self.p.locator('.rce-pane[data-plane=scene] .rce-promote').click()
        self.ir("axial", 20)
        self.p.keyboard.press("Control+ArrowUp")
        self.p.wait_for_selector(".rce-copy-ask")

    def fechar_editor(self):
        self.p.evaluate(E + ".close(true)")
        self.p.wait_for_function("!" + E)

    def test_copia_derruba_o_recibo_salvo_e_a_previa(self):
        self.abrir()
        topo = int(np.flatnonzero(self.s.mask(1).any(axis=(1, 2)))[-1])
        self.ir("axial", topo)
        self.p.keyboard.press("Control+ArrowUp")
        self.esperar_estado("para o corte %d." % (topo + 2))
        self.p.get_by_role("button", name="Salvar novo RTSTRUCT").click()
        self.p.wait_for_function("%s.savedReceipt&&!%s.busy" % (E, E), timeout=40000)
        self.p.evaluate(E + ".preview='expirada'")
        self.p.keyboard.press("Control+ArrowUp")
        self.esperar_estado("para o corte %d." % (topo + 3))
        self.assertEqual(self.p.evaluate("[%s.savedReceipt,%s.preview,%s.dirty]" % (E, E, E)), [None, None, True])

    def test_a_barra_continua_numa_linha_nas_larguras_em_que_ja_cabia(self):
        self.abrir()
        for largura in (1500, 1366, 1280, 1024):
            self.p.set_viewport_size(dict(width=largura, height=800))
            self.p.wait_for_function("l=>innerWidth===l&&document.querySelector('.rdt-toolbar').getBoundingClientRect().height<50", arg=largura)
            self.assertGreaterEqual(self.p.locator(UP).bounding_box()["width"], 24, largura)

    def test_doze_linguas_sem_palavra_cortada(self):
        for lingua in LANGUAGES:
            self.abrir(lingua)
            for largura in (1500, 1000):
                self.p.set_viewport_size(dict(width=largura, height=950))
                for plano in PLANOS:
                    with self.subTest(lingua=lingua, largura=largura, plano=plano):
                        self.ativar(plano)
                        self.ir(plano, self.plano(plano)["n"] // 2)
                        for botao, lado, rotulo, seta in ((UP, "Up", 12, "+↑"), (DOWN, "Down", 13, "+↓")):
                            dica = self.p.locator(botao).get_attribute("aria-label")
                            self.assertTrue(dica.startswith(radai_dicom_tools.LABELS[lingua][rotulo] + ": "), dica)
                            self.assertIn(TEXT[lingua]["copy%s%s" % (plano.capitalize(), lado)], dica)
                            self.assertIn(TEXT[lingua]["copyKey"] + seta, dica)
                            self.p.locator(botao).hover()
                            r = self.p.locator(botao + " .rdt-tip").bounding_box()
                            self.assertTrue(r and r["x"] >= 0 and r["x"] + r["width"] <= largura, r)
                        self.p.locator(UP).click()
                        caixa = self.p.locator(".rce-copy-ask")
                        caixa.wait_for()
                        self.assertEqual(caixa.locator("button").all_inner_texts(), [TEXT[lingua][k] for k in ("copyReplace", "copyAdd", "cancelAction")])
                        self.assertEqual(caixa.locator("p").nth(1).inner_text(), TEXT[lingua]["copyAskHint"])
                        self.assertIn("Heart_ai", caixa.inner_text())
                        self.assertNotIn("{", caixa.inner_text())
                        if lingua not in ("ja", "zh-CN"):
                            self.assertEqual(caixa.evaluate(PARTIDAS), [])
                        self.assertFalse(caixa.evaluate(
                            "b=>{const q=document.documentElement.getBoundingClientRect(),r=b.getBoundingClientRect();"
                            "return r.left<q.left||r.right>q.right||r.top<q.top||r.bottom>q.bottom||[...b.querySelectorAll('*')].some(e=>e.scrollWidth>e.clientWidth+1)}"))
                        self.p.keyboard.press("Escape")
                        caixa.wait_for(state="detached")


if __name__ == "__main__":
    unittest.main()
