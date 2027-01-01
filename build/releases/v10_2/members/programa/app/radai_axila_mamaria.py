"""Mamária interna por código: a gordura em volta dos vasos mamários internos, do último corte com esterno à 5ª cartilagem.

Os vasos não vêm segmentados. São dois ou três pontos claros ao lado do esterno, atrás das cartilagens e colados na pleura, que descem quase em linha
reta. O código procura esse caminho na imagem. Onde ela não mostra nada, segue a linha dos cortes vizinhos e a distância usual à borda do esterno, e
anota os cortes. O rótulo que falta no mapa é suprido pela imagem, e isso também é anotado.

As bordas são as do primeiro caso desenhado pelo médico:
  dos lados   5 mm além do vaso mais de dentro, ou o esterno, e 5 mm além do mais de fora
  atrás       5 mm, ou a pleura
  na frente   5 mm, ou a cartilagem, a costela e o intercostal; os 4 mm em volta dos vasos entram mesmo assim, porque a máscara da cartilagem os engole
  em cima     o último corte com esterno; da 1ª cartilagem para cima a peça segue a artéria, para trás e por fora da veia braquiocefálica, e só entra 3 mm nela
  embaixo     a borda de cima da 5ª cartilagem (fim="quinta") ou da 4ª, como nos atlas (fim="quarta"), com a ponta redonda
Osso, pulmão, coração, artéria grande e peitoral maior ficam sempre de fora.

Matrizes [z, y, x], x para fora (classe Lado). Medidas em mm. Saída de IA é rascunho sujeito a revisão médica.
"""
from types import SimpleNamespace

import numpy as np
from scipy import ndimage as ndi

from radai_axila_vizinhas import LOBOS, fechar, longe, maior_peca, sem_ilhas

VEIAS = "brachiocephalic_vein_ brachiocephalic_vein_o superior_vena_cava".split()
ARTERIAS = "aorta heart* brachiocephalic_trunk subclavian_artery_ common_carotid_artery_".split()


RAIO_MM = 5.0
MEIA_MM, ABRE_MM = 2.25, (.75, 6.5)
ENTRA_MM, MIOLO_MM = 2.5, 4.0
LISO_MM, ONDA_MM = 1.2, 3.0
LIMIAR = -.25
VEIA_MM, VEIA_LARGA_MM = 3.0, 3.5
HU_PLEURA, HU_CARNE = -200.0, 20.0
HU_OSSO, CALCIO_MM = 250.0, 5.0
FIM = {"quinta": 5, "quarta": 4}
ALTURA_MM = {1: 10.0, 2: 36.0, 3: 67.0, 4: 92.0, 5: 113.0}
UMA_SO_MM = 24.0


PREFERE_MM, VARIA_MM, SOBE = 13.0, 6.0, .1
RENTE_MM = 1.5
RETA_MM = 4.0
CURVA_MM, DESDE_MM = 8.0, 20.0
LONGE, LONGE_NA_CURVA = 16, 4
ANDA, DEITADA_MM = .25, 20.0
PONTO_MM, ENTRE_MM, CLARO = 1.4, 2.0, 18.0
GORDURA, NEUTRO, TETO = -100.0, 0.0, 50.0
PISO, VISTO = .1, .3
BRILHO = 4.0
OSSOS_MM = 12.0
QUASE_NADA, SOME_MM = 1 / 3, 10.0
ALCANCE_MM = 12.0, 6.5
VAO_MM, NITIDO = (4.7, 8.0), .5
PONTAS = .1
SEPARA_MM = 6.0


def por_corte(v, sp, mm):
    """Medida por corte: completa os vazios pelos vizinhos e alisa. None se não há nenhuma."""
    z, tem = np.arange(len(v)), np.isfinite(v)
    return ndi.gaussian_filter1d(np.interp(z, z[tem], v[tem]), mm / sp[0], mode="nearest") if tem.any() else None


def ligado(m, a):
    """As peças de m que passam por a."""
    k, n = ndi.label(m)
    tem = np.zeros(n + 1, bool)
    tem[k[a]] = True
    tem[0] = False
    return tem[k]


def grandes(m, parte=.1):
    """As peças de m com pelo menos esta parte do tamanho da maior, e quantas são."""
    k, _ = ndi.label(m, np.ones((3, 3, 3)))
    q = np.bincount(k.ravel())
    q[0] = 0
    return (q >= parte * q.max())[k], int((q >= parte * q.max()).sum())


