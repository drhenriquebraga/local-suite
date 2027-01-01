"""Vasos do pulmão no cubo de 10 cm em volta do nódulo: recorte, vasos finos, contorno e entrega."""
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

RAIZ = Path(__file__).resolve().parents[1]
_PERFIL = tempfile.TemporaryDirectory(prefix="radai_vasos_test_", ignore_cleanup_errors=True)
for _k in ("LOCALAPPDATA", "APPDATA", "RADAI_TMP", "RADAI_CALIB_DIR", "RADAI_REGISTRO_DIR"):
    os.environ[_k] = str(Path(_PERFIL.name) / _k)
    Path(os.environ[_k]).mkdir()
os.environ.update(RADAI_URL_VERSOES="0", RADAI_NOTIFICACAO="0")
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import numpy as np
import SimpleITK as sitk
import engine
import radai_batch as lote
import radai_lung as lung
import radai_lung_vasos as V
import radai_modes as modos

FORMA, SP = (48, 88, 170), np.ones(3)
NODULO = np.array([24.0, 44.0, 52.0])
ROTULOS = {1: "lung_airways", 2: "lung_airways_wall", 3: "lung_arteries", 4: "lung_veins"}


def _tubo(q, a, b, raio):
    a, b = np.array(a, float), np.array(b, float)
    u = b - a
    t = np.clip(((q - a) @ u) / (u @ u), 0, 1)
    return np.linalg.norm(q - a - t[..., None] * u, axis=-1) - raio


def fantoma():
    """Pulmão com um nódulo de 12 mm, uma artéria que entra nele, uma veia a 8 mm e um vaso longe, fora do cubo."""
    q = np.stack(np.meshgrid(*[np.arange(n, dtype=float) for n in FORMA], indexing="ij"), -1)
    borda = lambda d: np.clip(.5 - d, 0, 1)
    nodulo = np.linalg.norm(q - NODULO, axis=-1) - 6
    arteria = _tubo(q, (24, 44, 8), (24, 44, 47), 1.6)
    veia = _tubo(q, (24, 8, 67.5), (24, 80, 67.5), 1.5)
    longe = _tubo(q, (24, 12, 140), (24, 76, 140), 2.0)
    hu = -850 + 890 * np.maximum.reduce([borda(d) for d in (nodulo, arteria, veia, longe)])
    hu += np.random.default_rng(7).normal(0, 12, FORMA)
    rede = np.zeros(FORMA, np.uint8)

    rede[(arteria < 0) & ((q[..., 2] < 22) | (q[..., 2] > 30)) & (q[..., 2] < 40)] = 3
    rede[(veia < 0) | (nodulo < -2)] = 4
    rede[longe < 0] = 3
    return hu.astype(np.float32), rede, nodulo < 0


class Geometria(unittest.TestCase):
    def test_o_cubo_tem_10_cm_e_respeita_a_borda(self):
        sp = np.array([2.5, .8, .8])
        b = V.cubo((100.0, 256.0, 256.0), (200, 512, 512), sp)
        for (lo, hi), c, x in zip(b, (100, 256, 256), sp):
            self.assertAlmostEqual((hi - lo) * x, 100, delta=2 * x)
            self.assertAlmostEqual((lo + hi - 1) / 2, c, delta=.51)
        self.assertEqual(V.cubo((3.0, 256.0, 500.0), (200, 512, 512), sp)[0][0], 0)
        self.assertEqual(V.cubo((3.0, 256.0, 500.0), (200, 512, 512), sp)[2][1], 512)

    def test_nodulos_proximos_dividem_o_campo_e_distantes_nao(self):
        cubos = [V.cubo((60, 100, c), (200, 300, 400), SP) for c in (80, 95, 320)]
        self.assertEqual(sorted(q for _, q in V.agrupar(cubos, V._volume)), [[0, 1], [2]])

    def test_empacotar_e_desempacotar_devolvem_os_contornos(self):
        lista = [(5, np.array([[1.25, 2.5], [3, 4], [5, 1]]), 2.0), (4, np.array([[0, 0], [1, 0], [1, 1.5], [0, 1]]), -1.0)]
        volta = list(V.desempacotar(V.empacotar(lista)))
        self.assertEqual([(z, a) for z, _, a in volta], [(4, -1.0), (5, 2.0)])
        np.testing.assert_array_equal(volta[1][1], lista[0][1])


    def test_o_vaso_que_ja_sai_no_grande_vaso_nao_se_repete(self):
        quadro = lambda x, y, n: np.array([[x, y], [x, y + n], [x + n, y + n], [x + n, y]], float)
        grande = np.zeros((8, 60, 60), bool)
        grande[2:6, 10:40, 10:40] = True
        tronco, furo, ramo, longe = quadro(20, 12, 14), quadro(24, 16, 3), quadro(36, 20, 9), quadro(50, 50, 4)
        pacote = V.empacotar([(3, tronco, -196.0), (3, furo, 9.0), (3, ramo, -81.0), (3, longe, -16.0), (7, tronco, -196.0)])
        ficam = [(z, xy[0].tolist()) for z, xy, _ in V.desempacotar(V.sem_repetir(pacote, [None, grande]))]
        self.assertEqual(ficam, [(3, [36, 20]), (3, [50, 50]), (7, [20, 12])], "o ramo que só entra em parte continua inteiro")
        self.assertIs(V.sem_repetir(pacote, []), pacote)
        so_dentro = V.empacotar([(3, tronco, -196.0)])
        self.assertIs(V.sem_repetir(so_dentro, [grande]), so_dentro)


