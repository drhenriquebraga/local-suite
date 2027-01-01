"""Nível IV, a fossa supraclavicular, por código: a gordura em volta da jugular e da carótida, do esterno à cricoide.

As bordas são as dos dois casos desenhados pelo médico:
  embaixo     o corte logo acima do último com esterno
  em cima     o corte em que a cricoide aparece
  por dentro  a borda medial da carótida comum, ou a da jugular onde ela passa por dentro, sem entrar na parede da traqueia: a carótida que está à frente
              ou ao lado dela, nos cortes de baixo, fica fora
  na frente   a face de trás da clavícula e do esternocleidomastoideo; entre ele e a tireoide sobe uma ponta
  atrás       a pleura, o escaleno anterior e, atrás da carótida, o primeiro músculo; onde o esôfago está embaixo da fossa, em geral à esquerda, logo atrás
              da carótida; e o canto de dentro é chanfrado
  por fora    nos cortes do nível III, o meio do caminho entre a clavícula e a 1ª costela; daí para cima, uma cauda de gordura em volta dos escalenos, até a
              frente do escaleno médio

O esôfago e a traqueia têm folga, maior atrás da carótida, para o volume e a margem dele não chegarem a eles.
A carótida fica dentro, como ele desenhou; a ESTRO a deixa fora. A parte de trás da subclávia fica fora.

O que falta no mapa tem reserva, e as notas dizem qual foi usada. Sem a rede do pescoço, a jugular, o esternocleidomastoideo e os escalenos saem da
densidade da imagem, e o contorno é provisório.

O pescoço de lado é medido num referencial girado 45 graus, em que as duas paredes da cauda são superfícies de um valor só: u cresce para fora e para
trás, ao longo do esternocleidomastoideo, e v para fora e para a frente, dos escalenos para ele.

Matrizes [z, y, x], x para fora (classe Lado). Medidas em mm. Saída de IA é rascunho sujeito a revisão médica.
"""
from types import SimpleNamespace

import numpy as np
from scipy import ndimage as ndi

from radai_axila_vizinhas import longe, maior_peca, sem_ilhas

CONTEXTO_MM = 9.0
CRICOIDE = .45
CRICOIDE_MM3 = 1000.0
TIREOIDE_MM = 7.0
SEM_TIREOIDE_MM = (45.0, 6.0)
CABECA_MM = (9.0, 12.0)

HU_LUZ = -400
PAREDE_MM = 3.0
FOLGA_MM = 1.0
FOLGA_ATRAS_MM = 4.0
ESOFAGO_MM = 5.0
CAROTIDA_MM = .7
TRONCO = .5
JUGULAR_MM = 6.0

PLEURA_MM = 1.5
AR_HU = -300
AR_MM3 = 1000.0
FUNDO_MM = (2.5, 10.5)
FAIXA_ATRAS_MM = 9.0


VAO_ESOFAGO_MM = (6.0, 9.0)
FUNDO_ESOFAGO_MM = 2.0
CHANFRO_MM = 4.5
HU_CARNE = 0.0
CAROTIDA_ATRAS_MM = 6.0
ARTERIA = 1 / 3
RECUO_MM = 3.0
ESCALENO_MM = 18.0

VEIA_MM = 2.2
PERTO_MM = 9.0


FRESTA_MM = (6.0, 18.0)
ABRE_MM = 5.0
PONTA_MM = 3.0
SOBRE_MM = 1.5
PELE_MM = 5.0

CAUDA_MM = (17.0, 26.0)
MAIS_MM = 3.0
CAUDA_SEM_MEDIO_MM = 20.0
CAUDA_CAROTIDA_MM = 34.0
LARGA_MM = 13.5
MEIO_DA_PONTA = .4
SOBE_MM = 15.0
DESCE_MM = 12.0
LASCA_MM = 1.4
PASSA_MM = 5.0
ARCO_MM = 25.0

FAIXA_MM = 1.5
LISO_MM = np.array([2.5, 1.5, 1.5])
LIMIAR = -.2
FURO_MM2 = 15.0
DEGRAU_MM = 4.0


HU_VASO = (90.0, 300.0)
PROCURA_MM = 30.0
ALTA_MM = 15.0
HU_MUSCULO = 10.0
MUSCULO_MM3 = 2000.0
FUNDO_U_MM = 8.0
ECM_MM = (9.0, 38.0)
ECM_VEIA_MM = 16.0
ECM_U_MM = (11.0, 26.0)
ECM_GROSSO_MM = 7.5
SEM_ECM_MM = (5.0, 16.0)
FIAPO_MM = 1.6
HU_OSSO = 150.0
OSSO_MM3 = 1000.0

RAIZ2 = 2 ** .5
OSSO = "rib_* clavicula_ scapula_ humerus_ sternum vertebrae* costal_cartilages".split()
VIZINHOS = """trachea thyroid_cartilage cricoid_cartilage brachiocephalic_trunk aorta middle_scalene_ posterior_scalene_ trapezius_
    pectoralis_major_ pectoralis_minor_ levator_scapulae_ subscapularis_ supraspinatus_ longus_colli_ autochthon_""".split()


