"""Completa a drenagem pélvica até 7 mm, no corte, da parede das ilíacas que ela já envolve.

Na altura das ilíacas comuns, enche também o espaço entre o vaso, o psoas e a vértebra, com a
frente reta do vaso ao psoas.
Só acrescenta: gordura, e o que está cercado por ela, como o linfonodo. O que sai é da
forma: a frente que passa do vaso e do outro lado (avanco) e a ponta fina (pontas).
Matrizes [z, y, x], z para a cabeça, y para trás, x para a esquerda do paciente, em mm.
"""
import cv2
import numpy as np
from scipy import ndimage as ndi

import radai_geom as geo

MARGEM_MM = 7.0
ENVOLTO = 2 / 3
AR_HU, GORDURA_HU = -200.0, -30.0
ALCANCE_MM = 20.0
ADIANTE_MM = 12.0
BEIRA_MM = 30.0
PONTA_MM = 5.0
FOSSO_MM = 15.0
VAO_DO_FOSSO_MM = 12.0
OMBRO_MM = 2.5
LINGUETA_MM = 3.0
NO_CORTE = np.stack([np.zeros((3, 3), bool), np.ones((3, 3), bool), np.zeros((3, 3), bool)])
CRUZ = ndi.generate_binary_structure(2, 1)[None]


def _disco(mm, sp):
    r = [int(mm / s) for s in sp[1:]]
    y, x = np.ogrid[-r[0]:r[0] + 1, -r[1]:r[1] + 1]
    return ((y * sp[1]) ** 2 + (x * sp[2]) ** 2 <= mm * mm)[None]


def envoltos(nos, vasos):
    """Os trechos de vaso que a drenagem contém, corte a corte, e os que ela pulou entre dois deles.

    Onde a cadeia acabou, em cima ou embaixo, o vaso segue sem ela.
    """
    fora = np.zeros(nos.shape, bool)
    for vaso in vasos:
        pecas, n = ndi.label(vaso, NO_CORTE)
        dentro, area = np.bincount(pecas[nos], minlength=n + 1), np.bincount(pecas.ravel(), minlength=n + 1)
        fica = dentro >= ENVOLTO * area
        fica[0] = False
        lados = []
        for ordem in (range(1, len(nos)), range(len(nos) - 2, -1, -1)):
            segue = fica.copy()
            for z in ordem:
                vizinho = z - 1 if ordem.step > 0 else z + 1
                segue[pecas[z][segue[pecas[vizinho]]]] = True
                segue[0] = False
            lados.append(segue)
        fora |= (lados[0] & lados[1])[pecas]
    return fora


def corpos(mole, dist):
    """Tecido grosso sem rótulo que vai longe do vaso: alça, músculo ou massa. O linfonodo encostado no vaso acaba antes."""
    pecas, n = ndi.label(ndi.binary_opening(mole, CRUZ, iterations=2), NO_CORTE)
    if not n:
        return np.zeros(mole.shape, bool)
    longe = np.append(False, ndi.maximum(dist, pecas, np.arange(1, n + 1)) > ALCANCE_MM)
    return ndi.binary_dilation(longe[pecas], CRUZ, iterations=2) & mole


def _hu(ct, sp):
    return ndi.gaussian_filter(np.clip(ct, -400, 200).astype(np.float32), [.6 / sp[0], 1.0 / sp[1], 1.0 / sp[2]])


def _ligado(novo, nos):
    """O que encosta na drenagem no mesmo corte, direto ou pelo que mais entrou."""
    pecas, _ = ndi.label(novo | nos, NO_CORTE)
    ligadas = np.zeros(pecas.max() + 1, bool)
    ligadas[np.unique(pecas[nos])] = True
    return novo & ligadas[pecas]


def _frentes(nos, lados, inclinacao, sp):
    """Por lado e corte, a altura do vaso e a da drenagem junto dele, em voxels a partir da linha da bacia. NaN sem os dois lados.

    Devolve também as colunas de cada lado e a linha. inclinacao: quanto a bacia desce por voxel para a esquerda.
    """
    x = np.arange(nos.shape[2])
    linha = np.arange(nos.shape[1])[:, None] - inclinacao * x
    largo = np.ones(2 * int(round(MARGEM_MM / sp[2])) + 1, bool)
    vaso, frente = np.full((2, 2, len(nos)), np.nan)
    colunas = np.zeros((2, len(nos), nos.shape[2]), bool)
    for z in np.flatnonzero(lados[0].any((1, 2)) & lados[1].any((1, 2))):
        meio = np.mean([np.flatnonzero(m[z].any(0)).mean() for m in lados])
        colunas[:, z] = x >= meio, x < meio
        for i, m in enumerate(lados):
            junto = nos[z] & colunas[i, z] & ndi.binary_dilation(m[z].any(0), largo)
            if junto.any():
                vaso[i, z], frente[i, z] = linha[m[z]].min(), linha[junto].min()
    return vaso, frente, colunas, linha


