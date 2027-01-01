# -*- coding: utf-8 -*-
"""Alisa em três dimensões o contorno que saiu de uma rede ou de regras corte a corte.

A regra que decide um corte por vez deixa bico, aba e prateleira que o plano axial não mostra e que aparecem no sagital, no coronal e no
volume. Aqui a máscara inteira é alisada de uma vez, sem descolar do osso e do músculo em que ela encosta.

Matrizes [z, y, x], medidas em mm.
"""
import numpy as np
from scipy import ndimage as nd

SIGMA_MM = 3.0
PONTA_MM = 3.5
FUNDO = .88


def _caixa(m, folga):
    return tuple(slice(max(0, int(np.flatnonzero(m.any(tuple(e for e in range(3) if e != k)))[0]) - f),
                       int(np.flatnonzero(m.any(tuple(e for e in range(3) if e != k)))[-1]) + 1 + f) for k, f in enumerate(folga))


def abrir(m, raio, sp):
    """Tira o que uma bola desse raio não alcança por dentro. O que encosta no primeiro ou no último corte da matriz continua além dela."""
    n = int(np.ceil(raio / sp[0])) + 1
    cheio = np.pad(m, ((n, n), (0, 0), (0, 0)), mode="edge")
    cheio = np.pad(cheio, ((0, 0), (1, 1), (1, 1)))
    nucleo = nd.distance_transform_edt(cheio, sampling=sp) > raio
    if not nucleo.any():
        return np.zeros_like(m)
    return (nd.distance_transform_edt(~nucleo, sampling=sp) <= raio)[n:-n, 1:-1, 1:-1] & m


def alisar(m, sp, proibido=None, sempre=None, sigma_mm=SIGMA_MM, ponta_mm=PONTA_MM, planas=True):
    """A máscara alisada, com quase o mesmo volume.

    proibido é onde ela não pode entrar; sempre é o que tem de continuar dentro. Com as pontas planas, como as de um alvo que acaba num
    reparo, o primeiro e o último corte ficam onde estavam; sem elas, a ponta arredonda, como a de um órgão. sigma_mm pode ser um por eixo.
    """
    m = np.asarray(m, bool)
    if np.count_nonzero(m) < 50:
        return m.copy()
    sigma = (sigma_mm,) * 3 if np.isscalar(sigma_mm) else sigma_mm
    folga = [int(np.ceil(4 * g / s)) for g, s in zip(sigma, sp)]
    if planas:
        folga[0] = 0
    c = _caixa(m, folga)
    dentro = m[c]
    livre = np.ones(dentro.shape, bool) if proibido is None else ~np.asarray(proibido[c], bool)
    passo = [g / s for g, s in zip(sigma, sp)]
    # GUARDA: o proibido é desconhecido, e não vazio. Contado como vazio, ele descolaria o contorno da parede em que se apoia.
    peso = nd.gaussian_filter(livre.astype(np.float32), passo, mode="nearest")
    f = nd.gaussian_filter(dentro.astype(np.float32), passo, mode="nearest") / np.maximum(peso, 1e-3)
    f[~livre] = 0
    corte = float(np.clip(np.partition(f.ravel(), -np.count_nonzero(dentro))[-np.count_nonzero(dentro)], .42, .55))
    r = f >= corte
    if ponta_mm:

        r = abrir(r | ~livre, ponta_mm, sp) & r
    if sempre is not None:
        r |= np.asarray(sempre[c], bool) & dentro
    pecas, n = nd.label(r)
    if n > 1:
        tam = np.bincount(pecas.ravel())
        tam[0] = 0

        fica = tam >= max(tam.max() * .02, 100 / float(np.prod(sp)))
        fica[0] = False
        r = fica[pecas]
    saida = np.zeros_like(m)
    saida[c] = r
    return saida


def alisar_rotulos(rot, sp, onde=None, sigma_mm=SIGMA_MM, planas=True):
    """Alisa juntas as estruturas que se tocam: a divisa entre duas anda para as duas, sem fresta e sem voxel repetido.

    Com onde, esse volume é repartido inteiro e nada sai dele. Sem onde, o fundo entra na disputa e a borda de fora também é alisada.
    sigma_mm pode ser um por eixo, para a rede que decide um corte por vez. Com as pontas planas, o conjunto acaba no corte em que acabava.
    """
    rot = np.asarray(rot)
    valores = [int(v) for v in np.unique(rot) if v]
    saida = np.zeros_like(rot)
    if not valores:
        return saida
    sigma = (sigma_mm,) * 3 if np.isscalar(sigma_mm) else sigma_mm
    folga = [int(np.ceil(3 * g / s)) + 1 for g, s in zip(sigma, sp)]
    passo = [g / s for g, s in zip(sigma, sp)]
    c = _caixa((rot > 0) if onde is None else (rot > 0) | onde, [0 if planas else folga[0], *folga[1:]])
    aqui, nova = rot[c], np.zeros_like(rot[c])
    melhor = np.zeros(aqui.shape, np.float32)
    soma = np.zeros(aqui.shape, np.float32)
    for v in valores:
        m = aqui == v
        k = _caixa(m, folga)
        f = nd.gaussian_filter(m[k].astype(np.float32), passo, mode="nearest", truncate=3)
        soma[k] += f
        ganha = f > melhor[k]
        nova[k][ganha] = v
        melhor[k][ganha] = f[ganha]
    if onde is None:
        nova[melhor < FUNDO * (1 - soma)] = 0
    else:
        dentro = np.asarray(onde[c], bool)
        falta = dentro & (nova == 0)
        if falta.any():
            perto = nd.distance_transform_edt(aqui == 0, sampling=sp, return_distances=False, return_indices=True)
            nova[falta] = aqui[tuple(perto)][falta]
        nova[~dentro] = 0
    saida[c] = nova
    return saida
