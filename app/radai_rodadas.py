# -*- coding: utf-8 -*-
"""As cinco rodadas do Watcher: o que preparar em cada série, em que ordem, e o laço que faz isso na estação.

As tabelas de tarefa e de protocolo são de `radai_modes`; aqui só se diz em que rodada cada uma entra.
"""
import os
import sys
import threading
import time

ORIGEM = "watcher"
RODADAS = (1, 2, 3, 4, 5)
MAX_TENTATIVAS = 2

PROTOCOLOS_POR_TOPOGRAFIA = {
    "cranio": ("cranio",),
    "cabeca_pescoco": ("cranio", "cabeca_pescoco_simples", "cabeca_pescoco", "coluna"),
    "torax": ("torax", "sbrt_pulmao", "mama", "coluna"),
    "abdome": ("abdome", "sbrt_figado", "coluna"),
    "pelve": ("pelve", "coluna"),
    "membros": (),
}

PROTOCOLOS_DA_PELVE = {"prostata": ("prostata",), "ginecologica": (), "pelve": ()}
PROTOCOLOS_DO_PATCH = {"prostata": ("prostata_pelve", "loja_prostatica", "reto_pelve"),
                       "ginecologica": ("pelve_ginecologica", "reto_pelve"), "pelve": ("reto_pelve",)}
ACHADOS_POR_TOPOGRAFIA = {"cabeca_pescoco": ("hnlnl",), "torax": ("lung_nodules",), "abdome": ("liver_lesions",)}
DRENAGENS_DA_PELVE = {"prostata": ("lnl_pelvis_m",), "ginecologica": ("lnl_pelvis_f",), "pelve": ()}
AVULSAS_DO_FIM = {"cranio": ("teeth",), "cabeca_pescoco": ("teeth",), "torax": ("coracao_completo",), "pelve": ("hip_implant",)}

PROTOCOLOS_DO_ENCEFALO = {2: ("snc_rm",), 3: ("neuro_nucleos_rm", "hipocampos_rm"),
                          4: ("metastases_rm", "glioma_rm", "meningioma_rm"),
                          5: ("neuro_completa_rm", "quiasma_rm", "glioma_pos_rm")}
ACHADOS_DO_ENCEFALO = {4: ("neuro_glioma_baixo_grau",), 5: ("neuro_glioma_4seq", "neuro_gbm_pos3")}
COM_CORPO_VERTEBRAL = frozenset(("cabeca_pescoco", "torax", "abdome", "pelve"))

ESPERA_AO_ABRIR_S = 20.0
ESPERA_DE_OUTRA_ESTACAO_S = 60.0
ESPERA_DA_RECUSA_S = 600.0
PRIMEIRA_BUSCA_DO_TURNO_S = 900.0

ESTADO = {"ligado": False, "pausado": False, "rodada": 0, "faltam": 0, "atual": None, "recusa": u"", "ultima_busca": 0.0}
_TRAVA = threading.RLock()
_ACORDAR, _BUSCAR, _FIM = threading.Event(), threading.Event(), threading.Event()
_L = {"linhas": [], "log": None, "job": None, "uid": u"", "turno": None, "do_turno": False, "primeira": 0.0, "buscou": False,
      "duracao": 0.0, "app": None}
_ENCEFALO = {}
_SERIES = {}
_ESTADOS = {}
_TENTOU = {}
_ESPERA = {}
_FORA = set()
_FECHADAS = {}




def _perso(**mais):
    return dict({"modo": "perso", "protocolos": [], "tasks": {}, "tasks_marcadas": []}, **mais)


def _so_as_marcadas(tarefas, **mais):
    """Personalizado sem protocolo e sem o que vem ligado de fábrica: saem a base e as tarefas dadas."""
    import radai_batch
    import radai_modes
    zeros = {t: 0 for t in (*radai_modes.ligadas_de_fabrica("CT"), *radai_batch.COMPLEMENTOS_CT)}
    return _perso(tasks=dict(zeros, **{t: 1 for t in tarefas}), tasks_marcadas=sorted(tarefas), **mais)


def _sem_repetir(grupos):
    return tuple(dict.fromkeys(x for g in grupos for x in g))


def _passos_do_encefalo(rodada, tarefas):
    """[(código, carga)] do que as `tarefas` do NEURO RT permitem nesta rodada. O protocolo entra inteiro ou não entra."""
    import radai_modes
    tem = set(tarefas or ())
    fora = [(cod, _perso(protocolos=[cod])) for cod in PROTOCOLOS_DO_ENCEFALO.get(rodada, ())
            if tem.issuperset(radai_modes.PROT_POR_COD[cod]["neuro"])]
    return fora + [("achado_" + t, _perso(so_achados=True, tasks={t: 1})) for t in ACHADOS_DO_ENCEFALO.get(rodada, ()) if t in tem]


