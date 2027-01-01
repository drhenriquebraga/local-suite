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
        self.enterContext(patch("radai_neuro_rodar.disponiveis", return_value=frozenset(__import__("radai_neuro_rodar").TAREFAS)))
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

        self.page.goto("http://suite.test/lote", timeout=120000)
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

    def test_segmentacao_cardiaca_completa_leva_a_coronaria(self):
        p = self.page
        self.abrir_serie("CT")
        linha = lambda t: p.locator(f'[data-ln-task="{t}"]')
        self.assertEqual(linha("moose_lv").count(), 0, "a rede cardíaca só aparece dentro da chave")
        caixa = linha("prv_da").locator("input")
        antes = caixa.is_checked()
        self.assertFalse(linha("prv_da").locator("[data-levada]").is_visible())
        self.selecionar('input[data-task="coracao_completo"]')
        pedido, tags = self.requests[-1], p.locator("#p4e_0 .oar-tag").all_inner_texts()
        self.assertEqual(pedido["tasks"]["coracao_completo"], 1)
        self.assertIn("coracao_completo", pedido["tasks_marcadas"])
        self.assertLessEqual({"heart_atrium_left", "pulmonary_artery", "heart_ventricle_right", "aorta"}, self.chaves())
        self.assertNotIn("prv_da", self.chaves(), "a coronária sai sem o X")
        self.assertTrue(any("PRV_DA" in t for t in tags))
        self.assertEqual((caixa.is_checked(), caixa.is_disabled(), linha("prv_da").locator("[data-levada]").is_visible()), (True, True, True))
        self.selecionar('input[data-task="coracao_completo"]')
        self.assertEqual((caixa.is_checked(), caixa.is_disabled(), linha("prv_da").locator("[data-levada]").is_visible()), (antes, False, False))
        self.assertNotIn("pulmonary_artery", self.chaves())

    def test_vertebra_inteira_ou_so_o_corpo(self):
        p = self.page
        self.abrir_serie("CT")
        self.selecionar('input[data-prot="coluna"]')
        partes = p.locator(".p4-vc")
        self.assertFalse(partes.is_visible())
        for codigo in ("T10", "C1"):
            self.selecionar(f'[data-vert="{codigo}"]')
        self.assertEqual(partes.locator("[role=radiogroup]").count(), 1, "C1 não tem corpo à parte")
        self.assertEqual(p.locator('.p4-vc-b[aria-checked="true"]').get_attribute("aria-label"), "Toda a vértebra")
        self.assertEqual(self.requests[-1]["vertebras_alvo"], ["C1", "T10"])
        self.selecionar('[data-corpo="T10:corpo"]')
        self.assertEqual(self.requests[-1]["vertebras_alvo"], ["C1", "T10:corpo"])
        self.assertIn("vertebral_body_T10", self.chaves())
        self.assertNotIn("vertebrae_T10", self.chaves())
        self.assertIn("C1 T10 (corpo)", p.evaluate("resumoDoModo(SERIES[0]).join(' · ')"))

        self.selecionar('[data-vert="T10"]'); self.selecionar('[data-vert="T10"]')
        self.assertEqual(self.requests[-1]["vertebras_alvo"], ["C1", "T10"])
        self.abrir_serie("MR")
        self.selecionar('input[data-prot="coluna_rm"]'); self.selecionar('[data-vert="T10"]')
        self.assertFalse(p.locator(".p4-vc").is_visible(), "na ressonância não há rede que separe o corpo")

    def test_esforco_leve_ou_medio_explica_a_entrega_crua(self):
        p = self.page
        self.abrir_serie("CT")
        regua = p.locator("#perso_0 .effort-miniform .effort-input")
        def por(n):
            regua.evaluate("(x,n)=>{x.value=n;x.dispatchEvent(new Event('change',{bubbles:true}))}", n)
        aviso = p.locator("dialog.effort-raw")
        por(0)
        self.assertIn("comparar modelos", aviso.inner_text())
        aviso.locator("button").click()
        por(1)
        p.wait_for_timeout(900)
        self.assertEqual(aviso.count(), 0, "de Leve para Médio não repete")
        por(2)
        p.wait_for_timeout(900)
        self.assertEqual(aviso.count(), 0)
        por(1)
        aviso.wait_for(state="visible")
        aviso.locator("button").click()

        regua.focus()
        p.keyboard.press("End"); p.keyboard.press("Home"); p.keyboard.press("ArrowRight")
        self.assertEqual(regua.evaluate("x=>x.valueAsNumber"), 1)
        self.assertEqual(aviso.count(), 0, "o aviso não abre no meio das teclas")
        aviso.wait_for(state="visible")
        aviso.locator("button").click()
        self.assertTrue(regua.evaluate("x=>x===document.activeElement"), "o foco volta ao controle")
        p.keyboard.press("End"); p.keyboard.press("Home"); p.keyboard.press("End")
        p.wait_for_timeout(900)
        self.assertEqual(aviso.count(), 0, "só passar por Leve não abre o aviso")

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
        import radai_axila, radai_musculos_ombro
        da_mama = 0 if radai_musculos_ombro.disponivel()[0] else len(radai_axila.chaves())
        self.assertEqual(p.locator("#prot_corpo .prot-indisp input[data-sel]:disabled").count(),23 + da_mama)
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
                            self.assertIn(cod, {"pelve_ginecologica", "reto_pelve"})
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
                            self.assertEqual("heart_ventricle_left" in self.chaves(), cod == "mama")
                            self.assertNotIn("heart_ventricle_right", self.chaves())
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
        p.route("**/api/roteiro/telas?*", lambda r: r.fulfill(json={"/config": ["Configurações", "Dica"]}))
        p.goto('http://suite.test/config')
        avatar = p.locator('#suite-guide-launch')
        pos = avatar.bounding_box()
        for name, value in dict(x=48, y=740.56, width=109.44, height=109.44).items():
            self.assertAlmostEqual(pos[name], value, delta=.1)
        self.assertIn('Como posso ajudar?', avatar.get_attribute("aria-label"))
        avatar.click()
        self.assertIn('COMO POSSO AJUDAR?', p.locator('#suite-page-help').inner_text())
        p.get_by_role('button', name='Ocultar Escudeiro').click()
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
                         ["Personalizado", "Pelve da clínica", "Tórax da clínica", "Mama Direita", "Mama Esquerda",
                          "Mama Direita com drenagens", "Mama Esquerda com drenagens", "Neuro-Eixo"])
        self.assertEqual(lista.locator("optgroup").get_attribute("label"), "Da estação")
        for cod, tamanho in (("mama_direita", 15), ("mama_esquerda", 16), ("neuro_eixo", 40)):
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

    def nas_vertebras(self):
        return {k for k in self.chaves() if k == "sacrum" or k.startswith("vertebra") and k != "vertebrae_body"}

    def test_cada_vertebra_numa_linha_so(self):
        p = self.page
        p.set_viewport_size({"width": 1366, "height": 768})
        self.abrir_serie("CT")
        self.selecionar('input[data-prot="coluna"]')
        for v in ("T10", "T11", "L1"):
            self.selecionar('[data-vert="%s"]' % v)
        for proprio in (False, True):
            if proprio:
                self.selecionar('input[data-task="cranio_ct"]')
            linhas = p.locator(".p4-vc [role=radiogroup]").evaluate_all(
                "xs => xs.map(x => ({alto: x.offsetHeight, topos: (m => Math.max(...m) - Math.min(...m))([...x.children].map(b => b.getBoundingClientRect().top + b.offsetHeight / 2)),"
                " fora: x.scrollWidth - x.clientWidth}))")
            self.assertEqual(len(linhas), 3)
            for linha in linhas:
                self.assertLessEqual(linha["alto"], 32)
                self.assertLess(linha["topos"], 2)
                self.assertEqual(linha["fora"], 0)
            titulos = p.locator(".p4-vc-t span")
            self.assertEqual(titulos.all_inner_texts(), ["Toda a vértebra", "Somente o corpo"])
            self.assertTrue(titulos.evaluate_all("xs => xs.every(x => x.scrollWidth <= x.clientWidth)"))

        p.locator('[data-corpo="L1"]').focus()
        with p.expect_response(lambda r: r.url.endswith("/previa_da_entrega")):
            p.keyboard.press("ArrowRight")
        self.pronto()
        self.assertEqual(p.evaluate("document.activeElement.dataset.corpo"), "L1:corpo")
        self.assertEqual(self.requests[-1]["vertebras_alvo"], ["T10", "T11", "L1:corpo"])

    def test_duas_series_com_escolhas_diferentes(self):
        p = self.page
        p.evaluate("""() => {
            SERIES = [1, 2].map(n => ({modalidade:'CT', pasta:'fantoma' + n, uid:'1.2.3.' + n, cortes:100}));
            const [a, b] = SERIES.map(s => { const e = escolhaDe(s); e.modo = 'perso'; ligarProtocolo(s, e, 'coluna', true); return e });
            a.vertebras = {T10:true}; b.vertebras = {L1:true}; b.corpos = {L1:true};
            chaveDaTask(SERIES[0], a, 'cranio_ct', true);
            ligarAchados(SERIES[1], b, true); chaveDaTask(SERIES[1], b, 'lung_nodules', true) }""")
        a, b = p.evaluate("SERIES.map(payloadDaSerie)")
        self.assertEqual((a["vertebras_alvo"], a["vertebras_so_marcadas"], "so_achados" in a), (["T10"], True, False))
        self.assertEqual((b["so_achados"], b["tasks_marcadas"], "vertebras_alvo" in b), (True, ["lung_nodules"], False))
        p.evaluate("ligarAchados(SERIES[1], escolhaDe(SERIES[1]), false)")
        a2, b = p.evaluate("SERIES.map(payloadDaSerie)")
        self.assertEqual(a2, a)
        self.assertEqual((b["protocolos"], b["vertebras_alvo"], "so_achados" in b), (["coluna"], ["L1:corpo"], False))

    def test_vertebras_continuam_no_protocolo_proprio(self):
        p = self.page
        self.abrir_serie("CT")
        caixa = p.locator(".p4-vert")
        lugar = lambda: caixa.evaluate("x => x.previousElementSibling.className")
        self.selecionar('input[data-prot="coluna"]')
        self.assertEqual(lugar(), "p4-ln")
        for v in ("T10", "L1"):
            self.selecionar('[data-vert="%s"]' % v)
        self.selecionar('[data-corpo="L1:corpo"]')
        self.assertNotIn("vertebras_so_marcadas", self.requests[-1])
        self.assertEqual(len(self.nas_vertebras()), 25)

        self.selecionar('input[data-task="cranio_ct"]')
        self.assertFalse(p.locator('input[data-prot="coluna"]').is_checked())
        self.assertTrue(caixa.is_visible())
        self.assertEqual(lugar(), "p4-pp")
        self.assertEqual(caixa.locator('.p4-vt[aria-pressed="true"]').all_inner_texts(), ["T10", "L1"])
        pedido = self.requests[-1]
        self.assertEqual((pedido["vertebras_alvo"], pedido["vertebras_so_marcadas"]), (["T10", "L1:corpo"], True))
        self.assertEqual(self.nas_vertebras(), {"vertebrae_T10", "vertebral_body_L1"})
        self.assertTrue({"spinal_cord", "brain", "brain_brainstem"} <= self.chaves())
        self.assertIn("Só as marcadas", caixa.locator(".p4-vert-n").inner_text())

        self.selecionar('[data-vert="T9"]')
        self.selecionar('[data-corpo="L1"]')
        self.assertEqual(self.nas_vertebras(), {"vertebrae_T9", "vertebrae_T10", "vertebrae_L1"})
        for v in ("T9", "T10", "L1"):
            self.selecionar('[data-vert="%s"]' % v)
        self.assertNotIn("vertebras_so_marcadas", self.requests[-1])
        self.assertEqual(len(self.nas_vertebras()), 25)
        self.selecionar('[data-vert="T9"]')
        with p.expect_response(lambda r: r.url.endswith("/api/lote/enfileirar")):
            p.evaluate("mandarParaAFila(SERIES)")
        self.assertEqual((self.queued[-1]["vertebras_alvo"], self.queued[-1]["vertebras_so_marcadas"]), (["T9"], True))

    def test_vertebras_de_quem_monta_do_zero(self):
        p = self.page
        for modalidade, task in (("CT", "vertebrae_body"), ("MR", "vertebrae_mr")):
            with self.subTest(modalidade):
                self.abrir_serie(modalidade)
                caixa = p.locator(".p4-vert")
                self.selecionar("input.p4-pp-ck")
                self.assertFalse(caixa.is_visible())
                self.selecionar('input[data-task="%s"]' % task)
                self.assertTrue(caixa.is_visible())
                todas = self.chaves()
                self.assertNotIn("vertebras_alvo", self.requests[-1])
                self.assertIn("Todas as vértebras saem", caixa.locator(".p4-vert-n").inner_text())
                self.selecionar('[data-vert="L4"]')
                self.assertEqual(self.nas_vertebras(), {"vertebrae_L4"})
                self.assertNotIn("vertebrae_body", self.chaves())
                self.assertEqual(p.locator("[data-corpo]").count(), 2 if modalidade == "CT" else 0)

                self.selecionar('input[data-task="%s"]' % task)
                self.assertFalse(caixa.is_visible())
                self.assertNotIn("vertebras_alvo", self.requests[-1])
                self.selecionar('input[data-task="%s"]' % task)
                self.selecionar('[data-vert="L4"]')
                self.assertEqual(self.chaves(), todas)

    def test_protocolo_guardado_abre_com_as_vertebras_dele(self):
        p = self.page
        self.proprio.write_text(json.dumps({"protocolos": [{
            "id": "minha-coluna", "nome": "Coluna da clínica", "modalidade": "CT",
            "estruturas": ["SpinalCord_ai", "Vertebrae_T9_ai", "Vertebrae_T10_ai"], "merges": []}]}), encoding="utf-8")
        p.reload()
        p.wait_for_function("typeof OPC !== 'undefined' && OPC.CT && OPC.MR")
        self.abrir_serie("CT")
        self.escolher("minha-coluna")
        caixa = p.locator(".p4-vert")
        ligadas = lambda: caixa.locator('.p4-vt[aria-pressed="true"]').all_inner_texts()
        self.assertTrue(caixa.is_visible())
        self.assertEqual(ligadas(), ["T9", "T10"])
        self.assertNotIn("vertebras_alvo", self.requests[-1], "sem mexer, o pedido é o de sempre")
        self.assertEqual(self.chaves(), {"spinal_cord", "vertebrae_T9", "vertebrae_T10"})
        self.selecionar('[data-vert="L1"]')
        self.assertEqual(ligadas(), ["T9", "T10", "L1"])
        self.assertEqual((self.requests[-1]["vertebras_alvo"], self.requests[-1]["vertebras_so_marcadas"]), (["T9", "T10", "L1"], True))
        self.assertEqual(self.requests[-1]["protocolo_proprio"], "minha-coluna")
        self.assertEqual(self.chaves(), {"spinal_cord", "vertebrae_T9", "vertebrae_T10", "vertebrae_L1"})

        self.selecionar('input[data-task="cranio_ct"]')
        self.assertEqual(ligadas(), ["T9", "T10", "L1"])
        self.assertEqual(self.nas_vertebras(), {"vertebrae_T9", "vertebrae_T10", "vertebrae_L1"})
        for v in ("T9", "T10", "L1"):
            self.selecionar('[data-vert="%s"]' % v)
        self.assertEqual(self.nas_vertebras(), {"vertebrae_T9", "vertebrae_T10"})
        self.assertIn("foi guardado", caixa.locator(".p4-vert-n").inner_text())

    def estado(self):
        return self.page.evaluate("() => { const e = JSON.parse(JSON.stringify(escolhaDe(SERIES[0]))); return e }")

    def ligadas(self):
        return self.page.locator("#perso_0 input:checked").evaluate_all(
            "xs => xs.map(x => [x.className, x.dataset.task || x.dataset.prot || x.dataset.p3d || x.dataset.comp || ''].join(' '))")

    def test_protocolos_de_achados_liga_e_devolve_o_que_havia(self):
        p = self.page
        self.assertEqual(p.locator(".p4-ac-ck").count(), 0)
        achados = "input.p4-ac-ck"
        casos = {
            "coluna com vértebras": lambda: (self.selecionar('input[data-prot="coluna"]'), self.selecionar('[data-vert="L1"]')),
            "protocolo próprio": lambda: self.selecionar('input[data-task="cranio_ct"]'),
            "guardado": lambda: self.escolher("com-nodulo"),
            "3D": lambda: self.selecionar('input[data-p3d="anatomia_toracica"]'),
        }
        self.abrir_serie("CT")
        for nome, preparar in casos.items():
            with self.subTest(nome):
                preparar()
                self.selecionar("input.p4-full-ck")
                antes, ligadas, payload = self.estado(), self.ligadas(), p.evaluate("payloadDaSerie(SERIES[0])")
                p.locator(achados).focus()
                self.selecionar(achados)
                self.assertTrue(p.evaluate("document.activeElement.classList.contains('p4-ac-ck')"), "o foco fica na chave")
                self.assertEqual(p.locator("#perso_0 .p4-col").first.locator("input:checked").evaluate_all(
                    "xs => xs.map(x => x.classList.contains('p4-ac-ck'))"), [True], "as outras chaves da coluna desligam")
                vistas = p.locator("#perso_0 .p4-tasks [data-ln-task]:visible").evaluate_all("xs => xs.map(x => x.dataset.lnTask)")
                self.assertTrue({"lung_nodules", "liver_lesions", "hnlnl"} <= set(vistas), vistas)
                self.assertTrue(set(vistas) <= set(p.evaluate("OPC.CT.tasks.filter(_ehAchado).map(t => t.task)")), vistas)
                self.assertEqual(p.locator("#perso_0 .p4-tasks .p4-grupo:visible").all_inner_texts(), ["ACHADOS DE VOLUMES DE INTERESSE"])
                for some in (".p4-comparar", ".p4-full-ck", ".p4-vert", ".p4-comp"):
                    self.assertFalse(p.locator("#perso_0 " + some).first.is_visible(), some)
                self.assertEqual(self.chaves(), set())
                self.selecionar(achados)
                self.assertEqual((self.estado(), self.ligadas()), (antes, ligadas))
                self.assertEqual(p.evaluate("payloadDaSerie(SERIES[0])"), payload)
                self.selecionar("input.p4-full-ck")

    def test_protocolos_de_achados_so_leva_o_marcado(self):
        p = self.page
        self.abrir_serie("CT")
        self.selecionar('input[data-prot="torax"]')
        self.selecionar("input.p4-ac-ck")
        enviar = "() => { document.querySelector('#cartmsg').textContent = ''; rodar(); return document.querySelector('#cartmsg').innerText }"
        self.assertEqual(p.evaluate(enviar), "Marque pelo menos uma tarefa em Achados de volumes de interesse.")
        self.assertEqual(self.queued, [])
        self.selecionar('input[data-task="lung_nodules"]')
        self.assertEqual(p.locator("#cartmsg").inner_text(), "")
        self.assertEqual(self.chaves(), {"lung_nodules"})
        pedido = self.requests[-1]
        self.assertEqual((pedido["so_achados"], pedido["protocolos"], pedido["tasks_marcadas"]), (True, [], ["lung_nodules"]))
        self.assertNotIn("personalizado_derivado", pedido)
        self.assertEqual(p.locator("#p4n_0").inner_text().split("/")[0].strip().split()[0], "1")
        self.selecionar('input[data-task="liver_lesions"]')
        self.assertEqual(self.chaves(), {"lung_nodules", "liver_lesions"})
        self.selecionar('input[data-task="liver_lesions"]')

        self.selecionar('input[data-prot="coluna"]')
        self.assertFalse(p.locator("input.p4-ac-ck").is_checked())
        self.assertEqual(self.requests[-1]["protocolos"], ["coluna"])
        self.assertNotIn("so_achados", self.requests[-1])
        self.assertIn("spinal_cord", self.chaves())
        self.selecionar("input.p4-ac-ck")
        self.selecionar('input[data-task="lung_nodules"]')
        with p.expect_response(lambda r: r.url.endswith("/api/lote/enfileirar")):
            p.evaluate("mandarParaAFila(SERIES)")
        self.assertTrue(self.queued[-1]["so_achados"])

    def test_a_lista_dos_achados_fica_ao_lado_da_chave(self):
        p = self.page
        p.set_viewport_size({"width": 1366, "height": 768})
        self.abrir_serie("CT")
        chave = p.locator("input.p4-ac-ck")
        for bloco in ("end", "center", "start"):
            chave.evaluate("(x, b) => x.closest('.p4-ln').scrollIntoView({block:b})", bloco)
            self.selecionar("input.p4-ac-ck")
            caixas = p.locator("#perso_0 .p4-tasks [data-ln-task]:visible").evaluate_all(
                "xs => xs.map(x => x.getBoundingClientRect()).map(r => [r.top, r.bottom])")
            self.assertGreaterEqual(len(caixas), 7)

            topo = p.locator("#perso_0 .p4-tasks").evaluate("x => parseFloat(getComputedStyle(x).scrollMarginTop)")
            self.assertGreaterEqual(topo, 195)
            alto, fim = chave.evaluate("x => {const r = x.closest('.p4-ln').getBoundingClientRect(); return [r.top, r.bottom]}")
            self.assertTrue(caixas[0][0] >= 195 and caixas[-1][0] < 768, (bloco, caixas))
            self.assertTrue(caixas[0][0] <= alto and fim <= 768 and alto <= caixas[-1][1], (bloco, alto, fim, caixas))
            self.selecionar("input.p4-ac-ck")

    def test_achados_em_rm(self):
        self.abrir_serie("MR")
        self.selecionar("input.p4-ac-ck")
        self.selecionar('input[data-task="liver_lesions_mr"]')
        self.assertEqual(self.requests[-1]["tasks_marcadas"], ["liver_lesions_mr"])
        self.assertEqual(self.chaves(), {"liver_lesions"})

    def test_o_endereco_antigo_do_nodulo_abre_os_achados(self):
        p = self.page
        p.goto("http://suite.test/lote?achados=lung_nodules")
        p.wait_for_function("typeof OPC !== 'undefined' && OPC.CT && OPC.MR")
        self.assertIn("Protocolos de achados", p.locator("body").inner_text())
        p.evaluate("""() => { const s = {modalidade:'CT', pasta:'fantoma', uid:'1.2.3.1', cortes:100};
            SERIES=[s]; porNoCarrinho(s,true); sincronizarIncl(); pintarTabela(); psAbrir('cx2',true) }""")
        p.wait_for_function("document.activeElement.dataset.task === 'lung_nodules'")
        self.assertTrue(p.locator("input.p4-ac-ck").is_checked())
        self.assertFalse(p.locator('input[data-task="lung_nodules"]').is_checked(), "a tarefa aparece, e quem marca é a pessoa")

        self.selecionar("input.p4-ac-ck")
        p.evaluate("pintarTabela()")
        self.assertFalse(p.locator("input.p4-ac-ck").is_checked())


if __name__ == "__main__":
    unittest.main(verbosity=2)
