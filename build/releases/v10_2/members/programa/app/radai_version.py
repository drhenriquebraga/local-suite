# -*- coding: utf-8 -*-
import io
import json
import os
import threading

_AQUI = os.path.dirname(os.path.abspath(__file__))


def _entrega_txt():
    d = _AQUI
    for _ in range(4):
        p = os.path.join(d, "entrega.txt")
        if os.path.isfile(p):
            try:
                with io.open(p, encoding="utf-8-sig", errors="replace") as fonte:
                    for linha in fonte:
                        linha = linha.strip()
                        if linha.upper().startswith("VERSAO="):
                            return linha.split("=", 1)[1].strip()
            except Exception:
                return ""
        pai = os.path.dirname(d)
        if pai == d:
            break
        d = pai
    return ""


def _projeto_txt():
    d = _AQUI
    for _ in range(4):
        p = os.path.join(d, "entrega.txt")
        if os.path.isfile(p):
            try:
                with io.open(p, encoding="utf-8-sig", errors="replace") as fonte:
                    for linha in fonte:
                        linha = linha.strip()
                        if linha.upper().startswith("PROJETO="):
                            return linha.split("=", 1)[1].strip()
            except Exception:
                return ""
        pai = os.path.dirname(d)
        if pai == d:
            break
        d = pai
    return "AUTO_CONTORNO"


NOME_DO_REGISTRO = "_instalados.json"
TETO_DA_SUBIDA = 4


def pasta_do_programa():
    d = _AQUI
    for _ in range(TETO_DA_SUBIDA):
        if os.path.isfile(os.path.join(d, "entrega.txt")):
            return d
        pai = os.path.dirname(d)
        if pai == d:
            break
        d = pai
    return ""


def registro_da_instalacao(pasta=None):
    # GUARDA: regra unica, a mesma do INSTALL.ps1, do UPDATE.ps1 e do
    # UNINSTALL.ps1: o registro mora no PAI da pasta do programa, nunca dentro.
    raiz = (os.environ.get("RADAI_RAIZ_INSTALACAO") or "").strip().strip('"')
    if raiz:
        return os.path.join(raiz, NOME_DO_REGISTRO)
    pasta = pasta or pasta_do_programa()
    if pasta:
        return os.path.join(os.path.dirname(os.path.abspath(pasta)),
                            NOME_DO_REGISTRO)
    drive = os.environ.get("SystemDrive") or "C:"
    return os.path.join(drive + os.sep, "RADIOTERAPIA_AI", NOME_DO_REGISTRO)


def _mesma_pasta(a, b):
    try:
        return (os.path.normcase(os.path.abspath(str(a)).rstrip("\\/")) ==
                os.path.normcase(os.path.abspath(str(b)).rstrip("\\/")))
    except Exception:
        return False


def _instalados():
    p = registro_da_instalacao()
    if not os.path.isfile(p):
        return {}, p
    try:
        return json.loads(io.open(p, encoding="utf-8-sig").read()), p
    except Exception:
        return {}, p


JANELA_DIAS = 45


def idade(hoje=None):
    import datetime
    r = {"data": u"", "dias": None, "janela_dias": JANELA_DIAS,
         "estado": "sem_carimbo", "frase": u""}
    try:
        import radai_delivery
        data = str(radai_delivery.carimbo(recarregar=True).get("data") or "")
    except Exception:
        data = u""
    try:
        if not data:
            r["frase"] = (u"este build nao diz de quando e — provavelmente e "
                          u"anterior ao carimbo, e vale conferir se ha versao "
                          u"mais nova")
            return r
        r["data"] = data
        d = datetime.datetime.strptime(data[:10], "%Y-%m-%d").date()
        agora = hoje or datetime.date.today()
        dias = (agora - d).days
        r["dias"] = dias
        if dias < 0:
            r["estado"] = "relogio_suspeito"
            r["frase"] = (u"o build diz %s, que esta no futuro — o relogio "
                          u"desta maquina pode estar errado" % data)
        elif dias >= JANELA_DIAS:
            r["estado"] = "vencido"
            r["frase"] = (u"este build tem %d dias — vale conferir se ha "
                          u"versao mais nova" % dias)
        elif dias >= int(JANELA_DIAS * 0.7):
            r["estado"] = "perto"
            r["frase"] = u"este build tem %d dias" % dias
        else:
            r["estado"] = "novo"
            r["frase"] = u"publicado em %s" % data
    except Exception:
        pass
    return r



TIMEOUT_S = 8.0

URL_VERSOES = u"https://github.com/drhenriquebraga/local-suite/releases"

ESPELHO = "https://drhenriquebraga.com.br/_distribuicao/radioterapia-ai/local-suite/atualizacoes"
ESPELHO_LATEST = ESPELHO + "/latest.json"

VARIAVEL_URL_VERSOES = "RADAI_URL_VERSOES"
_DESLIGADA = ("0", "off", "desligado", "desligada", "nao", "no", "false")


def envio_externo_permitido():
    try:
        import radai_config
        return radai_config.envio_externo() is True
    except Exception:
        return False


def url_configurada():
    amb = os.environ.get(VARIAVEL_URL_VERSOES)
    if amb is not None:
        amb = amb.strip()
        if amb.lower() in _DESLIGADA:
            return u""
        if amb:
            return amb
    return URL_VERSOES


