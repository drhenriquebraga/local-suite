"""Arquivo do Estudo Anatômico: geometria, traço, camadas, recusas, publicação, malhas e índice da estação."""
import copy
import getpass
import gzip
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
import _cleanup

os.environ["RADAI_CALIB_DIR"] = _cleanup.temporaria("radai_estudo_calib_")
os.environ.pop("RADAI_RAIZES_NUVEM", None)
import nibabel as nib
import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

import engine
import radai_contour_edit as editor
import radai_estudo_formato as F
import radai_estudo_indice as indice

AXIAL, PRONA = (1, 0, 0, 0, 1, 0), (-1, 0, 0, 0, -1, 0)
SAGITAL, DE_PE = (0, 1, 0, 0, 0, -1), (-1, 0, 0, 0, 1, 0)
_g = np.deg2rad(20)
OBLIQUA = (np.cos(_g), np.sin(_g), 0, -np.sin(_g) * np.cos(_g), np.cos(_g) ** 2, np.sin(_g))
PACIENTE = dict(PatientName="Zuleica^Quintanilha", PatientID="PRONT778899", PatientBirthDate="19530717")
TC = "1.2.840.10008.5.1.4.1.1.2"


def ds_texto(v):
    return ["%.8g" % x for x in np.ravel(v)]


def gravar_dicom(ds, caminho):
    ds.file_meta = FileMetaDataset()
    ds.file_meta.MediaStorageSOPClassUID, ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPClassUID, ds.SOPInstanceUID
    ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds.save_as(str(caminho), enforce_file_format=True)


class Serie:
    """TC pequena, com linha e coluna de tamanho e passo diferentes, gravada na ordem inversa dos cortes."""

    def __init__(self, pasta=None, iop=AXIAL, n=12, linhas=40, colunas=52, passo=(1.5, 1.25), dz=3., posicao=None):
        self.pasta = str(pasta or _cleanup.temporaria("radai_estudo_"))
        self.iop, self.passo, self.dz, self.n = np.reshape(iop, (2, 3)).astype(float), passo, dz, n
        self.uid, self.estudo, self.quadro = generate_uid(), generate_uid(), generate_uid()
        self.normal = np.cross(*self.iop)
        self.sops, self.origem = [generate_uid() for _ in range(n)], np.array([-31.5, 22.25, 140.])
        self.posicao = posicao or (lambda k: self.origem + k * dz * self.normal)
        for k in range(n):
            ds = Dataset()
            ds.update(PACIENTE)
            ds.SOPClassUID, ds.SOPInstanceUID, ds.Modality = TC, self.sops[k], "CT"
            ds.StudyInstanceUID, ds.SeriesInstanceUID, ds.FrameOfReferenceUID = self.estudo, self.uid, self.quadro
            ds.InstanceNumber, ds.Rows, ds.Columns = n - k, linhas, colunas
            ds.PixelSpacing, ds.SliceThickness = ds_texto(passo), dz
            ds.ImageOrientationPatient, ds.ImagePositionPatient = ds_texto(self.iop), ds_texto(self.posicao(k))
            ds.SamplesPerPixel, ds.PhotometricInterpretation, ds.PixelRepresentation = 1, "MONOCHROME2", 1
            ds.BitsAllocated = ds.BitsStored = 16
            ds.HighBit, ds.RescaleSlope, ds.RescaleIntercept = 15, 1, 0
            ds.PixelData = np.full((linhas, colunas), k, "<i2").tobytes()
            gravar_dicom(ds, os.path.join(self.pasta, "%04d.dcm" % (n - k)))

    def mm(self, z, xy):
        """A conta do DICOM, corte a corte: posição do corte mais coluna e linha pelos passos."""
        xy = np.asarray(xy, float)
        return self.posicao(z) + xy[:, :1] * self.passo[1] * self.iop[0] + xy[:, 1:] * self.passo[0] * self.iop[1]

    def rt(self, rois, nome="rs.dcm"):
        """rois: [(nome, {corte: [anéis]}, campos)]. Sai numa pasta à parte, como no estudo de verdade."""
        ds = Dataset()
        ds.update(PACIENTE)
        ds.SpecificCharacterSet = "ISO_IR 192"
        ds.SOPClassUID, ds.SOPInstanceUID, ds.Modality = "1.2.840.10008.5.1.4.1.1.481.3", generate_uid(), "RTSTRUCT"
        ds.StudyInstanceUID, ds.SeriesInstanceUID = self.estudo, generate_uid()
        serie, estudo, quadro = Dataset(), Dataset(), Dataset()
        serie.SeriesInstanceUID = self.uid
        estudo.RTReferencedSeriesSequence, quadro.RTReferencedStudySequence = [serie], [estudo]
        quadro.FrameOfReferenceUID, ds.ReferencedFrameOfReferenceSequence = self.quadro, [quadro]
        ds.StructureSetROISequence, ds.ROIContourSequence, ds.RTROIObservationsSequence = [], [], []
        for i, (roi, cortes, *campos) in enumerate(rois, 1):
            campos = campos[0] if campos else {}
            s, c, o = Dataset(), Dataset(), Dataset()
            s.ROINumber, s.ROIName = i, roi
            s.ROIGenerationDescription = campos.get("descricao", "AI / contornos subpixel 1")
            s.ROIDescription = campos.get("descricao_roi", "")
            c.ReferencedROINumber, c.ROIDisplayColor, c.ContourSequence = i, list(campos.get("cor", (10, 20, 30))), []
            o.ObservationNumber = o.ReferencedROINumber = i
            o.RTROIInterpretedType, o.ROIObservationDescription = "ORGAN", campos.get("observacao", "")
            for z, aneis in cortes.items():
                for anel in aneis:
                    item, imagem = Dataset(), Dataset()
                    imagem.ReferencedSOPClassUID, imagem.ReferencedSOPInstanceUID = TC, self.sops[z]
                    item.ContourImageSequence, item.ContourGeometricType = [imagem], "CLOSED_PLANAR"
                    item.NumberOfContourPoints = len(anel)
                    item.ContourData = ["%.4f" % v for v in self.mm(z, anel).ravel()]
                    c.ContourSequence.append(item)
            ds.StructureSetROISequence.append(s)
            ds.ROIContourSequence.append(c)
            ds.RTROIObservationsSequence.append(o)
        if not hasattr(self, "saida"):
            self.saida = _cleanup.temporaria("radai_estudo_rs_")
        caminho = os.path.join(self.saida, nome)
        gravar_dicom(ds, caminho)
        return caminho

    def gravar(self, rois, modos=("anatomia",), chaves=None, **k):
        return F.gravar(self.pasta, self.uid, [dict(rt=self.rt(rois), chaves=chaves or {})], modos, **dict(dict(malhas=False), **k))

    def abrir(self):
        return F.abrir(self.pasta, self.uid)

    def base(self):
        return Path(F.base(self.pasta, self.uid))

    def conjuntos(self):
        return sorted(p.name for p in self.base().iterdir() if p.is_dir())


