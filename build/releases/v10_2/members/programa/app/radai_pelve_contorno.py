"""Das peças montadas em 1,5 mm ao contorno liso na TC. Máscara e anéis saem do mesmo desenho.

Cada região vira um campo contínuo, lido nos cortes da TC numa grade mais fina que o pixel. A borda entre duas regiões é
desenhada uma vez só e serve às duas, e as uniões são a soma exata das partes.
"""
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import SimpleITK as sitk
from scipy import ndimage as ndi
from skimage.measure import find_contours, label

PASSO_MM = 0.5
DESVIO_MM = 0.02
LADO_MAX_MM = 1.0
VOLTAS = 6
VIZINHANCA_MM = 5.0
LONGE = 6.0
FOLGA = 5



SEM_DIVISAO, DO_ALVO, RESTO = 10, 11, 22

ALTAS, BAIXAS = (23, 24), (25, 26)

SOMADAS = tuple(range(30, 37))
PASSAGEM = 37
NOS = (*range(1, DO_ALVO), *range(DO_ALVO + 1, RESTO), *ALTAS, *BAIXAS, *SOMADAS)
ALVO = tuple(range(DO_ALVO, RESTO))
TODAS = (*NOS, DO_ALVO, RESTO, PASSAGEM)
VOLUME = tuple(c for c in TODAS if c not in SOMADAS)
OSSO, VISCERA = 1, 2
DIVISA = -1


def regioes(rot, nos, alvo, uniao):
    """As peças da montagem num mapa só, em que cada voxel tem uma região. Peça ausente é None."""
    forma = next(m.shape for m in (rot, nos, alvo, uniao) if m is not None)
    mapa = np.zeros(forma, np.uint8)
    if rot is not None:
        mapa[:] = rot
    elif nos is not None:
        mapa[nos] = SEM_DIVISAO
    if alvo is not None:
        mapa[alvo] += DO_ALVO
    if uniao is not None:
        mapa[uniao & (mapa == 0)] = RESTO
    return mapa


def soma(mapa, codigos):
    return np.isin(np.arange(256), codigos)[mapa]


def da_cadeia(i):
    return (i, DO_ALVO + i, *{1: ALTAS[:1], 2: ALTAS[1:], 3: BAIXAS[:1], 4: BAIXAS[1:]}.get(i, ()))


def escolha(comuns=True, externas=True, inguinais=()):
    """O que cada região vira no pedido: 0 é ficar de fora. O pedaço do alvo que uma cadeia ocupava continua do alvo.

    inguinais: em quais lados a inguinal saiu, 0 na direita e 1 na esquerda."""
    tabela = np.arange(256, dtype=np.uint8)
    for i, entra in ((1, comuns), (2, comuns), (3, externas), (4, externas)):
        if not entra:
            tabela[i], tabela[DO_ALVO + i] = 0, DO_ALVO
    for lado in (0, 1):
        if not (comuns and externas):
            tabela[ALTAS[lado]] = 0
        if not externas or lado in inguinais:
            tabela[BAIXAS[lado]] = 0
    return tabela


def sem_pontas(rot):
    """O mapa de cadeias com as pontas de volta à ilíaca externa."""
    tabela = np.arange(256, dtype=np.uint8)
    tabela[[*ALTAS, *BAIXAS]] = 3, 4, 3, 4
    return tabela[rot]


def cadeias(mapa):
    """O número da cadeia em cada voxel."""
    tabela = np.zeros(256, np.uint8)
    for i in range(1, SEM_DIVISAO):
        tabela[list(da_cadeia(i))] = i
    return tabela[mapa]