def url_em_vigor():
    # GUARDA: a consulta de versão é conexão externa e depende do aceite gravado no primeiro uso.
    if not envio_externo_permitido():
        return u""
    return url_configurada()


def _url(url_pagina):
    return url_em_vigor() if url_pagina is None else url_pagina

USER_AGENT = "radioterapia-ai-local-suite"

DIAS_SEM_VERIFICAR = 21

VALIDADE_DA_RESPOSTA_S = 6 * 3600
ESPERA_APOS_FALHA_S = 30 * 60

FRASE_DO_404 = (u"consulta indisponivel (o endereco das versoes respondeu "
                u"404: endereco errado ou release que nao existe)")

_CONSULTA = {"estado": "nunca", "versao": u"", "quando": None,
             "erro": u"", "url": u""}
_TRAVA_CONSULTA = threading.Lock()
_THREAD_CONSULTA = None


def _api_de(url_pagina):
    from urllib.parse import urlparse
    u = str(url_pagina or "").strip()
    if not u.lower().startswith(("http://", "https://")):
        return u""
    parsed = urlparse(u)
    partes = parsed.path.strip('/').split('/')
    if parsed.hostname in ('github.com', 'www.github.com') and len(partes) >= 2:
        dono, repo = partes[:2]
        repo = repo[:-4] if repo.endswith('.git') else repo
        return (u"https://api.github.com/repos/%s/%s/releases/latest"
                % (dono, repo))
    return u


def _distribuicao_oficial(url):
    from urllib.parse import urlparse
    try:
        parsed = urlparse(str(url or '').strip())
        if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.port not in (None, 443):
            return False
    except ValueError:
        return False
    partes = parsed.path.strip('/').lower().split('/')
    if parsed.hostname in ('github.com', 'www.github.com'):
        identidade = partes[:2]
    elif parsed.hostname == 'api.github.com' and partes[:1] == ['repos']:
        identidade = partes[1:3]
    else:
        return False
    if len(identidade) != 2:
        return False
    dono, repo = identidade
    repo = repo[:-4] if repo.endswith('.git') else repo
    return dono in ('drhenriquebraga', 'radioterapia-ai') and repo == 'local-suite'


def _redirecionamento_do_espelho(origem, destino):
    from urllib.parse import urlparse
    esperado, final = urlparse(origem), urlparse(destino)
    return (final.scheme == 'https' and not final.username and not final.password
            and final.port in (None, 443)
            and final.hostname in (esperado.hostname, 'www.' + esperado.hostname)
            and final.path == esperado.path and not final.fragment)


SUFIXO_DO_INSTALADOR = u"_SETUP_LATEST.zip"


def _campo_da_entrega(chave):
    d = _AQUI
    for _ in range(4):
        p = os.path.join(d, "entrega.txt")
        if os.path.isfile(p):
            try:
                with io.open(p, encoding="utf-8-sig", errors="replace") as entrega:
                    for linha in entrega:
                        linha = linha.strip()
                        if linha.upper().startswith(chave.upper() + "="):
                            return linha.split("=", 1)[1].strip()
            except Exception:
                return u""
            return u""
        pai = os.path.dirname(d)
        if pai == d:
            break
        d = pai
    return u""


def nome_do_instalador_latest():
    produto = _campo_da_entrega("PRODUTO") or _campo_da_entrega("PROJETO")
    return (produto + SUFIXO_DO_INSTALADOR) if produto else u""


def link_do_instalador(url_pagina=None, nome=None):
    from urllib.parse import urlparse
    u = str(URL_VERSOES if url_pagina is None else url_pagina or "").strip()
    nome = nome if nome is not None else nome_do_instalador_latest()
    if not nome:
        return u""
    parsed = urlparse(u)
    if parsed.scheme not in ('http', 'https'):
        return u""
    partes = parsed.path.strip('/').split('/')
    if parsed.hostname in ('github.com', 'www.github.com'):
        identidade = partes[:2]
    elif parsed.hostname == 'api.github.com' and partes[:1] == ['repos']:
        identidade = partes[1:3]
    else:
        return u""
    if len(identidade) != 2 or not all(identidade):
        return u""
    dono, repo = identidade
    repo = repo[:-4] if repo.endswith('.git') else repo
    return (u"https://github.com/%s/%s/releases/latest/download/%s"
            % (dono, repo, nome))


_RESUMO_PT = {
    "Heart drafts have a revised upper limit, a smoother outline and a left ventricle that includes the myocardium.":
        "Coração com novo limite superior, contorno mais suave e ventrículo esquerdo com miocárdio.",
    "The watcher shows which other workstations are working on the selected folder.":
        "O Vigia mostra quais outras estações trabalham na pasta escolhida.",
    "Settings has a new About section, and this update asks you to accept the updated terms.":
        "Configurações tem a seção Sobre, e esta atualização pede o aceite dos novos Termos.",
    "Run Right Breast, Left Breast and Craniospinal examples from the first column.":
        "Use Mama Direita, Mama Esquerda e Neuro-Eixo na primeira coluna de Rodar Agora.",
    "Choose individual neck levels and filter the list when customizing protocols.":
        "Escolha níveis cervicais separados e filtre as estruturas ao personalizar protocolos.",
    "Open NIDUS RT without downloading the Neuro segmentation models.":
        "Abra o NIDUS RT sem baixar os modelos de segmentação do Neuro.",
    "Segment pelvic lymph node regions for prostate and gynecological cases.":
        "Segmentação de drenagens pélvicas para próstata e casos ginecológicos.",
    "To enable this feature, build the Pelve C19 patch in the installer and import it in Settings.":
        "Para ativar, monte o patch Pelve C19 no instalador e importe em Configurações.",
    "Get offline instructions for each workspace.":
        "A ajuda explica as opções de cada tela de trabalho.",
}


