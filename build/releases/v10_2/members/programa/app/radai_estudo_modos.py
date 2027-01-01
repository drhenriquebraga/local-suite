# -*- coding: utf-8 -*-
"""Grupos da lista e modos do 3D no Estudo de caso: visibilidade, opacidade e câmera, por chave interna.

Nada aqui altera arquivo. A tela recebe `regras()` pronta e só aplica. O que vem do arquivo do coração entra com o
prefixo `coracao:`, porque a raiz da aorta tem ali a mesma chave da aorta inteira do FULL.
"""
import radai_names

CORACAO = "coracao:"
LINHA_DA = CORACAO + "linha_da"
TRONCO = CORACAO + "pulmonary_artery"
RESERVA = "visceras"
ANATOMIA, VASCULAR, CARDIACO, NEURO = "anatomia", "vascular", "cardiaco", "neuro"


def _lista(texto):
    """`*` vale pelos dois lados: `kidney_*` e `*_thalamus` viram as duas chaves."""
    return tuple(c for item in texto.split()
                 for c in ([item.replace("*", lado) for lado in ("left", "right")] if "*" in item else [item]))


_COSTELAS = _lista(" ".join("rib_*_%d" % n for n in range(1, 13)))
_VERTEBRAS = tuple("vertebrae_%s%d" % (r, n) for r, fim in (("C", 7), ("T", 12), ("L", 6)) for n in range(1, fim + 1))
_REGIOES_DA_COLUNA = _lista("vertebrae_cervical vertebrae_thoracic vertebrae_lumbar")
_LOBOS = _lista("lung_upper_lobe_* lung_middle_lobe_right lung_lower_lobe_*")
_SEGMENTOS = tuple("liver_segment_%d" % n for n in range(1, 9))
_LESOES_DO_FIGADO = ("liver_lesion", "liver_lesions", "liver_lesions_mr")
_NIVEIS = tuple("Lvl_" + n for n in ("Ia Ib_L Ib_R II_L II_R III_L III_R IVa_L IVa_R IVb_L IVb_R V_L V_R VIa VIb VIIa "
                                     "VIIb_L VIIb_R VIII_L VIII_R").split())
_CADEIAS = _lista("LN_IliacCom_L LN_IliacCom_R LN_IliacExt_L LN_IliacExt_R LN_IliacInt_L LN_IliacInt_R LN_Obturat_L "
                  "LN_Obturat_R LN_Presacral LN_Inguinal_L LN_Inguinal_R")
_DA_MAMA = {lado: _lista(" ".join(n + "_" + lado for n in ("LN_Ax_L1", "LN_Ax_L2", "LN_Ax_L3", "LN_Ax_L4", "LN_IMN"))) for lado in "LR"}
_ARTERIAS = _lista("great_arteries aorta brachiocephalic_trunk carotids carotid_artery_* common_carotid_artery_* "
                   "internal_carotid_artery_* subclavian_artery_* iliac_artery_* pulmonary_artery")
_VEIAS = _lista("great_veins brachiocephalic_vein_* internal_jugular_vein_* superior_vena_cava inferior_vena_cava "
                "portal_vein_and_splenic_vein iliac_vena_* pulmonary_vein venous_sinuses")

