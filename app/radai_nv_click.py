"""Local, revision-bound VISTA suggestions for the contour editor."""
import atexit
import contextlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np

from radai_contour_edit import EditError, fail, nome_livre, suavizar_mascara, validar_suavizacao

LIMIT = 128
IDLE_SECONDS = 600
_workers = {}
_queues = {}
_guard = threading.RLock()
QUEUE_MAX = 32
GROUP_MAX = 6
# GUARDA: o composto sai de uma inferencia so, com as classes das partes. A caixa
# de 19 cm corta o que passa dela, por isso as costelas e as vertebras toracicas
# e lombares ficam de fora.
CLICK_COMPOUNDS = ("lung_right", "lung_left", "lungs", "bone_pelvic", "vertebrae_cervical")
# GUARDA: o NV-Segment-CT só roda estas classes com o ponto dentro do modelo
# (Vista3dEvaluator.check_prompts_format). O pedido delas vai sozinho para a fila,
# levando o clique, e fica fora do "identificar pelo clique", que pede todas as classes sem ponto.
NV_POINT_IDS = frozenset((16, 18, 129, 130, 131))


CLASS_16 = "prostate or uterus"
PROSTATE_POINT_ID = -101
UTERUS_NAMES = {"pt-BR": u"Útero", "en": u"Uterus", "es": u"Útero", "de": u"Gebärmutter", "fr": u"Utérus",
                "it": u"Utero", "pl": u"Macica", "ja": u"子宮", "zh-CN": u"子宫", "ar": u"الرحم",
                "ko": u"자궁", "bn": u"জরায়ু"}
PROSTATE_POINT_NAMES = {"pt-BR": u"Próstata (com ponto)", "en": u"Prostate (with point)",
                        "es": u"Próstata (con punto)", "de": u"Prostata (mit Punkt)",
                        "fr": u"Prostate (avec point)", "it": u"Prostata (con punto)",
                        "pl": u"Prostata (z punktem)", "ja": u"前立腺（点指定）", "zh-CN": u"前列腺（点）",
                        "ar": u"البروستاتا (بنقطة)", "ko": u"전립선(점)", "bn": u"প্রোস্টেট (বিন্দুসহ)"}

FINDINGS = {
    "bone lesion": ("bone_lesion", "Lesion_Bone_ai", (u"Lesão óssea", u"Bone lesion", u"Lesión ósea", u"Knochenläsion", u"Lésion osseuse", u"Lesione ossea", u"Zmiana kostna", u"骨病変", u"骨病变", u"آفة عظمية", u"뼈 병변", u"হাড়ের ক্ষত")),
    "colon cancer primaries": ("colon_cancer_primaries", "Tum_Colon_ai", (u"Tumor primário de cólon", u"Primary colon tumor", u"Tumor primario de colon", u"Primärtumor des Kolons", u"Tumeur primitive du côlon", u"Tumore primitivo del colon", u"Guz pierwotny jelita grubego", u"大腸原発腫瘍", u"结肠原发肿瘤", u"ورم القولون الأولي", u"대장 원발 종양", u"কোলনের প্রাথমিক টিউমার")),
    "hepatic tumor": ("hepatic_tumor", "Tum_Hepatic_ai", (u"Tumor hepático", u"Hepatic tumor", u"Tumor hepático", u"Lebertumor", u"Tumeur hépatique", u"Tumore epatico", u"Guz wątroby", u"肝腫瘍", u"肝脏肿瘤", u"ورم كبدي", u"간 종양", u"যকৃতের টিউমার")),
    "liver tumor": ("liver_tumor", "Tum_Liver_ai", (u"Tumor de fígado (com ponto)", u"Liver tumor (with point)", u"Tumor de hígado (con punto)", u"Lebertumor (mit Punkt)", u"Tumeur du foie (avec point)", u"Tumore del fegato (con punto)", u"Guz wątroby (z punktem)", u"肝腫瘍（点指定）", u"肝肿瘤（点）", u"ورم الكبد (بنقطة)", u"간 종양(점)", u"যকৃতের টিউমার (বিন্দুসহ)")),
    "kidney mass": ("kidney_mass", "Mass_Kidney_ai", (u"Massa renal (com ponto)", u"Kidney mass (with point)", u"Masa renal (con punto)", u"Nierenraumforderung (mit Punkt)", u"Masse rénale (avec point)", u"Massa renale (con punto)", u"Guz nerki (z punktem)", u"腎腫瘤（点指定）", u"肾脏肿块（点）", u"كتلة كلوية (بنقطة)", u"신장 종괴(점)", u"কিডনির পিণ্ড (বিন্দুসহ)")),
    "lung tumor": ("lung_tumor", "Tum_Lung_ai", (u"Tumor de pulmão", u"Lung tumor", u"Tumor de pulmón", u"Lungentumor", u"Tumeur pulmonaire", u"Tumore polmonare", u"Guz płuca", u"肺腫瘍", u"肺肿瘤", u"ورم رئوي", u"폐 종양", u"ফুসফুসের টিউমার")),
    "pancreatic tumor": ("pancreatic_tumor", "Tum_Pancreas_ai", (u"Tumor de pâncreas", u"Pancreatic tumor", u"Tumor de páncreas", u"Pankreastumor", u"Tumeur du pancréas", u"Tumore del pancreas", u"Guz trzustki", u"膵腫瘍", u"胰腺肿瘤", u"ورم البنكرياس", u"췌장 종양", u"অগ্ন্যাশয়ের টিউমার")),
    "left kidney cyst": ("kidney_cyst_left", None, None),
    "right kidney cyst": ("kidney_cyst_right", None, None),
}
LANGS = ("pt-BR", "en", "es", "de", "fr", "it", "pl", "ja", "zh-CN", "ar", "ko", "bn")


