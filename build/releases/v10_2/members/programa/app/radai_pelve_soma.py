"""As peças que se somam ao alvo da pelve: ilíacas externas, inguinais, ilíacas comuns e canal anal.

O alvo não muda, e cada peça é só o que falta em volta dele: a divisa é o próprio contorno do alvo, redondo de um lado e côncavo do outro,
e não uma reta. Quem manda na divisa: o alvo, as externas, e então as comuns, as inguinais e o canal anal.

Inguinais, com os músculos como parede: em cima, onde o vaso deixa a pelve óssea; embaixo, a borda inferior das tuberosidades isquiáticas;
na frente, 20 mm do vaso e a 5 mm da pele; de lado, a borda medial do sartório; atrás, iliopsoas, pectíneo e adutor longo; no meio, 20 mm
do vaso. A margem de 7 mm da externa vira esse compartimento aos poucos, em volta da saída da pelve, e a divisa entre as duas acompanha o
ligamento inguinal. As externas, as inguinais e as comuns são alisadas de uma vez, como um volume só, e depois repartidas. Canal anal: do fim do alvo à margem anal, com CANAL_MM em volta do canal e dos esfíncteres.

Com o canal anal, o fim do alvo do reto ganha a peça "reto": ele alarga aos poucos, o canal afina aos poucos, e um vira o outro sem degrau.

Matrizes [z, y, x], z para a cabeça, y para trás, x para a esquerda do paciente, em mm.
"""
import numpy as np
from scipy import ndimage as ndi

from radai_alisa3d import alisar, alisar_rotulos
from radai_pelve_margem import MARGEM_MM

LISO_MM = (3.0, 2.0, 2.0)
PONTA_MM = 12.0
ABRE_MM = (12.0, 30.0)
INCLINA = (.6, .5)
DIVISA_MM = 14.0
FENDA_MM = 7.0
FRESTA_MM = 4.0
LISO_DA_VIRILHA_MM = (5.0, 3.0, 3.0)
LISO_DO_VASO_MM = (4.0, 1.0, 1.0)
VOLTA_MM = 3.0
FINO_MM = 5.0
SOBE_MM = 18.0
FOSSO_MM = 15.0
VAO_MM = 6.0
FRENTE_MM, MEDIAL_MM, LATERAL_MM, ATRAS_MM = 20.0, 20.0, 25.0, 8.0
PELE_MM = 5.0
CANAL_MM = 10.0
ILHA_ML = 1.0
LASCA_MM = 2.5
TUNEL_MM2 = 600.0
PASSA_MM = (24.0, 15.0)
RECOLHE = .4
CUNHA = 1.0
FOLGA_MM = 1.5
CANAL_MINIMO_ML = 10
DOBRA_MM2 = 150.0
DOBRA_MM = 15.0
PAREDE_MM = 35.0
FAIXA_MM = 9.0
RAIO_MM = 14.0
FIM_DA_EXTERNA_MM = 27.0
FALTA_MM = 6.0
OSSO_CORTADO_MM2 = 150.0
LADOS = (("D", "right", 1), ("E", "left", 2))
PECAS = ("externa", "inguinal", "comum", "canal")

REGIOES = ("comum_D", "comum_E", "externa_D", "externa_E", "inguinal_D", "inguinal_E", "canal", "reto")
MONTADAS = ("externa_D", "externa_E", "inguinal_D", "inguinal_E", "comum", "canal")


def _bola(raio, mm):
    n = [int(raio / m) for m in mm]
    g = np.ogrid[tuple(slice(-k, k + 1) for k in n)]
    return sum((a * m) ** 2 for a, m in zip(g, mm)) <= raio * raio + 1e-6


def _longe(m, mm):
    return ndi.distance_transform_edt(m, sampling=mm)


def _crescer(m, raio, mm):
    """A máscara com uma bola em volta de cada voxel."""
    return _longe(~m, mm) <= raio + 1e-6 if m.any() else m.copy()


def _fechar(m, raio, mm, folga):
    """Enche o que uma bola de fora não alcança. O que está além da folga da matriz conta como fora."""
    cheio = np.pad(_crescer(np.pad(m, folga), raio, mm), 1)
    k = folga + 1
    return (_longe(cheio, mm) > raio + 1e-6)[k:-k, k:-k, k:-k]


def _em_volta(m, folga):
    """A caixa da máscara com folga em voxels, por eixo."""
    return tuple(slice(max(0, c.start - f), min(n, c.stop + f)) for c, f, n in zip(ndi.find_objects(m.view(np.uint8))[0], folga, m.shape))


def _pecas(m, mm, ml):
    """Só os pedaços com pelo menos ml mililitros."""
    lab, n = ndi.label(m)
    if not n:
        return m
    fica = np.bincount(lab.ravel()) * float(np.prod(mm)) / 1000 >= ml
    fica[0] = False
    return fica[lab]


def _osso(org):
    return org["sacrum"] | org["hip_left"] | org["hip_right"] | org["femur_left"] | org["femur_right"] | org["spine"]


def _piso(org):
    """O corte mais baixo dos ísquios."""
    return min(int(np.flatnonzero(org["hip_" + lado].any((1, 2)))[0]) for _, lado, _ in LADOS)


def _cortado(osso, corpo, mm):
    """Se a TC acaba com o osso ainda inteiro, e não depois da ponta dele."""
    z, n = int(np.flatnonzero(osso.any((1, 2)))[0]), int(FALTA_MM / mm[0])
    return osso[z].sum() * mm[1] * mm[2] > OSSO_CORTADO_MM2 and (z < n or not corpo[z - n:z].any((1, 2)).all())


def sem_lascas(m, mm):
    """Tira a casca fina que sobra rente ao contorno do alvo. O miolo da peça e a beira dele ficam."""
    if not m.any():
        return m
    return m & _crescer(ndi.binary_opening(m, _bola(LASCA_MM, mm)), 2 * LASCA_MM, mm)


