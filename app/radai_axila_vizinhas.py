"""As vizinhas da axila, acabadas: o que as redes deram, com o tratamento que os níveis linfonodais pedem.

  vasos            carótidas, jugulares, subclávias, tronco e veias braquiocefálicos: falha ligada, calibre estável, sem pedaço solto (radai_vasos)
  esôfago          começa cheio, não some no meio e entra inteiro no estômago (radai_esofago)
  traqueia         a rede vê a luz; aqui ela ganha a parede, com a mesma margem da entrega (engine.MARGEM_OAR_MM)
  mamas            sem ilha, sem cauda e sem entalhe na frente (radai_constructs)
  músculos         os do pescoço e do tronco e os da escápula, alisados em 3D; trapézio, latíssimo e esternocleidomastoideo são a soma das duas
                   redes, porque cada uma perde uma ponta deles
  peitoral maior   a rede do tronco o perde perto da clavícula e do úmero; o código segue dali: de frente para trás ele é o primeiro músculo
  peitoral menor   por código: nenhuma rede de uso livre o separa. Ele é a segunda camada de músculo, logo atrás do maior, no leque que vai
                   do coracoide às costelas; onde os dois se encostam, o que passa da espessura própria do maior é ele

Matrizes [z, y, x], com z para a cabeça, y para a frente e x para a direita do paciente.
Saída de IA é rascunho sujeito a revisão médica.
"""
import warnings
from collections import ChainMap
from collections.abc import Mapping

import numpy as np
from scipy import ndimage as ndi

from radai_axila_mapa import VALOR

LADOS = ("left", "right")
LOBOS = {"left": ("lung_upper_lobe_left", "lung_lower_lobe_left"), "right": ("lung_upper_lobe_right", "lung_middle_lobe_right", "lung_lower_lobe_right")}

DO_TRONCO = "pectoralis_major serratus_anterior latissimus_dorsi trapezius sternocleidomastoid anterior_scalene middle_scalene posterior_scalene".split()
DA_ESCAPULA = "subscapularis supraspinatus infraspinatus deltoid levator_scapulae rhomboid longus_colli".split()
DAS_DUAS = "trapezius latissimus_dorsi sternocleidomastoid".split()
ALISA_TRONCO_MM, ALISA_ESCAPULA_MM = (1.5, 1.5, 1.5), (4.0, 1.5, 1.5)

HU_MUSCULO = (-5.0, 130.0)
VASO_MM = 2.0
PAREDE_DA_TRAQUEIA_MM = 2.0

PELE_MM, GROSSO_MM = 6.0, 32.0
DEGRAU_MM = 3.5
FINO_MM = 1.6
UMERO_MM = 11.0
ABAIXO_MM = 60.0
ACIMA_MM = (3.0, 8.0)

GAIOLA_MM = 14.0
NASCE_MM, CARTILAGEM_MM = 45.0, 10.0
COSTELAS = (2, 3, 4, 5)
HU_CAMADA = (12.0, 135.0)
VAO_MM, CAMADA_MM = 9.0, 16.0
MENOR_FINO_MM = 2.6
SOBE_MM = 20.0


def longe(m, sp):
    """Distância em mm até o voxel falso mais próximo."""
    return ndi.distance_transform_edt(m, sampling=sp).astype(np.float32)


def maior_peca(m):
    p, n = ndi.label(m, np.ones((3, 3, 3), bool))
    return m if n < 2 else p == 1 + int(np.argmax(np.bincount(p.ravel())[1:]))


def sem_ilhas(m, parte=.15):
    """Corte a corte, sai o pedaço que é pequeno perto do maior."""
    for c in m:
        p, n = ndi.label(c)
        if n > 1:
            q = np.bincount(p.ravel())
            q[0] = 0
            c &= (q >= parte * q.max())[p]
    return m


def fechar(m, sp, mm):
    f = [int(np.ceil(mm / s)) + 1 for s in sp]
    g = np.pad(m, [(k, k) for k in f])
    g = longe(longe(~g, sp) <= mm, sp) > mm
    return g[tuple(slice(k, -k) for k in f)] | m


