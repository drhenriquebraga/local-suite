"""Metástases na tela: tabela, lesão ampliada, 3D e Reconstrução 3D, com uma lesão e um vaso de medida conhecida."""
import json
import os
import re
import struct
import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
NEURO = RAIZ / "modulos/NEURO_RT/code"
for pasta in (RAIZ / "app", NEURO):
    sys.path.insert(0, str(pasta))
WEB = NEURO / "web"
IDIOMAS = ["pt-BR", "en", "es", "de", "fr", "it", "pl", "ja", "zh-CN", "ar", "ko", "bn"]
RAIO, TUBO, PASSO = 6.0, 1.5, 0.5
CENTRO = [10.0, -20.0, 30.0]
VASO_X = 9.0
COR = {"lesion": [239, 123, 253], "vessel": [92, 178, 99]}
BAIXO, ALTO, GRADE = [-40.0, -70.0, -20.0], [60.0, 30.0, 80.0], [1.0, 1.0, 1.0]
SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 101 101"><rect width="101" height="101" fill="#333"/>'
       '<path data-roi="r1" d="M40 40h10v10z" fill="#e7f"/></svg>')


def lesao(numero, centro, inverter=False, **extra):
    """Esfera de 6 mm e tubo de 1,5 mm de raio a 9 mm do centro dela, ao longo de z."""
    forma = (64, 72, 80)
    eixos = np.array([[0, 0, -1.0 if inverter else 1.0], [0, 1.0, 0], [1.0, 0, 0]])
    centro = np.array(centro)
    origem = centro - (eixos * (np.array(forma) // 2)[:, None] * PASSO).sum(0)
    k, j, i = np.meshgrid(*(np.arange(n) * PASSO for n in forma), indexing="ij")
    ponto = origem + k[..., None] * eixos[0] + j[..., None] * eixos[1] + i[..., None] * eixos[2]
    raio = np.sqrt(((ponto - centro) ** 2).sum(-1)) - RAIO
    tubo = np.hypot(ponto[..., 0] - centro[0] - VASO_X, ponto[..., 1] - centro[1]) - TUBO
    byte = lambda d: np.clip(np.round(128 + 32 * d), 0, 255).astype(np.uint8)
    imagem = np.where((raio < 0) | (tubo < 0), 210, 60).astype(np.uint8)
    linha = {"number": numero, "file": "lesao_%03d.bin" % numero, "shape": list(forma), "spacing_mm": [PASSO] * 3,
             "origin_lps": origem.tolist(), "axes_lps": eixos.tolist(), "center_lps": centro.tolist(),
             "volume_cm3": .905, "network_volume_cm3": 1.1, "long_axis_mm": 12.0, "short_axis_mm": 11.8, "diameter_3d_mm": 12.1,
             "state": "refined", "reason": None, "uncertain": .07,
             "vessel": {"distance_mm": 1.5, "caliber_mm": 3.0, "touches": False}, "warnings": ["borda_incerta"], **extra}
    return linha, imagem.tobytes() + byte(raio).tobytes() + byte(tubo).tobytes()


def exemplo():
    linhas, arquivos = [], {}
    for args, extra in [((1, CENTRO), {}), ((2, [-10.0, 0.0, 50.0], True), {
            "state": "kept", "reason": "sem_borda", "vessel": {"distance_mm": 0, "caliber_mm": None, "touches": True},
            "warnings": ["borda_mantida", "encosta_em_estrutura_que_realca", "codigo_de_amanha"]})]:
        linha, dados = lesao(*args, **extra)
        linhas.append(linha)
        arquivos[linha["file"]] = dados
    return {"schema": "neuro-rt/lesions/1", "engine": 1, "lesions": linhas, "vessels": "ok"}, arquivos


def malha(centro):
    from skimage.measure import marching_cubes
    import radai_bolus
    k, j, i = np.meshgrid(*(np.arange(17.0) - 8,) * 3, indexing="ij")
    v, f, _, _ = marching_cubes(np.sqrt(k * k + j * j + i * i), RAIO)
    return radai_bolus.stl_binario((v - 8)[:, ::-1] + centro, f, cabecalho=b"teste")


def cena():
    planos = {n: {"count": 101, "center": 50, "slices": ["corte.svg"] * 101} for n in ("axial", "coronal", "sagittal")}
    roi = {"id": "r1", "roi_name": "Metastasis_ai", "label": "Metastasis_ai", "color": COR["lesion"], "mesh": "r1.stl",
           "volume_cm3": 1.8, "model_id": "MRI_Metastasis", "class_id": "tumor"}
    return {"schema": "neuro-rt/view/2", "orientation": "LPS", "planes": planos, "rois": [roi], "bounds": [BAIXO, ALTO],
            "render_spacing_xyz_mm": GRADE}


class Servidor:
    """Responde a página pelo navegador, sem porta aberta."""

    def __init__(self, com_lesoes=True, dados=None, arquivos=None, cena_=None, paginas=None):
        self.com_lesoes = com_lesoes
        padrao, bins = exemplo()
        self.dados, self.arquivos = dados or padrao, arquivos or bins
        self.cena, self.paginas = cena_ or cena(), paginas or {}
        self.pedidos = []

    def pagina(self, nome):
        if nome not in self.paginas:
            if nome == "estudo":
                from integration.radai_neuro_screen import pagina_resultados
                self.paginas[nome] = pagina_resultados()
            else:
                import radai_menu
                import radai_recon3d_screen as tela
                self.paginas[nome] = radai_menu.aplicar(tela.pagina("geral"), "recon_anatomia")
        return self.paginas[nome]

    def __call__(self, rota):
        url = urlsplit(rota.request.url)
        caminho = unquote(url.path)
        self.pedidos.append(caminho)
        if caminho in ("/estudo", "/recon3d/anatomia"):
            return rota.fulfill(body=self.pagina("estudo" if caminho == "/estudo" else "recon"), content_type="text/html; charset=utf-8")
        if caminho.startswith("/neuro/") and not caminho.startswith("/neuro/api/"):
            arquivo = WEB / caminho[len("/neuro/"):]
            tipo = {".js": "application/javascript", ".css": "text/css", ".json": "application/json"}.get(arquivo.suffix)
            if tipo and arquivo.is_file():
                return rota.fulfill(body=arquivo.read_bytes(), content_type=tipo + "; charset=utf-8")
            return rota.fulfill(status=404, body="")
        nomes = ["view.json", "corte.svg", *self.arquivos_da_cena(), *(["lesoes.json", *self.arquivos] if self.com_lesoes else [])]
        estudo = {"study_id": "caso", "request_id": "p", "revision": 1, "reference_ticket": "ref", "status": "completed",
                  "export_status": "completed", "requested_model_ids": ["MRI_Metastasis"], "models": [],
                  "artifacts": [{"artifact_id": n, "kind": "lesion" if n.startswith("les") else "view", "logical_name": n} for n in nomes]}
        if caminho == "/neuro/api/status":
            return rota.fulfill(json={"token": "t", "state": "ready", "tools": []})
        if caminho == "/neuro/api/studies":
            return rota.fulfill(json={"results": [estudo]})
        if caminho == "/neuro/api/studies/caso":
            return rota.fulfill(json=estudo)
        if caminho.startswith("/neuro/api/studies/caso/artifacts/"):
            return self.artefato(rota, caminho.rsplit("/", 1)[1])
        if caminho == "/api/recon3d/estado":
            return rota.fulfill(json={"forma": [101, 101, 101], "segmentada": True, "cranial": 1, "modalidade": "MR"})
        if caminho == "/api/recon3d/lesoes":
            if not self.com_lesoes or parse_qs(url.query).get("b") != ["fixture"]:
                return rota.fulfill(json={})
            import radai_recon3d_lesoes
            leitor = type("L", (), {"lesions": lambda _s, **k: (self.dados, "caso", {n: n for n in self.arquivos})})()
            indices = lambda lps: [(lps[k] - BAIXO[k]) / GRADE[k] for k in (2, 1, 0)]
            return rota.fulfill(json=radai_recon3d_lesoes.ler(leitor, "fixture", "uid", lambda: {
                "indices": indices, "forma": [101, 101, 101], "adquirido": GRADE}))
        if caminho == "/api/recon3d/projecao":
            return rota.fulfill(content_type="image/svg+xml", body=SVG)
        if caminho.endswith(".js"):
            return rota.fulfill(content_type="application/javascript", body="")
        return rota.fulfill(json={})

    def arquivos_da_cena(self):
        return [r["mesh"] for r in self.cena["rois"] if r.get("mesh")]

    def artefato(self, rota, nome):
        if nome == "view.json":
            return rota.fulfill(json=self.cena)
        if nome == "lesoes.json":
            return rota.fulfill(json=self.dados)
        if nome.endswith(".stl"):
            return rota.fulfill(body=malha(CENTRO), content_type="application/octet-stream")
        if nome in self.arquivos:
            return rota.fulfill(body=self.arquivos[nome], content_type="application/octet-stream")
        return rota.fulfill(body=SVG, content_type="image/svg+xml")


class Textos(unittest.TestCase):
    def setUp(self):
        self.frases = json.loads((WEB / "lesions-i18n.json").read_text(encoding="utf-8"))
        self.js = (WEB / "lesions.js").read_text(encoding="utf-8")

    def test_doze_idiomas_com_as_mesmas_frases(self):
        self.assertEqual(sorted(self.frases), sorted(IDIOMAS))
        base = self.frases["pt-BR"]
        for idioma, tabela in self.frases.items():
            self.assertEqual(list(tabela), list(base), idioma)
            for chave, texto in tabela.items():
                self.assertTrue(texto.strip(), (idioma, chave))
                self.assertEqual(texto.count("%s"), chave.count("%s"), (idioma, chave))
                self.assertNotIn("\u2014", texto)

    def test_toda_frase_da_tela_tem_traducao(self):
        usadas = {x for x in re.findall(r"'((?:[^'\\]|\\.)*)'", self.js) if re.match(r"(?:[A-ZÀ-Ú][\wÀ-ú]{3}|%s )", x)}
        self.assertEqual(usadas - set(self.frases["pt-BR"]) - {"Escape", "ArrowLeft"}, set())

    def test_todo_codigo_do_calculo_tem_frase(self):
        import radai_lesao_rm as calculo
        bloco = lambda nome: self.js.split("const %s = {" % nome)[1].split("\n  };")[0]
        for codigo in calculo.AVISOS:
            if codigo != "borda_mantida":
                self.assertRegex(bloco("WARNINGS"), r"\b%s:" % codigo)
        for codigo in calculo.MOTIVOS:
            if codigo:
                self.assertRegex(bloco("REASONS"), r"\b%s:" % codigo)
        from neuro_rt.lesion_refine import VESSEL_REASONS
        for codigo in VESSEL_REASONS:
            self.assertRegex(bloco("VESSELS"), r"\b%s:" % codigo)

    def test_estudo_sem_borda_fina_diz_o_motivo_nos_doze_idiomas(self):
        from neuro_rt.lesion_refine import BORDER_REASONS
        estudo = (WEB / "study.js").read_text(encoding="utf-8")
        bloco = estudo.split("const borderReasons = {")[1].split("};")[0]
        frases = json.loads((WEB / "study-i18n.json").read_text(encoding="utf-8"))
        motivos = dict(re.findall(r"(\w+):'([^']+)'", bloco))
        self.assertEqual(sorted(motivos), sorted(BORDER_REASONS))
        for idioma in IDIOMAS:
            self.assertEqual([m for m in motivos.values() if m not in frases[idioma]], [], idioma)


class VistasDoEstudo(unittest.TestCase):
    """As vistas do estudo levam as lesões e a malha fina; sem o pacote, ou com ele estragado, saem como antes."""

    def montar(self, pacote):
        import tempfile
        import SimpleITK as sitk
        from neuro_rt import lesion_refine
        from neuro_rt.build_study_views import build_study_views
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        job = Path(pasta.name).resolve()
        for nome in ("inputs", "masks", "lesions"):
            (job / nome).mkdir()
        linha, dados = lesao(1, CENTRO)
        k, j, i = np.meshgrid(*(np.arange(40.0),) * 3, indexing="ij")
        origem = np.array(CENTRO) - 20
        dentro = np.sqrt((k - 20) ** 2 + (j - 20) ** 2 + (i - 20) ** 2) < RAIO
        for nome, valor in (("inputs/reference", 100 + 200.0 * dentro), ("masks/m", dentro)):
            imagem = sitk.GetImageFromArray(valor.astype(np.float32 if "ref" in nome else np.uint8))
            imagem.SetOrigin(origem.tolist())
            sitk.WriteImage(imagem, str(job / (nome + ".nii.gz")))
        guardado = job / "lesions/lesions.npz"
        if pacote == "bom":
            blocos = np.frombuffer(dados, np.uint8).reshape(3, *linha["shape"])
            resumo = {"schema": lesion_refine.SCHEMA, "engine": 1, "lesions": [linha], "vessels": "ok"}
            np.savez(guardado, summary=np.frombuffer(json.dumps(resumo).encode(), np.uint8), fine=np.array(True),
                     crop0_image=blocos[0], crop0_lesion=blocos[1], crop0_vessel=blocos[2])
        elif pacote:
            guardado.write_bytes(b"estragado")
        mascara = {"model_id": "MRI_Metastasis", "class_id": "tumor", "path": str(job / "masks/m.nii.gz"), "space": "reference",
                   "provenance": {"lesion_package": str(guardado)} if pacote else {}}
        (job / "study-manifest.json").write_text(json.dumps({"schema": "neuro-rt/result/2", "revision": 1, "artifacts": [], "results": [
            {"model_id": "MRI_Metastasis", "status": "completed", "masks": [mascara]}]}), encoding="utf-8")
        self.cena = build_study_views(job, RAIZ / "app")
        self.cena = build_study_views(job, RAIZ / "app")
        roi, = self.cena["rois"]
        stl = (job / "views" / roi["mesh"]).read_bytes()
        n, = struct.unpack_from("<I", stl, 80)
        cantos = np.array([struct.unpack_from("<9f", stl, 84 + 50 * t + 12) for t in range(n)]).reshape(-1, 3)
        artefatos = json.loads((job / "study-manifest.json").read_text(encoding="utf-8"))["artifacts"]
        self.assertEqual(len({a["logical_name"] for a in artefatos}), len(artefatos))
        return roi, np.linalg.norm(cantos - CENTRO, axis=1), [a["logical_name"] for a in artefatos if a["kind"] == "lesion"]

    def test_com_o_pacote(self):
        roi, raios, nomes = self.montar("bom")
        self.assertEqual(sorted(nomes), ["lesao_001.bin", "lesoes.json"])
        self.assertEqual(roi["volume_cm3"], .905)
        self.assertLess(float(np.abs(raios - RAIO).max()), .1)

    def test_sem_pacote_ou_com_ele_estragado(self):
        for pacote in (None, "estragado"):
            roi, raios, nomes = self.montar(pacote)
            self.assertEqual(nomes, [])
            self.assertGreater(float(np.abs(raios - RAIO).max()), .3)
            self.assertAlmostEqual(roi["volume_cm3"], .9, delta=.05)


class LesoesDaSerie(unittest.TestCase):
    """A Reconstrução 3D pede as lesões pela série aberta, e recebe as da revisão mais nova dela."""

    def setUp(self):
        import tempfile
        from types import SimpleNamespace as N
        from integration.neuro_native_review import NeuroReview
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        manifestos = []
        for quando, (estudo, serie, com) in enumerate([("velho", "1.2", True), ("novo", "1.2", True), ("sem", "1.2", False), ("outra", "9.9", True)]):
            arquivo = Path(pasta.name) / (estudo + ".json")
            arquivo.write_text(json.dumps({"lesions": [], "de": estudo}), encoding="utf-8")
            os.utime(arquivo, (1000 + quando, 1000 + quando))
            registro = {"kind": "lesion", "logical_name": "lesoes.json", "artifact_id": estudo, "path": str(arquivo)}
            manifestos.append(N(study_id=estudo, reference=N(series_uid=serie), artifacts=[registro] if com else [], results=[]))
        por_id = {m.study_id: m for m in manifestos}
        loja = N(iter_with_metastases=lambda serie: ((k, m) for k, m in enumerate(manifestos) if m.reference.series_uid == serie and m.study_id != 'sem'), load_manifest=lambda i, r: por_id[i],
                 resolve_artifact=lambda i, a: N(path=Path(por_id[i].artifacts[0]["path"])))
        self.revisao = NeuroReview(N(studies=N(store=loja)), None)

    def test_a_mais_nova_da_serie_aberta(self):
        dados, estudo, nomes = self.revisao.lesions(series_uid="1.2")
        self.assertEqual((dados["de"], estudo, nomes), ("novo", "novo", {"lesoes.json": "novo"}))

    def test_estudo_sem_medidas_diz_o_motivo(self):
        from types import SimpleNamespace as N
        import radai_recon3d_lesoes
        sem = self.revisao.store.load_manifest("sem", 1)
        for mascaras, avisos, motivo in (([1], [N(code="fine_border_unavailable", details={"reason": "failed"})], "failed"), ([], [], "none_found")):
            sem.results = [N(model_id="MRI_Metastasis", status="completed" if mascaras else "empty", masks=mascaras, warnings=avisos)]
            dados = radai_recon3d_lesoes.ler(self.revisao, "neuro:sem:1", "", None)["dados"]
            self.assertEqual((dados["lesions"], dados["notice"]), ([], motivo))
            self.assertIn(motivo + ":'", (WEB / "lesions.js").read_text(encoding="utf-8").split("const NOTICES")[1])

    def test_serie_sem_lesoes_medidas(self):
        self.assertIsNone(self.revisao.lesions(series_uid="3.3"))
        self.assertIsNone(self.revisao.lesions("sem", 1))
        import radai_recon3d_lesoes
        self.assertEqual(radai_recon3d_lesoes.ler(self.revisao, "x", "3.3", None), {})


class Tela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.play = sync_playwright().start()
        cls.addClassCleanup(cls.play.stop)
        cls.navegador = cls.play.chromium.launch(channel="chrome")
        cls.addClassCleanup(cls.navegador.close)
        cls.paginas = {}
        for nome in ("estudo", "recon"):
            Servidor(paginas=cls.paginas).pagina(nome)

    def abrir(self, caminho="/estudo", largura=1400, **opcoes):
        servidor = Servidor(paginas=self.paginas, **opcoes)
        contexto = self.navegador.new_context(viewport={"width": largura, "height": 1000}, reduced_motion="reduce")
        self.addCleanup(contexto.close)
        contexto.add_init_script("try{localStorage.setItem('radai_idioma','pt-BR')}catch(e){}")
        pagina = contexto.new_page()
        pagina.set_default_timeout(45000)
        self.erros = []
        pagina.on("pageerror", lambda e: self.erros.append(str(e)))
        pagina.route("**/*", servidor)
        pagina.goto("http://127.0.0.1" + caminho, wait_until="domcontentloaded")
        self.servidor = servidor
        return pagina

    def ampliar(self, pagina, numero=1):
        pagina.locator('[data-lesion="%d"] button' % numero).click()
        pagina.wait_for_function("document.querySelector('[data-nl-plane=axial] canvas').dataset.barMm")
        self.quadro(pagina)

    @staticmethod
    def quadro(pagina):
        pagina.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")

    def corte(self, pagina, plano):
        return int(pagina.locator('[data-nl-plane="%s"] input' % plano).input_value())

    def escala(self, pagina, plano="axial"):
        c = pagina.locator('[data-nl-plane="%s"] canvas' % plano)
        return float(c.get_attribute("data-bar-px")) / float(c.get_attribute("data-bar-mm"))

    def cores(self, pagina, cor, plano="axial"):
        """Pontos da tela com a cor cheia do contorno, em milímetros a partir do centro do quadro."""
        pontos = pagina.evaluate("""([plano,cor])=>{const c=document.querySelector(`[data-nl-plane=${plano}] canvas`);
          const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data,out=[];
          for(let i=0;i<d.length;i+=4)if(Math.abs(d[i]-cor[0])+Math.abs(d[i+1]-cor[1])+Math.abs(d[i+2]-cor[2])<24)
            out.push([(i/4)%c.width-c.width/2+.5,Math.floor(i/4/c.width)-c.height/2+.5]);return out}""", [plano, cor])
        return np.array(pontos).reshape(-1, 2) / self.escala(pagina, plano)

    def test_tabela_com_uma_linha_por_lesao(self):
        p = self.abrir()
        linhas = p.locator("#lesions tbody tr")
        linhas.nth(1).wait_for()
        self.assertEqual(linhas.count(), 2)
        limpo = lambda texto: re.sub("[\u2066\u2069]", "", texto)
        um, dois = (limpo(linhas.nth(i).inner_text()) for i in (0, 1))
        for trecho in ("Lesão 1", "0,905 cm³", "Contorno inicial: 1,1", "12,0 × 11,8 mm", "A 1,5 mm da lesão", "Calibre: 3,0 mm",
                       "Ajustada pela imagem", "7%", "Parte da borda não aparece bem"):
            self.assertIn(trecho, um)
        for trecho in ("Realce encostado na lesão", "calibre sem medida", "Mantida a inicial", "A imagem não mostra a borda.",
                       "Encosta em estrutura que realça", "aviso codigo_de_amanha"):
            self.assertIn(trecho, dois)
        self.assertNotIn("borda_mantida", dois)
        self.assertIn("Rascunho para revisão médica", p.locator("#lesions").inner_text())
        self.assertEqual(self.erros, [])

    def test_estudo_sem_lesoes_fica_como_antes(self):
        p = self.abrir(com_lesoes=False)
        p.wait_for_function("NeuroStudy.state.scene")
        self.quadro(p)
        self.assertTrue(p.locator("#lesions").is_hidden())
        self.assertEqual(p.locator("#lesions").inner_html(), "")
        self.assertEqual(p.locator("[data-nl-aim]").count(), 0)
        self.assertEqual([x for x in self.servidor.pedidos if "lesions.css" in x or "lesions-i18n" in x], [])
        self.assertEqual(self.erros, [])

    def test_clicar_leva_os_planos_e_o_3d_ao_centro(self):
        p = self.abrir()
        self.ampliar(p)
        self.assertEqual([p.locator("#range-" + n).input_value() for n in ("sagittal", "coronal", "axial")], ["50", "50", "50"])
        self.ampliar(p, 2)
        p.wait_for_function("document.querySelector('#nl-title').textContent.includes('2')")
        self.assertEqual([p.locator("#range-" + n).input_value() for n in ("sagittal", "coronal", "axial")], ["30", "70", "70"])
        self.assertEqual(p.locator('[data-lesion="2"] button').get_attribute("aria-pressed"), "true")
        if p.evaluate("!!(window.R3G&&R3G.gl)"):
            p.locator('[data-nl="3d"]').click()
            self.assertEqual(p.evaluate("R3G.centro"), [-10, 0, 50])
            perto = p.evaluate("R3G.zoom")
            p.locator("[data-nl-home]").click()
            self.assertLess(p.evaluate("R3G.zoom"), perto)
            self.assertEqual(p.evaluate("R3G.centro.map(Math.round)"), [10, -20, 30])
            p.locator("[data-nl-aim]").click()
            self.assertEqual(p.evaluate("R3G.centro"), [-10, 0, 50])
        self.assertEqual(self.erros, [])

    def test_contorno_no_lugar_e_na_escala(self):
        p = self.abrir()
        self.ampliar(p)
        raio = np.hypot(*self.cores(p, COR["lesion"]).T)
        self.assertGreater(len(raio), 100)
        self.assertAlmostEqual(float(np.median(raio)), RAIO, delta=.15)
        self.assertLess(float(np.percentile(raio, 98) - np.percentile(raio, 2)), .5)
        tubo = self.cores(p, COR["vessel"])
        self.assertAlmostEqual(float(tubo[:, 0].min() + tubo[:, 0].max()) / 2, VASO_X, delta=.2)
        self.assertAlmostEqual(float(tubo[:, 0].max() - tubo[:, 0].min()) / 2, TUBO, delta=.25)
        frente = self.cores(p, COR["vessel"], "coronal")
        self.assertGreater(float(np.ptp(frente[:, 1])), 15)
        self.assertIn("Calculado em 0,5 mm; adquirido em 1,0 mm", re.sub("[\u2066\u2069]", "", p.locator("#nl-resolution").inner_text()))

    def test_superior_em_cima_com_eixo_invertido(self):
        for inverter in (False, True):
            linha, dados = lesao(1, CENTRO, inverter)
            nz, ny, nx = linha["shape"]
            campo = np.full((nz, ny, nx), 255, np.uint8)
            alto = np.array(CENTRO) + [0, 4, 8]
            k, j, i = np.round((np.array(linha["axes_lps"]) @ (alto - linha["origin_lps"])) / PASSO).astype(int)
            campo[k - 2:k + 3, j - 2:j + 3, i - 2:i + 3] = 64
            p = self.abrir(dados={**exemplo()[0], "lesions": [linha]},
                           arquivos={linha["file"]: dados[:nz * ny * nx] + campo.tobytes() + dados[-nz * ny * nx:]})
            self.ampliar(p)
            for plano, direita in (("coronal", 0), ("sagittal", 4)):
                eixo = "sagittal" if plano == "sagittal" else "coronal"
                if plano == "coronal":
                    p.locator('[data-nl-plane="coronal"] input').evaluate("(e)=>{e.value=+e.value+8;e.dispatchEvent(new Event('input',{bubbles:true}))}")
                    self.quadro(p)
                meio = self.cores(p, COR["lesion"], eixo).mean(0)
                self.assertAlmostEqual(meio[0], direita, delta=.6, msg=(plano, inverter))
                self.assertAlmostEqual(meio[1], -8, delta=.6, msg=(plano, inverter))
                if plano == "coronal":
                    p.locator('[data-nl-plane="coronal"] input').evaluate("(e)=>{e.value=+e.value-8;e.dispatchEvent(new Event('input',{bubbles:true}))}")
                    self.quadro(p)

    def test_roda_clique_zoom_e_teclado(self):
        p = self.abrir()
        self.ampliar(p)
        quadro = p.locator('[data-nl-plane="axial"] canvas')
        quadro.scroll_into_view_if_needed()
        caixa = quadro.bounding_box()
        meio = caixa["x"] + caixa["width"] / 2, caixa["y"] + caixa["height"] / 2
        escala = self.escala(p)
        antes = {n: self.corte(p, n) for n in ("axial", "coronal", "sagittal")}
        p.mouse.move(*meio)
        p.mouse.wheel(0, 100)
        self.quadro(p)
        self.assertEqual(self.corte(p, "axial"), antes["axial"] + 1)
        p.mouse.click(meio[0] + 4 * escala, meio[1] - 3 * escala)
        self.quadro(p)
        self.assertAlmostEqual((self.corte(p, "sagittal") - antes["sagittal"]) * PASSO, 4, delta=.5)
        self.assertAlmostEqual((self.corte(p, "coronal") - antes["coronal"]) * PASSO, -3, delta=.5)
        self.assertEqual(self.corte(p, "axial"), antes["axial"] + 1)
        p.keyboard.down("Control")
        p.mouse.wheel(0, -100)
        p.keyboard.up("Control")
        self.quadro(p)
        self.assertGreater(self.escala(p), escala * 1.1)
        self.assertEqual(self.corte(p, "axial"), antes["axial"] + 1)
        self.assertAlmostEqual(self.escala(p), self.escala(p, "coronal"), places=5)
        quadro.focus()
        ponto = p.locator("#nl-point").inner_text()
        for tecla in ("ArrowRight", "PageUp"):
            p.keyboard.press(tecla)
        self.quadro(p)
        self.assertEqual(self.corte(p, "axial"), antes["axial"] + 2)
        self.assertNotEqual(p.locator("#nl-point").inner_text(), ponto)
        p.keyboard.press("Home")
        self.quadro(p)
        self.assertEqual({n: self.corte(p, n) for n in antes}, antes)
        p.keyboard.press("Escape")
        self.assertTrue(p.locator("#nl-zoom").is_hidden())
        self.assertTrue(p.locator('[data-lesion="1"] button').evaluate("e=>e===document.activeElement"))
        self.assertEqual(self.erros, [])

    def test_ligar_desligar_e_preencher(self):
        p = self.abrir()
        self.ampliar(p)
        cor = lambda: p.evaluate("""()=>{const c=document.querySelector('[data-nl-plane=axial] canvas'),x=c.getContext('2d');
          return [...x.getImageData(c.width/2-20,c.height/2-20,1,1).data].slice(0,3)}""")
        cheio = cor()
        self.assertGreater(cheio[0], cheio[1])
        p.locator("[data-nl-fill]").evaluate("e=>{e.value=0;e.dispatchEvent(new Event('input',{bubbles:true}))}")
        self.quadro(p)
        self.assertEqual(len(set(cor())), 1)
        for nome in ("lesion", "vessel"):
            self.assertGreater(len(self.cores(p, COR[nome])), 20)
            p.locator('[data-nl-show="%s"]' % nome).uncheck()
            self.quadro(p)
            self.assertEqual(len(self.cores(p, COR[nome])), 0)

    def test_arquivo_ruim_nao_derruba_o_estudo(self):
        dados, arquivos = exemplo()
        arquivos["lesao_001.bin"] = b"curto"
        p = self.abrir(dados=dados, arquivos=arquivos)
        p.locator('[data-lesion="1"] button').click()
        p.wait_for_function("document.querySelector('#nl-status').textContent.includes('Não foi possível')")
        self.assertTrue(p.locator("#nl-body").is_hidden())
        self.ampliar(p, 2)
        self.assertTrue(p.locator("#nl-body").is_visible())
        self.assertEqual(self.erros, [])

    def test_reconstrucao_3d_mostra_o_mesmo_painel(self):
        p = self.abrir("/recon3d/anatomia?modo=neuro")
        p.evaluate("r3Abrir('fixture','')")
        self.ampliar(p, 2)
        self.assertEqual([p.evaluate("Math.round(R3.pos[%d]*100)" % i) for i in range(3)], [70, 70, 30])
        self.assertAlmostEqual(float(np.median(np.hypot(*self.cores(p, COR["lesion"]).T))), RAIO, delta=.15)
        p.evaluate("r3Abrir('outra','')")
        p.wait_for_function("R3.forma")
        self.quadro(p)
        self.assertEqual(p.locator("#r3_lesoes").inner_html(), "")
        self.assertEqual(self.erros, [])

    def test_estreita_sem_rolagem_de_lado(self):
        p = self.abrir(largura=390)
        self.ampliar(p)
        self.assertLessEqual(p.evaluate("document.documentElement.scrollWidth-innerWidth"), 0)
        self.assertEqual(len({p.locator('[data-nl-plane="%s"]' % n).bounding_box()["x"] for n in ("axial", "coronal", "sagittal")}), 1)


if __name__ == "__main__":
    unittest.main()
