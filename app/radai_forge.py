# -*- coding: utf-8 -*-
"""The Forge na Local Suite: abre o servidor local da Forge e chama o download e o bundle offline dela.

A The Forge é um app próprio, servido em 127.0.0.1 pelo Python da suíte. A suíte só o encontra,
sobe o servidor quando preciso e repassa dois pedidos: baixar acervos de TC e montar o bundle
para levar a uma estação sem internet. Os dados ficam na raiz FORGE_RT_DADOS, ao lado da suíte.
"""
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from html import escape
from pathlib import Path

PORTA = 8765
PASTA = "forge"
MARCA = "forge_servidor.py"
NOME = u"The Forge"
FRASE = (u"Monte coortes de TC, desenhe estruturas com guias de modelos abertos e prepare o "
         u"treino de modelos de contorno. Importe TCs locais ou baixe acervos públicos.")
AVISO = u"Toda saída de IA é rascunho sujeito a revisão médica."
TAMANHOS = (u"Tamanhos: o TotalSegmentator inteiro tem 23,6 GB em zip; o atlas cardíaco "
            u"aberto, 70 MB.")
SO_ONLINE = (u"As TCs da The Forge baixam só online, pelo app, direto dos repositórios. "
             u"Para uma estação sem internet, monte o bundle aqui e leve.")
ARTES = {"forge-hero.png": "image/png", "icone.svg": "image/svg+xml"}

_APP = Path(__file__).resolve().parent


class ForgeIndisponivel(RuntimeError):
    pass


def pasta_app():
    """A pasta da The Forge, pela marca forge_servidor.py: RADAI_FORGE_APP ou a subpasta forge/ da suíte."""
    for candidata in (os.environ.get("RADAI_FORGE_APP"), _APP / PASTA):
        if candidata and (Path(candidata) / MARCA).is_file() and (Path(candidata) / "web" / "index.html").is_file():
            return Path(candidata)
    return None


def instalada():
    return pasta_app() is not None


