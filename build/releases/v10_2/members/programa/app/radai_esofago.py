"""Esôfago inteiro, do primeiro corte até o estômago.

O esôfago é um tubo de parede elástica: apertado contra a coluna ele achata e alarga, mas a circunferência quase não muda de
um corte para o outro, e ele nunca some. A rede afina as pontas, perde o trecho apertado e às vezes o deixa solto do estômago.
Cada corte que falhou é refeito pela forma dos vizinhos bons, no espaço que os outros órgãos deixam; o corte bom não muda.

Nenhum peso treinado aqui. Volumes em [z para a cabeça, y para trás, x para a esquerda]; medidas em mm.
Saída: rascunho para revisão médica.
"""
import cv2
import numpy as np
from scipy import ndimage as ndi
from skimage.graph import MCP_Geometric

VIZ = np.ones((3, 3, 3), bool)
NO_CORTE = np.array([[[0, 1, 0], [1, 1, 1], [0, 1, 0]]], bool)
FOLGA_MM = 30.0
MINIMO_MM = 12.0
PERTO_MM = 30.0
VALE_MM = 60.0
LISO_MM = 7.0
PONTA_MM = 9.0
JANELA_DA_PONTA_MM = 27.0
PONTA_CHEIA = 0.85
VOLTA_MIN = 0.70
AREA_MIN = 0.45
PERDIDA = 0.60
AVISA_MM = 10.0
SAI_NO_MAXIMO, GANHA_ML = 0.15, 5.0
MODELO, AFINA_MM = 0.90, 7.5
VOLTA_ACIMA_DO_COMUM = 1.1
CHEGA = 1.00
CRESCE_MM = 9.0
CEDE_MM = 3.0
BUSCA_MM = (3.0, 14.0)
ABRE, VOLTA_AO_EIXO = 0.5, 5e-3
RIGIDEZ = 0.35
SANGUE_HU, OSSO_HU, GORDURA_HU, AR_HU = 130.0, 250.0, -40.0, -200.0
MOLE_HU, GRAO_HU = 180.0, 20.0
BORDA_DA_TC_MM = 10.0
PONTE_MM = 45.0
FIM_MM = 6.0
LARGURA_MM = 10.0
CONTATO, SECAO_MM2 = 0.90, 150.0
LASCA = 0.35
DESCE_MM = 18.0
ILHA_ML = 0.3
LUZ_NA_BORDA = 0.25
LUZ_MM, LUZ_ML = 7.5, 0.1
CONTINUA = 0.6
LUZ_DENTRO_ML, LUZ_FORA_ML, PESO_DA_LUZ = 0.03, 4.0, 1.5

CEDEM = ("heart", "heart_model", "pericardium", "pulmonary_vein", "atrial_appendage_left")
NUNCA = ("trachea", "aorta", "liver", "spleen", "superior_vena_cava", "inferior_vena_cava", "thyroid_gland", "spinal_cord",
         "brachiocephalic_trunk", "brachiocephalic_vein_left", "brachiocephalic_vein_right", "common_carotid_artery_left",
         "common_carotid_artery_right", "subclavian_artery_left", "subclavian_artery_right", "adrenal_gland_left",
         "adrenal_gland_right", "kidney_left", "kidney_right", "pancreas", "portal_vein_and_splenic_vein",
         "lung_upper_lobe_left", "lung_lower_lobe_left", "lung_upper_lobe_right", "lung_middle_lobe_right",
         "lung_lower_lobe_right", "lung_left", "lung_right", "autochthon_left", "autochthon_right") + tuple(
             "vertebrae_%s%d" % (r, i) for r, n in (("C", 7), ("T", 12), ("L", 3)) for i in range(1, n + 1))


def consulta(nome):
    """O que a correção lê na série, mesmo quando ninguém pediu a entrega; vazio para quem não é o esôfago."""
    # GUARDA: só rótulos da mesma rede do esôfago. O pericárdio e o intestino fariam rodar outra rede; o pericárdio só é lido se já existe.
    return NUNCA + ("heart", "pulmonary_vein", "atrial_appendage_left", "stomach") if nome in ("esophagus", "esophagus_cervical") else ()