def ligar(v, mm, passo):
    """Medida por corte: os vazios são ligados em linha reta, as pontas repetem o último valor e o todo é alisado."""
    tem = np.flatnonzero(np.isfinite(v))
    if not len(tem):
        return np.full(len(v), np.nan)
    return ndi.gaussian_filter1d(np.interp(np.arange(len(v)), tem, v[tem]), mm / passo, mode="nearest")


def borda(m, eixo, sp, fim):
    """Por corte, a borda da máscara em y (eixo 1) ou x (eixo 2), em mm: a de menor valor (fim=0) ou a de maior (fim=1). NaN onde ela não está."""
    p = m.any(3 - eixo)
    k = p.shape[1] - .5 - np.argmax(p[:, ::-1], axis=1) if fim else np.argmax(p, axis=1) - .5
    return np.where(p.any(1), k * sp[eixo], np.nan)


def perfil(m, g, qual):
    """Por corte e por faixa de u, o menor ou o maior v da máscara; NaN onde ela não está."""
    z, y, x = np.nonzero(m)
    f = np.full((len(m), g.nu), np.inf if qual == "menor" else -np.inf)
    (np.minimum if qual == "menor" else np.maximum).at(f, (z, g.iu[y, x]), g.v[y, x])
    return np.where(np.isfinite(f), f, np.nan)


def folha(f, sp, sobe):
    """O perfil sem vazios, em corte e em u, e liso. sobe: no vão entre duas peças a folha segue na altura da que vem de dentro, em vez de descer em linha reta."""
    ok = np.flatnonzero(np.isfinite(f).any(1))
    if not len(ok):
        return None
    f, i = f.copy(), np.arange(f.shape[1])
    for z in ok:
        k = np.flatnonzero(np.isfinite(f[z]))
        reta = np.interp(i, k, f[z, k])
        if sobe:
            antes = f[z, k[np.maximum(np.searchsorted(k, i, side="right") - 1, 0)]]
            reta = np.where(np.isfinite(f[z]), f[z], np.maximum(reta, antes))
        f[z] = reta
    perto = ok[np.argmin(np.abs(np.arange(len(f))[:, None] - ok[None]), axis=1)]
    return ndi.gaussian_filter(f[perto], (3 / sp[0], 2 / FAIXA_MM), mode="nearest")


def canto(m, sp):
    """Por corte, a quina de dentro e de trás de uma peça: o x da borda medial e o y de trás ao lado dela, na segunda coluna, porque a primeira é arredondada."""
    x, y = np.full(len(m), np.nan), np.full(len(m), np.nan)
    for z in np.flatnonzero(m.any((1, 2))):
        k = np.flatnonzero(m[z].any(0))[:2]
        x[z], y[z] = (k[0] - .5) * sp[2], (np.argmax(m[z, :, k[-1]]) - .5) * sp[1]
    return x, y


def no_corte(m, sp):
    """Distância em mm até o voxel falso mais próximo do mesmo corte; enorme onde o corte não tem nenhum."""
    return longe(m, (1e4, sp[1], sp[2])) if not m.all() else np.full(m.shape, 1e4, np.float32)


def dist(m, sp):
    """Distância com sinal, corte a corte: positiva dentro."""
    return np.minimum(no_corte(m, sp), 40) - np.minimum(no_corte(~m, sp), 40)


def abrir(m, mm, sp):
    """Corte a corte, só o que cabe um disco deste raio."""
    nucleo = no_corte(np.pad(m, ((0, 0), (1, 1), (1, 1))), sp)[:, 1:-1, 1:-1] > mm
    return (no_corte(~nucleo, sp) <= mm) & m


def para_dentro_de(m):
    """Tudo o que, na mesma linha, fica para dentro da máscara ou nela."""
    return np.logical_or.accumulate(m[:, :, ::-1], axis=2)[:, :, ::-1]


def volumes(p, sp):
    """O volume da peça de cada voxel, em mm³, a partir dos rótulos de ndi.label; zero no fundo."""
    v = np.bincount(p.ravel()) * np.prod(sp)
    v[0] = 0
    return v[p]