def passos_da_rodada(rodada, modalidade="CT", regioes=(), perfil_pelve="pelve", com_patch=False, base_rm=(), neuro=()):
    """[{"cod", "rodada", "carga"}] na ordem de execução. `carga` é a escolha da série, no formato da fila.

    `regioes` são as de `anatomia_da_base`, anotadas pela rodada 1 (na RM, pelo AUTO). `base_rm` diz o que a base da RM
    encontrou: "coluna", "figado" e "encefalo"; `neuro`, as tarefas do NEURO RT que servem a esta série.
    """
    import radai_modes
    r = [t for t in radai_modes.TOPOGRAFIAS if t in set(regioes or ())]
    fora = []

    def por(cod, carga):
        fora.append({"cod": cod, "rodada": rodada, "carga": carga})
    if str(modalidade or "CT").upper() != "CT":
        if rodada == 2:
            por("auto", {"modo": "auto"})
        elif rodada == 3:
            for cod, tem in (("coluna_rm", "coluna"), ("abdome_rm", "figado")):
                if tem in base_rm:
                    por(cod, _perso(protocolos=[cod]))
        elif rodada == 4 and "figado" in base_rm:
            por("achados", _perso(so_achados=True, tasks={"liver_lesions_mr": 1}))
        if "encefalo" in base_rm:
            for cod, carga in _passos_do_encefalo(rodada, neuro):
                por(cod, carga)
        if rodada == 5:
            por("estudo", {"modo": "auto", "estudo_anatomico": True})
        return fora
    if rodada == 1:
        por("total", _so_as_marcadas((), anatomia_geral_full=True))
    elif rodada == 2:
        por("auto", {"modo": "auto"})
        if COM_CORPO_VERTEBRAL.intersection(r):
            ossos = ["vertebrae_body"] + (["moose_ribs"] if "torax" in r else [])
            por("ossos", _so_as_marcadas(ossos, anatomia_geral_full=True))
    elif rodada == 3:
        grupos = [PROTOCOLOS_POR_TOPOGRAFIA[t] for t in r]
        if "pelve" in r:
            grupos.append(PROTOCOLOS_DA_PELVE.get(perfil_pelve, ()))
            grupos.append(PROTOCOLOS_DO_PATCH.get(perfil_pelve, ()) if com_patch else ())
        for cod in _sem_repetir(grupos):
            por(cod, _perso(protocolos=[cod]))
    elif rodada == 4:
        achados = list(_sem_repetir([ACHADOS_POR_TOPOGRAFIA.get(t, ()) for t in r]))
        if "pelve" in r and com_patch:
            achados += DRENAGENS_DA_PELVE.get(perfil_pelve, ())
        # GUARDA: um passo por tarefa. Num arquivo só, a que falha ou não acha nada levaria as outras junto.
        for t in achados:
            por("achado_" + t, _perso(so_achados=True, tasks={t: 1}))
        if "torax" in r:
            import radai_musculos_ombro as ombro
            if ombro.disponivel()[0]:
                por("mama_drenagens", _perso(protocolos=["mama"], **{ombro.CHAVE: list(ombro.LADOS)}))
    elif rodada == 5:
        avulsas = _sem_repetir([AVULSAS_DO_FIM.get(t, ()) for t in r])
        if avulsas:
            por("restante", _so_as_marcadas(avulsas, anatomia_geral_full=True))
        por("estudo", {"modo": "auto", "estudo_anatomico": True})
    return fora


def passos_da_serie(modalidade, estado):
    """Todos os passos da série, das cinco rodadas. Antes de a base rodar, só o primeiro."""
    ct = str(modalidade or "CT").upper() == "CT"
    if "regioes" not in (estado or {}):
        return passos_da_rodada(1 if ct else 2, modalidade)[:1]
    import radai_pelve
    fora = []
    for n in RODADAS:
        fora += passos_da_rodada(n, modalidade, estado["regioes"], estado.get("perfil_pelve") or "pelve",
                                 ct and radai_pelve.disponivel(), estado.get("base_rm") or (), estado.get("neuro") or ())
    return fora


def proximo_passo(modalidade, estado, receita=u"", rodada_maxima=5):
    """O primeiro passo que falta, ou None. Falta o que não está feito nesta receita e ainda tem tentativa.

    O que falhou uma vez vem com `tentativas` e fica para depois dos outros passos da mesma rodada.
    """
    import radai_guarda
    feitos = (estado or {}).get("passos") or {}
    segunda = None
    for p in passos_da_serie(modalidade, estado):
        if p["rodada"] > (segunda or {}).get("rodada", rodada_maxima):
            break
        f = feitos.get(p["cod"]) or {}
        tentativas = int(f.get("tentativas") or 0) if f.get("receita") == receita else 0
        if f.get("receita") == receita and (f.get("estado") in radai_guarda.FEITOS or tentativas >= MAX_TENTATIVAS):
            continue
        if not tentativas:
            return p
        segunda = segunda or dict(p, tentativas=tentativas)
    return segunda


def ordenar(pendentes):
    """[(série, passo)] pela rodada, a segunda tentativa no fim dela, e do paciente mais recente para o mais antigo.

    De quem tem TC e RM, a TC passa antes em cada rodada."""
    a_tc_antes = sorted(pendentes, key=lambda x: x[0].get("modalidade") == "MR")
    por_data = sorted(a_tc_antes, key=lambda x: str(x[0].get("data_do_paciente") or x[0].get("date") or ""), reverse=True)
    return sorted(por_data, key=lambda x: (x[1]["rodada"], x[1].get("tentativas", 0)))




def configuracao():
    """{"aprovado": None|bool, "ao_abrir": bool, "dias": int, "busca_min": int, "pasta": str} do arquivo da estação."""
    import radai_config

    def inteiro(nome, padrao, menor, maior):
        try:
            return min(maior, max(menor, int(str(radai_config.chave_configurada(nome)).strip())))
        except (TypeError, ValueError):
            return padrao
    aprovado = str(radai_config.chave_configurada("WATCHER_APROVADO") or "").strip()
    return {"aprovado": {"1": True, "0": False}.get(aprovado),
            "ao_abrir": str(radai_config.chave_configurada("WATCHER_AO_ABRIR") or "1").strip() != "0",
            "dias": inteiro("WATCHER_DIAS", 5, 1, 60), "busca_min": inteiro("WATCHER_BUSCA_MIN", 5, 1, 120),
            "pasta": str(radai_config.chave_configurada("PASTA_FAVORITA") or "").strip()}


def _como_a_fila(s):
    import radai_triage
    uid, esp = str(s["uid"]), radai_triage.espessura_varrida(s)
    return {"uid": uid, "curto": uid[-8:], "pasta": str(s["dir"]), "dirs": dict(s.get("dirs") or {}), "pid": s.get("pid") or "",
            "nome": s.get("nome") or "", "date": str(s.get("date") or ""), "cortes": int(s.get("count") or 0),
            "desc": s.get("desc") or "", "estudo": s.get("estudo") or "", "espessura_mm": esp or None,
            "modalidade": radai_triage.modalidade_da_serie(s) or "CT", "mais_novo": float(s.get("mais_novo") or 0)}