def campo(m, sp):
    """Campo liso de uma máscara, em mm e negativo dentro, recortado em volta dela: (canto, valores).

    É o mais liso que ainda separa os mesmos centros de voxel.
    GUARDA: a folga menor que meio voxel é o que impede ponta fina, ligação estreita e corte de extremidade de sumir.
    """
    import radai_geom as geo
    caixa = ndi.find_objects(m.view(np.uint8))[0]
    m = np.pad(m[caixa], FOLGA)
    s = np.clip(geo._ate_a_borda(m, sp) - geo._ate_a_borda(~m, sp), -LONGE, LONGE)
    m = m.astype(np.float32)
    folga = .45 * min(sp)
    folga = np.clip(ndi.maximum_filter(np.abs(s), size=3) - .85 * folga, .25 * folga, folga)
    borrar = lambda a, mm: ndi.gaussian_filter(a, [mm / v for v in sp], mode="nearest", truncate=3)
    u, h = s, min(sp)
    for _ in range(VOLTAS):
        u = borrar(u, 1.2)

        parte = np.clip(.5 - u / h, 0, 1)
        falta = borrar(parte - m, VIZINHANCA_MM) / np.maximum(borrar(((parte > 0) & (parte < 1)).astype(np.float32), VIZINHANCA_MM), .02)
        u = np.clip(u + np.clip(h * falta, -h / 4, h / 4), s - folga, s + folga)
    return [c.start - FOLGA for c in caixa], u.astype(np.float32)


def _ler_na_tc(campo, ref, z, janela, passo, fora):
    """O campo num corte da TC, com `passo` pontos por pixel. A janela é em pixels, linha e coluna."""
    y, x = janela
    nx, ny = passo
    colunas, linhas = np.arange((x.stop - x.start - 1) * nx + 1) / nx + x.start, np.arange((y.stop - y.start - 1) * ny + 1) / ny + y.start

    a = campo.TransformPhysicalPointToContinuousIndex(ref.TransformContinuousIndexToPhysicalPoint((0., 0., float(z))))
    giro = np.reshape(campo.GetDirection(), (3, 3)).T @ np.reshape(ref.GetDirection(), (3, 3))
    if np.allclose(np.abs(giro), np.eye(3), atol=1e-6):
        valores, (kx, ky, _) = sitk.GetArrayViewFromImage(campo), giro.diagonal() * ref.GetSpacing() / campo.GetSpacing()
        nz, base = len(valores), int(np.floor(a[2]))
        if not -.5 <= a[2] <= nz - .5:
            return np.full((len(linhas), len(colunas)), fora, np.float32)
        f = np.float32(a[2] - base)
        corte = valores[min(max(base, 0), nz - 1)] * (1 - f) + valores[min(max(base + 1, 0), nz - 1)] * f
        saida = _linear(_linear(corte, a[1] + ky * linhas, fora).T, a[0] + kx * colunas, fora).T
        return np.ascontiguousarray(saida)
    sx, sy, sz = ref.GetSpacing()
    r = sitk.Resample(campo, [len(colunas), len(linhas), 1], sitk.Transform(), sitk.sitkLinear,
                      ref.TransformIndexToPhysicalPoint((x.start, y.start, z)), (sx / nx, sy / ny, sz), ref.GetDirection(),
                      fora, sitk.sitkFloat32)
    return sitk.GetArrayFromImage(r)[0]


def _linear(a, onde, fora):
    """As linhas da matriz nas posições pedidas, com `fora` além da borda."""
    i = np.clip(np.floor(onde).astype(int), 0, len(a) - 2)
    f = (onde - i).astype(np.float32)[:, None]
    saida = a[i] * (1 - f) + a[i + 1] * f
    saida[(onde < 0) | (onde > len(a) - 1)] = fora
    return saida


def _barreira(orgao, passo):
    """Positiva dentro do órgão, com o mesmo lado em cada centro de pixel."""
    lado = np.where(orgao, np.float32(.5), np.float32(-.5))
    u = lado
    for _ in range(VOLTAS):
        u = cv2.GaussianBlur(u, (0, 0), .8, borderType=cv2.BORDER_REPLICATE)
        u = np.where(orgao, np.maximum(u, .05), np.minimum(u, -.05))
    linhas, colunas = (_pesos(n, p) for n, p in zip(orgao.shape, passo[::-1]))
    return 3 * ((linhas @ u.astype(np.float32)) @ colunas.T)


def _pesos(n, passo):
    from radai_lung_vasos import _pesos_em
    return _pesos_em(np.arange((n - 1) * passo + 1) / passo, n)


def _ceder(mapa, sem):
    """Os nós marcados passam para a região mais próxima."""
    if sem.any():
        i = ndi.distance_transform_edt(sem, return_distances=False, return_indices=True)
        mapa[sem] = mapa[i[0][sem], i[1][sem]]