def alturas(L, notas):
    """O primeiro e o último corte do nível e o último da TC com corpo, na grade inteira; None se não há por onde começar."""
    sp, m = L.sp, L.mapa
    esterno = m == L.valores("sternum")[0]
    if esterno.any():
        k = [np.flatnonzero(esterno.any(tuple(e for e in range(3) if e != i))) for i in range(3)]
        cx = tuple(slice(a[0], a[-1] + 1) for a in k)
        baixo = cx[0].start + int(np.flatnonzero(maior_peca(esterno[cx]).any((1, 2)))[-1]) + 1
    else:
        z, _, x = np.nonzero(m == L.valores("clavicula_")[0])
        if not len(z):
            return None
        baixo = max(0, int(np.percentile(z[x <= x.min() + CABECA_MM[0] / sp[2]], 95) - CABECA_MM[1] / sp[0]) + 1)
        notas["embaixo"] = f"sem esterno: começa {CABECA_MM[1]:.0f} mm abaixo do alto da cabeça da clavícula"
    corpo = np.array([np.count_nonzero(c > AR_HU) for c in L.hu[baixo:]])
    acima = m[baixo:baixo + int(np.flatnonzero(corpo >= .25 * corpo.max())[-1]) + 1] if len(corpo) else m[:0]
    fim = len(acima) - 1
    if fim < 1:
        return baixo, baixo, baixo
    cricoide, tireoide = ((acima == L.valores(n)[0]).sum((1, 2)) for n in ("cricoid_cartilage", "thyroid_gland"))
    com, falta = np.flatnonzero(tireoide * sp[1] * sp[2] >= 20), "com a cricoide incompleta no mapa" if cricoide.any() else "sem a cricoide"
    if cricoide.sum() * sp.prod() >= CRICOIDE_MM3 or cricoide[-1]:
        topo = int(np.flatnonzero(cricoide >= CRICOIDE * cricoide.max())[0])
    elif not len(com):
        marcas = [np.flatnonzero(np.isin(acima, L.valores(n)).any((1, 2))) for n in ("trachea", "clavicula_")]
        altos = [SEM_TIREOIDE_MM[0] / sp[0]] + [k[-1] + mm / sp[0] for k, mm in zip(marcas, (SEM_TIREOIDE_MM[1], 0)) if len(k)]
        topo, notas["em cima"] = int(np.median(altos)), f"{falta} nem a tireoide: altura estimada, sem marco que a confirme"
    else:
        if com[-1] >= fim - 1:
            topo, notas["em cima"] = fim, f"{falta}: a TC acaba na altura da tireoide, e o nível acaba com ela"
        else:
            topo, notas["em cima"] = int(com[-1] - TIREOIDE_MM / sp[0]), f"{falta}: {TIREOIDE_MM:.0f} mm abaixo do alto da tireoide"
        traqueia = np.flatnonzero((acima == L.valores("trachea")[0]).any((1, 2)))
        if len(traqueia) and traqueia[-1] + SEM_TIREOIDE_MM[1] / sp[0] < topo:
            topo = int(traqueia[-1] + SEM_TIREOIDE_MM[1] / sp[0])
            notas["em cima"] = f"{falta}, e a tireoide sobe demais: {SEM_TIREOIDE_MM[1]:.0f} mm acima do fim da traqueia"
    return baixo, baixo + min(topo, fim), baixo + fim


def pescoco(L, notas):
    """As máscaras e a imagem num recorte do pescoço (g.J, na grade inteira). None se falta tudo o que serve de referência."""
    sp = L.sp
    baixo, topo, fim = alturas(L, notas) or (None, None, None)
    if baixo is None or topo <= baixo:
        notas["vazio"] = "sem esterno e sem clavícula" if baixo is None else "não há corte entre o alto do esterno e o limite de cima"
        return None
    ctx = int(np.ceil(CONTEXTO_MM / sp[0]))
    z0, z1 = max(0, baixo - ctx), min(fim, topo + ctx) + 1
    m = L.mapa[z0:z1]
    carotida, resto, ecm = (np.isin(m, L.valores(*n)) for n in (("common_carotid_artery_",), ("internal_jugular_vein_", "anterior_scalene_"), ("sternocleidomastoid_",)))
    ref = carotida | resto if carotida.any() or resto.any() else ecm
    if not ref.any():
        notas["vazio"] = "sem carótida, jugular, escaleno e esternocleidomastoideo"
        return None
    J = [slice(z0, z1)]
    for eixo, atras, adiante in ((1, 25, 60), (2, 45, 70)):
        k = np.flatnonzero(ref.any((0, 3 - eixo)))
        J.append(slice(max(0, int(k[0] - atras / sp[eixo])), min(m.shape[eixo], int(k[-1] + adiante / sp[eixo]) + 1)))
    J = tuple(J)
    m, img = np.asarray(L.mapa[J]), np.asarray(L.hu[J]).astype(np.float32)
    nz, ny, nx = m.shape
    Y, X = np.mgrid[0:ny, 0:nx].astype(np.float32) * sp[1:, None, None].astype(np.float32)
    g = SimpleNamespace(sp=sp, J=J, m=m, img=img, X=X, Y=Y, u=(X - Y) / RAIZ2, v=(X + Y) / RAIZ2, baixo=baixo - z0, topo=topo - z0, fim=fim - z0, z=np.arange(nz))
    g.liso = ndi.gaussian_filter(img, .9 / sp)
    g.u0 = float(g.u.min())
    g.iu = ((g.u - g.u0) / FAIXA_MM).astype(int)
    g.nu = int(g.iu.max()) + 1
    g.de = lambda *nomes: np.isin(m, L.valores(*nomes))
    g.carotida, g.jugular, g.traqueia, g.tireoide = (g.de(n) for n in ("common_carotid_artery_", "internal_jugular_vein_", "trachea", "thyroid_gland"))
    g.anterior, g.outros, g.ecm = g.de("anterior_scalene_"), g.de("middle_scalene_", "posterior_scalene_"), g.de("sternocleidomastoid_")
    g.arteria, g.clavicula, g.costela = g.de("subclavian_artery_"), g.de("clavicula_"), g.de(f"rib_{L.lado}_1")
    g.esofago, g.direito = g.de("esophagus"), L.lado == "right"
    g.tronco = g.de("brachiocephalic_trunk") if g.direito else np.zeros_like(g.carotida)
    faltam = [nome for nome, quem in (("a jugular", g.jugular), ("a tireoide", g.tireoide), ("a traqueia", g.traqueia), ("o esôfago", g.esofago)) if not quem.any()]
    if faltam:
        notas["faltam"] = "fora do mapa: " + ", ".join(faltam)
    g.traqueia &= img < HU_LUZ
    g.ar = volumes(ndi.label(img < AR_HU)[0], sp) > AR_MM3
    corpo = np.stack([ndi.binary_fill_holes(np.pad(~c, ((1, 0), (1, 1)), constant_values=True))[1:, 1:-1] for c in g.ar])
    g.pele = longe(corpo, sp) < PELE_MM
    com = np.flatnonzero(g.arteria.sum((1, 2)) * sp[1] * sp[2] >= 20)
    if len(com):
        g.arco = int(com[-1]) + (com[-1] == g.fim)
    else:
        g.arco = g.baixo + int(ARCO_MM / sp[0])
        notas["arco"] = f"sem a artéria subclávia: a divisa com o III vai até {ARCO_MM:.0f} mm acima do esterno"
    g.sobe = np.clip(1 - (g.arco - g.z) * sp[0] / SOBE_MM, 0, 1)
    return g


