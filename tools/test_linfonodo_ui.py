"""O aviso de linfonodo fora das drenagens na tela: série, RTSTRUCT, rotas e ajudante de verdade."""
import os
import re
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

os.environ.setdefault("RADAI_CALIB_DIR", _cleanup.temporaria("radai_linfonodo_tela_calib_"))
import numpy as np

import radai_consent
import radai_contour_edit as nucleo
import radai_dicom_tools
import radai_nv_click
import radai_roteiro
import radai_thumbnail
import radai_ui
from radai_contour_edit_i18n import LANGUAGES, TEXT
from test_copiar_contorno import serie
from test_copiar_contorno_tela import E, Estudio
from test_editor_cursor_ia_browser import _chromium
from test_linfonodo import montar, pelve

ROTA = "/contourlab/editor"
PAGINA = ('<!doctype html><html lang="%s" dir="%s"><head><meta charset="utf-8">' + radai_roteiro.PARA_A_CASCA + '</head>'
          '<body style="margin:0;background:#050a14;overflow:hidden">' + radai_ui.moldes_de_icone() + '<div id="root" style="height:100vh"></div></body></html>')
VISTO = """()=>{const E=RadaiContourEditor.current(),t=s=>document.querySelector(s)?.innerText.replace(/[\\u2068\\u2069]/g,'')||'',nome=id=>E.session.rois.find(r=>r.id===id).name;
 return {balao:t('.rt-balao .rt-fala-miolo'),nota:t('.rce-node-note'),dica:t('.rce-node-hint'),icones:[...document.querySelectorAll('.rce-node-ic')].map(i=>i.closest('[data-roi]').title),
  ponto:!!document.querySelector('.rt-launch.rt-ponto'),realce:[...(E.lit||[])].map(nome),corte:E.planes.axial.index}}"""
# GUARDA: a fala e a nota não podem cobrir imagem nem sair da janela, e nenhum botão pode ficar cortado.
CABE = """s=>{const b=document.querySelector(s),r=b.getBoundingClientRect(),cobre=[...document.querySelectorAll('canvas')].filter(c=>{const q=c.getBoundingClientRect();
 return q.width>=120&&q.height>=120&&Math.min(r.right,q.right)-Math.max(r.left,q.left)>1&&Math.min(r.bottom,q.bottom)-Math.max(r.top,q.top)>1}).length;
 return [cobre,r.left>=0&&r.top>=0&&r.right<=innerWidth&&r.bottom<=innerHeight,[...b.querySelectorAll('p,li,button')].filter(e=>e.scrollWidth>e.clientWidth+1).length]}"""