def juntar(a, b, sp):
    """O mesmo músculo visto por duas redes: a soma, sem degrau onde uma delas acaba."""
    if not a.any() or not b.any():
        return a | b
    cx = caixa(a | b, sp, 8)
    m = fechar(a[cx] | b[cx], sp, 3)
    borda = ndi.gaussian_filter(longe(m, sp) - longe(~m, sp), 1.2 / sp)
    fora = np.zeros_like(a)
    fora[cx] = maior_peca(borda > 0)
    return fora


def vaso_claro(liso, resto):
    """O miolo do vaso com contraste. A borda dele tem o número do músculo: quem procura músculo se afasta."""
    return (liso > HU_MUSCULO[1]) & ~resto




def _continua(vale, frente, pode, sp):
    """A superfície da frente cresce de coluna em coluna, sem degrau, a partir da que a rede achou."""
    while True:
        cresce = np.zeros_like(vale)
        for eixo, passo in ((0, 1), (0, -1), (1, 1), (1, -1)):
            v, f = np.roll(vale, passo, eixo), np.roll(frente, passo, eixo)
            v[(0 if passo == 1 else -1, slice(None)) if eixo == 0 else (slice(None), 0 if passo == 1 else -1)] = False
            cresce |= v & (np.abs(f - frente) * sp[1] <= DEGRAU_MM)
        cresce &= pode & ~vale
        if not cresce.any():
            return vale
        vale = vale | cresce


def _da_vizinhanca(m, passos, pct):
    """O percentil dos valores que existem numa janela em volta de cada coluna."""
    P = np.pad(m, [(p, p) for p in passos], constant_values=np.nan)
    jan = np.lib.stride_tricks.sliding_window_view(P, [2 * p + 1 for p in passos])[..., ::2, ::2]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.nanpercentile(jan.reshape(*m.shape, -1), pct, axis=2)


def peitoral_maior(hu, sp, semente, clavicula, umero, escapula, osso, ocupado, fora):
    """A máscara da rede com a cauda lateral e a parte clavicular que ela perde. fora: para onde fica o braço em x, -1 ou 1."""
    sp = np.asarray(sp, float)
    if not semente.any() or not clavicula.any():
        return semente
    cl = np.argwhere(clavicula)
    ponta = max if fora > 0 else min
    braco = ponta(cl[:, 2])
    if umero.any():
        junta = umero & (longe(~escapula, sp) <= 15) if escapula.any() else umero
        braco = np.argwhere(junta if junta.any() else umero)[:, 2].mean()
    a, b = sorted((int(braco), int(cl[:, 2].min() if fora > 0 else cl[:, 2].max())))
    z0 = max(np.flatnonzero(semente.any((1, 2)))[0], cl[:, 0].min() - round(ABAIXO_MM / sp[0]), 0)
    cx = (slice(int(z0), int(cl[:, 0].max() + round((ACIMA_MM[1] + 3) / sp[0]) + 1)), slice(int(max(0, np.percentile(cl[:, 1], 5) - 25 / sp[1])), None), slice(max(0, a), b + 1))
    H, S, C, O = hu[cx].astype(np.float32), semente[cx], clavicula[cx], osso[cx]
    corpo = maior_peca(H > -300)
    corpo = np.stack([ndi.binary_fill_holes(np.pad(c, ((1, 0), (1, 1))))[1:, 1:-1] for c in corpo])
    dentro = longe(np.pad(corpo, ((0, 0), (0, 1), (0, 0))), sp)[:, :-1] > PELE_MM
    liso = ndi.gaussian_filter(H, .8 / sp)
    livre = dentro & ~O & ~ocupado[cx] & (longe(~vaso_claro(liso, O | ocupado[cx]), sp) > VASO_MM)
    if umero[cx].any():
        livre &= longe(~umero[cx], sp) > UMERO_MM
    carne = (livre & (liso > HU_MUSCULO[0]) & (liso < HU_MUSCULO[1])) | S
    miolo = longe(carne, sp) > FINO_MM
    nz, ny, nx = carne.shape
    y = np.arange(ny)[None, :, None]
    primeiro = lambda m: np.where(m.any(1), ny - 1 - np.argmax(m[:, ::-1], axis=1), -999)
    frente = primeiro(miolo | O)
    pode = (frente >= 0) & ~np.take_along_axis(O, np.maximum(frente, 0)[:, None], 1)[:, 0]

    com = np.flatnonzero(C.any((0, 1)))
    if not len(com):
        return semente
    topo = np.interp(np.arange(nx), com, (nz - 1 - np.argmax(C.any(1)[::-1], axis=0))[com])
    para_fora = np.linspace(0, 1, nx) if fora > 0 else np.linspace(1, 0, nx)
    pode &= np.arange(nz)[:, None] <= topo + (ACIMA_MM[0] + (ACIMA_MM[1] - ACIMA_MM[0]) * para_fora) / sp[0]
    vale = _continua(pode & S.any(1) & (np.abs(frente - primeiro(S)) * sp[1] <= 5), frente, pode, sp)

    atras = frente[:, None, :] - y
    fim = np.maximum(primeiro(~carne & (atras > 0)), 0)
    fim = np.where(S.any(1), np.maximum(fim, np.argmax(S, axis=1) - 1), fim)
    grosso = np.where(vale, (frente - fim) * sp[1], np.nan)
    teto = np.minimum(1.3 * _da_vizinhanca(grosso, [int(round(12 / sp[0])), int(round(12 / sp[2]))], 40) + 2, GROSSO_MM)
    faixa = miolo & vale[:, None, :] & (atras >= 0) & (atras * sp[1] <= np.nan_to_num(np.fmin(grosso, teto))[:, None, :])
    faixa = maior_peca(faixa | (S & miolo))
    novo = (carne & (longe(~faixa, sp) <= FINO_MM + .8)) | S

    perto = np.abs(np.arange(nx) - (nx - 1 if fora > 0 else 0)) * sp[2] <= 14
    novo &= ~perto | (longe(longe(novo, sp) <= 5, sp) <= 5)
    borda = ndi.gaussian_filter(longe(novo, sp) - longe(~novo, sp), 1.5 / sp)
    saida = semente.copy()
    saida[cx] |= sem_ilhas((borda > -.1) & (livre | S) & (liso > -40))
    return maior_peca(saida)