def avanco(nos, vasos, inclinacao, sp):
    """O que sai da frente da drenagem: a mais de ADIANTE_MM do vaso, ela só vai até a altura do outro lado.

    Os vasos vêm na ordem artéria e veia, esquerda e direita.
    """
    fora, envolto = np.zeros(nos.shape, bool), envoltos(nos, vasos)
    vaso, frente, colunas, linha = _frentes(nos, [(a | v) & envolto for a, v in zip(vasos[:2], vasos[2:])], inclinacao, sp)
    proprio = vaso - ADIANTE_MM / sp[1]
    limite = np.minimum(proprio, np.maximum(np.minimum(frente, vaso - MARGEM_MM / sp[1]), proprio)[::-1])
    for i, z in np.argwhere(np.nan_to_num(limite - frente) >= 1):
        fora[z] |= nos[z] & colunas[i, z] & (linha < limite[i, z])
    return fora


def pontas(nos, vasos, inclinacao, sp):
    """As pontas finas que a frente faz entre o psoas e a alça, a mais de 7 mm das ilíacas. Fica a que liga duas partes da drenagem."""
    fora, vaso, junto, disco = np.zeros(nos.shape, bool), np.logical_or.reduce(vasos), NO_CORTE[1], _disco(PONTA_MM, sp)[0]
    linha = np.arange(nos.shape[1])[:, None] - inclinacao * np.arange(nos.shape[2])
    for z in np.flatnonzero(vaso.any((1, 2)) & nos.any((1, 2))):
        frente = linha < linha[vaso[z]].mean()
        longe = geo._ate_a_borda(vaso[z:z + 1], (1e9, *sp[1:]))[0] > MARGEM_MM
        partes = ndi.label(nos[z], junto)[1]
        pecas, n = ndi.label(nos[z] & longe & ~ndi.binary_opening(nos[z], disco), junto)
        for ponta in (pecas == i for i in range(1, n + 1)):
            if frente[ponta].mean() > .5 and ndi.label(nos[z] & ~ponta, junto)[1] == partes:
                fora[z] |= ponta
    return fora


def erguer(nos, vaso, lados, inclinacao, sp):
    """O vaso, mais ele mesmo adiante no trecho em que afunda e volta, para a frente da drenagem não descer com ele.

    A frente fica na altura do outro lado, ou na que ela tem acima e abaixo do trecho, se estiver mais atrás.
    lados: (artéria, veia) de cada lado.
    """
    margem, n = MARGEM_MM / sp[1], int(BEIRA_MM / sp[0])
    alto, frente, _, linha = _frentes(nos, [a | v for a, v in lados], inclinacao, sp)
    novo = vaso.copy()

    def beira(altura):
        y = np.where(np.isfinite(altura), altura, np.inf)
        return np.array([max(y[max(0, z - n):z + 1].min(), y[z:z + n + 1].min()) for z in range(len(y))])

    for i, (arteria, veia) in enumerate(lados):
        alvo = np.maximum(np.maximum(beira(frente[i]), frente[1 - i]), alto[i] - margem - ADIANTE_MM / sp[1])

        for z in np.flatnonzero(np.nan_to_num(np.minimum(frente[i] - alvo, alto[i] - beira(alto[i]))) >= 1):

            sobe = arteria[z] if arteria[z].any() else veia[z]
            p, q = np.argwhere(arteria[z] | veia[z]), np.argwhere(sobe)
            q[:, 0] -= int(round(linha[sobe].min() - margem - alvo[z]))
            p = np.concatenate([p[p[:, 0] <= p[:, 0].min() + ALCANCE_MM / sp[1]], q])
            casco = cv2.fillConvexPoly(np.zeros(sobe.shape, np.uint8), cv2.convexHull(p[:, ::-1].astype(np.int32)), 1)
            novo[z] |= casco.astype(bool)
    return novo


