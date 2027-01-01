# -*- coding: utf-8 -*-
import hashlib
import io
import json
import math
import os
import re
import shutil
import threading
import time
from datetime import datetime

import radai_falhas
import radai_queue as Q

_TRAVA = threading.RLock()

_CARDS = []
_ESCOPO_DEDICADO = None

TETO_DO_VIGIA_NA_TELA = 12
_VIGIA_NA_FILA = {"total": 0}
_WATCHER_NA_FILA = {"total": 0}

VARIAVEL_DA_PASTA = "RADAI_FILA_DIR"
NOME_DO_ARQUIVO = "fila.json"
NOME_DO_INDICE = "fila_series.json"
VERSAO_DO_ARQUIVO = 1
NEURO_QUEUE_MODELS_API = 1

_PERSISTIR = {"ligada": False, "erro": u"", "gravacoes": 0}
_GRAVACAO = threading.Lock()
_RECUPERACAO = threading.Lock()
_RECUPERACAO_ADIADA = False
_GANCHOS = {}

FRASE_FECHOU_NO_MEIO = (u"o programa fechou no meio desta série; o que ela "
                        u"fez foi descartado, e ela pode voltar à fila")
FRASE_NAO_ENCONTRADA = u"série não encontrada"
FRASE_ESPERA_O_VIGIA = (u"espera a série do Vigia terminar; a que está "
                        u"rodando não é interrompida")
FRASE_ESPERA_O_WATCHER = u"A tarefa em curso do Vigia termina, e a sua série começa em seguida."
FRASE_DETECTANDO_A_ESCALA = u"detectando a escala no DicomBridge"
FRASE_ESPERA_A_ESCALA = u"esperando a detecção da escala terminar"

INTERVALO_DO_COMPLEMENTO_S = 3600.0


def _maquina():
    try:
        import radai_batch
        return radai_batch._maquina_desta_estacao()
    except Exception:
        try:
            import socket
            return socket.gethostname()
        except Exception:
            return u""


def ligar_ganchos(**ganchos):
    for k, v in ganchos.items():
        if v is None:
            _GANCHOS.pop(k, None)
        else:
            _GANCHOS[k] = v


def _gancho(nome):
    g = _GANCHOS.get(nome)
    return g if callable(g) else None


def _mudou(ocupacao=False):
    import radai_pulso
    radai_pulso.notificar_mudanca("fila")
    if ocupacao:
        avisar_ocupacao()


def avisar_ocupacao():
    aviso = _gancho("mudou_ocupacao")
    if aviso:
        aviso()


def _log_plugin(mensagem):
    log = _gancho("log_plugin")
    if log and mensagem:
        log(mensagem)


def _agora():
    return time.time()


def _hora(ts=None):
    return datetime.fromtimestamp(ts or _agora()).strftime("%H:%M")


_TRECHO_DE_CAMINHO = re.compile(
    u"(?:[A-Za-z]:[\\\\/]|\\\\\\\\|(?<![\\w.])/)[^\\s\"'<>|]*")
_UID_INTEIRO = re.compile(u"\\b\\d+(?:\\.\\d+){5,}\\b")


def sem_caminho(texto):
    s = u"%s" % (texto or u"")
    m = _TRECHO_DE_CAMINHO.search(s)
    if m:
        s = s[:m.start()] + u"[pasta]"
    if u"\\" in s:
        s = s[:s.index(u"\\")] + u"[pasta]"
    s = _UID_INTEIRO.sub(u"[uid]", s)
    return s[:300]


def cards():
    with _TRAVA:
        lista = [dict(c) for c in _CARDS]
        fora = Q.ordenar(lista)
    Q.conferir_ordem(fora)
    return fora


def _visiveis():
    return Q.ordenar(_CARDS)


def _pelo_id(cid):
    if not cid:
        return -1
    for k, c in enumerate(_CARDS):
        if c.get("id") == cid:
            return k
    return -1


def cartao(cid):
    with _TRAVA:
        k = _pelo_id(cid)
        return dict(_CARDS[k]) if k >= 0 else None


def _acoes(c, vis, i):
    pode_mover = Q.pode_mover(c)
    acima = vis[i - 1] if i > 0 else None
    abaixo = vis[i + 1] if i + 1 < len(vis) else None
    return {"subir": bool(pode_mover and acima is not None
                          and Q.pode_mover(acima)),
            "descer": bool(pode_mover and abaixo is not None
                           and Q.pode_mover(abaixo)),
            "tirar": bool(Q.pode_tirar(c)),
            "repor": bool(Q.pode_repor(c)
                          and c.get("mensagem") != FRASE_NAO_ENCONTRADA
                          and (c.get("pasta")
                               or (c.get("carga") or {}).get("pasta")))}


def para_tela(lista):
    lista = list(lista or ())
    fora = []
    for i, c in enumerate(lista):
        d = dict(c)
        d.pop("_origem_restaurada", None)
        d["detalhe"] = detalhe_publico(c.get("carga"))
        if Q.executor(c) == Q.NEURO:
            modelos = _modelos_neuro_publicos(c.get("neuro_modelos"))
            if modelos:
                d["detalhe"]["modelos"] = modelos
            if "neuro_progress" in c:
                d["neuro_progress"] = _progresso_neuro(c["neuro_progress"])
        if d.get("andamento") and d.get("comecou"):
            d["andamento"] = dict(d["andamento"], segundos=max(0, int(_agora() - d["comecou"])))
        d["acoes"] = _acoes(c, lista, i)
        d["posicao"] = i + 1
        if c.get("estado") in (Q.PRONTO, Q.PARCIAL) and e_estudo(c) and c.get("pasta") and c.get("uid"):
            import radai_thumbnail
            d["caso"] = radai_thumbnail.bilhete(c["pasta"], c["uid"])
        for k in ("pasta", "carga", "copiar_rs_para", "neuro_modelos",
                  "neuro_key", "neuro_fingerprint", "neuro_cancel"):
            d.pop(k, None)
        d["copias"] = len(c.get("copiar_rs_para") or ())
        uid = d.get("uid") or u""
        d["uid"] = uid[-8:] if len(uid) > 8 else uid
        for k in ("mensagem", "motivo", "nao_contornavel"):
            if d.get(k):
                d[k] = sem_caminho(d[k])
        if d.get("tipo") == Q.SERIE and d.get("estado") in (Q.FALHOU, Q.PARCIAL):
            d["tela"] = d.get("nao_contornavel") or radai_falhas.frase_da_tela(
                d.get("mensagem"), d["estado"] == Q.PARCIAL)
        d["pendentes_por_memoria"] = [
            {"task": u"%s" % (p.get("task") or u""),
             "pedia_gib": p.get("pedia_gib"), "livre_gib": p.get("livre_gib")}
            for p in (c.get("pendentes_por_memoria") or ())
            if isinstance(p, dict)]
        fora.append(d)
    return fora


# GUARDA: lista de PERMITIDOS; a carga leva a pasta do paciente e não sai inteira.
CAMPOS_DO_DETALHE = ("pid", "modo", "modalidade", "cortes", "espessura", "descricao",
                     "protocolos", "tasks", "estudo_anatomico", "pelve_do_estudo")
# GUARDA: a carga e a serie da varredura (`radai_batch._juntar`), com as chaves dela.
FONTE_DO_DETALHE = {"espessura": "espessura_mm", "descricao": "desc"}


def detalhe_publico(carga):
    if not isinstance(carga, dict):
        return {}
    fora = {}
    for k in CAMPOS_DO_DETALHE:
        v = carga.get(FONTE_DO_DETALHE.get(k, k))
        if v in (None, u"", [], {}, ()):
            continue
        if k == "tasks" and isinstance(v, dict):
            v = sorted(t for t, lig in v.items() if lig)
        elif k == "protocolos":
            v = [(p.get("cod") or p.get("nome") or u"") if isinstance(p, dict)
                 else p for p in (v or ())]
            import radai_axila, radai_pelve
            v = radai_pelve.protocolos_pedidos([str(p) for p in v if p], carga.get("pelve_c19"))
            v = radai_axila.protocolos_pedidos(v, carga.get("mama_drenagens"))
        elif isinstance(v, (list, tuple)):
            v = [str(x) for x in v]
        elif isinstance(v, (int, float)):
            pass
        else:
            v = str(v)
            if u"\\" in v or u":\\" in v or v.startswith(u"/"):
                continue
        if v in ([], u""):
            continue
        fora[k] = v
    if fora.get("modalidade") == "MR" and fora.get("modo") in ("perso", "personalizado"):
        import radai_batch
        import radai_neuro_rodar
        try:
            do_neuro = radai_batch.neuro_da_escolha(radai_batch.escolha_da_serie(carga))
        except (KeyError, TypeError, ValueError):
            do_neuro = ()
        if do_neuro:
            conta = radai_neuro_rodar.tempo(do_neuro, _placa_da_estacao())
            fora["neuro_min"] = radai_neuro_rodar.minutos(conta["segundos"])
            if not conta["medido"]:
                fora["neuro_estimado"] = True
    return fora


def _placa_da_estacao():
    import radai_batch
    return radai_batch._CFG.get("device") or "auto"


def resumo():
    with _TRAVA:
        r = Q.resumo(_CARDS)
        r["vigia_na_fila"] = int(_VIGIA_NA_FILA.get("total") or 0)
        r["watcher_na_fila"] = int(_WATCHER_NA_FILA.get("total") or 0)
        return r


def limpar():
    with _TRAVA:
        del _CARDS[:]
        _VIGIA_NA_FILA["total"] = 0
    _gravar()


def e_estudo(s):
    """A marca do Estudo Anatômico, na carga da série ou no cartão que a leva."""
    s = s or {}
    carga = s.get("carga")
    return s.get("estudo_anatomico") is True or (isinstance(carga, dict) and carga.get("estudo_anatomico") is True)


def _chave_da_serie(s):
    # GUARDA: a mesma série cabe na fila como RTSTRUCT e como estudo; sem a marca na chave, um pedido apaga o outro.
    s = s or {}
    chave = (str(s.get("uid") or u""), str(s.get("pasta") or u""))
    return chave + ("estudo",) if e_estudo(s) else chave


_ESCOLHA = ("modo", "tasks_extra", "motores_extra", "topo",
            "estudos", "modo_v81",
            "protocolos", "tasks", "comparacao", "oar_fora", "vertebras_alvo", "vertebras_so_marcadas", "so_achados", "pelve_c19", "mama_drenagens", "legado_v82",
            "substituir", "protocolos_3d", "so_pos", "so_pos_falharam",
            "protocolo_proprio", "achado_declarado", "acabamento", "fast_nivel", "fast_tc_mm", "esforco", "so_pos_base_mm", "so_pos_body_ultra",
            "anatomia_geral_full", "tasks_marcadas", "personalizado_derivado", "origem_personalizada",
            "estudo_anatomico", "pelve_do_estudo", "do_zero", "sem_corrigidas",
            # GUARDA: traz pasta de paciente. Fica fora de ESCOLHA_PERSISTIDA e vai só ao índice do acervo.
            "neuro_series", "neuro_papeis")


def _projecao_da_escolha(carga):
    fora = {}
    for k in _ESCOLHA:
        if k in (carga or {}):
            v = carga[k]
            if isinstance(v, dict):
                v = tuple(sorted((str(a), b) for a, b in v.items()))
            elif isinstance(v, (list, tuple)):
                v = tuple(json.dumps(x, sort_keys=True)
                          if isinstance(x, dict) else x for x in v)
            fora[k] = v
    return fora


def _rotulo_de(s):
    return (s.get("rotulo") or s.get("nome") or s.get("descricao")
            or (u"série …%s" % str(s.get("uid") or u"")[-8:]
                if s.get("uid") else u"série"))


def _vivo(c):
    return (Q.e_do_lote(c)
            and c.get("estado") in (Q.ESPERANDO, Q.RODANDO, Q.PULADO))


TETO_DE_COPIAS = 8


def _destinos(lista):
    fora = []
    for p in (lista or ()):
        p = (u"%s" % (p or u"")).strip().strip('"')
        if p and p not in fora:
            fora.append(p)
    return fora


def frase_do_teto_de_copias(n, somadas=False):
    if somadas:
        return (u"copiar_rs_para leva até %d pastas; somadas às que a série "
                u"já tinha na fila, seriam %d" % (TETO_DE_COPIAS, n))
    return (u"copiar_rs_para leva até %d pastas, e vieram %d"
            % (TETO_DE_COPIAS, n))