def _localized(names, lang):
    if isinstance(names, dict):
        return names.get(lang) or names["en"]
    table = dict(zip(LANGS, names))
    return table.get(lang) or table["en"]

CLICK_PROTOCOLS = (
    ("cabeca_pescoco", u"Cabeça e pescoço",
     ("brain", "spinal_cord", "thyroid_gland", "esophagus", "trachea",
      "common_carotid_artery_left", "common_carotid_artery_right", "vertebrae_cervical")),
    ("torax", u"Tórax",
     ("lung_right", "lung_left", "heart", "esophagus", "trachea", "spinal_cord", "aorta",
      "superior_vena_cava")),
    ("mama", u"Mama", ("heart", "lung_left", "lung_right", "spinal_cord", "sternum")),
    ("abdome", u"Abdome superior",
     ("liver", "stomach", "duodenum", "pancreas", "spleen", "kidney_left", "kidney_right",
      "gallbladder", "spinal_cord", "small_intestine", "colon")),
    ("pelve_masculina", u"Pelve masculina",
     ("prostate_point", "rectum", "urinary_bladder", "small_intestine", "colon", "femur_left",
      "femur_right", "bone_pelvic")),
    ("pelve_feminina", u"Pelve feminina",
     ("uterus", "rectum", "urinary_bladder", "small_intestine", "colon", "femur_left",
      "femur_right", "bone_pelvic")),
)


def station():
    import radai_consent
    import radai_models
    if not radai_consent.ferramenta_autorizada("nv_segment_ct"):
        return "NV_TERMS"
    model = radai_models.pasta_do_modelo("nv_segment_ct")
    if any(not (model / f).is_file() for f in ("docs/labels.json", "configs/inference.json", "models/model.pt")):
        return "NV_ABSENT"
    return ""


def catalog(session, lang):
    reason = "NV_CT" if session.geo["headers"][0].Modality != "CT" else station()
    if reason:
        return {"error_code":reason, "labels":[]}
    import radai_nv_engine as nv
    import radai_config
    import engine
    names = nv.classes()
    items = []
    cfg = radai_config.ler_nomes()
    own = radai_config.nomes_proprios() if cfg["modo"] == "proprios" else {}
    for name in sorted(nv.CLASSES_DE_ENTREGA & names.keys()):
        key = name.replace(" ", "_")
        for side in ("left", "right"):
            if key.startswith(side + "_"):
                key = key[len(side)+1:] + "_" + side
                break
        if key.startswith("rib_"):
            _,n,side=key.split("_")
            key="rib_"+side+"_"+n
        key = {"bladder":"urinary_bladder", "small_bowel":"small_intestine",
               "thyroid_gland":"thyroid_gland"}.get(key,key)
        items.append(_item(names[name], key, radai_config.nome_anatomico(key, lang) or name, cfg, own))
    if CLASS_16 in names:
        item = _item(names[CLASS_16], "uterus", _localized(UTERUS_NAMES, lang), cfg, own, roi="Uterus_ai")
        items.append(dict(item, point=True))
        item = _item(PROSTATE_POINT_ID, "prostate", _localized(PROSTATE_POINT_NAMES, lang), cfg, own)
        items.append(dict(item, key="prostate_point", parts=[names[CLASS_16]], point=True,
                          card=radai_config.nome_anatomico("prostate", lang) or "prostate"))
    if "rectum" in names:
        item = _item(names["rectum"], "rectum", radai_config.nome_anatomico("rectum", lang) or "rectum", cfg, own)
        items.append(dict(item, point=True))
    for name, (key, roi, shown) in sorted(FINDINGS.items()):
        if name in names:
            label = _localized(shown, lang) if shown else (radai_config.nome_anatomico(key, lang) or name)
            item = _item(names[name], key, label, cfg, own, roi=roi)
            items.append(dict(item, group="findings", finding=True, point=names[name] in NV_POINT_IDS))
    by_key = {i["key"]:i["id"] for i in items}
    for n, key in enumerate(CLICK_COMPOUNDS, start=1):
        parts = compound_parts(key)
        if parts and all(k in by_key for k in parts):
            item = _item(-n, key, radai_config.nome_anatomico(key, lang) or key, cfg, own)
            item["parts"] = [by_key[k] for k in parts]
            items.append(item)
    return {"labels":items}


