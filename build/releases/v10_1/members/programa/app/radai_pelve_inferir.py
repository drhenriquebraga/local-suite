"""Predição pélvica local. Recebe volumes sem identificação em coordenadas físicas padronizadas."""
import io, math, json, itertools, hashlib, collections, os, pickle, zipfile
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
import torch, torch.nn as nn
import torch.nn.functional as F
from dynamic_network_architectures.architectures.unet import PlainConvUNet
from radai_pelve_patch import catalogo, _copiar

def _arquivo(root, name):
    size, sha, _ = catalogo()[name]
    f = io.BytesIO()
    with (Path(root) / name).open('rb') as src:
        _copiar(src, f, size, sha)
    f.seek(0)
    return f

def baixo(n):
    if isinstance(n, nn.InstanceNorm3d) and (not n.track_running_stats):

        def forward(x):
            assert x.shape[0] == 1
            m = x.mean((2, 3, 4), keepdim=True)
            x.sub_(m)
            v = torch.linalg.vector_norm(x, dim=(2, 3, 4), keepdim=True)
            v.square_().div_(x.shape[2] * x.shape[3] * x.shape[4]).add_(n.eps).rsqrt_()
            if n.affine:
                v.mul_(n.weight.view(1, -1, 1, 1, 1))
            x.mul_(v)
            if n.affine:
                x.add_(n.bias.view(1, -1, 1, 1, 1))
            return x
        n.forward = forward