def marcos(L, notas):
    """As medidas que definem o contorno, por corte, no recorte do pescoço."""
    g = pescoco(L, notas)
    if g is None:
        return None
    g.veia = a_jugular(g) if g.jugular.any() else jugular_sem_rotulo(g)
    g.tireoide &= ~g.veia
    g.osso, g.solto, g.adiante = (np.zeros_like(g.carotida) for _ in range(3))
    if not (g.clavicula.any() and g.costela.any()):
        osso_sem_rotulo(g, notas)
    por_dentro(g, notas)
    g.prancha = not g.ecm.any()
    if g.prancha or not g.anterior.any():
        musculos_sem_rotulo(g, notas)
    escaleno(g, notas)
    por_tras(g, notas)
    pela_frente(g)
    por_fora(g, notas)
    return g


def a_jugular(g):
    """A jugular inteira: o rótulo às vezes é um fiapo no meio dela, e às vezes o da tireoide cobre um pedaço. A imagem completa os dois."""
    sp, jug, liso = g.sp, g.jugular, g.liso
    sangue = ligar(np.array([np.median(liso[z][jug[z]]) if jug[z].any() else np.nan for z in g.z]), 4, sp[0])[:, None, None]
    carne = float(np.median(liso[g.ecm])) if g.ecm.any() else 60.0
    claro = (liso > (sangue + carne) / 2) & (liso < sangue + 60) & (sangue > carne + 15)
    p, _ = ndi.label(abrir(claro & ((g.m == 0) | jug) & (no_corte(~jug, sp) <= PERTO_MM), VEIA_MM, sp) | jug)
    veia = np.isin(p, np.unique(p[jug]))

    livre = np.flatnonzero(veia.any((1, 2)) & ~(g.tireoide & (no_corte(~veia, sp) <= 1.6)).any((1, 2)))
    if len(livre):
        com_sinal = dist(veia[livre], sp)
        for z in np.flatnonzero(veia.any((1, 2))):
            i = np.searchsorted(livre, z)
            if 0 < i < len(livre) and livre[i] != z:
                t = (z - livre[i - 1]) / (livre[i] - livre[i - 1])
                forma = (1 - t) * com_sinal[i - 1] + t * com_sinal[i] > 0
                veia[z] |= g.tireoide[z] & ndi.binary_dilation(forma.any(1))[:, None] & (g.X[0] >= g.X[0, np.argmax(forma.any(0))])
    return veia


