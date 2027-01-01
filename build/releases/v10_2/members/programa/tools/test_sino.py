"""O aviso de versão na tela inicial e a lista do sininho, no painel de verdade."""
import datetime
import os
import re
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
from test_editor_cursor_ia_browser import _chromium
from test_version import _Servidor
import test_pulmao_sem_plugin

LINGUAS = ("pt-BR", "en", "es", "de", "fr", "it", "pl", "ja", "zh-CN", "ar", "ko", "bn")
PAR = {"tipo": "par", "nomes": ["Kidney_L_ai", "Kidney_R_ai"], "mm": 52.0}
CAIXA = "e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]}"
FOCO = "document.activeElement.id||document.activeElement.textContent"
LISTA = '.ui-morfo[role=dialog][aria-label="Avisos"]'
AVISO = "#rv-aviso.vis"


@unittest.skipUnless(_chromium(), "Chromium do Playwright ausente")
class Tela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import uvicorn
        from playwright.sync_api import sync_playwright
        cls.versoes = _Servidor({"tag_name": "v99.0", "body": "- First change.\n- Second change."})
        cls.addClassCleanup(cls.versoes.fechar)
        cls.enterClassContext(patch.dict(os.environ, {"RADAI_URL_VERSOES": cls.versoes.url_pagina, "RADAI_NOTIFICACAO": "0"}))
        cls.Painel = Painel = test_pulmao_sem_plugin.PainelComPastaAntiga
        Painel.setUpClass()
        cls.addClassCleanup(Painel.doClassCleanups)
        global F, M, Q, V
        import radai_models as M
        import radai_queue as Q
        import radai_queue_state as F
        import radai_version as V
        servidor = uvicorn.Server(uvicorn.Config(Painel.vigia.app, host="127.0.0.1", port=0, log_level="error", lifespan="off"))
        fio = threading.Thread(target=servidor.run, daemon=True)
        fio.start()
        while not servidor.started:
            time.sleep(.05)
        cls.addClassCleanup(fio.join, 10)
        cls.addClassCleanup(setattr, servidor, "should_exit", True)
        cls.url = "http://127.0.0.1:%d" % servidor.servers[0].sockets[0].getsockname()[1]
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.nav = pw.chromium.launch(executable_path=_chromium(), headless=True)
        cls.addClassCleanup(cls.nav.close)

    @classmethod
    def enterClassContext(cls, contexto):
        cls.addClassCleanup(contexto.__exit__, None, None, None)
        return contexto.__enter__()

    def setUp(self):
        with F._TRAVA:
            del F._CARDS[:]
        self.permitir(True)
        self.sem_resposta()
        del self.versoes.pedidos[:]
        self.pesos()
        self.registro("")
        self.contexto, self.erros = None, []
        self.addCleanup(lambda: self.assertEqual(self.erros, []))

    def pesos(self, *faltam):
        real = M.estado_do_modelo
        p = patch.object(M, "estado_do_modelo", side_effect=lambda m, *a, **k: dict(real(m, *a, **k), instalado=m not in faltam))
        p.start()
        self.addCleanup(p.stop)

    def registro(self, situacao):
        import radai_registro
        p = patch.object(radai_registro, "pendente", return_value=situacao)
        p.start()
        self.addCleanup(p.stop)

    def permitir(self, sim):
        p = patch.object(V, "envio_externo_permitido", return_value=sim)
        p.start()
        self.addCleanup(p.stop)

    def sem_resposta(self, **valores):
        V._CONSULTA.clear()
        V._CONSULTA.update({"estado": "nunca", "versao": "", "quando": None, "erro": "", "url": ""}, **valores)

    def fila(self, *itens):
        agora = time.time()
        for n, (rotulo, estado, extra) in enumerate(itens):
            uid = "1.2.840.99.%d" % n
            F.enfileirar([{"uid": uid, "rotulo": rotulo, "pasta": str(self.Painel.raiz)}], origem=Q.RODAR_AGORA)
            if estado:
                with patch.object(F, "_agora", return_value=agora - 60 * (len(itens) - n)):
                    F.marcar(uid, estado, **extra)

    def do_paciente(self, uid, desc, modalidade="CT", pasta=None):
        F.acrescentar_series([{"uid": uid, "pasta": pasta or str(self.Painel.raiz), "nome": "DEMONSTRACAO^MARIA", "pid": "0001234",
                               "desc": desc, "modalidade": modalidade, "cortes": 24}])

    def variada(self):
        self.fila(("TC de tórax · 120 cortes", Q.PRONTO, {}),
                  ("RM de pelve · 40 cortes", Q.FALHOU, {"mensagem": "O motor parou no meio."}),
                  ("TC de abdome · 210 cortes", Q.PRONTO, {"lados": [PAR]}),
                  ("TC de pelve · 180 cortes", Q.PARCIAL, {"faltou": ["Sigmoid_ai"]}),
                  ("TC de crânio · 200 cortes", Q.PRONTO, {}),
                  ("TC de mama · 150 cortes", None, {}))

    def abrir(self, rota="/lote", lingua="pt-BR", largura=1366, altura=768):
        if self.contexto:
            self.contexto.close()
        else:
            self.addCleanup(lambda: self.contexto.close())
        c = self.contexto = self.nav.new_context(viewport=dict(width=largura, height=altura), locale=lingua, reduced_motion="reduce")
        c.add_init_script("if(!localStorage.getItem('radai_idioma')){localStorage.setItem('radai_idioma','%s');localStorage.setItem('radai-lang','%s')}" % (lingua, lingua))
        p = c.new_page()
        p.set_default_timeout(15000)
        p.on("pageerror", lambda e: self.erros.append(str(e)))
        p.goto(self.url + rota, wait_until="domcontentloaded", timeout=60000)
        return p

    def numero(self, p, n):
        p.wait_for_function("n=>{const s=document.getElementById('ui-sino');return s&&s.getAttribute('data-n')===n}", arg=str(n))
        return p.locator("#ui-sino")

    def grupos(self, p):
        return p.evaluate("""()=>[...document.querySelectorAll('.ui-avisos ul')].map(u=>[u.previousElementSibling.textContent,
          [...u.children].map(l=>[l.querySelector('.tit').textContent,[...l.querySelectorAll('.ui-bt')].map(b=>b.textContent)])])""")

    def test_versao_nova_avisa_ao_abrir_a_tela_inicial(self):
        p = self.abrir("/")
        aviso = p.locator(AVISO)
        aviso.wait_for()
        self.assertEqual(len(self.versoes.pedidos), 1)
        texto = aviso.inner_text()
        for parte in ("99.0", "First change.", "Second change."):
            self.assertIn(parte, texto)
        self.assertEqual(aviso.locator(".rv-bts > *").all_inner_texts(), ["Depois", "Atualizar"])
        sino = self.numero(p, 1)
        self.assertEqual(sino.get_attribute("aria-label"), "Avisos novos: 1 · Para fazer: 1")
        aviso.locator("text=Depois").click()
        aviso.wait_for(state="detached")
        self.assertEqual(p.evaluate(FOCO), "ui-sino")
        p.reload(wait_until="domcontentloaded")
        self.numero(p, 1)
        p.wait_for_timeout(1500)
        self.assertEqual(p.locator("#rv-aviso").count(), 0, "no mesmo dia, «Depois» vale")
        p.evaluate("()=>{window.CHAMOU=0;window.radaiAtualizarAgora=()=>{CHAMOU++}}")
        sino.click()
        self.assertEqual(self.grupos(p), [["Para fazer", [["Versão 99.0 disponível", ["Atualizar"]]]]])
        p.locator(LISTA).locator("text=Atualizar").click()
        self.assertEqual(p.evaluate("CHAMOU"), 1)
        for guardado in ("{versao:'99.0',dia:new Date(Date.now()-864e5).toDateString()}", "{versao:'98.0',dia:new Date().toDateString()}"):
            p.evaluate("localStorage.setItem('radai_versao_depois',JSON.stringify(%s))" % guardado)
            p.reload(wait_until="domcontentloaded")
            p.locator(AVISO).wait_for()

    def test_quem_sai_da_tela_inicial_antes_da_resposta_ve_o_aviso_no_sino(self):
        real = V._consultar_primario
        with patch.object(V, "_consultar_primario", side_effect=lambda *a, **k: (time.sleep(4), real(*a, **k))[1]):
            p = self.abrir("/")
            p.goto(self.url + "/lote", wait_until="domcontentloaded", timeout=60000)
            self.numero(p, 0)
            self.numero(p, 1)

    def test_na_ultima_versao_sem_rede_ou_sem_permissao_nada_aparece(self):
        for caso, preparar in (("na última versão", lambda: self.sem_resposta(estado="atual", versao="1.0", quando=datetime.datetime.now())),
                               ("sem permissão", lambda: self.permitir(False)),
                               ("sem rede", lambda: (self.permitir(True), self.sem_resposta(), os.environ.update(RADAI_URL_VERSOES="http://127.0.0.1:9/x/y/releases")))):
            with self.subTest(caso):
                preparar()
                p = self.abrir("/")
                p.locator("#ui-sino").wait_for()
                p.wait_for_function("fetch('/api/versao').then(r=>r.json()).then(d=>!d.consultando)")
                p.wait_for_timeout(1500)
                self.assertEqual(p.locator("#rv-aviso").count(), 0)
                self.assertEqual(self.versoes.pedidos, [])
                p.locator("#ui-sino").click()
                self.assertEqual(p.locator(LISTA).inner_text().split("\n")[0], "Nada para fazer agora")
                self.assertFalse(re.search("erro:|indispon", p.locator("body").inner_text()))
        os.environ["RADAI_URL_VERSOES"] = self.versoes.url_pagina

    def test_o_sino_esta_em_toda_tela_com_a_barra_de_cima(self):
        self.permitir(False)
        rotas = sorted({r.path for r in self.Painel.vigia.app.routes if "GET" in (getattr(r, "methods", None) or ())
                        and "{" not in r.path and not r.path.startswith("/api")})
        telas = []
        with ThreadPoolExecutor(1) as fio:
            respostas = fio.submit(self.Painel("abrir").abrir, *rotas).result()
        for rota, resposta in zip(rotas, respostas):
            corpo = re.sub(r"(?s)<script.*?</script>|<style.*?</style>", "", resposta.text) if "html" in resposta.headers.get("content-type", "") else ""
            if re.search(r'class="[^"]*\b(rc-topo|ls-controles)\b', corpo):
                telas.append(rota)
        self.assertGreater(len(telas), 20)
        self.assertLessEqual({"/", "/lote", "/config", "/termos", "/vigia", "/contourlab/editor"}, set(telas))
        p = self.abrir("/")
        for rota in telas:
            with self.subTest(rota):
                if p.url != self.url + rota:
                    p.goto(self.url + rota, wait_until="domcontentloaded", timeout=60000)
                sino = p.locator("#ui-sino")
                sino.wait_for()
                self.assertEqual(sino.count(), 1)
                p.wait_for_timeout(700)
                if p.locator(".ui-modal-veu").count():
                    p.keyboard.press("Escape")
                    p.locator(".ui-modal-veu").wait_for(state="detached")
                sino.click()
                lista = p.locator(LISTA)
                lista.wait_for()
                self.assertEqual(lista.inner_text().split("\n\n"), ["Nada para fazer agora", "Relato de erro"])
                p.wait_for_timeout(350)
                x0, y0, x1, y1 = lista.evaluate(CAIXA)
                self.assertTrue(x0 >= 0 and y0 >= 0 and x1 <= 1366 and y1 <= 768, (x0, y0, x1, y1))
                self.assertTrue(lista.evaluate("e=>{const r=e.getBoundingClientRect();return e.contains(document.elementFromPoint(r.left+30,r.top+20))}"), "coberta")

    def test_tres_grupos_com_acao_em_cada_item(self):
        self.sem_resposta(estado="nova", versao="99.0", quando=datetime.datetime.now())
        self.variada()
        p = self.abrir()
        sino = self.numero(p, 6)
        self.assertEqual(sino.locator(".ui-ponto").count(), 1)
        sino.click()
        grupos = [["Para fazer", [["Versão 99.0 disponível", ["Atualizar"]]]],
                  ["Atenção", [["RM de pelve · 40 cortes", ["Relato de erro", "Ver na fila"]],
                               ["TC de pelve · 180 cortes", ["Abrir as imagens", "Já conferi", "Ver na fila"]],
                               ["TC de abdome · 210 cortes", ["Abrir as imagens", "Já conferi", "Ver na fila"]]]],
                  ["Entregas", [["TC de crânio · 200 cortes", ["Ver na fila"]], ["TC de tórax · 120 cortes", ["Ver na fila"]]]]]
        self.assertEqual(self.grupos(p), grupos)
        texto = p.locator(LISTA).inner_text()
        for parte in ("O processamento parou por um erro do programa.", "Faltou nesta série: Sigmoid_ai", "Conferir o lado: \u2068Kidney_L_ai\u2069 e \u2068Kidney_R_ai\u2069"):
            self.assertIn(parte, texto)
        self.assertRegex(texto, r"\d\d:\d\d · Feito")
        self.assertEqual(p.locator(LISTA + " li", has_text="RM de pelve").locator(".ui-bt").evaluate_all(
            "L=>new Set(L.map(e=>{const r=e.getBoundingClientRect();return r.top+' '+r.height})).size"), 1, "botões na mesma linha")
        self.assertEqual(p.locator(".ui-aviso.novo").count(), 6)
        self.assertEqual((sino.locator(".n").is_visible(), sino.get_attribute("data-n")), (True, "4"), "abrir só tira as entregas da conta")
        self.assertEqual((sino.locator(".ui-ponto").count(), "visto" in sino.get_attribute("class")), (0, True))
        p.mouse.click(500, 740)
        p.locator(LISTA).wait_for(state="detached")
        p.reload(wait_until="domcontentloaded")
        self.assertEqual(self.numero(p, 4).get_attribute("aria-label"), "Avisos · Para fazer: 1 · Atenção: 3 · Entregas: 2")
        sino.click()
        self.assertEqual(self.grupos(p), grupos, "o que já foi visto continua na lista")
        self.assertEqual(p.locator(".ui-aviso.novo").count(), 0)
        with patch.object(F, "_agora", return_value=time.time()):
            F.marcar("1.2.840.99.5", Q.PRONTO)
        self.assertIn("Avisos novos: 1 ", self.numero(p, 5).get_attribute("aria-label"))

    def test_clique_duplo_nao_fecha_o_que_acabou_de_abrir(self):
        self.permitir(False)
        self.variada()
        for rota in ("/", "/lote"):
            with self.subTest(rota):
                p = self.abrir(rota)
                sino, lista = self.numero(p, 5), p.locator(LISTA)
                sino.dblclick()
                p.wait_for_timeout(500)
                self.assertEqual((lista.count(), sino.get_attribute("aria-expanded"), len(self.grupos(p))), (1, "true", 2))
                sino.click()
                lista.wait_for(state="detached")
        quadro = p.locator(".ui-morfo.aberto dl")
        for botao in ("#radai_fila .ui-mais >> nth=0", LISTA + " >> text=Ver na fila >> nth=0"):
            with self.subTest(botao):
                if botao.startswith(LISTA):
                    sino.click()
                p.locator(botao).dblclick()
                p.wait_for_timeout(500)
                self.assertEqual(quadro.count(), 1)
                p.keyboard.press("Escape")
                quadro.wait_for(state="detached")

    def test_cada_linha_diz_qual_serie_e_e_o_motivo_em_frase(self):
        self.permitir(False)
        tecnica = "RuntimeError: achei so 0 corte(s) da serie em <caminho>"
        for n, (desc, modalidade) in enumerate((("TORAX", "CT"), ("PELVE COM CONTRASTE", "CT"), ("RM CRANIO", "MR"))):
            self.do_paciente("1.2.840.98.%d" % n, desc, modalidade)
            F.marcar("1.2.840.98.%d" % n, Q.FALHOU, mensagem=tecnica)
        for n, hora in enumerate((9, 14)):
            with patch.object(F, "_agora", return_value=datetime.datetime.now().replace(hour=hora, minute=5).timestamp()):
                pedido = F.enqueue_neuro("%064x" % n, "%064x" % 9, model_ids=tuple(F._MODELOS_NEURO)[:1])["id"]
            F.finish_neuro(pedido, "failed")
        p = self.abrir()
        self.numero(p, 5).click()
        linhas = p.locator(LISTA + " li .txt").all_inner_texts()
        for esperado in ("TC TORAX · 24 cortes · ID 0001234", "TC PELVE COM CONTRASTE · 24 cortes · ID 0001234", "RM CRANIO · 24 cortes · ID 0001234",
                         F._MODELOS_NEURO[next(iter(F._MODELOS_NEURO))][0] + " · Hora do pedido: 09:05", "Hora do pedido: 14:05"):
            self.assertEqual(sum(esperado in t for t in linhas), 1, (esperado, linhas))
        for texto in linhas:
            self.assertRegex(texto, r"\d\d:\d\d · Falhou")
            self.assertNotIn("RuntimeError", texto)
        self.assertEqual(sum("A pasta do exame pode ter mudado de lugar." in t for t in linhas), 3)
        self.assertEqual(sum("O processamento parou por um erro do programa. Tente de novo." in t for t in linhas), 2)
        linha = p.locator(LISTA + " li", has_text="RM CRANIO")
        self.assertEqual(linha.locator("text=Ver na fila").get_attribute("aria-label"),
                         "Ver na fila: DEMONSTRACAO^MARIA, RM CRANIO · 24 cortes · ID 0001234")
        linha.locator("text=Ver na fila").click()
        self.assertIn("Mensagem técnica\n" + tecnica, p.locator(".ui-morfo.aberto dl").inner_text())
        fila = p.locator("#radai_fila").inner_text()
        self.assertNotIn("RuntimeError", fila)
        self.assertEqual(fila.count("A pasta do exame pode ter mudado de lugar."), 3)

    def test_abrir_as_imagens_leva_a_serie_ao_editor(self):
        import make_test_series
        import radai_archive
        self.permitir(False)
        pasta = str(self.Painel.raiz / "TC_DO_SINO")
        uid = make_test_series.escreve_serie(pasta, "0001234", datetime.datetime.now(), 12)
        self.do_paciente(uid, "TC TORAX", pasta="C:/pasta/do/zip")
        F.marcar(uid, Q.PARCIAL, faltou=["Sigmoid_ai"])
        for no_acervo in (False, True):
            with self.subTest(no_acervo=no_acervo):
                if no_acervo:
                    radai_archive.registrar_serie(uid, pasta, "", pid="0001234", modalidade="CT")
                p = self.abrir()
                self.numero(p, 1).click()
                p.locator(LISTA + " >> text=Abrir as imagens").click()
                p.wait_for_url("**/contourlab/editor?fila=" + F.cards()[0]["id"])
                if no_acervo:
                    p.wait_for_function("window.RadaiContourEditor?.current()?.initialReady")
                    self.assertEqual(p.evaluate("[document.querySelectorAll('.ui-modal-veu').length,document.getElementById('editor_conteudo').getAttribute('aria-busy')]"), [0, None])
                else:
                    p.locator("#vr_acervo_msg:visible", has_text="a série não está mais no acervo").wait_for()

    def test_ja_conferi_tira_do_numero_e_nao_mexe_na_fila(self):
        self.permitir(False)
        self.variada()
        cartoes = F.cards()
        p = self.abrir()
        sino = self.numero(p, 5)
        sino.click()
        conferir = LISTA + " li:has-text('TC de pelve') >> text="
        p.locator(conferir + "Já conferi").dblclick()
        self.assertEqual(sino.get_attribute("aria-label"), "Avisos · Atenção: 2 · Entregas: 3", "o segundo clique não confere a linha que subiu")
        self.assertEqual(sino.get_attribute("data-n"), "2")
        depois = [["Atenção", [["RM de pelve · 40 cortes", ["Relato de erro", "Ver na fila"]],
                               ["TC de abdome · 210 cortes", ["Abrir as imagens", "Já conferi", "Ver na fila"]]]],
                  ["Entregas", [["TC de crânio · 200 cortes", ["Ver na fila"]],
                                ["TC de pelve · 180 cortes", ["Abrir as imagens", "Desfazer", "Ver na fila"]],
                                ["TC de tórax · 120 cortes", ["Ver na fila"]]]]]
        self.assertEqual(self.grupos(p), depois)
        self.assertRegex(p.locator(LISTA).inner_text(), r"\d\d:\d\d · Parcial · Conferido\nFaltou nesta série: Sigmoid_ai")
        self.assertEqual(F.cards(), cartoes)
        p.reload(wait_until="domcontentloaded")
        self.numero(p, 2).click()
        self.assertEqual(self.grupos(p), depois, "vale depois de recarregar")
        p.locator(conferir + "Desfazer").press("Enter")
        self.numero(p, 3)
        p.locator(conferir + "Já conferi").press("Enter")
        self.numero(p, 2)
        self.assertEqual(p.evaluate("document.activeElement.getAttribute('aria-label')"), "Abrir as imagens: TC de abdome · 210 cortes")
        with F._TRAVA:
            k = next(k for k, c in enumerate(F._CARDS) if c["uid"] == "1.2.840.99.3")
            F._CARDS[k] = Q.terminar(F._CARDS[k], Q.ESPERANDO)
        F.marcar("1.2.840.99.3", Q.PARCIAL)
        self.numero(p, 3)

    def test_o_numero_nao_cobre_o_sino(self):
        self.permitir(False)
        self.variada()
        for rota in ("/", "/lote", "/config"):
            with self.subTest(rota):
                p = self.abrir(rota)
                self.numero(p, 5)
                p.locator("#ui-sino .ui-ponto").wait_for()
                livre, cabe = p.evaluate("""()=>{const r=q=>document.querySelector('#ui-sino '+q).getBoundingClientRect(),b=r('svg'),
                  sobre=a=>Math.max(0,Math.min(a.right,b.right)-Math.max(a.left,b.left))*Math.max(0,Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)),
                  n=document.querySelector('#ui-sino .n'); return [1-(sobre(r('.n'))+sobre(r('.ui-ponto')))/(b.width*b.height),n.scrollHeight<=n.clientHeight]}""")
                self.assertGreater(livre, .6)
                self.assertTrue(cabe, "o número sai do círculo")

    def test_ver_na_fila_abre_o_cartao_daqui_e_de_outra_tela(self):
        self.permitir(False)
        self.variada()
        for rota in ("/lote", "/"):
            with self.subTest(rota):
                p = self.abrir(rota)
                self.numero(p, 5).click()
                p.locator(LISTA + " li", has_text="TC de abdome").locator("text=Ver na fila").click()
                p.locator(".cd-lado-frase").wait_for()
                self.assertEqual(p.url, self.url + "/lote")

    def test_relato_registro_termos_pesos_e_vigia(self):
        vigia = self.Painel.vigia
        self.permitir(False)
        self.fila(("RM de pelve · 40 cortes", Q.FALHOU, {"mensagem": "O motor parou no meio."}))
        com, sem = vigia.app.router.routes, [r for r in vigia.app.router.routes if getattr(r, "path", "") != "/relato"]
        self.assertEqual(len(com) - len(sem), 2, "a folha e o salvar dela")
        with patch.object(vigia.app.router, "routes", sem):
            p = self.abrir("/config")
            self.numero(p, 1).click()
            self.assertEqual(p.locator(LISTA).locator("text=/Relato de erro/").evaluate_all("L=>L.map(e=>e.getAttribute('href'))"), ["/config#ps_limpar"] * 2)
            p.keyboard.press("Escape")
        import radai_consent
        self.pesos("cubero_hn")
        espera = {"assinatura": "abc", "series": 4, "frase": "MemoryError: faltou memória"}
        self.registro("enviar")
        troca = "d=>{window.fetch=(f=>(u,o)=>u==='/api/avisos'?Promise.resolve({ok:true,json:()=>d}):f(u,o))(window.fetch);uiAvisosLer()}"
        with patch.object(radai_consent, "aceito", return_value=False), \
                patch.dict(vigia.STATE, ambiente_erro=r"No module named 'x' em C:\Users\SYNTHETIC\app"), \
                patch.object(vigia, "fora_da_fila", return_value={"em_espera": [espera]}):
            dados = vigia.avisos()
            self.assertNotIn("SYNTHETIC", str(dados["vigia"]))
            p.evaluate(troca, dados)
            sino = self.numero(p, 6)
        sino.click()
        self.assertEqual([(g, [t for t, _ in L]) for g, L in self.grupos(p)],
                         [("Para fazer", ["Registro da instalação não enviado", "Termos de uso novos: versão " + radai_consent.VERSAO_DOCS, "Pacote de pesos incompleto"]),
                          ("Atenção", ["Vigia", "Vigia", "RM de pelve · 40 cortes"])])
        texto = p.locator(LISTA).inner_text()
        for parte in ("Pesos que faltam nesta estação: Cubero", "o Vigia parou com erro", "em espera: a mesma falha em 4 séries",
                      "Faltou memória nesta estação.", "O programa não consegue rodar os modelos nesta estação."):
            self.assertIn(parte, texto)
        links = p.locator(LISTA).locator("a").evaluate_all("L=>L.map(e=>[e.textContent,e.getAttribute('href'),e.target])")
        uma = F.cards()[0]["id"]
        for esperado in (["Conferir e enviar", "/registro", "_blank"], ["Ler e aceitar", "/aceite?de=%2Fconfig", ""], ["Abrir Configurações", "/config#ps_atualizar", ""],
                         ["Relato de erro", "/relato?de=" + uma, "_blank"], ["Relato de erro", "/relato?de=", "_blank"], ["Abrir o Vigia", "/vigia", ""],
                         ["Relato de erro", "/relato?de=", "_blank"]):
            self.assertIn(esperado, links)
        p.keyboard.press("Escape")
        self.registro("falta")
        p.evaluate(troca, dict(vigia.avisos(), termos="", pesos=[], vigia=[], series=[]))
        self.numero(p, 1).click()
        self.assertEqual([(g, [t for t, _ in L]) for g, L in self.grupos(p)][0], ("Para fazer", ["Falta o registro de quem instalou"]))
        self.assertIn(["Preencher", "/registro", "_blank"], p.locator(LISTA).locator("a").evaluate_all("L=>L.map(e=>[e.textContent,e.getAttribute('href'),e.target])"))

    def test_uma_fonte_que_falha_nao_leva_as_outras(self):
        self.fila(("TC de tórax · 120 cortes", Q.PRONTO, {}))
        with patch.object(V, "para_a_tela", side_effect=RuntimeError("isca")):
            dados = self.Painel.vigia.avisos()
        self.assertIsNone(dados["versao"])
        self.assertEqual([c["rotulo"] for c in dados["series"]], ["TC de tórax · 120 cortes"])

    def test_teclado(self):
        self.permitir(False)
        self.variada()
        p = self.abrir()
        sino, lista = self.numero(p, 5), p.locator(LISTA)
        for tecla in ("Enter", "Space", "ArrowDown"):
            sino.focus()
            p.keyboard.press(tecla)
            lista.wait_for()
            self.assertEqual(p.evaluate(FOCO), "Relato de erro", tecla)
            self.assertEqual(p.evaluate("document.activeElement.getAttribute('aria-label')"), "Relato de erro: RM de pelve · 40 cortes")
            p.keyboard.press("ArrowDown")
            self.assertEqual(p.evaluate(FOCO), "Ver na fila")
            p.keyboard.press("End")
            self.assertEqual(p.evaluate(FOCO), "Relato de erro")
            p.keyboard.press("Tab")
            self.assertEqual(p.evaluate(FOCO), "Relato de erro", "o Tab não sai da lista")
            p.keyboard.press("Shift+Tab")
            self.assertEqual(p.evaluate(FOCO), "Relato de erro")
            p.keyboard.press("Escape")
            lista.wait_for(state="detached")
            self.assertEqual(p.evaluate(FOCO), "ui-sino", tecla)

    def test_a_lista_cabe_na_tela_e_nao_cobre_o_ajudante(self):
        self.permitir(False)
        self.fila(*(("TC de tórax com contraste e nome comprido %d · 120 cortes" % n, (Q.FALHOU, Q.PRONTO)[n % 2],
                     {"mensagem": "O motor parou no meio. " * 12} if n % 2 == 0 else {}) for n in range(24)))
        for lingua, largura, altura in (("pt-BR", 1366, 768), ("pt-BR", 1920, 1080), ("de", 1024, 768), ("ar", 1366, 768)):
            with self.subTest(lingua=lingua, largura=largura):
                p = self.abrir("/lote", lingua, largura, altura)
                sino = self.numero(p, 20)
                sino.click()
                lista = p.locator(".ui-morfo[role=dialog]")
                lista.wait_for()
                p.wait_for_timeout(400)
                x0, y0, x1, y1 = lista.evaluate(CAIXA)
                self.assertTrue(x0 >= 0 and y0 >= 0 and x1 <= largura and y1 <= altura, (x0, y0, x1, y1))
                self.assertFalse(lista.evaluate("m=>m.scrollWidth>m.clientWidth+1"), "rola para o lado")
                r = p.locator(".ui-avisos .rodape").evaluate(CAIXA)
                self.assertTrue(r[1] >= y0 and r[3] <= y1 + 1, "o rodapé fica à vista")
                self.assertEqual(p.locator(".ui-avisos ul").nth(1).locator("li").count(), 8, "só as últimas entregas")
                avatar = p.locator(".rt-launch")
                if avatar.count():
                    a0, b0, a1, b1 = avatar.first.evaluate(CAIXA)
                    self.assertTrue(a1 <= x0 or a0 >= x1 or b1 <= y0 or b0 >= y1, "cobre o ajudante")

    def test_doze_linguas(self):
        self.sem_resposta(estado="nova", versao="99.0", quando=datetime.datetime.now())
        self.variada()
        tecnicas = ("achei so 0 corte(s) da serie", "PermissionError", "Geometria DICOM incompleta", "PesoIncompleto", "RuntimeError: x")
        for n, tecnica in enumerate(tecnicas):
            self.do_paciente("1.2.840.98.%d" % n, "TORAX")
            F.marcar("1.2.840.98.%d" % n, Q.FALHOU, mensagem=tecnica)
        F.finish_neuro(F.enqueue_neuro("a" * 64, "b" * 64, model_ids=("MRI_GBM",))["id"], "failed")
        vistos = set()
        for lingua in LINGUAS:
            with self.subTest(lingua=lingua):
                p = self.abrir("/", lingua)
                sino = self.numero(p, 12)
                rotulo = sino.get_attribute("aria-label")
                p.evaluate("document.getElementById('ui-sino').click()")
                titulos = p.locator(".ui-avisos h3").all_inner_texts()
                botoes = p.locator(".ui-avisos .ui-bt").all_inner_texts()
                self.assertEqual((len(titulos), len(botoes)), (3, 24))
                self.assertEqual(p.evaluate("[...document.querySelectorAll('.ui-aviso .ent-sub')].filter(e=>e.scrollHeight>e.clientHeight+1).map(e=>e.innerText)"), [], "motivo cortado")
                if lingua != "pt-BR":
                    self.assertNotIn("Glioblastoma pré-operatório", p.locator(".ui-avisos").inner_text())
                    for frase in ("Para fazer", "Ver na fila", "Relato de erro", "Avisos novos", "Abrir as imagens", "Já conferi"):
                        self.assertNotIn(frase, " ".join([rotulo] + titulos + botoes))
                vistos.add((rotulo, tuple(titulos), tuple(botoes)))
        self.assertEqual(len(vistos), 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
