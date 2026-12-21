"""Composição pélvica em grade de TC LPS, eixos de matriz ZYX, passo de 1,5 mm."""
import hashlib
import heapq
import json
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as nd
from scipy.spatial import cKDTree

ndi = nd
REGRAS_SHA = "6116b653de66e8f0fcdb1a7f52fb828054de935f5c1bc1e5888121b80810b7cf"
NB = np.ones((3,3,3),bool)
PL = NB[1]
nb, pl = NB, PL
MM = 6

def arvores():
    raw = (Path(__file__).parent / "data/pelve-regras.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != REGRAS_SHA:
        raise ValueError("Regras de composição divergentes.")
    return json.loads(raw)

def peak(a):
    return int(a.sum((1,2)).argmax()) + 1 if a.any() else None

def big3(a):
    lab, _ = ndi.label(a, np.ones((3, 3, 3), 'u1'))
    return lab == 1 + np.bincount(lab.ravel())[1:].argmax() if a.any() else a

def disk(q):
    r = int(np.sqrt(q))
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return (x * x + y * y <= q).astype('u1')

def expand(m, mm):
    q = int((mm / 1.5) ** 2 + 1e-06)
    out = np.zeros_like(m, dtype='u1')
    m = np.asarray(m, 'u1')
    for off in range(int(np.sqrt(q)) + 1):
        st = disk(q - off * off)
        for j in np.flatnonzero(m.any((1, 2))):
            v = cv2.dilate(m[j], st)
            if j + off < len(out):
                out[j + off] |= v
            if off and j >= off:
                out[j - off] |= v
    return out.view(bool)

big = big3

def start_level(d, models, mark):
    mid = d['mid']
    left = np.array([m[:, :, :mid].sum((1, 2)) for m in models])
    right = np.array([m[:, :, mid:].sum((1, 2)) for m in models])
    sizes = left + right
    pair = np.minimum(left, right) >= 30
    fork = mark['z'] if mark['conf'] else None
    for i in range(d['top'] - 1, max(3, d['s'] - 1), -1):
        for j in range(len(models)):
            if not pair[j, i - 2:i + 1].all():
                continue
            if sizes[j, i] >= 0.8 * np.median(sizes[j, i - 3:i]) or (fork and i + 1 <= fork):
                return (i + 1, j)
    raise ValueError('Sem suporte bilateral estável para o início. Revisar a série.')

def clean(m):
    lab, n = ndi.label(m, np.ones((3, 3, 3), np.uint8))
    count = np.bincount(lab.ravel())
    return m & (count[lab] >= 4)

def crosses(a, mid):
    labels, _ = ndi.label(a[:, mid - 9:mid + 10], np.ones((3, 3)))
    return bool(np.intersect1d(labels[:, 0], labels[:, -1]).any())

def bridge(d, q, nodes, top):
    stop, us, mid = (d['stop'], d['usStop'], d['mid'])
    correction = np.zeros_like(nodes)
    failed = []
    if not stop or 'Marco sacral incerto.' in d['notes']:
        return (correction, None, failed)
    base = stop
    if us and 0 < stop - us <= 6:
        j = us - 1
        positions = []
        for x in range(mid - 2, mid + 3):
            ys = np.where(q['sac'][j, :, x])[0]
            yb = np.where(q['bow'][j, :, x])[0]
            if ys.size and yb.size:
                positions.append(ys.min() - yb.max() - 1)
        if positions and 0 < np.median(positions) <= 6 and all((crosses(q[n][j], mid) for n in ('umtv', 'draw'))):
            base = us
    yy, xx = np.ogrid[:nodes.shape[1], :nodes.shape[2]]
    for j in range(base - 1, min(stop + 9, top)):
        if crosses(nodes[j], mid):
            continue
        sac = q['sac'][j]
        if not sac.any():
            continue
        front = np.where(sac, yy, len(yy)).min(0)
        front = ndi.minimum_filter1d(front, 5)
        zone = (abs(xx - mid) <= 14) & (yy < front) & (yy >= front - 17) & (front < len(yy))
        allowed = zone & ~(q['veto'][j] | q['guard'][j] | q['central'][j])
        a = q['umtv'][j]
        b = q['draw'][j]
        candidates = [a & b, a, b, a | b]
        for src in candidates:
            fill = src & allowed
            block = slice(mid - 14, mid + 15)
            labels, _ = ndi.label((nodes[j] | fill)[:, block], np.ones((3, 3)))
            shared = set(labels[:, 5]) & set(labels[:, -6]) - {0}
            if not shared:
                continue
            m = np.zeros_like(fill)
            m[:, block] = np.isin(labels, list(shared))
            if not crosses(nodes[j] | fill & m, mid):
                continue
            correction[j] = m & fill & ~nodes[j]
            break
        else:
            failed.append(j + 1)
    return (correction, base, failed)

c9 = dict(start_level=start_level, clean=clean, crosses=crosses, bridge=bridge)

def _etapa12():
    NB = PL
    def distance(a):
        if not a.any():
            return np.full(a.shape, 500, np.float32)
        return cv2.distanceTransform(np.ascontiguousarray(~a, dtype=np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)

    def signed(a):
        return np.where(a, distance(~a) - 0.5, 0.5 - distance(a))

    def stable(a, n=9):
        lab, count = nd.label(a)
        if count == 0:
            return a
        ok = np.bincount(lab.ravel()) >= n
        ok[0] = False
        for i, box in enumerate(nd.find_objects(lab)):
            if box[0].stop - box[0].start < 2:
                ok[i + 1] = False
        return ok[lab]

    def attached(changes, ref):
        lab, n = nd.label(changes)
        if not n:
            return changes
        touch = np.unique(lab[nd.binary_dilation(ref)])
        keep = np.zeros(n + 1, bool)
        keep[touch] = True
        keep[0] = False
        return keep[lab]

    def no_split(old, delmask):
        accepted = np.zeros_like(delmask)
        for j in np.flatnonzero(delmask.any((1, 2))):
            a = old[j]
            b = a & ~delmask[j]
            labels, n = nd.label(a, NB)
            if nd.label(b, NB)[1] != n or len(np.unique(labels[b])) != n:
                continue
            if (nd.binary_fill_holes(b) & ~b & delmask[j]).any():
                continue
            accepted[j] = delmask[j]
        return accepted

    def transition(q, d):
        out = np.zeros_like(q['nodes'])
        if not d['f']:
            return out
        x = np.arange(out.shape[2])
        for side, half in [('D', x < d['mid']), ('E', x >= d['mid'])]:
            top = d['sides'][side]['head'] - 1
            prev = q['ext'][top] & half
            if not prev.any():
                continue
            for step in range(1, min(9, top + 1)):
                i = top - step
                u = q['umtv'][i]
                w = q['draw'][i]
                if not u.any() or not w.any():
                    break
                near = distance(prev)
                both = u & w
                choice = both | u & (distance(w) <= max(1.0, 4.0 - step * 0.4))
                eligible = choice & half & (near <= 2.25) & ~(q['guard'][i] | q['veto'][i] | q['skin'][i] | q['seedIng'][i])
                if (eligible & both & (near == 0)).sum() < 4:
                    break
                labels, n = nd.label(eligible, NB)
                keep = np.bincount(labels[prev & both], minlength=n + 1) >= 4
                keep[0] = False
                prev = keep[labels]
                out[i] |= prev & ~(q['nodes'][i] | q['central'][i])
        return attached(stable(out), q['nodes'])

    def fusion(q, d, meta):
        new = np.zeros_like(q['nodes'])
        cut = new.copy()
        mid = d['mid']
        stop = d['stop']
        zmax = meta['pico']
        protect = q['six'] | q['pre'] | q['connector'] | q['modelCap'] | q['central'] | q['commonModels']
        if stop is None or any(('incompleta do DRAW' in s or 'Marco sacral incerto' in s for s in d['notes'])):
            return (new, cut, new.copy())
        for j in range(zmax):
            u = q['umtv'][j]
            w = q['draw'][j]
            mask = q['nodes'][j]
            if not (u.any() and w.any() and mask.any()):
                continue
            su = signed(u)
            sw = signed(w)
            for side, sl in [('D', slice(0, mid)), ('E', slice(mid, None))]:
                part = (j, slice(None), sl)
                pair = (u & w)[:, sl]
                if pair.sum() < 25:
                    continue
                if j + 1 > d['sides'][side]['hi'] and j + 1 > stop + 3:
                    c = q['com'][j]
                    if not c[:, sl].any() or not q['six'][part].any():
                        continue
                    norm = su * 0.55 + sw * 0.45 >= 0
                    extra = u & (w | norm) & (distance(c) <= 4) & (distance(q['six'][j]) <= 6)
                    new[part] = extra[:, sl]
                elif j + 1 < stop - 3 and (not d['f']) and (j + 1 > meta['organs']['pr']['end']):
                    l = q['int'][j] | q['ext'][j] | q['obt'][j]
                    if (pair & l[:, sl]).sum() < 20:
                        continue
                    mean = su * 0.45 + sw * 0.55
                    rim = l & w & ~u & (mean < 0) & (distance(~mask) <= 3.2)
                    rim &= ~q['com'][j] & (distance(q['choi'][j]) > 2) & (distance(q['central'][j]) > 1.5)
                    cut[part] = rim[:, sl]
        new &= ~(q['veto'] | q['guard'] | q['central'] | q['nodes'] | q['skin'])
        new = attached(stable(new), q['com'])
        cut = stable(no_split(q['nodes'], stable(cut & ~protect)))
        cut = no_split(q['nodes'], cut)
        if not d['f']:
            hi = meta['organs']['pr']['end']
            new[:hi] = False
            cut[:hi] = False
        return (new, cut, transition(q, d))

    def axial_contact(a, base):
        labels, n = nd.label(a, NB)
        if not n:
            return a
        ok = np.bincount(labels[nd.binary_dilation(base, NB)], minlength=n + 1) > 0
        ok[0] = False
        return ok[labels]

    def supported(a, base):
        touch = nd.maximum_filter(a | base, size=(1, 3, 3))
        near = np.zeros_like(a)
        near[1:] |= touch[:-1]
        near[:-1] |= touch[1:]
        return attached(a & near, base)

    def trim(old, remove, protected, allow):
        result = np.zeros_like(old)
        for j in np.flatnonzero(remove.any((1, 2))):
            a = old[j]
            piece = remove[j] & a & ~protected[j]
            labels, n = nd.label(a, NB)
            for tag in np.unique(labels[piece]):
                region = labels == tag
                change = piece & region
                after = region & ~change
                l, m = nd.label(after, NB)
                if m > 1:
                    counts = np.bincount(l.ravel())
                    counts[0] = 0
                    residual = after & (l != counts.argmax())
                    if (residual & (~allow[j] | protected[j])).any() or residual.sum() > 10:
                        continue
                    change |= residual
                    after &= ~residual
                if not after.any() and region.sum() > 14:
                    continue
                if (nd.binary_fill_holes(after) & change).any():
                    continue
                result[j] |= change
        return result

    def canal(q, top, cap, ok):
        x = q['nodes']
        js = np.flatnonzero(q['modelCap'].any((1, 2)))
        if not len(js):
            return
        start = js[0]
        region = q['modelCap'][start:top]
        guide = max((q['umtv'], q['draw']), key=lambda v: (v[start:top] & region).sum())
        for i in range(start - 1, max(0, start - 7), -1):
            if not (x[i].any() and x[i - 1].any() and guide[i].any()):
                break
            z = start - i
            near = x[i + 1] | cap[i + 1]
            shape = (signed(near) + signed(x[i - 1])) * 0.5
            if x[i].sum() >= 0.98 * min(near.sum(), x[i - 1].sum()):
                continue
            taper = max(0.0, 3.65 - 0.57 * z)
            proposed = guide[i] & ok[i] & (distance(x[i]) <= taper) & (shape >= -0.55)
            if not (x[i] & near).any():
                break
            candidate = axial_contact(proposed, x[i])
            budget = max(0, round((int(near.sum()) + int(x[i - 1].sum())) / 2) - int(x[i].sum()))
            if candidate.sum() > budget:
                score = nd.gaussian_filter(shape, 0.85) + 0.12 * signed(guide[i])
                idx = np.flatnonzero(candidate)
                take = idx[np.argsort(-score.ravel()[idx], kind='stable')[:budget]]
                candidate.fill(False)
                candidate.flat[take] = True
            cap[i] = axial_contact(candidate, x[i])

    def presacral(q, stop, top, mid, ok, gain, notch, tip):
        x = q['nodes']
        rows, cols = np.ogrid[:x.shape[1], :x.shape[2]]
        for j in range(stop - 1, top - 1):
            mask = x[j]
            if not mask.any():
                continue
            u, w = (q['umtv'][j], q['draw'][j])
            if not (u.any() and w.any()):
                continue
            if q['sac'][j].any() and q['pre'][j].any():
                models = u | w | q['rawDraw'][j] | q['rawU'][j]
                posterior = np.max(np.where(mask, rows, -100), axis=0)
                loc = (distance(q['pre'][j]) <= 6) & (distance(q['sac'][j]) <= 9)
                ext = models & loc & ok[j] & (rows > posterior) & (rows <= posterior + 5)
                for _ in range(5):
                    last = mask | gain[j]
                    gain[j, 1:] |= ext[1:] & last[:-1]
                closed = nd.binary_closing(mask | gain[j], nd.iterate_structure(NB, 3))
                near = (distance(q['pre'][j]) <= 4) & (distance(mask) <= 2.85)
                notch[j] = closed & models & near & ok[j] & ~gain[j]
            if q['ps'][j].any() and q['bow'][j].any():
                db = distance(q['bow'][j])
                dp = distance(q['ps'][j])
                rim = q['ext'][j] & w & ~u & ((distance(u) > 1.5) | (dp + db <= 4.5)) & (distance(q['six'][j]) > 3)
                thin = rim & (db <= 4.5) & (dp <= 8.5) & (dp + db <= 10.2)
                tip[j] = thin & ~q['com'][j] & ~q['pre'][j]

    def contorno_retal(q, stop, low, base):
        ret = q['rectRaw']
        out = np.zeros_like(ret)
        params = []
        yy, xx = np.ogrid[:ret.shape[1], :ret.shape[2]]
        for j in range(max(0, low - 1), stop - 1):
            r = ret[j]
            if r.sum() < 30:
                continue
            cy, cx = nd.center_of_mass(r)
            y, x = np.where(r)
            anterior = np.percentile(y, 1) - 3.7
            width = max(6, (np.percentile(x, 98) - np.percentile(x, 2)) / 2)
            central = base[j] & ~q['nodes'][j] & (yy >= anterior - 6) & (yy <= cy + 6)
            coords = np.where(central)[1]
            if not len(coords):
                continue
            left = cx - np.min(coords)
            right = np.max(coords) - cx
            radii = np.clip([left * 0.89, right * 0.89], width + 6, width + 16)
            end = min((d['head'] for d in q['sides'].values())) + 6
            scale = np.clip(min(end + 2 - (j + 1), j + 1 - q['topPr']) / 4, 0, 1)
            radii = np.maximum(radii - 2.25 * scale, width + 5)
            params.append((j, cy, cx, cy - anterior, *radii))
        if not params:
            return out
        params = np.asarray(params)
        for row in params:
            i = int(row[0])
            neighbors = params[np.abs(params[:, 0] - i) <= 2]
            cy, cx, ry, left, right = np.median(neighbors[:, 1:], 0) * 0.72 + row[1:] * 0.28
            rx = np.where(xx < cx, left, right)
            out[i] = ((xx - cx) / rx) ** 2 + ((yy - cy) / max(ry, 6)) ** 2 <= 1
        return out

    def base_prostata(q, pr, stop, ok, exclude, low_c, low_o):
        top, peak = (pr['end'], pr['peak'])
        start = max(peak + 1, top - 5)
        floor = max(peak - 1, top - 10, 1)
        if top - peak < 3 or (pr['start'] == 1 and top < 14):
            return
        for j in range(floor - 1, top):
            gland = q['pr'][j]
            if not gland.any():
                continue
            y, x = np.where(gland)
            cy, cx = nd.center_of_mass(gland)
            yy, xx = np.ogrid[:gland.shape[0], :gland.shape[1]]
            valid = ok[j] & ~exclude[j] & ~q['sv'][j] & ~gland
            u = q['umtv'][j] | q['rawU'][j]
            ch = q['choi14'][j] | q['choi15'][j]
            anchor = ch & u & valid
            lo = j + 1 < start
            expansion = 0.1 if j + 1 < start - 2 else 1.45 if lo else 2.1
            use = (distance(anchor) <= expansion) & u & valid
            if not lo:
                use |= q['origNodes'][j] & u & valid
            for half in (xx < cx, xx >= cx):
                if (anchor & half).sum() >= 10 or (not lo and (q['origNodes'][j] & half).sum() >= 12):
                    low_o[j] |= use & half
            if lo:
                continue
            front = np.percentile(y, 3) - max(1, min(6, j + 2 - start))
            sides = (xx < x.min() + 2) | (xx > x.max() - 2) | (yy >= cy)
            rear = np.max(y) + min(18, 8 + 2 * (j + 1 - start))
            candidate = q['origCentral'][j] & u & valid & (yy >= front) & (yy <= rear) & sides & ~low_o[j]
            low_c[j] = axial_contact(candidate, gland | low_o[j] | q['origNodes'][j])
        low_o[:] = attached(low_o, q['obt'] | low_c)
        low_c[:] = attached(low_c, q['pr'] | q['central'] | low_o)

    def inferiores(q, d, ok, turn, reach, back, inner):
        mid, stop = (d['mid'], d['stop'])
        yy, xx = np.ogrid[:ok.shape[1], :ok.shape[2]]
        for side, half in [('D', xx < mid), ('E', xx >= mid)]:
            s = d['sides'][side]
            head = s['head']
            if s['uncertain']:
                continue
            for j in range(max(0, head - 9), stop - 1):
                u = q['umtv'][j] | q['rawU'][j]
                w = q['rawDraw'][j]
                mask = q['nodes'][j]
                if not u.any() or not w.any() or (not (mask & half).any()):
                    continue
                avail = ok[j] & half
                if j + 1 >= head:
                    part = q['ext'][j] & half
                    if part.any():
                        dist = distance(part)
                        loc = (dist <= 2.25) & ((distance(u) <= 2) | (dist <= 1.45))
                        turn[j] |= axial_contact(avail & w & loc, part)
                else:
                    part = q['obt'][j] & half
                    if not part.any():
                        continue
                    cap = np.min(np.where(part)[0])
                    z = head - j - 1
                    loc = (yy <= cap + 2) & (yy >= cap - 9) & (distance(part) <= 9) & (distance(w) <= 3.25)
                    sel = (u | w & (distance(u) <= 1)) & avail & loc & ~q['seedIng'][j]
                    reach[j] |= axial_contact(sel, part)
                if stop - j - 1 <= 7:
                    part = q['int'][j] & half
                    if part.any():
                        posterior = np.max(np.where(part)[0])
                        loc = (yy >= posterior - 5) & (distance(part) <= 2.3)
                        back[j] |= axial_contact(avail & w & loc, part)
                        near = q['rectRaw'][j]
                        if near.any():
                            cy, cx = nd.center_of_mass(near)
                            inner[j] |= part & u & ~w & (yy > cy + 1) & (abs(xx - cx) < 19) & (distance(w) > 1.4)

    def compute(q, d, meta):
        orig = q['before']
        top = meta['pico']
        stop = d['stop']
        keys = 'cap tip sacFill notch peri turn reach tail lowC lowO openTrim'.split()
        out = {n: np.zeros_like(orig) for n in keys}
        if stop is None or any(('incompleta do DRAW' in s or 'Marco sacral incerto' in s for s in d['notes'])):
            return out
        blocked = q['veto'] | q['skin'] | q['guard'] | q['bone'] | q['ps'] | q['bow'] | q['rectRaw'] | q['seedIng']
        if not meta['f']:
            blocked |= q['sv'] | q['pr']
        ok = ~(orig | blocked)
        ok[top:] = False
        canal(q, top, out['cap'], ok)
        presacral(q, stop, top, d['mid'], ok, out['sacFill'], out['notch'], out['tip'])
        if not meta['f']:
            pr = meta['organs']['pr']
            q['sides'] = d['sides']
            q['topPr'] = pr['end']
            ex = contorno_retal(q, stop, pr['peak'], q['origCentral'])
            base_prostata(q, pr, stop, ok, ex, out['lowC'], out['lowO'])
            out['peri'] = ex & q['central'] & ~q['nodes']
            ok[:pr['end']] = False
            inferiores(q, d, ok, out['turn'], out['reach'], out['tail'], out['openTrim'])
        preserve = q['six'] | q['connector'] | q['modelCap'] | q['pre'] | q['commonModels']
        if not meta['f']:
            preserve |= q['pr']
        for n in ('cap', 'notch', 'sacFill', 'turn', 'reach', 'tail'):
            out[n] = supported(out[n] & ok, q['nodes'])
        for n, allow in [('tip', q['ext']), ('openTrim', q['int']), ('peri', q['central'])]:
            out[n] = trim(orig, out[n], preserve, allow)
        return out

    return distance, fusion, attached, compute

distance, fusion, attached, compute = _etapa12()

classes = ['central','com','int','ext','obt','pre','border']
def bounds(m, r):
    z, y, x = np.where(m)
    return tuple((slice(max(0, int(t.min()) - r), min(n, int(t.max()) + 1 + r)) for n, t in zip(m.shape, (z, y, x))))

def features(q):
    old = q['old']
    face = np.column_stack(np.where(old & ~nd.binary_erosion(old)))
    ix = tuple(face.T)
    vals = {}
    for name in ['bl', 'rectRaw', 'bone', 'ps', 'bow', 'sac', 'six', 'choi', 'rawU', 'rawDraw', 'pr']:
        a = q.get(name)
        if a is None or not a.any():
            vals[name] = np.full(len(face), 24.0)
            continue
        b = np.column_stack(np.where(a & ~nd.binary_erosion(a)))
        v = cKDTree(b).query(face, distance_upper_bound=16)[0]
        vals[name] = np.minimum(16, v) * np.where(a[ix], -1.5, 1.5)
    roi = bounds(old, 6)
    p = tuple((face.T[i] - sl.start for i, sl in enumerate(roi)))
    for name in classes + ['pr', 'sv', 'rawU', 'rawDraw', 'six', 'choi', 'old', 'guard', 'bl', 'bow', 'ps', 'veto']:
        vals['fr_' + name] = nd.uniform_filter(q[name][roi].astype('f'), size=7, mode='constant')[p] if name in q else np.zeros(len(face))
    for name in ['rectRaw', 'bl', 'old']:
        v = nd.gaussian_filter(q[name][roi].astype('f'), sigma=1.6, truncate=3)
        for ax in range(3):
            g = np.gradient(v, axis=ax)[p]
            vals[name + '_grad' + str(ax)] = g if ax != 2 else abs(g)
    return (face, np.column_stack(list(vals.values())).astype('f'), list(vals.keys()))

def evaluate(x, trees):
    out = np.zeros(len(x))
    for tree in trees:
        left, right, feat, lim, value = [np.array(a) for a in tree]
        pos = np.zeros(len(x), 'i')
        while True:
            i = np.where(left[pos] != -1)[0]
            if not len(i):
                break
            t = pos[i]
            pos[i] = np.where(x[i, feat[t]] <= lim[t], left[t], right[t])
        out += value[pos]
    return out / len(trees)

def connected(src, mask):
    lab, n = nd.label(mask, NB)
    good = np.zeros(n + 1, bool)
    good[lab[nd.binary_dilation(src, NB)]] = True
    good[0] = False
    return good[lab]

def deformation(q, face, delta):
    a = q['old']
    roi = bounds(a, 7)
    sub = a[roi]
    p = tuple((face.T[i] - sl.start for i, sl in enumerate(roi)))
    values = np.zeros(sub.shape, 'f')
    values[p] = delta
    support = np.zeros_like(values)
    support[p] = 1

    def ga(v):
        return nd.gaussian_filter(v, 1.35, mode='constant', truncate=3.5)
    field = ga(values) / np.maximum(ga(support), 0.0001)
    dist, ix = nd.distance_transform_edt(support == 0, return_indices=True)
    signed = np.where(sub, -dist - 0.5, dist - 0.5) * 1.5
    shift = field[tuple(ix)]
    changed = (signed <= np.clip(shift, -4.5, 4.5)) ^ sub
    plus = np.zeros_like(a)
    minus = plus.copy()
    plus[roi] = changed & ~sub
    minus[roi] = changed & sub
    veto = q['guard'] | q['veto'] | q['ps'] | q['bow'] | q['bone'] | q['hip'] | q['skin'] | q['rectRaw'] | q['bl'] | q['ing']
    protected = q['six'] | q['connector'] | q['modelCap'] | q['commonModels'] | q['border']
    if 'pr' in q:
        veto |= q['sv'] | q['pr']
        protected |= q['pr']
    valid = q['nodes'] | q['central']
    region = np.flatnonzero(valid.any((1, 2)))
    if not len(region):
        return (np.zeros_like(a), np.zeros_like(a))
    plus[:region[0]] = False
    plus[region[-1] + 1:] = False
    plus &= ~veto & nd.binary_dilation(q['rawU'] | q['rawDraw'] | q['choi'], NB)
    minus &= valid & ~protected

    def regular(g):
        lab, n = nd.label(g, NB)
        accept = np.array([False] + [box[0].stop - box[0].start >= 2 for box in nd.find_objects(lab)])
        return accept[lab] & (np.bincount(lab.ravel()) >= 6)[lab]
    minus = regular(minus)
    if minus.any():
        minus = connected(~a, minus)
        lab, n = nd.label(a, NB)
        eroded = a & ~minus
        L, nb = nd.label(eroded, NB)
        if nb != n or len(np.unique(lab[eroded])) != n:
            working = np.pad(a, 1)
            indices = np.column_stack(np.where(minus))
            layers = dist[minus[roi]]
            for z, y, x in indices[np.argsort(layers, kind='stable')]:
                box = working[z:z + 3, y:y + 3, x:x + 3]
                box[1, 1, 1] = False
                if nd.label(box, NB)[1] != 1:
                    box[1, 1, 1] = True
            stay = working[1:-1, 1:-1, 1:-1] & minus
            minus &= ~nd.binary_dilation(stay, NB)
            minus = connected(~a, minus)
            survivors = a & ~minus
            if nd.label(survivors, NB)[1] != n or len(np.unique(lab[survivors])) != n:
                minus.fill(False)
    plus = connected(a & ~minus, regular(plus))
    return (plus, minus)

def distribute(q, plus, minus):
    parts = {k: q[k] & ~minus for k in classes}
    if plus.any():
        coords = np.column_stack(np.where(plus))
        roi = bounds(q['old'], 6)
        initial = np.zeros(q['old'][roi].shape, 'u1')
        for j, k in enumerate(classes[:-1], 1):
            initial[parts[k][roi]] = j
        seeds = np.column_stack(np.where((initial > 0) & ~nd.binary_erosion(initial > 0)))
        d, i = cKDTree(seeds).query(coords - np.array([s.start for s in roi]))
        chosen = initial[tuple(seeds[i].T)]
        for j, k in enumerate(classes[:-1], 1):
            add = np.zeros_like(plus)
            add[tuple(coords[chosen == j].T)] = True
            parts[k] |= connected(parts[k], add)
    masks = {**parts}
    masks['nodes'] = np.logical_or.reduce([parts[t] for t in classes[1:]])
    masks['central'] &= ~masks['nodes']
    masks['union'] = masks['nodes'] | masks['central'] | q.get('pr', False)
    return masks

def calcular(q, f, x, names, modelo):
    assert names == modelo['features']
    pred = evaluate(x, modelo['trees'])
    plus, minus = deformation(q, f, pred)
    out = distribute(q, plus, minus)
    final = out['union']
    old = q['old']
    assert not (final & ~old & ~plus).any()
    assert not (old & ~final & ~minus).any()
    assert not (old & ~final & (q['six'] | q['commonModels'] | q['modelCap'] | q['connector'] | q.get('pr', False))).any()
    assert not (final & ~old & (q['veto'] | q['guard'] | q['skin'] | q['bl'] | q['bone'] | q['rectRaw'] | q['ps'] | q['bow'] | q['ing'])).any()
    assert not (out['central'] & out['nodes']).any()
    assert nd.label(final, NB)[1] <= nd.label(old, NB)[1]
    if 'pr' in q:
        assert not (q['pr'] & ~final).any() and (not (q['sv'] & final).any())
    return out

def proximidade(a, mm):
    return distance(a) * 1.5 <= mm

def persistente(a, minimo=3):
    labels, n = nd.label(a, NB)
    ok = np.array([False] + [box[0].stop - box[0].start >= minimo for box in nd.find_objects(labels)])
    return ok[labels]

def preservar(base, retirada):
    if not retirada.any():
        return retirada
    lbl, n = nd.label(base, NB)
    final = base & ~retirada
    if nd.label(final, NB)[1] == n and len(np.unique(lbl[final])) == n:
        return retirada
    keep = np.pad(base, 1)
    for z, y, x in zip(*np.where(retirada)):
        area = keep[z:z + 3, y:y + 3, x:x + 3]
        area[1, 1, 1] = False
        if nd.label(area, NB)[1] != 1:
            area[1, 1, 1] = True
    stay = retirada & keep[1:-1, 1:-1, 1:-1]
    ret = retirada & ~nd.binary_dilation(stay, NB)
    final = base & ~ret
    if nd.label(final, NB)[1] != n or len(np.unique(lbl[final])) != n:
        return np.zeros_like(ret)
    return ret

def alcas(q):
    base = q['nodes']
    lateral = q['ext'] | q['int'] | q['obt']
    protege = q['six'] | q['connector'] | q['pre'] | q['com'] | q['modelCap'] | q['commonModels'] | q['border'] | q['rawU'] | q['umtv'] | q['choi']
    candidato = base & lateral & q['rawDraw'] & ~protege
    tecido = q['bow'] | q['small'] | q['colon']
    faixa = np.zeros_like(base)
    for j in np.flatnonzero(candidato.any((1, 2))):
        b = candidato[j]
        if not tecido[j].any():
            continue
        proximo = proximidade(tecido[j], 9)
        junto = proximidade(tecido[j], 3)
        bolsa = proximidade(q['bag'][j], 1.5)
        borda = proximidade(~base[j], 7.5)
        prop = b & proximo & bolsa & borda
        seed = prop & junto & q['bag'][j] & nd.binary_dilation(~base[j], np.ones((3, 3)))
        if seed.any():
            labels, n = nd.label(prop, np.ones((3, 3)))
            ok = np.bincount(labels[seed], minlength=n + 1) >= 1
            ok[0] = False
            faixa[j] = ok[labels]
    keep = persistente(faixa)
    keep &= nd.uniform_filter(keep.astype('f'), size=(3, 3, 3), mode='constant') >= 0.14
    return preservar(base, persistente(keep))

def sacral(q):
    basal = q['pre']
    old = q['nodes'] | q['central']
    ganho = np.zeros_like(basal)
    js = np.flatnonzero(basal.any((1, 2)))
    if not len(js):
        return ganho
    stop = js[0]
    veto = old | q['veto'] | q['guard'] | q['rectRaw'] | q['bl'] | q['bow'] | q['ps'] | q['skin'] | q['bone'] | q.get('pr', False) | q.get('sv', False) | q.get('utCB', False)
    if len(js) < 3:
        return ganho
    parcial = basal[stop].sum() < basal[stop + 1].sum() / 3
    if not parcial:
        return ganho
    stop += 1
    start = max(0, stop - 6)
    if start == stop:
        return ganho
    suporte = np.zeros_like(basal[start:stop])
    anterior = basal[stop]
    for j in range(stop - 1, start - 1, -1):
        if not q['sac'][j].any() or not q['choi16'][j].any():
            break
        acordo = q['rawU'][j] & q['rawDraw'][j]
        guia = proximidade(q['choi16'][j], 6)
        corredor = proximidade(anterior, 6) & (guia | proximidade(q['sac'][j], 10.5) | proximidade(anterior, 1.5))
        suporte[j - start] = corredor & acordo & ~veto[j]
        if not suporte[j - start].any():
            break
        anterior = suporte[j - start]
    lab, n = nd.label(suporte, NB)
    contato = np.bincount(lab[-1][basal[stop]], minlength=n + 1)
    apoio = np.bincount(lab[q['choi16'][start:stop]], minlength=n + 1)
    use = (contato >= 5) & (apoio >= 10)
    use[0] = False
    ganho[start:stop] = persistente(use[lab], 3)
    return ganho

def compor(q, perfil, histerectomia=False):
    if perfil not in ('pro', 'gyn'):
        raise ValueError('Perfil ausente')
    if perfil == 'pro' and histerectomia:
        raise ValueError('Perfil inconsistente')
    if any((a.dtype != bool or a.shape != q['nodes'].shape for a in q.values())):
        raise ValueError('Grade ou tipo')
    gl = q['pr'] | q['sv'] if perfil == 'pro' else np.zeros_like(q['nodes']) if histerectomia else q['utCB']
    cair = alcas(q)
    extra = sacral(q)
    pelve = q['nodes'] & ~cair | extra | q['central']
    return {'prim14': gl, 'corte14': cair, 'ponte14': extra, 'pelve14': pelve, 'total14': pelve | gl}

def ativos(a):
    return np.flatnonzero(a.any((1, 2)))

def filtrar(a, s):
    return nd.gaussian_filter(a.astype('f'), s, mode='nearest', truncate=3)

def ligado(a, b, minz=1):
    if not a.any():
        return a
    l, n = nd.label(a, NB)
    ok = np.bincount(l[b], minlength=n + 1) > 0
    ok[0] = False
    if minz > 1:
        for i, box in enumerate(nd.find_objects(l), 1):
            if box[0].stop - box[0].start < minz:
                ok[i] = False
    return ok[l]

def parede(q, tc, musculo, end):
    shape = q['nodes'].shape
    zlim = ativos(q['fem'])
    if not zlim.size:
        return np.zeros(shape, bool)
    hi = min(end, zlim[-1] + 5)
    osso = q['hip'][:hi]
    ant = np.zeros_like(osso)
    interno = np.zeros_like(osso)
    xx = np.arange(shape[-1])[None, :]
    for j in ativos(osso):
        x = np.where(osso[j])[1]
        mid = (x.min() + x.max()) / 2
        for lado in [1, -1]:
            dist = (xx - mid) * lado
            s = osso[j] & (dist > 10)
            if not s.any():
                continue
            di, ind = nd.distance_transform_edt(~s, return_indices=True)
            faixa = (di <= 10) & (dist >= 13) & ((ind[1] - xx) * lado >= 0)
            interno[j] |= faixa
            ant[j] |= faixa & (di <= 3.5)
    tc0 = tc[:hi]
    t = filtrar(np.clip(tc0, -90, 110), (0.72, 0.85, 0.85))
    tecido = musculo[:hi] & ~osso & (t > -10) & (t < 135)
    a = filtrar(tecido, (1.05, 0.95, 0.95))
    parede_tc = interno & (t >= 14) & (t < 89) & (tc0 < 138) & (tc0 > -32)
    junto = nd.maximum_filter(ant, size=(3, 7, 7))
    candidato = (a >= 0.42) & interno | parede_tc & junto
    seed = interno & (a > 0.53) & junto
    bruto = ligado(candidato, seed, 3)
    smooth = filtrar(bruto, (1.15, 1.1, 1.1)) >= 0.39
    ret = np.zeros(shape, bool)
    ret[:hi] = ligado((smooth | interno & tecido & (a > 0.65) | parede_tc & bruto & ant) & ~osso, seed, 3)
    return ret

def conexao_apenas(a, ancora):
    return ligado(a, a & ancora)

def arredondar(mask, sup, libre, low, high):
    curva = np.zeros_like(mask)
    for j in range(low, high):
        fatia = mask[j]
        if not fatia.any():
            continue
        l, n = nd.label(fatia, PL)
        for i, box in enumerate(nd.find_objects(l), 1):
            sl = tuple((slice(max(0, s.start - 10), min(d, s.stop + 10)) for d, s in zip(fatia.shape, box)))
            part = l[sl] == i
            if part.sum() < 15:
                continue
            b = nd.distance_transform_edt(~part) <= 7
            closed = nd.distance_transform_edt(np.pad(b, 1))[1:-1, 1:-1] > 7
            curva[j][sl] |= closed & ~part
        if n > 1:
            hit = np.zeros_like(fatia, 'u1')
            for i in range(1, n + 1):
                hit += nd.binary_dilation(l == i, PL, iterations=2)
            curva[j] &= hit < 2
    return curva & sup & libre & ~mask

def processar(q, tc, musculo, end, perfil):
    if perfil not in ('gyn', 'pro'):
        raise ValueError('Perfil')
    base = q['pelve14']
    old = q['total14']
    org = q['prim14']
    u = q['umtvOrig']
    assert np.array_equal(u, q['rawU']) and np.array_equal(old, base | org)
    assert base.shape == tc.shape == musculo.shape and end <= len(base)
    low = int(ativos(u)[0] if perfil == 'gyn' else ativos(base)[0])
    high = min(len(base), max(ativos(q['central'])[-1] + 4, ativos(q['pre'])[0] + 6 if q['pre'].any() else 0))
    z = np.arange(len(base))[:, None, None]
    zona = (z >= low) & (z < high)
    wall = parede(q, tc, musculo, end)
    prot = q['six'] | q['connector']
    hard = q['bow'] | q['guard'] | q['rectRaw'] | q['ps'] | q['bone'] | q['hip'] | q['skin'] | q['bl'] & ~q['vShell'] | q['veto']
    livre = zona & ~(hard | wall | org)
    ext = np.zeros_like(base)
    if perfil == 'gyn':
        limite = ativos(q['central'])[0]
        if limite > low:
            oferta = u & livre & (z < limite + 3)
            ext = ligado(oferta | old, old) & oferta & ~old
            ext[limite:] = ext[limite:] & nd.binary_dilation(base[limite:], NB, iterations=3)
    veto_musculo = wall & ~prot
    inicial = (base | ext) & ~veto_musculo
    bruto = inicial | org
    votos = u.astype('u1') + q['rawDraw'] + q['choi']
    suporte = votos >= 1
    fill = arredondar(bruto, suporte, livre, low, high)
    tail = zona & (z <= ativos(q['central'])[0] + 6)
    pre = nd.binary_dilation(q['pre'][low:high], NB, iterations=4)
    costa = np.zeros_like(base)
    costa[low:high] = pre
    aux = filtrar(bruto[:high], (1.5, 3.2, 3.2))
    lado = nd.maximum_filter(wall[:high], size=(3, 15, 15))
    fill[:high] |= livre[:high] & ~bruto[:high] & u[:high] & (tail[:high] & ((aux > 0.19) | lado & (aux > 0.055)) | costa[:high] & q['rawDraw'][:high] & (aux > 0.23))
    fill &= ~q['corte14'] | (votos >= 2)
    arr = bruto | fill
    sm = filtrar(arr[:high], (1.15, 1.65, 1.65))
    consenso = filtrar((votos[:high] >= 2) & ~hard[:high], (1.15, 1.0, 1.0))
    apoio = filtrar((votos[:high] > 0) & ~hard[:high], (1.15, 1.0, 1.0))
    sm = 0.84 * sm + 0.08 * consenso + 0.08 * apoio
    sol = inicial.copy()
    rem = (sm < 0.44) & ~prot[:high] & ~org[:high]
    rem &= ~(q['commonModels'][:high] & (sm > 0.32))
    sol[:high] &= ~(rem & zona[:high])
    sol[:high] |= (sm >= 0.47) & suporte[:high] & livre[:high] & (~q['corte14'][:high] | (votos[:high] >= 2))
    sol = sol & ~veto_musculo | base & prot
    sol &= z >= low
    if perfil == 'gyn' and (not (sol[low] | org[low]).any()):
        sol[low] |= ext[low] | inicial[low]
    sol &= conexao_apenas(sol | org, old)
    final = sol | org
    ganho = final & ~old
    assert not (ganho & ~suporte).any()
    return dict(final=final, pelve15=sol, parede=wall, retMus=wall & base & ~final, mais15=ganho, menos15=old & ~final, cauda=ext & final, curva=fill & ganho, viaUMTV=ganho & u, viaDRAW=ganho & q['rawDraw'], viaChoi=ganho & q['choi'], acordo15=ganho & (votos >= 2))

def limpar(q, a):
    old = q['total14']
    new = a['final']
    prot = q['six'] | q['connector'] | q['prim14']
    lo = np.flatnonzero(q['rawU'].any((1, 2)))[0]
    a['limite15'] = a.get('limite15', np.zeros_like(old))
    if 'pr' not in q and (not new[lo].any()):
        ok = old & q['rawU'] & ~(q['veto'] | q['guard'] | q['rectRaw'] | q['bow'] | q['bone'] | q['ps'] | q['bl'])
        cadeia = [ok[lo]]
        for j in range(lo + 1, min(len(new), lo + 4)):
            cadeia.append(nd.binary_dilation(cadeia[-1], np.ones((3, 3))) & ok[j])
            encontro = cadeia[-1] & new[j]
            if not encontro.any():
                continue
            for z in range(j - 1, lo - 1, -1):
                encontro = nd.binary_dilation(encontro, np.ones((3, 3))) & cadeia[z - lo]
                a['limite15'][z] = encontro & ~new[z]
            break
        new |= a['limite15']
        a['pelve15'] |= a['limite15']
        a['retMus'] &= ~a['limite15']
    prot = prot | a['limite15']
    l, n = nd.label(new, NB)
    l0, n0 = nd.label(old, NB)
    sizes = np.bincount(l.ravel())
    rec = a.get('residuo', np.zeros_like(old)).copy()
    plano = np.ones((3, 3), bool)
    for j in np.flatnonzero(a['retMus'].any((1, 2))):
        la, nax = nd.label(new[j], plano)
        if nax < 2:
            continue
        lo0, _ = nd.label(old[j], plano)
        conta = np.bincount(lo0.ravel())
        conta[0] = 0
        for i in np.flatnonzero(np.bincount(la.ravel()) <= 12):
            if not i:
                continue
            reg = la == i
            if (reg & prot[j]).any() or not (conta[lo0[reg]] >= 60).any():
                continue
            if not (nd.binary_dilation(reg, plano, iterations=2) & a['retMus'][j]).any():
                continue
            rec[j] |= reg
    if rec.any() and nd.label(new & ~rec, NB)[1] > n:
        rec = a.get('residuo', np.zeros_like(old)).copy()
    for i in range(1, n + 1):
        if sizes[i] * 0.003375 >= 0.5:
            continue
        part = l == i
        if (part & prot).any():
            continue
        orig = np.unique(l0[part & old])
        if not len(orig):
            continue
        if all(((new & (l0 == j) & ~part & (sizes[l] > sizes[i])).any() for j in orig)):
            rec |= part
    a['residuo'] = rec
    a['pelve15'] &= ~rec
    new &= ~rec
    a['menos15'] = old & ~new
    for key in 'mais15 viaUMTV viaDRAW viaChoi acordo15 curva cauda'.split():
        a[key] &= new
    a['sobre15'] = a['parede'] & new
    assert not (a['sobre15'] & ~prot).any()

    def apoio(x):
        b = np.zeros_like(x)
        for dy, dx in [(1, 0), (0, 1), (-1, 0), (0, -1)]:
            here = (slice(None), slice(max(0, -dy), x.shape[1] - max(0, dy)), slice(max(0, -dx), x.shape[2] - max(0, dx)))
            there = (slice(None), slice(max(0, dy), x.shape[1] - max(0, -dy)), slice(max(0, dx), x.shape[2] - max(0, -dx)))
            b[here] |= new[here] & ~new[there] & x[here] & ~x[there]
        return b & ~q['prim14']
    b = [apoio(q[k]) for k in ['rawU', 'rawDraw', 'choi']]
    a['bMulti'] = b[0] & b[1] | b[0] & b[2] | b[1] & b[2]
    for name, data in zip(['bUMTV', 'bDRAW', 'bChoi'], b):
        a[name] = data & ~a['bMulti']

def distribuir(q, r):
    nomes = ['central', 'ext', 'int', 'com', 'pre', 'obt', 'border']
    id0 = np.zeros(q['nodes'].shape, 'u1')
    for i, n in enumerate(nomes, 1):
        id0[q[n]] = i
    assert np.array_equal(id0 > 0, q['pelve14'])
    id0[~r['pelve15']] = 0
    id0[r['cauda']] = 1
    vazio = (id0 == 0) & r['pelve15']
    if vazio.any():
        pts = np.column_stack(np.where(vazio))
        face = np.column_stack(np.where((id0 > 0) & ~nd.binary_erosion(id0 > 0)))
        idx = cKDTree(face).query(pts)[1]
        id0[tuple(pts.T)] = id0[tuple(face[idx].T)]
    for i, n in enumerate(nomes, 1):
        r[n] = id0 == i
    r['nodes'] = id0 > 1
    assert np.array_equal(r['nodes'] | r['central'], r['pelve15'])
    assert np.array_equal(r['nodes'], np.logical_or.reduce([r[n] for n in nomes[1:]]))

def reforcar(q, r, musculo):
    original = r['final']
    zona = q['rawU'] & q['rawDraw'] | q['choi'] & (q['rawU'] | q['rawDraw'])
    livre = ~(q['bow'] | q['guard'] | q['rectRaw'] | q['bl'] | q['ps'] | q['bone'] | q['hip'] | q['veto'] | q['skin'] | original)
    adj = nd.binary_dilation(r['pelve15'], NB, iterations=2)
    sup = filtrar(zona, (1.2, 1.0, 1.0))
    limite = filtrar(musculo, (0.85, 0.85, 0.85))
    tecido = filtrar(r['parede'], (1.0, 0.95, 0.95))
    apoio = (sup >= 0.32) & zona
    apoio |= q['rawU'] & (filtrar(q['rawU'], (1.2, 1.0, 1.0)) > 0.53) & (limite < 0.28)
    lateral = r['retMus'] & adj & apoio & livre & (limite < 0.54) & (tecido < 0.87) & ~musculo
    borda = q['corte14'] & adj & livre & ~r['parede'] & q['rawDraw'] & nd.maximum_filter(q['rawU'] | q['choi'], size=(3, 5, 5))
    borda &= filtrar(q['rawDraw'], (0.95, 1.2, 1.2)) > 0.48
    borda &= nd.binary_dilation(r['pelve15'], NB) & ~nd.binary_dilation(q['bow'])
    centro = nd.binary_dilation(r['central'], NB, iterations=2) & livre & ~r['parede'] & q['rawU'] & ~q['corte14']
    centro &= filtrar(r['central'], (1.3, 1.4, 1.4)) > 0.28
    if r['central'].any():
        centro[:ativos(r['central'])[0]] = False
        centro[ativos(r['central'])[-1] + 1:] = False
    else:
        centro.fill(False)
    reg = filtrar(original | lateral | borda | centro, (0.95, 1.12, 1.12))
    ganho = ligado(lateral | borda | centro | original & adj, original) & ~original
    ganho &= reg > 0.35
    ganho = ligado(ganho | original, original) & ~original
    assert not (ganho & ~livre).any()
    return ganho

def nivel(m, ultimo=True):
    return int(ativos(big(m))[-1 if ultimo else 0]) + 1 if m.any() else 0

def segmentar(q, org, f):
    u, w = (q['rawU'], q['rawDraw'])
    z, y, x = np.ogrid[1:len(u) + 1, :u.shape[1], :u.shape[2]]
    mid = int(np.rint(np.median(np.where(q['sac'])[2])))
    marc = org['vertebrae_L4']
    l5 = org['vertebrae_L5']
    l4 = nivel(marc, False)
    c5 = nivel(l5)
    fork = min(nivel(org['iliac_artery_left']), nivel(org['iliac_artery_right']))
    if not fork:
        raise ValueError('Verificar ilíacas')
    topo = int(np.rint((l4 + c5) * 0.5)) if c5 and l4 and (abs(c5 - l4) < 12) else fork
    topo = min(topo, fork + 2, len(u))
    q['skin'] = np.zeros_like(u)
    q['guard'] = expand(q['rectRaw'], 5)
    q['vShell'] = np.zeros_like(u)
    q['veto'] = q['guard'] | q['ps'] | q['bone'] | q['bow'] | q['bl']
    if f:
        q['veto'] |= q['cbBl'] | q['drawBl']
    else:
        q['veto'] |= q['sv'] | q['pr']
    q['seedIng'] = q['ing']
    q['veto'] |= q['ing']
    clear = ~q['veto']
    q.update(umtv=u & clear, draw=w & clear)
    d = dict(f=f, mid=mid, sides={}, s=int(np.median(np.where(q['sac'])[0])) + 1, notes=[], top=topo)
    try:
        top, t = c9['start_level'](d, [q['draw'], q['umtv']], dict(z=fork, conf=True))
    except ValueError:
        d['notes'].append('Início bilateral incerto')
        d['s'] = max(4, d['s'] - 16)
        top, t = c9['start_level'](d, [q['draw'], q['umtv']], dict(z=fork, conf=True))
    d.update(fork=fork, l4=l4, l5=c5, start=top, ref=['DRAW', 'UMTV'][t])
    q['modelCap'] = (q['draw'] if t == 0 else q['umtv']) & (z <= top) & (z > top - 3)

    def crossings(k):
        return [n for n in range(max(1, d['s'] - 19), min(d['s'] + 18, top)) if c9['crosses'](k[n - 1], mid)]
    eligible = crossings(q['umtv'])
    prec = ativos(q['choi16'])
    guia = int(prec[0]) + 1 if len(prec) else d['s']
    seq = [n for n in eligible if n + 1 in eligible and n + 2 in eligible]
    stop = min(seq, key=lambda h: abs(h - guia)) if seq else int(np.clip(guia, d['s'] - 9, d['s'] + 9))
    if not seq:
        d['notes'].append('Marco sacral incerto.')
    d.update(stop=stop, usStop=stop)
    six = np.zeros_like(u)
    lower = six.copy()
    high = lower.copy()
    com = high.copy()
    for side, name, half, ca, ex in [('D', 'right', x < mid, 'choi9', 'choi11'), ('E', 'left', x >= mid, 'choi8', 'choi10')]:
        head = nivel(org['femur_' + name])
        hi = nivel(q[ex])
        if not stop < hi < top:
            hi = nivel(q[ca], False)
        if not stop < hi < top:
            hi = int((top + stop) * 0.5)
        if not head or head >= top:
            raise ValueError('Limite femoral')
        d['sides'][side] = dict(head=head, hi=hi, uncertain=False)
        vessels = c9['clean'](org['iliac_artery_' + name]) | c9['clean'](org['iliac_vena_' + name])
        area = (z >= head) & (z <= top)
        six |= expand(vessels & area, 6) & area
        high |= area & half
        com |= (z > hi) & half
        lower |= (z < head) & half
    q['six'] = six & clear
    pair = q['umtv'] & q['draw']
    q['commonModels'] = pair & (z <= top)
    su = filtrar(u, (1, 1.6, 1.6))
    sw = filtrar(w, (1, 1.6, 1.6))
    sc = filtrar(q['choi'], (1, 1.8, 1.8))
    amt = np.clip((z - stop + 8) / 18, 0, 1).astype('f')
    score = (0.58 - 0.14 * amt) * su + (0.3 + 0.14 * amt) * sw + 0.12 * sc
    near = nd.maximum_filter(q['choi'] | six, size=(3, 11, 11))
    inside = (u | w) & (score >= 0.45)
    inside |= pair | q['choi'] & (u | w) & (score > 0.26) | (z >= stop) & near & w & (sw > 0.59)
    base = (inside | (z < stop) & u | q['modelCap'] | six) & clear & (z <= top)
    origem = ligado(base, q['six'] | q['modelCap'] | pair, 2)
    base = origem | q['six'] | q['modelCap']
    lateral = q['choi10'] | q['choi11'] | q['choi12'] | q['choi13'] | q['choi14'] | q['choi15']
    axial = filtrar(lateral, (1.1, 2.0, 2.0)) > 0.23
    cent = (z < stop) & u & ~(six | axial) & (abs(x - mid) < np.clip(12 + (stop - z) * 0.38, 12, 26))
    cent |= (z < stop) & u & ~near & ~six & ~lateral & lower
    q['central'] = base & cent
    q['nodes'] = base & ~cent
    q['connector'], _, failed = c9['bridge'](d, q, q['nodes'], top)
    q['nodes'] |= q['connector']
    q['central'] &= ~q['nodes']
    d['falhas'] = failed
    from scipy.spatial import cKDTree
    names = ['com', 'ext', 'int', 'obt', 'pre']
    labels = np.zeros(u.shape, 'u1')
    for i, n in enumerate(names):
        for j in [8 + i * 2, 9 + i * 2] if i < 4 else [16]:
            labels[q['choi' + str(j)]] = i + 1
    pts = np.column_stack(np.where(labels))
    if not len(pts):
        raise ValueError('Sem guia Choi')
    vox = np.column_stack(np.where(q['nodes']))
    val = labels[tuple(pts[cKDTree(pts).query(vox)[1]].T)]
    assign = np.zeros_like(labels)
    assign[tuple(vox.T)] = val
    nodes = q['nodes']
    assign[nodes & com] = 1
    assign[nodes & ~com & (assign == 1)] = 3
    assign[nodes & (assign == 5) & (z < stop)] = 3
    assign[nodes & lower & (assign == 2)] = 4
    assign[nodes & (q['choi16'] & (z >= stop) | q['connector'])] = 5
    for i, n in enumerate(names):
        q[n] = assign == i + 1
    q['border'] = np.zeros_like(u)
    q['origCentral'] = q['central'].copy()
    q['origNodes'] = q['nodes'].copy()
    meta = dict(f=f, pico=top)
    if not f:
        p = q['pr']
        end = nivel(p)
        meta['organs'] = dict(pr=dict(start=nivel(p, False), peak=peak(p), end=end))
        for n in names + ['nodes', 'central', 'six', 'modelCap', 'commonModels', 'connector']:
            q[n][:end] = False
        d['pr'] = end
    ganho, perda, trans = fusion(q, d, meta)
    for n in names:
        q[n] &= ~perda
    q['com'] |= ganho
    q['ext'] |= trans & clear & ~lower
    q['nodes'] = np.logical_or.reduce([q[n] for n in names])
    q['central'] &= ~q['nodes']
    q['before'] = q['nodes'] | q['central'] | q.get('pr', False)
    a = compute(q.copy(), d, meta)
    drop = a['tip'] | a['openTrim'] | a['peri']
    keep = attached(np.logical_or.reduce([a[n] for n in ('cap', 'sacFill', 'notch', 'reach', 'tail', 'turn', 'lowC', 'lowO')]), q['before'] & ~drop)
    for n, adds in dict(com=['cap'], pre=['sacFill', 'notch'], ext=['turn'], int=['tail'], obt=['reach', 'lowO'], central=['lowC']).items():
        q[n] &= ~drop
        for add in adds:
            q[n] |= a[add] & keep
    q['nodes'] = np.logical_or.reduce([q[n] for n in names])
    q['central'] &= ~q['nodes']
    if not f:
        for n in names + ['nodes', 'central']:
            q[n][:end] = False
    q['old'] = q['nodes'] | q['central'] | q.get('pr', False)
    assert q['central'].any()
    mod = arvores()
    delta = calcular(q, *features(q), mod)
    for n in [*names, 'central', 'nodes']:
        q[n] = delta[n] & clear & (z <= top)
    if not f:
        for n in names + ['nodes', 'central']:
            q[n][:end] = False
    d['deform'] = int((q['old'] ^ delta['union']).sum())
    return d

def volume(q, ct, org, f, mus):
    d = segmentar(q, org, f)
    perfil = 'gyn' if f else 'pro'
    base = dict(q, utCB=np.zeros_like(q['utCB'])) if f else q
    q.update(compor(base, perfil))
    q['nodes'] = q['nodes'] & ~q['corte14'] | q['ponte14']
    for n in ['com', 'int', 'obt', 'ext', 'pre']:
        q[n] &= q['nodes']
    q['pre'] |= q['ponte14']
    muscle = mus['mascara']
    r = processar(q, ct, muscle, mus['end'], perfil)
    limpar(q, r)
    distribuir(q, r)
    gain = reforcar(q, r, muscle)
    if not f:
        gain[:d['pr']] = False
    gain[d['start']:] = False
    r['pelve15'] |= gain
    r['final'] |= gain
    distribuir(q, r)
    final = r['final']
    assert not (r['pelve15'] & q['veto']).any()
    assert np.array_equal(final, r['central'] | r['nodes'] | q['prim14'])
    assert np.array_equal(r['nodes'], np.logical_or.reduce([r[n] for n in ['com', 'int', 'ext', 'obt', 'pre', 'border']]))
    assert not (q['six'] & ~final).any() and (not final[d['start']:].any())
    assert not (gain & ~(q['rawDraw'] | q['rawU'] | q['choi'])).any()
    if not f:
        assert np.array_equal(final[:d['pr']], (q['pr'] | q['sv'])[:d['pr']])
    else:
        assert not (final & (q['bl'] | q['bow'] | q['rectRaw'] | q['bone'] | q['ps'])).any()
    for n in 'nodes central com int obt ext pre parede'.split():
        q[n] = r[n]
    q.update(recuperada=gain, musculo=muscle, antes=final & ~gain)
    q[perfil] = final
    return d

def _etapa17():
    def shared(labels, a, b):
        return bool((set(np.unique(labels[a])) & set(np.unique(labels[b]))) - {0})

    def path(area, start, end, scores):
        ys, xs = np.where(start | end | area)
        if not len(xs):
            return None
        y0, x0 = (int(ys.min()), int(xs.min()))
        box = np.s_[y0:ys.max() + 1, x0:xs.max() + 1]
        a = area[box]
        s = start[box]
        e = end[box]
        score = scores[box]
        possible = nd.label(a | s | e, pl)[0]
        if not shared(possible, s, e):
            return None
        src = np.column_stack(np.where(s & nd.binary_dilation(a | e, pl)))
        heap = [(0.0, int(y), int(x)) for y, x in src]
        heapq.heapify(heap)
        dist = np.full(a.shape, np.inf)
        dist[s] = 0
        parent = {}
        h, w = dist.shape
        while heap:
            d, y, x = heapq.heappop(heap)
            if d != dist[y, x]:
                continue
            if e[y, x]:
                out = np.zeros_like(area)
                while (y, x) in parent:
                    out[y + y0, x + x0] = True
                    y, x = parent[y, x]
                return out & ~(start | end)
            for v, u, m in ((1, 0, 1), (0, 1, 1), (-1, 0, 1), (0, -1, 1), (1, 1, 1.414), (-1, 1, 1.414), (1, -1, 1.414), (-1, -1, 1.414)):
                j, i = (y + v, x + u)
                if not (0 <= j < h and 0 <= i < w and (a[j, i] or e[j, i])):
                    continue
                ndist = d + float(score[j, i]) * m
                if ndist < dist[j, i]:
                    parent[j, i] = (y, x)
                    dist[j, i] = ndist
                    heapq.heappush(heap, (ndist, j, i))
        return None

    def pair(s, mid, width):
        l, n = nd.label(s, pl)
        size = np.bincount(l.ravel())
        if not n:
            return

        def side(roi):
            cnt = np.bincount(l[roi].ravel(), minlength=n + 1)
            cnt[0] = 0
            j = int(cnt.argmax())
            if cnt[j] < 6 or size[j] < 12:
                return 0
            return j
        a, b = (side(np.s_[:, :mid - width]), side(np.s_[:, mid + width:]))
        if not a or not b or a == b:
            return
        return (l == a, l == b)

    def surface(q, j):
        names = ['rectRaw', 'bow', 'bl', 'drawBl', 'drawRec', 'cbBl']
        forbid = q['bone'][j] | q['ps'][j] | q['ing'][j]
        solid = np.zeros_like(forbid)
        deep = solid.copy()
        for n in names:
            if n not in q:
                continue
            s = q[n][j]
            solid |= s
            deep |= nd.binary_erosion(s, border_value=1)
        deep |= nd.binary_erosion(solid, border_value=1)
        return (forbid, solid, deep)

    def join(q, j, vol, mid, zone, allow=False, posterior=False, preferred=None):
        near = nd.binary_dilation(zone, pl, iterations=3)
        parts = pair(vol & near, mid, 7 if posterior else 12)
        zero = np.zeros_like(vol)
        if parts is None:
            return (zero, zero, '')
        a, b = parts
        fixed, solid, deep = surface(q, j)
        support = q['rawU'][j] | q['rawDraw'][j] | q['choi'][j]
        score = 1.0 + 2.0 * ~support + 1.5 * ~q['rawU'][j] + 1.0 * q['guard'][j] + 60.0 * solid
        if preferred is not None:
            score += np.where(preferred, 0.0, 2.0)
        region = zone & ~fixed
        for name, free in [('livre', ~(solid | q['guard'][j])), ('margem', ~solid), ('borda', ~deep)]:
            if name == 'borda' and (not allow):
                continue
            cand = region & (free | vol)
            p = path(cand, a, b, score)
            if p is None:
                continue
            p &= ~vol
            if not p.any():
                return (zero, zero, '')
            if p.sum() > (38 if posterior else 64) or (p & solid).sum() > 6:
                continue
            grow = nd.binary_dilation(p, pl) & region & support & ~(solid | q['guard'][j] | vol)
            return (p | grow, p & solid, name)
        return (zero, zero, 'pendente')

    def obturador(vol, q, j, mid, free):
        y, x = np.ogrid[:vol.shape[0], :vol.shape[1]]
        extra = np.zeros_like(vol)
        for side in [x < mid, x >= mid]:
            ext = q['ext'][j] & vol & side
            obt = q['obt'][j] & vol & side
            if not obt.any():
                continue
            guide = side & (q['choi14'][j] | q['choi15'][j] | q['rawDraw'][j] | q['rawU'][j])
            ant = int(np.where(obt)[0].min())
            tip = obt & (y <= ant + 4)
            pos = (y <= ant + 4) & (y >= ant - 6)
            area = nd.binary_dilation(tip, pl, iterations=5) & side & pos & free
            extra |= area & (guide | nd.binary_dilation(guide, pl)) & ~(q['musculo'][j] & ~q['rawDraw'][j])
            if not ext.any():
                continue
            de = nd.distance_transform_edt(~ext)
            do = nd.distance_transform_edt(~obt)
            distance = de[obt].min()
            if distance > 23:
                continue
            between = (de + do <= distance + 6) & side
            close = between & free & ~(q['parede'][j] & q['musculo'][j] & ~guide)
            local = (vol | extra) & side & between
            aa, bb = (ext & local, obt & local)
            if not aa.any() or not bb.any():
                continue
            if shared(nd.label(local, pl)[0], aa, bb):
                extra |= close & guide & (de + do <= distance + 3)
                continue
            p = path(local | close, aa, bb, 1.0 + 1.5 * ~guide + 0.18 * (de + do))
            if p is not None and p.sum() <= 27:
                extra |= nd.binary_dilation(p, pl, iterations=2) & close
        return extra & ~vol

    def levels(m):
        return np.flatnonzero(m.any((1, 2)))

    def span(m):
        z = levels(m)
        return [int(z[0]) + 1, int(z[-1]) + 1] if z.size else [0, 0]

    def ml(m):
        return round(float(m.sum()) * 0.003375, 3)

    def major(m):
        l, n = nd.label(m, nb)
        if n <= 1:
            return m.copy()
        return l == 1 + np.argmax(np.bincount(l.ravel())[1:])

    def smooth(m, s):
        return nd.gaussian_filter(m.astype('f'), s, mode='nearest', truncate=2.7)

    def attached(m, ref):
        label, n = nd.label(m, nb)
        keep = np.zeros(n + 1, bool)
        keep[np.unique(label[ref])] = True
        keep[0] = False
        return keep[label]

    def harmonizar(raw, livre, fixed):
        a = raw.copy()
        for _ in range(2):
            score = smooth(a, (1.18, 0.82, 0.82))
            center = a[1:-1]
            missing = ~center & a[:-2] & a[2:]
            spike = center & ~a[:-2] & ~a[2:]
            put = missing & livre[1:-1] & (score[1:-1] > 0.22)
            drop = spike & ~fixed[1:-1] & (score[1:-1] < 0.78)
            center[put] = True
            center[drop] = False
        return a

    def stable_edge(m, axis, high):
        idx = np.arange(m.shape[axis]).reshape((1, -1, 1) if axis == 1 else (1, 1, -1))
        edge = np.where(m, idx, -1 if high else m.shape[axis])
        r = (edge.max(axis) if high else edge.min(axis)).astype('f')
        ok = m.any(axis)
        weight = nd.gaussian_filter(ok.astype('f'), (0.98, 1.2))
        z = nd.gaussian_filter(r * ok, (0.98, 1.2)) / np.maximum(0.001, weight)
        result = np.where(ok, r * 0.55 + 0.45 * z, z)
        return (result, ok | (weight > 0.21))

    def uterus(q):
        a = q['utCB']
        bl = q['bl'] | q['cbBl'] | q['drawBl']
        deep = np.zeros_like(a)
        for n in ('bl', 'cbBl', 'drawBl'):
            m = q[n]
            for j in levels(m):
                deep[j] |= nd.distance_transform_edt(m[j]) > 2
        cut = q['bow'] | q['rectRaw'] | q['drawRec'] | deep | q['bone'] | q['ps'] | q['art'] | q['vein']
        core = a & ~(cut | bl)
        touch = a & bl & ~cut
        touch &= nd.binary_dilation(core, structure=nd.generate_binary_structure(3, 1)[1:2], iterations=2)
        contact = touch.copy()
        contact[1:-1] &= (touch | core)[:-2] | (touch | core)[2:]
        t = major(core | contact)
        if t.sum() < max(300, 0.25 * a.sum()) or len(levels(t)) < 3:
            t.fill(False)
        return (t, t & bl, a & ~t)

    def dividir(q, mask, central, bridge, mid, stop):
        names = ['com', 'int', 'ext', 'obt', 'pre']
        tags = np.zeros_like(mask, dtype='u1')
        for i, n in enumerate(names, 1):
            tags[q[n] & mask] = i
        tags[bridge & mask] = 5
        tags[central] = 0
        add = mask & ~central & (tags == 0)
        if add.any():
            coord = np.column_stack(np.where(add))
            base = np.column_stack(np.where((tags > 0) & ~nd.binary_erosion(tags > 0)))
            if not len(base):
                raise ValueError('Drenagens sem suporte')
            pick = cKDTree(base).query(coord)[1]
            tags[add] = tags[tuple(base[pick].T)]
        low = tags[:stop - 1]
        low[low == 5] = 2
        for i, n in enumerate(names, 1):
            q[n] = tags == i
        q['nodes'] = tags > 0
        q['central'] = central
        assert np.array_equal(mask, central | q['nodes'])

    def compor(q, d, spine, discs):
        f = d['f']
        mid = d['mid']
        stop = d['stop']
        top = d['start']
        u = q['rawU']
        w = q['rawDraw']
        choi = q['choi']
        plane = np.zeros_like(u)
        prim = plane if f else q['pr'] | q['sv']
        previous = q['gyn' if f else 'pro'].copy()
        base = previous & ~prim
        z, y, x = np.ogrid[1:len(u) + 1, :u.shape[1], :u.shape[2]]
        low = span(u if f else w)[0]
        if not low:
            raise ValueError('Sem modelo de limite inferior')
        allowed = (z >= low) & (z <= top)
        hard = q['bone'] | q['ps'] | q['bow'] | q['bl'] | q['rectRaw'] | q['ing'] | prim
        if f:
            hard |= q['cbBl'] | q['drawBl']
        free = allowed & ~(hard | q['guard'])
        hip = d['sides']
        hi = np.where(x < mid, hip['D']['hi'], hip['E']['hi'])
        comum = (z > hi - 3) & (z <= top)
        art = q['art'] | q['vein']
        post, valid = stable_edge(w, 1, True)
        posterior = np.where(w, y, 0).max(1)
        cap = np.where(w.any(1), np.minimum(posterior, np.rint(post)), np.rint(post))
        around = nd.maximum_filter(spine, size=(11, 19, 5))
        disk = comum & around & valid[:, None, :] & (y > cap[:, None, :]) & ~art
        six = q['six'] & allowed & ~disk
        shell = six & ~(u | w | choi | art)
        far = ~nd.maximum_filter(u | w | choi, size=(3, 7, 7))
        distant = np.zeros_like(six)
        for j in levels(shell & far):
            distant[j] = nd.distance_transform_edt(~art[j]) > 3.6 if art[j].any() else True
        thin = ((smooth(six, (1.35, 1.4, 1.4)) < 0.39) | distant & far) & shell
        six &= ~thin
        protected = six | art & base & allowed
        can = free & ~disk
        raw = base & can
        near = nd.maximum_filter(raw, size=(5, 13, 13))
        gain = comum & u & can & near & ~q['parede'] & ~q['musculo']
        raw |= gain
        lt, vl = stable_edge(w & (x < mid), 2, False)
        rt, vr = stable_edge(w & (x >= mid), 2, True)
        outside = (x < np.rint(lt)[:, :, None]) & vl[:, :, None] & (x < mid) | (x > np.rint(rt)[:, :, None]) & vr[:, :, None] & (x >= mid)
        zone = (z < stop) & (z >= span(w)[0]) & ((abs(x - mid) > 12) | q['musculo'] | q['parede'])
        lateral = zone & outside & ~(w | protected) & ~q['central']
        band = nd.maximum_filter(q['colon'], size=(3, 9, 9))
        median = plane.copy()
        for j in levels(band & raw & ~w):
            if j + 1 >= stop or j + 1 < max(hip['D']['head'], hip['E']['head']) or (not w[j].any()):
                continue
            outer = raw[j] & band[j] & ~w[j] & ~protected[j]
            dist = nd.distance_transform_edt(~w[j])
            edge = nd.distance_transform_edt(raw[j])
            median[j] = outer & (dist >= 1.5) & (dist > edge + 0.4)
        raw &= ~(median | lateral | thin)
        central = q['central'] & raw
        tail = plane.copy()
        if f:
            ut, utb, rejeitado = uterus(q)
            q.update(uterus=ut, utBl=utb, utOut=rejeitado, utMargem=ut & q['guard'])
            end = min(span(q['nodes'])[0] + 2, span(w)[0] + 3, stop - 1)
            tail = u & can & (z <= end) & ((abs(x - mid) < 27) | ~q['musculo'])
            central |= tail & ~q['nodes']
        else:
            end = d['pr']
            if low <= end:
                tail = (z <= end) & can & (w | u & ~outside & (abs(x - mid) < 32) & ~q['parede'])
                central |= tail
            ut = plane
        raw |= tail
        opened = plane.copy()
        for j in range(max(low - 1, stop - 9), stop - 1):
            sac = q['sac'][j]
            sp = np.where(sac)
            if not len(sp[0]):
                continue
            front = np.where(sac, y[0], u.shape[1]).min(0)
            front = nd.minimum_filter1d(front, 5)
            back = (y[0] >= front - 18) & (front < u.shape[1])
            half = min(18, 16 + (stop - j - 2))
            region = back & (abs(x[0] - mid) <= half) & ~protected[j]
            opened[j] = region & ~u[j] & raw[j]
            l = nd.label(raw[j] & back, pl)[0]
            if shared(l, back & (x[0] < mid - 7), back & (x[0] > mid + 7)):
                opened[j] |= region & (abs(x[0] - mid) <= 2 + min(3, stop - 2 - j)) & raw[j]
        raw &= ~opened
        obtExtra = plane.copy()
        for j in levels(q['obt'] & raw):
            if j + 1 < stop:
                add = obturador(raw[j], q, j, mid, can[j] & ~(opened[j] | median[j]))
                raw[j] |= add
                obtExtra[j] = add
                q['obt'][j] |= add
        allowed2 = can & ~(lateral | median | thin | opened)
        support = u | w | choi
        blend = smooth(raw, (1.06, 1.15, 1.15))
        rsmooth = (blend >= 0.48) & allowed2 & support
        raw = rsmooth | raw & (blend > 0.34) | protected | obtExtra & (blend > 0.26)
        raw |= tail & ((z == low) | f & (z <= end)) | (z == top) & base & can
        raw &= allowed
        if f:
            ut &= allowed
            q['utBl'] &= ut
            q['utMargem'] &= ut
            q['utOut'] = q['utCB'] & ~ut
        raw &= ~(opened & ~protected)
        del blend, rsmooth, around, near, band
        preserve = protected | raw & ((z == top) | (z == low))
        raw = harmonizar(raw, (support | obtExtra) & allowed2, preserve)
        del allowed2, preserve
        central |= raw & ~q['nodes'] & nd.binary_dilation(central, nb, iterations=2) & (z < stop)
        central &= raw
        extra = plane.copy()
        pre = plane.copy()
        exception = plane.copy()
        notes = {'central': {}, 'pre': {}}
        profiles = raw | prim | ut
        smooth_zone = nd.maximum_filter(u | w, size=(3, 5, 5))
        for j in levels(raw):
            if j + 1 >= stop and j + 1 <= min(top, stop + 11):
                sac = q['sac'][j]
                if not sac.any():
                    continue
                front = nd.minimum_filter1d(np.where(sac, y[0], u.shape[1]).min(0), 5)
                region = (abs(x[0] - mid) <= 21) & (y[0] < front) & (y[0] >= front - 18) & (front < u.shape[1])
                add, touch, state = join(q, j, profiles[j], mid, region, True, True, u[j] | w[j])
                if state:
                    notes['pre'][str(j + 1)] = state
                pre[j] = add
            elif j + 1 < stop - 3 and (j + 1 <= max((v['head'] for v in hip.values())) + 5 or ut[j].any() or prim[j].any()) and (central[j].any() or tail[j].any() or ut[j].any() or prim[j].any()):
                supported = u[j] if f else u[j] | w[j]
                span0 = supported & (abs(x[0] - mid) <= 12)
                if not span0.any():
                    continue
                rows = np.where(span0)[0]
                band2 = (y[0] >= rows.min() - 6) & (y[0] <= rows.max() + 6) & (abs(x[0] - mid) <= 39)
                region = band2 & smooth_zone[j] & ~opened[j]
                add, touch, state = join(q, j, profiles[j], mid, region, True, False, supported)
                if state:
                    notes['central'][str(j + 1)] = state
                extra[j] = add
            else:
                continue
            exception[j] = touch
        extra &= ~(raw | prim | ut)
        pre &= ~(raw | prim | ut)
        raw |= extra | pre
        gapPr = plane.copy()
        if not f:
            j = low - 2
            if 0 < j < len(raw) - 1 and (not (raw[j] | prim[j]).any()) and prim[j - 1].any():
                gapPr[j] = prim[j - 1] & central[j + 1] & raw[j + 1] & u[j] & ~(hard[j] | q['guard'][j] | q['drawBl'][j] | q['drawRec'][j])
            q['gapPr'] = gapPr
        final = raw | prim | ut | gapPr
        lab, n = nd.label(final, nb)
        size = np.bincount(lab.ravel())
        keep = size * 0.003375 >= 1
        keep[0] = False
        keep[np.unique(lab[protected | prim | ut])] = True
        keep[0] = False
        kept = keep[lab]
        raw &= kept
        extra &= kept
        pre &= kept
        exception &= kept
        limite_ts = raw & discs & nd.maximum_filter(spine, size=(11, 19, 5)) & ~(art | ut | prim | gapPr | exception | extra | pre)
        antes_ts = raw | prim | ut | gapPr
        depois_ts = antes_ts & ~limite_ts
        assert nd.label(depois_ts, nb)[1] <= nd.label(antes_ts, nb)[1]
        raw &= ~limite_ts
        q['discoTS'] = limite_ts
        final = raw | prim | ut | gapPr
        central = (central | extra) & raw & ~pre
        dividir(q, raw, central, pre, mid, stop)
        q.update(antes=previous, ganho=final & ~previous, perda=previous & ~final, discoDraw=previous & disk & ~final, paredeDraw=base & lateral & ~final, transicao=tail & final, abertura=opened & ~final, conecta=extra, fechaPre=pre, excecao=exception, ajuste6=q['six'] & ~final, semUtero=raw | prim | gapPr)
        q['six'] = six & final
        q['gyn' if f else 'pro'] = final
        q['obtExtra'] = obtExtra & final
        assert not (final & ~previous & ~(support | prim | ut | extra | pre | obtExtra)).any()
        assert not (q['six'] & ~final).any()
        assert not (previous & ~final & (art & allowed & ~hard)).any()
        assert not (raw & (q['bl'] | q['bow'] | q['rectRaw']) & ~exception).any()
        assert not (raw & ~allowed).any()
        assert np.array_equal(q['nodes'] | central | prim | ut | gapPr, final)
        if f:
            assert not (ut & (q['bow'] | q['rectRaw'] | q['drawRec'])).any()
        return dict(inferior=low, abertura=stop - 1, limiteCentral=span(central)[0], inicio=top, pontes=notes, componentes=nd.label(final, nb)[1])

    return compor

compor17 = _etapa17()

def grade(s, mid, heads):
    z, y, x = np.ogrid[1:s[0] + 1, :s[1], :s[2]]
    t = np.clip((x - mid + 22) / 44, 0.0, 1.0)
    marker = heads[0] + (heads[1] - heads[0]) * t * t * (3 - 2 * t)
    return ((z - marker) * 1.5).astype('f')

def preparar(q, d):
    origem = q['origem']
    cav = q['cavity']
    z = grade(origem.shape, d['mid'], d['cabecas'])
    guard = q['prim'] | q['art'] | q['vein'] | q['conecta'] | q['fechaPre'] | q.get('gapPr', False)
    if not cav.any() or not (origem & cav).any():
        raise ValueError('Cavidade não identificada')
    if not d['f']:
        return (z, guard, None)
    z0 = max(int(min(d['cabecas'])) - 25, 0)
    z1 = min(len(cav), int(max(d['cabecas'])) + 29)
    box = np.s_[z0:z1, :, :]

    def dist(a):
        d0 = nd.distance_transform_edt(a[box]).astype('f')
        return nd.gaussian_filter(np.minimum(d0, 12), (0.95, 0.75, 0.75), mode='nearest', truncate=3)
    dentro = dist(origem)
    fora = dist(~cav)
    return (z, guard, (box, dentro, fora))

def limite(origem, cav, prep, width, prot=True, acima=False):
    z, guard, info = prep
    if info is None:
        return origem & (cav | guard) if prot else origem & cav
    if width == 0:
        allowed = cav | (z <= 0)
    else:
        box, dentro, fora = info
        t = np.clip((1.0 if acima else 0.75) - z / width, 0.0, 1.0)
        w = t * t * (3 - 2 * t)
        allowed = cav | (t >= 1.0)
        allowed[box] |= w[box] * dentro > (1 - w[box]) * fora
    return origem & (allowed | guard) if prot else origem & allowed

def separar(a, check=False):
    l, n = nd.label(a, nb)
    if n <= 1:
        return (0, 0)
    sizes = np.bincount(l.ravel())[1:]
    return (int(n - 1), int(sizes.sum() - sizes.max()))

def regularizar(raw, lim, guard, z, f):
    fixed = guard | (z <= 0) if f else guard
    a = lim.copy()
    for _ in range(2):
        c = a[1:-1]
        adj = a[:-2] & a[2:]
        add = ~c & raw[1:-1] & adj
        near = nd.maximum_filter(c, size=(1, 3, 3))
        add &= near
        rem = c & ~(a[:-2] | a[2:]) & (raw[:-2] | raw[2:]) & ~fixed[1:-1]
        if not add.any() and (not rem.any()):
            break
        c[add] = True
        c[rem] = False
    return a

def variacao(a, sel):
    a = a.astype('i1')
    step = a[1:] - a[:-1]
    op = step[1:] * step[:-1] < 0
    return int((op & sel[1:-1]).sum())

def curvas(a, z):
    at = np.where((abs(z) <= 21).any((1, 2)))[0]
    r = a[at[0]:at[-1] + 1]
    area = r.sum(axis=(1, 2), dtype=np.int64) * 2.25
    return [int(variacao(r, np.ones((len(r), 1, 1), bool))), round(float(np.abs(np.diff(area, 2)).mean()), 3), int(np.max(np.logical_xor(r[1:], r[:-1]).sum(axis=(1, 2))))]

def perdas(a, b, q, mid):
    lost = []
    for side, ix in [('D', slice(None, mid)), ('E', slice(mid, None))]:
        ext = q['ext'][:, :, ix]
        obt = q['obt'][:, :, ix]
        for j in np.flatnonzero(ext.any((1, 2)) & obt.any((1, 2))):

            def same(m):
                l = nd.label(m[j, :, ix], pl)[0]
                return bool((set(np.unique(l[ext[j]])) & set(np.unique(l[obt[j]]))) - {0})
            if same(a) and (not same(b)):
                lost.append((int(j + 1), side))
    return lost

def interno(a):
    labs, n = nd.label(~a)
    if n == 0:
        return np.zeros_like(a)
    use = np.ones(n + 1, bool)
    use[0] = False
    for i in range(a.ndim):
        u = labs.swapaxes(0, i)
        use[u[0]] = False
        use[u[-1]] = False
    return use[labs]

def buracos(a, axis=0):
    out = np.zeros_like(a)
    for sl, ans in zip(a.swapaxes(axis, 0), out.swapaxes(axis, 0)):
        if not sl.any():
            continue
        box = nd.find_objects(sl, max_label=1)[0]
        ans[box] = interno(sl[box])
    return out

def preencher(a):
    if not a.any():
        return a.copy()
    roi = nd.find_objects(a, max_label=1)[0]
    u = a[roi].copy()
    for _ in range(10):
        n = u.sum()
        u |= buracos(u)
        u |= interno(u)
        if u.sum() == n:
            break
    else:
        raise ValueError('Fecho sem convergência')
    b = np.zeros_like(a)
    b[roi] = u
    return b

def corrigir(raw, m, g, z, f, mid, q):
    b = regularizar(raw, m, g, z, f)
    if separar(b)[0] or perdas(raw, b, q, mid):
        return m.copy()
    return b

def _etapa19():
    def ligado(m, ref):
        lab, n = nd.label(m, nb)
        ok = np.zeros(n + 1, bool)
        if n:
            ok[np.unique(lab[nd.maximum_filter(ref, size=3)])] = True
        ok[0] = False
        return ok[lab]

    def caudal(q, ban, prim, base):
        pr = q['pr']
        lo = np.flatnonzero(pr.any((1, 2)))
        central = np.flatnonzero(q['central'].any((1, 2)))
        add, rem = (np.zeros_like(base), np.zeros_like(base))
        if len(lo) < 4 or not len(central):
            return (add, rem)
        cut = central[0]
        n = min(9, int(round(0.45 * len(lo))))
        ini = max(lo[0] + 1, cut - n)
        ini = max(ini, int(lo[0] + 0.4 * len(lo)))
        if ini >= cut:
            return (add, rem)
        z1 = min(len(pr), cut + 12)
        sl = np.s_[ini:z1]
        ref = pr[sl]
        z, y, x = np.ogrid[ini:z1, :pr.shape[1], :pr.shape[2]]
        anchor = pr[max(0, cut - 9):cut + 3]
        if not anchor.any():
            return (add, rem)
        _, j, i = np.where(anchor)
        x0 = np.median(i)
        limit = np.percentile(j, 98)
        dy = (z - cut).astype('f')
        stop = limit + 1.5 + 0.8 * np.maximum(dy + 4, 0) + 0.115 * np.maximum(dy, 0) ** 2
        lateral = abs(x - x0)
        width = np.minimum(32, np.percentile(abs(i - x0), 99) + 6 + 1.45 * (z - ini))
        posterior = stop - 0.012 * np.maximum(lateral - 9, 0) ** 2
        u = q['rawU'][sl] & q['cavity'][sl] & ~ban[sl] & ~q['parede'][sl]
        raw = u & (y <= posterior) & (lateral <= width) & (z < cut)
        fixed = prim | q['nodes'] | q['art'] | q['vein'] | q.get('gapPr', False) | q['conecta'] | q['fechaPre'] | q['rawDraw']
        excess = q['central'][sl] & q['rawU'][sl] & ~fixed[sl] & (y > posterior) & (lo[-1] >= cut)
        candidate = raw | base[sl] & ~excess
        sm = nd.gaussian_filter(candidate.astype('f'), (0.95, 1, 1))
        th = np.where(z == ini, 0.6, 0.45)
        add[sl] = raw & (sm >= th) & ~base[sl]
        rem[sl] = excess & (sm < 0.57) & base[sl]
        add = ligado(add, base & ~rem)
        return (add, rem)

    def frente(q, base, mid, ban):
        old = q['ext17']
        v = old & (q['art'] | q['vein'])
        anterior = np.zeros_like(base)
        for ix in (slice(None, mid), slice(mid, None)):
            for z in np.flatnonzero(v[:, :, ix].any((1, 2))):
                y = np.where(v[z, :, ix])[0]
                anterior[z, :int(np.median(y)) + 1, ix] = True
        lost = anterior & old & ~q['c18']
        band = lost & q['six17'] & ~ban & ~q['parede']
        around = nd.maximum_filter(q['cavity'], size=(1, 3, 3))
        supported = q['rawU'] | q['rawDraw'] | q['choi']
        near = nd.maximum_filter(old, size=(1, 3, 3))
        stable = np.zeros_like(old)
        stable[1:-1] = near[:-2] & near[2:]
        take = band & stable & (around | supported)
        box = nd.find_objects(old, max_label=1)[0] if old.any() else None
        if box:
            score = nd.gaussian_filter((take[box] | q['ext'][box]).astype('f'), (0.9, 0.72, 0.72))
            take[box] &= score >= 0.4
        return (ligado(take, q['ext'] & base), lost)

    def calcular(q, f, mid):
        full = q['c18']
        prim = q['uterus'] if f else q['pr'] | q['sv']
        ban = np.zeros_like(full)
        for n in 'bow rectRaw bl drawBl cbBl drawRec bone ps discs guard musculo'.split():
            if n in q:
                ban |= q[n]
        prot = prim | q['art'] | q['vein'] | q.get('gapPr', False) | q['conecta'] | q['fechaPre']
        vetado = q['tampado'] & ban & ~prim
        base = full & ~vetado
        ext, lost = frente(q, base, mid, ban)
        edge = nd.maximum_filter(q['cavity'], size=(1, 3, 3)) & ~q['cavity']
        back = q['c17'] & ~full & q['rawU'] & q['rawDraw'] & edge & ~ban & ~q['parede'] & ~q['ext17'] & ~q['obt17']
        back &= nd.maximum_filter(q['nodes'], size=(1, 3, 3))
        stable = np.zeros_like(back)
        stable[1:-1] = q['c17'][:-2] & q['c17'][2:]
        back &= stable & (q['int17'] | q['com17'] | q['pre17'])
        add, cut = caudal(q, ban, prim, base) if not f else (np.zeros_like(full), np.zeros_like(full))
        if f:
            z, y, x = np.ogrid[:len(base), :base.shape[1], :base.shape[2]]
            border = q['central'] & ~q['cavity'] & ~(prot | q['nodes'] | q['rawDraw']) & (abs(x - mid) > 24)
            border &= q['parede'] | (abs(x - mid) > 32)
            support = q['rawU'] & q['cavity'] & ~(ban | full) & (abs(x - mid) > 20)
            close = nd.maximum_filter(base, size=(1, 5, 5)) & nd.maximum_filter(q['central'], size=(1, 5, 5))
            add = support & close & q['parede'] & ~q['musculo'] & (z >= np.flatnonzero(q['central'].any((1, 2)))[0])
            add &= nd.gaussian_filter((add | base).astype('f'), (0.9, 0.8, 0.8)) > 0.48
            add = ligado(add, base & ~border)
            sm = nd.gaussian_filter((base & ~border).astype('f'), (0.95, 0.85, 0.85))
            cut = border & base & (sm < 0.43)
        root = base | add | ext | back
        keep = root & ~cut
        if separar(keep)[0] > separar(root)[0] or perdas(root, keep, q, mid):
            lab, num = nd.label(cut, nb)
            keep = root.copy()
            for li, roi in enumerate(nd.find_objects(lab), 1):
                piece = lab[roi] == li
                keep[roi][piece] = False
                if separar(keep)[0] > separar(root)[0] or perdas(root, keep, q, mid):
                    keep[roi][piece] = True
                    for layer in range(3):
                        strip = piece & keep[roi] & ~nd.binary_erosion(keep, structure=pl[None])[roi]
                        if not strip.any():
                            break
                        keep[roi][strip] = False
                        if separar(keep)[0] > separar(root)[0] or perdas(root, keep, q, mid):
                            keep[roi][strip] = True
                            break
            cut = root & ~keep
        for _ in range(2):
            up, here, dn = (keep[2:], keep[1:-1], keep[:-2])
            trial = keep.copy()
            trial[1:-1][(up == dn) & (here != up) & (here != base[1:-1])] = up[(up == dn) & (here != up) & (here != base[1:-1])]
            if separar(trial)[0] > separar(keep)[0] or perdas(keep, trial, q, mid):
                break
            keep = trial
        smooth = preencher(keep)
        holes = smooth & ~keep
        block = holes & ban
        final = smooth & ~block
        assert not (final & ~full & ban).any() and (not (prim & ~final).any())
        assert not (full & ~final & (prot & ~vetado)).any()
        assert not perdas(base, final, q, mid)
        return (final, dict(frente19=ext & final, consenso19=back & final, recorte19=lost, cauda19=add & final, recuo19=cut & ~final, veto19=vetado, alerta19=block, preenchido19=holes & ~ban))

    return calcular

calcular19 = _etapa19()

def compor19(q, ct, org, feminino, musculo, fim_musculo, cavidade, discos):
    """Entrada derivada de uma única aquisição. As matrizes de trabalho são consumidas."""
    if ct.ndim != 3 or not all(isinstance(m,np.ndarray) and m.dtype==bool and m.shape==ct.shape
                              for m in [*q.values(),musculo,cavidade,discos]):
        raise ValueError("As grades pélvicas não coincidem.")
    for chave in ("sac","rawU","rawDraw","choi","ps","bone","art","vein","rectRaw","bl"):
        if not q[chave].any():
            raise ValueError("Referência pélvica ausente. "+chave)
    d = volume(q,ct,org,feminino,dict(mascara=musculo,end=fim_musculo))
    d["cabecas"] = [d["sides"][n]["head"] for n in ("D","E")]
    perfil = "gyn" if feminino else "pro"
    mid = d["mid"]
    q["cavity"], q["discs"] = cavidade, discos
    compor17(q,d,org["spine"],discos)
    q["prim"] = q["uterus"] if feminino else (q["pr"]|q["sv"])
    a = q["c17"] = q[perfil]
    raw = q["origem"] = a|q["discoTS"]
    partes = ("central","nodes","com","int","ext","pre","obt","six")
    for parte in partes:
        q[parte+"17"] = q[parte].copy()
    p = preparar(q,d)
    z,guard,_ = p
    sel = limite(raw,cavidade,p,18 if feminino else 0,acima=True)
    final = corrigir(raw,sel,guard,z,feminino,mid,q)&~q["discoTS"]
    if separar(final)[0] or perdas(a,final,q,mid):
        final = sel&~q["discoTS"]
    if separar(final)[0] or perdas(a,final,q,mid) or (q["prim"]&~final).any():
        raise ValueError("Continuidade insuficiente na pelve.")
    for parte in partes:
        q[parte] = q[parte]&final
    for n in ("com","int","ext","obt","pre","central","pr","sv","uterus"):
        if n in q:
            q[n] = preencher(q[n])
    q["nodes"] = preencher(q["com"]|q["int"]|q["ext"]|q["obt"]|q["pre"])
    primario = q["uterus"] if feminino else q["pr"]|q["sv"]
    q["c18"] = preencher(q["nodes"]|q["central"]|q.get("gapPr",False)|primario|final)
    q["tampado"] = q["c18"]&~final
    uniao, m = calcular19(q,feminino,mid)
    nodes = (q["nodes"]&uniao) | m["frente19"]
    for n in ("com","pre","int"):
        nodes |= (q[n]&uniao) | (q[n+"17"]&m["consenso19"])
    if (nodes&~uniao).any() or (primario&~uniao).any() or not nodes.any():
        raise ValueError("Composição pélvica incompleta.")
    return uniao,nodes,primario
