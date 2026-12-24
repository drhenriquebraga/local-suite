# -*- coding: utf-8 -*-
"""Estudo cardíaco: as câmaras da rede e a linha da DA, fora do RTSTRUCT.

Um NIfTI por série, em _RadAI/cardiaco ao lado da entrega. O volume guarda um rótulo por
estrutura, já suavizado, numa grade de 1 mm alinhada à TC. A linha da DA, a tabela de rótulos
e a procedência vão no cabeçalho do mesmo arquivo, em JSON, para uma gravação interrompida
nunca separar os dois.
Tudo aqui é rascunho sujeito a revisão médica.
"""
import gzip
import json
import os
import re
import tempfile
import time
import zlib

import numpy as np

FORMATO = 1
PASTA = ("_RadAI", "cardiaco")
AVISO = "Rascunho sujeito a revisão médica."
ORIGEM = {"camaras": "MOOSE clin_ct_cardiac", "apendice": "TotalSegmentator",
          "linha": "PRV LAD Coronary"}

ESTRUTURAS = ((1, "heart_myocardium", 1, (255, 157, 92)), (2, "heart_ventricle_left", 4, (205, 150, 255)),
              (3, "heart_ventricle_right", 5, (150, 170, 255)), (4, "heart_atrium_left", 2, (120, 226, 255)),
              (5, "heart_atrium_right", 3, (92, 214, 160)), (6, "aorta", 6, (255, 91, 91)),
              (7, "pulmonary_artery", 13, (79, 146, 255)), (8, "atrial_appendage_left", None, (255, 143, 206)))
COR_DA_LINHA = (255, 225, 77)
MAX_VOXELS = 96 * 1024 ** 2
MAX_TEXTO = 1024 ** 2

GRADE_MM, SUAVIZAR_MM, ALCANCE_MM, SOLTA_ML = 1.0, 3.0, 8.0, 2.0

MALHA_MM = 2.0


def caminho(pasta, uid):
    uid = str(uid or "")
    if not re.fullmatch(r"[0-9.]{1,64}", uid):
        raise ValueError("UID de série inválido")
    return os.path.join(str(pasta), *PASTA, uid + ".nii.gz")


def existe(pasta, uid):
    try:
        return os.path.isfile(caminho(pasta, uid))
    except (OSError, ValueError):
        return False


def _limpar(mapa, voxel_ml):
    """Peças soltas e furos fechados de menos de 2 mL passam para o que está em volta."""
    from scipy import ndimage as ndi
    trocar = ndi.binary_fill_holes(mapa > 0) & (mapa == 0)
    partes, n = ndi.label(trocar)
    if n:
        trocar = np.r_[False, np.bincount(partes.ravel())[1:] * voxel_ml < SOLTA_ML][partes]
    for rotulo, s in enumerate(ndi.find_objects(mapa), 1):
        if s is None:
            continue
        partes, n = ndi.label(mapa[s] == rotulo, np.ones((3, 3, 3), bool))
        if n > 1:
            volumes = np.bincount(partes.ravel())
            volumes[0] = 0
            solta = volumes * voxel_ml < SOLTA_ML
            solta[[0, volumes.argmax()]] = False
            trocar[s] |= solta[partes]
    if not trocar.any():
        return mapa
    caixa = tuple(slice(max(0, s.start - 1), s.stop + 1) for s in ndi.find_objects(trocar.view(np.uint8))[0])
    perto = ndi.distance_transform_edt(trocar[caixa], return_distances=False, return_indices=True)
    mapa = mapa.copy()
    mapa[caixa] = mapa[caixa][tuple(perto)]
    return mapa


