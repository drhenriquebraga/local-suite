"""A ferramenta de puxar da Forja no navegador: a conta contra a de referência, a linha desenhada contra a curva, e o arrasto com limites, desfazer e salvar."""
import sys
sys.stdout.reconfigure(encoding="utf-8")

import base64
import contextlib
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

from scipy.spatial import cKDTree

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import test_forge_bancada as base
import radai_deformar as conta
from forge_servidor import Servidor, criar_handler, gravar_json, ler_json
from test_deformar import curva
from test_editor_cursor_ia_browser import FALHAS, OK, _chromium, checar

np = base.np
VOLUME = "() => parseFloat(document.querySelector('.linha-estrutura .info').textContent.replace('.', '').replace(',', '.')) || 0"
CONTA = """(casos) => casos.map((k) => { const m = Uint8Array.from(atob(k.m), (c) => c.charCodeAt(0)), p = new RadaiPuxao(m, k.dim, k.sp, k.de, k.eixo, k.raio, k.alcance);
    return p.toca() ? p.ate(k.ate) : 'longe'; })"""

GRADE, FORMA = 1.5, (64, 64, 48)

ESPERA = 180000
EIXOS = dict(axial=(0, 1), coronal=(0, 2), sagital=(1, 2))

PARES = ((11.3, 1.9), (7.3, 3.3), (2.35, 1), (2.35, 2.5), (3.6, 1.5), (3.8, 2), (4.7, -2.2), (6.75, 1.2), (9.5, -2.5), (17, 3.9))


VISOR = """(() => {
  const C = CanvasRenderingContext2D.prototype, T = window.__visor = {};
  const antes = (m, f) => { const era = C[m]; C[m] = function (...a) { if (!window.__cego) f(this, a, this.canvas.parentElement?.dataset.plano); return era.apply(this, a); }; };
  antes('drawImage', (c, a, k) => { if (k && a.length === 5) T[k] = { quadro: a.slice(1), riscos: {}, circulo: '', textos: [] }; });
  antes('beginPath', (c) => { c.pontos = []; c.arco = false; });
  antes('arc', (c) => { c.arco = true; });
  antes('fillText', (c, a, k) => { T[k]?.textos.push(a[0]); });
  antes('moveTo', (c, p) => { c.pontos?.push([p]); });
  antes('lineTo', (c, p) => { c.pontos?.at(-1)?.push(p); });
  antes('stroke', (c, a, k) => { if (T[k]) { if (c.arco) T[k].circulo = c.strokeStyle; else if (c.pontos?.length) T[k].riscos[c.strokeStyle] = c.pontos; } });
})()"""
LINHA = """async ([plano, n]) => { for (let i = 0; i < 3; i++) await new Promise((r) => requestAnimationFrame(r));
  const v = window.__visor[plano], q = document.querySelector(`[data-plano=${plano}] canvas`).getBoundingClientRect(), cor = document.querySelectorAll('.linha-estrutura')[n].style.getPropertyValue('--cor').trim().toLowerCase();
  return [v.quadro, [q.x, q.y], v.riscos[cor] || []]; }"""


class Tela:
    """Um caso aberto, medido pela linha que cada visor desenha."""

    def __init__(self, p, rascunhos, sp=(GRADE,) * 3, forma=FORMA):
        self.p, self.rascunhos, self.sp, self.forma = p, rascunhos, sp, forma

    def laços(self, plano, n=0):
        """Os da estrutura n da lista, em voxel com fração, nos dois eixos do plano. A tela mostra os eixos ao contrário do volume."""
        (x, y, w, h), _, laços = self.p.evaluate(LINHA, [plano, n])
        na, nb = (self.forma[e] for e in EIXOS[plano])
        return [np.c_[na - .5 - (l[:, 0] - x) / w * na, nb - .5 - (l[:, 1] - y) / h * nb] for l in map(np.array, laços) if len(l) > 2]

    def linha(self, plano, n=0):
        """Os mesmos laços em mm, com um ponto a cada 0,03."""
        s, sp = [np.empty((0, 2))], [self.sp[e] for e in EIXOS[plano]]
        for l in self.laços(plano, n):
            for a, b in zip(l * sp, np.roll(l, -1, 0) * sp):
                k = int(np.hypot(*(b - a)) / .03) + 1
                s.append(a + (b - a) * np.arange(k)[:, None] / k)
        return np.vstack(s)

    def visor(self, plano, o_que):
        """A cor do círculo do ponteiro ou os textos deste visor, no último quadro."""
        return self.p.evaluate("async ([k, q]) => { for (let i = 0; i < 3; i++) await new Promise((r) => requestAnimationFrame(r)); return window.__visor[k][q]; }", [plano, o_que])

    def ponto(self, plano, a, b):
        """Onde fica na página o ponto do plano dado em mm."""
        (x, y, w, h), (cx, cy), _ = self.p.evaluate(LINHA, [plano, 0])
        (na, nb), (sa, sb) = ([v[e] for e in EIXOS[plano]] for v in (self.forma, self.sp))
        return cx + x + w * (na - .5 - a / sa) / na, cy + y + h * (nb - .5 - b / sb) / nb

    def arrastar(self, plano, de, ate, solta=True):
        (x0, y0), (x1, y1) = self.ponto(plano, *de), self.ponto(plano, *ate)
        self.p.mouse.move(x0, y0)
        self.p.mouse.down()
        for k in range(1, 7):
            self.p.mouse.move(x0 + (x1 - x0) * k / 6, y0 + (y1 - y0) * k / 6)
            self.p.wait_for_timeout(20)
        if solta:
            self.p.mouse.up()

    def cortes(self, meio):
        for plano, c in zip(("sagital", "coronal", "axial"), meio):
            self.p.evaluate("([k, c]) => { const r = document.querySelector(`[data-plano=${k}] input[type=range]`); r.value = c; r.dispatchEvent(new Event('input')); }", [plano, int(c)])

    def circulo(self, mm):
        campo = self.p.locator("input[aria-label='Diâmetro do pincel em mm']").last
        campo.fill(str(2 * mm))
        campo.press("Enter")

    def aberto(self, quantas):
        self.p.wait_for_function("(n) => document.querySelectorAll('.linha-estrutura').length === n && document.querySelectorAll('canvas').length >= 4", arg=quantas)
        self.p.wait_for_timeout(400)

    def gravados(self):
        """As máscaras que o Salvar escreve no disco: a da estrutura e, se houver, a da vizinha."""
        self.p.evaluate("() => { document.querySelector('.msg').textContent = ''; }")
        self.p.get_by_role("button", name="Salvar rascunho").click()
        self.p.wait_for_function("() => /salvo, com o código/.test(document.querySelector('.msg').textContent)")
        return [np.asarray(base.nib.load(str(a)).dataobj) > 0 for r in self.rascunhos for a in r.glob("*.nii.gz")]


