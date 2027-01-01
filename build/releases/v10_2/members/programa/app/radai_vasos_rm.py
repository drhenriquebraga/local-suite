"""Vasos do encéfalo em volta de uma metástase, na T1 3D com contraste, por código.

Nenhum peso treinado aqui. A imagem vira milésimos da substância branca; as lesões saem dela; a medida de tubo em várias
espessuras acha os ramos, o esqueleto dá a linha central e o calibre vem da meia altura na seção. Seio venoso e vaso grosso
entram como região de brilho, porque a seção deles não é um círculo. Artéria e veia brilham igual: a saída é uma classe só.

Convenção dos volumes: [z, y, x]. Toda distância em mm. Saída: rascunho para revisão médica.
"""
import math

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from skimage.graph import MCP_Geometric
from skimage.morphology import skeletonize

import radai_lung_vasos as tubo
import radai_vasos

CORTE_MAX_MM = 1.5
BRANCA = 1000.0
PASSO = 0.5
LADO_MM, EM_VOLTA_MM = 60.0, 20.0
# GUARDA: sem esta sobra em volta do cubo, o vaso da beira perde fundo e escala; a entrega é recortada sem ela
FOLGA_MM = 5.0
ESCALAS = (0.6, 0.9, 1.3, 1.9, 2.7)
FUNDO_MM = 6.0
ALCANCE_MM = 30.0
# GUARDA: desvio do borrão de uma aquisição de 1 mm; abaixo de 2 mm de diâmetro é ele que manda no calibre
BORRAO_MM = 0.6
BEIRA_MAX = 0.5
TUBO_ALTO, TUBO_BAIXO = 105.0, 60.0
# GUARDA: frações do brilho do sangue acima da substância branca, não milésimos
ACIMA_ALTO, ACIMA_BAIXO, ACIMA_FORA = 0.20, 0.11, 0.45
PONTA_MIN, PONTA_LONGA = 0.19, 0.13
HALO_MM = 2.5
# GUARDA: a máscara do encéfalo para antes da veia da superfície e do seio; sem margem os dois somem
MARGEM_MM = 3.0
MARGEM_SEIO_MM = 7.0
TOCA_MM, PERTO_MIN = 0.75, 0.40
RAIO_GROSSO = 1.6
RAIO_ACHATADO, ACHATADO_MM = 0.8, 14.0
RAIO_MIN, RAIO_MAX = 0.45, 4.0
CALIBRE_MIN_MM = 3.0
JUNTO_MM = 2.5
CHEGA_MM = 6.0
ENTRA_MM = 1.5
VAO_MAX_MM = 8.0
PEDACO_MIN_MM = 3.0
RAMO_MIN_MM = 4.0
SOLTO_MIN_MM = 10.0
SAI_MM = 4.0
CAROCO_VEZES, CONFERIR_MM = 1.7, 3.0
CHAPA = 2.0
# GUARDA: fundo da seção acima disto é tecido que realça: mucosa, músculo, medula do osso, hipófise
TECIDO = 1080.0
# GUARDA: só o vaso fino pode brilhar pouco, porque o borrão o dilui. Largo e apagado é dura, córtex ou comissura
RAIO_CHEIO, CHEIO_MIN = 1.2, 0.46
ENCOSTA_MM = 0.75
BANDA_MM = 1.5
# GUARDA: vaso apagado perto da lesão só entra comprido; ruído e dobra do córtex dão pedaços curtos
PERTO_LESAO_MM, FRACO_MIN_MM = 9.5, 7.0
FRACO_ACIMA = 0.13
ATRAVESSA_MAX_MM, RENTE_MM = 40.0, 1.5
VASO, CHEGADA, PASSAGEM = 1, 2, 3
VIZ = np.ones((3, 3, 3), bool)


class SemVasos(ValueError):
    """Não dá para medir vaso nesta série. `codigo`: corte_grosso, encefalo_vazio, encefalo_invalido ou sem_contraste.

    `info` traz a escala do brilho quando ela pôde ser medida: sem vaso claro, a borda da lesão ainda usa a escala.
    """
    info = None

    def __init__(self, codigo, **medidas):
        super().__init__(codigo)
        self.codigo, self.medidas = codigo, medidas


def _modo(v):
    lo, hi = np.percentile(v, [5, 99])
    if not hi > lo:
        return float(lo)
    n, b = np.histogram(v, 160, (lo, hi))
    k = int(np.argmax(ndi.gaussian_filter1d(n.astype(float), 3)))
    return float((b[k] + b[k + 1]) / 2)


def _zero(x, encefalo):
    """O valor do ar, que não é zero em todo aparelho."""
    v = x[~encefalo]
    if v.size < 1000:
        return float(min(x.min(), 0))
    baixo = float(v.min())
    resto = v[v > baixo]
    # GUARDA: o preenchimento fora do campo pode ser muito mais escuro que o ar; ele não pode virar o zero
    if .2 * v.size < resto.size < .998 * v.size:
        ar = float(np.percentile(resto, 1))
        if ar - baixo > .15 * (float(np.median(x[encefalo])) - baixo):
            return ar
    return float(np.percentile(v, 1))


def escala(img, sp, encefalo, lesoes=None):
    """Zero, brilho da substância branca e variação lenta da bobina, medidos na série inteira.

    `lesoes` é a máscara de todas elas: o realce delas não prova que o sangue brilha.
    """
    sp = np.array(sp, float)
    if sp.max() > CORTE_MAX_MM + 1e-3:
        raise SemVasos("corte_grosso", corte_mm=round(float(sp.max()), 2))
    k = [max(1, int(round(2.0 / s))) for s in sp]
    pula = tuple(slice(None, None, i) for i in k)
    e, p = np.asarray(encefalo[pula], bool), sp * k
    if e.sum() * float(np.prod(p)) < 50_000:
        raise SemVasos("encefalo_vazio", encefalo_ml=round(float(e.sum() * np.prod(p)) / 1000, 1))
    # GUARDA: máscara que cobre a imagem toda leva pele, osso e ar para a escala do brilho, e a borda da lesão sai errada
    beira = np.concatenate([np.take(e, i, k).ravel() for k in range(3) for i in (0, -1)])
    if beira.mean() > BEIRA_MAX:
        raise SemVasos("encefalo_invalido", beira=round(float(beira.mean()), 2))
    x = np.asarray(img[pula], np.float32)
    zero = _zero(x, e)
    x = x - zero
    branca = _modo(x[e])
    if branca <= 0:
        raise SemVasos("sem_contraste")
    campo = np.ones(x.shape, np.float32)
    for baixo, alto in ((.72, 1.35), (.80, 1.22), (.87, 1.14), (.88, 1.13), (.88, 1.13)):
        r = x / (branca * campo)
        usa = e & (r > baixo) & (r < alto)
        # GUARDA: o peso mínimo deixa o campo como está longe do encéfalo, em vez de extrapolar o ruído
        a = ndi.gaussian_filter(usa.astype(np.float32), 22.0 / p) + 2e-3
        campo *= (ndi.gaussian_filter(np.where(usa, r, 0), 22.0 / p) + 2e-3) / a
        campo = np.clip(campo / float(np.median(campo[e])), .4, 2.5)
        branca = _modo((x / campo)[e])
    r = x * BRANCA / (branca * campo)
    medidas = _realce(r, e, p, None if lesoes is None else np.asarray(lesoes[pula], bool))
    info = dict(zero=zero, branca=branca, campo=campo, pula=k, bobina=np.percentile(campo[e], [2, 98]).round(2).tolist(), **medidas)
    if not medidas["realca"]:
        erro = SemVasos("sem_contraste", **medidas)
        erro.info = info
        raise erro
    return info


