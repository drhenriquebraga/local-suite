"""O anel mais liso que ainda separa os mesmos centros de pixel.

Um contorno tirado da máscara anda pela borda dos pixels, em degraus. Entre um
centro de dentro e o centro de fora ao lado, porém, a curva pode passar em
qualquer ponto sem mudar a releitura. Cada vértice corre só nessa ligação, e a
escolha é a de menor curvatura com a mesma área do anel original.
"""
import numpy as np

FOLGA_PX = 0.42
PASSO_PX = 0.5
MAIOR_ANEL = 900


def _ligacoes(corte):
    """Meio de cada ligação cortada pela borda, na ordem do anel, e o sentido de dentro para fora."""
    from skimage.measure import find_contours
    m = np.pad(np.asarray(corte, bool), 1)
    aneis = find_contours(m.astype(np.float32), 0.5, fully_connected="high")
    if not aneis:
        return None, None
    def area(p):
        return abs(np.dot(p[:-1, 0], p[1:, 1]) - np.dot(p[1:, 0], p[:-1, 1]))
    p = max(aneis, key=area)[:-1]
    if len(p) < 6:
        return None, None
    antes, depois = np.floor(p).astype(int), np.ceil(p).astype(int)
    if not ((np.abs(depois - antes).sum(1) == 1) & (m[tuple(antes.T)] != m[tuple(depois.T)])).all():
        return None, None
    fora = np.where(m[tuple(antes.T)][:, None], depois - antes, antes - depois).astype(float)
    return p - 1.0, fora


def _area(p):
    q = np.roll(p, -1, 0)
    return 0.5 * float(np.dot(p[:, 1], q[:, 0]) - np.dot(q[:, 1], p[:, 0]))


def _na_caixa(Q, c, t, lim):
    """Mínimo de t'Qt/2 - c't com |t| <= lim, por conjuntos ativos."""
    n = len(c)
    preso = np.zeros(n, int)
    for _ in range(40):
        livre = preso == 0
        t = lim * preso.astype(float)
        if livre.any():
            t[livre] = np.linalg.solve(Q[np.ix_(livre, livre)], c[livre] - Q[np.ix_(livre, ~livre)] @ t[~livre])
        puxa = c - Q @ t
        novo = np.where(livre, np.where(t > lim, 1, np.where(t < -lim, -1, 0)),
                        np.where(puxa * preso > 0, preso, 0))
        if np.array_equal(novo, preso):
            break
        preso = novo
    return np.clip(t, -lim, lim)


def mais_liso(corte, area_px=None, voltas=3):
    """Anéis (x, y) em pixels, do preferido ao mais seguro. Lista vazia se o anel não serve.

    O primeiro passa por uma spline e pode escapar de um centro numa ponta fina.
    O segundo liga os vértices por retas e mantém os centros por construção."""
    from scipy.interpolate import CubicSpline
    meio, fora = _ligacoes(corte)
    if meio is None or len(meio) > MAIOR_ANEL:
        return []
    n = len(meio)
    alvo = float(np.count_nonzero(corte) if area_px is None else area_px)
    if _area(meio) < 0:
        meio, fora = meio[::-1], fora[::-1]
    i = np.arange(n)
    a, d = (i - 1) % n, (i + 1) % n
    t = np.zeros(n)
    for _ in range(voltas):
        p = meio + t[:, None] * fora
        h1 = np.maximum(np.hypot(*(p - p[a]).T), 0.2)
        h2 = np.maximum(np.hypot(*(p[d] - p).T), 0.2)

        largo = p[(i + 2) % n] - p[(i - 2) % n]
        normal = np.column_stack((largo[:, 1], -largo[:, 0])) / np.maximum(np.hypot(*largo.T), 1e-6)[:, None]
        w = 2.0 / (h1 + h2) * np.sqrt((h1 + h2) / 2.0)
        ca, cd = w / h1, w / h2
        c0 = -(ca + cd)
        B = np.zeros((n + 1, n))
        B[i, a] += ca * (normal * fora[a]).sum(1)
        B[i, d] += cd * (normal * fora[d]).sum(1)
        B[i, i] += c0 * (normal * fora).sum(1)
        b = -(ca[:, None] * normal * meio[a] + cd[:, None] * normal * meio[d] + c0[:, None] * normal * meio).sum(1)

        corda = p[d] - p[a]
        g = 0.5 * (corda[:, 0] * fora[:, 1] - corda[:, 1] * fora[:, 0])
        B[n] = 30.0 * g / np.sqrt(n)
        r = np.append(b, 30.0 / np.sqrt(n) * (alvo - _area(p) + np.dot(g, t)))
        t = _na_caixa(B.T @ B + 1e-6 * np.eye(n), B.T @ r, t, FOLGA_PX)
    p = meio + t[:, None] * fora
    fechado = np.vstack((p, p[:1]))
    s = np.append(0.0, np.cumsum(np.hypot(*np.diff(fechado, axis=0).T)))
    curva = CubicSpline(s, fechado, bc_type="periodic")
    q = curva(np.linspace(0.0, s[-1], max(12, int(np.ceil(s[-1] / PASSO_PX))), endpoint=False))
    return [q[:, ::-1], p[:, ::-1]]