def coracoide(escapula, sp):
    """A ponta do coracoide, em mm, com x crescendo para fora: de tudo o que a escápula tem à frente, é o que fica mais alto e mais para dentro que a glenoide."""
    g = np.argwhere(escapula) * np.asarray(sp, float)
    g = g[g[:, 0] > np.percentile(g[:, 0], 40)]
    nota = g[:, 1] - .45 * g[:, 2] + .25 * g[:, 0]
    perto = g[np.linalg.norm(g - g[np.argmax(nota)], axis=1) <= 9]
    return perto[perto[:, 1] >= perto[:, 1].max() - 3.5].mean(0)


def nascimento(costela, sp):
    """Pontos do eixo da costela, em mm, da cartilagem para trás, no trecho em que o músculo nasce."""
    g = np.argwhere(costela) * sp
    d = np.linalg.norm(g - g[np.argmax(g[:, 1] - .25 * g[:, 0])], axis=1)
    p = [g[(d >= a) & (d < a + 5)].mean(0) for a in np.arange(0, NASCE_MM + 1, 5.0) if ((d >= a) & (d < a + 5)).any()]
    if len(p) < 3:
        return p

    frente = (p[0] - p[2]) / np.linalg.norm(p[0] - p[2])
    return [p[0] + frente * mm for mm in range(int(CARTILAGEM_MM), 0, -5)] + p


def espessura_do_maior(t, livre):
    """A espessura do peitoral maior onde o menor não pode estar atrás dele, levada por uma superfície lisa em (z, x) até onde os dois se encostam."""
    z, x = np.meshgrid(np.linspace(-1, 1, livre.shape[0]), np.linspace(-1, 1, livre.shape[1]), indexing="ij")
    B = np.stack([z ** i * x ** j for i in range(3) for j in range(3 - i)], -1)
    A, y, peso = B[livre], t[livre], np.ones(int(livre.sum()))
    for _ in range(25):
        c = np.linalg.lstsq(A * np.sqrt(peso)[:, None], y * np.sqrt(peso), rcond=None)[0]
        peso = np.where(y > A @ c, .3, .7)
    return np.clip(B @ c, 3.0, np.percentile(y, 95))


