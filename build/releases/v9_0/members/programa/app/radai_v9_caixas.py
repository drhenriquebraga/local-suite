"""Caixas anatômicas em coordenadas físicas DICOM (LPS, milímetros)."""
import itertools
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np


GRUPOS = {
    "olhos_cristalinos": ("olho_E", "olho_D", "cristalino_E", "cristalino_D"),
    "orbitas": ("olho_E", "olho_D", "cristalino_E", "cristalino_D", "nervo_optico_E", "nervo_optico_D"),
    "hipofaringe": ("hipofaringe",),
    "laringe": ("laringe_cubero", "glote_supraglote", "hioide", "cricoide", "laringe_ts"),
    "cocleas": ("coclea_E", "coclea_D"),
    "cabeca_pescoco": ("mandibula", "atm", "cavidade_oral", "labios", "laringe_cubero", "tronco",
                       "submandibular_E", "submandibular_D", "coclea_E", "coclea_D", "constritores",
                       "nervo_optico_E", "nervo_optico_D"),
    "musculos_p1": ("todos_hnm_p1",),
}
ATLAS = Path(__file__).with_name("data") / "caixas-hn-v9.json"
COORTES = (12, 35)
ORIGEM = "https://github.com/google-deepmind/tcia-ct-scan-dataset"
VALIDACAO = "leave-one-subject-out; guarda de 5 mm nas faces artificiais"
D62_SHA256 = "2296f8aff0e576f3bc6af0111fdc477b9188c93f6ca17f1dd6e7cc102ded105b"

def evidencia_d62_valida(cert):
    return (isinstance(cert, dict) and cert.get("sha256_bancada_d62") == D62_SHA256
            and cert.get("casos_bancada_d62") == 12
            and cert.get("pares_dice_d62") == {"eye_left": 12, "eye_right": 12,
                                               "eye_lens_left": 12, "eye_lens_right": 10})


@lru_cache(maxsize=1)
def _atlas():
    try:
        with ATLAS.open(encoding="utf-8") as f:
            doc = json.load(f)
        if (not isinstance(doc, dict) or doc.get("schema") != 2
                or any(not isinstance(doc.get(k),dict) for k in ("procedencia","grupos","regras"))):
            return {}
        return doc
    except (OSError, ValueError):
        return {}


def margem_do_grupo(grupo):
    atlas = _atlas()
    origem = atlas.get("procedencia", {})
    cert = atlas.get("grupos", {}).get(grupo, {})
    digest = origem.get("sha256_medidas")
    n = origem.get("casos_com_mapa")
    participantes = origem.get("sujeitos")
    if (grupo not in GRUPOS or type(n) is not int or n not in COORTES
            or type(participantes) is not int or participantes not in ((12,) if n == 12 else (34, 35))
            or origem.get("origem") != ORIGEM or origem.get("validacao") != VALIDACAO
            or origem.get("coordenadas") != "LPS DICOM (mm)"
            or not isinstance(cert, dict) or not isinstance(digest, str) or len(digest) != 64
            or any(c not in "0123456789abcdef" for c in digest)
            or cert.get("medidos") != n or cert.get("com_folga") != n or cert.get("sem_ancora") != 0
            or cert.get("guarda_mm") != 5 or cert.get("alvos") != list(GRUPOS[grupo])):
        return None
    margem = cert.get("margem_mm")
    if type(margem) not in (int, float) or not 5 <= margem <= 50:
        return None
    if grupo == "olhos_cristalinos" and (margem != 15 or not evidencia_d62_valida(cert)):
        return None
    return float(margem)


def limites_indices(base, nome):
    if nome not in base:
        return None
    # O cache é da série e morre com o mapa da rede. Guarda seis inteiros por âncora.
    cache = None
    if hasattr(base, "espiar"):
        cache = vars(base).setdefault("_limites_ancoras_v9", {})
        if nome in cache:
            return cache[nome]
        # A âncora é uma dependência real da caixa. Ao reprocessar o mesmo STUDY,
        # a mesma classe precisa estar disponível para reproduzir esse campo.
        compacta = base.compacta(nome)
    else:
        from engine import MascaraCompacta
        compacta = MascaraCompacta.de(base[nome])
    limites = None
    if compacta is not None and compacta.ndim == 3 and compacta.caixa is not None:
        from scipy.ndimage import label, find_objects
        sub = compacta._sub
        rotulos, n = label(sub)
        if n == 1:
            cx = tuple(slice(0,t) for t in sub.shape)
        elif n:
            contagens = np.bincount(rotulos.ravel())
            contagens[0] = 0
            maior = int(contagens.argmax())
            cx = find_objects(rotulos == maior, max_label=1)[0]
        else:
            cx = None
        if cx is not None:
            limites = tuple((a.start+b.start,a.stop+b.start-1) for a,b in zip(cx,compacta.caixa))
    if cache is not None:
        cache[nome] = limites
    return limites


