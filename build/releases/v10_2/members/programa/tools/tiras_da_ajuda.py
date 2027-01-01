# -*- coding: utf-8 -*-
"""Tiras das janelas de ajuda: 3D, axial, coronal e sagital de uma TC pública, com as estruturas marcadas.

TIRAS diz, para cada figura, o caso, as estruturas e de onde sai cada máscara: "ts" é a segmentação publicada com a TC,
"rs:<pasta>" é um RTSTRUCT gravado pelo app e "rot:<arquivo>" é um NIfTI de rótulos. A cor é a que o app dá à estrutura.

    python tools/tiras_da_ajuda.py --tc <casos do TotalSegmentator v2.0.1> --contornos <pasta> --alvos <pasta>
        --saida <pasta> [--so tira-a,tira-b] [--gravar]

Com --gravar, as figuras vão para app/data/ajuda-tasks e o crédito de cada uma para fontes.json.
"""
import argparse
import fnmatch
import hashlib
import io
import json
import math
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

import cv2
import nibabel as nib
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

RAIZ = Path(__file__).resolve().parents[1]
AJUDA = RAIZ / "app" / "data" / "ajuda-tasks"

QUADRO, VAO, CANTO, ESCALA = 348, 16, 9, 3
FUNDO = np.array([6, 13, 26], np.float32)
CLARO = np.array([236, 241, 248], np.float32)
LIMITE = 90 * 1000

JANELAS = {"mole": (40, 400), "pulmao": (-350, 1500), "osso": (350, 1700), "encefalo": (40, 140), "pescoco": (50, 380)}

OSSOS = ("skull", "vertebrae_*", "rib_*", "sternum", "clavicula_*", "scapula_*", "humerus_*", "sacrum", "hip_*", "femur_*",
         "costal_cartilages")
MUSCULOS, PULMOES = ("autochthon_*", "gluteus_*", "iliopsoas_*"), ("lung_*",)

TS = "https://doi.org/10.5281/zenodo.10047292"
CREDITO = {
    "tipo": "Exemplo de segmentação numa TC pública, só para ilustrar. A direita do paciente fica à esquerda da imagem.",
    "autor": "Jakob Wasserthal · University Hospital Basel",
    "url": TS, "licenca": "CC BY 4.0", "licenca_url": "https://creativecommons.org/licenses/by/4.0/",
    "publicacao": "https://doi.org/10.1148/ryai.230024",
}
TRANSFORMACAO = "Cortes e 3D da TC com as estruturas sobrepostas pelo Local Suite, em WebP."
SEM_ROSTO = " O perfil do rosto foi apagado do corte sagital."
RUIDO = {"s0829": 0.85}
SEM_RUIDO = " O ruído dos cortes foi suavizado."

FUNDO3D = {"contexto": True, "nocorte": False, "foco": False}
CP, VIA, VIA_1112 = "rs:s1112/cabeca_pescoco", "rs:s0152/via_optica", "rs:s1112/via_optica"
TORAX, VASOS = "rs:s0829a/sbrt_pulmao_1011", "rs:s0829a/task_lung_vessels"
STUDY, FULL = "rs:s0239/full/CT/RS_RadAI_2*.dcm", "rs:s0239/full/CT/RS_RadAI_FULL*.dcm"
PROSTATA, COLUNA = "rs:s0899/prostata", "rs:s0236a/coluna_101"
CADEIAS = {"1": "LN_IliacCom_R", "2": "LN_IliacCom_L", "3": "LN_IliacExt_R", "4": "LN_IliacExt_L", "5": "LN_IliacInt_R",
           "6": "LN_IliacInt_L", "7": "LN_Obturat_R", "8": "LN_Obturat_L", "9": "LN_Presacral"}
CAMARAS = {"1": "Myocardium", "2": "Ventricle_L", "3": "Ventricle_R", "4": "Atrium_L", "5": "Atrium_R", "6": "A_Aorta", "7": "A_Pulmonary"}
CORES_CAMARAS = {"Myocardium": "#ff9d5c", "Ventricle_L": "#cd96ff", "Ventricle_R": "#96aaff", "Atrium_L": "#78e2ff",
                 "Atrium_R": "#5cd6a0", "A_Aorta": "#ff5b5b", "A_Pulmonary": "#4f92ff", "PRV_DA": "#ffe14d"}
NIVEIS = ["Lvl_Ia*", "Lvl_Ib*", "Lvl_II_*", "Lvl_III_*", "Lvl_IVa*", "Lvl_IVb*", "Lvl_V_*", "Lvl_VIa*", "Lvl_VIb*", "Lvl_VIIa*",
          "Lvl_VIIb*"]
CORES_MUSCULOS = {m + lado: c for lado in ("_R", "_L") for m, c in (
    ("Musc_PecMaj", "#ff8a65"), ("Musc_SerAnt", "#ffd54f"), ("Musc_LatDor", "#4fc3f7"), ("Musc_Trapez", "#ba9bff"))}
CORES_DA_AXILA = {"LN_Ax_L1": "#ffaa3c", "LN_Ax_L2": "#50c878", "LN_Ax_L3": "#46a0ff", "LN_Ax_L4": "#be6eff", "LN_IMN": "#ff5f96",
                  "Breast_R": "#aeb9c9", "Breast_L": "#aeb9c9"}
CORES_DO_AVANCADO = {m + lado: c for lado in ("_R", "_L") for m, c in (
    ("Ear_Internal", "#ff8fd1"), ("Sclmast", "#ff8a65"), ("Platysma", "#ffd54f"), ("Scalene_A", "#4fc3f7"), ("Scalene_M", "#6f8cff"),
    ("Scalene_P", "#ba9bff"))}
CORES_DA_TIRA = {"lung_nodules": "#ffb020", "SeminalVes": "#4fd0d8"}
COUINAUD = {"liver_segment_1": "#ff6b6b", "liver_segment_2": "#ffd166", "liver_segment_3": "#f79d5c", "liver_segment_4": "#7bd88f",
            "liver_segment_5": "#4cc9f0", "liver_segment_6": "#6f8cff", "liver_segment_7": "#c77dff", "liver_segment_8": "#ff8fd1"}
SEGMENTOS = ("rot:s0239/liver_segments.nii.gz", {str(i): "liver_segment_%d" % i for i in range(1, 9)})
CARDIACO = "rot:s0829a/sbrt_pulmao_1011/CT/_RadAI/cardiaco/*.nii.gz"
MAMAS = [(TORAX, ["Breast_*"], {"opaco": 0.35}), (TORAX, ["PRV_DA", "Esophagus", "Trachea", "SpinalCord"]), (VASOS, ["Stomach"]),
         (TORAX, ["Heart"], {"opaco": 0.35}), (TORAX, ["Lung_*"], {"vidro": True, "opaco": 0.5})]
FIGADO, BACO, VENTRICULO = (TORAX, ["Liver"]), (VASOS, ["Spleen"]), (CARDIACO, {"2": "Ventricle_L"}, {"cor": CORES_CAMARAS["Ventricle_L"]})


