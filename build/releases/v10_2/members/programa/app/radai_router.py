# -*- coding: utf-8 -*-
import radai_breadcrumb
import radai_menu


def pagina():
    try:
        import radai_porta
        p = radai_porta.pagina()
    except Exception:
        # GUARDA: sem o módulo da porta ela ainda abre, com os nomes e os links.
        p = (PAGINA.replace("@TOPO@", _topo_de_reserva()).replace("@CSS@", u"")
             .replace("@CORPO@", _porta_de_reserva()).replace("@AVISO_VERSAO@", u""))
    fim = p.lower().rfind(u"</body>")
    return (p[:fim] + JS_AVISO_VERSAO + p[fim:]) if fim >= 0 else p + JS_AVISO_VERSAO


def montar_porta():
    p = radai_menu.aplicar_porta(pagina())
    try:
        import radai_shutdown
        p = radai_shutdown.aplicar(p)
    except Exception:
        pass
    return p


def _topo_de_reserva():
    import html
    try:
        nome = radai_breadcrumb.rotulo(radai_breadcrumb.RAIZ)
    except Exception:
        nome = u"Local Suite"
    return (u'<header class="ls-topo" data-radai-tela="%s">'
            u'<details class="ls-engrenagem" data-radai-engrenagem>'
            u'<summary data-radai-frase>Configurações</summary>'
            u'<a href="/config" data-radai-frase>Configurações</a>'
            u'</details> '
            u'<details class="ls-power" data-radai-power>'
            u'<summary data-radai-frase>Fechar app</summary>'
            u'<span class="ls-encerrar" data-radai-encerrar></span>'
            u'</details></header>' % html.escape(nome, quote=True))


def _porta_de_reserva():
    import html
    links = []
    for chave in radai_menu.modulos(radai_menu.MODULOS_HOME):
        nome, rota = (radai_breadcrumb.ARVORE.get(chave) or (u"", u""))[:2]
        import radai_modules
        if nome and rota and radai_modules.disponivel(chave):
            links.append(u'<a href="%s">%s</a>' % (html.escape(rota, quote=True),
                                                  html.escape(nome)))
    return (u'<div style="padding:40px;text-align:center">'
            u'<h1>Local Suite</h1><p>%s</p>'
            u'<p data-radai-frase>%s</p></div>'
            % (u" &middot; ".join(links), FRONTEIRA_DA_RESERVA))


# GUARDA: igual a `radai_porta.FRONTEIRA`, sem importá-lo — a reserva é a
# porta de quando ele não importa (regra 1: a fronteira não some).
FRONTEIRA_DA_RESERVA = (u"Ferramenta de apoio, <strong>não validada para uso "
                        u"clínico</strong> — toda estrutura sai como <strong>"
                        u"sugestão não aprovada</strong>")


JS_AVISO_VERSAO = u"""<script id="radai-versao-js">
(function(){
 var ESPERA=1000, LIMITE=40, n=0;
 function engrenagem(){
  return document.querySelector('[data-radai-engrenagem] summary')
   || document.querySelector('.radai-menu a[href="/config"]');
 }
 function hoje(){ return new Date().toDateString() }
 function adiada(versao){
  try{ var a=JSON.parse(localStorage.getItem('radai_versao_depois')||'{}');
   return a.versao===versao && a.dia===hoje() }catch(e){ return false }
 }
 function avisar(d){
  if(window.radaiNovidades) window.radaiNovidades.abrir({modo:'aviso', versao:d.publicada, aviso:d});
 }
 function acender(d){
  var g=engrenagem();
  if(window.uiPonto) window.uiPonto(g, true);
  if(!adiada(d.publicada)) avisar(d);
 }
 function perguntar(){
  fetch('/api/versao',{cache:'no-store'})
   .then(function(r){ return r.ok ? r.json() : null })
   .then(function(d){
    if(!d) return;
    if(d.consultando && ++n<LIMITE){ setTimeout(perguntar, ESPERA); return }
    if(d.nova && d.publicada){
     acender(d);
     if(window.uiAvisosLer) window.uiAvisosLer();
    }
   }).catch(function(){});
 }
 document.addEventListener('radai-versao-consultada',perguntar);
 if(document.readyState==='loading')
  document.addEventListener('DOMContentLoaded',perguntar);
 else perguntar();
})();
</script>"""


PAGINA = u"""<!doctype html><html><head><meta charset="utf-8">
<title>Local Suite</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>@CSS@</style></head><body>

@TOPO@

@CORPO@

@AVISO_VERSAO@
</body></html>"""