def tuneis(u, z0, z1, mm):
    """Os furos que atravessam o conjunto de frente para trás, entre os cortes z0 e z1, vistos no plano coronal."""
    fora = np.zeros(u.shape, bool)
    for y in np.flatnonzero(u[z0:z1].any((0, 2))):
        plano = u[z0:z1, y]
        lab, n = ndi.label(ndi.binary_fill_holes(plano) & ~plano)
        if n:
            fica = np.bincount(lab.ravel()) * mm[0] * mm[2] <= TUNEL_MM2
            fica[0] = False
            fora[z0:z1, y] = fica[lab]
    return fora


def pontas(e, mm):
    """A mesma peça com as duas pontas em cúpula: perto do fim, cada corte guarda só o miolo."""
    zs, n = np.flatnonzero(e.any((1, 2))), int(round(PONTA_MM / mm[0]))
    fora = e.copy()
    if len(zs) < 3 * n:
        return fora
    for k in range(n):
        alto = np.sqrt(1 - ((n - k) / (n + .5)) ** 2)
        for z in (int(zs[0]) + k, int(zs[-1]) - k):
            d = ndi.distance_transform_edt(np.pad(e[z], 1))[1:-1, 1:-1]
            fora[z] = d >= (1 - alto) * d.max() if d.max() else False
            fora[z] &= e[z]
    return fora


def encaixe(rot, fixo, mm, alta, baixa):
    """O mapa de cadeias sem divisa reta com as ilíacas comuns e externas. Só muda de quem é cada voxel; o conjunto é o mesmo.

    A quina que o volume principal faz na divisa passa para a vizinha, e as duas pontas da externa viram cúpula: o que sai
    ganha o número `alta` ou `baixa`, mais um na esquerda. `fixo` é o alvo, que não cede nada."""
    novo, somadas = rot.copy(), np.isin(rot, (1, 2, 3, 4)) & ~fixo
    if not somadas.any():
        return novo
    cx = _em_volta(somadas, [int(2 * RAIO_MM / m) + 2 for m in mm])
    r, x, f = novo[cx], somadas[cx], fixo[cx]
    t, perto = ndi.distance_transform_edt(~x, sampling=mm, return_indices=True)
    p = (r > 4) & ~x | f
    d = _longe(np.pad(p | x, 1), mm)[1:-1, 1:-1, 1:-1]

    raio = ndi.maximum_filter(np.where(p, d, 0), size=[2 * int(RAIO_MM / m) + 1 for m in mm])
    raio = np.clip(ndi.gaussian_filter(raio, [3 / m for m in mm]), 4, RAIO_MM)
    q = p & (d < raio) & (t < raio) & ((raio - d) ** 2 + (raio - t) ** 2 > raio * raio)

    fica = p & ~q
    q |= fica & (t < RAIO_MM) & ~_crescer(ndi.binary_opening(fica, _bola(3.5, mm)), 3.5, mm)
    lisa = lambda m: ndi.gaussian_filter(m.astype(np.float32), [2 / v for v in mm])
    q = p & ~f & (t < RAIO_MM + 4) & (lisa(x | q) > lisa(p & ~q))
    q |= p & ~q & ~f & (t < RAIO_MM + 4) & ~_pecas(p & ~q, mm, ILHA_ML)
    r[q] = r[tuple(k[q] for k in perto)]
    for i in (0, 1):
        e = (novo == 3 + i) & ~fixo
        zs = np.flatnonzero(e.any((1, 2)))
        if len(zs):
            sai = e & ~pontas(e, mm)
            meio = (zs[0] + zs[-1]) // 2
            novo[meio:][sai[meio:]], novo[:meio][sai[:meio]] = alta + i, baixa + i
    return novo


def femorais(ct, vaso, duro, piso, mm):
    """Os vasos femorais, seguidos corte a corte para baixo a partir do fim das ilíacas da rede. Devolve o vaso inteiro, das ilíacas ao piso."""
    v = vaso.copy()
    zs = np.flatnonzero(v.sum((1, 2)) * mm[1] * mm[2] >= 40)
    if not len(zs):
        return v
    fim, voxel = int(zs[0]), mm[1] * mm[2]
    area = float(np.median(v[fim:fim + 8].sum((1, 2)))) * voxel
    mole = ndi.gaussian_filter(np.where(duro[:fim], -100, ct[:fim]).astype(np.float32), (0, .5, .5)) > 0
    um = _bola(3.1, mm)[2]
    atual, parado = v[fim], 0
    for z in range(fim - 1, max(-1, piso - 1), -1):
        cand = mole[z] & ndi.binary_dilation(atual, um)
        lab, n = ndi.label(cand)
        novo = np.zeros_like(cand)
        if n:
            toca = np.bincount(lab[atual], minlength=n + 1)
            toca[0] = 0
            novo = (toca >= max(2, .15 * toca.max()))[lab] & (lab > 0)
            novo = ndi.binary_opening(novo) | novo & atual
        if novo.sum() * voxel > 1.7 * area:
            novo &= ndi.binary_dilation(atual)
        if novo.sum() * voxel < .25 * area:
            parado += 1
            novo = atual
            if parado * mm[0] > 15:
                break
        else:
            parado = 0
        v[z] = atual = novo
    return v