def _limpar(mapa, conf, passo):
    """Tira do mapa o que não chega a um centro de pixel e os cruzamentos em que a mesma região só se toca pela quina."""
    for _ in range(6):
        pecas = label(mapa, background=-1, connectivity=1)
        com = np.zeros(pecas.max() + 1, bool)
        com[pecas[::passo[1], ::passo[0]]] = True
        sem = ~com[pecas]
        _ceder(mapa, sem)
        a, b, c, d = mapa[:-1, :-1], mapa[:-1, 1:], mapa[1:, :-1], mapa[1:, 1:]
        ruim = (a != b) & (a != c) & (d != b) & (d != c)
        if not ruim.any():
            return
        for y, x in np.argwhere(ruim):
            nos = [(y, x), (y, x + 1), (y + 1, x + 1), (y + 1, x)]
            k = min(range(4), key=lambda i: conf[nos[i]])
            vizinho = max((nos[k - 1], nos[(k + 1) % 4]), key=lambda n: conf[n])
            mapa[nos[k]] = mapa[vizinho]
            conf[nos[k]] = np.inf


def _limpar_em_volta(mapa, fixo, passo):
    """O mesmo que _limpar, sem mexer nos nós de `fixo`: a borda deles é de um desenho que já está pronto."""
    for _ in range(6):
        pecas = label(mapa, background=-1, connectivity=1)
        com = np.zeros(pecas.max() + 1, bool)
        com[pecas[::passo[1], ::passo[0]]] = True
        sem = ~com[pecas] & ~fixo
        if sem.any() and not (sem | fixo).all():
            i = ndi.distance_transform_edt(sem | fixo, return_distances=False, return_indices=True)
            mapa[sem] = mapa[i[0][sem], i[1][sem]]
        a, b, c, d = mapa[:-1, :-1], mapa[:-1, 1:], mapa[1:, :-1], mapa[1:, 1:]
        ruim = (a != b) & (a != c) & (d != b) & (d != c)
        if not ruim.any():
            return
        for y, x in np.argwhere(ruim):
            nos = [(y, x), (y, x + 1), (y + 1, x + 1), (y + 1, x)]
            for k in range(4):
                vizinhos = [n for n in (nos[k - 1], nos[(k + 1) % 4]) if not fixo[n]]
                if not fixo[nos[k]] and vizinhos:
                    mapa[nos[k]] = mapa[vizinhos[0]]
                    break


def _bordas(mapa, fora, g):
    """Onde a borda corta cada ligação entre dois nós vizinhos, uma vez só para todas as estruturas, e os encontros de três regiões."""
    cortes = []
    for eixo in (0, 1):
        antes = tuple(slice(None, -1) if e == eixo else slice(None) for e in (0, 1))
        depois = tuple(slice(1, None) if e == eixo else slice(None) for e in (0, 1))
        a, b = mapa[antes], mapa[depois]
        t = np.zeros(a.shape, np.float32)
        y, x = np.nonzero(a != b)
        ra, rb = a[y, x].astype(int), b[y, x].astype(int)
        q = (y + (eixo == 0), x + (eixo == 1))
        def valor(n):
            livre = np.where(ra == 0, -fora[rb, n[0], n[1]], fora[ra, n[0], n[1]])
            return np.where((ra > 0) & (rb > 0), g[ra, n[0], n[1]] - g[rb, n[0], n[1]], livre)
        p, d = valor((y, x)), valor(q)
        with np.errstate(divide="ignore", invalid="ignore"):
            f = np.where((p < 0) & (d > 0), p / (p - d), np.where(p >= 0, 0., 1.))
        t[y, x] = np.clip(f, .02, .98)
        cortes.append(t)
    v, h = cortes
    return v, h, _encontros(mapa, v, h)


