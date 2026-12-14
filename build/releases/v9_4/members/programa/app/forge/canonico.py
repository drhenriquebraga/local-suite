"""Leitura em RAS canônico e gravação de volta na orientação da TC original.

Os scripts do PRV_DA trabalham em RAS (eixo 2 = cortes axiais, +y anterior). A TC clínica pode vir em LPS, LAS ou
outra orientação; aqui ela é virada para RAS sem reamostrar, e a máscara final volta para a grade da TC original,
voxel a voxel.
"""
import hashlib
from pathlib import Path

import nibabel as nib
import numpy as np
from nibabel import orientations as ori


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def ler(caminho):
    """Devolve (imagem original, imagem em RAS canônico)."""
    img = nib.load(str(caminho))
    return img, nib.as_closest_canonical(img)


def conferir_grade(referencia, outra, nome):
    """A máscara precisa estar na grade da TC: mesma forma e mesma matriz afim."""
    if referencia.shape[:3] != outra.shape[:3] or not np.allclose(referencia.affine, outra.affine, atol=1e-3):
        raise SystemExit(f"{nome} não está na grade da TC (forma ou orientação diferente).")


def mascara_ras(caminho, tc_original, nome):
    img, ras = ler(caminho)
    conferir_grade(tc_original, img, nome)
    return np.asarray(ras.dataobj)


def gravar_como_original(vol_ras, tc_original, destino, dtype=np.uint8):
    """Volta o volume de RAS para a orientação da TC original e grava com a afim dela."""
    t = ori.ornt_transform(ori.axcodes2ornt(("R", "A", "S")), ori.io_orientation(tc_original.affine))
    vol = ori.apply_orientation(vol_ras, t).astype(dtype)
    img = nib.Nifti1Image(np.ascontiguousarray(vol), tc_original.affine)
    img.set_data_dtype(dtype)
    Path(destino).parent.mkdir(parents=True, exist_ok=True)
    nib.save(img, str(destino))
    return vol
