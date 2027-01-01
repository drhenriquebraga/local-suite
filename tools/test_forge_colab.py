"""O caderno do Colab que leva as bases públicas ao Drive, com bases inventadas e sem rede: formato, retomada, disco, cota, licença e índice."""
import sys
sys.stdout.reconfigure(encoding="utf-8")

import ast
import contextlib
import csv
import errno
import gzip
import hashlib
import io
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
import types
import unittest
import urllib.error
import urllib.parse
import zipfile
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import nibabel as nib
import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian

RAIZ = Path(__file__).resolve().parents[1]
COLAB = RAIZ / "forge/treino/colab"
if not COLAB.is_dir():
    raise unittest.SkipTest("o caderno do Colab mora só na oficina")
APP = RAIZ / "forge/app"
sys.path[:0] = [str(COLAB), str(APP)]

import baixar_bases as C
import caderno
import montar_ferramentas
import forge_acervo
import forge_anatomia as A
import forge_baixar as B
import forge_dicom
import forge_servidor as S
from forge_integridade import licenca_publica

AFF = np.diag([-1.5, -1.5, 3.0, 1.0])
AFF[:3, 3] = 20, 30, -40
FORMA = (14, 12, 8)
CC3, CC4 = "Creative Commons Attribution 3.0 Unported License", "Creative Commons Attribution 4.0 International License"
NC = "Creative Commons Attribution-NonCommercial 3.0 Unported License"
FIGADO, LESAO = np.zeros(FORMA, bool), np.zeros(FORMA, bool)
FIGADO[2:9, 3:9, 1:6], LESAO[4:6, 4:6, 2:4] = True, True
Uso = namedtuple("Uso", "total used free")


class Queda(BaseException):
    """A máquina do Colab sumiu: nada do que viria depois acontece."""


def tc(semente):
    v = np.random.default_rng(semente).integers(-100, 200, FORMA).astype(np.int16)
    v[:, :2] = -1000
    v[:2] = -1000
    return v


def nii(arr, aff=AFF):
    return gzip.compress(nib.Nifti1Image(arr, aff).to_bytes(), mtime=0)


def mapa(vazio=False):
    m = np.zeros(FORMA, np.uint8)
    if not vazio:
        m[FIGADO], m[LESAO] = 1, 2
    return m




def tar_do_decathlon():
    arqs = {"dataset.json": json.dumps(dict(labels={"0": "background", "1": "liver", "2": "lesao"}, modality={"0": "CT"})).encode()}
    for n in range(1, 6):
        arqs[f"imagesTr/falsa_{n:03}.nii.gz"] = nii(tc(n))
        arqs[f"labelsTr/falsa_{n:03}.nii.gz"] = nii(mapa())
    arqs["imagesTs/falsa_101.nii.gz"] = nii(tc(101))
    f = io.BytesIO()
    with tarfile.open(fileobj=f, mode="w") as t:
        for nome, dados in arqs.items():
            for n, d in ((nome.rpartition("/")[0] + "/._" + nome.rpartition("/")[2], b"oculto do macOS"), (nome, dados)):
                m = tarfile.TarInfo("Task99_Falsa/" + n.lstrip("/"))
                m.size = len(d)
                t.addfile(m, io.BytesIO(d))
    return f.getvalue()


def zip_do_zenodo():
    """Pastas por caso, com máscara que se sobrepõe, um membro sem compressão e o caso de licença restrita que a Forja não extrai."""
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("atlas/LEIAME.txt", "nada")
        for n, cid in enumerate(("BOM-1", "BOM-2", "RUIM-1")):
            z.writestr(zipfile.ZipInfo(f"atlas/{cid}/IMAGES/CT.nii.gz"), nii(tc(20 + n)))
            z.writestr(f"atlas/{cid}/STRUCTURES/liver.nii.gz", nii(FIGADO.astype(np.uint8)))
            z.writestr(f"atlas/{cid}/STRUCTURES/lesao.nii.gz", nii(LESAO.astype(np.uint8)))
    return f.getvalue()


def zip_do_totalsegmentator():
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("meta.csv", "﻿image_id;age;gender;study_type;split\n" + "".join(f"s{n:04};60;m;ct abdomen;train\n" for n in range(3)))
        for n in range(3):
            z.writestr(f"s{n:04}/ct.nii.gz", nii(tc(40 + n)))
            for nome, m in dict(liver=FIGADO, aorta=LESAO, spleen=LESAO & False).items():
                z.writestr(f"s{n:04}/segmentations/{nome}.nii.gz", nii(m.astype(np.uint8)))
    return f.getvalue()


def dicom(modalidade, uid, **campos):
    ds = Dataset()
    ds.file_meta = FileMetaDataset()
    ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds.file_meta.MediaStorageSOPClassUID = ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.2"
    ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID = uid
    ds.Modality = modalidade
    for k, v in campos.items():
        setattr(ds, k, v)
    f = io.BytesIO()
    pydicom.dcmwrite(f, ds, enforce_file_format=True)
    return f.getvalue()


def seq(**campos):
    ds = Dataset()
    for k, v in campos.items():
        setattr(ds, k, v)
    return ds


GRADE = dict(ImageOrientationPatient=[1, 0, 0, 0, 1, 0], PixelSpacing=[1.5, 1.5])


def serie_tc(estudo, serie, semente):
    """A TC falsa em DICOM: 8 cortes de 12 x 14, na mesma grade do volume."""
    v = tc(semente)
    return {f"{serie}.{k}": dicom("CT", f"{serie}.{k}", StudyInstanceUID=estudo, SeriesInstanceUID=serie, FrameOfReferenceUID=serie + ".9", SeriesNumber=int(serie[-1]),
                                  ImagePositionPatient=[-20.0, -30.0, -40.0 + 3 * k], SliceThickness=3, Rows=12, Columns=14, BitsAllocated=16, BitsStored=16, HighBit=15,
                                  PixelRepresentation=0, SamplesPerPixel=1, PhotometricInterpretation="MONOCHROME2", RescaleSlope=1, RescaleIntercept=-1024,
                                  PixelData=(v[:, :, k].T + 1024).astype("<u2").tobytes(), **GRADE) for k in range(8)}


def seg(estudo, serie, citadas=None):
    """O SEG de um quadro por corte, com a referência à série inteira no grupo comum a todos os quadros."""
    fontes = [seq(ReferencedSOPClassUID="1.2.840.10008.5.1.4.1.1.2", ReferencedSOPInstanceUID=u) for u in citadas or [f"{serie}.{k}" for k in range(8)]]
    quadros = np.packbits(FIGADO.transpose(2, 1, 0).ravel(), bitorder="little").tobytes()
    return {"1": dicom("SEG", serie + ".77", StudyInstanceUID=estudo, SeriesInstanceUID=serie + ".7", FrameOfReferenceUID=serie + ".9", SegmentationType="BINARY",
                       Rows=12, Columns=14, NumberOfFrames=8, BitsAllocated=1, BitsStored=1, HighBit=0, PixelRepresentation=0, SamplesPerPixel=1, PhotometricInterpretation="MONOCHROME2",
                       ReferencedSeriesSequence=[seq(SeriesInstanceUID=serie)], SegmentSequence=[seq(SegmentNumber=1, SegmentLabel="liver")],
                       SharedFunctionalGroupsSequence=[seq(PixelMeasuresSequence=[seq(PixelSpacing=[1.5, 1.5])], SegmentIdentificationSequence=[seq(ReferencedSegmentNumber=1)],
                                                           PlaneOrientationSequence=[seq(ImageOrientationPatient=[1, 0, 0, 0, 1, 0])],
                                                           DerivationImageSequence=[seq(SourceImageSequence=fontes)])],
                       PerFrameFunctionalGroupsSequence=[seq(PlanePositionSequence=[seq(ImagePositionPatient=[-20.0, -30.0, -40.0 + 3 * k])]) for k in range(8)], PixelData=quadros)}


def rtstruct(estudo, serie):
    pontos = [-20 + 1.5 * 3, -30 + 1.5 * 4, -34.0, -20 + 1.5 * 8, -30 + 1.5 * 4, -34.0, -20 + 1.5 * 8, -30 + 1.5 * 9, -34.0, -20 + 1.5 * 3, -30 + 1.5 * 9, -34.0]
    return {"1": dicom("RTSTRUCT", serie + ".88", StudyInstanceUID=estudo, SeriesInstanceUID=serie + ".8",
                       ReferencedFrameOfReferenceSequence=[seq(FrameOfReferenceUID=serie + ".9", RTReferencedStudySequence=[
                           seq(RTReferencedSeriesSequence=[seq(SeriesInstanceUID=serie)])])],
                       StructureSetROISequence=[seq(ROINumber=1, ROIName="GTV 1", ReferencedFrameOfReferenceUID=serie + ".9")],
                       ROIContourSequence=[seq(ReferencedROINumber=1, ContourSequence=[seq(ContourGeometricType="CLOSED_PLANAR", NumberOfContourPoints=4, ContourData=pontos)])])}