GRUPOS = (
    ("vasos", "Vasos", _ARTERIAS + _VEIAS + ("lung_arteries", "lung_veins")),
    ("coracao", "Coração", _lista("heart heart_model heart_myocardium heart_ventricle_* heart_atrium_* pericardium "
                                  "atrial_appendage_left pericardial_effusion prv_da")),
    ("pulmoes", "Pulmões e vias aéreas", _LOBOS + _lista("lungs lung lung_* lung_pleural lung_airways lung_airways_wall "
                                                         "trachea pleural_effusion pleural_effusion_*")),
    ("nervoso", "Sistema nervoso", _lista("brain brain_midline spinal_cord spinal_canal cauda_equina")),
    ("nucleos", "Núcleos da base e tálamo", _lista(
        "*_thalamus *_caudate *_putamen *_pallidum *_accumbens_area *_ventral_DC thalamus thalamus_* globus_pallidus "
        "caudate_nucleus lentiform_nucleus")),
    ("limbico", "Sistema límbico", _lista("*_hippocampus *_amygdala hippocampus_* amygdala_*")),
    ("ventriculos", "Ventrículos e liquor", _lista(
        "*_lateral_ventricle *_inferior_lateral_ventricle 3rd_ventricle 4th_ventricle CSF ventricular_system ventricle "
        "brain_ventricles ventricle_temporal_horn_* ventricle_trigone_* septum_pellucidum subarachnoid_space")),
    ("tronco", "Tronco e cerebelo", _lista(
        "brain-stem brainstem brain_brainstem *_cerebellum_white_matter *_cerebellum_cortex cerebellum brain_cerebellum")),
    ("hemisferios", "Hemisférios", _lista(
        "*_cerebral_white_matter *_cerebral_cortex casca_esquerda casca_direita frontal_lobe parietal_lobe temporal_lobe occipital_lobe "
        "insular_cortex central_sulcus internal_capsule")),
    ("orbita", "Órbita e vias ópticas", _lista(
        "eye_* eyeball_* eye_lens_* optic_nerve_* optic_chiasm optic_tract_* lacrimal_gland_* rectus_superior_* "
        "rectus_inferior_* rectus_medial_* rectus_lateral_* oblique_superior_* oblique_inferior_* levator_palpebrae_*")),
    ("glandulas", "Glândulas e cavidades da cabeça", _lista(
        "pituitary pituitary_stalk parotid_gland_* submandibular_gland_* thyroid_gland nasal_cavity nasal_cavity_* "
        "sinus_maxillary sinus_frontal nasopharynx oropharynx hypopharynx oral_cavity tongue lips buccal_mucosa soft_palate "
        "larynx larynx_air glottis supraglottis auditory_canal_* cochlea_* inner_ear_*")),
    ("niveis", "Níveis do pescoço", _NIVEIS + _lista("LNL_UNION parotid_lnl_*")),
    ("visceras", "Vísceras", _SEGMENTOS + _lista(
        "liver spleen stomach pancreas gallbladder duodenum small_intestine colon colon_sigmoid esophagus esophagus_cervical "
        "esophageal_inlet kidney_* kidney_cyst_* adrenal_gland_* bag_bowel bag_bowel_oar bowel_bag")),
    ("pelve", "Pelve", _lista(
        "urinary_bladder prostate ProstateBed ProstateSV BED_UNION seminal_vesicles rectum RECTUM_UNION Mesorectum "
        "anal_canal AnalCanalVol anus UterusRef")),
    ("cadeias", "Cadeias da pelve", _CADEIAS + _lista(
        "LNL_PELVIS LNL_PELVIS_F LNL_PELVIS_M PELVIS_UNION PelvisUnion_F PelvisUnion_M")),
    ("drenagens_mama", "Drenagens da mama", _DA_MAMA["L"] + _DA_MAMA["R"] + ("LNL_BREAST_L", "LNL_BREAST_R")),
    ("ossos", "Ossos", _COSTELAS + _lista(
        "ribs_* sternum costal_cartilages clavicula_* scapula_* humerus_* femur_* femur_oar_* hip_* bone_pelvic "
        "iliac_crest_* skull mandible zygomatic_arch_* styloid_process_* tmj_* teeth_lower teeth_upper hard_palate hyoid "
        "thyroid_cartilage cricoid_cartilage arytenoid_cartilage hip_implant")),
    ("coluna", "Coluna", _VERTEBRAS + _REGIOES_DA_COLUNA + _lista(
        "vertebrae vertebrae_S1 sacrum vertebrae_body intervertebral_discs")),
    ("musculos", "Músculos", _lista(
        "gluteus_muscles pelvic_muscles gluteus_maximus_* gluteus_medius_* gluteus_minimus_* iliopsoas_* psoas_major_* "
        "quadratus_lumborum_* autochthon_* erector_spinae_* transversospinalis_* rectus_abdominis_* external_oblique_* "
        "internal_oblique_* pectoralis_major_* serratus_anterior_* latissimus_dorsi_* trapezius_* levator_scapulae_* "
        "sternocleidomastoid_* anterior_scalene_* middle_scalene_* posterior_scalene_* platysma_* prevertebral_* "
        "sterno_thyroid_* thyrohyoid_* digastric_* masseter_* temporalis_* lateral_pterygoid_* medial_pterygoid_* "
        "pharyngeal_constrictor_superior pharyngeal_constrictor_middle pharyngeal_constrictor_inferior cricopharyngeus "
        "skeletal_muscle")),
    ("achados", "Achados", _LESOES_DO_FIGADO + ("lung_nodules",)),
    ("pele", "Pele e parede", _lista(
        "Skin head ChestWall_L ChestWall_R breast breast_* subcutaneous_fat visceral_fat thoracic_cavity abdominal_cavity "
        "mediastinum")),
)
_GRUPO_DE = {c: cod for cod, _nome, chaves in GRUPOS for c in chaves}

