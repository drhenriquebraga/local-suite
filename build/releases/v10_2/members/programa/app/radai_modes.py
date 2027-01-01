# -*- coding: utf-8 -*-

import re


AJUDA_PROSTATA_CADS = "No protocolo Próstata, ProstaticArea_ai reúne os contornos da próstata do TotalSegmentator e da CADS 556. A CADS 556 também fornece as duas vesículas seminais em uma estrutura separada, SeminalVes_ai."
AVISO_CADS_TC_INTEIRA = "Selecione a CADS 556 manualmente para processar a TC inteira. Esse processamento pode demorar mais."


ANATOMIA = "anatomia"
MARCADO = "marcado"
PROTOCOLO = "protocolo"
FAST = "fast"
ESTUDO = "estudo"
ATOS_DECLARADOS = (MARCADO, ESTUDO)


def complementos_hepaticos_mr(cruas, modalidade="CT", modo="auto"):
    if _modalidade(modalidade) != "MR":
        return ()
    liver = ((cruas or {}).get("total_mr") or {}).get("liver")
    if liver is None or not getattr(liver, "any", lambda: False)():
        return ()
    return ("liver_segments_mr", "liver_lesions_mr")

PADRAO = "padrao"


CABECA_PESCOCO = "cabeca_pescoco"
TORAX = "torax"
ABDOME = "abdome"
PELVE = "pelve"
MEMBROS = "membros"

REGIOES = (CABECA_PESCOCO, TORAX, ABDOME, PELVE, MEMBROS)

CRANIO = "cranio"
TOPOGRAFIAS = (CRANIO, CABECA_PESCOCO, TORAX, ABDOME, PELVE, MEMBROS)

ROTULO_REGIAO = {
    CRANIO: u"crânio",
    CABECA_PESCOCO: u"cabeça e pescoço",
    TORAX: u"tórax",
    ABDOME: u"abdome",
    PELVE: u"pelve",
    MEMBROS: u"membros",
}


BASE_DA_MODALIDADE = {"CT": "total_v3", "MR": "total_mr"}


def base_de(modalidade):
    return BASE_DA_MODALIDADE.get(_modalidade(modalidade), "total_v3")


def _modalidade(v):
    m = str(v or "").strip().upper()
    return "MR" if m in ("MR", "MRI", "RM") else "CT"


def _cabe_na_modalidade(item, mod):
    c = item.get("modalidade")
    return (c is None) or (_modalidade(c) == mod)


TASKS_CP = ("head_glands_cavities", "headneck_bones_vessels", "cubero_hn", "cads_558")

TASKS_POR_TOPOGRAFIA = {
    CRANIO: ("head_glands_cavities",),
    CABECA_PESCOCO: TASKS_CP,
    TORAX: ("trunk_cavities", "breasts", "pleural_pericard_effusion"),
    ABDOME: ("trunk_cavities",),
    PELVE: ("trunk_cavities",),
    MEMBROS: (),
}

# GUARDA: esta fica fora da tabela acima. A tabela é conferida contra a lista de detecções, e o Vigia
# para quando ela traz uma; o nódulo no tórax entra por `tasks_do_nodulo`, que só responde por ele.
TASKS_DO_NODULO = ("lung_nodules",)

ACHADOS_SEM_DECLARAR = frozenset(("lung_nodules",))

CORACAO_MINIMO_CM3 = 100.0
TASKS_DO_CORACAO_SEM_TORAX = ("trunk_cavities",)

TASKS_POR_TOPOGRAFIA_MR = {
    CRANIO: (),
    CABECA_PESCOCO: (),
    TORAX: (),
    ABDOME: (),
    PELVE: (),
    MEMBROS: (),
}


def tabela_da_modalidade(modalidade):
    return (TASKS_POR_TOPOGRAFIA_MR if _modalidade(modalidade) == "MR"
            else TASKS_POR_TOPOGRAFIA)


MOTORES = (
    {"cod": "cads", "rotulo": u"CADS",
     "lento": True, "modalidade": "CT",
     "ajuda": u"As estruturas de cada modelo de comparação saem num RTSTRUCT próprio, com o nome do modelo."},
    {"cod": "nv", "rotulo": u"NV-Segment-CT",
     "lento": True, "modalidade": "CT",
     "ajuda": u"As estruturas de cada modelo de comparação saem num RTSTRUCT próprio, com o nome do modelo."},
    {"cod": "mse", "rotulo": u"MOOSE",
     "lento": False, "modalidade": "CT",
     "ajuda": u"As estruturas de cada modelo de comparação saem num RTSTRUCT próprio, com o nome do modelo."},
    {"cod": "hnlnl", "rotulo": u"Níveis cervicais",
     "lento": False, "regiao": CABECA_PESCOCO, "modalidade": "CT",
     "caixa": "Níveis cervicais individuais de Ia a VIIb, com os nomes de Grégoire.",
     "ajuda": "Weissmann et al. (2023, CC0). O AUTO de cabeça e pescoço e os dois protocolos solicitam 18 níveis individuais para revisão médica. Para escolher níveis específicos, crie um protocolo próprio."},
    {"cod": "cranio_ct", "rotulo": u"Encéfalo em TC", "lento": False,
     "regiao": CRANIO, "modalidade": "CT", "no_full": True,
     "caixa": (u"Encéfalo em TC — tronco encefálico, quiasma, cerebelo, "
               u"ventrículos e linha média; só com o encéfalo no campo"),
     "ajuda": (u"Tronco encefálico e quiasma óptico (FULL e STUDY); cerebelo, "
               u"ventrículos e linha média (só FULL). Só com o encéfalo no "
               u"campo. Pesos MIT (Buti et al. 2025)")},
)