def trilha(ct, vaso, osso, piso, mm, menor=40.0, largura=9.0):
    """O mesmo caminho de `femorais` para quando não há músculo rotulado: a vizinhança do vaso num corte procura o lugar dela no de baixo."""
    v = vaso.copy()
    zs = np.flatnonzero(v.sum((1, 2)) * mm[1] * mm[2] >= menor)
    if not len(zs):
        return v
    fim, anda, r = int(zs[0]), 2, int(24 / mm[1])
    area = float(np.median(v[fim:fim + 8].sum((1, 2))))
    hu = ndi.gaussian_filter(np.clip(np.where(osso, 200, ct), -120, 200).astype(np.float32), (0, .7, .7))
    g = np.arange(-r, r + 1)
    peso = np.exp(-(g[:, None] ** 2 + g[None] ** 2) * mm[1] * mm[2] / (2 * largura ** 2))
    centro, forma, passos = np.array([w.mean() for w in np.where(v[fim])]), v[fim].astype(np.float32), []
    janela = lambda z, y, x: hu[z, y - r:y + r + 1, x - r:x + r + 1]
    for z in range(fim - 1, max(-1, piso - 1), -1):
        y, x = (int(round(c)) for c in centro)
        if min(y, x) < r + anda or y >= ct.shape[1] - r - anda or x >= ct.shape[2] - r - anda or hu[z].max() < -100:
            break
        custo = np.array([[(peso * (janela(z + 1, y, x) - janela(z, y + a, x + b)) ** 2).sum() for b in range(-anda, anda + 1)] for a in range(-anda, anda + 1)])
        i, j = np.unravel_index(custo.argmin(), custo.shape)
        passo = []
        for n, c in ((i, custo[:, j]), (j, custo[i])):
            curva = c[n - 1] - 2 * c[n] + c[n + 1] if 0 < n < 2 * anda else 0
            passo.append(n - anda + ((c[n - 1] - c[n + 1]) / (2 * curva) if curva > 0 else 0))
        passos.append(passo)
        passo = np.mean(passos[-3:], 0)
        centro, forma = centro + passo, ndi.shift(forma, passo, order=1)
        mole = (hu[z] > 0) & ~osso[z]
        novo = (forma > .5) & mole
        if novo.sum() < .7 * area:
            novo |= ndi.binary_dilation(novo) & mole

        v[z] = novo if novo.sum() >= .3 * area else forma > .5
        forma = .8 * forma + .2 * ndi.gaussian_filter(v[z].astype(np.float32), .7)
    return v


def paredes(ct, vaso, osso, psoas, z0, z1, lado, mm):
    """Os músculos em volta do vaso femoral, pela imagem: todos, e os da frente e de fora, que fazem as vezes do sartório.

    Num corte, cada corpo de tecido mole vale por si. Não são parede o vaso com contraste nem o linfonodo: o corpo pequeno do lado de dentro
    do vaso, e o que é curto e cercado de gordura."""
    from skimage.feature import peak_local_max
    from skimage.segmentation import watershed
    todos, de_fora = np.zeros(ct.shape, bool), np.zeros(ct.shape, bool)
    cx = _em_volta(vaso & (np.arange(len(ct)) < z1)[:, None, None], [0, int(60 / mm[1]), int(60 / mm[2])])[1:]
    hu = ndi.gaussian_filter(np.where(osso[z0:z1][:, cx[0], cx[1]], -200, np.clip(ct[z0:z1][:, cx[0], cx[1]], -200, 200)).astype(np.float32), (1, .8, .8))
    solto, voxel = np.zeros(hu.shape, bool), mm[1] * mm[2]
    for k, z in enumerate(range(z0, z1)):
        v = vaso[z][cx]
        if not v.any():
            continue
        longe = _longe(~v, mm[1:])
        mole = hu[k] > 5
        d = ndi.gaussian_filter(_longe(mole, mm[1:]), .7)
        marca, n = np.zeros(mole.shape, np.int32), 2
        marca[psoas[z][cx] & mole] = 1
        for p in peak_local_max(d, min_distance=4, threshold_abs=3.0, exclude_border=False):
            if not marca[tuple(p)] and not v[max(0, p[0] - 3):p[0] + 4, max(0, p[1] - 3):p[1] + 4].any():
                marca[tuple(p)] = n
                n += 1
        marca[v & mole] = n
        corpos = watershed(-d, marca, mask=mole)
        cy, cx_ = (float(w.mean()) for w in np.where(v))
        for i, onde in enumerate(ndi.find_objects(corpos, max_label=n - 1), 1):
            if i < 2 or onde is None:
                continue
            c = corpos[onde] == i
            if c.sum() * voxel < 120 or hu[k][onde][c].mean() > 110:
                continue
            yy, xx = np.where(c)
            dy, dx = (yy.mean() + onde[0].start - cy) * mm[1], (xx.mean() + onde[1].start - cx_) * mm[2]
            if np.hypot(dy, dx) < 9:
                continue
            de_lado = -dx if lado == "D" else dx
            if de_lado < 0 and dy < 10 and c.sum() * voxel < 700:
                continue
            todos[z][cx][onde][c & (longe[onde] <= PAREDE_MM)] = True
            if de_lado > 8 and dy < 6:
                de_fora[z][cx][onde][c] = True
            beira = np.pad(c, 1)
            volta = ndi.binary_dilation(beira) & ~beira
            perto = np.pad(mole, 1)[onde[0].start:onde[0].stop + 2, onde[1].start:onde[1].stop + 2]
            if c.sum() * voxel < 500 and (volta & ~perto).sum() > .5 * volta.sum():
                solto[k][onde][c] = True

    for m in (todos[z0:z1][:, cx[0], cx[1]], de_fora[z0:z1][:, cx[0], cx[1]], solto):
        m[:] = ndi.uniform_filter1d(m.astype(np.float32), 5, axis=0, mode="nearest") > .5

    lab, n = ndi.label(solto)
    for i, onde in enumerate(ndi.find_objects(lab), 1):
        if (onde[0].stop - onde[0].start) * mm[0] < 30:
            c = lab[onde] == i
            for m in (todos, de_fora):
                m[z0:z1][:, cx[0], cx[1]][onde][c] = False
    return todos, de_fora