TIRAS = {
    "tira-corpo-inteiro": dict(tasks=["total_v3", "full"], caso="s0864", legenda=False, giro=(20, 5), estruturas=[
        ("ts", ["*"], {"exceto": OSSOS + MUSCULOS + PULMOES}), ("ts", PULMOES, {"vidro": True, "opaco": 0.5}),
        ("ts", OSSOS + MUSCULOS, {"no3d": False})]),
    "tira-study": dict(tasks=["study", "pp"], caso="s0239", giro=(20, 5), estruturas=[
        (STUDY, ["*"], {"exceto": ("Lungs", "Lung_*", "Bag_Bowel_OAR", "Bone_Pelvic", "Vertebrae_*", "Femur_*", "IliacCrest_*")}),
        (STUDY, ["Lung_*"], {"vidro": True, "opaco": 0.5}),
        (STUDY, ["Bag_Bowel_OAR", "Bone_Pelvic", "Vertebrae_*", "Femur_*"], {"no3d": False})]),
    "tira-olhos-glandulas": dict(tasks=["head_glands_cavities"], caso="s0152", cabeca=True, estruturas=[
        (VIA, ["Eye_*", "Lens_*", "OpticNrv_*", "EAC_*"]), ("rs:s0152/cabeca_pescoco", ["Parotid_*", "Glnd_Subman_*"])]),
    "tira-orgaos-pescoco": dict(tasks=["cubero_hn"], caso="s1112", cabeca=True, estruturas=[
        (CP, ["Parotid_*", "Glnd_Subman_*", "Bone_Mandible", "Cavity_Oral", "Musc_Constr_*", "Larynx", "Glnd_Thyroid", "Esophagus",
              "SpinalCord", "Brainstem", "Eye_*", "OpticNrv_*", "Ear_Internal_*", "TMJ_*"])]),
    "tira-cocleas": dict(tasks=["cads_558"], caso="s0152", cabeca=True, janela="osso", campo3d=150, liso_mm=0.7, liso3d_mm=0.8,
                         campo={"axial": 150, "coronal": 150, "sagital": 150}, estruturas=[("rs:s0152/coclea", ["Cochlea_*"])]),
    "tira-musculos-pescoco": dict(tasks=["headneck_muscles"], caso="s1112", cabeca=True, janela="pescoco", estruturas=[
        (CP, ["Sclmast_*", "Scalene_*", "Platysma_*", "Musc_Constr_*"])]),
    "tira-laringe-jugulares": dict(tasks=["headneck_bones_vessels"], caso="s0923", cabeca=True, janela="pescoco",
                                   cores={"Cartlg_Cricoid": "#ffd166", "V_Jugular_R": "#6aa5ff", "V_Jugular_L": "#3f7fe8"}, estruturas=[
        ("rot:torax/s0923/anatomia.nii.gz", {"20": "Cartlg_Thyroid", "19": "Cartlg_Cricoid", "23": "V_Jugular_R", "24": "V_Jugular_L"})]),
    "tira-niveis": dict(tasks=["hnlnl"], caso="s1112", cabeca=True, janela="pescoco", estruturas=[
        (CP, NIVEIS), (CP, ["Bone_Mandible"], FUNDO3D)]),
    "tira-cabeca-pescoco": dict(tasks=["cabeca_pescoco_simples"], caso="s1112", cabeca=True, janela="pescoco",
                                estruturas=[(CP, NIVEIS + ["Parotid_*", "Glnd_Subman_*", "Bone_Mandible", "Cavity_Oral", "Larynx",
                                                  "Glnd_Thyroid", "Esophagus", "Trachea", "SpinalCord", "Brainstem"])]),
    "tira-cabeca-pescoco-avancado": dict(tasks=["cabeca_pescoco"], caso="s1112", cabeca=True, janela="pescoco", cores=CORES_DO_AVANCADO, estruturas=[
        (CP, ["Ear_Internal_*", "Sclmast_*", "Platysma_*", "Scalene_*"]), (CP, NIVEIS, {"no3d": False}),
        (CP, ["Parotid_*", "Glnd_Subman_*", "Cavity_Oral", "Larynx", "Glnd_Thyroid", "Esophagus", "Trachea", "SpinalCord", "Brainstem"], {"no3d": False}),
        (CP, ["Bone_Mandible"], FUNDO3D)]),
    "tira-cranio": dict(tasks=["cranio"], caso="s0152", cabeca=True, janela="encefalo", olhar={"y": 232, "z": 318},
                        campo={"axial": 214, "coronal": 190, "sagital": 214}, estruturas=[
        (VIA, ["Brainstem", "Eye_*", "Lens_*", "OpticNrv_*", "OpticChiasm", "OpticTract_*", "Pituitary", "PituitStalk", "EAC_*"]),
        (VIA, ["Brain"], {"vidro": True, "opaco": 0.55, "foco": False})]),
    "tira-encefalo": dict(tasks=["cranio_ct"], caso="s1112", cabeca=True, janela="encefalo", olhar={"x": 7, "y": 205, "z": 268},
                          campo={"axial": 196, "coronal": 176, "sagital": 196}, campo3d=190, centro3d=(7, 205, 262), estruturas=[
        (VIA_1112, ["Brainstem", "OpticChiasm"]), (VIA_1112, ["Brain"], FUNDO3D)]),
    "tira-quiasma": dict(tasks=["quiasma_hipofise"], caso="s1112", cabeca=True, janela="mole", liso_mm=0.7, liso3d_mm=0.8,
                         campo={"axial": 120, "coronal": 120, "sagital": 120}, estruturas=[
                             (VIA_1112, ["OpticChiasm", "OpticTract_*", "Pituitary", "PituitStalk"])]),
    "tira-cavidades": dict(tasks=["trunk_cavities"], caso="s0239", estruturas=[
        (FULL, ["Pericardium"]), (FULL, ["Mediastinum"], {"vidro": True, "opaco": 0.9}),
        (FULL, ["Cavity_Thorac", "Cavity_Abdomi"], {"vidro": True, "opaco": 0.7})],
        cores={"Pericardium": "#ff6b6b", "Mediastinum": "#b794f6", "Cavity_Thorac": "#63c7ff", "Cavity_Abdomi": "#f5b041"}),
    "tira-nodulos": dict(tasks=["lung_nodules", "achados"], caso="s0796", janela="pulmao", estruturas=[
        ("rot:s0796/lung_nodules.nii.gz", {"1": "lung_nodules"}),
        ("ts", {"lung_*_left": "Lung_L", "lung_*_right": "Lung_R"}, {"vidro": True, "opaco": 0.6})]),
    "tira-mamas": dict(tasks=["breasts"], caso="s0589", estruturas=[
        ("rot:torax/s0589/anatomia.nii.gz", {"1": "Breast_R", "2": "Breast_L"})]),
    "tira-protocolo-mama": dict(tasks=["mama"], caso="s0829", estruturas=MAMAS + [FIGADO, BACO, VENTRICULO]),
    "tira-mama-direita": dict(tasks=["mama_direita"], caso="s0829", estruturas=MAMAS + [FIGADO]),
    "tira-mama-esquerda": dict(tasks=["mama_esquerda"], caso="s0829", estruturas=MAMAS + [BACO, VENTRICULO]),
    "tira-mama-drenagens": dict(tasks=["mama_drenagens"], caso="s0589", cores=CORES_DA_AXILA, estruturas=[
        ("rot:torax/s0589/niveis.nii.gz", {"1": "LN_Ax_L1", "2": "LN_Ax_L2", "3": "LN_Ax_L3", "4": "LN_Ax_L4", "5": "LN_IMN"}, {"fina": True}),
        ("rot:torax/s0589/anatomia.nii.gz", {"1": "Breast_R", "2": "Breast_L"}, {"vidro": True, "opaco": 0.35})]),
    "tira-vasos-pulmao": dict(tasks=["lung_vessels"], caso="s0829", janela="pulmao", estruturas=[
        (VASOS, {"lung_airways": "Airways", "lung_arteries": "LungArteries", "lung_veins": "LungVeins"})]),
    "tira-segmentos-hepaticos": dict(tasks=["liver_segments"], caso="s0239", cores=COUINAUD, estruturas=[SEGMENTOS]),
    "tira-sbrt-figado": dict(tasks=["sbrt_figado"], caso="s0239", cores=COUINAUD, estruturas=[
        SEGMENTOS, (STUDY, ["Bag_Bowel_OAR"], {"opaco": 0.4})]),
    "tira-musculos-tronco": dict(tasks=["abdominal_muscles"], caso="s0914", cores=CORES_MUSCULOS, estruturas=[
        ("rot:torax/s0914/anatomia.nii.gz", {"3": "Musc_PecMaj_R", "4": "Musc_PecMaj_L", "5": "Musc_SerAnt_R", "6": "Musc_SerAnt_L",
                                             "7": "Musc_LatDor_R", "8": "Musc_LatDor_L", "9": "Musc_Trapez_R", "10": "Musc_Trapez_L"})]),
    "tira-prostata-vesiculas": dict(tasks=["cads_556_prostate"], caso="s0899", folga=1.6, campo3d=95, estruturas=[
        (PROSTATA, ["ProstaticArea", "SeminalVes"]), (PROSTATA, ["Bladder"], FUNDO3D)]),
    "tira-prostata": dict(tasks=["prostata"], caso="s0899", estruturas=[
        (PROSTATA, ["ProstaticArea", "SeminalVes", "Bladder", "Rectum", "Femur_OAR_*"])]),
    "tira-corpos-discos": dict(tasks=["vertebrae_body"], caso="s0236", giro=(58, 6), janela="osso", campo={"axial": 210},
                               cores={"vertebrae_bod": "#f0dfae", "intervertebra": "#4cc9f0"}, estruturas=[
        (COLUNA, {"vertebrae_bod": "vertebrae_bod", "intervertebra": "intervertebra"})]),
    "tira-coluna": dict(tasks=["coluna"], caso="s0236", giro=(58, 6), janela="osso", vidro=0, corte={"z": 414}, campo={"axial": 200},
                        cores={"vertebrae_bod": "#8be28b", "intervertebra": "#4cc9f0"}, estruturas=[
        (COLUNA, ["Vertebrae_T9", "Vertebrae_T1?", "Vertebrae_L?", "Sacrum", "SpinalCord", "CaudaEquina", "intervertebra"]),
        (COLUNA, ["vertebrae_bod", "GreatArteries", "GreatVeins", "Kidney_*"], {"no3d": False, "foco": False})]),
    "tira-drenagem-masculina": dict(tasks=["lnl_pelvis_m", "prostata_pelve"], caso="s0646", giro=(18, 10), estruturas=[
        ("rot:pelve/s0646/drenagens.nii.gz", CADEIAS), ("ts", {"urinary_bladder": "Bladder"}, FUNDO3D),
        ("rot:pelve/s0646/protocolo.nii.gz", {"2+3": "ProstateSV"})]),
    "tira-drenagem-feminina": dict(tasks=["lnl_pelvis_f", "pelve_ginecologica"], caso="s0951", giro=(18, 10), estruturas=[
        ("rot:pelve/s0951/drenagens.nii.gz", CADEIAS), ("ts", {"urinary_bladder": "Bladder"}, FUNDO3D),
        ("rot:pelve/s0951/protocolo.nii.gz", {"4": "UterusRef"})]),
    "tira-reto": dict(tasks=["lnl_pelvis_reto", "reto_pelve"], caso="s0724", giro=(35, 10), estruturas=[
        ("rot:pelve/s0724/ctv_reto.nii.gz", {"2": "Mesorectum"}),
        ("rot:pelve/s0724/drenagens.nii.gz", {k: v for k, v in CADEIAS.items() if k in "56789"}),
        ("rot:pelve/s0724/ctv_reto.nii.gz", {"1+2": "RECTUM_UNION"}, {"no3d": False}),
        ("rot:pelve/s0724/protocolo.nii.gz", {"1": "Rectum"})]),
    "tira-loja-drenagens": dict(tasks=["lnl_pelvis_loja", "loja_prostatica"], caso="s0971", giro=(18, 10), estruturas=[
        ("rot:pelve/s0971/loja.nii.gz", {"1": "ProstateBed"}), ("rot:pelve/s0971/drenagens.nii.gz", CADEIAS),
        ("ts", {"urinary_bladder": "Bladder"}, FUNDO3D)]),
    "tira-peca-comum": dict(tasks=["peca_comum"], caso="s0951", giro=(18, 10), estruturas=[
        ("rot:pelve/s0951/soma.nii.gz", {"5": "LN_IliacCom_R"}), ("ts", {"urinary_bladder": "Bladder"}, FUNDO3D)]),
    "tira-peca-externa": dict(tasks=["peca_externa"], caso="s0951", giro=(18, 10), estruturas=[
        ("rot:pelve/s0951/soma.nii.gz", {"1": "LN_IliacExt_R", "2": "LN_IliacExt_L"}), ("ts", {"urinary_bladder": "Bladder"}, FUNDO3D)]),
    "tira-peca-inguinal": dict(tasks=["peca_inguinal"], caso="s0951", giro=(18, 10), estruturas=[
        ("rot:pelve/s0951/soma.nii.gz", {"3": "LN_Inguinal_R", "4": "LN_Inguinal_L"}), ("ts", {"urinary_bladder": "Bladder"}, FUNDO3D)]),
    "tira-peca-canal": dict(tasks=["peca_canal"], caso="s0951", giro=(35, 10), estruturas=[
        ("rot:pelve/s0951/soma.nii.gz", {"6": "AnalCanalVol"}), ("rot:pelve/s0951/protocolo.nii.gz", {"1": "Rectum"}),
        ("ts", {"urinary_bladder": "Bladder"}, FUNDO3D)]),
    "tira-loja": dict(tasks=["loja_sem_drenagens"], caso="s0971", estruturas=[
        ("rot:pelve/s0971/loja.nii.gz", {"1": "ProstateBed"}), ("rs:s0971/loja_prostatica", ["Bladder", "Rectum", "Femur_OAR_*"])]),
    "tira-prv-da": dict(tasks=["prv_da"], caso="s0829", campo3d=190, campo={"axial": 190, "coronal": 190, "sagital": 190}, estruturas=[
        (TORAX, ["PRV_DA"]), (TORAX, ["Heart", "GreatArteries"], dict(FUNDO3D, opaco=0.8))]),
    "tira-costelas": dict(tasks=["moose_ribs"], caso="s0829", janela="osso", ossos=("vertebrae_*", "sternum", "clavicula_*", "scapula_*"),
                          estruturas=[(TORAX, ["Ribs_*"])]),
    "tira-reto-pelvico": dict(tasks=["jhu_rectum"], caso="s0899", folga=1.6, giro=(40, 8), campo={"axial": 150}, estruturas=[
        (PROSTATA, ["Rectum"]), (PROSTATA, ["Bladder"], FUNDO3D)]),
    "tira-coracao": dict(tasks=["coracao_completo", "moose_lv"], caso="s0829", cores=CORES_CAMARAS, folga=1.35, estruturas=[
        (CARDIACO, CAMARAS), (TORAX, ["PRV_DA"])]),
    "tira-torax": dict(tasks=["torax"], caso="s0829", estruturas=[
        ("rs:s0829a/torax_1011", ["Heart", "Trachea", "Esophagus", "GreatArteries", "GreatVeins", "SpinalCord", "PRV_DA", "lung_nodules"]),
        ("rs:s0829a/torax_1011", ["Lung_*"], {"vidro": True, "opaco": 0.5})]),
    "tira-sbrt-torax": dict(tasks=["sbrt_pulmao"], caso="s0829", janela="pulmao", estruturas=[
        (TORAX, ["lung_nodules", "LungArteries", "LungVeins", "Heart", "Trachea", "Esophagus", "SpinalCord"]),
        (TORAX, ["ChestWall_*", "Breast_*"], {"no3d": False}), (TORAX, ["Lung_L", "Lung_R"], {"vidro": True, "opaco": 0.5})]),
    "tira-abdome": dict(tasks=["abdome"], caso="s0239", estruturas=[
        (STUDY, ["Liver", "Gallbladder", "Spleen", "Pancreas", "Stomach", "Duodenum", "Bowel_Large", "Bowel_Small", "Kidney_L", "Kidney_R"]),
        (STUDY, ["GreatArteries", "GreatVeins"], {"foco": False})]),
    "tira-pelve": dict(tasks=["pelve"], caso="s0899", estruturas=[
        (PROSTATA, ["Bladder", "Rectum", "Anus", "Femur_OAR_*", "CaudaEquina"]),
        (PROSTATA, ["Bag_Bowel_OAR"], {"opaco": 0.35, "foco": False}), (PROSTATA, ["Bone_Pelvic"], {"no3d": False, "foco": False})]),
    "tira-anatomia-toracica": dict(tasks=["anatomia_toracica"], caso="s0829", janela="pulmao", giro=(28, 8), estruturas=[
        (VASOS, {"lung_airways": "Airways", "lung_arteries": "LungArteries", "lung_veins": "LungVeins"}),
        (TORAX, ["Heart", "Ribs_*", "lung_nodules", "Esophagus"])]),
    "tira-comparacao": dict(tasks=["cads"], caso="s0899", folga=2.0, estruturas=[
        ("rot:s0899/prostate_ts.nii.gz", {"1": "Prostate_ts"}, {"cor": "#4da3ff"}),
        ("rot:s0899/prostate_cads.nii.gz", {"1": "Prostate_cds"}, {"cor": "#ffb45c", "opaco": 0.6})]),
    "tira-craniofacial": dict(tasks=["craniofacial_structures"], caso="s0152", cabeca=True, janela="osso", vidro=0, estruturas=[
        (VIA, ["Skull"]), ("rs:s0152/cabeca_pescoco", ["Bone_Mandible"])]),
}




