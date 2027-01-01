"""As drenagens da mama por lado: axila I, II com o interpeitoral, III e IV, mamária interna e a união delas.

São volumes para revisar, montados por código em volta do que redes abertas desenharam. Não existe rede treinada para eles.

O pedido: a escolha da série leva CHAVE com os lados, "left" e "right". Lado que não está ali não é calculado.

O que entra, tudo na grade da TC, [corte, linha, coluna], com o nome da estrutura e o lado do paciente (_left, _right):
  total                    ossos, pulmões, vasos do tórax, traqueia, esôfago e tireoide
  abdominal_muscles        peitoral maior, serrátil, latíssimo e trapézio
  headneck_muscles         esternocleidomastoideo e escalenos
  headneck_bones_vessels   cricoide, cartilagem tireoide, carótida e jugular internas
  musculos_ombro           os músculos de radai_axila_vizinhas.DA_ESCAPULA e DAS_DUAS, sem alisar
A mama não entra: o nível I não é limitado nem recortado por ela, a mama também não perde nada para ele, e os dois podem se sobrepor.
Tarefa que falta não derruba as outras: sai o que dá para sair, e a observação da estrutura diz o que faltou.

A série é endireitada aqui: de bruços, com os pés primeiro ou inclinada, as regras veem sempre z para a cabeça, y para a frente e x para a
direita do paciente, em 1,5 mm. Cada nível volta à grade da TC com contorno liso.
"""
import itertools
import time
import traceback

from radai_axila_mapa import FIM_I, FIM_MAMARIA, VALOR
from radai_musculos_ombro import CHAVE, lados_validos

LADOS = ("right", "left")

DO_TOTALSEGMENTATOR = ("abdominal_muscles", "headneck_muscles", "headneck_bones_vessels")
TAREFAS = ("total", *DO_TOTALSEGMENTATOR, "musculos_ombro")
_LETRA = {"right": "R", "left": "L"}
_QUAL = {"right": "direito", "left": "esquerdo"}

_NIVEL = {1: "LN_Ax_L1", 2: "LN_Ax_L2", 3: "LN_Ax_L3", 4: "LN_Ax_L4", 5: "LN_IMN"}
_UNIAO = "LNL_BREAST"
CORES = {"LN_Ax_L1": (255, 170, 60), "LN_Ax_L2": (80, 200, 120), "LN_Ax_L3": (70, 160, 255), "LN_Ax_L4": (190, 110, 255), "LN_IMN": (255, 95, 150), _UNIAO: (0, 210, 210)}
_CHAVES = {f"{base}_{letra}": (n, lado) for lado, letra in _LETRA.items() for n, base in (*_NIVEL.items(), (0, _UNIAO))}

ORIGEM = "drenagens_mama"
PASSO_MM = 1.5
PRAZO_DOS_VASOS_S = 60
ABAIXO_MM, ACIMA_MM, PESCOCO_MM, ALEM_DO_MEIO_MM = 40.0, 40.0, 70.0, 70.0

CORTES_DE_REFERENCIA, MINUTOS_POR_LADO = 130, 3

VOLUME_ML = {1: (3.0, 260.0), 2: (3.0, 200.0), 3: (1.0, 90.0), 4: (2.0, 140.0), 5: (1.0, 60.0)}
DENTRO_DE_OSSO_OU_PULMAO = .1

LIMITES = {
    1: "Nivel I da axila. Na frente, a face de tras do peitoral maior, com ou sem a mama contornada: pode se sobrepor a ela; atras, ate 32 mm da ponta do peitoral maior, "
       "com 4 mm de folga do musculo; por dentro, a borda lateral do peitoral menor e um arco fora dos intercostais; por fora, um arco da ponta do peitoral maior. "
       "Em cima, onde a arteria sai para o braco, uns 2 cm abaixo do coracoide. Embaixo, "
       + ("onde o peitoral menor acaba; os atlas param na quarta costela." if FIM_I == "menor" else "a quarta costela."),
    2: "Nivel II da axila, com o interpeitoral dentro: da borda lateral a borda medial do peitoral menor, atras do peitoral maior, ate um arco fora dos "
       "intercostais e ate 9 mm atras do eixo da arteria. Em cima, 9 mm abaixo da ponta do coracoide. Embaixo, onde o peitoral menor acaba.",
    3: "Nivel III da axila: da borda medial do peitoral menor ate o nivel IV, atras do peitoral maior, fora dos intercostais, ate 2,5 mm atras do eixo da arteria. Em cima, 9 mm "
       "abaixo da ponta do coracoide. Embaixo, 4,5 mm abaixo da clavicula.",
    4: "Nivel IV, supraclavicular: do corte acima do esterno ao corte em que a cricoide aparece. Por dentro, a borda medial da carotida comum, ou a da "
       "jugular onde ela passa por dentro; na frente, a clavicula e o esternocleidomastoideo; atras, a pleura e os escalenos. A carotida fica dentro; o atlas ESTRO a deixa fora.",
    5: "Mamaria interna: 5 mm em volta dos vasos, ao lado do esterno, com a pleura atras e a cartilagem na frente. Em cima, o ultimo corte com esterno. "
       "Embaixo, " + ("a borda de cima da quinta cartilagem; os atlas param na quarta." if FIM_MAMARIA == "quinta" else "a borda de cima da quarta cartilagem."),
    0: "Uniao das drenagens deste lado: axila I, II com o interpeitoral, III e IV, e mamaria interna.",
}
COMO = "Montado por codigo em volta de redes abertas; nao ha rede treinada para este nivel."
RASCUNHO = "Rascunho para revisao medica."
LIMITE_DA_DESCRICAO = 1000
SEM_OMBRO = "A rede de músculos do ombro faltou: a parede de trás do nível I foi estimada. Conferir atrás."
SEM_POSICAO = "A anatomia não combina com a posição declarada na série. Confira o decúbito no cabeçalho da TC."
SEM_CAMPO = "O tórax alto deste lado não está nesta TC."