@contextlib.contextmanager
def caso(nav, alvo, *vizinhas, erros=None, antes=None):
    """Um caso aberto na Forja, na grade de uso; as vizinhas, se vierem, repartem o volume com ele. antes(forge, pasta) põe na TC o que mais ela precisa ter."""
    forma = alvo.shape
    canto = np.zeros(forma, bool)
    canto[1:4, 1:4, 1:4] = True
    with patch.multiple(base, SP=(GRADE,) * 3, FORMA=forma, ALVO=alvo, OSSO=canto, RETO=np.roll(canto, 5, 0), BEXIGA=np.roll(canto, 5, 1)), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        forge, pid, (eid, outra), casos, pasta = base.montar(Path(temp), ("t1",), ("t1",))
        if vizinhas:
            info = ler_json(pasta / "projeto.json")
            info["estruturas"] += [dict(info["estruturas"][1], id=f"{outra}-{k}", nome=f"Outra {k}") for k in range(2, len(vizinhas) + 1)]
            info["reparte"] = [e["id"] for e in info["estruturas"]]
            for quem, m in zip(info["reparte"][1:], vizinhas):
                rel = info["casos"][0]["partidas"][quem] = f"automatico/{quem}.nii.gz"
                base.nib.save(base.nib.Nifti1Image(m.astype(np.uint8), np.diag([GRADE] * 3 + [1.0])), str(pasta / "casos" / casos["t1"] / rel))
            gravar_json(pasta / "projeto.json", info)
        if antes:
            antes(forge, Path(temp))
        srv = Servidor(("127.0.0.1", 0), criar_handler(forge))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        p = nav.new_page(viewport=dict(width=1500, height=900))
        p.set_default_timeout(ESPERA)
        try:
            p.on("pageerror", lambda e: erros.append(str(e)))
            p.on("dialog", lambda d: d.accept())
            p.add_init_script(VISOR)
            p.goto(f"http://127.0.0.1:{srv.server_address[1]}/#/forja/{pid}/{casos['t1']}?estrutura={eid}")
            t = Tela(p, [pasta / "casos" / casos["t1"] / "rascunho" / x for x in (eid, outra)], forma=forma)
            t.aberto(max(2, len(vizinhas) + 1))
            p.keyboard.press("d")
            yield t
        finally:
            p.close()
            srv.shutdown()
            srv.server_close()


def longe(a, b):
    """O ponto da primeira linha mais afastado da segunda, em mm."""
    return float(cKDTree(b).query(a)[0].max()) if len(a) and len(b) else np.inf


def puxado(q, x0, andar, raio):
    """Para onde a curva leva os pontos q (ao longo do arrasto, de lado): a força de cada centésimo do caminho, somada."""
    y = q[:, 0] - x0
    for k in range(100):
        y = y + andar / 100 * curva(np.hypot(y - andar * k / 100, q[:, 1]) / raio)
    return np.c_[y + x0, q[:, 1]]


