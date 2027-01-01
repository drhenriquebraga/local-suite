"""DICOM para NIfTI na The Forge: a série de imagem (TC ou RM) vira imagem.nii.gz, e cada estrutura de um RTSTRUCT
ou de um SEG vira uma máscara binária na grade da imagem, em estruturas/<nome>.nii.gz.

Serve ao download de coleções públicas em DICOM e à importação de exames do próprio serviço. Não grava nenhum campo
de identificação: o caso recebe um id neutro de quem chama, e a ficha guarda só a geometria e os nomes das estruturas.
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

import numpy as np
import pydicom
import SimpleITK as sitk
from pydicom.errors import InvalidDicomError
from skimage.draw import polygon as preencher_poligono

MODALIDADES_IMAGEM = {"CT": "TC", "MR": "RM"}


def nome_de_arquivo(nome):
    t = unicodedata.normalize("NFKD", str(nome)).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9_-]+", "_", t).strip("_")
    return t[:60] or "estrutura"


def _cabecalho(arq):
    try:
        return pydicom.dcmread(str(arq), stop_before_pixels=True)
    except (InvalidDicomError, OSError, AttributeError, ValueError):
        return None


def _referencias_rtstruct(ds):
    refs = set()
    for fr in getattr(ds, "ReferencedFrameOfReferenceSequence", []):
        for est in getattr(fr, "RTReferencedStudySequence", []):
            for ser in getattr(est, "RTReferencedSeriesSequence", []):
                refs.add(str(ser.SeriesInstanceUID))
    return refs


def _referencias_seg(ds):
    refs = {str(s.SeriesInstanceUID) for s in getattr(ds, "ReferencedSeriesSequence", []) if getattr(s, "SeriesInstanceUID", None)}
    return refs


def varrer(pasta):
    """Agrupa os arquivos DICOM de uma pasta (com subpastas) em séries de imagem e conjuntos de estruturas."""
    imagens = defaultdict(lambda: dict(arquivos=[]))
    estruturas = []
    for arq in sorted(Path(pasta).rglob("*")):
        if not arq.is_file() or arq.suffix.lower() in (".json", ".txt", ".csv", ".nii", ".gz", ".zip", ".xml"):
            continue
        ds = _cabecalho(arq)
        if ds is None or "Modality" not in ds:
            continue
        mod = str(ds.Modality)
        if mod in MODALIDADES_IMAGEM:
            s = imagens[str(ds.SeriesInstanceUID)]
            s["arquivos"].append(arq)
            s.setdefault("instancias", {})[str(ds.SOPInstanceUID)] = tuple(map(float, ds.ImagePositionPatient))
            s["uid"] = str(ds.SeriesInstanceUID)
            s.update(modalidade=mod, estudo=str(getattr(ds, "StudyInstanceUID", "")),
                     quadro=str(getattr(ds, "FrameOfReferenceUID", "")), descricao=str(getattr(ds, "SeriesDescription", "")),
                     numero=str(getattr(ds, "SeriesNumber", "")))
        elif mod == "RTSTRUCT":
            estruturas.append(dict(tipo="RTSTRUCT", arquivo=arq, refs=_referencias_rtstruct(ds),
                                   quadros={str(f.FrameOfReferenceUID) for f in getattr(ds, "ReferencedFrameOfReferenceSequence", [])},
                                   estudo=str(getattr(ds, "StudyInstanceUID", ""))))
        elif mod == "SEG":
            estruturas.append(dict(tipo="SEG", arquivo=arq, refs=_referencias_seg(ds), estudo=str(getattr(ds, "StudyInstanceUID", "")),
                                   quadro=str(getattr(ds, "FrameOfReferenceUID", ""))))
    return dict(imagens), estruturas


def casar(imagens, estruturas):
    """Só associa uma estrutura a uma série inequivocamente identificada."""
    pares = {uid: [] for uid in imagens}
    for e in estruturas:
        refs = e.get("refs") or set()
        quadros = e.get("quadros") or ({e["quadro"]} if e.get("quadro") else set())
        candidatos = [(uid, serie) for uid, serie in imagens.items()
                      if (uid in refs if refs else e.get("estudo") and e["estudo"] == serie.get("estudo"))]
        validos = [uid for uid, serie in candidatos if serie.get("quadro") and quadros == {serie["quadro"]}]
        if len(validos) == 1 and len(refs) <= 1:
            pares[validos[0]].append(e)
        else:
            for _, serie in candidatos:
                serie.setdefault("falhas", []).append(e["tipo"] + " sem série e referencial inequívocos.")
    return [(uid, serie, pares[uid]) for uid, serie in imagens.items()]


def ler_serie(arquivos):
    """Lê a série na ordem da normal do corte; a reescala (HU) é aplicada pelo SimpleITK."""
    posicoes, geometria, quadro = [], None, None
    for arq in arquivos:
        ds = pydicom.dcmread(str(arq), stop_before_pixels=True)
        iop = np.array([float(v) for v in ds.ImageOrientationPatient])
        g = np.r_[iop, np.asarray(ds.PixelSpacing, float), ds.Rows, ds.Columns]
        if geometria is not None and (not np.allclose(g, geometria, atol=1e-5, rtol=0)
                                      or quadro != str(getattr(ds, "FrameOfReferenceUID", ""))):
            raise ValueError("Geometria ou referencial variável na série.")
        geometria, quadro = g, str(getattr(ds, "FrameOfReferenceUID", ""))
        normal = np.cross(iop[:3], iop[3:])
        posicoes.append((float(np.dot(normal, [float(v) for v in ds.ImagePositionPatient])), str(arq)))
    posicoes.sort()
    # GUARDA: duas fatias na mesma posição (série com reconstruções repetidas) quebram o espaçamento do volume.
    unicos, vistos = [], set()
    for z, arq in posicoes:
        chave = round(z, 3)
        if chave in vistos:
            raise ValueError("Cortes repetidos na mesma posição.")
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(arq)
    leitor = sitk.ImageSeriesReader()
    leitor.SetFileNames(unicos)
    img = leitor.Execute()
    for k, arq in enumerate(unicos):
        pos = pydicom.dcmread(arq, stop_before_pixels=True).ImagePositionPatient
        if not np.allclose(img.TransformIndexToPhysicalPoint((0, 0, k)), np.array(pos, float), atol=1e-2, rtol=0):
            raise ValueError("Cortes fora da grade uniforme da imagem.")
    return img


def _matriz(img):
    d = np.array(img.GetDirection(), float).reshape(3, 3)
    return np.linalg.inv(d @ np.diag(img.GetSpacing())), np.array(img.GetOrigin(), float)


def para_indice(img, pontos_mm):
    inv, origem = _matriz(img)
    return (inv @ (np.asarray(pontos_mm, float) - origem).T).T


def conferir_instancias(refs, serie, img, k=None):
    """Cada imagem citada é da série e, com k, é a daquele corte."""
    for ref in refs:
        uid = str(ref.ReferencedSOPInstanceUID)
        pos = (serie or {}).get("instancias", {}).get(uid)
        if pos is None or k is not None and abs(para_indice(img, [pos])[0, 2] - k) > .01:
            raise ValueError("Instância de referência não corresponde ao corte.")


def rtstruct_para_mascaras(arquivo, img, serie=None, falhas=None):
    ds = pydicom.dcmread(str(arquivo))
    rois = {int(r.ROINumber): r for r in getattr(ds, "StructureSetROISequence", [])}
    nx, ny, nz = img.GetSize()
    saida = {}
    for rc in getattr(ds, "ROIContourSequence", []):
        numero = int(rc.ReferencedROINumber)
        roi = rois.get(numero)
        nome = str(getattr(roi, "ROIName", f"ROI_{numero}")).strip()
        try:
            if serie and (not serie.get("quadro") or str(getattr(roi, "ReferencedFrameOfReferenceUID", "")) != serie["quadro"]):
                raise ValueError("Referencial espacial divergente.")
            contornos = getattr(rc, "ContourSequence", [])
            tipos = {str(getattr(c, "ContourGeometricType", "")) for c in contornos}
            if tipos not in ({"CLOSED_PLANAR"}, {"CLOSEDPLANAR_XOR"}):
                raise ValueError("Contorno aberto, ausente ou misto sem suporte: " + ", ".join(sorted(tipos)))
            m = np.zeros((nz, ny, nx), bool)
            for c in contornos:
                pts = np.asarray(c.ContourData, float).reshape(-1, 3)
                if len(pts) < 3 or int(getattr(c, "NumberOfContourPoints", len(pts))) != len(pts) or not np.isfinite(pts).all():
                    raise ValueError("Número ou coordenadas de pontos inválidos.")
                ijk = para_indice(img, pts)
                k = int(round(ijk[0, 2]))
                if (not 0 <= k < nz or np.max(np.abs(ijk[:, 2] - k)) > .01
                        or np.any(ijk[:, :2] < -.5) or np.any(ijk[:, :2] > [nx - .5, ny - .5])):
                    raise ValueError("Polígono fora da grade ou não coplanar.")
                conferir_instancias(getattr(c, "ContourImageSequence", []), serie, img, k)
                rr, cc = preencher_poligono(ijk[:, 1], ijk[:, 0], shape=(ny, nx))
                if "CLOSEDPLANAR_XOR" in tipos:
                    m[k, rr, cc] ^= True
                else:
                    m[k, rr, cc] = True
            if not m.any():
                raise ValueError("ROI sem voxels representáveis.")
            saida[_sem_repetir(saida, nome)] = m
        except (ValueError, IndexError, AttributeError) as erro:
            if falhas is None:
                raise
            falhas.append(f"ROI {numero}: {erro}")
    return saida


def seg_para_mascaras(arquivo, img, serie=None, falhas=None):
    ds = pydicom.dcmread(str(arquivo))
    if serie and (not serie.get("quadro") or str(getattr(ds, "FrameOfReferenceUID", "")) != serie["quadro"]):
        raise ValueError("Referencial espacial do SEG divergente.")
    rotulos = {int(s.SegmentNumber): str(s.SegmentLabel).strip() for s in ds.SegmentSequence}
    pix = ds.pixel_array
    if pix.ndim == 2:
        pix = pix[None]
    tipo = str(getattr(ds, "SegmentationType", "BINARY"))
    if tipo not in ("BINARY", "FRACTIONAL") or len(pix) != len(ds.PerFrameFunctionalGroupsSequence):
        raise ValueError("Tipo ou número de quadros do SEG sem suporte.")
    limiar = .5 * float(ds.MaximumFractionalValue) if tipo == "FRACTIONAL" else 0
    compartilhado = (getattr(ds, "SharedFunctionalGroupsSequence", None) or [None])[0]
    direcao = np.array(img.GetDirection()).reshape(3, 3)[:, :2].T.ravel()
    nx, ny, nz = img.GetSize()
    # GUARDA: a referência comum a todos os quadros cita a série inteira; só a do próprio quadro aponta o corte dele.
    for derivacao in getattr(compartilhado, "DerivationImageSequence", None) or []:
        conferir_instancias(getattr(derivacao, "SourceImageSequence", []), serie, img)
    mapas, recusados = {}, set()
    for i, fg in enumerate(ds.PerFrameFunctionalGroupsSequence):
        def grupo(chave):
            seq = getattr(fg, chave, None) or getattr(compartilhado, chave, None)
            if not seq:
                raise ValueError("Geometria incompleta: " + chave)
            return seq[0]
        num = int(grupo("SegmentIdentificationSequence").ReferencedSegmentNumber)
        if num not in rotulos:
            raise ValueError("Número de segmento desconhecido.")
        try:
            esp = grupo("PixelMeasuresSequence").PixelSpacing
            iop = grupo("PlaneOrientationSequence").ImageOrientationPatient
            if (not np.allclose(np.array(iop, float), direcao, rtol=0, atol=1e-5)
                    or not np.allclose(np.array(esp, float), img.GetSpacing()[:2][::-1], atol=1e-4, rtol=0)):
                raise ValueError("Orientação ou espaçamento diferente da grade nativa.")
            origem = para_indice(img, [grupo("PlanePositionSequence").ImagePositionPatient])[0]
            if not np.allclose(origem, np.rint(origem), atol=.01, rtol=0):
                raise ValueError("Quadro desalinhado com o centro dos voxels.")
            x, y, z = map(int, np.rint(origem))
            h, w = pix[i].shape
            if not (0 <= z < nz and 0 <= x <= nx - w and 0 <= y <= ny - h):
                raise ValueError("Quadro fora da grade da imagem.")
            for derivacao in getattr(fg, "DerivationImageSequence", None) or []:
                conferir_instancias(getattr(derivacao, "SourceImageSequence", []), serie, img, z)
            if num not in mapas:
                mapas[num] = np.zeros((nz, ny, nx), bool)
            mapas[num][z, y:y+h, x:x+w] |= pix[i] > limiar
        except (ValueError, AttributeError, IndexError) as erro:
            if falhas is None:
                raise
            if num not in recusados:
                falhas.append(f"SEG {num}: {erro}")
            recusados.add(num)
    saida = {}
    for num, m in mapas.items():
        if num not in recusados and m.any():
            saida[_sem_repetir(saida, rotulos[num])] = m
    return saida


def _sem_repetir(ja, nome):
    novo, n = nome, 2
    while novo in ja:
        novo, n = f"{nome}_{n}", n + 1
    return novo


def gravar_imagem(img, caminho, modalidade):
    if modalidade == "CT":
        img = sitk.Cast(sitk.Clamp(img, sitk.sitkFloat32, -32768, 32767), sitk.sitkInt16)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(img, str(caminho), True)


def gravar_mascaras(mascaras, img, pasta):
    pasta.mkdir(parents=True, exist_ok=True)
    nomes = {}
    for nome, arr in mascaras.items():
        arquivo = _sem_repetir(set(nomes.values()), nome_de_arquivo(nome))
        m = sitk.GetImageFromArray(arr.astype(np.uint8))
        m.CopyInformation(img)
        sitk.WriteImage(m, str(pasta / f"{arquivo}.nii.gz"), True)
        nomes[nome] = arquivo
    return nomes


def converter_caso(serie, conjuntos, destino):
    """Converte uma série de imagem e os conjuntos de estruturas dela para destino/imagem.nii.gz e destino/estruturas/.
    Devolve a ficha do caso, sem dado de identificação."""
    img = ler_serie(serie["arquivos"])
    gravar_imagem(img, destino / "imagem.nii.gz", serie["modalidade"])
    mascaras, falhas = {}, list(serie.get("falhas", []))
    for e in conjuntos:
        try:
            if e.get("refs") and e["refs"] != {serie.get("uid")}:
                raise ValueError("Série de referência divergente.")
            converter = rtstruct_para_mascaras if e["tipo"] == "RTSTRUCT" else seg_para_mascaras
            novas = converter(e["arquivo"], img, serie, falhas)
        except (ValueError, KeyError, AttributeError, IndexError) as erro:
            falhas.append(f"{e['tipo']}: {erro}")
            continue
        for nome, m in novas.items():
            mascaras[_sem_repetir(mascaras, nome)] = m
    arquivos = gravar_mascaras(mascaras, img, destino / "estruturas")
    ficha = dict(modalidade=MODALIDADES_IMAGEM[serie["modalidade"]], forma=list(img.GetSize()),
                 espacamento_mm=[round(v, 4) for v in img.GetSpacing()],
                 estruturas={a: n for n, a in arquivos.items()}, origem_estruturas=sorted({e["tipo"] for e in conjuntos}),
                 falhas=falhas)
    (destino / "ficha.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=1), encoding="utf-8")
    return ficha
