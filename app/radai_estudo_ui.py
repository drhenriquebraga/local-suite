# -*- coding: utf-8 -*-
"""Estudo de caso: a escolha do caso e o que fica em volta dos quatro quadros do editor quando ele só mostra."""

ICONE = (u'<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7" '
         u'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">%s</svg>')

CSS = r'''
.wrap.ec{padding-bottom:0}
.ec{--ec:var(--mod-recon,#31D0AA);--ec-fraco:var(--mod-recon-fraco,rgba(49,208,170,.14));display:flex;flex-direction:column;gap:10px;
 min-height:calc(100dvh - var(--ui-topo,60px) - 16px);box-sizing:border-box;padding-block:10px 4px}
.ec [hidden],.ec-exp [hidden]{display:none!important}
.ec-topo{display:flex;align-items:center;gap:12px;min-height:44px}
.ec-topo .ui-fn{margin:0;flex:none}.ec-topo .ui-fn-frase:empty,.ec-topo .ui-fn-ic{display:none}.ec-topo .ui-fn-tag{padding:4px 14px;border-radius:9px;font-size:30px;line-height:1.15}
.ec-topo .ec-vao{flex:1}
.ec .ec-bt{display:inline-flex;align-items:center;gap:9px;min-height:34px;padding:7px 14px;border:1px solid var(--line-strong);border-radius:7px;background:var(--panel);
 color:var(--text);font:600 13px/1.3 var(--font-display);text-decoration:none;cursor:pointer;white-space:nowrap}
.ec-topo .ec-bt{flex:none;height:34px;box-sizing:border-box}.ec-topo .ec-bt span{padding:0;margin:0}
.ec .ec-bt:hover{border-color:var(--ec)}.ec .ec-bt:disabled{opacity:.45;cursor:not-allowed}
.ec :is(button,a,input,select):focus-visible,.ec-exp :is(button,input):focus-visible{outline:2px solid var(--ec,var(--accent));outline-offset:2px}
.ec .ec-bt.pri{background:var(--ok);border-color:var(--ok);color:var(--ok-txt)}
.ec .ec-caso{display:flex;align-items:center;gap:10px;min-width:0;max-width:52%;padding:3px 14px 3px 4px;border:1px solid var(--line-strong);border-radius:9px;background:var(--panel);
 color:var(--text);text-align:start;cursor:pointer;font:inherit}
.ec .ec-caso:hover{border-color:var(--ec)}
.ec-caso .ec-mini{flex:none;width:52px;height:38px;border-radius:5px;background:#04060b;overflow:hidden}.ec-mini img{width:100%;height:100%;object-fit:cover;display:block}
.ec-caso .ec-quem{min-width:0;display:grid;gap:1px}.ec-caso .ec-quem>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ec-quem b{font-size:12.5px;font-weight:700;margin-inline-end:9px}.ec-quem{font-size:12px;color:var(--text-muted)}.ec-quem b{color:var(--text)}
.ec-caso>svg{flex:none;width:15px;height:15px;color:var(--text-dim)}

.ec-escolha{flex:1;display:flex;flex-direction:column;position:relative}
.ec-escolha .ui-guias{--ui-guia-cor:var(--ec);flex:1}
.ec-escolha .ui-guias-faixa{border:0;padding:0 4px;gap:4px;min-height:38px}
.ec-escolha .ui-guia{border:0;border-radius:0;background:none;padding:9px 14px;font-size:13px;border-bottom:2px solid transparent}
.ec-escolha .ui-guia::before{display:none}.ec-escolha .ui-guia[aria-selected=true]{background:none;border-bottom-color:var(--ec)}
.ec-escolha .ui-guias-painel{border:0;background:none;padding:14px 4px 0}
.ec .ec-filtro{position:absolute;inset-block-start:0;inset-inline-end:4px;width:min(260px,38%);box-sizing:border-box;padding:8px 10px;border:1px solid var(--line-strong);border-radius:6px;
 background:var(--panel);color:var(--text);font:13px/1.3 var(--font-display)}
.ec-grade{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px;margin:0;padding:0;list-style:none}
.ec-grade>li{display:flex}
.ec-cartao{flex:1;min-width:0;display:flex;flex-direction:column;border:1px solid var(--line-strong);border-radius:10px;overflow:hidden;background:var(--panel);color:var(--text);text-decoration:none;
 transition:border-color .16s ease}
a.ec-cartao:hover{border-color:var(--ec)}
.ec-capa{aspect-ratio:1.6;display:grid;place-items:center;background:#04060b;color:#a3b1c6;font-size:12.5px;line-height:1.5;text-align:center;overflow:hidden}
.ec-capa img{width:100%;height:100%;object-fit:cover;display:block}.ec-capa span{padding:0 24px}
.ec-dados{padding:12px 13px 14px;display:grid;gap:4px;font-size:12.5px;line-height:1.45;color:var(--text-muted)}
.ec-dados b{font-size:14.5px;color:var(--text);overflow-wrap:anywhere}.ec-dados .ec-id{overflow-wrap:anywhere}
.ec-pil{display:flex;flex-wrap:wrap;gap:6px;margin-top:5px}
.ec-pil span{padding:3px 9px;border-radius:99px;background:var(--ec-fraco);color:var(--ec);font-size:12px;font-weight:600}
.ec-cartao.fora .ec-capa,.ec-cartao.fora b,.ec-cartao.fora .ec-id,.ec-cartao.fora .ec-exame{opacity:.45}.ec-cartao.fora .ec-porque{color:var(--aviso)}
.ec-nada{display:grid;justify-items:center;gap:14px;max-width:560px;margin:9vh auto;text-align:center;color:var(--text-muted);font-size:13.5px;line-height:1.6}
.ec-nada svg{width:46px;height:46px;color:var(--ec)}.ec-nada h2{margin:0;font-size:19px;color:var(--text)}.ec-nada p{margin:0}
.ec-nada div{display:flex;flex-wrap:wrap;justify-content:center;gap:10px}
.ec-pe{display:flex;align-items:center;justify-content:center;gap:8px;min-height:26px;padding:2px 0;font-size:12px;color:var(--text-muted);text-align:center}
.ec-pe::before{content:"";flex:none;width:7px;height:7px;border-radius:50%;background:var(--warn)}
#editor_conteudo.ec-palco{flex:none;overflow:hidden}

/* O caso aberto: as mesmas quatro superfícies do editor, com o 3D no quadro principal. */
.rce-dialog.ec-leitura{--ec-borda:var(--line,#233147);border-color:var(--ec-borda);border-radius:10px;background:var(--bg-0);display:flex;flex-direction:column}
.ec-leitura .rce-shell{flex:1}.ec-leitura .rce-head,.ec-leitura .rce-footer,.ec-leitura .rce-tool-slot .rdt-size,.ec-leitura .rce-status{display:none!important}
.ec-leitura .rce-body{--rce-list-width:262px}
.ec-leitura .rce-side{display:flex;flex-direction:column;padding:10px 0 0;overflow:hidden;background:var(--panel);border-color:var(--ec-borda)}
.ec-leitura .rce-divider{border-color:transparent;background:none}.ec-leitura .rce-divider:is(:hover,:focus-visible){background:var(--ec)}
.ec-leitura .rce-main{padding:8px 8px 8px 2px;gap:8px}[dir=rtl] .ec-leitura .rce-main{padding:8px 2px 8px 8px}
.ec-leitura .rce-tool-row{display:flex;flex-wrap:nowrap;align-items:center;gap:10px;min-width:0}
.ec-achar{position:relative;margin:0 10px 6px;flex:none}
.ec-achar svg{position:absolute;inset-inline-start:11px;inset-block-start:10px;width:16px;height:16px;color:var(--text-muted);pointer-events:none}
.rce-dialog .ec-achar input{margin:0!important;padding:8px 38px!important;font-size:13px;background:var(--bg-0)!important;color:var(--text)!important;border-color:var(--line-strong)!important}
.ec-achar kbd{position:absolute;inset-inline-end:8px;inset-block-start:8px;padding:0 6px;border:1px solid var(--line-strong);border-radius:4px;font:11px/18px var(--font-mono);color:var(--text-muted);pointer-events:none}
.ec-conta{margin:0 12px 6px;flex:none;color:var(--text-muted);font-size:12px;line-height:1.4;font-variant-numeric:tabular-nums}
.ec-conta progress{display:block;width:100%;height:4px;margin-top:4px;accent-color:var(--ec)}
.ec-lista{flex:1;min-height:0;overflow:auto;scrollbar-width:thin;scrollbar-color:var(--line-strong) transparent;padding:0 6px 14px;overscroll-behavior:contain}
.ec-lista h3{display:flex;align-items:center;gap:8px;margin:12px 0 4px;padding-inline:6px 0;font-size:12.5px;font-weight:700;color:var(--text)}
.ec-lista h3 small{font-size:12px;font-weight:400;color:var(--text-muted)}.ec-lista h3 .ec-olho{margin-inline-start:auto}
.ec-item{border-radius:6px;border:1px solid transparent}
.ec-linha{display:flex;align-items:center}
.rce-dialog .ec-linha .ec-nome{flex:1;min-width:0;display:flex;align-items:center;gap:10px;min-height:28px;padding:3px 7px;border:0;background:none;color:var(--text);font:inherit;font-size:12.5px;text-align:start;cursor:pointer;border-radius:5px}
.ec-nome i{flex:none;width:11px;height:11px;border-radius:50%;box-shadow:0 0 0 1px #0004}.ec-nome span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ec-nome em{margin-inline-start:auto;font-style:normal;color:var(--warn)}
.ec-linha:hover{background:var(--panel-2);border-radius:5px}
.rce-dialog .ec-olho{flex:none;display:grid;place-items:center;width:30px;height:28px;padding:0;border:0;background:none;color:var(--text-muted);cursor:pointer;border-radius:5px}
.ec-olho svg{width:15px;height:15px}.rce-dialog .ec-olho:hover{color:var(--text)}
.ec-item.oculta .ec-nome i{opacity:.35}.rce-dialog .ec-item.oculta .ec-nome{color:var(--text-dim)}
.ec-item.on{background:var(--ec-fraco);border-color:var(--ec)}.ec-item.on .ec-linha:hover{background:none}.rce-dialog .ec-item.on .ec-nome{color:var(--ec);font-weight:700}
.rce-dialog .ec-op{display:flex;align-items:center;gap:10px;margin:0;padding:0 12px 8px 28px;font-size:12px;color:var(--ec)}[dir=rtl] .rce-dialog .ec-op{padding:0 28px 8px 12px}
.ec-op input{flex:1;min-width:0;height:5px;accent-color:var(--ec);cursor:pointer}
.ec-vazia{margin:18px 14px;color:var(--text-muted);font-size:12.5px;line-height:1.5}

.rce-dialog .ec-modos{display:flex;gap:2px;padding:2px;border:1px solid var(--line-strong);border-radius:9px;background:var(--panel);flex:none}
.rce-dialog .ec-modos button{display:flex;align-items:center;gap:8px;min-height:34px;padding:5px 13px;border:1px solid transparent;border-radius:7px;background:none;color:var(--text);font:500 13px/1.2 var(--font-display);white-space:nowrap;cursor:pointer}
.ec-modos svg{width:16px;height:16px;flex:none}.rce-dialog .ec-modos button:hover{background:var(--panel-2)}
.rce-dialog .ec-modos button[aria-checked=true]{background:var(--ec-fraco);border-color:var(--ec);font-weight:700;color:var(--ec)}
.rce-dialog .ec-modos button[aria-disabled=true]{opacity:.38;cursor:not-allowed;background:none}
.ec-leitura .rce-tool-slot{flex:1;min-width:0;container-type:normal}.ec-leitura .rce-tool-slot .rdt-toolbar{border:0;background:none;padding:0;gap:2px;flex-wrap:nowrap}
.rce-dialog.ec-leitura .rce-tool-slot .rdt-toolbar button[data-dicom-tool]{flex:0 0 32px;width:32px;height:32px;max-width:none;padding:6px;color:var(--text)}
.rce-dialog.ec-leitura .rdt-toolbar button[aria-pressed=true]{color:var(--ec);border-color:var(--ec);background:var(--ec-fraco)}
.ec-leitura .rce-list-toggle{display:none;flex:none;height:32px;background:var(--panel);color:var(--text);border-color:var(--line-strong)}
.ec-leitura .rce-layout{flex:none;background:var(--panel)}
.rce-dialog.ec-leitura .rce-layout-bt[aria-checked=true]{color:var(--ec);border-color:var(--ec);background:var(--ec-fraco)}
.ec-aviso{display:flex;align-items:flex-start;gap:9px;padding:6px 11px;border:1px solid var(--borda-aviso);border-radius:7px;background:var(--fundo-aviso);color:var(--text);font-size:12.5px;line-height:1.45}
.ec-aviso p{margin:0;flex:1;min-width:0;overflow-wrap:anywhere;max-height:4.4em;overflow:auto}
.rce-dialog .ec-aviso button{flex:none;border:0;background:none;color:var(--text);font:inherit;font-weight:700;padding:0 4px;cursor:pointer}
.rce-dialog .ec-aviso button.ec-ir{color:var(--ec);text-decoration:underline}

.ec-leitura .rce-plane-frame .rce-planes{gap:8px}
.ec-leitura .rce-pane{position:relative;background:#000;border-color:var(--line-strong)}.ec-leitura .rce-pane[data-active=true]{border-color:var(--line-strong)}
.ec-leitura .rce-planes:not([data-layout=tres])>.rce-pane[data-slot=main]{border-color:color-mix(in srgb,var(--ec) 55%,#0a1120)}
.ec-leitura .rce-pane header{position:absolute;inset:0 0 auto;z-index:2;padding:7px 8px 0 11px!important;gap:8px;color:#e6edf7;font-size:12px!important;pointer-events:none;background:none}
[dir=rtl] .ec-leitura .rce-pane header{padding:7px 11px 0 8px!important}
.ec-leitura .rce-pane header>*{pointer-events:auto;text-shadow:0 1px 3px #000}.ec-leitura .rce-pane header>span:first-child{font-weight:700;margin:0}
.ec-leitura .rce-pane header>span:first-child,.ec-leitura .rce-pane header>span:nth-of-type(2){flex:none}.ec-leitura .rce-pane header>span:nth-of-type(2){color:#a3b1c6;margin-inline-end:auto;font-variant-numeric:tabular-nums}
.ec-leitura .rce-pane[data-plane=scene] header>:first-child{margin-inline-end:auto}
.ec-leitura .rce-planes[data-solo=true] .rce-pane header:has(.rce-plane-tabs)>:first-child{display:none}
.rce-dialog.ec-leitura .rce-plane-tabs button[aria-pressed=true]{border-color:var(--mod-recon,#31D0AA);background:#0d2a26;color:#9ff0d9}
.ec-leitura .rce-promote{display:grid;place-items:center;width:26px;height:26px;padding:0;color:#e6edf7;background:#0c1322e0;border-color:#2a3a55}
.ec-leitura .rce-promote:hover{border-color:#31D0AA}
.rce-dialog.ec-leitura .rce-pane>input[type=range]{position:absolute;inset:auto 8px 5px;width:auto;margin:0;opacity:0;transition:opacity .15s;accent-color:#31D0AA}
.rce-dialog.ec-leitura .rce-pane:is(:hover,:focus-within)>input[type=range]{opacity:.85}
.ec-leitura .rce-window-control{margin:0!important;display:flex;min-width:0}.rce-dialog.ec-leitura .rce-window-control select{width:auto;min-width:0;max-width:100%;margin:0;padding:3px 4px;font-size:12px;background:#0c1322e0!important;color:#e6edf7!important;border-color:#2a3a55!important}
.ec-leitura .rce-planes>.rce-dock{display:none!important}
.ec-leitura .rce-plane-frame .rce-planes[data-view=juntos][data-layout=grande]{grid-template-columns:minmax(0,1fr) minmax(220px,min(27%,37cqh));grid-template-rows:repeat(3,minmax(0,1fr))}
.ec-leitura .rce-plane-frame .rce-planes[data-view=juntos][data-layout=grande]>.rce-pane[data-slot=main]{grid-area:1/1/4/2;margin:0}
.ec-leitura .rce-plane-frame .rce-planes[data-view=juntos][data-layout=grande]>.rce-pane[data-slot="1"]{grid-area:1/2/2/3}
.ec-leitura .rce-plane-frame .rce-planes[data-view=juntos][data-layout=grande]>.rce-pane[data-slot="2"]{grid-area:2/2/3/3}
.ec-leitura .rce-plane-frame .rce-planes[data-view=juntos][data-layout=grande]>.rce-pane[data-slot="3"]{grid-area:3/2/4/3}
.ec-leitura .rce-plane-frame .rce-planes[data-view=juntos][data-solo=true]>.rce-pane[data-slot=main]{grid-area:1/1/4/3}
.ec-leitura .rce-plane-frame .rce-planes[data-view=juntos][data-layout=tres]{grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:minmax(0,1fr)}
.ec-leitura .rce-plane-frame .rce-planes[data-view=juntos][data-layout=tres]>.rce-pane[data-slot]{grid-area:auto;margin:0}
.ec-leitura .rce-plane-frame .rce-planes[data-view=juntos][data-layout=tres]>.rce-pane[data-plane=scene]{display:none}

.ec-leitura .rce-scene-message{display:none}
.ec-monta{position:absolute;inset:0;z-index:1;display:grid;place-content:center;justify-items:center;gap:12px;padding:20px;color:#a3b1c6;font-size:13px;line-height:1.5;text-align:center;background:#04060b}
.ec-monta progress{width:min(260px,70%);height:5px;accent-color:#31D0AA}
.ec-legenda{position:absolute;z-index:1;inset-block-start:40px;inset-inline-end:11px;margin:0;padding:0;list-style:none;display:grid;gap:5px;justify-items:end;font-size:11.5px;color:#e6edf7;text-shadow:0 1px 3px #000;pointer-events:none}
.ec-legenda li{display:flex;align-items:center;gap:8px}.ec-legenda i{width:10px;height:10px;border-radius:50%}.ec-legenda i.fio{width:16px;height:3px;border-radius:2px}
.ec-doca{position:absolute;z-index:3;inset-block-end:9px;left:50%;transform:translateX(-50%);width:max-content;max-width:calc(100% - 16px);box-sizing:border-box;display:flex;flex-wrap:wrap;justify-content:center;align-items:center;gap:2px;padding:4px 6px;
 border:1px solid #2a3a55;border-radius:10px;background:#0c1525ee;color:#e6edf7;font-size:12.5px;direction:ltr}
.rce-dialog .ec-doca button{display:flex;align-items:center;gap:6px;min-width:24px;min-height:32px;padding:4px 6px;border:1px solid transparent;border-radius:6px;background:none;color:#e6edf7;font:inherit;white-space:nowrap;cursor:pointer}
.ec-doca svg{width:16px;height:16px;flex:none}.rce-dialog .ec-doca button:hover{background:#1a2940}
.rce-dialog .ec-doca button[aria-pressed=true]{border-color:#31D0AA;background:#0d2a26;color:#9ff0d9}
.rce-dialog .ec-doca button[data-vista]{justify-content:center;padding:4px;font-weight:600}
.ec-doca hr{width:1px;height:20px;margin:0 3px;border:0;background:#2a3a55}
.ec-doca label,.rce-dialog .ec-doca label{display:flex;align-items:center;gap:7px;margin:0;padding:0 4px;color:inherit;font-size:12.5px;white-space:nowrap}
.rce-dialog .ec-doca input[type=range]{width:66px;min-width:0;margin:0;height:5px;accent-color:#31D0AA;cursor:pointer}.ec-doca output{min-width:42px;color:#a3b1c6;font-variant-numeric:tabular-nums}
.ec-grava i{width:9px;height:9px;border-radius:50%;background:#ff6f61}.ec-grava[aria-pressed=true] i{border-radius:2px}
.rce-dialog .ec-grava[aria-pressed=true]{border-color:#ff6f61!important;background:#3a1518!important;color:#ffd9d5!important}
.ec-pop.rce-camera{position:absolute;z-index:4;inset-block-end:58px;inset-inline-end:9px;width:min(290px,calc(100% - 18px));max-height:calc(100% - 100px);border:1px solid #2a3a55;border-radius:10px;background:#0c1525;color:#e6edf7}
.ec-pop[data-gravando=true]{opacity:0;pointer-events:none}
.ec-pop .rce-rec-title{border:0;padding:0}
.ec-proj{position:absolute;inset:0;background:#000;display:grid;place-items:center}.ec-proj img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}
.ec-proj p{position:relative;color:#a3b1c6;font-size:12.5px;padding:20px;text-align:center}
.ec-ficha{position:absolute;z-index:4;inset-block-start:40px;inset-inline-start:12px;width:min(248px,calc(100% - 24px));box-sizing:border-box;padding:12px 13px 13px;border:1px solid #2a3a55;border-radius:9px;background:#0c1525f2;color:#e6edf7;font-size:12.5px}
.ec-ficha h3{margin:0 26px 1px 0;font-size:14.5px;line-height:1.35;overflow-wrap:anywhere}[dir=rtl] .ec-ficha h3{margin:0 0 1px 26px}
.ec-ficha code{display:block;font:11.5px/1.5 var(--font-mono);color:#a3b1c6;overflow-wrap:anywhere;direction:ltr;text-align:start}
.ec-ficha dl{display:grid;grid-template-columns:auto 1fr;gap:3px 16px;margin:7px 0 0}.ec-ficha dt{color:#a3b1c6}.ec-ficha dd{margin:0}
.ec-ficha p{margin:8px 0 0;color:#e8c877;line-height:1.45}
.ec-ficha div{display:flex;flex-wrap:wrap;gap:6px;margin-top:11px}
.rce-dialog .ec-ficha div button{padding:5px 11px;border:1px solid #2a3a55;border-radius:6px;background:#111d31;color:#e6edf7;font:600 12px/1.4 var(--font-display);cursor:pointer}
.rce-dialog .ec-ficha div button:hover{border-color:#31D0AA}.rce-dialog .ec-ficha div button[aria-pressed=true]{border-color:#31D0AA;background:#0d2a26;color:#9ff0d9}
.rce-dialog .ec-ficha .ec-x{position:absolute;inset-block-start:8px;inset-inline-end:8px;width:26px;height:26px;padding:0;border:0;background:none;color:#e6edf7;font-size:16px;line-height:1;cursor:pointer;border-radius:5px}
.rce-dialog .ec-ficha .ec-x:hover{background:#1a2940}
.ec-fala{position:absolute;z-index:6;inset-block-start:46px;left:50%;transform:translateX(-50%);max-width:min(520px,80%);padding:8px 14px;border:1px solid #2a3a55;border-radius:8px;background:#0c1525f5;color:#e6edf7;font-size:12.5px;line-height:1.45;text-align:center}
.ec-fala:empty{display:none}.ec-fala[data-erro=true]{border-color:#E96A5C;color:#ffd0ca}
@media(max-width:1320px){.ec-doca .ec-rot{display:none}.rce-dialog .ec-doca button{padding:4px 7px}.ec-doca hr{margin:0 2px}
 .rce-dialog .ec-modos button{padding:5px 9px;gap:6px;font-size:12.5px}.ec-leitura .rce-tool-row{gap:6px}.ec-leitura .rce-body{--rce-list-width:236px}}
@media(max-width:1180px){.rce-dialog .ec-modos button:not([aria-checked=true]) span{display:none}}
@media(max-width:1050px){.ec-leitura .rce-list-toggle{display:block}}
@media(max-width:900px){.ec-topo{flex-wrap:wrap}.ec .ec-caso{max-width:100%}.ec-leitura .rce-layout{display:none}}
@media(max-height:760px){.ec{gap:7px;padding-block:6px 2px}.ec-lista h3{margin-top:9px}.rce-dialog .ec-linha .ec-nome,.rce-dialog .ec-olho{min-height:26px;height:26px}}

.ec-exp{--ec:var(--mod-recon,#31D0AA);width:min(862px,calc(100vw - 32px));max-height:min(760px,calc(100dvh - 40px));padding:0;border:1px solid var(--line-strong);border-radius:12px;background:var(--panel);color:var(--text);
 font:13px/1.45 var(--font-display);box-shadow:var(--sombra);overflow:hidden}
.ec-exp[open]{display:flex;flex-direction:column}.ec-exp::backdrop{background:#030714b8}
.ec-exp-cab{padding:15px 18px 12px;border-bottom:1px solid var(--line)}
.ec-exp-cab>div{display:flex;align-items:center;gap:12px}.ec-exp h2{margin:0;font-size:18px;white-space:nowrap}.ec-exp-cab>div>span{flex:1;min-width:0;color:var(--text-muted);font-size:12.5px;overflow-wrap:anywhere}
.ec-exp-cab>div+div{margin-top:12px;gap:8px}
.ec-exp button{min-height:32px;padding:6px 12px;border:1px solid var(--line-strong);border-radius:7px;background:var(--panel-2);color:var(--text);font:600 12.5px/1.35 var(--font-display);cursor:pointer}
.ec-exp button:hover:not(:disabled){border-color:var(--ec)}.ec-exp button:disabled{opacity:.5;cursor:not-allowed}
.ec-exp button.pri{background:var(--ok);border-color:var(--ok);color:var(--ok-txt)}
.ec-exp input[type=search]{flex:1;min-width:0;padding:8px 11px;border:1px solid var(--line-strong);border-radius:6px;background:var(--bg-0);color:var(--text);font:inherit}
.ec-exp-lista{flex:1;min-height:90px;overflow:auto;padding:10px 18px;columns:3 210px;column-gap:26px;scrollbar-width:thin;scrollbar-color:var(--line-strong) transparent}
.ec-exp fieldset{margin:0 0 10px;padding:0;border:0;min-width:0}
.ec-exp-lista label{display:flex;align-items:center;gap:10px;min-height:26px;break-inside:avoid;cursor:pointer;overflow-wrap:anywhere}
.ec-exp-lista label.g{font-weight:700;break-after:avoid}.ec-exp-lista i{flex:none;width:11px;height:11px;border-radius:50%;box-shadow:0 0 0 1px #0004}
.ec-exp-lista input{flex:none;width:16px;height:16px;margin:0;accent-color:var(--accent)}.ec-exp-lista input:disabled~*{opacity:.75}
.ec-exp-pe{display:flex;align-items:center;gap:12px;padding:13px 18px;border-top:1px solid var(--line)}
.ec-exp-pe>div:first-child{flex:1;min-width:0;font-size:12.5px;line-height:1.45;color:var(--text-muted);max-height:9em;overflow:auto;overflow-wrap:anywhere}
.ec-exp-pe p{margin:0}.ec-exp-pe p+p,.ec-exp-pe ul{margin:5px 0 0}.ec-exp-pe ul{padding-inline-start:18px}
.ec-exp-pe code{font:600 12px/1.4 var(--font-mono);color:var(--text);direction:ltr;unicode-bidi:isolate}
.ec-exp-pe .erro{color:var(--perigo);font-weight:600}.ec-exp-pe .certo{color:var(--success);font-weight:600}
.ec-exp-pe progress{width:100%;height:5px;margin-top:7px;accent-color:var(--ec)}
.ec-exp-pe>button{flex:none;white-space:nowrap}
@media(max-width:640px){.ec-exp-cab>div{flex-wrap:wrap}.ec-exp-pe{flex-wrap:wrap}}
@media(prefers-reduced-motion:reduce){.ec-cartao,.ec-pane input{transition:none!important}}
'''