def normalizar(pedido):
    """Os lados pedidos, na ordem da tela. Aceita lista, texto ou {lado: liga}."""
    if not pedido:
        return ()
    if isinstance(pedido, dict):
        pedido = [k for k, liga in pedido.items() if liga]
    elif isinstance(pedido, str):
        pedido = pedido.replace(";", ",").split(",")
    pedidos = {str(p).strip().lower() for p in pedido}
    return tuple(lado for lado in LADOS if lado in pedidos)


def entregas(lados):
    """Os nomes que saem no RTSTRUCT, na ordem da tela: a união de cada lado e os níveis dele."""
    return [f"{base}_{_LETRA[lado]}_ai" for lado in normalizar(lados) for base in (_UNIAO, *_NIVEL.values())]


def chaves(lados=LADOS):
    return tuple(nome[:-3] for nome in entregas(lados))


ETIQUETAS = {"drenagens_mama_direita": "Drenagens da mama direita", "drenagens_mama_esquerda": "Drenagens da mama esquerda",
             "drenagens_mama": "Drenagens das duas mamas"}


def protocolos_pedidos(protocolos, pedido):
    """Os códigos dos protocolos com o das drenagens no fim, para a fila e o recibo dizerem o que foi pedido."""
    protocolos = list(protocolos or ())
    lados = lados_validos(protocolos, normalizar(pedido))
    if not lados:
        return protocolos
    return protocolos + ["drenagens_mama" if len(lados) == 2 else "drenagens_mama_direita" if lados[0] == "right" else "drenagens_mama_esquerda"]


def pedidas_no_protocolo(protocolo):
    """As drenagens que um protocolo da estação lista, sozinhas ou dentro de uma união."""
    if not protocolo or protocolo.get("modalidade") != "CT":
        return frozenset()
    from radai_sets import _itens_do_protocolo
    return frozenset(n[:-3] for n in _itens_do_protocolo(protocolo) if n.endswith("_ai") and n[:-3] in _CHAVES)


def minutos_a_mais(lados, device="auto"):
    """{placa: minutos} que as drenagens somam à série: as redes que só elas pedem e a montagem. Estimativa, na mesma régua das outras tarefas."""
    from radai_batch import custo_das_tasks_3d
    from radai_musculos_ombro import tempo_previsto
    return {onde: round(m + tempo_previsto(CORTES_DE_REFERENCIA, "cuda" if onde == "gpu" else "cpu") / 60 + MINUTOS_POR_LADO * len(normalizar(lados)))
            for onde, m in custo_das_tasks_3d(DO_TOTALSEGMENTATOR, device)["minutos"].items()}


def lados_do_protocolo(protocolo):
    com = {_CHAVES[c][1] for c in pedidas_no_protocolo(protocolo)}
    return tuple(lado for lado in LADOS if lado in com)


def e_volume(chave):
    """Se a estrutura é uma drenagem daqui. O DICOM a grava como CONTROL, igual às da pelve."""
    return chave in _CHAVES


def cor(chave):
    return CORES[chave.rsplit("_", 1)[0]]


def _sem_acento(texto):
    import unicodedata
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")


def pode_sobrepor(chave):
    """Os prefixos com que esta drenagem divide volume de propósito: a conferência de sobreposição não os acusa."""
    return {0: ("LN_Ax_", "LN_IMN_", "breast"), 1: ("breast",)}.get(_CHAVES.get(chave, (None,))[0], ())


def descricao(chave, avisos=()):
    """O texto da estrutura no RTSTRUCT, sem acento e dentro do limite do DICOM. O que conferir vem antes dos limites usados."""
    n, _lado = _CHAVES[chave]
    fixo = f"{COMO} {RASCUNHO}"
    partes, cabe = [LIMITES[n]], LIMITE_DA_DESCRICAO - len(LIMITES[n]) - len(fixo) - 2
    for aviso in dict.fromkeys(_sem_acento(a).strip() for a in avisos if a):
        if len(aviso) + 1 <= cabe:
            partes.insert(-1, aviso)
            cabe -= len(aviso) + 1
    return " ".join([*partes, fixo])


