"""Refinamento dos vasos: parte do que as redes entregaram, liga os fragmentos, estabiliza o calibre e corta o vazamento.

Nenhum peso treinado aqui. O vaso é tratado como um tubo contínuo com linha central: os pedaços da mesma artéria ou veia
são ligados pelo caminho mais provável entre as pontas, e a seção é alisada no espaço retificado ao longo dessa linha.
Assim a forma do vaso (uma veia achatada continua achatada) se mantém e só somem os degraus, as falhas e as sobras.

Convenção dos volumes: [z, y, x] com z crescendo para a cabeça. Toda distância em mm. Saída: rascunho para revisão médica.
"""
import time

import numpy as np
from scipy import ndimage as ndi
from scipy.signal import fftconvolve
from scipy.spatial import cKDTree
from skimage.graph import MCP_Geometric

VIZ = np.ones((3, 3, 3), bool)
PASSO = 1.0
PASSO_SECAO = 0.75
PROB_ALTA, PROB_BAIXA = 0.5, 0.2
ILHA_MIN_ML = 0.05
PONTE_MAX_MM = 80.0
VOLTA_MAX = 1.6
CUSTO_MEDIO_MAX = 0.80
JANELA_CALIBRE_MM = 25.0
JANELA_LONGA_MM = 45.0
BEIRA_MM = 7.0
ALISA_AREA_MM, ALISA_FORMA_MM = 5.0, 4.0
FOLGA_MM = 0.75
SALTO_DE_AREA = (0.60, 1.55)
RAIO_MAX_MM = 18.0
RAMO_MIN_MM = 18.0
# GUARDA: vaso normal também oscila (percentil 75 de 9% do diâmetro em contorno de referência);
# limite menor que este mexe em vaso bom.
OSCILA_MAX = 10.0
SOLTO_MM = 3.0
VOLUME_ACEITO = (0.60, 1.80)
APERTO = 0.60
APERTO_MIN_MM = 5.0
VALE_MM = 60.0
ENCOSTA_MM = 2.5
BUSCA_MM = 7.0
PESO_DO_RESTO = 0.8
PRAZO_DA_SERIE_S = 150.0

# Cada vaso e o vaso de onde ele nasce. GUARDA: a origem vem antes, porque o ramo usa a origem já refinada.
VASOS_DA_SERIE = (
    ("brachiocephalic_trunk", "aorta"),
    ("common_carotid_artery_right", "brachiocephalic_trunk"), ("common_carotid_artery_left", "aorta"),
    ("subclavian_artery_right", "brachiocephalic_trunk"), ("subclavian_artery_left", "aorta"),
    ("internal_carotid_artery_right", "common_carotid_artery_right"), ("internal_carotid_artery_left", "common_carotid_artery_left"),
    ("brachiocephalic_vein_right", "superior_vena_cava"), ("brachiocephalic_vein_left", "superior_vena_cava"),
    ("internal_jugular_vein_right", "brachiocephalic_vein_right"), ("internal_jugular_vein_left", "brachiocephalic_vein_left"),
    ("iliac_artery_right", "aorta"), ("iliac_artery_left", "aorta"),
    ("iliac_vena_right", "inferior_vena_cava"), ("iliac_vena_left", "inferior_vena_cava"),
)

BARREIRAS = ("aorta", "superior_vena_cava", "inferior_vena_cava", "portal_vein_and_splenic_vein", "pulmonary_vein", "heart",
             "trachea", "esophagus", "lung_left", "lung_right", "urinary_bladder", "hip_left", "hip_right", "sacrum",
             "femur_left", "femur_right", "mandible", "thyroid_gland", "spinal_cord")

CEDEM = ("iliopsoas_left", "iliopsoas_right")

COMPANHEIRA = {"iliac_artery_right": "iliac_vena_right", "iliac_artery_left": "iliac_vena_left"}
DA_PELVE = CEDEM + ("aorta", "inferior_vena_cava", "hip_left", "hip_right", "sacrum", "femur_left", "femur_right", "urinary_bladder")
DO_TORAX = ("aorta", "superior_vena_cava", "trachea", "esophagus", "thyroid_gland", "mandible", "spinal_cord", "lung_left", "lung_right")


def consulta(vaso):
    """O que o refinamento deste vaso lê na série, mesmo quando ninguém pediu a entrega; vazio para quem não é refinado."""
    if vaso not in dict(VASOS_DA_SERIE):
        return ()
    da_pelve = vaso.startswith("iliac_")

    vizinhos = tuple(v for v, _o in VASOS_DA_SERIE if v != vaso and v.startswith("iliac_") == da_pelve)
    return vizinhos + (DA_PELVE if da_pelve else DO_TORAX)


def caixa(m, sp, folga_mm):
    """Recorte que contém a máscara com folga; None se ela está vazia."""
    if not m.any():
        return None
    out = []
    for e in range(3):
        k = np.flatnonzero(m.any(tuple(i for i in range(3) if i != e)))
        f = int(np.ceil(folga_mm / sp[e]))
        out.append(slice(max(0, k[0] - f), min(m.shape[e], k[-1] + f + 1)))
    return tuple(out)


def distancia(m, sp):
    if not m.any():
        return np.full(m.shape, 1e3, np.float32)
    return ndi.distance_transform_edt(~m, sampling=sp).astype(np.float32)


def assinada(m, sp):
    """Distância à parede: negativa dentro, positiva fora, com o zero entre os voxels."""
    if not m.any():
        return np.full(m.shape, 1e3, np.float32)
    # GUARDA: desconta-se meio voxel do lado menor. A média dos três lados passa do pixel em corte grosso, troca o sinal
    # do primeiro voxel e o vaso inteiro sai mais fino.
    return (ndi.distance_transform_edt(~m, sampling=sp) - ndi.distance_transform_edt(m, sampling=sp)
            - np.where(m, -1, 1) * 0.5 * float(min(sp))).astype(np.float32)