MINI_PAGINAS = (("bridge", "/bridge"),
                ("lung", "/lung"),
                ("bolus", "/bolus"))


def mini_pagina(chave):
    import radai_modules
    return radai_menu.aplicar(radai_modules.pagina_completa(chave), chave)


ROTAS_DO_RASTREIO = ("/lung/rastreio", "/lung/laudo", "/lung/laudo/rx")


def rastreio_saiu():
    import radai_modules
    import radai_ui
    modulo = u"autocontorno" if radai_modules.disponivel("autocontorno") else u"lung"
    cabeca = radai_ui.cabeca_de_funcao(
        u"pulmoes", u"Rastreio Pulmonar",
        u"O rastreio e os laudos de tórax saíram da Local Suite.", chave_modulo=modulo)
    pagina = (
        u'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
        u'<meta name="viewport" content="width=device-width,initial-scale=1">'
        u'<title>Rastreio Pulmonar · Local Suite</title></head><body><main class="wrap">'
        + cabeca +
        u'<section class="ui-cx">'
        u'<p data-radai-frase>Os dados já gravados nesta estação continuam na pasta do plugin.</p>'
        u'<p data-radai-frase>Os nódulos pulmonares agora saem no contorno de tórax.</p>'
        u'<p><a class="ui-bt pri" href="/lote?achados=lung_nodules" data-radai-frase>Rodar agora</a> '
        u'<a class="ui-bt" href="/contourlab/4d" data-radai-frase>4D CT &amp; ITV</a></p>'
        u'</section></main></body></html>')
    return radai_menu.aplicar(pagina, modulo)


def montar(app):
    import radai_contour_edit_api
    radai_contour_edit_api.montar(app)
    import radai_install_profile
    radai_install_profile.montar_portao(app)
    from fastapi.responses import HTMLResponse

    @app.get("/", response_class=HTMLResponse)
    @app.get("/suite", response_class=HTMLResponse)
    def _suite():
        try:
            import radai_version
            radai_version.consultar_ao_abrir()
        except Exception:
            pass
        return montar_porta()

    for _chave, _rota in MINI_PAGINAS:
        def _mod(chave=_chave):
            import radai_modules
            if chave == "lung" and radai_modules.disponivel("autocontorno"):
                from fastapi.responses import RedirectResponse
                return RedirectResponse("/autocontorno", status_code=307)
            return HTMLResponse(mini_pagina(chave))
        app.get(_rota, response_class=HTMLResponse)(_mod)

    @app.get("/recon3d", include_in_schema=False)
    def _studio_3d():
        from fastapi.responses import RedirectResponse
        return RedirectResponse("/contourlab/editor", status_code=307)

    @app.get("/elastic", include_in_schema=False)
    def _elastic_compatibilidade():
        from fastapi.responses import RedirectResponse
        return RedirectResponse("/bridge/elastic", status_code=307)

    @app.get("/nidus")
    def _nidus_compatibilidade():
        from fastapi.responses import RedirectResponse
        return RedirectResponse("/neuro", status_code=307)

    @app.get("/torax", response_class=HTMLResponse)
    def _torax_saiu():
        from fastapi.responses import HTMLResponse as _H
        return _H(status_code=410, content=(
            u'<!doctype html><meta charset="utf-8">'
            u'<title>Oncologia tor&aacute;cica</title>'
            u'<div style="font:400 14px/1.7 system-ui;max-width:60ch;'
            u'margin:12vh auto;padding:0 20px;color:#a3b1c6;'
            u'background:#060d1a">'
            u'<h1 style="color:#e6edf7;font-size:22px">O m&oacute;dulo de '
            u'oncologia tor&aacute;cica saiu para projeto pr&oacute;prio.</h1>'
            u'<p>Ele n&atilde;o faz parte deste pacote. '
            u'<a href="/" style="color:#4DA3FF">Voltar para a su&iacute;te</a>.'
            u'</p></div>'))

    for _rota in ROTAS_DO_RASTREIO:
        @app.get(_rota, include_in_schema=False)
        def _rastreio():
            return HTMLResponse(rastreio_saiu(), status_code=410)

    try:
        import radai_porta
        radai_porta.montar(app)
    except Exception:
        pass

    @app.get("/api/versao")
    def _versao():
        try:
            import radai_version
            return radai_version.para_a_tela()
        except Exception:
            return {"estado": "nunca", "nova": False, "publicada": u"",
                    "aqui": u"", "link": u""}

    try:
        import radai_languages
        radai_languages.montar_idioma_da_estacao(app)
    except Exception:
        pass

    return app