def preparar(L, notas):
    """O que interessa em volta do esterno, num recorte pequeno da grade inteira (c.J). None se não há esterno."""
    sp, esterno, faltam = L.sp, L.mapa == L.valores("sternum")[0], []
    if not esterno.any():
        return None
    a, b = zip(*(np.flatnonzero(esterno.any(tuple(e for e in range(3) if e != i)))[[0, -1]] for i in range(3)))
    peca, quantas = grandes(esterno[a[0]:b[0] + 1, a[1]:b[1] + 1, a[2]:b[2] + 1])
    topo = int(a[0] + np.flatnonzero(peca.any((1, 2)))[-1])
    if topo < 2:
        return None
    if quantas > 1:
        notas["esterno"] = f"o esterno veio em {quantas} pedaços: entre eles a borda dele foi suposta"
    meio = a[2] + float(np.median(np.nonzero(peca)[2]))
    lim = lambda de, ate, n: slice(int(max(0, de)), int(min(n, ate)) + 1)
    J = (lim(max(a[0] - 30 / sp[0], topo - 200 / sp[0]), topo + 10 / sp[0], esterno.shape[0]), lim(a[1] - 50 / sp[1], b[1] + 12 / sp[1], esterno.shape[1]),
         lim(meio - 3 / sp[2], meio + 85 / sp[2], esterno.shape[2]))
    m = np.asarray(L.mapa[J])
    de = lambda *nomes: np.isin(m, L.valores(*nomes))
    c = SimpleNamespace(sp=sp, J=J, topo=topo - J[0].start, est=de("sternum"), car=de("costal_cartilages"), maior=de("pectoralis_major_"),
                        costelas={n: de(f"rib_{L.lado}_{n}") for n in range(1, 9)}, hu=np.clip(np.asarray(L.hu[J]).astype(np.float32), -1000, 600))
    lobos = de(*LOBOS["left"], *LOBOS["right"])
    if not lobos.any():
        faltam.append("o pulmão (vale o ar da imagem)")
        lobos = c.hu < -500
        frente = np.zeros_like(lobos)
        frente[:, -1] = lobos[:, -1]
        lobos &= ~ligado(lobos, frente)
    c.pulmao = ligado(lobos | ((c.hu < -300) & (longe(~lobos, sp) <= 4.5)), lobos)
    c.vbc, c.veia, c.arteria = de("brachiocephalic_vein_"), de(*VEIAS), de(*ARTERIAS)
    c.vasao = c.veia | c.arteria
    clavicula, no_alto = de("clavicula_"), slice(max(0, c.topo - int(25 / sp[0])), None)
    c.osso = c.est | clavicula | de(f"rib_{L.lado}_*")
    c.sem_clavicula = not clavicula.any()
    if not c.vbc.any():
        faltam.append("a veia braquiocefálica (vale o que é largo e da cor dela atrás do manúbrio)")
        largo = np.zeros_like(c.veia)
        largo[no_alto] = ((c.hu > 0) & ~(c.osso | c.car | c.maior | c.pulmao | c.arteria))[no_alto]
        c.veia |= longe(~(longe(largo, sp) > VEIA_LARGA_MM), sp) <= VEIA_LARGA_MM
        c.vasao |= c.veia

    denso = c.hu > HU_OSSO
    if c.sem_clavicula:
        faltam.append("a clavícula (vale o osso da imagem)")
        denso[no_alto] = np.stack([ndi.binary_fill_holes(ndi.binary_closing(k)) for k in c.hu[no_alto] > 150])
    denso = ndi.binary_opening(denso, np.ones((3, 3, 3))) & ~c.vasao
    denso[no_alto] &= c.sem_clavicula
    c.osso |= denso & ligado(denso | c.osso | c.car, c.osso | c.car)

    sangue = c.hu[ndi.binary_erosion(de("aorta"), iterations=2)]
    claro = (c.hu > (np.clip(1.2 * np.median(sangue), 150, 230) if len(sangue) else 230)) & ~c.osso
    c.calcio = claro & compridas(claro, sp, CALCIO_MM) & (longe(~(c.osso | c.car), sp) <= 3)
    if faltam:
        notas["faltam"] = "fora do mapa: " + ", ".join(faltam)
    return c


