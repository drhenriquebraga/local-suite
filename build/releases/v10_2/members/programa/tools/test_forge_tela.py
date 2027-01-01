"""A Forja no navegador, com volumes artificiais: projetos, lista de TCs, pincel, travas, operações, salvar, reabrir, medidas e receita."""
import sys
sys.stdout.reconfigure(encoding="utf-8")

import re
import tempfile
import threading
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import radai_dicom_tools
import test_forge_bancada as base
import forge_anatomia
from forge_servidor import Servidor, criar_handler, gravar_json, ler_json
from test_editor_cursor_ia_browser import FALHAS, OK, _chromium, checar
from test_forge_puxar import EIXOS, ESPERA, FORMA, GRADE, caso, dentro

np = base.np
VOLUME = "() => [...document.querySelectorAll('.linha-estrutura .info')].map(e => parseFloat(e.textContent.replace('.', '').replace(',', '.')) || 0)"
MENSAGEM = "() => document.querySelector('.msg').textContent"
APERTADAS = "() => [...document.querySelectorAll('.ferramenta[aria-pressed=true]')].map((b) => b.getAttribute('aria-label').split(/[ :]/)[0])"
EM_EDICAO = "() => document.querySelector('.linha-estrutura.ativa .nome').textContent"


def cortes(p):
    return [int(p.locator(f"[data-plano={k}] input[type=range]").input_value()) for k in ("sagital", "coronal", "axial")]


def fora_do_meio(t, voxel):
    """Quantos pixels este voxel está longe do centro do visor, no pior dos três planos."""
    r = []
    for plano, eixos in EIXOS.items():
        c = t.p.locator(f"[data-plano={plano}] canvas").bounding_box()
        x, y = t.ponto(plano, *(voxel[e] * GRADE for e in eixos))
        r += [abs(x - c["x"] - c["width"] / 2), abs(y - c["y"] - c["height"] / 2)]
    return max(r)


def dois_volumes():
    a, b = np.zeros(FORMA, bool), np.zeros(FORMA, bool)
    a[20:44, 16:48, 10:30] = b[48:59, 40:53, 30:43] = True
    return a, b


def explosao(nav):
    """O menu do botão direito: os nomes e a ordem do Click AI Studio, o nome no miolo, e a lista que leva os planos ao contorno."""
    fonte, erros = (RAIZ / "app/radai_contour_editor_ui.py").read_text(encoding="utf-8"), []
    lista_de = lambda padrao, texto: re.findall(r"'(\w+)'", re.search(padrao, texto)[1])
    nome = dict(zip(lista_de(r"keys=\[([^\]]+)\]", radai_dicom_tools._JS), radai_dicom_tools.LABELS["pt-BR"]), contours="Contornos")
    certos = [nome[k] for k in lista_de(r"const keys=(?:leitura\?\[[^\]]+\]:)?\[([^\]]+)\],ox", fonte) if k != "wand"]
    with caso(nav, *dois_volumes(), erros=erros) as t:
        p = t.p
        t.cortes((20, 20, 20))
        p.keyboard.press("b")

        def abrir(item=None):
            p.mouse.click(*t.ponto("axial", 30 * GRADE, 30 * GRADE), button="right")
            p.wait_for_timeout(500)
            if item:
                p.locator(f".radial button[aria-label='{item}']").click()
                p.wait_for_timeout(400)
        miolo = lambda: p.evaluate("() => { const m = document.querySelector('.radial-centro'), q = m.getBoundingClientRect(), c = getComputedStyle(m); return [m.textContent, q.width, q.height, c.borderRadius, c.opacity]; }")
        abrir()
        nomes = p.evaluate("() => [...document.querySelectorAll('.radial button')].map((b) => b.getAttribute('aria-label'))")
        checar("a explosão tem os nomes e a ordem do Click AI Studio, e no fim o que é só da Forja", nomes == [*certos, nome["pencil"], nome["pointer"], nome["undo"]], nomes)
        caixas = [b.bounding_box() for b in p.locator(".radial button").all()]
        perto = min(np.hypot(a["x"] - b["x"], a["y"] - b["y"]) for i, a in enumerate(caixas) for b in caixas[:i])
        checar("nenhum ícone encosta no outro", perto > 37, perto)
        p.locator(".radial button[aria-label='Deformar contorno em 3D']").hover()
        p.wait_for_timeout(250)
        checar("o miolo é um disco e escreve a ferramenta sob o ponteiro", miolo() == ["Deformar contorno em 3D", 80, 80, "50%", "0.9"], miolo())
        p.keyboard.press("ArrowRight")
        checar("a seta anda pelos ícones, o miolo acompanha e o corte não muda", miolo()[0] == "Borracha" and cortes(p) == [20, 20, 20], (miolo()[0], cortes(p)))
        some = p.evaluate("""() => { const m = document.querySelector('.radial-centro'); document.querySelector(".radial button[aria-label='Pincel']").click();
            const a = m.getAnimations()[0]; return a ? [a.transitionProperty, a.effect.getKeyframes().at(-1).opacity, a.effect.getTiming().duration] : []; }""")
        checar("ao fechar, o miolo some com os ícones", some[:2] == ["opacity", "0"] and some[2] <= 150, some)
        p.wait_for_timeout(400)

        abrir("Contornos")
        lista = p.locator(".lista-contornos button")
        nomes = [n.strip() for n in lista.all_inner_texts()]
        marcada = p.locator(".lista-contornos [aria-selected=true]").all_inner_texts()
        checar("a lista traz as estruturas e os órgãos, com a que está em edição marcada", nomes == ["CTV", "Outra", "Osso", "Reto", "Bexiga"] and [m.strip() for m in marcada] == ["CTV"], (nomes, marcada))
        lista.filter(has_text="Outra").click()
        p.wait_for_timeout(200)
        checar("a estrutura escolhida entra em edição, com os três planos no centro do volume", p.evaluate(EM_EDICAO) == "Outra" and cortes(p) == [53, 46, 36], cortes(p))

        for plano in EIXOS:
            p.mouse.move(*t.ponto(plano, 30 * GRADE, 30 * GRADE))
            p.keyboard.down("Control")
            for _ in range(5):
                p.mouse.wheel(0, -100)
            p.keyboard.up("Control")
        aceso = lambda: p.locator(".camada", has_text="Bexiga").get_by_role("button").last.get_attribute("aria-pressed")
        antes = aceso()
        abrir("Contornos")
        lista.filter(has_text="Bexiga").click()
        p.wait_for_timeout(200)
        checar("o órgão escolhido só acende, com os planos no centro dele", (antes, aceso()) == ("false", "true") and p.evaluate(EM_EDICAO) == "Outra" and cortes(p) == [2, 7, 2] and fora_do_meio(t, (2, 7, 2)) <= 1, (antes, aceso(), cortes(p), fora_do_meio(t, (2, 7, 2))))
        p.keyboard.press("f")
        abrir("Contornos")
        p.keyboard.press("Escape")
        p.wait_for_timeout(400)
        checar("Esc fecha a lista sem escolher", not lista.count() and cortes(p) == [2, 7, 2])


        def legenda(botao):
            b = p.locator(f".ferramenta[aria-label^='{botao}']")
            b.hover()
            p.wait_for_timeout(900)
            return b.evaluate("""(b) => new Promise((ok) => { const d = b.querySelector('.dica'), q = d.getBoundingClientRect(), r = b.getBoundingClientRect();
                new IntersectionObserver(([e], o) => { o.disconnect(); ok([d.textContent === b.getAttribute('aria-label'), getComputedStyle(d).opacity, e.intersectionRatio, q.left > r.right, Math.round(q.top + q.bottom - r.top - r.bottom)]); }).observe(d); })""")
        vistas = [legenda("Deformar")]
        p.locator(".ferramenta[aria-label^='Deformar']").click()
        p.mouse.move(700, 400)
        p.keyboard.press("b")
        p.wait_for_timeout(600)
        sobrou = p.evaluate("() => [...document.querySelectorAll('.dica')].filter((d) => getComputedStyle(d).opacity > 0).map((d) => d.textContent)")
        checar("o nome do botão da barra some quando o ponteiro sai, mesmo com o teclado em uso", not sobrou, sobrou)
        p.set_viewport_size(dict(width=1500, height=480))
        vistas.append(legenda("Refazer"))
        rolou = p.evaluate("() => document.querySelector('.ferramentas').scrollTop")
        checar("e aparece inteiro ao lado do botão, também com a barra rolada", vistas == [[True, "1", 1, True, 0]] * 2 and rolou > 0, (vistas, rolou))
    checar("nenhum erro de página na explosão", not erros, erros)


