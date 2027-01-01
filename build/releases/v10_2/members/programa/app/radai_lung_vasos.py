"""Vasos do pulmão em volta dos nódulos: recorte de 10 cm, vasos finos e distância entre o vaso e o nódulo.

Nenhum peso treinado aqui. Parte das artérias e veias que a rede entregou. No pulmão aerado o vaso é um tubo claro sobre
fundo escuro: a medida de tubo em várias espessuras acha os ramos que a rede perdeu, o esqueleto dá a linha central, e o
vaso é redesenhado com calibre contínuo ao longo dela. O nódulo sai da imagem antes da medida e nenhum vaso entra nele.

Convenção dos volumes: [z, y, x] com z crescendo para a cabeça. Toda distância em mm. Saída: rascunho para revisão médica.
"""
import math
import os
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra, minimum_spanning_tree
from scipy.spatial import cKDTree
from skimage import draw
from skimage.graph import MCP_Geometric
from skimage.measure import approximate_polygon, find_contours
from skimage.morphology import skeletonize

import radai_geom
import radai_vasos

LADO_MM = 100.0
FOLGA_MM = 10.0
CONTEXTO_MM = (22.0, 34.0, 34.0)
GRUPO_MAX_ML = 4500.0
PASSO, PASSO_MAX = 0.75, 1.0
VOXELS_MAX = 9_000_000
ESCALAS = (0.8, 1.1, 1.6, 2.3, 3.2)
VIZ = np.ones((3, 3, 3), bool)



TUBO_ALTO, TUBO_BAIXO = 62.0, 34.0
AERADO_MIN = 0.12
RAIO_MIN, RAIO_FINO = 0.55, 3.6
RAIO_GROSSO = 2.6
JUNTO_MM, CORPO_MM = 2.5, 6.0
RAMO_MIN_MM = 6.0
SOLTO_MIN_MM, VAO_MAX_MM = 9.0, 7.0
CHEGA_MM = 8.0
PERTO_MM = 30.0
RAIO_LONGE = 0.85
CONTATO_MM = 0.5
SOLTO_DO_CORTE_MM = 3.0
CORTE_VIZINHO_MM = 10.0
PAREDE_MM = 3.2
JUNTO_DO_CORACAO_MM = 12.0
AVISO_DA_PAREDE = "A camada fina colada no coração sai como parede dele: conferir vaso que corra junto dele."
FINO_MM = 0.35
AREA_MIN_MM2 = 0.3
FURO_MIN_MM2 = 4.0
ARTERIA, VEIA = 1, 2
TAREFA = "lung_vessels"


def observacao(chave):
    """Texto da ROI no RTSTRUCT."""
    nome = {"lung_arteries": "Artérias", "lung_veins": "Veias", "lung_airways": "Vias aéreas"}.get(chave, "Parede das vias aéreas")
    finos = "Vasos finos completados por análise da TC. " if chave in ("lung_arteries", "lung_veins") else ""
    return "%s do pulmão em volta do nódulo, num cubo de %d cm centrado nele. %sFora do cubo não há contorno.%s" % (
        nome, LADO_MM / 10, finos, " " + AVISO_DA_PAREDE if finos else "")


def nodulos_da_mascara(mascara):
    """Cada nódulo separado: [(centro [z, y, x], fatias da caixa, máscara dentro dela)]."""
    if not mascara.any():
        return []
    s = ndi.find_objects(mascara.astype(np.uint8))[0]
    lab, n = ndi.label(mascara[s], VIZ)
    saida = []
    for i, o in enumerate(ndi.find_objects(lab), 1):
        m = lab[o] == i
        canto = np.array([a.start + b.start for a, b in zip(s, o)])
        saida.append((np.argwhere(m).mean(0) + canto,
                      tuple(slice(int(c), int(c) + k) for c, k in zip(canto, m.shape)), m))
    return saida


def cubo(centro, forma, sp, lado_mm=LADO_MM, folga_mm=(0.0, 0.0, 0.0)):
    """Caixa [z, y, x] centrada no voxel do centro, cortada nos limites da TC."""
    b = []
    for i, n, x, f in zip(centro, forma, sp, folga_mm):
        r = (lado_mm / 2 + f) / x
        b.append((max(0, int(math.floor(i - r + .5))), min(int(n), int(math.ceil(i + r + .5)))))
    return tuple(b)


def _volume(b):
    return math.prod(hi - lo for lo, hi in b)


def _uniao(a, b):
    return tuple((min(p, r), max(q, s)) for (p, q), (r, s) in zip(a, b))


def agrupar(caixas, custo, teto=None):
    """Junta, duas a duas, as caixas cuja união não custa mais do que as duas separadas. Devolve [(união, índices)]."""
    grupos = [(tuple(c), [i]) for i, c in enumerate(caixas)]
    while len(grupos) > 1:
        melhor = None
        for i in range(len(grupos)):
            for j in range(i + 1, len(grupos)):
                u = _uniao(grupos[i][0], grupos[j][0])
                ganho = custo(grupos[i][0]) + custo(grupos[j][0]) - custo(u)
                if ganho >= 0 and (teto is None or _volume(u) <= teto) and (melhor is None or ganho > melhor[0]):
                    melhor = (ganho, i, j, u)
        if melhor is None:
            break
        _, i, j, u = melhor
        junto = (u, sorted(grupos[i][1] + grupos[j][1]))
        grupos = [g for k, g in enumerate(grupos) if k not in (i, j)] + [junto]
    return grupos


def recorte(forma, caixas):
    """Máscara da união dos cubos."""
    m = np.zeros(forma, bool)
    for b in caixas:
        m[tuple(slice(max(0, lo), max(0, hi)) for lo, hi in b)] = True
    return m


def _autovalor_do_meio(d):
    """Segundo autovalor da matriz simétrica 3 x 3, voxel a voxel: perto de zero em placa, bem negativo em tubo claro."""
    zz, zy, zx, yy, yx, xx = d
    q = (zz + yy + xx) / 3
    a, b, c = zz - q, yy - q, xx - q
    p = np.sqrt((a * a + b * b + c * c + 2 * (zy * zy + zx * zx + yx * yx)) / 6) + 1e-6
    r = (a * b * c + 2 * zy * zx * yx - a * yx * yx - b * zx * zx - c * zy * zy) / (2 * p ** 3)
    f = np.arccos(np.clip(r, -1, 1)) / 3
    return 3 * q - (q + 2 * p * np.cos(f)) - (q + 2 * p * np.cos(f + 2 * np.pi / 3))


def _pesos(n, novo, cubica):
    """Matriz que leva n amostras a `novo` amostras, com o campo dos voxels alinhado."""
    x = (np.arange(novo) + .5) * n / novo - .5
    i = np.floor(x).astype(int)
    f = x - i
    if cubica:
        w = np.stack([-.5 * f + f ** 2 - .5 * f ** 3, 1 - 2.5 * f ** 2 + 1.5 * f ** 3,
                      .5 * f + 2 * f ** 2 - 1.5 * f ** 3, -.5 * f ** 2 + .5 * f ** 3], 1)
        k = i[:, None] + np.arange(-1, 3)
    else:
        w, k = np.stack([1 - f, f], 1), i[:, None] + np.arange(2)
    m = np.zeros((novo, n), np.float32)
    np.add.at(m, (np.arange(novo)[:, None], np.clip(k, 0, n - 1)), w)
    return m


def reamostrar(a, forma, cubica=False):
    a = np.asarray(a, np.float32)
    if tuple(a.shape) == tuple(forma):
        return a
    z, y, x = (_pesos(n, m, cubica and m > 1.2 * n) for n, m in zip(a.shape, forma))
    a = (z @ a.reshape(a.shape[0], -1)).reshape((forma[0],) + a.shape[1:])
    return np.matmul(np.matmul(y, a), x.T)


def _tubo_na_escala(h, s, onde):
    """Contraste de tubo na escala `s`, em voxels, nos pontos de `onde`; no resto, zero."""
    linhas = onde.any(2)
    pontos = onde[linhas]
    g = [ndi.gaussian_filter1d(h, s, axis=0, order=o, truncate=3.0) for o in range(3)]
    d = []
    for oz, oy, ox in ((2, 0, 0), (1, 1, 0), (1, 0, 1), (0, 2, 0), (0, 1, 1), (0, 0, 2)):
        a = ndi.gaussian_filter1d(g[oz], s, axis=1, order=oy, truncate=3.0)[linhas]
        d.append((ndi.gaussian_filter1d(a, s, axis=1, order=ox, truncate=3.0) * (s * s))[pontos])
    t = np.zeros(h.shape, np.float32)
    t[onde] = np.maximum(0, -_autovalor_do_meio(d))
    return t


