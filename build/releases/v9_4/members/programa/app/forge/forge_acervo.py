"""Indexa os acervos de imagem registrados em <dados>/acervo/acervos.json e grava <dados>/acervo/indice.json.

Cada imagem recebe chaves de filtro: modalidade, topografias (pela presença de estruturas marcadoras quando o
acervo traz segmentação; senão pelo tipo de estudo), contraste estimado pela HU mediana da aorta, espaçamento,
idade, sexo, equipamento, patologia e licença. O contraste é estimativa automática, não laudo.

Uso: python forge_acervo.py --dados <raiz FORGE_RT_DADOS> [--processos N] [--limite N]
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import csv
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import nibabel as nib
import numpy as np

MARCADORAS = {
    "cranio": ["brain"],
    "pescoco": ["thyroid_gland", "trachea"],
    "torax": ["heart", "lung_upper_lobe_left", "lung_upper_lobe_right"],
    "abdome": ["liver", "kidney_left", "kidney_right"],
    "pelve": ["urinary_bladder", "hip_left", "hip_right"],
    "membros_inferiores": ["femur_left", "femur_right"],
}

# GUARDA: um limiar fixo em voxels marca como tórax toda TC de abdome que pega a base do pulmão.
ML_MINIMO = {"brain": 300, "thyroid_gland": 4, "trachea": 8, "heart": 150, "lung_upper_lobe_left": 250, "lung_upper_lobe_right": 250,
             "liver": 400, "kidney_left": 40, "kidney_right": 40, "urinary_bladder": 20, "hip_left": 100, "hip_right": 100,
             "femur_left": 100, "femur_right": 100, "aorta": 5}
PALAVRAS_ESTUDO = {
    "cranio": ("head", "brain"), "pescoco": ("neck",), "torax": ("thorax", "thx", "chest", "heart", "aort", "artrium", "lung"),
    "abdome": ("abdomen", "abd"), "pelve": ("pelvis",), "membros_inferiores": ("leg",),
    "corpo_inteiro": ("whole body", "polytrauma"), "coluna": ("spine",),
}


def contraste_pela_aorta(hu):
    if hu is None:
        return "indeterminado"
    if hu >= 110:
        return "com"
    if hu < 70:
        return "sem"
    return "indeterminado"


def fase_pela_aorta(hu):
    if hu is None or hu < 110:
        return None
    return "arterial" if hu >= 250 else "portal_ou_tardia"


def topografias_pelo_estudo(estudo):
    e = (estudo or "").lower()
    return sorted({t for t, palavras in PALAVRAS_ESTUDO.items() if any(p in e for p in palavras)})


def indexar_ts(args):
    """Uma TC do acervo no formato TotalSegmentator: <raiz>/<id>/ct.nii.gz e segmentations/<estrutura>.nii.gz."""
    raiz, cid, meta = args
    pasta = Path(raiz) / cid
    ct = nib.load(str(pasta / "ct.nii.gz"))
    esp = [round(float(z), 3) for z in ct.header.get_zooms()[:3]]
    ml_voxel = float(np.prod(ct.header.get_zooms()[:3])) / 1000
    volumes = {}
    for estrutura in sorted(ML_MINIMO):
        f = pasta / "segmentations" / f"{estrutura}.nii.gz"
        if f.is_file():
            volumes[estrutura] = round(int(np.count_nonzero(np.asarray(nib.load(str(f)).dataobj))) * ml_voxel, 1)
    presente = {e for e, ml in volumes.items() if ml >= ML_MINIMO[e]}
    hu = None
    if "aorta" in presente:
        ao = np.asarray(nib.load(str(pasta / "segmentations" / "aorta.nii.gz")).dataobj) > 0
        hu = float(np.median(np.asarray(ct.dataobj)[ao]))
    topos = sorted(t for t, lista in MARCADORAS.items() if any(e in presente for e in lista))
    return dict(id=cid, modalidade="TC", topografias=topos or topografias_pelo_estudo(meta.get("study_type")),
                topografias_por="estruturas" if topos else "tipo_de_estudo",
                contraste=contraste_pela_aorta(hu), fase=fase_pela_aorta(hu), hu_aorta=round(hu) if hu is not None else None,
                espacamento_mm=esp, forma=[int(s) for s in ct.shape[:3]], extensao_z_mm=round(esp[2] * ct.shape[2]),
                estudo=(meta.get("study_type") or "").strip(), idade=_num(meta.get("age")), sexo=(meta.get("gender") or "").strip() or None,
                fabricante=(meta.get("manufacturer") or "").strip() or None, equipamento=(meta.get("scanner_model") or "").strip() or None,
                kvp=_num(meta.get("kvp")), patologia=(meta.get("pathology") or "").strip() or None,
                local_patologia=(meta.get("pathology_location") or "").strip() or None, divisao=(meta.get("split") or "").strip() or None,
                segmentacao_de_referencia=True, estruturas_marcadoras=sorted(presente), volumes_ml=volumes)


def indexar_lista(args):
    """Acervo descrito por origem.json com lista de casos: <raiz>/<arquivo>."""
    raiz, caso = args
    ct = nib.load(str(Path(raiz) / caso["arquivo"]))
    esp = [round(float(z), 3) for z in ct.header.get_zooms()[:3]]
    return dict(id=caso["caso"], modalidade="TC", topografias=["torax"], topografias_por="acervo",
                contraste="indeterminado", fase=None, hu_aorta=None, espacamento_mm=esp,
                forma=[int(s) for s in ct.shape[:3]], extensao_z_mm=round(esp[2] * ct.shape[2]),
                estudo="ct chest", segmentacao_de_referencia=False, estruturas_marcadoras=[])


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dados", type=Path, required=True)
    ap.add_argument("--processos", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--limite", type=int, default=0, help="só as N primeiras de cada acervo (teste)")
    a = ap.parse_args()
    registro = json.loads((a.dados / "acervo" / "acervos.json").read_text(encoding="utf-8"))
    imagens, falhas = [], []
    t0 = time.time()
    for ac in registro["acervos"]:
        raiz = Path(ac["raiz"])
        if ac["formato"] == "totalsegmentator":
            with open(raiz / "meta.csv", encoding="utf-8-sig", newline="") as f:
                metas = {r["image_id"]: r for r in csv.DictReader(f, delimiter=";")}
            tarefas = [(str(raiz), cid, metas[cid]) for cid in sorted(metas) if (raiz / cid / "ct.nii.gz").is_file()]
            func = indexar_ts
        elif ac["formato"] == "lista":
            casos = json.loads((raiz / "origem.json").read_text(encoding="utf-8"))["casos"]
            tarefas = [(str(raiz), c) for c in casos]
            func = indexar_lista
        else:
            print(f"formato desconhecido em {ac['id']}: {ac['formato']}")
            continue
        if a.limite:
            tarefas = tarefas[:a.limite]
        print(f"{ac['id']}: {len(tarefas)} imagens", flush=True)
        with ProcessPoolExecutor(a.processos) as ex:
            futuros = {ex.submit(func, t): t[1] if isinstance(t[1], str) else t[1]["caso"] for t in tarefas}
            for i, fu in enumerate(as_completed(futuros), 1):
                try:
                    item = fu.result()
                    item.update(acervo=ac["id"], licenca=ac["licenca"])
                    imagens.append(item)
                except Exception as e:  # noqa: BLE001 - registra e segue
                    falhas.append(dict(acervo=ac["id"], id=futuros[fu], erro=str(e)[:300]))
                if i % 100 == 0:
                    print(f"  {i}/{len(tarefas)}  {time.time() - t0:.0f} s", flush=True)
    imagens.sort(key=lambda x: (x["acervo"], x["id"]))
    chaves = dict(
        modalidade=sorted({i["modalidade"] for i in imagens}),
        topografias=sorted({t for i in imagens for t in i["topografias"]}),
        contraste=["com", "sem", "indeterminado"], acervo=[ac["id"] for ac in registro["acervos"]],
        licenca=sorted({i["licenca"] for i in imagens}))
    saida = dict(gerado_em=datetime.now().isoformat(timespec="seconds"), total=len(imagens), falhas=falhas, chaves=chaves,
                 nota="Contraste estimado pela HU mediana da aorta (com >= 110, sem < 70). Estimativa automática.",
                 imagens=imagens)
    destino = a.dados / "acervo" / "indice.json"
    tmp = destino.with_suffix(".tmp")
    tmp.write_text(json.dumps(saida, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, destino)
    print(f"{len(imagens)} imagens, {len(falhas)} falhas, {time.time() - t0:.0f} s -> {destino}")


if __name__ == "__main__":
    main()
