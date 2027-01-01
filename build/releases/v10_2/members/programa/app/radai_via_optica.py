"""Via óptica contínua na TC: nervo, quiasma e trato num tubo só, e a haste da hipófise.

As redes soltam o nervo no ápice da órbita ou no canal, onde o osso o esconde, e às vezes o entregam em pedaços. Aqui cada
falha vira um tubo: o caminho mais curto entre as duas pontas, que evita osso, ar e gordura e não se afasta da reta. Trato e
haste não aparecem na TC: saem da anatomia, a partir do quiasma e da hipófise. Saída: rascunho para revisão médica.

Convenção: volumes [z, y, x], z para a cabeça, y para trás, x para a esquerda do paciente. Distâncias em mm. `B` são os
eixos da cabeça já endireitada, um por linha, na mesma ordem.
"""
import numpy as np
from scipy import ndimage as ndi
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from radai_vasos import alisar, reamostrar

TRATOS = ("optic_tract_left", "optic_tract_right")
HASTE = "pituitary_stalk"
PASSO_MM = 1.0
FOLGA_MM = 9.0
DESVIO_MM = 3.0
OSSO_HU = 250.0
PONTA_MM = 3.0
RAIO_DO_NERVO_MM = 2.1
FALHA_MAX_MM = 35.0
FORA_DO_EIXO_MM = 6.0

CURSO_DO_TRATO_MM = ((0, 0, 0), (1.0, 4.0, 3.0), (2.2, 8.0, 6.3), (3.6, 12.0, 10.0))
RAIO_DO_TRATO_MM = 1.8
RAIO_DA_HASTE_MM = 1.6
HASTE_MAX_MM = 14.0
VIZINHOS = np.ones((3, 3, 3), bool)

BORDA_PX = 2
SOBRE_PX = 4
SOBRE_MM2 = 4.0
LASCA_MM2 = 3.5
LASCA_DO_QUIASMA_MM2 = 10.0
RAIO_DA_PONTE_MM = 1.6
VAO_NO_CORTE_MM = 2.6
VAO_MAX_MM = 8.0


def caminho(hu, sp, a, b, a_favor=None, desvio_mm=DESVIO_MM):
    """Linha de `a` até `b`, em mm. `a_favor` é a máscara que já se sabe ser nervo; dentro dela o caminho custa menos.

    GUARDA: o custo cresce com a distância até a reta. Sem isso, com o canal fechado pelo corte espesso, o caminho desvia
    pela fissura orbital superior, que é maior e fica ao lado.
    """
    from skimage.graph import MCP_Geometric
    a, b = np.asarray(a, float), np.asarray(b, float)
    lo = np.minimum(a, b) - FOLGA_MM
    n = np.ceil((np.maximum(a, b) + FOLGA_MM - lo) / PASSO_MM).astype(int) + 1
    p = lo + np.stack(np.meshgrid(*[np.arange(k) for k in n], indexing="ij"), -1) * PASSO_MM
    q = (p / sp).reshape(-1, 3).T
    h = ndi.map_coordinates(hu.astype(np.float32), q, order=1, mode="nearest").reshape(n)
    v = b - a
    t = np.clip(((p - a) @ v) / max(float(v @ v), 1e-6), 0, 1)
    longe = np.linalg.norm(p - a - t[..., None] * v, axis=-1)
    custo = 1 + 5 * np.clip((h - 120) / 250, 0, 1) + 8 * np.clip((-150 - h) / 150, 0, 1) + np.clip((-10 - h) / 60, 0, 1)
    if a_favor is not None:
        custo = np.where(ndi.map_coordinates(a_favor.astype(np.float32), q, order=1).reshape(n) > 0.5, 0.5, custo)
    custo += (longe / desvio_mm) ** 2
    ida, volta = (tuple(np.round((k - lo) / PASSO_MM).astype(int)) for k in (a, b))
    m = MCP_Geometric(custo)
    m.find_costs([ida], [volta])
    linha = lo + np.array(m.traceback(volta), float) * PASSO_MM
    linha[0], linha[-1] = a, b
    return alisar(linha, 2.5)


