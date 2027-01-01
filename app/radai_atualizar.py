# -*- coding: utf-8 -*-
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile

CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_CONSOLE = 0x00000010
CREATE_BREAKAWAY_FROM_JOB = 0x01000000

PASTA_DE_TRABALHO = u"radai_atualizar"
TETO_DA_DECISAO_S = 240
INTERVALO_DA_ESPERA_S = 2.0
ATRASO_DO_FECHAR_S = 1.5
TETO_DA_REABERTURA_MS = 600000
TETO_DO_PRONTO_S = 240.0

LIVRE = u"livre"
OCUPADO = u"ocupado"
ESPERANDO = u"esperando"
BAIXANDO = u"baixando"
PREPARANDO = u"preparando"
BUNDLE = u"bundle"
FECHANDO = u"fechando"
PREPARADOR = u"preparador"
ERRO = u"erro"
EM_ANDAMENTO = (ESPERANDO, BAIXANDO, PREPARANDO, FECHANDO)

SEGURA_NEURO = u"O NEURO RT está processando. Caso a atualização interrompa, o item deve ser solicitado novamente."
SEGURA_LUNG = u"O 4D CT & ITV está processando uma série. Aguarde o término antes de atualizar."
SEGURA_ESCALA = u"O DicomBridge está detectando a escala de uma imagem. Aguarde o término antes de atualizar."
SEGURA_VIGIA = u"A série do Vigia está rodando."
SEGURA_LOTE = u"O lote do «Rodar agora» está rodando."
SEGURA_TURNO = u"A Ronda Automática está aberta."
SEGURA_TURNO_NA_FILA = u"A Ronda Automática está na fila."

M_SEM_NOVA = u"Não há versão nova para instalar."
M_NAO_INSTALADO = (u"Este programa não roda de uma instalação: a atualização "
                   u"automática vale só para o programa instalado.")
M_DOWNLOAD = (u"O download do instalador falhou ou não confere com a release; "
              u"nada foi executado.")
M_OUTRO = u"O instalador baixado não é desta instalação; nada foi executado."
M_DECISAO = u"Não consegui decidir se a atualização pode ser só do código."
M_ABRIR = u"Não consegui abrir o atualizador."
M_PASTA = u"Não consegui preparar a pasta da atualização."

SO_DO_ORIGINAL = (u"comecar", u"esperar", u"interromper", u"bundle", u"instalador")

_TRAVA = threading.RLock()
_E = {"etapa": LIVRE, "motivo_chave": u"", "detalhe": u"", "progresso": 0,
      "tamanho_gib": None, "disco_gib": None, "tempo_min": None,
      "versao_nova": u""}
_CTX = {"ler_vigia": None, "log": None, "porta": None, "segurei": False,
        "raiz": u"", "pasta": u"", "cancelar": False, "bps": 0.0}


def _log(m):
    f = _CTX.get("log")
    if f:
        try:
            f(u"[atualizar] " + m)
        except Exception:
            pass


def _mudar(**kw):
    with _TRAVA:
        _E.update(kw)


def etapa():
    with _TRAVA:
        return _E["etapa"]


def o_que_segura(status):
    try:
        import radai_queue_state as Q
        dono = Q.quem_tem_a_vez().get("dono")
        if dono == "lote":
            return SEGURA_LOTE
        if dono == "vigia":
            return SEGURA_VIGIA
        if dono == "neuro":
            return SEGURA_NEURO
        if dono == "lung":
            return SEGURA_LUNG
        if dono == "bridge-escala":
            return SEGURA_ESCALA
    except ImportError:
        pass
    s = status if isinstance(status, dict) else {}
    if s.get("overnight"):
        return SEGURA_TURNO
    oc = s.get("ocupado")
    # GUARDA: o Watcher para quando o app vai fechar; ele não adia a atualização.
    if oc and not (isinstance(oc, dict) and oc.get("quem") == u"watcher"):
        quem = oc.get("quem") if isinstance(oc, dict) else u""
        return SEGURA_LOTE if quem == u"lote" else SEGURA_VIGIA
    if s.get("current"):
        return SEGURA_VIGIA
    if s.get("turno_agendado"):
        return SEGURA_TURNO_NA_FILA
    return None


def _status():
    f = _CTX.get("ler_vigia")
    if not f:
        return {}
    try:
        return f() or {}
    except Exception:
        return {}


def _segurar_a_fila(sim):
    try:
        import radai_queue_state as Q
        Q.pedir_fechar_ao_fim(bool(sim))
        _CTX["segurei"] = bool(sim)
    except Exception:
        pass


def _soltar_se_segurei():
    if _CTX.get("segurei"):
        _segurar_a_fila(False)


def codigo_alterado():
    import radai_original
    return radai_original.alterada()


def _bloqueio_do_alterado():
    import radai_original
    return radai_original.M_ATUALIZAR


def pasta_do_programa():
    try:
        import radai_version
        return radai_version.pasta_do_programa()
    except Exception:
        return u""


def e_instalacao(pasta):
    return bool(pasta) and all(os.path.isfile(os.path.join(pasta, *p)) for p in (
        ("python", "python.exe"), ("radai_lancador.py",), ("entrega.txt",)))


def _dentro(filho, pai):
    try:
        f = os.path.normcase(os.path.realpath(filho))
        p = os.path.normcase(os.path.realpath(pai)).rstrip("\\/") + os.sep
        return f.startswith(p)
    except Exception:
        return True


def pasta_de_trabalho(programa, base=None):
    base = (base or os.environ.get("RADAI_TEMP_DO_USUARIO")
            or tempfile.gettempdir())
    p = os.path.join(base, PASTA_DE_TRABALHO)
    # GUARDA: o instalador baixado nunca mora dentro da pasta do programa,
    # que o proprio atualizador sobrescreve.
    if programa and _dentro(p, programa):
        return u""
    return p


def extrair(arquivo, destino):
    os.makedirs(destino, exist_ok=True)
    base = os.path.normcase(os.path.realpath(destino)).rstrip("\\/") + os.sep
    n = 0
    with zipfile.ZipFile(arquivo) as z:
        for info in z.infolist():
            alvo = os.path.realpath(os.path.join(destino, info.filename))
            if not os.path.normcase(alvo).startswith(base):
                raise ValueError(u"o arquivo baixado grava fora da pasta da "
                                 u"extração: %s" % info.filename[:80])
            if info.is_dir():
                os.makedirs(alvo, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(alvo), exist_ok=True)
            with z.open(info) as o, io.open(alvo, "wb") as d:
                shutil.copyfileobj(o, d)
            n += 1
    return n


def raiz_do_pacote(pasta):
    if os.path.isfile(os.path.join(pasta, "packager", "UPDATE.ps1")):
        return pasta
    try:
        for nome in sorted(os.listdir(pasta)):
            c = os.path.join(pasta, nome)
            if os.path.isfile(os.path.join(c, "packager", "UPDATE.ps1")):
                return c
    except Exception:
        pass
    return u""


def campo_da_entrega(pasta, chave):
    try:
        with io.open(os.path.join(pasta, "entrega.txt"), encoding="utf-8-sig", errors="replace") as arquivo:
            for linha in arquivo:
                linha = linha.strip()
                if linha.upper().startswith(chave.upper() + "="):
                    return linha.split("=", 1)[1].strip()
    except Exception:
        pass
    return u""


def mesma_versao(a, b):
    try:
        import radai_version as V
        return bool(a) and bool(b) and not V._maior(a, b) and not V._maior(b, a)
    except Exception:
        return False


def powershell():
    raiz = os.environ.get("SystemRoot") or u"C:\\Windows"
    c = os.path.join(raiz, "System32", "WindowsPowerShell", "v1.0",
                     "powershell.exe")
    return c if os.path.isfile(c) else u"powershell.exe"


