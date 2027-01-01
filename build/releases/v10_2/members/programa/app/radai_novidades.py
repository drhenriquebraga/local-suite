"""As novidades de cada versão: o que mudou, com imagem, e a última versão já vista nesta estação."""
import json
import re
from functools import lru_cache
from pathlib import Path

import radai_config as config
import radai_original


ROTA_API = "/api/novidades"
DATA = Path(__file__).resolve().parent / "data"
ARQUIVO = "novidades.json"
ESQUEMA = "local-suite-novidades/1"
ARQUIVO_VISTA = "local-suite-novidades-vista.json"
ITENS_DA_PAGINA = 24
NOME_DA_IMAGEM = re.compile(r"(?:(?:\.\./)?(ajuda-tasks)/)?(\w[\w.-]*(\.webp|\.png))")
TIPOS = {".webp": "image/webp", ".png": "image/png"}


@lru_cache(maxsize=1)
def _versoes(pasta):
    dados = json.loads((pasta / ARQUIVO).read_text(encoding="utf8"))
    if dados["esquema"] != ESQUEMA:
        raise ValueError(ARQUIVO)
    return dados["versoes"]


def imagem_do_item(ident):
    """(arquivo, tipo) da imagem do item, pelo nome escrito no arquivo de novidades; None se não houver."""
    for versao in _versoes(DATA):
        for item in versao["itens"]:
            nome = item["id"] == ident and NOME_DA_IMAGEM.fullmatch(item.get("imagem") or "")
            if nome:
                return DATA / (nome[1] or "novidades") / nome[2], TIPOS[nome[3]]
    return None


def _na_lingua(pagina, lingua):
    """A página numa língua só, com o que é clínico primeiro. O texto que falta sai em inglês."""
    def texto(item, campo):
        textos = item.get(campo) or {}
        return textos.get(lingua) or textos.get("en") or ""
    itens = sorted(pagina["itens"], key=lambda i: not i.get("clinico"))[:ITENS_DA_PAGINA]
    return {"versao": pagina["versao"], "data": pagina["data"],
            "itens": [{"id": i["id"], "titulo": texto(i, "titulo"), "texto": texto(i, "texto"), "alt": texto(i, "alt"),
                       "imagem": i.get("imagem") or "", "onde": i.get("onde") or ""} for i in itens]}


class Registro:
    def __init__(self, caminho=None):
        self.cfg = Path(caminho or config.caminho_padrao())
        self.arquivo = self.cfg.with_name(ARQUIVO_VISTA)

    def vista(self):
        try:
            return str(json.loads(self.arquivo.read_text(encoding="utf8"))["versao"])
        except (OSError, ValueError, KeyError, TypeError):
            return ""

    def gravar(self, versao):
        config._gravar_bytes(self.arquivo, json.dumps({"versao": versao}).encode("utf8"))

    def _ja_usava(self):
        import radai_consent
        import radai_roteiro
        return bool(self.vista() or radai_roteiro.ler_marca(self.cfg).split("#")[0].strip()
                    or any(self.cfg.with_name(n).exists() for n in (radai_roteiro.ARQUIVO_DICAS, radai_roteiro.ARQUIVO_FALAS))
                    or any((radai_consent._caminho().parent / "historico").glob("*.json")))

    def momento(self, instalada, versoes):
        """chegou: a janela abre sozinha, uma vez por versão. estreia: instalação nova, que só guarda a versão."""
        import radai_version
        if not any(v["versao"] == instalada for v in versoes) or not radai_version._maior(instalada, self.vista()):
            return ""
        return "chegou" if self._ja_usava() else "estreia"


def botao(classe="ui-bt"):
    """O botão que abre a janela na versão instalada. Serve em qualquer tela da suíte."""
    return '<button type="button" class="%s" data-radai-novidades data-radai-frase>Novidades das versões</button>' % classe


