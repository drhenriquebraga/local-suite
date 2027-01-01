"""Barra do Click AI do clique ao caso: tempo, etapas, prévia, falha, lista de cliques e coluna dividida com o 3D."""
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_copiar_contorno_tela as base
import numpy as np

import radai_dicom_tools
import radai_nv_click as nv
import radai_ui

E = base.E
FOTOS = os.environ.get("FOTOS_BARRA")
ITENS = [("Coração", "Heart_ai", 51, [230, 70, 70], "chest"), ("Medula", "SpinalCord_ai", 52, [244, 214, 49], "anatomy"),
         ("Pulmão esquerdo", "Lung_L_ai", 53, [134, 202, 251], "chest"), ("Pulmão direito", "Lung_R_ai", 54, [116, 188, 239], "chest"),
         ("Esôfago", "Esophagus_ai", 55, [230, 160, 90], "anatomy"), ("Vértebra T8", "T8_ai", 56, [180, 200, 140], "bones")]
CATALOGO = dict(labels=[dict(id=i, key=n, name=n, roi=r, label=r, color=c, group=g) for n, r, i, c, g in ITENS])
LISTA = [dict(id="click:torax", name="Tórax", origin="click", labels=[51, 52, 53, 54, 55])]
CLIQUE = {51: (.56, .52), 52: (.5, .77), 53: (.25, .48), 54: (.76, .48), 55: (.5, .6)}


class Motor:
    """Faz o papel da rede: separa por densidade o que a série sintética tem."""
    def __init__(self):
        self.espera, self.falha = .5, None

    def rodar(self, worker, params, cpu=False):
        import nibabel as nib
        worker.stage("searching" if worker.warm else "opening")
        if not worker.warm:
            self.dormir(worker, .6)
            worker.warm = True
            worker.stage("searching")
        self.dormir(worker, self.espera)
        if self.falha:
            nv.fail(self.falha, "Falha simulada.", 503)
        from scipy.ndimage import gaussian_filter
        hu = gaussian_filter(nib.load(str(worker.folder / "crop.nii.gz")).get_fdata().T, 1.2)
        saida = np.zeros(hu.shape, np.uint8)
        for codigo in params["label_prompt"] if "label_prompt" in params else [51]:
            saida[{51: (hu > 40) & (hu < 90), 52: hu > 200, 53: hu < -600, 54: hu < -600}.get(codigo, hu > 200)] = codigo
        return saida, "cuda:0"

    def dormir(self, worker, segundos):
        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            if worker.closed:
                nv.fail("NV_CANCEL", "Operação cancelada.", 409)
            time.sleep(.03)