def _somar_destinos(k, s):
    c = _CARDS[k]
    antes = list(c.get("copiar_rs_para") or ())
    destinos = _destinos(antes + list((s or {}).get("copiar_rs_para") or ()))
    if destinos == antes:
        return False
    c2 = dict(c)
    c2["copiar_rs_para"] = destinos
    _CARDS[k] = c2
    return True


def _estouro_de_copias(prontos):
    somadas = {}
    for c in _CARDS:
        if _vivo(c):
            somadas.setdefault(_chave_da_serie(c),
                               list(c.get("copiar_rs_para") or ()))
    for k, (_origem, carga) in enumerate(prontos):
        chave = _chave_da_serie(carga)
        junto = _destinos(list(somadas.get(chave) or ())
                          + list(carga.get("copiar_rs_para") or ()))
        if len(junto) > TETO_DE_COPIAS:
            return u"item %d: %s" % (k + 1,
                                     frase_do_teto_de_copias(len(junto), True))
        somadas[chave] = junto
    return u""


def _atualizar_escolha(k, s):
    c = _CARDS[k]
    if c.get("estado") not in (Q.ESPERANDO, Q.PULADO):
        return False
    velha = dict(c.get("carga") or {})
    nova = dict(velha)
    for campo in _ESCOLHA:
        if campo in (s or {}):
            nova[campo] = s[campo]
        elif campo not in ("fast_nivel", "fast_tc_mm", "esforco"):
            nova.pop(campo, None)
    destinos = _destinos(list(c.get("copiar_rs_para") or ())
                         + list((s or {}).get("copiar_rs_para") or ()))
    mudou_destino = destinos != list(c.get("copiar_rs_para") or ())
    if (_projecao_da_escolha(nova) == _projecao_da_escolha(velha)
            and not mudou_destino):
        return False
    c2 = dict(c)
    c2["carga"] = nova
    c2["copiar_rs_para"] = destinos
    _CARDS[k] = c2
    return True


def _acrescentar(series, origem):
    vivas = {}
    for k, c in enumerate(_CARDS):
        if _vivo(c):
            vivas.setdefault(_chave_da_serie(c), k)
    novos, repetidas, atualizadas, vistas, ids = [], 0, 0, {}, []
    for s in (series or ()):
        s = dict(s or {})
        chave = _chave_da_serie(s)
        if chave[0] and chave in vistas:
            repetidas += 1
            ids.append(vistas[chave])
            continue
        if chave[0] and chave in vivas:
            k = vivas[chave]
            if _CARDS[k].get("estado") == Q.RODANDO:
                _somar_destinos(k, s)
                repetidas += 1
            elif _atualizar_escolha(k, s):
                atualizadas += 1
            else:
                repetidas += 1
            ids.append(_CARDS[k]["id"])
            vistas[chave] = _CARDS[k]["id"]
            continue
        from radai_velocidade_tc import esforco_atual, normalizar_esforco
        s["esforco"] = normalizar_esforco(s["esforco"]) if s.get("esforco") else esforco_atual()
        if "fast_nivel" not in s:
            from radai_fast_config import nivel_atual
            s["fast_nivel"] = nivel_atual()
        if "fast_tc_mm" not in s:
            from radai_velocidade_tc import mm_atual
            s["fast_tc_mm"] = mm_atual()
        destinos = _destinos(s.pop("copiar_rs_para", None))
        c = Q.novo_card(Q.SERIE, rotulo=_rotulo_de(s), uid=s.get("uid") or u"",
                        pasta=s.get("pasta") or u"", origem=origem,
                        extra={"carga": s, "copiar_rs_para": destinos,
                               "criado": _agora()})
        novos.append(c)
        ids.append(c["id"])
        if chave[0]:
            vistas[chave] = c["id"]
    if novos:
        novo = Q.acrescentar(_CARDS, novos)
        del _CARDS[:]
        _CARDS.extend(novo)
    return {"novos": len(novos), "repetidas": repetidas,
            "atualizadas": atualizadas, "ids": ids}


def _liberar_pixels_da_selecao():
    import sys
    cache = sys.modules.get("radai_pixels_lote")
    if cache is not None:
        cache.pixels.limpar()


def acrescentar_series(series, origem=Q.RODAR_AGORA):
    restaurar_quando_solicitada()
    with _TRAVA:
        conta = _acrescentar(series, origem)
    _liberar_pixels_da_selecao()
    _gravar()
    return {"novos": conta["novos"], "repetidas": conta["repetidas"],
            "atualizadas": conta["atualizadas"]}


def pedir(series, com_speed=True):
    acrescentar_series(series)
    return cards()


ESCOLHAS_DO_CONTRATO = ("protocolos", "protocolos_3d", "comparacao",
                        "oar_fora", "modalidade")
MODOS_DO_CONTRATO = {"fast": "auto", "auto": "auto",
                     "personalizado": "perso", "perso": "perso"}
INTENCAO_EXPLICITA_BRIDGE = True


def _item_do_contrato(item, origem_padrao):
    if not isinstance(item, dict):
        return None, u"o item não é um objeto"
    pasta = (u"%s" % (item.get("pasta") or u"")).strip().strip('"')
    uid = (u"%s" % (item.get("uid") or u"")).strip()
    if not pasta:
        return None, u"faltou a pasta da série"
    if not os.path.isabs(pasta):
        return None, u"a pasta da série não é um caminho completo"
    if not uid:
        return None, u"faltou o uid da série"
    origem = (u"%s" % (item.get("origem") or origem_padrao or
                       Q.RODAR_AGORA)).strip().lower()
    if origem == Q.NEURO:
        return None, u"use o contrato de estudo do NEURO RT"
    if origem == Q.VIGIA:
        return None, (u"o Vigia põe as séries dele pela varredura, e não "
                      u"por esta rota")
    if origem not in Q.MANUAIS:
        return None, u"origem desconhecida: %s" % origem[:40]
    if origem == Q.DICOMBRIDGE:
        from radai_bridge import normalizar_item_fila
        try:
            item = normalizar_item_fila(item)
        except ValueError as exc:
            return None, str(exc)
        if item is None:
            return None, u""
    modo_bruto = (u"%s" % (item.get("modo") or u"auto")).strip().lower()
    modo = MODOS_DO_CONTRATO.get(modo_bruto)
    if not modo:
        return None, u"modo desconhecido: %s" % modo_bruto[:40]
    chaves = item.get("chaves")
    if chaves is None:
        chaves = {}
    if not isinstance(chaves, dict):
        return None, u"as chaves das tasks vêm como {task: 0|1}"
    tasks = {}
    for t, v in chaves.items():
        t = (u"%s" % t).strip()
        if not t:
            continue
        try:
            tasks[t] = 1 if int(v) else 0
        except (TypeError, ValueError):
            return None, u"a chave da task %s não é 0 nem 1" % t[:40]
    destinos = item.get("copiar_rs_para") or []
    if not isinstance(destinos, (list, tuple)):
        return None, u"copiar_rs_para é uma lista de pastas"
    destinos = _destinos(destinos)
    if len(destinos) > TETO_DE_COPIAS:
        return None, frase_do_teto_de_copias(len(destinos))
    for d in destinos:
        if not os.path.isabs(d):
            return None, u"pasta de cópia sem caminho completo"
    rotulo = (u"%s" % (item.get("rotulo") or u"")).strip()[:120]
    carga = {"uid": uid, "pasta": pasta, "modo": modo}
    if modo == "perso" and item.get("esforco") and str(item.get("modalidade") or "CT").upper() == "CT":
        from radai_velocidade_tc import NIVEIS
        esforco = str(item["esforco"]).strip().lower()
        if esforco not in NIVEIS:
            return None, u"esforço de processamento desconhecido"
        carga["esforco"] = esforco
    if tasks:
        carga["tasks"] = tasks
    if rotulo:
        carga["rotulo"] = rotulo
    for k in ESCOLHAS_DO_CONTRATO:
        if item.get(k) not in (None, u"", [], {}):
            carga[k] = item[k]
    # GUARDA: so o true literal substitui a entrega; a tela pede a confirmacao antes.
    if item.get("substituir") is True:
        carga["substituir"] = True
    if destinos:
        carga["copiar_rs_para"] = destinos
    return (origem, carga), u""


def enfileirar(itens, origem=None):
    restaurar_quando_solicitada()
    if isinstance(itens, dict):
        itens = itens.get("itens")
    if not isinstance(itens, (list, tuple)) or not itens:
        return {"ok": False, "erro": u"nenhum item para a fila"}
    prontos, erros, indices = [], [], []
    for k, it in enumerate(itens):
        r, erro = _item_do_contrato(it, origem)
        if erro:
            erros.append(u"item %d: %s" % (k + 1, erro))
        elif r is not None:
            prontos.append(r)
            indices.append(k)
    if erros:
        return {"ok": False, "erro": erros[0], "erros": erros}
    somente_imagem = len(itens) - len(prontos)
    if not prontos:
        return {"ok": True, "cartoes": [], "somente_imagem": somente_imagem,
                "indices_enfileirados": []}
    ids = []
    with _TRAVA:
        estouro = _estouro_de_copias(prontos)
        if not estouro:
            for origem_k, carga in prontos:
                ids.extend(_acrescentar([carga], origem_k)["ids"])
            vis = _visiveis()
            pos = dict((c.get("id"), i + 1) for i, c in enumerate(vis))
            cartoes = [{"id": i, "posicao": pos.get(i, 0)} for i in ids]
    if estouro:
        return {"ok": False, "erro": estouro, "erros": [estouro]}
    _gravar()
    _liberar_pixels_da_selecao()
    resposta = {"ok": True, "cartoes": cartoes}
    if somente_imagem:
        resposta["somente_imagem"] = somente_imagem
        resposta["indices_enfileirados"] = indices
    return resposta


def estado_publico(ids=None):
    quero = set(i for i in (ids or ()) if i)
    lote = _estado_do_lote()
    with _TRAVA:
        vis = _visiveis()
        fora = []
        for i, c in enumerate(vis):
            if quero and c.get("id") not in quero:
                continue
            fora.append({"id": c.get("id"), "rotulo": c.get("rotulo") or u"",
                         "estado": c.get("estado") or Q.ESPERANDO,
                         "posicao": i + 1, "origem": c.get("origem") or u"",
                         "mensagem": sem_caminho(c.get("mensagem") or u"")})
    d = {"ok": True, "cartoes": fora}
    # GUARDA: sem o andamento do lote o campo fica de fora; quem le trata a ausencia como desconhecido.
    if isinstance(lote, dict) and "rodando" in lote:
        d["rodando"] = bool(lote.get("rodando"))
    return d


def config_do_turno():
    with _TRAVA:
        for c in _CARDS:
            if c.get("tipo") == Q.OVERNIGHT:
                fora = {}
                tmp = dict((c.get("carga") or {}).get("temporarios") or {})
                if tmp:
                    fora["temporarios"] = tmp
                return fora
    return None


def assinatura_do_pedido(c):
    dados = json.dumps(c.get("carga") or {}, sort_keys=True, default=str)
    return hashlib.sha256(dados.encode("utf-8")).hexdigest()


def limitar_sessao_dedicada(permitidos):
    global _ESCOPO_DEDICADO
    with _TRAVA:
        _ESCOPO_DEDICADO = dict(permitidos) if permitidos is not None else None


def _autorizado_para_executar(c, permitidos=None):
    if _ESCOPO_DEDICADO is None and permitidos is None:
        return True
    assinatura = assinatura_do_pedido(c)
    return all(escopo is None or escopo.get(c.get("id")) == assinatura
               for escopo in (_ESCOPO_DEDICADO, permitidos))


def turno_na_vez(permitidos=None):
    with _TRAVA:
        turno = [c for c in _CARDS if c.get("tipo") == Q.OVERNIGHT]
        if (not turno or turno[0].get("estado") != Q.ESPERANDO
                or not turno[0].get("iniciar_pedido")):
            return False
        return (_autorizado_para_executar(turno[0], permitidos)
                and not any(Q.e_manual(c) and _autorizado_para_executar(c, permitidos)
                            and c.get("estado") in (Q.ESPERANDO, Q.RODANDO)
                            for c in _CARDS))


def autorizar_turno(permitidos=None):
    mudou = False
    with _TRAVA:
        for c in _CARDS:
            if (c.get("tipo") == Q.OVERNIGHT and c.get("estado") == Q.ESPERANDO
                    and _autorizado_para_executar(c, permitidos)):
                c["iniciar_pedido"] = True
                mudou = True
    if mudou:
        _gravar()
    return mudou


def turno_agendado():
    with _TRAVA:
        return any(c.get("tipo") == Q.OVERNIGHT
                   and c.get("estado") in (Q.ESPERANDO, Q.RODANDO)
                   for c in _CARDS)


