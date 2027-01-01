import math

FORMAS = ("solida", "anel", "menos")
LIMITE_MM = 50.0
PASSO_MM = 0.5
ESPESSURA_MINIMA_MM = 1.0

MOTIVO_SEM_NOME = u"dê um nome à estrutura"
MOTIVO_SEM_ORIGEM = u"escolha a estrutura ou a união de origem"
MOTIVO_ORIGEM_FORA = u"a origem precisa estar entre as estruturas ou uniões deste protocolo"
MOTIVO_FORMA = u"escolha sólida, anel ou subtração"
MOTIVO_MM = u"margem entre -50 e +50 mm, diferente de zero"
MOTIVO_ANEL = u"o anel vai de uma distância a outra maior, entre -50 e +50 mm, com pelo menos 1 mm de espessura"
MOTIVO_MENOS = u"escolha o que sai da subtração"
MOTIVO_MENOS_FORA = u"o que sai da subtração precisa ser outra estrutura ou união deste protocolo"
MOTIVO_MENOS_MM = u"margem em volta do que sai entre 0 e 50 mm"


def _mm(valor):
    try:
        v = float(valor)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v):
        return None
    return round(round(v / PASSO_MM) * PASSO_MM, 1)


def limpar(bruto):
    if not isinstance(bruto, dict):
        return None
    from radai_names import ALIAS_NOME_MUSCULO
    forma = bruto.get("forma") if bruto.get("forma") in FORMAS else u""
    origem = (u"%s" % (bruto.get("origem") or u"")).strip()
    d = {"nome": u"%s" % (bruto.get("nome") or u""),
         "origem": ALIAS_NOME_MUSCULO.get(origem, origem),
         "forma": forma}
    if forma == "anel":
        d["de_mm"] = _mm(bruto.get("de_mm"))
        d["ate_mm"] = _mm(bruto.get("ate_mm"))
    elif forma == "menos":
        tira = bruto.get("menos") if isinstance(bruto.get("menos"), (list, tuple)) else ()
        nomes = (n.strip() for n in tira if isinstance(n, str) and n.strip())
        d["menos"] = list(dict.fromkeys(ALIAS_NOME_MUSCULO.get(n, n) for n in nomes))
        d["mm"] = _mm(bruto.get("mm"))
    else:
        d["mm"] = _mm(bruto.get("mm"))
    return d


def motivo_da_medida(d):
    if d.get("forma") not in FORMAS:
        return MOTIVO_FORMA
    if d["forma"] == "solida":
        mm = d.get("mm")
        if mm is None or mm == 0 or abs(mm) > LIMITE_MM:
            return MOTIVO_MM
        return None
    if d["forma"] == "menos":
        if not d.get("menos"):
            return MOTIVO_MENOS
        mm = d.get("mm")
        return MOTIVO_MENOS_MM if mm is None or not 0 <= mm <= LIMITE_MM else None
    de, ate = d.get("de_mm"), d.get("ate_mm")
    if (de is None or ate is None or abs(de) > LIMITE_MM or abs(ate) > LIMITE_MM
            or ate - de < ESPESSURA_MINIMA_MM):
        return MOTIVO_ANEL
    return None


def resumo(d):
    if d.get("forma") == "menos":
        return u"menos %s com margem de %g mm" % (u" + ".join(d.get("menos") or ()), d.get("mm") or 0)
    if d.get("forma") == "anel":
        return u"anel de %+g a %+g mm" % (d.get("de_mm") or 0, d.get("ate_mm") or 0)
    return u"%+g mm" % (d.get("mm") or 0)


def rotulo_curto(d):
    if d.get("forma") == "menos":
        tira = d.get("menos") or [u""]
        return u"− %s%s, %g mm" % (tira[0], u"…" if len(tira) > 1 else u"", d.get("mm") or 0)
    if d.get("forma") == "anel":
        return u"%+g → %+g mm" % (d.get("de_mm") or 0, d.get("ate_mm") or 0)
    return u"%+g mm" % (d.get("mm") or 0)


def descricao(d, partes, cortada_no_corpo=False, tiradas=()):
    origem = u" + ".join(partes) if partes else d.get("origem") or u""
    if d.get("forma") == "anel":
        txt = (u"Anel de %+g a %+g mm a partir de %s, derivado no protocolo proprio da "
               u"estacao." % (d.get("de_mm") or 0, d.get("ate_mm") or 0, origem))
    elif d.get("forma") == "menos":
        txt = (u"%s menos %s com margem de %g mm, derivada no protocolo proprio da estacao."
               % (origem, u" + ".join(tiradas or d.get("menos") or ()), d.get("mm") or 0))
    else:
        txt = (u"%s %g mm de %s, derivada no protocolo proprio da estacao."
               % (u"Expansao de" if (d.get("mm") or 0) > 0 else u"Contracao de",
                  abs(d.get("mm") or 0), origem))
    if cortada_no_corpo:
        txt += u" Limitada ao contorno do paciente."
    return txt + u" Sugestao nao aprovada."


def _deslocar(m, mm, grade):
    import radai_geom
    if mm > 0:
        return radai_geom.expandir(m, mm, grade)
    if mm < 0:
        return radai_geom.contrair(m, -mm, grade)
    return m.copy()


def mascara(base, d, grade, corpo=None, menos=None):
    import numpy as np
    base = np.asarray(base, dtype=bool)
    if d.get("forma") == "menos":
        # GUARDA: sem o que sai, o resultado cobriria justamente o que se quer poupar.
        if menos is None or not np.any(menos):
            raise ValueError(MOTIVO_MENOS)
        m = base & ~_deslocar(np.asarray(menos, dtype=bool), float(d["mm"]), grade)
    elif d.get("forma") == "anel":
        fora = _deslocar(base, float(d["ate_mm"]), grade)
        dentro = _deslocar(base, float(d["de_mm"]), grade)
        m = fora & ~dentro
    else:
        m = _deslocar(base, float(d["mm"]), grade)
    if corpo is not None:
        corpo = np.asarray(corpo, dtype=bool)
        if corpo.shape == m.shape and corpo.any():
            m &= corpo
    return m