_PAPEL_DE = {c: papel for papel, chaves in {
    "pele": ("Skin",),
    "gradil": _COSTELAS + _lista("ribs_* sternum costal_cartilages"),
    "pulmao": _LOBOS + _lista("lungs lung lung_* lung_pleural"),
    "coracao_inteiro": ("heart", "heart_model"),
    "arteria": _ARTERIAS, "veia": _VEIAS,
    "cortex": _lista("*_cerebral_cortex"), "casca": ("casca_esquerda", "casca_direita"), "cerebelo": _lista("*_cerebellum_cortex"),
    # GUARDA: recipiente, parede ou miolo; sólido, cobriria o que interessa, ou ficaria escondido dentro do que já aparece.
    "oculta": _lista("pericardium mediastinum thoracic_cavity abdominal_cavity head ChestWall_L ChestWall_R breast breast_* "
                     "subcutaneous_fat visceral_fat skeletal_muscle subarachnoid_space CSF lung_airways_wall prv_da "
                     "atrial_appendage_left heart_myocardium heart_ventricle_* heart_atrium_* "
                     "*_cerebral_white_matter *_cerebellum_white_matter"),
}.items() for c in chaves}

MODOS = (
    dict(codigo=ANATOMIA, nome="Anatomia", recuo=.10, borda=False, camera=(-20, 8), foco=(), opacidade={
        "*": 1., "figado_com_lesao": .10, "pele": .05, "gradil": .16, "pulmao": .09, "camara": 0, "miocardio": 0, "linha_da": 0, "casca": 0}),
    dict(codigo=VASCULAR, nome="Vascular", recuo=.22, borda=True, camera=(-20, 6), foco=(), opacidade={
        "*": .10, "vasos": 1., "linha_da": 1., "tronco_sem_arvore": 1., "pele": .035, "pulmao": .07, "coracao_inteiro": .20,
        "camara": 0, "miocardio": 0, "casca": 0},
        falta="Sem vasos contornados neste caso"),
    dict(codigo=CARDIACO, nome="Cardíaco", recuo=.16, borda=False, camera=(-35, 12), foco=("camara",), opacidade={
        "*": 0, "camara": 1., "linha_da": 1., "miocardio": .34, "arteria": .20, "veia": .16, "gradil": .05},
        falta="Sem câmaras do coração neste caso"),
    dict(codigo=NEURO, nome="Neuroanatomia", recuo=.16, borda=False, camera=(-38, 16), foco=("casca",), opacidade={
        "*": 0, "nucleos": 1., "limbico": 1., "ventriculos": 1., "tronco": 1., "cerebelo": .30, "casca": .13},
        falta="Precisa de RM de crânio em T1"),
)

