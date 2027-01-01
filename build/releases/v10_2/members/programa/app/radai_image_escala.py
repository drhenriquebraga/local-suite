# -*- coding: utf-8 -*-
"""Escala, espaçamento, ordem e posição de uma pilha de imagens, achados pela fusão com a TC."""
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

FIOS = 4
PEDACOS = 500
AMOSTRAS = 60
GRADE = 2.5
GRADE_DA_REDE = 3.0
DATASET = "Dataset852_TotalSegMRI_total_3mm_1088subj"
PASTA_DA_REDE = "nnUNetTrainer_2000epochs_NoMirroring__nnUNetPlans__3d_fullres"
# GUARDA: os números são os rótulos da rede de DATASET; trocar a rede pede refazer MOLES, VISCERAS, ENCEFALO e _TROCA.
MOLES = frozenset((4, 6, 12, 13, 14, 15, 16, 17, 25))
VISCERAS = frozenset((1, 2, 3, 5, 7, 8, 9, 10, 11, 22, 23, 24, 26, 27, 28, 29))
ENCEFALO = 50
PELE = 60
GIRO_MAXIMO = 45.0
CAMPOS = (110., 650.)
ESPACAMENTOS = (.8, 14.)
MINIMO_DE_CORTES = 8


class Cancelado(Exception):
    pass


def _giro(r):
    from scipy.spatial.transform import Rotation
    return Rotation.from_rotvec(np.radians(r)).as_matrix()


def _base(plano):
    """Colunas = direção da coluna, da linha e da normal da imagem, em mm do paciente."""
    # GUARDA: importa aqui porque o processo da rede roda este arquivo antes de saber a pasta do programa.
    import radai_image
    c, r = np.array(radai_image.ORIENTACOES[plano], float).reshape(2, 3)
    return np.stack([c, r, np.cross(c, r)], 1)


def _passos(th):
    """th = [ln escala, ln espaçamento, x, y, z, giro x, y, z, ordem]; a posição é a do centro."""
    th = np.atleast_2d(th)
    return np.stack([np.exp(th[:, 0]), np.exp(th[:, 0]), np.exp(th[:, 1]) * th[:, 8]], 1)


def _limites(lado):
    """Menor e maior (ln escala, ln espaçamento) que uma imagem deste lado pode ter."""
    return np.log([[c / lado, d] for c, d in zip(CAMPOS, ESPACAMENTOS)])


def _matriz(th, plano, forma, origem):
    n, h, w = forma
    m = np.eye(4)
    m[:3, :3] = _giro(th[5:8]) @ _base(plano) * _passos(th)[0]
    m[:3, 3] = th[2:5] + origem - m[:3, :3] @ (np.array([w - 1, h - 1, n - 1]) / 2.)
    return m


def _tc_em_grade(tc):
    """(volume z, y, x sem a mesa, corpo, origem x, y, z) a 2,5 mm nos eixos do paciente."""
    import SimpleITK as sitk
    from scipy import ndimage
    fator = [max(1, int(round(GRADE / s))) for s in tc.GetSpacing()]
    tc = sitk.BinShrink(tc, fator) if max(fator) > 1 else tc
    cantos = np.array([tc.TransformContinuousIndexToPhysicalPoint(
        [i * (n - 1) for i, n in zip(e, tc.GetSize())])
        for e in np.ndindex(2, 2, 2)])
    origem = cantos.min(0)
    tam = np.maximum(((cantos.max(0) - origem) / GRADE).astype(int) + 1, 4)
    v = sitk.GetArrayFromImage(sitk.Resample(
        tc, [int(t) for t in tam], sitk.Transform(), sitk.sitkLinear,
        [float(o) for o in origem], (GRADE,) * 3, np.eye(3).ravel().tolist(), -1000.,
        sitk.sitkFloat32))
    m = ndimage.binary_opening(v > -300, iterations=2)
    lab, k = ndimage.label(m)
    if not k:
        return v, m, origem
    m = lab == 1 + int(np.bincount(lab.ravel())[1:].argmax())
    m = ndimage.binary_dilation(m, iterations=2)
    for z in range(len(m)):
        m[z] = ndimage.binary_fill_holes(m[z])
    v[~m] = -1000
    q = np.argwhere(m)
    a, b = q.min(0), q.max(0) + 1
    corte = tuple(slice(i, j) for i, j in zip(a, b))
    return np.ascontiguousarray(v[corte]), m[corte], origem + a[::-1] * GRADE


