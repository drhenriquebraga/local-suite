# -*- coding: utf-8 -*-
import argparse
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

RAIZ = Path(__file__).resolve().parent.parent

RAIZES_DE_ENTREGA = ("deploy",)


def raiz_de_entrega():
    try:
        import destino_de_entrega
    except ImportError:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import destino_de_entrega
    try:
        projeto = ler_entrega(RAIZ)[0]
    except SystemExit:
        projeto = None
    return destino_de_entrega.raiz_de_entrega(projeto, de=RAIZ)[0]


def ler_entrega(raiz_projeto):
    arq = raiz_projeto / "entrega.txt"
    if not arq.exists():
        raise SystemExit(
            "ERROR: %s was not found.\n"
            "      It declares PROJETO and VERSAO." % arq)
    campos = {}
    with open(str(arq), "r", encoding="utf-8-sig", errors="replace") as f:
        for linha in f:
            linha = linha.strip()
            if not linha or linha.startswith("#") or "=" not in linha:
                continue
            chave, _, valor = linha.partition("=")
            campos[chave.strip().upper()] = valor.strip()
    for obrigatorio in ("PROJETO", "VERSAO"):
        if not campos.get(obrigatorio):
            raise SystemExit(
                "ERROR: %s has no %s= line." % (arq, obrigatorio))
    return (campos["PROJETO"], campos["VERSAO"],
            campos.get("PRODUTO") or campos["PROJETO"])


def pasta_de_entrega(destino, projeto, versao):
    if str(destino).strip().lower() == "pendrive":
        raise SystemExit(
            "ERROR: `--destino pendrive` no longer exists.\n"
            "      The delivery root "
            "(destino_de_entrega.raiz_de_entrega) is the\n"
            "      only one. The bundle is built in _montagem here, or "
            "in the\n"
            "      working folder of the installer on the target "
            "computer.")
    if str(destino).strip().lower() not in RAIZES_DE_ENTREGA:
        raise SystemExit(
            "ERROR: destination %r does not exist. Use 'deploy'." % destino)
    return raiz_de_entrega() / projeto / ("v" + versao)


PY_VERSAO = "3.10.11"
URL_EMBED = "https://www.python.org/ftp/python/%s/python-%s-embed-amd64.zip" % (PY_VERSAO, PY_VERSAO)
PIP_RODA = "pip-26.2.1-py3-none-any.whl"
URL_PIP = ("https://files.pythonhosted.org/packages/f3/6e/"
           "1736e5b4ae2b778ef2f81c47d797de9f891d4d8acb047a24ca37a60294dd/"
           + PIP_RODA)
def _pastas_do_app():
    sys.path.insert(0, str(RAIZ / "tools"))
    import _componentes
    return [RAIZ / "app", RAIZ] + [Path(p) for p in _componentes.pastas_base("app", str(RAIZ))[1:]]


def _ligar_caminho():
    sys.path.insert(0, str(RAIZ / "tools"))
    import _componentes
    _componentes.ligar_caminho(str(RAIZ))


def _tasks_do_catalogo():
    for cand in _pastas_do_app():
        if (cand / "radai_tasks.py").is_file():
            if str(cand) not in sys.path:
                sys.path.insert(0, str(cand))
            break
    import radai_tasks
    res = getattr(radai_tasks, "RESERVAS", frozenset())
    return tuple(d["task"] for d in radai_tasks.CATALOGO
                 if d["datasets"] and d["task"] not in res)


def _nucleo_do_catalogo():
    todas = _tasks_do_catalogo()
    import radai_tasks
    try:
        for cand in _pastas_do_app():
            if (cand / "engine.py").is_file():
                if str(cand) not in sys.path:
                    sys.path.insert(0, str(cand))
                break
        import engine
        nuc = tuple(t for t in todas if engine.alimenta_o_entregue(t))
        return nuc or todas
    except Exception:
        return todas


def tasks_levadas(bundle):
    import radai_tasks
    pesos_dir = Path(str(bundle)) / "ts_weights"
    no_disco = set()
    if pesos_dir.is_dir():
        for d in os.listdir(str(pesos_dir)):
            m = re.match(r"Dataset(\d+)_", d)
            if m:
                no_disco.add(int(m.group(1)))
    return [t for t in _tasks_do_catalogo()
            if set(radai_tasks.datasets_necessarios(t)) <= no_disco]


def modelos_levados(bundle):
    mdir = Path(str(bundle)) / "modelos"
    if not mdir.is_dir():
        return []
    try:
        import radai_models
        conhecidos = {m.get("pasta", ident): ident for ident, m in radai_models.MODELOS.items()}
    except Exception:
        conhecidos = None
    saida = []
    for d in sorted(os.listdir(str(mdir))):
        p = mdir / d
        if not p.is_dir() or not os.listdir(str(p)):
            continue
        saida.append(d if conhecidos is None else conhecidos.get(d, d + "(?)"))
    return saida


def escrever_recibo_medido(bundle, omitidos=(), destino_recibo=None):
    levadas = tasks_levadas(bundle)
    achados = [m for m in modelos_levados(bundle) if m not in omitidos]
    sel = Path(str(destino_recibo or bundle)) / "plugins.txt"
    if not sel.is_file():
        return levadas, achados

    atual = sel.read_text(encoding="utf-8")
    if "LEVADO=" not in atual:
        atual = (atual.rstrip("\n")
                 + "\n\n# MEDIDO no `ts_weights` do pacote, no momento de\n"
                   "# empacotar -- e nao a lista do que foi PEDIDO acima.\n"
                   "# A pasta acumula entre preparos, entao as duas podem\n"
                   "# diferir, e a diferenca e o que o suporte precisa.\n"
                 + "LEVADO=%s\n" % ",".join(levadas))
    if "MODELOS_LEVADOS=" in atual:
        atual = re.sub(r"(?m)^MODELOS_LEVADOS=[^\r\n]*", "MODELOS_LEVADOS=" + ",".join(achados), atual)
    else:
        atual = (atual.rstrip("\n")
                 + "\n\n# MEDIDO em `modelos\\`, pelo mesmo motivo do\n"
                   "# `LEVADO` acima: a pasta acumula, e `MODELOS=` so\n"
                   "# pode dizer o que foi PEDIDO. `(?)` marca pasta que\n"
                   "# o registro de `radai_models` nao conhece -- ela\n"
                   "# esta no pacote mesmo assim.\n"
                 + "MODELOS_LEVADOS=%s\n" % ",".join(achados))
    sel.write_text(atual, encoding="utf-8")
    return levadas, achados


NUCLEO = _nucleo_do_catalogo()
TASKS = _tasks_do_catalogo()
TASKS_LUNG = ('total_v3', 'trunk_cavities', 'breasts', 'pleural_pericard_effusion',
              'lung_vessels', 'abdominal_muscles', 'vertebrae_body', 'lung_nodules',
              'liver_segments')


def tasks_do_perfil(ctx):
    return TASKS_LUNG if ctx.get('profile') == 'lung-rt' else TASKS


def modelos_do_perfil(ctx):
    return ('moose_ribs',) if ctx.get('profile') == 'lung-rt' else modelos_exigidos()


def perfil_do_destino(requested, destination):
    if requested is not None:
        return requested
    try:
        stamp = Path(destination) / 'suite-profile.json'
        data = json.loads(stamp.read_text(encoding='utf-8-sig'))
        if data.get('schema') != 'local-suite/profile/1' or data.get('profile') not in ('full','lung-rt'):
            raise ValueError("Invalid profile file. Repair the installation.")
        return data['profile']
    except FileNotFoundError:
        return 'full'


def gravar_perfil(ctx):
    path = ctx['bundle'] / 'suite-profile.json'
    value = {'schema':'local-suite/profile/1','profile':ctx.get('profile','full'),
             'enabled_modules':['lung'] if ctx.get('profile') == 'lung-rt' else ['all']}
    path.write_text(json.dumps(value, ensure_ascii=True, indent=2)+'\n',encoding='utf8')

IMPORTS_OBRIGATORIOS = ["torch", "pkg_resources", "totalsegmentator.config", "pydicom",
                        "fastapi", "uvicorn", "rt_utils", "SimpleITK", "nibabel",
                        "scipy", "numpy", "nnunetv2", "monai",
                        "openjpeg"]

LOG = None


def log(msg=""):
    linha = "%s %s" % (datetime.now().strftime("%H:%M:%S"), msg) if msg else ""
    print(linha, flush=True)
    if LOG:
        try:
            LOG.write(linha + "\n")
            LOG.flush()
        except Exception:
            pass


def para_o_log(caminho, ctx):
    base = (ctx or {}).get("preparo")
    if not base:
        return str(caminho)
    try:
        rel = Path(str(caminho)).resolve().relative_to(Path(str(base)).resolve())
        return u"<pasta de trabalho>%s%s" % (os.sep, rel)
    except Exception:
        return Path(str(caminho)).name


def titulo(t):
    log()
    log("=" * 70)
    log(" " + t)
    log("=" * 70)


def mb(n):
    return "%.1f MB" % (n / 1048576.0)


def gb(n):
    return "%.2f GB" % (n / 1073741824.0)



SINAIS_DE_REDE = (
    "unexpected_eof_while_reading",
    "getaddrinfo failed",
    "name or service not known",
    "temporary failure in name resolution",
    "network is unreachable",
    "no route to host",
    "connection reset",
    "connection refused",
    "connection aborted",
    "forcibly closed",
    "timed out",
    "timeout",
    "ssleoferror",
    "winerror 10054",
    "winerror 10060",
    "winerror 10061",
    "winerror 11001",
    "winerror 10051",
    "contenttooshorterror",
    "retrieval incomplete",
)


class SemRede(RuntimeError):
    cabecalho = "NO CONNECTION in this step"
    codigo = 2


def falha_de_rede(exc):
    vistos = 0
    while exc is not None and vistos < 6:
        t = ("%s %s" % (type(exc).__name__, exc)).lower()
        if any(s in t for s in SINAIS_DE_REDE):
            return True
        exc = getattr(exc, "__cause__", None) or getattr(exc, "__context__", None)
        vistos += 1
    return False


SINAIS_DE_CERTIFICADO = (
    "certificate_verify_failed",
    "certificate verify failed",
    "unable to get local issuer certificate",
    "unable to get issuer certificate",
    "self signed certificate in certificate chain",
    "self-signed certificate in certificate chain",
)
SINAIS_DE_RELOGIO = (
    "certificate has expired",
    "certificate is not yet valid",
)
SINAIS_DE_CORTE_TLS = (
    "unexpected_eof_while_reading",
    "eof occurred in violation of protocol",
    "ssleoferror",
)


def _texto_da_cadeia(exc):
    partes, vistos = [], 0
    while exc is not None and vistos < 6:
        partes.append(("%s %s" % (type(exc).__name__, exc)).lower())
        exc = getattr(exc, "__cause__", None) or getattr(exc, "__context__", None)
        vistos += 1
    return u" | ".join(partes)


def falha_de_certificado(exc):
    t = exc.lower() if isinstance(exc, str) else _texto_da_cadeia(exc)
    if any(s in t for s in SINAIS_DE_RELOGIO):
        return "relogio"
    if any(s in t for s in SINAIS_DE_CERTIFICADO):
        return "inspecao"
    return None


def corte_no_aperto_de_mao(exc):
    t = exc.lower() if isinstance(exc, str) else _texto_da_cadeia(exc)
    return any(s in t for s in SINAIS_DE_CORTE_TLS)


class InspecaoHTTPS(SemRede):
    cabecalho = "THIS NETWORK INSPECTS HTTPS TRAFFIC"
    codigo = 3


class RelogioErrado(SemRede):
    cabecalho = "CERTIFICATE OUT OF DATE: CHECK THE DATE AND TIME OF THIS COMPUTER"
    codigo = 4


CODIGOS_DO_SERVIDOR_FORA = (408, 429)


def erro_do_servidor(exc):
    import urllib.error as _ue
    vistos = 0
    while exc is not None and vistos < 6:
        if isinstance(exc, _ue.HTTPError):
            cod = getattr(exc, "code", None)
            if isinstance(cod, int) and (500 <= cod < 600
                                         or cod in CODIGOS_DO_SERVIDOR_FORA):
                return cod
        exc = getattr(exc, "__cause__", None) or getattr(exc, "__context__", None)
        vistos += 1
    return None


class ServidorFora(SemRede):
    cabecalho = "THE SOURCE SERVER ANSWERED WITH AN ERROR"
    codigo = 5


class OrigemBloqueada(SemRede):
    cabecalho = "THIS NETWORK BLOCKED THE SOURCE SERVER"
    codigo = 6


CODIGOS_DE_BLOQUEIO = (403, 407, 451)


def codigo_de_bloqueio(exc):
    import urllib.error as _ue
    vistos = 0
    while exc is not None and vistos < 6:
        if isinstance(exc, _ue.HTTPError) and getattr(exc, "code", None) in CODIGOS_DE_BLOQUEIO:
            return exc.code
        exc = getattr(exc, "__cause__", None) or getattr(exc, "__context__", None)
        vistos += 1
    return None


class DivergeDaOrigem(RuntimeError):
    pass


def _host(url):
    try:
        from urllib.parse import urlparse
        return urlparse(str(url)).hostname or str(url)
    except Exception:
        return str(url)


_O_QUE_FAZER_REDE = (
    "     What to do:\n"
    "       1. check whether the browser on THIS computer opens "
    "https://github.com;\n"
    "       2. if it does, ask your IT team to install the root "
    "certificate of the\n"
    "          proxy in Windows (Trusted Root Certification "
    "Authorities), or to\n"
    "          allow github.com and "
    "release-assets.githubusercontent.com without\n"
    "          inspection for programs;\n"
    "       3. or build the package on another network (at home, "
    "for example) and\n"
    "          bring it on a USB drive to install from it.\n"
    "     This is NOT a problem with the package or the file. "
    "Finished downloads\n"
    "     are kept and will not be repeated.")


def texto_da_inspecao(url, tipo, detalhe, recuo=u""):
    host = _host(url)
    if tipo == "relogio":
        cabeca = ("the certificate of %s seems EXPIRED or NOT VALID YET.\n"
                  "     First, check the DATE and TIME of Windows on this "
                  "computer:\n"
                  "     with the wrong clock, every certificate is refused. If "
                  "the\n"
                  "     clock is right, this network inspects HTTPS with an "
                  "expired\n"
                  "     certificate.\n"
                  % host)
    else:
        cabeca = ("this network inspects HTTPS: when opening %s, the\n"
                  "     certificate was not recognized by this program\n"
                  "     (CERTIFICATE_VERIFY_FAILED). This happens when a proxy "
                  "or\n"
                  "     firewall opens the connection and signs it with its "
                  "own\n"
                  "     certificate. The browser trusts it, and this program "
                  "does not.\n" % host)
    return (cabeca + ("     %s\n" % recuo if recuo else "") + _O_QUE_FAZER_REDE
            + "\n"
              "     (technical detail: %s)" % str(detalhe)[:200])


def texto_do_servidor(url, tentativas, codigo, detalhe):
    return ("the server %s answered HTTP %d, %d times, with pauses. The\n"
            "     source server is down or overloaded. The network of "
            "this computer\n"
            "     works, and there is nothing wrong with the package or "
            "the file.\n"
            "     What to do: wait a few minutes and start again.\n"
            "     Finished downloads are kept and will not be repeated. "
            "If it\n"
            "     continues for hours, the problem is still on the "
            "server, not on\n"
            "     this computer.\n"
            "     (technical detail: %s)"
            % (_host(url), codigo, tentativas, str(detalhe)[:160]))


def texto_do_corte(url, tentativas, detalhe):
    return ("could not reach %s: the secure connection was cut while it\n"
            "     was being opened (UNEXPECTED_EOF), %d times, with "
            "pauses. There are\n"
            "     two usual causes: NO INTERNET, or a network that "
            "inspects HTTPS and\n"
            "     drops the connections of programs (the browser works "
            "and the\n"
            "     program does not).\n"
            % (_host(url), tentativas)
            + _O_QUE_FAZER_REDE
            + "\n"
              "     (technical detail: %s)" % str(detalhe)[:160])


PRAZO_SEM_DADO_S = 120

_SCRIPT_TRUSTSTORE = (
    "import sys, time, socket, urllib.request\n"
    "socket.setdefaulttimeout(" + str(PRAZO_SEM_DADO_S) + ")\n"
    "try:\n"
    "    from pip._vendor import truststore\n"
    "except Exception as e:\n"
    "    print('SEM_TRUSTSTORE %s: %s' % (type(e).__name__, e), flush=True)\n"
    "    sys.exit(3)\n"
    "truststore.inject_into_ssl()\n"
    "u = [0.0]\n"
    "def p(b, t, total):\n"
    "    if total > 0 and time.time() - u[0] > 5:\n"
    "        u[0] = time.time()\n"
    "        print('    %5.1f%%' % min(100.0, 100.0 * b * t / total), flush=True)\n"
    "urllib.request.urlretrieve(sys.argv[1], sys.argv[2], reporthook=p)\n"
    "print('TRUSTSTORE_OK', flush=True)\n"
)