def leque(forma, sp, ponta, costelas, folga):
    """A sombra do menor vista de frente, em (z, x): do coracoide às costelas 2 a 5. x cresce para fora."""
    from PIL import Image, ImageDraw
    P = [nascimento(c, sp) for c in costelas]
    alto, terceira, baixo, (z, _y, x) = P[0], P[1], P[-1], ponta
    volta = [(z + 6, x + 6), (z - 25, x + 9), (baixo[-1][0], baixo[-1][2] + 10), (baixo[0][0] - 5, baixo[0][2]), (terceira[0][0], terceira[0][2] - 18), (alto[0][0], alto[0][2] - 14),
             (z - 6, x - 22), (z + 6, x - 8)]
    im = Image.new("L", (forma[2], forma[0]))
    ImageDraw.Draw(im).polygon([(b / sp[2], a / sp[0]) for a, b in volta], fill=1)
    return ndi.distance_transform_edt(np.asarray(im) == 0, sampling=(sp[0], sp[2])) <= folga


def colados(liso, maior, sombra, sp):
    """Por corte, de 0 a 1, o quanto o maior e o menor estão colados: onde há gordura entre as duas camadas, a rede já separa o maior sozinha."""
    vale, tras = maior.any(1) & sombra, np.argmax(maior, axis=1)
    zz, xx = np.mgrid[0:maior.shape[0], 0:maior.shape[2]]
    gordura, depois = np.zeros_like(vale), np.zeros_like(vale)
    for k in range(1, int(VAO_MM / sp[1]) + 1):
        h = liso[zz, np.maximum(tras - k, 0), xx]
        gordura |= h < 0
        depois |= gordura & (h > HU_CAMADA[0]) & (h < HU_CAMADA[1])
    n = vale.sum(1)
    junto = np.where(n > 5, 1 - (depois & vale).sum(1) / np.maximum(n, 1), np.nan)
    z, tem = np.arange(len(n)), np.isfinite(junto)
    if not tem.any():
        return np.ones(len(n))
    return ndi.gaussian_filter1d(np.clip((np.interp(z, z[tem], junto[tem]) - .35) / .3, 0, 1), 4 / sp[0], mode="nearest")


def frente_e_tras(maior, sp, sombra=None, cola=None):
    """Por coluna (z, x): onde o maior existe, a frente dele, a face de trás dele sozinho e o quanto a coluna está inclinada em relação à espessura.
    sombra: onde o menor pode estar atrás dele (leque); cola: o quanto os dois estão colados em cada corte (colados)."""
    ny, vale = maior.shape[1], maior.any(1)
    frente, tras = ny - 1 - np.argmax(maior[:, ::-1], axis=1), np.argmax(maior, axis=1)
    peso = ndi.gaussian_filter(vale.astype(np.float32), 3)
    lisa = ndi.gaussian_filter(np.where(vale, frente, 0).astype(np.float32), 3) / np.maximum(peso, 1e-3)
    dz, dx = np.gradient(lisa * sp[1], sp[0], sp[2])
    cos = np.where(vale, np.clip(1 / np.sqrt(1 + dz ** 2 + dx ** 2), .4, 1), 1)
    livre = ndi.binary_erosion(vale, iterations=3) & ~(np.zeros_like(vale) if sombra is None else sombra)
    if sombra is None or livre.sum() < 300:
        return vale, frente, tras, cos
    limite = np.maximum(tras, frente - espessura_do_maior((frente - tras + 1) * sp[1] * cos, livre) / (cos * sp[1]))
    limite = tras + (limite - tras) * (1 if cola is None else cola[:, None])
    return vale, frente, np.where(sombra, np.rint(limite), tras).astype(int), cos


