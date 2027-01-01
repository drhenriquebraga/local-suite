"""Guia da estação e uma dica por abertura interativa do motor local."""
import json
from functools import lru_cache
from pathlib import Path
from threading import RLock
from uuid import uuid4

import radai_config as config


CHAVE = "GUIA_VISTO"
VERSAO_DO_GUIA = "2"
ROTA_API = "/api/roteiro"
MARCA = "radai-roteiro-js"
DATA = Path(__file__).resolve().parent / "data"
ARQUIVO_DICAS = "local-suite-dicas-vistas.json"
ARQUIVO_FALAS = "local-suite-falas-vistas.json"


DESTINOS = {
    "fast": "/config#ps_fast", "liver": "/lote", "jpeg": "/bridge/laudo",
    "destination": "/lote", "custom": "/lote", "neck": "/lote", "motion": "/lote",
    "bolus": "/bolus/gerar", "cns": "/lote", "nidus": "/neuro/nidus",
    "compare": "/contourlab/editor?comparar=1", "video": "/contourlab/editor", "names": "/config#ps_estruturas",
    "protocols": "/config#ps_estruturas", "overnight": "/vigia", "stations": "/vigia",
    "queue": "/vigia", "transfer": "/config", "offline": "", "references": "/bibliografia",
    "plugins": "", "glioma": "/neuro/glioma", "metastasis": "/neuro/metastasis",
    "anatomy": "/neuro/anatomia", "nodules": "/lote", "brachy": "/bolus/aplicador",
    "disc": "/bridge/laudo", "mold": "/bolus/gerar", "meningioma": "/neuro/meningioma", "breast_nodes": "/lote",
}

PASSOS = (
    {"rota": "/", "alvo": "", "titulo": "welcome", "texto": "greeting"},
    {"rota": "/bridge/laudo", "alvo": "", "nome": "DicomBridge", "dica": "jpeg"},
    {"rota": "/lote", "alvo": "", "titulo": "run", "texto": "runbody"},
    {"rota": "/config", "fragmento": "ps_fast", "alvo": 'a[href="#ps_fast"]',
     "titulo": "fast", "dica": "fast", "imagem": "/api/fast/preview/thorax/2"},
    {"rota": "/contourlab/editor?comparar=1", "alvo": "", "titulo": "compare", "dica": "compare"},
    {"rota": "/contourlab/editor", "alvo": "", "nome": "3D", "dica": "video"},
    {"rota": "/vigia", "alvo": "", "titulo": "night", "dica": "overnight"},
)


@lru_cache(maxsize=1)
def _catalogo():
    return json.loads((DATA / "dicas-suite.json").read_text(encoding="utf8"))


@lru_cache(maxsize=1)
def _falas():
    return json.loads((DATA / "falas-suite.json").read_text(encoding="utf8"))


@lru_cache(maxsize=1)
def _guias():
    """As frases do guia por tela, em português, e a tradução de cada uma por língua."""
    import radai_languages
    telas = json.loads((DATA / "guias-telas.json").read_text(encoding="utf8"))
    try:
        listas = json.loads((DATA / "guias-telas-linguas.json").read_text(encoding="utf8"))
    except (OSError, ValueError):
        listas = {}
    base = listas.get("pt") or []
    # GUARDA: lista de outro tamanho está fora de ordem, e cada frase sairia no lugar da outra. Essa língua fica em português.
    return telas, {radai_languages.canonico(c) or c: {p: t for p, t in zip(base, lista) if t}
                   for c, lista in listas.items() if c != "pt" and len(lista) == len(base)}


def guias_na_lingua(lingua):
    """O guia de cada tela na língua pedida e a língua em que ele saiu. Frase sem tradução sai em português."""
    telas, linguas = _guias()
    textos = linguas.get(lingua) or {}
    return {tela: [textos.get(f, f) for f in frases] for tela, frases in telas.items()}, lingua if textos else "pt-BR"


