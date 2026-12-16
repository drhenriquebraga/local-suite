# -*- coding: utf-8 -*-
"""Junção axial entre tronco e medula na grade física da TC de origem."""
import numpy as np
from scipy import ndimage as ndi

TRONCO = "brain_brainstem"
MEDULA = "spinal_cord"
OSSOS = ("vertebrae_C1", "vertebrae_C2", "skull")


def grade_axial(imagens, grade):
    if grade is None or len(imagens) < 2 or grade.eixo_sinal("sup")[0] != 0:
        return False
    direcao = np.asarray(imagens[0].ImageOrientationPatient, float).reshape(2, 3)
    normal = np.cross(*direcao)
    if abs(abs(normal[2]) - 1) > 1.e-5:
        return False
    posicoes = np.asarray([i.ImagePositionPatient for i in imagens], float)
    incremento = [0., 0., grade.eixo_sinal("sup")[1] * grade.spacing[0]]
    return (np.allclose(np.diff(posicoes, axis=0), incremento, atol=.01, rtol=0) and
            all(np.allclose(np.asarray(i.ImageOrientationPatient, float), direcao.ravel(), atol=1.e-5)
                and np.allclose(i.PixelSpacing, grade.spacing[1:], atol=.001) for i in imagens))


def _campo(mascara, passo):
    return (ndi.distance_transform_edt(mascara, sampling=passo) -
            ndi.distance_transform_edt(~mascara, sampling=passo))


def _ancora(mascara, ponta, sentido, profundidade_mm, dz):
    inicio = max(1, round(profundidade_mm / dz))
    janela = max(1, round(7.5 / dz))
    areas = mascara.sum(axis=(1, 2))
    indices = ponta + sentido * np.arange(inicio + 1, inicio + janela + 1)
    if min(indices) < 0 or max(indices) >= len(areas):
        return None
    referencia = np.median(areas[indices])
    for deslocamento in range(inicio, inicio + janela + 1):
        z = ponta + sentido * deslocamento
        indices = z + sentido * np.arange(3)
        if min(indices) < 0 or max(indices) >= len(areas):
            continue
        bloco = areas[indices]
        if min(bloco) and min(bloco) >= .72 * referencia and max(bloco) <= 1.36 * min(bloco):
            if all(ndi.label(mascara[i])[1] == 1 for i in indices):
                return z
    return None


def _perfil(mascara, z, sentido, passo):
    centro = np.asarray(ndi.center_of_mass(mascara[z]))
    perfis = []
    for i in range(3):
        corte = mascara[z + i * sentido]
        perfis.append(ndi.shift(_campo(corte, passo), centro - ndi.center_of_mass(corte),
                                order=1, mode="nearest", prefilter=False))
    return ndi.gaussian_filter(np.median(perfis, axis=0), .75 / passo, mode="nearest"), centro


