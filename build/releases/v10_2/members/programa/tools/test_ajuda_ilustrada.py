"""Todo botão de ajuda do Rodar agora abre a mesma janela, com 3D, axial, coronal e sagital do que ele explica."""
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sys
import unittest
from urllib.parse import urlsplit

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import radai_batch as lote
import radai_languages as linguas
import radai_phrases as frases
import radai_sets as conjuntos
import radai_task_help as fichas
import test_protocolos_coluna_ui as coluna

PASTA = APP / "data" / "ajuda-tasks"
TIRAS = {ident: f for ident, f in lote.FONTES_DAS_FIGURAS.items() if "cores" in f}

SEM_FIGURA = {"nv", "mse"}

SEM_TIRA_NA_TC = {"head_muscles", "hip_implant", "oculomotor_muscles", "teeth", "liver_lesions", "pleural_pericard_effusion"} | SEM_FIGURA
BOTOES = {"task": "hnlnl", "prot": "prostata", "p3d": "anatomia_toracica", "comp": "cads", "pp": "pp", "grav": "study",
          "peca": "externa", "achados": "achados"}
QUADROS = {"pt-BR": ["3D", "Axial", "Coronal", "Sagital"], "en": ["3D", "Axial", "Coronal", "Sagittal"],
           "ja": ["3D", "アキシャル", "コロナル", "サジタル"]}

NOMES_PROPRIOS = {"NV-Segment-CT"}

CITADO = {
    "olhos": "Eye", "cristalinos": "Lens", "quiasma": "OpticChiasm", "tratos ópticos": "OpticTract", "hipófise": "Pituitary", "haste": "PituitStalk",
    "condutos auditivos": "EAC", "tronco encefálico": "Brainstem", "orelhas internas": "Ear_Internal", "parótidas": "Parotid",
    "níveis cervicais": "Lvl_", "esternocleidomastoideos": "Sclmast", "platismas": "Platysma", "escalenos": "Scalene",
    "mamas?": "Breast", "pulmões": "Lung", "cavidades torácicas": ("Lung", "Cavity_Thorac"), "coração": "Heart", "traqueia": "Trachea", "esôfago": "Esophagus",
    "grandes vasos": "GreatArteries", "nódulos pulmonares": "lung_nodules", "artérias e veias do pulmão": "LungArteries", "miocárdio": "Myocardium",
    "ventrículo esquerdo|dois ventrículos|baço e ventrículos": "Ventricle", "dois átrios": "Atrium", "descendente anterior": "PRV_DA",
    "estômago": "Stomach", "fígado": ("Liver", "liver_segment"), "baço": "Spleen", "cavidade abdominal(?!, de onde)": ("Cavity_Abdomi", "Bag_Bowel_OAR"),
    "segmentos hepáticos": "liver_segment", "parede abdominal|musculatura abdominal": "Musc_Rectus",
    "cada vértebra": "Vertebrae", "corpos vertebrais|corpo vertebral": "vertebrae_bod", "discos": "intervertebra", "medula": "SpinalCord",
    "cauda equina": "CaudaEquina", "mesorreto": "Mesorectum", "costelas": "Ribs"}

FALTA_NA_FIGURA = {"abdome": {"Musc_Rectus", "liver_segment", ("Cavity_Abdomi", "Bag_Bowel_OAR")}, "abdominal_muscles": {"Musc_Rectus"},
                   "coluna": {"vertebrae_bod", "intervertebra"}}


def botoes(modalidade):
    """{cod: o que a janela daquele botão mostra}, para tudo o que tem botão de ajuda no Rodar agora."""
    op = lote.opcoes_da_tela(modalidade)
    todos = [op["base_item"], *op["tasks"], *op["protocolos"], *op["protocolos_3d"], *op["comparacao"]]
    return {t.get("task") or t["cod"]: t for t in todos}, op["figuras_da_ajuda"]


