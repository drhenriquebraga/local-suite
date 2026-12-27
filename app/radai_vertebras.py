"""Protocolo de coluna: cada vértebra do campo numa ROI própria.

As marcadas como alvo saem em tons de vermelho; as demais, em dois tons de osso
que se alternam. Os grupos Vertebrae_C, Vertebrae_T e Vertebrae_L ficam de fora,
porque repetiriam as vértebras já entregues. O sacro é uma peça só.
"""
PROTOCOLOS = frozenset(("coluna", "coluna_rm"))
REGIOES = (("C", 7), ("T", 12), ("L", 5))
SACRO = "S"
GRUPOS = frozenset(("vertebrae_cervical", "vertebrae_thoracic", "vertebrae_lumbar"))
CODIGOS = tuple("%s%d" % (r, i) for r, n in REGIOES for i in range(1, n + 1)) + (SACRO,)

VERMELHOS = ((255, 48, 48), (139, 0, 22), (255, 132, 118), (176, 8, 70), (240, 84, 24), (96, 0, 40), (255, 84, 140), (164, 44, 36))
OSSO = ((238, 224, 198), (202, 182, 150))


def chave(codigo):
    return "sacrum" if codigo == SACRO else "vertebrae_" + codigo


def normalizar(valor):
    """Códigos válidos, sem repetição e na ordem do corpo. Aceita lista ou texto separado por vírgula."""
    if isinstance(valor, str):
        valor = valor.replace(";", ",").split(",")
    if not isinstance(valor, (list, tuple, set, frozenset)):
        return ()
    pedidos = {str(v or "").strip().upper() for v in valor}
    return tuple(c for c in CODIGOS if c in pedidos)


def chaves(codigos):
    return tuple(chave(c) for c in normalizar(codigos))


def no_escopo(destinos):
    """Destinos do protocolo com cada vértebra no lugar dos grupos."""
    return (set(destinos) - GRUPOS) | set(chaves(CODIGOS))


def cores(codigos):
    """Cor de cada vértebra do protocolo: vermelho na marcada, osso nas demais."""
    todas = {chave(c): OSSO[i % 2] for i, c in enumerate(CODIGOS)}
    todas.update((k, VERMELHOS[i % len(VERMELHOS)]) for i, k in enumerate(chaves(codigos)))
    return todas


def observacoes(codigos):
    """Descrição de cada ROI marcada."""
    return {k: "Vértebra marcada como alvo no pedido. Osso inteiro, sem margem." for k in chaves(codigos)}
