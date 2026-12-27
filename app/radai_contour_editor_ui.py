"""One editing workspace shared by viewers; all geometry lives in the host API."""
import json

from radai_contour_edit_i18n import TEXT, ERRORS
from radai_contour_scene_ui import JS as SCENE_JS, CSS as SCENE_CSS
from radai_contour_volume_ui import JS as VOLUME_JS
import radai_nv_click_ui as NV_UI

CSS = r'''
.rce-dialog{position:fixed;inset:14px;width:calc(100vw - 28px);height:calc(100vh - 28px);max-width:none;max-height:none;margin:auto;
 padding:0;border:1px solid var(--line,#26344b);border-radius:12px;color:var(--text,#dce8fa);background:var(--bg-0,#080f1d);
 font:13px/1.45 var(--sans,system-ui);box-shadow:0 20px 80px #0009;overflow:hidden}
.rce-dialog::backdrop{background:#030817cc}.rce-shell{display:flex;flex-direction:column;height:100%;min-height:0}
.rce-head{display:flex;align-items:center;gap:12px;padding:12px 16px;border-bottom:1px solid #26344b;background:var(--panel,#101a2c)}
.rce-head h2{margin:0;font-size:19px;font-family:inherit;display:flex;align-items:center;gap:9px}.rce-head h2 svg{color:var(--accent,#4da3ff);width:23px;height:23px}
.rce-head .rce-spacer{flex:1}.rce-dialog button.rce-button{border:1px solid #324863;border-radius:6px;background:#101d30;color:inherit;
 padding:7px 11px;font:inherit;cursor:pointer}.rce-dialog button.rce-button:hover{border-color:var(--accent,#4da3ff)}
.rce-dialog button:disabled{opacity:.4;cursor:not-allowed}.rce-primary{background:#12382f!important;color:#86e5ca!important;border-color:#286a58!important}
.rce-body{display:grid;grid-template-columns:245px minmax(0,1fr);min-height:0;flex:1}.rce-side{padding:12px;border-inline-end:1px solid #26344b;overflow:auto;background:#0d1626;min-width:0}
.rce-dialog label{display:block;font-size:12px;color:#a4b6ce;margin-bottom:6px}.rce-dialog input:not([type=range]),.rce-dialog select{box-sizing:border-box;width:100%;margin-top:5px;background:#081120!important;
 color:#e3edf9!important;border:1px solid #2b3c56!important;border-radius:6px;padding:8px;font:inherit}.rce-dialog input[type=color]{width:34px;height:22px;flex:none;margin:0;padding:2px!important;cursor:pointer}
.rce-color-row{display:flex;align-items:center;gap:10px;margin:5px 0 12px}.rce-color-row input[type=range]{flex:1;min-width:0;margin:0;height:6px;accent-color:#70b7ec;cursor:pointer}
.rce-rois{display:flex;flex-direction:column;gap:4px;margin:10px 0 14px}.rce-rois button{display:flex;align-items:center;gap:8px;text-align:start;
 color:#c7d7ea;background:transparent;border:1px solid transparent;border-radius:6px;padding:8px;font:inherit;cursor:pointer;overflow-wrap:anywhere}
.rce-rois button[aria-selected=true]{background:#16362f;border-color:#2f7d67;color:#a6f3d5}.rce-rois i{flex:none;width:10px;height:10px;border-radius:50%}
.rce-rois small{margin-inline-start:auto}.rce-tabs{display:flex;gap:4px;margin:13px 0 10px}.rce-tabs button{flex:1;font-size:11px!important;padding:6px!important}
.rce-tabs button[aria-selected=true]{border-color:#55bca4!important;color:#89e0c7}
.rce-main{display:flex;flex-direction:column;min-width:0;min-height:0;padding:10px;gap:9px;position:relative}
.rce-planes{display:grid;grid-template-columns:minmax(0,2.1fr) minmax(230px,1fr);grid-template-rows:repeat(3,minmax(0,1fr));flex:1;min-height:0;gap:8px}
.rce-pane[data-plane=axial]{grid-row:1/4;grid-column:1}.rce-pane[data-plane=coronal]{grid-row:1;grid-column:2}.rce-pane[data-plane=sagittal]{grid-row:2;grid-column:2}.rce-pane[data-plane=scene]{grid-row:3;grid-column:2}
.rce-inline{position:relative;inset:auto;width:100%;height:max(680px,calc(100vh - 150px));margin:0;box-sizing:border-box;box-shadow:none}.rce-identity{display:flex;gap:8px 20px;flex-wrap:wrap;padding:7px 16px;background:#10192a;border-bottom:1px solid #26344b;font-size:12px;overflow-wrap:anywhere}.rce-identity b{color:#8ba6c7;font-weight:500;margin-inline-end:5px}.rce-scene-stage{position:relative;flex:1;min-height:0;display:grid;place-items:center}.rce-scene-stage canvas{position:absolute;inset:0;width:100%;height:100%;touch-action:none}.rce-scene-message{position:relative;padding:9px;text-align:center;color:#9cb7d4;pointer-events:none;font-size:11px}.rce-scene-actions{display:flex;gap:5px;align-items:center}.rce-head-actions{display:flex;gap:7px}
.rce-pane{display:flex;flex-direction:column;min-width:0;min-height:0;border:1px solid #24354c;background:#060b14;border-radius:8px;overflow:hidden}
.rce-pane[data-active=true]{border-color:#4da3ff}.rce-pane header{display:flex;align-items:center;justify-content:space-between;padding:8px 10px;font-size:12px;color:#9cb7d4}
.rce-canvas{display:block;width:100%;height:100%;min-height:0;flex:1;touch-action:none;outline:none}.rce-canvas:focus-visible{box-shadow:inset 0 0 0 2px #4da3ff}
.rce-pane input[type=range]{width:calc(100% - 18px);margin:9px;accent-color:#4da3ff}.rce-status{min-height:18px;font-size:12px;color:#9fb4d1}
.rce-status[data-error=true]{color:#ff929c}.rce-footer{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 16px;font-size:11px;color:#8dabc9;border-top:1px solid #22324a}
.rce-dot{color:#e3bf43;margin-inline-end:5px}.rce-interpolation{padding:10px;background:#101e32;border:1px solid #334c6b;border-radius:7px}
.rce-interpolation[hidden],.rce-dialog [hidden]{display:none!important}.rce-interpolation .rce-row{display:flex;gap:9px;align-items:end;flex-wrap:wrap}.rce-interpolation label{width:100px;margin:0}
.rce-interpolation p{margin:0 0 8px;color:#9db3d0;font-size:12px}.rce-load{position:absolute;inset:50px 10px 32px;background:#070d1de8;z-index:2;display:grid;place-items:center}
.rce-load-progress{position:absolute;left:50%;bottom:22%;transform:translateX(-50%);display:grid;gap:6px;justify-items:center;width:min(360px,80%);font-size:12px;color:#a9bdd6;font-variant-numeric:tabular-nums}
.rce-load-progress progress{width:100%;height:6px;accent-color:#4da3ff}
.rce-dialog a{color:#79bcff}.rce-side hr{border:0;border-top:1px solid #25374f;margin:15px 0}
@media(max-width:1000px){.rce-body{grid-template-columns:190px minmax(0,1fr)}.rce-planes{grid-template-columns:minmax(0,1.7fr) minmax(180px,1fr)}.rce-pane header{padding:5px}.rce-head{flex-wrap:wrap}}
@media(max-width:680px){.rce-body{grid-template-columns:145px minmax(0,1fr)}.rce-planes{grid-template-columns:1fr;grid-template-rows:none;overflow:auto}.rce-pane[data-plane]{min-height:220px;grid-row:auto;grid-column:1}}
.rce-body{grid-template-columns:var(--rce-list-width,224px) 7px minmax(0,1fr)}
.rce-body[data-collapsed=true]{grid-template-columns:0 0 minmax(0,1fr)}
.rce-body[data-collapsed=true]>.rce-side,.rce-body[data-collapsed=true]>.rce-divider{visibility:hidden;padding:0}
.rce-divider{cursor:col-resize;touch-action:none;border:0;border-inline-start:1px solid #304055}
.rce-divider:hover,.rce-divider:focus-visible{background:#b6a071}
.rce-head .rce-help{position:relative}.rce-help summary{list-style:none;cursor:pointer;padding:3px 7px}
.rce-help p{position:absolute;z-index:12;min-width:200px;max-width:320px;background:#162337;padding:12px;border:1px solid #536483;box-shadow:0 8px 23px #0008;border-radius:6px}
.rce-side{padding:8px}.rce-rois{gap:1px}.rce-roi-row{display:grid;grid-template-columns:minmax(0,1fr) 27px 27px;align-items:center;min-height:27px}
.rce-rois .rce-roi-row button{padding:3px;min-height:26px;gap:5px;overflow:hidden}.rce-roi-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.rce-roi-row .rce-roi-state{font-size:9px}.rce-rois .rce-eye,.rce-dots{justify-content:center}.rce-roi-row:has([aria-selected=true]){background:#162b3b;border-radius:4px}
.rce-menu{--open:350ms;--close:250ms;--in:cubic-bezier(.34,1.25,.64,1);--out:cubic-bezier(.22,1,.36,1);position:fixed;z-index:30;width:27px;height:27px;border-radius:40px;overflow:hidden;pointer-events:none;color:#dce8fa;background:#132237;border:1px solid #40516b;box-sizing:border-box;transition:width var(--close) var(--out),height var(--close) var(--out),border-radius var(--close) var(--out)}
.rce-menu[data-open=true]{width:var(--w);height:var(--h);border-radius:13px;pointer-events:auto;transition:width var(--open) var(--in),height var(--open) var(--in),border-radius var(--open) var(--in)}
.rce-menu .rce-menu-items{width:var(--w);display:grid;padding:6px;box-sizing:border-box;opacity:0;filter:blur(2px);transform:translateX(40px) scale(.97);transition:opacity 200ms var(--out),transform 350ms var(--out),filter 200ms var(--out)}
.rce-menu[data-open=true] .rce-menu-items{opacity:1;transform:none;filter:none}
.rce-menu-mark{position:absolute;inset:0;pointer-events:none;display:grid;place-items:center;transition:opacity 200ms,transform 350ms var(--out)}.rce-menu[data-open=true] .rce-menu-mark{opacity:0;transform:translateX(-40px) rotate(45deg)}
.rce-menu-items button,.rce-radial button{border:0;padding:7px 9px;text-align:start;border-radius:5px;background:transparent;color:inherit;font:inherit;cursor:pointer}.rce-menu-items button:is(:hover,:focus-visible){background:#23415a}
.rce-radial{--in:cubic-bezier(.34,1.25,.64,1);--back:cubic-bezier(.36,-.25,.66,0);position:fixed;z-index:29;width:var(--s);height:var(--s);pointer-events:none}
.rce-radial button{position:absolute;left:50%;top:50%;width:36px;height:36px;margin:-18px 0 0 -18px;display:grid;place-items:center;padding:5px;border-radius:50%;background:#192d43;border:1px solid #8d784e;color:#dce8fa;pointer-events:auto;
 transform:translate(0,0) scale(.35);opacity:0;transition:transform 260ms var(--in) calc(var(--i) * 22ms),opacity 140ms ease-out calc(var(--i) * 22ms),background-color 150ms,border-color 150ms}
.rce-radial[data-open=true] button{transform:translate(var(--x),var(--y)) scale(1);opacity:1}
.rce-radial[data-open=true] button:disabled{opacity:.35}
.rce-radial[data-closing=true] button{transform:translate(0,0) scale(.35);opacity:0;pointer-events:none;transition:transform 200ms var(--back) calc(var(--r) * 18ms),opacity 120ms ease-in calc(var(--r) * 18ms + 80ms)}
.rce-radial button:is(:hover,:focus-visible){background:#24415f;border-color:#d8b46a}.rce-radial button[aria-pressed=true]{background:#1f4a3e;border-color:#79d2b0}
.rce-radial svg{width:19px;height:19px}.rce-radial-hub{position:absolute;left:50%;top:50%;width:80px;height:80px;margin:-40px 0 0 -40px;border-radius:50%;display:grid;place-items:center;text-align:center;font-size:11px;line-height:1.2;overflow-wrap:anywhere;color:#f0dcae;background:#0d1a2be6;opacity:0;transition:opacity 150ms}
.rce-radial[data-open=true] .rce-radial-hub{opacity:.9}
.rce-pick{max-height:296px;overflow:auto;gap:1px;align-content:start}.rce-pick .rce-pick-item{display:flex;align-items:center;gap:7px;min-width:0;padding:6px 8px}
.rce-pick-item i{flex:none;width:10px;height:10px;border-radius:50%}.rce-pick .rce-pick-item[aria-selected=true]{background:#16362f;color:#a6f3d5}
.rce-menu form.rce-smooth{display:flex;flex-direction:column;gap:8px;padding:10px 12px}.rce-smooth-title{margin:0;font-weight:600;color:#e3edf9}
.rce-smooth-hint{margin:0;font-size:11px;line-height:1.4;color:#9fb4d1}.rce-smooth-actions{display:flex;justify-content:flex-end;gap:6px}
.rce-stepper{display:flex;align-items:center;justify-content:space-between;gap:10px}
.rce-menu-items .rce-stepper>button{--press-scale:.95;width:40px;height:40px;flex:none;border-radius:50%;padding:0;display:grid;place-items:center;font-size:20px;line-height:1;text-align:center;background:#18304a;border:1px solid #3e5d80;color:#e7f1ff;transition:transform 150ms cubic-bezier(.22,1,.36,1),background-color 150ms}
.rce-menu-items .rce-stepper>button:active:not(:disabled){transform:scale(var(--press-scale))}
.rce-smooth-value{--digit-dur:600ms;--digit-exit-dur:155ms;--digit-enter-delay:50ms;--digit-stagger:40ms;--digit-distance:.52em;--digit-exit-distance:.52em;--digit-blur:max(.067em,.171em - 2.1px);--digit-lift:.125em;--dir:1;
 display:flex;align-items:baseline;gap:5px;font-size:26px;font-weight:600;font-variant-numeric:tabular-nums;color:#f1f6ff;outline:none;border-radius:6px;padding:0 4px}
.rce-smooth-value:focus-visible{box-shadow:0 0 0 2px #4da3ff}.rce-smooth-unit{font-size:13px;font-weight:500;color:#9fb4d1}
.rce-digits{display:inline-flex;overflow:hidden;padding-block:.12em}.t-digit-slot{position:relative;display:inline-block}.t-digit{display:inline-block}
.t-digit[data-in]{animation:rce-digit-in var(--digit-dur) linear both;animation-delay:var(--delay,0ms)}
.t-digit[data-out]{position:absolute;left:0;top:0;animation:rce-digit-out var(--digit-exit-dur) cubic-bezier(.55,0,1,.45) both}
@keyframes rce-digit-in{
0%{transform:translateY(calc(var(--dir) * var(--digit-distance))) scale(.7);opacity:0;filter:blur(var(--digit-blur))}
10%{transform:translateY(calc(var(--dir) * (var(--digit-distance) * .735 + var(--digit-lift) * .648))) scale(.7);opacity:.245;filter:blur(var(--digit-blur))}
15%{transform:translateY(calc(var(--dir) * (var(--digit-distance) * .475 + var(--digit-lift) * .972))) scale(.708);opacity:.525;filter:blur(var(--digit-blur))}
20%{transform:translateY(calc(var(--dir) * (var(--digit-distance) * .206 + var(--digit-lift) * .792))) scale(.762);opacity:.794;filter:blur(calc(var(--digit-blur) * .9))}
25%{transform:translateY(calc(var(--dir) * (var(--digit-distance) * .041 + var(--digit-lift) * .392))) scale(.882);opacity:.959;filter:blur(calc(var(--digit-blur) * .75))}
30%{transform:translateY(calc(var(--dir) * var(--digit-lift) * .033)) scale(.99);opacity:1;filter:blur(calc(var(--digit-blur) * .6))}
35%{transform:translateY(calc(var(--dir) * var(--digit-lift) * -.194)) scale(1.021);opacity:1;filter:blur(calc(var(--digit-blur) * .45))}
40%{transform:translateY(calc(var(--dir) * var(--digit-lift) * -.272)) scale(1.03);opacity:1;filter:blur(calc(var(--digit-blur) * .3))}
45%{transform:translateY(calc(var(--dir) * var(--digit-lift) * -.238)) scale(1.026);opacity:1;filter:blur(calc(var(--digit-blur) * .15))}
100%{transform:none;opacity:1;filter:none}}
@keyframes rce-digit-out{from{transform:none;opacity:1;filter:none}to{transform:translateY(calc(var(--dir) * -1 * var(--digit-exit-distance))) scale(.7);opacity:0;filter:blur(var(--digit-blur))}}
.rce-planes .rce-pane header{gap:5px}.rce-planes .rce-pane header>:first-child{margin-inline-end:auto}.rce-promote,.rce-list-toggle{font-size:15px;line-height:1;background:#101e30;color:#dcbf82;border:1px solid #3b4960;border-radius:5px;padding:3px 6px;cursor:pointer}
.rce-plane-tabs{display:none;gap:3px;margin-inline-end:auto}.rce-planes[data-solo=true] .rce-plane-tabs{display:flex}.rce-planes[data-solo=true] header:has(.rce-plane-tabs)>:first-child{display:none}
.rce-dialog .rce-plane-tabs button{border:1px solid transparent;border-radius:5px;background:transparent;color:#9cb7d4;font:inherit;padding:3px 9px;cursor:pointer}
.rce-dialog .rce-plane-tabs button:hover{background:#16263b;color:#dce8fa}.rce-dialog .rce-plane-tabs button[aria-pressed=true]{border-color:#3b6ea1;background:#16314d;color:#fff}
.rce-planes{position:relative}.rce-planes[data-solo=true]>.rce-pane:not([data-slot=main]){display:none}.rce-planes[data-solo=true]>.rce-pane[data-slot=main]{grid-column:1/-1}
.rce-planes .rce-pane[data-slot=main]{grid-row:1/4;grid-column:1}.rce-planes .rce-pane[data-slot="1"]{grid-row:1;grid-column:2}.rce-planes .rce-pane[data-slot="2"]{grid-row:2;grid-column:2}.rce-planes .rce-pane[data-slot="3"]{grid-row:3;grid-column:2}
@media(max-width:680px){.rce-body{grid-template-columns:var(--rce-list-width,130px) 5px minmax(0,1fr)}.rce-planes{grid-template-columns:minmax(0,1.7fr) minmax(0,1fr);grid-template-rows:repeat(3,minmax(100px,1fr))}.rce-planes .rce-pane[data-slot]{min-height:0}.rce-pane header{flex-wrap:wrap}}
html:has(#editor_conteudo),body:has(#editor_conteudo){overflow:hidden}
body:has(#editor_conteudo){margin-bottom:0!important;padding-bottom:0!important}
@media(max-width:900px){
 body:has(#editor_conteudo) #radaiMenu{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:thin;align-items:center}
 body:has(#editor_conteudo) #radaiMenu a,body:has(#editor_conteudo) #radaiMenu .pe{flex:none}
}
@media(max-width:1100px){
 body:has(#editor_conteudo) .radai-tarefas{position:fixed!important;top:auto;bottom:0;right:0;width:min(285px,98vw)!important;height:43px!important;overflow:hidden}
 body:has(#editor_conteudo) .radai-tarefas:is(:hover,:focus-within){height:min(55dvh,450px)!important;overflow-y:auto}
}
.wrap.vr:has(#editor_conteudo){max-width:none;padding-bottom:0}
.rce-entry{display:flex;align-items:center;justify-content:space-between;gap:10px}
.rce-entry .ui-fn,.rce-entry .ui-fn-tit{margin:0}.rce-entry .ui-fn-frase:empty{display:none}
.rce-entry #cx_vr0{min-width:0;max-width:55%}.rce-entry .ui-cartao{min-height:0;padding-block:4px}
#editor_conteudo{min-height:0}.rce-inline{height:100%;max-height:100%}
.rce-head{padding:4px 8px;gap:6px;min-width:0}
.rce-dialog .rdt-toolbar .rce-window-control{display:flex;align-items:center;gap:6px;margin:0}.rce-dialog .rce-window-control select{width:auto;margin:0;padding:3px 5px}
.rce-inline .rdt-toolbar .rdt-size{display:flex;margin-block:0}.rce-inline .rdt-size input{margin:0}
@media(max-width:1100px){.rce-entry .ui-fn-tag{font-size:clamp(17px,2.4vw,27px);padding:5px 9px}
.rce-inline .rdt-toolbar{gap:1px;padding:3px}.rce-inline .rdt-toolbar button{width:28px;height:28px;padding:4px}
.rce-inline .rce-pane header{padding:2px 4px;gap:2px;font-size:10px}.rce-inline .rce-pane input[type=range]{margin:3px 8px}
.rce-inline .rce-head .rce-button{font-size:11px}.rce-inline .rce-footer{font-size:10px}
}
.rce-head .rce-identity{flex:1;min-width:0;gap:2px 10px;border:0;background:transparent;padding:0}
.rce-inline .rce-head{flex-wrap:nowrap}.rce-inline .rce-head .rce-button{padding:4px 6px}
.rce-plane-frame{flex:1;min-height:0;min-width:0;container-type:size}
.rce-plane-frame .rce-planes{height:100%;overflow:hidden;grid-template-columns:minmax(0,1fr) min(40%,max(0px,calc(50cqh - 8px)));grid-template-rows:repeat(3,minmax(0,1fr))}
.rce-plane-frame .rce-pane{min-height:0}.rce-pane header{flex-wrap:nowrap;min-width:0}.rce-pane header span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rce-pane header button{flex-shrink:0}.rce-canvas{height:0}
.rce-inline .rce-main{padding:4px;gap:3px}.rce-inline .rce-footer{padding:3px 8px}
.rce-menu form{display:grid;grid-template-columns:1fr 1fr;gap:4px;padding:4px}.rce-menu form label{grid-column:1/-1}.rce-menu form input{min-width:0}.rce-menu form button{font-size:12px}
@media(prefers-reduced-motion:reduce){.rce-menu,.rce-menu *,.rce-radial button,.rce-radial-hub,.t-digit{transition:none!important;animation:none!important}}

'''