def ambiente_do_atualizador(base=None):
    try:
        import radai_lancador
        return radai_lancador.ambiente_do_sucessor(base)
    except Exception:
        return dict(os.environ if base is None else base)


def decidir(raiz, programa, rodar=None):
    rodar = rodar or subprocess.run
    upd = os.path.join(raiz, "packager", "UPDATE.ps1")
    kw = {"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        p = rodar([powershell(), "-NoProfile", "-NonInteractive",
                   "-ExecutionPolicy", "Bypass", "-File", upd,
                   "-Destino", programa, "-SoDecidir"],
                  capture_output=True, stdin=subprocess.DEVNULL,
                  timeout=TETO_DA_DECISAO_S, env=ambiente_do_atualizador(),
                  **kw)
    except Exception as e:
        return None, u"%s: %s" % (type(e).__name__, str(e)[:120])
    saida = ((p.stdout or b"") + (p.stderr or b"")).decode("cp1252", "replace")
    if p.returncode == 0 and u"DECISAO=codigo" in saida:
        return u"codigo", saida
    if p.returncode == 3 and u"DECISAO=pacote" in saida:
        return u"pacote", saida
    cauda = u" | ".join(l.strip() for l in saida.splitlines() if l.strip())[-300:]
    return None, u"codigo %s: %s" % (p.returncode, cauda)


def tamanho_do_pacote(raiz):
    try:
        with io.open(os.path.join(raiz, "packager", "catalogo.json"),
                     encoding="utf-8-sig") as f:
            p = (json.load(f) or {}).get("pacote") or {}
        return float(p.get("download_gib") or 0) or None, \
            float(p.get("disco_gib") or 0) or None
    except Exception:
        return None, None


def tempo_estimado_min(download_gib, bps):
    if not download_gib or not bps or bps <= 0:
        return None
    return int(round(download_gib * 1024 ** 3 / float(bps) / 60.0)) or 1


def lancar_atualizador(raiz, programa, pid, popen=None, *, offline=False):
    popen = popen or subprocess.Popen
    upd = os.path.join(raiz, "packager", "UPDATE.ps1")
    fd, pronto = tempfile.mkstemp(prefix="_atualizador_pronto_", suffix=".json", dir=raiz)
    os.close(fd)
    os.remove(pronto)
    chave = secrets.token_hex(16)
    cmd = [powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
           upd, "-Destino", programa, "-SemPerguntar", "-EsperarPid",
           str(int(pid)), "-Reabrir", "-SinalPronto",
           pronto, "-ChavePronto", chave]
    if offline:
        cmd.append("-SomenteLocal")
    kw = dict(close_fds=True, cwd=os.path.dirname(upd),
              env=ambiente_do_atualizador())
    base = CREATE_NEW_CONSOLE if os.name == "nt" else 0
    try:
        processo = popen(cmd, creationflags=base | (
            CREATE_BREAKAWAY_FROM_JOB if os.name == "nt" else 0), **kw)
    except OSError:
        import radai_job
        if radai_job.flags_de_saida():
            raise
        processo = popen(cmd, creationflags=base, **kw)
    processo.radai_sinal_pronto = pronto
    processo.radai_chave_pronto = chave
    return processo


def esperar_atualizador_pronto(raiz, processo, teto_s=TETO_DO_PRONTO_S,
                               relogio=time.monotonic, dormir=time.sleep):
    pronto = getattr(processo, "radai_sinal_pronto", "")
    chave = getattr(processo, "radai_chave_pronto", "")
    if not pronto or not chave:
        return False
    processo.radai_resultado_pronto = "tempo"
    fim = relogio() + float(teto_s)
    while relogio() < fim:
        if processo.poll() is not None:
            processo.radai_resultado_pronto = "saiu"
            return False
        try:
            with io.open(pronto, encoding="utf-8-sig") as f:
                dado = json.load(f)
            if int(dado.get("pid", 0)) == processo.pid and dado.get("chave") == chave:
                if dado.get("pronto") is True:
                    processo.radai_resultado_pronto = "pronto"
                    return True
                if dado.get("erro"):
                    processo.radai_resultado_pronto = "erro"
                    return False
        except (OSError, ValueError, TypeError):
            pass
        dormir(0.1)
    return False


def lancar_preparador(raiz, programa, versao_aqui, popen=None, *, offline=False):
    popen = popen or subprocess.Popen
    prep = os.path.join(raiz, "packager", "prepare.ps1")
    amb = ambiente_do_atualizador()
    if offline:
        amb["RADAI_SETUP_OFFLINE"] = "1"
        amb["RADAI_SETUP_SINAL"] = secrets.token_hex(16)
    amb["RADAI_ATUALIZAR_APP"] = programa
    amb["RADAI_ATUALIZAR_APP_DE"] = versao_aqui or u"0"
    cmd = [powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-STA",
           "-WindowStyle", "Hidden", "-File", prep]
    kw = dict(stdin=subprocess.DEVNULL, close_fds=True,
              cwd=os.path.dirname(prep), env=amb)
    base = CREATE_NEW_CONSOLE if os.name == "nt" else 0
    try:
        processo = popen(cmd, creationflags=base | (
            CREATE_BREAKAWAY_FROM_JOB if os.name == "nt" else 0), **kw)
    except OSError:
        import radai_job
        if radai_job.flags_de_saida():
            raise
        processo = popen(cmd, creationflags=base, **kw)
    if offline:
        processo.radai_sinal_pronto = os.path.join(raiz, "_preparador_pronto.json")
        processo.radai_chave_pronto = amb["RADAI_SETUP_SINAL"]
    return processo


def _minimizar_as_janelas():
    try:
        import radai_janela
        r = radai_janela.minimizar(None)
        if not r.get("ok"):
            _log(u"a janela do app nao foi achada para minimizar; o "
                 u"atualizador pode abrir por tras dela")
    except Exception:
        pass


def _encerrar_o_motor(porta, atraso_s=ATRASO_DO_FECHAR_S):
    def _fim():
        time.sleep(atraso_s)
        try:
            import radai_lancador
            radai_lancador.pedir_para_encerrar(int(porta))
        except Exception as e:
            _log(u"nao consegui pedir o encerramento (%s)" % type(e).__name__)
    threading.Thread(target=_fim, name="radai-atualizar-fecha",
                     daemon=False).start()


def _falhar(chave, detalhe=u""):
    _soltar_se_segurei()
    _mudar(etapa=ERRO, motivo_chave=chave, detalhe=detalhe or u"")
    _log(u"nao aconteceu: %s %s" % (chave, detalhe or u""))