def montar(app, caminho=None):
    from fastapi import Request
    from fastapi.responses import FileResponse, JSONResponse
    from starlette.routing import Match
    import radai_consent
    import radai_delivery
    import radai_languages
    import radai_roteiro
    import radai_version

    registro = Registro(caminho)
    sem_cache = {"Cache-Control": "no-store"}

    def tela(url):
        """O endereço do item, só quando a tela existe nesta estação."""
        if not re.fullmatch(r"/(?!/)[\w./?=&#%-]*", url):
            return ""
        if url.startswith("/neuro/") and not (getattr(app.state, "neuro_plugin_mount", None) or {}).get("mounted"):
            return "/config#ps_neuro"
        pedido = {"type": "http", "method": "GET", "path": re.split("[?#]", url)[0]}
        return url if any(r.matches(pedido)[0] == Match.FULL for r in app.routes) else ""

    @app.get(ROTA_API)
    def novidades(idioma: str = ""):
        lingua = radai_languages.canonico(idioma) or radai_languages.padrao_efetivo()
        instalada = radai_delivery.carimbo()["versao"]
        telas = lru_cache(maxsize=None)(tela)
        try:
            versoes = [_na_lingua(v, lingua) for v in _versoes(DATA)
                       if not instalada or not radai_version._maior(v["versao"], instalada)]
            for item in (i for v in versoes for i in v["itens"]):
                item.update(imagem=item["imagem"] and "%s/imagem/%s" % (ROTA_API, item["id"]), onde=telas(item["onde"]))
            momento = registro.momento(instalada, versoes)
        except (OSError, ValueError, KeyError, TypeError):
            return JSONResponse({"ok": False}, status_code=503, headers=sem_cache)
        if momento == "estreia":
            # GUARDA: gravado aqui e não a pedido da tela. Se a resposta se perde, quem é novo veria a página na segunda vez.
            try:
                registro.gravar(instalada)
            except OSError:
                pass
        pacote = radai_version.pacote_de_novidades()
        if pacote and "itens" in pacote:
            pacote = _na_lingua(pacote, lingua)
        return JSONResponse({"ok": True, "idioma": lingua, "instalada": instalada, "momento": momento, "versoes": versoes,
                             "guia": not radai_roteiro.visto(radai_roteiro.ler_marca(registro.cfg)), "pacote": pacote},
                            headers=sem_cache)

    @app.get(ROTA_API + "/imagem/{ident}")
    def imagem(ident: str):
        try:
            arquivo, tipo = imagem_do_item(ident)
            if not arquivo.is_file():
                raise FileNotFoundError(ident)
        except (OSError, ValueError, KeyError, TypeError):
            return JSONResponse({"ok": False}, status_code=404)
        return FileResponse(arquivo, media_type=tipo, headers={"Cache-Control": "no-cache"})

    @app.post(ROTA_API + "/vista")
    async def vista(request: Request):
        if (request.headers.get("sec-fetch-site") == "cross-site" or
                request.headers.get("origin", str(request.base_url).rstrip("/")).rstrip("/") != str(request.base_url).rstrip("/")):
            return JSONResponse({"ok": False}, status_code=403)
        if not radai_consent.aceito():
            return JSONResponse({"ok": False}, status_code=409)
        instalada = radai_delivery.carimbo()["versao"]
        try:
            bruto = await request.body()
            if len(bruto) > 256 or not instalada or json.loads(bruto)["versao"] != instalada:
                raise ValueError("versao")
            registro.gravar(instalada)
        except (ValueError, KeyError, TypeError):
            return JSONResponse({"ok": False}, status_code=422)
        except OSError:
            return JSONResponse({"ok": False}, status_code=503)
        return JSONResponse({"ok": True}, headers=sem_cache)

    return app


def _peca():
    # GUARDA: fica dentro da página para a janela não depender de mais uma resposta do servidor. Sem os dois arquivos
    # a suíte abre do mesmo jeito, só sem a janela.
    try:
        css, js = ((DATA / nome).read_text(encoding="utf8") for nome in ("novidades-suite.css", "novidades-suite.js"))
    except OSError:
        return ""
    js = js.replace("@M_ALTERADA@", json.dumps(radai_original.M_ATUALIZAR, ensure_ascii=False))
    return '<style id="radai-novidades-css">%s</style><script id="radai-novidades-js">%s</script>' % (css, js)


PARA_A_CASCA = _peca()
