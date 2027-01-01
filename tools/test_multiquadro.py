# -*- coding: utf-8 -*-
"""Séries de TC e RM com todos os cortes num arquivo só: separar, converter e recusar."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import (ExplicitVRBigEndian, ExplicitVRLittleEndian, ImplicitVRLittleEndian,
                         RLELossless, UID, generate_uid)

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "app")]
import _cleanup
import _componentes
_componentes.ligar_caminho()

MR, CT = "1.2.840.10008.5.1.4.1.1.4", "1.2.840.10008.5.1.4.1.1.2"
MR_NOVO, CT_NOVO = MR + ".1", CT + ".1"
US_QUADROS = "1.2.840.10008.5.1.4.1.1.3.1"
XA = "1.2.840.10008.5.1.4.1.1.12.1"
SC_QUADROS = "1.2.840.10008.5.1.4.1.1.7.3"
AXIAL = [1, 0, 0, 0, 1, 0]
FRASE_DA_SUITE = "Esta série vem num arquivo só. Abra no DicomBridge para separar os cortes."


def _item(**campos):
    ds = Dataset()
    for k, v in campos.items():
        setattr(ds, k, v)
    return ds


def quadro(k, z=None, iop=AXIAL, origem=(-20.0, -15.0, 40.0), passo=3.0, **resto):
    r, c = np.array(iop[:3], float), np.array(iop[3:], float)
    n = np.cross(r, c)
    pos = np.array(origem, float) + n * (k * passo if z is None else z)
    return dict(dict(pos=[round(float(x), 6) for x in pos], iop=list(iop), no_monte=k + 1), **resto)


def pixels(n, linhas=12, colunas=10, tipo=np.uint16, semente=1, teto=4000):
    info = np.iinfo(tipo)
    rng = np.random.default_rng(semente)
    return rng.integers(max(info.min, -teto if info.min else 0), min(info.max, teto), (n, linhas, colunas),
                        dtype=tipo, endpoint=True)


def gravar_unico(caminho, quadros, arr, classe=MR_NOVO, modalidade="MR", estudo=None, frame=None, serie=None,
                 sintaxe=ExplicitVRLittleEndian, declarados=None, guardados=None, grupos=True, espacamento=(0.8, 1.2),
                 espessura=2.5, descricao="T1 SINTETICO", sop=None, **raiz):
    arr = np.asarray(arr)
    ds = Dataset()
    ds.file_meta = FileMetaDataset()
    ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds.SOPClassUID = classe
    ds.SOPInstanceUID = sop or generate_uid()
    ds.file_meta.MediaStorageSOPClassUID = classe
    ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID
    ds.StudyInstanceUID, ds.SeriesInstanceUID = estudo or generate_uid(), serie or generate_uid()
    ds.FrameOfReferenceUID = frame or generate_uid()
    ds.PatientName, ds.PatientID = "SINTETICO^FANTOMA", "SINT-1"
    ds.Modality, ds.SeriesDescription, ds.SeriesNumber = modalidade, descricao, 7
    ds.StudyDate, ds.SeriesDate, ds.StudyTime = "20260101", "20260101", "101010"
    ds.PatientPosition, ds.InstanceNumber = "HFS", 1
    ds.ImageType = ["ORIGINAL", "PRIMARY", "MIXED", "NONE"]
    ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
    ds.NumberOfFrames = declarados or len(arr)
    ds.Rows, ds.Columns = arr.shape[1:3]
    ds.BitsAllocated = arr.dtype.itemsize * 8
    ds.BitsStored = guardados or ds.BitsAllocated
    ds.HighBit = ds.BitsStored - 1
    ds.PixelRepresentation = int(arr.dtype.kind == "i")
    for k, v in raiz.items():
        setattr(ds, k, v)
    if grupos:
        fixo = _item(PixelMeasuresSequence=[_item(PixelSpacing=list(espacamento), SliceThickness=espessura)])
        if classe == MR_NOVO:
            fixo.MRTimingAndRelatedParametersSequence = [_item(RepetitionTime=500, FlipAngle=70)]
        ds.SharedFunctionalGroupsSequence = [fixo]
        ds.PerFrameFunctionalGroupsSequence = [_grupos_do_quadro(i, q) for i, q in enumerate(quadros)]
    ds.PixelData = np.ascontiguousarray(arr).tobytes()
    ds["PixelData"].VR = "OB" if arr.dtype.itemsize == 1 else "OW"
    if len(ds.PixelData) % 2:
        ds.PixelData += b"\0"
    if sintaxe == RLELossless:
        ds.compress(RLELossless, generate_instance_uid=False)
    elif sintaxe != ExplicitVRLittleEndian:
        ds.file_meta.TransferSyntaxUID = sintaxe
        if sintaxe == ExplicitVRBigEndian:
            ds.PixelData = arr.astype(arr.dtype.newbyteorder(">")).tobytes()
    os.makedirs(os.path.dirname(str(caminho)), exist_ok=True)
    ds.save_as(str(caminho), enforce_file_format=True, implicit_vr=(sintaxe == ImplicitVRLittleEndian),
               little_endian=(sintaxe != ExplicitVRBigEndian))
    return ds


def _grupos_do_quadro(i, q):
    g = Dataset()
    conteudo = _item(FrameAcquisitionDateTime="20260101101010.%02d" % (i % 60))
    if "pilha" in q:
        conteudo.StackID, conteudo.InStackPositionNumber = str(q["pilha"]), q["no_monte"]
    if "tempo" in q:
        conteudo.TemporalPositionIndex = q["tempo"]
    if "indice" in q:
        conteudo.DimensionIndexValues = q["indice"]
    g.FrameContentSequence = [conteudo]
    if q.get("pos"):
        g.PlanePositionSequence = [_item(ImagePositionPatient=q["pos"])]
    if q.get("iop"):
        g.PlaneOrientationSequence = [_item(ImageOrientationPatient=q["iop"])]
    if "eco" in q:
        g.MREchoSequence = [_item(EffectiveEchoTime=float(q["eco"]))]
    if "b" in q:
        dif = _item(DiffusionBValue=float(q["b"]), DiffusionDirectionality="DIRECTIONAL" if q.get("dir") else "NONE")
        if q.get("dir"):
            dif.DiffusionGradientDirectionSequence = [_item(DiffusionGradientOrientation=list(q["dir"]))]
        g.MRDiffusionSequence = [dif]
    if "tipo" in q:
        g.MRImageFrameTypeSequence = [_item(FrameType=q["tipo"])]
    if "slope" in q:
        g.PixelValueTransformationSequence = [_item(RescaleSlope=q["slope"], RescaleIntercept=q.get("inter", 0),
                                                    RescaleType="US")]
    if "kernel" in q:
        g.CTReconstructionSequence = [_item(ConvolutionKernel=q["kernel"])]
        g.CTExposureSequence = [_item(ExposureTimeInms=512.4, XRayTubeCurrentInmA=199.6)]
        g.CTXRayDetailsSequence = [_item(KVP=120)]
    return g


def ler_pasta(pasta):
    ds = [pydicom.dcmread(str(p)) for p in Path(pasta).rglob("*.dcm")]
    normal = np.cross(ds[0].ImageOrientationPatient[:3], ds[0].ImageOrientationPatient[3:])
    return sorted(ds, key=lambda d: float(np.dot(normal, [float(x) for x in d.ImagePositionPatient])))


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(_cleanup.temporaria("radai_mq_"))
        self.addCleanup(shutil.rmtree, self.base, True)
        self.exame, self.tps = self.base / "exame", self.base / "tps"
        self.exame.mkdir()
        self.tps.mkdir()
        for ajuste in (patch.object(tempfile, "tempdir", str(self.base)),
                       patch.dict(os.environ, {"RADAI_TMP": str(self.base / "tmp"),
                                               "RADAI_REGISTRO_DIR": str(self.base),
                                               "LOCALAPPDATA": str(self.base), "RADAI_CALIB_DIR": str(self.base),
                                               "RADAI_CONFIG": str(self.base / "suite.config")})):
            ajuste.start()
            self.addCleanup(ajuste.stop)
        (self.base / "tmp").mkdir()
        from test_bridge_motor import cliente
        self.cliente = cliente()

    def pedir(self, rota, **corpo):
        return self.cliente.post("/api/bridge/" + rota, json=corpo).json()

    def varrer(self, pasta=None):
        r = self.pedir("varrer", pasta=str(pasta or self.exame))
        self.assertNotIn("erro", r)
        return r["series"]

    def laudo(self, s, pasta=None):
        return self.pedir("laudo", pasta=str(pasta or self.exame), b=s["bilhete"])

    def converter(self, series, pasta=None):
        return self.pedir("etapa/converter", pasta=str(pasta or self.exame),
                          series=[{"b": s["bilhete"]} for s in series])

    def entregar(self, series, pasta=None):
        c = self.converter(series, pasta)
        self.assertNotIn("erro", c)
        destino = self.tps / ("d%d" % len(list(self.tps.iterdir())))
        destino.mkdir()
        e = self.pedir("etapa/entregar", conversao=c["conversao"], destinos=[str(destino)])
        self.assertNotIn("erro", e)
        por_b = {x["b"]: x for x in e["series"]}
        return [ler_pasta(por_b[s["bilhete"]]["pasta"]) for s in series], c, e

    def conferir_volume(self, saida, quadros, arr, indices, espacamento=(0.8, 1.2)):
        self.assertEqual(len(saida), len(indices))
        origem = {tuple(round(v, 4) for v in quadros[i]["pos"]): i for i in indices}
        for ds in saida:
            i = origem.pop(tuple(round(float(v), 4) for v in ds.ImagePositionPatient))
            np.testing.assert_allclose([float(x) for x in ds.ImageOrientationPatient], quadros[i]["iop"], atol=1e-6)
            np.testing.assert_allclose([float(x) for x in ds.PixelSpacing], espacamento)
            self.assertNotIn("NumberOfFrames", ds)
            self.assertNotIn("PerFrameFunctionalGroupsSequence", ds)
            np.testing.assert_array_equal(ds.pixel_array, arr[i])
        self.assertFalse(origem)


class Separar(Base):
    def test_rm_num_arquivo_so_vira_cortes_com_a_posicao_de_cada_quadro(self):
        iop = [0, 1, 0, 0, 0, -1]
        qs = [quadro(k, iop=iop, pilha=1, tempo=1, eco=9.2, slope=2.5) for k in range(6)]
        arr = pixels(6)
        fonte = gravar_unico(self.exame / "um.dcm", qs, arr, guardados=12)
        s, = self.varrer()
        self.assertEqual((s["cortes"], s["modalidade"], s["descricao"]), (6, "MR", "T1 SINTETICO"))
        self.assertEqual(s["espessura_mm"], 3.0)
        d = self.laudo(s)
        self.assertTrue(d["pode_converter"])
        self.assertEqual(d["n_alertas"], 0, d["alertas"])
        (saida,), _c, _e = self.entregar([s])
        self.conferir_volume(saida, qs, arr, range(6))
        for ds in saida:
            self.assertEqual(ds.SOPClassUID, MR)
            self.assertEqual(ds.file_meta.MediaStorageSOPClassUID, MR)
            self.assertEqual(ds.StudyInstanceUID, fonte.StudyInstanceUID)
            self.assertEqual(ds.FrameOfReferenceUID, fonte.FrameOfReferenceUID)
            self.assertNotEqual(ds.SeriesInstanceUID, fonte.SeriesInstanceUID)
            self.assertEqual(float(ds.RescaleSlope), 2.5)
            self.assertEqual(float(ds.SliceThickness), 2.5)
            self.assertEqual((float(ds.EchoTime), float(ds.RepetitionTime), float(ds.FlipAngle)), (9.2, 500, 70))
            self.assertEqual((ds.BitsStored, ds.HighBit), (12, 11))
            f = ds.SourceImageSequence[0]
            self.assertEqual(f.ReferencedSOPInstanceUID, fonte.SOPInstanceUID)
            self.assertEqual(f.ReferencedSOPClassUID, MR_NOVO)
            np.testing.assert_array_equal(arr[int(f.ReferencedFrameNumber) - 1], ds.pixel_array)
        self.assertEqual(len({ds.SOPInstanceUID for ds in saida}), 6)
        numeros = [int(ds.InstanceNumber) for ds in saida]
        self.assertIn(numeros, ([1, 2, 3, 4, 5, 6], [6, 5, 4, 3, 2, 1]))

    def test_tc_no_formato_novo(self):
        qs = [quadro(k, pilha=1, kernel="B30f", slope=1, inter=-1024) for k in range(5)]
        arr = pixels(5, tipo=np.int16)
        gravar_unico(self.exame / "tc.dcm", qs, arr, classe=CT_NOVO, modalidade="CT")
        s, = self.varrer()
        (saida,), _c, _e = self.entregar([s])
        self.conferir_volume(saida, qs, arr, range(5))
        for ds in saida:
            self.assertEqual(ds.SOPClassUID, CT)
            self.assertEqual((float(ds.RescaleSlope), float(ds.RescaleIntercept)), (1, -1024))
            self.assertEqual((ds.ConvolutionKernel, float(ds.KVP), int(ds.ExposureTime), int(ds.XRayTubeCurrent)),
                             ("B30f", 120, 512, 200))

    def test_obliqua(self):
        a, b = np.radians(17), np.radians(-9)
        r = np.array([np.cos(a), np.sin(a), 0])
        c = np.array([-np.sin(a) * np.cos(b), np.cos(a) * np.cos(b), np.sin(b)])
        iop = [round(float(x), 8) for x in (*r, *c)]
        qs = [quadro(k, iop=iop, pilha=1) for k in range(7)]
        arr = pixels(7)
        gravar_unico(self.exame / "o.dcm", qs, arr)
        s, = self.varrer()
        self.assertEqual(self.laudo(s)["n_alertas"], 0)
        (saida,), _c, _e = self.entregar([s])
        self.conferir_volume(saida, qs, arr, range(7))

    def test_quadros_fora_de_ordem_no_arquivo(self):
        ordem = [3, 0, 4, 1, 5, 2]
        qs = [quadro(k, pilha=1) for k in ordem]
        arr = pixels(6)
        gravar_unico(self.exame / "f.dcm", qs, arr)
        s, = self.varrer()
        (saida,), _c, _e = self.entregar([s])
        self.conferir_volume(saida, qs, arr, range(6))
        numeros = [int(d.InstanceNumber) for d in saida]
        self.assertIn(numeros, (sorted(numeros), sorted(numeros, reverse=True)))

    def _volumes(self, qs, esperado, **opcoes):
        arr = pixels(len(qs))
        gravar_unico(self.exame / "v.dcm", qs, arr, **opcoes)
        series = self.varrer()
        self.assertEqual([s["descricao"] for s in series], [d for d, _i in esperado])
        saidas, _c, _e = self.entregar(series)
        for saida, (_d, indices) in zip(saidas, esperado):
            self.conferir_volume(saida, qs, arr, indices)
        uids = [str(x[0].SeriesInstanceUID) for x in saidas]
        self.assertEqual(len(set(uids)), len(uids))
        self.assertEqual(len({str(x[0].FrameOfReferenceUID) for x in saidas}), 1)
        return series, saidas

    def test_duas_pilhas(self):
        qs = [quadro(k, pilha=1) for k in range(4)] + [
            quadro(k, pilha=2, origem=(-20.0, -15.0, 200.0)) for k in range(3)]
        self._volumes(qs, [("T1 SINTETICO pilha 1", range(4)), ("T1 SINTETICO pilha 2", range(4, 7))])

    def test_dois_ecos_intercalados(self):
        qs = [quadro(k, pilha=1, eco=e) for k in range(4) for e in (10.0, 90.0)]
        _s, saidas = self._volumes(qs, [("T1 SINTETICO eco 1", range(0, 8, 2)), ("T1 SINTETICO eco 2", range(1, 8, 2))])
        self.assertEqual({float(d.EchoTime) for d in saidas[1]}, {90.0})

    def test_tempos(self):
        qs = [quadro(k, pilha=1, tempo=t) for t in (1, 2, 3) for k in range(4)]
        self._volumes(qs, [("T1 SINTETICO tempo %d" % t, range(4 * (t - 1), 4 * t)) for t in (1, 2, 3)])

    def test_valores_de_b_e_direcoes(self):
        qs = [quadro(k, pilha=1, b=b, dir=d, tempo=t) for t, (b, d) in enumerate(
            ((0, None), (1000, (1, 0, 0)), (1000, (0, 1, 0))), 1) for k in range(3)]
        self._volumes(qs, [("T1 SINTETICO b 0", range(3)), ("T1 SINTETICO b 1000 dir 1", range(3, 6)),
                           ("T1 SINTETICO b 1000 dir 2", range(6, 9))])

    def test_tipo_de_imagem(self):
        qs = [quadro(k, pilha=1, tipo=["DERIVED", "PRIMARY", t, "NONE"]) for k in range(3) for t in ("WATER", "FAT")]
        _s, saidas = self._volumes(qs, [("T1 SINTETICO tipo WATER", range(0, 6, 2)),
                                        ("T1 SINTETICO tipo FAT", range(1, 6, 2))])
        self.assertEqual(saidas[1][0].ImageType[2], "FAT")

    def test_localizador_de_tres_planos_nao_atrapalha_o_volume(self):
        qs = [quadro(k, pilha=1) for k in range(4)] + [quadro(0, iop=[0, 1, 0, 0, 0, -1], pilha=2),
                                                       quadro(0, iop=[1, 0, 0, 0, 0, -1], pilha=3)]
        series, _x = self._volumes(qs, [("T1 SINTETICO axial", range(4)), ("T1 SINTETICO sagital", [4]),
                                        ("T1 SINTETICO coronal", [5])])
        self.assertEqual([s["cortes"] for s in series], [4, 1, 1])
        self.assertEqual(self.laudo(series[1])["n_alertas"], 0)

    def test_outra_dimensao_do_arquivo_separa_quadros_na_mesma_posicao(self):
        org = generate_uid()
        dims = [_item(DimensionOrganizationUID=org, DimensionIndexPointer=p, FunctionalGroupPointer=0x00209111)
                for p in (0x00209057, 0x00189241)]
        qs = [quadro(k, pilha=1, indice=[k + 1, r]) for r in (1, 2) for k in range(3)]
        self._volumes(qs, [("T1 SINTETICO grupo 1", range(3)), ("T1 SINTETICO grupo 2", range(3, 6))],
                      DimensionIndexSequence=dims)

    def test_hora_e_tempo_por_corte_nao_separam(self):
        qs = [quadro(k, pilha=1, tempo=k + 1) for k in range(5)]
        self._volumes(qs, [("T1 SINTETICO", range(5))])

    def test_descricao_longa_guarda_o_que_distingue(self):
        qs = [quadro(k, pilha=1, eco=e, slope=1 + k) for e in (10.0, 90.0) for k in range(3)]
        gravar_unico(self.exame / "l.dcm", qs, pixels(6), descricao="X" * 64)
        series = self.varrer()
        saidas, _c, _e = self.entregar(series)
        for n, saida in enumerate(saidas, 1):
            descricao = str(saida[0].SeriesDescription)
            self.assertTrue(descricao.endswith("eco %d" % n), descricao)
            self.assertLessEqual(len(descricao), 64)

    def test_quadros_de_um_arquivo_cada_formam_um_volume(self):
        qs = [quadro(k, pilha=1) for k in range(5)]
        arr = pixels(5)
        serie, estudo, frame = generate_uid(), generate_uid(), generate_uid()
        for k in range(5):
            gravar_unico(self.exame / ("%d.dcm" % k), [qs[k]], arr[k:k + 1], serie=serie, estudo=estudo, frame=frame)
        s, = self.varrer()
        self.assertEqual(s["cortes"], 5)
        (saida,), _c, _e = self.entregar([s])
        self.conferir_volume(saida, qs, arr, range(5))

    def test_objeto_dividido_em_partes(self):
        qs = [quadro(k, pilha=1) for k in range(6)]
        arr = pixels(6)
        comum = dict(serie=generate_uid(), estudo=generate_uid(), frame=generate_uid(), ConcatenationUID=generate_uid(),
                     SOPInstanceUIDOfConcatenationSource=generate_uid(), InConcatenationTotalNumber=2)
        gravar_unico(self.exame / "a.dcm", qs[:4], arr[:4], InConcatenationNumber=1, ConcatenationFrameOffsetNumber=0,
                     **comum)
        s, = self.varrer()
        d = self.laudo(s)
        self.assertFalse(d["pode_converter"])
        self.assertIn("faltam partes", d["achados"][0]["titulo"])
        gravar_unico(self.exame / "b.dcm", qs[4:], arr[4:], InConcatenationNumber=2, ConcatenationFrameOffsetNumber=4,
                     **comum)
        s, = self.varrer()
        (saida,), _c, _e = self.entregar([s])
        self.conferir_volume(saida, qs, arr, range(6))
        self.assertEqual(sorted(int(d.SourceImageSequence[0].ReferencedFrameNumber) for d in saida), [1, 1, 2, 2, 3, 4])


class Pixel(Base):
    def _ida(self, arr, **opcoes):
        qs = [quadro(k, pilha=1) for k in range(len(arr))]
        gravar_unico(self.exame / "p.dcm", qs, arr, **opcoes)
        s, = self.varrer()
        (saida,), _c, _e = self.entregar([s])
        self.conferir_volume(saida, qs, arr, range(len(arr)))
        return saida

    def test_rle(self):
        self._ida(pixels(4), sintaxe=RLELossless)

    def test_oito_bits_com_quadro_de_tamanho_impar(self):
        saida = self._ida(pixels(4, 11, 9, np.uint8, teto=255))
        self.assertEqual(saida[0].BitsAllocated, 8)

    def test_com_sinal(self):
        arr = pixels(4, tipo=np.int16)
        self.assertLess(arr.min(), 0)
        self.assertEqual(self._ida(arr)[0].PixelRepresentation, 1)

    def test_implicito_e_big_endian(self):
        for k, sintaxe in enumerate((ImplicitVRLittleEndian, ExplicitVRBigEndian)):
            with self.subTest(str(sintaxe)):
                self.exame = self.base / ("e%d" % k)
                self._ida(pixels(3, semente=k), sintaxe=sintaxe)

    def test_jpeg_sem_perda(self):
        try:
            import gdcm
        except ImportError:
            self.skipTest("sem gdcm")
        arr = pixels(4, 16, 16)
        qs = [quadro(k, pilha=1) for k in range(4)]
        gravar_unico(self.base / "bruto.dcm", qs, arr)
        leitor = gdcm.ImageReader()
        leitor.SetFileName(str(self.base / "bruto.dcm"))
        self.assertTrue(leitor.Read())
        troca = gdcm.ImageChangeTransferSyntax()
        troca.SetTransferSyntax(gdcm.TransferSyntax(gdcm.TransferSyntax.JPEGLosslessProcess14_1))
        troca.SetInput(leitor.GetImage())
        self.assertTrue(troca.Change())
        escritor = gdcm.ImageWriter()
        escritor.SetFileName(str(self.exame / "j.dcm"))
        escritor.SetFile(leitor.GetFile())
        escritor.SetImage(troca.GetOutput())
        self.assertTrue(escritor.Write())
        self.assertEqual(pydicom.dcmread(self.exame / "j.dcm").file_meta.TransferSyntaxUID, "1.2.840.10008.1.2.4.70")
        s, = self.varrer()
        (saida,), _c, _e = self.entregar([s])
        self.conferir_volume(saida, qs, arr, range(4))

    def test_reescala_que_muda_vai_ao_laudo_e_ao_recibo(self):
        qs = [quadro(k, pilha=1, slope=1 + k / 4) for k in range(4)]
        arr = pixels(4)
        gravar_unico(self.exame / "r.dcm", qs, arr)
        s, = self.varrer()
        d = self.laudo(s)
        self.assertTrue(d["pode_converter"])
        titulo = "A reescala muda de um corte para outro."
        self.assertIn(titulo, d["alertas"])
        (saida,), _c, e = self.entregar([s])
        self.conferir_volume(saida, qs, arr, range(4))
        for ds in saida:
            i = next(i for i in range(4) if np.array_equal(ds.pixel_array, arr[i]))
            self.assertEqual(float(ds.RescaleSlope), qs[i]["slope"])
        recibo = json.loads((Path(e["series"][0]["pasta"]) / "_RadAI" / "recibo_conversao.json").read_text("utf-8"))
        self.assertIn(titulo, recibo[-1]["alertas"])
        self.assertEqual(recibo[-1]["separada"]["quadros"], 4)


class Recusar(Base):
    def _recusa(self, trecho):
        s, = self.varrer()
        d = self.laudo(s)
        self.assertFalse(d["pode_converter"])
        impede, = [a for a in d["achados"] if a["impede"]]
        self.assertIn(trecho, impede["titulo"])
        c = self.converter([s])
        self.assertIn("erro", c)
        self.assertFalse(c.get("exportadas"))
        import radai_bridge_entrada as E
        self.assertFalse([p for p in Path(E.raiz()).iterdir() if p.name.startswith("mq_")])
        return s

    def test_quadro_sem_posicao(self):
        qs = [quadro(k, pilha=1) for k in range(4)]
        qs[2]["pos"] = None
        gravar_unico(self.exame / "x.dcm", qs, pixels(4))
        self._recusa("O quadro 3 ")

    def test_quadro_sem_orientacao(self):
        qs = [quadro(k, pilha=1) for k in range(4)]
        qs[1]["iop"] = None
        gravar_unico(self.exame / "x.dcm", qs, pixels(4))
        self._recusa("O quadro 2 ")

    def test_numero_de_quadros_que_nao_confere(self):
        qs = [quadro(k, pilha=1) for k in range(4)]
        gravar_unico(self.exame / "x.dcm", qs, pixels(5))
        self._recusa("5 quadros")

    def test_pixel_com_menos_quadros_do_que_o_declarado(self):
        qs = [quadro(k, pilha=1) for k in range(5)]
        gravar_unico(self.exame / "x.dcm", qs, pixels(4), declarados=5)
        self._recusa("5 quadros")

    def test_arquivo_cortado_no_meio(self):
        for k, sintaxe in enumerate((ExplicitVRLittleEndian, RLELossless)):
            with self.subTest(str(sintaxe)):
                self.exame = self.base / ("c%d" % k)
                gravar_unico(self.exame / "x.dcm", [quadro(k, pilha=1) for k in range(4)], pixels(4, 64, 64),
                             sintaxe=sintaxe)
                dados = (self.exame / "x.dcm").read_bytes()
                (self.exame / "x.dcm").write_bytes(dados[:len(dados) - 9000])
                self._recusa("acaba antes do fim")

    def test_o_que_nao_e_volume(self):
        for k, (classe, mod, trecho) in enumerate(((US_QUADROS, "US", "ltrassom"), (XA, "XA", "ngiografia"),
                                                   (SC_QUADROS, "OT", "aptura"), (SC_QUADROS, "CT", "aptura"),
                                                   ("1.2.840.10008.5.1.4.1.1.20", "NM", "vários quadros"))):
            with self.subTest(mod + classe[-3:]):
                self.exame = self.base / ("n%d" % k)
                gravar_unico(self.exame / "x.dcm", [], pixels(3, tipo=np.uint8, teto=255), classe=classe,
                             modalidade=mod, grupos=False)
                self._recusa(trecho)

    def test_laudo_que_nao_acusa_nao_libera_o_arquivo_unico(self):
        import radai_dicom as D
        gravar_unico(self.exame / "x.dcm", [quadro(k, pilha=1) for k in range(4)], pixels(4))
        s, = D.varrer(str(self.exame), relembrar=False)["series"]
        self.assertFalse(D.conferir(s)["pode_converter"])
        with self.assertRaises(D.Recusa):
            D.converter(s, str(self.tps / "z"), laudo={"achados": []})
        self.assertFalse((self.tps / "z").exists() and list((self.tps / "z").glob("*.dcm")))

    def test_leitura_interrompida_nao_deixa_corte_para_tras(self):
        import radai_bridge_entrada as E
        import radai_dicom as D
        import radai_multiquadro as M
        gravar_unico(self.exame / "x.dcm", [quadro(k, pilha=1) for k in range(8)], pixels(8))
        r = D.varrer(str(self.exame), relembrar=False)
        voltas = []
        with self.assertRaises(InterruptedError):
            M.separar_varredura(r, parar=lambda: voltas.append(1) or len(voltas) > 6)
        self.assertFalse([p for p in Path(E.raiz()).iterdir() if p.name.startswith("mq_")])


class Identidade(Base):
    def test_separar_de_novo_da_os_mesmos_identificadores(self):
        import radai_multiquadro as M
        qs = [quadro(k, pilha=1, eco=e) for e in (10.0, 90.0) for k in range(4)]
        gravar_unico(self.exame / "x.dcm", qs, pixels(8))
        vezes = []
        for k in range(2):
            pasta = self.exame if not k else self.base / "copia"
            if k:
                shutil.copytree(self.exame, pasta)
                M.esquecer()
            saidas, _c, _e = self.entregar(self.varrer(pasta), pasta)
            vezes.append([[(str(d.SeriesInstanceUID), str(d.SOPInstanceUID), d.PixelData) for d in v] for v in saidas])
            for v in vezes[-1]:
                for serie, sop, _p in v:
                    self.assertTrue(UID(serie).is_valid and UID(sop).is_valid)
        self.assertEqual(vezes[0], vezes[1])

    def test_teto_nao_apaga_cortes_da_lista_aberta(self):
        import radai_multiquadro
        for n in range(3):
            gravar_unico(self.exame / ("%d.dcm" % n), [quadro(k, pilha=1) for k in range(4)],
                         pixels(4, semente=n + 1))
        with patch.object(radai_multiquadro, "TETO_SEPARACOES", 1):
            series = self.varrer()
            self.assertEqual(len(series), 3)
            saidas, _c, _e = self.entregar(series)
        self.assertEqual([len(s) for s in saidas], [4, 4, 4])

    def test_arquivo_trocado_no_mesmo_caminho_e_separado_de_novo(self):
        qs = [quadro(k, pilha=1) for k in range(3)]
        gravar_unico(self.exame / "x.dcm", qs, pixels(3, semente=1))
        self.varrer()
        novo = pixels(3, semente=2)
        gravar_unico(self.exame / "x.dcm", qs, novo)
        os.utime(self.exame / "x.dcm", (2e9, 2e9))
        s, = self.varrer()
        (saida,), _c, _e = self.entregar([s])
        self.conferir_volume(saida, qs, novo, range(3))

    def test_serie_com_cortes_comuns_e_o_arquivo_unico_junto(self):
        import test_study_mr_planos_dicom as geo
        geo.write_mr(self.exame / "comum", 0, geo.REGULAR, 0)
        comuns = ler_pasta(self.exame / "comum")
        gravar_unico(self.exame / "unico" / "x.dcm", [quadro(k, pilha=1) for k in range(4)], pixels(4),
                     serie=str(comuns[0].SeriesInstanceUID), estudo=str(comuns[0].StudyInstanceUID))
        series = self.varrer()
        self.assertEqual(sorted(s["cortes"] for s in series), sorted([len(comuns), 4]))
        self.assertEqual(len({s["uid"] for s in series}), 2)

    def test_a_mesma_copia_em_duas_pastas_entra_uma_vez(self):
        gravar_unico(self.exame / "a" / "x.dcm", [quadro(k, pilha=1) for k in range(4)], pixels(4))
        shutil.copytree(self.exame / "a", self.exame / "b")
        s, = self.varrer()
        self.assertEqual(s["cortes"], 4)

    def test_a_origem_nao_muda_e_o_temporario_some_ao_sair(self):
        import radai_bridge_entrada as E
        gravar_unico(self.exame / "x.dcm", [quadro(k, pilha=1) for k in range(4)], pixels(4))
        antes = hashlib.sha256((self.exame / "x.dcm").read_bytes()).hexdigest()
        s, = self.varrer()
        self.entregar([s])
        self.assertEqual(antes, hashlib.sha256((self.exame / "x.dcm").read_bytes()).hexdigest())
        self.assertEqual([p.name for p in self.exame.iterdir()], ["x.dcm"])
        areas = [p for p in Path(E.raiz()).iterdir() if p.name.startswith("mq_")]
        self.assertEqual(len(areas), 1)
        E._apagar_aberturas()
        self.assertFalse(areas[0].exists())


class TelaDoBridge(Base):
    def test_varredura_em_segundo_plano_mostra_os_volumes(self):
        import radai_bridge
        import radai_varrer
        qs = [quadro(k, pilha=1, eco=e) for e in (10.0, 90.0) for k in range(4)]
        gravar_unico(self.exame / "x.dcm", qs, pixels(8))
        u = radai_varrer.uso("bridge")
        job = {"pasta": str(self.exame), "parado": False, "cortada": None, "arquivos": 0, "zips": 0, "falhas": 0,
               "v": "t", "linhas": []}
        with patch.object(radai_varrer, "contar_arquivo", lambda j: None):
            u.iniciar(job)
            job["dados"]["carimbo_da_arvore"] = None
            self.assertTrue(u.ler(job, str(self.exame), ["x.dcm"]))
            linhas, _extra = u.fechar(job)
        self.assertEqual([(l["descricao"], l["cortes"]) for l in linhas],
                         [("T1 SINTETICO eco 1", 4), ("T1 SINTETICO eco 2", 4)])

    def test_miniatura_e_corte_saem_dos_cortes_separados(self):
        gravar_unico(self.exame / "x.dcm", [quadro(k, pilha=1) for k in range(4)], pixels(4))
        s, = self.varrer()
        import radai_thumbnail
        for dados, info in (radai_thumbnail.png_central(s["bilhete"]), radai_thumbnail.png(s["bilhete"], 1, "auto")):
            self.assertTrue(dados.startswith(b"\x89PNG"), info)
            self.assertEqual(info["cortes"], 4)


class RestoDaSuite(Base):
    def test_lista_comum_diz_para_abrir_no_dicombridge(self):
        import radai_dicom
        import radai_varrer
        gravar_unico(self.exame / "x.dcm", [quadro(k, pilha=1) for k in range(30)], pixels(30))
        job = {"parado": False, "dados": {"por_uid": {}, "mods": ("CT", "MR"), "piso": 20,
                                          "trava": __import__("threading").RLock()}}
        r = radai_dicom.varrer_pasta(str(self.exame))
        radai_varrer._aceitar_series(job, str(self.exame), r)
        linha, = radai_varrer._linhas_series(job)
        self.assertEqual(linha["recusa"], FRASE_DA_SUITE)
        self.assertFalse(linha.get("bilhete"))

    def test_rodar_agora_diz_para_abrir_no_dicombridge(self):
        import threading
        import radai_batch
        import radai_varrer
        gravar_unico(self.exame / "x.dcm", [quadro(k, pilha=1) for k in range(30)], pixels(30))
        job = {"pasta": str(self.exame), "parado": False, "v": "t", "raiz": str(self.exame)}
        with patch.object(radai_varrer, "contar_arquivo", lambda j: None), \
                patch.object(radai_varrer, "publicar_linhas", lambda j, f: None):
            radai_batch._lote_iniciar(job)
            radai_batch._lote_ler(job, str(self.exame), ["x.dcm"])
            linha, = radai_batch._lote_linhas(job)
            self.assertEqual(linha["recusa"], FRASE_DA_SUITE)
            self.assertFalse(linha.get("b"))
            series, _r = radai_batch._lote_fechar(job)
        self.assertEqual([s.get("recusa") for s in series], [FRASE_DA_SUITE])

    def vigia(self):
        import radai_watcher as W
        dito, avisos = [], []
        for nome, valor in (("DAYS_BACK", 0), ("MIN_SLICES", 20), ("MODALITIES", {"CT", "MR"}),
                            ("CACHE_DIR", self.base / "vigia"),
                            ("_ARQUIVOS_UNICOS_AVISADOS", set()), ("wlog", dito.append),
                            ("notificar", lambda *a: avisos.append(a))):
            if hasattr(W, nome) or nome.startswith("_"):
                ajuste = patch.object(W, nome, valor, create=True)
                ajuste.start()
                self.addCleanup(ajuste.stop)
        (self.base / "vigia").mkdir(exist_ok=True)
        return W, dito, avisos

    def test_vigia_registra_e_avisa_uma_vez(self):
        W, dito, avisos = self.vigia()
        gravar_unico(self.exame / "x.dcm", [quadro(k, pilha=1) for k in range(30)], pixels(30))
        partes = W._ler_partes_da_pasta(str(self.exame), ["x.dcm"], None)
        series = {}
        W._somar_partes(series, str(self.exame), partes)
        for _volta in range(2):
            self.assertEqual(W._series_completas(series), {})
        self.assertEqual(len([x for x in dito if FRASE_DA_SUITE in x]), 1)
        self.assertEqual(avisos, [("titulo_erro", "arquivo_unico", next(iter(series))[-8:])])
        self.assertFalse([x for x in dito if "MQ-1" in x or "Sintetico" in x])

    def test_vigia_nao_avisa_por_serie_comum(self):
        W, dito, avisos = self.vigia()
        series = {"1.2.3": {"uid": "1.2.3", "count": 5, "date": "20260101000000", "modality": "CT",
                            "dirs": {str(self.exame): 5}, "unicos": 0, "quadros": 0},
                  "1.2.4": {"uid": "1.2.4", "count": 40, "date": "20260101000000", "modality": "CT",
                            "dirs": {str(self.exame): 40}}}
        self.assertEqual(list(W._series_completas(series)), ["1.2.4"])
        self.assertEqual((dito, avisos), ([], []))

    def test_vigia_rele_pasta_do_indice_antigo(self):
        W, _dito, _avisos = self.vigia()
        self.assertTrue(W._indice_sem_quadros({"1": {"count": 1}}))
        self.assertFalse(W._indice_sem_quadros({"1": {"count": 1, "unicos": 0}}))
        self.assertFalse(W._indice_sem_quadros({"1": {"count": 40}}))

    def test_aviso_do_vigia_e_a_frase(self):
        import radai_notify
        import radai_phrases
        frase = radai_notify.FRASES["arquivo_unico"]
        self.assertEqual(frase, "Série …{0}: " + FRASE_DA_SUITE[0].lower() + FRASE_DA_SUITE[1:])
        for d in radai_phrases.construir().values():
            self.assertTrue(radai_phrases.normalizar(frase) in d)

    def test_editor_de_contorno_diz_para_abrir_no_dicombridge(self):
        import radai_contour_edit as E
        from radai_contour_edit_i18n import ERRORS, LANGUAGES
        gravar_unico(self.exame / "x.dcm", [quadro(k, pilha=1) for k in range(30)], pixels(30))
        with self.assertRaises(E.EditError) as erro:
            E.load_geometry([self.exame / "x.dcm"], "1.2.3")
        self.assertEqual(erro.exception.code, "SINGLE_FILE_SERIES")
        self.assertEqual(set(ERRORS["SINGLE_FILE_SERIES"]), set(LANGUAGES))

    def test_contorno_na_serie_separada_vai_e_volta(self):
        import radai_contour_edit as E
        import radai_dicom
        import radai_multiquadro
        gravar_unico(self.exame / "x.dcm", [quadro(k, pilha=1) for k in range(12)],
                     pixels(12, 32, 40))
        s, = radai_multiquadro.separar_varredura(radai_dicom.varrer(str(self.exame)))["series"]
        self.addCleanup(radai_multiquadro.esquecer)
        arquivos = [Path(a["caminho"]) for a in s["arquivos"]]
        sessao = E.Session(arquivos[0].parent, s["uid"], arquivos)
        sessao.new_roi("TESTE_ai", [200, 40, 40])
        numero, = sessao.rois
        mascara = np.zeros(sessao.geo["volume"].shape, bool)
        mascara[3:8, 8:20, 10:26] = True
        sessao.masks[numero] = mascara.copy()
        sessao.dirty.add(numero)
        sessao.save()
        gravado = [p for p in arquivos[0].parent.iterdir() if p.name.startswith("RS_")]
        self.assertEqual(len(gravado), 1)
        ds = pydicom.dcmread(str(gravado[0]))
        citados = {str(c.ContourImageSequence[0].ReferencedSOPInstanceUID)
                   for c in ds.ROIContourSequence[0].ContourSequence}
        self.assertLessEqual(citados, {a["sop"] for a in s["arquivos"]})
        self.assertEqual(len(citados), 5)
        origem = pydicom.dcmread(str(self.exame / "x.dcm"), stop_before_pixels=True)
        self.assertEqual(ds.StudyInstanceUID, origem.StudyInstanceUID)
        volta = E.Session(arquivos[0].parent, s["uid"], arquivos)
        volta.import_rs(next(iter(volta.rs_files)))
        np.testing.assert_array_equal(volta.mask(next(iter(volta.rois))), mascara)

    def test_frases_nas_doze_linguas(self):
        import radai_multiquadro as M
        import radai_phrases
        lexico = radai_phrases.construir()
        self.assertEqual(len(lexico), 11)
        for frase in M.FRASES:
            for lingua, d in lexico.items():
                self.assertTrue(radai_phrases.normalizar(frase) in d, (lingua, frase))


if __name__ == "__main__":
    unittest.main()
