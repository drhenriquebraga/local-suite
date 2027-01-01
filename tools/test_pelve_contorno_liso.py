"""O contorno das drenagens pélvicas na TC de clínica: liso, com borda única entre cadeias, e o mesmo na máscara e no arquivo."""
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "app"), str(Path(__file__).resolve().parent)]
import numpy as np
import SimpleITK as sitk
from scipy import ndimage as nd
import engine
import radai_pelve as perfil
import radai_pelve_exec as px
import test_pelve_estruturas as bacia
from radai_rt import PlanoDaImagem, centros_no_poligono

PIXEL, CORTE = 250 / 256, 3.0


def grade(forma, mm, origem=(0., 0., 0.), direcao=np.eye(3)):
    g = sitk.Image([int(n) for n in forma[::-1]], sitk.sitkUInt8)
    g.SetSpacing([float(v) for v in mm])
    g.SetOrigin([float(v) for v in origem])
    g.SetDirection(np.ravel(direcao).tolist())
    return g


def raster(aneis, forma, vezes=1):
    """Paridade por corte, com `vezes` pontos por pixel."""
    m = np.zeros((forma[0], forma[1] * vezes, forma[2] * vezes), bool)
    for z, p in aneis:
        m[z] ^= centros_no_poligono((np.asarray(p) + .5) * vezes - .5, 0, m.shape[2] - 1, 0, m.shape[1] - 1)
    return m


def quinas(aneis, mm):
    """Graus de virada por centímetro de borda, sem o que fica abaixo de 1 mm."""
    graus = borda = 0.
    for _, p in aneis:
        p = np.vstack((p, p[:1])) * mm
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
        t = np.arange(0, s[-1], .25)
        q = nd.gaussian_filter1d(np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])], 4, axis=0, mode="wrap")
        v = np.diff(np.vstack((q, q[:2])), axis=0)
        a = np.arctan2(v[:, 1], v[:, 0])
        graus += np.degrees(np.abs((np.diff(a) + np.pi) % (2 * np.pi) - np.pi).sum())
        borda += s[-1] / 10
    return graus / borda