def reconstruir(tronco, medula, ossos, grade):
    """Devolve apenas os cortes alterados no referencial DICOM, ou o motivo da conservação."""
    import engine
    forma = tronco.shape
    if medula.shape != forma or any(m.shape != forma or not m.any() for m in ossos):
        return None, "marcos ausentes ou fora da grade"
    lt, lm = tronco.limites_ativos(), medula.limites_ativos()
    if lt is None or lm is None:
        return None, "contorno de partida vazio"
    sinal = grade.eixo_sinal("sup")[1]
    dz, dy, dx = grade.spacing
    passo = np.array([dy, dx])
    ponta_t = lt[0][0 if sinal == 1 else 1]
    ponta_m = lm[0][1 if sinal == 1 else 0]
    topo = ossos[1].limites_ativos()[0][1 if sinal == 1 else 0]
    if max(abs(ponta_t - topo), abs(ponta_m - topo)) * dz > 13.5:
        return None, "extremos distantes do topo de C2"
    if ponta_m == topo and ponta_t == topo + sinal:
        inferior, superior = medula.fatia_z(ponta_m), tronco.fatia_z(ponta_t)
        menor = min(inferior.sum(), superior.sum())
        if ((inferior & superior).sum() >= .72 * menor and
                ndi.label(inferior)[1] == ndi.label(superior)[1] == 1):
            return None, "junção contínua já dividida no topo de C2"
    margem = int(np.ceil(30 / dz)) + 3
    zi, zf = max(0, min(ponta_t, ponta_m)-margem), min(forma[0], max(ponta_t, ponta_m)+margem+1)
    if not 0 < topo < forma[0]-1:
        return None, "C2 truncada pela aquisição"

    caixa = [slice(zi, zf)]
    for eixo in (1, 2):
        folga = max(3, int(np.ceil(12 / grade.spacing[eixo])))
        caixa.append(slice(max(0, min(lt[eixo][0], lm[eixo][0])-folga),
                           min(forma[eixo], max(lt[eixo][1], lm[eixo][1])+folga+1)))
    caixa = tuple(caixa)
    a, b = (m.recorte(caixa)[::sinal] for m in (tronco, medula))
    t, m, lim = [(z-zi if sinal == 1 else zf-1-z) for z in (ponta_t, ponta_m, topo)]
    lim += 1
    alto = _ancora(a, t, 1, 6, dz)
    if alto is None:
        alto = _ancora(a, t, 1, 4.5, dz)
    baixo = _ancora(b, m, -1, 13.5, dz)
    if alto is None or baixo is None or not baixo < lim <= alto:
        return None, "âncoras estáveis insuficientes ao redor de C2"
    fc, cc = _perfil(b, baixo, -1, passo)
    ft, ct = _perfil(a, alto, 1, passo)
    if np.linalg.norm((ct-cc)*passo) > (alto-baixo)*dz:
        return None, "desalinhamento dos extremos"
    osso = np.logical_or.reduce([o.recorte(caixa)[::sinal] for o in ossos])
    u, v = a.copy(), b.copy()
    for z in range(baixo+1, alto):
        f = (z-baixo)/(alto-baixo)
        vc = ndi.shift(fc, f*(ct-cc), order=1, mode="nearest", prefilter=False)
        vt = ndi.shift(ft, (1-f)*(cc-ct), order=1, mode="nearest", prefilter=False)
        q = (1-f)*vc + f*vt
        origem = a[z] | b[z]
        if min(z-baixo, alto-z)*dz < 3 and origem.any():
            q = .5*q + .5*_campo(origem, passo)
        corte = (q >= 0) & (~osso[z] | origem)
        u[z], v[z] = (corte, False) if z >= lim else (False, corte)
    faixa = slice(baixo, alto+1)
    inteiro = (u | v)[faixa]
    if ((u[faixa] & v[faixa]).any() or ndi.label(inteiro)[1] != 1 or
            not (v[lim-1] & u[lim]).any() or
            not all((p & q).any() for p, q in zip(inteiro, inteiro[1:])) or
            any(ndi.label(c)[1] != 1 for c in inteiro)):
        return None, "continuidade por face insuficiente"
    alteradas = np.flatnonzero(((u != a) | (v != b)).any(axis=(1, 2)))
    indices = {int(zi+z if sinal == 1 else zf-1-z) for z in alteradas}
    if not indices:
        return None, "junção já contínua"
    novas = [engine.MascaraCompacta(forma, caixa, r[::sinal]) for r in (u, v)]
    return (novas, indices, topo), None


def finalizar(ds, imagens, grade, mapa, ossos, plano, dxdy, tps, nivel=4):
    """Troca o par atomicamente e confere a releitura com a convenção de cada ROI."""
    import engine
    nomes = [mapa[k] for k in (TRONCO, MEDULA)]
    if not grade_axial(imagens, grade):
        return {"aplicada": False, "motivo": "série sem grade axial regular"}
    por_nome = {str(r.ROIName): r for r in ds.StructureSetROISequence}
    if any(getattr(por_nome.get(n), "ROIGenerationAlgorithm", "") != "AUTOMATIC" for n in nomes):
        return {"aplicada": False, "motivo": "par incompleto ou com contorno não automático"}
    forma = (len(imagens), int(imagens[0].Rows), int(imagens[0].Columns))
    originais = engine._raster_do_dataset(ds, imagens, grade, forma, nomes, plano)
    if any(n not in originais for n in nomes):
        return {"aplicada": False, "motivo": "par incompleto no RTSTRUCT"}
    proposta, motivo = reconstruir(*(originais[n] for n in nomes), ossos, grade)
    if proposta is None:
        return {"aplicada": False, "motivo": motivo}
    novas, fatias, topo = proposta
    por_numero = {int(r.ReferencedROINumber): r for r in ds.ROIContourSequence}
    rois = [por_numero[int(por_nome[n].ROINumber)] for n in nomes]
    copia = [r.ContourSequence for r in rois]

    pronto = False
    try:
        for n, r, nova in zip(nomes, rois, novas):
            alteradas = {z for z in fatias if not np.array_equal(nova.fatia_z(z), originais[n].fatia_z(z))}
            if alteradas:
                engine._trocar_mascara_terminal(ds, imagens, n, int(r.ReferencedROINumber), nova,
                    r.ROIDisplayColor, plano, dxdy, fatias=alteradas, por_imagem=True, tps_recuo=tps,
                    suavizar_aneis=True, nivel=nivel)
        relidas = engine._raster_do_dataset(ds, imagens, grade, forma, nomes, plano)
        for n, nova in zip(nomes, novas):
            if any(not np.array_equal(nova.fatia_z(z), relidas[n].fatia_z(z)) for z in fatias):
                return {"aplicada": False, "motivo": "releitura divergente dos cortes reconstruídos"}
        pronto = True
    finally:
        if not pronto:
            for r, anterior in zip(rois, copia):
                r.ContourSequence = anterior
    for n in nomes:
        roi = por_nome[n]
        descricao = str(getattr(roi, "ROIDescription", "") or "")
        roi.ROIDescription = engine._para_dicom(descricao[:930] + " Juncao tronco-medula interpolada; divisao no topo da C2 nativa.")
    return {"aplicada": True, "topo_c2_indice": int(topo), "fatias": sorted(fatias)}