def _corpo_da_pilha(cortes):
    """Máscara do corpo em cada imagem: deixa fora o fundo e o texto gravado."""
    import cv2
    from scipy import ndimage
    m = np.zeros(cortes.shape, bool)
    k = max(3, int(round(max(cortes.shape[1:]) / 100)) | 1)
    for i, a in enumerate(cortes):
        b = cv2.medianBlur(a, 5)
        t = max(10, min(40, .35 * cv2.threshold(b, 0, 255, cv2.THRESH_OTSU)[0]))
        c = cv2.morphologyEx((b > t).astype(np.uint8), cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(c)
        if n < 2:
            continue
        area = st[1:, cv2.CC_STAT_AREA]
        c = np.isin(lab, 1 + np.flatnonzero(area > .15 * area.max())).astype(np.uint8)
        c = cv2.morphologyEx(c, cv2.MORPH_CLOSE, np.ones((3 * k | 1,) * 2, np.uint8))
        m[i] = ndimage.binary_fill_holes(c)
    return m


def _pilha_em_grade(cortes, plano, escala, entre, ordem):
    """A pilha nos eixos do paciente a 3 mm, com o centro no meio do volume."""
    from scipy import ndimage
    n, h, w = cortes.shape
    b = _base(plano) * [escala, escala, entre * ordem]
    meio = np.array([w - 1, h - 1, n - 1]) / 2.
    f = np.ceil(2 * (np.abs(b) @ (meio + .5)) / GRADE_DA_REDE).astype(int)
    bi = np.linalg.inv(b) * GRADE_DA_REDE
    sig = [max(0, .45 * GRADE_DA_REDE / p - .3) for p in (entre, escala, escala)]
    v = ndimage.gaussian_filter(cortes.astype(np.float32), sig)
    return ndimage.affine_transform(v, bi[::-1, ::-1], (meio - bi @ ((f - 1) / 2.))[::-1],
                                    output_shape=tuple(f[::-1]), order=1, mode="constant", cval=0)


def _modo_da_placa(forma):
    """Onde a rede roda: gpu, gpu_resultado_na_cpu ou cpu, pela mesma regra dos outros modelos da estação."""
    try:
        import engine
        import radai_config
        if engine._resolve_device(radai_config.chave_configurada("DEVICE") or "auto") != "gpu":
            return "cpu"
        return engine.plano_de_dispositivo(forma, (GRADE_DA_REDE,) * 3, partes=[ENCEFALO],
                                           grade_mm=GRADE_DA_REDE)["modo"]
    except Exception:
        return "cpu"


def _fim_do_erro(caminho):
    """A última linha do erro da rede, sem caminho de arquivo."""
    try:
        with open(caminho, "rb") as f:
            linhas = f.read()[-4000:].decode("utf-8", "replace").split("\n")
    except OSError:
        return ""
    ultima = ([x.strip() for x in linhas if x.strip()] or [""])[-1]
    # GUARDA: o texto do erro pode trazer caminho com nome de paciente ou de usuário.
    return re.sub(r"([A-Za-z]:[\\/]|\\\\|/)\S.*", "(arquivo)", ultima)[:200]


class _Rede(object):
    """Processo próprio: morre no cancelamento e devolve a memória ao fim."""

    def __init__(self, cancelar=None):
        import radai_tasks
        self.cancelar = cancelar
        self.proc = self.modo = None
        self.pasta = os.path.join(radai_tasks.pasta_pesos(), DATASET, PASTA_DA_REDE)
        if not os.path.isfile(os.path.join(self.pasta, "fold_0", "checkpoint_final.pth")):
            raise FileNotFoundError(DATASET)

    def rotular(self, v):
        """v [z, y, x] a 3 mm (cabeça, costas, esquerda crescentes) -> rótulos na mesma grade."""
        if self.modo is None:
            self.modo = _modo_da_placa(v.shape)
        try:
            return self._pedir(v)
        except RuntimeError:
            if self.modo == "cpu":
                raise
            # GUARDA: a queda na placa se refaz uma vez no processador; sem isto a estação de placa pequena nunca detecta.
            self.fechar()
            self.modo = "cpu"
            return self._pedir(v)

    def _pedir(self, v):
        if self.proc is None:
            self.tmp = tempfile.TemporaryDirectory(prefix="radai_escala_", ignore_cleanup_errors=True)
            amb = dict(os.environ, PYTHONUTF8="1")
            for k in ("nnUNet_raw", "nnUNet_preprocessed", "nnUNet_results"):
                amb[k] = self.tmp.name
            with open(os.path.join(self.tmp.name, "erro.txt"), "wb") as erro:
                self.proc = subprocess.Popen(
                    [sys.executable, os.path.abspath(__file__), self.pasta, self.tmp.name, self.modo],
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=erro,
                    env=amb, creationflags=(0x08000000 | 0x4000 if os.name == "nt" else 0))
        e, s = (os.path.join(self.tmp.name, x) for x in ("entra.npy", "sai.npy"))
        np.save(e, v.astype(np.float32))
        try:
            self.proc.stdin.write(b"1\n")
            self.proc.stdin.flush()
        except OSError:
            pass
        while True:
            try:
                r = np.load(s)
                os.remove(s)
                return r
            except OSError:
                # GUARDA: no Windows o antivírus segura o arquivo novo; ausente e preso pedem espera.
                pass
            if self.cancelar and self.cancelar():
                raise Cancelado()
            if self.proc.poll() is not None:
                fim = _fim_do_erro(os.path.join(self.tmp.name, "erro.txt"))
                sys.stderr.write("[bridge] a rede da escala parou (%s, codigo %s): %s\n"
                                 % (self.modo, self.proc.returncode, fim))
                raise RuntimeError("A rede parou: %s" % self.proc.returncode)
            time.sleep(.1)

    def fechar(self):
        if self.proc is not None:
            self.proc.kill()
            self.proc.wait()
            try:
                self.proc.stdin.close()
            except OSError:
                pass
            self.tmp.cleanup()
            self.proc = None


def _servir(pasta, tmp, modo="cpu"):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import torch
    from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor
    placa = modo != "cpu" and torch.cuda.is_available()
    torch.set_num_threads(FIOS)
    if os.environ.get("RADAI_EXECUTOR"):
        from radai_ts_runner import ligar_executor
        ligar_executor()
    # GUARDA: espelhar na inferência troca esquerda por direita sem erro; o padrão da classe é True.
    p = nnUNetPredictor(tile_step_size=.5, use_gaussian=True, use_mirroring=False,
                        perform_everything_on_device=placa and modo == "gpu",
                        device=torch.device("cuda" if placa else "cpu"),
                        verbose=False, verbose_preprocessing=False, allow_tqdm=False)
    p.initialize_from_trained_model_folder(pasta, use_folds=(0,),
                                           checkpoint_name="checkpoint_final.pth")
    p.network.load_state_dict(p.list_of_parameters[0])
    p.network.eval()
    while sys.stdin.readline().strip():
        v = np.load(os.path.join(tmp, "entra.npy"))[:, ::-1, ::-1]
        v = np.ascontiguousarray((v - v.mean()) / max(float(v.std()), 1e-6))[None]
        with torch.inference_mode():
            r = p.predict_sliding_window_return_logits(torch.from_numpy(v)).argmax(0)
        r = r.cpu().numpy().astype(np.uint8)[:, ::-1, ::-1]
        with open(os.path.join(tmp, "sai.tmp"), "wb") as f:
            np.save(f, r)
        os.replace(os.path.join(tmp, "sai.tmp"), os.path.join(tmp, "sai.npy"))


def _maiores(m):
    from scipy import ndimage
    lab, k = ndimage.label(m)
    if k < 2:
        return m
    t = np.bincount(lab.ravel())
    t[0] = 0
    return (t > .1 * t.max())[lab]


def _casca(m):
    from scipy import ndimage
    return m & ~ndimage.binary_erosion(m, border_value=1)


class _Superficies(object):
    """Pontos da superfície de cada estrutura e a distância até ela (0,25 mm por unidade)."""

    TETO = 60.

    def __init__(self, rotulos, origem, visivel=None, bi=np.eye(3), quantos=80):
        """visivel(p) diz que pontos caem dentro do exame; bi leva de mm às coordenadas dele."""
        from scipy import ndimage
        g = GRADE_DA_REDE
        self.origem, self.visivel, self.classe = origem, visivel, {}
        rng, partes, inicio = np.random.default_rng(0), [], 0
        folga = int(self.TETO / g)
        em = lambda i: (i[:, ::-1] * g + origem) @ bi.T
        for c in np.unique(rotulos):
            if not c:
                continue
            m = _maiores(rotulos == c)
            ml = m.sum() * g ** 3 / 1000
            i = np.argwhere(_casca(m))
            # GUARDA: onde o exame acaba, a tampa não é superfície da estrutura.
            i = i[(i[:, 0] > 0) & (i[:, 0] < len(m) - 1)] if visivel is None else i[visivel(em(i))]
            if ml < 1.5 or len(i) < 12:
                continue
            a = np.maximum(i.min(0) - folga, 0)
            f = np.minimum(i.max(0) + folga + 1, m.shape)
            s = np.ones(f - a, bool)
            s[tuple((i - a).T)] = False
            d = np.minimum(ndimage.distance_transform_edt(s) * g, self.TETO) * 4
            partes.append(d.astype(np.uint8).ravel())
            self.classe[int(c)] = dict(inicio=inicio, canto=a, dim=np.array(s.shape), ml=float(ml),
                                       centro=em(np.argwhere(m)).mean(0),
                                       p=em(i[rng.permutation(len(i))[:quantos]]))
            inicio += s.size
        self.d = np.concatenate(partes) if partes else np.zeros(1, np.uint8)

    def pontos(self, classes):
        return np.concatenate([self.classe[c]["p"] for c in classes]).astype(np.float32)

    def distancias(self, classes, quantos, x):
        """x [k, m, 3] em mm deste exame; quantos = pontos de cada classe em x."""
        ini, canto, dim = (np.repeat([self.classe[c][n] for c in classes], quantos, 0)
                           for n in ("inicio", "canto", "dim"))
        i = np.rint((x - self.origem.astype(np.float32)) / GRADE_DA_REDE).astype(np.int32)
        i = i[..., ::-1] - canto.astype(np.int32)
        ok = ((i >= 0) & (i < dim)).all(-1)
        k = ini + (i[..., 0] * dim[:, 1] + i[..., 1]) * dim[:, 2] + i[..., 2]
        k[~ok] = 0
        d = self.d[k].astype(np.float32) * .25
        d[~ok] = self.TETO
        return d


def _peso(c, cabeca):
    if c == PELE:
        return 1. if cabeca else .25
    return .3 if c in MOLES else .6 if c in VISCERAS else 1.


class _Encaixe(object):
    """Casa as estruturas da pilha com as da TC, nos dois sentidos, por amostragem que se concentra."""

    def __init__(self, pilha, lida, tc, plano, lado):
        """lida = (escala, base) da geometria em que a pilha foi rotulada."""
        self.b, self.pilha, self.tc = _base(plano), pilha, tc
        self.escala, self.lida = lida
        self.limites = _limites(lado)
        self.c = [c for c in pilha.classe if c in tc.classe]
        self.cabeca = ENCEFALO in self.c
        if self.c:
            self.pc = np.array([_peso(c, self.cabeca) for c in self.c])
            self.k = [[len(o.classe[c]["p"]) for c in self.c] for o in (pilha, tc)]
            self.ini = [np.r_[0, np.cumsum(k)[:-1]] for k in self.k]
            self.p, self.x = pilha.pontos(self.c), tc.pontos(self.c)

    def por_estrutura(self, th, corte):
        """Distância média [k, estrutura] da pilha à TC e da TC à pilha."""
        m = np.stack([_giro(t[5:8]) @ self.b for t in th]) * _passos(th)[:, None, :]
        t = th[:, None, 2:5].astype(np.float32)
        x = self.p @ m.transpose(0, 2, 1).astype(np.float32) + t
        d = np.minimum(self.tc.distancias(self.c, self.k[0], x), corte)
        ida = np.add.reduceat(d, self.ini[0], 1) / np.array(self.k[0])
        p = (self.x - t) @ np.linalg.inv(m).transpose(0, 2, 1).astype(np.float32)
        v = self.pilha.visivel(p)
        d = self.pilha.distancias(self.c, self.k[1], p @ self.lida.T.astype(np.float32))
        d = np.minimum(d * (np.exp(th[:, :1]) / self.escala), corte) * v
        n = np.add.reduceat(v, self.ini[1], 1, dtype=np.float32)
        volta = np.add.reduceat(d, self.ini[1], 1) / np.maximum(n, 1)
        volta[n < 8] = corte
        return ida, volta

    def custo(self, th, corte, peso=None):
        p = self.pc if peso is None else peso
        q = sum(self.por_estrutura(th, corte)) @ p / p.sum() / 2 / corte
        return q + 1e-5 * (th[:, 5:8] ** 2).sum(1) + .01 * (th[:, 1] - math.log(5)) ** 2

    def achar(self, s, d, ordem, quantas=3):
        """O melhor lugar achado a partir das melhores partidas, ou None."""
        if not self.c:
            return None
        ini = []
        x, y = (np.array([o.classe[c]["centro"] for c in self.c]) for o in (self.pilha, self.tc))
        for es in (.6, .8, 1., 1.25, 1.6):
            for ed in (.6, 1., 1.6):
                for gx in (0, -30, 30):
                    m = _giro([gx, 0, 0]) @ self.b * [s * es, s * es, ordem * d * ed]
                    ini.append(np.r_[math.log(s * es), math.log(d * ed),
                                     np.median(y - x @ m.T, 0), gx, 0, 0, ordem])
        ini = np.array(ini)
        ini = ini[np.argsort(self.custo(ini, 60.))]
        with ThreadPoolExecutor(FIOS) as ex:
            fim = list(ex.map(lambda a: self._assentar(a, 1., ((60., 4), (30., 5), (15., 7))), ini[:quantas]))
        return fim[int(self.custo(np.array(fim), 15.).argmin())]

    def _assentar(self, th, abre, etapas, peso=None):
        rng = np.random.default_rng(0)
        m = th[:8].copy()
        sg = np.array([.18, .25, 14, 14, 14, 7, 7, 7.]) * abre
        for corte, voltas in etapas:
            for _ in range(voltas):
                t = np.empty((AMOSTRAS * 5 // 2, 9))
                t[:, 8] = th[8]
                t[:, :8] = m + sg * rng.standard_normal((len(t), 8))
                t[0, :8] = m
                t[:, :2] = np.clip(t[:, :2], *self.limites)
                t[:, 5:8] = np.clip(t[:, 5:8], -GIRO_MAXIMO, GIRO_MAXIMO)
                e = np.argsort(self.custo(t, corte, peso))[:len(t) // 10]
                m = t[e, :8].mean(0)
                sg = np.maximum(t[e, :8].std(0) * 1.2, [.002, .004, .4, .4, .4, .25, .25, .25])
        return np.r_[m, th[8]]

    def metades(self, th):
        """A resposta com metade das estruturas de cada vez."""
        if len(self.c) < 6:
            return []
        q = np.random.default_rng(1).permutation(len(self.c))
        lado = q % 2, (q // 2) % 2
        pesos = [self.pc * (x == i) for x in lado for i in (0, 1)]
        with ThreadPoolExecutor(FIOS) as ex:
            return list(ex.map(lambda p: self._assentar(th, .25, ((15., 6),), p), pesos))

    def apoio(self, th):
        """Soma dos pesos das estruturas que casaram, cada uma descontada pela distância."""
        d = sum(self.por_estrutura(th[None], 30.))[0] / 2
        return float((self.pc * np.maximum(0, 1 - d / 12.)).sum())


class _Tecido(object):
    """Quanto da variação de cada pedaço da pilha os tecidos da TC explicam (0 a 1)."""

    NOS = (-300., -100., 40., 300.)

    def __init__(self, tc, cortes, corpo, plano, escala, quantos, passo=4., lado=36.):
        import cv2
        from scipy import ndimage
        n, h, w = cortes.shape
        self.limites = _limites(max(h, w))
        k = int(round(lado / passo)) | 1
        o = (np.arange(k) - (k - 1) / 2.) * passo / escala
        oy, ox = (e.ravel() for e in np.meshgrid(o, o, indexing="ij"))
        larg = k * passo / escala
        area = [min(max(1, int(larg)), e) for e in (w, h)]
        centros = [np.arange(min(larg / 2, e / 2.), max(e - larg / 2, e / 2.) + 1, larg * .75) for e in (h, w)]
        lugar = []
        for z in range(n):
            cheio = cv2.blur(corpo[z].astype(np.float32), tuple(area))
            lugar += [(z, y, x) for y in centros[0] for x in centros[1]
                      if cheio[min(int(y), h - 1), min(int(x), w - 1)] > .35]
        rng = np.random.default_rng(3)
        lugar = np.array(lugar, float).reshape(-1, 3)
        lugar = lugar[rng.permutation(len(lugar))[:2 * quantos]]
        val = np.empty((len(lugar), k * k), np.float32)
        for z in np.unique(lugar[:, 0]).astype(int):
            e = lugar[:, 0] == z
            im = cv2.GaussianBlur(np.where(corpo[z], cortes[z], 0).astype(np.float32), (0, 0),
                                  max(.6, 2. / escala))
            val[e] = cv2.remap(im, (lugar[e, 2:] + ox).astype(np.float32),
                               (lugar[e, 1:2] + oy).astype(np.float32), cv2.INTER_LINEAR)
        dp = val.std(1)
        e = np.argsort(-dp)[:quantos]
        e = e[dp[e] > .15 * np.median(dp[e])] if len(e) else e
        lugar, val, dp = lugar[e], val[e], dp[e]
        self.y = (val - val.mean(1, keepdims=True)) / np.maximum(dp, 1e-6)[:, None]
        self.peso = np.minimum(dp, 1.5 * np.median(dp)) if len(e) else dp
        self.corte = lugar[:, 0]
        self.p = np.stack([lugar[:, 2:] + ox - (w - 1) / 2., lugar[:, 1:2] + oy - (h - 1) / 2.,
                           np.repeat(lugar[:, :1] - (n - 1) / 2., k * k, 1)],
                          -1).reshape(-1, 3).astype(np.float32)
        self.tc = ndimage.gaussian_filter(tc, .5)
        self.dim = np.array(tc.shape)[:, None]
        self.b, self.k = _base(plano), k * k

    def espelhado(self, plano):
        """Os mesmos pedaços, vistos no espelho; no sagital quem espelha é a ordem dos cortes."""
        import copy
        t = copy.copy(self)
        if plano != "sagital":
            t.p = self.p * np.float32([-1, 1, 1])
        return t

    def pedacos(self, th):
        from scipy import ndimage
        m = _giro(th[5:8]) @ self.b * _passos(th)[0] / GRADE
        x = ((self.p @ m.T.astype(np.float32)) + (th[2:5] / GRADE).astype(np.float32))[:, ::-1].T
        dentro = ((x >= 0) & (x <= self.dim - 1)).all(0).reshape(-1, self.k).mean(1) > .7
        hu = ndimage.map_coordinates(self.tc, x, order=1, cval=-1000, prefilter=False,
                                     output=np.float32).reshape(-1, self.k)
        q = np.interp(hu, self.NOS, range(4)).astype(np.float32)
        t = np.stack([np.maximum(0, 1 - np.abs(q - i)) for i in range(4)], 1)
        t -= t.mean(2, keepdims=True)
        g = t @ t.transpose(0, 2, 1) + .01 * self.k * np.eye(4, dtype=np.float32)
        v = t @ self.y[..., None]
        return (v * np.linalg.solve(g, v)).sum((1, 2)) / self.k * dentro

    def nota(self, th, peso=None):
        p = self.peso if peso is None else peso
        return float(self.pedacos(th) @ p / max(p.sum(), 1e-9))

    def notas(self, ths, peso=None):
        with ThreadPoolExecutor(FIOS) as ex:
            return np.array(list(ex.map(lambda t: self.nota(t, peso), ths)))

    def subir(self, th, sigma, voltas=8, peso=None):
        """(nota, th) do melhor lugar perto de th, por amostragem que se concentra."""
        rng = np.random.default_rng(0)
        piso = .03 * np.array(sigma, float)
        m, sg = np.array(th[:8], float), np.array(sigma, float)
        melhor = (-1., np.array(th, float))
        for _ in range(voltas):
            t = np.empty((AMOSTRAS, 9))
            t[:, 8] = th[8]
            t[:, :8] = m + sg * rng.standard_normal((AMOSTRAS, 8))
            t[0, :8] = m
            t[:, :2] = np.clip(t[:, :2], *self.limites)
            q = self.notas(t, peso)
            e = np.argsort(-q)[:AMOSTRAS // 6]
            if q[e[0]] > melhor[0]:
                melhor = (float(q[e[0]]), t[e[0]].copy())
            m = .2 * m + .8 * t[e, :8].mean(0)
            sg = np.maximum(t[e, :8].std(0) * 1.25, piso)
        f = np.r_[m, th[8]]
        nf = self.nota(f, peso)
        return (nf, f) if nf > .99 * melhor[0] else melhor

    def fundo(self, th, quantos=40):
        """Média e desvio da nota com a pilha fora do lugar."""
        rng = np.random.default_rng(3)
        d = rng.standard_normal((quantos, 3))
        t = np.tile(th, (quantos, 1))
        t[:, 2:5] += d * (rng.uniform(12, 30, quantos) / np.linalg.norm(d, axis=1))[:, None]
        q = self.notas(t)
        return float(q.mean()), float(q.std())


class _Intensidade(object):
    """Informação mútua normalizada entre a pilha e a TC."""

    def __init__(self, tc, cortes, corpo, plano, quantos=24000, semente=7):
        import cv2
        n, h, w = cortes.shape
        self.limites = _limites(max(h, w))
        kk = np.ones((max(3, h // 40),) * 2, np.uint8)
        m = np.stack([cv2.dilate(a.astype(np.uint8), kk) for a in corpo]) > 0
        rng = np.random.default_rng(semente)
        q = np.flatnonzero(m)
        q = rng.choice(q, min(quantos, len(q)), replace=False)
        k, i, j = np.unravel_index(q, m.shape)
        val = np.empty(len(q), np.float32)
        for c in np.unique(k):
            e = k == c
            val[e] = cv2.GaussianBlur(cortes[c], (0, 0), max(.8, h / 300.))[i[e], j[e]]
        val[~corpo[k, i, j]] = 0
        faixas = (np.unique(np.percentile(val[val > 0], np.linspace(0, 100, 17)[1:-1]))
                  if (val > 0).any() else [1])
        self.bm = np.where(val > 0, 1 + np.searchsorted(faixas, val), 0).astype(np.int64)
        self.nm, self.nc = len(faixas) + 2, 24
        self.p = np.stack([j, i, k], 1) - np.array([w - 1, h - 1, n - 1]) / 2.
        self.p[:, :2] += rng.uniform(-.5, .5, (len(q), 2))
        self.u = np.interp(tc, [-1000, -300, -150, -60, 0, 40, 90, 200, 500, 1500.],
                           [0, 1, 3, 7, 11, 16, 19, 21, 22, 23.]).astype(np.float32)
        self.dims = np.array(tc.shape)[:, None]
        self.b = _base(plano)

    def nota(self, th):
        from scipy import ndimage
        x = (self.p * _passos(th)[0]) @ (_giro(th[5:8]) @ self.b).T + th[2:5]
        x = x[:, ::-1].T / GRADE
        d = ((x >= 0) & (x <= self.dims - 1)).all(0)
        f = d.mean()
        if f < .35:
            return 0.
        c = ndimage.map_coordinates(self.u, x[:, d], order=1, mode="nearest", prefilter=False)
        b = self.bm[d]
        i = np.minimum(c.astype(np.int64), self.nc - 2)
        t = c - i
        q = np.bincount(np.r_[b * self.nc + i, b * self.nc + i + 1], np.r_[1 - t, t],
                        self.nm * self.nc).reshape(self.nm, self.nc)
        q /= q.sum()
        ent = lambda p: -float((p[p > 0] * np.log(p[p > 0])).sum())
        a, bb, ab = ent(q.sum(1)), ent(q.sum(0)), ent(q)
        return f * max(0., 2 * (a + bb - ab) / max(a + bb, 1e-6))

    def subir(self, th):
        from scipy.optimize import minimize
        passos = np.array([.03, .05, 4, 4, 4, 3, 3, 3, 0])

        def v(x):
            t = th + np.r_[x, 0] * passos
            t[:2] = np.clip(t[:2], *self.limites)
            return t
        r = minimize(lambda x: -self.nota(v(x)), np.zeros(8), method="Powell",
                     options=dict(xtol=.02, ftol=1e-4, maxiter=4))
        return v(r.x)


_TROCA = np.arange(256, dtype=np.uint8)
for _a in (2, 8, 10) + tuple(range(26, 50, 2)):
    _TROCA[[_a, _a + 1]] = _a + 1, _a


class _Caso(object):
    """Uma pilha, uma TC e tudo o que as duas já responderam."""

    def __init__(self, cortes, tc, plano, rede, avisar, parar):
        from scipy import ndimage
        self.plano, self.rede, self.avisar, self.parar = plano, rede, avisar, parar
        self.cortes = cortes
        self.corpo = _corpo_da_pilha(cortes)
        self.vol, corpo_tc, self.origem = _tc_em_grade(tc)
        parar()
        z = GRADE / GRADE_DA_REDE
        self.so_corpo = np.where(self.corpo, cortes, 0)
        avisar(.08, "Lendo a anatomia da TC")
        rot = rede.rotular(ndimage.zoom(self.vol, z, order=1)).copy()
        pele = _casca(ndimage.zoom(corpo_tc.astype(np.uint8), z, order=0) > 0)
        pele[[0, -1]] = False
        rot[pele & (rot == 0)] = PELE
        self.alvo = _Superficies(rot, np.zeros(3))
        self.intensidade = _Intensidade(self.vol, cortes, self.corpo, plano)

    def ler(self, escala, entre, ordem=1):
        """Rotula a pilha nesta geometria e casa com a TC."""
        from scipy import ndimage
        self.parar()
        escala, entre = (math.exp(round(math.log(x) / .05) * .05) for x in (escala, entre))
        v = _pilha_em_grade(self.so_corpo, self.plano, escala, entre, ordem)
        rot = self.rede.rotular(v).copy()
        rot[(rot == 0) & _casca(ndimage.binary_fill_holes(ndimage.binary_opening(v > 8)))] = PELE
        self.parar()
        return self._casar(rot, escala, entre, ordem)

    def espelhar(self, r):
        """A mesma leitura vista no espelho: direita e esquerda trocam de nome e de lugar."""
        # GUARDA: no plano sagital o espelho é a ordem dos cortes, não o lado da imagem.
        sag = self.plano == "sagital"
        return self._casar(_TROCA[r["rot"]][:, :, ::-1], *r["lida"],
                           -r["ordem"] if sag else r["ordem"])

    def refletir(self, th):
        """A pose que põe a pilha espelhada no lugar, refletida no plano médio do paciente."""
        c = self.alvo.classe
        meio = c[ENCEFALO if ENCEFALO in c else PELE if PELE in c else min(c)]["centro"][0]
        ordem = -th[8] if self.plano == "sagital" else th[8]
        return np.r_[th[:2], 2 * meio - th[2], th[3:6], -th[6:8], ordem]

    def _casar(self, rot, escala, entre, ordem):
        lida = _base(self.plano) * [escala, escala, entre * ordem]
        bi = np.linalg.inv(lida)
        n, h, w = self.cortes.shape
        borda = [4 / escala, 4 / escala, 1.01]
        lim = np.maximum(np.array([w, h, n]) / 2. - borda, 1)
        est = _Superficies(rot, -(np.array(rot.shape[::-1]) - 1) / 2. * GRADE_DA_REDE,
                           lambda p: (np.abs(p) < lim).all(-1), bi)
        e = _Encaixe(est, (escala, lida), self.alvo, self.plano, max(h, w))
        th = e.achar(escala, entre, ordem)
        return dict(lida=(escala, entre), ordem=ordem, rot=rot, encaixe=e, th=th,
                    apoio=0. if th is None else e.apoio(th))

    def tecido(self, th, quantos):
        return _Tecido(self.vol, self.cortes, self.corpo, self.plano, math.exp(th[0]), quantos)


GROSSO = np.array([.04, .09, 6, 6, 7, 4, 4, 4])
FINO = GROSSO / 3
PRESO = np.array([0, 0, 1, 1, 1, 1, 1, 1])


def _nitidez(nota, fundo):
    return (nota - fundo[0]) / max(fundo[1], 1e-6)


def _perto(a, b, limites):
    return bool((np.abs(a[:2] - b[:2]) <= limites).all())


def _tentar(caso, escala, entre, ordem):
    """Lê nesta geometria e relê onde a anatomia mandar."""
    r = None
    for _ in range(3):
        lida = caso.ler(escala, entre, ordem)
        if lida["th"] is None:
            break
        r = max(r or lida, lida, key=lambda x: x["apoio"])
        if _perto(lida["th"], np.log(lida["lida"]), (.1, .15)):
            break
        escala, entre = np.exp(lida["th"][:2])
    if r:
        r.update(corpo=False, cabeca=r["encaixe"].cabeca)
        if r["cabeca"] or r["apoio"] > APOIO_DO_CORPO:
            _medir(caso, r)
    return r


def _medir(caso, r, partida=None):
    """Assenta uma leitura pelo tecido e pela intensidade, cada um partindo da anatomia."""
    caso.parar()
    if r["th"] is None:
        r["th"] = partida
    th = r["th"]
    r["cabeca"] = r["encaixe"].cabeca
    r["metades"] = r["encaixe"].metades(th) if r["apoio"] > APOIO_DO_CORPO and not r["cabeca"] else []
    r["corpo"] = bool(r["metades"])
    r["intensidade"] = caso.intensidade.subir(th if r["corpo"] or partida is None else partida)
    t = caso.tecido(th, PEDACOS * 3 // 5)
    inicios = [th]
    if not r["corpo"]:
        # GUARDA: só o encéfalo e a pele mal seguram a distância entre cortes; por isso parte também de perto.
        inicios += [th + [0, e, 0, 0, 0, 0, 0, 0, 0] for e in (-.2, .2)] + [r["intensidade"]]
    r["nota"], r["tecido"] = max((t.subir(i, GROSSO) for i in inicios), key=lambda x: x[0])
    r["nitidez"] = _nitidez(r["nota"], t.fundo(r["tecido"]))
    caso.parar()
    return r


def _investigar(caso, escala, entre):
    """As medidas de que a decisão precisa, sem decidir nada, ou None sem anatomia em comum."""
    tentadas = []
    outra = CAMPO_ALTERNATIVO / max(caso.cortes.shape[1:])
    for i, (e, ordem, texto) in enumerate((
            (escala, 1, "Testando o ajuste padrão"), (outra, 1, "Procurando a escala"),
            (escala, -1, "Conferindo a ordem dos cortes"), (outra, -1, "Conferindo a ordem dos cortes"))):
        if ordem < 0 and caso.plano == "sagital":
            break
        caso.avisar(.25 + .1 * i, texto)
        r = _tentar(caso, e, entre, ordem)
        if r:
            tentadas.append(r)
            if r["corpo"] or (r["cabeca"] and r["nitidez"] > 4 and r["nota"] > CRANIO["nota"]
                              and _perto(r["tecido"], r["intensidade"], CRANIO["outros"])):
                break
    if not tentadas:
        return None
    a = max(tentadas, key=lambda r: (r["corpo"], r.get("nitidez", 0), r["apoio"]))
    m = _conferir(caso, a if "nitidez" in a else _medir(caso, a), escala, entre)
    if caso.plano == "sagital" and m["lado"] < -LADO:
        # GUARDA: no sagital a ordem dos cortes é o lado do paciente: aqui o espelho é só a ordem.
        m = _conferir(caso, _medir(caso, caso.espelhar(m["melhor"]), m["refletida"]), escala, entre)
    return m


def _repetir(caso, t, th):
    """A mesma busca com outros recortes e outros pontos: sem cada ponta da imagem, por sorteio e pela intensidade."""
    centros = t.p.reshape(-1, t.k, 3).mean(1)
    fica = []
    for v in centros.T:
        a, b = np.percentile(v, (30, 70))
        fica += [v >= a, v <= b]
    rng = np.random.default_rng(5)
    fica += [rng.random(len(centros)) < .5 for _ in range(2)]
    r = []
    for f in fica:
        caso.parar()
        r.append(t.subir(th, FINO * 1.5, 5, t.peso * f)[1])
    for s in (11, 12):
        caso.parar()
        r.append(_Intensidade(caso.vol, caso.cortes, caso.corpo, caso.plano, 12000, s).subir(th))
    return r


def _conferir(caso, a, escala, entre):
    m = dict(melhor=a)
    caso.avisar(.65, "Ajustando a escala")
    t = caso.tecido(a["tecido"], PEDACOS)
    m["nota"], th = t.subir(a["tecido"], FINO * 1.5)
    m["tecido"] = th
    m["fundo"] = t.fundo(th)
    m["metades"] = [t.subir(th, FINO, 6, t.peso * (t.corte % 2 == i))[1] for i in (0, 1)]
    caso.parar()
    caso.avisar(.75, "Conferindo se a imagem está espelhada")
    e, o = caso.espelhar(a), t.espelhado(caso.plano)
    # GUARDA: o espelho parte da pose achada, refletida; partindo de outra, perde por não ter chegado lá.
    m["refletida"] = x = o.subir(o.subir(caso.refletir(th), GROSSO, 6)[1], FINO * 1.5, 6)[1]
    dif = (t.pedacos(th) - o.pedacos(x)) * t.peso
    m["lado"] = float(dif.sum() / max(np.sqrt((dif ** 2).sum()), 1e-9)
                      + 10 * math.log((a["apoio"] + .5) / (e["apoio"] + .5)))
    caso.parar()
    caso.avisar(.9, "Conferindo a posição")
    # GUARDA: no corpo a anatomia dá a medida; no crânio, tecido e intensidade, que erram para lados opostos.
    fim = (a["th"] if a["corpo"] else (2 * th + a["intensidade"]) / 3)[:2]
    m["fim"] = t.subir(np.r_[fim, th[2:]], FINO * PRESO, 5)[1]
    m["repeticoes"] = _repetir(caso, t, m["fim"])
    m["padrao"] = t.subir(np.r_[math.log(escala), math.log(entre), th[2:]], GROSSO * PRESO, 6)
    return m


CAMPO_ALTERNATIVO = 400.
APOIO_DO_CORPO = 5.
NITIDEZ_DO_CORPO = 3.
CRANIO = dict(nota=.42, nitidez=4.5, metades=(.02, .05), outros=(.04, .08))
LADO = 3.
PADRAO_ENCAIXA = (.02, .05)
# GUARDA: é o erro que sobra mesmo quando os métodos concordam, medido em ressonâncias públicas com a TC da
# mesma pessoa (escala, distância); baixar um destes pede medir de novo, senão a margem fica menor que o erro.
ERRO_DO_METODO = {"cranio": (.02, .06), "corpo": (.06, .15)}
LIMITE_DA_MARGEM = CRANIO["outros"]
# GUARDA: nestes motivos o encaixe não presta; o valor achado não vai para os campos nem aparece com margem.
FRACOS = ("nota_baixa", "pouca_anatomia")


def _margem(m):
    """Quanto a escala e a distância podem estar erradas, em ln: o espalhamento das repetições e o erro do método."""
    a, fim = m["melhor"], m["fim"][:2]
    todos = ([m["tecido"], a["intensidade"]] + list(m["metades"]) + list(m["repeticoes"])
             + (list(a["metades"]) + [a["th"]] if a["corpo"] else []))
    espalha = np.sqrt(np.mean([(x[:2] - fim) ** 2 for x in todos], 0))
    return np.hypot(2 * espalha, ERRO_DO_METODO["corpo" if a["corpo"] else "cranio"])


def _decidir(m):
    """(confiável, motivo, th, margem em ln) a partir das medidas."""
    if not m:
        return False, "pouca_anatomia", None, None
    a, th, lado = m["melhor"], m["fim"], m["lado"]
    outros = [m["tecido"], a["intensidade"]]
    if a["corpo"]:
        partes = [np.abs(x[:2] - a["th"][:2]) for x in a["metades"]]
        longe = [np.abs(x[:2] - a["th"][:2]) for x in outros]
    else:
        partes = [np.abs(m["metades"][0][:2] - m["metades"][1][:2])]
        longe = [np.abs(outros[0][:2] - outros[1][:2])]
    partes, longe = np.max(partes, 0), np.max(longe, 0)
    inc = _margem(m)
    nitidez = _nitidez(m["nota"], m["fundo"])
    if not a["corpo"] and not a["cabeca"]:
        return False, "pouca_anatomia", th, inc
    # GUARDA: a força do encaixe vem antes do lado; a TC de outra pessoa também encaixa um pouco melhor no espelho.
    if nitidez < (CRANIO["nitidez"] if a["cabeca"] else NITIDEZ_DO_CORPO) or (
            a["cabeca"] and m["nota"] < CRANIO["nota"]):
        return False, "nota_baixa", th, inc
    if lado < -LADO:
        return False, "espelhada", th, inc
    # GUARDA: o tronco muda de espessura entre os exames e todos os métodos seguem a mudança;
    # só o crânio, que é rígido, confirma.
    if not a["cabeca"]:
        return False, "tronco", th, inc
    if (partes > CRANIO["metades"]).any() or (longe > CRANIO["outros"]).any():
        return False, "discordam", th, inc
    if lado < LADO:
        return False, "lado", th, inc
    if (inc > LIMITE_DA_MARGEM).any():
        return False, "margem", th, inc
    return True, "ok", th, inc


def _para_o_recibo(m):
    par = lambda th: [round(math.exp(th[0]), 4), round(math.exp(th[1]), 3)]
    a = m["melhor"]
    return {"caminho": "corpo" if a["corpo"] else "cranio",
            "anatomia": {"escala_e_espacamento": par(a["th"]), "apoio": round(a["apoio"], 2),
                         "metades": [par(x) for x in a["metades"]]},
            "tecido": {"escala_e_espacamento": par(m["tecido"]), "nota": round(m["nota"], 3),
                       "fora_do_lugar": [round(x, 3) for x in m["fundo"]],
                       "metades": [par(x) for x in m["metades"]]},
            "intensidade": {"escala_e_espacamento": par(a["intensidade"])},
            "repeticoes": [par(x) for x in m["repeticoes"]], "lado": round(m["lado"], 1)}


def detectar(cortes, tc, *, plano, escala_mm, espacamento_mm, progresso=None, cancelar=None):
    """Testa o ajuste padrão e procura a escala e o espaçamento em que a pilha encaixa na TC."""
    t0 = time.time()

    def avisar(f, texto):
        if progresso:
            progresso(f, texto)

    def parar():
        if cancelar and cancelar():
            raise Cancelado()

    def fim(confiavel, motivo, padrao=None, achado=None, matriz=None, metodos=None):
        return {"confiavel": bool(confiavel), "motivo": motivo,
                "padrao": padrao or {"nota": 0., "encaixa": False}, "achado": achado,
                "matriz": matriz, "segundos": round(time.time() - t0, 1),
                "metodos": metodos or {}}
    cortes = np.asarray(cortes, np.uint8)
    if len(cortes) < MINIMO_DE_CORTES:
        return fim(False, "poucos_cortes")
    try:
        rede = _Rede(parar)
    except (ImportError, OSError):
        return fim(False, "sem_rede")
    try:
        avisar(.02, "Preparando a TC e a imagem")
        caso = _Caso(cortes, tc, plano, rede, avisar, parar)
        if not caso.corpo.any() or not caso.alvo.classe:
            return fim(False, "pouca_anatomia")
        m = _investigar(caso, escala_mm, espacamento_mm)
    finally:
        rede.fechar()
    confiavel, motivo, th, inc = _decidir(m)
    if th is None:
        return fim(False, motivo)
    longe = np.abs(th[:2] - np.log([escala_mm, espacamento_mm]))
    perto = bool(confiavel and (longe < PADRAO_ENCAIXA).all() and th[8] > 0)
    # GUARDA: trocar o achado pelo padrão soma a distância entre os dois à margem; se ela passar do limite, fica o achado.
    encaixa = perto and bool((inc + longe <= LIMITE_DA_MARGEM).all())
    if encaixa:
        th, inc = m["padrao"][1], inc + longe
    pct = lambda x: int(min(99, math.ceil(100 * float(x))))
    matriz = _matriz(th, plano, cortes.shape, caso.origem)
    achado = {"escala_mm": float(math.exp(th[0])), "espacamento_mm": float(math.exp(th[1])),
              "ordem": int(th[8]), "nota": round(m["nota"], 3),
              "fraco": motivo in FRACOS,
              "incerteza": {"escala_pct": pct(inc[0]), "espacamento_pct": pct(inc[1])}}
    return fim(confiavel, motivo, {"nota": round(m["padrao"][0], 3), "encaixa": encaixa, "perto": perto}, achado,
               matriz.tolist(), _para_o_recibo(m))


def fundir(cortes, tc, matriz, *, plano, indice, eixo, lado_px):
    """(pilha, TC) em uint8 no mesmo quadro quadrado; eixo 0 fixa o corte, 1 a linha, 2 a coluna."""
    import SimpleITK as sitk
    from scipy import ndimage
    m = np.array(matriz, float)
    forma = np.array(cortes.shape[::-1])
    passo = np.linalg.norm(m[:3, :3], axis=0)
    u = m[:3, :3] / passo
    fixo = 2 - int(eixo)
    a, b = (i for i in range(3) if i != fixo)
    base = _base(plano)
    for i in (a, b):
        # GUARDA: deitado ou em pé sai do plano declarado, igual ao corte da conferência da conversão.
        if abs(base[2, i]) > .5 or (abs(base[1, i]) > .5 and not (abs(base[2, [a, b]]) > .5).any()):
            vert = i
    hor = b if vert == a else a
    dv, dh = u[:, vert], u[:, hor]
    e = int(np.abs(base[:, vert]).argmax())
    dv = dv * (np.sign(dv[e]) or 1) * (-1 if e == 2 else 1)
    e = int(np.abs(base[:, hor]).argmax())
    dh = dh * (np.sign(dh[e]) or 1)
    i = (forma - 1) / 2.
    i[fixo] = indice
    centro = m[:3, :3] @ i + m[:3, 3]
    mm = max(forma[a] * passo[a], forma[b] * passo[b]) / float(lado_px)
    g = (np.arange(lado_px) - (lado_px - 1) / 2.) * mm
    x = (centro[:, None, None] + dv[:, None, None] * g[None, :, None]
         + dh[:, None, None] * g[None, None, :]).reshape(3, -1)
    q = np.linalg.inv(m[:3, :3]) @ (x - m[:3, 3:4])
    q[fixo] = indice
    im = ndimage.map_coordinates(cortes, q[::-1], order=1, output=np.float32, cval=0)
    d = np.array(tc.GetDirection()).reshape(3, 3) * np.array(tc.GetSpacing())
    q = np.linalg.inv(d) @ (x - np.array(tc.GetOrigin())[:, None])
    hu = ndimage.map_coordinates(sitk.GetArrayViewFromImage(tc), q[::-1], order=1,
                                 output=np.float32, cval=-1000)
    hu = np.clip((hu + 160) * (255 / 400.), 0, 255)
    return tuple(np.rint(t).astype(np.uint8).reshape(lado_px, lado_px) for t in (im, hu))


if __name__ == "__main__":
    _servir(*sys.argv[1:4])
