# -*- coding: utf-8 -*-
"""Confere o reto da rede contra o intestino e os ossos que a base já mostrou na mesma TC.

A rede do reto aprendeu em pelves masculinas. Em mulher ela pode seguir pelo útero ou pela vagina, e numa TC
muito ruidosa pode cair fora da pelve. O bloco grosso à frente do intestino sai; o reto fora do lugar é recusado.
"""
import numpy as np
from scipy import ndimage as nd

PASSO_MM = 1.5
PAREDE_MM = 3.0
BLOCO_MM = 6.0
BLOCO_EMBAIXO_MM = 9.5
EMBAIXO_MM = 15.0
CONTATO_MM2 = 60.0
FORA_DO_LUGAR = 0.15
ALEM_DO_SACRO_MM = 10.0
OSSO = ("sacrum",) + tuple(k + "_" + lado for k in ("hip", "femur") for lado in ("left", "right"))
MUSCULO = tuple(k + "_" + lado for k in ("gluteus_maximus", "gluteus_medius", "gluteus_minimus", "iliopsoas")
                for lado in ("left", "right"))

PLANO = np.array([np.zeros((3, 3)), np.ones((3, 3)), np.zeros((3, 3))], bool)
MINIMO_ML = 0.5
ALISA_MM = 2.2
FIAPO_MM = 2.0
VIZINHOS = ("urinary_bladder", "prostate", "seminal_vesicles", "uterus", "sacrum", "coccyx", "small_bowel", "small_intestine")
NO_UTERO = "O reto da rede avançava %s mL sobre o útero. Esse pedaço saiu: confira o reto."
NO_OSSO = "O reto da rede entrava no osso. Saíram %s mL: confira o alto do reto."
RECUSADO = "O contorno do reto caiu fora do lugar nesta TC e não foi entregue. Contorne o reto à mão."
RETIRADO = ("O reto da rede avançava %s mL sobre o que está à frente do intestino, como útero, vagina ou próstata. "
            "Esse pedaço saiu: confira o reto.")
MANTIDO = ("O reto tem %s mL à frente do intestino que a base não reconhece: pode ser útero, vagina, próstata ou tumor. "
           "Confira o reto.")


def _virgula(ml):
    return ("%.1f" % ml).replace(".", ",")


def _array(m):
    return np.asarray(m.cheia() if hasattr(m, "cheia") else m, dtype=bool)


def _recorte(reto, grade, folga_mm=12.0):
    caixa = nd.find_objects(reto.astype(np.uint8))[0]
    return tuple(slice(max(0, c.start - int(np.ceil(folga_mm / sp))), c.stop + int(np.ceil(folga_mm / sp)))
                 for c, sp in zip(caixa, grade.spacing))


def _parte(m, cortes):
    """O recorte de uma máscara inteira ou compacta, sem montar o volume todo."""
    return np.asarray(m[cortes], dtype=bool)


def _junta(base, chaves, cortes, forma):
    saida = np.zeros(forma, bool)
    for chave in chaves:
        m = base(chave)
        if m is not None:
            saida |= _parte(m, cortes)
    return saida


def acaba_alto(reto, sacro, grade, alem_mm=ALEM_DO_SACRO_MM):
    """O contorno acaba onde ainda há sacro: a rede não chegou ao canal anal.

    Quando a própria TC termina ali, o corte é dela, e não serve para julgar a rede.
    """
    eixo, sobe = grade.eixo_sinal("sup")
    passo, altura = grade.spacing[eixo], reto.shape[eixo]
    com = np.flatnonzero(reto.any(tuple(e for e in range(3) if e != eixo)))
    if not com.size:
        return False
    abaixo = int(com[0] if sobe > 0 else altura - 1 - com[-1])
    n = min(abaixo + int(round(alem_mm / passo)), altura)
    if abaixo * passo < ALEM_DO_SACRO_MM or n <= 0:
        return False
    cortes = [slice(0, s) for s in reto.shape]
    cortes[eixo] = slice(0, n) if sobe > 0 else slice(altura - n, altura)
    return np.count_nonzero(_parte(sacro, tuple(cortes))) * grade.volume_voxel_mm3 / 1000 >= MINIMO_ML