def fechar_turno(estado, motivo=u""):
    if estado == "feito":
        estado = Q.PRONTO
    if estado not in (Q.PRONTO, Q.FALHOU):
        raise ValueError(u"o card do turno fecha como pronto ou falhou, e nao "
                         u"`%s`" % estado)
    with _TRAVA:
        for k, c in enumerate(_CARDS):
            if c.get("tipo") == Q.OVERNIGHT:
                c2 = Q.terminar(c, estado)
                c2["motivo"] = (u"%s" % (motivo or u""))[:240]
                _CARDS[k] = c2
                break
        else:
            return False
    _gravar()
    return True


def marcar_turno_aberto(motivo=u""):
    with _TRAVA:
        for k, c in enumerate(_CARDS):
            if c.get("tipo") == Q.OVERNIGHT:
                c2 = Q.terminar(c, Q.RODANDO)
                c2["motivo"] = (u"%s" % (motivo or u""))[:240]
                _CARDS[k] = c2
                break
        else:
            return False
    _gravar()
    return True


def tirar_turno_cumprido():
    with _TRAVA:
        antes = len(_CARDS)
        atuais = [c for c in _CARDS
                  if not (c.get("tipo") == Q.OVERNIGHT
                          and c.get("estado") == Q.PRONTO)]
        del _CARDS[:]
        _CARDS.extend(atuais)
        mudou = len(_CARDS) != antes
    if mudou:
        _gravar()
    return mudou


def _validar_restauradas(permitidos=None):
    restaurar_quando_solicitada()
    with _TRAVA:
        alvos = [(k, c, dict(c.get("carga") or {})) for k, c in enumerate(_CARDS)
                 if c.get("_origem_restaurada") and c.get("estado") == Q.ESPERANDO
                 and Q.e_do_lote(c) and _autorizado_para_executar(c, permitidos)]
    indice = None
    mudou = False
    for k, anterior, carga in alvos:
        achada = None
        if not _existe(carga):
            if indice is None:
                import radai_archive
                indice = {r.get("uid"): r for r in radai_archive.ler_acervo()}
            uid = anterior.get("uid")
            achada = _achar_pasta(uid, [indice.get(uid) or {}])
        with _TRAVA:
            if k >= len(_CARDS) or _CARDS[k] is not anterior:
                k = _pelo_id(anterior["id"])
            if k < 0 or _CARDS[k] is not anterior or anterior.get("estado") != Q.ESPERANDO:
                continue
            c = dict(anterior)
            c.pop("_origem_restaurada", None)
            if achada is not None:
                if achada:
                    carga.pop("zip", None)
                    carga["pasta"] = c["pasta"] = achada
                    c["carga"] = carga
                else:
                    c = Q.terminar(c, Q.FALHOU)
                    c["mensagem"] = FRASE_NAO_ENCONTRADA
                    c.pop("pendentes_por_memoria", None)
                mudou = True
            _CARDS[k] = c
    if mudou:
        _gravar()


def series_esperando(permitidos=None):
    _validar_restauradas(permitidos)
    with _TRAVA:
        fora = []
        for c in _visiveis():
            if (not Q.e_do_lote(c) or c.get("estado") != Q.ESPERANDO
                    or not _autorizado_para_executar(c, permitidos)):
                continue
            carga = c.get("carga")
            if carga:
                fora.append(dict(carga))
    return fora


def ha_manual_esperando():
    with _TRAVA:
        return any(Q.e_manual(c) and c.get("estado") == Q.ESPERANDO
                   and _autorizado_para_executar(c) for c in _CARDS)


def _temporarios_do_pedido(tmp):
    if not isinstance(tmp, dict):
        return {}
    fora = {}
    for k, v in list(tmp.items())[:8]:
        texto = u"%s" % (v if v is not None else u"")
        if len(texto) > (65536 if k == "ROOTS" else 1024):
            raise ValueError(u"o valor de %s e grande demais" % k)
        fora[(u"%s" % k)[:40]] = texto
    return fora


def overnight(ligado=True, rotulo=u"Ronda Automática", temporarios=None):
    restaurar_quando_solicitada()
    with _TRAVA:
        atuais = [c for c in _CARDS if c.get("tipo") != Q.OVERNIGHT]
        if ligado:
            extra = {"iniciar_pedido": False}
            tmp = _temporarios_do_pedido(temporarios)
            if tmp:
                extra["carga"] = {"temporarios": tmp}
            atuais = Q.acrescentar(
                atuais,
                [Q.novo_card(Q.OVERNIGHT, rotulo=rotulo, extra=extra)])
        del _CARDS[:]
        _CARDS.extend(atuais)
    _gravar()
    return cards()


def mover(visivel, direcao):
    with _TRAVA:
        novo = Q.mover(_CARDS, visivel, direcao)
        del _CARDS[:]
        _CARDS.extend(novo)
    _gravar()
    return cards()


def mover_id(cid, direcao):
    with _TRAVA:
        vis = _visiveis()
        for i, c in enumerate(vis):
            if c.get("id") == cid:
                novo = Q.mover(vis, i, direcao)
                del _CARDS[:]
                _CARDS.extend(novo)
                break
    _gravar()
    return cards()


def cancelar(visivel):
    with _TRAVA:
        novo = Q.cancelar(_CARDS, visivel)
        del _CARDS[:]
        _CARDS.extend(novo)
    _gravar()
    return cards()


def tirar(cid):
    c = cartao(cid)
    if c and Q.e_do_lote(c) and c.get("estado") == Q.RODANDO:
        import radai_batch
        return radai_batch.cancelar_serie(c.get("uid"))
    if (c and Q.executor(c) == Q.NEURO
            and c.get("estado") not in Q.TERMINAIS):
        return cancel_neuro(cid)
    if c and Q.e_do_watcher(c) and c.get("estado") in Q.NA_ESPERA:
        import radai_rodadas
        radai_rodadas.dispensar(c.get("uid"))
    with _TRAVA:
        k = _pelo_id(cid)
        if k < 0 or not Q.pode_tirar(_CARDS[k]):
            return False
        del _CARDS[k]
    _gravar()
    return True


def repor(cid):
    with _TRAVA:
        k = _pelo_id(cid)
        if k < 0 or not Q.pode_repor(_CARDS[k]):
            return None
        velho = _CARDS[k]
        carga = dict(velho.get("carga") or {})
        carga.setdefault("uid", velho.get("uid"))
        carga.setdefault("pasta", velho.get("pasta"))
        if not carga.get("pasta"):
            return None
        if Q.executor(velho) == Q.VIGIA:
            carga.setdefault("modo", "auto")
        for c in _CARDS:
            if (c is not velho and _vivo(c)
                    and _chave_da_serie(c) == _chave_da_serie(carga)):
                return None
        novo = Q.novo_card(
            Q.SERIE, rotulo=velho.get("rotulo") or _rotulo_de(carga),
            uid=carga.get("uid") or u"", pasta=carga.get("pasta") or u"",
            origem=(velho.get("origem") if velho.get("origem") in Q.MANUAIS
                    else Q.RODAR_AGORA),
            extra={"carga": carga,
                   "copiar_rs_para": list(velho.get("copiar_rs_para") or ()),
                   "criado": _agora()})
        if velho.get("_origem_restaurada"):
            novo["_origem_restaurada"] = True
        del _CARDS[k]
        arrumado = Q.acrescentar(_CARDS, [novo])
        del _CARDS[:]
        _CARDS.extend(arrumado)
        cid_novo = novo["id"]
    _gravar()
    return cid_novo


def _soltar_travas_mortas():
    soltar = _gancho("soltar_trava_morta")
    if soltar is None:
        return []
    with _TRAVA:
        alvos = [(c.get("id"), c.get("uid"), c.get("pasta")
                  or (c.get("carga") or {}).get("pasta"))
                 for c in _CARDS
                 if c.get("tipo") == Q.SERIE and c.get("estado") != Q.RODANDO
                 and c.get("uid")]
    soltas, vistos = [], set()
    for cid, uid, pasta in alvos:
        if not pasta or (uid, pasta) in vistos:
            continue
        vistos.add((uid, pasta))
        try:
            if soltar(pasta, uid):
                soltas.append(cid)
        except Exception:
            continue
    return soltas


def limpar_fila(com_falhas=False):
    restaurar_quando_solicitada()
    _liberar_pixels_da_selecao()
    soltas = _soltar_travas_mortas()
    with _TRAVA:
        ficam, saem = Q.limpar(_CARDS, com_falhas=com_falhas)
        del _CARDS[:]
        _CARDS.extend(ficam)
        falhas = [c for c in _CARDS if Q.pede_confirmacao_no_limpar(c)]
        parciais = [c for c in falhas if c.get("estado") == Q.PARCIAL]
        for cid in soltas:
            k = _pelo_id(cid)
            if k >= 0:
                c2 = dict(_CARDS[k])
                c2["trava_solta"] = True
                _CARDS[k] = c2
        complemento = len([c for c in _CARDS if c.get("estado") == Q.PARCIAL
                           and Q.tem_complemento_pendente(c)])
    _gravar()
    return {"tirados": len(saem), "travas_soltas": len(soltas),
            "falhas_restantes": len(falhas),
            "parciais_restantes": len(parciais),
            "esperam_complemento": complemento,
            "frase": frase_do_limpar(len(saem), len(soltas))}


def frase_do_limpar(tirados, soltas):
    partes = [u"%d cartão tirado" % tirados if tirados == 1
              else u"%d cartões tirados" % tirados]
    if soltas:
        partes.append(u"%d trava solta" % soltas if soltas == 1
                      else u"%d travas soltas" % soltas)
    return u", ".join(partes)


_PREFERENCIA = (Q.RODANDO, Q.ESPERANDO, Q.PULADO)


def _indice_da_serie(uid, pasta=u"", estados=_PREFERENCIA, executor=Q.LOTE, estudo=False):
    if not uid:
        return -1
    vis = _visiveis()
    for estado in estados:
        for c in vis:
            if (c.get("tipo") == Q.SERIE and Q.executor(c) == executor
                    and c.get("estado") == estado and e_estudo(c) == bool(estudo)
                    and Q.mesma_serie(c, uid, pasta)):
                for k, bruto in enumerate(_CARDS):
                    if bruto is c:
                        return k
    return -1


def estudo_na_fila(uid, pasta):
    """Estado e frase do cartão que leva a série como estudo, ou None. O que corre ou espera vale mais que o já encerrado."""
    with _TRAVA:
        k = _indice_da_serie(uid, pasta, (Q.RODANDO, Q.ESPERANDO), estudo=True)
        if k < 0:
            encerrados = [j for j, c in enumerate(_CARDS) if c.get("tipo") == Q.SERIE and e_estudo(c) and Q.mesma_serie(c, uid, pasta)]
            k = max(encerrados, key=lambda j: float(_CARDS[j].get("fim") or 0), default=-1)
        if k < 0:
            return None
        c = _CARDS[k]
        tela = radai_falhas.frase_da_tela(c.get("mensagem"), False) if c.get("estado") == Q.FALHOU else u""
        return dict(estado=c.get("estado"), tela=tela)


def assumir(uid, pasta=u"", permitidos=None, estudo=False):
    if not uid:
        return None
    with _TRAVA:
        k = _indice_da_serie(uid, pasta, (Q.ESPERANDO, Q.PULADO), estudo=estudo)
        if k < 0 or not _autorizado_para_executar(_CARDS[k], permitidos):
            return False
        _fechar_rodando_do_lote(u"terminou sem desfecho registrado")
        c2 = dict(_CARDS[k])
        c2["estado"] = Q.RODANDO
        c2["fim"] = 0
        c2["comecou"] = _agora()
        if not c2.get("complemento"):
            c2["mensagem"] = u""
        _CARDS[k] = c2
    _gravar()
    return True


def _fechar_rodando_do_lote(mensagem):
    mudou = False
    for k, c in enumerate(_CARDS):
        if Q.e_do_lote(c) and c.get("estado") == Q.RODANDO:
            c2 = Q.terminar(c, Q.FALHOU)
            c2["mensagem"] = mensagem
            _CARDS[k] = c2
            mudou = True
    return mudou


def fechar_rodando_do_lote(mensagem):
    with _TRAVA:
        mudou = _fechar_rodando_do_lote(mensagem)
    if mudou:
        _gravar()


def _frase_da_memoria(pendentes):
    partes = []
    for p in pendentes or ():
        try:
            partes.append(u"%s (pedia %.1f GiB, havia %.1f GiB)"
                          % (p.get("task"), float(p.get("pedia_gib") or 0),
                             float(p.get("livre_gib") or 0)))
        except (TypeError, ValueError):
            partes.append(u"%s" % p.get("task"))
    return (u"ficou de fora por falta de memória: %s; a estação tenta de novo "
            u"a cada hora ociosa" % u", ".join(partes))