def alvo_puxado(passo):
    """O alvo de test_forge_bancada, que é uma caixa, depois deste arrasto: cada voxel volta pelo caminho em passos miúdos, e fica se veio de dentro dela."""
    de, ate, raio = np.array(passo["de"]), np.array(passo["ate"]), passo["raio_mm"]
    andar = float(np.linalg.norm((ate - de) * base.SP))
    n = (ate - de) * base.SP / andar
    onde = np.argwhere(np.ones(base.FORMA, bool))
    q = (onde - de) * base.SP
    adiante = q @ n
    perto = (adiante > -raio) & (adiante < andar + raio) & (np.linalg.norm(q - adiante[:, None] * n, axis=1) < raio)
    onde, q, adiante = onde[perto], q[perto], adiante[perto]
    lado, veio = np.linalg.norm(q - adiante[:, None] * n, axis=1), adiante
    for k in reversed(range(100)):
        veio = veio - andar / 100 * curva(np.hypot(veio - andar * (k + .5) / 100, lado) / raio)
    origem, caixa = (q + (veio - adiante)[:, None] * n) / base.SP + de, np.argwhere(base.ALVO)
    m = base.ALVO.copy()
    m[tuple(onde.T)] = ((origem > caixa.min(0) - .5) & (origem < caixa.max(0) + .5)).all(1)
    return m


def dentro(laços, forma):
    """Os voxels de um corte com o centro dentro da linha."""
    x, y = np.indices(forma)
    r = np.zeros(forma, bool)
    for l in laços:
        for (xa, ya), (xb, yb) in zip(l, np.roll(l, -1, 0)):
            if ya != yb:
                r ^= ((ya > y) != (yb > y)) & (x < (xb - xa) * (y - ya) / (yb - ya) + xa)
    return r


def bico(laços):
    """O quanto a linha vira, em graus, de um quarto de voxel para o seguinte: a curva vira aos poucos, e o ponto fora do lugar, de uma vez."""
    pior = 0
    for l in laços:
        andou = np.r_[0, np.cumsum(np.hypot(*(np.roll(l, -1, 0) - l).T))]
        p = np.interp(np.arange(0, andou[-1], .25), andou, np.r_[l, l[:1]] @ (1, 1j))
        d = np.roll(p, -1) - p
        pior = max(pior, np.degrees(np.abs(np.angle(np.roll(d, -1) / d))).max())
    return float(pior)


