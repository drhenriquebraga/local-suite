"""Medida de cada nódulo pulmonar, posição no pulmão, vasos próximos e o quadro em volta dele.

Eixos das matrizes: [z, y, x]. Posições em mm no referencial do paciente (LPS).
GUARDA: linha, coluna e corte não dizem lado nem frente. Direita, esquerda, frente, trás, ápice e base só saem do índice
já levado ao referencial do paciente pela direção da série.
"""
import math

QUADRO_MM, QUADRO_PX = 100.0, 640
JANELA = (-600.0, 1500.0)
SUPERFICIE_MAX_MM = 30.0
MICRONODULO_MM = 3.0
PULMAO_PASSO_MM = 4.0
SEM_PULMAO = "Sem máscara dos pulmões nem dos lobos em volta do nódulo."
SO_O_OUTRO_PULMAO = "Só um pulmão foi segmentado, e o nódulo está longe dele."

NODULO, ARTERIA, VEIA = 1, 2, 3
CORES = {NODULO: (255, 189, 60), ARTERIA: (232, 82, 83), VEIA: (90, 150, 245)}
LOBOS = ("lung_upper_lobe_right", "lung_middle_lobe_right", "lung_lower_lobe_right",
         "lung_upper_lobe_left", "lung_lower_lobe_left")


def _anel_do_plano(m):
    """Maior contorno do corte em subpixel, em (x, y) de índice contínuo, sem o degrau dos pixels."""
    import numpy as np
    from scipy import ndimage
    from skimage.measure import find_contours
    from radai_anel import mais_liso
    try:
        liso = next(iter(mais_liso(m)), None)
    except np.linalg.LinAlgError:
        liso = None
    if liso is not None:
        return liso
    p = np.pad(m.astype(np.float32), 3)
    aneis = find_contours(ndimage.gaussian_filter(p, .6), .5) or find_contours(p, .5)
    if not aneis:
        return None
    def area(a):
        return abs(float(np.dot(a[:, 0], np.roll(a[:, 1], -1)) - np.dot(np.roll(a[:, 0], -1), a[:, 1]))) / 2
    a = max(aneis, key=area)
    return a[:, ::-1] - 3


