"""A sugestão do código ao lado do que o médico já desenhou: montar.py grava, a Forja mostra, e nada do desenho dele muda. Dados de mentira."""
import sys
sys.stdout.reconfigure(encoding="utf-8")

import argparse
import concurrent.futures as cf
import contextlib
import io
import os
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import test_forge_bancada as base
from forge_servidor import Forge, Servidor, criar_handler, gravar_json, ler_json

np, nib = base.np, base.nib
PID, EID = "ctv_reto_masculino", "ctv_reto"
FOTO = Path(os.environ.get("FOTO_SUGESTAO") or Path(tempfile.gettempdir()) / "forge_sugestao.png")


def bola(centro, raios):
    g = np.indices(base.Preparo.FORMA)
    return (sum(((e - c) / r) ** 2 for e, c, r in zip(g, centro, raios)) <= 1).astype(np.uint8)



VELHO, DELE, NOVO = bola((30, 18, 28), (9, 6, 14)), bola((30, 19, 28), (10, 7, 14)), bola((31, 18, 29), (11, 7, 14))


class ComPreparo(unittest.TestCase):
    FORMA, AFF = base.Preparo.FORMA, base.Preparo.AFF
    nii, caixa, pelve, rodar = base.Preparo.nii, base.Preparo.caixa, base.Preparo.pelve, base.Preparo.rodar

    def setUp(self):
        base.Preparo.setUp(self)
        hu = np.full(self.FORMA, -100, np.int16)
        hu[self.caixa((25, 35), (5, 12), (20, 45)) + self.caixa((5, 15), (10, 30), (10, 45)) + self.caixa((45, 55), (10, 30), (10, 45)) > 0] = 500
        hu[self.caixa((22, 38), (25, 38), (12, 25)) > 0], hu[self.caixa((27, 33), (14, 20), (10, 50)) > 0] = 10, 45
        self.nii(hu, self.acervo / "s1/ct.nii.gz")
        for s in ("s1", "s2"):
            self.pelve(s, VELHO)
        self.rodar()
        self.forge = Forge(dict(dados=self.dados, revisor="T"))
        self.casos = {c["original"]: c["id"] for c in self.forge.projeto(PID)["casos"]}
        self.caso = self.dados / f"projetos/{PID}/casos" / self.casos["s1"]

    def salvar(self, m, status="rascunho", passos=()):
        import json
        ab = self.forge.abrir_caso(PID, self.casos["s1"], EID)
        local = m[tuple(slice(a, b) for a, b in ab["meta"]["caixa"])]
        self.forge.salvar(PID, self.casos["s1"], local.tobytes(order="F") + json.dumps(dict(passos=list(passos))).encode(), status, base.da_tela(ab, EID), EID, ab["meta"]["caixa"])

    def do_medico(self):
        """Tudo o que é dele, ou de que o desenho dele partiu, byte a byte."""
        return {p.relative_to(self.caso): p.read_bytes() for d in ("rascunho", "revisao", "historico", "automatico") for p in (self.caso / d).rglob("*") if p.is_file()}

    def marca(self, sid="s1"):
        proj = self.forge.projeto(PID)
        c = next(c for c in proj["casos"] if c["original"] == sid)
        return self.forge.estados_dos_casos(proj, [c])[0]["estruturas"][EID].get("sugestao")

    def refazer(self):
        import montar
        a = argparse.Namespace(dados=self.dados, plano=self.plano, acervo=self.acervo, preparo=self.preparo, so=None, refazer=PID, suite=None, ids=None, processos=1, revisor="T")
        texto = io.StringIO()
        with patch.object(montar.cf, "ProcessPoolExecutor", cf.ThreadPoolExecutor), contextlib.redirect_stdout(texto):
            montar.main(a)
        return texto.getvalue()