class Textos(unittest.TestCase):
    maxDiff = None

    def test_todo_texto_da_janela_tem_as_doze_linguas(self):
        tabela = {linguas.normalizar(l[0]) for l in frases.TABELA if len(l) >= 12 and all(str(c).strip() for c in l[:12])}
        marca = r"%s|%d|\{\d+\}"
        moldes = [re.compile(r"(\S+)".join(map(re.escape, re.split(marca, k)))) for k in tabela if re.search(marca, k) and len(re.sub(marca, "", k)) >= 12]
        i = lote.PAGINA.index("function _ajudaDoPainel(")
        fixo = lote.PAGINA[i:lote.PAGINA.index("\n}\n", i)] + fichas.JS
        onde = {t: "texto fixo da janela" for t in re.findall(r"data-radai-frase[^>]*>([^<'\"+]{3,})<", fixo)}
        self.assertGreater(len(onde), 12)
        for modalidade in ("CT", "MR"):
            itens, figuras = botoes(modalidade)
            for cod, t in itens.items():
                textos = [t.get(c) for c in ("rotulo", "caixa", "ajuda", "bloqueio", "bloqueio_do_peso", "porque_nao")] + list(t.get("avisos") or [])
                textos += [r["rot"] for r in t.get("ficha") or []] + [r["val"] for r in t.get("ficha") or [] if r.get("frase")]
                textos += [f["legenda"] for f in (t.get("figuras") or []) + figuras.get(cod, [])]
                onde.update({texto: "%s, %s" % (modalidade, cod) for texto in textos if texto})
        falta = {t: o for t, o in onde.items() if t not in NOMES_PROPRIOS and linguas.normalizar(t) not in tabela
                 and not any(m.fullmatch(linguas.normalizar(t)) for m in moldes)}
        self.assertEqual(falta, {}, "a janela mostraria isto em português nas outras línguas: ponha a frase em radai_phrases.TABELA")

    def test_a_figura_mostra_o_que_o_texto_cita(self):
        itens, _ = botoes("CT")
        for cod, t in itens.items():
            nomes = [n for f in TIRAS.values() if cod in f["tasks"] for n, *_ in f["cores"]]
            if not nomes:
                continue
            mostra = lambda comeco: any(n.startswith(comeco) for n in nomes)
            for trecho in re.split(r"(?<=[.;])\s+", "%s. %s" % (t["rotulo"], t.get("ajuda") or "")):
                citados = {c for palavra, c in CITADO.items() if re.search(r"\b(%s)\b" % palavra, trecho, re.I)}
                with self.subTest(cod=cod, trecho=trecho):
                    if re.search(r"\bnão sa(i|em)\.$", trecho) and not trecho.startswith("Sem "):
                        self.assertEqual([c for c in citados if mostra(c)], [], "a figura mostra o que o texto diz que não sai")
                    elif not re.search(r"\b(não|sem)\b|só FULL", trecho, re.I):
                        citados |= {n for n in re.findall(r"\b([A-Z]\w+)_ai\b", trecho) if not re.search("UNION|LNL_", n)}
                        falta = {c for c in citados if not mostra(c)}
                        self.assertEqual(falta, falta & FALTA_NA_FIGURA.get(cod, set()), "o texto cita, e a figura não mostra")

    def test_comparador_mostra_o_resultado_do_proprio_modelo(self):
        sufixo = {c["cod"]: c["sufixo"] for c in conjuntos.CONJUNTOS}
        for c in lote.COMPARACAO_DA_TELA:
            nomes = [n for f in TIRAS.values() if c["cod"] in f["tasks"] for n, *_ in f["cores"]]
            with self.subTest(comparador=c["cod"]):
                self.assertEqual(any(n.endswith(sufixo[c["cod"]]) for n in nomes), c["cod"] not in SEM_FIGURA, nomes)
                self.assertEqual([n for n in nomes if not n.endswith((sufixo[c["cod"]], sufixo["ts"]))], [], "resultado de outro modelo")


