"""Copiloto do nódulo: a conta sobre o caso aberto e o bloco na coluna do 3D."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_copiar_contorno_tela as base
import numpy as np

import radai_copiloto as C
import radai_ui
from test_copiar_contorno import serie

nucleo, E = base.nucleo, base.E
FOTOS = os.environ.get("FOTOS_COPILOTO")
FORMA, SP = (50, 100, 180), (2.0, 1.0, 1.0)


def bola(forma, centro, raio, sp):
    z, y, x = np.ogrid[tuple(slice(n) for n in forma)]
    return sum(((g - c) * s) ** 2 for g, c, s in zip((z, y, x), centro, sp)) <= raio ** 2


class Conta(unittest.TestCase):
    """Pulmão de lados retos e nódulo de 16 mm: superfície, vaso e brônquio a distâncias conhecidas."""

    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="copiloto_")
        cls.addClassCleanup(temp.cleanup)
        hu = np.full(FORMA, 20.)
        dir_, esq = np.zeros(FORMA, bool), np.zeros(FORMA, bool)
        dir_[4:46, 15:85, 10:80] = True
        esq[4:46, 15:85, 100:170] = True
        hu[dir_ | esq] = -800

        cls.no = bola(FORMA, (25, 50, 18), 8, SP)
        cls.outro = bola(FORMA, (25, 50, 135), 5, SP)
        hu[cls.no | cls.outro] = 40
        uid, arquivos = serie(temp.name, FORMA, SP, pixels=hu)
        cls.s = s = nucleo.Session(Path(temp.name), uid, arquivos)
        arteria, veia, via = (np.zeros(FORMA, bool) for _ in range(3))
        arteria[5:45, 48:53, 34:39] = True
        veia[5:45, 63:67, 16:20] = True
        via[36:40, 45:56, 10:28] = True
        cls.numeros = {}
        for nome, m in (("lung_nodules_ai", cls.no | cls.outro), ("Lung_RLL_ai", dir_), ("Lung_LLL_ai", esq), ("LungArteries_ai", arteria),
                        ("LungVeins_ai", veia), ("Airways_ai", via), ("Heart_ai", bola(FORMA, (25, 50, 90), 6, SP))):
            s.new_roi(nome, [200, 90, 90])
            cls.numeros[nome] = n = max(s.rois)
            s.mask(n)[:] = m
            s.bump(n)

    def test_medidas_conhecidas(self):
        r = C.medir(self.s, dict(csrf=self.s.csrf))
        a, b = r["nodulos"]
        for v in a["eixos_mm"]:
            self.assertAlmostEqual(v, 16, delta=1)

        for v, passo in zip(a["extensao_mm"], SP[::-1]):
            self.assertAlmostEqual(v, 16, delta=passo)
        self.assertAlmostEqual(a["volume_mm3"], self.no.sum() * np.prod(SP), delta=.1)
        self.assertEqual((a["lado"], a["lobo"], b["lado"], b["lobo"]), ("direito", "lung_lower_lobe_right", "esquerdo", "lung_lower_lobe_left"))
        self.assertLessEqual(a["superficie_mm"], 1)
        for papel, mm in (("arteria", 7.5), ("veia", 4.5), ("via", 13)):
            self.assertAlmostEqual(a[papel]["distancia_mm"], mm, delta=1, msg=papel)
            self.assertFalse(a[papel]["contato"])
        self.assertAlmostEqual(a["arteria"]["calibre_mm"], 5, delta=1.2)

        i = np.array([(v - o) / p for v, o, p in zip(a["arteria"]["ponto_lps_mm"], self.s.geo["origin"], SP[::-1])])
        self.assertAlmostEqual(i[0], 34, delta=.6)
        self.assertIsNone(b["arteria"]["distancia_mm"])
        self.assertEqual((r["falta"], r["ilegivel"]), ([], []))

    def test_encosta_entre_cortes_e_sem_lobos(self):
        s = self.s
        n = self.numeros
        antes = s.mask(n["LungVeins_ai"]).copy()
        lobos = {k: s.rois.pop(n[k]) for k in ("Lung_RLL_ai", "Lung_LLL_ai")}
        s.new_roi("Lungs_ai", [90, 90, 200])
        pulmoes = max(s.rois)
        try:
            s.mask(pulmoes)[:] = s.masks[n["Lung_RLL_ai"]] | s.masks[n["Lung_LLL_ai"]]
            veia = s.mask(n["LungVeins_ai"])
            veia[:] = False
            veia[29:32, 48:53, 16:21] = True
            r = C.medir(s, dict(csrf=s.csrf))
        finally:
            s.mask(n["LungVeins_ai"])[:] = antes
            s.rois.pop(pulmoes)
            s.masks.pop(pulmoes)
            for k, v in lobos.items():
                s.rois[n[k]] = v
        self.assertTrue(r["nodulos"][0]["veia"]["contato"])
        self.assertEqual([i["lado"] for i in r["nodulos"]], ["direito", "esquerdo"])
        self.assertEqual((r["nodulos"][0]["lobo"], r["falta"]), ("", ["lobos"]))

    def test_papeis_pelo_nome(self):
        for nome, papel in (("lung_nodules_ai", "nodulo"), ("Nódulo pulmonar D", "nodulo"), ("Lungenrundherd", "nodulo"), ("Tum_Lung_ai", "nodulo"),
                            ("Nodulo tireoide", ""), ("Lung_L_ai", "esquerdo"), ("Lung_RUL_ai", "lung_upper_lobe_right"), ("Airways_ai", "via"),
                            ("Heart_ai", ""), ("PTV_Lung", "")):
            self.assertEqual(C.papel(nome), papel, nome)
        self.assertEqual(C.papel("Lesao A", "lung_nodules_ai"), "nodulo")


NO_A, NO_B = (20, 44, 22), (22, 50, 74)


def imagem():
    hu = _IMAGEM()
    sp = (3., 2.5, 2.5)
    hu[bola(base.FORMA, NO_A, 9, sp) | bola(base.FORMA, NO_B, 6, sp)] = 40
    return hu


_IMAGEM = base.imagem


class Tela(base.Estudio):
    @classmethod
    def setUpClass(cls):
        with mock.patch.object(base, "imagem", imagem):
            super().setUpClass()
        sp = (3., 2.5, 2.5)
        cls.sem = cls.rs
        arquivos = [p for p in cls.pasta.iterdir() if p.name != cls.rs]
        s = nucleo.Session(cls.pasta, cls.uid, arquivos)
        y, x = np.ogrid[:96, :96]
        d, e = (np.broadcast_to(((y - 46) / 24) ** 2 + ((x - lado) / 14) ** 2 <= 1, base.FORMA) for lado in (24, 73))
        z = np.arange(40)[:, None, None]
        arteria, veia, via = (np.zeros(base.FORMA, bool) for _ in range(3))
        arteria[8:34, 40:43, 29:32] = True
        veia[8:34, 50:53, 20:23] = True
        via[8:34, 38:41, 35:38] = True
        for nome, cor, m in (("lung_nodules_ai", [255, 189, 60], bola(base.FORMA, NO_A, 9, sp) | bola(base.FORMA, NO_B, 6, sp)),
                             ("Lung_RUL_ai", [90, 170, 255], d & (z > 24)), ("Lung_RLL_ai", [70, 130, 230], d & (z <= 24)), ("Lung_L_ai", [110, 190, 250], e),
                             ("LungArteries_ai", [232, 82, 83], arteria), ("LungVeins_ai", [90, 150, 245], veia), ("Airways_ai", [150, 220, 200], via)):
            s.new_roi(nome, cor)
            s.mask(max(s.rois))[:] = m
            s.bump(max(s.rois))
        cls.com = s.save()["basename"]

    def comecar(self, rs, tema="escuro", **k):
        self.rs = rs
        self.abrir(largura=1366, altura=768, **k)
        self.p.add_style_tag(content=radai_ui.TOKENS)
        self.p.evaluate("t=>{document.documentElement.dataset.tema=t;document.getElementById('root').style.height='762px'}", tema)
        self.p.evaluate("localStorage.removeItem('radai.editor.copiloto')")
        self.p.locator(".rce-recon-toggle").click()

    def foto(self, nome):
        if FOTOS:
            Path(FOTOS).mkdir(parents=True, exist_ok=True)
            self.p.wait_for_timeout(500)
            self.p.screenshot(path=str(Path(FOTOS) / (nome + ".png")))

    def test_sem_nodulo_nao_aparece(self):
        self.comecar(self.sem)
        self.p.wait_for_timeout(300)
        self.assertFalse(self.p.locator(".rce-cop").is_visible())
        self.assertNotIn("copilot", self.pedidos)

    def test_dois_nodulos_setas_cortes_e_contorno_mudado(self):
        self.comecar(self.com)
        cop, topo = self.p.locator(".rce-cop"), self.p.locator(".cop-abre")
        self.p.wait_for_function("document.querySelector('.cop-abre').textContent.includes('2 nódulos')", timeout=30000)
        self.p.locator(".rce-scene-refresh").click()
        self.p.wait_for_function(E + ".sceneComplete", timeout=30000)
        self.foto("1_recolhido")
        largura = "document.querySelector('.rce-pane[data-plane=scene]').getBoundingClientRect().width"
        antes = self.p.evaluate(largura)
        topo.click()
        self.assertIn("Lobo inferior direito", cop.inner_text())
        self.assertIn("Superfície do pulmão", cop.inner_text())
        self.assertIn("Rascunho para revisão médica", cop.inner_text())
        self.assertTrue(self.p.evaluate("()=>{const a=document.querySelector('.cop-rascunho').getBoundingClientRect(),d=document.querySelector('.rce-dock').getBoundingClientRect();return a.height>0&&a.bottom<=d.bottom+1}"))
        self.foto("2_aberto")
        self.assertEqual(self.p.evaluate(largura), antes)
        self.assertEqual(self.p.evaluate("(()=>{const d=document.querySelector('.rce-dock');return d.scrollHeight<=d.clientHeight+1&&d.scrollWidth<=d.clientWidth+1})()"), True)
        self.p.locator(".cop-depois").click()
        self.assertIn("2 / 2", self.p.locator(".cop-vai").inner_text())
        self.assertIn("Pulmão esquerdo", cop.inner_text())
        self.p.locator(".cop-antes").click()
        self.p.locator(".cop-vai").click()
        indices = "['axial','coronal','sagittal'].map(k=>%s.planes[k].index)" % E
        for lido, certo in zip(self.p.evaluate(indices), NO_A):
            self.assertAlmostEqual(lido, certo, delta=1)
        self.p.wait_for_timeout(500)
        self.assertTrue(cop.is_visible())
        self.foto("3_nos_cortes")
        self.p.locator("button.cop-linha").first.click()
        z, y, x = self.p.evaluate(indices)
        self.assertTrue(40 <= y <= 42 and 29 <= x <= 31, (z, y, x))
        self.assertEqual(self.pedidos.count("copilot"), 1)

        self.p.evaluate("""async()=>{const E=%s,s=E.session,roi=s.rois.find(r=>r.lung==='nodulo').id;
            const r=await fetch('/api/contour-edit/stroke',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({s:s.session,csrf:s.csrf,revision:s.revision,roi,plane:'lps_axial',index:20,points:[[.24,.5]],diameter_mm:12,operation:'brush'})});
            window.novo=await r.json()}""" % E)
        self.assertNotIn("error", self.p.evaluate("Object.keys(window.novo)"))
        self.p.evaluate("()=>{const E=%s;Object.assign(E.session,{revision:window.novo.revision,rois:window.novo.rois});}" % E)
        self.p.locator(".cop-vai").click()
        self.p.wait_for_selector(".cop-aviso")
        self.p.wait_for_timeout(400)
        self.assertEqual(self.pedidos.count("copilot"), 1)
        self.foto("4_mudou")
        self.p.locator(".cop-aviso button").click()
        self.p.wait_for_function("!document.querySelector('.cop-aviso')&&document.querySelector('.cop-abre').textContent.includes('2')", timeout=30000)
        self.assertEqual(self.pedidos.count("copilot"), 2)
        self.p.locator(".cop-fecha").click()
        self.assertFalse(self.p.locator(".rce-dock").is_visible())

    def test_arabe_claro_com_a_barra_de_cliques(self):
        self.comecar(self.com, "claro", lingua="ar")
        self.p.wait_for_function("document.querySelector('.cop-abre').textContent.includes('2')", timeout=30000)
        self.p.locator(".cop-abre").click()
        self.foto("5_arabe")
        fora = self.p.evaluate("""()=>{const d=document.querySelector('.rce-dock').getBoundingClientRect();
            return [...document.querySelectorAll('.rce-cop *')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&(r.left<d.left-1||r.right>d.right+1)}).map(e=>e.className+e.textContent)}""")
        self.assertEqual(fora, [])


if __name__ == "__main__":
    unittest.main()
