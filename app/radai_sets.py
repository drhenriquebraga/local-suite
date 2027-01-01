# -*- coding: utf-8 -*-

from radai_fontes_v9 import PAROTIDAS, PAROTIDAS_ANTIGAS

# GUARDA: o rotulo (StructureSetLabel) e so o que o TPS mostra; o conjunto se
# reconhece pelo nome do arquivo (`RS_RadAI_...`, `do_arquivo`), que nao muda.
ROTULO_STUDY = "RadAI_STUDY"
ROTULO_STUDY_FAST = "RadAI_STUDY_Fast"
ROTULO_FULL = "RadAI_FULL"
PREFIXO_DO_ROTULO = "RadAI_"
# GUARDA: rotulo que conjunto de geracao anterior traz -> o cod de hoje, para
# o cod_do_rotulo. A lista so cresce: o acervo nao se regrava.
ROTULOS_DE_GERACOES_ANTERIORES = {
    "RadAI_OAR": "oar",
    "RadAI_OAR_Fast": "fast",
    "STUDY_full": "full",
}
PREFIXO_DE_ROTULO_ANTERIOR = "STUDY_"
NOME_NA_TELA = {"oar": u"STUDY", "fast": u"STUDY_Fast", "full": u"FULL"}

CONJUNTOS = (
    {"cod": "oar", "infixo": "", "sufixo": "_ai",
     "nome": ROTULO_STUDY,
     "rotulo": u"entregue ao TPS — seleção do FULL para o plano, TG-263",
     "rotulo_curto": u"STUDY",
     "entregue": True, "agrupado": True, "suavizado": True,
     "desconta": True,
     "motor": "Local Suite / TotalSegmentator",
     "ajuda": (u"Uma seleção do FULL, com as mesmas estruturas byte a byte: "
               u"os órgãos de risco e os compostos que o plano usa (pulmão, "
               u"coluna por segmento, costelas por lado, osso da "
               u"pelve), sem as partes. É o que o plano precisa: contornar "
               u"dose num conjunto com 24 costelas separadas é trabalho "
               u"inútil.")},

    {"cod": "full", "infixo": "FULL_", "sufixo": "_ai",
     "nome": "FULL",
     "rotulo": u"FULL — todo o pós-processamento, partes e compostos",
     "rotulo_curto": "FULL",
     "entregue": False, "agrupado": False, "suavizado": True,
     "desconta": True,
     "motor": "Local Suite / TotalSegmentator",
     "ajuda": ("Cada lobo, cada costela e cada vértebra em separado, E os "
               "compostos, com todo o pós-processamento (refino por "
               "densidade, margens, coração de radioterapia, pele e "
               "parede). É o que a revisão precisa: a mesclada esconde qual "
               "parte saiu ruim — a costela 12 sai com Dice 0,904 e a "
               "primeira com 0,970. O conjunto entregue (STUDY) é uma seleção "
               "deste arquivo, com as mesmas estruturas.")},

    {"cod": "ts", "infixo": "TS_", "sufixo": "_ts",
     "nome": "TotalSegmentator",

     "so_leitura": True,
     "rotulo": "TotalSegmentator cru — sem pós-processamento",
     "rotulo_curto": "TS cru",
     "entregue": False, "agrupado": False, "suavizado": False,
     "cru": True,
     "motor": "TotalSegmentator (rotulos crus)",
     "ajuda": ("A saída do modelo como ela é, sem suavização, sem agrupamento "
               "e sem nome clínico: a linha de base da comparação. A única "
               "mudança é o índice 26, que entra no sacro, para nenhum "
               "arquivo ter Vertebrae_L6.")},

    {"cod": "nv", "infixo": "NV_", "sufixo": "_nv",
     "nome": "NV-Segment-CT",
     "rotulo": "NV-Segment-CT (NVIDIA) — segundo motor",
     "rotulo_curto": "NV-Segment-CT",
     "entregue": False, "agrupado": False, "suavizado": True,
     "motor": "Local Suite / NV-Segment-CT",
     "ajuda": ("Segundo motor, para comparação. Os pesos são da NVIDIA Open "
               "Model License, que permite uso comercial — o cartão do modelo "
               "continua dizendo que é para pesquisa, e não para uso clínico, "
               "e por isso ele sai em arquivo próprio.")},

    {"cod": "cads", "infixo": "CADS_", "sufixo": "_cds",
     "nome": "CADS",
     "rotulo": "CADS — reto, próstata e vesículas",
     "rotulo_curto": "CADS",
     "entregue": False, "agrupado": False, "suavizado": True,
     "motor": "Local Suite / CADS",
     "ajuda": ("Já esteve no projeto e saiu por ser lento e entregar menos; "
               "volta como COMPARADOR, e com o mesmo pós-processamento dos "
               "nossos — o cru dele pedia muito ajuste.")},

    {"cod": "mse", "infixo": "MSE_", "sufixo": "_mse",
     "nome": "MOOSE",
     "rotulo": u"MOOSE — câmaras cardíacas e composição corporal",
     "rotulo_curto": "MOOSE",
     "entregue": False, "agrupado": False, "suavizado": True,
     "motor": "Local Suite / MOOSE (ENHANCE.PET)",
     "ajuda": (u"Dezesseis estruturas que o TotalSegmentator livre não "
               u"entrega: as quatro câmaras do coração, o miocárdio, a "
               u"artéria pulmonar, e músculo esquelético com as gorduras "
               u"subcutânea e visceral separadas. Pesos CC BY 4.0. Sai em "
               u"arquivo próprio porque o protocolo de delineamento dele é de "
               u"medicina nuclear, e não de radioterapia.")},

    {"cod": "hnl", "infixo": "HNL_", "sufixo": "_lnl",
     "nome": "Níveis linfonodais cervicais",
     "rotulo": u"Níveis cervicais — modelo de Weissmann et al. (2023)",
     "rotulo_curto": "Níveis cervicais",
     "entregue": False, "agrupado": False, "suavizado": False,
     "motor": "Local Suite / HNLNL (Weissmann et al. 2023)",
     "ajuda": (u"Os níveis linfonodais cervicais do modelo de Weissmann et "
               u"al. (2023), treinado pelo consenso de Grégoire et al. 2014 "
               u"(a atualização de 2013). Domínio público (CC0-1.0). Este "
               u"arquivo é o método publicado: o modelo, o pós-processamento "
               u"dos pesos e o ajuste aos planos da TC, com os nomes de "
               u"Grégoire pelo mapa dos autores. Os 18 níveis de Ia a VIIb são "
               u"estruturas individuais para revisão médica. "
               u"Só quando pedido, e só em série em que a cabeça aparece; o "
               u"modelo exige um recorte por marcos que sai da própria "
               u"segmentação do TotalSegmentator.")},


)

