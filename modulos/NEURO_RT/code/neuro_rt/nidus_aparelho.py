"""Projeções MR armazenadas no aparelho, para referência visual da incidência."""
import base64
import math
import os
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
import pydicom

from .nidus_temporal import MAX_FILES

TAGS = [
    "PatientID", "IssuerOfPatientID", "StudyInstanceUID", "FrameOfReferenceUID",
    "SeriesInstanceUID", "SOPInstanceUID", "Modality", "MRAcquisitionType",
    "SeriesDescription", "SequenceName", "ProtocolName", "ImageType", "NumberOfFrames",
    "SamplesPerPixel", "PhotometricInterpretation", "Rows", "Columns", "PixelSpacing",
    "ImageOrientationPatient", "ImagePositionPatient", "ReferencedSeriesSequence",
    "SourceImageSequence", "ReferencedImageSequence", "DerivationImageSequence", "BurnedInAnnotation",
]
LIMITE_PIXELS = 2048 * 2048
COSSENO_ANGULO = math.cos(math.radians(0.1))


def _identidade(ds):
    return tuple(str(ds.get(k, "")).strip() for k in TAGS[:4])


def _cabecalhos(pastas):
    """Pesquisar somente árvores autorizadas pelos bilhetes, sem seguir redirecionamentos."""
    raizes = sorted({Path(p).resolve() for p in pastas}, key=lambda p: len(p.parts))
    lidas = []
    n = 0
    for raiz in raizes:
        if any(raiz.is_relative_to(r) for r in lidas):
            continue
        lidas.append(raiz)
        for diretorio, subpastas, arquivos in os.walk(raiz, followlinks=False):
            base = Path(diretorio)
            subpastas[:] = [d for d in subpastas if (base / d).resolve() == base / d]
            for nome in arquivos:
                n += 1
                if n > MAX_FILES:
                    raise ValueError("Inventário excede o limite.")
                caminho = base / nome
                if caminho.resolve() != caminho or not caminho.is_file():
                    continue
                try:
                    ds = pydicom.dcmread(caminho, specific_tags=TAGS, stop_before_pixels=True)
                except (OSError, ValueError, pydicom.errors.InvalidDicomError):
                    continue
                if str(ds.get("Modality", "")) == "MR" and ds.get("SOPInstanceUID"):
                    yield caminho, ds


def _origens(ds):
    series, instancias = set(), set()
    for ref in ds.get("ReferencedSeriesSequence", []):
        series.add(str(ref.get("SeriesInstanceUID", "")))
        for inst in ref.get("ReferencedInstanceSequence", []):
            instancias.add(str(inst.get("ReferencedSOPInstanceUID", "")))
    for item in [ds, *ds.get("DerivationImageSequence", [])]:
        for inst in item.get("SourceImageSequence", []):
            instancias.add(str(inst.get("ReferencedSOPInstanceUID", "")))
    return series, instancias


def _mesma_aquisicao(origem, derivada):
    def texto(ds, campo):
        return " ".join(str(ds.get(campo, "")).casefold().split())
    a, d = texto(origem, "SeriesDescription"), texto(derivada, "SeriesDescription")
    pa, pd = texto(origem, "ProtocolName"), texto(derivada, "ProtocolName")
    if not a or not d or (pa and pd and pa != pd):
        return False
    if a == d:
        return True
    if not pa or pa != pd or re.sub(r"^(?:pjn|mip|projection)\s*:\s*", "", d) != a:
        return False
    def referencias(ds):
        return {str(ref.ReferencedSOPInstanceUID) for ref in ds.get("ReferencedImageSequence", [])
                if ref.get("ReferencedSOPInstanceUID")}
    comuns = referencias(origem)


    return bool(comuns and comuns == referencias(derivada))


def _projecao_mr(ds):
    termos = {str(t).strip().upper() for t in ds.get("ImageType", ())}
    return ("DERIVED" in termos and bool(termos & {"MIP", "MAX_IP", "PROJECTION IMAGE"})
            and not termos & {"MINIP", "MIN_IP", "COLLAPSE", "LOCALIZER", "MPR", "SUBTRACTION"}
            and int(ds.get("NumberOfFrames", 1)) == 1 and int(ds.get("SamplesPerPixel", 0)) == 1
            and ds.get("PhotometricInterpretation") in ("MONOCHROME1", "MONOCHROME2")
            and ds.get("BurnedInAnnotation") != "YES")


def _plano(ds, incidencias):
    forma = (int(ds.Rows), int(ds.Columns))
    if min(forma) < 2 or max(forma) > 4096 or math.prod(forma) > LIMITE_PIXELS:
        return
    esp = np.asarray(ds.PixelSpacing, dtype=float)
    eixos = np.asarray(ds.ImageOrientationPatient, dtype=float).reshape(2, 3)
    origem = np.asarray(ds.ImagePositionPatient, dtype=float)
    if (esp.shape != (2,) or origem.shape != (3,) or not np.all(np.isfinite(origem))
            or not np.all(np.isfinite(esp)) or np.min(esp) <= 0
            or not np.allclose(eixos @ eixos.T, np.eye(2), atol=1e-4, rtol=0)):
        return
    for angulo, direita, baixo in incidencias:
        if eixos[0] @ direita >= COSSENO_ANGULO and eixos[1] @ baixo >= COSSENO_ANGULO:
            return angulo, forma[1] * esp[1] / (forma[0] * esp[0])