def segunda_camada(carne, parede, vale, tras, cos, sp):
    """De frente para trás, a partir da face de trás do maior: um vão de gordura, a camada de músculo e onde ela acaba. (começo, espessura em mm) por coluna."""
    nz, _ny, nx = carne.shape
    zz, xx = np.mgrid[0:nz, 0:nx]
    comeca, acaba, estado = np.full(vale.shape, -1), np.full(vale.shape, -1), np.where(vale, 0, 3)
    for k in range(int((VAO_MM + CAMADA_MM) / sp[1] / .4) + 1):
        y = tras - 1 - k
        yy = np.maximum(y, 1)
        c = carne[zz, yy, xx] & (y >= 1)
        novo = (estado == 0) & c & carne[zz, yy - 1, xx]
        comeca[novo], estado[novo] = y[novo], 1
        fim = (estado == 1) & (~c | ((comeca - y) * sp[1] * cos > CAMADA_MM))
        acaba[fim], estado[fim] = y[fim] + 1, 2
        estado[(estado == 0) & (((k + 1) * sp[1] * cos > VAO_MM) | parede[zz, yy, xx])] = 3
    return comeca, np.where(estado == 2, (comeca - acaba + 1) * sp[1] * cos, 0)


def ate_o_coracoide(m, carne, ponta, sp):
    """Lá em cima o menor deixa o maior e segue para trás: o último corte bom é levado até a ponta do osso, afinando, e fica o que é músculo."""
    alto, fim, passo = int(round((ponta[0] - SOBE_MM) / sp[0])), int(round(ponta[0] / sp[0])), 2 / sp[1]
    baixo = max(0, alto - int(round(18 / sp[0])))
    for z in range(baixo, min(alto + 1, len(m))):
        m[z] &= ndi.binary_dilation(ndi.binary_opening(m[z], iterations=max(1, int(round(1.5 * passo)))))
    area = m[baixo:alto + 1].sum((1, 2))
    if not area.any():
        return m
    z0 = baixo + int(np.flatnonzero(area >= .75 * np.median(area[area > 0]))[-1])
    m[z0 + 1:] = False
    g = np.argwhere(maior_peca(m[z0][None])[0])
    c0, alvo = g.mean(0), ponta[1:] / sp[1:]
    yx = np.stack(np.mgrid[0:m.shape[1], 0:m.shape[2]])
    for z in range(z0 + 1, min(fim + 1, len(m))):
        f = (z - z0) / (fim - z0)
        c, afina = c0 + (alvo - c0) * f, 1 - .7 * f
        de = c0[:, None, None] + (yx - c[:, None, None]) / afina
        m[z] = ndi.map_coordinates(m[z0].astype(np.float32), de, order=1) > .5
    perto = longe(~m, sp) <= 3
    m[z0 + 1:] = (perto & carne)[z0 + 1:]
    return m


def peitoral_menor(hu, sp, maior, ponta, escapula, costelas, pulmao, osso, alheio):
    """O peitoral menor de um lado, com x crescendo para fora. ponta: a do coracoide, em mm; costelas: as de COSTELAS, na ordem; osso: costelas, esterno e cartilagens;
    alheio: o que já tem dono."""
    sp = np.asarray(sp, float)
    parede = fechar(pulmao | osso, sp, GAIOLA_MM) | alheio | escapula
    liso = ndi.gaussian_filter(hu.astype(np.float32), .8 / sp)
    carne = (liso > HU_CAMADA[0]) & (liso < HU_CAMADA[1]) & ~parede & (longe(~vaso_claro(liso, parede), sp) > 1.0)
    sombra = leque(maior.shape, sp, ponta, costelas, 8)
    vale, _frente, tras, cos = frente_e_tras(maior, sp, sombra, colados(liso, maior, sombra, sp))
    comeca, grosso = segunda_camada(carne, parede, vale & sombra, tras, cos, sp)
    tem = comeca >= 0
    if tem.sum() < 40:
        return np.zeros_like(maior)
    teto = 1.35 * _da_vizinhanca(np.where(tem, grosso, np.nan), [int(round(12 / sp[0])), int(round(12 / sp[2]))], 45) + 1.5
    grosso = np.where(tem, np.fmin(grosso, teto), 0)
    sombra = maior_peca(ndi.gaussian_filter((grosso >= MENOR_FINO_MM).astype(np.float32), (2.5 / sp[0], 2.5 / sp[2]))[None] > .5)[0]
    y = np.arange(maior.shape[1])[None, :, None]
    m = (y <= comeca[:, None]) & (y > (comeca - grosso / (cos * sp[1]))[:, None]) & (sombra & tem)[:, None]
    m = ate_o_coracoide(m, (liso > HU_MUSCULO[0]) & (liso < HU_MUSCULO[1]) & ~parede & ~maior, ponta, sp)

    borda = ndi.gaussian_filter(longe(m, sp) - longe(~m, sp), 1.8 / sp)
    return maior_peca(sem_ilhas((borda > -.25) & ~parede & (liso > -40), .35))