_JS = r'''
(function(){'use strict';if(window.RadaiContourEditor)return;
 var texts=__TEXT__, errors=__ERRORS__, instance=null,drafts=new Map();
 function errorText(code){var l=document.documentElement.lang||'pt-BR';var values=errors[code]||errors.EDIT_FAILED;return values[l]||values.en;}
 function t(k){var l=document.documentElement.lang||'pt-BR';return (texts[l]||texts.en)[k]||texts.en[k]||k;}
 function node(tag,cls,text){var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e;}
 function button(k,fn,primary){var e=node('button','rce-button'+(primary?' rce-primary':''),t(k));e.type='button';if(fn)e.addEventListener('click',fn);return e;}
 function open(cfg){
  cfg=cfg||{};const sourceKey=rs=>JSON.stringify([cfg.source||'thumbnail',cfg.b||'',rs||'']);var draftKey=sourceKey(cfg.rs);if(instance){instance.dialog.focus();instance.status(t('saveFirst'),true);return Promise.resolve(instance);}
  var retained=drafts.get(draftKey);if(retained){retained.resume(cfg);return Promise.resolve(retained);}
  var E={cfg:cfg,session:null,roi:null,visible:new Set(),opacity:new Map(),warmed:new Map(),busy:false,closed:false,dirty:false,preview:null,planes:{},active:'axial',measure:null,urls:[],generation:0,tool:cfg.tool||'pointer',loaded:false,initialReady:false,vol:null,bits:new Map(),bitsFailed:new Set(),polys:new Map(),remote:new Map(),meshes:new Map()};
  var inline=!!cfg.inlineRoot,d=node(inline?'section':'dialog','rce-dialog'+(inline?' rce-inline':''));d.tabIndex=-1;d.setAttribute('aria-label',t('title'));d.setAttribute('translate','no');E.dialog=d;instance=E;E.suspended=false;E.draftKey=draftKey;
  var shell=node('div','rce-shell'),head=node('header','rce-head'),title=node('h2');title.innerHTML=window.RadaiDicomToolbar.icon('editor');title.appendChild(node('span','',t('title')));
  if(!inline){head.appendChild(title);head.appendChild(node('span','rce-spacer'));}var save=button('save',function(){mutate('save',{}).then(function(r){if(!r)return;E.dirty=false;E.savedReceipt=E.lastSavedReceipt=r;status(r.fallback?t('fallbackSaved'):t('saved'));if(r.download_url){download.href=r.download_url;download.hidden=false;download.textContent=t('download');}refreshControls();});},true);
  head.appendChild(save);var discardBtn=button('discardDraft',function(){if(!E.dirty||window.confirm(t('discard')))close(true);});head.appendChild(discardBtn);var closeBtn=button('close',function(){close();});head.appendChild(closeBtn);shell.appendChild(head);
  var identity=node('div','rce-identity');identity.setAttribute('aria-label',t('identification'));if(inline)head.prepend(identity);else shell.appendChild(identity);
  var body=node('div','rce-body'),side=node('aside','rce-side'),main=node('main','rce-main');body.append(side,main);shell.appendChild(body);
  var sourceLabel=node('label','',t('file')),sources=node('select');sourceLabel.appendChild(sources);side.appendChild(sourceLabel);
  sources.onchange=async function(){
   const previous=Array.from(sources.options).find(o=>o.textContent===E.session?.source_rtstruct)?.value||'';
   const dest=sources.value?sources.selectedOptions[0]?.textContent:'';
   if(drafts.has(sourceKey(dest))&&drafts.get(sourceKey(dest))!==E){sources.value=previous;status(t('draftKept'),true);return;}
   if(E.dirty&&!window.confirm(t('sourceChanged'))){sources.value=previous;return;}
   if(nv.active)toggleNV(false);stopWarming();
   const r=await mutate('import',{rs:sources.value,discard:true},false);
   if(!r){sources.value=previous;queueWarm();return;}
   drafts.delete(draftKey);cfg.rs=r.source_rtstruct||'';E.draftKey=draftKey=sourceKey(cfg.rs);
   clearJobs();paintQueue();E.sceneSerial++;E.sceneAbort?.abort();E.scene=null;E.meshes.clear();
   E.sceneControls?.dispose();E.sceneControls=null;E.sceneViewer?.dispose();E.sceneViewer=null;
   E.newSource=true;E.sceneKey=null;E.sceneComplete=false;E.opacity.clear();E.roi=null;E.warmed.clear();E.visible.clear();E.bits.clear();E.bitsFailed.clear();E.polys.clear();E.remote.clear();E.dirty=false;E.preview=null;E.savedReceipt=null;
   E.lastSavedReceipt=null;download.hidden=true;inter.hidden=true;consume(r);setTab(!r.rois.length);
  };
  const look={line:2,fill:25};
  try{const saved=JSON.parse(localStorage.getItem('radai.editor.look'))||{};
   if(saved.line>=1&&saved.line<=6)look.line=Number(saved.line);if(saved.fill>=0&&saved.fill<=100)look.fill=Number(saved.fill);}catch(_){}
  var tabs=node('div','rce-tabs');tabs.setAttribute('role','tablist');var tabOld=button('existing',function(){setTab(false);}),tabNew=button('addTab',function(){setTab(true);});
  [tabOld,tabNew].forEach(function(b){b.setAttribute('role','tab');tabs.appendChild(b);});side.appendChild(tabs);
  var rois=node('div','rce-rois');rois.setAttribute('role','listbox');rois.setAttribute('aria-label',t('rois'));side.appendChild(rois);
  var createBox=node('div'),nameLabel=node('label','',t('name')),name=node('input');name.maxLength=64;name.autocomplete='off';nameLabel.appendChild(name);
  var colorLabel=node('label','',t('color')),colorRow=node('div','rce-color-row'),color=node('input'),newAlpha=node('input');
  color.type='color';color.value='#ff3d4d';color.title=t('color');color.setAttribute('aria-label',t('color'));
  newAlpha.type='range';newAlpha.min=0;newAlpha.max=100;newAlpha.value=100;newAlpha.title=t('opacity');newAlpha.setAttribute('aria-label',t('opacity'));
  colorRow.append(color,newAlpha);
  function rgb(hex){return [1,3,5].map(function(i){return parseInt(hex.slice(i,i+2),16);});}
  function hex(rgb){return '#'+rgb.map(function(v){return Number(v).toString(16).padStart(2,'0');}).join('');}
  var createBtn=button('create',function(){mutate('new-roi',{name:name.value.trim(),color:rgb(color.value)}).then(function(r){if(r){E.roi=(r.rois||[]).slice(-1)[0]?.id;E.visible.add(E.roi);E.opacity.set(E.roi,Number(newAlpha.value)/100);newAlpha.value=100;name.value='';setTab(false);consume(r);E.toolbar.setTool('brush');E.tool='brush';}});},true);
  createBox.append(nameLabel,colorLabel,colorRow,createBtn);side.appendChild(createBox);
  side.appendChild(node('hr'));var hint=node('p','rce-status',t('select'));side.appendChild(hint);
  var toolRow=node('div','rce-tool-row'),tools=node('div','rce-tool-slot'),layoutBox=node('div','rce-layout');toolRow.append(tools,layoutBox);main.appendChild(toolRow);
  layoutBox.setAttribute('role','radiogroup');layoutBox.setAttribute('aria-label',t('layoutTitle'));
  [['tres','layoutThree','<rect x="3" y="5" width="5" height="14" rx="1"/><rect x="9.5" y="5" width="5" height="14" rx="1"/><rect x="16" y="5" width="5" height="14" rx="1"/>'],
   ['grande','layoutLarge','<rect x="3" y="4" width="12" height="16" rx="1"/><rect x="17" y="4" width="4" height="4.5" rx=".8"/><rect x="17" y="9.75" width="4" height="4.5" rx=".8"/><rect x="17" y="15.5" width="4" height="4.5" rx=".8"/>'],
   ['solo','layoutSolo','<rect x="3" y="4" width="18" height="16" rx="1.5"/><path d="M8 9V7h2M16 9V7h-2M8 15v2h2M16 15v2h-2"/>']].forEach(function(l){
   var b=node('button','rce-layout-bt');b.type='button';b.dataset.layout=l[0];b.setAttribute('role','radio');b.setAttribute('aria-checked','false');b.title=t(l[1]);b.setAttribute('aria-label',t(l[1]));
   b.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" aria-hidden="true">'+l[2]+'</svg>';layoutBox.append(b);
  });
  var windowPresets=node('select','rce-window-presets');
  var windowLabel=window.radaiFrase?window.radaiFrase('Janela'):'Janela';
  var presets=[['automática',null,null],['mediastino',40,400],['pulmão',-600,1500],['osso',400,1800]];
  presets.forEach(function(p,i){
   var item=node('option','',window.radaiFrase?window.radaiFrase(p[0]):p[0]);
   item.value=String(i); windowPresets.append(item);
  });
  windowPresets.setAttribute('aria-label',windowLabel);
  windowPresets.addEventListener('change',function(){
   var p=presets[Number(windowPresets.value)]; if(!p||!E.initialReady)return;
   Object.values(E.planes).forEach(function(v){v.center=p[1];v.width=p[2];});
   showPlanes();
  });
  var windowControl=node('label','rce-window-control',windowLabel);
  windowControl.hidden=true; windowControl.append(windowPresets); main.append(windowControl);
  var inter=node('section','rce-interpolation');inter.hidden=true;var interTitle=node('p');inter.appendChild(interTitle);inter.appendChild(node('p','',t('interpolationHelp')));var row=node('div','rce-row');
  row.appendChild(button('preview',function(){mutate('interpolate',{roi:E.roi,plane:'lps_'+inter.dataset.plane,apply:false},false).then(function(r){if(r){E.preview=r.preview_id;apply.hidden=false;status(t('previewReady'));refreshControls();showPlanes();}});}));
  var apply=button('apply',function(){mutate('interpolate',{roi:E.roi,plane:'lps_'+E.active,apply:true,preview_id:E.preview}).then(function(r){if(r){E.preview=null;inter.hidden=true;consume(r);}});},true);apply.hidden=true;row.appendChild(apply);
  row.appendChild(button('cancel',function(){E.preview=null;inter.hidden=true;showPlanes();}));inter.appendChild(row);main.appendChild(inter);

  __NV_PANEL__
  function iconButton(label,mark,cls){
   const b=node('button',cls,mark);b.type='button';b.title=label;b.setAttribute('aria-label',label);return b;
  }
  function initSidebar(){
   const toggle=iconButton(t('rois'),'☰','rce-list-toggle');head.prepend(toggle);
   function collapse(value){body.dataset.collapsed=String(value);toggle.setAttribute('aria-expanded',String(!value));}
   const narrow=matchMedia('(max-width:1050px)');collapse(narrow.matches);
   const adjust=()=>collapse(narrow.matches);
   narrow.addEventListener('change',adjust);E.detachMedia=()=>narrow.removeEventListener('change',adjust);
   toggle.onclick=()=>collapse(body.dataset.collapsed!=='true');
   const divider=node('div','rce-divider');side.after(divider);divider.tabIndex=0;divider.setAttribute('role','separator');divider.setAttribute('aria-orientation','vertical');divider.setAttribute('aria-label',t('rois'));
   function size(w){const value=Math.round(Math.min(body.clientWidth*.65,Math.max(108,w)));body.style.setProperty('--rce-list-width',value+'px');divider.setAttribute('aria-valuenow',value);}
   E.fitList=()=>{
    const labels=rois.querySelectorAll('.rce-roi-name');
    if(!labels.length)return;
    const ctx=document.createElement('canvas').getContext('2d'),style=getComputedStyle(labels[0]);
    ctx.font=style.fontWeight+' '+style.fontSize+' '+style.fontFamily;
    const width=Math.ceil(Math.max(...[...labels].map(l=>ctx.measureText(l.textContent).width)))+32;
    body.style.setProperty('--rce-names',width+'px');
    size(Math.max(252,width+177));
   };
   divider.onpointerdown=e=>{divider.setPointerCapture(e.pointerId);e.preventDefault()};
   divider.onpointermove=e=>{if(divider.hasPointerCapture(e.pointerId)){const b=body.getBoundingClientRect();size(getComputedStyle(body).direction==='rtl'?b.right-e.clientX:e.clientX-b.left)}};
   divider.onkeydown=e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();size(side.clientWidth+(e.key==='ArrowLeft'?-12:12))}};
  }
  function setupSlots(){
   const panes=[...grid.querySelectorAll('.rce-pane')];let mainPane=cfg.externalScene?scenePane:E.planes.axial.pane;
   function layoutMode(){return grid.dataset.layout==='tres'?'tres':grid.dataset.solo==='true'?'solo':'grande'}
   function setLayout(main){
    mainPane=main;if(main!==scenePane)activate(main.dataset.plane);
    panes.filter(p=>p!==main).forEach((p,i)=>p.dataset.slot=String(i+1));main.dataset.slot='main';
    for(const p of panes){const b=p.querySelector('.rce-promote');b.textContent=p===main&&grid.dataset.solo==='true'?'⤡':'⛶';b.setAttribute('aria-pressed',String(p===main));}
    const m=layoutMode();syncDock();for(const b of layoutBox.children)b.setAttribute('aria-checked',String(b.dataset.layout===m));
    if(!cfg.externalScene && E.sceneEnabled && main!==scenePane)showScene(false);
    requestAnimationFrame(()=>{Object.keys(E.planes).forEach(draw);E.sceneViewer?.draw();cfg.externalScene?.resize?.()});
   }
   for(const p of panes){
    const name=p.dataset.plane==='scene'?t('sceneTitle'):t(p.dataset.plane);
    const b=iconButton((window.radaiFrase?.('Ampliar')||'⛶')+' · '+name,'⛶','rce-promote');p.querySelector('header').append(b);
    const others=node('div','rce-plane-tabs');others.setAttribute('role','group');others.setAttribute('aria-label',t('layoutTitle'));
    for(const q of panes){
     if(q===scenePane&&!cfg.externalScene)continue;
     const go=node('button','',q===scenePane?t('sceneTitle'):t(q.dataset.plane));go.type='button';go.dataset.go=q.dataset.plane;go.setAttribute('aria-pressed',String(q===p));
     go.onclick=()=>{if(q!==p)setLayout(q);};others.append(go);
    }
    p.querySelector('header').firstElementChild.after(others);
    function promote(){
     if(grid.dataset.layout==='tres'){grid.dataset.layout='grande';grid.dataset.solo='false';setLayout(p);return}
     const main=p.dataset.slot==='main';grid.dataset.solo=String(main&&grid.dataset.solo!=='true');setLayout(p)}
    b.onclick=promote;p.addEventListener('dblclick',e=>{if(!e.target.closest('button,input,select'))promote()});
   }
   // A vista de contorno inicia no axial. A cena tem painel próprio.
   function setMode(m){
    if(!inline)try{localStorage.setItem('radai.editor.layout',m)}catch(_){}
    grid.dataset.layout=m==='tres'?'tres':'grande';grid.dataset.solo=String(m==='solo');
    setLayout(m==='solo'?(E.planes[E.active]?.pane||mainPane):m==='grande'&&!cfg.externalScene?E.planes.axial.pane:mainPane);
   }
   for(const b of layoutBox.children)b.onclick=()=>setMode(b.dataset.layout);
   let saved='tres';try{saved=localStorage.getItem('radai.editor.layout')||'tres'}catch(_){}
   E.showClickPlane=()=>{
    if(mainPane===scenePane&&grid.dataset.layout==='grande'){
     grid.dataset.solo='false';setLayout(E.planes[E.active]?.pane||E.planes.axial.pane);
    }
   };
   E.setLayout=setMode;setMode(inline?'grande':['tres','grande','solo'].includes(saved)?saved:'tres');
  }
  let floating=null,anchor=null;
  function closeMenu(restore){
   if(!floating)return;
   const menu=floating,old=anchor;floating=null;anchor=null;
   if(old){old.setAttribute('aria-expanded','false');if(restore&&old.isConnected)old.focus({preventScroll:true});}
   const radialMenu=menu.classList.contains('rce-radial');if(radialMenu)menu.dataset.closing='true';
   menu.dataset.open='false';menu.inert=true;
   if(matchMedia('(prefers-reduced-motion: reduce)').matches)menu.remove();else setTimeout(()=>menu.remove(),radialMenu?340:250);
  }
  function formatMM(v){return Number(v).toLocaleString(document.documentElement.lang||'pt-BR',{minimumFractionDigits:1,maximumFractionDigits:1})+' mm';}
  function paintDigits(box,text,dir){
   const old=box.dataset.text||'';box.dataset.text=text;box.style.setProperty('--dir',String(dir<0?-1:1));
   const slot=ch=>{const s=node('span','t-digit-slot');s.append(node('span','t-digit',ch));return s;};
   if(!old||matchMedia('(prefers-reduced-motion: reduce)').matches){box.replaceChildren(...[...text].map(slot));return;}
   let prefix=0;while(prefix<old.length&&prefix<text.length&&old[prefix]===text[prefix])prefix++;
   const slots=[...box.children];
   box.replaceChildren(...[...text].map((ch,i)=>{
    if(i<prefix&&slots[i])return slots[i];
    const s=node('span','t-digit-slot'),g=node('span','t-digit',ch);
    g.dataset.in='';g.style.setProperty('--delay','calc(var(--digit-enter-delay) + '+(i-prefix)+' * var(--digit-stagger))');
    g.addEventListener('animationend',()=>g.removeAttribute('data-in'),{once:true});
    if(i<old.length){const o=node('span','t-digit',old[i]);o.dataset.out='';o.setAttribute('aria-hidden','true');o.addEventListener('animationend',()=>o.remove(),{once:true});s.append(o);}
    s.append(g);return s;
   }));
  }
  function smoothForm(value,opts,onApply,onCancel){
   const min=opts.min??.5,max=10,step=.5;let v=-1;
   const form=node('form','rce-smooth'),row=node('div','rce-stepper'),less=iconButton(t('smoothLess'),'\u2212',''),more=iconButton(t('smoothMore'),'+','');
   const out=node('div','rce-smooth-value'),digits=node('span','rce-digits'),unit=node('span','rce-smooth-unit','mm');
   out.tabIndex=0;out.setAttribute('role','spinbutton');out.setAttribute('aria-label',t('smoothTitle'));out.setAttribute('aria-valuemin',String(min));out.setAttribute('aria-valuemax',String(max));
   out.append(digits,unit);row.append(less,out,more);
   const actions=node('div','rce-smooth-actions'),cancel=button('cancelAction',onCancel),ok=button(opts.apply||'smoothApply',null,true);ok.type='submit';actions.append(cancel,ok);
   form.append(node('p','rce-smooth-title',t('smoothTitle')),row,node('p','rce-smooth-hint',t('smoothHint')),actions);
   const shown=x=>Number(x).toLocaleString(document.documentElement.lang||'pt-BR',{minimumFractionDigits:1,maximumFractionDigits:1});
   function set(x,dir){x=Math.round(Math.max(min,Math.min(max,Number(x)||0))*2)/2;if(x===v)return;v=x;paintDigits(digits,shown(v),dir);
    out.setAttribute('aria-valuenow',String(v));out.setAttribute('aria-valuetext',v?formatMM(v):t('smoothOff'));less.disabled=v<=min;more.disabled=v>=max;}
   less.onclick=()=>set(v-step,-1);more.onclick=()=>set(v+step,1);
   out.addEventListener('keydown',e=>{const k=e.key;if(k==='ArrowUp'||k==='ArrowRight'){e.preventDefault();set(v+step,1)}else if(k==='ArrowDown'||k==='ArrowLeft'){e.preventDefault();set(v-step,-1)}else if(k==='Home'){e.preventDefault();set(min,-1)}else if(k==='End'){e.preventDefault();set(max,1)}});
   form.onsubmit=async e=>{e.preventDefault();ok.disabled=true;if(await onApply(v)===false)ok.disabled=false;};
   set(value,1);return {form:form,focus:()=>out.focus({preventScroll:true})};
  }
  function openSmooth(trigger,value,onApply,opts){
   opts=opts||{};if(anchor===trigger){closeMenu(true);return;}closeMenu(false);anchor=trigger;
   const menu=node('div','rce-menu'),items=node('div','rce-menu-items');floating=menu;
   const w=Math.min(250,d.clientWidth-10);menu.style.setProperty('--w',w+'px');menu.dataset.open='false';
   const f=smoothForm(value,opts,v=>{onApply(v);closeMenu(true);},()=>closeMenu(true));
   items.append(f.form);menu.append(items);d.append(menu);
   const h=items.offsetHeight+2,box=trigger.getBoundingClientRect(),root=d.getBoundingClientRect();menu.style.setProperty('--h',h+'px');
   positionMenu(menu,w,h,box.left,box.bottom+4);
   if(opts.above&&box.top-h-6>=root.top){menu.style.top='auto';menu.style.bottom=(window.innerHeight-box.top+6)+'px';}
   trigger.setAttribute('aria-expanded','true');menu.getBoundingClientRect();menu.dataset.open='true';f.focus();
  }
  function positionMenu(item,w,h,x,y){
   const root=d.getBoundingClientRect();item.style.left=Math.max(root.left+4,Math.min(x,root.right-w-4))+'px';item.style.top=Math.max(root.top+4,Math.min(y,root.bottom-h-4))+'px';
  }
  function rowMenu(trigger,roi){
   if(anchor===trigger){closeMenu(true);return;}closeMenu(false);anchor=trigger;
   const menu=node('div','rce-menu'),items=node('div','rce-menu-items'),mark=node('span','rce-menu-mark','•••');floating=menu;
   const w=Math.min(195,d.clientWidth-10);menu.style.setProperty('--w',w+'px');menu.dataset.open='false';items.setAttribute('role','menu');
   const center=iconButton(t('centerStructure'),t('centerStructure'),'');
   const rename=iconButton(t('rename'),t('rename'),'');
   const smooth=iconButton(t('smoothMenu'),t('smoothMenu'),'');
   for(const b of [center,rename,smooth]){b.setAttribute('role','menuitem');items.append(b)}
   rename.disabled=!!roi.display_only;smooth.disabled=!!roi.display_only||roi.editable===false||nv.open;
   smooth.onclick=()=>{
    const f=smoothForm(E.lastSmooth||2,{min:.5},async v=>{const r=await mutate('smooth',{roi:roi.id,mm:v});if(!r)return false;E.lastSmooth=v;closeMenu(false);consume(r);status(t('smoothTitle')+' · '+roi.name+' · '+formatMM(v));},()=>closeMenu(true));
    const w2=Math.min(250,d.clientWidth-10);menu.style.setProperty('--w',w2+'px');items.removeAttribute('role');items.replaceChildren(f.form);
    const h2=items.offsetHeight+2;menu.style.setProperty('--h',h2+'px');positionMenu(menu,w2,h2,box.right-w2,box.bottom);f.focus();
   };
   center.onclick=()=>{closeMenu(false);selectROI(roi.id);centerButton.click()};
   rename.onclick=()=>{
    const form=node('form'),label=node('label','',t('name')),input=node('input');
    input.value=roi.name;input.maxLength=64;input.required=true;label.append(input);
    const cancel=button('cancelAction',()=>closeMenu(true)),ok=button('applyAction');ok.type='submit';
    form.append(label,cancel,ok);items.removeAttribute('role');items.replaceChildren(form);
    menu.style.setProperty('--h',(items.offsetHeight+2)+'px');positionMenu(menu,w,items.offsetHeight+2,box.right-w,box.bottom);
    input.focus();input.select();
    form.onsubmit=async e=>{e.preventDefault();const value=input.value.trim();if(!value)return;
     if(value===roi.name){closeMenu(true);return;}ok.disabled=true;
     const r=await mutate('rename',{roi:roi.id,name:value});if(r){closeMenu(false);consume(r);
      rois.querySelector('[data-roi="'+roi.id+'"]')?.focus({preventScroll:true});}else{ok.disabled=false;input.focus();}
    };
   };
   menu.append(mark,items);d.append(menu);const h=items.offsetHeight+2,box=trigger.getBoundingClientRect();menu.style.setProperty('--h',h+'px');
   positionMenu(menu,w,h,box.right-w,box.bottom);trigger.setAttribute('aria-expanded','true');menu.getBoundingClientRect();menu.dataset.open='true';items.firstElementChild.focus({preventScroll:true});
   menu.addEventListener('keydown',e=>{if(items.getAttribute('role')==='menu'&&(e.key==='ArrowDown'||e.key==='ArrowUp')){e.preventDefault();const b=[...items.querySelectorAll('[role=menuitem]:not(:disabled)')],i=b.indexOf(document.activeElement);b[(i+b.length+(e.key==='ArrowUp'?-1:1))%b.length].focus()}});
  }
  const CONTOURS_ICON='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" aria-hidden="true"><path d="M4 7.5 12 4l8 3.5-8 3.5z"/><path d="m4 12 8 3.5 8-3.5"/><path d="m4 16.5 8 3.5 8-3.5"/></svg>';
  function zoomAt(a,cx,cy,f){
   const p=E.planes[a],m=matrix(p);if(!m)return;
   const r=p.canvas.getBoundingClientRect(),X=cx-r.left,Y=cy-r.top,z=Math.max(.25,Math.min(12,p.zoom*f));if(z===p.zoom)return;
   const u=(X-m.x)/(m.sx*p.w),v=(Y-m.y)/(m.sy*p.h);p.zoom=z;const n=matrix(p);
   p.pan=[p.pan[0]+X-(n.x+u*p.w*n.sx),p.pan[1]+Y-(n.y+v*p.h*n.sy)];draw(a);
  }
  function pickContour(x,y,choose){
   closeMenu(false);const list=E.session?.rois||[];if(!list.length)return;
   const menu=node('div','rce-menu rce-pick-menu'),items=node('div','rce-menu-items rce-pick');floating=menu;
   items.setAttribute('role','listbox');items.setAttribute('aria-label',t('contours'));
   const w=Math.min(240,d.clientWidth-10);menu.style.setProperty('--w',w+'px');menu.dataset.open='false';
   for(const r of list){
    const b=node('button','rce-pick-item');b.type='button';b.setAttribute('role','option');b.setAttribute('aria-selected',String(String(r.id)===String(E.roi)));b.title=r.name;
    const dot=node('i');dot.style.background='rgb('+r.color.join(',')+')';b.append(dot,node('span','rce-roi-name',r.name));
    b.onclick=()=>{closeMenu(false);if(E.busy||hasDrag())return;if(choose){choose(r.id);return;}E.roi=r.id;E.visible.add(r.id);E.preview=null;inter.hidden=true;consume(E.session);};
    items.append(b);
   }
   menu.append(items);d.append(menu);const h=items.offsetHeight+2;menu.style.setProperty('--h',h+'px');positionMenu(menu,w,h,x,y);
   menu.getBoundingClientRect();menu.dataset.open='true';
   const current=items.querySelector('[aria-selected=true]')||items.firstElementChild;current.scrollIntoView({block:'nearest'});current.focus({preventScroll:true});
   menu.addEventListener('keydown',e=>{if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();const b=[...items.children],i=b.indexOf(document.activeElement);b[(i+b.length+(e.key==='ArrowUp'?-1:1))%b.length].focus()}});
  }
  function radial(event,plane){
   event.preventDefault();if(E.busy||!E.initialReady)return;closeMenu(false);activate(plane);
   const keys=['brush','eraser','contours','pan','window','zoomIn','zoomOut','interpolate'],ox=event.clientX,oy=event.clientY;
   const tools=window.RadaiDicomToolbar;
   const choices=keys.map(key=>{
    if(key==='contours')return {label:t('contours'),icon:CONTOURS_ICON,disabled:!(E.session?.rois||[]).length,select:()=>pickContour(ox,oy)};
    const tool=E.toolbar.element.querySelector('[data-dicom-tool="'+key+'"]'),zoom=key==='zoomIn'||key==='zoomOut';
    return {label:tools.label(key),icon:tools.icon(key),disabled:!tool||tool.disabled,pressed:zoom?undefined:E.tool===key,
     select:zoom?()=>zoomAt(plane,ox,oy,key==='zoomIn'?1.25:.8):()=>{closeMenu(false);tool.click()}};
   });
   floating=tools.radial(d,d.getBoundingClientRect(),ox,oy,t('radialMenu'),choices);
  }
  function goTo(lps){
   const s=E.session,o=s.display_origin,step=s.display_spacing;if(!o)return;
   ['axial','coronal','sagittal'].forEach((k,i)=>{const p=E.planes[k];p.index=Math.max(0,Math.min(p.n-1,Math.round((lps[2-i]-o[2-i])/step[i])));p.pan=[0,0];});
   panToCrossing(Object.keys(E.planes).filter(k=>E.planes[k].zoom>1));
   E.measure=null;showPlanes();
  }
  // Leva ao centro do visor o ponto em que os três cortes se cruzam.
  function panToCrossing(planes){
   const ix=E.planes.sagittal.index,iy=E.planes.coronal.index,iz=E.planes.axial.index;
   for(const k of planes){const q=E.planes[k],m=matrix(q);if(!m)continue;const x=(k==='sagittal'?iy:ix)+.5,y=k==='axial'?iy+.5:q.h-iz-.5;q.pan=[(q.w/2-x)*m.sx,(q.h/2-y)*m.sy];}
  }
  // Leva a estrutura do 3D aos cortes, no ponto clicado e com o pincel na mão.
  function editROI(id,point){
   const roi=(E.session?.rois||[]).find(r=>r.id===id);if(!roi||E.busy||hasDrag())return;
   showScene(false);selectROI(id);
   if(point)goTo(point);else centerButton.click();
   if(roi.editable===false)return;
   E.toolbar.setTool('brush');E.tool='brush';E.measure=null;Object.keys(E.planes).forEach(draw);
  }
  function editFromScene(x,y){
   const hit=E.sceneViewer?.pick(x,y);
   if(hit)editROI(E.session.rois.find(r=>String(r.id)===hit.id)?.id,hit.point);else pickContour(x,y,editROI);
  }
  function centerOnCursor(e){
   if(instance!==E||E.closed||E.suspended||e.ctrlKey||e.metaKey||e.altKey||(e.key!=='l'&&e.key!=='L'))return;
   const tg=e.target;if(tg&&(tg.isContentEditable||['INPUT','SELECT','TEXTAREA'].includes(tg.tagName)))return;
   const a=E.hoverPlane,p=a&&E.planes[a];if(!p||!p.hover||!p.loaded||E.busy||hasDrag()||!E.initialReady)return;
   e.preventDefault();e.stopPropagation();
   const f=p.hover,u=Math.max(0,Math.min(p.w-1,Math.round(f[0]*p.w-.5))),v=Math.max(0,Math.min(p.h-1,Math.round(f[1]*p.h-.5)));
   const indices=a==='axial'?{axial:p.index,coronal:v,sagittal:u}:a==='coronal'?{axial:p.h-1-v,coronal:p.index,sagittal:u}:{axial:p.h-1-v,coronal:u,sagittal:p.index};
   Object.keys(indices).forEach(k=>{E.planes[k].index=indices[k];});
   panToCrossing(Object.keys(E.planes));
   E.measure=null;showPlanes();status(t('centeredOnCursor'));
  }
  document.addEventListener('keydown',centerOnCursor);
  // O arrasto do diâmetro pode terminar fora do corte; ali o menu do navegador também não aparece.
  const quietMenu=e=>{if(E.sizing?.moved&&e.target.tagName!=='CANVAS'){e.preventDefault();E.sizing=null;}};
  document.addEventListener('contextmenu',quietMenu,true);
  d.addEventListener('pointerdown',e=>{if(floating&&!floating.contains(e.target)&&!anchor?.contains(e.target))closeMenu(false)},true);
  d.addEventListener('keydown',e=>{if(e.key==='Escape'&&floating){e.preventDefault();e.stopPropagation();closeMenu(true)}},true);
  d.addEventListener('scroll',e=>{if(floating&&floating.contains(e.target))return;closeMenu(false)},true);

  var frame=node('div','rce-plane-frame'),grid=node('div','rce-planes');frame.append(grid);main.appendChild(frame);
  const dock=node('aside','rce-dock'),cameras=node('div','rce-camera-panel');
  dock.append(cameras,nvBar);grid.append(dock);
  function syncDock(){
   if(nv.open&&E.sceneEnabled&&!cfg.externalScene)showScene(false);
   const camera=!!E.sceneEnabled&&!cfg.externalScene;
   grid.dataset.view=cfg.externalScene?'external':camera?'3d':'mpr';
   dock.hidden=!nv.open&&!camera;cameras.hidden=!camera;
   grid.dataset.dock=String(!dock.hidden);
  }
  ['axial','sagittal','coronal'].forEach(function(plane){
   var pane=node('section','rce-pane'),ph=node('header'),label=node('span','',t(plane)),count=node('span'),canvas=node('canvas','rce-canvas'),range=node('input');
   pane.dataset.plane=plane;pane.dataset.active=String(plane===E.active);ph.append(label,count);canvas.tabIndex=0;canvas.setAttribute('aria-label',t(plane));range.type='range';range.min=0;range.step=1;range.value=0;range.setAttribute('aria-label',t(plane));
   pane.append(ph,canvas,range);grid.appendChild(pane);E.planes[plane]={pane:pane,canvas:canvas,range:range,count:count,label:label,index:0,zoom:1,pan:[0,0],img:null,overlay:null,serial:0,loaded:false,drag:null,center:null,width:null};
   range.addEventListener('input',function(){if(E.busy||hasDrag()){range.value=E.planes[plane].index;return;}E.measure=null;E.planes[plane].index=Number(range.value);loadPlane(plane);Object.keys(E.planes).forEach(draw);});
   canvas.addEventListener('pointerdown',function(e){down(plane,e);});canvas.addEventListener('pointermove',function(e){move(plane,e);});
   canvas.addEventListener('pointerup',function(e){up(plane,e);});canvas.addEventListener('pointercancel',function(e){if(E.sizing?.pointer===e.pointerId){E.sizing=null;draw(plane);}var p=E.planes[plane];if(!p.drag||p.drag.pointer!==e.pointerId)return;clearTimeout(p.windowTimer);p.windowTimer=null;p.drag=null;refreshControls();draw(plane);});
   canvas.addEventListener('pointerleave',function(){E.planes[plane].hover=null;if(E.hoverPlane===plane)E.hoverPlane=null;draw(plane);});
   canvas.addEventListener('mousedown',function(e){if(e.button===1)e.preventDefault();});
   canvas.addEventListener('contextmenu',function(e){const s=E.sizing;if(s){e.preventDefault();if(!s.done){s.menu=e;return;}E.sizing=null;if(s.moved)return;}radial(e,plane);});
   canvas.addEventListener('wheel',function(e){e.preventDefault();if(floating&&(floating.classList.contains('rce-radial')||floating.classList.contains('rce-pick-menu')))closeMenu(false);var p=E.planes[plane];if(E.busy||hasDrag()||!E.session)return;activate(plane);if(e.ctrlKey){zoomAt(plane,e.clientX,e.clientY,e.deltaY<0?1.15:1/1.15);return;}
    p.index=Math.max(0,Math.min(p.n-1,p.index+(e.deltaY>0?1:-1)*(plane==='axial'?-1:1)*(e.shiftKey?10:1)));range.value=p.index;E.measure=null;loadPlane(plane);Object.keys(E.planes).forEach(draw);},{passive:false});
  });
  var scenePane=node('section','rce-pane');scenePane.dataset.plane='scene';var sceneHead=node('header'),sceneStage=node('div','rce-scene-stage'),sceneCanvas=node('canvas'),sceneMessage=node('span','rce-scene-message',t('sceneHint'));sceneCanvas.setAttribute('aria-label',t('sceneTitle'));
  var sceneButton=button('show3d',function(){E.sceneEnabled=true;if(E.study3d)requestStudy();else requestScene();}),sceneName=node('span','',t('sceneTitle')),legend=node('div','rce-legend');legend.hidden=true;legend.setAttribute('role','group');legend.setAttribute('aria-label',t('cardiacStudy'));sceneHead.append(sceneName,sceneButton);sceneStage.append(sceneCanvas,legend,sceneMessage);scenePane.append(sceneHead,sceneStage);grid.appendChild(scenePane);E.sceneEnabled=!!cfg.externalScene;E.sceneSerial=0;
  function mountExternal(){var external=cfg.externalScene;if(!external?.element)return;var element=external.element,placeholder=document.createComment('contour-scene-return');element.parentNode?.insertBefore(placeholder,element);E.externalPlacement={element:element,placeholder:placeholder,style:element.getAttribute('style')};element.style.cssText+=';position:absolute;inset:0;width:100%;height:100%;min-height:0;';sceneStage.insertBefore(element,sceneMessage);sceneCanvas.hidden=true;}
  function restoreExternal(){var placed=E.externalPlacement;if(!placed)return;if(placed.placeholder.parentNode)placed.placeholder.replaceWith(placed.element);if(placed.style==null)placed.element.removeAttribute('style');else placed.element.setAttribute('style',placed.style);E.externalPlacement=null;cfg.externalScene?.resize?.();}
  mountExternal();
  var centerButton=button('centerStructure',function(){mutate('center',{roi:E.roi},false).then(function(r){if(!r)return;['axial','coronal','sagittal'].forEach(function(a,i){E.planes[a].index=Math.max(0,Math.min(E.planes[a].n-1,Math.round((r.display_indices||r.indices_zyx)[i])));E.planes[a].pan=[0,0];});if(E.sceneViewer)E.sceneViewer.center(r.center_lps);cfg.externalScene?.center?.(r.center_lps);showPlanes();});});side.appendChild(centerButton);
  var st=node('div','rce-status');st.setAttribute('role','status');st.setAttribute('aria-live','polite');main.appendChild(st);
  var load=node('div','rce-load');main.appendChild(load);
  var foot=node('footer','rce-footer'),note=node('span');note.appendChild(node('span','rce-dot','●'));note.appendChild(node('span','',t('review')));var local=node('span','',t('local')),download=node('a');download.hidden=true;download.download='';if(inline){note.textContent=t('studioNotice');note.title=t('review');}foot.append(note,local,download);shell.appendChild(foot);d.appendChild(shell);(cfg.inlineRoot||document.body).appendChild(d);
  d.addEventListener('cancel',function(e){e.preventDefault();close();});if(!inline)d.showModal();setTab(false);
  var resize=new ResizeObserver(function(){Object.keys(E.planes).forEach(draw);if(E.sceneViewer)E.sceneViewer.draw();cfg.externalScene?.resize?.();});resize.observe(grid);
  E.toolbar=window.RadaiDicomToolbar.mount(tools,{scope:grid,tool:E.tool,diameter:5,enabled:function(k){return !!E.session&&E.initialReady&&!E.busy&&!hasDrag()&&(!nv.open||['pan','window','zoomIn','zoomOut','fit'].includes(k))&&(!['brush','eraser','pencil','interpolate'].includes(k)||(!!E.roi&&currentROI()?.editable!==false))&& (k!=='undo'||E.session.can_undo)&&(k!=='redo'||E.session.can_redo);},
   tools:['pointer','pencil','brush','eraser','pan','measure','window','zoomIn','zoomOut','fit','interpolate','undo','redo'],
   onTool:function(k){if(E.sceneEnabled&&!cfg.externalScene)showScene(false);if(nv.active)toggleNV(false);E.tool=k;E.measure=null;Object.keys(E.planes).forEach(draw);if(k==='measure')status(t('measureHint'));},onDiameter:function(){Object.keys(E.planes).forEach(draw);},onAction:function(k){
    var p=E.planes[E.active];if(k==='zoomIn'||k==='zoomOut'){p.zoom=Math.max(.25,Math.min(12,p.zoom*(k==='zoomIn'?1.25:.8)));draw(E.active);}
    else if(k==='fit'){Object.keys(E.planes).forEach(function(a){E.planes[a].zoom=1;E.planes[a].pan=[0,0];draw(a);});}
    else if(k==='undo'||k==='redo')mutate(k,{}).then(consume);
    else if(k==='interpolate'){inter.hidden=!inter.hidden;inter.dataset.plane=E.active;interTitle.textContent=t('interpolate')+' · '+p.label.textContent;apply.hidden=true;}
   }});
  const studio3d=node('button','rce-button rce-recon-toggle',t('recon3d'));
  studio3d.type='button';studio3d.hidden=!!cfg.externalScene;
  studio3d.setAttribute('aria-expanded','false');
  studio3d.onclick=()=>showScene(!E.sceneEnabled||E.study3d);
  const cardiac=node('button','rce-button rce-study-toggle',t('cardiacStudy'));
  cardiac.type='button';cardiac.hidden=true;cardiac.title=t('cardiacHint');cardiac.setAttribute('aria-expanded','false');
  cardiac.onclick=()=>showScene(!E.sceneEnabled||!E.study3d,true);
  // O mesmo painel mostra as estruturas do RTSTRUCT ou o estudo cardíaco, nunca os dois juntos.
  function showScene(open,study=false){
   if(open&&(!E.initialReady||E.busy||hasDrag()))return;
   if(open&&nv.open)toggleNV(false);
   E.sceneEnabled=open;
   if(open&&E.study3d!==study){
    if(study)E.sceneStyle=E.sceneViewer?.style;
    E.study3d=study;E.sceneComplete=false;
    sceneName.textContent=t(study?'cardiacStudy':'sceneTitle');legend.hidden=true;
   }
   studio3d.setAttribute('aria-expanded',String(open&&!study));
   cardiac.setAttribute('aria-expanded',String(open&&study));
   if(open){stopWarming();sceneButton.textContent=t('update3d');}
   if(!open){E.sceneControls?.cancel();E.sceneAbort?.abort();E.sceneSerial++;queueWarm();}
   syncDock();
   if(open&&study)requestStudy();
   else if(open){
    if(E.sceneComplete&&E.sceneKey===sceneKey())E.sceneViewer?.draw();
    else requestScene();
   }
   requestAnimationFrame(()=>{Object.keys(E.planes).forEach(draw);if(open)E.sceneViewer?.draw();});
  }
  E.toolbar.element.append(windowControl,nvToggle,studio3d,cardiac);initSidebar();setupSlots();
  const search=node('input','rce-filter');search.type='search';search.placeholder=t('rois');search.setAttribute('aria-label',t('rois'));rois.before(search);
  search.addEventListener('input',()=>{for(const row of rois.children)row.hidden=!row.dataset.name.includes(search.value.toLocaleLowerCase())});
  // Valem para os três planos e ficam guardados neste navegador.
  const lookBox=node('div','rce-look');rois.before(lookBox);
  function lookSlider(key,label,mark,min,max,step){
   const box=node('label'),input=node('input');box.title=t(label);box.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true">'+mark+'</svg>';
   input.type='range';input.min=min;input.max=max;input.step=step;input.value=look[key];input.dataset.look=key;input.setAttribute('aria-label',t(label));
   input.oninput=()=>{look[key]=Number(input.value);try{localStorage.setItem('radai.editor.look',JSON.stringify(look));}catch(_){}Object.keys(E.planes).forEach(draw);};
   box.append(input);lookBox.append(box);
  }
  lookSlider('line','lineWidth','<path d="M3 6h18" stroke="currentColor" stroke-width="1.4"/><path d="M3 12h18" stroke="currentColor" stroke-width="2.8"/><path d="M3 19h18" stroke="currentColor" stroke-width="4.6"/>',1,6,.5);
  lookSlider('fill','planeFill','<circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M12 3.5a8.5 8.5 0 0 1 0 17z" fill="currentColor"/>',0,100,5);
  if(!inline){const help=node('details','rce-help');help.append(node('summary','','?'),node('p','',t('scenePartial')));title.after(help);}
  E.status=status;
  function setTab(isNew){tabOld.setAttribute('aria-selected',String(!isNew));tabNew.setAttribute('aria-selected',String(isNew));rois.hidden=isNew;for(const extra of side.querySelectorAll('.rce-filter,.rce-look'))extra.hidden=isNew;createBox.hidden=!isNew;if(isNew)setTimeout(function(){name.focus();},0);}
  function status(s,error){st.textContent=s||'';st.dataset.error=String(!!error);}
  function currentROI(){return (E.session?.rois||[]).find(function(r){return String(r.id)===String(E.roi);});}
  function hasDrag(){return Object.values(E.planes).some(function(p){return !!p.drag;});}
  function activate(plane){E.active=plane;Object.keys(E.planes).forEach(function(k){E.planes[k].pane.dataset.active=String(k===plane);});}
  function refreshControls(){cardiac.hidden=!!cfg.externalScene||!E.session?.cardiac_study;var locked=E.busy||hasDrag(),only=!!nv.open;save.disabled=!E.session||!E.initialReady||locked||!E.dirty;createBtn.disabled=!E.session||!E.initialReady||locked||only;sources.disabled=!E.session||!E.initialReady||locked||only;closeBtn.disabled=!!E.session&&locked;apply.disabled=locked||!E.preview;
   tabOld.disabled=tabNew.disabled=locked||only;discardBtn.disabled=locked;centerButton.disabled=locked||only||!E.roi||!E.initialReady;sceneButton.disabled=locked||!E.initialReady;windowPresets.disabled=locked||!E.initialReady;rois.querySelectorAll('button,.rce-swatch').forEach(function(b){b.disabled=locked||(only&&!b.classList.contains('rce-eye'));});
   if(E.toolbar)E.toolbar.refresh();Object.values(E.planes).forEach(function(p){p.range.disabled=locked;});}
  function busy(v,msg){E.busy=v;d.setAttribute('aria-busy',String(v));refreshControls();if(msg)status(msg);}
  async function call(path,data){var o={method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)},r=await fetch('/api/contour-edit/'+path,o),j;
   try{j=await r.json();}catch(_){throw Error(t('failed'));}if(!r.ok||j.error||j.erro)throw Error(j.error?errorText(j.error):(j.detail||j.erro||t('failed')));return j;}
  async function mutate(path,data,changes){if(E.closed||!E.session||E.busy||hasDrag())return null;busy(true,path==='save'?t('saving'):t('busy'));
   try{var r=await call(path,Object.assign({s:E.session.session,csrf:E.session.csrf,revision:E.session.revision},data));if(E.closed)return null;
    if(changes!==false&&path!=='save'){E.dirty=true;E.savedReceipt=null;E.preview=null;}if(path==='interpolate')E.preview=null;if(r.revision!=null)E.session.revision=r.revision;status(path==='save'?t('saved'):E.dirty?t('changed'):t('ready'));return r;
   }catch(err){if(!E.closed)status(err.message,true);return null;}finally{if(!E.closed)busy(false);}}
  function consume(data){if(!data||E.closed)return;var old=E.session;E.session=Object.assign({},E.session||{},data);if(!E.session.csrf&&old)E.session.csrf=old.csrf;
   const present=new Set((E.session.rois||[]).map(r=>r.id));
   for(const id of E.visible)if(!present.has(id))E.visible.delete(id);
   for(const id of E.opacity.keys())if(!present.has(id))E.opacity.delete(id);
   for(const id of E.bits.keys())if(!present.has(id))E.bits.delete(id);
   identity.replaceChildren();var ident=E.session.identity||{};[['patient',ident.patient_name],['patientId',ident.patient_id],['study',ident.study_description||ident.study_date],['series',[(ident.modality||''),(ident.series_number||''),(ident.series_description||'')].filter(Boolean).join(' · ')]].forEach(function(pair){if(!pair[1])return;var item=node('span');item.append(node('b','',t(pair[0])+':'),node('span','',pair[1]));identity.appendChild(item);});
   windowControl.hidden=ident.modality!=='CT';
   var options=E.session.rs_files||[];sources.replaceChildren();var empty=node('option','',t('empty'));empty.value='';sources.appendChild(empty);
   options.forEach(function(f){var o=node('option','',f.name||f.label||f.rs||f.id||f);o.value=f.id||f.rs||f.name||f;sources.appendChild(o);if(f.name===E.session.source_rtstruct)o.selected=true;});if(E.session.rs)sources.value=E.session.rs;
   if(!(E.session.rois||[]).some(function(r){return String(r.id)===String(E.roi);})){
    E.roi=E.session.rois?.find(r=>r.editable!==false)?.id||E.session.rois?.[0]?.id||null;
    if(E.roi!==null)E.visible.add(E.roi);
    if(!E.loaded||E.newSource)for(const roi of E.session.rois)E.visible.add(roi.id);
   }
   rois.replaceChildren();(E.session.rois||[]).forEach(function(r){var wrap=node('div','rce-roi-row'),b=node('button');wrap.dataset.name=r.name.toLocaleLowerCase();wrap.hidden=!wrap.dataset.name.includes(search.value.toLocaleLowerCase());b.type='button';b.setAttribute('role','option');var selected=String(r.id)===String(E.roi);b.setAttribute('aria-selected',String(selected));b.append(node('span','rce-roi-name',r.name));b.title=r.name;if(r.edited)b.appendChild(node('small','','●'));
    b.dataset.roi=r.id;var label=node('small','rce-roi-state');b.appendChild(label);paintState(b,r);
    var visible=E.visible.has(r.id), eye=iconButton(t('rois')+' · '+r.name,'','rce-eye');eye.setAttribute('aria-pressed',String(visible));
    eye.innerHTML=visible?'<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor"><path d="M2 12s4-6 10-6 10 6 10 6-4 6-10 6S2 12 2 12Z"/><circle cx="12" cy="12" r="2"/></svg>':'<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor"><path d="M2 12s4 5 10 5 10-5 10-5M4 20 20 4"/></svg>';
    b.onclick=function(){if(E.busy||hasDrag())return;if(nv.active)toggleNV(false);E.roi=r.id;E.visible.add(r.id);E.preview=null;inter.hidden=true;consume(E.session);};
    eye.onclick=function(){if(E.busy||hasDrag())return;if(visible)E.visible.delete(r.id);else E.visible.add(r.id);consume(E.session);};
    const more=iconButton(r.name+' · '+t('rois'),'⋯','rce-dots');more.setAttribute('aria-haspopup','menu');more.setAttribute('aria-expanded','false');more.onclick=()=>rowMenu(more,r);
    const focus=iconButton(t('centerStructure')+' · '+r.name,'⌖','rce-focus');
    focus.onclick=()=>{if(E.busy||hasDrag())return;E.roi=r.id;E.visible.add(r.id);consume(E.session);centerButton.click();};
    const swatch=node('input','rce-swatch');swatch.type='color';swatch.value=hex(r.color);
    swatch.title=t('color')+' · '+r.name;swatch.setAttribute('aria-label',swatch.title);
    swatch.onchange=async()=>{
     const changed=await mutate('recolor',{roi:r.id,color:rgb(swatch.value)});
     if(changed)consume(changed);else swatch.value=hex(r.color);
    };
    const alpha=node('input','rce-alpha');alpha.type='range';alpha.min=0;alpha.max=100;
    alpha.value=Math.round((E.opacity.get(r.id)??1)*100);
    alpha.title=t('opacity')+' · '+r.name;alpha.setAttribute('aria-label',alpha.title);alpha.hidden=!visible||!!cfg.externalScene;
    alpha.oninput=()=>{const value=Number(alpha.value)/100;E.opacity.set(r.id,value);E.sceneViewer?.opacity(r.id,value);Object.keys(E.planes).forEach(draw);};
    wrap.append(swatch,b,alpha,focus,eye,more);rois.appendChild(wrap);});
   if(!E.loaded||E.newSource){E.fitList();E.newSource=false;}
   var shape=E.session.display_shape||E.session.shape,spacing=E.session.display_spacing||E.session.spacing;if(shape&&spacing){Object.keys(E.planes).forEach(function(a){var p=E.planes[a],axes=a==='axial'?[0,1,2]:a==='coronal'?[1,0,2]:[2,0,1];p.n=shape[axes[0]];p.h=shape[axes[1]];p.w=shape[axes[2]];p.sy=spacing[axes[1]];p.sx=spacing[axes[2]];
    if(!E.loaded){p.index=Math.floor(p.n/2);if(ident.modality==='CT'){p.center=40;p.width=400;windowPresets.value='1';}}p.range.max=p.n-1;p.range.value=p.index;
    p.label.textContent=t(a);
    p.edges=a==='axial'?{left:'R',right:'L',top:'A',bottom:'P'}:a==='coronal'?{left:'R',right:'L',top:'S',bottom:'I'}:{left:'A',right:'P',top:'S',bottom:'I'};
   });E.loaded=true;}
   hint.textContent=currentROI()?.display_only?readOnlyText(currentROI()):currentROI()?.editable===false?t('unsupportedROI'):t('select');refreshControls();if(E.initialReady){scheduleScene();queueWarm();return showPlanes();}return preload();
  }
  // Exibir apenas fatias inteiras durante a transferência. As máscaras chegam em segundo plano.
  var loadBox=node('div','rce-load-progress'),loadMeter=node('progress'),loadInfo=node('span','rce-load-info');
  loadMeter.max=1;loadMeter.value=0;loadBox.append(loadMeter,loadInfo);
  function loadProgress(text,fraction){if(!loadBox.isConnected)load.append(loadBox);loadInfo.textContent=text;if(fraction==null)loadMeter.removeAttribute('value');else loadMeter.value=fraction;}
  async function preload(){
   var shape=E.session.display_shape;
   try{
    loadProgress(t('loadVolume'),0);
    E.volumeAbort=new AbortController();
    E.vol=await window.RadaiEditorVolume.loadVolume('/api/contour-edit/volume?'+new URLSearchParams({s:E.session.session}),shape,
     function(f,vol,available){
      if(E.closed||E.suspended)return;
      loadProgress(t('loadVolume')+' · '+Math.floor(f*100)+'%',f);
      if(!vol||!available||f===1||performance.now()<(E.nextSlice||0))return;
      const p=E.planes.axial,w=E.session.window||{},i=Math.min(available-1,p.index);
      E.nextSlice=performance.now()+90;
      p.img=window.RadaiEditorVolume.render(vol,'axial',i,p.center??w.center,p.width??w.width,p.img||node('canvas'));
      p.count.textContent=(i+1)+' / '+p.n;load.dataset.streaming='true';draw('axial');
     },E.volumeAbort.signal);
   }catch(err){
    E.vol=null;if(E.closed||err.name==='AbortError')return [false];
    E.planes.axial.img=null;loadBox.remove();return Promise.all([loadPlane('axial')]);
   }
   loadBox.remove();if(E.closed)return [false];
   return showPlanes();
  }
  function pendingROIs(){
   return (E.session?.rois||[]).filter(function(r){var b=E.bits.get(r.id);return r.editable!==false&&!r.display_only&&(!b||b.geometry!==r.geometry)&&!E.bitsFailed.has(r.id+'@'+r.geometry);});
  }
  async function ensureBits(progress){
   if(!E.vol||E.loader||E.closed||E.suspended)return;
   var done=0;const loader=E.loader=new AbortController();
   try{
    for(;;){
     if(E.closed||E.suspended||loader!==E.loader)break;
     var list=pendingROIs();if(!list.length)break;
     var rank=function(r){return String(r.id)===String(E.roi)?0:E.visible.has(r.id)?1:2;};
     list.sort(function(a,b){return rank(a)-rank(b);});
     var roi=list[0],geometry=roi.geometry;setState(roi,'loading');
     try{
      var response=await fetch('/api/contour-edit/roi-bits?'+new URLSearchParams({s:E.session.session,roi:roi.id}),{signal:loader.signal});
      if(E.closed||E.loader!==loader)break;
      if(!response.ok){var failure=await response.json().catch(function(){return {};});if(loader!==E.loader)break;E.bitsFailed.add(roi.id+'@'+geometry);setState(roi,failure.error||'EDIT_FAILED');continue;}
      var entry=window.RadaiEditorVolume.parseBits(await response.arrayBuffer()),live=E.session.rois.find(function(r){return r.id===roi.id;});
      if(loader!==E.loader||!live)break;
      if(entry.geometry!==live.geometry){if(geometry===live.geometry)E.bitsFailed.add(roi.id+'@'+geometry);continue;}
      if(entry.display_only){if(live)noteLayer(live,entry);E.bitsFailed.add(roi.id+'@'+geometry);}
      else{E.bits.set(roi.id,entry);setState(roi,'ready');}
      done++;if(progress)progress(done);
      if(E.initialReady&&(E.visible.has(roi.id)||String(roi.id)===String(E.roi)))Object.keys(E.planes).forEach(refreshLayers);
     }catch(err){if(loader!==E.loader||err.name==='AbortError')break;E.bitsFailed.add(roi.id+'@'+geometry);setState(roi,'EDIT_FAILED');}
    }
   }finally{if(E.loader===loader)E.loader=null;}
  }
  function polygonsFor(roi,entry,a,index){
   var key=roi.id+'|'+entry.geometry+'|'+a+'|'+index,hit=E.polys.get(key);
   if(hit){E.polys.delete(key);E.polys.set(key,hit);return hit;}
   var p=E.planes[a],polys;
   if(a==='axial'&&entry.rings)polys=entry.rings[String(index)]||[];
   else{var s=window.RadaiEditorVolume.slice(entry,E.vol.shape,a,index);polys=s?window.RadaiEditorVolume.contours(s,p.w,p.h):[];}
   E.polys.set(key,polys);if(E.polys.size>900)E.polys.delete(E.polys.keys().next().value);
   return polys;
  }
  function remoteWanted(){
   var out=[];
   for(var id of E.visible){var roi=E.session.rois.find(function(r){return r.id===id;});if(roi&&roi.display_only)out.push({id:id,preview:''});}
   if(E.preview){if(nv.active&&nv.roi===0)out.push({id:0,preview:E.preview});else if(!nv.active&&E.roi!=null)out.push({id:E.roi,preview:E.preview});}
   return out;
  }
  function localLayers(a){
   var p=E.planes[a],out=[],interp=E.preview&&!nv.active;
   for(var id of E.visible){
    var roi=E.session.rois.find(function(r){return r.id===id;});
    if(!roi||roi.display_only||roi.editable===false||(interp&&String(id)===String(E.roi)))continue;
    var entry=E.bits.get(id);if(!entry||entry.geometry!==roi.geometry)continue;
    out.push({roi:id,color:roi.color,polygons:polygonsFor(roi,entry,a,p.index),points:[]});
   }
   return out;
  }
  function remoteLayers(a){
   var p=E.planes[a],out=[];
   for(var w of remoteWanted()){
    var key=[w.id,w.preview,a,p.index,E.session.revision].join('|'),hit=E.remote.get(key);
    if(hit){if(hit.layer)out.push(hit.layer);continue;}
    E.remote.set(key,{});fetchRemote(w,a,p.index,key);
   }
   return out;
  }
  async function fetchRemote(w,a,index,key){
   const session=E.session.session,revision=E.session.revision;
   const valid=()=>!E.closed&&!E.suspended&&E.session?.session===session&&E.session.revision===revision;
   var q=new URLSearchParams({s:E.session.session,plane:'lps_'+a,index:index,roi:w.id,revision:E.session.revision});
   if(w.preview)q.set('preview_id',w.preview);
   try{
    var response=await fetch('/api/contour-edit/overlay?'+q),layer=await response.json();if(!valid()||layer.revision!=null&&layer.revision!==revision){E.remote.delete(key);return;}
    var roi=E.session.rois.find(function(r){return r.id===w.id;});
    if(!response.ok){E.remote.delete(key);if(w.id===0)previewFailed(w.preview);else if(roi)setState(roi,layer.error||'EDIT_FAILED');return;}
    if(roi&&w.id!==0)noteLayer(roi,layer);
    layer.roi=w.id;layer.previewToken=w.preview;E.remote.set(key,{layer:layer});if(E.remote.size>300)E.remote.delete(E.remote.keys().next().value);
    if(E.planes[a].index===index)refreshLayers(a);
   }catch(err){E.remote.delete(key);if(valid()&&w.id===0)previewFailed(w.preview);}
  }
  function refreshLayers(a){var p=E.planes[a];if(!E.vol||!E.session||!p.w)return;p.layers=localLayers(a).concat(remoteLayers(a));draw(a);}
  function paintLocal(a){
   var p=E.planes[a],w=E.session.window||{};
   p.img=window.RadaiEditorVolume.render(E.vol,a,p.index,p.center!=null?p.center:w.center,p.width!=null?p.width:w.width,p.img&&p.img.tagName==='CANVAS'?p.img:document.createElement('canvas'));
   p.loaded=true;refreshLayers(a);
  }
  function paintState(b,r){
   var label=b.querySelector('.rce-roi-state'), value=E.warmed.get(r.id);
   if(!label)return;
   var code=r.editable===false?'UNSUPPORTED_CONTOUR':value;
   if(r.display_only){label.textContent='🔒';label.title=readOnlyText(r);b.title=r.name+' · '+label.title;return;}
   label.textContent=(!code||code==='ready'?'':code==='loading'?'…':'⚠');
   label.title=(!code?'':code==='ready'?t('ready'):code==='loading'?t('loading'):errorText(code));
  }
  function readOnlyText(r){return ['FOV_EDGE','AMBIGUOUS_HOLES'].includes(r.reason)?errorText(r.reason):t('offPlane')}
  function noteLayer(roi,layer){
   if(!layer.display_only)return;
   roi.editable=false;roi.display_only=true;roi.reason=layer.reason;
   if(E.roi===roi.id){hint.textContent=readOnlyText(roi);refreshControls();}
   setState(roi,'ready');
  }
  function setState(r,code){
   E.warmed.set(r.id,code);
   var row=rois.querySelector('[data-roi="'+r.id+'"]');
   if(row)paintState(row,r);
  }
  function stopWarming(){
   clearTimeout(E.warmTimer);
   if(E.loader){E.loader.abort();E.loader=null;}
   if(E.warmRequest)E.warmRequest.abort();
   E.warmRequest=null;
   for(var [id,v] of E.warmed)if(v==='loading')E.warmed.delete(id);
  }
  function queueWarm(){
   clearTimeout(E.warmTimer);
   if(E.closed||E.suspended||!E.initialReady||E.warmRequest||(E.sceneEnabled&&!cfg.externalScene))return;
   if(E.vol){ensureBits();return;}
   E.warmTimer=setTimeout(warmNext,180);
  }
  async function warmNext(){
   if(E.closed||E.suspended||!E.session)return;
   if(E.busy||hasDrag()){queueWarm();return;}
   var roi=E.session.rois.find(r=>E.visible.has(r.id)&&r.editable!==false&&!E.warmed.has(r.id));
   if(!roi)return;
   var abort=new AbortController(), rev=E.session.revision;
   E.warmRequest=abort;setState(roi,'loading');
   try{
    var response=await fetch('/api/contour-edit/prepare-roi',{method:'POST',headers:{'Content-Type':'application/json'},
     body:JSON.stringify({s:E.session.session,csrf:E.session.csrf,revision:rev,roi:roi.id}),signal:abort.signal});
    var data=await response.json();
    if(E.warmRequest!==abort||E.closed||E.suspended)return;
    if(E.session.revision!==rev||data.error==='STALE_REVISION')E.warmed.delete(roi.id);
    else {noteLayer(roi,data);setState(roi,response.ok?'ready':data.error||'EDIT_FAILED');}
   }catch(error){
    if(error.name!=='AbortError'&&E.warmRequest===abort)setState(roi,'EDIT_FAILED');
   }finally{if(E.warmRequest===abort){E.warmRequest=null;queueWarm();}}
  }
  function loadPlane(a){
   var p=E.planes[a];if(!E.vol)return loadPlaneServer(a);
   if(!E.session||!p.w)return Promise.resolve(false);
   p.count.textContent=(p.index+1)+' / '+p.n;p.range.value=p.index;
   if(p.layersAbort)p.layersAbort.abort();
   paintLocal(a);return Promise.resolve(true);
  }
  async function loadPlaneServer(a){
   var p=E.planes[a];if(!E.session||!p.w)return false;
   var serial=++p.serial,index=p.index,revision=E.session.revision;
   var q=new URLSearchParams({s:E.session.session,plane:'lps_'+a,index:index});
   if(p.center!=null){q.set('center',p.center);q.set('width',p.width);}
   var key=q.toString();
   p.count.textContent=(index+1)+' / '+p.n;p.range.value=index;
   if(p.layersAbort)p.layersAbort.abort();
   var abort=new AbortController();p.layersAbort=abort;p.layers=[];
   function valid(){return !E.closed&&!E.suspended&&serial===p.serial&&revision===E.session.revision;}
   try{
    if(!p.img||key!==p.imageKey){
     p.img=null;p.loaded=false;draw(a);
     var response=await fetch('/api/contour-edit/image?'+q,{signal:abort.signal});
     if(!response.ok){var failure=await response.json();throw Error((failure.error||'EDIT_FAILED')+' · '+errorText(failure.error||'EDIT_FAILED'));}
     var url=URL.createObjectURL(await response.blob()),img=new Image();
     try{img.src=url;await img.decode();}finally{URL.revokeObjectURL(url);}
     if(!valid())return false;p.img=img;p.imageKey=key;
    }
    p.loaded=true;draw(a);
    async function overlays(){
     for(var id of [...E.visible,...(nv.active&&nv.roi===0&&E.preview?[0]:[])]){
      if(!valid())return;
      var roi=E.session.rois.find(r=>r.id===id);
      if(!roi&&id===0&&nv.active)roi={id:0,editable:true};
      if(!roi||(roi.editable===false&&!roi.display_only))continue;
      var oq=new URLSearchParams({s:E.session.session,plane:'lps_'+a,index:index,roi:id,revision:revision});
      if(id===(nv.active?nv.roi:E.roi)&&E.preview)oq.set('preview_id',E.preview);
      try{
       var r=await fetch('/api/contour-edit/overlay?'+oq,{signal:abort.signal}),layer=await r.json();
       if(!valid()||layer.revision!=null&&layer.revision!==revision)return;
       if(!r.ok){if(id===0)previewFailed(oq.get('preview_id'));else setState(roi,layer.error||'EDIT_FAILED');continue;}
       if(E.visible.has(id)||id===0){if(id!==0)noteLayer(roi,layer);layer.roi=id;layer.previewToken=oq.get('preview_id');p.layers.push(layer);draw(a);}
      }catch(error){if(valid()&&error.name!=='AbortError'){if(id===0)previewFailed(oq.get('preview_id'));else setState(roi,'EDIT_FAILED');}}
     }
    }
    overlays();return true;
   }catch(error){if(valid()&&error.name!=='AbortError'){status(error.message,true);draw(a);}return false;}
  }
  function showPlanes(){return Promise.all(Object.keys(E.planes).map(loadPlane));}
  function matrix(p){var c=p.canvas,rect=c.getBoundingClientRect();if(!rect.width||!rect.height||!p.w)return null;
   var ratio=window.devicePixelRatio||1,w=Math.round(rect.width*ratio),h=Math.round(rect.height*ratio);if(c.width!==w||c.height!==h){c.width=w;c.height=h;}
   var k=Math.min(rect.width/(p.w*p.sx),rect.height/(p.h*p.sy))*.94*p.zoom;
   return {sx:p.sx*k,sy:p.sy*k,x:rect.width/2-p.w*p.sx*k/2+p.pan[0],y:rect.height/2-p.h*p.sy*k/2+p.pan[1],ratio:ratio,width:rect.width,height:rect.height};}
  function point(p,e){var m=matrix(p),r=p.canvas.getBoundingClientRect();if(!m)return null;var u=(e.clientX-r.left-m.x)/(m.sx*p.w),v=(e.clientY-r.top-m.y)/(m.sy*p.h);
   return u>=0&&u<=1&&v>=0&&v<=1?[u,v]:null;}
  function draw(a){var p=E.planes[a],m=matrix(p);if(!m)return;var c=p.canvas.getContext('2d');c.setTransform(m.ratio,0,0,m.ratio,0,0);c.fillStyle='#02050a';c.fillRect(0,0,m.width,m.height);
   if(!p.img)return;c.save();c.imageSmoothingEnabled=true;c.imageSmoothingQuality='high';c.translate(m.x,m.y);c.scale(m.sx,m.sy);c.drawImage(p.img,0,0,p.w,p.h);
   var roi=currentROI(),color=roi?'rgb('+roi.color.join(',')+')':'#ff3d4d';c.strokeStyle=color;c.fillStyle=color;
   function line(points,closed,width){if(!points||!points.length)return;c.beginPath();points.forEach(function(pt,i){var x=pt[0]*p.w,y=pt[1]*p.h;i?c.lineTo(x,y):c.moveTo(x,y);});if(closed)c.closePath();c.lineWidth=width||1.7/Math.max(m.sx,m.sy);c.stroke();}
   (p.layers||[]).forEach(function(layer){
    const alpha=E.opacity.get(layer.roi)??1,active=layer.roi===E.roi;if(!alpha)return;
    c.fillStyle=c.strokeStyle='rgb('+layer.color.join(',')+')';
    // Anel ambíguo fica só na linha: preencher afirmaria um lado de dentro que o arquivo não diz.
    if(look.fill&&!layer.display_only){
     c.globalAlpha=alpha*look.fill/100;c.beginPath();
     layer.polygons.forEach(function(poly){poly.forEach(function(pt,i){i?c.lineTo(pt[0]*p.w,pt[1]*p.h):c.moveTo(pt[0]*p.w,pt[1]*p.h);});c.closePath();});
     c.fill('evenodd');
    }
    c.globalAlpha=Math.min(1,.3+alpha);c.lineJoin='round';
    layer.polygons.forEach(function(poly){line(poly,true,look.line*(active?1.7:1)/Math.max(m.sx,m.sy));});
    const dot=Math.max(2.5,look.line+.5);
    for(const pt of (layer.points||[]))c.fillRect(pt[0]*p.w-dot/2/m.sx,pt[1]*p.h-dot/2/m.sy,dot/m.sx,dot/m.sy);
   });
   c.globalAlpha=1;
   for(const layer of p.layers||[])if(layer.roi===0)previewDrawn(layer.previewToken,layer,a);
   // O traço recém-enviado continua visível até chegarem os bits novos da ROI.
   var sk=p.drag||(p.ghost&&p.ghost.index===p.index&&E.bits.get(p.ghost.target.roi)?.geometry===p.ghost.geometry?p.ghost:null);
   if(sk&&sk.points&&['brush','eraser','pencil'].includes(sk.tool)){c.save();c.setTransform(m.ratio,0,0,m.ratio,0,0);c.lineCap='round';c.lineJoin='round';c.globalAlpha=.65;c.strokeStyle=sk.tool==='eraser'?'#ffffff':color;
    var pts=sk.points;c.beginPath();pts.forEach(function(pt,i){var x=m.x+pt[0]*p.w*m.sx,y=m.y+pt[1]*p.h*m.sy;i?c.lineTo(x,y):c.moveTo(x,y);});
    if(sk.tool==='pencil')c.closePath();else if(pts.length===1)c.lineTo(m.x+pts[0][0]*p.w*m.sx+.01,m.y+pts[0][1]*p.h*m.sy);
     c.lineWidth=sk.tool==='pencil'?1.5:sk.target.diameter*m.sx/p.sx;c.stroke();c.restore();}
   if(E.measure?.plane===a&&E.measure.index===p.index){c.strokeStyle='#ffde69';line(E.measure.points,false,2/Math.max(m.sx,m.sy));}
   c.restore();if(p.edges){c.font='12px system-ui';c.fillStyle='#a5c9e6';c.textAlign='center';c.fillText(p.edges.top,m.width/2,16);c.fillText(p.edges.bottom,m.width/2,m.height-9);c.textAlign='left';c.fillText(p.edges.left,8,m.height/2);c.textAlign='right';c.fillText(p.edges.right,m.width-8,m.height/2);}
   if(E.session&&p.loaded){
    const ix=E.planes.sagittal.index,iy=E.planes.coronal.index,iz=E.planes.axial.index;
    const x=(a==='sagittal'?iy:ix)+.5,y=a==='axial'?iy+.5:p.h-iz-.5;
    c.save();c.strokeStyle='#d9b763';c.lineWidth=1;c.setLineDash([2,4]);c.beginPath();c.moveTo(m.x+x*m.sx,m.y);c.lineTo(m.x+x*m.sx,m.y+p.h*m.sy);c.moveTo(m.x,m.y+y*m.sy);c.lineTo(m.x+p.w*m.sx,m.y+y*m.sy);c.stroke();c.restore();
   }
   const sizing=E.sizing?.plane===a&&E.sizing.moved&&!E.sizing.done;
   if(p.hover&&(sizing||['brush','eraser'].includes(E.tool))&&p.loaded){
    const x=m.x+p.hover[0]*p.w*m.sx,y=m.y+p.hover[1]*p.h*m.sy;c.strokeStyle=E.tool==='eraser'?'#fff':color;c.lineWidth=sizing?1.6:1;c.beginPath();c.arc(x,y,E.toolbar.diameter*.5*m.sx/p.sx,0,Math.PI*2);c.stroke();
    if(sizing){c.save();c.globalAlpha=.2;c.fillStyle=c.strokeStyle;c.fill();c.globalAlpha=1;c.font='600 13px system-ui,sans-serif';c.fillStyle='#fff';c.fillText(E.toolbar.diameter.toLocaleString(document.documentElement.lang||'pt-BR')+' mm',x+6,y-8);c.restore();}
   }
   if(!p.loaded){c.fillStyle='#060d1a99';c.fillRect(0,0,m.width,m.height);}
  }
  function selectROI(id){
   E.roi=id;E.visible.add(id);E.preview=null;inter.hidden=true;
   const r=currentROI();
   for(const b of rois.querySelectorAll('[data-roi]'))b.setAttribute('aria-selected',String(b.dataset.roi===String(id)));
   hint.textContent=r?.display_only?readOnlyText(r):r?.editable===false?t('unsupportedROI'):t('select');
   E.toolbar.refresh();refreshControls();Object.keys(E.planes).forEach(draw);
  }
  function hitROI(p,f){
   // Screen distances stay stable at every zoom. Prefer the nearest boundary;
   // inside nested organs prefer the smallest containing ring.
   const m=matrix(p),sx=m.sx*p.w,sy=m.sy*p.h;
   let border=null,closest=6.01,inside=null,smallest=Infinity;
   for(const layer of p.layers||[]){
    if(E.opacity.get(layer.roi)===0)continue;
    let covered=false,size=Infinity;
    for(const poly of layer.polygons){
     let odd=false,area=0;
     for(let i=0,j=poly.length-1;i<poly.length;j=i++){
      const a=poly[j],b=poly[i],x=(a[0]-f[0])*sx,y=(a[1]-f[1])*sy,dx=(b[0]-a[0])*sx,dy=(b[1]-a[1])*sy;
      const s=Math.max(0,Math.min(1,-(x*dx+y*dy)/(dx*dx+dy*dy||1))),dist=Math.hypot(x+s*dx,y+s*dy);
      if(dist<closest){closest=dist;border=layer.roi}
      if((a[1]>f[1])!==(b[1]>f[1])&&f[0]<a[0]+(f[1]-a[1])*(b[0]-a[0])/(b[1]-a[1]))odd=!odd;
      area+=a[0]*b[1]-b[0]*a[1];
     }
     if(odd){covered=!covered;size=Math.min(size,Math.abs(area))}
    }
    for(const pt of layer.points||[]){const dist=Math.hypot((pt[0]-f[0])*sx,(pt[1]-f[1])*sy);if(dist<closest){closest=dist;border=layer.roi}}
    if(covered&&!layer.display_only&&size<smallest){smallest=size;inside=layer.roi}
   }
   return border??inside;
  }
  function down(a,e){
   if(e.button===1){if(E.busy||hasDrag()||!E.session||!E.initialReady)return;var q=E.planes[a];activate(a);e.preventDefault();q.canvas.focus({preventScroll:true});
    q.drag={tool:'pan',points:[],x:e.clientX,y:e.clientY,pan:q.pan.slice(),pointer:e.pointerId};q.canvas.setPointerCapture(e.pointerId);refreshControls();return;}
   // Botão direito: arrastar para os lados muda o diâmetro do pincel, com o círculo à vista; clicar parado abre o menu.
   E.sizing=null;
   if(e.button===2&&!nv.active&&!E.busy&&!hasDrag()&&E.session&&E.initialReady){const q=E.planes[a],at=q.loaded&&point(q,e);if(!at)return;
    activate(a);E.sizing={plane:a,pointer:e.pointerId,x:e.clientX,at:at,from:E.toolbar.diameter,moved:false,done:false,menu:null};q.canvas.setPointerCapture(e.pointerId);return;}
   if(nv.active){nvClick(a,e);return;}if(e.button!==0||E.busy||hasDrag()||!E.session||!E.initialReady)return;var p=E.planes[a];activate(a);if(!p.loaded)return;var f=point(p,e);if(!f&&E.tool!=='pan')return;
   p.canvas.focus();e.preventDefault();if(E.tool==='measure'){if(!E.measure||E.measure.plane!==a||E.measure.index!==p.index||E.measure.points.length===2)E.measure={plane:a,index:p.index,points:[f]};else{E.measure.points.push(f);var z=E.measure.points[0],mm=Math.hypot((z[0]-f[0])*p.w*p.sx,(z[1]-f[1])*p.h*p.sy);status(mm.toLocaleString(document.documentElement.lang||'pt-BR',{maximumFractionDigits:2})+' mm');}draw(a);return;}
   if(['brush','eraser','pencil'].includes(E.tool)&&(E.roi==null||currentROI()?.editable===false)){status(t('noRoi'),true);return;}
   if(['brush','eraser','pencil'].includes(E.tool))E.visible.add(E.roi);
   p.drag={tool:E.tool,points:f?[f]:[],x:e.clientX,y:e.clientY,pan:p.pan.slice(),center:p.center==null?(E.session.window?.center||0):p.center,width:p.width||E.session.window?.width||1000,pointer:e.pointerId,
    target:{session:E.session.session,revision:E.session.revision,roi:E.roi,plane:a,index:p.index,diameter:E.toolbar.diameter,serial:p.serial,img:p.img}};
   p.canvas.setPointerCapture(e.pointerId);refreshControls();
  }
  function move(a,e){var p=E.planes[a],g=p.drag,s=E.sizing;
   if(s&&!s.done&&s.pointer===e.pointerId){const dx=e.clientX-s.x;if(Math.abs(dx)>4)s.moved=true;if(s.moved){p.hover=s.at;E.hoverPlane=a;E.toolbar.setDiameter(s.from+2*dx*p.sx/matrix(p).sx);}return;}
   p.hover=point(p,e);E.hoverPlane=a;if(!g){draw(a);return;}if(g.pointer!==e.pointerId)return;var dx=e.clientX-g.x,dy=e.clientY-g.y;
   if(g.tool==='pan'){p.pan=[g.pan[0]+dx,g.pan[1]+dy];draw(a);return;}
   if(g.tool==='window'){p.center=g.center+dy*g.width/300;p.width=Math.max(1,g.width+dx*g.width/200);if(E.vol){paintLocal(a);return;}if(!p.windowTimer)p.windowTimer=setTimeout(function(){p.windowTimer=null;if(!E.closed&&p.drag)loadPlane(a);},100);return;}
   if(['brush','eraser','pencil'].includes(g.tool)){var f=point(p,e);if(!f){g.exited=true;return;}if(!g.exited){if(g.points.length>=4096){g.overflow=true;return;}g.points.push(f);draw(a);}}
  }
  function up(a,e){const s=E.sizing;if(s&&!s.done&&s.pointer===e.pointerId){s.done=true;draw(a);if(s.menu&&!s.moved)radial(s.menu,a);return;}
   var p=E.planes[a],g=p.drag;if(!g||g.pointer!==e.pointerId)return;p.drag=null;refreshControls();try{p.canvas.releasePointerCapture(e.pointerId);}catch(_){}
   if(g.tool==='window'){clearTimeout(p.windowTimer);p.windowTimer=null;Object.values(E.planes).forEach(function(q){q.center=p.center;q.width=p.width;});showPlanes();return;}
   if(g.tool==='pointer'&&g.points[0]){var f=g.points[0],u=Math.max(0,Math.min(p.w-1,Math.round(f[0]*p.w-.5))),v=Math.max(0,Math.min(p.h-1,Math.round(f[1]*p.h-.5)));
    const hit=hitROI(p,f);if(hit!==null)selectROI(hit);
    var indices=a==='axial'?{axial:p.index,coronal:v,sagittal:u}:a==='coronal'?{axial:p.h-1-v,coronal:p.index,sagittal:u}:{axial:p.h-1-v,coronal:u,sagittal:p.index};
    Object.keys(indices).forEach(function(k){E.planes[k].index=indices[k];});showPlanes();return;}
   if(['brush','eraser','pencil'].includes(g.tool)){var target=g.target;
    if(E.closed||!p.loaded||target.session!==E.session?.session||target.revision!==E.session.revision||target.roi!==E.roi||target.index!==p.index||target.serial!==p.serial||target.img!==p.img){draw(a);return;}
    if(g.overflow){status(t('longStroke'),true);draw(a);return;}if(g.tool==='pencil'&&g.points.length<3){draw(a);return;}
    var ghost=E.vol?Object.assign({},g,{index:target.index,geometry:E.bits.get(target.roi)?.geometry}):null;p.ghost=ghost;
    mutate('stroke',{roi:target.roi,plane:'lps_'+target.plane,index:target.index,points:g.points,diameter_mm:target.diameter,operation:g.tool==='eraser'?'erase':g.tool==='pencil'?'polygon':'brush'}).then(function(r){
     if(!r&&p.ghost===ghost){p.ghost=null;draw(a);}consume(r);
     if(ghost)setTimeout(function(){if(p.ghost===ghost){p.ghost=null;draw(a);}},4000);});
   }else draw(a);
  }
  function reference(){return {b:cfg.b||'',source:cfg.source||'thumbnail',uid:E.session?.uid||'',frame_uid:E.session?.frame_uid||''};}
  function sceneKey(){
   return JSON.stringify([E.session.session,E.session.revision,[...E.visible].sort((a,b)=>a-b)]);
  }
  function scheduleScene(){
   if(cfg.externalScene||cfg.onPreview){
    if(E.initialReady){clearTimeout(E.sceneTimer);E.sceneTimer=setTimeout(requestScene,120);}
    return;
   }
   if(E.sceneEnabled&&E.study3d&&!E.sceneViewer)requestStudy();
   if(!E.sceneEnabled||E.study3d||E.sceneKey===sceneKey())return;
   // Só pede para atualizar quando a forma de algo já desenhado mudou.
   const rows=new Map(E.session.rois.map(r=>[r.id,r]));
   if(E.sceneViewer&&![...E.visible].some(id=>E.meshes.has(id)&&E.meshes.get(id).sourceKey!==rows.get(id)?.geometry)){requestScene(true);return;}
   E.sceneSerial++;E.sceneAbort?.abort();E.sceneComplete=false;
   E.sceneControls?.cancel();sceneCanvas.style.visibility='hidden';cameras.inert=true;
   sceneMessage.hidden=false;sceneMessage.textContent=t('sceneChanged');
   sceneButton.hidden=false;sceneButton.textContent=t('update3d');
  }
  function mountViewer(){
   if(!E.sceneEnabled||cfg.externalScene||E.sceneViewer)return;
   E.sceneViewer=window.RadaiContourScene.create(sceneCanvas);
   E.sceneControls=window.RadaiContourScene.controls(cameras,E.sceneViewer,document.documentElement.lang||'pt-BR',{edit:editFromScene,canEdit:()=>!E.study3d&&!E.busy});
  }
  // O estudo cardíaco abre sempre igual: contornos, de frente, com tudo visível.
  async function requestStudy(){
   if(E.closed||E.suspended||!E.session||!E.initialReady)return;
   const serial=++E.sceneSerial,session=E.session.session;
   E.sceneAbort?.abort();E.sceneAbort=new AbortController();
   const signal=E.sceneAbort.signal,stale=()=>signal.aborted||E.closed||E.suspended||serial!==E.sceneSerial||session!==E.session?.session;
   E.sceneComplete=false;sceneButton.hidden=true;legend.hidden=true;cameras.inert=true;
   sceneCanvas.style.visibility='hidden';sceneMessage.hidden=false;sceneMessage.textContent=t('cardiacBuilding');
   try{
    mountViewer();
    if(E.study?.session!==session){
     const response=await fetch('/api/contour-edit/cardiac-study',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({s:session,csrf:E.session.csrf,revision:E.session.revision}),signal});
     const data=await response.json();
     if(stale())return;
     if(!response.ok||data.error)throw Error(errorText(data.error||'CARDIAC_STUDY'));
     E.study={session,data};
    }
    const viewer=E.sceneViewer,items=[...E.study.data.curves,...E.study.data.meshes];
    viewer.update(Object.assign({},E.study.data,{session:session+' cardiac'}));
    items.forEach(m=>viewer.opacity(m.roi,1));
    viewer.present('contornos');viewer.fit();viewer.magnify(1.4);viewer.view('ant');
    legend.replaceChildren(...items.map(m=>{
     const b=node('button','',t('cardiac_'+m.name)),mark=node('i');
     b.type='button';b.setAttribute('aria-pressed','true');mark.style.background='rgb('+m.color.join(',')+')';b.prepend(mark);
     b.onclick=()=>{const on=b.getAttribute('aria-pressed')!=='true';b.setAttribute('aria-pressed',String(on));viewer.opacity(m.roi,on?1:0);};
     return b;
    }));
    E.sceneComplete=true;legend.hidden=false;cameras.inert=false;sceneMessage.hidden=true;sceneCanvas.style.visibility='';viewer.draw();
   }catch(err){
    if(stale())return;
    sceneButton.hidden=false;sceneMessage.textContent=err.message==='WEBGL_UNAVAILABLE'?t('noWebGL'):err.message;
   }
  }
  // Diz quem ficou fora da cena, ou só em linhas, e o motivo de cada um.
  function sceneNotes(result,rows){
   const reasons=new Map(),add=(title,id,code)=>{
    const key=title+'|'+code;if(!reasons.has(key))reasons.set(key,{title,code,names:[]});
    reasons.get(key).names.push(rows.get(id)?.name);
   };
   for(const x of result.skipped)add('sceneOut',x.roi,x.reason);
   for(const m of result.meshes)if(m.lines?.length&&rows.get(m.roi)?.reason)add('sceneLines',m.roi,rows.get(m.roi).reason);
   return [...reasons.values()].map(r=>t(r.title)+' · '+r.names.join(', ')+'. '+(r.title==='sceneLines'?readOnlyText({reason:r.code}):errorText(r.code)));
  }
  async function requestScene(keep){
   if(E.closed||E.suspended||!E.session||!E.initialReady)return;
   const serial=++E.sceneSerial,revision=E.session.revision,session=E.session.session;
   E.sceneAbort?.abort();E.sceneAbort=new AbortController();
   const signal=E.sceneAbort.signal;
   E.sceneKey=sceneKey();E.sceneComplete=false;
   const stale=()=>signal.aborted||E.closed||E.suspended||serial!==E.sceneSerial||revision!==E.session?.revision||session!==E.session?.session;
   sceneButton.hidden=true;
   if(keep!==true||!E.sceneViewer){
    sceneMessage.hidden=false;sceneMessage.textContent=t('building3d');
    sceneCanvas.style.visibility='hidden';cameras.inert=true;
   }
   const visible=[...E.visible],result={session,revision,meshes:[],skipped:[],reference:reference()};
   try{
    mountViewer();
    if(E.sceneViewer&&E.sceneViewer.session!==session){
     E.sceneViewer.update({session});E.sceneViewer.present(E.sceneStyle);
    }
    let cost=0;
    function present(){
     if(!E.sceneViewer)return;
     E.sceneViewer.update(result);
     sceneCanvas.style.visibility='';
    }
    for(const [id,value] of E.opacity)E.sceneViewer?.opacity(id,value);
    const rows=new Map(E.session.rois.map(r=>[r.id,r]));
    const reuse=id=>rows.get(id)?.geometry!=null&&E.meshes.get(id)?.sourceKey===rows.get(id).geometry;
    // Primeiro os buffers ainda válidos. Somente a ROI modificada volta ao motor.
    const ids=visible.sort((a,b)=>Number(reuse(b))-Number(reuse(a)));
    for(let i=0;i<ids.length;i++){
     if(stale())return;
     const id=ids[i],roi=rows.get(id),ready=reuse(id);
     let m;
     if(ready){
      const kept=E.meshes.get(id);
      if(kept.skipped)result.skipped.push(kept.skipped);
      else m=Object.assign({},kept,{name:roi.name,color:roi.color});
     }else{
      sceneMessage.hidden=false;sceneMessage.textContent=t('building3d')+' '+(i+1)+' / '+ids.length+' · '+roi.name;
      const response=await fetch('/api/contour-edit/scene',{method:'POST',headers:{'Content-Type':'application/json'},
       body:JSON.stringify({s:session,csrf:E.session.csrf,revision,rois:[id],studio:cfg.externalScene?undefined:ids}),signal});
      const data=await response.json();
      if(stale())return;
      if(!response.ok||data.error)throw Error(errorText(data.error||'EDIT_FAILED'));
      result.uid=data.uid;result.frame_uid=data.frame_uid;
      result.skipped.push(...(data.skipped||[]));
      m=data.meshes[0];if(m)m.sourceKey=roi.geometry;
      const out=(data.skipped||[])[0]||{roi:id,reason:'EMPTY_STRUCTURE'};
      // Falta de memória passa: não se guarda, para a próxima montagem pedir de novo.
      if(!m&&['LOW_MEMORY','RESOURCE_LIMIT'].includes(out.reason))E.meshes.delete(id);
      else E.meshes.set(id,m||{sourceKey:roi.geometry,skipped:out});
     }
     if(m){
      const n=(m.faces||[]).length+(m.lines||[]).reduce((a,r)=>a+r.length,0);
      if(n+cost<=3000000){cost+=n;result.meshes.push(m);}
      else result.skipped.push({roi:id,reason:'RESOURCE_LIMIT'});
     }
     if(!ready||i===ids.length-1)present();
    }
    if(stale())return;
    if(!ids.length)present();
    result.uid=result.uid||E.session.uid;result.frame_uid=result.frame_uid||E.session.frame_uid;
    E.scene=result;E.sceneComplete=true;cameras.inert=false;
    const notes=sceneNotes(result,rows);
    sceneMessage.hidden=cost>0&&!notes.length;
    sceneMessage.textContent=notes.length?notes.join('\n'):t('sceneEmpty');
    if(cfg.onPreview)cfg.onPreview(result);cfg.externalScene?.request?.();window.dispatchEvent(new CustomEvent('radai:contour-preview',{detail:result}));
   }catch(err){
    if(stale())return;
    sceneButton.hidden=false;sceneMessage.hidden=false;sceneMessage.textContent=err.message==='WEBGL_UNAVAILABLE'?t('noWebGL'):err.message;
   }
  }
  function close(discard){if(E.closed||(E.session&&(E.busy||hasDrag())))return;
   if(nv.active||nv.request)toggleNV(false);
   clearTimeout(nv.poll);E.sceneControls?.cancel();stopWarming();clearTimeout(E.sceneTimer);if(E.sceneAbort)E.sceneAbort.abort();Object.values(E.planes).forEach(p=>p.layersAbort?.abort());E.volumeAbort?.abort();
   var keep=!!E.session&&E.initialReady&&!discard&&E.dirty;E.suspended=keep;resize.disconnect();restoreExternal();if(!inline)d.close();d.remove();instance=null;
   if(keep){drafts.set(draftKey,E);status(t('draftKept'));}
   else{E.closed=true;E.generation++;E.vol=null;E.meshes.clear();E.bits.clear();E.polys.clear();E.remote.clear();clearTimeout(E.sceneTimer);if(E.sceneAbort)E.sceneAbort.abort();E.sceneControls?.dispose();if(E.sceneViewer)E.sceneViewer.dispose();E.detachMedia?.();E.toolbar.destroy();drafts.delete(draftKey);
    if(E.session)call('close',{s:E.session.session,csrf:E.session.csrf,revision:E.session.revision}).catch(function(){});
    window.removeEventListener('beforeunload',beforeLeave);window.removeEventListener('pagehide',pageLeft);document.removeEventListener('keydown',centerOnCursor);document.removeEventListener('contextmenu',quietMenu,true);}
   if(cfg.onClose)cfg.onClose((discard?E.lastSavedReceipt:E.savedReceipt)||null,{draft:keep,lastSavedReceipt:E.lastSavedReceipt||null,reference:reference(),session:E.session?.session,revision:E.session?.revision});}
  E.close=close;
  E.requestPreview=requestScene;
  E.resume=function(next){cfg=Object.assign(cfg,next||{});E.cfg=cfg;E.suspended=false;drafts.delete(draftKey);instance=E;(cfg.inlineRoot||document.body).appendChild(d);mountExternal();if(!inline)d.showModal();resize.observe(grid);status(E.dirty?t('draftKept'):t('ready'));refreshControls();Object.keys(E.planes).forEach(draw);if(E.sceneViewer)E.sceneViewer.draw();if(cfg.tool){E.tool=cfg.tool;E.toolbar.setTool(cfg.tool);}E.ready=Promise.resolve(E);if(E.sceneEnabled&&!cfg.externalScene&&!E.sceneComplete)showScene(true,E.study3d);else scheduleScene();queueWarm();schedulePoll();};
  function beforeLeave(event){if(E.dirty&&!E.closed){event.preventDefault();event.returnValue='';}}
  function pageLeft(){if(E.session&&!E.closed)navigator.sendBeacon('/api/contour-edit/close',new Blob([JSON.stringify({s:E.session.session,csrf:E.session.csrf,revision:E.session.revision})],{type:'application/json'}));}
  window.addEventListener('beforeunload',beforeLeave);window.addEventListener('pagehide',pageLeft);
  busy(true,t('loading'));load.textContent=t('loading');if(window.uiCarregando)window.uiCarregando(load,true,t('loading'));
  E.ready=call('open',{b:cfg.b||'',source:cfg.source||'thumbnail',rs:cfg.rs||''}).then(function(r){if(E.closed){call('close',{s:r.session,csrf:r.csrf,revision:r.revision}).catch(function(){});return;}E.dirty=false;return consume(r);}).then(function(results){if(E.closed)return;if(!results||results.some(function(ok){return !ok;}))throw Error(t('failed'));E.initialReady=true;load.hidden=true;busy(false,t('ready'));setupNV();if(!E.session?.rois?.length)setTab(true);if(!E.vol){loadPlane('coronal');loadPlane('sagittal');}scheduleScene();queueWarm();}).catch(function(err){if(E.closed)return;load.hidden=true;busy(false);status(err.message,true);});
  return Promise.resolve(E);
 }
 window.RadaiContourEditor={open:open,text:t,current:function(){return instance;},drafts:function(){return Array.from(drafts.values()).map(function(e){return {session:e.session?.session,revision:e.session?.revision,reference:{b:e.cfg.b,source:e.cfg.source||'thumbnail'},dirty:e.dirty};});}};
})();
'''
CSS += NV_UI.CSS + SCENE_CSS + r'''
/* Uma única grade mantém as mesmas quatro superfícies durante a troca da vista principal. */
.rce-plane-frame .rce-planes{--painel:min(38%,clamp(205px,24cqw,282px));gap:5px}
.rce-plane-frame .rce-planes[data-layout=grande]{grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:minmax(0,1.7fr) minmax(0,1fr)}
.rce-plane-frame .rce-planes[data-layout=grande]>.rce-pane[data-slot=main]{grid-column:1/-1;grid-row:1}
.rce-plane-frame .rce-planes[data-layout=grande]>.rce-pane:not([data-slot=main]){grid-row:2}
.rce-plane-frame .rce-planes>.rce-pane[data-slot="1"]{grid-column:1}
.rce-plane-frame .rce-planes>.rce-pane[data-slot="2"]{grid-column:2}
.rce-plane-frame .rce-planes>.rce-pane[data-slot="3"]{grid-column:3}
.rce-plane-frame .rce-planes[data-solo=true]>.rce-pane[data-slot=main]{grid-row:1/-1}
.rce-planes[data-dock=true][data-layout=grande]>.rce-pane[data-slot=main]{margin-inline-end:calc(var(--painel) + 5px)}
.rce-plane-frame .rce-planes[data-layout=tres][data-dock=true]{grid-template-columns:repeat(3,minmax(0,1fr)) var(--painel)}
.rce-dock{grid-column:1/-1;grid-row:1;justify-self:end;width:var(--painel);min-height:0;overflow:auto;scrollbar-width:thin;overscroll-behavior:contain;background:#0b1626;border-radius:8px}
.rce-planes[data-layout=tres] .rce-dock{grid-column:4;width:100%}
.rce-planes[data-solo=true] .rce-dock{grid-row:1/-1}
.rce-camera-panel{min-height:0;height:100%}
.rce-series-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.rce-series-actions .ui-bt{white-space:nowrap}
.rce-empty-studio{height:100%;display:grid;place-items:center;background:radial-gradient(ellipse at 50% 45%,#132945,#080f1d 70%);border:1px solid #20354e;border-radius:14px}
.rce-start{display:grid;justify-items:center;gap:18px;color:#cee5ff;border:0;background:transparent;padding:30px;cursor:pointer;font-size:17px}
.rce-start svg{width:64px;height:64px;color:#72b7ff}
.rce-start:hover{color:#ffda88}
.rce-entry #cx_vr0{flex:1;max-width:65%}
.rce-entry .rce-series-actions>.ui-cartao{flex:1 1 190px;min-width:0;width:auto}
.rce-entry .rce-series-actions .ui-cartao-tx{min-width:0}
.rce-entry .rce-series-actions .ui-cartao-rot{white-space:nowrap;text-overflow:ellipsis;overflow:hidden;display:block}
.rce-inline .rce-rois .rce-dots{font-size:16px;white-space:nowrap;line-height:1}
.rce-inline .rce-pane header{padding:3px 7px}
.rce-inline .rce-pane input[type=range]{margin:4px 8px}
.rce-inline .rce-pane[data-plane=scene] header{min-height:28px}
.rce-inline .rce-tool-slot .rdt-toolbar{gap:2px;padding:4px}
.rce-inline .rce-tool-slot .rdt-toolbar button:not(.rce-nv-toggle,.rce-recon-toggle,.rce-study-toggle){width:29px;height:29px;padding:4px}
.rce-dialog.rce-inline .rdt-toolbar button:is(.rce-nv-toggle,.rce-recon-toggle,.rce-study-toggle){font-size:12px;padding:5px 7px}
.rce-inline .rce-dock .rce-nv-actions .rce-primary:disabled{display:none}
.rce-inline .rce-dock .rce-nv-info:empty{display:none}
@media(max-width:1100px){
 .rce-entry .rce-series-actions{gap:4px}
 .rce-entry .rce-series-actions .ui-bt{font-size:11px;padding:4px}
}
@media(max-height:810px){
 .rce-inline .rce-dock .rce-camera{gap:3px;padding:5px}
 .rce-inline .rce-pane header{font-size:11px;padding:2px 6px}
 .rce-entry .ui-fn-tag{font-size:clamp(21px,2.2vw,33px);padding:6px 12px}
 .rce-inline .rce-pane input[type=range]{margin:2px 8px}
}
.rce-legend{position:absolute;inset-block-start:8px;inset-inline-start:8px;display:grid;gap:1px;max-width:min(46%,240px);z-index:1}
.rce-dialog .rce-legend button{display:flex;align-items:center;gap:7px;padding:3px 7px;min-height:24px;border:0;border-radius:6px;background:#0b1626b8;color:#dce8fa;font-size:12px;line-height:1.25;text-align:start;cursor:pointer}
.rce-legend i{flex:none;width:9px;height:9px;border-radius:50%}
.rce-dialog .rce-legend button:is(:hover,:focus-visible){background:#1b3350}
.rce-dialog .rce-legend button[aria-pressed=false]{color:#7f93ad;text-decoration:line-through}
.rce-legend button[aria-pressed=false] i{opacity:.3}
.rce-legend[hidden]{display:none}
.rce-dock .rce-nv-bar[data-open=false],.rce-dock [hidden],.rce-planes .rce-dock[hidden]{display:none!important}
.rce-dialog .rdt-toolbar button:is(.rce-nv-toggle,.rce-recon-toggle,.rce-study-toggle){width:auto;height:auto;flex:none;padding:6px 10px;margin:0;color:#cce7ff;font-size:12px;white-space:nowrap}
.rce-dock .rce-nv-bar[data-review=true] :is(.rce-nv-field,.rce-nv-fast,.rce-nv-skip,.rce-nv-controls>.rce-button){display:none}
.rce-dock .rce-nv-content{display:flex;flex-direction:column;align-items:stretch;gap:7px;padding:8px;margin:0;min-width:0}
/* Na lista de cliques os botões ficam fixos no topo: o texto muda de altura a cada estrutura. */
.rce-dock .rce-nv-inner{overflow:clip}
.rce-dock .rce-nv-bar[data-queue=true] .rce-nv-actions{order:-1;position:sticky;top:0;z-index:2;padding:3px 0;background:#10233a}
.rce-dock .rce-nv-controls,.rce-dock .rce-nv-actions,.rce-dock .rce-nv-queue-head{gap:5px;flex-wrap:wrap;justify-content:flex-start}
.rce-dock .rce-nv-controls label.rce-nv-field{min-width:0;flex:1 1 100%;font-size:11px}
.rce-dock .rce-nv-field select{max-width:100%;width:100%;text-overflow:ellipsis}
.rce-dock .rce-button{font-size:12px;padding:5px 8px;min-height:27px}
.rce-dock .rce-nv-help{font-size:12px;color:#acbfd6}
.rce-nv-help summary{list-style:none;color:#acd8ff;cursor:pointer;border:1px solid #517090;border-radius:50%;width:20px;height:20px;line-height:18px;text-align:center}
.rce-nv-text:has(details:not([open])){display:flex;align-items:center;justify-content:space-between;gap:6px}
.rce-dock .rce-nv-banner{white-space:normal;overflow-wrap:anywhere;font-size:14px}
.rce-dock .rce-nv-info{white-space:normal;flex-basis:100%;font-size:12px;overflow-wrap:anywhere}
.rce-dock .rce-nv-info[data-warning=true]{color:#ffce72}
.rce-dock .rce-nv-cards{max-height:none;gap:5px}
.rce-dock .rce-nv-queue{min-width:0;grid-template-columns:minmax(0,1fr)}
.rce-dialog .rce-dock button.rce-nv-card{font-size:14px;min-height:34px;padding:6px 10px;max-width:100%;white-space:normal}
.rce-dock .rce-nv-card-name{overflow-wrap:anywhere}
.rce-dock .rce-button[aria-pressed=true],.rce-dialog .rce-dock button.rce-nv-card[aria-pressed=true]{box-shadow:inset 0 0 0 2px #ffcc70}
.rce-dock .rce-nv-card[data-state=ready] .rce-nv-card-mark{display:none}
.rce-dock .rce-nv-card[data-state=ready]::after{content:'+';font-weight:bold;color:#7cead5}
.rce-dock .rce-nv-card[data-state=ready][data-truncated=true]::after{content:'!';color:#ffcb69}
.rce-dialog .rce-dock button.rce-nv-card[data-state=ready]{border-color:#51b49f;background:#123535;color:#d1fff5;cursor:pointer;pointer-events:auto}
.rce-dialog .rce-roi-row{grid-template-columns:minmax(0,1fr) repeat(3,23px)}
.rce-dialog .rce-roi-row .rce-focus{color:#73c6ff;font-size:19px;justify-content:center}
.rce-dialog .rce-roi-row input.rce-alpha{grid-column:1/-1;width:100%;margin:0 0 4px;padding:0;height:10px;accent-color:#70b7ec;cursor:pointer}
.rce-dialog .rce-footer{justify-content:center;gap:4px}.rce-inline .rce-footer>span:first-child::after{content:" —"}
.rce-load[data-streaming=true]{background:#070d1d77;align-items:end}
.rce-canvas{image-rendering:auto}
@container (max-width:540px){
 .rce-plane-frame .rce-planes[data-layout=grande][data-dock=true]{grid-template-rows:minmax(0,1.6fr) minmax(0,1fr) minmax(0,.9fr)}
 .rce-planes[data-dock=true][data-layout=grande]>.rce-pane[data-slot=main]{margin-inline-end:0}
 .rce-planes[data-dock=true][data-layout=grande] .rce-dock{grid-row:3;width:100%}
 .rce-plane-frame .rce-planes[data-layout=grande][data-solo=true]>.rce-pane[data-slot=main]{grid-row:1/3}
}
.rce-dialog .rce-roi-row{grid-template-columns:18px minmax(24px,var(--rce-names,1fr)) minmax(34px,1fr) repeat(3,22px);gap:2px}
.rce-dialog .rce-roi-row input.rce-swatch{width:18px;height:13px;padding:0!important;border-radius:3px;border-color:#54718f!important;overflow:hidden}
.rce-dialog .rce-roi-row input.rce-swatch::-webkit-color-swatch-wrapper{padding:0}
.rce-dialog .rce-roi-row input.rce-swatch::-webkit-color-swatch{border:0;border-radius:2px}
.rce-dialog .rce-roi-row input.rce-swatch:focus-visible{outline:2px solid var(--accent,#4da3ff);outline-offset:1px}
.rce-look{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:9px 2px 3px}
.rce-look label{display:flex;align-items:center;gap:6px;margin:0;min-width:0}.rce-look svg{flex:none;width:17px;height:17px;color:#9cb7d4}
.rce-look input[type=range]{flex:1;min-width:0;width:100%;margin:0;height:6px;accent-color:#70b7ec;cursor:pointer}
.rce-dialog .rce-roi-row[hidden]{display:none}
.rce-dialog .rce-roi-row button[data-roi]{font-size:11px;white-space:nowrap;gap:3px;min-width:0}
.rce-dialog .rce-roi-row input.rce-alpha{grid-column:3;width:100%;min-width:0;align-self:center;margin:0;height:6px}
.rce-dialog .rce-roi-row .rce-focus{grid-column:4}
.rce-dialog .rce-roi-row .rce-eye{grid-column:5}
.rce-dialog .rce-roi-row .rce-dots{grid-column:6}
.rce-dialog .rdt-toolbar button:is(.rce-nv-toggle,.rce-recon-toggle,.rce-study-toggle)[aria-expanded=true]{border-color:#6ed3d8;color:#9ff7ee;background:#163c48}
.rce-dialog .rce-planes[data-view=mpr]>.rce-pane[data-plane=scene],
.rce-dialog .rce-planes[data-view="3d"]>.rce-pane:not([data-plane=scene]),
.rce-dialog .rce-planes[data-view="3d"] .rce-promote{display:none!important}
.rce-plane-frame .rce-planes[data-view=mpr][data-layout=grande]{
 --dock:0px;grid-template-columns:minmax(0,1fr) min(34%,49cqh) var(--dock);grid-template-rows:repeat(2,minmax(0,1fr));}
.rce-plane-frame .rce-planes[data-view=mpr][data-layout=grande][data-dock=true]{--dock:var(--painel);grid-template-columns:minmax(0,1fr) min(26%,49cqh) var(--dock)}
.rce-plane-frame .rce-planes[data-view=mpr][data-layout=grande]>.rce-pane[data-slot=main]{grid-area:1/1/3/2;margin:0}
.rce-plane-frame .rce-planes[data-view=mpr][data-layout=grande]>.rce-pane[data-slot="1"]{grid-area:1/2/2/3}
.rce-plane-frame .rce-planes[data-view=mpr][data-layout=grande]>.rce-pane[data-slot="2"]{grid-area:2/2/3/3}
.rce-plane-frame .rce-planes[data-view=mpr][data-layout=grande][data-solo=true]>.rce-pane[data-slot=main]{grid-column:1/3}
.rce-plane-frame .rce-planes[data-view=mpr][data-layout=grande]>.rce-dock{grid-area:1/3/3/4;width:100%}
.rce-plane-frame .rce-planes[data-view=mpr][data-layout=tres]{grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:minmax(0,1fr)}
.rce-plane-frame .rce-planes[data-view=mpr][data-layout=tres][data-dock=true]{grid-template-columns:repeat(3,minmax(0,1fr)) var(--painel)}
.rce-plane-frame .rce-planes[data-view=mpr][data-layout=tres]>.rce-pane[data-slot]{grid-row:1;grid-column:auto}
.rce-plane-frame .rce-planes[data-view="3d"][data-dock=true]{grid-template-columns:minmax(0,1fr) var(--painel);grid-template-rows:minmax(0,1fr)}
.rce-plane-frame .rce-planes[data-view="3d"]>.rce-pane[data-plane=scene][data-slot]{display:flex!important;grid-area:1/1/2/2;margin:0}
.rce-plane-frame .rce-planes[data-view="3d"][data-dock=true]>.rce-dock{grid-area:1/2/2/3;width:100%}
.rce-planes[data-view="3d"] .rce-scene-message{align-self:end;white-space:pre-line;max-width:95%;background:#101d30e6;border-radius:8px;padding:8px 12px;margin:10px;overflow:auto;max-height:22%;pointer-events:auto}
@container (max-width:590px){
 .rce-plane-frame .rce-planes[data-view=mpr][data-layout=grande][data-dock=true]{grid-template-columns:minmax(0,1fr) 34%;grid-template-rows:repeat(2,minmax(0,1fr)) 28%}
 .rce-plane-frame .rce-planes[data-view=mpr][data-layout=grande][data-dock=true]>.rce-dock{grid-area:3/1/4/3}
}

'''
JS = SCENE_JS + VOLUME_JS + _JS.replace('__NV_PANEL__', NV_UI.JS).replace('__TEXT__', json.dumps(TEXT, ensure_ascii=False)).replace('__ERRORS__', json.dumps(ERRORS, ensure_ascii=False))