def linha_fina(nav):
    """O contorno desenhado, na grade de 1,5 mm e com os círculos e as distâncias de uso, contra a curva escrita à parte."""
    g, erros = np.indices(FORMA), []
    caixa = np.zeros(FORMA, bool)
    caixa[8:32, 6:58, 4:44] = True
    bola = sum(((e - c) * GRADE) ** 2 for e, c in zip(g, (31.3, 30.8, 23.6))) <= 15 ** 2

    for nome, alvo, meio, frente in (("parede reta", caixa, (20, 32, 24), lambda r: 0 * r), ("esfera de 15 mm", bola, (31, 31, 24), lambda r: np.sqrt(15 ** 2 - r ** 2) - 15)):
        with caso(nav, alvo, erros=erros) as t:
            p, piores, bicos = t.p, {k: (0, None) for k in ("curva", "pulo", "volta", "desfazer")}, []

            def anotar(o_que, mm, onde):
                piores[o_que] = max(piores[o_que], (round(mm, 3), onde), key=lambda v: v[0])

            def ler(eixo, planos):
                """As linhas destes planos: ao longo do eixo do arrasto e de lado do ponto puxado."""
                return [t.linha(k)[:, [i, 1 - i]] - [0, meio[EIXOS[k][1 - i]] * GRADE] for k in planos for i in [EIXOS[k].index(eixo)]]

            def puxar(plano, eixo, x0, andar, solta=True):
                i = EIXOS[plano].index(eixo)
                de, ate = ([x, meio[EIXOS[plano][1 - i]] * GRADE][::1 - 2 * i] for x in (x0, x0 + andar))
                t.arrastar(plano, de, ate, solta)

            borda = lambda l: float(l[np.abs(l[:, 1]) < .1][:, 0].max())
            t.cortes(meio)

            for plano, eixo, outro, pares in (("axial", 0, "coronal", PARES), ("sagital", 1, "axial", PARES[:2]), ("coronal", 2, "sagital", PARES[:2])):
                for raio, andar in pares:
                    t.circulo(raio)
                    antes = ler(eixo, (plano, outro))
                    x0 = borda(antes[0])
                    puxar(plano, eixo, x0, andar, solta=False)
                    durante = ler(eixo, (plano, outro))
                    p.mouse.up()
                    depois = ler(eixo, (plano, outro))
                    for k, a, d, s in zip((plano, outro), antes, durante, depois):
                        certo = puxado(a, x0, andar, raio)
                        anotar("curva", max(longe(certo, s), longe(s, certo)), (raio, andar, plano, k))
                        anotar("pulo", longe(s, d), (raio, andar, plano, k))
                    if plano == "axial":
                        if (raio, andar) in PARES[:2]:

                            t.cortes((round((x0 + .3 * andar) / GRADE), *meio[1:]))
                            bicos.append(bico(t.laços("sagital")))
                            t.cortes(meio)
                        puxar(plano, eixo, x0 + andar, -andar)
                        for k, a, s in zip((plano, outro), antes, ler(eixo, (plano, outro))):
                            anotar("volta", max(longe(a, s), longe(s, a)), (raio, andar, k))
                        p.keyboard.press("Control+z")
                    p.keyboard.press("Control+z")
                    for k, a, s in zip((plano, outro), antes, ler(eixo, (plano, outro))):
                        anotar("desfazer", max(longe(a, s), longe(s, a)), (raio, andar, plano, k))
            print(f"         {nome}, maior erro em mm: " + "; ".join(f"{k} {v} em {onde}" for k, (v, onde) in piores.items()))
            checar(f"{nome}: a linha desenhada anda o que a curva manda, a 0,25 mm", piores["curva"][0] <= .25, piores["curva"])
            checar(f"{nome}: soltar não faz a linha pular", piores["pulo"][0] <= .02, piores["pulo"])
            checar(f"{nome}: a ponta vista de frente sai redonda, sem bico", 0 < min(bicos) and max(bicos) <= 60, bicos)
            checar(f"{nome}: ir e voltar devolve a linha, a 0,1 mm", piores["volta"][0] <= .1, piores["volta"])
            checar(f"{nome}: desfazer devolve a linha de antes", piores["desfazer"][0] <= .02, piores["desfazer"])


            somas = {}
            for raio, segue in ((2.35, True), (4.7, True), (11.3, False), (11.3, True)):
                for _ in somas and range(5):
                    p.keyboard.press("Control+z")
                t.circulo(raio)
                x0 = x = borda(ler(0, ("axial",))[0])
                for _ in range(5):
                    puxar("axial", 0, x, .6)
                    onde = borda(ler(0, ("axial",))[0])
                    x = onde if segue else x0
                somas[raio, segue] = round(onde - x0, 2)
            print(f"         {nome}, cinco arrastos de 0,6 mm, por raio e seguindo ou não a borda: {somas}")
            checar(f"{nome}: cinco arrastos de 0,6 mm somam 3 mm no centro, também com os círculos pequenos",
                   all(abs(s - 3) <= (.4 if raio < 3 else .15) if segue else s >= 2.7 for (raio, segue), s in somas.items()), somas)
            (m, *_), errados, area = t.gravados(), 0, 0
            for c in range(FORMA[2]):
                t.cortes((*meio[:2], c))
                laços = t.laços("axial")
                errados += int((dentro(laços, FORMA[:2]) != m[..., c]).sum())
                area += sum(abs(np.sum(l[:, 0] * np.roll(l[:, 1], -1) - np.roll(l[:, 0], -1) * l[:, 1])) / 2 for l in laços)
            r = np.arange(.005, 11.3, .01)
            q = np.c_[frente(r), r]
            ganhou = float((2 * np.pi * r * .01 * (puxado(q, 0, 3, 11.3) - q)[:, 0]).sum()) / GRADE ** 3
            print(f"         {nome}, voxels: {int(m.sum())} na máscara, {area:.0f} dentro da linha, {int(alvo.sum()) + ganhou:.0f} previstos; a mais do que no começo: {int(m.sum()) - int(alvo.sum())}, previstos {ganhou:.0f}")
            checar(f"{nome}: a máscara gravada é a linha arredondada, corte a corte", errados <= 2, errados)
            checar(f"{nome}: e tem o volume dela", abs(m.sum() / area - 1) <= .03 and abs(m.sum() / (alvo.sum() + ganhou) - 1) <= .03 and abs(m.sum() - alvo.sum() - ganhou) <= .2 * ganhou, (int(m.sum()), area, ganhou))
    checar("nenhum erro de página ao medir a linha", not erros, erros)