class Sugestao(ComPreparo):
    def test_ao_lado_do_desenho(self):
        self.salvar(DELE)
        self.rodar()

        self.assertIsNone(self.marca())
        self.assertEqual(list((self.caso / "sugestao").glob("*.nii.gz")), [])
        antes = self.do_medico()
        for s in ("s1", "s2"):
            self.pelve(s, NOVO)
        texto = self.refazer()
        self.assertEqual(self.do_medico(), antes)
        ficha = ler_json(self.caso / f"sugestao/ficha_{EID}.json")
        np.testing.assert_array_equal(np.asarray(nib.load(str(self.caso / "sugestao" / ficha["arquivo"])).dataobj), NOVO)
        ml, k = 8 / 1000, ficha["acordo"]
        self.assertAlmostEqual(k["dice"], 2 * int((NOVO & DELE).sum()) / int(NOVO.sum() + DELE.sum()), places=4)
        self.assertAlmostEqual(k["acrescenta_ml"], int((NOVO & ~DELE & 1).sum()) * ml, places=1)
        self.assertAlmostEqual(k["tira_ml"], int((DELE & ~NOVO & 1).sum()) * ml, places=1)
        self.assertRegex(texto, r"1/2 s1: CTV de reto: acordo 0,\d\d, acrescenta \d+,\d mL, tira \d+,\d mL")
        self.assertRegex(texto, r"2/2 s2: rascunho, sem desenho dele: CTV de reto")

        s2 = self.dados / f"projetos/{PID}/casos" / self.casos["s2"]
        np.testing.assert_array_equal(np.asarray(nib.load(str(next((s2 / "automatico").glob("CTV*.nii.gz")))).dataobj), NOVO)
        self.assertFalse((s2 / "sugestao").exists())
        self.assertEqual(self.marca()["dice"], k["dice"])
        self.assertIsNone(self.marca("s2"))

        nomes = zipfile.ZipFile(io.BytesIO(self.forge.pacote_do_caso(PID, self.casos["s1"]))).namelist()
        self.assertEqual([n for n in nomes if "SUGESTAO" in n], ["sugestao_do_codigo/CTV_de_reto_SUGESTAO_DO_CODIGO.nii.gz", "sugestao_do_codigo/CTV_de_reto_SUGESTAO_DO_CODIGO.json"])
        self.assertIn("CTV_de_reto_rascunho.nii.gz", nomes)

        meio = DELE.copy()
        meio[: DELE.shape[0] // 2] = NOVO[: DELE.shape[0] // 2]
        self.salvar(meio)
        self.assertAlmostEqual(self.marca()["dice"], 2 * int((NOVO & meio).sum()) / int(NOVO.sum() + meio.sum()), places=4)
        self.refazer()
        self.assertIsNotNone(self.marca())

        self.forge.dispensar_sugestao(PID, self.casos["s1"], EID, ficha["sha256"])
        self.assertIsNone(self.marca())
        self.refazer()
        self.assertIsNone(self.marca())

        self.salvar(DELE | NOVO, "revisado", [dict(op="sugestao", plano="axial", cortes=[28, 28], incluidos=9, retirados=0, sugestao=ficha["sha256"], minuto=1)])
        self.assertIsNone(self.marca())
        dele = ler_json(next((self.caso / "revisao").glob("ficha*.json")))
        self.assertEqual(dele["do_codigo"], [dict(plano="axial", cortes=[28, 28], incluidos=9, retirados=0, sugestao=ficha["sha256"])])
        antes = self.do_medico()
        self.refazer()
        self.assertIsNone(self.marca())
        self.assertEqual(self.do_medico(), antes)

        self.pelve("s1", VELHO | NOVO)
        self.refazer()
        self.assertIsNotNone(self.marca())
        self.assertEqual(self.do_medico(), antes)


class NaTela(ComPreparo):
    def test_faixa_e_camada(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("sem Playwright nesta máquina")
        from test_editor_cursor_ia_browser import _chromium
        self.salvar(DELE)
        self.pelve("s1", NOVO)
        self.rodar()
        srv, erros = Servidor(("127.0.0.1", 0), criar_handler(self.forge)), []
        self.assertNotIn(srv.server_address[1], (8777, 8795))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        with sync_playwright() as pw:
            nav = pw.chromium.launch(executable_path=_chromium())
            try:
                p = nav.new_page(viewport=dict(width=1500, height=900))
                p.set_default_timeout(60000)
                p.on("pageerror", lambda e: erros.append(str(e)))
                url = f"http://127.0.0.1:{srv.server_address[1]}/"
                p.goto(f"{url}#/projeto/{PID}")
                p.wait_for_selector(".tc .marca-sugestao")
                self.assertEqual(p.locator(".tc .marca-sugestao").count(), 1)
                p.screenshot(path=str(FOTO.with_name(FOTO.stem + "_lista.png")))
                p.goto(f"{url}#/forja/{PID}/{self.casos['s1']}?estrutura={EID}")
                faixa = p.locator(".faixa-sugestao")
                faixa.wait_for()
                self.assertRegex(faixa.inner_text(), r"Sugestão nova do código · acordo 0,\d\d · acrescenta \d+,\d mL, tira \d+(,\d)? mL")
                faixa.get_by_role("button", name="Mostrar").click()
                faixa.get_by_role("button", name="Esconder").wait_for()
                p.wait_for_timeout(500)
                p.screenshot(path=str(FOTO))
                texto = lambda: faixa.locator("p").inner_text()
                era = texto()
                faixa.get_by_role("button", name="Usar neste corte").click()
                p.wait_for_function("() => /mL mudaram/.test(document.querySelector('.msg').textContent)")
                self.assertNotEqual(texto(), era)
                p.keyboard.press("Control+z")
                p.wait_for_function("() => /Desfeito/.test(document.querySelector('.msg').textContent)")
                p.wait_for_function("(era) => document.querySelector('.faixa-sugestao p').textContent === era", arg=era)
                faixa.get_by_role("button", name="Usar na estrutura toda").click()
                p.wait_for_function("() => /igual ao seu desenho/.test(document.querySelector('.faixa-sugestao').textContent)")
                rascunho = self.caso / f"rascunho/{EID}/mascara.nii.gz"
                lido = lambda: np.asarray(nib.load(str(rascunho)).dataobj)
                np.testing.assert_array_equal(lido(), DELE)
                p.get_by_role("button", name="Salvar rascunho").click()
                p.wait_for_function("() => /salvo, com o código/.test(document.querySelector('.msg').textContent)")
                np.testing.assert_array_equal(lido(), NOVO)
                self.assertTrue(ler_json(rascunho.with_name("ficha.json"))["do_codigo"][0]["toda"])
                self.assertIsNone(self.marca())
                self.assertEqual(erros, [])
            finally:
                nav.close()


if __name__ == "__main__":
    unittest.main()