def caixa(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def bloco(z0, z1, *borda):
    return {z: [caixa(*borda)] for z in range(z0, z1)}


def tudo(estudo):
    """{nome: [(item, máscara cheia, anéis)]} do estudo inteiro."""
    fora = {}
    for n in range(1, estudo.camadas + 1):
        camada = estudo.ler(n)
        for e in camada.estruturas:
            fora.setdefault(e["nome"], []).append((e, np.asarray(camada.mascara(e)), camada.aneis(e)))
    return fora


def volume_da_malha(v, f, item):
    """mL dentro da superfície do item."""
    p = v[item["v0"]:item["v0"] + item["nv"]].astype(float) - item["centro"]
    a, b, c = (p[f[item["t0"]:item["t0"] + item["nt"], k]] for k in range(3))
    return np.einsum("ij,ij->", a, np.cross(b, c)) / 6000


def refazer(caminho, mudar):
    """Reescreve uma camada pelo nibabel, como faria outro programa."""
    with gzip.open(caminho) as f:
        img = nib.Nifti1Image.from_bytes(f.read())
    dados, texto = np.array(img.dataobj), json.loads(img.header.extensions[0].get_content().rstrip(b"\0")
                                                     if isinstance(img.header.extensions[0].get_content(), bytes)
                                                     else img.header.extensions[0].get_content())
    texto = mudar(texto, dados) or texto
    novo = nib.Nifti1Image(dados, None, img.header)
    novo.header.extensions[0] = nib.nifti1.Nifti1Extension("comment", json.dumps(texto).encode("ascii"))
    novo.header["vox_offset"] = 0
    with gzip.open(caminho, "wb") as f:
        f.write(novo.to_bytes())


class IdaEVolta(unittest.TestCase):
    def test_posicao_em_cada_orientacao(self):
        """Bloco sem simetria nenhuma: coluna trocada com linha, corte invertido ou LPS lido como RAS mudam o centro."""
        cortes = bloco(2, 5, 4.6, 9.7, 17.3, 15.2)
        for nome, iop in dict(axial=AXIAL, prona=PRONA, sagital=SAGITAL, de_pe=DE_PE, obliqua=OBLIQUA).items():
            with self.subTest(nome):
                s = Serie(iop=iop)
                s.gravar([("Bloco_ai", cortes)])
                (e, m, aneis), = tudo(s.abrir())["Bloco_ai"]
                z, y, x = np.nonzero(m)
                self.assertEqual(((z.min(), z.max()), (y.min(), y.max()), (x.min(), x.max())), ((2, 4), (10, 15), (5, 17)))
                for (k, q), (z0, (certo,)) in zip(aneis, cortes.items()):
                    self.assertEqual(k, z0)
                    np.testing.assert_allclose(F.em_mm(s.abrir().geo, k, q), s.mm(z0, certo), atol=.004)
                arquivo = next(s.base().glob("*/camada_01_de_01.nii.gz"))
                img = nib.load(str(arquivo).removeprefix("\\\\?\\"))
                self.assertEqual(img.shape, (52, 40, 12))
                fora = nib.affines.apply_affine(img.affine, np.argwhere(np.asarray(img.dataobj) == e["rotulo"])).mean(0)
                np.testing.assert_allclose(fora * [-1, -1, 1], s.mm(3, [(11, 12.5)])[0], atol=1e-3)
                np.testing.assert_allclose(img.get_sform(), img.get_qform(), atol=1e-4)
                self.assertEqual((int(img.header["sform_code"]), int(img.header["qform_code"]), int(img.header["intent_code"]),
                                  img.header.get_xyzt_units()[0]), (1, 1, 1002, "mm"))

    def test_textos_chave_e_nome_repetido(self):
        s = Serie()
        nomes = {"heart": "Coração à esquerda", "brain": "Igual"}
        rois = [("Coração à esquerda", bloco(1, 4, 5, 5, 15, 15), dict(cor=(1, 2, 255), descricao="TotalSegmentator / contornos subpixel 1",
                                                                       descricao_roi="São João", observacao="RadAI: revisar")),
                ("Igual", bloco(1, 4, 20, 5, 25, 15)), ("Igual", bloco(6, 8, 30, 20, 40, 30)), ("Sem_contorno", {})]
        r = F.gravar(s.pasta, s.uid, [dict(rt=s.rt(rois), chaves=nomes, origem={"heart": "total_v3"})], ["anatomia"], malhas=False,
                     regioes=["torax"], faltou=[dict(tarefa="lung_nodules", motivo="peso ausente")], versao="9.9")
        self.assertEqual((r["estruturas"], r["sem_contorno"], r["sem_chave"]), (3, ["Sem_contorno"], []))
        estudo = s.abrir()
        lidas = tudo(estudo)
        e = lidas["Coração à esquerda"][0][0]
        self.assertEqual({k: e[k] for k in ("chave", "cor", "origem", "descricao", "descricao_roi", "observacao", "tipo_rt", "achado")},
                         dict(chave="heart", cor=[1, 2, 255], origem="total_v3", descricao="TotalSegmentator / contornos subpixel 1",
                              descricao_roi="São João", observacao="RadAI: revisar", tipo_rt="ORGAN", achado=False))
        self.assertEqual(sorted(int(m.sum()) for _e, m, _a in lidas["Igual"]), [150, 200])
        self.assertEqual(sorted({int(np.nonzero(m)[0].min()) for _e, m, _a in lidas["Igual"]}), [1, 6])
        self.assertEqual((estudo.texto["regioes"], estudo.texto["programa"], estudo.texto["faltou"], estudo.texto["cortes"], estudo.texto["modalidade"]),
                         (["torax"], "9.9", [dict(tarefa="lung_nodules", motivo="peso ausente")], 12, "CT"))
        tabela = next(s.base().glob("*/camada_01*.txt")).read_text(encoding="utf-8")
        self.assertIn('"Coração à esquerda"', tabela)
        self.assertEqual(F.resumo(s.pasta, s.uid)["conjunto"], r["conjunto"])

    def test_furo_ilha_e_fenda(self):
        """Furo solto e furo ligado por fenda dão a mesma máscara e o mesmo volume; a ilha dentro do furo volta a somar."""
        fora, furo, ilha = caixa(4.5, 4.5, 34.5, 32.5), caixa(9.5, 9.5, 29.5, 27.5)[::-1], caixa(14.5, 13.5, 20.5, 19.5)
        s = Serie()
        solto = s.rt([("Anel_ai", {k: [fora, furo, ilha] for k in range(3, 6)})], "solto.dcm")
        ds = pydicom.dcmread(solto)
        self.assertEqual(engine._fundir_furos_por_fenda(ds), 3)
        ligado = os.path.join(s.saida, "ligado.dcm")
        ds.save_as(ligado)
        certo = np.zeros((12, 40, 52), bool)
        certo[3:6, 5:33, 5:35] = True
        certo[3:6, 10:28, 10:30] = False
        certo[3:6, 14:20, 15:21] = True
        for caminho, aneis in ((solto, 9), (ligado, 6)):
            with self.subTest(os.path.basename(caminho)):
                F.gravar(s.pasta, s.uid, [dict(rt=caminho, chaves={})], ["anatomia"], malhas=False)
                (e, m, lidos), = tudo(s.abrir())["Anel_ai"]
                np.testing.assert_array_equal(m, certo)
                self.assertEqual(len(lidos), aneis)
                self.assertAlmostEqual(e["volume_ml"], 3 * (30 * 28 - 20 * 18 + 6 * 6) * 1.5 * 1.25 * 3 / 1000, places=3)

    def test_volume_com_furo_que_encosta_na_borda(self):
        """O arredondamento do DICOM pode deixar o vértice do furo um pouco para fora da borda em que ele encosta."""
        fora = np.array(caixa(4.5, 4.5, 34.5, 32.5), float)
        for nome, furo in dict(esquerda=caixa(4.4999, 9.5, 14.5, 19.5), direita=caixa(24.5, 9.5, 34.5001, 19.5),
                               cima=caixa(9.5, 4.4999, 19.5, 14.5), canto=caixa(24.5, 22.5, 34.5001, 32.5001)).items():
            for anel in (furo, furo[::-1]):
                with self.subTest(nome):
                    self.assertAlmostEqual(F._ml([(0, fora), (0, np.array(anel, float))], (1, 1, 1)) * 1000, 30 * 28 - 100, delta=.1)
        lado = [(0, fora), (0, np.array(caixa(34.5, 9.5, 44.5, 19.5), float))]
        self.assertAlmostEqual(F._ml(lado, (1, 1, 1)) * 1000, 30 * 28 + 100, places=3)
        self.assertEqual(F._ml([(0, fora), (0, fora.copy())], (1, 1, 1)), 0)

    def test_campos_da_camada_e_tabela_do_itk_snap(self):
        s = Serie(n=6)
        a = s.rt([('No "A"  1', bloco(1, 3, 2, 2, 9, 9), dict(cor=(1, 2, 255))), ("Heart_ai ", bloco(1, 3, 12, 2, 20, 9))])
        r = F.gravar(s.pasta, s.uid, [dict(rt=a, chaves={"lung_nodules": 'No "A"  1', "heart": "Heart_ai "})], ["anatomia", "vascular"],
                     regioes=["torax"], tps="MONACO", malhas=False)
        self.assertEqual(r["sem_chave"], [])
        estudo = s.abrir()
        self.assertEqual({e["chave"]: (e["achado"], e["alterada"]) for e in estudo.estruturas}, dict(lung_nodules=(True, None), heart=(False, None)))
        self.assertEqual({k: estudo.texto[k] for k in ("aviso", "tps", "modos", "regioes", "serie", "estudo", "quadro")},
                         dict(aviso="Rascunho sujeito a revisão médica.", tps="MONACO", modos=["anatomia", "vascular"], regioes=["torax"],
                              serie=s.uid, estudo=s.estudo, quadro=s.quadro))
        self.assertEqual(nib.load(os.path.join(estudo.pasta, "camada_01_de_01.nii.gz").removeprefix("\\\\?\\")).header["descrip"].item(),
                         b"Local Suite - RASCUNHO, revisao medica")
        linhas = next(s.base().glob("*/camada_01*.txt")).read_text(encoding="utf-8").splitlines()
        rotulo = next(e["rotulo"] for e in estudo.estruturas if e["achado"])
        self.assertIn('%d 1 2 255 1 1 1 "No A 1"' % rotulo, linhas)
        self.assertTrue(all(linha.count('"') == 2 for linha in linhas))
        with self.assertRaisesRegex(ValueError, "Modo de estudo"):
            F.gravar(s.pasta, s.uid, [dict(rt=a, chaves={})], ["outro"])

    def test_aneis_que_o_rtstruct_traz_de_outro_jeito(self):
        s = Serie(n=8)
        rois = [("A_ai", {**bloco(1, 6, 2, 2, 20, 20), 3: [caixa(2, 2, 20, 20), caixa(5, 5, 9, 9)]})]

        def com(mudar):
            caminho = s.rt(rois)
            ds = pydicom.dcmread(caminho)
            mudar(ds.ROIContourSequence[0].ContourSequence)
            ds.save_as(caminho)
            avisos = []
            r = F.gravar(s.pasta, s.uid, [dict(rt=caminho, chaves={})], ["anatomia"], malhas=False, log=avisos.append)
            (_e, m, aneis), = tudo(s.abrir())["A_ai"]
            return r["aneis_ignorados"], len(aneis), int(m.sum()), sum("ignorados" in a for a in avisos), [z for z, _q in aneis]
        certo = ({}, 6, 5 * 18 * 18 - 16, 0, [1, 2, 3, 3, 4, 5])
        self.assertEqual(com(lambda c: None), certo)

        def sem_referencia(c):
            for item in c:
                del item.ContourImageSequence

        def tipo(nome):
            def mudar(c):
                c[0].ContourGeometricType = nome
            return mudar

        def cortado(c):
            c[0].ContourData = list(c[0].ContourData)[:-1]
        for mudar in (sem_referencia, tipo("CLOSEDPLANAR_XOR"), tipo("closed_planar")):
            self.assertEqual(com(mudar), certo)
        for mudar in (tipo("OPEN_PLANAR"), tipo(""), cortado):
            self.assertEqual(com(mudar), ({"A_ai": 1}, 5, 4 * 18 * 18 - 16, 1, [2, 3, 3, 4, 5]), "anel que some sem aviso")

        def mexer(indice, valor):
            def mudar(c):
                dados = list(c[0].ContourData)
                dados[indice::3] = [float(v) + valor for v in dados[indice::3]]
                c[0].ContourData = dados
            return mudar
        for ruim in (mexer(2, 1.), mexer(2, 3.), mexer(0, 1e9)):
            with self.assertRaisesRegex(ValueError, "fora dos cortes"):
                com(ruim)

    def test_estrutura_sem_voxel_vive_no_traco(self):
        s = Serie()
        s.gravar([("Haste_ai", {4: [caixa(10.2, 10.2, 10.8, 10.8)]}), ("Outra_ai", bloco(1, 3, 1, 1, 9, 9))])
        (e, m, aneis), = tudo(s.abrir())["Haste_ai"]
        self.assertEqual((e["voxels"], e["alterada"], bool(m.any()), e["caixa"]), (0, False, False, None))
        self.assertGreater(e["volume_ml"], 0)
        np.testing.assert_allclose(aneis[0][1], caixa(10.2, 10.2, 10.8, 10.8), atol=.004)

    def test_traco_que_termina_em_zero_volta_inteiro(self):
        s = Serie()
        s.gravar([("Reta_ai", bloco(1, 2, 3, 3, 9, 9))])
        estudo = s.abrir()
        camada = estudo.ler(1)
        traco = camada.traco(camada.estruturas[0])
        self.assertEqual(traco[-1], 0)
        caminho = os.path.join(estudo.pasta, "camada_01_de_01.nii.gz").removeprefix("\\\\?\\")
        self.assertEqual(nib.load(caminho).header.extensions[1].get_content(), traco + b"\1")

    def test_bytes_do_traco(self):
        """O que já foi gravado precisa continuar abrindo: passo de 0,005 mm, diferença, zigue-zague e bytes por ordem."""
        b = F.empacotar([(7, np.array([(1, 2), (3, 2), (3, 1)]))], (3., .5, 1.))
        numeros = np.array([400, 400, 800, 0, 0, 199], "<u4").view(np.uint8).reshape(-1, 4).T.tobytes()
        self.assertEqual(b, struct.pack("<3i", 1, 7, 3) + numeros)
        (z, q), = F.desempacotar(b, (3., .5, 1.))
        np.testing.assert_allclose((z, *q.ravel()), (7, 1, 2, 3, 2, 3, 1))

    def test_traco_qualquer(self):
        acaso = np.random.default_rng(3)
        esp = (3., .9, .7)
        aneis = [(int(z), acaso.uniform(-2, 520, (int(n), 2))) for z, n in zip(acaso.integers(0, 500, 40), acaso.integers(3, 90, 40))]
        voltou = F.desempacotar(F.empacotar(aneis, esp), esp)
        for (z, p), (k, q) in zip(aneis, voltou, strict=True):
            self.assertEqual((z, len(p)), (k, len(q)))
            self.assertLessEqual(np.abs((p - q) * [.7, .9]).max(), F.PASSO_MM / 2 + 1e-9)
        with self.assertRaises(ValueError):
            F.desempacotar(F.empacotar(aneis, esp)[:-1], esp)


class Camadas(unittest.TestCase):
    def test_o_que_se_cruza_nunca_divide_a_camada(self):
        acaso = np.random.default_rng(5)
        cruza = acaso.random((90, 90)) < .12
        cruza |= cruza.T
        np.fill_diagonal(cruza, False)
        camada = np.array(F._camadas(cruza, [1] * 90, [7, 3, 50]))
        self.assertFalse((cruza & (camada[:, None] == camada[None])).any())
        self.assertEqual(camada[7], 0)

    def test_encostam_cruzam_e_principais_na_primeira(self):
        s = Serie()
        s.gravar([("Uniao_ai", bloco(1, 9, 2, 2, 40, 30)), ("Um_voxel_ai", bloco(8, 10, 40, 30, 45, 34)),
                  ("Encosta_ai", bloco(1, 9, 41, 2, 50, 29)), ("Heart_ai", bloco(2, 6, 10, 10, 20, 20)),
                  ("Camara_ai", bloco(3, 5, 12, 12, 16, 16))], chaves={"heart": "Heart_ai"})
        estudo = s.abrir()
        onde = {e["nome"]: e["camada"] for e in estudo.estruturas}
        self.assertEqual(onde["Heart_ai"], 1)
        for a, b in (("Uniao_ai", "Um_voxel_ai"), ("Uniao_ai", "Heart_ai"), ("Heart_ai", "Camara_ai"), ("Uniao_ai", "Camara_ai")):
            self.assertNotEqual(onde[a], onde[b], (a, b))
        self.assertEqual(estudo.camadas, 3)
        for nome, voxels in (("Uniao_ai", 8 * 28 * 38), ("Um_voxel_ai", 2 * 4 * 5), ("Encosta_ai", 8 * 27 * 9)):
            self.assertEqual(int(tudo(estudo)[nome][0][1].sum()), voxels)

    def test_mais_de_255_estruturas(self):
        s = Serie(n=6, linhas=40, colunas=60)
        rois = [("E%03d_ai" % i, {i // 100: [caixa(1.6 + i % 25 * 2, 1.6 + i // 25 % 4 * 2, 2.4 + i % 25 * 2, 2.4 + i // 25 % 4 * 2)]}) for i in range(300)]
        self.assertEqual(s.gravar(rois)["camadas"], 2)
        lidas = tudo(s.abrir())
        self.assertEqual(len(lidas), 300)
        for i in (0, 99, 254, 255, 299):
            z, y, x = np.argwhere(lidas["E%03d_ai" % i][0][1])[0]
            self.assertEqual((z, y, x), (i // 100, 2 + i // 25 % 4 * 2, 2 + i % 25 * 2))

    def test_dois_rtstruct_viram_um_estudo(self):
        s = Serie()
        a = s.rt([("Brain_ai", bloco(1, 9, 2, 2, 40, 30))], "a.dcm")
        b = s.rt([("Meu talamo", bloco(3, 5, 12, 12, 16, 16))], "b.dcm")
        F.gravar(s.pasta, s.uid, [dict(rt=a, chaves={"brain": "Brain_ai"}), dict(rt=b, chaves={"left_thalamus": "Meu talamo"})],
                 ["anatomia", "neuro"], malhas=False)
        onde = {e["chave"]: (e["nome"], e["camada"]) for e in s.abrir().estruturas}
        self.assertEqual(onde, {"brain": ("Brain_ai", 1), "left_thalamus": ("Meu talamo", 2)})

    def test_rtstruct_de_outra_serie(self):
        s, outra = Serie(n=3), Serie(n=3)
        with self.assertRaisesRegex(ValueError, "não é desta série"):
            F.gravar(s.pasta, s.uid, [dict(rt=outra.rt([("A_ai", bloco(0, 2, 2, 2, 9, 9))]), chaves={})], ["anatomia"])
        self.assertEqual(s.conjuntos(), [])


class Recusas(unittest.TestCase):
    def test_serie_que_o_editor_nao_abre_e_recusada_so_pelo_cabecalho(self):
        origem, normal = np.array([-31.5, 22.25, 140.]), np.array([0, 0, 1.])
        casos = dict(irregular=lambda k: origem + (3 * k + (k == 5)) * normal, faltando=lambda k: origem + 3 * (k + (k > 5)) * normal,
                     inclinada=lambda k: origem + 3 * k * normal + [0, .2 * k, 0])
        for nome, posicao in casos.items():
            with self.subTest(nome):
                s = Serie(posicao=posicao)
                arquivos = sorted(map(str, Path(s.pasta).glob("*.dcm")))
                erros = []
                for ler in (editor.load_geometry, editor.header_geometry):
                    with self.assertRaises(editor.EditError) as c, mock.patch.object(
                            pydicom.dataset.Dataset, "pixel_array", property(lambda _d: self.fail("leu a imagem"))):
                        ler(arquivos, s.uid)
                    erros.append((c.exception.code, str(c.exception), c.exception.status))
                self.assertEqual(erros[0], erros[1])
                with self.assertRaises(editor.EditError):
                    s.gravar([("A_ai", bloco(1, 3, 2, 2, 9, 9))])
                self.assertFalse(os.path.exists(os.path.join(s.pasta, "_RadAI")))

    def test_o_volume_continua_igual(self):
        s = Serie(iop=PRONA)
        geo = editor.load_geometry(sorted(map(str, Path(s.pasta).glob("*.dcm"))), s.uid)
        self.assertEqual(list(geo), "volume headers files spacing origin direction frame study patient uid mono1".split())
        self.assertEqual((geo["volume"].dtype, geo["volume"].shape, geo["spacing"]), (np.int16, (12, 40, 52), (3., 1.5, 1.25)))
        np.testing.assert_array_equal(geo["volume"][:, 0, 0], np.arange(12))

    def test_volume_que_deixa_de_caber_em_inteiro(self):
        """O corte com fração troca o tipo do volume no meio da leitura; os que já foram lidos ficam."""
        s = Serie(n=6)
        arquivos = sorted(map(str, Path(s.pasta).glob("*.dcm")))
        for a in arquivos:
            ds = pydicom.dcmread(a)
            ds.PhotometricInterpretation = "MONOCHROME1"
            if ds.SOPInstanceUID == s.sops[3]:
                ds.RescaleIntercept = .5
            ds.save_as(a)
        geo = editor.load_geometry(arquivos, s.uid)
        np.testing.assert_array_equal(geo["volume"][:, 5, 5], [0, 1, 2, 3.5, 4, 5])
        self.assertTrue(geo["mono1"])

    @classmethod
    def setUpClass(cls):
        cls.pronta = Serie()
        cls.pronta.gravar([("A_ai", bloco(1, 6, 2, 2, 20, 20)), ("B_ai", bloco(2, 4, 5, 5, 9, 9))])

    def com_estudo(self):
        s = copy.copy(self.pronta)
        s.pasta = _cleanup.temporaria("radai_estudo_")
        shutil.copytree(self.pronta.pasta, s.pasta, dirs_exist_ok=True)
        self.assertEqual(F.conferir(s.pasta, s.uid, fundo=True), "")
        return s, s.base() / s.conjuntos()[0]

    def test_cada_motivo(self):
        def camada(p, n=1):
            return str(p / ("camada_%02d_de_02.nii.gz" % n))

        def cortar(s, p):
            b = Path(camada(p)).read_bytes()
            Path(camada(p)).write_bytes(b[:len(b) // 2])

        def misturar(s, p):
            guardado = Path(camada(p, 2)).read_bytes()
            s.gravar([("A_ai", bloco(1, 6, 2, 2, 20, 20)), ("B_ai", bloco(2, 4, 5, 5, 9, 9))])
            Path(camada(s.base() / s.conjuntos()[0], 2)).write_bytes(guardado)

        def outro_corte(s, _p):
            arquivo = sorted(Path(s.pasta).glob("*.dcm"))[4]
            ds = pydicom.dcmread(arquivo)
            ds.SOPInstanceUID = ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()
            ds.save_as(arquivo)

        def cabecalhos(mudar):
            def estragar(s, _p):
                for a in Path(s.pasta).glob("*.dcm"):
                    ds = pydicom.dcmread(a)
                    mudar(s, ds)
                    ds.save_as(a)
            return estragar

        def cortes_trocados(s, ds):
            novo = dict(zip(s.sops[2:4], s.sops[3:1:-1])).get(ds.SOPInstanceUID)
            if novo:
                ds.SOPInstanceUID = ds.file_meta.MediaStorageSOPInstanceUID = novo

        def origem(s, ds):
            ds.ImagePositionPatient = ds_texto(np.array(ds.ImagePositionPatient, float) + [5, 0, 0])

        def passo(s, ds):
            ds.PixelSpacing = [1.5, 1.254]

        def outra_forma(s, p):
            with gzip.open(camada(p)) as f:
                img = nib.Nifti1Image.from_bytes(f.read())
            novo = nib.Nifti1Image(np.array(img.dataobj)[:-1], None, img.header)
            novo.header["vox_offset"] = 0
            with gzip.open(camada(p), "wb") as f:
                f.write(novo.to_bytes())

        def outra_matriz(s, p):
            with gzip.open(camada(p)) as f:
                b = bytearray(f.read())
            b[280:284] = struct.pack("<f", struct.unpack("<f", b[280:284])[0] * 1.01)
            with gzip.open(camada(p), "wb") as f:
                f.write(b)

        def item(**k):
            return lambda s, p: refazer(camada(p), lambda t, d: dict(t, estruturas=[dict(t["estruturas"][0], **k)]))

        def sem(campo):
            def tirar(t, _d):
                del t["estruturas"][0][campo]
            return lambda s, p: refazer(camada(p), tirar)

        def repetido(s, p):
            refazer(camada(p), lambda t, d: dict(t, estruturas=t["estruturas"] * 2))

        def aninhado(s, p):
            with gzip.open(camada(p)) as f:
                b = f.read()
            tamanho = struct.unpack("<i", b[352:356])[0] - 8
            with gzip.open(camada(p), "wb") as f:
                f.write(b[:360] + b"[" * tamanho + b[360 + tamanho:])

        def sem_um_corte(s, _p):
            sorted(Path(s.pasta).glob("*.dcm"))[4].unlink()

        def sem_imagens(s, _p):
            for a in Path(s.pasta).glob("*.dcm"):
                a.unlink()

        def atual(s, **k):
            (s.base() / "atual.json").write_text(json.dumps(dict(json.loads((s.base() / "atual.json").read_text()), **k)))

        def traco_fora(_s, p):
            refazer(camada(p), lambda t, d: dict(t, estruturas=[dict(t["estruturas"][0], traco=[0, 10 ** 9])]))

        casos = {
            "SEM_ESTUDO": [lambda s, p: (s.base() / "atual.json").unlink()],
            "SEM_IMAGENS": [sem_imagens],
            "IMAGENS_MUDARAM": [outro_corte, sem_um_corte, lambda s, p: refazer(camada(p, 2), lambda t, d: dict(t, serie="1.2.3")),
                                cabecalhos(cortes_trocados), cabecalhos(origem), cabecalhos(passo), outra_forma, outra_matriz,
                                lambda s, p: refazer(camada(p), lambda t, d: dict(t, posicoes_mm=[v + .5 for v in t["posicoes_mm"]]))],
            "VERSAO_NOVA": [lambda s, p: refazer(camada(p), lambda t, d: dict(t, formato=2)), lambda s, p: atual(s, formato=2)],
            "INCOMPLETO": [cortar, misturar, lambda s, p: Path(camada(p, 2)).unlink(), lambda s, p: atual(s, camadas=1),
                           lambda s, p: (s.base() / "atual.json").write_text("{"), lambda s, p: Path(camada(p)).write_bytes(b"x"),
                           lambda s, p: refazer(camada(p), lambda t, d: dict(t, conjunto="20200101-000000-abcd")), traco_fora,
                           item(traco=[1, 4]), item(traco=[0, 0]), item(traco=[0., 4]), item(volume_ml="1"), item(volume_ml=float("nan")), item(cor=[1, 2]),
                           sem("nome"), sem("chave"), repetido, aninhado, lambda s, p: atual(s, camadas=2.),
                           lambda s, p: (s.base() / "atual.json").write_text("[" * 60000),
                           lambda s, p: refazer(camada(p), lambda t, d: dict(t, posicoes_mm=[[1, 2]] + t["posicoes_mm"][1:]))],
        }
        so_ao_ler = [cortar, traco_fora, *casos["INCOMPLETO"][8:10]]
        for codigo, estragos in casos.items():
            for i, estragar in enumerate(estragos):
                with self.subTest(codigo, n=i):
                    s, p = self.com_estudo()
                    estragar(s, p)
                    self.assertEqual(F.conferir(s.pasta, s.uid, fundo=True), codigo)
                    if estragar not in so_ao_ler:
                        self.assertEqual(F.conferir(s.pasta, s.uid), codigo, "a recusa não pode esperar pelos voxels")

    def test_ultimo_byte_corrompido_e_percebido_ao_abrir_a_camada(self):
        s, p = self.com_estudo()
        arquivo = p / "camada_02_de_02.nii.gz"
        b = bytearray(arquivo.read_bytes())
        b[-6] ^= 1
        arquivo.write_bytes(b)
        self.assertEqual(F.conferir(s.pasta, s.uid, fundo=True), "INCOMPLETO")

    def test_mascara_mudada_em_outro_programa(self):
        s, p = self.com_estudo()

        def apagar_um(_t, dados):
            dados[tuple(np.argwhere(dados == 1)[0])] = 0
        refazer(str(p / "camada_01_de_02.nii.gz"), apagar_um)
        marcas = {n: e["alterada"] for n, ((e, _m, _a),) in tudo(s.abrir()).items()}
        self.assertEqual(sorted(marcas.values()), [False, True])

    def test_mascara_deslocada_ou_cortada_e_medida_de_novo(self):
        for nome, mudar, voxels in (("deslocada", lambda d: np.roll(d, 8, 0), 5 * 18 * 18), ("cortada", lambda d: d * (np.arange(52) < 10)[:, None, None], 5 * 18 * 8),
                                    ("apagada", np.zeros_like, 0)):
            with self.subTest(nome):
                s = Serie()
                s.gravar([("A_ai", bloco(1, 6, 1.6, 1.6, 19.6, 19.6))])

                def mexer(_t, dados):
                    dados[:] = mudar(dados)
                refazer(str(s.base() / s.conjuntos()[0] / "camada_01_de_01.nii.gz"), mexer)
                estudo = s.abrir()
                self.assertIsNone(estudo.estruturas[0]["alterada"])
                lida = estudo.ler(1).estruturas[0]
                for e in (lida, estudo.estruturas[0]):
                    self.assertEqual((e["alterada"], e["voxels"]), (True, voxels))
                    self.assertAlmostEqual(e["volume_ml"], voxels * 1.5 * 1.25 * 3 / 1000, places=4)

    def test_rotulo_pintado_fora_da_tabela(self):
        s, p = self.com_estudo()
        self.assertEqual(s.abrir().ler(1).sem_nome, [])

        def pintar(_t, dados):
            dados[45:48, 30, 1] = 77
        refazer(str(p / "camada_01_de_02.nii.gz"), pintar)
        camada = s.abrir().ler(1)
        self.assertEqual((camada.sem_nome, [e["alterada"] for e in camada.estruturas]), ([77], [False]))

    def test_camada_salva_pela_itk(self):
        """A ITK joga fora as extensões; a tabela e o traço voltam da cópia, e só a máscara mexida fica marcada."""
        import SimpleITK as sitk
        for iop in (AXIAL, SAGITAL, OBLIQUA):
            s = Serie(iop=iop)
            s.gravar([("A_ai", bloco(1, 6, 1.6, 1.6, 19.6, 19.6)), ("C_ai", bloco(1, 6, 25, 2, 40, 20)), ("B_ai", bloco(2, 4, 5, 5, 9, 9))])
            pasta = s.abrir().pasta.removeprefix("\\\\?\\")
            certo = {n: (len(v[0][2]), int(v[0][1].sum())) for n, v in tudo(s.abrir()).items()}
            for tipo in (sitk.sitkUInt8, sitk.sitkInt16, sitk.sitkFloat32):
                for a in Path(pasta).glob("*de_02.nii.gz"):
                    sitk.WriteImage(sitk.Cast(sitk.ReadImage(str(a)), tipo), str(a))
                with self.subTest(iop=iop, tipo=tipo):
                    self.assertEqual(F.conferir(s.pasta, s.uid, fundo=True), "")
                    self.assertEqual({n: (len(v[0][2]), int(v[0][1].sum())) for n, v in tudo(s.abrir()).items()}, certo)
                    self.assertFalse(any(v[0][0]["alterada"] for v in tudo(s.abrir()).values()))
        a = os.path.join(pasta, "camada_01_de_02.nii.gz")
        rotulo = next(e["rotulo"] for e in s.abrir().estruturas if e["nome"] == "A_ai")
        img = sitk.ReadImage(a)
        dados = sitk.GetArrayFromImage(img)
        dados[(dados == rotulo) & (np.arange(52) >= 10)] = 0

        def salvar(d, mudar=lambda _i: None):
            nova = sitk.GetImageFromArray(d)
            nova.CopyInformation(img)
            mudar(nova)
            sitk.WriteImage(nova, a)
            return F.conferir(s.pasta, s.uid, fundo=True)
        self.assertEqual(salvar(dados), "")
        lidas = tudo(s.abrir())
        self.assertEqual({n: v[0][0]["alterada"] for n, v in lidas.items()}, dict(A_ai=True, B_ai=False, C_ai=False))
        self.assertEqual(lidas["A_ai"][0][0]["voxels"], 5 * 18 * 8)
        self.assertEqual(salvar(dados.astype(np.int16) + 300), "INCOMPLETO")
        self.assertEqual(salvar(dados + .5), "INCOMPLETO")
        self.assertEqual(salvar(dados, lambda i: i.SetOrigin((0, 0, 0))), "INCOMPLETO")
        self.assertEqual(salvar(dados, lambda i: None), "")
        os.remove(os.path.join(pasta, "camada_01_de_02.tabela.gz"))
        self.assertEqual(F.conferir(s.pasta, s.uid), "INCOMPLETO")

    def test_limites_de_leitura(self):
        s, _p = self.com_estudo()
        with mock.patch.object(F, "MAX_TRACO", -F.MAX_JSON):
            self.assertEqual(F.conferir(s.pasta, s.uid), "INCOMPLETO")
        with mock.patch.object(F, "MAX_JSON", 100):
            self.assertEqual(F.conferir(s.pasta, s.uid), "INCOMPLETO")

    def test_destino_que_sincroniza_ou_do_programa(self):
        s = Serie()
        rois = [("A_ai", bloco(1, 6, 2, 2, 20, 20))]
        for ambiente in ("RADAI_RAIZES_NUVEM", "RADAI_ARVORE_SINCRONIZADA"):
            with self.subTest(ambiente), mock.patch.dict(os.environ, {ambiente: s.pasta}), self.assertRaises(F.Recusa) as c:
                s.gravar(rois)
            self.assertEqual(c.exception.codigo, "NUVEM" if "NUVEM" in ambiente else "DESTINO")
        with self.assertRaises(F.Recusa) as c:
            F.gravar(str(AQUI / "nao_existe"), s.uid, [], ["anatomia"])
        self.assertEqual(c.exception.codigo, "DESTINO")
        self.assertFalse(os.path.exists(os.path.join(s.pasta, "_RadAI")))

    @unittest.skipUnless(os.name == "nt", "caminhos do Windows")
    def test_destino_proibido_por_outro_caminho(self):
        proibida = _cleanup.temporaria("radai_estudo_proibida_")
        serie = os.path.join(proibida, "serie")
        os.mkdir(serie)
        atalho = os.path.join(_cleanup.temporaria("radai_estudo_atalho_"), "junção")
        subprocess.run(["cmd", "/c", "mklink", "/J", atalho, proibida], check=True, capture_output=True)
        self.addCleanup(os.rmdir, atalho)
        jeitos = dict(prefixo="\\\\?\\" + serie, maiusculas=serie.upper(), juncao=os.path.join(atalho, "serie"),
                      juncao_com_prefixo="\\\\?\\" + os.path.join(atalho, "serie"), barra=serie.replace("\\", "/"))
        programa = str(AQUI.parent / "app" / "nao_existe")
        casos = [("NUVEM", dict(RADAI_RAIZES_NUVEM=proibida), jeitos), ("DESTINO", dict(RADAI_ARVORE_SINCRONIZADA=proibida), jeitos),
                 ("DESTINO", dict(RADAI_ARVORE_SINCRONIZADA=atalho), dict(real=serie)),
                 ("DESTINO", {}, dict(programa="\\\\?\\" + programa, programa_maiusculas=programa.upper()))]
        for codigo, ambiente, caminhos in casos:
            with mock.patch.dict(os.environ, ambiente):
                for nome, caminho in caminhos.items():
                    with self.subTest(codigo, jeito=nome), self.assertRaises(F.Recusa) as c:
                        F._recusar_destino(caminho)
                    self.assertEqual(c.exception.codigo, codigo)
        for caminho in jeitos.values():
            F._recusar_destino(caminho)

    def test_nenhum_dado_do_paciente(self):
        s = Serie()
        s.gravar([("A_ai", bloco(1, 6, 2, 2, 20, 20))], malhas=True)
        achou = 0
        for raiz, _d, arquivos in os.walk(os.path.join(s.pasta, "_RadAI")):
            for a in arquivos:
                b = Path(raiz, a).read_bytes()
                b += gzip.decompress(b) if a.endswith(".gz") else b""
                achou += 1
                for proibido in ("Zuleica", "Quintanilha", "PRONT778899", "19530717", "1953-07-17", getpass.getuser(), os.path.basename(s.pasta)):
                    self.assertNotIn(proibido.lower().encode(), a.lower().encode() + b.lower())
        self.assertGreaterEqual(achou, 4)


class Queda(BaseException):
    """Desligamento no meio: ninguém trata."""


class Publicacao(unittest.TestCase):
    ROIS = [("A_ai", bloco(1, 6, 2, 2, 20, 20)), ("B_ai", bloco(2, 4, 5, 5, 9, 9))]

    def test_queda_em_cada_ponto(self):
        """Sem limpeza nenhuma depois da queda, o estudo que abre é inteiro: o velho antes da troca, o novo depois."""
        def cair(*_a, **_k):
            raise Queda()

        real = F._escrever
        pontos = {
            "leitura do RTSTRUCT": (F, "_estruturas", cair, "velho"), "meio das camadas": (F, "_gravar_camada", None, "velho"),
            "releitura": (F, "_abrir_conjunto", cair, "velho"), "antes de renomear": (os, "rename", cair, "velho"),
            "antes do ponteiro": (F, "_escrever", lambda c, *p: cair() if "atual.json" in c else real(c, *p), "velho"),
            "na troca": (os, "replace", cair, "velho"), "depois da troca": (os, "listdir", None, "novo"),
        }
        for nome, (onde, alvo, efeito, fica) in pontos.items():
            with self.subTest(nome):
                s = Serie(n=8)
                velho = s.gravar(self.ROIS)["conjunto"]
                original, vezes = getattr(onde, alvo), []

                def na_segunda(*a, **k):
                    vezes.append(1)
                    if len(vezes) == 2:
                        raise Queda()
                    return original(*a, **k)
                with mock.patch.object(F, "_apagar"), mock.patch.object(onde, alvo, efeito or na_segunda), self.assertRaises(Queda):
                    s.gravar(self.ROIS)
                self.assertEqual(F.conferir(s.pasta, s.uid, fundo=True), "")
                agora = s.abrir().conjunto
                (self.assertEqual if fica == "velho" else self.assertNotEqual)(agora, velho)
                final = s.gravar(self.ROIS)["conjunto"]
                self.assertEqual([c for c in s.conjuntos() if not c.endswith(".parcial")], [final])

    def test_tudo_no_disco_antes_do_ponteiro(self):
        s, prontos, real = Serie(n=8), [], os.fsync

        def contar(fd):
            real(fd)
            prontos.append(os.fstat(fd).st_ino)

        def renomear(de, para, _real=os.rename):
            faltam = [a for a in os.listdir(de) if os.stat(os.path.join(de, a)).st_ino not in prontos]
            self.assertEqual((faltam, len(os.listdir(de))), ([], 6))
            _real(de, para)

        def trocar(de, para, _real=os.replace):
            self.assertIn(os.stat(de).st_ino, prontos)
            _real(de, para)
        with mock.patch.object(os, "fsync", contar), mock.patch.object(os, "rename", renomear), mock.patch.object(os, "replace", trocar):
            s.gravar(self.ROIS)
        self.assertEqual(F.conferir(s.pasta, s.uid), "")

    def test_camada_que_nao_volta_igual_nao_publica(self):
        s = Serie(n=8)
        velho, real = s.gravar(self.ROIS)["conjunto"], F._gravar_camada

        def torta(caminho, texto, tracos, volume, geo):
            volume[3, 12, 12] = 0
            real(caminho, texto, tracos, volume, geo)
        with mock.patch.object(F, "_gravar_camada", torta), self.assertRaises(F.Recusa):
            s.gravar(self.ROIS)
        self.assertEqual((s.conjuntos(), F.conferir(s.pasta, s.uid, fundo=True)), ([velho], ""))

    def test_windows_nega_por_um_instante_e_de_vez(self):
        s, real = Serie(n=8), os.replace
        velho, vezes = s.gravar(self.ROIS)["conjunto"], []

        def negar(de, para):
            vezes.append(1)
            if len(vezes) < 3:
                raise PermissionError()
            real(de, para)
        with mock.patch.object(os, "replace", negar):
            novo = s.gravar(self.ROIS)["conjunto"]
        self.assertEqual((s.conjuntos(), s.abrir().conjunto), ([novo], novo))
        self.assertNotEqual(novo, velho)
        with mock.patch.object(os, "replace", side_effect=PermissionError()), mock.patch.object(F.time, "sleep"), self.assertRaises(PermissionError):
            s.gravar(self.ROIS)
        self.assertEqual((s.conjuntos(), F.conferir(s.pasta, s.uid, fundo=True)), ([novo], ""), "o conjunto que não foi publicado fica no disco")

    def test_erro_e_cancelamento_nao_deixam_resto(self):
        s = Serie(n=8)
        velho = s.gravar(self.ROIS)["conjunto"]
        for parar_em in (1, 3, 5, 7):
            chamadas = []

            def conferir():
                chamadas.append(1)
                if len(chamadas) == parar_em:
                    raise InterruptedError("cancelado")
            with self.subTest(parar_em), self.assertRaises(InterruptedError):
                s.gravar(self.ROIS, conferir=conferir)
            self.assertEqual(s.conjuntos(), [velho])

    def test_parcial_velho_sai_e_o_novo_fica(self):
        s = Serie(n=8)
        s.gravar(self.ROIS)
        for nome, idade in (("20200101-000000-aaaa.parcial", F.PARCIAL_VELHO_S + 60), ("20200101-000000-bbbb.parcial", 60)):
            p = s.base() / nome
            p.mkdir()
            os.utime(p, (os.path.getmtime(p) - idade,) * 2)
        novo = s.gravar(self.ROIS)["conjunto"]
        self.assertEqual(s.conjuntos(), ["20200101-000000-bbbb.parcial", novo])

    def test_dois_publicam_juntos(self):
        """Quem termina no meio da publicação do outro espera; o ponteiro nunca aponta para pasta apagada."""
        s = Serie(n=8)
        s.gravar(self.ROIS)
        nomes = ["20990101-000000-000%d" % i for i in range(2)]
        for nome in nomes:
            pasta = s.base() / (nome + ".parcial")
            shutil.copytree(s.base() / s.abrir().conjunto, pasta)
            for n in (1, 2):
                refazer(str(pasta / ("camada_%02d_de_02.nii.gz" % n)), lambda t, d: dict(t, conjunto=nome))
        no_meio, real, erros = threading.Event(), F._escrever, []

        def devagar(caminho, *partes):
            if not no_meio.is_set():
                no_meio.set()
                threading.Event().wait(1.5)
            real(caminho, *partes)

        def publicar(nome):
            try:
                F._publicar(str(s.base()), nome, 2)
            except Exception as erro:
                erros.append(erro)
        with mock.patch.object(F, "_escrever", devagar):
            primeiro = threading.Thread(target=publicar, args=(nomes[0],))
            primeiro.start()
            self.assertTrue(no_meio.wait(10))
            publicar(nomes[1])
            primeiro.join()
        self.assertEqual(erros, [])
        self.assertEqual(F.conferir(s.pasta, s.uid, fundo=True), "")
        self.assertEqual(s.conjuntos(), [s.abrir().conjunto])

    def test_refeito_enquanto_alguem_abre(self):
        s = Serie(n=8)
        s.gravar(self.ROIS)
        velho, real, vezes = F._atual(str(s.base())), F._atual, []
        aberto = s.abrir()
        novo = s.gravar(self.ROIS)["conjunto"]

        def atrasado(raiz):
            vezes.append(1)
            return velho if len(vezes) == 1 else real(raiz)
        with mock.patch.object(F, "_atual", atrasado):
            self.assertEqual(s.abrir().conjunto, novo)

        for sobra in (False, True):
            if sobra:
                os.mkdir(aberto.pasta)
            with self.subTest(sobra=sobra), self.assertRaises(F.Recusa) as c:
                aberto.ler(1)
            self.assertEqual(c.exception.codigo, "TROCADO")

    def test_caminho_comprido(self):
        raiz = _cleanup.temporaria("radai_estudo_")
        pasta = os.path.join(raiz, *["pasta_de_nome_comprido_%02d" % i for i in range(20)])[:225].rstrip("_\\")
        os.makedirs("\\\\?\\" + os.path.abspath(pasta) if os.name == "nt" else pasta)
        s = Serie(pasta=pasta, n=6)
        s.gravar([("A_ai", bloco(1, 3, 2, 2, 20, 20))], malhas=True)
        estudo = s.abrir()
        self.assertGreater(len(estudo.pasta), 270)
        if os.name == "nt":
            self.assertTrue(estudo.pasta.startswith("\\\\?\\"))
        self.assertTrue(F.malhas_prontas(estudo))
        shutil.rmtree(estudo.raiz)

    @unittest.skipUnless(os.name == "nt", "permissão do Windows")
    def test_pasta_so_de_leitura(self):
        s = Serie(n=6)
        negar = subprocess.run(["icacls", s.pasta, "/deny", "*S-1-1-0:(OI)(CI)(WD,AD)"], capture_output=True)
        self.addCleanup(subprocess.run, ["icacls", s.pasta, "/remove:d", "*S-1-1-0"], capture_output=True)
        self.assertEqual(negar.returncode, 0)
        with self.assertRaises(PermissionError):
            s.gravar(self.ROIS)
        self.assertFalse(os.path.exists(os.path.join(s.pasta, "_RadAI")))
        self.assertFalse(F.existe(s.pasta, s.uid))

    def test_coracao_vai_junto(self):
        import radai_estudo_cardiaco
        import SimpleITK as sitk
        camaras = np.zeros((20, 30, 30), np.uint8)
        camaras[5:15, 5:20, 5:20] = 4
        s = Serie(n=8)
        certo = radai_estudo_cardiaco.montar(s.uid, sitk.GetImageFromArray(np.zeros(camaras.shape, np.int16)), camaras)
        s.gravar(self.ROIS, modos=("anatomia", "cardiaco"), coracao=certo)
        estudo = s.abrir()
        self.assertEqual((Path(estudo.coracao).read_bytes(), estudo.ler_coracao()), (certo, certo))
        antes = s.conjuntos()
        for estrago in (certo[:-20], b"", certo.replace(certo[-9:-8], bytes([certo[-9] ^ 1])), None):
            Path(estudo.coracao).unlink() if estrago is None else Path(estudo.coracao).write_bytes(estrago)
            self.assertEqual((F.conferir(s.pasta, s.uid), F.conferir(s.pasta, s.uid, fundo=True)), ("", "INCOMPLETO"))
            with self.assertRaises(F.Recusa):
                s.abrir().ler_coracao()
        for ruim in (certo[:-20], b"nada", radai_estudo_cardiaco.montar("1.2.3", sitk.GetImageFromArray(np.zeros(camaras.shape, np.int16)), camaras)):
            with self.assertRaisesRegex(ValueError, "estudo cardíaco"):
                s.gravar(self.ROIS, coracao=ruim)
        self.assertEqual(s.conjuntos(), antes)
        s.gravar(self.ROIS)
        self.assertEqual((s.abrir().coracao, s.abrir().ler_coracao()), ("", b""))
        with self.assertRaises(F.Recusa) as c:
            estudo.ler_coracao()
        self.assertEqual(c.exception.codigo, "TROCADO")


class Malhas(unittest.TestCase):
    def test_posicao_tamanho_e_conjunto(self):
        s = Serie(iop=OBLIQUA, n=16)
        s.gravar([("Bloco_ai", bloco(3, 12, 8, 6, 30, 20)), ("Haste_ai", {4: [caixa(40.2, 30.2, 40.4, 30.4)]})], malhas=True)
        estudo = s.abrir()
        caminho = F.malhas_prontas(estudo)
        texto, v, t = F.ler_malhas(caminho)
        item = next(i for i in texto["itens"] if i["nome"] == "Bloco_ai")
        meus, faces = v[item["v0"]:item["v0"] + item["nv"]], t[item["t0"]:item["t0"] + item["nt"]]
        self.assertEqual(int(faces.max()), item["nv"] - 1)
        np.testing.assert_allclose((meus.min(0) + meus.max(0)) / 2, item["centro"], atol=.02)
        a, b, c = (meus[faces[:, k]].astype(float) - item["centro"] for k in range(3))
        volume = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6
        np.testing.assert_allclose((volume[:, None] * (a + b + c) / 4).sum(0) / volume.sum() + item["centro"],
                                   s.mm(7, [(19, 13)])[0], atol=.6)
        self.assertAlmostEqual(volume.sum() / (22 * 1.25 * 14 * 1.5 * 27), 1, delta=.08)
        with open(caminho, "rb") as f:
            cabeca = f.read(8)
        self.assertEqual((cabeca[:4], int.from_bytes(cabeca[4:], "little") % 4), (b"LSM1", 0))
        b = Path(caminho).read_bytes()
        for estrago in (b[:-1], b"", b"LSM1", b.replace(estudo.conjunto.encode(), b"20200101-000000-abcd")):
            Path(caminho).write_bytes(estrago)
            self.assertEqual(F.malhas_prontas(estudo), "")
        F.gravar_malhas(estudo)
        self.assertEqual(Path(F.malhas_prontas(estudo)).read_bytes(), b)

    def test_malha_estragada_nao_serve(self):
        s = Serie(n=10)
        s.gravar([("A_ai", bloco(3, 8, 8, 6, 30, 20)), ("C_ai", bloco(3, 8, 35, 6, 45, 20))], malhas=True)
        estudo = s.abrir()
        caminho = Path(F.malhas_prontas(estudo))
        certo = caminho.read_bytes()
        texto, v, f = F.ler_malhas(str(caminho))
        ultimo = texto["itens"][1]
        self.assertEqual((ultimo["v0"] + ultimo["nv"], ultimo["t0"] + ultimo["nt"]), (len(v), len(f)))
        for i in texto["itens"]:
            meus, faces = v[i["v0"]:i["v0"] + i["nv"]], f[i["t0"]:i["t0"] + i["nt"]]
            self.assertEqual((int(faces.min()), int(faces.max())), (0, i["nv"] - 1))
            np.testing.assert_allclose((meus.min(0), meus.max(0)), (i["min"], i["max"]), atol=.01)
        dados = 8 + int.from_bytes(certo[4:8], "little")
        lugares = [dados + 3, dados + 12 * len(v) + 5, len(certo) - 4, certo.index(b'"v0": ') + 6, certo.index(b'"nome": "') + 9]
        for onde in lugares:
            b = bytearray(certo)
            b[onde] ^= 1
            caminho.write_bytes(b)
            self.assertEqual(F.malhas_prontas(estudo), "", onde)
            with self.assertRaises(ValueError):
                F.ler_malhas(str(caminho))
        caminho.write_bytes(certo)
        self.assertTrue(F.malhas_prontas(estudo))

    def test_peca_minima_aparece_ou_e_avisada(self):
        """Disco de 0,6 mm em um corte e fio de 0,8 mm: a célula comum passa por cima dos dois."""
        t = np.linspace(0, 2 * np.pi, 24, endpoint=False)

        def disco(x, y, d):
            return [np.column_stack([x + d / 2 / 1.25 * np.cos(t), y + d / 2 / 1.5 * np.sin(t)])]
        s, avisos = Serie(n=10), []
        reta = {4: [np.array([(40, 30), (44, 30), (42, 30)])]}
        r = s.gravar([("Disco_ai", {4: disco(10, 10, .6)}), ("Fio_ai", {k: disco(20, 10, .8) for k in range(2, 8)}),
                      ("LungArteries_ai", {k: disco(30, 10, .6) for k in range(2, 8)}), ("Reta_ai", reta)],
                     chaves={"lung_arteries": "LungArteries_ai"}, malhas=True, log=avisos.append)
        self.assertEqual((r["malhas"], r["sem_malha"]), (True, ["Reta_ai"]))
        self.assertTrue(any("Reta_ai" in a for a in avisos))
        estudo = s.abrir()
        texto, v, f = F.ler_malhas(F.malhas_prontas(estudo))
        itens = {i["nome"]: i for i in texto["itens"]}
        self.assertEqual((set(itens), [i["nome"] for i in texto["sem_malha"]]), ({"Disco_ai", "Fio_ai", "LungArteries_ai"}, ["Reta_ai"]))
        for nome, x, z in (("Disco_ai", 10, 4), ("Fio_ai", 20, 4.5), ("LungArteries_ai", 30, 4.5)):
            np.testing.assert_allclose(itens[nome]["centro"], s.mm(z, [(x, 10)])[0] if z == 4 else (s.mm(4, [(x, 10)])[0] + s.mm(5, [(x, 10)])[0]) / 2, atol=.25)
        traco = {e["nome"]: e["volume_ml"] for e in estudo.estruturas}
        for nome in ("Fio_ai", "LungArteries_ai"):
            self.assertAlmostEqual(volume_da_malha(v, f, itens[nome]) / traco[nome], 1, delta=.35)

    def test_um_voxel_que_sobrou_de_uma_edicao(self):
        s = Serie(n=10)
        s.gravar([("A_ai", bloco(3, 8, 8, 6, 30, 20)), ("C_ai", bloco(3, 8, 35, 6, 45, 20))], malhas=True)

        def cortar(_t, dados):
            fica = dados[12, 10, 5]
            dados[:] = 0
            dados[12, 10, 5] = fica
        estudo = s.abrir()
        self.assertTrue(F.malhas_prontas(estudo))
        refazer(str(s.base() / s.conjuntos()[0] / "camada_01_de_01.nii.gz"), cortar)
        estudo = s.abrir()
        estudo.ler(1)
        self.assertEqual(F.malhas_prontas(estudo), "", "a malha pronta mostra a forma de antes da edição")
        texto, _v, _f = F.ler_malhas(F.gravar_malhas(estudo))
        self.assertEqual(([i["nome"] for i in texto["itens"]], [i["nome"] for i in texto["sem_malha"]]), (["A_ai"], ["C_ai"]))
        np.testing.assert_allclose(texto["itens"][0]["centro"], s.mm(5, [(12, 10)])[0], atol=.8)
        self.assertTrue(F.malhas_prontas(estudo))

    def test_divisao_do_teto(self):
        def item(pede, vaso=False, piso=0):
            return dict(pede=pede, vaso=vaso, piso=piso)
        vaso, figado, gradil, haste = F._tetos([item(900, True), item(3000), item(2000, piso=300), item(10)], 1000)
        self.assertAlmostEqual(vaso, 500, delta=1)
        self.assertAlmostEqual(gradil, 250, delta=1)
        self.assertAlmostEqual(figado, 240, delta=1)
        self.assertGreaterEqual(haste, 10)
        self.assertGreaterEqual(F._tetos([item(900, True), item(50)], 1000)[0], 900)

    def test_casca_do_hemisferio_em_imagem_obliqua(self):
        s = Serie(iop=OBLIQUA, n=14)
        s.gravar([("CerebrCtx_R_ai", bloco(3, 10, 10, 8, 40, 30))], chaves={"right_cerebral_cortex": "CerebrCtx_R_ai"}, malhas=True)
        itens = {i["chave"]: i for i in F.ler_malhas(F.malhas_prontas(s.abrir()))[0]["itens"]}
        self.assertEqual(set(itens), {"right_cerebral_cortex", "casca_direita"})
        for i in itens.values():
            np.testing.assert_allclose(i["centro"], s.mm(6, [(24.5, 18.5)])[0], atol=1.5)

    def test_teto_do_caso(self):
        """O teto vale mesmo quando a conta de quantos triângulos vão sair erra feio."""
        s = Serie(n=16)
        with mock.patch.object(F, "TETO_TRIANGULOS", 3000), mock.patch.object(F, "RENDE", .2):
            s.gravar([("V%d_ai" % i, bloco(1, 14, 3 + 16 * i, 4, 16 + 16 * i, 30)) for i in range(3)],
                     chaves={"aorta": "V0_ai"}, malhas=True)
        nt = {i["nome"]: i["nt"] for i in F.ler_malhas(F.malhas_prontas(s.abrir()))[0]["itens"]}
        self.assertEqual(len(nt), 3)
        self.assertLessEqual(sum(nt.values()), 3000)

    def test_vaso_fino_nao_perde_volume_e_casca_do_hemisferio_e_lisa(self):
        t = np.linspace(0, 2 * np.pi, 24, endpoint=False)
        vaso = {z: [np.column_stack([12 + 1.2 * np.cos(t), 12 + 1.1 * np.sin(t)])] for z in range(2, 14)}
        dentado = {z: [caixa(22, 8, 44, 30), caixa(30, 8, 34, 22)[::-1]] for z in range(3, 12)}
        s = Serie(n=16)
        s.gravar([("LungArteries_ai", vaso), ("CerebrCtx_L_ai", dentado)], malhas=True,
                 chaves={"lung_arteries": "LungArteries_ai", "left_cerebral_cortex": "CerebrCtx_L_ai"})
        estudo = s.abrir()
        texto, v, f = F.ler_malhas(F.malhas_prontas(estudo))

        def ml(i):
            return volume_da_malha(v, f, i)
        itens = {i["chave"]: i for i in texto["itens"]}
        traco = {e["chave"]: e["volume_ml"] for e in estudo.estruturas}

        self.assertGreater(ml(itens["lung_arteries"]), .7 * traco["lung_arteries"])
        self.assertEqual(set(itens), {"lung_arteries", "left_cerebral_cortex", "casca_esquerda"})
        self.assertEqual((itens["casca_esquerda"]["camada"], itens["casca_esquerda"]["rotulo"]), (0, 0))

        cheio = 22 * 1.25 * 22 * 1.5 * 27 / 1000
        self.assertGreater(ml(itens["casca_esquerda"]), 1.03 * traco["left_cerebral_cortex"])
        self.assertLess(ml(itens["casca_esquerda"]), 1.1 * cheio)

    def test_estrutura_alterada_usa_a_mascara(self):
        s = Serie(n=16)
        s.gravar([("A_ai", bloco(3, 12, 8, 6, 30, 20))])

        def cortar(_t, dados):
            dados[20:] = 0
        refazer(str(s.base() / s.conjuntos()[0] / "camada_01_de_01.nii.gz"), cortar)
        estudo = s.abrir()
        texto, _v, _f = F.ler_malhas(F.gravar_malhas(estudo))
        self.assertAlmostEqual(texto["itens"][0]["max"][0], s.mm(0, [(19.5, 0)])[0][0], delta=1.2)
        self.assertAlmostEqual(texto["itens"][0]["min"][1], s.mm(0, [(0, 5.5)])[0][1], delta=1.2)

    def test_falha_do_3d_nao_derruba_o_estudo(self):
        s, avisos = Serie(n=8), []
        with mock.patch.object(F, "gravar_malhas", side_effect=MemoryError()):
            r = s.gravar(Publicacao.ROIS, malhas=True, log=avisos.append)
        self.assertEqual((r["malhas"], F.conferir(s.pasta, s.uid)), (False, ""))
        self.assertTrue(any("malhas" in a for a in avisos))


class Indice(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.dict(os.environ, RADAI_CALIB_DIR=_cleanup.temporaria("radai_estudo_calib_")))

    def test_lista_tempos_e_linha_cortada(self):
        def por(uid, pasta, secs, regioes=("torax", "abdome")):
            return indice.registrar(uid, pasta, "c-%s" % secs, pid="é1", modalidade="ct", regioes=regioes, modos=["anatomia"], estruturas=9,
                                    cortes=5, secs=secs)
        self.assertEqual((indice.listar(), indice.tempos(), indice.tempo_medido("CT", ["torax"])), ([], [], None))
        self.assertTrue(por("1.1", "C:/a", 100))
        with open(indice.caminho(), "ab") as f:
            f.write(b'{"uid": "1.9", "pas')
        for dados in (("1.2", "C:/b", 300), ("1.1", "C:/a", 200), ("1.1", "C:/copia", 900), ("1.3", "C:/c", 50, ("cranio",))):
            self.assertTrue(por(*dados))
        lista = indice.listar()
        self.assertEqual([(r["uid"], r["pasta"], r["secs"]) for r in lista],
                         [("1.3", "C:/c", 50), ("1.1", "C:/copia", 900), ("1.1", "C:/a", 200), ("1.2", "C:/b", 300)])
        self.assertEqual(set(lista[0]), set("uid pasta pid date quando modalidade regioes modos estruturas cortes conjunto secs".split()))
        self.assertEqual((lista[0]["pid"], len(indice.listar(2))), ("é1", 2))
        self.assertEqual(indice.tempo_medido("CT", ("abdome", "torax")), 300)
        self.assertIsNone(indice.tempo_medido("MR", ("abdome", "torax")))

    def test_linha_estragada_nao_derruba_a_lista(self):
        self.assertTrue(indice.registrar("1.1", "C:/a", "c", modalidade="CT", regioes=["torax"], secs=5))
        boa = json.loads(indice.caminho().read_text(encoding="utf-8"))
        ruins = [json.dumps(dict(boa, uid="9.9", **k)) for k in (dict(pasta=5), dict(secs="x"), dict(regioes=5), dict(regioes=[["a"]]), dict(modalidade=None))]
        with open(indice.caminho(), "a", encoding="utf-8") as f:
            f.write("\n".join(ruins + [json.dumps(dict(boa, uid=["1"])), "[" * 100000, "\0" * 500, "5", "null"]) + "\n")
        self.assertEqual([r["uid"] for r in indice.listar()], ["1.1"])
        self.assertEqual(indice.tempos(), [dict(modalidade="CT", regioes=["torax"], secs=5, vezes=1)])

    def test_so_as_ultimas_execucoes_contam(self):
        for secs in (900, 900, 900, 900, 10, 20, 30, 40, 50):
            indice.registrar("1.1", "C:/a", "c", modalidade="CT", secs=secs)
        self.assertEqual(indice.tempo_medido("ct", ()), 30)

    def test_indice_que_nao_aceita_nao_derruba(self):
        with mock.patch.object(indice, "caminho", side_effect=OSError()):
            self.assertFalse(indice.registrar("1.1", "C:/a", "c"))
            self.assertEqual(indice.listar(), [])

    def test_varios_registram_juntos(self):
        fios = [threading.Thread(target=lambda i=i: [indice.registrar("1.%d" % i, "C:/%d/%d" % (i, k), "c") for k in range(5)]) for i in range(4)]
        for t in fios:
            t.start()
        for t in fios:
            t.join()
        self.assertEqual(len(indice.listar()), 20)


if __name__ == "__main__":
    unittest.main()
