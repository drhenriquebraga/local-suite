"""Mesorreto e união de reto, montados pela anatomia que as redes já entregam.

União de reto = mesorreto + ilíacas internas + obturatórias + pré-sacral, sem
ilíacas comuns, sem ilíacas externas e sem inguinais. Vai do promontório, com
10 mm à frente do sacro, até onde a gordura do mesorreto acaba, e a parede
lateral encosta no mesorreto. A gordura isquiorretal fica fora pelo elevador do
ânus (radai_assoalho). Matrizes [z, y, x], z para a cabeça, y para trás, x para
a esquerda do paciente, em mm.
"""
import cv2
import numpy as np
from scipy import ndimage as ndi

import radai_assoalho as assoalho
from radai_alisa3d import alisar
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
PRESACRAL_MM = 10.0
RETAIS_MM = 20.0
VOLTA_MM = 6.0
FORAME_MM = 4.0
ENTRE_COMUNS_MM = 15.0
OBTURATORIA_MM = 12.0
FUNDO_LATERAL_MM = 25.0
FAIXA_MM = 16.5
ADIANTE_MM = 9.0
SUBIDA_MM = 9.0
CANAL_MM = 10.0
VOLTA_DO_MESO_MM = 5.0
VOLTA_DO_COLO_MM = 15.0
FOLGA_MM = 1.5
BEIRA_MM = 3.0
PONTA_MM = 5.0
SEPARA_MM = 24.0
FILETE_MM = 8.0
REDONDO_MM = 6.0
RECUO = 3.0
MEIO_MM = 12.0
PASSO = 6.0
PASSO_FINAL = 4.0
UNIAO_ILHA_MM2 = 60.0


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


def _sem_alca(reto, sp, alem, topo):
    """No alto, separa do reto a alça do sigmoide que sai para a frente da rampa.

    A alça redonda sai ou fica inteira: o alvo não corta a luz ao meio.
    """
    fora = reto.copy()
    for z in np.flatnonzero(reto[:topo + 1].any((1, 2))):
        lim = int(round(alem - (topo - z) * sp[0] * RAMPA / sp[1] - FRENTE_MM / sp[1]))
        if lim <= 0 or not reto[z, :lim].any():
            continue
        fora[z, :lim] = False
        d = ndi.distance_transform_edt(np.pad(reto[z], 1), sampling=sp[1:])[1:-1, 1:-1]
        centro = np.unravel_index(d[:lim].argmax(), d[:lim].shape)
        lab, _ = ndi.label(_abrir(reto[z], .7 * d[centro], sp))
        alca = (lab == lab[centro]) & (lab > 0)
        if alca.any() and np.ptp(np.where(alca)[0]) * sp[1] <= 3 * d[alca].max():
            alca = ndi.binary_dilation(alca, iterations=2) & reto[z]
            fora[z] = fora[z] | alca if 2 * alca[lim:].sum() > alca.sum() else fora[z] & ~alca

    # GUARDA: a conta é só dos cortes julgados em que o reto passa por ali. Com os outros, a alça do corte mais alto nunca tem maioria.
    n, visto = 2 * int(round(3 / sp[0])) + 1, reto.copy()
    visto[topo + 1:] = False
    saiu, visto = (ndi.uniform_filter1d(m.astype(np.float32), n, axis=0, mode="constant") for m in (reto & ~fora, visto))
    return reto & ~((saiu > .5 * visto + 1e-4) & (visto > 1e-4))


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
    fora[z0:z1] = _manso(m, sp) & (m | ~impede) | r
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