def _realce(r, e, p, lesoes=None):
    """O quanto os vasos brilham acima do encéfalo, por oitavo do volume: uma lesão grande não vale por eles."""
    perto = ndi.distance_transform_edt(~e, sampling=p) <= 3.0
    if lesoes is not None and lesoes.any():
        # GUARDA: com sangue escuro, várias metástases que realçam passariam por vasos
        perto &= ndi.distance_transform_edt(~lesoes, sampling=p) > 4.0
    claro = perto & (r > 1400)
    macico = ndi.binary_opening(claro, np.ones((3, 3, 3), bool))
    fino = claro & ~ndi.binary_dilation(macico, iterations=1)
    g = np.argwhere(e)
    meio = g.mean(0)
    k = np.indices(e.shape, np.int16)
    o = sum((k[i] > meio[i]).astype(np.int8) * (1 << i) for i in range(3))
    f = np.bincount(o[fino], minlength=8) / np.maximum(np.bincount(o[perto], minlength=8), 1) * 1000
    sangue = float(np.percentile(r[claro], 90)) if claro.sum() > 20 else 0.0
    return dict(vaso_por_mil=[round(float(v), 1) for v in np.sort(f)], sangue=round(sangue), realca=bool(np.median(f) >= 1.0))


def aplicar(img, info, corte=None):
    """Milésimos da substância branca no recorte pedido (fatias [z, y, x]), sem abrir a série inteira em memória."""
    corte = corte or tuple(slice(0, n) for n in img.shape)
    x = np.asarray(img[corte], np.float32) - np.float32(info["zero"])
    campo = info["campo"]
    z, y, w = (tubo._pesos_em(np.arange(c.start, c.stop) / k, m) for c, k, m in zip(corte, info["pula"], campo.shape))
    a = (z @ campo.reshape(campo.shape[0], -1)).reshape((len(z),) + campo.shape[1:])
    for i in range(len(z)):
        x[i] *= np.float32(BRANCA / info["branca"]) / ((y @ a[i]) @ w.T)
    return x


def brilho(img, sp, encefalo):
    """A série inteira em milésimos da substância branca e as medidas usadas. Recusa com `SemVasos`."""
    info = escala(img, sp, encefalo)
    return aplicar(img, info), info


def _assinada(m, sp, alcance=ALCANCE_MM):
    """Distância com sinal até a borda da máscara, medida só até `alcance` mm dela e presa nesse valor."""
    sp = (sp,) * 3 if np.isscalar(sp) else sp
    sd = np.full(m.shape, alcance, np.float32)
    s = radai_vasos.caixa(m, sp, alcance)
    if s is not None:
        sd[s] = np.clip(radai_vasos.assinada(m[s], sp), -alcance, alcance)
    return sd


class Grade:
    """Grade fina de passo igual nos três eixos sobre o mesmo cubo da série. Origem em mm: centro do primeiro voxel dela."""

    def __init__(self, forma, sp, passo=PASSO):
        self.forma0, self.sp0 = tuple(int(n) for n in forma), np.array(sp, float)
        lado = self.sp0 * np.array(self.forma0)
        self.forma = tuple(int(max(4, round(v / passo))) for v in lado)
        self.sp = lado / np.array(self.forma)
        self.passo = float(self.sp.mean())

    def imagem(self, a):
        return tubo.reamostrar(a, self.forma, cubica=True)

    def sinal(self, m, alcance=ALCANCE_MM):
        """Distância com sinal até a borda de uma máscara da série, presa em `alcance` mm."""
        return tubo.reamostrar(_assinada(m, self.sp0, alcance), self.forma)

    def mm(self, indices):
        return (np.asarray(indices, float) + .5) * self.sp - .5 * self.sp0

    def indice(self, mm):
        return (np.asarray(mm, float) + .5 * self.sp0) / self.sp - .5


def cubo(lesao, sp, folga_mm=0.0):
    """Fatias [z, y, x] do cubo da lesão: 60 mm no centro dela, ou a caixa dela mais 20 mm de cada lado, o maior."""
    s = ndi.find_objects(np.asarray(lesao, bool).astype(np.uint8))
    if not s:
        raise ValueError("lesao_vazia")
    return em_volta(s[0], sp, lesao.shape, folga_mm)


def em_volta(caixa, sp, forma, folga_mm=0.0, lado_mm=None, volta_mm=None):
    """O mesmo cubo de `cubo`, a partir da caixa da lesão (fatias) e da forma da série."""
    lado_mm, volta_mm = LADO_MM if lado_mm is None else lado_mm, EM_VOLTA_MM if volta_mm is None else volta_mm
    saida = []
    for x, q, n in zip(caixa, sp, forma):
        meio, r = (x.start + x.stop) / 2, max(lado_mm / 2, (x.stop - x.start) * q / 2 + volta_mm) + folga_mm
        saida.append(slice(max(0, int(round(meio - r / q))), min(n, int(round(meio + r / q)))))
    return tuple(saida)