def mistura(nav):
    """A borda fina junto do resto: vizinha que cede, cadeado, pincel, borracha, copiar corte, Esc, desfazer e refazer."""
    erros, esq, dir_ = [], np.zeros(FORMA, bool), np.zeros(FORMA, bool)
    esq[8:32, 6:58, 4:44] = dir_[32:56, 6:58, 4:44] = True
    with caso(nav, esq, dir_, erros=erros) as t:
        p, x0, y0 = t.p, 31.5 * GRADE, 32 * GRADE
        t.cortes((20, 32, 24))
        t.circulo(17)

        def divisas():
            """A divisa como cada uma das duas a desenha, em mm a partir do ponto puxado."""
            return [l[(np.abs(l[:, 0]) < 12) & (np.abs(l[:, 1]) < 24)] for n in (0, 1) for l in [t.linha("axial", n) - [x0, y0]]]

        def iguais(a, b, a_mais_de=0):
            return all(max(longe(r[np.abs(r[:, 1]) >= a_mais_de], s), longe(s[np.abs(s[:, 1]) >= a_mais_de], r)) <= .02 for r, s in zip(a, b))
        ponta = lambda l: float(l[np.abs(l[:, 1]) < .1][:, 0].max())
        def fora_da_curva(ls, andar):
            certo = puxado(antes[0], 0, andar, 17)
            return max(max(longe(certo, l), longe(l, certo)) for l in ls)
        antes = divisas()

        t.arrastar("axial", (x0, y0), (x0 + .1, y0))
        nada = p.evaluate("() => [document.querySelector('.salvo').textContent, document.querySelector('.ferramenta[aria-label^=Desfazer]').disabled]")
        checar("um clique que treme um décimo de milímetro não vira passo", nada[1] and "não salvas" not in nada[0] and iguais(divisas(), antes), nada)

        t.arrastar("axial", (x0, y0), (x0 + .6, y0))
        erro = fora_da_curva(divisas(), .6)
        p.keyboard.press("Control+z")
        checar("a divisa que anda menos de meio voxel anda nas duas, e volta nas duas", erro <= .25 and iguais(divisas(), antes), erro)
        t.arrastar("axial", (x0, y0), (x0 + 3.9, y0))
        depois = divisas()
        erro = fora_da_curva(depois, 3.9)
        checar("entre duas que se repartem passa uma linha só, e ela segue a curva", erro <= .25, erro)


        p.keyboard.press("b")
        t.circulo(3)
        p.mouse.click(*t.ponto("axial", x0 + 3.9, y0))
        pintada = divisas()
        checar("o pincel por cima da borda fina: ali vale a dele, e no resto ela continua", all(abs(ponta(l) - 6.9) <= 1 for l in pintada) and iguais(pintada, depois, 6), [ponta(l) for l in pintada])
        passos = []
        for tecla in ("Control+z", "Control+z", "Control+y", "Control+y"):
            p.keyboard.press(tecla)
            passos.append(divisas())
        checar("desfazer e refazer levam a borda fina das duas", all(iguais(a, b) for a, b in zip(passos, (depois, antes, depois, pintada))))
        p.keyboard.press("Control+z")
        p.keyboard.press("e")
        p.mouse.click(*t.ponto("axial", x0 + 3.9, y0))
        apagada = divisas()[:1]
        checar("e a borracha também", abs(ponta(apagada[0]) - .9) <= 1 and iguais(apagada, depois, 6), ponta(apagada[0]))
        p.keyboard.press("Control+z")

        p.mouse.click(*t.ponto("axial", x0 - 1.2, y0))
        errados = int((dentro(t.laços("axial"), FORMA[:2]) != t.gravados()[0][..., 24]).sum())
        checar("a borracha rente à borda fina não deixa voxel do lado errado da linha", not errados, errados)
        p.keyboard.press("Control+z")

        p.keyboard.press("d")
        t.arrastar("axial", (x0 + 3.9, y0), (x0 + 1, y0), solta=False)
        movida = divisas()
        p.keyboard.press("Escape")
        p.mouse.up()
        checar("Esc no segundo arrasto devolve a linha do primeiro", not iguais(movida, depois) and iguais(divisas(), depois))
        cadeado = p.locator(".linha-estrutura", has_text="Outra").first.locator(".cadeado")
        cadeado.click()
        t.arrastar("axial", (x0 + 3.9, y0), (x0 + 6, y0))
        recado = p.evaluate("() => document.querySelector('.msg').textContent")
        checar("com o cadeado fechado, a vizinha não cede nem a fração de voxel", iguais(divisas(), depois) and "Nada mudou" in recado, recado)
        cadeado.click()


        p.keyboard.press("Control+z")
        p.locator("select[aria-label='Até onde os cortes vizinhos acompanham']").select_option("0")
        t.arrastar("axial", (x0, y0), (x0 + 3.9, y0))
        aqui = divisas()
        p.keyboard.press("Control+ArrowUp")
        p.wait_for_timeout(200)
        if p.locator("dialog[open]").count():
            p.get_by_role("button", name="Substituir").click()
        corte = p.locator("[data-plano=axial] input[type=range]").input_value()
        checar("copiar o corte leva a borda fina junto", corte == "25" and iguais(divisas()[:1], aqui[:1]), corte)
        a, b = t.gravados()
        checar("as duas gravadas não dividem voxel, e o que uma ganhou a outra perdeu", not (a & b).any() and (a | b == esq | dir_).all() and (a & ~esq).any(), (int((a & b).sum()), int((a & ~esq).sum())))


        p.select_option("select[aria-label='Operação']", "margem")
        p.get_by_label("por lado").check()
        for lado in ("esquerda", "direita"):
            p.locator(f"[data-lado={lado}]").fill(str(-GRADE))
        p.get_by_role("button", name="Aplicar").click()
        p.wait_for_function("() => /mudaram/.test(document.querySelector('.msg').textContent)")
        corte, encolhidas = p.locator("[data-plano=axial] input[type=range]").input_value(), [t.linha("axial", n) for n in (0, 1)]
        t.gravados()
        p.reload()
        t.aberto(2)
        t.cortes((20, 32, corte))
        erros_mm = [longe(l, t.linha("axial", n)) for n, l in enumerate(encolhidas)]
        checar("depois de encolher, a linha das duas é a que a máscara gravada mostra ao reabrir", max(erros_mm) <= .02, erros_mm)
    checar("nenhum erro de página ao misturar as ferramentas", not erros, erros)



REGUA_MS = 20
REGUA = """() => new Promise((ok) => requestAnimationFrame(() => { const d = new Float64Array(40000), m = new Map(); let s = 0;
  for (let k = 0; k < 24; k++) for (let i = 0; i < d.length; i++) { const x = i % 200 - 100, y = i / 200 - 100; d[i] = Math.sqrt(x * x + y * y) - k + d[i] / 2; if (i % 16 === k % 16) m.set(i, d[i]); }
  for (const v of m.values()) s += v; ok(s); }))"""