def comprimento(mm):
    return np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(mm, axis=0), axis=1))]


def reamostrar(mm, passo=PASSO):
    s = comprimento(mm)
    if s[-1] < passo:
        return mm[[0, -1]] if len(mm) > 1 else mm
    q = np.linspace(0, s[-1], int(round(s[-1] / passo)) + 1)
    return np.stack([np.interp(q, s, mm[:, k]) for k in range(3)], 1)


def alisar(mm, sigma_mm):
    """Alisa a linha sem encolher as pontas."""
    mm = reamostrar(mm)
    n = min(int(4 * sigma_mm / PASSO), len(mm) - 1)
    if n < 1:
        return mm
    q = np.vstack([2 * mm[0] - mm[n:0:-1], mm, 2 * mm[-1] - mm[-2:-n - 2:-1]])
    return reamostrar(ndi.gaussian_filter1d(q, sigma_mm / PASSO, axis=0)[n:len(q) - n])


def histerese(prob, rotulo=None, alta=PROB_ALTA, baixa=PROB_BAIXA):
    """Voxel de probabilidade média entra quando está ligado a um de probabilidade alta."""
    semente = prob >= alta if rotulo is None else (prob >= alta) | rotulo
    lab, n = ndi.label((prob >= baixa) | semente, VIZ)
    if not n:
        return semente
    tem = np.zeros(n + 1, bool)
    tem[np.unique(lab[semente])] = True
    tem[0] = False
    return tem[lab]


def campo(hu, prob, m, proibido, sp):
    """Custo por mm de caminho: baixo onde a rede quase viu o vaso ou onde a TC tem a densidade dele, alto no resto."""
    h = ndi.gaussian_filter(np.clip(hu, -200, 400).astype(np.float32), [1.0 / x for x in sp])
    dentro = h[ndi.binary_erosion(m)] if m.sum() > 200 else h[m]
    med = float(np.median(dentro)) if dentro.size else 45.0
    larg = max(18.0, 2.5 * float(np.median(np.abs(dentro - med)))) if dentro.size else 25.0
    parecido = np.exp(-((h - med) / larg) ** 2)
    ev = 0.55 * parecido
    if prob is not None:
        ev = np.maximum(ev, np.sqrt(np.clip(prob, 0, 1)))
    c = 1.0 - 0.95 * ev
    c[h < -30] += 1.5
    c[h > med + 160] += 2.0
    c = np.where(proibido, -1.0, c)  # GUARDA: negativo é parede para o MCP; custo alto ainda deixaria atravessar
    c[m] = 0.02
    par = np.where(proibido, 0, parecido if prob is None else np.maximum(parecido, prob)).astype(np.float32)
    return c.astype(np.float64), par, med, larg


def ligar(m, custo, sp, raiz=None, max_mm=PONTE_MAX_MM):
    """Junta os pedaços do vaso, um de cada vez, pelo caminho mais barato. Devolve o tronco ligado, as pontes e as sobras."""
    vox = float(np.prod(sp)) / 1000.0
    lab, n = ndi.label(m, VIZ)
    if not n:
        return m, [], []
    vol = np.bincount(lab.ravel(), minlength=n + 1) * vox
    vol[0] = 0
    if raiz is not None and raiz.any():
        perto = np.bincount(lab[ndi.binary_dilation(raiz, VIZ, 2)].ravel(), minlength=n + 1).astype(float)
        perto[0] = 0
        base = int(np.argmax(np.where(perto > 0, vol, 0))) if perto.any() else 0
    else:
        base = 0
    pontes, sobras = [], []
    tronco = (lab == base) if base else np.zeros_like(m)
    if raiz is not None and raiz.any():
        tronco = tronco | raiz
    elif not base:
        base = int(np.argmax(vol))
        tronco = lab == base
    falta = [i for i in np.argsort(-vol) if i and i != base and vol[i] >= ILHA_MIN_ML]
    while falta:
        alvo = np.isin(lab, falta)
        c = np.where(tronco, 0.02, custo)
        # GUARDA: a busca para no primeiro pedaço que alcança; como o custo só cresce, ele é o mais barato
        mcp = MCP_Geometric(c, sampling=tuple(sp))
        ac, _ = mcp.find_costs(np.argwhere(tronco & ~ndi.binary_erosion(tronco)),
                               np.argwhere(alvo & ~ndi.binary_erosion(alvo)), find_all_ends=False)
        v = np.where(alvo, ac, np.inf)
        k = np.unravel_index(int(np.argmin(v)), v.shape)
        if not np.isfinite(v[k]):
            sobras += falta
            break
        i = int(lab[k])
        cam = np.array(mcp.traceback(k))
        fora = ~(tronco | (lab == i))[tuple(cam.T)]
        falta.remove(i)
        if not fora.any():
            tronco |= lab == i
            continue
        g = cam[fora]
        mm = cam * np.array(sp)
        a, b = np.flatnonzero(fora)[[0, -1]]
        trecho = mm[max(0, a - 1):b + 2]
        vao = comprimento(trecho)[-1]
        reta = max(float(np.linalg.norm(trecho[-1] - trecho[0])), 1e-3)
        medio = float(custo[tuple(g.T)].mean())
        # GUARDA: ponte longa, sinuosa ou por tecido que não parece vaso é atalho inventado; o pedaço fica de fora
        if vao > max_mm or (vao > 8 and vao / reta > VOLTA_MAX) or (vao > 6 and medio > CUSTO_MEDIO_MAX):
            sobras.append(i)
            continue
        pontes.append(dict(mm=round(vao, 1), reta=round(reta, 1), custo=round(medio, 2), pontos=trecho))
        tronco |= lab == i
        tronco[tuple(g.T)] = True
    if raiz is not None and raiz.any():
        tronco &= ~raiz | m
    return tronco, pontes, [(int(i), round(float(vol[i]), 2)) for i in sobras]


