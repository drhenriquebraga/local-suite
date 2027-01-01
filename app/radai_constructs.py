# -*- coding: utf-8 -*-

import inspect

import numpy as np

import radai_geom
import radai_names
from radai_skin import _bool, _tem, uniao_por_nome


CHAVE_PERICARDIO = "pericardium"
CHAVE_CORACAO_AI = "heart"
CHAVE_BAG_BOWEL = "bag_bowel"

CHAVE_CORACAO_DO_MODELO = radai_names.CHAVE_DO_CORACAO_DO_MODELO


class Construcao(object):

    __slots__ = ("chave", "mascara", "descricao", "entrou", "faltou",
                 "extras")

    def __init__(self, chave, mascara, descricao, entrou=(), faltou=(),
                 extras=None):
        self.chave = chave
        self.mascara = mascara
        self.descricao = descricao
        self.entrou = list(entrou)
        self.faltou = list(faltou)
        self.extras = dict(extras or {})

    def __bool__(self):
        return _tem(self.mascara)

    __nonzero__ = __bool__

    def __repr__(self):
        return "Construcao(%r, %d voxels)" % (
            self.chave, int(np.asarray(self.mascara).sum())
            if self.mascara is not None else 0)


def _cm3(m, grade):
    return radai_geom.volume_cm3(m, grade) if _tem(m) else 0.0


def _falar(log, texto):
    if log:
        try:
            log(texto)
        except Exception:
            pass


def _motor():
    import engine
    return engine


_VIZINHOS_AMIGAVEIS = ("ribs_",)


def _vizinhos_do_coracao(masks, cru=None):
    E = _motor()
    return uniao_por_nome(masks, tuple(E.FORA_DO_PERICARDIO)
                          + _VIZINHOS_AMIGAVEIS, cru=cru)


def _exata(masks, nome, cru=None):
    return uniao_por_nome(masks, (nome,), cru=cru, exato=True)


def _coracao_do_modelo(masks, cru=None):
    for fonte in (masks, cru):
        if fonte is None:
            continue
        for nome in (CHAVE_CORACAO_DO_MODELO, "heart"):
            m = uniao_por_nome(fonte, (nome,), exato=True)
            if m is not None:
                return m, nome
    return None, None


def _aorta_descendente(masks, grade, cru=None):
    cor, _n = _coracao_do_modelo(masks, cru)
    ao = _exata(masks, "aorta", cru)
    if not _tem(cor) or not _tem(ao):
        return None
    ao = radai_geom.limitar_por_plano(ao, "sup", cor, grade=grade)
    _asc, desc = _motor()._aorta_ascendente(ao, cor, grade)
    return desc


def pericardio_corrigido(masks, grade, log=None, cru=None):
    try:
        if grade is None:
            _falar(log, u"pericardio corrigido: nao sai — sem grade")
            return None
        peri = _exata(masks, "pericardium", cru)
        if not _tem(peri):
            _falar(log, u"pericardio corrigido: nao sai — o `pericardium` so "
                        u"existe na task `trunk_cavities`, e ela nao rodou "
                        u"nesta serie")
            return None
        cor, nome_cor = _coracao_do_modelo(masks, cru)
        if not _tem(cor):
            _falar(log, u"pericardio corrigido: nao sai — o coracao do modelo "
                        u"(`%s`, ou `heart` no dicionario de antes) nao veio "
                        u"nesta serie, e a correcao existe para conte-lo; o "
                        u"pericardio da task trunk_cavities nao e corrigido"
                   % CHAVE_CORACAO_DO_MODELO)
            return None
        laa = _exata(masks, "atrial_appendage_left", cru)
        coracao = cor.copy()
        entrou = [u"pericardium (trunk_cavities)", u"heart"]
        faltou = []
        if _tem(laa):
            coracao |= laa
            entrou.append(u"atrial_appendage_left")
        else:
            faltou.append(u"atrial_appendage_left")
        uniao = peri | coracao
        vizinhos = _vizinhos_do_coracao(masks, cru)
        desc = _aorta_descendente(masks, grade, cru)
        tirar = None
        for m in (vizinhos, desc):
            if _tem(m):
                tirar = m.copy() if tirar is None else (tirar | m)
        antes = uniao.copy()
        encostado = 0.0
        if tirar is not None:
            uniao &= ~tirar
            encostado = _cm3(coracao & tirar, grade)
            uniao |= coracao
        v_peri, v_fim = _cm3(peri, grade), _cm3(uniao, grade)
        ganho = _cm3(uniao & ~peri, grade)
        perdido = _cm3(antes & ~uniao, grade)
        _falar(log, u"pericardio corrigido: %.1f cm3 (o da trunk_cavities "
                    u"tinha %.1f; +%.1f cm3 de coracao que estava fora dele; "
                    u"-%.1f cm3 de pulmao, esofago, vias aereas, aorta "
                    u"descendente e os outros vizinhos do coracao)%s"
               % (v_fim, v_peri, ganho, perdido,
                  (u"; %.1f cm3 do coracao encostavam num vizinho e ficaram "
                   u"(o coracao fica dentro do pericardio)" % encostado)
                  if encostado else u""))
        descr = (u"Pericardio: o da task trunk_cavities unido ao coracao do "
                 u"modelo (%s), menos pulmoes, esofago, vias aereas, aorta "
                 u"descendente e os vizinhos do coracao. O coracao fica "
                 u"dentro do pericardio." % ", ".join(entrou[1:]))
        return Construcao(CHAVE_PERICARDIO, uniao, descr, entrou, faltou,
                          extras={"aorta_descendente": desc,
                                  "coracao_do_modelo": nome_cor})
    except MemoryError:
        raise
    except Exception as e:
        _falar(log, u"nao consegui o pericardio corrigido (%s: %s) — ele sai "
                    u"como a task entregou" % (type(e).__name__, str(e)[:100]))
        return None


_CHAVE_ENXUTA = "heart"


def _mesclagem_do_motor(E, enxuto, grade, log):
    try:
        aceita = "chave" in inspect.signature(
            E.coracao_de_radioterapia).parameters
    except (TypeError, ValueError):
        aceita = False
    if aceita:
        return E.coracao_de_radioterapia(enxuto, grade, log=log,
                                         chave=_CHAVE_ENXUTA)
    return E.coracao_de_radioterapia(enxuto, grade, log=log)


CAMARAS_DO_CORACAO = ("heart_atrium_left", "heart_atrium_right",
                      "heart_ventricle_left", "heart_ventricle_right")


def _marco_superior_do_coracao(masks, cor, laa, grade, cru=None):
    partes = [(u"coracao do modelo", _bool(cor))]
    for nome in CAMARAS_DO_CORACAO:
        m = _exata(masks, nome, cru)
        if _tem(m):
            partes.append((nome, _bool(m)))
    if _tem(laa):
        partes.append((u"apendice atrial esquerdo", _bool(laa)))
    marco = partes[0][1].copy()
    for _n, m in partes[1:]:
        marco |= m
    try:
        topo = radai_geom.indice_do_extremo(marco, "sup", grade)
        dono = [n for n, m in partes
                if _tem(m)
                and radai_geom.indice_do_extremo(m, "sup", grade) == topo]
    except MemoryError:
        raise
    except Exception:
        dono = []
    sem_laa = u"" if _tem(laa) else (u"; sem o apendice atrial esquerdo "
                                     u"nesta serie")
    qual = (u"corte mais alto das camaras (atrios e ventriculos) e do "
            u"apendice atrial esquerdo, que nesta serie e o do %s%s"
            % (dono[0] if dono else partes[0][0], sem_laa))
    return marco, qual


APENDICE_COMPATIVEL_CM3 = (2.0, 20.0)


def _acima(a, b, grade):
    _eixo, sinal = grade.eixo_sinal("sup")
    return (int(a) - int(b)) * sinal > 0


def marco_pelo_apendice(laa, cor, grade):
    if not _tem(laa):
        return None, u"sem o apendice atrial esquerdo nesta serie"
    v = _cm3(laa, grade)
    lo, hi = APENDICE_COMPATIVEL_CM3
    if not (lo <= v <= hi):
        return None, (u"apendice atrial esquerdo com %.1f cm3, fora de %g a "
                      u"%g cm3" % (v, lo, hi))
    if _tem(cor):
        try:
            t_l = radai_geom.indice_do_extremo(laa, "sup", grade)
            t_c = radai_geom.indice_do_extremo(cor, "sup", grade)
            b_c = radai_geom.indice_do_extremo(cor, "inf", grade)
        except MemoryError:
            raise
        except Exception:
            return None, u"nao consegui medir o topo do apendice"
        if _acima(t_l, t_c, grade) or not _acima(t_l, b_c, grade):
            return None, (u"o topo do apendice atrial esquerdo cai fora da "
                          u"altura do coracao do modelo")
    return _bool(laa), (u"topo do apendice atrial esquerdo (AtrialApp_L, "
                        u"%.1f cm3)" % v)


def _derrame_pericardico(masks, cru=None):
    d = _exata(masks, "pericardial_effusion", cru)
    return _bool(d) if _tem(d) else None


CARTILAGEM_COSTAL = ("costal_cartilages",)


def sem_cartilagem_costal(m, masks, cru=None):
    cart = uniao_por_nome(masks, CARTILAGEM_COSTAL, cru=cru, exato=True)
    return (_bool(m) & ~_bool(cart)) if _tem(cart) else _bool(m).copy()


CAMPO_DO_PERICARDIO_MM = 4.5
FRACAO_DO_PERICARDIO = 0.25
CAMPO_DA_VEIA_PULMONAR_MM = 3.0
FRACAO_JUNTO_DA_VEIA = 0.35
TOPO_CHEIO_MM = 7.5
ALTURA_ARREDONDADA_MM = 60.0
TRANSICAO_ARREDONDADA_MM = 12.0
RECUO_MAXIMO_DO_TOPO_MM = 7.5
PERICARDIO_QUE_FIXA_O_TOPO = 0.82
AREA_MINIMA_NO_ARREDONDADO = 0.5
AREA_MINIMA_NA_CUPULA = 0.25
CUPULA_MM = 10.0
SECAO_DA_CROSSA = (405.0, 30.0)
LASCA_ARTERIAL_MM = 4.5
LASCA_ANTERIOR_MM = 9.0
ALCANCE_NA_VEIA_ESQUERDA_MM = 5.0
PONTA_DO_TOPO_MM = 6.0
VAO_DO_TOPO_MM = 5.0
SIGMA_DO_TOPO_MM = 2.0
FAIXA_DO_TOPO_MM = 45.0
RAMPA_DO_TOPO_MM = 12.0
PONTA_DA_MAMA_MM = 6.0
ATE_A_PELE_NA_MAMA_MM = 15.0
VAO_DA_MAMA_MM = 8.0
SIGMA_DA_MAMA_MM = 3.5


def _secao_dominante(corte, spacing):
    """Área em mm² e largura em mm da maior peça do corte."""
    from scipy import ndimage
    rot, n = ndimage.label(corte, np.ones((3, 3), int))
    if not n:
        return 0.0, 0.0
    conta = np.bincount(rot.ravel())
    conta[0] = 0
    k = int(conta.argmax())
    colunas = np.flatnonzero((rot == k).any(axis=0))
    return (float(conta[k]) * spacing[1] * spacing[2],
            float(colunas[-1] - colunas[0]) * spacing[2])


def _fim_da_crossa_mm(modelo, aorta, topo, spacing):
    """Do topo do coração até a crossa do tronco pulmonar terminar, em mm.

    A crossa aparece no coração do modelo como a peça mais larga do corte. Ela
    termina onde a área e a largura caem juntas. None sem crossa reconhecível.
    """
    dz = spacing[0]
    vasos = modelo if aorta is None else (modelo & ~aorta)
    alto = topo + int(round(3.0 / dz))
    if alto >= vasos.shape[0]:
        return None
    fundo = max(0, topo - int(np.ceil(21.0 / dz)))
    perfil = [_secao_dominante(vasos[z], spacing)
              for z in range(alto, fundo - 1, -1)]
    acima = alto - topo
    if any(a < SECAO_DA_CROSSA[0] or l < SECAO_DA_CROSSA[1]
           for a, l in perfil[:acima + 1]):
        return None
    adiante = max(1, int(round(3.0 / dz)))
    for k in range(1, int(18.0 / dz) + 1):
        proximas = perfil[acima + k:acima + k + adiante]
        if len(proximas) < adiante:
            return None
        area = max(a for a, _l in perfil[:acima + k])
        largura = max(l for _a, l in perfil[:acima + k])
        if (max(a for a, _l in proximas) < 0.70 * area
                and max(l for _a, l in proximas) < 0.85 * largura):
            return k * dz
    return None


