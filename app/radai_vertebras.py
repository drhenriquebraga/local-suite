"""Protocolo de coluna: cada vértebra do campo numa ROI própria.

As marcadas como alvo saem em tons de vermelho; as demais, em dois tons de osso
que se alternam. No protocolo próprio, só as marcadas saem. Os grupos Vertebrae_C, Vertebrae_T e Vertebrae_L ficam de fora,
porque repetiriam as vértebras já entregues. O sacro é uma peça só.

A marcada pode sair inteira, que é o padrão, ou só com o corpo: o pedido a grava
como T10:corpo, e a ROI vira VB_T10, sem os elementos posteriores.
"""
PROTOCOLOS = frozenset(("coluna", "coluna_rm"))
REGIOES = (("C", 7), ("T", 12), ("L", 5))
SACRO = "S"
GRUPOS = frozenset(("vertebrae_cervical", "vertebrae_thoracic", "vertebrae_lumbar"))
CORPO = ":corpo"
SEM_CORPO = frozenset(("C1", SACRO))
PERTO_MM, MINIMO_DO_CORPO = 3.0, .15
CODIGOS = tuple("%s%d" % (r, i) for r, n in REGIOES for i in range(1, n + 1)) + (SACRO,)

VERMELHOS = ((255, 48, 48), (139, 0, 22), (255, 132, 118), (176, 8, 70), (240, 84, 24), (96, 0, 40), (255, 84, 140), (164, 44, 36))
OSSO = ((238, 224, 198), (202, 182, 150))


def chave(codigo):
    if codigo.endswith(CORPO):
        return "vertebral_body_" + codigo[:-len(CORPO)]
    return "sacrum" if codigo == SACRO else "vertebrae_" + codigo


def normalizar(valor, com_corpo=True):
    """Códigos válidos, sem repetição e na ordem da coluna. Aceita lista ou texto separado por vírgula."""
    if isinstance(valor, str):
        valor = valor.replace(";", ",").split(",")
    if not isinstance(valor, (list, tuple, set, frozenset)):
        return ()
    pedidos = {str(v or "").replace(" ", "").upper() for v in valor}
    so_corpo = {p[:-len(CORPO)] for p in pedidos if p.endswith(CORPO.upper())}
    aceitos = so_corpo - SEM_CORPO if com_corpo else set()
    return tuple(c + CORPO if c in aceitos else c for c in CODIGOS if c in pedidos | so_corpo)


def corpos(valor):
    """Vértebras marcadas de que sai só o corpo."""
    return tuple(c[:-len(CORPO)] for c in normalizar(valor) if c.endswith(CORPO))


def lista(valor):
    """Chave de cada vértebra do protocolo, com o corpo no lugar da inteira onde foi pedido."""
    so = corpos(valor)
    return tuple(chave(c + CORPO if c in so else c) for c in CODIGOS)


def chaves(codigos):
    return tuple(chave(c) for c in normalizar(codigos))


def no_escopo(destinos):
    """Destinos do protocolo com cada vértebra no lugar dos grupos."""
    return (set(destinos) - GRUPOS) | set(chaves(CODIGOS))


def so_as_marcadas(destinos, codigos):
    """Destinos de um protocolo próprio em que só as vértebras marcadas saem. O disco e o resto ficam."""
    # GUARDA: o mapa único dos corpos também sai, porque ele traz as vértebras que ninguém marcou.
    outras = GRUPOS | {"vertebrae_body"} | set(chaves(CODIGOS)) | {"vertebral_body_" + c for c in CODIGOS}
    return (set(destinos) - outras) | set(chaves(codigos))


def cores(codigos):
    """Cor de cada vértebra do protocolo: vermelho na marcada, osso nas demais."""
    todas = {chave(c): OSSO[i % 2] for i, c in enumerate(CODIGOS)}
    todas.update((k, VERMELHOS[i % len(VERMELHOS)]) for i, k in enumerate(chaves(codigos)))
    return todas


def observacoes(codigos):
    """Descrição de cada ROI marcada."""
    return {chave(c): "Vértebra marcada como alvo no pedido. " + (
        "Só o corpo, sem os elementos posteriores e sem margem." if c.endswith(CORPO) else "Osso inteiro, sem margem.")
        for c in normalizar(codigos)}


def recortar_corpos(masks, codigos, espacamento):
    """Corpo de cada vértebra pedida, separado do mapa único dos corpos vertebrais.

    O voxel é da vértebra que o contém. O que ficou fora de todas, até PERTO_MM, é da mais próxima.
    Vértebra sem corpo reconhecido fica de fora da resposta, e quem chama entrega a inteira.
    """
    import numpy as np
    from scipy import ndimage as ndi
    from engine import MascaraCompacta
    pedidas = corpos(codigos)
    mapa = masks.get("vertebrae_body")
    if not pedidas or mapa is None:
        return {}
    mapa = MascaraCompacta.de(mapa)
    todas = {c: MascaraCompacta.de(masks[chave(c)]) for c in CODIGOS if masks.get(chave(c)) is not None}
    folga = [int(np.ceil(2 * PERTO_MM / s)) for s in espacamento]
    prontos = {}
    for codigo in pedidas:
        if codigo not in todas or todas[codigo].caixa is None:
            continue
        cortes = tuple(slice(max(0, s.start - f), min(n, s.stop + f))
                       for s, f, n in zip(todas[codigo].caixa, folga, todas[codigo].shape))
        dono = np.zeros([s.stop - s.start for s in cortes], np.uint8)
        for i, m in enumerate(todas.values(), 1):
            dono[np.asarray(m.recorte(cortes), bool) & (dono == 0)] = i
        meu = list(todas).index(codigo) + 1
        longe, onde = ndi.distance_transform_edt(dono == 0, sampling=espacamento, return_indices=True)
        corpo = np.asarray(mapa.recorte(cortes), bool) & (dono[tuple(onde)] == meu) & (longe <= PERTO_MM)
        rotulos, n = ndi.label(corpo, np.ones((3, 3, 3)))
        if not n:
            continue
        corpo = rotulos == np.bincount(rotulos.ravel())[1:].argmax() + 1
        corpo = np.stack([ndi.binary_fill_holes(corte) for corte in corpo])
        if corpo.sum() < MINIMO_DO_CORPO * (dono == meu).sum():
            continue
        prontos[codigo] = MascaraCompacta(mapa.shape, cortes, corpo)
    return prontos
