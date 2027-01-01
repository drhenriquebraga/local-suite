"""Local, revision-bound VISTA suggestions for the contour editor."""
import atexit
import contextlib
import json
import logging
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
MAX_BLOCKS = 8
DEFAULT_SMOOTH_MM = 1.0
IDLE_SECONDS = 600
_workers = {}
_queues = {}
_guard = threading.RLock()
QUEUE_MAX = 32
GROUP_MAX = 6
AGAIN_WAIT = 20
# GUARDA: cada bloco do composto pede apenas as classes das partes autorizadas.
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
      "superior_vena_cava", "sternum")),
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


_device = {"name": None}


def station_device():
    """Onde o Click AI roda nesta estação, ou None enquanto não se sabe."""
    if _device["name"]:
        return _device["name"]
    with contextlib.suppress(Exception):
        import radai_arranque
        torch = radai_arranque.ULTIMO.get("torch") or {}
        if torch.get("disponivel") is False and not torch.get("falha"):
            return "cpu"
    return None


class _Progress(dict):
    """Etapa e início de um pedido. A etapa só anda para a frente."""
    ORDER = ("preparing", "opening", "searching", "drawing")

    def advance(self, stage):
        now = self.get("stage")
        # GUARDA: cada bloco prepara e procura de novo; sem isto a tela voltaria à etapa de preparo no meio do desenho.
        if now is None or self.ORDER.index(stage) > self.ORDER.index(now):
            self["stage"] = stage


def _elapsed(started):
    return None if started is None else round(time.monotonic() - started, 1)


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
    factory = {frozenset(t["labels"]) for t in out}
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
        if origin == "padrao":
            if p.get("exemplo") or p.get("cod") in ("mama", "torax", "torax_mama") or frozenset(keep) in factory:
                continue
            factory.add(frozenset(keep))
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


def _touches_internal_face(mask, slices, shape):
    """Sinal de possível truncamento. Ignora a borda natural da série."""
    for axis, part in enumerate(slices):
        planes = np.moveaxis(mask, axis, 0)
        if (part.start > 0 and planes[0].any()) or (part.stop < shape[axis] and planes[-1].any()):
            return True
    return False


def _measure_crop(mode, device, elapsed, masks, slices, shape):

    with contextlib.suppress(Exception):
        from radai_station_report import note_click
        count = sum(mask if isinstance(mask, bool) else _touches_internal_face(mask, slices, shape)
                    for mask in masks if mask is not None)
        note_click(mode, device, elapsed, len(masks), count)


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


def _model_grid(native_shape, native_spacing):
    step=1.5/np.asarray(native_spacing,float)
    shape=np.maximum(1,np.minimum(LIMIT,np.floor((np.array(native_shape)-1)/step+1.e-6).astype(int)+1))
    return shape, step


def _model_points(local, shape, step):
    return np.clip(np.rint(local/step).astype(int), 0, shape-1)


def model_input(vol,native_spacing,affine,local):
    from scipy.ndimage import affine_transform
    shape,step=_model_grid(vol.shape,native_spacing)
    # GUARDA: o volume pode ser int16. Sem o tipo de saída, a interpolação arredondaria as UH.
    sampled=affine_transform(vol,np.diag(step),output_shape=tuple(shape),output=np.float32,order=1,mode='nearest',prefilter=False)
    model_affine=affine.copy()
    model_affine[:3,:3]=affine[:3,:3]@np.diag(step[::-1])
    model_points=_model_points(local,shape,step)
    return sampled,model_affine,model_points,step


def restore_binary(binary,step,shape):
    from scipy.ndimage import affine_transform
    # GUARDA: o último centro amostrado pode ficar a uma fração do passo
    # da face nativa. Zerar essa faixa esconderia o contato com a face.
    return affine_transform(binary.astype(np.float32),np.diag(1/step),output_shape=shape,order=1,mode='nearest',prefilter=False)>=.5


class Worker:
    def __init__(self):
        self.lock = threading.Lock()
        self.guard = threading.RLock()
        self.process = self.timer = None
        self.folder = Path(tempfile.mkdtemp(prefix="local-suite-editor-"))
        self.closed = False
        self.execution = None
        self.peak_bytes = 0
        self.warm = False
        self.on_stage = None

    def stage(self, name):
        if self.on_stage:
            self.on_stage(name)

    def stop_process(self):
        with self.guard:
            proc, self.process = self.process, None
            self.warm = False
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
        self.stage("searching" if self.warm else "opening")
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

        try:
            line = proc.stdout.readline()
            # GUARDA: ao abrir, o motor avisa que está pronto antes da primeira resposta; tratar esse aviso como resposta perderia o contorno.
            while line and json.loads(line).get("ready"):
                self.warm = True
                self.stage("searching")
                line = proc.stdout.readline()
        except (OSError, ValueError):
            line = ""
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
        if w is None:
            return
        with w.guard:
            if w.execution != execution:
                return
            _workers.pop(key)
            w.closed = True
    w.close()