MOTORES_NO_FULL = tuple(m["cod"] for m in MOTORES if m.get("no_full"))
MOTORES_DO_AUTO_POR_REGIAO = {CRANIO: ("cranio_ct",),
                              CABECA_PESCOCO: ("cranio_ct",)}


def motores_do_auto(regioes, modalidade="CT"):
    if _modalidade(modalidade) != "CT":
        return ()
    fora = []
    for r in (regioes or ()):
        for c in MOTORES_DO_AUTO_POR_REGIAO.get(r, ()):
            if c not in fora:
                fora.append(c)
    return tuple(fora)


MOT_POR_COD = dict((m["cod"], m) for m in MOTORES)


def motores_da_escolha(marcados, modalidade="CT"):
    mod = _modalidade(modalidade)
    pedidos = set(normalizar_escolhidas(marcados))
    return tuple(m["cod"] for m in MOTORES
                 if m["cod"] in pedidos and _cabe_na_modalidade(m, mod))


def ajuda_do_motor(cod, alimentam=None):
    m = MOT_POR_COD.get(cod)
    if m is None:
        return u""
    base = m.get("ajuda") or u""
    if alimentam is None:
        return base
    if cod in set(alimentam):
        frase = (u"Ele entrega estrutura que entra no conjunto final.")
    else:
        frase = (u"Nenhuma estrutura dele entra no conjunto final: ele roda "
                 u"só quando marcado, num arquivo separado.")
    return (base + u"\n" + frase) if base else frase



def _item_de_task(t, d, achados, permitidas, est, contraste, entregues,
                  recorte_no_corpo, topografia=None, sugerida=False):
    def _rt():
        try:
            import radai_tasks as _m
            return _m
        except Exception:
            return None
    rt = _rt()
    custo = rotulo_custo = None
    ficha = []
    vel = None
    if rt is not None:
        try:
            custo = rt.custo_relativo(t)
            rotulo_custo = rt.ROTULO_CUSTO.get(custo, u"") if custo else u""
        except Exception:
            custo, rotulo_custo = None, u""
        try:
            ficha = rt.ficha(t, entregues=(entregues or {}).get(t),
                             recorte_no_corpo=recorte_no_corpo)
        except Exception:
            ficha = []
        try:
            vel = rt.velocidade(t)
        except Exception:
            vel = None
    e = est.get(t) or {}
    return {
        "task": t,
        "rotulo": (d or {}).get("rotulo") or e.get("rotulo") or t,
        "achado": t in achados,
        "permitida": (None if permitidas is None
                      else bool(t in (permitidas or ()))),
        "disponivel": e.get("disponivel"),
        "porque_nao": e.get("porque_nao") or u"",
        "sugerida": bool(sugerida) and t not in achados
                    and not (permitidas is not None
                             and t not in (permitidas or ())),
        "datasets": list((d or {}).get("datasets") or ()),
        "classes": (d or {}).get("classes"),
        "mb": (d or {}).get("mb"),
        "contraste": contraste.get(t) or "",
        "regiao": topografia,
        "custo": custo,
        "custo_rotulo": rotulo_custo or u"",
        "velocidade": (vel or {}).get("tag"),
        "velocidade_medida": bool((vel or {}).get("medida")),
        "velocidade_rotulo": (rt.rotulo_de_velocidade(vel)
                              if (rt is not None and vel) else u""),
        "ficha": ficha,
    }


def item_da_base(modalidade="CT", catalogo=None, entregues=None,
                 recorte_no_corpo=None, contraste=None):
    t = base_de(modalidade)
    d = None
    for x in (catalogo or ()):
        if x.get("task") == t:
            d = x
    if contraste is None:
        try:
            import radai_tasks as _rt
            contraste = getattr(_rt, "CONTRASTE_TASK", {})
        except Exception:
            contraste = {}
    return _item_de_task(t, d, set(), None, {}, dict(contraste or {}),
                         entregues, recorte_no_corpo)



def _filtrar(fora, mod, permitidas=None, catalogo=None):
    if permitidas is not None:
        fora = [t for t in fora if t in permitidas]
    if catalogo:
        por_nome = dict((d.get("task"), d) for d in catalogo)
        fora = [t for t in fora
                if t not in por_nome
                or _modalidade(por_nome[t].get("modalidade")) == mod]
    return fora


def _coracao_fora_do_torax(regioes, coracao_cm3, mod):
    if mod != "CT" or TORAX in set(regioes or ()):
        return ()
    try:
        cm3 = float(coracao_cm3)
    except (TypeError, ValueError):
        return ()
    return TASKS_DO_CORACAO_SEM_TORAX if cm3 >= CORACAO_MINIMO_CM3 else ()