def _pendentes_limpos(pendentes):
    fora = []
    for p in pendentes or ():
        if not isinstance(p, dict) or not p.get("task"):
            continue
        d = {"task": u"%s" % p["task"]}
        for k in ("pedia_gib", "livre_gib"):
            try:
                d[k] = round(float(p.get(k)), 2)
            except (TypeError, ValueError):
                d[k] = None
        fora.append(d)
    return fora


def _parcial_antiga_so_anatomica(card):
    """A 8.30.20 gravava uma ROI vazia como parcial mesmo depois de entregar o arquivo."""
    import re
    if (card.get("estado") != Q.PARCIAL or card.get("tipo") != Q.SERIE or
            card.get("faltou") or card.get("motivo") or card.get("nao_contornavel") or
            card.get("pendentes_por_memoria") or card.get("complemento") or Q.executor(card) == Q.NEURO):
        return False
    msg = card.get("mensagem") or ""
    return len(msg) < 240 and bool(re.fullmatch(
        r"(?:ROI sem contorno válido|SNC em RM: ROI sem volume): [\w-]+(?:, [\w-]+)*", msg))


def _aplicar_desfecho(c, estado, ja_concluida=False, faltou=None,
                      sem_estrutura=None, nao_contornavel=u"", mensagem=u"",
                      pendentes=None, parcial=u"", lados=None, corrigidas=None):
    pendentes = _pendentes_limpos(pendentes)
    era_complemento = bool(c.get("complemento"))
    if estado in ("feito", Q.PRONTO) and (faltou or pendentes or parcial):
        estado = Q.PARCIAL
    if estado == "feito":
        estado = Q.PRONTO
    if estado == "skipped":
        estado = Q.PULADO
    c2 = Q.terminar(c, estado)
    c2.pop("andamento", None)
    for k in ("ja_concluida", "faltou", "sem_estrutura", "nao_contornavel",
              "complemento", "lados", "corrigidas", "entregue_em", "relato"):
        c2.pop(k, None)
    if ja_concluida:
        c2["ja_concluida"] = True
    if nao_contornavel:
        c2["nao_contornavel"] = (u"%s" % nao_contornavel)[:200]
    if faltou:
        c2["faltou"] = [u"%s" % x for x in faltou][:40]
    if sem_estrutura:
        c2["sem_estrutura"] = [u"%s" % x for x in sem_estrutura][:20]
    if lados:
        c2["lados"] = [dict(x) for x in lados]
    if corrigidas:
        c2["corrigidas"] = {str(k): [u"%s" % n for n in v][:60] for k, v in corrigidas.items() if v}
    if c.get("comecou") and estado in Q.TERMINAIS:
        c2["segundos"] = int(max(0.0, _agora() - float(c["comecou"])))
    if estado in (Q.PRONTO, Q.PARCIAL):
        if not ja_concluida:
            c2["entregue_em"] = int(_agora())
        c2["pendentes_por_memoria"] = pendentes
        if pendentes:
            c2["tentativa_complemento"] = _agora()
            c2["mensagem"] = _frase_da_memoria(pendentes)
            if era_complemento:
                c2["mensagem"] = (u"tentou de novo às %s e ainda não coube — "
                                  % _hora() + c2["mensagem"])
        elif era_complemento:
            c2["mensagem"] = (u"completada às %s; substituiu a parcial"
                              % _hora())
        else:
            c2["mensagem"] = mensagem or u""
        if parcial:
            c2["mensagem"] = ((c2["mensagem"] + u" · ")
                              if c2.get("mensagem") else u"") + (
                u"%s" % parcial)[:240]
    else:
        c2["mensagem"] = mensagem or u""
        if not era_complemento:
            c2.pop("pendentes_por_memoria", None)
    return c2


def _anotar_relato(card, details=None):

    if card and (card.get("estado") in (Q.PARCIAL, Q.FALHOU) or (details and card.get("estado") == Q.PRONTO)):
        try:
            import radai_failure_report
            relato = radai_failure_report.report_result(card, details)
        except Exception:
            relato = None
        if relato:
            card["relato"] = relato


def _esquecer_lados_antigos(novo):
    # GUARDA: a série refeita substitui o RTSTRUCT; o aviso do cartão anterior falava do arquivo que saiu.
    if novo.get("entregue_em"):
        for c in _CARDS:
            if c is not novo and c.get("uid") == novo.get("uid") and e_estudo(c) == e_estudo(novo):
                c.pop("lados", None)
                c.pop("corrigidas", None)


def marcar(uid, estado, pasta=u"", ja_concluida=False, faltou=None,
           sem_estrutura=None, nao_contornavel=u"", mensagem=u"",
           pendentes=None, parcial=u"", diagnostico=None, lados=None, corrigidas=None, estudo=False):
    with _TRAVA:
        k = _indice_da_serie(uid, pasta, estudo=estudo)
        if k >= 0:
            _CARDS[k] = _aplicar_desfecho(
                _CARDS[k], estado, ja_concluida=ja_concluida, faltou=faltou,
                sem_estrutura=sem_estrutura, nao_contornavel=nao_contornavel,
                mensagem=mensagem, pendentes=pendentes, parcial=parcial, lados=lados, corrigidas=corrigidas)
            _esquecer_lados_antigos(_CARDS[k])
        terminal = _CARDS[k] if k >= 0 else None
    _anotar_relato(terminal, diagnostico)
    _gravar()
    return cards()


def remover(uid, pasta=u"", estudo=False):
    with _TRAVA:
        k = _indice_da_serie(uid, pasta, estudo=estudo)
        if k >= 0:
            del _CARDS[k]
    _gravar()
    return cards()


def proxima_esperando(excluir=(), permitidos=None):
    _validar_restauradas(permitidos)
    fora = set(excluir or ())
    with _TRAVA:
        for c in _visiveis():
            if not Q.e_do_lote(c) or c.get("estado") != Q.ESPERANDO:
                continue
            if _chave_da_serie(c) in fora or not _autorizado_para_executar(c, permitidos):
                continue
            carga = c.get("carga")
            if carga:
                return dict(carga)
    return None


def ainda_esperando(uid, pasta=u"", estudo=False):
    with _TRAVA:
        k = _indice_da_serie(uid, pasta, (Q.ESPERANDO, Q.PULADO), estudo=estudo)
        return k >= 0 and _autorizado_para_executar(_CARDS[k])


def skipped(uid, dono=u"", motivo=u"", estudo=False):
    with _TRAVA:
        for k, c in enumerate(_CARDS):
            if e_estudo(c) == bool(estudo):
                _CARDS[k] = Q.marcar_pulado([c], uid, dono=dono or u"outra estação", motivo=motivo)[0]
    _gravar()
    return cards()


def troca_de_paciente(livre=None, permitidos=None):
    with _TRAVA:
        candidatos = [(_chave_da_serie(c), dict(c.get("carga") or {}))
                      for c in _CARDS
                      if c.get("tipo") == Q.SERIE and c.get("estado") == Q.PULADO
                      and _autorizado_para_executar(c, permitidos)]
    escolhidos = set()
    for chave, carga in candidatos:
        if livre is None:
            escolhidos.add(chave)
            continue
        try:
            if livre(carga or {"uid": chave[0], "pasta": chave[1]}):
                escolhidos.add(chave)
        except Exception:
            continue
    voltaram = []
    with _TRAVA:
        for k, c in enumerate(_CARDS):
            if (c.get("tipo") == Q.SERIE and c.get("estado") == Q.PULADO
                    and _chave_da_serie(c) in escolhidos):
                _CARDS[k] = Q.reativar_pulados([c])[0]
                voltaram.append(_chave_da_serie(c))
    if voltaram:
        _gravar()
    return voltaram


def vigia_na_fila(itens, total=None):
    itens = [dict(i) for i in (itens or ()) if i and i.get("uid")]
    with _TRAVA:
        rodando = set(c.get("uid") for c in _CARDS
                      if Q.e_do_vigia(c) and c.get("estado") == Q.RODANDO)
        itens = [i for i in itens if i["uid"] not in rodando]
        total_anterior = _VIGIA_NA_FILA.get("total", 0)
        _VIGIA_NA_FILA["total"] = int(total if total is not None
                                      else len(itens))
        quero = itens[:TETO_DO_VIGIA_NA_TELA]
        velhos = dict((c.get("uid"), c) for c in _CARDS
                      if Q.e_do_vigia(c) and c.get("estado") == Q.ESPERANDO)
        resto = [c for c in _CARDS
                 if not (Q.e_do_vigia(c) and c.get("estado") == Q.ESPERANDO)]
        novos = []
        for i in quero:
            c = velhos.get(i["uid"])
            if c is None:
                c = Q.novo_card(Q.SERIE, rotulo=i.get("rotulo") or u"",
                                uid=i["uid"], pasta=i.get("pasta") or u"",
                                origem=Q.VIGIA)
                c["criado"] = _agora()
            else:
                c = dict(c)
                c["rotulo"] = i.get("rotulo") or c.get("rotulo") or u""
                c["pasta"] = i.get("pasta") or c.get("pasta") or u""
            if i.get("identificacao"):
                c["carga"] = dict(c.get("carga") or {}, **i["identificacao"])
            if i.get("mensagem"):
                c["mensagem"] = sem_caminho(u"%s" % i["mensagem"])[:200]
            novos.append(c)
        arrumado = Q.ordenar(resto + novos)
        mudou = total_anterior != _VIGIA_NA_FILA["total"] or arrumado != _CARDS
        if mudou:
            _CARDS[:] = arrumado
    if mudou:
        _mudou()
    return len(quero)



def _do_watcher(uid):
    return next((k for k, c in enumerate(_CARDS) if Q.e_do_watcher(c) and c.get("uid") == uid), -1)


def watcher_na_fila(itens, total=None):
    """Os cartões do Watcher em espera, na ordem do trabalho. Cada item: uid, rotulo, pasta, rodada, passos, identificacao.

    A série que já tem cartão, aberto ou fechado, conserva o id: passo novo reabre o cartão dela.
    """
    itens = [dict(i) for i in (itens or ()) if i and i.get("uid")]
    with _TRAVA:
        antes = _WATCHER_NA_FILA["total"], list(_CARDS)
        _WATCHER_NA_FILA["total"] = int(len(itens) if total is None else total)
        velhos = {c.get("uid"): c for c in _CARDS if Q.e_do_watcher(c)}
        quero = [i for i in itens if (velhos.get(i["uid"]) or {}).get("estado") != Q.RODANDO][:TETO_DO_VIGIA_NA_TELA]
        uids = {i["uid"] for i in quero}
        resto = [c for c in _CARDS if not (Q.e_do_watcher(c) and (c.get("uid") in uids or c.get("estado") == Q.ESPERANDO))]
        novos = []
        for i in quero:
            c = velhos.get(i["uid"])
            if c is None:
                c = Q.novo_card(Q.SERIE, uid=i["uid"], origem=Q.WATCHER, extra={"criado": _agora()})
            elif c.get("estado") != Q.ESPERANDO:
                c = Q.terminar(c, Q.ESPERANDO)
            c = dict(c, rotulo=i.get("rotulo") or c.get("rotulo") or u"", pasta=i.get("pasta") or c.get("pasta") or u"",
                     rodada=int(i.get("rodada") or 0), passos=[dict(p) for p in i.get("passos") or ()],
                     mensagem=sem_caminho(i.get("mensagem") or u"")[:200])
            c.pop("andamento", None)
            if i.get("identificacao"):
                c["carga"] = dict(c.get("carga") or {}, **i["identificacao"])
            novos.append(c)
        _CARDS[:] = Q.ordenar(resto + novos)
        mudou = antes != (_WATCHER_NA_FILA["total"], _CARDS)
    if mudou:
        _mudou()
    return len(quero)


def watcher_passo(uid, cod, estado, mensagem=u""):
    """O passo em curso no cartão da série. `estado`: o do cartão (rodando, esperando, pronto, falhou)."""
    with _TRAVA:
        k = _do_watcher(uid)
        if k < 0:
            return False
        c = dict(_CARDS[k])
        if estado == Q.RODANDO:
            c.update(comecou=_agora(), passo=cod or u"")
        else:
            c.pop("andamento", None)
            c.pop("passo", None)
        c = Q.terminar(c, estado)
        c["mensagem"] = sem_caminho(mensagem)[:200]
        _CARDS[k] = c
        fechados = sorted((x for x in _CARDS if Q.e_do_watcher(x) and x.get("estado") in Q.TERMINAIS),
                          key=lambda x: x.get("fim") or 0)[:-TETO_DO_VIGIA_NA_TELA]
        _CARDS[:] = Q.ordenar([x for x in _CARDS if not any(x is f for f in fechados)])
    _mudou()
    return True


