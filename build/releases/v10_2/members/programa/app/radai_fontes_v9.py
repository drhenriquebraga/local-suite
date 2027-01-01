# -*- coding: utf-8 -*-
"""Contrato entre os motores independentes, o seletor de destinos e o gravador."""
FONTES = {"cubero_hn": "Cubero", "cads_558": "CADS 558",
          "moose_lv": "MOOSE", "cads_556_prostate": "CADS 556"}
SUFIXOS = {"cubero_hn": "cub", "cads_558": "558"}
PARTES_LARINGE = ("arytenoid_cartilage", "glottis", "supraglottis")
PAROTIDAS = ("parotid_gland_left", "parotid_gland_right")
NERVOS_OPTICOS = ("optic_nerve_left", "optic_nerve_right")
PAROTIDAS_ANTIGAS = {"parotid_lnl_left": PAROTIDAS[0], "parotid_lnl_right": PAROTIDAS[1]}
ELEITAS = {
    "cubero_hn": frozenset(("brain_brainstem", "oral_cavity", "lips",
        *PAROTIDAS, *NERVOS_OPTICOS, "submandibular_gland_left", "submandibular_gland_right",
        "inner_ear_left", "inner_ear_right", "pharyngeal_constrictor_superior",
        "pharyngeal_constrictor_middle", "pharyngeal_constrictor_inferior")),
    "cads_558": frozenset(("mandible", "cochlea_left", "cochlea_right")),
    "moose_lv": frozenset(("heart_ventricle_left", "heart_ventricle_right", "heart_myocardium")),
    "cads_556_prostate": frozenset(("seminal_vesicles",)),
}


def alvos_do_protocolo(chaves, regioes=(), protocolos=()):
    """Converte as estruturas e os insumos de merges salvos nos rótulos a inferir."""
    chaves = {PAROTIDAS_ANTIGAS.get(k, k) for k in chaves}
    alvos = {}
    for task, clinicas in ELEITAS.items():
        pedidas = chaves & clinicas
        if task == "cubero_hn" and "cabeca_pescoco" not in (regioes or ()):
            pedidas.discard("brain_brainstem")
            pedidas.difference_update(NERVOS_OPTICOS)
        if task == "cads_556_prostate":
            pedidas = {"seminal_vesicle"} if "seminal_vesicles" in chaves else set()
            if "prostate" in chaves:
                pedidas.add("prostate")
        if task in SUFIXOS:
            fim = "@" + SUFIXOS[task]
            pedidas.update(k[:-len(fim)] for k in chaves if k.endswith(fim))
        if task == "cads_558":
            if "larynx" in chaves:
                pedidas.update(PARTES_LARINGE)
            if chaves & {"tmj_left", "tmj_right", "LNL_UNION"}:
                pedidas.add("mandible")
        if pedidas:
            alvos[task] = pedidas
    return alvos
NOMES = {
    "brain": "Brain", "brain_brainstem": "Brainstem", "spinal_canal": "SpinalCanal",
    "eye": "Eye", "optic_nerve": "OpticNrv", "inner_ear": "Ear_Internal",
    "parotid_gland": "Parotid", "tmj": "TMJ", "oral_cavity": "Cavity_Oral",
    "lips": "Lips", "submandibular_gland": "Glnd_Subm", "mandible": "Mandible",
    "larynx": "Larynx", "pharyngeal_constrictor_superior": "Constr_S",
    "pharyngeal_constrictor_middle": "Constr_M", "pharyngeal_constrictor_inferior": "Constr_I",
    "thyroid_gland": "Thyroid", "esophagus": "Esophagus",
    "esophageal_inlet": "EsophInlet", "esophagus_inlet": "EsophInlet",
    "esophagus_cervical": "Esophagus_C", "esophagus_s": "Esophagus_S",
    "arytenoid_cartilage": "Arytenoid", "buccal_mucosa": "BuccalMucosa",
    "cochlea": "Cochlea", "cricopharyngeus": "Cricophar", "glottis": "Glottis",
    "supraglottis": "Larynx_SG", "lacrimal_gland": "Lacrimal",
    "optic_chiasm": "OpticChiasm", "pituitary_gland": "Pituitary",
    "pituitary": "Pituitary", "carotid_artery": "A_Carotid",
    "heart_ventricle_left": "Ventricle_L", "heart_ventricle_right": "Ventricle_R",
    "heart_myocardium": "Myocardium", "seminal_vesicles": "SeminalVes",
}




CORACAO_COMPLETO = "coracao_completo"
SO_DA_REDE_CARDIACA = ELEITAS["moose_lv"] | {"heart_atrium_left", "heart_atrium_right", "pulmonary_artery"}
DO_CORACAO_COMPLETO = SO_DA_REDE_CARDIACA | {"aorta", "inferior_vena_cava", "portal_vein_and_splenic_vein", "iliac_artery_left",
                                             "iliac_artery_right", "iliac_vena_left", "iliac_vena_right"}


