"""Loja prostática: o alvo de quem já operou a próstata, montado pelos vizinhos.

Não há glândula nem vesículas para segmentar. O alvo é o espaço entre o púbis,
a bexiga, o reto e a parede da pelve, do lado de baixo da anastomose até o leito
das vesículas. Matrizes [z, y, x], z para a cabeça, y para trás, x para a
esquerda do paciente, em mm. Rascunho para revisão médica.
"""
import numpy as np
from scipy import ndimage as ndi

ABAIXO_DA_ANASTOMOSE_MM = 10.0
ACIMA_DA_SINFISE_MM = 30.0
LEITO_INTEIRO_MM = 35.0
COLO_CM2 = 6.0
PAREDE_DA_BEXIGA_MM = 6.0
ATRAS_DA_BEXIGA_MM = 10.0
ESPESSURA_MM = 16.0
FOLGA_DO_MUSCULO_MM = 8.0
ALTURAS_MM = -13.0, 0.0, 16.0
LARGURAS_MM = 24.0, 33.0, 45.0
LADO_DA_BEXIGA_MM = 0.0, 4.0, 12.0
ANGULO_DO_RETO_MM = 2.0, 9.0, 9.0
URETRA_MM = 11.0
CLIPE_HU = 350
CLIPE_PERTO_MM, CLIPE_ALCANCE_MM, CLIPE_MAX_MM3 = 4.0, 9.0, 900.0
LISO_MM = 2.0
CANTO_MM = 6.0
RECORTE_MM = 9.0
PONTA_MINIMA = 0.45


def _esfera(mm, sp):
    r = [int(np.floor(mm / s + 1e-6)) for s in sp]
    g = np.ogrid[tuple(slice(-v, v + 1) for v in r)]
    return sum((a * s) ** 2 for a, s in zip(g, sp)) <= mm * mm + 1e-6


def _maior(m):
    lab, n = ndi.label(m)
    return m if n < 2 else lab == 1 + int(np.bincount(lab.ravel())[1:].argmax())


def _preencher(v):
    """Completa os vazios de uma linha pelo vizinho, com interpolação no meio."""
    ok = np.isfinite(v)
    return np.interp(np.arange(len(v)), np.flatnonzero(ok), v[ok]) if ok.any() else v


def _suave(v, s):
    ok = np.isfinite(v)
    if not ok.any():
        return v
    w = ndi.gaussian_filter1d(ok.astype(float), s, mode="nearest")
    r = ndi.gaussian_filter1d(np.where(ok, v, 0.0), s, mode="nearest") / np.maximum(w, 1e-6)
    r[w < .05] = np.nan
    return r


def sinfise(esquerdo, direito, sp, folga_mm=14.0):
    """(corte de baixo, corte de cima, linha média em x) da sínfise púbica."""
    e, d = np.asarray(esquerdo, bool), np.asarray(direito, bool)
    if not e.any() or not d.any():
        raise ValueError("Ossos do quadril ausentes.")
    yy = np.where((e | d).any((0, 2)))[0]
    meio_y = int(np.average(yy))
    e, d = e[:, :meio_y], d[:, :meio_y]
    vao = np.full(len(e), np.inf)
    meio = np.full(len(e), np.nan)
    for z in range(len(e)):
        xe, xd = np.flatnonzero(e[z].any(0)), np.flatnonzero(d[z].any(0))
        if len(xe) and len(xd):
            vao[z] = (xe.min() - xd.max()) * sp[2]
            meio[z] = (xe.min() + xd.max()) / 2
    perto = vao <= folga_mm
    lab, n = ndi.label(ndi.binary_closing(perto, iterations=max(1, int(3 / sp[0]))))
    if not n:
        raise ValueError("Sínfise púbica fora do campo.")
    k = 1 + int(np.bincount(lab)[1:].argmax())
    z = np.flatnonzero((lab == k) & np.isfinite(meio))
    return int(z.min()), int(z.max()), float(np.median(meio[z]))


