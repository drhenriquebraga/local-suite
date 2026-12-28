"""O Heart_ai final fica fora de LungArteries_ai e LungVeins_ai: corte no polígono e no RTSTRUCT relido."""
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parents[1]
_PERFIL = tempfile.TemporaryDirectory(prefix="radai_vasos_cor_", ignore_cleanup_errors=True)
for _k in ("LOCALAPPDATA", "APPDATA", "RADAI_TMP", "RADAI_CALIB_DIR", "RADAI_REGISTRO_DIR"):
    os.environ[_k] = str(Path(_PERFIL.name) / _k)
    Path(os.environ[_k]).mkdir()
os.environ.update(RADAI_URL_VERSOES="0", RADAI_NOTIFICACAO="0")
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import numpy as np
import pydicom
from skimage import draw
import engine
import radai_geom
import radai_lung_vasos as V

FORMA = (12, 128, 128)
PIXEL, CORTE = 2.0, 3.0
ROTULOS = {1: "lung_airways", 2: "lung_airways_wall", 3: "lung_arteries", 4: "lung_veins"}


def quadro(x, y, largura, altura=None, z=0.0):
    altura = altura or largura
    return np.array([[x, y, z], [x, y + altura, z], [x + largura, y + altura, z], [x + largura, y, z]], float)


def circulo(x, y, r, n=60, z=0.0):
    t = np.arange(n) * 2 * np.pi / n
    return np.c_[x + r * np.cos(t), y + r * np.sin(t), np.full(n, z)]


def area(aneis, limite=(), passo=.05):
    """Área dos anéis, em mm², e a parte dela dentro do limite, por varredura fina e independente do corte."""
    if not aneis:
        return 0.0, 0.0
    todos = np.vstack([p[:, :2] for p in aneis])
    canto = todos.min(0) - 1
    n = np.ceil((todos.max(0) + 1 - canto) / passo).astype(int)

    def pintar(partes):
        m = np.zeros(n[::-1], bool)
        for p in partes:
            y, x = draw.polygon(*((p[:, :2] - canto) / passo - .5).T[::-1], m.shape)
            m[y, x] ^= True
        return m
    a = pintar(aneis)
    return a.sum() * passo ** 2, ((a & pintar(limite)).sum() * passo ** 2 if len(limite) else 0.0)