def _fundo(h, comum, p):
    """Brilho do tecido em volta de cada ponto, num raio perto de 6 mm."""
    f = tuple(max(4, n // 4) for n in h.shape)
    s = max(1.0, FUNDO_MM / p / 4)
    a, b = (ndi.gaussian_filter(tubo.reamostrar(ndi.uniform_filter(v, 4), f), s)
            for v in (comum.astype(np.float32), np.where(comum, h, 0).astype(np.float32)))
    m = float(np.median(h[comum])) if comum.any() else BRANCA
    return tubo.reamostrar(np.where(a > .02, b / np.maximum(a, 1e-3), m), h.shape)


def _fora_do_encefalo(m, g):
    """Distância até a máscara do encéfalo, em mm; -1 dentro. A cada dois pixels no plano, que é o que ela precisa."""
    if m.all():
        return np.full(g.forma, -1.0, np.float32)
    a = m[:, ::2, ::2]
    sp = g.sp0 * (1, 2, 2)
    d = np.where(a, -1.0, radai_vasos.distancia(a, sp) - .5 * float(sp[1])).astype(np.float32)
    return tubo.reamostrar(np.minimum(d, 12.0), g.forma)


def _corpo(h, fundo, sd_les, p):
    """A lesão e o realce maciço que continua dela: a máscara da rede pode parar antes da borda."""
    n = sd_les <= 0
    corpo = n.copy()
    if not n.any():
        return corpo
    s = radai_vasos.caixa(n, (p,) * 3, HALO_MM + 3)
    v = n[s]
    claro = (h[s] - fundo[s] > 200) & (sd_les[s] <= HALO_MM)
    grosso = ndi.binary_opening(claro | v, tubo.bola(1.5 / p)) | v
    lab, _ = ndi.label(grosso, VIZ)
    fica = np.unique(lab[v])
    corpo[s] = np.isin(lab, fica[fica > 0])
    return corpo


def ruido_de(h, comum, p):
    """Desvio do ruído no tecido comum da grade fina."""
    return 1.4826 * float(np.median(np.abs((h - ndi.gaussian_filter(h, .8 / p))[comum]))) if comum.any() else 0.0


def medir(h_cubo, sp, lesoes, encefalo, passo=PASSO, sangue=2000.0):
    """Grade fina, fundo local, ruído e medida de tubo com as lesões (todas as do cubo) tiradas antes.

    `h_cubo` em milésimos da substância branca; `sangue` é o brilho do vaso cheio, de `escala`.
    """
    g = Grade(h_cubo.shape, sp, passo)
    p = g.passo
    h = g.imagem(h_cubo)
    sd_les, sd_enc = g.sinal(np.asarray(lesoes, bool), 10.0), _fora_do_encefalo(np.asarray(encefalo, bool), g)
    dentro = sd_enc <= 0
    comum = dentro & (sd_les > 2.5) & (h > 550) & (h < 1300)
    fundo = _fundo(h, comum, p)
    ruido = ruido_de(h, comum, p)
    corpo = _corpo(h, fundo, sd_les, p)
    # GUARDA: a borda da lesão responde como uma casca de vasos se ela ficar na imagem
    tampa = ndi.binary_dilation(corpo, iterations=max(1, int(round(.75 / p))))
    t, esc = tubo.tubos(np.where(tampa, fundo, h), p, ESCALAS)
    resto = float(np.percentile(t[comum], 90)) if comum.any() else 0.0
    alto, baixo = max(TUBO_ALTO, 2.6 * resto), max(TUBO_BAIXO, 1.35 * resto)
    return dict(g=g, h=h, fundo=fundo, t=t, escala=esc, corpo=corpo, tampa=tampa, sd_les=sd_les, sd_enc=sd_enc, alto=alto, baixo=baixo,
                sangue=float(max(sangue, 1500.0)), info=dict(passo_mm=round(p, 3), ruido=round(ruido, 1), alto=round(alto), baixo=round(baixo)))


def _grossos(m):
    """Seio e vaso grosso: região clara, da altura do sangue, onde cabe uma bola de RAIO_GROSSO. Devolve região e nível da parede."""
    g, h, p = m["g"], m["h"], m["g"].passo
    forca = m["sangue"] - BRANCA
    lisa = ndi.gaussian_filter(h, .5 / p)
    pico = ndi.maximum_filter(lisa, int(2 * round(2.5 / p) + 1))
    nivel = np.maximum(.5 * (np.minimum(pico, 1.8 * m["sangue"]) + m["fundo"]), BRANCA + .35 * forca)
    todo = (h >= nivel) & (m["sd_enc"] <= MARGEM_SEIO_MM)
    claro = todo & ~m["tampa"]
    sai = np.zeros(h.shape, bool)
    s = radai_vasos.caixa(ndi.binary_erosion(claro, iterations=2), (p,) * 3, 5.0)
    if s is None:
        return sai, nivel
    claro, enc = claro[s], m["sd_enc"][s]
    fundura = ndi.distance_transform_edt(claro, sampling=g.sp) - .5 * p
    lab, n = ndi.label(fundura >= RAIO_GROSSO, VIZ)
    if not n:
        return sai, nivel
    k = np.arange(1, n + 1)
    beira = ndi.mean(enc <= MARGEM_MM, lab, k)
    bom = np.r_[False, (ndi.mean(lisa[s], lab, k) >= BRANCA + .62 * forca) & (beira >= .1)]
    longe = ndi.distance_transform_edt(~bom[lab], sampling=g.sp)
    r = claro & (longe <= RAIO_GROSSO + .75 * p)
    if r.any():
        # GUARDA: a ponta do seio se achata e a bola não cabe nela; sem isto ela some
        fino = (fundura >= RAIO_ACHATADO) & (longe <= ACHATADO_MM) & (lisa[s] >= BRANCA + .7 * forca)
        lab, _ = ndi.label(fino | r, VIZ)
        r = claro & (ndi.binary_dilation(np.isin(lab, np.unique(lab[r])), tubo.bola((RAIO_ACHATADO + .5 * p) / p)) | r)
        r = _junto_do_encefalo(r, enc)
    # GUARDA: junto da lesão a tampa come o vaso; ele volta até um pouco dentro dela, e `campo` corta na borda
    volta = todo[s] & (m["tampa"][s] | r) & (m["sd_les"][s] > -ENTRA_MM)
    sai[s] = ndi.binary_dilation(r, VIZ, iterations=int(round(HALO_MM / p)), mask=volta) | r if r.any() else r
    return sai, nivel


def _junto_do_encefalo(r, enc):
    """Só as regiões que encostam no encéfalo e têm boa parte perto dele.

    GUARDA: onde o osso é fino, couro cabeludo, medula do osso e gordura da órbita ficam a menos de MARGEM_SEIO_MM e brilham como
    sangue. O seio encosta na máscara do encéfalo; eles ficam do outro lado do osso.
    """
    lab, _ = ndi.label(r, VIZ)
    r = r.copy()
    for i, s in enumerate(ndi.find_objects(lab), 1):
        q = lab[s] == i
        d = enc[s][q]
        if np.percentile(d, 5) > TOCA_MM or (d <= MARGEM_MM).mean() < PERTO_MIN:
            r[s] &= ~q
    return r


def _parede(gr, sd, nivel, h, p):
    """Distância com sinal até a parede da região grossa, com a fração do voxel tirada do brilho."""
    s = radai_vasos.caixa(gr, (p,) * 3, 1.0)
    if s is None:
        return sd
    falta = nivel[s] - h[s]
    d = falta / np.maximum(ndi.gaussian_gradient_magnitude(h[s], .5 / p) / p, 200.0)
    # GUARDA: onde a região foi cortada, e não terminou por falta de brilho, vale a borda do corte
    usa = (np.abs(sd[s]) < .75 * p) & ((falta > 0) != gr[s])
    sd[s] = ndi.gaussian_filter(np.where(usa, np.clip(d, -p, p), sd[s]), .3 / p)
    return sd


def _tirar_carocos(gr, esq, m):
    """A região grossa e redonda que não é o alargamento de um vaso pode ser uma metástase que a rede não marcou.

    Ela sai da região e do esqueleto e volta na lista para conferir. Vaso fino encostado não a salva: o vaso que continua num
    alargamento tem calibre parecido com o dele.
    """
    g, p = m["g"], m["g"].passo
    raio = m["escala"] * math.sqrt(2)
    lab, n = ndi.label(gr, VIZ)
    fora = []
    for i, s in enumerate(ndi.find_objects(lab), 1):
        q = np.argwhere(lab[s] == i) * p
        eixos = np.sqrt(np.maximum(np.linalg.eigvalsh(np.cov(q.T) + 1e-6 * np.eye(3)), 1e-6)) if len(q) > 3 else np.ones(3)
        beira = any(x.start == 0 or x.stop == w for x, w in zip(s, gr.shape))
        if eixos[2] >= 2.0 * eixos[1] or 4 * eixos[2] >= 14 or beira:
            continue
        folga = int(math.ceil(SAI_MM / p)) + 2
        c = tuple(slice(max(0, x.start - folga), x.stop + folga) for x in s)
        d = ndi.distance_transform_edt(lab[c] != i) * p
        centro = g.mm(np.argwhere(lab[s] == i).mean(0) + [x.start for x in s])
        no_encefalo = float(_ler(m["sd_enc"], g, centro[None])[0]) <= 0
        largo = float(ndi.distance_transform_edt(np.pad(lab[s] == i, 1)).max()) * p
        ramos, k = ndi.label(esq[c] & (d > 0), VIZ)
        if k:
            q = np.arange(1, k + 1)
            sai = (ndi.minimum(d, ramos, q) <= 1.5) & (ndi.maximum(d, ramos, q) >= SAI_MM)
            fino = CAROCO_VEZES * float(np.max(ndi.median(raio[c], ramos, q[sai]))) if sai.any() else 0
            if sai.sum() >= 2 and (not no_encefalo or largo < max(fino, CONFERIR_MM / 2)):
                continue
        gr[s] &= lab[s] != i
        esq[c] &= d > 1.5
        # GUARDA: conta como lesão daqui em diante; sem isto a ligação entre as pontas soltas passa por dentro dela
        m["corpo"][c] |= d <= p
        if no_encefalo and 2 * largo >= CONFERIR_MM:
            fora.append(dict(centro_mm=[round(float(x), 2) for x in centro], diametro_mm=round(2 * largo, 1)))
    return fora


def _esqueleto(m, p, perto_mm=3.0):
    """Linha do meio da máscara.

    GUARDA: `skeletonize` em 3D apaga por inteiro o tubo reto que tem número par de voxels de largura. O pedaço da máscara que
    ficou longe da linha é refeito com um voxel a menos de largura num dos lados.
    """
    e = skeletonize(m) > 0
    if not m.any():
        return e
    falta = m & (ndi.distance_transform_edt(~e) * p > perto_mm if e.any() else True)
    lab, n = ndi.label(falta, VIZ)
    folga = int(math.ceil((perto_mm + 1) / p))
    for i, s in enumerate(ndi.find_objects(lab), 1):
        if max(x.stop - x.start for x in s) * p < PEDACO_MIN_MM:
            continue
        c = tuple(slice(max(0, x.start - folga), x.stop + folga) for x in s)
        a = m[c] & (ndi.distance_transform_edt(lab[c] != i) * p <= perto_mm)
        melhor, nota = None, 0
        for lado in ((0, 1, 1), (1, 0, 1), (1, 1, 0), (0, 0, 1), (0, 1, 0), (1, 0, 0), (1, 1, 1)):
            b = a.copy()
            for eixo in np.flatnonzero(lado):
                b &= np.roll(b, 1, eixo) & (np.arange(b.shape[eixo]) > 0).reshape([-1 if k == eixo else 1 for k in range(3)])
            b = skeletonize(b) > 0
            if b.sum() > nota:
                melhor, nota = b, b.sum()
        if melhor is not None:
            e[c] |= melhor
    return e


def _componentes(pts, segs):
    """Número do conjunto ligado de cada segmento."""
    pai = {}

    def raiz(a):
        while pai.setdefault(a, a) != a:
            pai[a] = pai[pai[a]]
            a = pai[a]
        return a
    for s in segs:
        pai[raiz(int(s[0]))] = raiz(int(s[-1]))
    return np.array([raiz(int(s[0])) for s in segs])


def _mm(pts, s, p):
    return float(np.linalg.norm(np.diff(pts[s], axis=0), axis=1).sum()) * p


def _espinhos(pts, segs, m, minimo_mm, solto_mm, forca=None):
    """Tira ramo de ponta solta curto e conjunto pequeno. O que chega à lesão ou ao vaso grosso é curto por ser interrompido."""
    p = m["g"].passo
    ix = tuple(pts.T)
    raio = m["escala"][ix] * math.sqrt(2)
    preso = (m["sd_corpo"][ix] <= JUNTO_MM) | (m["sd_gr"][ix] <= 1.0)
    while segs:
        grau = np.bincount(np.array([k for s in segs for k in (s[0], s[-1])], int), minlength=len(pts))
        fica = []
        for s in segs:
            solta = [k for k in (s[0], s[-1]) if grau[k] == 1]
            if solta and len(solta) < 2:
                base = s[-1] if grau[s[0]] == 1 else s[0]
                lim = raio[base] + 1.5 if preso[solta[0]] and not preso[base] else max(minimo_mm, 1.4 * raio[base] + 1.5)
                if _mm(pts, s, p) < lim:
                    continue
            if solta and forca is not None:
                # GUARDA: a lâmina de substância branca entre dois sulcos parece um tubo; vaso brilha acima dela
                longo = min(1.0, max(0.0, _mm(pts, s, p) - 8) / 12)
                if float(np.median(forca[s])) < PONTA_MIN + (PONTA_LONGA - PONTA_MIN) * longo:
                    continue
            fica.append(s)
        if len(fica) == len(segs):
            break
        segs = tubo._emendar(fica)
    if not segs:
        return segs
    c = _componentes(pts, segs)
    total = {k: sum(_mm(pts, s, p) for s, j in zip(segs, c) if j == k) for k in set(c.tolist())}
    toca = {k: any(preso[s].any() for s, j in zip(segs, c) if j == k) for k in total}
    return [s for s, k in zip(segs, c) if total[k] >= (.5 if toca[k] else 1.0) * solto_mm]


def _ligar(pts, segs, m, gr):
    """Une a ponta solta ao vaso seguinte quando a direção e o brilho do vão sustentam. Devolve os voxels das ligações."""
    g, p = m["g"], m["g"].passo
    if not segs:
        return []
    acima = m["h"] - m["fundo"]
    comp = _componentes(pts, segs)
    dono = np.full(len(pts), -1)
    for s, c in zip(segs, comp):
        dono[s] = c
    grau = np.bincount(np.array([k for s in segs for k in (s[0], s[-1])], int), minlength=len(pts))
    vivos = np.flatnonzero(dono >= 0)
    arvore = cKDTree(pts[vivos] * p)
    pontas = {}
    for s in segs:
        for a, q in ((s[0], s), (s[-1], s[::-1])):
            if grau[a] == 1 and len(q) >= 4:
                b = q[min(len(q) - 1, int(5 / p))]
                d = (pts[a] - pts[b]).astype(float)
                pontas[int(a)] = (d / max(np.linalg.norm(d), 1e-6), float(np.median(acima[tuple(pts[q[:int(8 / p)]].T)])))
    n = int(math.ceil(VAO_MAX_MM / p)) + 2
    novos, feitos = [], set()
    fora = m["corpo"] | (m["sd_enc"] > MARGEM_MM)
    for a, (d, forca) in pontas.items():
        viz = vivos[arvore.query_ball_point(pts[a] * p, VAO_MAX_MM)]
        viz = viz[dono[viz] != dono[a]]
        v = pts[viz] - pts[a]
        r = np.linalg.norm(v, axis=1)
        ok = (v @ d) >= r * np.where(r * p < 2.5, .3, .7)
        for i in np.flatnonzero(ok):
            o = pontas.get(int(viz[i]))
            if o is not None and r[i] * p > 2 and -(v[i] @ o[0]) < .5 * r[i]:
                ok[i] = False
        viz = viz[ok]
        c = tuple(slice(max(0, int(i) - n), int(i) + n + 1) for i in pts[a])
        canto = np.array([x.start for x in c])
        no_gr = gr[c]
        if no_gr.any():
            q = np.argwhere(no_gr & ~ndi.binary_erosion(no_gr)) + canto
            w = q - pts[a]
            r = np.linalg.norm(w, axis=1)
            q = q[(r * p <= VAO_MAX_MM) & ((w @ d) >= .5 * r)]
        else:
            q = np.zeros((0, 3), int)
        alvo = np.r_[pts[viz], q]
        if not len(alvo):
            continue
        lo = np.maximum(np.minimum(alvo.min(0), pts[a]) - 4, 0)
        hi = np.maximum(alvo.max(0), pts[a]) + 5
        c, canto = tuple(slice(int(i), int(j)) for i, j in zip(lo, hi)), lo
        y = np.clip(acima[c] / max(forca, 150.0), 0, 1)
        mcp = MCP_Geometric(np.where(fora[c], -1, 1 / (.06 + y ** 2)), sampling=(p,) * 3)
        ini = tuple(int(x) for x in pts[a] - canto)
        ac, _ = mcp.find_costs([ini], max_cumulative_cost=4.5 * VAO_MAX_MM)
        v = ac[tuple((alvo - canto).T)]
        k = int(np.argmin(v))
        if not np.isfinite(v[k]):
            continue
        cam = np.array(mcp.traceback(tuple(int(x) for x in alvo[k] - canto)))
        comprido = float(np.linalg.norm(np.diff(cam, axis=0), axis=1).sum()) * p
        reta = float(np.linalg.norm(cam[-1] - cam[0])) * p
        vao = y[tuple(cam[1:-1].T)] if len(cam) > 2 else np.ones(1)
        if comprido > 1.3 * reta + 1 or vao.mean() < .5 or vao.min() < .22:
            continue
        novos.append(cam + canto)
    return novos


def _tangentes(mm, partes):
    d = np.zeros_like(mm)
    for a, b in partes:
        d[a:b] = np.gradient(mm[a:b], axis=0) if b - a > 1 else [1.0, 0, 0]
    return d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)


def _secoes(m, mm, d, raio0):
    """Raio pela meia altura em 16 direções na seção, o desvio do centro e o achatamento, ponto a ponto da linha."""
    g = m["g"]
    eixo = np.eye(3)[np.argmin(np.abs(d), 1)]
    u = np.cross(d, eixo)
    u /= np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-6)
    w = np.cross(d, u)
    a = np.arange(16) * np.pi / 8
    raios = np.arange(0, 6.01, .25)
    dirs = u[:, None] * np.cos(a)[None, :, None] + w[:, None] * np.sin(a)[None, :, None]
    q = mm[:, None, None] + dirs[:, :, None] * raios[None, None, :, None]
    f = ndi.map_coordinates(m["h"], g.indice(q.reshape(-1, 3)).T, order=1, mode="nearest").reshape(len(mm), 16, -1)
    f = ndi.gaussian_filter1d(f, .8, axis=2, mode="nearest")
    lim = np.clip(2.2 * raio0 + 1.5, 2.0, 6.0)[:, None, None]
    longe = raios[None, None] > lim
    centro = f[:, :, :3].max(2).mean(1)
    # GUARDA: o fundo de cada direção é o primeiro vale depois do vaso; o mínimo do raio inteiro pega o vizinho
    sobe = np.diff(f, axis=2, append=f[:, :, -1:]) > 0
    sobe[:, :, :3] = False
    vale = (sobe & (f < .5 * (centro[:, None, None] + f.min(2, keepdims=True)))) | longe
    vale[:, :, -1] = True
    j = vale.argmax(2)
    base = np.take_along_axis(f, j[:, :, None], 2)[:, :, 0]
    meia = .5 * (centro[:, None] + base)
    cai = f < meia[:, :, None]
    cai[:, :, 0] = False
    cai[:, :, -1] = True
    k = cai.argmax(2)
    f1 = np.take_along_axis(f, k[:, :, None], 2)[:, :, 0]
    f0 = np.take_along_axis(f, np.maximum(k - 1, 0)[:, :, None], 2)[:, :, 0]
    r = np.minimum(.25 * (k - np.clip((meia - f1) / np.maximum(f0 - f1, 1e-3), 0, 1)), lim[:, :, 0])
    diam = r[:, :8] + r[:, 8:]
    achata = np.percentile(diam, 90, axis=1) / np.maximum(np.percentile(diam, 10, axis=1), .3)
    med = np.median(r, 1, keepdims=True)
    rr = np.minimum(r, 1.5 * med)
    meio = (rr[:, :8] - rr[:, 8:]) / 2
    desvio = np.einsum("nk,nkc->nc", meio, dirs[:, :8]) / 4
    base = np.median(base, 1)
    # GUARDA: ao lado do seio metade das direções entra nele; ali só o lado livre mede o vaso
    colado = _ler(m["sd_gr"], g, mm) <= np.minimum(med[:, 0], 2.0) + 1.0
    largura = np.where(colado, np.percentile(r, 20, axis=1), np.sqrt((rr ** 2).mean(1)))
    return _calibre(largura, (centro - base) / np.maximum(m["sangue"] - base, 1.0)), desvio, achata, centro, base