def arredondar_coracao(m, pericardio, modelo, grade, aorta=None, veias=None,
                       log=None):
    """Contorno superior do Heart_ai em uma passada, sem modelo treinado.

    Os 6 cm superiores ficam limitados ao campo suavizado do pericárdio bruto,
    que solta as projeções vasculares e deixa a borda curva. Onde a veia
    pulmonar encosta, o limite aperta e a borda para no pericárdio. O topo só
    desce onde a crossa do tronco pulmonar explica o excesso. Nunca acrescenta
    voxel.
    """
    from scipy import ndimage
    from radai_skin import _de_canonico, _espacamento_canonico, _para_canonico
    m = _bool(m)
    if not (_tem(pericardio) and _tem(modelo) and m.any()):
        _falar(log, u"Heart_ai: sem o pericardio da trunk_cavities ou o "
                    u"coracao do modelo, o contorno superior nao foi "
                    u"arredondado")
        return m, {}
    sp = _espacamento_canonico(grade)
    h = _para_canonico(m, grade)
    caixa = ndimage.find_objects(h.astype(np.uint8))[0]
    folga = [int(np.ceil(3 * CAMPO_DO_PERICARDIO_MM / v)) + 1 for v in sp]
    caixa = tuple(slice(max(0, s.start - f), min(n, s.stop + f))
                  for s, f, n in zip(caixa, folga, h.shape))
    h = h[caixa]
    peri = _para_canonico(_bool(pericardio), grade)[caixa]
    mod = _para_canonico(_bool(modelo), grade)[caixa]
    ao = _para_canonico(_bool(aorta), grade)[caixa] if _tem(aorta) else None
    area = h.sum(axis=(1, 2))
    topo = int(np.flatnonzero(area)[-1])

    fim = _fim_da_crossa_mm(mod, ao, topo, sp)
    recuo = min(RECUO_MAXIMO_DO_TOPO_MM, (fim or 0.0) / 2.0)
    sai = 0
    while (topo - sai > 0 and area[topo - sai]
           and (sai + 1) * sp[0] <= recuo + 1e-6
           and (peri[topo - sai] & h[topo - sai]).sum()
           < PERICARDIO_QUE_FIXA_O_TOPO * area[topo - sai]):
        sai += 1

    campo = ndimage.gaussian_filter(
        peri.astype(np.float32), [CAMPO_DO_PERICARDIO_MM / v for v in sp],
        mode="nearest", truncate=3.0)
    altura = (np.arange(len(h)) - topo) * sp[0] + ALTURA_ARREDONDADA_MM
    rampa = np.clip(altura / TRANSICAO_ARREDONDADA_MM, 0.0, 1.0)[:, None, None]
    novo = h & (campo >= FRACAO_DO_PERICARDIO * rampa)
    if _tem(veias):
        junto = ndimage.gaussian_filter(
            _para_canonico(_bool(veias), grade)[caixa].astype(np.float32),
            [CAMPO_DA_VEIA_PULMONAR_MM / v for v in sp], mode="nearest",
            truncate=3.0)
        # GUARDA: dentro do pericárdio a veia não tira nada do coração.
        novo &= peri | (campo >= (FRACAO_DO_PERICARDIO
                                  + FRACAO_JUNTO_DA_VEIA * junto) * rampa)
    if sai:
        novo[topo - sai + 1:] = False
    ficam = np.flatnonzero(area[:topo - sai + 1])
    resta = novo.sum(axis=(1, 2))
    # GUARDA: pericárdio truncado ou em desacordo não pode comer o coração.
    minima = np.where((topo - ficam) * sp[0] < CUPULA_MM,
                      AREA_MINIMA_NA_CUPULA, AREA_MINIMA_NO_ARREDONDADO)
    if not len(ficam) or (resta[ficam] < minima * area[ficam]).any():
        _falar(log, u"Heart_ai: o pericardio e o coracao discordam nesta "
                    u"serie; o contorno superior ficou como estava")
        return m, {"arredondamento": "recusado"}
    saida = _para_canonico(np.zeros_like(m), grade).copy()
    saida[caixa] = novo
    saida = _de_canonico(saida, grade)
    vx = float(np.prod(sp)) / 1000.0
    info = {"arredondado_cm3": round(float(area.sum() - novo.sum()) * vx, 2),
            "topo_retirado_mm": round(sai * sp[0], 2),
            "fim_da_crossa_mm": None if fim is None else round(fim, 2)}
    _falar(log, u"Heart_ai: contorno superior arredondado pelo pericardio "
                u"(-%.2f cm3); topo %.1f mm mais baixo"
           % (info["arredondado_cm3"], info["topo_retirado_mm"]))
    return saida, info


def lascas_das_arterias(arterias, coracao, grade):
    """Películas arteriais coladas ao coração, corte a corte.

    São a margem dos vasos que sobra em volta do Heart_ai, e não um vaso. O que
    resiste a uma abertura de 4,5 mm é vaso e fica de fora; na face anterior,
    onde só há aorta ascendente e tronco pulmonar, o limite é 9 mm.
    """
    from scipy import ndimage
    from radai_skin import _de_canonico, _espacamento_canonico, _para_canonico
    a, h = _bool(arterias), _bool(coracao)
    saida = np.zeros_like(h)
    if not (a.any() and h.any()):
        return saida
    sp = _espacamento_canonico(grade)
    ac, hc = _para_canonico(a, grade), _para_canonico(h, grade)
    folga = (0,) + tuple(int(np.ceil(3 * LASCA_ANTERIOR_MM / v))
                         for v in sp[1:])
    caixa = tuple(slice(max(0, s.start - f), s.stop + f) for s, f in
                  zip(ndimage.find_objects(hc.astype(np.uint8))[0], folga))
    oito = np.ones((3, 3), bool)

    def disco(diametro):
        ny, nx = (max(1, int(round(diametro / 2.0 / v))) for v in sp[1:])
        yy, xx = np.ogrid[-ny:ny + 1, -nx:nx + 1]
        return (yy / float(ny)) ** 2 + (xx / float(nx)) ** 2 <= 1.2

    def restos(corte, junto, elemento):
        vaso = ndimage.binary_dilation(
            ndimage.binary_erosion(corte, elemento, border_value=1), elemento)
        vaso = ndimage.binary_dilation(vaso, oito)
        rot, n = ndimage.label(corte & ~vaso, oito)
        toca = np.unique(rot[junto]) if n else np.zeros(1, int)
        return rot, toca[toca > 0]

    fina, anterior = disco(LASCA_ARTERIAL_MM), disco(LASCA_ANTERIOR_MM)
    ac, hc = ac[caixa], hc[caixa]
    fora = np.zeros_like(hc)
    for z in np.flatnonzero(ac.any(axis=(1, 2)) & hc.any(axis=(1, 2))):
        corte = ac[z] & ~hc[z]
        junto = corte & ndimage.binary_dilation(hc[z], oito)
        if not junto.any():
            continue
        rot, toca = restos(corte, junto, fina)
        fora[z] = np.isin(rot, toca) & (rot > 0)
        meio = np.flatnonzero(hc[z].any(axis=1)).mean()
        rot, toca = restos(corte, junto, anterior)
        for k in toca:
            peca = rot == k
            if np.flatnonzero(peca.any(axis=1)).max() < meio:
                fora[z] |= peca
    inteiro = _para_canonico(saida, grade).copy()
    inteiro[caixa] = fora
    return _de_canonico(inteiro, grade)


def pericardio_do_topo(m, pericardio, aorta, grade):
    """O pericárdio dos cortes de cima que o Heart_ai ainda não cobre."""
    from scipy import ndimage
    from radai_skin import _de_canonico, _espacamento_canonico, _para_canonico
    h = _para_canonico(_bool(m), grade)
    falta = np.zeros_like(h)
    topo = int(np.flatnonzero(h.any(axis=(1, 2)))[-1])
    peri = _para_canonico(_bool(pericardio), grade)
    ao = _para_canonico(_bool(aorta), grade) if _tem(aorta) else None
    cortes = int(TOPO_CHEIO_MM / _espacamento_canonico(grade)[0] + 1e-6)
    oito = np.ones((3, 3), bool)
    for z in range(max(0, topo - cortes), topo + 1):
        novo = peri[z] & ~h[z]
        if ao is not None:
            novo &= ~ao[z]
        # GUARDA: só entra a peça encostada no coração do próprio corte.
        rot, n = ndimage.label(novo, oito)
        toca = np.unique(rot[ndimage.binary_dilation(h[z], oito)]) if n else ()
        falta[z] = np.isin(rot, [k for k in toca if k])
    return _de_canonico(falta, grade)


def completar_coracao(m, arterias, proibido, grade, pericardio=None,
                      aorta=None, log=None):
    """Inclui no Heart_ai as películas arteriais e o pericárdio do topo."""
    livre = True if proibido is None else ~_bool(proibido)
    m = _bool(m)
    com_filme = m | (lascas_das_arterias(arterias, m, grade) & livre)
    novo = com_filme
    if _tem(pericardio) and com_filme.any():
        novo = com_filme | (pericardio_do_topo(com_filme, pericardio, aorta,
                                               grade) & livre)
    info = {"borda_arterial_cm3": round(_cm3(com_filme & ~m, grade), 2),
            "topo_cheio_cm3": round(_cm3(novo & ~com_filme, grade), 2)}
    if any(info.values()):
        _falar(log, u"Heart_ai: incluidas as bordas arteriais coladas a ele "
                    u"(+%.2f cm3) e o pericardio do topo (+%.2f cm3)"
               % (info["borda_arterial_cm3"], info["topo_cheio_cm3"]))
    return novo, info


def alisar_a_mama(m, corpo, proibido, grade, log=None):
    """A mama de um lado sem cauda fina, sem ilha solta e sem entalhe na frente.

    Com prótese, a rede às vezes larga a pele no meio da mama e estica uma cauda para a axila. O que está entre a mama e a pele, à
    frente dela, é mama; o que não cabe uma esfera de 12 mm e se afasta do corpo dela não é.
    """
    from scipy import ndimage
    from radai_skin import _de_canonico, _espacamento_canonico, _para_canonico
    m = _bool(m)
    if not m.any():
        return m, {}
    sp = _espacamento_canonico(grade)
    inteira = _para_canonico(m, grade)
    caixa = tuple(slice(max(0, int(q[0]) - f), int(q[-1]) + f + 1) for q, f in
                  ((np.flatnonzero(inteira.any(axis=tuple(k for k in range(3) if k != e))), int(np.ceil(20.0 / sp[e]))) for e in range(3)))
    h = inteira[caixa]
    livre = np.ones_like(h) if proibido is None else ~_para_canonico(_bool(proibido), grade)[caixa]
    longe = lambda a: ndimage.distance_transform_edt(a, sampling=sp).astype(np.float32)
    tudo = np.ones((3, 3, 3), bool)

    def maior(a):
        rot, n = ndimage.label(a, tudo)
        return a if n < 2 else rot == 1 + int(np.argmax(np.bincount(rot.ravel())[1:]))

    peca = maior(h)
    nucleo = longe(peca) > PONTA_DA_MAMA_MM
    if nucleo.any():
        aberta = longe(~maior(nucleo)) <= PONTA_DA_MAMA_MM
        curta = maior(peca & (longe(~aberta) <= PONTA_DA_MAMA_MM))
        # GUARDA: na mama fina a esfera não cabe em quase nada, e a mama não pode sumir.
        if curta.sum() >= 0.85 * peca.sum():
            peca = curta
    nova = peca & livre
    if corpo is not None:
        # GUARDA: a pele se conta da frente da imagem e no corpo inteiro. Na caixa da mama, ou já sem o que é proibido, uma parede de dentro
        # passaria por pele e a mama avançaria até ela.
        inteiro = _para_canonico(_bool(corpo), grade)[caixa[0], :caixa[1].stop, caixa[2]]
        dentro = inteiro[:, caixa[1]] & livre
        limite = int(round(ATE_A_PELE_NA_MAMA_MM / sp[1]))
        ate_a_pele = np.zeros(inteiro.shape, np.int16)
        ate_a_pele[:, 0] = np.where(inteiro[:, 0], limite + 1, 0)
        for y in range(1, inteiro.shape[1]):
            ate_a_pele[:, y] = np.where(inteiro[:, y], ate_a_pele[:, y - 1] + 1, 0)
        ate_a_pele = ate_a_pele[:, caixa[1]]
        for y in range(h.shape[1] - 2, -1, -1):
            nova[:, y] |= nova[:, y + 1] & dentro[:, y] & (ate_a_pele[:, y] <= limite)
        livre = dentro
    nova |= (longe(longe(~nova) <= VAO_DA_MAMA_MM) > VAO_DA_MAMA_MM) & livre

    passo = [SIGMA_DA_MAMA_MM / v for v in sp]
    borrar = lambda a: ndimage.gaussian_filter(a.astype(np.float32), passo, mode="nearest")
    nova = maior((borrar(nova) >= 0.5 * np.maximum(borrar(livre), 1e-3)) & livre)
    saida = np.zeros_like(inteira)
    saida[caixa] = nova
    entrou, saiu = _cm3(_de_canonico(saida & ~inteira, grade), grade), _cm3(_de_canonico(inteira & ~saida, grade), grade)
    total = _cm3(m, grade)
    if saiu > 0.25 * total or entrou > 0.25 * total:
        _falar(log, u"mama: o acabamento nao foi usado; a mudanca passaria do que e acabamento (+%.1f cm3, -%.1f cm3 de %.1f)" % (entrou, saiu, total))
        return m, {"alisada": "recusada"}
    return _de_canonico(saida, grade), {"entrou_cm3": round(entrou, 1), "saiu_cm3": round(saiu, 1)}


