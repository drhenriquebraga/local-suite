# -*- coding: utf-8 -*-
"""Junção axial entre tronco e medula na grade física da TC de origem."""
import numpy as np
from scipy import ndimage as ndi

import radai_geom

TRONCO = "brain_brainstem"
MEDULA = "spinal_cord"
OSSOS = ("vertebrae_C1", "vertebrae_C2", "skull")
FONTES_DO_TRONCO = ("cubero_hn", "cranio_ct")
PRONTA = "junção contínua já dividida no topo de C2"
ESTAVEL = "junção já contínua"
OSSO_HU = 250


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
    # GUARDA: a estabilidade é conferida em 3 mm. Contada em cortes, a TC de corte grosso perde a âncora onde o tronco alarga.
    trecho = sentido * np.arange(max(1, round(3 / dz)) + 1)
    areas = mascara.sum(axis=(1, 2))
    indices = ponta + sentido * np.arange(inicio + 1, inicio + janela + 1)
    if min(indices) < 0 or max(indices) >= len(areas):
        return None
    referencia = np.median(areas[indices])
    for deslocamento in range(inicio, inicio + janela + 1):
        z = ponta + sentido * deslocamento
        indices = z + trecho
        if min(indices) < 0 or max(indices) >= len(areas):
            continue
        bloco = areas[indices]
        if min(bloco) and min(bloco) >= .72 * referencia and max(bloco) <= 1.36 * min(bloco):
            if all(ndi.label(mascara[i])[1] == 1 for i in indices):
                return z
    return None


def _perfil(corte, passo):
    """Campo da borda, centro e raio equivalente em pixels."""
    return (ndi.gaussian_filter(_campo(corte, passo), .75 / passo, mode="nearest"),
            np.asarray(ndi.center_of_mass(corte)), np.sqrt(corte.sum()))


def _maior_peca(corte):
    lab, n = ndi.label(corte)
    return corte if n < 2 else lab == 1 + np.bincount(lab.ravel())[1:].argmax()


def reconstruir(tronco, medula, ossos, grade):
    """Devolve o par inteiro, os cortes que mudaram e o topo de C2, ou o motivo da conservação."""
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
            return None, PRONTA
    if not 0 < topo < forma[0]-1:
        return None, "C2 truncada pela aquisição"

    caixa = [slice(0, forma[0])]
    for eixo in (1, 2):
        folga = max(3, int(np.ceil(12 / grade.spacing[eixo])))
        caixa.append(slice(max(0, min(lt[eixo][0], lm[eixo][0])-folga),
                           min(forma[eixo], max(lt[eixo][1], lm[eixo][1])+folga+1)))
    caixa = tuple(caixa)
    originais = [m.recorte(caixa)[::sinal] for m in (tronco, medula)]
    a, b = (radai_geom.preencher_buracos(m) for m in originais)
    t, m, lim = [(z if sinal == 1 else forma[0]-1-z) for z in (ponta_t, ponta_m, topo)]
    lim += 1
    alto = _ancora(a, t, 1, 6, dz)
    if alto is None:
        alto = _ancora(a, t, 1, 4.5, dz)
    baixo = _ancora(b, m, -1, 13.5, dz)
    if alto is None or baixo is None or not baixo < lim <= alto:
        return None, "âncoras estáveis insuficientes ao redor de C2"
    fc, cc, rc = _perfil(b[baixo], passo)
    ft, ct, rt = _perfil(a[alto], passo)
    if np.linalg.norm((ct-cc)*passo) > (alto-baixo)*dz:
        return None, "desalinhamento dos extremos"
    osso = np.logical_or.reduce([o.recorte(caixa)[::sinal] for o in ossos])
    u, v = a.copy(), b.copy()
    for z in range(baixo+1, alto):
        f = (z-baixo)/(alto-baixo)
        vc = ndi.shift(fc, f*(ct-cc), order=1, mode="nearest", prefilter=False)
        vt = ndi.shift(ft, (1-f)*(cc-ct), order=1, mode="nearest", prefilter=False)
        # GUARDA: a área vai de uma âncora à outra em passos iguais. No zero do campo, o anel inteiro de pixels entra de uma vez
        # e vira degrau entre dois cortes.
        corte = radai_geom._n_maiores((1-f)*vc + f*vt, round(((1-f)*rc + f*rt)**2))
        # GUARDA: osso só entra pela borda do canal. O que o rótulo de osso marca lá dentro é artéria com contraste.
        u[z] = v[z] = _maior_peca(ndi.binary_fill_holes(corte & ~osso[z]))
    u[:lim] = v[lim:] = False
    inteiro = (u | v)[baixo:alto+1]
    if (ndi.label(inteiro)[1] != 1 or not (v[lim-1] & u[lim]).any() or
            not all((p & q).any() for p, q in zip(inteiro, inteiro[1:])) or
            any(ndi.label(c)[1] != 1 for c in inteiro)):
        return None, "continuidade por face insuficiente"
    alteradas = np.flatnonzero(((u != originais[0]) | (v != originais[1])).any(axis=(1, 2)))
    indices = {int(z if sinal == 1 else forma[0]-1-z) for z in alteradas}
    if not indices:
        return None, ESTAVEL
    novas = [engine.MascaraCompacta(forma, caixa, np.ascontiguousarray(r[::sinal])) for r in (u, v)]
    return (novas, indices, topo), None