def acabar(mapa, esp):
    """Mapa cru (z, y, x) -> mapa suave na grade de 1 mm, e o canto dele em mm a partir do canto do cru.

    Cada estrutura vira uma distância com sinal, suavizada e deslocada até recuperar o volume que
    a rede deu; onde duas disputam o voxel, ganha a que está mais dentro de si."""
    from scipy import ndimage as ndi
    esp = np.asarray(esp, float)
    passo = np.maximum(1, (1.2 * GRADE_MM / esp).astype(int))
    mapa, esp = mapa[::passo[0], ::passo[1], ::passo[2]], esp * passo
    mapa = _limpar(mapa, float(np.prod(esp)) / 1000)
    folga = np.ceil(ALCANCE_MM / esp).astype(int)
    mapa = np.pad(mapa, [(f, f) for f in folga.tolist()])
    forma = [int((n - 1) * e / GRADE_MM) + 1 for n, e in zip(mapa.shape, esp)]

    def campo(alvo, sigma=None):
        ocupa = ndi.find_objects(alvo.view(np.uint8))[0]
        s = tuple(slice(o.start - int(f), o.stop + int(f)) for o, f in zip(ocupa, folga))
        d = alvo[s]
        volume = float(d.sum()) * float(np.prod(esp))
        # GUARDA: a distância é medida em cada corte, sem somar os vizinhos; é assim que o corte grosso se liga ao
        # seguinte sem degrau.
        no_corte = (1e4, esp[1], esp[2])
        d = ndi.distance_transform_edt(d, sampling=no_corte) - ndi.distance_transform_edt(~d, sampling=no_corte)
        d = np.clip(d, -ALCANCE_MM, ALCANCE_MM).astype(np.float32)
        novo = []
        for eixo, q in enumerate(s):
            ini = int(np.ceil(q.start * esp[eixo] / GRADE_MM))
            fim = min(forma[eixo], int((q.stop - 1) * esp[eixo] / GRADE_MM) + 1)
            onde = np.arange(ini, fim) * GRADE_MM / esp[eixo] - q.start
            i = np.clip(onde.astype(int), 0, d.shape[eixo] - 2)
            f = (onde - i).astype(np.float32).reshape([-1 if e == eixo else 1 for e in range(3)])
            d = np.take(d, i, eixo) * (1 - f) + np.take(d, i + 1, eixo) * f
            novo.append(slice(ini, fim))

        sigma = sigma or min(SUAVIZAR_MM, max(1., .15 * (volume * 3 / 4 / np.pi) ** (1 / 3)))
        d = ndi.gaussian_filter(d, sigma / GRADE_MM, truncate=3., mode="nearest")
        n = min(max(int(round(volume / GRADE_MM ** 3)), 1), d.size - 1)
        d -= np.partition(d.ravel(), d.size - n)[d.size - n]
        return d, tuple(novo)

    melhor, suave = np.full(forma, -np.inf, np.float32), np.zeros(forma, np.uint8)
    for rotulo in np.unique(mapa[mapa > 0]).tolist():
        d, s = campo(mapa == rotulo)
        ganha = d > melhor[s]
        melhor[s][ganha] = d[ganha]
        suave[s][ganha] = rotulo

    d, s = campo(mapa > 0, 1.)
    fora = melhor < 0
    fora[s] &= d < 0
    suave[fora] = 0
    return _limpar(suave, GRADE_MM ** 3 / 1000), -folga * esp


def montar(uid, recorte, camaras, apendice=None, linha=None, dados=None, versao=""):
    """Bytes do arquivo. `recorte` é a TC SimpleITK na grade das câmaras; a linha vem em mm LPS."""
    import nibabel as nib
    mapa = np.zeros(camaras.shape, np.uint8)
    for rotulo, _chave, fonte, _cor in ESTRUTURAS:
        if fonte is not None:
            mapa[camaras == fonte] = rotulo
    if apendice is not None:
        # GUARDA: um rótulo por voxel; o apêndice toma do átrio esquerdo e do fundo, nunca do ventrículo.
        mapa[np.asarray(apendice, bool) & ((mapa == 0) | (mapa == 4))] = 8
    from scipy import ndimage
    ocupa = ndimage.find_objects((mapa > 0).view(np.uint8))
    if not ocupa:
        raise ValueError("nenhuma câmara no recorte")
    esp, direcao = np.array(recorte.GetSpacing())[::-1], np.array(recorte.GetDirection()).reshape(3, 3)
    mapa, canto = acabar(mapa[ocupa[0]], esp)
    canto = canto + esp * [s.start for s in ocupa[0]]
    caixa = tuple(slice(max(0, s.start - 2), s.stop + 2) for s in ndimage.find_objects((mapa > 0).view(np.uint8))[0])
    afim = np.eye(4)
    afim[:3, :3] = direcao * GRADE_MM
    afim[:3, 3] = recorte.GetOrigin() + direcao @ (canto + GRADE_MM * np.array([s.start for s in caixa]))[::-1]
    presentes = set(np.unique(mapa).tolist())
    texto = {"formato": FORMATO, "serie": str(uid), "estruturas": [
                 {"rotulo": r, "chave": k} for r, k, _f, _c in ESTRUTURAS if r in presentes],
             "linha_da": {"coordenadas": "LPS_mm",
                          "pontos": [[round(float(v), 2) for v in p] for p in (linha if linha is not None else ())]},
             "acabamento": {"grade_mm": GRADE_MM, "suavizar_mm": SUAVIZAR_MM, "solta_ml": SOLTA_ML},
             "origem": ORIGEM, "programa": str(versao), "gravado": time.strftime("%Y-%m-%dT%H:%M:%S"),
             "aviso": AVISO}
    texto["linha_da"].update(dados or {})
    # GUARDA: o NIfTI guarda o mundo em RAS; a tela e o DICOM usam LPS.
    img = nib.Nifti1Image(np.ascontiguousarray(mapa[caixa].transpose(2, 1, 0)), np.diag([-1., -1., 1., 1.]) @ afim)
    img.header.set_xyzt_units("mm")
    img.header.extensions.append(nib.nifti1.Nifti1Extension("comment", json.dumps(texto, ensure_ascii=True).encode("ascii")))
    return gzip.compress(img.to_bytes(), 6, mtime=0)


