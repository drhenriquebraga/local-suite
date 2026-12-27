"""Editor de contornos no Chromium: menu do cursor, tecla L, suavização e a barra da IA.

O backend é falso e só registra o que a tela pede; a geometria tem bateria própria
(test_editor_nv_v9). Aqui se mede o que a pessoa encontra na tela.
"""
import json
import os
import struct
import sys
import zlib
from pathlib import Path
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding="utf-8")
APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tempfile
import _cleanup

_cleanup.adotar_prefixo("radai_ac_editor_ia_")
os.environ["RADAI_CALIB_DIR"] = tempfile.mkdtemp(prefix="radai_ac_editor_ia_")

OK = []
FALHAS = []


def checar(nome, cond, detalhe=""):
    (OK if cond else FALHAS).append(nome)
    print(("  ok     " if cond else "  FALHA  ") + nome + ("" if cond else "  " + str(detalhe)[:300]))


def _chromium():
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright")
    if not os.path.isdir(base):
        return None
    for nome in sorted(os.listdir(base), reverse=True):
        if nome.startswith("chromium-"):
            for sub in ("chrome-win64", "chrome-win"):
                exe = os.path.join(base, nome, sub, "chrome.exe")
                if os.path.isfile(exe):
                    return exe
    return None


def _png(w=48, h=48):
    linhas = b"".join(b"\x00" + bytes((x * 5) % 255 for x in range(w)) for _ in range(h))
    def bloco(tipo, dados):
        return struct.pack(">I", len(dados)) + tipo + dados + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + bloco(b"IDAT", zlib.compress(linhas)) + bloco(b"IEND", b""))


class Backend:
    def __init__(self):
        self.rev = 1
        self.rois = [dict(id=1, name="Heart_ai", color=[255, 60, 60], editable=True),
                     dict(id=2, name="Lung_L_ai", color=[60, 160, 255], editable=True)]
        self.pedidos = []
        self.png = _png()
        self.fila = []
        self.nomes = {51: "Heart_ai", 52: "SpinalCord_ai", -1: "Lung_R_ai"}

        self.overlay_error = False
        self.auto = False

    def estado(self, **extra):
        self.rev += 1
        d = dict(revision=self.rev, rois=[dict(r) for r in self.rois])
        d.update(extra)
        return d

    def atender(self, route):
        url = urlparse(route.request.url)
        nome = url.path.rsplit("/", 1)[-1]
        corpo = route.request.post_data_json if route.request.method == "POST" else None
        self.pedidos.append((nome, corpo))
        if nome == "image":
            return route.fulfill(body=self.png, content_type="image/png")
        if nome == "overlay" and self.overlay_error and "preview_id=" in url.query:
            return route.fulfill(status=409, json=dict(error="STALE_PREVIEW"))
        if nome == "overlay":
            return route.fulfill(json=dict(polygons=[[[.3, .3], [.7, .3], [.7, .7], [.3, .7]]],
                                           color=[255, 60, 60], points=[]))
        if nome == "open":
            return route.fulfill(json=self.estado(
                session="S", csrf="C", shape=[24, 48, 48], spacing=[2.0, 1.0, 1.0],
                identity=dict(modality="CT"), rs_files=[], window=dict(center=40, width=400)))
        if nome == "nv-catalog":
            return route.fulfill(json=dict(
                labels=[dict(id=5, name="Liver", roi="Liver_ai", group="anatomy"),
                        dict(id=7, name="Aorta", roi="Aorta_ai", group="chest"),
                        dict(id=51, name="Coração", roi="Heart_ai", label="Heart_ai", color=[190, 40, 40], group="chest"),
                        dict(id=52, name="Medula", roi="SpinalCord_ai", label="SpinalCord_ai", color=[244, 214, 49], group="anatomy"),
                        dict(id=-1, name="Pulmão direito", roi="Lung_R_ai", label="Lung_R_ai", color=[116, 188, 239],
                             group="chest", parts=[61, 62])],
                templates=[dict(id="padrao:torax_mama", name="Tórax / Mama", origin="padrao", labels=[51, -1, 52])]))
        if nome == "nv-queue":
            job = dict(job="J%d" % (len(self.fila) + 1), label=corpo["label"], state="queued", preview_id=None,
                       seconds=None, device=None, group=None, error_code=None)
            self.fila.append(job)
            return route.fulfill(json=dict(job=job["job"], jobs=[dict(j) for j in self.fila]))
        if nome == "nv-queue-state":
            for j in self.fila:
                if j["state"] == "running":
                    j.update(state="ready", preview_id="Q" + j["job"], seconds=3.2, device="cpu", group="G")
                elif j["state"] == "queued":
                    j["state"] = "running"
            return route.fulfill(json=dict(jobs=[dict(j) for j in self.fila]))
        if nome == "nv-queue-cancel":
            ids = corpo.get("jobs")
            self.fila = [j for j in self.fila if ids is not None and j["job"] not in ids]
            return route.fulfill(json=dict(jobs=[dict(j) for j in self.fila]))
        if nome == "ai-point" and self.auto and corpo.get("label") is None:
            return route.fulfill(json=dict(identified=dict(id=5, name="Liver"), cached=False))
        if nome == "ai-point":
            return route.fulfill(json=dict(preview_id="P1", seconds=2, device="cpu"))
        if nome == "nv-apply" and str(corpo.get("preview_id", "")).startswith("Q"):
            job = next(j for j in self.fila if j["preview_id"] == corpo["preview_id"])
            self.fila.remove(job)
            novo = dict(id=max(r["id"] for r in self.rois) + 1, name=self.nomes[job["label"]], color=[1, 2, 3], editable=True)
            self.rois.append(novo)
            return route.fulfill(json=self.estado())
        if nome == "nv-apply":
            novo = dict(id=max(r["id"] for r in self.rois) + 1, name="Heart_ai (2)", color=[255, 197, 67], editable=True)
            self.rois.append(novo)
            return route.fulfill(json=self.estado())
        if nome == "smooth":
            return route.fulfill(json=self.estado())
        if nome == "recolor":
            next(r for r in self.rois if r["id"] == corpo["roi"])["color"] = corpo["color"]
            return route.fulfill(json=self.estado())
        return route.fulfill(json={})


