"""Mesorreto e união de reto, montados pela anatomia que as redes já entregam.

União de reto = mesorreto + ilíacas internas + obturatórias + pré-sacral, sem
ilíacas comuns, sem ilíacas externas e sem inguinais. A gordura isquiorretal
fica fora pelo elevador do ânus (radai_assoalho). Matrizes [z, y, x], z para a
cabeça, y para trás, x para a esquerda do paciente, em mm.
"""
import cv2
import numpy as np
from scipy import ndimage as ndi

import radai_assoalho as assoalho
from radai_pelve_cadeias import NOMES, _suave

ENTRAM = ("interna_D", "interna_E", "obturatoria_D", "obturatoria_E", "presacral")
GORDURA_HU = (-160.0, -30.0)
GORDURA_MIN_MM2 = 120.0
GORDURA_VOLTA = 1.3
FRENTE_MM = 1.5
ARCO = 0.30
RAMPA = 1.2
FASCIA_MM, FASCIA_FOLGA_MM, FASCIA_PESO = 15.0, 7.0, 0.30
FASCIA_LISA_MM = 1.1
VAO_MM = 9.0
ILHA_MM2 = 150.0
ALISA_MM = 1.6
RECORTE_MM, PONTA_MM = 9.0, 4.5


def retossigmoide(reto, colo, topo, sp):
    """Maior peça do reto, prolongada para cima pelo cólon contíguo até o corte pedido."""
    fora = np.asarray(reto, bool).copy()
    lab, k = ndi.label(fora)
    if k > 1:
        fora = lab == 1 + int(np.bincount(lab.ravel())[1:].argmax())
    zs = np.flatnonzero(fora.any((1, 2)))
    if not len(zs) or topo <= zs.max():
        return fora
    antes = fora[zs.max()]
    folga = ndi.generate_binary_structure(2, 2)
    n = max(1, int(round(4.5 / sp[1])))
    for z in range(zs.max() + 1, min(topo + 1, len(fora))):

        agora = colo[z] & ndi.binary_dilation(antes, folga, n)
        if agora.sum() * sp[1] * sp[2] < 60:
            break
        fora[z] = agora
        antes = agora
    return fora


def _frente(reto, sp, alem=None, topo=None):
    """Parede anterior do reto por corte; acima dele, segue até a frente da faixa pré-sacral."""
    v = np.full(len(reto), np.nan)
    c = np.full(len(reto), np.nan)
    for z in np.flatnonzero(reto.any((1, 2))):
        yy, xx = np.where(reto[z])
        v[z], c[z] = np.percentile(yy, 4), xx.mean()
    if alem is not None and topo is not None:
        zs = np.flatnonzero(np.isfinite(v))
        if zs.max() < topo and topo < len(v):
            v[topo] = max(alem, v[zs.max()] - 6 / sp[1])

        z = np.arange(len(v))
        v = np.fmax(v, np.where(z <= topo, alem - (topo - z) * sp[0] * RAMPA / sp[1], alem))
    return _suave(v, 4 / sp[0]), _suave(c, 4 / sp[0])


def _fundo(area, base):
    """Corte em que a gordura do mesorreto acaba, descendo do nível em que ela é maior.

    base: corte mais baixo do reto. Se a gordura some e volta mais abaixo, a de
    baixo já é do períneo: vale o corte em que ela foi menor.
    """
    if area.max() < GORDURA_MIN_MM2:
        return None
    z = menor = int(area.argmax())
    while z - 1 >= base and area[z - 1] >= GORDURA_MIN_MM2:
        z -= 1
        if area[z] <= area[menor]:
            menor = z
        elif area[menor] < 2 * GORDURA_MIN_MM2 and area[z] > GORDURA_VOLTA * area[menor]:
            return menor
    return z