@lru_cache(maxsize=1)
def carregar_tc(caminho):
    h = nib.load(str(caminho))
    m, pontas = h.affine.copy(), 4
    # GUARDA: em alguns casos, as últimas fatias trazem o eco da reamostragem, com valores fora da escala da TC.
    m[:3, 3] += m[:3, 2] * pontas
    return np.clip(np.asanyarray(h.dataobj)[:, :, pontas:-pontas], -1024, 3071).astype(np.int16), m


class Estrutura:
    """Ocupação de 0 a 255 num recorte, com a matriz que leva o índice ao corpo em mm (RAS)."""

    def __init__(self, nome, oc, matriz):
        self.nome, self.oc, self.matriz = nome, oc, matriz
        self.cor, self.opaco, self.vidro, self.contornos = (255, 255, 255), 1.0, False, False
        self.contexto, self.foco, self.no3d, self.nocorte, self.fina = False, True, True, True, False

    def pontos(self):
        p = max(1, int(round((self.oc.size / 1e6) ** (1 / 3))))
        ijk = np.argwhere(self.oc[::p, ::p, ::p] > 127) * p
        if not ijk.size:
            ijk = np.argwhere(self.oc > 127)
        return ijk @ self.matriz[:3, :3].T + self.matriz[:3, 3]