def nome_da_descricao(texto):
    """O nome de fábrica de um nível, ou nada, quando a clínica escolheu outro nome para ele: a descrição diz os limites, não o nome."""
    texto = str(texto or "").strip()
    return next((nome for n, nome in (*_NIVEL.items(), (0, _UNIAO)) if texto.endswith(f"{LIMITES[n]} {COMO} {RASCUNHO}")), None)




def _tarefa(cruas, nome):
    if nome == "total":
        from radai_output import cruas_da_base
        return cruas_da_base(cruas)
    return (cruas or {}).get(nome)


def _rotulos(redes, forma):
    """Um mapa só, na grade da TC, com os valores de radai_axila_mapa. redes: [(tarefa, nomes)]; o que já tem dono não muda."""
    import numpy as np
    from engine import MascaraCompacta
    mapa = np.zeros(forma, np.uint8)
    for rede, nomes in redes:
        for nome in nomes if rede is not None and len(rede) else ():
            de = "small_intestine" if nome == "small_bowel" and nome not in rede else nome
            if de not in rede:
                continue
            m = rede.compacta(de) if hasattr(rede, "compacta") else MascaraCompacta.de(rede[de])
            if tuple(m.shape) != tuple(forma):
                raise ValueError("Máscara em grade diferente da TC.")
            if m.caixa is not None:
                onde = mapa[m.caixa]
                onde[np.asarray(m._sub, bool) & (onde == 0)] = VALOR[nome]
    return mapa


def grade(ref):
    """A TC inteira em 1,5 mm nos eixos do paciente, como imagem vazia: x para a esquerda, y para trás, z para a cabeça."""
    import numpy as np
    import SimpleITK as sitk
    if ref.GetDimension() != 3 or ref.GetNumberOfComponentsPerPixel() != 1:
        raise ValueError("É necessária uma TC tridimensional.")
    cantos = np.array([ref.TransformIndexToPhysicalPoint(p) for p in itertools.product(*[(0, n - 1) for n in ref.GetSize()])])

    inicio = cantos.min(0) + 1e-4

    tamanho = np.ceil((cantos.max(0) - inicio) / PASSO_MM - 1e-3).astype(int) + 1
    if (tamanho < 16).any() or tamanho.prod() > 200_000_000:
        raise ValueError("Campo incompatível com as drenagens da mama.")
    img = sitk.Image([1, 1, 1], sitk.sitkUInt8)
    img.SetOrigin(inicio.tolist())
    img.SetSpacing((PASSO_MM,) * 3)
    return img, [int(n) for n in tamanho]


def _levar(m, ref, base, tamanho, canto=(0, 0, 0), tipo=None, fora=0):
    """Rótulos (ou a TC, com tipo) na grade de trabalho, no recorte que começa em canto. Tudo em x, y, z do SimpleITK."""
    import SimpleITK as sitk
    if tipo is None:
        img = sitk.GetImageFromArray(m)
        img.CopyInformation(ref)
        modo, tipo = sitk.sitkNearestNeighbor, sitk.sitkUInt8
    else:
        img, modo = m, sitk.sitkLinear
    r = sitk.Resample(img, [int(n) for n in tamanho], sitk.Transform(), modo, base.TransformIndexToPhysicalPoint([int(c) for c in canto]),
                      base.GetSpacing(), base.GetDirection(), fora, tipo)
    return sitk.GetArrayFromImage(r)


def conferir_posicao(mapa):
    """Recusa a TC cujo cabeçalho contradiz a anatomia: frente, trás e lado sairiam trocados. mapa em x para a esquerda e y para trás."""
    import numpy as np
    from scipy import ndimage as ndi

    caixas = ndi.find_objects(mapa)

    def meio(nome, eixo):
        cx = caixas[VALOR[nome] - 1] if VALOR[nome] <= len(caixas) else None
        if cx is None:
            return np.nan
        soma = (mapa[cx] == VALOR[nome]).sum(tuple(i for i in range(3) if i != eixo), dtype=np.int64)
        return float(np.average(np.arange(len(soma)) + cx[eixo].start, weights=soma))
    vertebras = [n for n in VALOR if n.startswith("vertebrae_T")]
    coluna = [meio(n, 1) for n in vertebras]

    trocado = meio("sternum", 1) > np.nanmean(coluna) if np.isfinite(coluna).any() else False
    trocado |= any(meio(n + "_left", 2) < meio(n + "_right", 2) for n in ("clavicula", "scapula", "humerus"))
    altos = [(meio("vertebrae_T%d" % n, 0), n) for n in range(1, 13)]
    altos = [n for z, n in sorted((z, n) for z, n in altos if np.isfinite(z))]
    trocado |= len(altos) > 1 and altos[0] < altos[-1]
    if trocado:
        raise ValueError(SEM_POSICAO)
    return caixas


