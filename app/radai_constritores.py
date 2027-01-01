"""Parede da faringe ligada, do alto do constritor superior ao fim do inferior.

Os três constritores são uma lâmina só, atrás da luz da faringe. Onde o ar encosta na coluna, e na passagem de um músculo para
o outro, a rede perde o meio dela, e o corte fica com um lado solto do outro. Só o trecho que falta é acrescentado: a faixa
entre as partes, no tecido entre a luz e a coluna, com a espessura do músculo nos cortes vizinhos. A parede do corte bom não
muda. O limite entre dois músculos é um plano axial, como nos atlas: cada corte é de um só, e o contorno dele sai inteiro. Se a
rede não os entrega empilhados, cada parte fica com o nome que ela deu.

Nenhum peso treinado aqui. Medidas em mm. Saída: rascunho para revisão médica.
"""
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from skimage.graph import MCP_Geometric

import radai_geom

PARTES = ("pharyngeal_constrictor_superior", "pharyngeal_constrictor_middle", "pharyngeal_constrictor_inferior")
ESPESSURA_MM = (2.0, 4.0)
TECIDO_HU = (-200.0, 250.0)
DESVIO_MM = 6.0
VAO_MM = 15.0
FOLGA_MM = 15.0
VIZINHOS = np.ones((3, 3))
VERTEBRAS = tuple("vertebrae_C%d" % i for i in range(1, 8))
DA_BASE = ("trachea", "esophagus", "thyroid_gland", "common_carotid_artery_left", "common_carotid_artery_right")
NUNCA = DA_BASE + ("internal_carotid_artery_left", "internal_carotid_artery_right", "larynx_air", "cricoid_cartilage",
                   "thyroid_cartilage", "arytenoid_cartilage", "glottis", "supraglottis", "hyoid")


def consulta(nome):
    """O que a ligação lê na série, mesmo quando ninguém pediu a entrega; vazio para quem não é constritor."""
    # GUARDA: só os três músculos e a rede de base. A cartilagem e a carótida interna fariam rodar outra rede; só são lidas se já existem.
    return PARTES + DA_BASE + VERTEBRAS if nome in PARTES else ()


def _campo(m, sp):
    """Distância à borda, positiva dentro."""
    return ndi.distance_transform_edt(m, sampling=sp) - ndi.distance_transform_edt(~m, sampling=sp)


def _espessura(m, sp):
    """Numa faixa, a distância média até a borda é um quarto da largura, fora o meio pixel da borda."""
    return 4 * float(ndi.distance_transform_edt(np.pad(m, 1), sampling=sp)[1:-1, 1:-1][m].mean()) - 2 * min(sp)


def _ligar(corte, molde, livre, espessura, sp):
    """O corte com as partes ligadas pelo tecido livre, junto do molde. Parte sem passagem fica solta."""
    corte = corte.copy()
    custo = np.where(livre | corte, 1 + np.maximum(0, espessura / 2 - molde), np.inf)
    while True:
        lab, n = ndi.label(corte, VIZINHOS)
        if n < 2:
            return corte
        maior = lab == 1 + int(np.bincount(lab.ravel())[1:].argmax())
        busca = MCP_Geometric(custo, sampling=sp)
        total = np.where(corte & ~maior, busca.find_costs(np.argwhere(maior))[0], np.inf)
        fim = np.unravel_index(int(total.argmin()), total.shape)
        if not np.isfinite(total[fim]):
            return corte
        linha = np.array(busca.traceback(fim))
        passos = linha * np.asarray(sp)
        vao = float(np.hypot(*np.diff(passos, axis=0).T).sum()) - min(sp)
        # GUARDA: a faixa acompanha o caminho alisado. A escada de pixels dele sairia no contorno.
        eixo = ndi.uniform_filter1d(np.repeat(passos, 3, axis=0), 15, axis=0, mode="nearest")
        novo = livre & ~corte
        onde = np.argwhere(novo) * sp
        da_linha, i = cKDTree(passos).query(onde)
        # GUARDA: além das pontas do caminho já é o músculo da rede; sem este limite a faixa o engrossa e falta no meio do vão.
        entre = (i > 0) & (i < len(linha) - 1) | (da_linha <= espessura / 2)
        longe = np.full(corte.shape, np.inf)
        longe[novo] = np.where(entre, cKDTree(eixo).query(onde)[0], np.inf)
        faixa = radai_geom._n_maiores(np.minimum(molde, 0) - longe, round(vao * espessura / (sp[0] * sp[1]))) & (longe <= espessura)
        passa = np.zeros_like(corte)
        passa[tuple(linha.T)] = True
        corte |= ndi.binary_propagation(passa, mask=corte | passa | faixa)
        corte |= ndi.binary_closing(corte, VIZINHOS) & livre


def _donos(areas):
    """De qual dos três músculos é cada corte, de cima para baixo: os dois planos axiais que mais respeitam a rede."""
    s, m, i = np.cumsum(np.pad(areas, ((0, 0), (1, 0))), axis=1)
    fica = np.where(np.tri(len(s), k=-1, dtype=bool), -np.inf, (s - m)[:, None] + (m - i))
    a, b = np.unravel_index(int(fica.argmax()), fica.shape)
    return np.repeat([0, 1, 2], [a, b - a, len(s) - 1 - b])