def alisar(oc, sigma):
    """Borda alisada e o corte que devolve o mesmo volume: estrutura fina não some no filtro."""
    v = ndi.gaussian_filter(oc.astype(np.float32) / 255.0, sigma, mode="constant")
    return v, min(max(corte_do_volume(v, oc.sum(dtype=np.int64) / 255.0), 0.12), 0.6)


def corte_do_volume(v, voxels):
    chato, n = v.ravel(), int(round(float(voxels)))
    return float(np.partition(chato, chato.size - n)[chato.size - n]) if 0 < n < chato.size else 0.5


def ligar_cortes(oc, px, passo, mm):
    """Superfície entre os contornos de um RTSTRUCT, pela distância com sinal até a borda: a malha sai sem degrau."""
    v = np.empty(oc.shape, np.float32)
    cheios = oc.max(axis=(0, 1)) > 127
    for k in np.flatnonzero(cheios):
        m = np.ascontiguousarray(oc[:, :, k] > 127).astype(np.uint8)
        d = cv2.distanceTransform(m, cv2.DIST_L2, 5) - cv2.distanceTransform(1 - m, cv2.DIST_L2, 5)
        v[:, :, k] = (d - np.where(m, 0.5, -0.5)) * px
    dentro = np.flatnonzero(cheios)
    for k in np.flatnonzero(~cheios):
        perto = dentro[np.abs(dentro - k).argmin()]
        v[:, :, k] = np.minimum(v[:, :, perto], 0) - passo * abs(k - perto)
    vezes = max(1, int(round(passo / px)))
    k = np.arange((oc.shape[2] - 1) * vezes + 1, dtype=np.float32) / vezes
    b = np.minimum(k.astype(int), oc.shape[2] - 2)
    v = v[..., b] * (1 - (k - b)) + v[..., b + 1] * (k - b)
    v = ndi.gaussian_filter(v, (mm / px, mm / px, max(mm, passo) * vezes / passo), mode="nearest")
    return v, corte_do_volume(v, (oc > 127).sum() * vezes), vezes


@lru_cache(maxsize=90)
def mascara_ts(arquivo):
    h = nib.load(arquivo)
    return recorte(np.asanyarray(h.dataobj) > 0, h.affine)