def _png(ds):
    import radai_recon3d
    from pydicom.pixels import apply_modality_lut

    plano = apply_modality_lut(ds.pixel_array, ds).astype(np.float32)
    if plano.shape != (int(ds.Rows), int(ds.Columns)):
        raise ValueError("Imagem incompatível.")
    if "WindowCenter" in ds and "WindowWidth" in ds:
        def primeiro(v):
            return float(v[0] if isinstance(v, pydicom.multival.MultiValue) else v)
        c, w = primeiro(ds.WindowCenter), primeiro(ds.WindowWidth)
        funcao = str(ds.get("VOILUTFunction", "LINEAR")).upper()
        if not math.isfinite(c) or not math.isfinite(w) or w <= 0:
            raise ValueError("Janela inválida.")
        if funcao == "LINEAR" and w >= 1:
            if w == 1:
                plano = (plano > c - 0.5).astype(np.float32)
                c, w = 0.5, 1
            else:
                c, w = c - 0.5, w - 1
        elif funcao == "SIGMOID":
            plano = 1 / (1 + np.exp(np.clip(-4 * (plano - c) / w, -80, 80)))
            c, w = 0.5, 1
        elif funcao != "LINEAR_EXACT":
            raise ValueError("Janela não suportada.")
    elif ds.get("VOILUTSequence"):
        from pydicom.pixels import apply_voi_lut
        plano = apply_voi_lut(plano.astype(np.int64), ds)
        profundidade = int(ds.VOILUTSequence[0].LUTDescriptor[2])
        w = float(2**profundidade - 1)
        c = w / 2
    else:
        lo, hi = np.percentile(plano, (0.5, 99.5))
        c, w = (lo + hi) / 2, max(hi - lo, 1)
    if ds.PhotometricInterpretation == "MONOCHROME1":
        plano, c = -plano.astype(np.float32), -c
    return radai_recon3d.para_png(plano, c, w)


def descobrir(ancora, candidatas, classificar, incidencias, matriz):
    pasta, uid = ancora
    if not pasta or not uid:
        return []

    originais = [ds for _, ds in _cabecalhos([pasta]) if str(ds.get("SeriesInstanceUID", "")) == str(uid)]
    if len(originais) < 2:
        return []
    origem = originais[0]
    identidade = _identidade(origem)
    meta_origem = classificar(origem)
    if (not all(identidade[i] for i in (0, 2, 3))
            or not all(_identidade(ds) == identidade for ds in originais)
            or not meta_origem["possivel_tof"] or not meta_origem["tridimensional"]
            or not meta_origem["original"]):
        return []
    sops = {str(ds.SOPInstanceUID) for ds in originais}
    planos = []
    for _, lao, cra in incidencias:
        direita, _, alto = np.asarray(matriz(lao, cra))
        planos.append(((lao, cra), direita, -alto))
    originais_tof, candidatos = set(), defaultdict(dict)
    raiz_ancora = Path(pasta).resolve()
    permitidas = defaultdict(set)
    permitidas[raiz_ancora].add(str(uid))
    for f, serie_uid in candidatas:
        if f and serie_uid:
            permitidas[Path(f).resolve()].add(str(serie_uid))
    for caminho, ds in _cabecalhos(permitidas):
        if _identidade(ds) != identidade:
            continue
        serie = str(ds.get("SeriesInstanceUID", ""))


        if not serie or (not caminho.is_relative_to(raiz_ancora) and not any(
                serie in uids and caminho.is_relative_to(raiz) for raiz, uids in permitidas.items())):
            continue
        meta = classificar(ds)
        if meta["possivel_tof"] and meta["tridimensional"] and meta["original"]:
            originais_tof.add(serie)
            continue
        try:
            if not _projecao_mr(ds):
                continue
            plano = _plano(ds, planos)
            if plano is None:
                continue
            series, fontes = _origens(ds)
            explicita = bool(series or fontes)
            if (series and series != {str(uid)}) or not fontes.issubset(sops):
                continue
            if not explicita and not _mesma_aquisicao(origem, ds):
                continue
            angulo, proporcao = plano
            candidatos[angulo][str(ds.SOPInstanceUID)] = (caminho, explicita, proporcao)
        except (AttributeError, TypeError, ValueError):
            continue
    saida = []
    for (lao, cra), itens in candidatos.items():
        opcoes = [(sop, item) for sop, item in itens.items() if item[1]]
        if not opcoes and originais_tof == {str(uid)}:
            opcoes = list(itens.items())
        if len(opcoes) != 1:
            continue
        sop, (caminho, _, proporcao) = opcoes[0]
        try:

            ds = pydicom.dcmread(caminho)
            if str(ds.get("SOPInstanceUID", "")) != sop or _identidade(ds) != identidade or not _projecao_mr(ds):
                continue
            if _plano(ds, planos) != ((lao, cra), proporcao):
                continue
            png = _png(ds)
        except (OSError, ValueError, AttributeError, TypeError, RuntimeError, NotImplementedError):
            continue
        saida.append({"lao": lao, "cra": cra, "proporcao": proporcao,
                      "png": base64.b64encode(png).decode("ascii")})
    return saida
