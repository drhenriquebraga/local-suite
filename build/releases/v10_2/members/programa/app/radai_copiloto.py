"""Medidas de cada nódulo pulmonar do caso aberto no editor: tamanho, posição e o que está mais perto dele.

Só lê os contornos e só vê o recorte em volta de cada nódulo. A conta é a de radai_lung_medidas.
"""
import re
from functools import lru_cache

import numpy as np

import radai_contour_edit as core

# GUARDA: a distância até a superfície do pulmão só é conferida até 30 mm; o recorte precisa ir além disso.
ALCANCES_MM, SOBRA_MM = (30, 20, 12, 6), 2
# GUARDA: a conta de distância gasta perto de 56 bytes por voxel; este teto segura o total em 300 MB.
VOXELS_MAX = 4_500_000

_PAPEIS = {"nodulo": ("lung_nodules", "lung_tumor", "tum_lung"),
           "arteria": ("lung_arteries", "lungarteries"), "veia": ("lung_veins", "lungveins"),
           "via": ("lung_airways", "airways", "lung_trachea_bronchia", "lung_trachea", "trachea"),
           "direito": ("lung_right", "lung_r"), "esquerdo": ("lung_left", "lung_l"), "pulmoes": ("lungs", "lung"),
           "lung_upper_lobe_right": ("lung_upper_lobe_right", "lung_rul"),
           "lung_middle_lobe_right": ("lung_middle_lobe_right", "lung_rml"),
           "lung_lower_lobe_right": ("lung_lower_lobe_right", "lung_rll"),
           "lung_upper_lobe_left": ("lung_upper_lobe_left", "lung_lul"),
           "lung_lower_lobe_left": ("lung_lower_lobe_left", "lung_lll")}
_DE = {nome: papel for papel, nomes in _PAPEIS.items() for nome in nomes}
_PULMAO = re.compile(r"\b(lungs?|lungen\w*|pulm\w*|polmon\w*|poumons?|pluc\w*)\b")
_NODULO = re.compile(r"nodul|rundherd|\bguz(ek|ki)\b")


@lru_cache(4096)
def papel(nome, padrao=None):
    """O que a estrutura é para o Copiloto, ou "". padrao é o nome de fábrica, quando a clínica usa outro."""
    from radai_linfonodo import _limpo
    from radai_sets import raiz_sem_sufixo
    raiz = raiz_sem_sufixo(padrao or nome)
    if raiz in _DE:
        return _DE[raiz]
    limpo = _limpo(padrao or nome)
    return "nodulo" if _NODULO.search(limpo) and _PULMAO.search(limpo.replace("lungenrundherd", "lungen")) else ""


def papel_da_roi(sessao, numero):
    from radai_sets import nome_padrao_da_descricao
    roi = sessao.rois[numero]
    fonte = roi.get("original")
    descricao = "" if fonte is None or numero in sessao.renamed else fonte.get("ROIDescription", "")
    return papel(roi["name"], nome_padrao_da_descricao(descricao))


def _corte(sessao, numeros, janela):
    """União das estruturas na janela, em cópia própria."""
    saida = np.zeros([f.stop - f.start for f in janela], bool)
    for n in numeros:
        with sessao.lock:
            core.check_preview()
            saida |= sessao._cut(n, janela)
    return saida


def _blocos(m, canto=(0, 0, 0)):
    """Caixas separadas por planos vazios. GUARDA: rotular a caixa dos dois pulmões de uma vez passa do teto de memória."""
    for eixo in range(3):
        cheio = np.flatnonzero(np.diff(np.r_[False, m.any(axis=tuple(i for i in range(3) if i != eixo)), False].astype(np.int8)))
        if len(cheio) > 2 or len(cheio) and (cheio[0], cheio[1]) != (0, m.shape[eixo]):
            for a, b in zip(cheio[::2], cheio[1::2]):
                s = [slice(None)] * 3
                s[eixo] = slice(a, b)
                yield from _blocos(m[tuple(s)], [c + (int(a) if i == eixo else 0) for i, c in enumerate(canto)])
            return
    if m.size and m.any():
        yield canto, m


