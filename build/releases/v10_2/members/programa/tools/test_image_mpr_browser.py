"""O MPR do JPEG para DICOM não some quando a tela repete o pedido ou o servidor demora, e o aceite só vale para a geometria conferida nele."""
import json
from pathlib import Path
import sys

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import radai_bridge
import radai_image_screen as tela
import radai_task_help
from test_editor_cursor_ia_browser import FALHAS, OK, _chromium, _png, checar

APOIO = """
function bgEl(id){return document.getElementById(id)}
function bgTexto(e,t){if(e)e.textContent=t}
function bgBrilho(e,on){if(e)e.dataset.brilho=on?'1':''}
function bgF(t){return t}
function bgTrad(){}
function bgMsg(){}
"""
PAGINA = """<!doctype html><meta charset="utf-8"><div id="im_mpr_linha_rot"></div><div id="im_mpr_linha"></div>
<div id="im_mpr_coluna_rot"></div><div id="im_mpr_coluna"></div><script>%s</script><script>%s</script>
<script>IM.atual={bilhete:'B1',n:20};var G={espacamento_mm:[.8,.8],espessura_mm:5,orientacao:'axial'};
imEstado=function(){return {}};imGeometriaDe=function(){return G};</script>"""
PONTE = """<!doctype html><meta charset="utf-8"><div id="dc_bloco_imagem">%s</div>
<button id="dc_converter" onclick="dcConverter()">Converter</button><div id="dc_conv"></div><script>%s</script>
<script>function serie(b,n){return {imagem:true,bilhete:b,descricao:'RM T2 AXIAL',modalidade:'JPEG/PNG',cortes:n,n:n,
matriz:'64x64',sugestoes:{modalidade:'MR',orientacao:'axial',espessura_mm:5,espacamento_mm:.8,fov_mm:240}}}
DC.fonte='pasta';BG.destinos=['destino'];DC.series=[serie('A',20),serie('B',20),serie('U',1)];
function ir(i){DC.marcadas={};DC.marcadas[i]=true;DC.nav=[i];dcVoltarA(2);dcEtapa(3);dcAbrir(i)}
</script>"""
FALTA, FALHOU, CONFERIDA = tela.COBRA_A_CONFIRMACAO, "não consegui reconstruir o MPR", "confirmada"