def alisar_o_topo(m, veias, proibido, grade, log=None):
    """Os cortes de cima do Heart_ai sem bico, com o começo da veia posterior esquerda.

    A veia pulmonar esquerda corre deitada na borda de trás do coração, e o limite do pericárdio passava pelo meio dela. O que está a até
    5 mm da borda entra. Depois saem as pontas e os vãos mais finos que um disco, corte a corte, e a passagem entre os cortes é alisada.
    Abaixo da faixa nada muda, e o primeiro corte continua onde estava.
    """
    from scipy import ndimage
    from radai_skin import _de_canonico, _espacamento_canonico, _para_canonico
    m = _bool(m)
    if not m.any():
        return m, {}
    sp = _espacamento_canonico(grade)
    plano = sp[1:]
    inteiro = _para_canonico(m, grade)
    topo = int(np.flatnonzero(inteiro.any(axis=(1, 2)))[-1])
    if topo == len(inteiro) - 1:

        return m, {}
    baixo = max(0, topo - int(round((FAIXA_DO_TOPO_MM + RAMPA_DO_TOPO_MM) / sp[0])))
    alto = inteiro[baixo:topo + 1]
    folga = [int(np.ceil(15.0 / v)) for v in plano]
    caixa = (slice(baixo, topo + 1),) + tuple(
        slice(max(0, int(q[0]) - f), int(q[-1]) + f + 1) for q, f in
        ((np.flatnonzero(alto.any(axis=e)), f) for e, f in (((0, 2), folga[0]), ((0, 1), folga[1]))))
    h = inteiro[caixa]
    livre = np.ones_like(h) if proibido is None else ~_para_canonico(_bool(proibido), grade)[caixa]
    esquerda = np.zeros_like(h)
    if _tem(veias):
        esquerda = _para_canonico(_bool(veias), grade)[caixa].copy()


        em_cima = h[-max(1, int(round(20.0 / sp[0]))):].sum(axis=(0, 1))
        esquerda[:, :, :int(round(np.average(np.arange(len(em_cima)), weights=em_cima)))] = False
    oito = np.ones((3, 3), bool)
    longe = lambda a: ndimage.distance_transform_edt(a, sampling=plano)

    def sem_ponta(corte):
        nucleo = longe(corte) > PONTA_DO_TOPO_MM
        redondo = (longe(~nucleo) <= PONTA_DO_TOPO_MM) & corte if nucleo.any() else np.zeros_like(corte)
        # GUARDA: na cúpula pequena o disco não cabe, e o corte não pode sumir.
        return redondo if redondo.sum() >= 0.6 * corte.sum() else corte

    novo = np.zeros_like(h)
    for z in np.flatnonzero(h.any(axis=(1, 2))):
        # GUARDA: a ponta sai antes de o vão fechar; na ordem contrária o vão ao lado dela a engrossa, e ela fica.
        corte = sem_ponta(h[z])
        veia = esquerda[z] & ~corte & livre[z]
        if veia.any():
            veia &= longe(~corte) <= ALCANCE_NA_VEIA_ESQUERDA_MM
            rot, _n = ndimage.label(veia | corte, oito)
            corte = np.isin(rot, np.unique(rot[corte])) & (rot > 0)
        novo[z] = sem_ponta((corte | (longe(longe(~corte) <= VAO_DO_TOPO_MM) > VAO_DO_TOPO_MM)) & livre[z])
    novo = (ndimage.gaussian_filter(novo.astype(np.float32), [SIGMA_DO_TOPO_MM / v for v in sp], mode="nearest") >= 0.5) & livre
    vazios = h.any(axis=(1, 2)) & ~novo.any(axis=(1, 2))
    novo[vazios] = h[vazios]
    peso = np.clip((np.arange(len(h)) - (len(h) - 1 - (FAIXA_DO_TOPO_MM + RAMPA_DO_TOPO_MM) / sp[0])) * sp[0] / RAMPA_DO_TOPO_MM, 0.0, 1.0)
    fim = int((peso < 1).sum())
    if fim:

        ate = min(len(h), fim + 2)
        borda = lambda a: (ndimage.distance_transform_edt(a, sampling=sp) - ndimage.distance_transform_edt(~a, sampling=sp))[:fim]
        p = peso[:fim, None, None]
        novo[:fim] = ((p * borda(novo[:ate]) + (1 - p) * borda(h[:ate])) > 0) & (livre[:fim] | h[:fim])
    if (h & ~novo).sum() > 0.05 * h.sum() or (novo & ~h).sum() > 0.10 * h.sum():
        _falar(log, u"Heart_ai: o topo nao foi alisado; a mudanca passaria do que e acabamento")
        return m, {"topo_alisado": "recusado"}
    saida = inteiro.copy()
    saida[caixa] = novo
    entrou, saiu = _cm3(_de_canonico(saida & ~inteiro, grade), grade), _cm3(_de_canonico(inteiro & ~saida, grade), grade)
    if entrou or saiu:
        _falar(log, u"Heart_ai: topo alisado, com o comeco da veia pulmonar "
                    u"esquerda (+%.2f cm3, -%.2f cm3)" % (entrou, saiu))
    return _de_canonico(saida, grade), {"topo_entrou_cm3": round(entrou, 2), "topo_saiu_cm3": round(saiu, 2)}


def coracao_antes_da_suavizacao(m, masks, grade, cru=None, pericardio=None,
                                log=None):
    novo = sem_cartilagem_costal(m, masks, cru)
    cava = _exata(masks, "inferior_vena_cava", cru)
    peri = (getattr(pericardio, "mascara", pericardio)
            if pericardio is not None else _exata(masks, "pericardium", cru))
    if _tem(cava) and _tem(peri):
        cava, peri = _bool(cava), _bool(peri)
        if cava.shape == novo.shape and peri.shape == novo.shape:
            eixo, _sinal = grade.eixo_sinal("inf")
            outros = tuple(i for i in range(novo.ndim) if i != eixo)
            forma = [1] * novo.ndim
            forma[eixo] = novo.shape[eixo]
            fatias = cava.any(axis=outros).reshape(forma)
            antes = novo
            novo = novo & (~fatias | peri)
            tirados = int((antes & ~novo).sum())
            if tirados:
                _falar(log, u"Heart_ai: antes da suavizacao, limitado ao "
                            u"pericardio apenas nos cortes com veia cava "
                            u"inferior (-%.2f cm3)" % _cm3(antes & ~novo, grade))
    return novo


def coracao_ai(masks, grade, log=None, cru=None, pericardio=None):
    try:
        if grade is None:
            _falar(log, u"coracao de radioterapia (Heart_ai): nao sai — sem "
                        u"grade")
            return None
        E = _motor()
        cor, nome_cor = _coracao_do_modelo(masks, cru)
        if not _tem(cor):
            _falar(log, u"coracao de radioterapia (Heart_ai): nao sai — o "
                        u"coracao do modelo (`%s`, ou `heart` no dicionario "
                        u"de antes) nao veio nesta serie"
                   % CHAVE_CORACAO_DO_MODELO)
            return None

        enxuto = {_CHAVE_ENXUTA: cor}
        ao = _exata(masks, "aorta", cru)
        if _tem(ao):
            enxuto["aorta"] = ao
        for nome, _inteiro in E.VASOS_DO_CORACAO:
            v = _exata(masks, nome, cru)
            if _tem(v):
                enxuto[nome] = v
        viz = _vizinhos_do_coracao(masks, cru)
        if _tem(viz):
            enxuto[E.FORA_DO_PERICARDIO[0]] = viz
        rt, desc = _mesclagem_do_motor(E, enxuto, grade, log)
        if rt is None or not _tem(rt):
            _falar(log, u"coracao de radioterapia (Heart_ai): a mesclagem do "
                        u"motor nao devolveu nada — nao sai")
            return None
        entrou = [u"heart"]
        if _tem(ao):
            entrou.append(u"aorta ascendente")
        entrou += [n for n, _i in E.VASOS_DO_CORACAO if n in enxuto]
        faltou = []
        mesclagem = np.array(rt, dtype=bool)
        v_motor = _cm3(mesclagem, grade)

        peri = None
        if pericardio is None:
            c = pericardio_corrigido(masks, grade, log=log, cru=cru)
            peri = c.mascara if c else None
            if _tem(peri):
                sem_peri = u""
            elif _tem(_exata(masks, "pericardium", cru)):
                sem_peri = (u"o pericardio corrigido nao saiu nesta serie "
                            u"(ver a linha anterior do log)")
            else:
                sem_peri = u"a task trunk_cavities nao rodou nesta serie"
        elif pericardio is False:
            sem_peri = u"quem montou o conjunto pediu sem pericardio"
        else:
            peri = getattr(pericardio, "mascara", pericardio)
            sem_peri = (u"" if _tem(peri) else
                        u"o pericardio entregue a esta construcao veio vazio")

        laa = _exata(masks, "atrial_appendage_left", cru)
        atrio = _exata(masks, "heart_atrium_left", cru)
        marco, qual = None, u"sem máscara do átrio esquerdo"
        if _tem(atrio) and atrio.shape == mesclagem.shape and (atrio & cor).any():
            marco, qual = atrio, u"ápice do átrio esquerdo"
        else:
            marco, qual = marco_pelo_apendice(laa, cor, grade)
        plano_atrial = (radai_geom.indice_do_extremo(marco, "sup", grade)
                        if marco is not None else None)
        derrame = _derrame_pericardico(masks, cru)
        if not _tem(peri):
            if derrame is not None:
                mesclagem = mesclagem | derrame
                entrou.append(u"derrame pericardico")
            faltou.append(u"pericardio (%s)" % sem_peri)
            _falar(log, u"coracao de radioterapia: Heart_ai %.0f cm3 = a "
                        u"mesclagem do motor, como ate hoje (SEM pericardio: "
                        u"%s; sem o apendice atrial esquerdo na união). "
                        u"Entraram: %s"
                   % (v_motor, sem_peri, ", ".join(entrou)))
            descr = (u"Heart_ai: coracao de radioterapia como ate a v8.1, "
                     u"montado a partir dos rotulos do TotalSegmentator (%s), "
                     u"fechamento de %.0f mm, recortado nos vizinhos e na "
                     u"aorta descendente. SEM pericardio: %s, e o volume sai "
                     u"menor que o da definicao (Feng: com o pericardio "
                     u"completo)."
                     % (", ".join(entrou),
                        float(E.FECHAMENTO_PERICARDIO_MM), sem_peri))
            if derrame is not None:
                descr += (u" Inclui o derrame pericardico (PericardEff, %.1f "
                          u"cm3)." % _cm3(derrame, grade))
            mesclagem = coracao_antes_da_suavizacao(
                mesclagem, masks, grade, cru=cru,
                pericardio=False if pericardio is False else peri, log=log)
            if plano_atrial is not None:
                mesclagem = radai_geom.limitar_por_plano(
                    mesclagem, "sup", plano_atrial, grade=grade)
                descr += u" Recorte superior: %s." % qual
                _falar(log, u"Heart_ai: recorte superior sem pericárdio no %s" % qual)
            else:
                _falar(log, u"Heart_ai: sem recorte atrial nesta série (%s)" % qual)
            return Construcao(CHAVE_CORACAO_AI, mesclagem, descr, entrou,
                              faltou,
                              extras={"aorta_descendente": desc,
                                      "com_pericardio": False,
                                      "plano_superior_heart": plano_atrial,
                                      "coracao_do_modelo": nome_cor})

        heart_ai = mesclagem.copy()
        if _tem(laa):
            heart_ai |= laa
            entrou.append(u"atrial_appendage_left")
        else:
            faltou.append(u"atrial_appendage_left")
        heart_ai |= _bool(peri)
        entrou.append(u"pericardio corrigido (trunk_cavities)")
        if derrame is not None:
            heart_ai |= derrame
            entrou.append(u"derrame pericardico")

        if marco is None:
            _pq_apendice = qual
            marco, qual = _marco_superior_do_coracao(masks, cor, laa, grade,
                                                     cru)
            qual = u"%s (limite de antes: %s)" % (qual, _pq_apendice)
        plano = radai_geom.indice_do_extremo(marco, "sup", grade)
        antes_do_corte = heart_ai
        heart_ai = radai_geom.limitar_por_plano(heart_ai, "sup", plano,
                                                grade=grade)
        v_cortado = _cm3(antes_do_corte & ~heart_ai, grade)

        from scipy import ndimage as _ndi
        _rot, n_ped = _ndi.label(heart_ai)
        um = radai_geom.maior_componente(heart_ai)
        v_caiu = _cm3(heart_ai & ~um, grade)
        heart_ai = um
        if not heart_ai.any():
            _falar(log, u"coracao de radioterapia (Heart_ai): nada sobrou "
                        u"depois do plano — nao sai")
            return None

        heart_ai = coracao_antes_da_suavizacao(
            heart_ai, masks, grade, cru=cru, pericardio=peri, log=log)
        v_fim = _cm3(heart_ai, grade)
        _falar(log, u"coracao de radioterapia: Heart_ai %.0f cm3 (mesclagem "
                    u"do motor %.0f cm3; com o pericardio corrigido; cortado "
                    u"acima do %s: -%.1f cm3; um volume: %d pedaco(s) a "
                    u"menos, -%.1f cm3). Entraram: %s%s"
               % (v_fim, v_motor, qual, v_cortado, max(0, n_ped - 1), v_caiu,
                  ", ".join(entrou),
                  (u". Faltaram: " + ", ".join(faltou)) if faltou else u""))
        descr = (u"Heart_ai: coracao de radioterapia montado a partir dos "
                 u"rotulos do TotalSegmentator (%s), fechamento de %.0f mm, "
                 u"recortado nos vizinhos e na aorta descendente, cortado "
                 u"acima do %s, buracos de cada corte preenchidos, um "
                 u"volume. Inclui o pericardio. A veia cava inferior sai so "
                 u"onde esta separada do coracao (fora do pericardio e do "
                 u"coracao do modelo); o esofago e a cartilagem costal ficam "
                 u"fora. Antes da suavizacao, limitado ao pericardio apenas "
                 u"nos cortes com veia cava inferior."
                 % (", ".join(entrou), float(E.FECHAMENTO_PERICARDIO_MM), qual))
        if derrame is not None:
            v_der = _cm3(heart_ai & derrame, grade)
            if v_der > 0:
                descr += (u" Inclui o derrame pericardico (PericardEff, %.1f "
                          u"cm3)." % v_der)
        return Construcao(CHAVE_CORACAO_AI, heart_ai, descr, entrou, faltou,
                          extras={"aorta_descendente": desc,
                                  "com_pericardio": True,
                                  "plano_superior_heart": plano,
                                  "coracao_do_modelo": nome_cor})
    except MemoryError:
        raise
    except Exception as e:
        _falar(log, u"nao consegui o Heart_ai (%s: %s) — o coracao sai como "
                    u"o modelo entregou" % (type(e).__name__, str(e)[:100]))
        return None


