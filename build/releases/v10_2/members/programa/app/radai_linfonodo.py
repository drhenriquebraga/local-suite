"""Linfonodo a até 1 cm de um vaso e com parte fora das drenagens. Só mede: não muda contorno e não decide."""
import re
import unicodedata
from functools import lru_cache

import numpy as np
from scipy.ndimage import binary_dilation, distance_transform_edt, find_objects, label

PERTO_MM = 10.0
VIZINHOS = np.ones((3, 3, 3), bool)
# GUARDA: a mesma borda, lida de dois contornos, já difere em até um pixel do corte. Entre cortes não há essa folga,
# porque as estruturas são desenhadas nos mesmos cortes. Do que passa dela, menos que isto é tremor do desenho.
UM_PIXEL = np.ones((1, 3, 3), bool)
MINIMO_ML, MINIMO = .005, .01


def _limpo(nome):
    """Minúsculo, sem acento latino nem vogal árabe, com um espaço no lugar de traço, ponto e sublinhado."""
    t = unicodedata.normalize("NFKD", str(nome or "").casefold()).replace("ł", "l").replace("œ", "oe")
    t = unicodedata.normalize("NFC", re.sub("[\u0300-\u036f\u064b-\u0655]", "", t))
    # GUARDA: as vogais do bengali não são letras para o \w; sem a faixa delas, a palavra se parte.
    return re.sub(r"[^\w\u0980-\u09ff]+|_", " ", t).strip()


def _palavras(latinas, outras=""):
    return re.compile("|".join([latinas, *(re.escape(_limpo(t)) for t in outras.split(", ") if t)]))


_NO = _palavras(r"linfonod|lymph ?node|lymphknoten|\bganglio(n|ns|s)?\b|\bnod(e|es|o|os|i|al)\b|\bnoeud|\bweze?l|adenopat|adenomeg|linfoghiandol",
                "リンパ節, 淋巴结, 淋巴結, عقدة لمف, عقد لمف, العقدة اللمف, العقد اللمف, عقدة ليمف, عقد ليمف, العقدة الليمف, العقد الليمف, "
                "림프절, 임파선, 임파절, লিম্ফ নোড, লসিকা গ্রন্থি, লসিকাগ্রন্থি")
_SIGLA = re.compile(r"(\d+ )?[ir]?gtv ?(n|nd|ln)(?= |\d|$|[lred]( |$))|lk ?\d{1,2}$"
                    r"|(lns?|lfn|adp)( ?\d{1,2}[lr]?)?( ([a-elr]|\d{1,2}|\d+ ?cm|esq\w*|dir\w*|izq\w*|der\w*|left|right|links|rechts|gauche|droite?|sin\w*|dx|sx))*$")
# GUARDA: "LN" com nome de região é cadeia; com palavra de doença é o linfonodo, mesmo que o nome diga a região.
_DOENTE = _palavras(r"suspe|sospe|suspic|verda?e?cht|podejrz|candidat|kandidat|path?olog|metast|przerzut|necro|aumentad|enlarg|\bpet\b|\bfdg\b", "疑, 転移, 转移, 轉移, 의심, 전이, مشتبه, نقيلي, সন্দেহ")
# GUARDA: gânglio da base, gânglio de nervo e nó do coração usam a mesma palavra; margem e anel em volta do linfonodo não são ele.
_OUTRO_NO = _palavras(r"\bbas(al|e|is)|podstaw|trigem|gasser|estrel|stell|etoil|s[iy]mpat|genicul|\broot|\braiz|dorsal|sinus|sinoa|\bsa\b|\bav\b"
                      r"|atriov|zatok|przeds|\bprv|\b[ir]?itv|\b(ring|anel|anillo|anello|anneau|shell)\b|\d ?mm\b")
_DRENAGEM = _palavras(r"drenag|drenaj|drainag|abfluss|\bcade(ia|na)|\bcaten|\bchain|kette|lancuch|\b(n[iy]vel|level|niveau|livello|poziom) [iv]+[ab]?\b",
                      "引流, تصريف, নিষ্কাশন")
_REGIAO = _palavras(r"\bn[iy]ve(l|is)|\bniveau|livell|\blevel|poziom|\baires?\b|\bareas?\b|obszar|\bregi|gebiet|\besta(cao|cion)|\bstation|stazion|territ",
                    "領域, レベル, 区域, 分区, منطقة, مناطق, 영역, 구역, অঞ্চল")
_VASO = _palavras(r"arter|aort|\bven(a|as|en?)\b|\bveias?\b|vein|\bcav[ae]\b|venacava|\b[is]vc\b|\bvc[is]\b|jugul|[ck]aroti|\bvas(os?|i)\b(?! defer)|vessel"
                  r"|vaisseau|gefass|naczyn|tetnic|\bzyl[aye]\b|\biliac (ext|int|com)",
                  "動脈, 静脈, 动脉, 静脉, 血管, شريان, شرايين, وريد, أوردة, أبهر, الأجوف, أوعية, 동맥, 정맥, 혈관, ধমনী, ধমনি, শিরা, রক্তনালী")