def suave(t):
    """De 0 a 1 sem quina nas duas pontas."""
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def tronco(vaso, sartorio, lado, z1):
    """O vaso femoral sem o ramo que sai para fora, por trás do sartório: até o corte z1, o que passa da borda medial dele, se for a parte menor."""
    fora = vaso.copy()
    for z in np.flatnonzero(vaso[:z1].any((1, 2)) & sartorio[:z1].any((1, 2))):
        beira, x = np.where(sartorio[z])[1], np.arange(vaso.shape[2])
        ramo = vaso[z] & (x <= beira.max() if lado == "D" else x >= beira.min())
        if ramo.sum() < .4 * vaso[z].sum():
            fora[z] &= ~ramo
    return fora


def a_vista(vaso, parede, dist, ate, mm):
    """Num corte, o que o vaso alcança sem dar a volta num músculo. `dist`, a distância em linha reta; `ate`, até onde se procura, em mm."""
    cx = _em_volta(vaso, [int(ate / m) + 2 for m in mm])
    v, livre, passo = vaso[cx], ~parede[cx] | vaso[cx], min(mm)
    chega, cheio = np.where(v, 0, np.inf), v
    for k in range(1, int(ate / passo) + 3):
        novo = ndi.binary_dilation(cheio, ndi.generate_binary_structure(2, 1 + k % 2), mask=livre)
        chega[novo & ~cheio] = k * passo
        cheio = novo
    fora = np.zeros(vaso.shape, bool)
    fora[cx] = chega <= 1.1 * dist[cx] + VOLTA_MM
    return fora


def inguinal(ct, vaso, rede, duro, sartorio, corpo, z0, z1, lado, mm, acima=0):
    """O compartimento em volta dos vasos femorais, do corte z0 ao z1, o fim da externa, e mais `acima` cortes. A direita do paciente fica no x menor.

    Devolve também o que o vaso alcança sem dar a volta num músculo: atrás da ponta do pectíneo a gordura já é de outro espaço.

    GUARDA: a margem sai de 7 mm e chega à do compartimento ao longo de ABRE_MM. Se ela abre em poucos cortes, a soma ganha uma prateleira."""
    fora, vista, alto = np.zeros(vaso.shape, bool), np.zeros(vaso.shape, bool), min(len(vaso), z1 + acima)
    fundo = _longe(corpo[z0:alto], mm)
    for z in range(z0, alto):
        if not vaso[z].any():
            continue
        dist, (iy, ix) = ndi.distance_transform_edt(~vaso[z], sampling=mm[1:], return_indices=True)
        y, x = np.indices(dist.shape)
        dy, dx = (y - iy) * mm[1], (x - ix) * mm[2]
        medial = dx if lado == "D" else -dx

        abre = np.sqrt(1 + 3 * suave(((z1 - z - .5) * mm[0] + ABRE_MM[0]) / sum(ABRE_MM))) - 1
        frente, atras, meio, de_lado = (MARGEM_MM + (v - MARGEM_MM) * abre for v in (FRENTE_MM, ATRAS_MM, MEDIAL_MM, LATERAL_MM))
        r = (dy / np.where(dy < 0, frente, atras)) ** 2 + (dx / np.where(medial > 0, meio, de_lado)) ** 2 <= 1
        r |= rede[z] & (dist <= de_lado) & (dy <= 0)
        if sartorio[z].any():
            beira = np.where(sartorio[z])[1]
            r &= x > beira.max() if lado == "D" else x < beira.min()
        r |= dist <= MARGEM_MM
        vista[z] = a_vista(vaso[z], duro[z], dist, LATERAL_MM + FENDA_MM, mm[1:])
        fora[z] = r & vista[z] & ~(duro[z] & ~vaso[z]) & (fundo[z - z0] > PELE_MM) | vaso[z]
    return fora, vista


def acertar(m, vaso, barra, livre, mm):
    """A inguinal sem fenda e sem ponta solta: entra a gordura estreita entre ela e o músculo, e sai o que é fino e longe do vaso.

    Devolve também a margem de 7 mm do vaso dentro dela, que nada tira."""
    if not m.any():
        return m, m
    cx = _em_volta(m, [int(FENDA_MM / v) + 2 for v in mm])
    p, b, pode, fora, do_vaso = m[cx], barra[cx], livre[cx], np.zeros(m.shape, bool), np.zeros(m.shape, bool)

    pode = pode & p.any((1, 2))[:, None, None]
    cheio = p | (_fechar(p, FENDA_MM, mm, 6) | _fechar(p | b, FENDA_MM, mm, 6) & _crescer(p, FRESTA_MM, mm)) & pode
    miolo = _longe(np.pad(cheio, 1), mm)[1:-1, 1:-1, 1:-1] > FINO_MM

    v = ndi.gaussian_filter(vaso[cx].astype(np.float32), [g / s for g, s in zip(LISO_DO_VASO_MM, mm)], mode="nearest") > .5
    v &= _crescer(miolo, FINO_MM, mm)

    alcance = ndi.binary_dilation(v, ndi.generate_binary_structure(3, 2), int(np.ceil(MARGEM_MM / min(mm))), mask=cheio)
    margem = _crescer(v, MARGEM_MM, mm) & alcance
    cheio &= ~_ponta_fina(cheio, margem, mm)
    fora[cx], do_vaso[cx] = _pecas(alisar(cheio, mm, ~pode & ~v, margem, LISO_DA_VIRILHA_MM, 0), mm, ILHA_ML), margem
    return fora, do_vaso


def _ponta_fina(m, margem, mm):
    """O que uma bola de FINO_MM não alcança por dentro da peça, fora a margem do vaso."""
    miolo = _longe(np.pad(m, 1), mm)[1:-1, 1:-1, 1:-1] > FINO_MM
    return m & ~_crescer(miolo, FINO_MM + .5 * mm[2], mm) & ~margem