ORGAOS_FORA_DA_BAG = ("liver", "gallbladder", "urinary_bladder", "spleen",
                      "kidney_", "adrenal_gland_")
SUAVIZACAO_BAG_MM = 5.0

ORGAOS_DO_TORAX_FORA_DA_BAG = ("esophagus", "heart", "pericardium", "lung_")


_VIA_AEREA = ("trachea",)


def vasos_do_motor():
    return tuple(n for n in _motor().MARGEM_OAR_MM if n not in _VIA_AEREA)


def compostos_de_vaso():
    vasos = set(vasos_do_motor())
    return tuple(sorted(c for c, p in _motor().COMPOSTOS.items()
                        if p and all(x in vasos for x in p)))


def _vasos_para_tirar():
    return vasos_do_motor() + compostos_de_vaso()


def bag_bowel(masks, grade, log=None, cru=None, suavizar_mm=None):
    try:
        if grade is None:
            _falar(log, u"Bag_Bowel: nao sai — sem grade")
            return None
        mm = SUAVIZACAO_BAG_MM if suavizar_mm is None else float(suavizar_mm)
        cav = _exata(masks, "abdominal_cavity", cru)
        if not _tem(cav):
            _falar(log, u"Bag_Bowel: nao sai — a cavidade abdominal "
                        u"(`abdominal_cavity`) so existe na task "
                        u"`trunk_cavities`, e ela nao rodou nesta serie")
            return None
        tirar = uniao_por_nome(masks, ORGAOS_FORA_DA_BAG
                               + ORGAOS_DO_TORAX_FORA_DA_BAG, cru=cru)
        vasos = uniao_por_nome(masks, _vasos_para_tirar(), cru=cru)
        if _tem(vasos):
            tirar = vasos.copy() if tirar is None else (tirar | vasos)
        faltou = [rot for rot, pref in ((u"figado", ("liver",)),
                                        (u"vesicula", ("gallbladder",)),
                                        (u"bexiga", ("urinary_bladder",)),
                                        (u"baco", ("spleen",)),
                                        (u"rins", ("kidney_",)),
                                        (u"adrenais", ("adrenal_gland_",)))
                  if not _tem(uniao_por_nome(masks, pref, cru=cru))]
        bag = cav.copy()
        if tirar is not None:
            bag &= ~tirar
        if not bag.any():
            _falar(log, u"Bag_Bowel: nao sai — os orgaos tirados cobriam a "
                        u"cavidade inteira")
            return None
        v_sub = _cm3(bag, grade)
        bag = radai_geom.suavizar(bag, mm, grade)
        if tirar is not None:
            bag &= ~tirar
        bag &= cav
        um, n_ped = radai_geom.maior_componente_e_contagem(bag)
        v_caiu = _cm3(bag & ~um, grade)
        bag = um
        if not bag.any():
            _falar(log, u"Bag_Bowel: nada sobrou depois da suavizacao — nao "
                        u"sai")
            return None
        _falar(log, u"Bag_Bowel: %.0f cm3 (cavidade abdominal %.0f cm3; "
                    u"depois de tirar figado, vesicula, bexiga, baco, vasos, "
                    u"rins, adrenais e o que e do torax (esofago, coracao, "
                    u"pericardio, pulmao) %.0f cm3; suavizada %.1f mm e "
                    u"recortada de "
                    u"novo; um volume: %d pedaco(s) a menos, -%.1f cm3)%s"
               % (_cm3(bag, grade), _cm3(cav, grade), v_sub, mm,
                  max(0, n_ped - 1), v_caiu,
                  (u". Nao vieram nesta serie: " + ", ".join(faltou))
                  if faltou else u""))
        descr = (u"Bag_Bowel: cavidade abdominal da task trunk_cavities "
                 u"menos figado, vesicula, bexiga, baco, vasos, rins, "
                 u"adrenais, esofago, coracao, pericardio e pulmao; mantem "
                 u"alcas, pancreas e estomago; suavizada %.0f mm; um volume. "
                 u"Sobrepoe os orgaos abdominais." % mm)
        return Construcao(CHAVE_BAG_BOWEL, bag, descr,
                          entrou=[u"abdominal_cavity (trunk_cavities)"],
                          faltou=faltou)
    except MemoryError:
        raise
    except Exception as e:
        _falar(log, u"nao consegui a Bag_Bowel (%s: %s)"
               % (type(e).__name__, str(e)[:100]))
        return None


# GUARDA: a receita da `bag_bowel` fica intocada (é a comparação da
# Bag_Bowel_OAR); o que ela contém e não desconta vai na descrição por aqui,
# e o que entra inteiro depois dela (INTEIROS_NA_BAG) também.
NAO_DESCONTADOS_DA_BAG = (("prostate", u"prostata"),)
INTEIROS_NA_BAG = (("pancreas", u"pancreas"),)


def bag_bowel_declarada(masks, grade, log=None, cru=None, suavizar_mm=None):
    c = bag_bowel(masks, grade, log=log, cru=cru, suavizar_mm=suavizar_mm)
    if not c:
        return c
    try:
        bag = _bool(c.mascara)
        for chave, rotulo in INTEIROS_NA_BAG:
            m = _exata(masks, chave, cru)
            if not _tem(m) or _bool(m).shape != bag.shape:
                continue
            ganho = _bool(m) & ~bag
            bag = bag | _bool(m)
            c.mascara = bag
            c.descricao = (u"%s O %s entra inteiro (+%.1f cm3 fora da "
                           u"cavidade ou da suavizacao)."
                           % (c.descricao, rotulo, _cm3(ganho, grade)))
            _falar(log, u"Bag_Bowel: o %s entra inteiro (+%.1f cm3)"
                   % (rotulo, _cm3(ganho, grade)))
    except MemoryError:
        raise
    except Exception as e:
        _falar(log, u"Bag_Bowel: nao consegui juntar o que entra inteiro (%s)"
               % str(e)[:100])
    try:
        bag = _bool(c.mascara)
        for chave, rotulo in NAO_DESCONTADOS_DA_BAG:
            m = _exata(masks, chave, cru)
            if not _tem(m):
                continue
            v = _cm3(bag & _bool(m), grade)
            if v > 0:
                c.descricao = (u"%s Contem %.1f cm3 da %s, que nao e "
                               u"descontada." % (c.descricao, v, rotulo))
                _falar(log, u"Bag_Bowel: contem %.1f cm3 da %s (nao "
                            u"descontada; a descricao da ROI diz)"
                       % (v, rotulo))
    except MemoryError:
        raise
    except Exception as e:
        _falar(log, u"Bag_Bowel: nao consegui medir o que ela contem (%s)"
               % str(e)[:100])
    return c




FATOR_DO_GLOBO = 0.5
OLHOS = {"eye_left": ("eye_lens_left", "left"),
         "eye_right": ("eye_lens_right", "right")}
VIZINHOS_DO_GLOBO = ("optic_nerve_", "rectus_", "oblique_",
                     "levator_palpebrae_", "skull")
DESCRICAO_DO_GLOBO = (u"Globo ocular: o olho do modelo unido ao cristalino, "
                      u"cavidades preenchidas, suavizado a meio caminho de uma "
                      u"esfera de mesmo volume (fator %g). Contem o Lens do "
                      u"mesmo lado (sobreposicao intencional)." % FATOR_DO_GLOBO)


def _esfera_de_mesmo_volume(g, grade):
    sp = np.asarray(grade.spacing, dtype=float)
    n = int(np.count_nonzero(g))
    if n == 0:
        return np.zeros(g.shape, dtype=bool)
    c = []
    for eixo in range(3):
        pesos = g.sum(axis=tuple(j for j in range(3) if j != eixo), dtype=np.int64)
        c.append(float(np.dot(pesos, np.arange(len(pesos)))) / n * sp[eixo])
    vol = float(n) * float(np.prod(sp))
    r = (3.0 * vol / (4.0 * np.pi)) ** (1.0 / 3.0)
    delta = [(np.arange(g.shape[i]) * sp[i] - c[i]) ** 2 for i in range(3)]
    esfera = np.empty(g.shape, bool)
    for z in range(len(g)):
        esfera[z] = (delta[0][z] + delta[1][:, None] + delta[2]) <= r * r
    return esfera


def globo_ocular(olho, cristalino, grade, vizinhos=None, fator=None):
    f = FATOR_DO_GLOBO if fator is None else float(fator)
    o = _bool(olho) if _tem(olho) else None
    if o is None:
        return None
    g = o.copy()
    if _tem(cristalino):
        g |= _bool(cristalino)
    g = radai_geom.preencher_buracos(g, por_fatia=False, triplanar=True)
    caixa = radai_geom._bbox_folgado(g, tuple(
        int(np.ceil(6.0 / s)) + 2 for s in grade.spacing))
    sub = g[caixa]
    sub_g = radai_geom.Grade(grade.spacing, grade.sentido)
    esfera = _esfera_de_mesmo_volume(sub, sub_g)
    d = (f * radai_geom.distancia_com_sinal(sub, sub_g)
         + (1.0 - f) * radai_geom.distancia_com_sinal(esfera, sub_g))
    g2 = np.zeros_like(g)
    g2[caixa] = d <= 0
    if _tem(vizinhos):
        g2 &= ~(_bool(vizinhos) & ~g)
    if _tem(cristalino):
        g2 |= _bool(cristalino)
    g2 = radai_geom.maior_componente(g2)
    return g2 if g2.any() else None