def _encontros(mapa, v, h, fixo=None):
    """O ponto em que três regiões se encontram, na célula em que isso acontece. Com `fixo`, ele fica em cima da borda dessas regiões."""
    a, b, c, d = mapa[:-1, :-1], mapa[:-1, 1:], mapa[1:, :-1], mapa[1:, 1:]
    n = (a != b).astype(np.uint8) + (c != d) + (a != c) + (b != d)
    encontros = {}
    for y, x in np.argwhere(n == 3):
        pontos, da_borda = [], []
        for p, q, onde in (((y, x), (y, x + 1), (y, x + h[y, x])), ((y + 1, x), (y + 1, x + 1), (y + 1, x + h[y + 1, x])),
                           ((y, x), (y + 1, x), (y + v[y, x], x)), ((y, x + 1), (y + 1, x + 1), (y + v[y, x + 1], x + 1))):
            if mapa[p] != mapa[q]:
                pontos.append(onde)
                if fixo is not None and fixo[p] != fixo[q]:
                    da_borda.append(onde)
        encontros[int(y), int(x)] = np.mean(da_borda if len(da_borda) == 2 else pontos, 0)
    return encontros


def _enxugar(trechos, mm):
    """Os trechos com menos pontos, sem desvio visível nem lado comprido. O mesmo trecho dá o mesmo resultado nos dois sentidos."""
    unicos, onde = {}, []
    for p in trechos:
        volta = (*p[0], *p[1]) > (*p[-1], *p[-2])
        p = p[::-1] if volta else p
        onde.append((unicos.setdefault(p.tobytes(), (len(unicos), p))[0], volta))
    p = np.concatenate([p for _, p in unicos.values()])
    fim = np.cumsum([len(p) for _, p in unicos.values()])
    ini = np.r_[0, fim[:-1]]
    q = p * mm
    # GUARDA: comprimento em número inteiro. Em fração, o arredondamento muda com os trechos vizinhos, e com ele os pontos que ficam.
    s = np.r_[0, np.cumsum(np.rint(1e6 * np.hypot(*np.diff(q, axis=0).T)).astype(np.int64))]
    fica = np.sort(np.r_[ini, fim - 1])
    while True:
        i, j = fica[:-1], fica[1:]
        corda, n = q[j] - q[i], j - i
        dono = np.repeat(np.arange(len(i)), n)
        v, c, comprida = q[:-1] - q[i][dono], corda[dono], np.hypot(*corda.T)[dono]
        with np.errstate(divide="ignore", invalid="ignore"):
            longe = np.where(comprida > 1e-6, np.abs(v[:, 0] * c[:, 1] - v[:, 1] * c[:, 0]) / comprida, np.hypot(*v.T))
        torto = np.maximum.reduceat(longe, i) > DESVIO_MM
        parte = (torto | (s[j] - s[i] > 1e6 * LADO_MAX_MM)) & (n > 1)
        if not parte.any():
            break

        nota = np.where(torto[dono], longe, -np.abs(2 * s[:-1] - (s[i] + s[j])[dono]))
        nota[i] = -np.inf
        k = np.flatnonzero(nota == np.maximum.reduceat(nota, i)[dono])
        k = k[np.unique(dono[k], return_index=True)[1]]
        fica = np.sort(np.concatenate((fica, k[parte[dono[k]]])))
    enxutos = [p[fica[a:b]] for a, b in zip(np.searchsorted(fica, ini), np.searchsorted(fica, fim))]
    return [enxutos[k][::-1] if volta else enxutos[k] for k, volta in onde]


def _trechos(dentro, bordas):
    """Cada anel de uma soma de regiões, em nós da grade fina (linha, coluna), partido nos encontros de três regiões."""
    v, h, encontros = bordas
    linhas, colunas = np.flatnonzero(dentro.any(1)), np.flatnonzero(dentro.any(0))
    if not len(linhas):
        return
    canto = linhas[0] - 1, colunas[0] - 1
    janela = np.pad(dentro[linhas[0]:linhas[-1] + 1, colunas[0]:colunas[-1] + 1], 1)
    for c in find_contours(janela.astype(np.float32), .5, fully_connected="low"):
        c = c[:-1] + canto
        y, x = np.floor(c).astype(int).T
        deitado = c[:, 0] == y
        p = np.stack((np.where(deitado, y, y + v[np.minimum(y, len(v) - 1), x]),
                      np.where(deitado, x + h[y, np.minimum(x, h.shape[1] - 1)], x)), 1)
        cel = list(map(tuple, np.floor((c + np.roll(c, -1, 0)) / 2).astype(int).tolist()))
        nos = [i for i, k in enumerate(cel) if k in encontros]
        if nos:

            yield [np.vstack((encontros[cel[i]], p[np.arange(i + 1, j + 1 + (len(p) if j <= i else 0)) % len(p)], encontros[cel[j]]))
                   for i, j in zip(nos, nos[1:] + nos[:1])]
        else:
            p = np.roll(p, -int(np.lexsort((p[:, 1], p[:, 0]))[0]), 0)
            yield [np.vstack((p, p[:1]))]


