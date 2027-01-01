"""Os cinco níveis da drenagem axilar por código: I, II com o interpeitoral, III, IV (supraclavicular) e mamária interna.

As regras foram conferidas com ESTRO 2015, RTOG 2009 e RADCOMP; cada uma está ao lado da função que a cumpre.
Os níveis I a III moram aqui; o IV, em radai_axila_iv; a mamária interna, em radai_axila_mamaria.

Lê o mapa de órgãos já com o acabamento de radai_axila_vizinhas.
Embaixo, o I e a mamária interna param em FIM_I e FIM_MAMARIA; "quarta" é o limite dos atlas.
Matrizes [z, y, x]. Saída de IA é rascunho sujeito a revisão médica.
"""
import traceback

import numpy as np
from scipy import ndimage as ndi

from radai_axila_mapa import FIM_I, FIM_MAMARIA, VALOR
from radai_axila_vizinhas import COSTELAS, LOBOS, SOBE_MM, colados, coracoide, frente_e_tras, leque, longe, maior_peca, nascimento

NIVEIS = {1: "nivel_1", 2: "nivel_2", 3: "nivel_3", 4: "nivel_4", 5: "mamaria_interna"}


TOPO_MM = 9.0
ACIMA_DA_ARTERIA_MM = 10.0
TOPO_I_MM, TOPO_I_VARIA_MM = 22.0, 8.0
MENOR_LARGO_MM = 12.0
MENOR_CURTO_MM, MENOR_RALO = 60.0, .35
MENOR_MM, MENOR_FORA_MM, MENOR_DENTRO_MM = 80.0, -4.0, -13.0
RESERVA_DENTRO_MM = 9.0
MENOR_DESVIO_MM = 15.0
LATERAL_MM = 6.5
MEDIAL_MM = 3.5
CLAVICULA_MM = 4.5
ATRAS_II_MM, ATRAS_III_MM = 9.0, 2.5
FUNDO_MM, FRENTE_MM = 3.5, 1.5
FUNDURA_MM = 32.0
SALIENCIA_MM = 12.0
RECUO_MM = 45.0
ABAIXO_DA_QUARTA_MM = 3.0
CURVA = .012
OSSO_MM = 1.5
ARCO_MM = 28.0
PAREDE_MM = {1: 2.0, 2: 1.5, 3: 1.25}
LINHA_MM = 4.5
CANTO_MM, CANTO_I_MM = 1.5, (10.0, 8.0, 6.0, 4.0)
MUSCULO_MM = 4.0
AFUNILA_MM = 12.0
SOBRA_MM2, PONTA_MM2 = 80.0, 50.0
LASCA_MM3, ILHOTA_MM2 = 600.0, 25.0
AFINA_MM, AFINA = 12.0, .2
BORDA_MM = dict(fecha=20.0, abre=8.0, alisa=4.0, linha=3.0, pulmao=3.0)
DENSOS = 6


JUNTOS_MM = 1.5
SOBE_JUNTO_MM, SOBE_III_MM = 3.0, 13.0
JUNTA_MM = 12.0
FRESTA_MM = 2.5
EMENDA_MM = 8.0
LISO_MM = (1.5, 1.0, 1.0)


class Lado:
    """Um lado do tórax, espelhado para que x cresça sempre para fora. Matrizes [z, y, x]: z para a cabeça, y para a frente. Recorte de trabalho em self.cx."""

    def __init__(self, hu, mapa, sp, lado, corte=None):
        self.lado, self.outro, self.sp = lado, "left" if lado == "right" else "right", np.asarray(sp, float)
        vira = slice(None) if lado == "right" else slice(None, None, -1)
        self.hu, self.mapa, self.vira = hu[:, :, vira], mapa[:, :, vira], vira
        self.cx = corte or tuple(slice(0, n) for n in self.mapa.shape)

    def valores(self, *nomes):
        """Os valores das estruturas. Nome terminado em _ ganha o lado de trabalho; em _o, o outro lado; em *, tudo o que começa assim."""
        v = []
        for n in nomes:
            if n.endswith("*"):
                v += [x for k, x in VALOR.items() if k.startswith(n[:-1])]
            else:
                v.append(VALOR[n[:-1] + self.outro if n.endswith("_o") else n + self.lado if n.endswith("_") else n])
        return v

    def de(self, *nomes):
        return np.isin(self.mapa[self.cx], self.valores(*nomes))

    def costela(self, *quais):
        return np.isin(self.mapa[self.cx], [VALOR[f"rib_{self.lado}_{n}"] for n in quais])

    @property
    def img(self):
        return self.hu[self.cx]

    def volta(self, m):
        """A máscara do recorte na grade da TC."""
        cheia = np.zeros(self.mapa.shape, bool)
        cheia[self.cx] = m
        return cheia[:, :, self.vira]




def ao_longo(v, sp, mm):
    """Uma medida por corte, sem salto: completa os cortes sem valor pelos vizinhos e alisa."""
    z, tem = np.arange(len(v)), np.isfinite(v)
    if not tem.any():
        return v
    v = np.interp(z, z[tem], ndi.median_filter(v[tem], 5, mode="nearest"))
    return ndi.gaussian_filter1d(v, mm / sp, mode="nearest")


def borda_em_x(m, pct):
    """Por corte, o x abaixo do qual está a parte pedida dos voxels."""
    return np.array([np.percentile(np.nonzero(c)[1], pct) if c.any() else np.nan for c in m])


def reta(a, b, z):
    """O x da reta entre dois pontos (z, y, x) em cada corte, sem passar das pontas."""
    (za, _, xa), (zb, _, xb) = sorted((tuple(a), tuple(b)))
    return np.interp(z, [za, zb], [xa, xb])


