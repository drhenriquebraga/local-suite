"""Borda da metástase em fração de pixel, na T1 com contraste, a partir da máscara da rede, e a entrega da série inteira.

A rede acha a lesão. Aqui a superfície dela anda ao longo da normal até a meia altura entre o realce e o que está logo
fora, com os vasos e as outras lesões tirados do perfil. Onde a imagem não mostra a borda, a superfície continua lisa a
partir do trecho vizinho e o lugar sai marcado como incerto. `refinar_na_serie` junta a borda e os vasos de todas as
lesões num pacote só. Nenhum peso treinado.

Volumes em [z, y, x], distâncias em mm, distância com sinal negativa dentro da lesão. Brilho em milésimos da substância
branca. Saída: rascunho para revisão médica.
"""
from functools import lru_cache
import math
import time

import cv2
import numpy as np
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import cg
from scipy.spatial import ConvexHull, QhullError
from scipy.special import erf
from skimage.measure import find_contours, marching_cubes

import radai_vasos
import radai_vasos_rm as vasos_rm
from radai_lung_vasos import agrupar, desempacotar, empacotar  # noqa: F401  (o contorno sai no mesmo pacote dos vasos)

LIMITE_MM = 2.0
# GUARDA: para dentro o limite é maior. A rede aprende com contorno desenhado com cerca de 1 mm de folga, e para dentro a
# borda não tem para onde vazar; para fora, cada milímetro a mais alcança córtex, veia e dura.
RAZAO_PARA_DENTRO = 1.5
DOBRA_MM = 2.0
BORRAO_MM = 1.3
PASSO_PERFIL = 0.2
FUNDO_MM, FORA_MM = 3.5, 4.75
VOLTAS = 5
PAROU_MM = 0.05
ALISA_MM = 0.45
TENSAO = 1.5
VIZINHANCA_MM = 1.3
ESPALHA_MM = 0.7
RASO_MM = 1.8
PISO = 0.35
REALCE_MIN = 60.0
DISCORDA_MM = 0.5
APOIO_MIN = 0.45
NO_LIMITE_MAX = 0.30
DIAMETRO_MIN = 2.0
GRANDE_MM3 = 500.0
FAIXA = 9.0
FINO_MM = 0.25
NECROSE_MIN_MM3 = 65.0
NECROSE_RAIO_MM = 1.5
AREA_MIN_MM2 = 0.4
FOLGA_CENTRO_MM = 0.05
FECHA_NO_VASO_MM, FECHA_GANHO_MIN = 1.5, 0.12
ARREDONDA_MM = 0.002

CORTE_AVISO_MM = 1.05
VOXELS_MAX = 4_500_000
PASSO_FINO, PASSO_FINO_MAX = 0.5, 0.8
GRUPO_MAX_ML = 480.0
MUITAS = 12
LADO_MUITAS_MM, VOLTA_MUITAS_MM = 40.0, 15.0
PARTIDA_MM = 1.0
PARTIDA_MUDA = 0.15
PARTIDA_MAX_ML = 5.0
QUANTUM_MM = 0.02
FURO_MIN_MM2 = 1.5
CURVA_MM = 0.01
INCERTA_AVISO = 0.25
PECA_MIN_MM3 = 4.0
VEZES_PARTIR = 4
VOLUME_CONFIA_MM = 4.0
ALONGADA, ALONGADA_LARGURA_MM = 2.4, 6.0
ALONGADA_LIGADA, BRILHO_DE_VASO, CONTINUA_MM = 1.6, 0.7, 5.0
PLANOS = ("sagital", "coronal", "axial")
METASTASE, VASOS = "Metastasis", "BrainVessels"
# GUARDA: veia, artéria, dura e plexo coroide brilham igual nesta imagem. O contato é com uma estrutura que realça, e o texto
# da tela não pode dizer que ela é vaso.
AVISOS = ("borda_mantida", "borda_incerta", "depende_da_partida", "separada_de_outra", "vaso_separado",
          "encosta_em_estrutura_que_realca", "forma_de_vaso", "volume_pouco_confiavel", "sem_vasos", "nenhum_vaso_visto",
          "corte_grosso", "erro")

MOTIVOS = ("", "realce_fraco", "sem_borda", "passou_do_limite", "nao_convergiu", "partiu", "pequena")
SEM_APOIO = ("vaso", "vizinha", "imagem", "fraco", "sem_queda", "discorda", "limite")


def _vetor(passo):
    return np.broadcast_to(np.asarray(passo, float), (3,)).copy()


def _com_sinal(x, sp, forma):
    """Aceita máscara ou distância com sinal; None quer dizer que não há nada por perto."""
    if x is None:
        return np.full(forma, FAIXA, np.float32)
    x = np.asarray(x)
    if x.shape != tuple(forma):
        raise ValueError("As grades da imagem e das máscaras são diferentes.")
    if x.dtype == bool:
        x = radai_vasos.assinada(x, sp)
    return np.clip(x, -FAIXA, FAIXA).astype(np.float32)


@lru_cache(maxsize=16)
def _esfera_borrada(sigma):
    """Raio medido pela meia altura do pico medido, para cada raio verdadeiro."""
    raio = np.r_[np.arange(.3, 4, .05), np.arange(4, 25, .5)]
    medido = []
    for R in raio:
        r = np.linspace(1e-3, R + 3 * sigma, 1500)
        a = math.sqrt(2) * sigma
        c = .5 * (erf((R - r) / a) + erf((R + r) / a)) - sigma / (r * math.sqrt(2 * math.pi)) * (
            np.exp(-((R - r) / a) ** 2) - np.exp(-((R + r) / a) ** 2))
        medido.append(r[np.flatnonzero(c >= .5 * c[0])[-1]])
    return raio, np.array(medido)


def encolhe(raio_medido, sigma):
    """Quanto a meia altura fica por dentro da parede numa esfera deste tamanho, só pelo borrão da aquisição."""
    raio, medido = _esfera_borrada(round(float(sigma), 3))
    return float(np.clip(np.interp(raio_medido, medido, raio - medido), 0, .35))


class _Malha:
    """Superfície do nível zero, com normal, área e vizinhança dos pontos."""

    def __init__(self, sd, sp, alisa=ALISA_MM):
        fundo = -float(sd.min())
        # GUARDA: numa lesão pequena o alisamento inteiro apagaria a superfície.
        self.campo = ndi.gaussian_filter(sd, min(alisa, .22 * max(fundo, .5)) / sp, mode="nearest")
        if self.campo.min() >= 0:
            self.campo = sd
        v, self.f, _, _ = marching_cubes(np.pad(self.campo, 2, constant_values=FAIXA), 0.0,
                                         step_size=1 + (float((sd < 0).sum()) * float(np.prod(sp)) > GRANDE_MM3))
        v = v - 2
        g = np.stack([ndi.map_coordinates(c, v.T, order=1, mode="nearest") for c in np.gradient(self.campo, *sp)], 1)
        self.n = g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-6)
        self.v = v * sp
        a, b, c = (self.v[self.f[:, k]] for k in range(3))
        t = .5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        self.area = np.bincount(self.f.ravel(), np.repeat(t, 3) / 3, len(v))
        i, j = self.f[:, [0, 1, 2, 1, 2, 0]].ravel(), self.f[:, [1, 2, 0, 0, 1, 2]].ravel()
        A = coo_matrix((np.ones(len(i), np.float32), (i, j)), (len(v),) * 2).tocsr()
        A.data[:] = 1.0
        grau = np.asarray(A.sum(1)).ravel()
        self.lap = diags(grau) - A
        self.media = diags(1 / (grau + 1)) @ (A + diags(np.ones(len(v))))
        aresta = float(np.mean(np.linalg.norm(a - b, axis=1)))
        self.passadas = int(np.clip(round((VIZINHANCA_MM / max(aresta, .1)) ** 2 * 1.4), 3, 40))

    def volta(self, x, peso):
        """Média de cada ponto com os vizinhos, só com quem tem peso; NaN onde não há ninguém."""
        a, b = np.where(peso > 0, x, 0.0) * peso, peso.astype(float)
        for _ in range(self.passadas):
            a, b = self.media @ a, self.media @ b
        return np.where(b > 1e-4, a / np.maximum(b, 1e-9), np.nan)

    def resolver(self, alvo, peso):
        """Deslocamento liso; ponto sem peso segue os vizinhos, e ponto que destoa deles perde força."""
        w, d = peso.copy(), np.zeros(len(alvo))
        for _ in range(4):
            M = (diags(w + 1e-3) + TENSAO / 6 * self.lap).tocsr()
            d, _ = cg(M, w * alvo, x0=d, rtol=1e-4, maxiter=400, M=diags(1 / M.diagonal()))
            w = peso / (1 + ((alvo - d) / .4) ** 2)
        return d


def _ate_a_borda(I, k, limiar, inicio):
    """Posição em que o perfil cruza o limiar para baixo, do pico para fora; NaN se não cruza."""
    j = np.arange(I.shape[1] - 1)[None]
    cai = (I[:, :-1] >= limiar[:, None]) & (I[:, 1:] < limiar[:, None]) & (j >= k[:, None])
    tem, q = cai.any(1), cai.argmax(1)
    r = np.arange(len(I))
    a, b = I[r, q], I[r, q + 1]
    return np.where(tem, inicio + PASSO_PERFIL * (q + (a - limiar) / np.maximum(a - b, 1e-3)), np.nan), q