def _tabela_do_borrao(s):
    """Raio pela meia altura de um disco de raio conhecido visto com borrão gaussiano de desvio `s`."""
    e = .1
    y, x = np.indices((101, 101)) - 50
    d = np.hypot(y, x) * e
    reais, medidos = np.arange(.3, 3.6, .1), []
    for r in reais:
        b = ndi.gaussian_filter(np.clip((r - d) / e + .5, 0, 1), s / e)[50, 50:]
        k = int(np.argmax(b < .5 * b[0]))
        medidos.append((k - (.5 * b[0] - b[k]) / (b[k - 1] - b[k])) * e)
    return reais, np.maximum.accumulate(medidos)


_BORRAO = _tabela_do_borrao(BORRAO_MM)


def _calibre(medido, cheio):
    """Tira o borrão da aquisição. No vaso fino a largura quase não muda com o calibre: quem o mede é a queda do brilho."""
    reais, largura = _BORRAO
    r = np.where(medido < largura[-1], np.interp(medido, largura, reais), medido)
    pelo_brilho = BORRAO_MM * np.sqrt(-2 * np.log(1 - np.clip(cheio, .05, .95)))
    w = np.clip((1.25 - medido) / .3, 0, 1)
    return (1 - w) * r + w * np.clip(pelo_brilho, r - .35, r)