class Tiras(unittest.TestCase):
    def test_arquivo_formato_peso_e_credito(self):
        from PIL import Image
        self.assertGreater(len(TIRAS), 30)
        for ident, f in TIRAS.items():
            with self.subTest(tira=ident):
                dados = (PASTA / (ident + ".webp")).read_bytes()
                self.assertLessEqual(len(dados), 90_000)
                self.assertEqual(sha256(dados).hexdigest(), f["sha256"])
                with Image.open(io.BytesIO(dados)) as im:
                    self.assertEqual((im.format, im.size), ("WEBP", (1440, 348)))
                    self.assertFalse(im.getexif())
                self.assertEqual(f["licenca"], "CC BY 4.0")
                self.assertIn("creativecommons.org/licenses/by/4.0", f["licenca_url"])
                for campo in ("tasks", "tipo", "titulo", "autor", "url", "transformacao", "publicacao"):
                    self.assertTrue(f[campo], campo)
                self.assertRegex(f["titulo"], r"TotalSegmentator .*v2\.0\.1.* s\d{4}$")
                for nome, *cores in f["cores"]:
                    self.assertTrue(nome)
                    for cor in cores:
                        self.assertRegex(cor, r"^#[0-9a-f]{6}$")

    def test_todo_botao_da_tc_tem_tira_ou_esta_na_lista_do_que_falta(self):
        op = lote.opcoes_da_tela("CT")
        por = {t["task"]: t["figuras"] for t in [op["base_item"], *op["tasks"]]}
        por.update(op["figuras_da_ajuda"])
        for cod in [p["cod"] for p in op["protocolos"] + op["protocolos_3d"] + op["comparacao"]] + ["study", "full", "pp"]:
            self.assertIn(cod, por)
        sem = {cod for cod, figuras in por.items() if not any("cores" in (f["fonte"] or {}) for f in figuras)}
        self.assertEqual(sem, SEM_TIRA_NA_TC, "botão novo pede uma receita em tools/tiras_da_ajuda.py ou entra na lista do que falta")
        for cod, figuras in por.items():
            tiras = [i for i, f in enumerate(figuras) if "cores" in (f["fonte"] or {})]
            self.assertEqual(tiras, list(range(len(tiras))), "a tira vem antes do atlas em " + cod)
            self.assertEqual(bool(figuras), cod not in SEM_FIGURA, cod)

    def test_na_rm_a_tira_de_tc_so_aparece_no_comparador_que_e_de_tc(self):
        op = lote.opcoes_da_tela("MR")
        por = {t["task"]: t["figuras"] for t in [op["base_item"], *op["tasks"]]}
        por.update(op["figuras_da_ajuda"])
        for cod, figuras in por.items():
            self.assertEqual(bool(figuras), cod not in SEM_FIGURA, cod)
            self.assertEqual(any("cores" in (f["fonte"] or {}) for f in figuras), cod == "cads", cod)


class Gerador(unittest.TestCase):
    """O desenho, numa cabeça sintética: pele, calota, nariz à frente e uma marca à direita, na frente e em cima."""

    @classmethod
    def setUpClass(cls):
        import numpy as np
        import tiras_da_ajuda as gerador
        cls.np, cls.g = np, gerador
        eixo = np.arange(-110, 110, 2.0)
        x, y, z = np.meshgrid(eixo, eixo, eixo, indexing="ij")
        raio = np.sqrt(x ** 2 + y ** 2 + z ** 2)
        cls.tc = np.full(raio.shape, -1000, np.int16)
        cls.tc[(raio < 70) | (np.sqrt(x ** 2 + (y - 78) ** 2 + (z + 10) ** 2) < 14)] = 40
        cls.tc[(raio > 60) & (raio < 66)] = 900
        cls.matriz = np.diag([2.0, 2.0, 2.0, 1.0])
        cls.matriz[:3, 3] = -110
        cls.cubo = lambda s, nome, cx: gerador.Estrutura(nome, *gerador.recorte(
            (abs(x - cx) < 10) & (abs(y - 30) < 10) & (abs(z - 30) < 10), cls.matriz))

    def test_direita_do_paciente_a_esquerda_e_frente_da_sagital_a_esquerda(self):
        marca = self.cubo("Eye_R", 30)
        marca.cor = (255, 0, 0)
        for plano, centro in (("axial", (0, 0, 30)), ("coronal", (0, 30, 0)), ("sagital", (30, 0, 0))):
            with self.subTest(plano=plano):
                img, nomes = self.g.quadro_do_corte(self.tc, self.matriz, plano, centro, 220, [marca], {})
                self.assertEqual(nomes, ["Eye_R"])
                img = img.astype(int)
                linhas, colunas = self.np.nonzero(img[..., 0] - img[..., 1] > 80)
                self.assertGreater(linhas.size, 40)
                self.assertLess(colunas.max(), self.g.QUADRO / 2)
                self.assertLess(linhas.max(), self.g.QUADRO / 2)

    def test_perfil_do_rosto_nao_entra_no_corte_sagital(self):
        frente = {}
        for cabeca in (False, True):
            img, _ = self.g.quadro_do_corte(self.tc, self.matriz, "sagital", (0, 0, 0), 220, [], {"cabeca": cabeca})
            frente[cabeca] = int(self.np.flatnonzero((img.max(axis=2) > 90).any(axis=0))[0])
        nariz, osso = (int(self.g.QUADRO * (0.5 - y / 220)) for y in (92, 66))
        self.assertAlmostEqual(frente[False], nariz, delta=6)
        self.assertAlmostEqual(frente[True], osso, delta=9)

    def test_par_com_o_lado_trocado_para_o_desenho(self):
        self.g.conferir_lados("certo", [self.cubo("Eye_R", 30), self.cubo("Eye_L", -30)])
        with self.assertRaises(SystemExit):
            self.g.conferir_lados("trocado", [self.cubo("Eye_R", -30), self.cubo("Eye_L", 30)])


