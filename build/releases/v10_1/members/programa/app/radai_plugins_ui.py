# -*- coding: utf-8 -*-
"""Plugins e Patchs das Configurações: o patch adicional, com o painel de cada item dentro dele, e a THE FORGE.

O instalador inicial leva só o código e o bundle da Local Suite. Os bundles
pesados são ativados aqui, na estação, e baixam dos repositórios de origem.
"""
from html import escape

import radai_patch_tela
import radai_plugin_setup_ui as setup
import radai_ui

TITULO = u"Plugins e Patchs"
EXPLICACAO = u"Escolha um componente para instalar ou atualizar. Se já tiver o ZIP, use a opção offline."

PELVE = """<div class="plugin-install">
<h3 data-radai-frase>Drenagens pélvicas</h3>
<div class="pi-status"><output id="pelvePesos" role="status" aria-live="polite" data-radai-frase>Conferindo os pesos…</output></div>
<div class="pi-overview" style="margin-top:12px">
  <div class="pi-panel">
    <button type="button" class="ui-bt" id="btPelveAuto" aria-expanded="false" aria-controls="pelveRede" data-radai-frase>Instalação automática</button>
    <div id="pelveRede" hidden>
      <p data-radai-frase>Rode a partir de um computador com Internet e livre acesso aos repositórios.</p>
      <p data-radai-frase>Reserve 2,6 GB. Use os modelos de acordo com os termos dos autores.</p>
      <a href="/bibliografia" target="_blank" rel="noopener" data-radai-frase>Referências e licenças</a>
      <button type="button" class="ui-bt" id="btPelveConfirmar" data-radai-frase>Baixar e instalar</button>
    </div>
  </div>
  <div class="pi-panel">
    <strong data-radai-frase>Atualização offline</strong>
    <input type="file" id="pelveOfflineFile" accept=".zip,application/zip" hidden>
    <button type="button" class="ui-envio pi-drop" id="btPelveOffline">
      <span class="ui-envio-ic" aria-hidden="true">%s</span>
      <span class="ui-envio-tit" data-radai-frase>Arraste o ZIP ou clique para escolher</span>
      <span class="ui-envio-dica">Drenagens pélvicas · .zip</span>
    </button>
  </div>
</div>
<div class="pi-overview">
 <div class="pi-panel"><button class="ui-bt" type="button" id="btPelveConferir" data-radai-frase>Conferir pesos</button></div>
 <dl class="pi-versions"><div><dt data-radai-frase>Código carregado</dt><dd id="pelveCodigo">—</dd></div></dl>
</div>
<output id="pelveOfflineStatus" class="pi-source" role="status" aria-live="polite"></output>
</div>""" % radai_ui.icone("subir")

_MARCA_CARTAO = ' <a class="cfg-card" href="#ps_limpar"'
_MARCA_SECAO = '<section class="ps-cx fechado" id="ps_limpar" hidden>'


def _frase(texto):
    return u'<span data-radai-frase>%s</span>' % escape(texto)


def _tile(nome, titulo, icone):
    return (u'<a class="plug-tile" href="#ps_%s" aria-controls="ps_%s" aria-expanded="false" '
            u'data-plug="%s"><span class="plug-icon" aria-hidden="true">%s</span>'
            u'<strong data-radai-frase>%s</strong></a>' % (nome, nome, nome, radai_ui.icone(icone), titulo))


def _paineis():
    """Painéis (nome, título, ícone, html, scripts). Os dois sem ícone são itens do patch: abrem de dentro dele, sem ladrilho."""
    volta = u'<p class="plug-voltar"><a href="#ps_patch">&#8249; %s</a></p>' % _frase(radai_patch_tela.TITULO)
    paineis = [("patch", radai_patch_tela.TITULO, "pacote", radai_patch_tela.controls(), radai_patch_tela.scripts()),
               ("neuro", u"NEURO RT", None, volta + setup.controls(True), setup.scripts()),
               ("pelve", u"Drenagens pélvicas", None, volta + PELVE, "")]
    try:
        import radai_forge
    except ImportError:
        return paineis
    paineis.append(("forge", u"THE FORGE · TCs", "imagem", radai_forge.controls(), radai_forge.scripts()))
    return paineis