def _so_vaso(pts, segs, m, pedaco_mm=10.0):
    """Tira, em pedaços de 10 mm, a linha que corre numa placa ou dentro de tecido que realça. Conta os pedaços tirados."""
    if not segs:
        return segs, 0, 0
    g = m["g"]
    n = max(4, int(pedaco_mm / g.passo))
    pecas = []
    for s in segs:
        k = max(1, int(round((len(s) - 1) / n)))
        corte = np.round(np.linspace(0, len(s) - 1, k + 1)).astype(int)
        pecas += [s[a:b + 1] for a, b in zip(corte[:-1], corte[1:])]
    eixos = [_em_mm(g.mm(pts[s]), m["escala"][tuple(pts[s].T)] * math.sqrt(2)) for s in pecas]
    fim = np.cumsum([0] + [len(e[0]) for e in eixos])
    partes = list(zip(fim[:-1], fim[1:]))
    mm, raio0 = np.concatenate([e[0] for e in eixos]), np.concatenate([e[2] for e in eixos])
    raio, _d, achata, centro, base = _secoes(m, mm, _tangentes(mm, partes), raio0)
    longe, rente, forca = _ler(m["sd_enc"], g, mm), _ler(m["sd_gr"], g, mm), m["sangue"] - BRANCA
    fica, chapas, tecidos = [], 0, 0
    for s, (a, b) in zip(pecas, partes):
        alto, fundo, r = (float(np.median(x[a:b])) for x in (centro, base, raio))
        cheio = (alto - fundo) / max(m["sangue"] - fundo, 1.0) / (1 - math.exp(-r * r / (2 * BORRAO_MM ** 2)))
        # GUARDA: a linha que corre na parede do vaso grosso repetiria o que já saiu como região
        if float(np.median(rente[a:b])) < 1.0 and len(s) > 4:
            continue
        # GUARDA: dura, foice e tenda são placas; a seção delas é muito mais comprida que larga
        if float(np.median(achata[a:b])) > CHAPA and (alto - BRANCA < .75 * forca or float(np.median(longe[a:b])) > -.5):
            chapas += 1
        elif r >= RAIO_CHEIO and cheio < CHEIO_MIN:
            tecidos += 1
        elif (fundo > TECIDO and alto - fundo < .6 * forca) or (
                float(np.median(longe[a:b])) > 1 and (fundo > BRANCA or alto - fundo < .7 * forca)):
            tecidos += 1
        else:
            fica.append(s)
    return tubo._emendar(fica), chapas, tecidos