def watcher_andamento(uid, andamento):
    with _TRAVA:
        k = _do_watcher(uid)
        if k < 0 or _CARDS[k].get("estado") != Q.RODANDO or _CARDS[k].get("andamento") == andamento:
            return False
        _CARDS[k] = dict(_CARDS[k], andamento=dict(andamento))
    _mudou()
    return True


def espera_da_serie(uid, origem):
    """A fila pode desconhecer a execução direta ou a fila de outra estação."""
    executor = Q.VIGIA if origem == "vigia" else Q.LOTE
    with _TRAVA:
        for c in reversed(_CARDS):
            if (c.get("uid") == uid and Q.executor(c) == executor
                    and c.get("estado") == Q.RODANDO):
                criado, inicio = c.get("criado"), c.get("comecou")
                if criado is not None and inicio is not None:
                    return round(max(0.0, inicio - criado), 4)
    return None


def progresso_vigia(uid, nomes, estado):
    """Progresso volátil. A consulta da tela não relê o acervo."""
    with _TRAVA:
        for c in _CARDS:
            if c.get("uid") != uid or not Q.e_do_vigia(c) or c.get("estado") != Q.RODANDO:
                continue
            atual = dict(c.get("andamento") or {})
            tarefas = dict(atual.get("tarefas") or {})
            for nome in nomes:
                if estado == "queued":
                    tarefas.setdefault(nome, estado)
                else:
                    tarefas[nome] = estado
                if estado == "running":
                    atual["etapa"] = {"__pos": "Pós-processamento", "__gravar": "Gravando estruturas"}.get(nome, nome)
            atual.update(tarefas=tarefas, entrega=True)
            c["andamento"] = atual
            break
        else:
            return
    _mudou()


def vigia_comecou(uid, rotulo=u"", pasta=u"", identificacao=None):
    if not uid:
        return None
    with _TRAVA:
        for k, c in enumerate(_CARDS):
            if (Q.e_do_vigia(c) and c.get("estado") == Q.RODANDO):
                c2 = Q.terminar(c, Q.FALHOU)
                c2["mensagem"] = u"terminou sem desfecho registrado"
                _CARDS[k] = c2
        alvo = None
        for k, c in enumerate(_CARDS):
            if (Q.e_do_vigia(c) and c.get("estado") == Q.ESPERANDO
                    and c.get("uid") == uid):
                alvo = k
                break
        if alvo is None:
            c = Q.novo_card(Q.SERIE, rotulo=rotulo or u"", uid=uid,
                            pasta=pasta or u"", origem=Q.VIGIA)
            _CARDS.append(c)
            alvo = len(_CARDS) - 1
        c2 = dict(_CARDS[alvo])
        if identificacao:
            c2["carga"] = dict(c2.get("carga") or {}, **identificacao)
        c2["estado"] = Q.RODANDO
        c2["comecou"] = _agora()
        if rotulo:
            c2["rotulo"] = rotulo
        if pasta:
            c2["pasta"] = pasta
        _CARDS[alvo] = c2
        cid = c2["id"]
        arrumado = Q.ordenar(_CARDS)
        del _CARDS[:]
        _CARDS.extend(arrumado)
    _gravar()
    return cid


VIGIA_VOLTA = "volta"


def vigia_terminou(uid, estado, mensagem=u"", faltou=None, pendentes=None,
                   ja_concluida=False, parcial=u"", sem_estrutura=None, diagnostico=None, lados=None, corrigidas=None):
    with _TRAVA:
        k = -1
        for i, c in enumerate(_CARDS):
            if (Q.e_do_vigia(c) and c.get("estado") == Q.RODANDO
                    and c.get("uid") == uid):
                k = i
                break
        if k < 0:
            return False
        if estado == VIGIA_VOLTA:
            del _CARDS[k]
        else:
            _CARDS[k] = _aplicar_desfecho(
                _CARDS[k], estado, faltou=faltou, mensagem=mensagem,
                pendentes=pendentes, ja_concluida=ja_concluida,
                parcial=parcial, sem_estrutura=sem_estrutura, lados=lados, corrigidas=corrigidas)
            _esquecer_lados_antigos(_CARDS[k])
        terminal = None if estado == VIGIA_VOLTA else _CARDS[k]
    _anotar_relato(terminal, diagnostico)
    _gravar()
    return True


_FECHAR_AO_FIM = {"pedido": False, "desde": 0.0}


def pedir_fechar_ao_fim(sim=True):
    with _VEZ_COND:
        _FECHAR_AO_FIM["pedido"] = bool(sim)
        _FECHAR_AO_FIM["desde"] = _agora() if sim else 0.0
    return bool(sim)


def reservar_manutencao_ociosa():
    with _VEZ_COND:
        if _FECHAR_AO_FIM["pedido"] or _VEZ["dono"]:
            return False
        _FECHAR_AO_FIM.update(pedido=True, desde=_agora())
        return True


def fechando_ao_fim():
    with _VEZ_COND:
        return bool(_FECHAR_AO_FIM["pedido"])


_VEZ_COND = threading.Condition(threading.Lock())
_VEZ = {"dono": None, "lote_quer": False, "desde": 0.0, "turno_ate": 0.0, "esperando": []}
PEDIDO_DO_TURNO_S = 10.0


def quem_tem_a_vez():
    with _VEZ_COND:
        return {"dono": _VEZ["dono"], "lote_quer": bool(_VEZ["lote_quer"]),
                "desde": _VEZ["desde"], "ticket": _VEZ.get("ticket")}


def tentar_a_vez(quem):
    with _VEZ_COND:
        if not _pode_conceder(quem):
            return False
        if _VEZ["dono"] not in (None, quem):
            return False
        if quem == Q.VIGIA and _VEZ["lote_quer"]:
            return False
        if _VEZ["dono"] == quem:
            return True
        _VEZ["dono"] = quem
        _VEZ["desde"] = _agora()
    _mudou(ocupacao=True)
    return True


def querer_a_vez(quem=Q.LOTE):
    with _VEZ_COND:
        if quem == Q.LOTE:
            _VEZ["lote_quer"] = True
        elif quem == Q.VIGIA:
            # GUARDA: vence sozinho. O turno renova enquanto quer; parado ou encerrado, ele não pode barrar o Watcher.
            _VEZ["turno_ate"] = _agora() + PEDIDO_DO_TURNO_S


def _alguem_quer():
    if (_VEZ["lote_quer"] or _VEZ.get("esperando") or _VEZ.get("turno_ate", 0) > _agora()
            or _FECHAR_AO_FIM["pedido"] or _NEURO_PAUSA or _ESCOPO_DEDICADO is not None):
        return True
    primeiro = _primeiro_manual()
    return bool(primeiro and Q.executor(primeiro) == Q.NEURO)


def querem_a_vez():
    """True quando alguém espera o Watcher soltar a vez. Cartão que a pessoa ainda não iniciou não conta."""
    with _VEZ_COND:
        return _alguem_quer()


def esperar_a_vez(quem=Q.LOTE, parar=None, passo_s=0.5, ao_esperar=None):
    with _VEZ_COND:
        _VEZ.setdefault("esperando", []).append(quem)
    try:
        return _esperar_a_vez(quem, parar, passo_s, ao_esperar)
    finally:
        with _VEZ_COND:
            _VEZ["esperando"].remove(quem)


def _esperar_a_vez(quem, parar, passo_s, ao_esperar):
    avisou = False
    with _VEZ_COND:
        if quem == Q.LOTE:
            _VEZ["lote_quer"] = True
        while not _pode_conceder(quem):
            if parar is not None:
                try:
                    if parar():
                        if quem == Q.LOTE:
                            _VEZ["lote_quer"] = False
                        _VEZ_COND.notify_all()
                        return False
                except Exception:
                    pass
            if not avisou and ao_esperar is not None:
                avisou = True
                dono = _VEZ["dono"]
                _VEZ_COND.release()
                try:
                    ao_esperar(dono)
                except Exception:
                    pass
                finally:
                    _VEZ_COND.acquire()
                continue
            _VEZ_COND.wait(passo_s)
        if parar is not None and parar():
            if quem == Q.LOTE:
                _VEZ["lote_quer"] = False
            return False
        _VEZ["dono"] = quem
        _VEZ["desde"] = _agora()
    _mudou(ocupacao=True)
    return True


def soltar_a_vez(quem):
    if quem == Q.NEURO:
        return False
    with _VEZ_COND:
        mudou = _VEZ["dono"] == quem
        if mudou:
            _VEZ["dono"] = None
            _VEZ["desde"] = 0.0
        if quem == Q.LOTE:
            _VEZ["lote_quer"] = False
        elif quem == Q.VIGIA:
            _VEZ["turno_ate"] = 0.0
        _VEZ_COND.notify_all()
    if mudou:
        _mudou(ocupacao=True)


def avisar_espera(mensagem=FRASE_ESPERA_O_VIGIA):
    with _TRAVA:
        for k, c in enumerate(_CARDS):
            if Q.e_do_lote(c) and c.get("estado") == Q.ESPERANDO:
                c2 = dict(c)
                c2["mensagem"] = mensagem
                _CARDS[k] = c2
                break


def apagar_aviso_de_espera():
    with _TRAVA:
        for k, c in enumerate(_CARDS):
            if (Q.e_do_lote(c) and c.get("estado") == Q.ESPERANDO
                    and c.get("mensagem") in (FRASE_ESPERA_O_VIGIA, FRASE_ESPERA_O_WATCHER, FRASE_ESPERA_A_ESCALA)):
                c2 = dict(c)
                c2["mensagem"] = u""
                _CARDS[k] = c2


def complemento_na_vez(livre_gib, agora=None, intervalo_s=None):
    agora = _agora() if agora is None else agora
    intervalo_s = (INTERVALO_DO_COMPLEMENTO_S if intervalo_s is None
                   else intervalo_s)
    with _TRAVA:
        for c in _visiveis():
            if c.get("estado") != Q.PARCIAL or not Q.tem_complemento_pendente(c):
                continue
            ultima = float(c.get("tentativa_complemento") or 0)
            if agora - ultima < intervalo_s:
                continue
            pedia = max([float(p.get("pedia_gib") or 0)
                         for p in c.get("pendentes_por_memoria") or ()] or [0])
            if livre_gib is None or float(livre_gib) < pedia:
                continue
            carga = dict(c.get("carga") or {})
            carga.setdefault("uid", c.get("uid"))
            carga.setdefault("pasta", c.get("pasta"))
            if not carga.get("pasta"):
                continue
            return dict(c)
    return None


def preparar_complemento(cid):
    with _TRAVA:
        k = _pelo_id(cid)
        if k < 0:
            return None
        c = _CARDS[k]
        if c.get("estado") != Q.PARCIAL or not Q.tem_complemento_pendente(c):
            return None
        carga = dict(c.get("carga") or {})
        carga.setdefault("uid", c.get("uid"))
        carga.setdefault("pasta", c.get("pasta"))
        if Q.executor(c) == Q.VIGIA:
            carga.setdefault("modo", "auto")
        carga["substituir"] = True
        carga["complemento_de_memoria"] = [
            p.get("task") for p in c.get("pendentes_por_memoria") or ()]
        c2 = Q.terminar(c, Q.ESPERANDO)
        c2["executor"] = Q.LOTE
        c2["carga"] = carga
        c2["pasta"] = carga.get("pasta") or u""
        c2["complemento"] = True
        c2["tentativa_complemento"] = _agora()
        c2["mensagem"] = (u"tentando de novo a task que ficou de fora "
                          u"(%s)" % _hora())
        _CARDS[k] = c2
        arrumado = Q.ordenar(_CARDS)
        del _CARDS[:]
        _CARDS.extend(arrumado)
        fora = dict(carga)
    _gravar()
    return fora


def _nomes_do_rs(pasta, uid):
    try:
        nomes = os.listdir(pasta)
    except OSError:
        return []
    try:
        import radai_sets
        return list(radai_sets.arquivos_da_serie(nomes, uid))
    except Exception:
        cauda = u"_%s.dcm" % (u"%s" % uid)[-8:].lower()
        return [n for n in nomes
                if n.startswith(u"RS_RadAI_") and n.lower().endswith(cauda)]


def _sincroniza(caminho):
    try:
        import radai_archive
        nuvem, _motivo = radai_archive.em_pasta_sincronizada(caminho)
        return bool(nuvem)
    except Exception:
        return False