def _manso(m, sp, passo=PASSO):
    """Sem bico de um corte só nem degrau: o que anda mais que o passo se reparte entre os cortes vizinhos. O resto não muda."""
    zs = np.flatnonzero(m.any((1, 2)))
    if len(zs) < 3:
        return m
    a, b, limite = zs[0], zs[-1] + 1, passo * sp[0]
    dentro = np.full((b - a,) + m.shape[1:], -1e3, np.float32)
    for z in np.flatnonzero(m[a:b].any((1, 2))):
        dentro[z] = _longe(~m[a + z], sp) - _longe(m[a + z], sp)
    teto, piso = dentro.copy(), dentro
    for ordem in (range(1, b - a), range(b - a - 2, -1, -1)):
        for z in ordem:
            antes = z - 1 if ordem.step > 0 else z + 1
            np.minimum(teto[z], teto[antes] + limite, out=teto[z])
            np.maximum(piso[z], piso[antes] - limite, out=piso[z])
    r = m.copy()
    r[a:b] = teto + piso > 0
    return r


def _sem_solta(m):
    """A peça longe do corpo só fica se continua no corte de baixo e no de cima."""
    r = m.copy()
    zs = np.flatnonzero(m.any((1, 2)))
    for z in zs:
        lab, n = ndi.label(m[z])
        if n > 1:
            corpo = 1 + int(np.bincount(lab.ravel())[1:].argmax())
            vizinhos = [m[k] for k in (z - 1, z + 1) if zs[0] <= k <= zs[-1]]
            r[z] = np.isin(lab, [i for i in range(1, n + 1) if i == corpo or all(v[lab == i].any() for v in vizinhos)])
    return r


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


def _fim(cavidade):
    """Última linha da cavidade em cada coluna; -1 onde não há cavidade."""
    return np.where(cavidade.any(-2), cavidade.shape[-2] - 1 - cavidade[..., ::-1, :].argmax(-2), -1)


def promontorio(sacro, cavidade, sp, topo, s1=None):
    """Corte do promontório: o ponto mais anterior do sacro na linha média.

    A rede separa o corpo de S1: sem ele, o rótulo do sacro não chega ao canto, e vale a dobra da parede de trás da cavidade.
    """
    meio = int(round(np.median(np.where(sacro)[2])))
    n = max(1, int(round(8 / sp[2])))
    if s1 is not None and s1.any():
        osso = (sacro | s1)[topo:, :, max(0, meio - n):meio + n + 1]
        frente = np.where(osso.any(1), osso.argmax(1), np.nan)
        cheio = np.flatnonzero(np.isfinite(frente).mean(1) > .5)
        if len(cheio) >= 3:
            y = np.nanmedian(frente[cheio], 1)
            return topo + int(cheio[int(np.median(np.flatnonzero(y <= y.min() + .5)))])
    fim = _fim(cavidade[topo:, :, max(0, meio - n):meio + n + 1]).astype(float)
    fim[fim < 0] = np.nan
    ate = np.flatnonzero(np.isfinite(fim).mean(1) > .5)
    ate = ate[ate <= np.flatnonzero(sacro.any((1, 2))).max() + int(12 / sp[0]) - topo]
    if len(ate) < 3:
        return topo
    y = np.interp(np.arange(ate[-1] + 1), ate, np.nanmedian(fim[ate], 1))
    corda = np.linspace(y[0], y[-1], len(y))
    return topo + int((corda - y).argmax())


def faixa_presacral(cavidade, sacro, sp, base, alto, mm=PRESACRAL_MM):
    """Até mm à frente da coluna, de uma sacroilíaca à outra, entre os dois cortes.

    Conta da parede de trás da cavidade, e não do sacro: junto do promontório quem está na frente é o disco.
    """
    fora = np.zeros(cavidade.shape, bool)
    meio = int(round(np.median(np.where(sacro)[2])))
    y = np.arange(cavidade.shape[1])[:, None]
    for z in range(max(0, base), min(alto, len(cavidade))):
        fim = _fim(cavidade[z])
        vale = (fim >= 0) & sacro[z].any(0) & (np.abs(sacro[z].argmax(0) - fim) * sp[1] <= VOLTA_MM)
        for passo in (1, -1):
            x, fundo = meio, -1
            while 0 <= x < len(fim) and fim[x] >= max(0, fundo - VOLTA_MM / sp[1]):
                vale[x], fundo = True, max(fundo, fim[x])
                x += passo
        parede = (y > fim) & vale
        if parede.any():
            perto = cavidade[z] & (ndi.distance_transform_edt(~parede, sampling=sp[1:]) <= mm)
            lab, _ = ndi.label(perto)
            fora[z] = perto & np.isin(lab, np.unique(lab[:, vale])) & (lab > 0)
    return fora


