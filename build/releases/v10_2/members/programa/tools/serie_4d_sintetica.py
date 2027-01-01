# -*- coding: utf-8 -*-
"""4D de mentira para os testes: pulmões, diafragma e uma esfera que sobe e desce com a respiração. Nada aqui vem de paciente."""
import os

import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid

CAMPO_MM = 400.0
RAIO_MM = 14.0
AMPLITUDE_MM = 12.0


def centro_da_esfera(fase):
    """LPS em mm. A esfera fica no ponto mais alto em 0% (inspiração embaixo, expiração em cima) e anda 2 x AMPLITUDE_MM."""
    return np.array([-80.0, -10.0, 160.0 + AMPLITUDE_MM * np.cos(2 * np.pi * fase / 100.0)])


def corte(z, lado, fase=None):
    """Um corte em HU. fase=None é a média do ciclo, com a esfera borrada em z."""
    passo = CAMPO_MM / lado
    eixo = (np.arange(lado) + .5) * passo - CAMPO_MM / 2
    y, x = np.meshgrid(eixo, eixo, indexing='ij')
    img = np.full((lado, lado), -1000, np.int16)
    img[(x / 170) ** 2 + (y / 115) ** 2 < 1] = 30
    fases = [fase] if fase is not None else range(0, 100, 10)
    soma = np.zeros((lado, lado), np.float32)
    for f in fases:
        um = img.copy()
        cupula = 70 + .8 * AMPLITUDE_MM * np.cos(2 * np.pi * f / 100.0)
        for lado_x in (-80, 80):
            r2 = ((x - lado_x) / 62) ** 2 + (y / 88) ** 2
            um[(r2 < 1) & (z > cupula + 45 * (1 - r2))] = -850
        cx, cy, cz = centro_da_esfera(f)
        um[(x - cx) ** 2 + (y - cy) ** 2 + (z - cz) ** 2 < RAIO_MM ** 2] = 40
        um[(np.abs(x) < 14) & (np.abs(y - 80) < 14)] = 500
        soma += um
    return np.rint(soma / len(fases)).astype(np.int16)