PLUGINS = (
    {"cod": "orb", "task": "oculomotor_muscles", "infixo": "ORB_",
     "sufixo": "_orb", "nome": u"Órbita (oculomotor_muscles)",
     "rotulo": u"plugin — músculos extraoculares, globos e nervos ópticos",
     "rotulo_curto": u"Órbita", "achado": False},
    {"cod": "tth", "task": "teeth", "infixo": "TTH_", "sufixo": "_tth",
     "nome": u"Dentes (teeth)",
     "rotulo": u"plugin — dentes, um a um", "rotulo_curto": u"Dentes",
     "achado": False},
    {"cod": "lvs", "task": "lung_vessels", "infixo": "LVS_", "sufixo": "_lvs",
     "nome": u"Vasos e vias aéreas pulmonares (lung_vessels)",
     "rotulo": u"plugin — artérias, veias e vias aéreas do pulmão",
     "rotulo_curto": u"Vasos pulmonares", "achado": False},
    {"cod": "nod", "task": "lung_nodules", "infixo": "NOD_", "sufixo": "_nod",
     "nome": u"Nódulos pulmonares — ACHADO (lung_nodules)",
     "rotulo": u"plugin de ACHADO — nódulos pulmonares",
     "rotulo_curto": u"Nódulos (ACHADO)", "achado": True},
    {"cod": "lsg", "task": "liver_segments", "infixo": "LSG_",
     "sufixo": "_lsg", "nome": u"Segmentos hepáticos (liver_segments)",
     "rotulo": u"plugin — os oito segmentos de Couinaud",
     "rotulo_curto": u"Segmentos hepáticos", "achado": False},
    {"cod": "lls", "task": "liver_lesions", "infixo": "LLS_", "sufixo": "_lls",
     "nome": u"Lesões hepáticas — ACHADO (liver_lesions)",
     "rotulo": u"plugin de ACHADO — lesões hepáticas (exige contraste)",
     "rotulo_curto": u"Lesões hepáticas (ACHADO)", "achado": True},
    {"cod": "vbd", "task": "vertebrae_body", "infixo": "VBD_",
     "sufixo": "_vbd", "nome": u"Corpos vertebrais e discos (vertebrae_body)",
     "rotulo": u"plugin — corpo vertebral e disco intervertebral",
     "rotulo_curto": u"Corpos vertebrais", "achado": False},
    {"cod": "hip", "task": "hip_implant", "infixo": "HIP_", "sufixo": "_hip",
     "nome": u"Prótese de quadril (hip_implant)",
     "rotulo": u"plugin — prótese metálica de quadril",
     "rotulo_curto": u"Prótese de quadril", "achado": False},
    {"cod": "vmr", "task": "vertebrae_mr", "infixo": "VMR_", "sufixo": "_vmr",
     "nome": u"Vértebras na RM (vertebrae_mr)",
     "rotulo": u"plugin — vértebras e discos na RM",
     "rotulo_curto": u"Vértebras (RM)", "achado": False},
    {"cod": "lsm", "task": "liver_segments_mr", "infixo": "LSM_",
     "sufixo": "_lsm", "nome": u"Segmentos hepáticos na RM "
                               u"(liver_segments_mr)",
     "rotulo": u"plugin — os oito segmentos de Couinaud na RM",
     "rotulo_curto": u"Segmentos hepáticos (RM)", "achado": False},
    {"cod": "llm", "task": "liver_lesions_mr", "infixo": "LLM_",
     "sufixo": "_llm", "nome": u"Lesões hepáticas na RM — ACHADO "
                               u"(liver_lesions_mr)",
     "rotulo": u"plugin de ACHADO — lesões hepáticas na RM",
     "rotulo_curto": u"Lesões hepáticas RM (ACHADO)", "achado": True},
)
for _p in PLUGINS:
    _p.setdefault("entregue", False)
    _p.setdefault("agrupado", False)
    _p.setdefault("suavizado", True)
    _p.setdefault("plugin", True)
    _p.setdefault("motor", u"Local Suite / TotalSegmentator (%s)"
                  % _p["task"])
    _p.setdefault("ajuda", u"Task opcional, em arquivo próprio: ela não "
                           u"alimenta o conjunto completo nem o entregue.")
del _p

PLUGIN_DA_TASK = dict((p["task"], p) for p in PLUGINS)

SAIDAS_DE_MODO = (
    {"cod": "fast", "infixo": "FAST_", "sufixo": "_ai",
     "nome": ROTULO_STUDY_FAST,
     "rotulo": u"Conjunto de versão anterior",
     "rotulo_curto": u"STUDY_Fast",
     "rotulo_dicom": ROTULO_STUDY_FAST,
     "entregue": True, "agrupado": True, "suavizado": True,
     "desconta": True, "modo": "fast",
     "motor": "Local Suite / TotalSegmentator",
     "ajuda": u"Este conjunto foi gravado por uma versão anterior da suíte."},
)

FONTES_DE_COMPARACAO = ("ts", "nv", "cads", "mse")
POR_COD = dict((c["cod"], c)
               for c in CONJUNTOS + PLUGINS + SAIDAS_DE_MODO)
INFIXOS = tuple(c["infixo"] for c in CONJUNTOS + PLUGINS + SAIDAS_DE_MODO
                if c["infixo"])
SUFIXOS = tuple(c["sufixo"] for c in CONJUNTOS + PLUGINS)


TASKS_DO_FULL = (
    "total", "total_mr",
    "head_glands_cavities", "headneck_muscles", "headneck_bones_vessels",
    "head_muscles", "craniofacial_structures",
    "trunk_cavities", "breasts", "abdominal_muscles",
    # GUARDA: o derrame e anatomia do torax e alimenta o FULL; o plugin EFF_
    # saiu (o sufixo `_eff` fica em SUFIXOS_APOSENTADOS, para ler arquivo
    # antigo).
    "pleural_pericard_effusion", "lung_vessels", "lung_nodules",
    "liver_segments_mr", "liver_lesions_mr", "vertebrae_body",
)

TASKS_TAMBEM_INDIVIDUAIS = frozenset(("lung_vessels", "lung_nodules",
                                    "liver_segments_mr", "liver_lesions_mr", "vertebrae_body"))

ROTULOS_FORA_DO_FULL = {
    "craniofacial_structures": ("head",),
}

ROTULOS_SO_NO_FULL = {"lung_nodules": ("lung_nodules",)}