class Janela(unittest.TestCase):
    pronto, abrir_serie = (getattr(coluna.ColunaDosProtocolos, n) for n in ("pronto", "abrir_serie"))

    def serve(self, route):
        caminho = urlsplit(route.request.url).path
        if caminho.startswith("/api/lote/ajuda/"):
            r = self.api.get(caminho)
            return route.fulfill(status=r.status_code, content_type=r.headers.get("content-type", ""), body=r.content)
        if caminho == linguas.ROTA_JS:
            return route.fulfill(content_type="application/javascript", body=linguas.corpo_js())
        return coluna.ColunaDosProtocolos.serve(self, route)

    def setUp(self):
        coluna.ColunaDosProtocolos.setUp(self)
        self.erros = []
        self.page.on("pageerror", lambda e: self.erros.append(str(e)))
        self.addCleanup(lambda: self.assertEqual(self.erros, []))
        self.page.set_viewport_size({"width": 1366, "height": 768})
        self.na_lingua("pt-BR")

    def na_lingua(self, lingua):
        p = self.page
        p.evaluate("l => { localStorage.setItem('radai_idioma', l); localStorage.setItem('radai-lang', l) }", lingua)
        p.goto("http://suite.test/lote")
        p.wait_for_function("typeof OPC !== 'undefined' && OPC.CT && OPC.MR")
        self.abrir_serie("CT")
        p.locator(".p4-comparar").click()

        p.evaluate("document.querySelectorAll('.p4-pc').forEach(e => { e.hidden = false })")

    def janela(self):
        return self.page.locator(".ui-modal-veu.vis .tk-modal-ficha")

    def botao(self, tipo, cod):
        return self.page.locator('[data-p4-aj="%s"][data-cod="%s"]' % (tipo, cod) if tipo != "pp" else '[data-p4-aj="pp"]').first

    def fechar(self):
        self.page.keyboard.press("Escape")
        self.page.locator(".tk-modal-ficha").wait_for(state="detached")

    def test_todo_tipo_abre_a_mesma_janela_com_as_quatro_vistas(self):
        p = self.page
        tipos = set(p.locator("[data-p4-aj]").evaluate_all("bs => bs.map(b => b.dataset.p4Aj)"))
        self.assertEqual(tipos, set(BOTOES), "tipo novo de botão entra neste teste")
        self.assertFalse(self.botao("grav", "full").is_visible(), "o FULL só sai no Estudo Anatômico")
        for tipo, cod in [*BOTOES.items(), ("task", "teeth")]:
            with self.subTest(tipo=tipo, cod=cod):
                b = self.botao(tipo, cod)
                self.assertEqual(b.get_attribute("aria-haspopup"), "dialog")
                b.focus()
                p.keyboard.press("Enter")
                j = self.janela()
                j.wait_for()
                img = j.locator("figure img").first
                img.evaluate("i => i.decode()")
                largura, alt = img.evaluate("i => i.naturalWidth"), img.get_attribute("alt")
                quadros = j.locator(".tk-tira .tk-quadros span").all_inner_texts()
                foco = p.evaluate("document.activeElement.className")
                self.fechar()
                self.assertGreater(largura, 300)
                self.assertTrue(alt)
                self.assertEqual(quadros, [] if cod in SEM_TIRA_NA_TC else QUADROS["pt-BR"])
                self.assertIn("ui-modal-x", foco)
                self.assertTrue(b.evaluate("e => e === document.activeElement"), "o foco volta para o botão")
        self.assertEqual(p.locator(".ui-balao-flutuante").count(), 0)

    def test_passar_o_mouse_e_focar_nao_abrem_balao(self):
        p = self.page
        for tipo, cod in BOTOES.items():
            with self.subTest(tipo=tipo):
                b = self.botao(tipo, cod)
                b.scroll_into_view_if_needed()
                b.hover()
                b.focus()
                p.wait_for_timeout(350)
                self.assertEqual(p.locator(".ui-balao-flutuante").count(), 0)
                self.assertEqual(b.locator(".ui-balao").count(), 0)
                self.assertEqual(p.locator(".tk-modal-ficha").count(), 0)

    def test_ligar_pelo_nome_nao_abre_janela(self):
        p = self.page
        linha = p.locator('[data-ln-task="hnlnl"]')
        with p.expect_response(lambda r: r.url.endswith("/previa_da_entrega")):
            linha.locator(".sw-rot").click()
        self.pronto()
        p.wait_for_timeout(350)
        self.assertTrue(p.locator('input[data-task="hnlnl"]').is_checked())
        self.assertEqual(p.locator(".tk-modal-ficha").count(), 0)
        self.botao("task", "hnlnl").click()
        self.janela().wait_for()
        self.assertTrue(p.locator('input[data-task="hnlnl"]').is_checked(), "abrir a ajuda não mexe na chave")

    def test_figura_que_a_estacao_nao_tem_sai_da_janela(self):
        amostra = "/api/fast/preview/thorax/2"
        self.assertIn(amostra, [f["url"] for f in lote.opcoes_da_tela("CT")["base_item"]["figuras"]])
        self.botao("task", "total_v3").evaluate("b => b.click()")
        j = self.janela()
        j.wait_for()
        j.locator(".ui-modal-corpo").evaluate("c => c.scrollTo(0, c.scrollHeight)")
        j.locator('img[src="%s"]' % amostra).wait_for(state="detached")
        self.assertEqual(j.locator(".tk-tira img").count(), 1)

    def test_cabe_na_tela_e_rola_pelo_teclado(self):
        p = self.page
        for largura, altura in ((1366, 768), (1920, 1080)):
            p.set_viewport_size({"width": largura, "height": altura})
            for tipo, cod in (("task", "hnlnl"), ("prot", "torax"), ("grav", "study")):
                with self.subTest(tela=largura, cod=cod):
                    self.botao(tipo, cod).evaluate("b => b.click()")
                    j = self.janela()
                    j.wait_for()
                    j.locator(".tk-tira img").first.evaluate("i => i.decode()")
                    c = j.evaluate("""e => { const r = e.getBoundingClientRect(), b = e.querySelector('.ui-modal-corpo'),
                        i = e.querySelector('.tk-tira img').getBoundingClientRect(), y = b.scrollTop;
                        return {caixa: [r.left, r.top, innerWidth - r.right, innerHeight - r.bottom], larga: b.scrollWidth - b.clientWidth,
                                tira: i.width, alta: i.bottom - innerHeight, rola: b.scrollHeight - b.clientHeight} }""")
                    self.assertGreaterEqual(min(c["caixa"]), 0)
                    self.assertLessEqual(c["larga"], 0, "sem rolagem de lado")
                    self.assertGreater(c["tira"], 1100, "a tira fica grande o bastante para se ler")
                    self.assertLessEqual(c["alta"], 0, "a tira inteira aparece sem rolar")
                    if c["rola"] > 60:
                        p.keyboard.press("ArrowDown")
                        p.wait_for_function("document.querySelector('.tk-modal-ficha .ui-modal-corpo').scrollTop > 20")
                    self.fechar()

    def test_nomes_dos_quadros_na_lingua_da_pagina(self):
        p = self.page
        for lingua in ("en", "ja"):
            with self.subTest(lingua=lingua):
                self.na_lingua(lingua)
                self.botao("prot", "torax").evaluate("b => b.click()")
                j = self.janela()
                j.wait_for()
                p.wait_for_function("n => [...document.querySelectorAll('.tk-quadros span')].map(s => s.textContent).join() === n",
                                    arg=",".join(QUADROS[lingua]))
                self.assertNotIn("TC pública", j.inner_text())

    def test_explicacao_e_aviso_dos_niveis_cervicais_na_lingua_da_pagina(self):
        t = botoes("CT")[0]["hnlnl"]
        linhas = {l[0]: l for l in frases.TABELA}
        for lingua in ("de", "ar", "bn"):
            with self.subTest(lingua=lingua):
                self.na_lingua(lingua)
                self.botao("task", "hnlnl").evaluate("b => b.click()")
                self.janela().wait_for()
                for frase in (t["ajuda"], *t["avisos"]):
                    self.assertTrue(frase in linhas, "sem tradução: " + frase)
                    self.page.wait_for_function("t => document.querySelector('.tk-modal-ficha').innerText.includes(t)",
                                                arg=linhas[frase][1 + frases.CODIGOS.index(lingua)])


if __name__ == "__main__":
    unittest.main()