def escrever(pasta, descricao, estudo, referencial, fase=None, numero=1, cortes=105, lado=64, passo_mm=3.0,
             espessura_mm=None, z0=0.0, prefixo='CT', posicoes=None, extra=None, topograma=False, lados=(1, 1)):
    """Grava uma série e devolve o UID dela. posicoes (mm) substitui a grade regular; extra acrescenta ou troca campos.

    lados: sentido das colunas e das linhas no paciente. (-1, -1) é de bruços, (-1, 1) com os pés primeiro.
    """
    os.makedirs(pasta, exist_ok=True)
    serie = generate_uid()
    zs = list(posicoes) if posicoes is not None else [z0 + i * passo_mm for i in range(cortes)]
    for i, z in enumerate(zs):
        meta = Dataset()
        meta.MediaStorageSOPClassUID = CTImageStorage
        meta.MediaStorageSOPInstanceUID = generate_uid()
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds = FileDataset(None, {}, file_meta=meta, preamble=b'\0' * 128)
        ds.SOPClassUID, ds.SOPInstanceUID = CTImageStorage, meta.MediaStorageSOPInstanceUID
        ds.Modality, ds.PatientName, ds.PatientID = 'CT', 'FANTOMA^4D', 'SINTETICO-4D'
        ds.PatientBirthDate, ds.PatientSex, ds.PatientPosition = '', 'O', 'HFS'
        ds.StudyInstanceUID, ds.SeriesInstanceUID, ds.FrameOfReferenceUID = estudo, serie, referencial
        ds.StudyID, ds.SeriesNumber, ds.InstanceNumber = '1', numero, i + 1
        ds.StudyDate = ds.SeriesDate = '20260101'
        ds.StudyTime = ds.SeriesTime = '%02d%02d00' % (8 + numero // 60, numero % 60)
        ds.SeriesDescription = descricao
        ds.ImageType = ['ORIGINAL', 'PRIMARY', 'LOCALIZER' if topograma else 'AXIAL']
        ds.ImagePositionPatient = [s * (-CAMPO_MM / 2 + CAMPO_MM / lado / 2) for s in lados] + [round(z, 3)]
        ds.ImageOrientationPatient = [1, 0, 0, 0, 0, -1] if topograma else [lados[0], 0, 0, 0, lados[1], 0]
        ds.SliceThickness = espessura_mm or passo_mm
        ds.PixelSpacing = [CAMPO_MM / lado] * 2
        ds.Rows = ds.Columns = lado
        ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, 'MONOCHROME2'
        ds.BitsAllocated = ds.BitsStored = 16
        ds.HighBit, ds.PixelRepresentation = 15, 1
        ds.RescaleIntercept, ds.RescaleSlope = 0, 1
        for campo, valor in (extra or {}).items():
            setattr(ds, campo, valor)
        ds.PixelData = corte(z, lado, fase)[::lados[1], ::lados[0]].tobytes()
        ds.save_as(os.path.join(pasta, '%s_%02d_%04d.dcm' % (prefixo, numero, i + 1)), enforce_file_format=True)
    return serie


def rede_de_mentira(ref, cfg=None):
    """No lugar da rede: acha a esfera pela densidade, na região em que ela anda, e devolve também os pulmões."""
    import SimpleITK as sitk
    a = sitk.GetArrayFromImage(ref)
    z, y, x = np.indices(a.shape, sparse=True)
    base, passo, direcao = np.array(ref.GetOrigin()), np.array(ref.GetSpacing()), np.array(ref.GetDirection()).reshape(3, 3)
    onde = [base[k] + sum(direcao[k, j] * passo[j] * i for j, i in enumerate((x, y, z))) for k in range(3)]
    perto = sum((onde[k] - centro_da_esfera(25)[k]) ** 2 / lado ** 2 for k, lado in enumerate((24, 24, 34))) < 1
    if cfg and callable(cfg.get('receber_pulmoes')):
        cfg['receber_pulmoes']((a > -900) & (a < -700))
    m = perto & (a > -400)
    return m if m.any() else None


def escrever_rtstruct(caminho, ds0, nomes, esferas=(), zs=()):
    """RTSTRUCT mínimo que aponta para a série de ds0. esferas: (centro, raio) de cada nome, contornadas nas alturas zs."""
    meta = Dataset()
    meta.MediaStorageSOPClassUID, meta.MediaStorageSOPInstanceUID = '1.2.840.10008.5.1.4.1.1.481.3', generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds = FileDataset(None, {}, file_meta=meta, preamble=b'\0' * 128)
    ds.SOPClassUID, ds.SOPInstanceUID = meta.MediaStorageSOPClassUID, meta.MediaStorageSOPInstanceUID
    ds.Modality, ds.PatientID, ds.StudyInstanceUID, ds.SeriesInstanceUID = 'RTSTRUCT', ds0.PatientID, ds0.StudyInstanceUID, generate_uid()
    serie, estudo, frame = Dataset(), Dataset(), Dataset()
    serie.SeriesInstanceUID = ds0.SeriesInstanceUID
    estudo.RTReferencedSeriesSequence = [serie]
    frame.FrameOfReferenceUID, frame.RTReferencedStudySequence = ds0.FrameOfReferenceUID, [estudo]
    ds.ReferencedFrameOfReferenceSequence, ds.StructureSetROISequence = [frame], []
    for i, nome in enumerate(nomes, 1):
        roi = Dataset()
        roi.ROINumber, roi.ROIName = i, nome
        ds.StructureSetROISequence.append(roi)
    ds.ROIContourSequence = []
    volta = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    for i, (centro, raio) in enumerate(esferas, 1):
        roi = Dataset()
        roi.ReferencedROINumber, roi.ContourSequence = i, []
        for z in zs:
            r = np.sqrt(max(raio ** 2 - (z - centro[2]) ** 2, 0))
            if r > 1:
                item = Dataset()
                item.ContourGeometricType, item.NumberOfContourPoints = 'CLOSED_PLANAR', len(volta)
                item.ContourData = ['%.2f' % v for a in volta for v in (centro[0] + r * np.cos(a), centro[1] + r * np.sin(a), z)]
                roi.ContourSequence.append(item)
        ds.ROIContourSequence.append(roi)
    ds.save_as(caminho, enforce_file_format=True)


def descricao_da_fase(p):
    return '4D 4D RG Ph %g%%/%dms CTA 3.0' % (p, 2640 - round(p * 2.5))


def estudo(raiz, fases=range(0, 100, 5), juntas=False, media=True, completa=True, topograma=False, lado=64,
           cortes=None, contraste=False, referencial_da_completa=None, passo_completa_mm=3.0,
           cortes_das_outras=105, **da_fase):
    """O estudo dele: as fases, a média e a série completa. juntas=True põe tudo numa pasta só. Devolve {nome: UID}."""
    uid, frame = generate_uid(), generate_uid()
    fora = {}
    onde = lambda nome: str(raiz) if juntas else os.path.join(str(raiz), nome)
    extra = {'ContrastBolusAgent': 'IODADO'} if contraste else {}
    da_propria_fase = dict(extra, **da_fase.pop('extra', {}))
    for i, p in enumerate(fases):
        n = cortes(i) if callable(cortes) else cortes or 105
        fora['%g' % p] = escrever(onde('fase%03d' % p), descricao_da_fase(p), uid, frame, p, i + 2, n, lado,
                                  extra=da_propria_fase, **da_fase)
    if media:
        fora['media'] = escrever(onde('media'), '4D AVG CTA 3.0', uid, frame, None, 40, cortes_das_outras, lado, extra=extra)
    if completa:
        fora['completa'] = escrever(onde('completa'), 'VOLUME_TORAX_SBRT', uid, referencial_da_completa or frame, 25, 41,
                                    int(3 * cortes_das_outras / passo_completa_mm), lado, passo_completa_mm, extra=extra)
    if topograma:
        fora['topograma'] = escrever(onde('topograma'), 'Topograma', uid, frame, 0, 1, 2, lado, topograma=True)
    return fora