def compound_parts(key):
    import engine
    if key == "lungs":
        return list(engine.COMPOSTOS["lung_right"]) + list(engine.COMPOSTOS["lung_left"])
    return list(engine.COMPOSTOS.get(key, ()))


def _item(ident, key, name, cfg, own, roi=None):
    """Nome TG-263 com _ai e cor da suite; na estacao com nomes proprios, os dela."""
    import engine
    import radai_config
    roi = roi or engine.nome_clinico(key)
    color = radai_config.cor_propria(roi, cfg=cfg) or engine._color(key)
    return {"id":ident, "key":key, "name":name, "roi":roi, "label":own.get(roi, roi),
            "color":[int(v) for v in color], "group":region(key)}


def templates(labels):
    """Protocolos de TC, de fabrica e proprios, como lista de cliques do catalogo."""
    import radai_config
    by_roi = {}
    for item in labels:
        by_roi.setdefault(str(item["roi"]).casefold(), item)
    sources = [("padrao", p) for p in radai_config.protocolos_padrao_como_proprios()]
    sources += [("proprio", p) for p in radai_config.protocolos_proprios("CT")]
    by_key = {item["key"]: item for item in labels}
    out = []
    for cod, name, keys in CLICK_PROTOCOLS:
        keep = [by_key[k]["id"] for k in keys if k in by_key]
        if keep:
            out.append({"id": u"click:%s" % cod, "name": name, "origin": "click", "labels": keep})
    for origin, p in sources:
        if p.get("modalidade") != "CT":
            continue
        chosen = []
        for name in p.get("estruturas") or ():
            item = by_roi.get(str(name).casefold())
            if item is not None and item not in chosen:
                chosen.append(item)
        # GUARDA: Lungs_ai e a uniao dos dois pulmoes; com os dois na lista, nao pede um clique a mais.
        keep = []
        for item in chosen:
            parts = set(item.get("parts") or ())
            smaller = set()
            for other in chosen:
                if other is not item and other.get("parts") and set(other["parts"]) < parts:
                    smaller.update(other["parts"])
            if parts and parts <= smaller:
                continue
            keep.append(item["id"])
        if keep:
            ident = u"%s:%s" % (origin, p.get("cod") or p.get("id") or p.get("nome"))
            out.append({"id":ident, "name":p.get("nome") or ident, "origin":origin, "labels":keep})
    return out


def region(key):
    if any(x in key for x in ("rib_", "vertebrae", "femur", "hip_", "humerus", "scapula", "clavicula", "sacrum", "sternum")):
        return "bones"
    if any(x in key for x in ("lung", "heart", "vena", "vein", "artery", "aorta", "trachea", "atrial")):
        return "chest"
    return "anatomy"


def voxel(session, sample):
    axes = {"axial":0,"coronal":1,"sagittal":2}
    try:
        axis = axes[sample["plane"]]
        k, x, y = int(sample["index"]), float(sample["x"]), float(sample["y"])
        label = sample["label"]
        if type(label) is not int or label not in (0,1) or not (0 <= x < 1 and 0 <= y < 1):
            raise ValueError
        shape = session.display.shape
        if not 0 <= k < shape[axis]:
            raise ValueError
        other = [i for i in range(3) if i != axis]
        pos = np.zeros(3)
        pos[axis] = k
        row = int(y * shape[other[0]])
        pos[other] = [(shape[other[0]]-1-row) if axis else row, int(x*shape[other[1]])]
        raw = np.rint(session.display.matrix @ pos + session.display.offset).astype(int)
        if np.any(raw < 0) or np.any(raw >= session.geo["volume"].shape):
            raise ValueError
        return raw, label
    except (TypeError, KeyError, ValueError, OverflowError):
        fail("NV_POINT", "Clique fora da imagem.")