def cancel_manual(session, execution):

    release_request(session.id, execution)
    with session.lock:
        session.previews = {k: v for k, v in session.previews.items() if v.get("execution") != execution}


def _expire(key, worker):
    with _guard, worker.guard:
        if _workers.get(key) is not worker or worker.timer is not threading.current_thread():
            return
        _workers.pop(key)
        worker.closed = True
    worker.close()


@contextlib.contextmanager
def _lease(session, execution, check, wait=False):
    """A fila aguarda o clique manual. Cancelar um pedido não encerra o próximo."""
    while True:
        with session.lock:
            check()
            with _guard:
                worker = _workers.get(session.id)
                if worker is None:
                    worker = _workers[session.id] = Worker()
        if not worker.lock.acquire(timeout=.25 if wait else 0):
            if not wait:
                fail("NV_BUSY", "Inferência em curso.", 409)
            continue
        with worker.guard:
            if worker.closed:
                worker.lock.release()
                continue
            worker.execution = execution
            if worker.timer:
                worker.timer.cancel()
                worker.timer = None
            break
    try:
        check()
        yield worker
    finally:
        with worker.guard:
            worker.execution = worker.on_stage = None
            if not worker.closed:
                worker.timer = threading.Timer(IDLE_SECONDS, _expire, args=(session.id, worker))
                worker.timer.daemon = True
                worker.timer.start()
        worker.lock.release()
        if worker.closed:
            shutil.rmtree(worker.folder, ignore_errors=True)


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


def invalidate(session):
    """Invalida também pedidos em trânsito e reimportações do mesmo RTSTRUCT."""
    session.nv_epoch = getattr(session, "nv_epoch", 0) + 1
    session.nv_progress = None
    close_queue(session.id)
    session.nv_results = {}
    session.previews = {k: p for k, p in session.previews.items() if "nv" not in p}
    release(session.id)


def _smooth_mm(data):
    return validar_suavizacao(data.get("smooth_mm", 0), zero=True) or DEFAULT_SMOOTH_MM


def _check_epoch(session, epoch):
    if getattr(session, "closed", False) or epoch != getattr(session, "nv_epoch", 0):
        fail("NV_CANCEL", "Prévia cancelada.", 409)


def _predict(session, worker, geometry, check, codes, points=(), labels=(), identify=False):
    import nibabel as nib
    start, slices, affine = geometry
    volume = session.geo["volume"][slices]
    local = np.asarray(points, dtype=int).reshape(-1, 3) - start
    if np.any(local < 0) or np.any(local >= volume.shape):
        fail("NV_POINT", "Refinamento fora da caixa.")
    check()
    worker.stage("preparing")
    sampled, affine, model_points, step = model_input(volume, session.geo["spacing"], affine, local)
    nib.save(nib.Nifti1Image(np.asarray(sampled.T, dtype=np.float32), affine),
             str(worker.folder / "crop.nii.gz"))
    params = {"label_prompt": list(codes)}
    if len(points) and not identify:
        params.update(points=model_points[:, ::-1].tolist(), point_labels=list(labels))
    check()
    result, device = worker.run(params)
    _device["name"] = device
    check()
    if result.shape != sampled.shape:
        fail("NV_ERROR", "Geometria de saída incompatível.")
    return result, step, device, model_points


def _uses_points(item):
    return not item.get("parts") or item.get("point")


def _indices_in_block(points, slices):
    return [i for i, p in enumerate(points)
            if all(s.start <= x < s.stop for s, x in zip(slices, p))]


def _prompts(points, labels, indices, seed=None):
    positions, values = ([], []) if seed is None else ([seed], [1])
    for i in indices:
        if seed is not None and labels[i] and np.array_equal(seed, points[i]):
            continue
        positions.append(points[i])
        values.append(labels[i])
    return positions, values