def divisa(m, vaso, corte, lado, mm):
    """O que da peça fica abaixo do ligamento inguinal: a divisa cruza o vaso no corte dado e sobe para fora e para a frente."""
    z = min(max(corte, int(np.flatnonzero(vaso.any((1, 2)))[0])), len(vaso) - 1)
    cy, cx = (float(w.mean()) for w in np.where(vaso[z]))
    zz, yy, xx = np.ogrid[tuple(slice(0, n) for n in m.shape)]
    de_fora = (cx - xx if lado == "D" else xx - cx) * mm[2]
    sobe = np.clip(INCLINA[0] * de_fora + INCLINA[1] * (cy - yy) * mm[1], -DIVISA_MM, DIVISA_MM)
    return m & ((zz - corte) * mm[0] < sobe)


def _fundo(corpo, m, mm):
    """A distância à pele, só em volta da máscara; longe dela, zero."""
    f = np.zeros(m.shape, np.float32)
    if m.any():
        cx = _em_volta(m, [int(3 * PELE_MM / v) for v in mm])
        # GUARDA: o corte em que a TC acaba não é pele. Medida através dele, a distância tiraria os últimos cortes do vaso.
        zs = cx[0].start + np.flatnonzero(corpo[cx].any((1, 2)))
        if len(zs):
            cx = (slice(int(zs[0]), int(zs[-1]) + 1), *cx[1:])
            f[cx] = _longe(corpo[cx], mm)
    return f


def do_topo(comum, alvo, bruto, margem, barra, topo, fim, mm):
    """As comuns saindo da forma do topo do alvo e chegando à delas aos poucos, em SOBE_MM. Muda `comum`; a margem do vaso fica sempre."""
    n = int(round(SOBE_MM / mm[0]))
    dentro = lambda m: _longe(np.pad(m, 1), mm[1:])[1:-1, 1:-1] - _longe(~m, mm[1:])
    comeco = dentro(alvo[topo] | bruto[topo])
    for z in range(topo + 1, min(topo + 1 + n, fim + 1)):
        if not bruto[z].any():
            continue
        p = suave((z - topo - .5) * mm[0] / SOBE_MM)
        comum[z] = ((1 - p) * comeco + p * dentro(bruto[z]) > 0) & ~barra[z] | margem[z] & bruto[z]


def repartir(bruto, ganho, mm):
    """De quem é cada voxel do volume já alisado: do número mais próximo em bruto, com a divisa lisa e sem ilha de um dentro do outro."""
    dona = alisar_rotulos(np.where(ganho, bruto, 0), mm, ganho, LISO_MM[0])
    cx = _em_volta(ganho, (2, 2, 2))
    d = dona[cx]
    for k in np.unique(d[d > 0]):
        m = d == k
        ilha = m & ~_pecas(m, mm, max(ILHA_ML, .1 * m.sum() * np.prod(mm) / 1000))
        outras = (d > 0) & ~m

        if ilha.any() and not (ilha == m).all() and outras.any():
            longe, perto = ndi.distance_transform_edt(~outras, sampling=mm, return_indices=True)
            troca = ilha & (longe <= VAO_MM)
            d[troca] = d[tuple(perto)][troca]
    return dona


def canal(ct, reto, corpo, duro, alto, mm):
    """O canal anal com os esfíncteres, do fim do alvo à margem anal: a coluna de partes moles entre as fossas isquiorretais.

    Devolve a máscara e se a margem anal foi alcançada dentro da TC."""
    fora = np.zeros(ct.shape, bool)
    zs = np.flatnonzero(reto.any((1, 2)))
    if not len(zs):
        return fora, False
    z = min(int(alto) + int(6 / mm[0]), int(zs[-1]))
    z = max(z, int(zs[0]))
    cy, cx = (float(np.mean(w)) for w in np.where(reto[z]))
    mole = ndi.gaussian_filter(np.where(duro[:z + 1], -100, np.clip(ct[:z + 1], -100, 100)).astype(np.float32), (0, .7, .7)) > -20
    funda = _longe(np.pad(corpo[:z + 1 + int(np.ceil(4 / mm[0]))], ((0, 0), (1, 1), (1, 1))), mm)[:, 1:-1, 1:-1]
    yy, xx = np.ogrid[:ct.shape[1], :ct.shape[2]]
    fino = 0
    for z in range(z, -1, -1):
        perto = np.hypot((yy - cy) * mm[1], (xx - cx) * mm[2])
        if funda[z, int(round(cy)), int(round(cx))] <= 4:
            break

        c = ndi.binary_fill_holes(mole[z] & (perto <= 18) | reto[z] & (perto <= 25))
        c = ndi.binary_opening(c, iterations=2) | reto[z] & (perto <= 25)
        lab, n = ndi.label(c)
        if n:
            quais = lab[perto <= 6]
            quais = quais[quais > 0]
            if len(quais):
                c = lab == np.bincount(quais).argmax()
                fora[z] = c
                ny, nx = (float(np.mean(w)) for w in np.where(c))
                passo = np.hypot((ny - cy) * mm[1], (nx - cx) * mm[2])
                k = min(1.0, 2.0 / max(passo, 1e-6))
                cy, cx = cy + (ny - cy) * k, cx + (nx - cx) * k
        fino = fino + 1 if fora[z].sum() * mm[1] * mm[2] < DOBRA_MM2 else 0
        if fino * mm[0] > DOBRA_MM:
            if fora[z].any():
                fora[z:z + fino] = False
            break
    zs = np.flatnonzero(fora.any((1, 2)))

    return fora, bool(len(zs)) and zs[0] * mm[0] > 10 and bool(corpo[zs[0] - 1].any())