def olhos(masks, grade, log=None, cru=None):
    fora = {}
    for chave, (lente, _lado) in sorted(OLHOS.items()):
        try:
            olho = _exata(masks, chave, cru)
            if not _tem(olho):
                continue
            cris = _exata(masks, lente, cru)
            viz = uniao_por_nome(masks, VIZINHOS_DO_GLOBO, cru=cru)
            g = globo_ocular(olho, cris, grade, viz)
            if g is None:
                continue
            _falar(log, u"globo ocular %s: %.2f cm3 (olho do modelo %.2f, "
                        u"cristalino %.2f)" % (chave, _cm3(g, grade),
                                               _cm3(olho, grade),
                                               _cm3(cris, grade)))
            fora[chave] = Construcao(chave, g, DESCRICAO_DO_GLOBO,
                                     entrou=[chave, lente] if _tem(cris)
                                     else [chave],
                                     faltou=[] if _tem(cris)
                                     else [u"%s: sem cristalino" % chave])
        except MemoryError:
            raise
        except Exception as e:
            _falar(log, u"globo ocular %s: %s: %s — sai como o modelo deu"
                   % (chave, type(e).__name__, str(e)[:100]))
    return fora


CHAVE_BAG_BOWEL_OAR = "bag_bowel_oar"
SUAVIZACAO_BAG_OAR_MM = 20.0
FOLGA_DOS_VIZINHOS_DA_BAG_MM = 5.0
FOLGA_DOS_VASOS_DA_BAG_MM = 7.0  # GUARDA: a mesma que a drenagem pélvica tem em volta do vaso; menor, a bolsa entra nela.
CANTO_DA_BAG_MM = 5.0
RECUO_ATRAS_DO_PSOAS_MM = 20.0
EXTENSAO_DA_LOJA_RENAL_MM = {"ant": 5.0, "post": 30.0, "lat": 15.0,
                           "sup": 10.0, "inf": 10.0}
RECUO_ATRAS_DOS_GRANDES_VASOS_MM = 20.0
FOLGA_DO_CORPO_VERTEBRAL_MM = 3.0
ALCANCE_MESORRETAL_MM = 10.0
FAIXA_ANTERIOR_DO_SACRO_MM = 5.0
FAIXA_ANTERIOR_CAUDAL_MM = 50.0
CONFLITO_DE_COBERTURA_CM3 = 0.5
VEIA_PORTA = ("portal_vein_and_splenic_vein",)
ORGAOS_FORA_DA_BAG_OAR = ("prostate",)
MUSCULOS_FORA_DA_BAG_OAR = ("iliopsoas_", "psoas", "quadratus_lumborum",
                            "gluteus_", "autochthon", "erector_spinae",
                            "rectus_abdominis", "external_oblique",
                            "internal_oblique", "transversus", "piriformis",
                            "obturator", "levator_ani")
OSSOS_FORA_DA_BAG_OAR = ("vertebrae_", "sacrum", "hip_", "femur_", "coccyx")
CONSTRUCOES_FORA_DA_BAG_OAR = ("Skin",)
ILIOPSOAS = ("iliopsoas_",)
BACO = ("spleen",)
PSOAS = ("iliopsoas_", "psoas")
LOJA_RENAL = ("kidney_", "adrenal_gland_")
GRANDES_VASOS_DO_RETROPERITONIO = ("aorta", "inferior_vena_cava",
                                   "iliac_artery_", "iliac_vena_")
ALCAS_DA_BAG_OAR = (("delgado", ("small_intestine", "small_bowel")),
                    ("colon", ("colon",)),
                    ("duodeno", ("duodenum",)),
                    ("estomago", ("stomach",)),
                    ("pancreas", ("pancreas",)))
INTEIROS_DEPOIS_DA_SUAVIZACAO = ("delgado", "duodeno", "estomago", "pancreas")
DESCRICAO_DA_BAG_OAR = (
    u"Bag_Bowel_OAR: cavidade abdominal menos figado, "
    u"vesicula, bexiga, prostata, baco, rins, adrenais, orgaos do torax, "
    u"vasos, musculos (psoas +%g mm atras), ossos, pele, %g mm "
    u"de grandes veias e grandes arterias, %g mm de iliopsoas e baco, loja perirrenal, "
    u"retroperitonio atras dos grandes vasos e mesorreto (reto +%g mm ao sacro). "
    u"Abaixo da sacroiliaca (ou cabeca femoral), exclui alem de "
    u"%g mm da parede anterior. Veia porta ignorada. Suavizada %g mm, cantos %g mm; depois "
    u"estomago, duodeno, pancreas e delgado inteiros, colon sem reto, furos cheios no fim. "
    u"Sem ilha vazia nem cartilagem costal. "
    u"Orton 2022 doi:10.1016/j.adro.2022.101031 (exclui estomago e pancreas)."
    % (RECUO_ATRAS_DO_PSOAS_MM, FOLGA_DOS_VASOS_DA_BAG_MM,
       FOLGA_DOS_VIZINHOS_DA_BAG_MM,
       ALCANCE_MESORRETAL_MM, FAIXA_ANTERIOR_CAUDAL_MM,
       SUAVIZACAO_BAG_OAR_MM, CANTO_DA_BAG_MM))


def _sem_a_porta(nomes):
    return tuple(n for n in nomes
                 if not radai_names.casa_prefixo(n, VEIA_PORTA))


def vasos_da_bag_oar():
    E = _motor()
    com_porta = set(c for c, partes in E.COMPOSTOS.items()
                    if any(p in VEIA_PORTA for p in (partes or ())))
    return _sem_a_porta(tuple(vasos_do_motor())
                        + tuple(c for c in compostos_de_vaso()
                                if c not in com_porta))


def vasos_com_margem_da_bag():
    E = _motor()
    partes = []
    for comp in ("great_veins", "great_arteries"):
        for p in E.COMPOSTOS.get(comp) or ():
            if p not in partes:
                partes.append(p)
    return _sem_a_porta(tuple(partes))


def vizinhos_com_margem_da_bag():
    return vasos_com_margem_da_bag() + ILIOPSOAS + BACO


def exclusoes_duras_da_bag_oar(masks, cru=None, construidas=None):
    nomes = (ORGAOS_FORA_DA_BAG + ORGAOS_DO_TORAX_FORA_DA_BAG
             + ORGAOS_FORA_DA_BAG_OAR + vasos_da_bag_oar()
             + MUSCULOS_FORA_DA_BAG_OAR + OSSOS_FORA_DA_BAG_OAR
             + CONSTRUCOES_FORA_DA_BAG_OAR + CARTILAGEM_COSTAL)
    h = uniao_por_nome(masks, nomes, cru=cru)
    for k, m in sorted((construidas or {}).items()):
        if (radai_names.casa_prefixo(k, CONSTRUCOES_FORA_DA_BAG_OAR
                                     + ORGAOS_DO_TORAX_FORA_DA_BAG)
                and _tem(m)):
            h = _bool(m).copy() if h is None else (h | _bool(m))
    return h


def margem_dos_vizinhos_da_bag(masks, grade, cru=None):
    fora = None
    for nomes, mm in ((vasos_com_margem_da_bag(), FOLGA_DOS_VASOS_DA_BAG_MM),
                      (ILIOPSOAS + BACO, FOLGA_DOS_VIZINHOS_DA_BAG_MM)):
        viz = uniao_por_nome(masks, nomes, cru=cru)
        if _tem(viz):
            m = radai_geom.expandir(_bool(viz), mm, grade)
            fora = m if fora is None else (fora | m)
    return fora


def arredondar_cortes(m, mm, grade):
    """Em cada corte axial, só o que um disco deste raio alcança por dentro. Tira pontas e nunca acrescenta."""
    from scipy.ndimage import distance_transform_edt as edt
    eixo, _sinal = grade.eixo_sinal("inf")
    v = np.moveaxis(_bool(m), eixo, 0)
    passo = [s for i, s in enumerate(grade.spacing) if i != eixo]
    fora = np.zeros_like(v)
    for z in np.flatnonzero(v.any(axis=(1, 2))):
        c = np.pad(v[z], 1)
        miolo = edt(c, sampling=passo) > mm
        if miolo.any():
            fora[z] = (c & (edt(~miolo, sampling=passo) <= mm))[1:-1, 1:-1]
    return np.ascontiguousarray(np.moveaxis(fora, 0, eixo))


def _hull_por_corte(pontos_bool):
    from scipy.spatial import ConvexHull, Delaunay
    ys, xs = np.nonzero(pontos_bool)
    if ys.size < 3:
        return pontos_bool.copy()
    pts = np.c_[ys, xs].astype(float)
    vetor = pts[1] - pts[0]
    relativos = pts - pts[0]
    if np.all(vetor[0] * relativos[:, 1] == vetor[1] * relativos[:, 0]):
        return pontos_bool.copy()
    hull = ConvexHull(pts)
    tri = Delaunay(pts[hull.vertices])
    y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    gy, gx = np.mgrid[y0:y1 + 1, x0:x1 + 1]
    dentro = tri.find_simplex(np.c_[gy.ravel(), gx.ravel()].astype(float),
                              tol=1e-9) >= 0
    fora = pontos_bool.copy()
    fora[y0:y1 + 1, x0:x1 + 1] |= dentro.reshape(gy.shape)
    return fora


def compartimento_mesorretal(reto, sacro, grade):
    from radai_skin import _para_canonico, _de_canonico, _espacamento_canonico
    if not _tem(reto):
        return None
    r = _bool(reto)
    rd = radai_geom.expandir(r, ALCANCE_MESORRETAL_MM, grade)
    cr = _para_canonico(r, grade)
    crd = _para_canonico(rd, grade)
    cs = _para_canonico(_bool(sacro), grade) if _tem(sacro) else None
    _sz, sy, _sx = _espacamento_canonico(grade)
    faixa = int(round(FAIXA_ANTERIOR_DO_SACRO_MM / sy))
    out = np.zeros(cr.shape, dtype=bool)
    for z in np.flatnonzero(cr.any(axis=(1, 2))):
        u = crd[z].copy()
        if cs is not None and cs[z].any():
            s = cs[z]
            ymin = np.where(s.any(axis=0), s.argmax(axis=0), 10 ** 9)
            yy = np.arange(s.shape[0])[:, None]
            u |= s & (yy <= ymin[None, :] + faixa)
        h = _hull_por_corte(u)
        y_ant = int(np.flatnonzero(cr[z].any(axis=1)).min())
        h[:y_ant, :] = False
        out[z] = h
    return _de_canonico(out, grade)


MARCO_CAUDAL_SACROILIACA = u"borda inferior da articulacao sacroiliaca"
MARCO_CAUDAL_FEMUR = u"polo superior da cabeca femoral"
NOTA_DO_CAUDAL_PELO_FEMUR = u"caudal pela cabeca femoral (sem a sacroiliaca)"
NOTA_SEM_CAUDAL = u"sem sacroiliaca nem femur, caudal nao cortado"


def juncao_sacroiliaca(masks, grade, cru=None):
    E = _motor()
    for fonte in (masks, cru):
        if fonte is None:
            continue
        try:
            j = fonte.get(E.NOME_JUNCAO_SI) if hasattr(fonte, "get") else None
        except MemoryError:
            raise
        except Exception:
            j = None
        if _tem(j):
            return _bool(j)
    try:
        sac = uniao_por_nome(masks, ("sacrum",), cru=cru, exato=True)
        qua = uniao_por_nome(masks, ("hip_left", "hip_right"), cru=cru,
                             exato=True)
        if not _tem(sac) or not _tem(qua):
            return None
        j = E.desenhar_juncao_sacroiliaca({"sacrum": sac, "hip_left": qua},
                                          grade)
    except MemoryError:
        raise
    except Exception:
        return None
    return _bool(j) if _tem(j) else None