def procurar(pastas, dias, parar=None):
    """As séries recomendadas, uma TC e uma RM por paciente, da mais recente para a mais antiga.

    `dias` zero é sem limite. Série com arquivo novo espera. A RM leva em `neuro_series` as outras do mesmo exame, para o
    NEURO RT achar as sequências.
    """
    import radai_triage
    import radai_watcher as W
    pastas = [p for p in dict.fromkeys(pastas) if p and os.path.isdir(p)]
    if not pastas:
        return []
    series, _ = W.scan_root(pastas, parar=parar, dias=int(dias), modalidades=("CT", "MR"))
    if parar and parar():
        return []
    por_paciente = {}
    # GUARDA: a escolha por exame fica com a TC quando os dois tipos dividem o estudo; a RM precisa da sua própria volta.
    de_rm = {u: s for u, s in series.items() if radai_triage.modalidade_da_serie(s) == "MR"}
    for uid in dict.fromkeys((*radai_triage.escolher_simulacao(series), *(radai_triage.escolher_simulacao(de_rm) if de_rm else ()))):
        s = _como_a_fila(series[uid])
        por_paciente.setdefault(s["pid"] or os.path.dirname(s["pasta"]), []).append(s)
    agora, fora = time.time(), []
    for grupo in por_paciente.values():
        do_paciente = [max((x for x in grupo if (x["modalidade"] == "MR") is rm), key=lambda x: (x["date"], x["cortes"]), default=None)
                       for rm in (False, True)]
        do_paciente = [s for s in do_paciente if s]
        for s in do_paciente:
            s["data_do_paciente"] = max(x["date"] for x in do_paciente)
            if s["modalidade"] == "MR":
                s["neuro_series"] = [{"pasta": str(o["dir"]), "uid": str(u)} for u, o in de_rm.items()
                                     if str(u) != s["uid"] and s["estudo"] and o.get("estudo") == s["estudo"]][:40]
            if W.QUIET_S <= 0 or agora - s["mais_novo"] >= W.QUIET_S:
                fora.append(s)
    return sorted(fora, key=lambda s: s["data_do_paciente"], reverse=True)




def _receita():
    import radai_watcher as W
    return W.carregar_engine().VERSAO_DA_RECEITA_POS


def _ler_estado(serie, de_novo=False):
    """A lista da guarda. Só relê quando ela ou a série mudou: conferir as imagens lê o cabeçalho de todos os cortes."""
    import radai_guarda
    uid, pasta = serie["uid"], serie["pasta"]
    try:
        gravada = os.stat(os.path.join(radai_guarda.base(pasta, uid), radai_guarda.LISTA)).st_mtime_ns
    except OSError:
        gravada = 0
    marca = (gravada, serie.get("cortes"), serie.get("mais_novo"))
    velha = _ESTADOS.get(uid)
    if de_novo or not velha or velha[0] != marca:
        _ESTADOS[uid] = velha = (marca, radai_guarda.estado(pasta, uid) or {})
    return velha[1]


def _ver_o_encefalo(serie):
    """Anota na guarda as tarefas do NEURO RT que esta RM permite. Lê o cabeçalho das séries do exame, uma vez por sessão."""
    import radai_guarda
    import radai_neuro_rodar as neuro
    uid = serie["uid"]
    estado = (_ESTADOS.get(uid) or (None, {}))[1]
    if serie["modalidade"] != "MR" or "encefalo" not in (estado.get("base_rm") or ()):
        return
    servico, companheiras = getattr(getattr(_L["app"], "state", None), "neuro_rt", None), serie.get("neuro_series") or ()
    prontas = neuro.disponiveis()
    marca = (servico is not None, tuple(sorted(prontas)), tuple(sorted(c["uid"] for c in companheiras)))
    if _ENCEFALO.get(uid) == marca:
        return
    _ENCEFALO[uid] = marca
    if prontas and servico is None:
        return
    tem = [linha["task"] for linha in neuro.sequencias(servico, serie, companheiras, prontas)
           if not linha["faltam"] and not linha["erro"]] if prontas else []
    if sorted(tem) != sorted(estado.get("neuro") or ()):
        radai_guarda.anotar(serie["pasta"], uid, neuro=tem)
        _ler_estado(serie, de_novo=True)


def _com_as_tentativas(uid, estado, receita):
    import radai_guarda
    passos = dict((estado or {}).get("passos") or {})
    for cod, f in (_TENTOU.get(uid) or {}).items():
        g = passos.get(cod) or {}
        feito = g.get("receita") == receita and g.get("estado") in radai_guarda.FEITOS
        if f["receita"] == receita and not feito and (
                g.get("receita") != receita or int(g.get("tentativas") or 0) < f["tentativas"]):
            passos[cod] = f
    return dict(estado or {}, passos=passos)


def _estado(serie):
    guardado = (_ESTADOS.get(serie["uid"]) or (None, {}))[1]
    return _com_as_tentativas(serie["uid"], guardado, _receita())


def pendentes():
    """[(série, passo)] na ordem do trabalho, sem ler disco."""
    with _TRAVA:
        series, agora = list(_SERIES.values()), time.time()
    if not series:
        return []
    receita, fora = _receita(), []
    for s in series:
        if s["uid"] in _FORA or (_ESPERA.get(s["uid"]) or (0,))[0] > agora:
            continue
        estado = _estado(s)
        p = None if estado.get("limpa") else proximo_passo(s["modalidade"], estado, receita)
        if p:
            fora.append((s, p))
    return ordenar(fora)


def _situacao_dos_passos(serie):
    """[{"cod", "estado"}] de todos os passos previstos; estado vazio é o que falta."""
    estado, receita = _estado(serie), _receita()
    fora = []
    for p in passos_da_serie(serie["modalidade"], estado):
        f = estado["passos"].get(p["cod"]) or {}
        fora.append({"cod": p["cod"], "rodada": p["rodada"], "estado": f.get("estado") if f.get("receita") == receita else u""})
    return fora