def _chegar(m, ponta, rumo, forca):
    """Do fim do vaso até dentro da lesão, quando a imagem mostra o trecho. Devolve pontos em mm, ou None."""
    g, p = m["g"], m["g"].passo
    n = int(math.ceil((CHEGA_MM + 2) / p))
    i0 = np.clip(np.round(g.indice(ponta)).astype(int), 0, np.array(g.forma) - 1)
    c = tuple(slice(max(0, int(i) - n), int(i) + n + 1) for i in i0)
    alvo = m["sd_corpo"][c] <= -.25
    if not alvo.any():
        return None
    canto = np.array([x.start for x in c])
    ini = tuple(int(x) for x in i0 - canto)
    y = np.clip((m["h"][c] - m["fundo"][c]) / max(forca, 150.0), 0, 1)
    mcp = MCP_Geometric(1 / (.06 + y ** 2), sampling=(p,) * 3)
    ac, _ = mcp.find_costs([ini])
    v = np.where(alvo, ac, np.inf)
    k = np.unravel_index(int(np.argmin(v)), v.shape)
    if not np.isfinite(v[k]):
        return None
    cam = np.array(mcp.traceback(k))
    if len(cam) < 2:
        return None
    vai = (cam[-1] - cam[0]) * p
    reta = float(np.linalg.norm(vai))
    comprido = float(np.linalg.norm(np.diff(cam, axis=0), axis=1).sum()) * p
    livre = m["sd_corpo"][c][tuple(cam.T)] > 0
    b = y[tuple(cam[livre].T)]
    if comprido > min(CHEGA_MM, 1.3 * reta + 1) or (reta > 1.5 and float(vai @ rumo) < .5 * reta):
        return None
    # GUARDA: dentro da lesão tudo é claro; quem prova a chegada é o trecho entre a ponta e ela
    if len(b) and (b.mean() < .6 or b.min() < .4):
        return None
    mm = g.mm(cam + canto)
    fim = mm[-1] - mm[0]
    # GUARDA: entra um pouco na lesão; a borda refinada pode recuar, e o corte pela borda não pode deixar vão.
    mm = np.vstack([mm, mm[-1] + fim / max(reta, 1e-6) * ENTRA_MM])
    return radai_vasos.alisar(mm, 1.0)


def _atravessar(m, a, b):
    """O trecho do vaso que passa pela máscara da lesão, ou rente a ela, e sai do outro lado. Pontos em mm, ou None.

    `a` e `b` são pontas livres junto da lesão: ponto, rumo de saída, raio, brilho do centro e fundo da seção.
    """
    g, p = m["g"], m["g"].passo
    vai = b["ponto"] - a["ponto"]
    reta = float(np.linalg.norm(vai))
    if not 1.0 < reta < ATRAVESSA_MAX_MM:
        return None
    vai = vai / reta
    alinha = min(float(a["rumo"] @ vai), -float(b["rumo"] @ vai))
    raio, forca = .5 * (a["raio"] + b["raio"]), .5 * (a["centro"] + b["centro"] - a["fundo"] - b["fundo"])
    if alinha < .35 or max(a["raio"], b["raio"]) > 2.0 * min(a["raio"], b["raio"]) or forca < 100:
        return None
    i0, i1 = (np.clip(np.round(g.indice(x["ponto"])).astype(int), 0, np.array(g.forma) - 1) for x in (a, b))
    n = int(math.ceil(3.0 / p))
    lo, hi = np.maximum(np.minimum(i0, i1) - n, 0), np.minimum(np.maximum(i0, i1) + n + 1, g.forma)
    c = tuple(slice(int(x), int(y)) for x, y in zip(lo, hi))
    sd = m["sd_les"][c]
    if not (sd < RENTE_MM).any():
        return None
    base = .5 * (a["fundo"] + b["fundo"])
    y = np.clip((m["h"][c] - base) / forca, 0, 1.3)
    # GUARDA: só a casca da lesão: pelo meio dela o caminho seria a própria lesão, que também brilha
    livre = sd > -(raio + 1.75)
    mcp = MCP_Geometric(np.where(livre, 1 / (.03 + y ** 4), -1), sampling=(p,) * 3)
    ac, _ = mcp.find_costs([tuple(int(x) for x in i0 - lo)])
    fim = tuple(int(x) for x in i1 - lo)
    if not np.isfinite(ac[fim]):
        return None
    cam = np.array(mcp.traceback(fim))
    if len(cam) < 3:
        return None
    mm = radai_vasos.alisar(g.mm(cam + lo), 1.0)
    passo = np.linalg.norm(np.diff(mm, axis=0), axis=1)
    if passo.sum() > 1.35 * reta + 1:
        return None
    # GUARDA: rente também conta. A lesão tirada da imagem leva junto o vaso colado nela, e sem o trecho a borda o tomaria.
    dentro = _ler(m["sd_les"], g, mm) < RENTE_MM
    brilho = (_ler(m["h"], g, mm) - base) / forca
    # GUARDA: mais fundo que o próprio raio, o vaso tem de seguir tão claro quanto fora; se apaga ali, ele termina na lesão, e
    # tirar o trecho morderia a borda dela.
    fundo = -float(_ler(m["sd_les"], g, mm).min())
    if not dentro.any() or brilho.min() < (.85 if fundo > raio else .5) or brilho.mean() < .7:
        return None
    d = np.gradient(mm, axis=0)
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
    u = np.cross(d, np.eye(3)[np.argmin(np.abs(d), 1)])
    u /= np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-6)
    w, t = np.cross(d, u), np.arange(12) * np.pi / 6
    anel = mm[:, None] + (raio + 1.0) * (u[:, None] * np.cos(t)[None, :, None] + w[:, None] * np.sin(t)[None, :, None])
    lado = np.percentile(_ler(m["h"], g, anel.reshape(-1, 3)).reshape(len(mm), -1), 75, axis=1)
    aparece = float(((_ler(m["h"], g, mm) - lado) / forca > .12)[dentro].mean())
    rente = fundo <= min(raio + 1.25, .6 * -float(sd.min()))
    if aparece < .6 and not (alinha > .85 and rente and passo.sum() < 1.15 * reta + .5):
        return None
    return mm