def marco_caudal(masks, grade, cru=None):
    from radai_skin import _para_canonico
    j = juncao_sacroiliaca(masks, grade, cru)
    if _tem(j):
        cj = _para_canonico(j, grade)
        return (int(np.flatnonzero(cj.any(axis=(1, 2))).min()),
                MARCO_CAUDAL_SACROILIACA, None)
    fem = uniao_por_nome(masks, ("femur_left", "femur_right"), cru=cru,
                         exato=True)
    if _tem(fem):
        cf = _para_canonico(_bool(fem), grade)
        return (int(np.flatnonzero(cf.any(axis=(1, 2))).max()),
                MARCO_CAUDAL_FEMUR, NOTA_DO_CAUDAL_PELO_FEMUR)
    return None, None, NOTA_SEM_CAUDAL


def caudal_posterior(cav, z_limite, grade):
    from radai_skin import _para_canonico, _de_canonico, _espacamento_canonico
    if z_limite is None or not _tem(cav):
        return None
    cc = _para_canonico(_bool(cav), grade)
    _sz, sy, _sx = _espacamento_canonico(grade)
    faixa = int(round(FAIXA_ANTERIOR_CAUDAL_MM / sy))
    out = np.zeros(cc.shape, dtype=bool)
    yy = np.arange(cc.shape[1])[:, None]
    for z in range(0, min(int(z_limite), cc.shape[0] - 1) + 1):
        c = cc[z]
        if not c.any():
            continue
        ymin = np.where(c.any(axis=0), c.argmax(axis=0), 10 ** 9)
        out[z] = c & (yy > ymin[None, :] + faixa)
    return _de_canonico(out, grade)


def exclusoes_moles_da_bag_oar(masks, cav, grade, cru=None):
    s = np.zeros(cav.shape, dtype=bool)
    notas = []
    viz = margem_dos_vizinhos_da_bag(masks, grade, cru)
    if viz is not None:
        s |= viz
    del viz
    ps = uniao_por_nome(masks, PSOAS, cru=cru)
    if _tem(ps):
        s |= radai_geom.expandir(ps, {"post": RECUO_ATRAS_DO_PSOAS_MM},
                                 grade)
    del ps
    loja = uniao_por_nome(masks, LOJA_RENAL, cru=cru)
    if _tem(loja):
        s |= radai_geom.expandir(loja, EXTENSAO_DA_LOJA_RENAL_MM, grade)
    del loja
    gv = uniao_por_nome(masks, GRANDES_VASOS_DO_RETROPERITONIO, cru=cru)
    if _tem(gv):
        s |= radai_geom.expandir(
            gv, {"post": RECUO_ATRAS_DOS_GRANDES_VASOS_MM}, grade)
    del gv
    osso = uniao_por_nome(masks, ("vertebrae_", "sacrum"), cru=cru)
    if _tem(osso):
        s |= radai_geom.expandir(osso, FOLGA_DO_CORPO_VERTEBRAL_MM, grade)
    del osso
    reto = _exata(masks, "rectum", cru)
    sac = uniao_por_nome(masks, ("sacrum", "coccyx"), cru=cru)
    meso = compartimento_mesorretal(reto, sac, grade)
    del reto, sac
    if meso is None:
        notas.append(u"sem Rectum_ai, compartimento mesorretal nao aplicado")
    else:
        s |= meso
    z_lim, _marco, nota = marco_caudal(masks, grade, cru)
    cau = caudal_posterior(cav, z_lim, grade)
    if nota:
        notas.append(nota)
    if cau is not None:
        s |= cau
    return s, notas


def _alcas(masks, cru=None):
    fora = []
    for rot, nomes in ALCAS_DA_BAG_OAR:
        m = uniao_por_nome(masks, nomes, cru=cru, exato=True)
        if _tem(m):
            fora.append((rot, _bool(m)))
    return fora


NOTA_DO_COLON_SEM_RETO = (u"o reto nao foi separado: abaixo do marco caudal "
                          u"o colon so volta na faixa anterior, %.1f cm3 "
                          u"fora")
NOTA_DO_COLON_INTEIRO = u"o reto nao foi separado: colon inteiro, reto incluido"


def _alcas_que_voltam(masks, cav, grade, cru=None):
    lista = _alcas(masks, cru)
    if not lista:
        return None, None, None, None
    inteiros = None
    for r, b in lista:
        if r in INTEIROS_DEPOIS_DA_SUAVIZACAO:
            inteiros = b.copy() if inteiros is None else (inteiros | b)
    colon = dict(lista).get("colon")
    if colon is None:
        return inteiros, None, None, None
    reto = _exata(masks, "rectum", cru)
    if _tem(reto):
        retido = colon & _bool(reto)
        return inteiros, colon & ~retido, retido, None
    z_lim, _marco, _nota = marco_caudal(masks, grade, cru)
    cau = caudal_posterior(cav, z_lim, grade) if _tem(cav) else None
    if cau is None:
        return inteiros, colon, None, NOTA_DO_COLON_INTEIRO
    retido = colon & _bool(cau)
    if not retido.any():
        return inteiros, colon, None, None
    return (inteiros, colon & ~retido, retido,
            NOTA_DO_COLON_SEM_RETO % _cm3(retido, grade))


def cobertura_da_bag_oar(bag, masks, grade, duras=None, cru=None,
                         colon_retido=None):
    cob, conf = {}, []
    for rot, b in _alcas(masks, cru):
        if rot == "colon" and _tem(colon_retido):
            b = b & ~_bool(colon_retido)
        n = int(b.sum())
        cob[rot] = int((b & bag).sum()) / float(n) if n else 1.0
        fora_cm3 = _cm3(b & ~bag, grade)
        if fora_cm3 > CONFLITO_DE_COBERTURA_CM3:
            sobre = (_cm3(b & ~bag & _bool(duras), grade)
                     if _tem(duras) else 0.0)
            motivo = (u"sobre exclusao dura" if sobre >= fora_cm3 / 2.0
                      else u"fora do suporte elegivel da bolsa")
            conf.append((rot, round(fora_cm3, 2), motivo))
    return cob, conf


def descricao_da_bag_oar(cob, conf, notas):
    texto = DESCRICAO_DA_BAG_OAR + u" Cobertura: %s." % (
        u", ".join(u"%s %.0f%%" % (r, 100.0 * cob[r])
                   for r, _n in ALCAS_DA_BAG_OAR if r in cob)
        or u"sem alcas")
    extra = list(notas or ())
    if conf:
        extra.append(u"Conflito: %.1f cm3 de alca fora (revisar)"
                     % sum(c[1] for c in conf))
    if extra:
        texto += u" Nesta serie: %s." % u"; ".join(extra)
    return texto


def reaplicar_exclusoes(bag, livre):
    return bag & livre


def _devolver_alcas(bag, inteiros, colon, cav, h):
    if inteiros is not None:
        bag = bag | inteiros
    if colon is not None:
        bag = bag | (colon & ~h if cav is None else (colon & cav & ~h))
    return bag


def preencher_cortes_axiais(m, grade):
    from scipy import ndimage
    m = _bool(m)
    if not m.any():
        return m.copy()
    eixo, _sinal = grade.eixo_sinal("inf")
    v = np.moveaxis(m, eixo, 0)
    cheio = np.zeros_like(v)
    for i in range(v.shape[0]):
        if v[i].any():
            cheio[i] = ndimage.binary_fill_holes(v[i])
    return np.ascontiguousarray(np.moveaxis(cheio, 0, eixo))


NOTA_DOS_FUROS_DA_BAG = u"furos +%.1f cm3"


def _sem_furo_nos_cortes(m, grade):
    m = _bool(m)
    cheio = preencher_cortes_axiais(m, grade)
    preenchidos = int(np.count_nonzero(cheio)) - int(np.count_nonzero(m))
    return cheio, radai_geom.volume_de_voxels(preenchidos, grade)


def _nota_dos_furos(cm3):
    return [NOTA_DOS_FUROS_DA_BAG % cm3] if cm3 > 0.05 else []


def bag_bowel_oar(masks, grade, log=None, cru=None, construidas=None):
    try:
        if grade is None:
            _falar(log, u"Bag_Bowel_OAR: nao sai — sem grade")
            return None
        cav = _exata(masks, "abdominal_cavity", cru)
        if not _tem(cav):
            _falar(log, u"Bag_Bowel_OAR: nao sai — a cavidade abdominal "
                        u"(`abdominal_cavity`) so existe na task "
                        u"`trunk_cavities`, e ela nao rodou nesta serie")
            return None
        cav = _bool(cav)
        duras = exclusoes_duras_da_bag_oar(masks, cru, construidas)
        h = np.zeros(cav.shape, bool) if duras is None else _bool(duras)
        s, notas = exclusoes_moles_da_bag_oar(masks, cav, grade, cru)
        livre = np.empty(cav.shape, dtype=bool)
        for z in range(len(livre)):
            livre[z] = cav[z] & ~h[z] & ~s[z]
        if not livre.any():
            _falar(log, u"Bag_Bowel_OAR: nao sai — as exclusoes cobriam a "
                        u"cavidade inteira")
            return None
        bag = radai_geom.suavizar(livre, SUAVIZACAO_BAG_OAR_MM, grade)
        bag = reaplicar_exclusoes(bag, livre)
        inteiros, colon, retido, nota_colon = _alcas_que_voltam(
            masks, cav, grade, cru)
        if nota_colon:
            notas.append(nota_colon)
        bag = _devolver_alcas(bag, inteiros, colon, cav, h)
        um, n_ped = radai_geom.maior_componente_e_contagem(bag)


        final = _devolver_alcas(um, inteiros, colon, cav, h)
        caiu = bag & ~final
        bag = final
        if not bag.any():
            _falar(log, u"Bag_Bowel_OAR: nada sobrou — nao sai")
            return None
        bag, furos = _sem_furo_nos_cortes(bag, grade)
        bag = sem_cartilagem_costal(bag, masks, cru)
        cob, conf = cobertura_da_bag_oar(bag, masks, grade, h, cru,
                                         colon_retido=retido)
        partes = [p for p in (inteiros, colon) if p is not None]
        retirados = 0
        if partes:
            for z, fatia in enumerate(caiu):
                alca = partes[0][z] if len(partes) == 1 else (partes[0][z] | partes[1][z])
                retirados += int(np.count_nonzero(fatia & alca))
        _falar(log, u"Bag_Bowel_OAR: %.0f cm3 (cavidade %.0f cm3; livre %.0f "
                    u"cm3; %d componente(s) secundario(s) avaliado(s), -%.1f cm3, %.1f "
                    u"cm3 de alca; furos de cada corte axial: +%.1f cm3)%s%s"
               % (_cm3(bag, grade), _cm3(cav, grade), _cm3(livre, grade),
                  max(0, n_ped - 1), _cm3(caiu, grade),
                  radai_geom.volume_de_voxels(retirados, grade),
                  furos,
                  (u". " + u"; ".join(notas)) if notas else u"",
                  u"".join(u". CONFLITO: %s %.1f cm3 fora (%s)" % c
                           for c in conf)))
        return Construcao(CHAVE_BAG_BOWEL_OAR, bag,
                          descricao_da_bag_oar(cob, conf,
                                               notas + _nota_dos_furos(furos)),
                          entrou=[u"abdominal_cavity (trunk_cavities)"],
                          faltou=list(notas),
                          extras={"duras": h, "moles": s, "cobertura": cob,
                                  "conflitos": conf})
    except MemoryError:
        raise
    except Exception as e:
        _falar(log, u"nao consegui a Bag_Bowel_OAR (%s: %s)"
               % (type(e).__name__, str(e)[:100]))
        return None


def acabamento_da_bag_oar(bag, masks, grade, log=None):
    bag = _bool(bag)
    duras = exclusoes_duras_da_bag_oar(masks)
    h = np.zeros(bag.shape, bool) if duras is None else _bool(duras)
    viz = margem_dos_vizinhos_da_bag(masks, grade)
    fora = h if viz is None else (h | _bool(viz))
    cav = _exata(masks, "abdominal_cavity")
    cav = _bool(cav) if _tem(cav) else None
    inteiros, colon, retido, nota_colon = _alcas_que_voltam(masks, cav, grade)
    novo = arredondar_cortes(bag & ~fora, CANTO_DA_BAG_MM, grade)
    novo = _devolver_alcas(novo, inteiros, colon, cav, h)
    novo = _devolver_alcas(radai_geom.maior_componente(novo, conectividade=1),
                          inteiros, colon, cav, h)
    if not novo.any():
        novo = bag
    # GUARDA: a cartilagem costal fica fora mesmo se o preenchimento do corte
    # a cercar; as outras exclusoes continuam anteriores ao preenchimento.
    novo, furos = _sem_furo_nos_cortes(novo, grade)
    novo = sem_cartilagem_costal(novo, masks)
    if furos > 0:
        _falar(log, u"   Bag_Bowel_OAR: furos de cada corte axial "
                    u"preenchidos no fim, +%.1f cm3" % furos)
    cob, conf = cobertura_da_bag_oar(novo, masks, grade, h,
                                     colon_retido=retido)
    notas = _nota_dos_furos(furos)
    if not _tem(_exata(masks, "rectum")):
        notas.append(u"sem Rectum_ai, compartimento mesorretal nao aplicado")
    _z, _marco, nota = marco_caudal(masks, grade)
    if nota:
        notas.append(nota)
    if nota_colon:
        notas.append(nota_colon)
    for c in conf:
        _falar(log, u"   Bag_Bowel_OAR: CONFLITO: %s %.1f cm3 fora (%s)" % c)
    return novo, descricao_da_bag_oar(cob, conf, notas), cob, conf