def cached(session, point, lookup):
    import radai_viewseg
    uid=session.geo["uid"]
    path=radai_viewseg._caminho_do_mapa(session.folder,uid)
    if path is None: return None
    found={}
    with np.load(path,allow_pickle=False) as data:
        meta=json.loads(bytes(data["_meta"]).decode("ascii"))
        if meta.get("uid")!=uid: return None
        groups={}
        for row in meta.get("tabela",[]):
            item=lookup.get(str(row.get("rotulo") or row.get("nome","")).casefold())
            if item and not row.get("achado"):
                groups.setdefault(row["chave"],{})[row["indice"]]=item
        for key,labels in groups.items():
            if key not in data.files: continue
            volume=data[key]
            if volume.shape!=session.geo["volume"].shape: continue
            hit=labels.get(int(volume[tuple(point)]))
            if hit: found[hit["id"]]=hit
    return next(iter(found.values())) if len(found)==1 else None


def crop_geometry(session, anchor):
    shape = np.array(session.geo["volume"].shape)
    native_spacing=np.asarray(session.geo["spacing"],float)
    size = np.minimum(shape,np.floor((LIMIT-1)*1.5/native_spacing).astype(int)+1)
    start = np.clip(anchor-size//2, 0, shape-size)
    slices = tuple(slice(int(i),int(i+n)) for i,n in zip(start,size))
    xyz = session.display.original_to_world[:,::-1]
    affine = np.eye(4)
    affine[:3,:3] = xyz
    affine[:3,3] = session.geo["origin"] + xyz @ start[::-1]
    return start, slices, np.diag([-1,-1,1,1]) @ affine


def model_input(vol,native_spacing,affine,local):
    from scipy.ndimage import affine_transform
    step=1.5/np.asarray(native_spacing,float)
    shape=np.maximum(1,np.minimum(LIMIT,np.floor((np.array(vol.shape)-1)/step+1.e-6).astype(int)+1))
    sampled=affine_transform(vol,np.diag(step),output_shape=tuple(shape),order=1,mode='nearest',prefilter=False)
    model_affine=affine.copy()
    model_affine[:3,:3]=affine[:3,:3]@np.diag(step[::-1])
    model_points=np.clip(np.rint(local/step).astype(int),0,shape-1)
    return sampled,model_affine,model_points,step


def restore_binary(binary,step,shape):
    from scipy.ndimage import affine_transform
    return affine_transform(binary.astype(np.float32),np.diag(1/step),output_shape=shape,order=1,mode='constant',cval=0,prefilter=False)>=.5


class Worker:
    def __init__(self):
        self.lock = threading.Lock()
        self.guard = threading.RLock()
        self.process = self.timer = None
        self.folder = Path(tempfile.mkdtemp(prefix="local-suite-editor-"))
        self.closed = False
        self.execution = None
        self.peak_bytes = 0

    def stop_process(self):
        with self.guard:
            proc, self.process = self.process, None
        if proc:
            with contextlib.suppress(OSError):
                proc.kill()
            proc.wait()
            with contextlib.suppress(OSError,ValueError): proc.stdin.close()
            with contextlib.suppress(OSError,ValueError): proc.stdout.close()

    def close(self):
        with self.guard:
            self.closed = True
            if self.timer: self.timer.cancel()
        self.stop_process()
        if self.lock.acquire(blocking=False):
            try: shutil.rmtree(self.folder,ignore_errors=True)
            finally: self.lock.release()

    def run(self, params, cpu=False):
        import radai_models
        with self.guard:
            if self.closed: fail("NV_CANCEL", "Operação cancelada.",409)
            if self.process is None:
                args = [sys.executable,"-B","-u",str(Path(__file__).with_name("radai_nv_click_worker.py")),
                        str(radai_models.pasta_do_modelo("nv_segment_ct")),str(self.folder)]
                self.process = subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL,text=True, encoding="utf8",
                     creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),
                     env=dict(os.environ,RADAI_NV_CPU="1" if cpu else "0",PYTHONIOENCODING="utf-8"))
            proc = self.process
        try:
            proc.stdin.write(json.dumps({"input":params})+"\n")
        except (OSError,ValueError):
            if self.closed: fail("NV_CANCEL","Operação cancelada.",409)
            self.stop_process()
            fail("NV_ERROR","Motor encerrado.",503)
        try: proc.stdin.flush()
        except (OSError,ValueError):
            self.stop_process()
            fail("NV_CANCEL" if self.closed else "NV_ERROR","Motor encerrado.",409)

        line = proc.stdout.readline()
        if not line:
            self.stop_process()
            fail("NV_CANCEL" if self.closed else "NV_ERROR","O motor local foi encerrado.",409)
        response = json.loads(line)
        if response.get("error") == "NV_OOM" and not cpu:
            self.stop_process()
            return self.run(params,cpu=True)
        if response.get("error"):
            fail("NV_ERROR","O modelo não concluiu a inferência.",422)
        return np.load(self.folder/"result.npy",allow_pickle=False).T, response["device"]


def release_request(key,execution):
    with _guard:
        w=_workers.get(key)
        if w is None or w.execution!=execution: return
    release(key,w)