def copiar_entrega(uid, pasta=u"", estudo=False):
    if estudo:
        return {"copiados": 0, "erros": []}
    with _TRAVA:
        k = _indice_da_serie(uid, pasta, Q.TERMINAIS + (Q.RODANDO,))
        if k < 0:
            return {"copiados": 0, "erros": []}
        c = _CARDS[k]
        destinos = list(c.get("copiar_rs_para") or ())
        origem = c.get("pasta") or (c.get("carga") or {}).get("pasta") or pasta
        cid = c.get("id")
    if not destinos or c.get("estado") not in (Q.PRONTO, Q.PARCIAL):
        return {"copiados": 0, "erros": []}
    nomes = _nomes_do_rs(origem, uid)
    erros, copiados = [], 0
    if not nomes:
        erros.append(u"nenhum RTSTRUCT RadAI desta série ao lado dela")
    for destino in destinos:
        if not nomes:
            break
        if os.path.normcase(os.path.abspath(destino)) == \
                os.path.normcase(os.path.abspath(origem)):
            continue
        if not os.path.isdir(destino):
            erros.append(u"a pasta de cópia não existe mais")
            continue
        if _sincroniza(destino):
            erros.append(u"a pasta de cópia sincroniza com a nuvem: não copio "
                         u"dado de paciente para ela")
            continue
        for n in nomes:
            alvo = os.path.join(destino, n)
            tmp = alvo + u".copiando"
            try:
                shutil.copy2(os.path.join(origem, n), tmp)
                os.replace(tmp, alvo)
                copiados += 1
            except OSError as e:
                erros.append(u"não copiei um RTSTRUCT (%s)" % type(e).__name__)
                try:
                    os.remove(tmp)
                except OSError:
                    pass
    with _TRAVA:
        k = _pelo_id(cid)
        if k >= 0:
            c2 = dict(_CARDS[k])
            frase = (u"RTSTRUCT copiado para %d pasta(s)"
                     % len([d for d in destinos if os.path.isdir(d)])
                     if copiados else u"")
            if erros:
                frase = (frase + u"; " if frase else u"") + erros[0]
            if frase:
                c2["mensagem"] = ((c2.get("mensagem") or u"") + u" · "
                                  if c2.get("mensagem") else u"") + frase
            _CARDS[k] = c2
    _gravar()
    return {"copiados": copiados, "erros": erros}


def pasta_da_fila():
    alt = (os.environ.get(VARIAVEL_DA_PASTA) or u"").strip().strip('"')
    if alt:
        return alt
    # GUARDA: acervo isolado (bateria, prova) isola a fila junto; sem isso o teste grava no C: de quem roda.
    acervo = (os.environ.get("RADAI_CALIB_DIR") or u"").strip().strip('"')
    if acervo:
        return os.path.join(acervo, u"fila")
    disco = (os.environ.get("SystemDrive") or u"C:").rstrip(u"\\/")
    return os.path.join(disco + os.sep, u"RADIOTERAPIA_AI", u"fila")


def arquivo_da_fila():
    return os.path.join(pasta_da_fila(), NOME_DO_ARQUIVO)


def arquivo_do_indice():
    try:
        import radai_archive
        return str(radai_archive.raiz() / NOME_DO_INDICE)
    except Exception:
        return u""


def estado_da_gravacao():
    return {"ligada": bool(_PERSISTIR["ligada"]),
            "erro": _PERSISTIR["erro"], "gravacoes": _PERSISTIR["gravacoes"]}


# GUARDA: so o que nao identifica o paciente vai para o arquivo da fila; o resto mora no indice do acervo.
ESCOLHA_PERSISTIDA = ("modo", "tasks", "protocolos", "protocolos_3d",
                      "comparacao", "oar_fora", "vertebras_alvo", "vertebras_so_marcadas", "so_achados", "pelve_c19", "mama_drenagens", "substituir", "so_pos",
                      "modalidade", "tasks_extra", "motores_extra", "topo",
                      "estudos", "complemento_de_memoria",
                      "protocolo_proprio", "achado_declarado", "acabamento", "fast_nivel", "fast_tc_mm", "esforco", "so_pos_base_mm", "so_pos_body_ultra",
                      "anatomia_geral_full", "tasks_marcadas", "personalizado_derivado",
                      "estudo_anatomico", "pelve_do_estudo", "do_zero", "sem_corrigidas")
CAMPOS_DO_ARQUIVO = ("id", "tipo", "origem", "executor", "estado", "uid",
                     "fim", "criado", "dono", "pendentes_por_memoria",
                     "tentativa_complemento", "ja_concluida",
                     "complemento", "trava_solta", "iniciar_pedido", "entregue_em", "terminou_em", "relato",
                     "neuro_key", "neuro_fingerprint", "neuro_cancel", "neuro_manual",
                     "neuro_progress", "neuro_modelos", "neuro_desfecho")
CAMPOS_DO_INDICE = ("pasta", "rotulo", "copiar_rs_para", "mensagem", "motivo",
                    "faltou", "sem_estrutura", "nao_contornavel", "lados", "corrigidas")


def _ao_arquivo(c):
    d = dict((k, c.get(k)) for k in CAMPOS_DO_ARQUIVO if k in c)
    escolha = {}
    for k in ESCOLHA_PERSISTIDA:
        v = (c.get("carga") or {}).get(k)
        # GUARDA: a lista vazia também se grava; sem ela, o pedido relido passa por marcação antiga.
        if v not in (None, u"", [], {}) or (k == "tasks_marcadas" and v is not None):
            escolha[k] = v
    if escolha:
        d["escolha"] = escolha
    return d


def _ao_indice(c):
    if Q.executor(c) == Q.NEURO:
        return {}
    d = dict((k, c.get(k)) for k in CAMPOS_DO_INDICE if c.get(k))
    carga = dict(c.get("carga") or {})
    for k in ESCOLHA_PERSISTIDA:
        carga.pop(k, None)
    if carga:
        d["carga"] = carga
    return d


def _persistiveis():
    return [c for c in _CARDS
            if not Q.e_do_watcher(c) and not (Q.e_do_vigia(c) and c.get("estado") == Q.ESPERANDO)]


def _escrever_json(caminho, dado):
    pasta = os.path.dirname(caminho)
    if pasta and not os.path.isdir(pasta):
        os.makedirs(pasta)
    tmp = caminho + u".novo"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(dado, f, ensure_ascii=False, indent=0)
    os.replace(tmp, caminho)


def _gravar(notificar=True):
    if notificar:
        _mudou()
    if not _PERSISTIR["ligada"] or _RECUPERACAO_ADIADA:
        return False
    fila_p, indice_p = arquivo_da_fila(), arquivo_do_indice()
    with _GRAVACAO:
        with _TRAVA:
            lista = [dict(c) for c in _persistiveis()]
        if not lista and not os.path.isfile(fila_p):
            return True
        for p in (fila_p, indice_p):
            if not p:
                _PERSISTIR["erro"] = u"o acervo não foi achado"
                return False
            if _sincroniza(p):
                _PERSISTIR["erro"] = (u"a fila não é gravada: a pasta "
                                      u"sincroniza com a nuvem")
                return False
        try:
            _escrever_json(fila_p, {
                "versao": VERSAO_DO_ARQUIVO,
                "gravado": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "cartoes": [_ao_arquivo(c) for c in lista]})
            _escrever_json(indice_p, {
                "versao": VERSAO_DO_ARQUIVO,
                "series": dict((c["id"], _ao_indice(c)) for c in lista)})
        except Exception as e:
            _PERSISTIR["erro"] = u"a fila não foi gravada (%s)" % type(e).__name__
            return False
        _PERSISTIR["erro"] = u""
        _PERSISTIR["gravacoes"] += 1
    return True