def recorte(mascara, matriz, folga=5):
    """Recorta a máscara cheia e devolve a ocupação com a matriz do recorte."""
    eixos = [np.flatnonzero(mascara.any(axis=tuple(k for k in range(3) if k != e))) for e in range(3)]
    if not eixos[0].size:
        return None
    baixo = [max(0, e[0] - folga) for e in eixos]
    alto = [min(n, e[-1] + 1 + folga) for e, n in zip(eixos, mascara.shape)]
    pedaco = mascara[baixo[0]:alto[0], baixo[1]:alto[1], baixo[2]:alto[2]]
    pedaco = np.pad(pedaco, 1)
    m = matriz.copy()
    m[:3, 3] = matriz[:3, :3] @ (np.array(baixo) - 1) + matriz[:3, 3]
    return (pedaco > 0).astype(np.uint8) * 255, m


@lru_cache(maxsize=2)
def ler_rtstruct(raiz, padrao):
    import pydicom
    saida = {}
    for arquivo in [q for p in sorted(Path(raiz).glob(padrao)) for q in (sorted(p.rglob("RS*.dcm")) if p.is_dir() else [p])]:
        d = pydicom.dcmread(str(arquivo))
        nomes = {int(r.ROINumber): str(r.ROIName) for r in d.StructureSetROISequence}
        for c in d.ROIContourSequence:
            nome = re.sub(r"_ai$", "", nomes[int(c.ReferencedROINumber)])
            # GUARDA: ContourData cria um objeto por número, e o corpo todo tem milhões deles; o texto do arquivo é lido direto.
            linhas = [np.fromstring(q.get_item(0x30060050).value.decode("ascii"), np.float32, sep="\\").reshape(-1, 3)
                      for q in getattr(c, "ContourSequence", [])]
            if linhas:
                saida.setdefault(nome, (linhas, tuple(int(v) for v in c.ROIDisplayColor)))
    return saida


def encher(linhas, fino=4):
    """Contornos do RTSTRUCT (LPS) em ocupação: cada anel troca dentro por fora, e a borda guarda a fração do pixel."""
    ras = [l * (-1, -1, 1) for l in linhas]
    todos = np.concatenate(ras)
    alturas = np.unique(np.round(todos[:, 2], 2))
    passo = float(np.median(np.diff(alturas))) if alturas.size > 1 else 1.5
    px = min(max(float(np.ptp(todos[:, :2], axis=0).max()) / 220, 0.5), 1.5)
    x0, y0 = todos[:, 0].min() - 8, todos[:, 1].min() - 8
    nx, ny = (int(math.ceil((todos[:, e].max() + 8 - o) / px)) for e, o in ((0, x0), (1, y0)))
    folga = 6
    z0 = alturas[0] - folga * passo
    nz = int(round((alturas[-1] - alturas[0]) / passo)) + 1 + 2 * folga
    vol = np.zeros((nx, ny, nz), np.uint8)
    por_corte = {}
    for l in ras:
        por_corte.setdefault(int(round((l[0, 2] - z0) / passo)), []).append(l)
    for k, ls in por_corte.items():
        soma = np.zeros((nx * fino, ny * fino), np.uint8)
        for l in ls:
            um = np.zeros_like(soma)
            pts = np.stack([((l[:, 1] - y0) / px + 0.5) * fino - 0.5, ((l[:, 0] - x0) / px + 0.5) * fino - 0.5], 1)
            cv2.fillPoly(um, [np.round(pts * 16).astype(np.int32)], 1, shift=4)
            soma ^= um
        vol[:, :, k] = cv2.resize(soma * 255, (ny, nx), interpolation=cv2.INTER_AREA)
    m = np.diag([px, px, passo, 1.0])
    m[:3, 3] = (x0, y0, z0)
    return vol, m




def grade(plano, centro, campo, n):
    """Pontos do corpo (RAS) de cada pixel do quadro. Direita do paciente à esquerda da imagem; sagital de frente para a esquerda."""
    passo = campo / n
    t = (np.arange(n) - (n - 1) / 2) * passo
    c, l = np.meshgrid(t, t)
    x, y, z = (np.full_like(c, v) for v in centro)
    if plano == "axial":
        return np.stack([x - c, y - l, z])
    if plano == "coronal":
        return np.stack([x - c, y, z - l])
    return np.stack([x, y - c, z - l])


def amostrar(vol, matriz, pontos, ordem, fora, filtro=None):
    """Valor do volume em cada ponto. Só a fatia em volta do plano é lida, e o filtro devolve a fatia alisada e o corte dela."""
    forma, corte = pontos.shape[1:], None
    inv = np.linalg.inv(matriz)
    ijk = inv[:3, :3] @ pontos.reshape(3, -1) + inv[:3, 3:4]
    dentro = np.all((ijk >= -0.5) & (ijk <= np.array(vol.shape)[:, None] - 0.5), axis=0)
    saida = np.full(ijk.shape[1], fora, np.float32)
    if dentro.any():
        q = ijk[:, dentro]
        baixo = np.maximum(np.floor(q.min(1)).astype(int) - 7, 0)
        alto = np.minimum(np.ceil(q.max(1)).astype(int) + 8, vol.shape)
        bloco = vol[baixo[0]:alto[0], baixo[1]:alto[1], baixo[2]:alto[2]]
        bloco, corte = filtro(bloco) if filtro else (bloco.astype(np.float32), None)
        saida[dentro] = ndi.map_coordinates(bloco, q - baixo[:, None], order=ordem, mode="nearest")
    return saida.reshape(forma), dentro.reshape(forma), corte


def cor_do_cinza(hu, janela):
    c, l = JANELAS[janela] if isinstance(janela, str) else janela
    v = np.clip((hu - (c - l / 2)) / l, 0, 1)[..., None] ** 0.95
    return FUNDO + (CLARO - FUNDO) * v


def so_o_corpo(tc, matriz, plano, pontos, cabeca, mm=1.25):
    """O que o quadro mostra: sem a mesa e o apoio de cabeça e, no sagital da cabeça, sem o que passa à frente dos ossos da face."""
    eixo = {"axial": 2, "coronal": 1, "sagital": 0}[plano]
    meio = matriz[:3, :3] @ (np.array(tc.shape) / 2) + matriz[:3, 3]
    meio[eixo] = pontos[eixo].flat[0]
    n = int((np.linalg.norm(matriz[:3, :3], axis=0) * tc.shape).max() / mm) + 20
    todo = grade(plano, meio, n * mm, n)
    hu, dentro, _ = amostrar(tc, matriz, todo, 1, -1000)
    corpo = maiores_pecas(cv2.morphologyEx((hu > -300).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)))
    if plano != "axial":
        # GUARDA: o pulmão cortado pelo fim da TC fica aberto para fora; sem fechar a borda, ele sumiria do quadro.
        for linha in np.flatnonzero(dentro.any(1))[[0, -1]]:
            c = np.flatnonzero(corpo[linha])
            if c.size:
                corpo[linha, c[0]:c[-1] + 1] = 1
        corpo = maiores_pecas(corpo)
    corpo = cv2.dilate(corpo, np.ones((3, 3), np.uint8))
    if cabeca and plano == "sagital":
        k, rot, st, _ = cv2.connectedComponentsWithStats(((hu > 230) & (corpo > 0)).astype(np.uint8))
        osso = [i for i in range(1, k) if st[i, cv2.CC_STAT_AREA] * mm * mm > 20]
        if not osso:
            raise SystemExit("O corte sagital não tem osso para tirar o perfil do rosto.")
        casca = np.zeros(hu.shape, np.uint8)
        cv2.fillConvexPoly(casca, cv2.convexHull(np.argwhere(np.isin(rot, osso))[:, ::-1].astype(np.int32)), 1)
        linhas = np.flatnonzero(casca.any(axis=1))
        frente = np.interp(np.arange(n), linhas, casca[linhas].argmax(axis=1)) - 4 / mm
        corpo[np.arange(n)[None, :] < frente[:, None]] = 0
    c, l = {"axial": (0, 1), "coronal": (0, 2), "sagital": (1, 2)}[plano]
    onde = [((todo[k].flat[0] - pontos[k]) / mm).astype(np.float32) for k in (c, l)]
    return cv2.remap(corpo.astype(np.float32), onde[0], onde[1], cv2.INTER_LINEAR) > 0.5