ALISAR_PX = 1.0
# GUARDA: ímpar, para que nenhum nó da malha caia na divisa de dois pixels.
MALHA = 5
AO_LONGO_MM = 3.0
# GUARDA: o borrão ainda afina a faixa estreita. Com menos que isto, o contorno do nervo no canal sai abaixo de 2 mm.
TUBO_MIN_MM = 2.4


def _ao_longo(t, y, peso):
    """`y` alisado ao longo de `t` por uma reta ajustada em volta de cada ponto, que não puxa as pontas para dentro."""
    d = t - t[:, None]
    g = peso * np.exp(-.5 * (d / AO_LONGO_MM) ** 2)
    s0, s1, s2 = g.sum(1), (g * d).sum(1), (g * d * d).sum(1)
    return (s2 * (g @ y) - s1 * ((g * d) @ y)) / (s0 * s2 - s1 ** 2)


def _tubo(m, junto, mm):
    """O pedaço `m` de um nervo, na malha fina, como faixa: o centro e a largura mudam devagar ao longo do eixo dele.

    O degrau que a rede deixa no nervo inclinado dura de três a cinco pixels, e o borrão de um pixel não o apaga. A área só
    cresce onde o nervo tinha menos de 2 mm, a borda avança no máximo um pixel, e o pedaço sem duas larguras de comprimento
    não tem eixo e volta como veio.
    GUARDA: em `junto`, perto de outra estrutura, nada muda, porque é ali que o nervo se liga. O pedaço dobrado ou com ramo
    também volta como veio: numa faixa só, uma parte dele sumiria.
    """
    import cv2
    passo = .25
    p = np.argwhere(m) * mm
    meio = p.mean(0)
    eixo = np.linalg.eigh(np.cov((p - meio).T))[1][:, 1]
    base = np.stack((eixo, (-eixo[1], eixo[0])), 1)
    u, v = ((p - meio) @ base).T
    k = ((u - u.min()) / passo).astype(int)
    quantos = np.bincount(k)
    t, largura = u.min() + (np.arange(len(quantos)) + .5) * passo, quantos * mm.prod() / passo
    vale = (quantos > 0) & (np.bincount(k, junto[m]) == 0)
    area = largura[vale].sum() * passo
    if (vale.sum() * passo) ** 2 <= 2 * area:
        return m
    centro = _ao_longo(t, np.bincount(k, v) / np.maximum(quantos, 1), vale * largura)
    largura = _ao_longo(t, largura, vale)
    largura = np.maximum(largura * area / (largura[vale].sum() * passo), TUBO_MIN_MM)
    perto = np.argwhere(cv2.dilate(m.astype(np.uint8), np.ones((2 * MALHA + 1,) * 2, np.uint8)))
    a, b = ((perto * mm - meio) @ base).T
    dentro = (a >= u.min()) & (a <= u.max()) & (np.abs(b - np.interp(a, t, centro)) <= np.interp(a, t, largura) / 2)
    faixa = np.zeros_like(m)
    faixa[tuple(perto[dentro].T)] = True
    faixa = np.where(junto, m, faixa)
    longe = m & (cv2.dilate(faixa.astype(np.uint8), np.ones((3 * MALHA,) * 2, np.uint8)) == 0)
    return m if longe.any() else faixa