def chegada(nav):
    """A guardada escolhida na lista ainda vem do servidor: os planos só vão a ela se a mão não fez outra coisa enquanto ela não chegava."""
    erros, meios = [], {"Vaso 1": (10, 10, 40), "Vaso 2": (12, 50, 8), "Vaso 3": (55, 12, 12), "Vaso 4": (8, 30, 42)}

    def guardar(forge, pasta):
        for nome, meio in meios.items():
            m, arquivo = np.zeros(FORMA, np.uint8), pasta / f"{nome[-1]}.nii.gz"
            m[tuple(slice(c - 3, c + 4) for c in meio)] = 1
            base.nib.save(base.nib.Nifti1Image(m, np.diag([GRADE] * 3 + [1.0])), str(arquivo))
            forge_anatomia.guardar(forge.dados, "A", "t1", arquivo, nome=nome, estado="revisada", projeto="outro", volume_ml=1.2, revisor="Teste")
    with caso(nav, *dois_volumes(), erros=erros, antes=guardar) as t:
        p, presas = t.p, []
        p.route(lambda url: "/guardada?" in url, presas.append)

        def escolher(nome):
            p.mouse.click(*t.ponto("axial", 30 * GRADE, 30 * GRADE), button="right")
            p.wait_for_timeout(500)
            p.locator(".radial button[aria-label='Contornos']").click()
            p.wait_for_timeout(400)
            p.locator(".lista-contornos button", has_text=nome).click()
            p.wait_for_timeout(400)

        def chegar():
            with p.expect_response(lambda r: "/guardada?" in r.url):
                presas.pop().continue_()
            p.wait_for_timeout(300)
            return cortes(p)
        t.cortes((30, 30, 20))
        escolher("Vaso 1")
        antes = cortes(p)
        checar("os planos vão ao centro da guardada quando ela chega", (antes, chegar()) == ([30, 30, 20], [10, 10, 40]), (antes, cortes(p)))
        escolher("Vaso 2")
        escolher("Outra")
        checar("se outro contorno foi escolhido depois, eles ficam nele", cortes(p) == chegar() == [53, 46, 36], cortes(p))
        t.cortes((30, 30, 20))
        escolher("Vaso 3")
        p.mouse.move(*t.ponto("axial", 30 * GRADE, 30 * GRADE))
        p.mouse.wheel(0, -100)
        checar("se a roda trocou o corte, eles ficam no corte novo", chegar() == [30, 30, 21], cortes(p))
        t.cortes((30, 30, 20))
        p.keyboard.press("b")
        escolher("Vaso 4")
        p.mouse.move(*t.ponto("axial", 50 * GRADE, 30 * GRADE))
        p.mouse.down()
        p.mouse.move(*t.ponto("axial", 52 * GRADE, 30 * GRADE), steps=4)
        onde = chegar()
        p.mouse.move(*t.ponto("axial", 54 * GRADE, 30 * GRADE), steps=4)
        p.mouse.up()
        pintou = []
        for z in (20, 42):
            t.cortes((30, 30, z))
            pintou.append(bool(dentro(t.laços("axial", 1), FORMA[:2])[54, 30]))
        checar("no meio de um traço, ele continua no corte em que começou", (onde, pintou) == ([30, 30, 20], [True, False]), (onde, pintou))
    checar("nenhum erro de página na chegada das guardadas", not erros, erros)


