"""Via óptica contínua na TC: nervo, quiasma e trato num tubo só, e a haste da hipófise.

As redes soltam o nervo no ápice da órbita ou no canal, onde o osso o esconde, e às vezes o entregam em pedaços. Aqui cada
falha vira um tubo: o caminho mais curto entre as duas pontas, que evita osso, ar e gordura e não se afasta da reta. Trato e
haste não aparecem na TC: saem da anatomia, a partir do quiasma e da hipófise. Saída: rascunho para revisão médica.

Convenção: volumes [z, y, x], z para a cabeça, y para trás, x para a esquerda do paciente. Distâncias em mm. `B` são os
eixos da cabeça já endireitada, um por linha, na mesma ordem.
"""
import numpy as np
from scipy import ndimage as ndi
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


def inteira(partes):
    """Verdadeiro quando todas as máscaras, juntas, formam uma peça só."""
    tudo = None
    for p in partes:
        if p is not None:
            p = np.asarray(p, dtype=bool)
            tudo = p.copy() if tudo is None else np.logical_or(tudo, p, out=tudo)
    onde = ndi.find_objects(tudo.view(np.uint8)) if tudo is not None else []
    return bool(onde) and ndi.label(tudo[onde[0]], VIZINHOS)[1] == 1