def _acima_do_intestino(reto, colon, grade):
    """Os cortes acima do último em que o intestino da base aparece no reto da rede; nenhum, se ele nunca aparece."""
    eixo, sobe = grade.eixo_sinal("sup")
    no_corte = tuple(e for e in range(3) if e != eixo)
    area = np.count_nonzero(reto & colon, axis=no_corte) * grade.volume_voxel_mm3 / grade.spacing[eixo]
    com, k = np.flatnonzero(area >= CONTATO_MM2), np.arange(area.size)
    if not com.size:
        return np.zeros((1, 1, 1), bool)
    return np.expand_dims(k > com[-1] if sobe > 0 else k < com[0], no_corte)


def sem_osso(reto, base, grade, cortar=True):
    """O reto sem o que está dentro de osso, nem o que isso deixa solto. Recusa quando a rede se perdeu nesta TC.

    Quem entra no sacro acima do intestino da base já perdeu o reto: dali para cima sai tudo, e não só o osso.
    """
    from radai_rectum_jhu import SemLocalizacao
    cortes = _recorte(reto, grade, 0.0)
    local = reto[cortes]
    osso = _junta(base, OSSO, cortes, local.shape)
    fora = osso | _junta(base, MUSCULO, cortes, local.shape)
    if np.count_nonzero(local & fora) >= FORA_DO_LUGAR * np.count_nonzero(local):
        raise SemLocalizacao(RECUSADO)
    minimo = MINIMO_ML * 1000 / grade.volume_voxel_mm3
    if np.count_nonzero(local & osso) < minimo:
        return reto
    colon = _junta(base, ("colon",), cortes, local.shape)
    acima = _acima_do_intestino(local, colon, grade)
    if cortar and np.count_nonzero(local & osso & acima) >= minimo:
        osso = osso | acima
    local = local & ~osso
    pecas, n = nd.label(local, np.ones((3, 3, 3), bool))
    fica = np.bincount(pecas[colon], minlength=n + 1) > 0
    fica[int(np.bincount(pecas.ravel())[1:].argmax()) + 1] = True
    fica[0] = False
    saida = np.zeros_like(reto)
    saida[cortes] = fica[pecas]
    return saida


def _regua(m, de, para, forma):
    """A mesma máscara em outro passo, com o primeiro voxel no mesmo lugar."""
    if tuple(de) == tuple(para):
        return m
    return nd.affine_transform(m.astype(np.float32), [b / a for a, b in zip(de, para)], output_shape=forma,
                               order=1, mode="nearest") >= .5


def _bloco(reto, colon):
    """O mesmo de a_frente, em cortes de baixo para cima, de frente para trás, no passo de PASSO_MM."""
    vazio = np.zeros_like(reto)
    frente = np.zeros_like(reto)
    alturas = []
    for k in np.flatnonzero(reto.any((1, 2)) & colon.any((1, 2))):
        junto = colon[k] & (nd.distance_transform_edt(~reto[k], sampling=PASSO_MM) <= PAREDE_MM)
        if np.count_nonzero(junto) * PASSO_MM ** 2 >= CONTATO_MM2:
            alturas.append(k)
        else:

            y, x = np.nonzero(reto[k])
            junto = colon[k].copy()
            junto[:y.max() + 1] = junto[:, :x.min()] = junto[:, x.max() + 1:] = False
            if np.count_nonzero(junto) * PASSO_MM ** 2 < CONTATO_MM2:
                continue
        frente[k, :int(np.nonzero(junto)[0].mean()) + 1] = True
    if not alturas:
        return vazio
    longe = nd.distance_transform_edt(~colon, sampling=PASSO_MM)
    livre = reto & frente & (longe > PAREDE_MM / 2)
    embaixo = (np.arange(len(reto)) - alturas[0]) * PASSO_MM < EMBAIXO_MM
    raio = np.where(embaixo, BLOCO_EMBAIXO_MM, BLOCO_MM) / 2
    miolo = livre & (longe > PAREDE_MM) & (nd.distance_transform_edt(livre, sampling=PASSO_MM) >= raio[:, None, None])
    if not miolo.any():
        return vazio
    bloco = livre & (nd.distance_transform_edt(~miolo, sampling=PASSO_MM) <= BLOCO_MM / 2 + PAREDE_MM)

    pecas, n = nd.label(reto & ~bloco, np.ones((3, 3, 3), bool))
    if n > 1:
        encosta = np.bincount(pecas[longe <= PAREDE_MM], minlength=n + 1) > 0
        encosta[[0, int(np.bincount(pecas.ravel())[1:].argmax()) + 1]] = True
        bloco |= ~encosta[pecas]

    pecas, n = nd.label(reto & ~bloco & bloco.any((1, 2))[:, None, None], PLANO)
    if n:
        fica = np.bincount(pecas[(longe <= PAREDE_MM) | ~frente], minlength=n + 1) > 0
        fica[0] = True
        bloco |= ~fica[pecas]
    return bloco