def ramos(m, sp, raiz=None, ramo_min=RAMO_MIN_MM, max_ramos=6):
    """Linhas centrais do tronco e dos ramos, da raiz para as pontas. A primeira é a mais longa."""
    d = ndi.distance_transform_edt(m, sampling=sp)
    if not m.any():
        return []
    # GUARDA: o custo cai com a distância à parede, então a linha corre pelo meio; dentro do vaso ela nunca sai da máscara
    c = np.where(m, 0.05 + (1.0 / np.maximum(d, 0.4)) ** 2, -1.0)
    if raiz is not None and raiz.any():
        dr = distancia(raiz, sp)
        k = np.argwhere(m & (dr <= dr[m].min() + 1.5 * max(sp)))
        k = k[np.argmax(d[tuple(k.T)])]
    else:
        k = np.argwhere(m)[0]
        g = MCP_Geometric(np.where(m, 1.0, -1.0), sampling=tuple(sp)).find_costs([tuple(k)])[0]
        k = np.unravel_index(int(np.argmax(np.where(np.isfinite(g), g, -1))), m.shape)
    geo = MCP_Geometric(np.where(m, 1.0, -1.0), sampling=tuple(sp)).find_costs([tuple(int(x) for x in k)])[0]
    geo = np.where(np.isfinite(geo) & m, geo, -1.0)
    mcp = MCP_Geometric(c, sampling=tuple(sp))
    mcp.find_costs([tuple(int(x) for x in k)])
    livre = geo >= 0
    linhas, feito, ja = [], None, None
    for _ in range(max_ramos):
        g = np.where(livre, geo, -1.0)
        p = np.unravel_index(int(np.argmax(g)), g.shape)
        if g[p] < 0:
            break
        cam = np.array(mcp.traceback(p))
        if feito is None:
            novo = cam
        else:
            dentro = feito[tuple(cam.T)]
            j = int(np.flatnonzero(dentro)[-1]) if dentro.any() else 0
            novo = cam[j:]
        mm = novo * np.array(sp)
        if feito is None or comprimento(mm)[-1] >= ramo_min:
            linhas.append(mm)
        r = np.maximum(d[tuple(novo.T)], max(sp))
        arv = cKDTree(mm)
        q = np.argwhere(livre)
        dist, i = arv.query(q * np.array(sp), distance_upper_bound=float(r.max() * 2.5 + 4))
        ok = np.isfinite(dist)
        ok[ok] = dist[ok] <= 1.6 * r[i[ok]] + 3.0
        livre[tuple(q[ok].T)] = False
        if feito is None:
            feito = np.zeros_like(m)
        feito[tuple(novo.T)] = True
    return linhas


def referencial(mm):
    """Tangente e dois eixos perpendiculares que acompanham a linha sem girar em torno dela."""
    t = np.gradient(ndi.gaussian_filter1d(mm, 3.0 / PASSO, axis=0, mode="nearest"), axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-6)
    u = np.zeros_like(t)
    a = np.eye(3)[int(np.argmin(np.abs(t[0])))]
    u[0] = a - t[0] * (a @ t[0])
    u[0] /= np.linalg.norm(u[0])
    for i in range(1, len(t)):
        w = u[i - 1] - t[i] * (u[i - 1] @ t[i])
        u[i] = w / max(np.linalg.norm(w), 1e-6)
    return t, u, np.cross(t, u)


def secoes(vol, sp, mm, raio, fora=50.0):
    """Amostra o volume nos planos perpendiculares à linha."""
    t, u, v = referencial(mm)
    e = np.arange(-raio, raio + 1e-6, PASSO_SECAO)
    p = mm[:, None, None] + u[:, None, None] * e[None, :, None, None] + v[:, None, None] * e[None, None, :, None]
    s = ndi.map_coordinates(vol, (p.reshape(-1, 3) / np.array(sp)).T, order=1, mode="nearest")
    return s.reshape(len(mm), len(e), len(e)), e, (t, u, v)


def _do_centro(b, e):
    """Em cada seção, só a região que contém o centro, ou a mais próxima dele até 3 mm."""
    out = np.zeros_like(b)
    r = np.hypot(e[:, None], e[None])
    for i in range(len(b)):
        lab, n = ndi.label(b[i])
        if n:
            k = np.argmin(np.where(b[i], r, 1e3))
            if r.flat[k] <= 3.0:
                out[i] = lab == lab.flat[k]
    return out


