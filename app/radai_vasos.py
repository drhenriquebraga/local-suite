"""Refinamento dos vasos: parte do que as redes entregaram, liga os fragmentos, estabiliza o calibre e corta o vazamento.

Nenhum peso treinado aqui. O vaso é tratado como um tubo contínuo com linha central: os pedaços da mesma artéria ou veia
são ligados pelo caminho mais provável entre as pontas, e a seção é alisada no espaço retificado ao longo dessa linha.
Assim a forma do vaso (uma veia achatada continua achatada) se mantém e só somem os degraus, as falhas e as sobras.

Convenção dos volumes: [z, y, x] com z crescendo para a cabeça; a série que vem com os pés primeiro é virada em `_eixos_de`.
Toda distância em mm. Saída: rascunho para revisão médica.
"""
import time
from collections import ChainMap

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
# GUARDA: da laringe para cima a rede marca da carótida poucos voxels por corte, e o caminho da última seção inteira até o próximo
# pedaço passa de 80 mm. Com os limites dos outros vasos, o pescoço fica sem contorno ali.
ILHA_NO_PESCOCO_ML = 0.02
PONTE_NO_PESCOCO_MM = 110.0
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
# GUARDA: a rede que dá a carótida comum não é a que dá a interna, e cada uma devolve a máscara da própria grade. As duas são um
# vaso só: entram juntas, num eixo do arco à base do crânio, e voltam a ter dois nomes no fim. Tratadas em separado, a bifurcação
# fica com um degrau.
CONTINUA = {"common_carotid_artery_right": "internal_carotid_artery_right", "common_carotid_artery_left": "internal_carotid_artery_left"}
NO_PESCOCO = (*CONTINUA, *CONTINUA.values(), "internal_jugular_vein_right", "internal_jugular_vein_left")
PEDACO = 0.4
INTERNA_MIN = 0.36
ENCOLHE = 0.85
GORDURA_HU, GORDURA_MAX = 0.0, 0.05
ANDA_MM = 3.0
PAREDE_MM = 0.5
REDONDO = 0.5
PONTA_MM = 4.0
FIM_DO_VASO_MM = 10.0
CONFERIR_MM = 5.0
POR_EXTENSO = {"brachiocephalic_trunk": "tronco braquiocefalico", "common_carotid_artery": "carotida", "internal_carotid_artery": "carotida",
               "internal_jugular_vein": "jugular interna", "subclavian_artery": "subclavia", "brachiocephalic_vein": "veia braquiocefalica",
               "iliac_artery": "arteria iliaca", "iliac_vena": "veia iliaca", "portal_vein_and_splenic_vein": "veia porta e esplenica"}
LADO = {"left": "esquerda", "right": "direita"}

ENCOSTAM = ("hypopharynx", "oropharynx", "nasopharynx", "thyroid_cartilage", "cricoid_cartilage", "hyoid", "skull", "vertebrae_T1",
            *("pharyngeal_constrictor_" + n for n in ("superior", "middle", "inferior")), *("vertebrae_C%d" % i for i in range(1, 8)),
            *(n + lado for lado in ("_left", "_right") for n in ("sternocleidomastoid", "anterior_scalene", "middle_scalene", "styloid_process",
                                                                "submandibular_gland", "parotid_gland", "clavicula")))


PORTA = "portal_vein_and_splenic_vein"
PORTA_MAX_MM = 60.0
RAIO_DA_PORTA_MM = (2.0, 7.0)
PAREDE_DA_PORTA = ("aorta", "inferior_vena_cava", "spleen", "stomach", "duodenum", "small_intestine", "small_bowel", "colon", "gallbladder",
                   "kidney_left", "kidney_right", "adrenal_gland_left", "adrenal_gland_right", "heart", "esophagus")

PANCREAS = "pancreas"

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
    return vizinhos + (DA_PELVE if da_pelve else DO_TORAX) + (ENCOSTAM if vaso in NO_PESCOCO else ())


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


def ligar(m, custo, sp, raiz=None, max_mm=PONTE_MAX_MM, ilha_ml=ILHA_MIN_ML):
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
    falta = [i for i in np.argsort(-vol) if i and i != base and vol[i] >= ilha_ml]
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


def estimadas(vista, alvo):
    """As seções que a rede não viu, ou de que só viu um pedaço, contadas de onde o vaso começa a encolher."""
    falta = vista < PEDACO * alvo
    lab, _n = ndi.label(falta | (ndi.median_filter(vista, 3, mode="nearest") < ENCOLHE * alvo))
    return np.isin(lab, np.unique(lab[falta]))