def _pecas(sessao, numero, sp):
    """Cada nódulo de uma estrutura: caixa na série e máscara dentro dela. Ponto com menos de 3 mm fica fora."""
    from radai_lung_medidas import sem_micronodulos
    from radai_lung_vasos import nodulos_da_mascara
    with sessao.lock:
        caixa = sessao._bounds(numero)
        m = None if caixa is None else np.array(sessao._cut(numero, caixa))
    if m is None:
        return [], 0
    achados, fora = [], 0
    for canto, bloco in _blocos(m):
        rotulos, _, saem = sem_micronodulos(bloco.astype(np.uint8) * 2, sp, pulmao=0)
        fora += saem
        for _, c, peca in nodulos_da_mascara(rotulos == 2):
            achados.append((tuple(slice(f.start + k.start + o, f.start + k.stop + o) for f, k, o in zip(caixa, c, canto)), peca))
    return achados, fora


def _janela(caixa, forma, sp, passo):
    """Recorte em volta do nódulo, quantas vezes cada corte se repete na conta de distância e até onde ela vale."""
    for alcance in ALCANCES_MM:
        # GUARDA: o começo é múltiplo do passo, para o mapa reduzido do recorte cair sobre o da série inteira.
        janela = tuple(slice(max(0, int((c.start - (alcance + SOBRA_MM) / s) // p) * p), min(n, int(np.ceil(c.stop + (alcance + SOBRA_MM) / s))))
                       for c, n, s, p in zip(caixa, forma, sp, passo))
        tamanho = int(np.prod([f.stop - f.start for f in janela]))
        # GUARDA: em corte grosso a face do voxel fica longe do centro; repetir o corte deixa a distância certa também entre cortes.
        vezes = max(1, int(round(sp[0] / min(sp))))
        while vezes > 1 and tamanho * vezes > VOXELS_MAX:
            vezes -= 1
        if tamanho * vezes <= VOXELS_MAX:
            break
    return janela, vezes, alcance


def _vizinhos(peca, arteria, veia, via, sp, vezes):
    """Artéria, veia e via aérea mais próximas, com o ponto em índice do recorte."""
    from radai_lung_vasos import proximidade
    fino = np.array([sp[0] / vezes, sp[1], sp[2]])
    rep = lambda m: np.repeat(m, vezes, axis=0) if vezes > 1 else m
    perto = proximidade(rep(peca), np.zeros((0, 5)), [rep(m) for m in (arteria, veia, via)], fino)
    for v in perto.values():
        z, y, x = np.array(v.pop("ponto_mm")) / fino
        v["ponto_zyx"] = [(z + .5) / vezes - .5, y, x]
    return perto


def _lados_da_serie(sessao, numeros, passo, sp, ex):
    """Direito e esquerdo de uma máscara única dos pulmões, reduzidos na série inteira."""
    from radai_lung_medidas import _separar
    forma = sessao.geo["volume"].shape
    r = np.zeros([len(range(p // 2, n, p)) for p, n in zip(passo, forma)], bool)
    for n in numeros:
        with sessao.lock:
            for i, z in enumerate(range(passo[0] // 2, forma[0], passo[0])):
                core.check_preview()
                r[i] |= sessao._cut(n, (slice(z, z + 1), slice(0, forma[1]), slice(0, forma[2])))[0, passo[1] // 2::passo[1], passo[2] // 2::passo[2]]
    if not r.any():
        return None
    corte = tuple(slice(p // 2, None, p) for p in passo)
    return _separar(r, np.asarray(sessao.geo["volume"][corte]) > -300, passo, sp, ex)


def _referencia(geo, janela):
    import SimpleITK as sitk
    ref = sitk.Image([1, 1, 1], sitk.sitkUInt8)
    passo = np.asarray(geo["spacing"][::-1], float)
    ref.SetSpacing(passo.tolist())
    ref.SetDirection(np.asarray(geo["direction"], float).ravel().tolist())
    ref.SetOrigin((geo["origin"] + geo["direction"] @ (np.array([f.start for f in janela[::-1]]) * passo)).tolist())
    return ref


def medir(sessao, dados, parar=None):
    """Um item por nódulo do caso, do maior para o menor, e o que falta para medir o resto."""
    import radai_lung_medidas as M
    ficha = core.preview_cancel.set(parar)
    try:
        with sessao.lock:
            sessao.check(dados.get("csrf"), sessao.revision)
            volume = sessao.geo["volume"]
            quem = {}
            for n in sessao.rois:
                quem.setdefault(papel_da_roi(sessao, n), []).append(n)
        quem.pop("", None)
        lidos, ilegiveis = {}, set()
        for p, numeros in quem.items():
            for n in numeros:
                # GUARDA: a trava da sessão fica presa por uma estrutura de cada vez, senão o editor espera a conta inteira.
                with sessao.lock:
                    core.check_preview()
                    try:
                        if sessao._bounds(n) is not None:
                            lidos.setdefault(p, []).append(n)
                    except (core.EditError, KeyError):
                        ilegiveis.add(p)
        sp = tuple(float(v) for v in sessao.geo["spacing"])
        passo = M._passo(sp)
        lobos = [k for k in M.LOBOS if k in lidos]
        pulmao = [n for k in ("direito", "esquerdo", "pulmoes", *M.LOBOS) for n in lidos.get(k, ())]
        serie = tuple(slice(0, n) for n in volume.shape)
        lados = None
        if not lobos and not ("direito" in lidos and "esquerdo" in lidos) and pulmao:
            lados = _lados_da_serie(sessao, pulmao, passo, sp, M.Eixos(_referencia(sessao.geo, serie)))
        itens, pequenos = [], 0
        pecas = []
        for n in lidos.get("nodulo", ()):
            achados, fora = _pecas(sessao, n, sp)
            pequenos += fora
            pecas += [(n, *a) for a in achados]
        for numero, caixa, peca in pecas:
            core.check_preview()
            janela, vezes, alcance = _janela(caixa, volume.shape, sp, passo)
            nod = np.zeros([f.stop - f.start for f in janela], bool)
            nod[tuple(slice(c.start - f.start, c.stop - f.start) for c, f in zip(caixa, janela))] = peca
            ref = _referencia(sessao.geo, janela)
            reduz = tuple(slice(p // 2, None, p) for p in passo)
            mapa = M.lobos_das_mascaras({k: _corte(sessao, lidos[k], janela) for k in lobos}, sp) if lobos else None
            daqui = None if mapa is not None else (None, None, passo)
            if mapa is None and lados is not None:
                daqui = (*(a[tuple(slice(f.start // p, f.start // p + len(range(p // 2, f.stop - f.start, p))) for f, p in zip(janela, passo))]
                           for a in lados), passo)
            elif mapa is None and pulmao:
                daqui = (*(_corte(sessao, lidos.get(k, ()), janela)[reduz] for k in ("direito", "esquerdo")), passo)
            ar = _corte(sessao, pulmao + lidos["nodulo"], janela) if pulmao else None
            perto = _vizinhos(nod, *(_corte(sessao, lidos.get(k, ()), janela) for k in ("arteria", "veia", "via")), sp, vezes)
            centro = np.argwhere(peca).mean(0) + [c.start - f.start for c, f in zip(caixa, janela)]
            vaso = dict(centro=centro, arteria=None, veia=None, via_aerea=None)
            vaso.update(perto)
            medido, _ = M.medir(nod, volume[janela], ref, ar, mapa, [vaso], daqui)
            item = medido[0]

            eixo = np.abs(np.asarray(sessao.geo["direction"], float)).argmax(1)
            saida = dict(roi=numero, alcance_mm=alcance, center_lps=item["centro_lps_mm"], volume_mm3=item["volume_mm3"],
                         eixos_mm=[item["eixo_longo_mm"], item["eixo_curto_mm"]], extensao_mm=[item["extensao_xyz_mm"][i] for i in eixo],
                         lado=item["lado"], lobo=item["lobo"], cissura=item["cissura"], superficie_mm=item["superficie_mm"])
            for k, papel_ in (("arteria", "arteria"), ("veia", "veia"), ("via_aerea", "via")):
                saida[papel_] = item.get(k) or (dict(distancia_mm=None) if papel_ in lidos else None)
            itens.append(saida)
        itens.sort(key=lambda i: -i["volume_mm3"])

        falta = [k for k, tem in (("pulmao", pulmao and all(i["lado"] for i in itens)), ("lobos", lobos), ("arteria", "arteria" in lidos),
                                  ("veia", "veia" in lidos), ("via", "via" in lidos)) if not tem]
        grupo = lambda p: "lobos" if p in M.LOBOS else "pulmao" if p in ("direito", "esquerdo", "pulmoes") else p
        return dict(session=sessao.id, nodulos=itens, pequenos=pequenos, falta=falta, ilegivel=sorted({grupo(p) for p in ilegiveis}))
    finally:
        core.preview_cancel.reset(ficha)