def atras_do_pubis(ossos, z0, z1, xc, sp, meia_mm=34.0):
    """y da face posterior do púbis, por corte e por coluna, sem o vão da sínfise."""
    n = int(round(meia_mm / sp[2]))
    xs = np.arange(max(0, int(xc) - n), min(ossos.shape[2], int(xc) + n + 1))
    yy = np.where(ossos[z0:z1 + 1].any((0, 2)))[0]
    meio_y = int(np.average(yy)) if len(yy) else ossos.shape[1] // 2
    r = np.full((ossos.shape[0], ossos.shape[2]), np.nan)
    for z in range(z0, z1 + 1):
        b = ossos[z, :meio_y][:, xs]
        tem = b.any(0)
        if tem.sum() < 4:
            continue
        y = _preencher(np.where(tem, b.shape[0] - 1 - b[::-1].argmax(0), np.nan).astype(float))

        y = ndi.grey_closing(y, size=max(3, int(round(16 / sp[2])) | 1), mode="nearest")
        r[z, xs] = _suave(y, 3 / sp[2])
    return r


def anastomose(hu, bexiga, reto, xc, sp, z_baixo, prostata=None):
    """Último corte, de cima para baixo, em que ainda há urina no colo da bexiga."""
    base = np.asarray(bexiga, bool)
    z = np.flatnonzero(base.any((1, 2)))
    if not len(z):
        raise ValueError("Bexiga ausente.")
    livre = ndi.binary_dilation(base, _esfera(6, sp))
    if prostata is not None:
        livre |= np.asarray(prostata, bool)
    n = int(round(18 / sp[2]))
    faixa = np.zeros_like(base)
    faixa[:, :, max(0, int(xc) - n):int(xc) + n + 1] = True
    v = ndi.gaussian_filter(np.clip(hu, -120, 200).astype(np.float32), [1.5 / sp[0], 1.8 / sp[1], 1.8 / sp[2]])
    miolo = ndi.binary_erosion(base, _esfera(6, sp))
    centro = float(np.median(hu[miolo])) if miolo.any() else 5.0
    corte = min(26.0, .5 * (max(centro, 0) + 45.0))
    urina = (v > -25) & (v < corte) | (v > 90)
    disco = _esfera(3.0, (1e3,) + tuple(sp[1:]))
    antes = base[z.min() + max(1, int(12 / sp[0]))] if len(z) > int(12 / sp[0]) else base[z.max()]
    ultimo = z.min() + max(1, int(12 / sp[0]))
    for k in range(int(ultimo), max(z_baixo, 0) - 1, -1):
        m = urina[k] & livre[k] & faixa[k] & ~reto[k]
        m = ndi.binary_opening(m, disco[0])
        m &= ndi.binary_dilation(antes, iterations=max(1, int(round(3 / sp[1]))))
        if not m.any():
            break
        antes, ultimo = m, k
    return int(ultimo)


def _abertura(bexiga, sp):
    return np.asarray(bexiga, bool).sum((1, 2)) * sp[1] * sp[2] / 100


def marcos(hu, bexiga, reto, sinf, sp, bulbo=None, prostata=None, leito_inteiro=False):
    s0, s1, xc = sinf
    za = anastomose(hu, bexiga, reto, xc, sp, s0 - int(10 / sp[0]), prostata)
    baixo = za - int(round(ABAIXO_DA_ANASTOMOSE_MM / sp[0]))
    if bulbo is not None and np.asarray(bulbo).any():
        topo = int(np.flatnonzero(np.asarray(bulbo).any((1, 2))).max())

        if abs(topo - baixo) * sp[0] <= 15:
            baixo = max(baixo, topo + 1)
    alto = s1 + int(round((LEITO_INTEIRO_MM if leito_inteiro else ACIMA_DA_SINFISE_MM) / sp[0]))
    aberta = np.flatnonzero(_abertura(bexiga, sp) >= COLO_CM2)
    fim = int(aberta.max()) if len(aberta) else s1

    if (len(hu) - 1 - fim) * sp[0] > 5:
        alto = min(alto, max(s1, fim))
    cortado = [nome for nome, sim in (("inferior", baixo < 0 or za == 0), ("superior", alto > len(hu) - 1)) if sim]
    return dict(sinfise=(s0, s1), meio_x=xc, anastomose=za, baixo=max(0, baixo), alto=min(alto, len(hu) - 1), cortado=cortado)


