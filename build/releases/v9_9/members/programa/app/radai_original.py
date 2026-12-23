# -*- coding: utf-8 -*-
"""Diz se esta cópia roda o código da versão como foi publicado.

data/codigo_original.json traz o SHA-256 dos arquivos da versão. A cópia igual mostra a identidade
visual da Local Suite e se atualiza sozinha. A cópia alterada continua funcionando por inteiro, com
aparência neutra e só o crédito do código original, e busca código novo no GitHub.
"""
import colorsys
import functools
import hashlib
import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
LISTA = "data/codigo_original.json"
CREDITO = u"Código original"
AUTOR = u"Henrique Braga"
LINK = u"https://github.com/drhenriquebraga/local-suite"
LINK_VERSOES = LINK + u"/releases/latest"

M_ATUALIZAR = (u"O código desta cópia é diferente do publicado. A atualização automática vale só para "
               u"o código original. Baixe o código novo no GitHub.")

_CACHE = {}


def _sha256(caminho):
    soma = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            soma.update(bloco)
    return soma.hexdigest()


def conferir(raiz=None):
    """Compara os arquivos da cópia com a lista da versão."""
    raiz = Path(raiz or RAIZ)
    try:
        dados = json.loads((raiz / LISTA).read_text(encoding="utf-8"))
        arquivos = dados["arquivos"]
        if dados.get("schema") != 1 or not isinstance(arquivos, dict) or not arquivos:
            raise ValueError(LISTA)
    except (OSError, ValueError, KeyError, TypeError):
        # GUARDA: na árvore de desenvolvimento não há lista, porque o código muda a toda hora.
        fonte = (raiz.parent / "forge" / "app" / "forge_servidor.py").is_file()
        return {"original": fonte, "lista": False, "diferentes": [] if fonte else [LISTA]}
    diferentes = []
    for rel, soma in sorted(arquivos.items()):
        try:
            igual = _sha256(raiz / rel) == soma
        except OSError:
            igual = False
        if not igual:
            diferentes.append(rel)
    return {"original": not diferentes, "lista": True, "diferentes": diferentes}


def estado():
    """O resultado da conferência, calculado uma vez por processo."""
    if "estado" not in _CACHE:
        _CACHE["estado"] = conferir()
    return _CACHE["estado"]


def alterada():
    return not estado()["original"]




ICONE = (u'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
         u'<rect x="4" y="4" width="24" height="24" rx="4" fill="#808080"/></svg>')
_FORA = ("henrique-braga.jpg", "local-suite-vidros-v2.png", "forge-hero.png", "Anton-Regular.ttf",
         "favicon.ico", "favicon.png")
_ICONES = ("favicon.svg", "icone.svg")
_AVATAR = "/api/roteiro/avatar/"

CSS = (u"\n.ls-cena,.ls-icone,.tool-icon,.cg-fundo,.cg-marca,.cfg-cards .ic,.rt-portrait,.rv-cover img,"
       u".md-feixe,.md-visual,.md-simbolo,.md-fer .ic,.portal-arte,.portal-cosmos,.portal-assinatura"
       u"{display:none!important}\n.rt-launch{background:#333!important;color:#fff!important;font-size:22px!important}"
       u"\n.md-tit h1{font-size:40px!important;font-weight:600!important}\n")

# GUARDA: vermelho e os avisos continuam com cor; sem ela uma falha passa despercebida.
_ALERTA = re.compile(r"perigo|aviso|warn|erro|alert|danger", re.I)
_DECLARACAO = re.compile(r"([-\w]+)(\s*:\s*)([^{};]*)(?=[;}]|$)")
_COR = re.compile(r"url\([^)]*\)|(?<![\w&-])#([0-9a-fA-F]{3,8})\b"
                  r"|\b(rgba?\(\s*)(\d{1,3})(\s*[, ]\s*)(\d{1,3})(\s*[, ]\s*)(\d{1,3})")
_FONTE_CURTA = re.compile(r"^(.*?(?:\d(?:px|r?em|pt|%|[dls]?v[wh])|\))(?:\s*/\s*[\w.%]+)?\s+)(.+)$", re.S)
_MONO = re.compile(r"mono|consolas|menlo|courier", re.I)
_ESTILO = re.compile(r"(<style\b[^>]*>)((?:[^<]|<(?!/?style\b|/?script\b))*)(</style>)", re.I)


def _cinza(r, g, b):
    """O cinza de mesma luminância relativa: o contraste do texto não muda."""
    h, _l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    if s >= .35 and (h <= .042 or h >= .958):
        return r, g, b
    y = sum(p * (c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4)
            for p, c in ((.2126, r / 255.0), (.7152, g / 255.0), (.0722, b / 255.0)))
    v = int(round(255 * (12.92 * y if y <= .0031308 else 1.055 * y ** (1 / 2.4) - .055)))
    return v, v, v