def rotulos_avulsos(task, rotulos=None):
    if task not in SUFIXOS:
        return ELEITAS[task]
    if rotulos is None:
        from radai_v9_motores import estruturas
        rotulos = estruturas(task)
    return frozenset("%s@%s" % (k, SUFIXOS[task]) for k in rotulos)


def nome_de_comparacao(chave):
    nome, separador, fonte = chave.partition("@")
    if not separador or (fonte not in SUFIXOS.values() and not (fonte == "ts" and nome in PAROTIDAS)):
        return None
    for sufixo, lado in (("_left", "_L"), ("_right", "_R"), ("", "")):
        if not sufixo or nome.endswith(sufixo):
            base = nome[:-len(sufixo)] if sufixo else nome
            if fonte == "558" and base == "esophagus":
                return "Esophagus_S", "_558"
            return NOMES.get(base, base) + lado, "_" + fonte



TS = "TotalSegmentator"
BUTI = "cranio_ct"
QUIASMA = "quiasma_hipofise"
ORDEM_CP = {
    "brain": (TS, "cubero_hn", BUTI),
    "brain_brainstem": ("cubero_hn", BUTI, "cads_558", TS),
    "optic_chiasm": (QUIASMA, BUTI, "cads_558"),
    "mandible": ("cads_558", "cubero_hn", TS),
    "oral_cavity": ("cubero_hn", "cads_558"),
    "lips": ("cubero_hn", "cads_558"),
    "thyroid_gland": (TS, "cubero_hn", "cads_558"),
}
for _lado in ("left", "right"):
    ORDEM_CP["eye_" + _lado] = (TS, "cubero_hn", "cads_558")
    ORDEM_CP["optic_nerve_" + _lado] = ("cubero_hn", TS, BUTI, "cads_558")
    for _glandula in ("parotid_gland_", "submandibular_gland_"):
        ORDEM_CP[_glandula + _lado] = ("cubero_hn", TS, "cads_558")

ORDEM_CRANIO = {k: ORDEM_CP[k] for k in ("brain", "eye_left", "eye_right", "optic_chiasm")}
ORDEM_CRANIO["brain_brainstem"] = (BUTI, "cubero_hn", "cads_558", TS)
ORDEM_CRANIO.update({k: (TS, BUTI, "cubero_hn", "cads_558") for k in NERVOS_OPTICOS})


def _tem_volume(par):
    if par is None:
        return False
    mapa, chave = par
    if hasattr(mapa, "caixa_de"):
        return mapa.caixa_de(chave) is not None
    mascara = mapa[chave]
    return (getattr(mascara, "ndim", 0) == 3 and mascara.any())


def incluir_fontes(pares, cruas, avulsas, cp, cranio=False, extras=None, destinos_proprios=()):
    """Sobrescreve rótulos eleitos sem materializar mapas de classes volumosos."""
    ordem = {k: ORDEM_CP[k] for k in destinos_proprios if k in ORDEM_CP}
    ordem.update(ORDEM_CP if cp else ORDEM_CRANIO if cranio else {})
    pares_ts = {k: pares[k] for k in ordem if k in pares}
    for chave in PAROTIDAS:
        if chave in pares:
            pares[chave + "@ts"] = pares.pop(chave)
    for task, fontes in ELEITAS.items():
        mapa = cruas.get(task)
        if mapa is None:
            continue
        if task in SUFIXOS and task in avulsas:
            for k in mapa:
                pares[k+"@"+SUFIXOS[task]] = (mapa, k)
        for k in fontes:
            if task in SUFIXOS and not cp and k not in destinos_proprios:
                continue
            rotulo = "seminal_vesicle" if k == "seminal_vesicles" else k
            if rotulo in mapa and _tem_volume((mapa, rotulo)):
                pares[k] = (mapa, rotulo)
        if task == "cads_558" and (cp or "larynx" in destinos_proprios):
            for k in PARTES_LARINGE:
                if k in mapa:
                    pares[k] = (mapa, k)
    eleicoes = {}
    extras = extras or {}
    for chave, candidatas in ordem.items():
        pares.pop(chave, None)
        for modelo in candidatas:
            if modelo == QUIASMA:
                if (extras.get("origem") or {}).get(chave) != QUIASMA:
                    continue
                par = (extras["orgaos"], chave)
            elif modelo == TS:
                par = pares_ts.get(chave)
            else:
                if modelo == BUTI:
                    mapa = extras.get("reservas", {})
                    if (extras.get("origem") or {}).get(chave) == BUTI:
                        mapa = extras["orgaos"]
                else:
                    mapa = cruas.get(modelo)
                par = (mapa, chave) if mapa is not None and chave in mapa else None
            if _tem_volume(par):
                pares[chave] = par
                eleicoes[chave] = (BUTI if candidatas[0] == QUIASMA != modelo else candidatas[0], modelo)
                break
    return eleicoes