JS_CASO = r'''
(function(){'use strict';if(window.RadaiEstudoCaso)return;
const F=pt=>window.radaiFrase?.(pt)||pt,M=(pt,...v)=>{let i=0;return F(pt).replace(/%s/g,()=>v[i++]);};
const lingua=()=>document.documentElement.lang||'pt-BR',num=(v,d=0)=>Number(v).toLocaleString(lingua(),{maximumFractionDigits:d});
const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n;};
const svg=d=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+d+'</svg>';
const ICO={
 anatomia:'<path d="M12 3v18M12 6c-3-2-6-1-7 1M12 6c3-2 6-1 7 1M12 11c-4-2-7-1-8 1M12 11c4-2 7-1 8 1M12 16c-3-2-5-1-6 1M12 16c3-2 5-1 6 1"/>',
 vascular:'<path d="M12 21v-7M12 14 6 8V4M12 14l6-6V4M6 8 3 7M18 8l3-1M9 11V7M15 11V7"/>',
 cardiaco:'<path d="M12 20.5C6 16.5 3.5 13 3.5 9A4.6 4.6 0 0 1 12 6.6 4.6 4.6 0 0 1 20.5 9c0 4-2.500 7.500-8.500 11.500z"/><path d="M12 6.600c-1.500 3 1.500 4.500 0 7.500"/>',
 neuro:'<path d="M12 5a3 3 0 0 0-5.500 1.500A3.500 3.500 0 0 0 4 10a3.500 3.500 0 0 0 .5 5A3.500 3.500 0 0 0 8 19a2.500 2.500 0 0 0 4-1zM12 5a3 3 0 0 1 5.500 1.500A3.500 3.500 0 0 1 20 10a3.500 3.500 0 0 1-.5 5 3.500 3.500 0 0 1-3.500 4 2.500 2.500 0 0 1-4-1z"/>',
 lupa:'<circle cx="10.500" cy="10.500" r="6.500"/><path d="m15.500 15.500 5 5"/>',
 olho:'<path d="M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12z"/><circle cx="12" cy="12" r="2.800"/>',
 fechado:'<path d="M3 9.500c2.500 3.500 5.500 5 9 5s6.500-1.500 9-5M5.500 12.500 4 15M9.500 14.300 9 17M14.500 14.300l.5 2.700M18.500 12.500 20 15"/>',
 girar:'<path d="M20 12c0 2.500-3.600 4.500-8 4.500S4 14.500 4 12s3.600-4.500 8-4.500c2.600 0 4.900.7 6.300 1.700"/><path d="M19 5v4.500h-4.500"/>',
 explodir:'<path d="M9.500 9.500h5v5h-5zM8 8 4 4M4 7V4h3M16 8l4-4M17 4h3v3M8 16l-4 4M4 17v3h3M16 16l4 4M20 17v3h-3"/>',
 mip:'<path d="m4 7 8-3.500L20 7l-8 3.500zM4 12l8 3.500L20 12M4 16.500 12 20l8-3.500"/>',
 sombra:'<circle cx="12" cy="9.500" r="5.500"/><path d="M5 19.500c3-1.800 11-1.800 14 0"/>',
 cubo:'<path d="M12 3 20 7.500v9L12 21l-8-4.500v-9zM12 12l8-4.500M12 12v9M12 12 4 7.500"/>'};
const REGIAO={cranio:'crânio',cabeca_pescoco:'cabeça e pescoço',torax:'tórax',abdome:'abdome',pelve:'pelve',membros:'membros'};
const FALTOU={total_v3:'Regiões e órgãos',total:'Regiões e órgãos',total_mr:'Regiões e órgãos',body:'Cavidades e pericárdio',trunk_cavities:'Cavidades e pericárdio',breasts:'Mamas',
 pleural_pericard_effusion:'Derrames',lung_nodules:'Nódulos pulmonares',lung_vessels:'Vasos do pulmão',vertebrae_body:'Corpos vertebrais',vertebrae_mr:'Corpos vertebrais',abdominal_muscles:'Músculos do tronco',
 headneck_muscles:'Músculos do pescoço',headneck_bones_vessels:'Ossos e vasos do pescoço',head_glands_cavities:'Glândulas e cavidades da cabeça',head_muscles:'Músculos da cabeça',craniofacial_structures:'Ossos da face',
 oculomotor_muscles:'Músculos dos olhos',teeth:'Dentes',brain_structures:'Estruturas do cérebro',liver_segments:'Segmentos do fígado',liver_segments_mr:'Segmentos do fígado',coracao:'Câmaras do coração',heartchambers_highres:'Câmaras do coração'};
const MOTIVO={'a máscara foi apagada em outro programa':'a máscara foi apagada em outro programa','sem contorno':'sem contorno'};
function exame(c){
 const mr=c.modalidade==='MR',nomes=(c.regioes||[]).map(r=>REGIAO[mr&&r==='cabeca_pescoco'?'cranio':r]).filter(Boolean).map(F);
 let lista=nomes.join(', ');try{lista=new Intl.ListFormat(lingua(),{type:'conjunction'}).format(nomes);}catch(_){}
 return nomes.length?M(mr?'RM de %s':'TC de %s',lista):F(mr?'RM':'TC');
}
function quando(texto){
 const d=new Date(String(texto||'').replace(' ','T'));if(isNaN(d))return '';
 const dia=x=>new Date(x.getFullYear(),x.getMonth(),x.getDate()).getTime(),atras=Math.round((dia(new Date())-dia(d))/864e5);
 return atras===0?M('hoje, %s',d.toLocaleTimeString(lingua(),{hour:'2-digit',minute:'2-digit'})):atras===1?F('ontem'):d.toLocaleDateString(lingua());
}
const erroDe=j=>j?.error&&window.RadaiContourEditor.error(j.error)||F(j?.erro||'')||F('Não foi possível concluir. Tente de novo.');
async function pedir(rota,dados,signal){
 const r=await fetch(rota,dados?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(dados),signal}:{signal});
 const j=await r.json().catch(()=>null);
 if(!r.ok||!j||j.error||j.erro){const falha=Error(erroDe(j));falha.codigo=j?.error||'';falha.dados=j;throw falha;}
 return j;
}
const semAcento=s=>String(s).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();

function criar(cfg){
 let C=null,E=null,cena=null,estudo=null,modo=null,ficha=null,doca=null,docaP=null,monta=null,legenda=null,pop=null,video=null,janelaP=null,fala=null,falaT=0,caixa=null;
 let escolhida=null,realce=false,isolada=null,volta=1,giro=0,separa=0,separaRaf=0,proj=null,projT=0,projCtl=null,pintarRaf=0,camera={lao:0,cra:0},abortado=false;
 let feitas3D=0,alvo3D=0,carregando=false,mexeu=false,curvas=[],contaT=0;
 const malhas3D=new Map(),pedidas=new Set(),padrao=new Map(),espera=ms=>new Promise(f=>setTimeout(f,ms));
 const mudou=new Map(),itens=new Map(),grupos=[],nomeDe=new Map(),corDe=new Map(),grupoDe=new Map(),roiDe=new Map(),fora=new AbortController(),signal=fora.signal;
 const B={};
 const chaves=()=>({s:E.session.session,csrf:E.session.csrf,revision:E.session.revision});
 const vivo=()=>!abortado&&!!E&&!E.closed;
 const base=id=>mudou.get(id)??modo.opacidades[id]??0;
 function final(id){
  if(isolada)return id===isolada?1:0;
  const b=base(id);if(id===escolhida)return b||1;
  return b>0&&b<1?Math.min(.95,b*volta):b;
 }
 const cor=id=>'rgb('+(corDe.get(id)||[170,170,170]).join(',')+')';
 const principal=()=>C.grid.querySelector('.rce-pane[data-slot=main]');
 const no3D=()=>C.grid.dataset.layout!=='tres'&&principal()===C.scenePane;

 function bt(pai,ico,rotulo,titulo,fn,cls){
  const b=el('button',cls);b.type='button';b.innerHTML=ico?svg(ico):'';if(rotulo)b.append(el('span','ec-rot',rotulo));b.title=titulo;b.setAttribute('aria-label',titulo);b.onclick=fn;pai.append(b);return b;
 }

 function montar(ctx){
  C=ctx;E=ctx.E;E.dialog.classList.add('ec-leitura');E.dialog.setAttribute('aria-label',F('Estudo de caso'));
  const recolher=C.head.querySelector('.rce-list-toggle');
  B.modos=el('div','ec-modos');B.modos.setAttribute('role','radiogroup');B.modos.setAttribute('aria-label',F('Modo do 3D'));
  C.toolRow.prepend(recolher,B.modos);
  C.side.replaceChildren();
  const achar=el('div','ec-achar');achar.innerHTML=svg(ICO.lupa);
  B.busca=el('input');B.busca.type='search';B.busca.autocomplete='off';B.busca.placeholder=F('Achar estrutura');B.busca.setAttribute('aria-label',F('Achar estrutura'));B.busca.oninput=filtrar;
  B.busca.onkeydown=e=>{if(e.key==='Enter'){const i=[...itens.entries()].find(([,v])=>!v.caixa.hidden&&!v.caixa.closest('section').hidden);if(i)escolher(i[0]);}};
  achar.append(B.busca,el('kbd','','/'));B.lista=el('div','ec-lista');B.lista.tabIndex=-1;
  B.conta=el('div','ec-conta');B.contaTexto=el('span');B.contaBarra=el('progress');B.contaBarra.setAttribute('aria-label',F('Carregando as estruturas'));B.conta.append(B.contaTexto,B.contaBarra);B.conta.hidden=true;C.side.append(achar,B.conta,B.lista);
  C.sceneName.textContent='3D';C.sceneButton.remove();
  C.windowPresets.setAttribute('aria-label',F('Janela'));for(const n of [...C.windowControl.childNodes])if(n.nodeType===3)n.remove();
  E.planes.axial.pane.querySelector('.rce-promote').before(C.windowControl);
  C.windowPresets.addEventListener('change',()=>{if(proj)projetar();});
  B.avisos=el('div');C.frame.before(B.avisos);
  fala=el('div','ec-fala');fala.setAttribute('role','status');fala.setAttribute('aria-live','polite');C.main.append(fala);
  monta=el('div','ec-monta');B.montaTexto=el('p','',F('Montando o 3D'));B.montaTexto.style.margin='0';B.montaBarra=el('progress');B.montaBarra.max=1;B.montaBarra.setAttribute('aria-label',F('Montando o 3D'));monta.setAttribute('role','status');monta.append(B.montaTexto,B.montaBarra);C.sceneStage.append(monta);
  legenda=el('ul','ec-legenda');legenda.hidden=true;C.scenePane.append(legenda);
  montarDoca();
  document.addEventListener('keydown',teclas,{signal});
  let toque=null;
  C.sceneCanvas.addEventListener('pointerdown',e=>{toque=[e.clientX,e.clientY,e.button];mexeu=true;parar();},{signal});
  C.sceneCanvas.addEventListener('wheel',()=>{mexeu=true;},{signal,passive:true});
  C.sceneCanvas.addEventListener('click',e=>{
   if(!cena||!toque||toque[2]||Math.hypot(e.clientX-toque[0],e.clientY-toque[1])>4||e.detail>1)return;
   const alvo=cena.pick(e.clientX,e.clientY,escolhida?0:.3);if(!alvo)return;
   if(itens.has(alvo.id)&&alvo.id!==escolhida)escolher(alvo.id);
   C.goTo(alvo.point);
  },{signal});
  C.sceneCanvas.addEventListener('contextmenu',e=>e.preventDefault(),{signal});
 }

 // --- lista -------------------------------------------------------------------------------------------------------
 function pintar(){
  for(const r of E.session.rois){const id=String(r.id);roiDe.set(id,r);corDe.set(id,r.color);nomeDe.set(id,estudo.nomes[id]||r.name);}
  for(const v of estudo.so_ver){corDe.set(v.id,v.cor);nomeDe.set(v.id,estudo.nomes[v.id]||'');}
  for(const d of estudo.densidade){corDe.set(d.id,d.cor);nomeDe.set(d.id,F(d.id==='densidade:osso'?'Osso':'Pele'));padrao.set(d.id,d.opacidade);for(const m of estudo.modos)m.opacidades[d.id]??=0;}
  if(estudo.densidade.length)estudo.grupos=[{codigo:'densidade',nome:'Pela densidade da TC',estruturas:estudo.densidade.map(d=>d.id)},...estudo.grupos];
  B.lista.replaceChildren();
  const ordem=new Intl.Collator(lingua(),{numeric:true,sensitivity:'base'});
  for(const g of estudo.grupos){
   const ids=g.estruturas.map(String).sort((a,b)=>ordem.compare(nomeDe.get(a),nomeDe.get(b))),nome=F(g.nome);
   const s=el('section'),h=el('h3'),olho=el('button','ec-olho');s.setAttribute('aria-label',nome);
   h.append(el('span','',nome),el('small','',num(ids.length)),olho);olho.type='button';s.append(h);
   olho.onclick=()=>{const mostra=!ids.some(i=>base(i)>0);ids.forEach(i=>ligar(i,mostra));aplicar();};
   for(const id of ids){
    grupoDe.set(id,nome);
    const caixa=el('div','ec-item'),linha=el('div','ec-linha'),b=el('button','ec-nome'),ponto=el('i'),ver=el('button','ec-olho'),r=roiDe.get(id);
    ponto.style.background=cor(id);b.type=ver.type='button';b.append(ponto,el('span','',nomeDe.get(id)));b.title=r?r.name:nomeDe.get(id)+' · '+F('Só aparece no 3D');
    b.onclick=()=>id===escolhida?soltar():escolher(id);ver.onclick=()=>{ligar(id,!(base(id)>0));aplicar();};
    linha.append(b,ver);caixa.append(linha);s.append(caixa);itens.set(id,{caixa,b,ver,nome:semAcento(nomeDe.get(id)+' '+(r?.name||''))});
   }
   grupos.push({s,ids,olho,nome});B.lista.append(s);
  }
  B.nada=el('p','ec-vazia',F('Nenhuma estrutura com esse nome neste caso.'));B.nada.hidden=true;B.lista.append(B.nada);
  for(const m of estudo.modos){
   const b=el('button');b.type='button';b.setAttribute('role','radio');b.innerHTML=svg(ICO[m.codigo]);b.append(el('span','',F(m.nome)));
   b.title=m.tem?F(m.nome):F(m.falta);b.setAttribute('aria-label',b.title===F(m.nome)?b.title:F(m.nome)+'. '+b.title);
   if(!m.tem)b.setAttribute('aria-disabled','true');b.dataset.modo=m.codigo;b.onclick=()=>m.tem&&trocar(m.codigo);B.modos.append(b);
  }
  B.modos.onkeydown=e=>{
   const passo={ArrowRight:1,ArrowDown:1,ArrowLeft:-1,ArrowUp:-1}[e.key];if(!passo)return;e.preventDefault();
   const l=[...B.modos.children],i=l.indexOf(document.activeElement);l[(i+l.length+passo)%l.length].focus();
  };
  const pedido=estudo.modos.find(m=>m.codigo===cfg.modo&&m.tem)||estudo.modos.find(m=>m.codigo===(cfg.modo?'anatomia':estudo.abre)&&m.tem)||estudo.modos.find(m=>m.tem);
  trocar(pedido.codigo,true);
  const partes=[...new Set(estudo.faltou.map(f=>F(FALTOU[f.tarefa]||f.tarefa)).filter(Boolean))];
  if(partes.length)avisar(M('Não saíram: %s.',partes.join(', ')));
  if(estudo.sem_estudo){
   B.modos.hidden=true;
   avisar(F(estudo.densidade.length?'Este exame ainda não tem estudo anatômico. O 3D mostra osso e pele pela densidade da TC.':'Este exame ainda não tem estudo anatômico. Aqui ele aparece nos três planos.'),cfg.clickAI&&F('Abrir no Click AI'),cfg.clickAI);
  }
 }
 function filtrar(){
  const q=semAcento(B.busca.value.trim());let algum=false;
  for(const g of grupos){
   let n=0;const doGrupo=q&&semAcento(g.nome).includes(q);
   for(const id of g.ids){const v=itens.get(id),mostra=!q||doGrupo||v.nome.includes(q);v.caixa.hidden=!mostra;if(mostra)n++;}
   g.s.hidden=!n;algum=algum||!!n;
  }
  B.nada.hidden=algum;
 }
 function ligar(id,mostra){
  if(mostra===base(id)>0)return;
  if(!mostra){mudou.set(id,0);if(id===escolhida)soltar();if(id===isolada)isolada=null;return;}
  if(modo.opacidades[id]>0)mudou.delete(id);else mudou.set(id,padrao.get(id)??1);
 }
 function olhos(){
  const pinta=(b,v,nome)=>{
   const texto=M(v?'Esconder %s':'Mostrar %s',nome);if(b.title===texto)return;
   b.innerHTML=svg(v?ICO.olho:ICO.fechado);b.title=texto;b.setAttribute('aria-label',texto);
  };
  for(const [id,v] of itens){
   const vista=base(id)>0;v.caixa.classList.toggle('oculta',!vista);pinta(v.ver,vista,nomeDe.get(id));
   v.caixa.classList.toggle('on',id===escolhida);v.b.setAttribute('aria-pressed',String(id===escolhida));
  }
  for(const g of grupos)pinta(g.olho,g.ids.some(i=>base(i)>0),g.nome);
 }

 // --- modo e aparência --------------------------------------------------------------------------------------------
 function trocar(codigo,calado){
  modo=estudo.modos.find(m=>m.codigo===codigo);mudou.clear();isolada=null;
  for(const b of B.modos.children){const on=b.dataset.modo===codigo;b.setAttribute('aria-checked',String(on));b.tabIndex=on?0:-1;}
  if(!calado)cfg.aoModo?.(codigo);
  pintarLegenda();aplicar({camera:true});if(escolhida)escolher(escolhida);
 }
 function pintarLegenda(){
  const linhas=[],um=(texto,id,fio)=>{if(id&&corDe.has(id))linhas.push([texto,id,fio]);};
  const chave=(...l)=>{for(const k of l)for(const [id,r] of roiDe)if(r.key===k)return id;};
  if(modo.codigo==='vascular'){
   um(F('Artérias'),chave('great_arteries','lung_arteries','aorta','pulmonary_artery'));
   um(F('Veias'),chave('great_veins','lung_veins','superior_vena_cava','inferior_vena_cava','pulmonary_vein'));
  }else if(modo.codigo==='cardiaco')for(const id of modo.camera.foco)um(nomeDe.get(String(id)),String(id));
  if(['vascular','cardiaco'].includes(modo.codigo)&&modo.opacidades['coracao:linha_da'])um(F('Linha da DA'),'coracao:linha_da',true);
  legenda.replaceChildren(...linhas.map(([texto,id,fio])=>{const li=el('li','',texto),i=el('i',fio?'fio':'');i.style.background=cor(id);li.append(i);return li;}));
  posicionar();
 }
 function aplicar({camera:mover}={}){
  const mapa={};for(const id of Object.keys(modo.opacidades))mapa[id]=final(id);
  E.visible=new Set();E.opacity.clear();
  for(const id of roiDe.keys())if(mapa[id]>0){E.visible.add(Number(id));E.opacity.set(Number(id),mapa[id]);}
  cena?.opacidades(mapa,{borda:modo.borda});if(mover)cena?.enquadrar(modo.camera);
  if(E.vol)Object.keys(E.planes).forEach(C.refreshLayers);
  olhos();densidades();
 }
 function aplicarLogo(){if(!pintarRaf)pintarRaf=requestAnimationFrame(()=>{pintarRaf=0;if(vivo())aplicar();});}
 function acender(){
  const n=roiDe.has(escolhida)?Number(escolhida):null;
  E.roi=n;E.lit=realce&&n!=null?new Set([n]):null;
  const achou=cena?cena.realce(realce?escolhida:null,modo.recuo):true;
  if(cena&&realce&&!achou&&!carregando&&!pedidas.has(escolhida)&&!(padrao.has(escolhida)&&!malhas3D.has(escolhida)))dizer(F('Esta estrutura não aparece no 3D.'));
 }
 function escolher(valor){
  const id=String(valor);if(!itens.has(id))return;
  const nova=id!==escolhida;if(isolada&&isolada!==id)isolada=null;
  escolhida=id;realce=true;acender();aplicar();C.refreshControls();
  if(nova||!B.barra?.isConnected){
   B.barra?.remove();const v=itens.get(id),r=el('label','ec-op',F('Opacidade')),i=el('input');
   i.type='range';i.min=0;i.max=100;i.value=Math.round((base(id)||1)*100);i.setAttribute('aria-label',F('Opacidade')+' · '+nomeDe.get(id));
   // GUARDA: com o realce, a escolhida fica sempre sólida; mexer na barra tira o realce para a opacidade aparecer.
   i.oninput=()=>{mudou.set(id,Math.max(.02,i.value/100));if(realce){realce=false;acender();}aplicarLogo();};
   r.append(i);v.caixa.append(r);B.barra=r;
   if(v.caixa.hidden||v.caixa.closest('section').hidden){B.busca.value='';filtrar();}
   const a=v.caixa.getBoundingClientRect(),l=B.lista.getBoundingClientRect();
   if(a.top<l.top+4)B.lista.scrollTop-=l.top+4-a.top;else if(a.bottom>l.bottom-14)B.lista.scrollTop+=a.bottom-l.bottom+14;
  }
  pintarFicha();
 }
 function soltar(){
  if(!escolhida)return;
  escolhida=null;isolada=null;realce=false;B.barra?.remove();ficha?.remove();ficha=null;acender();aplicar();C.refreshControls();
 }
 function pintarFicha(){
  const id=escolhida,r=roiDe.get(id),foco=ficha?.contains(document.activeElement)&&document.activeElement.dataset.f;ficha?.remove();
  ficha=el('aside','ec-ficha');ficha.setAttribute('aria-label',nomeDe.get(id));
  const x=el('button','ec-x','×');x.type='button';x.title=F('Fechar');x.setAttribute('aria-label',F('Fechar'));x.onclick=soltar;
  const dl=el('dl'),par=(a,b)=>dl.append(el('dt','',a),el('dd','',b));par(F('Grupo'),grupoDe.get(id));
  if(r?.volume_ml!=null)par(F('Volume'),num(r.volume_ml,r.volume_ml<1?2:r.volume_ml<10?1:0)+' cm³');
  ficha.append(el('h3','',nomeDe.get(id)),x);if(r)ficha.append(el('code','',r.name));ficha.append(dl);
  if(!r)ficha.append(el('p','',F('Só aparece no 3D')));
  if(r?.altered)ficha.append(el('p','',F('Alterada fora da Local Suite.')));
  if(r?.trace_only)ficha.append(el('p','',F('O contorno original fica entre os cortes; a posição aqui é aproximada.')));
  const acoes=el('div'),iso=el('button','',F('Isolar')),centro=el('button','',F('Centralizar'));iso.type=centro.type='button';iso.dataset.f='iso';centro.dataset.f='centro';
  iso.setAttribute('aria-pressed',String(isolada===id));
  iso.onclick=()=>{isolada=isolada===id?null:id;realce=!isolada;acender();aplicar();pintarFicha();};
  centro.onclick=()=>{if(r){C.centerButton.click();if(cena)cena.enquadrar({...camera,foco:[id]});}else cena?.enquadrar({...camera,foco:[id]});};
  acoes.append(iso,centro);ficha.append(acoes);posicionar();if(foco)ficha.querySelector('[data-f='+foco+']')?.focus({preventScroll:true});
 }
 function posicionar(){
  if(!C)return;const cheio=no3D(),mostra=C.grid.dataset.layout==='tres'?E.planes.axial.pane:principal();
  if(ficha)mostra.append(ficha);
  if(legenda)legenda.hidden=!cheio||!!proj||!legenda.children.length||!cena;
  if(doca){doca.hidden=!cheio||!cena||!!proj;docaP.hidden=!cheio||!proj;}
  if(!cheio){parar();if(pop&&!gravando())pop.hidden=true;}
  C.sceneName.textContent=proj?{mip:'MIP',minip:'MinIP',media:F('Média')}[proj.modo]:'3D';
 }
 function acao(k){
  if(!no3D())return false;if(proj||!cena)return true;
  if(k==='fit')cena.enquadrar({...modo.camera,...camera});else cena.magnify(k==='zoomIn'?1.25:.8);
  return true;
 }

 // --- doca --------------------------------------------------------------------------------------------------------
 function montarDoca(){
  doca=el('div','ec-doca');doca.setAttribute('role','toolbar');doca.setAttribute('aria-label',F('Controles do 3D'));doca.hidden=true;
  const pt=lingua().startsWith('pt');B.vistas={};
  for(const [k,nome,letra] of [['ant','anterior','A'],['post','posterior','P'],['esq','esquerda do paciente',pt?'E':'L'],['dir','direita do paciente',pt?'D':'R'],['sup','superior','S'],['inf','inferior','I']]){
   const b=el('button','',letra);b.type='button';b.dataset.vista=k;b.title=F(nome);b.setAttribute('aria-label',F(nome));b.onclick=()=>{mexeu=true;parar();cena.view(k);};doca.append(b);B.vistas[k]=b;
  }
  doca.append(el('hr'));
  B.girar=bt(doca,ICO.girar,F('Girar'),F('Girar'),()=>giro?parar():girar());B.girar.setAttribute('aria-pressed','false');
  B.explodir=bt(doca,ICO.explodir,F('Explodir'),F('Explodir'),separar);B.explodir.setAttribute('aria-pressed','false');B.explodir.dataset.fala='estudo.explodir';
  bt(doca,ICO.mip,'MIP',F('Projeção em MIP, MinIP ou média'),()=>projecao(true)).dataset.fala='estudo.projecao';
  B.sombra=bt(doca,ICO.sombra,F('Sombra'),F('Sombra'),()=>cena.sombra(!cena.estado.sombra));B.sombra.setAttribute('aria-pressed','false');
  doca.append(el('hr'));
  const l=el('label','',null),i=el('input');l.title=F('Opacidade do que está em volta');i.type='range';i.min=0;i.max=100;i.value=40;i.setAttribute('aria-label',l.title);
  i.oninput=()=>{volta=i.value/40;aplicarLogo();};l.append(el('span','ec-rot',F('Em volta')),i);doca.append(l,el('hr'));
  B.gravar=bt(doca,'',null,F('Gravar vídeo do 3D'),()=>{
   if(gravando()){pop.querySelector('.rce-rec').click();return;}
   pop.hidden=!pop.hidden;if(!pop.hidden)pop.querySelector('input[type=checkbox]')?.focus({preventScroll:true});
  },'ec-grava');
  B.gravar.innerHTML='<i></i>';B.gravarRot=el('span','ec-rot',F('Gravar vídeo'));B.gravar.append(B.gravarRot);B.gravar.setAttribute('aria-pressed','false');B.gravar.dataset.fala='estudo.video';
  C.sceneStage.append(doca);

  docaP=el('div','ec-doca');docaP.setAttribute('role','toolbar');docaP.setAttribute('aria-label',F('Projeção em MIP, MinIP ou média'));docaP.hidden=true;
  const troca=(campo,lista)=>{const bs=lista.map(([v,t])=>{const b=bt(docaP,'',null,t,()=>{proj[campo]=v;if(campo==='eixo')B.pos.value=lugar(v);projetar();});b.textContent=t;b.dataset[campo]=v;return b;});docaP.append(el('hr'));return bs;};
  B.projModo=troca('modo',[['mip','MIP'],['minip','MinIP'],['media',F('Média')]]);
  B.projEixo=troca('eixo',[[0,F('Axial')],[1,F('Coronal')],[2,F('Sagital')]]);
  const barra=(nome,min,max,passo)=>{const r=el('label','',nome),x=el('input');x.type='range';x.min=min;x.max=max;x.step=passo;x.setAttribute('aria-label',nome);r.append(x);docaP.append(r);x.oninput=()=>projetar();return x;};
  B.laje=barra(F('Laje'),1,120,1);B.laje.value=20;B.lajeV=el('output');B.lajeV.dir='ltr';B.laje.after(B.lajeV);B.pos=barra(F('Posição'),0,1000,1);docaP.append(el('hr'));
  bt(docaP,ICO.cubo,F('Voltar ao 3D'),F('Voltar ao 3D'),()=>projecao(false));C.sceneStage.append(docaP);
  janelaP=el('div','ec-proj');B.projImg=el('img');B.projImg.draggable=false;B.projMsg=el('p');B.projMsg.setAttribute('role','status');janelaP.append(B.projImg,B.projMsg);janelaP.hidden=true;C.sceneStage.insertBefore(janelaP,monta);
  janelaP.addEventListener('wheel',e=>{e.preventDefault();const n=E.planes[['axial','coronal','sagittal'][proj.eixo]].n;B.pos.value=Number(B.pos.value)+(e.deltaY>0?-1:1)*Math.max(1,3000/n);projetar();},{passive:false,signal});
 }
 function girar(){
  let antes=0;mexeu=true;B.girar.setAttribute('aria-pressed','true');
  const passo=t=>{
   if(!vivo()||!giro)return;
   if(antes&&!document.hidden){let a=camera.lao+(t-antes)*.022;cena.angles(a>180?a-360:a,camera.cra);}
   antes=t;giro=requestAnimationFrame(passo);
  };
  giro=requestAnimationFrame(passo);
 }
 function parar(){if(!giro)return;cancelAnimationFrame(giro);giro=0;B.girar.setAttribute('aria-pressed','false');}
 // GUARDA: as peças abrem para fora do quadro; a câmera recua junto e volta ao reunir, sem perder o zoom de quem olha.
 const afastar=v=>{cena.magnify((1+.4*separa)/(1+.4*v));separa=v;cena.explode(v);};
 function separar(){
  cancelAnimationFrame(separaRaf);const de=separa,ate=B.explodir.getAttribute('aria-pressed')==='true'?0:1,t0=performance.now();
  B.explodir.setAttribute('aria-pressed',String(!!ate));B.explodir.title=F(ate?'Reunir':'Explodir');B.explodir.setAttribute('aria-label',B.explodir.title);
  if(matchMedia('(prefers-reduced-motion: reduce)').matches){afastar(ate);return;}
  const passo=t=>{const k=Math.max(0,Math.min(1,(t-t0)/850));if(!vivo())return;afastar(de+(ate-de)*k*k*(3-2*k));if(k<1)separaRaf=requestAnimationFrame(passo);};
  separaRaf=requestAnimationFrame(passo);
 }
 function luz(s){
  const tem=s.luz==='estudo';B.sombra.setAttribute('aria-pressed',String(s.sombra));B.sombra.setAttribute('aria-disabled',String(!tem));B.sombra.disabled=!tem;
  B.sombra.title=tem?F('Sombra'):F('Esta estação mostra o 3D sem sombra.');
  if(s.luz==='sem'){monta.hidden=false;B.montaBarra.hidden=true;B.montaTexto.textContent=F('O 3D parou de responder. Abra o caso de novo.');doca.hidden=true;}
 }
 const gravando=()=>pop?.dataset.gravando==='true';
 function montarGravador(){
  pop=el('div','rce-camera ec-pop');pop.hidden=true;C.sceneStage.append(pop);
  video=window.RadaiContourScene.recorder(pop,cena,c=>{
   camera={lao:c.lao,cra:c.cra};const x=Math.round(c.lao),y=Math.round(c.cra),casa={ant:[0,0],post:[180,0],esq:[90,0],dir:[-90,0],sup:[180,90],inf:[0,-90]};
   for(const k in casa)B.vistas[k].setAttribute('aria-pressed',String(((x+360)%360===(casa[k][0]+360)%360||Math.abs(casa[k][1])===90)&&y===casa[k][1]));
  });
  const titulo=pop.querySelector('.rce-rec-title'),tempo=titulo.querySelector('output');
  new MutationObserver(()=>{
   const on=titulo.dataset.recording==='true';pop.dataset.gravando=String(on);B.gravar.setAttribute('aria-pressed',String(on));
   B.gravarRot.textContent=on?M('Parar %s',tempo.textContent):F('Gravar vídeo');B.gravarRot.classList.toggle('ec-rot',!on);B.gravar.title=on?F('Parar e salvar'):F('Gravar vídeo do 3D');B.gravar.setAttribute('aria-label',B.gravar.title);
  }).observe(titulo,{attributes:true,attributeFilter:['data-recording'],childList:true,subtree:true,characterData:true});
 }

 // --- projeção ----------------------------------------------------------------------------------------------------
 const lugar=eixo=>{const p=E.planes[['axial','coronal','sagittal'][eixo]];return Math.round(1000*p.index/Math.max(1,p.n-1));};
 function projecao(abre){
  if(abre){if(gravando())pop.querySelector('.rce-rec').click();if(pop)pop.hidden=true;parar();proj={modo:'mip',eixo:1};B.pos.value=lugar(1);B.projImg.removeAttribute('src');}
  else{proj=null;clearTimeout(projT);projCtl?.abort();URL.revokeObjectURL(B.projImg.src);}
  janelaP.hidden=!proj;posicionar();if(proj){projetar();docaP.querySelector('button').focus({preventScroll:true});}
 }
 function projetar(){
  for(const [campo,lista] of [['modo',B.projModo],['eixo',B.projEixo]])for(const b of lista)b.setAttribute('aria-pressed',String(b.dataset[campo]===String(proj[campo])));
  B.lajeV.textContent=B.laje.value+' mm';posicionar();
  clearTimeout(projT);projT=setTimeout(async()=>{
   projCtl?.abort();const ctl=projCtl=new AbortController();B.projMsg.textContent=B.projImg.src?'':F('Calculando a projeção…');
   const janela=C.windowControl.hidden?'auto':['auto','mediastino','pulmao','osso','cerebro'][Number(C.windowPresets.value)]||'auto';
   try{
    const r=await fetch('/api/estudo/projecao?'+new URLSearchParams({s:E.session.session,modo:proj.modo,eixo:proj.eixo,laje:B.laje.value,pos:B.pos.value/1000,janela}),{signal:ctl.signal});
    if(!r.ok)throw Error(erroDe(await r.json().catch(()=>null)));
    const url=URL.createObjectURL(await r.blob());if(ctl.signal.aborted||!proj){URL.revokeObjectURL(url);return;}
    const velha=B.projImg.src;B.projImg.src=url;B.projImg.alt=C.sceneName.textContent;B.projMsg.textContent='';if(velha)URL.revokeObjectURL(velha);
   }catch(e){if(e.name!=='AbortError'){B.projImg.removeAttribute('src');B.projMsg.textContent=e.message;}}
  },90);
 }

 // --- 3D ----------------------------------------------------------------------------------------------------------
 function avisar(texto,acao,ao){
  const c=el('div','ec-aviso'),p=el('p','',texto),x=el('button','','×');c.setAttribute('role','status');x.type='button';x.title=F('Fechar');x.setAttribute('aria-label',F('Fechar'));x.onclick=()=>c.remove();c.append(p);
  if(acao){const b=el('button','ec-ir',acao);b.type='button';b.onclick=ao;c.append(b);}c.append(x);B.avisos.append(c);
 }
 function sem3D(texto){monta.hidden=false;B.montaBarra.hidden=true;B.montaTexto.textContent=texto;posicionar();}
 function trocado(e){avisar(e.message,F('Abrir de novo'),()=>cfg.reabrir?.());}
 async function camaras(){
  if(!E.session.cardiac_study)return {meshes:[],curves:[]};
  try{return await pedir('/api/contour-edit/cardiac-study',chaves(),signal);}
  catch(e){if(e.name!=='AbortError'&&vivo())avisar(e.message);return {meshes:[],curves:[]};}
 }
 // --- o que já chegou
 function contar(){
  if(!vivo())return;
  const total=E.session.rois.length,cortes=Math.min(total,E.bits.size+E.bitsFailed.size),falta3D=carregando&&alvo3D>0,faltam=E.vol&&cortes<total;
  B.conta.hidden=!falta3D&&!faltam;clearTimeout(contaT);if(B.conta.hidden)return;
  const linhas=[];if(alvo3D)linhas.push(M('3D: %s de %s',num(feitas3D),num(alvo3D)));if(E.vol)linhas.push(M('Cortes: %s de %s',num(cortes),num(total)));
  B.contaTexto.textContent=linhas.join(' · ');B.contaBarra.max=alvo3D+total;B.contaBarra.value=feitas3D+cortes;contaT=setTimeout(contar,500);
 }
 const quadro=()=>cena.enquadrar(modo.camera);
 function somar(novas){
  for(const m of novas)malhas3D.set(String(m.roi),m);
  try{cena.update({session:E.session.session,meshes:[...malhas3D.values()],curves:curvas});}
  catch(e){for(const m of novas)malhas3D.delete(String(m.roi));throw e;}
  if(!pop){montarGravador();luz(cena.estado);}
  monta.hidden=true;posicionar();if(!mexeu&&!escolhida)quadro();
  if(escolhida&&novas.some(m=>String(m.roi)===escolhida))acender();
 }
 function ler(bytes,em,i){
  const pos=new Float32Array(bytes.slice(em,em+12*i.nv)),idx=new Uint32Array(bytes.slice(em+12*i.nv,em+12*(i.nv+i.nt)));
  if(pos.length!==3*i.nv||idx.length!==3*i.nt||!idx.every(k=>k<i.nv))throw Error('BAD_MESHES');
  return {pos,idx};
 }
 async function listar3D(conferir){
  for(;;){
   const r=await fetch('/api/estudo/malhas/lista?'+new URLSearchParams({s:E.session.session,...(conferir?{conferir:1}:{})}),{signal}),j=await r.json().catch(()=>null);
   if(r.status===202){if(j.feito>0)B.montaBarra.value=j.feito;await espera(700);if(!vivo())return null;continue;}
   if(!r.ok||!j){const e=Error(erroDe(j));e.codigo=j?.error;throw e;}
   return j;
  }
 }
 const donoDa=i=>{for(const [id,x] of roiDe)if(x.mesh===i.camada+':'+i.rotulo)return id;return estudo.so_ver.some(v=>v.id===i.chave)?i.chave:null;};
 // Primeiro o que está à vista, do maior ao menor; depois o resto. O que a pessoa liga no meio passa à frente.
 async function puxar(info){
  const falta=new Map(),tamanho=i=>Math.hypot(...i.max.map((v,j)=>v-i.min[j]));alvo3D=feitas3D=0;
  info.itens.forEach((i,n)=>{
   const id=donoDa(i);if(!id)return;alvo3D++;
   const geometry_revision=[info.conjunto,i.mascara_lida,i.nv,i.nt].join(':');
   if(malhas3D.get(id)?.geometry_revision===geometry_revision)feitas3D++;else falta.set(n,{...i,id,geometry_revision});
  });
  contar();
  while(falta.size){
   const ordem=[...falta].map(([n,i])=>[n,i,final(i.id)>0]).sort((a,b)=>b[2]-a[2]||tamanho(b[1])-tamanho(a[1])),lote=[];let nt=0;
   for(const [n,i,vista] of ordem){if(lote.length&&(lote.length>=16||nt+i.nt>160000||vista!==ordem[0][2]))break;lote.push([n,i]);nt+=i.nt;}
   const r=await fetch('/api/estudo/malhas/partes?'+new URLSearchParams({s:E.session.session,soma:info.soma,i:lote.map(l=>l[0])}),{signal});
   if(!r.ok){const j=await r.json().catch(()=>null),e=Error(erroDe(j));e.codigo=j?.error;throw e;}
   const bytes=await r.arrayBuffer();if(!vivo())return;
   let em=0;const novas=lote.map(([n,i])=>{const m={roi:i.id,color:corDe.get(i.id),geometry_revision:i.geometry_revision,...ler(bytes,em,i)};em+=12*(i.nv+i.nt);falta.delete(n);return m;});
   somar(novas);feitas3D+=novas.length;contar();await espera(ordem[0][2]?0:40);if(!vivo())return;
  }
 }
 async function tudo(conferir){
  for(let vez=0;;vez++){
   const info=await listar3D(conferir);if(!info)return null;
   try{await puxar(info);return info;}catch(e){if(e.codigo!=='MALHAS_NOVAS'||vez>4)throw e;}
  }
 }
 function densidades(){
  if(!cena||!estudo.sem_estudo&&!malhas3D.size)return;
  for(const {id,cor:color} of estudo.densidade)if(final(id)>0&&!malhas3D.has(id)&&!pedidas.has(id)){
   pedidas.add(id);if(malhas3D.size)dizer(F('Preparando a superfície pela densidade da TC.'));
   (async()=>{
    try{
     const r=await fetch('/api/estudo/densidade?'+new URLSearchParams({s:E.session.session,camada:id.split(':')[1]}),{signal});
     if(!r.ok)throw Error(erroDe(await r.json().catch(()=>null)));
     const bytes=await r.arrayBuffer(),n=new Uint32Array(bytes.slice(0,8));if(!vivo())return;
     if(!n[1])throw Error(F('Esta TC não tem densidade para montar essa superfície.'));
     const m={roi:id,color,geometry_revision:'tc',...ler(bytes,8,{nv:n[0],nt:n[1]})};pedidas.delete(id);somar([m]);dizer('');
    }catch(e){
     if(e.name==='AbortError'||!vivo())return;
     mudou.set(id,0);if(escolhida===id)soltar();else aplicar();pedidas.delete(id);
     const texto=e.message==='RESOURCE_LIMIT'?F('Este caso tem estruturas demais para o 3D desta estação.'):e.message;
     if(malhas3D.size)avisar(texto);else sem3D(texto);
    }
   })();
  }
 }
 async function reserva(coracao){
  const ids=[...roiDe.keys()].map(Number),ficaram=[];curvas=coracao.curves;if(coracao.meshes.length)somar(coracao.meshes);
  alvo3D=ids.length;feitas3D=0;
  for(const id of ids){
   const d=await pedir('/api/contour-edit/scene',{...chaves(),rois:[id],studio:ids},signal);if(!vivo())return ficaram;
   if(d.meshes[0])somar([d.meshes[0]]);else ficaram.push(nomeDe.get(String(id)));
   feitas3D++;contar();
  }
  return ficaram;
 }
 async function montar3D(){
  if(estudo.sem_estudo&&!estudo.densidade.length){sem3D(F('Em RM, o 3D precisa das estruturas segmentadas.'));E.planes.axial.pane.querySelector('.rce-promote')?.click();return;}
  try{cena=window.RadaiContourScene.create(C.sceneCanvas,{luz:'estudo',onState:s=>cena&&luz(s)});}
  catch(_){sem3D(F('O 3D precisa de WebGL.'));return;}
  E.sceneViewer=cena;aplicar();if(estudo.sem_estudo){B.explodir.style.display='none';return;}
  let ficaram=[],info=null;carregando=true;
  try{
   const vem=camaras(),juntar=c=>{if(!vivo())return;curvas=c.curves;if(c.meshes.length||curvas.length)somar(c.meshes);};
   if(modo.codigo==='cardiaco')juntar(await vem);
   try{info=await tudo();if(!info)return;}
   catch(e){if(e.codigo!=='MALHAS')throw e;ficaram=await reserva(await vem);}
   if(modo.codigo!=='cardiaco'||!curvas.length)juntar(await vem);
   if(info)ficaram=info.sem_malha.map(n=>nomeDe.get(donoDa(n))||n.nome);
  }catch(e){
   carregando=false;contar();
   if(e.name==='AbortError'||!vivo())return;
   sem3D({BAD_MESHES:F('Não foi possível montar o 3D deste estudo.'),REPEATED_ROI:F('Não foi possível montar o 3D deste estudo.'),RESOURCE_LIMIT:F('Este caso tem estruturas demais para o 3D desta estação.')}[e.message]||e.message);
   if(e.codigo==='TROCADO')trocado(e);return;
  }
  carregando=false;if(!vivo())return;
  contar();monta.hidden=true;posicionar();densidades();if(escolhida)acender();
  if(ficaram.length)avisar(M('Não aparecem no 3D: %s.',ficaram.join(', ')));
  if(!estudo.capa&&!escolhida)setTimeout(()=>{if(vivo())capa();},400);
  if(info)conferirMalhas(info.soma);
 }
 // GUARDA: o 3D sai antes de as camadas serem lidas. Só com todas lidas se sabe se outro programa mudou uma máscara depois da malha.
 async function conferirMalhas(soma){
  try{
   while(vivo()&&E.vol&&E.bits.size+E.bitsFailed.size<E.session.rois.length)await espera(1000);
   if(!vivo())return;
   const info=await listar3D(true);if(!info||info.soma===soma)return;
   carregando=true;try{await puxar(info);}catch(e){if(e.codigo!=='MALHAS_NOVAS')throw e;await tudo(true);}
  }catch(e){if(e.name==='AbortError'||!vivo())return;if(e.codigo==='TROCADO')trocado(e);else avisar(e.message);}
  finally{carregando=false;contar();}
 }
 // GUARDA: a cena não guarda o quadro; ler o canvas só vale na mesma tarefa em que ela desenhou. A pele nunca entra na capa.
 async function capa(){
  const o=C.sceneCanvas;if(!no3D()||proj||escolhida||giro||o.width<300||o.height<200)return;
  const m=['neuro','vascular','anatomia'].map(c=>estudo.modos.find(x=>x.codigo===c&&x.tem)).find(Boolean),mapa={...m.opacidades};
  for(const g of estudo.grupos)if(g.codigo==='pele')for(const id of g.estruturas)mapa[id]=0;
  cena.opacidades(mapa,{borda:false});cena.enquadrar(m.camera);
  const c=el('canvas');c.width=640;c.height=400;const g=c.getContext('2d'),k=Math.max(640/o.width,400/o.height),w=640/k,h=400/k;
  g.fillStyle='#04060b';g.fillRect(0,0,640,400);g.drawImage(o,(o.width-w)/2,(o.height-h)/2,w,h,0,0,640,400);
  aplicar({camera:true});
  try{await pedir('/api/estudo/capa',{...chaves(),png:c.toDataURL('image/png').split(',')[1]},signal);estudo.capa=true;cfg.aoCapa?.();}catch(_){}
 }

 // --- exportar ----------------------------------------------------------------------------------------------------
 function exportar(){
  if(!estudo||!E.initialReady||caixa)return;
  const marca=new Map(),dona=new Map(),blocos=[];let gravou=false,fazendo=0;
  for(const [a,l] of Object.entries(estudo.juntas))for(const b of l)dona.set(String(b),String(a));
  const d=caixa=el('dialog','ec-exp');d.setAttribute('translate','no');d.setAttribute('aria-label',F('Exportar RTSTRUCT'));
  const cab=el('div','ec-exp-cab'),topo=el('div'),x=el('button','','×'),filtro=el('div'),busca=el('input'),lista=el('div','ec-exp-lista'),pe=el('div','ec-exp-pe'),texto=el('div'),nao=el('button','',F('Cancelar')),sim=el('button','pri'),i=E.session.identity;
  texto.setAttribute('role','status');x.type=nao.type=sim.type='button';x.title=F('Fechar');x.setAttribute('aria-label',F('Fechar'));
  topo.append(el('h2','',F('Exportar RTSTRUCT')),el('span','',[i.patient_name,i.patient_id&&'ID '+i.patient_id].filter(Boolean).join(' · ')),x);
  busca.type='search';busca.placeholder=F('Achar estrutura');busca.setAttribute('aria-label',F('Achar estrutura'));filtro.append(busca);
  for(const [nome,regra] of [['O que está à vista',id=>final(id)>=.3],['Todas',()=>true],['Nenhuma',()=>false]]){const b=el('button','',F(nome));b.type='button';b.onclick=()=>{for(const [id,c] of marca)c.checked=regra(id);conferir();};filtro.append(b);}
  for(const g of estudo.grupos){
   const ids=grupos.find(q=>q.nome===F(g.nome)).ids.filter(id=>roiDe.has(id));if(!ids.length)continue;
   const f=el('fieldset'),l=el('label','g'),todo=el('input');todo.type='checkbox';l.append(todo,el('span','',F(g.nome)));f.append(l);f.setAttribute('aria-label',F(g.nome));
   todo.onchange=()=>{for(const id of ids)marca.get(id).checked=todo.checked;conferir();};
   const linhas=ids.map(id=>{
    const r=el('label'),c=el('input'),p=el('i');c.type='checkbox';c.checked=true;c.onchange=conferir;p.style.background=cor(id);r.title=roiDe.get(id).name;r.append(c,p,el('span','',nomeDe.get(id)));marca.set(id,c);f.append(r);return {r,nome:itens.get(id).nome};
   });
   lista.append(f);blocos.push({f,todo,ids,linhas});
  }
  busca.oninput=()=>{const q=semAcento(busca.value.trim());for(const b of blocos){let n=0;for(const l of b.linhas){l.r.hidden=!!q&&!l.nome.includes(q);n+=!l.r.hidden;}b.f.hidden=!n;}};
  const escolhidas=()=>[...marca].filter(([,c])=>c.checked).map(([id])=>Number(id));
  function conferir(){
   for(const [id,c] of marca){const a=marca.get(dona.get(id)),presa=!!a?.checked;if(presa)c.checked=true;c.disabled=!!fazendo||presa;c.title=presa?F('Vai junto com o Coração'):'';}
   for(const b of blocos){const n=b.ids.filter(id=>marca.get(id).checked).length;b.todo.checked=n===b.ids.length;b.todo.indeterminate=n>0&&n<b.ids.length;b.todo.disabled=!!fazendo;}
   const n=escolhidas().length;sim.disabled=!n||!!fazendo;sim.textContent=!n?F('Escolha uma estrutura'):n===1?F('Exportar 1 estrutura'):M('Exportar %s estruturas',num(n));
   for(const b of filtro.querySelectorAll('button'))b.disabled=!!fazendo;nao.disabled=x.disabled=!!fazendo;
  }
  function rodape(){
   const p=el('p'),[antes,depois]=F('Rascunho não aprovado. Vai para a pasta da série num arquivo novo, %s. O STUDY continua como está.').split('%s');
   p.append(antes,el('code','','RS_RadAI_ESTUDO_…'),depois||'');texto.replaceChildren(p);
   const mais=[dona.size?F('O Coração leva junto a PRV da descendente anterior.'):'',estudo.so_ver.some(v=>v.id.startsWith('coracao:'))?F('As câmaras e a linha da DA são só para ver e não entram.'):''].filter(Boolean);
   if(mais.length)p.append(' '+mais.join(' '));
  }
  async function gravar(){
   const rois=escolhidas();if(!rois.length||fazendo)return;
   const t0=Date.now(),p=el('p','',F('Gravando. Com muitas estruturas, pode levar alguns minutos.')),hora=el('span'),barra=el('progress');barra.setAttribute('aria-label',F('Gravando o RTSTRUCT'));hora.setAttribute('aria-hidden','true');p.append(' ',hora);texto.replaceChildren(p,barra);
   const conta=()=>{const s=Math.floor((Date.now()-t0)/1000);hora.textContent=Math.floor(s/60)+':'+String(s%60).padStart(2,'0');};conta();fazendo=setInterval(conta,1000);conferir();
   try{
    const r=await pedir('/api/estudo/exportar',{...chaves(),rois},signal);gravou=true;
    const certo=el('p','certo'),[a,b]=F('Gravado em %s').split('%s');certo.append(a,el('code','',r.arquivo),b||'');texto.replaceChildren(certo);
    sim.hidden=true;nao.textContent=F('Fechar');const pasta=el('button','',F('Abrir a pasta'));pasta.type='button';pasta.onclick=()=>pedir('/api/estudo/pasta',chaves(),signal).catch(e=>texto.append(el('p','erro',e.message)));nao.before(pasta);pasta.focus();
   }catch(e){
    if(e.name==='AbortError')return;
    const lista=e.dados?.estruturas;
    if(lista){
     const ul=el('ul');ul.append(...lista.map(f=>el('li','',(nomePorROI(f.nome)||f.nome)+': '+F(MOTIVO[f.motivo]||(/^nome repetido/.test(f.motivo)?'há outra com o mesmo nome':'o contorno não pôde ser gravado')))));
     texto.replaceChildren(el('p','erro',F('Nada foi gravado. Estas estruturas não entraram:')),ul);
    }else{
     texto.replaceChildren(el('p','erro',e.message));
     if(e.codigo==='TROCADO'){const b=el('button','',F('Abrir de novo'));b.type='button';b.onclick=()=>{d.close();cfg.reabrir?.();};texto.append(b);}
    }
   }finally{clearInterval(fazendo);fazendo=0;if(!gravou)conferir();else x.disabled=nao.disabled=false;}
  }
  x.onclick=nao.onclick=()=>d.close();sim.onclick=gravar;
  // GUARDA: durante a gravação a janela não fecha, nem com Esc: quem sai no meio não fica sabendo se o arquivo saiu.
  d.addEventListener('cancel',e=>{if(fazendo)e.preventDefault();});d.addEventListener('keydown',e=>{if(e.key==='Escape'){e.stopPropagation();if(fazendo)e.preventDefault();}});
  d.addEventListener('close',()=>{d.remove();caixa=null;cfg.origemExportar?.focus({preventScroll:true});});
  cab.append(topo,filtro);pe.append(texto,nao,sim);d.append(cab,lista,pe);document.body.append(d);rodape();conferir();d.showModal();busca.focus({preventScroll:true});
 }
 const nomePorROI=n=>{for(const [id,r] of roiDe)if(r.name===n)return nomeDe.get(id);return '';};

 // --- recados e teclas --------------------------------------------------------------------------------------------
 function dizer(texto,erro){
  if(!fala)return;const t=window.RadaiContourEditor.text;
  if(!erro&&(!texto||[t('ready'),t('busy'),t('loading'),t('select')].includes(texto))){if(!texto)fala.textContent='';return;}
  fala.textContent=texto;fala.dataset.erro=String(!!erro);clearTimeout(falaT);falaT=setTimeout(()=>{fala.textContent='';},erro?12000:7000);
 }
 function teclas(e){
  if(!vivo()||e.defaultPrevented||document.querySelector('dialog:modal')||e.ctrlKey||e.metaKey||e.altKey)return;
  const escrevendo=e.target.matches?.('textarea,[contenteditable=true],input:not([type=range],[type=checkbox])');
  if(e.key==='/'&&!escrevendo){e.preventDefault();B.busca.focus();B.busca.select();return;}
  if(e.key!=='Escape')return;
  if(C.closeMenu()){}
  else if(pop&&!pop.hidden&&!gravando()){pop.hidden=true;B.gravar.focus({preventScroll:true});}
  else if(e.target===B.busca&&B.busca.value){B.busca.value='';filtrar();}
  else if(escolhida){const volta=itens.get(escolhida).b;soltar();if(!document.activeElement||document.activeElement===document.body)volta.focus({preventScroll:true});}
  else if(proj)projecao(false);
  else if(C.grid.dataset.solo==='true')E.setLayout('grande');
  else return;
  e.preventDefault();
 }
 const leitura={montar,pintar,escolher,dizer,acao,disposicao:posicionar,
  ferramenta(k){cena?.interaction(k==='pan'?'pan':'orbit');},
  async abrir(){
   const r=await pedir('/api/estudo/abrir',{b:cfg.b,idioma:lingua(),exame:!!cfg.exame},signal);estudo=r.estudo;return r;
  },
  camada(roi,entrada){
   if(!entrada.altered)return;roi.altered=true;const v=itens.get(String(roi.id));if(!v||v.b.querySelector('em'))return;
   const m=el('em','','●');m.title=F('Alterada fora da Local Suite.');m.setAttribute('role','img');m.setAttribute('aria-label',m.title);v.b.append(m);if(escolhida===String(roi.id))pintarFicha();
  },
  pronto(){montar3D();contar();cfg.aoAbrir?.(E.session,estudo);return Promise.resolve();},
  recusou(){B.modos.hidden=true;cfg.aoRecusar?.();}};
 return {leitura,exportar,encerrar(){abortado=true;parar();clearTimeout(contaT);cancelAnimationFrame(separaRaf);cancelAnimationFrame(pintarRaf);clearTimeout(projT);projCtl?.abort();fora.abort();caixa?.close();caixa?.remove();}};
}
/* Abre o caso no editor de contornos em modo de leitura. Devolve {exportar, fechar}. */
function abrir(cfg){
 const caso=criar(cfg);let editor=null,fechado=false;
 window.RadaiContourEditor.open({inlineRoot:cfg.casa,b:cfg.b,source:'estudo',rs:'',leitura:caso.leitura,chooseSeries:cfg.escolher,chooseText:'Escolher outro caso',onClose:()=>caso.encerrar()}).then(E=>{editor=E;if(fechado)E.close(true);});
 return {exportar:caso.exportar,fechar(){
  fechado=true;caso.encerrar();if(!editor||editor.closed)return;
  // GUARDA: ocupado, o editor não fecha; a sessão aberta segura uma das duas vagas do servidor.
  const tenta=()=>{editor.close(true);if(!editor.closed)setTimeout(tenta,60);};tenta();
 }};
}
window.RadaiEstudoCaso={abrir,exame,quando,pedir,F,M,num,el,svg,ICO,semAcento};
})();
'''