def _rotulo(s):
    return s.get("nome") or s.get("desc") or u"série …%s" % s["uid"][-8:]


def _cartao(serie, passo):
    return {"uid": serie["uid"], "rotulo": _rotulo(serie), "pasta": serie["pasta"], "rodada": passo["rodada"],
            "passos": _situacao_dos_passos(serie),
            "identificacao": {"pid": serie["pid"], "modalidade": serie["modalidade"], "cortes": serie["cortes"],
                              "desc": serie["desc"]}}


def _publicar(pend):
    import radai_queue_state as F
    rodada = pend[0][1]["rodada"] if pend else 0
    conta = [sum(1 for _s, p in pend if p["rodada"] == r) for r in RODADAS]
    with _TRAVA:
        agora = time.time()
        abertas = sum(1 for u in _SERIES if u not in _FORA and (_ESPERA.get(u) or (0,))[0] <= agora)
        ESTADO.update(rodada=rodada, faltam=conta[rodada - 1] if rodada else 0, contagem=conta + [max(0, abertas - len(pend))])
    F.watcher_na_fila([_cartao(s, p) for s, p in pend[:F.TETO_DO_VIGIA_NA_TELA]], len(pend))




_SONDADAS = {}


def _passo_do_auto(estado):
    f = ((estado or {}).get("passos") or {}).get("auto") or {}
    return f if f.get("receita") == _receita() else {}


def auto_pronto(pasta, uid):
    """True quando a entrega do AUTO desta série está guardada nesta receita, e o turno só precisa gravá-la."""
    import radai_guarda
    with _TRAVA:
        serie = _SERIES.get(uid)
    if serie:
        return _passo_do_auto(_estado(serie)).get("estado") == radai_guarda.PRONTO
    # GUARDA: o turno pergunta a cada dois segundos por todas as séries dele; sem a espera, seriam leituras de rede sem fim.
    quando, pronto = _SONDADAS.get(uid, (0, False))
    if time.monotonic() - quando > 60:
        pronto = os.path.isfile(os.path.join(radai_guarda.base(pasta, uid), radai_guarda.LISTA)) and \
            _passo_do_auto(radai_guarda.estado(pasta, uid)).get("estado") == radai_guarda.PRONTO
        _SONDADAS[uid] = time.monotonic(), pronto
    return pronto


def do_turno():
    """True quando o Watcher prepara o que o turno aberto vai gravar."""
    with _TRAVA:
        return bool(ESTADO["ligado"] and _L["turno"])


def vai_preparar(uids):
    """True enquanto o AUTO de alguma destas séries ainda depende do Watcher."""
    import radai_guarda
    with _TRAVA:
        if not ESTADO["ligado"] or ESTADO["pausado"] or not _L["turno"]:
            return False
        if not _L["turno"]["buscou"]:
            return time.time() - _L["turno"]["desde"] < PRIMEIRA_BUSCA_DO_TURNO_S
        series = [_SERIES[u] for u in uids if u in _SERIES and u not in _FORA]
    agora, receita = time.time(), _receita()
    for s in series:
        if (_ESPERA.get(s["uid"]) or (0,))[0] > agora:
            continue
        estado = _estado(s)
        if estado.get("limpa") or _passo_do_auto(estado).get("estado") in radai_guarda.FEITOS:
            continue
        p = proximo_passo(s["modalidade"], estado, receita, rodada_maxima=2)
        if p and (p["rodada"] == 1 or p["cod"] == "auto"):
            return True
    return False


def turno_abriu(pastas, dias):
    """Liga o Watcher com as pastas e os dias do turno somados aos dele. Sem a aprovação, o turno segue sozinho."""
    if not configuracao()["aprovado"]:
        return False
    with _TRAVA:
        _L["turno"] = {"pastas": [str(p) for p in pastas or ()], "dias": int(dias or 0), "desde": time.time(), "buscou": False}
        _L["do_turno"] = _L["do_turno"] or not ESTADO["ligado"]
        ESTADO.update(ligado=True, pausado=False, recusa=u"")
    _abrir_linhas()
    procurar_agora()
    return True


def turno_fechou():
    with _TRAVA:
        era, _L["turno"] = _L["do_turno"], None
        _L["do_turno"] = False
    if era:
        desligar()
    else:
        procurar_agora()
    return True




def _dizer(texto):
    f = _L["log"]
    if callable(f):
        f(u"[watcher] " + texto)


def _recusa_da_pasta(pasta):
    import radai_guarda
    if not pasta or not os.path.isdir(pasta):
        return "pasta"
    return radai_guarda.recusa(pasta)


def ligar(aprovado=None, log=None):
    """Liga o Watcher nesta sessão. {"ok": bool, "falta": "" | "aprovacao" | "pasta" | "nuvem" | "destino" | "escrita"}."""
    import radai_guarda
    if log:
        _L["log"] = log
    c = configuracao()
    falta = u"" if (c["aprovado"] if aprovado is None else aprovado) else u"aprovacao"
    motivo = falta or _recusa_da_pasta(c["pasta"])
    # GUARDA: disco cheio não impede ligar; ele espera o espaço voltar e a tela diz por que não abre série.
    if motivo and motivo != radai_guarda.SEM_ESPACO:
        with _TRAVA:
            ESTADO["recusa"] = motivo
        return {"ok": False, "falta": {radai_guarda.SEM_ESCRITA: "escrita"}.get(motivo, motivo)}
    with _TRAVA:
        ESTADO.update(ligado=True, recusa=motivo)
        _L["do_turno"] = False
    _abrir_linhas()
    procurar_agora()
    return {"ok": True, "falta": u""}


def desligar():
    """Desliga depois da tarefa em curso, sem mudar a configuração. Devolve o estado."""
    with _TRAVA:
        ESTADO.update(ligado=False, recusa=u"")
        _SERIES.clear()
        _L["buscou"] = False
    ceder_a_vez()
    _ACORDAR.set()
    return situacao()