def _avoid_exclusions(seed, exclusions, mask, source, target, spacing):
    """Prioriza a exclusão mesmo se dois centros nativos coincidirem no modelo."""
    if not exclusions:
        return seed
    origin = np.array([s.start for s in target])
    shape, step = _model_grid(mask[target].shape, spacing)
    blocked = set(map(tuple, _model_points(np.asarray(exclusions) - origin, shape, step)))
    if tuple(_model_points(seed - origin, shape, step)) not in blocked:
        return seed
    code = mask[tuple(seed)]
    for axis, (a, b) in enumerate(zip(source, target)):
        for direction in (-1, 1):
            point = seed.copy()
            point[axis] += direction
            while max(a.start, b.start) <= point[axis] < min(a.stop, b.stop):
                if mask[tuple(point)] != code:
                    break
                if tuple(_model_points(point - origin, shape, step)) not in blocked:
                    return point
                point[axis] += direction
    fail("NV_POINT", "Não há ponto de continuidade fora das exclusões no bloco vizinho.")


def _block_labels(prediction, step, shape, item, seeds=None):
    """Mantém cada parte com sua classe para conferir a continuidade no recobrimento."""
    from scipy.ndimage import label
    out = np.zeros(shape, dtype=np.uint8)
    for code in item.get("parts") or [item["id"]]:
        bits = restore_binary(prediction == code, step, shape)
        if seeds is not None:
            components, n = label(bits)
            if not n:
                continue
            hits = {int(components[tuple(p)]) for p in seeds} - {0}
            if not hits:
                if _uses_points(item):

                    continue

                counts = np.bincount(components.ravel())
                hits = {int(counts[1:].argmax()) + 1}
            if n > 1:
                bits = np.isin(components, list(hits))
            del components
        out[bits] = code
    return out


def _relative(slices, origin):
    return tuple(slice(max(0, s.start - o.start), max(0, s.stop - o.start))
                 for s, o in zip(slices, origin))


def _frontiers(mask, covered):
    """Faces com previsão positiva e um vizinho ainda sem inferência."""
    for source in covered:
        if not _touches_internal_face(mask[source], source, mask.shape):
            continue
        for axis, part in enumerate(source):
            for sign in (-1, 1):
                beyond = part.start - 1 if sign < 0 else part.stop
                if not 0 <= beyond < mask.shape[axis]:
                    continue
                face = list(source)
                face[axis] = slice(beyond, beyond + 1)
                contact = np.moveaxis(mask[source], axis, 0)[0 if sign < 0 else -1] != 0
                for other in covered:
                    if other[axis].start <= beyond < other[axis].stop:
                        bounds = _relative(other, face)
                        contact[bounds[:axis] + bounds[axis + 1:]] = False
                if contact.any():
                    yield source, axis, sign, contact


