"""Patient-coordinate MPR without changing the acquired grid or RT references."""
from itertools import product
import numpy as np


class PatientGrid:
    """Regular LPS grid, expressed as (superior, posterior, left) array indices."""
    def __init__(self, shape, spacing, origin, direction):
        shape = np.asarray(shape, dtype=int)
        spacing = np.asarray(spacing)
        direction = np.asarray(direction).reshape(3, 3)
        self.original_shape = tuple(shape)
        self.original_to_world = direction[:, ::-1] * spacing
        self.origin = np.asarray(origin)
        corners = np.array(list(product(*[(0, n - 1) for n in shape])))
        positions = corners @ self.original_to_world.T + self.origin
        self.lower = positions.min(axis=0)
        inverse = np.linalg.inv(self.original_to_world)
        step = 1.0 / np.linalg.norm(inverse, axis=0)

        size = np.ceil(np.maximum(0, np.ptp(positions,axis=0) / step - 1.e-5)).astype(int) + 1
        self.shape = tuple(int(s) for s in size[::-1])
        self.spacing = tuple(float(s) for s in step[::-1])
        self.matrix = inverse @ (np.eye(3)[:, ::-1] * step[::-1])
        self.offset = inverse @ (self.lower - self.origin)
        self.inverse = np.linalg.inv(self.matrix)

        axes = np.argmax(np.abs(self.matrix), axis=0)
        perm = np.zeros((3,3))
        perm[axes,np.arange(3)] = np.sign(self.matrix[axes,np.arange(3)])
        self.axes = tuple(axes) if (len(set(axes)) == 3 and np.allclose(perm,self.matrix,rtol=0,atol=1e-8)
                    and tuple(shape[axes]) == self.shape and np.allclose(self.offset,np.rint(self.offset),rtol=0,atol=1e-7)) else None

    def indices(self, lps):
        return ((np.asarray(lps) - self.lower)[::-1] / self.spacing)

    def sample(self, arr, axis, index, order=0, fill=0):
        if self.axes is not None:
            block = arr.transpose(self.axes)
            for k, native in enumerate(self.axes):
                if self.matrix[native,k] < 0:
                    block = np.flip(block,k)
            return block.take(index,axis=axis)
        order_axes = [axis] + [k for k in range(3) if k != axis]
        matrix = self.matrix[:, order_axes]
        offset = self.offset + self.matrix[:,axis] * index
        shape = (1,) + tuple(self.shape[k] for k in order_axes[1:])
        from scipy.ndimage import affine_transform
        return affine_transform(arr, matrix, offset, output_shape=shape, order=order,
                                output=np.float32 if order and arr.dtype==np.int16 else None,
                                mode='grid-constant', cval=fill, prefilter=False)[0]

    def apply_plane(self, arr, axis, index, selected, value):
        """Paint original voxel centres covered by a selection in one physical slab."""
        yy, xx = np.nonzero(selected)
        if not len(yy):
            return
        other = [k for k in range(3) if k != axis]
        spans = [(0, 0)] * 3
        spans[axis] = (index - .5, index + .5)
        spans[other[0]] = (yy.min() - .5, yy.max() + .5)
        spans[other[1]] = (xx.min() - .5, xx.max() + .5)
        bounds = np.array(list(product(*spans))) @ self.matrix.T + self.offset
        lo = np.maximum(0,np.floor(bounds.min(axis=0)).astype(int))
        hi = np.minimum(arr.shape,np.ceil(bounds.max(axis=0)).astype(int)+1)
        if np.any(lo >= hi):
            return

        for k in range(lo[0],hi[0]):
            rows,cols=np.ogrid[lo[1]:hi[1],lo[2]:hi[2]]
            ij=[]
            for j in range(3):
                m=self.inverse[j]
                coord=(k-self.offset[0])*m[0]+(rows-self.offset[1])*m[1]+(cols-self.offset[2])*m[2]
                ij.append(np.floor(coord+.5).astype(int))
            y,x=ij[other[0]],ij[other[1]]
            inside=(ij[axis]==index)&(y>=0)&(y<selected.shape[0])&(x>=0)&(x<selected.shape[1])
            where=inside & selected[y.clip(0,selected.shape[0]-1),x.clip(0,selected.shape[1]-1)]
            target=arr[k,lo[1]:hi[1],lo[2]:hi[2]]
            if isinstance(value,np.ndarray):
                target[where]=value[k,lo[1]:hi[1],lo[2]:hi[2]][where]
            else:
                target[where]=value

    def _shown(self, position):
        """Índices na grade de exibição dos voxels nas posições originais dadas, com o arredondamento de apply_plane."""
        p=[a-b for a,b in zip(position,self.offset)]
        return [np.floor(p[0]*m[0]+p[1]*m[1]+p[2]*m[2]+.5).astype(int) for m in self.inverse]

    def slab(self, axis, index):
        """Voxels que apply_plane alcança num corte: posição no volume achatado, linha e coluna no plano."""
        m=self.inverse[axis]
        main=int(np.argmax(np.abs(m)))
        rest=[k for k in range(3) if k!=main]
        u,v=np.ogrid[:self.original_shape[rest[0]],:self.original_shape[rest[1]]]
        # GUARDA: a folga só deixa passar candidatos a mais; quem decide é o arredondamento de _shown.
        half=.5/abs(m[main])+1e-6
        center=(index-(u-self.offset[rest[0]])*m[rest[0]]-(v-self.offset[rest[1]])*m[rest[1]])/m[main]+self.offset[main]
        first=np.ceil(center-half).astype(int)
        h,w=(self.shape[k] for k in range(3) if k!=axis)
        found=[]
        for n in range(int(2*half)+1):
            at=first+n
            position=[None]*3
            position[rest[0]],position[rest[1]]=np.nonzero((at<=center+half)&(at>=0)&(at<self.original_shape[main]))
            position[main]=at[position[rest[0]],position[rest[1]]]
            shown=self._shown(position)
            level=shown.pop(axis)
            y,x=shown
            keep=(level==index)&(y>=0)&(y<h)&(x>=0)&(x<w)
            found.append([a[keep] for a in (np.ravel_multi_index(position,self.original_shape),y,x)])
        return tuple(np.concatenate(a) for a in zip(*found))

    def trace(self, mask, axis, index):
        """Contorno do corte como aparece na tela, completo mesmo quando o corte vizinho não tem contorno."""
        plane=self.sample(mask,axis,index)
        if self.axes is not None or not plane.any():
            return plane
        from scipy.ndimage import distance_transform_edt, label
        position=[self.sample(np.broadcast_to(np.arange(n,dtype=np.int32).reshape([-1 if j==k else 1 for j in range(3)]),mask.shape),axis,index,fill=-1)
                  for k,n in enumerate(mask.shape)]
        inside=position[0]>=0
        level=np.where(inside,self._shown(position)[axis]-index,0)
        level,own=level-level.min(),-level.min()
        def nearest(known):
            return tuple(distance_transform_edt(~known,sampling=np.delete(self.spacing,axis),return_distances=False,return_indices=True))
        # GUARDA: o plano oblíquo também mostra voxels dos cortes vizinhos. Onde o vizinho tem este contorno, vale o que está
        # na tela; onde não tem, o vazio é falta de voxel, não fundo, e lido como fundo apagaria o contorno a cada cópia.
        here=inside&(level==own)
        area=label(plane|(plane[nearest(here)]&inside if here.any() else False))[0]
        contour=area[nearest(area>0)]
        seen=np.zeros((area.max()+1,level.max()+1),bool)
        for n in range(seen.shape[1]):
            where,y,x=self.slab(axis,index+n-own)
            drawn=mask.ravel()[where]
            seen[area[y[drawn],x[drawn]],n]=True
        seen[area[plane],level[plane]]=True
        seen[:,own]=True
        return plane[nearest(inside&seen[contour,level])]&inside