def _fluxo(interromper, apenas_codigo=False):
    import radai_version as V
    programa = pasta_do_programa()
    if not e_instalacao(programa):
        return _falhar(M_NAO_INSTALADO)
    info = V.ultima_consulta()
    if info.get("estado") != u"nova":
        return _falhar(M_SEM_NOVA)
    versao = str(info.get("versao") or u"")
    inst = info.get("instalador") or {}
    if not inst.get("url"):
        info = V.consultar()
        inst = info.get("instalador") or {}
        versao = str(info.get("versao") or versao)
    _mudar(versao_nova=versao)
    pasta = pasta_de_trabalho(programa)
    if not pasta:
        return _falhar(M_PASTA)
    try:
        if os.path.isdir(pasta):
            shutil.rmtree(pasta)
        os.makedirs(pasta)
    except Exception as e:
        return _falhar(M_PASTA, u"%s: %s" % (type(e).__name__, str(e)[:120]))
    _CTX["pasta"] = pasta
    _log(u"baixando o instalador da v%s (%s)" % (versao, info.get("fonte") or u"fonte configurada"))

    def _prog(n, total):
        _mudar(progresso=int(100.0 * n / total) if total else 0)
    r = V.baixar_instalador(inst, os.path.join(pasta, u"baixado"),
                            progresso=_prog)
    if not r.get("ok") and not _CTX.get("cancelar") and info.get("fonte") == "github":
        espelho = V.consultar_espelho(forcar=True)
        outro = espelho.get("instalador") or {}
        if (V._maior(versao, V._entrega_txt()) and mesma_versao(espelho.get("versao"), versao)
                and inst.get("sha256") and outro.get("sha256") == inst.get("sha256")
                and outro.get("tamanho") == inst.get("tamanho")):
            _log(u"download do GitHub indisponível; tentando cópia idêntica no site")
            r = V.baixar_instalador(outro, os.path.join(pasta, u"baixado"),
                                    progresso=_prog)
    if _CTX.get("cancelar"):
        _limpar_pasta()
        return None
    if not r.get("ok"):
        return _falhar(M_DOWNLOAD, r.get("motivo") or u"")
    _CTX["bps"] = (r["bytes"] / r["segundos"]) if r.get("segundos", 0) >= 0.3 \
        else 0.0
    _log(u"instalador conferido: tamanho e soma SHA-256 da release")
    _mudar(etapa=PREPARANDO, progresso=100)
    try:
        extrair(r["arquivo"], os.path.join(pasta, u"extraido"))
    except Exception as e:
        return _falhar(M_OUTRO, u"%s: %s" % (type(e).__name__, str(e)[:160]))
    raiz = raiz_do_pacote(os.path.join(pasta, u"extraido"))
    if not raiz:
        return _falhar(M_OUTRO, u"o arquivo baixado nao traz o "
                                u"packager\\UPDATE.ps1")
    projeto = campo_da_entrega(programa, u"PROJETO")
    if campo_da_entrega(raiz, u"PROJETO") != projeto or not mesma_versao(
            campo_da_entrega(raiz, u"VERSAO"), versao):
        return _falhar(M_OUTRO, u"entrega.txt: %s %s, e a instalacao e %s v%s"
                       % (campo_da_entrega(raiz, u"PROJETO"),
                          campo_da_entrega(raiz, u"VERSAO"), projeto, versao))
    _CTX["raiz"] = raiz
    decisao, saida = decidir(raiz, programa)
    if _CTX.get("cancelar"):
        _limpar_pasta()
        return None
    if decisao is None:
        return _falhar(M_DECISAO, saida)
    if decisao == u"pacote":
        adicional = re.search(r"(?m)^MOTIVO=PATCH_BYTES=([1-9][0-9]{0,14})\s*$", saida or "")
        if adicional:
            n = int(adicional[1])
            _mudar(etapa=BUNDLE, patch_bytes=n, tamanho_gib=n / 1024**3,
                   disco_gib=2 * n / 1024**3, tempo_min=tempo_estimado_min(n / 1024**3, _CTX.get("bps")))
            _soltar_se_segurei()
            _log(u"Adicionais de patch disponíveis. Aguardando confirmação no instalador.")
            return None
        if apenas_codigo:
            return _falhar(M_DECISAO, u"Esta versão requer um ambiente novo. "
                           u"A instalação atual foi preservada. "
                           u"Use o instalador em uma estação com acesso aos recursos.")
        dl, disco = tamanho_do_pacote(raiz)
        _mudar(etapa=BUNDLE, tamanho_gib=dl, disco_gib=disco,
               tempo_min=tempo_estimado_min(dl, _CTX.get("bps")))
        _soltar_se_segurei()
        _log(u"a v%s precisa de pacote novo: espera a segunda confirmacao"
             % versao)
        return None
    if interromper and o_que_segura(_status()) == SEGURA_LUNG:
        _soltar_se_segurei()
        _mudar(etapa=OCUPADO, motivo_chave=SEGURA_LUNG)
        return None
    if interromper and not _interromper_neuro():
        return None
    if not interromper:
        segura = o_que_segura(_status())
        if segura:
            _soltar_se_segurei()
            _mudar(etapa=OCUPADO, motivo_chave=segura)
            return None
    if _CTX.get("cancelar"):
        _limpar_pasta()
        return None
    return _aplicar_codigo(raiz, programa)


def _aplicar_codigo(raiz, programa, *, offline=False):
    try:
        opcoes = {"offline": True} if offline else {}
        p = lancar_atualizador(raiz, programa, os.getpid(), **opcoes)
    except Exception as e:
        return _falhar(M_ABRIR, u"%s: %s" % (type(e).__name__, str(e)[:120]))
    try:
        import radai_pulso
        radai_pulso.poupar(p.pid)
    except Exception:
        pass
    if offline:
        _CTX["setup_offline"] = p
    if not esperar_atualizador_pronto(raiz, p):
        if getattr(p, "radai_resultado_pronto", "tempo") == "tempo":
            try:
                if p.poll() is None:
                    p.terminate()
                    p.wait(timeout=5)
            except Exception as e:
                _log(u"nao consegui cancelar o atualizador sem prontidao (%s)" % type(e).__name__)
        return _falhar(M_ABRIR, u"O atualizador não confirmou que está pronto; o app continua aberto.")
    _log(u"so o codigo muda: o atualizador abriu (PID %s), o app fecha e "
         u"reabre sozinho" % getattr(p, "pid", u"?"))
    _mudar(etapa=FECHANDO)
    porta = _CTX.get("porta")
    if porta:
        _encerrar_o_motor(porta)
    return None


def _interromper_neuro():
    import radai_queue_state as Q
    Q.cancelar_neuro_ativo()
    while Q.quem_tem_a_vez().get("dono") == "neuro":
        if _CTX.get("cancelar"):
            return False
        time.sleep(INTERVALO_DA_ESPERA_S)
    return True


def _rodar_fluxo(interromper, apenas_codigo=False):
    try:
        _fluxo(interromper, apenas_codigo=True) if apenas_codigo else _fluxo(interromper)
    except Exception as e:
        _falhar(M_DECISAO, u"%s: %s" % (type(e).__name__, str(e)[:160]))


def _iniciar(interromper, apenas_codigo=False):
    _CTX["cancelar"] = False
    _mudar(etapa=BAIXANDO, motivo_chave=u"", detalhe=u"", progresso=0,
           tamanho_gib=None, disco_gib=None, tempo_min=None, patch_bytes=None)
    _segurar_a_fila(True)
    args = (bool(interromper), True) if apenas_codigo else (bool(interromper),)
    threading.Thread(target=_rodar_fluxo, args=args,
                     name="radai-atualizar", daemon=True).start()


def _registrar_tentativa_no_arranque(programa, versao):
    if not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){1,3}", versao):
        return False
    try:
        pasta = os.path.join(programa, "_instalacao")
        os.makedirs(pasta, exist_ok=True)
        with io.open(os.path.join(pasta, "atualizacao-automatica-v%s.txt" % versao),
                     "x", encoding="ascii") as f:
            f.write(versao + "\n")
        return True
    except FileExistsError:
        return False
    except OSError:
        _log(u"não foi possível reservar a tentativa; atualização manual disponível")
        return False


def _offline_ativo():
    processo = _CTX.get("setup_offline")
    return bool(_CTX.get("recebendo_setup") or (processo is not None and processo.poll() is None))


def _impedimento_offline(programa):
    if not e_instalacao(programa):
        return M_NAO_INSTALADO
    if etapa() not in (LIVRE, ERRO):
        return "Aguarde a conclusão da atualização."
    return o_que_segura(_status())


