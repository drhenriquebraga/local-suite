# -*- coding: utf-8 -*-
import numpy as np
from scipy import ndimage

VERSAO_LIB = "1.0"

LADOS = ("ant", "post", "esq", "dir", "sup", "inf")
_OPOSTO = {"ant": "post", "post": "ant", "esq": "dir", "dir": "esq",
           "sup": "inf", "inf": "sup"}
_ATALHOS = {"lat": ("esq", "dir"), "ap": ("ant", "post"), "si": ("sup", "inf"),
            "cc": ("sup", "inf")}


class Grade(object):

    def __init__(self, spacing_zyx, sentido=("sup", "post", "esq"), z0=None):
        sp = tuple(float(v) for v in spacing_zyx)
        if len(sp) != 3 or min(sp) <= 0:
            raise ValueError("spacing_zyx invalido: %r" % (spacing_zyx,))
        st = tuple(str(s).lower() for s in sentido)
        if len(st) != 3 or any(s not in LADOS for s in st):
            raise ValueError("sentido invalido: %r" % (sentido,))
        self.spacing = sp
        self.sentido = st
        self.z0 = None if z0 is None else float(z0)

    def altura(self, corte):
        """Altura do corte na coordenada do paciente, em mm; None quando a grade não sabe onde a série começa."""
        if self.z0 is None or self.sentido[0] not in ("sup", "inf"):
            return None
        return self.z0 + (1 if self.sentido[0] == "sup" else -1) * self.spacing[0] * float(corte)

    def eixo_sinal(self, lado):
        lado = str(lado).lower()
        if lado not in LADOS:
            raise ValueError("direcao desconhecida: %r (use %s)" % (lado, ", ".join(LADOS)))
        for eixo, s in enumerate(self.sentido):
            if s == lado:
                return eixo, 1
            if _OPOSTO[s] == lado:
                return eixo, -1
        raise ValueError("direcao %r nao mapeada pelo sentido %r" % (lado, self.sentido))

    def mm_para_voxels(self, mm, eixo):
        return int(round(float(mm) / self.spacing[eixo]))

    @property
    def volume_voxel_mm3(self):
        return self.spacing[0] * self.spacing[1] * self.spacing[2]

    @classmethod
    def de_sitk(cls, imagem):
        sp = imagem.GetSpacing()
        d = list(imagem.GetDirection())
        eixo_lps = ({1: "esq", -1: "dir"}, {1: "post", -1: "ant"}, {1: "sup", -1: "inf"})
        sentido_xyz = []
        for j in range(3):
            coluna = [d[0 * 3 + j], d[1 * 3 + j], d[2 * 3 + j]]
            i_dom = int(np.argmax(np.abs(coluna)))
            sentido_xyz.append(eixo_lps[i_dom][1 if coluna[i_dom] >= 0 else -1])
        return cls((sp[2], sp[1], sp[0]), tuple(reversed(sentido_xyz)), imagem.GetOrigin()[2])

    def __repr__(self):
        return "Grade(spacing_zyx=%r, sentido=%r)" % (self.spacing, self.sentido)


def _bool(mask):
    a = np.asarray(mask)
    if a.ndim != 3:
        raise ValueError("mascara deve ser 3D (z,y,x); recebi ndim=%d" % a.ndim)
    return a.astype(bool, copy=False)


def _normalizar_margem(mm, permitir_zero=True):
    lados = dict((l, 0.0) for l in LADOS)
    if isinstance(mm, (int, float)):
        for l in LADOS:
            lados[l] = float(mm)
    elif isinstance(mm, dict):
        for chave, valor in mm.items():
            k = str(chave).lower()
            if k in ("iso", "todos"):
                alvos = LADOS
            elif k in _ATALHOS:
                alvos = _ATALHOS[k]
            elif k in ("lat_esq", "lateral_esq"):
                alvos = ("esq",)
            elif k in ("lat_dir", "lateral_dir"):
                alvos = ("dir",)
            elif k in LADOS:
                alvos = (k,)
            else:
                raise ValueError("chave de margem desconhecida: %r" % (chave,))
            for a in alvos:
                lados[a] = float(valor)
    else:
        raise TypeError("margem deve ser numero ou dict; recebi %s" % type(mm).__name__)
    for l, v in lados.items():
        if v < 0:
            raise ValueError("margem negativa em %r (use contrair)" % l)
    if not permitir_zero and max(lados.values()) <= 0:
        raise ValueError("margem toda zero")
    return lados


def _espelhar_margem(lados):
    return dict((_OPOSTO[l], v) for l, v in lados.items())


def _limites(mask):
    if hasattr(type(mask), "limites_ativos"):
        return mask.limites_ativos()
    m = np.asarray(mask)
    if m.ndim != 3:
        achou = np.where(m)
        if len(achou[0]) == 0:
            return None
        return tuple((int(a.min()), int(a.max())) for a in achou)
    zs = np.flatnonzero(m.any(axis=(1, 2)))
    if not len(zs):
        return None
    plano = m[int(zs[0]):int(zs[-1]) + 1].any(axis=0)
    ys = np.flatnonzero(plano.any(axis=1))
    xs = np.flatnonzero(plano.any(axis=0))
    return ((int(zs[0]), int(zs[-1])), (int(ys[0]), int(ys[-1])),
            (int(xs[0]), int(xs[-1])))


def _bbox_folgado(mask, folga_voxels):
    lim = _limites(mask)
    if lim is None:
        return None
    cortes = []
    for eixo in range(3):
        lo = lim[eixo][0] - int(folga_voxels[eixo])
        hi = lim[eixo][1] + int(folga_voxels[eixo]) + 1
        cortes.append(slice(max(0, lo), min(mask.shape[eixo], hi)))
    return tuple(cortes)


FOLGA_DA_CONFERENCIA = 1


def volume_de_voxels(n, grade):
    return float(n) * grade.volume_voxel_mm3 / 1000.0


class Caixas(object):

    def __init__(self, masks, folga=FOLGA_DA_CONFERENCIA):
        self._masks = masks
        self.folga = folga
        self._memo = {}

    def _calcular(self, nome):
        orig = self._masks[nome]
        m = orig if hasattr(type(orig), "recorte") else _bool(orig)
        lim = _limites(m)
        if lim is None:
            cx = None
            n = 0
        elif self.folga is None:
            cx = (slice(None),) * m.ndim
            n = int(m.sum())
        else:
            f = int(self.folga)
            cx = tuple(slice(max(0, lim[e][0] - f),
                             min(m.shape[e], lim[e][1] + f + 1))
                       for e in range(3))
            n = int(m.sum()) if hasattr(type(m), "recorte") else int(m[cx].sum())
        self._memo[nome] = (orig, m, cx, n, lim)
        return self._memo[nome]

    def _item(self, nome):
        memo = self._memo.get(nome)
        if memo is not None and memo[0] is self._masks[nome]:
            return memo
        return self._calcular(nome)

    def de(self, nome):
        _o, m, cx, n, _l = self._item(nome)
        return m, cx, n

    def justa(self, nome):
        lim = self._item(nome)[4]
        if lim is None:
            return None
        return [(a, b + 1) for a, b in lim]

    def cru(self, nome):
        orig, _m, cx, _n, _l = self._item(nome)
        if cx is None:
            return None
        return orig[cx] if hasattr(type(orig), "recorte") else np.asarray(orig)[cx]


def _caixa_comum(mascaras, folga_voxels):
    limites = None
    for m in mascaras:
        caixa = _bbox_folgado(m, folga_voxels)
        if caixa is None:
            continue
        if limites is None:
            limites = [[c.start, c.stop] for c in caixa]
        else:
            for eixo in range(3):
                limites[eixo][0] = min(limites[eixo][0], caixa[eixo].start)
                limites[eixo][1] = max(limites[eixo][1], caixa[eixo].stop)
    if limites is None:
        return None
    return tuple(slice(lo, hi) for lo, hi in limites)