class Vizinhos(Mapping):
    """As máscaras dos vizinhos, feitas na hora em que são lidas: são mais de cinquenta, e juntas não cabem na memória do notebook."""

    def __init__(self, base, rede, nomes):
        tem, tem_rede = set(np.unique(base).tolist()), set() if rede is None else set(np.unique(rede).tolist())
        self.de = {n: base if VALOR[n] in tem else rede for n in nomes if n in VALOR and (VALOR[n] in tem or VALOR[n] in tem_rede)}

    def __getitem__(self, nome):
        return self.de[nome] == VALOR[nome]

    def __contains__(self, nome):
        return nome in self.de

    def __iter__(self):
        return iter(self.de)

    def __len__(self):
        return len(self.de)


def vasos(hu, base, rede, sp, dizer, lados=LADOS, prazo_s=600):
    """{nome: máscara} dos vasos do pescoço e do tórax alto refeitos, e o que o código avisou. Os do outro lado só servem de parede."""
    import radai_vasos as V
    quais = tuple(v for v, _o in V.VASOS_DA_SERIE if not v.startswith("iliac_") and not v.endswith(tuple("_" + l for l in LADOS if l not in lados)))
    alvo = np.isin(base, [VALOR[v] for v in quais])
    if not alvo.any():
        return {}, {}
    z0 = max(0, int(np.flatnonzero(alvo.any((1, 2)))[0] - round(60 / sp[0])))
    b, r = base[z0:], None if rede is None else rede[z0:]
    nomes = dict.fromkeys([*quais, *(o for _v, o in V.VASOS_DA_SERIE), *V.BARREIRAS, *V.ENCOSTAM])
    masks = ChainMap({f"lung_{lado}": np.isin(b, [VALOR[n] for n in lobos]) for lado, lobos in LOBOS.items()}, Vizinhos(b, r, nomes))
    notas = V.na_serie(masks, [float(x) for x in sp], hu[z0:].astype(np.float32), log=dizer, prazo_s=prazo_s, so=quais)
    fora = {}
    for nome in quais:
        if nome in masks:
            fora[nome] = np.zeros(base.shape, bool)
            fora[nome][z0:] = masks[nome]
    return fora, notas


def caixa(m, sp, mm):
    """O recorte que contém a máscara com a folga dada, dentro da TC."""
    cx = []
    for e in range(3):
        k = np.flatnonzero(m.any(tuple(i for i in range(3) if i != e)))
        f = int(np.ceil(mm / sp[e]))
        cx.append(slice(max(0, k[0] - f), min(m.shape[e], k[-1] + f + 1)))
    return tuple(cx)


def esofago(hu, base, sp, grade, dizer):
    import radai_esofago as E
    inteiro = base == VALOR["esophagus"]
    if not inteiro.any():
        return {}, {}

    cx = caixa(inteiro, sp, 60)
    b = base[cx]
    masks = {n: m for n in {"esophagus", "trachea", "stomach", *E.NUNCA, *E.CEDEM} if n in VALOR and (m := b == VALOR[n]).any()}
    antes = masks["esophagus"]
    notas = E.na_serie(masks, grade, hu[cx].astype(np.float32), log=dizer)
    if masks["esophagus"] is antes:
        return {}, notas
    fora = {}
    for n in ("esophagus", "trachea"):
        if n in masks:
            fora[n] = base == VALOR[n]
            fora[n][cx] = masks[n]
    return fora, notas


