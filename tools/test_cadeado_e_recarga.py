"""Cadeado por estrutura e recarga da página com um clique do Click AI em andamento."""
import os
import time
import unittest
from pathlib import Path

import test_barra_click_ai as barra
import numpy as np

import radai_contour_edit as nucleo
from radai_contour_edit_i18n import TEXT

E = barra.E
FOTOS = os.environ.get("FOTOS_CADEADO")
VOLTAR = "RadaiContourEditor.back(()=>({inlineRoot:document.getElementById('root')})).then(c=>{if(c)RadaiContourEditor.open(c);return !!c})"


class CadeadoERecarga(barra.Barra):
    for _nome in dir(barra.Barra):
        if _nome.startswith("test_"):
            locals()[_nome] = None

    def cadeado(self, nome):
        return self.p.locator('.rce-roi-row[data-name="%s"] .rce-lock' % nome.lower())

    def recarregar(self):
        self.p.on("dialog", lambda d: d.accept())
        self.p.reload()
        self.assertTrue(self.p.evaluate(VOLTAR))
        self.p.wait_for_function(E + "?.initialReady && !" + E + ".busy", timeout=15000)

    def recusa(self, codigo, f, *a, **k):
        with self.assertRaises(nucleo.EditError) as erro:
            f(*a, **k)
        self.assertEqual(erro.exception.code, codigo)

    def test_travada_nao_muda_e_segura_a_vizinha(self):
        self.abrir()
        s = self.s
        centro = [[54.5 / 96, 50.5 / 96]]
        fora = [[74.5 / 96, 50.5 / 96], [54.5 / 96, 50.5 / 96]]
        s.stroke(1, "axial", 18, centro, 8, "brush")
        s.stroke(1, "axial", 18, [[90 / 96, 50 / 96]], 8, "brush")
        antes = s.mask(1).copy()
        s.lock_roi(1, True)
        self.recusa("LOCKED_ROI", s.stroke, 1, "axial", 18, centro, 8, "erase")
        self.recusa("LOCKED_ROI", s.pull, 1, "axial", 18, centro[0], fora[0])
        self.recusa("LOCKED_ROI", s.copy_slice, 1, "axial", 18, 1)
        self.recusa("LOCKED_ROI", s.smooth, 1, 2)
        self.recusa("LOCKED_ROI", s.interpolate, 1, "axial")
        self.recusa("LOCKED_ROI", s.history)

        sobre = s.mask(2) & antes
        estado = s.stroke(2, "axial", 18, fora, 12, "brush")
        self.assertEqual(estado["stopped"], ["Heart_ai"])
        np.testing.assert_array_equal(s.mask(1), antes)
        np.testing.assert_array_equal(s.mask(2) & antes, sobre)
        self.assertGreater(np.count_nonzero(s.mask(2)[18]), 144)

        s.stopped = ()
        s.new_roi("Dentro", [1, 2, 3])
        s.stroke(4, "axial", 18, centro, 6, "brush")
        self.assertTrue(s.mask(4).any())
        s.lock_roi(1, False)
        s.stroke(1, "axial", 18, centro, 8, "erase")
        self.assertLess(s.mask(1).sum(), antes.sum())

    def test_cadeado_na_lista_e_na_recarga(self):
        self.abrir(largura=1366, altura=768)
        self.assertTrue(self.cadeado("Clip_ai").is_disabled())
        self.assertEqual(self.cadeado("Clip_ai").get_attribute("aria-pressed"), "true")
        self.p.locator('[data-roi="1"]').click()
        self.livre()
        self.cadeado("Heart_ai").click()
        self.livre()
        self.assertEqual(self.cadeado("Heart_ai").get_attribute("aria-pressed"), "true")
        self.assertTrue(self.p.locator('[data-dicom-tool="brush"]').is_disabled())
        self.assertFalse(self.p.evaluate(E + ".dirty"))

        self.p.locator('[data-roi="2"]').click()
        self.livre()
        self.p.locator('[data-dicom-tool="brush"]').click()
        self.ir("axial", 18)
        x, y = self.meio("axial")
        self.p.mouse.move(x + 120, y)
        self.p.mouse.down()
        self.p.mouse.move(x + 20, y, steps=8)
        self.p.mouse.up()
        self.esperar_estado("Heart_ai")
        self.assertFalse((self.s.mask(2) & self.s.mask(1))[18].any() and not self.s.locked)
        if FOTOS:
            Path(FOTOS).mkdir(parents=True, exist_ok=True)
            self.p.wait_for_timeout(500)
            self.p.screenshot(path=str(Path(FOTOS) / "cadeado.png"))
        self.recarregar()
        self.assertEqual(self.cadeado("Heart_ai").get_attribute("aria-pressed"), "true")
        self.assertTrue(self.p.evaluate(E + ".dirty"))
        self.assertEqual((self.plano("axial")["i"], self.p.evaluate(E + ".roi"), self.p.evaluate(E + ".tool")), (18, 2, "brush"))

        nucleo.close_session(self.s.id)
        outra = nucleo.Session(self.pasta, self.uid, sorted(self.pasta.glob("CT_*.dcm")))
        self.assertTrue(next(r for r in outra.import_rs(self.rs)["rois"] if r["name"] == "Heart_ai")["locked"])
        nucleo._LOCKED_NAMES.clear()

    def test_recarregar_nao_perde_o_clique(self):
        self.comecar()
        self.p.locator(".ck-item button", has_text="Coração").first.click()
        self.motor.espera = 7
        inicio = time.monotonic()
        self.clicar(*barra.CLIQUE[51])
        self.p.wait_for_timeout(2500)
        sessao = self.s.id
        self.recarregar()
        self.p.wait_for_selector(".rce-ck")
        self.p.wait_for_timeout(300)
        visto = self.p.evaluate("document.querySelector('.ck-tempo').textContent")
        passou = time.monotonic() - inicio
        self.assertLessEqual(abs(int(visto.split(":")[1]) - passou), 1.6, (visto, passou))
        self.p.wait_for_function(E + ".preview", timeout=20000)
        self.assertEqual(next(iter(nucleo._SESSIONS)), sessao)
        self.p.wait_for_timeout(600)
        self.assertIn("mL", self.texto(".ck-valor"))
        if FOTOS:
            self.p.screenshot(path=str(Path(FOTOS) / "recarga.png"))

        self.recarregar()
        self.p.wait_for_function(E + ".preview", timeout=20000)
        self.p.wait_for_function("!document.querySelector('.rce-ck [data-f=apply]').disabled")
        self.p.locator('.rce-ck [data-f="apply"]').click()
        self.p.wait_for_function("document.querySelectorAll('.rce-roi-name').length===4")

    def test_a_lista_de_cliques_atravessa_a_recarga(self):
        self.comecar()
        self.motor.espera = 3
        self.p.locator(".rce-ck [role=tab]").nth(1).click()
        self.p.locator(".ck-linha-lista").first.click()
        self.p.locator('.rce-ck [data-f="fast"]').click()
        for codigo in (51, 52):
            self.clicar(*barra.CLIQUE[codigo])
            self.p.wait_for_timeout(250)
        self.recarregar()
        self.p.wait_for_function("document.querySelectorAll('.ck-cartao').length===5")
        self.p.wait_for_function("document.querySelectorAll('.ck-carta[data-e=ready]').length===2", timeout=20000)

    def test_cancelar_continua_parando_na_hora(self):
        self.comecar()
        self.p.locator(".ck-item button", has_text="Coração").first.click()
        self.motor.espera = 20
        self.clicar(*barra.CLIQUE[51])
        self.p.wait_for_timeout(1200)
        self.p.locator('.rce-ck [data-f="cancel"]').click()
        fim = time.monotonic() + 3
        while self.s.click["state"] == "running" and time.monotonic() < fim:
            self.p.wait_for_timeout(100)
        self.assertEqual(self.s.click.get("error_code"), "NV_CANCEL")

    def test_quem_nao_volta_perde_a_vaga(self):
        self.abrir()
        antes = nucleo.LEFT_IDLE_SECONDS
        nucleo.LEFT_IDLE_SECONDS = .3
        self.addCleanup(setattr, nucleo, "LEFT_IDLE_SECONDS", antes)
        self.p.goto("about:blank")
        fim = time.monotonic() + 5
        while nucleo._SESSIONS and time.monotonic() < fim:
            time.sleep(.05)
        self.assertEqual(nucleo._SESSIONS, {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