PAGINA = ('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"></head>'
          '<body style="margin:0;background:#050a14"><div id="root" style="height:960px"></div></body></html>')


def _abrir(pw, exe, movimento, back=None):
    import radai_dicom_tools
    if back is None:
        back = Backend()
    html = radai_dicom_tools.aplicar(PAGINA)
    nav = pw.chromium.launch(executable_path=exe, headless=True)
    pagina = nav.new_page(viewport={"width": 1600, "height": 1000}, locale="pt-BR",
                          reduced_motion="no-preference" if movimento else "reduce")
    erros = []
    pagina.on("pageerror", lambda e: erros.append(str(e)))
    pagina.route("**/api/contour-edit/**", back.atender)
    pagina.route("http://editor.test/", lambda r: r.fulfill(body=html, content_type="text/html; charset=utf-8"))
    pagina.goto("http://editor.test/")
    pagina.evaluate("RadaiContourEditor.open({inlineRoot:document.getElementById('root'),b:'x'})")
    pagina.wait_for_function("RadaiContourEditor.current()?.initialReady && !RadaiContourEditor.current().busy", timeout=15000)
    pagina.wait_for_function("!document.querySelector('.rce-nv-toggle').disabled", timeout=15000)
    return nav, pagina, back, erros


def _centro(pagina, plano, fx=.5, fy=.5):
    r = pagina.evaluate("p=>{const b=RadaiContourEditor.current().planes[p].canvas.getBoundingClientRect();"
                        "return [b.left,b.top,b.width,b.height]}", plano)
    return r[0] + r[2] * fx, r[1] + r[3] * fy


def teste_menu_do_cursor(pagina, movimento=False):
    print("-- o menu do cursor explode em oito icones e recolhe no sentido oposto%s --"
          % (" (com movimento)" if movimento else ""))
    x, y = _centro(pagina, "axial", .4, .45)
    pagina.mouse.click(x, y, button="right")
    pagina.wait_for_selector(".rce-radial[data-open=true]")
    if movimento:
        pagina.wait_for_timeout(500)
    itens = pagina.evaluate("""([ox,oy])=>[...document.querySelectorAll('.rce-radial button')].map(b=>{
        const r=b.getBoundingClientRect();return {label:b.getAttribute('aria-label'),dx:r.left+r.width/2-ox,dy:r.top+r.height/2-oy}})""", [x, y])
    nomes = [i["label"] for i in itens]
    checar("oito itens com nível e janela no menu radial", len(itens) == 8, nomes)
    checar("o seletor de contornos e o terceiro", len(nomes) > 2 and nomes[2] == "Contornos", nomes)
    dist = [round((i["dx"] ** 2 + i["dy"] ** 2) ** .5) for i in itens]
    checar("todos a 64 px do cursor", all(abs(d - 64) <= 2 for d in dist), dist)
    checar("o primeiro fica em cima do cursor", itens and abs(itens[0]["dx"]) < 2 and itens[0]["dy"] < -60, itens[:1])
    if movimento:
        abrir = pagina.evaluate("[...document.querySelectorAll('.rce-radial button')].map(e=>getComputedStyle(e).transitionDelay.split(',')[0].trim())")
        checar("ao abrir, sai do centro em ordem (atraso crescente)",
               abrir and abrir[0] == "0s" and abrir[-1] in ("0.154s", "0.15s"), abrir)
        atrasos = pagina.evaluate("""()=>{const m=document.querySelector('.rce-radial');m.dataset.closing='true';m.dataset.open='false';
            const b=[...m.querySelectorAll('button')].map(e=>getComputedStyle(e).transitionDelay.split(',')[0].trim());
            m.dataset.closing='';m.dataset.open='true';return b}""")
        checar("ao recolher, o ultimo a abrir e o primeiro a voltar (atraso invertido)",
               atrasos and atrasos[-1] == "0s" and atrasos[0] in ("0.126s", "0.13s"), atrasos)
        pagina.wait_for_timeout(500)
    indice = pagina.evaluate("RadaiContourEditor.current().planes.axial.index")
    pagina.mouse.wheel(0, 120)
    fechando = pagina.evaluate("(()=>{const m=document.querySelector('.rce-radial');return m?m.dataset.closing:'removido'})()")
    checar("a roda do mouse recolhe os icones", fechando == ("true" if movimento else "removido"), fechando)
    pagina.wait_for_function("!document.querySelector('.rce-radial')", timeout=2000)
    checar("e o corte anda com a mesma roda",
           pagina.evaluate("RadaiContourEditor.current().planes.axial.index") != indice)


def teste_gestos_do_cursor(pagina):
    print("-- Ctrl+roda amplia no ponto do mouse; o botão direito arrastado muda o diâmetro do pincel --")
    x, y = _centro(pagina, "axial", .4, .45)
    ler = lambda: pagina.evaluate("(()=>{const E=RadaiContourEditor.current(),p=E.planes.axial;return {zoom:p.zoom,d:E.toolbar.diameter,indice:p.index,tool:E.tool,ponto:p.hover}})()")
    pagina.evaluate("RadaiContourEditor.current().toolbar.setTool('brush');RadaiContourEditor.current().tool='brush'")
    pagina.mouse.move(x, y)
    antes = ler()
    pagina.keyboard.down("Control")
    for _ in range(4):
        pagina.mouse.wheel(0, -120)
    pagina.keyboard.up("Control")
    pagina.mouse.move(x + 30, y)
    pagina.mouse.move(x, y)
    depois = ler()
    checar("com o pincel na mão, Ctrl+roda amplia e não muda o diâmetro nem o corte", depois["zoom"] > 1.6 * antes["zoom"] and depois["d"] == antes["d"] and depois["indice"] == antes["indice"], (antes, depois))
    checar("o ponto sob o mouse fica parado", max(abs(a - b) for a, b in zip(antes["ponto"], depois["ponto"])) < .004, (antes["ponto"], depois["ponto"]))
    pagina.mouse.down(button="right")
    pagina.mouse.move(x + 24, y, steps=6)
    maior = ler()
    pagina.screenshot(path=os.environ["FOTO_DO_PINCEL"]) if os.environ.get("FOTO_DO_PINCEL") else None
    pagina.mouse.move(x + 8, y, steps=6)
    menor = ler()
    pagina.mouse.up(button="right")
    pagina.wait_for_timeout(120)
    checar("arrastar para a direita aumenta e voltar diminui, ao vivo", antes["d"] < menor["d"] < maior["d"], (antes["d"], menor["d"], maior["d"]))
    checar("o arrasto não abre o menu nem pinta", pagina.locator(".rce-radial").count() == 0 and not pagina.evaluate("RadaiContourEditor.current().session.can_undo"))
    pagina.mouse.click(x, y, button="right")
    pagina.wait_for_selector(".rce-radial[data-open=true]")
    checar("clique direito parado continua abrindo o menu", pagina.locator(".rce-radial button").count() == 8)
    pagina.keyboard.press("Escape")
    pagina.evaluate("d=>{const E=RadaiContourEditor.current();E.toolbar.setDiameter(d);Object.values(E.planes).forEach(p=>{p.zoom=1;p.pan=[0,0]})}", antes["d"])