class SoOndeHaVaso(unittest.TestCase):
    """A conta pula o coração, o mediastino e a parede do tórax, e o resultado é o mesmo, número a número."""

    def test_o_filtro_de_tubo_da_o_mesmo_nos_pontos_pedidos(self):
        h = np.random.default_rng(3).normal(-600, 250, (37, 42, 45)).astype(np.float32)
        quer = np.zeros(h.shape, bool)
        quer[5:30, 8:21, 3:40] = quer[0, 0, 0] = quer[-1, -1, -1] = quer[36, 3, 20:22] = True
        for cheio, so in zip(V.tubos(h, .75), V.tubos(h, .75, quer=quer)):
            np.testing.assert_array_equal(cheio[quer], so[quer])

    def test_o_tecido_claro_longe_das_linhas_fica_fora_da_medida(self):
        hu, rede, nod = fantoma()
        hu, pulmao = hu.copy(), np.ones(FORMA, bool)
        hu[:, :, 90:], pulmao[:, :, 90:] = 40, False
        rede = np.where(pulmao, rede, 0)
        entrada = (hu, SP, rede == 3, rede == 4, (rede == 1) | (rede == 2), nod, pulmao)
        so, tudo = V.medir(*entrada), V.medir(*entrada)
        a = V.refinar(*entrada, medida=so)
        with patch.object(V.ndi, "maximum_filter1d", lambda m, *_, **__: np.ones_like(m)):
            b = V.refinar(*entrada, medida=tudo)
        self.assertGreater(len(a["eixo"]), 50)
        self.assertLess(len(so["claro"]), .7 * len(tudo["claro"]), "a parede continua na busca")
        np.testing.assert_array_equal(a["eixo"], b["eixo"])
        for x, y in zip(a["masks"] + a["grossos"], b["masks"] + b["grossos"]):
            np.testing.assert_array_equal(x, y)