def _novidades(valor):
    """Até três linhas públicas. Nunca interpretar HTML ou links no aviso."""
    import re
    if isinstance(valor, str):
        linhas = valor[:4096].splitlines()
    elif isinstance(valor, list):
        linhas = valor[:12]
    else:
        return []
    destaques = []
    for linha in linhas:
        if not isinstance(linha, str):
            continue
        linha = linha[:512].strip()
        if linha.startswith(("#", "!", "<", "|", "~~~", "\x60", "SHA", "http")):
            continue
        linha = re.sub(r"^\s*(?:[-*•]+|\d+[.)])\s*", "", linha)
        linha = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", linha)
        linha = " ".join(linha.replace("**", "").split())
        linha = _RESUMO_PT.get(linha, linha)
        if (len(linha) < 6 or any(x in linha.lower() for x in
                                 ("http", "://", "<", ">", "sha256", "sha-256", ".zip", "\u202e"))
                or linha in destaques):
            continue
        if len(linha) > 130:
            linha = linha[:127].rsplit(" ", 1)[0] + "…"
        destaques.append(linha)
        if len(destaques) == 3:
            break
    return destaques


def consultar_espelho(timeout=None, forcar=False):
    import re
    import time
    import urllib.request

    d = {"estado": "erro", "versao": u"", "erro": u"", "url": ESPELHO_LATEST,
         "fonte": "espelho", "instalador": {}}
    try:
        import radai_config
        radai_config.exigir_envio_externo()
        url = ESPELHO_LATEST + ("?consulta=" + str(time.time_ns()) if forcar else "")
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                      "Accept": "application/json", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=float(timeout or TIMEOUT_S)) as r:
            if not _redirecionamento_do_espelho(url, r.geturl()):
                raise ValueError("o espelho redirecionou a consulta para fora da distribuição autorizada")
            corpo = r.read(4097)
        if len(corpo) > 4096:
            raise ValueError("metadados acima do limite")
        m = json.loads(corpo.decode("utf-8"))
        tag = m["version"]
        sha = m["sha256"]
        tam = m["size"]
        nome = nome_do_instalador_latest()
        aqui = _entrega_txt()
        if (m["schema"] != "local-suite-update/1" or not nome or not aqui
                or not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){1,3}", tag)
                or not re.fullmatch(r"[0-9a-f]{64}", sha)
                or type(tam) is not int or not 0 < tam <= TETO_DO_INSTALADOR_BYTES):
            raise ValueError("metadados da distribuição fora do formato")
        d.update(estado="nova" if _maior(tag, aqui) else "atual", versao=tag,
                 novidades=_novidades(m.get("highlights")),
                 pacotes=_pacotes_do_espelho(m, tag),
                 instalador={"nome": nome, "url": "%s/v%s/%s" % (ESPELHO, tag, nome),
                             "tamanho": tam, "sha256": sha, "fonte": "espelho"})
    except Exception as e:
        d["erro"] = u"espelho: %s: %s" % (type(e).__name__, str(e)[:120])
    return d


def consultar(url_pagina=None, timeout=None, forcar=False, ambas=False):
    url = _url(url_pagina)
    r = _consultar_primario(url, timeout, forcar=forcar)
    if not _distribuicao_oficial(url):
        return r
    r["fonte"] = "github"
    origens = {'github': {k: r.get(k) for k in ('estado', 'erro', 'versao')}}
    primario_respondeu = r["estado"] not in ("erro", "nao_achada")
    if primario_respondeu and r["estado"] != "nova" and not ambas:
        r['origens'] = origens
        return r
    espelho = consultar_espelho(timeout, forcar=forcar)
    origens['espelho'] = {k: espelho.get(k) for k in ('estado', 'erro', 'versao')}
    if primario_respondeu:
        _juntar_pacotes(r, espelho)
        r['origens'] = origens
        # GUARDA: o texto da release é em inglês; o resumo em português só existe no espelho.
        if espelho.get("versao") == r.get("versao"):
            r["novidades_pt"] = espelho.get("novidades")
        return r
    if espelho["estado"] in ("nova", "atual"):
        espelho['origens'] = origens
        return espelho
    r["erro"] = "%s; %s" % (r.get("erro") or "GitHub indisponível", espelho["erro"])
    r['origens'] = origens
    return r


