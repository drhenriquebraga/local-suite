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
