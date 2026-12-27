# -*- coding: utf-8 -*-

CHAVE_DO_CORACAO_DO_MODELO = "heart_model"



_MUSCULOS_CERVICAIS = (
    ("anterior_scalene", "Scalene_A", "anterior_sc"),
    ("middle_scalene", "Scalene_M", "middle_scal"),
    ("posterior_scalene", "Scalene_P", "posterior_s"),
    ("sternocleidomastoid", "Sclmast", "sternocleid"),
    ("platysma", "Platysma", "platysma"),
)
NOMES_MUSCULOS_CERVICAIS = {}
ALIAS_NOME_MUSCULO = {}
CHAVES_MUSCULOS_ANTIGOS = {}
for _estrutura, _novo, _antigo in _MUSCULOS_CERVICAIS:
    for _lado, _letra in (("left", "L"), ("right", "R")):
        _chave = f"{_estrutura}_{_lado}"
        _raiz = f"{_novo}_{_letra}"
        NOMES_MUSCULOS_CERVICAIS[_chave] = _raiz
        for _sufixo in ("ai", "ts"):
            _velho = (f"platysma_{_lado}_ts" if _estrutura == "platysma" and _sufixo == "ts"
                      else f"{_antigo}_{_letra}_{_sufixo}")
            ALIAS_NOME_MUSCULO[_velho] = f"{_raiz}_{_sufixo}"
            CHAVES_MUSCULOS_ANTIGOS[_velho] = _chave



for _lado, _letra in (("left", "L"), ("right", "R")):
    ALIAS_NOME_MUSCULO[f"InnerEar_{_letra}_ai"] = f"Ear_Internal_{_letra}_ai"
    CHAVES_MUSCULOS_ANTIGOS[f"InnerEar_{_letra}_ai"] = f"inner_ear_{_lado}"
    ALIAS_NOME_MUSCULO[f"InnerEar_{_letra}_cub"] = f"Ear_Intern_{_letra}_cub"
    CHAVES_MUSCULOS_ANTIGOS[f"InnerEar_{_letra}_cub"] = f"inner_ear_{_lado}@cub"


for _chave, _novo in (("lung_arteries", "LungArteries_ai"), ("lung_veins", "LungVeins_ai"), ("lung_airways", "Airways_ai")):
    ALIAS_NOME_MUSCULO[_chave + "_ai"] = _novo
    CHAVES_MUSCULOS_ANTIGOS[_chave + "_ai"] = _chave


ALIAS_NOME_MUSCULO["ACHADO:lung_nodules"] = "lung_nodules_ai"


def atualizar_nomes_musculares(mapa):
    """Reaproveita nomes e cores salvos. Uma edição no novo nome tem preferência."""
    for antigo, atual in ALIAS_NOME_MUSCULO.items():
        if antigo in mapa:
            valor = mapa.pop(antigo)
            mapa.setdefault(atual, valor)
    return mapa

ALIAS_INTERNO = {
    CHAVE_DO_CORACAO_DO_MODELO: "heart",
}

_MAPA = {"cru_para_amigavel": {}, "amigavel_para_crus": {},
         "registrado": False}


def registrar(ts_map):
    candidatos = {}
    amigavel_para_crus = {}
    for amigavel, por_task in (ts_map or {}).items():
        if not isinstance(por_task, dict):
            continue
        crus = set()
        for lista in por_task.values():
            crus.update(lista or ())
        amigavel_para_crus[str(amigavel)] = tuple(sorted(crus))
        if len(crus) != 1:
            continue
        cru = next(iter(crus))
        candidatos.setdefault(cru, set()).add(str(amigavel))
    cru_para_amigavel = {}
    for cru, amigaveis in candidatos.items():
        if len(amigaveis) != 1:
            continue
        am = next(iter(amigaveis))
        if cru != am and cru in (ts_map or {}):
            continue
        cru_para_amigavel[cru] = am
    _MAPA["cru_para_amigavel"] = cru_para_amigavel
    _MAPA["amigavel_para_crus"] = amigavel_para_crus
    _MAPA["registrado"] = True
    return sum(1 for c, a in cru_para_amigavel.items() if c != a)


def _garantir():
    if _MAPA["registrado"]:
        return
    try:
        import engine
    except Exception:
        _MAPA["registrado"] = True


def _limpo(nome):
    n = str(nome or "")
    if ":" in n:
        n = n.split(":")[-1]
    if "@" in n:
        n = n.split("@", 1)[0]
    return n


def canonico(nome):
    _garantir()
    n = _limpo(nome)
    return _MAPA["cru_para_amigavel"].get(n, n)


def formas(nome):
    _garantir()
    n = _limpo(nome)
    fora = []

    def _add(x):
        if x and x not in fora:
            fora.append(x)

    _add(n)
    c = _MAPA["cru_para_amigavel"].get(n, n)
    _add(c)
    for base in (n, c):
        i = ALIAS_INTERNO.get(base)
        if i:
            _add(i)
            _add(_MAPA["cru_para_amigavel"].get(i, i))
    for am in list(fora):
        for cru in _MAPA["amigavel_para_crus"].get(am, ()):
            _add(cru)
    return tuple(fora)


def procurar(tabela, nome, padrao=None):
    if not tabela:
        return padrao
    for f in formas(nome):
        if f in tabela:
            return tabela[f]
    return padrao


def tem(tabela, nome):
    if not tabela:
        return False
    return any(f in tabela for f in formas(nome))


def achar(masks, nome):
    if not masks:
        return None
    for f in formas(nome):
        try:
            if f in masks:
                return f
        except Exception:
            continue
    return None


def casa_prefixo(nome, prefixos):
    fs = formas(nome)
    for p in prefixos or ():
        for f in fs:
            if f == p or f.startswith(p):
                return p
    return None


def crus_de(nome):
    _garantir()
    return tuple(_MAPA["amigavel_para_crus"].get(canonico(nome), ()))