# GUARDA: a união some quando alguma parte dela aparece; as duas têm a mesma superfície.
_UNIOES = {
    "lungs": _LOBOS + _lista("lung_*"), "lung_pleural": _LOBOS + _lista("lung_* lungs"), "lung": _LOBOS + _lista("lung_* lungs"),
    "liver": _SEGMENTOS, "vertebrae": _VERTEBRAS + _REGIOES_DA_COLUNA, "breast": _lista("breast_*"),
    "brain": _lista("*_cerebral_cortex"), "spinal_canal": _lista("spinal_cord cauda_equina"),
    "autochthon_left": ("erector_spinae_left", "transversospinalis_left"),
    "autochthon_right": ("erector_spinae_right", "transversospinalis_right"),
    "carotid_artery_left": ("common_carotid_artery_left", "internal_carotid_artery_left"),
    "carotid_artery_right": ("common_carotid_artery_right", "internal_carotid_artery_right"),
    "oral_cavity": ("tongue",), "LNL_UNION": _NIVEIS, "Mesorectum": ("rectum",),
    "ProstateSV": ("prostate", "seminal_vesicles"),
    "RECTUM_UNION": _CADEIAS + ("Mesorectum", "rectum"), "BED_UNION": _CADEIAS + ("ProstateBed",),
    **dict.fromkeys(_lista("LNL_PELVIS LNL_PELVIS_F LNL_PELVIS_M PELVIS_UNION PelvisUnion_F PelvisUnion_M"), _CADEIAS),
    "LNL_BREAST_L": _DA_MAMA["L"], "LNL_BREAST_R": _DA_MAMA["R"],
    **dict.fromkeys(_lista("bag_bowel bag_bowel_oar bowel_bag"), _lista("small_intestine colon duodenum")),
}
# GUARDA: aqui é o contrário, o miolo some quando aparece quem o contém.
_DENTRO = {
    "heart_model": ("heart",), "trachea": ("lung_airways",),
    "carotids": ("great_arteries", "common_carotid_artery_left", "common_carotid_artery_right"),
    "gluteus_muscles": ("pelvic_muscles",), "vertebrae_S1": ("sacrum",), "colon_sigmoid": ("colon",), "anus": ("anal_canal",),
    "vertebrae_body": _VERTEBRAS + _REGIOES_DA_COLUNA + ("vertebrae",),
    **dict.fromkeys(_lista("brain_brainstem cerebellum brain_cerebellum brain_ventricles brain_midline"), ("brain",)),
    **dict.fromkeys(_lista("larynx_air glottis supraglottis arytenoid_cartilage thyroid_cartilage cricoid_cartilage"), ("larynx",)),
    **dict.fromkeys(_lista("esophagus_cervical esophageal_inlet"), ("esophagus",)),
    **dict.fromkeys(_lista("zygomatic_arch_* styloid_process_* hard_palate"), ("skull",)),
}
for _d, _f in (("iliac_crest_*", "hip_* bone_pelvic"), ("femur_oar_*", "femur_*"), ("psoas_major_*", "iliopsoas_*"),
               ("eyeball_*", "eye_*"), ("eye_lens_*", "eye_* eyeball_*"), ("cochlea_*", "inner_ear_*"),
               ("parotid_lnl_*", "parotid_gland_*")):
    for _lado in ("left", "right"):
        _DENTRO[_d.replace("*", _lado)] = tuple(_f.replace("*", _lado).split())
# GUARDA: uniões da mesma região, sem a parte no caso, ficariam sólidas uma sobre a outra; fica a primeira da lista.
for _irmas in map(_lista, ("bag_bowel bowel_bag bag_bowel_oar", "lungs lung lung_pleural",
                           "PELVIS_UNION PelvisUnion_F PelvisUnion_M LNL_PELVIS LNL_PELVIS_F LNL_PELVIS_M RECTUM_UNION BED_UNION")):
    for _n, _c in enumerate(_irmas):
        _DENTRO[_c] = _irmas[:_n]