def abrir_setup_offline(programa, pasta, digest):
    if codigo_alterado():
        return {"erro": _bloqueio_do_alterado()}
    import radai_setup_offline as offline
    raiz, atual, nova = offline.preparar(programa, pasta, digest)
    decisao, saida = decidir(raiz, programa)
    if decisao not in ("codigo", "pacote"):
        _log(M_DECISAO + " " + saida)
        return {"erro": M_DECISAO}
    with _TRAVA:
        motivo = _impedimento_offline(programa)
        if motivo:
            return {"erro": motivo}
        if not mesma_versao(campo_da_entrega(programa, "VERSAO"), atual):
            return {"erro": offline.INVALIDO}
        if decisao == "codigo":
            if not _CTX.get("porta"):
                return {"erro": M_ABRIR}
            _mudar(etapa=PREPARANDO, progresso=100, versao_nova=nova, motivo_chave="", detalhe="")
            _segurar_a_fila(True)
        else:
            try:
                processo = lancar_preparador(raiz, programa, atual, offline=True)
            except OSError:
                return {"erro": M_ABRIR}
            _CTX["setup_offline"] = processo
            try:
                import radai_pulso
                radai_pulso.poupar_enquanto_vivo(processo)
            except Exception:
                pass
    if decisao == "pacote" and not esperar_atualizador_pronto(raiz, processo, teto_s=120):
        if getattr(processo, "radai_resultado_pronto", "") == "tempo" and processo.poll() is None:
            processo.terminate()
            processo.wait(timeout=5)
        return {"erro": M_ABRIR}
    if decisao == "codigo":
        _aplicar_codigo(raiz, programa, offline=True)
        if etapa() != FECHANDO:
            return {"erro": _E.get("motivo_chave") or M_ABRIR}
        processo = _CTX["setup_offline"]

    def limpar_ao_sair():
        processo.wait()
        shutil.rmtree(pasta, ignore_errors=True)

    threading.Thread(target=limpar_ao_sair, daemon=True, name="setup-local").start()
    return {"ativo": True, "modo": decisao}


def iniciar_no_arranque(info, porta):
    if info.get("estado") != "nova" or info.get("fonte") != "espelho" or not porta:
        return
    if codigo_alterado():
        return
    with _TRAVA:
        programa = pasta_do_programa()
        if _offline_ativo() or etapa() != LIVRE or not e_instalacao(programa) or o_que_segura(_status()):
            return
        if not _registrar_tentativa_no_arranque(programa, str(info.get("versao") or "")):
            return
        _CTX["porta"] = int(porta)
        _iniciar(False, apenas_codigo=True)


def _esperar():
    while etapa() == ESPERANDO:
        if o_que_segura(_status()) is None:
            _log(u"o que segurava terminou: a atualizacao comeca")
            _iniciar(False)
            return
        time.sleep(INTERVALO_DA_ESPERA_S)


def _limpar_pasta():
    p = _CTX.get("pasta")
    if p and os.path.isdir(p):
        shutil.rmtree(p, ignore_errors=True)
    _CTX["pasta"] = u""
    _CTX["raiz"] = u""


def agir(acao, porta=None):
    if porta:
        _CTX["porta"] = int(porta)
    acao = str(acao or u"")
    with _TRAVA:
        atual = _E["etapa"]
        if acao in SO_DO_ORIGINAL and codigo_alterado():
            _mudar(etapa=ERRO, motivo_chave=_bloqueio_do_alterado(), detalhe=u"")
            return estado_publico()
        if _offline_ativo() and acao in ("comecar", "interromper", "esperar", "bundle", "instalador"):
            return estado_publico()
        if acao in (u"comecar", u"esperar", u"interromper") and \
                atual in EM_ANDAMENTO:
            return estado_publico()
        if acao == u"consultar":
            import radai_version as V
            V.iniciar_consulta(forcar=True, ambas=True)
        elif acao == u"comecar":
            try:
                import radai_version as V
                nova = V.ultima_consulta().get("estado") == u"nova"
            except Exception:
                nova = False
            if not nova:
                _mudar(etapa=ERRO, motivo_chave=M_SEM_NOVA, detalhe=u"")
                return estado_publico()
            if not e_instalacao(pasta_do_programa()):
                _mudar(etapa=ERRO, motivo_chave=M_NAO_INSTALADO, detalhe=u"")
                return estado_publico()
            segura = o_que_segura(_status())
            if segura:
                _mudar(etapa=OCUPADO, motivo_chave=segura, detalhe=u"")
                return estado_publico()
            _iniciar(False)
        elif acao == u"esperar":
            if o_que_segura(_status()) is None:
                _iniciar(False)
            else:
                _mudar(etapa=ESPERANDO, detalhe=u"")
                _segurar_a_fila(True)
                _log(u"espera a fila terminar para atualizar")
                threading.Thread(target=_esperar, name="radai-atualizar-espera",
                                 daemon=True).start()
        elif acao == u"interromper":
            _log(u"a pessoa confirmou interromper o que rodava para atualizar")
            _iniciar(True)
        elif (acao == u"bundle" and atual == BUNDLE) or (
                acao == u"instalador" and atual == ERRO
                and _E.get("motivo_chave") == M_DECISAO and _CTX.get("raiz")):
            try:
                import radai_version as V
                aqui = V._entrega_txt()
                lancar_preparador(_CTX.get("raiz"), pasta_do_programa(), aqui)
            except Exception as e:
                _falhar(M_ABRIR, u"%s: %s" % (type(e).__name__, str(e)[:120]))
                return estado_publico()
            _log(u"o instalador da versao nova abriu para o pacote completo")
            _mudar(etapa=PREPARADOR)
            _minimizar_as_janelas()
        elif acao == u"cancelar" and atual != FECHANDO:
            _CTX["cancelar"] = True
            _soltar_se_segurei()
            if atual != PREPARADOR:
                _limpar_pasta()
            _mudar(etapa=LIVRE, motivo_chave=u"", detalhe=u"")
    return estado_publico()


def estado_publico():
    with _TRAVA:
        d = dict(_E)
    d["pid"] = os.getpid()
    d["radai"] = True
    try:
        import radai_janela
        d["janela_pronta"] = radai_janela.pronta_para_atualizacao()
    except Exception:
        d["janela_pronta"] = False
    try:
        import radai_version as V
        t = V.para_a_tela()
        d.update({"aqui": t.get("aqui"), "publicada": t.get("publicada"),
                  "link": t.get("link"), "nova": t.get("nova"),
                  "alterada": bool(t.get("alterada")),
                  "consulta_estado": t.get("estado"),
                  "consulta_fonte": t.get("fonte"),
                  "consulta_erro": t.get("erro"),
                  "consulta_origens": t.get("origens"),
                  "consultando": bool(t.get("consultando"))})
    except Exception:
        pass
    d["pode_abrir_instalador"] = bool(d.get("etapa") == ERRO
        and d.get("motivo_chave") == M_DECISAO and _CTX.get("raiz"))
    return d


def versao_js():
    try:
        import radai_version as V
        d = V.para_a_tela()
    except Exception:
        d = {"estado": u"erro", "nova": False, "consultando": False}
    corpo = json.dumps({"estado": d.get("estado"), "nova": bool(d.get("nova")),
                        "consultando": bool(d.get("consultando"))})
    return u"window.radaiVersao&&window.radaiVersao(%s);\n" % (
        corpo.replace(u"</", u"<\\/"))


def limpar_o_baixado(programa=None):
    # GUARDA: so o .zip baixado sai no arranque; a pasta extraida pode ser a
    # do preparador ou a do atualizador que ainda esta terminando.
    pasta = pasta_de_trabalho(programa if programa is not None
                              else pasta_do_programa())
    alvo = os.path.join(pasta, u"baixado") if pasta else u""
    if alvo and os.path.isdir(alvo):
        shutil.rmtree(alvo, ignore_errors=True)
        return True
    return False