def marcos_do_tronco(L):
    """Os pontos de referência do lado, em mm na grade inteira: ponta do coracoide, corte em que o peitoral menor acaba, nascimento da 2ª, da 3ª e da 5ª costela."""
    sp, m = L.sp, {}
    escapula, menor = L.de("scapula_"), L.de("pectoralis_minor_")
    if not escapula.any():
        raise ValueError(f"sem escápula do lado {L.lado}")
    m["coracoide"] = coracoide(escapula, sp)
    m["coracoide_no_campo"] = bool(m["coracoide"][0] < (escapula.shape[0] - 3) * sp[0])
    for n in (2, 3, 5):
        c = L.costela(n)
        if c.any():
            m[f"costela_{n}"] = nascimento(c, sp)
            if not c[:2].any():
                m.setdefault("inteiras", []).append(n)
    larga = (menor.any(1).sum(1) * sp[2]) >= MENOR_LARGO_MM
    if larga.any():

        z = int(np.argmax(menor.any(1).sum(1)))
        while z > 0 and larga[max(0, z - 3):z].any():
            z -= 1
        m["base"] = float(z * sp[0])
    return m


ALTURAS = np.linspace(0, 1, 11)


def bordas_do_menor(menor, m, sp, base=None):
    """Por corte: a parte da altura do coracoide (0) ao fim do músculo (1), as retas do coracoide à 5ª e à 3ª costela, as duas bordas do músculo e a largura dele. Em mm."""
    z, p = np.arange(len(menor)) * sp[0], m["coracoide"]
    retas = [reta(p, m[f"costela_{n}"][k], z) for n, k in ((5, -1), (3, min(2, len(m["costela_3"]) - 1)))]
    base = m["base"] if base is None else base
    return (p[0] - z) / max(p[0] - base, 1), *retas, borda_em_x(menor, 98) * sp[2], borda_em_x(menor, 1) * sp[2], menor.any(1).sum(1) * sp[2]


def perfil_do_menor(L, m):
    """O comprimento do peitoral menor deste lado e a distância das bordas dele às duas retas, por altura. None onde ele falta, está cortado ou sumiu atrás de metal."""
    if "base" not in m or not m["coracoide_no_campo"] or m["coracoide"][0] - m["base"] < MENOR_CURTO_MM or "costela_3" not in m or "costela_5" not in m:
        return None
    alto, r5, r3, fora, dentro, largo = bordas_do_menor(L.de("pectoralis_minor_"), m, L.sp)
    dele = (alto > TOPO_MM / (m["coracoide"][0] - m["base"])) & (alto <= 1)
    if (largo[dele] < MENOR_LARGO_MM).mean() > MENOR_RALO:
        return None
    k = dele & np.isfinite(fora) & (largo >= MENOR_LARGO_MM)
    ordem = np.argsort(alto[k])
    return dict(comprimento=float(m["coracoide"][0] - m["base"]), fora=np.interp(ALTURAS, alto[k][ordem], (fora - r5)[k][ordem]), dentro=np.interp(ALTURAS, alto[k][ordem], (dentro - r3)[k][ordem]))


def menor_de_reserva(m, outro):
    """Completa os marcos do lado em que o peitoral menor não serve: o perfil do outro lado ou, sem ele, a medida comum. m muda no lugar; devolve de onde veio."""
    # GUARDA: costela cortada pelo fim da TC nasce no lugar errado, e as divisas estimadas por ela também.
    if not {3, 5} <= set(m.get("inteiras", ())):
        return None
    m["perfil"] = outro or dict(comprimento=MENOR_MM, fora=np.full(len(ALTURAS), MENOR_FORA_MM), dentro=np.full(len(ALTURAS), MENOR_DENTRO_MM))
    m["base"] = float(m["coracoide"][0] - m["perfil"]["comprimento"])
    return "pelo outro lado, espelhado" if outro else "pelas costelas e pelo coracoide"


def bordas_para_os_niveis(menor, m, sp):
    """As bordas de fora e de dentro do peitoral menor por corte, em voxels. Com perfil de reserva, só fica do rótulo o que está perto da estimativa."""
    if "perfil" not in m:
        return borda_em_x(menor, 98), borda_em_x(menor, 1)
    alto, r5, r3, fora, dentro, largo = bordas_do_menor(menor, m, sp)
    por_fora, por_dentro = (r + np.interp(alto, ALTURAS, m["perfil"][k]) for r, k in ((r5, "fora"), (r3, "dentro")))
    bom = (largo >= MENOR_LARGO_MM) & (np.abs(fora - por_fora) < MENOR_DESVIO_MM) & (np.abs(dentro - por_dentro) < MENOR_DESVIO_MM)
    dele = (alto >= 0) & (alto <= 1)
    return tuple(np.where(dele, np.where(bom, a, b), np.nan) / sp[2] for a, b in ((fora, por_fora), (dentro, np.minimum(por_dentro, por_fora - MENOR_LARGO_MM))))


def recorte_do_tronco(L, m):
    """Do nível I ao topo do II, do meio do esterno à pele."""
    sp = L.sp
    meio = np.nonzero(L.de("sternum").any((0, 1)))[0]
    maior = np.nonzero(L.de("pectoralis_major_").any((0, 2)))[0]
    z0, z1 = (m["base"] - 60) / sp[0], (m["coracoide"][0] + 15) / sp[0]
    y0, y1 = (m["coracoide"][1] - 60) / sp[1], maior[-1] + 4
    return tuple(slice(max(0, int(a)), min(n, int(b))) for a, b, n in zip((z0, y0, meio.mean()), (z1, y1, 1e6), L.mapa.shape))


def face_de_tras(maior, sp, sombra, cola):
    """Por coluna (z, x), o último y do peitoral maior sozinho: alisado e levado para fora dele, e o de cada coluna. E onde ele existe."""
    vale, _f, tras, _c = frente_e_tras(maior, sp, sombra, cola)
    perto = ndi.distance_transform_edt(~vale, sampling=(sp[0] * 4, sp[2]), return_distances=False, return_indices=True)
    cheia = tras[tuple(perto)].astype(np.float32)
    return ndi.gaussian_filter(ndi.median_filter(cheia, 3), (1.5 / sp[0], 1.5 / sp[2])), tras, vale


