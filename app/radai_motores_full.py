# -*- coding: utf-8 -*-
import sys
import time

COD_CRANIO = "cranio_ct"
CODIGOS = (COD_CRANIO,)

MODELO_DO_MOTOR = {
    COD_CRANIO: "cranio_buti",
}


def modelos_do_entregue():
    import radai_hnlnl_engine as HN
    return tuple(sorted(set(MODELO_DO_MOTOR.values()) | {HN.IDENT}))


def estruturas_no_full():
    import radai_cranio_engine as CR
    from radai_quiasma import DESTINOS
    return {COD_CRANIO: tuple(sorted(set(CR.PARA_O_FULL.values()).union(DESTINOS)))}


def estruturas_no_oar():
    import radai_cranio_engine as CR
    from radai_quiasma import DESTINOS
    return {COD_CRANIO: tuple(sorted(CR.NO_OAR.union(DESTINOS)))}


def estruturas_do_motor(cod):
    from radai_quiasma import CHAVE, SO_DAQUI
    if cod == CHAVE:
        return sorted(SO_DAQUI)
    try:
        oar = list(estruturas_no_oar().get(cod) or ())
        full = list(estruturas_no_full().get(cod) or ())
    except Exception:
        return []
    return oar + [k for k in full if k not in oar]


SEM_PESO = u"sem_peso"
FALHOU = u"falhou"


class Extras(dict):

    def __init__(self):
        dict.__init__(self, orgaos={}, alvos={}, origem={}, observacoes={},
                      tempos=[], falhas=[])

    def vazio(self):
        return not self["orgaos"] and not self["alvos"]


def _registrar_falha(fora, cod, classe, motivo):
    fora["falhas"].append({"motor": u"%s" % cod, "classe": classe,
                           "motivo": (u"%s" % motivo)[:200]})


def falha_de_todos(pedidos, classe, motivo):
    fora = Extras()
    for cod in [c for c in CODIGOS if c in set(pedidos or ())]:
        _registrar_falha(fora, cod, classe, motivo)
    return fora


def falhas_dos_extras(extras):
    try:
        return [dict(f) for f in ((extras or {}).get("falhas") or ())
                if isinstance(f, dict) and f.get("motor")]
    except Exception:
        return []


def conferir_destinos(extras, permitidos_no_oar):
    fora = sorted(set((extras or {}).get("alvos") or {})
                  & set(permitidos_no_oar or ()))
    if fora:
        raise ValueError(u"PAREI: alvo na lista do OAR: %s" % u", ".join(fora))
    return True


def _registrador(log):
    def _log(m):
        if log:
            try:
                log(m)
            except Exception:
                pass
    return _log


def dizer_tempos(nome, tempos, log, inicio=None):
    if not log:
        return
    try:
        soma = sum(float(s) for _e, s in tempos)
        log(u"%s: %s; soma %.1f s" % (
            nome, u"; ".join(u"%s %.1f s" % (e, float(s)) for e, s in tempos),
            soma if inicio is None else (time.time() - inicio)))
    except Exception:
        pass


def quiasma_na_serie(ref, cruas, fora, log=None):
    """Via óptica e hipófise pela base do crânio, a partir dos nervos do encéfalo em TC. O quiasma da rede fica de reserva."""
    import radai_quiasma as Q
    _log = _registrador(log)
    reservas = fora.setdefault("reservas", {})
    t0 = time.time()
    try:
        from engine import FONTE_PADRAO
        fontes = {FONTE_PADRAO: (cruas or {}).get("head_glands_cavities"),
                  "cubero_hn": (cruas or {}).get("cubero_hn"), "cads_558": (cruas or {}).get("cads_558")}
        r = Q.na_serie(ref, [reservas.get(k) for k in Q.NERVOS], {k: v for k, v in fontes.items() if v},
                       tronco=fora["orgaos"].get("brain_brainstem"), reserva=fora["orgaos"].get("optic_chiasm"), partida=COD_CRANIO)
    except Q.SemPartida as e:
        _log(u"quiasma e hipófise (Braga): não saem nesta série — %s; fica o quiasma do encéfalo em TC" % e)
        return False
    reservas.update(r["nervos"])
    fora["elos_opticos"], fora["sobras_opticas"] = r["elos"], r["sobras"]
    fora["elos_ate"] = COD_CRANIO if r["motivo"] else Q.CHAVE
    if r["motivo"]:
        _log(u"quiasma e hipófise (Braga): não saem nesta série — %s; fica o quiasma do encéfalo em TC, com os nervos ligados a ele" % r["motivo"])
        return False
    if "optic_chiasm" in fora["orgaos"]:
        reservas["optic_chiasm"] = fora["orgaos"].pop("optic_chiasm")
    for k, m in r["orgaos"].items():
        fora["orgaos"][k] = m
        fora["origem"][k] = Q.CHAVE
        fora["observacoes"][k] = Q.descricao(k, r["ficha"])
    fora["tempos"].append((u"quiasma e hipófise", time.time() - t0))
    giro = r["ficha"]["giro"]
    _log(u"quiasma e hipófise (Braga): encaixe %.2f, simetria %.2f, flexão da cabeça %s; quiasma %.2f mL, hipófise %.2f mL; %.1f s"
         % (r["ficha"]["concordancia"], r["ficha"]["simetria"], u"não medida" if giro is None else u"%+.0f°" % giro,
            r["ficha"]["quiasma_ml"], r["ficha"]["hipofise_ml"], time.time() - t0))
    return True