def tubos(h, passo, escalas=ESCALAS, quer=None):
    """Maior contraste de tubo entre as espessuras e a escala, em mm, em que ele aparece. Só vale nos pontos de `quer`."""
    t, onde = np.zeros_like(h), np.full(h.shape, escalas[0], np.float32)
    quer = np.ones(h.shape, bool) if quer is None else quer

    meia = reamostrar(ndi.gaussian_filter(h, 0.6), tuple(max(4, (n + 1) // 2) for n in h.shape))
    # GUARDA: a volta à grade fina interpola entre vizinhos; sem a folga, a borda de `quer` receberia zeros
    quer_meia = ndi.binary_dilation(reamostrar(quer, meia.shape) > 0, np.ones((3, 3, 3)), iterations=2)

    def uma(e):
        s = e / passo
        if s < 2.0:
            return _tubo_na_escala(h, s, quer)
        return reamostrar(_tubo_na_escala(meia, math.sqrt(max((s / 2) ** 2 - 0.09, 0.5)), quer_meia), h.shape)

    with ThreadPoolExecutor(max(1, min(3, (os.cpu_count() or 2) // 2))) as fila:
        for e, r in zip(escalas, fila.map(uma, escalas)):
            k = r > t
            t[k], onde[k] = r[k], e
    return t, onde


class _Fina:
    """Grade de passo igual nos três eixos em que tudo é medido, e a volta para a grade da TC."""

    def __init__(self, forma, sp):
        self.forma0, self.sp0 = tuple(forma), np.array(sp, float)
        lado = self.sp0 * np.array(forma)
        p = max(PASSO, min(PASSO_MAX, (float(np.prod(lado)) / VOXELS_MAX) ** (1 / 3)))
        self.forma = tuple(int(max(4, round(v / p))) for v in lado)
        self.sp = lado / np.array(self.forma)
        self.passo = float(self.sp.mean())

    def imagem(self, a):
        return reamostrar(a, self.forma, cubica=True)

    def mascara(self, m, folga_mm=0.0):
        """Máscara da TC na grade fina, com a borda no meio do voxel; `folga_mm` dilata."""
        if not m.any():
            return np.zeros(self.forma, bool)
        return reamostrar(np.clip(radai_vasos.assinada(m, self.sp0), -9, 9), self.forma) < folga_mm

    def mm(self, indices):
        """Posição em mm, com a origem no centro do primeiro voxel da TC."""
        return (np.asarray(indices, float) + .5) * self.sp - .5 * self.sp0


def bola(r):
    n = int(math.ceil(r))
    g = np.indices((2 * n + 1,) * 3) - n
    return (g ** 2).sum(0) <= r * r + 1e-6


def _corpo(h, nod, vaso, dentro, passo):
    """O nódulo inteiro: o contorno mais a densidade que continua dele e que não é ramo fino nem vaso da rede."""
    saida = nod.copy()
    if not nod.any():
        return saida
    s = radai_vasos.caixa(nod, (passo,) * 3, CORPO_MM + 3.0)
    n, v = nod[s], vaso[s]
    perto = ndi.distance_transform_edt(~n, sampling=passo) <= CORPO_MM
    grosso = ndi.binary_opening(((h[s] > -500) & perto & dentro[s] & ~v) | n, bola(1.6 / passo)) | n
    lab, _ = ndi.label(grosso, VIZ)
    fica = np.unique(lab[n])
    saida[s] = np.isin(lab, fica[fica > 0]) & ~(v & ~n)
    return saida


def _fundo(h, com_ar, passo, sigma_mm=8.0):
    """Densidade do pulmão aerado em volta de cada ponto e a fração de pulmão aerado ali."""
    forma = tuple(max(4, n // 4) for n in h.shape)
    a = ndi.uniform_filter(com_ar.astype(np.float32), 4)
    b = ndi.uniform_filter(np.where(com_ar, h, 0).astype(np.float32), 4)
    s = max(1.0, sigma_mm / passo / 4)
    a, b = (ndi.gaussian_filter(reamostrar(v, forma), s) for v in (a, b))
    media = float(h[com_ar].mean()) if com_ar.any() else -860.0
    return reamostrar(np.where(a > 1e-3, b / np.maximum(a, 1e-3), media), h.shape), reamostrar(a, h.shape)


def _religar(mascara, semente, t, livre, passo):
    """Liga ao resto o pedaço comprido que ficou solto, pelo caminho onde a TC quase mostra o vaso."""
    lab, n = ndi.label(mascara, VIZ)
    if not n:
        return mascara
    preso = np.zeros(n + 1, bool)
    preso[np.unique(lab[semente & mascara])] = True
    preso[0] = False
    obj = ndi.find_objects(lab)
    soltos = [i for i in range(1, n + 1)
              if not preso[i] and max(s.stop - s.start for s in obj[i - 1]) * passo >= SOLTO_MIN_MM]
    tronco = preso[lab]
    if not soltos or not tronco.any():
        return tronco
    alvo = np.zeros(n + 1, bool)
    alvo[soltos] = True
    alvo = alvo[lab]
    custo = np.where(livre, 1.0 / (0.08 + np.minimum(t / TUBO_ALTO, 1.0)), -1.0)
    custo[tronco] = 0.01
    custo[alvo & livre] = 0.05
    borda = tronco & ~ndi.binary_erosion(tronco)
    mcp = MCP_Geometric(custo, sampling=(passo,) * 3)
    ac, _ = mcp.find_costs(np.argwhere(borda), max_cumulative_cost=3.0 * VAO_MAX_MM + 4.0)
    for i in soltos:
        s = obj[i - 1]
        v = np.where(lab[s] == i, ac[s], np.inf)
        k = np.unravel_index(int(np.argmin(v)), v.shape)
        if not np.isfinite(v[k]):
            continue
        cam = np.array(mcp.traceback(tuple(int(a + b.start) for a, b in zip(k, s))))
        fora = ~(tronco | alvo)[tuple(cam.T)]
        vao = fora.sum() * passo
        if vao > VAO_MAX_MM or (vao > 2 and float(t[tuple(cam[fora].T)].mean()) < 0.45 * TUBO_BAIXO):
            continue
        # GUARDA: o caminho pode passar por outro pedaço solto; ele entra junto, senão a ligação ficaria no ar
        for j in {i} | set(int(x) for x in np.unique(lab[tuple(cam.T)]) if x):
            o = obj[j - 1]
            tronco[o] |= lab[o] == j
        tronco[tuple(cam.T)] = True
    return tronco


def _trechos(esq, t):
    """Segmentos do esqueleto entre pontas e bifurcações. Devolve os pontos e, por segmento, os índices em ordem."""
    pts = np.argwhere(esq)
    n = len(pts)
    if n < 2:
        return pts, [], coo_matrix((n, n)).tocsr()
    pares = cKDTree(pts).query_pairs(1.75, output_type="ndarray")
    d = np.linalg.norm(pts[pares[:, 0]] - pts[pares[:, 1]], axis=1)
    f = t[tuple(pts.T)]
    # GUARDA: onde dois vasos se encostam o esqueleto fecha um laço; a árvore corta o laço no ponto de menor contraste
    peso = d / (0.1 + np.minimum(f[pares[:, 0]], f[pares[:, 1]]) / TUBO_ALTO)
    arv = minimum_spanning_tree(coo_matrix((peso, (pares[:, 0], pares[:, 1])), (n, n))).tocoo()
    viz = [[] for _ in range(n)]
    for a, b in zip(arv.row, arv.col):
        viz[a].append(int(b))
        viz[b].append(int(a))
    grau = np.array([len(v) for v in viz])
    segs, visto = [], set()
    for a in np.flatnonzero((grau != 2) & (grau > 0)):
        for b in viz[a]:
            if (int(a), b) in visto:
                continue
            c = [int(a), b]
            while grau[c[-1]] == 2:
                p, q = viz[c[-1]]
                c.append(q if p == c[-2] else p)
            visto.add((c[0], c[1]))
            visto.add((c[-1], c[-2]))
            segs.append(np.array(c))
    comp = np.linalg.norm(pts[arv.row] - pts[arv.col], axis=1)
    g = coo_matrix((np.r_[comp, comp], (np.r_[arv.row, arv.col], np.r_[arv.col, arv.row])), (n, n)).tocsr()
    return pts, segs, g


def _podar(pts, segs, passo, raio, d_nod, visto):
    """Tira os espinhos: ramo de ponta solta mais curto que o mínimo ou que o próprio calibre do vaso de onde sai.

    `d_nod` é a distância de cada ponto ao nódulo, em mm, e `visto` marca os pontos que a rede já entregava como vaso.
    """
    while True:
        grau = {}
        for s in segs:
            for k in (s[0], s[-1]):
                grau[k] = grau.get(k, 0) + 1
        fica, saiu = [], False
        for s in segs:
            passos = np.linalg.norm(np.diff(pts[s], axis=0), axis=1) * passo
            # GUARDA: só conta o que se afasta do nódulo; o que corre encostado nele é a borda da lesão, e não um vaso
            comp = float(passos[(d_nod[s[1:]] > JUNTO_MM) | (d_nod[s[:-1]] > JUNTO_MM)].sum())
            pontas = [k for k in (s[0], s[-1]) if grau[k] == 1]
            if pontas:
                base = s[-1] if grau[s[0]] == 1 else s[0]
                minimo = max(RAMO_MIN_MM, 1.5 * raio[base] + 2.0)

                chega = d_nod[base] > JUNTO_MM and any(d_nod[k] <= JUNTO_MM for k in pontas)
                if chega or visto[s].mean() >= .5:
                    minimo = raio[base] + 1.5
                if len(pontas) == 2:
                    minimo = SOLTO_MIN_MM
                if comp < minimo:
                    saiu = True
                    continue
            fica.append(s)
        if not saiu:
            return fica
        segs = _emendar(fica)


def _emendar(segs):
    """Depois da poda, junta os dois segmentos que sobraram numa antiga bifurcação."""
    segs = [np.asarray(s) for s in segs]
    while True:
        em = {}
        for i, s in enumerate(segs):
            for k in (int(s[0]), int(s[-1])):
                em.setdefault(k, []).append(i)
        par = next(((k, v) for k, v in em.items() if len(v) == 2 and v[0] != v[1]), None)
        if par is None:
            return segs
        k, (i, j) = par
        a = segs[i] if segs[i][-1] == k else segs[i][::-1]
        b = segs[j] if segs[j][0] == k else segs[j][::-1]
        segs = [s for x, s in enumerate(segs) if x not in (i, j)] + [np.r_[a, b[1:]]]


def _suave(v, peso, s, sigma_mm):
    """Média ao longo do segmento, com o peso de cada ponto e a distância medida em mm."""
    k = np.exp(-.5 * ((s[:, None] - s[None]) / sigma_mm) ** 2) * peso[None]
    return (k @ v) / np.maximum(k.sum(1), 1e-9)


def _chegar(ponta, m, nod, passo):
    """Caminho, em índices da grade fina, da ponta do vaso até o nódulo, quando a TC mostra o trecho que falta."""
    n = int(math.ceil((CHEGA_MM + 2) / passo))
    s = tuple(slice(max(0, int(i) - n), int(i) + n + 1) for i in ponta)
    alvo = nod[s]
    if not alvo.any():
        return None
    ini = tuple(int(i) - x.start for i, x in zip(ponta, s))
    acima = m["h"][s] - m["fundo"][s]
    viz = tuple(slice(max(0, i - 1), i + 2) for i in ini)

    c = np.clip(acima / max(120.0, float(acima[viz].max())), 0, 1)
    mcp = MCP_Geometric(1.0 / (.06 + c), sampling=(passo,) * 3)
    ac, _ = mcp.find_costs([ini])
    v = np.where(alvo, ac, np.inf)
    k = np.unravel_index(int(np.argmin(v)), v.shape)
    if not np.isfinite(v[k]):
        return None
    cam = np.array(mcp.traceback(k))
    comp = float(np.linalg.norm(np.diff(cam, axis=0), axis=1).sum()) * passo
    reta = float(np.linalg.norm(cam[-1] - cam[0])) * passo
    # GUARDA: dentro do corpo do nódulo tudo é claro; quem prova a chegada é o trecho entre a ponta e ele
    brilho = c[tuple(cam[1:].T)][~m["corpo"][s][tuple(cam[1:].T)]]
    if comp > CHEGA_MM or comp > 1.45 * reta + 1 or (len(brilho) and (brilho.mean() < .6 or brilho.min() < .42)):
        return None
    return cam + [x.start for x in s]


def _calibre(m, pts, quais, alcance_mm=6.5):
    """Volume e votos de artéria e de veia em volta de cada ponto da linha central.

    A parede fica na meia altura entre o centro do vaso e o pulmão em volta, até o dobro do raio que a medida de tubo indica.
    """
    g, h, fundo = m["g"], m["h"], m["fundo"]
    p, sel = g.passo, tuple(pts[quais].T)
    if "claro" not in m:

        perto = np.zeros(h.shape, np.uint8)
        perto[tuple(pts.T)] = 1
        for eixo in range(3):
            perto = ndi.maximum_filter1d(perto, 2 * int(math.ceil(alcance_mm / p)) + 1, axis=eixo)
        m["claro"] = np.argwhere((perto > 0) & m["mascara"] & (h - fundo >= 30))
        m["denso"] = ndi.maximum_filter(ndi.gaussian_filter(h, 0.5), 3)
    d, i = cKDTree(pts[quais] * p).query(m["claro"] * p, distance_upper_bound=alcance_mm)
    k = np.isfinite(d)
    v, d, i = tuple(m["claro"][k].T), d[k], i[k]
    # GUARDA: o tubo de raio r responde mais na escala r / raiz(2); sem o limite, o ruído longe da linha soma como calibre
    limite = np.minimum(1.9 * math.sqrt(2) * m["escala"][sel] + .4, alcance_mm)
    k = (h[v] >= .5 * (m["denso"][sel][i] + fundo[v])) & (d <= limite[i])
    saida = []
    for peso in (None, m["A"][v][k], m["V"][v][k]):
        x = np.zeros(len(pts))
        x[quais] = np.bincount(i[k], weights=peso, minlength=len(quais))
        saida.append(x)
    return saida


def _comprimentos(pts, segs, p):
    """Quanto de linha central cabe a cada ponto, somando os segmentos que passam por ele."""
    x = np.zeros(len(pts))
    for s in segs:
        d = np.linalg.norm(np.diff(pts[s], axis=0), axis=1) * p / 2
        np.add.at(x, s[:-1], d)
        np.add.at(x, s[1:], d)
    return x


def medir(hu, sp, arterias, veias, vias, nodulo, pulmao):
    """Primeira etapa: a medida de tubo e os ramos contínuos na grade fina."""
    g = _Fina(hu.shape, sp)
    p = g.passo
    h = np.clip(g.imagem(np.clip(hu, -1000, 200)), -1000, 200)
    A, V, N, B = (g.mascara(m) for m in (arterias, veias, nodulo, vias))

    n = [int(math.ceil(9 / x)) + 1 for x in sp]
    larga = ndi.distance_transform_edt(~np.pad(pulmao, [(k, k) for k in n]), sampling=sp) <= 9.0
    miolo = tuple(slice(k, k + m) for k, m in zip(n, hu.shape))
    fechado0 = (ndi.distance_transform_edt(larga, sampling=sp)[miolo] > 9.0) | pulmao
    fechado = g.mascara(fechado0)
    corpo = _corpo(h, N, A | V, fechado, p)
    com_ar = (h < -700) & (h > -960) & g.mascara(pulmao) & ~B
    fundo, aerado = _fundo(h, com_ar, p)
    # GUARDA: sem tirar o nódulo da imagem, a borda dele responde como uma casca de vasos
    borda = ndi.binary_dilation(corpo, iterations=max(1, int(round(.75 / p))))
    fora = ~fechado | B | corpo
    t, escala = tubos(np.where(borda, fundo, h), p, quer=~fora)
    rede = (A | V) & ~corpo
    livre = ~fora & ~g.mascara(~fechado0 & (hu > -500), 1.5) & (aerado >= AERADO_MIN)
    acima = h - fundo
    semente = rede & livre & (acima >= 90)
    lab, k = ndi.label((livre & (t >= TUBO_BAIXO) & (acima >= 60)) | semente, VIZ)
    forte = np.zeros(k + 1, bool)
    forte[np.unique(lab[semente])] = True
    forte[np.unique(lab[(lab > 0) & (t >= TUBO_ALTO)])] = True
    forte[0] = False
    ramos = _religar(forte[lab], semente, t, ~fora & (aerado >= AERADO_MIN / 2), p)
    return dict(g=g, h=h, A=A, V=V, corpo=corpo, fundo=fundo, t=t, escala=escala, ramos=ramos, mascara=~corpo & ~(B & ~rede))


def refinar(hu, sp, arterias, veias, vias, nodulo, pulmao, medida=None, coracao=None):
    """Redesenha as artérias e veias do recorte.

    Devolve as máscaras na grade da TC, o resumo, o eixo (z, y, x em mm, raio, tipo) e os vasos grossos, que ficam com a
    forma da rede.
    """
    info = dict(passo_mm=None, trechos=0, comprimento_mm=0.0, novos_mm=0.0, chegam=0)
    arterias, veias, nodulo, vias, pulmao = (np.asarray(m, bool) for m in (arterias, veias, nodulo, vias, pulmao))
    vazio = (arterias & ~nodulo, veias & ~nodulo & ~arterias)
    if not (arterias.any() or veias.any()) or not pulmao.any():
        return dict(masks=vazio, info=info, eixo=np.zeros((0, 5)), grossos=vazio)
    m = medida or medir(hu, sp, arterias, veias, vias, nodulo, pulmao)
    g, h, fundo, t = m["g"], m["h"], m["fundo"], m["t"]
    p = g.passo
    info["passo_mm"] = round(p, 2)

    esq = skeletonize(m["ramos"]) > 0
    pts, segs, grafo = _trechos(esq, t)
    if not segs:
        return dict(masks=vazio, info=info, eixo=np.zeros((0, 5)), grossos=vazio)
    d_nod = radai_vasos.distancia(nodulo, sp)
    d_pts = d_nod[tuple(np.clip(np.round(g.mm(pts) / g.sp0).astype(int), 0, np.array(hu.shape) - 1).T)]
    corpo = reamostrar(m["corpo"], hu.shape) > .5
    d_corpo = np.minimum(radai_vasos.distancia(corpo, sp), d_nod)[
        tuple(np.clip(np.round(g.mm(pts) / g.sp0).astype(int), 0, np.array(hu.shape) - 1).T)]
    vol, va, vv = _calibre(m, pts, np.arange(len(pts)))
    passo_no = _comprimentos(pts, segs, p)
    bruto = np.sqrt(np.maximum(vol, 0) * p ** 3 / np.maximum(passo_no, .5 * p) / np.pi)
    segs = _podar(pts, segs, p, bruto, d_corpo, (va + vv) >= .5 * np.maximum(vol, 1e-6))
    if not segs:
        return dict(masks=vazio, info=info, eixo=np.zeros((0, 5)), grossos=vazio)
    # GUARDA: o espinho podado levava parte do volume do vaso; o calibre só fecha com as linhas que ficaram
    vol, va, vv = _calibre(m, pts, np.unique(np.concatenate(segs)))
    passo_no = _comprimentos(pts, segs, p)
    vol = vol * p ** 3
    bruto = np.sqrt(vol / np.maximum(passo_no, .5 * p) / np.pi)
    linhas = []
    for s in segs:
        mm = pts[s] * p
        c = radai_vasos.comprimento(mm)
        peso = np.ones(len(s))

        livre_mm = min(1.3 * float(np.median(bruto[s])) + .5, c[-1] / 4)
        peso[(c < livre_mm) | (c > c[-1] - livre_mm)] = .05

        peso[d_corpo[s] <= bruto[s] + 1.0] *= .05
        area = _suave(vol[s], peso, c, 3.0) / np.maximum(_suave(passo_no[s], peso, c, 3.0), 1e-3)
        linhas.append(dict(no=s, c=c, r=np.sqrt(area / np.pi), a=va[s], v=vv[s]))
    _rotular(linhas, grafo, len(pts))
    segs_grau = np.bincount(np.array([k for s in segs for k in (s[0], s[-1])], int), minlength=len(pts))
    nod_fino = g.mascara(nodulo)
    eixo = []
    for e in linhas:
        s, r = e["no"], e["r"]
        mm = g.mm(pts[s])
        apoio = (va[s] + vv[s]).sum() * p ** 3 / max(vol[s].sum(), 1e-6)
        novo = apoio < .25
        if novo and float(d_pts[s].min()) > PERTO_MM and float(np.median(r)) < RAIO_LONGE:
            continue
        # GUARDA: vaso grosso a rede não perde; tubo grosso sem apoio dela é lesão, atelectasia ou cicatriz
        if float(np.median(r)) >= RAIO_GROSSO and apoio < .5:
            continue
        lisa = radai_vasos.alisar(mm, 1.5) if e["c"][-1] >= 2.0 else mm
        cs = radai_vasos.comprimento(lisa)
        q = np.linspace(0, cs[-1], max(2, int(cs[-1] / (.5 * p)) + 1))
        linha = np.stack([np.interp(q, cs, lisa[:, k]) for k in range(3)], 1)
        frac = q / max(cs[-1], 1e-6) * e["c"][-1]
        raio = np.maximum(np.interp(frac, e["c"], r), RAIO_MIN)
        qual = e["tipo"][np.clip(np.searchsorted(e["c"], frac), 0, len(s) - 1)]
        eixo.append(np.c_[linha, raio, qual])
        info["comprimento_mm"] += float(cs[-1])
        info["novos_mm"] += float(cs[-1]) if novo else 0.0
        info["trechos"] += 1
        # GUARDA: a medida de tubo perde o último trecho, ao lado do nódulo; é ele que diz se o vaso encosta na lesão
        for k, j in ((0, 0), (-1, -1)):
            if (segs_grau[int(s[k])] == 1 and 0.5 < d_pts[s[k]] - r[k] and d_corpo[s[k]] <= CHEGA_MM):
                cam = _chegar(pts[s[k]], m, nod_fino, p)
                if cam is not None:
                    c_mm = radai_vasos.alisar(g.mm(cam), 1.0)
                    eixo.append(np.c_[c_mm, np.full(len(c_mm), max(float(r[k]), RAIO_MIN)), np.full(len(c_mm), qual[j])])
                    info["chegam"] += 1
    if not eixo:
        return dict(masks=vazio, info=info, eixo=np.zeros((0, 5)), grossos=vazio)
    info.update(comprimento_mm=round(info["comprimento_mm"], 1), novos_mm=round(info["novos_mm"], 1))
    eixo, grossos = _separar_grossos(np.concatenate(eixo), g.sp0, arterias, veias, nodulo, pulmao, coracao)
    return dict(masks=_pintar(eixo, grossos, g.sp0, nodulo), info=info, eixo=eixo, grossos=grossos)


def _rotular(linhas, grafo, n):
    """Artéria ou veia em cada ponto: o voto da rede no trecho e, sem voto, o do trecho mais próximo pela árvore."""
    fontes, valor = [], {}
    for e in linhas:
        a, v = e["a"], e["v"]
        tot = a.sum() + v.sum()
        e["tipo"] = np.zeros(len(e["no"]), int)
        if tot < max(3.0, .10 * len(a)):
            continue
        if max(a.sum(), v.sum()) >= .75 * tot or e["c"][-1] < 16:
            e["tipo"][:] = ARTERIA if a.sum() >= v.sum() else VEIA
        else:
            s = _suave(a - v, np.ones(len(a)), e["c"], 5.0)
            e["tipo"][:] = np.where(s >= 0, ARTERIA, VEIA)
        for k, i in enumerate(e["no"]):
            if int(i) not in valor:
                fontes.append(int(i))
            valor[int(i)] = int(e["tipo"][k])
    if not fontes:
        for e in linhas:
            e["tipo"][:] = ARTERIA
        return
    falta = [e for e in linhas if not e["tipo"].any()]
    if not falta:
        return
    _, _, origem = dijkstra(grafo, directed=False, indices=fontes, min_only=True, return_predecessors=True)
    for e in falta:
        k = origem[e["no"]]
        k = k[k >= 0]
        if len(k):
            tipos = np.array([valor[int(i)] for i in k])
            e["tipo"][:] = ARTERIA if (tipos == ARTERIA).mean() >= .5 else VEIA
    for e in falta:
        if not e["tipo"].any():
            e["tipo"][:] = ARTERIA


def _separar_grossos(eixo, sp, arterias, veias, nodulo, pulmao, coracao=None):
    """O vaso grosso fica com a forma da rede: junto do hilo a seção não é um círculo. O resto do eixo vira tubo."""
    forma = nodulo.shape
    ind = np.clip(np.round(eixo[:, :3] / sp).astype(int), 0, np.array(forma) - 1)
    grossa = (eixo[:, 3] >= RAIO_FINO) & (arterias | veias)[tuple(ind.T)]
    marca = np.zeros(forma, bool)
    marca[tuple(ind[grossa].T)] = True
    fica = ndi.distance_transform_edt(~marca, sampling=sp) <= 7.0 if grossa.any() else marca
    fica |= ~ndi.binary_dilation(ndi.binary_opening(pulmao, iterations=2), iterations=1)
    if coracao is not None and coracao.any():
        # GUARDA: a medida de tubo para antes do coração, onde o pulmão em volta acaba. Sem o trecho da rede, a veia que
        # chega ao átrio sairia partida em duas, e o corte da gravação levaria o pedaço de dentro como se fosse a parede.
        perto = ndi.distance_transform_edt(~coracao, sampling=sp) <= JUNTO_DO_CORACAO_MM
        linha = np.ones(forma, bool)
        linha[tuple(ind.T)] = False
        fica |= perto & (ndi.distance_transform_edt(linha, sampling=sp) > 1.5)
    return eixo[~grossa], (arterias & fica & ~nodulo, veias & fica & ~arterias & ~nodulo)


def _borda(m, sp):
    """Distância com sinal até a borda do vaso grosso, alisada em 0,8 mm."""
    if not m.any():
        return np.full(m.shape, 9.0, np.float32)
    s = ndi.gaussian_filter(np.clip(radai_vasos.assinada(m, sp), -6, 6), [.8 / x for x in sp])
    return np.where(ndi.binary_dilation(m, VIZ), s, 9.0).astype(np.float32)


def _pintar(eixo, grossos, sp, nodulo):
    """Tubos finos mais vasos grossos, na grade da TC."""
    forma, sd = nodulo.shape, []
    for tipo, m in zip((ARTERIA, VEIA), grossos):
        a = _borda(m, sp)
        c = eixo[eixo[:, 4] == tipo]
        if len(c):
            j = np.clip(np.round(c[:, :3] / sp).astype(int), 0, np.array(forma) - 1)
            marca = np.zeros(forma, bool)
            marca[tuple(j.T)] = True
            q = np.argwhere(ndi.distance_transform_edt(~marca, sampling=sp) <= RAIO_FINO + 1.5)
            d, i = cKDTree(c[:, :3]).query(q * sp, k=min(8, len(c)), distance_upper_bound=RAIO_FINO + 2)
            d, i = d.reshape(len(q), -1), i.reshape(len(q), -1)
            r = np.minimum(c[np.minimum(i, len(c) - 1), 3], RAIO_FINO)
            a[tuple(q.T)] = np.minimum(a[tuple(q.T)], np.where(np.isfinite(d), d - r, 9.0).min(1))
            # GUARDA: o vaso mais fino que o voxel sumiria entre os centros; a linha central garante a continuidade
            a[tuple(j.T)] = np.minimum(a[tuple(j.T)], 0.0)
        sd.append(a)
    a = (sd[0] <= 0) & (sd[0] <= sd[1]) & ~nodulo
    return a, (sd[1] <= 0) & (sd[1] < sd[0]) & ~nodulo


def _malha(n, sp):
    """Posições, em mm, dos pontos da grade fina que cobre n voxels, com a moldura de um ponto de cada lado."""
    m = int(math.ceil(n * sp / FINO_MM)) + 2
    return (np.arange(m) + .5 - m / 2) * FINO_MM + (n - 1) * sp / 2


def contornos(eixo, grossos, nodulo, regiao, sp):
    """Contornos de cada corte em subpixel: {tipo: [(corte, pontos (x, y) em índice contínuo da TC)]}.

    A seção vem da linha central e do raio, e não do voxel. O corte tem espessura: o trecho do vaso que passa dentro dela
    aparece inteiro, como na imagem.
    """
    saida = {ARTERIA: [], VEIA: []}
    ocupado = grossos[0] | grossos[1]
    if not len(eixo) and not ocupado.any():
        return saida
    zmm = eixo[:, 0]
    bordas = [_borda(m, sp) for m in grossos]
    d_nod = np.clip(radai_vasos.assinada(nodulo, sp), -9, 9) if nodulo.any() else None
    d_reg = np.clip(radai_vasos.assinada(np.pad(regiao, 1), sp), -9, 9)[1:-1, 1:-1, 1:-1]
    y, x = (_malha(n, s) for n, s in zip(nodulo.shape[1:], sp[1:]))
    linhas, colunas = _pesos_em(y / sp[1], nodulo.shape[1]), _pesos_em(x / sp[2], nodulo.shape[2])
    na_malha = lambda a: (linhas @ a.astype(np.float32)) @ colunas.T
    meia = sp[0] / 2

    def corte(z):
        achados = []
        dz = np.maximum(np.abs(zmm - z * sp[0]) - meia, 0)
        perto = dz < np.minimum(eixo[:, 3], RAIO_FINO)
        if not (perto.any() or ocupado[z].any()) or not regiao[z].any():
            return achados
        c = eixo[perto]
        raio = np.sqrt(np.maximum(np.minimum(c[:, 3], RAIO_FINO) ** 2 - dz[perto] ** 2, 0))
        campo = []
        for tipo, b in zip((ARTERIA, VEIA), bordas):
            f = na_malha(b[z]) if (b[z] < 9).any() else np.full((len(y), len(x)), 9.0, np.float32)
            k = c[:, 4] == tipo
            if k.any():
                p, r = c[k, 1:3], raio[k]
                marca = np.ones(f.shape, np.uint8)
                marca[tuple(np.clip(np.round((p[:, e] - v[0]) / FINO_MM).astype(int), 0, len(v) - 1)
                            for e, v in enumerate((y, x)))] = 0
                q = np.argwhere(cv2.distanceTransform(marca, cv2.DIST_L2, 5) * FINO_MM <= float(r.max()) + 1.2)
                d, i = cKDTree(p).query(np.c_[y[q[:, 0]], x[q[:, 1]]], k=min(10, len(p)), distance_upper_bound=RAIO_FINO + 2)
                d, i = d.reshape(len(q), -1), i.reshape(len(q), -1)
                v = np.where(np.isfinite(d), d - r[np.minimum(i, len(r) - 1)], 9.0).min(1)
                f[tuple(q.T)] = np.minimum(f[tuple(q.T)], v)
            campo.append(f)
        fora = na_malha(d_reg[z])
        if d_nod is not None and (d_nod[z] < 6).any():
            fora = np.maximum(fora, -na_malha(d_nod[z]))
        for tipo, f, outro in zip((ARTERIA, VEIA), campo, campo[::-1]):

            f = np.maximum(np.maximum(f, (f - outro) / 2), fora)
            f[[0, -1]], f[:, [0, -1]] = 9.0, 9.0
            if f.min() > 0:
                continue
            for anel in find_contours(f, 0.0):
                p = approximate_polygon(anel, .06 / FINO_MM)[:-1]
                if len(p) < 3:
                    continue
                q = np.c_[x[0] + p[:, 1] * FINO_MM, y[0] + p[:, 0] * FINO_MM]
                area = .5 * float(np.dot(q[:, 0], np.roll(q[:, 1], -1)) - np.dot(np.roll(q[:, 0], -1), q[:, 1]))
                if abs(area) >= (FURO_MIN_MM2 if area > 0 else AREA_MIN_MM2):
                    achados.append((tipo, z, q / [sp[2], sp[1]], area))
        return achados

    with ThreadPoolExecutor(max(1, min(3, (os.cpu_count() or 2) // 2))) as fila:
        for achados in fila.map(corte, range(nodulo.shape[0])):
            for tipo, *anel in achados:
                saida[tipo].append(tuple(anel))
    return saida


def _pesos_em(posicoes, n):
    """Matriz da interpolação linear de n amostras nas posições dadas, em índice contínuo."""
    p = np.clip(posicoes, 0, n - 1)
    i = np.minimum(np.floor(p).astype(int), max(n - 2, 0))
    m = np.zeros((len(p), n), np.float32)
    np.add.at(m, (np.arange(len(p)), i), 1 - (p - i))
    np.add.at(m, (np.arange(len(p)), np.minimum(i + 1, n - 1)), p - i)
    return m


def _calibre_do_grosso(m, voxel, sp, alcance_mm=12.0):
    """Diâmetro do vaso grosso perto do voxel da borda dele: o do círculo com a área do corte perpendicular ao vaso.

    GUARDA: a distância até o primeiro voxel de fora vai de centro a centro e soma quase um pixel ao diâmetro. Ela só acha o
    meio do vaso; quem mede é a área, na mediana de vários cortes, para a bifurcação e a ponta não entrarem na conta.
    """
    sp = np.asarray(sp, float)
    s = tuple(slice(max(0, int(i - 2 * alcance_mm / x)), int(i + 2 * alcance_mm / x) + 1) for i, x in zip(voxel, sp))
    a, canto = np.asarray(m[s], bool), np.array([x.start for x in s])
    d = ndi.distance_transform_edt(np.pad(a, 1), sampling=sp)[1:-1, 1:-1, 1:-1]
    j = np.argwhere(a)
    j = j[np.linalg.norm((j + canto - voxel) * sp, axis=1) <= alcance_mm / 2]
    if not len(j):
        return 0.0
    v = d[tuple(j.T)]
    raio = float(v.max())
    meio = j[v >= raio - 1e-6]
    c = meio[np.argmin(np.linalg.norm((meio - meio.mean(0)) * sp, axis=1))]
    lab, _ = ndi.label(a, VIZ)
    q, c = np.argwhere(lab == lab[tuple(c)]) * sp, c * sp
    for _ in range(3):
        w = q[np.linalg.norm(q - c, axis=1) <= max(2.5 * raio, 3 * sp.max())]
        u = np.linalg.svd(w - w.mean(0), full_matrices=False)[2][0]
        c = w.mean(0) + u * ((c - w.mean(0)) @ u)
    e1 = np.cross(u, np.eye(3)[np.argmin(np.abs(u))])
    e1 /= np.linalg.norm(e1)
    fino = float(sp.min()) / 4
    t = np.arange(-(n := int(math.ceil((raio + 2 * sp.max()) / fino))), n + 1) * fino
    plano, areas = c + t[:, None, None] * e1 + t[None, :, None] * np.cross(u, e1), []
    for o in np.linspace(-1.5 * raio, 1.5 * raio, 9):
        corte = ndi.map_coordinates(a.view(np.uint8), np.moveaxis((plano + o * u) / sp, -1, 0), order=0, mode="constant")
        peca, _ = ndi.label(corte)
        if peca[n, n]:
            areas.append(float((peca == peca[n, n]).sum()) * fino ** 2)
    return 2 * math.sqrt(float(np.median(areas)) / math.pi) if areas else max(0.0, 2 * raio - float(sp.min()))


def proximidade(peca, eixo, grossos, sp):
    """Artéria e veia mais próximas da superfície do nódulo: distância livre, calibre e posição (z, y, x em mm).

    Com uma terceira máscara em grossos, mede também a via aérea.
    """
    d = radai_vasos.distancia(peca, sp)

    d = np.maximum(d - float(np.min(sp)) / 2, 0)
    saida = {}
    for nome, tipo, m in zip(("arteria", "veia", "via_aerea"), (ARTERIA, VEIA, -1), grossos):
        c = eixo[eixo[:, 4] == tipo]
        opcoes = []
        if len(c):
            v = ndi.map_coordinates(d, (c[:, :3] / sp).T, order=1, mode="nearest") - np.minimum(c[:, 3], RAIO_FINO)
            k = int(np.argmin(v))
            opcoes.append((max(0.0, float(v[k])), 2 * float(c[k, 3]), c[k, :3]))
        if m.any():
            q = np.argwhere(m)
            v = d[tuple(q.T)]
            k = int(np.argmin(v))
            opcoes.append((max(0.0, float(v[k]) - float(np.min(sp)) / 2), _calibre_do_grosso(m, q[k], sp), q[k] * sp))
        if opcoes:
            livre, calibre, ponto = min(opcoes, key=lambda o: o[0])
            saida[nome] = dict(distancia_mm=round(livre, 1), calibre_mm=round(calibre, 1), contato=livre <= CONTATO_MM,
                               ponto_mm=[float(x) for x in ponto])
    return saida


def campos_da_rede(ref, cubos, pulmoes):
    """Caixas em que a rede de vasos roda, com os cubos que cada uma atende. Perto do custo do pulmão inteiro, roda nele.

    Rodar só em volta do nódulo é o que torna a tarefa curta: a rede lê poucos blocos em vez do pulmão todo.
    """
    import radai_v9_ts
    forma, sp = tuple(int(v) for v in ref.GetSize()[::-1]), tuple(float(v) for v in ref.GetSpacing()[::-1])
    margem = lambda b, mm: tuple((max(0, lo - int(math.ceil(m / x))), min(n, hi + int(math.ceil(m / x))))
                                 for (lo, hi), n, x, m in zip(b, forma, sp, mm))
    memoria = {}

    def custo(b):
        if b not in memoria:
            memoria[b] = radai_v9_ts.custo_janelas(TAREFA, ref, b) or _volume(b) * math.prod(sp) / 3.0e5
        return memoria[b]

    grupos = agrupar([margem(c, CONTEXTO_MM) for c in cubos], custo)
    if pulmoes is not None and pulmoes.any():
        s = ndi.find_objects(pulmoes.astype(np.uint8))[0]
        inteiro = margem(tuple((v.start, v.stop) for v in s), (20.0,) * 3)
        for c in cubos:
            inteiro = _uniao(inteiro, c)
        if sum(custo(u) for u, _ in grupos) >= .85 * custo(inteiro):
            grupos = [(inteiro, list(range(len(cubos))))]
    return [dict(zyx=u, ancora="nódulo do pulmão", eixos="zyx", margem_mm=CONTEXTO_MM[0], task=TAREFA,
                 fracao=round(_volume(u) / math.prod(forma), 5), sem_localizador=True, rotulos_vigiados=(1, 2, 3, 4),
                 janelas=custo(u), uteis=tuple(margem(cubos[i], (FOLGA_MM,) * 3) for i in quais)) for u, quais in grupos]


def rodar_no_nodulo(rodar, ref, device, jid, extra, log):
    """A tarefa de vasos nos cubos de 10 cm em volta dos nódulos já achados: rede, vasos finos e recorte.

    Devolve as máscaras da tarefa e o recorte usado. Em `extra["cruas"]` ficam os rótulos novos, e no atributo `no_nodulo`
    deles os contornos em subpixel (`aneis`) e a distância de cada nódulo ao vaso (`nodulos`). Sem nódulo não há o que
    rodar: quem chama decide antes.
    """
    import engine
    import SimpleITK as sitk
    import radai_v9_ts
    cruas = extra["cruas"]
    achados = cruas["lung_nodules"]
    nod = np.asarray(achados["lung_nodules"], bool)
    pulmoes = np.asarray(achados["lung"], bool) if "lung" in achados else None
    forma, sp = nod.shape, np.array(ref.GetSpacing()[::-1], float)
    lista = nodulos_da_mascara(nod)
    cubos = [cubo(c, forma, sp) for c, _, _ in lista]
    caixas = campos_da_rede(ref, cubos, pulmoes)
    log("Vasos do pulmão: %d nódulo(s), rede em %d campo(s) (%s blocos)." % (
        len(lista), len(caixas), "+".join(str(c["janelas"]) for c in caixas)))
    radai_v9_ts.rodar_grupos(rodar, ref, TAREFA, device, jid, dict(extra, suavizar=False), caixas)
    hu = sitk.GetArrayViewFromImage(ref)
    base = next((cruas[n] for n in ("total_v3", "total_v2", "total") if n in cruas and "heart" in cruas[n]), None)
    coracao = np.asarray(base["heart"], bool) if base is not None else None
    novo, aneis, nodulos = refinar_na_serie(hu, sp, cruas[TAREFA]._arr, nod, pulmoes, lista, cubos, log, coracao)
    for n in nodulos:
        for v in (n["arteria"], n["veia"]):
            if v:
                v["ponto_lps_mm"] = [round(float(x), 1) for x in ref.TransformContinuousIndexToPhysicalPoint(
                    [float(k) for k in reversed(v.pop("indice"))])]
    r = engine._mascaras_do_arr(novo, TAREFA, jid, cruas, False)
    cruas[TAREFA].no_nodulo = dict(aneis=aneis, nodulos=nodulos)
    return r, dict(ancora="nodulo", eixos="zyx", margem_mm=LADO_MM / 2, cubos=len(cubos),
                   fracao=round(sum(c["fracao"] for c in caixas), 5))


def refinar_na_serie(hu, sp, rotulos, nod, pulmoes, lista, cubos, log=None, coracao=None):
    """Refina e corta os vasos nos cubos. Devolve os rótulos novos, os contornos empacotados e o resumo por nódulo.

    Sem contornos empacotados, a entrega sai da máscara, pelo caminho das demais estruturas.
    GUARDA: o vaso não é cortado aqui pelo coração. O corte é um só, na gravação, pelo Heart_ai acabado; cortar também pelo
    coração da rede deixaria um vão entre os dois. `coracao` só tira da medida do vizinho mais próximo o que está dentro dele.
    """
    log = log or (lambda m: None)
    forma = nod.shape
    novo = np.zeros(forma, np.uint8)
    contorno = {ARTERIA: [], VEIA: []}
    nodulos = [dict(centro=[float(x) for x in c], arteria=None, veia=None) for c, _, _ in lista]
    feitos, completo = [], True
    grupos = agrupar(cubos, _volume, teto=GRUPO_MAX_ML * 1000 / float(np.prod(sp)))
    for u, quais in grupos:
        s = tuple(slice(max(0, lo - int(math.ceil(FOLGA_MM / x))), min(n, hi + int(math.ceil(FOLGA_MM / x))))
                  for (lo, hi), n, x in zip(u, forma, sp))
        aqui = lambda b: tuple((lo - v.start, hi - v.start) for (lo, hi), v in zip(b, s))
        tam = tuple(v.stop - v.start for v in s)
        regiao = recorte(tam, [aqui(cubos[i]) for i in quais])
        if feitos:
            regiao &= ~recorte(tam, [aqui(b) for b in feitos])
        rede, n = rotulos[s], nod[s]
        art, vei, vias = rede == 3, rede == 4, (rede == 1) | (rede == 2)
        ar = pulmoes[s] if pulmoes is not None else ndi.binary_opening(np.asarray(hu[s]) < -600, iterations=2)
        try:
            r = refinar(np.asarray(hu[s], np.float32), sp, art, vei, vias, n, ar,
                        coracao=None if coracao is None else coracao[s])
            a, v = r["masks"]
            for tipo, lista_z in contornos(r["eixo"], r["grossos"], n, regiao, sp).items():
                contorno[tipo] += [(z + s[0].start, p + [s[2].start, s[1].start], area) for z, p, area in lista_z]
            eixo, grossos = r["eixo"], r["grossos"]
            if coracao is not None:
                k = np.clip(np.round(eixo[:, :3] / sp).astype(int), 0, np.array(tam) - 1)
                eixo, grossos = eixo[~coracao[s][tuple(k.T)]], tuple(sem_parede(m, coracao[s], sp)[0] for m in grossos)
            for i in quais:
                _, o, m = lista[i]
                peca = np.zeros(tam, bool)
                dentro = tuple(slice(max(x.start, v.start) - v.start, min(x.stop, v.stop) - v.start) for x, v in zip(o, s))
                peca[dentro] = m[tuple(slice(max(x.start, v.start) - x.start, min(x.stop, v.stop) - x.start)
                                       for x, v in zip(o, s))]
                if peca.any():
                    for nome, d in proximidade(peca, eixo, grossos, sp).items():
                        d["indice"] = [float(p / x + v.start) for p, x, v in zip(d.pop("ponto_mm"), sp, s)]
                        nodulos[i][nome] = d
            log("Vasos do pulmão: cubo de %d nódulo(s), %d trechos, %.0f mm de vaso, %.0f mm completados, "
                "%d chegam a um nódulo." % (len(quais), r["info"]["trechos"], r["info"]["comprimento_mm"],
                                            r["info"]["novos_mm"], r["info"]["chegam"]))
        except (ValueError, IndexError, FloatingPointError, MemoryError, np.linalg.LinAlgError, cv2.error) as erro:
            # GUARDA: o refinamento é um acabamento; se ele falha, sai o que a rede desenhou, cortado no mesmo cubo
            log("Vasos do pulmão: refinamento interrompido (%s); neste cubo fica o contorno da rede." % type(erro).__name__)
            a, v, completo = art & ~n, vei & ~n, False
        parte = novo[s]
        parte[vias & regiao & ~n] = rede[vias & regiao & ~n]
        parte[a & regiao], parte[v & regiao] = 3, 4
        feitos += [cubos[i] for i in quais]
    nomes = {ARTERIA: "lung_arteries", VEIA: "lung_veins"}
    aneis = {nomes[t]: empacotar(c) for t, c in contorno.items() if c} if completo else {}
    return novo, aneis, nodulos


def empacotar(lista):
    """Contornos em quatro matrizes, que atravessam o processo de acabamento sem virar milhares de peças."""
    lista = sorted(lista, key=lambda e: (e[0], -abs(e[2])))
    return dict(z=np.array([e[0] for e in lista], np.int32), fim=np.cumsum([len(e[1]) for e in lista]).astype(np.int64),
                area=np.array([e[2] for e in lista], np.float64), xy=np.concatenate([e[1] for e in lista]).astype(np.float64))


def sem_repetir(pacote, grandes, dentro=.6):
    """Os contornos sem os que caem dentro dos grandes vasos já entregues: um vaso não sai em duas ROIs.

    O recorte de 10 cm corta o tronco da artéria pulmonar ao meio; esse pedaço já está inteiro nas grandes artérias. O
    contorno que só entra em parte fica como está, e o ramo segue ligado no hilo.
    """
    juntos = None
    for m in grandes:
        if m is not None:
            m = np.asarray(m, bool)
            juntos = m if juntos is None else juntos | m
    if juntos is None or not juntos.any():
        return pacote
    ficam = []
    for z, xy, area in desempacotar(pacote):
        canto = np.floor(xy.min(0))
        linhas, colunas = draw.polygon(*((xy - canto).T[::-1] * 4))
        if len(linhas):
            y, x = (np.clip(np.rint(v / 4 + c).astype(int), 0, n - 1)
                    for v, c, n in zip((linhas, colunas), canto[::-1], juntos.shape[1:]))
            if juntos[z][y, x].mean() > dentro:
                continue
        ficam.append((z, xy, area))
    return empacotar(ficam) if ficam else pacote


VAO_DA_ARVORE_MM = 3.0
PONTA_DA_ARVORE_MM = 8.0
DESVIO_MAX_GRAUS = 30.0
POEIRA_MM3, POEIRA_LONGE_MM = 50.0, 10.0
ARVORE_MM3 = 1000.0


def _ponta(m, perto_de, canto, sp):
    """Centro, direção e raio, em mm, do trecho de um pedaço junto do ponto dado. None quando ele não tem direção."""
    q = (np.argwhere(m) + canto) * sp
    d = np.linalg.norm(q - perto_de, axis=1)

    for alcance in (PONTA_DA_ARVORE_MM, 2 * PONTA_DA_ARVORE_MM):
        t = q[d <= alcance]
        if len(t) < 3:
            return None
        c = t.mean(0)
        _, s, v = np.linalg.svd(t - c, full_matrices=False)
        s = np.sqrt(s ** 2 / len(t) + np.mean(sp) ** 2 / 12)
        if s[0] >= 1.6 * s[1]:
            r = np.linalg.norm((t - c) - np.outer((t - c) @ v[0], v[0]), axis=1)
            return c, v[0], max(1.5 * float(r.mean()), float(np.min(sp)) / 2)
    return None


def _quase_encostados(v, lab, maior, sp):
    """O par de voxels mais próximo de cada dois pedaços separados por até VAO_DA_ARVORE_MM, medido de face a face."""
    borda = v & ~ndi.binary_erosion(v) & (lab != maior)
    p, alcance = np.argwhere(borda), VAO_DA_ARVORE_MM + float(sp.min())
    n = [int(alcance / x) for x in sp]
    passos = np.moveaxis(np.indices([2 * k + 1 for k in n]), 0, -1).reshape(-1, 3) - n
    d = np.linalg.norm(passos * sp, axis=1)
    achados, base = {}, int(lab.max()) + 1
    for o in passos[np.argsort(d)][1:int((d <= alcance).sum())]:
        q = p + o
        dentro = ((q >= 0) & (q < v.shape)).all(1)
        a, b = p[dentro], q[dentro]
        i, j = lab[tuple(a.T)], lab[tuple(b.T)]
        k = np.flatnonzero((j > 0) & (i != j))
        par, onde = np.unique(np.minimum(i[k], j[k]).astype(np.int64) * base + np.maximum(i[k], j[k]), return_index=True)
        for chave, x in zip(par, k[onde]):
            achados.setdefault(int(chave), (a[x], b[x]))
    return achados.values()


def arvore(vaso, outro, espaco):
    """Artérias ou veias com os pedaços do mesmo vaso ligados e sem a poeira longe delas: (máscara, ligados, grãos tirados).

    GUARDA: só se liga ponta com ponta, a até 3 mm e na mesma direção. Um pedaço que chega de lado a outro vaso fica como
    está, porque ali a ligação seria um ramo inventado. O espaço do outro tipo de vaso não é tomado.
    """
    sp, vaso = np.asarray(espaco, float), np.asarray(vaso, bool)
    caixa = radai_vasos.caixa(vaso, tuple(sp), VAO_DA_ARVORE_MM + 1) if vaso.any() else None
    if caixa is None:
        return vaso, 0, 0
    v, livre = vaso[caixa].copy(), ~np.asarray(outro[caixa], bool)
    lab, n = ndi.label(v, VIZ)
    if n < 2:
        return vaso, 0, 0
    volume = np.bincount(lab.ravel()) * float(np.prod(sp))
    volume[0] = 0
    longe = [int(math.ceil(2 * PONTA_DA_ARVORE_MM / x)) + 1 for x in sp]
    minimo, ligados = math.cos(math.radians(DESVIO_MAX_GRAUS)), 0
    for p, k in _quase_encostados(v, lab, int(volume.argmax()), sp):
        i, j, de, ate = lab[tuple(p)], lab[tuple(k)], p * sp, k * sp
        zona = tuple(slice(max(0, int(c) - f), min(t, int(c) + f + 1)) for c, f, t in zip(k, longe, v.shape))
        z0, aqui = np.array([a.start for a in zona]), lab[zona]
        a, b = _ponta(aqui == i, de, z0, sp), _ponta(aqui == j, ate, z0, sp)
        if a is None or b is None:
            continue
        eixo = b[0] - a[0]
        tamanho = float(np.linalg.norm(eixo))
        if tamanho < 1e-6 or min(abs(a[1] @ b[1]), abs(a[1] @ eixo) / tamanho, abs(b[1] @ eixo) / tamanho) < minimo:
            continue
        g = (np.moveaxis(np.indices(aqui.shape), 0, -1) + z0) * sp
        ao_longo = lambda x: (x - a[0]) @ eixo / tamanho
        t, (ini, fim) = ao_longo(g), sorted((ao_longo(de), ao_longo(ate)))
        raio = min(a[2], b[2])
        ponte = np.linalg.norm(g - a[0] - (t / tamanho)[..., None] * eixo, axis=-1) <= max(raio, float(sp.max()) / 2)

        ponte &= (t >= ini - sp.max()) & (t <= fim + sp.max()) & livre[zona]
        juntos, _ = ndi.label(ponte | (aqui == i) | (aqui == j), VIZ)
        if juntos[tuple(p - z0)] == juntos[tuple(k - z0)]:
            v[zona] |= ponte
            ligados += 1
    lab, n = ndi.label(v, VIZ)
    volume = np.bincount(lab.ravel()) * float(np.prod(sp))
    volume[0] = 0
    tronco = volume >= min(ARVORE_MM3, volume.max())
    graos = [i for i in range(1, n + 1) if volume[i] < POEIRA_MM3 and not tronco[i]]
    if graos:
        borda = tronco[lab]
        borda &= ~ndi.binary_erosion(borda)
        perto = cKDTree(np.argwhere(borda) * sp)
        obj, tirar = ndi.find_objects(lab), np.zeros(n + 1, bool)
        for i in graos:
            q = (np.argwhere(lab[obj[i - 1]] == i) + [a.start for a in obj[i - 1]]) * sp
            tirar[i] = perto.query(q)[0].min() > POEIRA_LONGE_MM
        v &= ~tirar[lab]
        graos = int(tirar.sum())
    if not ligados and not graos:
        return vaso, 0, 0
    saida = vaso.copy()
    saida[caixa] = v
    return saida, ligados, graos or 0


def sem_parede(vaso, coracao, espaco):
    """O vaso fora do coração, sem a camada fina que a rede deixa sobre a parede do átrio. `espaco` em mm, (z, y, x).

    O vaso de verdade se afasta do coração: junto dele só fica o que tem vaso logo acima. Devolve também essa máscara com
    o começo do lado de dentro, de onde sai o contorno que será cortado no polígono do coração, e o volume da camada, em mL.
    """
    vaso, coracao = np.asarray(vaso, dtype=bool), np.asarray(coracao, dtype=bool)
    fora = vaso & ~coracao
    caixa = ndi.find_objects(coracao.view(np.uint8))
    if not caixa or not fora.any():
        return fora, fora | vaso, 0.0
    folga = [int(np.ceil(3 * PAREDE_MM / s)) + 1 for s in espaco]
    caixa = tuple(slice(max(0, c.start - f), c.stop + f) for c, f in zip(caixa[0], folga))
    v, c, sobra = vaso[caixa], coracao[caixa], fora[caixa]
    longe = ndi.distance_transform_edt(~c, sampling=espaco)
    ramo = sobra & (longe > PAREDE_MM)
    ate = ndi.distance_transform_edt(~ramo, sampling=espaco) if ramo.any() else np.full(v.shape, np.inf)
    antes = int(sobra.sum())
    sobra &= ramo | (ate <= PAREDE_MM - longe + 1.2 * max(espaco[1:]))
    inteiro = fora.copy()
    inteiro[caixa] |= v & c & ndi.binary_dilation(sobra, np.ones((3, 3, 3)), iterations=2)
    return fora, inteiro, (antes - int(sobra.sum())) * float(np.prod(espaco)) / 1000


def sem_casca(pacote, casca, inteiro, espaco):
    """Os contornos prontos sem a camada fina que `sem_parede` tirou da máscara. O que não toca nela volta igual."""

    zona = ndi.binary_dilation(casca, VIZ[1:2]) & ~inteiro
    if not zona.any():
        return pacote
    mm, por, saida = np.asarray(espaco, float)[:0:-1], {}, []
    for z, xy, area in desempacotar(pacote):
        por.setdefault(z, []).append((xy, area))
    for z, aneis in por.items():
        if not zona[z].any():
            saida += [(z, xy, area) for xy, area in aneis]
            continue
        limite = [(p[:-1, ::-1] - 1) * mm for p in find_contours(np.pad(zona[z], 1).astype(np.float32), .5)]
        ficam, novos = radai_geom.descontar_aneis([xy * mm for xy, _ in aneis], limite)
        saida += [(z, *aneis[i]) for i in ficam]
        saida += [(z, p / mm, -radai_geom.area_poligono(p)) for p in novos if radai_geom.area_poligono(p) >= AREA_MIN_MM2]
    return empacotar(saida)


def sem_coracao(aneis, coracao):
    """Corta os contornos na borda do coração. `aneis` é [(corte, pontos (x, y, z) em mm)] e `coracao`, {corte: [pontos]}.

    Devolve os índices dos que ficam como estão e os novos, no mesmo formato. Sai também o pedaço que o corte soltou do
    resto do vaso e que não chega a 3 mm.
    """
    por, ficam, novos = {}, [], []
    for i, (corte, _) in enumerate(aneis):
        por.setdefault(corte, []).append(i)
    for corte, quais in por.items():
        intactos, feitos = radai_geom.descontar_aneis([aneis[i][1] for i in quais], coracao.get(corte, ()))
        ficam += [quais[i] for i in intactos]
        z = aneis[quais[0]][1][0, 2]
        novos += [(corte, np.c_[p, np.full(len(p), z)]) for p in feitos if radai_geom.area_poligono(p) >= AREA_MIN_MM2]
    if len(ficam) == len(aneis):
        return ficam, novos
    # GUARDA: vizinho é o corte seguinte, e não uma distância fixa. Na série inclinada os anéis do mesmo corte diferem na
    # quinta casa, e há série com mais de um espaçamento.
    z = np.sort([p[0, 2] for p in [p for _, p in aneis] + [p for limite in coracao.values() for p in limite]])
    cortes = z[np.r_[True, np.diff(z) > .1]]

    peca = lambda p: (int(np.searchsorted(cortes, p[0, 2], side="right")), p[:, :2], p.min(0).tolist(), p.max(0).tolist())
    mudados = [peca(aneis[i][1]) for i in set(range(len(aneis))).difference(ficam)]

    def ligados(a, b):
        (_, p, p0, p1), (_, q, q0, q1) = a, b
        if max(p0[0] - q1[0], q0[0] - p1[0], p0[1] - q1[1], q0[1] - p1[1]) > 1 or max(
                p0[2] - q1[2], q0[2] - p1[2]) > CORTE_VIZINHO_MM:
            return False
        return bool(radai_geom._dentro_dos_aneis(p[:1], [q])[0] or radai_geom._dentro_dos_aneis(q[:1], [p])[0]
                    or radai_geom._na_borda_mais_proxima(p, [q])[1].min() <= 1)

    pecas = {i: peca(aneis[i][1]) for i in ficam}
    pecas.update((-1 - k, peca(p)) for k, (_, p) in enumerate(novos))
    por_ordem, mudou = {}, {}
    for k, a in pecas.items():
        por_ordem.setdefault(a[0], []).append(k)
    for m in mudados:
        mudou.setdefault(m[0], []).append(m)
    vizinhos = lambda a, onde: (x for n in (a[0] - 1, a[0], a[0] + 1) for x in onde.get(n, ()))
    extensao = lambda quais: max(max(pecas[k][3][e] for k in quais) - min(pecas[k][2][e] for k in quais) for e in range(3))
    for i in [i for i, a in pecas.items()
              if extensao([i]) < SOLTO_DO_CORTE_MM and (i < 0 or any(ligados(a, m) for m in vizinhos(a, mudou)))]:
        if i not in pecas:
            continue
        grupo, fila = {i}, [i]
        while fila and extensao(grupo) < SOLTO_DO_CORTE_MM:
            atual = pecas[fila.pop()]
            perto = [k for k in vizinhos(atual, por_ordem) if k in pecas and k not in grupo and ligados(atual, pecas[k])]
            grupo.update(perto)
            fila += perto
        if extensao(grupo) < SOLTO_DO_CORTE_MM:
            for k in grupo:
                del pecas[k]
    return [i for i in ficam if i in pecas], [n for k, n in enumerate(novos) if -1 - k in pecas]


def desempacotar(p):
    ini = 0
    for z, fim, area in zip(p["z"], p["fim"], p["area"]):
        yield int(z), p["xy"][ini:int(fim)], float(area)
        ini = int(fim)