class Desenho(unittest.TestCase):
    """Peças geométricas na grade de montagem, sem série nem arquivo."""

    @classmethod
    def setUpClass(cls):
        import radai_pelve_contorno as contorno
        cls.c = contorno
        z, y, x = np.ogrid[:40, :70, :90]
        rot = np.zeros((40, 70, 90), np.uint8)
        nos = ((y - 34) / 20) ** 2 + ((x - 34) / 24) ** 2 <= 1
        rot[np.broadcast_to(nos & (z >= 6) & (z < 32), rot.shape)] = 1
        rot[(rot == 1) & (x + .4 * y > 48)] = 2
        rot[10:20, 30:36, 8:16] = 0

        rot[12:26, 30:32, 56:74] = 2
        rot[14:26, 40:46, 28:34] = 0
        rot[20:22, 10:18, 70:82] = 3
        cls.orgaos = np.zeros_like(rot)
        cls.orgaos[:, 50:, :] = contorno.OSSO
        cls.orgaos[:, :19, :60] = contorno.VISCERA
        rot[cls.orgaos > 0] = 0
        alvo = np.broadcast_to(((y - 36) ** 2 + (x - 70) ** 2 <= 90) & (z >= 4) & (z < 16), rot.shape) & (rot == 0) & (cls.orgaos == 0)
        uniao = nd.binary_closing(np.pad((rot > 0) | alvo, 4), iterations=2)[4:-4, 4:-4, 4:-4] & (cls.orgaos == 0) | (rot > 0) | alvo
        cls.regioes = contorno.regioes(rot, None, alvo, uniao)
        cls.caixa = grade(rot.shape, (1.5,) * 3)
        cls.ref = grade((20, 110, 142), (PIXEL, PIXEL, CORTE), (-.3, -.2, .4))
        cls.nn = px.transpor(cls.regioes, cls.caixa, cls.ref, True)
        cls.na_tc = px.transpor(cls.orgaos, cls.caixa, cls.ref, True)
        cls.d = contorno.Desenho(cls.regioes, cls.caixa, cls.nn, cls.ref, cls.orgaos, cls.na_tc)
        cls.mapa = cls.d.mapa()
        cls.pecas = {"cadeia 1": contorno.da_cadeia(1), "cadeia 2": contorno.da_cadeia(2), "cadeia 3": contorno.da_cadeia(3),
                     "linfonodos": contorno.NOS, "alvo": contorno.ALVO, "união": contorno.TODAS}
        cls.aneis = {n: [(z, p) for z, p, _ in lista] for n, lista in cls.d.aneis(cls.pecas).items()}

    def test_mascara_e_contorno_sao_o_mesmo_desenho(self):
        for nome, codigos in self.pecas.items():
            m = self.c.soma(self.mapa, codigos)
            self.assertTrue(m.any(), nome)
            self.assertLessEqual((raster(self.aneis[nome], m.shape) ^ m).sum(), 2, nome)

    def test_volume_centro_e_cortes(self):
        for nome, codigos in self.pecas.items():
            montada, m, nn = (self.c.soma(a, codigos) for a in (self.regioes, self.mapa, self.nn))
            with self.subTest(nome):
                np.testing.assert_array_equal(m.any((1, 2)), nn.any((1, 2)))
                if nome == "cadeia 3":
                    continue
                area = sum(abs(np.dot(p[:, 0], np.roll(p[:, 1], -1)) - np.dot(np.roll(p[:, 0], -1), p[:, 1])) / 2 * (1 if centro else -1)
                           for z, p in self.aneis[nome] for centro in [self.por_fora(nome, z, p)])

                cheio = nd.map_coordinates(montada.sum((1, 2)).astype(float), [(np.arange(20) * CORTE + .4) / 1.5], order=1).sum() * 2.25 / PIXEL ** 2
                self.assertLess(abs(area - cheio) * PIXEL ** 2 * CORTE / 1000, max(.3, .015 * cheio * PIXEL ** 2 * CORTE / 1000))
                a, b = (np.array(nd.center_of_mass(k)[1:]) for k in (montada, m))
                np.testing.assert_allclose(a * 1.5, b * PIXEL + [-.2, -.3], atol=.35)

    def por_fora(self, nome, z, p):
        """Falso quando o anel é um furo."""
        outros = [q for k, q in self.aneis[nome] if k == z and q is not p]
        ponto = np.round(p[0], 6)
        return sum(bool(dentro(q, ponto)) for q in outros) % 2 == 0

    def test_nada_some(self):
        m = self.c.soma(self.mapa, self.c.da_cadeia(2))
        z = int(round((18 * 1.5 - .4) / CORTE))
        ponta = m[z, int(30 * 1.5 / PIXEL):int(33 * 1.5 / PIXEL), int(58 * 1.5 / PIXEL):int(72 * 1.5 / PIXEL)]
        self.assertTrue(ponta.any(0).all(), "a ponta fina continua inteira")
        self.assertEqual(int(self.c.soma(self.mapa, (3,)).any((1, 2)).sum()), 1, "a peça de um corte só")
        furo = [p for k, p in self.aneis["cadeia 1"] if k == z and not self.por_fora("cadeia 1", k, p)]
        furo += [p for k, p in self.aneis["linfonodos"] if k == z and not self.por_fora("linfonodos", k, p)]
        self.assertTrue(furo, "o furo continua furo")

    def test_borda_unica_e_soma_exata(self):
        fina = {n: raster(a, self.mapa.shape, 6) for n, a in self.aneis.items()}
        soma = sum(fina["cadeia %d" % i].astype(np.uint8) for i in (1, 2, 3))
        self.assertLessEqual(int(soma.max()), 1, "cadeias não se cruzam")
        np.testing.assert_array_equal(soma > 0, fina["linfonodos"])
        self.assertFalse((fina["linfonodos"] & ~fina["união"]).any())
        self.assertFalse((fina["alvo"] & ~fina["união"]).any())

    def test_a_divisa_interna_nao_sai_em_blocos(self):
        """Uma cadeia dentro do alvo deixa dele só uma lâmina de um voxel, que o alisamento pode apagar."""
        c = self.c
        z, y, x = np.ogrid[:24, :50, :70]
        alvo = np.broadcast_to(((y - 24) / 16) ** 2 + ((x - 34) / 24) ** 2 <= 1, (24, 50, 70)) & (z >= 5) & (z < 19)
        rot = np.where(nd.binary_erosion(alvo, np.ones((1, 3, 1))) & (y > 20), 9, 0).astype(np.uint8)
        regioes = c.regioes(rot, None, alvo, alvo)
        caixa, ref = grade(alvo.shape, (1.5,) * 3), grade((12, 78, 109), (PIXEL, PIXEL, CORTE), (-.3, -.2, .4))
        vazio = np.zeros(alvo.shape, np.uint8)
        d = c.Desenho(regioes, caixa, px.transpor(regioes, caixa, ref, True), ref, vazio, px.transpor(vazio, caixa, ref, True))
        for nome, aneis in d.aneis({"alvo": c.ALVO, "pré-sacral": c.da_cadeia(9)}).items():
            self.assertLess(quinas([(z, p) for z, p, _ in aneis], np.array([PIXEL, PIXEL])), 45, nome)
            self.assertEqual(len(aneis), len({z for z, _, _ in aneis}), nome)

    def test_nao_entra_em_orgao(self):
        self.assertFalse(((self.mapa > 0) & (self.na_tc > 0)).any())

    def test_pontos_e_lisura(self):
        mm = np.array([PIXEL, PIXEL])
        for nome in ("cadeia 1", "cadeia 2", "união"):
            lados = np.concatenate([np.hypot(*(np.roll(p, -1, 0) - p).T) * PIXEL for _, p in self.aneis[nome]])
            self.assertLessEqual(lados.max(), 1.01)
            self.assertGreater(lados.mean(), .45)
            self.assertLess(quinas(self.aneis[nome], mm), 60)