def maiores_pecas(mascara):
    linhas, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    areas = [cv2.contourArea(l) for l in linhas]
    cheia = np.zeros_like(mascara)
    cv2.drawContours(cheia, [l for l, s in zip(linhas, areas) if s > 0.04 * max(areas)], -1, 1, -1)
    return cheia


def quadro_do_corte(tc, matriz, plano, centro, campo, estruturas, receita):
    n = QUADRO * ESCALA
    pts = grade(plano, centro, campo, n)
    ruido = RUIDO.get(receita.get("caso"))
    hu, dentro, _ = amostrar(tc, matriz, pts, 3, -1000, ruido and (lambda b: (ndi.gaussian_filter(b.astype(np.float32), ruido), None)))
    img = cor_do_cinza(hu, receita.get("janela", "mole"))
    na_tc = dentro.astype(np.uint8)
    dentro &= so_o_corpo(tc, matriz, plano, pts, receita.get("cabeca"))
    borda = cv2.GaussianBlur(dentro.astype(np.float32), (0, 0), 2.0)[..., None]
    img = FUNDO + (img - FUNDO) * borda
    marcas = []
    pontos = grade(plano, centro, campo, n // 2)
    for e in estruturas:
        if not e.nocorte:
            continue
        sigma = receita.get("liso_mm", 1.0) / np.linalg.norm(e.matriz[:3, :3], axis=0)
        s, _, corte = amostrar(e.oc, e.matriz, pontos, 1, 0.0, lambda b: alisar(b, sigma))
        if corte is None or s.max() <= corte:
            continue
        m = (cv2.resize(s, (n, n), interpolation=cv2.INTER_CUBIC) > corte) * na_tc
        if m.any():
            marcas.append((int(m.sum()), e, m))
    marcas.sort(key=lambda t: -t[0])
    for area, e, m in marcas:
        fraco = 0.13 if area > 0.18 * n * n else 0.24
        a = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.0)[..., None] * fraco
        img = img * (1 - a) + np.array(e.cor, np.float32) * a
    tela = np.clip(img, 0, 255).astype(np.uint8).copy()
    for _, e, m in marcas:
        linhas, _ = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        cv2.polylines(tela, [l for l in linhas if len(l) > 6], True, tuple(int(v) for v in e.cor), 5, cv2.LINE_AA)
    return cv2.resize(tela, (QUADRO, QUADRO), interpolation=cv2.INTER_AREA), [e.nome for _, e, _ in marcas]




VIDRO = """//VTK::Light::Impl
 float borda = 1.0 - abs(normalVCVSOutput.z);
 fragOutput0.a = opacity * (0.10 + 0.90 * pow(borda, 1.7));
"""


def malha(e, mm):
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk
    matriz, passo = e.matriz.copy(), np.linalg.norm(e.matriz[:3, :3], axis=0)
    if e.contornos:
        v, corte, vezes = ligar_cortes(e.oc, passo[0], passo[2], mm)
        matriz[:3, 2] /= vezes
    else:
        # GUARDA: a faixa fina de um nível tem dois voxels. Com o alisamento dos outros ela se apaga e a borda sai desfiada.
        v, corte = alisar(e.oc, 0.7 * passo.min() / passo if e.fina else np.maximum(mm / passo, 1.2))
    img = vtk.vtkImageData()
    img.SetDimensions(*v.shape)
    dados = numpy_to_vtk(v.ravel(order="F"), deep=True)
    img.GetPointData().SetScalars(dados)
    f = vtk.vtkFlyingEdges3D()
    f.SetInputData(img)
    f.SetValue(0, corte)
    f.ComputeNormalsOn()
    m4 = vtk.vtkMatrix4x4()
    m4.DeepCopy(matriz.ravel())
    t = vtk.vtkTransform()
    t.SetMatrix(m4)
    p = vtk.vtkTransformPolyDataFilter()
    p.SetTransform(t)
    p.SetInputConnection(f.GetOutputPort())
    p.Update()
    if not p.GetOutput().GetNumberOfPoints():
        return None
    w = vtk.vtkWindowedSincPolyDataFilter()
    w.SetInputConnection(p.GetOutputPort())
    w.SetNumberOfIterations(20)
    w.SetPassBand(0.06)
    w.BoundarySmoothingOff()
    w.FeatureEdgeSmoothingOff()
    w.NonManifoldSmoothingOn()
    w.NormalizeCoordinatesOn()
    w.Update()
    return w.GetOutput()