def _ler_json(caminho):
    try:
        with io.open(caminho, encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _existe(carga):
    if not isinstance(carga, dict):
        return False
    z = carga.get("zip")
    if z:
        return os.path.isfile(str(z))
    p = carga.get("pasta")
    return bool(p) and os.path.isdir(str(p))


def _achar_pasta(uid, registros=None):
    try:
        import radai_archive
        for reg in registros if registros is not None else radai_archive.ler_acervo():
            if reg.get("uid") == uid and reg.get("pasta") \
                    and os.path.isdir(str(reg["pasta"])):
                return str(reg["pasta"])
    except Exception:
        pass
    achar = _gancho("achar_pasta")
    if achar is not None:
        try:
            p = achar(uid)
            if p and os.path.isdir(str(p)):
                return str(p)
        except Exception:
            pass
    return u""


def restaurar_ao_abrir(log=None):
    global _RECUPERACAO_ADIADA
    import radai_archive
    if any(radai_archive._e_rede(p) for p in (arquivo_da_fila(), arquivo_do_indice()) if p):
        _RECUPERACAO_ADIADA = True
        _PERSISTIR["ligada"] = False
        _PERSISTIR["erro"] = u"A fila está em rede. Abra a fila para carregar os cartões."
        return {"adiada": True}
    return carregar(log=log, conferir_origens=False)


def restaurar_quando_solicitada():
    global _RECUPERACAO_ADIADA
    if not _RECUPERACAO_ADIADA:
        return
    with _RECUPERACAO:
        if not _RECUPERACAO_ADIADA:
            return

        carregar(log=_gancho("log_plugin"), conferir_origens=False, leitura_estrita=True)
        _RECUPERACAO_ADIADA = False


def _ler_metadados(caminho, estrito):
    if not caminho:
        return {}
    if not estrito:
        return _ler_json(caminho)
    try:
        with io.open(caminho, encoding="utf-8-sig") as arquivo:
            dados = json.load(arquivo)
        if not isinstance(dados, dict):
            raise ValueError("invalid queue metadata")
        return dados
    except FileNotFoundError:
        if os.path.isdir(os.path.dirname(caminho)):
            return {}
        raise


def carregar(log=None, conferir_origens=True, leitura_estrita=False):
    fila_p, indice_p = arquivo_da_fila(), arquivo_do_indice()
    for p in (fila_p, indice_p):
        if p and _sincroniza(p):
            _PERSISTIR["ligada"] = False
            _PERSISTIR["erro"] = (u"a fila não é gravada: a pasta sincroniza "
                                  u"com a nuvem")
            if log:
                log(u"fila: NAO gravo a fila em disco -- %s sincroniza com a "
                    u"nuvem" % os.path.dirname(p))
            return {"voltaram": 0, "falharam": 0, "nao_encontradas": 0}
    dado = _ler_metadados(fila_p, leitura_estrita)
    indice = {}
    if dado.get("cartoes"):
        indice = _ler_metadados(indice_p, leitura_estrita).get("series") or {}
    _PERSISTIR.update(ligada=True, erro=u"")
    voltaram, falharam, sumidas, soltar = [], 0, 0, []
    retomadas = 0
    for e in dado.get("cartoes") or ():
        if not isinstance(e, dict) or not e.get("id"):
            continue
        estado = e.get("estado")
        ind = indice.get(e["id"]) or {}
        # GUARDA: a entregue com lado a conferir volta à fila; as outras entregues ficam fora dela ao abrir.
        if estado not in Q.ESTADOS or (estado == Q.PRONTO and not ind.get("lados")):
            continue
        # GUARDA: card do rastreio pulmonar gravado por versão anterior; nenhum executor desta versão o tira da fila.
        if e.get("tipo") == "lung_screening":
            continue
        if Q.executor(e) == Q.VIGIA and estado == Q.ESPERANDO:
            continue
        # GUARDA: o turno aberto acaba com o processo que o abriu; o card dele nao volta como turno a abrir nem como falha.
        if Q.e_turno(e) and estado == Q.RODANDO:
            continue
        c = dict(e)
        if not conferir_origens and Q.e_turno(c):
            c["iniciar_pedido"] = False
        for k in CAMPOS_DO_INDICE:
            if ind.get(k):
                c[k] = ind[k]
        if _parcial_antiga_so_anatomica(c):
            continue
        carga = dict(ind.get("carga") or {})
        carga.update(e.get("escolha") or {})
        c.pop("escolha", None)
        if c.get("tipo") == Q.SERIE:
            carga.setdefault("uid", c.get("uid"))
            if c.get("pasta"):
                carga.setdefault("pasta", c.get("pasta"))
        c["carga"] = carga
        if Q.executor(c) == Q.NEURO:
            c["rotulo"] = u"NEURO RT"
            modelos = _modelos_neuro_validos(c.pop("neuro_modelos", None))
            if modelos:
                c["neuro_modelos"] = modelos
            if "neuro_progress" in c:
                c["neuro_progress"] = _progresso_neuro(c["neuro_progress"])
            if estado in Q.NA_ESPERA or estado == Q.RODANDO:
                c = _encerrar_modelos_neuro(c, "interrupted")
        else:
            c.setdefault("rotulo", u"série …%s" % str(c.get("uid") or u"")[-8:])
        c.setdefault("mensagem", u"")
        if estado == Q.RODANDO:
            pode_retomar = False
            if Q.e_do_lote(c) or Q.e_do_vigia(c):
                import radai_rotas
                try:
                    pode_retomar = radai_rotas.Livro(radai_rotas.arquivo(), "").retomar(c.get("uid"))
                except (OSError, radai_rotas.sqlite3.Error) as exc:
                    if log:
                        log("Recuperação de tarefa indisponível (%s)." % type(exc).__name__)
            if pode_retomar:
                c = Q.terminar(c, Q.ESPERANDO)
                c.update(dono="", mensagem="", segundos=None)
                retomadas += 1
            else:
                c = Q.terminar(c, Q.FALHOU)
                c["mensagem"] = FRASE_FECHOU_NO_MEIO
                falharam += 1
            c["executor"] = Q.executor(c)
            if conferir_origens:
                soltar.append(c)
        if not conferir_origens and c.get("tipo") == Q.SERIE and Q.executor(c) != Q.NEURO:
            c["_origem_restaurada"] = True
        if (conferir_origens and c.get("tipo") == Q.SERIE and Q.executor(c) != Q.NEURO
                and not _existe(carga)):
            achada = _achar_pasta(c.get("uid"))
            if achada:
                carga["pasta"] = achada
                c["pasta"] = achada
            else:
                c = Q.terminar(c, Q.FALHOU)
                c["mensagem"] = FRASE_NAO_ENCONTRADA
                c.pop("pendentes_por_memoria", None)
                sumidas += 1
        if Q.executor(c) == Q.NEURO and estado in Q.NA_ESPERA:
            c = Q.terminar(c, Q.FALHOU)
            c["mensagem"] = FRASE_FECHOU_NO_MEIO
        voltaram.append(c)
    with _TRAVA:
        presentes = set(c.get("id") for c in _CARDS)
        for c in voltaram:
            if c.get("id") not in presentes:
                _CARDS.append(c)
        arrumado = Q.ordenar(_CARDS)
        del _CARDS[:]
        _CARDS.extend(arrumado)
    soltas = 0
    pegar = _gancho("soltar_trava_morta")
    for c in soltar:
        p = c.get("pasta") or (c.get("carga") or {}).get("pasta")
        if pegar is not None and p and c.get("uid"):
            try:
                if pegar(p, c["uid"]):
                    soltas += 1
            except Exception:
                pass
    if conferir_origens or falharam or retomadas:
        _gravar()
    if log and voltaram:
        log(u"fila: %d cartao(oes) voltaram do disco (%d fechados no meio, "
            u"%d serie(s) nao encontrada(s), %d trava(s) desta maquina "
            u"solta(s))" % (len(voltaram), falharam, sumidas, soltas))
    return {"voltaram": len(voltaram), "falharam": falharam,
            "nao_encontradas": sumidas, "travas_soltas": soltas}


def ao_fechar():
    _liberar_pixels_da_selecao()
    with _TRAVA:
        _CARDS[:] = [c for c in _CARDS if not Q.e_do_watcher(c)]
        for k, c in enumerate(_CARDS):
            if c.get("tipo") == Q.SERIE and c.get("estado") == Q.RODANDO:
                if Q.executor(c) == Q.NEURO:
                    c = _encerrar_modelos_neuro(c, "interrupted")
                c2 = Q.terminar(c, Q.FALHOU)
                c2["mensagem"] = FRASE_FECHOU_NO_MEIO
                _CARDS[k] = c2
        fica = [c for c in _CARDS
                if not (c.get("estado") == Q.PRONTO and c.get("tipo") == Q.SERIE and not c.get("lados"))
                and not (Q.e_turno(c) and c.get("estado") == Q.RODANDO)]
        del _CARDS[:]
        _CARDS.extend(fica)
    return _gravar(notificar=False)


def montar(app):
    from fastapi import Request

    def _pacote():
        lote = _estado_do_lote()
        import radai_rodadas
        return {"watcher": radai_rodadas.resumo_da_fila(), "cards": com_andamento(para_tela(cards()), lote),
                "resumo": resumo(), "lote": botoes_do_lote(lote),
                "vez": quem_tem_a_vez(), "gravacao": estado_da_gravacao(),
                "maquina": _maquina()}

    def _erro(e):
        return {"cards": [], "erro": "%s: %s" % (type(e).__name__, e)}

    async def _corpo(request):
        try:
            c = await request.json()
        except Exception:
            c = None
        return c if isinstance(c, dict) else {}

    @app.get("/api/fila")
    def _ler(recuperar: bool = False):
        try:
            if recuperar:
                restaurar_quando_solicitada()
            return _pacote()
        except Exception as e:
            return dict(_erro(e), resumo={})

    @app.post("/api/fila/estado")
    async def _estado(request: Request):
        try:
            c = await _corpo(request)
            return estado_publico(c.get("ids"))
        except Exception as e:
            return {"ok": False, "erro": "%s: %s" % (type(e).__name__, e)}

    @app.post("/api/fila/enfileirar")
    async def _enfileirar(request: Request):
        try:
            return enfileirar(await _corpo(request))
        except Exception as e:
            return {"ok": False, "erro": "%s: %s" % (type(e).__name__, e)}

    @app.post("/api/fila/mover")
    async def _mover(request: Request):
        try:
            c = await _corpo(request)
            if c.get("id"):
                mover_id(str(c["id"]), c.get("d"))
            else:
                mover(c.get("i"), c.get("d"))
            return _pacote()
        except Exception as e:
            return _erro(e)

    @app.post("/api/fila/overnight")
    async def _overnight(request: Request):
        try:
            c = await _corpo(request)
            overnight(bool(c.get("ligado", True)),
                      temporarios=c.get("temporarios"))
            return _pacote()
        except Exception as e:
            return _erro(e)

    @app.post("/api/fila/neuro/cancelar")
    def _cancelar_neuro_atual():
        pausar_neuro(True)
        cancelar_neuro_ativo()
        return _pacote()

    @app.post("/api/fila/neuro/pausar")
    def _pausar_neuro():
        pausar_neuro(True)
        return _pacote()

    @app.post("/api/fila/neuro/iniciar")
    def _iniciar_neuro():
        pausar_neuro(False)
        return _pacote()

    @app.post("/api/fila/cancelar")
    async def _cancelar(request: Request):
        try:
            c = await _corpo(request)
            cid = c.get("id")
            if cid:
                tirar(str(cid))
            else:
                cancelar(c.get("i"))
            return _pacote()
        except Exception as e:
            return _erro(e)

    @app.post("/api/fila/repor")
    async def _repor(request: Request):
        try:
            c = await _corpo(request)
            novo = repor(str(c.get("id") or u""))
            d = _pacote()
            d["ok"] = bool(novo)
            d["id"] = novo or u""
            if not novo:
                d["aviso"] = u"esta série não pode voltar à fila agora"
            return d
        except Exception as e:
            return _erro(e)

    @app.post("/api/fila/limpar")
    async def _limpar(request: Request):
        try:
            c = await _corpo(request)
            r = limpar_fila(com_falhas=bool(c.get("com_falhas")))
            d = _pacote()
            d.update(r)
            d["removidos"] = r["tirados"]
            return d
        except Exception as e:
            return _erro(e)

    return app


_AVISOU_ANDAMENTO = []


def _estado_do_lote():
    try:
        import radai_batch
    except Exception:
        return {}
    try:
        return radai_batch.andamento()
    except Exception as e:
        if not _AVISOU_ANDAMENTO:
            _AVISOU_ANDAMENTO.append(1)
            try:
                print(u"[fila] o andamento do lote nao foi lido (%s: %s) -- "
                      u"os botoes Pausar e Cancelar da barra podem aparecer "
                      u"desabilitados com um lote rodando"
                      % (type(e).__name__, str(e)[:160]))
            except Exception:
                pass
        return {}


def com_andamento(lista, lote):
    fora = []
    ok = bool((lote or {}).get("rodando"))
    for c in (lista or ()):
        d = dict(c)
        if (ok and d.get("estado") == Q.RODANDO and d.get("tipo") == Q.SERIE
                and Q.executor(d) == Q.LOTE):
            d["andamento"] = {"etapa": lote.get("etapa") or u"", "entrega": True,
                              "tarefas": dict(lote.get("tarefas_progresso") or {}),
                              "parte": lote.get("parte") or u"",
                              "segundos": lote.get("segundos"),
                              "feitas": lote.get("feitas", 0),
                              "total": lote.get("total", 0)}
            if lote.get("estudo") and (d.get("detalhe") or {}).get("estudo_anatomico"):
                d["andamento"]["estudo"] = dict(lote["estudo"])
        fora.append(d)
    return fora


def botoes_do_lote(lote):
    lote = lote or {}
    return {"rodando": bool(lote.get("rodando")),
            "pausa_pedida": bool(lote.get("pausar")),
            "cancelando": bool(lote.get("cancelar"))}


_NEURO_CANCEL = {}
_NEURO_PAUSA = False

_MODELOS_NEURO = {
    "MRI_GBM": (u"Glioblastoma pré-operatório", u"AGU-Net (Raidionics) em RM T1 com contraste."),
    "MRI_LGGlioma": (u"Glioma de baixo grau", u"AGU-Net (Raidionics) em RM FLAIR."),
    "MRI_Meningioma": (u"Meningioma", u"AGU-Net (Raidionics) em RM T1 com contraste."),
    "MRI_Metastasis": (u"Metástases (Raidionics)", u"AGU-Net em RM T1 com contraste."),
    "MRI_GBM_Postop_FV_1p": (u"Glioblastoma pós-operatório (1 sequência)",
                             u"AGU-Net (Raidionics) em RM T1 com contraste."),
    "MRI_GBM_Postop_FV_3p": (u"Glioblastoma pós-operatório (3 sequências)",
                             u"AGU-Net (Raidionics) em RM T1 com e sem contraste e FLAIR."),
    "glioma_attention_unet3d": (u"Attention U-Net 3D", u"Segmentação de glioma em quatro sequências de RM."),
    "metastasis_qtim": (u"Metástases (QTIM)", u"Ensemble U-Net 3D em RM T1 com contraste."),
    "anatomy_synthseg": (u"SynthSeg", u"Segmentação de 32 estruturas anatômicas em RM T1."),
    "anatomy_cerebra_ants": (u"CerebrA / ANTs", u"Propagação de 102 rótulos de atlas anatômico em RM T1."),
    "cranio_buti": (u"Buti / nnU-Net", u"Segmentação de oito estruturas anatômicas em TC."),
    "nidus_consensus": (u"Consenso Nidus", u"Combinação das incidências marcadas manualmente."),
}
_MODELO_NEURO_PENDENTE = ("queued", "preparing", "running", "restoring", "refining")
_NEURO_ETAPAS = _MODELO_NEURO_PENDENTE + ("exporting", "visualizing")
_MODELO_NEURO_TERMINAL = ("completed", "empty", "partial", "failed", "cancelled", "interrupted", "not_run")
_MODELO_NEURO_ESTADOS = _MODELO_NEURO_PENDENTE + _MODELO_NEURO_TERMINAL

_FASES_NEURO = {
    "preparing": "Conferindo séries e alinhamento", "exporting": "Gravando RTSTRUCT",
    "visualizing": "Preparando visualização dos resultados",
}
_ESTADOS_MODELO_LOG = {
    "preparing": "preparando modelo", "running": "segmentando", "restoring": "restaurando a geometria",
    "refining": "ajustando a borda das metástases e os vasos em volta",
    "completed": "segmentação concluída", "empty": "sem contornos produzidos",
    "partial": "resultado parcial", "failed": "modelo falhou", "cancelled": "modelo cancelado",
    "interrupted": "modelo interrompido", "not_run": "modelo não executado",
}
_DESFECHOS_NEURO = {
    "completed": "Resultado pronto para revisão.", "empty": "Processamento encerrado sem contornos.",
    "partial": "Resultado parcial disponível para revisão.", "failed": radai_falhas.PAROU_POR_ERRO,
    "interrupted": "O processamento foi interrompido.", "cancelled": "Processamento cancelado.",
}


def _progresso_neuro(value):
    p = value if isinstance(value, dict) else {}
    seguro = {}
    if p.get("stage") in _NEURO_ETAPAS:
        seguro["stage"] = p["stage"]
    fracao = p.get("fraction")
    if type(fracao) is int or (type(fracao) is float and math.isfinite(fracao)):
        seguro["fraction"] = float(max(0, min(1, fracao)))
    return seguro


def _dados_do_modelo_neuro(value):
    if not isinstance(value, dict) or value.get("status") not in _MODELO_NEURO_ESTADOS:
        return None
    seguro = {"status": value["status"]}
    fracao = value.get("fraction")
    if type(fracao) in (int, float) and 0 <= fracao <= 1:
        seguro["fraction"] = float(fracao)
    contagem = value.get("roi_count")
    if type(contagem) is int and 0 <= contagem <= 1024:
        seguro["roi_count"] = contagem
    return seguro


def _modelos_neuro_validos(modelos):
    if not isinstance(modelos, dict):
        return {}
    seguros = {}
    for id_modelo, dados in modelos.items():
        if id_modelo in _MODELOS_NEURO:
            seguro = _dados_do_modelo_neuro(dados)
            if seguro is not None:
                seguros[id_modelo] = seguro
    return seguros


def _modelos_neuro_publicos(modelos):
    fora = []
    for id_modelo, dados in _modelos_neuro_validos(modelos).items():
        rotulo, descricao = _MODELOS_NEURO[id_modelo]
        fora.append(dict(dados, id=id_modelo, rotulo=rotulo, descricao=descricao))
    return fora


def _encerrar_modelos_neuro(c, desfecho):
    modelos = c.get("neuro_modelos")
    if not modelos:
        return c
    espera, em_curso = (("cancelled", "cancelled") if desfecho == "cancelled"
                       else ("not_run", "interrupted"))
    encerrados = {}
    for id_modelo, dados in modelos.items():
        estado = dados["status"]
        encerrados[id_modelo] = (dados if estado in _MODELO_NEURO_TERMINAL else
                                 {"status": espera if estado == "queued" else em_curso})
    return dict(c, neuro_modelos=encerrados)


def _primeiro_manual():
    with _TRAVA:
        return next((c for c in _visiveis()
                     if Q.e_manual(c) and c.get("estado") == Q.ESPERANDO
                     and (not c.get("neuro_manual") or c.get("iniciar_pedido"))
                     and _autorizado_para_executar(c)), None)


def _pode_conceder(quem):
    if quem not in (Q.LOTE, Q.VIGIA, Q.WATCHER, "lung", "bridge-escala"):
        return False
    if quem == Q.WATCHER:
        return _VEZ["dono"] == quem or (_VEZ["dono"] is None and not _alguem_quer())
    # GUARDA: a detecção é pedida por quem está na tela; a pausa da fila não a prende.
    if _FECHAR_AO_FIM["pedido"] or (_NEURO_PAUSA and quem != "bridge-escala"):
        return False
    if _VEZ["dono"] not in (None, quem):
        return False
    if _VEZ["dono"] == quem:
        return True
    # GUARDA: a detecção tem a pessoa esperando; cartão parado na fila não a segura.
    if quem == "bridge-escala":
        return not _VEZ["lote_quer"]
    primeiro = _primeiro_manual()
    if quem in (Q.VIGIA, "lung") and (primeiro or _VEZ["lote_quer"]):
        return False
    if quem == Q.LOTE and primeiro and Q.executor(primeiro) == Q.NEURO:
        return False
    return True


def bind_neuro_cancel(cid, callback):
    with _TRAVA:
        if callback is None:
            _NEURO_CANCEL.pop(cid, None)
        elif callable(callback):
            _NEURO_CANCEL[cid] = callback


NEURO_QUEUE_MANUAL_START_API = 1
NEURO_QUEUE_REFINING_API = 1


def autorizar_neuro(permitidos=None):
    """Release only waiting cards in the current station queue selection."""
    with _VEZ_COND:
        with _TRAVA:
            cards = [c for c in _CARDS if Q.executor(c) == Q.NEURO
                     and c.get("estado") == Q.ESPERANDO and _autorizado_para_executar(c, permitidos)]
            for c in cards:
                if c.get("neuro_manual"):
                    c["iniciar_pedido"] = True
        _VEZ_COND.notify_all()
    if cards:
        _gravar()
    return bool(cards)


def neuro_esperando(permitidos=None):
    """Os pedidos NEURO que o Start libera, só com o rótulo dos modelos (para a conferência)."""
    # GUARDA: o filtro é o mesmo de autorizar_neuro; a conferência descreve o que o botão solta.
    with _TRAVA:
        cards = [c for c in _CARDS if Q.executor(c) == Q.NEURO
                 and c.get("estado") == Q.ESPERANDO and _autorizado_para_executar(c, permitidos)]
        return [{"modelos": [_MODELOS_NEURO[mid][0]
                             for mid in _modelos_neuro_validos(c.get("neuro_modelos"))],
                 "ids": list(_modelos_neuro_validos(c.get("neuro_modelos")))}
                for c in cards]


def enqueue_neuro(key, fingerprint, *, model_ids=(), aguardar_inicio=False):
    restaurar_quando_solicitada()
    if not all(re.fullmatch(r"[0-9a-f]{64}", str(v)) for v in (key, fingerprint)):
        raise ValueError("identificador opaco Neuro inválido")
    with _TRAVA:
        for c in _CARDS:
            if Q.executor(c) == Q.NEURO and c.get("neuro_key") == key:
                if c.get("neuro_fingerprint") != fingerprint:
                    raise ValueError("pedido Neuro repetido com conteúdo diferente")
                return dict(c)
        c = Q.novo_card(Q.SERIE, rotulo=u"NEURO RT", origem=Q.NEURO,
                        extra={"neuro_key": key, "neuro_fingerprint": fingerprint,
                               "criado": _agora(), "neuro_cancel": False})
        if aguardar_inicio:
            c["neuro_manual"] = True
            c["iniciar_pedido"] = any(Q.e_manual(p) and p.get("estado") == Q.RODANDO
                                     for p in _CARDS) and not _NEURO_PAUSA
        if isinstance(model_ids, (list, tuple)):
            modelos = {mid: {"status": "queued"} for mid in model_ids
                       if isinstance(mid, str) and mid in _MODELOS_NEURO}
            if modelos:
                c["neuro_modelos"] = modelos
        _CARDS[:] = Q.acrescentar(_CARDS, [c])
        nomes = [_MODELOS_NEURO[mid][0] for mid in c.get("neuro_modelos", {})]
    salvo = _gravar()
    if aguardar_inicio and _PERSISTIR["ligada"] and not salvo:
        with _TRAVA:
            if c in _CARDS and c.get("estado") == Q.ESPERANDO:
                _CARDS.remove(c)
        raise RuntimeError(_PERSISTIR.get("erro") or "Não foi possível gravar o pedido na fila.")
    _log_plugin("[NEURO RT] Aguardando na fila" + (" · " + ", ".join(nomes) if nomes else "") + ".")
    return dict(c)


def try_neuro_turn(cid):
    with _VEZ_COND:
        if _FECHAR_AO_FIM["pedido"] or _VEZ["dono"] is not None or _NEURO_PAUSA:
            return False
        with _TRAVA:
            primeiro = _primeiro_manual()
            if not primeiro or primeiro.get("id") != cid:
                return False
            if (Q.executor(primeiro) != Q.NEURO or primeiro.get("neuro_cancel")
                    or (primeiro.get("neuro_manual") and not primeiro.get("iniciar_pedido"))):
                return False
            k = _pelo_id(cid)
            c = dict(_CARDS[k])
            c.update(estado=Q.RODANDO, comecou=_agora(), fim=0)
            _CARDS[k] = c
            _VEZ.update(dono=Q.NEURO, ticket=cid, desde=_agora())
    _mudou(ocupacao=True)
    _log_plugin("[NEURO RT] Iniciando o processamento.")
    _gravar(notificar=False)
    return True


def report_neuro(cid, progress):
    p = progress if isinstance(progress, dict) else {}
    modelo = p.get("model")
    dados = _dados_do_modelo_neuro(modelo)
    mensagem = None
    with _TRAVA:
        k = _pelo_id(cid)
        if k < 0 or Q.executor(_CARDS[k]) != Q.NEURO or _CARDS[k]["estado"] != Q.RODANDO:
            return False
        c = dict(_CARDS[k], neuro_progress=_progresso_neuro(p))
        etapa = c["neuro_progress"].get("stage")
        if not modelo and etapa in _FASES_NEURO and etapa != _CARDS[k].get("neuro_progress", {}).get("stage"):
            mensagem = "[NEURO RT] " + _FASES_NEURO[etapa] + "."
        if dados is not None and isinstance(modelo.get("id"), str):
            mid = modelo["id"]
            modelos = c.get("neuro_modelos") or {}
            anterior = modelos.get(mid)
            if anterior and (anterior["status"] not in _MODELO_NEURO_TERMINAL
                             or anterior["status"] == dados["status"]):
                atualizados = dict(modelos)
                atualizados[mid] = dict(anterior, **dados) if anterior["status"] == dados["status"] else dados
                c["neuro_modelos"] = atualizados
                if dados["status"] != anterior["status"] and dados["status"] in _ESTADOS_MODELO_LOG:
                    mensagem = "[NEURO RT] %s · %s" % (_MODELOS_NEURO[mid][0], _ESTADOS_MODELO_LOG[dados["status"]])
                    if dados["status"] in ("completed", "partial") and "roi_count" in dados:
                        mensagem += " · ROIs do modelo: %d" % dados["roi_count"]
                    mensagem += "."
        if c == _CARDS[k]:
            return True
        _CARDS[k] = c
    _log_plugin(mensagem)
    _gravar()
    return True


def finish_neuro(cid, outcome):
    status = outcome.get("status") if isinstance(outcome, dict) else outcome
    states = {"completed": Q.PRONTO, "empty": Q.PRONTO, "partial": Q.PARCIAL,
              "failed": Q.FALHOU, "interrupted": Q.FALHOU, "cancelled": Q.CANCELADO}
    if status not in states:
        raise ValueError("desfecho Neuro desconhecido")
    with _VEZ_COND:
        with _TRAVA:
            k = _pelo_id(cid)
            if k < 0 or Q.executor(_CARDS[k]) != Q.NEURO:
                return False
            c = _CARDS[k]
            if c.get("estado") in Q.TERMINAIS:
                return False
            state = Q.CANCELADO if c.get("neuro_cancel") else states[status]
            c = _encerrar_modelos_neuro(c, "cancelled" if state == Q.CANCELADO else status)
            desfecho = "cancelled" if state == Q.CANCELADO else status
            _CARDS[k] = Q.terminar(dict(c, neuro_desfecho=desfecho, mensagem=_DESFECHOS_NEURO[desfecho],
                                          entregue_em=int(_agora())), state)
            terminal = _CARDS[k]
            _NEURO_CANCEL.pop(cid, None)
        if _VEZ["dono"] == Q.NEURO and _VEZ.get("ticket") == cid:
            _VEZ.update(dono=None, ticket=None, desde=0.0)
        _VEZ_COND.notify_all()
    if desfecho in ("failed", "partial"):
        _anotar_relato(terminal, {"tasks_falharam": [{"task": "neuro"}]})
    _mudou(ocupacao=True)
    _log_plugin("[NEURO RT] " + _DESFECHOS_NEURO[desfecho])
    _gravar(notificar=False)
    return True


def cancel_neuro(cid):
    with _TRAVA:
        k = _pelo_id(cid)
        if k < 0 or Q.executor(_CARDS[k]) != Q.NEURO:
            return False
        c = _CARDS[k]
        if c.get("estado") in Q.TERMINAIS:
            return False
        if c.get("neuro_cancel"):
            return True
        c = dict(c, neuro_cancel=True)
        if c.get("estado") != Q.RODANDO:
            c = Q.terminar(_encerrar_modelos_neuro(c, "cancelled"), Q.CANCELADO)
        _CARDS[k] = c
        callback = _NEURO_CANCEL.get(cid)
    _log_plugin("[NEURO RT] " + ("Cancelamento solicitado." if c.get("estado") == Q.RODANDO else _DESFECHOS_NEURO["cancelled"]))
    _gravar()
    if callback:
        callback()
    return True


def cancelar_neuro_ativo():
    with _VEZ_COND:
        cid = _VEZ.get("ticket") if _VEZ["dono"] == Q.NEURO else None
    return cancel_neuro(cid) if cid else False


def pausar_neuro(sim=True):
    global _NEURO_PAUSA
    with _VEZ_COND:
        mudou = _NEURO_PAUSA != bool(sim)
        _NEURO_PAUSA = bool(sim)
        _VEZ_COND.notify_all()
    if mudou:
        _mudou()
    return bool(sim)


def fila_pausada():
    with _VEZ_COND:
        return _NEURO_PAUSA