def montar(app, ler_vigia=None, registrar=None):
    from fastapi import Request
    from starlette.responses import JSONResponse, Response
    _CTX["ler_vigia"] = ler_vigia
    _CTX["log"] = registrar
    try:
        limpar_o_baixado()
    except Exception:
        pass

    @app.get("/api/versao.js")
    def _versao_js():
        return Response(content=versao_js(),
                        media_type="application/javascript",
                        headers={"Cache-Control": "no-store"})

    @app.get("/api/setup-offline/pelve/estado")
    def _pelve_estado():
        import radai_pelve as motor
        pronto = motor.disponivel()
        estado = "ready" if pronto else ("partial" if motor.pastas()[0].is_dir() else "missing")
        return JSONResponse({"codigo": "C19", "estado": estado}, headers={"Cache-Control": "no-store"})

    @app.get("/api/setup-offline/pelve/progresso")
    def _pelve_progresso():
        with _TRAVA:
            return JSONResponse({"progresso": _CTX.get("pelve_progresso", "")},
                                headers={"Cache-Control": "no-store"})

    @app.post("/api/setup-offline/pelve/baixar")
    def _pelve_baixar(request: Request):
        import radai_pelve_patch as patch
        import radai_setup_offline as offline
        if (not offline.envio_local(request.scope, request.headers)
                or request.headers.get("x-radai-patch") != "pelve-c19"):
            return JSONResponse({"erro": "Acesso local obrigatório."}, status_code=403)
        import radai_config
        if radai_config.envio_externo() is not True:
            return JSONResponse({"erro": radai_config.FRASE_ENVIO_DESLIGADO}, status_code=409)
        programa = pasta_do_programa()
        with _TRAVA:
            motivo = "Aguarde a conclusão da atualização." if _offline_ativo() else _impedimento_offline(programa)
            if motivo:
                return JSONResponse({"erro": motivo}, status_code=409)
            _CTX["recebendo_setup"] = True
            _CTX["pelve_progresso"] = "Preparando o patch da pelve…"

        def informar(texto):
            with _TRAVA:
                _CTX["pelve_progresso"] = texto.strip()[:160]

        try:
            if not patch.compativel(programa):
                return JSONResponse({"erro": "Confira a instalação completa da base 9.0 ou superior."}, status_code=409)
            base = pasta_de_trabalho(programa)
            if not base:
                return JSONResponse({"erro": M_PASTA}, status_code=500)
            os.makedirs(base, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=base, prefix="pelve-c19-") as pasta:
                pacote = patch.montar(pasta, rede=True, log=informar)
                informar("Verificando os pesos da pelve…")
                motivo = _impedimento_offline(programa)
                if motivo:
                    return JSONResponse({"erro": motivo}, status_code=409)
                patch.instalar(pacote, programa)
            return {"versao": "C19", "modo": "pelve"}
        except (ValueError, OSError, zipfile.BadZipFile) as exc:

            detalhe = str(exc) if isinstance(exc, ValueError) else ""
            if detalhe not in ("Reserve 2,6 GB para preparar o patch.", "Espaço insuficiente para o patch."):
                detalhe = "Não foi possível preparar o patch. Tente de novo ou traga o ZIP pelo instalador."
            return JSONResponse({"erro": detalhe}, status_code=422)
        finally:
            with _TRAVA:
                _CTX.pop("pelve_progresso", None)
                _CTX.pop("recebendo_setup", None)

    @app.post("/api/setup-offline/pacote")
    async def _offline(request: Request):
        import radai_setup_offline as offline
        from starlette.concurrency import run_in_threadpool
        from starlette.requests import ClientDisconnect
        from pathlib import Path
        import hashlib
        import errno

        if not offline.envio_local(request.scope, request.headers):
            return JSONResponse({"erro": "Acesso local obrigatório."}, status_code=403)
        try:
            tamanho = int(request.headers.get("content-length", ""))
        except ValueError:
            tamanho = 0
        pelve = request.headers.get("x-radai-patch") == "pelve-c19"
        if pelve:
            import radai_pelve_patch as patch
        if not 0 < tamanho <= (patch.LIMITE if pelve else offline.MAX_ZIP):
            return JSONResponse({"erro": offline.INVALIDO}, status_code=413)
        if not pelve and codigo_alterado():
            return JSONResponse({"erro": _bloqueio_do_alterado()}, status_code=409)
        idioma = request.headers.get("x-radai-idioma", "pt-BR")[:12]
        programa = pasta_do_programa()
        with _TRAVA:
            motivo = "Aguarde a conclusão da atualização." if _offline_ativo() else _impedimento_offline(programa)
            if motivo:
                return JSONResponse({"erro": motivo}, status_code=409)
            servidor = request.scope.get("server")
            if servidor and servidor[1]:
                _CTX["porta"] = int(servidor[1])
            _CTX["recebendo_setup"] = True
        pasta = None
        try:
            base = pasta_de_trabalho(programa)
            if not base:
                return JSONResponse({"erro": M_PASTA}, status_code=500)
            os.makedirs(base, exist_ok=True)
            pasta = tempfile.mkdtemp(prefix="local-suite-setup-", dir=base)
            copia = Path(pasta) / "setup.zip"
            if shutil.disk_usage(pasta).free < tamanho:
                return JSONResponse({"erro": "Não há espaço livre suficiente para copiar o ZIP local."}, status_code=507)
            soma = hashlib.sha256()
            recebido = 0
            with copia.open("xb") as saida:
                def gravar(bloco):
                    soma.update(bloco)
                    saida.write(bloco)
                async for bloco in request.stream():
                    recebido += len(bloco)
                    if recebido > tamanho:
                        return JSONResponse({"erro": offline.INVALIDO}, status_code=413)
                    if bloco:
                        await run_in_threadpool(gravar, bloco)
            if recebido != tamanho:
                return JSONResponse({"erro": offline.INVALIDO}, status_code=400)
            if pelve:
                if not patch.compativel(programa):
                    return JSONResponse({"erro":"Confira a instalação completa da base 9.0 ou superior."}, status_code=409)
                await run_in_threadpool(patch.conferir, copia)
                atual, nova = "Pelve", "C19"
            else:
                atual, nova = await run_in_threadpool(offline.conferir, copia, programa, Path(pasta) / "extraido")
            digest = soma.hexdigest()
            if await request.is_disconnected():
                return Response(status_code=499)
            if not await run_in_threadpool(offline.confirmar, atual, nova, digest, idioma):
                return {"cancelado": True}
            if await request.is_disconnected():
                return Response(status_code=499)
            if pelve:
                motivo = _impedimento_offline(programa)
                if motivo:
                    return JSONResponse({"erro":motivo}, status_code=409)
                await run_in_threadpool(patch.instalar, copia, programa)
                return {"versao":nova, "modo":"pelve", "sha256":digest}
            entrega = await run_in_threadpool(abrir_setup_offline, programa, pasta, digest)
            if entrega.get("erro"):
                return JSONResponse(entrega, status_code=409)
            pasta = None
            resultado = {"versao": nova, "sha256": digest}
            if entrega.get("modo"):
                resultado["modo"] = entrega["modo"]
            return resultado
        except ClientDisconnect:
            return Response(status_code=499)
        except (ValueError, zipfile.BadZipFile, RuntimeError):
            if pelve:
                return JSONResponse({"erro":"Patch pélvico divergente. Confira os arquivos de origem e a instalação existente."}, status_code=422)
            return JSONResponse({"erro": offline.INVALIDO}, status_code=422)
        except OSError as exc:
            if exc.errno == errno.ENOSPC:
                return JSONResponse({"erro": "Não há espaço livre suficiente para copiar o ZIP local."}, status_code=507)
            return JSONResponse({"erro": M_PASTA}, status_code=500)
        finally:
            if pasta:
                await run_in_threadpool(shutil.rmtree, pasta, True)
            with _TRAVA:
                _CTX.pop("recebendo_setup", None)

    @app.post("/api/atualizar")
    async def _agir(request: Request):
        # GUARDA: so a propria tela dispara a atualizacao; sem Origin igual
        # ao do painel o pedido e recusado, mesmo vindo desta maquina.
        origem = request.headers.get("origin") or u""
        alvo = u"%s://%s" % (request.url.scheme, request.url.netloc)
        if origem != alvo:
            return JSONResponse(status_code=403, content={
                "erro": u"a atualização só se dispara pela tela do programa"})
        try:
            corpo = await request.json()
        except Exception:
            corpo = {}
        corpo = corpo if isinstance(corpo, dict) else {}
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(agir, corpo.get("acao"),
                                       request.url.port)

    return app