def eixos(pontos):
    """Eixo longo e o maior eixo perpendicular a ele, em mm, de um contorno (x, y) em mm."""
    import numpy as np
    from scipy.spatial import ConvexHull, QhullError
    from scipy.spatial.distance import cdist
    try:
        h = pontos[ConvexHull(pontos).vertices]
    except (QhullError, ValueError):
        h = pontos
    d = cdist(h, h)
    i, j = np.unravel_index(int(d.argmax()), d.shape)
    longo = float(d[i, j])
    if longo <= 0:
        return 0.0, 0.0
    u = (h[j] - h[i]) / longo
    s, t = pontos @ u, pontos @ np.array([-u[1], u[0]])
    s2, t2 = np.roll(s, -1), np.roll(t, -1)
    curto = 0.0
    for v in np.linspace(s.min(), s.max(), 66)[1:-1]:
        k = (s <= v) != (s2 <= v)
        cortes = np.sort(t[k] + (v - s[k]) / (s2[k] - s[k]) * (t2[k] - t[k]))
        if len(cortes) > 1:
            curto = max(curto, float((cortes[1::2] - cortes[:len(cortes) // 2 * 2:2]).max()))
    return longo, curto


def _passo(sp):
    return [max(1, int(round(PULMAO_PASSO_MM / s))) for s in sp]


def lobos_das_mascaras(masks, sp):
    """Os lobos já segmentados em um só mapa reduzido, de 1 a 5 na ordem de LOBOS. None quando não há nenhum."""
    import numpy as np
    corte, mapa = tuple(slice(p // 2, None, p) for p in _passo(sp)), None
    for i, k in enumerate(LOBOS, 1):
        if k in (masks or {}):
            m = np.asarray(masks[k])[corte] > 0
            mapa = np.zeros(m.shape, np.uint8) if mapa is None else mapa
            mapa[m] = i
    return mapa if mapa is not None and mapa.any() else None


def lobos_do_recorte(arquivos, rotulos, forma, sp, caixa=None):
    """Os lobos que a rede de nódulos já separou para achar o pulmão, no mesmo mapa reduzido da série inteira."""
    import numpy as np
    ini = [int(lo) for lo, _ in caixa["zyx"]] if caixa else [0, 0, 0]
    fim = [int(hi) for _, hi in caixa["zyx"]] if caixa else list(forma)
    troca = np.zeros(256, np.uint8)
    for numero, nome in rotulos.items():
        if nome in LOBOS:
            troca[int(numero)] = LOBOS.index(nome) + 1
    for arquivo in arquivos:
        a = np.load(str(arquivo), mmap_mode="r", allow_pickle=False)
        if a.dtype != np.uint8 or list(a.shape[::-1]) != [f - i for i, f in zip(ini, fim)]:
            continue
        idx = [np.arange(p // 2, n, p) for p, n in zip(_passo(sp), forma)]
        dentro = [(k >= i) & (k < f) for k, i, f in zip(idx, ini, fim)]
        z, y, x = (k[d] - i for k, d, i in zip(idx, dentro, ini))
        mapa = np.zeros([len(k) for k in idx], np.uint8)
        mapa[np.ix_(*dentro)] = troca[np.asarray(a[np.ix_(x, y, z)]).transpose(2, 1, 0)]
        if mapa.any():
            return mapa
    return None


def _lados(pulmoes, lobos, hu, sp, ex):
    """Máscaras reduzidas do pulmão direito e do esquerdo, e o passo da redução."""
    import numpy as np
    passo = _passo(sp)
    if lobos is not None:
        return (lobos > 0) & (lobos < 4), lobos > 3, passo
    if pulmoes is None or not np.any(pulmoes):
        return None, None, passo
    corte = tuple(slice(p // 2, None, p) for p in passo)
    r, corpo = np.asarray(pulmoes[corte], bool), np.asarray(hu[corte]) > -300
    return (*_separar(r, corpo, passo, sp, ex), passo)


def _separar(r, corpo, passo, sp, ex):
    """O pulmão direito e o esquerdo de uma máscara única, pela posição no eixo direita-esquerda do paciente."""
    import numpy as np
    from scipy import ndimage

    anda = ex.giro[0] * [p * s for p, s in zip(passo, sp)]
    lab, n = ndimage.label(r)
    if n > 1:
        tam = np.bincount(lab.ravel())[1:]
        maiores = [int(i) + 1 for i in np.argsort(-tam)[:2]]
        if tam[maiores[1] - 1] > .15 * tam[maiores[0] - 1]:
            c = [float(np.dot(anda, ndimage.center_of_mass(lab == i))) for i in maiores]
            a, b = (maiores[0], maiores[1]) if c[0] < c[1] else (maiores[1], maiores[0])
            if abs(c[0] - c[1]) > 60:
                mais_perto = ndimage.distance_transform_edt((lab != a) & (lab != b), return_distances=False, return_indices=True)
                dono = lab[tuple(mais_perto)]
                return r & (dono == a), r & (dono == b)

    fatia = float(np.abs(anda).max())
    onde = sum(a * k for a, k in zip(anda, np.ogrid[tuple(slice(n) for n in r.shape)])) / fatia
    canto = float(onde.min())
    onde = np.rint(onde - canto).astype(int)
    centro = ndimage.center_of_mass(corpo) if corpo.any() else [(n - 1) / 2 for n in r.shape]
    meio = float(np.dot(anda, centro)) / fatia - canto
    perfil = np.bincount(onde[r], minlength=int(onde.max()) + 1).astype(float)
    x = np.arange(len(perfil))
    antes = perfil[x < meio].sum() / max(perfil.sum(), 1)
    if antes > .8 or antes < .2:
        vazio = np.zeros_like(r)
        return (r, vazio) if antes > .8 else (vazio, r)
    vao = max(2, int(round(30 / fatia)))
    perto = np.abs(x - meio) <= vao
    linha = int(x[perto][np.argmin(perfil[perto])])
    return r & (onde < linha), r & (onde >= linha)


class Eixos:
    """Orientação da série: leva índice do corte para mm do paciente e para a imagem com a direita do paciente à esquerda."""

    def __init__(self, ref):
        import numpy as np
        self.ref = ref
        d = np.asarray(ref.GetDirection(), float).reshape(3, 3)
        self.sp = np.asarray(ref.GetSpacing(), float)
        self.plano = d[:2, :2] * self.sp[:2]
        self.giro = d[:, ::-1]

    def lps(self, zyx):
        return [float(v) for v in self.ref.TransformContinuousIndexToPhysicalPoint([float(v) for v in zyx[::-1]])]

    def vista(self, centro_xy, lado_mm, px):
        """Matriz 2x3 que leva (x, y) do corte ao pixel de um quadro de px por px, com lado_mm de lado."""
        import numpy as np
        m = self.plano * (px / lado_mm)
        return np.c_[m, (px - 1) / 2 - m @ np.asarray(centro_xy, float)]


def _dez(v, casas=1):
    return round(float(v), casas)


def sem_micronodulos(rotulos, espacamento, nodulo=2, pulmao=1):
    """Rótulos da rede sem os pontos menores que 3 mm, que voltam a ser pulmão, e quantos nódulos ficam e saem.

    GUARDA: abaixo de 3 mm de diâmetro equivalente o ponto tem poucos voxels e não se mede. Quem chama diz quantos saíram.
    """
    import numpy as np
    from radai_lung_vasos import nodulos_da_mascara
    minimo = math.pi / 6 * MICRONODULO_MM ** 3 / float(np.prod(espacamento))
    lista = nodulos_da_mascara(np.asarray(rotulos) == nodulo)
    fora = [(caixa, m) for _, caixa, m in lista if m.sum() < minimo]
    if fora:
        rotulos = np.array(rotulos)
        for caixa, m in fora:
            rotulos[caixa][m] = pulmao
    return rotulos, len(lista) - len(fora), len(fora)


def _vizinho(v, ex):
    saida = dict(distancia_mm=_dez(v["distancia_mm"]), calibre_mm=_dez(v["calibre_mm"]), contato=bool(v["contato"]))
    if "ponto_zyx" in v:
        saida["ponto_lps_mm"] = [_dez(k) for k in ex.lps(v["ponto_zyx"])]
    return saida


def medir(nod, hu, ref, pulmoes=None, lobos=None, vasos=(), lados=None):
    """Um item por nódulo, do maior para o menor, com medidas, posição no pulmão e vasos próximos."""
    import numpy as np
    from scipy import ndimage
    from radai_lung_vasos import nodulos_da_mascara
    ex = Eixos(ref)
    sp = tuple(float(v) for v in ref.GetSpacing()[::-1])
    lados = lados or _lados(pulmoes, lobos, hu, sp, ex)
    itens, aneis = [], []
    for centro, caixa, m in nodulos_da_mascara(nod):
        planos = []
        for k in range(m.shape[0]):
            a = _anel_do_plano(m[k]) if m[k].any() else None
            if a is None:
                continue
            a = a + [caixa[2].start, caixa[1].start]
            aneis.append((k + caixa[0].start, a, len(itens)))
            planos.append((*eixos(a * [sp[2], sp[1]]), int(m[k].sum()), k + caixa[0].start))
        longo, curto, _, corte = max(planos or [(0.0, 0.0, 0, int(round(centro[0])))], key=lambda p: (round(p[0], 1), p[2]))
        plano = m[corte - caixa[0].start]
        meio = np.argwhere(plano).mean(0) + [caixa[1].start, caixa[2].start]
        lps = ex.lps(centro)
        item = dict(volume_mm3=_dez(m.sum() * np.prod(sp)), eixo_longo_mm=_dez(longo), eixo_curto_mm=_dez(curto),
                    extensao_xyz_mm=[_dez(n * s) for n, s in zip(m.shape[::-1], sp[::-1])],
                    hu_medio=int(round(float(np.asarray(hu[caixa])[m].mean()))),
                    centro_lps_mm=[_dez(v) for v in lps], indice_zyx=[_dez(v, 2) for v in centro],
                    caixa_zyx=[[int(c.start), int(c.stop)] for c in caixa],
                    corte=int(corte), centro_no_corte=[_dez(meio[1], 2), _dez(meio[0], 2)],
                    lado="", lobo="", cissura=False, posicao=None, indeterminado="", superficie_mm=None, vasos=False, arteria=None, veia=None)
        _localizar(item, centro, caixa, m, nod, pulmoes, lobos, lados, ex, sp)
        perto = min(vasos, key=lambda v: sum(((a - b) * s) ** 2 for a, b, s in zip(v["centro"], centro, sp)), default=None)
        if perto and sum(((a - b) * s) ** 2 for a, b, s in zip(perto["centro"], centro, sp)) < 9:
            item["vasos"] = True
            for nome in ("arteria", "veia"):
                v = perto.get(nome)
                if v:
                    item[nome] = _vizinho(v, ex)
            # GUARDA: a chave só existe para quem mandou via aérea; o arquivo do motor por comando não a tem.
            if "via_aerea" in perto:
                item["via_aerea"] = perto["via_aerea"] and _vizinho(perto["via_aerea"], ex)
        itens.append(item)
    ordem = sorted(range(len(itens)), key=lambda i: -itens[i]["volume_mm3"])
    novo = {velho: i for i, velho in enumerate(ordem)}
    for i, velho in enumerate(ordem):
        itens[velho]["id"] = "N%d" % (i + 1)
    return [itens[i] for i in ordem], [(z, a, novo[n]) for z, a, n in aneis]


def _localizar(item, centro, caixa, m, nod, pulmoes, lobos, lados, ex, sp):
    """Lado, lobo, posição relativa no pulmão e distância até a superfície pulmonar.

    Sem suporte para o lado, ele e a posição ficam vazios e `indeterminado` diz o motivo. O centro em mm sai sempre.
    """
    import numpy as np
    from scipy import ndimage
    from scipy.spatial import cKDTree
    direito, esquerdo, passo = lados
    if lobos is not None:

        ini = [max(0, int((c.start * s - 14) / (p * s))) for c, s, p in zip(caixa, sp, passo)]
        viz = tuple(slice(i, int((c.stop * s + 14) / (p * s)) + 2) for i, c, s, p in zip(ini, caixa, sp, passo))
        q = np.argwhere(lobos[viz])
        if len(q):
            votos = np.zeros(len(LOBOS) + 1)
            onde = ((q + ini) * passo + [p // 2 for p in passo]) * sp
            d = cKDTree((np.argwhere(m) + [c.start for c in caixa]) * sp).query(onde)[0]
            np.add.at(votos, lobos[viz][tuple(q.T)], np.exp(-d / 4))
            ordem = np.argsort(-votos)
            item["lobo"] = LOBOS[ordem[0] - 1]
            item["lado"] = "direito" if ordem[0] < 4 else "esquerdo"
            item["cissura"] = bool(votos[ordem[1]] > .5 * votos[ordem[0]])
    if direito is None or not (direito.any() or esquerdo.any()):
        item["indeterminado"] = SEM_PULMAO
        return
    r = [(c - p // 2) / p for c, p in zip(centro, passo)]
    anda = [p * s for p, s in zip(passo, sp)]
    if not item["lado"]:
        dist = []
        for lado in (direito, esquerdo):
            q = np.argwhere(lado)
            dist.append(float(np.sqrt((((q - r) * anda) ** 2).sum(1).min())) if len(q) else np.inf)
        # GUARDA: com um pulmão só, o mais perto é sempre ele. O lado vale se o nódulo encosta nele.
        raio = math.hypot(*((c.stop - c.start) * s for c, s in zip(caixa, sp))) / 2
        if max(dist) == np.inf and min(dist) > raio + 2 * PULMAO_PASSO_MM:
            item["indeterminado"] = SO_O_OUTRO_PULMAO
            return
        item["lado"] = "direito" if dist[0] <= dist[1] else "esquerdo"
    q = np.argwhere(direito if item["lado"] == "direito" else esquerdo)
    if len(q):
        q, r = (q * anda) @ ex.giro.T, ex.giro @ np.multiply(r, anda)
        lo, hi = np.percentile(q, 1, axis=0), np.percentile(q, 99, axis=0)
        x, y, z = (float(np.clip((v - a) / max(b - a, PULMAO_PASSO_MM), 0, 1)) for v, a, b in zip(r, lo, hi))
        item["posicao"] = dict(apice_base=_dez(1 - z, 2), frente_tras=_dez(y, 2),
                               dentro_fora=_dez(1 - x if item["lado"] == "direito" else x, 2))
    if pulmoes is not None:
        folga = [int(math.ceil((SUPERFICIE_MAX_MM + 2) / s)) for s in sp]
        viz = tuple(slice(max(0, c.start - f), min(n, c.stop + f)) for c, f, n in zip(caixa, folga, nod.shape))
        ar = ndimage.binary_closing(np.pad(np.asarray(pulmoes[viz], bool) | nod[viz], 3), iterations=2)[3:-3, 3:-3, 3:-3]

        d = ndimage.distance_transform_edt(ar, sampling=sp) if not ar.all() else np.full(ar.shape, 99.0)
        daqui = tuple(slice(c.start - v.start, c.stop - v.start) for c, v in zip(caixa, viz))
        item["superficie_mm"] = _dez(max(0.0, min(float(d[daqui][m].min()) - min(sp), SUPERFICIE_MAX_MM)))


def _cinza(plano):
    import numpy as np
    c, w = JANELA
    return np.clip((np.asarray(plano, np.float32) - (c - w / 2)) * (255 / w), 0, 255).astype(np.uint8)


def riscar(imagem, aneis, matriz, espessura):
    """Desenha os contornos do corte sobre uma imagem em RGB, com a posição em fração de pixel."""
    import cv2
    import numpy as np
    for tipo in (VEIA, ARTERIA, NODULO):
        linhas = [np.round((np.c_[a, np.ones(len(a))] @ matriz.T) * 16).astype(np.int32)[:, None] for t, a in aneis if t == tipo]
        if linhas:
            cv2.polylines(imagem, linhas, True, CORES[tipo], espessura, cv2.LINE_AA, 4)
    return imagem


def quadro(plano, matriz, px):
    import cv2
    return cv2.warpAffine(_cinza(plano), matriz, (px, px), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def aneis_da_serie(aneis_nod, prontos):
    """{corte: [(tipo, pontos (x, y))]} dos nódulos e dos vasos."""
    from radai_lung_vasos import desempacotar
    por = {}
    for z, a, _ in aneis_nod:
        por.setdefault(int(z), []).append((NODULO, a))
    for nome, tipo in (("lung_arteries", ARTERIA), ("lung_veins", VEIA)):
        if nome in (prontos or {}):
            for z, a, _ in desempacotar(prontos[nome]):
                por.setdefault(int(z), []).append((tipo, a))
    return por