def _familia(task):
    try:
        import radai_tasks
        return radai_tasks.familia_da_task(task)
    except Exception:
        return task


def task_do_full(task):
    fam = _familia(task)
    return fam in TASKS_DO_FULL or task in TASKS_DO_FULL


def rotulo_vai_ao_full(task, rotulo):
    if not task_do_full(task):
        return False
    t = _familia(task) if _familia(task) in TASKS_DO_FULL else task
    if rotulo in ROTULOS_FORA_DO_FULL.get(t, ()):
        return False
    so = ROTULOS_SO_NO_FULL.get(t)
    if so is not None and rotulo not in so:
        return False
    return True


def rotulo_vai_ao_plugin(task, rotulo):
    if task not in PLUGIN_DA_TASK:
        return False
    if task in TASKS_TAMBEM_INDIVIDUAIS or not task_do_full(task):
        return True
    return not rotulo_vai_ao_full(task, rotulo)


PERMITIDOS_NO_OAR = frozenset([
    "lung_left", "lung_right", "heart", "trachea", "esophagus", "esophagus_cervical",
    "cochlea_left", "cochlea_right", "oral_cavity", "lips",
    "great_arteries", "great_veins", "thyroid_gland",
    "sternum", "costal_cartilages", "ribs_left", "ribs_right",
    "Skin", "ChestWall_L", "ChestWall_R",
    "breast_left", "breast_right",
    "vertebrae_cervical", "vertebrae_thoracic", "vertebrae_lumbar",
    "spinal_cord", "cauda_equina",
    "liver", "spleen", "stomach", "pancreas", "gallbladder",
    "kidney_left", "kidney_right", "kidney_cyst_left", "kidney_cyst_right",
    "duodenum",
    "small_intestine", "colon", "rectum", "bag_bowel_oar",
    "urinary_bladder", "prostate",
    "femur_oar_left", "femur_oar_right",
    "bone_pelvic", "iliac_crest_left", "iliac_crest_right", "anus",
    "brain", "skull", "eye_left", "eye_right", "eye_lens_left",
    "eye_lens_right", "optic_nerve_left", "optic_nerve_right",
    "parotid_gland_left", "parotid_gland_right",
    "submandibular_gland_left", "submandibular_gland_right",
    "hard_palate", "soft_palate", "nasal_cavity", "nasopharynx",
    "oropharynx", "hypopharynx", "auditory_canal_left",
    "auditory_canal_right", "pharyngeal_constrictor_superior",
    "pharyngeal_constrictor_middle", "pharyngeal_constrictor_inferior",
    "larynx_air", "thyroid_cartilage", "cricoid_cartilage", "hyoid",
    "zygomatic_arch_left", "zygomatic_arch_right",
    "styloid_process_left", "styloid_process_right",
    "masseter_left", "masseter_right", "temporalis_left", "temporalis_right",
    "lateral_pterygoid_left", "lateral_pterygoid_right",
    "medial_pterygoid_left", "medial_pterygoid_right", "tongue",
    "digastric_left", "digastric_right", "mandible", "teeth_upper",
    "teeth_lower", "sinus_maxillary", "sinus_frontal",
    "brain_brainstem", "brain_cerebellum", "caudate_nucleus",
    "central_sulcus", "frontal_lobe", "insular_cortex", "internal_capsule",
    "lentiform_nucleus", "occipital_lobe", "parietal_lobe",
    "septum_pellucidum", "subarachnoid_space", "temporal_lobe", "thalamus",
    "venous_sinuses", "ventricle",
    "optic_chiasm", "optic_tract_left", "optic_tract_right", "pituitary", "pituitary_stalk",
    "larynx", "tmj_left", "tmj_right", "lungs",
])

SO_NOS_SBRT = frozenset(("Skin", "ChestWall_L", "ChestWall_R", "ribs_left",
                          "ribs_right", "costal_cartilages", "sternum"))


SO_POR_PROTOCOLO = frozenset(("prostate", "seminal_vesicles", "ProstateSV", "ProstateBed", "BED_UNION",
                              "UterusRef", "PELVIS_UNION"))

FORA_DO_OAR_FAST = frozenset([
    "bag_bowel_oar", "anus", "Skin", "ChestWall_L", "ChestWall_R",
    "ribs_left", "ribs_right", "costal_cartilages", "sternum",
])
PERMITIDOS_NO_OAR_FAST = frozenset(PERMITIDOS_NO_OAR - FORA_DO_OAR_FAST)

# GUARDA: chave que substitui -> chave substituida, com o MESMO nome no TPS.
# O "x" numa vale para as duas, e a previa mostra uma linha so; sem isto o
# "x" na linha errada deixava o OAR com a parotida, ou sem ela, calado.
MESMA_ROI_NO_OAR = {nova: antiga for antiga, nova in PAROTIDAS_ANTIGAS.items()}


def chaves_da_mesma_roi(chave):
    fora = [chave]
    for nova, velha in (MESMA_ROI_NO_OAR or {}).items():
        if chave == nova and velha not in fora:
            fora.append(velha)
        elif chave == velha and nova not in fora:
            fora.append(nova)
    return fora


SUFIXOS_VIVOS = tuple(c["sufixo"] for c in CONJUNTOS + PLUGINS)

SUFIXOS_APOSENTADOS = (
    "_v3D",
    "_pel",
    "_tx",
    "_eff",
    "_der",
    "_abm",
)

SUFIXOS_DE_TODAS_AS_GERACOES = tuple(sorted(
    set(s.lower() for s in SUFIXOS_VIVOS) |
    set(s.lower() for s in SUFIXOS_APOSENTADOS),
    key=lambda s: (-len(s), s)))


def raiz_sem_sufixo(nome):
    n = str(nome or "").strip().lower()
    for s in SUFIXOS_DE_TODAS_AS_GERACOES:
        if n.endswith(s):
            return n[: -len(s)]
    return n

INFIXOS_DE_OUTRO_CONSUMIDOR = ("TX_",)
# GUARDA: cópia pedida à mão a partir do estudo. Contada como entrega, faria a série parecer contornada e seria apagada ao refazê-la.
INFIXO_DO_ESTUDO = "ESTUDO_"
ROTULO_DO_ESTUDO = "ESTUDO ANATOMICO - RASCUNHO"

SEM_DATA = "semdata"


def data_do_nome(serie):
    try:
        s = serie or {}
        if s.get("data_da_pasta"):
            return SEM_DATA
        d = (u"%s" % (s.get("date") or u""))[:8]
        if len(d) == 8 and d.isdigit() and d != u"00000000":
            return d
    except Exception:
        pass
    return SEM_DATA