class NaSerie(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hu, cls.rede, cls.nod = fantoma()
        cls.ref = sitk.GetImageFromArray(cls.hu)
        cls.ref.SetOrigin((-80.0, -40.0, 10.0))
        cls.pedidos = []

        def rede(ref, task, device, jid, **kw):
            cls.pedidos.append(kw["caixa"]["zyx"])
            m = np.zeros(FORMA, np.uint8)
            s = tuple(slice(a, b) for a, b in kw["caixa"]["zyx"])
            m[s] = cls.rede[s]
            kw["cruas"][task] = engine.MasksCruas(m, ROTULOS)
            return {}

        cls.cruas = {"lung_nodules": {"lung_nodules": cls.nod, "lung": np.ones(FORMA, bool)}}
        cls.registro = []
        with patch("radai_v9_ts.custo_janelas", return_value=None):
            _, cls.recorte = V.rodar_no_nodulo(rede, cls.ref, "cpu", "teste", {"cruas": cls.cruas}, cls.registro.append)
        cls.vasos = cls.cruas["lung_vessels"]
        cls.art, cls.vei = np.asarray(cls.vasos["lung_arteries"]), np.asarray(cls.vasos["lung_veins"])

    def test_a_rede_so_le_o_campo_do_nodulo(self):
        self.assertEqual(len(self.pedidos), 1)
        self.assertLess(self.pedidos[0][2][1], FORMA[2])
        self.assertLess(self.recorte["fracao"], 1)

    def test_fora_do_cubo_e_dentro_do_nodulo_nao_ha_vaso(self):
        cubo = V.cubo(np.argwhere(self.nod).mean(0), FORMA, SP)
        fora = ~V.recorte(FORMA, [cubo])
        for m in (self.art, self.vei):
            self.assertTrue(m.any())
            self.assertFalse((m & fora).any())
            self.assertFalse((m & self.nod).any())
        self.assertFalse((self.art & self.vei).any())

    def test_a_arteria_fica_inteira_e_chega_ao_nodulo(self):
        lab, n = V.ndi.label(self.art, np.ones((3, 3, 3)))
        self.assertEqual(n, 1, "o trecho que a rede perdeu precisa voltar")
        self.assertLess(np.argwhere(self.art)[:, 2].min(), 12)
        self.assertTrue((V.ndi.binary_dilation(self.nod, np.ones((3, 3, 3))) & self.art).any())

    def test_mede_contato_distancia_e_calibre(self):
        n = self.vasos.no_nodulo["nodulos"]
        self.assertEqual(len(n), 1)
        self.assertTrue(n[0]["arteria"]["contato"], n)
        self.assertFalse(n[0]["veia"]["contato"], n)
        self.assertAlmostEqual(n[0]["veia"]["distancia_mm"], 15.5 - 6 - 1.5, delta=1.2)
        self.assertAlmostEqual(n[0]["veia"]["calibre_mm"], 3.0, delta=1.0)
        ponto = np.array(n[0]["veia"]["ponto_lps_mm"]) - np.array(self.ref.GetOrigin())
        self.assertAlmostEqual(ponto[0], 67.5, delta=1.5)

    def test_o_contorno_segue_o_vaso_e_nao_o_pixel(self):
        aneis = self.vasos.no_nodulo["aneis"]
        self.assertEqual(set(aneis), {"lung_arteries", "lung_veins"})
        for nome, ao_longo, diametro in (("lung_arteries", 0, 3.2), ("lung_veins", 1, 3.0)):
            itens = list(V.desempacotar(aneis[nome]))
            xy, area = next((xy, a) for z, xy, a in itens if z == 24)
            self.assertAlmostEqual(-area / np.ptp(xy[:, ao_longo]), diametro, delta=.3, msg=nome)
            pontos = np.concatenate([xy for _, xy, _ in itens])
            quadriculado = np.isclose(np.abs(pontos % 1), .5, atol=.02).any(1).mean()
            self.assertLess(quadriculado, .2, nome)

    def test_falha_do_refinamento_devolve_a_rede_no_mesmo_cubo(self):
        cubo = V.cubo(np.argwhere(self.nod).mean(0), FORMA, SP)
        with patch.object(V, "refinar", side_effect=ValueError("teste")):
            m, aneis, nodulos = V.refinar_na_serie(self.hu, SP, self.rede, self.nod, None, V.nodulos_da_mascara(self.nod), [cubo])
        dentro = V.recorte(FORMA, [cubo]) & ~self.nod
        np.testing.assert_array_equal(m == 3, (self.rede == 3) & dentro)
        self.assertEqual((aneis, nodulos[0]["arteria"]), ({}, None))

    def test_o_vaso_nao_e_cortado_antes_do_coracao_acabado(self):
        """A rede pinta o átrio esquerdo como veia. O corte é um só, na gravação: aqui o vaso sai inteiro."""
        coracao = np.zeros(FORMA, bool)
        coracao[:, 60:, 58:78] = True
        rede = self.rede.copy()
        rede[14:34, 64:80, 60:76] = 4
        cubo = V.cubo(np.argwhere(self.nod).mean(0), FORMA, SP)
        pedido = (self.hu, SP, rede, self.nod, np.ones(FORMA, bool), V.nodulos_da_mascara(self.nod), [cubo])
        (livre, a, _), (m, b, _) = (V.refinar_na_serie(*pedido, coracao=c) for c in (None, coracao))
        longe = V.ndi.distance_transform_edt(~coracao) > V.JUNTO_DO_CORACAO_MM
        np.testing.assert_array_equal(m[longe], livre[longe])
        for vasos, aneis in ((livre, a), (m, b)):
            self.assertTrue(((vasos == 4) & coracao).any())
            self.assertGreater(max(xy[:, 1].max() for _, xy, _ in V.desempacotar(aneis["lung_veins"])), 62)

    def test_a_casca_em_volta_do_coracao_nao_vira_contorno(self):
        """A rede passa dois pixels da borda do átrio e do tronco; cortada só ali, a sobra sairia como um vaso em lâmina."""
        z, y, x = np.ogrid[tuple(map(slice, FORMA))]
        bola = lambda mais: ((z - 24) / (12 + mais)) ** 2 + ((y - 76) / (16 + mais)) ** 2 + ((x - 67.5) / (13 + mais)) ** 2 <= 1
        coracao, pulmao = bola(0), ~bola(5)
        rede = self.rede.copy()
        rede[bola(2)] = 4
        cubo = V.cubo(np.argwhere(self.nod).mean(0), FORMA, SP)
        m, aneis, _ = V.refinar_na_serie(self.hu, SP, rede, self.nod, pulmao, V.nodulos_da_mascara(self.nod), [cubo],
                                         coracao=coracao)

        veia = m == 4
        fora, inteiro, _ = V.sem_parede(veia, coracao, SP)
        limpo = V.sem_casca(aneis["lung_veins"], veia & ~inteiro & ~coracao, inteiro, SP)
        ficam, novos = V.sem_coracao([(z, np.c_[xy * SP[:0:-1], np.full(len(xy), z * SP[0])]) for z, xy, _ in V.desempacotar(limpo)],
                                     {z: [np.c_[(p[:-1, ::-1] - 1) * SP[:0:-1], np.full(len(p) - 1, z * SP[0])]
                                          for p in V.find_contours(np.pad(coracao[z], 1).astype(float), .5)]
                                      for z in np.flatnonzero(coracao.any((1, 2)))})
        todos = list(V.desempacotar(limpo))
        pontos = np.concatenate([todos[i][1] for i in ficam] + [p[:, :2] / SP[:0:-1] for _, p in novos])
        self.assertEqual((np.abs(pontos[:, 0] - 67.5) > 6).sum(), 0, pontos[np.abs(pontos[:, 0] - 67.5) > 6][:5])
        self.assertFalse((np.abs(np.nonzero(fora)[2] - 67.5) > 6).any())
        self.assertTrue(fora[24, 57:61, 65:71].any(), "a veia que sai dali continua")

    def test_o_vizinho_do_nodulo_nao_e_medido_dentro_do_coracao(self):
        coracao = np.zeros(FORMA, np.uint8)
        coracao[:, 60:, 58:78] = 1
        cruas = {"lung_nodules": self.cruas["lung_nodules"], "total_v3": engine.MasksCruas(coracao, {1: "heart"})}

        def rede(ref, task, device, jid, **kw):
            kw["cruas"][task] = engine.MasksCruas(self.rede.copy(), ROTULOS)
            return {}

        with patch("radai_v9_ts.custo_janelas", return_value=None):
            V.rodar_no_nodulo(rede, self.ref, "cpu", "teste", {"cruas": cruas}, lambda m: None)
        self.assertTrue(np.asarray(cruas["lung_vessels"]["lung_veins"]).any())
        for n in cruas["lung_vessels"].no_nodulo["nodulos"]:
            for v in filter(None, (n["arteria"], n["veia"])):
                x, y, z = self.ref.TransformPhysicalPointToIndex(v["ponto_lps_mm"])
                self.assertFalse(coracao[z, y, x])

    def test_o_processo_de_acabamento_recebe_os_contornos(self):
        import json
        import radai_pos_filho as filho
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            ida = filho.Mapas(pasta)
            pedido = json.loads(json.dumps(ida.preparar({"lung_vessels": self.vasos})))
            ida.gravar()
            volta = filho.Mapas(pasta).ler(pedido)["lung_vessels"]
            self.assertEqual(volta.no_nodulo["nodulos"], self.vasos.no_nodulo["nodulos"])
            for nome, pacote in self.vasos.no_nodulo["aneis"].items():
                for k, v in pacote.items():
                    np.testing.assert_array_equal(volta.no_nodulo["aneis"][nome][k], v)

    def test_entrega_no_rtstruct(self):
        import make_test_series
        import pydicom
        with tempfile.TemporaryDirectory() as pasta:
            make_test_series.escreve_serie(pasta, "SYNTHETIC", datetime(2026, 11, 8), 12)
            marcas = {k: Mock(return_value=True) for k in ("claim", "renovar", "unclaim")}
            marcas["lock_e_meu"] = Mock(return_value=(True, "synthetic"))
            cfg = {"min_cortes": 5, "marcadores": marcas, "vasos": True}
            serie = lung.varrer(pasta, cfg)[0]
            nod = np.zeros((12, 128, 128), bool)
            nod[4:8, 60:68, 60:68] = True
            vasos = np.zeros(nod.shape, np.uint8)
            vasos[3:9, 62:66, 70:90], vasos[3:9, 80:84, 50:80] = 3, 4
            anel = [(z, np.array([[69.7, 61.8], [69.7, 65.6], [89.6, 65.6], [89.6, 61.8]]), -75.0) for z in range(3, 9)]
            cruas = engine.MasksCruas(vasos, ROTULOS)
            cruas.no_nodulo = {"aneis": {"lung_arteries": V.empacotar(anel)}, "nodulos": []}
            with patch.object(lung, "inferir", return_value=nod), patch.object(lung, "vasos_em_volta", return_value=cruas):
                recibo = lung.processar_serie(serie, cfg)
            self.assertEqual((recibo["estado"], recibo["vasos"]), ("positivo", "ok"))
            ds = pydicom.dcmread(Path(pasta) / recibo["outputs"][0]["name"])
            nomes = {r.ROINumber: str(r.ROIName) for r in ds.StructureSetROISequence}
            self.assertEqual(set(nomes.values()), {"lung_nodules_nod", "LungArteries_nod", "LungVeins_nod"})
            por = {nomes[c.ReferencedROINumber]: c for c in ds.ROIContourSequence}
            arteria = por["LungArteries_nod"].ContourSequence
            self.assertEqual(len(arteria), 6)
            self.assertTrue(all(c.ContourImageSequence and c.ContourGeometricType == "CLOSED_PLANAR" for c in arteria))
            with lung.abrir_serie(serie) as (_, ref, _):
                esperado = np.array(ref.TransformContinuousIndexToPhysicalPoint((69.7, 61.8, 3.0)))
            pontos = np.array(arteria[0].ContourData, float).reshape(-1, 3)
            self.assertLess(np.abs(pontos - esperado).max(1).min(), .02, "o contorno sai como foi calculado, sem voltar ao pixel")
            self.assertGreater(len(por["LungVeins_nod"].ContourSequence), 0, "sem contorno pronto, sai pela máscara")
            notas = {nomes[o.ReferencedROINumber]: str(o.get("ROIObservationDescription", "")) for o in ds.RTROIObservationsSequence}
            self.assertIn("cubo de 10 cm", notas["LungArteries_nod"])


class NoEstudo(unittest.TestCase):
    """A entrega do lote: o que a prévia promete é o que o arquivo traz, com o contorno calculado."""

    @classmethod
    def setUpClass(cls):
        import make_test_series
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(pasta.cleanup)
        cls.raiz = Path(pasta.name)
        make_test_series.escreve_serie(str(cls.raiz / "tc"), "SYNTHETIC", datetime(2026, 11, 8), 12)

    def entregar(self, prontos=True, arquivo="entregue", grande=False, **opcoes):
        import pydicom
        import radai_output
        tarefas = ["total_v3", "lung_nodules", "lung_vessels"]
        base = np.zeros((12, 128, 128), np.uint8)
        base[3:9, 90:100, 60:70] = 1
        if grande:
            base[3:6, 58:70, 66:94] = 2
        nod, vasos = np.zeros_like(base), np.zeros_like(base)
        nod[4:8, 60:68, 60:68] = 2
        vasos[3:9, 62:66, 70:90], vasos[3:9, 80:84, 50:80] = 3, 4
        cruas = {"total_v3": engine.MasksCruas(base, {1: "esophagus", 2: "great_arteries"}),
                 "lung_nodules": engine.MasksCruas(nod, {1: "lung", 2: "lung_nodules"}),
                 "lung_vessels": engine.MasksCruas(vasos, ROTULOS)}
        anel = [(z, np.array([[69.7, 61.8], [69.7, 65.6], [89.6, 65.6], [89.6, 61.8]]), -75.0) for z in range(3, 9)]
        if prontos:
            cruas["lung_vessels"].no_nodulo = {"aneis": {"lung_arteries": V.empacotar(anel)}, "nodulos": []}
        destino = Path(tempfile.mkdtemp(dir=self.raiz))
        saida = radai_output.Saida(engine, self.raiz / "tc", destino, "RS_RadAI_20261108_12345678.dcm", tasks=tarefas,
                                   versao="teste", suavizar_mm=0, modalidade="CT")
        with patch.object(engine, "preparar_full", side_effect=lambda masks, **k: (dict(masks), {})):
            r = saida.full_e_oar(cruas, modo="perso", regioes=["torax"], prv_da=False, **opcoes)
        ds = pydicom.dcmread(r[arquivo])
        numero = {str(x.ROIName): x.ROINumber for x in ds.StructureSetROISequence}
        return {n: [np.array(c.ContourData, float).reshape(-1, 3) for x in ds.ROIContourSequence
                    if x.ReferencedROINumber == k for c in x.ContourSequence] for n, k in numero.items()}

    def conferir(self, rois):
        self.assertEqual(set(rois), {"Esophagus_ai", "lung_nodules_ai", "LungArteries_ai", "LungVeins_ai"})
        self.assertEqual([len(c) for c in rois["LungArteries_ai"]], [4] * 6, "o contorno pronto sai como foi calculado")

    def test_sbrt_de_torax(self):
        self.conferir(self.entregar(protocolos=["sbrt_pulmao"], tasks_explicitas=[]))

    def test_o_tronco_pulmonar_sai_uma_vez_so(self):
        """Nos cortes em que a artéria está dentro das grandes artérias entregues, o contorno dela não se repete."""
        pedido = dict(protocolos=["sbrt_pulmao"], tasks_explicitas=[], grande=True)
        rois = self.entregar(**pedido)
        self.assertIn("GreatArteries_ai", rois)
        self.assertEqual([len(c) for c in rois["LungArteries_ai"]], [4] * 3)
        rois = self.entregar(**pedido, oar_fora=["great_arteries"])
        self.assertNotIn("GreatArteries_ai", rois)
        self.assertEqual([len(c) for c in rois["LungArteries_ai"]], [4] * 6, "sem as grandes artérias, o pedaço fica")

    def test_nodulos_e_vasos_ligados_a_mao_no_torax(self):
        os_dois = ["lung_nodules", "lung_vessels"]
        self.conferir(self.entregar(protocolos=["torax"], tasks_marcadas=os_dois, tasks_explicitas=os_dois))

    def test_a_via_aerea_do_cubo_avisa_que_e_so_do_cubo(self):
        os_dois = ["lung_nodules", "lung_vessels"]
        with patch.object(engine, "build_rtstruct", wraps=engine.build_rtstruct) as grava:
            self.entregar(protocolos=["torax"], tasks_marcadas=os_dois, tasks_explicitas=os_dois)
        notas = [c.kwargs["observacoes"] for c in grava.call_args_list if "lung_airways" in (c.kwargs.get("observacoes") or {})]
        self.assertTrue(notas)
        for chave, nome in (("lung_airways", "Vias aéreas"), ("lung_airways_wall", "Parede das vias aéreas"), ("lung_veins", "Veias")):
            self.assertTrue(notas[0][chave].startswith(nome + " do pulmão em volta do nódulo, num cubo de 10 cm"))
            self.assertIn("Fora do cubo não há contorno.", notas[0][chave])
            self.assertEqual(V.AVISO_DA_PAREDE in notas[0][chave], chave == "lung_veins")

    def test_nodulos_ligados_a_mao_sobre_um_protocolo_proprio(self):
        proprio = dict(id="p1", nome="Da estação", modalidade="CT", estruturas=["Esophagus_ai"], merges=[], derivadas=[], vazias=[], tem_achado=False)
        os_dois = ["lung_nodules", "lung_vessels"]
        so_nodulo = dict(protocolo=proprio, tasks_marcadas=["lung_nodules"], tasks_explicitas=["lung_nodules"])
        self.assertEqual(set(self.entregar(**so_nodulo)), {"Esophagus_ai", "lung_nodules_ai"})
        marcado = dict(protocolo=proprio, tasks_marcadas=os_dois, tasks_explicitas=os_dois)
        self.conferir(self.entregar(**marcado))
        self.assertEqual(set(self.entregar(**marcado, oar_fora=["lung_veins"])), {"Esophagus_ai", "lung_nodules_ai", "LungArteries_ai"})
        self.assertEqual(set(self.entregar(protocolo=proprio, tasks_explicitas=[])), {"Esophagus_ai"})
        pedido = dict(modo="perso", modalidade="CT", protocolo_proprio="p1", personalizado_derivado=True, origem_personalizada=dict(protocolo_proprio="p1"),
                      tasks={"lung_nodules": 1, "lung_vessels": 1}, tasks_marcadas=["lung_nodules"])
        with patch.object(lote, "protocolo_proprio_da_escolha", return_value=proprio):
            previa = lambda **k: {x["nome"] for x in lote.previa_da_entrega(dict(pedido, **k))["oar"]["estruturas"]}
            self.assertEqual(previa(), {"Esophagus_ai", "lung_nodules_ai"})
            self.assertLessEqual({"Esophagus_ai", "lung_nodules_ai", "LungArteries_ai", "LungVeins_ai"}, previa(tasks_marcadas=os_dois))
            self.assertEqual(previa(tasks={"lung_nodules": 1, "lung_vessels": 0}), {"Esophagus_ai", "lung_nodules_ai"})

    def test_excluir_a_arteria_na_tela(self):
        rois = self.entregar(protocolos=["sbrt_pulmao"], tasks_explicitas=[], oar_fora=["lung_arteries"])
        self.assertEqual(set(rois), {"Esophagus_ai", "lung_nodules_ai", "LungVeins_ai"})

    def test_o_nodulo_desligado_nao_volta_pelo_full(self):
        full = dict(protocolos=["sbrt_pulmao"], tasks_explicitas=[], anatomia_geral_full=True, arquivo="full", prontos=False)
        for forma in ({}, dict(oar_fora=["lung_arteries"]), dict(oar_fora=["lung_nodules"]), dict(tasks_desligadas=["lung_nodules"])):
            with self.subTest(forma):
                rois = set(self.entregar(**full, **forma))
                self.assertEqual("lung_nodules_ai" in rois, forma in ({}, dict(oar_fora=["lung_arteries"])))
                self.assertLessEqual({"Esophagus_ai", "LungArteries_ai", "LungVeins_ai"}, rois)


class NaRotinaDeNodulos(unittest.TestCase):
    def serie(self):
        import make_test_series
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        make_test_series.escreve_serie(pasta.name, "SYNTHETIC", datetime(2026, 11, 8), 12)
        marcas = {k: Mock(return_value=True) for k in ("claim", "renovar", "unclaim")}
        marcas["lock_e_meu"] = Mock(return_value=(True, "synthetic"))
        cfg = {"min_cortes": 5, "marcadores": marcas}
        nod = np.zeros((12, 128, 128), bool)
        nod[4:8, 60:68, 60:68] = True
        return lung.varrer(pasta.name, cfg)[0], cfg, nod

    def test_falha_nos_vasos_nao_perde_o_nodulo_e_a_proxima_vez_completa(self):
        serie, cfg, nod = self.serie()
        cfg["vasos"] = True
        with patch.object(lung, "inferir", return_value=nod) as rede, patch.object(lung, "vasos_em_volta", return_value=None):
            r = lung.processar_serie(serie, cfg)
            self.assertEqual((r["estado"], r["vasos"], len(r["outputs"])), ("positivo", "falha", 1))
        cruas = engine.MasksCruas(np.where(np.roll(nod, 12, 2), 3, 0).astype(np.uint8), ROTULOS)
        cruas.no_nodulo = {"aneis": {}, "nodulos": []}
        with patch.object(lung, "inferir", side_effect=AssertionError("a rede de nódulos já rodou")), \
                patch.object(lung, "vasos_em_volta", return_value=cruas) as vasos:
            r = lung.processar_serie(serie, cfg)
            np.testing.assert_array_equal(vasos.call_args[0][1], nod)
            self.assertEqual((r["vasos"], r["reutilizado"]), ("ok", False))
            self.assertTrue(lung.processar_serie(serie, cfg)["reutilizado"])
            self.assertEqual(vasos.call_count, 1)

    def test_o_arquivo_com_vasos_nao_atende_quem_nao_os_pede(self):
        import pydicom
        serie, cfg, nod = self.serie()
        cruas = engine.MasksCruas(np.where(np.roll(nod, 12, 2), 3, 0).astype(np.uint8), ROTULOS)
        cruas.no_nodulo = {"aneis": {}, "nodulos": []}
        with patch.object(lung, "inferir", return_value=nod), patch.object(lung, "vasos_em_volta", return_value=cruas):
            antigo = lung.processar_serie(serie, dict(cfg, vasos=True))
        with patch.object(lung, "inferir", side_effect=AssertionError("a rede de nódulos já rodou")), \
                patch.object(lung, "vasos_em_volta", side_effect=AssertionError("ninguém pediu vasos")):
            novo = lung.processar_serie(serie, cfg)
            self.assertEqual((novo["estado"], novo["vasos"], novo["reutilizado"]), ("positivo", "nao_pedido", False))
            nomes = [{str(x.ROIName) for x in pydicom.dcmread(Path(serie["pasta"]) / r["outputs"][0]["name"]).StructureSetROISequence}
                     for r in (antigo, novo)]
            self.assertEqual(nomes, [{"lung_nodules_nod", "LungArteries_nod"}, {"lung_nodules_nod"}])
            self.assertTrue(lung.processar_serie(serie, cfg)["reutilizado"])

    def test_fase_4d_nao_roda_os_vasos(self):
        serie, cfg, nod = self.serie()
        with patch.object(lung, "inferir", return_value=nod), \
                patch.object(lung, "vasos_em_volta", side_effect=AssertionError("fase 4D não pede vasos")):
            r = lung.processar_serie(serie, dict(cfg, vasos=False))
            self.assertEqual(r["vasos"], "nao_pedido")
            self.assertTrue(lung.processar_serie(serie, dict(cfg, vasos=False))["reutilizado"])

    def test_rede_indisponivel_vira_aviso(self):
        serie, cfg, nod = self.serie()
        avisos = []
        with lung.abrir_serie(serie) as (_, ref, _), patch.object(engine, "run_ts_task", side_effect=RuntimeError("sem pesos")):
            self.assertIsNone(lung.vasos_em_volta(ref, nod, None, dict(cfg, device="cpu", log=avisos.append)))
        self.assertTrue(any("não saíram" in a for a in avisos), avisos)


class NoProtocolo(unittest.TestCase):
    def escolha(self, **k):
        return lote.escolha_da_serie(dict(dict(modo="perso", modalidade="CT"), **k))

    def pulmao(self, **k):
        return [t for t in lote.tasks_do_perso(self.escolha(**k)) if t.startswith("lung")]

    def test_quem_pede_nodulos_e_vasos(self):
        self.assertEqual(self.pulmao(protocolos=["sbrt_pulmao"]), ["lung_nodules", "lung_vessels"])
        for p in ("torax", "torax_mama"):
            self.assertEqual(self.pulmao(protocolos=[p]), ["lung_nodules"], p)
        for p in ("mama", "sbrt_figado", "abdome", "coluna"):
            self.assertEqual(self.pulmao(protocolos=[p]), [], p)
        sem = dict(protocolos=["sbrt_pulmao"], tasks={"lung_nodules": 0}, tasks_marcadas=[])
        self.assertEqual(self.pulmao(**sem), [], "sem nódulo não há onde centrar o recorte")
        a_mao = dict(protocolos=["sbrt_pulmao"], tasks={"lung_nodules": 0, "lung_vessels": 1}, tasks_marcadas=["lung_vessels"])
        self.assertEqual(self.pulmao(**a_mao), ["lung_vessels"])

    def test_tirar_o_nodulo_da_entrega_para_a_busca(self):
        for p in ("sbrt_pulmao", "torax", "torax_mama"):
            self.assertEqual(self.pulmao(protocolos=[p], oar_fora=["lung_nodules"]), [], p)
        self.assertEqual(self.pulmao(protocolos=["sbrt_pulmao"], oar_fora=["lung_arteries"]), ["lung_nodules", "lung_vessels"])
        a_mao = dict(protocolos=["torax"], oar_fora=["lung_nodules"], tasks={"lung_vessels": 1}, tasks_marcadas=["lung_vessels"])
        self.assertEqual(self.pulmao(**a_mao), ["lung_vessels"])
        estudo = dict(protocolos_3d=["anatomia_toracica"], modo="perso", modalidade="CT")
        so_vasos = [t for t in lote.tasks_iniciais(dict(estudo, oar_fora=["lung_nodules"]))[0] if t.startswith("lung")]
        self.assertEqual(so_vasos, ["lung_vessels"], "a Anatomia Torácica mantém a árvore inteira")

    def test_o_full_nao_traz_de_volta_o_nodulo_desligado(self):
        formas = (dict(oar_fora=["lung_nodules"]), dict(tasks={"lung_nodules": 0}))
        for forma in formas:
            for p in ("sbrt_pulmao", "torax", "torax_mama"):
                self.assertEqual(self.pulmao(protocolos=[p], anatomia_geral_full=True, **forma), ["lung_vessels"], (p, forma))
            self.assertEqual(self.pulmao(protocolos=["mama"], anatomia_geral_full=True, **forma), [])
        for p in ("sbrt_pulmao", "torax", "torax_mama"):
            self.assertEqual(self.pulmao(protocolos=[p], anatomia_geral_full=True), ["lung_nodules", "lung_vessels"], p)
        sem_nada = dict(protocolos=["torax"], anatomia_geral_full=True, tasks={"lung_nodules": 0, "lung_vessels": 0})
        self.assertEqual(self.pulmao(**sem_nada), [])
        a_mao = dict(protocolos=["mama"], anatomia_geral_full=True, oar_fora=["lung_nodules"],
                     tasks={"lung_vessels": 1}, tasks_marcadas=["lung_vessels"])
        self.assertEqual(self.pulmao(**a_mao), ["lung_vessels"])
        com_uniao = self.escolha(anatomia_geral_full=True, oar_fora=["lung_nodules"])
        with patch.object(lote, "insumos_das_unioes", return_value={"lung_nodules"}):
            self.assertEqual(lote.sem_o_nodulo_tirado(["lung_nodules"], com_uniao), ("lung_nodules",), "a união pedida usa o nódulo")

    def test_no_auto_a_busca_acompanha_o_torax(self):
        depois = lambda *a, **k: [t for t in lote.tasks_depois_da_base("auto", *a, **k) if t.startswith("lung")]
        self.assertEqual(depois(("torax",)), ["lung_nodules"])
        self.assertEqual(depois(("abdome", "torax")), ["lung_nodules"])
        for regioes in (("pelve",), ("abdome",), ("cranio", "cabeca_pescoco"), ()):
            self.assertEqual(depois(regioes), [], regioes)
        self.assertEqual(depois(("torax",), modalidade="MR"), [])
        self.assertEqual(depois(("torax",), permitidas=("lung_vessels",)), [])

    def test_so_o_nodulo_do_torax_dispensa_a_declaracao(self):
        for p in ("sbrt_pulmao", "torax", "torax_mama"):
            self.assertEqual(modos.achados_declarados([p]), {"lung_nodules"})
        self.assertFalse(modos.achados_declarados(["mama", "abdome", "figado", "sbrt_figado"]))
        self.assertEqual(modos.ACHADOS_SEM_DECLARAR, {"lung_nodules"})
        for origem in (modos.PROTOCOLO, modos.ANATOMIA):
            for t in ("lung_nodules", "liver_lesions"):
                with self.assertRaises(modos.AchadoSemPedido):
                    modos.conferir_regra_a(origem, [t], (t,))

    def test_previa_mostra_o_que_sai(self):
        previa = lambda **k: {x["chave"] for x in lote.previa_da_entrega(dict(dict(modo="perso", modalidade="CT"), **k))["oar"]["estruturas"]}
        recorte = {"lung_nodules", "lung_arteries", "lung_veins"}
        for p in ("sbrt_pulmao", "torax", "torax_mama"):
            self.assertEqual(recorte & previa(protocolos=[p]), recorte if p == "sbrt_pulmao" else {"lung_nodules"}, p)
            self.assertNotIn("lung_airways", previa(protocolos=[p]), p)
        self.assertFalse(recorte & previa(protocolos=["mama"]))
        com = previa(protocolos=["mama"], tasks={"lung_nodules": 1, "lung_vessels": 1}, tasks_marcadas=["lung_nodules", "lung_vessels"])
        self.assertLessEqual(recorte, com)

    def rodar(self, tasks, achou=True, **k):
        ordem = []

        def rede(ref, t, device, jid, **kw):
            ordem.append(t)
            m = np.zeros((8, 8, 8), np.uint8)
            m[2:6, 2:6, 2:6] = 1
            if achou:
                m[3:5, 3:5, 3:5] = 2
            nomes = {1: "lung", 2: "lung_nodules"} if t == "lung_nodules" else ROTULOS
            kw["cruas"][t] = engine.MasksCruas(m, nomes)
            return {}

        def no_nodulo(rodar, ref, device, jid, extra, log):
            ordem.append("cubo")
            extra["cruas"]["lung_vessels"] = engine.MasksCruas(np.zeros((8, 8, 8), np.uint8), ROTULOS)
            return {}, {"ancora": "nodulo"}

        with patch.object(V, "rodar_no_nodulo", side_effect=no_nodulo):
            r = engine.rodar_tasks(sitk.Image(8, 8, 8, sitk.sitkInt16), tasks, "cpu", None, rodar=rede, recortar=False,
                                   portao=False, ao_falhar=lambda t, e: False, **k)
        return ordem, r

    def test_a_busca_passa_na_frente_e_o_recorte_segue_o_nodulo(self):
        ordem, r = self.rodar(["lung_vessels", "lung_nodules"], vasos_no_nodulo=True)
        self.assertEqual(ordem, ["lung_nodules", "cubo"])
        self.assertEqual(r["recortes"]["lung_vessels"], {"ancora": "nodulo"})
        ordem, r = self.rodar(["lung_nodules", "lung_vessels"], achou=False, vasos_no_nodulo=True)
        self.assertEqual((ordem, [p["task"] for p in r["puladas"]]), (["lung_nodules"], ["lung_vessels"]))

    def test_sem_busca_ou_no_full_sai_o_pulmao_inteiro(self):
        self.assertEqual(self.rodar(["lung_vessels"], vasos_no_nodulo=True)[0], ["lung_vessels"])
        self.assertEqual(self.rodar(["lung_nodules", "lung_vessels"])[0], ["lung_nodules", "lung_vessels"])
        self.assertTrue(lote.vasos_so_no_nodulo(self.escolha(protocolos=["sbrt_pulmao"])))
        self.assertFalse(lote.vasos_so_no_nodulo(self.escolha(protocolos=["sbrt_pulmao"], anatomia_geral_full=True)))


class ProtocoloJaGravado(unittest.TestCase):
    """O que a estação gravou com os nomes de antes: protocolo, união, derivada, nome, cor e exclusão."""
    ANTES = {"lung_arteries_ai": "LungArteries_ai", "lung_veins_ai": "LungVeins_ai", "lung_airways_ai": "Airways_ai"}

    def test_os_vasos_e_as_vias_aereas_continuam_no_protocolo(self):
        import radai_config
        import radai_sets
        bruto = dict(id="p1", nome="Meu tórax", modalidade="CT", estruturas=["Heart_ai", *self.ANTES],
                     merges=[dict(nome="VasosPulm", de=["lung_arteries_ai", "lung_veins_ai"]), dict(nome="CorVasos", de=["Heart_ai", "lung_arteries_ai"])],
                     derivadas=[dict(nome="Arterias5", origem="lung_arteries_ai", forma="solida", mm=5)])
        lido = radai_config._limpar_protocolo(bruto)
        self.assertEqual(lido["estruturas"], ["Heart_ai", *self.ANTES.values()])
        self.assertEqual(lido["merges"][0]["de"], ["LungArteries_ai", "LungVeins_ai"])
        self.assertEqual(lido["derivadas"][0]["origem"], "LungArteries_ai")
        for p in (bruto, lido):
            s = radai_sets.selecao_do_protocolo(p)
            self.assertEqual((s["chaves"], s["recusadas"]), (["heart", "lung_arteries", "lung_veins", "lung_airways"], []))
            self.assertEqual([(u["nome"], u["de"]) for u in s["unioes"]],
                             [("VasosPulm", ["lung_arteries", "lung_veins"]), ("CorVasos", ["heart", "lung_arteries"]), ("Arterias5", ["lung_arteries"])])
            self.assertIn("lung_vessels", radai_sets.tasks_do_protocolo(p))

    def test_nome_cor_e_exclusao(self):
        import radai_config
        import radai_sets
        for antes, hoje in self.ANTES.items():
            chave = radai_sets.chave_de_roi_antiga(antes)
            self.assertEqual(engine.nome_clinico(chave), hoje)
            self.assertEqual(radai_config._limpar_nomes({antes: "Meu"}), {hoje: "Meu"})
            self.assertEqual(radai_config._limpar_cores({antes: [1, 2, 3]}), {hoje: [1, 2, 3]})
            self.assertEqual(lote.normalizar_oar_fora([antes]), (chave,))


if __name__ == "__main__":
    unittest.main()