def tasks_do_nodulo(regioes, modalidade="CT", permitidas=None, catalogo=None):
    """A busca de nódulos, em toda TC com tórax reconhecido. Os vasos em volta deles saem só no SBRT de tórax."""
    mod = _modalidade(modalidade)
    if mod != "CT" or TORAX not in set(regioes or ()):
        return ()
    return tuple(_filtrar(TASKS_DO_NODULO, mod, permitidas, catalogo))


def tasks_da_topografia(regioes, modalidade="CT", permitidas=None, achados=(),
                        catalogo=None, coracao_cm3=None):
    mod = _modalidade(modalidade)
    regioes = set(regioes or ())
    achados = set(achados or ())
    tabela = tabela_da_modalidade(mod)
    fora = [base_de(mod)]
    for r in TOPOGRAFIAS:
        if r not in regioes:
            continue
        for t in tabela.get(r, ()):
            if t and t not in fora:
                fora.append(t)
    for t in _coracao_fora_do_torax(regioes, coracao_cm3, mod):
        if t not in fora:
            fora.append(t)
    fora = tuple(_filtrar(fora, mod, permitidas, catalogo))
    conferir_regra_a(ANATOMIA, fora, achados)
    return fora


DENTES_NO_ESTUDO = False
_TASKS_DA_CABECA = ("oculomotor_muscles", "craniofacial_structures", "head_muscles")
TASKS_DO_ESTUDO_ANATOMICO = {
    CRANIO: _TASKS_DA_CABECA,
    CABECA_PESCOCO: ("headneck_muscles",) + _TASKS_DA_CABECA,
    TORAX: ("lung_vessels", "vertebrae_body", "abdominal_muscles"),
    ABDOME: ("liver_segments", "vertebrae_body", "abdominal_muscles"),
    PELVE: ("abdominal_muscles",),
    MEMBROS: (),
}


def _coluna_na_rm(cruas):
    base = (cruas or {}).get("total_mr") or {}
    return any(getattr(base.get(k), "any", lambda: False)() for k in ("vertebrae", "sacrum", "intervertebral_discs"))


def tasks_do_estudo_anatomico(regioes, modalidade="CT", permitidas=None, achados=(), catalogo=None, cruas=None):
    """O que o Estudo Anatômico roda além do AUTO. Na RM o fígado entra por `complementos_hepaticos_mr`."""
    mod, regioes, fora = _modalidade(modalidade), set(regioes or ()), []
    if mod == "MR":
        fora = ["vertebrae_mr"] if _coluna_na_rm(cruas) else []
    else:
        for r in TOPOGRAFIAS:
            if r in regioes:
                fora.extend(t for t in TASKS_DO_ESTUDO_ANATOMICO[r] if t not in fora)
        if DENTES_NO_ESTUDO and regioes & {CRANIO, CABECA_PESCOCO}:
            fora.append("teeth")
    fora = tuple(_filtrar(fora, mod, permitidas, catalogo))
    conferir_regra_a(ESTUDO, fora, achados)
    return fora


def tasks_do_modo(modo, modalidade="CT", regioes=(), escolhidas=(),
                  permitidas=None, achados=(), catalogo=None):
    if str(modo or "").strip().lower() != PADRAO:
        raise ValueError(
            u"os modos Personalizado e Completo da v8.1 sairam em 24/09/2026 "
            u"(v8.2): o «Rodar agora» roda o modo da serie -- AUTO ou "
            u"PERSONALIZADO (MODOS_DA_SERIE, tasks_do_personalizado) -- e o "
            u"Vigia, a tabela por topografia (tasks_da_topografia). Pedido: %r"
            % (modo,))
    return tasks_da_topografia(regioes, modalidade, permitidas=permitidas,
                               achados=achados, catalogo=catalogo)





class AchadoSemPedido(Exception):
    pass


def conferir_regra_a(origem, tasks, achados):
    o = str(origem or "").strip().lower()
    if o in ATOS_DECLARADOS:
        return
    intrusas = sorted(set(tasks or ()) & set(achados or ()))
    if intrusas:
        raise AchadoSemPedido(
            u"a lista montada por %s trouxe %d task(s) de achado sem ninguem "
            u"ter pedido: %s. O que roda por omissao nao procura achado -- a "
            u"regra 6 (13/09/2026) permite deteccao POR ATO DECLARADO, que e "
            u"a chave da task ligada no PERSONALIZADO do «Rodar agora» ou a "
            u"escolha de um protocolo que a declara em `achados`. O "
            u"Vigia nao le task do config. Nao e pela tabela por topografia "
            u"(TASKS_POR_TOPOGRAFIA), nem pela pre-marcacao de um estudo, nem "
            u"pelo que um protocolo arrasta."
            % (o or u"(origem vazia)", len(intrusas), ", ".join(intrusas)))


def descricao_da_escolha(origem, tasks=(), achados=(), protocolos=()):
    o = str(origem or "").strip().lower()
    quem = {MARCADO: u"marcado na tela",
            ESTUDO: u"protocolo de estudo (Reconstrucoes 3D)",
            ANATOMIA: u"pela anatomia",
            PROTOCOLO: u"arrastado pelo protocolo",
            FAST: u"pela anatomia"}.get(o, o or u"?")
    txt = u"%s: %d biblioteca(s)" % (quem, len(tasks or ()))
    prot = [p for p in normalizar_escolhidas(protocolos)]
    if prot:
        txt += u" | protocolos: %s" % u", ".join(prot)
    achou = sorted(set(tasks or ()) & set(achados or ()))
    if achou:
        txt += (u" | ACHADO: %s — rodando porque %s"
                % (u", ".join(achou),
                   u"foi marcado" if o == MARCADO
                   else u"o estudo 3D foi pedido" if o == ESTUDO else u"?"))
    return txt