def _em_mm(mm, raio0):
    """Linha alisada com um ponto a cada 0,5 mm: posições, comprimento acumulado e raio inicial."""
    c = radai_vasos.comprimento(mm)
    if c[-1] < 2:
        return mm, c, raio0
    lisa = radai_vasos.alisar(mm, 1.0)
    cs = radai_vasos.comprimento(lisa)
    q = np.linspace(0, cs[-1], max(4, int(cs[-1] / .5) + 1))
    raio0 = ndi.median_filter(raio0, 7, mode="nearest")
    return np.stack([np.interp(q, cs, lisa[:, k]) for k in range(3)], 1), q, np.interp(q / cs[-1], c / c[-1], raio0)


def _fracos(m, lab, forte, forca):
    """Trechos que nunca chegam ao limiar alto, mas são compridos, finos e correm perto da lesão."""
    p, sim = m["g"].passo, np.zeros(len(forte), bool)
    for i, s in enumerate(ndi.find_objects(lab), 1):
        if forte[i] or s is None or max(x.stop - x.start for x in s) * p < FRACO_MIN_MM / 1.8:
            continue
        q = np.argwhere(lab[s] == i)
        ix = tuple((q + [x.start for x in s]).T)
        if m["sd_les"][ix].min() > PERTO_LESAO_MM or len(q) < 8:
            continue
        eixos = np.sqrt(np.maximum(np.linalg.eigvalsh(np.cov(q.T * p) + p * p / 12 * np.eye(3)), 1e-6))
        comprido = float(np.ptp((q * p) @ np.linalg.eigh(np.cov(q.T))[1][:, 2]))
        sim[i] = comprido >= FRACO_MIN_MM and eixos[2] >= 2.5 * eixos[1] and float(np.median(forca[ix])) >= FRACO_ACIMA
    return sim


def tracar(m):
    """Linha central com raio e tipo, trechos separados, e a região dos vasos grossos.

    Devolve dict: `linhas` (N, 5) com z, y, x em mm, raio em mm e tipo (VASO; CHEGADA no trecho que entra na lesão; PASSAGEM no
    vaso que passa pela máscara da lesão, ou rente a ela, e sai do outro lado);
    `trecho` (N,) com o número do trecho; `sd_grossos` na grade fina, negativo dentro; `grade`; `info`; `conferir`, os pontos
    redondos do encéfalo que brilham como vaso e podem ser lesão não marcada: `centro_mm` e `diametro_mm`. Eles não saem como vaso.
    """
    g, h, t, p = m["g"], m["h"], m["t"], m["g"].passo
    info = dict(m["info"])
    m["sd_corpo"] = _assinada(m["corpo"], p, 12.0)
    gr, nivel = _grossos(m)
    acima, forca_ = h - m["fundo"], m["sangue"] - BRANCA
    # GUARDA: fora da máscara do encéfalo só entra o que brilha como sangue; osso, músculo e mucosa realçam menos.
    livre = ((m["sd_enc"] <= .5) | ((m["sd_enc"] <= MARGEM_MM) & (acima >= ACIMA_FORA * forca_))) & ~m["tampa"]
    cand = livre & (t >= m["baixo"]) & (acima >= max(100.0, ACIMA_BAIXO * forca_))
    lab, n = ndi.label(cand | gr, VIZ)
    forte = np.zeros(n + 1, bool)
    forte[np.unique(lab[(cand & (t >= m["alto"]) & (acima >= ACIMA_ALTO * forca_)) | gr])] = True
    forte[0] = False
    forte |= _fracos(m, lab, forte, acima / forca_)
    esq = _esqueleto(forte[lab], p)
    conferir = _tirar_carocos(gr, esq, m)
    info["carocos"] = len(conferir)
    if conferir:
        m["sd_corpo"] = _assinada(m["corpo"], p, 12.0)
    m["sd_gr"] = _assinada(gr, p, 4.0)
    esq &= m["sd_gr"] > -.75
    pts, segs, _ = tubo._trechos(esq, t)
    segs = _espinhos(pts, segs, m, 2.0, PEDACO_MIN_MM)
    pontes, chapas, tecidos = _ligar(pts, segs, m, gr), 0, 0
    if segs:
        esq = np.zeros(esq.shape, bool)
        for q in [pts[s] for s in segs] + pontes:
            esq[tuple(q.T)] = True
        pts, segs, _ = tubo._trechos(esq, np.maximum(t, 1.0))
        segs, chapas, tecidos = _so_vaso(pts, segs, m)
        segs = _espinhos(pts, segs, m, RAMO_MIN_MM, SOLTO_MIN_MM, acima[tuple(pts.T)] / forca_)
    linhas, chegam, pontas = [], 0, []
    grau = np.bincount(np.array([k for s in segs for k in (s[0], s[-1])], int), minlength=max(len(pts), 1))
    eixos = [_em_mm(g.mm(pts[s]), m["escala"][tuple(pts[s].T)] * math.sqrt(2)) for s in segs]
    fim = np.cumsum([0] + [len(e[0]) for e in eixos])
    partes = list(zip(fim[:-1], fim[1:]))
    if eixos:
        mm, c, raio0 = (np.concatenate([e[k] for e in eixos]) for k in range(3))
        beira = np.concatenate([np.minimum(e[1], e[1][-1] - e[1]) for e in eixos])
        for _ in range(2):
            _r, desvio, _a, _c, _b = _secoes(m, mm, _tangentes(mm, partes), raio0)
            x = np.maximum(np.linalg.norm(desvio, axis=1), 1e-6)
            desvio *= (np.minimum(x, .5) / x * np.minimum(beira / 1.5, 1))[:, None]
            for a, b in partes:
                desvio[a:b] = ndi.gaussian_filter1d(desvio[a:b], 2.0, axis=0, mode="nearest")
            # GUARDA: a ponta não anda, senão os ramos se soltam da bifurcação
            mm = mm + desvio * np.minimum(beira / .5, 1)[:, None]
        raios, _d, _a, centro, base = _secoes(m, mm, _tangentes(mm, partes), raio0)
        forcas = centro - base
        sd_c = _ler(m["sd_corpo"], g, mm)
    for s, (a, b) in zip(segs, partes):
        linha, r, forca, perto_da_ponta, sd = mm[a:b], raios[a:b], forcas[a:b], beira[a:b], sd_c[a:b]
        # GUARDA: na bifurcação e junto da lesão a seção mistura vizinhos: vale o calibre do resto do trecho.
        peso = np.ones(len(r))
        peso[perto_da_ponta < min(1.3 * float(np.median(r)) + .5, c[b - 1] / 4)] = .05
        peso[sd <= r + 1.0] *= .05
        meio = peso > .5 if (peso > .5).any() else peso > 0
        r = np.clip(np.sqrt(tubo._suave(r ** 2, peso, c[a:b], 2.5)), RAIO_MIN, RAIO_MAX)
        linhas.append(np.c_[linha, r, np.full(len(r), float(VASO))])
        for k in (0, -1):
            if grau[int(s[k])] != 1 or sd[k] - r[k] > CHEGA_MM:
                continue
            j = min(len(linha) - 1, 6)
            rumo = linha[0] - linha[j] if k == 0 else linha[-1] - linha[-1 - j]
            fundo = float(np.median(base[a:b][meio]))
            pontas.append(dict(ponto=linha[k], rumo=rumo / max(np.linalg.norm(rumo), 1e-6), raio=float(r[k]), fundo=fundo,
                               centro=fundo + float(np.median(forca[meio]))))
    passam = set()
    for i, j in sorted(((i, j) for i in range(len(pontas)) for j in range(i)),
                       key=lambda e: float(np.linalg.norm(pontas[e[0]]["ponto"] - pontas[e[1]]["ponto"]))):
        if i in passam or j in passam:
            continue
        cam = _atravessar(m, pontas[i], pontas[j])
        if cam is not None:
            r = np.linspace(pontas[i]["raio"], pontas[j]["raio"], len(cam))
            linhas.append(np.c_[cam, r, np.full(len(cam), float(PASSAGEM))])
            passam |= {i, j}
    for i, x in enumerate(pontas):
        cam = None if i in passam else _chegar(m, x["ponto"], x["rumo"], x["centro"] - x["fundo"])
        if cam is not None:
            linhas.append(np.c_[cam, np.full(len(cam), x["raio"]), np.full(len(cam), float(CHEGADA))])
            chegam += 1
    tudo = np.concatenate(linhas).astype(np.float32) if linhas else np.zeros((0, 5), np.float32)
    trecho = np.repeat(np.arange(len(linhas)), [len(e) for e in linhas]) if linhas else np.zeros(0, int)
    comp = sum(float(radai_vasos.comprimento(e[:, :3])[-1]) for e in linhas)
    info.update(passagens=len(passam) // 2, trechos=len(linhas), comprimento_mm=round(comp, 1), pontes=len(pontes), chegam=chegam,
                chapas=chapas, tecidos=tecidos, grossos_ml=round(float(gr.sum()) * float(np.prod(g.sp)) / 1000, 2))
    return dict(linhas=tudo, trecho=trecho, sd_grossos=_parede(gr, m["sd_gr"].copy(), nivel, h, p), sd_lesoes=m["sd_les"], grade=g, info=info,
                conferir=conferir)