def otimizar(model):
    torch.nn.utils.convert_conv3d_weight_memory_format(model, torch.channels_last_3d)
    for n in model.modules():
        baixo(n)
    dec = model.decoder
    up = dec.transpconvs[-1]
    assert up.kernel_size == up.stride and up.padding == (0, 0, 0)
    st = dec.stages[-1]
    blk = st.convs[0]
    assert blk.conv.stride == (1, 1, 1) and blk.conv.padding == (1, 1, 1) and (blk.conv.kernel_size == (3, 3, 3))

    def forward(skips):
        v = skips[-1]
        for i in range(len(dec.stages) - 1):
            z = dec.transpconvs[i](v)
            pair = torch.cat((z, skips[-(i + 2)]), dim=1)
            del z
            v = dec.stages[i](pair)
            del pair
        skip = skips[0]
        step = up.stride[0]
        allz = skip.shape[2]
        buf = torch.empty_like(skip, memory_format=torch.channels_last_3d)
        for a in range(0, allz, step * 4):
            b = min(allz, a + step * 4)
            lo = max(0, a - step)
            hi = min(allz, b + step)
            small = torch.cat((up(v[:, :, lo // step:hi // step]), skip[:, :, lo:hi]), dim=1)
            buf[:, :, a:b] = blk.conv(small)[:, :, a - lo:b - lo]
            del small
        layer = list(blk.all_modules.children())
        assert layer[0] is blk.conv
        for m in layer[1:]:
            buf = m(buf)
        for conv in list(st.convs.children())[1:]:
            buf = conv(buf)
        return dec.seg_layers[-1](buf)
    dec.forward = forward
    return model

def na_placa(model, nome, arquivo, depois=None):
    """A rede no executor pedido no ambiente. Sem pedido, a do PyTorch, com `depois` aplicado."""
    if os.environ.get('RADAI_EXECUTOR'):
        from radai_ts_runner import embrulhar
        return embrulhar(model, 'pelve_' + nome, arquivo, depois=depois)
    if depois is not None:
        depois(model)
    return model

def modelo(nome, root, *, auxiliar=False):
    def ler(arq):
        if auxiliar:
            return io.BytesIO((Path(root) / arq).read_bytes())
        return _arquivo(root, nome + '/' + arq)
    pl = json.load(ler('plans.json'))
    conf = pl['configurations']['3d_fullres']
    labs = json.load(ler('dataset.json'))['labels']
    assert pl['transpose_forward'] == [0, 1, 2] and conf['normalization_schemes'] == ['CTNormalization']
    if 'architecture' in conf:
        arch = conf['architecture']
        assert arch['network_class_name'].endswith('.PlainConvUNet')
        kw = arch['arch_kwargs']
        assert kw['features_per_stage'] == [32, 64, 128, 256, 320, 320]
        conf.update(UNet_class_name='PlainConvUNet', UNet_base_num_features=32, unet_max_num_features=320, conv_kernel_sizes=kw['kernel_sizes'], pool_op_kernel_sizes=kw['strides'], n_conv_per_stage_encoder=kw['n_conv_per_stage'], n_conv_per_stage_decoder=kw['n_conv_per_stage_decoder'])
    assert conf['UNet_class_name'] == 'PlainConvUNet'
    arquivo = ('fold_0/checkpoint_final.pth' if auxiliar else
               'checkpoint_best.pth' if nome == 'DRAW720' else 'checkpoint_final.pth')
    pesos = ler(arquivo)
    safe = [np.core.multiarray.scalar, np.dtype, type(np.dtype('float64')), type(np.dtype('float32')), type(np.dtype('int64')), np.core.multiarray._reconstruct, np.ndarray]
    with torch.serialization.safe_globals(safe):
        obj = torch.load(pesos, weights_only=True, map_location='cpu', mmap=False)
    n = len(conf['conv_kernel_sizes'])
    with torch.device('meta'):
        model = PlainConvUNet(1, n, [min(conf['UNet_base_num_features'] * 2 ** i, conf['unet_max_num_features']) for i in range(n)], nn.Conv3d, conf['conv_kernel_sizes'], conf['pool_op_kernel_sizes'], conf['n_conv_per_stage_encoder'], len(labs), conf['n_conv_per_stage_decoder'], conv_bias=True, norm_op=nn.InstanceNorm3d, norm_op_kwargs={'eps': 1e-05, 'affine': True}, nonlin=nn.LeakyReLU, nonlin_kwargs={'inplace': True})
    model.load_state_dict(obj['network_weights'], strict=True, assign=True)
    model.eval()
    model = na_placa(model, nome, Path(root) / (arquivo if auxiliar else nome + '/' + arquivo),
                     depois=otimizar if nome.startswith('DRAW') or auxiliar else None)
    return (model, conf, pl['foreground_intensity_properties_per_channel']['0'], labs)

@torch.inference_mode()
def predizer(root, nome, ct, centro, bexiga):
    model, conf, stats, labs = modelo(nome, root)
    center = np.array(centro)
    sp = np.array(conf['spacing'][::-1])
    patch = np.array(conf['patch_size'][::-1])
    if nome == 'cervix':
        center = np.rint(np.median(np.nonzero(bexiga), axis=1) + [0, 12, 5]).astype(int)
    size = {'cervix': np.array([224, 224, 80]), 'umtv': np.array([224, 256, 48])}.get(nome, patch)
    if nome.startswith('DRAW'):
        b = np.rint(np.median(np.nonzero(bexiga), axis=1)).astype(int)
        center[1] = int(b[1] + 18)
        center[2] = int(b[2] + (26 if nome == 'DRAW722' else 0))
        size = patch.copy()
        if nome == 'DRAW722':
            size[2] += 28
        center = np.maximum(np.ceil((size - 1) * sp / 3), np.minimum(center, np.array(ct.shape) - 1 - np.ceil((size - 1) * sp / 3)))
        if size[2] * sp[2] / 1.5 > ct.shape[2]:
            center[2] = ct.shape[2] / 2
    assert np.all(size >= patch)
    start = center - (size - 1) * sp / 3
    x = ndi.affine_transform(ct, np.diag(sp / 1.5), offset=start, output_shape=tuple(size), output=np.float32, order=1, cval=-1000)
    x = np.clip(x, stats['percentile_00_5'], stats['percentile_99_5'])
    x = (x - stats['mean']) / max(stats['std'], 1e-08)
    scores = np.zeros((*size, len(labs)), np.float32)
    grid = [np.linspace(0, s - p, int(np.ceil((s - p) / (0.5 * p))) + 1).round().astype(int) for s, p in zip(size, patch)]
    w = np.exp(-sum((((np.arange(p).reshape([p if j == i else 1 for j in range(3)]) - (p - 1) / 2) / (p / 8)) ** 2 for i, p in enumerate(patch))) / 2).astype(np.float32)
    weights = np.zeros(tuple(size), np.float32)
    for pos in itertools.product(*grid):
        sl = tuple((slice(a, a + p) for a, p in zip(pos, patch)))
        tile = torch.from_numpy(np.ascontiguousarray(x[sl].T))[None, None]
        pred = model(tile.contiguous(memory_format=torch.channels_last_3d) if nome.startswith('DRAW') else tile)[0].detach().numpy().T
        assert np.isfinite(pred).all()
        weights[sl] += w
        scores[sl] += pred * w[..., None]
    scores /= np.maximum(1e-20, weights[..., None])
    box = [np.maximum(0, np.ceil(start).astype(int)).tolist(), np.minimum(ct.shape, np.floor(start + (size - 1) * sp / 1.5).astype(int) + 1).tolist()]
    roi = tuple((slice(l, h) for l, h in zip(*box)))
    mask = np.zeros(ct.shape, np.uint8)
    sh = mask[roi].shape
    vals = [ndi.affine_transform(scores[..., i], np.diag(1.5 / sp), offset=(np.array(box[0]) - start) * 1.5 / sp, output_shape=sh, order=1, mode='nearest') for i in range(len(labs))]
    mask[roi] = np.argmax(vals, axis=0)
    return mask

class Numeric(pickle.Unpickler):

    def persistent_load(self, rec):
        k, t, n, loc, size = rec
        assert k == 'storage' and t == 'float' and str(n).isdigit() and (0 < size <= 5529600), rec
        return (str(n), size)

    def find_class(self, m, n):
        return {('collections', 'OrderedDict'): collections.OrderedDict, ('torch', 'FloatStorage'): 'float', ('torch._utils', '_rebuild_tensor_v2'): lambda s, o, sh, st, *args: (s, o, sh, st), ('numpy', 'dtype'): np.dtype, ('numpy.core.multiarray', 'scalar'): np.core.multiarray.scalar, ('_codecs', 'encode'): lambda s, enc: s.encode('latin1') if enc == 'latin1' else b''}[m, n]

def weights(root):
    w = {}
    with zipfile.ZipFile(_arquivo(root, 'Choi/model_final_checkpoint.model')) as z:
        name = next((n for n in z.namelist() if n.endswith('/data.pkl')))
        d = Numeric(io.BytesIO(z.read(name))).load()['state_dict']
        for key, ((n, num), off, shape, st) in d.items():
            assert math.prod(shape) == num and off == 0 and (len(shape) in (1, 5))
            a = np.frombuffer(z.read(name[:-4] + '/' + n), dtype='<f4').reshape(shape)
            assert tuple((v // 4 for v in a.strides)) == st and np.isfinite(a).all()
            x = torch.from_numpy(a.copy())
            if x.ndim == 5:
                x = x.contiguous(memory_format=torch.channels_last_3d)
            w[key] = x
    return w

@torch.inference_mode()
def predizer_choi(root, arr, shift, shape, centro, bc):
    W = weights(root)

    def bloco(x, n, s=1):
        x = F.conv3d(x, W[n + '.conv.weight'], W[n + '.conv.bias'], stride=s, padding=1)
        x = F.instance_norm(x, weight=W[n + '.instnorm.weight'], bias=W[n + '.instnorm.bias'], eps=1e-05)
        return F.leaky_relu(x, 0.01, inplace=True).contiguous(memory_format=torch.channels_last_3d)

    def unet(x):
        down = []
        for i in range(6):
            c = f'conv_blocks_context.{i}.'
            for j in range(2):
                x = bloco(x, c + (f'{j}.blocks.0' if i == 5 else 'blocks.' + str(j)), 1 if j or not i else 2 if i < 5 else (1, 2, 2))
            if i < 5:
                down.append(x)
        for i in range(5):
            x = F.conv_transpose3d(x, W[f'tu.{i}.weight'], stride=(1, 2, 2) if i == 0 else 2)
            x = torch.cat([x, down.pop()], 1)
            for j in range(2):
                x = bloco(x, f'conv_blocks_localization.{i}.{j}.blocks.0')
        return F.conv3d(x, W['seg_outputs.4.weight']).softmax(dim=1)

    class Rede(nn.Module):
        def forward(self, x):
            return unet(x)

    rede = na_placa(Rede().eval(), 'Choi', Path(root) / 'Choi/model_final_checkpoint.model')
    off = 1024
    flip = 't'
    w = 160
    step = np.array([5, 1.113, 1.113]) / 1.5
    depth = 64 if arr.shape[0] * 1.5 <= 330 else 80
    grid = np.array([depth, w, w])
    center = np.array([0, bc[1], centro[0]]) + shift
    center[0] = min((arr.shape[0] - 1) * 0.5, (depth - 1) * step[0] * 0.5)
    ratio = step * np.array([-1 if a in flip else 1 for a in 'zyx'])
    src = arr.astype('f4')
    outgrid = np.array([depth, w, w + 96])
    out = np.zeros((19, *outgrid), dtype='f4')
    base = center - (outgrid - 1) * 0.5 * ratio
    y = np.exp(-0.5 * ((np.arange(w) - w * 0.5) / (w * 0.15)) ** 2).astype('f4')
    tile = []
    for i in (0, 96):
        offset = base + i * ratio * np.array([0, 0, 1])
        a = ndi.affine_transform(src, np.diag(ratio), offset=offset, output_shape=tuple(grid), order=3, cval=-1024.0)
        a = (np.clip(a + off, 858, 1112) - 978.61743) / 64.079315
        if 't' in flip:
            a = a.transpose(0, 2, 1)
        prob = rede(torch.from_numpy(a.copy())[None, None].contiguous(memory_format=torch.channels_last_3d))[0].numpy()
        if 't' in flip:
            prob = prob.transpose(0, 1, 3, 2)
        out[:, :, :, i:i + w] += prob * y
        tile.append(prob.argmax(0).astype('u1'))
        del prob
    final = ndi.affine_transform(out.argmax(0).astype('u1'), np.diag(1 / ratio), offset=(shift - base) / ratio, output_shape=shape, order=0)
    return final

def recorte(il, bl):
    if not il.any() or not bl.any():
        raise ValueError('Faltam referências vasculares ou vesicais.')
    mid = np.rint(np.median(np.array(il.nonzero()), axis=1)).astype(int)
    bc = np.rint(np.median(np.array(bl.nonzero()), axis=1)).astype(int)
    mid[2] -= 16
    mid[1] = (mid[1] + bc[1]) // 2
    half = np.array([95, 90, 93])
    lo = np.maximum(0, mid - half)
    hi = np.minimum(il.shape, mid + half)
    return (tuple((slice(a, b) for a, b in zip(lo, hi))), mid - lo, bc - lo, lo)