def tempo(nav):
    """Cada movimento do arrasto e o soltar, da conta ao redesenho dos três planos, num volume do tamanho de um caso.
    Em tempo de processador do código da página: pintar os pixels, que cabe à placa de vídeo, fica de fora.
    A máquina ocupada também gasta mais processador na mesma conta: o limite acompanha a régua, medida em cada volta."""
    g, erros = np.ogrid[:180, :180, :130], []
    bola = sum(((e - c) * GRADE) ** 2 for e, c in zip(g, (90.3, 89.8, 64.6))) <= 50 ** 2

    fatias = sorted((bola & (g[1] >= y) & (g[1] < y + 5) for y in range(55, 125, 5)), key=lambda m: not m[90, 90, 65])
    # GUARDA: com as 14 o limite é outro. São 14 linhas a refazer em cada visor, e cada voxel da divisa pergunta às vizinhas de quem ele é.
    for quem, volumes, pares in (("", [bola], ((15, 16), (40, 60))), (" e 14 estruturas que se repartem", fatias, ((15, 40),))):
        with caso(nav, *volumes, erros=erros) as t:
            p, cdp = t.p, t.p.context.new_cdp_session(t.p)
            cdp.send("Performance.enable", dict(timeDomain="threadTicks"))

            def gasto():
                return next(m["value"] for m in cdp.send("Performance.getMetrics")["metrics"] if m["name"] == "ScriptDuration") * 1000
            t.cortes((90, 90, 65))
            l = t.linha("axial")
            x0, y0 = float(l[np.abs(l[:, 1] - 90 * GRADE) < .1][:, 0].max()), 90 * GRADE

            def volta():
                """Um arrasto de vinte movimentos, em ms: a régua, o primeiro, a metade deles, nove décimos deles, e o soltar."""
                regua = []
                for _ in range(5):
                    era = gasto()
                    p.evaluate(REGUA)
                    regua.append(gasto() - era)
                p.mouse.move(xa, y)
                p.mouse.down()
                p.wait_for_timeout(200)

                p.evaluate("() => { window.__cego = true; }")
                ms = [gasto()]
                for k in range(1, 21):
                    p.mouse.move(xa + (xb - xa) * k / 20, y)
                    p.wait_for_timeout(50)
                    ms.append(gasto())
                p.mouse.up()
                ms.append(gasto())
                p.wait_for_timeout(300)
                p.evaluate("() => { window.__cego = false; }")
                p.keyboard.press("Control+z")
                *andar, soltar = np.diff(ms)
                return np.median(regua), andar[0], sorted(andar)[10], sorted(andar)[18], soltar
            for raio, limite in pares:
                t.circulo(raio)
                (xa, y), (xb, _) = t.ponto("axial", x0, y0), t.ponto("axial", x0 + 2.5, y0)
                voltas = np.array([volta() for _ in range(3)])
                regua, primeiro, metade, quase, soltar = voltas.min(0)
                cabe = limite * max(1, regua / REGUA_MS)
                print(f"         raio de {raio} mm{quem}, com a régua em {regua:.1f} ms: o primeiro movimento em {primeiro:.1f} ms, metade em até {metade:.1f}, nove décimos em até {quase:.1f}, e o soltar em {soltar:.1f}")
                checar(f"com o círculo de {raio} mm{quem}, metade dos movimentos sai em até {limite} ms no ritmo da máquina livre", metade <= cabe, (cabe, voltas.round(1).tolist()))
                checar(f"com o círculo de {raio} mm{quem}, soltar custa no máximo dois movimentos", soltar <= 2 * metade, voltas.round(1).tolist())
    checar("nenhum erro de página ao medir o tempo", not erros, erros)


def referencia(mascara, sp, de, ate, eixo, raio, alcance):
    """Tudo em x, y, z; a conta do app é em z, y, x."""
    normal = np.zeros(3)
    normal[2 - eixo] = 1
    return conta.puxar(mascara.transpose(2, 1, 0), sp[::-1], de[::-1], ate[::-1], normal, raio, alcance).transpose(2, 1, 0)


