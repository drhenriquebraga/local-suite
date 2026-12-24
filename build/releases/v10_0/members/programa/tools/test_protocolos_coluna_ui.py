"""Exercita os protocolos da quarta coluna no navegador, com séries fictícias."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import radai_batch as lote
import radai_config as config


class ColunaDosProtocolos(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        cfg = Path(pasta.name) / "config.txt"
        self.enterContext(patch.dict(os.environ, {"RADAI_CONFIG": str(cfg)}))
        self.enterContext(patch("radai_snc_rm.disponivel", return_value=True))
        self.enterContext(patch("radai_hnlnl.disponivel", return_value=(True, "")))
        self.enterContext(patch("radai_v9_motores.disponivel", return_value=(True, "")))
        self.enterContext(patch("radai_prv_da.instalado", return_value=True))
        self.proprio = cfg.with_name(config.NOME_DOS_PROTOCOLOS)
        self.proprio.write_text(json.dumps({"protocolos": [{
            "id": "estacao-antiga", "nome": "Da estação", "modalidade": "CT",
            "estruturas": ["urinary_bladder"], "merges": []}]}), encoding="utf-8")
        self.antes = self.proprio.read_bytes()
        app = FastAPI()
        lote.montar(app)
        self.api = TestClient(app)
        playwright = self.enterContext(sync_playwright())
        chrome = Path(os.environ.get("RADAI_CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe"))
        browser = playwright.chromium.launch(headless=True, executable_path=str(chrome) if chrome.is_file() else None)
        self.addCleanup(browser.close)
        self.page = browser.new_page(locale="pt-BR", reduced_motion="reduce")
        self.requests = []
        self.queued = []
        self.page.route("**/*", self.serve)
        self.page.goto("http://suite.test/lote")
        self.page.wait_for_function("typeof OPC !== 'undefined' && OPC.CT && OPC.MR")

    def serve(self, route):
        request = route.request
        path = urlsplit(request.url).path
        if path == "/api/lote/enfileirar":
            self.queued.extend(request.post_data_json["series"])
            return route.fulfill(json={"ok": True, "enfileiradas": 1})
        if path == "/api/lote/previa_da_entrega":
            self.requests.append(request.post_data_json["serie"])
        if path in ("/lote", "/api/lote/opcoes", "/api/lote/previa_da_entrega"):
            response = self.api.request(request.method, request.url, content=request.post_data or b"")
            return route.fulfill(status=response.status_code, content_type=response.headers["content-type"],
                                 body=response.content)
        if path.endswith(".js"):
            return route.fulfill(content_type="application/javascript", body="")
        return route.fulfill(json={})

    def test_pelve_zip_renomeado_por_arraste_e_selecao(self):
        import radai_atualizar, radai_plugins_ui
        pagina = ('<!doctype html><html><body><div id="ps_pelve">' +
                  radai_plugins_ui.PELVE + '</div>' + radai_atualizar.PARA_A_CASCA + '</body></html>')
        p = self.page
        uploads = []
        def pacote(r):
            uploads.append((r.request.headers.get("x-radai-patch"),r.request.post_data_buffer))
            r.fulfill(json={"modo":"pelve", "versao":"C19"})
        p.route("**/teste-pelve", lambda r: r.fulfill(content_type="text/html",body=pagina))
        p.route("**/api/setup-offline/pelve/estado",
                lambda r: r.fulfill(json={"codigo":"C19","estado":"ready"}))
        p.route("**/api/setup-offline/pacote",pacote)
        p.goto('http://suite.test/teste-pelve')
        p.wait_for_function("document.querySelector('#pelvePesos').dataset.state==='ready'")
        self.assertEqual(p.locator('#pelveCodigo').inner_text(), "C19")
        self.assertFalse(p.locator('#pelveRede').is_visible())
        p.locator('#btPelveAuto').click()
        self.assertTrue(p.locator('#pelveRede').is_visible())
        p.locator('#btPelveAuto').click()
        with p.expect_response("**/api/setup-offline/pacote"):
            p.locator("#btPelveOffline").evaluate("""el=>{
              const dt=new DataTransfer();
              dt.items.add(new File(['teste1'],'nome personalizado.ZIP'));
              el.dispatchEvent(new DragEvent('drop',{bubbles:true,dataTransfer:dt}));
            }""")
        p.wait_for_function("!document.querySelector('#btPelveOffline').disabled")
        with p.expect_response("**/api/setup-offline/pacote"):
            p.locator('#pelveOfflineFile').set_input_files(
                {"name":"outro.zip","mimeType":"application/zip","buffer":b"teste2"})
        self.assertEqual(uploads,[('pelve-c19',b'teste1'),('pelve-c19',b'teste2')])

    def abrir_serie(self, modalidade):
        self.page.evaluate("""mod => {
            const s = {modalidade:mod, pasta:'fantoma', uid:'1.2.3.'+(mod==='CT'?1:2), cortes:100};
            SERIES=[s]; porNoCarrinho(s,true); sincronizarIncl(); pintarTabela(); psAbrir('cx2',true);
            escolhaDe(s).modo='perso'; _acertarPainel(0);
        }""", modalidade)
        self.pronto()

    def pronto(self):
        self.page.locator('#p4e_0[aria-busy="false"] .oar-tags').first.wait_for()

    def selecionar(self, seletor):


        with self.page.expect_response(lambda r: r.url.endswith("/previa_da_entrega")):
            restantes = self.page.locator(seletor).evaluate(
                "botao => {botao.click(); return document.querySelectorAll('#p4e_0 .oar-tag').length}")
            self.assertEqual(restantes, 0)
        self.pronto()

    def chaves(self, atributo="data-oar-x"):
        return set(self.page.locator("#p4e_0 [" + atributo + "]").evaluate_all(
            "(itens, attr) => itens.map(x=>x.getAttribute(attr))", atributo))

    def test_editor_filtros_ordenacao_lotes_e_copia(self):
        import radai_config_estacao as est
        import radai_panel as panel
        self.enterContext(patch("radai_pelve.disponivel", return_value=False))
        app = FastAPI()
        est.montar(app, os.environ["RADAI_CONFIG"])
        client = TestClient(app)
        p = self.page
        erros = []
        p.on("pageerror", lambda e: erros.append(str(e)))
        def responder(route):
            req = route.request
            path = urlsplit(req.url).path
            if path == "/config":
                return route.fulfill(content_type="text/html; charset=utf-8", body=panel.PAGINA_CONFIG)
            if path.startswith("/api/config/"):
                resp = client.request(req.method, req.url, content=req.post_data or b"")
                return route.fulfill(status=resp.status_code, json=resp.json())
            route.fallback()
        p.route("**/*", responder)
        p.goto("http://suite.test/config")
        p.wait_for_selector("[data-copia]", state="attached")
        def clicar(s):
            p.locator(s).first.evaluate("e=>e.click()")
        def buscar(s,valor):
            p.locator(s).first.evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('input'))}",valor)
        clicar("#prot_dup")
        clicar('[data-copia]:has-text("Cabeça e Pescoço Avançado") [data-copiar]')
        p.wait_for_selector("#prot_selecionadas [data-sel]",state="attached")
        def itens(id_):
            return p.locator("#"+id_+" [data-sel]").evaluate_all("els=>els.map(e=>e.dataset.sel)")
        self.assertEqual(len(itens("prot_selecionadas")),61)
        buscar("#prot_busca_sel","niveis cervicais")
        self.assertEqual(len(itens("prot_selecionadas")),18)
        seletor = 'table:has(#prot_selecionadas) th:nth-child(4)'
        clicar(seletor+" button")
        primeira = itens("prot_selecionadas")
        clicar(seletor+" button")
        self.assertEqual(itens("prot_selecionadas"),primeira[::-1])
        buscar(seletor+" input","_L_ai")
        self.assertEqual(len(itens("prot_selecionadas")),7)
        clicar("#prot_selecionadas_lote")
        buscar(seletor+" input","")
        self.assertEqual(len(itens("prot_selecionadas")),11)
        buscar("table:has(#prot_corpo) th:last-child input","hnlnl")
        self.assertEqual(len(itens("prot_corpo")),7)
        clicar("#prot_corpo_lote")
        self.assertEqual(len(itens("prot_selecionadas")),18)
        buscar("table:has(#prot_corpo) th:last-child input","")
        self.assertEqual(p.locator("#prot_corpo .prot-indisp input[data-sel]:disabled").count(),6)
        self.assertEqual(p.locator('#prot_corpo [data-sel="hepaticos_1_8"]').count(),1)
        clicar('#prot_corpo [data-sel="hepaticos_1_8"]')
        with p.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/config/protocolos")) as resp:
            clicar("#prot_salvar")
        d = resp.value.json()
        self.assertTrue(d.get("ok"),d)
        self.assertEqual(len(set(d["protocolo"]["estruturas"])),69)
        self.assertFalse(erros)

    def test_todos_os_protocolos_tc_e_rm_e_anatomia_toracica(self):
        for mod in ("CT", "MR"):
            self.abrir_serie(mod)
            for grupo, campo in (("prot", "protocolos"), ("p3d", "protocolos_3d")):
                ids = self.page.locator(f'input[data-{grupo}]').evaluate_all(
                    "(itens, attr) => itens.map(x=>x.getAttribute(attr))", "data-" + grupo)
                for cod in ids:
                    with self.subTest(modalidade=mod, protocolo=cod):
                        if self.page.locator(f'input[data-{grupo}="{cod}"]').is_disabled():
                            self.assertIn(cod, {"prostata_pelve", "pelve_ginecologica"})
                            continue
                        self.selecionar(f'input[data-{grupo}="{cod}"]')
                        pedido = self.requests[-1]
                        self.assertEqual(pedido[campo], [cod])
                        self.assertEqual(pedido["oar_fora"], [])
                        previsao = self.api.post("/api/lote/previa_da_entrega", json={"serie":pedido}).json()
                        self.assertEqual(self.chaves(), {x["chave"] for x in previsao["oar"]["estruturas"]})
                        self.assertFalse(self.chaves("data-oar-volta"))
                        if cod in ("torax", "mama"):
                            self.assertIn("heart", self.chaves())
                            self.assertEqual("breast_left" in self.chaves(), cod == "mama")
                            self.assertEqual("liver" in self.chaves(), cod == "mama")
                            self.assertEqual("heart_ventricle_right" in self.chaves(), cod == "mama")
                            self.assertEqual("heart_ventricle_left" in self.chaves(), cod == "mama")
                            self.assertIn("prv_da", self.chaves())
                            self.assertFalse(self.chaves() & {"anus","bag_bowel_oar","urinary_bladder"})
                        if cod == "pelve":
                            self.assertIn("urinary_bladder", self.chaves())
                            self.assertNotIn("heart", self.chaves())

    def test_bigorna_na_entrada_lateral_e_ajuda_no_desktop(self):
        import radai_forge
        import radai_roteiro
        p = self.page
        p.route("**/forge", lambda r: r.fulfill(content_type="text/html", body=radai_forge.pagina()))
        p.route("**/api/forge/abrir", lambda r: r.fulfill(json={"ok": False, "erro": "Teste local"}))
        p.goto('http://suite.test/forge')
        p.locator('.cg-marca svg path').first.wait_for(state="attached")
        self.assertTrue(p.locator('.cg-marca svg').is_visible())
        p.set_viewport_size({"width":1440, "height":900})
        import radai_panel, radai_plugins_ui
        pagina = radai_plugins_ui.config_page(radai_panel.PAGINA_CONFIG)
        p.route("**/config", lambda r: r.fulfill(content_type="text/html", body=pagina.replace("</body>", radai_roteiro.PARA_A_CASCA + "</body>")))
        p.route("**/api/roteiro/estilo.css", lambda r: r.fulfill(path=radai_roteiro.DATA / "roteiro-suite.css"))
        p.route("**/api/roteiro/interface.js", lambda r: r.fulfill(path=radai_roteiro.DATA / "roteiro-suite.js"))
        p.route("**/api/roteiro/telas", lambda r: r.fulfill(json={"/config": ["Configurações", "Dica"]}))
        p.goto('http://suite.test/config')
        avatar = p.locator('#suite-guide-launch')
        pos = avatar.bounding_box()
        for name, value in dict(x=48, y=730.4, width=121.6, height=121.6).items():
            self.assertAlmostEqual(pos[name], value, delta=.1)
        self.assertIn('Como posso ajudar?', avatar.get_attribute("aria-label"))
        avatar.click()
        self.assertIn('COMO POSSO AJUDAR?', p.locator('#suite-page-help').inner_text())
        p.get_by_text('Ocultar ajudante', exact=True).click()
        self.assertTrue(avatar.is_hidden())
        p.reload()
        avatar.wait_for(state='attached')
        self.assertTrue(avatar.is_hidden())
        p.locator('[data-alvo="ps_geral"]').click()
        p.locator('#restaurarAjudante').click()
        self.assertTrue(avatar.is_visible())
        self.assertEqual(p.locator("#ps_geral #arq").count(), 1)
        self.assertEqual(p.locator(".rc-estacao .rc-frase").count(), 0)

    def test_exemplos_de_fabrica_sem_alterar_os_da_estacao(self):
        self.abrir_serie("CT")
        self.assertEqual(self.page.locator(".p4-prot input[data-exemplo]").count(), 3)
        for cod, tamanho in (("mama_direita", 15), ("mama_esquerda", 17), ("neuro_eixo", 38)):
            self.selecionar(f'input[data-exemplo="@suite:exemplo_{cod}"]')
            self.assertEqual(len(self.chaves()), tamanho, self.chaves())
            self.assertIn("prv_da", self.chaves(), "o PRV_DA acompanha o coração em todo protocolo")
            self.assertEqual(self.page.locator("input.p4-exemplo-ck:checked").count(), 1)
            self.assertFalse(self.page.locator("input.p4-pp-ck").is_checked())
            if cod.startswith("mama"):
                self.assertEqual("liver" in self.chaves(), cod == "mama_direita")
                self.assertEqual("spleen" in self.chaves(), cod == "mama_esquerda")
        self.selecionar("input.p4-pp-ck")
        self.assertEqual(self.page.locator("input.p4-exemplo-ck:checked").count(), 0)
        self.assertEqual(self.proprio.read_bytes(), self.antes)
        self.abrir_serie("MR")
        self.assertEqual(self.page.locator("input[data-exemplo]").count(), 0)

    def test_tres_colunas_em_desktop(self):
        self.abrir_serie("CT")
        self.selecionar('input[data-prot="cabeca_pescoco_simples"]')
        for w in (1366, 1500, 1920):
            self.page.set_viewport_size({"width":w, "height":900})
            self.page.evaluate("_larguraDoPainel()")
            self.page.wait_for_function("""() => {
                const cols = Array.from(document.querySelectorAll('.p4-col:not([hidden])'));
                return cols.length === 3 && cols.every(n=>n.offsetTop === cols[0].offsetTop);
            }""", timeout=2500)
            self.assertTrue(self.page.locator(".p4-comparar").is_visible())
            self.assertEqual(len(self.chaves()),49)
            self.assertLessEqual(self.page.locator(".p4").evaluate("el=>el.scrollWidth-el.clientWidth"),2)

    def test_manual_rascunho_proprio_full_e_fila(self):
        self.abrir_serie("CT")
        self.selecionar('input[data-prot="mama"]')
        remover = self.page.locator('[data-oar-x="heart"]')
        with self.page.expect_response(lambda r:r.url.endswith("/previa_da_entrega")):
            remover.evaluate("b => b.click()")
        self.page.locator('[data-oar-volta="heart"]').wait_for()
        self.assertEqual(self.requests[-1]["oar_fora"], ["heart"])
        self.assertFalse(self.chaves("data-oar-volta") & {"bag_bowel_oar", "anus"})
        self.selecionar('input[data-task="breasts"]')
        self.assertTrue(self.page.locator('input.p4-livre-ck').is_checked())
        atual = self.requests[-1]
        self.assertTrue(atual["personalizado_derivado"])
        self.assertEqual(atual["origem_personalizada"]["protocolos"], ["mama"])
        self.assertEqual(atual["tasks"]["breasts"], 0)
        self.assertEqual(atual["oar_fora"], ["heart"])
        self.page.evaluate("""() => {
            el('pasta').value='fantoma'; guardarRascunhoLote();
            LT_RASCUNHO=JSON.parse(sessionStorage.getItem('radai_lote_rascunho_v814'));
            ESCOLHA={}; _ltFim(SERIES, {final:true}, LT_LER,7,'fantoma',{quieto:true});
        }""")
        self.pronto()
        self.assertEqual(self.page.evaluate("payloadDaSerie(SERIES[0])"), atual)
        antes = self.chaves()
        self.assertEqual(self.page.locator('.p4-col:visible').count(), 3)
        self.page.locator('.p4-comparar').click()
        self.assertEqual(self.page.locator('.p4-col:visible').count(), 4)
        self.page.locator('.p4-comparar').click()
        self.assertEqual(self.page.locator('.p4-col:visible').count(), 3)
        self.selecionar('input.p4-full-ck')
        self.assertTrue(self.requests[-1]["anatomia_geral_full"])
        self.assertEqual(self.chaves(), antes)
        self.selecionar('input.p4-full-ck')
        self.assertNotIn("bag_bowel_oar", self.chaves())
        self.selecionar('input.p4-pp-ck')
        self.assertEqual(self.chaves(), {"urinary_bladder"})
        self.assertEqual(self.requests[-1]["protocolo_proprio"], "estacao-antiga")
        with self.page.expect_response(lambda r:r.url.endswith("/api/lote/enfileirar")):
            self.page.evaluate("mandarParaAFila(SERIES)")
        self.assertEqual(self.queued, [self.requests[-1]])
        self.assertEqual(self.proprio.read_bytes(), self.antes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