INFIXOS_HISTORICOS = INFIXOS_DE_OUTRO_CONSUMIDOR


def desconto_do_entregue():
    return bool(POR_COD["oar"].get("desconta", False))


def nome_do_arquivo(cod, data, curto):
    c = POR_COD[cod]
    s = u"%s" % (curto or u"")
    if (not s) or any(ch in s for ch in ("/", "\\", ":")) or s in (".", ".."):
        raise ValueError(
            "sufixo de UID invalido para nome de arquivo: %r" % (curto,))
    return "RS_RadAI_%s%s_%s.dcm" % (c["infixo"], data or SEM_DATA, s)


def nome_parcial(alvo):
    import os
    import socket
    quem = ""
    try:
        quem = os.environ.get("COMPUTERNAME") or socket.gethostname() or ""
    except Exception:
        quem = ""
    bruto = str(quem)
    quem = "".join(c for c in bruto
                   if (c.isascii() and c.isalnum()) or c in "-_")[:24]
    if quem != bruto:
        import hashlib
        quem = "%s%s" % (quem, hashlib.md5(
            bruto.encode("utf-8", "replace")).hexdigest()[:4])
    import tempfile
    pasta = os.path.join(os.path.dirname(os.path.abspath(alvo)), "_RadAI", "parcial")
    os.makedirs(pasta, exist_ok=True)
    estacao = quem or "maquina"
    _limpar_parciais_da_estacao(pasta, estacao)
    fd, nome = tempfile.mkstemp(prefix="rs-%s-%d-" % (estacao, os.getpid()),
                                suffix=".parcial", dir=pasta)
    os.close(fd)
    return nome

def conferir_tamanho(caminho, esperado):
    import os
    if esperado <= 0 or os.path.getsize(caminho) != esperado:
        raise OSError("RTSTRUCT com tamanho diferente da origem; confira o destino")


def _limpar_parciais_da_estacao(pasta, estacao):


    import os
    import re
    from pathlib import Path
    padrao = re.compile(r"rs-" + re.escape(estacao) + r"-(\d+)-[a-z0-9_]+\.parcial")
    try:
        with os.scandir(pasta) as entradas:
            for entrada in entradas:
                m = padrao.fullmatch(entrada.name)
                if not m or int(m[1]) == os.getpid() or not entrada.is_file(follow_symlinks=False):
                    continue
                from radai_lancador import processo_vivo
                if not processo_vivo(int(m[1])):
                    try:
                        Path(entrada.path).unlink()
                    except OSError:
                        pass
    except (OSError, ImportError):
        pass


def arquivos_da_serie(nomes, uid):
    curto = (u"%s" % (uid or u""))[-8:].lower()
    if not curto:
        return []
    cauda = u"_%s.dcm" % curto
    fora = []
    for n in (nomes or ()):
        s = u"%s" % n
        if (s.startswith(u"RS_RadAI_") and s.lower().endswith(cauda)
                and not s.startswith(("RS_RadAI_NOD_LUNG_", "RS_RadAI_ITV4D_", "RS_RadAI_" + INFIXO_DO_ESTUDO))):
            fora.append(s)
    return fora


def do_arquivo(nome):
    base = str(nome or "")
    if not base.startswith("RS_RadAI_"):
        return None
    resto = base[len("RS_RadAI_"):]
    if resto.startswith(INFIXO_DO_ESTUDO):
        return {"cod": "estudo", "infixo": INFIXO_DO_ESTUDO, "sufixo": "",
                "nome": u"Estudo Anatômico, exportado", "rotulo_curto": u"Estudo Anatômico",
                "rotulo": u"Estudo Anatômico, exportado",
                "entregue": False, "agrupado": False, "suavizado": True,
                "motor": "Local Suite / Estudo Anatômico", "ajuda": ""}
    for c in CONJUNTOS + PLUGINS + SAIDAS_DE_MODO:
        if c["infixo"] and resto.startswith(c["infixo"]):
            return c
    for h in INFIXOS_DE_OUTRO_CONSUMIDOR:
        if resto.startswith(h):
            return {"cod": "torax", "infixo": h, "sufixo": "",
                    "nome": u"tórax (cru)", "rotulo_curto": u"tórax",
                    "rotulo": u"tórax: lobos e árvore, cru — gravado nas "
                              u"séries finas (≤3 mm) para o módulo torácico, "
                              u"que mede no cru",
                    "entregue": False, "agrupado": False, "suavizado": False,
                    "motor": "TotalSegmentator (rotulos crus)", "ajuda": ""}

    if len(resto) >= 8 and resto[:8].isdigit():
        return POR_COD["oar"]
    if resto.startswith(SEM_DATA + "_"):
        return POR_COD["oar"]
    return None


def e_entregue(nome):
    c = do_arquivo(nome)
    return bool(c and c.get("entregue"))


def rotulo(nome):
    c = do_arquivo(nome)
    return c["rotulo"] if c else str(nome)


# GUARDA: nome de ROI que arquivo de geracao anterior traz -> a chave de hoje.
# A lista so cresce: parar de gravar um nome nao e deixar de saber le-lo.
from radai_names import CHAVES_MUSCULOS_ANTIGOS, ALIAS_NOME_MUSCULO
NOMES_DE_ROI_DE_GERACOES_ANTERIORES = {
    **CHAVES_MUSCULOS_ANTIGOS,
    "Bag_Bowel_tst_ai": "bag_bowel_oar",
}


def chave_de_roi_antiga(nome):
    return NOMES_DE_ROI_DE_GERACOES_ANTERIORES.get(str(nome or "").strip())


def rotulo_dicom(cod):
    c = str(cod or "")
    fixo = {"oar": ROTULO_STUDY, "fast": ROTULO_STUDY_FAST,
            "full": ROTULO_FULL}.get(c)
    if fixo:
        return fixo
    return (PREFIXO_DO_ROTULO + c.upper())[:16]


def nome_na_tela(cod):
    c = str(cod or "")
    if c in NOME_NA_TELA:
        return NOME_NA_TELA[c]
    return (POR_COD.get(c) or {}).get("rotulo_curto") or c


def cod_do_rotulo(rotulo):
    r = str(rotulo or "").strip()
    for c in POR_COD:
        if r and rotulo_dicom(c) == r:
            return c
    if r in ROTULOS_DE_GERACOES_ANTERIORES:
        return ROTULOS_DE_GERACOES_ANTERIORES[r]
    if r.startswith(PREFIXO_DE_ROTULO_ANTERIOR):
        c = r[len(PREFIXO_DE_ROTULO_ANTERIOR):].lower()
        if c in POR_COD:
            return c
    return None