def casos_inventados(n=30):
    r = np.random.default_rng(11)
    for k in range(n):
        forma = tuple(int(v) for v in r.integers(24, 52, 3))
        sp = [float(v) for v in r.choice([0.8, 1.0, 1.5, 2.5], 3)]
        g = np.ogrid[tuple(slice(0, f) for f in forma)]
        m = np.zeros(forma, bool)
        for _ in range(int(r.integers(1, 4))):
            m |= sum(((e - r.uniform(.25, .75) * f) / r.uniform(3, 12)) ** 2 for e, f in zip(g, forma)) < 1
        if k % 6 == 5:

            m[:] = False
            m[forma[0] // 2, forma[1] // 2:forma[1] // 2 + 2, forma[2] // 2 - 3:forma[2] // 2 + 4] = True
        if not m.any():
            continue
        eixo, raio = int(r.integers(0, 3)), float(r.choice([5, 10, 20]))
        alcance = float(r.choice([0, 5, raio]))
        de = np.argwhere(m)[r.integers(int(m.sum()))] + r.uniform(-.4, .4, 3)
        de[eixo] = round(de[eixo])
        ate, angulo, andar = de.copy(), r.uniform(0, 2 * np.pi), r.uniform(1, 1.4 * raio)
        a, b = [i for i in range(3) if i != eixo]
        ate[a] += andar * np.cos(angulo) / sp[a]
        ate[b] += andar * np.sin(angulo) / sp[b]
        yield m, sp, de, ate, eixo, raio, alcance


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
        forge, pid, (eid, _), casos, pasta = base.montar(Path(temp))
        srv = Servidor(("127.0.0.1", 0), criar_handler(forge))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_address[1]}/"
        nav = pw.chromium.launch(executable_path=exe, headless=True) if exe else pw.chromium.launch(headless=True)
        try:
            p = nav.new_page(viewport=dict(width=1500, height=900))
            p.set_default_timeout(ESPERA)
            erros = []
            p.on("pageerror", lambda e: erros.append(str(e)))
            p.on("dialog", lambda d: d.accept())
            p.goto(f"{url}#/forja/{pid}/{casos['t1']}?estrutura={eid}")
            p.wait_for_function("() => document.querySelectorAll('.linha-estrutura').length === 2 && document.querySelectorAll('canvas').length >= 4")
            p.wait_for_timeout(400)

            lista = list(casos_inventados())
            saida = p.evaluate(CONTA, [dict(m=base64.b64encode(m.transpose(2, 1, 0).astype(np.uint8).tobytes()).decode(), dim=list(m.shape), sp=sp, de=list(map(float, de)),
                                            ate=list(map(float, ate)), eixo=eixo, raio=raio, alcance=alcance) for m, sp, de, ate, eixo, raio, alcance in lista])
            diferentes, mexeram = [], 0
            for k, ((m, *resto), s) in enumerate(zip(lista, saida)):
                try:
                    certo = referencia(m, *resto)
                except conta.Longe:
                    diferentes += [] if s == "longe" else [k]
                    continue
                tela = m.transpose(2, 1, 0).copy()
                if s != "longe":
                    v = np.array(s, int).reshape(-1, 2)
                    tela.reshape(-1)[v[:, 0]] = v[:, 1] == 1
                mexeram += bool((certo != m).any())
                diferentes += [k] if s == "longe" or (tela.transpose(2, 1, 0) != certo).any() else []
            checar("a conta da tela é a de referência, voxel a voxel", not diferentes and mexeram > 20, (diferentes, mexeram, len(lista)))

            mensagem = lambda: p.evaluate("() => document.querySelector('.msg').textContent")
            volume = lambda: p.evaluate(VOLUME)

            def tela(plano):
                """De voxel (os dois eixos do plano) para a posição na página, medido pelo que o rodapé diz sob o cursor."""
                q = p.locator(f"[data-plano={plano}] canvas").bounding_box()
                cx, cy = q["x"] + q["width"] / 2, q["y"] + q["height"] / 2

                def ler(x, y):
                    p.mouse.move(x, y)
                    t = p.evaluate("() => document.querySelector('.forja-status span').textContent")
                    z, resto = t.split("corte axial ")[1].split(" · x ")
                    x_, y_ = resto.split(" y ")
                    return int(x_), int(y_), int(z) - 1
                eixos = {"axial": (0, 1), "sagital": (1, 2)}[plano]

                def virada(eixo, dx, dy):
                    """As posições em que o voxel muda, dos dois lados do centro: dão a escala e o zero sem erro de arredondamento."""
                    trocas, antes, meia = [], None, int(min(150, q["width"] / 2 - 30, q["height"] / 2 - 30))
                    for k in range(-meia, meia + 1):
                        v = ler(cx + k * dx, cy + k * dy)[eixo]

                        if antes is not None and abs(v - antes) == 1:
                            trocas.append((k - .5, (v + antes) / 2))
                        antes = v
                    (k0, v0), (k1, v1) = trocas[0], trocas[-1]
                    return lambda v: k0 + (v - v0) * (k1 - k0) / (v1 - v0)
                h, v = virada(eixos[0], 1, 0), virada(eixos[1], 0, 1)
                return lambda a, b: (cx + h(a), cy + v(b))

            def arrastar(onde, de, ate, solta=True):
                p.mouse.move(*onde(*de))
                p.mouse.down()
                (x0, y0), (x1, y1) = onde(*de), onde(*ate)
                for k in range(1, 9):
                    p.mouse.move(x0 + (x1 - x0) * k / 8, y0 + (y1 - y0) * k / 8)
                    p.wait_for_timeout(20)
                if solta:
                    p.mouse.up()
                    p.wait_for_timeout(80)

            def gravado():
                p.get_by_role("button", name="Salvar rascunho").click()
                p.wait_for_function("() => /salvo, com o código/.test(document.querySelector('.msg').textContent)")
                pasta_r = pasta / "casos" / casos["t1"] / "rascunho" / eid
                m = np.asarray(base.nib.load(str(next(pasta_r.glob("*.nii.gz")))).dataobj) > 0
                passos = [ler_json(j).get("passos") for j in pasta_r.glob("*.json")]
                return m, next(x for x in passos if x is not None)

            axial = tela("axial")
            corte = int(p.evaluate("() => document.querySelector('[data-plano=axial] input[type=range]').value"))
            inteiro = volume()
            campo = p.locator("input[aria-label='Diâmetro do pincel em mm']").last
            do_pincel = campo.input_value()
            p.keyboard.press("d")
            vizinhos = p.locator("select[aria-label='Até onde os cortes vizinhos acompanham']")
            checar("a ferramenta explica o gesto e mostra o alcance", "arraste" in mensagem() and vizinhos.is_visible() and not p.locator("select[aria-label='Cortes pintados de uma vez']").is_visible(), mensagem())
            campo.fill("16")
            campo.press("Enter")
            arrastar(axial, (5, 45), (12, 45))
            checar("longe da borda nada anda, e a tela diz por quê", volume() == inteiro and "dentro do círculo" in mensagem(), (volume(), mensagem()))

            arrastar(axial, (39, 18), (45, 18))
            m, passos = gravado()
            passo = passos[-1]
            errados = int((m != alvo_puxado(passo)).sum())
            cortes = np.flatnonzero((m != base.ALVO).any((0, 1)))
            checar("o arrasto dá a curva, voxel a voxel", errados <= 1 and int((m & ~base.ALVO).sum()) > 20, (errados, int((m & ~base.ALVO).sum())))
            checar("os cortes vizinhos acompanham, até o alcance", len(cortes) >= 5 and cortes[0] < corte < cortes[-1] and max(corte - cortes[0], cortes[-1] - corte) * base.SP[2] <= 8, (corte, cortes.tolist()))
            checar("o passo vai para o código", (passo["op"], passo["ferramenta"], passo["plano"], passo["cortes"], passo["raio_mm"], passo["alcance_mm"]) == ("puxar", "puxar", "axial", [int(cortes[0]), int(cortes[-1])], 8, 8), passo)
            p.keyboard.press("Control+z")
            checar("um desfazer devolve o arrasto inteiro", volume() == inteiro and (gravado()[0] == base.ALVO).all(), volume())
            p.keyboard.press("Control+y")
            checar("refazer puxa de novo", (gravado()[0] == m).all())
            p.keyboard.press("Control+z")

            arrastar(axial, (39, 18), (45, 18), solta=False)
            no_meio = volume()
            p.keyboard.press("Escape")
            p.wait_for_timeout(60)
            p.mouse.up()
            p.wait_for_timeout(60)
            checar("Esc cancela o arrasto", "cancelado" in mensagem() and (gravado()[0] == base.ALVO).all(), (no_meio, volume(), mensagem()))


            p.mouse.move(*axial(39, 18))
            p.mouse.down()
            for x in (42, 46, 50, 44, 39):
                p.mouse.move(*axial(x, 18))
                p.wait_for_timeout(30)
            p.mouse.up()
            p.wait_for_timeout(80)
            checar("ida e volta deixa como estava", (gravado()[0] == base.ALVO).all(), volume())

            vizinhos.select_option("0")
            arrastar(axial, (39, 18), (45, 18))
            m, passos = gravado()
            checar("só este corte: os vizinhos ficam", np.flatnonzero((m != base.ALVO).any((0, 1))).tolist() == [corte] and passos[-1]["alcance_mm"] == 0, passos[-1])
            p.keyboard.press("Control+z")
            vizinhos.select_option("raio")

            arrastar(axial, (30, 11), (30, 4))
            recado = mensagem()
            m, passos = gravado()
            checar("a borda para no órgão travado", not (m & base.OSSO).any() and (m & ~base.ALVO).any(), (recado, passos[-1:], int((m & base.OSSO).sum()), int((m & ~base.ALVO).sum())))
            p.keyboard.press("Control+z")

            sagital = tela("sagital")
            arrastar(sagital, (25, 20), (31, 20))
            m, passos = gravado()
            passo = passos[-1]
            errados = int((m != alvo_puxado(passo)).sum())
            checar("vale também na sagital", passo["plano"] == "sagital" and errados <= 1 and int((m & ~base.ALVO).sum()) > 20, (passo, errados))
            p.keyboard.press("Control+z")

            x, y = axial(39, 18)
            p.mouse.move(x, y)
            p.mouse.down(button="right")
            p.mouse.move(x + 40, y, steps=5)
            p.mouse.up(button="right")
            maior = float(campo.input_value())
            p.keyboard.press("b")
            checar("o botão direito aumenta o círculo, e o pincel guarda o dele", maior > 16 and campo.input_value() == do_pincel and not vizinhos.is_visible(), (maior, campo.input_value(), do_pincel))
            p.keyboard.press("d")
            checar("de volta à ferramenta, o círculo é o que ficou", float(campo.input_value()) == maior, campo.input_value())
            checar("nenhum erro de página", not erros, erros)
            linha_fina(nav)
            mistura(nav)
            tempo(nav)
        finally:
            nav.close()
            srv.shutdown()
            srv.server_close()
    print(f"\n{len(OK)} verificações certas, {len(FALHAS)} falhas")
    return 1 if FALHAS else 0


if __name__ == "__main__":
    sys.exit(main())