def mesorreto(hu, reto, cavidade, laterais, orgaos, parede, sp, topo, alem=None):
    """Reto com a gordura mesorretal, do nível S2/S3 até onde a gordura acaba no elevador."""
    from skimage.segmentation import watershed
    sp = tuple(float(s) for s in sp)
    fora = np.zeros(reto.shape, bool)
    zs = np.flatnonzero(reto.any((1, 2)))
    if not len(zs):
        return fora, {}
    yf, xc = _frente(reto, sp, alem, topo)
    if alem is not None:

        reto = reto.copy()
        for z in range(zs.min(), min(topo, len(reto) - 1) + 1):
            reto[z, :max(0, int(round(alem - (topo - z) * sp[0] * RAMPA / sp[1] - FRENTE_MM / sp[1])))] = False
    alto = topo if alem is not None else min(topo, zs.max())
    y, x = np.ogrid[:reto.shape[1], :reto.shape[2]]
    livre = cavidade & ~orgaos & ~parede & ~laterais
    zona = np.zeros_like(fora)
    for z in range(zs.min(), min(alto, len(reto) - 1) + 1):
        arco = ARCO * np.maximum(np.abs(x - xc[z]) * sp[2] - 14, 0) / sp[1]
        zona[z] = livre[z] & (y >= yf[z] - FRENTE_MM / sp[1] + arco)
    zona |= reto & (np.arange(len(reto)) <= topo)[:, None, None]
    gordo = (hu > GORDURA_HU[0]) & (hu < GORDURA_HU[1])
    base = reto.copy()
    for z in range(zs.max() + 1, min(alto, len(reto) - 1) + 1):
        base[z] = base[z - 1]
    perto = ndi.distance_transform_edt(~base, sampling=(1e3, sp[1], sp[2]))
    area = (zona & gordo & (perto < 25)).sum((1, 2)) * sp[1] * sp[2]
    area = ndi.gaussian_filter1d(area.astype(float), 2 / sp[0])
    area[:zs.min()] = 0
    fundo = _fundo(area, int(zs.min()))
    if fundo is None:
        return fora, {}
    z0, z1 = fundo, min(alto, len(reto) - 1) + 1
    v = ndi.gaussian_filter(np.clip(hu[z0:z1].astype(np.float32), -130, 60), [FASCIA_LISA_MM / s for s in sp])
    r, q = reto[z0:z1], zona[z0:z1]
    lat = laterais[z0:z1] | ((parede | ~cavidade)[z0:z1] & (np.abs(x - xc[z0:z1, None, None]) * sp[2] > 18))
    d = perto[z0:z1]
    marca = np.zeros(r.shape, np.int32)
    marca[lat] = 2
    marca[(d <= 4) & q] = 1

    atras = q & (np.abs(x - xc[z0:z1, None, None]) * sp[2] < 14) & (y >= yf[z0:z1, None, None])
    marca[atras] = 1

    relevo = (v + 130) / 190 + FASCIA_PESO * np.exp(-((d - FASCIA_MM) / FASCIA_FOLGA_MM) ** 2)
    rot = watershed(relevo, markers=marca, mask=q | (marca > 0))
    m = (rot == 1) & q | r
    m = ndi.gaussian_filter(m.astype(np.float32), [ALISA_MM / s for s in sp]) > .5
    m = (m & q) | r
    lab, n = ndi.label(m)
    if n > 1:
        m = np.isin(lab, np.unique(lab[r])[1:] if (lab[r] == 0).any() else np.unique(lab[r]))
    impede = (orgaos | parede | laterais)[z0:z1]
    for z in range(len(m)):
        m[z] = _sem_ilhas(_contorno_liso(ndi.binary_fill_holes(m[z]), r[z], impede[z], sp), base[z0 + z], sp)
    fora[z0:z1] = m
    return fora, dict(fundo=fundo, topo=z1 - 1)


def _disco(raio, sp):
    n = [max(1, int(round(raio / s))) for s in sp[1:]]
    y, x = np.ogrid[-n[0]:n[0] + 1, -n[1]:n[1] + 1]
    return ((y * sp[1]) ** 2 + (x * sp[2]) ** 2 <= raio ** 2).astype(np.uint8), max(n)


def _fechar(m, raio, sp):
    """Fechamento num corte, com margem para a borda da imagem não interferir."""
    st, n = _disco(raio, sp)
    return cv2.morphologyEx(np.pad(m, 2 * n).astype(np.uint8), cv2.MORPH_CLOSE, st)[2 * n:-2 * n, 2 * n:-2 * n].astype(bool)