MODO_AUTO = "auto"
MODO_PERSO = "perso"
MODOS_DA_SERIE = (MODO_AUTO, MODO_PERSO)
MODO_DE_FABRICA = MODO_AUTO


def normalizar_modo(valor):
    v = str(valor or "").strip().lower()
    if v in ("personalizado", "personalizar", "custom"):
        v = MODO_PERSO
    return v if v in MODOS_DA_SERIE else MODO_DE_FABRICA


PROTOCOLOS = (
    {"cod": "cranio", "rotulo": u"Crânio", "modalidade": "CT",
     "ajuda": (u"Olhos, cristalinos, nervos, quiasma e tratos ópticos, hipófise e haste, "
               u"condutos auditivos, encéfalo e tronco encefálico."),
     "tasks": ("head_glands_cavities",),
     "motores": ("cranio_ct",)},
    {"cod": "cabeca_pescoco_simples", "rotulo": u"Cabeça e Pescoço Simples",
     "modalidade": "CT", "ajuda": u"Inclui os 18 níveis cervicais individuais e as parótidas do Cubero.",
     "tasks": TASKS_CP,
     "motores": ("hnlnl", "cranio_ct")},
    {"cod": "cabeca_pescoco", "rotulo": u"Cabeça e Pescoço Avançado",
     "modalidade": "CT",
     "ajuda": 'Inclui o protocolo Simples e as duas orelhas internas. O STUDY inclui os esternocleidomastoideos, os platismas e os escalenos anteriores, médios e posteriores dos dois lados.',
     "tasks": TASKS_CP + ("headneck_muscles",),
     "motores": ("hnlnl", "cranio_ct")},
    {"cod": "torax", "rotulo": u"Tórax", "modalidade": "CT",
     "ajuda": u"Pulmões, coração, traqueia, esôfago, grandes vasos e nódulos pulmonares.",
     "tasks": ("trunk_cavities", "pleural_pericard_effusion", "lung_nodules"),
     "motores": (), "achados": ("lung_nodules",)},
    {"cod": "mama", "rotulo": u"Mama", "modalidade": "CT",
     "ajuda": "Ambas as mamas, tórax, estômago, fígado, baço, ventrículo esquerdo e coronária descendente anterior.",
     "tasks": ("trunk_cavities", "breasts", "pleural_pericard_effusion", "moose_lv"),
     "motores": (), "expande": "mama"},
    # GUARDA: código com chave é uma escolha dentro dela. Não vira linha própria em lista nenhuma.
    {"cod": "mama_direita", "rotulo": u"Mama Direita", "modalidade": "CT", "chave": "mama",
     "ajuda": u"Ambas as mamas, tórax, estômago, fígado e coronária descendente anterior. Baço e ventrículos não saem.",
     "tasks": ("trunk_cavities", "breasts", "pleural_pericard_effusion"), "motores": ()},
    {"cod": "mama_esquerda", "rotulo": u"Mama Esquerda", "modalidade": "CT", "chave": "mama",
     "ajuda": u"Ambas as mamas, tórax, estômago, baço, ventrículo esquerdo e coronária descendente anterior. O fígado não sai.",
     "tasks": ("trunk_cavities", "breasts", "pleural_pericard_effusion", "moose_lv"), "motores": ()},

    {"cod": "torax_mama", "rotulo": u"Tórax / Mama", "modalidade": "CT", "legado": True,
     "ajuda": 'Segmenta mamas, cavidades torácicas, grandes vasos e nódulos pulmonares.',
     "tasks": ("trunk_cavities", "breasts", "pleural_pericard_effusion", "lung_nodules"),
     "motores": (), "achados": ("lung_nodules",)},
    {"cod": "sbrt", "rotulo": u"SBRT Pulmão / Fígado", "modalidade": "CT",
     "legado": True,
     "ajuda": (u"A cavidade do tronco, a glândula mamária, o derrame e os "
               u"segmentos hepáticos, estes num arquivo próprio."),
     "tasks": ("trunk_cavities", "breasts", "liver_segments",
               "pleural_pericard_effusion", "lung_nodules", "lung_vessels"),
     "motores": (), "achados": ("lung_nodules",)},
    {"cod": "sbrt_pulmao", "rotulo": u"SBRT de tórax", "modalidade": "CT",
     "ajuda": (u"Cavidades torácicas, mamas, derrames e nódulos pulmonares, com as artérias e veias do pulmão num cubo de "
               u"10 cm em volta de cada nódulo. Sem nódulo encontrado, não saem vasos do pulmão."),
     "tasks": ("trunk_cavities", "breasts", "pleural_pericard_effusion", "lung_nodules", "lung_vessels"),

     "motores": (), "achados": ("lung_nodules",)},
    {"cod": "sbrt_figado", "rotulo": u"SBRT de fígado", "modalidade": "CT",
     "ajuda": u"Cavidade abdominal e os oito segmentos hepáticos suavizados no STUDY.",
     "tasks": ("trunk_cavities", "liver_segments"),
     "motores": ()},
    {"cod": "abdome", "rotulo": u"Abdômen", "modalidade": "CT",
     "ajuda": 'Segmenta a cavidade abdominal, os segmentos hepáticos e a musculatura abdominal.',
     "tasks": ("trunk_cavities", "liver_segments", "abdominal_muscles"),
     "motores": ()},
    {"cod": "pelve", "rotulo": u"Pelve", "modalidade": "CT",
     "ajuda": (u"A cavidade abdominal, de onde saem a Bag_Bowel_OAR (no OAR; "
               u"a Bag_Bowel fica só no FULL) e o Anus_ai, recortado da "
               u"Bag_Bowel abaixo do osso pélvico. A prótese de quadril é "
               u"task avulsa, só quando pedida."),
     "tasks": ("trunk_cavities",),
     "motores": ()},
    {"cod": "prostata", "rotulo": "Próstata", "modalidade": "CT",
     "ajuda": AJUDA_PROSTATA_CADS,
     "tasks": ("trunk_cavities", "cads_556_prostate"), "motores": (), "expande": "prostata"},
    {"cod": "coluna", "rotulo": u"Coluna", "modalidade": "CT",
     "ajuda": (u"Cada vértebra do campo sai numa ROI própria. Marque as vértebras-alvo, como as metástases: elas saem em tons "
               u"de vermelho, as demais em cor de osso. Saem também os corpos vertebrais, os discos, a medula, a cauda equina "
               u"e os órgãos vizinhos da coluna."),
     "tasks": ("trunk_cavities", "vertebrae_body"),
     "motores": (), "expande": "vertebras"},
    # GUARDA: em `neuro` ficam as tarefas do NEURO RT. Elas não são redes desta base e nunca entram em `tasks`.
    {"cod": "snc_rm", "rotulo": "Órgãos de risco do crânio", "modalidade": "MR",
     "ajuda": "Tronco encefálico, hipocampos, cerebelo, ventrículos, tálamos, amígdalas e globos pálidos, em T1 com ou sem contraste.",
     "tasks": (), "motores": (), "especialista": "neuro_rt", "neuro": ("neuro_oars",)},
    {"cod": "neuro_completa_rm", "rotulo": "Neuroanatomia completa", "modalidade": "MR",
     "ajuda": "102 regiões do encéfalo pelo atlas anatômico, em T1: giros, lobos, núcleos, cerebelo e quiasma óptico.",
     "tasks": (), "motores": (), "especialista": "neuro_rt", "neuro": ("neuro_atlas",)},
    {"cod": "neuro_nucleos_rm", "rotulo": "Córtex, núcleos e ventrículos", "modalidade": "MR",
     "ajuda": "32 estruturas do encéfalo em T1: córtex, substância branca, núcleos da base, ventrículos e cerebelo.",
     "tasks": (), "motores": (), "especialista": "neuro_rt", "neuro": ("neuro_anatomia",)},
    {"cod": "hipocampos_rm", "rotulo": "Hipocampos", "modalidade": "MR",
     "ajuda": "Só os dois hipocampos, em T1 com ou sem contraste.",
     "tasks": (), "motores": (), "especialista": "neuro_rt", "neuro": ("neuro_hipocampos",)},
    {"cod": "quiasma_rm", "rotulo": "Quiasma óptico", "modalidade": "MR",
     "ajuda": "Só o quiasma óptico, em T1, pelo atlas anatômico. A hipófise não sai em RM.",
     "tasks": (), "motores": (), "especialista": "neuro_rt", "neuro": ("neuro_quiasma",)},
    {"cod": "metastases_rm", "rotulo": "Metástases cerebrais", "modalidade": "MR",
     "ajuda": "Metástases em T1 com contraste, os vasos em volta delas e os órgãos de risco do encéfalo.",
     "tasks": (), "motores": (), "especialista": "neuro_rt", "neuro": ("neuro_oars", "neuro_metastases", "neuro_vasos")},
    {"cod": "glioma_rm", "rotulo": "Glioma antes da cirurgia", "modalidade": "MR",
     "ajuda": "Glioblastoma em T1 com contraste e os órgãos de risco do encéfalo. O glioma de baixo grau, em FLAIR, e o glioma com quatro sequências ficam em Achados de volumes de interesse.",
     "tasks": (), "motores": (), "especialista": "neuro_rt", "neuro": ("neuro_oars", "neuro_gbm")},
    {"cod": "glioma_pos_rm", "rotulo": "Glioma depois da cirurgia", "modalidade": "MR",
     "ajuda": "O tumor que restou depois da cirurgia, em T1 com contraste, e os órgãos de risco do encéfalo.",
     "tasks": (), "motores": (), "especialista": "neuro_rt", "neuro": ("neuro_oars", "neuro_gbm_pos")},
    {"cod": "meningioma_rm", "rotulo": "Meningioma", "modalidade": "MR",
     "ajuda": "Meningioma em T1 com contraste e os órgãos de risco do encéfalo.",
     "tasks": (), "motores": (), "especialista": "neuro_rt", "neuro": ("neuro_oars", "neuro_meningioma")},
    {"cod": "coluna_rm", "rotulo": u"Coluna", "modalidade": "MR",
     "ajuda": (u"Cada vértebra do campo sai numa ROI própria. Marque as vértebras-alvo: elas saem em tons de vermelho, "
               u"as demais em cor de osso. Saem também a medula e a cauda equina."),
     "tasks": ("vertebrae_mr",),
     "motores": (), "expande": "vertebras"},
    {"cod": "abdome_rm", "rotulo": u"Abdômen", "modalidade": "MR",
     "ajuda": 'Segmenta os oito segmentos hepáticos.',
     "tasks": ("liver_segments_mr",),
     "motores": ()},
    # GUARDA: estes dois saem inteiros da base, que já roda em toda série. Por isso não arrastam tarefa nenhuma.
    {"cod": "pelve_rm", "rotulo": "Próstata e pelve", "modalidade": "MR",
     "ajuda": "Próstata, bexiga, cólon, intestino delgado, sacro, ossos da pelve e cabeças femorais, em RM.",
     "tasks": (), "motores": (), "so_base": True},
    {"cod": "corpo_rm", "rotulo": "Corpo inteiro", "modalidade": "MR",
     "ajuda": "Os órgãos do tórax, do abdome e da pelve que aparecem na RM, com a medula.",
     "tasks": (), "motores": (), "so_base": True},
)