def mamas(hu, base, rede, sp, grade, dizer):
    import radai_constructs as C
    if rede is None:
        return {}
    corpo = maior_peca(hu > -300)
    corpo = np.stack([ndi.binary_fill_holes(c) for c in corpo])
    firme = np.isin(base, [v for n, v in VALOR.items() if n.startswith(("lung_", "rib_", "clavicula_", "humerus_")) or n == "sternum"])
    antes = {l: rede == VALOR[f"breast_{l}"] for l in LADOS}
    fora = {}
    for l, outro in zip(LADOS, LADOS[::-1]):
        if antes[l].any():
            fora[f"breast_{l}"] = C.alisar_a_mama(antes[l], corpo, firme | antes[outro], grade, log=dizer)[0]
    return fora


def maiores(hu, base, musculos, sp, lados=LADOS):
    """O peitoral maior de cada lado, inteiro."""
    osso = np.isin(base, [v for n, v in VALOR.items() if n.startswith(("rib_", "clavicula", "scapula", "humerus", "sternum", "costal_cart"))])
    fora = {}
    for lado, sentido in ((l, {"left": -1, "right": 1}[l]) for l in LADOS if l in lados):
        do_lado = lambda n: base == VALOR[f"{n}_{lado}"]
        s = musculos == VALOR[f"pectoralis_major_{lado}"]
        fora[f"pectoralis_major_{lado}"] = peitoral_maior(hu, sp, s, do_lado("clavicula"), do_lado("humerus"), do_lado("scapula"), osso, ((base > 0) & ~osso) | ((musculos > 0) & ~s), sentido)
    return fora


def menores(hu, base, musculos, sp, dizer, lados=LADOS):
    """O peitoral menor de cada lado, cada um no seu recorte e espelhado para que x cresça para fora. O que o maior tomou dele volta."""
    fora = {}
    valores = lambda *ini: [v for n, v in VALOR.items() if n.startswith(ini)]
    for lado in (l for l in LADOS if l in lados):
        vira = slice(None, None, -1) if lado == "left" else slice(None)
        H, B, M = hu[:, :, vira], base[:, :, vira], musculos[:, :, vira]
        escapula, maior = B == VALOR[f"scapula_{lado}"], M == VALOR[f"pectoralis_major_{lado}"]
        costelas = [B == VALOR[f"rib_{lado}_{n}"] for n in COSTELAS]
        if not escapula.any() or not maior.any() or any(not c.any() for c in costelas):
            dizer(f"peitoral menor {lado}: falta a escápula, o peitoral maior ou uma das costelas 2 a 5")
            continue
        ponta = coracoide(escapula, sp)
        z0, z1 = np.flatnonzero(costelas[-1].any((1, 2)))[0] - 12 / sp[0], (ponta[0] + 15) / sp[0]
        cx = [slice(max(0, int(z0)), min(len(hu), int(z1)))]
        for eixo in (1, 2):
            k = np.flatnonzero((escapula | maior).any(tuple(e for e in range(3) if e != eixo)))
            cx.append(slice(max(0, k[0] - 3), min(hu.shape[eixo], k[-1] + 4)))
        cx = tuple(cx)
        b, mus = B[cx], M[cx]
        osso = np.isin(b, valores(f"rib_{lado}", "sternum", "costal_cartilages"))
        pulmao = np.isin(b, [VALOR[n] for n in LOBOS[lado]])
        alheio = ((mus > 0) & ~maior[cx]) | np.isin(b, valores("clavicula", "humerus", "subclavian", "brachiocephalic", "vertebrae", "heart"))
        m = peitoral_menor(H[cx], sp, maior[cx], ponta - [c.start * s for c, s in zip(cx, sp)], escapula[cx], [c[cx] for c in costelas], pulmao, osso, alheio)
        if m.any():
            cheia = np.zeros(hu.shape, bool)
            cheia[cx] = m
            fora[f"pectoralis_minor_{lado}"] = cheia[:, :, vira]
    return fora