def jugular_sem_rotulo(g):
    """O vaso com contraste ao lado da carótida que aparece em mais cortes. Sem contraste, ela não se separa do músculo, e fica vazia."""
    sp, nada = g.sp, np.zeros_like(g.carotida)
    if not g.carotida.any():
        return nada
    yc, xc = (ligar(np.array([W[c].mean() if c.any() else np.nan for c in g.carotida]), 4, sp[0])[:, None, None] for W in (g.Y, g.X))
    perto = (np.hypot(g.X - xc, g.Y - yc) < PROCURA_MM) & (g.Y > yc - 3)
    sem_rotulo = (g.m == 0) | g.de("brachiocephalic_vein_")
    duro = ndi.binary_dilation(g.de(*OSSO) | (g.img > HU_VASO[1]) & (g.m == 0), iterations=2)
    veia = abrir((g.liso > HU_VASO[0]) & (g.liso < HU_VASO[1]) & sem_rotulo & perto & ~duro, VEIA_MM, sp)
    p, n = ndi.label(ndi.binary_dilation(veia, np.ones((7, 1, 1))), np.ones((3, 3, 3)))
    p[~veia] = 0
    cortes = [np.count_nonzero((p == i).any((1, 2))) for i in range(1, n + 1)]
    if max(cortes, default=0) * sp[0] < ALTA_MM:
        return nada
    veia = p == 1 + int(np.argmax(cortes))
    for z in np.flatnonzero(veia.any((1, 2))):
        p, n = ndi.label(veia[z])
        centro = np.array([(g.Y[p == i].mean(), g.X[p == i].mean()) for i in range(1, n + 1)])
        longe_dele = np.hypot(*(centro - centro[np.argmax(np.bincount(p.ravel())[1:])]).T)
        veia[z] = np.isin(p, 1 + np.flatnonzero(longe_dele <= PERTO_MM))
    return veia


def osso_sem_rotulo(g, notas):
    """Clavícula ou 1ª costela fora do mapa: as peças densas que não são vaso. A que fica à frente dos vasos faz a vez da clavícula."""
    vasos = g.veia | g.de("common_carotid_artery_*", "internal_jugular_vein_*", "subclavian_artery_*", "brachiocephalic_*", "aorta")
    g.osso = volumes(ndi.label((g.liso > HU_OSSO) & (g.m == 0) & ~ndi.binary_dilation(vasos))[0], g.sp) > OSSO_MM3
    if not g.clavicula.any():
        frente = ligar(borda(g.carotida if g.carotida.any() else g.veia, 1, g.sp, 1), 3, g.sp[0])[:, None, None]
        g.clavicula = g.osso & (g.Y[None] > frente)
        notas["clavícula"] = "sem a clavícula no mapa: o osso à frente dos vasos, achado pela densidade" if g.clavicula.any() else "sem a clavícula, no mapa e na imagem"


def musculos_sem_rotulo(g, notas):
    """No lugar do esternocleidomastoideo, uma prancha com a inclinação dele, na altura do primeiro músculo grosso por baixo da pele; no do escaleno, os
    músculos que sobram atrás dela, para fora da carótida."""
    sp, faixa = g.sp, (g.z[:, None, None], g.iu[None])
    notas["provisório"] = "sem os músculos do pescoço no mapa: a frente e o fundo saíram da imagem; conferir corte a corte"
    vaso = next(q for q in (g.carotida, g.veia, g.anterior, g.ecm) if q.any())

    def medida(quem, onde, qual):
        return ligar(np.array([qual(onde[c]) if c.any() else np.nan for c in quem]), 5, sp[0])[:, None, None]

    def lisa(q):
        return ndi.gaussian_filter(q.astype(np.float32), LISO_MM / sp) > .5

    g.u_vaso = medida(vaso, g.u, np.mean)
    carne = abrir((g.liso > HU_MUSCULO) & (g.liso < HU_VASO[0]) & (g.m == 0) & ~g.pele, VEIA_MM, sp)
    if g.prancha:
        u = (medida(g.veia, g.u, np.mean) if g.veia.any() else g.u_vaso) - ECM_U_MM[0]
        onde = (g.u > u) & (g.u < u + ECM_U_MM[1])
        frente, veia = medida(vaso, g.v, np.max), medida(g.veia, g.v, np.max)
        perto, teto = np.fmax(frente + ECM_MM[0], veia + 1), np.fmin(frente + ECM_MM[1], veia + ECM_VEIA_MM)
        fora = perfil(carne & onde, g, "maior")[faixa]
        dele = carne & onde & (fora > perto + 3) & (fora < teto) & (g.v > np.maximum(fora - ECM_GROSSO_MM, perto))
        tras = perfil(dele, g, "menor")
        face = ligar(np.array([np.nanmedian(f) if np.isfinite(f).any() else np.nan for f in tras]), 5, sp[0])[:, None, None]
        if not np.isfinite(face).any():
            face = veia + SEM_ECM_MM[0] if g.veia.any() else frente + SEM_ECM_MM[1]
        coberta = (borda(g.clavicula, 2, sp, 0) - g.xm < np.mean(FRESTA_MM))[:, None, None]
        g.ecm = (np.abs(g.v - face - 4) <= 4) & onde & ~coberta
        g.adiante = lisa(carne & (g.v > face))
    else:
        face = medida(g.ecm, g.v, np.min)
    if not g.anterior.any():
        carne[:max(0, g.arco)] = False
        p, _ = ndi.label(carne & (g.u > g.u_vaso + FUNDO_U_MM) & (g.v < face - 2))
        g.solto = lisa((volumes(p, sp) > MUSCULO_MM3) | np.isin(p, np.setdiff1d(p[-1], 0)))