def quadro_3d(estruturas, contexto, campo, receita):
    import vtk
    from vtk.util.numpy_support import vtk_to_numpy
    r = vtk.vtkRenderer()
    r.SetBackground(*(FUNDO / 255.0))
    limites, todos = [], []
    for e in estruturas + contexto:
        superficie = malha(e, receita.get("liso3d_mm", 1.3))
        if superficie is None:
            continue
        m = vtk.vtkPolyDataMapper()
        m.SetInputData(superficie)
        m.ScalarVisibilityOff()
        a = vtk.vtkActor()
        a.SetMapper(m)
        q = a.GetProperty()
        q.SetInterpolationToPhong()
        q.SetColor(*(np.array(e.cor) / 255.0))
        q.SetAmbient(0.16)
        q.SetDiffuse(0.86)
        q.SetSpecular(0.22)
        q.SetSpecularPower(26)
        q.SetOpacity(e.opaco)
        if e.vidro:
            q.SetSpecular(0.05)
            a.GetShaderProperty().AddFragmentShaderReplacement("//VTK::Light::Impl", True, VIDRO, False)
        todos.append(a.GetBounds())
        if e.foco:
            limites.append(a.GetBounds())
        r.AddActor(a)
    b = np.array(limites)
    meio = np.array([(b[:, 2 * k].min() + b[:, 2 * k + 1].max()) / 2 for k in range(3)])
    alvo = np.array(receita.get("centro3d", meio), float)
    t = np.array(todos).reshape(-1, 3, 2)
    # GUARDA: a sombra guarda a profundidade em meia precisão; com a câmera longe, ela marca faixas na superfície.
    longe = float(np.linalg.norm(np.abs(t - alvo[None, :, None]).max(axis=(0, 2)))) + 5
    cam = r.GetActiveCamera()
    cam.ParallelProjectionOn()
    cam.SetFocalPoint(*alvo)
    cam.SetPosition(alvo[0], alvo[1] + longe, alvo[2])
    cam.SetViewUp(0, 0, 1)
    giro, alto = receita.get("giro", (22, 8))
    cam.Azimuth(giro)
    cam.Elevation(alto)
    cam.OrthogonalizeViewUp()
    cam.SetParallelScale(campo / 2)
    r.RemoveAllLights()
    r.AutomaticLightCreationOff()
    for pos, forca in (((-0.55, 0.75, 1.0), 0.86), ((0.9, 0.1, 0.6), 0.34), ((0.0, -0.9, 0.35), 0.16)):
        luz = vtk.vtkLight()
        luz.SetLightTypeToCameraLight()
        luz.SetPosition(*pos)
        luz.SetFocalPoint(0, 0, 0)
        luz.SetIntensity(forca)
        r.AddLight(luz)
    r.SetUseDepthPeeling(1)
    r.SetMaximumNumberOfPeels(12)
    r.SetOcclusionRatio(0.0)
    r.UseSSAOOn()
    r.SetSSAORadius(receita.get("sombra_mm", campo * 0.06))
    r.SetSSAOBias(max(campo * 0.003, longe / 900))
    r.SetSSAOKernelSize(192)
    r.SSAOBlurOn()
    j = vtk.vtkRenderWindow()
    j.SetOffScreenRendering(1)
    j.SetMultiSamples(0)
    j.SetAlphaBitPlanes(1)
    n = QUADRO * ESCALA
    j.SetSize(n, n)
    j.AddRenderer(r)
    r.ResetCameraClippingRange()
    j.Render()
    f = vtk.vtkWindowToImageFilter()
    f.SetInput(j)
    f.SetInputBufferTypeToRGB()
    f.ReadFrontBufferOff()
    f.Update()
    o = f.GetOutput()
    d = o.GetDimensions()
    img = vtk_to_numpy(o.GetPointData().GetScalars()).reshape(d[1], d[0], -1)[::-1, :, :3]
    j.Finalize()
    return cv2.resize(np.ascontiguousarray(img), (QUADRO, QUADRO), interpolation=cv2.INTER_AREA)




@lru_cache(maxsize=None)
def cor_do_app(nome):
    os.environ.setdefault("RADAI_CALIB_DIR", str(Path(os.environ.get("TEMP", ".")) / "tiras_da_ajuda"))
    if str(RAIZ / "app") not in sys.path:
        sys.path.insert(0, str(RAIZ / "app"))
    import engine
    return engine._color(nome)


def reunir(receita, a):
    """Carrega as estruturas da receita: lista de (fonte, nomes, opções). Nome aceita curinga; {de: para} troca o nome."""
    caso = Path(a.tc) / receita["caso"]
    saida = []
    for item in receita["estruturas"]:
        fonte, nomes, op = (tuple(item) + ({},))[:3]
        troca = nomes if isinstance(nomes, dict) else {n: n for n in nomes}
        def achar(existentes, padrao):
            # GUARDA: no Windows, fnmatch.filter ignora maiúsculas, e "Lung_*" traria lung_nodules.
            return [n for n in sorted(existentes) if fnmatch.fnmatchcase(n, padrao)
                    and not any(fnmatch.fnmatchcase(n, p) for p in op.get("exceto", ()))]
        if fonte == "ts":
            existentes = {p.name[:-7]: p for p in (caso / "segmentations").glob("*.nii.gz")}
            for padrao, novo in troca.items():
                achados = achar(existentes, padrao)
                if novo != padrao and "*" in padrao:
                    hs = [nib.load(str(existentes[n])) for n in achados]
                    soma = np.any([np.asanyarray(h.dataobj) > 0 for h in hs], axis=0)
                    saida.append((Estrutura(novo, *recorte(soma, hs[0].affine)), op))
                    continue
                for n in achados:
                    r = mascara_ts(str(existentes[n]))
                    if r:
                        saida.append((Estrutura(novo if padrao == n else n, *r), op))
        elif fonte.startswith("rs:"):
            rois = ler_rtstruct(a.contornos, fonte[3:])
            for padrao, novo in troca.items():
                achados = achar(rois, padrao)
                if not achados:
                    raise SystemExit("%s: sem %s em %s" % (receita["id"], padrao, fonte))
                for n in achados:
                    um = Estrutura(novo if padrao == n else n, *encher(rois[n][0]))
                    um.contornos = True
                    saida.append((um, dict({"cor": rois[n][1]}, **op)))
        elif fonte.startswith("rot:"):
            achados = [p for base in (a.alvos, a.contornos) for p in sorted(Path(base).glob(fonte[4:]))]
            if not achados:
                raise SystemExit("%s: não achei %s" % (receita["id"], fonte))
            h = nib.load(str(achados[0]))
            v = np.asanyarray(h.dataobj)
            for rot, novo in troca.items():
                r = recorte(np.isin(v, [int(x) for x in rot.split("+")]), h.affine)
                if not r:
                    raise SystemExit("%s: rótulo %s vazio em %s" % (receita["id"], rot, fonte))
                saida.append((Estrutura(novo, *r), op))
        else:
            raise SystemExit("Fonte desconhecida: " + fonte)
    for e, op in saida:
        cor = receita.get("cores", {}).get(e.nome) or CORES_DA_TIRA.get(e.nome) or op.get("cor") or cor_do_app(e.nome)
        e.cor = tuple(int(cor[k:k + 2], 16) for k in (1, 3, 5)) if isinstance(cor, str) else tuple(cor)
        e.contexto, e.foco, e.fina = op.get("contexto", False), op.get("foco", True), op.get("fina", False)
        e.no3d, e.nocorte = op.get("no3d", True), op.get("nocorte", True)
        e.vidro, e.opaco = op.get("vidro", e.contexto), op.get("opaco", 0.55 if e.contexto else 1.0)
    return [e for e, _ in saida]


def conferir_lados(ident, estruturas):
    """Em RAS a direita do paciente é o x maior: o par trocado para o desenho."""
    x = {e.nome: float(e.pontos()[:, 0].mean()) for e in estruturas if e.nome[-2:] in ("_L", "_R")}
    trocados = [n[:-2] for n in x if n.endswith("_L") and x.get(n[:-1] + "R", x[n] + 1) <= x[n]]
    if trocados:
        raise SystemExit("%s: lado trocado em %s" % (ident, ", ".join(trocados)))


def ossos(receita, a):
    """Osso de fundo do 3D, em vidro: só a parte do esqueleto que cerca o que a figura mostra."""
    caso = Path(a.tc) / receita["caso"] / "segmentations"
    saida = []
    for p in sorted(caso.glob("*.nii.gz")):
        n = p.name[:-7]
        if not any(fnmatch.fnmatchcase(n, o) for o in receita.get("ossos", OSSOS)):
            continue
        r = mascara_ts(str(p))
        if r:
            e = Estrutura(n, *r)
            e.cor, e.opaco, e.vidro, e.contexto, e.foco = (226, 219, 200), receita.get("vidro", 0.55), True, True, False
            saida.append(e)
    return saida