class NoPoligono(unittest.TestCase):
    def cortar(self, aneis, coracao, corte=0):
        ficam, novos = V.sem_coracao([(corte, p) for p in aneis], {corte: coracao})
        return ficam, [p for _, p in novos]

    def conferir(self, aneis, coracao, sobra, delta=.3):
        ficam, novos = self.cortar(aneis, coracao)
        saida = [aneis[i] for i in ficam] + novos
        total, dentro = area(saida, coracao)
        self.assertAlmostEqual(total, sobra, delta=delta)
        self.assertLess(dentro, .3)
        return ficam, novos

    def test_o_anel_fora_do_coracao_sai_identico(self):
        self.assertEqual(self.cortar([circulo(0, 0, 4), quadro(30, 0, 5)], [quadro(5, -10, 20)]), ([0, 1], []))
        self.assertEqual(V.sem_coracao([(3, circulo(0, 0, 4))], {4: [quadro(-9, -9, 20)]}), ([0], []), "o coração está em outro corte")

    def test_o_anel_com_parte_dentro_perde_so_essa_parte(self):
        vaso, coracao = circulo(0, 0, 5), quadro(1, -10, 20)
        ficam, novos = self.cortar([vaso], [coracao])
        self.assertEqual((ficam, len(novos)), ([], 1))
        fora = {tuple(p) for p in vaso if p[0] < 1}
        self.assertLessEqual(fora, {tuple(p) for p in novos[0]}, "a borda que sobra conserva os próprios pontos")
        self.assertLess(novos[0][:, 0].max(), 1.001)
        self.conferir([vaso], [coracao], area([vaso])[0] - area([vaso], [coracao])[1])

    def test_o_anel_todo_dentro_some_mesmo_com_o_vaso_ao_lado(self):
        self.assertEqual(self.cortar([circulo(10, 0, 3), circulo(-10, 0, 3)], [quadro(1, -10, 20)]), ([1], []))

    def test_furo(self):
        fora, furo = quadro(0, 0, 20), quadro(6, 6, 8)
        self.conferir([fora, furo], [quadro(10, -5, 30)], 20 * 10 - 4 * 8)
        self.assertEqual(self.conferir([fora, furo], [quadro(8, 8, 2)], 400 - 64)[0], [0, 1], "coração inteiro dentro do furo")
        self.conferir([fora], [quadro(8, 8, 3)], 400 - 9)
        self.conferir([engine.fundir_furo(fora, furo)], [quadro(10, -5, 30)], 20 * 10 - 4 * 8)

    def test_dois_aneis_no_mesmo_corte_e_duas_pecas_do_coracao(self):
        ficam, novos = self.conferir([quadro(0, 0, 10), quadro(0, 20, 10), quadro(0, 40, 10)],
                                     [quadro(5, -5, 20, 20), quadro(8, 15, 20, 20)], 50 + 80 + 100)
        self.assertEqual((ficam, len(novos)), ([2], 2))

    def test_o_coracao_que_atravessa_o_vaso_deixa_os_dois_lados(self):
        self.assertEqual(len(self.conferir([quadro(0, 0, 30, 6)], [quadro(10, -5, 10, 20)], 120)[1]), 2)

    def test_bordas_e_vertices_coincidentes(self):
        self.conferir([quadro(0, 0, 10)], [quadro(5, 0, 10)], 50)
        self.conferir([quadro(0, 0, 10)], [quadro(10, 0, 10)], 100)
        self.conferir([quadro(0, 0, 10)], [quadro(10, 10, 10)], 100)
        self.assertEqual(self.cortar([quadro(0, 0, 10)], [quadro(0, 0, 10)]), ([], []))

    def test_o_coracao_na_borda_da_imagem(self):
        self.conferir([quadro(0, 0, 10)], [quadro(0, 0, 4, 60)], 60)

    def test_formas_ao_acaso_conferem_com_a_varredura(self):
        sorteio = np.random.default_rng(3)
        for _ in range(60):
            def forma(x, y, r):
                p = circulo(x, y, 1, 25)
                p[:, :2] = [x, y] + (p[:, :2] - [x, y]) * (r * sorteio.uniform(.5, 1.3, 25))[:, None]
                return np.round(p, 1)
            vaso, coracao = forma(0, 0, 6), forma(*sorteio.uniform(-9, 9, 2), 8)
            total, dentro = area([vaso], [coracao])
            ficam, novos = radai_geom.descontar_aneis([vaso], [coracao])
            sobra, resto = area(novos + [vaso] * len(ficam), [coracao])
            self.assertAlmostEqual(sobra, total - dentro, delta=.3)
            self.assertLess(resto, .1)

    def test_sem_cruzamento_coerente_a_gravacao_segue_sem_o_anel(self):
        vaso, longe = circulo(0, 0, 5), circulo(-40, 0, 5)
        with patch.object(radai_geom, "_dentro_dos_aneis", side_effect=lambda p, _: np.arange(len(p)) % 2 > 0):
            self.assertEqual(radai_geom.descontar_aneis([vaso, longe], [quadro(1, -10, 20)]), ([1], []))

    def test_o_pedaco_solto_pelo_corte_sai_e_o_ligado_fica(self):
        coracao = {z: [quadro(-20, 2, 60, 20)] for z in range(5)}
        ponta = lambda z: quadro(0, 0, 2, 10, z=z * 1.0)
        vaso = [(z, ponta(z)) for z in range(2)]
        self.assertEqual(V.sem_coracao(vaso, coracao), ([], []), "2 x 2 x 1 mm sem ligação com nada")
        ficam, novos = V.sem_coracao(vaso + [(2, quadro(1, 0, 2, 10, z=2.0)), (3, quadro(0, -8, 3, 9.5, z=3.0))], coracao)
        self.assertEqual((ficam, len(novos)), ([3], 3), "ligado ao resto do vaso, o pedaço fica")
        ja_solto = [(0, quadro(30, -5, 2)), *vaso]
        self.assertEqual(V.sem_coracao(ja_solto, coracao), ([0], []), "o pedaço pequeno que já existia longe do corte não muda")
        soltou = [(0, quadro(0, 0, 2, 1.5)), (1, quadro(0, 1, 2, 9, z=1.0)), (2, quadro(0, 5, 2, 9, z=2.0))]
        self.assertEqual(V.sem_coracao(soltou, coracao), ([], []), "o corte vizinho ficou sem o resto do vaso")

    def test_o_vaso_fino_continuo_fica_com_qualquer_espacamento(self):
        for nome, alturas, folga in (("regular", np.arange(6) * 3.0, 0), ("inclinada", np.arange(6) * 3.0, 1.4e-5),
                                     ("mista", np.r_[0, 3, 6, 7.5, 9, 10.5], 0), ("grossa", np.r_[0, 1, 2, 7, 12, 17], 0)):
            coracao = {k: [quadro(1, -20, 40, z=z)] for k, z in enumerate(alturas)}
            fino = [(k, circulo(0, 0, 1.45, z=z)) for k, z in enumerate(alturas)]
            longe = [(k, circulo(-60, 0, 8, z=z + folga)) for k, z in enumerate(alturas)]
            with self.subTest(nome):
                ficam, novos = V.sem_coracao(fino + longe, coracao)
                self.assertEqual((ficam, len(novos)), (list(range(6, 12)), 6))
        ficam, novos = V.sem_coracao([(0, circulo(0, 0, 1.45)), (9, circulo(0, 0, 1.45, z=40.0))], {0: [quadro(1, -20, 40)]})
        self.assertEqual((ficam, novos), ([1], []), "o corte seguinte do vaso está longe demais para ser ligação")