def teste_aparencia(pagina, back):
    print("-- cor, opacidade, espessura e preenchimento valem nos cortes --")

    def ajustar(seletor, valor):
        pagina.evaluate("([s,v])=>{const e=document.querySelector(s);e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}))}",
                        [seletor, valor])

    def vermelho(fx, fy):

        return pagina.evaluate("""([fx,fy])=>{const c=RadaiContourEditor.current().planes.axial.canvas,
            d=c.getContext('2d').getImageData(Math.round(c.width*fx),Math.round(c.height*fy),1,1).data;return d[0]-d[1]}""", [fx, fy])

    def borda():
        return pagina.evaluate("""()=>{const c=RadaiContourEditor.current().planes.axial.canvas,y=Math.round(c.height*.45),
            d=c.getContext('2d').getImageData(0,y,Math.round(c.width/2),1).data;let n=0;
            for(let i=0;i<d.length;i+=4)if(d[i]-d[i+1]>90)n++;return n/devicePixelRatio}""")

    linha, fundo, alfa = '.rce-look [data-look=line]', '.rce-look [data-look=fill]', '.rce-roi-row .rce-alpha'
    pagina.locator(".rce-eye").nth(1).click()
    pagina.wait_for_function("RadaiContourEditor.current().visible.size===1")
    pagina.wait_for_function("RadaiContourEditor.current().planes.axial.layers.length===1")
    dentro = (.47, .46)
    cheio = vermelho(*dentro)
    checar("a estrutura aparece preenchida de leve", 15 < cheio < 90, cheio)
    ajustar(fundo, 0)
    checar("preenchimento zero deixa só a linha", abs(vermelho(*dentro)) < 6 and borda() > 0, (vermelho(*dentro), borda()))
    fina = borda()
    ajustar(linha, 6)
    checar("a linha engrossa no corte", borda() >= fina + 2, (fina, borda()))
    ajustar(fundo, 100)
    forte = vermelho(*dentro)
    ajustar(alfa, 40)
    meio = vermelho(*dentro)
    checar("a opacidade da lista enfraquece o preenchimento", forte > 150 and .25 * forte < meio < .6 * forte, (forte, meio))
    ajustar(alfa, 0)
    checar("opacidade zero some do corte", abs(vermelho(*dentro)) < 6 and borda() == 0, (vermelho(*dentro), borda()))
    ajustar(alfa, 100)
    ajustar(linha, 2)
    ajustar(fundo, 25)
    guardado = pagina.evaluate("JSON.parse(localStorage.getItem('radai.editor.look'))")
    checar("espessura e preenchimento ficam guardados", guardado == dict(line=2, fill=25), guardado)
    caixa = pagina.locator(".rce-swatch").first.bounding_box()
    checar("o seletor de cor é um retângulo pequeno", caixa["width"] <= 24 and caixa["height"] <= 18, caixa)
    pagina.evaluate("()=>{const e=document.querySelector('.rce-swatch');e.value='#0ac85a';e.dispatchEvent(new Event('change',{bubbles:true}))}")
    pagina.wait_for_function("RadaiContourEditor.current().session.rois[0].color[1]===200 && !RadaiContourEditor.current().busy")
    pedido = [c for n, c in back.pedidos if n == "recolor"]
    checar("trocar a cor vai para a sessão uma vez", len(pedido) == 1 and pedido[0]["roi"] == 1
           and pedido[0]["color"] == [10, 200, 90], pedido)
    pagina.locator(".rce-eye").nth(1).click()
    pagina.wait_for_function("RadaiContourEditor.current().visible.size===2")


def teste_seletor_e_zoom(pagina):
    print("-- o seletor de contornos e o zoom no cursor --")
    x, y = _centro(pagina, "axial", .35, .4)
    pagina.mouse.click(x, y, button="right")
    pagina.wait_for_selector(".rce-radial[data-open=true]")
    pagina.locator(".rce-radial button[aria-label='Contornos']").click()
    pagina.wait_for_selector(".rce-pick-menu[data-open=true]")
    opcoes = pagina.locator(".rce-pick [role=option]").all_inner_texts()
    checar("a lista traz as estruturas da sessao", opcoes == ["Heart_ai", "Lung_L_ai"], opcoes)
    pagina.locator(".rce-pick [role=option]", has_text="Lung_L_ai").click()
    checar("escolher troca a estrutura ativa", pagina.evaluate("RadaiContourEditor.current().roi") == 2)
    antes = pagina.evaluate("(()=>{const p=RadaiContourEditor.current().planes.axial;return [p.zoom,p.pan[0],p.pan[1]]})()")
    pagina.mouse.click(x, y, button="right")
    pagina.wait_for_selector(".rce-radial[data-open=true]")
    zoom = pagina.locator(".rce-radial button").nth(5)
    zoom.click()
    depois = pagina.evaluate("(()=>{const p=RadaiContourEditor.current().planes.axial;return [p.zoom,p.pan[0],p.pan[1]]})()")
    checar("o zoom + aumenta 25%", abs(depois[0] - antes[0] * 1.25) < 1e-6, (antes, depois))
    checar("e desloca o pan para manter o ponto sob o cursor", depois[1] != antes[1] and depois[2] != antes[2], depois)
    pagina.keyboard.press("Escape")
    pagina.evaluate("RadaiContourEditor.current().planes.axial.zoom=1;RadaiContourEditor.current().planes.axial.pan=[0,0]")