LIMITE_DO_NOME_PROPRIO = 16
DESCRICAO_DA_ROI = u"%s - sugestao IA nao aprovada"
DESCRICAO_DA_UNIAO = u"uniao de %s - sugestao IA nao aprovada"
_FONTE_RETO_JHU = ("Fonte do reto: Johns Hopkins / MICA, TwoStepMalePelvicCTSeg. "
                   "Modelo desenvolvido para TC de pelve masculina no planejamento prostatico.")
# GUARDA: o que vem depois desta marca é aviso da entrega; quem lê o nome padrão para antes dela.
ANTES_DA_NOTA = "\nNota: "
PREFIXO_DO_ACHADO = u"ACHADO:"
MOTIVO_VAZIO = u"o nome está vazio"
MOTIVO_ESPACO = u"espaço no começo ou no fim do nome"
MOTIVO_LONGO = u"mais de 16 caracteres"
MOTIVO_ASCII = u"só letras sem acento, números e símbolos do teclado (ASCII)"
MOTIVO_EXTERNO = (u"nome de contorno externo (BODY, External): nenhum conjunto "
                  u"deste aplicativo o declara")
MOTIVO_REPETIDO = u"repete o nome de outra estrutura do STUDY"


def descricao_da_roi(nome_padrao):
    return DESCRICAO_DA_ROI % (u"%s" % nome_padrao)


def descricao_da_uniao(nomes_padrao):
    return DESCRICAO_DA_UNIAO % u" + ".join(u"%s" % n for n in nomes_padrao)


def com_procedencia_do_reto(descricao, fontes):
    """Tag ST: preserve the displayed model and cohort even for long custom unions."""
    if "jhu_rectum" not in fontes and "ts_jhu_colon" not in fontes:
        return descricao
    nota = _FONTE_RETO_JHU
    if "ts_jhu_colon" in fontes:
        nota += " Colon TotalSegmentator: ilhas isoladas junto ao reto cedidas ao JHU; interfaces extensas mantidas."
    return descricao[:1023 - len(nota)].rstrip() + "\n" + nota


def nome_padrao_da_descricao(descricao):
    d = u"%s" % (descricao or u"")
    d = d.partition("\n" + _FONTE_RETO_JHU)[0].partition(ANTES_DA_NOTA)[0]
    fim = DESCRICAO_DA_ROI.split(u"%s", 1)[1]
    if not d.endswith(fim) or d.startswith(DESCRICAO_DA_UNIAO.split(u"%s")[0]):
        return None
    return d[:-len(fim)].strip() or None


def motivo_do_nome_proprio(nome):
    if not isinstance(nome, str) or not nome:
        return MOTIVO_VAZIO
    if nome != nome.strip():
        return MOTIVO_ESPACO
    if len(nome) > LIMITE_DO_NOME_PROPRIO:
        return MOTIVO_LONGO
    if any(ord(c) < 32 or ord(c) > 126 for c in nome):
        return MOTIVO_ASCII
    try:
        import engine
        engine.conferir_sem_body([nome])
    except ValueError:
        return MOTIVO_EXTERNO
    except Exception:
        pass
    return None


def validar_nomes_proprios(proprios, nomes_padrao, outros=()):
    padroes = [u"%s" % n for n in (nomes_padrao or ())]
    ocupados = set(n.lower() for n in padroes)
    ocupados |= set((u"%s" % n).lower() for n in (outros or ()))
    aceitos, recusas, vistos = {}, {}, set()
    for p in padroes:
        novo = (proprios or {}).get(p)
        if novo is None or novo == u"" or novo == p:
            continue
        motivo = motivo_do_nome_proprio(novo)
        if motivo is None and (novo.lower() in ocupados
                               or novo.lower() in vistos):
            motivo = MOTIVO_REPETIDO
        if motivo:
            recusas[p] = motivo
            continue
        vistos.add(novo.lower())
        aceitos[p] = novo
    return aceitos, recusas


def nomes_proprios_em_vigor():
    try:
        import radai_config as _c
        if str(_c.modo_dos_nomes() or u"").strip().lower() != u"proprios":
            return {}
        return dict((u"%s" % k, u"%s" % v)
                    for k, v in dict(_c.nomes_proprios() or {}).items()
                    if k and v)
    except Exception:
        return {}


# GUARDA: as construcoes cujo engine.CONSTRUCOES nao diz tudo o que exige
# (a task da parede, o motor dos niveis). "base" e a base da modalidade.
EXIGENCIAS_DAS_CONSTRUCOES = {
    "ChestWall_L": {"tasks": ("trunk_cavities",), "torax": True,
                    "so_tc": True},
    "ChestWall_R": {"tasks": ("trunk_cavities",), "torax": True,
                    "so_tc": True},
    "breast_left": {"tasks": ("breasts",)},
    "breast_right": {"tasks": ("breasts",)},
    "bag_bowel_oar": {"tasks": ("trunk_cavities",),
                      "fora_do_modo": ("fast",)},
    "Skin": {"tasks": ("base",), "so_tc": True},
    "rectum": {"estruturas": ("colon",)},
    "cauda_equina": {"tasks": ("base",),
                      "estruturas": ("spinal_cord", "vertebrae_L2")},
    "parotid_gland_left": {"tasks": ("cubero_hn",), "so_tc": True},
    "parotid_gland_right": {"tasks": ("cubero_hn",), "so_tc": True},
}
MOTORES_DAS_ESTRUTURAS = ("hnlnl", "cranio_ct")



TASKS_INDIVIDUAIS = ("liver_segments", "vertebrae_mr", "hip_implant", "teeth",
                     "oculomotor_muscles", "liver_lesions")


def pode_no_study(chave):
    k = u"%s" % (chave or u"")
    if k.startswith("Lvl_"):
        from radai_hnlnl import NIVEIS_STUDY
        return k in NIVEIS_STUDY
    if not k or k.startswith(u"_") or k.casefold() == "lnl_union":
        return False
    if k in PAROTIDAS_ANTIGAS:
        return False
    try:
        import engine
        if k in getattr(engine, "INDICE_26", ()):
            return False
    except Exception:
        pass
    return True


def _ferramentas(modalidade):
    import engine
    import radai_modes as md
    import radai_names as rn
    import radai_tasks as rt
    mod = md._modalidade(modalidade)
    base = md.base_de(mod)
    fam = rt.familia_da_task
    cat = rt.CATALOGO_SUITE

    def _mod_da_task(t):
        for d in cat:
            if d.get("task") == t:
                return md._modalidade(d.get("modalidade"))
        for d in cat:
            if fam(d.get("task")) == fam(t):
                return md._modalidade(d.get("modalidade"))
        return None

    def vale(t):
        if fam(t) == fam(base):
            return True
        return _mod_da_task(t) == mod
    return engine, md, rn, rt, mod, base, vale