class Barra(base.Estudio):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.motor = Motor()
        motor = cls.motor
        for alvo, valor in ((("catalog"), lambda *_: CATALOGO), (("templates"), lambda *_: LISTA)):
            t = mock.patch.object(nv, alvo, valor)
            t.start()
            cls.addClassCleanup(t.stop)
        t = mock.patch.object(nv.Worker, "run", lambda worker, params, cpu=False: motor.rodar(worker, params, cpu))
        t.start()
        cls.addClassCleanup(t.stop)

    def setUp(self):
        self.motor.espera, self.motor.falha = .5, None

    def comecar(self, tema="escuro", **k):
        k.setdefault("largura", 1366)
        k.setdefault("altura", 768)
        self.abrir(**k)
        self.p.add_style_tag(content=radai_ui.TOKENS)
        self.p.evaluate("t=>{document.documentElement.dataset.tema=t;document.getElementById('root').style.height='762px'}", tema)
        self.p.locator(".rce-nv-toggle").click()
        self.p.wait_for_selector(".rce-ck")

    def clicar(self, x, y, plano="axial", **k):
        r = self.p.evaluate("""([a,x,y])=>{const p=%s.planes[a],c=p.canvas.getBoundingClientRect(),esc=Math.min(c.width/(p.w*p.sx),c.height/(p.h*p.sy));
            return [c.left+c.width/2+(x-.5)*p.w*p.sx*esc*p.zoom+p.pan[0],c.top+c.height/2+(y-.5)*p.h*p.sy*esc*p.zoom+p.pan[1]]}""" % E, [plano, x, y])
        self.p.mouse.click(*r)

    def texto(self, seletor):
        return self.p.locator(".rce-ck " + seletor).inner_text()

    def espera_passo(self, trecho):
        self.p.wait_for_function("t=>document.querySelector('.rce-ck .ck-passo').textContent.includes(t)", arg=trecho)

    def foto(self, nome):
        if FOTOS:
            Path(FOTOS).mkdir(parents=True, exist_ok=True)
            self.p.wait_for_timeout(500)
            self.p.screenshot(path=str(Path(FOTOS) / (nome + ".png")))

    def sem_vazar(self):
        fora = self.p.evaluate("""()=>{const d=document.querySelector('.rce-dock').getBoundingClientRect(),out=[];
            for(const e of document.querySelectorAll('.rce-ck button,.rce-ck output,.ck-leitura>*')){const r=e.getBoundingClientRect();if(r.width&&(r.left<d.left-1||r.right>d.right+1))out.push(e.className+':'+e.textContent)}
            const s=document.querySelector('.rce-dock');if(s.scrollHeight>s.clientHeight+1)out.push('coluna rola '+s.scrollHeight+'>'+s.clientHeight);return out}""")
        self.assertEqual(fora, [])

    def test_do_clique_a_previa_e_ao_caso(self):
        self.comecar()
        self.foto("0_escolha")
        self.sem_vazar()
        self.p.locator(".ck-item button", has_text="Coração").first.click()
        self.motor.espera = 1.6
        self.clicar(*CLIQUE[51])
        self.assertEqual(self.p.locator(".ck-sinal").count(), 3)
        self.p.wait_for_timeout(1500)
        self.assertRegex(self.texto(".ck-tempo"), r"0:0[12]")
        self.ir("axial", 12)
        self.assertNotEqual(self.texto(".ck-tempo"), "0:00")
        self.foto("1_processando")
        self.sem_vazar()
        self.p.wait_for_function(E + ".preview", timeout=20000)
        self.p.locator(".ck-lente").click()
        self.p.wait_for_timeout(700)
        self.assertIn("mL", self.texto(".ck-valor"))
        self.foto("2_previa")
        self.sem_vazar()
        self.p.keyboard.press("Enter")
        self.p.wait_for_function("document.querySelectorAll('.rce-roi-name').length===4")
        self.assertIn("no caso", self.p.locator(".rce-main>.rce-status").inner_text())
        self.assertEqual(self.p.locator('.ck-carta[data-f="revisit"]').count(), 1)
        self.assertIsNone(self.p.evaluate(E + ".preview"))

    def test_falha_diz_o_motivo_e_tenta_de_novo(self):
        self.comecar()
        self.p.locator(".ck-item button", has_text="Coração").first.click()
        self.motor.falha = "NV_ERROR"
        self.clicar(*CLIQUE[51])
        self.p.wait_for_selector('.rce-ck [data-f="retry"]')
        self.foto("4_falhou")
        self.sem_vazar()
        self.motor.falha = None
        self.p.locator('.rce-ck [data-f="retry"]').click()
        self.p.wait_for_function(E + ".preview", timeout=20000)
        self.p.keyboard.press("Escape")
        self.p.wait_for_function("!" + E + ".preview")

    def test_lista_de_cinco_cliques(self):
        self.comecar()
        self.p.locator(".rce-ck [role=tab]").nth(1).click()
        self.p.locator(".ck-linha-lista").first.click()
        self.assertEqual(self.p.locator(".ck-cartao").count(), 5)
        self.p.locator('.rce-ck [data-f="fast"]').click()
        self.motor.espera = 2.2
        for codigo in (51, 52, 53):
            self.clicar(*CLIQUE[codigo])
            self.p.wait_for_timeout(250)
        self.p.wait_for_selector('.ck-carta[data-e="ready"]', timeout=20000)
        self.foto("3_lista")
        self.sem_vazar()
        self.p.locator(".rce-recon-toggle").click()
        self.p.wait_for_selector('.rce-ck[data-curto="true"]')
        self.foto("5_com_3d")
        self.p.locator(".rce-recon-toggle").click()
        self.p.wait_for_selector('.rce-ck[data-curto="false"]')
        self.p.wait_for_function("document.querySelectorAll('.ck-carta[data-e=ready]').length===3", timeout=20000)
        self.p.locator('.rce-ck [data-f="review"]').click()
        for n in (1, 2, 3):
            self.p.wait_for_function(E + ".preview")
            self.p.wait_for_timeout(500)
            self.p.keyboard.press("Enter")
            self.p.wait_for_function("n=>document.querySelectorAll('.rce-roi-name').length===3+n", arg=n)
        self.p.keyboard.press("Escape")
        self.assertIn("pulada", self.p.locator('.ck-carta[data-e="skipped"]').get_attribute("aria-label"))

    def test_claro_arabe_e_fechada(self):
        self.comecar(tema="claro", lingua="ar")
        self.foto("6_arabe_claro")
        self.sem_vazar()
        self.motor.espera = 3
        self.p.locator('.ck-item button[data-id="51"]').first.click()
        self.clicar(*CLIQUE[51])
        self.p.wait_for_timeout(1200)
        self.p.locator(".ck-x").click()
        self.assertRegex(self.p.locator(".rce-nv-toggle").inner_text(), r"\d:\d\d")
        self.p.wait_for_selector('.rce-nv-toggle [data-e="ready"]', timeout=20000)
        self.p.locator(".rce-nv-toggle").click()
        self.p.wait_for_function(E + ".preview")


if __name__ == "__main__":
    unittest.main()