def _consultar_primario(url_pagina=None, timeout=None, forcar=False):
    import re
    import urllib.error
    import urllib.request

    url_pagina = _url(url_pagina)
    fora = {"estado": "erro", "versao": u"", "erro": u"", "url": url_pagina,
            "instalador": {}, "fonte": ""}
    api = _api_de(url_pagina)
    if not api:
        fora["estado"] = "sem_endereco"
        fora["erro"] = (u"sem endereco das versoes (%s=0 no ambiente "
                        u"desliga a consulta)" % VARIAVEL_URL_VERSOES
                        if not str(url_pagina or u"").strip() else
                        u"endereco das versoes fora do formato do GitHub")
        return fora

    if forcar:
        import time
        api += ("&" if "?" in api else "?") + "consulta=" + str(time.time_ns())
    aqui = u""
    try:
        import radai_delivery
        aqui = str((radai_delivery.carimbo() or {}).get("versao") or "")
    except Exception:
        pass

    try:
        req = urllib.request.Request(
            api, headers={"User-Agent": USER_AGENT,
                          "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(
                req, timeout=float(timeout or TIMEOUT_S)) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        tag = str(d.get("tag_name") or "").lstrip("vV")
        if not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){0,3}", tag):
            fora["erro"] = u"a resposta não trouxe uma versão estável válida"
            return fora
        fora["versao"] = tag
        fora["instalador"] = instalador_da_release(d)
        fora["novidades"] = _novidades(d.get("body"))
        fora["pacotes"] = _pacotes_da_release(d)
        if not aqui:
            fora["estado"] = "erro"
            fora["erro"] = (u"achei a versao publicada (%s), mas nao sei a "
                            u"desta instalacao" % tag)
        else:
            fora["estado"] = "nova" if _maior(tag, aqui) else "atual"
        return fora
    except urllib.error.HTTPError as e:
        if e.code == 404:
            fora["estado"] = "nao_achada"
            fora["erro"] = (
                u"o endereco das versoes respondeu 404: ou ele esta errado, "
                u"ou nao existe release publicada nele. Confira o endereco "
                u"das versoes (RADAI_URL_VERSOES).")
        else:
            fora["erro"] = u"HTTP %s" % e.code
        return fora
    except Exception as e:
        fora["erro"] = u"%s: %s" % (type(e).__name__, str(e)[:120])
        return fora


def instalador_da_release(d, nome=None):
    nome = nome_do_instalador_latest() if nome is None else nome
    if not nome or not isinstance(d, dict):
        return {}
    for a in d.get("assets") or []:
        if not isinstance(a, dict) or str(a.get("name") or "") != nome:
            continue
        dig = str(a.get("digest") or "").strip()
        sha = (dig.split(":", 1)[1].strip().lower()
               if dig.lower().startswith("sha256:") else u"")
        try:
            tam = int(a.get("size") or 0)
        except (TypeError, ValueError):
            tam = 0
        return {"nome": nome, "url": str(a.get("browser_download_url") or ""),
                "tamanho": tam, "sha256": sha}
    return {}


TETO_DO_INSTALADOR_BYTES = 256 * 1024 * 1024
TETO_DO_DOWNLOAD_S = 900.0


def _endereco_local(url):
    resto = str(url or "").split("://", 1)[-1]
    lugar = resto.split("/", 1)[0].rsplit("@", 1)[-1]
    return lugar.split(":", 1)[0].lower() in ("127.0.0.1", "localhost")