class Rede:
    """Responde por faixa como as fontes de verdade, anota cada pedido e falha quando o teste manda.

    No TCIA de mentira há uma pessoa com dois estudos, outra com um e uma terceira com licença que não serve."""

    def __init__(self):
        self.pedidos, self.dados, self.antes, self.por_faixa, self.listando = [], [], lambda *_a: None, True, False
        self.arqs = {"https://s3/falsa.tar": tar_do_decathlon(), "https://z/pastas.zip": zip_do_zenodo(), "https://z/ts.zip": zip_do_totalsegmentator(), "https://z/leia.csv": b"a;b"}
        for reg, nome in (("11", "pastas"), ("22", "ts")):
            d = self.arqs[f"https://z/{nome}.zip"]
            self.arqs[f"https://zenodo.org/api/records/{reg}"] = json.dumps(dict(files=[
                dict(key="leia.csv", size=3, checksum="md5:" + hashlib.md5(b"a;b").hexdigest(), links=dict(self="https://z/leia.csv")),
                dict(key=f"{nome}.zip", size=len(d), checksum="md5:" + hashlib.md5(d).hexdigest(), links=dict(self=f"https://z/{nome}.zip"))])).encode()
        self.series = []
        for pessoa, estudo, semente, desenho, licenca in (("P-1", "1.1", 61, seg, CC3), ("P-1", "1.2", 62, rtstruct, CC4), ("P-2", "2.1", 63, seg, CC4), ("P-3", "3.1", 64, seg, NC)):
            serie = estudo + ".5"
            for uid, mod, partes in ((serie, "CT", serie_tc(estudo, serie, semente)), (serie + (".7" if desenho is seg else ".8"), "SEG" if desenho is seg else "RTSTRUCT", desenho(estudo, serie))):
                z = io.BytesIO()
                with zipfile.ZipFile(z, "w") as f:
                    f.writestr("LICENSE", licenca)
                    for n, d in partes.items():
                        f.writestr(n + ".dcm", d)
                self.arqs[f"{B.NBIA}/getImage?SeriesInstanceUID={uid}"] = z.getvalue()
                self.series.append(dict(SeriesInstanceUID=uid, StudyInstanceUID=estudo, PatientID=pessoa, Modality=mod, LicenseName=licenca, FileSize=len(z.getvalue()), SeriesNumber=int(estudo[-1])))
        self.arqs[f"{B.NBIA}/getSeries?Collection=Falsa"] = json.dumps(self.series).encode()

    def pedir(self, url, inicio=0, tempo=60, fim=""):
        self.pedidos.append((url, inicio, fim))
        if not self.listando:
            self.dados.append((url, inicio, fim))
        r = self.antes(url, inicio, fim)
        if r is not None:
            return r
        d, faixa = self.arqs[url], (inicio or fim != "") and self.por_faixa
        return self.resposta(d[inicio:fim + 1 if fim != "" else None] if faixa else d, 206 if faixa else 200)

    @staticmethod
    def resposta(dados, status=206):
        r = io.BytesIO(dados)
        r.status = status
        return r

    def bases(self):
        comum = dict(licenca="CC BY 4.0", classe_licenca="aberta", regiao=["abdome"], modalidade=["TC"], pasta_caso="{id}", atribuicao="Inventada.", fonte="https://exemplo")
        n = {k: len(v) for k, v in self.arqs.items()}
        t = sum(s["FileSize"] for s in self.series)
        return [
            dict(comum, id="decathlon", nome="Decathlon falso", tipo="http", formato="nnunet", marca="dataset.json", casos=5, tamanho_download=n["https://s3/falsa.tar"], tamanho_disco=1,
                 arquivos=[dict(url="https://s3/falsa.tar", nome="falsa.tar", tamanho=n["https://s3/falsa.tar"])]),
            dict(comum, id="pastas", nome="Pastas", tipo="zenodo", registro="11", formato="pastas", extrair_so=["atlas/BOM-*"], raiz_rel="atlas", tc="{id}/IMAGES/CT.nii.gz",
                 estruturas="{id}/STRUCTURES", casos=2, tamanho_download=n["https://z/pastas.zip"], tamanho_disco=1),
            dict(comum, id="ts", nome="TS falso", tipo="zenodo", registro="22", formato="totalsegmentator", marca="meta.csv", tc="{id}/ct.nii.gz", casos=3, tamanho_download=n["https://z/ts.zip"], tamanho_disco=1),
            dict(comum, id="colecao", nome="Coleção", tipo="tcia", colecao="Falsa", imagem=["CT"], formato="pastas", tc="{id}/imagem.nii.gz", estruturas="{id}/estruturas", casos=3,
                 tamanho_download=t, tamanho_disco=t // 2),
            dict(comum, id="paga", nome="Restrita", tipo="zenodo", registro="33", formato="pastas", licenca="CC BY-NC 4.0", casos=1, tamanho_download=9, tamanho_disco=9),
            dict(comum, id="com_conta", nome="Com conta", tipo="manual", formato="lista", casos=9, tamanho_download=None, tamanho_disco=None)]


class Base(unittest.TestCase):
    BASES = ("decathlon", "pastas", "ts", "colecao")

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.d = Path(self._t.name).resolve()
        self.rede, self.forja = Rede(), self.d / "THE FORGE"
        self.fontes = self.d / "fontes.json"
        self.fontes.write_text(json.dumps(dict(fontes=self.rede.bases()), ensure_ascii=False), encoding="utf-8")
        self.novo_destino(self.forja)
        self.membros = C.membros

        def listar(arq):
            self.rede.listando = True
            try:
                return self.membros(arq)
            finally:
                self.rede.listando = False
        for alvo, nome, valor in ((B, "pedir", self.rede.pedir), (C, "membros", listar), (C, "ESPERAS", (0, 0, 0)), (C, "GRUPO_CASOS", 2), (B.time, "sleep", lambda _s: None),
                                  (forge_acervo, "ProcessPoolExecutor", ThreadPoolExecutor), (C.shutil, "disk_usage", lambda _p: Uso(9e11, 1e11, 8e11))):
            p = patch.object(alvo, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        p = patch("concurrent.futures.ProcessPoolExecutor", ThreadPoolExecutor)
        p.start()
        self.addCleanup(p.stop)

    def novo_destino(self, pasta):
        (pasta / "INDICE").mkdir(parents=True)
        S.gravar_json(pasta / "INDICE/orgaos.json", {"5": dict(chave="liver", nome="Fígado", grupo="Abdome", cor="#aa5533"), "52": dict(chave="aorta", nome="Aorta", grupo="Vasos", cor="#cc0000")})
        return pasta

    def rodar(self, *args, destino=None, bases=("todas",)):
        """(código de saída, texto da tela)."""
        tela = io.StringIO()
        tela.reconfigure = lambda **_k: None
        with contextlib.redirect_stdout(tela):
            try:
                codigo = C.main(["--destino", str(destino or self.forja), "--trabalho", str(self.d / "dados"), "--fontes", str(self.fontes), "--processos", "0", "--bases", *bases, *args])
            finally:
                self.tela = tela.getvalue()
        return codigo, self.tela

    def registro(self, base, destino=None):
        return S.ler_json((destino or self.forja) / "INDICE/bases" / f"{base}.json")

    def arvore(self, destino=None):
        """{arquivo: conteúdo} do que foi para o Drive, sem os provisórios nem o que muda com a hora."""
        destino = destino or self.forja
        saida = {p.relative_to(destino).as_posix(): p.read_bytes() for p in (destino / "CASOS").rglob("*") if p.is_file()} if (destino / "CASOS").is_dir() else {}
        for b in self.BASES:
            reg = self.registro(b, destino)
            if reg:
                saida[b] = {k: sorted(reg[k]) if k in ("feitos", "falhas") else reg[k] for k in ("estado", "casos", "colunas", "feitos", "falhas", "uids", "recusadas", "refazer")}
        return saida

    def inteira(self):
        """O que uma rodada sem queda nenhuma deixa."""
        destino, pedidos = self.novo_destino(self.d / "referencia"), len(self.rede.pedidos)
        self.assertEqual(self.rodar(destino=destino)[0], C.PRONTO, self.tela)
        del self.rede.pedidos[pedidos:]
        shutil.rmtree(self.d / "dados")
        return self.arvore(destino)

    def faixas_dos(self, base, cids):
        """(url, de, até) dos bytes de cada caso na fonte, para saber se um deles foi pedido de novo."""
        url = dict(decathlon="https://s3/falsa.tar", pastas="https://z/pastas.zip", ts="https://z/ts.zip")[base]
        f = next(x for x in self.rede.bases() if x["id"] == base)
        with patch.object(C, "ler", lambda arq, inicio, n, x: x.write(self.rede.arqs[url][inicio:inicio + n])):
            ms, _ = C.raiz_da_base(f, self.membros(dict(url=url, nome=url.rpartition("/")[2], tamanho=len(self.rede.arqs[url]))))
            casos = C.casos_da_base(f, ms, b"{}")
        return [(url, m.inicio, m.fim) for c in cids for m in casos[c]]


class Formato(Base):
    def test_cada_tc_fica_no_formato_da_forja(self):
        codigo, tela = self.rodar()
        self.assertEqual(codigo, C.PRONTO, tela)
        casos = {p.relative_to(self.forja / "CASOS").as_posix() for p in (self.forja / "CASOS").glob("*/*")}
        self.assertEqual(casos, {*(f"decathlon/falsa_{n:03}" for n in (1, 2, 3, 4, 5, 101)), "pastas/BOM-1", "pastas/BOM-2", *(f"ts/s{n:04}" for n in range(3)), "colecao/P-1", "colecao/P-1_s2", "colecao/P-2"})
        for onde, semente, marcas in (("decathlon/falsa_002", 2, dict(liver=FIGADO & ~LESAO, lesao=LESAO)), ("pastas/BOM-1", 20, dict(liver=FIGADO, lesao=LESAO)),
                                      ("ts/s0001", 41, dict(liver=FIGADO, aorta=LESAO)), ("colecao/P-1", 61, dict(liver=FIGADO)), ("colecao/P-2", 63, dict(liver=FIGADO))):
            pasta = self.forja / "CASOS" / onde
            img, p = nib.load(str(pasta / "tc.nii.gz")), S.ler_json(pasta / "publicadas.json")
            np.testing.assert_array_equal(np.asarray(img.dataobj), tc(semente), onde)
            np.testing.assert_allclose(img.affine, AFF)
            self.assertEqual(set(p["estruturas"]), set(marcas), onde)
            for nome, m in marcas.items():
                r = p["estruturas"][nome]
                mapa_ = nib.load(str(pasta / r["mapa"]))
                np.testing.assert_array_equal(np.asarray(mapa_.dataobj) == r["valor"], m, f"{onde} {nome}")
                np.testing.assert_allclose(mapa_.affine, AFF)
            np.testing.assert_array_equal(np.asarray(nib.load(str(pasta / "orgaos.nii.gz")).dataobj) == 5, marcas["liver"] if "aorta" not in marcas else FIGADO & ~LESAO)
        self.assertEqual({p.name for p in (self.forja / "CASOS/decathlon/falsa_101").iterdir()}, {"tc.nii.gz"}, "a imagem sem rótulo vai só com a TC")
        self.assertFalse(list(self.forja.rglob(S.EM_ESCRITA + "*")))
        self.assertFalse([p for p in (self.d / "dados").iterdir() if p.is_dir()], "o disco da máquina fica limpo")

    def test_o_drive_fica_igual_ao_que_a_forja_copia(self):
        """A mesma base baixada, indexada e copiada pela Forja no computador dá os mesmos arquivos, byte a byte."""
        self.rodar(bases=("decathlon", "pastas"))
        dados, destino = self.d / "computador", self.novo_destino(self.d / "outra")
        S.gravar_json(dados / "derivados/orgaos.json", S.ler_json(self.forja / "INDICE/orgaos.json"))
        for base in ("decathlon", "pastas"):
            with contextlib.redirect_stdout(io.StringIO()):
                f = next(x for x in self.rede.bases() if x["id"] == base)
                B.baixar(types.SimpleNamespace(dados=dados, manter_dicom=False, manter_zip=False, limite=0, sem_indice=True), [(f, B.planejar(f))], dados / "acervo/imagens")
        with contextlib.redirect_stdout(io.StringIO()):
            forge_acervo.indexar(types.SimpleNamespace(dados=dados, acervo=[], limite=0, processos=1))
        self.assertEqual(A.publicadas(dados, 1, avisar=lambda _t: None)[1], [])
        A.copiar(dados, destino, folga_gb=0, avisar=lambda _t: None)
        do_colab, da_forja = ({p.relative_to(x).as_posix(): p.read_bytes() for p in (x / "CASOS").rglob("*") if p.is_file()} for x in (self.forja, destino))
        self.assertEqual(len(do_colab), 5 * 4 + 1 + 2 * 5)
        self.assertEqual(do_colab, da_forja)

    def test_registro_da_base(self):
        self.rodar()
        reg = self.registro("colecao")
        self.assertEqual((reg["estado"], reg["recusadas"], sorted(reg["casos"]), reg["uids"]), ("completa", 2, ["P-1", "P-1_s2", "P-2"], {"1.1.5": "P-1", "1.2.5": "P-1_s2", "2.1.5": "P-2"}))
        n = reg["numeros"]
        self.assertEqual((n["casos"], n["com_estruturas"], n["estruturas"], n["series_recusadas_pela_licenca"]), (3, 3, 3, 2))
        self.assertEqual(n["bytes"], sum(p.stat().st_size for p in (self.forja / "CASOS/colecao").rglob("*") if p.is_file()))
        self.assertIn("2 séries recusadas por licença que não permite uso comercial", self.tela)
        self.assertFalse([u for u, *_ in self.rede.pedidos if "3.1" in u], "a série recusada nem é pedida")

    def test_a_estrutura_que_nao_converte_vira_aviso(self):
        """O SEG que cita uma imagem de fora: a TC vai, a máscara não, o motivo fica no registro e o estudo não desce outra vez."""
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("1.dcm", seg("2.1", "2.1.5", ["8.8.8"])["1"])
        self.rede.arqs[f"{B.NBIA}/getImage?SeriesInstanceUID=2.1.5.7"] = z.getvalue()
        codigo, tela = self.rodar(bases=("colecao",))
        reg = self.registro("colecao")
        self.assertEqual((codigo, reg["estado"], sorted(reg["casos"]["P-2"]["arquivos"])), (C.PRONTO, "completa", ["tc.nii.gz"]), tela)
        self.assertRegex(" ".join(reg["falhas"]), "^P-2: .*Instância de referência")
        self.assertEqual(sum(u.endswith("=2.1.5") for u, *_ in self.rede.pedidos), 1)

    def test_um_caso_de_teste_por_base(self):
        codigo, tela = self.rodar("--limite", "1")
        self.assertEqual((codigo, len(list((self.forja / "CASOS").glob("*/*")))), (C.PRONTO, 4), tela)
        self.assertEqual({self.registro(b)["estado"] for b in self.BASES}, {"parcial"})
        self.assertEqual(self.rodar()[0], C.PRONTO)
        self.assertEqual({k: v for k, v in self.arvore().items()}, self.inteira())

    def test_dois_processos_de_verdade(self):
        """A mesma base em dois processos à parte, pelo comando, com a fonte servida de um arquivo do disco."""
        tar = self.d / "falsa.tar"
        tar.write_bytes(self.rede.arqs["https://s3/falsa.tar"])
        fontes = B.ler_json(self.fontes)
        fontes["fontes"][0]["arquivos"][0]["local"] = str(tar)
        self.fontes.write_text(json.dumps(fontes), encoding="utf-8")
        r = subprocess.run([sys.executable, "-W", "ignore", "-B", str(COLAB / "baixar_bases.py"), "--destino", str(self.forja), "--trabalho", str(self.d / "dados"), "--fontes", str(self.fontes),
                            "--processos", "2", "--bases", "decathlon"], capture_output=True, text=True, encoding="utf-8", timeout=600)
        self.assertEqual(r.returncode, C.PRONTO, r.stdout + r.stderr)
        destino = self.novo_destino(self.d / "em_linha")
        self.rodar(destino=destino, bases=("decathlon",))
        self.assertEqual(self.arvore(), self.arvore(destino) | {"decathlon": self.arvore()["decathlon"]})
        self.assertEqual(self.registro("decathlon")["casos"], {c: dict(v, de=c) for c, v in self.registro("decathlon", destino)["casos"].items()})


class Retomada(Base):
    referencia = None

    def cair(self, alvo, nome, vez, antes=None):
        """Faz a função levar a máquina junto na enésima chamada."""
        original, n = getattr(alvo, nome), [0]

        def falha(*a, **k):
            n[0] += 1
            if n[0] == vez:
                if antes:
                    antes(*a)
                raise Queda()
            return original(*a, **k)
        return patch.object(alvo, nome, falha)

    def queda(self, fase):
        """Derrubado no meio da fase, o programa deixa guardado o que terminou, nada pela metade com nome definitivo, e a rodada seguinte leva só o resto."""
        referencia = Retomada.referencia = Retomada.referencia or self.inteira()
        pela_metade = lambda de, para: Path(para).write_bytes(Path(de).read_bytes()[:50])

        def so_o_anterior(destino, reg, *_a):
            arq = destino / "INDICE/bases" / f"{reg['base']}.json"
            arq.replace(arq.with_name(arq.name + ".anterior"))
        alvo, nome, vez, guardados, *antes = dict(
            lista=(C, "membros", 2, 2), baixando=(C, "ler", 9, 2), desempacotando=(C, "desempacotar", 14, 2), estudo=(B, "baixar_serie_tcia", 4, 12), convertendo=(forge_dicom, "converter_caso", 2, 12),
            indexando=(forge_acervo, "indexar", 3, 4), publicadas=(A, "publicadas", 5, 7), copiando=(C.shutil, "copyfile", 23, 2, pela_metade), registrando=(C, "gravar_registro", 4, 4, so_o_anterior))[fase]
        with patch.object(C, "VIZINHO", 0):
            with self.cair(alvo, nome, vez, *antes), self.assertRaises(Queda):
                self.rodar()
            shutil.rmtree(self.d / "dados", ignore_errors=True)
            for nome_, dados in self.arvore().items():
                if "/" in nome_ and S.EM_ESCRITA not in nome_:
                    self.assertEqual(dados, referencia[nome_], nome_)
            prontos = {b: list(C.abrir_registro(self.forja, dict(id=b, nome="", licenca=""))["casos"]) for b in self.BASES}
            self.assertEqual(sum(map(len, prontos.values())), guardados)
            uids = {u for u, c in (self.registro("colecao") or dict(uids={}))["uids"].items()}
            self.assertEqual(sorted(uids), ["1.1.5"] if guardados == 12 else [])
            del prontos["colecao"]
            self.rede.dados.clear()
            self.assertEqual(self.rodar()[0], C.PRONTO, self.tela)
        self.assertEqual(self.arvore(), referencia)
        self.assertFalse(list(self.forja.rglob(S.EM_ESCRITA + "*")))
        for base, cids in prontos.items():
            for url, de, ate in self.faixas_dos(base, cids):
                self.assertFalse([p for p in self.rede.dados if p[0] == url and p[1] < ate and p[2] >= de], "caso pronto baixado outra vez")
        self.assertFalse([u for u, *_ in self.rede.dados if u.rpartition("=")[2] in uids])

    def test_o_provisorio_da_queda_nao_fica(self):
        """A máquina que some no meio da cópia deixa o arquivo provisório no Drive: a rodada seguinte o tira."""
        pasta, bases = self.forja / "CASOS/decathlon/falsa_003", self.forja / "INDICE/bases"
        for p in (pasta / (S.EM_ESCRITA + "abc.gz"), bases / (S.EM_ESCRITA + "abc.json")):
            p.parent.mkdir(parents=True)
            p.write_bytes(b"pela metade")
        self.assertEqual(self.rodar(bases=("decathlon",))[0], C.PRONTO)
        self.assertFalse(list(self.forja.rglob(S.EM_ESCRITA + "*")))

    def test_o_caso_estragado_nao_segura_os_vizinhos(self):
        """Uma imagem de dois canais no meio de um grupo: os outros chegam, ela é tentada três vezes e fica anotada, e a base termina."""
        bom, ruim = nii(tc(2)), nii(np.zeros((*FORMA, 2), np.int16))
        tar = io.BytesIO()
        with tarfile.open(fileobj=io.BytesIO(self.rede.arqs["https://s3/falsa.tar"])) as de, tarfile.open(fileobj=tar, mode="w") as para:
            for m in de:
                dados = de.extractfile(m).read()
                if dados == bom:
                    dados, m.size = ruim, len(ruim)
                para.addfile(m, io.BytesIO(dados))
        self.rede.arqs["https://s3/falsa.tar"] = tar.getvalue()
        codigo, tela = self.rodar(bases=("decathlon",))
        reg = self.registro("decathlon")
        self.assertEqual((codigo, reg["estado"], sorted(reg["casos"])), (C.PRONTO, "completa", ["falsa_001", "falsa_003", "falsa_004", "falsa_005", "falsa_101"]), tela)
        self.assertEqual((reg["falhas"], reg["numeros"]["falhas"]), (["falsa_002: imagem com mais de um canal"], 1))
        (_, de, ate), *_ = self.faixas_dos("decathlon", ["falsa_002"])
        self.assertEqual(sum(p[1] < ate and p[2] >= de for p in self.rede.dados), C.VEZES)
        self.rede.pedidos.clear()
        self.assertEqual((self.rodar(bases=("decathlon",))[0], self.rede.pedidos), (C.PRONTO, []))

    def test_o_processo_derrubado_nao_vira_caso_feito(self):
        """A Forja anota como falha do caso o processo que o sistema encerrou: aqui o caso volta à fila."""
        indexar, vezes = forge_acervo.indexar, []

        def derrubado(a):
            vezes.append(1)
            indexar(a)
            if len(vezes) <= quantas:
                arq = a.dados / "acervo/indice.json"
                S.gravar_json(arq, dict(S.ler_json(arq), imagens=[], falhas=[dict(acervo="decathlon", id="falsa_001", erro="A process in the process pool was terminated abruptly while the future was running")]))
        for quantas, codigo, casos in ((99, C.INCOMPLETO, 0), (1, C.PRONTO, 6)):
            with patch.object(forge_acervo, "indexar", derrubado):
                self.assertEqual(self.rodar(bases=("decathlon",))[0], codigo, self.tela)
            reg = self.registro("decathlon")
            self.assertEqual((len(reg["casos"]), len(reg["feitos"]), reg["falhas"]), (casos, casos, []))
            self.assertIn("A memória desta máquina não bastou", self.tela)
            vezes.clear()

    def test_o_que_nao_subiu_volta_a_fila(self):
        referencia = self.inteira()
        self.rodar()
        (self.forja / "CASOS/decathlon/falsa_003/tc.nii.gz").unlink()
        (self.forja / "CASOS/pastas/BOM-2/publicadas.nii.gz").write_bytes(b"")
        shutil.rmtree(self.forja / "CASOS/colecao/P-1_s2")
        self.rede.pedidos.clear()
        codigo, tela = self.rodar()
        self.assertEqual((codigo, tela.count("não chegou ao Drive da última vez")), (C.PRONTO, 3), tela)
        self.assertEqual(self.arvore(), referencia)
        self.assertEqual({u.rpartition("=")[2] for u, *_ in self.rede.pedidos if "getImage" in u}, {"1.2.5", "1.2.5.8"}, "só o estudo que faltava")
        self.rede.pedidos.clear()
        self.assertEqual((self.rodar()[0], self.rede.pedidos), (C.PRONTO, []), "tudo pronto, nada é pedido à fonte")

    def test_o_mapa_do_medico_e_a_anatomia_ficam(self):
        self.rodar(bases=("pastas",))
        pasta = self.forja / "CASOS/pastas/BOM-1"
        (pasta / "orgaos.nii.gz").write_bytes(b"corrigido pelo medico")
        (pasta / "anatomia").mkdir()
        (pasta / "anatomia/ctv.nii.gz").write_bytes(b"desenho")
        self.assertIn("já está completa", self.rodar(bases=("pastas",))[1])
        (pasta / "tc.nii.gz").unlink()
        self.assertEqual(self.rodar(bases=("pastas",))[0], C.PRONTO)
        self.assertTrue((pasta / "tc.nii.gz").is_file())
        self.assertEqual(((pasta / "orgaos.nii.gz").read_bytes(), (pasta / "anatomia/ctv.nii.gz").read_bytes()), (b"corrigido pelo medico", b"desenho"))

    def test_registro_estragado_usa_o_anterior(self):
        self.rodar(bases=("decathlon",))
        arq = self.forja / "INDICE/bases/decathlon.json"
        for estrago in (lambda: arq.write_text("{", encoding="utf-8"), arq.unlink):
            estrago()
            self.rede.dados.clear()
            self.assertEqual(self.rodar(bases=("decathlon",))[0], C.PRONTO)
            self.assertEqual((len(self.registro("decathlon")["casos"]), self.registro("decathlon")["estado"]), (6, "completa"))
            self.assertEqual(len(self.rede.dados), 1, "só o dataset.json: nenhum caso desce de novo")

    def test_a_leitura_que_falha_nao_faz_descer_de_novo(self):
        """Erro de leitura do Drive não é arquivo que falta: a fonte não é procurada e o registro fica como estava."""
        self.rodar(bases=("decathlon",))
        antes, ler, listar = self.arvore(), S.ler_json, C.os.scandir

        def falha(original, onde):
            def f(p=".", *a):
                if onde in Path(p).parts:
                    raise OSError(errno.EIO, "Input/output error")
                return original(p, *a)
            return f
        for alvo, nome, valor, esperado, texto in ((S, "ler_json", falha(ler, "bases"), C.INCOMPLETO, r"decathlon: não deu para continuar agora\. \[Errno 5\]"),
                                                   (C.os, "scandir", falha(listar, "decathlon"), C.PRONTO, "decathlon: já está completa")):
            self.rede.pedidos.clear()
            with patch.object(alvo, nome, valor):
                codigo, tela = self.rodar(bases=("decathlon",))
                self.assertRegex(self.rodar("--resumo", bases=("decathlon",))[1], r"não respondeu agora\. \[Errno 5\]" if nome == "ler_json" else "1 de 1 bases completas")
            self.assertEqual((codigo, self.rede.pedidos), (esperado, []), tela)
            self.assertRegex(tela, texto)
            self.assertEqual(self.arvore(), antes)

    def test_a_copia_que_chega_menor_e_refeita(self):
        """O Drive que grava menos do que recebeu, sem avisar: o arquivo curto nunca fica com o nome definitivo."""
        copiar, curtas = shutil.copyfile, []

        def copyfile(de, para, *a):
            copiar(de, para)
            if S.EM_ESCRITA in str(para) and len(curtas) < 2:
                curtas.append(para)
                Path(para).write_bytes(Path(para).read_bytes()[:-1])
        referencia = self.inteira()
        with patch.object(C.shutil, "copyfile", copyfile):
            codigo, tela = self.rodar(bases=("decathlon",))
        self.assertEqual((codigo, len(curtas)), (C.PRONTO, 2), tela)
        self.assertEqual({k: v for k, v in self.arvore().items() if k.startswith("CASOS/decathlon")}, {k: v for k, v in referencia.items() if k.startswith("CASOS/decathlon")})

    def test_o_nome_do_segundo_estudo_nao_muda_com_a_queda(self):
        """A mesma pessoa em dois estudos: se a rede falha no primeiro, o segundo não toma o nome dele."""
        referencia = self.inteira()
        self.rede.antes = lambda url, *_a: (_ for _ in ()).throw(urllib.error.URLError("caiu")) if url.endswith("=1.1.5.7") else None
        codigo, tela = self.rodar(bases=("colecao",))
        self.assertEqual(codigo, C.INCOMPLETO, tela)
        self.assertNotIn("1.1.5", self.registro("colecao")["uids"])
        self.rede.antes = lambda *_a: None
        self.assertEqual(self.rodar(bases=("colecao",))[0], C.PRONTO)
        self.assertEqual(len(self.registro("colecao")["casos"]), len(referencia["colecao"]["casos"]))


for _fase in ("lista", "baixando", "desempacotando", "estudo", "convertendo", "indexando", "publicadas", "copiando", "registrando"):
    setattr(Retomada, f"test_a_queda_{_fase}", lambda self, fase=_fase: self.queda(fase))


class Fonte(Base):
    def test_a_conexao_que_cai_continua_do_mesmo_byte(self):
        d, f = self.rede.arqs["https://s3/falsa.tar"], io.BytesIO()
        self.rede.antes = lambda url, i, fim: self.rede.resposta(d[i:i + 100]) if len(self.rede.pedidos) < 3 else None
        C.faixa("https://s3/falsa.tar", 500, 1000, f)
        self.assertEqual((f.getvalue(), [p[1:] for p in self.rede.pedidos]), (d[500:1500], [(500, 1499), (600, 1499), (700, 1499)]))
        self.rede.antes = lambda *_a: self.rede.resposta(b"")
        with self.assertRaisesRegex(RuntimeError, "Sem acesso"):
            C.faixa("https://s3/falsa.tar", 0, 10, io.BytesIO())

    def test_fonte_que_so_entrega_inteiro(self):
        referencia, self.rede.por_faixa = self.inteira(), False
        codigo, tela = self.rodar()
        self.assertEqual(codigo, C.PRONTO, tela)
        self.assertEqual(self.arvore(), referencia)
        self.assertIn("só desce inteiro", tela)
        self.assertFalse((self.d / "dados" / C.INTEIRO).exists())

    def test_a_fonte_que_deixa_de_entregar_por_partes(self):
        """A lista veio por partes e os casos não: nenhum é dado por perdido, e a rodada seguinte baixa o arquivo inteiro."""
        referencia, self.rede.antes = self.inteira(), lambda *_a: setattr(self.rede, "por_faixa", self.rede.listando)
        self.assertEqual(self.rodar()[0], C.INCOMPLETO)
        self.assertEqual([(self.registro(b) or dict(feitos=[], falhas=[]))[k] for b in ("decathlon", "pastas", "ts") for k in ("feitos", "falhas")], [[]] * 6)
        self.rede.antes, self.rede.por_faixa = lambda *_a: None, False
        self.assertEqual(self.rodar()[0], C.PRONTO, self.tela)
        self.assertEqual(self.arvore(), referencia)

    def test_o_que_chega_diferente_e_recusado(self):
        """Um byte trocado na fonte: o caso não vai para o Drive, os vizinhos vão e o aviso fica no registro."""
        for url, base, cid in (("https://z/pastas.zip", "pastas", "BOM-1"), ("https://s3/falsa.tar", "decathlon", "falsa_001")):
            with self.subTest(base=base):
                _, de, ate = self.faixas_dos(base, [cid])[0]
                ruim = bytearray(self.rede.arqs[url])
                ruim[ate - 40] ^= 0xFF
                self.rede.arqs[url] = bytes(ruim)
                codigo, tela = self.rodar(bases=(base,))
                reg = self.registro(base)
                self.assertEqual((codigo, cid in reg["casos"], len(reg["falhas"])), (C.PRONTO, False, 1), tela)
                self.assertFalse((self.forja / "CASOS" / base / cid).exists())
                self.assertEqual(len(reg["casos"]), 1 if base == "pastas" else 5)

    def test_serie_cortada_no_meio_nao_passa_por_inteira(self):
        url, vezes = f"{B.NBIA}/getImage?SeriesInstanceUID=1.1.5", []
        cortes = [lambda d: d[:len(d) // 2], lambda d: d[:-30]]

        def antes(u, *_a):
            if u == url and len(vezes) < 2:
                vezes.append(1)
                return self.rede.resposta(cortes[len(vezes) - 1](self.rede.arqs[url]), 200)
        self.rede.antes = antes
        pasta = B.baixar_serie_tcia("1.1.5", self.d / "series")
        self.assertEqual((len(vezes), len(list(pasta.glob("*.dcm")))), (2, 8))
        d = self.rede.arqs[url.replace("1.1.5", "2.1.5")]
        meio = len(d) // 2
        self.rede.antes = lambda *_a: self.rede.resposta(d[:meio] + bytes([d[meio] ^ 255]) + d[meio + 1:], 200)
        with self.assertRaises(RuntimeError):
            B.baixar_serie_tcia("2.1.5", self.d / "series")
        self.rede.antes = lambda *_a: None
        self.assertEqual(len(list(B.baixar_serie_tcia("2.1.5", self.d / "series").glob("*.dcm"))), 8, "o que saiu do zip estragado passou por série inteira")

    def test_uma_base_fora_do_ar_nao_segura_as_outras(self):
        self.rede.antes = lambda url, *_a: (_ for _ in ()).throw(urllib.error.HTTPError(url, 503, "fora", {}, None)) if "s3" in url else None
        codigo, tela = self.rodar()
        self.assertEqual((codigo, self.registro("decathlon")), (C.INCOMPLETO, None), tela)
        self.assertEqual({self.registro(b)["estado"] for b in ("pastas", "ts", "colecao")}, {"completa"})
        self.assertIn("decathlon: não deu para continuar agora", tela)


class Limites(Base):
    def test_disco_da_maquina(self):
        with patch.object(C.shutil, "disk_usage", lambda _p: Uso(9e11, 9e11, 2e9)):
            codigo, tela = self.rodar(bases=("decathlon",))
        self.assertEqual((codigo, (self.forja / "CASOS").exists()), (C.SEM_DISCO, False))
        self.assertRegex(tela, r"Falta disco nesta máquina: são precisos 5,0 GB livres e faltam 3,0 GB")
        livres = iter([8e11] * 2 + [1e9] * 50)
        with patch.object(C.shutil, "disk_usage", lambda _p: Uso(9e11, 0, next(livres))):
            codigo, tela = self.rodar(bases=("decathlon",))
        self.assertEqual((codigo, len(self.registro("decathlon")["casos"])), (C.SEM_DISCO, 4), "o que terminou antes de faltar fica registrado")
        self.assertEqual(self.rodar()[0], C.PRONTO)

    def test_cota_do_drive(self):
        codigo, tela = self.rodar("--cota-livre-gb", "0.4", bases=("decathlon",))
        self.assertEqual((codigo, (self.forja / "CASOS").exists()), (C.SEM_COTA, False))
        self.assertRegex(tela, r"Falta espaço no Google Drive: decathlon ainda precisa de 0,0 MB|Falta espaço no Google Drive: decathlon ainda precisa de")
        self.assertRegex(tela, r"a conta tem 400,0 MB livres\. Faltam 600,\d MB\.")
        self.assertEqual(self.rodar("--cota-livre-gb", "2", bases=("decathlon",))[0], C.PRONTO)
        self.assertEqual(self.rodar("--cota-livre-gb", "0.4", bases=("decathlon",))[0], C.PRONTO, "base pronta não precisa de espaço")

    def test_a_cota_acaba_no_meio(self):
        n = sum(m.fim - m.inicio for m in C.membros(dict(url="https://s3/falsa.tar", nome="falsa.tar", tamanho=len(self.rede.arqs["https://s3/falsa.tar"]))))
        codigo, tela = self.rodar("--cota-livre-gb", f"{(1e9 + n + 200) / 1e9:.9f}", bases=("decathlon",))
        self.assertEqual(codigo, C.SEM_COTA, tela)
        self.assertGreaterEqual(len(self.registro("decathlon")["casos"]), 2)
        self.assertLess(len(self.registro("decathlon")["casos"]), 6)

    def test_o_drive_recusa_a_gravacao(self):
        copiar = shutil.copyfile
        for codigo_do_sistema, livre, sai, diz in ((errno.EDQUOT, 8e11, C.SEM_COTA, "a conta está sem espaço"), (errno.ENOSPC, 8e11, C.SEM_COTA, "a conta está sem espaço"),
                                                    (errno.ENOSPC, 1e9, C.SEM_DISCO, "O disco desta máquina encheu")):
            with self.subTest(codigo=codigo_do_sistema, livre=livre):
                espaco = [8e11]

                def copyfile(de, para, *a):
                    if S.EM_ESCRITA in str(para):
                        espaco[0] = livre
                        raise OSError(codigo_do_sistema, "recusado")
                    return copiar(de, para)
                with patch.object(C.shutil, "copyfile", copyfile), patch.object(C.shutil, "disk_usage", lambda _p: Uso(9e11, 0, espaco[0])):
                    codigo, tela = self.rodar(bases=("pastas",))
                self.assertEqual(codigo, sai, tela)
                self.assertIn(diz, tela)

    def test_a_pasta_do_drive_some(self):
        with patch.object(C, "montar", side_effect=OSError(107, "desligado")), patch.object(C.os.path, "isdir", side_effect=[True] + [False] * 9):
            codigo, tela = self.rodar(bases=("pastas",))
        self.assertEqual(codigo, C.SEM_DISCO)
        self.assertIn("deixou de responder", tela)
        with self.assertRaisesRegex(SystemExit, "Ligue o Google Drive"):
            self.rodar(destino=self.d / "nao_existe")

    def test_licenca_e_base_manual(self):
        codigo, tela = self.rodar(bases=("paga", "com_conta"))
        self.assertEqual((codigo, self.rede.pedidos, (self.forja / "CASOS").exists()), (C.PRONTO, [], False))
        self.assertIn("paga fica de fora: a licença CC BY-NC 4.0 não permite uso comercial", tela)
        self.assertRegex(tela, "com_conta fica de fora: .*conta e aceite dos termos")
        with self.assertRaisesRegex(SystemExit, "Não conheço inventada"):
            self.rodar(bases=("inventada",))
        self.assertTrue(licenca_publica(CC3) and licenca_publica(CC4))
        self.assertFalse(licenca_publica(NC))
        for f in B.ler_json(APP / "forge_fontes.json")["fontes"]:
            for texto in f.get("licenca_tcia", []):
                self.assertTrue(licenca_publica(texto), f"{f['id']}: {texto}")

    def test_o_que_o_computador_ja_tem_sobe_de_la(self):
        with open(self.forja / "INDICE/casos.csv", "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f, delimiter=";").writerows([["acervo", "caso"], ["ts", "s0000"], ["ts", "s0002"], ["pastas", "BOM-1"], ["pastas", "BOM-2"], ["colecao", "P-1"]])
        codigo, tela = self.rodar()
        self.assertEqual(codigo, C.PRONTO, tela)
        self.assertEqual([p.name for b in ("ts", "pastas", "colecao") for p in sorted((self.forja / f"CASOS/{b}").glob("*"))], ["s0001", "P-1_s2", "P-2"])
        self.assertIn("ts: 2 casos estão no computador do consultório e sobem de lá", tela)
        self.assertEqual((self.registro("ts")["numeros"]["no_computador"], self.registro("ts")["estado"]), (2, "completa"))
        self.assertFalse([u for u, *_ in self.rede.pedidos if u.endswith("=1.1.5")])

    def test_a_memoria_acaba(self):
        """O grupo que derruba o processo volta caso a caso, com um processo só. O que não cabe nem sozinho fica para a próxima vez, e os outros chegam."""
        original, processos = C.fazer, []

        def fazer(t):
            if "falsa_003" in t["chaves"]:
                raise C.BrokenProcessPool()
            return original(t)
        with patch.object(C, "fazer", fazer), patch.object(C, "ProcessPoolExecutor", lambda n: processos.append(n) or C.EmLinha()), patch.object(C, "QUEM_SAI", self.d / "quem_sai"):
            codigo, tela = self.rodar("--processos", "3", bases=("decathlon",))
        self.assertEqual((self.d / "quem_sai").read_text(), "500", "o Linux tem de encerrar este programa antes do Drive")
        self.assertEqual((codigo, processos[0], set(processos[1:])), (C.INCOMPLETO, 3, {1}), tela)
        self.assertRegex(tela, "falsa_003 não coube na memória")
        self.assertEqual(sorted(self.registro("decathlon")["casos"]), ["falsa_001", "falsa_002", "falsa_004", "falsa_005", "falsa_101"])
        self.assertEqual((self.rodar(bases=("decathlon",))[0], len(self.registro("decathlon")["casos"])), (C.PRONTO, 6))


class Indice(Base):
    def test_o_indice_do_computador_acha_o_que_so_esta_no_drive(self):
        self.rodar(bases=("decathlon", "colecao"))
        dados = self.d / "computador"
        n, m = A.gravar_indice(dados, dados / "INDICE", self.forja)
        tcs, ests, fontes = (list(csv.DictReader(open(dados / "INDICE" / f"{x}.csv", encoding="utf-8-sig"), delimiter=";")) for x in ("casos", "estruturas", "fontes"))
        self.assertEqual((n, m, len(tcs), len(ests)), (9, len(ests), 9, 5 * 3 + 3 + 2))
        self.assertIn(("decathlon", "falsa_002", "CASOS/decathlon/falsa_002", "2"), {(t["acervo"], t["caso"], t["pasta"], t["publicadas"]) for t in tcs})
        for e in ests:
            arq = nib.load(str(self.forja / e["arquivo"]))
            self.assertAlmostEqual(np.count_nonzero(np.asarray(arq.dataobj) == int(e["valor"])) * 1.5 * 1.5 * 3 / 1000, float(e["volume_ml"]), 2)
        pagina = (dados / "INDICE/buscar.html").read_text(encoding="utf-8")
        self.assertIn('"pasta":"CASOS/colecao/P-1_s2"', pagina)
        self.assertEqual({f["fonte"]: f["casos_aqui"] for f in fontes}["msd_liver"], "0")

    def test_a_tc_que_esta_aqui_vale_mais(self):
        self.rodar(bases=("pastas",))
        dados, raiz = self.d / "computador", self.d / "base"
        for n in ("BOM-1", "SO-AQUI"):
            (raiz / n / "IMAGES").mkdir(parents=True)
            (raiz / n / "IMAGES/CT.nii.gz").write_bytes(nii(tc(20)))
        f = dict(next(x for x in self.rede.bases() if x["id"] == "pastas"), licenca="CC0")
        B.registrar(dados, f, raiz)
        with contextlib.redirect_stdout(io.StringIO()):
            forge_acervo.indexar(types.SimpleNamespace(dados=dados, acervo=[], limite=0, processos=1))
        A.gravar_indice(dados, dados / "INDICE", self.forja)
        tcs = {t["caso"]: t for t in csv.DictReader(open(dados / "INDICE/casos.csv", encoding="utf-8-sig"), delimiter=";")}
        self.assertEqual({k: (t["licenca"], t["publicadas"]) for k, t in tcs.items()}, {"BOM-1": ("CC0", "0"), "SO-AQUI": ("CC0", "0"), "BOM-2": ("CC BY 4.0", "2")})
        self.assertEqual({e["caso"] for e in csv.DictReader(open(dados / "INDICE/estruturas.csv", encoding="utf-8-sig"), delimiter=";")}, {"BOM-2"})
        fontes = {x["fonte"]: x["casos_aqui"] for x in csv.DictReader(open(dados / "INDICE/fontes.csv", encoding="utf-8-sig"), delimiter=";")}
        self.assertEqual(fontes["pastas"], "3")
        (self.forja / "INDICE/bases/ruim.json").write_text('{"base": "ruim"}', encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as tela:
            self.assertEqual(A.gravar_indice(dados, dados / "INDICE", self.forja)[0], 3)
        self.assertIn("ruim.json ficou fora do índice", tela.getvalue())

    def test_sem_nada_no_drive_o_indice_e_o_de_antes(self):
        """Sem base no Drive, cada planilha é só o que linhas() e fontes() dizem deste computador, byte a byte, e a busca não muda."""
        dados = self.d / "computador"
        for n in range(3):
            pasta = dados / f"banco/s{n}"
            (pasta / "segmentations").mkdir(parents=True)
            (pasta / "ct.nii.gz").write_bytes(nii(tc(n)))
            (pasta / "segmentations/liver.nii.gz").write_bytes(nii(FIGADO.astype(np.uint8)))
        B.registrar(dados, dict(id="A", formato="pastas", tc="{id}/ct.nii.gz", pasta_caso="{id}", licenca="CC BY 4.0"), dados / "banco")
        S.gravar_json(dados / "derivados/orgaos.json", S.ler_json(self.forja / "INDICE/orgaos.json"))
        with contextlib.redirect_stdout(io.StringIO()):
            forge_acervo.indexar(types.SimpleNamespace(dados=dados, acervo=[], limite=0, processos=1))
        self.assertEqual(A.publicadas(dados, 1, avisar=lambda _t: None), (3, []))
        saidas = []
        for nuvem in (None, "", self.d / "nao_existe", self.forja):
            self.assertEqual(A.gravar_indice(dados, dados / "INDICE", nuvem), (3, 6))
            saidas.append({p.name: p.read_bytes() for p in (dados / "INDICE").iterdir()})
        self.assertEqual(saidas[1:], saidas[:1] * 3)
        tcs, ests = A.linhas(dados)
        for nome, L in (("casos.csv", tcs), ("estruturas.csv", ests), ("fontes.csv", A.fontes(dados))):
            t = io.StringIO()
            w = csv.DictWriter(t, list(L[0]), delimiter=";")
            w.writeheader()
            w.writerows(L)
            self.assertEqual(saidas[0][nome], t.getvalue().encode("utf-8-sig"), nome)

    def test_a_pasta_do_drive_vem_da_configuracao(self):
        self.rodar(bases=("decathlon",))
        dados = self.d / "computador"
        for argumentos, cfg, casos in ((["--nuvem", str(self.forja)], None, 6), ([], dict(nuvem=str(self.forja)), 6), ([], dict(nuvem=""), 0), (["--nuvem", ""], dict(nuvem=str(self.forja)), 0), ([], None, 0)):
            tela = io.StringIO()
            tela.reconfigure = lambda **_k: None
            with patch.object(S, "carregar_config", side_effect=SystemExit("sem configuração") if cfg is None else None, return_value=cfg), contextlib.redirect_stdout(tela), \
                    patch.object(sys, "argv", ["x", "--dados", str(dados), "indice", *argumentos]):
                self.assertEqual(A.main(), 0)
            self.assertIn(f"{casos} TCs", tela.getvalue())

    def test_a_copia_do_computador_leva_o_indice_junto(self):
        self.rodar(bases=("decathlon",))
        dados = self.d / "computador"
        antes = (self.forja / "INDICE/bases/decathlon.json").read_bytes()
        S.gravar_json(dados / "derivados/orgaos.json", S.ler_json(self.forja / "INDICE/orgaos.json"))
        A.copiar(dados, self.forja, folga_gb=0, avisar=lambda _t: None)
        self.assertEqual(len(list(csv.DictReader(open(self.forja / "INDICE/casos.csv", encoding="utf-8-sig"), delimiter=";"))), 6)
        self.assertEqual((self.forja / "INDICE/bases/decathlon.json").read_bytes(), antes)
        self.assertIn("INDICE/bases/", (self.forja / "LEIA-ME.txt").read_text(encoding="utf-8"))
        self.rede.pedidos.clear()
        (self.forja / "CASOS/decathlon/falsa_004/tc.nii.gz").unlink()
        codigo, tela = self.rodar(bases=("decathlon",))
        self.assertEqual((codigo, (self.forja / "CASOS/decathlon/falsa_004/tc.nii.gz").is_file()), (C.PRONTO, True), tela)
        self.assertNotIn("computador do consultório", tela, "o que o índice do computador leu daqui não vira caso dele")

    def test_acervos_que_ja_existem_nao_mudam(self):
        """A pasta sem máscara publicada, com outros arquivos dentro, continua sem publicadas; e o nnU-Net sem rótulo também."""
        dados = self.d / "computador"
        for cid in ("a", "b"):
            for nome in ("tc", "prv_da", "camaras"):
                (dados / "banco" / cid).mkdir(parents=True, exist_ok=True)
                (dados / "banco" / cid / f"{nome}.nii.gz").write_bytes(nii(tc(3)))
        B.registrar(dados, dict(id="prv_da_by3", formato="pastas", tc="{id}/tc.nii.gz", pasta_caso="{id}", licenca="CC BY 3.0"), dados / "banco")
        (dados / "sem/imagesTr").mkdir(parents=True)
        (dados / "sem/imagesTr/x.nii.gz").write_bytes(nii(tc(4)))
        (dados / "sem/dataset.json").write_text('{"labels": {"background": 0, "liver": 1}}', encoding="utf-8")
        B.registrar(dados, dict(id="sem_rotulo", formato="nnunet", licenca="CC BY 4.0"), dados / "sem")
        with contextlib.redirect_stdout(io.StringIO()):
            forge_acervo.indexar(types.SimpleNamespace(dados=dados, acervo=[], limite=0, processos=1))
        self.assertEqual(len(S.indice(dados)["imagens"]), 3)
        self.assertEqual(A.publicadas(dados, 1, avisar=lambda _t: None), (0, []))
        self.assertFalse((dados / "anatomia").exists())


class Dicom(Base):
    def test_a_referencia_comum_do_seg_e_da_serie_inteira(self):
        pasta = self.d / "dcm"
        for n, d in {**serie_tc("9.1", "9.1.5", 5), **seg("9.1", "9.1.5")}.items():
            pasta.mkdir(exist_ok=True)
            (pasta / f"{n}.dcm").write_bytes(d)
        series, conjuntos = forge_dicom.varrer(pasta)
        ficha = forge_dicom.converter_caso(series["9.1.5"], conjuntos, self.d / "caso")
        self.assertEqual((ficha["falhas"], list(ficha["estruturas"])), ([], ["liver"]))
        np.testing.assert_array_equal(np.asarray(nib.load(str(self.d / "caso/estruturas/liver.nii.gz")).dataobj) > 0, FIGADO)
        (pasta / "1.dcm").write_bytes(seg("9.1", "9.1.5", ["9.1.5.0", "8.8.8"])["1"])
        series, conjuntos = forge_dicom.varrer(pasta)
        self.assertIn("Instância de referência", forge_dicom.converter_caso(series["9.1.5"], conjuntos, self.d / "outro")["falhas"][0])


class Caderno(Base):
    """As células do caderno, com o Google Colab de mentira."""

    def setUp(self):
        super().setUp()
        self.nb = json.loads((COLAB / montar_ferramentas.CADERNO).read_text(encoding="utf-8"))
        self.passos, self.limite, self.codigos = [], dict(limit="2000000000000", usage="500000000000"), []
        pedido = types.SimpleNamespace(execute=lambda: dict(storageQuota=self.limite))
        about = types.SimpleNamespace(about=lambda: types.SimpleNamespace(get=lambda fields: self.assertEqual(fields, "storageQuota") or pedido))
        drive = types.SimpleNamespace(mount=lambda p: self.passos.append(("ligar", p)), flush_and_unmount=lambda: self.passos.append("enviar"))
        auth = types.SimpleNamespace(authenticate_user=lambda: self.passos.append("autorizar"))
        colab = types.SimpleNamespace(drive=drive, auth=auth)
        self.google = {"google": types.SimpleNamespace(colab=colab), "google.colab": colab, "google.colab.drive": drive, "google.colab.auth": auth, "googleapiclient": types.SimpleNamespace(),
                       "googleapiclient.discovery": types.SimpleNamespace(build=lambda nome, versao, cache_discovery: self.assertEqual((nome, versao), ("drive", "v3")) or about)}
        content = self.d / "content"
        for alvo in (patch.dict(sys.modules, self.google), patch.multiple(caderno, DRIVE=content / "drive", TRABALHO=content / "dados", CODIGO=COLAB, FORJA=self.forja, MEMORIA_DO_DRIVE=self.d / "cache", _sem_leitura=[]),
                     patch.object(caderno, "bases", lambda: self.rede.bases())):
            alvo.start()
            self.addCleanup(alvo.stop)

    def programa(self, *args):
        self.passos.append(args)
        return self.codigos.pop(0) if self.codigos else 0

    def baixar(self, *args, **k):
        with patch.object(caderno, "programa", self.programa), contextlib.redirect_stdout(io.StringIO()) as tela:
            caderno.baixar(*args, **k)
        return tela.getvalue()

    def test_a_lista_e_a_do_catalogo(self):
        fontes = B.ler_json(APP / "forge_fontes.json")["fontes"]
        self.assertEqual((COLAB / montar_ferramentas.CADERNO).read_text(encoding="utf-8"), montar_ferramentas.caderno(fontes), "o caderno da árvore está velho: rode montar_ferramentas.py e traga o caderno de lá")
        escolha = "".join(self.nb["cells"][2]["source"])
        automaticas = [f for f in fontes if f["tipo"] in B.AUTOMATICOS]
        self.assertEqual(re.findall(r'^(\w+) = False #@param {type:"boolean"}$', escolha, re.M), [f["id"] for f in sorted(automaticas, key=lambda f: f["tamanho_download"])])
        for f in automaticas:
            self.assertRegex(escolha, re.escape(f["nome"]) + rf"\*\*: .*, {f['casos']} casos, .*{re.escape(f['licenca'])}\n{f['id']} = ")
        self.assertRegex(escolha, r"COVID-19-20\*\* .* fica de fora: .*conta e aceite dos termos")
        texto = "".join(self.nb["cells"][0]["source"])
        self.assertIn(f"As {len(automaticas)} bases que descem sozinhas ocupam cerca de {sum(f['tamanho_disco'] for f in automaticas) / 1e9:.0f} GB", texto)

    def test_o_caderno_inteiro_com_o_codigo_da_pasta(self):
        """As células, na ordem, com o programa rodando à parte a partir de THE FORGE/FERRAMENTAS/codigo e de mais nada."""
        content = (self.d / "maquina/content").as_posix()
        forja = self.novo_destino(Path(content) / "drive/MyDrive/THE FORGE")
        self.assertEqual(montar_ferramentas.montar(forja / "FERRAMENTAS"), [])
        codigo = forja / "FERRAMENTAS/codigo"
        self.assertEqual(sorted(p.relative_to(forja / "FERRAMENTAS").as_posix() for p in (forja / "FERRAMENTAS").rglob("*") if p.is_file()),
                         sorted(["THE_FORGE_baixar_bases.ipynb", *(f"codigo/{n}" for nomes in montar_ferramentas.CODIGO.values() for n in nomes)]))
        for arq in codigo.glob("*.py"):
            for no in ast.parse(arq.read_text(encoding="utf-8")).body:
                for nome in [x.name for x in no.names] if isinstance(no, ast.Import) else [no.module] if isinstance(no, ast.ImportFrom) else []:
                    self.assertTrue(not nome.startswith(("forge_", "radai_")) or (codigo / f"{nome}.py").is_file(), f"{arq.name} pede {nome}")
        tar = self.d / "falsa.tar"
        tar.write_bytes(self.rede.arqs["https://s3/falsa.tar"])
        base = dict(self.rede.bases()[0], arquivos=[dict(self.rede.bases()[0]["arquivos"][0], local=str(tar))])
        S.gravar_json(codigo / "forge_fontes.json", dict(fontes=[base, self.rede.bases()[-1]]))
        arq = codigo / "caderno.py"
        arq.write_text(arq.read_text(encoding="utf-8").replace('"/content', f'"{content}').replace('"/root', f'"{content}/root'), encoding="utf-8")
        meus = {n: sys.modules.pop(n) for n in ("caderno",)}
        espaco, caminho, tela = {}, list(sys.path), io.StringIO()
        try:
            for celula in self.nb["cells"][1:]:
                texto = "".join(celula["source"]).replace('"/content', f'"{content}')
                pip = re.findall(r"^%pip install -q (.*)$", texto, re.M)
                self.assertTrue(all(re.fullmatch(r"[\w-]+==[\d.]+", x) for p in pip for x in p.split()), "dependência sem versão fixa")
                with contextlib.redirect_stdout(tela):
                    exec(re.sub(r"^%pip.*$", "", texto, flags=re.M), espaco)
        finally:
            sys.path[:] = caminho
            sys.modules.update(meus)
        tela = tela.getvalue()
        self.assertEqual(self.passos, [("ligar", content + "/drive"), "autorizar", "autorizar", "autorizar", "enviar"], tela)
        self.assertRegex(tela, r"a sua conta tem 1500 GB livres")
        self.assertEqual(len(re.findall(r"^\d\d:\d\d  decathlon  caso \d de 6  falsa_\d+  \S+ MB  \d estruturas$", tela, re.M)), 6, tela)
        self.assertRegex(tela, "com_conta fica de fora")
        self.assertRegex(tela, r"1 de 1 bases completas, 6 casos")
        self.assertTrue(tela.rstrip().endswith("esta aba já pode ser fechada."))
        self.assertEqual(self.registro("decathlon", forja)["estado"], "completa")

    def test_o_drive_que_nao_liga_e_explicado(self):
        ligar = re.sub(r"^%pip.*$", "", "".join(self.nb["cells"][1]["source"]), flags=re.M)
        with self.assertRaisesRegex(SystemExit, "Não achei THE FORGE/FERRAMENTAS"):
            exec(ligar.replace('"/content', f'"{self.d.as_posix()}'), {})
        self.google["google.colab.drive"].mount = lambda _p: (_ for _ in ()).throw(RuntimeError("credential propagation was unsuccessful"))
        with self.assertRaisesRegex(SystemExit, r"não completou a autorização do Drive \(credential.*nada do que já foi se perde"):
            exec(ligar, {})

    def test_uma_base_por_vez_com_a_cota_do_momento(self):
        self.codigos = [0, 1, 0]
        self.baixar(["pastas", "ts", "decathlon"], 7)
        self.assertEqual([p for p in self.passos if p != "autorizar"], [("--bases", b, "--limite", 7, "--cota-livre-gb", 1500.0) for b in ("decathlon", "pastas", "ts")], "na ordem do catálogo")
        self.passos.clear()
        self.baixar(["todas"])
        self.assertEqual([p[1] for p in self.passos if p != "autorizar"], [f["id"] for f in self.rede.bases()])
        self.assertIn("Nenhuma base marcada", self.baixar([]))
        self.assertEqual((caderno.escolhidas(dict(todas=True, ts=False)), caderno.escolhidas(dict(todas=False, ts=True, pastas=False, x=1))), (["todas"], ["ts"]))

    def test_o_que_esta_subindo_desconta_da_cota(self):
        """O Google só conta o que já chegou: o caderno desconta também o que o registro diz que saiu daqui, e fica com o menor."""
        def programa(*args):
            S.gravar_json(self.forja / f"INDICE/bases/{args[1]}.json", dict(numeros=dict(bytes=4e11)))
            self.limite = dict(self.limite, usage=str(int(self.limite["usage"]) + (10**12 if args[1] == "pastas" else 0)))
            return Caderno.programa(self, *args)
        self.programa = programa
        self.baixar(["decathlon", "pastas", "ts"])
        self.assertEqual([p[-1] for p in self.passos if p != "autorizar"], [1500.0, 1100.0, 500.0])

    def test_sem_a_cota(self):
        self.limite = dict(usage="5")
        self.baixar(["ts"])
        self.assertEqual(self.passos.pop(), ("--bases", "ts", "--limite", 0), "conta sem limite")
        self.google["google.colab.auth"].authenticate_user = lambda: (_ for _ in ()).throw(RuntimeError("recusado"))
        self.passos.clear()
        tela = self.baixar(["ts", "pastas"])
        self.assertEqual((tela.count("Não consegui ler o espaço"), [len(p) for p in self.passos]), (1, [4, 4]))
        S.gravar_json(self.forja / "INDICE/bases/x.json", dict(numeros=dict(bytes=2e9)))
        self.passos.clear()
        self.baixar(["ts"], livre_gb=30)
        self.assertEqual(self.passos, [("--bases", "ts", "--limite", 0, "--cota-livre-gb", 30.0)], "o que já estava no Drive não desconta do número que ele escreveu")

    def test_disco_cheio_religa_e_drive_cheio_para(self):
        (self.d / "cache").mkdir()
        self.codigos = [caderno.SEM_DISCO, 0, caderno.SEM_COTA]
        tela = self.baixar(["decathlon", "pastas", "ts"])
        self.assertEqual([p if isinstance(p, str) else p[0] if p[0] == "ligar" else p[1] for p in self.passos if p != "autorizar"],
                         ["decathlon", "enviar", "ligar", "decathlon", "pastas"])
        self.assertFalse((self.d / "cache").exists())
        self.assertIn("Parei aqui", tela)
        self.passos.clear()
        self.codigos = [caderno.SEM_DISCO] * 99
        self.baixar(["decathlon", "pastas"])
        self.assertEqual(self.passos.count("enviar"), caderno.RELIGAR)

    def test_nada_impede_o_passo_final(self):
        for erro in (KeyboardInterrupt(), OSError("sumiu"), ValueError("flush_and_unmount failed")):
            with patch.object(caderno, "programa", side_effect=erro), contextlib.redirect_stdout(io.StringIO()) as tela:
                caderno.baixar(["ts"])
            self.assertIn("O que já foi está guardado", tela.getvalue())
        self.google["google.colab.drive"].flush_and_unmount = lambda: (_ for _ in ()).throw(ValueError("flush_and_unmount failed"))
        with patch.object(caderno, "programa", self.programa), contextlib.redirect_stdout(io.StringIO()) as tela:
            caderno.terminar()
        self.assertIn("O Drive não confirmou", tela.getvalue())
        self.assertNotIn("pode ser fechada", tela.getvalue())

    def test_parar_o_caderno_para_o_programa(self):
        codigo = self.d / "codigo"
        codigo.mkdir()
        (codigo / "baixar_bases.py").write_text("import time\nprint('começou')\ntime.sleep(120)\n", encoding="utf-8")
        abertos, Popen = [], subprocess.Popen

        def parar(*_a, **_k):
            raise KeyboardInterrupt()
        with patch.object(caderno, "CODIGO", codigo), patch.object(caderno.subprocess, "Popen", lambda *a, **k: abertos.append(Popen(*a, **k)) or abertos[0]), patch("builtins.print", parar), \
                self.assertRaises(KeyboardInterrupt):
            caderno.programa()
        self.assertIsNotNone(abertos[0].poll())


if __name__ == "__main__":
    unittest.main(verbosity=1)