def recorte(caixas, forma, lado):
    """Onde trabalhar para um lado, em [z, y, x] da grade de trabalho: do pescoço de baixo ao quinto arco costal. None sem o tórax alto no campo."""
    def lim(nomes, eixo):
        v = [caixas[VALOR[n] - 1][eixo] for n in nomes if VALOR[n] <= len(caixas) and caixas[VALOR[n] - 1] is not None]
        return (min(s.start for s in v), max(s.stop for s in v)) if v else None
    mm = lambda x: int(round(x / PASSO_MM))
    clavicula, costelas = lim([f"clavicula_{lado}"], 0), lim([f"rib_{lado}_{n}" for n in range(1, 7)], 0)
    ossos = [f"clavicula_{lado}", f"scapula_{lado}", f"humerus_{lado}", *(f"rib_{lado}_{n}" for n in range(1, 11))]
    if clavicula is None or costelas is None:
        return None
    cricoide = lim(["cricoid_cartilage"], 0)
    alto = max(clavicula[1] + mm(PESCOCO_MM), cricoide[1] if cricoide else 0) + mm(ACIMA_MM)
    vasos = lim([n for n in VALOR if n.startswith(("subclavian", "brachiocephalic", "common_carotid"))], 0)
    baixo = min([costelas[0] - mm(ABAIXO_MM)] + ([vasos[0] - mm(60) - 1] if vasos else []))
    meio = [lim([n], 2) for n in ("sternum", *("vertebrae_T%d" % n for n in range(1, 7)))]
    meio = [sum(m) / 2 for m in meio if m]
    lateral = lim(ossos, 2)
    if not meio:
        return None
    meio = sum(meio) / len(meio)

    x = (0 if lado == "right" else int(meio) - mm(ALEM_DO_MEIO_MM), int(meio) + mm(ALEM_DO_MEIO_MM) if lado == "right" else forma[2])
    x = (max(x[0], lateral[0] - mm(60)), x[1]) if lado == "right" else (x[0], min(x[1], lateral[1] + mm(60)))
    corta = lambda a, b, n: slice(max(0, int(a)), min(n, int(b)))
    return corta(baixo, alto, forma[0]), slice(0, forma[1]), corta(*x, forma[2])


def lado_pelo_plano(rede, mapa, avisos):
    """O lado dos músculos do tronco é o do plano mediano, e não o que a rede disse. rede e mapa em [z, y, x], com x para a direita; mapa: a base inteira."""
    import numpy as np
    x = {}
    for n in ("clavicula_left", "clavicula_right", "sternum"):
        soma = (mapa == VALOR[n]).sum((0, 1), dtype=np.int64)
        if soma.any():
            x[n] = float(np.average(np.arange(len(soma)), weights=soma))
    if len(x) < 3 or abs((x["clavicula_left"] + x["clavicula_right"]) / 2 - x["sternum"]) * PASSO_MM > 25:
        avisos.append(("Tronco rodado ou cortado: o lado dos músculos veio da rede. Conferir perto da linha média.", (1, 2, 3)))
        return None
    meio = int(round(((x["clavicula_left"] + x["clavicula_right"]) / 2 + x["sternum"]) / 2))
    for nome in ("pectoralis_major", "serratus_anterior", "latissimus_dorsi", "trapezius"):
        d, e = VALOR[nome + "_right"], VALOR[nome + "_left"]
        rede[:, :, meio:][rede[:, :, meio:] == e] = d
        rede[:, :, :meio][rede[:, :, :meio] == d] = e
    return meio




def niveis_do_lado(hu, mapa, rede, ombro, lado, notas, prazo_dos_vasos_s=PRAZO_DOS_VASOS_S, dizer=lambda _t: None, marcar=lambda _n: None):
    """{1 a 5: máscara} de um lado, em 1,5 mm, com z para a cabeça, y para a frente e x para a direita. mapa é alterado no lugar."""
    import numpy as np
    from radai_axila_niveis import um_lado
    from radai_axila_vizinhas import acabar
    from radai_geom import Grade
    sp = np.full(3, PASSO_MM)

    def tentar(nome, conta, sem):
        """Uma vizinha que não se acaba fica como a rede a deu, e o nível que depende dela diz."""
        try:
            return conta()
        except Exception as erro:
            notas.setdefault("vizinhas", []).append(nome)
            notas.setdefault("falhas", []).append(traceback.format_exc(limit=4))
            dizer("%s sem acabamento (%s)" % (nome, type(erro).__name__))
            return sem

    def ouvir(texto):
        if "prazo do refinamento" in texto:
            notas.setdefault("vizinhas", []).append("vasos")
        dizer(texto)
    # GUARDA: a laringe entra depois das vizinhas. Antes delas, a parede da traqueia não a cobre, e o alto do nível IV muda de corte.
    laringe = np.where(np.isin(mapa, [VALOR["cricoid_cartilage"], VALOR["thyroid_cartilage"]]), mapa, 0).astype(np.uint8)
    mapa[laringe > 0] = 0
    acabar(hu, mapa, rede, ombro, sp, Grade((PASSO_MM,) * 3, ("sup", "ant", "dir")), lados=(lado,), com_mamas=False, prazo_dos_vasos_s=prazo_dos_vasos_s, dizer=ouvir, marcar=marcar, tentar=tentar)
    livre = mapa == 0
    mapa[livre] = laringe[livre]
    niveis = um_lado(hu, mapa, sp, lado, notas=notas)
    marcar("niveis")
    return niveis