def circunferencia(m, sp):
    """Perímetro do contorno em mm, pela borda alisada: o serrilhado do pixel não conta."""
    if not m.any():
        return 0.0
    ys, xs = np.flatnonzero(m.any(1)), np.flatnonzero(m.any(0))
    a = np.pad(m[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1], 3).astype(np.float32)
    a = cv2.GaussianBlur(cv2.resize(a, None, fx=3, fy=3, interpolation=cv2.INTER_LINEAR), (0, 0), 1.5) > .5
    aneis, _ = cv2.findContours(a.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    escala = np.array((sp[1], sp[0]), np.float32) / 3
    return .95 * sum(cv2.arcLength(c.astype(np.float32) * escala, True) for c in aneis)


def assinada(m, sp):
    """Distância à borda, positiva dentro."""
    m = np.pad(m, 1)
    d = ndi.distance_transform_edt(m, sampling=sp) - ndi.distance_transform_edt(~m, sampling=sp)
    return d[1:-1, 1:-1].astype(np.float32)


def centro(m, sp):
    yy, xx = np.nonzero(m)
    return np.array((yy.mean() * sp[0], xx.mean() * sp[1]))


def levar(campo, de, para, sp):
    """O campo de um corte com o centro levado de um ponto a outro."""
    d = (np.asarray(para) - np.asarray(de)) / np.asarray(sp)
    return cv2.warpAffine(campo, np.float32([[1, 0, d[1]], [0, 1, d[0]]]), campo.shape[::-1], flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=float(campo.min()))


def alisar(m, livre, sp):
    """Borda lisa com a mesma área, sem sair do espaço livre: a faixa fina não some."""
    n = int(m.sum())
    if n < 4:
        return m
    campo = np.where(livre, ndi.gaussian_filter(m.astype(np.float32), [1.0 / s for s in sp]), 0)
    novo = campo >= max(float(np.partition(campo.ravel(), -n)[-n]), 1e-3)
    lab, k = ndi.label(novo)
    return novo if k < 2 else lab == 1 + int(np.bincount(lab.ravel())[1:].argmax())


def sem_ruido(hu):
    """A TC com a mediana de cada corte. A de grão grosso passa por uma janela maior; senão a parte mole vira peneira."""
    h = np.stack([cv2.medianBlur(c, 3) for c in hu.astype(np.float32)])
    mole = (h > GORDURA_HU) & (h < MOLE_HU)
    if mole.any() and np.median(np.abs(hu - h)[mole]) > GRAO_HU:
        h = np.stack([cv2.medianBlur(cv2.medianBlur(c, 5), 5) for c in hu.astype(np.float32)])
    return h


class Perfil(object):
    """Área e circunferência de cada corte, e o que se espera delas."""

    def __init__(self, m, sp):
        zs = np.flatnonzero(m.any((1, 2)))
        self.z0, self.z1, self.dz = int(zs[0]), int(zs[-1]), sp[0]
        faixa = range(self.z0, self.z1 + 1)
        self.area = np.array([m[z].sum() for z in faixa], float) * sp[1] * sp[2]
        self.volta = np.array([circunferencia(m[z], sp[1:]) for z in faixa])
        self.area_ref, self.volta_ref = self._referencia(self.area, 1.5), self._referencia(self.volta, VOLTA_ACIMA_DO_COMUM)
        # GUARDA: o corte que tem contorno é julgado pela vizinhança curta; um trecho longo e regular mais fino é a pessoa, não falha.
        self.area_perto = self._referencia(self.area, 1.5, PERTO_MM)
        self.volta_perto = self._referencia(self.volta, VOLTA_ACIMA_DO_COMUM, PERTO_MM)

    def cortes(self, mm):
        return max(1, int(round(mm / self.dz)))

    def _referencia(self, v, teto, vale=VALE_MM):
        """O menor dos dois lados de cada vale; nas pontas, o que os cortes seguintes mostram."""
        liso = ndi.median_filter(v, 2 * (self.cortes(LISO_MM) // 2) + 1, mode="nearest")
        ponta, janela = self.cortes(PONTA_MM), self.cortes(JANELA_DA_PONTA_MM)
        if len(v) <= janela + ponta:
            return np.full(len(v), np.percentile(v[v > 0], 75))
        # GUARDA: a falha que começa perto da ponta não conta; com ela na mediana, uma ponta murcha passa por inteira.
        comum = np.median(v[v > 0])
        for fatia, perto in ((slice(None, ponta), v[ponta:janela]), (slice(-ponta, None), v[-janela:-ponta])):
            cheios = perto[perto > 0.5 * comum]
            liso[fatia] = np.median(cheios if len(cheios) else perto if perto.any() else v[v > 0])
        k = 2 * (self.cortes(vale) // 2) + 1
        ref = ndi.grey_closing(np.pad(liso, k, mode="edge"), size=k)[k:-k]
        return np.minimum(ref, teto * comum)

    def bons(self):
        """Cortes que ficam como a rede fez. Nas pontas a régua é a seção inteira."""
        b = (self.area > 0) & (self.volta >= VOLTA_MIN * self.volta_perto) & (self.area >= AREA_MIN * self.area_perto)
        ponta = self.cortes(PONTA_MM + 3)
        for fatia in (slice(0, ponta), slice(-ponta, None)):
            b[fatia] &= self.area[fatia] >= PONTA_CHEIA * self.area_ref[fatia]

        for a, u in _trechos(~b):
            if not (self.volta[a:u + 1] < PERDIDA * self.volta_ref[a:u + 1]).any():
                continue
            for passo, i in ((-1, a - 1), (1, u + 1)):
                for i in range(i, i + passo * self.cortes(AFINA_MM), passo):
                    if not 0 < i < len(b) - 1 or self.volta[i] >= MODELO * self.volta_ref[i]:
                        break
                    b[i] = False
        return b


class Tubo(object):
    """O esôfago num recorte da série, com o que está em volta."""

    def __init__(self, m, hu, nunca, cede, estomago, sp):
        self.m, self.hu, self.sp, self.p = m.copy(), sem_ruido(hu), sp, sp[1:]
        lab, k = ndi.label(estomago, VIZ)
        if k > 1:
            tam = np.bincount(lab.ravel())[1:]
            estomago = np.isin(lab, np.flatnonzero(tam >= .1 * tam.max()) + 1)
        self.estomago = estomago
        fixo = nunca | estomago

        lab, _ = ndi.label((self.hu > OSSO_HU) & ~m & ~estomago, VIZ)
        self.livre = ~(fixo | np.isin(lab, np.setdiff1d(np.unique(lab[ndi.binary_dilation(nunca, VIZ)]), 0)))
        self.luz = ar_do_tubo(m, self.hu, fixo, sp)
        self.bebido = ((lab > 0) & self.livre) | self.luz
        self.cede = cede & ~fixo
        self.rede = m

    def _peso(self, z, ao_estomago=False):
        """Quanto cada ponto do corte parece esôfago."""
        w = np.where(self.mole(z), 1.0, -0.3)
        w[self.luz[z]] = PESO_DA_LUZ
        w[self.cede[z] & ~self.luz[z]] = -0.7
        w[~self.livre[z]] = -2.0
        w[self.rede[z]] = 1.5
        if ao_estomago:
            w[self.estomago[z]] = 1.5
        return w.astype(np.float32)

    def mole(self, z):
        h = self.hu[z]
        return ((h > GORDURA_HU) & (h < MOLE_HU)) | self.bebido[z]

    def _trajeto(self, zs, formas, linha, preso, ao_estomago):
        """O centro em cada corte: o caminho que mais passa em parte mole, sem saltos."""
        passo = max(1.0, min(self.p))
        alcance = [min(BUSCA_MM[1], BUSCA_MM[0] + ABRE * mm) for mm in preso]
        n = int(np.ceil(max(alcance) / passo))
        g = np.arange(-n, n + 1) * passo
        gy, gx = (v.ravel() for v in np.meshgrid(g, g, indexing="ij"))
        salto = ((gy[:, None] - gy[None]) ** 2 + (gx[:, None] - gx[None]) ** 2) * RIGIDEZ / self.sp[0] ** 2
        custo, volta = np.where((gy == 0) & (gx == 0), 0.0, np.inf), []
        for z, forma, c, raio in zip(zs, formas, linha, alcance):
            campo = cv2.filter2D(self._peso(z, ao_estomago), cv2.CV_32F, forma.astype(np.float32) / max(1, forma.sum()),
                                 borderType=cv2.BORDER_REPLICATE)
            nota = ndi.map_coordinates(campo, ((c[0] + gy) / self.p[0], (c[1] + gx) / self.p[1]), order=1, mode="nearest")
            unario = np.where(np.hypot(gy, gx) <= raio + 1e-6, -nota + VOLTA_AO_EIXO * (gy ** 2 + gx ** 2), np.inf)
            total = custo[None] + salto
            volta.append(total.argmin(1))
            custo = total.min(1) + unario
        return gy, gx, custo, salto, volta

    def _caminho(self, zs, formas, linha, preso, fechado, ao_estomago=False):
        gy, gx, custo, salto, volta = self._trajeto(zs, formas, linha, preso, ao_estomago)
        zero = int(np.flatnonzero((gy == 0) & (gx == 0))[0])
        k = int(np.argmin(custo + salto[zero])) if fechado else int(np.argmin(custo))
        ks = []
        for v in volta[::-1]:
            ks.append(k)
            k = int(v[k])
        return [np.array((c[0] + gy[k], c[1] + gx[k])) for c, k in zip(linha, ks[::-1])]

    def _corte(self, z, campo, volta):
        """A seção neste corte: a forma dos vizinhos no espaço livre, achatada até recuperar a circunferência."""
        h, cede = self.hu[z], self.cede[z]
        mole = self.livre[z] & self.mole(z)
        base = ((campo > 0) | self.rede[z]) & self.livre[z] & ~cede
        etapas = [mole & ~cede]
        if cede.any():
            fundo = ndi.distance_transform_edt(cede, sampling=self.p)
            etapas.append(etapas[0] | (mole & cede & (fundo <= CEDE_MM) & (h < SANGUE_HU)))
        if not base.any():
            longe = np.where(etapas[-1], campo, -np.inf)
            if longe.max() < -CRESCE_MM:
                return base
            base = longe >= longe.max()
        feito = base
        for onde in etapas:
            for cresce in np.arange(0.0, CRESCE_MM + .1, .5):
                if circunferencia(feito, self.p) >= CHEGA * volta:
                    break
                lab, _ = ndi.label(base | (onde & (campo > -cresce)))
                feito = np.isin(lab, np.unique(lab[base]))
            else:
                continue
            break
        return alisar(feito, self.livre[z] & (feito | (onde & (campo > -CRESCE_MM))), self.p)

    def entre(self, d, u):
        """Refaz os cortes entre dois bons, d embaixo e u em cima."""
        zs = list(range(d + 1, u))
        cd, cu = centro(self.m[d], self.p), centro(self.m[u], self.p)
        fd, fu = assinada(self.m[d], self.p), assinada(self.m[u], self.p)
        meio = (np.array(fd.shape) // 2) * np.array(self.p)
        fd0, fu0 = levar(fd, cd, meio, self.p), levar(fu, cu, meio, self.p)
        t = [(z - d) / float(u - d) for z in zs]
        campos = [(1 - v) * fd0 + v * fu0 for v in t]
        linha = [(1 - v) * cd + v * cu for v in t]
        preso = [min(z - d, u - z) * self.sp[0] for z in zs]
        cs = self._caminho(zs, [self._nucleo(c) for c in campos], linha, preso, True)
        vd, vu = circunferencia(self.m[d], self.p), circunferencia(self.m[u], self.p)
        for z, c, campo, v in zip(zs, cs, campos, t):
            self.m[z] = self._corte(z, levar(campo, meio, c, self.p), (1 - v) * vd + v * vu)

    def _nucleo(self, campo):
        r = min(campo.shape[0] // 2, campo.shape[1] // 2, int(np.ceil(22.0 / min(self.p))))
        cy, cx = campo.shape[0] // 2, campo.shape[1] // 2
        return campo[max(0, cy - r):cy + r + 1, max(0, cx - r):cx + r + 1] > 0

    def ponta(self, bom, ate, basta=None):
        """Leva a seção inteira do último corte bom até a ponta, seguindo o eixo; com basta, vai só até ele dizer que chega."""
        s = 1 if ate > bom else -1
        zs = list(range(bom + s, ate + s, s))
        if not zs:
            return
        antes = [z for z in range(bom, bom - s * (int(round(15.0 / self.sp[0])) + 1), -s)
                 if 0 <= z < len(self.m) and self.m[z].any()]
        cs = np.array([centro(self.m[z], self.p) for z in antes])
        inclina = np.zeros(2)
        if len(antes) > 2:
            inclina = np.array([np.polyfit(antes, cs[:, i], 1)[0] for i in (0, 1)]) * s
        campo = assinada(self.m[bom], self.p)
        meio = (np.array(campo.shape) // 2) * np.array(self.p)
        campo = levar(campo, cs[0], meio, self.p)
        linha = [cs[0] + inclina * (i + 1) for i in range(len(zs))]
        caminho = self._caminho(zs, [self._nucleo(campo)] * len(zs), linha,
                                [(i + 1) * self.sp[0] for i in range(len(zs))], False, basta is not None)
        volta = circunferencia(self.m[bom], self.p)
        for z, c in zip(zs, caminho):
            if not self.rede[z].any() and np.mean(self.hu[z] > GORDURA_HU) < .02:
                break
            self.m[z] = self._corte(z, levar(campo, meio, c, self.p), volta)
            if basta is not None and basta():
                break

    def contato(self):
        """Área em mm² por onde o esôfago encosta no estômago."""
        faces = (self.sp[1] * self.sp[2], self.sp[0] * self.sp[2], self.sp[0] * self.sp[1])
        soma = 0.0
        for eixo, face in enumerate(faces):
            a, b = [slice(None)] * 3, [slice(None)] * 3
            a[eixo], b[eixo] = slice(1, None), slice(None, -1)
            a, b = tuple(a), tuple(b)
            soma += face * (np.count_nonzero(self.m[a] & self.estomago[b]) + np.count_nonzero(self.m[b] & self.estomago[a]))
        return soma

    def vao(self):
        """Distância em mm do fim do esôfago ao estômago."""
        z0 = int(np.flatnonzero(self.m.any((1, 2)))[0])
        fim = np.zeros_like(self.m)
        fim[z0:z0 + int(round(FIM_MM / self.sp[0])) + 1] = self.m[z0:z0 + int(round(FIM_MM / self.sp[0])) + 1]
        return float(ndi.distance_transform_edt(~self.estomago, sampling=self.sp)[fim].min())

    def ligado(self, area):
        return self.contato() >= CONTATO * min(area, SECAO_MM2)

    def sem_lasca(self, ate, area):
        """Tira de baixo os cortes em que o tubo já entrou no estômago e só sobrou uma lasca em volta dele."""
        preso = self.ligado(area)
        for z in range(int(np.flatnonzero(self.m.any((1, 2)))[0]), ate):
            corte = self.m[z].copy()
            if corte.sum() * self.p[0] * self.p[1] >= LASCA * area or not self.estomago[z].any():
                break
            self.m[z] = False
            if preso and not self.ligado(area):
                self.m[z] = corte
                break

    def ate_o_estomago(self, area, volta):
        """Fecha o vão entre o fim do esôfago e o estômago pelo tecido entre os dois; devolve o vão em mm, ou None sem caminho.

        É um tubo do calibre do esôfago em volta do caminho mais curto pela parte mole, que desvia do fígado, da aorta e do pulmão."""
        z0 = int(np.flatnonzero(self.m.any((1, 2)))[0])
        alto = min(len(self.m), z0 + int(round(FIM_MM / self.sp[0])) + 1)
        baixo = max(0, z0 - int(round(PONTE_MM / self.sp[0])))
        cx = (slice(baixo, min(len(self.m), alto + int(round(10.0 / self.sp[0])))),)
        m, est, livre, h = self.m[cx], self.estomago[cx], self.livre[cx] & ~self.cede[cx], self.hu[cx]
        if not est.any():
            return None
        raio = min(LARGURA_MM, float(np.sqrt(area / np.pi)))
        mole = ((h > GORDURA_HU) & (h < MOLE_HU)) | self.bebido[cx]
        # GUARDA: passar rente a um vizinho custa mais; sem isto o caminho raspa a quina dele e o tubo sai pela metade.
        custo = np.where(mole, 1.0, 2.5) + np.clip(1.0 - ndi.distance_transform_edt(livre, sampling=self.sp) / raio, 0.0, 1.0)
        custo[h < AR_HU] = 6.0
        custo[~livre] = np.inf
        custo[m | est] = 1.0
        fim = m.copy()
        fim[alto - baixo:] = False
        borda = fim & ndi.binary_dilation((livre | est) & ~m, VIZ)
        if not borda.any():
            return None
        busca = MCP_Geometric(custo, sampling=self.sp)
        chega = np.where(est, busca.find_costs(np.argwhere(borda), max_cumulative_cost=2.5 * PONTE_MM)[0], np.inf)
        if not np.isfinite(chega.min()):
            return None
        vao = float(ndi.distance_transform_edt(~est, sampling=self.sp)[fim].min())
        if vao > PONTE_MM:
            return None
        fora = np.ones(m.shape, bool)
        fora[tuple(np.transpose(busca.traceback(np.unravel_index(int(chega.argmin()), chega.shape))))] = False
        d, eixo = ndi.distance_transform_edt(fora, sampling=self.sp, return_indices=True)
        tubo = (d <= raio) & livre & ~est & ((h > AR_HU) & (h < OSSO_HU) | mole | ~fora)
        tubo[alto - baixo:] = False

        _, trecho = np.unique(np.ravel_multi_index(eixo[:, tubo], m.shape), return_inverse=True)
        cheio = np.bincount(trecho, mole[tubo]) / np.bincount(trecho)
        tubo[tubo] = mole[tubo] | (cheio[trecho] < 0.5)
        lab, _ = ndi.label(m | tubo, VIZ)
        self.m[cx] = np.isin(lab, np.unique(lab[fim]))
        for z in range(baixo, z0):
            if self.m[z].any():
                self.m[z] |= self._corte(z, assinada(self.m[z], self.p), volta)
        return vao


def _alinhadas(m, sp):
    """A peça principal e as que continuam o mesmo tubo; o resto é ilha."""
    lab, k = ndi.label(m, VIZ)
    if k < 2:
        return m
    voxel = sp[0] * sp[1] * sp[2] / 1000.0
    ml = np.bincount(lab.ravel())[1:] * voxel
    cx = ndi.find_objects(lab)
    fica = {int(ml.argmax()) + 1}
    for i in np.argsort(-ml) + 1:
        if i in fica or ml[i - 1] < .05:
            continue
        a = cx[i - 1][0]
        for j in fica:
            b = cx[j - 1][0]
            vao = max(b.start - a.stop, a.start - b.stop)
            if vao < -max(1, .3 * (a.stop - a.start)) or vao * sp[0] > VALE_MM:
                continue
            em_cima = a.start >= b.start
            zi, zj = (a.start, b.stop - 1) if em_cima else (a.stop - 1, b.start)
            longe = np.linalg.norm(centro(lab[zi] == i, sp[1:]) - centro(lab[zj] == j, sp[1:]))
            if longe <= 12.0 + .7 * max(0, vao) * sp[0]:
                fica.add(int(i))
                break
    fica |= {i + 1 for i in range(k) if ml[i] >= ILHA_ML}
    return np.isin(lab, sorted(fica))


def _sem_farelo(m, sp):
    """O tubo sem os pedacinhos que ficaram soltos ao lado dele."""
    lab, k = ndi.label(m, VIZ)
    if k < 2:
        return m
    ml = np.bincount(lab.ravel())[1:] * sp[0] * sp[1] * sp[2] / 1000.0
    return np.isin(lab, sorted({int(ml.argmax()) + 1} | {i + 1 for i in range(k) if ml[i] >= ILHA_ML}))


def _na_borda(peca, m):
    """Parte da borda da peça, no plano do corte, que é esôfago."""
    borda = ndi.binary_dilation(peca, NO_CORTE) & ~peca
    return np.count_nonzero(borda & m) / float(max(1, np.count_nonzero(borda)))


def com_a_luz(m, hu, outros, sp):
    """O esôfago com o ar que ele cerca e que nenhum outro órgão reclama."""
    lab, k = ndi.label((hu < AR_HU) & ~outros & ~m)
    if not k:
        return m
    grande = np.bincount(lab.ravel(), minlength=k + 1) * sp[0] * sp[1] * sp[2] / 1000.0 >= LUZ_ML
    luz, cxs = [], ndi.find_objects(lab)
    for i in np.setdiff1d(np.unique(lab[ndi.binary_dilation(m, NO_CORTE)]), 0):
        if grande[i]:
            cx = tuple(slice(max(0, c.start - 1), c.stop + 1) for c in cxs[i - 1])
            if _na_borda(lab[cx] == i, m[cx]) >= LUZ_NA_BORDA:
                luz.append(i)
    return m | np.isin(lab, luz) if luz else m


def ar_do_tubo(m, hu, outros, sp):
    """A luz que continua para fora do contorno da rede: ar ligado ao de dentro dele, separado do pulmão e da traqueia."""
    ar = hu < AR_HU
    lab, k = ndi.label(ar & (m | ~ndi.binary_dilation(outros, NO_CORTE)))
    if not k:
        return lab > 0
    ml = sp[0] * sp[1] * sp[2] / 1000.0
    todo, dentro = (np.bincount(v.ravel(), minlength=k + 1) * ml for v in (lab, lab[m]))
    serve = (dentro >= LUZ_DENTRO_ML) & (todo - dentro <= LUZ_FORA_ML)
    serve[0] = False
    return serve[lab] & ~outros


def luz_na_traqueia(m, traqueia, sp):
    """A luz do esôfago dilatado que a rede chamou de traqueia: no corte há duas, e esta tem a parede do esôfago em volta."""
    luz, pecas = np.zeros_like(m), {}
    for z in np.flatnonzero(m.any((1, 2)) & traqueia.any((1, 2))):
        lab, k = ndi.label(traqueia[z])
        if k < 2:
            continue
        pecas[z] = lab, k
        partes = [_na_borda((lab == i)[None], m[z][None]) for i in range(1, k + 1)]
        for i, parte in enumerate(partes):
            if parte >= LUZ_NA_BORDA and min(partes) < .5 * LUZ_NA_BORDA:
                luz[z] |= lab == i + 1
    lab, _ = ndi.label(luz, VIZ)
    for i, cx in enumerate(ndi.find_objects(lab)):
        if (cx[0].stop - cx[0].start) * sp[0] < LUZ_MM:
            luz[lab == i + 1] = False

    for passo in (1, -1):
        for z in sorted(pecas, reverse=passo < 0):
            if not 0 <= z - passo < len(m):
                continue
            lab, k = pecas[z]
            partes = ndi.mean(m[z - passo] | luz[z - passo], lab, range(1, k + 1))
            if min(partes) < .1:
                luz[z] |= np.isin(lab, np.flatnonzero(np.asarray(partes) >= CONTINUA) + 1)
    return luz


def _trechos(ruins):
    """Pares (primeiro, último) das sequências verdadeiras."""
    d = np.diff(np.r_[0, np.asarray(ruins, int), 0])
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1))


def completar(m, hu, sp, nunca, cede, estomago, borda=(False, False)):
    """O esôfago inteiro e o que foi feito. borda: se o recorte acaba, embaixo e em cima, no fim da TC."""
    nota = {"topo_mm": 0.0, "refeito_mm": 0.0, "perdido_mm": 0.0, "falhas": [], "abertas": [], "estomago": "", "ate_o_estomago_mm": 0.0,
            "antes_ml": float(m.sum()) * sp[0] * sp[1] * sp[2] / 1000.0}
    limpa = com_a_luz(_alinhadas(m, sp), hu, nunca | cede | estomago, sp)
    zs = np.flatnonzero(limpa.any((1, 2)))
    if not len(zs) or (zs[-1] - zs[0] + 1) * sp[0] < MINIMO_MM:
        nota["estomago"] = "curto"
        return m, nota
    t, p = Tubo(limpa, hu, nunca, cede, estomago, sp), Perfil(limpa, sp)
    bons = p.bons()
    if not bons.any():
        nota["estomago"] = "curto"
        return m, nota
    i0, i1 = int(np.flatnonzero(bons)[0]), int(np.flatnonzero(bons)[-1])

    for a, b in _trechos(~bons[i0:i1 + 1]):
        d, u = p.z0 + i0 + a - 1, p.z0 + i0 + b + 1
        mm = (b - a + 1) * sp[0]
        vazio = float(np.count_nonzero(p.area[i0 + a:i0 + b + 1] == 0)) * sp[0]
        if mm > VALE_MM:
            nota["abertas"].append(round(mm, 1))
            continue
        t.entre(d, u)
        nota["refeito_mm"] += mm
        fatia = slice(i0 + a, i0 + b + 1)
        nota["perdido_mm"] += float(np.count_nonzero(p.volta[fatia] < PERDIDA * p.volta_ref[fatia])) * sp[0]
        if vazio:
            nota["falhas"].append(round(vazio, 1))
    n = len(m)
    alto = n - 1 if borda[1] and (n - 1 - p.z1) * sp[0] <= BORDA_DA_TC_MM else p.z1
    if alto > p.z0 + i1:
        t.ponta(p.z0 + i1, alto)
        nota["topo_mm"] = (alto - p.z0 - i1) * sp[0]
    base = p.z0 + i0
    perto = estomago.any() and estomago[:min(n, base + p.cortes(30))].any()
    if perto:
        area, volta = (float(np.median(v[i0:i0 + p.cortes(20)])) for v in (p.area, p.volta))
        if t.ligado(area):
            nota["estomago"] = "encosta"
        else:
            if base > p.z0:
                t.ponta(base, p.z0)
            z0 = int(np.flatnonzero(t.m.any((1, 2)))[0])
            vao = 0.0 if t.ligado(area) else t.vao()

            antes = t.m.copy()
            if not t.ligado(area):
                t.ponta(z0, max(0, z0 - p.cortes(DESCE_MM)), lambda: t.ligado(area))
            if not t.ligado(area):
                t.m = antes
                if t.ate_o_estomago(area, volta) is None:
                    vao = None
            t.sem_lasca(base, area)
            nota["estomago"] = "sem_caminho" if vao is None else "ligado" if t.ligado(area) else "parcial"
            nota["ate_o_estomago_mm"] = float(vao or 0.0)
    elif borda[0] and p.z0 * sp[0] <= BORDA_DA_TC_MM:
        if base > 0:
            t.ponta(base, 0)
        nota["estomago"] = "fora_da_tc"
    else:
        nota["estomago"] = "sem_estomago"
    fim = _sem_farelo(t.m, sp)
    nota["depois_ml"] = float(fim.sum()) * sp[0] * sp[1] * sp[2] / 1000.0
    return fim, nota


def observacao(nota):
    """O que o médico precisa saber: só o que a rede falhou de verdade ou o que ficou aberto."""
    fala = []
    if nota["falhas"] or nota["perdido_mm"] >= AVISA_MM:
        fala.append("Esofago completado por codigo em %.0f mm em que a rede falhou: trecho estimado pelos vizinhos, conferir."
                    % nota["perdido_mm"])
    if nota["abertas"]:
        fala.append("Falha de %.0f mm no esofago nao foi completada: conferir." % max(nota["abertas"]))
    if nota["estomago"] in ("sem_caminho", "parcial"):
        fala.append("O fim do esofago nao chega por inteiro ao estomago: conferir.")
    elif nota["ate_o_estomago_mm"] >= AVISA_MM:
        fala.append("Os ultimos %.0f mm ate o estomago foram completados por codigo: conferir." % nota["ate_o_estomago_mm"])
    return " ".join(fala)


def na_serie(masks, grade, hu, achar=None, log=None):
    """Completa, no lugar, o esôfago da série. Devolve a observação de cada estrutura alterada."""
    nome = achar or (lambda k: k if k in masks else None)
    dizer = log or (lambda _t: None)
    k = nome("esophagus")
    if k not in masks:
        return {}
    inteira = np.asarray(masks[k], dtype=bool)
    caixas = ndi.find_objects(inteira.view(np.uint8))
    if not caixas:
        return {}
    lados = [grade.eixo_sinal(lado) for lado in ("sup", "post", "esq")]
    ordem, vira = [e for e, _ in lados], tuple(slice(None, None, s) for _, s in lados)
    sp = tuple(float(grade.spacing[e]) for e in ordem)
    cx, borda = list(caixas[0]), None
    for (eixo, sinal), mm in zip(lados, (PONTE_MM, FOLGA_MM, FOLGA_MM)):
        folga, n, c = int(np.ceil(mm / grade.spacing[eixo])), inteira.shape[eixo], cx[eixo]
        cx[eixo] = slice(max(0, c.start - folga), min(n, c.stop + folga))
        if borda is None:
            borda = (cx[eixo].start == 0, cx[eixo].stop == n)[::sinal]
    cx = tuple(cx)

    def de_pe(a):
        return np.ascontiguousarray(np.asarray(a).transpose(ordem)[vira])

    def ler(k):
        return de_pe(np.asarray(masks[k][cx], dtype=bool))

    def juntar(nomes):
        tudo = np.zeros_like(m)
        for j in {nome(v) for v in nomes}:
            if j in masks:
                tudo |= ler(j)
        return tudo

    m, traqueia = ler(k), nome("trachea")
    luz = luz_na_traqueia(m, ler(traqueia), sp) if traqueia in masks else np.zeros_like(m)
    m0, m = m, m | luz
    estomago = juntar(("stomach",)) & ~m
    nunca, cede = juntar(NUNCA) & ~m, juntar(CEDEM) & ~m
    novo, nota = completar(m, de_pe(hu[cx]).astype(np.float32), sp, nunca, cede, estomago, borda)
    if nota["estomago"] == "curto":
        return {}
    antes, depois = nota["antes_ml"], nota["depois_ml"]
    if np.count_nonzero(m0 & ~novo) > SAI_NO_MAXIMO * np.count_nonzero(m0) or depois > 2 * antes + GANHA_ML:
        dizer("esofago: mantido como a rede entregou; a correcao mudaria o volume de %.1f para %.1f mL" % (antes, depois))
        return {}

    def gravar(k, muda):
        cheia = np.array(masks[k], dtype=bool)
        cheia[cx] = muda(cheia[cx])
        masks[k] = cheia

    final = novo[vira].transpose(np.argsort(ordem))
    gravar(k, lambda _m: final)
    for j in sorted({nome(v) for v in CEDEM + ("trachea",)} - {None}):
        if j in masks and (np.asarray(masks[j][cx], dtype=bool) & final).any():
            gravar(j, lambda q: q & ~final)
    dizer("esofago: %.1f -> %.1f mL; primeiro corte cheio em %.0f mm, %.0f mm refeitos no meio (falhas: %s), estomago: %s%s"
          % (antes, depois, nota["topo_mm"], nota["refeito_mm"], ", ".join("%.0f mm" % v for v in nota["falhas"]) or "nenhuma",
             nota["estomago"], "; luz de ar tirada da traqueia" if luz.sum() * np.prod(sp) >= 1000 * LUZ_ML else ""))
    fala = observacao(nota)
    return {k: fala} if fala else {}