def publicar(conteudo, pasta, uid, conferir=None):
    alvo = caminho(pasta, uid)
    os.makedirs(os.path.dirname(alvo), exist_ok=True)
    fd, parcial = tempfile.mkstemp(prefix="cardiaco-", suffix=".parcial", dir=os.path.dirname(alvo))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(conteudo)
            f.flush()
            os.fsync(f.fileno())
        if conferir:
            conferir()
        os.replace(parcial, alvo)
    finally:
        if os.path.exists(parcial):
            os.remove(parcial)
    return alvo


def _serie_do_rt(rt):
    import pydicom
    ds = pydicom.dcmread(str(rt), stop_before_pixels=True, specific_tags=["ReferencedFrameOfReferenceSequence"])
    series = {str(serie.SeriesInstanceUID) for quadro in ds.get("ReferencedFrameOfReferenceSequence", ())
              for estudo in quadro.get("RTReferencedStudySequence", ())
              for serie in estudo.get("RTReferencedSeriesSequence", ())}
    if len(series) != 1:
        raise ValueError("o RTSTRUCT não aponta uma série única")
    return series.pop()


def entregar(saida, rt):
    """Grava o estudo depois do RTSTRUCT entregue. Uma falha aqui vai ao log e não muda a entrega."""
    estudo = getattr(saida, "estudo_cardiaco", None)
    if not estudo:
        return None
    saida.estudo_cardiaco = None
    try:
        uid = _serie_do_rt(rt)
        conteudo = montar(uid, versao=saida.versao, **estudo)
        levar = getattr(saida, "levar_estudo_cardiaco", None)
        if levar:
            levar(conteudo, uid)
        else:
            publicar(conteudo, saida.destino, uid, saida.conferir_promocao)
        saida.estudo_cardiaco_gravado = True
        saida.log("Estudo cardíaco gravado em _RadAI, fora do RTSTRUCT (%s)."
                  % ("câmaras e linha da DA" if estudo.get("linha") is not None else "câmaras, sem a linha da DA"))
        return uid
    except Exception as erro:
        saida.log("Aviso: estudo cardíaco não gravado (%s: %s). A entrega não mudou."
                  % (type(erro).__name__, str(erro)[:120]))
        return None


def ler(pasta, uid):
    """Volume (z, y, x), espaçamento, origem e direção em LPS, e o texto do cabeçalho."""
    import nibabel as nib
    limite = MAX_VOXELS + MAX_TEXTO + 4096
    try:
        with open(caminho(pasta, uid), "rb") as f, gzip.GzipFile(fileobj=f) as g:
            bruto = g.read(limite + 1)
    except zlib.error as erro:
        raise ValueError("estudo cardíaco danificado") from erro
    if len(bruto) > limite:
        raise ValueError("estudo cardíaco grande demais")
    img = nib.Nifti1Image.from_bytes(bruto)
    if len(img.shape) != 3 or img.get_data_dtype() != np.uint8 or not img.header.extensions:
        raise ValueError("estudo cardíaco em formato desconhecido")
    conteudo = img.header.extensions[0].get_content()
    if isinstance(conteudo, bytes):
        conteudo = conteudo.rstrip(b"\0").decode("ascii")
    texto = json.loads(conteudo)
    if not isinstance(texto, dict) or texto.get("formato") != FORMATO or texto.get("serie") != str(uid):
        raise ValueError("estudo cardíaco de outra série ou de outro formato")
    afim = np.diag([-1., -1., 1., 1.]) @ img.affine
    esp = np.linalg.norm(afim[:3, :3], axis=0)
    return np.asarray(img.dataobj).transpose(2, 1, 0), esp[::-1], afim[:3, 3], afim[:3, :3] / esp, texto


