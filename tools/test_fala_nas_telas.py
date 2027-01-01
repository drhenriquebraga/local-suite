"""As falas do ajudante nas telas de verdade: perguntas, momentos, primeira vez, explicação dos controles e o lugar dele."""
import json
import os
import re
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
import make_test_series
from playwright.sync_api import Error as PlaywrightError
import test_linfonodo_ui
import test_sino

RAIZ = AQUI.parent
CATALOGO = json.loads((RAIZ / "app/data/falas-suite.json").read_text(encoding="utf8"))
FALAS, PT = CATALOGO["falas"], CATALOGO["textos"]["pt-BR"]
LIMPO = "s=>s.replace(/[\\u2068\\u2069]/g,'')"
SERVIDAS = [p for pasta in ("app", "modulos") for p in (RAIZ / pasta).rglob("*") if p.suffix in (".py", ".js") and p.name != "roteiro-suite.js"]

COBRE = """async()=>{const a=document.querySelector('.rt-launch'),m=document.querySelector('.radai-menu'),fora=new Set(),r=document.scrollingElement;
 for(const y of [0,.35,.7,1]){r.scrollTop=y*(r.scrollHeight-innerHeight);await new Promise(k=>setTimeout(k,650));const q=a.getBoundingClientRect();
  for(let i=.05;i<1;i+=.1)for(let j=.05;j<1;j+=.1){if(Math.hypot(i-.5,j-.5)>.5)continue;
   for(const e of document.elementsFromPoint(q.left+q.width*i,q.top+q.height*j)){
    if(a.contains(e)||e.closest('.rt-fala'))continue;
    if(m.contains(e)){if(e.closest('a,button'))fora.add('menu '+e.textContent);break}
    if(e.matches('a,button,input,select,textarea,label,summary,canvas,img,svg,td,th')||[...e.childNodes].some(n=>n.nodeType===3&&n.data.trim())){fora.add(e.tagName+' '+e.textContent.trim().slice(0,40));break}}}}
 return [...fora]}"""


TAPA = """()=>{const b=document.querySelector('.rt-balao'),r=b.getBoundingClientRect(),fora=new Set();
 for(let x=r.left+1;x<r.right;x+=7)for(let y=r.top+1;y<r.bottom;y+=7)for(const e of document.elementsFromPoint(x,y)){
  if(e.closest('.rt-fala,.rt-launch'))continue;if(e===document.body||e===document.documentElement)break;
  if(e.matches('a,button,input,select,textarea,label,summary,canvas,img,svg,video,iframe,td,th')||[...e.childNodes].some(n=>n.nodeType===3&&n.data.trim())){fora.add(e.tagName+' '+e.textContent.trim().slice(0,40));break}}
 return [...fora]}"""


def sem_testes(base):
    """A mesma montagem de outra bateria, sem repetir os testes dela."""
    return type(base.__name__ + "Base", (base,), {n: None for n in dir(base) if n.startswith("test_")})