class Desenho:
    """As regiões na grade da TC e os anéis de qualquer soma delas.

    regioes: mapa das regiões na grade `caixa`. na_tc: o mesmo mapa levado à TC pelo vizinho mais próximo, que diz em que
    cortes cada uma existe. orgaos e orgaos_tc: OSSO e VISCERA, o que as regiões não invadem, nas duas grades. O alvo e o
    resto da união podem ter víscera dentro, como a parede da bexiga na loja: o pedaço que já tinham continua.
    """

    def __init__(self, regioes, caixa, na_tc, ref, orgaos, orgaos_tc):
        sp, tc = caixa.GetSpacing()[::-1], ref.GetSpacing()
        self.passo = nx, ny = tuple(max(1, int(np.ceil(s / PASSO_MM - .05))) for s in tc[:2])
        self.forma, self.mm = na_tc.shape, np.array([tc[1] / ny, tc[0] / nx])
        fatias = ndi.find_objects((regioes > 0).view(np.uint8))[0]
        fatias = tuple(slice(max(0, c.start - 3), c.stop + 3) for c in fatias)
        regioes, orgaos = regioes[fatias], orgaos[fatias]
        self.ref, self.orgaos_tc = ref, orgaos_tc

        codigos = [int(c) for c in np.unique(regioes) if c]
        dentro = {c: ndi.binary_dilation(m) for c in codigos if DO_ALVO <= c <= RESTO for m in [(regioes == c) & (orgaos == VISCERA)] if m.any()}
        cresce = ndi.binary_dilation(regioes > 0) & (orgaos > 0) & (regioes == 0)
        for m in dentro.values():
            cresce &= ~m
        perto = ndi.distance_transform_edt(regioes == 0, return_distances=False, return_indices=True)
        cheio = np.where(cresce, regioes[tuple(perto)], regioes)
        with ThreadPoolExecutor(3) as fila:
            pecas = {0: TODAS, **{c: (c,) for c in codigos}}
            if len({c in ALVO for c in codigos}) == 2:
                pecas[DIVISA] = ALVO
            self.campos = dict(zip(pecas, fila.map(lambda p: campo(soma(cheio, p), sp), pecas.values())))
        if RESTO in self.campos:

            canto, valores = self.campos[RESTO]
            self.campos[RESTO] = canto, np.maximum(valores - PASSO_MM, 0)
        def imagem(canto, valores):
            img = sitk.GetImageFromArray(valores)
            img.SetSpacing(caixa.GetSpacing())
            img.SetDirection(caixa.GetDirection())
            img.SetOrigin(caixa.TransformContinuousIndexToPhysicalPoint([float(a + c.start) for a, c in zip(canto, fatias)][::-1]))
            return img
        self.campos = {c: imagem(*peca) for c, peca in self.campos.items()}
        self.livres = {c: imagem([0, 0, 0], m.astype(np.float32)) for c, m in dentro.items()}
        cortes = np.flatnonzero((na_tc > 0).any((1, 2)))
        with ThreadPoolExecutor(3) as fila:
            self.cortes = dict(zip(cortes.tolist(), fila.map(lambda z: self._corte(int(z), na_tc[z]), cortes)))
        del self.campos, self.livres, self.orgaos_tc

    def _corte(self, z, na_tc):
        """O corte na grade fina: (canto em pixels, mapa, bordas)."""
        nx, ny = self.passo
        def janela(m, folga):
            return tuple(slice(max(0, int(k[0]) - folga), min(n, int(k[-1]) + folga + 1))
                         for k, n in zip((np.flatnonzero(m.any(1)), np.flatnonzero(m.any(0))), m.shape))
        onde = cy, cx = janela(na_tc > 0, 3)
        def ler(peca, j, fora=LONGE):
            return _ler_na_tc(peca, self.ref, z, j, self.passo, fora)
        na_tc, orgao = na_tc[onde], self.orgaos_tc[z][onde]
        todas = ler(self.campos[0], onde)
        codigos = [int(c) for c in np.unique(na_tc) if c]
        g = np.full((max(codigos) + 1, *todas.shape), LONGE, np.float32)
        fora = g.copy()
        comum, impede = _barreira(orgao > 0, self.passo) if orgao.any() else None, orgao > 0
        for c in codigos:
            y, x = janela(na_tc == c, 4)
            j = slice(y.start + cy.start, y.stop + cy.start), slice(x.start + cx.start, x.stop + cx.start)
            g[c, y.start * ny:(y.stop - 1) * ny + 1, x.start * nx:(x.stop - 1) * nx + 1] = ler(self.campos[c], j) if len(codigos) > 1 else 0
            b = comum
            if c in self.livres and b is not None:
                livre = (ler(self.livres[c], onde, 0.)[::ny, ::nx] >= .5) & (orgao == VISCERA)
                impede &= ~(livre & (na_tc == c))
                b = _barreira((orgao > 0) & ~livre, self.passo)
            fora[c] = todas if b is None else np.maximum(todas, b)
        if DIVISA in self.campos:

            lado = np.clip(4 * ler(self.campos[DIVISA], onde), -1, 1)
            for c in codigos:
                g[c] += lado if c in ALVO else -lado
        mapa = g.argmin(0).astype(np.uint8)
        borda = np.take_along_axis(fora, mapa[None].astype(np.intp), 0)[0]
        if len(codigos) > 1:
            ordem = np.partition(g, 1, 0)[:2]
            conf = np.where(borda < 0, np.minimum(-borda, ordem[1] - ordem[0]), borda)
        else:
            conf = np.abs(borda)
        mapa[borda >= 0] = 0
        self._repor(mapa, conf, na_tc, impede)
        _limpar(mapa, conf, self.passo)
        mapa[[0, -1]], mapa[:, [0, -1]] = 0, 0
        return (cy.start, cx.start), mapa, _bordas(mapa, fora, g)

    def _repor(self, mapa, conf, na_tc, impede):
        """Cada peça que o corte tinha continua nele. Peça ou furo novo, e lasca de menos de meio pixel, passam ao vizinho."""
        nx, ny = self.passo
        centros = mapa[::ny, ::nx]
        novas = label(mapa, background=-1, connectivity=1)
        tinha = np.zeros(novas.max() + 1, bool)
        tinha[novas[::ny, ::nx][centros == na_tc]] = True

        for k in np.flatnonzero(tinha & (np.bincount(novas.ravel()) < nx * ny / 2)):
            y, x = np.argwhere(novas == k)[0]
            perto = mapa[max(0, y - 2 * ny):y + 2 * ny + 1, max(0, x - 2 * nx):x + 2 * nx + 1]
            aqui = min(y, 2 * ny), min(x, 2 * nx)
            for codigos in (*map(da_cadeia, range(1, DO_ALVO)), ALVO, TODAS):
                pecas = label(soma(perto, codigos), background=-1, connectivity=1)
                if (pecas == pecas[aqui]).sum() < nx * ny / 2:
                    tinha[k] = False
                    break
        tinha[novas[::ny, ::nx][impede & (centros == 0)]] = True
        _ceder(mapa, ~tinha[novas])

        for codigos in (*map(da_cadeia, range(1, DO_ALVO)), ALVO):
            tinha_ali = soma(na_tc, codigos)
            if not tinha_ali.any():
                continue
            pecas = label(tinha_ali, background=0, connectivity=2)
            tem = np.zeros(pecas.max() + 1, bool)
            tem[pecas[tinha_ali & soma(centros, codigos)]] = True
            for y, x in np.argwhere(~tem[pecas] & tinha_ali & ~impede):
                bloco = np.s_[max(0, y * ny - ny // 2):y * ny + ny // 2 + 1, max(0, x * nx - nx // 2):x * nx + nx // 2 + 1]
                mapa[bloco], conf[bloco] = na_tc[y, x], LONGE

    def com(self, cortes):
        """Outro desenho na mesma grade, com estes cortes."""
        novo = object.__new__(Desenho)
        novo.passo, novo.forma, novo.mm, novo.cortes = self.passo, self.forma, self.mm, cortes
        return novo

    def trocar(self, tabela):
        """O mesmo desenho com outro número em cada região. A borda das que ficam não muda."""
        novos = ((z, (canto, tabela[mapa], bordas)) for z, (canto, mapa, bordas) in self.cortes.items())
        return self.com({z: corte for z, corte in novos if corte[1].any()})

    def somar(self, outro):
        """Este desenho com o que `outro` tem em volta dele. Onde os dois se encostam, a borda é a deste."""
        nx, ny = self.passo
        cortes = {}
        for z in sorted({*self.cortes, *outro.cortes}):
            partes = [d.cortes[z] for d in (self, outro) if z in d.cortes]
            y0, x0 = (min(p[0][i] for p in partes) for i in (0, 1))
            linhas = max((p[0][0] - y0) * ny + p[1].shape[0] for p in partes)
            colunas = max((p[0][1] - x0) * nx + p[1].shape[1] for p in partes)
            def levar(d):
                m, v, h = np.zeros((linhas, colunas), np.uint8), np.full((linhas - 1, colunas), .5, np.float32), np.full((linhas, colunas - 1), .5, np.float32)
                if z in d.cortes:
                    (y, x), mapa, (dv, dh, _) = d.cortes[z]
                    y, x = (y - y0) * ny, (x - x0) * nx
                    m[y:y + mapa.shape[0], x:x + mapa.shape[1]] = mapa
                    v[y:y + dv.shape[0], x:x + dv.shape[1]] = np.where(dv > 0, dv, .5)
                    h[y:y + dh.shape[0], x:x + dh.shape[1]] = np.where(dh > 0, dh, .5)
                return m, v, h
            (m, v, h), (m2, v2, h2) = levar(self), levar(outro)
            fixo = m > 0
            m = np.where(fixo, m, m2)
            _limpar_em_volta(m, fixo, self.passo)
            v, h = np.where(fixo[:-1] | fixo[1:], v, v2), np.where(fixo[:, :-1] | fixo[:, 1:], h, h2)
            encontros = _encontros(m, v, h, fixo)
            if z in self.cortes:
                (y, x), _, (_, _, de_antes) = self.cortes[z]
                y, x = (y - y0) * ny, (x - x0) * nx
                encontros.update({(a + y, b + x): p + [y, x] for (a, b), p in de_antes.items() if (a + y, b + x) in encontros})
            cortes[z] = (y0, x0), m, (v, h, encontros)
        return self.com(cortes)

    def mapa(self):
        """As regiões na grade da TC."""
        cheio, (nx, ny) = np.zeros(self.forma, np.uint8), self.passo
        for z, ((y, x), mapa, _) in self.cortes.items():
            m = mapa[::ny, ::nx]
            cheio[z, y:y + m.shape[0], x:x + m.shape[1]] = m
        return cheio

    def aneis(self, pedidos):
        """Os anéis de cada soma de regiões pedida, em índice contínuo da TC: {nome: [(corte, pontos (x, y), área)]}."""
        saida = {nome: [] for nome in pedidos}
        for z, ((y, x), mapa, bordas) in self.cortes.items():
            aneis = [(nome, a) for nome, codigos in pedidos.items() for a in _trechos(soma(mapa, codigos), bordas)]
            fila = iter(_enxugar([t for _, a in aneis for t in a], self.mm) if aneis else ())
            for nome, a in aneis:
                p = np.concatenate([next(fila)[:-1] for _ in a])
                if len(p) >= 3:
                    q = p[:, ::-1] / self.passo + [x, y]
                    saida[nome].append((z, q, .5 * float(np.dot(q[:, 0], np.roll(q[:, 1], -1)) - np.dot(np.roll(q[:, 0], -1), q[:, 1]))))
        return saida