PROT_POR_COD = dict((p["cod"], p) for p in PROTOCOLOS)

DEPENDENCIAS_AO_LIGAR = {}



SO_COM = {"lung_vessels": "lung_nodules"}


def achados_declarados(cods, modalidade=None):
    """Detecções que fazem parte do protocolo escolhido."""
    return {t for c in normalizar_protocolos(cods, modalidade) for t in PROT_POR_COD[c].get("achados", ())}


def ao_ligar(task):
    return tuple(DEPENDENCIAS_AO_LIGAR.get(str(task or ""), ()))


LIGADAS_DE_FABRICA_NO_PERSO = {"CT": ("trunk_cavities",
                                      "pleural_pericard_effusion")}
TASK_DO_PERICARDIO = "trunk_cavities"
FRASE_DO_PERICARDIO_DESLIGADO = (
    u"a chave da trunk_cavities foi DESLIGADA %s no PERSONALIZADO: o "
    u"Heart_ai desta serie sai SEM pericardio (so os rotulos cardiacos do "
    u"modelo) -- e o unico caso, numa TC, em que isso acontece por ato")
QUEM_DESLIGOU_A_MAO = u"a mao"


def quem_desligou_o_pericardio(chaves, modalidade="CT", protocolos=(),
                               protocolos_3d=()):
    if not pericardio_desligado_a_mao(chaves, modalidade):
        return u""
    try:
        mod = _modalidade(modalidade)
        rt = normalizar_protocolos(protocolos, mod)
        p3 = normalizar_protocolos_3d(protocolos_3d, mod)
    except Exception:
        return QUEM_DESLIGOU_A_MAO
    if rt and not any(TASK_DO_PERICARDIO in (PROT_POR_COD[c].get("tasks")
                                             or ()) for c in rt):
        return u"pelo protocolo %s" % u", ".join(
            u"«%s»" % PROT_POR_COD[c]["rotulo"] for c in rt)
    if p3 and not rt:
        return u"pelo protocolo das Reconstrucoes 3D %s" % u", ".join(
            u"«%s»" % PROT_3D_POR_COD[c]["rotulo"] for c in p3)
    return QUEM_DESLIGOU_A_MAO