JS_TELA = r'''
(function(){'use strict';
const {abrir,exame,quando,pedir,F,M,num,el,svg,ICO,semAcento}=window.RadaiEstudoCaso,$=id=>document.getElementById(id);
const MODOS={anatomia:'Anatomia',vascular:'Vascular',cardiaco:'Cardíaco',neuro:'Neuroanatomia'},CLICK='/contourlab/editor';
let casos=null,aberto=null,atual='',fila=[],lendo=0,capaVer=0;
const endereco=(b,modo,exame)=>'/estudo/caso'+(b?'?b='+encodeURIComponent(b)+(modo?'&modo='+modo:'')+(exame?'&exame=1':''):'');
const imagem=(b)=>'/api/estudo/capa?b='+encodeURIComponent(b)+(capaVer?'&v='+capaVer:'');
const linha=c=>[exame(c),c.cortes?M('%s cortes',num(c.cortes)):'',c.estruturas?M('%s estruturas',num(c.estruturas)):'',quando(c.quando||c.gravado)].filter(Boolean).join(' · ');

// --- escolha ------------------------------------------------------------------------------------------------------
function nada(titulo,texto,botoes){
 const n=el('div','ec-nada');n.innerHTML=svg(ICO.cubo);n.append(el('h2','',titulo));if(texto)n.append(el('p','',texto));
 const l=el('div');for(const [t,ao,pri] of botoes){const b=el(typeof ao==='string'?'a':'button','ec-bt'+(pri?' pri':''),t);if(typeof ao==='string')b.href=ao;else{b.type='button';b.onclick=ao;}l.append(b);}
 n.append(l);return n;
}
async function listar(){
 const casa=$('ec_casos');casa.setAttribute('aria-busy','true');
 if(!casos)window.uiCarregando?.(casa,true,F('Abrindo a lista de casos'));
 try{casos=(await pedir('/api/estudo/casos')).casos;}
 catch(_){window.uiCarregando?.(casa,false);casa.replaceChildren(nada(F('Não foi possível ler a lista de casos.'),'',[[F('Tentar de novo'),listar]]));casa.removeAttribute('aria-busy');return;}
 casa.removeAttribute('aria-busy');$('ec_filtro').hidden=!casos.length;
 if(!casos.length){
  casa.replaceChildren(nada(F('Nenhum caso pronto nesta estação'),F('O estudo aparece aqui quando a segmentação anatômica termina. Um caso de tórax leva perto de 50 minutos numa estação sem placa de vídeo; uma RM de crânio, cerca de 5.'),
   [[F('Rodar segmentação anatômica'),'/estudo/rodar',true],[F('Abrir um RTSTRUCT já pronto'),CLICK]]));return;
 }
 const grade=el('ul','ec-grade');
 for(const c of casos){c.li=el('li');grade.append(c.li);cartao(c);}
 const vazio=el('p','ec-vazia',F('Nenhum caso com essa busca.'));vazio.hidden=true;vazio.id='ec_semcaso';casa.replaceChildren(grade,vazio);
 fila=[...casos];completar();filtrar();
}
// O índice traz o ID e os números; o nome, a capa e a situação vêm da pasta de cada caso, dois por vez.
function completar(){
 while(lendo<2&&fila.length&&!aberto){
  const c=fila.shift();lendo++;
  pedir('/api/estudo/caso?b='+encodeURIComponent(c.b)).then(d=>{const {quando,estruturas}=c;Object.assign(c,d,{quando,estruturas,lido:true});if(!c.regioes)c.regioes=[];},()=>{c.lido=true;})
   .finally(()=>{lendo--;if(c.li?.isConnected){cartao(c);filtrar();}completar();});
 }
}
function cartao(c){
 const fora=!!c.situacao,n=el(fora?'div':'a','ec-cartao'+(fora?' fora':'')),capa=el('div','ec-capa'),d=el('div','ec-dados');n.setAttribute('translate','no');
 const semCapa=()=>capa.replaceChildren(el('span','',F('A capa aparece depois da primeira abertura')));
 if(c.capa){const i=el('img');i.alt='';i.loading='lazy';i.onerror=semCapa;i.src=imagem(c.b);capa.append(i);}else if(c.lido&&!fora)semCapa();
 d.append(el('b','',c.paciente||c.id||'—'),el('span','ec-id',c.id?'ID '+c.id:''),el('span','ec-exame',linha(c)));if(c.exame)n.title=c.exame;
 if(fora)d.append(el('span','ec-porque',c.situacao==='SEM_PASTA'?F('A pasta deste caso não está acessível.'):window.RadaiContourEditor.error(c.situacao)));
 else{
  const p=el('div','ec-pil');for(const m of c.modos||[])if(m!=='anatomia'&&MODOS[m])p.append(el('span','',F(MODOS[m])));if(p.children.length)d.append(p);
  n.href=endereco(c.b);n.onclick=e=>{if(e.ctrlKey||e.metaKey||e.shiftKey||e.button)return;e.preventDefault();ir(c.b);};
 }
 n.append(capa,d);const foco=c.li.contains(document.activeElement);c.li.replaceChildren(n);if(foco)n.focus({preventScroll:true});
}
function filtrar(){
 const q=semAcento($('ec_filtro').value.trim());let algum=false;
 for(const c of casos||[]){const sim=!q||semAcento([c.paciente,c.id,c.exame,c.serie,linha(c)].join(' ')).includes(q);c.li.hidden=!sim;algum=algum||sim;}
 if($('ec_semcaso'))$('ec_semcaso').hidden=algum;
}
$('ec_filtro').addEventListener('input',filtrar);

// --- aponte uma pasta ---------------------------------------------------------------------------------------------
let series=[],pedido=0,sabe=new Map(),pastaLida='';
const recado=(t,ruim)=>{const m=$('ec_msg');m.textContent=t?F(t):'';m.style.color=ruim?'var(--perigo)':'var(--text-dim)';};
function sondar(s){
 if(!sabe.has(s.b))sabe.set(s.b,pedir('/api/estudo/caso?b='+encodeURIComponent(s.b)).then(d=>d.situacao||'ABRE',()=>'SEM_ESTUDO').then(r=>{s.estudo=r;rotular();return r;}));
 return sabe.get(s.b);
}
function rotular(){
 for(const b of $('ec_lista').querySelectorAll('[data-ui-pasta-abrir]')){
  const s=series[Number(b.dataset.uiPastaAbrir)];if(!s||b.disabled||!s.estudo)continue;
  const t=F(s.estudo==='ABRE'?'Abrir o estudo':'Ver o exame');if(b.textContent!==t)b.textContent=t;
  if(s.estudo!=='ABRE'&&s.estudo!=='SEM_ESTUDO')b.title=window.RadaiContourEditor.error(s.estudo);
 }
}
async function escolherSerie(s){
 if(await sondar(s)==='ABRE'){ir(s.b);return;}
 passagem={pasta:pastaLida,uid:s.uid||''};ir(s.b,'',true);
}
let passagem=null;
function aoClickAI(){
 if(!passagem)return;
 try{sessionStorage.setItem('radai_ver_pasta',passagem.pasta);sessionStorage.setItem('radai_ver_uid',passagem.uid);}catch(_){}
 location.href=CLICK;
}
function varrer(){
 const p=$('ec_pasta').value.trim(),meu=++pedido;if(!p){recado('diga onde procurar',true);window.uiTremer?.($('ec_pasta'));return;}
 recado('');series=[];sabe.clear();pastaLida=p;$('ec_lista').hidden=true;$('ec_vazio').className='vr-vazio oculto';$('ec_sub_encontradas').className='vr-sub oculto';
 const mostrar=l=>{
  if(meu!==pedido)return;series=l||[];if(!series.length)return;$('ec_sub_encontradas').className='vr-sub';
  window.uiTabelaDaPasta('ec_lista',series,escolherSerie,-1);rotular();
 };
 window.uiVarrerLista({estado:'ec_est',uso:'verseg',chave:'estudo',pasta:p,dias:'ec_dias',pintar:mostrar,aoFim:l=>{
  if(meu!==pedido)return;mostrar(l);
  if(!series.length){const v=$('ec_vazio');v.replaceChildren(el('b','',F('Nenhuma TC ou RM nesta pasta')));v.className='vr-vazio';return;}
  const espera=series.filter(s=>s.b&&!s.recusa&&!s.carregando);const mais=()=>{const s=espera.shift();if(s&&meu===pedido)sondar(s).then(mais);};mais();mais();
 },aoErro:()=>{}});
}
window.ecProcurar=b=>{if(!window.uiExplorador)return recado('não consegui abrir o seletor de pastas',true);
 window.uiExplorador({titulo:'Escolher a pasta',origem:b||null,inicial:$('ec_pasta').value.trim(),aoUsar:c=>{if(c){$('ec_pasta').value=c;varrer();}}});};
$('ec_pasta').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();varrer();}});

// --- caso ---------------------------------------------------------------------------------------------------------
function cabeca(c){
 const mini=$('ec_mini');mini.replaceChildren();if(c.capa){const i=el('img');i.alt='';i.onerror=()=>i.remove();i.src=imagem(c.b);mini.append(i);}
 const q=$('ec_quem'),um=el('span'),b=el('b','',c.paciente||c.id||'');um.append(b,c.id?'ID '+c.id:'');q.replaceChildren(um,el('span','',linha({...c,estruturas:0})));
 $('ec_cartao').title=F('Escolher outro caso')+(c.exame?' · '+c.exame:'');
}
function ajustar(){
 const palco=$('editor_conteudo');if(!palco)return;
 const doca=matchMedia('(max-width:1100px)').matches&&document.querySelector('aside.radai-tarefas')?43:0;
 palco.style.height=Math.max(320,document.documentElement.clientHeight-palco.getBoundingClientRect().top-$('ec_pe').offsetHeight-doca-18)+'px';
}
function largar(){aberto?.fechar();aberto=null;$('editor_conteudo')?.remove();}
function mostrar(b,modo,exame){
 largar();atual=b||'';const caso=!!b;
 $('ec_escolha').hidden=caso;$('ec_cartao').hidden=!caso;$('ec_exportar').hidden=!caso||exame;$('ec_outro').hidden=caso&&!exame;
 $('ec_pe').textContent=caso?F('Estudo de anatomia. Rascunho sujeito a revisão médica; esta tela só mostra, não edita.'):F('Toda saída de IA é rascunho sujeito a revisão médica.');
 if(!caso){listar();window.radaiFala?.apresentar('tela.estudo_casos',()=>!atual);return;}
 scrollTo(0,0);
 const c=casos?.find(x=>x.b===b)||{b};cabeca(c);$('ec_exportar').disabled=true;
 pedir('/api/estudo/caso?b='+encodeURIComponent(b)).then(d=>{if(atual===b){Object.assign(c,{...d,quando:c.quando,regioes:c.regioes?.length?c.regioes:d.regioes,cortes:d.cortes||c.cortes});cabeca(c);}},()=>{});
 const casa=el('div','ec-palco');casa.id='editor_conteudo';$('ec_pe').before(casa);ajustar();window.uiLado?.('0');window.uiDireita?.('1',false);
 aberto=abrir({casa,b,modo,exame,clickAI:passagem?aoClickAI:null,escolher:()=>ir(''),reabrir:()=>mostrar(b,new URLSearchParams(location.search).get('modo')||'',exame),origemExportar:$('ec_exportar'),
  aoModo:m=>history.replaceState(history.state,'',endereco(b,m)),aoAbrir:(s,estudo)=>{
   $('ec_exportar').disabled=!!exame;c.regioes=estudo.regioes;c.cortes=s.shape[0];c.modalidade=s.identity.modality;c.paciente=s.identity.patient_name;c.id=s.identity.patient_id;if(atual===b)cabeca(c);},aoRecusar:()=>{$('ec_exportar').hidden=true;},
  aoCapa:()=>{capaVer=Date.now();c.capa=true;if(atual===b)cabeca(c);}});
}
function ir(b,modo,exame){if(b!==atual)history.pushState(null,'',endereco(b,modo,exame));mostrar(b,modo,exame);if(!b)$('ec_filtro').focus({preventScroll:true});}
function doEndereco(){const q=new URLSearchParams(location.search);mostrar(q.get('b')||'',q.get('modo')||'',q.get('exame')==='1');}
$('ec_cartao').onclick=()=>ir('');$('ec_exportar').onclick=()=>aberto?.exportar();
addEventListener('popstate',doEndereco);addEventListener('resize',ajustar);
document.fonts?.ready.then(ajustar);
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',doEndereco);else doEndereco();
})();
'''

