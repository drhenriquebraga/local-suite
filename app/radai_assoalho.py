"""Assoalho pélvico: o elevador do ânus separa a gordura do mesorreto da gordura isquiorretal.

O músculo é uma lâmina fina e clara entre duas gorduras escuras. A cavidade da
rede dá o lugar aproximado; a crista de densidade entre as duas gorduras dá o
limite. Matrizes [z, y, x], z para a cabeça, y para trás, em mm.
"""
import numpy as np
from scipy import ndimage as ndi

FAIXA_MM = 18.0
FORA_MM = 5.0
GRUDE = 0.35
LISO_MM = 0.9
ABRE_MM = 3.0


def _esfera(mm, sp):
    r = [int(np.floor(mm / s)) for s in sp]
    g = np.ogrid[tuple(slice(-v, v + 1) for v in r)]
    return sum((a * s) ** 2 for a, s in zip(g, sp)) <= mm * mm + 1e-6


def _dist(m, sp):
    return ndi.distance_transform_edt(m, sampling=sp).astype(np.float32)


def refinar(hu, cavidade, orgaos, parede, sp, teto=None):
    """Cavidade pélvica corrigida pelo elevador do ânus.

    orgaos: reto, bexiga, próstata, vesículas, útero (dentro da pelve).
    parede: osso e músculos da parede, que nunca entram.
    teto: primeiro corte acima do qual a cavidade da rede fica como está.
    """
    from skimage.segmentation import watershed
    sp = tuple(float(s) for s in sp)
    cav = np.asarray(cavidade, bool)
    # GUARDA: sem cavidade, ou com buraco de valores na TC, a loja e o mesorreto ainda sairiam, com forma inventada.
    if not cav[:None if teto is None else max(int(teto), 0)].any():
        raise ValueError("Cavidade pélvica ausente.")
    if not np.issubdtype(hu.dtype, np.integer) and not np.isfinite(hu).all():
        raise ValueError("TC com valores não finitos.")
    if not np.asarray(orgaos).any():
        return cav.copy(), np.zeros_like(cav)
    z = np.flatnonzero(cav.any((1, 2)))
    z0, z1 = int(z.min()), int(z.max()) + 1
    teto = z1 if teto is None else min(int(teto), z1)
    yy, xx = np.where(cav[z0:teto].any(0))
    g = [int(np.ceil(FAIXA_MM / s)) + 2 for s in sp]
    cx = (slice(max(0, z0 - g[0]), min(cav.shape[0], teto + g[0])),
          slice(max(0, yy.min() - g[1]), min(cav.shape[1], yy.max() + g[1])),
          slice(max(0, xx.min() - g[2]), min(cav.shape[2], xx.max() + g[2])))
    c, o, p = cav[cx], np.asarray(orgaos, bool)[cx], np.asarray(parede, bool)[cx]
    p = p & ~o
    v = ndi.gaussian_filter(np.clip(hu[cx].astype(np.float32), -130, 70), [LISO_MM / s for s in sp])
    dentro, fora = _dist(c, sp), _dist(~c, sp)
    borda = np.where(c, dentro, fora)
    faixa = (borda <= FAIXA_MM) & ~p
    gordo = v < -45
    marca = np.zeros(c.shape, np.int32)
    marca[c & (dentro > FAIXA_MM) & ~p] = 1
    marca[o] = 1
    marca[~c & (fora > FORA_MM) & (fora <= FAIXA_MM) & gordo & ~p & ~o] = 2

    relevo = (v + 130) / 200 - GRUDE * (borda / FAIXA_MM) ** 2
    rot = watershed(relevo, markers=marca, mask=faixa | (marca > 0))
    novo = rot == 1
    novo &= ~p
    st = _esfera(ABRE_MM, sp)
    aberto = ndi.binary_opening(novo | o, st)
    novo = (novo & aberto) | (o & c)
    lab, n = ndi.label(novo)
    if n > 1:
        fica = np.zeros(n + 1, bool)
        fica[np.unique(lab[o])] = True
        fica[0] = False
        novo = fica[lab]
    saida = cav.copy()
    k = max(0, min(teto - cx[0].start, novo.shape[0]))
    baixo = slice(cx[0].start, cx[0].start + k)
    saida[baixo] = False
    saida[(baixo,) + cx[1:]] = novo[:k]
    crista = np.zeros_like(cav)
    linha = (rot == 1) & ndi.binary_dilation(rot == 2)
    crista[(baixo,) + cx[1:]] = (linha & (v > -60))[:k]
    return saida, crista