def passagem(alvo, tubo, anal, baixo, mm):
    """O alvo do reto virando o canal anal, corte a corte, em volta do corte `baixo`, em que o alvo acaba.

    GUARDA: a forma sai das distâncias aos dois contornos, uma perdendo peso e a outra ganhando. Margem que nasce num corte só volta a fazer degrau."""
    (sobe, desce), forma = (int(round(v / mm[0])) for v in PASSA_MM), np.zeros(alvo.shape, bool)
    dentro = lambda m: _longe(np.pad(m, 1), mm[1:])[1:-1, 1:-1] - _longe(~m, mm[1:])
    centro = lambda m: np.array([w.mean() for w in np.where(m)])
    fim, comeco = dentro(alvo[baixo]), dentro(tubo[baixo - 1])
    c_alvo, c_anal = centro(alvo[baixo]), centro(anal[baixo] if anal[baixo].any() else anal[baixo - 1])
    peso = lambda z: (lambda t: t * t * (3 - 2 * t))(min(1.0, (baixo + sobe - z - .5) / (sobe + desce)))
    for z in range(baixo, min(len(alvo), baixo + sobe)):
        if not alvo[z].any():
            break
        forma[z] = (1 - peso(z)) * dentro(alvo[z]) + peso(z) * ndi.shift(comeco, centro(alvo[z]) - c_alvo, order=1, mode="nearest") > 0
    for z in range(baixo - 1, -1, -1):
        if not tubo[z].any():
            break
        do_alvo = ndi.shift(fim, centro(anal[z]) - c_anal, order=1, mode="nearest") if anal[z].any() else fim
        sobra = do_alvo - (baixo - z) * mm[0] * RECOLHE > 0
        if z < baixo - desce and not (sobra & ~tubo[z]).any():
            break
        forma[z] = ((1 - peso(z)) * do_alvo + peso(z) * dentro(tubo[z]) > 0) | sobra
    return forma