def acabar(hu, mapa, rede, ombro, sp, grade, lados=LADOS, com_mamas=True, prazo_dos_vasos_s=600, dizer=lambda _t: None,
           marcar=lambda _nome: None, tentar=lambda _nome, conta, _sem: conta()):
    """O mapa de órgãos com as vizinhas da axila refeitas, em [z, y, x]: z para a cabeça, y para a frente e x para a direita do paciente.

    mapa: os órgãos da rede de corpo inteiro; é alterado no lugar. rede: mamas, músculos do tronco e do pescoço e os vasos do pescoço; ombro: os músculos da escápula,
    ou None sem essa rede. Os dois com os valores de radai_axila_mapa. lados: de que lado o peitoral maior é completado, o menor é procurado e os vasos são refeitos.
    marcar(nome) é chamado no fim de cada etapa. tentar(nome, conta, sem) decide o que fazer com a etapa que falha: aqui ela para tudo.

    Devolve as estruturas refeitas ({nome: de que etapa ela veio}), o que cada etapa anotou e os valores dos músculos somados das duas redes.
    """
    from radai_alisa3d import alisar_rotulos
    notas, duas, de = {}, [], {}
    tronco = [VALOR[f"{n}_{l}"] for n in DO_TRONCO for l in LADOS]
    musculos = alisar_rotulos(np.where(np.isin(rede, tronco), rede, 0).astype(np.uint8), sp, None, ALISA_TRONCO_MM, planas=False)
    if ombro is not None:
        ombro = alisar_rotulos(ombro, sp, None, ALISA_ESCAPULA_MM, planas=False)
        for v in [VALOR[f"{n}_{l}"] for n in DAS_DUAS for l in LADOS]:
            m, do_ombro = musculos == v, ombro == v
            ombro[do_ombro] = 0
            musculos[juntar(m, do_ombro & (musculos == 0), sp) & ((musculos == 0) | m)] = v
            if m.any() and do_ombro.any():
                duas.append(v)
    marcar("musculos")
    outros = musculos if ombro is None else np.where(musculos > 0, musculos, ombro)
    for nome, m in tentar("peitoral maior", lambda: maiores(hu, mapa, outros, sp, lados), {}).items():
        musculos[m] = VALOR[nome]
    marcar("peitoral_maior")
    dos_vasos, n = tentar("vasos", lambda: vasos(hu, mapa, rede, sp, dizer, lados, prazo_dos_vasos_s), ({}, {}))
    notas.update(n)
    marcar("vasos")
    do_esofago, n = tentar("esôfago", lambda: esofago(hu, mapa, sp, grade, dizer), ({}, {}))
    notas.update(n)
    marcar("esofago")
    as_mamas = mamas(hu, mapa, rede, sp, grade, dizer) if com_mamas else {}
    marcar("mamas")
    dos_menores = tentar("peitoral menor", lambda: menores(hu, mapa, musculos, sp, dizer, lados), {})
    marcar("peitoral_menor")

    mapa[np.isin(mapa, [VALOR[n] for n in (*dos_vasos, *do_esofago)])] = 0
    for nome, m in do_esofago.items():
        mapa[m & (mapa == 0)] = VALOR[nome]
        de[nome] = "esophagus"
    for nome, m in dos_vasos.items():
        mapa[m & (mapa == 0)] = VALOR[nome]
        de[nome] = "vasos"
    luz = mapa == VALOR["trachea"]
    if luz.any():
        j = caixa(luz, sp, 6)
        mapa[j][(mapa[j] == 0) & (longe(~luz[j], sp) <= PAREDE_DA_TRAQUEIA_MM)] = VALOR["trachea"]
        de["trachea"] = "trachea"
    maior = np.zeros(mapa.shape, bool)
    for l in LADOS:
        maior |= musculos == VALOR[f"pectoralis_major_{l}"]
    livre = mapa == 0
    mapa[livre] = musculos[livre]
    for nome, m in dos_menores.items():
        mapa[m & ((mapa == 0) | maior & livre)] = VALOR[nome]
        de[nome] = "menor"
    if ombro is not None:
        livre = mapa == 0
        mapa[livre] = ombro[livre]
    for nome, m in as_mamas.items():
        mapa[m & (mapa == 0)] = VALOR[nome]
        de[nome] = "mama"
    for n in DO_TRONCO + DA_ESCAPULA:
        for l in LADOS:
            de[f"{n}_{l}"] = "escapula" if n in DA_ESCAPULA else "pescoco" if "scalene" in n or "mastoid" in n else "tronco"
    return de, notas, duas