def a_frente(reto, colon, grade):
    """O bloco grosso que a rede do reto pôs à frente do intestino da base.

    Só nos cortes em que esse intestino encosta no reto, e só da metade da frente dele para diante: embaixo, no canal
    anal, a base não tem intestino e o reto fica como veio.
    """
    saida = np.zeros_like(reto)
    cortes = _recorte(reto, grade)
    (eixo_z, sobe), (eixo_y, tras) = grade.eixo_sinal("sup"), grade.eixo_sinal("post")
    ordem = (eixo_z, eixo_y, 3 - eixo_z - eixo_y)
    vira = (slice(None, None, sobe), slice(None, None, tras), slice(None))
    nativos = [a.transpose(ordem)[vira] for a in (reto[cortes], _parte(colon, cortes))]
    if not nativos[1].any():
        return saida
    sp, passo = tuple(grade.spacing[e] for e in ordem), (PASSO_MM,) * 3
    forma = tuple(int(np.ceil((n - 1) * s / PASSO_MM - 1e-6)) + 1 for n, s in zip(nativos[0].shape, sp))
    bloco = _bloco(*(_regua(a, sp, passo, forma) for a in nativos))
    if bloco.any():
        bloco = _regua(bloco, passo, sp, nativos[0].shape)
        saida[cortes] = bloco[vira].transpose(np.argsort(ordem)) & reto[cortes]
    return saida


def conferir(reto, base, grade, cortar=True, utero=None):
    """(reto conferido, dados). base(chave) devolve a máscara da base ou None. Recusa com SemLocalizacao.

    utero é o que outra rede já confirmou dentro do reto, e sai sempre. Sem cortar, o bloco da frente só é avisado.
    """
    reto, dados, notas = _array(reto), {}, []
    if not reto.any():
        return reto, dados

    def ml(m):
        return np.count_nonzero(m) * grade.volume_voxel_mm3 / 1000
    sacro = base("sacrum")
    if sacro is not None and acaba_alto(reto, sacro, grade):
        from radai_rectum_jhu import SemLocalizacao
        raise SemLocalizacao(RECUSADO)
    inteiro, reto = reto, sem_osso(reto, base, grade, cortar)
    if reto is not inteiro:
        dados["no_osso_ml"] = round(ml(inteiro) - ml(reto), 1)
        notas.append(NO_OSSO % _virgula(ml(inteiro) - ml(reto)))
    if utero is not None:
        utero = reto & _array(utero)
        if ml(utero) >= MINIMO_ML:
            reto = reto & ~utero
            dados["no_utero_ml"] = round(ml(utero), 1)
            notas.append(NO_UTERO % _virgula(ml(utero)))
    colon = base("colon")
    bloco = None if colon is None or not reto.any() else a_frente(reto, colon, grade)
    if bloco is not None and ml(bloco) >= MINIMO_ML:
        dados.update(a_frente_ml=round(ml(bloco), 1), retirado=bool(cortar))
        notas.append((RETIRADO if cortar else MANTIDO) % _virgula(ml(bloco)))
        if cortar:
            reto = reto & ~bloco
    if notas:
        dados["aviso"] = " ".join(notas)
    return reto, dados


def liso(reto, base, grade, utero=None):
    """O reto conferido, alisado em três dimensões, com as pontas redondas e sem crescer para dentro do órgão vizinho nem do osso."""
    from radai_alisa3d import alisar
    reto = _array(reto)
    if not reto.any():
        return reto
    cortes = _recorte(reto, grade)
    aqui = reto[cortes]
    vizinhos = _junta(base, VIZINHOS, cortes, aqui.shape)
    if utero is not None:
        vizinhos |= _parte(utero, cortes)
    saida = np.zeros_like(reto)
    saida[cortes] = alisar(aqui, grade.spacing, vizinhos & ~aqui, None, ALISA_MM, FIAPO_MM, planas=False)
    return saida