def _neighbor(session, source, axis, sign, contact):
    start = np.array([s.start for s in source])
    size = np.array([s.stop - s.start for s in source])
    center = start + size // 2

    center[axis] += sign * max(1, 2 * size[axis] // 3)
    geometry = crop_geometry(session, center)
    coords = np.argwhere(contact)
    point = coords[np.argmin(np.sum((coords - coords.mean(0)) ** 2, axis=1))]
    seed = np.insert(point, axis, 0 if sign < 0 else size[axis] - 1) + start
    return geometry, seed


def _missing_component(part, crossing):
    from scipy.ndimage import label
    components, count = label(part)
    return len(np.unique(components[crossing])) < count


def _lost_frontier(mask, covered, target):
    """Confere todas as frentes que a nova caixa vai ocultar, inclusive as laterais."""
    for source, axis, sign, contact in _frontiers(mask, covered):
        beyond = source[axis].start - 1 if sign < 0 else source[axis].stop
        if not target[axis].start <= beyond < target[axis].stop:
            continue
        bounds = _relative(target, source)
        region = bounds[:axis] + bounds[axis + 1:]
        exposed = contact[region]
        if not exposed.any():
            continue
        face = list(source)
        face[axis] = beyond - sign
        old = mask[tuple(face)][region]
        face[axis] = beyond
        joined = mask[tuple(face)][region]
        for code in np.unique(old[exposed]):
            part = exposed & (old == code)
            if _missing_component(part, part & (joined == code)):
                return True
    return False


def _extend(mask, covered, target, candidate, source, axis, sign, contact):
    """Só atravessa a face com a mesma classe e suporte em dois planos."""
    from scipy.ndimage import binary_dilation, binary_propagation
    old = np.moveaxis(mask[target], axis, 0)
    new = np.moveaxis(candidate, axis, 0)
    k = (source[axis].start if sign < 0 else source[axis].stop - 1) - target[axis].start
    if not 0 <= k - sign < len(new) or not 0 <= k + sign < len(new):
        return False, True
    crossings = {}
    incomplete = False
    for code in np.unique(old[k][contact]):
        part = contact & (old[k] == code)
        behind = (old[k - sign] == code) & (new[k - sign] == code)
        crossing = part & (new[k] == code) & binary_dilation(behind) & (new[k + sign] == code)
        # GUARDA: duas partes podem se tocar na face e só uma continuar no bloco vizinho.
        incomplete |= _missing_component(part, crossing)
        if crossing.any():
            crossings[code] = crossing
    if not crossings:
        return False, True


    for prior in covered:
        candidate[_relative(prior, target)] = 0
    seed = np.zeros_like(candidate, dtype=bool)
    plane = np.moveaxis(seed, axis, 0)[k + sign]
    for code, crossing in crossings.items():
        plane[:] = crossing
        joined = binary_propagation(seed, mask=candidate == code)
        mask[target][joined] = code
    incomplete |= _lost_frontier(mask, covered, target)
    covered.append(target)
    return True, incomplete


def _tight_box(mask, margin):
    box = []
    for axis in range(3):
        occupied = np.flatnonzero(np.any(mask, axis=tuple(k for k in range(3) if k != axis)))
        box.append(slice(max(0, int(occupied[0]) - margin[axis]),
                         min(mask.shape[axis], int(occupied[-1]) + 1 + margin[axis])))
    return tuple(box)


def _suggest(session, worker, check, progress, item, points, labels, mm, first, prediction):
    """Expande o rascunho na grade original e suaviza só após a última união."""
    result, step, device, _ = prediction
    start, slices, _ = first
    shape = session.geo["volume"].shape
    block_shape = session.geo["volume"][slices].shape
    total = session.geo["volume"].size
    estimate = total + int(np.prod(block_shape)) * 14 + LIMIT**3 * 16
    check(estimate)
    mask = np.zeros(shape, dtype=np.uint8)
    processed = set(_indices_in_block(points, slices))
    seeds = [points[i] - start for i in processed if labels[i]]
    mask[slices] = _block_labels(result, step, block_shape, item, seeds)
    if not any(mask[tuple(start + seed)] for seed in seeds):
        fail("NV_UNKNOWN", "Nenhum contorno neste ponto.", 422)
    covered = [slices]
    initial_contact = _touches_internal_face(mask[slices], slices, shape)
    seen = {tuple(start)}
    partial = False
    blocks = 1
    while blocks < MAX_BLOCKS:
        check()

        next_block = None
        area = 0
        for source, axis, sign, contact in _frontiers(mask, covered):
            count = np.count_nonzero(contact)
            if count <= area:
                continue
            geometry, seed = _neighbor(session, source, axis, sign, contact)
            if tuple(geometry[0]) in seen:
                continue
            next_block = source, axis, sign, contact, geometry, seed
            area = count
        if next_block is None:
            break
        source, axis, sign, contact, geometry, seed = next_block
        origin, target, _ = geometry
        seen.add(tuple(origin))
        indices, prompts = [], ()
        if _uses_points(item):
            indices = _indices_in_block(points, target)
            exclusions = [points[i] for i in indices if not labels[i]]
            seed = _avoid_exclusions(seed, exclusions, mask, source, target, session.geo["spacing"])
            prompts = _prompts(points, labels, indices, seed)
        try:
            check(estimate)
        except EditError as exc:
            if exc.code not in ("RESOURCE_LIMIT", "LOW_MEMORY"):
                raise
            partial = True
            break
        blocks += 1
        progress(blocks)
        extra, scale, device, _ = _predict(session, worker, geometry, check,
                                          item.get("parts") or [item["id"]], *prompts)
        processed.update(indices)
        candidate = _block_labels(extra, scale, block_shape, item)
        _, incomplete = _extend(mask, covered, target, candidate, source, axis, sign, contact)
        partial |= incomplete
        del candidate, extra
    if len(processed) != len(points):
        fail("NV_POINT", "Um refinamento ficou fora dos blocos analisados.")
    partial |= next(_frontiers(mask, covered), None) is not None
    spacing = np.asarray(session.geo["spacing"])
    box = _tight_box(mask, np.ceil(3 * mm / spacing).astype(int) + 2)
    n = mask[box].size


    check(total + n * (72 if n <= 512 * 1024 else 32))
    bits = suavizar_mascara(mask[box] != 0, mm, spacing)
    check()
    volume_ml = round(float(np.count_nonzero(bits)) * float(np.prod(spacing)) / 1000, 2)
    return dict(bits=bits, slices=box, volume_ml=volume_ml, nv=item, clicks=len(points), blocks=blocks,
                max_blocks=MAX_BLOCKS, truncated=bool(partial), smooth_mm=mm, device=device,
                initial_contact=initial_contact)


def infer(session, data, parar=None):
    start_time = time.monotonic()
    epoch = data.get("_epoch", getattr(session, "nv_epoch", 0))
    execution = data.get("_execution") or secrets.token_urlsafe(18)

    def check(extra=0):
        with session.lock:
            _check_epoch(session, epoch)
            session.check(data.get("csrf"), data.get("revision"))
            if parar and parar():
                fail("NV_CANCEL", "Operação cancelada.", 409)
            if extra:
                session._memory(extra)

    progress = _Progress(blocks=1, max_blocks=MAX_BLOCKS, started=start_time)

    def update(blocks):
        with session.lock:
            progress["blocks"] = blocks

    def staged(name):
        with session.lock:
            progress.advance(name)

    with session.lock:
        check()
        if data.get("roi") not in (None, 0) or data.get("mode", "new") != "new":
            fail("NV_POINT", "A sugestão deve entrar como uma nova estrutura.")
        mm = _smooth_mm(data)
        options = catalog(session, data.get("lang", "en"))
        if options.get("error_code"):
            fail(options["error_code"], "Modelo indisponível.", 409)
        items = {item["id"]: item for item in options["labels"]}
        samples = data.get("samples")
        if not isinstance(samples, list) or not 1 <= len(samples) <= 32:
            fail("NV_POINT", "Pontos inválidos.")
        points, labels = zip(*(voxel(session, p) for p in samples))
        if labels[0] != 1:
            fail("NV_POINT", "Comece pelo interior da estrutura.")
        wanted = data.get("label")
        if wanted is not None and (type(wanted) is not int or wanted not in items):
            fail("NV_POINT", "Classe não autorizada.")
        if wanted is not None and not _uses_points(items[wanted]) and 0 in labels:
            fail("NV_POINT", "Esta estrutura composta não aceita pontos de exclusão.")
        if wanted is None:
            lookup = {i["roi"].casefold(): i for i in items.values()}
            lookup.update((i["label"].casefold(), i) for i in items.values() if i.get("label"))
            match = cached(session, points[0], {i["key"].casefold(): i for i in items.values()})
            if match:
                check()
                return {"identified": match, "cached": True}
            matches = []
            for number, roi in session.rois.items():
                item = lookup.get(roi["name"].casefold())
                if item is None or not roi.get("editable"):
                    continue
                previously_loaded = number in session.masks
                try:
                    if session.mask(number)[tuple(points[0])]:
                        matches.append(item)
                finally:
                    if not previously_loaded and number not in session.dirty:
                        session.masks.pop(number, None)
            if len(matches) == 1:
                check()
                return {"identified": matches[0], "cached": True}
        geometry = crop_geometry(session, points[0])
        check(session.geo["volume"][geometry[1]].size * 16 + LIMIT**3 * 12)
    with _lease(session, execution, check) as worker:
        with session.lock:
            check()
            session.nv_progress = progress
            worker.on_stage = staged
            session.previews = {k: v for k, v in session.previews.items() if "nv" not in v}
        try:
            if wanted is None:
                codes = [i for i in items if i > 0 and not items[i].get("point") and not items[i].get("finding")]
                result, _, device, local = _predict(session, worker, geometry, check, codes, points[:1], labels[:1],
                                                    identify=True)
                code = int(result[tuple(local[0])])
                if code not in codes:
                    fail("NV_UNKNOWN", "Nenhuma estrutura reconhecida neste ponto.", 422)
                check()
                return {"identified": items[code], "cached": False, "device": device}
            item = items[wanted]
            indices = _indices_in_block(points, geometry[1])
            prompts = _prompts(points, labels, indices) if _uses_points(item) else ()
            first = _predict(session, worker, geometry, check, item.get("parts") or [wanted], *prompts)
            staged("drawing")
            preview = _suggest(session, worker, check, update, item, points, labels, mm, geometry, first)
            elapsed = round(time.monotonic() - start_time, 2)
            _, peak = memory(session.id)
            logging.getLogger(__name__).info("NV-Segment-CT: %s, %.2f s, %d MiB",
                                             preview["device"], elapsed, peak // (1024**2))
            with session.lock:
                check(session.geo["volume"].size + preview["bits"].nbytes)
                _spare_locked(session, preview)
                mask = np.zeros(session.geo["volume"].shape, dtype=bool)
                mask[preview["slices"]] = preview["bits"]
                check()
                token = secrets.token_urlsafe(24)
                session.previews = {token: dict(mask=mask, roi=0, revision=session.revision, nv=item,
                                                clicks=len(points), smooth_mm=mm, epoch=epoch, execution=execution,
                                                stopped=preview.get("stopped", ()))}
                _measure_crop("single", preview["device"], elapsed, [preview["initial_contact"]],
                              geometry[1], session.geo["volume"].shape)
                return dict(preview_id=token, seconds=elapsed, **_details(preview))
        except MemoryError:
            fail("LOW_MEMORY", "Memória insuficiente para o rascunho.", 409)
        finally:
            with session.lock:
                if getattr(session, "nv_progress", None) is progress:
                    session.nv_progress = None


def _spare_locked(session, proposal):
    """A sugestão para nas estruturas travadas. Chamar com a trava da sessão."""
    if not getattr(session, "locked", None):
        return []
    bits = proposal["bits"]
    names = proposal["stopped"] = session._spare(bits, proposal["slices"])
    if names:
        count = int(np.count_nonzero(bits))
        if not count:
            fail("LOCKED_FULL", "A sugestão ficou inteira dentro de uma estrutura travada.", 422)
        proposal["volume_ml"] = round(count * float(np.prod(session.geo["spacing"])) / 1000, 2)
    return names


_following = set()


def follow(session, job):
    """Anota em que pé está o clique, para a página que recarregar no meio dele."""
    click = session.click = dict(state="running")

    def settle(done):
        _following.discard(done)
        error = EditError("NV_CANCEL", "Operação cancelada.", 409) if done.cancelled() else done.exception()
        if error is None:
            click.update(data=done.result())
        else:
            click.update(error_code=getattr(error, "code", "NV_ERROR"))
        click.update(state="done", at=time.monotonic())
    _following.add(job)
    job.add_done_callback(settle)


async def page_left(session, page):
    """A conexão caiu: foi a página que saiu, e o clique continua, ou foi a pessoa que cancelou?"""
    import asyncio
    touched = getattr(session, "touched", None)
    for _ in range(20):
        if getattr(session, "left", None) is not None or getattr(session, "page", page) != page:
            return True
        if getattr(session, "touched", None) != touched:
            return False
        await asyncio.sleep(.05)
    return False


def _details(proposal):
    return {key: proposal[key] for key in ("blocks", "max_blocks", "truncated", "smooth_mm", "device", "volume_ml")}


def _queued(session, token):
    entry = getattr(session, "nv_results", {}).get(token)
    if entry is not None:
        _check_epoch(session, entry["epoch"])
    return entry


def _sample_queued(grid, entry, axis, index):
    """Amostra só o plano da prévia, mesmo com orientação oblíqua."""
    from scipy.ndimage import affine_transform
    order = [axis] + [k for k in range(3) if k != axis]
    origin = np.array([s.start for s in entry["slices"]])
    offset = grid.offset + grid.matrix[:, axis] * index - origin
    shape = (1,) + tuple(grid.shape[k] for k in order[1:])
    return affine_transform(entry["bits"], grid.matrix[:, order], offset,
                            output_shape=shape, order=0, mode="grid-constant", prefilter=False)[0]


def overlay(session, token, plane, axis, index):
    from skimage.measure import find_contours
    p = _queued(session, token)
    if p is not None:
        arr = _sample_queued(session.display, p, axis, index)
    else:
        p = session.previews.get(token)
        if not p or "nv" not in p or p["revision"] != session.revision:
            fail("STALE_PREVIEW", "A prévia expirou.", 409)
        _check_epoch(session, p.get("epoch", 0))
        arr = session.display.sample(p["mask"], axis, index)
    if axis:
        arr = arr[::-1]
    h, w = arr.shape
    polys = [np.column_stack(((c[:, 1] - .5) / w, (c[:, 0] - .5) / h)).tolist()
             for c in find_contours(np.pad(arr.astype(np.uint8), 1), .5)]
    return dict(width=w, height=h, color=p["nv"].get("color", [255, 197, 67]),
                polygons=polys, revision=session.revision)


def restore(packed, shape):
    import zlib
    n=int(np.prod(shape))
    return np.unpackbits(np.frombuffer(zlib.decompress(packed),dtype=np.uint8),count=n).reshape(shape).view(bool)


def apply(session, token, smooth_mm=0):
    import zlib
    if not isinstance(token, str):
        fail("STALE_PREVIEW", "A prévia expirou.", 409)
    mm = validar_suavizacao(smooth_mm, zero=True)
    p=session.previews.get(token)
    queued = _queued(session, token) if p is None else None
    if queued is not None:
        # GUARDA: o resultado da fila nao depende da revisao; entra sempre como estrutura nova.
        session._memory(session.geo["volume"].size * 2)
        mask=np.zeros(session.geo["volume"].shape,dtype=bool)
        mask[queued["slices"]]=queued["bits"]
        p=dict(queued, mask=mask, roi=0, revision=session.revision)
    if not p or "nv" not in p or session.revision!=p["revision"]:
        fail("STALE_PREVIEW","A prévia expirou.",409)
    _check_epoch(session, p.get("epoch", 0))
    mask = p["mask"]
    if "smooth_mm" in p:
        if mm and mm != p["smooth_mm"]:
            fail("STALE_PREVIEW", "O grau de suavização mudou. Gere outra prévia.", 409)
    elif mm and not p["roi"]:

        mask = suavizar_mascara(mask, mm, session.geo["spacing"])
    if p["roi"]:
        fail("STALE_PREVIEW", "A prévia expirou.", 409)
    if getattr(session, "locked", None):
        # GUARDA: a trava pode ter sido posta depois da prévia; o que entra no caso é conferido de novo.
        window = tuple(slice(0, n) for n in mask.shape)
        session.stopped = session._spare(mask, window) or p.get("stopped", ())
        if session.stopped and not mask.any():
            fail("LOCKED_FULL", "A sugestão ficou inteira dentro de uma estrutura travada.", 422)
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
        self.execution = None


def _token(session, csrf):
    if getattr(session, "closed", False):
        fail("NV_CANCEL", "Operação cancelada.", 409)
    if not isinstance(csrf,str) or not secrets.compare_digest(csrf,session.csrf):
        fail("INVALID_TOKEN","A sessão de edição expirou.",403)


def _queue_of(key, create=False):
    with _guard:
        q = _queues.get(key)
        if q is None and create:
            q = _queues[key] = Queue()
        return q


def _public(job):
    out = {k:job.get(k) for k in ("job","label","state","error_code","preview_id","seconds","device","roi","group",
                                  "blocks","max_blocks","truncated","smooth_mm","stage","volume_ml")}
    out["elapsed"] = _elapsed(job.get("started")) if job["state"] == "running" else None
    return out


def queue_state(session, data):
    """Fila de cliques: o estado de cada pedido, sem depender da revisao."""
    with session.lock:
        _token(session,data.get("csrf"))
        progress = getattr(session, "nv_progress", None)
        manual = None
        if progress:
            manual = {k: progress.get(k) for k in ("blocks", "max_blocks", "stage")}
            manual["elapsed"] = _elapsed(progress.get("started"))
        status = {"jobs": [], "manual": manual}
        q = _queue_of(session.id)
        if q is not None:
            with q.lock:
                status["jobs"] = [_public(j) for j in q.jobs]
        if data.get("click") is True:
            click = getattr(session, "click", None)
            status["click"] = click and dict({k: click[k] for k in ("state", "data", "error_code") if k in click},
                                             ago=_elapsed(click.get("at")) or 0)
        return status


def enqueue(session, data):
    with session.lock:
        _token(session,data.get("csrf"))
        if "revision" in data:
            session.check(data.get("csrf"), data["revision"])
        mm = _smooth_mm(data)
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
            if len(q.jobs) >= QUEUE_MAX:
                fail("NV_BUSY","Aplique ou descarte uma sugestão antes de continuar.",409)
            job = _Progress({"job":secrets.token_urlsafe(9),"label":wanted,"item":items[wanted],"point":point,
                   "state":"queued","stage":None,"started":None,"volume_ml":None,"error_code":None,"preview_id":None,"seconds":None,"device":None,"roi":None,
                   "group":None,"epoch":getattr(session,"nv_epoch",0),"smooth_mm":mm,
                   "blocks":0,"max_blocks":MAX_BLOCKS,"truncated":False})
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
            interrupt = q.execution if not any(j["state"] == "running" for j in keep) else None
            state = {"jobs":[_public(j) for j in q.jobs]}
    if interrupt is not None:
        release_request(session.id, interrupt)
    return state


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
    if pending[0]["item"].get("point") or pending[0].get("again"):
        return [pending[0]]
    reach = crop_size(session)*.6
    group = [pending[0]]
    lo = hi = np.asarray(pending[0]["point"])
    for job in pending[1:]:
        if len(group) >= GROUP_MAX:
            break
        if job["item"].get("point") or job.get("again"):
            continue
        nlo, nhi = np.minimum(lo,job["point"]), np.maximum(hi,job["point"])
        if np.all(nhi-nlo <= reach):
            group.append(job)
            lo, hi = nlo, nhi
    return group


def _again(q, job, error):
    """Falta de memória passa: a estrutura volta uma vez, sozinha, para o fim da fila. Chame com q.lock."""
    if error not in ("LOW_MEMORY", "RESOURCE_LIMIT") or job.get("again"):
        return False
    job.update(state="queued", group=None, blocks=0, again=True, stage=None, started=None)
    q.jobs.remove(job)
    q.jobs.append(job)
    return True


def _serve_queue(session, q):
    while True:
        with q.lock:
            pending = [j for j in q.jobs if j["state"] == "queued"]
            if q.closed or not pending or getattr(session, "closed", False):
                q.thread = None
                return
            group = group_jobs(session, pending)
            q.execution = secrets.token_urlsafe(18)
            tag = q.execution if len(group) > 1 else None
            for job in group:
                job.update(state="running", group=tag, stage="preparing", started=time.monotonic())
        error = "NV_ERROR"
        try:
            _run_group(session, q, group)
        except EditError as exc:
            error = exc.code
        except MemoryError:
            error = "LOW_MEMORY"
        except Exception:
            logging.getLogger(__name__).exception("NV-Segment-CT: fila de cliques")
        finally:
            with q.lock:
                q.execution = None
                for job in group:
                    if job["state"] == "running" and not _again(q, job, error):
                        job.update(state="failed", error_code=error)
                q.jobs = [j for j in q.jobs if j["state"] != "cancelled"]


def _run_group(session, q, group):
    start_time = time.monotonic()
    epoch = group[0]["epoch"]
    execution = q.execution

    def check(extra=0, current=None):
        with session.lock:
            _check_epoch(session, epoch)
            with q.lock:
                active = [current] if current is not None else group
                if q.closed or not any(j["state"] == "running" for j in active):
                    fail("NV_CANCEL", "Operação cancelada.", 409)
            if extra:
                session._memory(extra)

    points = np.array([j["point"] for j in group])
    center = np.rint((points.min(0) + points.max(0)) / 2).astype(int)
    first = crop_geometry(session, center)
    volume = session.geo["volume"][first[1]]
    need = volume.size * 16 + LIMIT**3 * 12
    deadline = time.monotonic() + (AGAIN_WAIT if group[0].get("again") else 0)
    while True:
        try:
            check(need)
            break
        except EditError as exc:
            if exc.code != "LOW_MEMORY" or time.monotonic() >= deadline:
                raise
        time.sleep(.5)
    with _lease(session, execution, check, wait=True) as worker:
        def staged(name):
            with q.lock:
                for job in group:
                    if job["state"] == "running":
                        job.advance(name)

        worker.on_stage = staged
        single = len(group) == 1 and _uses_points(group[0]["item"])
        wanted = sorted({c for j in group for c in (j["item"].get("parts") or [j["label"]])})
        with q.lock:
            for job in group:
                job["blocks"] = 1
        prompts = (points[:1], [1]) if single else ()
        prediction = _predict(session, worker, first, check, wanted, *prompts)
        staged("drawing")
        measured = []
        for job in group:


            def validate(extra=0):
                check(extra, job)

            def progress(blocks):
                with q.lock:
                    job["blocks"] = blocks

            try:
                validate()
                preview = _suggest(session, worker, validate, progress, job["item"],
                                   [job["point"]], [1], job["smooth_mm"], first, prediction)
                with session.lock:
                    validate(preview["bits"].nbytes)
                    _spare_locked(session, preview)
                    token = secrets.token_urlsafe(24)
                    with q.lock:
                        if q.closed or job["state"] != "running":
                            continue
                        if not hasattr(session, "nv_results"):
                            session.nv_results = {}
                        session.nv_results[token] = dict(preview, epoch=epoch)
                        job.update(state="ready", preview_id=token, seconds=round(time.monotonic() - start_time, 2),
                                   **_details(preview))
                    measured.append(preview["initial_contact"])
            except (EditError, MemoryError) as exc:
                error = getattr(exc, "code", "LOW_MEMORY")
                with q.lock:
                    if job["state"] == "running" and not _again(q, job, error):
                        job.update(state="failed", error_code=error)
                measured.append(False)
        elapsed = round(time.monotonic() - start_time, 2)
        logging.getLogger(__name__).info("NV-Segment-CT fila: %d estrutura(s), %s, %.2f s",
                                         len(group), prediction[2], elapsed)
        _measure_crop("queue", prediction[2], elapsed, measured, first[1], session.geo["volume"].shape)