def _mediana(J):
    """Mediana por linha sem os vazios, e quantos valores havia."""
    J = np.sort(J, 1)
    n = np.isfinite(J).sum(1)
    r, m = np.arange(len(J)), np.maximum(n - 1, 0)
    return np.where(n > 0, .5 * (J[r, m // 2] + J[r, (m + 1) // 2]), np.nan), n


def _casca_fina(c, m, I, k, miolo, P, F, forte, u):
    """Realce verdadeiro de uma casca em volta de centro escuro.

    O borrão abaixa o pico de uma casca fina, e a meia altura do pico medido cairia fora da parede. A espessura entre as
    duas meias alturas diz quanto do realce sobrou; o realce corrigido muda as meias alturas, e por isso a conta se repete.
    """
    r, ordem = np.arange(len(I)), np.arange(len(u))[None]
    miolo = np.where(ordem < k[:, None], miolo, 1e6)
    Fd = miolo.min(1)
    escuro = forte & (Fd < F + .25 * (P - F))
    if not escuro.any():
        return P
    lado, cheio = .5 * (F + np.minimum(Fd, F)), P

    curva = c["sigma"] ** 2 / max(c["raio"] - 2.0, 1.5)
    for _ in range(10):
        nivel = .5 * (cheio + np.minimum(Fd, F))
        baixo = miolo < nivel[:, None]
        j = np.minimum(len(u) - 1 - baixo[:, ::-1].argmax(1), len(u) - 2)
        xd = u[j] + PASSO_PERFIL * np.clip((nivel - I[r, j]) / np.maximum(I[r, j + 1] - I[r, j], 1e-3), 0, 1)
        xf, _ = _ate_a_borda(I, k, .5 * (cheio + F), u[0])
        vale = escuro & baixo.any(1) & np.isfinite(xf)
        sobra = np.where(vale, erf(np.maximum(np.nan_to_num(xf) - xd - curva, .1) / (2 * math.sqrt(2) * c["sigma"])), 1.0)
        cheio = np.maximum((P - (1 - sobra) * lado) / np.maximum(sobra, .7), P)
    sobra = np.clip(np.nan_to_num(m.volta(sobra, forte.astype(float)), nan=1.0), .7, 1.0)
    return np.maximum((P - (1 - sobra) * lado) / sobra, P)


def _medir(c, m, sd):
    """Em cada ponto da superfície: onde a imagem põe a borda, quanto vale essa medida e por que falta."""
    u = np.arange(-FUNDO_MM, FORA_MM + .01, PASSO_PERFIL)
    q = (m.v[:, None] + m.n[:, None] * u[None, :, None]) / c["sp"]
    onde = q.reshape(-1, 3).T
    ler = lambda a: ndi.map_coordinates(a, onde, order=1, mode="nearest").reshape(len(m.v), -1)
    I = ler(c["h"])
    fora = ((q < -.5) | (q > np.array(sd.shape) - .5)).any(2)
    vaso, vizinha = ler(c["vasos"]) < .3, ler(c["divisa"]) > 0
    tirar = fora | vaso | vizinha
    # GUARDA: passado o centro da lesão, o perfil leria a parede do outro lado e o que está depois dela.
    interior = (u[None] >= 0) | (ler(sd) <= .5 * u[None])
    S = ndi.gaussian_filter1d(I, .19 / PASSO_PERFIL, axis=1, mode="nearest")
    S = np.where(tirar | ~interior, -1e6, S)
    r, normal = np.arange(len(I)), c["normal"]
    fundo_k = np.argmax(np.where(u[None] <= .25, S, -1e6), 1)
    raso_k = np.argmax(np.where((u[None] <= .25) & (u[None] >= -RASO_MM), S, -1e6), 1)
    # GUARDA: o pico vale perto da superfície. Numa lesão desigual, o ponto mais claro do miolo cortaria fora a parte
    # que realça menos; ele só serve quando ali perto não há realce, porque a rede marcou demais.
    minimo = max(REALCE_MIN, 2 * c["ruido"])
    kd = np.where(S[r, raso_k] - normal > np.maximum(minimo, .15 * (S[r, fundo_k] - normal)), raso_k, fundo_k)
    kf = np.argmax(np.where(u[None] <= 1.5, S, -1e6), 1)
    pd, pf = S[r, kd], S[r, kf]
    ordem = np.arange(len(u))[None]
    vale = np.where((ordem >= kd[:, None]) & (ordem <= kf[:, None]), S, 1e6).min(1)
    piso = normal + PISO * (pf - normal)

    k = np.where((vale >= piso) | (pd < piso), kf, kd)
    # GUARDA: realce que a rede já marcou continua na lesão. Sem isto, numa lesão desigual a borda pararia no fim da parte
    # mais clara e a parte que realça menos ficaria de fora.
    alto = np.zeros(S.shape, bool)
    alto[:, 1:-1] = (S[:, 1:-1] >= S[:, :-2]) & (S[:, 1:-1] > S[:, 2:])
    alto &= (ler(c["rede"]) < .2) & (S - normal > minimo) & (u[None] < FORA_MM)
    k = np.maximum(k, np.where(alto.any(1), len(u) - 1 - alto[:, ::-1].argmax(1), 0))
    pico = S[r, k]
    forte = (pico > -1e5) & (pico - normal > minimo)
    viz = m.volta(pico, forte.astype(float))

    parte = .5 * np.exp(-((np.nan_to_num(viz) - pico) / (5 * max(c["ruido"], 1.0))) ** 2)
    P = np.where(forte, (1 - parte) * pico + parte * np.nan_to_num(viz), np.nan_to_num(viz, nan=normal))
    P = np.maximum(P, normal + 1)
    _, q0 = _ate_a_borda(np.where(tirar, 1e6, I), k, normal + .5 * (P - normal), u[0])
    j = q0[:, None] + np.arange(int(.8 / PASSO_PERFIL), int(3.0 / PASSO_PERFIL))[None]
    J = np.where((j < len(u)), np.where(tirar, np.nan, I)[r[:, None], np.minimum(j, len(u) - 1)], np.nan)
    F, n = _mediana(J)
    tem = forte & (n >= 4)
    viz = m.volta(np.nan_to_num(F), tem.astype(float))
    F = np.where(tem, .6 * np.nan_to_num(F) + .4 * np.nan_to_num(viz), np.nan_to_num(viz, nan=normal))
    F = np.minimum(F, P - 1)
    cheio = _casca_fina(c, m, I, k, np.where(interior & ~tirar, I, 1e6), P, F, forte, u)
    T = np.minimum((cheio + F) / 2, P - .1 * (P - F))
    x, i = _ate_a_borda(I, k, T, u[0])
    achou = np.isfinite(x)
    x = np.nan_to_num(x)
    perto = np.zeros(len(I), bool)
    ao_lado = {}
    for nome, t in (("vaso", vaso), ("vizinha", vizinha), ("imagem", fora)):
        # GUARDA: vale o caminho inteiro do pico até logo depois da borda; olhar só a chegada deixa a borda do outro lado
        # do vaso passar por borda da lesão.
        soma = np.c_[np.zeros(len(I), int), np.cumsum(t, 1)]
        ao_lado[nome] = (soma[r, np.minimum(i + 2 + int(.7 / PASSO_PERFIL), len(u))] > soma[r, k]) & achou
        ao_lado[nome] |= ~achou & t[:, (u > -1) & (u < 2.5)].any(1)
        perto |= ao_lado[nome]
    peso = np.clip((P - F) / (10 * max(c["ruido"], 1.0)), .05, 1.0)
    peso = np.where(forte & achou & ~perto, peso, 0.0)
    falta = np.full(len(I), "", object)
    falta[~achou] = "sem_queda"
    falta[~forte] = "fraco"
    for nome, t in ao_lado.items():
        falta[t & (peso == 0)] = nome
    return np.clip(x, -c["dentro"], c["fora"]), peso, falta, P, F


def _uma_peca(sd, c=None):
    """Sem furo e num pedaço só; devolve também a parte que ficou de fora. As peças soltas que realçam ficam em `c`."""
    m = ndi.binary_fill_holes(sd < 0)
    lab, n = ndi.label(m)
    perdido = 0.0
    if n > 1:
        t = np.bincount(lab.ravel())
        t[0] = 0
        fica = lab == int(np.argmax(t))
        perdido = 1 - float(t.max()) / float(t.sum())
        if c is not None:
            _guardar_soltas(c, lab, int(np.argmax(t)))
        sd = np.where(m & ~fica, np.abs(sd) + .05, sd)
        m = fica
    return np.where(m & (sd >= 0), -.05, sd).astype(np.float32), perdido


def _guardar_soltas(c, lab, maior):
    """Guarda as peças que se separaram e realçam: podem ser outra lesão que a rede juntou com esta.

    GUARDA: vale em toda volta. A peça sai do campo na volta em que se solta, e a última volta já não a vê.
    """
    voxel = float(np.prod(c["sp"]))
    for i, s in enumerate(ndi.find_objects(lab), 1):
        if i == maior or s is None:
            continue
        q = lab[s] == i
        ml = float(q.sum()) * voxel
        if float(np.percentile(c["h"][s][q], 75)) - c["normal"] <= max(REALCE_MIN, 2 * c["ruido"]):
            continue

        if ml >= PECA_MIN_MM3 and float((c["vasos"][s][q] < 1.0).mean()) < .5:
            c["soltas"].append((s, q))
        else:
            c["perdido"] += ml


def _distancia(campo, sp):
    """Volta a valer distância perto da borda, sem mudar o nível zero. Longe dela só o sinal e a ordem importam."""
    g = np.sqrt(sum(c * c for c in np.gradient(campo, *(float(s) for s in sp))))
    return np.where(np.abs(campo) < 1.5, campo / np.clip(g, .4, 3.0), campo).astype(np.float32)


def _completar(h, sd, vasos, sp, normal, ruido):
    """Centro escuro que a rede deixou de fora: entra o buraco fechado em 3D pelo realce ligado à lesão, com a casca."""
    m, voxel = sd < 0, float(np.prod(sp))
    pico = float(np.percentile(h[m], 90))
    # GUARDA: lesão pequena não tem centro escuro visível; ali o buraco seria o vão entre ela, um vaso e o córtex.
    if m.sum() * voxel < NECROSE_MIN_MM3 or pico - normal < max(REALCE_MIN, 3 * ruido):
        return sd, 0.0
    claro = (h > normal + PISO * (pico - normal)) & (vasos > .3)
    lab, n = ndi.label(claro | m)
    casca = lab == np.bincount(lab[m]).argmax()
    fechada = ndi.binary_dilation(casca)
    buraco = ndi.binary_fill_holes(fechada) & ~fechada
    lab, n = ndi.label(buraco)
    if not n:
        return sd, 0.0
    toca = np.unique(lab[ndi.distance_transform_edt(~m, sampling=sp) <= 1.5])
    buraco = np.isin(lab, toca[toca > 0])
    if not (buraco & ~m).any():
        return sd, 0.0

    volta = ndi.binary_dilation(buraco) & ~buraco
    if (ndi.distance_transform_edt(buraco, sampling=sp).max() < NECROSE_RAIO_MM
            or (ndi.binary_dilation(m) & (volta | buraco)).sum() < .15 * volta.sum()):
        return sd, 0.0
    novo = m | buraco | (casca & (ndi.distance_transform_edt(~buraco, sampling=sp) <= 3.5))
    novo = ndi.binary_fill_holes(novo)
    ganho = float((novo & ~m).sum()) / float(m.sum())
    if ganho < .05:
        return sd, 0.0
    return np.minimum(sd, radai_vasos.assinada(novo, sp)).clip(-FAIXA, FAIXA).astype(np.float32), ganho


def _tecido(h, sd, vasos, outras, normal):
    """Brilho do encéfalo comum em volta da lesão: a parte clara dele, sem líquor, vaso nem outra lesão."""
    # GUARDA: no tronco, na cinzenta e no edema o encéfalo é mais escuro que a substância branca, e um anel que realça
    # pouco ficaria todo abaixo do limiar dela.
    v = h[(sd > 1.5) & (sd < 6.5) & (vasos > 1.0) & (outras > 1.0) & (h > .6 * normal) & (h < 1.4 * normal)]
    return float(np.clip(np.percentile(v, 75), .7 * normal, 1.2 * normal)) if len(v) > 200 else normal


def refinar(h, inicio, passo, vasos=None, outras=None, ruido=30.0, normal=1000.0, limite_mm=LIMITE_MM,
            borrao_mm=BORRAO_MM, passagem=None):
    """Borda da lesão a partir da máscara da rede; a lesão sai sempre, em um pedaço só e sem furo.

    `inicio`, `vasos` e `outras` aceitam distância com sinal ou máscara. `passagem` é a distância com sinal dos vasos que
    atravessam a máscara da rede: eles saem da lesão mesmo no fundo dela. Devolve um dicionário:
      sd        distância com sinal na grade de `h`, negativa dentro
      rede      a distância de partida, já com o centro escuro completado se foi o caso
      situacao  "refinada" ou "mantida"; `motivo` diz por que ficou a da rede (ver MOTIVOS)
      incerta   fração da área em que a imagem não mostra a borda; `por_que` divide essa fração
      onde      pontos (z, y, x) em mm, na origem da grade, do trecho incerto
      medido    números para conferência: apoio, desvio da última volta, ganho do centro completado, realce
      soltas    máscaras na grade de `h` das peças que se separaram e realçam. Não estão em `sd`: quem chama precisa refinar
                cada uma como outra lesão, senão ela some
    """
    sp, h = _vetor(passo), np.asarray(h, np.float32)
    rede = _com_sinal(inicio, sp, h.shape)
    if not (rede < 0).any():
        raise ValueError("A máscara da rede está vazia.")
    vasos, outras = (_com_sinal(x, sp, h.shape) for x in (vasos, outras))
    base, ganho = _completar(h, rede, vasos, sp, normal, ruido)
    fora = min(FAIXA, limite_mm + FORA_MM + 1)
    lo, hi = (f(np.argwhere(base < fora), axis=0) for f in (np.min, np.max))
    cx = tuple(slice(int(a), int(b) + 1) for a, b in zip(lo, hi))
    sd0 = base[cx]
    normal = _tecido(h[cx], sd0, vasos[cx], outras[cx], float(normal))
    c = dict(rede=sd0, h=h[cx], sp=sp, ruido=float(ruido), normal=normal, fora=float(limite_mm),
             dentro=RAZAO_PARA_DENTRO * float(limite_mm), sigma=borrao_mm / 2.3548, raio=-float(sd0.min()),
             # GUARDA: entre duas lesões a divisa é o meio do caminho. Sem ela, cada uma tomaria a folga da outra.
             divisa=np.where(outras[cx] < FAIXA, (sd0 - outras[cx]) / 2, -FAIXA).astype(np.float32))
    # GUARDA: o miolo da máscara é lesão mesmo quando a medida de tubo respondeu nele.
    c["vasos"] = np.where(sd0 < -1.5, FAIXA, vasos[cx]).astype(np.float32)
    if passagem is not None:
        c["vasos"] = np.minimum(c["vasos"], passagem[cx])
    c.update(soltas=[], perdido=0.0)
    sd = sd0
    if c["raio"] < 1.0:

        x = np.indices(sd0.shape, np.float32)
        alto = np.where(sd0 < max(0.0, float(sd0.min()) + .3), c["h"], -1e6)
        p0 = np.unravel_index(int(np.argmax(alto)), alto.shape)
        sd = np.minimum(sd0, np.sqrt(sum(((x[e] - p0[e]) * sp[e]) ** 2 for e in range(3))) - 1.0).astype(np.float32)
    guarda = np.minimum(sd, sd0)
    perdido, desvio = 0.0, 9.0
    for volta in range(VOLTAS):
        m = _Malha(sd, sp)
        alvo, peso, falta, P, F = _medir(c, m, sd)
        d = m.resolver(alvo, peso)
        antes = sd
        sd, perdido = _mover(c, m, sd, d, guarda)
        perto = np.abs(sd) < .5
        desvio = float(np.abs(sd - antes)[perto].clip(0, 3).mean()) if perto.any() else FAIXA
        if desvio < PAROU_MM:
            break
    raio = (3 * _volume(sd, sp) / (4 * math.pi)) ** (1 / 3)
    folga = encolhe(raio, c["sigma"])
    sd, perdido = _mover(c, m, sd, np.full(len(m.v), folga), guarda, da_malha=False)
    if passagem is not None:
        sd = _fechar_no_vaso(sd, passagem[cx], sd0, sp)
    m = _Malha(sd, sp, 0.1)
    alvo, peso, falta, P, F = _medir(c, m, sd)
    borda0 = ndi.map_coordinates(sd0, (m.v / sp).T, order=1, mode="nearest")
    falta[(peso > 0) & (np.abs(alvo + folga) > DISCORDA_MM)] = "discorda"
    falta[(borda0 > c["fora"] - .1) | (borda0 < .1 - c["dentro"])] = "limite"
    a = m.area / m.area.sum()
    por_que = {nome: round(float(a[falta == nome].sum()), 3) for nome in SEM_APOIO}
    apoio = float(a[peso > 0].sum())
    medido = dict(apoio=round(apoio, 3), desvio_mm=round(desvio, 3), voltas=volta + 1, completou=round(ganho, 3),
                  correcao_mm=round(folga, 3), normal=round(normal), realce=round(float(np.average(P, weights=a) - normal)),
                  fundo=round(float(np.average(F, weights=a))))
    soltas = []
    for quais, q in c["soltas"]:
        novo = np.zeros(h.shape, bool)
        novo[cx][quais] = q

        junta = [x for x in soltas if (x & novo).any()]
        soltas = [x for x in soltas if not (x & novo).any()] + [np.logical_or.reduce(junta + [novo])]
    motivo = ""
    if apoio < APOIO_MIN:
        motivo = "realce_fraco" if por_que["fraco"] > .5 * (1 - apoio) else "sem_borda"
    elif c["perdido"] > .25 * _volume(sd, sp):
        motivo = "partiu"
    elif por_que["limite"] > NO_LIMITE_MAX:
        motivo = "passou_do_limite"
    elif desvio > .25:
        motivo = "nao_convergiu"
    elif 2 * raio + 2 * folga < DIAMETRO_MIN:
        motivo = "pequena"
    if motivo:
        return dict(sd=rede, rede=rede, situacao="mantida", motivo=motivo, incerta=1.0, por_que=por_que,
                    onde=np.zeros((0, 3), np.float32), passo=sp, medido=medido, soltas=soltas)
    saida = np.maximum(base, .5).astype(np.float32)
    longe = np.clip(radai_vasos.assinada(sd < 0, sp), -FAIXA, FAIXA)
    saida[cx] = np.where(np.abs(sd) < 1.0, sd, longe)
    ruim = falta != ""
    return dict(sd=saida, rede=base, situacao="refinada", motivo="", incerta=round(float(a[ruim].sum()), 3),
                por_que=por_que, onde=(m.v[ruim] + lo * sp).astype(np.float32), passo=sp, medido=medido, soltas=soltas)


def _fechar_no_vaso(sd, vaso, rede, sp):
    """O centro escuro que se abriu quando o vaso colado saiu volta para a lesão, até o vaso e só dentro da marca da rede."""
    m = sd < 0
    longe = ndi.distance_transform_edt(~(m | (vaso < 0)), sampling=sp) > FECHA_NO_VASO_MM
    junto = ndi.binary_fill_holes(ndi.distance_transform_edt(~longe, sampling=sp) > FECHA_NO_VASO_MM)
    novo = m | (junto & (rede < 0) & (vaso > .25))
    lab, n = ndi.label(novo)
    novo = lab == np.bincount(lab[m]).argmax()
    # GUARDA: na lesão cheia o fechamento só acrescenta a quina entre ela e o vaso, que não é lesão.
    ganho = float((novo & ~m).sum()) / float(m.sum())
    if ganho < FECHA_GANHO_MIN:
        return sd
    return np.minimum(sd, radai_vasos.assinada(novo, sp)).clip(-FAIXA, FAIXA).astype(np.float32)


def _mover(c, m, sd, d, guarda, da_malha=True):
    """Leva o deslocamento dos pontos para o campo, dentro dos limites, e refaz a distância."""
    campo = m.campo if da_malha else sd
    q = np.clip(np.round(m.v / c["sp"]).astype(int), 0, np.array(campo.shape) - 1)
    soma, conta = np.zeros(campo.shape, np.float32), np.zeros(campo.shape, np.float32)
    np.add.at(soma, tuple(q.T), d * m.area)
    np.add.at(conta, tuple(q.T), m.area)
    soma, conta = (ndi.gaussian_filter(x, ESPALHA_MM / c["sp"], truncate=5) for x in (soma, conta))
    novo = campo - np.where(conta > 1e-7, soma / np.maximum(conta, 1e-7), 0).astype(np.float32)
    novo = np.maximum(novo, guarda - c["fora"])
    novo = np.minimum(novo, guarda + c["dentro"])
    # GUARDA: o vaso é parede. Só tirá-lo do perfil não basta: se a superfície passa por ele, o brilho em volta a segura lá.
    novo = np.maximum(np.maximum(novo, c["divisa"]), -c["vasos"])
    vao = (novo > 0) & (guarda < -1.5)
    if vao.any():
        # GUARDA: num anel aberto o centro escuro tem saída para fora, e a superfície entraria por ela: a lesão viraria um C.
        # A folga da caixa passa do alcance do fechamento, e o resultado é o mesmo do volume inteiro.
        cx = tuple(slice(max(0, s.start - f), s.stop + f) for s, f in
                   zip(ndi.find_objects(vao.astype(np.uint8))[0], np.ceil(3 * DOBRA_MM / c["sp"]).astype(int)))
        perto = ndi.distance_transform_edt(novo[cx] > 0, sampling=c["sp"]) < DOBRA_MM
        # GUARDA: sem nenhum ponto de fora na caixa, a transformada de distância devolve um número sem sentido.
        fechado = -DOBRA_MM if perto.all() else DOBRA_MM - ndi.distance_transform_edt(perto, sampling=c["sp"])
        novo[cx] = np.where(vao[cx] & (fechado < novo[cx]), fechado, novo[cx])
        novo = np.maximum(np.maximum(novo, c["divisa"]), -c["vasos"])
    novo, perdido = _uma_peca(novo, c)
    if not (novo < 0).any():
        return sd, 1.0
    return _distancia(novo, c["sp"]), perdido


def _volume(sd, sp):
    """Volume em mm3 com a fração do voxel da borda."""
    return float(np.clip(.5 - sd / float(np.mean(sp)), 0, 1).sum() * np.prod(sp))


def _vertices(sd, sp):
    return marching_cubes(np.pad(sd, 1, constant_values=FAIXA), 0.0)[0] * sp - sp


def _maior_corda(p):
    """Maior distância entre dois pontos, e a direção dela."""
    try:
        p = p[ConvexHull(p).vertices]
    except (QhullError, ValueError):
        pass
    d = np.linalg.norm(p[:, None] - p[None], axis=-1)
    i, j = np.unravel_index(int(np.argmax(d)), d.shape)
    return float(d[i, j]), p[j] - p[i]


def _largura(aneis, eixo):
    """Maior corda da seção na direção perpendicular ao eixo."""
    u = eixo / max(float(np.linalg.norm(eixo)), 1e-6)
    giro = np.array([[u[0], u[1]], [-u[1], u[0]]])
    melhor = 0.0
    for anel in aneis:
        p = np.vstack([anel, anel[:1]]) @ giro.T
        for s in np.arange(p[:, 0].min() + .05, p[:, 0].max(), .1):
            a, b = p[:-1], p[1:]
            k = (a[:, 0] <= s) != (b[:, 0] <= s)
            y = np.sort(a[k, 1] + (s - a[k, 0]) / (b[k, 0] - a[k, 0]) * (b[k, 1] - a[k, 1]))
            if len(y) > 1:
                melhor = max(melhor, float((y[1::2] - y[::2]).max()))
    return melhor


def medidas(borda, passo=None):
    """Tamanho da lesão em mm e mL. `borda` é o que `refinar` devolve, ou uma distância com sinal com o passo dela."""
    sd = borda["sd"] if isinstance(borda, dict) else np.asarray(borda, np.float32)
    sp = _vetor(borda["passo"] if passo is None else passo)
    if not (sd < 0).any():
        return dict(volume_ml=0.0, longo_mm=0.0, curto_mm=0.0, equivalente_mm=0.0, longo_3d_mm=0.0, corte_mm=None)
    cx = radai_vasos.caixa(sd < 0, sp, 2.0)
    sd, z0 = sd[cx], cx[0].start
    vol = _volume(sd, sp)
    longo, eixo, onde, no_corte = 0.0, None, 0, None
    for z in range(sd.shape[0]):
        if sd[z].min() >= 0:
            continue
        aneis = [q[:-1] * sp[1:] for q in find_contours(np.pad(sd[z], 1, constant_values=FAIXA), 0.0) if len(q) > 3]
        for anel in aneis:
            v, e = _maior_corda(anel)
            if v > longo:
                longo, eixo, onde, no_corte = v, e, z, aneis
    curto = _largura(no_corte, eixo) if no_corte else 0.0
    return dict(volume_ml=round(vol / 1000, 4), longo_mm=round(longo, 2), curto_mm=round(min(curto, longo), 2),
                equivalente_mm=round((6 * vol / math.pi) ** (1 / 3), 2),
                longo_3d_mm=round(max(longo, _maior_corda(_vertices(sd, sp))[0]), 2),
                corte_mm=round((onde + z0) * float(sp[0]), 2))


def _na_reta(n, sp_fino, pos):
    """Matriz que lê, por interpolação linear, as posições `pos` (mm, origem no primeiro voxel fino)."""
    t = np.clip(pos / sp_fino, 0, n - 1)
    i = np.minimum(np.floor(t).astype(int), max(n - 2, 0))
    m = np.zeros((len(pos), n), np.float32)
    r = np.arange(len(pos))
    m[r, i] = 1 - (t - i)
    m[r, np.minimum(i + 1, n - 1)] += t - i
    return m


def _sub(s):
    """Partes em que cada pixel de lado `s` mm é dividido no desenho do contorno; sempre par."""
    return 2 * max(1, int(math.ceil(s / FINO_MM / 2)))


def _nos(a, b, s):
    """Posições em mm, no eixo da série, dos nós do desenho que cobrem os pixels de `a` até `b` (sem o último)."""
    # GUARDA: a malha passa pelo centro de cada pixel. É o que garante que o anel e a máscara digam a mesma coisa.
    n = _sub(s)
    return (np.arange(-n // 2, (b - a - 1) * n + n // 2 + 1) / n + a) * s


def _mesmos_centros(xy, dentro, sp):
    """O anel contém os mesmos centros de pixel, com folga para a posição arredondada ao gravar.

    GUARDA: sem a folga, um centro a milésimos da linha troca de lado na releitura, e a conferência reprova o contorno inteiro.
    """
    from radai_rt import centros_no_poligono
    lo = np.maximum(np.floor(xy.min(0)).astype(int) - 1, 0)
    hi = np.minimum(np.ceil(xy.max(0)).astype(int) + 1, np.array(dentro.shape[::-1]) - 1)
    certo = dentro[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1]
    x, y = ARREDONDA_MM / sp[1], ARREDONDA_MM / sp[0]
    return bool(dentro.sum() == certo.sum()) and all(
        np.array_equal(centros_no_poligono(xy + d, lo[0], hi[0], lo[1], hi[1]), certo) for d in ((0, 0), (x, y), (x, -y), (-x, y), (-x, -y)))


def _aneis(f, sp, canto, furos=False, curva_mm=CURVA_MM):
    """Anéis do nível zero de um corte e os centros de pixel que eles contêm.

    `f` está nos nós de `_nos` para os dois eixos do corte; `sp` e `canto` são o lado do pixel e o primeiro pixel (y, x).
    Devolve ([(pontos (x, y) em índice da série, área em mm2, negativa no furo)], máscara do recorte). Sem `furos`, todo
    vão interno é preenchido.
    """
    from radai_rt import centros_no_poligono
    sub = [_sub(s) for s in sp]
    no = tuple(slice(n // 2, None, n) for n in sub)
    f = f.copy()
    # GUARDA: a posição é arredondada ao gravar; centro de pixel em cima da linha trocaria de lado na releitura.
    f[no] = np.where(f[no] < 0, np.minimum(f[no], -FOLGA_CENTRO_MM), np.maximum(f[no], FOLGA_CENTRO_MM))
    if not furos:
        f = np.where(ndi.binary_fill_holes(f < 0), np.minimum(f, -1e-3), f)
    forma = tuple((n - 1) // s for n, s in zip(f.shape, sub))
    mascara, lista = np.zeros(forma, bool), []
    for anel in find_contours(np.pad(f, 1, constant_values=FAIXA), 0.0):
        p = anel[:-1] - 1
        if len(p) < 3:
            continue
        xy = np.c_[p[:, 1] / sub[1] - .5, p[:, 0] / sub[0] - .5]
        area = -.5 * float(np.dot(xy[:, 0], np.roll(xy[:, 1], -1)) - np.dot(np.roll(xy[:, 0], -1), xy[:, 1]))
        if abs(area) * sp[0] * sp[1] < AREA_MIN_MM2:
            continue
        xy = xy[::-1]
        dentro = centros_no_poligono(xy, 0, forma[1] - 1, 0, forma[0] - 1)
        curto = cv2.approxPolyDP(xy.astype(np.float32)[:, None], curva_mm / float(max(sp)), True)[:, 0].astype(float)
        if len(curto) >= 3 and _mesmos_centros(curto, dentro, sp):
            xy = curto
        mascara ^= dentro
        lista.append((xy + [canto[1], canto[0]], area * sp[0] * sp[1]))
    return lista, mascara


def contornos(borda, grade, canto=(0, 0, 0)):
    """Anéis da lesão em cada corte da série e a máscara que eles contêm.

    `grade` é a grade fina: `forma0` e `sp0` do recorte da série, `sp` da fina. `canto` é o primeiro voxel do recorte na
    série inteira. Devolve (pacote de `empacotar`, com z e (x, y) em índice da série inteira; máscara do recorte).
    """
    sp0, sp = np.array(grade.sp0, float), np.array(grade.sp, float)
    for sd in (borda["sd"], borda["rede"]):

        lista, mascara = [], np.zeros(grade.forma0, bool)
        campo = _Campo(sd, sp, .5 * sp - .5 * sp0, sp0, tuple(slice(0, n) for n in grade.forma0))
        for z in range(grade.forma0[0]):
            f = campo.corte(z)
            if f is None:
                continue
            aneis, mascara[z] = _aneis(f, sp0[1:], canto[1:])
            lista += [(z + int(canto[0]), xy, area) for xy, area in aneis]
        if mascara.any():
            return empacotar(lista), mascara
    raise ValueError("A lesão não contém nenhum centro de pixel da série.")


class _Campo:
    """Distância com sinal da grade fina lida nos cortes da série, dentro de uma janela de pixels."""

    def __init__(self, sd, passo, canto_mm, sp, janela, quantum=1.0):
        self.sd, self.sp, self.janela, self.quantum = sd, np.asarray(sp, float), janela, quantum
        self.passo, self.canto = np.asarray(passo, float), np.asarray(canto_mm, float)
        self.y, self.x = (_na_reta(sd.shape[e], self.passo[e],
                                   _nos(janela[e].start, janela[e].stop, self.sp[e]) - self.canto[e]) for e in (1, 2))

    def corte(self, z, meia_mm=0.0):
        """O corte `z` nos nós do desenho; None quando não há nada nele. Com `meia_mm`, o menor valor dentro da espessura."""
        if not self.janela[0].start <= z < self.janela[0].stop:
            return None
        sai = None
        for d in ((-meia_mm, 0.0, meia_mm) if meia_mm else (0.0,)):
            t = float(np.clip((z * self.sp[0] + d - self.canto[0]) / self.passo[0], 0, self.sd.shape[0] - 1))
            i = min(int(t), max(self.sd.shape[0] - 2, 0))
            a = self.sd[i] * np.float32(1 - (t - i)) + self.sd[min(i + 1, self.sd.shape[0] - 1)] * np.float32(t - i)
            sai = a if sai is None else np.minimum(sai, a)
        if sai.min() >= 0:
            return None
        return (self.y @ sai.astype(np.float32) @ self.x.T) * np.float32(self.quantum)


def _dentro_do_anel(p, xy):
    a, b = xy, np.roll(xy, -1, axis=0)
    k = (a[:, 1] > p[1]) != (b[:, 1] > p[1])
    x = a[k, 0] + (p[1] - a[k, 1]) * (b[k, 0] - a[k, 0]) / (b[k, 1] - a[k, 1])
    return bool((x > p[0]).sum() % 2)


def _ligar_furos(aneis):
    """Liga cada furo ao anel em volta dele por uma fenda de largura zero, e a soma dos anéis passa a dar a máscara.

    GUARDA: o formato do RTSTRUCT não tem furo, e quem confere soma os anéis. A fenda vai e volta pelos mesmos dois pontos:
    com outro ponto na volta, ela teria área e trocaria pixel.
    """
    cheios = [[np.asarray(xy), area] for xy, area in aneis if area > 0]
    for xy, area in sorted((a for a in aneis if a[1] < 0), key=lambda a: a[1]):
        donos = [c for c in cheios if c[1] > -area and _dentro_do_anel(xy[0], c[0])]
        if not donos:
            continue
        dono = min(donos, key=lambda c: c[1])
        d = np.linalg.norm(dono[0][:, None] - xy[None], axis=2)
        i, j = np.unravel_index(int(np.argmin(d)), d.shape)
        dono[0] = np.concatenate([dono[0][:i + 1], xy[j:], xy[:j + 1], dono[0][i:]])
        dono[1] += area
    return [(xy, area) for xy, area in cheios]


class Cancelado(RuntimeError):
    """Quem chamou pediu para parar."""


def _em_8_bits(sd):
    return np.clip(np.rint(np.nan_to_num(sd, nan=9.0) / QUANTUM_MM), -127, 127).astype(np.int8)


def _forma_de_vaso(sd, sp):
    """Lesão comprida e fina como um pedaço de vaso. Só avisa: quem decide é o médico."""
    q = np.argwhere(sd < 0) * sp
    if len(q) < 8:
        return False
    # GUARDA: o voxel tem tamanho; sem ele a lesão de um voxel de largura pareceria infinitamente comprida.
    e = np.sqrt(np.linalg.eigvalsh(np.cov(q.T) + np.diag(sp ** 2 / 12)))
    return bool(e[2] >= ALONGADA * e[1] and 4 * e[1] <= ALONGADA_LARGURA_MM)


def _continua_vaso(v, sd, h, g):
    """Lesão alongada, tão clara quanto os vasos, com vaso na continuação das duas pontas: pode ser um trecho dele. Só avisa."""
    q, e = np.argwhere(sd < 0), v["linhas"]
    if len(q) < 8 or not len(e):
        return False
    mm = g.mm(q)
    val, vec = np.linalg.eigh(np.cov(mm.T) + np.diag(np.asarray(g.sp) ** 2 / 12))
    val = np.sqrt(val)
    if val[2] < ALONGADA_LIGADA * val[1] or 4 * val[1] > ALONGADA_LARGURA_MM:
        return False
    d = ndi.map_coordinates(sd, g.indice(e[:, :3]).T, order=1, mode="nearest") - e[:, 3]
    rumo = e[:, :3] - mm.mean(0)
    lado = rumo @ vec[:, 2]
    perto = d <= CONTINUA_MM
    ponta = perto & (np.abs(lado) > .7 * np.linalg.norm(rumo, axis=1))
    if not ((ponta & (lado > 0)).any() and (ponta & (lado < 0)).any()):
        return False
    vaso = float(np.percentile(ndi.map_coordinates(h, g.indice(e[perto, :3]).T, order=1, mode="nearest"), 75))
    return float(np.percentile(h[sd < 0], 75)) - 1000.0 >= BRILHO_DE_VASO * (vaso - 1000.0)


class _Lesao:
    """Uma lesão da máscara da rede: caixa e voxels na série, e o que o cálculo dela devolve."""

    def __init__(self, caixa, mascara):
        self.caixa, self.mascara = caixa, mascara
        self.recorte = self.campo_rede = self.cubo = None
        self.dados = {}

    def posicao(self, sp):
        """Grava e devolve o centro da máscara da rede, em índice da série."""
        centro = np.argwhere(self.mascara).mean(0) + [x.start for x in self.caixa]
        self.dados.update(centro_mm=[round(float(v), 2) for v in centro * sp], centro_indice=[round(float(v), 1) for v in centro])
        return centro


def _separar(rede, sp, orientacao):
    """As lesões da máscara, da mais alta para a mais baixa na cabeça."""
    s = ndi.find_objects((rede != 0).astype(np.uint8))
    if not s:
        return []
    s = s[0]
    r = rede[s]
    if r.dtype == bool or len(np.unique(r)) <= 2:
        r, _ = ndi.label(r != 0, np.ones((3, 3, 3), bool), output=np.int32)
    lista = []
    for i, c in enumerate(ndi.find_objects(r), 1):
        if c is None:
            continue
        m = r[c] == i
        lista.append(_Lesao(tuple(slice(a.start + b.start, a.start + b.stop) for a, b in zip(s, c)), m))
    return _numerar(lista, sp, orientacao)


def _numerar(lista, sp, orientacao):
    """Ordem de cima para baixo na cabeça, com o número de cada uma."""
    # GUARDA: o corte zero pode ser o do alto da cabeça ou o de um lado dela; quem diz onde é cima é a orientação.
    cima = np.array([1.0, 0, 0]) if orientacao is None else np.asarray(orientacao, float).reshape(3, 3)[:, 2]
    chave = []
    for i, o in enumerate(lista):
        centro = o.posicao(sp)
        chave.append((-round(float(centro * sp @ cima), 1), [round(float(v), 3) for v in centro], i))
    lista = [lista[k[-1]] for k in sorted(chave)]
    for i, o in enumerate(lista, 1):
        o.dados["numero"] = i
    return lista


def _na_caixa(o, s):
    """A máscara de uma lesão no recorte `s` da série."""
    m = np.zeros(tuple(x.stop - x.start for x in s), bool)
    de, para = [], []
    for a, b in zip(o.caixa, s):
        lo, hi = max(a.start, b.start), min(a.stop, b.stop)
        if lo >= hi:
            return m
        de.append(slice(lo - a.start, hi - a.start))
        para.append(slice(lo - b.start, hi - b.start))
    m[tuple(para)] = o.mascara[tuple(de)]
    return m


class _Serie:
    """O que é da série inteira: imagem, lesões, escala do brilho e o que foi recusado."""

    def __init__(self, img, sp, rede, encefalo, orientacao=None):
        self.falhas, self.conferir = [], []
        self.img, self.sp, self.orientacao = self._finita(img), _vetor(sp), orientacao
        rede = np.asarray(rede)
        if img.ndim != 3 or rede.shape != img.shape or (encefalo is not None and encefalo.shape != img.shape):
            raise ValueError("As grades da imagem e das máscaras são diferentes.")
        self.forma = img.shape
        self.lesoes = _separar(rede, self.sp, orientacao)
        self.info, self.recusa, self.sangue = None, "", 2000.0
        self.encefalo = encefalo
        normal = (0, 0, 1) if orientacao is None else np.asarray(orientacao, float).reshape(3, 3)[0]
        self.plano = PLANOS[int(np.argmax(np.abs(normal)))]

    def _finita(self, img):
        """Troca voxel que não é número pela média dos vizinhos, ou pelo menor valor da série onde não há vizinho."""
        # GUARDA: um só voxel assim, perto da lesão, vira um buraco inteiro na leitura cúbica.
        if img.dtype.kind != "f":
            return img
        ruim = [(z, *np.nonzero(~np.isfinite(corte))) for z, corte in enumerate(img) if not np.isfinite(corte).all()]
        if not ruim:
            return img
        q = np.concatenate([np.c_[np.full(len(y), z), y, x] for z, y, x in ruim])
        self.falhas.append("imagem:%d voxels sem valor" % len(q))
        menor = min(float(corte[np.isfinite(corte)].min()) for corte in img if np.isfinite(corte).any())
        volta = np.argwhere(np.ones((3, 3, 3), bool)) - 1
        soma, conta = np.zeros(len(q)), np.zeros(len(q))
        for d in volta:
            v = img[tuple(np.clip(q + d, 0, np.array(img.shape) - 1).T)]
            bom = np.isfinite(v)
            soma += np.where(bom, v, 0)
            conta += bom
        novo = img.copy()
        novo[tuple(q.T)] = np.where(conta > 0, soma / np.maximum(conta, 1), menor)
        return novo

    def medir_escala(self):
        try:
            if self.encefalo is None:
                raise vasos_rm.SemVasos("encefalo_vazio")
            todas = np.zeros(self.forma, bool)
            for o in self.lesoes:
                todas[o.caixa] |= o.mascara
            self.info = vasos_rm.escala(self.img, self.sp, self.encefalo, todas)
            self.sangue = float(self.info["sangue"])
        except vasos_rm.SemVasos as erro:
            self.recusa, self.info = erro.codigo, erro.info
        except (ValueError, IndexError, FloatingPointError, MemoryError, np.linalg.LinAlgError) as erro:
            self.recusa = "erro"
            self.falhas.append("escala:" + type(erro).__name__)

    def grupos(self, quais=None):
        """Cubos da série com as lesões de cada um. Lesões próximas dividem o cálculo dos vasos."""
        quais = list(range(len(self.lesoes))) if quais is None else list(quais)
        folga = 0.0 if self.recusa else vasos_rm.FOLGA_MM
        lado = (LADO_MUITAS_MM, VOLTA_MUITAS_MM) if len(self.lesoes) > MUITAS else ()
        cubos = []
        for k in quais:
            o = self.lesoes[k]
            o.cubo = vasos_rm.em_volta(o.caixa, self.sp, self.forma, 0.0, *lado)
            cubos.append(tuple((x.start, x.stop) for x in vasos_rm.em_volta(o.caixa, self.sp, self.forma, folga, *lado)))
        volume = lambda b: math.prod(hi - lo for lo, hi in b)
        teto = GRUPO_MAX_ML * 1000 / float(np.prod(self.sp))
        juntos = agrupar(cubos, volume, teto)
        return [(tuple(slice(*x) for x in u), [quais[i] for i in ordem]) for u, ordem in sorted(juntos, key=lambda g: g[1][0])]

    def calcular(self, s, quais):
        """Vasos e borda das lesões de um cubo. Erro numa lesão fica nela."""
        t0 = time.perf_counter()
        hc = vasos_rm.aplicar(self.img, self.info, s)
        todas = np.zeros(hc.shape, bool)
        for o in self.lesoes:
            if all(a.start < b.stop and b.start < a.stop for a, b in zip(o.caixa, s)):
                todas |= _na_caixa(o, s)
        volume = float(np.prod(hc.shape) * np.prod(self.sp))
        passo = float(np.clip((volume / VOXELS_MAX) ** (1 / 3), PASSO_FINO, PASSO_FINO_MAX))
        v = va = None
        if not self.recusa:
            try:
                m = vasos_rm.medir(hc, self.sp, todas, self.encefalo[s], passo, self.sangue)
                g, h, ruido = m["g"], m["h"], m["info"]["ruido"]
                v = vasos_rm.tracar(m)
                del m
                va = vasos_rm.campo(v)
                self._anotar(v["conferir"], g, s)
            except Exception as erro:
                # GUARDA: os vasos são um acréscimo; se falham, a lesão continua e sai sem eles.
                self.falhas.append("vasos:" + type(erro).__name__)
                v = va = None
        if va is None:
            g = vasos_rm.Grade(hc.shape, self.sp, passo)
            h = g.imagem(hc)
            sd = g.sinal(todas, 4.0)
            ruido = vasos_rm.ruido_de(h, (sd > 2.5) & (h > 550) & (h < 1300), g.passo)
        t1 = time.perf_counter()
        resto = todas.copy()
        for k in quais:
            resto &= ~_na_caixa(self.lesoes[k], s)
        juntas = g.sinal(resto, FAIXA)
        prontas, fila = [], [self.lesoes[k] for k in quais]
        passa = None if v is None else vasos_rm.passagens(v)
        while fila:
            o, t = fila.pop(0), time.perf_counter()
            try:
                b = self._borda(o, s, g, h, va, passa, todas, ruido)
                partes = self._partir(o, s, g, b)
                if partes:
                    # GUARDA: a rede juntou duas lesões. Cada uma volta a ser medida com a outra como vizinha; guardar só a maior
                    # peça faria a outra sumir.
                    fila = partes + fila
                    continue
                if b["soltas"]:
                    b = dict(b, sd=b["rede"], situacao="mantida", motivo="partiu", incerta=1.0, onde=np.zeros((0, 3), np.float32))
                juntas = np.minimum(juntas, b["sd"])
                prontas.append((o, self._cortar(o, s, g, b), time.perf_counter() - t))
            except Exception as erro:
                self.falhas.append((o, "lesao", type(erro).__name__))
                juntas = np.minimum(juntas, g.sinal(_na_caixa(o, s), FAIXA))
        if v is not None:
            try:

                va = vasos_rm.campo(v, sd_lesoes=juntas)
            except Exception as erro:
                self.falhas.append("vasos:" + type(erro).__name__)
                v = None
        parte = (t1 - t0) / max(len(prontas), 1)
        for o, (corte, sd), dt in prontas:
            o.recorte = self._recorte(corte, g, s, h, sd, va if v is not None else None, juntas)
            if v is not None:
                try:
                    todo = np.full(g.forma, FAIXA, np.float32)
                    todo[corte] = sd
                    o.dados["vaso"] = self._perto(v, todo, g, s)
                    o.dados["forma_de_vaso"] |= _continua_vaso(v, todo, h, g)
                except Exception as erro:
                    self.falhas.append((o, "perto", type(erro).__name__))
            o.dados.update(tempo_s=round(parte + dt, 1), com_vasos=v is not None)

    def _anotar(self, pontos, g, s):
        """Guarda os pontos a conferir em mm da série. O mesmo ponto visto por dois cubos entra uma vez."""
        for x in pontos:
            mm = np.array(x["centro_mm"]) + [c.start * q for c, q in zip(s, self.sp)]
            if all(np.linalg.norm(mm - y["centro_mm"]) > max(3.0, .5 * y["diametro_mm"]) for y in self.conferir):
                self.conferir.append(dict(centro_mm=[round(float(v), 2) for v in mm], diametro_mm=x["diametro_mm"],
                                          centro_indice=[round(float(v), 1) for v in mm / self.sp]))

    def _partir(self, o, s, g, b):
        """Divide a máscara da rede entre as peças que se soltaram. Devolve as lesões que saem dela, ou nada."""
        vezes = o.dados.get("partida_vezes", 0)
        if not b["soltas"] or vezes >= VEZES_PARTIR:
            return []
        so = _na_caixa(o, s)
        q = np.argwhere(so)
        i = tuple(np.clip(np.round(g.indice(q * self.sp)).astype(int), 0, np.array(g.forma) - 1).T)

        fica = (b["sd"] < 0) & ~np.logical_or.reduce([ndi.binary_dilation(x, iterations=2) for x in b["soltas"]])
        longe = np.stack([ndi.distance_transform_edt(~x)[i] if x.any() else np.full(len(q), np.inf) for x in [fica] + b["soltas"]])
        dono = longe.argmin(0)
        partes = []
        for n in range(len(longe)):
            p = q[dono == n]
            if not len(p):
                continue
            lo, hi = p.min(0), p.max(0) + 1
            m = np.zeros(hi - lo, bool)
            m[tuple((p - lo).T)] = True
            partes.append(_Lesao(tuple(slice(int(x) + c.start, int(y) + c.start) for x, y, c in zip(lo, hi, s)), m))
        if len(partes) < 2:
            return []
        for n, x in enumerate(partes):
            x.posicao(self.sp)
            x.dados.update(numero=o.dados["numero"], partida_vezes=vezes + 1)
            x.cubo = tuple(slice(max(a.start, c.start), min(a.stop, c.stop)) for a, c in
                           zip(vasos_rm.em_volta(x.caixa, self.sp, self.forma), o.cubo))
        # GUARDA: a lista é de quem chamou; as lesões novas entram no fim para não trocar o índice das outras.
        o.caixa, o.mascara, o.cubo, o.dados = partes[0].caixa, partes[0].mascara, partes[0].cubo, partes[0].dados
        self.lesoes += partes[1:]
        return [o] + partes[1:]

    def _borda(self, o, s, g, h, va, passa, todas, ruido):
        so = _na_caixa(o, s)
        inicio = g.sinal(so, FAIXA)
        if not (inicio < 0).any():
            # GUARDA: a marca de um voxel some ao passar para a grade fina; ela volta como uma bola no lugar dela.
            meio = g.indice(np.argwhere(so).mean(0) * self.sp)
            x = np.indices(g.forma, np.float32)
            inicio = np.minimum(inicio, np.sqrt(sum(((x[e] - meio[e]) * g.sp[e]) ** 2 for e in range(3))) - .7)
        outras = g.sinal(todas & ~so, FAIXA) if (todas & ~so).any() else None
        dentro = passa is not None and bool(((passa < 0) & (inicio < 0)).any())
        b = refinar(h, inicio, g.sp, va, outras, ruido, **(dict(passagem=passa) if dentro else {}))
        if dentro and b["situacao"] == "mantida":

            dentro, b = False, refinar(h, inicio, g.sp, va, outras, ruido)
        o.dados.update(partida_muda=None, vaso_separado=dentro)
        ml = _volume(b["sd"], g.sp) / 1000
        if b["situacao"] == "refinada" and ml < PARTIDA_MAX_ML:
            # GUARDA: em lesão com cauda ou anel fraco a borda pode parar em dois lugares, e nenhuma medida da superfície
            # mostra isso. Só outra partida mostra.
            c = refinar(h, inicio + min(PARTIDA_MM, .6 * -float(inicio.min())), g.sp, va, outras, ruido,
                        **(dict(passagem=passa) if dentro else {}))
            o.dados["partida_muda"] = round(abs(_volume(c["sd"], g.sp) / 1000 / ml - 1), 3)
        return b

    def _cortar(self, o, s, g, b):
        """Leva o resultado para o cubo da lesão e guarda as medidas."""
        lo = [int(max(0, math.floor((c.start - a.start) * q / p))) for c, a, q, p in zip(o.cubo, s, self.sp, g.sp)]
        hi = [int(min(n, math.ceil((c.stop - a.start) * q / p))) for c, a, q, p, n in zip(o.cubo, s, self.sp, g.sp, g.forma)]
        corte = tuple(slice(a, c) for a, c in zip(lo, hi))
        sd = b["sd"][corte].copy()
        o.campo_rede = _em_8_bits(b["rede"][corte])
        m = medidas(sd, g.sp)
        z = (m.pop("corte_mm") + (lo[0] + .5) * g.sp[0]) / self.sp[0] - .5 + s[0].start
        m["corte"] = int(np.clip(round(z), 0, self.forma[0] - 1))
        o.dados.update(m, situacao=b["situacao"], motivo=b["motivo"], incerta=b["incerta"], por_que=b["por_que"],
                       medido=b["medido"], forma_de_vaso=_forma_de_vaso(sd, g.sp))

        o.dados["onde"] = (b["onde"] + g.mm((0, 0, 0)) + [x.start * q for x, q in zip(s, self.sp)]).astype(np.float32)
        return corte, sd

    def _recorte(self, corte, g, s, h, sd, va, juntas):
        """O que a tela precisa: imagem em 8 bits e distâncias com sinal, com passo e canto em mm da série."""
        claro = h[corte]
        dentro = sd < 0
        alto = float(np.clip(max(self.sangue, np.percentile(claro[dentro], 95) if dentro.any() else 0), 1500, 3500))
        baixo = 300.0
        outras = np.where(juntas[corte] < sd - 1e-3, juntas[corte], 9.0)
        canto = g.mm([x.start for x in corte]) + [x.start * q for x, q in zip(s, self.sp)]
        return dict(imagem=(np.clip((claro - baixo) / (alto - baixo), 0, 1) * 255).round().astype(np.uint8), janela=[baixo, alto],
                    lesao=_em_8_bits(sd), vaso=None if va is None else _em_8_bits(va[corte]),
                    outras=_em_8_bits(outras) if (outras < 2).any() else None, quantum_mm=QUANTUM_MM,
                    passo_mm=[float(x) for x in g.sp], canto_mm=[float(x) for x in canto])

    def _perto(self, v, todo, g, s):
        p = vasos_rm.perto(v, todo)
        # GUARDA: a distância da borda vem presa em FAIXA. Quando o vaso mais próximo está perto disso, ele pode não ser
        # o mais próximo de verdade, e a distância inteira é refeita.
        if p is None or p["distancia_mm"] > FAIXA - vasos_rm.RAIO_MAX - .5:
            p = vasos_rm.perto(v, np.maximum(np.clip(radai_vasos.assinada(todo < 0, g.sp), 0, None), todo))
        if p is not None:
            mm = np.array(p["ponto_mm"]) + [x.start * q for x, q in zip(s, self.sp)]
            p["ponto_mm"] = [round(float(x), 2) for x in mm]
        return p


def _da_rede(o, sp):
    """Medidas e estado da lesão que ficou com a máscara da rede porque não houve cálculo."""
    m = np.pad(o.mascara, 1)
    d = medidas(radai_vasos.assinada(m, sp), sp)
    d["corte"] = int(round(d.pop("corte_mm") / sp[0])) - 1 + o.caixa[0].start
    d["volume_ml"] = round(float(o.mascara.sum() * np.prod(sp)) / 1000, 4)
    return dict(d, situacao="mantida", incerta=1.0, por_que={}, medido={}, forma_de_vaso=False, onde=np.zeros((0, 3), np.float32))


def _desenhar_lesao(o, sp, mascara):
    """Anéis da lesão, o campo dela em cada corte e a máscara: da borda nova, da rede ou dos voxels, nesta ordem."""
    r, tentar = o.recorte, []
    if r is not None:
        c = radai_vasos.caixa(np.minimum(r["lesao"], o.campo_rede) < 0, r["passo_mm"], 1.5)
        canto = np.array(r["canto_mm"]) + [x.start * p for x, p in zip(c, r["passo_mm"])]
        fim = canto + [(x.stop - x.start - 1) * p for x, p in zip(c, r["passo_mm"])]
        janela = tuple(slice(int(max(q.start, math.floor(a / s))), int(min(q.stop, math.ceil(b / s) + 1)))
                       for a, b, s, q in zip(canto, fim, sp, o.cubo))
        tentar = [_Campo(a[c], r["passo_mm"], canto, sp, janela, QUANTUM_MM) for a in (r["lesao"], o.campo_rede)]
    folga = tuple(slice(max(0, x.start - 1), min(n, x.stop + 1)) for x, n in zip(o.caixa, mascara.shape))
    voxels = np.where(_na_caixa(o, folga), -.5, .5).astype(np.float32)
    tentar.append(_Campo(voxels, sp, [x.start * s for x, s in zip(folga, sp)], sp, folga))
    for campo in tentar:
        aneis, campos, tem = [], {}, False
        for z in range(campo.janela[0].start, campo.janela[0].stop):
            f = campo.corte(z)
            if f is None:
                continue
            canto = campo.janela[1].start, campo.janela[2].start
            quadro = mascara[(z,) + campo.janela[1:]]
            sub = [_sub(s) for s in sp[1:]]
            no = tuple(slice(n // 2, None, n) for n in sub)
            # GUARDA: duas lesões não dividem pixel; a que já saiu fica com ele.
            f[no] = np.where(quadro, np.maximum(f[no], FOLGA_CENTRO_MM), f[no])
            a, m = _aneis(f, sp[1:], canto)
            if a:
                aneis += [(z, xy, area) for xy, area in a]
                campos[z] = canto + (np.where(ndi.binary_fill_holes(f < 0), np.minimum(f, -1e-3), f), m)
                tem |= bool(m.any())
        if tem:
            break
    for z, (y, x, _, m) in campos.items():
        mascara[z, y:y + m.shape[0], x:x + m.shape[1]] |= m
    return aneis, campos


def _desenhar_vasos(lesoes, sp, forma, campos):
    """Vasos de todos os cubos, corte a corte. Onde dois cubos se cruzam vale o que tem o ponto mais no fundo dele."""
    lista, mascara = [], np.zeros(forma, bool)
    itens = [(o.cubo, _Campo(o.recorte["vaso"], o.recorte["passo_mm"], o.recorte["canto_mm"], sp, o.cubo, QUANTUM_MM))
             for o in lesoes if o.recorte is not None and o.recorte["vaso"] is not None]
    sub = [_sub(s) for s in sp[1:]]
    fundura = lambda c, s: (lambda t: np.minimum(t - t[0], t[-1] - t))(_nos(c.start, c.stop, s))
    for z in range(forma[0]):
        aqui = [(c, campo) for c, campo in itens if c[0].start <= z < c[0].stop]
        if not aqui:
            continue
        lo = [min(c[e].start for c, _ in aqui) for e in (1, 2)]
        hi = [max(c[e].stop for c, _ in aqui) for e in (1, 2)]
        f = np.full([(b - a) * n + 1 for a, b, n in zip(lo, hi, sub)], FAIXA, np.float32)
        dono = np.full(f.shape, -1.0, np.float32)
        for c, campo in aqui:
            # GUARDA: o vaso fino que corre no plano, entre dois centros de corte, sumiria dos dois; vale a metade central
            # da espessura do corte.
            v = campo.corte(z, sp[0] / 4)
            j = tuple(slice((x.start - a) * n, (x.stop - a) * n + 1) for x, a, n in zip(c[1:], lo, sub))
            fundo = min((z - c[0].start + .5) * sp[0], (c[0].stop - z - .5) * sp[0])
            fundo = np.minimum(np.minimum(fundura(c[1], sp[1])[:, None], fundura(c[2], sp[2])[None]), fundo).astype(np.float32)
            vale = fundo > dono[j]
            f[j] = np.where(vale, FAIXA if v is None else v, f[j])
            dono[j] = np.maximum(dono[j], fundo)
        if f.min() >= 0:
            continue
        lesao = np.full(f.shape, FAIXA, np.float32)
        for y, x, q, m in campos.get(z, ()):
            j, k = [], []
            for a, n, t, b in zip((y, x), q.shape, sub, lo):
                i = (a - b) * t
                j.append(slice(max(0, i), max(0, i + n)))
                k.append(slice(max(0, -i), max(0, -i) + 1))
            alvo = lesao[tuple(j)]
            pega = q[k[0].start:k[0].start + alvo.shape[0], k[1].start:k[1].start + alvo.shape[1]]
            alvo[:pega.shape[0], :pega.shape[1]] = np.minimum(alvo[:pega.shape[0], :pega.shape[1]], pega)
        f = _fechar_vaos(f, lesao, float(sp[1] / sub[0] * sp[2] / sub[1]))
        # GUARDA: a lesão manda. O vaso termina nela, e nenhum centro de pixel é dos dois.
        f = np.maximum(f, -lesao)
        aneis, m = _aneis(f, sp[1:], lo, furos=True, curva_mm=3 * CURVA_MM)
        lista += [(z, xy, area) for xy, area in _ligar_furos(aneis)]
        mascara[z, lo[0]:hi[0], lo[1]:hi[1]] = m
    return lista, mascara


def _fechar_vaos(f, lesao, no_mm2):
    """Fecha o vão pequeno entre vasos que se tocam, desde que não haja lesão nele."""
    lab, n = ndi.label(f >= 0)
    if n < 2:
        return f
    k = np.arange(1, n + 1)
    beira = np.zeros(n + 1, bool)
    beira[np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])] = True
    some = np.r_[False, (ndi.sum(np.ones_like(f), lab, k) * no_mm2 < FURO_MIN_MM2) & (ndi.minimum(lesao, lab, k) > .1)] & ~beira
    return np.where(some[lab], -1e-3, f)


def refinar_na_serie(img, sp, rede, encefalo, *, orientacao=None, cancelar=None, avisar=None):
    """Borda fina de cada metástase da série e os vasos em volta dela, prontos para gravar e para a tela.

    `img` [z, y, x] com `sp` em mm na mesma ordem; `rede` é a máscara da rede, ou as lesões já separadas por número;
    `encefalo` é a máscara do encéfalo. `orientacao` traz, em cada linha, a direção LPS de um eixo de `img`; ela só diz
    onde é cima e qual é o plano do corte. `cancelar()` verdadeiro para com `Cancelado`; `avisar(feitas, total)` a cada cubo.

    Devolve um dicionário:
      lesoes      uma por lesão, numeradas de cima para baixo pelo centro da máscara da rede: `numero`, `centro_mm`,
                  `volume_rede_ml`, `volume_ml`, `longo_mm`, `curto_mm` (no plano do corte, `plano`), `corte`,
                  `equivalente_mm`, `longo_3d_mm`, `situacao`, `motivo`, `incerta` (0 a 1), `por_que`, `onde`,
                  `partida_muda` (mudança relativa do volume com outra partida, ou None),
                  `vaso` (None, ou distancia_mm, calibre_mm, encosta, grosso, ponto_mm), `avisos` (ver AVISOS), `tempo_s`.
                  A marca da rede que juntava duas lesões sai como duas, cada uma com a sua parte dela em `volume_rede_ml`
      recortes    na mesma ordem, None quando não houve cálculo: `imagem` de 8 bits com `janela` em milésimos da substância
                  branca, `lesao`, `vaso` e `outras` em inteiros de `quantum_mm`, `passo_mm` e `canto_mm` (centro do
                  primeiro voxel) em mm nos eixos da série
      estruturas  METASTASE e VASOS: `aneis` no formato de `empacotar`, sempre de área positiva (o furo já vem ligado por
                  fenda), e `mascara` da série com os centros de pixel que a soma deles contém. None quando não há nada
      vasos       "feitos", "parciais" ou "sem_vasos", com `motivo_vasos`; "nenhum_visto" quer dizer que o cálculo rodou e
                  não achou vaso em cubo nenhum. `falhas` lista etapa e tipo do erro
      conferir    pontos redondos, claros como vaso, que a rede não marcou: `centro_mm`, `centro_indice` e `diametro_mm`. Podem
                  ser lesão ou curva de vaso; não entram em estrutura nenhuma
    """
    t0 = time.perf_counter()

    def parar():
        if cancelar is not None and cancelar():
            raise Cancelado("cancelado")

    serie = _Serie(img, sp, rede, encefalo, orientacao)
    sp, lesoes = serie.sp, serie.lesoes
    if lesoes:
        parar()
        serie.medir_escala()
    if serie.info is not None:
        # GUARDA: a lista cresce quando uma marca da rede é dividida; o total do aviso é o do começo.
        feitas, total = 0, len(lesoes)
        for s, quais in serie.grupos():
            parar()
            try:
                serie.calcular(s, quais)
            except Exception as erro:
                serie.falhas.append("cubo:" + type(erro).__name__)
            feitas += len(quais)
            if avisar is not None:
                avisar(feitas, total)
    parar()
    return _entregar(serie, t0)


def _entregar(serie, t0):
    sp = serie.sp
    serie.lesoes = lesoes = _numerar(serie.lesoes, serie.sp, serie.orientacao)
    mascara, aneis, campos = np.zeros(serie.forma, bool), [], {}
    sem_calculo = {"": "erro"}.get(serie.recusa, serie.recusa)
    for o in lesoes:
        if o.recorte is None:
            o.dados.update(_da_rede(o, sp), motivo=sem_calculo if serie.info is None else "erro")
        a, c = _desenhar_lesao(o, sp, mascara)
        aneis += a
        for z, quadro in c.items():
            campos.setdefault(z, []).append(quadro)
        d = o.dados
        com = bool(d.pop("com_vasos", False))
        visto = o.recorte is not None and o.recorte["vaso"] is not None and bool((o.recorte["vaso"] < 0).any())
        d.setdefault("vaso", None)
        d.setdefault("tempo_s", 0.0)
        d.update(volume_rede_ml=round(float(o.mascara.sum() * np.prod(sp)) / 1000, 4), plano=serie.plano)
        d["avisos"] = [nome for nome, vale in (
            ("borda_mantida", d["situacao"] == "mantida"), ("erro", d["motivo"] == "erro"),
            ("borda_incerta", d["situacao"] == "refinada" and d["incerta"] >= INCERTA_AVISO),
            ("depende_da_partida", (d.setdefault("partida_muda", None) or 0) > PARTIDA_MUDA),
            ("separada_de_outra", d.pop("partida_vezes", 0) > 0), ("vaso_separado", d.pop("vaso_separado", False)),
            ("encosta_em_estrutura_que_realca", bool(d["vaso"] and d["vaso"]["encosta"])),
            ("forma_de_vaso", d.pop("forma_de_vaso")),
            ("volume_pouco_confiavel", d["equivalente_mm"] < VOLUME_CONFIA_MM), ("sem_vasos", not com),
            ("nenhum_vaso_visto", com and not visto),
            ("corte_grosso", float(sp.max()) > CORTE_AVISO_MM)) if vale]
    com = [o.recorte is not None and o.recorte["vaso"] is not None for o in lesoes]
    tubos, onde = [], None
    if any(com):
        tubos, onde = _desenhar_vasos(lesoes, sp, serie.forma, campos)
    motivo = serie.recusa or ("erro" if not all(com) else "nenhum_visto" if lesoes and not tubos else "")
    falhas = [x if isinstance(x, str) else "%s_%d:%s" % (x[1], x[0].dados["numero"], x[2]) for x in serie.falhas]
    return dict(versao=1, lesoes=[o.dados for o in lesoes], recortes=[o.recorte for o in lesoes],
                estruturas={METASTASE: dict(aneis=empacotar(aneis), mascara=mascara) if aneis else None,
                            VASOS: dict(aneis=empacotar(tubos), mascara=onde) if tubos else None},
                vasos="sem_vasos" if not tubos else "feitos" if all(com) else "parciais", motivo_vasos=motivo,
                falhas=falhas, conferir=serie.conferir, sp_mm=[float(x) for x in sp], tempo_s=round(time.perf_counter() - t0, 1))