def atalhos(nav):
    """O teclado e os botões do mouse que o editor do Click AI Studio já tinha."""
    erros = []
    with caso(nav, *dois_volumes(), erros=erros) as t:
        p = t.p
        corte = lambda k="axial", n=0: dentro(t.laços(k, n), tuple(FORMA[e] for e in EIXOS[k]))
        mensagem, apertadas = lambda: p.evaluate(MENSAGEM), lambda: p.evaluate(APERTADAS)
        ir = lambda x, y=30, k="axial": p.mouse.move(*t.ponto(k, x * GRADE, y * GRADE), steps=8)

        def clicar(x, y=30, k="axial"):
            ir(x, y, k)
            p.mouse.down()
            p.mouse.up()

        t.cortes((30, 30, 20))
        p.keyboard.press("b")
        t.circulo(3)
        ir(43)
        inicio, cor = corte(), t.visor("axial", "circulo")
        p.keyboard.down("Control")
        com = apertadas(), t.visor("axial", "circulo")
        clicar(43)
        p.keyboard.up("Control")
        sem, apagado = (apertadas(), t.visor("axial", "circulo")), corte()
        checar("Ctrl segurado troca o pincel pela borracha, na barra, no círculo e no que se apaga", com == (["Borracha"], "#ffffff") and inicio[43, 30] and not apagado[43, 30] and not (apagado & ~inicio).any(), com)
        checar("soltar a tecla devolve o pincel", sem == (["Pincel"], cor) and cor != "#ffffff", sem)
        p.keyboard.down("Control")
        p.evaluate("() => window.dispatchEvent(new Event('blur'))")
        checar("e sair da janela com ela apertada também", (apertadas(), t.visor("axial", "circulo")) == (["Pincel"], cor), apertadas())
        p.keyboard.up("Control")
        p.keyboard.press("Control+z")
        checar("Ctrl+Z desfaz com o pincel na mão", (corte() == inicio).all() and apertadas() == ["Pincel"])
        p.keyboard.press("Control+y")
        checar("Ctrl+Y refaz", (corte() == apagado).all() and apertadas() == ["Pincel"])
        p.keyboard.press("Control+s")
        p.wait_for_function("() => /salvo, com o código/.test(document.querySelector('.msg').textContent)")
        checar("Ctrl+S salva", apertadas() == ["Pincel"])

        ir(48)
        p.mouse.down()
        ir(60)
        p.keyboard.down("Control")
        ir(54)
        p.keyboard.up("Control")
        ir(54, 22)
        p.mouse.up()
        onde = lambda m: (bool(m[48, 30]), bool(m[58, 30]), bool(m[54, 22]))
        passos = [corte()]
        for _ in range(3):
            p.keyboard.press("Control+z")
            passos.append(corte())
        checar("no meio do traço, o Ctrl apaga o que ele acabou de pintar, e cada trecho é um desfazer", [onde(m) for m in passos] == [(True, False, True), (True, False, False), (True, True, False), (False,) * 3] and (passos[3] == apagado).all(), [onde(m) for m in passos])
        p.keyboard.press("e")
        p.keyboard.down("Control")
        com = apertadas()
        clicar(22)
        p.keyboard.up("Control")
        checar("na borracha, o Ctrl não muda nada", com == apertadas() == ["Borracha"] and not corte()[22, 30], com)
        p.keyboard.press("x")
        ida = apertadas()
        p.keyboard.press("x")
        checar("X alterna pincel e borracha", (ida, apertadas()) == (["Pincel"], ["Borracha"]), (ida, apertadas()))
        p.keyboard.press("x")


        campo, medidas = p.locator(".diametro input"), []
        for ferramenta in "bd":
            p.keyboard.press(ferramenta)
            t.circulo(5)
            p.evaluate("() => document.activeElement.blur()")
            for tecla in (".", ".", ","):
                p.keyboard.press(tecla)
                medidas.append(float(campo.input_value()))
        checar("ponto e vírgula mudam o diâmetro em meio milímetro", medidas == [10.5, 11, 10.5] * 2, medidas)


        for plano, voxel in (("axial", (25, 40, 20)), ("coronal", (35, 40, 14)), ("sagital", (35, 22, 27))):
            campo.focus()
            ir(*(voxel[e] for e in EIXOS[plano]), k=plano)
            p.keyboard.press("l")
            p.wait_for_timeout(80)
            checar(f"L no {plano} centraliza os três planos no voxel sob o ponteiro", cortes(p) == list(voxel) and fora_do_meio(t, voxel) <= 1, (cortes(p), voxel, fora_do_meio(t, voxel)))
        texto = p.locator("textarea[placeholder^='Comentário do corte']")
        texto.focus()
        p.keyboard.press("l")
        checar("e quem está escrevendo continua escrevendo", texto.input_value() == "l" and cortes(p) == [35, 22, 27], texto.input_value())
        texto.fill("")
        p.locator("[data-plano=axial] canvas").click(button="middle")
        p.keyboard.press("f")


        def copiar(de, tecla, resposta=""):
            """Copia a partir deste corte axial e devolve se houve pergunta."""
            t.cortes((30, 30, de))
            p.keyboard.press("Control+" + tecla)
            p.wait_for_timeout(150)
            d = p.locator("dialog[open]")
            if d.count():
                p.keyboard.press("Escape") if resposta == "Esc" else d.get_by_role("button", name=resposta).click()
                p.wait_for_timeout(100)
                return True
            return False

        def ler(z):
            t.cortes((30, 30, z))
            return corte()
        p.keyboard.press("b")
        p.mouse.move(*t.ponto("axial", 30 * GRADE, 30 * GRADE))
        p.mouse.wheel(0, -100)
        for tecla, de, para in (("ArrowUp", 29, 30), ("ArrowDown", 10, 9)):
            vazio, perguntou, foi = ler(para), copiar(de, tecla), cortes(p)[2]
            levado = corte()
            p.keyboard.press("Control+z")
            checar(f"Ctrl+{'↑' if para > de else '↓'} leva o contorno ao corte vazio e vai atrás, sem perguntar, com um desfazer", not vazio.any() and not perguntou and foi == para and (levado == ler(de)).all() and levado.any() and not ler(para).any(), (perguntou, foi, int(levado.sum())))
        t.circulo(3)
        for corte_de, y in ((24, 22), (25, 30)):
            t.cortes((30, 30, corte_de))
            clicar(52, y)
        daqui, ocupado = ler(24), ler(25)
        certo = dict(Cancelar=(ocupado, 24), Esc=(ocupado, 24), Substituir=(daqui, 25), Somar=(ocupado | daqui, 25))
        for resposta, (fica, onde) in certo.items():
            perguntou, foi = copiar(24, "ArrowUp", resposta), cortes(p)[2]
            ficou = ler(25)
            if onde == 25:
                p.keyboard.press("Control+z")
            checar(f"no corte ocupado, pergunta antes: {resposta}", perguntou and foi == onde and (ficou == fica).all() and (ler(25) == ocupado).all(), (perguntou, foi))
        checar("no corte que já tem o mesmo contorno, só avisa", not copiar(22, "ArrowUp") and "já tem este contorno" in mensagem(), mensagem())
        t.cortes((30, 46, 20))
        p.mouse.move(*t.ponto("coronal", 30 * GRADE, 20 * GRADE))
        p.mouse.wheel(0, -100)
        daqui = corte("coronal")
        p.keyboard.press("Control+ArrowUp")
        p.wait_for_timeout(150)
        checar("vale no plano em que a mão mexeu por último", cortes(p) == [30, 48, 20] and daqui.any() and (corte("coronal") == daqui).all(), cortes(p))
        p.keyboard.press("Control+z")


        t.cortes((30, 30, 20))
        p.keyboard.press("r")
        clicar(20, 25)
        clicar(40, 25)
        ir(50, 40)
        checar("a régua mede em dois cliques", "30 mm" in t.visor("axial", "textos") or "30,0 mm" in t.visor("axial", "textos"), t.visor("axial", "textos"))
        p.keyboard.press("v")
        t.cortes((53, 46, 36))
        clicar(53, 46)
        checar("clicar num contorno com o Navegar põe ele em edição", p.evaluate(EM_EDICAO) == "Outra", p.evaluate(EM_EDICAO))
        escala = (t.ponto("axial", 0, 0)[0] - t.ponto("axial", 10, 0)[0]) / 10

        def rente(px):
            """Quem fica em edição, com o CTV antes, ao clicar a px pixels da linha da Outra, para fora, em cada lado dela."""
            quem = []
            for x, y, dx, dy in ((47.5, 46, -1, 0), (58.5, 46, 1, 0), (53, 39.5, 0, -1), (53, 52.5, 0, 1)):
                p.locator(".linha-estrutura .escolher", has_text="CTV").click()
                p.mouse.click(*t.ponto("axial", x * GRADE + dx * px / escala, y * GRADE + dy * px / escala))
                quem.append(p.evaluate(EM_EDICAO))
            return quem
        quem = [rente(px) for px in (5, -5, 9)]
        checar("e clicar na linha dele também, até 6 pixels de cada lado", quem == [["Outra"] * 4, ["Outra"] * 4, ["CTV"] * 4], quem)
        t.cortes((30, 30, 20))
        p.locator(".linha-estrutura .escolher", has_text="Outra").click()
        for plano in EIXOS:
            c = p.locator(f"[data-plano={plano}] canvas").bounding_box()
            p.mouse.click(c["x"] + 4, c["y"] + c["height"] / 2)
        checar("na margem, fora da imagem, o clique não escolhe nada", p.evaluate(EM_EDICAO) == "Outra" and cortes(p) == [30, 30, 20], (p.evaluate(EM_EDICAO), cortes(p)))


        massa = """() => { const c = document.querySelector('[data-plano=tresd] canvas'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, k = c.clientWidth / c.width; let n = 0, x = 0, y = 0;
            const cor = document.querySelector('.linha-estrutura.ativa').style.getPropertyValue('--cor').trim(), q = [1, 3, 5].map((i) => parseInt(cor.slice(i, i + 2), 16)), t = Math.hypot(...q);
            for (let i = 0; i < d.length; i += 4) { const m = Math.hypot(d[i], d[i + 1], d[i + 2]); if (m > 90 && (d[i] * q[0] + d[i + 1] * q[1] + d[i + 2] * q[2]) / m / t > 0.985) { n++; x += i / 4 % c.width; y += Math.floor(i / 4 / c.width); } } return [x / n * k, y / n * k]; }"""
        p.wait_for_timeout(1500)
        c = p.locator("[data-plano=tresd] canvas").bounding_box()
        x, y, antes = c["x"] + c["width"] / 2, c["y"] + c["height"] / 2, p.evaluate(massa)
        p.keyboard.down("Shift")
        p.mouse.move(x, y)
        p.mouse.down()
        p.mouse.move(x + 40, y + 25, steps=5)
        p.mouse.up()
        p.keyboard.up("Shift")
        p.wait_for_timeout(1500)
        andou = [round(b - a, 1) for a, b in zip(antes, p.evaluate(massa))]
        checar("no 3D, Shift arrastando desloca", abs(andou[0] - 40) <= 2 and abs(andou[1] - 25) <= 2, andou)
        ajuda = p.evaluate("() => document.body.textContent")
        checar("a ajuda conta as teclas", all(k in ajuda for k in ("com Ctrl segurado, borracha", "X alterna", "L centraliza", "Ctrl+↑ e Ctrl+↓", "Ctrl+Z desfaz")))
    checar("nenhum erro de página nos atalhos", not erros, erros)