def pausar(sim=True):
    """Pausa ou continua tudo o que é automático: Watcher e Overnight Run. O pedido à mão segue. Devolve o estado."""
    with _TRAVA:
        ESTADO["pausado"] = bool(sim)
    if sim:
        ceder_a_vez()
    W = sys.modules.get("radai_watcher")
    if W is not None:
        W._definir_pausa_vigia(bool(sim))
    _ACORDAR.set()
    _avisar_a_tela()
    return situacao()


def pausado():
    with _TRAVA:
        return bool(ESTADO["pausado"])


def procurar_agora():
    """Acorda a busca sem esperar o intervalo. Devolve bool."""
    with _TRAVA:
        if not ESTADO["ligado"]:
            return False
    _BUSCAR.set()
    return True


def dispensar(uid):
    """Tira a série do Watcher até o app reabrir. Devolve bool."""
    if not uid:
        return False
    with _TRAVA:
        _FORA.add(uid)
        em_curso_dela = _L["uid"] == uid
    if em_curso_dela:
        ceder_a_vez()
    _ACORDAR.set()
    return True


def ceder_a_vez():
    """Pede à tarefa em curso do Watcher que seja a última antes de soltar a vez. Devolve bool."""
    with _TRAVA:
        job = _L["job"]
    if job is None:
        return False
    job["pausar"] = True
    motor = sys.modules.get("engine")
    if motor is not None and job.get("jid"):
        motor._set(job["jid"], pausar=True)
    return True


def em_curso():
    """{"rotulo", "etapa"} do passo que está rodando, ou None."""
    with _TRAVA:
        job, atual = _L["job"], ESTADO["atual"]
    return {"rotulo": atual["rotulo"], "etapa": str(job.get("etapa") or u"")} if job is not None and atual else None


def _click_ai_em_uso():
    nv = sys.modules.get("radai_nv_click")
    if nv is None:
        return False
    return any(w.execution is not None for w in list(nv._workers.values())) or \
        any(j.get("state") == "running" for q in list(nv._queues.values()) for j in list(q.jobs))


def _avisar_a_tela():
    try:
        import radai_pulso
        radai_pulso.notificar_mudanca("fila")
    except Exception:
        pass


def _prioridade_da_linha():
    if os.name == "nt":
        import ctypes
        nucleo = ctypes.windll.kernel32
        nucleo.GetCurrentThread.restype = ctypes.c_void_p
        nucleo.SetThreadPriority.argtypes = ctypes.c_void_p, ctypes.c_int
        nucleo.SetThreadPriority(nucleo.GetCurrentThread(), -1)


def _novo_job():
    return {"rodando": True, "cancelar": False, "pausar": False, "jid": None, "etapa": u"", "atual": u"", "parte": u"",
            "tarefas_progresso": {}, "resultados": [], "feitas": 0, "total": 1, "erro": u"", "serie_desde": time.time()}


def _chegou_antes(rodada, conhecidas):
    """Série que não existia quando o passo começou e pede uma rodada mais baixa."""
    return any(p["rodada"] < rodada for s, p in pendentes() if s["uid"] not in conhecidas)


def _acompanhar(job, serie, rodada, conhecidas, fim):
    """Enquanto o passo roda: leva o andamento ao cartão e pede a parada quando alguém precisa da estação."""
    import radai_guarda
    import radai_queue_state as F
    volta = 0
    while not fim.wait(1.0):
        volta += 1
        try:
            F.watcher_andamento(serie["uid"], {
                "etapa": job.get("etapa") or u"", "tarefas": dict(job.get("tarefas_progresso") or {}), "entrega": False,
                "parte": job.get("parte") or u"", "segundos": int(time.time() - job["serie_desde"])})
            if job["pausar"]:
                ceder_a_vez()
                continue
            with _TRAVA:
                parado = not ESTADO["ligado"] or ESTADO["pausado"] or _FIM.is_set()
            if parado or F.querem_a_vez() or _click_ai_em_uso() or (volta % 3 == 0 and _chegou_antes(rodada, conhecidas)):
                ceder_a_vez()
            elif volta % 5 == 0 and radai_guarda.pediram_a_vez(serie["pasta"], serie["uid"]):
                with _TRAVA:
                    _ESPERA[serie["uid"]] = time.time() + ESPERA_DE_OUTRA_ESTACAO_S, "outra"
                ceder_a_vez()
        except Exception as e:
            _dizer(u"não acompanhei o passo em curso (%s)" % type(e).__name__)


def _carga(serie, passo):
    return dict(serie, **dict(passo["carga"], preparar=True, passo=passo["cod"]))


def _rodar_passo(serie, passo, job):
    import radai_batch
    return radai_batch.preparar_uma(_carga(serie, passo), job, _dizer)