def conferir(niveis, mapa, lado, avisos):
    """Tira o nível que caiu onde não podia: do outro lado da linha média, dentro de osso e pulmão, ou grande demais para ser ele."""
    import numpy as np
    esterno = np.flatnonzero((mapa == VALOR["sternum"]).any((0, 1)))
    coluna = np.flatnonzero(np.isin(mapa, [v for n, v in VALOR.items() if n.startswith("vertebrae_T")]).any((0, 1)))
    meio = np.mean([(k[0] + k[-1]) / 2 for k in (esterno, coluna) if len(k)] or [np.nan])
    proibido = np.isin(mapa, [v for n, v in VALOR.items() if n.startswith(("lung_", "rib_", "scapula", "humerus", "clavicula", "vertebrae", "sternum", "heart"))])
    fica, sentido = {}, 1 if lado == "right" else -1
    for n, m in sorted(niveis.items()):
        ml = float(m.sum()) * PASSO_MM ** 3 / 1000
        if not ml:
            continue
        nome, (menor, maior) = _NIVEL[n], VOLUME_ML[n]
        x = float(np.average(np.arange(m.shape[2]), weights=m.sum((0, 1))))
        motivo = ("ficou grande demais (%.0f mL)" % ml if ml > maior else
                  "caiu do outro lado da linha media" if (x - meio) * sentido * PASSO_MM < 0 else
                  "caiu sobre osso ou pulmão" if (m & proibido).sum() > DENTRO_DE_OSSO_OU_PULMAO * m.sum() else "")
        if motivo:
            avisos.setdefault(n, []).append(f"{nome} do lado {_QUAL[lado]}: {motivo} e não foi entregue.")
            continue
        if ml < menor:
            avisos.setdefault(n, []).append("Volume pequeno (%.1f mL): conferir se o nível está inteiro." % ml)
        fica[n] = m
    return fica


def sem_coracoide(mapa, lado, comeca, altura):
    """O que falta para achar o coracoide: a escápula deste lado, ou os cortes de cima quando a TC acaba junto do que parece ser ele."""
    import numpy as np
    from radai_axila_vizinhas import coracoide
    escapula = mapa[:, :, ::1 if lado == "right" else -1] == VALOR[f"scapula_{lado}"]
    z = np.flatnonzero(escapula.any((1, 2)))
    if len(z) < 4:
        return "A escápula deste lado não está na TC"
    cortado = z[-1] + comeca >= altura - 3 and (altura - comeca) * PASSO_MM - coracoide(escapula, (PASSO_MM,) * 3)[0] < 14
    return "A TC acaba antes do coracoide" if cortado else ""


def ombro_cortado(hu, mapa, lado):
    """Se o campo da TC passa por dentro do ombro: osso a menos de 4 mm do que não é corpo."""
    import numpy as np
    from scipy import ndimage as ndi
    osso = np.isin(mapa, [VALOR[f"{n}_{lado}"] for n in ("scapula", "humerus", "clavicula")])
    k = [np.flatnonzero(osso.any(tuple(i for i in range(3) if i != e))) for e in (1, 2)]
    if not len(k[0]):
        return True

    j = (slice(None), *(slice(max(0, int(q[0]) - 4), int(q[-1]) + 5) for q in k))
    osso = np.pad(osso[j], ((0, 0), (4, 4), (4, 4)))
    vazio = np.pad((hu[j] < -900) & ~np.isin(mapa[j], [v for n, v in VALOR.items() if n.startswith("lung_")]), ((0, 0), (4, 4), (4, 4)), constant_values=True)
    disco = np.hypot(*np.mgrid[-2:3, -2:3]) <= 2.6
    return int((ndi.binary_dilation(osso, disco[None]) & vazio).sum()) > 60


def ha_implante(hu, mapa, lado):
    """Se há metal solto ou um bloco liso com mais de 3 cm de grossura na frente das costelas. Tudo com y para a frente e x para a direita."""
    import numpy as np
    from scipy import ndimage as ndi
    esterno = np.argwhere(mapa == VALOR["sternum"])
    pulmao = np.flatnonzero(np.isin(mapa, [v for n, v in VALOR.items() if n.startswith("lung_")]).any((0, 2)))
    if not len(esterno):
        return False
    y = int(pulmao[-1] + pulmao[0]) // 2 if len(pulmao) else int(esterno[:, 1].min()) - 30

    ombro = np.flatnonzero((mapa == VALOR[f"scapula_{lado}"]).any((0, 1)))
    meio, fim = int(esterno[:, 2].mean()), int(np.percentile(ombro, 50)) if len(ombro) else None
    x = slice(meio, fim) if lado == "right" else slice(fim or 0, meio + 1)
    j = np.s_[max(0, int(esterno[:, 0].min()) - 10):int(esterno[:, 0].max()) + 1, max(0, y):, x]
    h, livre = hu[j], mapa[j] == 0
    metal, n = ndi.label((h > 2200) & livre)
    if n:

        perto = ndi.binary_dilation((h < -700) | (mapa[j] == VALOR["sternum"]), iterations=5)
        soltos = np.setdiff1d(np.arange(1, n + 1), metal[perto])
        if len(soltos) and int(np.bincount(metal.ravel())[soltos].max()) >= 30:
            return True

    k = np.s_[::2, ::2, ::2]
    h, passo = np.clip(ndi.uniform_filter(h.astype(np.float32), 2)[k], -200, 400), 2 * PASSO_MM
    media = ndi.gaussian_filter(h, .8)
    desvio = np.sqrt(np.maximum(ndi.gaussian_filter(h * h, .8) - media * media, 0))
    liso = np.pad((media > -20) & (media < 350) & (desvio < 45) & livre[k], 1)
    return bool((ndi.distance_transform_edt(liso, sampling=passo) > 15).sum() * (passo / 10) ** 3 > .5)