def _disponiveis(modalidade):
    engine, md, rn, rt, mod, base, vale = _ferramentas(modalidade)
    fam = rt.familia_da_task
    disp = {}

    def por(k, tasks=(), motores=()):
        e = disp.setdefault(u"%s" % k, {"tasks": set(), "motores": set()})
        e["tasks"].update(tasks)
        e["motores"].update(motores)

    def quem(t):
        return base if fam(t) == fam(base) else t

    try:
        cm = engine.TS_CLASS_MAP or {}
    except AttributeError:
        cm = {}
    from radai_task_help import catalogo_publicado
    publicado = catalogo_publicado()["classes"]
    for t in TASKS_DO_FULL + TASKS_INDIVIDUAIS:
        if not vale(t):
            continue
        try:
            mapa = cm.get(rt.nome_na_biblioteca(quem(t))) or cm.get(t) or {}
            crus = [u"%s" % v for v in dict(mapa).values()]
        except Exception:
            crus = []
        if not crus:
            crus = publicado.get(quem(t)) or publicado.get(t) or ()
        for cru in crus:
            if t in TASKS_INDIVIDUAIS or rotulo_vai_ao_full(t, cru):
                k = rn.canonico(cru)
                if t not in TASKS_INDIVIDUAIS or k not in disp:
                    por(k, tasks=(quem(t),))
    for k, tm in (getattr(engine, "TS_MAP", None) or {}).items():
        for t in tm:
            if task_do_full(t) and vale(t):
                por(k, tasks=(quem(t),))
    cm_key = rn.CHAVE_DO_CORACAO_DO_MODELO
    if "heart" in disp and cm_key not in disp:
        por(cm_key, tasks=disp["heart"]["tasks"])
    if mod == "CT" and "heart" in disp:
        por("prv_da", tasks=(base, "trunk_cavities"))
    lados = getattr(engine, "CHAVES_GLANDULA_POR_LADO", {}) or {}
    bilateral = getattr(engine, "CHAVE_GLANDULA_BILATERAL", None)
    if bilateral and bilateral in disp:
        for k in lados.values():
            por(k, tasks=disp[bilateral]["tasks"])
    if mod == "CT":
        from radai_fontes_v9 import ELEITAS, rotulos_avulsos
        for task, rotulos in ELEITAS.items():
            for k in rotulos | rotulos_avulsos(task):
                por(k, tasks=(task,))
        for k in PAROTIDAS:
            por(k + "@ts", tasks=("head_glands_cavities",))
        por("esophagus_cervical", tasks=(base,))
        try:
            import radai_motores_full as mf
            for cod, chaves in (mf.estruturas_no_full() or {}).items():
                for k in chaves:
                    por(k, motores=(cod,))
        except Exception:
            pass
        try:
            import radai_hnlnl as hn
            for k in getattr(hn, "CHAVES_NO_OAR", ()) or ():
                por(k, motores=("hnlnl",))
        except Exception:
            pass

    def _cabe(exige):
        for item in (exige or ()):
            if not any(alt in disp for alt in str(item).split("|")):
                return False
        return True
    mudou = True
    while mudou:
        mudou = False
        for comp, partes in (getattr(engine, "COMPOSTOS", None) or {}).items():
            if comp in disp:
                continue
            vivas = [p for p in partes if p in disp]
            if vivas:
                ts, ms = set(), set()
                for p in vivas:
                    ts |= disp[p]["tasks"]
                    ms |= disp[p]["motores"]
                por(comp, tasks=ts, motores=ms)
                mudou = True
        for c in (getattr(engine, "CONSTRUCOES", None) or ()):
            if c.get("exige_hu") and mod != "CT":
                continue
            if not _cabe(c.get("exige")):
                continue
            ts = set()
            for item in (c.get("exige") or ()):
                for alt in str(item).split("|"):
                    if alt in disp:
                        ts |= disp[alt]["tasks"]
                        break
            for k in (c.get("saidas") or {}):
                if k not in disp:
                    por(k, tasks=ts or (base,))
                    mudou = True
        for mae, spec in (getattr(engine, "DERIVADAS", None) or {}).items():
            if mae not in disp or not _cabe(spec.get("exige")):
                continue
            for _m, _e, _o, filha in spec.get("planos") or ():
                if filha not in disp:
                    por(filha, tasks=disp[mae]["tasks"])
                    mudou = True
    for c in (getattr(engine, "CONSTRUCOES", None) or ()):
        for k, spec in (c.get("saidas") or {}).items():
            if k not in disp:
                continue
            for alvo in (tuple(spec.get("um_volume_com") or ())
                         + tuple(spec.get("reune") or ())):
                if alvo in disp and alvo != k:
                    disp[k]["tasks"] |= disp[alvo]["tasks"]
    for k, ex in EXIGENCIAS_DAS_CONSTRUCOES.items():
        so_tasks = [t for t in (ex.get("tasks") or ())
                    if t != "base" and t not in MOTORES_DAS_ESTRUTURAS]
        if (k not in disp and so_tasks and not ex.get("estruturas")
                and not (ex.get("so_tc") and mod != "CT")
                and all(task_do_full(t) and vale(t) for t in so_tasks)):
            por(k, tasks=so_tasks)
    for k, ex in EXIGENCIAS_DAS_CONSTRUCOES.items():
        if k not in disp:
            continue
        if ex.get("so_tc") and mod != "CT":
            disp.pop(k, None)
            continue
        for t in ex.get("tasks") or ():
            if t == "base":
                disp[k]["tasks"].add(base)
            elif t in MOTORES_DAS_ESTRUTURAS:
                disp[k]["motores"].add(t)
            elif vale(t):
                disp[k]["tasks"].add(t)
    if mod == "CT":


        from radai_fontes_v9 import ELEITAS
        for task in ("cubero_hn", "cads_558"):
            for k in ELEITAS[task] - {"brain_brainstem"}:
                disp[k] = {"tasks": {task}, "motores": set()}
        for lado in ("left","right"):
            disp["tmj_"+lado] = {"tasks": {base, "cads_558"}, "motores": set()}
        for k in ELEITAS["moose_lv"]:
            por(k, tasks=(base, "trunk_cavities"))
        from radai_hnlnl import NIVEIS_STUDY
        for k in NIVEIS_STUDY:
            por(k, tasks=(base, "headneck_bones_vessels"), motores=("hnlnl",))
        import radai_pelve
        import radai_axila
        for k in (*radai_pelve.CHAVES_PESSOAIS, *radai_axila.chaves()):
            por(k, tasks=(base,))
        if "prostate" in disp:
            por("prostate", tasks=("cads_556_prostate",))
        disp["larynx"] = {"tasks": {"cads_558","head_glands_cavities","headneck_bones_vessels"}, "motores": set()}
    if mod == "MR":
        for k in ("cauda_equina","vertebrae_cervical","vertebrae_lumbar","vertebrae_thoracic"):
            por(k, tasks=(base,"vertebrae_mr"))
        # GUARDA: sem rede desta base nem motor. Quem diz qual tarefa do NEURO RT roda é radai_neuro_rodar.
        import radai_neuro_rodar
        for k in radai_neuro_rodar.ESTRUTURAS:
            por(k)
    return disp, base