def _um_passo(serie, passo):
    """Roda um passo, com a vez já tomada. Pausa e série de outra estação não contam tentativa."""
    import radai_guarda
    import radai_queue as Q
    import radai_queue_state as F
    uid, cod, receita = serie["uid"], passo["cod"], _receita()
    _ler_estado(serie)
    contadas = _tentativas_na_guarda(serie, cod, receita)
    agora = proximo_passo(serie["modalidade"], _estado(serie), receita)
    if not agora or agora["cod"] != cod:
        return
    motivo = radai_guarda.recusa(serie["pasta"])
    if motivo:
        with _TRAVA:
            _ESPERA[uid] = time.time() + ESPERA_DA_RECUSA_S, motivo
            ESTADO["recusa"] = motivo
        return
    job = _novo_job()
    with _TRAVA:
        ESTADO["recusa"] = u""
        ESTADO["atual"] = {"rotulo": _rotulo(serie), "passo": cod, "desde": time.time()}
        _L.update(job=job, uid=uid)
        conhecidas = set(_SERIES)
    F.watcher_passo(uid, cod, Q.RODANDO)
    fim = threading.Event()
    guia = threading.Thread(target=_acompanhar, args=(job, serie, passo["rodada"], conhecidas, fim), daemon=True)
    guia.start()
    _dizer(u"série …%s: rodada %d, %s" % (uid[-8:], passo["rodada"], cod))
    try:
        res = _rodar_passo(serie, passo, job) or {}
    except Exception as e:
        res = {"erro": u"%s: %s" % (type(e).__name__, str(e)[:200])}
    finally:
        fim.set()
        guia.join(5)
        with _TRAVA:
            _L.update(job=None, uid=u"")
            ESTADO["atual"] = None
    _ler_estado(serie, de_novo=True)
    if cod == "auto":
        try:
            _ver_o_encefalo(serie)
        except Exception as erro:
            _dizer(u"série …%s: não conferi as sequências do encéfalo (%s)" % (uid[-8:], type(erro).__name__))
    if res.get("recusa") in (radai_guarda.NUVEM, radai_guarda.DESTINO, radai_guarda.SEM_ESPACO, radai_guarda.SEM_ESCRITA):
        with _TRAVA:
            _ESPERA[uid] = time.time() + ESPERA_DA_RECUSA_S, res["recusa"]
            ESTADO["recusa"] = res["recusa"]
    elif res.get("pulo") == "outra":
        with _TRAVA:
            _ESPERA[uid] = time.time() + ESPERA_DE_OUTRA_ESTACAO_S, "outra"
    elif not (res.get("pausado") or res.get("cancelado") or job["cancelar"]):
        _anotar(serie, cod, receita, str(res.get("erro") or u""), contadas)
    _fechar_cartao(serie)


def _tentativas_na_guarda(serie, cod, receita):
    f = (_ESTADOS[serie["uid"]][1].get("passos") or {}).get(cod) or {}
    return int(f.get("tentativas") or 0) if f.get("receita") == receita else 0


def _anotar(serie, cod, receita, erro, contadas=0):
    """Anota o desfecho quando o motor não anotou. A conta da sessão evita repetir sem fim numa pasta que não grava."""
    import radai_guarda
    import radai_queue_state as F
    uid = serie["uid"]
    f = (_ESTADOS[uid][1].get("passos") or {}).get(cod) or {}
    if f.get("receita") == receita and f.get("estado") in radai_guarda.FEITOS:
        (_TENTOU.get(uid) or {}).pop(cod, None)
        return
    antes = (_TENTOU.get(uid) or {}).get(cod) or {}
    novo = {"estado": radai_guarda.FALHOU, "receita": receita, "motivo": F.sem_caminho(erro)[:200], "quando": time.time(),
            "tentativas": max(int(f.get("tentativas") or 0), int(antes.get("tentativas") or 0) + 1)}
    with _TRAVA:
        _TENTOU.setdefault(uid, {})[cod] = novo
    if _tentativas_na_guarda(serie, cod, receita) <= contadas:
        radai_guarda.anotar(serie["pasta"], uid, passo=cod, resultado=dict(novo))
        _ler_estado(serie, de_novo=True)
    _dizer(u"série …%s: %s não ficou pronto (tentativa %d de %d)%s" % (
        uid[-8:], cod, novo["tentativas"], MAX_TENTATIVAS, u": " + novo["motivo"] if novo["motivo"] else u""))


def _falhas(serie):
    """Os passos que esgotaram as tentativas nesta receita."""
    import radai_guarda
    estado, receita = _estado(serie), _receita()
    return [dict(f, cod=c) for c, f in estado["passos"].items() if f.get("receita") == receita
            and f.get("estado") == radai_guarda.FALHOU and int(f.get("tentativas") or 0) >= MAX_TENTATIVAS]


def _fechar_cartao(serie):
    import radai_queue as Q
    import radai_queue_state as F
    uid = serie["uid"]
    if proximo_passo(serie["modalidade"], _estado(serie), _receita()):
        F.watcher_passo(uid, u"", Q.ESPERANDO)
        return
    falhas, passos = _falhas(serie), _situacao_dos_passos(serie)
    estado = Q.PRONTO if not falhas else Q.PARCIAL if len(falhas) < len(passos) else Q.FALHOU
    F.watcher_passo(uid, u"", estado, str(falhas[0].get("motivo") or u"") if falhas else u"")


def avisos():
    """As séries com passo que não saiu, para o sino."""
    import radai_falhas
    with _TRAVA:
        series = list(_SERIES.values()) if ESTADO["ligado"] else []
    fora = []
    for s in series if _TENTOU else ():
        falhas = [f for f in _falhas(s) if f["cod"] in (_TENTOU.get(s["uid"]) or {})]
        if falhas:
            quando = int(max(f["quando"] for f in _TENTOU[s["uid"]].values()))
            fora.append({"id": "watcher-" + s["uid"][-8:], "rotulo": _rotulo(s), "origem": ORIGEM, "estado": "falhou",
                         "detalhe": {"pid": s["pid"], "modalidade": s["modalidade"], "cortes": s["cortes"]},
                         "criado": quando, "fim": quando, "terminou_em": quando, "mensagem": u"",
                         "tela": radai_falhas.frase_da_tela(falhas[-1].get("motivo"))})
    return fora


def _uma_volta():
    """Uma decisão do laço. Devolve quantos segundos esperar."""
    import radai_queue as Q
    import radai_queue_state as F
    with _TRAVA:
        ligado, parado, buscou = ESTADO["ligado"], ESTADO["pausado"], _L["buscou"]
        turno = bool(_L["turno"])
    if not ligado:
        with _TRAVA:
            ESTADO.update(rodada=0, faltam=0)
        F.watcher_na_fila([], 0)
        return 3600
    if not buscou:
        return 2
    pend = pendentes()
    _publicar(pend)
    if parado:
        return 3600
    if not pend:
        _faxina_do_dia()
        return 30
    if F.querem_a_vez() or _click_ai_em_uso() or not F.tentar_a_vez(Q.WATCHER):
        return 1
    serie, passo = pend[0]
    try:
        _um_passo(serie, passo)
    finally:
        F.soltar_a_vez(Q.WATCHER)
    if turno and passo["cod"] == "auto":
        # GUARDA: sem esta espera o passo seguinte toma a trava da mesma série, e o RTSTRUCT que já está pronto espera por ele.
        W = sys.modules.get("radai_watcher")
        if W is not None:
            W._acordar_controle_vigia()
        _FIM.wait(3)
    return 0