def memory(key):
    with _guard: w=_workers.get(key)
    if w is None or w.process is None: return 0,0
    if os.name=="nt":
        import ctypes
        from radai_memory_history import _Process
        counters=_Process()
        counters.cb=ctypes.sizeof(counters)
        process=w.process
        if process is not None and ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(int(process._handle)),ctypes.byref(counters),counters.cb):
            used=int(counters.PrivateUsage)
            w.peak_bytes=max(w.peak_bytes,used,int(counters.PeakPagefileUsage))
            return used,w.peak_bytes
        return 0,0
    try:
        import psutil
        info=psutil.Process(w.process.pid).memory_info()
        used=getattr(info,"private",info.rss)
        w.peak_bytes=max(w.peak_bytes,used,getattr(info,"peak_pagefile",0))
        return used,w.peak_bytes
    except ImportError:
        return 0,0
    except (psutil.Error,OSError,AttributeError):
        return 0,0


def release(key, expected=None):
    with _guard:
        w = _workers.get(key)
        if not w or (expected is not None and w is not expected): return
        _workers.pop(key,None)
    w.close()


@atexit.register
def _release_all():
    for key in list(_workers): release(key)


def infer(session, data, parar=None):
    stop = parar
    import nibabel as nib
    start_time = time.monotonic()
    with session.lock:
        session.check(data.get("csrf"),data.get("revision"))
        options = catalog(session,data.get("lang","en"))
        if options.get("error_code"): fail(options["error_code"],"Modelo indisponível.",409)
        items = {item["id"]:item for item in options["labels"]}
        samples = data.get("samples")
        if not isinstance(samples,list) or not 1 <= len(samples) <= 32: fail("NV_POINT","Pontos inválidos.")
        points, labels = zip(*(voxel(session,p) for p in samples))
        if labels[0] != 1: fail("NV_POINT","Comece pelo interior da estrutura.")
        wanted = data.get("label")
        if wanted is not None and (type(wanted) is not int or wanted not in items):
            fail("NV_POINT","Classe não autorizada.")
        if wanted is None:

            lookup = {i["roi"].casefold():i for i in items.values()}
            lookup.update((i["label"].casefold(),i) for i in items.values() if i.get("label"))
            cache_names={i["key"].casefold():i for i in items.values()}
            match=cached(session,points[0],cache_names)
            if match: return {"identified":match,"cached":True}
            matches = []
            for number, roi in session.rois.items():
                item = lookup.get(roi["name"].casefold())
                if item is None or not roi.get("editable"): continue
                previously_loaded = number in session.masks
                try:
                    if session.mask(number)[tuple(points[0])]: matches.append(item)
                finally:
                    if not previously_loaded and number not in session.dirty: session.masks.pop(number,None)
            if len(matches)==1:
                return {"identified":matches[0],"cached":True}
        start,slices,affine = crop_geometry(session,points[0])
        volume = session.geo["volume"][slices]
        local = np.array(points)-start
        if np.any(local<0) or np.any(local>=volume.shape): fail("NV_POINT","Refinamento fora da caixa.")
        revision = session.revision
        epoch=getattr(session,"nv_epoch",0)
        session._memory(volume.nbytes*4 + LIMIT**3*12)
    with _guard:
        w = _workers.get(session.id)
        if w is None:
            w = _workers[session.id] = Worker()
    if not w.lock.acquire(blocking=False): fail("NV_BUSY","Inferência em curso.",409)
    try:
        with w.guard:
            if w.closed: fail("NV_CANCEL","Operação cancelada.",409)
            w.execution=data.get("_execution")
            if w.timer: w.timer.cancel()
        if stop and stop(): fail("NV_CANCEL","Operação cancelada.",409)
        model_volume,model_affine,model_local,step=model_input(volume,session.geo["spacing"],affine,local)
        model_shape=model_volume.shape
        nib.save(nib.Nifti1Image(np.asarray(model_volume.T,dtype=np.float32),model_affine),str(w.folder/"crop.nii.gz"))
        parts = items[wanted].get("parts") if wanted is not None else None
        # GUARDA: identificar pelo clique pede todas as classes sem ponto; as que exigem ponto e os achados ficam fora.
        params = {"label_prompt":[i for i in items if i > 0 and not items[i].get("point") and not items[i].get("finding")]
                  if wanted is None else (parts or [wanted])}
        if wanted is not None and (not parts or items[wanted].get("point")):
            params.update(points=model_local[:,::-1].tolist(),point_labels=labels)

        if stop and stop(): fail("NV_CANCEL","Operação cancelada.",409)
        result,device = w.run(params)
        elapsed=round(time.monotonic()-start_time,2)
        import logging
        _,peak=memory(session.id)
        logging.getLogger(__name__).info("NV-Segment-CT: %s, %.2f s, %d MiB",device,elapsed,peak//(1024**2))
        if stop and stop(): fail("NV_CANCEL","Operação cancelada.",409)
        if result.shape != model_shape: fail("NV_ERROR","Geometria de saída incompatível.")
        if wanted is None:
            code = int(result[tuple(model_local[0])])
            if code not in items: fail("NV_UNKNOWN","Nenhuma estrutura reconhecida neste ponto.",422)
            return {"identified":items[code],"cached":False,"device":device}
        bits=restore_binary(np.isin(result,parts or [wanted]),step,volume.shape)
        if not bits.any(): fail("NV_UNKNOWN","Nenhum contorno neste ponto.",422)
        with session.lock:
            session.check(data["csrf"],revision)
            if getattr(session,"closed",False) or epoch!=getattr(session,"nv_epoch",0): fail("NV_CANCEL","Prévia cancelada.",409)
            number = int(data.get("roi") or 0)
            if number and (number not in session.rois or not session.rois[number]["editable"]): fail("NV_POINT","ROI indisponível.")
            session._memory(session.geo["volume"].size)
            mask = session.mask(number).copy() if number else np.zeros(session.geo["volume"].shape,dtype=bool)
            mode=data.get("mode","add" if number else "new")
            if mode not in ("add","new","replace"): fail("NV_POINT","Modo inválido.")
            if mode=="add": mask[slices]|=bits
            else: mask[slices]=bits
            token = secrets.token_urlsafe(24)
            session.previews = {token:{"mask":mask,"roi":number,"revision":revision,"nv":items[wanted],"clicks":len(samples)}}
            return {"preview_id":token,"device":device,"seconds":round(time.monotonic()-start_time,2)}
    finally:
        with w.guard:
            w.execution=None
            if not w.closed:
                w.timer = threading.Timer(IDLE_SECONDS,release,args=(session.id,w))
                w.timer.daemon = True
                w.timer.start()
        w.lock.release()
        if w.closed: shutil.rmtree(w.folder,ignore_errors=True)


def overlay(session, token, plane, axis, index):
    from skimage.measure import find_contours
    p = session.previews.get(token)
    if not p or "nv" not in p or p["revision"] != session.revision:
        fail("STALE_PREVIEW","A prévia expirou.",409)
    arr=session.display.sample(p["mask"],axis,index)
    if axis: arr=arr[::-1]
    h,w=arr.shape
    polys=[np.column_stack(((c[:,1]-.5)/w,(c[:,0]-.5)/h)).tolist()
           for c in find_contours(np.pad(arr.astype(np.uint8),1),.5)]
    return dict(width=w,height=h,color=p["nv"].get("color",[255,197,67]),polygons=polys,revision=session.revision)


def restore(packed, shape):
    import zlib
    n=int(np.prod(shape))
    return np.unpackbits(np.frombuffer(zlib.decompress(packed),dtype=np.uint8),count=n).reshape(shape).view(bool)


def apply(session, token, smooth_mm=0):
    import zlib
    p=session.previews.get(token)
    queued=getattr(session,"nv_results",{}).get(token) if p is None else None
    if queued is not None:
        # GUARDA: o resultado da fila nao depende da revisao; entra sempre como estrutura nova.
        mask=np.zeros(session.geo["volume"].shape,dtype=bool)
        mask[queued["slices"]]=queued["bits"]
        p=dict(mask=mask,roi=0,nv=queued["nv"],clicks=queued["clicks"],revision=session.revision)
    if not p or "nv" not in p or session.revision!=p["revision"]:
        fail("STALE_PREVIEW","A prévia expirou.",409)
    mm=validar_suavizacao(smooth_mm, zero=True)
    mask=suavizar_mascara(p["mask"],mm,session.geo["spacing"]) if mm else p["mask"]
    if p["roi"]:
        marker=session.rois[p["roi"]].get("nv_clicks",0)
        previous=session.revision
        session._record(p["roi"],session.mask(p["roi"]),mask)
        if previous!=session.revision:
            session.rois[p["roi"]]["nv_clicks"]=p["clicks"]
            session.undo_stack[-1] += (marker,p["clicks"])
        return session.state()
    # GUARDA: a sugestao aceita entra como estrutura nova; nome repetido ganha " (n)" no fim.
    name=nome_livre(session.rois,p["nv"].get("label") or p["nv"]["roi"])
    number=max(session.rois,default=0)+1
    roi=dict(name=name,color=list(p["nv"].get("color") or [255,197,67]),editable=True,nv_clicks=p["clicks"])
    packed=zlib.compress(np.packbits(mask).tobytes(),1)
    session._push_history((number,None,None,roi.copy(),False,packed))
    session.rois[number]=roi
    session.masks[number]=mask
    session.dirty.add(number)
    session.bump(number)
    if queued is not None:
        session.nv_results.pop(token,None)
        _queue_applied(session,token,number)
    return session.state()


class Queue:
    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = []
        self.thread = None
        self.closed = False


def _token(session, csrf):
    if not isinstance(csrf,str) or not secrets.compare_digest(csrf,session.csrf):
        fail("INVALID_TOKEN","A sessão de edição expirou.",403)


def _queue_of(key, create=False):
    with _guard:
        q = _queues.get(key)
        if q is None and create:
            q = _queues[key] = Queue()
        return q


def _public(job):
    return {k:job.get(k) for k in ("job","label","state","error_code","preview_id","seconds","device","roi","group")}


def queue_state(session, data):
    """Fila de cliques: o estado de cada pedido, sem depender da revisao."""
    with session.lock:
        _token(session,data.get("csrf"))
    q = _queue_of(session.id)
    if q is None:
        return {"jobs":[]}
    with q.lock:
        return {"jobs":[_public(j) for j in q.jobs]}


def enqueue(session, data):
    with session.lock:
        _token(session,data.get("csrf"))
        options = catalog(session,data.get("lang","en"))
        if options.get("error_code"): fail(options["error_code"],"Modelo indisponível.",409)
        items = {item["id"]:item for item in options["labels"]}
        wanted = data.get("label")
        if type(wanted) is not int or wanted not in items: fail("NV_POINT","Classe não autorizada.")
        point, label = voxel(session,data.get("sample") or {})
        if label != 1: fail("NV_POINT","Comece pelo interior da estrutura.")
    q = _queue_of(session.id,create=True)
    with q.lock:
        if q.closed: fail("NV_CANCEL","Operação cancelada.",409)
        if sum(j["state"] in ("queued","running") for j in q.jobs) >= QUEUE_MAX:
            fail("NV_BUSY","Inferência em curso.",409)
        job = {"job":secrets.token_urlsafe(9),"label":wanted,"item":items[wanted],"point":point,
               "state":"queued","error_code":None,"preview_id":None,"seconds":None,"device":None,"roi":None,
               "group":None,"queued_at":time.monotonic()}
        q.jobs.append(job)
        if q.thread is None:
            q.thread = threading.Thread(target=_serve_queue,args=(session,q),daemon=True)
            q.thread.start()
        return {"job":job["job"],"jobs":[_public(j) for j in q.jobs]}


def queue_cancel(session, data):
    with session.lock:
        _token(session,data.get("csrf"))
        wanted = data.get("jobs")
        if wanted is not None and (not isinstance(wanted,list) or not all(isinstance(j,str) for j in wanted)):
            fail("INVALID_INPUT","Solicitação inválida.")
        q = _queue_of(session.id)
        if q is None:
            return {"jobs":[]}
        with q.lock:
            keep = []
            for job in q.jobs:
                if wanted is not None and job["job"] not in wanted:
                    keep.append(job)
                    continue
                if job["preview_id"]:
                    getattr(session,"nv_results",{}).pop(job["preview_id"],None)
                if job["state"] == "running":
                    job["state"] = "cancelled"
                    keep.append(job)
            q.jobs = keep
            return {"jobs":[_public(j) for j in q.jobs]}


def close_queue(key):
    with _guard:
        q = _queues.pop(key,None)
    if q is not None:
        with q.lock:
            q.closed = True
            q.jobs = []


def _queue_applied(session, token, number):
    q = _queue_of(session.id)
    if q is None:
        return
    with q.lock:
        q.jobs = [j for j in q.jobs if j["preview_id"] != token]


def crop_size(session):
    shape = np.array(session.geo["volume"].shape)
    native_spacing = np.asarray(session.geo["spacing"],float)
    return np.minimum(shape,np.floor((LIMIT-1)*1.5/native_spacing).astype(int)+1)


def group_jobs(session, pending):
    """Junta os cliques que cabem numa caixa so, com folga de 20% em cada lado."""
    # GUARDA: classe que exige ponto roda sozinha; em grupo, o modelo recebe só as classes.
    if pending[0]["item"].get("point"):
        return [pending[0]]
    reach = crop_size(session)*.6
    group = [pending[0]]
    lo = hi = np.asarray(pending[0]["point"])
    for job in pending[1:]:
        if len(group) >= GROUP_MAX:
            break
        if job["item"].get("point"):
            continue
        nlo, nhi = np.minimum(lo,job["point"]), np.maximum(hi,job["point"])
        if np.all(nhi-nlo <= reach):
            group.append(job)
            lo, hi = nlo, nhi
    return group


def _main_component(bits, point):
    from scipy.ndimage import label
    labels, n = label(bits)
    if n <= 1:
        return bits
    hit = labels[tuple(point)]
    if hit:
        return labels == hit
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    return labels == int(sizes.argmax())


def _serve_queue(session, q):
    import logging
    while True:
        with q.lock:
            pending = [j for j in q.jobs if j["state"] == "queued"]
            if q.closed or not pending or getattr(session,"closed",False):
                q.thread = None
                return
            group = group_jobs(session,pending)
            tag = secrets.token_urlsafe(6)
            for job in group:
                job["state"], job["group"] = "running", (tag if len(group) > 1 else None)
        try:
            results, slices, device, seconds = _run_group(session,q,group)
            with session.lock:
                epoch_ok = not getattr(session,"closed",False)
                stored = {}
                if epoch_ok:
                    if not hasattr(session,"nv_results"): session.nv_results = {}
                    for job in group:
                        bits = results.get(job["job"])
                        if bits is not None:
                            token = secrets.token_urlsafe(24)
                            session.nv_results[token] = {"bits":bits,"slices":slices,"nv":job["item"],"clicks":1}
                            stored[job["job"]] = token
            with q.lock:
                for job in group:
                    token = stored.get(job["job"])
                    if job["state"] != "running" or q.closed:
                        if token: getattr(session,"nv_results",{}).pop(token,None)
                        continue
                    if token:
                        job.update(state="ready",preview_id=token,seconds=seconds,device=device)
                    else:
                        job.update(state="failed",error_code="NV_UNKNOWN",seconds=seconds,device=device)
        except EditError as exc:
            with q.lock:
                for job in group:
                    if job["state"] == "running": job.update(state="failed",error_code=exc.code)
        except Exception:
            logging.getLogger(__name__).exception("NV-Segment-CT: fila de cliques")
            with q.lock:
                for job in group:
                    if job["state"] == "running": job.update(state="failed",error_code="NV_ERROR")
        with q.lock:
            q.jobs = [j for j in q.jobs if j["state"] != "cancelled"]


def _run_group(session, q, group):
    import nibabel as nib
    start_time = time.monotonic()
    with session.lock:
        if getattr(session,"closed",False): fail("NV_CANCEL","Operação cancelada.",409)
        points = np.array([j["point"] for j in group])
        center = np.rint((points.min(0)+points.max(0))/2).astype(int)
        start, slices, affine = crop_geometry(session,center)
        volume = session.geo["volume"][slices]
        local = points-start
        if np.any(local<0) or np.any(local>=volume.shape): fail("NV_POINT","Refinamento fora da caixa.")
        session._memory(volume.nbytes*4 + LIMIT**3*12)
    with _guard:
        w = _workers.get(session.id)
        if w is None:
            w = _workers[session.id] = Worker()
    # GUARDA: a fila espera o clique interativo em curso; o interativo recusa com NV_BUSY.
    while not w.lock.acquire(timeout=.5):
        if q.closed or getattr(session,"closed",False): fail("NV_CANCEL","Operação cancelada.",409)
    try:
        with w.guard:
            if w.closed: fail("NV_CANCEL","Operação cancelada.",409)
            if w.timer: w.timer.cancel()
        model_volume,model_affine,model_local,step = model_input(volume,session.geo["spacing"],affine,local)
        nib.save(nib.Nifti1Image(np.asarray(model_volume.T,dtype=np.float32),model_affine),str(w.folder/"crop.nii.gz"))
        first = group[0]["item"]
        single = len(group) == 1 and (not first.get("parts") or first.get("point"))
        if single:
            params = {"label_prompt":(first.get("parts") or [group[0]["label"]])[:1],
                      "points":model_local[:1,::-1].tolist(),"point_labels":[1]}
        else:

            wanted = sorted({c for j in group for c in (j["item"].get("parts") or [j["label"]])})
            params = {"label_prompt":wanted}
        result, device = w.run(params)
        if result.shape != model_volume.shape: fail("NV_ERROR","Geometria de saída incompatível.")
        out = {}
        for job, point in zip(group,local):
            parts = job["item"].get("parts")
            bits = restore_binary(np.isin(result,parts or [job["label"]]),step,volume.shape)
            if not single and not parts:
                bits = _main_component(bits,point)
            out[job["job"]] = bits if bits.any() else None
        import logging
        logging.getLogger(__name__).info("NV-Segment-CT fila: %d estrutura(s), %s, %.2f s",
                                         len(group),device,time.monotonic()-start_time)
        return out, slices, device, round(time.monotonic()-start_time,2)
    finally:
        with w.guard:
            if not w.closed:
                w.timer = threading.Timer(IDLE_SECONDS,release,args=(session.id,w))
                w.timer.daemon = True
                w.timer.start()
        w.lock.release()
        if w.closed: shutil.rmtree(w.folder,ignore_errors=True)