MARCA = u"radai-atualizar-js"

CSS = u"""<style id="radai-atualizar-css">
#consultaVersaoOrigens output[data-state="error"],#consultaVersaoErro:not([hidden]),#subAtu[data-state="error"]{color:var(--perigo,#df5358)}
#consultaVersaoOrigens output[data-state="error"]::before{background:currentColor}
.ra-modal .ui-modal-corpo{padding:18px 20px 20px}
.ra-cx{display:flex;flex-direction:column;gap:12px;min-width:0}
.ra-v{display:flex;align-items:center;gap:10px;margin:0;
 font:500 13px/1.2 var(--mono);color:var(--text-muted)}
.ra-v code{padding:3px 8px;border-radius:var(--r-sm);background:var(--panel-2);
 border:1px solid var(--line);color:var(--text);font:inherit}
.ra-v .ra-seta{color:var(--text-dim)}
.ra-v[hidden]{display:none}
.ra-st{margin:0;font:600 15px/1.4 var(--font-display);color:var(--text)}
.ra-st.vivo{background:linear-gradient(90deg,var(--text-muted) 0%,var(--text-muted) 38%,
 var(--text) 50%,var(--text-muted) 62%,var(--text-muted) 100%);background-size:250% 100%;
 -webkit-background-clip:text;background-clip:text;color:transparent;
 animation:raBrilho 2.4s linear infinite}
@keyframes raBrilho{from{background-position:130% 0}to{background-position:-30% 0}}
.ra-barra{position:relative;height:6px;border-radius:var(--r-pill);
 background:var(--panel-2);border:1px solid var(--line);overflow:hidden}
.ra-barra[hidden]{display:none}
.ra-barra i{position:absolute;inset:0 auto 0 0;width:0;border-radius:inherit;
 background:var(--accent);transition:width .3s cubic-bezier(.22,1,.36,1)}
.ra-txt{margin:0;font-size:13.5px;line-height:1.6;color:var(--text-muted);max-width:62ch}
.ra-txt:empty,.ra-det:empty{display:none}
.ra-det{margin:0;padding:8px 10px;border-radius:var(--r-md);background:var(--panel-2);
 border:1px solid var(--line);font:400 11.5px/1.5 var(--mono);color:var(--text-dim);
 overflow-wrap:anywhere}
.ra-bts{display:flex;flex-wrap:wrap;gap:8px;margin-top:6px}
.ra-bts:empty{display:none}
.ra-bts a.ui-bt{text-decoration:none}
@media (prefers-reduced-motion:reduce){
 .ra-st.vivo{animation:none;background:none;color:var(--text)}
 .ra-barra i{transition:none}}
</style>"""