def tubo(forma, sp, linha, raio_mm, osso=None):
    """Tubo em volta da linha. Do osso só sai o miolo, para o canal fechado na imagem não cortar o nervo.

    GUARDA: o raio e o miolo nunca ficam abaixo de meio corte; menos que isso, um corte espesso sai vazio no meio do tubo.
    """
    meio = 0.55 * float(sp.max())
    raio, miolo = max(float(raio_mm), meio), max(1.0, meio)
    out = np.zeros(forma, bool)
    lo = np.maximum(0, np.floor((linha.min(0) - raio) / sp).astype(int))
    hi = np.minimum(forma, np.ceil((linha.max(0) + raio) / sp).astype(int) + 1)
    if (hi <= lo).any():
        return out
    cx = tuple(slice(i, j) for i, j in zip(lo, hi))
    p = np.stack(np.meshgrid(*[np.arange(s.start, s.stop) for s in cx], indexing="ij"), -1) * sp
    d = cKDTree(reamostrar(linha, 0.25)).query(p.reshape(-1, 3), distance_upper_bound=raio + 1e-6)[0].reshape(p.shape[:3])
    dentro = d <= raio
    if osso is not None:
        dentro &= ~osso[cx] | (d <= miolo)
    out[cx] = dentro
    return out


def _canto(quiasma, sp, B, esquerdo, atras=False):
    """Canto do quiasma do lado pedido: o da frente, onde o nervo entra, ou o de trás, de onde sai o trato."""
    q = np.argwhere(quiasma) * sp
    r = (q - q.mean(0)) @ B.T
    lado = r[:, 2] > 0 if esquerdo else r[:, 2] < 0
    if not lado.any():
        return None
    corte = np.percentile(r[lado, 1], 80 if atras else 20)
    return q[lado & (r[:, 1] >= corte if atras else r[:, 1] <= corte)].mean(0)


def _pontas(p, B):
    """Ponta da frente e ponta de trás de um pedaço de nervo."""
    y = p @ B[1]
    return p[y <= y.min() + PONTA_MM].mean(0), p[y >= y.max() - PONTA_MM].mean(0)


def _da_reta(p, a, b):
    v = b - a
    t = np.clip(((p - a) @ v) / max(float(v @ v), 1e-6), 0, 1)
    return float(np.linalg.norm(p - a - t * v))


def completar(nervo, apoio, quiasma, hu, sp, B, esquerdo):
    """O que falta ao nervo de uma rede para ir da órbita ao quiasma sem falha, e as lascas fora do eixo que devem sair dele.

    `apoio` são os nervos de todas as redes do mesmo lado: onde uma falha, outra pode ter visto. Devolve (falta, sobra) ou
    None quando a distância até o quiasma não é a de um nervo óptico.
    """
    canto = _canto(quiasma, sp, B, esquerdo)
    lab, n = ndi.label(nervo, VIZINHOS)
    if canto is None or not n:
        return None
    vol = np.bincount(lab.ravel(), minlength=n + 1)
    vol[0] = 0
    maior = int(vol.argmax())
    pontas = {i: _pontas(np.argwhere(lab == i) * sp, B) for i in range(1, n + 1)}
    frente, tras = pontas[maior]
    if np.linalg.norm(canto - tras) > FALHA_MAX_MM:
        return None
    eixo = (frente - tras) / max(float(np.linalg.norm(frente - tras)), 1e-6)
    cadeia, sobra = [maior], np.zeros_like(nervo)
    for i in sorted(set(pontas) - {maior}, key=lambda i: float(pontas[i][1] @ B[1])):
        a, b = pontas[i]
        meio = (a + b) / 2
        if min(_da_reta(meio, tras, canto), _da_reta(meio, frente, frente + 25 * eixo)) <= FORA_DO_EIXO_MM:
            cadeia.append(i)
        elif vol[i] < 0.25 * vol[maior]:
            sobra |= lab == i
    cadeia.sort(key=lambda i: float((pontas[i][0] + pontas[i][1]) @ B[1]))
    osso, falta = hu >= OSSO_HU, np.zeros_like(nervo)
    trechos = [(pontas[i][1], pontas[j][0]) for i, j in zip(cadeia, cadeia[1:])] + [(pontas[cadeia[-1]][1], canto)]
    for a, b in trechos:
        linha = caminho(hu, sp, a, b, nervo | apoio)
        falta |= tubo(nervo.shape, sp, linha, RAIO_DO_NERVO_MM, osso) | (apoio & tubo(nervo.shape, sp, linha, 1.5 * RAIO_DO_NERVO_MM))
    return falta & ~nervo & ~quiasma, sobra


