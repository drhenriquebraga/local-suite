"""A Forja no navegador, com volumes artificiais: projetos, lista de TCs, pincel, travas, operações, salvar, reabrir, medidas e receita."""
import sys
sys.stdout.reconfigure(encoding="utf-8")

import tempfile
import threading
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import test_forge_bancada as base
from forge_servidor import Servidor, criar_handler, gravar_json, ler_json
from test_editor_cursor_ia_browser import FALHAS, OK, _chromium, checar

VOLUME = "() => [...document.querySelectorAll('.linha-estrutura .info')].map(e => parseFloat(e.textContent.replace('.', '').replace(',', '.')) || 0)"
MENSAGEM = "() => document.querySelector('.msg').textContent"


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
            erros = []
            p.on("pageerror", lambda e: erros.append(str(e)))
            perguntas = []
            p.on("dialog", lambda d: (perguntas.append(d.message), d.accept()))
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
            alvo["ponto"] = meio_do_reto()
            p.keyboard.press("e")
            p.select_option("select[aria-label='Cortes pintados de uma vez']", "9")
            traco()
            menos = volume()
            checar("a borracha retira", menos < inteiro, menos)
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
            q.on("pageerror", lambda e: erros.append(str(e)))
            q.goto(f"{url}#/forja/{pid}/{casos['t3']}?estrutura={eid}")
            q.wait_for_function("() => document.querySelectorAll('.linha-estrutura').length === 2 && document.querySelectorAll('canvas').length >= 4")
            abrir("t3")
            p.keyboard.press("e")
            traco()
            p.keyboard.press("Control+s")
            p.wait_for_function("() => /salvo, com o código/.test(document.querySelector('.msg').textContent)")
            recusas = []
            q.once("dialog", lambda d: (recusas.append(d.message), d.dismiss()))
            q.keyboard.press("i")
            q.fill("textarea[placeholder^='Comentário do corte']", "da segunda janela")
            q.get_by_role("button", name="Salvar rascunho").click()
            q.wait_for_function("() => /vale o desenho da outra janela/.test(document.querySelector('.msg').textContent)")
            checar("a outra janela pergunta e respeita o não", len(recusas) == 1 and "outra janela" in recusas[0] and pendente(q), recusas)
            q.on("dialog", lambda d: (recusas.append(d.message), d.accept()))
            q.get_by_role("button", name="Salvar rascunho").click()
            q.wait_for_function("() => /salvo, com o código/.test(document.querySelector('.msg').textContent)")
            guardados = list((pasta / "casos" / casos["t3"] / "historico" / eid).rglob("anterior_rascunho.nii.gz"))
            checar("com o sim, grava e guarda o que estava", len(recusas) == 2 and len(guardados) == 1 and not pendente(q), (len(recusas), len(guardados)))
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
            q.on("pageerror", lambda e: erros.append(str(e)))
            recusas = []
            q.on("dialog", lambda d: (recusas.append(d.message), d.dismiss()))
            q.goto(f"{url}#/forja/{pid}/{casos['t2']}?estrutura={outra}")
            q.wait_for_function("() => document.querySelectorAll('.linha-estrutura').length === 2 && document.querySelectorAll('canvas').length >= 4")
            q.get_by_role("button", name="Revisado").click()
            q.wait_for_timeout(300)
            checar("vazia revisada pergunta, e o não vale", len(recusas) == 1 and "está vazia" in recusas[0] and not list((pasta / "casos" / casos["t2"]).glob("revisao/*" + outra + "*")), recusas)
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


            p.goto("about:blank")
            p.goto(f"{url}#/forja/{pid}/{casos['t1']}?estrutura=nao_existe")
            p.wait_for_function("() => document.querySelectorAll('.linha-estrutura').length === 2 && document.querySelectorAll('canvas').length >= 4")
            checar("estrutura que não existe abre pela primeira e diz por quê", "Estrutura fora do projeto" in mensagem() and "CTV" in p.locator(".titulo").inner_text(), mensagem())
            checar("nenhum erro de página", not erros, erros)
        finally:
            nav.close()
            srv.shutdown()
            srv.server_close()
    print(f"\n{len(OK)} verificações certas, {len(FALHAS)} falhas")
    return 1 if FALHAS else 0


if __name__ == "__main__":
    sys.exit(main())