def completar(nos, vasos, ct, proibido, cavidade, sp, inclinacao=None):
    """O que falta à drenagem. proibido: osso, disco, músculo, bexiga, intestino, reto e alvo. Nenhum corte novo.

    Com a inclinação da bacia, a frente não desce com o vaso que afunda. Os vasos vêm na ordem artéria e veia, esquerda e direita.
    """
    novo = np.zeros(nos.shape, bool)
    folga = [0] + [int(np.ceil((MARGEM_MM + ALCANCE_MM) / s)) for s in sp[1:]]
    caixa = geo._bbox_folgado(nos, folga)
    if caixa is None:
        return novo
    n, fora, cav = nos[caixa], proibido[caixa], cavidade[caixa]
    vasos = [v[caixa] for v in vasos]
    vaso = envoltos(n, vasos)
    if not vaso.any():
        return novo

    fora = fora | np.logical_or.reduce(vasos) & ~vaso
    hu = _hu(ct[caixa], sp)
    livre = cav & ~fora & ~vaso

    def margem(de):
        # GUARDA: a distância é medida só no corte, e a partir da parede do vaso, não do centro do último voxel dele.
        dist = geo._ate_a_borda(de, (1e9, *sp[1:]))
        return (dist <= MARGEM_MM) & cav & ~fora & ~n & (vaso | (hu > AR_HU) & ~corpos(livre & (hu > GORDURA_HU), dist))

    entra = margem(vaso)
    if inclinacao is not None:
        adiante = margem(erguer(n | entra, vaso, [(a & vaso, v & vaso) for a, v in zip(vasos[:2], vasos[2:])], inclinacao, sp))

        entra |= adiante & ndi.binary_opening(n | entra | adiante, _disco(PONTA_MM, sp))

    novo[caixa] = _ligado(entra, n)
    return novo


def ate_o_psoas(nos, comuns, vasos, psoas, proibido, ct, sp):
    """A gordura à frente entre a ilíaca comum e o psoas: a drenagem vai em linha reta da margem do vaso ao ombro de dentro do músculo.

    Onde a margem de um vaso já chega ao psoas não há o que encher, e a frente segue os vasos. O que é grosso, como a alça e o ureter
    dilatado, fica fora. comuns e psoas vêm por lado, esquerda e direita; os vasos, na ordem artéria e veia, esquerda e direita.
    """
    novo, disco = np.zeros(nos.shape, bool), _disco(PONTA_MM, sp)[0]
    y, x = np.ogrid[:nos.shape[1], :nos.shape[2]]
    ate = lambda m: geo._ate_a_borda(m[None], (1e9, *sp[1:]))[0]
    for comum, arteria, veia, musculo, lado in zip(comuns, vasos[:2], vasos[2:], psoas, (1, -1)):
        for z in np.flatnonzero(comum.any((1, 2)) & musculo.any((1, 2))):
            vaso = next((v[z] for v in (arteria, veia) if v[z].any() and nos[z][v[z]].mean() >= ENVOLTO), None)
            corpo = np.argwhere(ndi.binary_opening(musculo[z], disco))
            if vaso is None or not len(corpo) or ate(arteria[z] | veia[z])[musculo[z]].min() <= MARGEM_MM:
                continue
            ombro = corpo[(corpo * sp[1:] @ (1, lado)).argmin()]
            p = np.argwhere((ate(vaso) <= MARGEM_MM) | (np.hypot((y - ombro[0]) * sp[1], (x - ombro[1]) * sp[2]) <= OMBRO_MM))
            novo[z] |= cv2.fillConvexPoly(np.zeros(vaso.shape, np.uint8), cv2.convexHull(p[:, ::-1].astype(np.int32)), 1).astype(bool)
    caixa = geo._bbox_folgado(novo, [int(ALCANCE_MM / s) for s in sp])
    if caixa is not None:
        n, livre, hu = nos[caixa], ~(proibido | np.logical_or.reduce(vasos))[caixa], _hu(ct[caixa], sp)
        entra = novo[caixa] & livre & ~n & (hu > AR_HU) & ~corpos(livre & (hu > GORDURA_HU), np.full(n.shape, np.inf))
        fina = _disco(LINGUETA_MM, sp)
        pecas, _ = ndi.label(entra & ndi.binary_opening(n | entra, fina), NO_CORTE)

        novo[caixa] = _ligado((pecas > 0) & (np.bincount(pecas.ravel()) >= fina.sum())[pecas], n)
    return novo