def tratos(quiasma, sp, B, tronco=None):
    """Os primeiros 15 mm dos dois tratos ópticos, do canto de trás do quiasma até o lado do pedúnculo: (esquerdo, direito)."""
    fora = None if tronco is None or not tronco.any() else ndi.distance_transform_edt(~tronco, sampling=sp)
    saem = []
    for esquerdo in (True, False):
        canto = _canto(quiasma, sp, B, esquerdo, atras=True)
        if canto is None:
            saem.append(np.zeros_like(quiasma))
            continue
        para_fora = B[2] if esquerdo else -B[2]
        pontos = [canto + z * B[0] + y * B[1] + x * para_fora for z, y, x in CURSO_DO_TRATO_MM]
        for i in range(1, len(pontos)):
            for _ in range(20):
                k = tuple(np.clip(np.round(pontos[i] / sp).astype(int), 0, np.array(quiasma.shape) - 1))
                if fora is None or fora[k] > RAIO_DO_TRATO_MM:
                    break
                pontos[i] = pontos[i] + 0.5 * para_fora
        linha = alisar(reamostrar(np.array(pontos), 0.5), 2.5)
        m = tubo(quiasma.shape, sp, linha, RAIO_DO_TRATO_MM) & ~quiasma
        saem.append(m if tronco is None else m & ~tronco)
    return tuple(saem)


def haste(quiasma, hipofise, sp, B):
    """Haste da hipófise: sai logo atrás do quiasma, na linha média, desce e chega ao topo da glândula. Encosta nas duas.

    GUARDA: o começo fica atrás do quiasma, não debaixo dele. É ali que o infundíbulo nasce, e só assim a haste ocupa mais de
    um corte quando a distância entre quiasma e hipófise é menor que a espessura.
    """
    vazia = np.zeros_like(quiasma)
    q, h = np.argwhere(quiasma) * sp, np.argwhere(hipofise) * sp
    if not len(q) or not len(h):
        return vazia
    c = q.mean(0)
    rq, rh = (q - c) @ B.T, (h - c) @ B.T
    k = np.abs(rq[:, 2]) <= max(2.0, sp[2])
    j = np.abs(rh[:, 2] - np.median(rh[:, 2])) <= max(3.0, sp[2])
    if not k.any() or not j.any():
        return vazia
    borda = q[k][rq[k, 1] >= rq[k, 1].max() - sp[1]].mean(0)
    alto = j & (rh[:, 0] >= rh[j, 0].max() - max(1.0, 0.6 * sp[0]))
    topo = h[alto & (rh[:, 1] >= np.median(rh[alto, 1]))].mean(0)
    if np.linalg.norm(borda - topo) > HASTE_MAX_MM:
        return vazia
    sai = borda + (RAIO_DA_HASTE_MM + 0.3) * B[1] - 0.8 * B[0]
    linha = alisar(np.array([borda, sai, topo]), 0.8)
    peca = tubo(quiasma.shape, sp, linha, RAIO_DA_HASTE_MM) & ~quiasma & ~hipofise
    return lascas(peca, hipofise | quiasma, 1)[0]


def lascas(parte, vizinho, vezes=10):
    """Tira os pedaços que a fronteira com o vizinho soltou, `vezes` menores que a peça principal: (parte sem eles, pedaços)."""
    soltos = np.zeros_like(parte)
    onde = ndi.find_objects(parte.view(np.uint8))
    if onde:
        s = tuple(slice(max(0, k.start - 1), k.stop + 1) for k in onde[0])
        lab, n = ndi.label(parte[s], VIZINHOS)
        if n > 1:
            tam = np.bincount(lab.ravel())
            tam[0] = 0
            toca = np.unique(lab[ndi.binary_dilation(vizinho[s], VIZINHOS)])
            toca = [i for i in toca if 0 < vezes * tam[i] < tam.max()]
            soltos[s] = np.isin(lab, toca)
    return parte & ~soltos, soltos


def _pedacos(mapa, sp):
    """Cada pedaço de cada estrutura em cada corte: mapa numerado, estrutura, área em mm2, pixels lado a lado e grupo ligado."""
    no_corte = ndi.generate_binary_structure(3, 1)
    no_corte[[0, 2]] = False
    pecas, dono = np.zeros(mapa.shape, np.intp), [0]
    for c in np.unique(mapa[mapa > 0]):
        partes, n = ndi.label(mapa == c, no_corte)
        pecas[partes > 0] = partes[partes > 0] + len(dono) - 1
        dono += [int(c)] * n
    area = np.bincount(pecas.ravel(), minlength=len(dono)) * sp[1] * sp[2]
    lado, sobre = np.zeros((2, len(dono), len(dono)))
    for soma, eixo in ((sobre, 0), (lado, 1), (lado, 2)):
        v = np.moveaxis(pecas, eixo, 0)
        a, b = v[:-1].ravel(), v[1:].ravel()
        s = (a > 0) & (b > 0) & (a != b)
        np.add.at(soma, (a[s], b[s]), 1)
        np.add.at(soma, (b[s], a[s]), 1)
    minimo = np.minimum(SOBRE_MM2, np.minimum.outer(area, area) / 2)
    firme = (lado >= BORDA_PX) | (sobre >= SOBRE_PX) & (sobre * sp[1] * sp[2] >= minimo)
    return pecas, np.array(dono), area, lado, connected_components(firme)[1]