def teste_tecla_l_e_pan(pagina):
    print("-- a tecla L centraliza os planos no cursor; o botao do meio arrasta --")
    x, y = _centro(pagina, "coronal", .3, .35)
    pagina.mouse.move(x, y)
    pagina.mouse.move(x + 1, y)
    sob = pagina.evaluate("RadaiContourEditor.current().planes.coronal.hover")
    pagina.keyboard.press("l")
    pagina.wait_for_timeout(100)
    medidas = pagina.evaluate("""()=>{const E=RadaiContourEditor.current(),P=E.planes,ix=P.sagittal.index,iy=P.coronal.index,iz=P.axial.index,o={};
        for(const k of ['axial','coronal','sagittal']){const q=P[k],r=q.canvas.getBoundingClientRect(),kk=Math.min(r.width/(q.w*q.sx),r.height/(q.h*q.sy))*.94*q.zoom;
         const x0=r.width/2-q.w*q.sx*kk/2+q.pan[0],y0=r.height/2-q.h*q.sy*kk/2+q.pan[1],x=(k==='sagittal'?iy:ix)+.5,y=k==='axial'?iy+.5:q.h-iz-.5;
         o[k]=[x0+x*q.sx*kk-r.width/2,y0+y*q.sy*kk-r.height/2];}
        return {o:o,status:document.querySelector('.rce-main>.rce-status').textContent,ix:ix,iy:iy}}""")
    desvio = max(abs(v) for par in medidas["o"].values() for v in par)
    checar("a cruz fica no centro dos tres planos", desvio < .6, medidas["o"])
    checar("o sagital vai para a coluna sob o cursor", bool(sob) and medidas["ix"] == max(0, min(47, round(sob[0] * 48 - .5))),
           (sob, medidas["ix"]))
    checar("a tela avisa", "centralizados no cursor" in medidas["status"], medidas["status"])
    pagina.evaluate("document.querySelector('.rce-filter').focus()")
    antes = pagina.evaluate("RadaiContourEditor.current().planes.coronal.pan.slice()")
    pagina.keyboard.press("l")
    checar("digitando num campo, o L nao centraliza",
           pagina.evaluate("RadaiContourEditor.current().planes.coronal.pan.slice()") == antes)
    pagina.locator(".rce-filter").fill("")
    pagina.evaluate("document.activeElement.blur()")
    x, y = _centro(pagina, "axial", .5, .5)
    antes = pagina.evaluate("RadaiContourEditor.current().planes.axial.pan.slice()")
    pagina.mouse.move(x, y)
    pagina.mouse.down(button="middle")
    pagina.mouse.move(x + 30, y + 20, steps=4)
    pagina.mouse.up(button="middle")
    depois = pagina.evaluate("RadaiContourEditor.current().planes.axial.pan.slice()")
    checar("o botao do meio arrasta a imagem", abs(depois[0] - antes[0] - 30) < 1 and abs(depois[1] - antes[1] - 20) < 1,
           (antes, depois))
    checar("  sem trocar a ferramenta", pagina.evaluate("RadaiContourEditor.current().tool") != "pan")


def teste_suavizar_pela_lista(pagina, back):
    print("-- Suavizar... no menu dos tres pontos --")
    pagina.locator(".rce-roi-row").first.locator(".rce-dots").click()
    pagina.wait_for_selector(".rce-menu[data-open=true]")
    itens = pagina.locator(".rce-menu [role=menuitem]").all_inner_texts()
    checar("o menu tem centralizar, renomear e suavizar", len(itens) == 3 and itens[2] == "Suavizar…", itens)
    pagina.locator(".rce-menu [role=menuitem]").nth(2).click()
    pagina.wait_for_selector(".rce-smooth")
    valor = lambda: pagina.locator(".rce-smooth .rce-digits").get_attribute("data-text")
    checar("comeca em 2,0 mm", valor() == "2,0", valor())
    mais = pagina.locator(".rce-stepper button").nth(1)
    mais.click()
    mais.click()
    checar("dois cliques no + somam 1 mm", valor() == "3,0", valor())
    pagina.locator(".rce-smooth .rce-digits").evaluate("e=>e.parentElement.focus()")
    pagina.keyboard.press("ArrowDown")
    checar("a seta para baixo tira 0,5 mm", valor() == "2,5", valor())
    pagina.keyboard.press("End")
    checar("o teto e 10 mm, e o + desliga nele", valor() == "10,0" and mais.is_disabled(), valor())
    pagina.keyboard.press("ArrowDown")
    pagina.keyboard.press("ArrowDown")
    with pagina.expect_response(lambda r: r.url.endswith("/smooth")):
        pagina.locator(".rce-smooth button[type=submit]").click()
    enviado = [c for n, c in back.pedidos if n == "smooth"][-1]
    checar("a API recebe a estrutura e os milimetros", enviado.get("roi") == 1 and enviado.get("mm") == 9.0, enviado)
    pagina.wait_for_function("!document.querySelector('.rce-smooth')")
    checar("a tela marca a edicao", pagina.evaluate("RadaiContourEditor.current().dirty") is True)


