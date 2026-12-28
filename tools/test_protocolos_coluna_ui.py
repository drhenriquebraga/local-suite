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
            "id": "estacao-antiga", "nome": "Pelve da clínica", "modalidade": "CT",
            "estruturas": ["urinary_bladder"], "merges": []}, {
            "id": "com-nodulo", "nome": "Tórax da clínica", "modalidade": "CT",
            "estruturas": ["Heart_ai", "lung_nodules_ai", "LungArteries_ai", "LungVeins_ai"], "merges": []}]}),
            encoding="utf-8")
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

    def escolher(self, ident):
        with self.page.expect_response(lambda r: r.url.endswith("/previa_da_entrega")):
            self.page.locator("select.p4-pp-sel").select_option(ident)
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
        self.assertEqual(len(itens("prot_selecionadas")),65)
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
        self.assertEqual(p.locator("#prot_corpo .prot-indisp input[data-sel]:disabled").count(),19)
        self.assertEqual(p.locator('#prot_corpo [data-sel="hepaticos_1_8"]').count(),1)
        clicar('#prot_corpo [data-sel="hepaticos_1_8"]')
        with p.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/config/protocolos")) as resp:
            clicar("#prot_salvar")
        d = resp.value.json()
        self.assertTrue(d.get("ok"),d)
        self.assertEqual(len(set(d["protocolo"]["estruturas"])),73)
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
                            self.assertIn(cod, {"prostata_pelve", "pelve_ginecologica", "reto_pelve", "loja_prostatica"})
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

    def test_uma_chave_e_os_prontos_na_lista_da_estacao(self):
        p = self.page
        self.abrir_serie("CT")
        chave, lista = p.locator("input.p4-pp-ck"), p.locator("select.p4-pp-sel")
        self.assertEqual(chave.count(), 1)
        self.assertFalse(chave.is_checked())
        self.assertEqual(lista.locator("option").all_inner_texts(),
                         ["Personalizado", "Pelve da clínica", "Tórax da clínica", "Mama Direita", "Mama Esquerda", "Neuro-Eixo"])
        self.assertEqual(lista.locator("optgroup").get_attribute("label"), "Da estação")
        for cod, tamanho in (("mama_direita", 15), ("mama_esquerda", 17), ("neuro_eixo", 40)):
            self.escolher("exemplo_" + cod)
            self.assertTrue(chave.is_checked(), "escolher na lista liga a chave")
            self.assertEqual(self.requests[-1]["protocolo_proprio"], "exemplo_" + cod)
            self.assertEqual(len(self.chaves()), tamanho, self.chaves())
            self.assertIn("prv_da", self.chaves(), "o PRV_DA acompanha o coração em todo protocolo")
            if cod.startswith("mama"):
                self.assertEqual("liver" in self.chaves(), cod == "mama_direita")
                self.assertEqual("spleen" in self.chaves(), cod == "mama_esquerda")
        antes = self.chaves()
        self.escolher("")
        self.assertTrue(chave.is_checked())
        self.assertEqual(self.requests[-1]["origem_personalizada"]["protocolo_proprio"], "exemplo_neuro_eixo")
        self.assertEqual(self.chaves(), antes, "Personalizado parte do que estava ligado")
        self.selecionar("input.p4-pp-ck")
        self.assertFalse(chave.is_checked())
        self.assertNotIn("personalizado_derivado", self.requests[-1])
        self.selecionar('input[data-prot="mama"]')
        self.assertFalse(chave.is_checked())
        self.escolher("exemplo_mama_direita")
        self.assertFalse(p.locator('input[data-prot="mama"]').is_checked())
        self.assertEqual(self.proprio.read_bytes(), self.antes, "escolher não grava nada na estação")
        self.abrir_serie("MR")
        self.assertEqual(lista.locator("option").all_inner_texts(), ["Personalizado"])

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
            self.assertEqual(len(self.chaves()),53)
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
        self.assertTrue(self.page.locator('input.p4-pp-ck').is_checked())
        self.assertEqual(self.page.locator('select.p4-pp-sel').input_value(), "")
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
        self.escolher("estacao-antiga")
        self.assertEqual(self.chaves(), {"urinary_bladder"})
        self.assertEqual(self.requests[-1]["protocolo_proprio"], "estacao-antiga")
        with self.page.expect_response(lambda r:r.url.endswith("/api/lote/enfileirar")):
            self.page.evaluate("mandarParaAFila(SERIES)")
        self.assertEqual(self.queued, [self.requests[-1]])
        self.assertEqual(self.proprio.read_bytes(), self.antes)

    def test_so_o_sbrt_traz_os_vasos_com_o_nodulo(self):
        nod, vas = ('input[data-task="%s"]' % t for t in ("lung_nodules", "lung_vessels"))
        estado = lambda: (*(self.page.locator(x).is_checked() for x in (nod, vas)),
                          self.chaves() & {"lung_nodules", "lung_arteries", "lung_veins", "lung_airways"})
        recorte = {"lung_nodules", "lung_arteries", "lung_veins"}
        self.abrir_serie("CT")
        self.selecionar('input[data-prot="mama"]')
        self.assertEqual(estado(), (False, False, set()))
        self.selecionar(nod)
        self.assertEqual(estado(), (True, False, {"lung_nodules"}), "marcar o nódulo não marca os vasos")
        self.selecionar(vas)
        self.assertEqual(estado(), (True, True, recorte | {"lung_airways"}), "os vasos saem quando a pessoa os marca")
        self.selecionar('input[data-prot="torax"]')
        self.assertEqual(estado(), (True, False, {"lung_nodules"}), "o Tórax traz só a busca")
        self.selecionar('input.p4-full-ck')
        self.assertEqual(estado()[:2], (True, True), "o FULL leva a árvore inteira")
        self.assertEqual(self.requests[-1]["tasks"]["lung_vessels"], 1)
        self.selecionar('input[data-task="breasts"]')
        self.assertEqual(estado()[:2], (True, True))
        self.selecionar('input.p4-full-ck')
        self.assertEqual(estado(), (True, False, {"lung_nodules"}), "sem o FULL, os vasos saem de novo")
        self.selecionar('input[data-prot="sbrt_pulmao"]')
        self.assertEqual(estado(), (True, True, recorte), "o SBRT de tórax já nasce com a busca e o recorte")
        self.selecionar(nod)
        self.assertEqual(estado(), (False, False, set()), "sem nódulo não há onde centrar o cubo")
        self.selecionar(nod)
        self.assertEqual(estado(), (True, True, recorte))
        self.selecionar(vas)
        self.assertEqual(estado(), (True, False, {"lung_nodules"}))
        self.selecionar(vas)
        self.selecionar(nod)
        self.assertEqual(estado()[:2], (False, True), "os vasos marcados à mão ficam")
        self.assertEqual(self.requests[-1]["tasks"]["lung_vessels"], 1)
        with self.page.expect_response(lambda r: r.url.endswith("/api/lote/enfileirar")):
            self.page.evaluate("mandarParaAFila(SERIES)")
        self.assertEqual(self.queued, [self.requests[-1]])

    def test_tirar_o_nodulo_da_entrega_para_a_busca(self):
        nod, vas = (self.page.locator('input[data-task="%s"]' % t) for t in ("lung_nodules", "lung_vessels"))
        recorte = {"lung_nodules", "lung_arteries", "lung_veins"}
        entrega = lambda: self.chaves() & recorte

        def trocar(atributo, chave="lung_nodules"):
            with self.page.expect_response(lambda r: r.url.endswith("/previa_da_entrega")):
                self.page.locator('[%s="%s"]' % (atributo, chave)).evaluate("b => b.click()")
            self.page.wait_for_function("document.querySelector('#p4e_0').getAttribute('aria-busy') === 'false'"
                                        " && !document.querySelector('#p4e_0').classList.contains('carregando')")

        self.abrir_serie("CT")
        for escolher in (lambda: self.selecionar('input[data-prot="sbrt_pulmao"]'), lambda: self.escolher("com-nodulo")):
            escolher()
            self.assertEqual((nod.is_checked(), vas.is_checked(), entrega()), (True, True, recorte))
            trocar("data-oar-x")
            self.assertEqual(self.requests[-1]["oar_fora"], ["lung_nodules"])
            self.assertEqual((nod.is_checked(), vas.is_checked(), entrega()), (False, False, set()))
            self.assertEqual(self.chaves("data-oar-volta") & recorte, {"lung_nodules"})
            self.assertFalse(self.page.locator('[data-ln-task="lung_nodules"] .p4-trava').is_visible())
            trocar("data-oar-volta")
            self.assertEqual((nod.is_checked(), vas.is_checked(), entrega()), (True, True, recorte))

            trocar("data-oar-x", "lung_arteries")
            self.assertTrue(vas.is_checked())
            trocar("data-oar-x", "lung_veins")
            self.assertEqual((nod.is_checked(), vas.is_checked(), entrega()), (True, False, {"lung_nodules"}))
            self.assertEqual(self.chaves("data-oar-volta") & recorte, {"lung_arteries", "lung_veins"})
            trocar("data-oar-volta", "lung_veins")
            self.assertEqual((vas.is_checked(), entrega()), (True, {"lung_nodules", "lung_veins"}))
            trocar("data-oar-volta", "lung_arteries")
        self.assertTrue(self.page.locator('[data-ln-task="lung_nodules"] .p4-trava').is_visible())

        self.selecionar('input[data-prot="torax"]')
        trocar("data-oar-x")
        self.selecionar('input[data-task="lung_nodules"]')
        self.assertEqual((nod.is_checked(), vas.is_checked(), entrega()), (True, False, {"lung_nodules"}))
        self.assertFalse(self.requests[-1]["oar_fora"])
        self.selecionar('input[data-prot="sbrt_pulmao"]')
        trocar("data-oar-x", "lung_arteries")
        trocar("data-oar-x", "lung_veins")
        self.selecionar('input[data-task="lung_vessels"]')
        self.assertTrue(vas.is_checked())
        self.assertEqual(entrega(), recorte)
        self.assertFalse(self.requests[-1]["oar_fora"])

    def test_no_full_o_protocolo_proprio_com_nodulo_leva_a_arvore(self):
        self.proprio.write_text(self.antes.decode("utf-8").replace(', "LungArteries_ai", "LungVeins_ai"', ""), encoding="utf-8")
        self.page.goto("http://suite.test/lote")
        self.page.wait_for_function("typeof OPC !== 'undefined' && OPC.CT && OPC.MR")
        vas = self.page.locator('input[data-task="lung_vessels"]')
        self.abrir_serie("CT")
        self.escolher("com-nodulo")
        self.assertFalse(vas.is_checked())
        self.selecionar('input.p4-full-ck')
        self.assertTrue(vas.is_checked())
        self.assertEqual(self.requests[-1]["tasks"]["lung_vessels"], 1)
        self.selecionar('input.p4-full-ck')
        self.assertFalse(vas.is_checked())

    def test_vertebras_alvo_escolhidas_na_tela(self):
        p = self.page
        self.abrir_serie("CT")
        self.assertEqual(p.locator('input[data-prot="metastases_vertebrais"]').count(), 0)
        self.assertFalse(p.locator(".p4-vert").is_visible())
        self.selecionar('input[data-prot="coluna"]')
        caixa = p.locator(".p4-vert")
        self.assertTrue(caixa.is_visible())
        self.assertEqual(caixa.locator(".p4-vt").count(), 25)
        self.assertNotIn("vertebras_alvo", self.requests[-1])
        nota = caixa.locator(".p4-vert-n").inner_text()
        for v in ("T10", "L1", "T11"):
            self.selecionar('[data-vert="%s"]' % v)
        self.assertEqual(self.requests[-1]["vertebras_alvo"], ["T10", "T11", "L1"])
        self.assertTrue({"vertebrae_T10", "vertebrae_T9", "vertebrae_L1"} <= self.chaves())
        self.assertNotIn("vertebrae_thoracic", self.chaves())
        nomes = [n for n in p.locator("#p4e_0 .oar-nome").all_inner_texts() if n.startswith("Vertebrae_T")]
        self.assertEqual(nomes, ["Vertebrae_T%d_ai" % i for i in range(1, 13)])
        self.assertNotEqual(caixa.locator(".p4-vert-n").inner_text(), nota)
        cores = [caixa.locator('[data-vert="%s"]' % v).evaluate("b=>b.style.background") for v in ("T10", "T11", "L1", "L2")]
        self.assertEqual(len(set(cores)), 4)
        self.assertEqual(cores[3], "")
        self.assertIn("T10 T11 L1", p.evaluate("resumoDoModo(SERIES[0])").__str__())

        caixa.locator('[data-vert="T11"]').focus()
        p.keyboard.press("ArrowRight")
        self.assertEqual(p.evaluate("document.activeElement.dataset.vert"), "T12")
        self.assertEqual(caixa.locator('.p4-vt[tabindex="0"]').count(), 1)
        with p.expect_response(lambda r: r.url.endswith("/previa_da_entrega")):
            p.keyboard.press("Space")
        self.pronto()
        self.assertEqual(self.requests[-1]["vertebras_alvo"], ["T10", "T11", "T12", "L1"])
        antes = self.requests[-1]
        p.evaluate("""() => {
            el('pasta').value='fantoma'; guardarRascunhoLote();
            LT_RASCUNHO=JSON.parse(sessionStorage.getItem('radai_lote_rascunho_v814'));
            ESCOLHA={}; _ltFim(SERIES, {final:true}, LT_LER,7,'fantoma',{quieto:true});
        }""")
        self.pronto()
        self.assertEqual(p.evaluate("payloadDaSerie(SERIES[0])"), antes)

        self.selecionar('input[data-task="liver_segments"]')
        self.assertTrue(p.locator("input.p4-pp-ck").is_checked())
        self.assertEqual(self.requests[-1]["vertebras_alvo"], ["T10", "T11", "T12", "L1"])
        with p.expect_response(lambda r: r.url.endswith("/api/lote/enfileirar")):
            p.evaluate("mandarParaAFila(SERIES)")
        self.assertEqual(self.queued[-1]["vertebras_alvo"], ["T10", "T11", "T12", "L1"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