def ligar(masks, observacoes, imagens, grade, ossos):
    """Troca o par nas máscaras pelo par ligado e diz o que fez."""
    import engine
    if not grade_axial(imagens, grade):
        return {"aplicada": False, "motivo": "série sem grade axial regular"}
    proposta, motivo = reconstruir(*(engine._compacta_terminal(masks[k]) for k in (TRONCO, MEDULA)), ossos, grade)
    if proposta is None:
        return {"aplicada": False, "motivo": motivo}
    novas, fatias, topo = proposta
    for k, nova in zip((TRONCO, MEDULA), novas):
        masks[k] = nova
        engine._acrescentar_observacao_terminal(
            observacoes, k, "Juncao tronco-medula interpolada; divisao no topo da C2 nativa.")
    return {"aplicada": True, "topo_c2_indice": int(topo), "fatias": sorted(fatias)}


def _ultimo_cheio(m, dz):
    """O corte mais alto em que a medula ainda desce inteira, com área estável por 15 mm. Devolve o corte e a área."""
    import cv2
    areas = m.sum(axis=(1, 2))
    topo = int(np.flatnonzero(areas)[-1])
    abaixo, trecho = max(3, round(15 / dz)), max(1, round(3 / dz))
    for z in range(topo, max(abaixo + trecho, topo - round(40 / dz)) - 1, -1):
        referencia = float(np.median(areas[z-abaixo:z]))
        bloco = areas[z-trecho:z+1]
        if not referencia or bloco.min() < .85 * referencia or bloco.max() > 1.2 * referencia:
            continue
        for corte in m[z-trecho:z+1]:
            bordas, _ = cv2.findContours(corte.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            if len(bordas) != 1:
                break
            casca = cv2.drawContours(np.zeros(corte.shape, np.uint8), [cv2.convexHull(bordas[0])], -1, 1, -1)
            if corte.sum() < .9 * casca.sum():
                break
        else:
            return z, referencia
    return None


def fechar(medula, ossos, grade, hu=None, fora=None):
    """Medula cheia em cada corte e terminada num corte axial inteiro, no topo de C2 quando ele está no campo.

    O último corte cheio sobe pelo canal e guarda a área dos cortes de baixo. Devolve a máscara e os cortes que mudaram, ou o motivo.
    """
    import engine
    forma, limites = medula.shape, medula.limites_ativos()
    if limites is None:
        return None, "contorno de partida vazio"
    sinal = grade.eixo_sinal("sup")[1]
    dz, dy, dx = grade.spacing
    passo = np.array([dy, dx])
    para_cima = lambda z: z if sinal == 1 else forma[0]-1-z
    caixa = [slice(0, forma[0])]
    for eixo in (1, 2):
        folga = max(3, int(np.ceil(15 / grade.spacing[eixo])))
        caixa.append(slice(max(0, limites[eixo][0]-folga), min(forma[eixo], limites[eixo][1]+folga+1)))
    caixa = tuple(caixa)
    original = medula.recorte(caixa)[::sinal]
    v = original.copy()
    for z in np.flatnonzero(v.any(axis=(1, 2))):
        v[z] = ndi.binary_fill_holes(v[z])
    achado = _ultimo_cheio(v, dz)
    if achado is None:
        return None, "sem trecho estável no alto da medula"
    alto, area = achado
    ponta = int(np.flatnonzero(v.any(axis=(1, 2)))[-1])
    c2 = ossos[1].limites_ativos() if ossos[1].shape == forma else None
    marco = None if c2 is None else para_cima(c2[0][1 if sinal == 1 else 0])
    if marco is not None and marco < forma[0]-1 and marco - alto <= round(25 / dz):
        fim = max(marco, alto)
    else:

        fim = min(ponta, alto + round(10 / dz))
    osso = np.logical_or.reduce([o.recorte(caixa)[::sinal] for o in ossos if o.shape == forma])
    if hu is not None:
        osso = osso | (np.asarray(hu)[caixa][::sinal] > OSSO_HU)
    abaixo = np.arange(max(0, alto - max(3, round(15 / dz))), alto+1)
    centros = np.array([ndi.center_of_mass(v[z]) for z in abaixo])
    inclinacao = np.polyfit(abaixo - alto, centros, 1)[0]
    campo, centro, raio = _perfil(v[alto], passo)
    alvo, desvio = np.sqrt(area), np.zeros(2)
    procura = [np.array([a, b]) / passo for a in np.arange(-1.5, 1.51, .5) for b in np.arange(-1.5, 1.51, .5)]
    for z in range(alto+1, fim+1):
        f = min(1., (z-alto) * dz / 6)
        lado = round(((1-f)*raio + f*alvo)**2)
        def forma_em(d):
            return radai_geom._n_maiores(ndi.shift(campo, d, order=1, mode="nearest", prefilter=False), lado)

        previsto = desvio + inclinacao
        desvio = min((previsto + p for p in procura),
                     key=lambda d: (forma_em(d) & osso[z]).sum() + .02 * lado * np.linalg.norm((d - previsto) * passo))
        corte = _maior_peca(ndi.binary_fill_holes(forma_em(desvio) & ~osso[z]))
        if corte.sum() < .6 * lado:
            fim = z - 1
            break
        v[z] = corte
    v[fim+1:] = False
    if fora is not None and fora.shape == forma:
        v &= original | ~fora.recorte(caixa)[::sinal]
    alteradas = {int(para_cima(z)) for z in np.flatnonzero((v != original).any(axis=(1, 2)))}
    if not alteradas:
        return None, ESTAVEL
    return (engine.MascaraCompacta(forma, caixa, np.ascontiguousarray(v[::sinal])), alteradas, int(para_cima(fim))), None


def acabar(masks, observacoes, imagens, grade, ossos, hu=None, com_tronco=True):
    """Liga o tronco à medula. Sem tronco, ou quando a ligação não cabe, fecha o alto da medula num corte axial cheio."""
    import engine
    feito = {"aplicada": False, "motivo": "sem tronco encefálico na entrega"}
    if com_tronco and TRONCO in masks:
        feito = ligar(masks, observacoes, imagens, grade, ossos)
        if feito["aplicada"] or feito["motivo"] in (PRONTA, ESTAVEL):
            return feito
    if not grade_axial(imagens, grade):
        return feito
    tronco = engine._compacta_terminal(masks[TRONCO]) if TRONCO in masks else None
    proposta, motivo = fechar(engine._compacta_terminal(masks[MEDULA]), ossos, grade, hu, tronco)
    if proposta is None:
        return dict(feito, topo_da_medula={"aplicada": False, "motivo": motivo})
    masks[MEDULA], fatias, fim = proposta
    engine._acrescentar_observacao_terminal(
        observacoes, MEDULA, "Topo da medula completado e fechado num corte axial; conferir esse trecho.")
    return dict(feito, topo_da_medula={"aplicada": True, "corte": fim, "fatias": sorted(fatias)})