def _seguida(faixa, rotulos, sacro, sp, topo):
    """Acima de topo, a faixa sem as cadeias que não entram, e só enquanto passa pela linha média ou encosta numa que entra."""
    cad = np.isin(rotulos, [NOMES.index(n) + 1 for n in ENTRAM])
    fora = faixa & ((rotulos == 0) | cad)
    meio = np.abs(np.arange(faixa.shape[2]) - np.median(np.where(sacro)[2])) * sp[2] <= PRESACRAL_MM
    for z in np.flatnonzero(fora[topo + 1:].any((1, 2))) + topo + 1:

        fora[z] = _abrir(fora[z], FORAME_MM, sp)
        lab, _ = ndi.label(fora[z] | cad[z])
        fora[z] &= np.isin(lab, np.unique(lab[cad[z] | fora[z] & meio])) & (lab > 0)
    return fora


def _entre(a, b):
    """O que fica entre duas partes de um corte: a casca convexa das duas."""
    yy, xx = np.where(a | b)
    fora = np.zeros(a.shape, np.uint8)
    casca = cv2.convexHull(np.column_stack((xx, yy)).astype(np.int32))
    cv2.fillConvexPoly(fora, casca, 1)
    return fora.astype(bool)


def _lateral(meso, rotulos, livre, sp):
    """A parede lateral vai do osso até o mesorreto, sem vão, em todo corte em que há os dois."""
    fora = np.zeros_like(meso)
    for lado in "DE":
        cadeia = np.isin(rotulos, [NOMES.index(n + lado) + 1 for n in ("interna_", "obturatoria_")])
        for z in np.flatnonzero(meso.any((1, 2)) & cadeia.any((1, 2))):
            yy, xx = np.where(cadeia[z])
            meio = int(np.where(meso[z])[1].mean())
            deste = np.arange(meso.shape[2]) <= meio if xx.mean() < meio else np.arange(meso.shape[2]) >= meio
            if not (meso[z] & deste).any():
                continue

            fundo = np.arange(meso.shape[1])[:, None] >= yy.max() - FUNDO_LATERAL_MM / sp[1]
            fora[z] |= _entre(meso[z] & deste, cadeia[z] & fundo) & livre[z]
    return fora


def _junto_da_parede(rotulos, cavidade, livre, sp):
    """A obturatória é uma faixa contínua junto da parede, da veia ilíaca externa à cadeia interna."""
    fora = np.zeros(livre.shape, bool)
    for lado in "DE":
        obt = rotulos == NOMES.index("obturatoria_" + lado) + 1
        for z in np.flatnonzero(obt.any((1, 2))):
            ys = np.flatnonzero(obt[z].any(1))
            linhas = np.zeros(obt[z].shape, bool)
            linhas[ys[0]:ys[-1] + 1] = True
            da_parede = ndi.distance_transform_edt(np.pad(cavidade[z], 1), sampling=sp[1:])[1:-1, 1:-1]
            perto = ndi.distance_transform_edt(~obt[z], sampling=sp[1:]) <= VAO_MM
            fora[z] |= linhas & perto & livre[z] & (da_parede <= OBTURATORIA_MM)
    return fora