def dentro(p, ponto):
    x, y = ponto
    a, b = p, np.roll(p, -1, 0)
    corta = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        return (corta & (x < (b[:, 0] - a[:, 0]) * (y - a[:, 1]) / (b[:, 1] - a[:, 1]) + a[:, 0])).sum() % 2


class NaSerie(unittest.TestCase):
    """Da TC de clínica ao arquivo entregue, com as redes trocadas por peças geométricas."""


    GRADES = {"HFS": (1, 1, 1), "HFP": (-1, -1, 1), "FFS": (-1, 1, -1), "obliqua": (1, 1, 1), "variavel": (1, 1, 1)}

    @classmethod
    def setUpClass(cls):
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(pasta.cleanup)
        cls.raiz, cls.feitos = Path(pasta.name), {}
        org = bacia.pelve()
        cima = lambda m: np.pad(np.broadcast_to(m, bacia.FORMA), ((0, 40), (0, 0), (0, 0)))
        cls.nos = cima(bacia.linfonodos(org))
        cls.caixa = grade(cls.nos.shape, (1.5,) * 3)

        cls.nos[36:60, 80:86, bacia.MEIO + 37:bacia.MEIO + 43] = False
        cls.nos[62:74, 100:102, bacia.MEIO + 14:bacia.MEIO + 34] = True
        cls.org = {k: cima(m) for k, m in org.items()}
        cls.org["vertebrae_L5"] = np.zeros_like(cls.nos)
        cls.org["vertebrae_L5"][90:110, 95:112, bacia.MEIO - 15:bacia.MEIO + 15] = True
        cls.nos &= ~(cls.org["sacrum"] | cls.org["hip_left"] | cls.org["hip_right"])

    @classmethod
    def serie(cls, qual):
        import pydicom
        from pydicom.dataset import FileDataset, FileMetaDataset
        from pydicom.uid import ExplicitVRLittleEndian, generate_uid
        n = np.array([262, 232, 74])
        mm = np.array([PIXEL, PIXEL, CORTE])
        gira = np.diag(np.array(cls.GRADES[qual], float))
        if qual == "obliqua":
            c, s = np.cos(np.radians(8)), np.sin(np.radians(8))
            gira = np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
        meio = np.array(cls.caixa.TransformContinuousIndexToPhysicalPoint([(k - 1) / 2 for k in cls.nos.shape[::-1]]))
        origem = meio + [.13, .21, .4] - gira @ (mm * (n - 1) / 2)
        pasta = cls.raiz / qual
        pasta.mkdir()
        estudo, serie, quadro = (generate_uid() for _ in range(3))
        z = np.arange(n[2]) * CORTE + (np.arange(n[2]) >= 30) * 2.0 * (qual == "variavel")
        for i in range(n[2]):
            meta = FileMetaDataset()
            meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.2"
            meta.MediaStorageSOPInstanceUID = generate_uid()
            meta.TransferSyntaxUID, meta.ImplementationClassUID = ExplicitVRLittleEndian, generate_uid()
            ds = FileDataset(None, {}, file_meta=meta, preamble=b"\0" * 128)
            ds.SOPClassUID, ds.SOPInstanceUID = meta.MediaStorageSOPClassUID, meta.MediaStorageSOPInstanceUID
            ds.StudyInstanceUID, ds.SeriesInstanceUID, ds.FrameOfReferenceUID = estudo, serie, quadro
            ds.Modality, ds.PatientName, ds.PatientID, ds.PatientSex, ds.PatientBirthDate = "CT", "FANTOMA", "SYNTHETIC", "O", ""
            ds.StudyDate = ds.SeriesDate = "20260101"
            ds.StudyTime = ds.SeriesTime = "120000"
            ds.StudyID, ds.SeriesNumber, ds.InstanceNumber = "1", 1, i + 1
            ds.PatientPosition = qual if qual in ("HFP", "FFS") else "HFS"
            ds.ImagePositionPatient = [round(float(v), 4) for v in origem + gira[:, 2] * z[i]]
            ds.ImageOrientationPatient = [round(float(v), 6) for v in (*gira[:, 0], *gira[:, 1])]
            ds.PixelSpacing, ds.SliceThickness = [PIXEL, PIXEL], CORTE
            ds.Rows, ds.Columns = int(n[1]), int(n[0])
            ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
            ds.BitsAllocated = ds.BitsStored = 16
            ds.HighBit, ds.PixelRepresentation, ds.RescaleIntercept, ds.RescaleSlope = 15, 1, 0, 1
            ds.PixelData = np.full((n[1], n[0]), -90, np.int16).tobytes()
            ds.save_as(pasta / ("%03d.dcm" % i), enforce_file_format=True)

    @classmethod
    def entregar(cls, qual, tps=None, desenhar=None):
        """O arquivo de uma série: (máscaras do perfil, anéis por estrutura em índice da TC, conjunto DICOM)."""
        chave = qual, tps, desenhar
        if chave in cls.feitos:
            return cls.feitos[chave]
        import pydicom
        import radai_output
        pasta = cls.raiz / qual
        if not pasta.exists():
            cls.serie(qual)
        ref = engine.load_sitk(str(pasta))
        base = {k: px.transpor(m, cls.caixa, ref) for k, m in cls.org.items()}
        inteira, vista = px.anatomia, {}

        def anatomia(*a, **k):
            r = inteira(*a, **k)
            vista["caixa"] = r[2]
            vista["nos"] = px.transpor(cls.nos, cls.caixa, r[2])
            return r

        def compor(q, ct, org, *resto):
            q["marco_sacral"] = 72
            nos = vista["nos"] & ~np.logical_or.reduce([org[k] for k in ("sacrum", "hip_left", "hip_right", "urinary_bladder", "colon")])
            z, y, x = np.ogrid[tuple(slice(n) for n in nos.shape)]
            m = np.argwhere(org["urinary_bladder"]).mean(0) + [0, 19, 0]
            alvo = (((z - m[0]) / 12) ** 2 + ((y - m[1]) / 8) ** 2 + ((x - m[2]) / 16) ** 2 <= 1) & ~org["urinary_bladder"] & ~org["colon"]
            return nos | alvo, nos, alvo
        vazio = lambda *a: np.zeros(a[2].shape, np.uint8)
        with patch.object(perfil, "disponivel", return_value=True), patch.object(perfil, "pastas", return_value=(None,) * 4), \
                patch.object(px.pi, "predizer", vazio), patch.object(px.pi, "predizer_choi", side_effect=lambda *a: np.zeros(a[3], np.uint8)), \
                patch.object(px, "anatomia", anatomia), patch.object(px, "compor19", compor), \
                patch.object(px, "limite", side_effect=lambda pasta, ct, coluna, disco=False: np.full(ct.shape, not disco)), \
                patch.object(px, "muscular", side_effect=lambda pasta, ct, fem: (np.zeros(ct.shape, bool), 60)), \
                patch.object(px, "iliacas_inteiras", side_effect=lambda ref, base, caixa, ct, org, log=None, notas=None: {k: org[k] for k in px.ILIACAS}), \
                (patch.object(px, "desenhar", desenhar) if desenhar else nullcontext()):
            r = px.processar(ref, {"total_v3": dict(base)}, dict(perfil="pelve_ginecologica", avulsa=False), None, "cpu", None, lambda: False)
        rotulos = np.where(base["sacrum"], 1, 0).astype(np.uint8)
        destino = Path(tempfile.mkdtemp(dir=cls.raiz))
        saida = radai_output.Saida(engine, pasta, destino, "RS_RadAI_20261108_12345678.dcm", tasks=["total_v3"], versao="teste",
                                   modalidade="CT")
        with patch.object(engine, "tps_destino", return_value=tps or engine.TPS_ECLIPSE):
            f = saida.full_e_oar({"total_v3": engine.MasksCruas(rotulos, {1: "sacrum"})}, modo="perso", regioes=["pelve"],
                                 protocolos=[perfil.PERFIS["pelve_ginecologica"][0]], prv_da=False, extras=perfil.juntar(None, r))
        ds = pydicom.dcmread(f["entregue"])
        imagens = {}
        for arquivo in pasta.glob("*.dcm"):
            h = pydicom.dcmread(arquivo, stop_before_pixels=True)
            corte = int(round(ref.TransformPhysicalPointToContinuousIndex([float(v) for v in h.ImagePositionPatient])[2]))
            imagens[str(h.SOPInstanceUID)] = corte, h
        if qual == "variavel":
            ordem = sorted(imagens, key=lambda u: float(imagens[u][1].ImagePositionPatient[2]))
            imagens = {u: (i, imagens[u][1]) for i, u in enumerate(ordem)}
        planos = {u: PlanoDaImagem(h) for u, (_, h) in imagens.items()}
        nomes, aneis = {int(x.ROINumber): str(x.ROIName) for x in ds.StructureSetROISequence}, {}
        for x in ds.ROIContourSequence:
            for c in x.get("ContourSequence", ()):
                u = str(c.ContourImageSequence[0].ReferencedSOPInstanceUID)
                p = np.array(c.ContourData, float).reshape(-1, 3)
                aneis.setdefault(nomes[int(x.ReferencedROINumber)], []).append((imagens[u][0], planos[u].pixels(p)))
        cls.feitos[chave] = {n: np.asarray(m) for n, m in r.items()}, aneis, ds
        return cls.feitos[chave]

    def test_o_arquivo_e_a_mascara_em_toda_posicao(self):
        volumes = {}
        for qual in self.GRADES:
            mascaras, aneis, _ = self.entregar(qual)
            self.assertIn("LNL_PELVIS_ai", mascaras)
            for nome, m in mascaras.items():
                with self.subTest(serie=qual, estrutura=nome):
                    self.assertLessEqual(int((raster(aneis[nome], m.shape) ^ m).sum()), 2 + .0002 * m.sum())

                    if qual != "variavel" and nome not in perfil.CADEIAS:
                        volumes.setdefault(nome, []).append(m.sum())
        for nome, v in volumes.items():
            self.assertLess(max(v) / min(v), 1.02, nome)

    def test_liso_e_com_mais_pontos(self):
        for qual in ("HFS", "HFP", "obliqua"):
            _, aneis, _ = self.entregar(qual)
            for nome in ("LNL_PELVIS_ai", "PELVIS_UNION_ai", "LN_Obturat_L_ai"):
                with self.subTest(serie=qual, estrutura=nome):
                    lados = np.concatenate([np.hypot(*(np.roll(p, -1, 0) - p).T) * PIXEL for _, p in aneis[nome]])
                    self.assertLess(np.sqrt((lados ** 2).mean()), 1)
                    self.assertLessEqual(lados.max(), 1.05)

    def test_cadeias_sem_fresta_nem_cruzamento(self):
        for qual in ("HFS", "HFP"):
            mascaras, aneis, _ = self.entregar(qual)
            forma = mascaras["LNL_PELVIS_ai"].shape
            soma = sum(raster(aneis[n], forma, 4).astype(np.uint8) for n in perfil.CADEIAS if n in aneis)
            tudo = raster(aneis["LNL_PELVIS_ai"], forma, 4)
            self.assertLessEqual(int((soma > 1).sum()), 2)
            self.assertLessEqual(int(((soma > 0) != tudo).sum()), 2)

    def test_monaco_liga_o_furo_a_borda(self):
        mascaras, aneis, _ = self.entregar("HFS")
        _, monaco, _ = self.entregar("HFS", engine.TPS_MONACO)
        nome = "LN_Obturat_L_ai"
        sinais = [np.dot(p[:, 0], np.roll(p[:, 1], -1)) - np.dot(np.roll(p[:, 0], -1), p[:, 1]) for _, p in aneis[nome]]
        self.assertLess(min(sinais) * max(sinais), 0, "a peça tem furo")
        self.assertLess(len(monaco[nome]), len(aneis[nome]))
        m = mascaras[nome]
        self.assertLessEqual(int((raster(monaco[nome], m.shape) ^ m).sum()), .005 * m.sum())

    def test_sem_o_desenho_sai_pela_mascara(self):
        def falha(*a):
            raise ValueError("sem apoio")
        lisas = self.entregar("HFS")[0]
        mascaras, aneis, ds = self.entregar("HFS", desenhar=falha)
        self.assertEqual(set(mascaras), set(lisas))
        self.assertEqual(set(mascaras) - set(aneis), set())

    def test_o_leitor_da_suite_devolve_a_mascara(self):
        from radai_rt import usa_plano_da_imagem
        _, _, ds = self.entregar("HFS")
        marcadas = {str(r.ROIName) for r in ds.StructureSetROISequence if usa_plano_da_imagem(r)}
        self.assertLessEqual(set(self.entregar("HFS")[0]), marcadas)

    def test_o_contorno_chega_ao_processo_de_acabamento(self):
        import json
        import radai_pos_filho as filho
        from radai_lung_vasos import desempacotar, empacotar
        m = engine.MascaraCompacta.de(np.pad(np.ones((2, 3, 3), bool), 2))
        m.aneis = empacotar([(2, np.array([[1.5, 1.5], [4.5, 1.5], [4.5, 4.5]]), 4.5)])
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            ida = filho.Mapas(pasta)
            pedido = json.loads(json.dumps(ida.preparar({"LNL_PELVIS": m})))
            ida.gravar()
            volta = filho.Mapas(pasta).ler(pedido)["LNL_PELVIS"]
            (z, xy, area), = desempacotar(volta.aneis)
            self.assertEqual((z, len(xy), area), (2, 3, 4.5))
            np.testing.assert_array_equal(volta.cheia(), m.cheia())
            volta = m = None

    def test_contorno_so_vale_para_a_mascara_dele(self):
        m = engine.MascaraCompacta.de(np.pad(np.ones((2, 3, 3), bool), 2))
        m.aneis = "anéis"
        self.assertIs(engine.MascaraCompacta.de(m).aneis, m.aneis)
        self.assertIsNone(getattr(m | m, "aneis", None))
        m[0, 0, 0] = True
        self.assertIsNone(m.aneis)


if __name__ == "__main__":
    unittest.main()