def teste_barra_da_ia(pagina, back):
    print("-- Segmentar com IA: painel lateral --")
    pagina.locator('[data-dicom-tool="fit"]').click()
    pagina.locator(".rce-nv-toggle").click()
    pagina.wait_for_function("document.querySelector('.rce-nv-bar').dataset.open==='true'")
    estado = pagina.evaluate("""()=>{const t=k=>document.querySelector('[data-dicom-tool="'+k+'"]');const bar=document.querySelector('.rce-nv-bar');
        const r=bar.getBoundingClientRect(),f=document.querySelector('.rce-plane-frame').getBoundingClientRect();
        return {inert:bar.inert,brush:t('brush').disabled,zoom:t('zoomIn').disabled,fit:t('fit').disabled,
         lateral:r.left>f.left+f.width*.5&&r.top<f.bottom&&r.right<=f.right+1,linha:document.querySelector('.rce-roi-row button').disabled,
         olho:document.querySelector('.rce-roi-row .rce-eye').disabled}}""")
    checar("os controles abrem à direita", estado["lateral"] and not estado["inert"], estado)
    checar("as ferramentas de edição ficam bloqueadas e o zoom continua ativo",
           estado["brush"] and not estado["zoom"] and not estado["fit"], estado)
    checar("a lista fica so para ver (o olho continua)", estado["linha"] and not estado["olho"], estado)
    opcoes = pagina.locator(".rce-nv-pick select option").all_inner_texts()
    checar("o seletor comeca em identificar pelo clique, com os grupos",
           opcoes[:1] == ["Identificar pelo clique"] and "Liver" in opcoes and "Aorta" in opcoes, opcoes)
    modelos = pagina.locator(".rce-nv-tpl select option").all_inner_texts()
    checar("a lista de cliques oferece os protocolos", modelos[:1] == ["Sem lista: uma estrutura por vez"]
           and any("Tórax / Mama" in m for m in modelos), modelos)
    digitos = lambda: pagina.locator(".rce-nv-smooth .rce-digits").get_attribute("data-text")
    menos = pagina.locator(".rce-nv-smooth .rce-nv-step").nth(0)
    checar("a IA sempre inicia com suavizacao no backend", digitos() == "1,0", digitos())
    pagina.locator(".rce-nv-help summary").click()
    menos.click()
    checar("suavizacao da IA permanece positiva", menos.is_disabled() and digitos() == "0,5", digitos())
    pagina.locator(".rce-nv-help summary").click()
    pagina.locator(".rce-nv-pick select").select_option("5")
    checar("escolher uma estrutura muda o aviso", "Liver" in pagina.locator(".rce-nv-banner").inner_text())
    x, y = _centro(pagina, "axial", .5, .5)
    with pagina.expect_response(lambda r: r.url.endswith("/ai-point")):
        pagina.mouse.click(x, y)
    pedido = [c for n, c in back.pedidos if n == "ai-point"][-1]
    checar("o clique pede uma estrutura nova (roi 0)", pedido.get("roi") == 0 and pedido.get("label") == 5, pedido)
    pagina.wait_for_function("!document.querySelector('.rce-nv-actions .rce-primary').disabled")
    with pagina.expect_response(lambda r: r.url.endswith("/nv-apply")):
        pagina.locator(".rce-nv-actions .rce-primary").click()
    aplicado = [c for n, c in back.pedidos if n == "nv-apply"][-1]
    checar("suaviza antes da previa, sem reaplicar", aplicado.get("preview_id") == "P1" and "smooth_mm" not in aplicado and pedido["smooth_mm"] == .5, aplicado)
    pagina.wait_for_function("RadaiContourEditor.current().roi===3")
    lista = pagina.locator(".rce-roi-name").all_inner_texts()
    checar("a estrutura entra na lista com o nome livre", "Heart_ai (2)" in lista, lista)
    checar("a barra continua aberta e volta a identificar pelo clique",
           pagina.evaluate("document.querySelector('.rce-nv-bar').dataset.open==='true'"
                           "&&document.querySelector('.rce-nv-pick select').value===''"))
    checar("a suavizacao nao volta a zero depois de inserir", digitos() == "0,5", digitos())
    checar("e fica guardada na estacao", pagina.evaluate("localStorage.getItem('radai.editor.nvSmooth')") == "0.5")
    checar("a tela confirma", "Inserida na lista" in pagina.locator(".rce-main>.rce-status").inner_text())
    pagina.keyboard.press("Escape")
    pagina.wait_for_function("document.querySelector('.rce-nv-bar').dataset.open==='false'")
    checar("Esc fecha a barra e devolve as ferramentas",
           pagina.evaluate("!document.querySelector('[data-dicom-tool=\"brush\"]').disabled&&document.querySelector('.rce-nv-bar').inert"))
    checar("e solta o modelo", any(n == "nv-release" for n, _ in back.pedidos))


