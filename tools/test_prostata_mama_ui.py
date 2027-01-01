"""As chaves Próstata e Mama no Rodar agora: painel, teclado, apagados com motivo, ida e volta, 1366 px, árabe e japonês."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import radai_axila
import radai_languages as linguas
import radai_pelve
import test_protocolos_coluna_ui as coluna

FILHOS = ("prostata_pelve", "loja_prostatica", "loja_sem_drenagens", "mama_direita", "mama_esquerda")
PELVICAS = sorted(radai_pelve.CHAVES)
DRENAGEM = {"prostata_pelve": "lnl_pelvis_m", "loja_prostatica": "lnl_pelvis_loja"}
OP = '.p4-op[data-op-chave="%s"] [data-op="%s"]'


class ChavesProstataMama(unittest.TestCase):
    patch_instalado = True
    ombro = (True, "")
    # GUARDA: a classe da coluna fica no módulo dela; com nome aqui, os testes dela rodariam de novo.
    serve, pronto, abrir_serie, selecionar, chaves = (
        getattr(coluna.ColunaDosProtocolos, n) for n in ("serve", "pronto", "abrir_serie", "selecionar", "chaves"))

    def setUp(self):
        self.enterContext(patch("radai_pelve.disponivel", return_value=self.patch_instalado))
        self.enterContext(patch("radai_musculos_ombro.disponivel", return_value=self.ombro))
        coluna.ColunaDosProtocolos.setUp(self)
        self.erros = []
        self.page.on("pageerror", lambda e: self.erros.append(str(e)))
        self.addCleanup(lambda: self.assertFalse(self.erros))
        self.page.set_viewport_size({"width": 1366, "height": 768})

    def op(self, chave, op):
        return self.page.locator(OP % (chave, op))

    def ligar(self, chave):
        self.selecionar('input[data-prot="%s"]' % chave)

    def marcar(self, chave, op):
        self.selecionar(OP % (chave, op))

    def estado(self, chave):
        return self.page.locator('.p4-op[data-op-chave="%s"] [data-op]:not([data-op=""])' % chave).evaluate_all(
            "bs => bs.filter(b => 'true' === (b.getAttribute('aria-checked') || b.getAttribute('aria-pressed'))).map(b => b.dataset.op)")

    def nota(self, chave):
        return self.page.locator('.p4-op[data-op-chave="%s"] [role=status]' % chave).inner_text()

    def pedido(self, cod):
        p = self.requests[-1]
        self.assertEqual(p["protocolos"], [cod])
        por = {x["cod"]: x for x in self.page.evaluate("OPC.CT.protocolos")}
        ligadas = {t for t, v in p["tasks"].items() if v}
        self.assertEqual(ligadas, set(por[cod]["tasks"]))
        self.assertEqual([t for t in PELVICAS if p["tasks"].get(t)], [DRENAGEM[cod]] if cod in DRENAGEM else [])
        return p


class ComOPatch(ChavesProstataMama):
    def test_so_duas_chaves_na_lista_e_paineis_fechados(self):
        self.abrir_serie("CT")
        linhas = self.page.locator("input[data-prot]").evaluate_all("xs => xs.map(x => x.dataset.prot)")
        self.assertFalse(set(linhas) & set(FILHOS))
        self.assertEqual([linhas.count(c) for c in ("prostata", "mama", "pelve_ginecologica", "reto_pelve")], [1] * 4)
        self.assertEqual(self.page.locator(".p4-op").count(), 2)
        self.assertEqual(self.page.locator(".p4-op:visible").count(), 0)

    def test_prostata_em_cada_combinacao(self):
        self.abrir_serie("CT")
        self.ligar("prostata")
        notas = {}
        for op, cod, marcadas, dentro, fora in (
                (None, "prostata", ["prostata"], {"prostate", "seminal_vesicles"}, {"LNL_PELVIS", "ProstateBed"}),
                ("drenagens", "prostata_pelve", ["prostata", "drenagens"], {"prostate", "seminal_vesicles", "LNL_PELVIS"}, {"ProstateBed"}),
                ("loja", "loja_prostatica", ["loja", "drenagens"], {"ProstateBed", "LNL_PELVIS"}, {"prostate", "seminal_vesicles"}),
                ("drenagens", "loja_sem_drenagens", ["loja"], {"ProstateBed"}, {"prostate", "seminal_vesicles", "LNL_PELVIS"}),
                ("prostata", "prostata", ["prostata"], {"prostate", "seminal_vesicles"}, {"LNL_PELVIS", "ProstateBed"})):
            with self.subTest(codigo=cod, botao=op):
                if op:
                    self.marcar("prostata", op)
                self.pedido(cod)
                self.assertEqual(self.estado("prostata"), marcadas)
                self.assertTrue(self.page.locator('input[data-prot="prostata"]').is_checked())
                self.assertLessEqual(dentro, self.chaves())
                self.assertFalse(fora & self.chaves())
                notas[cod] = self.nota("prostata")
        self.assertEqual(len(set(notas.values())), 4)
        self.assertIn("Loja Prostática sem drenagens", self.page.evaluate(
            "ligarProtocolo(SERIES[0], escolhaDe(SERIES[0]), 'loja_sem_drenagens', true), resumoDoModo(SERIES[0])"))

    def test_mama_um_lado_os_dois_e_nenhum(self):
        self.abrir_serie("CT")
        self.ligar("mama")
        baco, figado = {"spleen", "heart_ventricle_left"}, {"liver"}
        vistas = []
        for op, cod, marcadas, fora in (
                (None, "mama", [], set()),
                ("direita", "mama_direita", ["direita"], baco),
                ("esquerda", "mama", ["direita", "esquerda"], set()),
                ("direita", "mama_esquerda", ["esquerda"], figado),
                ("esquerda", "mama", [], set())):
            with self.subTest(codigo=cod, botao=op):
                if op:
                    self.marcar("mama", op)
                self.assertEqual(self.pedido(cod)["tasks"]["moose_lv"], int(cod != "mama_direita"))
                self.assertEqual(self.estado("mama"), marcadas)
                self.assertEqual((baco | figado | {"breast_left", "breast_right", "heart", "prv_da"}) - self.chaves(), fora)
                vistas.append(self.nota("mama"))
        self.assertEqual(len(set(vistas)), 4, "nenhuma, direita, esquerda e as duas dizem coisas diferentes")
        self.assertEqual(vistas[0], vistas[-1])
        self.assertIn("vale como as duas", vistas[0])
        for i, lado in ((1, "esquerda"), (3, "direita")):
            self.assertIn("mama %s também sai, como órgão de risco" % lado, vistas[i])

        self.marcar("mama", "direita")
        self.marcar("mama", "esquerda")
        self.ligar("mama")
        self.assertEqual(self.requests[-1]["protocolos"], [])
        self.ligar("mama")
        self.assertEqual(self.estado("mama"), [])

    def test_drenagens_da_mama_um_lado_o_outro_e_os_dois(self):
        self.abrir_serie("CT")
        self.ligar("mama")
        self.assertNotIn("mama_drenagens", self.requests[-1])
        self.assertIn("rascunhos feitos por regras anatômicas", self.page.locator('.p4-op[data-op-chave="mama"]').inner_text())
        por_lado = {lado: set(radai_axila.chaves((lado,))) for lado in ("right", "left")}
        dren = lambda: {c for c in self.chaves() if radai_axila.e_volume(c)}
        for op, cod, marcadas, lados in (
                ("dren_direita", "mama_direita", ["direita", "dren_direita"], ["right"]),
                ("dren_esquerda", "mama", ["direita", "dren_direita", "esquerda", "dren_esquerda"], ["right", "left"]),
                ("dren_direita", "mama", ["direita", "esquerda", "dren_esquerda"], ["left"]),
                ("esquerda", "mama_direita", ["direita"], []),
                ("dren_esquerda", "mama", ["direita", "esquerda", "dren_esquerda"], ["left"])):
            with self.subTest(botao=op, lados=lados):
                self.marcar("mama", op)
                p = self.pedido(cod)
                self.assertEqual(self.estado("mama"), marcadas)
                self.assertEqual(p.get("mama_drenagens"), lados or None)
                self.assertEqual(dren(), set().union(*(por_lado[x] for x in lados)))
                self.assertEqual("Tempo a mais das drenagens" in self.page.locator("body").inner_text(), bool(lados))
        self.assertIn("Drenagens da mama esquerda", self.page.evaluate("resumoDoModo(SERIES[0])"))

        self.ligar("mama")
        self.assertNotIn("mama_drenagens", self.requests[-1])
        self.ligar("mama")
        self.assertEqual((self.estado("mama"), self.requests[-1].get("mama_drenagens")), ([], None))

    def test_o_personalizado_leva_as_drenagens_de_onde_partiu(self):
        self.abrir_serie("CT")
        self.ligar("mama")
        self.marcar("mama", "dren_esquerda")
        self.selecionar('input[data-task="abdominal_muscles"]')
        self.assertEqual(self.requests[-1]["origem_personalizada"]["mama_drenagens"], ["left"])
        self.assertLessEqual(set(radai_axila.chaves(("left",))), self.chaves())

    def test_teclado(self):
        p = self.page
        foco = lambda: p.evaluate("document.activeElement.dataset.op || document.activeElement.dataset.prot")
        def tecla(t):
            with p.expect_response(lambda r: r.url.endswith("/previa_da_entrega")):
                p.keyboard.press(t)
            self.pronto()
        self.abrir_serie("CT")
        p.locator('input[data-prot="prostata"]').focus()
        tecla("Space")
        p.keyboard.press("Tab")
        p.keyboard.press("Tab")
        self.assertEqual(foco(), "prostata")
        self.assertNotEqual(self.op("prostata", "prostata").evaluate("b => getComputedStyle(b).outlineStyle"), "none")
        tecla("ArrowRight")
        self.assertEqual((foco(), self.estado("prostata")), ("loja", ["loja"]))
        p.keyboard.press("Tab")
        self.assertEqual(foco(), "drenagens")
        tecla("Space")
        self.assertEqual(self.estado("prostata"), ["loja", "drenagens"])
        self.assertEqual(foco(), "drenagens", "o foco fica no botão")
        self.pedido("loja_prostatica")
        p.keyboard.press("Shift+Tab")
        self.assertEqual(foco(), "loja", "o grupo é uma parada só, na opção marcada")
        tecla("ArrowRight")
        self.assertEqual((foco(), self.estado("prostata")), ("prostata", ["prostata", "drenagens"]))
        p.locator('input[data-prot="mama"]').focus()
        tecla("Space")
        p.keyboard.press("Tab")
        p.keyboard.press("Tab")
        self.assertEqual(foco(), "direita")
        tecla("Space")
        p.keyboard.press("Tab")
        p.keyboard.press("Tab")
        tecla("Enter")
        self.assertEqual(self.estado("mama"), ["direita", "esquerda"])
        papeis = p.evaluate("""() => [document.querySelectorAll('.p4-op [role=radiogroup] > [role=radio][aria-checked]').length,
            document.querySelectorAll('.p4-op button:not([role])[aria-pressed]').length,
            document.querySelectorAll('.p4-op[role=group][aria-label]').length]""")
        self.assertEqual(papeis, [2, 5, 2])

    def test_nada_anda_ao_clicar(self):
        self.abrir_serie("CT")
        for chave, ops in (("prostata", ("drenagens", "loja", "drenagens", "prostata")), ("mama", ("direita", "esquerda", "dren_direita", "dren_esquerda", "direita", "esquerda"))):
            self.ligar(chave)
            medir = lambda: self.page.evaluate("""c => Array.from(document.querySelectorAll('.p4-prot .p4-ln, .p4-op[data-op-chave="' + c + '"] button'))
                .map(x => { const r = x.getBoundingClientRect(), t = document.querySelector('.p4-prot').getBoundingClientRect();
                            return [r.x - t.x, r.y - t.y, r.width, r.height].map(Math.round) })""", chave)
            antes = medir()
            for op in ops:
                self.marcar(chave, op)
                self.assertEqual(medir(), antes, (chave, op))

    def test_ida_e_volta_e_troca_de_serie(self):
        p = self.page
        casos = (("prostata", (), "prostata"), ("prostata", ("drenagens",), "prostata_pelve"), ("prostata", ("loja",), "loja_sem_drenagens"),
                 ("prostata", ("loja", "drenagens"), "loja_prostatica"), ("mama", (), "mama"), ("mama", ("direita",), "mama_direita"),
                 ("mama", ("esquerda",), "mama_esquerda"), ("mama", ("direita", "esquerda"), "mama"),
                 ("mama", ("dren_direita",), "mama_direita"), ("mama", ("dren_direita", "dren_esquerda"), "mama"))
        for chave, ops, cod in casos:
            with self.subTest(codigo=cod, marcados=ops):
                self.abrir_serie("CT")
                p.evaluate("reiniciarProtocolo(escolhaDe(SERIES[0])), escolhaDe(SERIES[0]).prot = {}, _acertarPainel(0)")
                self.ligar(chave)
                for op in ops:
                    self.marcar(chave, op)
                pedido, marcados = self.pedido(cod), self.estado(chave)
                p.evaluate("""() => { el('pasta').value='fantoma'; guardarRascunhoLote();
                    LT_RASCUNHO=JSON.parse(sessionStorage.getItem('radai_lote_rascunho_v814'));
                    ESCOLHA={}; _ltFim(SERIES, {final:true}, LT_LER,7,'fantoma',{quieto:true}); }""")
                self.pronto()
                self.assertEqual(p.evaluate("payloadDaSerie(SERIES[0])"), pedido)
                self.assertEqual(self.estado(chave), marcados)
                self.assertTrue(p.locator('.p4-op[data-op-chave="%s"]' % chave).is_visible())
                self.queued.clear()
                with p.expect_response(lambda r: r.url.endswith("/api/lote/enfileirar")):
                    p.evaluate("mandarParaAFila(SERIES)")
                self.assertEqual(self.queued, [pedido])
                p.wait_for_function("jaEnviada(SERIES[0]) && !ENVIANDO_PARA_FILA")
                p.evaluate("ENVIADAS = {}")

        p.evaluate("""() => { SERIES = [1,2].map(n => ({modalidade:'CT', pasta:'fantoma', uid:'9.9.'+n, cortes:100}));
            SERIES.forEach(s => { porNoCarrinho(s,true); escolhaDe(s).modo='perso' }); sincronizarIncl(); pintarTabela(); }""")
        for i, op in ((0, "direita"), (1, "esquerda")):
            for seletor in ('input[data-prot="mama"]', OP % ("mama", op)):
                p.locator("#perso_%d %s" % (i, seletor)).evaluate("b => b.click()")
        p.evaluate("pintarTabela()")
        self.assertEqual(p.evaluate("SERIES.map(s => payloadDaSerie(s).protocolos[0])"), ["mama_direita", "mama_esquerda"])
        for i, op in ((0, "direita"), (1, "esquerda")):
            self.assertEqual(p.locator('#perso_%d .p4-op [data-op][aria-pressed=true]' % i).evaluate_all("bs => bs.map(b => b.dataset.op)"), [op])

    def test_o_que_a_pessoa_tirou_continua_fora_e_o_personalizado_parte_da_escolha(self):
        p = self.page
        self.abrir_serie("CT")
        self.ligar("prostata")
        with p.expect_response(lambda r: r.url.endswith("/previa_da_entrega")):
            p.locator('[data-oar-x="urinary_bladder"]').evaluate("b => b.click()")
        self.marcar("prostata", "loja")
        self.assertEqual(self.requests[-1]["oar_fora"], ["urinary_bladder"])
        self.assertIn("urinary_bladder", self.chaves("data-oar-volta"))
        antes = self.chaves()
        self.selecionar('input[data-task="abdominal_muscles"]')
        self.assertEqual(self.requests[-1]["origem_personalizada"]["protocolos"], ["loja_sem_drenagens"])
        self.assertFalse(p.locator(".p4-op:visible").count())
        self.assertFalse(p.locator('input[data-prot="prostata"]').is_checked())
        self.assertLessEqual(antes, self.chaves())

    def test_ajuda_e_nome_na_fila(self):
        p = self.page
        self.abrir_serie("CT")
        def ajuda(tipo="prot", cod="prostata"):
            p.locator('[data-p4-aj="%s"][data-cod="%s"]' % (tipo, cod)).evaluate("q => q.click()")
            texto = p.locator(".tk-modal-ficha .tk-b").text_content()
            p.keyboard.press("Escape")
            p.locator(".tk-modal-ficha").wait_for(state="detached")
            return texto
        self.ligar("prostata")
        self.assertIn("CADS 556", ajuda())
        self.marcar("prostata", "loja")
        self.assertIn("Sai só ProstateBed_ai", ajuda())
        self.assertIn("FULL não levam próstata", ajuda("grav", "full"))
        self.ligar("mama")
        self.marcar("mama", "dren_direita")
        self.assertIn("mamária interna", ajuda(cod="mama"))
        self.assertIn("Não há rede treinada", ajuda(cod="mama"))
        for cod, nome in (("drenagens_mama_direita", "Drenagens da mama direita"), ("loja_sem_drenagens", "Loja Prostática sem drenagens"), ("mama_direita", "Mama Direita"),
                          ("mama_esquerda", "Mama Esquerda"), ("prostata_pelve", "Próstata com Pelve")):
            self.assertEqual(p.evaluate("c => radaiNomeDoProtocolo(c)", cod), nome)

    def test_arabe_japones_alemao_e_portugues_a_1366(self):
        p = self.page
        p.route("**" + linguas.ROTA_JS + "*", lambda r: r.fulfill(content_type="application/javascript", body=linguas.corpo_js()))
        for lingua, sentido in (("ar", "rtl"), ("ja", "ltr"), ("de", "ltr"), ("pt-BR", "ltr")):
            p.add_init_script("localStorage.setItem('radai_idioma','%s')" % lingua)
            p.goto("http://suite.test/lote")
            p.wait_for_function("typeof OPC !== 'undefined' && OPC.CT && OPC.MR && !!window.radaiFrase")
            self.abrir_serie("CT")
            for chave, op in (("prostata", "loja"), ("prostata", "drenagens"), ("mama", "dren_direita")):
                if not self.page.locator('input[data-prot="%s"]' % chave).is_checked():
                    self.ligar(chave)
                self.marcar(chave, op)
                p.wait_for_timeout(150)
                visto = p.locator('.p4-op[data-op-chave="%s"]' % chave).evaluate("""cx => ({
                    sentido: getComputedStyle(cx).direction, sobra: cx.scrollWidth - cx.clientWidth,
                    altos: Array.from(cx.querySelectorAll('button')).every(b => b.offsetHeight >= 28 && b.scrollWidth <= b.clientWidth),
                    textos: Array.from(cx.querySelectorAll('button, p')).flatMap(x => [x.textContent, x.getAttribute('aria-label') || ''])
                            .concat(cx.getAttribute('aria-label'))})""")
                with self.subTest(lingua=lingua, chave=chave, botao=op):
                    self.assertEqual((visto["sentido"], visto["altos"]), (sentido, True))
                    self.assertLessEqual(visto["sobra"], 0)
                    self.assertFalse([t for t in visto["textos"] if linguas.normalizar(t) in linguas.FRASES.get(lingua, {})], "frase em português")


class SemOPesoDoOmbro(ChavesProstataMama):
    ombro = (False, "Falta o peso dos músculos do ombro.")

    def test_as_drenagens_da_mama_ficam_apagadas_com_o_motivo(self):
        self.abrir_serie("CT")
        self.ligar("mama")
        apagados = self.page.locator('.p4-op[data-op-chave="mama"] [data-op^="dren_"]')
        self.assertEqual(apagados.evaluate_all("bs => bs.map(b => b.getAttribute('aria-label'))"),
                         ["Incluir drenagens da mama direita", "Incluir drenagens da mama esquerda"])
        feitos = len(self.requests)
        for b in apagados.all():
            self.assertEqual(b.get_attribute("aria-disabled"), "true")
            self.assertIn(self.ombro[1], b.evaluate("b => document.getElementById(b.getAttribute('aria-describedby')).innerText"))
            b.focus()
            self.assertTrue(b.evaluate("b => b === document.activeElement"))
            self.page.keyboard.press("Space")
            b.click(force=True)
            self.assertEqual(b.get_attribute("aria-pressed"), "false")
        self.page.wait_for_timeout(400)
        self.assertEqual(len(self.requests), feitos)


class SemOPatch(ChavesProstataMama):
    patch_instalado = False

    def test_loja_e_drenagens_apagadas_com_motivo_e_a_prostata_funciona(self):
        p = self.page
        self.abrir_serie("CT")
        self.ligar("prostata")
        self.pedido("prostata")
        feitos = len(self.requests)
        self.assertIsNone(self.op("prostata", "prostata").get_attribute("aria-disabled"))
        for op in ("loja", "drenagens"):
            b = self.op("prostata", op)
            self.assertEqual(b.get_attribute("aria-disabled"), "true")
            motivo = b.evaluate("b => document.getElementById(b.getAttribute('aria-describedby')).innerText")
            self.assertEqual(motivo, radai_pelve.INDISPONIVEL + radai_pelve.ONDE_INSTALAR)
            b.click(force=True)
        self.op("prostata", "prostata").focus()
        p.keyboard.press("ArrowRight")
        self.assertEqual(p.evaluate("document.activeElement.dataset.op"), "loja", "a seta alcança o apagado")
        p.keyboard.press("Space")
        p.keyboard.press("Tab")
        self.assertEqual(p.evaluate("document.activeElement.dataset.op"), "drenagens")
        p.keyboard.press("Space")
        p.wait_for_timeout(400)
        self.assertEqual(self.estado("prostata"), ["prostata"])
        self.assertEqual(len(self.requests), feitos)
        with p.expect_response(lambda r: r.url.endswith("/api/lote/enfileirar")):
            p.evaluate("mandarParaAFila(SERIES)")
        self.assertEqual(self.queued[0]["protocolos"], ["prostata"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