JS = u"""<script id="radai-atualizar-js">
(function(){
 if(window.radaiAtualizarAgora) return;
 var ATIVAS = ['esperando', 'baixando', 'preparando', 'bundle', 'fechando'];
 var MARCA = 'radai_atualizar_pedido';
 var M = null, laco = null, pid0 = null, reabrindo = false, atualizando = false;
 function T(pt){ try{ return window.radaiFrase ? window.radaiFrase(pt) : pt }catch(e){ return pt } }
 function escrever(no, texto){
  if(!no) return;
  if(window.uiTexto) window.uiTexto(no, texto); else no.textContent = texto;
 }
 function pedir(acao){
  return fetch('/api/atualizar', {method:'POST', headers:{'Content-Type':'application/json'},
                                  body: JSON.stringify({acao: acao})})
   .then(function(r){ return r.json() })
   .catch(function(){ return {etapa:'erro', motivo_chave:'O app não respondeu.'} });
 }
 function ler(){
  return fetch('/api/atualizar', {method:'POST', headers:{'Content-Type':'application/json'},
                                  body: JSON.stringify({acao: 'estado'})})
   .then(function(r){ return r.ok ? r.json() : null }).catch(function(){ return null });
 }
 function parar(){ if(laco){ clearTimeout(laco); laco = null } }
 function caixa(){
  if(M && M.veu && M.veu.parentNode) return M;
  var no = document.createElement('div');
  no.className = 'ra-cx';
  no.innerHTML = '<p class="ra-v" hidden><code class="ra-de"></code>'
   + '<span class="ra-seta" aria-hidden="true">&#8594;</span><code class="ra-para"></code></p>'
   + '<p class="ra-st" role="status" aria-live="polite"></p>'
   + '<div class="ra-barra" hidden><i></i></div>'
   + '<p class="ra-txt"></p><p class="ra-det"></p><div class="ra-bts"></div>';
  M = window.uiModal({titulo: T('Atualizar o código e remontar'), no: no, largura: 540,
                      classe: 'ra-modal', aoFechar: function(){ M = null; parar() }});
  return M;
 }
 function q(sel){ return M ? M.corpo.querySelector(sel) : null }
 function botoes(lista){
  var b = q('.ra-bts'); if(!b) return;
  b.innerHTML = '';
  lista.forEach(function(x){
   var e;
   if(x.href){
    e = document.createElement('a'); e.href = x.href; e.target = '_blank'; e.rel = 'noopener';
   } else { e = document.createElement('button'); e.type = 'button' }
   e.className = 'ui-bt' + (x.cls ? ' ' + x.cls : '');
   escrever(e, T(x.rot));
   if(x.fn) e.addEventListener('click', x.fn);
   b.appendChild(e);
  });
  var p = b.querySelector('.pri') || b.querySelector('.ui-bt');
  if(p) p.setAttribute('autofocus', '');
  try{ if(p) p.focus() }catch(e){}
 }
 function fechar(){ if(M) M.fechar() }
 function versoes(d){
  var v = q('.ra-v'); if(!v) return;
  if(d && d.aqui && (d.publicada || d.versao_nova)){
   escrever(q('.ra-de'), String(d.aqui));
   escrever(q('.ra-para'), String(d.publicada || d.versao_nova));
   v.hidden = false;
  }
 }
 function quadro(st, txt, det, vivo){
  var s = q('.ra-st');
  escrever(s, st || '');
  if(s) s.className = 'ra-st' + (vivo ? ' vivo' : '');
  escrever(q('.ra-txt'), txt || '');
  escrever(q('.ra-det'), det || '');
 }
 function barra(pct){
  var b = q('.ra-barra'); if(!b) return;
  if(pct === null || pct === undefined){ b.hidden = true; return }
  b.hidden = false;
  b.querySelector('i').style.width = Math.max(0, Math.min(100, pct)) + '%';
 }
 function tempo(min){
  if(!min) return T('O tempo depende da rede.');
  if(min < 90) return T('Tempo estimado nesta rede: cerca de %s minutos.').replace('%s', String(min));
  return T('Tempo estimado nesta rede: cerca de %s horas.').replace('%s', String(Math.round(min / 60)));
 }
 function seguir(){ parar(); laco = setTimeout(function(){ ler().then(function(d){
   if(!d && atualizando){ esperarOMotorNovo(); return }
   pintar(d);
  }) }, 600) }
 function confirmarInterromper(d){
  quadro(T(d.motivo_chave || ''), T('A série em curso para e volta para a fila, sem contar como falha; a Ronda Automática, se estiver aberta, é encerrada.'), '', false);
  barra(null);
  botoes([{rot:'Interromper e atualizar', cls:'perigo', fn:function(){ pedir('interromper').then(pintar) }},
          {rot:'Voltar', fn:function(){ pintar(d) }}]);
 }
 function esperarOMotorNovo(){
  if(reabrindo) return;
  reabrindo = true;
  var fim = new Date().getTime() + @TETO_REABERTURA@;
  function sondar(){
   fetch('/api/janela/estado', {method:'POST', headers:{'Content-Type':'application/json'}, body:'{}'})
    .then(function(r){ return r.ok ? r.json() : null })
    .then(function(d){
     if(d && d.pid && pid0 && d.pid !== pid0){
      var ir = function(){ location.replace('/') };
      if(window.radaiJanelaRestaurar) window.radaiJanelaRestaurar().then(ir, ir); else ir();
      return;
     }
     depois();
    }, depois);
  }
  function depois(){
   if(new Date().getTime() > fim){
    if(!M) caixa();
    quadro(T('O app não reabriu em 10 minutos. Abra pelo atalho da área de trabalho.'), T('A janela de atualização mostra o resultado e permite tentar novamente.'), '', false);
    botoes([{rot:'Fechar', fn:fechar}]);
    return;
   }
   setTimeout(sondar, 1000);
  }
  setTimeout(sondar, 1500);
 }
 function pintar(d){
  if((!d || (d.etapa === 'erro' && !d.pid)) && atualizando){ esperarOMotorNovo(); return }
  if(d && pid0 && d.pid && d.pid !== pid0 && atualizando){ location.replace('/'); return }
  d = d || {etapa:'erro', motivo_chave:'O app não respondeu.'};
  if(d.pid && !pid0) pid0 = d.pid;
  if(!M) caixa();
  versoes(d);
  var e = d.etapa;
  if(e === 'ocupado'){
   quadro(T(d.motivo_chave || ''), T('Atualizar agora interromperia isso. A atualização pode esperar terminar, ou interromper agora.'), '', false);
   barra(null);
   botoes([{rot:'Atualizar quando terminar', cls:'pri', fn:function(){ pedir('esperar').then(pintar) }},
           {rot:'Interromper e atualizar agora', cls:'perigo', fn:function(){ confirmarInterromper(d) }},
           {rot:'Cancelar', fn:function(){ pedir('cancelar'); fechar() }}]);
  } else if(e === 'esperando'){
   quadro(T('Esperando terminar para atualizar…'), T('A atualização começa sozinha quando terminar. O Vigia e o lote não começam série nova até lá.'), '', true);
   barra(null);
   botoes([{rot:'Cancelar a espera', fn:function(){ pedir('cancelar'); fechar() }},
           {rot:'Fechar', fn:fechar}]);
   seguir();
  } else if(e === 'baixando'){
   quadro(T('Baixando o código…'), T('O código da versão nova é conferido pela soma SHA-256 que a release publica antes de qualquer coisa rodar.'), '', true);
   barra(d.progresso || 0);
   botoes([{rot:'Cancelar', fn:function(){ pedir('cancelar'); fechar() }}]);
   seguir();
  } else if(e === 'preparando'){
   quadro(T('Preparando a remontagem…'), '', '', true);
   barra(100);
   botoes([]);
   seguir();
  } else if(e === 'bundle'){
   var txt = (d.tamanho_gib ? T('Cerca de %s GB de download.').replace('%s', String(Math.round(d.tamanho_gib))) + ' ' : '')
    + tempo(d.tempo_min) + ' '
    + T('O instalador abre na tela de licenças: aceite as licenças e clique em Atualizar tudo. O app continua funcionando até lá.');
   if(d.patch_bytes){
    var mb=(d.patch_bytes/1000000).toLocaleString(undefined,{maximumFractionDigits:2});
    quadro('Local Suite · PATCH · '+mb+' MB', T('O instalador confere a base e baixa apenas os adicionais que faltam. Revise os termos para continuar.'), '', false);
   }else{
    quadro(T('Esta versão precisa de um pacote novo de modelos e bibliotecas.'), txt, '', false);
   }
   barra(null);
   botoes([{rot:'Abrir o instalador', cls:'pri', fn:function(){ pedir('bundle').then(pintar) }},
           {rot:'Agora não', fn:function(){ pedir('cancelar'); fechar() }}]);
  } else if(e === 'preparador'){
   quadro(T('O instalador abriu.'), T('Aceite as licenças e clique em Atualizar tudo; o app fecha quando o instalador pedir.'), '', false);
   barra(null);
   botoes([{rot:'Fechar', fn:fechar}]);
  } else if(e === 'fechando'){
   atualizando = true;
   parar();
   quadro(T('Remontando o código… o app reabre sozinho.'), T('O app fecha, o código é remontado nesta estação, numa janela do Windows, e o app reabre sozinho, com a sua configuração.'), '', true);
   barra(null);
   botoes([]);
   esperarOMotorNovo();
  } else if(e === 'erro'){
   parar();
   quadro(T('A atualização não aconteceu.'), T(d.motivo_chave || ''), d.detalhe || '', false);
   barra(null);
   var bs = [];
   if(d.pode_abrir_instalador) bs.push({rot:'Abrir o instalador', cls:'pri', fn:function(){ pedir('instalador').then(pintar) }});
   if(d.link) bs.push({rot:d.alterada?'Ver no GitHub':'Baixar o instalador mais recente', href:d.link});
   bs.push({rot:'Fechar', fn:function(){ pedir('cancelar'); fechar() }});
   botoes(bs);
  } else {
   fechar();
  }
 }
 let setupUpload=null;
 function enviarSetupLocal(files,soPelve=false){
  const bt=document.getElementById(soPelve?'btPelveOffline':'btSetupOffline');
  const msg=document.getElementById(soPelve?'pelveOfflineStatus':'setupOfflineStatus');
  if(!bt || !msg || setupUpload || !files.length)return;
  function mostrar(frase,estado,sufixo){
   msg.dataset.state=estado||'';
   msg.textContent=T(frase)+(sufixo?' · '+sufixo:'');
  }
  const arquivo=files[0];
  const pelve=arquivo && (soPelve ? arquivo.name.toLowerCase().endsWith('.zip') : arquivo.name.toUpperCase()==='LOCAL_SUITE_PELVE_C19.ZIP');
  if(soPelve && (!pelve || files.length!==1 || !arquivo.size || arquivo.size>1350*1024*1024)){
   mostrar('Escolha o patch das drenagens pélvicas.','error','.zip');return;
  }
  if(files.length!==1 || !arquivo.name.toLowerCase().endsWith('.zip') || !arquivo.size || (pelve?arquivo.size>1350*1024*1024:arquivo.size>256*1024*1024)){
   mostrar('Escolha um SETUP mais recente da Local Suite.','error');return;
  }
  const xhr=new XMLHttpRequest();
  setupUpload=xhr;
  bt.disabled=true;
  mostrar('Enviando ZIP local…');
  xhr.open('POST','/api/setup-offline/pacote');
  xhr.responseType='json';
  xhr.setRequestHeader('Content-Type','application/zip');
  xhr.setRequestHeader('X-RadAI-Setup','local-zip');
  if(pelve)xhr.setRequestHeader('X-RadAI-Patch','pelve-c19');
  xhr.setRequestHeader('X-RadAI-Idioma',document.documentElement.lang||'pt-BR');
  xhr.upload.onprogress=e=>{
   if(e.lengthComputable && e.loaded<e.total)mostrar('Enviando ZIP local…','',Math.round(100*e.loaded/e.total)+'%');
  };
  xhr.upload.onload=()=>mostrar(pelve?'Verificando os pesos da pelve…':'Confirme a origem do instalador antes de atualizar.');
  xhr.onload=()=>{
   const d=xhr.response||{};
   if(xhr.status!==200 || d.erro)mostrar(d.erro||'O app não respondeu.','error');
   else if(d.cancelado)mostrar('Atualização cancelada.');
   else if(d.modo==='codigo')mostrar('Atualizando o código…','ok',d.versao);
   else if(d.modo==='pacote')mostrar('Instalador aberto','ok',d.versao);
   else if(d.modo==='pelve'){conferirPelve();mostrar('Pesos da pelve conferidos e salvos. Reabra Rodar Agora para conferir as tarefas disponíveis.','ok',d.versao);}
   else mostrar('Pacote conferido','ok',d.versao);
  };
  xhr.onerror=()=>mostrar('O app não respondeu.','error');
  xhr.onloadend=()=>{setupUpload=null;bt.disabled=false;};
  xhr.send(arquivo);
 }
 async function conferirPelve(){
  const bt=document.getElementById('btPelveConferir'), out=document.getElementById('pelvePesos');
  if(!bt || bt.disabled)return;
  bt.disabled=true;out.textContent=T('Conferindo os pesos…');
  try{
   const r=await fetch('/api/setup-offline/pelve/estado',{cache:'no-store'});
   if(!r.ok)throw Error();
   const d=await r.json();
   out.dataset.state=d.estado;
   out.textContent=T(({ready:'Pesos prontos',missing:'Pesos não instalados',partial:'Pesos incompletos'})[d.estado]);
   document.getElementById('pelveCodigo').textContent=d.codigo;
  }catch{out.textContent=T('O app não respondeu.');}
  finally{bt.disabled=false;}
 }
 function observarPelve(){
  const item=document.getElementById('ps_pelve');
  if(!item)return;
  const check=()=>{if(!item.hidden)conferirPelve();};
  new MutationObserver(check).observe(item,{attributes:true,attributeFilter:['hidden']});check();
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',observarPelve,{once:true});else observarPelve();
 async function baixarPelve(bt){
  const msg=document.getElementById('pelveOfflineStatus'), local=document.getElementById('btPelveOffline');
  if(bt.disabled || setupUpload)return;
  bt.disabled=local.disabled=true;
  msg.dataset.state='';
  msg.textContent=T('Preparando o patch da pelve…');
  let ativo=true, timer;
  async function progresso(){
   try{
    const d=await (await fetch('/api/setup-offline/pelve/progresso',{cache:'no-store'})).json();
    if(ativo && d.progresso)msg.textContent=T(d.progresso);
   }catch(_){}
   if(ativo)timer=setTimeout(progresso,1200);
  }
  timer=setTimeout(progresso,800);
  try{
   const r=await fetch('/api/setup-offline/pelve/baixar',{method:'POST',headers:{
    'Content-Type':'application/zip','X-RadAI-Setup':'local-zip','X-RadAI-Patch':'pelve-c19'}});
   const d=await r.json();
   if(!r.ok || d.modo!=='pelve'){
    msg.dataset.state='error';msg.textContent=T(d.erro||'O app não respondeu.');
   }else{
    conferirPelve();msg.dataset.state='ok';msg.textContent=T('Pesos da pelve conferidos e salvos. Reabra Rodar Agora para conferir as tarefas disponíveis.');
   }
  }catch(_){msg.dataset.state='error';msg.textContent=T('O app não respondeu.');}
  finally{ativo=false;clearTimeout(timer);bt.disabled=local.disabled=false;}
 }
 document.addEventListener('click',e=>{
  if(!e.target.closest)return;
  if(e.target.closest('#btPelveConferir'))conferirPelve();
  const auto=e.target.closest('#btPelveAuto');
  if(auto){
   const rede=document.getElementById('pelveRede');
   rede.hidden=!rede.hidden;auto.setAttribute('aria-expanded',String(!rede.hidden));
  }
  const baixar=e.target.closest('#btPelveConfirmar');
  if(baixar)baixarPelve(baixar);
  if(e.target.closest('#btPelveOffline'))document.getElementById('pelveOfflineFile').click();
  if(e.target.closest('#btSetupOffline'))document.getElementById('setupOfflineFile').click();
 });
 document.addEventListener('change',e=>{
  if(e.target.id==='setupOfflineFile'){enviarSetupLocal(e.target.files);e.target.value='';}
  if(e.target.id==='pelveOfflineFile'){enviarSetupLocal(e.target.files,true);e.target.value='';}
 });
 ['dragover','dragleave','drop'].forEach(tipo=>document.addEventListener(tipo,e=>{
  const bt=e.target.closest && e.target.closest('#btSetupOffline,#btPelveOffline');
  if(!bt)return;
  e.preventDefault();
  bt.classList.toggle('sobre',tipo==='dragover' && !bt.disabled);
  if(tipo==='drop' && !bt.disabled)enviarSetupLocal(e.dataTransfer.files,bt.id==='btPelveOffline');
 }));
 window.addEventListener('pagehide',()=>{if(setupUpload)setupUpload.abort();});
 window.radaiConsultarVersao = function(){
  var bt=document.getElementById('btConsultarVersao');
  var msg=document.getElementById('subAtu');
  function mostrar(d){
   if(!d){ if(bt) bt.disabled=false; if(msg) msg.textContent=T('Não foi possível verificar atualizações.'); return }
   if(bt) bt.disabled=!!d.consultando;
   if(msg)msg.dataset.state=!d.consultando && d.consulta_estado==='erro'?'error':'';
   if(msg) msg.textContent=T(d.consultando ? 'Verificando atualizações…' :
     (d.nova ? 'Versão nova disponível' : (d.consulta_estado==='atual' ? 'O programa está atualizado.' : 'Não foi possível verificar atualizações.')))
     +(!d.consultando && d.publicada ? ' ('+d.publicada+')' : '');
   var fontes=document.getElementById('consultaVersaoOrigens');
   var erro=document.getElementById('consultaVersaoErro');
   var origens=d.consulta_origens||{};
   if(fontes) ['github','espelho'].forEach(function(nome){
    var campo=fontes.querySelector('[data-versao-origem="'+nome+'"]');
    if(!campo) return;
    var origem=origens[nome];
    var ok=origem && (origem.estado==='nova'||origem.estado==='atual');
    campo.dataset.state=d.consultando?'checking':(origem?(ok?'ok':'error'):'');
    campo.textContent=T(d.consultando?'Consultando…':(origem?(ok?'Disponível':'Indisponível'):'Ainda não consultado'))
      +(ok&&origem.versao?' · '+origem.versao:'');
    campo.title=origem&&origem.erro?String(origem.erro):'';
   });
   if(erro){erro.textContent=!d.consultando&&d.consulta_erro?String(d.consulta_erro):'';
    erro.hidden=!erro.textContent;}
   var agora=document.getElementById('btAtuAgora');
   if(agora){ var pode=d.nova&&!d.alterada; agora.hidden=!pode; agora.style.display=pode?'':'none' }
   if(d.consultando){ setTimeout(function(){ pedir('estado').then(mostrar) },600); return }
   document.dispatchEvent(new Event('radai-versao-consultada'));
   try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){}
  }
  if(bt) bt.disabled=true;
  return pedir('consultar').then(mostrar);
 };
 window.radaiAtualizarAgora = function(){
  reabrindo = false; atualizando = true;
  try{ sessionStorage.setItem(MARCA, '1') }catch(e){}
  caixa();
  quadro(T('Preparando a remontagem…'), '', '', true);
  botoes([]);
  return pedir('comecar').then(pintar);
 };
 // GUARDA: so a aba que pediu a atualizacao pergunta o estado dela ao abrir
 // cada tela; as outras telas nao falam com a rota.
 function retomar(){
  var pediu = '';
  try{ pediu = sessionStorage.getItem(MARCA) || '' }catch(e){}
  if(!pediu) return;
  ler().then(function(d){
   if(d && ATIVAS.indexOf(d.etapa) >= 0) pintar(d);
   else{ try{ sessionStorage.removeItem(MARCA) }catch(e){} }
  });
 }
 if(document.readyState === 'complete') setTimeout(retomar, 400);
 else window.addEventListener('load', function(){ setTimeout(retomar, 400) });
})();
</script>"""

PARA_A_CASCA = CSS + JS.replace(u"@TETO_REABERTURA@", str(TETO_DA_REABERTURA_MS))