def sem_pulmao(org, lado):
    import numpy as np
    conta = np.bincount(org.ravel(), minlength=256)
    v = {q: sum(int(conta[k]) for n, k in VALOR.items() if n.startswith("lung_") and n.endswith(q)) for q in LADOS}
    return v[lado] < .2 * max(v.values())




def processar(ref, cruas, lados, log=None, cancelar=lambda: False, python=None):
    """As drenagens dos lados pedidos: ({chave: máscara com o contorno pronto}, ficha).

    ficha: "faltou" {chave: motivo}, "avisos" {chave: [texto]}, "tempos" [(etapa, segundos)] e "sem_ombro".
    Lado ou nível que falha não leva os outros.
    """
    import numpy as np
    import SimpleITK as sitk
    lados = normalizar(lados)
    dizer = log or (lambda _t: None)
    ficha = dict(lados=list(lados), faltou={}, avisos={}, tempos=[], sem_ombro=False)
    saida, desde = {}, [time.monotonic()]

    def marcar(nome):
        agora = time.monotonic()
        ficha["tempos"].append(("drenagens da mama, " + nome, round(agora - desde[0], 1)))
        desde[0] = agora
        if cancelar():
            import engine
            raise engine.Cancelado()

    def faltar(quais, motivo):
        for chave in quais:
            ficha["faltou"].setdefault(chave, motivo)
    if not lados:
        return saida, ficha
    base = _tarefa(cruas, "total")
    if base is None:
        faltar(chaves(lados), "A anatomia do TotalSegmentator faltou nesta TC.")
        return saida, ficha
    from radai_axila_mapa import EXTRAS, TOTAL
    from radai_axila_vizinhas import DA_ESCAPULA, DAS_DUAS
    dos_lados = lambda nomes: [f"{n}_{l}" for n in nomes for l in ("right", "left")]
    forma = ref.GetSize()[::-1]
    ombro = _tarefa(cruas, "musculos_ombro")
    tronco, musculos, vasos = (_tarefa(cruas, t) for t in ("abdominal_muscles", "headneck_muscles", "headneck_bones_vessels"))

    gerais = []
    for rede, texto, quais in ((tronco, "A rede dos músculos do tronco faltou, e sem o peitoral maior este nível não se forma.", (1, 2, 3)),
                               (musculos, "A rede dos músculos do pescoço faltou: conferir junto dos escalenos.", (4,)),
                               (vasos, "A rede da cricoide e dos vasos do pescoço faltou: conferir o limite de cima.", (4,))):
        if rede is None or not len(rede):
            gerais.append((texto, quais))
    if ombro is None or not len(ombro):
        ficha["sem_ombro"], ombro = True, None
    base_da_tc = _rotulos([(base, TOTAL)], forma)
    inteira, tamanho = grade(ref)
    org = _levar(base_da_tc, ref, inteira, tamanho)
    try:
        caixas = conferir_posicao(org)
    except ValueError as erro:
        faltar(chaves(lados), str(erro))
        return saida, ficha
    recortes = {lado: recorte(caixas, org.shape, lado) for lado in lados}
    for lado in [l for l in lados if recortes[l] is None]:
        faltar(chaves((lado,)), SEM_CAMPO)
    lados = [l for l in lados if recortes[l] is not None]
    if not lados:
        return saida, ficha
    for texto, _quais in gerais:
        dizer("Drenagens da mama: " + texto)

    da_rede = _rotulos([(tronco, dos_lados(("pectoralis_major", "serratus_anterior", "latissimus_dorsi", "trapezius"))),
                        (musculos, dos_lados(("sternocleidomastoid", "anterior_scalene", "middle_scalene", "posterior_scalene"))),
                        (vasos, ["cricoid_cartilage", "thyroid_cartilage", *dos_lados(("internal_carotid_artery", "internal_jugular_vein"))])], forma)
    do_ombro = None if ombro is None else _rotulos([(ombro, dos_lados(DA_ESCAPULA + DAS_DUAS))], forma)
    levar = lambda m: _levar(m, ref, inteira, tamanho)
    rede = levar(da_rede)

    vira = np.s_[:, ::-1, ::-1]
    lado_pelo_plano(rede[vira], org[vira], gerais)
    laringe = np.isin(rede, [VALOR[n] for n in ("cricoid_cartilage", "thyroid_cartilage")])
    org[laringe & (org == 0)] = rede[laringe & (org == 0)]
    del da_rede, laringe
    ombro = None if do_ombro is None else levar(do_ombro)
    del do_ombro
    marcar("preparo")
    for lado in lados:
        try:
            prontas = _um_lado(ref, inteira, org, rede, ombro, base_da_tc, recortes[lado], lado, gerais, ficha, dizer, marcar)
        except (KeyboardInterrupt, SystemExit):
            raise
        except Exception as erro:
            import engine
            if isinstance(erro, engine.Cancelado):
                raise
            faltar(chaves((lado,)), "A montagem falhou neste lado (%s)." % type(erro).__name__)
            for linha in traceback.format_exc(limit=5).splitlines():
                dizer("   " + linha)
            continue
        saida.update(prontas)
    return saida, ficha