def original_traces(rings, grid, axis, index):
    """Exact intersections of saved vectors with a patient plane. Never infer a volume."""
    other = [k for k in range(3) if k != axis]
    h, w = (grid.shape[k] for k in other)
    polygons, points = [], []
    def normalized(coords):
        y, x = coords[:,other[0]], coords[:,other[1]]
        if axis:
            y = h - 1 - y
        return np.column_stack(((x+.5)/w,(y+.5)/h)).tolist()
    for ring in rings:
        coords = (ring-grid.lower)[:,::-1]/grid.spacing
        delta = coords[:,axis] - index
        if np.max(np.abs(delta))*grid.spacing[axis] < .002:
            polygons.append(normalized(coords))
            continue
        following = np.roll(coords, -1, axis=0)
        crosses = (delta > 0) != (np.roll(delta,-1) > 0)
        if np.any(crosses):
            a, b = coords[crosses], following[crosses]
            at = (-delta[crosses]/(b[:,axis]-a[:,axis]))[:,None]
            points.extend(normalized(a+(b-a)*at))
    return dict(width=w,height=h,polygons=polygons,points=points)


def int16_scale(lo, hi):
    """(scale, offset) para guardar o volume em int16: valor = bruto * scale + offset."""
    if lo >= -32768 and hi <= 32767 and hi - lo >= 64:
        return 1.0, 0.0
    # GUARDA: série fora do int16, ou quase constante, é reescalada linearmente.
    scale = max(hi - lo, 1e-6) / 65535.0
    return scale, lo + 32768.0 * scale