def escolher(estruturas, eixo, meio, meia):
    """Corte perto do centro que mostra mais estruturas."""
    passo = 1.5
    alturas = np.arange(meio - meia, meio + meia + passo, passo)
    nota = -0.5 * np.abs(alturas - meio) / max(meia, passo)
    for e in estruturas:
        p = e.pontos()[:, eixo]
        h, _ = np.histogram(p, bins=np.append(alturas - passo / 2, alturas[-1] + passo / 2))
        if h.max():
            nota = nota + np.sqrt(h / h.max())
    return float(alturas[int(np.argmax(nota))])


def desenhar(ident, receita, a):
    receita = dict(receita, id=ident)
    tc, matriz = carregar_tc(Path(a.tc) / receita["caso"] / "ct.nii.gz")
    est = reunir(receita, a)
    conferir_lados(ident, est)
    foco = [e for e in est if e.foco]
    pts = [e.pontos() for e in foco]
    baixo = np.min([p.min(0) for p in pts], 0)
    alto = np.max([p.max(0) for p in pts], 0)
    meio, tam = (baixo + alto) / 2, alto - baixo
    centro = np.array([receita["corte"][k] if receita.get("corte", {}).get(k) is not None
                       else escolher(foco, e, meio[e], tam[e] * (0.5 if k == "x" else 0.35)) for e, k in enumerate("xyz")])
    folga = receita.get("folga", 1.22)
    campos = {"axial": max(tam[0], tam[1]) * folga, "coronal": max(tam[0], tam[2]) * folga, "sagital": max(tam[1], tam[2]) * folga}
    campos.update(receita.get("campo", {}))
    quadros, vistos = [], set()
    contexto = (ossos(receita, a) if receita.get("vidro", 0.55) else []) + [e for e in est if e.contexto]
    campo3d = receita.get("campo3d", max(tam) * 1.12)
    quadros.append(quadro_3d([e for e in est if e.no3d and not e.contexto], contexto, campo3d, receita))
    vistos |= {e.nome for e in est if e.no3d and not e.contexto}
    olhar = np.array([receita.get("olhar", {}).get(k, meio[e]) for e, k in enumerate("xyz")])
    for plano, eixo in (("axial", 2), ("coronal", 1), ("sagital", 0)):
        c = olhar.copy()
        c[eixo] = centro[eixo]
        q, nomes = quadro_do_corte(tc, matriz, plano, c, campos[plano], est, receita)
        quadros.append(q)
        vistos |= set(nomes)
    return juntar(quadros), legenda(est, vistos, receita), centro, campos


def juntar(quadros):
    largura = 4 * QUADRO + 3 * VAO
    img = Image.new("RGBA", (largura, QUADRO), (int(FUNDO[0]), int(FUNDO[1]), int(FUNDO[2]), 0))
    n = QUADRO * 4
    canto = np.zeros((n, n), np.uint8)
    r = CANTO * 4
    cv2.rectangle(canto, (r, 0), (n - r - 1, n - 1), 255, -1)
    cv2.rectangle(canto, (0, r), (n - 1, n - r - 1), 255, -1)
    for x in (r, n - r - 1):
        for y in (r, n - r - 1):
            cv2.circle(canto, (x, y), r, 255, -1)
    mascara = Image.fromarray(cv2.resize(canto, (QUADRO, QUADRO), interpolation=cv2.INTER_AREA))
    for i, q in enumerate(quadros):
        img.paste(Image.fromarray(q), (i * (QUADRO + VAO), 0), mascara)
    return img


def legenda(est, vistos, receita):
    """[[nome, cor da direita, cor da esquerda]] na ordem da receita; par sem lado repetido vira uma linha."""
    if receita.get("legenda") is False:
        return []
    linhas = {}
    for e in est:
        if e.contexto or e.nome not in vistos:
            continue
        m = re.match(r"(.+)_([LR])$", e.nome)
        base, lado = (m.group(1), m.group(2)) if m else (e.nome, "")
        cor = "#%02x%02x%02x" % e.cor
        atual = linhas.setdefault(base, {})
        atual.setdefault(lado, cor)
    saida = []
    for base, c in linhas.items():
        if "" in c:
            saida.append([base, c[""]])
        elif len(c) == 2 and c["L"] != c["R"]:
            saida.append([base, c["R"], c["L"]])
        else:
            saida.append([base if len(c) == 2 else base + "_" + next(iter(c)), next(iter(c.values()))])
    return saida


def em_webp(img):
    for q in range(84, 40, -4):
        b = io.BytesIO()
        img.save(b, "WEBP", quality=q, method=6, alpha_quality=100)
        if b.tell() <= LIMITE:
            return b.getvalue(), q
    raise SystemExit("A tira passou de %d bytes." % LIMITE)


def gravar(ident, dados, cores):
    """A figura e o crédito dela. No catálogo, as tiras vêm antes das outras figuras, na ordem de TIRAS."""
    arquivo = AJUDA / "fontes.json"
    atual = json.loads(arquivo.read_text(encoding="utf-8"))
    (AJUDA / (ident + ".webp")).write_bytes(dados)
    t = TIRAS[ident]
    atual[ident] = dict({"tasks": t["tasks"]}, **CREDITO, titulo="TotalSegmentator CT dataset v2.0.1, " + t["caso"],
                        transformacao=TRANSFORMACAO + (SEM_RUIDO if t["caso"] in RUIDO else "") + (SEM_ROSTO if t.get("cabeca") else ""),
                        cores=cores, sha256=hashlib.sha256(dados).hexdigest())
    novas = {k: atual[k] for k in TIRAS if k in atual}
    novas.update({k: v for k, v in atual.items() if k not in TIRAS})
    cor = r'\s+("#[0-9a-f]{6}")'
    saida = re.sub(r'\[\s+("[^"]+"),' + cor + "(?:," + cor + r")?\s+\]", lambda m: "[%s]" % ", ".join(filter(None, m.groups())),
                   json.dumps(novas, ensure_ascii=False, indent=2)) + "\n"
    arquivo.write_bytes(saida.replace("\n", "\r\n").encode("utf-8"))


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--tc", required=True)
    p.add_argument("--contornos", required=True)
    p.add_argument("--alvos", required=True)
    p.add_argument("--saida", required=True)
    p.add_argument("--so", default="")
    p.add_argument("--gravar", action="store_true")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    querem = sorted([t for t in a.so.split(",") if t] or TIRAS, key=lambda t: TIRAS[t]["caso"])
    Path(a.saida).mkdir(parents=True, exist_ok=True)
    for ident in querem:
        img, cores, centro, campos = desenhar(ident, TIRAS[ident], a)
        dados, q = em_webp(img)
        (Path(a.saida) / (ident + ".webp")).write_bytes(dados)
        if a.gravar:
            gravar(ident, dados, cores)
        print("%-24s %5.1f kB  q%d  corte %s  campo %s  %d na legenda" % (
            ident, len(dados) / 1000, q, " ".join("%.0f" % v for v in centro),
            " ".join("%.0f" % v for v in campos.values()), len(cores)), flush=True)


if __name__ == "__main__":
    main()