def main():
    from playwright.sync_api import sync_playwright
    exe = _chromium()
    if not exe and "--chrome" not in sys.argv:
        try:
            with sync_playwright() as pw:
                pw.chromium.launch(headless=True).close()
        except Exception:
            print("PULADO: Chromium do Playwright nao encontrado em %LOCALAPPDATA%\\ms-playwright")
            return 0
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as pw:
        forge, pid, (eid, outra), casos, pasta = base.montar(Path(temp))
        srv = Servidor(("127.0.0.1", 0), criar_handler(forge))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_address[1]}/"
        nav = pw.chromium.launch(executable_path=exe, headless=True) if exe else pw.chromium.launch(headless=True)
        try:
            p = nav.new_page(viewport=dict(width=1500, height=900))
            p.set_default_timeout(ESPERA)
            erros = []
            p.on("pageerror", lambda e: erros.append(str(e)))
            perguntas, do_navegador = [], []
            p.on("dialog", lambda d: (perguntas.append(d.message), do_navegador.append(d.message) if d.type != "beforeunload" else None, d.accept()))

            def responder(pag, nome):
                """Responde à janela da própria Forja. Devolve a pergunta e o botão que estava em foco."""
                d = pag.locator("dialog.janela-pergunta[open]")
                d.wait_for()
                texto, foco = d.locator("p").inner_text(), pag.evaluate("() => document.activeElement.textContent")
                d.get_by_role("button", name=nome, exact=True).click()
                d.wait_for(state="detached")
                return texto, foco
            p.goto(url + "#/projetos")
            p.get_by_text("Alvo de teste").first.wait_for()
            p.goto(f"{url}#/projeto/{pid}")
            p.wait_for_function("() => document.querySelectorAll('.tc').length === 3")
            checar("a lista mostra as três TCs", p.locator(".lista-cab .direita").inner_text() == "3 TCs")
            p.fill("input[aria-label='Procurar TC']", "t2")
            checar("a busca filtra", p.locator(".lista-cab .direita").inner_text() == "1 de 3 TCs")

            def abrir(tc, est=eid):
                p.goto("about:blank")
                p.goto(f"{url}#/forja/{pid}/{casos[tc]}?estrutura={est}")
                p.wait_for_function("() => document.querySelectorAll('.linha-estrutura').length === 2 && document.querySelectorAll('canvas').length >= 4")
                p.wait_for_timeout(400)

            def meio_do_reto():
                """O centro do reto na tela, achado pela leitura do rodapé, que diz o órgão sob o cursor."""
                c = p.locator("canvas").first.bounding_box()
                cx, cy = c["x"] + c["width"] / 2, c["y"] + c["height"] / 2

                def dentro(pontos):
                    achados = []
                    for q in pontos:
                        p.mouse.move(*q)
                        if "Reto" in p.evaluate("() => document.querySelector('.forja-status').textContent"):
                            achados.append(q)
                    return achados
                coluna = dentro([(cx, cy + k) for k in range(-300, 301, 12)])
                y = (coluna[0][1] + coluna[-1][1]) / 2
                linha = dentro([(cx + k, y) for k in range(-300, 301, 12)])
                return (linha[0][0] + linha[-1][0]) / 2, y

            alvo = {}

            def traco():
                x, y = alvo["ponto"]
                p.mouse.move(x - 6, y)
                p.mouse.down()
                p.mouse.move(x + 6, y, steps=6)
                p.mouse.up()
                p.wait_for_timeout(80)

            igual = lambda a, b: abs(a - b) <= 0.06
            volume, mensagem = lambda k=0: p.evaluate(VOLUME)[k], lambda: p.evaluate(MENSAGEM)
            inteiro = round(float(base.ALVO.sum()) * 2 / 1000, 1)
            abrir("t1")
            checar("abre com o rascunho automático", volume() == inteiro and "rascunho automático" in mensagem(), (volume(), mensagem()))

            p.wait_for_timeout(1500)
            p.evaluate("""() => { const S = CanvasRenderingContext2D.prototype, r = S.stroke; window.__fora = 0;
                S.stroke = function (...a) { if (!this.canvas.isConnected) window.__fora++; return r.apply(this, a); }; }""")
            fora = lambda: p.evaluate("() => { const n = window.__fora; window.__fora = 0; return n; }")
            tela_3d = lambda: p.evaluate("() => document.querySelector('[data-plano=tresd] canvas').toDataURL().length > 2000")
            meio = p.locator("canvas").first.bounding_box()
            p.mouse.move(meio["x"] + meio["width"] / 2, meio["y"] + meio["height"] / 2)
            for d in (100, 100, 100, -100, -100, -100):
                p.mouse.wheel(0, d)
                p.wait_for_timeout(60)
            p.wait_for_timeout(1500)
            checar("trocar de corte não refaz o 3D, e ele continua na tela", (fora(), tela_3d()) == (0, True), tela_3d())
            alvo["ponto"] = meio_do_reto()
            p.keyboard.press("e")
            p.select_option("select[aria-label='Cortes pintados de uma vez']", "9")
            traco()
            menos = volume()
            checar("a borracha retira", menos < inteiro, menos)
            na_hora = fora()
            p.wait_for_timeout(2500)
            checar("pintar refaz o 3D só depois que a mão para", na_hora == 0 and fora() > 0, na_hora)
            p.keyboard.press("Control+z")
            checar("desfazer devolve", volume() == inteiro, volume())
            p.keyboard.press("Control+y")
            checar("refazer retira de novo", volume() == menos, volume())
            p.locator(".camada", has_text="Reto").locator("button").first.click()
            p.keyboard.press("b")
            traco()
            checar("o pincel não entra no órgão travado", volume() == menos and "barraram" in mensagem(), (volume(), mensagem()))
            p.locator(".trava", has_text="Reto").click()
            traco()
            checar("destravado, o pincel inclui", volume() == inteiro, volume())
            travas = lambda: p.locator(".travas").inner_text()
            checar("a estrutura vizinha começa travada", "Outra" in travas(), travas())
            linha = lambda nome: p.locator(".linha-estrutura", has_text=nome).first
            linha("Outra").click()
            p.wait_for_function("() => document.querySelector('.travas').textContent.includes('CTV')")
            traco()
            checar("o pincel de uma não entra na outra", volume(1) == 0 and "barraram" in mensagem(), (volume(1), mensagem()))
            p.locator(".trava", has_text="CTV").click()
            traco()
            checar("aberta a trava, as duas podem se cobrir", volume(1) > 0 and volume() == inteiro, (volume(1), volume()))
            p.keyboard.press("Control+z")
            linha("CTV").click()
            p.wait_for_function("() => document.querySelector('.travas').textContent.includes('Outra')")
            linha("Outra").click()
            checar("a trava aberta continua aberta só para ela", "CTV" not in travas(), travas())
            linha("CTV").click()
            p.select_option("select[aria-label='Operação']", "retirar")
            p.select_option("select[aria-label='Com qual estrutura']", "orgao:reto")
            p.fill("input[aria-label='Margem em mm']", "2")
            p.get_by_role("button", name="Aplicar").click()
            p.wait_for_function("() => /Retirar Reto com 2 mm/.test(document.querySelector('.msg').textContent)")
            certo = round(float((base.ALVO & ~base.B.expandir(base.RETO, base.SP, 2)).sum()) * 2 / 1000, 1)
            checar("a operação dá o volume da conta direta", igual(volume(), certo), (volume(), certo))
            p.fill("textarea[placeholder^='Comentário do corte']", "limite de teste")
            p.locator("canvas").first.hover()
            p.keyboard.press("Control+s")
            p.wait_for_timeout(100)
            if "salvo" not in mensagem():
                p.get_by_role("button", name="Salvar rascunho").click()
            p.wait_for_function("() => /salvo, com o código/.test(document.querySelector('.msg').textContent)")
            abrir("t1")
            checar("reaberto, continua do rascunho salvo", igual(volume(), certo) and "último rascunho salvo" in mensagem(), (volume(), mensagem()))
            checar("os passos e o comentário voltam", "Retirar Reto com 2 mm" in p.locator(".passos").inner_text() and p.get_by_text("Comentados:").count() == 1)
            p.get_by_role("button", name="Medir este desenho").click()
            p.locator("dialog[open]").wait_for()
            texto = p.locator("dialog[open]").inner_text()
            checar("o estudo mostra tecido, cobertura e mudanças", all(t in texto for t in ("Gordura", "O que o desenho cobre", "Retirado")), texto[:300])
            p.keyboard.press("Escape")
            p.get_by_role("button", name="Repetir nas TCs ainda sem desenho").click()
            checar("repetir pergunta na janela da Forja, com o Voltar em foco", responder(p, "Repetir")[1] == "Voltar")
            p.wait_for_function("() => /^Rascunho pronto/.test(document.querySelector('.msg').textContent)", timeout=60000)
            checar("a receita diz quantas TCs fez", mensagem().startswith("Rascunho pronto em 1 TC; 1 ficou como estava"), mensagem())
            p.get_by_role("button", name="Revisado", exact=True).click()
            p.wait_for_function("() => /revisado, .*NIfTI e código gravados/.test(document.querySelector('.msg').textContent)")
            feito = pasta / "casos" / casos["t1"] / "revisao"
            checar("a revisão grava NIfTI, ficha e código", (feito / "CTV_revisada.nii.gz").is_file() and ler_json(feito / f"codigo_{eid}.json")["passos"][-1]["estrutura"] == "orgao:reto")
            abrir("t1", outra)
            checar("reaberta, a escolha da trava continua", "CTV" not in travas(), travas())
            p.locator(".linha-estrutura", has_text="CTV").first.locator(".cadeado").click()
            checar("o cadeado na linha da estrutura fecha de novo", "CTV" in travas(), travas())
            p.select_option("select[aria-label='Operação']", "somar")
            p.select_option("select[aria-label='Com qual estrutura']", "orgao:reto")
            p.get_by_role("button", name="Aplicar").click()
            p.wait_for_function("() => /Somar Reto/.test(document.querySelector('.msg').textContent)")
            sobra = round(float((base.RETO & ~(base.ALVO & ~base.B.expandir(base.RETO, base.SP, 2))).sum()) * 2 / 1000, 1)
            checar("a operação para na borda da outra", igual(volume(1), sobra) and "fora do que está travado" in p.locator(".passos").inner_text(), (volume(1), sobra))
            abrir("t2")
            checar("a outra TC abre com a receita aplicada", igual(volume(), certo), volume())
            abrir("t3")
            checar("a TC sem rascunho abre vazia", volume() == 0 and "do zero" in mensagem(), (volume(), mensagem()))
            traco()
            pendente = lambda q=p: q.evaluate("() => /Mudanças não salvas/.test(document.querySelector('.bloco.fixo').textContent)")
            checar("e aceita o desenho", volume() > 0 and pendente())


            perguntas.clear()
            desenhado = volume()
            p.get_by_role("button", name="Lista de imagens").click()
            p.wait_for_function("() => document.querySelectorAll('.tc').length === 3")
            checar("sair da TC salva o desenho sem perguntar", not perguntas and (pasta / "casos" / casos["t3"] / f"rascunho/{eid}/ficha.json").is_file(), perguntas)
            abrir("t3")
            checar("e ele está lá ao voltar", volume() == desenhado and not pendente(), (volume(), desenhado))


            p.evaluate("() => { const f = window.fetch; window.fetch = async (u, o) => { const r = await f(u, o); if (/salvar/.test(u)) { window.gravando = true; await new Promise(k => setTimeout(k, 1200)); window.gravando = false; } return r; }; }")
            esconder = "() => { Object.defineProperty(document, 'hidden', { value: true, configurable: true }); document.dispatchEvent(new Event('visibilitychange')); delete document.hidden; }"
            p.keyboard.press("e")
            traco()
            p.evaluate(esconder)
            p.wait_for_function("() => window.gravando")
            p.keyboard.press("b")
            traco()
            checar("o pincel trabalha enquanto a Forja grava", p.evaluate("() => window.gravando") and volume() == desenhado, (volume(), desenhado))
            p.wait_for_function("() => /salvo sozinho/.test(document.querySelector('.msg').textContent)")
            checar("e o traço dado durante a gravação fica por salvar", pendente())
            p.keyboard.press("Control+s")
            p.wait_for_function("() => /salvo, com o código/.test(document.querySelector('.msg').textContent)")
            checar("salvo depois, não fica nada pendente", not pendente())


            corte = lambda: p.locator(".rotulo").first.inner_text()
            x, y = alvo["ponto"]
            p.mouse.move(x, y)
            p.mouse.down()
            antes = corte()
            p.mouse.wheel(0, -300)
            p.wait_for_timeout(120)
            checar("a roda não troca o corte durante o traço", corte() == antes, (antes, corte()))
            p.mouse.up()
            p.mouse.wheel(0, -100)
            p.wait_for_timeout(120)
            checar("e troca depois dele", corte() != antes, corte())
            p.keyboard.press("Control+z")


            q = nav.new_page(viewport=dict(width=1500, height=900))
            q.set_default_timeout(ESPERA)
            q.on("pageerror", lambda e: erros.append(str(e)))
            q.goto(f"{url}#/forja/{pid}/{casos['t3']}?estrutura={eid}")
            q.wait_for_function("() => document.querySelectorAll('.linha-estrutura').length === 2 && document.querySelectorAll('canvas').length >= 4")
            abrir("t3")
            p.keyboard.press("e")
            traco()
            p.keyboard.press("Control+s")
            p.wait_for_function("() => /salvo, com o código/.test(document.querySelector('.msg').textContent)")
            q.on("dialog", lambda d: (do_navegador.append(d.message), d.dismiss()))
            q.keyboard.press("i")
            q.fill("textarea[placeholder^='Comentário do corte']", "da segunda janela")
            q.get_by_role("button", name="Salvar rascunho").click()
            pergunta, foco = responder(q, "Voltar")
            q.wait_for_function("() => /vale o desenho da outra janela/.test(document.querySelector('.msg').textContent)")
            checar("a outra janela pergunta e respeita o não", "outra janela" in pergunta and foco == "Voltar" and pendente(q), (pergunta, foco))
            q.get_by_role("button", name="Salvar rascunho").click()
            responder(q, "Gravar este")
            q.wait_for_function("() => /salvo, com o código/.test(document.querySelector('.msg').textContent)")
            guardados = list((pasta / "casos" / casos["t3"] / "historico" / eid).rglob("anterior_rascunho.nii.gz"))
            checar("com o sim, grava e guarda o que estava", len(guardados) == 1 and not pendente(q), len(guardados))
            q.close()


            abrir("t1")
            x, y = alvo["ponto"]
            diametro = lambda: float(p.locator(".diametro input").input_value())
            sob = lambda: p.evaluate("() => document.querySelector('.forja-status').firstChild.textContent")
            ampliacao = lambda: p.evaluate("() => document.querySelector('.forja-status').children[3].textContent")
            p.keyboard.press("b")
            p.mouse.move(x, y)
            onde, antes = sob(), diametro()
            p.keyboard.down("Control")
            for _ in range(5):
                p.mouse.wheel(0, -120)
            p.keyboard.up("Control")
            p.mouse.move(x + 40, y)
            p.mouse.move(x, y)
            checar("Ctrl+roda amplia no ponto do mouse e não mexe no pincel", "2.0" in ampliacao() and sob() == onde and diametro() == antes, (ampliacao(), onde, sob(), diametro()))
            p.keyboard.press("f")
            cheio = volume()
            p.mouse.move(x, y)
            p.mouse.down(button="right")
            p.mouse.move(x + 20, y, steps=5)
            maior = diametro()
            p.mouse.move(x + 8, y, steps=5)
            menor = diametro()
            p.mouse.up(button="right")
            p.wait_for_timeout(150)
            checar("arrastar com o direito aumenta e diminui o pincel, sem pintar nem abrir o menu", antes < menor < maior and volume() == cheio and not p.locator(".radial").count(), (antes, menor, maior))
            p.mouse.click(x, y, button="right")
            checar("clique direito parado abre o menu", p.locator(".radial").count() == 1)
            p.keyboard.press("Escape")
            p.evaluate("() => { window.__menu = []; window.addEventListener('contextmenu', (e) => window.__menu.push([e.target.tagName, e.defaultPrevented])); }")
            lado = p.locator(".linha-estrutura").first.bounding_box()
            p.mouse.move(x, y)
            p.mouse.down(button="right")
            p.mouse.move(lado["x"] + 20, lado["y"] + 6, steps=8)
            p.mouse.up(button="right")
            p.wait_for_timeout(80)
            menus = p.evaluate("() => window.__menu")
            checar("soltar o direito fora do visor não abre o menu do navegador", bool(menus) and all(m[1] for m in menus), menus)
            p.wait_for_timeout(450)
            p.mouse.click(lado["x"] + 20, lado["y"] + 6, button="right")
            checar("depois disso o menu do navegador volta ao normal", p.evaluate("() => window.__menu.at(-1)[1]") is False, p.evaluate("() => window.__menu"))
            p.mouse.click(x + 250, y)
            regular = lambda nome, v: (p.get_by_label(nome, exact=True).evaluate("(e, v) => { e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); }", v), p.wait_for_timeout(150))
            coloridos = lambda: p.evaluate("""() => { const c = document.querySelector('.plano canvas'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
                let n = 0; for (let i = 0; i < d.length; i += 4) if (Math.max(d[i], d[i + 1], d[i + 2]) - Math.min(d[i], d[i + 1], d[i + 2]) > 40) n++; return n; }""")
            regular("Espessura da linha", 1)
            regular("Preenchimento", 0)
            fina = coloridos()
            regular("Espessura da linha", 5)
            grossa = coloridos()
            regular("Preenchimento", 1)
            solida = coloridos()
            checar("a linha engrossa e o preenchimento vai de transparente a sólido", 2 * fina < grossa < solida, (fina, grossa, solida))
            abrir("t1")
            checar("a escolha da linha e do preenchimento fica guardada", p.get_by_label("Espessura da linha", exact=True).input_value() == "5" and p.get_by_label("Preenchimento", exact=True).input_value() == "1")


            q = nav.new_page(viewport=dict(width=1500, height=900))
            q.set_default_timeout(ESPERA)
            q.on("pageerror", lambda e: erros.append(str(e)))
            q.on("dialog", lambda d: (do_navegador.append(d.message), d.dismiss()))
            q.goto(f"{url}#/forja/{pid}/{casos['t2']}?estrutura={outra}")
            q.wait_for_function("() => document.querySelectorAll('.linha-estrutura').length === 2 && document.querySelectorAll('canvas').length >= 4")
            q.get_by_role("button", name="Revisado").click()
            q.locator("dialog.janela-pergunta[open]").wait_for()
            pergunta = q.locator("dialog.janela-pergunta p").inner_text()
            q.keyboard.press("Escape")
            q.locator("dialog.janela-pergunta").wait_for(state="detached")
            q.wait_for_timeout(300)
            checar("vazia revisada pergunta, e o Esc vale como não", "está vazia" in pergunta and not list((pasta / "casos" / casos["t2"]).glob("revisao/*" + outra + "*")), pergunta)
            q.close()


            novo = forge.criar_projeto(dict(nome="Cadeias de teste", casos=[dict(id="t1", acervo="A")], estruturas=[dict(nome="Direita"), dict(nome="Esquerda"), dict(nome="Vaso")]))["id"]
            pasta_c = forge.projeto(novo)["_pasta"]
            info = ler_json(pasta_c / "projeto.json")
            dir_, esq, vaso = (e["id"] for e in info["estruturas"])
            info.update(reparte=[dir_, esq], orgaos_ocultos=["bexiga"], orgaos_travados=["osso", "reto"], orgaos_visiveis=["reto"], inicio_em=["reto"], marcos=["reto"])
            info["estruturas"][2]["livre_em"] = ["reto"]
            cid = info["casos"][0]["id"]
            metade = base.np.indices(base.FORMA)[0] < 30
            info["casos"][0]["partidas"] = {}
            for est, m in ((dir_, base.ALVO & metade & ~base.RETO), (esq, base.ALVO & ~metade & ~base.RETO)):
                arq = pasta_c / "casos" / cid / f"automatico/{est}.nii.gz"
                arq.parent.mkdir(parents=True, exist_ok=True)
                base.nib.save(base.nib.Nifti1Image(m.astype("uint8"), base.np.diag([*base.SP, 1.0])), str(arq))
                info["casos"][0]["partidas"][est] = f"automatico/{est}.nii.gz"
            gravar_json(pasta_c / "projeto.json", info)

            def abrir_cadeia(est):
                p.goto("about:blank")
                p.goto(f"{url}#/forja/{novo}/{cid}?estrutura={est}")
                p.wait_for_function("() => document.querySelectorAll('.linha-estrutura').length === 3 && document.querySelectorAll('canvas').length >= 4")
                p.wait_for_timeout(400)
            abrir_cadeia(dir_)
            nomes = p.evaluate("() => [...document.querySelectorAll('.camada')].map((e) => e.textContent)")
            checar("o órgão oculto do projeto não aparece na lista", any("Reto" in n for n in nomes) and not any("Bexiga" in n for n in nomes), nomes)
            x, y = meio_do_reto()
            antes = (volume(0), volume(1))
            p.select_option("select[aria-label='Cortes pintados de uma vez']", "9")
            p.fill(".diametro input", "4")

            def faixa():

                sobe = p.locator("canvas").first.bounding_box()["height"] * .13
                p.mouse.move(x - 40, y - sobe)
                p.mouse.down()
                p.mouse.move(x + 40, y - sobe, steps=16)
                p.mouse.up()
                p.wait_for_timeout(120)
            faixa()
            depois = (volume(0), volume(1))
            checar("pintar uma cadeia tira o voxel da vizinha", depois[0] - antes[0] >= antes[1] - depois[1] > 0, (antes, depois))
            p.keyboard.press("Control+z")
            checar("desfazer devolve o voxel à vizinha", (volume(0), volume(1)) == antes, (volume(0), volume(1)))
            p.keyboard.press("Control+y")
            checar("refazer tira de novo", (volume(0), volume(1)) == depois, (volume(0), volume(1)))
            p.keyboard.press("Control+z")
            p.locator(".linha-estrutura", has_text="Esquerda").first.locator(".cadeado").click()
            faixa()
            checar("a vizinha com cadeado não cede", volume(1) == antes[1], (volume(1), antes))
            p.locator(".linha-estrutura", has_text="Esquerda").first.locator(".cadeado").click()
            p.keyboard.press("Control+z")
            faixa()
            checar("o mesmo traço dá o mesmo desenho: o diâmetro digitado vale desde o primeiro toque", (volume(0), volume(1)) == depois, ((volume(0), volume(1)), depois))

            p.select_option("select[aria-label='Cortes pintados de uma vez']", "1")
            for _ in range(6):
                p.mouse.wheel(0, -100)
            faixa()
            p.mouse.wheel(0, -100)
            p.locator(".linha-estrutura", has_text="Esquerda").first.locator(".cadeado").click()
            p.get_by_role("button", name="Copiar do de baixo").click()
            sob, sobe = [], p.locator("canvas").first.bounding_box()["height"] * .13
            for dx, dy in [(dx, dy) for dy in (1, .92, .84) for dx in range(-36, 37, 8)]:
                p.mouse.move(x + dx, y - sobe * dy)
                sob.append([n for n in ("Direita", "Esquerda") if n in p.evaluate("() => document.querySelector('.forja-status').textContent")])
            checar("copiar corte não pinta por cima da vizinha travada", all(len(s) < 2 for s in sob) and ["Direita"] in sob and ["Esquerda"] in sob, sob)
            p.locator(".linha-estrutura", has_text="Esquerda").first.locator(".cadeado").click()
            for _ in range(2):
                p.locator("canvas").first.hover()
                p.keyboard.press("Control+z")
            checar("desfazer as duas volta ao que era", (volume(0), volume(1)) == depois, ((volume(0), volume(1)), depois))

            sem_botao = lambda de, ate: p.evaluate("""([de, ate, y]) => { const c = document.querySelector('canvas');
                for (let x = de; x <= ate; x += 8) c.dispatchEvent(new PointerEvent('pointermove', { pointerId: 1, buttons: 0, clientX: x, clientY: y, bubbles: true })); }""", [de, ate, y - sobe * 1.5])
            p.mouse.move(x, y - sobe * 1.5)
            p.mouse.down()
            sem_botao(x, x)
            solto = volume(0)
            sem_botao(x + 8, x + 48)
            p.mouse.up()
            p.wait_for_timeout(60)
            checar("sem botão apertado o pincel para", volume(0) == solto > depois[0], (volume(0), solto, depois))
            p.keyboard.press("Control+z")
            p.select_option("select[aria-label='Cortes pintados de uma vez']", "9")
            p.get_by_role("button", name="Salvar rascunho").click()
            p.wait_for_function("() => /salvo, com o código/.test(document.querySelector('.msg').textContent)")
            lidas = [base.np.asarray(base.nib.load(str(next((pasta_c / "casos" / cid / "rascunho" / est).glob("*.nii.gz")))).dataobj) > 0 for est in (dir_, esq)]
            checar("salvar uma grava a vizinha junto, sem voxel das duas", not (lidas[0] & lidas[1]).any() and igual(round(float(lidas[1].sum()) * 2 / 1000, 1), depois[1]), [int(m.sum()) for m in lidas])
            p.locator(".linha-estrutura", has_text="Vaso").first.click()
            p.mouse.move(x - 4, y)
            p.mouse.down()
            p.mouse.move(x + 4, y, steps=4)
            p.mouse.up()
            p.wait_for_timeout(120)
            checar("o vaso atravessa o órgão que o projeto libera para ele", volume(2) > 0, (volume(2), mensagem()))
            p.locator(".linha-estrutura", has_text="Direita").first.click()
            p.mouse.move(x - 4, y)
            p.mouse.down()
            p.mouse.move(x + 4, y, steps=4)
            p.mouse.up()
            p.wait_for_timeout(120)
            checar("a cadeia continua fora dele", igual(volume(0), depois[0]), (volume(0), depois))
            p.get_by_role("button", name="Revisadas: todas as cadeias").click()
            p.wait_for_function("() => /2 estruturas revisadas/.test(document.querySelector('.msg').textContent)")
            checar("um clique revisa todas as cadeias", all(list((pasta_c / "casos" / cid / "revisao").glob(f"*{n}*.nii.gz")) for n in ("Direita", "Esquerda")))


            novo = forge.criar_projeto(dict(nome="Alvo e peca", casos=[dict(id="t1", acervo="A")], estruturas=[dict(nome="Alvo"), dict(nome="Dentro"), dict(nome="Peca")]))["id"]
            pasta_c = forge.projeto(novo)["_pasta"]
            info = ler_json(pasta_c / "projeto.json")
            alvo, dentro, peca = (e["id"] for e in info["estruturas"])
            info.update(reparte=[alvo, peca], orgaos_ocultos=["bexiga"], orgaos_travados=["osso", "reto"], orgaos_visiveis=["reto"], inicio_em=["reto"], marcos=["reto"])
            info["estruturas"][1]["dentro_de"] = alvo
            cid = info["casos"][0]["id"]
            info["casos"][0]["partidas"] = {}
            for est, m in ((alvo, base.ALVO & ~base.RETO), (dentro, base.ALVO & metade & ~base.RETO)):
                arq = pasta_c / "casos" / cid / f"automatico/{est}.nii.gz"
                arq.parent.mkdir(parents=True, exist_ok=True)
                base.nib.save(base.nib.Nifti1Image(m.astype("uint8"), base.np.diag([*base.SP, 1.0])), str(arq))
                info["casos"][0]["partidas"][est] = f"automatico/{est}.nii.gz"
            gravar_json(pasta_c / "projeto.json", info)
            abrir_cadeia(peca)
            x, y = meio_do_reto()
            p.locator(".linha-estrutura", has_text="Dentro").first.locator(".cadeado").click()
            p.select_option("select[aria-label='Cortes pintados de uma vez']", "9")
            p.fill(".diametro input", "4")
            antes = (volume(0), volume(1))
            faixa()
            depois = (volume(0), volume(1))
            checar("a peça tira o voxel do alvo e do que está dentro dele", depois[0] < antes[0] and depois[1] < antes[1], (antes, depois))
            p.get_by_role("button", name="Salvar rascunho").click()
            p.wait_for_function("() => /salvo, com o código/.test(document.querySelector('.msg').textContent)")
            lidas = [base.np.asarray(base.nib.load(str(next((pasta_c / "casos" / cid / "rascunho" / est).glob("*.nii.gz")))).dataobj) > 0 for est in (alvo, dentro, peca)]
            checar("nada de dentro sobra para fora do alvo", not (lidas[1] & ~lidas[0]).any() and not (lidas[2] & (lidas[0] | lidas[1])).any() and lidas[2].any(), [int(m.sum()) for m in lidas])


            p.goto("about:blank")
            p.goto(f"{url}#/forja/{pid}/{casos['t1']}?estrutura=nao_existe")
            p.wait_for_function("() => document.querySelectorAll('.linha-estrutura').length === 2 && document.querySelectorAll('canvas').length >= 4")
            checar("estrutura que não existe abre pela primeira e diz por quê", "Estrutura fora do projeto" in mensagem() and "CTV" in p.locator(".titulo").inner_text(), mensagem())
            checar("nenhum erro de página", not erros, erros)
            checar("nenhuma pergunta na caixa do navegador", not do_navegador, do_navegador)
            explosao(nav)
            chegada(nav)
            atalhos(nav)
        finally:
            nav.close()
            srv.shutdown()
            srv.server_close()
    print(f"\n{len(OK)} verificações certas, {len(FALHAS)} falhas")
    return 1 if FALHAS else 0


if __name__ == "__main__":
    sys.exit(main())