def aceite(nav):
    modo, presos, mpr, conversoes = ["ok"], [], [], []

    def atender(route):
        url = route.request.url
        if "/api/imagem/mpr" in url:
            mpr.append(url)
            if modo[0] == "preso":
                presos.append(route)
                return
            if modo[0] == "falha":
                return route.fulfill(status=500, body="")
            return route.fulfill(body=_png(), content_type="image/png")
        corpo = {"achados": [], "decidiveis": ["ordem"]}
        if url.endswith("/etapa/converter"):
            conversoes.append(route.request.post_data_json)
            corpo = {"conversao": "c%d" % len(conversoes), "exportadas": []}
        return route.fulfill(body=json.dumps(corpo), content_type="application/json")

    def soltar(quais):
        for r in quais:
            try:
                r.fulfill(body=_png(), content_type="image/png")
            except Exception:
                pass

    def pronto():
        p.wait_for_timeout(550)
        p.wait_for_function("[...document.querySelectorAll('.im-mpr-q img')].filter(i=>i.complete&&i.naturalWidth).length===2")

    def abrir(i):
        p.evaluate("i=>ir(i)", i)
        p.wait_for_function("!document.getElementById('dc_converter').disabled")
        if p.is_visible("#im_sem_tc"):
            p.click("#im_sem_tc")

    def converter():
        n = len(conversoes)
        p.wait_for_function("!document.getElementById('dc_converter').disabled")
        p.click("#dc_converter")
        p.wait_for_timeout(150)
        return len(conversoes) - n

    def situacao():
        t = p.locator("#im_conf_estado")
        return p.get_attribute("#im_conf_escala", "aria-pressed") == "true", t.inner_text() if t.count() else ""

    def confirmar():
        p.click("#im_conf_escala")
        return situacao()

    p = nav.new_page()
    erros = []
    p.on("pageerror", lambda e: erros.append(str(e)))
    p.route("**/api/**", atender)
    js = radai_bridge.JS_COMUM + radai_task_help.script_bridge() + radai_bridge.JS
    p.route("http://ponte.test/", lambda r: r.fulfill(body=PONTE % (tela.ajuste(), js), content_type="text/html"))
    p.goto("http://ponte.test/")

    abrir(0)
    pronto()
    checar("antes de confirmar, a tela diz que falta conferir", situacao() == (False, FALTA), situacao())
    checar("confirmar uma vez e converter bastam", confirmar() == (True, CONFERIDA) and converter() == 1, situacao())
    for nome, mudar in (("a espessura", lambda: p.fill("#im_esp", "4")),
                        ("a distância entre cortes", lambda: p.fill("#im_entre", "6")),
                        ("a orientação deduzida da descrição", lambda: p.fill("#im_desc", "RM T2 CORONAL")),
                        ("a orientação escolhida", lambda: p.select_option("#im_ori", "sagital")),
                        ("a escala", lambda: p.fill("#im_esc", "0,9")),
                        ("a ordem", lambda: p.click("#im_inverter"))):
        mudar()
        s = situacao()
        checar("mudar %s desfaz o aceite e não converte" % nome, s == (False, FALTA) and converter() == 0, s)
        pronto()
        checar("  e conferir de novo libera", confirmar() == (True, CONFERIDA) and converter() == 1, situacao())
    g = conversoes[-1]["series"][0]["imagem"]["geometria"]
    checar("a conversão leva a geometria conferida", g["espessura_mm"] == 4 and g["entre_cortes_mm"] == 6
           and g["orientacao"] == "sagital" and g["espacamento_mm"] == [.9, .9] and g["ordem_invertida"] is True, g)
    p.fill("#im_entre", "6,0")
    p.fill("#im_desc", "RM T2 SAGITAL FS")
    checar("o mesmo valor escrito de outro jeito não pede novo aceite", situacao()[0] and converter() == 1, situacao())

    abrir(1)
    pronto()
    checar("a outra série não herda o aceite", situacao() == (False, FALTA) and converter() == 0, situacao())
    abrir(0)
    checar("voltar à primeira série mantém o aceite dela", situacao() == (True, CONFERIDA) and converter() == 1, situacao())

    modo[0] = "preso"
    p.fill("#im_esp", "7")
    p.fill("#im_entre", "")
    p.wait_for_timeout(600)
    checar("com o MPR a caminho, confirmar não vale", len(presos) == 2 and confirmar() == (False, FALTA), situacao())
    p.fill("#im_esp", "8")
    soltar(presos)
    p.wait_for_timeout(100)
    checar("a resposta do ajuste anterior não vale para o novo", confirmar() == (False, FALTA), situacao())
    p.wait_for_timeout(600)
    da_primeira = presos[:]
    p.evaluate("ir(1)")
    p.fill("#im_esp", "9")
    p.wait_for_timeout(600)
    soltar(da_primeira)
    p.wait_for_timeout(100)
    checar("nem a de outra série", confirmar() == (False, FALTA) and "b=B" in mpr[-1], situacao())
    soltar(presos)
    pronto()
    checar("  e a resposta certa libera", confirmar() == (True, CONFERIDA) and converter() == 1, situacao())

    modo[0] = "falha"
    p.fill("#im_esp", "3")
    p.wait_for_function("document.querySelectorAll('.im-mpr-q button').length===2", timeout=9000)
    checar("se o MPR falha, a tela diz isso e não aceita", situacao() == (False, FALHOU)
           and confirmar() == (False, FALHOU) and converter() == 0, situacao())
    modo[0] = "ok"
    p.locator("#im_mpr_linha button").click()
    pronto()
    checar("  e a nova tentativa funciona", situacao() == (False, FALTA) and confirmar() == (True, CONFERIDA)
           and converter() == 1, situacao())

    p.evaluate("IM_MPR_DEMORA=700")
    modo[0], presos[:] = "preso", []
    p.fill("#im_esp", "2")
    p.wait_for_function("document.querySelectorAll('.im-mpr-q button').length===2", timeout=5000)
    checar("se o servidor não responde, a tela diz e oferece tentar de novo", situacao() == (False, FALHOU)
           and confirmar() == (False, FALHOU), situacao())
    soltar(presos)
    pronto()
    checar("  a resposta que chega depois ainda vale", p.locator(".im-mpr-q button").count() == 0
           and confirmar() == (True, CONFERIDA) and converter() == 1, situacao())
    p.fill("#im_esp", "1,5")
    p.wait_for_function("document.querySelectorAll('.im-mpr-q button').length===2", timeout=5000)
    modo[0] = "ok"
    p.locator("#im_mpr_linha button").click()
    pronto()
    checar("  e tentar de novo pede outra vez, sem perder o ajuste", p.input_value("#im_esp") == "1,5"
           and p.locator(".im-mpr-q button").count() == 0 and confirmar() == (True, CONFERIDA)
           and converter() == 1, situacao())
    p.wait_for_function("DC.etapa===5")
    s, etapa = confirmar(), p.evaluate("[DC.etapa,DC.conversao]")
    checar("tirar a confirmação descarta a conversão já feita", s == (False, FALTA) and etapa == [3, ""], etapa)

    n = len(mpr)
    abrir(2)
    checar("uma imagem só converte com a confirmação, sem MPR", confirmar() == (True, CONFERIDA)
           and converter() == 1 and len(mpr) == n, situacao())
    checar("nenhum erro de JS no ajuste da imagem", not erros, erros)
    p.close()