def _faxina_do_dia():
    import radai_guarda
    hoje = time.strftime("%Y-%m-%d")
    if _L.get("faxina") != hoje:
        _L["faxina"] = hoje
        r = radai_guarda.faxina(parar=lambda: _FIM.is_set() or not ESTADO["ligado"]) or {}
        if r.get("apagadas"):
            _dizer(u"limpeza: %d gravações pela metade saíram, %.0f MB livres a mais" % (r["apagadas"], r.get("livrou_mb") or 0))


def _laco():
    _prioridade_da_linha()
    while not _FIM.is_set():
        try:
            espera = _uma_volta()
        except Exception as e:
            _dizer(u"o laço parou nesta volta (%s: %s)" % (type(e).__name__, str(e)[:160]))
            espera = 30
        if espera:
            _ACORDAR.wait(espera)
            _ACORDAR.clear()


def _alcance():
    c = configuracao()
    with _TRAVA:
        turno, do_turno_so = _L["turno"], _L["do_turno"]
    pastas = [] if do_turno_so or not c["pasta"] else [c["pasta"]]
    dias = c["dias"]
    if turno:
        pastas += turno["pastas"]
        dias = max(dias, turno["dias"]) if turno["dias"] else 0
    return pastas, dias, c["busca_min"] * 60.0


def buscar():
    """Uma busca inteira: atualiza a lista de séries e acorda o laço."""
    pastas, dias, _ = _alcance()
    with _TRAVA:
        turno = _L["turno"]

    def parar():
        return _FIM.is_set() or not ESTADO["ligado"]
    comeco = time.monotonic()
    achadas = procurar(pastas, dias, parar)
    if parar():
        return False
    for s in achadas:
        _ler_estado(s)
        try:
            _ver_o_encefalo(s)
        except Exception as erro:
            _dizer(u"série …%s: não conferi as sequências do encéfalo (%s)" % (s["uid"][-8:], type(erro).__name__))
    with _TRAVA:
        _SERIES.clear()
        _SERIES.update((s["uid"], s) for s in achadas)
        for uid in [u for u in _ESTADOS if u not in _SERIES]:
            _ESTADOS.pop(uid)
        _L.update(buscou=True, duracao=time.monotonic() - comeco)
        ESTADO["ultima_busca"] = time.time()
        if turno:
            turno["buscou"] = True
    _ACORDAR.set()
    return True


def _laco_da_busca():
    _prioridade_da_linha()
    while not _FIM.is_set():
        with _TRAVA:
            ligado, falta = ESTADO["ligado"], _L["primeira"] - time.monotonic()
        if ligado and falta > 0:
            _FIM.wait(falta)
            continue
        espera = 3600.0
        if ligado:
            _BUSCAR.clear()
            try:
                buscar()
                # GUARDA: numa pasta de rede grande a busca demora; o intervalo cresce com ela para a rede descansar.
                espera = max(_alcance()[2], 5 * _L["duracao"])
            except Exception as e:
                _dizer(u"a busca não terminou (%s: %s)" % (type(e).__name__, str(e)[:160]))
                espera = 60.0
        _BUSCAR.wait(espera)


def _abrir_linhas():
    with _TRAVA:
        if _FIM.is_set() or any(l.is_alive() for l in _L["linhas"]):
            return
        _L["linhas"] = [threading.Thread(target=f, name=n, daemon=True)
                        for f, n in ((_laco, "watcher-rodadas"), (_laco_da_busca, "watcher-busca"))]
        for linha in _L["linhas"]:
            linha.start()


def situacao():
    """O corpo de GET /api/watcher."""
    import radai_queue as Q
    import radai_queue_state as F
    with _TRAVA:
        d = dict(ESTADO)
    c = configuracao()
    series = [{"id": x["id"], "rotulo": x.get("rotulo") or u"", "rodada": x.get("rodada") or 0, "passos": x.get("passos") or []}
              for x in F.cards() if Q.e_do_watcher(x) and x.get("estado") not in Q.TERMINAIS]
    import radai_guarda
    d.update(ok=True, configuracao=c, perguntar=c["aprovado"] is None, series=series, ocupado=radai_guarda.ocupado())
    return d


def resumo_da_fila():
    with _TRAVA:
        return {k: ESTADO[k] for k in ("ligado", "pausado", "rodada", "faltam")}


def arrancar(app=None, log=None):
    """Chamada uma vez, no fim da abertura do app: liga, se a pessoa já aprovou. A primeira busca espera a tela abrir."""
    _L["log"], _L["app"] = log, app
    _L["primeira"] = time.monotonic() + ESPERA_AO_ABRIR_S
    c = configuracao()
    if not c["aprovado"] or not c["ao_abrir"]:
        return False
    # GUARDA: conferir uma pasta de rede fora do ar leva minutos; na abertura isso prenderia o app.
    threading.Thread(target=lambda: _FIM.wait(ESPERA_AO_ABRIR_S) or ligar(log=log), daemon=True).start()
    return True


def encerrar(prazo=20.0):
    """Para o laço no fechamento do app. True quando ele saiu dentro do prazo."""
    _FIM.set()
    with _TRAVA:
        job, linhas = _L["job"], list(_L["linhas"])
    if job is not None:
        job["cancelar"] = True
        ceder_a_vez()
        motor = sys.modules.get("engine")
        if motor is not None and job.get("jid"):
            motor._set(job["jid"], cancelar=True)
    _ACORDAR.set()
    _BUSCAR.set()
    fim = time.monotonic() + prazo
    for linha in linhas:
        linha.join(max(0.0, fim - time.monotonic()))
    return not any(linha.is_alive() for linha in linhas)




