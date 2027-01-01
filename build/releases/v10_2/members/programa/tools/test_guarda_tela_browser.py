"""A escolha que o Watcher prepara tem a mesma assinatura da que a tela manda, com a página de verdade. Sem rede e sem exame."""
import os
import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import radai_batch as lote
import radai_guarda as guarda
import radai_menu
import radai_review
import radai_rodadas

CAMPOS = ("modo", "protocolos", "tasks", "tasks_marcadas")


class DaTela(unittest.TestCase):
    def test_cada_protocolo_preparado_e_o_que_a_tela_pede(self):
        from playwright.sync_api import sync_playwright
        opcoes = {m: lote.opcoes_da_tela(m) for m in ("CT", "MR")}
        html = radai_review.aplicar(radai_menu.aplicar(lote._pagina(), "lote"))

        def servir(rota):
            url = urlparse(rota.request.url)
            if url.path == "/lote":
                return rota.fulfill(content_type="text/html; charset=utf-8", body=html)
            if url.path == "/api/lote/opcoes":
                return rota.fulfill(json=opcoes[parse_qs(url.query)["modalidade"][0]])
            return rota.fulfill(json={}) if url.path.startswith("/api/") else rota.fulfill(status=404)
        casos = [("CT", p["cod"]) for n in (3,) for p in radai_rodadas.passos_da_rodada(
            n, "CT", ("cranio", "cabeca_pescoco", "torax", "abdome", "pelve"), "pelve", True)]
        casos += [("MR", p["cod"]) for p in radai_rodadas.passos_da_rodada(3, "MR", ("abdome",), base_rm=("coluna", "figado"))]
        casos = [(m, c) for m, c in casos if c in {p["cod"] for p in opcoes[m]["protocolos"] if p.get("disponivel") is not False}]
        self.assertGreater(len(casos), 5)
        with sync_playwright() as pw:
            navegador = pw.chromium.launch(executable_path=os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE"), timeout=30000)
            try:
                pagina = navegador.new_page(locale="pt-BR")
                pagina.route("**/*", servir)
                pagina.goto("http://fixture.test/lote", wait_until="load", timeout=40000)
                pagina.wait_for_function("window.OPC && OPC.CT && OPC.MR", timeout=40000)
                diferentes = []
                for modalidade, cod in casos:
                    tela = pagina.evaluate("""([m, cod]) => {
                        SERIES=[{pasta:'C:/FANTOMA',uid:'2.25.84001',curto:'84001',nome:'Fantoma',modalidade:m,cortes:96,date:'20261124',
                          desc:'fantoma',espessura_mm:2,topo:'',estudo:'F',n:1,numero:1,situacao:'livre'}];
                        ESCOLHA={}; porNoCarrinho(SERIES[0], true);
                        var e=escolhaDe(SERIES[0]); e.modo='perso'; ligarProtocolo(SERIES[0], e, cod, true);
                        return payloadDaSerie(SERIES[0]);
                    }""", [modalidade, cod])
                    serie = dict(uid="2.25.84001", pasta="C:/FANTOMA", modalidade=modalidade, modo="perso", protocolos=[cod], tasks={},
                                 tasks_marcadas=[])
                    if guarda.assinatura_da_escolha(tela) != guarda.assinatura_da_escolha(serie):
                        nossa = guarda.como_a_tela(serie)
                        diferentes.append((cod, {k: (tela.get(k), nossa.get(k)) for k in CAMPOS if tela.get(k) != nossa.get(k)},
                                           {k: v for k, v in tela.items() if k not in nossa}))
                self.assertEqual(diferentes, [])
            finally:
                navegador.close()


if __name__ == "__main__":
    unittest.main()
