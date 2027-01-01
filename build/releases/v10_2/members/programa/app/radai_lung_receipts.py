import hashlib
import json
import os
from pathlib import Path
import tempfile

SCHEMA = 'radai-lung-task/1'
RECIPE = 'lung_nodules-native-v814'


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def caminho(s):
    key = hashlib.sha256(s['uid'].encode()).hexdigest()
    return Path(s['pasta']) / '_RadAI' / 'lung' / (key + '.json')


def gravar(s, receipt):
    path = caminho(s)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.lung-', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(receipt, f, ensure_ascii=False, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def guardar_mascaras(s, nodulos, pulmoes, shape):
    import numpy as np
    parent = caminho(s).parent
    parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='native-', suffix='.npz', dir=parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            np.savez_compressed(f, nodulos=np.zeros(shape, bool) if nodulos is None else nodulos,
                                pulmoes=np.zeros(shape, bool) if pulmoes is None else pulmoes)
            f.flush()
            os.fsync(f.fileno())
        return {'name': Path(name).name, 'sha256': sha256(name)}
    except Exception:
        if os.path.exists(name):
            os.unlink(name)
        raise


def ler_mascaras(s, receipt):
    import numpy as np
    try:
        item = receipt['mascaras_nativas']
        name = item['name']
        if Path(name).name != name or not name.startswith('native-') or not name.endswith('.npz'):
            return None
        path = caminho(s).parent / name
        if sha256(path) != item['sha256']:
            return None
        shape = tuple(reversed(receipt['geometria']['size_xyz']))
        if np.prod(shape) > 256 * 1024 * 1024:
            return None
        with np.load(path, allow_pickle=False) as data:
            masks = [data[k] for k in ('nodulos', 'pulmoes')]
            if any(m.shape != shape or m.dtype != np.bool_ for m in masks):
                return None
            return tuple(m if m.any() else None for m in masks)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def ler(s, signature):
    try:
        r = json.loads(caminho(s).read_text(encoding='utf-8'))
        if (r.get('schema') != SCHEMA or r.get('recipe') != RECIPE
                or r.get('series_uid') != s['uid'] or r.get('assinatura') != signature
                or r.get('estado') not in ('positivo', 'vazio')):
            return None
        for item in r.get('outputs', []):
            name = item['name']
            if Path(name).name != name or not name.startswith('RS_RadAI_NOD_LUNG_'):
                return None
            path = Path(s['pasta']) / name
            if sha256(path) != item['sha256']:
                return None
            import pydicom
            ds = pydicom.dcmread(path, stop_before_pixels=True)
            seq = ds.ReferencedFrameOfReferenceSequence[0]
            series = seq.RTReferencedStudySequence[0].RTReferencedSeriesSequence[0]
            if (str(series.SeriesInstanceUID) != s['uid']
                    or str(seq.FrameOfReferenceUID) != r['frame_uid']
                    or str(ds.ApprovalStatus) != 'UNAPPROVED'):
                return None
        if r['estado'] == 'positivo' and not r.get('outputs') and not (r.get('passo_igualado') or r.get('sem_arquivo')):
            return None
        return r
    except (OSError, ValueError, KeyError, AttributeError, IndexError):
        return None