def pela_imagem(mm, sd, par, sp, raio, voltas=12):
    """Nas falhas, leva a linha ao meio do que tem a densidade do vaso, com uma janela do tamanho dele."""
    s, e, _ = secoes(sd, sp, mm, raio)
    a = _do_centro(s < 0, e).sum((1, 2)) * PASSO_SECAO ** 2
    falha = a < 3.0
    if not falha.any() or falha.all():
        return mm
    x = np.arange(len(mm))
    r = np.sqrt(np.interp(x, x[~falha], a[~falha]) / np.pi)
    s0, falha0 = comprimento(mm), falha.astype(float)
    for _ in range(voltas):
        s1 = comprimento(mm) * s0[-1] / max(comprimento(mm)[-1], 1e-6)
        falha, r1 = np.interp(s1, s0, falha0) > 0.5, np.interp(s1, s0, r)
        w, e, (_, u, v) = secoes(par, sp, mm, raio)
        d2 = e[:, None] ** 2 + e[None] ** 2
        w = np.clip(w - 0.35, 0, 1) * np.exp(-d2[None] / (2 * (0.9 * r1[:, None, None]) ** 2))
        k = w.sum((1, 2)) + 0.15 * len(e)  # GUARDA: a parcela fixa segura a linha onde a imagem não diz nada
        du = np.where(falha, (w * e[None, :, None]).sum((1, 2)) / k, 0)
        dv = np.where(falha, (w * e[None, None, :]).sum((1, 2)) / k, 0)
        du, dv = (np.clip(ndi.gaussian_filter1d(q, 2.0 / PASSO, mode="nearest"), -1.5, 1.5) * falha for q in (du, dv))
        mm = alisar(mm + u * du[:, None] + v * dv[:, None], 1.5)
        if np.hypot(du, dv).max() < 0.15:
            break
    return mm


def espremidas(mm, sd, cede, sp, raio):
    """Seções em que o vaso afina entre dois trechos mais largos com um músculo encostado nele, e a área esperada."""
    s, e, _ = secoes(sd, sp, mm, raio)
    b = _do_centro(s < 0, e)
    area = b.sum((1, 2)) * PASSO_SECAO ** 2
    a = ndi.median_filter(area, 5, mode="nearest")

    n = 2 * int(VALE_MM / PASSO) + 1
    ref = ndi.grey_closing(ndi.median_filter(area, 9, mode="nearest"), n, mode="nearest")
    r = np.hypot(e[:, None], e[None])
    b[area <= 3.0] = (r[None] <= np.sqrt(ref / np.pi)[:, None, None])[area <= 3.0]
    k = int(np.ceil(ENCOSTA_MM / PASSO_SECAO))
    volta = np.hypot(*np.ogrid[-k:k + 1, -k:k + 1])[None] * PASSO_SECAO <= ENCOSTA_MM
    musculo = secoes(cede.astype(np.float32), sp, mm, raio)[0] > 0.5
    return (a < APERTO * ref) & (ndi.binary_dilation(b, volta) & musculo).any((1, 2)), ref


def _disco(raio, e):
    """Pesos do disco do tamanho do vaso e do anel logo fora dele, com borda macia."""
    r = np.hypot(e[:, None], e[None])
    d = np.clip((raio - r) / PASSO_SECAO + 0.5, 0, 1)
    a = np.clip((raio + 2.2 - r) / PASSO_SECAO + 0.5, 0, 1) * np.clip((r - raio - 0.4) / PASSO_SECAO + 0.5, 0, 1)
    return d / d.sum(), a / a.sum()


def pelo_disco(mm, sd, hu, outros, cede, med, larg, sp, raio):
    """No trecho espremido, procura em cada seção o disco do calibre do vaso que mais se destaca do que o cerca.

    O músculo tem a densidade do vaso, então o meio da massa cinza não serve de centro. O que separa os dois é a película
    de gordura em volta do vaso: o disco certo é cinza por dentro, mais escuro no anel e contém o que a rede já marcou.
    As seções são escolhidas juntas, para a linha não saltar de uma para a outra. Devolve a linha e quais seções refazer.
    """
    ruim, ref = espremidas(mm, sd, cede, sp, raio)
    if not ruim.any() or ruim.mean() > 0.8:
        return mm, np.zeros(len(mm), bool)
    ruim = ndi.binary_dilation(ndi.binary_closing(np.pad(ruim, 12), iterations=10)[12:-12] | ruim, iterations=2)
    r = np.sqrt(ref / np.pi)
    h, e, (_, u, v) = secoes(hu, sp, mm, raio)
    fora = secoes(outros.astype(np.float32), sp, mm, raio)[0]
    resto = _do_centro(secoes(sd, sp, mm, raio)[0] < 0, e).astype(np.float32)
    val = np.exp(-np.clip(np.abs(h - med) / max(larg, 1.0) - 0.5, 0, None) ** 2)
    val = np.where(h > med, np.maximum(val, 0.75), val)
    k = np.flatnonzero(np.abs(e) <= BUSCA_MM + 1e-6)
    g = e[k]
    c0, nota = int(np.argmin(np.abs(g))), np.zeros((len(mm), len(k), len(k)), np.float32)
    escuro = np.clip(h, med - 120, med)
    for i in np.flatnonzero(ndi.binary_dilation(ruim, iterations=4)):
        d, a = _disco(float(np.clip(r[i], 2.0, raio - 3.0)), e)
        dentro, anel, toma, dele = (fftconvolve(x, w, "same") for x, w in ((val[i], d), (escuro[i], a), (fora[i], d), (resto[i], d)))
        dele = dele / max(min(1.0, resto[i].sum() * d.max()), 1e-6)
        nota[i] = (dentro + 0.9 * np.clip((med - anel) / 60.0, -0.3, 1.0) - 1.6 * toma + PESO_DO_RESTO * dele)[np.ix_(k, k)]
    nota = ndi.gaussian_filter1d(nota, 2.0 / PASSO, axis=0, mode="nearest")
    nota -= (0.35 * (g[:, None] ** 2 + g[None] ** 2) / BUSCA_MM ** 2)[None]
    nota[~ruim] = -1e3
    nota[~ruim, c0, c0] = 0
    t = _trilha(nota)
    du, dv = (ndi.gaussian_filter1d(np.where(ruim, g[t[:, j]], 0.0), 2.0 / PASSO, mode="nearest") for j in (0, 1))
    novo = alisar(mm + u * du[:, None] + v * dv[:, None], 2.0)
    s0, s1 = comprimento(mm), comprimento(novo)
    return novo, np.interp(s1 * s0[-1] / max(s1[-1], 1e-6), s0, ruim.astype(float)) > 0.5