def uniao(meso, rotulos, cavidade, orgaos, parede, sp, topo, faixa=None):
    """Mesorreto, cadeias do reto, faixa pré-sacral e o que fica entre eles, dentro da cavidade."""
    cad = np.isin(rotulos, [NOMES.index(n) + 1 for n in ENTRAM])
    outras = (rotulos > 0) & ~cad
    proibido = orgaos | parede | outras
    livre = cavidade & ~proibido
    cad &= ~orgaos
    fora = cad | meso
    zs = np.flatnonzero(meso.any((1, 2)))
    if not len(zs):
        return fora
    if faixa is not None:
        fora[zs.min():] |= (faixa & livre)[zs.min():]
    fora |= _junto_da_parede(rotulos, cavidade, livre, sp)
    fora |= _lateral(meso, rotulos, livre, sp)
    for z in np.flatnonzero(fora.any((1, 2))):
        cheio = fora[z]
        if z >= zs.min():
            cheio = cheio | _fechar(cheio, VAO_MM, sp) & livre[z]
        cheio |= ndi.binary_fill_holes(cheio) & ~proibido[z]

        cheio = _contorno_liso(cheio, meso[z] | cad[z], proibido[z], sp)
        lab, n = ndi.label(cheio)
        fica = np.bincount(lab.ravel()) * sp[1] * sp[2] >= UNIAO_ILHA_MM2
        fica[np.unique(lab[meso[z]])] = True
        fica[0] = False
        fora[z] = fica[lab]
    return fora


def forame_obturado(quadris, ate, sp):
    """O corte mais baixo em que o púbis e o ísquio ainda aparecem separados: embaixo dele o forame obturado fechou."""
    fins = []
    for osso in quadris:
        partes = []
        for corte in osso[:ate]:
            lab, _ = ndi.label(corte)
            partes.append(np.count_nonzero(np.bincount(lab.ravel())[1:] * sp[1] * sp[2] >= 30) >= 2)
        lab, n = ndi.label(partes)
        if n:
            fins.append(int(np.flatnonzero(lab == 1 + int(np.bincount(lab)[1:].argmax()))[0]))
    return int(round(np.mean(fins))) if fins else None


def _longe(m, sp):
    return ndi.distance_transform_edt(~m, sampling=sp[1:]) if m.any() else np.full(m.shape, np.inf)


def _ligar(corte, impede, sp, alcance=30.0, largura=18.0, area=300.0):
    """Une ao corpo do alvo o braço que ficou solto no corte, pelo caminho mais curto. A sobra pequena sai."""
    lab, n = ndi.label(corte)
    if n < 2:
        return corte
    areas = np.bincount(lab.ravel())[1:] * sp[1] * sp[2]
    maior = 1 + int(areas.argmax())
    junto = lab == maior
    yy, xx = np.indices(corte.shape, sparse=True)
    for i in np.argsort(-areas) + 1:
        if i == maior or areas[i - 1] < area:
            continue
        longe, perto = ndi.distance_transform_edt(~junto, sampling=sp[1:], return_indices=True)
        peca = np.where(lab == i, longe, np.inf)
        de = np.unravel_index(int(peca.argmin()), peca.shape)
        ate = perto[0][de], perto[1][de]
        junto |= lab == i
        if longe[de] > alcance:
            continue
        v = np.array([(ate[0] - de[0]) * sp[1], (ate[1] - de[1]) * sp[2]])
        a, b = (yy - de[0]) * sp[1], (xx - de[1]) * sp[2]
        t = np.clip((a * v[0] + b * v[1]) / max(float(v @ v), 1e-6), 0, 1)
        junto |= (np.hypot(a - t * v[0], b - t * v[1]) <= largura / 2) & ~impede
    return junto