def limites_fisicos(ref, base, nome):
    nomes = (("clavicula_left", "clavicula_right") if nome == "clavicles"
             else ("thyroid_gland",) if nome == "thyroid"
             else ("vertebrae_" + nome,) if nome in ("C1", "C2", "C3", "C4", "C5", "C6", "C7", "T1")
             else (nome,))
    limites = [limites_indices(base, n) for n in nomes]
    if any(b is None for b in limites):
        return None
    # Bordas físicas do voxel, inclusive para a aquisição oblíqua.
    cantos = [ref.TransformContinuousIndexToPhysicalPoint(tuple(reversed(p)))
              for lim in limites for p in itertools.product(*[(float(lo)-.5, float(hi)+.5) for lo, hi in lim])]
    return np.min(cantos, axis=0), np.max(cantos, axis=0)


def indices(ref, lo, hi):
    pontos = [ref.TransformPhysicalPointToContinuousIndex(p) for p in itertools.product(*zip(lo, hi))]
    size = np.array(ref.GetSize())
    a = np.maximum(0, np.floor(np.min(pontos, axis=0)+.5)).astype(int)
    b = np.minimum(size, np.ceil(np.max(pontos, axis=0)+.5)).astype(int)
    if (b <= a).any():
        return None
    return tuple((int(x), int(y)) for x, y in reversed(list(zip(a, b))))


def unir(caixas):
    if not caixas or any(c is None for c in caixas):
        return None
    return tuple((min(v[0] for v in par), max(v[1] for v in par)) for par in zip(*caixas))


def caixa_de_grupo(ref, base, grupo):
    margem = margem_do_grupo(grupo)
    if margem is None:
        return None
    mapa = _atlas().get("regras", {})
    cache = {}
    limites = []
    for alvo in GRUPOS[grupo]:
        regra = mapa.get(alvo)
        if not isinstance(regra, dict) or regra.get("n") != _atlas()["procedencia"]["casos_com_mapa"]:
            return None
        faces = []
        for i, e in enumerate("xyz"):
            valores = []
            for lado in "01":
                r = regra.get(e+lado)
                if not isinstance(r, dict) or not isinstance(r.get("ancora"), str):
                    return None
                if r.get("face") not in (e+"0", e+"1", e+"c"):
                    return None
                minimo,maximo = r.get("de_mm"),r.get("ate_mm")
                if (type(minimo) not in (int,float) or type(maximo) not in (int,float)
                        or not math.isfinite(minimo) or not math.isfinite(maximo) or minimo > maximo):
                    return None
                nome = r["ancora"]
                if nome not in cache:
                    cache[nome] = limites_fisicos(ref, base, nome)
                b = cache[nome]
                if b is None:
                    return None
                ponto = {"0": b[0][i], "1": b[1][i], "c": (b[0][i]+b[1][i])/2}[r["face"][1]]
                valores.append(ponto + (r["de_mm"]-margem if lado=="0" else r["ate_mm"]+margem))
            faces.append(valores)
        limites.append(indices(ref, *zip(*faces)))
    return unir(limites)


def caixa_ancoras(ref, base, nomes, margem):
    caixas = [limites_fisicos(ref, base, n) for n in nomes]
    if not caixas or any(c is None for c in caixas):
        return None
    lo = np.min([b[0] for b in caixas], axis=0) - margem
    hi = np.max([b[1] for b in caixas], axis=0) + margem
    return indices(ref, lo, hi)


def cabeca_pescoco(ref, base, completo=False):
    # O campo amplo da bancada é necessário para manter contexto do Cubero e da 558.
    brain = limites_fisicos(ref, base, "brain")
    skull = limites_fisicos(ref, base, "skull")
    c7 = limites_fisicos(ref, base, "vertebrae_T1")
    if c7 is None:
        c7 = limites_fisicos(ref, base, "vertebrae_C7")
    if skull is not None and c7 is not None:
        lo, hi = skull[0].copy() - 30, skull[1].copy() + 30
        lo[2] = c7[0][2] - 30
        if not completo and brain is not None:
            hi[2] = min(hi[2], brain[0][2] + 100)
        bbox = indices(ref, lo, hi)
        aprendido = caixa_de_grupo(ref, base, "cabeca_pescoco")
        return unir([bbox, aprendido]) if aprendido is not None else bbox
    # Campo parcial de pescoço: preservar o contexto dos marcos presentes, inclusive pele lateral.
    nomes = [n for n in ("skull","brain","vertebrae_C1","vertebrae_C3","vertebrae_C5",
                          "vertebrae_C7","vertebrae_T1","thyroid_gland") if n in base]
    if not any(n.startswith("vertebrae_C") or n == "skull" for n in nomes):
        return None
    b = caixa_ancoras(ref, base, nomes, 65)
    if b is None:
        return None
    return (b[0], (0, ref.GetSize()[1]), (0, ref.GetSize()[0]))