def pontas_de_fora(L, vale, face, sp):
    """Por corte: a ponta lateral do peitoral maior (x, y) e o x da borda do latíssimo voltada para a axila, as duas pontas da prega."""
    nz, nx = vale.shape
    xt = ao_longo(np.array([np.flatnonzero(v)[-1] if v.any() else np.nan for v in vale]), sp[0], 6)
    yt = np.array([face[z, int(round(np.clip(xt[z], 0, nx - 1)))] for z in range(nz)]) if np.isfinite(xt).any() else xt
    xa = np.full(nz, np.nan)
    for z, c in enumerate(L.de("latissimus_dorsi_")):
        y, x = np.nonzero(c)
        if len(y) > 20:
            xa[z] = np.percentile(x[y >= np.percentile(y, 85)], 10)
    return xt, yt, ao_longo(xa, sp[0], 9)


def eixo_da_arteria(L, sp):
    """O y do eixo da artéria subclávia-axilar em cada x, prolongado para os lados, e os cortes dela em cada x."""
    a = L.de("subclavian_artery_")
    nx = a.shape[2]
    if a.sum() < 50:
        return None
    y, topo, meio = np.full(nx, np.nan), np.full(nx, np.nan), np.full(nx, np.nan)
    for x in np.flatnonzero(a.any((0, 1))):
        z, yy = np.nonzero(a[:, :, x])
        y[x], topo[x], meio[x] = yy.mean(), z.max(), z.mean()
    com = np.flatnonzero(np.isfinite(y))
    fim = com[com >= com[-1] - 10 / sp[2]]
    return dict(y=ao_longo(y, sp[2], 4), alto=float(np.nanmax(topo)), sai=float(np.nanmean(meio[fim])), x=(int(com[0]), int(com[-1])))


def fundo_do_um(L, sp, fora, xt, base, topo):
    """O y da linha de trás do I por corte: reta entre a ponta da frente do latíssimo, embaixo, e a face da frente do subescapular, em cima."""
    nz = len(fora)
    def frente(m, z0, z1, x0, x1):
        v = []
        for z in range(max(0, int(z0)), min(nz, int(z1) + 1)):
            if np.isfinite(x0[z] + x1[z]):
                y = np.nonzero(m[z][:, max(0, int(x0[z])):max(0, int(x1[z]) + 1)])[0]
                v += [y.max()] if len(y) else []
        return float(np.median(v)) if v else np.nan
    dez = 15 / sp[0]
    em_cima = frente(L.de("subscapularis_"), topo - dez, topo, fora, xt + 10 / sp[2]) + FUNDO_MM / sp[1]
    embaixo = frente(L.de("latissimus_dorsi_"), base, base + dez, xt, xt + 45 / sp[2]) + FRENTE_MM / sp[1]
    if not np.isfinite(em_cima + embaixo):
        return np.full(nz, np.fmax(em_cima, embaixo))
    return np.interp(np.arange(nz), [base, topo], [min(em_cima, embaixo), em_cima])


def arco_da_parede(L, sp):
    """Quantos mm cada voxel está para fora de um arco liso que encosta nas costelas e passa por fora dos intercostais; negativo por dentro."""
    k = [int(np.ceil(ARCO_MM / s)) + 2 for s in sp]
    caixa_toracica = L.de(*LOBOS[L.lado]) | L.de(f"rib_{L.lado}*", "sternum", "costal_cartilages")
    # GUARDA: para os lados e para baixo o tórax segue além do recorte; para cima ele acaba. Repetir o corte de cima tamparia a passagem do III para o IV.
    g = np.pad(np.pad(caixa_toracica, [(k[0], 0), (k[1], k[1]), (k[2], k[2])], mode="edge"), [(0, k[0]), (0, 0), (0, 0)])
    g = longe(longe(~g, sp) <= ARCO_MM, sp) > ARCO_MM
    d = ndi.gaussian_filter(longe(~g, sp) - longe(g, sp), 2 / sp)
    return d[tuple(slice(q, -q) for q in k)]


def ponta_da_primeira(L, sp):
    """Por corte, x e y da ponta de dentro do arco da frente da 1ª costela. Por dentro dela, o que está mais atrás já é mediastino."""
    x, y = np.full((2, L.img.shape[0]), np.nan)
    for z, c in enumerate(L.costela(1)):
        p, n = ndi.label(c)
        pecas = [q for q in (np.nonzero(p == i) for i in range(1, n + 1)) if len(q[0]) > 5]
        if pecas:
            yy, xx = max(pecas, key=lambda q: q[0].max())
            x[z], y[z] = xx.min(), yy[xx <= xx.min() + 2 / sp[2]].mean()
    return x, y


def do_musculo_solto(L, sp):
    """Músculo que nenhuma rede separou, como o coracobraquial: o que tem o número de músculo e é mais grosso que um vaso."""
    liso = ndi.gaussian_filter(L.img.astype(np.float32), 1.0 / sp)
    carne = (liso > 10) & (liso < 130)
    miolo = longe(carne, sp) > 6.5
    return carne & (longe(~miolo, sp) <= 6.5) if miolo.any() else miolo


def disco(c, sp, mm):
    """Abertura de um corte com um disco: arredonda os cantos."""
    d = longe(np.pad(c, 1), sp[1:])
    return (longe(~(d > mm), sp[1:]) <= mm)[1:-1, 1:-1] & c if d.max() > mm else np.zeros_like(c)


def arredondar(m, sp, raios, guarda=.82):
    """Corte a corte, o maior disco que ainda guarda a forma."""
    fora = m.copy()
    for z in np.flatnonzero(m.any((1, 2))):
        for mm in raios:
            c = disco(m[z], sp, mm)
            if c.sum() >= guarda * m[z].sum():
                fora[z] = c
                break
    return fora


def sem_quinas(m, sp, linha):
    """Arredonda só os cantos do fundo: o maior disco que ainda guarda a faixa de trás de cada corte. A cunha da frente, entre o músculo e a parede, fica."""
    fora, y = m.copy(), np.arange(m.shape[1])[:, None]
    for z in np.flatnonzero(m.any((1, 2))):
        faixa = m[z] & (y < linha[z] + CANTO_I_MM[0] / sp[1])
        for mm in CANTO_I_MM[1:]:
            c = disco(m[z], sp, mm)
            if faixa.any() and (c & faixa).sum() >= .75 * faixa.sum():
                fora[z] = c | m[z] & ~faixa
                break
    return fora