def int16_slices(grid, volume, scale, offset, fill):
    """Cortes axiais da grade de exibição em int16 little-endian, um por vez."""
    for k in range(grid.shape[0]):
        a = grid.sample(volume, 0, k, order=1, fill=fill)
        q = np.rint(a) if scale == 1.0 and offset == 0.0 else np.rint((a - offset) / scale)
        yield np.clip(np.nan_to_num(q, nan=(fill - offset) / scale), -32768, 32767).astype('<i2').tobytes()


def display_crop(grid, mask, reserve=None):
    """Recorte da máscara nativa na grade de exibição: ([z0, y0, x0, nz, ny, nx], bits)."""
    occupied = [np.flatnonzero(mask.any(axis=tuple(j for j in range(3) if j != i))) for i in range(3)]
    empty = ([0, 0, 0, 0, 0, 0], np.zeros((0, 0, 0), bool))
    if not len(occupied[0]):
        return empty
    lo = np.array([v[0] for v in occupied])
    hi = np.array([v[-1] + 1 for v in occupied])
    if grid.axes is not None:
        block, start, stop = mask.transpose(grid.axes), [], []
        for k, native in enumerate(grid.axes):
            n = mask.shape[native]
            if grid.matrix[native, k] < 0:
                block = np.flip(block, k)
                start.append(n - hi[native]); stop.append(n - lo[native])
            else:
                start.append(lo[native]); stop.append(hi[native])
        crop = np.ascontiguousarray(block[start[0]:stop[0], start[1]:stop[1], start[2]:stop[2]])
    else:
        from scipy.ndimage import affine_transform
        corners = np.array(list(product(*[(a - 1, b) for a, b in zip(lo, hi)])), float)
        shown = (corners - grid.offset) @ grid.inverse.T
        start = np.maximum(0, np.floor(shown.min(axis=0)).astype(int) - 1)
        stop = np.minimum(grid.shape, np.ceil(shown.max(axis=0)).astype(int) + 2)
        if np.any(stop <= start):
            return empty
        shape = tuple(int(v) for v in stop - start)
        if reserve:
            reserve(int(np.prod(shape)))
        crop = affine_transform(mask.view(np.uint8), grid.matrix, grid.offset + grid.matrix @ start,
                                output_shape=shape, order=0, mode='grid-constant', cval=0,
                                prefilter=False).astype(bool)
    return [int(v) for v in start] + [int(v) for v in crop.shape], crop