def por_dentro(g, notas):
    """Por corte, o x da borda de dentro."""
    sp = g.sp
    vaso = borda(g.carotida, 2, sp, 0) - CAROTIDA_MM
    parede = borda(g.traqueia, 2, sp, 1) + PAREDE_MM
    if g.carotida.any():
        vaso = np.fmax(vaso, parede)
    elif g.traqueia.any():
        vaso, notas["por dentro"] = parede + FOLGA_MM, "sem a carótida comum: a parede da traqueia"
    else:
        vaso, notas["por dentro"] = borda(g.veia, 2, sp, 0) - JUGULAR_MM, f"sem a carótida comum nem a traqueia: {JUGULAR_MM:.0f} mm por dentro da jugular"
    tronco = borda(g.tronco, 2, sp, 1)
    for z in np.flatnonzero(np.isfinite(tronco)):
        desce = tronco[z] - TRONCO * np.maximum(g.z - z, 0) * sp[0]
        vaso = np.where(g.z >= z, np.fmax(vaso, np.where(np.isfinite(vaso) | (g.z == z), desce, np.nan)), vaso)
    g.xm = ligar(vaso, 4, sp[0])
    if not np.isfinite(g.xm).any():
        g.xm = np.zeros(len(g.m))
        notas["por dentro"] = "sem carótida, traqueia nem jugular: não há borda de dentro"


def escaleno(g, notas):
    """A ponta lateral do escaleno anterior separa as duas partes do contorno e dá o comprimento da cauda."""
    sp = g.sp
    area = g.anterior.sum((1, 2))
    serve = area * sp[1] * sp[2] >= 18
    g.anterior &= serve[:, None, None]
    if not serve.any():
        notas["escaleno"] = f"sem o escaleno anterior: a cauda acaba {CAUDA_CAROTIDA_MM:.0f} mm além da carótida"
        g.x_esc = g.xm + ESCALENO_MM
        g.uf = ndi.gaussian_filter1d(g.u_vaso[:, 0, 0], 5 / sp[0], mode="nearest") + CAUDA_CAROTIDA_MM
        g.y_ponta = np.full(len(g.m), -np.inf)
        g.x_escaleno = g.x_esc
        return
    x, y, u = (np.full(len(g.m), np.nan) for _ in range(3))
    for z in np.flatnonzero(serve):
        k = np.flatnonzero(g.anterior[z].any(0))[-1]
        ponta = g.anterior[z] & (g.X >= g.X[0, k] - 1.6 * sp[2])
        x[z], y[z], u[z] = g.X[0, k] + sp[2] / 2, g.Y[ponta].mean(), g.u[ponta].mean()
    u[area < area.max() / 2] = np.nan
    u = ligar(u, 8, sp[0])
    medio = g.de("middle_scalene_")
    medio = np.array([g.u[c].mean() if np.count_nonzero(c) * sp[1] * sp[2] >= 18 else np.nan for c in medio]) - u
    medio = np.clip(ligar(medio, 8, sp[0]) + MAIS_MM, *CAUDA_MM) if np.isfinite(medio).any() else CAUDA_SEM_MEDIO_MM
    g.uf = u + CAUDA_MM[0] + (medio - CAUDA_MM[0]) * g.sobe
    g.x_esc, g.y_ponta = ligar(x, 5, sp[0]), ligar(y, 5, sp[0])
    g.x_escaleno = ligar(borda(g.anterior, 2, sp, 0), 5, sp[0])


def por_tras(g, notas):
    """O y em que a gordura acaba, atrás da carótida; vale dali até o escaleno."""
    sp = g.sp
    vaso = g.carotida if g.carotida.any() else g.veia
    if not vaso.any():
        g.y_tras = np.full(len(g.m), np.min(g.y_ponta[np.isfinite(g.y_ponta)], initial=np.inf))
        g.y_tras[~np.isfinite(g.y_tras)] = 0
        notas["atrás"] = "sem carótida nem jugular: a altura da ponta do escaleno"
        return
    costas = ligar(borda(vaso, 1, sp, 0), 3, sp[0])
    if not g.carotida.any():
        costas, notas["atrás"] = costas - CAROTIDA_ATRAS_MM, f"sem a carótida comum: as costas dela, {CAROTIDA_ATRAS_MM:.0f} mm atrás das da jugular"
    liso = g.img.copy()
    liso[ndi.binary_dilation(g.arteria, iterations=1)] = -80
    liso = ndi.gaussian_filter(liso, 1.2 / sp)
    veia = g.de("brachiocephalic_vein_")
    fundo = np.where(veia.any((1, 2)), FUNDO_MM[0], FUNDO_MM[1])
    for z in np.flatnonzero(~veia.any((1, 2))):
        faixa = (g.X[0] >= g.xm[z]) & (g.X[0] <= max(g.xm[z] + FAIXA_ATRAS_MM, g.x_escaleno[z]))
        for j in range(int(costas[z] / sp[1]), max(-1, int((costas[z] - FUNDO_MM[1]) / sp[1])), -1):
            if np.median(liso[z, j, faixa]) >= HU_CARNE:
                fundo[z] = max(FUNDO_MM[0], costas[z] - (j + .5) * sp[1])
                break
    vao = g.xm - ligar(borda(g.esofago, 2, sp, 1), 4, sp[0]) if g.esofago.any() else np.full(len(g.m), VAO_ESOFAGO_MM[1])
    cabe = np.clip((vao - VAO_ESOFAGO_MM[0]) / np.ptp(VAO_ESOFAGO_MM), 0, 1)
    fundo = np.minimum(fundo, FUNDO_ESOFAGO_MM + (FUNDO_MM[1] - FUNDO_ESOFAGO_MM) * cabe)
    g.y_tras = ligar(np.fmin(costas - fundo, borda(veia, 1, sp, 0)), 3, sp[0])