def config_page(page):
    if 'id="ps_plugins"' in page:
        return page
    if _MARCA_CARTAO not in page or _MARCA_SECAO not in page:
        raise ValueError(u"A tela de configurações precisa ser atualizada.")
    paineis = _paineis()
    ladrilhos = [(n, t, i) for n, t, i, _h, _s in paineis if i]
    nomes = u" · ".join(_frase(titulo) for _n, titulo, _i in ladrilhos)
    cartao = (u' <a class="cfg-card" href="#ps_plugins" data-alvo="ps_plugins"><span class="cab">'
              u'<span class="ic">' + radai_ui.icone("pacote") + u'</span><span class="n">8</span></span>'
              u'<h3>' + _frase(TITULO) + u'</h3><p>' + nomes + u'</p></a>')
    secao = (u'<section class="ps-cx fechado" id="ps_plugins" hidden><h2 class="ps-cab" tabindex="0" '
             u'role="button"><span class="ps-num">8</span>' + _frase(TITULO) +
             u'<span class="ps-seta">&#9662;</span></h2><div class="ps-corpo">'
             u'<p class="plug-nota">' + _frase(EXPLICACAO) + u'</p>'
             u'<div class="plug-tiles">' + u"".join(_tile(*l) for l in ladrilhos) + u'</div>' +
             u"".join(u'<div class="plug-panel" id="ps_%s"%s hidden>%s</div>' % (n, u"" if i else u' data-de="ps_patch"', h)
                      for n, _t, i, h, _s in paineis) +
             u'</div></section>')
    page = page.replace(_MARCA_CARTAO, cartao + _MARCA_CARTAO, 1)
    page = page.replace(_MARCA_SECAO, secao + _MARCA_SECAO, 1)
    page = setup.assets(page).replace(u"</head>", u"<style>" + CSS + u"</style></head>", 1)
    scripts = u"".join(s for _n, _t, _i, _h, s in paineis) + SCRIPT
    return page.replace(u"</body>", scripts + u"</body>", 1)


CSS = u'''
#ps_pelve .pi-panel{align-content:start;gap:12px}#ps_pelve .pi-source{display:block;overflow-wrap:anywhere}
.plug-nota{margin:0 0 14px;color:var(--text-muted)}
.plug-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,150px),1fr));gap:10px}
.plug-tile{display:flex;align-items:center;gap:10px;min-height:54px;box-sizing:border-box;padding:10px 14px;
 border:1px solid var(--line-strong);border-radius:var(--r-lg);color:var(--text);background:var(--panel-2);text-decoration:none}
.plug-tile[aria-expanded=true]{border-color:var(--accent);background:var(--accent-fraco)}
.plug-tile:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.plug-icon{color:var(--accent);display:grid;place-items:center}.plug-icon .ui-ic{width:24px;height:24px}
.plug-voltar{margin:0 0 12px}
#patch-adicional .pi-channel li{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr) auto}
#patch-adicional .pi-panel{align-content:start}#patch-adicional .pi-panel .ui-bt{justify-self:start}
.plug-panel{margin-block-start:16px}.plug-panel[hidden],.plug-panel [hidden]{display:none!important}
'''

SCRIPT = u'''<script>
(() => {
 'use strict';
 const tiles = [...document.querySelectorAll('#ps_plugins [data-plug]')];
 const panels = [...document.querySelectorAll('#ps_plugins .plug-panel')];
 function select(id) {
   const open = panels.find(panel => panel.id === id);
   panels.forEach(panel => {panel.hidden = panel !== open;});
   tiles.forEach(tile => tile.setAttribute('aria-expanded',
     String([open?.id, open?.dataset.de].includes(tile.getAttribute('aria-controls')))));
 }
 function followLocation() {
   const id = location.hash.slice(1);
   if (panels.some(panel => panel.id === id)) {window.cfgMostrar('ps_plugins'); select(id);}
 }
 tiles.forEach(tile => tile.addEventListener('click', ev => {
   if (ev.ctrlKey || ev.altKey || ev.metaKey || ev.shiftKey || ev.button !== 0) return;
   ev.preventDefault();
   const id = tile.getAttribute('aria-controls');
   const name = document.getElementById(id).hidden ? id : '';
   select(name);
   history.replaceState(null, '', name ? tile.hash : '#ps_plugins');
 }));
 followLocation();
 window.addEventListener('hashchange', followLocation);
})();</script>'''