class Telas(sem_testes(test_sino.Tela)):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pasta = tempfile.TemporaryDirectory(prefix="fala_nas_telas_")
        cls.addClassCleanup(pasta.cleanup)
        cls.serie = pasta.name
        make_test_series.escreve_serie(os.path.join(pasta.name, "P1", "CT"), "FANTOMA", datetime.now(), 24)

    def setUp(self):
        super().setUp()
        self.esquecer()

    def esquecer(self):
        for f in Path(self.Painel.raiz).rglob("local-suite-falas-vistas.json"):
            f.unlink()

    def ir(self, rota, trilho="0", oculto=False, dicas=False, **k):
        p = self.abrir("/api/roteiro/telas", **k)
        p.evaluate("([t,o])=>{localStorage.setItem('radai_trilho_aberto',t);localStorage.setItem('suite.ajudante.oculto',o)}", [trilho, "1" if oculto else "0"])
        if not dicas:
            self.contexto.route("**/api/roteiro/falas?*", self.sem_dicas)
        p.goto(self.url + rota, wait_until="domcontentloaded", timeout=60000)
        p.wait_for_function("window.radaiFala&&document.readyState==='complete'")
        if not oculto:
            p.wait_for_selector(".rt-launch")
        p.evaluate("()=>{window.NATIVA=0;window.confirm=()=>{NATIVA++;return false};window.alert=()=>{NATIVA++}}")
        return p

    @staticmethod
    def sem_dicas(route):
        try:
            resposta = route.fetch()
            route.fulfill(response=resposta, json=dict(resposta.json(), dicas=False))
        except PlaywrightError:
            pass

    def balao(self, p):
        return p.evaluate("(%s)(document.querySelector('.rt-balao .rt-fala-texto')?.textContent||'')" % LIMPO)

    def espera_balao(self, p, ident):
        p.wait_for_function("t=>document.querySelector('.rt-balao .rt-fala-texto')?.textContent.replace(/[\\u2068\\u2069]/g,'')===t", arg=PT[ident]["texto"])

    def espera_primeira(self, p, ident):
        """A primeira vez abre como fala onde há lugar, e onde não há fica no ponto do ajudante."""
        p.wait_for_function("document.querySelector('.rt-balao,.rt-launch.rt-ponto')")
        p.wait_for_timeout(500)
        if p.locator(".rt-balao").count():
            self.assertEqual((self.balao(p), p.evaluate(TAPA)), (PT[ident]["texto"], []))
            return True
        self.assertIn(PT[ident]["texto"], p.locator(".rt-launch").get_attribute("aria-label"))
        return False

    def ler_primeira(self, p, ident):
        if self.espera_primeira(p, ident):
            return p.keyboard.press("Escape")
        p.click(".rt-launch")
        self.assertIn(PT[ident]["texto"], p.locator(".rt-help-fala").first.inner_text())
        p.keyboard.press("Escape")
        self.assertEqual(p.locator(".rt-ponto").count(), 0)

    def com_serie(self, p):
        p.evaluate("x=>{uiDias('cx1_dias',0);el('pasta').value=x;varrer()}", self.serie)
        p.wait_for_function("SERIES.length>0&&!LT_VARRE.vivo()", timeout=30000)
        p.keyboard.press("Escape")
        p.evaluate("()=>{const s=SERIES[0];porNoCarrinho(s,true);sincronizarIncl();pintarTabela();psAbrir('cx2',true)}")
        p.wait_for_function("!!_opcDaSerie(SERIES[0])", timeout=30000)



    PERGUNTAS = {
        "fila.cancelar_serie": ("cancelar", "()=>{radaiPipeMandar=a=>{window.FEZ=a};RADAI_FILA_D={};radaiPipe('cancelar')}"),
        "fila.interromper_vigia": ("parar", "()=>{radaiPipeMandar=a=>{window.FEZ=a};RADAI_FILA_D={vez:{dono:'vigia'}};radaiPipe('cancelar')}"),
        "fila.interromper_vigia_lote": ("parar", "()=>{radaiPipeMandar=a=>{window.FEZ=a};RADAI_FILA_D={vez:{dono:'vigia'},lote:{rodando:true}};radaiPipe('cancelar')}"),
        "fila.limpar_falhas": ("tirar", "()=>{const f=fetch;let n=0;window.fetch=(u,o)=>u==='/api/fila/limpar'?(n++&&(window.FEZ='tirou'),Promise.resolve(new Response(JSON.stringify({cards:[],falhas_restantes:2})))):f(u,o);radaiFilaLimpar()}"),
        "fila.limpar_parciais": ("tirar", "()=>{const f=fetch;let n=0;window.fetch=(u,o)=>u==='/api/fila/limpar'?(n++&&(window.FEZ='tirou'),Promise.resolve(new Response(JSON.stringify({cards:[],falhas_restantes:2,parciais_restantes:1})))):f(u,o);radaiFilaLimpar()}"),
        "lote.refazer_acabamento": ("substituir", "()=>{SERIES=[{nome:'FANTOMA',uid:'1.2.3'}];_refazerPosJa=()=>{window.FEZ=1};refazerPos(0)}"),
        "lote.refazer_series": ("substituir", "()=>{incluidas=()=>[{nome:'FANTOMA',uid:'1.2.3',tem_rs:true,radai_na_pasta:['a','b']}];mandarParaAFila=()=>{window.FEZ=1};rodar()}"),
        "lote.declarar_achado": ("declarar", "()=>_pedirADeclaracao(['Protocolo · Nodule_ai'],()=>{window.FEZ=1})"),
        "vigia.interromper_turno": ("interromper", "()=>{const f=fetch;window.fetch=(u,o)=>u==='/api/overnight/interromper'?(window.FEZ=1,Promise.resolve(new Response('{}'))):f(u,o);ovInterromper()}"),
        "vigia.encerrar_turno": ("encerrar", "()=>{const f=fetch;window.fetch=(u,o)=>u==='/api/status'?Promise.resolve(new Response('{\"overnight\":true}')):u==='/api/overnight/encerrar'?(window.FEZ=1,Promise.resolve(new Response('{}'))):f(u,o);_ovJaNaFila()}"),
    }

    def test_pergunta_vira_fala_e_so_o_sim_age(self):
        for oculto in (False, True):
            for rota in ("/lote", "/vigia"):
                p = self.ir(rota, oculto=oculto)
                if rota == "/lote":
                    p.wait_for_function("window.RADAI_FILA_D")
                for ident, (sim, codigo) in self.PERGUNTAS.items():
                    if ident.startswith("vigia.") != (rota == "/vigia"):
                        continue
                    with self.subTest(fala=ident, oculto=oculto):
                        textos = PT[ident]["respostas"]
                        nao = next(t for t, r in zip(textos, FALAS[ident]["respostas"]) if r["valor"] == FALAS[ident]["foco"])
                        sim = next(t for t, r in zip(textos, FALAS[ident]["respostas"]) if r["valor"] == sim)
                        for resposta in ("Escape", nao, "Enter", sim):
                            p.evaluate("window.FEZ=0")
                            p.evaluate("x=>{window.ANTES=[SERIES,incluidas,mandarParaAFila,_refazerPosJa,radaiPipeMandar,fetch,RADAI_FILA_D];eval(x)()}" if rota == "/lote"
                                       else "x=>{window.ANTES=[fetch];eval(x)()}", codigo)
                            p.wait_for_selector(".rt-pergunta", timeout=5000)
                            lido = p.evaluate("(%s)(document.querySelector('.rt-pergunta .rt-fala-texto').textContent)" % LIMPO)
                            self.assertRegex(lido, "^" + re.sub(r"\\\{\w+\\\}", ".+", re.escape(PT[ident]["texto"])) + "$")
                            self.assertEqual(p.evaluate("document.activeElement.textContent"), nao, "o foco nasce na resposta que não muda nada")
                            self.assertEqual(p.locator(".rt-pergunta.rt-sem-ajudante").count(), int(oculto))
                            if resposta in ("Escape", "Enter"):
                                p.keyboard.press(resposta)
                            else:
                                p.get_by_role("button", name=resposta, exact=True).click()
                            p.wait_for_function("!document.querySelector('.rt-pergunta')")
                            p.wait_for_timeout(60)
                            self.assertEqual(bool(p.evaluate("window.FEZ")), resposta == sim, resposta)
                            p.evaluate("()=>{const a=ANTES;if(a.length>1)[SERIES,incluidas,mandarParaAFila,_refazerPosJa,radaiPipeMandar,window.fetch,RADAI_FILA_D]=a;else window.fetch=a[0]}")
                self.assertEqual(p.evaluate("[NATIVA,!!document.querySelector('.ui-pnl-veu.on,.ui-painel.on')]"), [0, False])

    def test_refazer_diz_quantas_e_quais(self):
        p = self.ir("/lote")
        p.wait_for_function("window.RADAI_FILA_D")
        p.evaluate("()=>{incluidas=()=>[{nome:'UM',uid:'1.1',tem_rs:true,radai_na_pasta:['a','b']},{nome:'NOVA',uid:'1.2'},{nome:'DOIS',uid:'1.3',situacao:'concluida',radai_na_pasta:['c']}];mandarParaAFila=()=>{};rodar()}")
        p.wait_for_selector(".rt-pergunta")
        self.assertEqual(p.locator(".rt-pergunta li").all_inner_texts(), ["UM · 1.1", "DOIS · 1.3"])
        self.assertEqual(p.evaluate("(%s)(document.querySelector('.rt-pergunta .rt-fala-texto').textContent)" % LIMPO), PT["lote.refazer_series"]["texto"].replace("{n}", "2").replace("{arquivos}", "3"))
        self.assertNotIn("{", p.locator(".rt-pergunta").inner_text())

    def test_sem_o_catalogo_a_pergunta_abre_na_janela_comum(self):
        p = self.ir("/lote")
        self.contexto.unroute_all(behavior="ignoreErrors")
        self.contexto.route("**/api/roteiro/falas?*", lambda r: r.abort())
        p.reload(wait_until="load")
        p.evaluate("()=>{window.FEZ=[];uiConfirmar({fala:'fila.cancelar_serie',sim:'cancelar',titulo:'T',corpo:'C',aoSim:()=>FEZ.push('sim'),aoNao:()=>FEZ.push('nao')})}")
        p.locator("#ui-pnl-sim").click()
        p.wait_for_timeout(400)
        p.evaluate("()=>uiConfirmar({fala:'fila.cancelar_serie',sim:'cancelar',titulo:'T',corpo:'C',aoSim:()=>FEZ.push('sim'),aoNao:()=>FEZ.push('nao')})")
        p.locator("#ui-pnl-sim").wait_for()
        p.wait_for_timeout(300)
        p.keyboard.press("Escape")
        self.assertEqual((p.evaluate("FEZ"), p.locator(".rt-pergunta").count()), (["sim", "nao"], 0))

    def test_apagar_protocolo_proprio(self):
        apagados = []
        proprio = dict(id="abc", nome="SBRT da equipe", modalidade="CT", estruturas=["Heart_ai"], merges=[], derivadas=[], vazias=[])

        def responder(route):
            if route.request.url.endswith("/apagar"):
                apagados.append(route.request.post_data_json["id"])
                return route.fulfill(json=dict(ok=True))
            return route.fulfill(json=dict(ok=True, protocolos=[proprio]))
        p = self.ir("/config#ps_estruturas")
        self.contexto.route(re.compile(r"/api/config/protocolos(/apagar)?$"), responder)
        p.reload(wait_until="load")
        apagar = p.locator(".prot-item [data-acao=apagar]")
        for resposta, resultado in (("Manter", []), ("Apagar", ["abc"])):
            apagar.click()
            pergunta = p.locator(".rt-pergunta")
            pergunta.wait_for()
            self.assertIn("SBRT da equipe", pergunta.inner_text())
            pergunta.get_by_role("button", name=resposta, exact=True).click()
            p.wait_for_timeout(300)
            self.assertEqual(apagados, resultado)

        p.evaluate("()=>{radaiFala.pedir=()=>Promise.reject(Error('sem falas'))}")
        apagar.click()
        p.wait_for_timeout(300)
        self.assertEqual(apagados, ["abc"])
        apagar.click()
        p.wait_for_timeout(300)
        self.assertEqual(apagados, ["abc", "abc"])

    def test_a_tecla_nao_passa_por_baixo_da_pergunta(self):
        p = self.ir("/lote")
        p.evaluate("()=>{window.T=[];document.addEventListener('keydown',e=>T.push(e.key),true);radaiFala.pedir('fila.cancelar_serie').then(v=>{window.R=v||'nada'})}")
        p.wait_for_selector(".rt-pergunta")
        for tecla in ("Control+ArrowUp", "z", "Tab", "Shift+Tab", "Enter"):
            p.keyboard.press(tecla)
        p.wait_for_function("window.R==='seguir'")
        self.assertEqual(p.evaluate("T"), [])
        p.keyboard.press("z")
        self.assertEqual(p.evaluate("T"), ["z"])



    def test_momentos_da_fila_saem_do_estado_real_dela(self):
        p = self.ir("/lote")
        p.wait_for_function("window.RADAI_FILA_D?.resumo")
        p.evaluate("()=>{window.FILA=(rodando,cards)=>radaiFilaPintar({cards:cards||[],resumo:{rodando,esperando:0},lote:{rodando:!!rodando}});lerNaBarra=()=>{};radaiFilaCarregar=()=>{}}")
        p.evaluate("()=>{FILA(0);FILA(1)}")
        self.espera_balao(p, "fila.comecou")
        p.keyboard.press("Escape")
        sem = "{id:'%s',tipo:'serie',estado:'parcial',uid:'x',pendentes_por_memoria:[{task:'t'}]}"
        p.evaluate("()=>FILA(0,[%s])" % (sem % "a"))
        self.espera_balao(p, "fila.falta_memoria")
        p.evaluate("()=>FILA(0,[])")
        p.wait_for_function("!document.querySelector('.rt-balao')")

    def test_series_em_espera_e_fila_parada(self):
        p = self.ir("/lote")
        p.evaluate("()=>{const f=lerNaBarra;lerNaBarra=(a,u,ao)=>u==='/api/fora_da_fila'?ao({em_espera:window.G||[],nao_contornaveis:[]}):f(a,u,ao);G=[{series:3,assinatura:'z',frase:'O motor parou.'}]}")

        p.wait_for_function("()=>{if(document.querySelector('.rt-balao'))return true;G[0].assinatura='z'+Date.now();radaiForaDaFila();return !!document.querySelector('.rt-balao')}", polling=700)
        self.assertIn("falha: 3.", self.balao(p))
        p.evaluate("()=>{G=[];radaiForaDaFila()}")
        p.wait_for_function("!document.querySelector('.rt-balao')")
        self.com_serie(p)
        p.evaluate("()=>{const f=fetch;window.fetch=(u,o)=>u==='/api/lote/enfileirar'?Promise.resolve(new Response(JSON.stringify({ok:true,enfileiradas:1,cards:[],resumo:{},lote:{}}))):f(u,o);mandarParaAFila([SERIES[0]])}")
        self.espera_balao(p, "lote.fila_parada")
        p.evaluate("()=>{radaiFala.calar('lote.fila_parada');window.DITAS=[];const d=radaiFala.dizer;radaiFala.dizer=(i,...r)=>{DITAS.push(i);return d(i,...r)};window.fetch=()=>Promise.resolve(new Response(JSON.stringify({ok:true,enfileiradas:1,cards:[],resumo:{rodando:1},lote:{rodando:true}})));mandarParaAFila([SERIES[0]])}")
        p.wait_for_timeout(500)
        self.assertNotIn("lote.fila_parada", p.evaluate("DITAS"))

    def test_vigia_lembra_do_iniciar_e_diz_o_motivo_da_falha(self):
        p = self.ir("/vigia")
        p.evaluate("radaiFala.dizer('nao.existe')")
        p.clock.install()
        turno = "{cards:[{tipo:'overnight',estado:'%s',iniciar_pedido:%s}],resumo:{}}"
        for depois, fala in (("", True), (turno % ("rodando", "true"), False)):
            p.evaluate("()=>{window.fetch=u=>Promise.resolve(new Response(JSON.stringify(%s)));return _ovPorNaFila({})}" % (turno % ("esperando", "false")))
            if depois:
                p.evaluate("()=>filaEstadoPintar(%s)" % depois)
            p.clock.run_for(19000)
            self.assertEqual(self.balao(p), "")
            p.clock.run_for(1500)
            p.wait_for_timeout(200)
            self.assertEqual(self.balao(p), PT["vigia.falta_iniciar"]["texto"] if fala else "")
            p.evaluate("()=>filaEstadoPintar({cards:[],resumo:{}})")
            self.assertEqual(self.balao(p), "")
        p.evaluate("()=>_ovErro('Sem espaço no disco.')")
        p.wait_for_selector(".rt-balao")
        self.assertIn("Sem espaço no disco.", p.locator(".rt-balao").inner_text())

        p.evaluate("()=>{window.fetch=u=>Promise.resolve(new Response(JSON.stringify(%s)));ovIniciar(false,{})}" % (turno % ("rodando", "true")))
        p.wait_for_timeout(300)
        self.assertEqual((p.locator(".rt-balao").count(), p.locator(".rt-ponto").count()), (0, 0))
        p.click(".rt-launch")
        self.assertNotIn("Sem espaço no disco.", p.locator(".rt-help").inner_text())
        p = self.ir("/vigia", oculto=True)
        p.evaluate("()=>_ovErro('Sem espaço no disco.')")
        p.locator("#ui-pnl-corpo", has_text="Sem espaço no disco.").wait_for()

    def test_reiniciar_depois_de_mudar_a_configuracao(self):
        p = self.ir("/config")
        p.wait_for_function("window.DADOS&&DADOS.chaves")
        for salvos, fala in ((["ESFORCO_PADRAO"], ""), (["INTERVALO"], PT["config.reiniciar"]["texto"])):
            p.evaluate("s=>{const f=window.F||(window.F=fetch);window.fetch=(u,o)=>u==='/api/config/estacao/salvar'?Promise.resolve(new Response(JSON.stringify({ok:true,salvos:s}))):f(u,o);return radaiSalvarEstacao()}", salvos)
            p.wait_for_timeout(500)
            self.assertEqual(self.balao(p), fala)
        p.evaluate("()=>{window.fetch=()=>Promise.resolve(new Response(JSON.stringify({ok:true})));recarregar()}")
        p.wait_for_function("!document.querySelector('.rt-balao')")



    def test_primeira_vez_em_cada_tela_uma_so_vez_por_estacao(self):
        for rota, ident in (("/lote", "tela.lote"), ("/vigia", "tela.vigia"), ("/config", "tela.config"), ("/bridge/laudo", "tela.bridge"),
                            ("/bridge/elastic", "tela.fusao"), ("/bibliografia", "tela.referencias"), ("/procedencia", "tela.procedencia"), ("/diagnostico", "tela.diagnostico")):
            with self.subTest(rota):
                p = self.ir(rota, dicas=True)
                self.ler_primeira(p, ident)
                p.wait_for_timeout(300)
                p.reload(wait_until="load")
                p.wait_for_timeout(2600)
                self.assertEqual((self.balao(p), p.locator(".rt-ponto").count()), ("", 0))

    def test_primeira_vez_nao_tapa_nada_da_tela(self):
        abriram = set()
        for trilho in "10":
            for rota, ident in (("/lote", "tela.lote"), ("/vigia", "tela.vigia"), ("/config", "tela.config"), ("/procedencia", "tela.procedencia"), ("/lung/4d", "tela.4d")):
                with self.subTest(rota=rota, trilho=trilho):
                    self.esquecer()
                    p = self.ir(rota, trilho=trilho, dicas=True)
                    if rota == "/lung/4d":
                        p.wait_for_timeout(2500)
                        p.keyboard.press("Escape")
                    if self.espera_primeira(p, ident):
                        abriram.add(rota + trilho)
        self.assertLessEqual({"/lote1", "/lung/4d1"}, abriram, "com a barra aberta há lugar acima do ajudante")

    def test_aviso_escolhe_o_lugar_que_tapa_menos(self):
        p = self.ir("/config", trilho="1")
        self.assertTrue(p.evaluate("radaiFala.dizer('vigia.falta_iniciar')"))
        self.assertEqual(p.evaluate(TAPA), [])

        p.evaluate("()=>{radaiFala.calar('vigia.falta_iniciar');const d=document.createElement('p');d.textContent='Texto da tela';d.style.cssText='position:fixed;inset:60px 0 0 0;margin:0;z-index:70';document.body.append(d)}")
        self.assertTrue(p.evaluate("radaiFala.dizer('vigia.falta_iniciar')"))
        self.assertEqual(p.locator(".rt-balao").count(), 1)

    def test_a_fala_da_primeira_vez_sai_da_frente_quando_a_tela_muda(self):
        p = self.ir("/lote", trilho="1", dicas=True)
        self.assertTrue(self.espera_primeira(p, "tela.lote"))
        p.evaluate("()=>{const d=document.createElement('p');d.textContent='Nome do paciente';d.style.cssText='position:fixed;inset:60px 0 0 0;margin:0;z-index:70';document.body.append(d)}")
        p.wait_for_function("!document.querySelector('.rt-balao')")

    def test_aviso_da_fila_fala_mesmo_depois_das_boas_vindas(self):
        p = self.ir("/lote", trilho="1", dicas=True)
        self.ler_primeira(p, "tela.lote")
        p.evaluate("()=>{lerNaBarra=(a,u,ao)=>{if(u==='/api/fora_da_fila')ao({em_espera:window.G||[],nao_contornaveis:[]})};radaiFilaCarregar=()=>{};window.FILA=ids=>radaiFilaPintar({cards:ids.map(id=>({id,tipo:'serie',estado:'parcial',uid:'x',pendentes_por_memoria:[{task:'t'}]})),resumo:{rodando:0,esperando:0},lote:{}})}")
        for ids, fala in ((["a"], True), (["a"], False), (["b", "a"], False), (["b", "a", "c"], True), (["b", "a"], False)):
            with self.subTest(ids=ids):
                p.evaluate("x=>FILA(x)", ids)
                p.wait_for_timeout(300)
                self.assertEqual(self.balao(p), PT["fila.falta_memoria"]["texto"] if fala else "")
                p.keyboard.press("Escape")
        for assinatura, fala in (("z", True), ("z", False), ("y", True)):
            with self.subTest(assinatura=assinatura):
                p.evaluate("a=>{G=[{series:3,assinatura:a,frase:'x'}];radaiForaDaFila()}", assinatura)
                p.wait_for_timeout(300)
                self.assertEqual("falha: 3." in self.balao(p), fala)
                p.keyboard.press("Escape")

    def test_primeira_vez_no_personalizado(self):
        p = self.ir("/lote", dicas=True)
        self.ler_primeira(p, "tela.lote")
        self.com_serie(p)
        p.evaluate("()=>{escolhaDe(SERIES[0]).modo='perso';_acertarPainel(0)}")
        self.ler_primeira(p, "lote.personalizado")

    def test_calado_com_o_sininho_ou_as_novidades_abertas(self):
        p = self.ir("/lote", trilho="1", dicas=True)
        p.evaluate("()=>{const b=document.getElementById('ui-sino');b.click()}")
        p.wait_for_selector(".ui-morfo")
        p.wait_for_timeout(2600)
        self.assertEqual(self.balao(p), "")
        self.assertFalse(p.evaluate("radaiFala.dizer('fila.falta_memoria',null,{ocorrencia:'n'})"))
        self.assertTrue(p.evaluate("!!document.querySelector('.rt-launch.rt-ponto')"))
        self.assertEqual(p.locator(".rt-balao").count(), 0)
        p.keyboard.press("Escape")
        p.wait_for_function("!document.querySelector('.ui-morfo')")
        p.wait_for_function("document.querySelector('.rt-balao')")
        p.evaluate("()=>{const d=document.createElement('dialog');d.id='rv-aviso';document.body.append(d);d.show()}")
        p.keyboard.press("Escape")
        self.assertFalse(p.evaluate("radaiFala.dizer('fila.em_espera',{n:2},{ocorrencia:'n'})"))



    def test_todo_controle_explicado_existe_na_tela(self):
        faltam = {}
        telas = {}
        for ident, f in FALAS.items():
            if f["tipo"] == "controle" and f["tela"] not in ("/contourlab/editor", "/estudo/caso"):
                telas.setdefault({"*": "/lote"}.get(f["tela"], f["tela"]), {})[ident] = f["alvo"]
        telas["/config"]["config.novidades"] = telas["/lote"].pop("config.novidades", "[data-radai-novidades]")
        for rota, alvos in telas.items():
            p = self.ir(rota)
            if rota == "/lote":
                self.com_serie(p)
                p.evaluate("()=>{Object.assign(SERIES[0],{situacao:'concluida',pos:{refazivel:true}});pintarTabela();escolhaDe(SERIES[0]).modo='perso';_acertarPainel(0)}")
                p.wait_for_selector("#perso_0 .p4")
            for ident, alvo in alvos.items():
                if not p.evaluate("s=>!!document.querySelector(s)", alvo):
                    faltam[ident] = (rota, alvo)
        self.assertEqual(faltam, {})

    def test_a_lista_do_estudo_pergunta_a_situacao_e_fica_alinhada_ao_cabecalho(self):
        for largura in (1366, 1000):
            with self.subTest(largura=largura):
                p = self.ir("/estudo/rodar", largura=largura)
                with p.expect_response("**/api/estudo/rodar/series", timeout=30000):
                    self.com_serie(p)
                p.wait_for_timeout(600)
                self.assertEqual(p.evaluate("['#ft_nomes','#ft_linha','#linha_0'].map(s=>document.querySelector(s).cells.length)"), [7, 7, 7])
                p.locator("#ft_mod").select_option("TC")
                self.assertTrue(p.locator("#linha_0").is_visible())
                self.assertIn("selecionada", p.inner_text("#linha_0"))
                if os.environ.get("FOTOS_DO_ESTUDO"):
                    p.screenshot(path=os.path.join(os.environ["FOTOS_DO_ESTUDO"], "rodar_serie_%d.png" % largura))

    def test_explicar_o_sininho_e_as_chaves(self):
        p = self.ir("/lote")
        self.com_serie(p)
        p.evaluate("()=>{escolhaDe(SERIES[0]).modo='perso';_acertarPainel(0)}")
        for alvo, ident in (("#ui-sino", "topo.avisos"), ("[data-op-chave=mama] button", "lote.mama"), ("[data-op-chave=prostata] button", "lote.prostata")):
            with self.subTest(ident):
                if ident.startswith("lote."):
                    p.evaluate("c=>{const x=document.querySelector('[data-op-chave='+c+']').previousElementSibling.querySelector('.p4-prot-ck');x.checked||x.click()}", ident[5:])
                p.locator(alvo).first.scroll_into_view_if_needed()
                p.click(".rt-launch")
                p.get_by_text("Explicar um botão", exact=True).click()
                q = p.locator(alvo).first.bounding_box()
                p.mouse.click(q["x"] + q["width"] / 2, q["y"] + q["height"] / 2)
                self.espera_balao(p, ident)
                self.assertEqual(p.locator(".ui-morfo").count(), 0, "o toque explica, sem rodar o botão")
                p.keyboard.press("Escape")

    def test_tamanho_pedido_e_nada_embaixo_dele(self):
        for trilho, rotas in (("0", ("/config", "/procedencia", "/bibliografia", "/diagnostico", "/vigia", "/lote")), ("1", ("/config", "/procedencia", "/lote"))):
            for rota in rotas:
                with self.subTest(rota=rota, trilho=trilho):
                    p = self.ir(rota, trilho=trilho)
                    self.assertEqual(p.evaluate(COBRE), [])
                    largura = p.evaluate("document.querySelector('.rt-launch').getBoundingClientRect().width")
                    self.assertAlmostEqual(largura, 44 if p.locator(".rt-na-barra").count() else 121.6 * .9, delta=.2)
                    if trilho == "1":
                        self.assertEqual(p.locator(".rt-na-barra").count(), 0)
        p = self.ir("/procedencia")
        p.wait_for_selector(".rt-na-barra")
        p.evaluate("uiLado('1')")
        p.wait_for_function("document.querySelector('.rt-launch').getBoundingClientRect().width>109")
        p.evaluate("uiLado('0')")
        p.wait_for_selector(".rt-na-barra")

    def test_em_janela_baixa_ele_nao_cobre_a_barra(self):
        dentro = """()=>{const a=document.querySelector('.rt-launch').getBoundingClientRect(),m=document.querySelector('.radai-menu'),fora=new Set();
          for(const y of [0,1e4]){m.scrollTop=y;for(const e of m.querySelectorAll('a')){const r=e.getBoundingClientRect(),v=m.getBoundingClientRect(),b=Math.min(r.bottom,v.top+m.clientTop+m.clientHeight);
           if(r.left<a.right&&a.left<r.right&&r.top<a.bottom&&a.top<b)fora.add(e.textContent.trim())}}return [...fora]}"""
        for largura, altura in ((1366, 768), (1366, 700), (1366, 650), (911, 512), (911, 430)):
            for trilho in "10":
                with self.subTest(tela=(largura, altura), trilho=trilho):
                    p = self.ir("/lote", trilho=trilho, largura=largura, altura=altura)
                    p.wait_for_timeout(500)
                    self.assertEqual(p.evaluate(dentro), [])
        p.set_viewport_size(dict(width=1366, height=768))
        p.evaluate("uiLado('1')")
        p.wait_for_function("document.querySelector('.rt-launch').getBoundingClientRect().width>109")

    def test_no_editor_com_o_painel_cheio_ele_vai_para_a_barra(self):
        p = self.ir("/lote")
        self.com_serie(p)
        p.evaluate("a=>{sessionStorage.setItem('radai_ver_pasta',a);sessionStorage.setItem('radai_ver_uid',SERIES[0].uid)}", self.serie)
        p.goto(self.url + "/contourlab/editor", wait_until="domcontentloaded")
        p.wait_for_function("window.RadaiContourEditor?.current()?.initialReady&&document.querySelector('.rt-launch')", timeout=60000)
        self.assertEqual(p.evaluate(COBRE), [])
        p.evaluate("()=>document.querySelector('.rce-side').insertAdjacentHTML('beforeend','<button>Estrutura</button><br>'.repeat(20))")
        p.wait_for_selector(".rt-na-barra")
        self.assertEqual(p.evaluate(COBRE), [])

    def test_trocar_de_serie_no_visor(self):
        p = self.ir("/lote")
        self.com_serie(p)
        p.evaluate("a=>{sessionStorage.setItem('radai_ver_pasta',a);sessionStorage.setItem('radai_ver_uid',SERIES[0].uid)}", self.serie)
        p.goto(self.url + "/contourlab/editor", wait_until="domcontentloaded")
        p.wait_for_function("window.RadaiContourEditor?.current()?.initialReady&&document.querySelector('.rt-launch')", timeout=60000)
        p.evaluate("()=>{window.ERA=RadaiContourEditor.current();ERA.dirty=true}")
        textos = PT["editor.trocar_serie"]["respostas"]
        for resposta, ficou in (("Escape", True), (textos[0], True), (textos[1], False)):
            with self.subTest(resposta):
                p.evaluate("()=>{vrAbrirSerie([{b:'outra',rs:[]}],0)}")
                p.wait_for_selector(".rt-pergunta")
                p.keyboard.press("Escape") if resposta == "Escape" else p.locator(".rt-pergunta").get_by_role("button", name=resposta, exact=True).click()
                p.wait_for_timeout(400)
                self.assertEqual(p.evaluate("RadaiContourEditor.current()===ERA"), ficou)

    def test_na_forge_ele_fica_na_faixa_de_cima(self):
        import threading
        import test_forge_bancada
        from forge_servidor import Servidor, criar_handler
        pasta = tempfile.TemporaryDirectory(prefix="fala_forge_", ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        forge, pid, _, casos, _ = test_forge_bancada.montar(Path(pasta.name))
        srv = Servidor(("127.0.0.1", 0), criar_handler(forge))
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d/" % srv.server_address[1]
        self.abrir("/api/roteiro/telas")
        self.contexto.route("**/api/forge/abrir", lambda r: r.fulfill(json=dict(ok=True, url=url)))
        p = self.contexto.pages[0]
        p.goto(self.url + "/forge#/projetos", wait_until="domcontentloaded")
        self.ler_primeira(p, "tela.treino")
        quadro = next(f for f in p.frames if f.url.startswith(url))
        caso = next(iter(casos.values())) if isinstance(casos, dict) else casos[0]
        for h, guia in (("#/projetos", "projetos"), ("#/novo", "novo"), ("#/banco", "banco"), ("#/publicos", "publicos"), ("#/gpu", "gpu"), ("#/projeto/" + pid, "projeto"), ("#/forja/%s/%s" % (pid, caso), "forja")):
            with self.subTest(h):
                quadro.evaluate("h=>{location.hash=h}", h)
                p.wait_for_function("g=>document.body.dataset.guiaForge===g", arg=guia)
                p.wait_for_selector(".rt-launch")
                p.wait_for_timeout(700)
                q = p.locator(".rt-launch").bounding_box()
                self.assertEqual(quadro.evaluate("""q=>{const s=new Set();for(let i=0;i<=1;i+=.1)for(let j=0;j<=1;j+=.1)for(const e of document.elementsFromPoint(q.x+q.width*i,q.y+q.height*j))
                  if(e.matches('a,button,input,select,canvas,img,td,label')||[...e.childNodes].some(n=>n.nodeType===3&&n.data.trim())){s.add(e.tagName+' '+e.textContent.trim().slice(0,30));break}return [...s]}""", q), [])
        p.screenshot(path=os.environ["FOTO_FORGE"]) if os.environ.get("FOTO_FORGE") else None



    def test_toda_pergunta_e_todo_momento_tem_quem_chame(self):
        fonte = "\n".join(p.read_text(encoding="utf8", errors="ignore") for p in SERVIDAS)
        orfas = [i for i, f in FALAS.items() if (f["tipo"] in ("pergunta", "momento") or f.get("quando") == "chamada") and not re.search("['\"]%s['\"]" % re.escape(i), fonte)]
        self.assertEqual(orfas, [])

    def test_so_o_sim_do_catalogo_faz_a_acao(self):

        chamadas = {}
        for fonte in (p.read_text(encoding="utf8", errors="ignore") for p in SERVIDAS):
            for ident, f in FALAS.items():
                if f["tipo"] == "pergunta":
                    for achado in re.finditer(r"['\"]%s['\"]" % re.escape(ident), fonte):
                        resto = fonte[achado.end():achado.end() + 260]
                        sim = re.search(r"\bsim:\s*(?:\w+\s*\?[^,}]*|'(\w+)')|^(?::'[\w.]*')?,\s*'(\w+)'|v\s*===\s*'(\w+)'", resto)
                        self.assertTrue(sim, (ident, resto[:120]))
                        chamadas.setdefault(ident, set()).add(next(filter(None, sim.groups()), sim.group()))
        for ident, f in FALAS.items():
            if f["tipo"] == "pergunta":
                with self.subTest(ident):
                    self.assertEqual(len(f["respostas"]), 2)
                    self.assertEqual(chamadas.get(ident), {f["respostas"][1]["valor"]})

    def test_caixa_do_navegador_so_como_reserva(self):

        achadas = {}
        for p in SERVIDAS:
            n = len(re.findall(r"(?<![\w.])(?:window\.)?(?:confirm|alert|prompt)\((?!s\))", re.sub(r"(?m)^\s*(//|#).*", "", p.read_text(encoding="utf8", errors="ignore"))))
            if n and p.suffix == ".py" or n and "data" in p.parts:
                achadas[p.name] = n
        achadas.pop("radai_watcher.py", None)
        self.assertEqual(achadas, {"radai_batch.py": 1, "radai_todo.py": 1, "radai_contour_editor_ui.py": 1})


class Editor(sem_testes(test_linfonodo_ui.Aviso)):
    ALVO = "RadaiContourEditor.current()"

    def sujo(self, **k):
        self.abrir(**k)
        self.p.evaluate("()=>{window.NATIVA=0;window.confirm=()=>{NATIVA++;return false}}")
        self.p.evaluate("e=>{e=eval(e);e.dirty=true;document.querySelector('.rce-head [data-fala=\"editor.salvar\"],[data-fala=\"editor.salvar\"]').disabled=false}", self.ALVO)
        return self.p

    def responder(self, ident, resposta):
        p = self.p
        p.wait_for_selector(".rt-pergunta")
        self.assertEqual(p.locator(".rt-pergunta .rt-fala-texto").inner_text(), PT[ident]["texto"])
        if resposta == "Escape":
            p.keyboard.press("Escape")
        else:
            p.locator(".rt-pergunta").get_by_role("button", name=resposta, exact=True).click()
        p.wait_for_function("!document.querySelector('.rt-pergunta')")

    def test_descartar(self):
        for oculto in (False, True):
            p = self.sujo(oculto=oculto)
            for resposta, aberto in (("Escape", True), ("Continuar editando", True), ("Descartar", False)):
                with self.subTest(resposta=resposta, oculto=oculto):
                    p.locator(".rce-head").get_by_text("Descartar", exact=False).click()
                    self.responder("editor.descartar", resposta)
                    self.assertEqual(p.evaluate("!!%s" % self.ALVO), aberto)
            self.assertEqual(p.evaluate("NATIVA"), 0)

    def test_trocar_de_conjunto(self):
        p = self.sujo()
        lista = p.locator(".rce-side select").first
        antes = lista.input_value()
        outro = p.evaluate("()=>[...document.querySelector('.rce-side select').options].find(o=>o.textContent==='RS_dois.dcm').value")
        lista.select_option(outro)
        self.responder("editor.trocar_conjunto", "Escape")
        self.assertEqual((lista.input_value(), p.evaluate(self.ALVO + ".dirty")), (antes, True))
        lista.select_option(outro)
        self.responder("editor.trocar_conjunto", "Trocar e descartar")
        p.wait_for_function(self.ALVO + ".session.source_rtstruct==='RS_dois.dcm'")
        self.assertEqual(p.evaluate("[NATIVA,%s.dirty]" % self.ALVO), [0, False])

    def test_atalho_do_corte_nao_passa_por_baixo_da_pergunta(self):
        p = self.sujo()
        corte = p.evaluate(self.ALVO + ".planes.axial.index")
        p.locator(".rce-head").get_by_text("Descartar", exact=False).click()
        p.wait_for_selector(".rt-pergunta")
        p.keyboard.press("Control+ArrowUp")
        p.wait_for_timeout(500)
        self.assertEqual((p.locator("dialog[open].rt-pergunta,dialog[open].rce-ask,dialog[open].rt-fala").count(), p.evaluate(self.ALVO + ".planes.axial.index")), (1, corte))

    def test_resposta_espera_a_operacao_em_curso(self):
        p = self.sujo()
        p.locator(".rce-head").get_by_text("Descartar", exact=False).click()
        p.wait_for_selector(".rt-pergunta")
        p.evaluate(self.ALVO + ".busy=true")
        self.responder("editor.descartar", "Descartar")
        p.wait_for_timeout(300)
        self.assertTrue(p.evaluate("!!%s" % self.ALVO))
        p.evaluate(self.ALVO + ".busy=false")
        p.wait_for_function("!" + self.ALVO)

    def test_sem_catalogo_volta_a_caixa_do_navegador(self):
        p = self.sujo()
        p.evaluate("()=>{radaiFala.pedir=()=>Promise.reject(Error('sem catálogo'))}")
        p.locator(".rce-head").get_by_text("Descartar", exact=False).click()
        p.wait_for_function("NATIVA===1")
        self.assertTrue(p.evaluate("!!%s" % self.ALVO))

    def test_rascunho_e_pasta_protegida(self):
        p = self.sujo()
        p.evaluate("()=>{const f=fetch;window.fetch=(u,o)=>String(u).includes('/contour-edit/save')?Promise.resolve(new Response('{\"ok\":true,\"fallback\":true}')):f(u,o)}")
        p.locator("[data-fala='editor.salvar']").click()
        p.wait_for_function("t=>document.querySelector('.rt-balao .rt-fala-texto')?.textContent===t", arg=PT["editor.pasta_protegida"]["texto"])

        p.evaluate("e=>{e=eval(e);e.dirty=true;document.querySelector('[data-fala=\"editor.salvar\"]').disabled=false;const f=fetch;window.fetch=(u,o)=>String(u).includes('/contour-edit/save')?Promise.resolve(new Response('{\"ok\":true}')):f(u,o)}", self.ALVO)
        p.locator("[data-fala='editor.salvar']").click()
        p.wait_for_function("!document.querySelector('.rt-balao')")
        p.evaluate(self.ALVO + ".dirty=true")
        p.locator("[data-fala='editor.voltar']").click()
        p.wait_for_function("t=>document.querySelector('.rt-balao .rt-fala-texto')?.textContent===t", arg=PT["editor.rascunho"]["texto"])
        self.assertIsNone(p.evaluate(self.ALVO))

    def test_todo_controle_do_editor_existe(self):
        p = self.sujo()

        da_barra = ("editor.fast_click", "editor.adicionar", "editor.excluir")
        faltam = [i for i, f in FALAS.items() if f["tipo"] == "controle" and f["tela"] == "/contourlab/editor" and i not in da_barra and not p.locator(f["alvo"]).count()]
        import radai_nv_click_ui
        faltam += [i for i in da_barra if i != "editor.fast_click" and i not in radai_nv_click_ui.JS]
        faltam += [] if "'fast'" in radai_nv_click_ui.JS else ["editor.fast_click"]
        self.assertEqual(faltam, [])

    def test_clique_demorado_avisa_no_processador_e_nao_na_placa(self):
        for aparelho, espera, fala in (("cuda", 40000, False), ("cpu", 8500, True), ("", 8500, False), ("", 30500, True)):
            with self.subTest(aparelho=aparelho, espera=espera):
                p = self.sujo()
                for f in self.pasta.glob("local-suite-falas-vistas.json"):
                    f.unlink()
                p.evaluate("""a=>{localStorage.setItem('radai.editor.nvDevice',a);const f=fetch;window.fetch=(u,o)=>String(u).endsWith('/ai-point')?new Promise(()=>{}):f(u,o);window.DITAS=[];
                  const d=radaiFala.dizer;radaiFala.dizer=(i,...r)=>{DITAS.push(i);return d(i,...r)}}""", aparelho)
                p.locator(".rce-nv-toggle").click()
                q = p.locator(".rce-pane[data-plane=axial] canvas").first.bounding_box()
                p.clock.install()
                p.mouse.click(q["x"] + q["width"] / 2, q["y"] + q["height"] / 2)
                p.wait_for_timeout(300)
                p.clock.run_for(espera)
                self.assertEqual("editor.clique_demora" in p.evaluate("DITAS"), fala)


if __name__ == "__main__":
    unittest.main(verbosity=1)