def _trilha(nota):
    """O centro de cada seção, por programação dinâmica: anda no máximo dois passos por mm de vaso e paga por andar."""
    passos = [(i, j) for i in range(-2, 3) for j in range(-2, 3)]
    soma, veio = nota[0].copy(), []
    for i in range(1, len(nota)):
        cand = np.stack([ndi.shift(soma, p, order=0, cval=-1e6) - 0.10 * (p[0] ** 2 + p[1] ** 2) for p in passos])
        q = np.argmax(cand, 0)
        veio.append(q)
        soma = np.take_along_axis(cand, q[None], 0)[0] + nota[i]
    p = np.unravel_index(int(np.argmax(soma)), soma.shape)
    trilha = [p]
    for q in veio[::-1]:
        d = passos[int(q[p])]
        p = (p[0] - d[0], p[1] - d[1])
        trilha.append(p)
    return np.array(trilha[::-1])


def centrar(mm, sd, sp, raio, passadas=2):
    """Leva a linha ao centro da seção; onde o vaso falha, ela segue o que os vizinhos indicam."""
    for _ in range(passadas):
        s, e, (_, u, v) = secoes(sd, sp, mm, raio)
        b = _do_centro(s < 0, e)
        a = b.sum((1, 2)).astype(float)
        ok = a > 0
        if ok.sum() < 3:
            return mm
        cu = (b * e[None, :, None]).sum((1, 2)) / np.maximum(a, 1)
        cv = (b * e[None, None, :]).sum((1, 2)) / np.maximum(a, 1)
        med = ndi.median_filter(np.interp(np.arange(len(a)), np.flatnonzero(ok), a[ok]), int(JANELA_CALIBRE_MM) | 1, mode="nearest")
        ok &= (a > SALTO_DE_AREA[0] * med) & (a < SALTO_DE_AREA[1] * med)
        if ok.sum() < 3:
            return mm
        x = np.arange(len(a))
        # GUARDA: na falha o deslocamento é zero, não o do vizinho; ali quem centra é a imagem
        cu, cv = (np.where(a > 0, np.interp(x, x[ok], q[ok]), 0) for q in (cu, cv))
        cu, cv = (ndi.gaussian_filter1d(q, 3.0 / PASSO, mode="nearest") for q in (cu, cv))
        mm = alisar(mm + u * cu[:, None] + v * cv[:, None], 2.0)
    return mm


def tendencia(area, ok, janela=JANELA_LONGA_MM):
    """Área esperada em cada seção: mediana das seções existentes numa janela longa, que atravessa a falha."""
    x, y = np.flatnonzero(ok), area[ok]
    h = janela / PASSO / 2
    m = np.array([np.median(y[np.abs(x - i) <= max(h, np.sort(np.abs(x - i))[min(len(x) - 1, 14)])]) for i in range(len(area))])
    return ndi.gaussian_filter1d(m, 4.0 / PASSO, mode="nearest")


def _nivel(s, alvo):
    """Quanto deslocar a parede de cada seção para ela ter a área pedida."""
    n = np.clip(np.round(alvo / PASSO_SECAO ** 2).astype(int), 1, s[0].size - 1)
    o = np.sort(s.reshape(len(s), -1), axis=1)
    return o[np.arange(len(s)), n]


def estabilizar(mm, sd, sp, raio, circulo=0.0, refazer=None):
    """Reconstrói a seção do vaso ao longo da linha: calibre alisado, falhas preenchidas, saliências cortadas."""
    s, e, base = secoes(sd, sp, mm, raio)
    b = _do_centro(s < 0, e)
    area = b.sum((1, 2)) * PASSO_SECAO ** 2
    x = np.arange(len(mm))
    ok = area > 3.0
    if ok.sum() < 4:
        return None
    med, perto = tendencia(area, ok), tendencia(area, ok, JANELA_CALIBRE_MM)
    # GUARDA: perto de uma confluência o vaso alarga de verdade; só é falha ou vazamento o que foge das duas janelas
    bom = ok & (area >= SALTO_DE_AREA[0] * np.minimum(med, perto)) & (area <= SALTO_DE_AREA[1] * np.maximum(med, perto))
    if refazer is not None and (bom & ~refazer).sum() >= 4:
        bom &= ~refazer
        med = np.where(refazer, 0, med)
    if bom.sum() < 4:
        bom = ok
    # GUARDA: a rede afina o vaso antes de perdê-lo; a beirada da falha não serve de medida para refazer o trecho
    beira = ndi.binary_dilation(~ok, iterations=int(BEIRA_MM / PASSO)) & ok
    if (bom & ~beira).sum() >= 4:
        bom &= ~beira
    alvo = np.interp(x, x[bom], area[bom])
    alvo = np.where(ok & ~beira, alvo, np.maximum(alvo, 0.85 * med))
    alvo = ndi.gaussian_filter1d(ndi.median_filter(alvo, 9, mode="nearest"), ALISA_AREA_MM / PASSO, mode="nearest")

    s = np.where((s < 0) & ~b, 0.5, s)
    s0 = s
    s = s - _nivel(s, alvo)[:, None, None]
    if not bom.all():
        i = np.interp(x, x[bom], np.arange(bom.sum()))
        a, f = np.floor(i).astype(int), i - np.floor(i)
        g = s[bom]
        s = g[a] * (1 - f)[:, None, None] + g[np.minimum(a + 1, len(g) - 1)] * f[:, None, None]
    if circulo > 0:
        r = np.hypot(e[:, None], e[None])[None] - np.sqrt(alvo / np.pi)[:, None, None]
        s = (1 - circulo) * s + circulo * r
    s = ndi.gaussian_filter(s, (ALISA_FORMA_MM / PASSO, 0.6, 0.6), mode="nearest")
    s = s - _nivel(s, alvo)[:, None, None]
    # GUARDA: onde a rede foi bem, a parede anda no máximo meio voxel; livre, só o trecho que falhou ou vazou
    folga = ndi.gaussian_filter1d(np.where(ndi.binary_dilation(~bom, iterations=3), 1.0, 0.0), 2.0 / PASSO, mode="nearest")
    folga = (FOLGA_MM + 20.0 * folga)[:, None, None]
    s = np.clip(s, s0 - folga, s0 + folga)
    return dict(mm=mm, s=s, e=e, base=base, area=area, alvo=alvo, bom=bom, raio=raio)