def main():
    from playwright.sync_api import sync_playwright
    exe = _chromium()
    if not exe:
        print("PULADO: Chromium do Playwright nao encontrado em %LOCALAPPDATA%\\ms-playwright")
        return 0
    pedidos, falhas = [], [0]

    def atender(route):
        pedidos.append(route.request.url)
        if falhas[0] > 0:
            falhas[0] -= 1
            return route.fulfill(status=500, body="")
        return route.fulfill(body=_png(), content_type="image/png")

    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=exe, headless=True)
        try:
            p = nav.new_page()
            erros = []
            p.on("pageerror", lambda e: erros.append(str(e)))
            p.route("**/api/imagem/mpr**", atender)
            p.route("http://mpr.test/", lambda r: r.fulfill(body=PAGINA % (APOIO, tela.JS), content_type="text/html"))
            p.goto("http://mpr.test/")
            prontas = "[...document.querySelectorAll('img')].filter(i=>i.complete&&i.naturalWidth).length===2"
            p.evaluate("()=>{imMpr();imMpr()}")
            p.wait_for_function(prontas)
            checar("pedir duas vezes seguidas faz um pedido por corte", len(pedidos) == 2, pedidos)
            p.evaluate("G.espessura_mm=3;imMpr()")
            p.wait_for_function(prontas)
            checar("mudar a espessura pede de novo", len(pedidos) == 4 and "entre=3" in pedidos[-1], pedidos[-1:])
            falhas[0] = 2
            p.evaluate("G.espessura_mm=4;imMpr()")
            p.wait_for_function(prontas, timeout=8000)
            checar("uma falha passageira se resolve sozinha", len(pedidos) == 8, len(pedidos))
            falhas[0] = 99
            p.evaluate("G.espessura_mm=2;imMpr()")
            p.wait_for_selector("#im_mpr_linha button", timeout=9000)
            p.wait_for_selector("#im_mpr_coluna button", timeout=9000)
            checar("se continua falhando, a tela oferece tentar de novo",
                   p.locator("#im_mpr_linha button").inner_text() == "Tentar de novo")
            falhas[0] = 0
            p.locator("#im_mpr_linha button").click()
            p.wait_for_function(prontas)
            checar("e o botão traz os dois cortes", p.locator("button").count() == 0)
            checar("nenhum erro de JS no MPR", not erros, erros)
            aceite(nav)
        finally:
            nav.close()
    print("FALHOU: %d" % len(FALHAS) if FALHAS else "OK: %d checagens, todas passaram" % len(OK))
    return 1 if FALHAS else 0


if __name__ == "__main__":
    sys.exit(main())