def atras_dos_ossos(c, espera):
    """Por corte, o y da face de trás do primeiro osso ou cartilagem que se vê de frente, nas colunas em volta do x esperado."""
    sp, frente = c.sp, (c.osso | c.car)[:, ::-1]
    ny, y = frente.shape[1], np.full(len(frente), np.nan)
    for z, m in enumerate(frente):
        m = m[:, int(max(0, espera[z] - 6 / sp[2])):int(espera[z] + 9 / sp[2]) + 1]
        com = m.any(0)
        if m.size and com.mean() > .3:
            comeca = np.argmax(m, 0)
            depois = ~m & (np.arange(ny)[:, None] > comeca)
            y[z] = ny - np.median(np.where(depois.any(0), np.argmax(depois, 0), ny)[com])
    liso = por_corte(y, sp, 3)
    return y if liso is None else liso


def referencias(c):
    """Por corte, a borda de fora do esterno, o x em que os vasos são esperados e a linha da pleura (y). None se o esterno é só um resto."""
    sp, (nz, ny, _nx) = c.sp, c.est.shape
    borda, costas = np.full(nz, np.nan), np.full(nz, np.nan)
    for z in range(nz):
        x = np.flatnonzero(c.est[z].any(0))
        if len(x) * sp[2] >= 5:
            f = c.est[z][:, max(0, x[-1] - int(9 / sp[2])):x[-1] + 1]
            borda[z], costas[z] = x[-1] + .5, np.argmax(f, 0)[f.any(0)].mean()
    borda, costas = por_corte(borda, sp, 6), por_corte(costas, sp, 8)
    if borda is None:
        return None

    a, b = max(0, c.topo - int(75 / sp[0])), max(1, c.topo - int(25 / sp[0]))
    colo = a + int(np.argmin(borda[a:b]))
    larga = colo + int(np.argmax(borda[colo:c.topo + 1]))
    z = np.arange(nz)
    espera = np.where(z <= colo, borda, borda[colo] + SOBE * (z - colo) * sp[0] / sp[2]) + PREFERE_MM / sp[2]
    pleura = np.full(nz, np.nan)
    for k in range(nz):
        f = c.pulmao[k][:, int(max(0, espera[k])):int(espera[k] + 9 / sp[2]) + 1]
        if f.size and f.any(0).mean() > .5:
            pleura[k] = np.percentile((ny - 1 - np.argmax(f[::-1], 0))[f.any(0)], 80)

    pleura[(np.abs(pleura - costas) * sp[1] > 9) & (z < larga)] = np.nan
    ossos = atras_dos_ossos(c, espera) - OSSOS_MM / sp[1]
    pleura[larga:] = np.fmax(pleura[larga:], ossos[larga:])
    folga = por_corte(pleura - costas, sp, 4.5)
    pleura = np.fmax(costas + (0 if folga is None else folga), ossos)
    for k in range(colo, nz):
        y, x = np.nonzero(c.vbc[k])
        if len(y) and y.max() + .5 >= pleura[k]:
            espera[k] = max(espera[k], x.max() + .5 + RENTE_MM / sp[2])
    return SimpleNamespace(borda=borda, espera=ndi.gaussian_filter1d(espera, 3 / sp[0]), larga=larga, pleura=pleura)


def deslizar(m, desl):
    return np.stack([ndi.shift(k.astype(np.float32), (d, 0), order=1, mode="nearest") for k, d in zip(m, desl)])


def compridas(m, sp, mm):
    """Corte a corte, as manchas com mais de mm de lado."""
    k, _ = ndi.label(m, np.stack([np.zeros((3, 3)), np.ones((3, 3)), np.zeros((3, 3))]))
    return np.array([False] + [max((b.stop - b.start) * sp[1], (a.stop - a.start) * sp[2]) > mm for _, b, a in ndi.find_objects(k)])[k]