def soldar(partes, sp, fora):
    """Nervos, quiasma e tratos com ligação que o contorno ainda mostra: ({nome: máscara}, o que ficou solto do quiasma).

    GUARDA: na máscara, encostar pela quina já faz uma peça. No contorno, a ponta arredonda e essa ligação some. O que falta
    entra no nervo ou no trato; no quiasma, só o que une dois pedaços dele mesmo. Nada entra no que está em `fora`.
    """
    nomes = sorted(partes, key=lambda k: k != "optic_chiasm")
    mapa = np.zeros(fora.shape, np.uint8)
    for i, k in enumerate(nomes, 1):
        mapa[partes[k] & (mapa == 0)] = i
    plano = np.stack(np.meshgrid(*(np.arange(n) * s for n, s in zip(mapa.shape[1:], sp[1:])), indexing="ij"), -1)
    pecas, dono, area, _, _ = _pedacos(mapa, sp)
    maior = np.zeros(len(nomes) + 1)
    np.maximum.at(maior, dono, area)
    lasca = area < np.minimum(np.where(dono == 1, LASCA_DO_QUIASMA_MM2, LASCA_MM2), maior[dono] / 3)
    for i in np.flatnonzero(lasca[1:]) + 1:
        z = np.argwhere(pecas == i)[0, 0]
        m = pecas[z] == i
        volta = pecas[z][ndi.binary_dilation(m, VIZINHOS[0]) & ~m]
        volta = volta[(dono[volta] > 1) & ~lasca[volta]]
        mapa[z][m] = dono[np.bincount(volta).argmax()] if len(volta) else 0

    def ponte(a, b, limite):
        """Um disco em volta do ponto em que `a` e `b` mais se aproximam, nos cortes de um ao outro."""
        d, j = cKDTree(a * sp).query(b * sp)
        if d.min() > limite:
            return False
        k = np.flatnonzero(d <= d.min() + .3 * sp[2])
        k = k[(b[k, 0] == b[k[0], 0]) & (a[j[k], 0] == a[j[k[0]], 0]) & (np.linalg.norm((b[k] - b[k[0]]) * sp, axis=1) < 4)]
        a, b = a[j[k]], b[k]
        p, v = (a.mean(0) * sp)[1:], ((b.mean(0) - a.mean(0)) * sp)[1:]
        t = np.clip((plano - p) @ v / max(float(v @ v), 1e-6), 0, 1)
        disco = np.linalg.norm(plano - p - t[..., None] * v, axis=-1) <= RAIO_DA_PONTE_MM
        ca, cb = mapa[tuple(a[0])], mapa[tuple(b[0])]
        novos = 0
        for z in range(min(a[0, 0], b[0, 0]), max(a[0, 0], b[0, 0]) + 1):
            m = disco & ~fora[z] & (mapa[z] == 0)
            mapa[z][m] = ca if cb == 1 or ca > 1 and z == a[0, 0] else cb
            novos += int(m.sum())
        return novos > 0

    pecas, dono, _, lado, _ = _pedacos(mapa, sp)
    for i in np.flatnonzero(dono == 1):
        z = np.argwhere(pecas == i)[0, 0]
        for j in np.unique(pecas[z][mapa[z] > 1]):
            if lado[i, j] < BORDA_PX:
                ponte(np.argwhere(pecas == i), np.argwhere(pecas == j), VAO_NO_CORTE_MM)
    while True:
        pecas, dono, area, _, grupo = _pedacos(mapa, sp)
        base = grupo[pecas] == grupo[np.where(dono == 1, area, 0).argmax()]
        solto = (mapa > 0) & ~base
        if not solto.any() or not ponte(np.argwhere(base), np.argwhere(solto), VAO_MAX_MM):
            return {k: mapa == i for i, k in enumerate(nomes, 1)}, {nomes[c - 1] for c in np.unique(mapa[solto])}