def tracar(corte, espaco, tubos=()):
    """Contorno das estruturas de poucos pixels de um corte, todas num desenho só.

    `corte` traz o número de cada estrutura (0 é fora); `espaco`, o pixel em mm; `tubos`, os números dos nervos e tratos. A
    borda de fora é uma linha só para o que se toca, tirada de um borrão de um pixel; a divisa de duas vizinhas também é uma
    só, usada pelas duas. Nenhuma ponta recua sozinha, não abre vão nem sobrepõe, e cada pedaço fica com a área que tinha em
    pixels, salvo o tubo fino demais, que engrossa. Devolve {número: [(pontos (x, y) em índice contínuo, área com sinal)]}.
    """
    import cv2
    from scipy import ndimage as ndi
    from radai_pelve_contorno import _bordas, _enxugar, _limpar, _trechos
    n, todos, mm = MALHA, np.ones((3, 3), bool), np.array(espaco, float) / MALHA
    corte, aneis = np.asarray(corte), {}
    perto = ndi.label(ndi.binary_dilation(corte > 0, todos, iterations=4))[0]
    for i, janela in enumerate(ndi.find_objects(perto), 1):
        m = np.where(perto[janela] == i, corte[janela], 0)
        pecas, quantas = ndi.label(m > 0, todos)
        fases, dono, peca = np.zeros(m.shape, np.intp), [0], [0]
        for c in np.unique(m[m > 0]):
            partes, k = ndi.label(m == c, todos)
            fases[partes > 0] = partes[partes > 0] + len(dono) - 1
            dono += [int(c)] * k
            peca += [int(pecas[partes == j][0]) for j in range(1, k + 1)]
        dono, peca = np.array(dono), np.array(peca)
        nos = np.ix_(*(np.rint(np.arange((k - 1) * n + 1) / n).astype(int) for k in m.shape))
        fino = fases[nos]
        for f in np.flatnonzero(np.isin(dono, tubos)):
            faixa = _tubo(fino == f, ndi.binary_dilation((m > 0) & (m != dono[f]), todos, iterations=2)[nos], mm)
            fino = np.where((fino == 0) | (fino == f), np.where(faixa, f, 0), fino)
        area = np.bincount(fino.ravel(), minlength=len(dono))
        for alisar in (ALISAR_PX, .7 * ALISAR_PX, .5 * ALISAR_PX):
            def borrao(sim):
                # GUARDA: a borda não anda mais que um pixel. Sem o limite, o acerto de área de uma lasca aparece longe dela.
                v = cv2.GaussianBlur(sim.astype(np.float32), (0, 0), alisar * n, borderType=cv2.BORDER_REPLICATE)
                v[cv2.dilate(sim.astype(np.uint8), np.ones((2 * n + 1,) * 2, np.uint8)) == 0] = -9
                return v
            nivel = np.stack([np.zeros(fino.shape, np.float32)] + [borrao(peca[fino] == k) for k in range(1, quantas + 1)])
            for k in range(1, quantas + 1):
                a = int(area[peca == k].sum())
                nivel[k] -= np.partition(nivel[k], -a, None)[-a]
            qual = nivel.argmax(0)
            campo = np.stack([np.full(qual.shape, -99, np.float32)] + [borrao(fino == f) for f in range(1, len(dono))])
            for f in range(1, len(dono)):
                campo[f][qual != peca[f]] = -99

            juntas = [f for f in range(1, len(dono)) if (peca == peca[f]).sum() > 1]
            for _ in range(6 if juntas else 0):
                for f in juntas:
                    onde = qual == peca[f]
                    folga = campo[f][onde] - np.delete(campo, f, 0)[:, onde].max(0)
                    campo[f][onde] -= np.partition(folga, -area[f])[-area[f]]
            mapa = np.where(qual > 0, campo.argmax(0), 0).astype(np.uint8)
            segundo, primeiro = np.partition(campo, -2, 0)[-2:]
            _limpar(mapa, np.minimum(np.abs(nivel[1:].max(0)), np.where(qual > 0, primeiro - segundo, 99)), (n, n))
            if all(ndi.label(mapa == f)[1] == 1 for f in range(1, len(dono))):
                break
        bordas = _bordas(mapa, -nivel[peca], -campo)
        canto = np.array([janela[1].start, janela[0].start])
        for c in np.unique(dono[1:]):
            desta = list(_trechos(dono[mapa] == c, bordas))
            fila = iter(_enxugar([t for a in desta for t in a], mm) if desta else ())
            for a in desta:
                p = np.concatenate([next(fila)[:-1] for _ in a])[:, ::-1] / n + canto
                q = np.roll(p, -1, 0)
                aneis.setdefault(int(c), []).append((p, .5 * float(np.dot(p[:, 0], q[:, 1]) - np.dot(q[:, 0], p[:, 1]))))
    return aneis
