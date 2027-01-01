"""Filtros e 4D recolhido na lista do passo 2 do Rodar agora, com séries fictícias no navegador."""
from pathlib import Path
import sys
import unittest

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
from fastapi import FastAPI
from fastapi.testclient import TestClient
import test_protocolos_coluna_ui as coluna

SERIES = """() => {
  const s = (n, o) => Object.assign({modalidade:'CT', pasta:'fantoma'+n, uid:'1.2.3.'+n, cortes:100, situacao:'livre',
    estudo:'E1', nome:'FANTOMA A', pid:'0001', date:'20261215', time:'101500', desc:''}, o);
  return [
    s(0, {desc:'TORAX COMPLETO', cortes:379, sugerida:true, porque_sugerida:'série completa, fora do ciclo respiratório'}),
    s(1, {desc:'AVG 3.0', media_4d:true}),
    ...[30, 0, 20, 10].map((f, k) => s(2 + k, {desc:'Ph ' + f + '%', ciclo_4d:'E1|Ph %', fase_4d:f})),
    s(6, {estudo:'E2', nome:'FANTOMA B', pid:'0002', date:'20261102', modalidade:'MR', desc:'T1 pós contraste', situacao:'concluida'}),
    s(7, {estudo:'E3', nome:'JOÃO FICTÍCIO', pid:'0003', date:'', desc:'Crânio', tem_rs:true})];
}"""