class AParede(unittest.TestCase):
    """A camada fina que a rede deixa sobre o coração não é vaso; o ramo que sai dele é."""

    @staticmethod
    def cena(espaco):
        z, y, x = np.mgrid[tuple(slice(int(n / e)) for n, e in zip((60, 120, 120), espaco))] * np.reshape(espaco, (3, 1, 1, 1))
        raio = (x - 60) ** 2 + (y - 45) ** 2 + (z - 30) ** 2
        parede = (raio <= 30 ** 2) & (y > 50)
        veia = ((y - 60 - .35 * (x - 60)) ** 2 / (1 + .35 ** 2) + (z - 30) ** 2 <= 3.5 ** 2) & (x > 60)
        ramo = ((x - 95) ** 2 + (z - 30) ** 2 <= 1.2 ** 2) & (y > 40)
        return raio <= 28 ** 2, parede, veia, ramo

    def test_a_camada_sai_e_o_vaso_que_nasce_ali_fica(self):
        for espaco in ((2, 1, 1), (1.5, .7, .7), (1.5, 1.5, 1.5), (3, .98, .98)):
            with self.subTest(espaco):
                coracao, parede, veia, ramo = self.cena(espaco)
                fora, inteiro, tirado = V.sem_parede(parede | veia | ramo, coracao, espaco)
                so_parede = parede & ~coracao & ~veia & ~ramo
                self.assertAlmostEqual(tirado, ((parede | veia | ramo) & ~coracao & ~fora).sum() * np.prod(espaco) / 1000)
                self.assertLess((fora & so_parede).sum(), .16 * so_parede.sum())
                self.assertGreater((fora & veia).sum(), .97 * (veia & ~coracao).sum())
                np.testing.assert_array_equal(fora & ramo, ramo & ~coracao)
                self.assertFalse((fora & ~(parede | veia | ramo) | fora & coracao).any(), "nada entra e nada fica no coração")

    def test_o_contorno_ainda_comeca_dentro_do_coracao(self):
        coracao, parede, veia, _ = self.cena((2, 1, 1))
        fora, inteiro, _ = V.sem_parede(parede | veia, coracao, (2, 1, 1))
        np.testing.assert_array_equal(inteiro & ~coracao, fora)
        y, x = np.nonzero((inteiro & coracao).any(0))
        self.assertGreater(len(x), 20)
        self.assertGreater(x.min(), 70, "do lado de dentro só fica o começo da veia, e não o átrio")

    def test_sem_o_que_tirar_nada_muda(self):
        coracao, parede, veia, ramo = self.cena((2, 1, 1))
        for vaso, limite in ((ramo & ~coracao, np.zeros_like(coracao)), (np.zeros_like(ramo), coracao)):
            fora, inteiro, tirado = V.sem_parede(vaso, limite, (2, 1, 1))
            self.assertEqual(tirado, 0)
            np.testing.assert_array_equal(fora, vaso)
            np.testing.assert_array_equal(inteiro, vaso)