def configurar(corpo):
    """Grava as opções do Watcher. {"ok", "mudou", "laudo"?, "erro"?}; aprovar com `ao_abrir` liga na hora."""
    import radai_config
    corpo, mudancas, laudo = dict(corpo or {}), {}, None
    for campo, chave in (("aprovado", "WATCHER_APROVADO"), ("ao_abrir", "WATCHER_AO_ABRIR")):
        if corpo.get(campo) is not None:
            mudancas[chave] = "1" if corpo[campo] is True or str(corpo[campo]) == "1" else "0"
    for campo, chave in (("dias", "WATCHER_DIAS"), ("busca_min", "WATCHER_BUSCA_MIN")):
        if corpo.get(campo) is not None:
            mudancas[chave] = str(corpo[campo]).strip()
            erro = radai_config._aviso_da_chave(chave, mudancas[chave])
            if erro:
                return {"ok": False, "mudou": [], "erro": erro}
    if corpo.get("pasta") is not None:
        pasta = str(corpo["pasta"]).strip().strip('"')
        laudo = radai_config.validar_favorita(pasta) if pasta else None
        if laudo and not (laudo.get("existe") and laudo.get("leitura")):
            return {"ok": False, "mudou": [], "laudo": laudo, "erro": u"pasta recusada"}
        if pasta != configuracao()["pasta"]:
            mudancas["PASTA_FAVORITA"] = pasta
    if mudancas:
        W = sys.modules.get("radai_watcher")
        ok, erro = radai_config.escrever(radai_config.caminho_padrao(), mudancas, modelo=getattr(W, "DEFAULT_CFG", u""))
        if not ok:
            return {"ok": False, "mudou": [], "erro": erro}
    fora = {"ok": True, "mudou": sorted(mudancas)}
    if laudo:
        fora["laudo"] = laudo
    if mudancas.get("WATCHER_APROVADO") == "0":
        desligar()
    elif mudancas.get("WATCHER_APROVADO") == "1" and configuracao()["ao_abrir"]:
        fora["falta"] = ligar()["falta"]
    else:
        procurar_agora()
    return fora


def guardadas(teto=300):
    """As séries com resultado guardado, para a lista da tela: o que cada uma tem e quanto ocupa na pasta do paciente."""
    import radai_guarda
    itens = radai_guarda.listar(parar=_FIM.is_set)
    return {"ok": True, "ocupado": radai_guarda.ocupado(), "total": len(itens), "series": [
        {k: i.get(k) for k in ("uid", "pid", "date", "modalidade", "cortes", "estruturas", "editadas", "bytes", "bytes_limpar", "limpa")}
        for i in itens[:teto]]}


def limpar(uids):
    """Tira os mapas e as cópias de RTSTRUCT das séries dadas. A que está em preparo agora fica para depois."""
    import radai_guarda
    livrou, em_uso = 0, 0
    for uid in [str(u) for u in uids or ()][:5000]:
        with _TRAVA:
            ocupada = _L["uid"] == uid
        if ocupada:
            em_uso += 1
            continue
        livrou += radai_guarda.limpar(uid)
        with _TRAVA:
            serie = _SERIES.get(uid)
        if serie:
            _ler_estado(serie, de_novo=True)
    _ACORDAR.set()
    return dict(guardadas(), livrou=livrou, em_uso=em_uso)


def prontas(pedidas):
    """{uid: {"rodada", "prontas", "editadas"}} das séries pedidas por bilhete ou por uid."""
    import radai_guarda
    import radai_thumbnail
    guardadas, fora = None, {}
    for item in list(pedidas or ())[:500]:
        pasta, uid = radai_thumbnail.resolver(str(item or u""))
        pasta, uid = pasta or u"", uid or str(item or u"")
        if not pasta:
            with _TRAVA:
                pasta = (_SERIES.get(uid) or {}).get("pasta") or u""
        if not pasta and uid:
            if guardadas is None:
                guardadas = {s["uid"]: s["pasta"] for s in radai_guarda.listar()}
            pasta = guardadas.get(uid) or u""
        r = radai_guarda.resumo(pasta, uid) if pasta and uid else {}
        if r:
            fora[uid] = {k: r.get(k) for k in ("rodada", "prontas", "editadas")}
    return fora


def montar(app):
    """As rotas /api/watcher e /api/fila/pausar."""
    from fastapi import Request
    from fastapi.concurrency import run_in_threadpool

    async def corpo(request):
        try:
            c = await request.json()
        except Exception:
            c = None
        return c if isinstance(c, dict) else {}

    @app.get("/api/watcher")
    def _ler():
        return situacao()

    @app.post("/api/watcher/configurar")
    async def _configurar(request: Request):
        return await run_in_threadpool(configurar, await corpo(request))

    @app.post("/api/watcher/ligar")
    def _ligar():
        r = ligar()
        return dict(situacao(), **({} if r["ok"] else {"ok": False, "falta": r["falta"]}))

    @app.post("/api/watcher/desligar")
    def _desligar():
        return desligar()

    @app.post("/api/watcher/procurar")
    def _procurar():
        procurar_agora()
        return situacao()

    @app.get("/api/watcher/guardadas")
    async def _guardadas():
        return await run_in_threadpool(guardadas)

    @app.post("/api/watcher/limpar")
    async def _limpar(request: Request):
        c = await corpo(request)
        return await run_in_threadpool(limpar, c.get("series") if isinstance(c.get("series"), list) else [])

    @app.post("/api/watcher/prontas")
    async def _prontas(request: Request):
        c = await corpo(request)
        return {"ok": True, "series": await run_in_threadpool(prontas, c.get("series"))}

    @app.post("/api/fila/pausar")
    async def _pausar(request: Request):
        c = await corpo(request)
        d = await run_in_threadpool(pausar, c.get("pausar") is not False)
        return {"ok": True, "pausado": d["pausado"]}

    return app
