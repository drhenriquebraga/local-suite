"""Traça a linha central da DA, do óstio ao ápice, e gera o PRV_DA na grade nativa da TC.

A DA é um vaso: a linha é um caminho só, sem emenda, entre dois marcos que as câmaras dão.

1. Óstio: na parede esquerda da raiz da aorta, voltado para o vão entre o tronco pulmonar e o átrio esquerdo.
2. Fim do sulco: a incisura junto ao ápice, onde o sulco interventricular anterior acaba.

Entre os dois, o caminho de custo mínimo percorre a gordura epicárdica pelo trajeto da anatomia. O tronco da coronária
esquerda passa entre o tronco pulmonar e o átrio esquerdo. A DA proximal contorna por trás e pela esquerda a borda do
tronco pulmonar e da via de saída do VD, num arco quase horizontal logo acima do miocárdio do VE. Na borda
ântero-lateral, vira para baixo e segue o sulco interventricular anterior até o ápice. Onde a TC mostra o vaso
(calcificação, contraste ou partes moles cercadas de gordura), a imagem baixa o custo dentro desse corredor, sem
desviar a linha para fora dele. A linha passa por uma suavização que tira os degraus da grade e os ganchos e, onde o
vaso aparece, vai para o centro dele. Sem a raiz da aorta no campo, começa no alto do sulco e a ficha avisa. Se as
câmaras encostam no pericárdio e tapam o sulco, a linha corre pela borda delas nesse trecho, e a ficha também avisa.
Pontos desenhados à mão, quando informados, entram no lugar dos automáticos.

O PRV_DA é um tubo em volta da linha inteira, com o raio do vaso mais a margem, dentro do pericárdio: começa no óstio,
inclui o tronco da coronária esquerda e termina no ápice. O vaso tem 4 mm de diâmetro em toda a extensão. A margem é
menor no trecho horizontal, que é o tronco e o arco da DA, e maior na descida, onde o coração se move mais. Das câmaras
e dos grandes vasos (miocárdio, átrios, ventrículos, aorta e artéria pulmonar do MOOSE) o PRV só guarda uma borda de
1 voxel encostada no resto dele.

As câmaras são o mapa de rótulos do MOOSE clin_ct_cardiac (1 miocárdio, 2 átrio esquerdo, 3 átrio direito,
4 ventrículo esquerdo, 5 ventrículo direito, 6 aorta, 13 artéria pulmonar). A TC pode vir em qualquer orientação: o
cálculo corre em RAS e a máscara volta para a grade original. Método de referência: Braga, PRV_DA por regras
anatômicas sobre as câmaras do MOOSE, sem pesos treinados.

Uso: python da_sulco.py --tc ct.nii.gz --camaras MOOSE_cardiaco.nii.gz --pericardio pericardio_corrigido.nii.gz
       --saida <pasta> [--pontos trajeto.json] [--margem-mm 3] [--margem-horizontal-mm 2] [--sem-evidencia]
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np
from nibabel.affines import apply_affine
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from skimage.graph import MCP_Geometric

sys.path.insert(0, str(Path(__file__).resolve().parent))  # GUARDA: Python embarcado com ._pth ignora a pasta do script
from canonico import gravar_como_original, ler, mascara_ras, sha  # noqa: E402

REFERENCIA = "Braga, PRV_DA por regras anatômicas sobre as câmaras do MOOSE (sem pesos treinados)"
AUTOR_DO_METODO = "Dr. Henrique Braga"

MIO, AE, AD, VE, VD, AO, AP = 1, 2, 3, 4, 5, 6, 13
CAVIDADES = (AE, AD, VE, VD, AO, AP)
PROIBIDO = -1.0  # GUARDA: custo negativo é parede para o MCP_Geometric; um custo alto ainda deixaria atravessar a câmara
GRADE_MM = 1.5
PASSO_MM = 0.5


DIST_VD_AP = (3.0, 8.0)
DIST_MIO = (4.0, 8.0)
CUSTO_BASE = 0.5
PESO_DA_IMAGEM = 0.92
PESO_DA_ALTURA = 6.0
PESO_DA_BIFURCACAO = 1.5
PESO_DO_ARCO = 1.5
INCLINACAO_DO_FIM = 1.5
PAREDE = (2.0, 3.5)
ALTURA_DO_ARCO = 7.0
TRONCO_MAX_MM = 15.0
CENTRAR_MM = 3.0
PROFUNDIDADE_MIN = 3.0
AORTA_MAX_MM = 65.0

OSTIO_ANGULO = (100.0, 145.0)
OSTIO_AE = (3.0, 10.0)

BIF_VD_AP = (3.5, 6.5)
BIF_AE = (10.0, 16.0)
BIF_AO = (10.0, 18.0)
BIF_ALTURA = (1.0, 7.0)
CALCIO_HU = 130.0
FORCA_DO_TUBO_HU = 16.0
CASCA_MM = 4.0


def fora_da_faixa(x, faixa):
    return np.maximum(np.maximum(faixa[0] - x, x - faixa[1]), 0)


def edt(mascara, sp):
    """Distância em mm até a máscara; GUARDA: sem nenhum voxel na máscara, devolve infinito em vez de erro."""
    if not mascara.any():
        return np.full(mascara.shape, np.inf, np.float32)
    return ndi.distance_transform_edt(~mascara, sampling=sp).astype(np.float32)


def amostrar(vol, p):
    return ndi.map_coordinates(np.asarray(vol, np.float32), np.asarray(p, float).T, order=1, mode="nearest")


def comprimento(mm):
    return np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(mm, axis=0), axis=1))]


def reamostrar(mm, passo=PASSO_MM):
    s = comprimento(mm)
    q = np.linspace(0, s[-1], max(2, int(round(s[-1] / passo)) + 1))
    return np.stack([np.interp(q, s, mm[:, k]) for k in range(3)], 1)


def evidencia_do_vaso(hu, sp, solido, apendice, P):
    """De 0 a 1, quanto o ponto se parece com um vaso na gordura: um cordão mais denso que o entorno.

    Pede as duas coisas: densidade acima da média do que o cerca num raio de 5 mm e forma de tubo, com queda de
    densidade em duas direções. Parede de câmara, pericárdio e borda de pulmão caem só numa direção e ficam de fora.
    GUARDA: câmaras, apêndice e a borda de 1 voxel deles não entram na média; sem isso o volume parcial da borda imita
    um vaso em toda a superfície do coração. A calcificação conta mesmo encostada nos grandes vasos, desde que seja mais
    densa que o sangue vizinho."""
    fechado = ndi.binary_dilation(solido | apendice, iterations=1) | ~ndi.binary_erosion(P, iterations=1)
    w = (~fechado).astype(np.float32)
    v = np.clip(hu, -150, 250).astype(np.float32)

    def media(sigma):
        s = [sigma / x for x in sp]
        return ndi.gaussian_filter(v * w, s) / np.maximum(ndi.gaussian_filter(w, s), 1e-3)

    fundo = media(5.0)
    contraste = np.clip((media(0.9) - fundo - 10.0) / 40.0, 0, 1) * w
    onde = contraste > 0
    cheio = np.where(w > 0, v, np.where(P, fundo, -100.0))
    tubo = np.zeros(hu.shape, np.float32)
    for sigma in (1.5, 2.2):
        s = [sigma / x for x in sp]
        h = np.empty((int(onde.sum()), 3, 3), np.float32)
        for i in range(3):
            for j in range(i, 3):
                ordem = [0, 0, 0]
                ordem[i] += 1
                ordem[j] += 1
                h[:, i, j] = h[:, j, i] = (ndi.gaussian_filter(cheio, s, order=ordem)[onde] * sigma ** 2 / (sp[i] * sp[j]))
        tubo[onde] = np.maximum(tubo[onde], np.clip(-np.linalg.eigvalsh(h)[:, 1] / FORCA_DO_TUBO_HU, 0, 1))
    sangue = hu[solido]
    corte = max(CALCIO_HU, float(np.percentile(sangue, 90)) + 60.0) if sangue.size else CALCIO_HU
    calcio = (hu >= corte) & P & ~solido & ~apendice
    lab, n = ndi.label(calcio, np.ones((3, 3, 3)))
    if n:
        volume = ndi.sum(calcio, lab, range(1, n + 1)) * np.prod(sp)
        calcio = np.isin(lab, 1 + np.flatnonzero((volume >= 5) & (volume <= 2500)))
    return np.maximum(contraste * tubo, ndi.gaussian_filter(calcio.astype(np.float32), [0.8 / x for x in sp]).clip(0, 0.5) * 2)


def raiz_da_aorta(m, sp, topo_mio):
    """A aorta ascendente, da valva até o arco; None se o campo não a mostra."""
    q = m == AO
    q[:, :, topo_mio + int(round(25 / sp[2])) + 1:] = False
    lab, n = ndi.label(q)
    if not n:
        return None
    # GUARDA: a descendente às vezes passa mais perto do VE que a raiz, mas nunca perto das câmaras direitas
    dVE, dDir = edt(np.isin(m, (MIO, VE)), sp), edt(np.isin(m, (AD, VD)), sp)
    perto = dVE + dDir
    menor, volume = ndi.minimum(perto, lab, range(1, n + 1)), ndi.sum(q, lab, range(1, n + 1)) * np.prod(sp)
    menor = np.where(volume >= 500, menor, np.inf)
    k = int(np.argmin(menor))
    if not np.isfinite(menor[k]):
        return None
    raiz = so_a_ascendente(lab == k + 1, perto, sp)

    return raiz if dVE[raiz].min() <= 18.0 and dDir[raiz].min() <= 8.0 else None


def so_a_ascendente(aorta, perto, sp):
    """Segue a aorta corte a corte a partir da valva e para onde o arco começa.

    GUARDA: com o arco baixo, a descendente vem na mesma peça; o centro da raiz cairia entre as duas e nenhum óstio serviria."""
    p = np.unravel_index(np.argmin(np.where(aorta, perto, np.inf)), aorta.shape)
    saida = np.zeros(aorta.shape, bool)
    for passo in (1, -1):
        z, anterior = int(p[2]), None
        while 0 <= z < aorta.shape[2]:
            lab, _ = ndi.label(aorta[:, :, z])
            tocam = np.unique(lab[anterior]) if anterior is not None else lab[p[:2]]
            corte = np.isin(lab, tocam) & (lab > 0)
            if not corte.any() or (np.ptp(np.argwhere(corte), axis=0) * sp[:2]).max() > AORTA_MAX_MM:
                break
            saida[:, :, z] = anterior = corte
            z += passo
    return saida


def candidatos_ao_ostio(m, A, raiz, dAE, sp):
    """Pontos encostados na parede esquerda da raiz da aorta, no vão com o átrio esquerdo, e o custo de partir de cada um."""
    v = np.argwhere(A & (edt(raiz, sp) <= 3.0))
    if not len(v):
        return v, np.zeros(0)
    centro = np.full((m.shape[2], 2), np.nan)
    for z in np.flatnonzero(raiz.any(axis=(0, 1))):
        centro[z] = np.argwhere(raiz[:, :, z]).mean(0)
    # GUARDA: em RAS, x cresce para a direita do paciente; 0° é anterior, 90° é a esquerda
    ang = np.degrees(np.arctan2(-(v[:, 0] - centro[v[:, 2], 0]) * sp[0], (v[:, 1] - centro[v[:, 2], 1]) * sp[1]))
    a, b = fora_da_faixa(ang, OSTIO_ANGULO), fora_da_faixa(dAE[tuple(v.T)], OSTIO_AE)
    bons = np.isfinite(ang) & (a <= 25) & (b <= 8)
    return v[bons], a[bons] / 5.0 + b[bons] / 2.0


def candidatos_a_bifurcacao(m, A, raiz, dAE, dDir, topo_mio, sp):
    """Onde o tronco se divide e a DA começa: atrás do tronco pulmonar, entre ele e o átrio esquerdo, pouco acima do
    miocárdio. Devolve os pontos e o custo de cada um por se afastar do lugar esperado."""
    dAO = edt(raiz, sp)
    ap = np.flatnonzero((m == AP).any(axis=(0, 1)))
    nivel = float(np.mean([topo_mio, ap[0]])) if len(ap) and abs(ap[0] - topo_mio) * sp[2] <= 25 else float(topo_mio)
    v = np.argwhere(A & (dDir <= 10) & (dAE >= 5) & (dAE <= 22) & (dAO >= 6) & (dAO <= 24))
    if not len(v):
        return v, np.zeros(0)
    t = tuple(v.T)
    fora = [fora_da_faixa(dDir[t], BIF_VD_AP) / 1.5, fora_da_faixa(dAE[t], BIF_AE) / 3.0, fora_da_faixa(dAO[t], BIF_AO) / 3.0,
            fora_da_faixa((v[:, 2] - nivel) * sp[2], BIF_ALTURA) / 4.0]
    return v, PESO_DA_BIFURCACAO * sum(q ** 2 for q in fora)


def frente_do_septo(m, sp):
    """Distância em mm ao plano do septo, positiva do lado do sulco anterior e negativa do lado do posterior."""
    ve, vd = np.argwhere(np.isin(m, (MIO, VE))), np.argwhere(m == VD)
    if not len(ve) or not len(vd):
        return np.zeros((1, 1, 1), np.float32)
    cve, cvd = ve.mean(0) * sp, vd.mean(0) * sp
    ae = m == AE
    base = np.argwhere(ae).mean(0) * sp if ae.any() else ve[ve[:, 2] >= np.percentile(ve[:, 2], 90)].mean(0) * sp
    n = np.cross(cve - base, cvd - cve)
    n = n / max(np.linalg.norm(n), 1e-6)
    n = n if n[1] + n[2] > 0 else -n
    g = np.meshgrid(*[np.arange(k) * e for k, e in zip(m.shape, sp)], indexing="ij", sparse=True)
    return (sum((q - c) * k for q, c, k in zip(g, (cve + cvd) / 2, n))).astype(np.float32)


def fim_do_sulco(m, A, dLV, dVD, sp):
    """A incisura do ápice: o ponto do sulco mais avançado no eixo que vai da valva mitral ao ápice, com uma inclinação
    para baixo, porque a DA termina contornando o ápice pela face inferior."""
    mio = np.isin(m, (MIO, VE))
    ae = m == AE
    v = np.argwhere(mio)
    if ae.any() and (ndi.binary_dilation(ae, iterations=2) & mio).any():
        valva = np.argwhere(ndi.binary_dilation(ae, iterations=2) & mio).mean(0)
    else:
        z = v[:, 2]
        valva = v[z >= np.percentile(z, 90)].mean(0)
    eixo = (v[np.argmax(np.linalg.norm((v - valva) * sp, axis=1))] - valva) * sp
    eixo = eixo / np.linalg.norm(eixo) + np.array([0, 0, -INCLINACAO_DO_FIM])
    for folga in (4.0, 6.0, 9.0):
        g = np.argwhere(A & (dLV <= folga) & (dVD <= folga))
        if len(g):
            return tuple(int(x) for x in g[np.argmax(((g - valva) * sp) @ eixo)])
    return None


def frente_do_vd(m):
    """À direita e à frente do centro do VD, corte a corte: a parede livre dele, por onde a DA nunca passa."""
    onde, centro = np.zeros(m.shape, bool), None
    x, y = np.ogrid[:m.shape[0], :m.shape[1]]
    for z in range(m.shape[2]):
        v = np.argwhere(m[:, :, z] == VD)
        centro = v.mean(0) if len(v) else centro
        if centro is not None:
            onde[:, :, z] = (x > centro[0]) & (y > centro[1])
    return onde


def campo_de_custo(m, A, P, apendice, ev, dLV, dDir, topo_mio, raiz, sp):
    """Custo por mm de caminho: baixo no corredor da DA, alto fora dele, proibido dentro das câmaras."""
    solido = np.isin(m, (MIO,) + CAVIDADES)
    dSol, prof = edt(solido, sp), edt(~P, sp)
    acima = np.clip((np.arange(m.shape[2]) - topo_mio) * sp[2] / 12.0 + 1.25, 0, 1)[None, None, :]
    limite = DIST_MIO[0] + (DIST_MIO[1] - DIST_MIO[0]) * acima
    borda = (np.maximum(PROFUNDIDADE_MIN - prof, 0) / 1.5) ** 2 + (np.maximum(2.0 - dSol, 0) / 1.0) ** 2 \
        + (np.maximum(PAREDE[0] + (PAREDE[1] - PAREDE[0]) * acima - dDir, 0) / 1.0) ** 2
    comum = borda + 3.0 * apendice
    # GUARDA: atrás do plano do septo corre o sulco posterior; sem isto o caminho pode descer por ele
    atras = (np.maximum(-5.0 - frente_do_septo(m, sp), 0) / 4.0) ** 2
    da = CUSTO_BASE + np.minimum((fora_da_faixa(dDir, DIST_VD_AP) / 3.0) ** 2, 25.0) \
        + np.minimum((np.maximum(dLV - limite, 0) / PESO_DA_ALTURA) ** 2, 1.5)
    alto = ALTURA_DO_ARCO * acima * np.clip((prof - 8.0) / 4.0, 0, 1)
    da = da + PESO_DO_ARCO * (np.maximum(alto - dLV, 0) / 2.0) ** 2
    # GUARDA: a imagem barateia o corredor, nunca a borda; senão a linha corre pelo pericárdio ou pela parede da câmara
    brilho = 1.0 if ev is None else 1.0 - PESO_DA_IMAGEM * ev
    da, tronco = da * brilho + comum + np.minimum(atras, 25.0), 2 * CUSTO_BASE * brilho + comum
    perto = edt(raiz, sp) <= 30.0 if raiz is not None else A
    return [np.where(onde, c, PROIBIDO).astype(np.float64) for c, onde in ((da, A), (tronco, A & perto))]


def ligar(custo, a, b, sp):
    """Caminho de custo mínimo entre dois pontos; None se não há passagem."""
    mcp = MCP_Geometric(custo, sampling=tuple(sp))
    c, _ = mcp.find_costs([tuple(int(x) for x in a)], [tuple(int(x) for x in b)])
    return np.array(mcp.traceback(tuple(int(x) for x in b)), float) if np.isfinite(c[tuple(int(x) for x in b)]) else None


def ligar_tudo(custo_da, custo_tronco, fim, ostio, custo_ostio, bif, custo_bif, sp):
    """Óstio, bifurcação e ápice num caminho só: a bifurcação é a que deixa a soma dos dois trechos mais barata."""
    descida = MCP_Geometric(custo_da, sampling=tuple(sp))
    ate_o_fim, _ = descida.find_costs([tuple(int(x) for x in fim)])
    tronco = MCP_Geometric(custo_tronco, sampling=tuple(sp))
    do_ostio, _ = tronco.find_costs([tuple(int(x) for x in p) for p in ostio[custo_ostio <= max(1.0, custo_ostio.min())]])
    t = tuple(bif.T)
    total = ate_o_fim[t] + do_ostio[t] + custo_bif
    k = int(np.argmin(total))
    if not np.isfinite(total[k]):
        return None, None
    b = tuple(int(x) for x in bif[k])
    return np.array(tronco.traceback(b), float), np.array(descida.traceback(b), float)[::-1]


def suavizar(vox, sp, A, sigma_mm=4.0):
    """Tira os degraus da grade e os ganchos, devolvendo ao espaço permitido o que a suavização empurrar para fora."""
    _, ind = ndi.distance_transform_edt(~A, sampling=sp, return_indices=True)
    mm = reamostrar(vox * sp)
    for sigma in (sigma_mm, sigma_mm / 2, sigma_mm / 2):
        n = min(int(4 * sigma / PASSO_MM), len(mm) - 1)
        # GUARDA: a ponta espelhada segura o começo e o fim no lugar; sem ela, a linha encolhe a cada passada
        q = np.vstack([2 * mm[0] - mm[n:0:-1], mm, 2 * mm[-1] - mm[-2:-n - 2:-1]])
        mm = reamostrar(ndi.gaussian_filter1d(q, sigma / PASSO_MM, axis=0)[n:len(q) - n])
        c = np.clip(np.round(mm / sp).astype(int), 0, np.array(A.shape) - 1)
        fora = ~A[tuple(c.T)]
        if not fora.any():
            break
        mm[fora] = np.stack([i[tuple(c[fora].T)] for i in ind], 1) * sp
    return reamostrar(ndi.gaussian_filter1d(mm, 1.5 / PASSO_MM, axis=0, mode="nearest"))


def centrar(mm, ev, sp, A, passadas=2):
    """Leva a linha ao centro do vaso onde ele aparece na imagem; onde não aparece, ela fica como está."""
    if ev is None or CENTRAR_MM <= 0 or len(mm) < 5:
        return mm
    e = np.arange(-CENTRAR_MM, CENTRAR_MM + 0.1, 0.75)
    bola = np.stack(np.meshgrid(e, e, e, indexing="ij"), -1).reshape(-1, 3)
    bola = bola[np.linalg.norm(bola, axis=1) <= CENTRAR_MM]
    for _ in range(passadas):
        t = np.gradient(ndi.gaussian_filter1d(mm, 2 / PASSO_MM, axis=0, mode="nearest"), axis=0)
        t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-6)
        w = amostrar(ev, ((mm[:, None] + bola[None]) / sp).reshape(-1, 3)).reshape(len(mm), -1) ** 2
        d = (w @ bola) / (w.sum(1, keepdims=True) + 0.05 * len(bola))  # GUARDA: a parcela fixa impede que ruído fraco puxe a linha
        d -= np.sum(d * t, 1, keepdims=True) * t
        d = ndi.gaussian_filter1d(d, 2 / PASSO_MM, axis=0, mode="nearest")
        novo = mm + d
        c = np.clip(np.round(novo / sp).astype(int), 0, np.array(A.shape) - 1)
        mm = np.where(A[tuple(c.T)][:, None], novo, mm)
    return reamostrar(ndi.gaussian_filter1d(mm, 1.5 / PASSO_MM, axis=0, mode="nearest"))


def inicio_da_descida(mm, inclinacao=0.6):
    """Onde o arco horizontal acaba e a descida pelo sulco começa: a quebra de inclinação da linha.

    GUARDA: vale o trecho inteiro, não o primeiro declive; uma ondulação logo depois da bifurcação encerraria o arco cedo
    demais. A busca para em 60% da linha, porque perto do ápice ela volta a ficar horizontal."""
    if len(mm) < 5:
        return 0.0
    z = ndi.gaussian_filter1d(mm[:, 2], 2 / PASSO_MM, mode="nearest")
    saldo = (z[0] - z) - inclinacao * comprimento(mm)
    return float(np.argmin(saldo[:max(2, int(0.6 * len(mm)))]) * PASSO_MM)


def curvatura(mm, meia_mm=5.0):
    """Maior mudança de direção, em graus, entre os 5 mm antes e os 5 mm depois de um ponto."""
    n = int(meia_mm / PASSO_MM)
    if len(mm) <= 2 * n:
        return 0.0
    a, b = mm[n:-n] - mm[:-2 * n], mm[2 * n:] - mm[n:-n]
    c = np.sum(a * b, 1) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-6)
    return float(np.degrees(np.arccos(np.clip(c, -1, 1))).max())


def prv(mm, sp, forma, raios, margens, s_desce, solido, envelope, borda=1, tapado=False):
    """Tubo ao longo da linha, no pericárdio, sem o sólido cardíaco além de uma borda de `borda` voxels.

    raios: vaso nos terços proximal, médio e distal. margens: (horizontal, descida); a troca acontece em `s_desce` mm de
    linha, numa rampa de 10 mm, para o tubo não ter degrau. Com o sulco `tapado`, a linha corre na borda das câmaras, e ali
    entra o vaso inteiro, sem a margem."""
    s = comprimento(mm)
    vaso = np.interp(s / s[-1], [0, 0.33, 0.66, 1.0], [raios[0], *raios])
    margem = np.interp(s, [s_desce - 5.0, s_desce + 5.0], margens) if s_desce > 0 else np.full(len(s), margens[1])
    raio_s = vaso + margem
    v = np.argwhere(envelope)
    lo, hi = mm.min(0) - raio_s.max() - 2, mm.max(0) + raio_s.max() + 2
    v = v[np.all((v * sp >= lo) & (v * sp <= hi), axis=1)]
    d, k = cKDTree(mm).query(v * sp, workers=1)
    tubo = np.zeros(forma, bool)
    tubo[tuple(v[d <= raio_s[k]].T)] = True
    linha = np.zeros(forma, bool)
    fina = reamostrar(mm, float(min(sp)) / 3)
    linha[tuple(np.clip(np.round(fina / sp).astype(int), 0, np.array(forma) - 1).T)] = True
    linha &= envelope
    fora = (tubo & ~solido) | linha
    if tapado:
        # GUARDA: sem isto o PRV vira um fio de 1 voxel onde as câmaras encostam no pericárdio
        fora |= tubo & (edt(linha & solido, sp) <= max(raios))
    saida = fora
    if borda > 0:
        # GUARDA: vizinhança de face (6), para a borda ter 1 voxel de espessura e não √3 na diagonal
        saida = fora | (tubo & solido & ndi.binary_dilation(fora, ndi.generate_binary_structure(3, 1), iterations=borda))
    lab, n = ndi.label(saida, np.ones((3, 3, 3)))
    if n > 1:
        saida = lab == (int(np.argmax(ndi.sum(saida, lab, range(1, n + 1)))) + 1)
    return saida


def tracar(hu, m, P, apendice, sp, usar_ev=True, manuais=None):
    """Linha da DA e do tronco em mm (índice de voxel × espaçamento), na grade de trabalho. Devolve (tronco, da, ficha)."""
    solido = np.isin(m, (MIO,) + CAVIDADES)
    A = P & ~solido
    ev = evidencia_do_vaso(hu, sp, solido, apendice, P) if usar_ev else None
    dLV, dDir = edt(np.isin(m, (MIO, VE)), sp), edt(np.isin(m, (VD, AP)), sp)
    topo_mio = int(np.flatnonzero((m == MIO).any(axis=(0, 1)))[-1]) if (m == MIO).any() else m.shape[2] - 1
    raiz = raiz_da_aorta(m, sp, topo_mio)
    custo, custo_tronco = campo_de_custo(m, A, P, apendice, ev, dLV, dDir, topo_mio, raiz, sp)
    if manuais is not None:
        _, ind = ndi.distance_transform_edt(~A, sampling=sp, return_indices=True)
        c = np.clip(np.round(manuais).astype(int), 0, np.array(A.shape) - 1)
        guia = np.stack([i[tuple(c.T)] for i in ind], 1)
        partes = [ligar(custo, a, b, sp) for a, b in zip(guia[:-1], guia[1:]) if tuple(a) != tuple(b)]
        if not partes or any(p is None for p in partes):
            raise SystemExit("Os pontos desenhados não se ligam por dentro do pericárdio.")
        bruto = np.vstack([partes[0]] + [p[1:] for p in partes[1:]])
        return None, suavizar(bruto, sp, A, 2.5), dict(origem="pontos desenhados à mão")
    if not (m == MIO).any() or not (m == VD).any():
        raise SystemExit("Miocárdio ou ventrículo direito não encontrado: confira as câmaras.")
    dVD = edt(m == VD, sp)
    fim = fim_do_sulco(m, A, dLV, dVD, sp)
    if fim is None:
        raise SystemExit("Sulco anterior não encontrado: confira as câmaras.")
    ostio = bif = ()
    if raiz is not None and (m == AE).any():
        dAE = edt(m == AE, sp)
        ostio, c_ostio = candidatos_ao_ostio(m, A, raiz, dAE, sp)
        bif, c_bif = candidatos_a_bifurcacao(m, A, raiz, dAE, dDir, topo_mio, sp)
    com_tronco, frente = len(ostio) > 0 and len(bif) > 0, frente_do_vd(m)
    for tapado in (False, True):
        if tapado:
            # GUARDA: câmara encostada no pericárdio tapa o sulco, e o caminho livre que sobra dá a volta pela frente do VD, ou
            # não há caminho. A borda das câmaras vira passagem e a frente do VD fica proibida
            A = (A | (P & np.isin(m, (MIO, VD, AP)) & (edt(~P, sp) <= CASCA_MM))) & ~frente
            custo, custo_tronco = campo_de_custo(m, A, P, apendice, ev, dLV, dDir, topo_mio, raiz, sp)
        tronco = da = None
        if com_tronco:
            tronco, da = ligar_tudo(custo, custo_tronco, fim, ostio, c_ostio, bif, c_bif, sp)
        if da is None and (tapado or not com_tronco):
            # GUARDA: sem a raiz da aorta ou o átrio no campo, a linha começa no alto do sulco; a ficha avisa que falta o arco
            alto = np.argwhere(A & (dLV <= 6) & (dVD <= 8))
            alto = alto[np.argmin(custo[tuple(alto.T)] - alto[:, 2] * sp[2])] if len(alto) else None
            da = ligar(custo, alto, fim, sp) if alto is not None else None
        if da is not None and not frente[tuple(da.astype(int).T)].any():
            break
    if da is None:
        raise SystemExit("Não há caminho contínuo pelo sulco anterior: confira as câmaras e o pericárdio.")
    if tronco is None:
        return None, centrar(suavizar(da, sp, A), ev, sp, A), dict(
            origem="alto do sulco; falta o arco proximal, porque a raiz da aorta não está no campo", evidencia=ev, tapado=tapado)
    mm = centrar(suavizar(np.vstack([tronco, da[1:]]), sp, A), ev, sp, A)
    k = min(int(np.argmin(np.linalg.norm(mm - da[0] * sp, axis=1))), int(round(TRONCO_MAX_MM / PASSO_MM)))
    return mm[:k + 1], mm[k:], dict(origem="óstio da coronária esquerda, na raiz da aorta", evidencia=ev, tapado=tapado)


def em_sequencia(p, sp):
    """Pontos soltos na ordem do vaso, do ápice para o óstio e de volta. GUARDA: ordenar por corte embaralha o arco, que
    sobe e desce dentro dos mesmos cortes."""
    resto, ordem = [q for q in p], []
    atual = min(range(len(resto)), key=lambda i: resto[i][2])
    while resto:
        ordem.append(resto.pop(atual))
        if resto:
            atual = int(np.argmin([np.linalg.norm((q - ordem[-1]) * sp) for q in resto]))
    return np.array(ordem[::-1])


def main(a):
    ct0, ct = ler(a.tc)
    sp = np.asarray(ct.header.get_zooms()[:3], float)
    m_total = mascara_ras(a.camaras, ct0, "As câmaras").astype(np.int16)
    peri_total = mascara_ras(a.pericardio, ct0, "O pericárdio") > 0
    if not peri_total.any():
        raise SystemExit("O pericárdio está vazio.")
    mg = np.ceil(15 / sp).astype(int)
    caixa = []
    for d in range(3):
        ix = np.flatnonzero(peri_total.any(axis=tuple(i for i in range(3) if i != d)))
        caixa.append(slice(max(int(ix[0]) - mg[d], 0), min(int(ix[-1]) + mg[d] + 1, peri_total.shape[d])))
    caixa = tuple(caixa)
    o = np.array([c.start for c in caixa])
    hu = np.asarray(ct.dataobj)[caixa].astype(np.float32)
    m, P = m_total[caixa], peri_total[caixa]
    apendice = (mascara_ras(a.apendice, ct0, "O apêndice")[caixa] > 0) if a.apendice else np.zeros(m.shape, bool)
    solido = np.isin(m, (MIO,) + CAVIDADES)

    # GUARDA: o traçado corre numa grade isotrópica; na nativa, corte grosso muda o custo e a suavização de um caso para outro
    f = sp / GRADE_MM
    forma_iso = np.maximum(np.round(np.array(m.shape) * f).astype(int), 2)
    f = forma_iso / np.array(m.shape)
    sp_iso = sp / f

    def iso(vol, ordem):
        if np.allclose(f, 1.0):
            return vol
        return ndi.affine_transform(vol, np.diag(1 / f), offset=0.5 / f - 0.5, output_shape=tuple(forma_iso), order=ordem, mode="nearest")

    para_nativo = lambda mm: (mm / sp_iso + 0.5) / f - 0.5
    manuais = None
    if a.pontos:
        p = np.array([q[:3] for q in json.loads(Path(a.pontos).read_text(encoding="utf-8"))["pontos"]], float)
        manuais = (em_sequencia(p, sp) - o + 0.5) * f - 0.5
    tronco, da, info = tracar(iso(hu, 1), iso(m, 0), iso(P.astype(np.uint8), 0) > 0, iso(apendice.astype(np.uint8), 0) > 0,
                              sp_iso, not a.sem_evidencia, manuais)
    ev, tapado = info.pop("evidencia", None), info.pop("tapado", False)

    linha = da if tronco is None else np.vstack([tronco, da[1:]])
    bifurcacao = float(comprimento(para_nativo(tronco) * sp)[-1]) if tronco is not None else 0.0
    em_ev = float(np.mean(amostrar(ev, linha / sp_iso) >= 0.3)) if ev is not None else 0.0
    vox = para_nativo(linha)
    mm = vox * sp
    s = comprimento(mm)
    # GUARDA: a descida é procurada só na DA; o tronco inteiro fica no trecho horizontal
    s_desce = bifurcacao + inicio_da_descida(para_nativo(da) * sp)
    raios = (a.raio_proximal, a.raio_medio, a.raio_distal)
    trechos = dict(origem=info["origem"], bifurcacao_mm=round(bifurcacao, 1), sulco_tapado=tapado,
                   horizontal=dict(ate_mm=round(s_desce, 1), margem_mm=a.margem_horizontal_mm,
                                   descida_margem_mm=a.margem_mm, rampa_mm=10.0))
    saida_local = prv(mm, sp, m.shape, raios, (a.margem_horizontal_mm, a.margem_mm), s_desce, solido, P,
                      a.borda_camaras_voxels, tapado)
    cheio = np.zeros(m_total.shape, np.uint8)
    cheio[caixa] = saida_local.astype(np.uint8)
    destino = a.saida / a.arquivo
    gravar_como_original(cheio, ct0, destino)
    zs_prv = np.flatnonzero(cheio.any(axis=(0, 1)))
    lacunas = [int(z) for z in range(zs_prv[0], zs_prv[-1] + 1) if not cheio[:, :, z].any()]
    ncomp = int(ndi.label(cheio, np.ones((3, 3, 3)))[1])
    linha_dentro = float(np.mean(ndi.map_coordinates(saida_local.astype(np.float32), vox.T, order=0) > 0))
    tortuosidade = float(s[-1] / max(np.linalg.norm(mm[-1] - mm[0]), 1e-6))
    (a.saida / "linha_central.json").write_text(json.dumps(dict(
        grade="linha: índices de voxel da TC virada para RAS canônico; linha_mm: coordenadas do mundo (RAS, mm); a linha "
              "vai do óstio ao ápice, com o tronco da coronária esquerda até bifurcacao_mm",
        passo_mm_aprox=PASSO_MM, comprimento_mm=round(float(s[-1]), 1), trechos=trechos,
        linha=(vox + o).round(2).tolist(),
        linha_mm=apply_affine(ct.affine, vox + o).round(2).tolist()), ensure_ascii=False), encoding="utf-8")
    ficha = dict(
        estrutura="PRV_DA", status="rascunho", ponto_de_partida="vazio", gerado_em=datetime.now().isoformat(timespec="seconds"),
        autoria=dict(desenho=a.autoria, revisao_medica="pendente", **({"coautoria": a.coautoria} if a.coautoria else {})),
        referencia=REFERENCIA, autor_do_metodo=AUTOR_DO_METODO,
        metodo=dict(
            linha="um caminho contínuo de custo mínimo do óstio, na parede esquerda da raiz da aorta, à incisura do ápice: "
                  "arco por trás e pela esquerda do tronco pulmonar, logo acima do miocárdio do VE, e descida pelo sulco "
                  "interventricular anterior", evidencia_de_imagem=not a.sem_evidencia, trechos=trechos,
            custo="menor no corredor da artéria: de %.0f a %.0f mm do VD e da artéria pulmonar e até %.0f mm do miocárdio do "
                  "VE; onde a imagem mostra o vaso, até %.0f%% menor, e a linha vai ao centro dele; proibido fora do "
                  "pericárdio, no miocárdio e nas cavidades" % (*DIST_VD_AP, DIST_MIO[0], 100 * PESO_DA_IMAGEM),
            envelope=f"pericárdio corrigido ({a.pericardio.name})",
            prv=f"raio do vaso {raios[0]}/{raios[1]}/{raios[2]} mm (terços proximal, médio, distal) + margem "
                f"{a.margem_horizontal_mm} mm no trecho horizontal (até {s_desce:.0f} mm de linha) e {a.margem_mm} mm na "
                f"descida; " + ("começa no óstio e inclui o tronco da coronária esquerda" if tronco is not None else
                                "a linha não tem o tronco da coronária esquerda") +
                f"; das câmaras, aorta e artéria pulmonar só uma borda de {a.borda_camaras_voxels} voxel; "
                f"dentro do pericárdio",
            script=Path(__file__).name, sha256_script=sha(__file__)),
        comprimento_mm=round(float(s[-1]), 1), arco_horizontal_mm=round(s_desce, 1), tortuosidade=round(tortuosidade, 2),
        tronco_mm=round(bifurcacao, 1),
        curva_mais_fechada_graus=round(curvatura(reamostrar(mm)), 0), linha_dentro_do_prv=round(linha_dentro, 3),
        fracao_da_linha_sobre_evidencia=round(em_ev, 3),
        voxels=int(cheio.sum()), volume_ml=round(float(cheio.sum() * np.prod(sp) / 1000), 2),
        cortes=[int(zs_prv[0]), int(zs_prv[-1])], lacunas_axiais=lacunas, componentes=ncomp,
        tc=a.tc.name, sha256_tc=sha(a.tc), camaras=a.camaras.name, sha256_camaras=sha(a.camaras),
        pericardio=a.pericardio.name, sha256_pericardio=sha(a.pericardio), arquivo=destino.name, sha256=sha(destino),
        aviso="Rascunho de IA sujeito a revisão médica. Não usar em decisão clínica.")
    (a.saida / "ficha_prv.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: ficha[k] for k in ("comprimento_mm", "arco_horizontal_mm", "tortuosidade", "curva_mais_fechada_graus",
                                            "linha_dentro_do_prv", "volume_ml", "cortes", "lacunas_axiais", "componentes",
                                            "fracao_da_linha_sobre_evidencia")} | {"trechos": trechos}, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tc", type=Path, required=True)
    ap.add_argument("--camaras", type=Path, required=True)
    ap.add_argument("--pericardio", type=Path, required=True)
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--pontos", type=Path, help="JSON com 'pontos' [[x,y,z],...] desenhados à mão, em índices da TC em RAS")
    ap.add_argument("--margem-mm", type=float, default=3.0, help="margem na descida, no sulco interventricular")
    ap.add_argument("--margem-horizontal-mm", type=float, default=2.0, help="margem no tronco e no arco horizontal, antes de descer")
    ap.add_argument("--borda-camaras-voxels", type=int, default=1, help="quanto do sólido cardíaco o PRV pode guardar")
    ap.add_argument("--raio-proximal", type=float, default=2.0, help="raio do vaso; o padrão é igual em toda a extensão")
    ap.add_argument("--raio-medio", type=float, default=2.0)
    ap.add_argument("--raio-distal", type=float, default=2.0)
    ap.add_argument("--apendice", type=Path, help="máscara do apêndice atrial esquerdo (TotalSegmentator), que a linha contorna")
    ap.add_argument("--arquivo", default="PRV_DA_rascunho.nii.gz", help="nome da máscara gravada na pasta de saída")
    ap.add_argument("--autoria", default="da_sulco.py, traçado automático", help="quem desenhou o rascunho")
    ap.add_argument("--coautoria", help="coautores do rascunho, se houver")
    ap.add_argument("--sem-evidencia", action="store_true", help="só anatomia, como numa TC em que o vaso não aparece")
    main(ap.parse_args())