def inteiros(m, sp):
    """Corte a corte, uma peça só: liga o que está quase encostado e deixa o resto."""
    fora = np.zeros_like(m)
    for z in np.flatnonzero(m.any((1, 2))):
        p, n = ndi.label(longe(~m[z], sp[1:]) <= 1.6)
        fora[z] = m[z] & (p == 1 + int(np.argmax(np.bincount(p[m[z]], minlength=n + 1)[1:])))
    return fora


def sem_furinhos(m, sp):
    """Corte a corte, fecha o furo menor que ILHOTA_MM2."""
    for c in m:
        if c.any():
            p, n = ndi.label(ndi.binary_fill_holes(c) & ~c)
            if n:
                c |= (np.bincount(p.ravel()) * sp[1] * sp[2] < ILHOTA_MM2)[p] & (p > 0)
    return m


def sem_ilhotas(niveis, sp):
    """Corte a corte, o pedacinho de um nível que a divisa deixou do outro lado passa para o nível em que ele encosta. Muda no lugar."""
    cruz = np.ones((3, 3), bool)
    for k, m in niveis.items():
        for z in np.flatnonzero(m.any((1, 2))):
            p, n = ndi.label(m[z])
            if n < 2:
                continue
            tam = np.bincount(p.ravel())
            tam[0] = 0
            for i in np.flatnonzero((tam > 0) & (tam < tam.max()) & (tam * sp[1] * sp[2] < ILHOTA_MM2)):
                q = p == i
                volta = ndi.binary_dilation(q, cruz) & ~q
                toque = {j: int((v[z] & volta).sum()) for j, v in niveis.items() if j != k}
                j = max(toque, key=toque.get)
                m[z][q] = False
                if toque[j]:
                    niveis[j][z][q] = True


def sem_lascas(m, sp):
    """As peças grandes do nível. Cada corte já tem uma peça só: a segunda peça é outro trecho de cortes, que o metal ou o músculo cortado deslocou, e não sobra."""
    p, n = ndi.label(m, np.ones((3, 3, 3), bool))
    if n < 2:
        return m
    v = np.bincount(p.ravel())
    v[0] = 0
    return ((v * sp.prod() >= LASCA_MM3) | (v == v.max()))[p] & (p > 0)


def afinado(m, sp):
    """O nível acaba embaixo em ponta: nos primeiros AFINA_MM, cada corte guarda só uma parte da seção, que cresce até ela inteira: a mais perto do meio."""
    cortes = np.flatnonzero(m.any((1, 2)))
    if not len(cortes):
        return m
    cheio = cortes[0] + int(round(AFINA_MM / sp[0]))
    if cheio >= cortes[-1]:
        return m
    m, area = m.copy(), m[cheio].sum()
    for z in range(cheio - 1, cortes[0] - 1, -1):
        cabe = int(area * (AFINA + (1 - AFINA) * (z - cortes[0]) / (cheio - cortes[0])))
        if m[z].sum() > cabe:
            fundura = longe(np.pad(m[z], 1), sp[1:])[1:-1, 1:-1]
            y, x = np.nonzero(m[z])
            cy, cx = np.average(y, weights=fundura[y, x]), np.average(x, weights=fundura[y, x])
            i = np.argmin(np.hypot((y - cy) * sp[1], (x - cx) * sp[2]) - fundura[y, x])
            r = np.hypot((y - y[i]) * sp[1], (x - x[i]) * sp[2])
            sai = r > np.partition(r, cabe)[cabe]
            m[z][y[sai], x[sai]] = False
    return m


def ao_longo_do_arco(arco, sp):
    """Para cada (y, x), o comprimento em mm ao longo da parede do tórax, que cresce para fora: o ângulo em volta do meio do hemitórax vezes o raio da parede."""
    _z, y, x = np.nonzero((arco > 0) & (arco <= sp[2]))
    y, x = y * sp[1], x * sp[2]
    a, b, c = np.linalg.lstsq(np.stack([2 * y, 2 * x, np.ones(len(y))], 1), y * y + x * x, rcond=None)[0]
    Y, X = np.ogrid[0:arco.shape[1], 0:arco.shape[2]]
    return np.sqrt(c + a * a + b * b) * np.arctan2(X * sp[2] - b, Y * sp[1] - a)


def borda_continua(tudo, s, linha, fica, sp):
    """A borda de dentro e a de baixo sem dentes: mudam devagar de um corte para o outro. A conta é na superfície da parede, altura por comprimento do arco (s), e a espessura não muda:
    a reentrância ganha a linha fina rente à parede, e a ponta estreita sai. linha: onde a linha fina pode entrar; fica: o que não sai."""
    k = np.floor((s - s.min()) / sp[2]).astype(int)
    passo, n = np.array([1, sp[0], sp[2]]), int(np.ceil((BORDA_MM["fecha"] + 3) / min(sp)))

    def mancha(m):
        p = np.zeros((len(m), k.max() + 1), bool)
        z, y, x = np.nonzero(m)
        p[z, k[y, x]] = True
        return p
    antes, presa = mancha(tudo), mancha(tudo & fica)
    p = np.pad(np.pad(antes, [(0, n), (0, 0)], mode="edge"), [(n, 0), (n, n)])
    p = disco(fechar(p, passo, BORDA_MM["fecha"]), passo, BORDA_MM["abre"])
    p = (ndi.gaussian_filter(longe(p, passo[1:]) - longe(~p, passo[1:]), BORDA_MM["alisa"] / passo[1:]) > 0)[n:-n, n:-n] | presa
    vale = p[:, k]
    return tudo & (vale | fica) | linha & vale


