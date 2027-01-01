"""Ferramentas do Click AI Studio: cartão de edição, explosão de ícones, L, borracha com Ctrl, deformar em 3D e giro da câmera."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
import _cleanup

os.environ.setdefault("RADAI_CALIB_DIR", _cleanup.temporaria("radai_ferramentas_calib_"))
import numpy as np

import radai_contour_edit as nucleo
import radai_deformar
import radai_thumbnail
from test_copiar_contorno import PES_PRIMEIRO, RETA, giro, serie
from test_copiar_contorno_tela import E, Estudio
from test_editor_cursor_ia_browser import _chromium

EIXO = {"axial": 0, "coronal": 1, "sagittal": 2}
CARTOES = ".rdt-toolbar button:is(.rce-edit-toggle,.rce-nv-toggle,.rce-recon-toggle,.rce-study-toggle)"


def na_tela(s, roi=1):
    """A máscara como o visor a mostra: z para a cabeça, y para as costas, x para a esquerda do paciente."""
    from radai_mpr_geometry import display_crop
    caixa, miolo = display_crop(s.display, s.mask(roi), lambda *_: None)
    m = np.zeros(s.display.shape, bool)
    z, y, x, dz, dy, dx = caixa
    m[z:z + dz, y:y + dy, x:x + dx] = miolo
    return m


def fatia(m, plano, i):
    corte = np.take(m, i, EIXO[plano])
    return corte if plano == "axial" else corte[::-1]


class Servidor(unittest.TestCase):
    """O arrasto anda o que se pediu, no lugar em que a pessoa vê, seja qual for a posição do paciente."""

    def test_a_borda_acompanha_o_ponteiro_nos_tres_planos(self):
        for nome, direcao in (("reta", RETA), ("pes primeiro", PES_PRIMEIRO), ("inclinada", giro(12))):
            with tempfile.TemporaryDirectory() as pasta:
                uid, arquivos = serie(pasta, (30, 60, 64), (2., 1., 1.), direcao)
                s = nucleo.Session(Path(pasta), uid, arquivos)
                s.new_roi("Bola_ai", [255, 0, 0])
                z, y, x = np.ogrid[:30, :60, :64]
                s.mask(1)[:] = ((z - 15) * 2.) ** 2 + (y - 30.) ** 2 + (x - 32.) ** 2 <= 14 ** 2
                s.bump(1)
                for plano in EIXO:
                    with self.subTest(posicao=nome, plano=plano):
                        antes = na_tela(s)
                        i = int(np.flatnonzero(antes.any(axis=tuple(k for k in range(3) if k != EIXO[plano]))).mean())
                        c = fatia(antes, plano, i)
                        linha = int(np.flatnonzero(c.any(axis=1)).mean())
                        borda = np.flatnonzero(c[linha]).max() + 1
                        alto, largo = c.shape
                        sp = s.display.spacing[1 if plano == "sagittal" else 2]
                        ir = 6 / sp / largo
                        s.pull(1, "lps_" + plano, i, [borda / largo, (linha + .5) / alto], [borda / largo + ir, (linha + .5) / alto], 12, 12)
                        depois = na_tela(s)
                        novo = np.flatnonzero(fatia(depois, plano, i)[linha]).max() + 1
                        self.assertAlmostEqual((novo - borda) * sp, 6, delta=1.01 * sp)

                        perto, longe = i + 1, i + int(np.ceil(12 / s.display.spacing[EIXO[plano]])) + 1
                        self.assertGreater(fatia(depois, plano, perto).sum(), fatia(antes, plano, perto).sum())
                        if longe < antes.shape[EIXO[plano]] and nome != "inclinada":
                            np.testing.assert_array_equal(fatia(depois, plano, longe), fatia(antes, plano, longe))
                        s.history()
                        np.testing.assert_array_equal(na_tela(s), antes)

    def test_longe_da_borda_e_valor_errado_nao_mudam_nada(self):
        with tempfile.TemporaryDirectory() as pasta:
            uid, arquivos = serie(pasta, (9, 32, 36))
            s = nucleo.Session(Path(pasta), uid, arquivos)
            s.new_roi("Bola_ai", [255, 0, 0])
            s.mask(1)[3:6, 10:20, 10:20] = True
            s.bump(1)
            antes, rev, feitos = s.mask(1).copy(), s.revision, len(s.undo_stack)
            casos = ((dict(start=[.95, .95], end=[.9, .9], radius_mm=3), "FAR_FROM_CONTOUR"),
                     (dict(start=[.3, .4], end=[.3, 1.4]), "INVALID_INPUT"), (dict(start=[.3], end=[.3]), "INVALID_INPUT"),
                     (dict(start=[.28, .47], end=[.2, .47], radius_mm=900), "INVALID_INPUT"),
                     (dict(start=[.28, .47], end=[.2, .47], radius_mm="x"), "INVALID_INPUT"))
            for pedido, codigo in casos:
                with self.subTest(pedido=pedido), self.assertRaises(nucleo.EditError) as erro:
                    s.pull(1, "lps_axial", 4, **pedido)
                self.assertEqual(erro.exception.code, codigo)
            np.testing.assert_array_equal(s.mask(1), antes)
            self.assertEqual((s.revision, len(s.undo_stack)), (rev, feitos))

    def test_a_conta_do_navegador_e_a_mesma_nas_duas_telas(self):
        app = (AQUI.parent / "app/data/puxar.js").read_bytes()
        self.assertEqual(app, (AQUI.parent / "forge/app/web/puxar.js").read_bytes())
        for texto, arquivo in (("app/data/puxar.js", "build/empacotar_instalador.py"), ('dados / "puxar.js"', "build/configurar_ambiente.py")):
            self.assertIn(texto, (AQUI.parent / arquivo).read_text(encoding="utf-8"))


@unittest.skipUnless(_chromium(), "Chromium do Playwright ausente")
class Ferramentas(Estudio):
    def lugar(self, plano, u, v):
        """Da fração da imagem para o ponto da janela."""
        return self.p.evaluate("""([k,u,v])=>{const p=%s.planes[k],r=p.canvas.getBoundingClientRect();
         const f=Math.min(r.width/(p.w*p.sx),r.height/(p.h*p.sy))*.94*p.zoom;
         return [r.left+r.width/2+(u-.5)*p.w*p.sx*f+p.pan[0],r.top+r.height/2+(v-.5)*p.h*p.sy*f+p.pan[1]]}""" % E, [plano, u, v])

    def ferramenta(self, nome):
        self.p.locator('[data-dicom-tool="%s"]' % nome).click()
        self.assertEqual(self.p.evaluate(E + ".tool"), nome)

    def arrastar(self, plano, de, para, tecla=None, soltar=True):
        if tecla:
            self.p.keyboard.down(tecla)
        self.p.mouse.move(*self.lugar(plano, *de))
        self.p.mouse.down()
        self.p.mouse.move(*self.lugar(plano, *((a + b) / 2 for a, b in zip(de, para))))
        self.p.mouse.move(*self.lugar(plano, *para))
        if soltar:
            self.p.mouse.up()
            self.livre()
        if tecla:
            self.p.keyboard.up(tecla)

    def cortes(self):
        return [self.plano(k)["i"] for k in EIXO]

    def test_cartao_editar_contornos_vem_primeiro_e_poe_o_pincel_no_contorno_escolhido(self):
        self.abrir()
        self.assertEqual([t.strip() for t in self.p.locator(CARTOES).all_inner_texts()][0], "Editar")
        cartao = self.p.locator(".rce-edit-toggle")
        self.assertEqual(cartao.get_attribute("aria-pressed"), "false")
        self.p.locator(".rce-nv-toggle").click()
        self.assertTrue(self.p.evaluate(E + ".toolbar.element.querySelector('.rce-nv-toggle').getAttribute('aria-expanded')==='true'"))
        for k in EIXO:
            self.ir(k, 1)
        cartao.click()
        self.assertEqual(self.p.locator(".rce-nv-toggle").get_attribute("aria-expanded"), "false")
        self.p.locator(".rce-pick-menu button", has_text="Lung_L_ai").click()
        self.livre()
        self.assertEqual(self.p.evaluate("[%s.tool,%s.roi]" % (E, E)), ["brush", 2])
        self.assertEqual(cartao.get_attribute("aria-pressed"), "true")
        for i, (a, b) in zip(self.cortes(), ((12, 28), (40, 52), (66, 80))):
            self.assertTrue(a <= i < b, self.cortes())
        self.ferramenta("pan")
        self.assertEqual(cartao.get_attribute("aria-pressed"), "false")

        self.p.set_viewport_size(dict(width=1100, height=800))
        self.p.wait_for_function("document.querySelector('.rce-edit-toggle').innerText==='Editar'")
        self.assertEqual([c.get_attribute("aria-label") for c in self.p.locator(CARTOES).all()][:3], ["Editar contornos", "Segmentar com Click AI", "Reconstrução 3D"])

    def test_explosao_de_icones_traz_deformar_e_a_varinha(self):
        self.abrir()
        meio = self.meio("axial")

        def abrir_menu():
            self.p.mouse.click(*meio, button="right")
            self.p.wait_for_selector(".rce-radial[data-open=true]")
            return self.p.locator(".rce-radial button")
        botoes = abrir_menu()
        nomes = [b.get_attribute("aria-label") for b in botoes.all()]
        self.assertIn("Deformar contorno em 3D", nomes)
        self.assertIn("Segmentar com Click AI", nomes)
        self.p.wait_for_timeout(500)
        caixas = [b.bounding_box() for b in botoes.all()]
        for i, a in enumerate(caixas):
            for b in caixas[:i]:
                self.assertGreater(np.hypot(a["x"] - b["x"], a["y"] - b["y"]), 37, "ícones encostados")
        botoes.nth(nomes.index("Segmentar com Click AI")).click()
        self.assertEqual(self.p.locator(".rce-nv-toggle").get_attribute("aria-expanded"), "true")

        self.p.evaluate(E + ".roi=1;" + E + ".toolbar.refresh()")
        abrir_menu().nth(nomes.index("Deformar contorno em 3D")).click()
        self.assertEqual(self.p.locator(".rce-nv-toggle").get_attribute("aria-expanded"), "false")
        self.assertEqual(self.p.evaluate(E + ".tool"), "deform")

    def test_escolher_na_lista_da_explosao_leva_os_tres_planos_ao_contorno(self):
        self.abrir()
        for k in EIXO:
            self.ir(k, 1)
        self.p.mouse.click(*self.meio("axial"), button="right")
        self.p.wait_for_selector(".rce-radial[data-open=true]")
        self.p.locator('.rce-radial button[aria-label="Contornos"]').click()
        self.p.locator(".rce-pick-menu button", has_text="Lung_L_ai").click()
        self.livre()
        for i, (a, b) in zip(self.cortes(), ((12, 28), (40, 52), (66, 80))):
            self.assertTrue(a <= i < b, self.cortes())

    def test_a_letra_l_vale_depois_de_mexer_numa_barra_e_nao_enquanto_se_escreve(self):
        self.abrir()
        self.p.evaluate(E + ".roi=1;" + E + ".toolbar.refresh()")
        self.ferramenta("brush")
        for foco in (None, '.rce-pane[data-plane="axial"] input[type=range]', ".rce-window-control select", ".rdt-size input"):
            with self.subTest(foco=foco):
                self.ir("coronal", 1)
                self.ir("sagittal", 1)
                if foco:
                    self.p.locator(foco).first.focus()
                self.p.mouse.move(*self.lugar("axial", 24.5 / 96, 72.5 / 96))
                self.p.keyboard.press("l")
                self.livre()
                self.assertEqual(self.cortes()[1:], [72, 24])
        self.ir("coronal", 1)
        self.p.locator("input.rce-filter").focus()
        self.p.mouse.move(*self.lugar("axial", 24.5 / 96, 72.5 / 96))
        self.p.keyboard.press("l")
        self.assertEqual(self.cortes()[1], 1)

    def test_ctrl_com_o_pincel_apaga_e_na_borracha_continua_apagando(self):
        self.abrir()
        self.ir("axial", 20)
        self.p.evaluate(E + ".roi=1;" + E + ".toolbar.refresh()")
        self.ferramenta("brush")
        antes = self.mascara()
        traco = ([.5, .5], [.6, .5])
        fora = ([.1, .5], [.1, .56])
        self.arrastar("axial", *fora)
        self.assertGreater(self.mascara().sum(), antes.sum())
        antes = self.mascara()
        self.p.keyboard.down("Control")
        estado = "[...document.querySelectorAll('[data-dicom-tool=brush],[data-dicom-tool=eraser]')].map(b=>b.getAttribute('aria-pressed'))"
        self.assertEqual(self.p.evaluate(estado), ["false", "true"])
        self.p.keyboard.up("Control")
        self.assertEqual(self.p.evaluate(estado), ["true", "false"])
        self.arrastar("axial", *traco, tecla="Control")
        depois = self.mascara()
        self.assertLess(depois.sum(), antes.sum())
        self.assertFalse((depois & ~antes).any())
        self.assertEqual(self.p.evaluate(E + ".tool"), "brush")
        self.ferramenta("eraser")
        self.arrastar("axial", [.5, .58], [.6, .58], tecla="Control")
        self.assertLess(self.mascara().sum(), depois.sum())

    def test_deformar_nos_tres_planos_com_previa_igual_ao_que_se_grava(self):
        self.abrir()
        self.p.evaluate(E + ".roi=1;" + E + ".toolbar.refresh()")
        self.ferramenta("deform")
        self.assertTrue(self.p.locator(".rce-reach").is_visible())
        for plano, indice in (("axial", 19), ("coronal", 50), ("sagittal", 54)):
            with self.subTest(plano=plano):
                self.ativar(plano)
                self.ir(plano, indice)
                antes = na_tela(self.s)
                c = fatia(antes, plano, indice)
                linha = int(np.flatnonzero(c.any(axis=1)).mean())
                borda = np.flatnonzero(c[linha]).max() + 1
                alto, largo = c.shape
                de, para = [borda / largo, (linha + .5) / alto], [(borda + 5) / largo, (linha + .5) / alto]
                pedidos = len(self.pedidos)
                self.arrastar(plano, de, para, soltar=False)
                self.p.wait_for_function(E + ".pull?.changes.length")

                self.assertEqual(self.pedidos[pedidos:], [])
                np.testing.assert_array_equal(na_tela(self.s), antes)
                ler = "()=>Object.values(%s.planes).map(p=>p.layers.find(l=>l.roi===1)?.polygons)" % E
                previa = self.p.evaluate(ler)
                self.p.mouse.up()
                self.livre()
                self.bits(1)
                self.p.wait_for_function("!%s.pull" % E)
                self.assertEqual(self.p.evaluate(ler), previa)
                depois = na_tela(self.s)
                novo = np.flatnonzero(fatia(depois, plano, indice)[linha]).max() + 1
                self.assertAlmostEqual(novo, borda + 5, delta=1)
                self.p.locator('[data-dicom-tool="undo"]').click()
                self.livre()
                self.bits(1)
                np.testing.assert_array_equal(na_tela(self.s), antes)

    def test_deformar_so_este_corte_esc_e_longe_da_borda(self):
        self.abrir()
        self.p.evaluate(E + ".roi=1;" + E + ".toolbar.refresh()")
        self.ferramenta("deform")
        self.ir("axial", 19)
        antes = self.mascara()
        c = antes[19]
        linha = int(np.flatnonzero(c.any(axis=1)).mean())
        borda = np.flatnonzero(c[linha]).max() + 1
        de, para = [borda / 96, (linha + .5) / 96], [(borda + 4) / 96, (linha + .5) / 96]
        self.arrastar("axial", de, para, soltar=False)
        self.p.wait_for_function(E + ".pull?.changes.length")
        self.p.keyboard.press("Escape")
        self.p.mouse.up()
        self.assertIn("cancelado", self.estado())
        self.assertFalse(self.p.evaluate("!!%s.pull||%s.dirty" % (E, E)))
        self.arrastar("axial", [.03, .03], [.06, .03])
        self.assertIn("fora do círculo", self.estado())
        np.testing.assert_array_equal(self.mascara(), antes)
        self.assertEqual(len(self.s.undo_stack), 0)
        self.p.locator(".rce-reach select").select_option("0")
        self.arrastar("axial", de, para)
        self.bits(1)
        mudou = np.flatnonzero((self.mascara() != antes).any(axis=(1, 2)))
        self.assertEqual(mudou.tolist(), [19])

        for largura in (1920, 1600, 1500, 1366, 1280, 1024):
            self.p.set_viewport_size(dict(width=largura, height=900))
            self.p.wait_for_function("l=>innerWidth===l&&document.querySelector('.rdt-toolbar').getBoundingClientRect().height<50", arg=largura)

        self.ferramenta("brush")
        self.assertEqual(self.p.evaluate(E + ".toolbar.diameter"), 5)
        self.assertFalse(self.p.locator(".rce-reach").is_visible())

    def test_o_pincel_e_o_circulo_de_deformar_abrem_no_ultimo_tamanho(self):
        def de_novo():
            self.p.reload()
            for k in list(nucleo._SESSIONS):
                nucleo.close_session(k)
            self.p.evaluate("([b,rs])=>{RadaiContourEditor.open({inlineRoot:document.getElementById('root'),b,rs})}",
                            [radai_thumbnail.bilhete(str(self.pasta), self.uid), self.rs])
            self.p.wait_for_function(E + "?.initialReady && !%s.busy" % E, timeout=15000)
        self.abrir()
        for ferramenta, novo in (("brush", 12.5), ("deform", 42)):
            self.ferramenta(ferramenta)
            self.p.locator(".rdt-size input").fill(str(novo))
            self.p.locator(".rdt-size input").dispatch_event("change")
        de_novo()
        for ferramenta, novo in (("brush", 12.5), ("deform", 42), ("eraser", 12.5)):
            self.ferramenta(ferramenta)
            self.assertEqual(self.p.evaluate(E + ".toolbar.diameter"), novo, ferramenta)

        self.p.evaluate("localStorage.setItem('radai.editor.look',JSON.stringify({brush:900,deform:'x',line:3}))")
        de_novo()
        self.ferramenta("brush")
        self.assertEqual(self.p.evaluate(E + ".toolbar.diameter"), 5)

    def tracejado(self, plano):
        return self.p.evaluate("k=>%s.planes[k].layers.filter(l=>l.dashed).map(l=>[l.color,l.polygons.length])" % E, plano)

    def test_comparar_na_propria_tela_em_tracejado_sem_mexer_na_edicao(self):

        s = nucleo.Session(self.pasta, self.uid, sorted(self.pasta.glob("CT_*.dcm")))
        for n, nome, cor in ((1, "Heart_TS", [80, 255, 80]), (2, "Outra_ai", [255, 0, 255])):
            s.new_roi(nome, cor)
        s.mask(1)[14:24, 42:58, 44:64] = True
        s.mask(2)[14:24, 20:30, 20:30] = True
        for n in (1, 2):
            s.bump(n)
        self.abrir()

        self.p.evaluate(E + ".startCompare()")
        self.p.wait_for_function("document.querySelector('.rce-main>.rce-status').textContent.includes('só tem um RTSTRUCT')")

        outro = self.pasta / s.save()["basename"]
        self.addCleanup(outro.unlink)
        self.ir("axial", 19)
        self.p.evaluate("%s.dirty=true" % E)
        endereco, antes = self.p.url, self.mascara()
        self.p.evaluate(E + ".startCompare()")
        self.p.wait_for_function(E + ".compare?.bits.get(1)")
        self.livre()
        self.assertEqual(self.p.url, endereco)
        self.assertEqual(self.tracejado("axial"), [[[80, 255, 80], 1]])
        self.assertEqual([self.tracejado(k)[0][1] if self.tracejado(k) else 0 for k in ("coronal", "sagittal")], [1, 1])
        self.p.locator(".rce-compare-row", has_text="Outra_ai").click()
        self.p.wait_for_function(E + ".compare.bits.get(2)")
        self.assertEqual(len(self.tracejado("axial")), 2)

        self.p.locator('.rce-roi-row[data-name="heart_ai"] .rce-eye').click()
        self.assertEqual([c for c, _ in self.tracejado("axial")], [[255, 0, 255]])
        np.testing.assert_array_equal(self.mascara(), antes)
        self.assertEqual([r["name"] for r in self.s.state()["rois"]], ["Heart_ai", "Lung_L_ai", "Clip_ai"])
        self.assertTrue(self.p.evaluate(E + ".dirty"))

        self.p.evaluate(E + ".roi=1;" + E + ".toolbar.refresh()")
        self.ferramenta("brush")
        self.arrastar("axial", [.1, .5], [.1, .56])
        self.assertGreater(self.mascara().sum(), antes.sum())
        self.assertEqual(self.p.evaluate(E + ".compare.name"), outro.name)
        self.p.locator(".rce-compare-label select").select_option("")
        self.livre()
        self.assertFalse(self.p.evaluate("!!%s.compare" % E))
        self.assertEqual(self.tracejado("axial"), [])

    def test_sem_mascara_no_navegador_o_arrasto_vale_do_mesmo_jeito(self):
        self.abrir()
        self.p.evaluate(E + ".roi=1;" + E + ".toolbar.refresh()")
        self.ferramenta("deform")
        self.ir("axial", 19)
        antes = self.mascara()
        self.p.evaluate(E + ".bits.delete(1)")
        linha = int(np.flatnonzero(antes[19].any(axis=1)).mean())
        borda = np.flatnonzero(antes[19][linha]).max() + 1
        self.arrastar("axial", [borda / 96, (linha + .5) / 96], [(borda + 4) / 96, (linha + .5) / 96])
        self.assertGreater(self.mascara().sum(), antes.sum())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