def pela_frente(g):
    """A face de trás da clavícula e do esternocleidomastoideo, em (corte, u), e a altura até onde o canto de dentro sobe."""
    sp = g.sp
    vasos = ligar(np.fmax(borda(g.carotida, 1, sp, 1), borda(g.veia, 1, sp, 1)), 3, sp[0])
    g.y_vasos = vasos if np.isfinite(vasos).any() else g.y_tras + 15
    (xo, yo), (xm, ym) = canto(g.clavicula, sp), canto(g.ecm, sp)
    aberta = np.clip((xo - g.xm - FRESTA_MM[0]) / (FRESTA_MM[1] - FRESTA_MM[0]), 0, .99)
    aberta = ligar(np.where(np.isfinite(xm) | (g.z > np.argmax(np.isfinite(xm))), aberta, 0), 3, sp[0])
    g.x_clavicula, g.y_clavicula = ligar(xo, 3, sp[0]), ligar(yo, 3, sp[0]) + ABRE_MM * aberta / (1 - aberta)
    g.x_canto, y = ligar(xm, 3, sp[0]), ligar(ym, 3, sp[0])

    g.x_tireoide = borda(g.tireoide, 2, sp, 1)
    ponta = np.where(g.x_tireoide >= xm - 3, np.fmax(borda(g.tireoide, 1, sp, 1) - y, 0), 0)
    g.y_canto = y + ponta
    g.ponta = g.ecm & (longe(~g.tireoide, sp) <= PONTA_MM) & (g.Y[None] < g.y_canto[:, None, None]) & (ponta > 0)[:, None, None]
    g.ecm &= ~g.ponta
    g.frente = folha(perfil(g.clavicula | g.ecm, g, "menor"), sp, True)


def por_fora(g, notas):
    """Por corte, o x até onde o IV vai: embaixo, a divisa com o nível III; do alto do arco da subclávia para cima, o fim da cauda."""
    sp = g.sp
    i = np.clip(((g.uf - g.u0) / FAIXA_MM).astype(int), 0, g.nu - 1)
    fim = (g.frente[g.z, i] + g.uf) / RAIZ2
    meio = np.where(g.z < g.arco, (borda(g.clavicula, 2, sp, 1) + borda(g.costela, 2, sp, 0)) / 2, np.nan)
    if not np.isfinite(meio).any():
        notas["divisa"] = "sem clavícula ou 1ª costela: o fim da cauda"
        meio = fim
    g.divisa = np.where(g.z < g.arco, ligar(meio, 3, sp[0]), fim)