def completar(parede, livre, sp):
    """Liga cada corte da parede. Devolve a parede, os mm de parede estimados em cada corte com vão e os que ficaram abertos."""
    cheio = parede.sum((1, 2)) * sp[1] * sp[2] >= ESPESSURA_MM[0] ** 2
    cheios = np.flatnonzero(cheio)
    bons = np.array([z for z in cheios if ndi.label(parede[z], VIZINHOS)[1] == 1])
    if not len(bons):
        return parede, {}, list(cheios)
    nova = parede.copy()
    # GUARDA: o pixel solto além do primeiro ou do último corte com parede é sobra da rede; sem isto ele vira um corte a completar.
    nova[:cheios[0]] = nova[cheios[-1] + 1:] = False
    vaos, abertos = {}, []
    for z in range(cheios[0], cheios[-1] + 1):
        if z in bons:
            continue
        perto = [int(v) for v in (*bons[bons < z][-1:], *bons[bons > z][:1])]
        campos = [_campo(parede[v], sp[1:]) for v in perto]
        f = (z - perto[0]) / (perto[-1] - perto[0]) if len(perto) == 2 else 0
        molde = (1 - f) * campos[0] + f * campos[-1]
        espessura = float(np.clip(np.mean([_espessura(parede[v], sp[1:]) for v in perto]), *ESPESSURA_MM))
        aqui = livre[z] & (molde > -DESVIO_MM)
        corte = nova[z]
        if not cheio[z] and (perto[-1] - perto[0]) * sp[0] <= VAO_MM:
            pixels = round(np.mean([parede[v].sum() for v in perto]))
            corte = corte | radai_geom._n_maiores(np.where(aqui, molde, -np.inf), pixels) & aqui
        nova[z] = _ligar(corte, molde, aqui, espessura, sp[1:])
        novos = int((nova[z] & ~parede[z]).sum())
        if ndi.label(nova[z], VIZINHOS)[1] == 1 and (novos or cheio[z]):
            vaos[z] = novos * sp[1] * sp[2] / espessura
        else:
            abertos.append(z)
    return nova, vaos, abertos


def na_serie(masks, grade, hu, achar=None, log=None):
    """Liga, no lugar, a parede dos constritores da série. Devolve a observação de cada estrutura completada."""
    nome = achar or (lambda k: k if k in masks else None)
    partes = list(map(nome, PARTES))
    if grade.eixo_sinal("sup")[0] != 0:
        return {}
    sp = tuple(float(v) for v in grade.spacing)
    cx = radai_geom._caixa_comum([masks[k] for k in partes if k in masks],
                                 [0] + [int(np.ceil(FOLGA_MM / v)) for v in sp[1:]])
    if cx is None:
        return {}
    ar, osso = hu[cx] <= TECIDO_HU[0], hu[cx] >= TECIDO_HU[1]

    def ler(k):
        return np.array(masks[k][cx], dtype=bool) if k in masks else np.zeros(ar.shape, dtype=bool)

    antes = [ler(k) for k in partes]
    parede = np.logical_or.reduce(antes)
    for k in map(nome, VERTEBRAS):
        osso |= ler(k)
    # GUARDA: osso não encosta na luz. A parede clara pela deglutição, ou apertada num osteófito, sai com rótulo de vértebra.
    livre = ~ar & (~osso | (ndi.distance_transform_edt(~ar, sampling=sp) <= ESPESSURA_MM[0] + sp[1] / 2))
    for k in map(nome, NUNCA):
        livre &= ~ler(k)
    nova, vaos, abertos = completar(parede, livre, sp)
    # GUARDA: cada corte é de um músculo só. Dois no mesmo corte saem em dois contornos separados.
    desce = -grade.eixo_sinal("sup")[1]
    dono = _donos(np.array([m.sum((1, 2)) - (not m.any()) for m in antes])[:, ::desce])[::desce]
    rotulo = np.broadcast_to(dono[:, None, None], nova.shape)
    # GUARDA: o músculo que perderia mais da metade para o plano não está empilhado com o vizinho; sem isto ele some do arquivo.
    if any(2 * m[rotulo == i].sum() < m.sum() for i, m in enumerate(antes)):
        rotulo = np.argmin([ndi.distance_transform_edt(~m, sampling=sp) if m.any() else np.full(m.shape, np.inf)
                            for m in antes], axis=0)
    notas = {}
    for i, (k, m) in enumerate(zip(partes, antes)):
        if k not in masks:
            continue
        meu = rotulo == i
        final = nova & meu
        if (final != m).any():
            cheia = np.array(masks[k], dtype=bool)
            cheia[cx] = final
            masks[k] = cheia
        mm = [v for z, v in vaos.items() if (final[z] & ~parede[z]).any()]
        soltos = sum(meu[z].any() for z in abertos)
        fala = []
        if mm:
            fala.append("Parede da faringe ligada por codigo em %d corte(s): trecho de ate %.0f mm estimado pelos vizinhos, conferir."
                        % (len(mm), max(mm)))
        if soltos:
            fala.append("Em %d corte(s) a parede da faringe ficou aberta: conferir." % soltos)
        if fala:
            notas[k] = " ".join(fala)
    if log and (vaos or abertos):
        log("constritores: %d corte(s) com vao ligados, %d em aberto, %+.2f mL"
            % (len(vaos), len(abertos), (int(nova.sum()) - int(parede.sum())) * float(np.prod(sp)) / 1000))
    return notas