def pontos_claros(c, desl, curva):
    """Onde a imagem é clara em dois sentidos (ponto, não faixa de músculo), em múltiplos de CLARO. A primeira é a dos vasos que furam o corte, somada entre cortes que
    acompanham a pleura. A segunda tem também o tubo em qualquer direção, do corte `curva` para cima, onde a artéria chega a correr deitada."""
    sp, s = c.sp, PONTO_MM

    beira = ndi.binary_dilation(c.vasao) & (c.hu < ndi.grey_dilation(np.where(c.vasao, ndi.gaussian_filter(c.hu, .7), -1000), (3, 3, 3)) + 30)

    outro = ndi.binary_dilation(c.osso) | c.vasao | c.calcio

    I = np.where(outro, NEUTRO, np.clip(c.hu, GORDURA, np.where(beira, NEUTRO, np.where(longe(~c.osso, sp) <= 4.5, TETO, 250))))
    d = lambda v, k, *o: ndi.gaussian_filter(v, k / sp, order=o) * (s * s / np.prod(sp ** np.array(o)))
    J, k = deslizar(I, desl), np.array([ENTRE_MM, s, s])
    yy, xx, xy = d(J, k, 0, 2, 0), d(J, k, 0, 0, 2), d(J, k, 0, 1, 1)
    fura = -((yy + xx) / 2 + np.sqrt(((yy - xx) / 2) ** 2 + xy ** 2))
    a, tubo = max(0, curva - 3), fura.copy()
    H = np.empty(I[a:].shape + (3, 3), np.float32)
    for i, j in ((0, 0), (0, 1), (0, 2), (1, 1), (1, 2), (2, 2)):
        H[..., i, j] = H[..., j, i] = d(I[a:], np.full(3, s), *np.bincount((i, j), minlength=3))
    tubo[curva:] = np.maximum(tubo[curva:], deslizar(-np.linalg.eigvalsh(H)[..., 1], desl[a:])[curva - a:])
    return np.clip([fura / CLARO, tubo / CLARO], 0, BRILHO)


def custos(c, desl, curva):
    """A evidência de vaso que fura o corte, a de qualquer vaso juntada em volta de cada ponto, e o custo de passar por ele, sem a parte que depende do x."""
    sp, ny = c.sp, c.est.shape[1]
    E = pontos_claros(c, desl, curva)
    pul, osso, car, vasao = (deslizar(m, desl) > .5 for m in (c.pulmao, c.osso, c.car, c.vasao))
    E[:, osso | pul | vasao] = 0
    claro = deslizar(ndi.maximum_filter(np.where(c.calcio, -1000, c.hu), (1, 3, 3)), desl) > 200
    E[:, ndi.binary_dilation(car) & ~claro] *= .35
    V, brilho = (np.minimum(ndi.gaussian_filter(np.minimum(E[1], k), (0, 1.5 / sp[1], 1.5 / sp[2])) / (.45 * k), 1) for k in (1, BRILHO))
    E = np.minimum(E[0], 1)
    ate = lambda m: ndi.distance_transform_edt(~m, sampling=(1e3, sp[1], sp[2])).astype(np.float32) if m.any() else np.full(m.shape, 99, np.float32)
    fora_de = lambda v, a, b, s: (np.maximum(0, np.maximum(a - v, v - b)) / s) ** 2
    alto = (np.arange(ny)[None, :, None] - ny // 2) * sp[1]
    F = 3 * vasao - 3 * V - brilho
    F += .5 * np.minimum(fora_de(ate(pul), 1.5, 4.5, 3), 3)
    F += .35 * np.minimum(fora_de(alto, -3, 6, 3), 16)
    return E, V, F.astype(np.float32)


def menor_caminho(C, deitado, curva, passos):
    """Os pontos (corte, y, x) com a menor soma de custo e de desvio, de baixo para cima. De um corte ao outro o caminho anda um voxel;
    do corte `curva` para cima ele anda também dentro do corte, até `passos` voxels, cada um ao custo `deitado`."""
    vizinhos = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1)]
    nz, ny, nx = C.shape

    def andar(T, custo):
        P = np.pad(T, 1, constant_values=np.inf)
        op = np.stack([P[1 - a:1 - a + ny, 1 - b:1 - b + nx] + custo(a, b) for a, b in vizinhos])
        k = np.argmin(op, 0)
        volta.append(k)
        return np.take_along_axis(op, k[None], 0)[0]
    T, volta, sobe = C[0], [], []
    for z in range(1, nz):
        T = andar(T, lambda a, b: a * a + b * b) + C[z]
        sobe.append(1)
        for _ in range(passos if z >= curva else 0):
            T = andar(T, lambda a, b: np.hypot(a, b) * deitado[z])
            sobe.append(0)
            if (volta[-1] == 4).all():
                break
    p = [(nz - 1, *np.unravel_index(np.argmin(T), T.shape))]
    for k, um in zip(volta[::-1], sobe[::-1]):
        z, y, x = p[-1]
        a, b = vizinhos[k[y, x]]
        if um or a or b:
            p.append((z - um, y - a, x - b))
    return np.array(p[::-1])


