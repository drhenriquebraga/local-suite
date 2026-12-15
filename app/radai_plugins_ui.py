# -*- coding: utf-8 -*-
"""Seção "Plugins e bundles" das Configurações: NEURO RT, Rastreio Pulmonar e as TCs da THE FORGE.

O instalador inicial leva só o código e o bundle da Local Suite. Os bundles
pesados são ativados aqui, na estação, e baixam dos repositórios de origem.
"""
from html import escape

import radai_lung_plugin
import radai_plugin_setup_ui as setup
import radai_ui

TITULO = u"Plugins e bundles"
ALERTA_INTERNET = u"Rode a partir de um computador com Internet e livre acesso aos repositórios."
EXPLICACAO = (u"O instalador inicial leva só o código e o bundle da Local Suite. "
              u"Ative aqui cada bundle pesado, quando precisar.")

_MARCA_CARTAO = ' <a class="cfg-card" href="#ps_limpar"'
_MARCA_SECAO = '<section class="ps-cx fechado" id="ps_limpar" hidden>'


def _frase(texto):
    return u'<span data-radai-frase>%s</span>' % escape(texto)


def _tile(nome, titulo, icone):
    return (u'<a class="plug-tile" href="#ps_%s" aria-controls="ps_%s" aria-expanded="false" '
            u'data-plug="%s"><span class="plug-icon" aria-hidden="true">%s</span>'
            u'<strong data-radai-frase>%s</strong></a>' % (nome, nome, nome, radai_ui.icone(icone), titulo))


def _paineis():
    """Painéis (nome, título, ícone, html, scripts) na ordem dos ladrilhos."""
    paineis = [("neuro", u"NEURO RT", "neuro_anatomia", setup.controls(True), setup.scripts()),
               ("lung", u"Rastreio Pulmonar", "pulmoes", radai_lung_plugin.controls(), radai_lung_plugin.scripts())]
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
    nomes = u" · ".join(_frase(titulo) for _n, titulo, _i, _h, _s in paineis)
    cartao = (u' <a class="cfg-card" href="#ps_plugins" data-alvo="ps_plugins"><span class="cab">'
              u'<span class="ic">' + radai_ui.icone("pacote") + u'</span><span class="n">8</span></span>'
              u'<h3>' + _frase(TITULO) + u'</h3><p>' + nomes + u'</p></a>')
    secao = (u'<section class="ps-cx fechado" id="ps_plugins" hidden><h2 class="ps-cab" tabindex="0" '
             u'role="button"><span class="ps-num">8</span>' + _frase(TITULO) +
             u'<span class="ps-seta">&#9662;</span></h2><div class="ps-corpo">'
             u'<div class="plug-alerta" role="note"><span aria-hidden="true">&#9888;</span><strong>' +
             _frase(ALERTA_INTERNET) + u'</strong></div><p class="plug-nota">' + _frase(EXPLICACAO) + u'</p>'
             u'<div class="plug-tiles">' + u"".join(_tile(n, t, i) for n, t, i, _h, _s in paineis) + u'</div>' +
             u"".join(u'<div class="plug-panel" id="ps_%s" hidden>%s</div>' % (n, h) for n, _t, _i, h, _s in paineis) +
             u'</section>')
    page = page.replace(_MARCA_CARTAO, cartao + _MARCA_CARTAO, 1)
    page = page.replace(_MARCA_SECAO, secao + _MARCA_SECAO, 1)
    page = setup.assets(page).replace(u"</head>", u"<style>" + CSS + u"</style></head>", 1)
    scripts = u"".join(s for _n, _t, _i, _h, s in paineis) + SCRIPT
    return page.replace(u"</body>", scripts + u"</body>", 1)


CSS = u'''
.plug-alerta{margin:0 0 12px;display:flex;align-items:center;gap:14px;background:#ffdc84;color:#35230a;border:2px solid #bd850c;border-radius:10px;padding:12px 16px;line-height:1.5}.plug-alerta>span{font-size:28px;flex:none}
.plug-nota{margin:0 0 14px;color:var(--text-muted)}
.plug-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,150px),1fr));gap:10px}
.plug-tile{display:flex;align-items:center;gap:10px;min-height:54px;box-sizing:border-box;padding:10px 14px;
 border:1px solid var(--line-strong);border-radius:var(--r-lg);color:var(--text);background:var(--panel-2);text-decoration:none}
.plug-tile[aria-expanded=true]{border-color:var(--accent);background:var(--accent-fraco)}
.plug-tile:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.plug-icon{color:var(--accent);display:grid;place-items:center}.plug-icon .ui-ic{width:24px;height:24px}
.plug-panel{margin-block-start:16px}.plug-panel[hidden],.plug-panel [hidden]{display:none!important}
'''

SCRIPT = u'''<script>
(() => {
 'use strict';
 const tiles = [...document.querySelectorAll('#ps_plugins [data-plug]')];
 function select(name) {
   tiles.forEach(tile => {
     const open = tile.dataset.plug === name;
     tile.setAttribute('aria-expanded', String(open));
     document.getElementById(tile.getAttribute('aria-controls')).hidden = !open;
   });
 }
 function followLocation() {
   const tile = tiles.find(item => item.hash === location.hash);
   if (tile) {window.cfgMostrar('ps_plugins'); select(tile.dataset.plug);}
 }
 tiles.forEach(tile => tile.addEventListener('click', ev => {
   if (ev.ctrlKey || ev.altKey || ev.metaKey || ev.shiftKey || ev.button !== 0) return;
   ev.preventDefault();
   const name = tile.getAttribute('aria-expanded') === 'true' ? '' : tile.dataset.plug;
   select(name);
   history.replaceState(null, '', name ? tile.hash : '#ps_plugins');
 }));
 followLocation();
 window.addEventListener('hashchange', followLocation);
})();</script>'''