def como_desenha(u, meso, reto, rotulos, cavidade, parede, orgaos, alca, colo, veias, alto, baixo, sp):
    """A união com o traço de quem desenha à mão.

    Em cima, a gordura entre os feixes das ilíacas, do promontório até o mesorreto. À frente do mesorreto entra uma faixa dos órgãos
    vizinhos. Dos lados, a faixa junto da parede vai até a altura da veia no promontório, sem a ilíaca externa. Embaixo da obturatória fica
    só a margem em volta do reto e do canal, e a fossa isquiorretal não entra. Osso e músculo ficam fora, e o contorno sai redondo.
    """
    zs = np.flatnonzero(meso.any((1, 2)))
    if not len(zs) or alto is None:
        return u
    linha, coluna = np.arange(u.shape[1])[:, None], np.arange(u.shape[2])
    alto_meso, separa = int(zs.max()), alto - int(round(SEPARA_MM / sp[0]))
    meio = float(np.mean(np.where(meso)[2]))
    lados, fim_obt = [], []
    for lado in "DE":
        cadeia = np.isin(rotulos, [NOMES.index(n + lado) + 1 for n in ("interna_", "obturatoria_")])
        if not cadeia.any():
            continue
        veia = veias[lado]
        perto = np.where(veia[max(0, alto - 4):alto])[1]
        ponta = float(perto.min()) - PONTA_MM / sp[1] if len(perto) else -1.0
        metade = coluna <= meio if np.where(cadeia)[2].mean() < meio else coluna > meio
        lados.append((cadeia, veia, ponta, metade))
        fim_obt.append(int(np.flatnonzero(cadeia.any((1, 2)))[0]))
    if not lados:
        return u
    fim_obt = int(round(np.mean(fim_obt)))

    fossa = max(fim_obt, int(zs.min())) + int(round(12 / sp[0]))

    cheios = np.flatnonzero(reto.any((1, 2)))
    if len(cheios):
        reto = reto.copy()
        for z in np.setdiff1d(np.arange(cheios[0], cheios[-1]), cheios):
            reto[z] = reto[cheios[np.abs(cheios - z).argmin()]]

    adiante = meso.copy()
    for z in zs:
        n = int(round(min(1.0, max(0.0, (alto_meso - z) * sp[0] / SUBIDA_MM - .3)) * ADIANTE_MM / sp[1]))
        for k in range(1, n + 1):
            adiante[z, :-k] |= meso[z, k:]
    fixo = parede | alca
    adiante &= ~fixo
    livre = np.zeros_like(cavidade)
    for z in np.flatnonzero(cavidade.any((1, 2))):
        livre[z] = (_longe(cavidade[z], sp) <= BEIRA_MM) & ~fixo[z] & ~colo[z]
    fora = adiante | u | _lateral(adiante, rotulos, livre, sp)
    frente_meso = float(np.percentile(np.where(meso[max(zs.min(), alto_meso - 2):alto_meso + 1])[1], 5))
    frente_alto = float(np.mean([p for _, _, p, _ in lados])) + 5 / sp[1]

    centro = float(np.mean([np.mean(np.where(v | c)[2]) for c, v, _, _ in lados]))
    frente_do_meio, antes = {}, np.inf
    for z in range(min(alto, len(u)) - 1, alto_meso, -1):
        vao = parede[z][:, np.abs(coluna - centro) * sp[2] <= 8]
        if vao.any(0).mean() > .5:
            antes = min(antes + RECUO * sp[0] / sp[1], float(np.median(vao.argmax(0)[vao.any(0)])) - RETAIS_MM / sp[1])
            frente_do_meio[z] = antes
    for z in range(max(0, min(baixo, zs.min())), min(alto, len(u))):
        corte = fora[z]
        if z >= fim_obt:
            cheia = livre[z] | alca[z] | colo[z]
            da_parede = ndi.distance_transform_edt(np.pad(cheia, 1), sampling=sp[1:])[1:-1, 1:-1]

            feixes = [cadeia[z] | veia[z] & metade & (z >= separa) for cadeia, veia, _, metade in lados]
            for feixe, (_, _, _, metade) in zip(feixes, lados):
                if feixe.any():
                    corte |= livre[z] & ~orgaos[z] & metade & (da_parede <= FAIXA_MM) & (_longe(feixe, sp) <= (12 if z >= fossa else 4))

            if z > alto_meso:
                y = np.interp(z, [alto_meso, max(alto - 1, alto_meso + 1)], [frente_meso, frente_alto])
            else:
                y = np.percentile(np.where(adiante[z])[0], 5) if adiante[z].any() else np.inf
            cad = np.any(feixes, 0)
            if cad.any() and np.isfinite(y) and z >= fossa:
                xs = np.flatnonzero(cad.any(0))
                y = min(y, frente_do_meio.get(z, y))

                atras = cheia if z <= alto_meso else livre[z] | alca[z] & (da_parede <= PRESACRAL_MM) | colo[z] & (da_parede <= VOLTA_DO_COLO_MM)
                lab, _ = ndi.label(atras & (linha >= y) & (coluna >= xs[0]) & (coluna <= xs[-1]))
                corte |= np.isin(lab, np.unique(lab[(cad | adiante[z]) & (lab > 0)])) & (lab > 0)
            for cadeia, veia, ponta, metade in lados:
                limite = ponta
                if z < separa and veia[z].any():
                    limite = max(ponta, float(np.where(veia[z])[0].max()) + 1)

                topo_do_meio = min(limite, frente_do_meio.get(z, limite))
                limite = topo_do_meio + (limite - topo_do_meio) * np.clip((np.abs(coluna - centro) * sp[2] - MEIO_MM) / MEIO_MM, 0, 1)
                corte &= ~(metade & (linha < limite)) | adiante[z]
        if z <= fim_obt + int(round(3 / sp[0])) or z < zs.min():
            corte |= _longe(reto[z], sp) <= CANAL_MM
            corte |= _longe(meso[z], sp) <= VOLTA_DO_MESO_MM
        fora[z] = corte
    fora[min(alto, len(u)):] = False
    fora[:baixo] = False
    perto_da_parede = np.zeros_like(parede)
    for z in np.flatnonzero(fora.any((1, 2))):

        perto_da_parede[z] = (_longe(parede[z], sp) <= FOLGA_MM) & ~meso[z]
        corte = fora[z] & ~perto_da_parede[z]
        corte = _ligar(corte, perto_da_parede[z], sp)
        corte = _fechar(corte, FILETE_MM, sp) & ~perto_da_parede[z] & (corte | ~alca[z])
        corte = _ligar(ndi.binary_fill_holes(corte), perto_da_parede[z], sp)

        fora[z] = _abrir(corte, REDONDO_MM, sp) | _abrir(corte, 4.0, sp) & (z > alto_meso)

    zs = np.flatnonzero(fora.any((1, 2)))
    if not len(zs):
        return u
    a, b = zs[0], zs[-1] + 1
    liso = ndi.gaussian_filter(np.pad(fora[a:b].astype(np.float32), ((4, 4), (0, 0), (0, 0)), mode="edge"), [2.0 / s for s in sp])[4:-4] >= .5
    liso = _manso(liso, sp) & (fora[a:b] | ~alca[a:b])
    fora[a:b] = liso & ~perto_da_parede[a:b]
    for z in range(a, b):
        fora[z] = _ligar(_abrir(fora[z], 4.0, sp) | meso[z], perto_da_parede[z], sp)
    fora = _sem_solta(fora)

    beira = ndi.gaussian_filter(perto_da_parede.astype(np.float32), [2.0 / s for s in sp]) >= .5
    impede = beira | parede & ~meso | alca & ~fora
    return _sem_solta(alisar(_manso(fora, sp, PASSO_FINAL) & ~impede | meso & fora, sp, impede, meso & fora))