def montar(ct, org, alvo, rede, vaso, musculo, sartorio, marcos, mm, reto, disco, pedidas=PECAS, externa_no_alvo=False, parede=None):
    """{peça: máscara} e {peça: o que faltou a ela}. `alvo` é o que já existe e não muda; `rede`, o mapa de drenagens; `vaso`, {lado: ilíacas};
    `musculo`, o que barra; `disco`, os discos da coluna; `pedidas`, quais de PECAS sair; `externa_no_alvo`, se ele já traz as externas;
    `parede`, o músculo da parede da pelve. Com o canal anal sai também "reto", o que o fim do alvo ganha para virar o canal sem degrau."""
    avisos, saida = {}, {}
    com_externa = externa_no_alvo or "externa" in pedidas
    coluna = _osso(org)
    psoas = org["iliopsoas_left"] | org["iliopsoas_right"]
    duro = coluna | psoas | musculo | disco
    vasos = vaso["D"] | vaso["E"]
    fora = duro | org["urinary_bladder"] | org["small_bowel"] | org["colon"] | org["duodenum"] | org["prostate"]
    corpo = ndi.binary_fill_holes(ndi.binary_opening(ct > -300, iterations=2))
    lab, n = ndi.label(corpo)
    if n:
        corpo = lab == np.bincount(lab.ravel())[1:].argmax() + 1
    del lab

    def soma(base, peca, fora=fora):
        """O que a peça acrescenta à base, com o vão entre as duas fechado e o conjunto liso. `fora` é onde ela não entra."""
        if not peca.any():
            return peca
        cx = _em_volta(peca, [int(VAO_MM / m) + 8 for m in mm])
        t, p, f, v = base[cx], peca[cx], fora[cx], vasos[cx]
        cheio = _fechar(t | p, VAO_MM, mm, 4) & _crescer(p, VAO_MM, mm) & ~f | t | p
        liso = alisar(cheio, mm, f & ~v & ~t, t | p & v, LISO_MM, 0, planas=False)
        r = np.zeros(base.shape, bool)
        r[cx] = sem_lascas(liso & ~t, mm)
        return _pecas(r, mm, ILHA_ML)


    bruto, vf, margens, vista = np.zeros(alvo.shape, np.uint8), {}, {}, {}
    numero = {nome: k for k, nome in enumerate(MONTADAS, 1)}
    por = lambda m, nome: np.putmask(bruto, m & (bruto == 0), numero[nome])
    piso = _piso(org) if "inguinal" in pedidas else 0
    for l, lado, v in LADOS:
        peca, teto = "inguinal_" + l, marcos["lados"][l].get("fim_da_externa")
        if "inguinal" in pedidas:
            fv = tronco(femorais(ct, vaso[l], duro, piso, mm), sartorio[l], l, teto)
            vasos |= fv
            if fv[:teto].any():
                vf[l] = fv
                zf = int(np.flatnonzero(fv.any((1, 2)))[0])
                if zf > piso + int(FALTA_MM / mm[0]):
                    avisos[peca] = "o vaso femoral não foi seguido até o fim do ísquio"
                elif _cortado(org["hip_" + lado], corpo, mm):
                    avisos[peca] = "a TC acaba antes do fim do ísquio"
            else:
                avisos[peca] = "o vaso femoral não foi seguido até o fim do ísquio"
        inteira = _pecas(rede == 2 + v, mm, ILHA_ML) if com_externa else np.zeros(alvo.shape, bool)
        zs = np.flatnonzero(inteira.any((1, 2)))
        if len(zs):
            if "inguinal" not in pedidas:

                ponta = slice(max(0, zs[0] - int(round(PONTA_MM / mm[0]))), zs[0])
                inteira[ponta] = inteira[zs[0]] & ~duro[ponta]
            e, meio = pontas(inteira, mm), (zs[0] + zs[-1]) // 2
            if l in vf and peca not in avisos:
                e[:meio] = inteira[:meio]
        if l in vf:
            i, vista[l] = inguinal(ct, fv, rede == 9 + v, duro, sartorio[l], corpo, zf, teto, l, mm, int(ABRE_MM[0] / mm[0]) if com_externa else 0)
            if len(zs):
                i |= e & (np.arange(len(e)) < teto + int(ABRE_MM[0] / mm[0]))[:, None, None]
            # GUARDA: o vaso fica mesmo rente à pele. O metal de uma prótese faz uma faixa preta que passa por ar.
            vista[l] = vista[l] & (_fundo(corpo, i, mm) > PELE_MM) | fv
            i, margens[l] = acertar(i & ~(fora & ~fv), fv, duro, ~fora & vista[l], mm)
            if not com_externa:
                i[(zf + teto) // 2:] = pontas(i, mm)[(zf + teto) // 2:]
            if "externa" not in pedidas:
                por(i, peca)
            elif peca in avisos:
                # GUARDA: a inguinal incompleta pode não ser entregue. A externa não cede nada a ela, e acaba sozinha.
                por(e if len(zs) else i & False, "externa_" + l)
                por(i, peca)
            else:
                por(divisa(i, fv, teto, l, mm), peca)
                por(i, "externa_" + l)
        if len(zs):
            if "externa" in pedidas:
                por(e, "externa_" + l)
            if "comum" in pedidas:

                e[:max(meio, int(marcos["promontorio"]) - int(30 / mm[0]))] = True
                por(inteira & ~e, "comum")
    comum = np.isin(rede, (1, 2)) & ("comum" in pedidas)
    topo = int(np.flatnonzero(alvo.any((1, 2)))[-1])
    if not com_externa:

        comum[topo + 1:] |= np.isin(rede[topo + 1:], (3, 4)) & comum.any()
    comum = _pecas(comum, mm, ILHA_ML)
    if comum.any():

        cx = _em_volta(comum | vasos, [int((FOSSO_MM + 2 * 12) / m) + 1 for m in mm])
        fosso, zc = np.zeros(comum.shape, bool), np.flatnonzero(comum.any((1, 2)))
        fosso[cx] = _fechar((comum | coluna | psoas)[cx], 12, mm, 8) & ~fora[cx] & (_longe(~vasos[cx], mm) <= FOSSO_MM)
        fosso[zc[-1] + 1:] = False
        fosso[:max(zc[0], topo + 1)] = False
        comum = _pecas(comum | fosso, mm, ILHA_ML)
        meio = int(marcos["promontorio"])
        z0, z1 = max(0, meio - int(20 / mm[0])), meio + int(40 / mm[0])
        junto = alvo | comum | (bruto > 0)
        furo = tuneis(junto, z0, z1, mm)

        frente = _longe(~(coluna | disco)[z0:z1], mm) <= FAIXA_MM
        furo[z0:z1] |= frente & _fechar(junto[z0:z1], 18, mm, 8)
        comum |= furo & ~fora & ~junto
        do_topo(comum, alvo, (bruto > 0) | comum, np.isin(rede, (1, 2, 3, 4)), fora & ~vasos, topo, int(zc[-1]), mm)
        por(comum, "comum")
    bruto[alvo] = 0
    if bruto.any():
        ganho = soma(alvo, bruto > 0)

        zs = np.flatnonzero((bruto > 0).any((1, 2)))
        ganho[:zs[0]] = ganho[zs[-1] + 1:] = False
        for l, margem in margens.items():

            teto = marcos["lados"][l]["fim_da_externa"]
            cx = _em_volta(margem, [int(LATERAL_MM / v) for v in mm])
            tira = ganho[cx] & ~vista[l][cx]
            tira |= _ponta_fina((ganho | alvo)[cx] & ~tira, margem[cx], mm)
            tira[max(0, teto - cx[0].start):] = False

            fim = int(np.flatnonzero(vf[l].any((1, 2)))[0]) - cx[0].start
            tira[:max(0, fim)] = ganho[cx][:max(0, fim)]
            ganho[cx] &= ~tira
        ganho = _pecas(ganho, mm, ILHA_ML)
        # GUARDA: as peças se repartem depois de alisadas. Alisada uma por uma, cada divisa vira degrau ou lasca de uma sobre a outra.
        dona = repartir(bruto, ganho, mm)
        for nome, k in numero.items():
            if (dona == k).any():
                saida[nome] = dona == k
    base = np.logical_or.reduce([alvo, *saida.values()])
    if "canal" in pedidas:
        baixo = int(np.flatnonzero(alvo.any((1, 2)))[0])
        anal, inteiro = canal(ct, reto, corpo, duro, baixo, mm)
        if anal.any():
            volta = _crescer(anal, CANAL_MM, mm)
            # GUARDA: a rede do cólon cobre também o reto e o canal. Ali ela não barra, senão o gás vira um furo na peça.
            barra = fora & ~(org["colon"] & volta)
            volta &= corpo & ~coluna & ~musculo
            volta[baixo + int(PONTA_MM / mm[0]):] = False
            tubo = soma(alvo, volta | anal, barra)
            tubo[baixo:] = False
            for z in np.flatnonzero(tubo.any((1, 2))):
                tubo[z] = ndi.binary_fill_holes(tubo[z])
            if tubo[baixo - 1].any():
                forma = passagem(alvo, tubo, anal, baixo, mm)
                z0, z1 = (int(v) for v in np.flatnonzero(forma.any((1, 2)))[[0, -1]])
                z1 += 1
                impede = barra[z0:z1].copy()
                if parede is not None:
                    impede[baixo - z0:] |= parede[baixo:z1]
                impede = (_longe(~impede, mm) <= FOLGA_MM) & ~alvo[z0:z1] & ~anal[z0:z1]
                lisa = alisar(forma[z0:z1] & ~impede | alvo[z0:z1], mm, impede, alvo[z0:z1], LISO_MM, 0) & corpo[z0:z1]
                tubo[z0:baixo] = lisa[:baixo - z0] | anal[z0:baixo] & ~barra[z0:baixo]
                # GUARDA: a divisa entre o reto e o canal não é um plano. O canal sobe em cunha pela borda do que o reto ganhou.
                cresce = lisa[baixo - z0:] & ~base[baixo:z1]
                for k, corte in enumerate(cresce):
                    tubo[baixo + k] = corte & (_longe(~alvo[baixo + k], mm[1:]) > CUNHA * k * mm[0])
                saida["reto"] = np.zeros(alvo.shape, bool)
                saida["reto"][baixo:z1] = cresce & ~tubo[baixo:z1]
            for peca in ("inguinal_D", "inguinal_E"):
                tubo &= ~saida.get(peca, np.False_)
                if "reto" in saida:
                    saida["reto"] &= ~saida.get(peca, np.False_)
            saida["canal"] = _pecas(tubo & ~alvo, mm, ILHA_ML)
            if not saida["canal"].any():
                saida.pop("reto", None)
            if not inteiro:
                avisos["canal"] = "a TC acaba antes da margem anal, ou o canal anal não foi reconhecido"
        if "canal" not in saida or saida["canal"].sum() * np.prod(mm) / 1000 < CANAL_MINIMO_ML:
            avisos["canal"] = "a TC acaba antes da margem anal, ou o canal anal não foi reconhecido"
    for peca in MONTADAS:
        if peca.split("_")[0] in pedidas and peca not in avisos and not saida.get(peca, np.False_).any():
            avisos[peca] = "sem volume nesta TC"
    return saida, avisos


def com_inguinais(rot, da_rede, vaso, barra, marcos, mm, cortar):
    """As drenagens com as inguinais embaixo das externas. `da_rede`, {lado: (externa, inguinal)}. Anota em `marcos` onde cada externa acaba.

    A externa vai até o topo da cabeça do fêmur. No quadril que subiu, a cabeça a cortaria dentro da pelve, e quem manda é o fim
    da externa na rede. Com `cortar` falso ela já está pronta, e fica como veio."""
    fora = rot.copy()
    cortes = lambda m: np.flatnonzero(_pecas(m, mm, ILHA_ML).any((1, 2)))
    for l, _, v in LADOS:
        zs, chao = cortes(rot == 2 + v), marcos["lados"][l]["cabeca"]
        if len(zs):
            abaixo = fora[:zs[0]]
            abaixo[_pecas(da_rede[l][0] & ~barra, mm, ILHA_ML)[:zs[0]] & (abaixo == 0)] = 2 + v
            cabeca, chao = chao, min(chao, int(cortes(fora == 2 + v)[0]) + int(FIM_DA_EXTERNA_MM / mm[0])) if cortar else int(zs[0])
            if cortar and chao < cabeca:

                trecho = fora[chao:cabeca]
                trecho[(_crescer(vaso[l], MARGEM_MM, mm) & ~barra)[chao:cabeca] & (trecho == 0)] = 2 + v
        marcos["lados"][l]["fim_da_externa"] = chao
        baixo = fora[:chao]
        baixo[baixo == 2 + v] = 9 + v
        i = da_rede[l][1] & ~barra
        i[chao + int(10 / mm[0]):] = False
        fora[_pecas(i, mm, ILHA_ML) & (fora == 0)] = 9 + v
    return fora


def sem_musculo(ct, org, alvo, rede, vaso, marcos, mm, reto, disco, pedidas, externa_no_alvo, musculo_da_pelve=None, seguidos=None):
    """`montar` na TC em que nenhuma rede rotulou os músculos da coxa: na virilha, a parede é a que se vê na imagem.

    seguidos recebe a artéria femoral achada abaixo da ilíaca da rede: {"iliac_artery_left": máscara, "iliac_artery_right": máscara}."""
    vaso, parede, frente = dict(vaso), np.zeros(ct.shape, bool), {}
    if "inguinal" in pedidas:
        osso, piso = _osso(org), _piso(org)
        for l, lado, _ in LADOS:

            feixe, arteria = trilha(ct, vaso[l], osso, piso, mm), trilha(ct, org["iliac_artery_" + lado], osso, piso, mm, 20.0, 6.0)
            if seguidos is not None:
                seguidos["iliac_artery_" + lado] = arteria & ~vaso[l]
            vaso[l] = feixe | arteria
            todos, frente[l] = paredes(ct, vaso[l], osso, org["iliopsoas_left"] | org["iliopsoas_right"], piso,
                                       marcos["lados"][l]["fim_da_externa"], l, mm)
            parede |= todos
    return montar(ct, org, alvo, rede, vaso, parede, frente, marcos, mm, reto, disco, pedidas, externa_no_alvo, musculo_da_pelve)


def num_mapa(pecas, rede, alvo):
    """As peças num mapa só, com os números de REGIOES. A comum se reparte pela cadeia mais próxima."""
    mapa = np.zeros(alvo.shape, np.uint8)
    for peca in (*MONTADAS, "reto"):
        m = pecas.get(peca, np.False_) & (mapa == 0) & ~alvo
        if peca != "comum":
            mapa[m] = REGIOES.index(peca) + 1
        elif m.any():
            cx = _em_volta(m, (40, 40, 40))
            de = np.isin(rede[cx], (1, 2, 3, 4))
            perto = ndi.distance_transform_edt(~de, return_distances=False, return_indices=True)
            mapa[cx][m[cx]] = 1 + (rede[cx][tuple(perto)][m[cx]] % 2 == 0)
    return mapa