_VOXELS_EDT_DIRETA = 512 * 1024
_BYTES_CAMPO_EM_RAM = 32 * 1024 ** 2


def _exigir_reserva(nbytes, acao):
    import radai_cleaner
    mem = radai_cleaner.memoria_da_estacao()
    disponivel = min(mem.get("livre_mb") or 0, mem.get("commit_livre_mb") or 0) * 1024**2
    if disponivel < nbytes + 256 * 1024**2:
        raise MemoryError("reserva insuficiente para " + acao)


def _campo(forma, dtype, limite_em_ram=None):
    nbytes = int(np.prod(forma, dtype=np.int64)) * np.dtype(dtype).itemsize
    if nbytes <= (_BYTES_CAMPO_EM_RAM if limite_em_ram is None else limite_em_ram):
        return np.zeros(forma, dtype=dtype)
    import tempfile
    import shutil
    import os
    import radai_archive
    pasta = os.path.realpath(radai_archive.pasta_temporaria_local(marcar_ambiente=False))
    if radai_archive.em_pasta_sincronizada(pasta)[0] or radai_archive._e_rede(pasta):
        raise MemoryError("o calculo precisa de uma pasta temporaria local sem sincronizacao")
    # GUARDA: arquivos temporários de cálculo clínico ficam no disco local e
    # são excluídos pelo sistema quando o último mapeamento é fechado.
    if os.name == "nt":
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(os.path.splitdrive(pasta)[0] + "\\") != 3:
            raise MemoryError("o calculo precisa de uma pasta temporaria em disco local")
    if shutil.disk_usage(pasta).free < nbytes + 128 * 1024 ** 2:
        raise MemoryError("espaco temporario local insuficiente para o campo (%d MiB)"
                          % ((nbytes + 1048575) // 1048576))
    try:
        with tempfile.TemporaryFile(dir=pasta) as f:
            return np.memmap(f, dtype=dtype, mode="w+", shape=forma)
    except OSError as exc:
        raise MemoryError("nao foi possivel reservar o campo em disco local") from exc


def distancia_edt(mask, spacing):
    m = np.asarray(mask, dtype=bool)
    if m.size <= _VOXELS_EDT_DIRETA:
        return ndimage.distance_transform_edt(m, sampling=spacing)
    # GUARDA: o núcleo da SciPy instalada é o mesmo da função pública. A
    # entrada binária já está pronta. A função pública expande até essa entrada
    # para int64 e monta três grades float64 inteiras para obter as distâncias.
    try:
        from scipy.ndimage._nd_image import euclidean_feature_transform
    except ImportError:
        euclidean_feature_transform = None
    esp = np.ascontiguousarray(spacing, dtype=np.float64)
    indices = _campo((m.ndim,) + m.shape, np.int32)
    if euclidean_feature_transform is None:
        # GUARDA: a API pública de outras versões pode materializar um
        # int64 por voxel para a entrada. Só a use com reserva para essa cópia.
        _exigir_reserva(m.size * 12, "a EDT publica da SciPy instalada")
        ndimage.distance_transform_edt(m, sampling=esp, return_distances=False,
                                       return_indices=True, indices=indices)
    else:
        euclidean_feature_transform(m.view(np.int8), esp, indices)
    dist = _campo(m.shape, np.float64)
    passo = max(1, _VOXELS_EDT_DIRETA // max(1, int(np.prod(m.shape[1:]))))
    for z in range(0, len(m), passo):
        fim = min(z + passo, len(m))
        out = dist[z:fim]
        for eixo in range(m.ndim):
            forma = [1] * m.ndim
            forma[eixo] = -1
            coord = (np.arange(z, fim) if eixo == 0 else np.arange(m.shape[eixo]))
            delta = np.subtract(indices[eixo, z:fim], coord.reshape(forma), dtype=np.float64)
            np.multiply(delta, esp[eixo], out=delta)
            np.square(delta, out=delta)
            if eixo == 0:
                out[...] = delta
            else:
                np.add(out, delta, out=out)
            del delta
        np.sqrt(out, out=out)
    return dist


def _dilatar_elipsoide(sub, raios_mm, spacing):
    if max(raios_mm) <= 0:
        return sub
    amostragem = []
    for eixo in range(3):
        r = raios_mm[eixo]
        amostragem.append(spacing[eixo] / r if r > 0 else 1.0e9)
    if sub.size <= _VOXELS_EDT_DIRETA:
        return ndimage.distance_transform_edt(~sub, sampling=amostragem) <= 1.0
    # GUARDA: somente vizinhos no raio físico podem alterar o limiar. A
    # sobreposição inclui esses vizinhos também na costura de dois blocos.
    halo = int(np.ceil(raios_mm[0] / spacing[0]))
    passo = max(1, _VOXELS_EDT_DIRETA // max(1, int(np.prod(sub.shape[1:]))))
    saida = np.zeros_like(sub)
    for z in range(0, len(sub), passo):
        fim = min(len(sub), z + passo)
        lo, hi = max(0, z - halo), min(len(sub), fim + halo)
        bloco = sub[lo:hi]
        if bloco.any():
            dist = distancia_edt(~bloco, amostragem)
            saida[z:fim] = dist[z-lo:fim-lo] <= 1.0
            del dist
    return saida


def _estender_unidirecional(sub, eixo, sinal, mm, spacing):
    n = int(round(float(mm) / spacing[eixo]))
    if n <= 0:
        return sub
    tam = n + 1
    origem = n - tam // 2 if sinal > 0 else -(tam // 2)
    saida = ndimage.maximum_filter1d(sub.astype(np.uint8), size=tam, axis=eixo,
                                     origin=origem, mode="constant", cval=0)
    return saida.astype(bool)


def _aplicar_margem(mask, lados, grade):
    mask = _bool(mask)
    if not mask.any() or max(lados.values()) <= 0:
        return mask.copy()

    raios = [0.0, 0.0, 0.0]
    extras = []
    for lado in LADOS:
        eixo, sinal = grade.eixo_sinal(lado)
        oposto = lados[_OPOSTO[lado]]
        raios[eixo] = min(lados[lado], oposto)
        if lados[lado] > oposto:
            extras.append((eixo, sinal, lados[lado] - oposto))

    folga = [int(np.ceil(max(lados.values()) / grade.spacing[e])) + 2 for e in range(3)]
    caixa = _bbox_folgado(mask, folga)
    sub = mask[caixa]

    sub = _dilatar_elipsoide(sub, raios, grade.spacing)
    for eixo, sinal, mm in extras:
        sub = _estender_unidirecional(sub, eixo, sinal, mm, grade.spacing)

    saida = np.zeros_like(mask)
    saida[caixa] = sub
    return saida


def expandir(mask, mm, grade):
    return _aplicar_margem(mask, _normalizar_margem(mm), grade)


_VOXELS_FINOS = 4 * 1024 ** 2
_LONGE = 2.0


def _raios_e_extras(lados, grade):
    """Margem por eixo comum aos dois lados e o que sobra só de um lado, como em `_aplicar_margem`."""
    raios, extras = [0.0, 0.0, 0.0], []
    for lado in LADOS:
        eixo, sinal = grade.eixo_sinal(lado)
        oposto = lados[_OPOSTO[lado]]
        raios[eixo] = min(lados[lado], oposto)
        if lados[lado] > oposto:
            extras.append((eixo, sinal, lados[lado] - oposto))
    return raios, extras


def _ate_a_borda(fina, amostragem):
    """Distância de cada voxel de fora até a borda da máscara, em unidades de `amostragem`; zero dentro."""
    dist, passos = ndimage.distance_transform_edt(~fina, sampling=amostragem, return_indices=True)
    dist = dist.astype(np.float32)
    n2 = np.zeros(fina.shape, dtype=np.float32)
    for eixo, n in enumerate(fina.shape):
        forma = [1, 1, 1]
        forma[eixo] = n
        passos[eixo] -= np.arange(n, dtype=passos.dtype).reshape(forma)
        n2 += np.square(passos[eixo], dtype=np.float32)
    # GUARDA: a EDT vai de centro a centro, e a borda fica meio voxel antes do
    # centro de dentro. Sem o desconto a margem sai curta.
    dist *= 1.0 - 0.5 / np.sqrt(np.maximum(n2, 1.0))
    return dist


def _campo_fino(m, raios, extras, spacing, sub):
    """Campo da margem na grade fina: 1 é a borda pedida, menor que 1 é dentro dela."""
    fina = ndimage.zoom(m.astype(np.float32), sub, order=1, mode="nearest", grid_mode=True) >= 0.5
    if max(raios) > 0:
        campo = _ate_a_borda(fina, [s / sub / r if r > 0 else 1.0e9 for s, r in zip(spacing, raios)])
        np.minimum(campo, _LONGE, out=campo)
    else:
        campo = np.where(fina, np.float32(0), np.float32(_LONGE))
    for eixo, sinal, mm in extras:
        n = int(round(mm * sub / spacing[eixo]))
        if n > 0:
            tam = n + 1
            campo = ndimage.minimum_filter1d(campo, size=tam, axis=eixo, mode="constant", cval=_LONGE,
                                             origin=n - tam // 2 if sinal > 0 else -(tam // 2))
    return campo


def _aneis_do_campo(plano, z, y0, x0, sub):
    from skimage.measure import find_contours
    if plano.min() > 1.0:
        return
    meio = sub // 2
    for p in find_contours(np.pad(plano, 1, constant_values=_LONGE), 1.0):
        p = p[:-1] - 1
        if len(p) < 3:
            continue
        xy = np.column_stack(((p[:, 1] - meio) / sub + x0, (p[:, 0] - meio) / sub + y0))
        viz = np.roll(xy, -1, axis=0)
        yield z, xy, 0.5 * float(np.dot(xy[:, 0], viz[:, 1]) - np.dot(viz[:, 0], xy[:, 1]))


def expandir_fino(mask, mm, grade, sub=3, aneis=None):
    """A margem de `expandir` medida em grade `sub` vezes mais fina, sem perder o que é menor que o pixel.

    Devolve a máscara na grade nativa: entra o voxel cujo centro cai dentro da margem. Com uma lista em `aneis`, põe
    nela o contorno tirado do próprio campo, em (corte, pontos (x, y) em índice contínuo, área em pixels), no formato e
    no sentido de `radai_lung_vasos.contornos`: área negativa no anel de fora e positiva em furo.
    """
    # GUARDA: só com `sub` ímpar o centro de cada voxel nativo coincide com um centro da grade fina.
    if int(sub) != sub or sub < 1 or not int(sub) % 2:
        raise ValueError("sub deve ser inteiro impar; recebi %r" % (sub,))
    sub, meio = int(sub), int(sub) // 2
    lados = _normalizar_margem(mm)
    mask = _bool(mask)
    if not mask.any():
        return mask.copy()
    raios, extras = _raios_e_extras(lados, grade)
    halo = [int(np.ceil(max(lados.values()) / s)) + 1 for s in grade.spacing]
    caixa = _bbox_folgado(mask, halo)
    forma = [c.stop - c.start for c in caixa]
    # GUARDA: o cálculo anda em blocos com sobreposição do tamanho da margem; o pico de memória não segue a estrutura.
    bloco = list(forma)
    while np.prod([(b + 2 * h) * sub for b, h in zip(bloco, halo)], dtype=np.int64) > _VOXELS_FINOS:
        eixo = max(range(3), key=lambda k: bloco[k] / float(halo[k]))
        if bloco[eixo] <= 2 * halo[eixo]:
            break
        bloco[eixo] = (bloco[eixo] + 1) // 2
    saida = np.zeros_like(mask)
    for z0 in range(0, forma[0], bloco[0]):
        planos = None
        if aneis is not None:
            planos = np.full((min(bloco[0], forma[0] - z0), forma[1] * sub, forma[2] * sub), _LONGE, dtype=np.float32)
        for y0 in range(0, forma[1], bloco[1]):
            for x0 in range(0, forma[2], bloco[2]):
                de = [c.start + i for c, i in zip(caixa, (z0, y0, x0))]
                ate = [min(d + b, c.stop) for d, b, c in zip(de, bloco, caixa)]
                lo = [max(0, d - h) for d, h in zip(de, halo)]
                m = mask[tuple(slice(i, a + h) for i, a, h in zip(lo, ate, halo))]
                if not m.any():
                    continue
                campo = _campo_fino(m, raios, extras, grade.spacing, sub)
                campo = campo[tuple(slice((d - i) * sub, (a - i) * sub) for d, i, a in zip(de, lo, ate))][meio::sub]
                saida[tuple(slice(d, a) for d, a in zip(de, ate))] = campo[:, meio::sub, meio::sub] <= 1.0
                if planos is not None:
                    planos[:, y0 * sub:y0 * sub + campo.shape[1], x0 * sub:x0 * sub + campo.shape[2]] = campo
        for k in range(0 if planos is None else len(planos)):
            aneis.extend(_aneis_do_campo(planos[k], caixa[0].start + z0 + k, caixa[1].start, caixa[2].start, sub))
    return saida


def contrair(mask, mm, grade):
    mask = _bool(mask)
    lados = _normalizar_margem(mm)
    if max(lados.values()) <= 0 or not mask.any():
        return mask.copy()
    folga = [int(np.ceil(max(lados.values()) / grade.spacing[e])) + 2 for e in range(3)]
    caixa = _bbox_folgado(mask, folga)
    sub = mask[caixa]
    fora = _aplicar_margem(~sub, _espelhar_margem(lados), grade)
    saida = np.zeros_like(mask)
    saida[caixa] = ~fora
    return saida


def abrir_pontes(mask, tamanho=2):
    mask = _bool(mask)
    n = max(1, int(tamanho))
    if not mask.any():
        return mask.copy()
    saida = mask
    for eixo in (0, 1, 2):
        forma = [1, 1, 1]
        forma[eixo] = n
        el = np.ones(tuple(forma), dtype=bool)
        saida = ndimage.binary_opening(saida, structure=el)
    return saida


_VIZINHANCA_CC3D = {
    ndimage.generate_binary_structure(3, ordem).tobytes(): vizinhos
    for ordem, vizinhos in ((1, 6), (2, 18), (3, 26))
}


def rotular(mask, estrutura=None):



    if (isinstance(mask, np.ndarray) and mask.dtype == np.bool_
            and mask.ndim == 3 and 0 < mask.size <= _BYTES_CAMPO_EM_RAM // 4):
        vizinhos = 6
        if estrutura is not None:
            e = np.asarray(estrutura, dtype=bool)
            vizinhos = _VIZINHANCA_CC3D.get(e.tobytes()) if e.shape == (3, 3, 3) else None
        if vizinhos is not None:
            try:
                from cc3d import connected_components
            except (ImportError, OSError):
                pass
            else:
                rotulos, n = connected_components(
                    np.ascontiguousarray(mask), connectivity=vizinhos,
                    out_dtype=np.uint32, return_N=True)
                return rotulos.view(np.int32), int(n)
    rotulos = _campo(mask.shape, np.int32)
    n = ndimage.label(mask, structure=estrutura, output=rotulos)
    return rotulos, n


def rotulos_em(rotulos, indices):
    maximo = int(rotulos.max()) if rotulos.size else 0
    tabela = np.zeros(maximo + 1, dtype=bool)
    ids = np.asarray(list(indices), dtype=np.intp)
    tabela[ids[(ids >= 0) & (ids <= maximo)]] = True
    retorno = _campo(rotulos.shape, np.bool_)
    passo = max(1, 524288 // max(1, int(np.prod(rotulos.shape[1:]))))
    for z in range(0, len(rotulos), passo):
        retorno[z:z + passo] = tabela[rotulos[z:z + passo]]
    return retorno


def contagens_dos_rotulos(rotulos, n, selecionar=None):
    contagens = np.zeros(int(n) + 1, dtype=np.int64)
    passo = max(1, 524288 // max(1, int(np.prod(rotulos.shape[1:]))))
    for z in range(0, rotulos.shape[0], passo):
        bloco = rotulos[z:z + passo]
        if selecionar is not None:
            bloco = bloco[selecionar[z:z + passo]]
        hist = np.bincount(bloco.ravel())
        contagens[:len(hist)] += hist
    return contagens


def maior_componente(mask, conectividade=1, abrir=0):
    mask = _bool(mask)
    if int(abrir or 0) > 0:
        if not mask.any():
            return mask.copy()
        aberta = abrir_pontes(mask, int(abrir))
        if aberta.any():
            mask = aberta
    return maior_componente_e_contagem(mask, conectividade)[0]


def maior_componente_e_contagem(mask, conectividade=1):
    """Retorna a maior componente e o número original de componentes."""
    mask = _bool(mask)
    caixa = _bbox_folgado(mask, (0, 0, 0))
    if caixa is None:
        return mask.copy(), 0
    estrutura = ndimage.generate_binary_structure(3, int(conectividade))
    local = mask[caixa]
    rotulos, n = rotular(local, estrutura)
    if n <= 1:
        return mask.copy(), n
    contagens = contagens_dos_rotulos(rotulos, n)
    contagens[0] = 0
    saida = np.zeros_like(mask)
    saida[caixa] = rotulos == int(np.argmax(contagens))
    return saida, n


def preencher_buracos(mask, por_fatia=True, triplanar=False):
    mask = _bool(mask)
    if not mask.any():
        return mask.copy()
    if triplanar:
        saida = mask.copy()
        for eixo in (0, 1, 2):
            v = np.moveaxis(saida, eixo, 0)
            cheio = np.zeros_like(v)
            for i in range(v.shape[0]):
                if v[i].any():
                    cheio[i] = ndimage.binary_fill_holes(v[i])
            saida = np.moveaxis(cheio, 0, eixo)
        return saida
    if not por_fatia:
        return ndimage.binary_fill_holes(mask)
    saida = np.zeros_like(mask)
    for z in range(mask.shape[0]):
        if mask[z].any():
            saida[z] = ndimage.binary_fill_holes(mask[z])
    return saida


def espessura_mm(mask, grade):
    caixa = _bbox_folgado(mask, (1, 1, 1))
    if caixa is None:
        return 0.0
    d = distancia_edt(mask[caixa], grade.spacing)
    return float(d.max())


def _n_maiores(campo, alvo_voxels):
    n = int(alvo_voxels)
    plano = campo.ravel()
    if n <= 0:
        return np.zeros(campo.shape, dtype=bool)
    if n >= plano.size:
        return np.ones(campo.shape, dtype=bool)
    if plano.nbytes > _BYTES_CAMPO_EM_RAM:
        copia = _campo(plano.shape, plano.dtype)
        copia[:] = plano
        copia.partition(plano.size - n)
        corte = copia[plano.size - n].item()
        del copia
        fora = plano >= corte
        if np.count_nonzero(fora) == n:
            return fora.reshape(campo.shape)
        # GUARDA: no empate que atravessa o corte, a ordem exata do
        # argpartition original define quais pixels entram no contorno.
        del fora
        indices_bytes = plano.size * np.dtype(np.intp).itemsize
        if indices_bytes > 32 * 1024**2:
            _exigir_reserva(indices_bytes + plano.size, "o desempate do contorno")
    idx = np.argpartition(plano, plano.size - n)[plano.size - n:]
    fora = np.zeros(plano.size, dtype=bool)
    fora[idx] = True
    return fora.reshape(campo.shape)


from typing import NamedTuple

class Fina(NamedTuple):
    raio: float


def distancia_com_sinal(mask, grade, raio_inscrito=None, parar_se_fina_mm=None):
    m = _bool(mask)
    dentro = distancia_edt(m, grade.spacing)
    if raio_inscrito is not None or parar_se_fina_mm is not None:
        raio = float(dentro.max()) if dentro.size else 0.0
        if raio_inscrito is not None:
            raio_inscrito.append(raio)
        if parar_se_fina_mm is not None and 0 < raio < parar_se_fina_mm:
            return Fina(raio)
    fora = distancia_edt(~m, grade.spacing)
    np.subtract(fora, dentro, out=fora)
    return fora


def suavizar(mask, mm, grade, limiar=None, preservar_volume=True,
             ancora="centro", mediana=False, compactar=None,
             raio_inscrito=None, parar_se_fina_mm=None):
    if not hasattr(type(mask), "recorte"):
        mask = _bool(mask)
    if not mask.any() or float(mm) <= 0:
        return compactar.de(mask) if compactar else mask.copy()

    efetivo = float(mm)
    anc = str(ancora or "centro").lower()
    desloca_mm = 0.0
    if anc == "externo":
        desloca_mm = efetivo / 2.0
    elif anc == "interno":
        desloca_mm = -efetivo / 2.0

    folga = [int(np.ceil(3 * efetivo / grade.spacing[e])) + 2 for e in range(3)]
    caixa = _bbox_folgado(mask, folga)
    recorte = mask[caixa]
    alvo = int(recorte.sum())
    if desloca_mm:
        sup = int(_superficie(recorte).sum())
        alvo = max(1, int(round(alvo + sup * desloca_mm /
                                float(min(grade.spacing)))))

    campo = distancia_com_sinal(recorte, grade, raio_inscrito, parar_se_fina_mm)
    if isinstance(campo, Fina):
        return campo
    if mediana:
        k = [max(1, int(round(efetivo / grade.spacing[e]))) for e in range(3)]
        k = [v + 1 if v % 2 == 0 else v for v in k]
        if max(k) > 1:
            campo = ndimage.median_filter(campo, size=k, mode="nearest")
    sigma = [efetivo / grade.spacing[e] for e in range(3)]
    ndimage.gaussian_filter(campo, sigma=sigma, output=campo)

    if preservar_volume:
        np.negative(campo, out=campo)
        saida_caixa = _n_maiores(campo, alvo)
    else:
        saida_caixa = campo < 0.0

    if not saida_caixa.any():
        return compactar.de(mask) if compactar else mask.copy()

    if compactar is not None:
        roi = _limites(saida_caixa)
        sub = tuple(slice(lo, hi + 1) for lo, hi in roi)
        global_roi = tuple(slice(c.start + s.start, c.start + s.stop)
                           for c, s in zip(caixa, sub))
        return compactar(mask.shape, global_roi, saida_caixa[sub].copy())
    saida = np.zeros(mask.shape, dtype=bool)
    saida[caixa] = saida_caixa
    return saida


TAUBIN_LAMBDA = 0.60
TAUBIN_MU = -0.64
TAUBIN_PASSOS = 8
MIN_PONTOS_SUAVIZAR = 8




def _nucleo_taubin(passos=TAUBIN_PASSOS):
    nucleo = np.ones(1, dtype=np.float64)
    for _ in range(passos):
        for fator in (TAUBIN_LAMBDA, TAUBIN_MU):
            nucleo = np.convolve(nucleo, (fator / 2, 1 - fator, fator / 2))
    return nucleo


_NUCLEO_TAUBIN = _nucleo_taubin()
_NUCLEO_LEVE = _nucleo_taubin(2)


def suavizar_anel_de_entrega(xy, leve=False):
    from scipy.ndimage import convolve1d
    nucleo = _NUCLEO_LEVE if leve else _NUCLEO_TAUBIN
    return convolve1d(np.asarray(xy, dtype=np.float64), nucleo, axis=0, mode="wrap")


def suavizar_poligono(pontos, passos=TAUBIN_PASSOS, lam=TAUBIN_LAMBDA,
                      mu=TAUBIN_MU, fechado=True):
    p = np.asarray(pontos, dtype=np.float64)
    if p.ndim != 2 or p.shape[0] < MIN_PONTOS_SUAVIZAR:
        return np.asarray(pontos, dtype=np.float64)
    ordem = np.arange(p.shape[0])
    ant, prox = np.roll(ordem, 1), np.roll(ordem, -1)
    for _ in range(int(passos)):
        for fator in (lam, mu):
            if fechado:
                viz = (p[ant] + p[prox]) / 2.0
                p = p + fator * (viz - p)
            else:
                viz = p.copy()
                viz[1:-1] = (p[:-2] + p[2:]) / 2.0
                d = fator * (viz - p)
                d[0] = d[-1] = 0.0
                p = p + d
    return p


MITER_MAX = 2.0


def expandir_meio_pixel(pontos, dx, dy, fechado=True, furo=False):
    p = np.asarray(pontos, dtype=np.float64)
    if p.ndim != 2 or p.shape[1] != 2 or p.shape[0] < 3:
        return np.asarray(pontos, dtype=np.float64)
    dx, dy = abs(float(dx)) / 2.0, abs(float(dy)) / 2.0
    if dx <= 0 and dy <= 0:
        return p.copy()

    esc = np.array([dx if dx > 0 else 1.0, dy if dy > 0 else 1.0])
    q = p / esc

    giro = sentido_poligono(q)
    if not giro:
        return p.copy()
    fora = float(giro)
    # GUARDA: o contorno de um furo passa pelos centros do material; o fora
    # dele e para dentro do proprio poligono, senao o anel perde uma volta.
    if furo:
        fora = -fora

    d = np.roll(q, -1, axis=0) - q if fechado else np.vstack(
        [q[1:] - q[:-1], (q[-1] - q[-2])[None, :]])
    comp = np.hypot(d[:, 0], d[:, 1])
    bom = comp > 1e-12
    if not bom.any():
        return p.copy()
    n = np.zeros_like(d)
    n[bom, 0] = fora * d[bom, 1] / comp[bom]
    n[bom, 1] = -fora * d[bom, 0] / comp[bom]
    if not bom.all():
        for i in range(len(n)):
            if not bom[i]:
                n[i] = n[i - 1]

    ant = np.roll(n, 1, axis=0)
    soma = ant + n
    denom = 1.0 + (ant * n).sum(axis=1)
    desl = np.zeros_like(soma)
    seguro = denom > 1e-6
    desl[seguro] = soma[seguro] / denom[seguro][:, None]
    desl[~seguro] = ant[~seguro]
    comp_d = np.hypot(desl[:, 0], desl[:, 1])
    corta = comp_d > MITER_MAX
    if corta.any():
        desl[corta] = desl[corta] / comp_d[corta][:, None] * MITER_MAX
    return (q + desl) * esc


def reduzir_vertices_do_anel(pontos, tolerancia_mm=0.12, passes=1):
    """Retira amostras intercaladas se o erro da corda e a área permitem."""
    original = np.asarray(pontos, dtype=np.float64)
    atual = original
    if len(atual) < 12 or not np.isfinite(atual).all():
        return original
    area = area_poligono(original)
    if area <= 0:
        return original
    for _ in range(passes):
        if len(atual) < 12:
            break
        indices = np.arange(1, len(atual) - 1, 2)
        a = atual[indices - 1, :2]
        b = atual[indices + 1, :2] - a
        v = atual[indices, :2] - a
        vv = (b * b).sum(axis=1)

        t = (v * b).sum(axis=1) / np.maximum(vv, 1e-20)
        erro2 = ((v - t[:, None] * b) ** 2).sum(axis=1)
        tirar = (t > 0) & (t < 1) & (erro2 <= (tolerancia_mm / passes) ** 2)
        manter = np.ones(len(atual), dtype=bool)
        manter[indices[tirar]] = False
        novo = atual[manter]
        if len(novo) == len(atual) or abs(area_poligono(novo) - area) > 0.005 * area:
            break
        atual = novo
    return atual


def reduzir_anel_por_orcamento(pontos, fracao, tolerancia_mm):
    """Simplifica na grade física e guarda a área, o sentido e o erro de corda."""
    import cv2
    p = np.asarray(pontos, dtype=np.float64)
    if len(p) < 12 or not np.isfinite(p).all():
        return p
    xy = np.ascontiguousarray(p[:, :2] - p[0, :2])
    entrada = xy.astype(np.float32)
    area = cv2.contourArea(entrada, oriented=True)
    area_abs = abs(area)
    if area_abs < 4 or np.min(np.ptp(xy, axis=0)) < 1.0:
        return p

    if area_abs < 40:
        tolerancia_mm = min(tolerancia_mm, 0.10)
    alvo = max(8, int(np.ceil(fracao * len(p))))
    reduzido = cv2.approxPolyDP(entrada, tolerancia_mm, True).reshape(-1, 2)


    chaves = entrada.view(np.int64).ravel()
    ordem = np.argsort(chaves)
    ordenadas = chaves[ordem]
    if np.any(ordenadas[1:] == ordenadas[:-1]):
        return p
    selecionados = np.union1d(0, ordem[np.searchsorted(ordenadas, reduzido.view(np.int64).ravel())])
    n = len(p)
    if len(selecionados) < 3:
        return p
    if len(selecionados) < alvo:

        lacunas = np.diff(selecionados, append=n) - 1
        disponiveis = int(lacunas.sum())
        quotas = lacunas * ((alvo - len(selecionados)) / disponiveis)
        extras = np.floor(quotas).astype(int)
        sobra = alvo - len(selecionados) - int(extras.sum())
        if sobra:
            extras[np.argsort(extras - quotas, kind="stable")[:sobra]] += 1
        trechos = np.repeat(np.arange(len(extras)), extras)
        pos = np.arange(len(trechos)) - np.repeat(np.cumsum(extras)-extras, extras) + 1
        novos = selecionados[trechos] + (pos * (lacunas[trechos]+1)) // (extras[trechos]+1)
        selecionados = np.sort(np.concatenate((selecionados, novos)))
    if len(selecionados) == n:
        return p


    for _ in range(4):
        tam = np.diff(selecionados, append=n)
        inicio = np.repeat(selecionados, tam)
        fim = np.repeat(np.roll(selecionados, -1), tam)

        direcao = p[fim] - p[inicio]
        v = p - p[inicio]
        fator = np.einsum("ij,ij->i", v, direcao) / np.maximum(1e-20, np.einsum("ij,ij->i", direcao, direcao))
        erro = v - direcao * np.clip(fator, 0, 1)[:, None]
        dist2 = np.einsum("ij,ij->i", erro, erro)
        fora = np.flatnonzero(dist2 > tolerancia_mm**2)
        if not len(fora):
            break
        selecionados = np.union1d(selecionados, fora)
    else:
        return p
    area_final = cv2.contourArea(entrada[selecionados], oriented=True)
    limite_area = 0.005 * area_abs
    if abs(area_final - area) > limite_area:


        seguinte = np.roll(xy, -1, axis=0)
        produto = xy[:, 0] * seguinte[:, 1] - xy[:, 1] * seguinte[:, 0]
        origem = xy[selecionados]
        destino = np.roll(origem, -1, axis=0)
        cordas = origem[:, 0] * destino[:, 1] - origem[:, 1] * destino[:, 0]
        diferenca = .5 * (np.add.reduceat(produto, selecionados) - cordas)
        residuo = area - area_final
        ganhos = diferenca * np.sign(residuo)
        trechos = np.argsort(-ganhos)
        repor = np.zeros(len(selecionados), dtype=bool)
        for trecho in trechos:
            if abs(residuo) <= limite_area:
                break
            corrigido = residuo - diferenca[trecho]
            if abs(corrigido) < abs(residuo):
                repor[trecho] = True
                residuo = corrigido
        if abs(residuo) > limite_area:
            return p
        acrescimos = np.flatnonzero(np.repeat(repor, np.diff(selecionados, append=n)))
        selecionados = np.union1d(selecionados, acrescimos)
        if abs(cv2.contourArea(entrada[selecionados], oriented=True) - area) > limite_area:
            return p
    return p[selecionados]


def _dentro_dos_aneis(pontos, aneis):
    """Regra par-ímpar: um anel dentro de outro é furo."""
    dentro = np.zeros(len(pontos), dtype=bool)
    x, y = pontos[:, 0, None], pontos[:, 1, None]
    for a in aneis:
        b = np.roll(a, -1, axis=0)
        cruza = (a[:, 1] > y) != (b[:, 1] > y)
        dy = np.where(b[:, 1] == a[:, 1], 1.0, b[:, 1] - a[:, 1])
        corte = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / dy
        dentro ^= ((cruza & (x < corte)).sum(axis=1) % 2).astype(bool)
    return dentro


def _na_borda_mais_proxima(pontos, aneis):
    """Ponto mais próximo, e a distância, sobre os lados dos anéis."""
    a = np.vstack(aneis)
    v = np.vstack([np.roll(k, -1, axis=0) for k in aneis]) - a
    d = pontos[:, None] - a
    t = np.clip((d * v).sum(-1) / np.maximum((v * v).sum(-1), 1e-12), 0, 1)
    q = a + t[..., None] * v
    dist = np.linalg.norm(pontos[:, None] - q, axis=-1)
    k = dist.argmin(axis=1)
    i = np.arange(len(pontos))
    return q[i, k], dist[i, k]


def ceder_borda(anel, limites, passo_mm=0.5, teto_mm=2.0, recuo_mm=0.02,
                conter=False):
    """Leva à borda de cada limite os pontos do anel que estão dentro dele.

    Com `conter`, leva os que estão fora: o anel passa a morar no limite.

    `limites` é uma lista de estruturas, cada uma com os seus anéis no mesmo
    plano; a primeira tem prioridade. Devolve (anel, maior desvio em mm). Um
    desvio acima do teto, ou um anel que se cruza, devolve (None, 0.0).
    """
    p = np.asarray(anel, dtype=np.float64)
    maior, mudou = 0.0, False
    for aneis in list(limites) + list(limites)[:1]:
        aneis = [np.asarray(a, dtype=np.float64) for a in aneis if len(a) > 2]
        if not aneis or len(p) < 3:
            continue
        todos = np.vstack(aneis)
        if not conter and (np.any(todos.min(0) > p.max(0) + passo_mm)
                           or np.any(todos.max(0) < p.min(0) - passo_mm)):
            continue
        lado = np.roll(p, -1, axis=0) - p
        comprimento = np.linalg.norm(lado, axis=1)
        _q, perto = _na_borda_mais_proxima(p, aneis)
        dentro = _dentro_dos_aneis(p, aneis) != conter
        ao_lado = ((np.minimum(perto, np.roll(perto, -1)) <= comprimento)
                   | dentro | np.roll(dentro, -1))
        partes = np.where(ao_lado, np.ceil(comprimento / passo_mm), 1)
        partes = np.maximum(partes, 1).astype(int)
        i = np.repeat(np.arange(len(p)), partes)
        j = np.arange(len(i)) - np.repeat(np.cumsum(partes) - partes, partes)
        denso = p[i] + lado[i] * (j / partes[i])[:, None]
        dentro = _dentro_dos_aneis(denso, aneis) != conter
        if not dentro.any():
            continue
        q, dist = _na_borda_mais_proxima(denso[dentro], aneis)
        if dist.max() > teto_mm:
            return None, 0.0
        sentido = (q - denso[dentro]) / np.maximum(dist, 1e-9)[:, None]
        denso[dentro] = q + recuo_mm * sentido
        fica = (j == 0) | dentro
        p = denso[fica]
        salto = np.linalg.norm(p - np.roll(p, 1, axis=0), axis=1)
        p = p[salto > 1e-3]
        maior, mudou = max(maior, float(dist.max())), True
    if mudou and (len(p) < 3 or aneis_em_contato(p)):
        return None, 0.0
    return p, maior


def descontar_aneis(aneis, limites):
    """Área dos anéis menos a dos limites, no mesmo plano, pela regra par-ímpar.

    Devolve (índices dos anéis que não tocam os limites, anéis novos). O anel cortado conserva os próprios vértices do
    lado de fora e segue a borda do limite no trecho cortado; o que está inteiro dentro não volta em nenhuma das listas.
    """
    a = [np.asarray(x, dtype=np.float64)[:, :2] for x in aneis]
    b = [np.asarray(x, dtype=np.float64)[:, :2] for x in limites]
    lo, hi = (f(np.vstack(b), axis=0) for f in (np.min, np.max)) if b else (np.inf, -np.inf)
    perto = [n for n, x in enumerate(a) if (x.max(0) >= lo).all() and (x.min(0) <= hi).all()]
    longe = [n for n in range(len(a)) if n not in perto]
    if not perto:
        return longe, []
    a = [a[n] for n in perto]
    pa, pb0 = np.vstack(a), np.vstack(b)
    seguinte = lambda partes: np.concatenate([np.roll(np.arange(len(p)), -1) + i for p, i in zip(
        partes, np.cumsum([0] + [len(p) for p in partes[:-1]]))])
    na, nb = seguinte(a), seguinte(b)
    vetorial = lambda v, w: v[..., 0] * w[..., 1] - v[..., 1] * w[..., 0]
    for k in range(1, 6):
        # GUARDA: lados iguais e vértice sobre lado não têm cruzamento definido; um passo de milionésimos de mm os desfaz.
        passo = k * 1e-6 * np.array([np.cos(k + .4), np.sin(k + .4)])
        pb = pb0 + passo
        va, vb = pa[na] - pa, pb[nb] - pb
        de_b, de_a = pb[None] - pa[:, None], pa[:, None] - pb[None]
        d, f = vetorial(va[:, None], de_b), vetorial(vb[None], de_a)
        e, g = d[:, nb], f[na]
        i, j = np.nonzero(((d > 0) != (e > 0)) & ((f > 0) != (g > 0)))
        dentro_a = _dentro_dos_aneis(pa, [x + passo for x in b])
        dentro_b = _dentro_dos_aneis(pb, a)
        if (np.array_equal(dentro_a ^ (np.bincount(i, minlength=len(pa)) % 2 > 0), dentro_a[na])
                and np.array_equal(dentro_b ^ (np.bincount(j, minlength=len(pb)) % 2 > 0), dentro_b[nb])):
            break
    else:
        # GUARDA: sem cruzamento coerente não há corte confiável. O anel que toca a caixa do limite sai, e a gravação segue.
        return longe, []
    pontos = np.vstack([pa, pb, pa[i] + (f[i, j] / (f[i, j] - g[i, j]))[:, None] * va[i]])
    intactos, novos, vizinhos = [], [], {}
    for partes, inicio, lado, t, dentro, fica in ((a, 0, i, f[i, j] / (f[i, j] - g[i, j]), dentro_a, False),
                                                  (b, len(pa), j, d[i, j] / (d[i, j] - e[i, j]), dentro_b, True)):
        cortes = {}
        for c in np.argsort(t):
            cortes.setdefault(int(lado[c]), []).append(len(pa) + len(pb) + int(c))
        v = 0
        for n, anel in enumerate(partes):
            estado = bool(dentro[v])
            if not any(q in cortes for q in range(v, v + len(anel))):
                if fica and estado:
                    novos.append(anel)
                elif not fica and not estado:
                    intactos.append(perto[n])
            else:
                volta = [p for q in range(v, v + len(anel)) for p in (inicio + q, *cortes.get(q, ()))]
                for p, q in zip(volta, volta[1:] + volta[:1]):
                    estado ^= p >= len(pa) + len(pb)
                    if estado == fica:
                        vizinhos.setdefault(p, []).append(q)
                        vizinhos.setdefault(q, []).append(p)
            v += len(anel)
    while vizinhos:
        p, volta = next(iter(vizinhos)), []
        while vizinhos.get(p):
            volta.append(p)
            q = vizinhos[p].pop()
            vizinhos[q].remove(p)
            p = q
        for q in volta:
            vizinhos.pop(q, None)
        anel = pontos[volta]
        novos.append(anel[np.abs(anel - np.roll(anel, 1, axis=0)).max(axis=1) > 1e-3])
    return sorted(longe + intactos), [x for x in novos if len(x) > 2]


def aneis_em_contato(a, b=None):
    """Detecta interseções entre segmentos, inclusive contato e colinearidade."""
    proprio = b is None
    a = a[:, :2]
    b = a if proprio else b[:, :2]
    if np.any(a.max(0) < b.min(0)) or np.any(b.max(0) < a.min(0)):
        return False
    a2, b2 = np.roll(a, -1, axis=0), np.roll(b, -1, axis=0)
    lo, hi = np.minimum(b, b2), np.maximum(b, b2)
    def lado(v, w):
        return v[:, 0]*w[:, 1] - v[:, 1]*w[:, 0]
    for j in range(0, len(a), 32):
        p, q = a[j:j+32], a2[j:j+32]
        pmin, pmax = np.minimum(p, q), np.maximum(p, q)
        match = ((pmin[:, 0, None] <= hi[:, 0]) & (pmax[:, 0, None] >= lo[:, 0])
                 & (pmin[:, 1, None] <= hi[:, 1]) & (pmax[:, 1, None] >= lo[:, 1]))
        i, k = np.nonzero(match)
        if proprio:
            distancia = k - (j + i)
            testar = (distancia > 1) & (distancia < len(a) - 1)
            i, k = i[testar], k[testar]
        if len(i):
            r, s = b[k], b2[k]
            v, w = q[i] - p[i], s-r
            if np.any((lado(v, r-p[i])*lado(v, s-p[i]) <= 0) &
                      (lado(w, p[i]-r)*lado(w, q[i]-r) <= 0)):
                return True
    return False


def area_poligono(pontos):
    p = np.asarray(pontos, dtype=np.float64)[:, :2]
    if p.shape[0] < 3:
        return 0.0
    x, y = p[:, 0], p[:, 1]
    return float(0.5 * np.abs(np.dot(x, np.roll(y, -1)) -
                              np.dot(y, np.roll(x, -1))))

def sentido_poligono(pontos):
    p = np.asarray(pontos, dtype=np.float64)[:, :2]
    if p.shape[0] < 3:
        return 0
    x, y = p[:, 0], p[:, 1]
    s = float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    return 0 if s == 0.0 else (1 if s > 0 else -1)


def douglas_peucker_fechado(pontos, tol, minimo=3):
    p = np.asarray(pontos, dtype=np.float64)
    n = int(p.shape[0]) if p.ndim == 2 else 0
    if n == 0:
        return np.zeros(0, dtype=np.int64)
    if tol is None or float(tol) <= 0 or n <= max(int(minimo), 3):
        return np.arange(n, dtype=np.int64)
    xy = p[:, :2]
    tol = float(tol)
    d0 = np.hypot(xy[:, 0] - xy[0, 0], xy[:, 1] - xy[0, 1])
    b = int(np.argmax(d0))
    if b == 0:
        return np.arange(min(n, max(int(minimo), 3)), dtype=np.int64)
    manter = np.zeros(n + 1, dtype=bool)
    manter[0] = manter[b] = manter[n] = True
    ext = np.vstack([xy, xy[:1]])
    pilha = [(0, b), (b, n)]
    while pilha:
        i, j = pilha.pop()
        if j - i < 2:
            continue
        a, c = ext[i], ext[j]
        seg = ext[i + 1:j]
        dx, dy = c[0] - a[0], c[1] - a[1]
        comp = np.hypot(dx, dy)
        if comp == 0.0:
            dist = np.hypot(seg[:, 0] - a[0], seg[:, 1] - a[1])
        else:
            dist = np.abs(dy * (seg[:, 0] - a[0]) - dx * (seg[:, 1] - a[1])) \
                / comp
        k = int(np.argmax(dist))
        if dist[k] > tol:
            m = i + 1 + k
            manter[m] = True
            pilha.append((i, m))
            pilha.append((m, j))
    idx = np.nonzero(manter[:n])[0]
    if idx.size < int(minimo):
        a, c = xy[0], xy[b]
        dx, dy = c[0] - a[0], c[1] - a[1]
        comp = np.hypot(dx, dy) or 1.0
        dist = np.abs(dy * (xy[:, 0] - a[0]) - dx * (xy[:, 1] - a[1])) / comp
        dist[idx] = -1.0
        faltam = int(minimo) - idx.size
        extra = np.argsort(-dist)[:faltam]
        idx = np.unique(np.concatenate([idx, extra]))
    return idx.astype(np.int64)


def indice_do_extremo(mask, direcao, grade, offset_mm=0.0):
    m = _bool(mask)
    if not m.any():
        raise ValueError("mascara vazia em indice_do_extremo")
    eixo, sinal = grade.eixo_sinal(direcao)
    onde = np.where(m)[eixo]
    limite = int(onde.max()) if sinal > 0 else int(onde.min())
    return limite + sinal * grade.mm_para_voxels(offset_mm, eixo)

SENTIDO_CANONICO = ("sup", "post", "esq")


def eixos_invertidos(grade):
    fora = []
    for eixo, alvo in enumerate(SENTIDO_CANONICO):
        s = grade.sentido[eixo]
        if s == alvo:
            continue
        if _OPOSTO[s] == alvo:
            fora.append(eixo)
            continue
        raise ValueError("a serie nao e axial (sentido %r): os eixos nao se "
                         "levam a %r so por inversao" % (grade.sentido,
                                                         SENTIDO_CANONICO))
    return tuple(fora)


def grade_canonica(grade):
    eixos_invertidos(grade)
    return Grade(grade.spacing, SENTIDO_CANONICO)


def para_canonico(arr, grade):
    eixos = eixos_invertidos(grade)
    a = np.asarray(arr)
    return np.ascontiguousarray(np.flip(a, eixos)) if eixos else a


def do_canonico(arr, grade):
    return para_canonico(arr, grade)


def _conferir_disjuncao(partes, nomes, lim_de):
    for i, a in enumerate(nomes):
        la = lim_de[a]
        for b in nomes[i + 1:]:
            lb = lim_de[b]
            ib = tuple(slice(max(la[e][0], lb[e][0]),
                             min(la[e][1], lb[e][1]) + 1) for e in range(3))
            if any(s.start >= s.stop for s in ib):
                continue
            if (_bool(partes[a][ib]) & _bool(partes[b][ib])).any():
                raise ValueError(
                    "suavizar_conjunto exige mascaras disjuntas: %r e %r se "
                    "sobrepoem" % (a, b))


def suavizar_conjunto(partes, mm, grade, limiar=0.5, so_no_plano=False,
                       compactar=None):
    partes = {k: (v if hasattr(type(v), "recorte") else _bool(v))
              for k, v in partes.items()}
    lim_de = {k: _limites(v) for k, v in partes.items()}
    nomes = [k for k in partes if lim_de[k] is not None]
    def copiar(v):
        return compactar.de(v) if compactar is not None else _bool(v).copy()
    if not nomes:
        return {k: copiar(v) for k, v in partes.items()}
    mm_de = ((lambda k: float(mm.get(k, 0.0))) if isinstance(mm, dict)
             else (lambda k: float(mm)))
    if max([mm_de(k) for k in nomes]) <= 0:
        return {k: copiar(v) for k, v in partes.items()}

    sig_de = dict((k, [0.0 if (so_no_plano and e == 0)
                       else mm_de(k) / grade.spacing[e] for e in range(3)])
                  for k in nomes)
    folga = [int(np.ceil(3 * max(sig_de[k][e] for k in nomes))) + 2
             for e in range(3)]
    forma = partes[nomes[0]].shape
    caixa = tuple(slice(max(0, min(lim_de[k][e][0] for k in nomes) - folga[e]),
                        min(forma[e], max(lim_de[k][e][1] for k in nomes) + folga[e] + 1))
                  for e in range(3))
    uniao = np.zeros(tuple(c.stop - c.start for c in caixa), dtype=bool)



    for k in nomes:
        justa = tuple(slice(a, b + 1) for a, b in lim_de[k])
        sub = tuple(slice(j.start - c.start, j.stop - c.start) for j, c in zip(justa, caixa))
        local = _bool(partes[k][justa])
        if (uniao[sub] & local).any():
            _conferir_disjuncao(partes, nomes, lim_de)
        uniao[sub] |= local
    melhor = _campo(uniao.shape, np.float32)
    quem = _campo(uniao.shape, np.int16)
    for i, k in enumerate(nomes):

        folga_local = [2 * max(0, int(4 * v + 0.5)) for v in sig_de[k]]
        glob = tuple(slice(max(c.start, lo - f), min(c.stop, hi + 1 + f))
                     for c, (lo, hi), f in zip(caixa, lim_de[k], folga_local))
        sub = tuple(slice(g.start - c.start, g.stop - c.start) for g, c in zip(glob, caixa))
        local = _bool(partes[k][glob])
        b = _campo(local.shape, np.float32)
        ndimage.gaussian_filter(local, sigma=sig_de[k], output=b)
        melhor_local, quem_local = melhor[sub], quem[sub]
        troca = b > melhor_local
        np.copyto(melhor_local, b, where=troca)
        quem_local[troca] = i
        del local, b, troca, melhor_local, quem_local

    crus = ~uniao
    fundo = _campo(melhor.shape, np.float32)
    por_sigma = {}
    for i, k in enumerate(nomes):
        chave = tuple(sig_de[k])
        por_sigma.setdefault(chave, []).append(i)
    for sigma, indices in por_sigma.items():
        campo = _campo(crus.shape, np.float32)
        ndimage.gaussian_filter(crus, sigma=sigma, output=campo)
        for i in indices:
            np.copyto(fundo, campo, where=(quem == i))
        del campo
    del crus
    np.subtract(melhor, fundo, out=melhor)
    del fundo
    vence = _n_maiores(melhor, int(uniao.sum()))
    del melhor
    fora = {}
    for i, k in enumerate(nomes):
        sub = vence & (quem == i)
        if compactar is not None:

            limites = ndimage.find_objects(sub.view(np.uint8))
            if limites:
                local = limites[0]
                caixa_roi = tuple(slice(c.start + s.start, c.start + s.stop)
                                  for c, s in zip(caixa, local))
                fora[k] = compactar(forma, caixa_roi, sub[local].copy())
            else:
                fora[k] = compactar(forma, None, None)
        else:
            m = np.zeros(forma, dtype=bool)
            m[caixa] = sub
            fora[k] = m
    for k in partes:
        if k not in fora:
            fora[k] = copiar(partes[k])
    return fora

def limitar_por_plano(mask, direcao, referencia, offset_mm=0.0, grade=None):
    if grade is None:
        raise ValueError("limitar_por_plano exige grade")
    mask = _bool(mask)
    eixo, sinal = grade.eixo_sinal(direcao)
    if isinstance(referencia, np.ndarray):
        ref = _bool(referencia)
        if not ref.any():
            raise ValueError("referencia vazia em limitar_por_plano")
        onde = np.where(ref)[eixo]
        limite = int(onde.max()) if sinal > 0 else int(onde.min())
    else:
        limite = int(referencia)
    limite += sinal * grade.mm_para_voxels(offset_mm, eixo)

    saida = mask.copy()
    fatia = [slice(None)] * 3
    if sinal > 0:
        fatia[eixo] = slice(limite + 1, None)
    else:
        fatia[eixo] = slice(None, limite)
    saida[tuple(fatia)] = False
    return saida


def partir_no_plano(mask, direcao, indice, grade):
    m = _bool(mask)
    eixo, sinal = grade.eixo_sinal(direcao)
    limite = int(indice)
    a = np.zeros_like(m)
    b = np.zeros_like(m)
    fatia_a = [slice(None)] * 3
    fatia_b = [slice(None)] * 3
    if sinal > 0:
        fatia_a[eixo] = slice(limite, None)
        fatia_b[eixo] = slice(None, limite)
    else:
        fatia_a[eixo] = slice(None, limite + 1)
        fatia_b[eixo] = slice(limite + 1, None)
    a[tuple(fatia_a)] = m[tuple(fatia_a)]
    b[tuple(fatia_b)] = m[tuple(fatia_b)]
    return a, b


def volume_cm3(mask, grade):
    return volume_de_voxels(_bool(mask).sum(), grade)


def delta_volume_pct(candidato, referencia, grade):
    v_ref = volume_cm3(referencia, grade)
    if v_ref <= 0:
        return float("nan")
    return (volume_cm3(candidato, grade) - v_ref) / v_ref * 100.0


def dsc(a, b):
    a, b = _bool(a), _bool(b)
    soma = int(a.sum()) + int(b.sum())
    if soma == 0:
        return 1.0
    return 2.0 * float(np.logical_and(a, b).sum()) / float(soma)


def _superficie(mask):
    mask = _bool(mask)
    if not mask.any():
        return mask.copy()
    est = ndimage.generate_binary_structure(3, 1)
    return mask & ~ndimage.binary_erosion(mask, structure=est, border_value=0)


_VAZIO = np.array([], dtype=np.float64)


def par_distancias(a, b, grade):
    a, b = _bool(a), _bool(b)
    if not a.any() or not b.any():
        return _VAZIO, _VAZIO
    caixa = _caixa_comum([a, b], (2, 2, 2))
    sup_a, sup_b = _superficie(a[caixa]), _superficie(b[caixa])
    if not sup_a.any() or not sup_b.any():
        return _VAZIO, _VAZIO
    ate_b = distancia_edt(~sup_b, grade.spacing)
    ate_a = distancia_edt(~sup_a, grade.spacing)
    return ate_b[sup_a], ate_a[sup_b]


def _hd95_de(d1, d2):
    if d1.size == 0 or d2.size == 0:
        return float("nan")
    return float(np.percentile(np.concatenate([d1, d2]), 95))


def _hd100_de(d1, d2):
    if d1.size == 0 or d2.size == 0:
        return float("nan")
    return float(max(d1.max(), d2.max()))


def _msd_de(d1, d2):
    if d1.size == 0 or d2.size == 0:
        return float("nan")
    return float((d1.sum() + d2.sum()) / (d1.size + d2.size))


def _nsd_de(d1, d2, tolerancia_mm):
    if d1.size == 0 or d2.size == 0:
        return float("nan")
    dentro = float((d1 <= tolerancia_mm).sum() + (d2 <= tolerancia_mm).sum())
    return dentro / float(d1.size + d2.size)


def _apl_de(d2, grade, tolerancia_mm):
    if d2.size == 0:
        return float("nan")
    fora = int((d2 > float(tolerancia_mm)).sum())
    passo = float(min(grade.spacing))
    return fora * passo

def metricas(candidato, referencia, grade, tolerancia_mm=2.0):
    d1, d2 = par_distancias(candidato, referencia, grade)
    return {"dsc": round(dsc(candidato, referencia), 4),
            "dsc_sup": round(_nsd_de(d1, d2, tolerancia_mm), 4),
            "dsc_sup_1mm": round(_nsd_de(d1, d2, 1.0), 4),
            "dsc_sup_3mm": round(_nsd_de(d1, d2, 3.0), 4),
            "hd95_mm": round(_hd95_de(d1, d2), 2),
            "hd100_mm": round(_hd100_de(d1, d2), 2),
            "msd_mm": round(_msd_de(d1, d2), 2),
            "apl_mm": round(_apl_de(d2, grade, tolerancia_mm), 1),
            "delta_vol_pct": round(delta_volume_pct(candidato, referencia, grade), 2),
            "vol_candidato_cm3": round(volume_cm3(candidato, grade), 2),
            "vol_referencia_cm3": round(volume_cm3(referencia, grade), 2),
            "tolerancia_sup_mm": tolerancia_mm}