class FiltrosDaLista(unittest.TestCase):
    serve = coluna.ColunaDosProtocolos.serve

    @classmethod
    def setUpClass(cls):

        app = FastAPI()
        coluna.lote.montar(app)
        api = TestClient(app)
        for rota in ("/lote", "/api/lote/opcoes"):
            api.get(rota)

    def setUp(self):
        coluna.ColunaDosProtocolos.setUp(self)
        self.erros = []
        self.page.on("pageerror", lambda e: self.erros.append(str(e)))
        self.addCleanup(lambda: self.assertFalse(self.erros))
        self.page.set_viewport_size({"width": 1366, "height": 768})
        self.montar(SERIES)

    def montar(self, series):
        self.page.evaluate("(f) => { SERIES = eval(f)(); CARRINHO = {}; sincronizarIncl(); pintarTabela(); psAbrir('cx2', true) }", series)

    def linhas(self):
        return self.page.evaluate("[...document.querySelectorAll('#tab tr[id]:not(#ft_cx tr)')].filter(r => r.offsetHeight).map(r => r.id)")

    def marcadas(self):
        return self.page.evaluate("SERIES.map((s, i) => noCarrinho(s) ? i : -1).filter(i => i >= 0)")

    def test_cada_filtro_esconde_e_todos_somam(self):
        p = self.page
        self.assertEqual(p.locator("#ft_n").inner_text(), "8 série(s)")
        p.fill("#ft_pac", "joao")
        self.assertEqual(self.linhas(), ["linha_7"])
        p.fill("#ft_pac", "0002")
        self.assertEqual(self.linhas(), ["linha_6"])
        p.fill("#ft_pac", "fantoma")
        p.select_option("#ft_mod", "RM")
        self.assertEqual(self.linhas(), ["linha_6"])
        self.assertEqual(p.locator("#ft_n").inner_text(), "1 de 8 séries")
        p.fill("#ft_desc", "POS")
        self.assertEqual(self.linhas(), ["linha_6"])
        p.select_option("#ft_sit", "livre")
        self.assertEqual(self.linhas(), ["ft_vazio"])
        p.locator("#ft_limpar").click()
        self.assertEqual(self.linhas(), ["linha_0", "linha_1", "ciclo_0", "linha_6", "linha_7"])
        self.assertEqual(p.evaluate("document.activeElement.id"), "ft_pac")

    def test_cada_filtro_mora_embaixo_do_nome_da_sua_coluna(self):
        p = self.page
        for largura in (1366, 1920):
            p.set_viewport_size({"width": largura, "height": 900})
            p.wait_for_timeout(200)
            fora = p.evaluate("""() => {
              const caixa = x => x.getBoundingClientRect(), t = el('tab');
              return ['ft_pac', 'ft_data', 'ft_mod', 'ft_desc', 'ft_sit'].map((id, k) => {
                const f = el(id), c = f.closest('td'), th = el(['ft_h_pac', 'ft_h_data', 'ft_h_mod', 'ft_h_desc', 'ft_h_sit'][k]);
                const a = caixa(c), b = caixa(th), i = caixa(f), linha = caixa(el('linha_0').cells[[0, 1, 2, 5, 7][k]]);
                return {id, dentro: !!f.closest('#tab thead'), esq: Math.abs(a.left - b.left), larg: Math.abs(a.width - b.width),
                        corpo: Math.abs(a.left - linha.left), sobra: a.width - i.width, texto: th.textContent,
                        abaixo: a.top - b.bottom}; }) }""")
            self.assertEqual([x["texto"] for x in fora], ["Paciente", "Data", "Modalidade", "Descrição", "Situação"])
            for x in fora:
                self.assertTrue(x["dentro"], x)
                self.assertLess(max(x["esq"], x["larg"], abs(x["abaixo"])), 2, x)
                self.assertLess(x["corpo"], 4, x)
                self.assertTrue(0 <= x["sobra"] <= 16, x)

    def test_a_tabela_cabe_e_as_acoes_aparecem(self):
        p = self.page
        for largura in (1366, 1920):
            p.set_viewport_size({"width": largura, "height": 900})
            p.wait_for_timeout(200)
            m = p.evaluate("""() => { const r = document.querySelector('.tab-rola').getBoundingClientRect(), t = el('tab');
              const b = [...t.querySelectorAll('td.acoes button, td.modo button, #ft_limpar')].filter(x => x.offsetWidth).map(x => x.getBoundingClientRect());
              return {n: b.length, sobra: t.scrollWidth - t.clientWidth, fora: b.filter(x => x.left < r.left - 1 || x.right > r.right + 1).length} }""")
            self.assertGreater(m["n"], 8)
            self.assertLessEqual(m["sobra"], 0, (largura, m))
            self.assertEqual(m["fora"], 0, (largura, m))

    def test_data_num_botao_so_que_abre_inicio_e_fim(self):
        p, bt, cx = self.page, self.page.locator("#ft_data"), self.page.locator("#ft_per")
        self.assertEqual(bt.inner_text(), "Todas")
        self.assertFalse(cx.is_visible())
        bt.focus()
        p.keyboard.press("Enter")
        self.assertTrue(cx.is_visible())
        self.assertEqual(p.evaluate("document.activeElement.id"), "ft_de")
        p.fill("#ft_de", "2026-11-02")
        p.fill("#ft_ate", "2026-11-02")
        self.assertEqual(self.linhas(), ["linha_6"], "o próprio dia entra no período")
        p.keyboard.press("Escape")
        self.assertFalse(cx.is_visible())
        self.assertEqual(p.evaluate("document.activeElement.id"), "ft_data")
        self.assertEqual(bt.inner_text().split(), ["02/11/2026", "02/11/2026"])
        bt.click()
        p.locator("#cx2_tit").dispatch_event("pointerdown")
        self.assertFalse(cx.is_visible(), "clicar fora fecha")
        p.locator("#ft_limpar").click()
        self.assertEqual(bt.inner_text(), "Todas")

    def test_data_gravada_com_pontos(self):
        p = self.page
        p.evaluate("SERIES[7].date = '2026.10.20'; pintarTabela()")
        self.periodo("2026-10-01", "2026-10-31")
        self.assertEqual(self.linhas(), ["linha_7"])

    def periodo(self, de, ate):
        self.page.evaluate("ftPeriodo(true)")
        self.page.fill("#ft_de", de)
        self.page.fill("#ft_ate", ate)
        self.page.evaluate("ftPeriodo(false)")

    def test_periodo_de_datas(self):
        p = self.page
        self.periodo("2026-11-02", "2026-12-14")
        self.assertEqual(self.linhas(), ["linha_6"])
        self.periodo("2026-11-02", "")
        self.assertEqual(self.linhas(), ["linha_0", "linha_1", "ciclo_0", "linha_6"], "série sem data não entra em período")

    def test_as_listas_so_tem_o_que_existe(self):
        self.assertEqual(self.page.locator("#ft_mod option").evaluate_all("o => o.map(x => x.value)"), ["", "RM", "TC"])
        self.assertEqual(self.page.locator("#ft_sit option").evaluate_all("o => o.map(x => x.value)"),
                         ["", "já segmentada", "já tem um RTSTRUCT na pasta", "livre"])

    def test_filtro_nao_mexe_no_que_esta_marcado(self):
        p = self.page
        p.evaluate("alternar(0); alternar(3)")
        self.assertEqual(self.marcadas(), [0, 3])
        p.select_option("#ft_mod", "RM")
        self.assertEqual(self.marcadas(), [0, 3])
        nota = p.locator("#ft_nota")
        self.assertIn("2 série(s) selecionada(s) estão escondidas", nota.inner_text())
        p.locator("#cartsel").click()
        self.assertEqual(self.marcadas(), [0, 3, 6])
        self.assertIn("só as que aparecem", p.locator("#cartmsg").inner_text())
        nota.locator("button").click()
        self.assertFalse(nota.is_visible())
        self.assertIn("linha_0", self.linhas())
        self.assertNotIn("linha_7", self.linhas())
        p.fill("#ft_pac", "0002")
        p.locator("#cartesv").click()
        self.assertEqual(self.marcadas(), [0, 3], "desmarcar com filtro só vale para as que aparecem")

    def test_selecionar_com_filtro_nao_leva_fase_de_grupo_fechado(self):
        p = self.page
        p.fill("#ft_pac", "0001")
        p.locator("#cartsel").click()
        self.assertEqual(self.marcadas(), [0, 1])
        self.assertIn("4 fase(s) do 4D recolhido ficaram de fora", p.locator("#cartmsg").inner_text())
        self.assertTrue(p.locator("#cartsel").is_disabled(), "não sobra nada à vista para selecionar")
        p.locator("#ciclo_0 .ciclo-bt").click()
        p.locator("#cartsel").click()
        self.assertEqual(self.marcadas(), [0, 1, 2, 3, 4, 5])
        self.assertNotIn("ficaram de fora", p.locator("#cartmsg").inner_text())

    def test_a_contagem_do_botao_nao_fica_velha_na_tela(self):
        p, msg = self.page, self.page.locator("#cartmsg")
        for depois in ("ftLimpar()", "alternar(7)", "esvaziarSelecao()", "document.getElementById('ft_desc').value='av';"
                       "document.getElementById('ft_desc').dispatchEvent(new Event('input',{bubbles:true}))"):
            p.evaluate("ftLimpar(); esvaziarSelecao()")
            p.fill("#ft_pac", "fantoma")
            p.locator("#cartsel").click()
            self.assertIn("selecionada(s)", msg.inner_text())
            p.evaluate("() => { %s }" % depois)
            self.assertEqual(msg.inner_text(), "", depois)
        p.evaluate("cartMsg('falha do servidor', false); ftLimpar()")
        self.assertEqual(msg.inner_text(), "falha do servidor", "aviso de erro não some com o filtro")

    def test_serie_mostrada_continua_a_vista_ate_o_filtro_mudar(self):
        p = self.page
        p.evaluate("alternar(7)")
        p.select_option("#ft_mod", "RM")
        p.locator("#ft_nota button").click()
        self.assertEqual(self.linhas(), ["linha_6", "linha_7"])
        self.assertEqual(p.locator("#ft_n").inner_text(), "2 de 8 séries")
        p.evaluate("alternar(7)")
        self.assertEqual(self.linhas(), ["linha_6", "linha_7"])
        p.fill("#ft_pac", "0")
        self.assertEqual(self.linhas(), ["linha_6"])

    def test_painel_aberto_some_com_a_sua_serie(self):
        p = self.page
        p.evaluate("alternar(7); escolhaDe(SERIES[7]).modo = 'perso'; pintarTabela()")
        self.assertIn("perso_7", self.linhas())
        p.fill("#ft_pac", "0002")
        self.assertEqual(self.linhas(), ["linha_6"])

    def test_parcial_entra_no_filtro_de_situacao(self):
        p = self.page
        p.evaluate("SERIES[6].faltou = ['Heart_ai']; pintarTabela()")
        p.select_option("#ft_sit", "Parcial")
        self.assertEqual(self.linhas(), ["linha_6"])

    def test_recomendada_vem_primeiro_mesmo_chegando_depois(self):
        self.page.evaluate("SERIES = [SERIES[1], SERIES[2], SERIES[3], SERIES[4], SERIES[0]]; sincronizarIncl(); pintarTabela()")
        self.assertEqual(self.linhas(), ["linha_4", "linha_0", "ciclo_0"])

    def test_pasta_com_varios_exames_nao_seleciona_as_fases_sozinha(self):
        self.page.evaluate("VISTAS = {}; CARRINHO = {}; _ltSelecionarNovas(false); sincronizarIncl(); pintarTabela()")
        self.assertFalse({2, 3, 4, 5} & set(self.marcadas()))
        self.assertIn(0, self.marcadas())

    def test_digitar_enquanto_chegam_series_nao_perde_o_campo(self):
        p = self.page
        p.locator("#ft_pac").press_sequentially("jo")
        p.evaluate("pintarTabela()")
        p.keyboard.type("ao")
        self.assertEqual(p.locator("#ft_pac").input_value(), "joao")
        self.assertEqual(self.linhas(), ["linha_7"])

    def test_sem_filtro_a_selecao_e_a_de_sempre(self):
        self.page.locator("#cartsel").click()
        self.assertEqual(self.marcadas(), list(range(8)))
        self.assertFalse(self.page.locator("#ft_nota").is_visible())
        self.page.locator("#cartesv").click()
        self.assertEqual(self.marcadas(), [])

    def test_fases_do_4d_recolhidas_numa_linha_que_abre(self):
        p, bt = self.page, self.page.locator("#ciclo_0 .ciclo-bt")
        self.assertEqual(self.linhas(), ["linha_0", "linha_1", "ciclo_0", "linha_6", "linha_7"])
        self.assertIn("4D respiratório: 4 fases", bt.inner_text())
        self.assertIn("média das fases do 4D", p.locator("#linha_1").inner_text())
        self.assertIn("recom", p.locator("#linha_0").get_attribute("class"))
        bt.focus()
        p.keyboard.press("Enter")
        self.assertEqual(bt.get_attribute("aria-expanded"), "true")
        self.assertEqual(self.linhas(), ["linha_0", "linha_1", "ciclo_0", "linha_3", "linha_5", "linha_4", "linha_2",
                                         "linha_6", "linha_7"])
        p.evaluate("alternar(3)")
        self.assertIn("linha_3", self.linhas(), "marcar uma fase não recolhe o grupo")
        p.locator("#ciclo_0 .ciclo-bt").click()
        self.assertIn("1 selecionada(s)", p.locator("#ciclo_0").inner_text())

    def test_procurar_uma_fase_abre_o_grupo(self):
        self.page.fill("#ft_desc", "ph 20")
        self.assertEqual(self.linhas(), ["ciclo_0", "linha_4"])
        self.assertIn("4D respiratório: 1 de 4 fases", self.page.locator("#ciclo_0").inner_text())

    def test_presos_ao_rolar_e_sem_rolar_a_pagina_de_lado(self):
        p = self.page
        self.montar("() => { const a = (%s)(); return Array.from({length:40}, (_, i) => Object.assign({}, a[7], "
                    "{uid:'U'+i, pasta:'P'+i, estudo:'E'+i})) }" % SERIES)
        p.evaluate("document.getElementById('linha_25').scrollIntoView({block:'center'})")
        p.wait_for_timeout(200)
        topo = p.evaluate("""() => { const y = x => x.getBoundingClientRect(), b = y(el('ft_linha'));
          return {nomes: y(el('ft_nomes')).top, fim: b.bottom, vis: el('ft_pac').contains(document.elementFromPoint(y(el('ft_pac')).left + 9, y(el('ft_pac')).top + 9))} }""")
        self.assertTrue(40 <= topo["nomes"] < 90 and topo["fim"] < 190 and topo["vis"], topo)
        larg = p.evaluate("""() => { const a = [...el('ft_linha').cells].slice(0, 8), b = [...el('linha_25').cells];
          return Math.max(...a.map((c, i) => Math.abs(c.getBoundingClientRect().left - b[i].getBoundingClientRect().left))) }""")
        self.assertLess(larg, 4)
        self.assertLessEqual(p.evaluate("document.documentElement.scrollWidth"), 1366)

    def test_quinhentas_series(self):
        p = self.page
        self.montar("() => { const a = (%s)(); return Array.from({length:500}, (_, i) => Object.assign({}, a[i %% 2 ? 6 : 7], "
                    "{uid:'U'+i, pasta:'P'+i, estudo:'E'+i})) }" % SERIES)
        gasto = p.evaluate("() => { const t = performance.now(); pintarTabela(); void document.body.offsetHeight; return performance.now() - t }")
        self.assertLess(gasto, 8000)
        p.fill("#ft_desc", "cranio")
        p.wait_for_function("document.getElementById('ft_n').textContent.startsWith('250 ')")

    def test_nova_busca_limpa_os_filtros(self):
        p = self.page
        p.fill("#ft_pac", "joao")

        p.evaluate("""() => { const antes = window.uiCarregarImagens; LT_CARREGAR = null; let o;
          window.uiCarregarImagens = (cx, op) => { o = op; return {parar(){}, pasta(){ return '' }, abrir(){}, recolher(){}} };
          try{ carregarComumLote(); o.aoIniciar() } finally { window.uiCarregarImagens = antes } }""")
        self.assertEqual(p.locator("#ft_pac").input_value(), "")
        self.assertEqual(p.locator("#ft_n").inner_text(), "8 série(s)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
