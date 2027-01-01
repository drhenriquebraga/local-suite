"""Regras comuns de armazenamento, identidade de casos e integridade."""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import functools
import hashlib
import json
import os
import re
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import nibabel as nib
import numpy as np


class Conflito(ValueError):
    """O que está no disco não é mais o que a tela conhece. dados segue na resposta, para a tela decidir."""

    def __init__(self, texto, **dados):
        super().__init__(texto)
        self.dados = dados


@functools.lru_cache(maxsize=1024)
def _raiz_real(texto, _janela):
    return Path(texto).resolve()


def raiz_real(p):
    """A pasta de base resolvida, lembrada por poucos segundos: uma página confere centenas de arquivos contra a mesma base."""
    return _raiz_real(str(p), int(time.monotonic() // 5))


def pasta_local(p):
    p = raiz_real(Path(p).expanduser())
    nomes = ("onedrive", "google drive", "googledrive", "dropbox", "icloud", "meu drive", "my drive", "ai_projetos", "ai_bundles")
    if any(parte.lower().startswith(nomes) for parte in p.parts) or any(
            p.is_relative_to(raiz_real(os.environ[k])) for k in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer") if os.environ.get(k)):
        raise PermissionError("Escolha uma pasta local fora de áreas sincronizadas.")
    return p


def dentro(raiz, rel):
    p = (Path(raiz) / rel).resolve()
    if not p.is_relative_to(raiz_real(raiz)):
        raise PermissionError("Caminho fora da pasta autorizada.")
    return p


@contextmanager
def trava(pasta, nome="escrita", espera=120):
    pasta = pasta_local(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    with (pasta / ("." + nome + ".lock")).open("a+b") as f:
        def operar(livre):
            f.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK if livre else msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_UN if livre else fcntl.LOCK_EX | fcntl.LOCK_NB)
        fim = time.monotonic() + espera
        while True:
            try:
                operar(False)
                break
            except OSError:
                if time.monotonic() >= fim:
                    raise Conflito("Outra operação está em andamento. Aguarde e tente novamente.")
                time.sleep(.1)
        try:
            yield
        finally:
            operar(True)


def chave_caso(acervo, original):
    return "c_" + hashlib.sha256(json.dumps([acervo, original], ensure_ascii=False).encode()).hexdigest()[:24]


def validar_id(cid):
    if not isinstance(cid, str) or not re.fullmatch(r"[\w.-]+", cid) or cid.endswith(".") or Path(cid).is_reserved():
        raise ValueError("Identificador de caso inválido.")
    return cid


def conferir_casos(casos):
    chaves, pastas = set(), set()
    for c in casos:
        cid = validar_id(c["id"])
        original = validar_id(c.get("original", cid))
        chave = chave_caso(c["acervo"], original)
        if ("original" in c and cid != chave) or chave in chaves or cid.casefold() in pastas:
            raise Conflito(f"Caso ambíguo {original} em {c['acervo']}. Confira a origem antes de prosseguir.")
        pastas.add(cid.casefold())
        chaves.add(chave)


def atlas_ok(aid, cid):
    return aid != "atlas_cardiaco_aberto" or bool(re.fullmatch(r"LCTSC-[A-Za-z0-9_-]+", cid))


def licenca_publica(texto):
    t = re.sub(r"[-\s]+", "", str(texto or "").lower())
    return bool(re.fullmatch(r"(?:cc0|ccby(?:sa)?|creativecommons(?:attribution(?:sharealike)?|zero))(?:[1-4](?:\.0)?)?(?:international|unported)?(?:license)?", t))


def grupo_imagem(img):
    h = hashlib.sha256()
    canon = nib.as_closest_canonical(img)
    h.update(str(canon.shape).encode())
    h.update(np.ascontiguousarray(canon.dataobj, dtype="<f4"))
    return h.hexdigest()


def copia_tecnica(origem, destino):
    img = nib.load(str(origem))
    dados = np.asarray(img.dataobj)
    if dados.ndim != 3 or not np.isfinite(dados).all() or not np.isfinite(img.affine).all():
        raise ValueError("Volume tridimensional inválido.")
    nova = nib.Nifti1Image(dados, img.affine, dtype=dados.dtype)
    nova.header.set_xyzt_units(*img.header.get_xyzt_units())
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destino.parent, suffix=".nii.gz", delete=False) as arq:
        tmp = Path(arq.name)
    try:
        nib.save(nova, str(tmp))
        salvo = nib.load(str(tmp))
        if (salvo.header.extensions or not np.allclose(salvo.affine, img.affine, atol=1e-4, rtol=0)
                or not np.array_equal(np.asarray(salvo.dataobj), dados)):
            raise ValueError("Falha na verificação da cópia NIfTI.")
        os.replace(tmp, destino)
    finally:
        tmp.unlink(missing_ok=True)