def montar(hu, bexiga, reto, quadril_e, quadril_d, sp, leito_inteiro=False, **extras):
    """(alvo da loja prostática, marcos usados). Trabalha só na caixa da sínfise.

    marcos["cortado"] diz qual limite previsto ficou fora da TC; o alvo sai, mas incompleto daquele lado.
    """
    sp = tuple(float(s) for s in sp)
    reto = np.asarray(reto, bool)
    if not reto.any():
        raise ValueError("Reto ausente.")
    s0, s1, xc = sinfise(quadril_e, quadril_d, sp)
    n = [int(np.ceil(mm / s)) for mm, s in zip((45, 0, 62), sp)]
    zz = slice(max(0, s0 - n[0]), min(hu.shape[0], s1 + n[0] + int(LEITO_INTEIRO_MM / sp[0])))
    xx = slice(max(0, int(xc) - n[2]), min(hu.shape[2], int(xc) + n[2] + 1))
    osso = (np.asarray(quadril_e, bool) | np.asarray(quadril_d, bool))[s0:s1 + 1, :, xx].any((0, 2))
    fim = np.where(reto[zz][:, :, xx].any((0, 2)))[0]
    if not len(fim):
        raise ValueError("Reto fora do campo da loja prostática.")
    yy = slice(max(0, int(np.flatnonzero(osso).min()) - int(10 / sp[1])), min(hu.shape[1], int(fim.max()) + int(12 / sp[1])))
    cx = (zz, yy, xx)
    corte = lambda a: None if a is None else np.ascontiguousarray(a[cx])
    alvo, m = _montar(corte(hu), corte(np.asarray(bexiga, bool)), corte(reto), corte(np.asarray(quadril_e, bool)), corte(np.asarray(quadril_d, bool)),
                      sp, (s0 - zz.start, s1 - zz.start, xc - xx.start), leito_inteiro=leito_inteiro, **{k: corte(v) for k, v in extras.items()})
    fora = np.zeros(hu.shape, bool)
    fora[cx] = alvo
    m = dict(m, meio_x=m["meio_x"] + xx.start, sinfise=tuple(v + zz.start for v in m["sinfise"]),
             **{k: m[k] + zz.start for k in ("anastomose", "baixo", "alto")})
    return fora, m


def _juntar_clipes(a, metal, impede, sp):
    """Soma o clipe encostado no leito. O da linfadenectomia, na parede da pelve, fica fora."""
    lab, n = ndi.label(metal)
    pequeno = np.bincount(lab.ravel(), minlength=n + 1) * np.prod(sp) <= CLIPE_MAX_MM3
    pequeno[0] = False
    cortes = {}
    for z in np.flatnonzero(a.any((1, 2)) & metal.any((1, 2))):
        longe = ndi.distance_transform_edt(~a[z], sampling=sp[1:])
        for i in np.unique(lab[z][pequeno[lab[z]]]):
            d = longe[lab[z] == i]
            cortes.setdefault(int(i), {})[int(z)] = (d.min(), d.max())

    entram = [i for i, c in cortes.items() if np.mean([p <= CLIPE_PERTO_MM and f <= CLIPE_ALCANCE_MM for p, f in c.values()]) >= .5]
    grosso, liga, fino = (_esfera(mm, (1e3,) + sp[1:])[0] for mm in (2.0, 5.0, 3.0))
    g = max(liga.shape)
    for z in sorted({z for i in entram for z in cortes[i]}):
        c = ndi.binary_dilation(np.isin(lab[z], entram), grosso)
        fechado = ndi.binary_closing(np.pad(a[z] | c, g), liga)[g:-g, g:-g]

        novo, _ = ndi.label(ndi.binary_opening(fechado & ~impede[z] | a[z], fino) | a[z])
        a[z] = np.isin(novo, np.unique(novo[a[z]]))
    return len(entram)


