"""Indexa os acervos de imagem registrados em <dados>/acervo/acervos.json e grava <dados>/acervo/indice.json.

Cada imagem recebe chaves de filtro: modalidade, topografias (pela presença de estruturas marcadoras quando o
acervo traz segmentação; senão pelo tipo de estudo), contraste estimado pela HU mediana da aorta, espaçamento,
idade, sexo, equipamento, patologia e licença. O contraste é estimativa automática, não laudo.

Formatos: totalsegmentator (ct.nii.gz, segmentations/ e meta.csv), pastas (uma pasta por caso com a imagem e uma
máscara por estrutura, como sai do download do TCIA e da importação), nnunet (imagesTr/labelsTr e dataset.json, como o
Decathlon e o AMOS) e lista (origem.json). Com --acervo, reindexa só esses acervos e mantém o resto do índice.

Uso: python forge_acervo.py --dados <raiz FORGE_RT_DADOS> [--acervo id ...] [--processos N] [--limite N]
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import csv
import json
import os
import re
import time
import unicodedata
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from forge_integridade import atlas_ok, grupo_imagem, pasta_local, trava, validar_id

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
    return dict(id=cid, grupo=grupo_imagem(ct), modalidade="TC", topografias=topos or topografias_pelo_estudo(meta.get("study_type")),
                topografias_por="estruturas" if topos else "tipo_de_estudo",
                contraste=contraste_pela_aorta(hu), fase=fase_pela_aorta(hu), hu_aorta=round(hu) if hu is not None else None,
                espacamento_mm=esp, forma=[int(s) for s in ct.shape[:3]], extensao_z_mm=round(esp[2] * ct.shape[2]),
                estudo=(meta.get("study_type") or "").strip(), idade=_num(meta.get("age")), sexo=(meta.get("gender") or "").strip() or None,
                fabricante=(meta.get("manufacturer") or "").strip() or None, equipamento=(meta.get("scanner_model") or "").strip() or None,
                kvp=_num(meta.get("kvp")), patologia=(meta.get("pathology") or "").strip() or None,
                local_patologia=(meta.get("pathology_location") or "").strip() or None, divisao=(meta.get("split") or "").strip() or None,
                segmentacao_de_referencia=True, estruturas_marcadoras=sorted(presente), volumes_ml=volumes)



PALAVRAS_ESTRUTURA = {
    "cranio": ("brain", "encefalo", "cochlea", "coclea", "hippocamp", "hipocamp", "glioma", "skull", "cranio", "schwannoma"),
    "pescoco": ("thyroid", "tireoide", "parotid", "parotida", "larynx", "laringe", "mandible", "mandibula"),
    "torax": ("heart", "coracao", "lung", "pulmao", "esophag", "esofago", "atrium", "atrio", "ventricle", "ventriculo", "mediastin",
              "carina", "thymus", "timo", "breast", "mama", "coronar", "lad"),
    "abdome": ("liver", "figado", "kidney", "rim", "spleen", "baco", "pancrea", "stomach", "estomago", "duoden", "adrenal",
               "gall", "vesicula", "hepatic", "portal", "bowel", "intestin", "colon"),
    "pelve": ("bladder", "bexiga", "prostat", "rectum", "reto", "uter", "cervix", "femur_head", "femoral head", "femoral_head", "gonad"),
    "coluna": ("vertebra", "sacrum"),
}
NOMES_AORTA = ("aorta", "a_aorta", "abdominal_aorta", "abdominal aorta")


def _sem_acento(t):
    return unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().lower()


def topografias_pelas_estruturas(nomes):
    achadas = set()
    for n in nomes:
        n = _sem_acento(n)
        for topo, palavras in PALAVRAS_ESTRUTURA.items():
            if any(p in n for p in palavras):
                achadas.add(topo)
    return sorted(achadas)


def modalidade_pela_imagem(arr, padrao=None):
    """TC tem ar perto de -1000 HU; RM não tem valor negativo relevante."""
    if padrao in ("TC", "RM"):
        return padrao
    try:
        return "TC" if float(np.percentile(arr[::4, ::4, ::4], 1)) < -500 else "RM"
    except (ValueError, IndexError):
        return "TC"


def _base(img, cid):
    esp = [round(float(z), 3) for z in img.header.get_zooms()[:3]]
    return dict(id=cid, espacamento_mm=esp, forma=[int(s) for s in img.shape[:3]], extensao_z_mm=round(esp[2] * img.shape[2]))


def indexar_pastas(args):
    """Uma pasta por caso: a imagem (padrão do acervo em 'tc') e uma máscara binária por estrutura (pasta 'estruturas')."""
    raiz, cid, ac = args
    raiz = Path(raiz)
    img = nib.load(str(raiz / ac["tc"].format(id=cid)))
    arr = np.asarray(img.dataobj)
    mod_padrao = ac.get("modalidade") if isinstance(ac.get("modalidade"), str) else (
        ac["modalidade"][0] if len(ac.get("modalidade") or []) == 1 else None)
    mod = modalidade_pela_imagem(arr, mod_padrao)
    ml_voxel = float(np.prod(img.header.get_zooms()[:3])) / 1000
    pasta_est = raiz / ac.get("estruturas", "{id}/estruturas").format(id=cid)
    volumes, hu = {}, None
    for f in sorted(pasta_est.glob("*.nii.gz")):
        nome = f.name[:-7]
        mi = nib.load(str(f))
        if mi.shape != img.shape or not np.allclose(mi.affine, img.affine, rtol=0, atol=1e-4):
            raise ValueError("Máscara fora da grade da imagem.")
        m = np.asarray(mi.dataobj) > 0
        if not m.any():
            continue
        volumes[nome] = round(int(m.sum()) * ml_voxel, 1)
        if mod == "TC" and hu is None and _sem_acento(nome) in NOMES_AORTA and m.shape == arr.shape:
            hu = float(np.median(arr[m]))
    topos = topografias_pelas_estruturas(volumes) or list(ac.get("regiao") or [])
    item = _base(img, cid)
    item["grupo"] = grupo_imagem(img)
    item.update(modalidade=mod, topografias=topos, topografias_por="estruturas" if volumes else "acervo",
                contraste=contraste_pela_aorta(hu) if mod == "TC" else "indeterminado", fase=fase_pela_aorta(hu) if mod == "TC" else None,
                hu_aorta=round(hu) if hu is not None else None, estudo="", segmentacao_de_referencia=bool(volumes),
                estruturas=sorted(volumes), estruturas_marcadoras=sorted(volumes), volumes_ml=volumes)
    return item


def _rotulos_nnunet(ds):
    """dataset.json do nnU-Net v2 ({"nome": valor}) ou do Decathlon ({"valor": "nome"}) para {valor: nome}."""
    rot = ds.get("labels", {})
    saida = {}
    for k, v in rot.items():
        if str(k).isdigit():
            saida[int(k)] = str(v)
        elif isinstance(v, int) or str(v).isdigit():
            saida[int(v)] = str(k)
    saida.pop(0, None)
    return saida


def casos_nnunet(raiz, canais=None):
    """(id, imagem, rótulo ou None) das pastas imagesTr/Va/Ts, com o canal 0000 do nnU-Net v2 ou sem sufixo (Decathlon)."""
    casos = []
    for sub in ("Tr", "Va", "Ts"):
        pasta = raiz / f"images{sub}"
        if not pasta.is_dir():
            continue
        for f in sorted(pasta.glob("*.nii.gz")):
            if f.name.startswith("._"):
                continue
            nome = f.name[:-7]
            if canais is None:
                ds = raiz / "dataset.json"
                canais = ds.is_file() and "channel_names" in json.loads(ds.read_text(encoding="utf-8-sig"))
            tem_rotulo_proprio = (raiz / f"labels{sub}" / f"{nome}.nii.gz").is_file()
            if nome.endswith("_0000") and not tem_rotulo_proprio:
                nome = nome[:-5]
            elif not tem_rotulo_proprio and re.search(r"_\d{4}$", nome) and (
                    (pasta / (nome[:-5] + "_0000.nii.gz")).is_file()
                    or (canais and (raiz / f"labels{sub}" / (nome[:-5] + ".nii.gz")).is_file())):
                continue
            rot = raiz / f"labels{sub}" / f"{nome}.nii.gz"
            casos.append((nome, f, rot if rot.is_file() else None, sub))
    return casos


def indexar_nnunet(args):
    _raiz, cid, img_path, rot_path, divisao, rotulos, ac = args
    img = nib.load(str(img_path))
    if len(img.shape) > 3:
        raise ValueError("imagem com mais de um canal")
    arr = np.asarray(img.dataobj)
    mod = modalidade_pela_imagem(arr)
    volumes = {}
    if rot_path is not None:
        mi = nib.load(str(rot_path))
        if mi.shape != img.shape or not np.allclose(mi.affine, img.affine, rtol=0, atol=1e-4):
            raise ValueError("Rótulos fora da grade da imagem.")
        lab = np.asarray(mi.dataobj)
        ml_voxel = float(np.prod(img.header.get_zooms()[:3])) / 1000
        valores, contagens = np.unique(lab, return_counts=True)
        for v, n in zip(valores, contagens):
            if int(v) in rotulos:
                volumes[rotulos[int(v)]] = round(int(n) * ml_voxel, 1)
    item = _base(img, cid)
    item["grupo"] = grupo_imagem(img)
    item.update(modalidade=mod, topografias=topografias_pelas_estruturas(volumes) or list(ac.get("regiao") or []),
                topografias_por="estruturas" if volumes else "acervo", contraste="indeterminado", fase=None, hu_aorta=None,
                estudo="", divisao={"Tr": "treino", "Va": "validação", "Ts": "teste"}[divisao],
                segmentacao_de_referencia=bool(volumes), estruturas=sorted(volumes), estruturas_marcadoras=sorted(volumes),
                volumes_ml=volumes, arquivo_imagem=str(img_path.relative_to(Path(_raiz))).replace("\\", "/"),
                arquivo_rotulos=str(rot_path.relative_to(Path(_raiz))).replace("\\", "/") if rot_path else None)
    return item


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


def tarefas_do_acervo(ac, limite=0):
    """(função, lista de argumentos) para indexar um acervo registrado."""
    raiz = pasta_local(ac["raiz"])
    if ac["formato"] == "totalsegmentator":
        with open(raiz / "meta.csv", encoding="utf-8-sig", newline="") as f:
            metas = {r["image_id"]: r for r in csv.DictReader(f, delimiter=";")}
        tarefas = [(str(raiz), cid, metas[cid]) for cid in sorted(metas) if (raiz / cid / "ct.nii.gz").is_file()]
        func = indexar_ts
    elif ac["formato"] == "lista":
        casos = json.loads((raiz / "origem.json").read_text(encoding="utf-8"))["casos"]
        tarefas = [(str(raiz), c) for c in casos]
        func = indexar_lista
    elif ac["formato"] == "pastas":
        padrao = ac["tc"].replace("{id}", "*")
        ids = sorted({p.relative_to(raiz).parts[0] for p in raiz.glob(padrao)})
        tarefas = [(str(raiz), cid, ac) for cid in ids if not cid.startswith("_") and atlas_ok(ac["id"], validar_id(cid))]
        func = indexar_pastas
    elif ac["formato"] == "nnunet":
        ds = json.loads((raiz / "dataset.json").read_text(encoding="utf-8-sig"))
        rotulos = _rotulos_nnunet(ds)
        tarefas = [(str(raiz), cid, img, rot, sub, rotulos, ac) for cid, img, rot, sub in casos_nnunet(raiz, "channel_names" in ds)]
        func = indexar_nnunet
    else:
        raise ValueError(f"formato desconhecido: {ac['formato']}")
    return func, tarefas[:limite] if limite else tarefas


def _tamanho(pasta):
    total = 0
    for r, _d, arqs in os.walk(pasta):
        for a in arqs:
            try:
                total += os.path.getsize(os.path.join(r, a))
            except OSError:
                pass
    return total


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dados", type=Path, required=True)
    ap.add_argument("--acervo", nargs="*", help="só estes acervos; o resto do índice fica como está")
    ap.add_argument("--processos", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--limite", type=int, default=0, help="só as N primeiras de cada acervo (teste)")
    a = ap.parse_args()
    a.dados = pasta_local(a.dados)
    with trava(a.dados / "acervo", "registro", espera=3600):
        indexar(a)


def indexar(a):
    registro = json.loads((a.dados / "acervo" / "acervos.json").read_text(encoding="utf-8"))
    destino = a.dados / "acervo" / "indice.json"
    anterior = json.loads(destino.read_text(encoding="utf-8")) if a.acervo and destino.is_file() else {}
    alvo = set(a.acervo or [ac["id"] for ac in registro["acervos"]])
    imagens = [i for i in anterior.get("imagens", []) if i["acervo"] not in alvo]
    falhas = [f for f in anterior.get("falhas", []) if f.get("acervo") not in alvo]
    meta_acervos = {k: v for k, v in (anterior.get("acervos") or {}).items() if k not in alvo}
    t0 = time.time()
    for ac in registro["acervos"]:
        if ac["id"] not in alvo:
            continue
        try:
            func, tarefas = tarefas_do_acervo(ac, a.limite)
        except (OSError, ValueError, KeyError) as e:
            print(f"{ac['id']}: {e}")
            falhas.append(dict(acervo=ac["id"], id="", erro=str(e)[:300]))
            continue
        print(f"{ac['id']}: {len(tarefas)} imagens", flush=True)
        n0 = len(imagens)
        with ProcessPoolExecutor(max(1, min(a.processos, len(tarefas)))) as ex:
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
        novos = imagens[n0:]
        nomes = sorted({e for i in novos for e in i.get("estruturas") or []})
        if ac["formato"] == "totalsegmentator":
            amostra = Path(ac["raiz"]) / (novos[0]["id"] if novos else "") / "segmentations"
            nomes = sorted(f.name[:-7] for f in amostra.glob("*.nii.gz")) if novos else []
        meta_acervos[ac["id"]] = dict(casos=len(novos), com_estruturas=sum(1 for i in novos if i.get("segmentacao_de_referencia")),
                                      estruturas=nomes, tamanho_bytes=ac.get("tamanho_bytes") or _tamanho(ac["raiz"]),
                                      modalidades=sorted({i["modalidade"] for i in novos}))
        if ac["formato"] == "nnunet":
            ds = json.loads((Path(ac["raiz"]) / "dataset.json").read_text(encoding="utf-8-sig"))
            meta_acervos[ac["id"]]["rotulos"] = {n: v for v, n in _rotulos_nnunet(ds).items()}
    imagens = [i for i in imagens if atlas_ok(i["acervo"], i["id"])]
    if len({(i["acervo"], i["id"]) for i in imagens}) != len(imagens):
        raise ValueError("Casos repetidos dentro de um acervo. Confira as divisões e os canais.")
    for item in imagens:
        if not item.get("grupo"):
            continue
        if item["acervo"] == "atlas_cardiaco_aberto" and not item.get("divisao"):
            item["divisao"] = "reservado"
    imagens.sort(key=lambda x: (x["acervo"], x["id"]))
    chaves = dict(
        modalidade=sorted({i["modalidade"] for i in imagens}),
        topografias=sorted({t for i in imagens for t in i["topografias"]}),
        contraste=["com", "sem", "indeterminado"], acervo=[ac["id"] for ac in registro["acervos"]],
        licenca=sorted({i["licenca"] for i in imagens}))
    saida = dict(gerado_em=datetime.now().isoformat(timespec="seconds"), total=len(imagens), falhas=falhas, chaves=chaves,
                 nota="Contraste estimado pela HU mediana da aorta (com >= 110, sem < 70). Estimativa automática.",
                 acervos=meta_acervos, imagens=imagens)
    tmp = destino.with_suffix(".tmp")
    tmp.write_text(json.dumps(saida, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, destino)
    print(f"{len(imagens)} imagens, {len(falhas)} falhas, {time.time() - t0:.0f} s -> {destino}")


if __name__ == "__main__":
    main()