def _ler(a, g, mm):
    return ndi.map_coordinates(a, g.indice(mm).T, order=1, mode="nearest")


def campo(vasos, grade=None, sd_lesoes=None):
    """Distância com sinal em mm até a parede do vaso, negativa dentro; 9 além de BANDA_MM da parede.

    O vaso para na borda das lesões: `sd_lesoes` é a distância com sinal de todas elas na grade, já com a borda refinada;
    sem ela, vale a máscara que entrou em `medir`.
    """
    g = grade or vasos["grade"]
    na_grade = lambda a: a if a.shape == tuple(g.forma) else tubo.reamostrar(a, g.forma)
    sd = np.minimum(_tubos_em(vasos["linhas"], vasos["trecho"], g), na_grade(vasos["sd_grossos"]))
    return np.maximum(sd, -na_grade(vasos["sd_lesoes"] if sd_lesoes is None else sd_lesoes))


def passagens(vasos):
    """Distância com sinal só dos vasos que passam por uma lesão, sem o corte pela máscara dela; None quando não há."""
    k = vasos["linhas"][:, 4] == PASSAGEM
    return _tubos_em(vasos["linhas"][k], vasos["trecho"][k], vasos["grade"]) if k.any() else None


def _tubos_em(e, trecho, g):
    sd = np.full(g.forma, 9.0, np.float32)
    if len(e):
        # GUARDA: pontos a cada 0,25 mm no mesmo trecho; com 0,5 mm a parede ondula entre eles
        junto = np.flatnonzero(np.diff(trecho) == 0)
        e = np.vstack([e[:, :4], (e[junto, :4] + e[junto + 1, :4]) / 2])
        q, n = g.indice(e[:, :3]), np.array(g.forma)
        faixa = np.ceil((e[:, 3] + BANDA_MM) / g.passo).astype(int)
        for f in np.unique(faixa):
            k = faixa == f
            o = np.argwhere(tubo.bola(f)) - f
            v = np.round(q[k]).astype(int)[:, None] + o[None]
            d = (np.linalg.norm((v - q[k][:, None]) * g.sp, axis=2) - e[k, 3][:, None]).astype(np.float32).ravel()
            v = v.reshape(-1, 3)
            w = ((v >= 0) & (v < n)).all(1) & (d <= BANDA_MM)
            np.minimum.at(sd.reshape(-1), np.ravel_multi_index(tuple(v[w].T), g.forma), d[w])
    return sd


def perto(vasos, sd_lesao, grade=None, encosta_mm=ENCOSTA_MM):
    """O vaso mais próximo da lesão: distância livre, calibre, se encosta e em que ponto. None quando não há vaso no cubo.

    `calibre_mm` é None abaixo de CALIBRE_MIN_MM: a imagem mostra o vaso, mas não sustenta a medida.
    """
    g = grade or vasos["grade"]
    opcoes = []
    e = vasos["linhas"]
    if len(e):
        d = _ler(sd_lesao, g, e[:, :3]) - e[:, 3]
        k = int(np.argmin(d))
        opcoes.append((float(d[k]), 2 * float(e[k, 3]), e[k, :3], False))
    a = vasos["sd_grossos"]
    if (a <= 0).any():
        v = np.where(a <= 0, sd_lesao, np.inf)
        k = np.array(np.unravel_index(int(np.argmin(v)), v.shape))
        n = int(math.ceil(6 / g.passo))
        c = tuple(slice(max(0, i - n), i + n + 1) for i in k)
        opcoes.append((float(v[tuple(k)]) - g.passo / 2, 2 * max(0.0, -float(a[c].min())), g.mm(k), True))
    if not opcoes:
        return None
    d, calibre, ponto, grosso = min(opcoes, key=lambda o: o[0])
    d = max(0.0, d)
    return dict(distancia_mm=round(d, 1), calibre_mm=round(calibre, 1) if calibre >= CALIBRE_MIN_MM else None, encosta=d <= encosta_mm,
                ponto_mm=[round(float(x), 2) for x in ponto], grosso=bool(grosso))