def _superficie(campo):
    """Superfície de `campo` < 0: um ponto por célula cortada e um quadrado por aresta cortada, em índice (x, y, z).

    Tem um terço das faces da malha de impressão no mesmo passo, e a quina fina sai sem dentes."""
    campo = np.ascontiguousarray(campo.transpose(2, 1, 0))
    pesos = np.array([campo.shape[1] * campo.shape[2], campo.shape[2], 1])
    quadros, pontos = [], []
    for eixo in np.eye(3, dtype=int):
        u, v = np.roll(eixo, 1), np.roll(eixo, 2)
        onde = np.argwhere(np.diff(campo < 0, axis=int(eixo.argmax())))
        a, b = campo[tuple(onde.T)], campo[tuple((onde + eixo).T)]
        cantos = np.stack([(onde - d) @ pesos for d in (0 * u, u, u + v, v)], 1)
        cantos[b < 0] = cantos[b < 0][:, ::-1]
        quadros.append(cantos)
        pontos.append(np.repeat(onde + eixo * (a / (a - b))[:, None], 4, axis=0))
    _celulas, quadros = np.unique(np.concatenate(quadros), return_inverse=True)
    quadros, pontos = quadros.ravel(), np.concatenate(pontos)
    pontos = np.stack([np.bincount(quadros, p) for p in pontos.T], 1) / np.bincount(quadros)[:, None]
    return pontos, quadros.reshape(-1, 4)[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3)


def _alisar(pontos, faces, voltas=12):
    """Tira da malha o degrau do voxel. O passo de volta impede que a superfície encolha."""
    from scipy import sparse
    n, a, b = len(pontos), faces.ravel(), np.roll(faces, 1, axis=1).ravel()
    vizinhos = sparse.csr_matrix((np.ones(2 * len(a)), (np.r_[a, b], np.r_[b, a])), shape=(n, n))
    media = sparse.diags(1 / np.maximum(1, np.asarray(vizinhos.sum(1)).ravel())) @ vizinhos
    for _ in range(voltas):
        for passo in (.5, -.53):
            pontos = pontos + passo * (media @ pontos - pontos)
    return pontos


def cena(pasta, uid, conferir=None):
    """Superfícies e linha para o visor, em mm LPS."""
    import radai_recon3d as recon
    from scipy import ndimage
    mapa, esp, origem, direcao, texto = ler(pasta, uid)
    conhecidas = {r: (k, c) for r, k, _f, c in ESTRUTURAS}
    caixas = ndimage.find_objects(mapa, max_label=max(conhecidas))
    malhas = []
    for item in texto["estruturas"]:
        if conferir:
            conferir()
        rotulo = item.get("rotulo")
        if rotulo not in conhecidas or caixas[rotulo - 1] is None:
            continue
        chave, cor = conhecidas[rotulo]
        folga = np.ceil(3 * MALHA_MM / esp).astype(int)
        m = np.pad(mapa[caixas[rotulo - 1]] == rotulo, [(f, f) for f in folga.tolist()])
        campo = .5 - ndimage.gaussian_filter(m.astype(np.float32), MALHA_MM / esp, truncate=3.)
        passo = np.maximum(1, np.rint(MALHA_MM / esp)).astype(int)
        campo = campo[::passo[0], ::passo[1], ::passo[2]]
        if not (campo < 0).any():
            continue
        canto = esp * ([s.start for s in caixas[rotulo - 1]] - folga)

        pontos, faces = recon._mascara_em_lps(*_superficie(campo), esp * passo, origem, direcao, canto + esp * passo)
        malhas.append(dict(roi=chave, name=chave, color=list(cor), geometry_revision=0, coordinate_system="LPS_mm",
                           vertices=np.round(_alisar(pontos, faces), 2).tolist(), faces=faces.tolist()))
    pontos = np.asarray(texto.get("linha_da", {}).get("pontos") or [], float).reshape(-1, 3)
    linhas = []
    if len(pontos) > 1 and np.isfinite(pontos).all():
        linhas.append(dict(roi="linha_da", name="linha_da", color=list(COR_DA_LINHA), points=pontos.tolist()))
    return dict(meshes=malhas, curves=linhas, skipped=[], revision=0)