def niveis_do_musculo(L, m, notas, divisa_iv=None, base_i=None):
    """Os níveis I, II e III no recorte. m: marcos_do_tronco; divisa_iv: o x, por corte do recorte, em que o III dá lugar ao IV; base_i: em mm, onde o I acaba embaixo (None: com o II)."""
    sp = L.sp
    nz, ny, nx = L.img.shape
    zc, yc, xc = (c.start for c in L.cx)
    Z, Y, X = np.ogrid[0:nz, 0:ny, 0:nx]
    maior, menor, clavicula = L.de("pectoralis_major_"), L.de("pectoralis_minor_"), L.de("clavicula_")
    osso = L.de(f"rib_{L.lado}*", "clavicula_", "scapula_", "humerus_", "sternum", "costal_cartilages")
    outros = L.de("latissimus_dorsi_", "subscapularis_", "serratus_anterior_", "deltoid_", "trapezius_", "anterior_scalene_", "middle_scalene_", "posterior_scalene_", "sternocleidomastoid_")
    canto = np.array([c.start * s for c, s in zip(L.cx, sp)])
    ponta = m["coracoide"] - canto
    aqui = {k: v - canto if k == "coracoide" else [p - canto for p in v] if k.startswith("costela") else v - canto[0] if k == "base" else v for k, v in m.items()}
    por_fora, por_dentro = bordas_para_os_niveis(menor, aqui, sp)
    costelas = [L.costela(n) for n in COSTELAS]
    sombra = leque(maior.shape, sp, ponta, costelas, 8) if all(c.any() for c in costelas) else None
    cola = None if sombra is None else colados(ndi.gaussian_filter(L.img.astype(np.float32), .8 / sp), maior, sombra, sp)
    if cola is not None:
        cola = cola * np.clip((ponta[0] - SOBE_MM) / sp[0] - np.arange(nz), 0, 5) / 5
    face, tras, vale = face_de_tras(maior, sp, sombra, cola)
    todo = maior.copy()
    maior &= Y >= np.where(vale, tras + (0 if cola is None else (cola > .5)[:, None]), 0)[:, None, :]
    solto = do_musculo_solto(L, sp) & ~maior & ~menor
    arco = arco_da_parede(L, sp)
    duro = (longe(~osso, sp) <= OSSO_MM) | outros | maior


    alto = m["coracoide"][0] / sp[0] - zc
    arteria = eixo_da_arteria(L, sp)
    base, topo, topo_1 = m["base"] / sp[0] - zc, alto - TOPO_MM / sp[0], alto - TOPO_I_MM / sp[0]
    base_1 = base if base_i is None else min(base, base_i / sp[0] - zc)
    if arteria:
        topo = max(min(topo, arteria["alto"] + ACIMA_DA_ARTERIA_MM / sp[0]), topo_1 + 2)
        topo_1 = np.clip(arteria["sai"], topo_1 - TOPO_I_VARIA_MM / sp[0], topo_1 + TOPO_I_VARIA_MM / sp[0])
    else:
        notas["arteria"] = "sem artéria subclávia: o fundo do II e do III é a parede do tórax"
    base_iv, topo_3 = getattr(L, "base_iv", None), topo
    falta = 0 if base_iv is None else base_iv - zc + JUNTOS_MM / sp[0] - topo
    if 0 < falta * sp[0] <= SOBE_III_MM:
        topo_3 = topo + falta
        topo = topo_3 if falta * sp[0] <= SOBE_JUNTO_MM else topo
        notas["topo do III"] = f"{falta * sp[0]:.0f} mm mais alto, até encontrar o IV"
    com_clavicula = np.flatnonzero(clavicula.any((1, 2)))
    base_3 = (com_clavicula[0] if len(com_clavicula) else topo - 25) - CLAVICULA_MM / sp[0]


    z = np.arange(nz)
    xt, yt, xa = pontas_de_fora(L, vale, face, sp)
    if "perfil" in m:
        por_fora = np.fmin(por_fora, xt - RESERVA_DENTRO_MM / sp[2])
        por_dentro = np.fmin(por_dentro, por_fora - MENOR_LARGO_MM / sp[2])
    do_menor = ao_longo(por_fora, sp[0], 4) + 2 / sp[2]
    fora = np.fmax(reta(ponta / sp, m["costela_5"][-1] / sp - (zc, yc, xc), z) + LATERAL_MM / sp[2], do_menor) if "costela_5" in m else do_menor
    fora = np.fmin(fora, np.fmax(do_menor, xt - (LATERAL_MM / sp[2] if "perfil" in m else 0)))
    if np.isfinite(do_menor).any():
        fora = do_menor + (fora - do_menor) * np.clip((topo - z) * sp[0] / AFUNILA_MM, 0, 1)
    dentro = ao_longo(por_dentro, sp[0], 4) - MEDIAL_MM / sp[2]
    if "perfil" in m:
        menor = menor & (X >= dentro[:, None, None]) & (X <= fora[:, None, None])
    if divisa_iv is None:
        divisa_iv = ao_longo(borda_em_x(clavicula, 98), sp[0], 3) + 1


    yf = face[z, np.clip(np.round(fora), 0, nx - 1).astype(int)]
    funda = np.maximum(0, yf[:, None] - Y[0, :, 0][None]) * sp[1]
    curva = fora[:, None] - (CURVA * np.clip((topo_1 - z) * sp[0] / 6 + 1, 0, 1))[:, None] * funda ** 2 / sp[2]
    if arteria:
        peso = np.clip((X - dentro[:, None, None]) * sp[2] / 9, 0, 1)
        atras = arteria["y"][None, None] - (ATRAS_III_MM + (ATRAS_II_MM - ATRAS_III_MM) * peso) / sp[1]
    else:
        atras = np.zeros((1, 1, 1))
    if base_i is not None:
        base_1 = min(base, borda_na_altura(L.costela(4), yt - FUNDURA_MM / sp[1], yt, base_1) - ABAIXO_DA_QUARTA_MM / sp[0])
    linha = fundo_do_um(L, sp, fora, xt, base_1, topo_1)
    if np.isfinite(yt).any():

        raso = yt - FUNDURA_MM / sp[1]
        linha = np.fmax(linha, np.minimum(raso, np.interp((base_1 + topo_1) / 2, z, raso)))
    if not np.isfinite(linha).any():
        linha = np.full(nz, arteria["y"][int(np.nanmin(fora))] - ATRAS_II_MM / sp[1] if arteria else ponta[1] / sp[1])
        notas["fundo do I"] = "sem musculatura atrás: na altura da artéria"

    largura = np.clip(np.where(np.isfinite(xa), xa - xt, SALIENCIA_MM / sp[2]), SALIENCIA_MM / 2 / sp[2], 2 * SALIENCIA_MM / sp[2]) * np.clip((topo_1 - z) * sp[0] / RECUO_MM, 0, 1)
    t = np.clip((yt[:, None] - Y[0, :, 0][None]) / np.maximum(yt - linha, 1)[:, None] / .6, 0, 1)
    borda = xt[:, None] + largura[:, None] * np.sin(np.pi / 2 * t)

    atras_do_maior = Y <= face[:, None, :]
    c, d, f = curva[:, :, None], dentro[:, None, None], divisa_iv[:, None, None]
    passa = lambda x: np.clip((X - x) * sp[2] / 6 + .5, 0, 1)
    folga = PAREDE_MM[3] + (PAREDE_MM[2] - PAREDE_MM[3]) * passa(d) + (PAREDE_MM[1] - PAREDE_MM[2]) * passa(c)
    duro |= (arco <= folga) & ~((arco > 0) & (Y >= face[:, None, :] - LINHA_MM / sp[1]))
    ate = m["costela_2"][0][2] / sp[2] - xc - 2 / sp[2] if "costela_2" in m else dentro.min() - 25 / sp[2]
    de_tras = longe(~(solto | L.de("subscapularis_", "latissimus_dorsi_")), sp) <= MUSCULO_MM
    um = (Z >= base_1) & (Z <= topo_1) & (X > c) & (X <= borda[:, :, None]) & (Y >= linha[:, None, None]) & atras_do_maior & ~de_tras
    dois = (Z >= base) & (Z <= topo) & (X <= c) & (X >= np.where(Z >= base_3, d, ate)) & (Y >= np.where(X >= d, atras, 0)) & atras_do_maior
    tres = (Z >= base_3) & (Z <= topo_3) & (X < d) & (X > f) & (Y >= atras) & atras_do_maior & ~menor
    xp, yp = ponta_da_primeira(L, sp)
    mediastino = (X < xp[:, None, None]) & (Y < yp[:, None, None])
    tres &= ~mediastino
    do_menor = menor & (Z >= base) & (Z <= topo) & ~duro                                 # GUARDA: o rótulo do menor às vezes leva intercostal junto; o arco manda nele
    um, dois, tres = um & ~duro & ~todo, dois & ~duro, tres & ~duro & ~todo
    # GUARDA: o rótulo do peitoral maior pode encostar na parede e tomar o lugar do II. Entre o começo e o fim do nível nenhum corte fica vazio: sobra a linha fina rente ao arco, por cima desse rótulo.
    L.linha = (arco > folga) & (arco <= folga + LINHA_MM) & (longe(~osso, sp) > OSSO_MM) & ~outros
    vazios = np.flatnonzero((dois.sum((1, 2)) * sp[1] * sp[2] < SOBRA_MM2 / 2) & (z >= base) & (z <= topo_1))
    if len(vazios):
        fina = L.linha & (X >= d) & (X <= c) & (Y >= np.maximum(atras, ponta[1] / sp[1]))
        dois[vazios] = fina[vazios]
        duro[vazios] &= ~fina[vazios]
    um &= arredondar(um | dois, sp, CANTO_I_MM)
    um &= sem_quinas(um, sp, linha)
    dois &= (Z <= topo_1) | arredondar(dois | tres, sp, CANTO_I_MM)
    tudo = arredondar(um | dois | tres, sp, (CANTO_MM,), 0) | do_menor
    lisa = ndi.gaussian_filter(longe(tudo, sp) - longe(~tudo, sp), 1.5 / sp)
    tudo = ((lisa > -.2) | do_menor) & ~duro & ~(mediastino & (X < d))
    tudo[:max(0, int(np.ceil(base_1)))] = False
    tudo[int(np.floor(topo_3)) + 1:] = False
    tudo &= (Z <= topo) | (X < d)
    zona = (Z >= base) & (Z <= topo_3) & (X > f)
    fina = L.linha & (arco <= folga + BORDA_MM["linha"]) & zona & (X <= c) & (Y >= np.where(Z >= base_3, atras, 0)) & ~mediastino & (longe(~L.de(*LOBOS[L.lado]), sp) > BORDA_MM["pulmao"])
    tudo = borda_continua(tudo, ao_longo_do_arco(arco, sp), fina, do_menor | ~zona | (X >= d + MEDIAL_MM / sp[2]) | (Z >= base_3 + BORDA_MM["abre"] / sp[0]), sp)
    tudo = maior_peca(sem_furinhos(tudo, sp))
    e_um = ((X > c) | (Z < base)) & (Z <= topo_1) & ~menor
    e_tres = (X < d) & (Z >= base_3) & ~menor
    saida = {1: tudo & e_um & ~todo, 3: tudo & e_tres & ~e_um & ~todo}
    saida[2] = tudo & ~e_um & ~e_tres
    sem_ilhotas(saida, sp)
    saida = {k: inteiros(v, sp) for k, v in saida.items()}
    cheio = np.flatnonzero(saida[1].sum((1, 2)) * sp[1] * sp[2] >= PONTA_MM2)
    saida[1][:cheio[0] if len(cheio) else None] = False
    saida[1] = afinado(saida[1], sp)
    for k in (2, 3):
        cheio = np.flatnonzero(saida[k].sum((1, 2)) * sp[1] * sp[2] >= SOBRA_MM2)
        saida[k][cheio[-1] + 1 if len(cheio) else 0:] = False
    notas["cortes"] = dict(base=int(np.ceil(base)) + zc, base_i=int(np.ceil(base_1)) + zc, topo_i=int(np.floor(topo_1)) + zc, base_iii=int(np.ceil(base_3)) + zc, topo=int(np.floor(topo)) + zc, coracoide=int(round(alto)) + zc)
    saida = {k: sem_lascas(v, sp) for k, v in saida.items()}
    L.duro = duro | mediastino & (X < d) | todo & ~saida[2] | e_um & de_tras
    return saida




