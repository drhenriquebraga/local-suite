"""Separa as drenagens pélvicas em cadeias, pelos vasos ilíacos e pelo osso.

Recebe a união já composta e só a reparte: nenhum voxel entra ou sai. Matrizes
[z, y, x], z para a cabeça, y para trás, x para a esquerda do paciente, em mm.
"""
import numpy as np
from scipy import ndimage as ndi

LADOS = (("D", "right"), ("E", "left"))
CADEIAS = ("comum", "externa", "interna", "obturatoria")
NOMES = tuple(c + "_" + l for c in CADEIAS for l, _ in LADOS) + ("presacral",)

ATRAS_DA_VEIA_MM = 2.0
TRONCO_INTERNO_MM = 9.0
ABAIXO_DA_CABECA_MM = 9.0
BIFURCACAO_MM = 12.0
OBTURATORIA_ABAIXO_MM = 30.0
MEIA_LARGURA_PRESACRAL_MM = 27.0
ALTURA_PRESACRAL_MM = 55.0
FUNDO_PRESACRAL_MM = 24.0
COLADO_NO_VASO_MM = 7.0
ALISA_MM = 2.5
RESTO_ML = 0.6


def _suave(v, sigma):
    """Alisa uma curva por corte, preenchendo os cortes sem medida pelos vizinhos."""
    v = np.asarray(v, float)
    bom = np.isfinite(v)
    if not bom.any():
        return v
    z = np.arange(len(v))
    v = np.interp(z, z[bom], v[bom])
    return ndi.gaussian_filter1d(ndi.median_filter(v, 5, mode="nearest"), sigma, mode="nearest")


def _por_corte(m, f):
    fora = np.full(len(m), np.nan)
    for z in np.flatnonzero(m.any((1, 2))):
        fora[z] = f(*np.where(m[z]))
    return fora


def promontorio(sacro, sp):
    """Corte mais alto do corpo do sacro na linha média."""
    zs = np.flatnonzero(sacro.any((1, 2)))
    if not len(zs):
        raise ValueError("Sacro ausente.")
    meio = int(round(np.median(np.where(sacro)[2])))
    n = max(1, int(round(8 / sp[2])))
    faixa = sacro[:, :, max(0, meio - n):meio + n + 1].sum((1, 2)) * sp[1] * sp[2]
    corpo = np.flatnonzero(faixa >= 150)
    return int(corpo.max() if len(corpo) else zs.max()), meio


def niveis(org, guia, sp):
    """Marcos por lado: bifurcação da ilíaca comum, cabeça femoral e fundo da incisura."""
    prom, meio = promontorio(org["sacrum"], sp)
    fora = dict(promontorio=prom, meio=meio, lados={})
    for l, lado in LADOS:
        femur = np.flatnonzero(org["femur_" + lado].any((1, 2)))
        if not len(femur):
            raise ValueError("Fêmur ausente.")
        cabeca = int(femur.max())
        previsto = prom - BIFURCACAO_MM / sp[0]
        ext = guia.get("externa_" + l) if guia else None
        visto = None
        if ext is not None and ext.sum() * np.prod(sp) > 3000:
            visto = int(np.flatnonzero(ext.any((1, 2))).max()) + 1
            if abs(visto - previsto) * sp[0] > 22:
                visto = None
        bif = int(round(previsto if visto is None else .5 * (visto + previsto)))
        fora["lados"][l] = dict(cabeca=cabeca, bifurcacao=max(bif, cabeca + int(20 / sp[0])),
                                espinha=cabeca - int(round(ABAIXO_DA_CABECA_MM / sp[0])))
    return fora