def teste_lista_de_cliques(pagina, back):
    print("-- Lista de cliques do protocolo: tres cliques seguidos, fila e insercao --")
    pagina.locator(".rce-nv-toggle").click()
    pagina.wait_for_function("document.querySelector('.rce-nv-bar').dataset.open==='true'")
    pagina.locator(".rce-nv-tpl select").select_option("padrao:torax_mama")
    cartoes = pagina.locator(".rce-nv-card")
    nomes = cartoes.all_inner_texts()
    checar("os cartoes seguem o protocolo", [n.strip() for n in nomes] == ["Coração", "Pulmão direito", "Medula"], nomes)
    atual = lambda: pagina.evaluate("[...document.querySelectorAll('.rce-nv-card')].findIndex(c=>c.getAttribute('aria-current')==='step')")
    checar("a lista carregada fica armada, sem cartao ativo", atual() == -1
           and pagina.evaluate("document.querySelector('.rce-nv-bar').dataset.armed") == "true", atual())
    checar("o aviso manda apertar o Fast Click", "Fast Click" in pagina.locator(".rce-nv-banner").inner_text())
    pagina.locator(".rce-nv-fast").click()
    checar("o Fast Click realca o primeiro cartao", atual() == 0, atual())
    checar("o aviso pede o primeiro", "Coração" in pagina.locator(".rce-nv-banner").inner_text())
    checar("o seletor aceita estruturas adicionais", pagina.locator(".rce-nv-pick").is_visible())
    for i, (fx, fy) in enumerate(((.5, .55), (.3, .45), (.5, .8))):
        x, y = _centro(pagina, "axial", fx, fy)
        with pagina.expect_response(lambda r: r.url.endswith("/nv-queue")):
            pagina.mouse.click(x, y)
        if i == 0:
            checar("o primeiro clique ja ativa o segundo cartao", atual() == 1, atual())
            estado = pagina.evaluate("document.querySelectorAll('.rce-nv-card')[0].dataset.state")
            checar("e o primeiro mostra o spinner", estado in ("queued", "running"), estado)
    pedidos = [c for n, c in back.pedidos if n == "nv-queue"]
    checar("tres cliques, tres pedidos na ordem dos cartoes", [c["label"] for c in pedidos] == [51, -1, 52],
           [c["label"] for c in pedidos])
    checar("revisao e suavizacao no pedido da fila", all(c["revision"] and c["smooth_mm"] == .5 for c in pedidos), pedidos[-1])
    checar("depois do ultimo, nenhum cartao fica ativo", atual() == -1, atual())
    pagina.wait_for_function("[...document.querySelectorAll('.rce-nv-card')].every(c=>c.dataset.state==='ready')", timeout=15000)
    checar("nenhuma estrutura da fila é aplicada sem confirmação", not any(n=='nv-apply' and c['preview_id'].startswith('Q') for n,c in back.pedidos))
    for i in range(3):
        cartoes.nth(i).click()
        pagina.locator(".rce-nv-actions .rce-primary").click()
        pagina.wait_for_function("i=>document.querySelectorAll('.rce-nv-card')[i].dataset.state==='done'", arg=i)
    checar("adicionar à sessão não grava um arquivo", not any(n=='save' for n, _ in back.pedidos))

    aplicados = [c for n, c in back.pedidos if n == "nv-apply" and str(c.get("preview_id", "")).startswith("Q")]
    checar("três confirmações individuais, sem segunda suavização",
           len(aplicados) == 3 and all("smooth_mm" not in c for c in aplicados), aplicados)
    lista = pagina.locator(".rce-roi-name").all_inner_texts()
    checar("as tres estruturas entram na lista", all(n in lista for n in ("Heart_ai", "Lung_R_ai", "SpinalCord_ai")), lista)
    checar("o contador fecha a lista", "3 / 3" in pagina.locator(".rce-nv-queue-count").inner_text())
    checar("o aviso diz que a lista terminou", "Lista concluída" in pagina.locator(".rce-nv-banner").inner_text())
    pagina.get_by_role("button", name="Limpar lista").click()
    checar("limpar a lista volta ao modo de uma estrutura",
           not pagina.locator(".rce-nv-queue").is_visible() and pagina.locator(".rce-nv-pick").is_visible())
    pagina.locator(".rce-nv-tpl select").select_option("padrao:torax_mama")
    pagina.locator(".rce-nv-fast").click()
    pagina.locator(".rce-nv-skip").click()
    checar("pular passa para o segundo e marca o primeiro", atual() == 1
           and pagina.evaluate("document.querySelectorAll('.rce-nv-card')[0].dataset.state") == "skipped", atual())
    pagina.keyboard.press("Escape")
    checar("Esc tambem pula, sem fechar a barra", atual() == 2
           and pagina.evaluate("document.querySelector('.rce-nv-bar').dataset.open") == "true", atual())
    checar("o contador mostra as puladas", "2 pulada" in pagina.locator(".rce-nv-queue-count").inner_text(),
           pagina.locator(".rce-nv-queue-count").inner_text())
    pagina.locator(".rce-nv-card").nth(0).click()
    checar("clicar no cartao pulado volta a ele", atual() == 0, atual())
    checar("o Fast Click nao repete pedido ao pular", len([n for n, _ in back.pedidos if n == "nv-queue"]) == 3)
    pagina.locator(".rce-nv-tpl select").select_option("padrao:torax_mama")
    checar("repetir protocolo não duplica os cartões", cartoes.count() == 3)
    pagina.locator(".rce-nv-pick select").select_option("5")
    pagina.get_by_role("button",name="Adicionar à fila").click()
    checar("estrutura avulsa acrescentada sem perder o protocolo", cartoes.count() == 4)
    pagina.get_by_role("button", name="Limpar lista").click()
    pagina.keyboard.press("Escape")


def teste_seguranca_studio(pagina, back):
    print("-- Studio, continuidade da seleção e bloqueios --")
    pagina.locator(".rce-nv-toggle").click()
    back.auto = True
    back.overlay_error = True
    inicio = len(back.pedidos)
    pagina.evaluate("""() => {
        const original=window.fetch;
        window.fetch=async function(...args){
          const r=await original.apply(window,args);
          if(String(args[0]).endsWith('/ai-point')&&JSON.parse(args[1].body).label===null){
            const p=RadaiContourEditor.current().planes.axial;
            p.range.value=Number(p.range.value)+1;
            p.range.dispatchEvent(new Event('input'));
          }
          return r;
        }
    }""")
    x,y=_centro(pagina,"axial")
    pagina.mouse.click(x,y,button="right")
    pagina.wait_for_selector(".rce-radial[data-open=true]")
    pagina.keyboard.press("Escape")
    checar("direito abre o radial sem enviar exclusão", not any(n=="ai-point" for n,_ in back.pedidos[inicio:]))
    with pagina.expect_response(lambda r: "/overlay?" in r.url and "preview_id=" in r.url and r.status==409):
        pagina.mouse.click(x,y)
    pagina.wait_for_function("document.querySelector('.rce-main>.rce-status').dataset.error==='true'")
    pontos=[d for n,d in back.pedidos[inicio:] if n=="ai-point"]
    checar("identificação e previsão usam a mesma amostra após rolagem",
           len(pontos)==2 and pontos[0]['samples']==pontos[1]['samples'] and pontos[1]['label']==5,pontos)
    checar("prévia com erro permanece bloqueada",pagina.locator(".rce-nv-actions .rce-primary").is_disabled())
    pagina.keyboard.press("Enter")
    checar("Enter não aceita prévia invisível",not any(n=="nv-apply" for n,_ in back.pedidos[inicio:]))