class NoArquivo(unittest.TestCase):
    """Entrega completa do lote com um coração que entra em parte na artéria e na veia."""

    @classmethod
    def setUpClass(cls):
        import make_test_series
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(pasta.cleanup)
        cls.raiz = Path(pasta.name)
        make_test_series.escreve_serie(str(cls.raiz / "tc"), "SYNTHETIC", datetime(2026, 11, 8), FORMA[0])

    def entregar(self, prontos=True, coracao="heart", tudo_dentro=False, suavizar=1.5, arquivo="entregue", tarefas_nod=True, preparo_real=False, raio=14.6, parede=False, **opcoes):
        import radai_output
        y, x = np.mgrid[:128, :128]
        base, nod, vasos = (np.zeros(FORMA, np.uint8) for _ in range(3))
        base[3:9, 100:110, 60:70] = 1
        if coracao:
            base[2:10, (y - 70) ** 2 + (x - 96) ** 2 < raio ** 2] = 2
        nod[4:8, 60:68, 58:66] = 2
        vasos[3:9, 62:68, 70:98] = 3
        vasos[3:9, 80:86, 50:96] = 4
        if parede:
            r2 = (y - 70) ** 2 + (x - 96) ** 2
            vasos[3:9, (r2 < (raio + 1.2) ** 2) & (r2 > (raio - 3) ** 2) & (x > 92)] = 4
        if tudo_dentro:
            vasos[vasos == 3] = 0
            vasos[4:8, 66:72, 90:98] = 3
        cruas = {"total_v3": engine.MasksCruas(base, {1: "esophagus", 2: "heart"}), "lung_vessels": engine.MasksCruas(vasos, ROTULOS)}
        if tarefas_nod:
            cruas["lung_nodules"] = engine.MasksCruas(nod, {1: "lung", 2: "lung_nodules"})
        if prontos:
            q = lambda z, x0, y0, x1, y1: (z, quadro(x0 - .3, y0 - .2, x1 - x0, y1 - y0)[:, :2], -float((x1 - x0) * (y1 - y0)))
            arteria = [q(z, 90, 66, 98, 72) if tudo_dentro else q(z, 70, 62, 98, 68) for z in (range(4, 8) if tudo_dentro else range(3, 9))]
            cruas["lung_vessels"].no_nodulo = {"nodulos": [], "aneis": {
                "lung_arteries": V.empacotar(arteria), "lung_veins": V.empacotar([q(z, 50, 80, 96, 86) for z in range(3, 9)])}}
        destino = Path(tempfile.mkdtemp(dir=self.raiz))
        self.registro = []
        saida = radai_output.Saida(engine, self.raiz / "tc", destino, "RS_RadAI_20261108_12345678.dcm", tasks=list(cruas),
                                   versao="teste", suavizar_mm=suavizar, modalidade="CT", log=self.registro.append)

        def preparar(masks, **k):
            masks = dict(masks)
            if coracao == "heart":
                masks["heart"] = masks.pop("heart_model")
            return masks, {}

        with patch.object(engine, "preparar_full", side_effect=engine.preparar_full if preparo_real else preparar):
            opcoes.setdefault("protocolos", ["sbrt_pulmao"])
            r = saida.full_e_oar(cruas, modo="perso", regioes=["torax"], prv_da=False, tasks_explicitas=[], **opcoes)
        self.arquivo = r[arquivo]
        return self.ler(self.arquivo)

    def inclinada(self, graus):
        """A mesma série com o plano dos cortes inclinado."""
        a = np.deg2rad(graus)
        giro = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
        pasta = Path(tempfile.mkdtemp(dir=self.raiz))
        for arquivo in (self.raiz / "tc").iterdir():
            ds = pydicom.dcmread(arquivo)
            ds.ImagePositionPatient = ["%.6f" % v for v in giro @ np.array(ds.ImagePositionPatient, float)]
            ds.ImageOrientationPatient = ["%.8f" % v for v in np.r_[giro[:, 0], giro[:, 1]]]
            ds.save_as(pasta / arquivo.name)
        return pasta

    def gravar(self, coracao, arteria, veia=(24, 24, 6), prontos=False, tps=None, tc=None, **opcoes):
        """Etapa final com discos (x, y, raio) em pixels. O coração e a artéria são listas de discos nos mesmos cortes."""
        y, x = np.mgrid[:128, :128]

        def mascara(discos, z0, z1):
            m = np.zeros(FORMA, bool)
            for cx, cy, r in discos:
                m[z0:z1] |= (y - cy) ** 2 + (x - cx) ** 2 < r ** 2
            return m
        masks = {"lung_arteries": mascara(arteria, 3, 9), "lung_veins": mascara([veia], 3, 9)}
        if coracao:
            masks["heart"] = mascara(coracao, 2, 10)
        if prontos:
            opcoes["aneis_prontos"] = {"lung_arteries": V.empacotar(
                [(z, circulo(*disco)[:, :2], -np.pi * disco[2] ** 2) for z in range(3, 9) for disco in arteria])}
        with patch.object(engine, "tps_destino", return_value=tps or engine.TPS_ECLIPSE):
            return self.ler(engine.build_rtstruct(str(tc or self.raiz / "tc"), masks, origem={k: "nosso" for k in masks},
                                                  suavizar_mm=1.5, modalidade="CT", **opcoes)[0])

    @staticmethod
    def ler(caminho):
        ds = pydicom.dcmread(caminho)
        numero = {int(x.ROINumber): str(x.ROIName) for x in ds.StructureSetROISequence}
        assert set(numero) == {int(x.ReferencedROINumber) for x in ds.ROIContourSequence} == {
            int(x.ReferencedROINumber) for x in ds.RTROIObservationsSequence}
        return {numero[int(x.ReferencedROINumber)]: [np.array(c.ContourData, float).reshape(-1, 3) for c in x.ContourSequence]
                for x in ds.ROIContourSequence}

    def comum_ml(self, vaso, coracao):
        soma = tudo = 0.0
        for z in {p[0, 2] for p in vaso}:
            total, dentro = area([p for p in vaso if p[0, 2] == z], [p for p in coracao if p[0, 2] == z])
            soma, tudo = soma + dentro, tudo + total
        return tudo * CORTE / 1000, soma * CORTE / 1000

    def conferir(self, rois, coracao=None):
        coracao = coracao or rois["Heart_ai"]
        for nome in ("LungArteries_ai", "LungVeins_ai"):
            total, dentro = self.comum_ml(rois[nome], coracao)
            self.assertGreater(total, 2, nome)
            self.assertLess(dentro, .02, nome)
        self.assertFalse([n for n in rois if n.startswith("_")], "insumo interno no arquivo")

    def test_contorno_em_subpixel(self):
        rois = self.entregar()
        self.conferir(rois)
        ponta = min(p[:, 0].min() for p in rois["LungVeins_ai"])
        self.assertAlmostEqual(ponta, (50 - .3) * PIXEL - 128, delta=.01, msg="fora do coração o contorno pronto não muda")

    def test_contorno_pela_mascara_com_o_suavizado_final(self):
        self.conferir(self.entregar(prontos=False))

    def test_a_camada_sobre_o_coracao_nao_vai_para_o_arquivo(self):
        rois = self.entregar(prontos=False, parede=True)
        self.conferir(rois)
        longe = max(p[:, 0].max() for p in rois["LungVeins_ai"])
        self.assertLess(longe, 97 * PIXEL - 128, "a veia chega ao coração por x menor; depois disso só haveria a camada")
        self.assertEqual(len([m for m in self.registro if "lung_veins" in m and "mL de camada fina colada no coração" in m]), 1)
        ds = pydicom.dcmread(self.arquivo)
        nome = {r.ROINumber: str(r.ROIName) for r in ds.StructureSetROISequence}
        notas = {nome[o.ReferencedROINumber]: str(o.get("ROIObservationDescription", "")) for o in ds.RTROIObservationsSequence}
        self.assertIn("camada fina colada no cora", notas["LungVeins_ai"])

    def test_o_vaso_fino_junto_do_coracao_na_serie_inclinada(self):
        pedido = dict(coracao=[(80, 64, 14)], arteria=[(30, 64, 6), (66.2, 61.3, .72)], prontos=True)
        for graus in (0, 3, 12):
            with self.subTest(graus):
                self.assertEqual(len(self.gravar(tc=self.inclinada(graus), **pedido)["LungArteries_ai"]), 12)

    def test_no_full_e_no_protocolo_proprio(self):
        self.conferir(self.entregar(prontos=False, anatomia_geral_full=True, arquivo="full"))
        proprio = dict(id="p1", nome="Da estação", modalidade="CT", estruturas=["Heart_ai", "LungArteries_ai", "LungVeins_ai"],
                       merges=[], derivadas=[], vazias=[], tem_achado=False)
        self.conferir(self.entregar(prontos=False, tarefas_nod=False, protocolos=[], protocolo=proprio))

    def test_vale_com_o_coracao_fora_da_entrega(self):
        coracao = self.entregar()["Heart_ai"]
        for prontos in (True, False):
            with self.subTest(prontos=prontos):
                rois = self.entregar(prontos=prontos, oar_fora=["heart"])
                self.assertNotIn("Heart_ai", rois)
                self.conferir(rois, coracao)

    def test_sem_heart_final_vale_o_coracao_da_rede(self):
        coracao = self.entregar()["Heart_ai"]
        rois = self.entregar(coracao="heart_model")
        self.conferir(rois, coracao)

    def test_o_protocolo_sem_coracao_carrega_o_da_rede(self):
        disponiveis = {"lung_arteries", "lung_veins", "heart_model", "liver", "pericardium"}
        for vaso in ("lung_arteries", "lung_veins"):
            self.assertLessEqual({vaso, "heart", "heart_model"}, engine.plano_de_rotulos({vaso}, disponiveis))
        proprio = dict(id="p1", nome="Da estação", modalidade="CT", estruturas=["LungArteries_ai", "LungVeins_ai"],
                       merges=[], derivadas=[], vazias=[], tem_achado=False)
        rois = self.entregar(prontos=False, tarefas_nod=False, protocolos=[], protocolo=proprio, preparo_real=True, raio=19)
        self.assertEqual(set(rois), {"LungArteries_ai", "LungVeins_ai"})
        alturas = {p[0, 2] for v in rois.values() for p in v}
        self.conferir(rois, [circulo(96 * PIXEL - 128, 70 * PIXEL - 128, 18 * PIXEL, z=z) for z in alturas if 6 <= z <= 27])

    def test_destino_que_liga_o_furo_a_borda(self):
        with patch.object(engine, "tps_destino", return_value=engine.TPS_MONACO):
            self.conferir(self.entregar())
            self.conferir(self.entregar(prontos=False))

    def test_o_coracao_inteiro_dentro_do_vaso_abre_um_furo(self):
        for tps in (engine.TPS_ECLIPSE, engine.TPS_MONACO):
            for prontos in (False, True):
                with self.subTest(tps=tps, prontos=prontos):
                    rois = self.gravar([(64, 64, 8)], [(64, 64, 20)], prontos=prontos, tps=tps)
                    self.conferir(rois)
                    por_corte = {}
                    for p in rois["LungArteries_ai"]:
                        por_corte.setdefault(p[0, 2], []).append(p)
                    self.assertEqual({len(a) for a in por_corte.values()}, {1 if tps == engine.TPS_MONACO else 2},
                                     "o destino que pede a fenda recebe um anel só por corte")

    def test_o_coracao_em_duas_pecas_no_mesmo_corte(self):
        self.conferir(self.gravar([(76, 40, 9), (76, 88, 9)], [(64, 40, 10)], (64, 88, 10)))

    def test_a_borda_que_sobra_encosta_no_coracao(self):
        for prontos in (False, True):
            with self.subTest(prontos=prontos):
                coracao, vaso = [(80, 64, 14)], [(64, 64, 10)]
                rois, inteiro = self.gravar(coracao, vaso, prontos=prontos), self.gravar([], vaso, prontos=prontos)
                total, dentro = self.comum_ml(inteiro["LungArteries_ai"], rois["Heart_ai"])
                self.assertGreater(dentro, .5)

                self.assertAlmostEqual(self.comum_ml(rois["LungArteries_ai"], rois["Heart_ai"])[0], total - dentro, delta=.002 * total)

    def test_o_contorno_pronto_quase_todo_dentro_conserva_o_resto(self):
        rois = self.gravar([(64, 64, 14)], [(74, 64, 6), (30, 64, 6)], prontos=True)
        self.conferir(rois)
        self.assertEqual(len(rois["LungArteries_ai"]), 12, "sobra a ponta do primeiro anel e o segundo inteiro")

    def test_as_medidas_e_as_unioes_ficam_sem_o_coracao(self):
        meta = {"devolver_mascaras": True}
        self.gravar([(80, 64, 14)], [(64, 64, 10)], meta=meta)
        medidas = {k: np.asarray(engine._bool_seguro(m)) for k, m in meta["mascaras"].items()}
        self.assertFalse((medidas["heart"] & medidas["lung_arteries"]).any())
        self.assertTrue(medidas["lung_arteries"].any())
        proprio = dict(id="p1", nome="Da estação", modalidade="CT", estruturas=["Heart_ai"], derivadas=[], vazias=[], tem_achado=False,
                       merges=[{"nome": "VasosPulmao", "de": ["LungArteries_ai", "LungVeins_ai"]}])
        rois = self.entregar(prontos=False, tarefas_nod=False, protocolos=[], protocolo=proprio)
        self.assertEqual(set(rois), {"Heart_ai", "VasosPulmao"})
        total, dentro = self.comum_ml(rois["VasosPulmao"], rois["Heart_ai"])
        self.assertGreater(total, 4)
        self.assertLess(dentro, .02)

    def test_o_coracao_que_o_portao_de_regiao_retira_ainda_limita(self):
        proprio = dict(id="p1", nome="Da estação", modalidade="CT", estruturas=["Heart_ai", "LungArteries_ai", "LungVeins_ai"],
                       merges=[], derivadas=[], vazias=[], tem_achado=False)
        rois = self.entregar(prontos=False, tarefas_nod=False, protocolos=[], protocolo=proprio, preparo_real=True)
        self.assertEqual(set(rois), {"LungArteries_ai", "LungVeins_ai"}, "com menos de 100 cm³ e sem tórax, o coração não sai")
        alturas = {p[0, 2] for v in rois.values() for p in v}
        self.conferir(rois, [circulo(96 * PIXEL - 128, 70 * PIXEL - 128, 13.6 * PIXEL, z=z) for z in alturas if 6 <= z <= 27])

    def test_a_estrutura_que_fica_vazia_sai_sem_derrubar_o_arquivo(self):
        for prontos in (True, False):
            with self.subTest(prontos=prontos):
                rois = self.entregar(prontos=prontos, tudo_dentro=True)
                self.assertNotIn("LungArteries_ai", rois)
                self.assertLessEqual({"Heart_ai", "LungVeins_ai", "lung_nodules_ai"}, set(rois))
                self.assertTrue([m for m in self.registro if "lung_arteries" in m or "LungArteries_ai" in m], self.registro)

    def test_sem_coracao_na_serie_nada_muda(self):
        rois = self.entregar(coracao=None)
        self.assertEqual([len(p) for p in rois["LungArteries_ai"]], [4] * 6)


if __name__ == "__main__":
    unittest.main()