def _abrir(m, raio, sp):
    st, n = _disco(raio, sp)
    return cv2.morphologyEx(np.pad(m, 2 * n).astype(np.uint8), cv2.MORPH_OPEN, st)[2 * n:-2 * n, 2 * n:-2 * n].astype(bool)


def _contorno_liso(m, reto, impede, sp):
    """Num corte, fecha o recorte estreito e apara a ponta fina, sem entrar em osso, músculo ou órgão."""
    if not m.any():
        return m
    return _abrir(_fechar(m, RECORTE_MM, sp) & ~impede | m, PONTA_MM, sp) | reto & m


def _sem_ilhas(m, centro, sp):
    """Num corte, tira o pedaço pequeno que não toca o reto."""
    lab, n = ndi.label(m)
    if n < 2:
        return m
    area = np.bincount(lab.ravel()) * sp[1] * sp[2]
    fica = area >= ILHA_MM2 * 4
    fica[np.unique(lab[centro])] = True
    fica[0] = False
    return fica[lab]


def uniao(meso, rotulos, cavidade, orgaos, parede, sp, topo):
    """Mesorreto com as cadeias do reto; o vão entre eles, dentro da cavidade, também entra."""
    cad = np.isin(rotulos, [NOMES.index(n) + 1 for n in ENTRAM])
    junto = cad | meso
    fora = junto.copy()
    outras = (rotulos > 0) & ~cad
    zs = np.flatnonzero(meso.any((1, 2)))
    if len(zs):
        for z in range(zs.min(), min(topo + 2, len(junto))):
            fora[z] |= _fechar(junto[z], VAO_MM, sp) & cavidade[z]
    fora &= ~(orgaos | parede | outras) | junto
    for z in np.flatnonzero(fora.any((1, 2))):
        fora[z] = ndi.binary_fill_holes(fora[z]) & ~(orgaos[z] | parede[z] | outras[z]) | junto[z]

    for z in range(min(topo + 3, len(fora)), len(fora)):
        lab, k = ndi.label(fora[z])
        area = np.bincount(lab.ravel())[1:] * sp[1] * sp[2]
        if not k or area.max() < .75 * area.sum():
            fora[z:] = False
            break
    return fora


def montar(hu, reto, colo, cavidade, orgaos, parede, rotulos, sp, topo, cabeca, bifurcacao=None):
    """Do que as redes entregam às estruturas de reto. orgaos não inclui o reto."""
    r = retossigmoide(reto, colo, topo, sp)
    org = np.asarray(orgaos, bool) & ~r
    cav, crista = assoalho.refinar(hu, cavidade, org | reto, parede, sp, cabeca)
    lat = np.isin(rotulos, [NOMES.index(n) + 1 for n in NOMES if n != "presacral"])
    inteiros, rotulos = rotulos, rotulos.copy()
    if bifurcacao is not None:
        rotulos[int(bifurcacao):] = np.where(np.isin(rotulos[int(bifurcacao):], [NOMES.index(n) + 1 for n in ENTRAM]), 0, rotulos[int(bifurcacao):])

    alem = None
    meio = rotulos[min(topo + 2, len(rotulos) - 1)] == NOMES.index("presacral") + 1
    if meio.any():
        alem = float(np.percentile(np.where(meio)[0], 5))
    meso, info = mesorreto(hu, r, cav | r, lat, org, parede & ~r, sp, topo, alem)
    # GUARDA: a cadeia cortada acima da bifurcação perde o rótulo e não pode voltar pelo preenchimento.
    u = uniao(meso, rotulos, cav, org | (inteiros > 0) & (rotulos == 0), parede & ~r, sp, topo)
    entram = np.isin(rotulos, [NOMES.index(n) + 1 for n in ENTRAM])
    return dict(mesorreto=meso, uniao=u, rotulos=np.where(u & entram, rotulos, 0), cavidade=cav, crista=crista, reto=r, info=info)