class ListaComprida(Backend):
    """Treze estruturas e uma fila que falha por memória na primeira passada."""
    NOMES = ("Fígado", "Baço", "Rim esquerdo", "Rim direito", "Estômago", "Pâncreas", "Vesícula biliar", "Duodeno",
             "Aorta", "Veia cava inferior", "Medula", "Adrenal direita", "Adrenal esquerda")

    def __init__(self):
        super().__init__()
        self.sem_memoria = True

    def atender(self, route):
        nome = urlparse(route.request.url).path.rsplit("/", 1)[-1]
        if nome == "nv-catalog":
            self.pedidos.append((nome, None))
            return route.fulfill(json=dict(
                labels=[dict(id=100 + i, name=n, roi="R%d_ai" % i, label="R%d_ai" % i, color=[200, 90, 40], group="abdomen")
                        for i, n in enumerate(self.NOMES)],
                templates=[dict(id="padrao:abd", name="Upper abdomen", origin="padrao",
                                labels=[100 + i for i in range(len(self.NOMES))])]))
        if nome == "nv-queue-state":
            for j in self.fila:
                if self.sem_memoria:
                    j.update(state="failed", error_code="LOW_MEMORY")
                elif j["state"] == "queued":
                    j.update(state="running", blocks=3, max_blocks=8)
        return super().atender(route)


def teste_pular_e_repetir(pw, exe):
    print("-- Pular fica no lugar, e o que falhou por memoria se repete sem novo clique --")
    nav, p, back, erros = _abrir(pw, exe, False, ListaComprida())
    try:
        p.evaluate("document.getElementById('root').style.height='100vh'")
        p.set_viewport_size(dict(width=1280, height=720))
        p.wait_for_timeout(300)
        p.locator(".rce-nv-toggle").click()
        p.wait_for_selector(".rce-nv-tpl option[value='padrao:abd']", state="attached")
        p.locator(".rce-nv-tpl select").select_option("padrao:abd")
        p.locator(".rce-nv-fast").click()
        pular = p.locator(".rce-nv-skip")
        caixa = pular.bounding_box()
        alvo = (caixa["x"] + caixa["width"] / 2, caixa["y"] + caixa["height"] / 2)
        for _ in range(11):

            p.mouse.click(*alvo)
        puladas = p.evaluate("[...document.querySelectorAll('.rce-nv-card')].map(c=>c.dataset.state)")
        checar("onze cliques seguidos no mesmo ponto pulam onze estruturas", puladas == ["skipped"] * 11 + ["todo"] * 2, puladas)
        depois = pular.bounding_box()
        checar("e o botão continua sob o cursor", all(depois[k] + 5 < v < depois[k] + depois[lado] - 5
               for k, v, lado in (("x", alvo[0], "width"), ("y", alvo[1], "height"))), (alvo, depois))
        p.mouse.click(*_centro(p, "axial", .45, .45))
        p.mouse.click(*_centro(p, "axial", .55, .55))
        p.wait_for_function("document.querySelectorAll('.rce-nv-card[data-state=failed]').length===2", timeout=8000)
        titulo = p.locator(".rce-nv-card[data-state=failed]").first.get_attribute("title")
        checar("o cartão diz que falta memória na estação", "memória livre" in titulo, titulo)
        repetir = p.get_by_role("button", name="Tentar de novo")
        checar("aparece o botão Tentar de novo", repetir.is_visible())
        antes = [c["sample"] for n, c in back.pedidos if n == "nv-queue"]
        back.sem_memoria = False
        back.fila.clear()
        repetir.click()
        p.wait_for_function("document.querySelectorAll('.rce-nv-card[data-state=ready]').length===2", timeout=9000)
        todos = [c["sample"] for n, c in back.pedidos if n == "nv-queue"]
        checar("os dois pontos vão de novo, iguais", len(antes) == 2 and todos[2:] == antes, todos)
        checar("e o botão some", not repetir.is_visible())
        checar("nenhum erro de JS na lista comprida", not erros, erros)
    finally:
        nav.close()


def teste_digitos_animados(pagina):
    print("-- os digitos do stepper trocam com a animacao de entrada e saida --")
    pagina.locator(".rce-roi-row").first.locator(".rce-dots").click()
    pagina.locator(".rce-menu [role=menuitem]").nth(2).click()
    pagina.wait_for_selector(".rce-smooth")
    pagina.locator(".rce-stepper button").nth(1).click()
    info = pagina.evaluate("""()=>{const box=document.querySelector('.rce-menu .rce-digits');
        const ent=box.querySelector('.t-digit[data-in]'),sai=box.querySelector('.t-digit[data-out]');
        return {ent:ent&&getComputedStyle(ent).animationName,sai:sai&&getComputedStyle(sai).animationName,
         dir:getComputedStyle(box).getPropertyValue('--dir').trim(),fixos:box.children.length}}""")
    checar("o digito novo entra e o velho sai", info["ent"] == "rce-digit-in" and info["sai"] == "rce-digit-out", info)
    checar("subindo, a direcao e para cima", info["dir"] == "1", info)
    pagina.locator(".rce-stepper button").nth(0).click()
    checar("descendo, a direcao inverte",
           pagina.evaluate("getComputedStyle(document.querySelector('.rce-menu .rce-digits')).getPropertyValue('--dir').trim()") == "-1")
    pagina.wait_for_timeout(900)
    checar("ao fim, so os digitos novos ficam",
           pagina.evaluate("document.querySelectorAll('.rce-menu .rce-digits .t-digit[data-out]').length") == 0)
    pagina.keyboard.press("Escape")


