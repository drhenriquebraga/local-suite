"""Apoio dos testes do NEURO RT: caminho do código, pasta temporária fora do projeto e série DICOM sintética."""
import os
from pathlib import Path
import sys

RAIZ = Path(__file__).resolve().parents[1]
PLUGIN = RAIZ / 'modulos/NEURO_RT/code'
HOST = RAIZ / 'app'
os.environ.setdefault('OMP_NUM_THREADS', '2')
sys.dont_write_bytecode = True
for pasta in (str(PLUGIN), str(HOST), str(RAIZ / 'tools')):
    if pasta not in sys.path:
        sys.path.insert(0, pasta)
import _cleanup

_cleanup.adotar_prefixo('radai_neuro_testes_')
TEMP_ROOT = Path(_cleanup.temporaria('radai_neuro_testes_'))

import numpy as np
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, MRImageStorage, generate_uid


def make_series(folder, modality='MR', slices=8, z_offset=0, uid=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    series_uid = uid or generate_uid()
    study_uid, frame_uid = generate_uid(), generate_uid()
    for z in range(slices):
        meta = FileMetaDataset()
        meta.MediaStorageSOPClassUID = MRImageStorage
        meta.MediaStorageSOPInstanceUID = generate_uid()
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        meta.ImplementationClassUID = generate_uid()
        path = folder / f'{series_uid[-8:]}_{z:03d}.dcm'
        ds = FileDataset(str(path), {}, file_meta=meta, preamble=b'\0' * 128)
        ds.SOPClassUID = meta.MediaStorageSOPClassUID
        ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
        ds.StudyInstanceUID = study_uid
        ds.SeriesInstanceUID = series_uid
        ds.FrameOfReferenceUID = frame_uid
        ds.PatientName = 'SYNTHETIC^NEURO'
        ds.PatientID = 'SYNTHETIC'
        ds.PatientBirthDate = ''
        ds.PatientSex = ''
        ds.StudyID = '1'
        ds.StudyDate = '20261011'
        ds.StudyTime = '120000'
        ds.SeriesNumber = 1
        ds.Modality = modality
        ds.InstanceNumber = z + 1
        ds.ImagePositionPatient = [20., 30., z_offset + z * 2.]
        ds.ImageOrientationPatient = [1., 0., 0., 0., 1., 0.]
        ds.Rows = ds.Columns = 16
        ds.PixelSpacing = [1.2, .8]
        ds.SliceThickness = 2.
        ds.BitsAllocated = ds.BitsStored = 16
        ds.HighBit = 15
        ds.SamplesPerPixel = 1
        ds.PhotometricInterpretation = 'MONOCHROME2'
        ds.PixelRepresentation = 0
        ds.PixelData = np.full((16, 16), z + 100, dtype=np.uint16).tobytes()
        ds.save_as(path, enforce_file_format=True)
    return series_uid, frame_uid