def separar(nos, org, sp=(1.5, 1.5, 1.5), guia=None, marcos=None):
    """Mapa de rótulos (1 a 9, na ordem de NOMES) e os marcos usados. `marcos` já lidos por niveis() dispensam a guia."""
    nos = np.asarray(nos, bool)
    sp = tuple(float(s) for s in sp)
    m = marcos or niveis(org, guia, sp)
    fora = np.zeros(nos.shape, np.uint8)
    if not nos.any():
        return fora, m
    cx = ndi.find_objects(nos.astype(np.uint8), max_label=1)[0]
    g = [int(np.ceil(30 / s)) for s in sp]
    cx = tuple(slice(max(0, c.start - f), min(n, c.stop + f)) for c, f, n in zip(cx, g, nos.shape))
    z0, y0, x0 = (c.start for c in cx)
    corte = lambda a: np.asarray(a, bool)[cx]
    n = corte(nos)
    z, y, x = np.ogrid[:n.shape[0], :n.shape[1], :n.shape[2]]
    z, y, x = z + z0, y + y0, x + x0
    vasos, perto = {}, {}
    for l, lado in LADOS:
        a, v = corte(org["iliac_artery_" + lado]), corte(org["iliac_vena_" + lado])
        vasos[l] = (a, v)
        perto[l] = ndi.distance_transform_edt(~(a | v), sampling=sp).astype(np.float32) if (a | v).any() else np.full(n.shape, 1e3, np.float32)
    prom, meio = m["promontorio"], m["meio"]
    direita = np.where(z > prom, perto["D"] < perto["E"], np.broadcast_to(x < meio, n.shape))
    rot = np.zeros(n.shape, np.uint8)
    borda = {}
    for i, (l, lado) in enumerate(LADOS):
        p = m["lados"][l]
        a, v = vasos[l]
        de = direita if l == "D" else ~direita
        k = n & de
        tras_v = _por_corte(v, lambda yy, xx: np.percentile(yy, 95)) + y0
        centro_a = _por_corte(a, lambda yy, xx: yy.mean()) + y0
        zz = np.arange(n.shape[0]) + z0
        alto = zz > p["bifurcacao"] - 6 / sp[0]
        tras_v[alto] = np.nan
        centro_a[alto] = np.nan
        tras = np.fmin(tras_v, centro_a + 22 / sp[1])
        tras = np.where(np.isfinite(tras), tras, centro_a + 12 / sp[1])
        if not np.isfinite(tras).any():
            raise ValueError("Vasos ilíacos externos ausentes.")
        tras = _suave(tras, 5 / sp[0])
        p["limite_posterior"] = [round(float(t), 1) for t in tras]
        externa = k & (z <= p["bifurcacao"]) & (y <= tras[:, None, None] + ATRAS_DA_VEIA_MM / sp[1])
        osso = org["hip_" + lado]
        ze = p["espinha"]
        fatia = osso[max(0, ze - 2):ze + 3]
        if not fatia.any():
            raise ValueError("Osso do quadril ausente.")
        ye = float(np.percentile(np.where(fatia)[1], 98))
        zb, yb = float(p["bifurcacao"]), float(np.interp(p["bifurcacao"], zz, tras))
        p["incisura"] = [ze, round(ye, 1)]
        dz, dy = (ze - zb) * sp[0], (ye - yb) * sp[1]
        c = max(np.hypot(dz, dy), 1e-3)

        adiante = ((z - zb) * sp[0] * -dy + (y - yb) * sp[1] * dz) / -c
        adiante = -adiante if (np.sign(dz) or -1) > 0 else adiante
        obt = k & ~externa & (z <= zb - OBTURATORIA_ABAIXO_MM / sp[0]) & np.broadcast_to(adiante < -TRONCO_INTERNO_MM, n.shape)
        obt |= k & ~externa & np.broadcast_to(z < ze, n.shape)
        comum = k & (z > p["bifurcacao"])
        interna = k & ~externa & ~obt & ~comum
        for c_, r in enumerate((comum, externa, interna, obt)):
            rot[r] = 1 + 2 * c_ + i
        lado_v = _por_corte(a | v, (lambda yy, xx: xx.max()) if l == "D" else (lambda yy, xx: xx.min())) + x0
        borda[l] = _suave(lado_v, 5 / sp[0])
    larg = MEIA_LARGURA_PRESACRAL_MM / sp[2]
    dir_, esq = np.maximum(meio - larg, borda["D"] + 3 / sp[2]), np.minimum(meio + larg, borda["E"] - 3 / sp[2])
    dir_, esq = np.minimum(dir_, meio - 8 / sp[2]), np.maximum(esq, meio + 8 / sp[2])
    teto = min(prom + 2, max(p["bifurcacao"] for p in m["lados"].values()))
    sacro = corte(org["sacrum"]) & (np.abs(x - meio) * sp[2] < 12)
    frente = _suave(_por_corte(sacro, lambda yy, xx: yy.min()), 4 / sp[0]) + y0

    c0 = int(np.clip(meio - x0, 1, n.shape[2] - 2))
    cruza = n[:, :, c0 - 1:c0 + 2].any(2)[:, :, None]
    pre = n & (z <= teto) & (z >= prom - ALTURA_PRESACRAL_MM / sp[0]) & (x > dir_[:, None, None]) & (x < esq[:, None, None])
    pre &= cruza | (y > frente[:, None, None] - FUNDO_PRESACRAL_MM / sp[1])

    pre &= (np.minimum(perto["D"], perto["E"]) > COLADO_NO_VASO_MM) | (y > frente[:, None, None] - 8 / sp[1])
    rot[pre] = 9
    fora[cx] = _alisar(rot, n, sp)
    return fora, m


def _alisar(rot, n, sp):
    """Fronteira lisa entre cadeias e sem retalho solto; a união não muda."""
    s = [ALISA_MM / v for v in sp]
    melhor, quem = np.zeros(rot.shape, np.float32), np.zeros(rot.shape, np.uint8)
    for i in np.unique(rot[n]):
        w = ndi.gaussian_filter((rot == i).astype(np.float32), s, mode="nearest")
        t = w > melhor
        melhor[t], quem[t] = w[t], i
    quem[~n] = 0
    minimo = RESTO_ML * 1000 / float(np.prod(sp))
    solto = np.zeros(n.shape, bool)
    for i in np.unique(quem[n]):
        lab, k = ndi.label(quem == i, np.ones((3, 3, 3)))
        if k > 1:
            c = np.bincount(lab.ravel())
            c[0] = 0
            ruim = (c < max(minimo, .05 * c.max())) & (c > 0)
            solto |= ruim[lab]
    if solto.any() and (n & ~solto).any():
        j = ndi.distance_transform_edt(solto | ~n, sampling=sp, return_distances=False, return_indices=True)
        quem[solto] = quem[tuple(q[solto] for q in j)]
    return quem