def teste_menu_da_cena(p):
    print("-- o botao direito no 3D separa as estruturas e abre a edicao --")
    c = p.locator('.rce-pane[data-plane=scene] canvas').first.bounding_box()

    alvo = p.evaluate("""([x0,y0,w,h])=>{const v=RadaiContourEditor.current().sceneViewer;
        for(let y=y0+4;y<y0+h;y+=4)for(let x=x0+4;x<x0+w;x+=4){const k=v.pick(x,y);if(k)return {x,y,id:k.id,point:k.point}}
        return null}""", [c['x'], c['y'], c['width'], c['height']])
    checar("a cena diz qual estrutura está sob o cursor", bool(alvo) and 1 <= int(alvo['id']) <= 15, alvo)
    if not alvo:
        return
    k = int(alvo['id'])
    checar("e em que ponto do paciente, mesmo com a vista separada",
           k - .1 <= alvo['point'][0] <= k + 2.1 and -.1 <= alvo['point'][1] <= 2.1 and -.1 <= alvo['point'][2] <= 3.1, alvo)
    menu = lambda: p.evaluate("[...document.querySelectorAll('.rce-radial button')].map(b=>b.getAttribute('aria-label'))")
    antes = p.locator('.rce-explode input').input_value()
    p.mouse.click(alvo['x'], alvo['y'], button="right")
    p.wait_for_selector(".rce-radial[data-open=true]")
    nomes = menu()
    checar("o menu traz separar e editar primeiro", len(nomes) == 8 and nomes[0] in ("Explodir", "Reunir")
           and nomes[1] == "Editar contorno", nomes)
    p.locator(".rce-radial button").first.click()
    p.wait_for_timeout(700)
    checar("separar pelo menu muda a vista", p.locator('.rce-explode input').input_value() != antes)
    p.locator(".rce-explode button").click()
    p.wait_for_timeout(700)
    p.mouse.click(alvo['x'], alvo['y'], button="right")
    p.wait_for_selector(".rce-radial[data-open=true]")
    p.locator(".rce-radial button[aria-label='Editar contorno']").click()
    p.wait_for_function("RadaiContourEditor.current().tool==='brush'")
    checar("editar leva aos cortes com a estrutura clicada e o pincel",
           p.evaluate("String(RadaiContourEditor.current().roi)") == alvo['id']
           and p.locator('[data-plane=axial] canvas').first.is_visible())


def teste_reconstrucao_sob_demanda(pw, exe):
    class Studio(Backend):
        def __init__(self):
            super().__init__()
            self.rois.extend(dict(id=k,name="AtrialAppendageLeft_Long_"+str(k),
                                  color=[63,190,160],editable=True) for k in range(3,16))
            for row in self.rois:
                row["geometry"]="0.1"

        def atender(self, route):
            if not route.request.url.endswith('/scene'):
                return super().atender(route)
            p=route.request.post_data_json
            assert len(p["rois"]) == 1 and len(p["studio"]) == 15
            k=p["rois"][0]
            self.pedidos.append(("scene",k))
            mesh=dict(roi=k,color=[85,139,220],geometry_revision=self.rev,
                      vertices=[[k,0,1],[k,2,0],[k,0,3],[k+2,1,2]],
                      faces=[[0,1,2],[1,3,2],[0,3,2],[0,3,1]])
            return route.fulfill(json=dict(session="S",uid="x",frame_uid="f",
                                           revision=self.rev,skipped=[],meshes=[mesh]))

    nav, p, back, errors = _abrir(pw, exe, False, Studio())
    try:
        def count():
            return sum(name == "scene" for name, value in back.pedidos)
        p.set_default_timeout(45000)
        p.evaluate("document.getElementById('root').style.height='100vh'")
        p.set_viewport_size(dict(width=1440,height=900))
        p.wait_for_timeout(400)
        a,s,c = [p.locator('.rce-pane[data-plane="'+k+'"]').bounding_box()
                 for k in ['axial','sagittal','coronal']]
        checar("axial central e laterais empilhadas dentro do visor",
               a['width']>s['width'] and s['x']==c['x'] and s['y']+s['height']<=c['y']
               and c['y']+c['height']<=900)
        checar("todas as estruturas visíveis sem iniciar o 3D",
               not count() and p.evaluate("RadaiContourEditor.current().visible.size")==15)
        checar("nomes da lista cabem em uma linha",p.locator('.rce-roi-name').evaluate_all(
               'els=>els.length===15 && els.every(e=>e.scrollWidth<=e.clientWidth+1)'))
        p.locator('.rce-recon-toggle').click()
        p.wait_for_function("RadaiContourEditor.current().sceneComplete")
        checar("uma solicitação de cada vez",count()==15)
        p.locator('.rce-explode button').click()
        checar("separar os objetos da cena",p.locator('.rce-explode input').input_value()=='100')
        p.locator('.rce-recon-toggle').click()
        p.locator('[data-plane=axial] input').press('ArrowRight')
        p.locator('.rce-recon-toggle').click()
        p.wait_for_timeout(250)
        checar("trocar o corte preserva as superfícies",count()==15)
        desenhadas="RadaiContourEditor.current().scene.meshes.length"
        p.locator('.rce-eye').first.click()
        p.wait_for_function(desenhadas+"===14")
        checar("esconder uma estrutura tira só ela da cena, sem nova conta",count()==15 and
               not p.locator('.rce-scene-message').is_visible())
        p.locator('.rce-eye').first.click()
        p.wait_for_function(desenhadas+"===15")
        checar("mostrar de novo usa a superfície guardada",count()==15 and not errors,errors)
        teste_menu_da_cena(p)
        checar("nenhum erro de JS no 3D",not errors,errors)
    finally:
        nav.close()


def main():
    from playwright.sync_api import sync_playwright
    exe = _chromium()
    if not exe:
        print("PULADO: Chromium do Playwright nao encontrado em %LOCALAPPDATA%\\ms-playwright")
        return 0
    with sync_playwright() as pw:
        teste_reconstrucao_sob_demanda(pw, exe)
        teste_pular_e_repetir(pw, exe)
        nav, pagina, back, erros = _abrir(pw, exe, movimento=False)
        try:
            teste_aparencia(pagina, back)
            teste_menu_do_cursor(pagina)
            teste_gestos_do_cursor(pagina)
            teste_seletor_e_zoom(pagina)
            teste_tecla_l_e_pan(pagina)
            teste_suavizar_pela_lista(pagina, back)
            teste_barra_da_ia(pagina, back)
            teste_lista_de_cliques(pagina, back)
            teste_seguranca_studio(pagina, back)
            checar("nenhum erro de JS na pagina", not erros, erros)
        finally:
            nav.close()
        nav, pagina, back, erros = _abrir(pw, exe, movimento=True)
        try:
            teste_menu_do_cursor(pagina, movimento=True)
            teste_digitos_animados(pagina)
            checar("nenhum erro de JS com movimento", not erros, erros)
        finally:
            nav.close()
    print("=" * 64)
    if FALHAS:
        print("FALHOU: %d de %d checagens" % (len(FALHAS), len(OK) + len(FALHAS)))
    else:
        print("OK: %d checagens, todas passaram" % len(OK))
    print("=" * 64)
    return 1 if FALHAS else 0


if __name__ == "__main__":
    sys.exit(main())