CRISTAS_ILIACAS = {"iliac_crest_left": ("hip_left", "femur_left", u"L"),
                   "iliac_crest_right": ("hip_right", "femur_right", u"R")}
SACRO_FORA_DA_CRISTA = ("sacrum",)
DESCRICAO_DA_CRISTA = (
    u"IliacCrest_%s: o osso do quadril do lado (Bone_Pelvic_%s do FULL) menos "
    u"o sacro e menos a porcao do corte mais cranial em que aparece o femur "
    u"do mesmo lado, inclusive, para caudal. Recorte do FULL: nenhum modelo "
    u"novo.")
NOTA_DA_CRISTA_SEM_FEMUR = (
    u"sem femur do lado no campo, e o quadril encosta na borda caudal da "
    u"serie: a serie termina acima da cabeca femoral, e nada foi cortado "
    u"embaixo")

CHAVE_ANUS = "anus"
QUADRIS = ("hip_left", "hip_right")
DESCRICAO_DO_ANUS = (
    u"Anus: a Bag_Bowel_ai do FULL do ultimo corte inferior do osso pelvico "
    u"(o mais caudal entre o quadril esquerdo e o direito), inclusive, para "
    u"baixo. Recorte do FULL: nenhum modelo novo.")


def _cortes_canonicos(m, grade):
    from radai_skin import _para_canonico
    c = _para_canonico(_bool(m), grade)
    return np.flatnonzero(c.any(axis=(1, 2)))


def crista_iliaca(masks, grade, chave, log=None, cru=None):
    from radai_skin import _para_canonico, _de_canonico
    quadril, femur, lado = CRISTAS_ILIACAS[chave]
    nome = u"IliacCrest_%s" % lado
    if grade is None:
        return Construcao(chave, None, u"", faltou=[u"%s: sem grade" % nome])
    q = _exata(masks, quadril, cru)
    if not _tem(q):
        return Construcao(chave, None, u"",
                          faltou=[u"%s: sem %s nesta serie" % (nome, quadril)])
    crista = _bool(q).copy()
    sac = uniao_por_nome(masks, SACRO_FORA_DA_CRISTA, cru=cru, exato=True)
    if _tem(sac) and _bool(sac).shape == crista.shape:
        crista &= ~_bool(sac)
    nota = None
    f = _exata(masks, femur, cru)
    cq = _para_canonico(crista, grade).copy()
    if _tem(f) and _bool(f).shape == crista.shape:
        zf = _cortes_canonicos(f, grade)
        cq[:int(zf.max()) + 1] = False
    else:
        zq = _cortes_canonicos(q, grade)
        if not zq.size or int(zq.min()) > 0:
            return Construcao(chave, None, u"", faltou=[
                u"%s: sem %s nesta serie, com o quadril inteiro no campo — "
                u"o recorte do acetabulo nao tem marco" % (nome, femur)])
        nota = NOTA_DA_CRISTA_SEM_FEMUR
    m = _de_canonico(cq, grade)
    if not m.any():
        return Construcao(chave, None, u"", faltou=[
            u"%s: nada do quadril fica acima do femur" % nome])
    descr = DESCRICAO_DA_CRISTA % (lado, lado)
    if nota:
        descr = u"%s Nesta serie: %s." % (descr, nota)
    _falar(log, u"%s: %.1f cm3 (do quadril, %.1f cm3)%s"
           % (nome, _cm3(m, grade), _cm3(q, grade),
              (u"; " + nota) if nota else u""))
    return Construcao(chave, m, descr, entrou=[quadril],
                      faltou=[nota] if nota else [])


def cristas_iliacas(masks, grade, log=None, cru=None):
    return dict((k, crista_iliaca(masks, grade, k, log=log, cru=cru))
                for k in sorted(CRISTAS_ILIACAS))


def anus(masks, grade, log=None, cru=None, bag=None):
    from radai_skin import _para_canonico, _de_canonico
    if grade is None:
        return Construcao(CHAVE_ANUS, None, u"", faltou=[u"Anus: sem grade"])
    if bag is None:
        bag = _exata(masks, CHAVE_BAG_BOWEL, cru)
    if not _tem(bag):
        return Construcao(CHAVE_ANUS, None, u"", faltou=[
            u"Anus: sem a Bag_Bowel_ai nesta serie"])
    qs = uniao_por_nome(masks, QUADRIS, cru=cru, exato=True)
    if not _tem(qs) or _bool(qs).shape != _bool(bag).shape:
        return Construcao(CHAVE_ANUS, None, u"", faltou=[
            u"Anus: sem o osso do quadril nesta serie"])
    zq = _cortes_canonicos(qs, grade)
    z_baixo = int(zq.min())
    if z_baixo <= 0:
        return Construcao(CHAVE_ANUS, None, u"", faltou=[
            u"Anus: o osso pelvico encosta na borda caudal da serie — o fim "
            u"dele nao esta no campo"])
    cb = _para_canonico(_bool(bag), grade).copy()
    cb[z_baixo + 1:] = False
    m = _de_canonico(cb, grade)
    if not m.any():
        return Construcao(CHAVE_ANUS, None, u"", faltou=[
            u"Anus: a Bag_Bowel_ai nao desce ate o ultimo corte do osso "
            u"pelvico"])
    _falar(log, u"Anus: %.1f cm3 (a Bag_Bowel_ai do ultimo corte do osso "
                u"pelvico para baixo)" % _cm3(m, grade))
    return Construcao(CHAVE_ANUS, m, DESCRICAO_DO_ANUS,
                      entrou=[CHAVE_BAG_BOWEL])


def _grade_canonica(grade):
    from radai_skin import _espacamento_canonico
    return radai_geom.Grade(_espacamento_canonico(grade),
                            ("sup", "post", "esq"))


CHAVE_LARINGE = "larynx"
PARTES_DA_LARINGE = ("cricoid_cartilage", "thyroid_cartilage", "larynx_air",
                     "hypopharynx")
MARCO_SUPERIOR_DA_LARINGE = "hyoid"
MARCO_INFERIOR_DA_LARINGE = "cricoid_cartilage"
FECHAMENTO_DA_LARINGE_MM = 3.0
DESCRICAO_DA_LARINGE = (
    u"Larynx: cricoide, cartilagem tireoide, ar da laringe e hipofaringe "
    u"somados e conectados (fechamento de %g mm e o furo de cada corte "
    u"preenchido), do corte logo abaixo da borda inferior do hioide ao "
    u"ultimo corte com a cricoide. Recorte do FULL: nenhum modelo novo.")

PARTES_CADS_LARINGE = ("arytenoid_cartilage", "glottis", "supraglottis")


def _somar_laringe_cads(suite, cads, tireoide, cricoide, spacing_yx):
    """Completa a laringe em cortes canônicos (superior, posterior, esquerda)."""
    from scipy import ndimage
    from scipy.spatial import ConvexHull, QhullError
    from skimage.draw import polygon
    nova = suite.copy()
    sy, sx = spacing_yx
    raio = FECHAMENTO_DA_LARINGE_MM
    ry, rx = int(np.ceil(raio / sy)), int(np.ceil(raio / sx))
    yy, xx = np.ogrid[-ry:ry+1, -rx:rx+1]
    disco = (yy * sy) ** 2 + (xx * sx) ** 2 <= raio ** 2
    for k in np.flatnonzero(suite.any(axis=(1, 2))):
        s, t = suite[k], tireoide[k]
        cartilagem = t | cricoide[k]
        permitido = cartilagem.copy() if cartilagem.any() else s.copy()
        pontos = np.argwhere(permitido)
        if len(pontos) >= 3:
            try:
                borda = pontos[ConvexHull(pontos).vertices]
                permitido[polygon(borda[:, 0], borda[:, 1], s.shape)] = True
            except QhullError:
                pass
        if t.any():
            centro = np.nonzero(s)[1].mean()
            ty, tx = np.nonzero(t)
            pontas = [ty[lado].max() for lado in (tx > centro, tx <= centro) if lado.any()]
            permitido[min(pontas)+1:, :] = True
        fatia = s | (cads[k] & permitido)
        borda = np.pad(fatia, ((ry, ry), (rx, rx)))
        fechada = ndimage.binary_closing(borda, structure=disco)[ry:ry+s.shape[0], rx:rx+s.shape[1]]
        nova[k] = ndimage.binary_fill_holes(fatia | fechada)
    return ndimage.binary_propagation(suite, mask=nova)


def laringe(masks, grade, log=None, cru=None):
    from scipy import ndimage
    from radai_skin import _para_canonico, _de_canonico
    if grade is None:
        return Construcao(CHAVE_LARINGE, None, u"",
                          faltou=[u"Larynx: sem grade"])
    hio = _exata(masks, MARCO_SUPERIOR_DA_LARINGE, cru)
    cri = _exata(masks, MARCO_INFERIOR_DA_LARINGE, cru)
    if not _tem(hio):
        return Construcao(CHAVE_LARINGE, None, u"", faltou=[
            u"Larynx: sem o hioide nesta serie — o limite superior e o corte "
            u"logo abaixo dele"])
    if not _tem(cri):
        return Construcao(CHAVE_LARINGE, None, u"", faltou=[
            u"Larynx: sem a cricoide nesta serie — o limite inferior e o "
            u"ultimo corte dela"])
    soma, entrou, faltou = None, [], []
    for nome in PARTES_DA_LARINGE:
        p = _exata(masks, nome, cru)
        if _tem(p) and _bool(p).shape == _bool(cri).shape:
            soma = _bool(p).copy() if soma is None else (soma | _bool(p))
            entrou.append(nome)
        else:
            faltou.append(nome)
    zh = np.flatnonzero(_para_canonico(_bool(hio), grade).any(axis=(1, 2)))
    zc = np.flatnonzero(_para_canonico(_bool(cri), grade).any(axis=(1, 2)))
    topo, base = int(zh.min()) - 1, int(zc.min())
    if topo < base:
        return Construcao(CHAVE_LARINGE, None, u"", faltou=[
            u"Larynx: o ultimo corte da cricoide fica acima da borda inferior "
            u"do hioide — nao ha faixa entre os dois marcos"])
    sc = _para_canonico(soma, grade).copy()
    faixa = np.zeros(sc.shape, bool)
    faixa[base:topo + 1] = True
    sc &= faixa
    gc = _grade_canonica(grade)
    f = float(FECHAMENTO_DA_LARINGE_MM)
    lar = sc
    if f > 0 and sc.any():
        lar = (sc | radai_geom.contrair(radai_geom.expandir(sc, f, gc), f,
                                        gc)) & faixa
    lar = radai_geom.preencher_buracos(lar, por_fatia=True) & faixa
    partes = [(nome, _exata(masks, nome, cru)) for nome in PARTES_CADS_LARINGE]
    cads = None
    for nome, parte in partes:
        if _tem(parte):
            pc = _para_canonico(_bool(parte), grade)
            if pc.shape != lar.shape:
                raise ValueError("CADS 558: a grade da laringe diverge da série.")
            cads = pc.copy() if cads is None else cads | pc
            entrou.append(nome)
    if cads is not None:
        t = _exata(masks, "thyroid_cartilage", cru)
        tiroide = _para_canonico(_bool(t), grade) if _tem(t) else np.zeros_like(lar)
        lar = _somar_laringe_cads(lar, cads, tiroide, _para_canonico(_bool(cri), grade),
                                  gc.spacing[1:])
    m = _de_canonico(lar, grade)
    if not m.any():
        return Construcao(CHAVE_LARINGE, None, u"", faltou=[
            u"Larynx: nenhuma das partes cai entre o hioide e a cricoide"])
    n_ped = int(ndimage.label(lar)[1])
    notas = []
    if faltou:
        notas.append(u"sem %s nesta serie" % u", ".join(faltou))
    if n_ped > 1:
        notas.append(u"%d pedacos que o fechamento de %g mm nao uniu"
                     % (n_ped, f))
    descr = DESCRICAO_DA_LARINGE % f
    if cads is not None:
        descr = ("Laringe híbrida: construção da suíte com aritenoides, glote e supraglote "
                 "da CADS 558. Da borda inferior do hioide (exclusiva) à cricoide "
                 "(inclusiva), limitada anterior e anterolateralmente pela cartilagem.")
    if notas:
        descr = u"%s Nesta serie: %s." % (descr, u"; ".join(notas))
    _falar(log, u"Larynx: %.1f cm3 em %d corte(s), do ultimo da cricoide ao "
                u"logo abaixo do hioide (%s)%s"
           % (_cm3(m, grade), topo - base + 1, u", ".join(entrou),
              (u"; " + u"; ".join(notas)) if notas else u""))
    return Construcao(CHAVE_LARINGE, m, descr, entrou=entrou,
                      faltou=[u"sem %s" % n for n in faltou])