def falas_na_lingua(lingua):
    """As falas com o texto em uma língua só. A que não tem tradução sai em inglês."""
    dados = _falas()
    saida = {}
    for ident, regra in dados["falas"].items():
        for cod in (lingua, "en", "pt-BR"):
            texto = dados["textos"].get(cod, {}).get(ident)
            if texto:
                break
        else:
            continue
        saida[ident] = dict(regra, idioma=cod, texto=texto["texto"], detalhe=texto.get("detalhe", ""))
        if "respostas" in regra:
            saida[ident]["respostas"] = [dict(r, texto=t) for r, t in zip(regra["respostas"], texto["respostas"])]
    return saida


def visto(valor):
    return str(valor or "").split("#")[0].strip() == VERSAO_DO_GUIA


def ler_marca(caminho=None):
    return config.ler_arquivo(caminho or config.caminho_padrao())[1].get(CHAVE, "")


def gravar_marca(caminho=None):
    return config.escrever(caminho or config.caminho_padrao(), {CHAVE: VERSAO_DO_GUIA})


class Sessao:
    def __init__(self, caminho=None):
        self.cfg = Path(caminho or config.caminho_padrao())
        self.historico = self.cfg.with_name(ARQUIVO_DICAS)
        self.falas = self.cfg.with_name(ARQUIVO_FALAS)
        self.trava = RLock()
        self.id = uuid4().hex
        self.dono = None
        self.encerrada = False
        self.reserva = None
        self.convite = None

    def convidar_reabertura(self):


        with self.trava:
            self.convite = uuid4().hex
            return self.convite

    def habilitadas(self):
        valor = config.ler_arquivo(self.cfg)[1].get("DICAS_AO_INICIAR", "1")
        return valor.split("#")[0].strip() != "0"

    @staticmethod
    def _lista(arquivo, validos):
        try:
            ids = json.loads(arquivo.read_text(encoding="utf8"))
            if isinstance(ids, list):
                return [i for i in ids if isinstance(i, str) and i in validos]
        except (FileNotFoundError, json.JSONDecodeError, UnicodeError):
            pass
        return []

    def lidos(self):
        return self._lista(self.historico, DESTINOS)

    def falas_vistas(self):
        return self._lista(self.falas, [i for i, f in _falas()["falas"].items() if f.get("vez") == "unica"])

    def dica(self):
        if not self.habilitadas():
            self.encerrada = True
            return {"tipo": "nada"}
        if self.reserva is None:
            historico = self.lidos()
            restantes = [i for i in DESTINOS if i not in historico]
            if not restantes:
                restantes = [i for i in DESTINOS if i != historico[-1]]
            self.reserva = restantes[0]
        return {"tipo": "dica", "id": self.reserva, "url": DESTINOS[self.reserva]}

    def agir(self, acao, aba, ident=None):
        with self.trava:
            if acao == "preferencia":
                if not isinstance(ident, bool):
                    raise ValueError("preferencia")
                ok, erro = config.escrever(self.cfg, {"DICAS_AO_INICIAR": "1" if ident else "0"})
                if not ok:
                    raise OSError(erro)
                if not ident and self.reserva is not None:
                    self.encerrada = True
                return {"mostrar": ident}
            if acao == "estado":
                return {"visto": visto(ler_marca(self.cfg)), "mostrar": self.habilitadas()}
            if acao == "fala_vista":
                if not isinstance(ident, str) or _falas()["falas"].get(ident, {}).get("vez") != "unica":
                    raise ValueError("fala")
                vistas = self.falas_vistas()
                if ident not in vistas:
                    config._gravar_bytes(self.falas, json.dumps(vistas + [ident]).encode("utf8"))
                return {"ok": True}
            if not isinstance(aba, str) or not (8 <= len(aba) <= 80) or not aba.isascii():
                raise ValueError("aba")
            if acao == "inicio" and self.convite and ident == self.convite:
                self.dono, self.encerrada, self.reserva, self.convite = aba, False, None, None
            if self.encerrada or self.dono not in (None, aba):
                return {"tipo": "nada"}
            if acao == "inicio":
                self.dono = aba
                if not visto(ler_marca(self.cfg)):
                    return {"tipo": "guia"}
                return self.dica()
            if self.dono != aba:
                return {"tipo": "nada"}
            if acao == "concluir":
                ok, erro = gravar_marca(self.cfg)
                if not ok:
                    raise OSError(erro)
                return self.dica()
            if acao == "exibida" and self.reserva and ident == self.reserva:
                historico = self.lidos()
                if all(i in historico for i in DESTINOS):
                    historico = []
                if ident not in historico:
                    historico.append(ident)
                config._gravar_bytes(self.historico, json.dumps(historico).encode("utf8"))
                self.encerrada = True
                return {"ok": True}
            raise ValueError("acao")