def pintar(r, forma, sp, folga_ponta=0.75):
    """Volta do espaço retificado para o volume. Devolve a distância à parede (negativa dentro)."""
    mm, e, (t, u, v) = r["mm"], r["e"], r["base"]
    sd = np.full(forma, 1e3, np.float32)
    sp = np.array(sp, float)
    alcance = min(r["raio"], 2.2 * float(np.sqrt(r["alvo"].max() / np.pi)) + 2.0)
    lo = np.maximum(np.floor((mm.min(0) - alcance) / sp).astype(int), 0)
    hi = np.minimum(np.ceil((mm.max(0) + alcance) / sp).astype(int) + 1, forma)
    if (hi <= lo).any():
        return sd
    g = np.stack(np.meshgrid(*(np.arange(a, b) for a, b in zip(lo, hi)), indexing="ij"), -1).reshape(-1, 3)
    d, i = cKDTree(mm).query(g * sp, distance_upper_bound=alcance)
    k = np.isfinite(d)
    g, i = g[k], i[k]
    w = g * sp - mm[i]
    ct = np.sum(w * t[i], 1)
    ponta = ((i == 0) & (ct < -folga_ponta)) | ((i == len(mm) - 1) & (ct > folga_ponta))
    q = np.stack([i + np.clip(ct, -1, 1) / PASSO, (np.sum(w * u[i], 1) - e[0]) / PASSO_SECAO,
                  (np.sum(w * v[i], 1) - e[0]) / PASSO_SECAO])
    val = ndi.map_coordinates(r["s"], q, order=1, mode="nearest")
    val[ponta] = 1e3
    sd[tuple(g.T)] = val
    return sd


def raio_tipico(sd, sp, linha):
    c = np.clip(np.round(linha / np.array(sp)).astype(int), 0, np.array(sd.shape) - 1)
    return max(0.0, float(np.percentile(-sd[tuple(c.T)], 75)))


