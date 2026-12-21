# -*- coding: utf-8 -*-
"""THE FORGE na Local Suite: abre o servidor local da Forge e chama o download e o bundle offline dela.

A THE FORGE é um app próprio, servido em 127.0.0.1 pelo Python da suíte. A suíte só o encontra,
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
import threading
import urllib.request
from html import escape
from pathlib import Path

PORTA = 8765
PASTA = "forge"
MARCA = "forge_servidor.py"
NOME = u"THE FORGE"
FRASE = (u"Monte coortes de TC, desenhe estruturas com guias de modelos abertos e prepare o "
         u"treino de modelos de contorno. Importe TCs locais ou baixe acervos públicos.")
AVISO = u"Toda saída de IA é rascunho sujeito a revisão médica."
TAMANHOS = (u"Tamanhos: o TotalSegmentator inteiro tem 23,6 GB em zip; o atlas cardíaco "
            u"aberto, 70 MB.")
SO_ONLINE = (u"As TCs da THE FORGE baixam só online, pelo app, direto dos repositórios. "
             u"Para uma estação sem internet, monte o bundle aqui e leve.")
ARTES = {"forge-hero.png": "image/png", "icone.svg": "image/svg+xml"}

_APP = Path(__file__).resolve().parent


class ForgeIndisponivel(RuntimeError):
    pass


def pasta_app():
    """A pasta da THE FORGE, pela marca forge_servidor.py: RADAI_FORGE_APP ou a subpasta forge/ da suíte."""
    oficina = _APP.parent / "forge/app" if _APP.name.lower() == "app" else None
    for candidata in (os.environ.get("RADAI_FORGE_APP"), _APP / PASTA, oficina):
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


_ABERTURA = threading.Lock()


def endereco():
    """O endereço da THE FORGE que responde agora, ou vazio."""
    candidatas = []
    try:
        candidatas.append(_arquivo_da_porta().read_text(encoding="utf-8").strip())
    except OSError:
        pass
    candidatas.append("http://127.0.0.1:%d/" % PORTA)
    for url in candidatas:
        if re.match(r"^http://127\.0\.0\.1:\d+/?$", url or ""):
            estado = _estado(url)
            if (estado and estado.get("versao") == versao() and estado.get("dados") and raiz_dados()
                    and Path(estado["dados"]).resolve() == raiz_dados().resolve()):
                return url.rstrip("/") + "/"
    return u""


def garantir(espera=25.0):
    """Devolve o endereço da THE FORGE, subindo o servidor com o Python da suíte se ele não estiver no ar."""
    with _ABERTURA:
        return _garantir(espera)


def _garantir(espera):
    url = endereco()
    if url:
        return url
    app = pasta_app()
    if app is None:
        raise ForgeIndisponivel(u"A THE FORGE não está instalada nesta estação.")
    dados = raiz_dados()
    if dados is None:
        raise ForgeIndisponivel(u"Sem raiz de dados da THE FORGE. Informe FORGE_DADOS.")
    dados = dados.resolve()
    if any(p.lower().startswith(("ai_projetos", "ai_bundles", "onedrive", "dropbox", "google drive",
                                 "googledrive", "icloud", "meu drive", "my drive")) for p in dados.parts):
        raise ForgeIndisponivel("Use uma pasta local fora de áreas sincronizadas.")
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
    raise ForgeIndisponivel(u"A THE FORGE não respondeu. Veja forge_servidor.log na pasta de dados dela.")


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
        raise ForgeIndisponivel(erro or (u"A THE FORGE recusou o pedido (HTTP %d)." % e.code))


def bundle_offline(destino=u""):
    """Solicita a montagem pela THE FORGE e acompanha o resultado em Acervos Públicos."""
    url = garantir()
    corpo = {"destino": destino} if destino else {}
    return _pedir(url, "/api/acervo/bundle_offline", corpo)




def _frase(texto):
    return u'<span data-radai-frase>%s</span>' % escape(texto)


def controls():
    """Painel da THE FORGE em Configurações > Plugins e bundles."""
    if not instalada():
        return u'<p class="pi-muted">' + _frase(u"A THE FORGE não está instalada nesta estação.") + u'</p>'
    return (u'<p>' + _frase(SO_ONLINE) + u'</p><p class="pi-muted">' + _frase(TAMANHOS) + u'</p>'
            u'<div class="pi-actions">'
            u'<button type="button" class="ui-bt pri" id="forge-baixar">' + _frase(u"Baixar TCs na THE FORGE") + u'</button>'
            u'<a class="ui-bt" href="/forge">' + _frase(u"Abrir a THE FORGE") + u'</a>'
            u'</div>'
            u'<label class="forge-destino"><span>' + _frase(u"Destino do bundle offline (de preferência um disco externo)") +
            u'</span><input type="text" id="forge-destino" spellcheck="false" autocomplete="off"></label>'
            u'<div class="pi-actions"><button type="button" class="ui-bt" id="forge-montar">' +
            _frase(u"Montar bundle para levar offline") + u'</button>'
            u'<a class="ui-bt" href="/forge#/publicos">' + _frase(u"Importar pacote offline") + u'</a></div>'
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
 document.getElementById('forge-baixar').addEventListener('click', () => {
   location.assign('/forge#/publicos');
 });
 document.getElementById('forge-montar').addEventListener('click', async () => {
   avisar('…');
   try { const d = await pedir('/api/forge/bundle_offline', {destino: document.getElementById('forge-destino').value.trim()});
         avisar(d.destino); }
   catch (e) { avisar(e.message); }
 });
})();</script>'''


def pagina():
    """O host só inicia a Forge local. O editor e os dados continuam na origem do servidor da Forge."""
    import radai_ui
    import radai_carregando
    import radai_porta
    import radai_roteiro
    return radai_ui.com_portao(PORTAL.replace("@CSS_ABERTURA@", radai_carregando.css_abertura())
                               .replace("</head>", radai_roteiro.PARA_A_CASCA + "</head>")
                               .replace("@ICONE_FORGE@", radai_porta.icone("forge")))


PORTAL = r"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>THE FORGE · Local Suite</title>
<link rel="icon" href="/favicon.svg">
<style>
@CSS_ABERTURA@
.cg-marca{color:#9ae4ff}
.cg-marca .ls-detalhe{stroke-width:1.8}
iframe{display:block;position:fixed;inset:0;width:100%;height:100%;border:0;background:#020917}
[hidden]{display:none!important}
a{font:inherit;color:var(--muted)}
a:hover,a:focus-visible{color:var(--text)}
</style></head><body>
<div class="cg-fundo" hidden aria-hidden="true"></div>
<main hidden>
 <div class="cg-marca" aria-hidden="true" hidden>@ICONE_FORGE@</div>
 <h1 class="cg-nome" translate="no" hidden>THE FORGE</h1>
 <div class="cg-linha"><div class="cg-st" role="status" aria-live="polite">Abrindo a THE FORGE…</div></div>
 <button type="button" class="cg-tentar" hidden>Tentar de novo</button>
 <a href="/" hidden>Voltar à Local Suite</a>
</main>
<iframe title="THE FORGE" hidden referrerpolicy="origin"></iframe>
<script>
(() => {
 const quadro = document.querySelector('iframe'), status = document.querySelector('[role=status]');
 const repetir = document.querySelector('button'), voltar = document.querySelector('a');
 const abertura = document.querySelector('main'), fundo = document.querySelector('.cg-fundo');
 const raiz = document.documentElement, endereco = new URL(location.href);
 const chave = 'suite.forge.abertura';
 let primeira = endereco.searchParams.get('origem') === 'home' && !location.hash;
 if (endereco.searchParams.has('origem')) {
   endereco.searchParams.delete('origem');
   history.replaceState(history.state, '', endereco);
 }
 try { primeira = primeira && !sessionStorage.getItem(chave); }
 catch (_) { primeira = false; }
 let origem = '', limite, espera, revelar, inicio, pronta = false;
 function limpar() {
   clearTimeout(limite); clearTimeout(espera); clearTimeout(revelar);
 }
 function mostrarEspera() {
   abertura.hidden = voltar.hidden = false;
   status.textContent = 'Aguardando o servidor local da THE FORGE…';
 }
 function falha(texto) {
   limpar();
   origem = ''; quadro.hidden = true; quadro.removeAttribute('src');
   abertura.hidden = repetir.hidden = voltar.hidden = false;
   raiz.classList.add('parou','pode-tentar');
   status.textContent = texto; repetir.focus();
 }
 function entrar() {
   limpar();
   if (primeira) {
     try { sessionStorage.setItem(chave, '1'); } catch (_) {}
     primeira = false;
   }
   abertura.hidden = fundo.hidden = true;
   quadro.hidden = false;
 }
 // Só a janela que acabamos de abrir pode sinalizar prontidão e retorno. Não trafegam casos aqui.
 window.addEventListener('message', e => {
   if (!origem || e.origin !== origem || e.source !== quadro.contentWindow) return;
   if (typeof e.data === 'string' && /^forge:guia:[a-z]*$/.test(e.data)) {
     document.body.dataset.guiaForge = e.data.slice('forge:guia:'.length);
     window.dispatchEvent(new Event('suite-forge-page'));
   }
   if (e.data === 'forge:inicio') location.assign('/');
   if (e.data === 'forge:pronta' && !pronta) {
     pronta = true;
     limpar();
     const restante = primeira ? 1500 - (performance.now() - inicio) : 0;
     if (restante > 0) revelar = setTimeout(entrar, Math.ceil(restante));
     else entrar();
   }
 });
 async function abrir() {
   limpar();
   pronta = false;
   inicio = performance.now();
   raiz.classList.remove('parou','pode-tentar');
   repetir.hidden = voltar.hidden = true;
   fundo.hidden = abertura.hidden = !primeira;
   abertura.className = primeira ? 'cg-cx' : '';
   abertura.querySelector('.cg-marca').hidden = abertura.querySelector('h1').hidden = !primeira;
   status.textContent = 'Abrindo a THE FORGE…';
   espera = setTimeout(mostrarEspera, primeira ? 1500 : 650);
   try {
     const r = await fetch('/api/forge/abrir', {method:'POST', mode:'same-origin', cache:'no-store',
       headers:{'X-Radai-Forge':'1'},signal:AbortSignal.timeout(35000)});
     const d = await r.json();
     if(!r.ok || !d.ok) throw new Error(d.erro || 'O servidor da THE FORGE não respondeu.');
     if(!/^http:[/][/]127[.]0[.]0[.]1:[0-9]+[/]?$/.test(d.url)) throw new Error('Endereço local inválido.');
     const u = new URL(d.url);
     origem = u.origin; u.searchParams.set('janela','suite');
     u.hash = ['#/novo','#/projetos','#/banco','#/publicos','#/acervo','#/gpu'].includes(location.hash) ? location.hash : '#/';
     limite = setTimeout(() => falha('A página não respondeu. Confira o serviço da THE FORGE.'), 25000);
     quadro.src = u.href;
   } catch(e) { falha(e.message); }
 }
 repetir.addEventListener('click', abrir); abrir();
})();
</script></body></html>"""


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