def _canonica(chave):
    chave = str(chave)
    return chave if chave.startswith(CORACAO) else radai_names.canonico(chave)


def grupo(chave):
    """Código do grupo da lista. Chave que a tabela não conhece cai em `RESERVA`."""
    c = _canonica(chave)
    return "coracao" if c.startswith(CORACAO) else _GRUPO_DE.get(c, RESERVA)


def _papel(c):
    """O papel fixo da estrutura; `_papeis` acrescenta o que depende das outras do caso."""
    if c.startswith(CORACAO):
        return {LINHA_DA: "linha_da", CORACAO + "heart_myocardium": "miocardio"}.get(c, "camara")
    return _PAPEL_DE.get(c)


def _papeis(chaves):
    papeis = {c: (_papel(c),) for c in chaves}
    # GUARDA: a lesão fica dentro do fígado; com ele sólido, ela não aparece.
    if papeis.keys() & set(_LESOES_DO_FIGADO):
        papeis.update((c, ("figado_com_lesao",)) for c in ("liver",) + _SEGMENTOS if c in papeis)
    if TRONCO in papeis and not papeis.keys() & {"lung_arteries", "pulmonary_artery"}:
        papeis[TRONCO] = "tronco_sem_arvore", *papeis[TRONCO]
    return papeis


def _unioes():
    import engine
    return {**engine.COMPOSTOS, **_UNIOES}


def modos_do_caso(chaves):
    """Códigos dos modos que o caso tem, na ordem da barra. É a lista que vai no arquivo do estudo."""
    chaves = [_canonica(c) for c in chaves]
    tem = {ANATOMIA: True, VASCULAR: any(grupo(c) == "vasos" for c in chaves),
           CARDIACO: any(c.startswith(CORACAO) and c != LINHA_DA for c in chaves),
           NEURO: any(_papel(c) == "cortex" for c in chaves)}
    return [m["codigo"] for m in MODOS if tem[m["codigo"]]]


def _opacidades(modo, chaves, unioes):
    regra, alfa = modo["opacidade"], {}
    for c, papeis in _papeis(chaves.values()).items():
        alfa[c] = 0 if "oculta" in papeis else next(regra[k] for k in (*papeis, grupo(c), "*") if k in regra)
    for tabela in (unioes, _DENTRO):
        for c, outras in tabela.items():
            if alfa.get(c) and any(alfa.get(o) for o in outras):
                alfa[c] = 0
    return {original: alfa[c] for original, c in chaves.items()}


def regras(chaves):
    """Tudo o que a tela precisa para listar e mostrar o caso, pelas chaves que ele tem.

    A opacidade de um modo é a do papel da estrutura; sem ela, a do grupo; sem ela, a de "*".
    `opacidades` traz todas as chaves recebidas; 0 é oculta e 1 é sólida.
    """
    chaves = {str(c): _canonica(c) for c in chaves}
    tem, unioes = modos_do_caso(chaves), _unioes()
    listas = {}
    for original in chaves:
        listas.setdefault(grupo(original), []).append(original)
    modos = []
    for m in MODOS:
        presente = m["codigo"] in tem
        lao, cra = m["camera"]
        modos.append(dict(
            codigo=m["codigo"], nome=m["nome"], tem=presente, falta="" if presente else m["falta"],
            recuo=m["recuo"], borda=m["borda"], opacidades=_opacidades(m, chaves, unioes) if presente else {},
            camera=dict(lao=lao, cra=cra, foco=[o for o, c in chaves.items() if _papel(c) in m["foco"]])))
    return dict(abre=NEURO if NEURO in tem else ANATOMIA, modos=modos,
                grupos=[dict(codigo=cod, nome=nome, chaves=listas[cod]) for cod, nome, _c in GRUPOS if cod in listas])
