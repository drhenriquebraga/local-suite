""""Somar ao volume" no Rodar agora e no editor de protocolos: mouse, teclado, apagado com motivo, ida e volta, 1366 px, árabe e japonês."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import radai_languages as linguas
import radai_pelve
import test_protocolos_coluna_ui as coluna

PECA = '.p4-pc[data-pc="%s"] [data-peca="%s"]'
COMUNS, EXTERNOS = ({n[:-3] for n in radai_pelve.PECAS[p]} for p in ("comum", "externa"))
INGUINAIS, CANAL = ({n[:-3] for n in radai_pelve.PECAS[p]} for p in ("inguinal", "canal"))


class SomarAoVolume(unittest.TestCase):
    # GUARDA: a classe da coluna fica no módulo dela; com nome aqui, os testes dela rodariam de novo.
    serve, pronto, abrir_serie, selecionar, chaves = (
        getattr(coluna.ColunaDosProtocolos, n) for n in ("serve", "pronto", "abrir_serie", "selecionar", "chaves"))

    def setUp(self):
        self.enterContext(patch("radai_pelve.disponivel", return_value=True))
        coluna.ColunaDosProtocolos.setUp(self)
        self.erros = []
        self.page.on("pageerror", lambda e: self.erros.append(str(e)))
        self.addCleanup(lambda: self.assertFalse(self.erros))
        self.page.set_viewport_size({"width": 1366, "height": 768})

    def ligar(self, chave):
        self.selecionar('input[data-prot="%s"]' % chave)

    def peca(self, chave, peca):
        self.selecionar(PECA % (chave, peca))

    def ligadas(self, chave):
        return self.page.locator('.p4-pc[data-pc="%s"] [data-peca][aria-pressed=true]' % chave).evaluate_all("bs => bs.map(b => b.dataset.peca)")

    def nota(self, chave):
        return self.page.locator('.p4-pc[data-pc="%s"] [role=status]' % chave).inner_text()

    def pedido(self, cod, somar=None):
        p = self.requests[-1]
        self.assertEqual((p["protocolos"], p.get("pelve_c19")), ([cod], None if somar is None else {"somar": somar}))
        return p

    def test_os_botoes_aparecem_com_a_chave_e_ja_no_de_sempre(self):
        self.abrir_serie("CT")
        self.assertCountEqual(self.page.locator(".p4-pc").evaluate_all("cs => cs.map(c => c.dataset.pc)"), ["prostata", "pelve_ginecologica", "reto_pelve"])
        self.assertEqual(self.page.locator(".p4-pc:visible").count(), 0)
        for chave, cod, sempre, botoes in (("pelve_ginecologica", "pelve_ginecologica", ["comum", "externa"], 3), ("reto_pelve", "reto_pelve", [], 4)):
            with self.subTest(chave=chave):
                self.ligar(chave)
                self.assertEqual(self.page.locator('.p4-pc[data-pc="%s"] [data-peca]:visible' % chave).count(), botoes)
                self.assertEqual(self.ligadas(chave), sempre)
                self.pedido(cod)
                self.assertIn("não muda", self.nota(chave))
                self.ligar(chave)
                self.assertEqual(self.page.locator(".p4-pc:visible").count(), 0)

    def test_somar_e_tirar_no_reto(self):
        self.abrir_serie("CT")
        self.ligar("reto_pelve")
        base = self.chaves()
        self.assertFalse(base & (COMUNS | EXTERNOS | INGUINAIS | CANAL))
        for peca, somar, entram in (("externa", ["externa"], EXTERNOS), ("comum", ["comum", "externa"], COMUNS | EXTERNOS), ("comum", ["externa"], EXTERNOS),
                                    ("externa", None, set()),

                                    ("canal", ["externa", "inguinal", "canal"], EXTERNOS | INGUINAIS | CANAL),
                                    ("inguinal", ["externa", "canal"], EXTERNOS | CANAL)):
            with self.subTest(botao=peca, somar=somar):
                self.peca("reto_pelve", peca)
                self.pedido("reto_pelve", somar)
                self.assertEqual(self.ligadas("reto_pelve"), somar or [])
                self.assertEqual(self.chaves() - {"PELVIS_UNION"}, base | entram)
                self.assertEqual("PELVIS_UNION" in self.chaves(), bool(somar))

    def test_tirar_do_volume_na_ginecologica(self):
        self.abrir_serie("CT")
        self.ligar("pelve_ginecologica")
        cheia = self.chaves()
        self.assertLessEqual(COMUNS | EXTERNOS, cheia)
        self.peca("pelve_ginecologica", "comum")
        self.pedido("pelve_ginecologica", ["externa"])
        self.assertEqual(cheia - self.chaves(), COMUNS)
        self.peca("pelve_ginecologica", "externa")
        self.pedido("pelve_ginecologica", [])
        self.assertEqual(cheia - self.chaves(), COMUNS | EXTERNOS)

    def test_a_peca_volta_ao_desligar_os_achados(self):
        self.abrir_serie("CT")
        self.ligar("reto_pelve")
        self.peca("reto_pelve", "externa")
        cheia = self.chaves()
        self.selecionar("input.p4-ac-ck")
        self.assertEqual(self.page.locator(".p4-pc:visible").count(), 0)
        self.assertNotIn("pelve_c19", self.requests[-1])

        self.selecionar('input[data-task="lnl_pelvis_reto"]')
        self.assertFalse(self.chaves() & EXTERNOS)
        self.assertNotIn("pelve_c19", self.requests[-1])
        self.selecionar("input.p4-ac-ck")
        self.pedido("reto_pelve", ["externa"])
        self.assertEqual((self.ligadas("reto_pelve"), self.chaves()), (["externa"], cheia))

        self.selecionar('input[data-task="vertebrae_body"]')
        self.selecionar('[data-vert="L5"]')
        self.assertEqual((self.requests[-1]["pelve_c19"], self.requests[-1]["vertebras_alvo"]), ({"somar": ["externa"]}, ["L5"]))
        self.assertLessEqual(EXTERNOS | {"vertebrae_L5"}, self.chaves())

    def test_na_prostata_sem_drenagens_ficam_apagados_com_o_motivo(self):
        p = self.page
        self.abrir_serie("CT")
        self.ligar("prostata")
        bts = p.locator('.p4-pc[data-pc="prostata"] [data-peca]')
        self.assertEqual((bts.count(), self.ligadas("prostata")), (3, []))
        self.assertIn("Ligue as drenagens", self.nota("prostata"))
        feitos = len(self.requests)
        for b in bts.all():
            self.assertEqual(b.get_attribute("aria-disabled"), "true")
            self.assertIn("Ligue as drenagens", b.evaluate("b => document.getElementById(b.getAttribute('aria-describedby')).innerText"))
            b.focus()
            p.keyboard.press("Space")
            b.click(force=True)
        p.wait_for_timeout(400)
        self.assertEqual((len(self.requests), self.ligadas("prostata")), (feitos, []))
        self.selecionar('.p4-op[data-op-chave="prostata"] [data-op="drenagens"]')
        self.assertEqual(self.ligadas("prostata"), ["comum", "externa"])
        self.assertIn("não muda", self.nota("prostata"))
        self.peca("prostata", "inguinal")
        self.pedido("prostata_pelve", ["comum", "externa", "inguinal"])

        self.selecionar('.p4-op[data-op-chave="prostata"] [data-op="loja"]')
        self.pedido("loja_prostatica", ["comum", "externa", "inguinal"])
        self.selecionar('.p4-op[data-op-chave="prostata"] [data-op="drenagens"]')
        self.pedido("loja_sem_drenagens")

    def test_teclado(self):
        p = self.page
        self.abrir_serie("CT")
        self.ligar("reto_pelve")
        b = p.locator(PECA % ("reto_pelve", "comum"))
        b.focus()
        self.assertNotEqual(b.evaluate("b => getComputedStyle(b).outlineStyle"), "none")
        with p.expect_response(lambda r: r.url.endswith("/previa_da_entrega")):
            p.keyboard.press("Space")
        self.pronto()
        self.assertEqual((self.ligadas("reto_pelve"), p.evaluate("document.activeElement.dataset.peca")), (["comum"], "comum"))
        for _ in range(2):
            p.keyboard.press("Tab")
        self.assertEqual(p.evaluate("document.activeElement.dataset.peca"), "externa")
        with p.expect_response(lambda r: r.url.endswith("/previa_da_entrega")):
            p.keyboard.press("Enter")
        self.pronto()
        self.pedido("reto_pelve", ["comum", "externa"])

    def test_nada_anda_ao_clicar(self):
        self.abrir_serie("CT")
        self.ligar("reto_pelve")
        medir = lambda: self.page.evaluate("""() => Array.from(document.querySelectorAll('.p4-prot .p4-ln, .p4-pc[data-pc=reto_pelve] button'))
            .map(x => { const r = x.getBoundingClientRect(), t = document.querySelector('.p4-prot').getBoundingClientRect();
                        return [r.x - t.x, r.y - t.y, r.width, r.height].map(Math.round) })""")
        antes = medir()
        for peca in ("canal", "comum", "externa", "canal", "inguinal", "comum"):
            self.peca("reto_pelve", peca)
            self.assertEqual(medir(), antes, peca)

    def test_ida_e_volta_e_troca_de_serie(self):
        p = self.page
        self.abrir_serie("CT")
        self.ligar("reto_pelve")
        self.peca("reto_pelve", "canal")
        pedido = self.pedido("reto_pelve", ["externa", "inguinal", "canal"])
        p.evaluate("""() => { el('pasta').value='fantoma'; guardarRascunhoLote(); LT_RASCUNHO=JSON.parse(sessionStorage.getItem('radai_lote_rascunho_v814'));
            ESCOLHA={}; _ltFim(SERIES, {final:true}, LT_LER,7,'fantoma',{quieto:true}); }""")
        self.pronto()
        self.assertEqual(p.evaluate("payloadDaSerie(SERIES[0])"), pedido)
        self.assertEqual(self.ligadas("reto_pelve"), ["externa", "inguinal", "canal"])

        self.ligar("reto_pelve")
        self.ligar("reto_pelve")
        self.pedido("reto_pelve")
        self.peca("reto_pelve", "canal")
        with p.expect_response(lambda r: r.url.endswith("/api/lote/enfileirar")):
            p.evaluate("mandarParaAFila(SERIES)")
        self.assertEqual(self.queued, [pedido])
        p.evaluate("ENVIADAS = {}")
        p.evaluate("""() => { SERIES = [1,2].map(n => ({modalidade:'CT', pasta:'fantoma', uid:'9.9.'+n, cortes:100}));
            SERIES.forEach(s => { porNoCarrinho(s,true); escolhaDe(s).modo='perso' }); sincronizarIncl(); pintarTabela(); }""")
        for i, peca in ((0, "comum"), (1, "externa")):
            for seletor in ('input[data-prot="reto_pelve"]', PECA % ("reto_pelve", peca)):
                p.locator("#perso_%d %s" % (i, seletor)).evaluate("b => b.click()")
        self.assertEqual(p.evaluate("SERIES.map(s => payloadDaSerie(s).pelve_c19)"), [{"somar": ["comum"]}, {"somar": ["externa"]}])

    def test_a_ajuda_de_cada_botao_e_o_nome_na_fila(self):
        p = self.page
        self.abrir_serie("CT")
        self.ligar("reto_pelve")
        for q in radai_pelve.pecas_da_tela("reto_pelve"):
            texto = p.locator('.p4-pc[data-pc="reto_pelve"] [data-p4-aj="peca"][data-cod="%s"]' % q["cod"]).evaluate(
                "b => { _ajudaDoPainel(b); return document.querySelector('.tk-modal-ficha').textContent }")
            p.keyboard.press("Escape")
            p.locator(".tk-modal-ficha").wait_for(state="detached")
            for parte in (q["rotulo"], q["ajuda"], *q["nomes"]):
                self.assertIn(parte, texto)
        for cod, nome in (("reto_pelve+externa+inguinal", "Reto, com ilíacos externos, com inguinais"),
                          ("prostata_pelve-comum", "Próstata com Pelve, sem ilíacos comuns"), ("reto_pelve+femur", "reto_pelve+femur")):
            self.assertEqual(p.evaluate("c => radaiNomeDoProtocolo(c)", cod), nome)

    def test_arabe_japones_alemao_e_portugues_a_1366(self):
        p = self.page
        p.route("**" + linguas.ROTA_JS + "*", lambda r: r.fulfill(content_type="application/javascript", body=linguas.corpo_js()))
        for lingua, sentido in (("ar", "rtl"), ("ja", "ltr"), ("de", "ltr"), ("pt-BR", "ltr")):
            p.add_init_script("localStorage.setItem('radai_idioma','%s')" % lingua)
            p.goto("http://suite.test/lote")
            p.wait_for_function("typeof OPC !== 'undefined' && OPC.CT && OPC.MR && !!window.radaiFrase")
            self.abrir_serie("CT")
            for chave in ("prostata", "reto_pelve"):
                self.ligar(chave)
                if chave == "reto_pelve":
                    self.peca(chave, "externa")
                p.wait_for_timeout(150)
                visto = p.locator('.p4-pc[data-pc="%s"]' % chave).evaluate("""cx => ({
                    sentido: getComputedStyle(cx).direction, sobra: cx.scrollWidth - cx.clientWidth,
                    altos: Array.from(cx.querySelectorAll('.p4-ob')).every(b => b.offsetHeight >= 28 && b.scrollWidth <= b.clientWidth),
                    textos: Array.from(cx.querySelectorAll('button, p, b')).flatMap(x => [x.textContent, x.getAttribute('aria-label') || ''])})""")
                with self.subTest(lingua=lingua, chave=chave):
                    self.assertEqual((visto["sentido"], visto["altos"]), (sentido, True))
                    self.assertLessEqual(visto["sobra"], 0)
                    self.assertFalse([t for t in visto["textos"] if linguas.normalizar(t) in linguas.FRASES.get(lingua, {})], "frase em português")
                self.ligar(chave)


class EditorDaEstacao(unittest.TestCase):
    serve = coluna.ColunaDosProtocolos.serve

    def setUp(self):
        import radai_config_estacao as estacao
        import radai_panel
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        self.enterContext(patch("radai_pelve.disponivel", return_value=True))
        coluna.ColunaDosProtocolos.setUp(self)
        app = FastAPI()
        estacao.montar(app, os.environ["RADAI_CONFIG"])
        cliente = TestClient(app)

        def responder(rota):
            req = rota.request
            caminho = urlsplit(req.url).path
            if caminho == "/config":
                return rota.fulfill(content_type="text/html; charset=utf-8", body=radai_panel.PAGINA_CONFIG)
            if caminho.startswith("/api/config/"):
                r = cliente.request(req.method, req.url, content=req.post_data or b"")
                return rota.fulfill(status=r.status_code, json=r.json())
            rota.fallback()
        self.erros = []
        self.page.on("pageerror", lambda e: self.erros.append(str(e)))
        self.addCleanup(lambda: self.assertFalse(self.erros))
        self.page.route("**/*", responder)
        self.page.goto("http://suite.test/config")
        self.page.wait_for_selector("[data-copia]", state="attached")

    def clicar(self, seletor):
        self.page.locator(seletor).first.evaluate("e => e.click()")

    def duplicar(self, nome):
        self.clicar("#prot_dup")
        self.page.locator("[data-copia]").filter(has=self.page.get_by_text(nome, exact=True)).locator("[data-copiar]").first.evaluate("e => e.click()")
        self.page.wait_for_selector("#prot_selecionadas [data-sel]", state="attached")

        self.page.evaluate("for(let x = document.getElementById('prot_editor'); x; x = x.parentElement){ x.hidden = false; if(getComputedStyle(x).display === 'none') x.style.display = 'block' }")

    def marcadas(self):
        return set(self.page.locator("#prot_selecionadas [data-sel]").evaluate_all("xs => xs.map(x => x.dataset.sel)"))

    def ligadas(self):
        return self.page.locator("#prot_soma [data-peca][aria-pressed=true]").evaluate_all("bs => bs.map(b => b.dataset.peca)")

    def salvar(self):
        with self.page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/config/protocolos")) as resposta:
            self.clicar("#prot_salvar")
        d = resposta.value.json()
        self.assertTrue(d.get("ok"), d)
        return d["protocolo"]

    def test_somar_no_reto(self):
        self.duplicar("Reto")
        antes = self.marcadas()
        self.assertEqual((self.ligadas(), self.page.locator("#prot_soma [data-peca]").count()), ([], 4))
        self.clicar('#prot_soma [data-peca="canal"]')
        self.assertEqual(self.ligadas(), ["externa", "inguinal", "canal"])
        novas = {k + "_ai" for k in EXTERNOS | INGUINAIS | CANAL} | {"PELVIS_UNION_ai"}
        self.assertEqual(self.marcadas() - antes, novas)
        self.assertEqual(self.page.evaluate("document.activeElement.dataset.peca"), "canal")
        salvo = self.salvar()
        self.assertEqual(salvo["pelve_somar"], ["externa", "inguinal", "canal"])
        self.assertEqual(set(salvo["estruturas"]), antes | novas)
        pedido, = radai_pelve.pedidos_pessoais(salvo)
        self.assertEqual((pedido["perfil"], pedido["somar"]), ("reto_pelve", ["externa", "inguinal", "canal"]))

    def test_tirar_na_ginecologica_e_voltar(self):
        self.duplicar("Pelve Ginecológica")
        antes = self.marcadas()
        self.assertEqual(self.ligadas(), ["comum", "externa"])

        self.clicar('#prot_selecionadas [data-sel="LN_IliacCom_R_ai"]')
        self.clicar('#prot_selecionadas [data-sel="LN_IliacCom_L_ai"]')
        self.assertEqual(self.ligadas(), ["comum", "externa"])
        self.clicar('#prot_soma [data-peca="comum"]')
        self.assertEqual((self.ligadas(), antes - self.marcadas()), (["externa"], {k + "_ai" for k in COMUNS}))
        salvo = self.salvar()
        self.assertEqual(salvo["pelve_somar"], ["externa"])
        self.assertEqual(radai_pelve.pedidos_pessoais(salvo)[0]["somar"], ["externa"])

    def test_sem_pelve_nao_ha_botoes(self):
        self.duplicar("Tórax")
        self.assertTrue(self.page.locator("#prot_soma").evaluate("e => e.hidden"))


if __name__ == "__main__":
    unittest.main()