def _um_lado(ref, inteira, org, rede, ombro, base_da_tc, cx, lado, gerais, ficha, dizer, marcar):
    import numpy as np
    import SimpleITK as sitk
    letra, vira = _LETRA[lado], np.s_[:, ::-1, ::-1]
    mapa = np.ascontiguousarray(org[cx][vira])
    antes = mapa.copy()
    corta = lambda m: None if m is None else np.ascontiguousarray(m[cx][vira])
    canto, tamanho = [c.start for c in cx][::-1], org[cx].shape[::-1]
    hu = np.ascontiguousarray(_levar(ref, ref, inteira, tamanho, canto, tipo=sitk.sitkInt16, fora=-1024)[vira])
    notas = {}
    niveis = niveis_do_lado(hu, mapa, corta(rede), corta(ombro), lado, notas, dizer=lambda t: dizer("Drenagens da mama, lado %s: %s" % (_QUAL[lado], t)),
                            marcar=lambda n: marcar(f"{n} {letra}"))
    avisos = {}
    niveis = conferir(niveis, antes, lado, avisos)
    falta = sem_coracoide(antes, lado, cx[0].start, org.shape[0])
    if falta:

        for n in (2, 3):
            niveis.pop(n, None)
            avisos.setdefault(n, []).insert(0, falta + ", e este nível depende dele.")
        avisos.setdefault(1, []).insert(0, falta + ": conferir o limite de cima.")
    for n in _NIVEL:

        avisos.setdefault(n, []).extend(_do_nivel(notas.get("avisos", ()), n))
        avisos[n] += [f"{t[0].upper()}{t[1:]} sem acabamento: conferir ali." for t in notas.get("vizinhas", ()) if n in _USA[t]] + [t for t, quais in gerais if n in quais]
        if n in niveis:
            z = np.flatnonzero(niveis[n].any((1, 2))) + cx[0].start
            if z[0] <= 1 or z[-1] >= org.shape[0] - 2:
                avisos[n].insert(0, "Incompleta: a TC acaba dentro deste nível.")
    motivos = {n: (avisos[n] or ["O nível não se formou nesta TC."])[0] for n in _NIVEL}
    do_lado = []
    if ombro_cortado(hu, antes, lado):
        do_lado.append(("O ombro está cortado pelo campo da TC: conferir a parte de fora.", (1, 2)))
    murcho = sem_pulmao(org, lado)
    if not murcho and ha_implante(hu, antes if rede is None else np.where(antes == 0, corta(rede), antes), lado):
        do_lado.append(("Há metal ou um bloco grosso na frente das costelas, como prótese ou expansor: conferir junto dos peitorais.", (1, 2, 3)))
    if murcho:
        do_lado.append(("O pulmão deste lado quase não aparece: conferir junto da parede do tórax.", (1, 2, 5)))
    if ficha["sem_ombro"]:
        do_lado.append((SEM_OMBRO, (1, 2, 3)))
    for texto, quais in do_lado:
        for n in quais:
            avisos[n].insert(0, texto)
    for texto in notas.get("falhas", ()):
        for linha in texto.splitlines():
            dizer("   " + linha)
    cadeias = np.zeros(mapa.shape, np.uint8)
    for n, m in sorted(niveis.items()):
        cadeias[m & (cadeias == 0)] = n
    for n, base in _NIVEL.items():
        if n not in niveis:
            ficha["faltou"][f"{base}_{letra}"] = motivos[n]
    tem = set(np.unique(cadeias).tolist()) - {0}
    if not tem:
        ficha["faltou"][f"{_UNIAO}_{letra}"] = "Nenhum nível se formou deste lado."
        marcar("contorno " + letra)
        return {}
    saida = contornar(ref, inteira, canto, cadeias[vira], org[cx], base_da_tc, letra)
    if sum(chave != f"{_UNIAO}_{letra}" for chave in saida) < 2:

        saida.pop(f"{_UNIAO}_{letra}", None)
        ficha["faltou"][f"{_UNIAO}_{letra}"] = "Só um nível se formou deste lado."
    faltam = [_NIVEL[n] for n in _NIVEL if f"{_NIVEL[n]}_{letra}" not in saida]
    for chave in saida:
        n = _CHAVES[chave][0]
        ficha["avisos"][chave] = avisos[n] if n else ([f"Incompleta: sem {', '.join(faltam)}."] if faltam else []) + [texto for texto, _quais in do_lado[::-1]]
    marcar("contorno " + letra)
    return saida