def baixar_instalador(inst, pasta, timeout=None, progresso=None,
                      relogio=None):
    import hashlib
    import re
    import time
    import urllib.request
    relogio = relogio or time.monotonic
    r = {"ok": False, "motivo": u"", "arquivo": u"", "bytes": 0,
         "segundos": 0.0}
    inst = inst if isinstance(inst, dict) else {}
    url = str(inst.get("url") or "").strip()
    sha = str(inst.get("sha256") or "").strip().lower()
    nome = str(inst.get("nome") or "").strip()
    try:
        tam = int(inst.get("tamanho") or 0)
    except (TypeError, ValueError):
        tam = 0
    if not url or not nome:
        r["motivo"] = u"a release não diz de onde baixar o instalador"
        return r
    # GUARDA: sem a soma publicada pela release nada do que se baixa e
    # executado; ela prova identidade com o publicado, nao autenticidade.
    if not re.match(r"^[0-9a-f]{64}$", sha):
        r["motivo"] = (u"a release não publica a soma SHA-256 do instalador, "
                       u"e sem ela nada baixado é executado")
        return r
    if not (url.lower().startswith("https://") or _endereco_local(url)):
        r["motivo"] = u"o endereço do instalador não é https"
        return r
    if not _endereco_local(url) and not envio_externo_permitido():
        import radai_config
        r["motivo"] = radai_config.FRASE_ENVIO_DESLIGADO
        return r
    if tam <= 0 or tam > TETO_DO_INSTALADOR_BYTES:
        r["motivo"] = u"a release diz um tamanho fora do esperado"
        return r
    if os.path.sep in nome or "/" in nome or nome.startswith("."):
        r["motivo"] = u"o nome do instalador na release não é um nome de arquivo"
        return r
    os.makedirs(pasta, exist_ok=True)
    destino = os.path.join(pasta, nome)
    h = hashlib.sha256()
    n = 0
    t0 = relogio()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(
                req, timeout=float(timeout or 30.0)) as resp, \
                io.open(destino, "wb") as f:
            if inst.get("fonte") == "espelho" and resp.geturl() != url:
                raise ValueError(u"o espelho redirecionou o download")
            while True:
                bloco = resp.read(256 * 1024)
                if not bloco:
                    break
                n += len(bloco)
                if n > tam:
                    raise ValueError(u"o arquivo passou do tamanho da release")
                if relogio() - t0 > TETO_DO_DOWNLOAD_S:
                    raise ValueError(u"o download passou de %d min"
                                     % int(TETO_DO_DOWNLOAD_S // 60))
                h.update(bloco)
                f.write(bloco)
                if progresso:
                    try:
                        progresso(n, tam)
                    except Exception:
                        pass
    except Exception as e:
        _apagar(destino)
        r["motivo"] = u"o download falhou (%s: %s)" % (type(e).__name__,
                                                       str(e)[:120])
        r["bytes"] = n
        return r
    r["bytes"] = n
    r["segundos"] = max(0.0, relogio() - t0)
    if n != tam:
        _apagar(destino)
        r["motivo"] = (u"o arquivo baixado tem %d bytes, e a release diz %d"
                       % (n, tam))
        return r
    if h.hexdigest().lower() != sha:
        _apagar(destino)
        r["motivo"] = (u"a soma SHA-256 do arquivo baixado (%s…) não bate com "
                       u"a da release (%s…)" % (h.hexdigest()[:12], sha[:12]))
        return r
    r["ok"] = True
    r["arquivo"] = destino
    return r


def _apagar(caminho):
    try:
        if caminho and os.path.isfile(caminho):
            os.remove(caminho)
    except Exception:
        pass


NOME_DO_PACOTE = "LOCAL_SUITE_NOVIDADES.json"
ESQUEMA_DO_PACOTE = "local-suite-novidades-pacote/1"
TETO_DO_PACOTE_BYTES = 600 * 1024
PRAZO_DO_PACOTE_S = 12.0
SILENCIO_DO_PACOTE_S = 4.0
ENTREGA_DO_GITHUB = "release-assets.githubusercontent.com"
ITENS_DA_PAGINA = 24
LIMITES_DO_ITEM = {"titulo": 60, "texto": 170, "alt": 400}
MEDIDA_DA_IMAGEM = (640, 400)
TETO_DA_IMAGEM_BYTES = 45 * 1024

_PACOTE = ("", None)


def _pacotes_da_release(d):
    pacote = instalador_da_release(d, NOME_DO_PACOTE)
    return [pacote] if pacote else []


def _pacotes_do_espelho(manifesto, versao):
    anuncio = manifesto.get("news")
    if not isinstance(anuncio, dict):
        return []
    return [{"url": "%s/v%s/%s" % (ESPELHO, versao, NOME_DO_PACOTE),
             "tamanho": anuncio.get("size"), "sha256": anuncio.get("sha256")}]


def _juntar_pacotes(r, espelho):
    # GUARDA: o espelho vem antes porque acabou de responder. O servidor de arquivos do GitHub tem quatro
    # endereços, e cada um que a rede do serviço bloqueia gasta uma espera inteira.
    if espelho.get("versao") == r.get("versao"):
        r["pacotes"] = (espelho.get("pacotes") or []) + (r.get("pacotes") or [])


def _entrega_do_pacote(origem, destino):
    # GUARDA: só os destinos que a Política declara; outro endereço não recebe nem o pedido.
    from urllib.parse import urlparse
    if urlparse(origem).hostname == "github.com":
        para = urlparse(destino)
        return para.scheme == "https" and para.netloc == ENTREGA_DO_GITHUB
    return _redirecionamento_do_espelho(origem, destino)


def _baixar_pacote(pacote, limite):
    """Os bytes anunciados, conferidos por tamanho e soma; ValueError se não forem eles."""
    import hashlib
    import re
    import time
    import urllib.request
    url, tam, sha = str(pacote.get("url")), pacote.get("tamanho"), str(pacote.get("sha256"))
    if not (_distribuicao_oficial(url) or url.startswith(ESPELHO + "/")):
        raise ValueError("o pacote não está na distribuição da suíte")
    if type(tam) is not int or not 0 < tam <= TETO_DO_PACOTE_BYTES or not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise ValueError("o anúncio do pacote não traz tamanho e soma válidos")

    class NaDistribuicao(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, destino):
            if not _entrega_do_pacote(url, destino):
                raise ValueError("o pacote foi redirecionado para fora da distribuição")
            return super().redirect_request(req, fp, code, msg, headers, destino)

    corpo = bytearray()
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.build_opener(NaDistribuicao).open(req, timeout=SILENCIO_DO_PACOTE_S) as r:
        total = r.length
        # GUARDA: read1 devolve o que chegou; read esperaria o bloco inteiro, e uma resposta a conta-gotas passaria do prazo.
        while len(corpo) != total:
            if time.monotonic() > limite:
                raise ValueError("o pacote passou do prazo")
            bloco = r.read1(65536)
            if not bloco:
                break
            corpo += bloco
            if len(corpo) > tam:
                raise ValueError("o pacote passou do tamanho anunciado")
    if len(corpo) != tam or hashlib.sha256(corpo).hexdigest() != sha:
        raise ValueError("o pacote não é o que foi anunciado")
    return bytes(corpo)


def _medida_do_webp(b):
    """(largura, altura) lidas no cabeçalho; None se não for um arquivo WebP inteiro."""
    def n(inicio, quantos):
        return int.from_bytes(b[inicio:inicio + quantos], "little")
    if len(b) < 30 or b[:4] != b"RIFF" or b[8:12] != b"WEBP" or n(4, 4) + 8 != len(b):
        return None
    if b[12:16] == b"VP8 " and b[23:26] == b"\x9d\x01\x2a":
        return n(26, 2) & 0x3FFF, n(28, 2) & 0x3FFF
    if b[12:16] == b"VP8L" and b[20] == 0x2F:
        return (n(21, 4) & 0x3FFF) + 1, (n(21, 4) >> 14 & 0x3FFF) + 1
    if b[12:16] == b"VP8X":
        return n(24, 3) + 1, n(27, 3) + 1
    return None


def pagina_do_pacote(corpo, versao):
    """A página da versão refeita campo a campo, com as imagens prontas para o `src`; levanta exceção se algo não confere.

    O gerador do pacote usa este mesmo juiz: o que ele aceita publicar é o que o app aceita mostrar.
    """
    import base64
    import datetime
    import re
    import radai_languages

    def exigir(certo, motivo):
        if not certo:
            raise ValueError("pacote de novidades: " + motivo)

    def textos(item, campo):
        fora = {}
        for lingua, *_ in radai_languages.IDIOMAS:
            texto, onde = (item.get(campo) or {}).get(lingua), "%s: %s em %s" % (item["id"], campo, lingua)
            exigir(isinstance(texto, str) and texto.strip(), onde + " falta")
            exigir(len(texto) <= LIMITES_DO_ITEM[campo], "%s passa de %d caracteres" % (onde, LIMITES_DO_ITEM[campo]))
            # GUARDA: sem marca de HTML, controle, inversão de direção ou meio caractere, que derrubaria a resposta.
            exigir(not re.search(r"[<>\x00-\x1f\x7f-\x9f\u2028-\u202e\ud800-\udfff]", texto),
                   onde + " tem caractere proibido")
            fora[lingua] = texto
        return fora

    d = json.loads(corpo.decode("utf-8"))
    exigir(isinstance(d, dict) and d.get("esquema") == ESQUEMA_DO_PACOTE, "esquema desconhecido")
    exigir(d.get("versao") == versao, "a versão não é a anunciada")
    exigir(datetime.date.fromisoformat(d["data"]).isoformat() == d["data"], "data inválida")
    exigir(isinstance(d.get("itens"), list) and 0 < len(d["itens"]) <= ITENS_DA_PAGINA,
           "a página tem de 1 a %d itens" % ITENS_DA_PAGINA)
    itens = []
    for i in d["itens"]:
        exigir(re.fullmatch(r"[0-9A-Za-z._-]{1,64}", i["id"]) and i["id"] not in [x["id"] for x in itens],
               "id inválido ou repetido")
        exigir(isinstance(i.get("clinico"), bool), i["id"] + ": clinico é verdadeiro ou falso")
        item = {"id": i["id"], "clinico": i["clinico"], "titulo": textos(i, "titulo"), "texto": textos(i, "texto")}
        if i.get("imagem"):
            imagem = base64.b64decode(i["imagem"], validate=True)
            exigir(_medida_do_webp(imagem) == MEDIDA_DA_IMAGEM, i["id"] + ": a imagem não é um WebP de %d x %d" % MEDIDA_DA_IMAGEM)
            exigir(len(imagem) <= TETO_DA_IMAGEM_BYTES, i["id"] + ": a imagem passa de %d bytes" % TETO_DA_IMAGEM_BYTES)
            item.update(imagem="data:image/webp;base64," + i["imagem"], alt=textos(i, "alt"))
        exigir("imagem" in item or not item["clinico"], i["id"] + ": item clínico sem imagem")
        itens.append(item)
    return {"versao": versao, "data": d["data"], "itens": itens}


def _buscar_pacote(r):
    # GUARDA: a falha fica calada; sem a página, a janela mostra as linhas de texto da consulta.
    import time
    global _PACOTE
    versao, pagina, limite = r.get("versao"), None, time.monotonic() + PRAZO_DO_PACOTE_S
    if r.get("estado") != "nova" or not r.get("pacotes") or (_PACOTE[0] == versao and _PACOTE[1]):
        return
    _PACOTE = ("", None)
    for pacote in r["pacotes"]:
        if time.monotonic() > limite or not envio_externo_permitido():
            break
        try:
            pagina = pagina_do_pacote(_baixar_pacote(pacote, limite), versao)
            break
        except Exception:
            continue
    _PACOTE = (versao, pagina)


def pacote_de_novidades():
    """A página da versão nova, para a janela; {"buscando": True} enquanto ela vem; None sem pacote."""
    import datetime
    d = ultima_consulta()
    versao, pagina = _PACOTE
    if d.get("estado") != "nova":
        return None
    if versao == d.get("versao"):
        return pagina
    a_caminho = d.get("pacotes") and d.get("quando") and (
        datetime.datetime.now() - d["quando"]).total_seconds() < PRAZO_DO_PACOTE_S
    return {"buscando": True} if a_caminho else None


def _maior(a, b):
    def _n(v):
        fora = []
        for pedaco in str(v or "").lstrip("vV").split("."):
            fora.append(int(pedaco) if pedaco.isdigit() else 0)
        return tuple(fora + [0] * (4 - len(fora)))[:4]
    return _n(a) > _n(b)


def iniciar_consulta(url_pagina=None, timeout=None, ao_terminar=None, forcar=False,
                     ambas=False):
    url_pagina = _url(url_pagina)
    import datetime
    import threading
    global _TRAVA_CONSULTA, _THREAD_CONSULTA
    if _TRAVA_CONSULTA is None:
        _TRAVA_CONSULTA = threading.Lock()
    def _rodar():
        checar_ambas, ignorar_cache = ambas, forcar
        while True:
            try:
                opcoes = {"forcar": True} if ignorar_cache else {}
                if checar_ambas:
                    opcoes["ambas"] = True
                r = consultar(url_pagina, timeout, **opcoes)
            except Exception as e:
                r = {"estado": "erro", "erro": type(e).__name__,
                     "versao": "", "fonte": "", "instalador": {}, "origens": {}}
            with _TRAVA_CONSULTA:
                repetir = _CONSULTA.pop("diagnostico_pendente", False) and not checar_ambas
                if not repetir:
                    _CONSULTA.update(r)
                    _CONSULTA["quando"] = datetime.datetime.now()
                    _CONSULTA["consultando"] = False
                    break
            checar_ambas, ignorar_cache = True, True
        if ao_terminar:
            try:
                ao_terminar(ultima_consulta())
            except Exception:
                pass
        _buscar_pacote(r)
    with _TRAVA_CONSULTA:
        anterior = globals().get("_THREAD_CONSULTA")
        if anterior is not None and anterior.is_alive() and _CONSULTA.get("consultando"):
            if ambas:
                _CONSULTA["diagnostico_pendente"] = True
            return anterior
        _CONSULTA["consultando"] = True
        _CONSULTA['origens'] = {}
        _CONSULTA['erro'] = ''
        _CONSULTA['fonte'] = ''
        _CONSULTA['novidades_pt'] = []
        t = threading.Thread(target=_rodar, name="radai-versao", daemon=True)
        _THREAD_CONSULTA = t
        t.start()
        return t


def consultar_ao_abrir():
    # GUARDA: só a tela inicial chama. `/api/versao` e `/api/versao.js` são só leitura, porque toda tela as pede;
    # o prazo evita um pedido ao site a cada volta ao começo.
    import datetime
    if not url_em_vigor():
        return None
    with _TRAVA_CONSULTA:
        antes = dict(_CONSULTA)
    prazo = VALIDADE_DA_RESPOSTA_S if antes["estado"] in ("nova", "atual") else ESPERA_APOS_FALHA_S
    if antes.get("consultando") or (antes["quando"] is not None and abs(
            (datetime.datetime.now() - antes["quando"]).total_seconds()) < prazo):
        return None

    def ao_terminar(d):
        import radai_pulso
        # GUARDA: a rede que caiu não apaga a versão nova que já se conhecia.
        if antes["estado"] == "nova" and d.get("estado") not in ("nova", "atual"):
            with _TRAVA_CONSULTA:
                _CONSULTA.update(antes, quando=_CONSULTA["quando"])
        radai_pulso.notificar_mudanca("versao")
    return iniciar_consulta(ao_terminar=ao_terminar)


def ultima_consulta(hoje=None):
    import datetime
    with (_TRAVA_CONSULTA or _travinha()):
        d = dict(_CONSULTA)
    est, quando = d.get("estado"), d.get("quando")
    if est == "nova":
        d["frase"] = (u"ha uma versao mais nova publicada: %s"
                      % d.get("versao"))
    elif est == "atual":
        d["frase"] = u"conferido agora: esta e a versao mais recente"
    elif est == "nunca":
        d["frase"] = u""
    elif est == "nao_achada":
        d["frase"] = FRASE_DO_404
    else:
        _e = (d.get("erro") or u"sem detalhe")
        _m = _e.split(":")[0].strip()[:60]
        d["frase"] = u"consulta indisponivel (%s)" % _m
    if quando is not None and est not in ("nova", "atual"):
        dias = ((hoje or datetime.datetime.now()) - quando).days
        if dias >= DIAS_SEM_VERIFICAR:
            d["frase"] += u" (ha %d dias sem conseguir)" % dias
    return d


def _travinha():
    import threading
    return threading.Lock()


def linhas_de_consulta(d=None):
    d = d or ultima_consulta()
    if d.get("estado") in ("nunca", "atual"):
        return []
    if not d.get("frase"):
        return []
    return [u"versao: " + d["frase"]]


def para_a_tela():
    fora = {"estado": "nunca", "nova": False, "publicada": u"", "aqui": u"",
            "link": u""}
    try:
        d = ultima_consulta()
        fora["estado"] = str(d.get("estado") or "nunca")
        fora["consultando"] = bool(d.get("consultando"))
        fora["publicada"] = str(d.get("versao") or "")
        fora['fonte'] = str(d.get('fonte') or '')
        fora['erro'] = str(d.get('erro') or '')[:400]
        fora['origens'] = dict(d.get('origens') or {})
        try:
            import radai_delivery
            fora["aqui"] = str((radai_delivery.carimbo() or {}).get("versao")
                               or u"")
        except Exception:
            fora["aqui"] = u""
        if fora["estado"] == "nova":
            fora["nova"] = True
            fora["novidades"] = _novidades(d.get("novidades"))
            fora["novidades_pt"] = _novidades(d.get("novidades_pt"))
            tamanho = (d.get("instalador") or {}).get("tamanho")
            if type(tamanho) is int and 0 < tamanho <= TETO_DO_INSTALADOR_BYTES:
                fora["bytes_instalador"] = tamanho
            fora["publicada"] = str(d.get("versao") or u"")
            if d.get("fonte") == "espelho":
                fora["link"] = (d.get("instalador") or {}).get("url") or u""
            else:
                fora["link"] = link_do_instalador(d.get("url") or None) or u""
        import radai_original
        if radai_original.alterada():
            fora["alterada"] = True
            fora.pop("bytes_instalador", None)
            fora["link"] = radai_original.LINK_VERSOES if fora["nova"] else u""
    except Exception:
        pass
    return fora


def conferir(appver):
    laudo = {"ok": True, "avisos": [], "fontes": {}}
    try:
        codigo = str(appver or "").strip()
        entrega = _entrega_txt()
        projeto = _projeto_txt()
        inst, caminho_inst = _instalados()
        entrada = (inst or {}).get(projeto) or {}
        if not isinstance(entrada, dict):
            entrada = {}
        registrada = str(entrada.get("versao") or "")
        onde = str(entrada.get("caminho") or entrada.get("pasta") or "")
        aqui = pasta_do_programa()

        existe = bool(onde) and os.path.isdir(onde)
        e_esta = (not onde) or (bool(aqui) and _mesma_pasta(onde, aqui))
        dentro = os.path.join(aqui, NOME_DO_REGISTRO) if aqui else ""
        ignorado = (dentro if dentro and os.path.isfile(dentro)
                    and not _mesma_pasta(dentro, caminho_inst) else "")
        laudo["fontes"] = {
            "codigo": codigo, "entrega_txt": entrega,
            "instalada": registrada, "instalada_em": onde,
            "instalada_existe": existe,
            "registro": caminho_inst,
            "registro_existe": os.path.isfile(caminho_inst),
            "registro_ignorado": ignorado,
            "pasta_do_programa": aqui, "projeto": projeto,
        }
        if ignorado:
            laudo["avisos"].append(
                u"há um segundo registro DENTRO da pasta do programa (%s), "
                u"deixado por uma atualização antiga. Ele não é lido: o "
                u"registro desta instalação é %s, e a próxima atualização "
                u"renomeia o de dentro." % (ignorado, caminho_inst))
        if onde and not existe:
            laudo["ok"] = False
            laudo["avisos"].append(
                u"o registro aponta para uma pasta que nao existe mais (%s). "
                u"Ele diz o que foi instalado um dia, e nao o que esta "
                u"instalado agora." % onde)

        if entrega and codigo and entrega != codigo:
            laudo["ok"] = False
            laudo["avisos"].append(
                u"o código diz versão %s e o `entrega.txt` diz %s — alguém "
                u"mexeu no código sem subir a versão, ou subiu a versão sem "
                u"publicar. Não quebra nada hoje; quebra a resposta a \"o que "
                u"exatamente está rodando naquela estação\"."
                % (codigo, entrega))

        if existe and not e_esta:
            laudo["ok"] = False
            laudo["avisos"].append(
                u"o registro %s aponta outra pasta para `%s` (%s, versão %s), "
                u"e o código em execução está em %s. Você provavelmente está "
                u"rodando uma CÓPIA que não é a instalada — foi assim que um "
                u"conserto publicado deixou de chegar à máquina, e a tela do "
                u"erro era idêntica nos dois casos."
                % (caminho_inst, projeto, onde, registrada or u"?",
                   aqui or _AQUI))
        elif (registrada and codigo and registrada != codigo
              and (existe or not onde)):
            laudo["ok"] = False
            laudo["avisos"].append(
                u"o registro %s diz versão %s para esta pasta, e o código em "
                u"execução é %s: o registro ficou para trás. Rode Atualizar "
                u"de novo, que ele o acerta." % (caminho_inst, registrada,
                                                 codigo))

        if not registrada:
            laudo["avisos"].append(
                u"não há registro de instalação para `%s` em %s — este "
                u"processo está rodando fora de uma instalação (do "
                u"repositório, ou de um pacote extraído à mão). Normal em "
                u"desenvolvimento." % (projeto, caminho_inst))
    except Exception as e:
        laudo["avisos"].append(
            u"não consegui conferir as versões (%s)" % type(e).__name__)
    return laudo


def linhas_para_log(laudo):
    f = laudo.get("fontes") or {}
    fora = []
    if laudo.get("avisos"):
        fora.append(u"versao: codigo=%s entrega.txt=%s instalada=%s "
                    u"(registro lido: %s)"
                    % (f.get("codigo") or "?", f.get("entrega_txt") or "-",
                       f.get("instalada") or "-", f.get("registro") or "-"))
        for a in laudo["avisos"]:
            fora.append(u"   " + a)
    return fora