def refinar(hu, m, sp, prob=None, proibido=None, raiz=None, max_mm=PONTE_MAX_MM, ramos_max=6, cede=None):
    """Um vaso por vez. `raiz` é a máscara do vaso de onde ele nasce; ela não entra no resultado.
    `cede` é o músculo que pode ter tomado voxels do vaso."""
    info = dict(pontes=[], sobras=[], ramos=0, comprimento_mm=0.0, refeito=np.zeros((0, 4)))
    m = np.asarray(m, bool)
    if not m.any():
        return m, info
    cx = caixa(m, sp, 20.0)
    if raiz is not None and raiz.any():

        longe = caixa(m, sp, max_mm)
        perto = raiz[longe]
        if perto.any():
            dr = distancia(m[longe], sp)
            aux = m.copy()
            aux[longe] |= perto & (dr <= dr[perto].min() + 5.0)
            cx = caixa(aux, sp, 20.0)
    h, a = hu[cx].astype(np.float32), m[cx]
    p = None if prob is None else prob[cx].astype(np.float32)
    f = np.zeros_like(a) if proibido is None else proibido[cx] & ~a
    z = np.zeros_like(a) if raiz is None else np.asarray(raiz[cx], bool)
    if p is not None:
        a = histerese(np.where(f | z, 0, p), a)
    c, par, info["hu"], info["larg"] = campo(h, p, a, f, sp)
    tronco, pontes, sobras = ligar(a, c, sp, z, max_mm)
    info["pontes"] = [{k: v for k, v in q.items() if k != "pontos"} for q in pontes]
    info["sobras"] = sobras
    tronco &= ~z

    if pontes:
        fio = np.zeros_like(a)
        for q in pontes:
            i = np.clip(np.round(q["pontos"] / np.array(sp)).astype(int), 0, np.array(a.shape) - 1)
            fio[tuple(i.T)] = True
        tronco |= ndi.binary_dilation(fio, VIZ) & ~f & ~z
    lab, n = ndi.label(tronco, VIZ)
    if n > 1:
        cont = np.bincount(lab.ravel())
        cont[0] = 0
        tronco = lab == int(np.argmax(cont))
    linhas = ramos(tronco, sp, z, max_ramos=ramos_max)
    if not linhas:
        return m, info
    if pontes and len(linhas) > 1:
        # GUARDA: ramo lateral que só se liga por uma ponte é fragmento solto da rede, não um vaso novo
        solto = [fio[tuple(np.clip(np.round(q / np.array(sp)).astype(int), 0, np.array(a.shape) - 1).T)].mean() > 0.08 for q in linhas[1:]]
        info["soltos"] = int(sum(solto))
        linhas = linhas[:1] + [q for q, s in zip(linhas[1:], solto) if not s]
    so_vaso = tronco.copy()
    if pontes:
        so_vaso &= a | ~ndi.binary_dilation(fio, VIZ)
    sd = assinada(so_vaso, sp)
    musculo = cede[cx] if cede is not None and cede[cx].any() else None
    saida = np.full(a.shape, 1e3, np.float32)
    feitos = []
    for n, q in enumerate(linhas):
        q = alisar(q, 3.0)
        if len(q) < 6:
            continue
        r0 = raio_tipico(sd, sp, q) or 3.0
        raio = float(np.clip(2.2 * r0 + 4.0, 8.0, RAIO_MAX_MM))
        q = centrar(pela_imagem(q, sd, par, sp, raio), sd, sp, raio)
        aperto = np.zeros(len(q), bool)
        if musculo is not None and n == 0:
            q, aperto = pelo_disco(q, sd, h, f | z, musculo, info["hu"], info["larg"], sp, raio)
        r = estabilizar(q, sd, sp, raio, refazer=aperto)
        if r is None:
            continue
        feitos.append(dict(r, aperto=aperto))
        saida = np.minimum(saida, pintar(r, a.shape, sp))
    if not feitos:
        return m, info
    novo = (saida < 0) & ~f & ~z

    g = np.argwhere(so_vaso & a & ~novo)
    if len(g):
        x = g * np.array(sp)
        for r in feitos:
            d, i = cKDTree(r["mm"]).query(x)
            raio = 1.4 * np.sqrt(r["alvo"][i] / np.pi) + 2.0
            alem = np.sum((x - r["mm"][i]) * r["base"][0][i], 1) * np.where(i == 0, -1, 1)
            k = ((i == 0) | (i == len(r["mm"]) - 1)) & (alem > 0) & (d <= np.maximum(raio, 8.0))
            novo[tuple(g[k].T)] = True
    if musculo is not None:
        # GUARDA: o músculo só devolve voxels no trecho em que tomou os do vaso; fora dele é parede, como os outros órgãos
        g = np.argwhere(novo & musculo)
        if len(g):
            i = cKDTree(np.concatenate([r["mm"] for r in feitos])).query(g * np.array(sp))[1]
            novo[tuple(g[~np.concatenate([r["aperto"] for r in feitos])[i]].T)] = False
    lab, n = ndi.label(novo, VIZ)
    if n > 1:
        cont = np.bincount(lab.ravel()) * float(np.prod(sp)) / 1000.0
        cont[0] = 0
        novo = cont[lab] >= max(ILHA_MIN_ML * 2, 0.1 * cont.max())
    out = np.zeros_like(m)
    out[cx] = novo
    desl = np.array([c.start for c in cx]) * np.array(sp)
    info.update(ramos=len(feitos), comprimento_mm=round(sum(comprimento(r["mm"])[-1] for r in feitos), 1),
                reconstruidas_mm=round(sum(float((~r["bom"]).sum()) for r in feitos) * PASSO, 1),
                linhas=[r["mm"] + desl for r in feitos], areas=[r["alvo"] for r in feitos],
                refeito=np.concatenate([np.c_[r["mm"] + desl, np.sqrt(r["alvo"] / np.pi)][~r["bom"]] for r in feitos]))
    return out, info



def _caixa_da(m, sp, folga_mm):
    ativos = getattr(m, "limites_ativos", None)
    if ativos is None:
        return caixa(np.asarray(m, bool), sp, folga_mm)
    lim = ativos()
    if lim is None:
        return None
    f = [int(np.ceil(folga_mm / x)) for x in sp]
    return tuple(slice(max(0, a - k), min(n, b + k + 1)) for (a, b), k, n in zip(lim, f, m.shape))


def so_onde_falhou(m, novo, refeito, sp):
    """O trecho refeito vem do refinamento; o resto do vaso fica como a rede entregou, sem os fragmentos descartados."""
    fora = np.argwhere(novo ^ m)
    if not len(refeito) or not len(fora):
        return m.copy()
    d, i = cKDTree(refeito[:, :3]).query(fora * np.array(sp, float))
    volta = fora[d > 1.3 * refeito[i, 3] + 3.0]
    misto = novo.copy()
    misto[tuple(volta.T)] = m[tuple(volta.T)]
    lab, _ = ndi.label(misto, VIZ)
    vale = np.zeros(lab.max() + 1, bool)
    vale[lab[novo & misto]] = True
    vale[0] = False
    return vale[lab]


def longe(a, b, sp, limite):
    """Nenhum ponto de `a` está a menos de `limite` mm de `b`."""
    casca = lambda q: np.argwhere(q & ~ndi.binary_erosion(q)) * np.array(sp)
    cx = caixa(b, sp, limite + max(sp))
    if not a[cx].any():
        return True
    return not np.isfinite(cKDTree(casca(b[cx])).query(casca(a[cx]), distance_upper_bound=limite + 1e-6)[0]).any() and not (a & b).any()


def motivo(m, mae, sp, cede=None):
    """Por que o vaso precisa de refinamento, ou vazio quando a rede já o entregou inteiro e com calibre regular."""
    vol = np.bincount(ndi.label(m, VIZ)[0].ravel())[1:] * float(np.prod(sp)) / 1000.0
    if (vol >= ILHA_MIN_ML).sum() > 1:
        return "partido"
    if mae is not None and mae.any() and longe(mae, m, sp, max(SOLTO_MM, 1.5 * max(sp))):
        return "solto"
    cx = caixa(m, sp, RAIO_MAX_MM + 2)
    m = m[cx]
    linhas = ramos(m, sp, max_ramos=2)
    if cede is not None and linhas and len(linhas[0]) >= 25 and (cede[cx] & ndi.binary_dilation(m, VIZ, 2)).any():
        ruim, _ = espremidas(alisar(linhas[0], 3.0), assinada(m, sp), cede[cx], sp, RAIO_MAX_MM)
        lab, n = ndi.label(ruim)
        if n and np.bincount(lab)[1:].max() * PASSO >= APERTO_MIN_MM:
            return "espremido"
    return "calibre" if oscilacao(m, sp, linhas)[1] > OSCILA_MAX else ""