def fosso(comum, vasos, osso, psoas, proibido, ct, sp):
    """O que falta à cadeia das ilíacas comuns entre o vaso, o psoas e a vértebra. Nenhum corte novo.

    Ali a cadeia é o espaço todo: o linfonodo fica atrás e ao lado do vaso, e a margem dele sozinha deixa um vão junto do osso.
    """
    novo = np.zeros(comum.shape, bool)
    folga = [int(np.ceil((FOSSO_MM + 2 * VAO_DO_FOSSO_MM) / s)) for s in sp]
    caixa = geo._bbox_folgado(comum, folga)
    if caixa is None:
        return novo
    c, v, duro = comum[caixa], vasos[caixa], osso[caixa] | psoas[caixa]
    longe = lambda a: ndi.distance_transform_edt(a, sampling=sp)
    n = [int(np.ceil(VAO_DO_FOSSO_MM / s)) + 1 for s in sp]
    junto = np.pad(c | duro, [(k, k) for k in n])
    fechado = longe(longe(~junto) <= VAO_DO_FOSSO_MM) > VAO_DO_FOSSO_MM
    fechado = fechado[tuple(slice(k, -k) for k in n)]
    hu = _hu(ct[caixa], sp)
    perto = longe(~(v & ndi.binary_dilation(c, NO_CORTE, iterations=3))) <= FOSSO_MM
    livre = fechado & perto & ~proibido[caixa] & ~duro & ~c & (hu > AR_HU) & c.any((1, 2))[:, None, None]
    dist = longe(~c)
    livre &= ~corpos(livre & (hu > GORDURA_HU), dist)

    novo[caixa] = _ligado(livre, c)
    return novo


def nivelar(novo, nos, inclinacao):
    """O que o fosso acrescenta, até a altura em que o outro lado também chega ou em que a drenagem já estava.

    O recuo se aprofunda para baixo, na direção do sacro: um corte não vai mais para trás que o de baixo dele.
    """
    x = np.arange(novo.shape[2])
    linha, fica, abaixo = np.arange(novo.shape[1])[:, None] - inclinacao * x, novo.copy(), np.inf
    for z in np.flatnonzero(novo.any((1, 2))):
        tudo = nos[z] | novo[z]
        lado = x >= np.flatnonzero(tudo.any(0))[[0, -1]].mean()
        fundo = min(linha[tudo & lado].max(), linha[tudo & ~lado].max(), abaixo)
        fica[z] &= linha <= max(fundo, linha[nos[z]].max()) + .5
        abaixo = linha[nos[z] | fica[z]].max()
    return fica


def arredondar(novo, nos, atras, sp):
    """O que o fosso acrescenta, sem lingueta. Atrás do psoas só entra o que tem, da frente para trás, a altura da ponta mais estreita.

    Fica a tira que liga duas partes da drenagem, como a da frente da vértebra quando a alça encosta nela.
    """
    tudo = nos | novo
    alto = ndi.binary_opening(tudo, np.ones((1, 2 * int(PONTA_MM / sp[1]) + 1, 1), bool))
    fica = _ligado(novo & ndi.binary_opening(tudo, _disco(LINGUETA_MM, sp)) & (alto | ~atras), nos)
    partes, m = ndi.label(nos | fica, NO_CORTE)
    tiras, n = ndi.label(novo & ~fica, NO_CORTE)
    if n:
        primeira = ndi.minimum(ndi.minimum_filter(np.where(partes, partes, m + 1), footprint=NO_CORTE), tiras, range(1, n + 1))
        ultima = ndi.maximum(ndi.maximum_filter(partes, footprint=NO_CORTE), tiras, range(1, n + 1))
        fica |= np.append(False, ultima > primeira)[tiras]
    return fica


def acertar(novo, nos, psoas, inclinacao, sp):
    """O que o fosso acrescenta, sem lingueta e com o fundo na mesma altura dos dois lados. O que uma regra tira muda a outra: valem as duas no fim."""
    fica, cortes = np.zeros(novo.shape, bool), novo.any((1, 2))
    if cortes.any():
        tudo = (nos | novo) & cortes[:, None, None]
        caixa = geo._bbox_folgado(tudo, [0] + [int(PONTA_MM / s) + 1 for s in sp[1:]])
        n, entra, atras = nos[caixa], novo[caixa], np.logical_or.accumulate(psoas, axis=1)[caixa]
        while True:
            antes, entra = entra, arredondar(nivelar(entra, n, inclinacao), n, atras, sp)
            if (entra == antes).all():
                break
        fica[caixa] = entra
    return fica