_ILIACA, _OSSO = re.compile(r"\biliacas?\b"), re.compile(r"cr[ie]st|e?spin|fossa|\bas[ae]s?\b|\balas?\b|\boss|\bbone|hueso")


@lru_cache(4096)
def papel(nome, padrao=None):
    """O que a estrutura é para esta conta: "no", "vaso", "drenagem" ou "". padrao é o nome de fábrica, quando a clínica usa outro."""
    import radai_pelve
    from radai_sets import raiz_sem_sufixo
    nome = (padrao or nome or "").strip()
    t = _limpo(nome)
    if "ptv" in t:
        return ""
    if "ctv" in t:
        # GUARDA: "Corpo-CTV" é o corpo sem o CTV; contado como drenagem, calaria o aviso.
        return "drenagem" if re.search(r"(^|[\s_])\d*[ir]?ctv", nome, re.I) else ""
    if _SIGLA.match(t):
        return "" if _OUTRO_NO.search(t) or re.search(r"\+ ?\d", nome) else "no"
    if _DOENTE.search(t) and (_NO.search(t) or re.search(r"\b(lns?|lk|lfn|adp)\b", t)) and not _OUTRO_NO.search(t):
        return "no"
    alvos = {n[:-3].casefold() for n in radai_pelve._NOMES if radai_pelve.e_volume(n[:-3])}
    if re.match(r"(ln|lnl|lvl)[ _-]", nome, re.I) or raiz_sem_sufixo(nome) in alvos or _DRENAGEM.search(t):
        return "drenagem"
    if _NO.search(t) or "gangl" in t:
        return "drenagem" if _REGIAO.search(t) else "no" if _NO.search(t) and not _OUTRO_NO.search(t) else ""
    if re.search(r"\b(prv|[ir]?gtv|[ir]?itv)", t) or re.match(r"v[ _](semin|bil)", nome, re.I):
        return ""
    return "vaso" if _VASO.search(t) or re.match(r"[av]_[^\W\d_]{2}", nome, re.I) or _ILIACA.search(t) and not _OSSO.search(t) else ""


def alcance(espaco):
    """Quantos voxels em volta do linfonodo a conta precisa ver em cada eixo."""
    return [int(np.ceil(PERTO_MM / float(e))) + 1 for e in espaco]


def conferir(no, vasos, drenagens, espaco):
    """Um item por linfonodo com parte fora: o vaso mais perto, a distância, o volume fora e o ponto do corte em que sobra mais.

    no é a máscara (z, y, x) da estrutura, com a folga de alcance() em volta. vasos e drenagens são pares (chave, máscara na
    mesma grade), lidos um de cada vez. espaco é o do voxel, em mm e na ordem dos eixos.
    """
    pecas, _quantas = label(no, VIZINHOS)
    caixas = [tuple(slice(max(0, c.start - f), c.stop + f) for c, f in zip(caixa, alcance(espaco))) for caixa in find_objects(pecas)]
    # GUARDA: só o recorte de cada linfonodo é guardado; vinte máscaras da janela inteira não cabem na memória.
    vasos, drenagens = [[(chave, [m[c].copy() for c in caixas]) for chave, m in lista] for lista in (vasos, drenagens)]
    ml, saida = float(np.prod(espaco)) / 1000, []
    for i, caixa in enumerate(caixas):
        peca = pecas[caixa] == i + 1
        vaso, dentro = [np.any([r[i] for _chave, r in lista], axis=0) for lista in (vasos, drenagens)]
        if not drenagens or not np.any(vaso):
            continue
        # GUARDA: a distância vai de face a face do voxel, e não de centro a centro; encostado é zero.
        longe, onde = distance_transform_edt(~binary_dilation(vaso, VIZINHOS), sampling=espaco, return_indices=True)
        ponto = np.unravel_index(np.where(peca, longe, np.inf).argmin(), peca.shape)
        fora, tamanho = peca & ~dentro, np.count_nonzero(peca)
        passa = np.count_nonzero(fora & ~binary_dilation(dentro, UM_PIXEL))
        if longe[ponto] > PERTO_MM + 1e-6 or passa < max(1, MINIMO_ML / ml, MINIMO * tamanho):
            continue
        z = int(fora.sum((1, 2)).argmax())
        junto = tuple(slice(max(0, v - 1), v + 2) for v in onde[(slice(None), *ponto)])
        cobre, recortes = max(drenagens, key=lambda d: np.count_nonzero(d[1][i]))
        saida.append(dict(vaso=next(chave for chave, r in vasos if r[i][junto].any()), drenagem=cobre if recortes[i].any() else None,
                          mm=float(longe[ponto]), ml=float(np.count_nonzero(fora) * ml), parte=float(np.count_nonzero(fora) / tamanho),
                          centro=[c.start + float(v) for c, v in zip(caixa, (z, *(e.mean() for e in np.nonzero(fora[z]))))]))
    return saida