def montar(hu, reto, colo, cavidade, orgaos, parede, rotulos, sp, topo, cabeca, bifurcacao=None, sacro=None, s1=None, quadris=(), veias=None, alca=None, falta=None):
    """Do que as redes entregam às estruturas de reto. orgaos não inclui o reto. falta é o que a margem dos vasos somou às cadeias."""
    r = retossigmoide(reto, colo, topo, sp)
    org = np.asarray(orgaos, bool) & ~r
    cav, crista = assoalho.refinar(hu, cavidade, org | reto, parede, sp, cabeca)
    do_reto = [NOMES.index(n) + 1 for n in ENTRAM]
    mais = 0
    if falta is not None:
        # GUARDA: o mesorreto se mede contra as cadeias sem a margem somada, senão poucos voxels dela mudam a gordura inteira.
        mais = np.where(falta & np.isin(rotulos, do_reto), rotulos, 0)
        mais[int(bifurcacao):] = 0
        rotulos = np.where(falta, 0, rotulos)
    lat = np.isin(rotulos, [NOMES.index(n) + 1 for n in NOMES if n != "presacral"])
    inteiros, rotulos = rotulos, rotulos.copy()
    presacral, faixa = NOMES.index("presacral") + 1, None
    alto = None if sacro is None or not (rotulos > 0).any() else promontorio(sacro, cav, sp, topo, s1) + 1
    if alto is not None:
        faixa = faixa_presacral(cav, sacro, sp, int(np.flatnonzero(sacro.any((1, 2)))[0]), alto)
        acima = np.arange(len(rotulos))[:, None, None] > topo

        centro = np.abs(np.arange(rotulos.shape[2]) - np.median(np.where(sacro)[2])) * sp[2] <= ENTRE_COMUNS_MM
        rotulos[faixa & acima & centro & np.isin(rotulos, [NOMES.index("comum_" + lado) + 1 for lado in "DE"])] = presacral
    for nome in ENTRAM if bifurcacao is not None else ():
        resto = rotulos[int(bifurcacao) if alto is None or nome != "presacral" else alto:]
        resto[resto == NOMES.index(nome) + 1] = 0
    # GUARDA: a cadeia cortada acima do limite perde o rótulo e não pode voltar pelo preenchimento.
    vetada = (inteiros > 0) & (rotulos == 0)
    if alto is not None:

        faixa = _seguida(faixa & ~org & ~parede & ~vetada, rotulos, sacro, sp, topo)
        perto = faixa_presacral(cav, sacro, sp, topo + 1, alto, RETAIS_MM)
        rotulos[(rotulos == presacral) & acima & ~perto] = 0
        rotulos[faixa & acima & (inteiros == 0)] = presacral

    alem = None
    meio = rotulos[min(topo + 2, len(rotulos) - 1)] == presacral
    if meio.any():
        alem = float(np.percentile(np.where(meio)[0], 5))
        inteiro, r = r, _sem_alca(r, sp, alem, topo)
        org = org | inteiro & ~r
    meso, info = mesorreto(hu, r, cav | r, lat, org, parede & ~r, sp, topo, alem)

    rotulos = np.where(rotulos == 0, mais, rotulos)
    u = uniao(meso, rotulos, cav, org | vetada, parede & ~r, sp, topo, faixa)
    if veias is not None and alto is not None and meso.any():
        fim = np.flatnonzero(reto.any((1, 2)))
        baixo = forame_obturado(quadris, cabeca, sp)
        baixo = max(int(fim[0]), baixo) if baixo is not None else int(np.flatnonzero(meso.any((1, 2)))[0])
        u = como_desenha(u, meso, reto | r, rotulos, cav, parede & ~r, org & ~reto, alca & ~r, colo & ~r, veias, alto, baixo, sp)

        meso = meso & u
        info.update(alto=alto - 1, baixo=baixo)
    entram = np.isin(rotulos, do_reto)
    return dict(mesorreto=meso, uniao=u, rotulos=np.where(u & entram, rotulos, 0), cavidade=cav, crista=crista, reto=r, info=info)
