"""O aviso das estações: a presença nasce com o turno, sai com ele e só é apagada por outra estação quando velha."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
_ACERVO_TESTE = tempfile.TemporaryDirectory(prefix="radai_estacoes_")
os.environ["RADAI_CALIB_DIR"] = _ACERVO_TESTE.name
import radai_overnight as O


def presenca(raiz, nome, aberto_h=0.0, sinal_min=0.0, texto=None, **campos):
    p = Path(raiz) / O.PASTA_DE_PRESENCA / (nome + ".json")
    p.parent.mkdir(parents=True, exist_ok=True)
    dado = {"maquina": nome, **campos}
    if aberto_h:
        dado["turno_desde"] = time.time() - aberto_h * 3600
    p.write_text(json.dumps(dado) if texto is None else texto, encoding="utf-8")
    t = time.time() - sinal_min * 60
    os.utime(p, (t, t))
    return p


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="radai_estacoes_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.raiz = self.tmp / "exames" / "2026"
        self.raiz.mkdir(parents=True)

    def pedido(self, *raizes, estacoes=()):
        return {"raizes": [str(r) for r in raizes or (self.raiz,)], "maquina": "EU", "estacoes": list(estacoes)}

    def ver(self, *raizes):
        return {m["maquina"]: m for m in O.estacoes_na_pasta(self.pedido(*raizes))["estacoes"]}


class Consulta(Base):
    def test_diz_quem_roda_e_deixa_a_propria_de_fora(self):
        presenca(self.raiz, "EU", 1)
        presenca(self.raiz, "SALA_B", 2)
        presenca(self.raiz.parent, "SALA_C", 3)
        v = self.ver()
        self.assertEqual(sorted(v), ["SALA_B", "SALA_C"])
        self.assertFalse(any(m["confirmar"] or m["parada"] for m in v.values()))

    def test_so_pergunta_depois_de_24_h_e_sem_sinal(self):
        presenca(self.raiz, "LONGA_E_VIVA", 40)
        presenca(self.raiz, "CALADA_HA_POUCO", 5, sinal_min=60)
        presenca(self.raiz, "RESQUICIO", 30, sinal_min=60)
        presenca(self.raiz, "DE_VERSAO_ANTIGA", sinal_min=60 * 25)
        presenca(self.raiz, "ILEGIVEL", sinal_min=60 * 25, texto="{quebr")
        self.assertEqual({n for n, m in self.ver().items() if m["confirmar"]},
                         {"RESQUICIO", "DE_VERSAO_ANTIGA", "ILEGIVEL"})

    def test_pasta_fora_do_ar_e_pasta_na_nuvem_sao_ditas(self):
        import radai_archive
        fora = self.tmp / "nao_existe"
        self.assertEqual(O.estacoes_na_pasta(self.pedido(fora))["sem_acesso"], [str(fora)])
        presenca(self.raiz, "SALA_B", 2)
        with patch.object(radai_archive, "em_pasta_sincronizada", return_value=(True, "teste")):
            r = O.estacoes_na_pasta(self.pedido())
        self.assertEqual((r["estacoes"], r["nuvem"]), ([], [str(self.raiz)]))


class Limpeza(Base):
    def test_so_apaga_a_velha_que_o_operador_confirmou(self):
        velha, outra = presenca(self.raiz, "VELHA", 30, 60), presenca(self.raiz, "OUTRA", 30, 60)
        viva = presenca(self.raiz, "VIVA", 30)
        r = O.limpar_estacoes(self.pedido(estacoes=["VELHA", "VIVA"]))
        self.assertEqual(r["limpas"], ["VELHA"])
        self.assertEqual([velha.exists(), outra.exists(), viva.exists()], [False, True, True])
        self.assertEqual(sorted(m["maquina"] for m in r["estacoes"]), ["OUTRA", "VIVA"])

    def test_a_exclusao_nao_sai_da_pasta_de_presenca(self):
        alheio = self.raiz / "RS.json"
        alheio.write_text("{}", encoding="utf-8")
        self.assertEqual(O.retirar_presencas([str(alheio)]), [])
        self.assertTrue(alheio.exists())

    def test_servidor_fora_do_ar_conserva_a_pendencia(self):
        self.assertEqual(O.retirar_presencas([str(self.tmp / "fora" / O.PASTA_DE_PRESENCA / "EU.json")]), [])

    def test_o_filho_apaga_e_leva_a_pasta_vazia(self):
        p = presenca(self.raiz, "EU", 1)
        self.assertEqual(O.retirar_em_processo([str(p)], 30), [str(p)])
        self.assertFalse(p.parent.exists())


class Turno(Base):
    @classmethod
    def setUpClass(cls):
        import test_overnight
        tmp = tempfile.TemporaryDirectory(prefix="radai_estacao_", ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        cls.w = test_overnight._vigia_da_noite(tmp.name, tmp.name)
        cls.w.wlog = lambda *_a, **_k: None
        cls.livro = cls.w.CACHE_DIR / "presenca.json"
        assert str(cls.livro).startswith(tmp.name)

    def setUp(self):
        super().setUp()
        self.w._PRESENCAS.clear()
        self.w.ENCERRANDO.clear()
        self.w.ROOT_DO_TURNO.clear()
        self.w.STATE.update(overnight=False, overnight_desde=0.0, ligado=False)
        self.arquivo = self.raiz / O.PASTA_DE_PRESENCA / "PC_NOITE.json"

    def abrir(self):
        with self.w.LOCK:
            self.w.STATE.update(overnight=True, overnight_desde=time.time(), ligado=True, paused=False)
        self.w.ROOT_DO_TURNO.update(root=str(self.raiz), roots=[str(self.raiz)])
        self.w.salvar_status()

    def espera_sumir(self):
        fim = time.time() + 20
        while self.arquivo.exists() and time.time() < fim:
            time.sleep(.05)
        self.assertFalse(self.arquivo.exists())

    def test_nasce_com_o_turno_e_sai_ao_encerrar(self):
        self.abrir()
        dado = json.loads(self.arquivo.read_text(encoding="utf-8"))
        self.assertAlmostEqual(dado["turno_desde"], time.time(), delta=30)
        self.assertEqual(json.loads(self.livro.read_text(encoding="utf-8")), [str(self.arquivo)])
        self.w.overnight_encerrar()
        self.espera_sumir()
        self.w.salvar_status()
        self.assertFalse(self.arquivo.exists())

    def test_fechar_o_programa_apaga_antes_de_sair(self):
        self.abrir()
        self.w.ENCERRANDO.set()
        self.addCleanup(self.w.ENCERRANDO.clear)
        self.w._retirar_presencas(prazo=20, fechando=True)
        self.assertFalse(self.arquivo.exists())
        self.assertEqual(json.loads(self.livro.read_text(encoding="utf-8")), [])

    def test_pasta_de_rede_e_apagada_por_um_filho(self):
        self.abrir()
        with patch.object(self.w, "_local_sem_redirecao", return_value=False), \
                patch.object(O, "retirar_em_processo", return_value=[]) as filho:
            self.w._retirar_presencas(prazo=3, fechando=True)
        filho.assert_called_once_with([str(self.arquivo)], 3)
        self.assertEqual(json.loads(self.livro.read_text(encoding="utf-8")), [str(self.arquivo)])

    def test_a_queda_e_limpa_na_proxima_abertura(self):
        self.abrir()
        self.w._PRESENCAS.clear()
        self.w.STATE["overnight"] = False
        self.w._retirar_presencas_da_sessao_anterior()
        self.espera_sumir()

    def test_o_turno_em_curso_nao_perde_a_propria_presenca(self):
        self.abrir()
        self.w._retirar_presencas()
        self.assertTrue(self.arquivo.exists())

    def test_gravacao_atrasada_nao_ressuscita_a_presenca(self):
        self.abrir()
        original = self.w._pastas_de_status

        def encerrou_no_meio(parar=None):
            destinos = original(parar)
            self.w.STATE.update(overnight=False, overnight_desde=0.0)
            return destinos
        with patch.object(self.w, "_pastas_de_status", encerrou_no_meio):
            self.w._gravar_status(lambda: False)
        self.espera_sumir()


class Rota(Base):
    def pedir(self, corpo, limpar=False):
        import asyncio
        import radai_consulta_isolada as C
        from starlette.requests import Request

        async def rodar():
            async def receber():
                await asyncio.Event().wait()
            pedido = Request({"type": "http", "method": "POST", "headers": [], "path": "/", "query_string": b""}, receber)
            return await C.consultar_estacoes(pedido, corpo, "EU", limpar)
        return asyncio.run(rodar())

    def test_consulta_e_limpeza_no_processo_isolado(self):
        presenca(self.raiz, "VELHA", 30, 60)
        corpo = {"raizes": [str(self.raiz)], "estacoes": ["VELHA"]}
        r = self.pedir(corpo)
        self.assertTrue(r["ok"], r)
        self.assertEqual([(m["maquina"], m["confirmar"]) for m in r["estacoes"]], [("VELHA", True)])
        r = self.pedir(corpo, limpar=True)
        self.assertEqual((r["limpas"], r["estacoes"]), (["VELHA"], []))

    def test_pedido_malformado_nao_derruba(self):
        for corpo in (None, [], {"raizes": "Z:"}, {"raizes": ["relativa", None]}):
            self.assertEqual(self.pedir(corpo)["estacoes"], [])


class Popup(unittest.TestCase):
    def test_o_popup_avisa_e_so_pergunta_do_resquicio(self):
        try:
            from playwright.sync_api import sync_playwright
            import test_editor_cursor_ia_browser as ui
        except ImportError:
            self.skipTest("sem Playwright")
        import radai_batch as B
        agora = time.time()
        base = dict(raiz="Z:\\exames", muda_min=0.2, parada=False, confirmar=False, turno_desde=agora - 3600)
        viva = dict(base, maquina="SALA_B")
        velha = dict(base, maquina="<b>SALA_C", turno_desde=agora - 30 * 3600, muda_min=600, parada=True, confirmar=True)
        respostas = {"/api/overnight/estacoes": dict(ok=True, estacoes=[viva, velha], nuvem=[], sem_acesso=[]),
                     "/api/overnight/estacoes/limpar": dict(ok=True, estacoes=[viva], limpas=["<b>SALA_C"])}
        pedidos = []

        def responder(rota):
            caminho = "/" + rota.request.url.split("/", 3)[3]
            if rota.request.resource_type == "script":
                return rota.fulfill(content_type="text/javascript", body="")
            if caminho == "/":
                return rota.fulfill(content_type="text/html", body=B.pagina_vigia())
            pedidos.append((caminho, rota.request.post_data_json if rota.request.post_data else None))
            if caminho == "/api/config":
                return rota.fulfill(json=dict(valores=dict(ROOT="Z:\\exames")))
            return rota.fulfill(json=respostas.get(caminho, {}))
        with sync_playwright() as pw:
            nav = pw.chromium.launch(executable_path=ui._chromium(), headless=True)
            p = nav.new_page()
            erros = []
            p.on("pageerror", lambda e: erros.append(str(e)))
            p.route("**/*", responder)
            p.goto("http://suite.invalid/")
            p.evaluate("folhaOvernight()")
            caixa = p.locator(".ui-pnl #ov_estacoes")
            caixa.locator(".ov-est").first.wait_for()
            texto = caixa.inner_text()
            self.assertIn("SALA_B", texto)
            self.assertIn("<b>SALA_C", texto)
            self.assertIn("há mais de 24 horas", texto)
            self.assertEqual(caixa.locator("button").count(), 2)
            consultas = [c for c in pedidos if c[0] == "/api/overnight/estacoes"]
            self.assertEqual(consultas, [("/api/overnight/estacoes", {"raizes": ["Z:\\exames"]})])
            self.assertFalse([c for c in pedidos if c[0] == "/api/lote/conferir_pasta"])
            caixa.locator("button").nth(1).click()
            p.wait_for_function("!document.querySelector('.ui-pnl #ov_estacoes button')")
            self.assertEqual(pedidos[-1], ("/api/overnight/estacoes/limpar",
                                           {"raizes": ["Z:\\exames"], "estacoes": ["<b>SALA_C"]}))
            self.assertNotIn("SALA_C", caixa.inner_text())
            respostas["/api/overnight/estacoes"] = dict(ok=True, estacoes=[], nuvem=[], sem_acesso=[])
            p.fill(".ui-pnl #ov_root", "Z:\\outra")
            p.wait_for_function("document.querySelector('.ui-pnl #ov_estacoes').textContent.includes('Nenhuma outra')")
            p.fill(".ui-pnl #ov_root", "")
            self.assertTrue(caixa.is_hidden())
            self.assertEqual(erros, [])
            nav.close()


if __name__ == "__main__":
    unittest.main()