CHAVES_DA_ATM = (("tmj_left", u"L", u"esquerdo"),
                 ("tmj_right", u"R", u"direito"))
MANDIBULA_DA_ATM = "mandible"
ATM_ALEM_DO_CONDILO_MM = 3.0
PIXELS_MINIMOS_DO_CONTORNO_DO_RAMO = 4
DESCRICAO_DA_ATM = (
    u"TMJ_%s: o condilo da mandibula do lado %s, do corte em que o ramo se "
    u"divide em dois contornos (coronoide a frente, condilo atras) ao topo "
    u"do condilo, com margem total de %g mm no plano axial e para cranial, "
    u"sem expansao caudal. Limite inferior antes do primeiro corte caudal "
    u"de contorno unico. Derivada da mandibula do FULL: nenhum modelo novo.")


def _contornos_do_ramo(fatia):
    from scipy import ndimage
    rot, n = ndimage.label(fatia, np.ones((3, 3), bool))
    if not n:
        return []
    tam = np.bincount(rot.ravel(), minlength=n + 1)
    return [rot == j for j in range(1, n + 1)
            if tam[j] >= PIXELS_MINIMOS_DO_CONTORNO_DO_RAMO]


def _mais_posterior(contornos):
    return max(contornos, key=lambda c: float(np.nonzero(c)[0].mean()))


def condilo_do_lado(lado):
    from scipy import ndimage
    zs = np.flatnonzero(lado.any(axis=(1, 2)))
    if not zs.size:
        return None, u"sem mandibula deste lado"
    topo, divisao = int(zs.max()), None
    for z in range(topo, int(zs.min()) - 1, -1):
        if len(_contornos_do_ramo(lado[z])) >= 2:
            divisao = z
        elif divisao is not None:
            break
    if divisao is None:
        return None, (u"o ramo nao se divide em dois contornos (coronoide e "
                      u"condilo) em corte nenhum")
    cond = np.zeros(lado.shape, bool)
    atual = _mais_posterior(_contornos_do_ramo(lado[divisao]))
    cond[divisao] = atual
    perto = np.ones((3, 3), bool)
    for z in range(divisao + 1, topo + 1):
        viz = ndimage.binary_dilation(atual, perto, iterations=2)
        cand = [c for c in _contornos_do_ramo(lado[z]) if (c & viz).any()]
        if not cand:
            break
        atual = _mais_posterior(cand)
        cond[z] = atual
    return cond, None


def _expandir_atm_sem_caudal(cond, grade):
    from scipy import ndimage
    m = _bool(cond)
    saida = np.zeros_like(m)
    zs = np.flatnonzero(m.any(axis=(1, 2)))
    if not zs.size:
        return saida
    raio = float(ATM_ALEM_DO_CONDILO_MM)
    sz, sy, sx = (float(v) for v in grade.spacing)
    ys, xs = np.where(m.any(axis=0))
    fy, fx = int(np.ceil(raio / sy)), int(np.ceil(raio / sx))
    y0, y1 = max(0, int(ys.min()) - fy), min(m.shape[1], int(ys.max()) + fy + 1)
    x0, x1 = max(0, int(xs.min()) - fx), min(m.shape[2], int(xs.max()) + fx + 1)
    for z in zs:
        d = ndimage.distance_transform_edt(~m[z, y0:y1, x0:x1],
                                           sampling=(sy, sx))
        d *= d
        for dz in range(int(np.floor(raio / sz)) + 1):
            if z + dz >= m.shape[0]:
                break
            saida[z + dz, y0:y1, x0:x1] |= d <= raio * raio - (dz * sz) ** 2 + 1e-9
    return saida


def limitar_atm_caudal(m, grade, limite_inferior_canonico):
    from radai_skin import _para_canonico, _de_canonico
    c = _para_canonico(_bool(m), grade).copy()
    limite = int(limite_inferior_canonico)
    if limite < 0 or limite >= c.shape[0]:
        raise ValueError("limite inferior da ATM fora da grade")
    c[:limite] = False
    return _de_canonico(c, grade)


ANCORAS_DO_PLANO_MEDIO_DA_ATM = (("skull", u"do cranio"),
                                 ("brain", u"do encefalo"),
                                 ("vertebrae_C1", u"da vertebra C1"),
                                 ("vertebrae_C2", u"da vertebra C2"))


def plano_medio_da_atm(masks, mand, grade, cru=None):
    from radai_skin import _para_canonico
    mb = _bool(mand)
    mc = _para_canonico(mb, grade)
    for nome, _onde in ANCORAS_DO_PLANO_MEDIO_DA_ATM:
        a = _exata(masks, nome, cru)
        if not _tem(a) or _bool(a).shape != mb.shape:
            continue
        ac = _para_canonico(_bool(a), grade)
        # GUARDA: na base o skull contem a mandibula; o que sobra dela numa
        # mandibulectomia puxaria o centro para o lado que ficou.
        por_x = (ac.sum(axis=(0, 1))
                 - (ac & mc).sum(axis=(0, 1))).astype(np.float64)
        tot = float(por_x.sum())
        if tot > 0:
            return float((por_x * np.arange(por_x.size)).sum()) / tot, nome
    return None, None


def atms(masks, grade, log=None, cru=None):
    from radai_skin import _para_canonico, _de_canonico
    if grade is None:
        return dict((c, Construcao(c, None, u"", faltou=[
            u"TMJ_%s: sem grade" % l])) for c, l, _n in CHAVES_DA_ATM)
    mand = _exata(masks, MANDIBULA_DA_ATM, cru)
    if not _tem(mand):
        return dict((c, Construcao(c, None, u"", faltou=[
            u"TMJ_%s: sem a mandibula nesta serie" % l]))
            for c, l, _n in CHAVES_DA_ATM)
    mc = _para_canonico(_bool(mand), grade)
    xs = np.flatnonzero(mc.any(axis=(0, 1)))
    caixa = (int(xs.min()) + int(xs.max())) / 2.0
    meio, ancora = plano_medio_da_atm(masks, mand, grade, cru)
    xx = np.arange(mc.shape[2])
    gc = _grade_canonica(grade)
    if ancora is None:
        meio = caixa
        _falar(log, u"TMJ: sem %s nesta serie, o plano medio passa pelo "
                    u"centro da caixa da mandibula (numa mandibula parcial "
                    u"ele sai do meio)" % u", ".join(
                        n for n, _o in ANCORAS_DO_PLANO_MEDIO_DA_ATM))
    else:
        _falar(log, u"TMJ: o plano medio passa pelo centro %s (%s), a %.1f "
                    u"mm do centro da caixa da mandibula"
               % (dict(ANCORAS_DO_PLANO_MEDIO_DA_ATM)[ancora], ancora,
                  abs(meio - caixa) * gc.spacing[2]))
    fora = {}
    for chave, l, nome_lado in CHAVES_DA_ATM:
        metade = (xx > meio) if l == u"L" else (xx < meio)
        cond, pq = condilo_do_lado(mc & metade[None, None, :])
        if cond is None:
            fora[chave] = Construcao(chave, None, u"", faltou=[
                u"TMJ_%s: %s" % (l, pq)])
            continue
        limite = int(np.flatnonzero(cond.any(axis=(1, 2)))[0])
        m = _de_canonico(_expandir_atm_sem_caudal(cond, gc), grade)
        n_cortes = int(cond.any(axis=(1, 2)).sum())
        _falar(log, u"TMJ_%s: %.2f cm3 (o condilo em %d corte(s), do que "
                    u"divide o ramo ao topo, +%g mm axiais/craniais, "
                    u"sem expansao caudal)"
               % (l, _cm3(m, grade), n_cortes, ATM_ALEM_DO_CONDILO_MM))
        fora[chave] = Construcao(chave, m, DESCRICAO_DA_ATM % (
            l, nome_lado, ATM_ALEM_DO_CONDILO_MM),
            entrou=[MANDIBULA_DA_ATM] + ([ancora] if ancora else []),
            extras={"limite_inferior_canonico": limite})
    return fora


CHAVE_PULMOES = "lungs"
PULMOES_DA_SOMA = (("lung_left", u"esquerdo"), ("lung_right", u"direito"))
DESCRICAO_DOS_PULMOES = (
    u"Lungs: a soma dos pulmoes (Lung_L e Lung_R do FULL como sairam, sem o "
    u"derrame pleural). Recorte do FULL: nenhum modelo novo.")


def soma_dos_pulmoes(masks):
    soma, lados = None, []
    for nome, lado in PULMOES_DA_SOMA:
        p = _exata(masks, nome)
        if _tem(p):
            soma = _bool(p).copy() if soma is None else (soma | _bool(p))
            lados.append(lado)
    return soma, lados


def pulmoes(masks, grade, log=None, cru=None):
    soma, lados = soma_dos_pulmoes(masks)
    if soma is None:
        return Construcao(CHAVE_PULMOES, None, u"",
                          faltou=[u"Lungs: sem pulmao nesta serie"])
    descr = DESCRICAO_DOS_PULMOES
    if len(lados) == 1:
        descr = u"%s Nesta serie: so o pulmao %s." % (descr, lados[0])
    _falar(log, u"Lungs: %.0f cm3 (pulmao %s)"
           % (_cm3(soma, grade), u" + ".join(lados)))
    return Construcao(CHAVE_PULMOES, soma, descr,
                      entrou=[n for n, _l in PULMOES_DA_SOMA])


CHAVE_MANDIBULA = "mandible"
DENTES_DA_MANDIBULA = ("teeth_lower",)
DESCRICAO_DA_MANDIBULA = (
    u"Bone_Mandible: a mandibula da task craniofacial_structures%s, cheia (o "
    u"furo de cada corte preenchido nos tres planos) e suavizada sem perder "
    u"area (a uniao da suavizada com a cheia).")


def _caixa_com_folga(m, folga=1):
    fora = []
    for eixo in range(m.ndim):
        outros = tuple(i for i in range(m.ndim) if i != eixo)
        onde = np.flatnonzero(m.any(axis=outros))
        fora.append(slice(max(0, int(onde.min()) - folga),
                          min(m.shape[eixo], int(onde.max()) + 1 + folga)))
    return tuple(fora)


def mandibula_cheia(masks, grade, log=None, cru=None):
    mand = _exata(masks, CHAVE_MANDIBULA, cru)
    if not _tem(mand):
        return Construcao(CHAVE_MANDIBULA, None, u"", faltou=[
            u"Bone_Mandible: sem a mandibula nesta serie"])
    m = _bool(mand).copy()
    dentes = uniao_por_nome(masks, DENTES_DA_MANDIBULA, cru=cru, exato=True)
    com_dentes = _tem(dentes) and _bool(dentes).shape == m.shape
    if com_dentes:
        m |= _bool(dentes)
    cx = _caixa_com_folga(m)
    cheia = m.copy()
    cheia[cx] = radai_geom.preencher_buracos(m[cx], triplanar=True) | m[cx]
    ganho = _cm3(cheia & ~m, grade) if grade is not None else 0.0
    descr = DESCRICAO_DA_MANDIBULA % (
        u" com os dentes inferiores por cima (Teeth_Lower)" if com_dentes
        else u" (sem os dentes inferiores nesta serie)")
    _falar(log, u"Bone_Mandible: cheia, %s; +%.1f cm3 de furos preenchidos"
           % (u"com os dentes inferiores" if com_dentes
              else u"sem os dentes inferiores nesta serie", ganho))
    return Construcao(CHAVE_MANDIBULA, cheia, descr,
                      entrou=[CHAVE_MANDIBULA]
                      + (list(DENTES_DA_MANDIBULA) if com_dentes else []))