PAGINA = u"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<title>Estudo de caso · Local Suite</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>@CSS_PASTA@
@CSS@</style></head><body><div class="wrap vr ec">
<div class="ec-topo">@CABECA@
<button type="button" class="ec-caso" id="ec_cartao" translate="no" hidden><span class="ec-mini" id="ec_mini"></span><span class="ec-quem" id="ec_quem"></span>@SETA@</button>
<span class="ec-vao"></span>
<a class="ec-bt" id="ec_outro" href="/estudo/rodar" hidden><span data-radai-frase>Segmentar outro caso</span></a>
<button type="button" class="ec-bt" id="ec_exportar" disabled hidden>@BAIXAR@<span data-radai-frase>Exportar RTSTRUCT</span></button></div>
<section class="ec-escolha" id="ec_escolha" hidden>@ABAS@
<input type="search" class="ec-filtro" id="ec_filtro" placeholder="Paciente, ID ou exame" aria-label="Paciente, ID ou exame" autocomplete="off" hidden></section>
<footer class="ec-pe" id="ec_pe" translate="no"></footer>
</div></body></html>"""


AJUDA = (
    u"Abra um caso em Nesta estação ou aponte uma pasta. O 3D e os três planos mostram as mesmas estruturas, com as mesmas cores.",
    u"Clique numa estrutura, na lista ou no 3D, para destacá-la, isolá-la ou mudar a opacidade. Os botões do alto trocam entre anatomia, vascular, cardíaco e neuroanatomia.",
    u"Esta tela só mostra. Para levar o contorno ao planejamento, use Exportar RTSTRUCT.",
    u"O estudo é um rascunho sujeito a revisão médica.",
)


def pagina():
    import radai_batch
    import radai_dicom_tools
    import radai_task_help
    import radai_ui
    import radai_view
    pasta = (radai_view.PASTA_HTML.replace(u"@FAV@", radai_ui.botao_favorita(u"ec_pasta"))
             .replace(u"@FILTRO@", radai_ui.filtro_de_data(u"ec_dias"))
             .replace(u'"vr_', u'"ec_').replace(u"vrProcurar", u"ecProcurar"))
    abas = radai_ui.abas_de_serie(u"ec_guias", [(u"estacao", u"Nesta estação", u'<div id="ec_casos"></div>'),
                                                (u"pasta", u"Aponte uma pasta", pasta)], padrao=u"estacao", cor_var=u"--mod-recon")
    pronta = (PAGINA.replace(u"@CSS_PASTA@", radai_view.CSS).replace(u"@CSS@", CSS + radai_task_help.CSS)
              .replace(u"@CABECA@", radai_ui.cabeca_de_funcao(u"", u"Estudo de caso", u"", radai_task_help.ajuda_da_tela(
                  u"Estudo de caso", AJUDA, radai_batch.figuras_da_ajuda("estudo_caso")), u"recon3d"))
              .replace(u"@SETA@", ICONE % u'<path d="m6 9 6 6 6-6"/>')
              .replace(u"@BAIXAR@", ICONE % u'<path d="M12 4v11M7 10l5 5 5-5M5 19.5h14"/>')
              .replace(u"@ABAS@", abas))
    # GUARDA: o editor entra antes destes dois; a tela usa o que ele deixa na janela.
    return radai_dicom_tools.aplicar(pronta).replace(u"</body>", u"<script>%s%s%s</script></body>" % (radai_task_help.JS, JS_CASO, JS_TELA))