def borda_na_altura(costela, y0, y1, z):
    """O corte em que a costela acaba embaixo, na faixa de y0 a y1 (por corte) que o nível ocupa; z se ela não passa ali."""
    k = np.isfinite(y0 + y1)
    if not k.any():
        return z
    a, b = (int(np.clip(np.interp(z, np.flatnonzero(k), v[k]), 0, costela.shape[1] - 1)) for v in (y0, y1))
    z_da_costela = np.flatnonzero(costela[:, a:b + 1].any((1, 2)))
    return float(z_da_costela[0]) if len(z_da_costela) else z


def borda_da_costela(L, n):
    """Em mm, a borda de baixo da costela na linha axilar, onde ela está mais para fora."""
    c = L.costela(n)
    if not c.any():
        return None
    x = np.flatnonzero(c.any((0, 1)))[-1]
    return float(np.flatnonzero(c[:, :, max(0, x - int(6 / L.sp[2])):].any((1, 2)))[0] * L.sp[0])


def pontos_densos(L, m):
    """Quantos pontos pequenos e muito densos há no nível e em volta dele: clipe de cirurgia ou veia com contraste."""
    if not m.any():
        return 0
    k = [np.flatnonzero(m.any(tuple(i for i in range(3) if i != e))) for e in range(3)]
    j = tuple(slice(max(0, q[0] - 6), q[-1] + 7) for q in k)
    osso = L.de(f"rib_{L.lado}*", "clavicula_", "scapula_", "humerus_", "sternum", "costal_cartilages")[j]
    claro = (L.img[j] > 350) & (longe(~m[j], L.sp) <= 6) & (longe(~osso, L.sp) > 4)
    p, n = ndi.label(claro, np.ones((3, 3, 3)))
    return int((np.bincount(p.ravel(), minlength=n + 1)[1:] * L.sp.prod() < 150).sum()) if n else 0