def frase_do_pericardio_desligado(chaves, modalidade="CT", protocolos=(),
                                  protocolos_3d=()):
    quem = quem_desligou_o_pericardio(chaves, modalidade, protocolos,
                                      protocolos_3d)
    return (FRASE_DO_PERICARDIO_DESLIGADO % quem) if quem else u""


PROTOCOLOS_SEM_EXTRAS_DE_TRONCO = frozenset(("cabeca_pescoco_simples", "cabeca_pescoco"))


def ligadas_de_fabrica(modalidade="CT", protocolos=()):
    protocolos = set(normalizar_protocolos(protocolos, modalidade))
    if protocolos and protocolos <= PROTOCOLOS_SEM_EXTRAS_DE_TRONCO:
        return ()
    return tuple(LIGADAS_DE_FABRICA_NO_PERSO.get(_modalidade(modalidade), ()))


def pericardio_desligado_a_mao(chaves, modalidade="CT"):
    try:
        return bool(TASK_DO_PERICARDIO in ligadas_de_fabrica(modalidade)
                    and normalizar_chaves(chaves).get(TASK_DO_PERICARDIO)
                    == 0)
    except Exception:
        return False


def conferir_protocolos(catalogo=None, achados=()):
    import radai_tasks
    por_nome = dict((d["task"], d)
                    for d in (list(catalogo or radai_tasks.CATALOGO) + radai_tasks.EXTERNAS))
    ruins, vistos = [], set()
    for p in PROTOCOLOS:
        ts = tuple(p.get("tasks") or ())
        ms = tuple(p.get("motores") or ())
        if p["cod"] in vistos:
            ruins.append(u"`%s` aparece duas vezes" % p["cod"])
        vistos.add(p["cod"])
        if not ts and not ms and not p.get("especialista") and not p.get("so_base"):
            ruins.append(u"`%s` nao arrasta task nem motor" % p["cod"])
            continue
        fantasmas = [t for t in ts if t not in por_nome]
        if fantasmas:
            ruins.append(u"`%s` arrasta %s, fora do catalogo"
                         % (p["cod"], u", ".join(fantasmas)))
        outra = [t for t in ts if t in por_nome and _modalidade(
            por_nome[t].get("modalidade")) != _modalidade(p.get("modalidade"))]
        if outra:
            ruins.append(u"`%s` (%s) arrasta task de outra modalidade: %s"
                         % (p["cod"], p.get("modalidade"), u", ".join(outra)))
        mfant = [m for m in ms if m not in MOT_POR_COD]
        if mfant:
            ruins.append(u"`%s` liga o motor %s, que nao existe"
                         % (p["cod"], u", ".join(mfant)))
        if base_de(p.get("modalidade")) in ts:
            ruins.append(u"`%s` arrasta a base, que ja roda sempre" % p["cod"])
    if ruins:
        raise ValueError(u"protocolo inconsistente: %s" % u"; ".join(ruins))
    for p in PROTOCOLOS:
        conferir_regra_a(PROTOCOLO, set(p.get("tasks") or ()) - set(p.get("achados") or ()), achados)
    for t, deps in DEPENDENCIAS_AO_LIGAR.items():
        conferir_regra_a(PROTOCOLO, deps, achados)