_USA = {"peitoral maior": (1, 2, 3), "peitoral menor": (1, 2, 3), "vasos": (1, 2, 3, 4), "esôfago": (4,)}
_DO_AVISO = {1: ("Nível I ", "Níveis I a III", "Axila "), 2: ("Nível II ", "Níveis I a III", "Níveis II e III", "Axila "), 3: ("Nível III ", "Níveis I a III", "Níveis II e III", "Axila "),
             4: ("Nível IV",), 5: ("Mamária interna",)}


def _do_nivel(avisos, n):
    return [a for a in avisos if a.startswith(_DO_AVISO[n])]


# GUARDA: a cartilagem costal não entra. A rede a marca por cima dos vasos da mamária, e cortar por ela tira um quinto do nível.
OSSOS = ("sternum", *(n for n in VALOR if n.startswith(("rib_", "clavicula", "scapula", "humerus", "vertebrae"))))
VISCERAS = ("trachea", *(n for n in VALOR if n.startswith("lung_")))


def contornar(ref, inteira, canto, cadeias, org, base_da_tc, letra):
    """{chave: máscara na grade da TC, com os anéis prontos}. A união é a soma exata dos níveis, e a divisa entre dois deles é uma linha só."""
    import numpy as np
    import SimpleITK as sitk
    from engine import MascaraCompacta
    from radai_lung_vasos import empacotar
    import radai_pelve_contorno as contorno
    cheio = np.nonzero(cadeias)
    fatias = tuple(slice(max(0, int(k.min()) - 12), int(k.max()) + 13) for k in cheio)
    cadeias, org = np.ascontiguousarray(cadeias[fatias]), org[fatias]
    caixa = sitk.GetImageFromArray(cadeias)
    caixa.SetSpacing(inteira.GetSpacing())
    caixa.SetOrigin(inteira.TransformIndexToPhysicalPoint([int(c + f.start) for c, f in zip(canto, fatias[::-1])]))
    na_tc = sitk.GetArrayFromImage(sitk.Resample(caixa, ref, sitk.Transform(), sitk.sitkNearestNeighbor, 0, sitk.sitkUInt8))
    tabela = np.zeros(256, np.uint8)
    tabela[[VALOR[n] for n in VISCERAS]], tabela[[VALOR[n] for n in OSSOS]] = contorno.VISCERA, contorno.OSSO
    na_tc[tabela[base_da_tc] > 0] = 0
    if not na_tc.any():
        return {}
    desenho = contorno.Desenho(cadeias, caixa, na_tc, ref, tabela[org], tabela[base_da_tc])
    mapa = desenho.mapa()
    pedidos = {f"{_UNIAO}_{letra}": contorno.TODAS, **{f"{base}_{letra}": (n,) for n, base in _NIVEL.items()}}
    saida = {}
    for chave, aneis in desenho.aneis(pedidos).items():
        n = _CHAVES[chave][0]
        m = MascaraCompacta.de(mapa == n if n else mapa > 0)
        if m.caixa is None or not aneis:
            continue
        m.aneis = empacotar(aneis)
        saida[chave] = m
    return saida


def pendencia(ficha, oar_fora=()):
    """O que a tela mostra como incompleto na série: os níveis que faltaram e a rede do ombro que não veio. None quando saiu tudo."""
    faltam = [f"{k}_ai" for k in ficha["faltou"] if k not in set(oar_fora or ())]
    if not faltam and not ficha["sem_ombro"]:
        return None

    marcados = [f"LN_Ax_L1_{_LETRA[lado]}_ai (conferir)" for lado in ficha["lados"]
                if ficha["sem_ombro"] and f"LN_Ax_L1_{_LETRA[lado]}" not in set(oar_fora or ())]
    textos = (["Revisar estruturas ausentes: " + ", ".join(faltam) + "."] if faltam else []) + ([SEM_OMBRO] if ficha["sem_ombro"] else [])
    return {"task": ORIGEM, "classe": "parcial", "estruturas": faltam + [m for m in marcados if m[:-11] not in faltam], "erro": " ".join(textos)}


def juntar(extras, prontas, ficha):
    """Os níveis no mesmo dicionário de alvos em que as drenagens da pelve viajam até a entrega."""
    resultado = dict(extras or {})
    for campo in ("alvos", "origem", "observacoes"):
        resultado[campo] = dict(resultado.get(campo) or {})
    for chave, m in prontas.items():
        resultado["alvos"][chave] = m
        resultado["origem"][chave] = ORIGEM
        resultado["observacoes"][chave] = descricao(chave, ficha["avisos"].get(chave, ()))
    resultado[ORIGEM] = tuple(prontas)
    return resultado