def na_caixa(dela, cx, J, fora=True):
    """A máscara do recorte cx vista no recorte J; fora dela, o valor pedido."""
    m = np.full([j.stop - j.start for j in J], fora)
    comum = [slice(max(c.start, j.start), min(c.stop, j.stop)) for c, j in zip(cx, J)]
    if all(c.stop > c.start for c in comum):
        m[tuple(slice(c.start - j.start, c.stop - j.start) for c, j in zip(comum, J))] = dela[tuple(slice(c.start - k.start, c.stop - k.start) for c, k in zip(comum, cx))]
    return m


def fechar(c, sp, mm):
    """Fechamento de um corte com um disco."""
    k = int(np.ceil(mm / min(sp[1:]))) + 1
    perto = longe(~np.pad(c, k), sp[1:]) <= mm
    return (longe(perto, sp[1:]) > mm)[k:-k, k:-k] | c


def entre(r, a, b, pode, sp):
    """Por corte, o vão entre os níveis a e b: o que o fechamento dos dois cobre, onde pode, e encosta nos dois."""
    vao, volta = np.zeros(r.shape, bool), np.ones((3, 3), bool)
    for z in np.flatnonzero((r == a).any((1, 2)) & (r == b).any((1, 2)) & pode.any((1, 2))):
        um, outro = r[z] == a, r[z] == b
        p, n = ndi.label(fechar(um | outro, sp, JUNTA_MM) & (r[z] == 0) & pode[z])
        for i in range(1, n + 1):
            perto = ndi.binary_dilation(p == i, volta)
            if (perto & um).any() and (perto & outro).any():
                vao[z] |= p == i
    return vao


def atras_da_clavicula(L, J):
    """Por coluna de cada corte, o que está atrás da clavícula e à frente da 1ª costela e do escaleno anterior; livre onde o corte não os tem."""
    costela, clavicula, escaleno = (np.isin(L.mapa[J], L.valores(n)) for n in (f"rib_{L.lado}_1", "clavicula_", "anterior_scalene_"))
    for c in costela:
        p, n = ndi.label(c)
        if n > 1:
            c &= p == 1 + int(np.argmax([np.nonzero(p == i)[0].max() for i in range(1, n + 1)]))
    return ~(np.logical_or.accumulate(clavicula, axis=1) | np.logical_or.accumulate((costela | escaleno)[:, ::-1], axis=1)[:, ::-1])


def conjunto(L, tronco, saida, notas):
    """Do I ao IV como um volume só: fecha o vão entre o III e o IV e a fresta entre vizinhos, alisa a emenda, repõe as barreiras e reparte pelas divisas.
    Nenhum voxel fica em dois níveis. L é o lado inteiro; tronco, o recorte dos níveis I a III. A mamária interna não muda."""
    sp, rotulo = L.sp, np.zeros(L.mapa.shape, np.uint8)
    for k in sorted(saida):
        rotulo[saida[k][:, :, L.vira] & (rotulo == 0)] = k
    do_tronco, fossa, cadeia = getattr(tronco, "duro", None), getattr(L, "fossa", None), (rotulo > 0) & (rotulo < 5)
    if do_tronco is not None and fossa is not None and (rotulo == 4).any() and cadeia.any():
        J = tuple(slice(max(0, k[0] - int(15 / s)), k[-1] + 1 + int(15 / s)) for k, s in zip((np.flatnonzero(cadeia.any(tuple(i for i in range(3) if i != e))) for e in range(3)), sp))
        J = tuple(slice(j.start, min(j.stop, n)) for j, n in zip(J, rotulo.shape))
        r = rotulo[J]
        da_fossa = na_caixa(fossa.fora, fossa.J, J)
        vao = entre(r, 3, 4, ~da_fossa & atras_da_clavicula(L, J), sp)
        r[vao] = 3
        solto = np.array([not (ndi.binary_dilation(c == 3) & (c == 2)).any() for c in r])
        fina = entre(r, 2, 3, na_caixa(tronco.linha, tronco.cx, J, False) & solto[:, None, None], sp)
        r[fina] = 3
        tem = (r > 0) & (r < 5)
        perto = ndi.distance_transform_edt(~tem, sampling=sp, return_distances=False, return_indices=True)
        dono = r[tuple(perto)]
        nunca = np.where(dono == 4, da_fossa, na_caixa(do_tronco, tronco.cx, J)) | (r == 5)
        for k in (1, 2, 3, 4):
            nunca |= (dono == k) & ~(r == k).any((1, 2), keepdims=True)
        emenda = np.zeros(r.shape, bool)
        distancia = {k: longe(r != k, sp) if (r == k).any() else np.full(r.shape, np.inf) for k in (1, 2, 3, 4)}
        for a, b in ((1, 2), (2, 3), (3, 4)):
            emenda |= np.maximum(distancia[a], distancia[b]) <= EMENDA_MM
        cheio = tem.copy()
        for z in np.flatnonzero(emenda.any((1, 2))):
            cheio[z] |= fechar(tem[z], sp, FRESTA_MM) & emenda[z] & ~nunca[z]
        lisa = ndi.gaussian_filter(longe(cheio, sp) - longe(~cheio, sp), LISO_MM / sp) > -.2
        novo = np.where(emenda, (lisa | vao | fina) & (tem | ~nunca), tem)
        r[tem & ~novo] = 0
        r[novo & ~tem] = dono[novo & ~tem]
        pecas = {k: r == k for k in (1, 2, 3, 4)}
        sem_ilhotas(pecas, sp)
        r[r < 5] = 0
        for k, m in pecas.items():
            r[m] = k
        if (r == 3).any():
            notas["conjunto"] = dict(vao_ml=round(float(vao.sum() * sp.prod() / 1000), 2), cortes_juntos=int(((r == 3).any((1, 2)) & (r == 4).any((1, 2))).sum()),
                                     cortes_em_contato=int(sum((ndi.binary_dilation(c == 3, np.ones((3, 3))) & (c == 4)).any() for c in r)))
    return {k: (rotulo == k)[:, :, L.vira] for k in saida}