def versao():
    p = pasta_app()
    if p is None:
        return u""
    m = re.search(r'^VERSAO\s*=\s*"([^"]+)"', (p / MARCA).read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else u""


def _estacao():
    """A suíte instalada tem radai_watcher.py e o Python embarcado lado a lado."""
    return (_APP / "radai_watcher.py").is_file() and (_APP / "python" / "python.exe").is_file()


def raiz_dados():
    """FORGE_DADOS, ou FORGE_RT_DADOS ao lado da LOCAL_SUITE numa estação instalada."""
    env = os.environ.get("FORGE_DADOS")
    if env:
        return Path(env)
    # GUARDA: fora da estação (rodando da oficina) não há raiz padrão; criar uma ao lado do app poria TC no Drive.
    if not _estacao():
        return None
    return _APP.parent / "FORGE_RT_DADOS"


def _arquivo_da_porta():
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ForgeRT" / "forge-porta.txt"


def _estado(url, timeout=1.5):
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/estado", timeout=timeout) as r:
            dados = json.loads(r.read().decode("utf-8"))
        return dados if isinstance(dados, dict) and dados.get("versao") else None
    except (OSError, ValueError):
        return None


def endereco():
    """O endereço da The Forge que responde agora, ou vazio."""
    candidatas = []
    try:
        candidatas.append(_arquivo_da_porta().read_text(encoding="utf-8").strip())
    except OSError:
        pass
    candidatas.append("http://127.0.0.1:%d/" % PORTA)
    for url in candidatas:
        if re.match(r"^http://127\.0\.0\.1:\d+/?$", url or "") and _estado(url):
            return url.rstrip("/") + "/"
    return u""


def garantir(espera=25.0):
    """Devolve o endereço da The Forge, subindo o servidor com o Python da suíte se ele não estiver no ar."""
    url = endereco()
    if url:
        return url
    app = pasta_app()
    if app is None:
        raise ForgeIndisponivel(u"A The Forge não está instalada nesta estação.")
    dados = raiz_dados()
    if dados is None:
        raise ForgeIndisponivel(u"Sem raiz de dados da The Forge. Informe FORGE_DADOS.")
    (dados / "acervo").mkdir(parents=True, exist_ok=True)
    ambiente = dict(os.environ, FORGE_DADOS=str(dados), PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    log = open(dados / "forge_servidor.log", "a", encoding="utf-8")
    try:
        subprocess.Popen([sys.executable, "-B", str(app / MARCA), "--porta", str(PORTA)],
                         stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=str(app),
                         env=ambiente, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    finally:
        log.close()
    limite = time.monotonic() + espera
    while time.monotonic() < limite:
        url = endereco()
        if url:
            return url
        time.sleep(0.4)
    raise ForgeIndisponivel(u"A The Forge não respondeu. Veja forge_servidor.log na pasta de dados dela.")


def _pedir(url, rota, corpo):
    pedido = urllib.request.Request(url.rstrip("/") + rota, data=json.dumps(corpo).encode("utf-8"), method="POST",
                                    headers={"Content-Type": "application/json", "X-Forge-Acao": "1"})
    try:
        with urllib.request.urlopen(pedido, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            erro = json.loads(e.read().decode("utf-8")).get("erro")
        except ValueError:
            erro = None
        raise ForgeIndisponivel(erro or (u"A The Forge recusou o pedido (HTTP %d)." % e.code))


def bundle_offline(destino=u""):
    """Abre o Forge-Offline.ps1 -Montar pela própria The Forge, que confere destino e acervos."""
    url = garantir()
    corpo = {"destino": destino} if destino else {}
    return _pedir(url, "/api/acervo/bundle_offline", corpo)




def _frase(texto):
    return u'<span data-radai-frase>%s</span>' % escape(texto)


def controls():
    """Painel da The Forge em Configurações > Plugins e bundles."""
    if not instalada():
        return u'<p class="pi-muted">' + _frase(u"A The Forge não está instalada nesta estação.") + u'</p>'
    return (u'<p>' + _frase(SO_ONLINE) + u'</p><p class="pi-muted">' + _frase(TAMANHOS) + u'</p>'
            u'<div class="pi-actions">'
            u'<button type="button" class="ui-bt pri" id="forge-baixar">' + _frase(u"Baixar TCs na The Forge") + u'</button>'
            u'<a class="ui-bt" href="/forge">' + _frase(u"Abrir a The Forge") + u'</a>'
            u'</div>'
            u'<label class="forge-destino"><span>' + _frase(u"Destino do bundle offline (de preferência um disco externo)") +
            u'</span><input type="text" id="forge-destino" spellcheck="false" autocomplete="off"></label>'
            u'<div class="pi-actions"><button type="button" class="ui-bt" id="forge-montar">' +
            _frase(u"Montar bundle para levar offline") + u'</button></div>'
            u'<p class="pi-feedback" id="forge-retorno" role="status" hidden></p>')


def scripts():
    return u'''<style>.forge-destino{display:grid;gap:6px;margin:14px 0 6px}.forge-destino input{max-width:520px}</style>
<script>
(() => {
 'use strict';
 const retorno = document.getElementById('forge-retorno');
 if (!retorno) return;
 const avisar = t => {retorno.hidden = false; retorno.textContent = t;};
 async function pedir(rota, corpo) {
   const r = await fetch(rota, {method:'POST', mode:'same-origin', credentials:'same-origin', cache:'no-store',
     headers:{'Content-Type':'application/json','X-Radai-Forge':'1'}, body:JSON.stringify(corpo || {})});
   const d = await r.json().catch(() => ({}));
   if (!r.ok || !d.ok) throw new Error(d.erro || ('HTTP ' + r.status));
   return d;
 }
 document.getElementById('forge-baixar').addEventListener('click', async () => {
   avisar('…');
   try { const d = await pedir('/api/forge/abrir'); window.open(d.url + '#/acervo', '_blank', 'noopener'); retorno.hidden = true; }
   catch (e) { avisar(e.message); }
 });
 document.getElementById('forge-montar').addEventListener('click', async () => {
   avisar('…');
   try { const d = await pedir('/api/forge/bundle_offline', {destino: document.getElementById('forge-destino').value.trim()});
         avisar(d.destino); }
   catch (e) { avisar(e.message); }
 });
})();</script>'''


def pagina():
    import radai_menu
    import radai_ui
    v = versao()
    corpo = (u'<figure class="forge-hero"><img src="/forge/arte/forge-hero.png" alt="" decoding="async"></figure>'
             + radai_ui.alerta(_frase(AVISO))
             + (u'<div class="pi-actions forge-acoes"><button type="button" class="ui-bt pri" id="forge-abrir">' +
                _frase(u"Abrir a The Forge") + u'</button>'
                u'<a class="ui-bt" href="/config#ps_forge">' + _frase(u"Baixar TCs e montar bundle offline") + u'</a></div>'
                u'<p class="pi-feedback" id="forge-retorno" role="status" hidden></p>'
                if instalada() else
                u'<p class="pi-muted">' + _frase(u"A The Forge não está instalada nesta estação.") + u'</p>')
             + (u'<p class="forge-versao">The Forge %s</p>' % escape(v) if v else u""))
    import radai_modules
    cabeca = radai_ui.cabeca_de_funcao(radai_ui.icone(u"obra"), NOME, FRASE,
                                       radai_modules.ajuda_do_modulo(u"forge"), u"forge")
    pag = (u'<!doctype html><html><head><meta charset="utf-8">'
           u'<meta name="viewport" content="width=device-width,initial-scale=1">'
           u'<title>The Forge · Local Suite</title><style>' + CSS + u'</style></head><body>'
           u'<main class="forge-pg">' + cabeca + corpo + u'</main>' + SCRIPT_PAGINA + u'</body></html>')
    return radai_ui.com_portao(radai_menu.aplicar(pag, u"forge"))


CSS = u'''
.forge-pg{max-width:1100px;margin:0 auto;padding:0 24px 40px}
.forge-hero{margin:18px 0;border-radius:16px;overflow:hidden;border:1px solid var(--line,#2a3a55);aspect-ratio:16/7;background:#05070c}
.forge-hero img{display:block;width:100%;height:100%;object-fit:cover}
.forge-acoes{display:flex;gap:12px;flex-wrap:wrap;margin:18px 0}
.forge-versao{color:var(--text-muted,#9aa8bd);font-size:.85em}
'''

SCRIPT_PAGINA = u'''<script>
(() => {
 'use strict';
 const b = document.getElementById('forge-abrir'), retorno = document.getElementById('forge-retorno');
 if (!b) return;
 b.addEventListener('click', async () => {
   b.disabled = true; retorno.hidden = false; retorno.textContent = '…';
   try {
     const r = await fetch('/api/forge/abrir', {method:'POST', mode:'same-origin', credentials:'same-origin',
       cache:'no-store', headers:{'Content-Type':'application/json','X-Radai-Forge':'1'}, body:'{}'});
     const d = await r.json().catch(() => ({}));
     if (!r.ok || !d.ok) throw new Error(d.erro || ('HTTP ' + r.status));
     window.open(d.url, '_blank', 'noopener'); retorno.hidden = true;
   } catch (e) { retorno.textContent = e.message; }
   finally { b.disabled = false; }
 });
})();</script>'''




def montar(app):
    from fastapi import Request
    from fastapi.responses import HTMLResponse, JSONResponse, Response

    def _local(request):
        cliente = (request.client.host if request.client else "") or ""
        return cliente in ("127.0.0.1", "::1", "localhost") and request.headers.get("x-radai-forge") == "1"

    @app.get("/forge", response_class=HTMLResponse)
    def _tela_forge():
        return pagina()

    @app.get("/forge/arte/{nome}")
    def _arte_forge(nome: str):
        p = pasta_app()
        if nome not in ARTES or p is None or not (p / "web" / "img" / nome).is_file():
            return Response(status_code=404)
        return Response(content=(p / "web" / "img" / nome).read_bytes(), media_type=ARTES[nome],
                        headers={"Cache-Control": "no-cache"})

    @app.post("/api/forge/abrir")
    def _abrir_forge(request: Request):
        if not _local(request):
            return JSONResponse({"ok": False, "erro": u"Pedido fora da estação."}, status_code=403)
        try:
            return {"ok": True, "url": garantir()}
        except ForgeIndisponivel as e:
            return JSONResponse({"ok": False, "erro": str(e)}, status_code=409)

    @app.post("/api/forge/bundle_offline")
    async def _bundle_forge(request: Request):
        if not _local(request):
            return JSONResponse({"ok": False, "erro": u"Pedido fora da estação."}, status_code=403)
        try:
            corpo = await request.json()
        except ValueError:
            corpo = {}
        destino = (corpo.get("destino") or u"").strip() if isinstance(corpo, dict) else u""
        try:
            return dict(bundle_offline(destino), ok=True)
        except ForgeIndisponivel as e:
            return JSONResponse({"ok": False, "erro": str(e)}, status_code=409)
    return app