def motores_na_serie(ref, cruas, motores, device="cpu", log=None,
                   modalidade="CT", python_exe=None, quiasma=True, progresso=None):
    import traceback
    _log = _registrador(log)
    fora = Extras()
    pedidos = [c for c in CODIGOS if c in set(motores or ())]
    if not pedidos:
        return fora
    if str(modalidade or "CT").upper() not in ("CT",):
        _log(u"motores do FULL (%s): nao rodam em %s — sao de TC"
             % (u", ".join(pedidos), modalidade))
        return fora
    try:
        import radai_geom
        import radai_output
        grade = radai_geom.Grade.de_sitk(ref)
        base = radai_output.cruas_da_base(cruas)
    except Exception as e:
        motivo = u"%s: %s" % (type(e).__name__, str(e)[:160])
        _log(u"motores do FULL (%s) FALHARAM antes de rodar (%s) — o resto "
             u"da serie segue" % (u", ".join(pedidos), motivo))
        for cod in pedidos:
            _registrar_falha(fora, cod, FALHOU, motivo)
        return fora
    t_total = time.time()

    for cod in pedidos:
        tempos = []
        t0 = time.time()
        try:
            if cod == COD_CRANIO:
                import radai_cranio_engine as CR
                m = CR.segmentar_serie(ref, base, grade, python_exe=python_exe,
                                 dispositivo=device, log=log, tempos=tempos, reservas=fora.setdefault("reservas", {}))
                for k, v in m.items():
                    fora["orgaos"][k] = v
                    fora["origem"][k] = cod
                    fora["observacoes"][k] = CR.descricao(k)
                if quiasma and m:
                    from radai_quiasma import CHAVE
                    if progresso:
                        progresso([CHAVE], "running")
                    try:
                        feito = quiasma_na_serie(ref, cruas, fora, log)
                    except Exception as e:
                        feito = None
                        _log(u"quiasma e hipófise (Braga): falhou (%s: %s); fica o quiasma do encéfalo em TC" % (type(e).__name__, str(e)[:160]))
                        _registrar_falha(fora, CHAVE, FALHOU, u"%s: %s" % (type(e).__name__, str(e)[:160]))
                    if progresso:
                        progresso([CHAVE], "failed" if feito is None else "completed" if feito else "empty")
        except Exception as e:
            ausente = getattr(sys.modules.get("radai_cranio_engine"),
                              "PesoAusente", None)
            if ausente is not None and isinstance(e, ausente):
                _log(u"motor %s SEM PESO nesta instalacao (%s) — faltam %s; "
                     u"o resto da serie segue"
                     % (cod, str(e)[:200],
                        u", ".join(estruturas_do_motor(cod))))
                _registrar_falha(fora, cod, SEM_PESO, str(e))
            else:
                motivo = u"%s: %s" % (type(e).__name__, str(e)[:160])
                _log(u"motor %s FALHOU (%s) — o resto da serie segue"
                     % (cod, motivo))
                _registrar_falha(fora, cod, FALHOU, motivo)
                try:
                    for linha in traceback.format_exc().strip().splitlines():
                        _log(u"   " + linha)
                except Exception:
                    pass
        tempos.append((u"total", time.time() - t0))
        dizer_tempos(u"motor %s" % cod, tempos[:-1], log, inicio=t0)
        fora["tempos"].append((u"motor %s" % cod, time.time() - t0))
    _log(u"motores do FULL: %d orgao(s), %d alvo(s), soma %.1f s"
         % (len(fora["orgaos"]), len(fora["alvos"]), time.time() - t_total))
    return fora
