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

from radai_contour_edit import fail, nome_livre, suavizar_mascara, validar_suavizacao

LIMIT = 128
IDLE_SECONDS = 600
_workers = {}
_guard = threading.RLock()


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
        items.append({"id":names[name],"key":key,"name":radai_config.nome_anatomico(key, lang) or name,
                      "roi":engine.nome_clinico(key), "group":region(key)})
    return {"labels":items}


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
        # The guard is released while inferring so closing the tab can stop the child.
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
            # Only trust anatomically named source ROIs whose actual mask contains the click.
            lookup = {i["roi"].casefold():i for i in items.values()}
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
        params = {"label_prompt":list(items) if wanted is None else [wanted]}
        if wanted is not None:
            params.update(points=model_local[:,::-1].tolist(),point_labels=labels)
        # Disconnect events are handled by the API and explicit editor teardown.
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
        bits=restore_binary(result==wanted,step,volume.shape)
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
    return dict(width=w,height=h,color=[255,197,67],polygons=polys,revision=session.revision)


def restore(packed, shape):
    import zlib
    n=int(np.prod(shape))
    return np.unpackbits(np.frombuffer(zlib.decompress(packed),dtype=np.uint8),count=n).reshape(shape).view(bool)


def apply(session, token, smooth_mm=0):
    import zlib
    p=session.previews.get(token)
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
    name=nome_livre(session.rois,p["nv"]["roi"])
    number=max(session.rois,default=0)+1
    roi=dict(name=name,color=[255,197,67],editable=True,nv_clicks=p["clicks"])
    packed=zlib.compress(np.packbits(mask).tobytes(),1)
    session._push_history((number,None,None,roi.copy(),False,packed))
    session.rois[number]=roi
    session.masks[number]=mask
    session.dirty.add(number)
    session.bump(number)
    return session.state()