@unittest.skipUnless(_chromium(), "Chromium do Playwright ausente")
class Aviso(Estudio):
    @classmethod
    def setUpClass(cls):
        import uvicorn
        from fastapi import FastAPI, Request
        from fastapi.responses import HTMLResponse
        from playwright.sync_api import sync_playwright
        import radai_contour_edit_api
        temp = tempfile.TemporaryDirectory(prefix="linfonodo_tela_")
        cls.addClassCleanup(temp.cleanup)
        cls.pasta = Path(temp.name)
        base, espaco = pelve()
        base["Bladder_ai"] = np.roll(base["GTVn1"], 40, 2)
        terceiro = np.zeros_like(base["GTVn1"])
        terceiro[6:9, 18:23, 38:42] = True
        cls.fora = base["GTVn1"] & ~base["LNL_PELVIS_ai"]
        cls.uid, arquivos = serie(cls.pasta, terceiro.shape, espaco)
        for nome, estruturas in dict(um=base, dois=dict(base, Linfonodo_3=terceiro), sem_vaso={k: v for k, v in base.items() if k != "A_Iliac_R_ai"},
                                     sem_no={k: v for k, v in base.items() if not k.startswith("GTV")}).items():
            s = nucleo.Session(cls.pasta, cls.uid, arquivos)
            cls.n = montar(s, estruturas)
            s.rois[cls.n["Bladder_ai"]]["color"] = [0, 255, 0]
            os.replace(cls.pasta / s.save()["basename"], cls.pasta / ("RS_%s.dcm" % nome))
        cls.n = {nome: i for i, nome in enumerate(base, 1)}
        for modulo, nome, valor in ((radai_nv_click, "catalog", lambda *_: dict(labels=[])), (radai_nv_click, "templates", lambda *_: []),
                                    (radai_consent, "aceito", lambda *_, **__: True)):
            troca = mock.patch.object(modulo, nome, valor)
            troca.start()
            cls.addClassCleanup(troca.stop)
        app = FastAPI()
        cfg = cls.pasta / "radai_watcher.config"
        cfg.write_text("DICAS_AO_INICIAR=0\n", encoding="utf8")
        radai_contour_edit_api.montar(app)
        radai_roteiro.montar(app, cfg)

        @app.get(ROTA, response_class=HTMLResponse)
        def pagina(request: Request):
            lingua = request.query_params.get("l", "pt-BR")
            return radai_dicom_tools.aplicar(PAGINA % (lingua, "rtl" if lingua == "ar" else "ltr"))

        servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
        fio = threading.Thread(target=servidor.run, daemon=True)
        fio.start()
        while not servidor.started:
            time.sleep(.02)
        cls.addClassCleanup(fio.join, 10)
        cls.addClassCleanup(setattr, servidor, "should_exit", True)
        cls.url = "http://127.0.0.1:%d" % servidor.servers[0].sockets[0].getsockname()[1] + ROTA
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.nav = pw.chromium.launch(executable_path=_chromium(), headless=True)
        cls.addClassCleanup(cls.nav.close)

    def abrir(self, rs="um", lingua="pt-BR", oculto=False, largura=1366, altura=768):
        self.fechar()
        p = self.p = self.nav.new_page(viewport=dict(width=largura, height=altura), reduced_motion="reduce")
        p.set_default_timeout(9000)
        self.erros, self.pedidos = [], []
        p.on("pageerror", lambda e: self.erros.append(str(e)))
        p.on("request", lambda r: self.pedidos.append(r.url.rsplit("/", 1)[-1]))
        p.add_init_script("localStorage.setItem('radai_idioma','%s');localStorage.setItem('suite.ajudante.oculto','%d')" % (lingua, oculto))
        p.goto(self.url + "?l=" + lingua)
        p.wait_for_selector(".rt-launch", state="attached")
        p.evaluate("([b,rs])=>{RadaiContourEditor.open({inlineRoot:document.getElementById('root'),b,rs})}",
                   [radai_thumbnail.bilhete(str(self.pasta), self.uid), "RS_%s.dcm" % rs])
        p.wait_for_function(E + "?.initialReady && !%s.busy" % E, timeout=15000)
        self.s = next(iter(nucleo._SESSIONS.values()))
        self.conferido()
        return self.visto()

    def conferido(self):
        """Espera a conta da situação de agora, já escrita na tela."""
        self.p.wait_for_function("()=>{const E=%s;return !E.busy&&E.nodeTold!=null&&E.nodeKey===E.session.rois.filter(r=>r.role).map(r=>[r.id,r.geometry,r.role].join(':')).join()}" % E)
        self.p.wait_for_timeout(200)

    def visto(self):
        return self.p.evaluate(VISTO)

    def frase(self, chave="nodeOut", lingua="pt-BR", **valores):
        return re.sub(r"\{(\w+)\}", lambda m: valores[m[1]], TEXT[lingua][chave])

    def uma(self, fora=None, chave="nodeOut"):
        fora = self.fora if fora is None else fora
        return self.frase(chave, no="GTVn1", vaso="A_Iliac_R_ai", mm="4", ml=("%.2f" % (fora.sum() * .003)).replace(".", ","),
                          parte="%d%%" % round(100 * fora.sum() / pelve()[0]["GTVn1"].sum()))

    def pincel(self, estrutura, *cortes, y=20, x=17, diametro=16, ferramenta="brush"):
        """Um toque do pincel em cada corte, com o mouse."""
        p = self.p
        if p.evaluate(E + ".roi") != self.n[estrutura]:
            p.locator('.rce-rois [data-roi="%d"]' % self.n[estrutura]).click()
        p.locator('[data-dicom-tool="%s"]' % ferramenta).click()
        p.locator(".rdt-size input").fill(str(diametro))
        p.locator(".rdt-size input").press("Enter")
        for z in cortes:
            self.ir("axial", z)
            onde = p.evaluate("""([y,x])=>{const p=%s.planes.axial,r=p.canvas.getBoundingClientRect(),k=Math.min(r.width/(p.w*p.sx),r.height/(p.h*p.sy))*.94;
             return [r.left+r.width/2+(x+.5-p.w/2)*p.sx*k,r.top+r.height/2+(y+.5-p.h/2)*p.sy*k]}""" % E, [y, x])
            antes = self.s.revision
            p.mouse.click(*onde)
            p.wait_for_function("n=>!%s.busy&&%s.session.revision>n" % (E, E), arg=antes)

    def test_ao_abrir_o_avatar_avisa_e_leva_ao_corte(self):
        v = self.abrir()
        self.assertEqual((v["balao"], v["nota"], v["icones"], v["ponto"]), (self.uma(), "", ["GTVn1"], False))
        self.assertEqual(self.p.evaluate(CABE, ".rt-balao"), [0, True, 0])
        self.assertEqual(self.p.locator(".rt-balao .rt-fala-acoes button").all_inner_texts(), ["Ver no corte", "Entendi"])
        icone = self.p.locator(".rce-node-ic")
        self.assertEqual(icone.get_attribute("aria-label").replace("\u2068", "").replace("\u2069", ""), self.uma())
        self.assertEqual((icone.get_attribute("role"), icone.locator("svg").count()), ("img", 1))

        self.assertFalse(self.p.evaluate("!!document.activeElement.closest('.rt-balao')||!!document.querySelector('dialog[open]')"))
        self.p.locator(".rce-roi-row:has([data-roi='%d']) .rce-eye" % self.n["A_Iliac_R_ai"]).press("Enter")
        self.ir("axial", 2)
        verde = "()=>{const c=%s.planes.axial.canvas,d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let m=0;for(let i=0;i<d.length;i+=4)m=Math.max(m,d[i+1]-Math.max(d[i],d[i+2]));return m}" % E
        self.p.locator(".rt-balao button", has_text="Ver no corte").click()
        v, z = self.visto(), int(self.fora.sum((1, 2)).argmax())
        self.assertEqual((v["corte"], sorted(v["realce"]), v["balao"]), (z, ["A_Iliac_R_ai", "GTVn1", "LNL_PELVIS_ai"], ""))
        self.assertTrue(self.p.evaluate("n=>%s.visible.has(n)" % E, self.n["A_Iliac_R_ai"]))
        y, x = np.argwhere(self.fora[z]).mean(0)
        self.assertEqual([self.plano(k)["i"] for k in ("coronal", "sagittal")], [round(float(y)), round(float(x))])
        apagado = self.p.evaluate(verde)

        self.p.mouse.click(*self.meio("axial"))
        self.livre()
        self.assertEqual(self.visto()["realce"], [])
        self.ir("axial", z)
        self.assertGreater(self.p.evaluate(verde), 2 * apagado)

    def test_pelo_teclado(self):
        self.abrir()
        self.p.locator(".rt-balao button").first.focus()
        self.p.keyboard.press("Tab")
        self.assertEqual(self.p.evaluate("document.activeElement.textContent"), "Entendi")
        self.p.keyboard.press("Shift+Tab")
        self.p.keyboard.press("Enter")
        v = self.visto()
        self.assertEqual((v["balao"], len(v["realce"]), self.p.evaluate("document.activeElement.className")), ("", 3, "rt-launch"))
        self.abrir()
        self.p.keyboard.press("Escape")
        self.assertEqual((self.visto()["balao"], self.visto()["icones"]), ("", ["GTVn1"]))
        self.abrir(oculto=True)
        self.p.locator(".rce-node-note button").first.focus()
        self.p.keyboard.press("Enter")
        self.assertEqual((self.visto()["nota"], self.visto()["corte"]), ("", 7))
        self.assertEqual(self.p.evaluate("document.activeElement.dataset.roi"), str(self.n["GTVn1"]))

    def test_volta_so_com_mudanca_e_some_quando_a_pessoa_corrige(self):
        self.abrir()
        self.p.locator(".rt-balao button", has_text="Entendi").click()

        contas = self.pedidos.count("nodes")
        self.pincel("Bladder_ai", 7, x=60, diametro=6)
        self.p.wait_for_timeout(3600)
        self.assertEqual((self.pedidos.count("nodes"), self.visto()["balao"]), (contas, ""))
        self.pincel("A_Iliac_R_ai", 1, x=34, diametro=6)
        self.pincel("LNL_PELVIS_ai", 3, y=36, x=60, diametro=6)
        self.conferido()
        self.assertEqual((self.pedidos.count("nodes"), self.visto()["balao"], self.visto()["icones"]), (contas + 1, "", ["GTVn1"]))

        self.pincel("LNL_PELVIS_ai", 7)
        self.conferido()
        resta = self.fora.copy()
        resta[7] = False
        self.assertEqual(self.visto()["balao"], self.uma(resta))
        # GUARDA: o aviso não trava a gravação.
        self.p.get_by_role("button", name="Salvar novo RTSTRUCT").click()
        self.p.wait_for_function(E + ".lastSavedReceipt")
        self.livre()
        self.assertTrue(self.visto()["balao"])
        self.pincel("LNL_PELVIS_ai", 5, 6, 8, 9)
        self.conferido()
        v = self.visto()
        self.assertEqual((v["balao"], v["nota"], v["icones"], v["dica"], v["ponto"]), ("", "", [], "", False))

    def test_com_o_avatar_oculto_o_aviso_fica_escrito_no_painel(self):
        v = self.abrir(oculto=True)
        self.assertEqual((v["balao"], v["nota"].split("\n")[0], v["icones"], v["dica"]), ("", self.uma(), ["GTVn1"], ""))
        self.assertEqual(self.p.evaluate(CABE, ".rce-node-note"), [0, True, 0])
        self.p.locator(".rce-node-note button", has_text="Entendi").click()
        v = self.visto()
        self.assertEqual((v["nota"], v["dica"]), ("", self.uma()))
        self.p.locator('.rce-rois [data-roi="%d"]' % self.n["GTVn2"]).click()
        self.assertEqual(self.visto()["dica"], "")

    def test_em_arabe_nada_cobre_a_imagem(self):
        v = self.abrir(lingua="ar")
        self.assertEqual((v["balao"], v["ponto"], v["icones"]), ("", True, ["GTVn1"]))
        numeros = dict(zip(("mm", "ml", "parte"), self.p.evaluate("([ml,p])=>[(4).toLocaleString('ar'),ml.toLocaleString('ar',{maximumFractionDigits:2}),p.toLocaleString('ar',{style:'percent'})]",
                                                                 [self.fora.sum() * .003, float(self.fora.sum() / pelve()[0]["GTVn1"].sum())])))
        self.assertEqual(v["nota"].split("\n")[0], self.frase(lingua="ar", no="GTVn1", vaso="A_Iliac_R_ai", **numeros))
        self.assertEqual(self.p.evaluate(CABE, ".rce-node-note"), [0, True, 0])
        self.assertEqual(self.p.evaluate("getComputedStyle(document.querySelector('.rce-node-note')).direction"), "rtl")
        self.p.locator(".rce-node-note button", has_text=TEXT["ar"]["nodeOk"]).click()
        self.assertEqual((self.visto()["nota"], self.visto()["ponto"]), ("", False))

    def test_dois_linfonodos_numa_fala_so_nas_doze_linguas(self):
        v = self.abrir("dois")
        self.assertEqual(v["icones"], ["GTVn1", "Linfonodo_3"])
        self.assertEqual([t.strip() for t in v["balao"].split("\n") if t.strip()],
                         [self.frase("nodesOut", n="2"), self.uma(chave="nodeItem"),
                          self.frase("nodeItem", no="Linfonodo_3", vaso="A_Iliac_R_ai", mm="2", ml="0,18", parte="100%")])
        self.assertEqual(self.p.evaluate(CABE, ".rt-balao"), [0, True, 0])
        self.abrir("dois", oculto=True)
        for lingua in LANGUAGES:
            with self.subTest(lingua=lingua):
                self.p.evaluate("""l=>{document.documentElement.lang=l;document.documentElement.dir=l==='ar'?'rtl':'ltr';const E=%s;E.nodeKey=E.nodeTold=null}""" % E, lingua)
                self.p.locator(".rce-roi-row .rce-eye").first.click()
                self.conferido()
                nota = self.visto()["nota"]
                self.assertEqual(self.p.locator(".rce-node-note button").all_inner_texts(), [TEXT[lingua]["nodeSee"], TEXT[lingua]["nodeOk"]])
                self.assertNotRegex(nota, r"[{}]|undefined|NaN")
                self.assertEqual(self.p.evaluate(CABE, ".rce-node-note"), [0, True, 0])

    def test_linfonodo_desenhado_na_hora(self):
        v = self.abrir("sem_no")
        self.assertEqual((v["balao"], v["icones"], self.pedidos.count("nodes")), ("", [], 0))
        self.p.get_by_role("tab", name="Desenhar nova").click()
        self.p.locator(".rce-side input[maxlength='64']").fill("Linfonodo ilíaco D")
        self.p.get_by_role("button", name="Criar estrutura").click()
        self.livre()
        novo = self.p.evaluate(E + ".roi")
        self.assertEqual(self.p.evaluate(E + ".session.rois.find(r=>r.id===%d).role" % novo), "no")
        self.n = dict(self.n, novo=novo)
        self.pincel("novo", 7, 8, x=18, diametro=8)
        self.p.wait_for_selector(".rt-balao")
        v = self.visto()
        self.assertRegex(v["balao"], r"^O linfonodo Linfonodo ilíaco D fica a \d mm do vaso A_Iliac_R_ai e tem 0,\d+ mL \(\d+%\) fora das drenagens\.$")
        self.assertEqual(v["icones"], ["Linfonodo ilíaco D"])

    def test_sem_vaso_no_arquivo_o_avatar_cala_e_o_painel_diz_que_nao_conferiu(self):
        v = self.abrir("sem_vaso")
        self.assertEqual((v["balao"], v["nota"], v["icones"], v["ponto"], self.pedidos.count("nodes")), ("", "", [], False, 0))
        self.assertEqual(v["dica"], TEXT["pt-BR"]["nodeUnchecked"])
        self.p.locator('.rce-rois [data-roi="3"]').click()
        self.assertEqual(self.visto()["dica"], "")

    def test_outro_conjunto_ou_fechar_encerra_o_aviso(self):
        self.abrir()
        self.p.locator(".rce-side select").first.select_option(label="RS_sem_vaso.dcm")
        self.p.wait_for_function(E + ".session.source_rtstruct==='RS_sem_vaso.dcm'")
        self.assertEqual((self.visto()["balao"], self.visto()["icones"]), ("", []))
        self.abrir()
        self.assertTrue(self.visto()["balao"])
        self.p.evaluate(E + ".close(true)")
        self.assertEqual(self.p.locator(".rt-balao,.rce-node-note").count(), 0)

    def test_janela_estreita_so_acende_o_ponto(self):
        v = self.abrir(largura=1000, altura=700)
        self.assertEqual((v["balao"], v["ponto"]), ("", True))
        self.p.locator(".rce-list-toggle").click()
        self.assertEqual(self.p.evaluate(CABE, ".rce-node-note"), [0, True, 0])


if __name__ == "__main__":
    unittest.main()