def _trocar_cor(m):
    if m.group(1):
        h = m.group(1)
        if len(h) in (3, 4):
            r, g, b, a = [int(c * 2, 16) for c in h[:3]] + [h[3:] * 2]
        elif len(h) in (6, 8):
            r, g, b, a = [int(h[i:i + 2], 16) for i in (0, 2, 4)] + [h[6:]]
        else:
            return m.group(0)
        return "#%02x%02x%02x%s" % (_cinza(r, g, b) + (a,))
    if m.group(2):
        r, g, b = _cinza(*(min(255, int(m.group(i))) for i in (3, 5, 7)))
        return "%s%d%s%d%s%d" % (m.group(2), r, m.group(4), g, m.group(6), b)
    return m.group(0)


def _familia(valor):
    if not valor.strip() or re.match(r"\s*(inherit|initial|unset|var\()", valor):
        return valor
    return "monospace" if _MONO.search(valor) else "Arial,sans-serif"


def _declaracao(m):
    nome, meio, valor = m.groups()
    baixo = nome.lower()
    if baixo == "font-family" or baixo.startswith("--font") or baixo == "--mono":
        return nome + meio + _familia(valor)
    if baixo == "font":
        curta = _FONTE_CURTA.match(valor)
        if curta:
            valor = curta.group(1) + _familia(curta.group(2))
        return nome + meio + valor
    if _ALERTA.search(baixo):
        return m.group(0)
    return nome + meio + _COR.sub(_trocar_cor, valor)


@functools.lru_cache(maxsize=256)
def neutralizar_css(css):
    return _DECLARACAO.sub(_declaracao, css)


def neutralizar_html(pagina):
    pagina = _ESTILO.sub(lambda m: m.group(1) + neutralizar_css(m.group(2)) + m.group(3), pagina)
    extra = u"<style>%s</style>" % CSS
    fim = pagina.lower().rfind(u"</head>")
    return pagina[:fim] + extra + pagina[fim:] if fim >= 0 else extra + pagina


def substituto(caminho):
    """(código, tipo, corpo) do que a cópia alterada responde no lugar da arte, ou None."""
    nome = caminho.rsplit("/", 1)[-1]
    if nome in _ICONES:
        return 200, "image/svg+xml", ICONE.encode("utf-8")
    if nome in _FORA or caminho.startswith(_AVATAR):
        return 404, "text/plain; charset=utf-8", b""
    return None


def neutralizar(tipo, corpo):
    """O corpo de uma resposta HTML ou CSS com a aparência neutra; outros tipos voltam iguais."""
    base = (tipo or "").split(";")[0].strip().lower()
    funcao = {"text/html": neutralizar_html, "text/css": neutralizar_css}.get(base)
    if funcao is None:
        return corpo
    try:
        return funcao(corpo.decode("utf-8")).encode("utf-8")
    except UnicodeDecodeError:
        return corpo


class Neutro:
    """Camada ASGI da cópia alterada: tira a arte e a paleta das telas e das folhas de estilo."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in ("GET", "POST"):
            return await self.app(scope, receive, send)
        troca = substituto(scope["path"])
        if troca:
            codigo, tipo, corpo = troca
            await send({"type": "http.response.start", "status": codigo, "headers": [
                (b"content-type", tipo.encode()), (b"content-length", str(len(corpo)).encode()),
                (b"cache-control", b"no-store")]})
            return await send({"type": "http.response.body", "body": corpo})
        # GUARDA: sem If-None-Match a folha de estilo colorida que ficou no cache não volta por 304.
        scope = dict(scope, headers=[(k, v) for k, v in scope["headers"]
                                     if k.lower() not in (b"if-none-match", b"if-modified-since",
                                                          b"accept-encoding", b"range")]
                     if scope["path"].endswith(".css") or b"text/html" in dict(scope["headers"]).get(b"accept", b"")
                     else scope["headers"])
        inicio, partes = None, []

        async def enviar(msg):
            nonlocal inicio
            if msg["type"] == "http.response.start":
                cab = {k.lower(): v for k, v in msg.get("headers") or []}
                tipo = cab.get(b"content-type", b"").decode("latin-1").lower()
                if (tipo.startswith(("text/html", "text/css")) and b"content-encoding" not in cab
                        and not cab.get(b"content-disposition", b"").lower().startswith(b"attachment")
                        and msg["status"] != 206):
                    inicio = msg
                    return
                return await send(msg)
            if inicio is None or msg["type"] != "http.response.body":
                return await send(msg)
            partes.append(msg.get("body") or b"")
            if msg.get("more_body"):
                return
            tipo = dict((k.lower(), v) for k, v in inicio["headers"])[b"content-type"].decode("latin-1")
            corpo = neutralizar(tipo, b"".join(partes))
            cabecalhos = [(k, v) for k, v in inicio["headers"]
                          if k.lower() not in (b"content-length", b"etag", b"last-modified", b"cache-control")]
            cabecalhos += [(b"content-length", str(len(corpo)).encode()), (b"cache-control", b"no-store")]
            await send(dict(inicio, headers=cabecalhos))
            await send({"type": "http.response.body", "body": corpo})

        return await self.app(scope, receive, enviar)


def montar(app):
    """Liga a camada neutra só quando a cópia é alterada."""
    if alterada():
        app.add_middleware(Neutro)
        return True
    return False