def linha_reta(z, x, visto, espera, sp, mm=25.0):
    """Regressão local em z: a linha dos vasos quase não curva, e o corte em que eles não aparecem segue os vizinhos. Sem vizinho que os mostre, segue o x esperado.
    Poucos cortes longe da reta dos outros pesam pouco: ali o caminho entrou num cálcio da cartilagem."""
    d = np.tile((z[:, None] - z[None]) * sp[0], 2)
    x = np.r_[x, espera]
    peso, longe_dela = np.exp(-.5 * (d / mm) ** 2) * np.r_[np.maximum(0, visto - PISO) ** 2, np.full(len(z), 3e-3)], 0
    for _ in range(4):
        w = peso / (1 + longe_dela ** 2)
        s0, s1, s2, a, b = w.sum(1), (w * d).sum(1), (w * d * d).sum(1), w @ x, (w * d) @ x
        reta, sobe = (s2 * a - s1 * b) / (s0 * s2 - s1 ** 2), (s0 * b - s1 * a) / (s0 * s2 - s1 ** 2)
        longe_dela = (x[None] - reta[:, None] - sobe[:, None] * d) * sp[2] / RETA_MM
    return reta


def trajeto(c, r, n):
    """Os pontos do caminho dos vasos, de baixo para cima, num volume em que a pleura foi posta sempre na mesma linha (y do volume = y + desl); q.fim é o corte da
    borda de cima da cartilagem n."""
    sp, nx, curva = c.sp, c.est.shape[2], max(0, r.larga - int(DESDE_MM / c.sp[0]))
    q = SimpleNamespace(desl=c.est.shape[1] // 2 - r.pleura, curva=curva)
    q.E, V, F = custos(c, q.desl, curva)
    numeros, reto = numerar(c), np.arange(len(r.espera)) < curva
    base, linha, peso, varia = 0, r.espera, .35, np.full(len(r.espera), VARIA_MM)
    for passada in range(4):
        z = slice(base, c.topo + 1)
        lado = (np.arange(nx)[None, None] - linha[z][:, None, None]) * sp[2]
        perde = peso * np.minimum((lado / varia[z][:, None, None]) ** 2, np.where(reto, LONGE, LONGE_NA_CURVA)[z][:, None, None])
        q.z, q.py, q.x = menor_caminho(F[z] + perde.astype(np.float32), ANDA + np.maximum(0, F[z] + 3), curva - base, int(DEITADA_MM / sp[1])).T
        q.z += base
        q.visto = V[q.z, q.py, q.x]
        q.cartilagens = cartilagens(c, numeros, q)
        q.fim, q.falta = onde_acaba(c, q.cartilagens, n)
        if passada and q.z[0] <= max(q.fim, 0):
            return q
        peso, varia = .6, np.where(reto, RETA_MM, CURVA_MM)

        antes, base = q.z, max(0, min(q.fim, c.topo - 1) - int(10 / sp[0]))
        todos = np.arange(len(linha))
        linha = np.where(todos >= antes[0], np.interp(todos, antes, linha_reta(antes, q.x, q.visto, r.espera[antes], sp)), r.espera)
    return q


def numerar(c):
    """Costelas e cartilagens, e o número da costela em cada voxel: ele cresce da ponta dela para dentro da cartilagem."""
    arcos = c.car | np.logical_or.reduce(list(c.costelas.values()))
    rot, dentro = np.zeros(arcos.shape, np.uint8), fechar(arcos, c.sp, 2.5) if arcos.any() else arcos
    for n, m in c.costelas.items():
        rot[m] = n
    while True:
        cresce = ndi.grey_dilation(rot, size=(3, 3, 3))
        novo = dentro & (rot == 0) & (cresce > 0)
        if not novo.any():
            return arcos, rot
        rot[novo] = cresce[novo]


def separar(a, b, grossa, sp):
    """Duas cartilagens que se tocam junto do esterno são uma mancha comprida: a divisa é onde ela afina."""
    if (b - a + 1) * sp[0] <= UMA_SO_MM:
        return [(a, b)]
    v = ndi.gaussian_filter1d(grossa[a:b + 1], 1.5 / sp[0], mode="nearest")[::-1]
    perto = int(15 / sp[0])
    for k in range(int(9 / sp[0]), len(v) - int(6 / sp[0])):
        if v[k] == v[max(0, k - 2):k + 3].min() and v[k] <= .7 * min(v[max(0, k - perto):k].max(), v[k + 1:k + perto].max()):
            return [(b - k + 1, b)] + separar(a, b - k - 1, grossa, sp)
    return [(a, b)]


def cartilagens(c, numeros, q):
    """{número: (corte de baixo, corte de cima)} das cartilagens na frente dos vasos, contadas de cima para baixo. O número das costelas só acerta o começo da conta."""
    sp, (arcos, rot) = c.sp, numeros
    eixo = np.interp(np.arange(len(arcos)), q.z, ndi.gaussian_filter1d(q.x.astype(float), 6 / sp[0], mode="nearest"))
    perto = np.abs(np.arange(arcos.shape[2])[None] - eixo[:, None]) * sp[2] <= 3.5
    cobre, grossa = (arcos.any(1) & perto).sum(1) / perto.sum(1), (arcos & perto[:, None]).sum((1, 2)) / perto.sum(1)
    tem = ndi.binary_opening(ndi.gaussian_filter1d(cobre, 1.0 / sp[0]) >= .5, iterations=max(1, int(round(2 / sp[0]))))
    p, k = ndi.label(tem[:c.topo + 1])
    achadas = [par for i in range(k, 0, -1) for par in separar(*map(int, np.flatnonzero(p == i)[[0, -1]]), grossa, sp)]
    votos = np.array([np.bincount(r_[:, x].ravel(), minlength=10)[1:] for r_, x in zip(rot, perto)])
    soma = [int(np.argmax(v)) + 1 - i for i, (a, b) in enumerate(achadas[:4], 1) if (v := votos[a:b + 1].sum(0)).any()]
    soma = min(soma, key=lambda s: (-soma.count(s), abs(s))) if soma else 0
    return {i + soma: par for i, par in enumerate(achadas, 1) if i + soma > 0}


def onde_acaba(c, cart, n):
    """O corte da borda de cima da cartilagem n e, se ela não apareceu, de onde ele foi tirado."""
    if n in cart:
        return cart[n][1], None
    k = min((i for i in cart if i in ALTURA_MM), key=lambda i: abs(i - n), default=None)
    if k is None:
        return (int(round(c.topo - ALTURA_MM[n] / c.sp[0])),
                f"nenhuma cartilagem apareceu na frente dos vasos: a peça acaba {ALTURA_MM[n]:.0f} mm abaixo do alto do esterno, com erro de até uns 25 mm")
    return (int(round(cart[k][1] - (ALTURA_MM[n] - ALTURA_MM[k]) / c.sp[0])),
            f"a {n}ª cartilagem não apareceu na frente dos vasos: a altura dela foi contada a partir da {k}ª, com erro de até uns {min(25, 10 * abs(n - k))} mm")


def fita_dos_vasos(c, r, q):
    """Por ponto do caminho e com fração de voxel: o y dos vasos, o meio e a meia largura (mm) entre o vaso mais de dentro e o mais de fora."""
    sp, (ny, nx) = c.sp, q.E.shape[1:]
    liso = lambda v: ndi.gaussian_filter1d(v, 4.5 / sp[0], axis=0, mode="nearest")
    dy, dx = (np.arange(-k, k + 1) for k in (int(np.ceil(4.5 / sp[1])), int(np.ceil(ALCANCE_MM[0] / sp[2]))))

    janela = liso(q.E[q.z[:, None, None], np.clip(q.py[:, None, None] + dy[:, None], 0, ny - 1), np.clip(q.x[:, None, None] + dx, 0, nx - 1)])

    altura = np.exp(-.5 * (dy[:, None] * sp[1] / 2.2) ** 2)
    w = np.clip(janela - PISO, 0, VISTO - PISO) * altura
    P, forca, meio, ao_lado = w.max(1), (janela * altura).max(1), len(dx) // 2, np.abs(dx) * sp[2]
    tem = forca > (PISO + VISTO) / 2
    for lado, ha in ((P[:, meio:], forca[:, meio:]), (P[:, meio::-1], forca[:, meio::-1])):
        vao = np.zeros(len(P))
        for coluna, v in zip(lado.T, ha.T):
            vao = np.where((v > (PISO + VISTO) / 2) & (vao <= np.where(v > NITIDO, VAO_MM[1], VAO_MM[0])), 0, vao + sp[2])
            coluna *= vao <= VAO_MM[0]

    junto = (tem & (P > 0))[:, (ao_lado > 2.5) & (ao_lado <= ALCANCE_MM[1])].any(1)
    par = np.logical_and.accumulate((q.z < r.larga - SEPARA_MM / sp[0]) | junto)
    P *= np.exp(-.5 * np.maximum(0, ao_lado - np.where(par, np.where(q.z < q.curva, *ALCANCE_MM), 1.5)[:, None]) ** 2)
    for lado in (-1, 1):
        P += .1 * np.maximum(0, 1 - np.abs(dx - lado * np.where(par, MEIA_MM, ABRE_MM[0])[:, None] / sp[2]))
    soma = np.cumsum(P, 1) / P.sum(1, keepdims=True)
    de_dentro, de_fora = (liso(q.x + np.array([np.interp(t, s, dx + .5) for s in soma])) for t in (PONTAS, 1 - PONTAS))
    y = liso(q.py + (w * dy[:, None]).sum((1, 2)) / (w.sum((1, 2)) + .1))
    return y - q.desl[q.z], (de_dentro + de_fora) / 2, np.clip((de_fora - de_dentro) / 2 * sp[2], *ABRE_MM)


def ate_a_fita(forma, sp, z, y, x, h):
    """Distância em mm de cada voxel à fita, com fração de voxel: arredondada, o contorno tremeria de um corte para o outro."""
    nz, ny, nx = forma
    perto = int(np.ceil((RAIO_MM + 4) / sp[0]))
    Y, X = np.arange(ny)[:, None] * sp[1], np.arange(nx)[None] * sp[2]
    d = np.full(forma, 1e6, np.float32)
    for zz, yy, xx, hh in zip(z, y, x, h):
        no_plano = (Y - yy * sp[1]) ** 2 + np.maximum(0, np.abs(X - xx * sp[2]) - hh) ** 2
        for k in range(max(0, zz - perto), min(nz, zz + perto + 1)):
            d[k] = np.minimum(d[k], no_plano + ((k - zz) * sp[0]) ** 2)
    return np.sqrt(d)


def ate_as_faces(c, y, larga, ar):
    """Quantos mm faltam, de cada voxel às faces lisas da frente (cartilagem, osso ou músculo) e de trás (a pleura).
    y: por corte, o ponto dos vasos mais à frente e o mais atrás."""
    sp = c.sp
    a_frente, atras = ((np.arange(c.hu.shape[1])[None, :, None] - v[:, None, None]) * sp[1] for v in y)
    carne = ndi.gaussian_filter(c.hu, .8 / sp) > HU_CARNE
    carne[max(0, larga + 1):] = False
    falta = np.full(c.hu.shape, np.inf, np.float32)
    for m, d, menos in ((c.osso | c.car | c.maior | carne, a_frente, ENTRA_MM), (ar, -atras, 0)):

        ate = np.clip(np.where(m & (d >= menos), d - sp[1] / 2, 99).min(1), menos, 1.4 * RAIO_MM)
        falta = np.minimum(falta, ndi.gaussian_filter(ate, (ONDA_MM / sp[0], ONDA_MM / sp[2]), mode="nearest")[:, None] - d)
    return falta


def em_volta(c, z, y, x, h, larga):
    """5 mm em volta da fita, até a pleura e a parede do tórax."""
    sp = c.sp
    lim = lambda v, k, mm: slice(int(max(0, v.min() - mm / sp[k])), int(min(c.est.shape[k], v.max() + mm / sp[k] + 2)))
    cx = (lim(z, 0, 12), lim(y, 1, 14), lim(x, 2, 18))
    p = SimpleNamespace(sp=sp, **{k: getattr(c, k)[cx] for k in ("est", "car", "maior", "osso", "pulmao", "hu", "veia", "arteria")})
    z0, y0, x0 = (s.start for s in cx)
    d = ate_a_fita(p.est.shape, sp, z - z0, y - y0, x - x0, h)
    ar = ligado(p.pulmao | (p.hu < HU_PLEURA), p.pulmao)
    cortes = np.arange(z[0], z[-1] + 1)
    y = [np.interp(np.arange(len(p.est)) + z0, cortes, conta(y, z, cortes)) - y0 for conta in (ndi.maximum, ndi.minimum)]
    f = np.minimum(RAIO_MM - d, ate_as_faces(p, y, larga - z0, ar))
    fora_dela = (p.osso, ar, p.maior, p.arteria, longe(p.veia, sp) > VEIA_MM)
    for m in fora_dela:
        if m.any():
            f = np.minimum(f, longe(~m, sp) - longe(m, sp))
    m = ndi.gaussian_filter(f, LISO_MM / sp) > LIMIAR
    m = ((ndi.uniform_filter(m.astype(np.float32), 3) > .5) | (d <= MIOLO_MM)) & ~np.logical_or.reduce(fora_dela)
    m |= np.stack([ndi.binary_fill_holes(k) for k in m]) & ~p.osso & ~p.maior & ~p.arteria
    m[int(z[-1]) + 1 - z0:] = False
    fora = np.zeros(c.est.shape, bool)
    fora[cx] = maior_peca(sem_ilhas(m, .35)) if m.any() else m
    return fora


def mamaria_interna(L, notas, fim="quinta"):
    """A máscara da mamária interna no recorte de L; em notas, os marcos usados e o que faltou. fim: "quinta" ou "quarta", a cartilagem em que ela acaba."""
    fora = np.zeros(L.mapa.shape, bool)
    c = preparar(L, notas)
    r = c and referencias(c)
    if r is None:
        notas["vazio"] = "sem esterno"
        return fora[L.cx]
    z0 = c.J[0].start
    q = trajeto(c, r, FIM[fim])
    acaba = min(max(q.fim, q.z[0]), c.topo - 1)
    if q.falta:
        notas["embaixo"] = q.falta
    if q.fim + z0 < 0:
        notas["embaixo"] = f"a TC acaba antes da {FIM[fim]}ª cartilagem: a peça vai até o primeiro corte"
    fita = fita_dos_vasos(c, r, q)
    z, y, x, h = (v[q.z >= acaba] for v in (q.z, *fita))
    fora[c.J] = m = em_volta(c, z, y, x, h, r.larga)
    corpo, visto = z < r.larga, ndi.maximum(q.visto, q.z, np.arange(acaba, c.topo + 1)) >= VISTO
    perto, vistos = float(np.median(((x - r.borda[z]) * c.sp[2])[corpo if corpo.any() else slice(None)])), float(visto.mean())
    sumidos = [(t.start + acaba + z0, t.stop - 1 + acaba + z0) for (t,) in ndi.find_objects(ndi.label(~visto)[0]) if (t.stop - t.start) * c.sp[0] >= SOME_MM]
    if vistos < QUASE_NADA:
        notas["vasos"] = f"só aparecem em {100 * vistos:.0f}% dos cortes: no resto o trajeto é suposto, a uns {perto:.0f} mm da borda do esterno"
    elif sumidos:
        notas["vasos"] = "não aparecem nos cortes " + ", ".join(f"{a} a {b}" for a, b in sumidos) + ": ali o trajeto é suposto, na linha dos cortes vizinhos"
    if c.sem_clavicula and 1 not in q.cartilagens:
        notas["parede"] = "sem a clavícula e sem a 1ª cartilagem: a parede pode ter sido operada; confira antes de usar este lado"
    altos = np.flatnonzero(m.any((1, 2)))
    notas["cortes"] = dict(base=int(altos[0]) + z0 if len(altos) else None, topo=c.topo + z0, fim=q.fim + z0)
    notas["cartilagens"] = {str(k): [a + z0, b + z0] for k, (a, b) in q.cartilagens.items() if k <= 6}
    notas["vasos vistos"] = round(vistos, 2)
    notas["da borda do esterno aos vasos, mm"] = round(perto, 1)
    return fora[L.cx]