def forma(g):
    """O contorno: o que fica entre as bordas, sem os vizinhos e liso entre os cortes."""
    sp = g.sp
    X, Y, U, V = g.X[None], g.Y[None], g.u[None], g.v[None]

    def c(v):
        return v[:, None, None]

    faixa = c(g.z), g.iu[None]
    F, B = g.frente[faixa], folha(perfil(g.anterior | g.outros | g.solto, g, "maior"), sp, False)
    B = np.full_like(F, -np.inf) if B is None else B[faixa]
    costas = np.maximum(B, F - LARGA_MM)

    raio, meio = np.maximum((F - costas) / 2, .1), costas + MEIO_DA_PONTA * (F - costas)
    ponta = np.where(V > meio, (V - meio) / np.maximum(F - meio, .1), (meio - V) / np.maximum(meio - costas, .1))
    ponta = raio * (1 - np.sqrt(1 - np.clip(ponta, 0, 1) ** 2))
    sombra = np.logical_or.accumulate(g.anterior[:, ::-1], axis=1)[:, ::-1]
    frente = (X >= c(g.xm)) & ((V <= F) | g.ponta)
    for x, y in ((g.x_canto, g.y_canto), (g.x_clavicula, g.y_clavicula)):
        if np.isfinite(x).all():
            frente &= (X >= c(x)) | (Y <= c(y))
    perto = (X <= c(g.x_esc)) & (Y >= c(g.y_tras)) & (X - c(g.xm) + Y - c(g.y_tras) >= CHANFRO_MM) & ~sombra

    reto = np.maximum(g.y_tras, g.y_ponta - RECUO_MM)
    cauda = (V >= costas) & (U <= c(g.uf) - ponta)
    fora_dele = np.where(c(g.z < g.arco), (Y >= c(reto)) | cauda & (Y >= c(reto - DESCE_MM * g.sobe)), cauda)
    dentro = frente & (perto | (X > c(g.x_esc)) & fora_dele) & (X <= c(g.divisa + PASSA_MM * np.where(g.z < g.arco, g.sobe, 0)))
    g.fora = fora = proibido(g)
    bruto = (dentro | (longe(~g.veia, sp) <= CAROTIDA_MM)) & ~fora
    m = (ndi.gaussian_filter(longe(bruto, sp) - longe(~bruto, sp), LISO_MM / sp) > LIMIAR) & ~fora
    for z in np.flatnonzero(m.any((1, 2))):
        if ndi.label(m[z])[1] > 1 == ndi.label(bruto[z])[1]:
            m[z] |= bruto[z]
    if g.prancha or g.solto.any():
        m = abrir(m, FIAPO_MM, sp)
    limpa = m & (abrir(m, LASCA_MM, sp) | (X <= c(g.x_esc)))
    for z in np.flatnonzero(limpa.any((1, 2))):
        if ndi.label(limpa[z])[1] <= ndi.label(m[z])[1]:
            m[z] = limpa[z]
    m[:g.baixo] = m[g.topo + 1:] = False
    m = maior_peca(sem_ilhas(m, .3)) if m.any() else m
    com = np.flatnonzero(m.any((1, 2)))
    for ida in (com, com[::-1]):
        for antes, z in zip(ida, ida[1:]):
            m[z] &= longe(~m[antes], sp[1:]) <= DEGRAU_MM
    for z in com:
        p, _ = ndi.label(np.pad(~m[z], 1, constant_values=True))
        m[z] |= (np.bincount(p.ravel()) * sp[1] * sp[2] < FURO_MM2)[p][1:-1, 1:-1]
    return m


def proibido(g):
    """O que nunca entra: osso, músculo, tireoide, esôfago, a parede da traqueia, a pleura, a parte de trás da subclávia e a pele."""
    sp, y = g.sp, np.arange(g.m.shape[1])
    fora = g.de(*OSSO, *VIZINHOS) | g.tireoide | g.anterior | g.de("sternocleidomastoid_") & ~g.ponta | g.solto | g.adiante | g.osso | g.pele
    for quem, folga in ((g.de("lung*") | g.ar, PLEURA_MM), (g.traqueia, PAREDE_MM + FOLGA_MM), (g.esofago, ESOFAGO_MM)):
        fora |= longe(~quem, sp) <= folga
    if g.carotida.any():
        costas, diante = (ligar(borda(g.carotida, 1, sp, k), 3, sp[0])[:, None, None] for k in (0, 1))
        atras = np.clip((diante - g.Y[None]) / np.maximum(diante - costas, 1), 0, 1)
        fora |= longe(~g.traqueia, sp) <= PAREDE_MM + FOLGA_MM + (FOLGA_ATRAS_MM - FOLGA_MM) * atras
    tras, frente = np.argmax(g.arteria, axis=1), len(y) - np.argmax(g.arteria[:, ::-1], axis=1)
    fora |= y[None, :, None] < np.where(g.arteria.any(1), tras + ARTERIA * (frente - tras), -1)[:, None]

    dela = para_dentro_de(g.tireoide)
    dela |= np.logical_or.accumulate(g.tireoide & (g.Y[None] > g.y_vasos[:, None, None]), axis=1) & (g.X[None] < (g.x_tireoide - SOBRE_MM)[:, None, None])
    return fora | dela & ~(g.veia | g.carotida)


def divisa_iii_iv(L):
    """Por corte do recorte de L, o x (em voxels do recorte) em que o nível III dá lugar ao IV: a mesma linha limita os dois. None se não há como achá-la."""
    g = marcos(L, {})
    if g is None:
        return None
    L.base_iv = g.baixo + g.J[0].start
    return np.interp(np.arange(L.cx[0].start, L.cx[0].stop), g.z + g.J[0].start, g.divisa) / L.sp[2] + g.J[2].start - L.cx[2].start


def nivel_4(L, notas):
    """A máscara do nível IV no recorte de L; em notas, os marcos usados e o que faltou."""
    m = np.zeros(L.mapa.shape, bool)
    g = marcos(L, notas)
    if g is None:
        return m[L.cx]
    m[g.J] = forma(g)
    L.fossa = g
    notas["cortes"] = {k: int(v + g.J[0].start) for k, v in dict(base=g.baixo, topo=g.topo, arco=g.arco).items()}
    notas["altura_mm"] = round(float((g.topo - g.baixo + 1) * g.sp[0]), 1)
    notas["atlas"] = "A carótida comum fica dentro, menos onde encosta na traqueia, como no desenho do médico; a ESTRO 2015 a deixa fora."
    return m[L.cx]