def tasks_do_preset(p):
    tasks = p.get("tasks") or ()
    if p["cod"] == "prostata":
        from radai_v9_motores import CAIXA_DA_VESICULA
        if CAIXA_DA_VESICULA is None:
            return tuple(t for t in tasks if t != "cads_556_prostate")
    return tasks


def protocolos_de(modalidade="CT", com_opcoes=False):
    """Um por chave da tela. com_opcoes traz também os códigos escolhidos dentro de uma chave."""
    mod = _modalidade(modalidade)
    fora = []
    for p in PROTOCOLOS:
        if p.get("legado") or (p.get("chave") and not com_opcoes) or not _cabe_na_modalidade(p, mod):
            continue
        ajuda = p.get("ajuda") or u""
        if p["cod"] == "prostata":
            from radai_v9_motores import CAIXA_DA_VESICULA
            if CAIXA_DA_VESICULA is None:
                ajuda = AVISO_CADS_TC_INTEIRA
        fora.append({
            "cod": p["cod"], "rotulo": p["rotulo"],
            "ajuda": ajuda, "expande": p.get("expande") or "", "chave": p.get("chave") or "",
            "modalidade": _modalidade(p.get("modalidade")),
            "tasks": list(tasks_do_preset(p)), "achados": list(p.get("achados") or ()),
            "neuro": list(p.get("neuro") or ()),
            "motores": [m for m in (p.get("motores") or ())
                        if m in MOT_POR_COD
                        and _cabe_na_modalidade(MOT_POR_COD[m], mod)],
        })
    return tuple(fora)


def normalizar_protocolos(valor, modalidade=None):
    mod = _modalidade(modalidade) if modalidade else None
    pedidos = set(c.lower() for c in normalizar_escolhidas(valor))
    return tuple(p["cod"] for p in PROTOCOLOS
                 if p["cod"] in pedidos
                 and (mod is None or _cabe_na_modalidade(p, mod)))


def tasks_dos_protocolos(cods, modalidade="CT", permitidas=None, achados=(),
                         catalogo=None):
    mod = _modalidade(modalidade)
    fora = [base_de(mod)]
    arrastadas = []
    for c in normalizar_protocolos(cods, mod):
        for t in tasks_do_preset(PROT_POR_COD[c]):
            if t not in arrastadas:
                arrastadas.append(t)
    conferir_regra_a(PROTOCOLO, set(arrastadas) - achados_declarados(cods, mod), achados)
    for t in arrastadas:
        if t not in fora:
            fora.append(t)
    return tuple(_filtrar(fora, mod, permitidas, catalogo))


def motores_dos_protocolos(cods, modalidade="CT"):
    mod = _modalidade(modalidade)
    pedidos = set()
    for c in normalizar_protocolos(cods, mod):
        pedidos.update(PROT_POR_COD[c].get("motores") or ())
    return tuple(m["cod"] for m in MOTORES
                 if m["cod"] in pedidos and _cabe_na_modalidade(m, mod))


def normalizar_chaves(valor):
    fora = {}
    if not isinstance(valor, dict):
        return fora
    for k, v in valor.items():
        t = str(k or "").strip()
        if not t:
            continue
        if isinstance(v, bool):
            fora[t] = 1 if v else 0
            continue
        s = str(v).strip().lower()
        if s in ("1", "true", "sim", "on"):
            fora[t] = 1
        elif s in ("0", "false", "nao", "não", "off"):
            fora[t] = 0
    return fora