def _da_comum(linha, comum, interna, sp):
    """Quais pontos da linha são da carótida comum: um trecho só, de baixo até onde a interna passa a ficar mais perto."""
    perto = [cKDTree(np.argwhere(p) * np.array(sp, float)).query(linha)[0] for p in (comum, interna)]
    s, sobe = np.where(perto[0] <= perto[1], 1, -1), linha[0, 0] <= linha[-1, 0]
    baixo = np.arange(len(s)) <= int(np.argmax(np.cumsum(s if sobe else s[::-1])))
    return baixo if sobe else baixo[::-1]


def estabilizar(mm, sd, sp, raio, circulo=0.0, refazer=None, comum=None):
    """Reconstrói a seção do vaso ao longo da linha: calibre alisado, falhas preenchidas, saliências cortadas.
    `comum` diz quais seções são da carótida comum, quando a linha segue pela interna."""
    s, e, base = secoes(sd, sp, mm, raio)
    b = _do_centro(s < 0, e)
    area = b.sum((1, 2)) * PASSO_SECAO ** 2
    x = np.arange(len(mm))
    ok = area > 3.0
    if ok.sum() < 4:
        return None
    if circulo > 0:
        # GUARDA: a carótida não vira um fio para voltar a engrossar; o trecho em pedaços é falha, por mais longo que seja
        t = tendencia(area, ok, JANELA_CALIBRE_MM)
        fino = area < PEDACO * np.minimum(np.maximum.accumulate(t), np.maximum.accumulate(t[::-1])[::-1])
        inteira = ok & ~ndi.binary_opening(fino, iterations=int(BEIRA_MM / PASSO) // 2)
        ok = inteira if inteira.sum() >= 4 else ok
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
    falha = estimadas(area, perto) | ~ok if circulo > 0 else np.zeros(len(x), bool)
    if falha.any() and (bom & ~falha).sum() >= 4:
        bom &= ~falha
        nos, calibre = x[bom], tendencia(area, bom, JANELA_CALIBRE_MM)[bom]
        if comum is not None and (bom & comum).any() and not comum.all():
            # GUARDA: a comum tem o mesmo calibre até a bifurcação. Sem este ponto o trecho completado afina desde a última seção vista.
            divisa = np.flatnonzero(comum)[-1 if comum[0] else 0]
            nos, calibre = np.r_[nos, divisa], np.r_[calibre, np.interp(divisa, x[bom & comum], calibre[comum[bom]])]
            nos, calibre = nos[np.argsort(nos)], calibre[np.argsort(nos)]
        alvo = np.where(falha, np.interp(x, nos, calibre), alvo)
    if comum is not None and (bom & comum).any():
        # GUARDA: a interna não tem ramo no pescoço nem afina até o crânio. Bem mais fina que a comum, é a rede que viu só um pedaço dela.
        piso = INTERNA_MIN * np.median(area[bom & comum])
        fina = ~comum & (alvo < piso)
        alvo, bom = np.where(fina, piso, alvo), bom & ~fina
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
        c = ndi.gaussian_filter1d(np.where(falha, 1.0, circulo), 3.0 / PASSO, mode="nearest")[:, None, None]
        s = (1 - c) * s + c * r
    s = ndi.gaussian_filter(s, (ALISA_FORMA_MM / PASSO, 0.6, 0.6), mode="nearest")
    s = s - _nivel(s, alvo)[:, None, None]
    # GUARDA: onde a rede foi bem, a parede anda no máximo meio voxel; livre, só o trecho que falhou ou vazou
    folga = ndi.gaussian_filter1d(np.where(ndi.binary_dilation(~bom, iterations=3), 1.0, 0.0), 2.0 / PASSO, mode="nearest")
    # GUARDA: no meio de uma falha longa a rede está longe do tubo; um limite ali abriria um buraco.
    folga = np.where(bom, FOLGA_MM + 20.0 * folga, np.inf)[:, None, None]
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


def fora_da_gordura(r, cinza, sp):
    """A linha com o trecho completado levado para o lado, o mínimo para a seção não ter gordura dentro; None se ele já está bem."""
    mm = r["mm"]
    # GUARDA: a malha da seção tem de passar pelo centro; fora dele, a linha toda andaria uma fração de mm.
    s, e, (_, u, v) = secoes(cinza, sp, mm, PASSO_SECAO * np.ceil(r["raio"] / PASSO_SECAO))
    escuro, k = (s < GORDURA_HU).astype(np.float32), np.flatnonzero(np.abs(e) <= ANDA_MM + 1e-6)
    g, meio = e[k], len(k) // 2
    nota = np.full((len(mm), len(k), len(k)), -1e3, np.float32)
    nota[:, meio, meio] = 0
    for i in np.flatnonzero(~r["bom"]):
        d, _ = _disco(float(np.sqrt(r["alvo"][i] / np.pi)) + PAREDE_MM, e)
        dentro = fftconvolve(escuro[i], d, "same")[np.ix_(k, k)]
        nota[i] = -10.0 * np.clip(dentro - GORDURA_MAX, 0, None) - 0.1 * (g[:, None] ** 2 + g[None] ** 2)
    t = _trilha(nota)
    du, dv = (ndi.gaussian_filter1d(g[t[:, j]], 2.0 / PASSO, mode="nearest") for j in (0, 1))
    return alisar(mm + u * du[:, None] + v * dv[:, None], 2.0) if np.hypot(du, dv).max() >= 0.25 else None


def raio_tipico(sd, sp, linha):
    c = np.clip(np.round(linha / np.array(sp)).astype(int), 0, np.array(sd.shape) - 1)
    return max(0.0, float(np.percentile(-sd[tuple(c.T)], 75)))


def refinar(hu, m, sp, prob=None, proibido=None, raiz=None, max_mm=PONTE_MAX_MM, ramos_max=6, cede=None, circulo=0.0, ponta_mm=0.75, evita=None,
            interna=None, ilha_ml=ILHA_MIN_ML):
    """Um vaso por vez. `raiz` é a máscara do vaso de onde ele nasce; ela não entra no resultado.
    `cede` é o músculo que pode ter tomado voxels do vaso; `evita`, o que o trecho que falta contorna se puder.
    `interna` é a parte de `m` que é da carótida interna. `info["campo"]` é a distância à parede, no recorte de `info["caixa"]`."""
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
    if evita is not None:
        # GUARDA: sem contraste o músculo tem a densidade do vaso, e o caminho mais curto passa por dentro dele
        g = evita[cx] & ~a & ~f
        c[g], par[g] = c[g] + 1.0, 0
    tronco, pontes, sobras = ligar(a, c, sp, z, max_mm, ilha_ml)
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
    comum = lambda q: None if interna is None else _da_comum(q, m[cx] & ~interna[cx], interna[cx], sp)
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
        r = estabilizar(q, sd, sp, raio, circulo, aperto, comum(q))
        if r is None:
            continue
        if evita is not None:
            anda = fora_da_gordura(r, ndi.gaussian_filter(np.clip(h, -200, 400), [0.5 / x for x in sp]), sp)
            r = r if anda is None else estabilizar(anda, sd, sp, raio, circulo, None, comum(anda)) or r
            aperto = np.zeros(len(r["mm"]), bool)
        feitos.append(dict(r, aperto=aperto))
        saida = np.minimum(saida, pintar(r, a.shape, sp, ponta_mm))
    if not feitos:
        return m, info
    info.update(caixa=cx, campo=saida, tronco=tronco)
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
                linhas=[r["mm"] + desl for r in feitos], areas=[r["alvo"] for r in feitos], vistas=[r["area"] for r in feitos],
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



def _eixo(h, partes, sp, orgaos, vasos, encosta, mae):
    """Um vaso do pescoço, do começo ao fim, num eixo só. `partes` são os nomes que ele tem, de baixo para cima, e a máscara de cada um.

    Devolve o campo da parede no recorte, o eixo em mm e o ponto dele em que um nome dá lugar ao outro; None sem linha central.
    """
    m = np.logical_or.reduce(list(partes.values()))
    k = int(np.flatnonzero(m.any((1, 2)))[0])
    if mae is not None and k > 1:
        pe = ndi.binary_dilation(m[k], VIZ[0], 2)
        if not (mae[k - 1] & pe).any():
            m[k - 1] = mae[k - 2] & pe & ~orgaos[k - 1] & ~vasos[k - 1]
    redondo = next(iter(partes)) in CONTINUA or next(iter(partes)) in CONTINUA.values()
    refaz = lambda proibido, raiz: refinar(h, m, sp, None, proibido & ~m, raiz, PONTE_NO_PESCOCO_MM, ramos_max=1, circulo=REDONDO if redondo else 0.0,
                                          ponta_mm=PONTA_MM, evita=encosta, interna=list(partes.values())[1] if len(partes) > 1 else None,
                                          ilha_ml=ILHA_NO_PESCOCO_ML)[1]
    info = refaz(orgaos | vasos, mae)
    if "campo" not in info and mae is not None:
        info = refaz(orgaos | vasos | mae, None)
    if "campo" not in info:
        return None
    cx, campo, linha, estima = info["caixa"], info["campo"], info["linhas"][0], estimadas(info["vistas"][0], info["areas"][0])
    if linha[0, 0] > linha[-1, 0]:
        linha, estima = linha[::-1], estima[::-1]
    passo, canto = np.array(sp, float), np.array([c.start for c in cx])
    a, arv = m[cx], cKDTree(linha)

    z = np.flatnonzero(info["tronco"].any((1, 2)))
    campo[:z[0]] = campo[z[-1] + 1:] = 1e3
    g = np.argwhere(campo < PONTA_MM)
    i = arv.query((g + canto) * passo)[1]
    g = g[(i == 0) | (i == len(linha) - 1)]
    campo[tuple(g[cKDTree(np.argwhere(info["tronco"]) * passo).query(g * passo)[0] > 1.5 * max(sp[1:])].T)] = 1e3
    campo[(orgaos[cx] & ~a) | (encosta[cx] & ~a & (campo > 0)) | (False if mae is None else mae[cx])] = 1e3
    corte = int(_da_comum(linha, *partes.values(), sp).sum()) if len(partes) > 1 else len(linha)
    no_corte = np.round(linha[:, 0] / sp[0]).astype(int)
    estima &= (no_corte >= z[0] + canto[0]) & (no_corte <= z[-1] + canto[0])
    lab, _n = ndi.label(estima)
    estima &= np.bincount(lab)[lab] * PASSO >= CONFERIR_MM
    return dict(nomes=tuple(partes), caixa=cx, campo=campo, linha=linha, corte=corte, pontes=len(info["pontes"]),
                estimados=[no_corte[:corte][estima[:corte]], no_corte[corte:][estima[corte:]]][:len(partes)])


def _eixos_de(vaso, origem, masks, sp, hu, nome, invertida=False):
    """O eixo do vaso do pescoço que começa em `vaso`, na posição que ele tem na série. A carótida vai com a interna; quando nada
    na imagem liga as duas, cada uma segue no seu. `invertida` é a série em que o primeiro corte é o mais alto. Devolve também quantos
    voxels a rede marcou em cada corte da série."""
    onde = {v: nome(v) for v in (vaso, CONTINUA.get(vaso)) if v and nome(v) in masks}
    caixas = [c for c in (_caixa_da(masks[k], sp, PONTE_MAX_MM + 20.0) for k in onde.values()) if c is not None]
    if not caixas:
        return [], np.zeros(len(hu), int)
    cx = tuple(slice(min(c.start for c in q), max(c.stop for c in q)) for q in zip(*caixas))
    # GUARDA: a origem, a divisa entre a comum e a interna e o fim do vaso são contados de baixo para cima.
    de_pe = lambda q: np.ascontiguousarray(q[::-1]) if invertida else q
    ler = lambda k: de_pe(np.asarray(masks[k][cx], dtype=bool))
    partes = {v: p for v, p in ((v, ler(k)) for v, k in onde.items()) if p.any()}
    m, o = np.logical_or.reduce(list(partes.values())), nome(origem)
    mae = ler(o) & ~m if o in masks and vaso in partes else None
    orgaos, vasos, encosta = (np.zeros_like(m) for _ in range(3))
    for outro in BARREIRAS + tuple(v for v, _o in VASOS_DA_SERIE) + ENCOSTAM:
        j = nome(outro)
        if outro != origem and outro not in partes and j in masks:
            q = encosta if outro in ENCOSTAM else vasos if outro in NO_PESCOCO else orgaos
            q |= ler(j)
    h = de_pe(np.asarray(hu[cx], np.float32))
    feitos = [_eixo(h, partes, sp, orgaos, vasos, encosta, mae)]
    if len(partes) > 1 and (feitos[0] is None or any((feitos[0]["campo"][p[feitos[0]["caixa"]]] <= 1.0).mean() < .5 for p in partes.values())):
        feitos = [_eixo(h, {v: p}, sp, orgaos, vasos, encosta, mae if v == vaso else None) for v, p in partes.items()]
    for v in filter(None, feitos):
        if invertida:
            z, n = v["caixa"][0], len(m)
            v.update(campo=v["campo"][::-1], caixa=(slice(n - z.stop, n - z.start), *v["caixa"][1:]), estimados=[n - 1 - k for k in v["estimados"]],
                     linha=np.c_[(n - 1) * sp[0] - v["linha"][:, 0], v["linha"][:, 1:]])
        v["linha"] = v["linha"] + np.array([c.start for c in cx]) * np.array(sp, float)
        v["caixa"] = tuple(slice(a.start + c.start, a.stop + c.start) for a, c in zip(v["caixa"], cx))
        v["estimados"] = [k + cx[0].start for k in v["estimados"]]
        v["chaves"] = [onde[n] for n in v["nomes"]]
    rede = np.zeros(len(hu), int)
    rede[cx[0]] = m.sum((1, 2))[::-1 if invertida else 1]
    return [v for v in feitos if v], rede


def com_parede(eixos, forma, sp, mm=0.0):
    """Uma por vez, a máscara de cada vaso do pescoço com `mm` de parede somados no campo contínuo: a margem não se perde no pixel.
    `mm` é um número ou a margem de cada vaso pelo nome.

    O voxel que dois vasos disputam fica com o que tem a parede mais perto dele; no empate, com o primeiro da lista.
    """
    for n, v in enumerate(eixos):
        dentro = v["campo"] <= (mm[v["nomes"][0]] if isinstance(mm, dict) else mm)
        for j, o in enumerate(eixos):
            comum = [slice(max(a.start, b.start), min(a.stop, b.stop)) for a, b in zip(v["caixa"], o["caixa"])]
            if j == n or any(c.start >= c.stop for c in comum):
                continue
            meu, dele = (tuple(slice(c.start - a.start, c.stop - a.start) for c, a in zip(comum, w["caixa"])) for w in (v, o))
            dentro[meu] &= (np.less_equal if n < j else np.less)(v["campo"][meu], o["campo"][dele])
        alto = np.zeros_like(dentro)
        if len(v["nomes"]) > 1:
            # GUARDA: cada peça de cada corte vai inteira para um nome; partida ao meio, ela viraria dois contornos encostados.
            arv, canto = cKDTree(v["linha"]), [c.start for c in v["caixa"]]
            for z in np.flatnonzero(dentro.any((1, 2))):
                lab, n = ndi.label(dentro[z], VIZ[0])
                for i, c in enumerate(ndi.center_of_mass(dentro[z], lab, range(1, n + 1)), 1):
                    if arv.query((np.r_[z, c] + canto) * np.array(sp, float))[1] >= v["corte"]:
                        alto[z] |= lab == i
        for k, parte in zip(v["chaves"], (dentro & ~alto, alto)):
            cheia = np.zeros(forma, dtype=bool)
            cheia[v["caixa"]] = parte
            yield k, cheia


def _seguidos(cortes):
    """Os trechos de cortes seguidos, do menor para o maior; dois separados por até dois cortes são um só."""
    c = np.unique(np.asarray(cortes, int))
    k = np.flatnonzero(np.diff(c) > 3)
    return [[int(a), int(b)] for a, b in zip(c[np.r_[0, k + 1]], c[np.r_[k, len(c) - 1]])] if len(c) else []


def onde(trechos, grade):
    """Em que altura da série ficam os trechos, na coordenada da tomografia e no número do corte."""
    if len(trechos) > 3:
        trechos = [[trechos[0][0], trechos[-1][1]]]
    dito = []
    for a, b in trechos:
        cortes = "cortes %d a %d" % (a + 1, b + 1) if b > a else "corte %d" % (a + 1)
        z = None if grade is None or grade.altura(a) is None else sorted(grade.altura(k) for k in (a, b))
        dito.append(cortes if z is None else "de z %.0f a %.0f mm (%s)" % (*z, cortes) if b > a else "em z %.0f mm (%s)" % (z[0], cortes))
    return " e ".join(dito)


def _dos_vasos(faixas, qual, vasos, grade):
    """O vaso, por extenso, e a altura de cada trecho dele que está em `faixas`. A comum e a interna do mesmo lado são um vaso só."""
    juntos = {}
    for v in vasos:
        for a, b in (faixas.get(v) or {}).get(qual, ()):
            base, _, lado = v.rpartition("_")
            nome = "%s %s" % (POR_EXTENSO[base], LADO[lado]) if lado in LADO else POR_EXTENSO[v]
            juntos.setdefault(nome, []).append(np.arange(a, b + 1))
    return ["%s, %s" % (n, onde(_seguidos(np.concatenate(k)), grade)) for n, k in juntos.items()]


def nota_do_composto(vasos, faixas, grade):
    """O que a estrutura que reúne vários vasos diz dos trechos estimados e dos que ficaram sem contorno."""
    feitos, faltam = (_dos_vasos(faixas, q, vasos, grade) for q in ("estimado", "falta"))
    return " ".join(filter(None, (
        feitos and "%d vaso(s) do composto com trecho completado por codigo, estimado pelos vizinhos. Conferir: %s." % (len(feitos), "; ".join(feitos)),
        faltam and "Falta contorno: %s. Conferir e desenhar." % "; ".join(faltam))))


def nos_niveis(niveis, faixas, grade):
    """O que cada nível cervical diz do vaso que passa por ele e está sem contorno. `niveis` dá a máscara e os vasos de cada um."""
    notas = {}
    for nivel, (m, vasos) in niveis.items():
        faltam = {v: faixas[v]["falta"] for v in vasos if faixas.get(v, {}).get("falta")}
        if not faltam:
            continue
        tem = np.flatnonzero(np.asarray(m, dtype=bool).any((1, 2)))
        aqui = {v: {"falta": _seguidos([k for k in tem if any(a <= k <= b for a, b in t)])} for v, t in faltam.items()}
        ditos = _dos_vasos(aqui, "falta", vasos, grade)
        if ditos:
            notas[nivel] = "O nivel nao inclui a %s: falta contorno do vaso ali. Conferir." % "; a ".join(ditos)
    return notas


def do_pescoco(masks, sp, hu, mm=0.0, achar=None, log=None, grade=None):
    """As carótidas e as jugulares da série já refeitas e com `mm` de parede, sem tocar em `masks`: é o vaso que os níveis cervicais
    incluem. O que não deu para refazer volta como a rede entregou."""
    nome = achar or (lambda k: k if k in masks else None)
    por_cima, eixos = ChainMap({}, masks), []
    na_serie(por_cima, sp, hu, achar, log, so=NO_PESCOCO, eixos=eixos, grade=grade)
    por_cima.update(com_parede(eixos, np.shape(hu), sp, mm))
    return {v: por_cima[nome(v)] for v in NO_PESCOCO if nome(v) in por_cima}


def _sem_contorno(masks, visto, sp, nome, so, invertida, n):
    """Os cortes em que a carótida e a jugular deviam ter contorno e não têm: entre o começo e o fim do que a rede viu, e dali até a
    primeira vértebra, por onde as duas passam a caminho do crânio. `visto` são os cortes de cada vaso antes do refinamento."""
    sobe = lambda k: n - 1 - np.asarray(k, int) if invertida else np.asarray(k, int)
    faixa = lambda v: _caixa_da(masks[nome(v)], sp, 0.0) if nome(v) in masks else None
    c1, baixo = faixa("vertebrae_C1"), any(faixa("vertebrae_C%d" % i) for i in range(3, 8)) and not faixa("skull")
    # GUARDA: sem a rede que vê a interna e a jugular, ou sem osso que diga a altura, o vaso acaba onde a rede acaba.
    correu = any(v in visto for v in NO_PESCOCO if v not in CONTINUA)
    topo = -1 if not correu or not (c1 or baixo) else int(sobe([c1[0].start, c1[0].stop - 1]).min()) if c1 else n - 1
    cadeia = lambda v: [q for q in (v, CONTINUA.get(v)) if q in visto]
    pontas = lambda quais: sobe([k for q in quais for k in (visto[q].start, visto[q].stop - 1)])
    fora = {}
    for v in ("common_carotid_artery_", "internal_jugular_vein_"):
        for lado, outro in (("right", "left"), ("left", "right")):
            dele, do_par = cadeia(v + lado), cadeia(v + outro)
            if so is not None and v + lado not in so or not (dele or do_par and correu):
                continue
            z = pontas(dele or do_par)
            tem = [np.flatnonzero(np.asarray(masks[nome(q)], dtype=bool).any((1, 2))) for q in dele]
            ate = topo if topo - z.max() > FIM_DO_VASO_MM / sp[0] else z.max()
            falta = np.setdiff1d(np.arange(z.min(), ate + 1), sobe(np.concatenate(tem)) if tem else [])
            fora.update({q: _seguidos(sobe(falta)) for q in dele or [v + lado] if len(falta)})
    return fora


def na_serie(masks, sp, hu, achar=None, log=None, prazo_s=PRAZO_DA_SERIE_S, so=None, eixos=None, grade=None, faixas=None):
    """Refina, no lugar, os vasos que a rede deixou partidos, soltos da origem ou com o calibre oscilando.

    Devolve a observação de cada vaso alterado. O que está inteiro e regular fica como a rede entregou, menos carótidas e
    jugulares: essas são sempre refeitas, e `eixos` recebe de cada uma o que `com_parede` precisa para somar a margem.
    `so` limita a conta a alguns vasos. `grade` é a da série: diz se ela vem com os pés primeiro e a altura de cada corte. `faixas`
    recebe, de cada vaso, os cortes do trecho estimado e os que ficaram sem contorno.
    """
    nome = achar or (lambda k: k if k in masks else None)
    dizer = log or (lambda _t: None)
    # GUARDA: o prazo conta o processador gasto nesta conta, e não o relógio. Com a máquina ocupada, o mesmo exame sairia com menos vasos refeitos.
    notas, t0 = {}, time.thread_time()
    eixos = [] if eixos is None else eixos
    invertida = grade is not None and grade.sentido[0] == "inf"
    visto = {v: _caixa_da(masks[nome(v)], sp, 0.0) for v in NO_PESCOCO if nome(v) in masks}
    visto, trechos = {v: c[0] for v, c in visto.items() if c is not None}, {}

    def anotar(vaso, chave, mm, cortes):
        trechos.setdefault(vaso, {})["estimado"] = _seguidos(cortes)
        ali = "" if grade is None else " " + onde(trechos[vaso]["estimado"], grade)
        notas[chave] = "Vaso completado por codigo em %.0f mm em que a rede falhou: trecho estimado pelos vizinhos, conferir%s." % (mm, ali)
    for vaso, origem in VASOS_DA_SERIE:
        if so is not None and vaso not in so or any(vaso in v["nomes"] for v in eixos):
            continue
        k = nome(vaso)
        cx = _caixa_da(masks[k], sp, PONTE_MAX_MM + 20.0) if k in masks else None
        if cx is None:
            continue
        if time.thread_time() - t0 > prazo_s:
            dizer("vasos: prazo do refinamento esgotado; os demais ficam como a rede entregou")
            break
        if vaso in NO_PESCOCO:
            novos, antes = _eixos_de(vaso, origem, masks, sp, hu, nome, invertida)
            prontas = dict(com_parede(novos, masks[k].shape, sp))
            depois = sum(m.sum((1, 2)) for m in prontas.values()) if prontas else np.zeros(len(hu), int)
            # GUARDA: o trecho estimado tem o calibre dos vizinhos e fica fora da conta. Com ele, o vaso de que a rede viu pouco seria recusado.
            certo = ~np.isin(np.arange(len(hu)), np.concatenate([[]] + [c for v in novos for c in v["estimados"]]))
            muda = depois[certo].sum() / max(antes[certo].sum(), 1)
            antes, depois = antes.sum(), depois.sum()
            if not novos or not VOLUME_ACEITO[0] <= muda <= VOLUME_ACEITO[1]:
                dizer("vasos: %s mantido como a rede entregou; o refinamento mudaria o volume de %.0f%%" % (vaso, 100 * muda))
                continue
            eixos += novos
            masks.update(prontas)
            for v in novos:
                dizer("vasos: %s num eixo só: %d falha(s) ligada(s), %d mm completados, %.1f -> %.1f mL" % (
                    " e ".join(v["nomes"]), v["pontes"], sum(map(len, v["estimados"])) * PASSO, antes * float(np.prod(sp)) / 1000,
                    depois * float(np.prod(sp)) / 1000))
                for n, c, cortes in zip(v["nomes"], v["chaves"], v["estimados"]):
                    if len(cortes):
                        anotar(n, c, len(cortes) * PASSO, cortes)
            continue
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
            cortes = np.round(info["refeito"][:, 0] / sp[0]).astype(int) + cx[0].start
            anotar(vaso, k, info["reconstruidas_mm"], np.clip(cortes, 0, masks[k].shape[0] - 1))
    for k, m in com_parede(eixos, np.shape(hu), sp):
        masks[k] = m
    for v, falta in _sem_contorno(masks, visto, sp, nome, so, invertida, len(hu)).items():
        trechos.setdefault(v, {})["falta"] = falta
        dizer("vasos: %s sem contorno: %s" % (v, onde(falta, grade)))
        ali = "" if grade is None else " " + onde(falta, grade)
        if v in visto:
            notas[nome(v)] = " ".join(filter(None, (notas.get(nome(v)), "Falta contorno do vaso%s: a rede nao o viu ali. Conferir e desenhar." % ali)))
    if so is None and time.thread_time() - t0 <= prazo_s:
        feito = porta_na_serie(masks, sp, hu, nome, dizer)
        if feito:
            anotar(PORTA, *feito)
    if faixas is not None:
        faixas.update(trechos)
    return notas


def _raio_ali(dentro, sp, ponto, alcance=7.0):
    """O maior raio do vaso perto do ponto, e onde fica esse centro."""
    lo = [max(0, int((p - alcance) / x)) for p, x in zip(ponto, sp)]
    hi = [int((p + alcance) / x) + 2 for p, x in zip(ponto, sp)]
    d = dentro[tuple(slice(a, b) for a, b in zip(lo, hi))]
    if not d.size or d.max() <= 0:
        return None
    k = np.array(np.unravel_index(int(np.argmax(d)), d.shape)) + lo
    return float(d.max()), k * np.array(sp, float)


def completar_porta(hu, m, sp, proibido=None, pancreas=None, max_mm=PORTA_MAX_MM):
    """Liga os pedaços da veia porta e da esplênica. O que a rede entregou fica igual; só entra o trecho que faltava."""
    info = dict(pontes=[], mm=0.0)
    m = np.asarray(m, bool)
    if not m.any():
        return m, info
    cx = caixa(m, sp, 25.0)
    h, a = hu[cx].astype(np.float32), m[cx]
    f = np.zeros_like(a) if proibido is None else proibido[cx] & ~a
    c, par, med, _larg = campo(h, None, a, f, sp)
    distingue = True
    if pancreas is not None and pancreas[cx].any():
        p = pancreas[cx]
        # GUARDA: sem contraste a imagem não separa a veia do pâncreas. Quem segue a densidade vai parar no meio dele, e o meio tem de
        # custar mais que a beira.
        distingue = abs(med - float(np.median(h[p]))) >= 20.0
        beira = distancia(p, sp) <= 3.0
        if not distingue:
            fundo = ndi.distance_transform_edt(p | a, sampling=sp) > 5.0
            c = np.where((c > 0) & fundo & ~a, c + 0.3, c)
            beira &= ~fundo
        c = np.where((c > 0) & beira & ~a, np.maximum(0.75 * c, 0.05), c)
    _tronco, pontes, _sobras = ligar(a, c, sp, None, max_mm)
    info["pontes"] = [{k: x for k, x in q.items() if k != "pontos"} for q in pontes]
    if not pontes:
        return m, info
    dentro = ndi.distance_transform_edt(a, sampling=sp)
    sd = assinada(a, sp)
    novo = np.zeros_like(a)
    for q in pontes:
        linha = np.asarray(q["pontos"], float)
        ini, fim = _raio_ali(dentro, sp, linha[0]), _raio_ali(dentro, sp, linha[-1])
        raios = [np.clip(p[0], *RAIO_DA_PORTA_MM) if p else RAIO_DA_PORTA_MM[0] for p in (ini, fim)]

        linha = np.concatenate([[ini[1]] if ini else linha[:1], linha, [fim[1]] if fim else linha[-1:]])
        linha = alisar(reamostrar(linha), 3.0)
        if distingue and len(linha) >= 6:
            linha = pela_imagem(linha, sd, par, sp, float(max(raios) + 5.0))
        fino = reamostrar(linha, 0.5)
        r = np.interp(np.arange(len(fino)), [0, max(len(fino) - 1, 1)], raios)
        lo = np.maximum(np.floor((fino.min(0) - max(raios)) / sp).astype(int), 0)
        hi = np.minimum(np.ceil((fino.max(0) + max(raios)) / sp).astype(int) + 1, a.shape)
        g = np.stack(np.meshgrid(*[np.arange(x, y) for x, y in zip(lo, hi)], indexing="ij"), -1).reshape(-1, 3)
        d, i = cKDTree(fino).query(g * np.array(sp, float))
        novo[tuple(g[d <= r[i]].T)] = True
        info["mm"] += q["mm"]
    # GUARDA: o trecho ligado não entra em gordura, em ar nem em órgão vizinho.
    novo &= ~f & (ndi.gaussian_filter(np.clip(h, -200, 400), [1.0 / x for x in sp]) > -40)
    lab, _n = ndi.label(novo | a, VIZ)
    vale = np.unique(lab[a])
    saida = m.copy()
    saida[cx] |= novo & np.isin(lab, vale[vale > 0])
    info["mm"] = round(info["mm"], 1)
    return saida, info


def porta_na_serie(masks, sp, hu, achar=None, log=None):
    """Completa, no lugar, a veia porta e esplênica que a rede partiu. Devolve a chave dela, os mm e os cortes completados; None sem falha."""
    nome = achar or (lambda k: k if k in masks else None)
    k = nome(PORTA)
    cx = _caixa_da(masks[k], sp, 30.0) if k in masks else None
    if cx is None:
        return None
    m = np.array(masks[k][cx], dtype=bool)
    if (np.bincount(ndi.label(m, VIZ)[0].ravel())[1:] * float(np.prod(sp)) / 1000.0 >= ILHA_MIN_ML).sum() < 2:
        return None
    fora = np.zeros_like(m)
    for j in filter(None, map(nome, PAREDE_DA_PORTA)):
        if j in masks:
            fora |= np.asarray(masks[j][cx], dtype=bool)
    p = nome(PANCREAS)
    novo, info = completar_porta(np.asarray(hu[cx], np.float32), m, sp, fora, np.asarray(masks[p][cx], dtype=bool) if p in masks else None)
    entrou = novo & ~m
    if not entrou.any():
        return None
    cheia = np.array(masks[k], dtype=bool)
    cheia[cx] = novo
    masks[k] = cheia
    if p in masks and (np.asarray(masks[p][cx], dtype=bool) & entrou).any():
        resto = np.array(masks[p], dtype=bool)
        resto[cx] &= ~entrou
        masks[p] = resto
    if log:
        log("vasos: %s com %d falha(s) ligada(s), %.0f mm, +%.1f mL"
            % (PORTA, len(info["pontes"]), info["mm"], entrou.sum() * float(np.prod(sp)) / 1000.0))
    return k, max(info["mm"], 1.0), np.flatnonzero(entrou.any((1, 2))) + cx[0].start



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