A_CONFERIR = ("provisório", "em cima", "vasos", "embaixo", "parede", "esterno")


def um_lado(hu, mapa, sp, lado, fim_i=FIM_I, fim_mamaria=FIM_MAMARIA, notas=None):
    """{1 a 5: máscara na grade da TC}. Um nível que falha não leva os outros: a falha vira aviso."""
    from radai_axila_iv import divisa_iii_iv, nivel_4
    from radai_axila_mamaria import mamaria_interna
    qual = "direito" if lado == "right" else "esquerdo"
    notas = {} if notas is None else notas
    avisos, saida = notas.setdefault("avisos", []), {}

    def tentar(nome, conta):
        try:
            return conta()
        except Exception as erro:
            avisos.append(f"{nome} do lado {qual}: não se formou ({type(erro).__name__}: {erro}).")
            notas.setdefault("falhas", []).append(traceback.format_exc(limit=4))
            return None
    inteiro, tronco = Lado(hu, mapa, sp, lado), None
    m = tentar("Níveis I a III", lambda: marcos_do_tronco(inteiro))
    if m is not None and perfil_do_menor(inteiro, m) is None:
        espelho = Lado(hu, mapa, sp, inteiro.outro)
        try:
            do_outro = perfil_do_menor(espelho, marcos_do_tronco(espelho))
        except Exception:
            do_outro = None
        origem = menor_de_reserva(m, do_outro)
        if origem:
            avisos.append(f"Níveis I a III do lado {qual}: o peitoral menor falta ou está incompleto. As divisas foram estimadas {origem}. Confira o I com o II e o II com o III.")
            notas["peitoral menor"] = "estimado " + origem
    if m is not None and "base" not in m:
        avisos.append(f"Níveis I a III do lado {qual}: não se formaram, porque faltam o peitoral menor e as costelas de referência.")
    elif m is not None:
        tronco = Lado(hu, mapa, sp, lado, recorte_do_tronco(inteiro, m))
        notas["tronco"] = {}
        base_i = borda_da_costela(inteiro, 4) if fim_i == "quarta" else None
        tres = tentar("Níveis I a III", lambda: niveis_do_musculo(tronco, m, notas["tronco"], divisa_iii_iv(tronco), base_i))
        if tres:
            densos = pontos_densos(tronco, tres[1] | tres[2] | tres[3])
            if densos >= DENSOS:
                avisos.append(f"Axila do lado {qual}: parece operada, com {densos} pontos muito densos, de clipe ou de veia com contraste. Confira os limites neste lado.")
            saida.update({k: tronco.volta(v) for k, v in tres.items()})
        if not m["coracoide_no_campo"]:
            avisos.append(f"Níveis II e III do lado {qual}: a TC acaba antes do coracoide, e o limite de cima ficou estimado.")
    for k, nome, conta in ((4, "Nível IV", nivel_4), (5, "Mamária interna", lambda L, n: mamaria_interna(L, n, fim_mamaria))):
        notas[NIVEIS[k]] = {}
        r = tentar(nome, lambda: conta(inteiro, notas[NIVEIS[k]]))
        if r is not None:
            saida[k] = inteiro.volta(r)
            avisos += [f"{nome} do lado {qual}: {notas[NIVEIS[k]][c]}." for c in A_CONFERIR if c in notas[NIVEIS[k]]]
    if saida:
        saida = tentar("Conjunto dos níveis", lambda: conjunto(inteiro, tronco, saida, notas)) or saida
    if notas.get("conjunto", {}).get("cortes_em_contato") == 0:
        avisos.append(f"Nível III do lado {qual}: não encosta no nível IV. Confira a passagem entre a clavícula e a 1ª costela.")
    for k, nome in ((1, "Nível I"), (2, "Nível II"), (3, "Nível III"), (4, "Nível IV"), (5, "Mamária interna")):
        if k in saida and not saida[k].any():
            avisos.append(f"{nome} do lado {qual}: não se formou.")
    return saida


def dos_dois_lados(hu, mapa, sp, fim_i=FIM_I, fim_mamaria=FIM_MAMARIA):
    """O mapa de 1 a 5 na grade da TC e as notas de cada lado. Onde dois níveis se encostam, vale o primeiro da ordem."""
    fora, notas = np.zeros(mapa.shape, np.uint8), {}
    for lado in ("right", "left"):
        for k, m in sorted(um_lado(hu, mapa, sp, lado, fim_i, fim_mamaria, notas.setdefault(lado, {})).items()):
            fora[m & (fora == 0)] = k
    return fora, notas