def tasks_do_personalizado(protocolos=(), chaves=None, modalidade="CT",
                           permitidas=None, achados=(), catalogo=None, marcadas=()):
    mod = _modalidade(modalidade)
    base = base_de(mod)
    ch = normalizar_chaves(chaves)
    arrastadas = []
    for c in normalizar_protocolos(protocolos, mod):
        for t in tasks_do_preset(PROT_POR_COD[c]):
            if t not in arrastadas:
                arrastadas.append(t)
    de_fabrica = [t for t in ligadas_de_fabrica(mod, protocolos) if t not in arrastadas]
    conferir_regra_a(PROTOCOLO, set(arrastadas + de_fabrica) - achados_declarados(protocolos, mod), achados)
    fora = [base]
    for t in arrastadas + de_fabrica:
        if ch.get(t, 1) and t not in fora:
            fora.append(t)
    for t, par in SO_COM.items():
        if {t, par} <= set(arrastadas) and t in fora and par not in fora and t not in marcadas:
            fora.remove(t)
            ch.pop(t, None)
    for t, v in ch.items():
        if v and t != base and t not in fora:
            fora.append(t)
    dependentes = []
    for t, v in ch.items():
        if v and t not in arrastadas:
            for d in ao_ligar(t):
                if d not in ch and d not in fora and d not in dependentes:
                    dependentes.append(d)
    conferir_regra_a(PROTOCOLO, dependentes, achados)
    fora.extend(dependentes)
    fora = tuple(_filtrar(fora, mod, permitidas, catalogo))
    conferir_regra_a(MARCADO, fora, ())
    return fora


def normalizar_escolhidas(valor):
    if valor is None:
        return ()
    if isinstance(valor, (list, tuple, set, frozenset)):
        itens = list(valor)
    else:
        itens = re.split(r"[,;\s]+", str(valor))
    fora = []
    for t in itens:
        t = str(t or "").strip()
        if t and t not in fora:
            fora.append(t)
    return tuple(fora)


TODAS = "todas"
SAIDA_ROTULOS = "rotulos"
PROTOCOLOS_3D = (
    {"cod": "anatomia_toracica", "rotulo": u"Anatomia Torácica",
     "modalidade": "CT",
     "ajuda": 'Segmenta as tarefas de anatomia torácica no mesmo RTSTRUCT.',
     # GUARDA: a tela pode deixar de oferecer; o pedido que chega com ele continua valendo.
     "legado": True,
     "tasks": ("trunk_cavities", "breasts", "abdominal_muscles",
               "vertebrae_body", "lung_vessels",
               "pleural_pericard_effusion", "lung_nodules"),
     "motores": ()},
)
PROT_3D_POR_COD = dict((p["cod"], p) for p in PROTOCOLOS_3D)

CATEGORIAS_DE_PROTOCOLO = (
    {"cod": "rt", "rotulo": u"PROTOCOLOS RT", "tabela": "PROTOCOLOS"},
    {"cod": "reconstrucoes_3d", "rotulo": u"PROTOCOLOS RECONSTRUÇÕES 3D",
     "tabela": "PROTOCOLOS_3D"},
)


def protocolos_3d_de(modalidade="CT"):
    mod = _modalidade(modalidade)
    return tuple(dict(p, tasks=list(_tasks_do_3d(p, mod)),
                      motores=list(p.get("motores") or ()),
                      saida=SAIDA_ROTULOS)
                 for p in PROTOCOLOS_3D if _cabe_na_modalidade(p, mod))


def _tasks_do_3d(p, mod, catalogo=None):
    if p.get("tasks") != TODAS:
        return tuple(p.get("tasks") or ())
    import radai_tasks
    base = base_de(mod)
    fora = []
    for d in (catalogo or radai_tasks.CATALOGO):
        t = d.get("task")
        if not t or t == base or t in fora:
            continue
        try:
            if radai_tasks.familia_da_task(t) == radai_tasks.familia_da_task(
                    base):
                continue
        except Exception:
            pass
        if _modalidade(d.get("modalidade")) != mod:
            continue
        fora.append(t)
    return tuple(fora)


def normalizar_protocolos_3d(valor, modalidade=None):
    mod = _modalidade(modalidade) if modalidade else None
    pedidos = set(c.lower() for c in normalizar_escolhidas(valor))
    return tuple(p["cod"] for p in PROTOCOLOS_3D
                 if p["cod"] in pedidos
                 and (mod is None or _cabe_na_modalidade(p, mod)))


def tasks_do_estudo_3d(cods, modalidade="CT", permitidas=None, achados=(),
                       catalogo=None):
    mod = _modalidade(modalidade)
    fora = [base_de(mod)]
    for c in normalizar_protocolos_3d(cods, mod):
        for t in _tasks_do_3d(PROT_3D_POR_COD[c], mod, catalogo):
            if t not in fora:
                fora.append(t)
    fora = tuple(_filtrar(fora, mod, permitidas, catalogo))
    conferir_regra_a(ESTUDO, fora, achados)
    return fora


def motores_do_estudo_3d(cods, modalidade="CT"):
    mod = _modalidade(modalidade)
    pedidos = set()
    for c in normalizar_protocolos_3d(cods, mod):
        pedidos.update(PROT_3D_POR_COD[c].get("motores") or ())
    return tuple(m["cod"] for m in MOTORES
                 if m["cod"] in pedidos and _cabe_na_modalidade(m, mod))