NODULO_NO_STUDY = frozenset(("lung_nodules", "lung_arteries", "lung_veins"))


def _achados_da_modalidade(modalidade):
    import radai_modes as md
    try:
        import radai_tasks as rt
        cat = dict((d.get("task"), d) for d in (rt.CATALOGO or ()))
    except Exception:
        cat = {}
    mod = md._modalidade(modalidade)
    return [p for p in PLUGINS if p.get("achado") and p["task"] not in md.ACHADOS_SEM_DECLARAR
            and md._modalidade((cat.get(p["task"]) or {}).get("modalidade")
                               or "CT") == mod]


def _ordem_na_lista(nome):
    """T2 antes de T10, e o grupo antes das partes dele."""
    import re
    return re.sub(r"\d+", lambda n: n.group().zfill(3), nome.lower().removesuffix("_ai"))


def estruturas_para_tabela(modalidade="CT"):
    import engine
    import radai_pelve
    import radai_quiasma
    import radai_vertebras
    disp, base = _disponiveis(modalidade)
    do_quiasma = radai_quiasma.DESTINOS if modalidade == "CT" else ()
    opcionais = set(radai_vertebras.chaves(radai_vertebras.CODIGOS)) - {"sacrum"} | set(do_quiasma)
    pelve = radai_pelve.disponivel() if modalidade == "CT" else False
    indisponiveis, do_neuro = {}, {}
    if modalidade == "MR":
        import radai_neuro_rodar
        do_neuro, prontas = radai_neuro_rodar.ESTRUTURAS, radai_neuro_rodar.disponiveis()
        indisponiveis.update({k: radai_neuro_rodar.bloqueio_da_estrutura(k, prontas) for k in do_neuro})
    if modalidade == "CT":
        from radai_fontes_v9 import ELEITAS
        import radai_prv_da, radai_v9_motores, radai_hnlnl
        if not radai_v9_motores.disponivel("moose_lv")[0]:
            for k in ELEITAS["moose_lv"]:
                indisponiveis[k] = "Requer o modelo cardíaco MOOSE. Confira o bundle no instalador."
        if not radai_prv_da.instalado():
            indisponiveis["prv_da"] = "Requer o modelo cardíaco MOOSE. Confira o bundle no instalador."
        import radai_axila, radai_musculos_ombro
        indisponiveis.update(dict.fromkeys(radai_axila.chaves(), radai_musculos_ombro.disponivel()[1]))
        if not radai_hnlnl.disponivel()[0]:
            for k in radai_hnlnl.NIVEIS_STUDY:
                indisponiveis[k] = "Requer o modelo dos níveis cervicais. Confira o bundle no instalador."
    fora = []
    for k in sorted(disp):
        if not pode_no_study(k):
            continue
        info = disp[k]
        try:
            nome = engine.nome_clinico(k)
        except Exception:
            nome = k
        extra = sorted(t for t in info["tasks"] if t != base)
        task = (extra[0] if extra else
                (sorted(info["motores"])[0] if info["motores"] else base))
        motivo = indisponiveis.get(k, "")
        if modalidade == "CT" and k in ELEITAS["moose_lv"]:
            task = "moose_lv"
        if k in radai_pelve.CHAVES_PESSOAIS:
            task = radai_pelve.tarefa_da_chave(k)
            if not pelve:
                motivo = "Requer o patch Pelve C19. Abra Configurações → 8 · Plugins e Patchs."
        if modalidade == "CT" and radai_axila.e_volume(k):
            task = radai_axila.ORIGEM
        if k.startswith("Lvl_"):
            task = "hnlnl"
        if k == "prv_da":
            task = "prv_da"
        if k in do_quiasma:
            task = radai_quiasma.CHAVE
        if k in do_neuro:
            task = do_neuro[k][1][0]
        if modalidade == "MR" and k in ("iliopsoas_left", "iliopsoas_right"):
            motivo = "Esta estrutura não é gravada no STUDY de RM."
        fora.append({"task": task, "nome_padrao": nome, "bloqueio": motivo,
                     "chave_anatomica": k,
                     "no_study": (k in PERMITIDOS_NO_OAR or k in NODULO_NO_STUDY or k == "prv_da" or k in do_neuro
                                  or k.startswith("Lvl_") or k in opcionais),
                     "opcional": k in opcionais or k in do_neuro,
                     "fonte": "Braga" if k == "prv_da" or k in do_quiasma else "NEURO RT" if k in do_neuro else "",
                     "achado": False, "protocolo": True})
    for p in _achados_da_modalidade(modalidade):
        fora.append({"task": p["task"],
                     "nome_padrao": PREFIXO_DO_ACHADO + p["task"],
                     "chave_anatomica": p["task"], "no_study": False, "opcional": False, "fonte": "",
                     "achado": True, "protocolo": True})
    fora.sort(key=lambda x: (not x["no_study"], x["achado"], _ordem_na_lista(x["nome_padrao"])))
    return fora


def _chave_do_item(item, por_nome, disp):
    s = u"%s" % (item or u"")
    s = ALIAS_NOME_MUSCULO.get(s, s)
    s = PAROTIDAS_ANTIGAS.get(s, s)
    if s in por_nome:
        return por_nome[s]
    if s in disp:
        return s
    return None