def baixar_pelo_truststore(py, url, destino, timeout=7200):
    if not py or not os.path.isfile(str(py)):
        return False, ("the second download method (truststore) needs the Python of "
                       "the package, which does not exist yet in this step")
    try:
        proc = subprocess.Popen(
            [str(py), "-c", _SCRIPT_TRUSTSTORE, str(url), str(destino)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", bufsize=1,
            env=dict(os.environ, PYTHONIOENCODING="utf-8:replace",
                     PYTHONUNBUFFERED="1"))
    except Exception as e:
        return False, "could not start the second download method (%s: %s)" % (
            type(e).__name__, e)
    ultimas = []

    def _ler():
        try:
            for linha in proc.stdout:
                linha = linha.rstrip()
                if not linha:
                    continue
                ultimas.append(linha)
                del ultimas[:-12]
                if linha.lstrip().endswith("%"):
                    log("  (truststore) " + linha.strip())
        except Exception:
            pass
    import threading
    leitor = threading.Thread(target=_ler, daemon=True)
    leitor.start()
    try:
        proc.wait(timeout=timeout)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        leitor.join(5)
        try:
            os.remove(str(destino))
        except OSError:
            pass
        _progresso = [l.strip() for l in list(ultimas)
                      if l.strip().endswith("%")]
        if _progresso:
            return False, ("the second download method got only %s and passed the time "
                           "limit (%d s). The network is too slow for this file"
                           % (_progresso[-1], int(timeout)))
        return False, ("the second download method passed the time limit (%d s). "
                       "The connection stayed open without sending anything"
                       % int(timeout))
    leitor.join(10)
    texto = u" | ".join(ultimas)
    if proc.returncode == 0 and "TRUSTSTORE_OK" in texto:
        return True, texto
    try:
        os.remove(str(destino))
    except OSError:
        pass
    return False, texto


def baixar(url, destino, minimo_bytes=0, chave=None, py_recuo=None):
    destino = Path(destino)

    def _conferir(rotulo):
        if not chave:
            return
        try:
            import artefatos
        except ImportError:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import artefatos
        ok, msg = artefatos.conferir(str(destino), chave)
        if not ok:
            try:
                destino.unlink()
            except OSError:
                pass
            raise RuntimeError("CHECK FAILED (%s)\n"
                               "     %s"
                               % (rotulo, msg))
        log("  Verified: SHA-256 matches")

    if destino.exists() and destino.stat().st_size > minimo_bytes:
        log("  Already downloaded: %s (%s)" % (destino.name, mb(destino.stat().st_size)))
        _conferir("cache")
        return destino
    log("  Downloading %s" % url)
    parcial = destino.with_suffix(destino.suffix + ".parcial")
    t0 = time.time()
    _transferir(url, parcial, _relogio_de_progresso(), py_recuo)
    os.replace(str(parcial), str(destino))
    tam = destino.stat().st_size
    log("  Done: %s in %ds" % (mb(tam), int(time.time() - t0)))
    if tam < minimo_bytes:
        raise RuntimeError("incomplete download: %s has %s, expected > %s"
                           % (destino.name, mb(tam), mb(minimo_bytes)))
    _conferir("download")
    return destino


def _relogio_de_progresso():
    ultimo = [0]

    def progresso(blocos, tam_bloco, total):
        baixado = blocos * tam_bloco
        if total > 0 and time.time() - ultimo[0] > 3:
            ultimo[0] = time.time()
            log("    %5.1f%%  %s of %s" % (100.0 * min(baixado, total) / total,
                                        mb(min(baixado, total)), mb(total)))
    return progresso


def _transferir(url, parcial, progresso, py_recuo=None):
    parcial = Path(str(parcial))
    _ESPERAS = (2, 6)
    _ultimo = None
    for _tent in range(len(_ESPERAS) + 1):
        try:
            urllib.request.urlretrieve(url, str(parcial),
                                       reporthook=progresso)
            _ultimo = None
            break
        except Exception as e:
            _ultimo = e
            try:
                parcial.unlink()
            except OSError:
                pass
            if falha_de_certificado(e):
                break
            _cod = erro_do_servidor(e)
            if not (falha_de_rede(e) or _cod) or _tent >= len(_ESPERAS):
                break
            if _cod:
                log("    The server answered HTTP %d. Trying again in %ds (%d of "
                    "%d)" % (_cod, _ESPERAS[_tent], _tent + 1,
                                    len(_ESPERAS)))
            else:
                log("    The connection failed. Trying again in %ds (%d of %d)"
                    % (_ESPERAS[_tent], _tent + 1, len(_ESPERAS)))
            time.sleep(_ESPERAS[_tent])
    if _ultimo is None:
        return
    e = _ultimo
    tipo = falha_de_certificado(e)
    if tipo:
        log("    Windows REFUSED the certificate of %s (%s)" % (_host(url), str(e)[:120]))
        if py_recuo and tipo == "inspecao":
            log("    Trying again the way browsers do (truststore), only for "
                "this download")
            ok, texto = baixar_pelo_truststore(py_recuo, url, parcial)
            if ok:
                log("    Done: Windows completed the certificate chain")
                return
            recuo = ("The method used by browsers (truststore) was also tried and "
                     "did not work: %s" % texto[-160:])
        elif tipo == "inspecao":
            recuo = ("The method used by browsers (truststore) is only available "
                     "after step 2 (it comes with pip).")
        else:
            recuo = u""
        if tipo == "relogio":
            raise RelogioErrado(texto_da_inspecao(url, tipo, e, recuo))
        raise InspecaoHTTPS(texto_da_inspecao(url, tipo, e, recuo))
    _cod = erro_do_servidor(e)
    if _cod:
        raise ServidorFora(texto_do_servidor(url, len(_ESPERAS) + 1, _cod, e))
    _bloq = codigo_de_bloqueio(e)
    if _bloq:
        raise OrigemBloqueada(
            "%s answered HTTP %d: this network (proxy or firewall) "
            "blocks that address.\n"
            "     Without it the package cannot be built here.\n"
            "     Build it on a network that can reach GitHub, bring the "
            "package and install from it." % (_host(url), _bloq))
    if falha_de_rede(e):
        if corte_no_aperto_de_mao(e):
            raise SemRede(texto_do_corte(url, len(_ESPERAS) + 1, e))
        raise SemRede(
            "could not reach %s.\n"
            "     Tried %d times, with pauses.\n"
            "     This is NOT a problem with the package or the file: it "
            "is the connection.\n"
            "     Connect to the internet (or allow it in the proxy) and "
            "start again.\n"
            "     Finished downloads are kept and will not be repeated.\n"
            "     (technical detail: %s)"
            % (url, len(_ESPERAS) + 1, str(e)[:160]))
    raise e


_BLOCOS = dict.fromkeys(range(0x2580, 0x25A0), u"#")


def _sem_bloco(linha):
    return linha.translate(_BLOCOS)


def rodar(cmd, titulo_curto, cwd=None, env=None, timeout=None):
    log("  $ %s" % " ".join(str(c) for c in cmd[:6]) + (" ..." if len(cmd) > 6 else ""))
    t0 = time.time()
    proc = subprocess.Popen([str(c) for c in cmd], cwd=str(cwd) if cwd else None,
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", bufsize=1)
    ultimas = []
    fonte = [None]
    def _e_barra(s):
        return "%|" in s
    barra_pendente = [None]

    def _para_o_arquivo(s):
        if LOG:
            LOG.write("      " + s + "\n")

    for linha in proc.stdout:
        linha = _sem_bloco(linha.rstrip())
        if not linha:
            continue
        m = re.search(r"Using cached (\S+\.tar\.gz)", linha) or \
            re.search(r"Downloading (\S+\.tar\.gz)", linha)
        if m:
            fonte[0] = m.group(1)
        if _e_barra(linha):
            barra_pendente[0] = linha
            print("%s       %s" % (datetime.now().strftime("%H:%M:%S"),
                                   linha[:150]), flush=True)
            continue
        if barra_pendente[0] is not None:
            _para_o_arquivo(barra_pendente[0])
            barra_pendente[0] = None
        ultimas = (ultimas + [linha])[-40:]
        _para_o_arquivo(linha)
        if any(p in linha for p in ("ERROR", "error:", "Downloading", "Installing collected",
                                    "Successfully", "WARNING: ", "Traceback")):
            log("      " + linha[:150])
    if barra_pendente[0] is not None:
        _para_o_arquivo(barra_pendente[0])
    proc.wait(timeout=timeout)
    if proc.returncode:
        log("  FAILED (%s). Last lines:" % proc.returncode)
        for l in ultimas[-15:]:
            log("      " + l[:150])
        if fonte[0]:
            log("  DIAGNOSIS: `%s`. pip found no ready-made package (wheel) "
                "for Python %s and tried to build it from source." % (fonte[0], PY_VERSAO))
            log("  The portable Python has no compiler, so it cannot be "
                "built here.")
            log("  In build/requirements-demo.txt, set a version of it that "
                "publishes a cp310-win_amd64 wheel.")
        raise RuntimeError("%s failed with code %s" % (titulo_curto, proc.returncode))
    log("  Done in %ds" % int(time.time() - t0))


def tamanho_pasta(p):
    total = 0
    for base, _, arquivos in os.walk(str(p)):
        for a in arquivos:
            try:
                total += os.path.getsize(os.path.join(base, a))
            except Exception:
                pass
    return total


def etapa_runtime(ctx):
    titulo("1/%d · Python %s (portable, no administrator rights needed)" % (7 if ctx.get("instalar") else 8, PY_VERSAO))
    py_dir = ctx["bundle"] / "python"
    if (py_dir / "python.exe").exists():
        log("  Python is already in %s" % py_dir)
        return
    zip_path = baixar(URL_EMBED, ctx["cache"] / "python-embed.zip", 5 * 1048576,
                      chave="cache/python-embed.zip")
    py_dir.mkdir(parents=True, exist_ok=True)
    log("  Extracting...")
    # GUARDA: python.exe e a prova de que esta etapa terminou, por isso entra por ultimo, depois do ._pth; antes disso
    # uma queda no meio deixaria um Python pela metade dado como pronto em toda tentativa seguinte.
    with zipfile.ZipFile(str(zip_path)) as z:
        z.extractall(str(py_dir), [n for n in z.namelist() if n != "python.exe"])
        executavel = z.read("python.exe")

    pth = list(py_dir.glob("python*._pth"))
    if not pth:
        raise RuntimeError("the ._pth file of the portable Python was not found")
    texto = pth[0].read_text(encoding="utf-8")
    if "#import site" in texto:
        pth[0].write_text(texto.replace("#import site", "import site"), encoding="utf-8")
        log("  'import site' enabled in %s" % pth[0].name)
    (py_dir / "Lib" / "site-packages").mkdir(parents=True, exist_ok=True)
    if "Lib\\site-packages" not in texto:
        with open(str(pth[0]), "a", encoding="utf-8") as f:
            f.write("\nLib\\site-packages\n")
    parcial = py_dir / "python.exe.parcial"
    parcial.write_bytes(executavel)
    os.replace(str(parcial), str(py_dir / "python.exe"))
    log("  Python is ready: %s" % py_dir)


def pip_responde(py):
    try:
        r = subprocess.run([str(py), "-m", "pip", "--version"],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120)
    except Exception as e:
        return False, u"%s: %s" % (type(e).__name__, e)
    saida = (r.stdout or u"").strip() or (r.stderr or u"").strip()
    if r.returncode == 0 and saida.lower().startswith(u"pip "):
        return True, saida.split(u" from ")[0]
    return False, (saida.splitlines() or ["code %s" % r.returncode])[-1]


def etapa_pip(ctx):
    titulo("2/%d · pip, the tool that installs the libraries" % (7 if ctx.get("instalar") else 8))
    py = ctx["py"]
    ok, qual = pip_responde(py)
    if ok:
        log("  pip is already installed (%s)" % qual)
        return
    log("  pip is not installed yet (normal the first time). "
        "Downloading it.")
    roda = baixar(URL_PIP, ctx["cache"] / PIP_RODA, 500000,
                  chave="cache/" + PIP_RODA)

    sp = Path(py).parent / "Lib" / "site-packages"
    sp.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(roda) as z:
        membros = [m for m in z.namelist()
                   if m.startswith("pip/") or m.startswith("pip-")]
        if not membros:
            raise SystemExit(
                "STOPPED: %s does not contain the `pip` package.\n"
                "It is not a pip wheel." % PIP_RODA)
        for m in membros:
            z.extract(m, str(sp))
    log("  pip extracted: %d files in Lib/site-packages" % len(membros))

    rodar([py, "-m", "pip", "--version"], "pip --version")
    rodar([py, "-m", "pip", "--isolated", "install", "--index-url", "https://pypi.org/simple", "--no-warn-script-location", "setuptools<81"],
          "setuptools<81")


def clausula_que_exclui(requires_python, alvo=PY_VERSAO):
    if not requires_python:
        return ""
    meu = tuple(int(x) for x in str(alvo).split(".") if x.isdigit())
    if not meu:
        return ""
    for bruta in str(requires_python).split(","):
        m = re.match(r"^\s*(>=|<=|==|!=|>|<)\s*([0-9][0-9.]*)\s*$", bruta)
        if not m:
            continue
        op, txt = m.group(1), m.group(2).rstrip(".")
        dele = tuple(int(x) for x in txt.split(".") if x.isdigit())
        if not dele:
            continue
        cur = meu[:len(dele)]
        ruim = ((op == ">=" and cur < dele) or (op == ">" and cur <= dele) or
                (op == "<=" and cur > dele) or (op == "<" and cur >= dele) or
                (op == "!=" and cur == dele) or (op == "==" and cur != dele))
        if ruim:
            return bruta.strip()
    return ""


def roda_que_serve(arquivos):
    rodas = [f.get("filename", "") for f in arquivos
             if f.get("filename", "").endswith(".whl")]
    if not rodas:
        return True
    for nome in rodas:
        py_ok = ("cp310" in nome or "py3-none" in nome or "py2.py3" in nome)
        so_ok = ("win_amd64" in nome or nome.endswith("-any.whl"))
        if py_ok and so_ok:
            return True
    return False


def conferir_pinos_contra_runtime(linhas, alvo=PY_VERSAO):
    import json
    problemas, conferidos = [], 0
    for linha in linhas:
        nome, _, versao = str(linha).partition("==")
        nome, versao = nome.strip(), versao.split("#")[0].strip()
        if not nome or not versao or "+" in versao:
            continue
        try:
            url = "https://pypi.org/pypi/%s/%s/json" % (nome, versao)
            with urllib.request.urlopen(url, timeout=20) as r:
                dados = json.loads(r.read().decode("utf-8"))
            info, arquivos = dados.get("info") or {}, dados.get("urls") or []
        except Exception as exc:
            log("  (could not check %s==%s on PyPI: %s. pip will decide)"
                % (nome, versao, str(exc)[:60]))
            continue
        conferidos += 1
        clausula = clausula_que_exclui(info.get("requires_python"), alvo)
        if clausula:
            problemas.append((nome, versao, "versao",
                              "needs Python %s, and the rule `%s` excludes %s"
                              % (info.get("requires_python") or "?", clausula,
                                 alvo)))
        elif not roda_que_serve(arquivos):
            problemas.append((nome, versao, "roda",
                              "accepts Python %s (%s) but publishes no cp310-win_amd64 "
                              "wheel: pip would need to build it, and this Python cannot"
                              % (alvo, info.get("requires_python") or "no Requires-Python")))
    if problemas:
        for nome, versao, _cod, motivo in problemas:
            log("  INCOMPATIBLE VERSION: %s==%s %s" % (nome, versao, motivo))
        raise RuntimeError(
            "%d version(s) in build/requirements-demo.txt cannot be "
            "installed on the Python %s of this package: %s. Change the "
            "version in that file. The newest one on PyPI does not "
            "always support this Python."
            % (len(problemas), alvo,
               ", ".join("%s==%s" % (p[0], p[1]) for p in problemas)))
    log("  Library versions checked for Python %s: %d ok" % (alvo, conferidos))


def etapa_libs(ctx):
    titulo("3/%d · Libraries (torch %s, TotalSegmentator, DICOM...)" % (7 if ctx.get("instalar") else 8, ctx["cuda"]))
    py = ctx["py"]
    req = RAIZ / "build" / "requirements-demo.txt"
    if not req.exists():
        raise RuntimeError("%s was not found" % req)

    linhas = []
    for linha in req.read_text(encoding="utf-8").splitlines():
        cru = linha.strip()
        if not cru or cru.startswith("#"):
            continue
        if cru.startswith("torch=="):
            if ctx["so_cpu"]:
                linhas.append("torch==2.5.1")
            else:
                linhas.append("torch==2.5.1+%s" % ctx["cuda"])
            continue
        linhas.append(cru)
    req_efetivo = (Path(str(ctx.get("destino") or ctx["bundle"].parent))
                   / "requirements-efetivo.txt")
    req_efetivo.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    log("  Library list in use: %s" % req_efetivo)
    for l in linhas:
        log("     %s" % l)

    if ctx.get("instalar") and bibliotecas_instaladas(py, req_efetivo):
        log("  The installed versions and their dependencies are "
            "correct. The libraries were reused.")
        return
    conferir_pinos_contra_runtime(linhas)

    cmd = [py, "-m", "pip", "--isolated", "install", "--index-url", "https://pypi.org/simple", "--no-warn-script-location", "-r", str(req_efetivo)]
    if not ctx["so_cpu"]:
        cmd += ["--extra-index-url", "https://download.pytorch.org/whl/%s" % ctx["cuda"]]
    rodar(cmd, "pip install -r requirements", timeout=7200)
    if not ctx.get("instalar"):
        tirar_lib_do_torch(ctx["bundle"])
    log("  Size of Python with the libraries: %s" % gb(tamanho_pasta(ctx["bundle"] / "python")))


def bibliotecas_instaladas(py, requisitos):
    """Verifica a instalação com o Python de destino antes de consultar o índice online."""
    verificar = (
        "from importlib.metadata import version\nfrom pathlib import Path\nimport sys\n"
        "for linha in Path(sys.argv[1]).read_text(encoding='utf8').splitlines():\n"
        " nome, _, esperado = linha.partition('#')[0].strip().partition('==')\n"
        " if nome and (not esperado or version(nome) != esperado): sys.exit(1)\n")
    for args in (["-c", verificar, str(requisitos)], ["-m", "pip", "check"]):
        try:
            prova = subprocess.run([str(py), "-B", *args], stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=120)
        except (OSError, subprocess.TimeoutExpired):
            return False
        if prova.returncode:
            return False
    return True


def tirar_lib_do_torch(bundle):
    lib = Path(str(bundle)) / "python" / "Lib" / "site-packages" / "torch" / "lib"
    if not lib.is_dir():
        return 0
    n = total = 0
    for p in sorted(lib.glob("*.lib")):
        try:
            tam = p.stat().st_size
            p.unlink()
        except OSError as e:
            log("  Could not remove %s (%s)" % (p.name, e))
            continue
        n += 1
        total += tam
    if n:
        log("  torch\\lib: %d linking file(s) (.lib, %s) left out of the "
            "package. They are only used to compile extensions; the "
            "program uses the .dll files" % (n, mb(total)))
    return total


_SCRIPT_TABELA = (
    "import ast, inspect, json, sys, textwrap\n"
    "pedido = json.loads(sys.argv[1])\n"
    "fora = {'erro': [], 'itens': [], 'base': '', 'velhos': [],\n"
    "        'versao_ts': ''}\n"
    "try:\n"
    "    from importlib import metadata\n"
    "    fora['versao_ts'] = metadata.version('TotalSegmentator')\n"
    "except Exception:\n"
    "    pass\n"
    "from totalsegmentator import libs\n"
    "from totalsegmentator.map_tasks_config import TASK_ID_WEIGHTS_CONFIGS as T\n"
    "from totalsegmentator.bin.totalseg_download_weights import TASK_TO_ID\n"
    "arv = ast.parse(textwrap.dedent(inspect.getsource(\n"
    "    libs.download_pretrained_weights)))\n"
    "for no in ast.walk(arv):\n"
    "    if (isinstance(no, ast.Assign) and len(no.targets) == 1\n"
    "            and isinstance(no.targets[0], ast.Name)):\n"
    "        try:\n"
    "            if no.targets[0].id == 'url':\n"
    "                fora['base'] = ast.literal_eval(no.value)\n"
    "            elif no.targets[0].id == 'old_weights':\n"
    "                fora['velhos'] = list(ast.literal_eval(no.value))\n"
    "        except Exception as e:\n"
    "            fora['erro'].append('nao li %s: %s' % (no.targets[0].id, e))\n"
    "ids, de_onde = [], {}\n"
    "for t in pedido['tasks']:\n"
    "    if t not in TASK_TO_ID:\n"
    "        fora['erro'].append('task que a biblioteca nao conhece: %s' % t)\n"
    "        continue\n"
    "    for i in TASK_TO_ID[t]:\n"
    "        if i not in ids:\n"
    "            ids.append(i); de_onde[i] = t\n"
    "for i in pedido['extra']:\n"
    "    if i not in ids:\n"
    "        ids.append(i); de_onde[i] = 'recorte'\n"
    "for i in ids:\n"
    "    info = T.get(i)\n"
    "    fora['itens'].append({'id': i, 'de_onde': de_onde[i],\n"
    "                          'info': dict(info) if info else None})\n"
    "print('TABELA_JSON ' + json.dumps(fora), flush=True)\n"
)


def tabela_da_biblioteca(py, tasks, extra=(), env=None, timeout=600):
    pedido = json.dumps({"tasks": list(tasks),
                         "extra": [int(x) for x in extra]})
    try:
        r = subprocess.run([str(py), "-c", _SCRIPT_TABELA, pedido],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout,
                           env=dict(env or os.environ,
                                    PYTHONIOENCODING="utf-8:replace"))
    except Exception as e:
        raise RuntimeError("could not read the model table of the library (%s: %s)" % (type(e).__name__, e))
    linha = next((l for l in (r.stdout or "").splitlines()
                  if l.startswith("TABELA_JSON ")), None)
    if r.returncode != 0 or linha is None:
        cauda = " | ".join(((r.stdout or "") + (r.stderr or "")).strip()
                           .splitlines()[-6:])
        raise RuntimeError("could not read the model table of the library (code %s): %s" % (r.returncode, cauda[-400:]))
    t = json.loads(linha[len("TABELA_JSON "):])
    problemas = list(t.get("erro") or [])
    base = str(t.get("base") or "").rstrip("/")
    if not base.lower().startswith("https://"):
        problemas.append("the library does not declare the base address of the models "
                         "(read from `download_pretrained_weights`): %r" % base)
    itens = []
    for it in t.get("itens") or []:
        info = it.get("info")
        if not info:
            problemas.append("Dataset%s: the library has no download address" % it.get("id"))
            continue
        versao = info.get("version")
        if info.get("commercial") or not versao or versao == "TODO":
            problemas.append("Dataset%s: the library does not publish this model on "
                             "GitHub (version=%r, commercial=%r)"
                             % (it.get("id"), versao, info.get("commercial")))
            continue
        pasta = str(info["foldername"])
        itens.append({"id": it["id"], "pasta": pasta,
                      "rel_path": info.get("rel_path") or "",
                      "url": "%s/%s/%s.zip" % (base, versao, pasta),
                      "zip": pasta + ".zip",
                      "de_onde": it.get("de_onde") or ""})
    if problemas:
        raise RuntimeError("the model table of the library cannot be used to build the "
                           "package: %s" % "; ".join(problemas))
    return {"base": base, "velhos": list(t.get("velhos") or []),
            "versao_ts": t.get("versao_ts") or "", "itens": itens}


def _peso_completo(pasta):
    pasta = Path(str(pasta))
    if not pasta.is_dir():
        return False
    if pasta.name == 'Dataset299_body_1559subj':
        import radai_tasks
        try:
            return radai_tasks.exigir_peso_body_ultra(pasta.parent) == 299
        except RuntimeError:
            return False
    ident = re.fullmatch(r"Dataset(836|837)_TotalSegmentator_total_(3|6)mm_1559subj", pasta.name)
    if ident:
        import radai_tasks
        try:
            return radai_tasks.exigir_peso_resolucao_ct(int(ident[2]), pasta.parent) == int(ident[1])
        except RuntimeError:
            return False
    for _raiz, _pastas, arquivos in os.walk(str(pasta)):
        if any(a.endswith(".pth") for a in arquivos):
            return True
    return False


def _extrair_como_a_biblioteca(zip_path, pai, pasta):
    import radai_tasks
    pai = Path(str(pai))
    pai.mkdir(parents=True, exist_ok=True)
    passagem = pai / (".x" + (re.sub(r"\D", "", pasta.split("_")[0])[:6]
                              or "p"))
    if passagem.exists():
        shutil.rmtree(str(passagem), ignore_errors=True)
    passagem.mkdir(parents=True)
    try:
        with zipfile.ZipFile(str(zip_path)) as z:
            z.extractall(str(passagem), [n for n in z.namelist() if radai_tasks.PLANO_MENOR not in n])
        for nome in sorted(os.listdir(str(passagem))):
            de = passagem / nome
            para = pai / nome
            if nome == pasta:
                if para.exists():
                    shutil.rmtree(str(para), ignore_errors=True)
                os.replace(str(de), str(para))
            elif de.is_dir():
                shutil.copytree(str(de), str(para), dirs_exist_ok=True)
            else:
                shutil.copy2(str(de), str(para))
    finally:
        shutil.rmtree(str(passagem), ignore_errors=True)


def instalar_peso_ts(item, pesos, cache, py_recuo=None, registro=None,
                     py_do_pacote=None, enxutos=None, cache_local=None):
    try:
        import artefatos
    except ImportError:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import artefatos
    pesos = Path(str(pesos))
    pai = pesos / item["rel_path"] if item.get("rel_path") else pesos
    alvo = pai / item["pasta"]
    rot = "Dataset%s" % item["id"]
    if cache_local is not None and not _peso_completo(alvo):
        if cache_local.restaurar_ts(item):
            log("  %s: verified in the local package" % rot)
            enxugar_pasta_de_peso(py_do_pacote, alvo, pesos, enxutos)
    if _peso_completo(alvo):
        log("  %s: already on disk (%s)" % (rot, item["pasta"]))
        return "ja"
    if alvo.exists():
        log("  %s: the folder has NO model file (interrupted "
            "extraction?). Doing it again." % rot)
        if item["id"] not in (299, 836, 837):
            shutil.rmtree(str(alvo), ignore_errors=True)
    zdir = Path(str(cache)) / "pesos_ts"
    zdir.mkdir(parents=True, exist_ok=True)
    zip_ = zdir / item["zip"]
    medido = ""
    if zip_.exists():
        ok, msg, medido = artefatos.conferir_peso_ts(str(zip_), item["zip"],
                                                     item["pasta"])
        if ok:
            log("  %s: the .zip was already downloaded and is correct" % rot)
        else:
            log("  %s: the downloaded .zip is NOT correct and will be "
                "replaced (%s)"
                % (rot, msg.splitlines()[0]))
            zip_.unlink()
    if not zip_.exists():
        log("  %s: downloading %s" % (rot, item["url"]))
        parcial = zip_.with_suffix(".zip.parcial")
        t0 = time.time()
        local = None
        if cache_local is not None:
            import pesos_do_preparo
            import radai_config
            spec = artefatos.PESOS_TS.get(item["zip"]) or {}
            try:
                local = pesos_do_preparo.fonte_ts(cache_local.raiz / radai_config.NOME_CONFIG, item, spec)
            except radai_config.EnvioExternoDesligado as erro:
                raise FaltaModeloExigido(str(erro)) from erro
        if local is None:
            _transferir(item["url"], parcial, _relogio_de_progresso(), py_recuo)
        else:
            shutil.copyfile(local, parcial)
        os.replace(str(parcial), str(zip_))
        log("  %s: %s in %ds" % (rot, mb(zip_.stat().st_size),
                                 int(time.time() - t0)))
        ok, msg, medido = artefatos.conferir_peso_ts(str(zip_), item["zip"],
                                                     item["pasta"])
        if not ok:
            diverge = artefatos.diverge_da_origem(item["zip"],
                                                  zip_.stat().st_size, medido)
            try:
                zip_.unlink()
            except OSError:
                pass
            if diverge:
                _rel = (artefatos.PESOS_TS.get(item["zip"]) or {}).get("release")
                _pino = u""
                if _rel and (u"/%s/" % _rel) not in item["url"]:
                    _pino = ("\n     The table of this project lists release "
                             "%s, and the library asks for %s: TotalSegmentator "
                             "was updated and build/artefatos.PESOS_TS "
                             "was not." % (_rel, item["url"]))
                raise DivergeDaOrigem(
                    "CHECK FAILED (%s): the file arrived, but it is NOT what the "
                    "source published.\n"
                    "     %s%s\n"
                    "     This STOPS the setup. The reserve model is used only "
                    "when a file cannot be downloaded, and this one came "
                    "different. Downloading again would bring the same file: "
                    "check the source (or the proxy of this network) before "
                    "building the package." % (rot, msg, _pino))
            raise RuntimeError("CHECK FAILED (%s)\n"
                               "     %s" % (rot, msg))
    log("  Verified: %s" % msg)
    log("  SHA-256: %s" % medido)
    if registro is not None:
        registro[item["zip"]] = {
            "bytes": zip_.stat().st_size, "sha256": medido,
            "veredito": msg.split(": ", 1)[-1],
            "url": item["url"], "quando": datetime.now().isoformat(
                timespec="seconds")}
    _extrair_como_a_biblioteca(zip_, pai, item["pasta"])
    if not _peso_completo(alvo):
        raise RuntimeError("%s: extracted, but the folder %s still has no model file. "
                           "The .zip does not have the expected contents" % (rot, item["pasta"]))
    try:
        zip_.unlink()
    except OSError:
        pass
    enxugar_pasta_de_peso(py_do_pacote, alvo, pesos, enxutos)
    return "baixado"


REGISTRO_DOS_PESOS = "pesos_ts_conferidos.json"
RECIBO_DO_ENXUGAR = "checkpoints_enxugados.json"

_SCRIPT_ENXUGAR = """import hashlib, json, os, sys
import torch
FORMATOS = (('network_weights', 'optimizer_state', None),
            ('state_dict', 'optimizer_state_dict', 'plot_stuff'))
AVISO = 'radai_modificacao'
# GUARDA: este texto entra no sha256 de cada enxuto do registro de modelos e do inventario; mudar uma letra faz toda limpeza ser recusada
def texto(rede, chave):
    return ('Radioterapia.AI Local Suite, preparo do pacote: %s '
            'removido (so serve ao treino); %s e as demais '
            'entradas sem alteracao.' % (chave, rede))
def formato(ck):
    if isinstance(ck, dict):
        for rede, chave, marca in FORMATOS:
            if isinstance(ck.get(rede), dict) and (marca is None or marca in ck):
                return rede, chave
    return None
def ler(p):
    try:
        return torch.load(p, map_location='cpu', weights_only=False)
    except TypeError:
        return torch.load(p, map_location='cpu')
def soma(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return h.hexdigest()
def crus(t):
    t = t.detach().cpu().contiguous().reshape(-1)
    return t.view(torch.uint8).numpy().tobytes() if t.numel() else b''
def digest(sd):
    h = hashlib.sha256()
    n = 0
    for k, v in sd.items():
        h.update(repr(k).encode('utf-8'))
        if torch.is_tensor(v):
            n += 1
            h.update(str(v.dtype).encode('ascii'))
            h.update(repr(tuple(v.shape)).encode('ascii'))
            h.update(crus(v))
        else:
            h.update(repr(v).encode('utf-8'))
    return h.hexdigest(), n
def igual(a, b):
    import numpy as np
    if torch.is_tensor(a) or torch.is_tensor(b):
        return (torch.is_tensor(a) and torch.is_tensor(b)
                and a.dtype == b.dtype and tuple(a.shape) == tuple(b.shape)
                and crus(a) == crus(b))
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        return (type(a) is type(b) and a.dtype == b.dtype
                and a.shape == b.shape and a.tobytes() == b.tobytes())
    if isinstance(a, np.generic) or isinstance(b, np.generic):
        return type(a) is type(b) and a.tobytes() == b.tobytes()
    if isinstance(a, dict):
        return (type(a) is type(b) and list(a.keys()) == list(b.keys())
                and all(igual(a[k], b[k]) for k in a))
    if isinstance(a, (list, tuple)):
        return (type(a) is type(b) and len(a) == len(b)
                and all(igual(x, y) for x, y in zip(a, b)))
    if isinstance(a, float) and isinstance(b, float):
        return a == b or (a != a and b != b)
    try:
        r = a == b
        return r if isinstance(r, bool) else repr(a) == repr(b)
    except Exception:
        return repr(a) == repr(b)
def sair(r, codigo=0):
    print('ENXUGAR_JSON ' + json.dumps(r), flush=True)
    sys.exit(codigo)
def comparar(pa, pb):
    a, b = ler(pa), ler(pb)
    rede, chave = formato(a) or FORMATOS[0][:2]
    fora = [k for k in a if k not in (chave, AVISO)
            and (k not in b or not igual(a[k], b[k]))]
    fora += [k for k in b if k not in a and k not in (chave, AVISO)]
    da = digest(a.get(rede) or {})
    db = digest(b.get(rede) or {})
    sair({'estado': 'iguais' if not fora and da == db else 'diferentes',
          'diferem': fora, 'digest_a': da[0], 'digest_b': db[0],
          'tensores': da[1]})
def enxugar(c, esperado='', tmp=''):
    base = {'bytes_antes': os.path.getsize(c), 'sha256_antes': soma(c)}
    ck = ler(c)
    f = formato(ck)
    if f is None:
        sair(dict(base, estado='nao_e_nnunet'))
    rede, chave = f
    d0, n0 = digest(ck[rede])
    base.update(digest_rede=d0, tensores=n0)
    if chave not in ck:
        sair(dict(base, estado='sem_estado_do_otimizador'))
    aviso = texto(rede, chave)
    novo = {}
    for k, v in ck.items():
        if k != chave:
            novo[k] = v
    novo[AVISO] = aviso
    tmp = tmp or c + '.enxuto.parcial'
    # GUARDA: gravar pelo objeto de arquivo; pelo caminho o torch poe o nome do arquivo dentro do zip e o sha256 do enxuto deixa de ser reprodutivel
    with open(tmp, 'wb') as saida:
        torch.save(novo, saida)
    del novo
    volta = ler(tmp)
    fora = []
    if list(volta.keys()) != [k for k in ck if k != chave] + [AVISO]:
        fora.append('chaves: %r' % list(volta.keys()))
    for k in ck:
        if k != chave and (k not in volta or not igual(ck[k], volta[k])):
            fora.append('a entrada %s mudou' % k)
    if digest(volta.get(rede) or {}) != (d0, n0):
        fora.append('os pesos da rede mudaram')
    if volta.get(AVISO) != aviso:
        fora.append('o aviso de modificacao nao ficou no arquivo')
    del volta
    if not fora and esperado and soma(tmp) != esperado:
        fora.append('o enxuto nao e o do registro (sha256 %s, o registro '
                    'diz %s)' % (soma(tmp)[:12], esperado[:12]))
    if fora:
        os.remove(tmp)
        sair(dict(base, estado='diverge', problemas=fora), 3)
    os.replace(tmp, c)
    sair(dict(base, estado='enxugado', removido=chave,
              bytes_depois=os.path.getsize(c), sha256_depois=soma(c)))
if sys.argv[1] == 'comparar':
    comparar(sys.argv[2], sys.argv[3])
else:
    enxugar(*sys.argv[2:5])
"""


def _rodar_enxugar(py, args, timeout):
    try:
        r = subprocess.run([str(py), "-B", "-c", _SCRIPT_ENXUGAR]
                           + [str(a) for a in args],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout,
                           env=dict(os.environ,
                                    PYTHONIOENCODING="utf-8:replace",
                                    PYTHONDONTWRITEBYTECODE="1"))
    except Exception as e:
        return {"estado": "falhou",
                "detalhe": u"%s: %s" % (type(e).__name__, e)}
    linha = next((l for l in (r.stdout or "").splitlines()
                  if l.startswith("ENXUGAR_JSON ")), None)
    if linha is None:
        cauda = " | ".join(((r.stdout or "") + (r.stderr or "")).strip()
                           .splitlines()[-4:])
        return {"estado": "falhou",
                "detalhe": u"codigo %s: %s" % (r.returncode, cauda[-300:])}
    return json.loads(linha[len("ENXUGAR_JSON "):])


def _ja_enxuto(caminho):
    """O aviso gravado na limpeza está no data.pkl: dá para saber sem abrir o torch."""
    try:
        with zipfile.ZipFile(str(caminho)) as z:
            return any(b"radai_modificacao" in z.read(n) for n in z.namelist() if n.endswith("/data.pkl"))
    except (OSError, zipfile.BadZipFile):
        return False


_SOBRA_DO_ENXUGAR = re.compile(r".+\.enxuto(-[0-9a-f]{8})?\.parcial")


def limpar_sobras_do_enxugar(pasta, nome=""):
    """Apaga as gravações que uma limpeza interrompida deixou ao lado dos pesos."""
    pasta = Path(str(pasta))
    # GUARDA: só o nome que a própria limpeza dá; o .parcial de um download em andamento não é dela.
    for p in list(pasta.glob("*.parcial") if nome else pasta.rglob("*.parcial")):
        if p.name.startswith(nome) and _SOBRA_DO_ENXUGAR.fullmatch(p.name):
            try:
                p.unlink()
            except OSError:
                log("  WARNING: could not remove the unfinished file %s" % p.name)


def enxugar_checkpoint(py, caminho, timeout=1800, esperado=None):
    caminho = Path(str(caminho))
    limpar_sobras_do_enxugar(caminho.parent, caminho.name)
    if _ja_enxuto(caminho):
        return {"estado": "sem_estado_do_otimizador"}
    parcial = caminho.with_name("%s.enxuto-%s.parcial" % (caminho.name, secrets.token_hex(4)))
    try:
        return _rodar_enxugar(py, ["enxugar", caminho, esperado or "", parcial], timeout)
    finally:
        # GUARDA: disco cheio ou processo encerrado no meio deixa a gravação parcial ao lado do peso.
        limpar_sobras_do_enxugar(caminho.parent, caminho.name)


def comparar_checkpoints(py, original, enxuto, timeout=1800):
    return _rodar_enxugar(py, ["comparar", original, enxuto], timeout)


def checkpoints_da_pasta(pasta):
    fora = []
    for raiz, pastas, arquivos in os.walk(str(pasta)):
        pastas.sort()
        for a in sorted(arquivos):
            if a.startswith("checkpoint") and a.endswith(".pth"):
                fora.append(Path(raiz) / a)
    return fora


def _enxugar_e_relatar(py, ck, rel, enxutos=None, esperado=None):
    r = enxugar_checkpoint(py, ck, esperado=esperado)
    estado = r.get("estado")
    if estado == "enxugado":
        log("  Training data removed from %s (%s -> %s). The network "
            "weights are identical, byte by byte (%d tensors)"
            % (rel, mb(r["bytes_antes"]), mb(r["bytes_depois"]),
               int(r.get("tensores") or 0)))
        log("    SHA-256 before %s" % r["sha256_antes"])
        log("    SHA-256 after  %s" % r["sha256_depois"])
        if enxutos is not None:
            enxutos[rel] = dict(r, quando=datetime.now().isoformat(
                timespec="seconds"))
    elif estado == "sem_estado_do_otimizador":
        log("  %s: had no training data to remove" % rel)
    elif estado == "nao_e_nnunet":
        log("  %s: not an nnU-Net model file; kept as it came" % rel)
    else:
        log("  !! %s: the training data was KEPT (%s). The file is the "
            "original one, verified after the download."
            % (rel, "; ".join(r.get("problemas") or [])
               or r.get("detalhe") or estado))
    return rel, r


def enxugar_pasta_de_peso(py, pasta, pesos, enxutos=None):
    if not py or not os.path.isfile(str(py)):
        log("  Training data kept in the files of %s (there is no "
            "package Python to check the network)" % Path(str(pasta)).name)
        return []
    return [_enxugar_e_relatar(py, ck, ck.relative_to(Path(str(pesos)))
                               .as_posix(), enxutos)
            for ck in checkpoints_da_pasta(pasta)]


def _assinatura(caminho):
    try:
        st = os.stat(str(caminho))
    except OSError:
        return None
    return st.st_size, st.st_mtime_ns


def enxugar_modelo_do_registro(py, ident, m, pasta, antes, enxutos=None):
    pedidos = m.get("enxuto") or {}
    chegaram = [rel for rel in sorted(pedidos)
                if _assinatura(Path(str(pasta)) / rel)
                not in (None, antes.get(rel))]
    if not chegaram:
        return []
    if not py or not os.path.isfile(str(py)):
        log("  Training data kept in the models of %s (there is no "
            "package Python to check the network)" % ident)
        return []
    return [_enxugar_e_relatar(py, Path(str(pasta)) / rel,
                               "modelos/%s/%s" % (ident, rel), enxutos,
                               esperado=pedidos[rel][1])
            for rel in chegaram]


def _ler_recibo_do_enxugar(oficina):
    try:
        return json.loads((Path(str(oficina)) / RECIBO_DO_ENXUGAR)
                          .read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gravar_recibo_do_enxugar(oficina, recibo):
    try:
        (Path(str(oficina)) / RECIBO_DO_ENXUGAR).write_text(
            json.dumps(recibo, indent=1, sort_keys=True), encoding="utf-8")
    except Exception as e:
        log("  WARNING: could not write %s (%s)" % (RECIBO_DO_ENXUGAR, e))


def _ler_registro_dos_pesos(oficina):
    try:
        return json.loads((Path(str(oficina)) / REGISTRO_DOS_PESOS)
                          .read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gravar_registro_dos_pesos(oficina, registro):
    try:
        (Path(str(oficina)) / REGISTRO_DOS_PESOS).write_text(
            json.dumps(registro, indent=1, sort_keys=True), encoding="utf-8")
    except Exception as e:
        log("  WARNING: could not write %s (%s)" % (REGISTRO_DOS_PESOS, e))


def baixar_pesos_ts(py, tasks, pesos, cache, extra=(), env=None,
                    oficina=None, cache_local=None):
    tab = tabela_da_biblioteca(py, tasks, extra, env)
    log("  Model table of the library (TotalSegmentator %s): %d "
        "file(s), from %s"
        % (tab["versao_ts"] or "?", len(tab["itens"]), tab["base"]))
    pesos = Path(str(pesos))
    for velho in tab["velhos"]:
        p = pesos / velho
        if p.exists():
            log("  Removing an older generation of the model (the library "
                "does the same): %s" % velho)
            shutil.rmtree(str(p), ignore_errors=True)
    registro = _ler_registro_dos_pesos(oficina) if oficina else {}
    enxutos = _ler_recibo_do_enxugar(oficina) if oficina else {}
    falhas = {}
    try:
        for n, item in enumerate(tab["itens"], 1):
            log("  -- %d/%d  Dataset%s  (%s)"
                % (n, len(tab["itens"]), item["id"], item["de_onde"]))
            try:
                instalar_peso_ts(item, pesos, cache, py_recuo=py,
                                 registro=registro, py_do_pacote=py,
                                 enxutos=enxutos, cache_local=cache_local)
            except (SemRede, DivergeDaOrigem, FaltaModeloExigido):
                raise
            except Exception as e:
                falhas[item["id"]] = u"%s" % e
                log("  !! Dataset%s was NOT downloaded: %s" % (item["id"], e))
        segunda = [it for it in tab["itens"] if it["id"] in falhas]
        if segunda:
            log("  Second attempt for %d dataset(s) that were not "
                "downloaded: %s"
                % (len(segunda), ", ".join("Dataset%s" % it["id"]
                                          for it in segunda)))
        for item in segunda:
            try:
                instalar_peso_ts(item, pesos, cache, py_recuo=py,
                                 registro=registro, py_do_pacote=py,
                                 enxutos=enxutos, cache_local=cache_local)
                del falhas[item["id"]]
                log("  -- Dataset%s was downloaded in the second attempt" % item["id"])
            except (SemRede, DivergeDaOrigem, FaltaModeloExigido):
                raise
            except Exception as e:
                falhas[item["id"]] = u"%s" % e
                log("  !! Dataset%s was NOT downloaded again: %s" % (item["id"], e))
    finally:
        if oficina:
            _gravar_registro_dos_pesos(oficina, registro)
            if enxutos:
                _gravar_recibo_do_enxugar(oficina, enxutos)
    return falhas


def garantir_base(alvo, pesos, py, env=None, cache=None, oficina=None, cache_local=None):
    import radai_tasks
    def _da_base(t):
        return set(radai_tasks.datasets_necessarios(t, recorte_no_corpo=False))
    alvo = list(alvo)
    for base in list(alvo):
        reserva = radai_tasks.reserva_de(base)
        if not reserva:
            continue
        if _da_base(base) <= set(radai_tasks.baixados(str(pesos))):
            continue
        log("  !! The base model %s was NOT downloaded. Using the "
            "reserve %s."
            % (base, reserva))
        opcoes_cache = {"cache_local": cache_local} if cache_local is not None else {}
        baixar_pesos_ts(py, [radai_tasks.nome_na_biblioteca(reserva)],
                        pesos, cache or Path(str(pesos)).parent / "cache",
                        env=env, oficina=oficina, **opcoes_cache)
        if _da_base(reserva) <= set(radai_tasks.baixados(str(pesos))):
            alvo[alvo.index(base)] = reserva
            log("  -- This computer will use %s" % reserva)
        else:
            raise RuntimeError(
                "neither the base model %s nor the reserve %s could be "
                "downloaded. Without a base model there are no lungs, heart "
                "or bones. Check the network and run again." % (base, reserva))
    return tuple(alvo)


def conferir_recorte_no_corpo(pesos):
    import radai_tasks
    presente, frase = radai_tasks.pesos_do_recorte_no_corpo(str(pesos))
    if presente:
        log("  Body crop model: %s" % radai_tasks.DATASET_DO_BODY_PASTA)
        return
    raise RuntimeError(
        "the body crop model (--body_seg) is not in the package: %s. "
        "Without Dataset%d, each CT runs without the crop and takes "
        "twice as long on the CPU, or the app tries to download it "
        "on a computer without internet. Do not package it: run step "
        "4 again (--etapas 4) with internet."
        % (frase, radai_tasks.DATASET_BODY))


class FaltaModeloExigido(RuntimeError):
    pass


def modelos_exigidos():
    _ligar_caminho()
    import radai_motores_full
    return tuple(sorted(set(radai_motores_full.modelos_do_entregue()) | {
        "moose_ribs", "jhu_rectum", "musculos_ombro", "moose", "cads_open", "cads_558", "cubero_hn"}))


def conferir_modelos_exigidos(bundle, exigidos=None):
    _ligar_caminho()
    import radai_models
    velho = os.environ.get("RADAI_MODELOS_DIR")
    os.environ["RADAI_MODELOS_DIR"] = str(Path(str(bundle)) / "modelos")
    problemas = []
    try:
        for ident in (modelos_exigidos() if exigidos is None else exigidos):
            e = radai_models.estado_do_modelo(ident)
            if not e.get("instalado"):
                problemas.append("%s: missing %s" % (
                    ident, u", ".join(e.get("faltando") or []) or "the model files"))
                continue
            d = radai_models.pasta_do_modelo(ident)
            antes = len(problemas)
            m = radai_models.MODELOS[ident]
            arquivos_extraidos = set(radai_models.zips_a_extrair(m))
            if arquivos_extraidos and not m.get("conteudo"):
                import pesos_do_preparo
                for rel in pesos_do_preparo.validar_extraidos(d, ident, m):
                    problemas.append("%s: %s does not match the inventory" % (ident, rel))
            for rel, sha in sorted((m.get("sha256") or {}).items()):
                if rel in arquivos_extraidos:
                    continue
                aceitas = {sha}
                enxuto = (m.get("enxuto") or {}).get(rel)
                if enxuto:
                    aceitas.add(enxuto[1])
                if not (d / rel).is_file() or sha256_de(d / rel) not in aceitas:
                    problemas.append("%s: %s does not match the record"
                                     % (ident, rel))
            if len(problemas) == antes:
                log("  %-16s models verified (used in the exported structures)" % ident)
    finally:
        if velho is None:
            os.environ.pop("RADAI_MODELOS_DIR", None)
        else:
            os.environ["RADAI_MODELOS_DIR"] = velho
    if problemas:
        raise FaltaModeloExigido(
            "the package cannot be built without the models used in the "
            "exported structures:\n"
            "     "
            + u"\n     ".join(problemas))


def baixar_modelos_do_registro(ctx, radai_models, fora_por_escolha,
                               exigidos=None, permitidos=None):
    exigidos = set(modelos_exigidos() if exigidos is None else exigidos)
    oficina = ctx.get("destino")
    enxutos = _ler_recibo_do_enxugar(oficina) if oficina else {}
    recibo_antes = dict(enxutos)
    from contextlib import ExitStack
    fontes = ExitStack()
    modelos_anterior = os.environ.get("RADAI_MODELOS_DIR")
    try:
        os.environ["RADAI_MODELOS_DIR"] = str(ctx["bundle"] / "modelos")
        cache_local = None
        if ctx.get("instalar"):
            import pesos_do_preparo
            import radai_config
            cache_local = ctx.get("cache_pesos") or pesos_do_preparo.CacheDoPreparo(ctx)
            config = ctx["bundle"]/radai_config.NOME_CONFIG
            fontes.enter_context(pesos_do_preparo.fontes_da_estacao(config))
        faltaram = []
        for ident, m in radai_models.MODELOS.items():
            if permitidos is not None and ident not in permitidos:
                continue
            if m.get("embutido"):
                continue
            if ident in exigidos and (ident in fora_por_escolha or not (
                    m.get("repo") or m.get("url_direta")
                    or m.get("url_por_arquivo"))):
                raise FaltaModeloExigido(
                    "%s is used in the exported RTSTRUCT and cannot be left out "
                    "of the package" % ident)
            if ident in fora_por_escolha:
                log("  -- %s: LEFT OUT by your choice. It was not downloaded, "
                    "and its comparison set will not be created. The exported "
                    "sets (RadAI_OAR and RadAI_Full) do not change." % ident)
                continue
            if not (m.get("repo") or m.get("url_direta") or m.get("url_por_arquivo")):
                log("  -- %s: no automatic download available, skipped" % ident)
                continue
            try:
                pasta = radai_models.pasta_do_modelo(ident)
                antes = dict((rel, _assinatura(Path(str(pasta)) / rel))
                             for rel in (m.get("enxuto") or {}))
                if cache_local is not None:
                    copiados = cache_local.restaurar(ident, m)
                    pesos_do_preparo.conferir_marcas(radai_models.pasta_do_modelo(ident), ident, m)
                    if copiados:
                        log("  -- %s: %d file(s) from this computer, SHA-256 verified." % (ident, copiados))
                e = radai_models.estado_do_modelo(ident)
                log("  -- %s (%s, %.0f MB)"
                    % (ident, m["licenca"].split("·")[-1].strip()[:46],
                       (e["bytes_total"] or 0) / 1e6))
                if ident == "cubero_hn":
                    conversor_anterior = os.environ.get("RADAI_PY_CONVERSAO")
                    os.environ["RADAI_PY_CONVERSAO"] = str(ctx["py"])
                    try:
                        r = radai_models.baixar(ident)
                    finally:
                        if conversor_anterior is None:
                            os.environ.pop("RADAI_PY_CONVERSAO", None)
                        else:
                            os.environ["RADAI_PY_CONVERSAO"] = conversor_anterior
                else:
                    r = radai_models.baixar(ident)
                log("     Downloaded: %s | already here: %s"
                    % (", ".join(r.get("baixados") or []) or "nada",
                       len(r.get("pulados") or [])))
                if m.get("uso_permitido") == "nao_comercial":
                    log("     MODEL LICENSE: NON-COMMERCIAL USE (%s). You already "
                        "accepted it on the license screen."
                        % m["licenca"])
            except Exception as e2:
                faltaram.append(ident)
                if ident in exigidos:
                    msg = ("%s NOT DOWNLOADED (%s: %s). It is used in the "
                           "exported RTSTRUCT, so the package cannot be built without it."
                           % (ident, type(e2).__name__, e2))
                    if falha_de_rede(e2):
                        raise SemRede(msg) from e2
                    raise FaltaModeloExigido(msg) from e2
                if falha_de_rede(e2):
                    log("     NO CONNECTION for this model. The app works normally "
                        "without it; only its comparison set is missing.")
                else:
                    log("     %s NOT DOWNLOADED (%s: %s)"
                        % (ident, type(e2).__name__, e2))
                    log("     The app works without it.")
            else:
                enxugar_modelo_do_registro(ctx.get("py"), ident, m, pasta,
                                           antes, enxutos)
        entraram = [i for i, m in radai_models.MODELOS.items()
                    if not m.get("embutido")
                    and (permitidos is None or i in permitidos)
                    and (m.get("repo") or m.get("url_direta"))
                    and i not in faltaram and i not in fora_por_escolha]
        log("  -- What this package contains --")
        log("     TotalSegmentator: included, does the main segmentation")
        for i in sorted(entraram):
            log("     %-16s models INCLUDED" % i)
        for i in sorted(fora_por_escolha):
            log("     %-16s LEFT OUT by your choice (not a failure)" % i)
        for i in sorted(faltaram):
            log("     %-16s NOT DOWNLOADED (the reason is above)" % i)
        if faltaram:
            log("  ATTENTION: %d model(s) without files in this package: %s. "
                "TotalSegmentator does the main work and is complete."
                % (len(faltaram), ", ".join(faltaram)))
        log("  Models: %s" % gb(tamanho_pasta(ctx["bundle"] / "modelos")))
    except (SemRede, FaltaModeloExigido):
        raise
    except Exception as e:
        if exigidos:
            raise FaltaModeloExigido("Could not prepare the required models: %s" % e) from e
        log("     No extra model was downloaded (%s: %s). The package "
            "still works: TotalSegmentator does the main segmentation."
            % (type(e).__name__, e))
    finally:
        fontes.close()
        if modelos_anterior is None:
            os.environ.pop("RADAI_MODELOS_DIR", None)
        else:
            os.environ["RADAI_MODELOS_DIR"] = modelos_anterior
        if oficina and enxutos != recibo_antes:
            _gravar_recibo_do_enxugar(oficina, enxutos)

def etapa_pesos(ctx):
    import radai_tasks
    alvo = tasks_do_perfil(ctx)
    try:
        custo = radai_tasks.custo_mb(list(alvo), base="__vazio__")
    except Exception:
        custo = 0
    titulo("4/%d · TotalSegmentator models (%d task(s), ~%.1f GB)"
           % (7 if ctx.get("instalar") else 8, len(alvo), custo / 1024.0))
    pesos = ctx["bundle"] / "ts_weights"
    pesos.mkdir(parents=True, exist_ok=True)
    for pasta in (pesos, ctx["bundle"] / "modelos"):
        limpar_sobras_do_enxugar(pasta)
    env = dict(os.environ, TOTALSEG_WEIGHTS_PATH=str(pesos))
    cache = ctx.get("cache") or Path(str(ctx["bundle"])).parent / "cache"
    oficina = ctx.get("destino")
    tasks_lib = [radai_tasks.nome_na_biblioteca(t) for t in alvo]
    log("  Tasks: %s" % ", ".join(alvo))


    try:
        extra = list(radai_tasks.datasets_do_pacote(list(alvo)))
    except Exception as e:
        raise RuntimeError(
            "could not check the crop models (%s). The package could be "
            "missing Dataset297/300/852, and an offline computer would "
            "stop the first time these tasks run." % e)
    opcoes_cache = {}
    if ctx.get("instalar"):
        import pesos_do_preparo
        ctx["cache_pesos"] = pesos_do_preparo.CacheDoPreparo(ctx)
        opcoes_cache["cache_local"] = ctx["cache_pesos"]
    falhas = baixar_pesos_ts(ctx["py"], tasks_lib, pesos, cache, extra=extra,
                             env=env, oficina=oficina, **opcoes_cache)
    alvo = garantir_base(alvo, pesos, ctx["py"], env, cache=cache,
                         oficina=oficina, **opcoes_cache)

    ainda = [n for n in radai_tasks.datasets_do_pacote(list(alvo))
             if n not in radai_tasks.baixados(str(pesos))]
    if ainda:
        motivos = "".join("\n     Dataset%d: %s" % (n, str(falhas[n])
                                                      .splitlines()[0][:160])
                          for n in ainda if n in falhas)
        raise RuntimeError(
            "models are missing after the download: %s. Do not package "
            "it: the target computer is offline and cannot download what "
            "is missing here.%s"
            % (", ".join("Dataset%d" % n for n in ainda), motivos))
    conferir_recorte_no_corpo(pesos)

    log("  %d tasks downloaded. Models: %s" % (len(alvo), gb(tamanho_pasta(pesos))))

    _ligar_caminho()
    import radai_models

    fora_por_escolha = sorted(set(ctx.get("modelos_omitidos", ())))

    if ctx.get('profile') == 'lung-rt':
        selecionados = modelos_do_perfil(ctx)
        baixar_modelos_do_registro(ctx, radai_models, fora_por_escolha,
                                  exigidos=selecionados, permitidos=selecionados)
    else:
        baixar_modelos_do_registro(ctx, radai_models, fora_por_escolha)





DISPENSAVEIS = ()

IDENT_DISPENSAVEL = {}


def dispensados(arquivo):
    try:
        if not arquivo.is_file():
            return []
        texto = arquivo.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    fora = []
    for linha in texto.split("\n"):
        if "[DISPENSADO]" not in linha:
            continue
        for nome in DISPENSAVEIS:
            if nome.lower() in linha.lower():
                fora.append(nome)
    return sorted(set(fora))


def _exigir_aceite_completo(arquivo):
    if not arquivo.is_file():
        return
    try:
        texto = arquivo.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as e:
        raise SystemExit("Could not read %s: %s" % (arquivo, e))
    recusadas = [l.strip() for l in texto.split("\n") if "[RECUSADA]" in l]
    if recusadas:
        raise SystemExit(
            "STOPPED: a license was DECLINED in %s.\n"
            "\n"
            "%s\n"
            "\n"
            "These components are REQUIRED: without them there is no "
            "program\n"
            "to build, and nothing is installed."
            % (arquivo, "\n".join("  " + r for r in recusadas[:8])))



if str(RAIZ / "build") not in sys.path:
    sys.path.insert(0, str(RAIZ / "build"))


def _texto_entrega(projeto, versao, produto=""):
    import carimbo


    carimbado = RAIZ / "entrega.txt"
    if carimbado.is_file() and not carimbo._raiz_do_git(RAIZ):
        texto = carimbado.read_text(encoding="utf-8-sig")
        campos = dict(linha.split("=", 1) for linha in texto.splitlines()
                      if "=" in linha and not linha.startswith("#"))
        if (campos.get("PROJETO") == projeto and campos.get("VERSAO") == versao
                and campos.get("PRODUTO", "") == produto and campos.get("BUILD")):
            return texto
    return carimbo.texto(projeto, versao, produto, raiz=RAIZ)


def gravar_impressao(b, versao):
    try:
        try:
            import requisitos as _req
        except ImportError:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import requisitos as _req
        _caminho, _d = _req.gravar(str(RAIZ), str(b), versao)
        log("  %s  (component fingerprint %s)" % (_req.ARQUIVO, _d["impressao"][:12]))
    except Exception as _e:
        raise RuntimeError("could not write the component list: %s" % _e)


def etapa_app(ctx):
    direto = bool(ctx.get("instalar"))
    titulo(("6/7" if direto else "5/8") + " · Application (program, libraries and tools)")
    if not direto:
        _montar_codigo(ctx)
        return

    destino = ctx["bundle"]
    with tempfile.TemporaryDirectory(dir=ctx["destino"], prefix="app-") as pasta:
        preparo = Path(pasta)
        novo = preparo / "novo"
        novo.mkdir()
        _montar_codigo(dict(ctx, bundle=novo, reutilizar_instalacao=destino))

        arquivos = [p.relative_to(novo) for p in sorted(novo.rglob("*")) if p.is_file()]
        validar_codigo_instalado(ctx["py"], novo)
        obsoletos = [Path("data", "ajuda-tasks", n) for n in _FIGURAS_ANTIGAS]
        _publicar_arquivos(novo, destino, arquivos, preparo / "anterior", obsoletos,
                            conferir=lambda: validar_codigo_instalado(ctx["py"], destino))


def _publicar_arquivos(origem, destino, arquivos, backup, obsoletos=(), conferir=None):
    """Instala cada arquivo por troca atômica e restaura os já trocados se houver falha."""
    import filecmp
    alterados = []
    try:
        for rel in list(arquivos) + list(obsoletos):
            alvo = destino / rel
            novo = origem / rel
            existe = alvo.is_file()
            if novo.is_file() and existe and filecmp.cmp(alvo, novo, shallow=False):
                continue
            if not existe and not novo.is_file():
                continue
            anterior = backup / rel
            if existe:
                anterior.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(alvo, anterior)
            if novo.is_file():
                alvo.parent.mkdir(parents=True, exist_ok=True)
                os.replace(novo, alvo)
            else:
                alvo.unlink()
            alterados.append((alvo, anterior if existe else None))
        if conferir:
            conferir()
    except BaseException:
        for alvo, anterior in reversed(alterados):
            if anterior is None:
                alvo.unlink(missing_ok=True)
            else:
                os.replace(anterior, alvo)
        raise


_FIGURAS_ANTIGAS = ("costelas-modelos.png", "costelas-complemento.png", "da-rocards.png", "pulmoes.png")


def _previas_publicadas(pasta):
    """Confere as imagens públicas dos seis esforços antes de distribuir a galeria."""
    _ligar_caminho()
    from radai_fast_config import ORIGEM_STUDY_PUBLICO, estudo_de_referencia, ler_study_fast

    pasta = Path(pasta)
    estudo = ler_study_fast(pasta)
    if estudo.get("version") not in (3, 4) or estudo.get("case_id") != "s0102":
        raise ValueError("The public gallery needs the six complete STUDYs of case "
                         "s0102.")
    fontes = json.loads((pasta.parent / "fast_preview_sources.json").read_text(encoding="utf-8-sig"))
    recibo = fontes.get("study_public", {})
    if not isinstance(recibo, dict):
        raise ValueError("The origin of the public STUDY images is missing.")
    for nome, esperado in dict(ORIGEM_STUDY_PUBLICO, version=estudo["version"]).items():
        if estudo.get(nome) != esperado or recibo.get(nome) != esperado:
            raise ValueError(f'The origin of the public images is different in the field {nome}.')
    if not estudo_de_referencia(pasta, fontes):
        raise ValueError("The demonstration does not have the credits needed by the "
                         "viewer.")
    arquivos = {"tc-study.json", *estudo.get("basePages", [])}
    for perfil in estudo["profiles"].values():
        arquivos.update(perfil["pages"])
    hashes = recibo.get("sha256")
    if not isinstance(hashes, dict) or arquivos != hashes.keys():
        raise ValueError("The STUDY page list in the public record does not match.")
    for nome in arquivos:
        arquivo = pasta / nome
        if arquivo.is_symlink() or sha256_de(arquivo) != hashes[nome]:
            raise ValueError(f"The public preview {nome} does not match the registered SHA-256.")
    return arquivos


def validar_codigo_instalado(py, pasta):
    modulos = ("radai_batch", "radai_prv_da", "radai_rotas", "radai_pos_filho",
               "radai_v9_motores", "radai_fontes_v9", "radai_pacote",
               "radai_nv_click", "radai_nv_click_worker", "radai_patient_view")
    script = """import importlib, sys
from pathlib import Path
raiz = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(raiz))
for nome in sys.argv[2:]:
    modulo = importlib.import_module(nome)
    if Path(modulo.__file__).resolve().parent != raiz:
        raise ImportError('Origem inesperada de ' + nome)
"""
    rodar([py, "-B", "-c", script, str(pasta), *modulos], "importação da fila, motores, editor e gravador")


def _montar_codigo(ctx):
    b = ctx["bundle"]
    obrigatorios = ["engine.py", "radai_watcher.py", "radai_rotas.py", "radai_pos_filho.py", "radai_geom.py", "radai_task_classes.json",
                    "RADIOTERAPIA_AI_LOCAL_SUITE.cmd"]
    sys.path.insert(0, str(RAIZ / "tools"))
    import _componentes
    origens = {}
    for pasta_app in _componentes.pastas_base("app", str(RAIZ)):
        for padrao in ("radai_*.py", "*.cmd", "radai_task_classes.json"):
            for p in Path(pasta_app).glob(padrao):
                if p.name in origens:
                    raise RuntimeError("app/%s exists in two projects: %s and %s"
                                       % (p.name, origens[p.name], p))
                origens[p.name] = p
    for nome in obrigatorios:
        if nome not in origens:
            for pasta_app in _componentes.pastas_base("app", str(RAIZ)):
                if (Path(pasta_app) / nome).is_file():
                    origens[nome] = Path(pasta_app) / nome
                    break
        if nome not in origens:
            raise RuntimeError("app/%s is missing" % nome)
    for nome in sorted(origens):
        shutil.copy2(str(origens[nome]), str(b / nome))
        log("  %s" % nome)

    dados = RAIZ / "app" / "data"
    if dados.is_dir():
        alvo_dados = b / "data"
        alvo_dados.mkdir(parents=True, exist_ok=True)
        referencias = sorted(dados.glob("*.json"))
        ajuda = dados / "ajuda-tasks"
        if not (ajuda / "fontes.json").is_file():
            raise RuntimeError("The task help needs the figure and attribution catalog.")
        recursos = referencias + sorted(p for pasta in (ajuda, dados / "novidades")
                                        for p in pasta.rglob("*") if p.is_file())
        import galeria_publica
        estacao = ctx.get("reutilizar_instalacao")
        candidatas = [Path(estacao) / "data" / "fast_previews"] if estacao else []
        candidatas.append(dados / "fast_previews")
        if not ctx.get("galeria_adiada"):
            galeria_publica.instalar(dados, alvo_dados / "fast_previews", candidatas,
                                     ctx.get("cache"), baixar, log)
        recursos += [dados / "roteiro-suite.js", dados / "roteiro-suite.css", dados / "puxar.js",
                     dados / "novidades-suite.js", dados / "novidades-suite.css"]
        recursos += [dados / ("guia-" + nome + ".webp")
                     for nome in ("avatar", "boas-vindas", "dicas", "atualizar")]
        for obsoleto in _FIGURAS_ANTIGAS:
            (alvo_dados / "ajuda-tasks" / obsoleto).unlink(missing_ok=True)
        recursos += [dados / "LICENCA-JHU-MICA.txt", dados / "LICENCA-MUSCLEMAP.txt"]
        for p in recursos:
            alvo = alvo_dados / p.relative_to(dados)
            alvo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(p), str(alvo))
        log("  data/  %d reference, help and license file(s)" % len(recursos))
        if not referencias:
            log("  ATTENTION: `app\\data\\` exists but has no .json, so the "
                "Provenance screen and the published performance will be "
                "empty")

    # GUARDA: a porta mora numa subpasta de app/; sem esta copia a estacao abre a porta sem script, arte e fonte.
    import importlib.util as _ilu
    _spec = _ilu.spec_from_file_location(
        "radai_porta_do_preparo", str(RAIZ / "app" / "radai_porta.py"))
    _rp = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_rp)
    alvo_porta = b / _rp.PASTA
    alvo_porta.mkdir(parents=True, exist_ok=True)
    for nome in sorted(_rp.ARQUIVOS):
        origem = RAIZ / "app" / _rp.PASTA / nome
        if not origem.is_file():
            raise RuntimeError("app/%s/%s is missing" % (_rp.PASTA, nome))
        shutil.copy2(str(origem), str(alvo_porta / nome))
    log("  %s/  %d entry file(s)" % (_rp.PASTA, len(_rp.ARQUIVOS)))

    # GUARDA: o PRV_DA executa o PRV LAD Coronary como script de app/prv_lad_coronary; sem esta cópia o traçado não sai na estação.
    alvo_prv = b / "prv_lad_coronary"
    alvo_prv.mkdir(parents=True, exist_ok=True)
    for nome in ("da_sulco.py", "canonico.py", "pericardio_ts.py", "LICENSE"):
        origem = RAIZ / "app" / "prv_lad_coronary" / nome
        if not origem.is_file():
            raise RuntimeError("app/prv_lad_coronary/%s is missing" % nome)
        shutil.copy2(str(origem), str(alvo_prv / nome))
    log("  prv_lad_coronary/  PRV_DA (PRV LAD Coronary, Apache-2.0)")
    import forge_fonte
    forge_fonte.copiar(b / "forge", RAIZ, log)

    lancadores = b / "launchers"
    lancadores.mkdir(parents=True, exist_ok=True)
    for p in sorted((RAIZ / "app" / "launchers").glob("*.cmd")):
        shutil.copy2(str(p), str(lancadores / p.name))
        log("  launchers/%s" % p.name)
    if not list(lancadores.glob("*.cmd")):
        raise RuntimeError(
            "app/launchers/ has no .cmd: INSTALL.ps1 needs "
            "launchers/start_watcher.cmd and would refuse the whole "
            "installation")
    ferramentas = b / "maintenance"
    ferramentas.mkdir(parents=True, exist_ok=True)
    for desinst in ("UNINSTALL.cmd", "UNINSTALL.ps1"):
        origem = RAIZ / "installer" / desinst
        if not origem.exists():
            raise RuntimeError("installer/%s is missing" % desinst)
        shutil.copy2(str(origem), str(ferramentas / desinst))
        log("  maintenance/%s" % desinst)

    origem_plugin = RAIZ / "packager" / "PLUGIN_INSTALL.ps1"
    if not origem_plugin.is_file():
        raise RuntimeError("packager/PLUGIN_INSTALL.ps1 is missing")
    shutil.copy2(str(origem_plugin), str(ferramentas / origem_plugin.name))
    shutil.copy2(RAIZ / "packager" / "TERMOS_SUITE.ps1", ferramentas / "TERMOS_SUITE.ps1")
    shutil.copy2(RAIZ / "build" / "consentimento_instalador.py", ferramentas / "consentimento_instalador.py")
    log("  maintenance/%s" % origem_plugin.name)

    if not ctx.get("instalar"):
        gravar_perfil(ctx)

    if ctx.get("instalar"):
        log("  The component list is written at the end, together with "
            "entrega.txt")
    else:
        gravar_impressao(b, ctx["versao"])

    icones = sorted(p for p in (RAIZ / "app").iterdir()
                    if p.suffix.lower() in (".ico", ".png", ".svg"))
    for origem in icones:
        shutil.copy2(str(origem), str(b / origem.name))
        log("  %s" % origem.name)
    if not any(p.suffix.lower() == ".ico" for p in icones):
        log("  WARNING: there is no .ico in app/, so the shortcuts will "
            "use the default icon")

    destino_tools = b / "tools"
    destino_tools.mkdir(exist_ok=True)
    coletores = ("Diagnostico-Local-Suite.ps1", "DIAGNOSTICO_LOCAL_SUITE.cmd")
    for p in [*sorted((RAIZ / "tools").glob("*.py")), *(RAIZ / "tools" / nome for nome in coletores)]:
        shutil.copy2(str(p), str(destino_tools / p.name))
        log("  tools/%s" % p.name)

    for nome in ("LICENSE", "NOTICE"):
        origem = RAIZ / nome
        if not origem.is_file():
            raise SystemExit(
                "STOPPED: %s is missing from the project root.\n"
                "Apache-2.0 requires the copyright notice and the NOTICE.\n"
                "Without it the package cannot be distributed." % nome)
        shutil.copy2(str(origem), str(b / nome))
        log("  %s  (required by Apache-2.0)" % nome)

    if not ctx.get("instalar"):
        _copiar_versao_publicada(ctx, b)


def _copiar_versao_publicada(ctx, b):
    versao_publicada = RAIZ / "VERSION.txt"
    if versao_publicada.is_file():
        linhas = versao_publicada.read_text(encoding="utf-8-sig").splitlines()
        campos = {}
        for linha in linhas:
            partes = linha.split(None, 1)
            if len(partes) == 2 and not linha.startswith("#"):
                campos[partes[0]] = partes[1]
        identidade = _texto_entrega(ctx["projeto"], ctx["versao"], ctx.get("produto") or ctx["projeto"])
        if (campos.get("VERSION") == ctx["versao"]
                and ("BUILD=" + campos.get("BUILD", "")) in identidade.splitlines()):
            shutil.copy2(versao_publicada, b / "VERSION.txt")


_PASTAS_DE_MODELO = ("nv_segment_ct", "cads_open", "cads_558", "cubero_hn", "hnlnl",
                     "nninteractive", "moose", "moose_ribs", "jhu_rectum", "musculos_ombro", "cranio_buti")


def conferir_resolucoes_ct_no_perfil(ctx):
    import radai_tasks
    pesos = ctx["bundle"] / "ts_weights"
    if "total_v3" in tasks_do_perfil(ctx) and radai_tasks.base_no_disco("CT", str(pesos)) == "total_v3":
        for mm in radai_tasks.DATASETS_RESOLUCAO_CT:
            radai_tasks.exigir_peso_resolucao_ct(mm, pesos)
    if any(t in radai_tasks.BASES_CT for t in tasks_do_perfil(ctx)):
        radai_tasks.exigir_peso_body_ultra(pesos)


def etapa_validar(ctx):
    direto = bool(ctx.get("instalar"))
    titulo("5/7 · Checking Python and the models" if direto else "6/8 · Checking the package")
    py = ctx["py"]
    script = "; ".join("__import__('%s')" % m for m in IMPORTS_OBRIGATORIOS)
    script += "; print('IMPORTS OK')"
    rodar([py, "-c", script], "validacao de imports")
    if not direto:
        validar_codigo_instalado(py, ctx["bundle"])

    pesos = ctx["bundle"] / "ts_weights"
    tam = tamanho_pasta(pesos)
    log("  Models: %s" % gb(tam))
    if tam < 1.5 * 1073741824:
        raise RuntimeError("the models have only %s, about 2 GB expected. Run step 4 "
                           "again." % gb(tam))
    conferir_recorte_no_corpo(pesos)
    conferir_resolucoes_ct_no_perfil(ctx)
    if direto:
        import radai_tasks
        tarefas = []
        for tarefa in tasks_do_perfil(ctx):
            modalidade = radai_tasks.modalidade_da_base(tarefa)
            if modalidade:
                tarefa = radai_tasks.base_no_disco(modalidade, str(pesos)) or tarefa
            tarefas.append(tarefa)
        faltam = sorted(set(radai_tasks.datasets_do_pacote(tarefas)) - radai_tasks.baixados(str(pesos)))
        if faltam:
            raise RuntimeError("Models of this profile are missing: %s. Use Install / "
                               "Update to finish the downloads."
                               % ", ".join("Dataset%d" % n for n in faltam))
    conferir_modelos_exigidos(ctx["bundle"], exigidos=modelos_do_perfil(ctx))

    env = dict(os.environ, TOTALSEG_WEIGHTS_PATH=str(pesos))
    rodar([py, "-m", "totalsegmentator.bin.TotalSegmentator", "--help"],
          "TotalSegmentator --help", env=env)

    conviver = ("import nnunetv2, totalsegmentator; "
                "from nnunetv2.inference.predict_from_raw_data import "
                "nnUNetPredictor; "
                "from nnunetv2.utilities.file_path_utilities import "
                "get_output_folder; "
                "print('nnunetv2', getattr(nnunetv2, '__version__', '?')); "
                "print('CONVIVEM OK')")
    rodar([py, "-c", conviver], "TotalSegmentator e nnunetv2 no mesmo Python")

    cuda_script = ("import torch; print('torch', torch.__version__); "
                   "print('cuda_compilada', torch.version.cuda); "
                   "print('cuda_disponivel', torch.cuda.is_available())")
    rodar([py, "-c", cuda_script], "checagem do torch")
    log("  NOTE: 'cuda_disponivel False' is EXPECTED here if this "
        "computer has no")
    log("  NVIDIA card. What matters is that 'cuda_compilada' "
        "matches the driver of")
    log("  the computer where the app will run (run nvidia-smi "
        "there).")
    if direto:
        ctx["pesos_validados"] = True
    else:
        log("  Total size: %s" % gb(tamanho_pasta(ctx["bundle"])))


_NOMES_SUSPEITOS = ("chave", "key", "token", "secret", "senha", "password",
                    "credential", "credencial", ".pem", ".pfx", "id_rsa")

_CONTEUDO_SUSPEITO = (
    (re.compile(r"nvapi-[A-Za-z0-9_\-]{20,}"), "chave da NVIDIA"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"), "chave da OpenAI"),
    (re.compile(r"\bghp_[A-Za-z0-9]{20,}"), "token do GitHub"),
    (re.compile(r"\baca_[A-Za-z0-9_\-]{8,}"), "licenca academica"),
    (re.compile(r"\bAKIA[A-Z0-9]{16}\b"), "chave da AWS"),
    (re.compile(r"\bAIza[A-Za-z0-9_\-]{30,}"), "chave do Google"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "chave privada PEM"),
)

_FORA_DA_VARREDURA = ("site-packages", "python\\lib", "python/lib",
                      "ts_weights", "__pycache__", ".git")


def parece_credencial(caminho, teto_bytes=64 * 1024):
    nome = os.path.basename(caminho)
    if any(s in nome.lower() for s in _NOMES_SUSPEITOS):
        return "nome suspeito"
    try:
        if os.path.getsize(caminho) > teto_bytes:
            return ""
        with open(caminho, "rb") as f:
            bruto = f.read()
    except OSError:
        return ""
    if b"\x00" in bruto:
        return ""
    txt = bruto.decode("utf-8", "ignore")
    for padrao, rotulo in _CONTEUDO_SUSPEITO:
        achado = padrao.search(txt)
        if achado:
            return "%s (%s...)" % (rotulo, achado.group(0)[:12])
    return ""


def achar_credenciais(raiz, teto_bytes=64 * 1024):
    fora = []
    for base, dirs, arqs in os.walk(str(raiz)):
        baixo = base.lower()
        if any(x in baixo for x in _FORA_DA_VARREDURA):
            dirs[:] = []
            continue
        for nome in arqs:
            caminho = os.path.join(base, nome)
            motivo = parece_credencial(caminho, teto_bytes)
            if motivo:
                fora.append("%s  (%s)" % (os.path.relpath(caminho, str(raiz)), motivo))
    return sorted(fora)


def _escrever_manifesto(ctx, pasta=None):
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import artefatos
    except Exception as e:
        log("  WARNING: could not load artefatos.py (%s), so the "
            "manifest will not list the known checksums" % e)
        artefatos = None

    linhas = []
    linhas.append("MANIFESTO DO PACOTE")
    linhas.append("=" * 78)
    linhas.append("")
    linhas.append("Este arquivo responde: QUAL VERSAO DE CADA COMPONENTE ESTA")
    linhas.append("INSTALADA NESTA ESTACAO. Guarde-o junto da documentacao do")
    linhas.append("servico -- ele atende ao registro de validacao exigido pela")
    linhas.append("RDC ANVISA 657/2022, cuja retencao e de DEZ ANOS apos o")
    linhas.append("descarte do software.")
    linhas.append("")
    linhas.append("Projeto ....: %s" % ctx["projeto"])
    linhas.append("Versao .....: %s" % ctx["versao"])
    linhas.append("Preparado em: %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    if not ctx.get("manifesto_distribuivel"):
        linhas.append("Maquina ....: %s" % os.environ.get("COMPUTERNAME", "?"))
        linhas.append("Usuario ....: %s" % os.environ.get("USERNAME", "?"))
    linhas.append("Runtime ....: Python %s embeddable" % PY_VERSAO)
    linhas.append("Aceleracao .: %s" % ("CPU" if ctx["so_cpu"] else ctx["cuda"]))
    linhas.append("")

    if artefatos:
        linhas.append("-" * 78)
        linhas.append("VERSOES FIXADAS")
        linhas.append("-" * 78)
        linhas.append("")
        for k in sorted(artefatos.VERSOES):
            linhas.append("  %-20s %s" % (k, artefatos.VERSOES[k]))
        linhas.append("")
        linhas.append("  Versao fixada, nunca 'a mais recente'. A tabela acima")
        linhas.append("  e a fonte: ela sai de build/artefatos.py, que e o mesmo")
        linhas.append("  arquivo que o instalador confere por SHA-256.")
        linhas.append("")
        linhas.append("-" * 78)
        linhas.append("LICENCAS")
        linhas.append("-" * 78)
        linhas.append("")
        linhas.append("  Catalogo de componentes e fontes: data/licencas_suite.json")
        linhas.append("  Finalidade da suite: nenhuma finalidade medica atribuida pelo autor. Nao e dispositivo medico.")
        for lic in artefatos.LICENCAS:
            marca = {True: "  [RESTRITIVA] ", False: "  [permissiva] ",
                     None: "  [não especificada] "}[lic["restritiva"]]
            linhas.append(marca + lic["componente"] + "  " + lic["licenca"])
            linhas.append("        origem: " + lic["origem"])
        linhas.append("")

    linhas.append("-" * 78)
    linhas.append("ARQUIVOS, COM SOMA DE VERIFICACAO")
    linhas.append("-" * 78)
    linhas.append("")
    linhas.append("%-70s  %-18s  %13s  %s"
                  % ("arquivo", "componente", "bytes", "sha256"))
    linhas.append("")
    achados = ausentes = 0
    _enx = _ler_recibo_do_enxugar(ctx["destino"])
    if artefatos:
        base = ctx["bundle"]
        for chave in sorted(artefatos.ARTEFATOS):
            if chave.split("/", 1)[0] in ctx.get("modelos_omitidos", ()):
                continue
            if chave.startswith("cache/"):
                caminho = ctx["cache"] / chave.split("/", 1)[1]
            elif chave.split("/", 1)[0] in _PASTAS_DE_MODELO:
                caminho = base / "modelos" / chave.split("/", 1)[0] / chave.split("/", 1)[1]
            else:
                caminho = base / "ts_weights" / chave.split("/", 1)[1]
            if not os.path.isfile(str(caminho)):
                ausentes += 1
                opc = artefatos.ARTEFATOS[chave].get("opcional")
                linhas.append("%-70s  %s" % (chave,
                              "AUSENTE (opcional, recusado)" if opc else "AUSENTE"))
                continue
            achados += 1
            _rel = chave.split("/", 1)[1] if chave.startswith("ts/") else "modelos/" + chave
            if _rel in _enx:
                linhas.append(_linha_do_enxuto(artefatos, chave, caminho,
                                               _enx[_rel]))
            else:
                linhas.append(artefatos.linha_manifesto(chave, str(caminho),
                                                        _soma_do_limpo(chave)))
    linhas.append("")
    linhas.append("  %d arquivo(s) presente(s), %d ausente(s)." % (achados, ausentes))
    linhas.append("")
    linhas.append("  As somas acima foram COMPUTADAS DESTES ARQUIVOS, agora,")
    linhas.append("  e cada linha diz se ela confere com a tabela. Arquivo sem")
    linhas.append("  soma na tabela aparece como NAO CONFERIDO -- ele existe,")
    linhas.append("  e ninguem provou que e o que devia ser.")
    linhas.append("")
    linhas.append("  PESOS DO TOTALSEGMENTATOR: o preparador os baixa ele")
    linhas.append("  mesmo (as URLs saem da tabela da propria")
    linhas.append("  biblioteca) e confere cada zip ANTES de extrair:")
    linhas.append("  tamanho exato publicado pelo GitHub, SHA-256 quando o")
    linhas.append("  GitHub publica um (nem todos tem), e o CRC de cada")
    linhas.append("  membro do zip. A tabela acima (checkpoints) cobre so")
    linhas.append("  parte deles; a conferencia no download esta abaixo.")
    linhas.append("")
    _reg = _ler_registro_dos_pesos(ctx["destino"])
    if _reg:
        linhas.append("  ZIPS DE PESO CONFERIDOS NO DOWNLOAD (%d):" % len(_reg))
        for _z in sorted(_reg):
            _v = _reg[_z] or {}
            linhas.append("  %s" % _z)
            linhas.append("      bytes %s   baixado em %s"
                          % (_v.get("bytes", "?"), _v.get("quando", "?")))
            linhas.append("      sha256     %s" % (_v.get("sha256") or "?"))
            linhas.append("      %s" % (_v.get("veredito") or "?"))
        try:
            _no_disco = sorted(d for d in os.listdir(str(ctx["bundle"]
                                                         / "ts_weights"))
                               if re.match(r"Dataset\d+_", d))
        except OSError:
            _no_disco = []
        _sem = [d for d in _no_disco if (d + ".zip") not in _reg]
        if _sem:
            linhas.append("")
            linhas.append("  NO PACOTE SEM CONFERENCIA NESTA MONTAGEM (%d) --"
                          % len(_sem))
            linhas.append("  ja estavam no disco antes do recibo existir:")
            for d in _sem:
                linhas.append("    %s" % d)
    else:
        linhas.append("  (nenhum zip de peso passou pela conferencia NESTA")
        linhas.append("   montagem: os pesos ja estavam no disco, de um")
        linhas.append("   preparo anterior. Eles NAO foram conferidos aqui.)")
    linhas.append("")
    linhas.append("  CHECKPOINTS SEM O ESTADO DO OTIMIZADOR (%d):" % len(_enx))
    linhas.append("  O estado do otimizador (optimizer_state; no nnU-Net v1,")
    linhas.append("  optimizer_state_dict) so serve para continuar o treino.")
    linhas.append("  O preparo o tira de cada checkpoint do nnU-Net (os do")
    linhas.append("  TotalSegmentator e os que o registro de modelos declara)")
    linhas.append("  logo depois do download conferido, regrava o")
    linhas.append("  arquivo com um aviso de modificacao dentro dele e confere")
    linhas.append("  que os pesos da rede e as demais entradas sao identicos")
    linhas.append("  byte a byte ao original. Peso que ja estava no disco nao")
    linhas.append("  e reescrito.")
    for _r in sorted(_enx):
        _v = _enx[_r] or {}
        linhas.append("  %s" % _r)
        linhas.append("      bytes %s -> %s   em %s"
                      % (_v.get("bytes_antes", "?"), _v.get("bytes_depois", "?"),
                         _v.get("quando", "?")))
        linhas.append("      sha256 antes  %s" % (_v.get("sha256_antes") or "?"))
        linhas.append("      sha256 depois %s" % (_v.get("sha256_depois") or "?"))
        linhas.append("      rede: %s tensores identicos byte a byte (digest %s)"
                      % (_v.get("tensores", "?"), _v.get("digest_rede") or "?"))
    linhas.append("")
    linhas.append("  Os do NV-Segment-CT conferem o sha256 NO DOWNLOAD")
    linhas.append("  (`radai_models.baixar`, campo `sha256` do registro), e")
    linhas.append("  nao so o tamanho em bytes: tamanho pega truncamento, nao")
    linhas.append("  troca.")
    linhas.append("")

    alvo = Path(str(pasta or ctx["destino"])) / "MANIFESTO.txt"
    alvo.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    log("  MANIFESTO.txt: %d file(s) listed" % achados)
    return alvo


def _soma_do_limpo(chave):
    """Soma do mesmo peso sem o estado do otimizador, como a lista do pacote o leva."""
    import bundle_portatil
    rel = "ts_weights/" + chave[3:] if chave.startswith("ts/") else "modelos/" + chave
    return bundle_portatil.limpos().get(rel, "")


def _linha_do_enxuto(artefatos, chave, caminho, reg):
    a = artefatos.ARTEFATOS.get(chave) or {}
    esperado = a.get("sha256") or ""
    antes = reg.get("sha256_antes") or ""
    veredito = ""
    try:
        agora = sha256_de(caminho)
    except OSError as e:
        agora, veredito = "", "NAO FOI POSSIVEL SOMAR (%s)" % str(e)[:60]
    if not agora:
        veredito = veredito or "NAO FOI POSSIVEL SOMAR"
    elif agora != reg.get("sha256_depois") and agora in (esperado, _soma_do_limpo(chave)):
        # GUARDA: o recibo é de uma montagem anterior; o peso trocado depois por outro conhecido continua conferido.
        return artefatos.linha_manifesto(chave, str(caminho), _soma_do_limpo(chave))
    elif agora != reg.get("sha256_depois"):
        veredito = ("NAO CONFERE com o recibo do preparo: o arquivo mudou "
                    "depois de enxugado")
    elif esperado and antes == esperado:
        veredito = ("sem o estado do otimizador: a soma de ANTES confere com "
                    "a tabela, e os pesos da rede sao identicos byte a byte")
    elif esperado:
        veredito = ("sem o estado do otimizador: a soma de ANTES NAO CONFERE "
                    "com a tabela, que esperava %s" % esperado)
    else:
        veredito = "sem o estado do otimizador; SEM SOMA NA TABELA"
    return ("  %s\n      componente %-20s bytes %s (antes %s)\n"
            "      sha256     %s\n      sha256 antes %s\n      %s"
            % (chave, a.get("componente", "?"), reg.get("bytes_depois", "?"),
               reg.get("bytes_antes", "?"), agora or "?", antes or "?",
               veredito))


def _avulsos_do_pacote(ctx):
    inst = RAIZ / "installer"
    leia = ctx["destino"] / "LEIA-ME.txt"
    aviso = "LOCAL SUITE | NAO E DISPOSITIVO MEDICO\n\n"
    leia.write_text(
        aviso + LEIA_ME % {"projeto": ctx["projeto"], "versao": ctx["versao"],
                   "quando": datetime.now().strftime("%d/%m/%Y %H:%M"),
                   "cuda": "CPU" if ctx["so_cpu"] else ctx["cuda"]},
        encoding="utf-8")

    texto = _texto_entrega(ctx["projeto"], ctx["versao"],
                           ctx.get("produto") or ctx["projeto"])
    if aviso:
        texto = texto.rstrip() + "\nFINALIDADE=ENSINO_PESQUISA\n"
    try:
        import carimbo as _car
        _aviso_sujo = _car.aviso_de_arvore_suja(texto)
    except Exception:
        _aviso_sujo = ""
    if _aviso_sujo:
        log("  " + _aviso_sujo)
    ent = ctx["destino"] / "entrega.txt"
    ent.write_text(texto, encoding="utf-8")

    (ctx["bundle"] / "entrega.txt").write_text(texto, encoding="utf-8")

    manifesto = _escrever_manifesto(ctx)
    if ctx.get("profile") != "lung-rt":
        import radai_pacote
        requisitos_pacote = json.loads((ctx["bundle"] / "_requisitos.json").read_text(encoding="utf-8-sig"))
        radai_pacote.gravar(ctx["bundle"], ctx["versao"], requisitos_pacote)

    prep = RAIZ / "packager"
    opcionais = [("languages.ps1", prep / "languages.ps1"),
                 ("languages.json", prep / "languages.json")]

    idioma = str(ctx.get("idioma") or "").strip()
    if not idioma:
        c = Path(ctx["preparo"]) / "idioma.txt" if ctx.get("preparo") else None
        if c is not None and c.is_file():
            try:
                idioma = c.read_text(encoding="utf-8-sig").strip()
            except OSError:
                idioma = ""
    if not idioma:
        idioma = "pt-BR"

    try:
        import json as _json
        _d = _json.loads((prep / "languages.json").read_text(encoding="utf-8"))
        _cods = list(_d.get("codigos") or [])
        if _cods and idioma not in _cods:
            raise SystemExit(
                "language %r is not in the dictionary. Available: %s"
                % (idioma, ", ".join(_cods)))
    except SystemExit:
        raise
    except Exception:
        pass

    alvo_id = Path(str(ctx.get("destino") or ctx["bundle"].parent)) / "idioma.txt"
    try:
        alvo_id.write_text(idioma, encoding="utf-8")
        opcionais.append(("idioma.txt", alvo_id))
        (ctx["bundle"] / "idioma.txt").write_text(idioma, encoding="utf-8")
        log("Package language: %s (used by the installer AND by the app)" % idioma)
    except OSError as e:
        log("could not write idioma.txt (%s), so the installer will open "
            "in Portuguese" % e)

    pares = [("INSTALL.cmd", inst / "INSTALL.cmd"),
             ("INSTALL.ps1", inst / "INSTALL.ps1"),
             ("entrega.txt", ent),
             ("MANIFESTO.txt", manifesto),
             ("LEIA-ME.txt", leia)]

    pares.append(("LICENCAS_DO_PACOTE.txt", RAIZ / "NOTICE"))
    faltando = [r for r, o in pares if not o.exists()]
    if faltando:
        raise SystemExit(
            "STOPPED: installation files are missing: %s\n"
            "Without them the .zip cannot be installed." % ", ".join(faltando))
    pares.extend([(r, o) for r, o in opcionais if o.exists()])
    return pares


def _privativo_da_estacao(partes):
    # GUARDA: estação instalada antes da retirada do modelo não comercial ainda pode ter modelos/rocards; nunca entra num pacote.
    norm = tuple(parte.casefold() for parte in partes)
    return norm[:1] in (("registro",), ("plugins",)) or norm[:2] == ("modelos", "rocards")


def _peso_sem_uso(partes):
    """A rede menor do TotalSegmentator e os checkpoints que o registro marca: o app não os abre."""
    import radai_models
    import radai_tasks
    if partes[0] == "modelos" and len(partes) > 2:
        return "/".join(partes[2:]) in radai_models.MODELOS.get(partes[1], {}).get("sem_uso", ())
    return partes[0] == "ts_weights" and any(radai_tasks.PLANO_MENOR in p for p in partes)


def _arquivos_do_bundle(raiz, omitidos=()):
    from empacotar_instalador import ARQUIVOS_DA_ESTACAO
    ajuda = RAIZ / "app" / "data" / "ajuda-tasks"
    ajuda_publicada = {p.relative_to(ajuda) for p in ajuda.rglob("*") if p.is_file()}
    previas = _previas_publicadas(raiz / "data" / "fast_previews")
    if previas:
        indice = raiz / "data" / "fast_preview_sources.json"
        if (not indice.is_file() or indice.is_symlink()
                or sha256_de(indice) != sha256_de(ajuda.parent / indice.name)):
            raise ValueError("The origin record of the public gallery is missing or "
                             "incorrect.")
        for nome in previas:
            if not (indice.parent / "fast_previews" / nome).is_file():
                raise ValueError(f"The public gallery is incomplete: {nome}.")
    for p in sorted(raiz.rglob("*")):
        partes = p.relative_to(raiz).parts
        normalizadas = tuple(v.casefold() for v in partes)
        if _privativo_da_estacao(partes):
            continue
        if "ajudas-locais" in normalizadas:
            continue
        if partes[:2] == ("data", "ajuda-tasks") and Path(*partes[2:]) not in ajuda_publicada:
            continue
        if "fast_previews" in normalizadas:
            if len(partes) != 3 or partes[:2] != ("data", "fast_previews") or partes[2] not in previas:
                continue

        if len(partes) > 1 and partes[0] == "modelos" and partes[1] in omitidos:
            continue
        if (p.is_file() and p.name.lower() not in ARQUIVOS_DA_ESTACAO
                and not _SOBRA_DO_ENXUGAR.fullmatch(p.name)
                and not p.name.lower().startswith("licencas_aceitas")
                and "__pycache__" not in p.parts and p.suffix.lower() not in (".pyc", ".pyo")
                and not _peso_aposentado(p.relative_to(raiz)) and not _peso_sem_uso(partes)):
            yield p


def etapa_empacotar(ctx):
    import consentimento_instalador
    ctx["modelos_omitidos"] = consentimento_instalador.exigir(ctx.get("profile") or "full")
    projeto, versao = ctx["projeto"], ctx["versao"]
    produto = ctx.get("produto") or projeto
    titulo("7/8 · Packaging %s_BUNDLE_v%s.zip (NOT compressed)"
           % (produto, versao))
    finalidade = "_PESQUISA" if ctx.get("finalidade") == "pesquisa" else ""
    alvo = ctx["saida"] / ("%s_BUNDLE%s_v%s.zip" % (produto, finalidade, versao))
    parcial = alvo.with_name(alvo.name + ".parcial")
    t0 = time.time()
    n = [0]

    achados = achar_credenciais(ctx["bundle"])
    if achados:
        for c in achados:
            log("  CREDENTIAL: %s" % c)
        raise SystemExit(
            "STOPPED before packaging: a credential was found (above).\n"
            "A credential on a USB drive cannot be taken back. Remove "
            "the files and run\n"
            "this step again.")
    log("  Search for credentials: none found")

    conferir_recorte_no_corpo(ctx["bundle"] / "ts_weights")
    conferir_resolucoes_ct_no_perfil(ctx)
    conferir_modelos_exigidos(ctx["bundle"], exigidos=modelos_do_perfil(ctx))

    try:
        levadas, achados = escrever_recibo_medido(ctx["bundle"], set(ctx.get("modelos_omitidos", ())))
        log("  Record: %d task(s) with complete models in the package" % len(levadas))
        log("  Record: %d model(s) with files in the package" % len(achados))
        _faltam = [t for t in tasks_do_perfil(ctx) if t not in set(levadas)]
        if _faltam:
            log("  ATTENTION: the complete package was built WITHOUT the "
                "full models of: %s"
                % ", ".join(_faltam))
    except Exception as e:
        log("  Could not measure what the package contains (%s)" % e)

    avulsos = _avulsos_do_pacote(ctx)
    for rotulo, origem in avulsos:
        if origem is None:
            continue
        motivo = parece_credencial(str(origem))
        if motivo:
            raise SystemExit(
                "STOPPED before packaging: %s looks like a credential (%s).\n"
                "A credential on a USB drive cannot be taken back." % (origem, motivo))

    ctx["saida"].mkdir(parents=True, exist_ok=True)
    total = sum(1 for _ in ctx["bundle"].rglob("*") if _.is_file())
    log("  %d files to package" % total)

    with zipfile.ZipFile(str(parcial), "w", compression=zipfile.ZIP_STORED,
                         allowZip64=True) as z:
        for rotulo, origem in avulsos:
            if origem is None:
                continue
            z.write(str(origem), rotulo)
            log("  + %s" % rotulo)
        raiz = ctx["bundle"]
        for p in _arquivos_do_bundle(raiz, ctx.get("modelos_omitidos", ())):
            z.write(str(p), "%s/%s" % (projeto, p.relative_to(raiz).as_posix()))
            n[0] += 1
            if n[0] % 2000 == 0:
                log("    ... %d of %d files" % (n[0], total))

    os.replace(parcial, alvo)
    tam = alvo.stat().st_size
    log("  %s  (%s, %d files, %ds)" % (alvo.name, gb(tam), n[0], int(time.time() - t0)))
    ctx["pacote"] = alvo


LEIA_ME = """================================================================
 %(projeto)s  v%(versao)s  -  Dr. Henrique Braga
================================================================
Este .zip e autocontido. A estacao NAO precisa de internet, nem de
administrador, nem de Python instalado: o runtime vem aqui dentro.

 1. Copie o .zip para o disco LOCAL da estacao (C:\\...).
    Instalar direto do pendrive ou da rede e muito lento.

 2. Botao direito no .zip  ->  "Extrair tudo..."
    EXTRAIA ANTES DE INSTALAR. Dar dois cliques no INSTALL.cmd de
    dentro do zip nao funciona: o Windows extrai so aquele arquivo
    para uma pasta temporaria e o programa nao vem junto.

 3. Dois cliques em  INSTALL.cmd
    Instala em  C:\\RADIOTERAPIA_AI\\%(projeto)s
    Se ja houver uma versao instalada, ele PRESERVA o que voce
    configurou, incluindo protocolos, nomes de estruturas e calibracao.
    Revise os termos de cada ferramenta nesta estacao. O instalador
    pede nome, e-mail e instituicao de quem instala. Esses dados ficam
    na estacao, e o instalador nao envia nada.
    Ele cria o atalho e registra a versao em
    C:\\RADIOTERAPIA_AI\\_instalados.json.
    Sem tela, informe na linha de comando:
    INSTALL.ps1 -Nome "..." -Email "..." -Instituicao "..."

 4. Abra a suite pelo atalho, e em Configuracoes ->
    Diagnosticos e Registros, clique em Diagnosticar: tem de dar
    0 faltando.

 5. Abra pelo atalho "Local Suite" na area de
    trabalho. O painel sobe em  http://127.0.0.1:8777/  (o motor
    roda sem janela; para fechar, FECHAR APP no painel).
    Na primeira vez ele pede o aceite e, logo depois, a pasta
    favorita, que e opcional. No ContourLab, abra o cartao
    Vigia & Ronda Automatica para escolher as pastas que o turno vai
    varrer. Os aneis saem no padrao Eclipse / Monaco;
    para Xio / Focal, Configuracoes, Geral.

================================================================
 CONTEUDO DO .ZIP
================================================================
 INSTALL.cmd        o duplo clique
 INSTALL.ps1        o trabalho do instalador
 entrega.txt         projeto e versao
 LEIA-ME.txt         este arquivo
 %(projeto)s\\   o programa: runtime Python, bibliotecas,
                     pesos dos modelos e a aplicacao

 Montado em %(quando)s  ·  torch %(cuda)s

================================================================
 SEGURANCA
================================================================
 As estruturas entram no TPS como SUGESTAO NAO APROVADA, com o
 sufixo _ai no nome. Revisao e aprovacao continuam sendo ato
 medico, dentro do TPS. Nada e aprovado automaticamente.

 Nenhuma imagem e enviada para fora: os modelos rodam nesta
 maquina, a partir dos pesos que vieram neste pacote.
================================================================
"""


def _peso_aposentado(caminho):
    return any(p.casefold().startswith("dataset258_") for p in Path(caminho).parts)


def etapa_distribuir(ctx):
    titulo("8/8 · Checking the package")
    pacote = ctx.get("pacote")
    if pacote is None:
        pacote = ctx["saida"] / ("%s_BUNDLE_v%s.zip"
                                 % (ctx.get("produto") or ctx["projeto"],
                                    ctx["versao"]))
    if not pacote.exists():
        raise SystemExit("STOPPED: %s was not found.\n"
                         "       Run step 7 (packaging) first." % pacote)

    projeto = ctx["projeto"]
    with zipfile.ZipFile(str(pacote)) as z:
        nomes = z.namelist()
        if any(_privativo_da_estacao(nome.replace(chr(92), "/").split("/")[1:]) for nome in nomes):
            raise SystemExit("The package contains private plugin files or records from "
                             "another computer. Run the packaging step again.")
        if any(_peso_aposentado(nome) for nome in nomes):
            raise SystemExit("The package contains a discontinued model. Run the "
                             "packaging step again.")
        ruins = z.testzip()
        if ruins is not None:
            raise SystemExit("STOPPED: the .zip is damaged at %s" % ruins)

        faltando = [n for n in ("INSTALL.cmd", "INSTALL.ps1", "entrega.txt",
                                "LEIA-ME.txt") if n not in nomes]
        if faltando:
            raise SystemExit("STOPPED: missing from the .zip: %s" % ", ".join(faltando))
        log("  Installation files: all 4 are there")

        essenciais = ["python/python.exe", "radai_watcher.py", "engine.py",
                      "radai_geom.py",
                      "RADIOTERAPIA_AI_LOCAL_SUITE.cmd",
                      "launchers/start_watcher.cmd",
                      "launchers/open_browser.cmd",
                      "maintenance/UNINSTALL.cmd"]
        faltando = [e for e in essenciais
                    if ("%s/%s" % (projeto, e)) not in nomes]
        if faltando:
            raise SystemExit("STOPPED: missing from the .zip: %s" % ", ".join(faltando))
        if not any(n.startswith("%s/ts_weights/" % projeto) for n in nomes):
            raise SystemExit("STOPPED: the .zip has no ts_weights. Without the models it "
                             "cannot segment.")
        log("  Program: Python, modules and models are there")

        suspeitos = []
        for nome in nomes:
            base = nome.rsplit("/", 1)[-1]
            if any(s in base.lower() for s in _NOMES_SUSPEITOS):
                if any(x in nome.lower() for x in _FORA_DA_VARREDURA):
                    continue
                suspeitos.append("%s  (nome suspeito)" % nome)
        if suspeitos:
            for s in suspeitos:
                log("  CREDENTIAL: %s" % s)
            raise SystemExit(
                "STOPPED: a file that looks like a credential is INSIDE the "
                ".zip.\n"
                "A credential on a USB drive cannot be taken back.")
        log("  Search inside the .zip: no credential found")

    tam = pacote.stat().st_size
    log("")
    log("  READY. One single file to take on a USB drive:")
    log("  %s" % para_o_log(pacote, ctx))
    log("     %s  (%s, %d bytes)" % (pacote.name, gb(tam), tam))
    log("")
    log("  On the other computer: extract the .zip and double-click "
        "INSTALL.cmd.")


ETAPAS = [("runtime", etapa_runtime), ("pip", etapa_pip), ("libs", etapa_libs),
          ("pesos", etapa_pesos), ("app", etapa_app), ("validar", etapa_validar),
          ("empacotar", etapa_empacotar), ("distribuir", etapa_distribuir)]


OFICINA_NO_LUGAR = "_instalacao"
MARCA_DO_MOTOR = "_motor_comecou.txt"
NOMES_DO_PREPARO_NA_PASTA = ("LICENCAS_ACEITAS.txt", "idioma.txt",
                             "preparar_log.txt", OFICINA_NO_LUGAR)


PREPARO_ANTIGO = "preparo"


def marca_de_instalacao(pasta):
    p = Path(str(pasta))
    return (p / "radai_watcher.py").is_file() and (p / "entrega.txt").is_file()


def marca_de_instalacao_antiga(pasta):
    # GUARDA: a mesma dupla de MarcaDeInstalacaoAntiga no prepare.ps1; so o --instalar inteiro a aceita.
    p = Path(str(pasta))
    return marca_de_instalacao(p) or ((p / "radai_watcher.py").is_file()
                                      and (p / "python" / "python.exe").is_file())


def sobra_do_preparo_antigo(pasta):
    p = Path(str(pasta))
    if p.name.lower() != PREPARO_ANTIGO or not p.is_dir():
        return False
    if (p / "_montagem").is_dir() or (p / "_instalados.json").is_file():
        return True
    try:
        return any(marca_de_instalacao(s) for s in p.iterdir() if s.is_dir())
    except OSError:
        return False


def conferir_pasta_de_instalacao(destino):
    try:
        alvo = Path(str(destino)).resolve()
    except Exception as e:
        return "the path cannot be resolved (%s)" % e
    if not str(destino).strip():
        return "no folder was given"
    if alvo == Path(alvo.anchor):
        return "%s is the root of a drive: choose a folder inside it" % alvo
    try:
        _ligar_caminho()
        import radai_archive
        sinc, motivo = radai_archive.em_pasta_sincronizada(str(alvo))
        if sinc:
            return ("%s is synchronized with the cloud (%s): the program and "
                    "the models cannot be stored there" % (alvo, motivo))
    except Exception:
        pass
    if not alvo.exists():
        return u""
    if not alvo.is_dir():
        return "%s exists and is not a folder" % alvo
    # GUARDA: so a oficina que o MOTOR marcou prova tentativa nossa; a vazia o preparador cria antes de chamar o motor.
    if marca_de_instalacao_antiga(alvo) or (alvo / OFICINA_NO_LUGAR / MARCA_DO_MOTOR).is_file():
        return u""
    try:
        estranhos = sorted(n for n in os.listdir(str(alvo))
                           if n not in NOMES_DO_PREPARO_NA_PASTA
                           and not sobra_do_preparo_antigo(alvo / n))
    except OSError as e:
        return "could not list %s (%s)" % (alvo, e)
    if estranhos:
        return ("%s already has %d item(s) that do not belong to this "
                "installation (%s). Choose an empty folder, a new one, or the "
                "folder of an existing installation." % (alvo, len(estranhos),
                                            u", ".join(estranhos[:4])))
    return u""


def etapa_finalizar_no_lugar(ctx):
    titulo("7/7 · Finishing the installation")
    b = ctx["bundle"]
    if not ctx.get("pesos_validados"):
        conferir_recorte_no_corpo(b / "ts_weights")
        conferir_modelos_exigidos(b, exigidos=modelos_do_perfil(ctx))
    idioma = str(ctx.get("idioma") or "").strip()
    if not idioma:
        try:
            idioma = (b / "idioma.txt").read_text(encoding="utf-8-sig").strip()
        except OSError:
            idioma = u""
    idioma = idioma or u"pt-BR"
    with tempfile.TemporaryDirectory(dir=ctx["destino"], prefix="identidade-") as temporario:
        pasta = Path(temporario)
        novo = pasta / "novo"
        novo.mkdir()
        _gravar_selecao_modelos(ctx, novo)
        levadas, achados = escrever_recibo_medido(b, ctx.get("modelos_omitidos", ()), destino_recibo=novo)
        log("  Record: %d tasks and %d models installed." % (len(levadas), len(achados)))
        _escrever_manifesto(ctx, novo)
        gravar_perfil(dict(ctx, bundle=novo))
        gravar_impressao(novo, ctx["versao"])
        if ctx.get("profile") != "lung-rt":
            import radai_pacote
            radai_pacote.gravar(novo, ctx["versao"], json.loads((novo / "_requisitos.json").read_text(encoding="utf-8-sig")))
        _copiar_versao_publicada(ctx, novo)
        (novo / "idioma.txt").write_text(idioma, encoding="utf-8")
        texto = _texto_entrega(ctx["projeto"], ctx["versao"], ctx.get("produto") or ctx["projeto"])
        (novo / "entrega.txt").write_text(texto, encoding="utf-8")
        nomes = sorted(p.name for p in novo.iterdir() if p.name != "entrega.txt")
        _publicar_arquivos(novo, b, nomes + ["entrega.txt"], pasta / "anterior")
    log("  entrega.txt (v%s)" % ctx["versao"])
    _limpar_oficina_no_lugar(ctx)


def _limpar_oficina_no_lugar(ctx):
    cache = ctx.get("cache")
    if cache and Path(str(cache)).is_dir():
        shutil.rmtree(str(cache), ignore_errors=True)
        log("  Temporary downloads deleted")
    req = Path(str(ctx["destino"])) / "requirements-efetivo.txt"
    try:
        req.unlink()
    except OSError:
        pass


def sha256_de(caminho):
    import hashlib
    h = hashlib.sha256()
    with open(str(caminho), "rb") as f:
        for bloco in iter(lambda: f.read(1048576), b""):
            h.update(bloco)
    return h.hexdigest()


def marcar_preparo_de_dependencias(estacao, etapas):
    """Invalidate the last receipt before directly preparing runtime, libraries or weights."""
    if not estacao or (etapas is not None and etapas.isdisjoint((1, 2, 3, 4))):
        return
    destino = Path(estacao) / "bundle-origem.json"
    recibo = {"schema": "local-suite/installed-bundle/1", "product": "principal",
              "source": "pending", "method": "online"}
    with tempfile.NamedTemporaryFile("w", dir=destino.parent, prefix=".bundle-origem-",
                                     suffix=".tmp", delete=False, encoding="utf8") as arq:
        parcial = Path(arq.name)
        json.dump(recibo, arq)
    try:
        os.replace(parcial, destino)
    finally:
        parcial.unlink(missing_ok=True)


def etapas_do_modo(instalar=False):
    g = globals()
    if instalar:
        nomes = (("runtime", "etapa_runtime"), ("pip", "etapa_pip"),
                 ("libs", "etapa_libs"), ("pesos", "etapa_pesos"),
                 ("validar", "etapa_validar"), ("app", "etapa_app"),
                 ("finalizar", "etapa_finalizar_no_lugar"))
    else:
        return list(ETAPAS)
    return [(n, g[f]) for n, f in nomes]


def linhas_do_cabecalho(preparo, oficina_no_log):
    if preparo:
        return ["  (este pacote e' a CARGA: leve-o a estacao junto com o",
                "   instalador SETUP, ou instale-o aqui mesmo)",
                "  pasta de passagem %s   (temporaria: pode apagar depois)"
                % oficina_no_log]
    try:
        _raiz = str(raiz_de_entrega())
    except SystemExit as e:
        _raiz = "(raiz de entrega nao resolvida: %s)" % str(e).splitlines()[0]
    return ["  (ele NAO e entrega: a entrega e o instalador leve, em",
            "        %s, gerado por build\\empacotar_instalador.py)" % _raiz,
            "  oficina em .... %s   (intermediario, gitignorado)"
            % oficina_no_log]


def _bloco_pacote():
    try:
        cam = RAIZ / "packager" / "catalogo.json"
        return json.loads(cam.read_text(encoding="utf-8")).get("pacote") or {}
    except Exception:
        return {}


def _tamanho_do_pacote_txt():
    p = _bloco_pacote().get("pacote_gib")
    return ("%.0f" % p) if p else "20 (reserva: sem catalogo.json)"


def _disco_para_preparar_gib():
    return float(_bloco_pacote().get("disco_gib") or 42.0)


def _disco_para_instalar_gib():
    return float(_bloco_pacote().get("instalar_gib") or 26.0)


def _gravar_selecao_modelos(ctx, destino):
    linhas = [
        "# O que este pacote levou. Gerado pelo preparo; nao editar.",
        "# Perfil e ferramentas selecionados no preparo.",
        "# LEVADO e MODELOS_LEVADOS informam o conteudo medido do pacote.",
        "",
        "VERSAO=%s" % ctx["versao"],
        "NUCLEO=%s" % ",".join(NUCLEO),
        "TASKS=%s" % ",".join(tasks_do_perfil(ctx)),
        "MODELOS=%s" % (",".join(modelos_do_perfil(ctx)) if ctx["profile"] == "lung-rt" else "(conforme selecao no catalogo)"),
    ]
    (destino / "plugins.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")


def main(argv=None):
    global LOG
    import socket
    # GUARDA: sem prazo, uma conexao que o firewall segura sem responder trava o
    # preparo para sempre e o preparador nunca mostra o recuo.
    socket.setdefaulttimeout(PRAZO_SEM_DADO_S)
    ap = argparse.ArgumentParser(description="Configurador do Ambiente Local Suite")
    ap.add_argument("--destino", default="deploy",
                    help="deploy (o unico; a raiz sai de destino_de_entrega)")
    ap.add_argument("--cuda", default="cu121", help="cu118 | cu121 | cu124 (padrao cu121)")
    ap.add_argument("--so-cpu", action="store_true", help="bundle sem CUDA (teste/maquina sem GPU)")
    ap.add_argument("--etapas", default="", help="ex.: 4,5,6 (padrao: todas)")
    ap.add_argument("--idioma", default="",
                    help="pt-BR (padrao) | en | es | de | fr | it | pl | ja | "
                         "zh | ar | ko | bn")
    ap.add_argument("--preparo", default="",
                    help="pasta de trabalho do preparador (modo usuario final)")
    ap.add_argument('--profile', choices=('full','lung-rt'), default=None,
                    help='Perfil completo, ou o compacto (lung-rt) de estação já instalada nele.')
    ap.add_argument("--reutilizar-instalacao", type=Path, help="Estação usada somente para leitura ao montar um ZIP.")
    ap.add_argument("--cache-portatil", type=Path, action="append", default=[], help="Cache local adicional, pasta ou ZIP.")
    ap.add_argument("--tasks", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--modelos", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--instalar", default="",
                    help="pasta FINAL do programa: baixa e monta direto nela, "
                         "sem montagem, sem .zip e sem extracao")
    a = ap.parse_args(argv)
    if a.instalar and a.preparo:
        raise SystemExit("STOPPED: --instalar and --preparo are different modes: one "
                         "installs in the final folder, the other builds a package to "
                         "take away. Choose one.")
    if a.tasks is not None or a.modelos is not None:
        raise SystemExit(
            "STOPPED: --tasks and --modelos are no longer options of the "
            "setup.\n"
            "Choose the profile and the optional components on the terms "
            "screen of the installer.")

    projeto, versao, produto = ler_entrega(RAIZ)
    import consentimento_instalador
    perfil_aceito = perfil_do_destino(a.profile, a.instalar) if a.instalar else (a.profile or "full")
    omitidos = consentimento_instalador.exigir(perfil_aceito)
    no_lugar = None
    if a.instalar:
        no_lugar = Path(a.instalar).resolve()
        motivo = conferir_pasta_de_instalacao(no_lugar)
        if motivo:
            raise SystemExit("STOPPED before downloading: %s" % motivo)
        oficina = no_lugar / OFICINA_NO_LUGAR
        saida = oficina
        oficina.mkdir(parents=True, exist_ok=True)
        (oficina / MARCA_DO_MOTOR).write_text(
            u"instalacao direta iniciada em %s\n" % datetime.now().strftime("%d/%m/%Y %H:%M"),
            encoding="utf-8")
    elif a.preparo:
        base = Path(a.preparo).resolve()
        _ligar_caminho()
        import bundle_portatil
        bundle_portatil.exigir_destino_local(base)
        oficina = base / "_montagem"
        saida = base / ("%s_v%s" % (projeto, versao))
    else:
        oficina = RAIZ / "_montagem"
        saida = oficina / ("%s_v%s" % (projeto, versao))

    oficina.mkdir(parents=True, exist_ok=True)
    LOG = open(str(oficina / "configurar_ambiente_log.txt"), "a", encoding="utf-8", errors="replace")

    ctx = {"raiz": RAIZ, "destino": oficina,
           "bundle": no_lugar if no_lugar else oficina / projeto,
           "cache": oficina / "cache",
           "saida": saida,
           "projeto": projeto, "versao": versao, "produto": produto,
           "cuda": a.cuda, "so_cpu": a.so_cpu,
           "idioma": a.idioma,
           "preparo": str(no_lugar) if no_lugar else a.preparo,
           "instalar": str(no_lugar) if no_lugar else ""}
    ctx['profile'] = perfil_do_destino(a.profile, ctx['bundle'])
    ctx['modelos_omitidos'] = set(omitidos)
    ctx['cache_portatil'] = a.cache_portatil
    if a.preparo and not a.etapas and not a.so_cpu and a.cuda == "cu121":
        import bundle_portatil
        try:
            bundle_portatil.montar(sys.modules[__name__], ctx, a.reutilizar_instalacao, a.cache_portatil)
            return 0
        except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
            log("Could not build the portable package: %s" % exc)
            return getattr(exc, "codigo", 1)
    ctx["bundle"].mkdir(parents=True, exist_ok=True)
    ctx["cache"].mkdir(parents=True, exist_ok=True)
    ctx["saida"].mkdir(parents=True, exist_ok=True)
    ctx["py"] = ctx["bundle"] / "python" / "python.exe"

    if not no_lugar:
        _gravar_selecao_modelos(ctx, ctx["bundle"])

    escolhidas = set(int(x) for x in a.etapas.replace(" ", "").split(",") if x) if a.etapas else None


    if no_lugar and escolhidas and escolhidas.intersection((5, 6, 7)):
        escolhidas.update((5, 6, 7))

    titulo("Local Suite")
    log("  Program ....... %s v%s   (entrega.txt)" % (projeto, versao))
    if no_lugar:
        log("  Mode .......... installs DIRECTLY in the final folder")
        log("  Final folder .. <working folder>   (no .zip, nothing to "
            "extract)")
    else:
        log("  The package will be saved in %s" % para_o_log(saida, ctx))
        for _l in linhas_do_cabecalho(bool(a.preparo), para_o_log(oficina, ctx)):
            log(_l)
    log("  Profile ....... %s" % ctx["profile"])
    log("  Python ........ %s, portable" % PY_VERSAO)
    log("  torch ......... %s" % ("CPU" if a.so_cpu else a.cuda))
    log("  Log ........... %s"
        % para_o_log(oficina / "configurar_ambiente_log.txt", ctx))
    livre = shutil.disk_usage(str(oficina)).free
    log("  Free space .... %s" % gb(livre))
    _disco = _disco_para_preparar_gib()
    if no_lugar:
        _disco = _disco_para_instalar_gib()
    if no_lugar and livre < _disco * 1073741824 and not marca_de_instalacao_antiga(no_lugar):
        log("  WARNING: less than %.0f GB free for the complete program."
            % _disco)
    elif not no_lugar and livre < _disco * 1073741824:
        log("  WARNING: less than %.0f GB free. The files and the .zip "
            "of the complete package (~%s GB each) are in this folder at "
            "the same time."
            % (_disco, _tamanho_do_pacote_txt()))

    marcar_preparo_de_dependencias(no_lugar, escolhidas)
    t0 = time.time()
    for i, (nome, fn) in enumerate(etapas_do_modo(bool(no_lugar)), start=1):
        if escolhidas and i not in escolhidas:
            continue
        try:
            fn(ctx)
        except SemRede as e:
            log("")
            log("-" * 70)
            log(" %s (%d - %s)" % (getattr(e, "cabecalho", SemRede.cabecalho),
                                   i, nome))
            log("")
            log(" %s" % e)
            log("-" * 70)
            return int(getattr(e, "codigo", 2))
        except Exception as e:
            log("")
            log("!" * 70)
            log(" STEP %d (%s) FAILED: %s" % (i, nome, e))
            log(" Fix it and run again with:  --etapas %d" % i)
            log(" (the previous steps will not be repeated)")
            log("!" * 70)
            return 1
    log("")
    log("ALL DONE in %d min." % int((time.time() - t0) / 60))
    return 0


if __name__ == "__main__":
    sys.exit(main())