def montar(app, caminho=None):
    from fastapi import Request
    from fastapi.responses import FileResponse, JSONResponse
    import radai_consent
    import radai_languages

    sessao = Sessao(caminho)
    app.state.radai_convite_guia = sessao.convidar_reabertura
    sem_cache = {"Cache-Control": "no-store"}

    @app.get("/api/roteiro/interface")
    def interface(idioma: str = ""):
        lingua = radai_languages.canonico(idioma) or radai_languages.padrao_efetivo()
        dados = _catalogo().get(lingua, _catalogo()["en"])
        return JSONResponse(dict(dados, passos=PASSOS, sessao=sessao.id, idioma=lingua),
                            headers=sem_cache)

    @app.get("/api/roteiro/falas")
    def falas(idioma: str = ""):
        try:
            textos = falas_na_lingua(radai_languages.canonico(idioma) or radai_languages.padrao_efetivo())
        except (OSError, ValueError, KeyError):
            return JSONResponse({"ok": False}, status_code=503)
        try:
            vistas = sessao.falas_vistas()
        except OSError:
            vistas = []
        return JSONResponse({"falas": textos, "vistas": vistas, "dicas": sessao.habilitadas(), "sessao": sessao.id},
                            headers=sem_cache)

    @app.get("/api/roteiro/avatar/{nome}")
    def avatar(nome: str):
        if nome not in ("avatar", "boas-vindas", "dicas", "atualizar"):
            return JSONResponse({"ok": False}, status_code=404)
        return FileResponse(DATA / ("guia-" + nome + ".webp"), media_type="image/webp",
                            headers={"Cache-Control": "no-cache"})

    @app.get("/api/roteiro/telas")
    def guias_das_telas(idioma: str = ""):
        telas, lingua = guias_na_lingua(radai_languages.canonico(idioma) or radai_languages.padrao_efetivo())
        return JSONResponse(telas, headers={"Cache-Control": "no-cache", "Content-Language": lingua})

    @app.get("/api/roteiro/interface.js")
    def script():
        return FileResponse(DATA / "roteiro-suite.js", media_type="text/javascript",
                            headers={"Cache-Control": "no-cache"})

    @app.get("/api/roteiro/estilo.css")
    def estilo():
        return FileResponse(DATA / "roteiro-suite.css", media_type="text/css",
                            headers={"Cache-Control": "no-cache"})

    @app.post(ROTA_API)
    async def roteiro(request: Request):
        if (request.headers.get("sec-fetch-site") == "cross-site" or
                request.headers.get("origin", str(request.base_url).rstrip("/")).rstrip("/") != str(request.base_url).rstrip("/")):
            return JSONResponse({"ok": False}, status_code=403)
        if not radai_consent.aceito():
            return JSONResponse({"ok": False}, status_code=409)
        try:
            bruto = await request.body()
            if len(bruto) > 1024:
                raise ValueError("size")
            dados = json.loads(bruto)
            if not isinstance(dados, dict):
                raise ValueError("request")
            if dados.get("sessao") != sessao.id:
                return JSONResponse({"ok": False}, status_code=409)
            resposta = sessao.agir(dados.get("acao", "estado"), dados.get("aba"), dados.get("valor"))
            if resposta.get("tipo") == "dica":
                url = resposta["url"]
                if url.startswith("/neuro/") and not (
                        getattr(app.state, "neuro_plugin_mount", None) or {}).get("mounted"):
                    resposta["url"] = "/config#ps_neuro"
            return JSONResponse(dict(resposta, versao=VERSAO_DO_GUIA), headers=sem_cache)
        except (ValueError, TypeError):
            return JSONResponse({"ok": False}, status_code=422)
        except OSError:
            return JSONResponse({"ok": False}, status_code=503)

    return app


PARA_A_CASCA = ('<link rel="stylesheet" href="/api/roteiro/estilo.css">'
                '<script id="radai-roteiro-js" src="/api/roteiro/interface.js" defer></script>')