def _resolver(lista, modalidade):
    import engine
    disp, base = _disponiveis(modalidade)
    por_nome = {}
    for k in disp:
        if not pode_no_study(k):
            continue
        try:
            por_nome[engine.nome_clinico(k)] = k
        except Exception:
            pass
    achados = dict((PREFIXO_DO_ACHADO + p["task"], p["task"])
                   for p in _achados_da_modalidade(modalidade))
    chaves, de_achado, recusadas = [], [], []
    for item in (lista or ()):
        s = u"%s" % (item or u"")
        if s in achados:
            if achados[s] not in de_achado:
                de_achado.append(achados[s])
            continue
        k = _chave_do_item(s, por_nome, disp)
        if k is None:
            recusadas.append((s, u"não sai nesta modalidade"))
        elif not pode_no_study(k):
            recusadas.append((s, u"não vai ao STUDY"))
        elif k not in chaves:
            chaves.append(k)
    return chaves, de_achado, recusadas, disp, base


def tasks_de_estruturas(lista, modalidade="CT"):
    chaves, de_achado, _r, disp, base = _resolver(lista, modalidade)
    fora = []
    for k in chaves:
        for t in sorted(disp[k]["tasks"]):
            if t != base and t not in fora:
                fora.append(t)
    for t in de_achado:
        if t not in fora:
            fora.append(t)
    return tuple(fora)


def motores_de_estruturas(lista, modalidade="CT"):
    chaves, _a, _r, disp, _b = _resolver(lista, modalidade)
    fora = []
    for k in chaves:
        for m in sorted(disp[k]["motores"]):
            if m not in fora:
                fora.append(m)
    return tuple(fora)


def _itens_do_protocolo(protocolo):
    p = dict(protocolo or {})
    itens = list(p.get("estruturas") or ())
    for u in (p.get("merges") or ()):
        itens.extend(list((u or {}).get("de") or ()))
    unioes = set(((u or {}).get("nome") or u"").casefold() for u in (p.get("merges") or ()))
    for d in (p.get("derivadas") or ()):
        tira = (d or {}).get("menos") if (d or {}).get("forma") == "menos" else ()
        for origem in ((d or {}).get("origem"), *(tira or ())):
            origem = u"%s" % (origem or u"")
            if origem and origem.casefold() not in unioes:
                from radai_hnlnl import uniao_legada, NOMES_STUDY
                itens.extend(NOMES_STUDY if uniao_legada(origem) else (origem,))
    return itens


def tasks_do_protocolo(protocolo):
    p = dict(protocolo or {})
    return tasks_de_estruturas(_itens_do_protocolo(p), p.get("modalidade") or "CT")


def motores_do_protocolo(protocolo):
    p = dict(protocolo or {})
    return motores_de_estruturas(_itens_do_protocolo(p),
                                 p.get("modalidade") or "CT")


def selecao_do_protocolo(protocolo, nomes_padrao=None):
    p = dict(protocolo or {})
    mod = p.get("modalidade") or "CT"
    chaves, de_achado, recusadas, disp, _b = _resolver(
        p.get("estruturas") or (), mod)
    import engine
    padroes = set(nomes_padrao or ())
    for k in disp:
        try:
            padroes.add(engine.nome_clinico(k))
        except Exception:
            pass
    unioes, vistos = [], set()
    for u in (p.get("merges") or ()):
        nome = (u or {}).get("nome")
        de, _a, rec, _d, _b2 = _resolver((u or {}).get("de") or (), mod)
        motivo = motivo_do_nome_proprio(nome)
        if _a or rec:
            motivo = "a união contém um comando ou uma estrutura incompatível"
        if motivo is None and (nome.lower() in vistos
                               or nome.lower() in set(
                                   x.lower() for x in padroes)):
            motivo = MOTIVO_REPETIDO
        if motivo is None and not de:
            motivo = u"nenhuma estrutura da união sai nesta modalidade"
        if motivo:
            recusadas.append((u"%s" % (nome or u""), motivo))
            continue
        vistos.add(nome.lower())
        unioes.append({"nome": nome, "de": de})
        recusadas.extend(rec)
    _derivadas_e_vazias(p, mod, unioes, vistos, padroes, recusadas)
    return {"chaves": chaves, "unioes": unioes, "achados": de_achado,
            "recusadas": recusadas}


def _derivadas_e_vazias(p, mod, unioes, vistos, padroes, recusadas):
    import radai_derivadas as D
    de_da_uniao = dict((u["nome"].casefold(), list(u["de"])) for u in unioes)
    if mod == "CT":
        from radai_hnlnl import ORIGEM_LEGADA, NIVEIS_STUDY
        de_da_uniao[ORIGEM_LEGADA.casefold()] = list(NIVEIS_STUDY)
    reservados = set(x.lower() for x in padroes)
    criadas = []

    def pecas(origem):
        de = de_da_uniao.get(origem.casefold())
        return list(_resolver((origem,), mod)[0]) if de is None else list(de)
    for d in (p.get("derivadas") or ()):
        d = D.limpar(d)
        if not d:
            continue
        nome = d["nome"].strip()
        motivo = motivo_do_nome_proprio(nome) or D.motivo_da_medida(d)
        if motivo is None and (nome.lower() in vistos or nome.lower() in reservados):
            motivo = MOTIVO_REPETIDO
        de = pecas(d["origem"]) if motivo is None else []
        if motivo is None and not de:
            motivo = u"a origem não sai nesta modalidade"
        tira = [pecas(n) for n in d.get("menos") or ()] if motivo is None else []
        if motivo is None and not all(tira):
            motivo = u"o que sai da subtração não existe nesta modalidade"
        if motivo:
            recusadas.append((nome, motivo))
            continue
        vistos.add(nome.lower())
        if tira:

            tira = list(dict.fromkeys(k for ks in tira for k in ks))
            criadas.append({"nome": nome, "de": list(dict.fromkeys((*de, *tira))), "derivada": d, "base": de, "menos": tira})
        else:
            criadas.append({"nome": nome, "de": list(de), "derivada": d})
    for v in (p.get("vazias") or ()):
        nome = (u"%s" % v).strip()
        motivo = motivo_do_nome_proprio(nome)
        if motivo is None and (nome.lower() in vistos or nome.lower() in reservados):
            motivo = MOTIVO_REPETIDO
        if motivo:
            recusadas.append((nome, motivo))
            continue
        vistos.add(nome.lower())
        criadas.append({"nome": nome, "de": [], "vazia": True})
    unioes.extend(criadas)


def protocolo_proprio(ident, modalidade=None):
    i = u"%s" % (ident or u"")
    if not i:
        return None
    try:
        import radai_config as _c
        import radai_modes as md
        lista = _c.protocolos_proprios(md._modalidade(modalidade) if modalidade else None)
        if i.startswith("@suite:"):

            i = i[len("@suite:"):]
            lista = lista + _c.protocolos_prontos()
    except Exception:
        return None
    for p in (lista or ()):
        if u"%s" % ((p or {}).get("id") or u"") == i:
            return dict(p)
    return None