def _aparar(a):
    """Tira das pontas o corte que sobrou pela metade ou em dois pedaços."""
    area = np.zeros(len(a), int)
    for z in np.flatnonzero(a.any((1, 2))):
        area[z] = _maior(a[z]).sum()
    z = np.flatnonzero(area)
    for ponta, passo in ((z.max(), -1), (z.min(), 1)) if len(z) > 8 else ():
        vizinhos = area[[ponta + passo * k for k in range(3, 7)]]
        while area[ponta] < PONTA_MINIMA * np.median(vizinhos):
            a[ponta] = False
            ponta += passo


def _montar(hu, bexiga, reto, quadril_e, quadril_d, sp, sinf, cavidade=None, parede=None, bulbo=None,
            prostata=None, intestino=None, leito_inteiro=False):
    ossos = quadril_e | quadril_d
    m = marcos(hu, bexiga, reto, sinf, sp, bulbo, prostata, leito_inteiro)
    z0, z1 = m["baixo"], m["alto"]
    s0, s1 = m["sinfise"]
    xc = m["meio_x"]
    forma = hu.shape
    pub = atras_do_pubis(ossos, s0, s1, xc, sp)
    for z in range(z0, z1 + 1):
        if not np.isfinite(pub[z]).any():
            perto = s0 if z < s0 else s1
            pub[z] = pub[perto]

    fr, lr, cr = (np.full(forma[0], np.nan) for _ in range(3))
    for z in range(max(0, z0 - 2), min(forma[0], z1 + 3)):
        if reto[z].any():
            yy, xx = np.where(_maior(reto[z]))
            fr[z], lr[z], cr[z] = np.percentile(yy, 2), (xx.max() - xx.min() + 1) * sp[2] / 2, xx.mean()
    fr, lr, cr = (_suave(_preencher(v), 3 / sp[0]) for v in (fr, lr, cr))
    x = np.arange(forma[2])
    dx = np.abs(x - xc) * sp[2]

    abertura = _abertura(bexiga, sp)
    virada = next((z for z in range((s0 + s1) // 2, s1) if abertura[z] >= COLO_CM2), s1)
    longe = lambda m: ndi.distance_transform_edt(~m, sampling=sp[1:]) if m.any() else np.full(m.shape, np.inf)
    alvo, valido = np.zeros(forma, bool), np.zeros(forma, bool)
    y = np.arange(forma[1])[:, None]
    colado = reto if intestino is None else reto | np.asarray(intestino, bool)
    for z in range(z0, z1 + 1):
        b, subiu = bexiga[z], (z - s1) * sp[0]
        largura, passa, angulo = (float(np.interp(subiu, ALTURAS_MM, v)) for v in (LARGURAS_MM, LADO_DA_BEXIGA_MM, ANGULO_DO_RETO_MM))
        costas = np.where(b.any(0), b.shape[0] - 1.0 - b[::-1].argmax(0), np.nan)
        fundo = np.nanmedian(costas[dx <= 15]) if b[:, dx <= 15].any() else np.nan

        limite = np.fmin(fr[z], fundo + (ATRAS_DA_BEXIGA_MM + max(0.0, ATRAS_DA_BEXIGA_MM - subiu)) / sp[1]) if subiu > 0 else fr[z]
        baixa = np.where(np.isfinite(pub[z]), pub[z], np.nanmin(pub[z])) + 1

        lado = np.clip((np.abs(x - cr[z]) * sp[2] - .55 * lr[z]) / max(.45 * lr[z], 2 * angulo), 0, 1)
        tras = limite + lado * angulo / sp[1]
        dentro = (y >= baixa) & (y <= tras) & (dx <= largura)
        frente = np.nanmedian(baixa[dx <= 10])
        if z >= virada:
            # GUARDA: a frente troca o púbis pela bexiga de um corte para o outro. São duas formas: não interpole nem alise entre elas.
            frente = np.fmin(fundo - PAREDE_DA_BEXIGA_MM / sp[1], limite - ESPESSURA_MM / sp[1])
            costas = np.fmax(costas, (np.nanmax(costas) if b.any() else limite) - passa / sp[1])
            atras = colado[z] & (y > np.fmin(fundo, limite)) | (y > tras)
            dentro &= (longe(dentro & ~b & (y >= costas)) <= PAREDE_DA_BEXIGA_MM) | (longe(atras) <= ESPESSURA_MM)

        meio = .5 * (frente + limite)
        meia = max(12.0, abs(limite - meio) * sp[1] + 6)
        dentro &= (dx / (largura + 3)) ** 2 + (np.clip(np.abs(y - meio) * sp[1] - 4, 0, None) / (1.35 * meia)) ** 2 <= 1
        alvo[z] = dentro
        valido[z] = y >= baixa
    fora, rente = np.zeros(forma, bool), np.zeros(forma, bool)
    if parede is not None:
        fora |= np.asarray(parede, bool) & ~bexiga
        for z in range(max(z0, s1 + 1), z1 + 1):
            rente[z] = (longe(parede[z]) <= min(FOLGA_DO_MUSCULO_MM, (z - s1) * sp[0])) & ~bexiga[z]
        fora |= rente
    if intestino is not None:
        fora |= np.asarray(intestino, bool)
    if cavidade is not None:
        fora |= ~(np.asarray(cavidade, bool) | bexiga)

    fora[z0:m["anastomose"] + 1, :, dx <= URETRA_MM] = False
    duro = ndi.binary_dilation(ossos, _esfera(1.5, sp)) | reto
    if intestino is not None:
        duro |= np.asarray(intestino, bool)
    fora |= duro
    molde = alvo & ~duro
    alvo &= ~fora

    fecha = _esfera(RECORTE_MM, (1e3,) + sp[1:])[0]
    g = max(fecha.shape)
    for z in np.flatnonzero(alvo.any((1, 2))):
        alvo[z] |= ndi.binary_closing(np.pad(alvo[z], g), fecha)[g:-g, g:-g] & molde[z]
    fora &= ~alvo

    disco, bola = _esfera(CANTO_MM, (1e3,) + sp[1:])[0], _esfera(3, sp)
    n = len(bola)
    a = np.zeros(forma, bool)
    for trecho in (slice(z0, max(z0, virada)), slice(max(z0, virada), z1 + 1)):
        if trecho.start < trecho.stop:
            liso = (ndi.gaussian_filter(alvo[trecho].astype(np.float32), [LISO_MM / s for s in sp], mode="nearest") > .5) & ~fora[trecho]
            a[trecho] = ndi.binary_opening(np.pad(liso, ((n, n), (0, 0), (0, 0)), mode="edge"), bola)[n:-n]
    for z in np.flatnonzero(a.any((1, 2))):
        a[z] = ndi.binary_opening(a[z], disco)
    a = _maior(a) if a.any() else a
    if a.any():
        m["clipes"] = _juntar_clipes(a, (hu > CLIPE_HU) & valido & ~rente & ~ndi.binary_dilation(ossos, _esfera(2, sp)), reto | ossos, sp)
    for z in np.flatnonzero(a.any((1, 2))):
        a[z] = ndi.binary_fill_holes(a[z]) & ~(reto[z] | ossos[z])
    if a.any():
        a = _maior(a)
        _aparar(a)
    m["volume_ml"] = round(float(a.sum() * np.prod(sp) / 1000), 1)
    return a, m