def na_serie(masks, sp, hu, achar=None, log=None, prazo_s=PRAZO_DA_SERIE_S):
    """Refina, no lugar, os vasos que a rede deixou partidos, soltos da origem ou com o calibre oscilando.

    Devolve a observação de cada vaso alterado. O que está inteiro e regular fica como a rede entregou.
    """
    nome = achar or (lambda k: k if k in masks else None)
    dizer = log or (lambda _t: None)
    notas, t0 = {}, time.time()
    for vaso, origem in VASOS_DA_SERIE:
        k = nome(vaso)
        cx = _caixa_da(masks[k], sp, PONTE_MAX_MM + 20.0) if k in masks else None
        if cx is None:
            continue
        if time.time() - t0 > prazo_s:
            dizer("vasos: prazo do refinamento esgotado; os demais ficam como a rede entregou")
            break
        m = np.array(masks[k][cx], dtype=bool)
        o = nome(origem)
        mae = np.array(masks[o][cx], dtype=bool) & ~m if o in masks else None
        par = COMPANHEIRA.get(vaso)

        def juntar(quais):
            tudo = np.zeros_like(m)
            for j in quais:
                tudo |= np.asarray(masks[j][cx], dtype=bool)
            return tudo & ~m
        cedem = [j for j in map(nome, CEDEM + ((par,) if par else ())) if j in masks]
        cede = juntar(cedem)
        porque = motivo(m, mae, sp, cede)
        if porque != "espremido" and par:
            # GUARDA: artéria partida ao lado da veia pode ser troca de nome entre as duas; ali a veia é parede
            cedem, par = [j for j in cedem if j != nome(par)], None
            cede = juntar(cedem)
        if not porque:
            continue
        fora = np.zeros_like(m)
        for outro in BARREIRAS + tuple(v for v, _o in VASOS_DA_SERIE):
            j = nome(outro)
            if outro not in (vaso, origem, par) and j in masks:
                fora |= np.asarray(masks[j][cx], dtype=bool)
        h = np.asarray(hu[cx], np.float32)
        novo, info = refinar(h, m, sp, None, fora & ~m, mae, cede=cede)
        if porque != "calibre" and novo.any():
            misto = so_onde_falhou(m, novo, info["refeito"], sp)
            if not oscilacao(misto, sp)[1] > OSCILA_MAX:
                novo = misto
        # GUARDA: contra vazamento, o refinamento não ganha gordura nem ar que a rede não tinha marcado
        novo &= m | (ndi.gaussian_filter(np.clip(h, -200, 400), [1.0 / x for x in sp]) > -40)
        for _ in range(2):
            novo &= m | (ndi.uniform_filter(novo.astype(np.float32), 3) > 0.36)
        antes, depois = float(m.sum()), float(novo.sum())
        vao = sum(p["mm"] for p in info["pontes"])
        if not depois or not VOLUME_ACEITO[0] <= depois / antes <= VOLUME_ACEITO[1] + vao / max(info["comprimento_mm"], 1.0):
            dizer("vasos: %s (%s) mantido como a rede entregou; o refinamento mudaria o volume de %.0f%%"
                  % (vaso, porque, 100 * depois / antes))
            continue
        cheia = np.zeros(tuple(masks[k].shape), dtype=bool)
        cheia[cx] = novo
        masks[k] = cheia
        for j in cedem:
            if (np.asarray(masks[j][cx], dtype=bool) & novo).any():
                resto = np.array(masks[j], dtype=bool)
                resto[cx] &= ~novo
                masks[j] = resto
        ml = float(np.prod(sp)) / 1000.0
        dizer("vasos: %s refinado (%s): %d falha(s) ligada(s), %.0f mm refeitos, %.1f -> %.1f mL"
              % (vaso, porque, len(info["pontes"]), info.get("reconstruidas_mm", 0), antes * ml, depois * ml))
        if info.get("reconstruidas_mm", 0) >= 1:
            notas[k] = ("Vaso completado por codigo em %.0f mm em que a rede falhou: trecho estimado pelos vizinhos, conferir."
                        % info["reconstruidas_mm"])
    return notas



def oscilacao(m, sp, linhas=None):
    """Quanto a área da seção oscila em torno da tendência, em % do diâmetro (mediana e percentil 90)."""
    if not m.any():
        return np.nan, np.nan
    m = m[caixa(m, sp, RAIO_MAX_MM + 2)]
    linhas = linhas or ramos(m, sp, max_ramos=2)
    sd, tudo = assinada(m, sp), []
    for q in linhas[:2]:
        q = alisar(q, 3.0)
        if len(q) < 25:
            continue
        s, e, _ = secoes(sd, sp, q, RAIO_MAX_MM)
        a = _do_centro(s < 0, e).sum((1, 2)) * PASSO_SECAO ** 2
        d = 2 * np.sqrt(a / np.pi)
        med = ndi.median_filter(d, int(JANELA_CALIBRE_MM) | 1, mode="nearest")
        tudo.append((np.abs(d - med) / np.maximum(med, 1))[3:-3])
    if not tudo:
        return np.nan, np.nan
    t = np.concatenate(tudo) * 100
    return float(np.median(t)), float(np.percentile(t, 90))
