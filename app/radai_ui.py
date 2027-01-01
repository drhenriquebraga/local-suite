# -*- coding: utf-8 -*-

TOKENS = u"""
:root{
 --ui-topo:60px;
 --ui-lado:56px;
 --ui-dir:280px; --ui-dir-recolhida:44px;
 --bg-0:#060d1a; --bg-1:#0a1120; --panel:#0c1322; --panel-2:#0f1729;
 --line:#1e293b; --line-strong:#2a3a55;
 --text:#e6edf7; --text-muted:#a3b1c6; --text-dim:#72829b;
 --accent:#4DA3FF; --accent-line:#2a3d57; --accent-fraco:rgba(77,163,255,.14);
 --ok:#12873F; --ok-txt:#fff; --aviso:#E8A33D; --perigo:#E96A5C;
 --success:#5BC57F; --warn:#E1B23B;
 --mono:'JetBrains Mono',ui-monospace,'Cascadia Mono',Consolas,monospace;
 --r-sm:5px; --r-md:6px; --r-lg:8px; --r-xl:10px; --r-2xl:12px;
 --r-pill:999px;
 --marca-grad:linear-gradient(90deg,#4DA3FF 0%,#3DD9F0 48%,#9D8BFF 100%);
 --nome-grad:linear-gradient(100deg,#66c4ff 0%,#7da4f8 48%,#b49aec 100%);
 --mod-auto:#4DA3FF;   --mod-auto-fraco:rgba(77,163,255,.14);
 --mod-bridge:#9D8BFF; --mod-bridge-fraco:rgba(124,92,255,.14);
 --mod-recon:#31D0AA;  --mod-recon-fraco:rgba(49,208,170,.14);
 --mod-nidus:#E39B4F;  --mod-nidus-fraco:rgba(227,155,79,.14);
 --mod-nidus-b:#7FD1D6;
 --mod-elastic:#8FA9F2;  --mod-elastic-fraco:rgba(143,169,242,.14);
 --mod-elastic-b:#F2B5D4;
 --mod-bolus:#B5D65A;  --mod-bolus-fraco:rgba(181,214,90,.14);
 --mod-bolus-txt:#101a06;
 --font-display:Inter,system-ui,'Segoe UI',Arial,sans-serif;
 --font-mono:Consolas,'SF Mono',Menlo,monospace;
 --sombra:0 10px 28px rgba(0,0,0,.55);
 --fundo-perigo:#160a08; --borda-perigo:#552b23;
 --fundo-aviso:#1c1608;  --borda-aviso:#4a3a18;
 --fundo-ok:#0d1a12;     --borda-ok:#24422f;
 --ui-painel-abre:400ms; --ui-painel-fecha:350ms;
 --ui-painel-curva:cubic-bezier(.22,1,.36,1); --ui-painel-desfoque:2px;
 --img-fundo:#000000; --img-texto:#e6edf7; --img-texto-fraco:#a3b1c6;
 --linha:#1e293b;                    /* apelido antigo, ainda citado em telas */
 --txt:var(--text); --txt-fraco:var(--text-muted); --fraco:var(--text-muted);
 --fundo-2:var(--panel-2); --bg-2:var(--panel-2); --linha-fraca:var(--line);
}
:root[data-tema="claro"]{
 --bg-0:#f4f6fa; --bg-1:#eef1f7; --panel:#ffffff; --panel-2:#f7f9fc;
 --line:#d9e0ea; --line-strong:#bcc7d6;
 --text:#16202e; --text-muted:#4a5b70; --text-dim:#566377;
 --accent:#0B62C6; --accent-line:#9fc3ea; --accent-fraco:rgba(11,98,198,.10);
 --ok:#137a39; --ok-txt:#fff; --aviso:#8a5a05; --perigo:#B4382B;
 --success:#137a39; --warn:#8a5a05;
 --mod-auto:#0B62C6;   --mod-auto-fraco:rgba(11,98,198,.10);
 --mod-bridge:#6A4FD8; --mod-bridge-fraco:rgba(106,79,216,.10);
 --mod-recon:#0B6E59;  --mod-recon-fraco:rgba(11,110,89,.10);
 --mod-nidus:#8A4E12;  --mod-nidus-fraco:rgba(138,78,18,.10);
 --mod-nidus-b:#176A6F;
 --mod-elastic:#3C56A8;  --mod-elastic-fraco:rgba(60,86,168,.10);
 --mod-elastic-b:#A03A6E;
 --mod-bolus:#4F6B12;  --mod-bolus-fraco:rgba(79,107,18,.10);
 --mod-bolus-txt:#ffffff;
 --sombra:0 10px 28px rgba(22,32,46,.16);
 --fundo-perigo:#fdeceb; --borda-perigo:#e8b4ae;
 --fundo-aviso:#fdf4e2;  --borda-aviso:#e0c78a;
 --fundo-ok:#eaf6ee;     --borda-ok:#a9d6ba;
 --img-fundo:#000000; --img-texto:#e6edf7; --img-texto-fraco:#a3b1c6;
 --linha:#d9e0ea;
 --nome-grad:linear-gradient(105deg,#176eaa 0%,#4f5fb8 50%,#7353b8 100%);
}
"""

CASCA = u"""
html,body{background:var(--bg-0);color:var(--text);
 font-family:var(--font-display,Inter,system-ui,'Segoe UI',Arial,sans-serif)}
body{padding-top:var(--ui-topo) !important}
:where(a){color:var(--accent)}

.rc-topo,.ui-topo{position:fixed;top:0;left:0;right:0;height:var(--ui-topo);
 z-index:30;display:flex;align-items:center;gap:12px;padding:0 18px;margin:0;
 border-bottom:1px solid var(--line);background:var(--panel-2);
 box-sizing:border-box;flex-wrap:nowrap;min-width:0}
.rc-topo .dir,.ui-topo .dir{margin-left:auto;display:flex;gap:9px;
 align-items:center;flex:0 0 auto}

.rc-topo .rc-marca,.ui-topo .rc-marca{display:flex !important;
 align-items:baseline;font-size:16px;font-weight:700;white-space:nowrap}
.rc-topo .rc-seta,.ui-topo .rc-seta{display:inline !important;
 color:var(--text-dim);font-size:14px}
.rc-topo .rc-tela,.ui-topo .rc-tela{display:inline-block !important;
 font-size:14px;color:var(--text-muted);font-weight:500;white-space:nowrap;
 overflow:hidden;text-overflow:ellipsis;min-width:0;flex:0 1 auto}
.rc-topo .rc-voltar,.ui-topo .rc-voltar{display:inline-block !important}

.ui-icone{display:grid;place-items:center;width:32px;height:32px;
 border-radius:var(--r-lg);border:1px solid var(--line);background:var(--panel);
 color:var(--text-muted);font-size:14px;line-height:1;text-decoration:none;
 cursor:pointer;flex:0 0 auto;box-sizing:border-box}
.ui-icone:hover{border-color:var(--accent);color:var(--accent)}
.ui-icone:focus-visible{outline:2px solid var(--accent);outline-offset:2px}

.ui-volta{display:inline-flex;align-items:center;gap:7px;height:34px;
 padding:0 13px;border-radius:var(--r-lg);text-decoration:none;
 border:1px solid var(--accent);background:var(--accent-fraco,rgba(77,163,255,.14));
 color:var(--accent);font-size:13.5px;font-weight:600;line-height:1;
 cursor:pointer;flex:0 0 auto;box-sizing:border-box;white-space:nowrap}
.ui-volta:hover{background:var(--accent);color:var(--bg-1,#0a1120);
 border-color:var(--accent)}
.ui-volta:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.ui-volta,.rc-topo .rc-voltar,.ui-topo .rc-voltar{color:#e8c680;border:1px solid #b59458;background:transparent;transition:background-color .18s,color .18s,transform .18s}
.ui-volta:hover,.rc-topo .rc-voltar:hover,.ui-topo .rc-voltar:hover,.ui-volta:focus-visible{background:#ddbd7f;color:#211a11;border-color:#ddbd7f;transform:translateY(-1px)}
@media(prefers-reduced-motion:reduce){.ui-volta,.rc-topo .rc-voltar,.ui-topo .rc-voltar{transition:none;transform:none}}
.ui-volta .v-seta{font-size:16px;line-height:1}
@media (max-width:760px){.ui-volta .v-txt{display:none}
 .ui-volta{padding:0 9px}}

.rc-topo .radai-lang .lista,.ui-topo .radai-lang .lista{z-index:1000}
.radai-menu{top:var(--ui-topo) !important}
.radai-tarefas{top:var(--ui-topo) !important}

body[data-tela="inicio"] .rc-topo .rc-marca,
body[data-tela="inicio"] .ui-topo .rc-marca{display:none !important}
body[data-tela="inicio"] .rc-topo .rc-seta,
body[data-tela="inicio"] .ui-topo .rc-seta,
body[data-tela="inicio"] .rc-topo .rc-tela,
body[data-tela="inicio"] .ui-topo .rc-tela{display:none !important}

body[data-tela="inicio"] .rc-capa h1{font-size:50px;letter-spacing:-.032em}
@media (max-width:700px){
 body[data-tela="inicio"] .rc-capa h1{font-size:36px}
}

@media (max-width:900px){
 body{padding-top:0 !important}
 .rc-topo,.ui-topo{position:static;height:auto;padding:11px 14px;
  flex-wrap:wrap;overflow:visible}
 .radai-menu,.radai-tarefas{top:auto !important}
}
"""

PASSOS = u"""
.ps-cx{background:var(--panel);border:1px solid var(--line);
 border-radius:var(--r-xl);padding:18px 20px;margin:0 0 14px}
.ps-cab{cursor:pointer;user-select:none;display:flex;align-items:center;
 gap:12px;font-size:18px;font-weight:650;letter-spacing:-.01em;margin:0;
 padding:2px 0 12px;border-bottom:1px solid var(--line);
 transition:color .12s;color:var(--text)}
.ps-num{display:inline-flex;align-items:center;justify-content:center;
 width:32px;height:32px;border-radius:var(--r-md);
 font-family:var(--font-display);font-size:17px;font-weight:800;
 line-height:1;background:var(--accent-fraco);color:var(--accent);
 border:1px solid var(--accent-line);flex:0 0 auto}
.ps-cab .ps-sub{font-weight:400;font-size:12.5px;color:var(--text-dim)}

.ps-seta{margin-left:auto;flex:0 0 auto;display:inline-grid;place-items:center;
 width:30px;height:30px;border-radius:var(--r-md);font-size:22px;line-height:1;
 color:var(--text-dim);transition:transform .16s,color .12s,background .12s}
.ps-cab:hover{color:var(--accent)}
.ps-cab:hover .ps-seta{color:var(--accent);background:var(--accent-fraco)}
.ps-cx.fechado > .ps-cab{border-bottom:none;padding-bottom:2px}
.ps-cx.fechado > .ps-cab .ps-seta{transform:rotate(-90deg)}
.ps-cx.fechado > .ps-corpo{display:none}
.ps-cx > .ps-corpo{padding-top:14px}

.ps-cx.inativo{opacity:.55}
.ps-cx.inativo > .ps-cab{cursor:default}
.ps-cx.inativo .ps-num{background:transparent;color:var(--text-dim);
 border-color:var(--line)}
.ps-cx.inativo .ps-seta{visibility:hidden}

@keyframes ps-abriu{from{border-color:var(--accent)}to{border-color:var(--line)}}
.ps-cx.abriu{animation:ps-abriu 1.1s ease-out}
"""

MOVIMENTO = u"""

.ui-esqueleto{position:relative;overflow:hidden;border-radius:var(--r-md,6px);
 background:var(--panel-2,#0f1729);min-height:14px}
.ui-esqueleto::after{content:"";position:absolute;inset:0;
 transform:translateX(-100%);
 background:linear-gradient(90deg,transparent,
  var(--line-strong,#2a3a55),transparent);
 animation:uiVarre 1.25s ease-in-out infinite}
@keyframes uiVarre{to{transform:translateX(100%)}}
.ui-esq-l{height:12px;margin:0 0 9px}
.ui-esq-l:nth-child(2){width:86%}
.ui-esq-l:nth-child(3){width:72%}
.ui-esq-l:nth-child(4){width:91%}
.ui-esq-l:last-child{margin-bottom:0}

.ui-gira{display:inline-block;width:13px;height:13px;border-radius:999px;
 border:2px solid var(--line-strong,#2a3a55);
 border-top-color:var(--accent,#4DA3FF);
 animation:uiGira .85s linear infinite;vertical-align:-2px}
@keyframes uiGira{to{transform:rotate(360deg)}}
.ui-feito{display:inline-grid;place-items:center;width:13px;height:13px;
 border-radius:999px;background:var(--success,#5BC57F);
 color:var(--bg-0,#060d1a);font-size:9px;line-height:1;
 animation:uiNasce .34s cubic-bezier(.34,1.56,.64,1) both;vertical-align:-2px}
@keyframes uiNasce{from{transform:scale(.2);opacity:0}to{transform:none;opacity:1}}
.ui-falhou{background:var(--perigo,#E96A5C)}

.ui-brilho{animation:uiBrilho .9s ease-out}
@keyframes uiBrilho{
 0%{background:var(--accent-fraco,rgba(77,163,255,.14));
    box-shadow:0 0 0 3px var(--accent-fraco,rgba(77,163,255,.14))}
 100%{background:transparent;box-shadow:none}}

.ui-badge{display:inline-grid;place-items:center;min-width:17px;height:17px;
 padding:0 5px;border-radius:999px;font:700 10px/1 var(--font-display,inherit);
 background:var(--accent,#4DA3FF);color:var(--bg-0,#060d1a)}
.ui-badge.zero{display:none}
.ui-badge.subiu{animation:uiPulsa .5s cubic-bezier(.34,1.56,.64,1)}
@keyframes uiPulsa{0%{transform:scale(1)}45%{transform:scale(1.28)}
 100%{transform:scale(1)}}

@keyframes uiPainelEntra{from{transform:translateX(var(--ui-painel-curso,0px));
 opacity:0;filter:blur(var(--ui-painel-desfoque,2px))}}
@keyframes uiPainelSai{to{transform:translateX(var(--ui-painel-curso,0px));
 opacity:0;filter:blur(var(--ui-painel-desfoque,2px))}}
@keyframes uiPainelDesvela{from{clip-path:inset(0 var(--ui-painel-corte,0px) 0 0)}
 to{clip-path:inset(0 0 0 0)}}
@keyframes uiPainelVela{from{clip-path:inset(0 0 0 0)}
 to{clip-path:inset(0 var(--ui-painel-corte,0px) 0 0)}}

@media (prefers-reduced-motion:reduce){
 .ui-esqueleto::after{animation:none;display:none}
 .ui-gira{animation:none}
 .ui-feito{animation:none}
 .ui-brilho{animation:none}
 .ui-badge.subiu{animation:none}
}
"""


CONTROLES = u"""
input[type="checkbox"]:where(:not([role="switch"]):not(.ui-check-nativo)){
 -webkit-appearance:none;appearance:none;box-sizing:border-box;
 display:inline-grid;place-content:center;vertical-align:middle;
 width:16px;height:16px;min-width:16px;padding:0;cursor:pointer;
 border:1.5px solid var(--line-strong,#2a3a55);border-radius:4px;
 background:var(--panel-2,#0f1729);color:var(--ok-txt,#fff);
 transition:background-color 150ms cubic-bezier(.22,1,.36,1),
            border-color 150ms cubic-bezier(.22,1,.36,1),
            transform 150ms cubic-bezier(.22,1,.36,1)}
input[type="checkbox"]:where(:not([role="switch"]):not(.ui-check-nativo))::before{
 content:"";width:8px;height:4.5px;margin-top:-2px;box-sizing:content-box;
 border-left:2px solid currentColor;border-bottom:2px solid currentColor;
 transform:rotate(-45deg);clip-path:inset(0 100% 0 0);
 transition:clip-path 350ms cubic-bezier(.22,1,.36,1)}
input[type="checkbox"]:where(:not([role="switch"]):not(.ui-check-nativo)):checked{
 background:var(--ui-check-cor,var(--accent,#4DA3FF));
 border-color:var(--ui-check-cor,var(--accent,#4DA3FF))}
input[type="checkbox"]:where(:not([role="switch"]):not(.ui-check-nativo)):checked::before{
 clip-path:inset(0 0 0 0)}
input[type="checkbox"]:where(:not([role="switch"]):not(.ui-check-nativo)):active{
 transform:scale(.92)}
input[type="checkbox"]:where(:not([role="switch"]):not(.ui-check-nativo)):focus-visible{
 outline:2px solid var(--accent,#4DA3FF);outline-offset:2px}
input[type="checkbox"]:where(:not([role="switch"]):not(.ui-check-nativo)):disabled{
 opacity:.45;cursor:not-allowed}

:is(button.pri,.ui-bt.pri,.rv-pri,.ui-verde){position:relative;overflow:hidden;
 transition:border-color .12s,background .12s,color .12s,
            transform .14s ease,box-shadow .14s ease}
:is(button.pri,.ui-bt.pri,.rv-pri,.ui-verde):not(:disabled):not(.desligado):not([aria-disabled="true"]):hover{
 transform:translateY(-1px);box-shadow:0 6px 18px rgba(21,163,74,.32)}
:is(button.pri,.ui-bt.pri,.rv-pri,.ui-verde):not(:disabled):not(.desligado):not([aria-disabled="true"]):active{
 transform:none;box-shadow:none}

@media (prefers-reduced-motion:reduce){
 input[type="checkbox"]:where(:not([role="switch"]):not(.ui-check-nativo)),
 input[type="checkbox"]:where(:not([role="switch"]):not(.ui-check-nativo))::before{
  transition:none}
 input[type="checkbox"]:where(:not([role="switch"]):not(.ui-check-nativo)):active{
  transform:none}
 :is(button.pri,.ui-bt.pri,.rv-pri,.ui-verde){transition:none}
 :is(button.pri,.ui-bt.pri,.rv-pri,.ui-verde):hover{transform:none !important}
 :is(button.pri,.ui-bt.pri,.rv-pri,.ui-verde)::after{animation:none !important;
  display:none !important}
}
"""


TRANSICOES = u"""

.ui-pnl-veu{position:fixed;inset:0;z-index:5000;display:none;
 background:rgba(4,8,16,.62);backdrop-filter:blur(2px);
 align-items:flex-start;justify-content:center;padding:8vh 20px 20px;
 opacity:0;transition:opacity .18s ease}
.ui-pnl-veu.on{display:flex}
.ui-pnl-veu.vis{opacity:1}
.ui-pnl{width:100%;max-width:620px;background:var(--panel,#0c1424);
 border:1px solid var(--line-strong,#2a3a55);border-radius:var(--r-xl,12px);
 box-shadow:var(--sombra,0 18px 48px rgba(0,0,0,.5));color:var(--text,#e7eefc);
 overflow:hidden;
 display:grid;grid-template-rows:0fr;
 transform:translateY(-8px);
 transition:grid-template-rows .26s cubic-bezier(.22,1,.36,1),
            transform .26s cubic-bezier(.22,1,.36,1)}
.ui-pnl-veu.vis .ui-pnl{grid-template-rows:1fr;transform:none}
.ui-pnl>.dentro{min-height:0;overflow:hidden}

.ui-pnl-veu.debaixo{align-items:flex-end;justify-content:center;padding:0}
.ui-pnl-veu.debaixo .ui-pnl{max-width:560px;border-radius:16px 16px 0 0;
 border-bottom:0;max-height:88vh;
 transform:translateY(26px);
 box-shadow:0 -18px 48px rgba(0,0,0,.52)}
.ui-pnl-veu.debaixo.vis .ui-pnl{transform:none}
.ui-pnl-veu.debaixo .ui-pnl::before{content:"";display:block;width:38px;
 height:4px;border-radius:99px;background:var(--line-strong,#2a3a55);
 margin:10px auto 0}
@media (prefers-reduced-motion:reduce){
 .ui-pnl-veu.debaixo .ui-pnl{transform:none}
}
.ui-pnl .pnl-cab{display:flex;align-items:center;gap:10px;
 padding:15px 18px 0;font:600 15px/1.35 var(--font-display,inherit)}
.ui-pnl .pnl-cab .ic{color:var(--accent,#4DA3FF);font-size:17px;flex:0 0 auto}
.ui-pnl .pnl-corpo{padding:11px 18px 4px;font-size:13px;line-height:1.62;
 color:var(--text-muted,#a8b8d4);max-height:46vh;overflow:auto}
.ui-pnl .pnl-corpo p{margin:0 0 9px}
.ui-pnl .pnl-corpo p:last-child{margin-bottom:0}
.ui-pnl .pnl-corpo b{color:var(--text,#e7eefc);font-weight:600}
.ui-pnl .pnl-corpo ul{margin:0 0 9px;padding-left:19px}
.ui-pnl .pnl-corpo li{margin:0 0 4px}
.ui-pnl .pnl-corpo code{font-family:var(--font-mono,monospace);
 color:var(--text,#e7eefc)}
.ui-pnl .pnl-bts{display:flex;gap:9px;justify-content:flex-end;
 flex-wrap:wrap;padding:13px 18px 16px}

.ui-sino{position:relative;display:inline-grid;place-items:center;margin:0;padding:0;
 width:30px;height:30px;border-radius:var(--r-md,6px);
 border:1px solid transparent;background:transparent;cursor:pointer;
 color:var(--text-dim,#72829b);font-size:15px;line-height:1;
 transition:color .12s,border-color .12s}
.ui-sino:hover{color:var(--accent,#4DA3FF);
 border-color:var(--line-strong,#2a3a55)}
.ui-sino .n{position:absolute;top:-5px;right:-5px;min-width:17px;height:17px;
 padding:0 3px;border-radius:999px;
 font:700 10px/13px var(--font-display,inherit);text-align:center;
 background:var(--success,#5BC57F);color:var(--bg-0,#060d1a);
 border:2px solid var(--bg-0,#060d1a);box-sizing:border-box}
.ui-sino.visto .n{background:var(--line-strong,#2a3a55);color:var(--text,#e7eefc)}
.ui-sino[data-n="0"] .n{display:none}
.ui-sino[aria-expanded="true"]{color:var(--accent,#4DA3FF);border-color:var(--accent,#4DA3FF);
 background:var(--accent-fraco,rgba(77,163,255,.14))}
.ui-sino:focus-visible{outline:2px solid var(--accent,#4DA3FF);outline-offset:2px}
.ui-sino .ui-ponto{--ui-ponto-cor:var(--aviso,#E8A33D);top:auto;right:auto;bottom:0;left:0}
.ui-avisos h3{margin:10px 0 3px;font:600 11.5px/1.4 var(--font-display,inherit);color:var(--text-muted,#a3b1c6)}
.ui-avisos h3:first-child{margin-top:0}
.ui-avisos ul{list-style:none;margin:0 -8px;padding:0;display:grid;gap:2px}
.ui-aviso{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;margin:0;padding:7px 8px;border-radius:var(--r-md,6px);
 font:500 12.5px/1.35 var(--font-display,inherit)}
.ui-aviso.novo{background:var(--accent-fraco,rgba(77,163,255,.14))}
.ui-aviso .ic{flex:0 0 15px;align-self:flex-start;display:grid;place-items:center;height:17px;color:var(--aviso,#E8A33D)}
.ui-aviso .ic .ui-ic{margin:0;width:15px;height:15px}
.ui-aviso .anel{width:9px;height:9px;box-sizing:border-box;border:2px solid;border-radius:50%}
.ui-aviso .txt{flex:1 1 calc(100% - 23px);min-width:0}
.ui-aviso .tit{font-weight:600;overflow-wrap:anywhere}
.ui-aviso .ent-sub{margin:0;font-size:11.5px;color:var(--text-muted,#a3b1c6);overflow-wrap:anywhere;
 display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}
.ui-aviso .bts{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:6px;margin-inline-start:auto}
.ui-avisos .ui-bt{margin:0;padding:5px 11px;font-size:12px}
.ui-avisos .ui-bt:focus-visible{outline:2px solid var(--accent,#4DA3FF);outline-offset:2px}
.ui-avisos .vazio{margin:4px 0 0;color:var(--text-muted,#a3b1c6);font-size:12.5px}
.ui-avisos .rodape{position:sticky;bottom:-12px;margin:10px -14px -12px;padding:10px 14px 12px;text-align:end;
 background:var(--panel,#0c1322);border-top:1px solid var(--line-strong,#2a3a55)}
.ui-sino.bateu{animation:uiSinoBate .62s cubic-bezier(.36,.07,.19,.97)}
.ui-sino.bateu .n{animation:uiNasce .34s cubic-bezier(.34,1.56,.64,1) both}
@keyframes uiSinoBate{0%,100%{transform:rotate(0)}
 15%{transform:rotate(13deg)}30%{transform:rotate(-11deg)}
 45%{transform:rotate(8deg)}60%{transform:rotate(-5deg)}
 75%{transform:rotate(2deg)}}

.ui-abas{position:relative;display:inline-flex;gap:2px;padding:3px;
 border-radius:var(--r-md,6px);background:var(--panel-2,#0f1729);
 border:1px solid var(--line-strong,#2a3a55)}
.ui-abas .marca{position:absolute;top:3px;bottom:3px;left:0;width:0;
 border-radius:calc(var(--r-md,6px) - 2px);background:var(--accent,#4DA3FF);
 transition:transform .24s cubic-bezier(.22,1,.36,1),width .24s
            cubic-bezier(.22,1,.36,1);pointer-events:none}
.ui-abas button{position:relative;z-index:1;border:0;background:transparent;
 color:var(--text-muted,#a8b8d4);cursor:pointer;padding:6px 14px;
 font:500 12.5px/1.2 var(--font-display,inherit);border-radius:4px;
 white-space:nowrap;transition:color .18s}
.ui-abas button[aria-selected="true"]{color:var(--bg-0,#060d1a);font-weight:600}
.ui-abas button:focus-visible{outline:2px solid var(--accent,#4DA3FF);
 outline-offset:2px}
.ui-abas-fonte,.ui-avisos .leitor{position:absolute;width:1px;height:1px;padding:0;margin:-1px;
 overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}

.ui-morf{opacity:0;visibility:hidden;transform:translateY(-6px) scale(.97);
 transform-origin:top left;
 transition:opacity .16s ease,transform .18s cubic-bezier(.22,1,.36,1),
            visibility 0s linear .18s}
.ui-morf.on{opacity:1;visibility:visible;transform:none;
 transition:opacity .16s ease,transform .18s cubic-bezier(.22,1,.36,1),
            visibility 0s}

.ui-shimmer{background:linear-gradient(90deg,
  var(--text-muted,#a8b8d4) 0%,var(--text-muted,#a8b8d4) 38%,
  var(--text,#e7eefc) 50%,
  var(--text-muted,#a8b8d4) 62%,var(--text-muted,#a8b8d4) 100%);
 background-size:250% 100%;
 -webkit-background-clip:text;background-clip:text;color:transparent;
 animation:uiShimmer 2.4s linear infinite}
@keyframes uiShimmer{from{background-position:130% 0}to{background-position:-30% 0}}

.ui-revelar{animation:uiRevela .34s cubic-bezier(.22,1,.36,1) both}
@keyframes uiRevela{from{opacity:0;transform:translateY(6px)}
 to{opacity:1;transform:none}}
.ui-revelar-lista>*{animation:uiRevela .34s cubic-bezier(.22,1,.36,1) both}
.ui-revelar-lista>*:nth-child(1){animation-delay:0ms}
.ui-revelar-lista>*:nth-child(2){animation-delay:34ms}
.ui-revelar-lista>*:nth-child(3){animation-delay:68ms}
.ui-revelar-lista>*:nth-child(4){animation-delay:102ms}
.ui-revelar-lista>*:nth-child(5){animation-delay:136ms}
.ui-revelar-lista>*:nth-child(n+6){animation-delay:170ms}

.ui-ponto-alvo{position:relative}
.ui-ponto{position:absolute;top:-3px;right:-3px;width:9px;height:9px;
 border-radius:50%;background:var(--ui-ponto-cor,var(--perigo,#E96A5C));pointer-events:none;
 box-shadow:0 0 0 2px var(--panel-2,#0f1729);
 animation:uiNasce .34s cubic-bezier(.34,1.56,.64,1) both}
.ui-ponto::after{content:"";position:absolute;inset:0;border-radius:50%;
 background:var(--ui-ponto-cor,var(--perigo,#E96A5C));
 animation:uiPontoOnda 1.2s cubic-bezier(.22,1,.36,1) .34s 2 both}
@keyframes uiPontoOnda{from{transform:scale(1);opacity:.55}
 to{transform:scale(2.8);opacity:0}}

@media (prefers-reduced-motion:reduce){
 .ui-pnl-veu{transition:none}
 .ui-pnl{transition:none;grid-template-rows:1fr;transform:none}
 .ui-sino.bateu{animation:none}
 .ui-sino.bateu .n{animation:none}
 .ui-abas .marca{transition:none}
 .ui-morf{transition:none}
 .ui-shimmer{animation:none;background:none;-webkit-background-clip:border-box;
  background-clip:border-box;color:var(--text-muted,#a8b8d4)}
 .ui-revelar{animation:none}
 .ui-revelar-lista>*{animation:none}
 .ui-ponto{animation:none}
 .ui-ponto::after{animation:none;display:none}
}
"""


AJUDA = u"""
.ui-conexao{position:fixed;left:0;right:0;top:0;z-index:99999;
 padding:10px 16px;font-size:13px;line-height:1.55;
 background:var(--aviso);color:var(--bg-0);
 box-shadow:0 2px 12px rgba(0,0,0,.35)}
.ui-conexao.ok{background:var(--success);color:var(--bg-0)}
.ui-conexao b{font-weight:700}
.ui-conexao-nota{display:block;margin-top:3px;font-size:11.5px;opacity:.82}
.ui-ajuda{display:inline-grid;place-items:center;width:17px;height:17px;
 border-radius:50%;border:1px solid var(--line-strong);color:var(--text-dim);
 font-size:11px;font-weight:600;cursor:help;position:relative;vertical-align:2px;
 margin-left:6px;font-family:var(--font-display);flex:0 0 auto}
.ui-ajuda:hover,.ui-ajuda:focus{border-color:var(--accent);color:var(--accent);
 outline:none}
.ui-ajuda .ui-balao,.ui-balao-flutuante{display:block;opacity:0;visibility:hidden;
 transform:translateY(-6px) scale(.97);transform-origin:top left;
 transition:opacity .16s ease,transform .18s cubic-bezier(.22,1,.36,1),
            visibility 0s linear .18s;
 position:absolute;left:0;top:23px;z-index:60;
 width:min(430px,72vw);padding:11px 13px;border-radius:var(--r-lg);
 border:1px solid var(--line-strong);background:var(--panel);
 color:var(--text-muted);font-size:12px;line-height:1.55;font-weight:400;
 text-align:left;box-shadow:var(--sombra);cursor:auto;letter-spacing:0;
 text-transform:none;white-space:normal}
.ui-balao-flutuante{position:fixed!important;z-index:6500!important;opacity:1!important;visibility:visible!important;transform:none!important;max-height:70vh;overflow:auto}
.ui-ajuda[data-ui-flutuante] .ui-balao{visibility:hidden!important;opacity:0!important}
.ui-ajuda .ui-balao p{margin:0 0 9px}
.ui-ajuda .ui-balao p:last-child{margin-bottom:0}
.ui-ajuda .ui-balao b{color:var(--text);font-weight:600}
.ui-ajuda .ui-balao code{font-family:var(--font-mono);color:var(--text)}
.ui-ajuda:hover .ui-balao,.ui-ajuda:focus .ui-balao,
.ui-ajuda:focus-within .ui-balao{opacity:1;visibility:visible;transform:none;
 transition:opacity .16s ease,transform .18s cubic-bezier(.22,1,.36,1),
            visibility 0s}
/* GUARDA: fechado, o balão não tem altura; senão ele estica a rolagem da página. */
.ui-ajuda:not(:hover):not(:focus):not(:focus-within) .ui-balao{
 max-height:0 !important;padding-top:0 !important;padding-bottom:0 !important;
 border-top-width:0 !important;border-bottom-width:0 !important;overflow:hidden !important;
 transition:opacity .16s ease,transform .18s cubic-bezier(.22,1,.36,1),
            visibility 0s linear .18s,max-height 0s linear .18s,
            padding 0s linear .18s,border-width 0s linear .18s}
.ui-ajuda.dir .ui-balao{left:auto;right:0;transform-origin:top right}
@media (prefers-reduced-motion:reduce){
 .ui-ajuda .ui-balao{transition:none;transform:none}
}
@media (max-width:600px){
 .ui-ajuda .ui-balao,.ui-ajuda.dir .ui-balao{position:fixed;left:16px;
  right:16px;top:auto;width:auto;max-height:60vh;overflow:auto;
  transform-origin:top center}
}
"""

BOTOES = u"""
button.btn,.ui-bt{display:inline-flex;align-items:center;justify-content:center;gap:7px;
 background:var(--panel-2);border:1px solid var(--line-strong);
 color:var(--text);border-radius:var(--r-md);padding:8px 14px;font-size:12.5px;
 font-family:var(--font-display);cursor:pointer;text-decoration:none;
 line-height:1.2;transition:border-color .12s,background .12s,color .12s}
button.btn:hover,.ui-bt:hover{border-color:var(--accent);color:var(--accent)}
button.btn:disabled,.ui-bt:disabled,.ui-bt.desligado{opacity:.4;cursor:not-allowed}
.ui-bt:disabled:hover,.ui-bt.desligado:hover{border-color:var(--line-strong);
 color:var(--text)}
button.btn.pri,.ui-bt.pri{background:var(--ok);border-color:var(--ok);color:var(--ok-txt);
 font-weight:600}
.ui-bt.pri:hover{filter:brightness(1.12);color:var(--ok-txt)}
.ui-bt.perigo{border-color:var(--perigo);color:var(--perigo)}
.ui-bt.perigo:hover{background:rgba(233,106,92,.12)}
.ui-bt.lig{background:var(--ok);border-color:var(--ok);color:var(--ok-txt);
 font-weight:600}

input[type=text],input[type=number],input[type=search],input[type=password],
textarea,select{background:var(--panel-2);color:var(--text);
 border:1px solid var(--line-strong);border-radius:var(--r-md);
 padding:8px 10px;font-size:13px;font-family:var(--font-mono);
 box-sizing:border-box}
input[type=text]:focus,input[type=number]:focus,textarea:focus,select:focus{
 outline:none;border-color:var(--accent)}
input::placeholder,textarea::placeholder{color:var(--text-dim)}
input[type=text]:disabled,select:disabled{opacity:.5}

.ui-veu{display:none;position:fixed;inset:0;z-index:4000;
 background:rgba(4,8,16,.72);align-items:center;justify-content:center;padding:24px}
.ui-veu.on{display:flex}
.ui-cx{background:var(--panel);border:1px solid var(--line-strong);
 border-radius:var(--r-xl);max-width:520px;width:100%;padding:20px 22px;
 color:var(--text);box-shadow:var(--sombra);font-size:13.5px;line-height:1.6}
.ui-cx h3{margin:0 0 10px;font-size:16px;display:flex;align-items:center;gap:9px}
.ui-cx h3 .ic{color:var(--aviso);font-size:17px}
.ui-cx .motivo{background:var(--fundo-aviso);border:1px solid var(--borda-aviso);
 border-left:3px solid var(--aviso);border-radius:0 var(--r-lg) var(--r-lg) 0;
 padding:10px 13px;margin:0 0 14px;color:var(--text-muted);font-size:12.5px}
.ui-cx .bts{display:flex;gap:9px;justify-content:flex-end;flex-wrap:wrap}
"""

MARCA_TEMA = u"radai-tema-js"

TEMAS = (u"claro", u"escuro", u"sistema")

TEMA_PADRAO = u"escuro"

TEMA_JS = u"""
<script id="radai-tema-js">
(function(){
 var CHAVE = 'radai_tema', VALE = {claro: 1, escuro: 1, sistema: 1};
 var raiz = document.documentElement, guardado = null, mq = null;
 try{ mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: light)') : null }
 catch(e){ mq = null }
 function escolha(){
  try{ var v = localStorage.getItem(CHAVE); if(VALE[v]) return v }catch(e){}
  return VALE[guardado] ? guardado : 'escuro';
 }
 function efetivo(v){
  // GUARDA: a tela que so existe escura (a porta) se declara em data-tema-fixo, e a escolha nao a alcanca.
  var fixo = raiz.getAttribute('data-tema-fixo');
  if(fixo === 'claro' || fixo === 'escuro') return fixo;
  if(v === 'sistema') return (mq && mq.matches) ? 'claro' : 'escuro';
  return v;
 }
 function pintar(){
  var v = escolha(), t = efetivo(v);
  raiz.setAttribute('data-tema', t);
  raiz.setAttribute('data-tema-escolha', v);
  return t;
 }
 function avisar(){
  var d = {tema: raiz.getAttribute('data-tema'), escolha: escolha()};
  try{ window.dispatchEvent(new CustomEvent('radai-tema', {detail: d})) }
  catch(e){
   try{ var ev = document.createEvent('CustomEvent');
        ev.initCustomEvent('radai-tema', false, false, d); window.dispatchEvent(ev) }catch(x){}
  }
 }
 window.uiTemaEscolha = escolha;
 window.uiTema = function(t){
  if(t && VALE[t]){
   guardado = t;
   try{ localStorage.setItem(CHAVE, t) }catch(e){}
  }
  var v = pintar();
  if(t) avisar();
  return v;
 };
 pintar();
 function seguirOSistema(){ if(escolha() === 'sistema'){ pintar(); avisar() } }
 if(mq){
  if(mq.addEventListener) mq.addEventListener('change', seguirOSistema);
  else if(mq.addListener) mq.addListener(seguirOSistema);
 }
 window.addEventListener('storage', function(ev){
  if(!ev || ev.key === CHAVE || ev.key === null){ pintar(); avisar() }
 });
})();
</script>
"""

JS = u"""
<script id="radai-ui-js">
(function(){
 function el(id){ return document.getElementById(id) }

 window.uiTexto = function(alvo, frase){
  if(!alvo) return;
  alvo.textContent = frase;
  try{ alvo.removeAttribute('data-radai-t'); alvo.removeAttribute('data-radai-tr') }catch(e){}
 };
 window.uiHTML = function(alvo, html){
  if(!alvo) return;
  alvo.innerHTML = html;
  try{
   alvo.removeAttribute('data-radai-t'); alvo.removeAttribute('data-radai-tr');
   var m = alvo.querySelectorAll('[data-radai-t]');
   for(var i = 0; i < m.length; i++) m[i].removeAttribute('data-radai-t');
  }catch(e){}
 };
 window.psAbrir = function(id, piscar){
  var c = el(id); if(!c) return;
  c.classList.remove('inativo');
  if(!c.classList.contains('fechado')) return;
  c.classList.remove('fechado');
  if(piscar){ c.classList.add('abriu');
   setTimeout(function(){ c.classList.remove('abriu') }, 1200); }
 };
 window.psFechar = function(id){ var c=el(id); if(c) c.classList.add('fechado') };

 window.uiFimDoNome = function(no){
  var fim = no.getAttribute('data-ls-fim');
  if(!fim || no.querySelector('.ls-fim')) return;
  var t = no.textContent, i = t.lastIndexOf(fim);
  if(i < 0) return;
  var s = document.createElement('span');
  s.className = 'ls-fim';
  s.textContent = fim;
  no.textContent = t.slice(0, i);
  no.appendChild(s);
  if(i + fim.length < t.length)
   no.appendChild(document.createTextNode(t.slice(i + fim.length)));
 };
 document.addEventListener('DOMContentLoaded', function(){
  Array.prototype.forEach.call(document.querySelectorAll('[data-ls-fim]'), function(no){
   window.uiFimDoNome(no);
   // GUARDA: o tradutor troca o texto do nome inteiro e leva o span junto; o observador o devolve.
   if(window.MutationObserver) new MutationObserver(function(){ window.uiFimDoNome(no) })
    .observe(no, {childList: true, characterData: true, subtree: true});
  });
 });

 function psPeloEndereco(){
  try{
   var id = (location.hash || '').replace(/^#/, '');
   if(!id) return;
   var c = document.getElementById(id);
   if(!c || !c.classList.contains('ps-cx')) return;
   window.psAbrir(id, true);
   c.scrollIntoView({block:'start'});
  }catch(e){}
 }
 window.addEventListener('hashchange', psPeloEndereco);
 document.addEventListener('DOMContentLoaded', psPeloEndereco);
 document.addEventListener('click', function(ev){
  var h = ev.target.closest && ev.target.closest('.ps-cab'); if(!h) return;
  if(ev.target.closest('.ui-ajuda')) return;
  var cx = h.parentNode;
  if(cx.classList.contains('inativo')) return;
  cx.classList.toggle('fechado');
 });
 document.addEventListener('keydown', function(ev){
  if(ev.key !== 'Enter' && ev.key !== ' ') return;
  var h = ev.target.closest && ev.target.closest('.ps-cab'); if(!h) return;
  ev.preventDefault(); h.click();
 });

 window.uiPorQue = function(titulo, motivo, acao){
  var v = el('ui-veu'); if(!v) return;
  el('ui-veu-tit').textContent = titulo || 'Nada aconteceu';
  el('ui-veu-motivo').innerHTML = motivo || '';
  el('ui-veu-acao').innerHTML = (acao && acao.href)
   ? '<a class="ui-bt pri" href="' + acao.href + '">' + (acao.texto || 'Ir') + '</a>'
   : '';
  v.classList.add('on');
 };
 document.addEventListener('click', function(e){
  var v = el('ui-veu'); if(!v) return;
  if(e.target === v || (e.target.closest && e.target.closest('#ui-veu-fechar')))
   v.classList.remove('on');
 });
 document.addEventListener('keydown', function(e){
  if(e.key !== 'Escape') return;
  var v = el('ui-veu'); if(v) v.classList.remove('on');
 });

 function ssLer(k){ try{ return sessionStorage.getItem(k) }catch(e){ return null } }
 function ssGravar(k, v){
  try{ if(v === null) sessionStorage.removeItem(k); else sessionStorage.setItem(k, v) }catch(e){}
 }
 function semMovimento(){
  try{ return !!(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) }
  catch(e){ return false }
 }
 function painelMs(nome, padrao){
  try{
   var t = getComputedStyle(document.documentElement).getPropertyValue(nome);
   var n = parseFloat(t);
   if(isFinite(n) && n >= 0) return /ms\\s*$/.test(t) ? n : n * 1000;
  }catch(e){}
  return padrao;
 }
 function fixo(sel){
  var e = document.querySelector(sel);
  try{ return !!e && getComputedStyle(e).position === 'fixed' }catch(err){ return false }
 }
 function depoisDoPrimeiroQuadro(f){
  function vai(){ requestAnimationFrame(function(){ requestAnimationFrame(f) }) }
  if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', vai);
  else vai();
 }

 var DIR_USUARIO = 'radai_dir_usuario', DIR_VISTA = 'radai_dir_vista';
 var dirT = 0, dirPronta = false;
 function dirFechada(){
  var c = document.documentElement.classList;
  return c.contains('dir-recolhida') || c.contains('dir-fechando');
 }
 function dirAvisar(){
  try{ document.dispatchEvent(new CustomEvent('radai:dir', {detail: {recolhida: dirFechada()}})) }
  catch(e){}
 }
 function dirAplicar(v, anima){
  var r = document.documentElement, c = r.classList;
  var mexe = !!anima && !semMovimento() && fixo('.radai-tarefas');
  if(v === '1' && c.contains('dir-fechando') && mexe) return v;
  if(v === '0' && c.contains('dir-abrindo')) return v;
  var antes = dirFechada();
  clearTimeout(dirT);
  c.remove('dir-abrindo'); c.remove('dir-fechando');
  if(v === '1'){
   if(!antes && mexe){
    c.add('dir-fechando');
    dirT = setTimeout(function(){
     c.remove('dir-fechando'); c.add('dir-recolhida'); dirAvisar();
    }, painelMs('--ui-painel-fecha', 350));
   } else c.add('dir-recolhida');
  } else {
   c.remove('dir-recolhida');
   if(antes && mexe){
    void r.offsetWidth;
    c.add('dir-abrindo');
    dirT = setTimeout(function(){ c.remove('dir-abrindo') },
                      painelMs('--ui-painel-abre', 400) + 50);
   }
  }
  ssGravar(DIR_VISTA, v === '1' ? 'recolhida' : 'aberta');
  dirAvisar();
  return v;
 }
 function dirQuer(){
  var u = ssLer(DIR_USUARIO);
  if(u === 'aberta') return '0';
  if(u === 'recolhida') return '1';
  return document.documentElement.getAttribute('data-dir-sozinha') === '1' ? '0' : '1';
 }
 window.uiDireita = function(forcar, deMao){
  try{
   var r = document.documentElement, v;
   if(forcar === undefined){
    // GUARDA: alterna pelo estado da TELA, e não pelo guardado: a tela que nasceu recolhida abre no primeiro clique.
    v = dirFechada() ? '0' : '1';
    deMao = true;
   } else v = (String(forcar) === '1') ? '1' : '0';
   // GUARDA: o estado de partida é da casca; pedido de script enquanto a página carrega não o desfaz.
   if(!deMao && document.readyState === 'loading') return dirFechada() ? '1' : '0';
   if(deMao){
    ssGravar(DIR_USUARIO, v === '1' ? 'recolhida'
             : (r.getAttribute('data-dir-sozinha') === '1' ? null : 'aberta'));
   }
   return dirAplicar(v, dirPronta);
  }catch(e){ return '0' }
 };
 (function(){
  var r = document.documentElement;
  if(!r.hasAttribute('data-dir-sozinha')){ ssGravar(DIR_VISTA, 'recolhida'); dirPronta = true; return }
  // GUARDA: nasce como o servidor mandou (recolhida); só abre antes do primeiro quadro se a tela anterior da aba já a mostrava aberta, senão abre animada depois dele.
  dirAplicar(dirQuer() === '0' && ssLer(DIR_VISTA) === 'aberta' ? '0' : '1', false);
  depoisDoPrimeiroQuadro(function(){
   dirPronta = true;
   if(dirQuer() === '0' && dirFechada()) dirAplicar('0', true);
  });
  window.addEventListener('pageshow', function(ev){
   if(!ev || !ev.persisted) return;
   var q = dirQuer();
   if(q !== (dirFechada() ? '1' : '0')) dirAplicar(q, true);
  });
 })();
 window.uiConexao = function(ok, detalhe){
  try{
   var f = document.getElementById('uiConexao');
   if(!f){
    if(ok) return;                      // nada a mostrar, e nada a criar
    f = document.createElement('div');
    f.id = 'uiConexao';
    f.className = 'ui-conexao';
    document.body.appendChild(f);
   }
   if(ok){
    if(f.dataset.caiu === '1'){
     f.className = 'ui-conexao ok';
     f.textContent = 'conexão com o programa restabelecida';
     setTimeout(function(){ if(f.parentNode) f.parentNode.removeChild(f) }, 2500);
    } else if(f.parentNode){
     f.parentNode.removeChild(f);
    }
    return;
   }
   f.dataset.caiu = '1';
   f.className = 'ui-conexao';
   f.innerHTML = '<b>O programa não está respondendo.</b> '
     + '<span>Isso costuma ser trabalho pesado em curso — uma varredura, uma série sendo aberta. A tela volta sozinha quando ele terminar.</span>'
     + '<span class="ui-conexao-nota"><span>O programa roda em segundo plano, sem janela. Se isto durar mais que alguns minutos, o log está em Configurações › Diagnóstico.</span>'
     + (detalhe ? ' (' + detalhe + ')' : '') + '</span>';
  }catch(e){}
 };

 var LADO = 'radai_trilho_aberto', ladoT = 0, ladoPronto = false;
 function ladoAberto(){
  var r = document.documentElement;
  return r.getAttribute('data-trilho') === 'aberto' && !r.classList.contains('lado-fechando');
 }
 function ladoRotulo(v){
  var b = document.getElementById('ladoDobra');
  if(!b) return;
  var rot = (v === '1') ? 'recolher o menu' : 'expandir o menu';
  b.setAttribute('title', rot);
  b.setAttribute('aria-label', rot);
  b.setAttribute('aria-expanded', (v === '1') ? 'true' : 'false');
 }
 function ladoAplicar(v, anima){
  var r = document.documentElement, c = r.classList;
  var mexe = !!anima && !semMovimento() && fixo('.radai-menu');
  if(v === '0' && c.contains('lado-fechando') && mexe) return v;
  if(v === '1' && c.contains('lado-abrindo')) return v;
  var antes = ladoAberto();
  clearTimeout(ladoT);
  c.remove('lado-abrindo'); c.remove('lado-fechando');
  if(v === '1'){
   r.setAttribute('data-trilho', 'aberto');
   if(!antes && mexe){
    void r.offsetWidth;
    c.add('lado-abrindo');
    ladoT = setTimeout(function(){ c.remove('lado-abrindo') },
                       painelMs('--ui-painel-abre', 400) + 50);
   }
  } else if(antes && mexe){
   c.add('lado-fechando');
   ladoT = setTimeout(function(){
    c.remove('lado-fechando'); r.removeAttribute('data-trilho');
   }, painelMs('--ui-painel-fecha', 350));
  } else r.removeAttribute('data-trilho');
  ladoRotulo(v);
  return v;
 }
 window.uiLado = function(forcar){
  try{
   var v;
   if(forcar === undefined){
    v = ladoAberto() ? '0' : '1';
    try{ localStorage.setItem(LADO, v) }catch(e){}
   } else v = (String(forcar) === '1') ? '1' : '0';
   return ladoAplicar(v, ladoPronto);
  }catch(e){ return '0' }
 };
 function veioDaPorta(){
  try{
   var n = performance.getEntriesByType('navigation')[0];
   if(n && n.type && n.type !== 'navigate') return false;
   if(!document.referrer) return false;
   var de = new URL(document.referrer);
   return de.origin === location.origin && (de.pathname === '/' || de.pathname === '/suite')
          && location.pathname !== '/' && location.pathname !== '/suite';
  }catch(e){ return false }
 }
 (function(){
  var salvo = '0';
  try{ salvo = (localStorage.getItem(LADO) === '1') ? '1' : '0' }catch(e){}
  // GUARDA: vinda da porta, a barra esquerda nasce recolhida e se expande depois do primeiro quadro; recarregar ou voltar não repete.
  var daPorta = veioDaPorta();
  ladoAplicar(daPorta ? '0' : salvo, false);
  depoisDoPrimeiroQuadro(function(){
   ladoPronto = true;
   ladoRotulo(ladoAberto() ? '1' : '0');
   var menu = document.querySelector('.radai-menu');
   if(menu && daPorta){
    try{ localStorage.setItem(LADO, '1') }catch(e){}
    ladoAplicar('1', true);
   } else if(menu && menu.hasAttribute('data-trilho-ramo')){
    ladoAplicar('1', false);
   }
  });
 })();

 var _pnlFoco = null;
 window.uiPrenderFoco = function(caixa, e){
  try{
   if(!caixa || !e || e.key !== 'Tab') return;
   var fs = Array.prototype.filter.call(caixa.querySelectorAll(
     'button,[href],input,select,textarea,[tabindex]'), function(x){
      if(x.disabled || x.getAttribute('tabindex') === '-1') return false;
      var r = x.getBoundingClientRect();
      return r.width > 0 && r.height > 0 && getComputedStyle(x).visibility !== 'hidden';
     });
   if(!fs.length){ e.preventDefault(); return }
   var i = fs.indexOf(document.activeElement);
   if(e.shiftKey){
    if(i <= 0){ e.preventDefault(); fs[fs.length - 1].focus() }
   } else if(i < 0 || i === fs.length - 1){
    e.preventDefault(); fs[0].focus();
   }
  }catch(err){}
 };
 function _pnlMonta(){
  var v = document.getElementById('ui-pnl-veu');
  if(v) return v;
  v = document.createElement('div');
  v.className = 'ui-pnl-veu';
  v.id = 'ui-pnl-veu';
  v.innerHTML = '<div class="ui-pnl" role="dialog" aria-modal="true"'
    + ' aria-labelledby="ui-pnl-tit"><div class="dentro">'
    + '<div class="pnl-cab"><span class="ic" aria-hidden="true">&#9679;</span>'
    + '<span id="ui-pnl-tit"></span></div>'
    + '<div class="pnl-corpo" id="ui-pnl-corpo"></div>'
    + '<div class="pnl-bts"><button type="button" class="ui-bt"'
    + ' id="ui-pnl-nao"></button>'
    + '<button type="button" class="ui-bt pri" id="ui-pnl-sim"></button>'
    + '</div></div></div>';
  document.body.appendChild(v);
  return v;
 }
 function _pnlFecha(v){
  v.classList.remove('vis');
  setTimeout(function(){ v.classList.remove('on') }, 200);
  try{ if(_pnlFoco && _pnlFoco.focus) _pnlFoco.focus() }catch(e){}
  _pnlFoco = null;
 }
 window.uiPainel = function(o){
  o = o || {};
  var v = _pnlMonta();
  var tit = document.getElementById('ui-pnl-tit');
  var corpo = document.getElementById('ui-pnl-corpo');
  var sim = document.getElementById('ui-pnl-sim');
  var nao = document.getElementById('ui-pnl-nao');
  _pnlFoco = document.activeElement;
  window.uiTexto(tit, o.titulo || 'Confirmar');
  if(o.html){ corpo.innerHTML = o.html; }
  else {
   corpo.textContent = '';
   String(o.corpo == null ? '' : o.corpo).split(String.fromCharCode(10))
    .forEach(function(linha){
     var p = document.createElement('p');
     p.textContent = linha;
     corpo.appendChild(p);
    });
  }
  window.uiTexto(sim, o.ok || 'Confirmar');
  window.uiTexto(nao, o.cancelar || 'Cancelar');
  sim.className = 'ui-bt ' + (o.perigo ? 'perigo' : 'pri');
  nao.style.display = o.so_ok ? 'none' : '';
  v.classList.toggle('debaixo', !!o.debaixo);
  function fim(qual){
   _pnlFecha(v);
   try{ if(qual && o.aoSim) o.aoSim(); }catch(e){}
   try{ if(!qual && o.aoNao) o.aoNao(); }catch(e){}
  }
  sim.onclick = function(){ fim(true) };
  nao.onclick = function(){ fim(false) };
   var gestoNoVeu = false;
   v.onpointerdown = function(e){ gestoNoVeu = e.target === v };
   v.onclick = function(e){
    if(o.fecharFora !== false && gestoNoVeu && e.target === v) fim(false);
    gestoNoVeu = false;
   };
  v.onkeydown = function(e){
   if(e.key === 'Tab'){ window.uiPrenderFoco(v, e); return }
   if(e.key === 'Escape'){ e.preventDefault(); fim(false) }
   else if(e.key === 'Enter' && e.target !== nao && !e.target.closest('a[href]')){ e.preventDefault(); fim(true) }
  };
  v.classList.add('on');
  function _pnlFocar(){
   try{
    if(!v.classList.contains('vis') || v.contains(document.activeElement)) return;
    if(sim.style.display !== 'none') sim.focus();
    if(!v.contains(document.activeElement)){
     var f = v.querySelector('input,select,textarea,button,[href],[tabindex]:not([tabindex="-1"])');
     if(f) f.focus();
    }
   }catch(e){}
  }
  function _pnlAbrir(){
   if(v.classList.contains('vis')) return;
   v.classList.add('vis');
   try{ sim.focus() }catch(e){}
   setTimeout(_pnlFocar, 80); setTimeout(_pnlFocar, 280);
   try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){}
  }
  requestAnimationFrame(function(){ requestAnimationFrame(_pnlAbrir) });
  setTimeout(_pnlAbrir, 32);
  return { fechar: function(){ _pnlFecha(v) } };
 };
 // GUARDA: sem o ajudante ou sem as falas, a mesma pergunta abre na janela comum. Fechar a fala responde como quem desiste.
 window.uiConfirmar = function(o){
  o = o || {};
  var f = window.radaiFala;
  if(!o.fala || !f || !f.pedir) return window.uiPainel(o);
  f.pedir(o.fala, o.valores, {itens: o.itens}).then(function(v){
   var ao = v === o.sim ? o.aoSim : o.aoNao;
   try{ if(ao) ao() }catch(e){}
  }, function(){ window.uiPainel(o) });
  return null;
 };
 window.uiLinkTermosDoPlugin = function(slug){
  var nome = {'neuro-rt':'NEURO RT'}[slug];
  if(!nome) return null;
  var link=document.createElement('a');
  link.href='/aceite?ferramenta='+slug+'&contexto=processamento&de='+encodeURIComponent(location.pathname);
  link.target='_blank'; link.rel='noopener noreferrer';
  var modelo='Consultar e aceitar os termos de %s';
  link.textContent=(window.radaiFrase?window.radaiFrase(modelo):modelo).replace('%s',nome);
  return link;
 };
 document.addEventListener('keydown', function(e){
  if(e.key !== 'Tab') return;
  var v = document.getElementById('ui-pnl-veu');
  if(!v || !v.classList.contains('vis') || v.contains(document.activeElement)) return;
  window.uiPrenderFoco(v.querySelector('.ui-pnl') || v, e);
 }, true);

 window.uiPonto = function(alvo, ligado){
  try{
   var e = (typeof alvo === 'string') ? document.querySelector(alvo) : alvo;
   if(!e) return null;
   var p = null;
   for(var i = 0; i < e.children.length; i++)
    if(e.children[i].classList.contains('ui-ponto')) p = e.children[i];
   if(ligado === false){
    if(p) e.removeChild(p);
    e.classList.remove('ui-ponto-alvo');
    return null;
   }
   e.classList.add('ui-ponto-alvo');
   if(!p){
    p = document.createElement('span');
    p.className = 'ui-ponto';
    p.setAttribute('aria-hidden', 'true');
    e.appendChild(p);
   }
   return p;
  }catch(err){ return null }
 };

 window.uiAbas = function(alvo){
  try{
   var s = (typeof alvo === 'string') ? document.getElementById(alvo) : alvo;
   if(!s || s.tagName !== 'SELECT') return null;
   if(s.getAttribute('data-ui-abas-feito') === '1') return null;
   if(!s.options || s.options.length < 2) return null;
   var cx = document.createElement('div');
   cx.className = 'ui-abas';
   cx.setAttribute('role', 'tablist');
   var marca = document.createElement('span');
   marca.className = 'marca';
   cx.appendChild(marca);
   var bts = [];
   for(var i = 0; i < s.options.length; i++){
    var op = s.options[i];
    var b = document.createElement('button');
    b.type = 'button';
    b.setAttribute('role', 'tab');
    b.setAttribute('data-v', op.value);
    b.textContent = op.textContent;
    cx.appendChild(b);
    bts.push(b);
   }
   s.parentNode.insertBefore(cx, s);
   s.classList.add('ui-abas-fonte');
   s.setAttribute('data-ui-abas-feito', '1');
   function pintar(){
    var v = s.value;
    for(var i = 0; i < bts.length; i++){
     var sel = (bts[i].getAttribute('data-v') === v);
     bts[i].setAttribute('aria-selected', sel ? 'true' : 'false');
     bts[i].tabIndex = sel ? 0 : -1;
     if(sel && bts[i].offsetWidth){
      marca.style.width = bts[i].offsetWidth + 'px';
      marca.style.transform = 'translateX(' + bts[i].offsetLeft + 'px)';
     }
    }
   }
   function escolher(v){
    if(s.value === v){ pintar(); return }
    s.value = v;
    var ev;
    try{ ev = new Event('change', { bubbles: true }) }
    catch(e){ ev = document.createEvent('HTMLEvents');
              ev.initEvent('change', true, false) }
    s.dispatchEvent(ev);
    pintar();
   }
   cx.addEventListener('click', function(e){
    var b = e.target.closest ? e.target.closest('button[data-v]') : null;
    if(b) escolher(b.getAttribute('data-v'));
   });
   cx.addEventListener('keydown', function(e){
    if(e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    var i = 0;
    for(var k = 0; k < bts.length; k++)
     if(bts[k].getAttribute('aria-selected') === 'true') i = k;
    i = (e.key === 'ArrowRight') ? (i + 1) % bts.length
                                 : (i - 1 + bts.length) % bts.length;
    e.preventDefault();
    escolher(bts[i].getAttribute('data-v'));
    try{ bts[i].focus() }catch(err){}
   });
   s.addEventListener('change', pintar);
   window.addEventListener('resize', pintar);
   pintar();
   requestAnimationFrame(pintar);
   cx._uiPintar = pintar;
   return cx;
  }catch(e){ return null }
 };
 window.uiAbasTodas = function(){
  try{
   var l = document.querySelectorAll('select[data-ui-abas]');
   for(var i = 0; i < l.length; i++) window.uiAbas(l[i]);
  }catch(e){}
 };

 window.uiShimmer = function(alvo, ligado){
  try{
   var e = (typeof alvo === 'string') ? document.getElementById(alvo) : alvo;
   if(!e) return;
   if(ligado === false) e.classList.remove('ui-shimmer');
   else e.classList.add('ui-shimmer');
  }catch(err){}
 };
 window.uiRevelar = function(alvo, comoLista){
  try{
   var e = (typeof alvo === 'string') ? document.getElementById(alvo) : alvo;
   if(!e) return;
   var c = comoLista ? 'ui-revelar-lista' : 'ui-revelar';
   e.classList.remove(c);
   void e.offsetWidth;
   e.classList.add(c);
   setTimeout(function(){ try{ e.classList.remove(c) }catch(err){} }, 700);
  }catch(err){}
 };

 var HIST = 'radai_hist', HIST_VOLTA = 'radai_hist_volta', HIST_MAX = 40;
 function histRota(valor){
  try{
   var u = new URL(valor, location.origin);
   if(u.origin !== location.origin) return null;
   var p = u.pathname.replace(/\\/+$/, '') || '/';
   if(p === '/suite') return '/';
   if(p === '/nidus/projecao') return '/neuro/nidus';
   if(p === '/neuro'){
    var categoria = u.searchParams.get('category');
    if(['glioma','metastasis','meningioma','anatomia'].indexOf(categoria) >= 0)
     return '/neuro/' + categoria;
   }
   return p;
  }catch(e){ return null }
 }
 function histLer(){
  try{
   var p = JSON.parse(sessionStorage.getItem(HIST) || '[]');
   if(!(p instanceof Array)) return [];
   var ok = [];
   for(var i = 0; i < p.length; i++){
    if(!p[i] || typeof p[i].u !== 'string' || p[i].u.charAt(0) !== '/') continue;
    var rota = histRota(p[i].u);
    if(!rota) continue;
    if(ok.length && ok[ok.length - 1].u === rota) ok[ok.length - 1].t = String(p[i].t || '');
    else ok.push({u: rota, t: String(p[i].t || '')});
   }
   return ok;
  }catch(e){ return [] }
 }
 function histGravar(p){
  try{ sessionStorage.setItem(HIST, JSON.stringify(p.slice(-HIST_MAX))) }catch(e){}
 }
 function histNome(){
  var h = document.querySelector('.rc-topo[data-radai-tela], .ls-topo[data-radai-tela]');
  return h ? (h.getAttribute('data-radai-tela') || '') : null;
 }
 function histTipo(ev){
  if(ev && ev.persisted) return 'back_forward';
  try{
   var n = performance.getEntriesByType('navigation')[0];
   if(n && n.type) return n.type;
  }catch(e){}
  return 'navigate';
 }
 function histVolta(){
  var v = null;
  try{
   v = JSON.parse(sessionStorage.getItem(HIST_VOLTA) || 'null');
   sessionStorage.removeItem(HIST_VOLTA);
  }catch(e){ v = null }
  if(!v || typeof v.para !== 'string') return null;
  if(!(Date.now() - (v.em || 0) < 30000)) return null;
  v.para = histRota(v.para); v.de = histRota(v.de);
  if(!v.para || !v.de) return null;
  return v;
 }
 function histBotao(p){
  var aqui = histRota(location.href);
  var bts = document.querySelectorAll('[data-radai-voltar]');
  for(var i = 0; i < bts.length; i++){
   var b = bts[i];
   if(!b.hasAttribute('data-radai-titulo0'))
    b.setAttribute('data-radai-titulo0', b.getAttribute('title') || '');
   var ant = (p.length >= 2 && p[p.length - 1].u === aqui) ? p[p.length - 2] : null;
   if(ant && ant.u !== aqui){
    b.setAttribute('href', ant.u);
    var nomeAnt = String(ant.t || ant.u);
    try{ if(window.radaiFrase) nomeAnt = window.radaiFrase(nomeAnt) }catch(e){}
    var rot = 'Voltar para %s'.replace('%s', nomeAnt);
    b.setAttribute('title', rot);
    b.setAttribute('aria-label', rot);
    b.setAttribute('data-radai-destino', 'historico');
   } else {
    var pai = histRota(b.getAttribute('data-radai-pai') || '/') || '/';
    if(pai === aqui) pai = '/';
    var t0 = b.getAttribute('data-radai-titulo0') || '';
    var nomePai = b.getAttribute('data-radai-nome-pai') || '';
    if(nomePai){
     try{ if(window.radaiFrase) nomePai = window.radaiFrase(nomePai) }catch(e){}
     t0 = 'Voltar para %s'.replace('%s', nomePai);
    }
    b.setAttribute('href', pai);
    if(t0){ b.setAttribute('title', t0); b.setAttribute('aria-label', t0) }
    b.setAttribute('data-radai-destino', 'pai');
   }
  }
  if(bts.length){ try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){} }
 }
 function histRegistrar(ev){
  try{
   if(window.top !== window.self) return;
  }catch(e){ return }
  var nome = histNome();
  if(nome === null) return;
  var aqui = histRota(location.href), p = histLer(), tipo = histTipo(ev);
  var v = histVolta();
  var topo = p.length ? p[p.length - 1] : null;
  if(v && v.para === aqui && topo && topo.u === v.de && topo.u !== aqui){
   if(!v.sobe && p.length >= 2 && p[p.length - 2].u === aqui) p.pop();
   else p[p.length - 1] = {u: aqui, t: nome};
  } else if(topo && topo.u === aqui){
  } else if(tipo === 'back_forward'){
   var k = -1;
   for(var i = p.length - 2; i >= 0; i--) if(p[i].u === aqui){ k = i; break }
   if(k >= 0) p = p.slice(0, k + 1);
   else p.push({u: aqui, t: nome});
  } else {
   p.push({u: aqui, t: nome});
  }
  // GUARDA: a pilha nao repete tela; voltar a uma tela ja empilhada corta o que veio depois dela, e o voltar nunca alterna entre duas.
  if(p.length && p[p.length - 1].u === aqui){
   for(var j = 0; j < p.length - 1; j++)
    if(p[j].u === aqui){ p = p.slice(0, j + 1); break }
  }
  if(p.length && p[p.length - 1].u === aqui) p[p.length - 1].t = nome;
  histGravar(p);
  histBotao(p);
 }
 window.uiHistorico = function(){ return histLer() };
 document.addEventListener('DOMContentLoaded', function(){ histRegistrar(null) });
 window.addEventListener('pageshow', function(ev){
  if(ev && ev.persisted) histRegistrar(ev);
 });
 document.addEventListener('click', function(ev){
  var a = ev.target && ev.target.closest && ev.target.closest('[data-radai-voltar]');
  if(!a) return;
  if(ev.defaultPrevented || ev.button !== 0 || ev.ctrlKey || ev.metaKey
     || ev.shiftKey || ev.altKey) return;
  var p = histLer(), aqui = histRota(location.href);
  var temAnt = p.length >= 2 && p[p.length - 1].u === aqui
               && p[p.length - 2].u !== aqui;
  var para = temAnt ? p[p.length - 2].u
                    : (histRota(a.getAttribute('data-radai-pai') || '/') || '/');
  if(para === aqui) para = '/';
  try{
   sessionStorage.setItem(HIST_VOLTA, JSON.stringify(
    {de: aqui, para: para, sobe: temAnt ? 0 : 1, em: Date.now()}));
  }catch(e){}
  ev.preventDefault();
  location.assign(para);
 });

 document.addEventListener('DOMContentLoaded', function(){
  try{ window.uiAbasTodas() }catch(e){}
 });
})();
</script>
"""

VEU = u"""
<div class="ui-veu" id="ui-veu"><div class="ui-cx">
 <h3><span class="ic">&#9888;</span><span id="ui-veu-tit"></span></h3>
 <div class="motivo" id="ui-veu-motivo"></div>
 <div id="ui-veu-extra"></div>
 <div class="bts"><button class="ui-bt" id="ui-veu-fechar">Entendi</button>
  <span id="ui-veu-acao"></span></div>
</div></div>
"""

MARCA_PORTAO = u"radai-portao-navegador"

PORTAO = u"""<script id="radai-portao-navegador">
(function () {
  var i = document.createElement("i");
  try { i.style.setProperty("--radai-portao", "1"); } catch (e) {}
  var falta = [];
  if (i.style.getPropertyValue("--radai-portao") !== "1") {
    falta.push("CSS custom properties");
  }
  if (typeof window.fetch !== "function") { falta.push("window.fetch"); }
  if (typeof window.Promise !== "function") { falta.push("Promise"); }
  if (falta.length === 0) { return; }
  function mostrar() {
    var b = document.body;
    if (!b) { return; }
    document.title = "ContourLab - browser not supported";
    b.setAttribute("style", "margin:0;background:#0b1320;color:#e6edf7;"
      + "font:16px/1.65 Segoe UI,Tahoma,Arial,sans-serif");
    b.innerHTML = '<div style="max-width:620px;margin:0 auto;padding:64px 24px">'
      + '<p style="margin:0;font:700 11px/1 Consolas,monospace;'
      + 'letter-spacing:.16em;color:#E8A33D">CONTOURLAB</p>'
      + '<h1 style="margin:14px 0 0;font:700 26px/1.25 inherit;color:#fff">'
      + 'This browser cannot run ContourLab</h1>'
      + '<p style="margin:16px 0 0;color:#a3b1c6">Open '
      + '<b style="color:#e6edf7">' + location.host + '</b> in Microsoft Edge '
      + 'or Google Chrome. Internet Explorer is not supported, and no part of '
      + 'the program works in it.</p>'
      + '<h2 style="margin:34px 0 0;font:700 18px/1.3 inherit;color:#fff">'
      + 'Este navegador n&#227;o roda o ContourLab</h2>'
      + '<p style="margin:12px 0 0;color:#a3b1c6">Abra '
      + '<b style="color:#e6edf7">' + location.host + '</b> no Microsoft Edge '
      + 'ou no Google Chrome. O Internet Explorer n&#227;o &#233; '
      + 'compat&#237;vel, e nenhuma parte do programa funciona nele.</p>'
      + '<p style="margin:32px 0 0;font:12px/1.7 Consolas,monospace;'
      + 'color:#6b7a92">missing / ausente: ' + falta.join(", ") + '</p>'
      + '</div>';
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mostrar, false);
  } else {
    mostrar();
  }
})();
</script>
"""


def _fim_do_charset(pagina, baixa, ini, fim):
    k = baixa.find(u"charset", ini)
    if k < 0 or k >= fim:
        return -1
    abre = baixa.rfind(u"<", ini, k)
    if abre < 0 or not baixa.startswith(u"<meta", abre):
        return -1
    fecha = pagina.find(u">", k)
    return (fecha + 1) if 0 <= fecha < fim else -1


def _validacao_compartilhada():
    from pathlib import Path
    aqui = Path(__file__).resolve().parent
    for forge in (aqui / "forge", aqui.parent / "forge" / "app"):
        js = forge / "web" / "validacao.js"
        if js.is_file():
            return js.read_text(encoding="utf-8")
    return ""


VALIDACAO_CAMPOS = _validacao_compartilhada()
PORTAO += "<script>" + VALIDACAO_CAMPOS + "</script>"


def com_portao(pagina):
    if not pagina or MARCA_PORTAO in pagina:
        return pagina
    baixa = pagina.lower()
    cabeca = baixa.find(u"<head")
    if cabeca >= 0:
        fim_cabeca = baixa.find(u"</head>", cabeca)
        limite = fim_cabeca if fim_cabeca >= 0 else len(pagina)
        corte = _fim_do_charset(pagina, baixa, cabeca, limite)
        if corte < 0:
            fecha = pagina.find(u">", cabeca)
            corte = (fecha + 1) if fecha >= 0 else cabeca
        return pagina[:corte] + PORTAO + pagina[corte:]
    corpo = baixa.find(u"<body")
    if corpo >= 0:
        return pagina[:corpo] + PORTAO + pagina[corpo:]
    return PORTAO + pagina


MARCA_CSS = u"radai-ui-css"


COMPONENTES = u"""
@font-face{font-family:LocalSuiteAnton;src:url('/porta/Anton-Regular.ttf') format('truetype');font-weight:400;font-display:swap}
.ui-fn-tag,body .rc-capa h1,body .rc-capa .rc-titulo{font-family:LocalSuiteAnton,var(--font-display);font-size:clamp(28px,3vw,40px);font-weight:400;line-height:1.15}
.ui-fn{--ui-fn-cor:var(--accent);--ui-fn-fraco:var(--accent-fraco);
 margin:28px 0 22px}
body[data-tela]{--suite-gutter:clamp(12px,2vw,28px)}
body[data-tela] :is(.dc-wrap,.el-wrap,.bo-wrap,.r3-wrap,.pr-wrap,main.lung-page,.ov-pagina,.wrap.vr,main.wrap){box-sizing:border-box;width:100%;max-width:none;margin-inline:auto;padding-inline:var(--suite-gutter)}
body[data-tela] :is(.dc-wrap,.el-wrap,.bo-wrap,.r3-wrap,.pr-wrap,main.lung-page,.ov-pagina,main.wrap)>.ui-fn{margin-inline:0}
.ui-fn-tit{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.ui-fn-tag{display:inline-flex;align-items:center;gap:11px;margin:0;
 padding:9px 18px 9px 14px;border-radius:var(--r-xl);
 border:1px solid var(--ui-fn-cor);background:var(--ui-fn-fraco);
 color:var(--ui-fn-cor);font:400 clamp(28px,3vw,40px)/1.15 LocalSuiteAnton,var(--font-display);
 letter-spacing:-.012em}
.ui-fn-tag .ui-fn-ic{font-size:17px;line-height:1;flex:0 0 auto}
.ui-fn-tit .ui-ajuda{vertical-align:0;margin-left:0}
.ui-fn-frase{margin:14px 0 0;font-size:14px;line-height:1.6;
 color:var(--text-muted);max-width:76ch}

.ui-alerta{display:flex;align-items:center;justify-content:center;gap:9px;
 margin:34px 0 0;padding:16px 0 0;border-top:1px solid var(--line);
 font-size:12.5px;line-height:1.5;color:var(--text-muted);text-align:center}
.ui-alerta b{color:var(--text);font-weight:600}
.ui-alerta .pt{width:7px;height:7px;border-radius:50%;flex:0 0 auto;
 background:var(--warn)}
.ui-alerta.esq{justify-content:flex-start;text-align:left}

.ui-guias{--ui-guia-cor:var(--accent)}
.ui-guias-faixa{position:relative;display:flex;justify-content:center;
 align-items:flex-end;gap:4px;padding:0 12px;
 border-bottom:1px solid var(--line-strong)}
.ui-guias.esq .ui-guias-faixa{justify-content:flex-start}
.ui-guia{position:relative;z-index:1;display:inline-flex;align-items:center;
 gap:7px;min-height:36px;margin:0 0 -1px;padding:8px 16px 8px;
 border:1px solid transparent;border-bottom:0;
 border-radius:var(--r-lg) var(--r-lg) 0 0;background:transparent;
 color:var(--text-dim);font:600 12.5px/1.2 var(--font-display);
 cursor:pointer;white-space:nowrap;
 transition:color .16s ease,background-color .16s ease,border-color .16s ease}
.ui-guia::before{content:"";position:absolute;left:-1px;right:-1px;top:-1px;
 height:2px;border-radius:var(--r-lg) var(--r-lg) 0 0;background:transparent;
 transition:background-color .16s ease}
.ui-guia:hover{color:var(--text);background:var(--panel-2)}
.ui-guia[aria-selected="true"]{color:var(--text);background:var(--panel);
 border-color:var(--line-strong)}
.ui-guia[aria-selected="true"]::before{background:var(--ui-guia-cor)}
.ui-guia:focus-visible{outline:2px solid var(--accent);outline-offset:-3px}
.ui-guia .n{font-variant-numeric:tabular-nums;color:var(--text-muted);
 font-weight:500}
.ui-guias-painel{background:var(--panel);border:1px solid var(--line-strong);
 border-top:0;border-radius:0 0 var(--r-xl) var(--r-xl);padding:16px 18px}
.ui-guias-painel[hidden]{display:none}

.ui-envio{--dx:0px;position:relative;display:flex;flex-direction:column;
 align-items:center;justify-content:center;gap:8px;min-height:150px;
 padding:22px 18px;border-radius:var(--r-2xl);box-sizing:border-box;
 border:1.5px dashed var(--line-strong);background:var(--panel-2);
 color:var(--text-muted);text-align:center;cursor:pointer;outline:none;
 transition:border-color .18s ease,background-color .18s ease,
            transform .32s cubic-bezier(.22,1,.36,1)}
.ui-envio:hover,.ui-envio:focus-visible{border-color:var(--accent);
 color:var(--text)}
.ui-envio:focus-visible{box-shadow:0 0 0 3px var(--accent-fraco)}
.ui-envio-ic{display:grid;place-items:center;width:46px;height:46px;
 border-radius:50%;background:var(--accent-fraco);color:var(--accent);
 font-size:22px;transform:translateX(var(--dx));
 transition:transform .36s cubic-bezier(.22,1,.36,1)}
.ui-envio-tit{font:600 14px/1.35 var(--font-display);color:var(--text)}
.ui-envio-dica{font-size:12px;line-height:1.45;color:var(--text-dim)}
.ui-envio-bts{display:flex;gap:8px;flex-wrap:wrap;justify-content:center;
 margin-top:4px}
.ui-envio input[type=file]{display:none}
.ui-envio.sobre{border-color:var(--accent);border-style:solid;
 background:var(--accent-fraco);transform:scale(1.012)}
.ui-envio.sobre .ui-envio-ic{animation:uiEnvioSobe .9s ease-in-out infinite}
@keyframes uiEnvioSobe{0%,100%{transform:translate(var(--dx),0)}
 50%{transform:translate(var(--dx),-6px)}}
.ui-envio.chamando{border-color:var(--accent);background:var(--accent-fraco)}
.ui-envio.chamando .ui-envio-ic{animation:uiEnvioSobe .9s ease-in-out infinite}
.ui-envio.engoliu .ui-envio-ic{animation:uiEnvioEngole .5s cubic-bezier(.22,1,.36,1)}
@keyframes uiEnvioEngole{0%{transform:scale(1)}35%{transform:scale(.82)}
 100%{transform:scale(1)}}
.ui-envio-barra{width:min(320px,80%);height:4px;border-radius:99px;
 background:var(--line);overflow:hidden;display:none}
.ui-envio.enviando .ui-envio-barra{display:block}
.ui-envio-barra i{display:block;height:100%;width:100%;border-radius:99px;
 background:var(--accent);transform:scaleX(0);transform-origin:left center;
 transition:transform .2s ease}
.ui-envio-est{font-size:12px;color:var(--text-muted);min-height:16px}
.ui-envio-est b{color:var(--text)}
.ui-envio.erro{border-color:var(--perigo)}
.ui-envio.erro .ui-envio-est{color:var(--perigo)}

.ui-modal-veu{position:fixed;inset:0;z-index:5200;display:flex;
 align-items:center;justify-content:center;padding:4vh 20px;
 background:rgba(4,8,16,0);transition:background-color .22s ease}
.ui-modal-veu.vis{background:rgba(4,8,16,.66)}
.ui-modal{position:relative;display:flex;flex-direction:column;
 width:min(var(--ui-modal-l,760px),100%);max-height:92vh;box-sizing:border-box;
 background:var(--panel);color:var(--text);border:1px solid var(--line-strong);
 border-radius:var(--r-2xl);box-shadow:var(--sombra);overflow:hidden;
 opacity:0;transform:scale(.94);filter:blur(3px);
 transition:opacity .2s ease,transform .26s cubic-bezier(.22,1,.36,1),
            filter .26s cubic-bezier(.22,1,.36,1)}
.ui-modal-veu.vis .ui-modal{opacity:1;transform:none;filter:none}
.ui-modal-veu.saindo{background:rgba(4,8,16,0);transition-duration:.16s;
 pointer-events:none}
.ui-modal-veu.saindo .ui-modal{opacity:0;transform:scale(.97);
 transition:opacity .14s ease-in,transform .16s ease-in}
.ui-modal-cab{display:flex;align-items:center;gap:10px;padding:13px 14px 12px 18px;
 border-bottom:1px solid var(--line);font:600 14.5px/1.3 var(--font-display)}
.ui-modal-cab .ui-modal-tit{flex:1 1 auto;min-width:0;overflow:hidden;
 text-overflow:ellipsis;white-space:nowrap}
.ui-modal-x{display:grid!important;place-items:center!important;width:30px;height:30px;
 min-width:30px;max-width:30px;min-height:30px;margin:0!important;padding:0!important;line-height:1!important;box-sizing:border-box}
.ui-modal-x .ui-ic{margin:0!important;width:16px;height:16px;display:block;flex:none}
.ui-modal-x{
 border-radius:var(--r-md);border:1px solid transparent;background:transparent;
 color:var(--text-dim);cursor:pointer;font-size:16px;flex:0 0 auto}
.ui-modal-x:hover{color:var(--text);border-color:var(--line-strong)}
.ui-modal-x:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.ui-modal-corpo{padding:16px 18px;overflow:auto;min-height:0}

.ui-ps-casa[hidden]{display:none}
.ui-ps{display:flex;flex-direction:column;gap:10px;min-width:0}
.ui-ps .ui-guias-faixa{justify-content:flex-start;padding:0 4px}
.ui-ps-modal .ui-modal-corpo{padding:14px 16px 16px}
.ui-cartoes{display:flex;flex-wrap:wrap;gap:12px;margin:0 0 14px}
.ui-cartoes .ui-cartao{flex:1 1 300px;max-width:none}
.ui-cartao{--ui-cartao-cor:var(--accent);--ui-cartao-fraco:var(--accent-fraco);
 display:flex;align-items:center;gap:12px;width:100%;max-width:560px;
 min-height:62px;margin:0;padding:12px 16px;box-sizing:border-box;
 text-align:left;background:var(--panel);color:var(--text);
 border:1px solid var(--line);border-radius:var(--r-xl);font:inherit;
 cursor:pointer;transition:border-color .16s ease,background-color .16s ease,
 transform .16s ease}
.ui-cartao:hover{border-color:var(--ui-cartao-cor);background:var(--panel-2);
 transform:translateY(-1px)}
.ui-cartao:active{transform:none}
.ui-cartao:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.ui-cartao[aria-expanded="true"]{border-color:var(--ui-cartao-cor)}
.ui-cartao-ic{flex:0 0 auto;width:34px;height:34px;display:grid;
 place-items:center;border-radius:50%;background:var(--ui-cartao-fraco);
 color:var(--ui-cartao-cor);font:700 14px/1 var(--font-display)}
.ui-cartao-ic svg{width:17px;height:17px}
.ui-cartao-tx{flex:1 1 auto;min-width:0;display:flex;flex-direction:column;gap:3px}
.ui-cartao-tit{font:600 13.5px/1.3 var(--font-display);color:var(--text)}
.ui-cartao-rot{font-size:12px;line-height:1.45;color:var(--text-dim);
 overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ui-cartao.tem .ui-cartao-rot{color:var(--text-muted)}
.ui-cartao.tem .ui-cartao-ic{background:var(--ui-cartao-cor);color:var(--bg-0)}
.ui-cartao-seta{flex:0 0 auto;color:var(--text-dim);display:grid;place-items:center}
.ui-cartao-seta svg{width:16px;height:16px}

.ui-visor{display:grid;grid-template-columns:minmax(0,1fr) 230px;gap:14px;
 min-height:0}
.ui-visor-palco{display:flex;flex-direction:column;gap:8px;min-width:0}
.ui-visor-barra{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.ui-visor-jan{display:flex;gap:6px;flex-wrap:wrap}
.ui-visor-jan button,.ui-visor-ajustar{padding:6px 12px;border-radius:var(--r-md);
 border:1px solid var(--line-strong);background:var(--panel-2);
 color:var(--text-muted);font:600 12px/1 var(--font-display);cursor:pointer}
.ui-visor-jan button[aria-pressed="true"],.ui-visor-ajustar[aria-pressed="true"]{
 background:var(--accent-fraco);border-color:var(--accent);color:var(--text)}
.ui-visor-ajustar{margin-left:auto}
.ui-visor-quadro{position:relative;display:flex;justify-content:center;gap:8px;
 min-height:0}
.ui-visor-img{position:relative;flex:0 1 auto;width:min(100%,62vh);min-width:0;
 aspect-ratio:1/1;background:var(--img-fundo);border-radius:var(--r-lg);overflow:hidden;
 display:grid;place-items:center}
.ui-visor-img img{width:100%;height:100%;object-fit:contain;display:block;
 image-rendering:auto;user-select:none;-webkit-user-drag:none;
 transform-origin:center center}
.ui-visor-rol{writing-mode:vertical-lr;direction:rtl;width:18px;margin:0;
 accent-color:var(--accent);cursor:ns-resize}
.ui-visor-pos{position:absolute;left:10px;bottom:9px;padding:3px 8px;
 border-radius:var(--r-sm);background:rgba(0,0,0,.55);color:var(--img-texto);
 font:500 11.5px/1.2 var(--font-mono);font-variant-numeric:tabular-nums}
.ui-visor-cab{border:1px solid var(--line);border-radius:var(--r-lg);
 background:var(--panel-2);padding:10px 12px;overflow:auto;max-height:62vh;
 font-size:12px}
.ui-visor-cab dl{margin:0;display:grid;grid-template-columns:minmax(0,1fr);
 gap:1px 0}
.ui-visor-cab dt{color:var(--text-dim);font-size:11px;margin-top:6px}
.ui-visor-cab dt:first-child{margin-top:0}
.ui-visor-cab dd{margin:0;color:var(--text);font-family:var(--font-mono);
 font-size:11.5px;overflow-wrap:anywhere}
@media (max-width:760px){.ui-visor{grid-template-columns:1fr}}

.ui-morfo{position:fixed;z-index:5100;width:var(--ui-morfo-l,340px);
 max-width:calc(100vw - 24px);max-height:70vh;overflow:auto;box-sizing:border-box;
 background:var(--panel);color:var(--text);border:1px solid var(--line-strong);
 border-radius:var(--r-xl);box-shadow:var(--sombra);padding:12px 14px;
 clip-path:inset(var(--c-t,0) var(--c-d,0) var(--c-b,0) var(--c-e,0) round var(--r-lg));
 transition:clip-path .3s cubic-bezier(.22,1,.36,1),opacity .18s ease}
.ui-morfo.aberto{clip-path:inset(0 0 0 0 round var(--r-xl))}
.ui-morfo > .dentro{opacity:0;transform:translateY(-4px);
 transition:opacity .16s ease .08s,transform .24s cubic-bezier(.22,1,.36,1) .06s}
.ui-morfo.aberto > .dentro{opacity:1;transform:none}
.ui-morfo.fechando{opacity:0}
.ui-morfo dl{margin:0;display:grid;grid-template-columns:auto 1fr;gap:5px 10px;
 font-size:12px}
.ui-morfo dt{color:var(--text-dim);white-space:nowrap}
.ui-morfo dd{margin:0;color:var(--text);overflow-wrap:anywhere}
.ui-mais{display:inline-grid;place-items:center;width:24px;height:24px;
 border-radius:var(--r-md);border:1px solid var(--line-strong);
 background:var(--panel-2);color:var(--text-muted);cursor:pointer;padding:0;
 font-size:14px;line-height:1;flex:0 0 auto}
.ui-mais .ui-ic{margin:0;transition:transform .26s cubic-bezier(.22,1,.36,1)}
.ui-mais:hover{color:var(--accent);border-color:var(--accent)}
.ui-mais[aria-expanded="true"]{color:var(--accent);border-color:var(--accent);
 background:var(--accent-fraco)}
.ui-mais[aria-expanded="true"] .ui-ic{transform:rotate(45deg)}
.ui-mais:focus-visible{outline:2px solid var(--accent);outline-offset:2px}

.ui-organico-alvo{position:relative}
.ui-organico{--ui-org-cor:var(--accent);position:absolute;inset:0;z-index:4;
 display:grid;place-items:center;overflow:hidden;border-radius:inherit;
 background:var(--panel-2);opacity:0;transition:opacity .24s ease}
.ui-organico.vis{opacity:1}
.ui-organico::before,.ui-organico::after{content:"";position:absolute;
 width:70%;height:70%;border-radius:50%;filter:blur(38px);opacity:.55;
 background:radial-gradient(circle at 50% 50%,var(--ui-org-cor),transparent 68%)}
.ui-organico::before{left:-8%;top:-12%;animation:uiOrgA 7.5s ease-in-out infinite alternate}
.ui-organico::after{right:-10%;bottom:-14%;
 background:radial-gradient(circle at 50% 50%,var(--mod-bridge),transparent 66%);
 animation:uiOrgB 9s ease-in-out infinite alternate}
@keyframes uiOrgA{0%{transform:translate(0,0) scale(1)}
 50%{transform:translate(22%,18%) scale(1.18)}
 100%{transform:translate(38%,6%) scale(.92)}}
@keyframes uiOrgB{0%{transform:translate(0,0) scale(1.05)}
 50%{transform:translate(-24%,-12%) scale(.9)}
 100%{transform:translate(-36%,-26%) scale(1.15)}}
.ui-organico-txt{position:relative;z-index:1;font:500 13px/1.4 var(--font-display);
 text-align:center;padding:0 16px}

.ui-acervo{position:relative;overflow:auto;max-height:420px;
 border:1px solid var(--line);border-radius:var(--r-lg);background:var(--panel);
 scrollbar-color:var(--line-strong) transparent}
.ui-acervo > .ui-esqueleto{margin:10px 12px}
.ui-acervo-busca{position:sticky;top:0;z-index:4;display:flex;gap:8px;align-items:center;
 padding:8px 10px;background:var(--panel);border-bottom:1px solid var(--line)}
.ui-acervo-busca .ui-ic{flex:none;margin:0;color:var(--text-dim)}
.ui-acervo-busca input{flex:1;min-width:0;margin:0;padding:6px 8px;background:var(--panel-2);
 color:var(--text);border:1px solid var(--line);border-radius:var(--r-md);font-size:12px}
.ui-acervo:has(.ui-acervo-busca) thead th{top:46px}
.ui-acervo table{width:100%;border-collapse:collapse;font-size:12.5px}
.ui-acervo thead th{position:sticky;top:0;z-index:2;background:var(--panel);
 text-align:left;padding:7px 8px;font:400 9.5px/1.3 var(--font-mono);
 letter-spacing:.11em;text-transform:uppercase;color:var(--text-dim);
 border-bottom:1px solid var(--line);white-space:normal;vertical-align:bottom}
.ui-acervo td{padding:6px 8px;border-bottom:1px solid var(--line);
 white-space:nowrap;color:var(--text-muted)}
.ui-acervo tbody tr:hover{background:var(--accent-fraco)}
.ui-acervo tbody tr.on{background:var(--accent-fraco);
 box-shadow:inset 3px 0 0 var(--accent);--text-dim:var(--text-muted)}
.ui-acervo .num{font-family:var(--font-mono);text-align:right;
 font-variant-numeric:tabular-nums}
.ui-acervo .mono{font-family:var(--font-mono);color:var(--text-dim)}
.ui-acervo td.ua-nome{color:var(--text)}
.ui-acervo .ua-nome [data-c="nome"]{font-weight:600}
.ui-acervo .ua-tasks{max-width:170px;overflow:hidden;text-overflow:ellipsis;
 font-family:var(--font-mono);font-size:11px}
.ui-acervo .ua-acao{position:sticky;right:0;z-index:1;width:1%;
 background:var(--panel);text-align:right;box-shadow:-1px 0 0 var(--line)}
.ui-acervo thead th.ua-acao{z-index:3}
.ui-acervo tbody tr:hover td.ua-acao{background:var(--panel-2)}
.ui-acervo .ua-acao .ui-bt{padding:5px 12px;font-size:12px}
.ui-acervo tr.ua-falta td{opacity:.55}
.ui-acervo .ua-esq{display:inline-block;width:72px;height:10px;
 min-height:0;vertical-align:middle}
.ui-acervo .ua-mais{display:none;margin-top:3px;font-weight:400;font-size:11.5px;
 line-height:1.5;color:var(--text-dim);white-space:normal}
.ui-acervo .ua-mais .ua-m{display:inline-block;margin-right:12px}
.ui-acervo .ua-mais .ua-m:empty{display:none}
.ui-acervo.compacto .ua-x{display:none}
.ui-acervo.compacto .ua-mais{display:block}
.ui-acervo.compacto td.ua-nome{white-space:normal;min-width:180px;max-width:300px}
.ui-acervo .ua-parcial{display:inline-block;padding:0 5px;margin-left:4px;
 border:1px solid var(--warn);border-radius:4px;color:var(--warn);
 font-size:10.5px;line-height:1.5;cursor:help}
.ui-acervo .ua-faltou{display:block;margin-top:2px;font-size:10.5px;line-height:1.4;
 color:var(--text-dim);white-space:normal}
.ui-acervo .ua-msg{margin:0;padding:12px 14px;font-size:12.5px;line-height:1.6;
 color:var(--text-dim)}
.ui-acervo .ua-msg.ruim{color:var(--perigo)}
.ui-acervo .ua-help{padding:0 14px 12px;color:var(--text-muted);
 font:400 12.5px/1.6 var(--font-display,Inter,system-ui,'Segoe UI',Arial,sans-serif)}
.ui-acervo .ua-help p{font:inherit;margin:0 0 6px}
.ui-acervo .ua-help a{font:inherit;color:var(--accent);text-underline-offset:3px}
.ui-acervo .ua-conjuntos{display:flex;gap:6px;flex-wrap:wrap;min-width:165px}
.ui-acervo .ua-conjuntos span{font-size:10px;padding:2px 7px;border-radius:99px;
 border:1px solid var(--accent);color:var(--text)}
.ui-acervo .ua-conjuntos .entregue{background:var(--accent-fraco);font-weight:600}
.ui-acervo .ua-sr{position:absolute;width:1px;height:1px;overflow:hidden;
 clip:rect(0 0 0 0);white-space:nowrap}

.ui-seg{position:relative;display:inline-flex;align-items:stretch;gap:2px;
 padding:3px;margin:0;border-radius:var(--r-md);background:var(--panel-2);
 border:1px solid var(--line-strong);vertical-align:middle;isolation:isolate;
 box-sizing:border-box;max-width:100%}
.ui-seg-ind{position:absolute;top:3px;bottom:3px;left:0;width:0;z-index:0;
 border-radius:calc(var(--r-md) - 2px);background:var(--accent);
 pointer-events:none;
 transition:transform .3s cubic-bezier(.22,1,.36,1),width .3s cubic-bezier(.22,1,.36,1)}
.ui-seg.sem-salto .ui-seg-ind{transition:none}
.ui-seg>button{position:relative;z-index:1;display:inline-flex;align-items:center;
 justify-content:center;gap:6px;margin:0;border:0;border-radius:calc(var(--r-md) - 2px);
 background:transparent;color:var(--text-muted);cursor:pointer;padding:6px 13px;
 font:500 12.5px/1.2 var(--font-display,inherit);white-space:nowrap;
 transition:color .18s ease}
.ui-seg>button:hover:not(:disabled){color:var(--text)}
.ui-seg>button[aria-checked="true"],
.ui-seg>button[aria-checked="true"]:hover{color:var(--bg-0);font-weight:600}
.ui-seg>button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.ui-seg>button:disabled{cursor:not-allowed}
.ui-seg>button .ui-ic{margin:0;font-size:15px}
.ui-seg .ui-ic + *{margin-left:0}
.ui-seg-rot{position:relative;display:inline-block}
.ui-seg-mex{position:absolute;left:0;top:0;right:0;white-space:nowrap;
 overflow:hidden;visibility:hidden}
.ui-seg-rot.mexendo .ui-seg-txt{visibility:hidden}
.ui-seg-rot.mexendo .ui-seg-mex{visibility:visible}
.ui-seg-fonte{position:absolute;width:1px;height:1px;padding:0;margin:-1px;
 overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}
.ui-seg-balao{position:fixed;z-index:70;left:0;top:0;
 max-width:min(340px,calc(100vw - 32px));padding:10px 12px;
 border-radius:var(--r-md);border:1px solid var(--line-strong);
 background:var(--panel);color:var(--text-muted);font-size:12.5px;
 line-height:1.5;text-align:left;white-space:normal;box-shadow:var(--sombra);
 pointer-events:none;opacity:0;visibility:hidden;transform:translateY(-4px);
 transition:opacity .14s ease,transform .18s cubic-bezier(.22,1,.36,1),
            visibility 0s linear .18s}
.ui-seg-balao.on{opacity:1;visibility:visible;transform:none;
 transition:opacity .14s ease,transform .18s cubic-bezier(.22,1,.36,1),
            visibility 0s}
.ui-seg-balao .ui-seg-bt{display:block;margin:0 0 3px;color:var(--text);
 font-weight:700;letter-spacing:.03em}

@media (prefers-reduced-motion:reduce){
 .ui-seg-ind,.ui-seg>button,.ui-seg-balao,.ui-seg-balao.on{transition:none}
 .ui-seg-balao{transform:none}
 .ui-guia,.ui-guia::before{transition:none}
 .ui-envio,.ui-envio-ic{transition:none}
 .ui-envio.sobre{transform:none}
 .ui-envio.sobre .ui-envio-ic,.ui-envio.engoliu .ui-envio-ic,
 .ui-envio.chamando .ui-envio-ic{animation:none}
 .ui-modal,.ui-modal-veu{transition:none}
 .ui-modal{transform:none;filter:none}
 .ui-cartao{transition:none}
 .ui-cartao:hover{transform:none}
 .ui-morfo,.ui-morfo > .dentro,.ui-mais .ui-ic{transition:none}
 .ui-organico::before,.ui-organico::after{animation:none}
 .ui-organico{transition:none}
}
"""


COMPONENTES_JS = u"""
<script id="radai-ui-comp-js">
(function(){
 var usoEnviado = Object.create(null);
 window.radaiMarcoDeUso = function(marco){
  if(usoEnviado[marco] || typeof fetch !== 'function') return;
  usoEnviado[marco] = true;
  fetch('/api/desempenho/uso/' + marco, {method:'POST', headers:{'X-LocalSuite-Action':'perfil-uso'}, keepalive:true})
   .catch(function(){ delete usoEnviado[marco] });
 };
 function aposPintar(marco){
  if(!document.hidden) requestAnimationFrame(function(){requestAnimationFrame(function(){
   if(!document.hidden) window.radaiMarcoDeUso(marco);
  })});
 }
 document.addEventListener('DOMContentLoaded', function(){ aposPintar('painel_pronto') });
 document.addEventListener('visibilitychange', function(){ aposPintar('painel_pronto') });
 document.addEventListener('load', function(e){
  var img=e.target;
  if(!img || img.tagName !== 'IMG' || !img.naturalWidth || !img.getClientRects().length) return;
  var src=img.getAttribute('src') || '';
  if(/^\\/api\\/(?:verseg\\/ct|lote\\/(?:miniatura|corte)|acervo\\/miniatura|umeixo\\/corte)(?:[?]|$)/.test(src))
   aposPintar('primeira_imagem');
 }, true);

 function $(id){ return document.getElementById(id) }
 function esc(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;')
  .replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;') }
 function ico(nome){
  var t = document.getElementById('ui-ico-' + nome);
  return t ? t.innerHTML : '';
 }
 function traduzir(){ try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){} }
 function frase(txt){ return '<span data-radai-frase>' + esc(txt) + '</span>' }

 function guiaContainer(t){ return t && t.closest ? t.closest('.ui-guias') : null }
 function guiaAbas(cx){
  var f = cx.querySelector('.ui-guias-faixa');
  return f ? Array.prototype.slice.call(f.querySelectorAll('.ui-guia')) : [];
 }
 window.uiGuia = function(alvo, chave){
  try{
   var cx, aba;
   if(typeof alvo === 'string') cx = $(alvo);
   else if(alvo && alvo.classList && alvo.classList.contains('ui-guia')){
    aba = alvo; cx = guiaContainer(alvo);
   } else cx = alvo;
   if(!cx) return null;
   var abas = guiaAbas(cx);
   if(!aba){
    for(var i = 0; i < abas.length; i++)
     if(abas[i].getAttribute('data-guia') === chave) aba = abas[i];
   }
   if(!aba) return null;
   var k = aba.getAttribute('data-guia');
   abas.forEach(function(a){
    var sel = (a === aba);
    a.setAttribute('aria-selected', sel ? 'true' : 'false');
    a.tabIndex = sel ? 0 : -1;
    var p = $(a.getAttribute('aria-controls'));
    if(p) p.hidden = !sel;
   });
   cx.setAttribute('data-ativa', k);
   if(cx.hasAttribute('data-lembrar') && cx.id){
    try{ sessionStorage.setItem('radai_guia_' + cx.id, k) }catch(e){}
   }
   var ev;
   try{ ev = new CustomEvent('ui-guia', {bubbles:true, detail:{chave:k}}) }
   catch(e){ ev = document.createEvent('CustomEvent');
             ev.initCustomEvent('ui-guia', true, false, {chave:k}) }
   cx.dispatchEvent(ev);
   return k;
  }catch(e){ return null }
 };
 document.addEventListener('click', function(e){
  var a = e.target && e.target.closest ? e.target.closest('.ui-guia') : null;
  if(a && guiaContainer(a)) window.uiGuia(a);
 });
 document.addEventListener('keydown', function(e){
  var a = e.target && e.target.closest ? e.target.closest('.ui-guia') : null;
  if(!a) return;
  var cx = guiaContainer(a); if(!cx) return;
  var abas = guiaAbas(cx), i = abas.indexOf(a), j = -1;
  if(e.key === 'ArrowRight') j = (i + 1) % abas.length;
  else if(e.key === 'ArrowLeft') j = (i - 1 + abas.length) % abas.length;
  else if(e.key === 'Home') j = 0;
  else if(e.key === 'End') j = abas.length - 1;
  if(j < 0) return;
  e.preventDefault();
  window.uiGuia(abas[j]);
  try{ abas[j].focus() }catch(err){}
 });
 document.addEventListener('DOMContentLoaded', function(){
  var l = document.querySelectorAll('.ui-guias[data-lembrar]');
  for(var i = 0; i < l.length; i++){
   var k = null;
   try{ k = sessionStorage.getItem('radai_guia_' + l[i].id) }catch(e){}
   if(k) window.uiGuia(l[i], k);
  }
 });

  var ajudaAtiva = null, ajudaTimer = null;
  function fecharAjuda(){
   if(ajudaAtiva){ ajudaAtiva.de.removeAttribute('data-ui-flutuante');
    if(ajudaAtiva.no.parentNode) ajudaAtiva.no.parentNode.removeChild(ajudaAtiva.no); ajudaAtiva = null }
  }
  function porAjudaNoLugar(){
   var no=ajudaAtiva.no, r=ajudaAtiva.de.getBoundingClientRect(), q=no.getBoundingClientRect();
   no.style.left=Math.max(12,Math.min(r.left,innerWidth-q.width-12))+'px';
   no.style.top=Math.max(12,Math.min(r.bottom+7,innerHeight-q.height-12))+'px';
  }
  function abrirAjuda(de){
   if(ajudaTimer) clearTimeout(ajudaTimer);
   if(ajudaAtiva && ajudaAtiva.de === de) return;
   var fonte = de.querySelector('.ui-balao');
   if(!fonte || !de.closest('.ui-modal,.ui-acervo,.p4,.tab-rola,.radai-tarefas')) return;
   fecharAjuda();
   var no = fonte.cloneNode(true); no.className = 'ui-balao-flutuante';
   no.removeAttribute('id'); document.body.appendChild(no);
   de.setAttribute('data-ui-flutuante', ''); ajudaAtiva = {de:de,no:no};
   porAjudaNoLugar();
   no.addEventListener('pointerenter',function(){if(ajudaTimer)clearTimeout(ajudaTimer)});
   no.addEventListener('pointerleave',fecharAjuda);
  }
  function sinoHora(s){
   var d = new Date(s * 1000), o = {hour: '2-digit', minute: '2-digit'};
   if(d.toDateString() !== new Date().toDateString()){ o.day = '2-digit'; o.month = '2-digit' }
   return d.toLocaleString(document.documentElement.lang || navigator.language, o);
  }
  function dito(t, v){
   var s = window.radaiFrase ? window.radaiFrase(t) : t;
   return v === undefined ? s : s.split('%s').join(v);
  }
  window.radaiLadoFrase = function(L, teto){
   var frases = [], itens = [], junta = new Intl.ListFormat(document.documentElement.lang || 'pt-BR');
   function isolar(n){ return '\u2068' + n + '\u2069' }
   (L || []).forEach(function(a){
    if(a.tipo === 'reserva'){
     frases.push(dito('A montagem de sempre das drenagens não fechou nesta TC (%s). Elas saíram da reserva, com as cadeias da rede e 7 mm em volta das ilíacas: conferir todas.',
      junta.format((a.causas || []).map(function(c){ return dito(c) }))));
     if((a.nomes || []).length) frases.push(dito('Não se formaram: %s.', a.nomes.map(isolar).join(', ')));
    }
    else if(a.tipo === 'coclea') frases.push(a.nomes.map(isolar).join(', ') + ': ' + (a.textos || []).map(function(t){ return dito(t) }).join(' '));
    else if(a.tipo === 'figado') frases.push(dito('Fígado à esquerda do baço: a série pode estar espelhada, ou é situs inversus.'));
    // GUARDA: o isolamento de direção mantém o nome da ROI legível no meio do texto em árabe.
    else itens.push(junta.format(a.nomes.map(isolar)));
   });
   var resto = teto && itens.length > teto ? ' +' + (itens.length - teto) : '';
   if(itens.length) frases.push(dito('Conferir o lado: %s', (resto ? itens.slice(0, teto) : itens).join('; ') + resto));
   return frases.join(' ');
  };
  window.radaiCorrigidasFrases = function(k, teto){
   return [['entraram', 'Corrigidas à mão que entraram: %s.'], ['refeitas', 'Refeitas com a correção: %s.'],
    ['do_codigo', 'Ficaram com o contorno automático, sem a correção: %s. Confira.']].map(function(p){
    var L = (k || {})[p[0]] || [], curta = teto && L.length > teto ? L.slice(0, teto) : L;
    return L.length ? dito(p[1], curta.map(function(n){ return '\u2068' + n + '\u2069' }).join(', ') + (curta.length < L.length ? ' +' + (L.length - curta.length) : '')) : '';
   }).filter(Boolean);
  };

  var AVISOS_GRUPOS = ['Para fazer', 'Atenção', 'Entregas'], ENTREGAS_NA_LISTA = 8, AVISOS_INTERVALO_MS = 3000;
  var _avisos = [], _avisosDados = {}, _avisosNovos = null, _avisosHora = 0, _avisosVez = 0, _avisosPode = false, _temRelato = false;
  function avisosVistos(){
   try{ return JSON.parse(localStorage.getItem('radai_avisos_vistos')) || [] }catch(e){ return [] }
  }
  // GUARDA: o «Já conferi» fica na mesma lista, com «ok:» na frente; o corte de 300 só leva o que saiu do sininho.
  function avisosGravar(v){
   function vale(k){ return _avisos.some(function(x){ return 'ok:' + x.k === k }) }
   v = v.filter(function(k){ return !vale(k) }).concat(v.filter(vale)).slice(-300);
   try{ localStorage.setItem('radai_avisos_vistos', JSON.stringify(v)) }catch(e){}
  }
  function avisoConferir(k){
   var v = avisosVistos(), i = v.indexOf('ok:' + k);
   if(i < 0) v.push('ok:' + k); else v.splice(i, 1);
   avisosGravar(v);
   _avisos = avisosDe(_avisosDados);
   sinoPintar();
  }
  // GUARDA: o pedido do NEURO RT não guarda o paciente; a linha dele traz os modelos e a hora do pedido.
  function avisoSerie(c){
   var x = c.detalhe || {}, desc = x.descricao && x.descricao !== c.rotulo ? x.descricao : '',
       mod = ({CT: 'TC', MR: 'RM'})[x.modalidade] || x.modalidade || '';
   return [(/\\b(TC|CT|RM|MR)\\b/i.test(desc || c.rotulo) ? '' : dito(mod) + ' ') + desc,
    x.cortes ? x.cortes + ' ' + dito('cortes') : '', x.pid ? 'ID ' + x.pid : '',
    (x.modelos || []).map(function(m){ return dito(m.rotulo) }).join(', '),
    c.origem === 'neuro' && c.criado ? dito('Hora do pedido: %s', sinoHora(c.criado)) : ''
   ].map(function(t){ return t.trim() }).filter(Boolean).join(' · ');
  }
  function relatoBt(rot, id){
   return _temRelato ? {rot: rot, href: '/relato?de=' + encodeURIComponent(id), aba: true} : {rot: rot, href: '/config#ps_limpar'};
  }
  function avisosDe(d){
   var L = [], v = d.versao || {}, pesos = d.pesos || [], n = 0, vistos = avisosVistos(),
       config = {rot: 'Abrir Configurações', href: '/config#ps_atualizar'};
   function por(k, g, titulo, textos, bts, falhou, serie){
    L.push({k: k, g: g, titulo: titulo, textos: [serie].concat(textos), bts: bts, falhou: falhou, de: titulo + (serie ? ', ' + serie : '')});
   }
   _temRelato = !!d.relato;
   if(v.nova) por('v:' + v.publicada, 0, dito('Versão %s disponível', v.publicada),
    v.aqui ? [dito('Esta estação está na versão %s.', v.aqui)] : [],
    [v.alterada ? {rot: 'Ver no GitHub', href: v.link, aba: true}
     : window.radaiAtualizarAgora ? {rot: 'Atualizar', atualizar: true, pri: true} : config]);
   if(d.registro === 'falta') por('rf', 0, dito('Falta o registro de quem instalou'),
    [dito('Preencha nome, e-mail e instituição.')],
    [{rot: 'Preencher', href: '/registro', aba: true, pri: true}]);
   else if(d.registro) por('r', 0, dito('Registro da instalação não enviado'),
    [dito('Você confere o que vai sair e envia com um clique.')],
    [{rot: 'Conferir e enviar', href: '/registro', aba: true, pri: true}]);
   if(d.termos) por('t:' + d.termos, 0, dito('Termos de uso novos: versão %s', d.termos), [],
    [{rot: 'Ler e aceitar', href: '/aceite?de=' + encodeURIComponent(location.pathname), pri: true}]);
   if(pesos.length) por('p:' + pesos.join(), 0, dito('Pacote de pesos incompleto'),
    [dito('Pesos que faltam nesta estação: %s', pesos.join(', '))], [config]);
   (d.vigia || []).forEach(function(e){
    por(['w', e.assinatura, e.series].join(':'), 1, dito('Vigia'),
     [e.series ? dito('em espera: a mesma falha em %d séries').replace('%d', e.series) : dito('o Vigia parou com erro'), e.frase],
     [relatoBt('Relato de erro', ''), {rot: 'Abrir o Vigia', href: '/vigia'}], true);
   });
   function hora(c){ return c.entregue_em || c.terminou_em || 0 }
   (d.series || []).sort(function(a, b){
    return (b.estado === 'falhou') - (a.estado === 'falhou') || hora(b) - hora(a);
   }).forEach(function(c){
    var lado = window.radaiLadoFrase(c.lados, 3), falhou = c.estado === 'falhou', parcial = c.estado === 'parcial',
        k = ['s', c.id, c.estado, c.entregue_em || c.fim].join(':'),
        conferir = !falhou && !!(parcial || lado || ((c.corrigidas || {}).do_codigo || []).length), ok = conferir && vistos.indexOf('ok:' + k) >= 0,
        como = dito(c.nao_contornavel ? 'Não contornável' : falhou ? 'falhou' : parcial ? 'Parcial' : 'feito'),
        bts = [{rot: 'Ver na fila', fila: c.id}];
    if(!falhou && !conferir && ++n > ENTREGAS_NA_LISTA) return;
    if(falhou) bts.unshift(relatoBt('Relato de erro', c.id));
    if(conferir) bts.unshift({rot: ok ? 'Desfazer' : 'Já conferi', confere: k});
    if(conferir && c.origem !== 'neuro') bts.unshift({rot: 'Abrir as imagens', href: '/contourlab/editor?fila=' + encodeURIComponent(c.id)});
    por(k, falhou || conferir && !ok ? 1 : 2, c.rotulo,
     [[hora(c) ? sinoHora(hora(c)) : '', como.charAt(0).toUpperCase() + como.slice(1), ok ? dito('Conferido') : ''].filter(Boolean).join(' · '),
      ok ? '' : lado,
      (c.faltou || []).length ? dito('Faltou nesta série: %s',
       c.faltou.join(', ').split('(incompleta)').join(dito('(incompleta)'))) : '',
      falhou || parcial ? dito(c.tela || c.mensagem || '') : ''].concat(ok ? [] : window.radaiCorrigidasFrases(c.corrigidas, 3)),
     bts, falhou, avisoSerie(c));
   });
   return L;
  }
  function sino(){
   var s = document.getElementById('ui-sino'),
       casa = !s && document.querySelector('.rc-topo .dir, .ui-topo .dir, .radai-tarefas .dir-abas, .ls-controles');
   if(!casa) return s;
   s = document.createElement('button');
   s.type = 'button';
   s.id = 'ui-sino';
   s.className = 'ui-sino';
   s.setAttribute('aria-haspopup', 'dialog');
   s.setAttribute('aria-expanded', 'false');
   s.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9a6 6 0 0 1 12 0c0 5 1.5 6.2 2.3 7.4H3.7C4.5 15.2 6 14 6 9Z"/><path d="M10 19a2.3 2.3 0 0 0 4 0"/></svg><span class="n"></span>';
   s.onclick = function(){ sinoAbrir(s) };
   s.addEventListener('keydown', function(e){
    if(e.key === 'ArrowDown' && s.getAttribute('aria-expanded') !== 'true'){ e.preventDefault(); s.click() }
   });
   casa.insertBefore(s, casa.firstChild);
   return s;
  }
  function sinoPintar(){
   var s = sino(); if(!s) return;
   var vistos = avisosVistos(), novos = _avisos.filter(function(x){ return vistos.indexOf(x.k) < 0 }), n = novos.length,
       // GUARDA: o que falta fazer ou conferir segue no número depois de visto; abrir a lista só tira dele as entregas.
       conta = _avisos.filter(function(x){ return x.g < 2 || novos.indexOf(x) >= 0 }).length;
   function num(v){ return v.toLocaleString(document.documentElement.lang || undefined) }
   s.setAttribute('data-n', String(conta));
   s.classList.toggle('visto', !n);
   s.querySelector('.n').textContent = num(conta);
   var ponto = novos.some(function(x){ return x.g === 1 });
   if(ponto !== !!s.querySelector('.ui-ponto')) window.uiPonto(s, ponto);
   var rot = [n ? dito('Avisos novos: %s', num(n)) : dito('Avisos')];
   AVISOS_GRUPOS.forEach(function(nome, g){
    var q = _avisos.filter(function(x){ return x.g === g }).length;
    if(q) rot.push(dito(nome) + ': ' + num(q));
   });
   rot = rot.join(' · ');
   if(s.title !== rot){ s.title = rot; s.setAttribute('aria-label', rot) }
   if(_avisosNovos !== null && n > _avisosNovos){
    s.classList.remove('bateu');
    void s.offsetWidth;
    s.classList.add('bateu');
   }
   _avisosNovos = n;
  }
  function avisoBt(b, de){
   var rot = esc(dito(b.rot)), at = ' class="ui-bt' + (b.pri ? ' pri' : '') + '"' + (de ? ' aria-label="' + rot + ': ' + esc(de) + '"' : '');
   return b.href ? '<a' + at + ' href="' + esc(b.href) + '"' + (b.aba ? ' target="_blank" rel="noopener"' : '') + '>' + rot + '</a>'
    : '<button type="button"' + at + (b.atualizar ? ' data-atualizar' : b.confere ? ' data-confere="' + esc(b.confere) + '"'
     : ' data-fila="' + esc(b.fila) + '"') + '>' + rot + '</button>';
  }
  function avisoItem(x, novo){
   var marca = x.g === 0 ? '<span class="anel"></span>' : x.falhou ? '<span class="ui-feito ui-falhou">\u2715</span>'
    : x.g === 1 ? ico('alerta') : '<span class="ui-feito">\u2713</span>';
   return '<li class="ui-aviso' + (novo ? ' novo' : '') + '"><span class="ic" aria-hidden="true">' + marca + '</span><div class="txt">'
    + '<div class="tit"><bdi>' + esc(x.titulo) + '</bdi></div>' + (novo ? '<span class="leitor">' + esc(dito('novo')) + '</span>' : '')
    + x.textos.filter(Boolean).map(function(t){ return '<div class="ent-sub" title="' + esc(t) + '"><bdi>' + esc(t) + '</bdi></div>' }).join('')
    + '</div><div class="bts">' + x.bts.map(function(b){ return avisoBt(b, x.de) }).join('') + '</div></li>';
  }
  function sinoAbrir(s){
   var vistos = avisosVistos(), cx = document.createElement('div');
   cx.className = 'ui-avisos';
   function pintar(){
    cx.innerHTML = (AVISOS_GRUPOS.map(function(nome, g){
     var L = _avisos.filter(function(x){ return x.g === g });
     return L.length ? '<h3 id="ui-avisos-' + g + '">' + esc(dito(nome)) + '</h3><ul aria-labelledby="ui-avisos-' + g + '">'
      + L.map(function(x){ return avisoItem(x, vistos.indexOf(x.k) < 0) }).join('') + '</ul>' : '';
    }).join('') || '<p class="vazio">' + esc(dito('Nada para fazer agora')) + '</p>')
     + '<div class="rodape">' + avisoBt(relatoBt('Relato de erro', '')) + '</div>';
   }
   function bts(){ return [].slice.call(cx.querySelectorAll('.ui-bt')) }
   pintar();
   var m = window.uiMorfar(s, {no: cx, largura: 420, aoFechar: function(){
    // GUARDA: quem fechou pode ter levado o foco para outro lugar; só volta ao sino o foco que ficou sem dono.
    setTimeout(function(){
     var a = document.activeElement;
     if(!a || a === document.body || cx.contains(a)) s.focus();
    }, 0);
   }});
   if(!m) return;
   m.painel.setAttribute('aria-label', dito('Avisos'));
   avisosGravar(vistos.concat(_avisos.map(function(x){ return x.k }).filter(function(k){ return vistos.indexOf(k) < 0 })));
   sinoPintar();
   cx.addEventListener('keydown', function(e){
    var L = bts(), i = L.indexOf(document.activeElement), k = {ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: -1}[e.key];
    if(e.key === 'Tab') window.uiPrenderFoco(cx, e);
    else if(k !== undefined){ e.preventDefault(); L[(k + L.length) % L.length].focus() }
   });
   cx.addEventListener('click', function(e){
    var b = e.target.closest('.ui-bt'), id = b && b.getAttribute('data-fila');
    if(!b) return;
    // GUARDA: a lista muda no primeiro clique; o segundo de um clique duplo cairia no botão de outra linha.
    if(e.detail > 1){ e.preventDefault(); return }
    if(b.hasAttribute('data-confere')){
     var k = b.getAttribute('data-confere'), linha = [].indexOf.call(cx.querySelectorAll('li'), b.closest('li'));
     vistos.push(k); avisoConferir(k); pintar();
     (cx.querySelectorAll('li')[linha] || cx).querySelector('.ui-bt').focus();
     return;
    }
    s.focus(); m.fechar();
    if(b.hasAttribute('data-atualizar')) window.radaiAtualizarAgora();
    else if(id === null) return;
    else if($('radai_fila')) window.radaiFilaMostrar(id);
    else location.href = '/lote#fila=' + encodeURIComponent(id);
   });
   bts()[0].focus();
  }
  window.uiAvisosLer = function(){
   // GUARDA: o aviso é montado já traduzido, e o dicionário só existe depois que os scripts adiados da página rodam.
   if(!_avisosPode || _avisosVez || document.hidden || !sino()) return;
   _avisosVez = setTimeout(function(){
    _avisosVez = 0; _avisosHora = Date.now();
    fetch('/api/avisos', {cache: 'no-store'}).then(function(r){ return r.ok ? r.json() : null })
     .then(function(d){ if(d){ _avisosDados = d; _avisos = avisosDe(d); sinoPintar() } }).catch(function(){});
   }, Math.max(0, _avisosHora + AVISOS_INTERVALO_MS - Date.now()));
  };
  document.addEventListener('DOMContentLoaded', function(){ _avisosPode = true; sinoPintar(); window.uiAvisosLer() });
  document.addEventListener('visibilitychange', window.uiAvisosLer);
  document.addEventListener('radai-versao-consultada', window.uiAvisosLer);
  document.addEventListener('radai-estado-mudou', function(e){
   if(!e.detail || ['fila', 'versao', '*'].some(function(t){ return e.detail.includes(t) })) window.uiAvisosLer();
  });
  window.uiAbrirAjudaFlutuante = abrirAjuda;
  window.uiFecharAjudaFlutuante = fecharAjuda;
  document.addEventListener('pointerover',function(e){
   var de=e.target && e.target.closest ? e.target.closest('.ui-ajuda') : null;
   if(de) abrirAjuda(de);
  });
  document.addEventListener('pointerout',function(e){
   if(!ajudaAtiva || ajudaAtiva.de.contains(e.relatedTarget) || ajudaAtiva.no.contains(e.relatedTarget)) return;
   ajudaTimer=setTimeout(fecharAjuda,100);
  });
  document.addEventListener('focusin',function(e){var de=e.target.closest?e.target.closest('.ui-ajuda'):null;if(de)abrirAjuda(de);else if(ajudaAtiva&&!ajudaAtiva.no.contains(e.target))fecharAjuda()});
  document.addEventListener('keydown',function(e){if(e.key==='Escape')fecharAjuda()});
  // GUARDA: o foco do teclado rola a fila até o cartão; fechar nessa rolagem esconderia a frase de quem não usa o ponteiro.
  document.addEventListener('scroll',function(){
   if(ajudaAtiva && ajudaAtiva.de===document.activeElement && ajudaAtiva.de.classList.contains('cd-lado')) porAjudaNoLugar();
   else fecharAjuda();
  },true);
  var _MODAIS = [];
 window.uiModal = function(o){
  o = o || {};
  var antes = document.activeElement;
  var v = document.createElement('div');
  v.className = 'ui-modal-veu';
  var m = document.createElement('div');
  m.className = 'ui-modal' + (o.classe ? ' ' + o.classe : '');
  m.setAttribute('role', 'dialog');
  m.setAttribute('aria-modal', 'true');
  var idt = 'ui-modal-t' + Math.floor(Math.random() * 1e9);
  m.setAttribute('aria-labelledby', idt);
  if(o.largura) m.style.setProperty('--ui-modal-l', o.largura + 'px');
  m.innerHTML = '<div class="ui-modal-cab"><span class="ui-modal-tit" id="' + idt
   + '"></span><button type="button" class="ui-modal-x" title="fechar"'
   + ' aria-label="fechar">' + ico('fechar') + '</button></div>'
   + '<div class="ui-modal-corpo"></div>';
  var tit = m.querySelector('.ui-modal-tit');
  tit.textContent = o.titulo || '';
  tit.setAttribute('data-radai-frase', '');
  var corpo = m.querySelector('.ui-modal-corpo');
  if(o.no) corpo.appendChild(o.no); else if(o.html) corpo.innerHTML = o.html;
  v.appendChild(m);
  document.body.appendChild(v);
  if(o.origem && o.origem.getBoundingClientRect){
   var r = o.origem.getBoundingClientRect(), q = m.getBoundingClientRect();
   m.style.transformOrigin = Math.round(r.left + r.width / 2 - q.left) + 'px '
    + Math.round(r.top + r.height / 2 - q.top) + 'px';
  }
  var aberto = true;
  _MODAIS.push(m);
  function fechar(){
   if(!aberto) return; aberto = false;
   m.dispatchEvent(new CustomEvent('ui-fechar-leituras',{bubbles:true}));
   var i = _MODAIS.indexOf(m); if(i >= 0) _MODAIS.splice(i, 1);
   v.classList.add('saindo'); v.classList.remove('vis');
   setTimeout(function(){ if(v.parentNode) v.parentNode.removeChild(v) }, 200);
   document.removeEventListener('keydown', tecla, true);
   try{ if(antes && antes.focus) antes.focus() }catch(e){}
   try{ if(o.aoFechar) o.aoFechar() }catch(e){}
  }
  function tecla(e){
   // GUARDA: so o modal de cima da pilha responde; o de baixo registrou o ouvinte antes e ouviria primeiro.
   if(!aberto || _MODAIS[_MODAIS.length - 1] !== m) return;
   if(e.key === 'Escape'){ e.preventDefault(); e.stopImmediatePropagation(); fechar() }
   else if(e.key === 'Tab' && window.uiPrenderFoco) window.uiPrenderFoco(m, e);
   else if(o.aoTecla) o.aoTecla(e);
  }
  document.addEventListener('keydown', tecla, true);
   v.addEventListener('mousedown', function(e){ if(o.fecharFora !== false && e.target === v) fechar() });
  m.querySelector('.ui-modal-x').addEventListener('click', fechar);
  function abrir(){
   if(v.classList.contains('vis') || !aberto) return;
   v.classList.add('vis');
   try{ (m.querySelector('[autofocus]') || m.querySelector('.ui-modal-x')).focus() }catch(e){}
   traduzir();
  }
  requestAnimationFrame(function(){ requestAnimationFrame(abrir) });
  setTimeout(abrir, 32);
  return { fechar: fechar, corpo: corpo, caixa: m, veu: v };
 };

 var UI_PS = {};
 function psCartoes(id){
  return Array.prototype.slice.call(
   document.querySelectorAll('[data-ui-ps-abre="' + id + '"]'));
 }
 function psExpandido(id, sim){
  psCartoes(id).forEach(function(c){ c.setAttribute('aria-expanded', sim ? 'true' : 'false') });
 }
 window.uiPopupSerie = function(id, o){
  var r = UI_PS[id] || (UI_PS[id] = {o: {}, modal: null, ctx: ''});
  if(o) for(var k in o) if(Object.prototype.hasOwnProperty.call(o, k)) r.o[k] = o[k];
  function casa(){ return $(id + '_casa') }
  function abrir(origem, ctx){
   var no = $(id); if(!no) return false;
   r.ctx = (ctx == null) ? '' : String(ctx);
   no.setAttribute('data-contexto', r.ctx);
   if(r.o.guia) window.uiGuia(no.querySelector('.ui-guias'), r.o.guia);
   try{ if(r.o.aoAbrir) r.o.aoAbrir(r.ctx, no) }catch(e){}
   if(r.modal){ psExpandido(id, true); return true }
   if(!window.uiModal){ var c0 = casa(); if(c0) c0.hidden = false; return true }
   var cartao = (origem && origem.getBoundingClientRect) ? origem : psCartoes(id)[0];
   r.modal = window.uiModal({titulo: r.o.titulo || no.getAttribute('data-titulo') || '',
    no: no, classe: 'ui-ps-modal', origem: cartao || null,
    largura: Number(r.o.largura || no.getAttribute('data-largura')) || 1180,
    aoFechar: function(){
     r.modal = null; psExpandido(id, false);
     // GUARDA: o conteúdo só volta para casa depois da saída; reaberto antes disso, fica no novo.
     setTimeout(function(){ var c = casa(); if(!r.modal && c && no.parentNode !== c) c.appendChild(no) }, 220);
     try{ if(r.o.aoFechar) r.o.aoFechar(r.ctx) }catch(e){}
    }});
   psExpandido(id, true);
   return true;
  }
  function fechar(){
   if(r.modal){ r.modal.fechar(); return }
   var c = casa(); if(c && !c.hidden){ c.hidden = true; c.dispatchEvent(new CustomEvent('ui-fechar-leituras',{bubbles:true})); try{ if(r.o.aoFechar) r.o.aoFechar(r.ctx) }catch(e){} }
  }
  return {abrir: abrir, fechar: fechar, aberto: function(){ return !!r.modal },
          contexto: function(){ return r.ctx }, caixa: function(){ return $(id) }};
 };
 window.uiCartaoRotulo = function(alvo, texto, frase){
  var c = (typeof alvo === 'string') ? $(alvo) : alvo;
  if(!c) return;
  var rot = c.querySelector('.ui-cartao-rot'); if(!rot) return;
  if(!rot.hasAttribute('data-vazio')) rot.setAttribute('data-vazio', rot.innerHTML);
  if(texto){
   rot.innerHTML = frase ? '<span data-radai-frase></span>' : '<span translate="no"></span>';
   rot.firstChild.textContent = String(texto);
   c.classList.add('tem');
   if(c.hasAttribute('data-ui-ps-abre')) window.radaiMarcoDeUso('selecao_aceita');
   traduzir();
  } else {
   rot.innerHTML = rot.getAttribute('data-vazio') || '';
   c.classList.remove('tem');
  }
 };
 document.addEventListener('click', function(e){
  var c = e.target && e.target.closest ? e.target.closest('[data-ui-ps-abre]') : null;
  if(!c || c.disabled || c.getAttribute('aria-disabled') === 'true') return;
  e.preventDefault();
  window.uiPopupSerie(c.getAttribute('data-ui-ps-abre'))
   .abrir(c, c.getAttribute('data-ui-ps-ctx') || '');
 });
 document.addEventListener('DOMContentLoaded', function(){
  // GUARDA: depois de todo DOMContentLoaded: a tela já disse se chegou com série escolhida.
  setTimeout(function(){
   Array.prototype.forEach.call(document.querySelectorAll('[data-ui-ps][data-sozinho]'), function(no){
    var r = UI_PS[no.id], s = r ? r.o.sozinho : true;
    if(s === false) return;
    if(typeof s === 'function'){ try{ if(!s()) return }catch(e){ return } }
    window.uiPopupSerie(no.id).abrir();
   });
  }, 0);
 });

 window.uiVisor = function(o){
  o = o || {};
  var total = Math.max(1, Number(o.total) || 1);
  var i = Math.min(total - 1, Math.max(0, o.inicial == null
          ? Math.floor((total - 1) / 2) : Number(o.inicial)));
  var jans = o.janelas || [{chave:'mediastino', rotulo:'mediastino'},
                           {chave:'pulmao', rotulo:'pulmão'},
                           {chave:'osso', rotulo:'osso'}];
  var jan = o.janela || jans[0].chave;
  var raiz = document.createElement('div');
  raiz.className = 'ui-visor';
  var bts = jans.map(function(j){
   return '<button type="button" data-jan="' + esc(j.chave) + '" aria-pressed="'
    + (j.chave === jan ? 'true' : 'false') + '">' + frase(j.rotulo) + '</button>';
  }).join('');
  raiz.innerHTML = '<div class="ui-visor-palco"><div class="ui-visor-barra">'
   + '<div class="ui-visor-jan" role="group" aria-label="janela">' + bts + '</div>'
   + '<button type="button" class="ui-visor-ajustar" aria-pressed="false">'
   + frase('ajustar') + '</button></div>'
   + '<div class="ui-visor-quadro"><div class="ui-visor-img" tabindex="0">'
   + '<img alt=""><span class="ui-visor-pos"></span></div>'
   + '<input type="range" class="ui-visor-rol" min="0" max="' + (total - 1)
   + '" step="1" aria-label="corte"></div></div>'
   + '<aside class="ui-visor-cab"><dl></dl></aside>';
  var img = raiz.querySelector('img'), pos = raiz.querySelector('.ui-visor-pos');
  var rol = raiz.querySelector('.ui-visor-rol'), quadro = raiz.querySelector('.ui-visor-img');
  var dl = raiz.querySelector('dl'), btAj = raiz.querySelector('.ui-visor-ajustar');
  var zoomInicial = Number(window.UI_VISOR_ZOOM_INICIAL) || 1, zoom = zoomInicial;
  function aplicarZoom(){
   img.style.transform = (zoom === 1) ? '' : 'scale(' + zoom + ')';
   btAj.setAttribute('aria-pressed', zoom === 1 ? 'true' : 'false');
  }
  function ajustar(){ zoom = 1; aplicarZoom() }
  btAj.addEventListener('click', function(){
   zoom = (zoom === 1) ? zoomInicial : 1; aplicarZoom();
  });
  aplicarZoom();
  function cabecalho(){
   var c = (typeof o.cabecalho === 'function') ? o.cabecalho(i) : (o.cabecalho || []);
   dl.innerHTML = (c || []).map(function(par){
    return '<dt>' + frase(par[0]) + '</dt><dd>' + esc(par[1]) + '</dd>';
   }).join('');
  }
  var primeiro = true;
  function pintar(){
   rol.value = String(i);
   pos.textContent = (i + 1) + ' / ' + total;
   var u = o.src ? o.src(i, jan) : '';
   if(primeiro && window.uiCarregando) window.uiCarregando(quadro, true, o.carregando || '');
   img.onload = function(){
    if(primeiro && window.uiCarregando) window.uiCarregando(quadro, false);
    primeiro = false;
   };
   img.src = u;
   if(o.src){
    [i - 1, i + 1].forEach(function(k){
     if(k >= 0 && k < total){ var p = new Image(); p.src = o.src(k, jan) }
    });
   }
   if(typeof o.cabecalho === 'function') cabecalho();
  }
  function ir(k){
   k = Math.min(total - 1, Math.max(0, k));
   if(k === i) return; i = k; pintar();
  }
  var cranial = (o.cranial === 1 || o.cranial === -1) ? o.cranial : 0;
  function rumoCaudal(d){ return cranial ? -d * cranial : d }
  quadro.addEventListener('wheel', function(e){
   e.preventDefault();
   if(!e.deltaY) return;
   ir(i + rumoCaudal(e.deltaY > 0 ? 1 : -1));
  }, {passive:false});
  rol.addEventListener('input', function(){ ir(Number(rol.value)) });
  raiz.querySelector('.ui-visor-jan').addEventListener('click', function(e){
   var b = e.target.closest ? e.target.closest('button[data-jan]') : null;
   if(!b) return;
   jan = b.getAttribute('data-jan');
   Array.prototype.forEach.call(raiz.querySelectorAll('button[data-jan]'), function(x){
    x.setAttribute('aria-pressed', x === b ? 'true' : 'false');
   });
   pintar();
  });
  var md = window.uiModal({titulo: o.titulo || '', no: raiz, largura: o.largura || 980,
   origem: o.origem, aoFechar: o.aoFechar,
   aoTecla: function(e){
    if(e.key === 'ArrowDown' || e.key === 'PageDown'){ e.preventDefault(); ir(i + rumoCaudal(1)) }
    else if(e.key === 'ArrowUp' || e.key === 'PageUp'){ e.preventDefault(); ir(i + rumoCaudal(-1)) }
    else if(e.key === 'Home'){ e.preventDefault(); ir(0) }
    else if(e.key === 'End'){ e.preventDefault(); ir(total - 1) }
   }});
  cabecalho();
  pintar();
  return { fechar: md.fechar, ir: ir, corte: function(){ return i },
           janela: function(){ return jan }, cabecalho: cabecalho,
           zoom: function(){ return zoom }, ajustar: ajustar,
           definirSentido: function(c){ cranial = (c === 1 || c === -1) ? c : 0 } };
 };

 var _morfo = null;
 function morfoFechar(){
  var m = _morfo; if(!m) return; _morfo = null;
  m.botao.setAttribute('aria-expanded', 'false');
  var p = m.painel;
  p.classList.remove('aberto'); p.classList.add('fechando');
  setTimeout(function(){ if(p.parentNode) p.parentNode.removeChild(p) }, 300);
  try{ if(m.o.aoFechar) m.o.aoFechar() }catch(e){}
 }
 window.uiMorfar = function(botao, o){
  o = o || {};
  // GUARDA: o segundo clique de um clique duplo não desfaz o que o primeiro fez.
  if(!botao || window.event && window.event.type === 'click' && window.event.detail > 1) return null;
  if(_morfo && _morfo.botao === botao){ morfoFechar(); return null }
  morfoFechar();
  var p = document.createElement('div');
  p.className = 'ui-morfo';
  p.setAttribute('role', 'dialog');
  if(o.largura) p.style.setProperty('--ui-morfo-l', o.largura + 'px');
  var d = document.createElement('div');
  d.className = 'dentro';
  if(o.no) d.appendChild(o.no); else d.innerHTML = o.html || '';
  p.appendChild(d);
  document.body.appendChild(p);
  var r = botao.getBoundingClientRect(), q = p.getBoundingClientRect();
  var L = (o.lado === 'esq') ? r.left : (r.right - q.width);
  L = Math.max(12, Math.min(L, window.innerWidth - q.width - 12));
  var T = r.bottom + 6;
  if(T + q.height > window.innerHeight - 12) T = Math.max(12, r.top - q.height - 6);
  p.style.left = Math.round(L) + 'px'; p.style.top = Math.round(T) + 'px';
  p.style.setProperty('--c-t', Math.max(0, r.top - T) + 'px');
  p.style.setProperty('--c-e', Math.max(0, r.left - L) + 'px');
  p.style.setProperty('--c-d', Math.max(0, (L + q.width) - r.right) + 'px');
  p.style.setProperty('--c-b', Math.max(0, (T + q.height) - r.bottom) + 'px');
  botao.setAttribute('aria-expanded', 'true');
  _morfo = {botao: botao, painel: p, o: o};
  void p.offsetWidth;
  requestAnimationFrame(function(){ p.classList.add('aberto') });
  setTimeout(function(){ p.classList.add('aberto') }, 40);
  traduzir();
  return { fechar: morfoFechar, painel: p };
 };
 document.addEventListener('mousedown', function(e){
   if(!_morfo || e.detail > 1 || _morfo.o.fecharFora === false) return;
   if(_morfo.painel.contains(e.target) || _morfo.botao.contains(e.target)) return;
  morfoFechar();
 });
 document.addEventListener('keydown', function(e){
  if(e.key === 'Escape' && _morfo){
   var b = _morfo.botao; morfoFechar();
   try{ b.focus() }catch(err){}
  }
 });

 window.UI_CARREGANDO_MINIMO_MS = 2000;
 window.UI_VISOR_ZOOM_INICIAL = 1.25;
 window.uiCarregando = function(alvo, ligado, texto){
  try{
   var e = (typeof alvo === 'string') ? $(alvo) : alvo;
   if(!e) return null;
   var c = null;
   for(var k = 0; k < e.children.length; k++)
    if(e.children[k].classList.contains('ui-organico')) c = e.children[k];
   if(ligado === false){
    if(!c){ e.removeAttribute('aria-busy'); return null }
    c._uiLigado = false;
    var tira = c;
    // GUARDA: o carregamento fica na tela pelo menos o minimo; desligar antes so agenda a saida.
    var falta = Math.max(0, (Number(window.UI_CARREGANDO_MINIMO_MS) || 0)
                            - (Date.now() - (c._uiDesde || 0)));
    clearTimeout(c._uiApaga);
    c._uiApaga = setTimeout(function(){
     if(tira._uiLigado) return;
     tira.classList.remove('vis');
     tira._uiDesde = 0;
     e.removeAttribute('aria-busy');
     tira._uiTira = setTimeout(function(){
      if(tira.parentNode && !tira._uiLigado) tira.parentNode.removeChild(tira)
     }, 260);
    }, falta);
    return null;
   }
   if(getComputedStyle(e).position === 'static') e.classList.add('ui-organico-alvo');
   // GUARDA: religar antes da saída terminar cancela a remoção pendente.
   if(c){ clearTimeout(c._uiTira); clearTimeout(c._uiApaga); c._uiTira = null;
          c._uiLigado = true; if(!c._uiDesde) c._uiDesde = Date.now();
          c.classList.add('vis') }
   if(!c){
    c = document.createElement('div');
    c.className = 'ui-organico';
    c.setAttribute('role', 'status');
    c.innerHTML = '<span class="ui-organico-txt ui-shimmer" data-radai-frase></span>';
    e.appendChild(c);
    c._uiLigado = true;
    c._uiDesde = Date.now();
    var nova = c;
    // GUARDA: a entrada atrasada não reacende o que já foi desligado.
    requestAnimationFrame(function(){ if(nova._uiLigado) nova.classList.add('vis') });
    setTimeout(function(){ if(nova._uiLigado) nova.classList.add('vis') }, 30);
   }
   if(window.uiTexto) window.uiTexto(c.firstChild, texto || '');
   else c.firstChild.textContent = texto || '';
   e.setAttribute('aria-busy', 'true');
   traduzir();
   return c;
  }catch(err){ return null }
 };

 var UA_COLUNAS = ['Data do exame', 'Paciente', 'ID', 'Modalidade', 'Cortes',
                   'Espessura', 'Estruturas', 'Modo', 'Esforço', 'Tasks', 'Contornada em',
                   'Levou'];
 var UA_EXTRAS = {'Modo': 1, 'Esforço': 1, 'Tasks': 1, 'Contornada em': 1, 'Levou': 1};
 var UA_MODO = {fast: 'Modo de versão anterior', auto: 'AUTO', perso: 'PERSONALIZADO',
                personalizado: 'PERSONALIZADO'};
 var UA_LOTE = 6;
 function uaData(d){
  d = String(d == null ? '' : d).trim();
  return /^[0-9]{8}/.test(d) ? (d.slice(6, 8) + '/' + d.slice(4, 6) + '/' + d.slice(0, 4)) : d;
 }
 function uaEsforco(nivel, mod){
  var niveis = {leve:'Leve',medio:'Médio',alto:'Alto',extra:'Extra',maximo:'Máximo',ultra:'Ultra'};
  return mod === 'MR' ? 'Não se aplica' : (niveis[nivel] || 'Não registrado');
 }
 function uaDuracao(s){
  s = Math.max(0, parseInt(s, 10) || 0);
  if(s < 60) return s + 's';
  var m = Math.floor(s / 60);
  if(m < 60) return m + 'min ' + (s % 60) + 's';
  return Math.floor(m / 60) + 'h ' + (m % 60) + 'min';
 }
 function uaPost(url, corpo, signal){
  return fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'},
                     body: JSON.stringify(corpo || {}), signal: signal})
   .then(function(r){ return r.json() });
 }
 window.uiTabelaAcervo = function(alvo, o){
  o = o || {};
  var cx = (typeof alvo === 'string') ? $(alvo) : alvo;
  if(!cx) return null;
  cx.classList.add('ui-acervo');
   var est = {linhas: [], det: [], marcada: -1, vez: 0, busca: '', controlador:null, carregada:false};
  var url = o.url || '/api/acervo/tabela';
  var urlDet = o.detalhes || '/api/acervo/tabela/detalhes';
  function esq(){ return '<span class="ui-esqueleto ua-esq" aria-hidden="true"></span>' }
  function cab(){
   return '<thead><tr>' + UA_COLUNAS.map(function(c){
    return '<th' + (UA_EXTRAS[c] ? ' class="ua-x"' : '') + ' data-radai-frase>' + esc(c) + '</th>';
   }).join('') + '<th class="ua-acao"><span class="ua-sr" data-radai-frase>Abrir</span></th></tr></thead>';
  }
  function mais(s){
   if(s.sem_rtstruct) return '<div class="ua-mais"><span class="ua-m"><span data-radai-frase>Preparada pelo Vigia</span> '
    + esc((s.quando || '').slice(0, 16)) + '</span></div>';
   return '<div class="ua-mais"><span class="ua-m" data-c2="modo"></span>'
    + '<span class="ua-m"><span data-radai-frase>Esforço</span> · <span data-c2="esforco" data-radai-frase>' + esc(uaEsforco(s.esforco,s.modalidade)) + '</span></span>'
    + '<span class="ua-m" data-c2="tasks" translate="no"></span>'
    + '<span class="ua-m" data-c2="quando"><span data-radai-frase>Contornada em</span> '
    + esc((s.quando || '').slice(0, 16)) + '</span>'
    + '<span class="ua-m" data-c2="levou"><span data-radai-frase>Levou</span> '
    + (s.secs ? esc(uaDuracao(s.secs)) : '&mdash;') + '</span></div>';
  }
  function linha(s, i){
   var falta = (s.estado === 'sem_rs');
   return '<tr data-i="' + i + '"' + (falta ? ' class="ua-falta"' : '') + '>'
    + '<td data-c="data">' + esc(uaData(s.date)) + '</td>'
    + '<td class="ua-nome"><span data-c="nome" translate="no">' + esq() + '</span>' + mais(s) + '</td>'
    + '<td class="mono" data-c="id" translate="no">' + esc(s.pid) + '</td>'
    + '<td data-c="modalidade">' + esq() + '</td>'
    + '<td class="num" data-c="cortes">' + esq() + '</td>'
    + '<td class="num" data-c="espessura">' + esq() + '</td>'
    + '<td class="num" data-c="estruturas">' + (s.sem_rtstruct && !s.estruturas ? '&mdash;' : esc(s.estruturas)) + '</td>'
    + '<td class="ua-x" data-c="modo">' + esq() + '</td>'
    + '<td class="ua-x" data-c="esforco" data-radai-frase>' + esc(uaEsforco(s.esforco,s.modalidade)) + '</td>'
    + '<td class="ua-tasks ua-x" data-c="tasks" translate="no">' + esq() + '</td>'
    + '<td class="mono ua-x" data-c="quando">' + esc((s.quando || '').slice(0, 16)) + '</td>'
    + '<td class="num ua-x" data-c="levou">' + (s.secs ? esc(uaDuracao(s.secs)) : '&mdash;') + '</td>'
    + '<td class="ua-acao">' + (falta
       ? '<span class="sub" data-radai-frase>o arquivo não está mais lá</span>'
       : '<button type="button" class="ui-bt" data-ua-abrir="' + i + '">'
         + '<span data-radai-frase>Abrir</span></button>')
    + '</td></tr>';
  }
  function ajustar(){
   var t = cx.querySelector('table');
   if(!t || !cx.clientWidth) return;
   cx.classList.remove('compacto');
   if(t.scrollWidth > cx.clientWidth + 1) cx.classList.add('compacto');
  }
  function preencher(i, x){
   var tr = cx.querySelector('tr[data-i="' + i + '"]');
   if(!tr) return;
   x = x || {};
   est.det[i] = x;
   function cel(k, v, titulo){
    var td = tr.querySelector('[data-c="' + k + '"]');
    var txt = (v == null || v === '') ? '' : String(v);
    if(td){ td.textContent = txt || '—'; if(titulo) td.title = titulo }
    var m = tr.querySelector('[data-c2="' + k + '"]');
    if(m){ m.textContent = txt; if(titulo) m.title = titulo }
   }
   cel('nome', x.nome);
   cel('modalidade', x.modalidade);
   cel('cortes', x.cortes);
   cel('espessura', x.espessura_mm == null ? '' : (x.espessura_mm + ' mm'));
   var soPreparada = (est.linhas[i] || {}).sem_rtstruct ? 'Preparada pelo Vigia' : '';
   cel('modo', UA_MODO[x.modo] || (soPreparada && window.radaiFrase ? window.radaiFrase(soPreparada) : soPreparada));
   var registro=est.linhas[i]||{}, nivel=uaEsforco(registro.esforco||x.esforco,registro.modalidade||x.modalidade);
   cel('esforco',window.radaiFrase ? window.radaiFrase(nivel) : nivel);
   var t = (x.tasks || []).join(', ');
   cel('tasks', t, t + ((x.protocolos || []).length ? ' · ' + x.protocolos.map(window.radaiNomeDoProtocolo || String).join(', ') : ''));
   var falt = x.faltou || [];
   if(falt.length){
    var ftx = (window.radaiFrase ? window.radaiFrase('Faltou nesta série: %s')
               : 'Faltou nesta série: %s').replace('%s', falt.join(', ').replace(/\\([^)]+\\)/g, function(p){return window.radaiFrase ? window.radaiFrase(p) : p}));
    [tr.querySelector('[data-c="modo"]'), tr.querySelector('[data-c2="modo"]')]
     .forEach(function(a){
      if(!a) return;
      var sp = document.createElement('span');
      sp.className = 'ua-parcial';
      sp.setAttribute('data-radai-frase', '');
      sp.textContent = 'Parcial';
      sp.title = ftx;
      a.appendChild(sp);
      var fl = document.createElement('span');
      fl.className = 'ua-faltou';
      fl.textContent = ftx;
      a.appendChild(fl);
     });
   }
   if(o.filtro){
    var linhaToda = Object.assign({}, est.linhas[i] || {}, x);
    var fica = true;
    try{ fica = o.filtro(linhaToda) !== false }catch(e){}
    tr.hidden = !fica;
   }
  }
   function filtrarBusca(){
    Array.prototype.forEach.call(cx.querySelectorAll('tbody tr[data-i]'), function(tr){
     var i = Number(tr.getAttribute('data-i')), s = Object.assign({}, est.linhas[i] || {}, est.det[i] || {});
     var fica = true;
     try{ if(o.filtro) fica = o.filtro(s) !== false }catch(e){}
     tr.hidden = !fica || (est.busca && tr.textContent.toLowerCase().indexOf(est.busca) < 0);
    });
   }
   cx.addEventListener('input', function(e){
    if(!e.target || !e.target.hasAttribute('data-ua-busca')) return;
    est.busca = e.target.value.trim().toLowerCase(); filtrarBusca(); detalhes(est.vez);
   });
  var linhasVisiveis=null, naTela=new Set(), buscandoDetalhes=false;
  function detalhes(vez){
   if(vez!==est.vez || buscandoDetalhes || !est.controlador)return;
   var indices=[];
   est.linhas.forEach(function(l,i){
    if(est.det[i])return;
    if(l.detalhes_locais){ preencher(i,l.detalhes_locais); return }
    if(indices.length<UA_LOTE && (!linhasVisiveis || naTela.has(i) || est.busca)) indices.push(i);
   });
   if(!indices.length)return;
   buscandoDetalhes=true;
   uaPost(urlDet,{bilhetes:indices.map(function(i){return est.linhas[i].bilhete})},est.controlador.signal)
   .then(function(d){
    if(vez!==est.vez)return;
    var itens=(d && d.itens)||[];
    indices.forEach(function(i,n){ preencher(i,itens[n]||{}) });
    traduzir(); ajustar(); filtrarBusca();
   }).catch(function(){
    if(vez===est.vez) indices.forEach(function(i){preencher(i,{})});
   }).finally(function(){
    if(vez===est.vez){ buscandoDetalhes=false; detalhes(vez) }
   });
  }
  function observarLinhas(){
   var vez=est.vez;
   if(window.IntersectionObserver){
    linhasVisiveis=new IntersectionObserver(function(entries){
     if(vez!==est.vez)return;
     entries.forEach(function(e){
      var i=Number(e.target.getAttribute('data-i'));
      if(e.isIntersecting) naTela.add(i); else naTela.delete(i);
     });
     detalhes(vez);
    });
    cx.querySelectorAll('tr[data-i]').forEach(function(tr){linhasVisiveis.observe(tr)});
   }
   detalhes(vez);
  }
  function msg(txt, ruim, extra){
   cx.innerHTML = '<p class="ua-msg' + (ruim ? ' ruim' : '') + '" data-radai-frase></p>'
    + (extra || '');
   cx.querySelector('.ua-msg').textContent = txt;
   traduzir();
  }
  function pintar(d){
   d = d || {};
   est.linhas = d.series || [];
   est.det = [];
   est.marcada = -1;
   est.vez++;
   cx.removeAttribute('aria-busy');
   if(!est.linhas.length){
    msg(d.erro ? 'não consegui ler o acervo'
        : (o.vazioTexto || 'Nenhuma série foi contornada nesta máquina ainda.'),
        !!d.erro, d.erro ? '' : (o.vazio || ''));
   } else {
     var h = '<label class="ui-acervo-busca">' + ico('buscar')
      + '<input type="search" data-ua-busca aria-label="Pesquisar no acervo" placeholder="Pesquisar no acervo" value="'
      + esc(est.busca) + '"></label><table>' + cab() + '<tbody>';
    est.linhas.forEach(function(s, i){ h += linha(s, i) });
    if(d.sumiram) h += '<tr><td colspan="' + (UA_COLUNAS.length + 1) + '" class="sub">'
     + esc('%s série(s) que esta máquina contornou já não estão no lugar — a pasta foi movida ou apagada.'
           .replace('%s', d.sumiram)) + '</td></tr>';
    cx.innerHTML = h + '</tbody></table>';
     traduzir(); ajustar(); filtrarBusca();
     observarLinhas();
   }
   try{ if(o.aoCarregar) o.aoCarregar(est.linhas.slice()) }catch(e){}
  }
  function suspender(){
   if(linhasVisiveis) linhasVisiveis.disconnect();
   linhasVisiveis=null; naTela.clear(); buscandoDetalhes=false;
   if(est.controlador) est.controlador.abort();
   est.controlador = null; est.vez++;
   cx.removeAttribute('aria-busy');
  }
  function visivel(){return !document.hidden && cx.isConnected && !cx.closest('.ui-modal-veu.saindo,.saindo') && !!cx.getClientRects().length}
  function carregar(){
   suspender(); est.carregada = false;
   if(!visivel()) return Promise.resolve();
   cx.setAttribute('aria-busy', 'true');
   var atual = est.controlador = new AbortController();
   return uaPost(url, {limite: o.limite || 60}, atual.signal).then(function(d){
    if(est.controlador !== atual) return;
    est.carregada = true; pintar(d);
   }).catch(function(){
    if(est.controlador !== atual) return;
    cx.removeAttribute('aria-busy'); msg('não consegui ler o acervo', true);
   });
  }
  function refletirVisibilidade(){
   if(!cx.isConnected){ if(est.controlador) suspender(); return }
   if(!visivel()){ if(est.controlador){ suspender(); est.carregada=false } }
   else if(!est.controlador && !est.carregada) carregar();
  }
  function marcar(i){
   est.marcada = (i == null) ? -1 : Number(i);
   Array.prototype.forEach.call(cx.querySelectorAll('tbody tr[data-i]'), function(tr){
    tr.classList.toggle('on', Number(tr.getAttribute('data-i')) === est.marcada);
   });
  }
  cx.addEventListener('click', function(e){
   var b = e.target.closest ? e.target.closest('[data-ua-abrir]') : null;
   if(!b || !cx.contains(b)) return;
   var i = Number(b.getAttribute('data-ua-abrir'));
   var s = est.linhas[i];
   if(!s) return;
   marcar(i);
   try{ if(o.aoAbrir){ o.aoAbrir(Object.assign({}, s, est.det[i] || {}), i, b); window.radaiMarcoDeUso('selecao_aceita') } }catch(err){}
  });
  var tamanhoAcervo = null;
  if(window.ResizeObserver){
   var largura = -1;
   tamanhoAcervo=new ResizeObserver(function(){
    if(cx.clientWidth === largura) return;
    largura = cx.clientWidth; ajustar();
   }); tamanhoAcervo.observe(cx);
  }
  var observador = window.IntersectionObserver ? new IntersectionObserver(refletirVisibilidade) : null;
  if(observador) observador.observe(cx);
  document.addEventListener('visibilitychange', refletirVisibilidade);
  function fecharTabela(ev){if(ev.target.contains(cx)){suspender();est.carregada=false}}
  document.addEventListener('ui-fechar-leituras', fecharTabela);
  function liberar(){
   document.removeEventListener('ui-fechar-leituras', fecharTabela);
   suspender();
   if(observador) observador.disconnect();
   if(tamanhoAcervo) tamanhoAcervo.disconnect();
   document.removeEventListener('visibilitychange', refletirVisibilidade);
   window.removeEventListener('pagehide', liberar);
   cx._uiAcervoLiberar=null;
  }
  if(cx._uiAcervoLiberar) cx._uiAcervoLiberar();
  cx._uiAcervoLiberar=liberar;
  window.addEventListener('pagehide', liberar);
  refletirVisibilidade();
  return { recarregar: carregar, parar:suspender, destruir:liberar, marcar: marcar, caixa: cx,
           linhas: function(){ return est.linhas.map(function(s, i){
             return Object.assign({}, s, est.det[i] || {}) }) } };
 };

 window.uiAjudaAcervoVazio = '<div class="ua-help"><p><span data-radai-frase>Para contornar uma, vá ao</span> '
   + '<a href="/lote" translate="no">ContourLab</a>.</p>'
   + '<p data-radai-frase>Para ver uma série contornada em outra estação, use a aba Aponte uma pasta.</p></div>';

 window.uiTabelaDaPasta = function(alvo, linhas, aoAbrir, escolhida, bloqueada){
  var cx = typeof alvo === 'string' ? $(alvo) : alvo;
  if(!cx) return;
  cx._uiPastaLinhas = linhas;
  cx._uiPastaAbrir = aoAbrir;
  if(!cx._uiPastaLigada){
   cx._uiPastaLigada = true;
   cx.addEventListener('click', function(ev){
    var botao = ev.target.closest('[data-ui-pasta-abrir]');
    if(!botao || botao.disabled) return;
    var i = Number(botao.getAttribute('data-ui-pasta-abrir')), s = cx._uiPastaLinhas[i];
    if(s && !s.carregando && !s.recusa && !s.recusada && cx._uiPastaAbrir)
     cx._uiPastaAbrir(s, i);
   });
  }
  if(!linhas.length){ cx.hidden = true; cx.textContent = ''; return; }
  var colunas = ['Paciente', 'ID', 'Data do exame', 'Modalidade', 'Cortes',
                 'Espessura', 'Série', 'Conjuntos entregues', 'Abrir'];
  var cabeca = colunas.map(function(c, i){
   return '<th scope="col"' + (i === 8 ? ' class="ua-acao"' : '') + '>' + frase(c) + '</th>';
  }).join('');
  var corpo = linhas.map(function(s, i){
   var d = String(s.date || ''), m = /^(\\d{4})(\\d{2})(\\d{2})$/.exec(d);
   var colunas = [s.nome, s.pid, m ? m[3] + '/' + m[2] + '/' + m[1] : d,
                 s.modalidade, s.cortes, s.espessura_mm != null ? s.espessura_mm + ' mm' : '',
                 s.desc || s.curto];
   var celulas = colunas.map(function(c, j){
    return '<td translate="no"' + (j === 0 ? ' class="ua-nome"'
        : j === 4 || j === 5 ? ' class="num"' : '') + '>' + esc(c == null || c === '' ? '—' : c) + '</td>';
   }).join('');
   var chips = (s.rs || []).map(function(r){
    return '<span translate="no"' + (r.entregue ? ' class="entregue"' : '') + ' title="'
      + esc(r.rotulo || '') + '">' + esc(r.curto || r.rotulo || '—') + '</span>';
   }).join('') + (s.preparada ? '<span>' + frase('Preparada pelo Vigia') + '</span>' : '');
   var proibida = bloqueada || s.carregando || s.recusa || s.recusada || !(s.b || s.bilhete);
   var texto = s.carregando ? 'Lendo os cortes da série…' : s.recusa || s.recusada || 'Abrir';
   return '<tr' + (i === escolhida ? ' class="on"' : '') + '>' + celulas
      + '<td><div class="ua-conjuntos">' + (chips || '—') + '</div></td><td class="ua-acao">'
      + '<button type="button" class="ui-bt" data-ui-pasta-abrir="' + i + '"'
      + (proibida ? ' disabled' : '') + '>' + frase(texto) + '</button></td></tr>';
  }).join('');
  var conteudo = '<table><thead><tr>' + cabeca + '</tr></thead><tbody>' + corpo + '</tbody></table>';
  if(cx._uiPastaHtml !== conteudo || !cx.firstElementChild){
   cx._uiPastaHtml = conteudo;
   cx.innerHTML = conteudo;
  }
  cx.hidden = false;
  traduzir();
 };

 var SEG_N = 0, SEG_BALAO_T = null, SEG_BALAO_DE = null;
 function segCalmo(){
  try{ return !!(window.matchMedia
                 && window.matchMedia('(prefers-reduced-motion: reduce)').matches) }
  catch(e){ return false }
 }
 function segBalao(){
  var b = $('ui-seg-balao');
  if(b) return b;
  b = document.createElement('div');
  b.id = 'ui-seg-balao'; b.className = 'ui-seg-balao';
  b.setAttribute('aria-hidden', 'true');
  document.body.appendChild(b);
  return b;
 }
 function segEsconder(){
  clearTimeout(SEG_BALAO_T);
  var b = $('ui-seg-balao');
  if(b) b.classList.remove('on');
  SEG_BALAO_DE = null;
 }
 function segMostrar(bt, atraso){
  clearTimeout(SEG_BALAO_T);
  var txt = bt ? bt.getAttribute('data-ui-balao') : '';
  if(!txt){ segEsconder(); return }
  SEG_BALAO_T = setTimeout(function(){
   if(!bt.isConnected){ segEsconder(); return }
   var b = segBalao(), rot = bt.querySelector('.ui-seg-txt');
   var tr = window.radaiFrase ? window.radaiFrase(txt) : txt;
   b.innerHTML = '<span class="ui-seg-bt">' + esc(rot ? rot.textContent : '')
     + '</span>' + esc(tr);
   b.classList.remove('on');
   b.style.left = '0px'; b.style.top = '0px';
   var r = bt.getBoundingClientRect(), W = window.innerWidth, H = window.innerHeight;
   var w = b.offsetWidth || 300, h = b.offsetHeight || 80;
   var x = Math.min(r.left + r.width / 2 - w / 2, W - w - 16);
   var y = r.bottom + 8;
   if(y + h > H - 16 && r.top - 8 - h > 16) y = r.top - 8 - h;
   b.style.left = Math.max(16, x) + 'px';
   b.style.top = Math.max(16, y) + 'px';
   void b.offsetWidth;
   b.classList.add('on');
   SEG_BALAO_DE = bt;
  }, atraso || 0);
 }
 function segEmbaralhar(bt){
  var rot = bt.querySelector('.ui-seg-rot'), txt = bt.querySelector('.ui-seg-txt'),
      mex = bt.querySelector('.ui-seg-mex');
  if(!rot || !txt || !mex || segCalmo()) return false;
  var alvo = txt.textContent || '', letras = alvo.replace(/\\s/g, '');
  if(!letras) return false;
  if(bt._uiMex) cancelAnimationFrame(bt._uiMex);
  var t0 = null, DUR = window.UI_SEG_EMBARALHAR_MS || 250;
  rot.classList.add('mexendo');
  function quadro(t){
   if(t0 === null) t0 = t;
   var p = Math.min(1, (t - t0) / DUR), fixas = Math.floor(p * alvo.length), s = '';
   for(var i = 0; i < alvo.length; i++){
    var c = alvo.charAt(i);
    s += (i < fixas || /\\s/.test(c)) ? c
         : letras.charAt(Math.floor(Math.random() * letras.length));
   }
   mex.textContent = s;
   if(p < 1){ bt._uiMex = requestAnimationFrame(quadro); return }
   mex.textContent = '';
   rot.classList.remove('mexendo');
   bt._uiMex = 0;
  }
  bt._uiMex = requestAnimationFrame(quadro);
  return true;
 }

 // GUARDA: um observador só, que mede todos e depois escreve. Medir e escrever um por um refaz a página a cada
 // controle, e uma lista de centenas trava.
 var SEG_RO = null;
 try{
  if(window.ResizeObserver) SEG_RO = new ResizeObserver(function(l){
   var m = l.map(function(x){ return x.target._uiMedir ? x.target._uiMedir() : null });
   l.forEach(function(x, i){ if(m[i]) x.target._uiAcertar(m[i]) });
  });
 }catch(e){ SEG_RO = null }

 window.uiSegmentado = function(alvo, o){
  try{
   o = o || {};
   var s = (typeof alvo === 'string') ? $(alvo) : alvo;
   if(!s || s.tagName !== 'SELECT') return null;
   if(s.getAttribute('data-ui-seg-feito') === '1'){
    var ja = s.previousElementSibling;
    return (ja && ja._uiSeg) ? ja : null;
   }
   if(!s.options || s.options.length < 2) return null;
   var mexe = (o.embaralhar !== undefined) ? !!o.embaralhar
              : (s.getAttribute('data-ui-seg') === 'embaralhar');
   var n = ++SEG_N;
   var cx = document.createElement('div');
   cx.className = 'ui-seg' + (o.classe ? ' ' + o.classe : '');
   cx.setAttribute('role', 'radiogroup');
   var nome = o.rotulo || s.getAttribute('aria-label') || '';
   if(nome) cx.setAttribute('aria-label', nome);
   var ind = document.createElement('span');
   ind.className = 'ui-seg-ind'; ind.setAttribute('aria-hidden', 'true');
   cx.appendChild(ind);
   var bts = [], descs = [], travadas = [];
   for(var i = 0; i < s.options.length; i++){
    var op = s.options[i], v = op.value;
    var b = document.createElement('button');
    b.type = 'button';
    b.setAttribute('role', 'radio');
    b.setAttribute('data-v', v);
    var icn = (o.icones && o.icones[v]) || op.getAttribute('data-ui-icone');
    var bal = (o.baloes && o.baloes[v]) || op.getAttribute('data-ui-balao');
    var tit = op.getAttribute('title');
    b.innerHTML = (icn ? ico(icn) : '') + '<span class="ui-seg-rot">'
      + '<span class="ui-seg-txt"></span>'
      + '<span class="ui-seg-mex" aria-hidden="true"></span></span>';
    b.querySelector('.ui-seg-txt').textContent = op.textContent;
    if(tit) b.setAttribute('title', tit);
    if(bal){
     var d = document.createElement('span');
     d.id = 'ui-seg-' + n + '-' + i; d.className = 'ui-seg-desc'; d.hidden = true;
     d.textContent = bal;
     descs.push(d);
     b.setAttribute('data-ui-balao', bal);
     b.setAttribute('aria-describedby', d.id);
    }
    travadas.push(!!op.disabled);
    cx.appendChild(b);
    bts.push(b);
   }
   descs.forEach(function(d){ cx.appendChild(d) });
   s.parentNode.insertBefore(cx, s);
   s.classList.add('ui-seg-fonte');
   s.setAttribute('data-ui-seg-feito', '1');
   s.tabIndex = -1;
   s.setAttribute('aria-hidden', 'true');

   var pintado = false;
   function medir(){
    var b = bts.filter(function(x){ return x.getAttribute('data-v') === s.value })[0];
    return b ? [b.offsetWidth, b.offsetLeft] : [0, 0];
   }
   function pintar(medida){
    var v = s.value, tudo = !!s.disabled, achou = false;
    if(!Array.isArray(medida)) medida = medir();
    if(tudo) cx.setAttribute('aria-disabled', 'true');
    else cx.removeAttribute('aria-disabled');
    for(var i = 0; i < bts.length; i++){
     var sel = (bts[i].getAttribute('data-v') === v);
     bts[i].disabled = tudo || travadas[i];
     bts[i].setAttribute('aria-checked', sel ? 'true' : 'false');
     bts[i].tabIndex = (sel && !tudo) ? 0 : -1;
     if(sel){
      achou = true;
      if(medida[0]){
       pintado = true;
       ind.style.width = medida[0] + 'px';
       ind.style.transform = 'translateX(' + medida[1] + 'px)';
      }
     }
    }
    ind.style.opacity = achou ? '' : '0';
    if(!achou && !tudo){
     for(var k = 0; k < bts.length; k++) if(!bts[k].disabled){ bts[k].tabIndex = 0; break }
    }
   }
   function semSalto(medida){
    cx.classList.add('sem-salto');
    pintar(medida);
    requestAnimationFrame(function(){ requestAnimationFrame(function(){
     cx.classList.remove('sem-salto') }) });
   }
   function escolher(v){
    if(s.disabled) return false;
    var bt = null;
    for(var k = 0; k < bts.length; k++) if(bts[k].getAttribute('data-v') === v) bt = bts[k];
    if(!bt || bt.disabled) return false;
    if(s.value === v){ pintar(); return false }
    s.value = v;
    var ev;
    try{ ev = new Event('change', {bubbles: true}) }
    catch(e){ ev = document.createEvent('HTMLEvents'); ev.initEvent('change', true, false) }
    s.dispatchEvent(ev);
    pintar();
    if(s.value !== v) return false;
    if(mexe) segEmbaralhar(bt);
    if(o.aoMudar){ try{ o.aoMudar(v) }catch(e){} }
    return true;
   }
   cx.addEventListener('click', function(e){
    var b = e.target.closest ? e.target.closest('button[data-v]') : null;
    if(b && !b.disabled) escolher(b.getAttribute('data-v'));
   });
   cx.addEventListener('keydown', function(e){
    var k = e.key, passo = 0, rtl = false;
    try{ rtl = getComputedStyle(cx).direction === 'rtl' }catch(x){}
    if(k === 'ArrowRight') passo = rtl ? -1 : 1;
    else if(k === 'ArrowLeft') passo = rtl ? 1 : -1;
    else if(k === 'ArrowDown') passo = 1;
    else if(k === 'ArrowUp') passo = -1;
    else if(k === 'Escape'){ segEsconder(); return }
    else if(k !== 'Home' && k !== 'End') return;
    e.preventDefault();
    var vivos = bts.filter(function(b){ return !b.disabled });
    if(!vivos.length) return;
    var i = 0;
    for(var j = 0; j < vivos.length; j++)
     if(vivos[j].getAttribute('aria-checked') === 'true') i = j;
    if(k === 'Home') i = 0;
    else if(k === 'End') i = vivos.length - 1;
    else i = (i + passo + vivos.length) % vivos.length;
    escolher(vivos[i].getAttribute('data-v'));
    try{ vivos[i].focus() }catch(x){}
    segMostrar(vivos[i], 0);
   });
   cx.addEventListener('mouseover', function(e){
    var b = e.target.closest ? e.target.closest('button[data-v]') : null;
    if(b && b !== SEG_BALAO_DE) segMostrar(b, 350);
   });
   cx.addEventListener('mouseleave', segEsconder);
   cx.addEventListener('focusin', function(e){
    var b = e.target.closest ? e.target.closest('button[data-v]') : null;
    if(b) segMostrar(b, 0);
   });
   cx.addEventListener('focusout', function(e){
    if(!e.relatedTarget || !cx.contains(e.relatedTarget)) segEsconder();
   });
   s.addEventListener('change', pintar);
   cx._uiMedir = medir;
   cx._uiAcertar = function(m){ if(pintado) pintar(m); else semSalto(m) };
   if(SEG_RO) SEG_RO.observe(cx);
   else window.addEventListener('resize', pintar);
   semSalto(SEG_RO ? [0, 0] : null);
   cx._uiSeg = true;
   cx._uiPintar = pintar;
   cx._uiSoltar = function(){
    if(SEG_RO) SEG_RO.unobserve(cx);
    window.removeEventListener('resize', pintar);
   };
   cx.uiValor = function(){ return s.value };
   cx.uiEscolher = escolher;
   return cx;
  }catch(err){ return null }
 };
 window.uiSegmentadoTodos = function(){
  try{
   var l = document.querySelectorAll('select[data-ui-seg]'), feitos = 0;
   for(var i = 0; i < l.length; i++) if(window.uiSegmentado(l[i])) feitos++;
   if(feitos) traduzir();
  }catch(e){}
 };
 window.uiSeletorDeTema = function(alvo){
  try{
   var s = (typeof alvo === 'string') ? $(alvo) : alvo;
   if(!s || s.tagName !== 'SELECT' || typeof window.uiTema !== 'function') return null;
   if(s.getAttribute('data-ui-tema-feito') === '1') return s;
   s.setAttribute('data-ui-tema-feito', '1');
   var sincronizar = function(){
    var v = window.uiTemaEscolha ? window.uiTemaEscolha() : 'escuro';
    if(s.value === v) return;
    s.value = v;
    var cx = s.previousElementSibling;
    if(cx && cx._uiPintar) cx._uiPintar();
   };
   s.addEventListener('change', function(){ window.uiTema(s.value) });
   window.addEventListener('radai-tema', sincronizar);
   sincronizar();
   return s;
  }catch(e){ return null }
 };
 document.addEventListener('DOMContentLoaded', function(){
  try{
   var l = document.querySelectorAll('select[data-ui-tema]');
   for(var i = 0; i < l.length; i++) window.uiSeletorDeTema(l[i]);
  }catch(e){}
  window.uiSegmentadoTodos();
 });
 window.addEventListener('scroll', function(){
  var b = $('ui-seg-balao');
  if(b && b.classList.contains('on')){ b.classList.remove('on'); SEG_BALAO_DE = null }
 }, true);

 window.uiTremer = function(alvo){
  try{
   var e = (typeof alvo === 'string') ? ($(alvo) || document.querySelector(alvo)) : alvo;
   if(!e) return null;
   var calmo = !!(window.matchMedia
                  && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
   try{ e.scrollIntoView({block: 'center', behavior: calmo ? 'auto' : 'smooth'}) }
   catch(x){ try{ e.scrollIntoView() }catch(y){} }
   if(window.uiErroCampo) window.uiErroCampo(e);
   var CAMPO = 'input,select,textarea,button,[contenteditable="true"],[tabindex]';
   var f = (e.matches && e.matches(CAMPO)) ? e
           : e.querySelector(CAMPO.replace('[tabindex]', '[tabindex]:not([tabindex="-1"])'));
   try{ (f || e).focus({preventScroll: true}) }catch(x){ try{ (f || e).focus() }catch(y){} }
   return e;
  }catch(err){ return null }
 };

 function lerEntrada(ent, base, saida){
  return new Promise(function(ok){
   if(!ent){ ok(); return }
   if(ent.isFile){
    ent.file(function(f){ saida.push({arquivo:f, caminho: base + f.name}); ok() },
             function(){ ok() });
    return;
   }
   if(!ent.isDirectory){ ok(); return }
   var leitor = ent.createReader(), todos = [];
   (function mais(){
    leitor.readEntries(function(l){
     if(!l.length){
      var p = Promise.resolve();
      todos.forEach(function(x){
       p = p.then(function(){ return lerEntrada(x, base + ent.name + '/', saida) });
      });
      p.then(ok);
      return;
     }
     todos = todos.concat(Array.prototype.slice.call(l));
     mais();
    }, function(){ ok() });
   })();
  });
 }
 function doArrasto(dt){
  var saida = [], itens = dt && dt.items ? Array.prototype.slice.call(dt.items) : [];
  var ents = itens.map(function(it){
   return (it.kind === 'file' && it.webkitGetAsEntry) ? it.webkitGetAsEntry() : null;
  });
  if(ents.some(function(x){ return x })){
   var p = Promise.resolve();
   ents.forEach(function(x){ p = p.then(function(){ return lerEntrada(x, '', saida) }) });
   return p.then(function(){ return saida });
  }
  var fs = dt && dt.files ? Array.prototype.slice.call(dt.files) : [];
  return Promise.resolve(fs.map(function(f){ return {arquivo:f, caminho:f.name} }));
 }
 function doCampo(inp){
  return Array.prototype.slice.call(inp.files || []).map(function(f){
   return {arquivo:f, caminho: f.webkitRelativePath || f.name};
  });
 }
 function envioEstado(z, txt, html){
  var s = z.querySelector('.ui-envio-est'); if(!s) return;
  if(html){ if(window.uiHTML) window.uiHTML(s, html); else s.innerHTML = html }
  else if(window.uiTexto) window.uiTexto(s, txt || ''); else s.textContent = txt || '';
  traduzir();
 }
 function envioBarra(z, f){
  var b = z.querySelector('.ui-envio-barra i');
  if(b) b.style.transform = 'scaleX(' + Math.max(0, Math.min(1, f)).toFixed(3) + ')';
 }
 function envioPorPedacos(z, o, lista){
  var tam = Math.max(65536, Number(o.pedaco) || 4194304);
  var paralelo = Math.max(1, Number(o.paralelo) || 3);
  var total = 0, feito = 0;
  lista.forEach(function(x){ total += x.arquivo.size || 0 });
  z.classList.remove('erro'); z.classList.add('enviando');
  envioBarra(z, 0);
  envioEstado(z, '', '<b>' + lista.length + '</b> ' + frase('arquivo(s)') + ' &middot; '
   + frase(o.leituraLocal ? 'Lendo arquivos na estação' : 'enviando'));
  function umArquivo(x){
   var off = 0;
   function pedaco(){
    var fatia = x.arquivo.slice(off, off + tam);
    return fetch(o.url, {method:'POST', body: fatia, headers:{
      'Content-Type': 'application/octet-stream',
      'X-RadAI-Sessao': o.sessao || '',
      'X-RadAI-Arquivo': encodeURIComponent(x.caminho),
      'X-RadAI-Offset': String(off)}})
     .then(function(r){
      return r.json().catch(function(){ return {} }).then(function(d){
       if(!r.ok || (d && d.erro)) throw new Error((d && d.erro) || ('HTTP ' + r.status));
       if(d && d.sessao) o.sessao = String(d.sessao);
       off += fatia.size; feito += fatia.size;
       envioBarra(z, total ? feito / total : 1);
       if(off < (x.arquivo.size || 0)) return pedaco();
      });
     });
   }
   return pedaco();
  }
  var fila = lista.slice();
  function trabalhador(){
   if(!fila.length) return Promise.resolve();
   return umArquivo(fila.shift()).then(trabalhador);
  }
  // GUARDA: o primeiro arquivo vai sozinho; é ele que abre a sessão que os paralelos usam.
  var inicio = o.sessao ? Promise.resolve() : umArquivo(fila.shift());
  return inicio.then(function(){
   var ts = [];
   for(var k = 0; k < paralelo; k++) ts.push(trabalhador());
   return Promise.all(ts);
  }).then(function(){
   if(!o.fim) return {sessao: o.sessao};
   return fetch(o.fim, {method:'POST', headers:{'Content-Type':'application/json'},
     body: JSON.stringify({sessao: o.sessao || ''})}).then(function(r){
    return r.json().catch(function(){ return {} }).then(function(d){
     if(!r.ok || (d && d.erro)) throw new Error((d && d.erro) || ('HTTP ' + r.status));
     d = d || {}; if(!d.sessao) d.sessao = o.sessao;
     return d;
    });
   });
  }).then(function(d){
   z.classList.remove('enviando');
   envioEstado(z, '', '<b>' + lista.length + '</b> ' + frase('arquivo(s)') + ' &middot; '
    + frase(o.leituraLocal ? 'Leitura concluída' : 'enviado'));
   try{ if(o.aoTerminar) o.aoTerminar([d], lista) }catch(e){}
   return [d];
  }, function(err){
   z.classList.remove('enviando'); z.classList.add('erro');
   envioEstado(z, '', frase(o.leituraLocal ? 'Falha na leitura local' : 'o envio falhou') + ' <code>' + esc(err && err.message) + '</code>');
   try{ if(o.aoErro) o.aoErro(err) }catch(e){}
   throw err;
  });
 }
 window.uiEnviarArquivos = function(zona, lista){
  var z = (typeof zona === 'string') ? $(zona) : zona;
  var o = (z && z._uiEnvio) || {};
  lista = (lista || []).filter(function(x){ return x && x.arquivo });
  if(!z || !o.url){ return Promise.reject(new Error('sem destino')) }
  if(!lista.length){ envioEstado(z, o.leituraLocal ? 'Nenhum arquivo selecionado' : 'nada para enviar'); return Promise.resolve([]) }
  if(o.pedacos) return envioPorPedacos(z, o, lista);
  var porLote = Math.max(1, Number(o.porLote) || 64);
  var total = 0, feito = 0;
  lista.forEach(function(x){ total += x.arquivo.size || 0 });
  var lotes = [];
  for(var k = 0; k < lista.length; k += porLote) lotes.push(lista.slice(k, k + porLote));
  var lote = '', respostas = [];
  z.classList.remove('erro'); z.classList.add('enviando');
  envioBarra(z, 0);
  envioEstado(z, '', '<b>' + lista.length + '</b> ' + frase('arquivo(s)') + ' &middot; '
   + frase(o.leituraLocal ? 'Lendo arquivos na estação' : 'enviando'));
  var p = Promise.resolve();
  lotes.forEach(function(grupo, n){
   p = p.then(function(){
    var fd = new FormData();
    var caminhos = [];
    grupo.forEach(function(x){
     fd.append('arquivos', x.arquivo, x.caminho);
     caminhos.push(x.caminho);
    });
    fd.append('caminhos', JSON.stringify(caminhos));
    fd.append('lote', lote);
    fd.append('ultimo', n === lotes.length - 1 ? '1' : '0');
    var campos = o.campos || {};
    for(var c in campos) if(Object.prototype.hasOwnProperty.call(campos, c))
     fd.append(c, campos[c]);
    return fetch(o.url, {method:'POST', body:fd}).then(function(r){
     return r.json().catch(function(){ return {} }).then(function(d){
      if(!r.ok || (d && d.erro)) throw new Error((d && d.erro) || ('HTTP ' + r.status));
      if(d && d.lote) lote = String(d.lote);
      respostas.push(d);
      grupo.forEach(function(x){ feito += x.arquivo.size || 0 });
      envioBarra(z, total ? feito / total : (n + 1) / lotes.length);
     });
    });
   });
  });
  return p.then(function(){
   z.classList.remove('enviando');
   envioEstado(z, '', '<b>' + lista.length + '</b> ' + frase('arquivo(s)') + ' &middot; '
    + frase(o.leituraLocal ? 'Leitura concluída' : 'enviado'));
   try{ if(o.aoTerminar) o.aoTerminar(respostas, lista) }catch(e){}
   return respostas;
  }, function(err){
   z.classList.remove('enviando'); z.classList.add('erro');
   envioEstado(z, '', frase(o.leituraLocal ? 'Falha na leitura local' : 'o envio falhou') + ' <code>' + esc(err && err.message) + '</code>');
   try{ if(o.aoErro) o.aoErro(err) }catch(e){}
   throw err;
  });
 };
 window.uiEnvio = function(zona, o){
  var z = (typeof zona === 'string') ? $(zona) : zona;
  if(!z) return null;
  z._uiEnvio = o || {};
  if(z.getAttribute('data-ui-envio-feito') === '1') return z;
  z.setAttribute('data-ui-envio-feito', '1');
  var arq = z.querySelector('.ui-envio-arq'), dir = z.querySelector('.ui-envio-dir');
  var img = z.querySelector('.ui-envio-img');
  var fundo = 0;
  function soltar(lista){
   z.classList.remove('engoliu'); void z.offsetWidth; z.classList.add('engoliu');
   setTimeout(function(){ z.classList.remove('engoliu') }, 520);
   return window.uiEnviarArquivos(z, lista).catch(function(){});
  }
  z.addEventListener('dragenter', function(e){ e.preventDefault(); fundo++;
   z.classList.add('sobre') });
  z.addEventListener('dragover', function(e){
   e.preventDefault();
   try{ e.dataTransfer.dropEffect = 'copy' }catch(err){}
   var r = z.getBoundingClientRect();
   var dx = Math.max(-10, Math.min(10, (e.clientX - (r.left + r.width / 2)) / 18));
   z.style.setProperty('--dx', dx.toFixed(1) + 'px');
  });
  z.addEventListener('dragleave', function(){
   fundo = Math.max(0, fundo - 1);
   if(!fundo){ z.classList.remove('sobre'); z.style.setProperty('--dx', '0px') }
  });
  z.addEventListener('drop', function(e){
   e.preventDefault(); fundo = 0;
   z.classList.remove('sobre'); z.style.setProperty('--dx', '0px');
   doArrasto(e.dataTransfer).then(soltar);
  });
  if(z._uiEnvio.pagina){
   // GUARDA: sem isto, soltar o arquivo fora da zona faz o navegador abrir o arquivo e sair da tela.
   var temArquivo = function(e){
    var t = e.dataTransfer && e.dataTransfer.types;
    return !!t && Array.prototype.indexOf.call(t, 'Files') >= 0;
   };
   document.addEventListener('dragover', function(e){
    if(!temArquivo(e) || z.contains(e.target)) return;
    e.preventDefault();
    try{ e.dataTransfer.dropEffect = 'copy' }catch(err){}
    z.classList.add('chamando');
   });
   document.addEventListener('dragleave', function(e){
    if(!e.relatedTarget) z.classList.remove('chamando');
   });
   document.addEventListener('drop', function(e){
    z.classList.remove('chamando');
    if(!temArquivo(e) || z.contains(e.target)) return;
    e.preventDefault();
    doArrasto(e.dataTransfer).then(soltar);
   });
  }
  z.addEventListener('click', function(e){
   var b = e.target.closest ? e.target.closest('[data-envio]') : null;
   if(b){ e.preventDefault();
    var qual = b.getAttribute('data-envio');
    if(qual === 'pasta' && !dir){
     if(z._uiEnvio.aoEscolherPasta) z._uiEnvio.aoEscolherPasta(b);
     return;
    }
    (qual === 'pasta' ? dir : (qual === 'imagem' && img) ? img : arq).click(); return }
   if(e.target === arq || e.target === dir || e.target === img) return;
   arq.click();
  });
  z.addEventListener('keydown', function(e){
   if(e.target !== z) return;
   if(e.key === 'Enter' || e.key === ' '){ e.preventDefault(); arq.click() }
  });
  [arq, dir, img].forEach(function(inp){
   if(!inp) return;
   inp.addEventListener('change', function(){
    var l = doCampo(inp); inp.value = '';
    if(l.length) soltar(l);
   });
  });
  return z;
 };

 var FP = null;
 function fpPedir(corpo, chave){
  var dono=FP, pedidos=dono.pedidos;
  if(corpo.caminho && dono.o.filtroDias){
   corpo.dias=window.uiDias(dono.o.filtroDias); corpo.referencia=dono.referencia;
  }
  if(dono.o.zip) corpo.com_zip=true;
  var anterior=pedidos.get(chave);
  if(anterior) anterior.abort();
  var atual=new AbortController();
  pedidos.set(chave,atual);
  return fetch('/api/lote/pastas', {method:'POST',signal:atual.signal,
   headers:{'Content-Type':'application/json'}, body: JSON.stringify(corpo)})
   .then(function(r){ if(!r.ok) throw Error('HTTP '+r.status); return r.json() }).then(function(d){
    if(dono!==FP || atual.signal.aborted) throw new DOMException('Abort','AbortError');
    if(d.erro) throw Error(d.erro);
    return d;
   }).finally(function(){if(pedidos.get(chave)===atual)pedidos.delete(chave)});
 }
 function fpNorm(c){
  var SEP = new RegExp('[' + String.fromCharCode(92) + '/]+$');
  return String(c || '').replace(SEP, '').toLowerCase();
 }
 function fpMontar(){
  var r = document.createElement('div');
  r.className = 'ui-fp';
  r.innerHTML = '<div class="ui-fp-nav">'
   + '<button type="button" class="ui-bt" data-fp="volta" title="voltar" aria-label="voltar">' + ico('esquerda') + '</button>'
   + '<button type="button" class="ui-bt" data-fp="frente" title="avancar" aria-label="avancar">' + ico('direita') + '</button>'
   + '<button type="button" class="ui-bt" data-fp="sobe" title="subir um nivel" aria-label="subir um nivel">' + ico('acima') + '</button>'
   + '<button type="button" class="ui-bt" data-fp="fav" title="ir para a pasta favorita" aria-label="ir para a pasta favorita">' + ico('estrela') + '</button>'
   + '<input type="text" class="ui-fp-cam" spellcheck="false" aria-label="caminho">'
   + '<button type="button" class="ui-bt" data-fp="ir">' + frase('Ir') + '</button></div>'
   + '<div class="ui-fp-corpo"><aside class="ui-fp-lado" aria-label="unidades">'
   + '<div class="ui-fp-sec">' + frase('Unidades') + '</div>'
   + '<div class="ui-fp-arvore" role="tree"></div>'
   + '<button type="button" class="ui-bt ui-fp-mapear" data-fp="mapear">' + ico('rede')
   + frase('Mapear nova unidade de rede') + '</button>'
   + '<div class="ui-fp-mapa" role="status" aria-live="polite"></div></aside>'
   + '<section class="ui-fp-dir"><div class="ui-fp-ferr">'
   + '<input type="text" class="ui-fp-busca" spellcheck="false" placeholder="buscar nesta pasta &mdash; trecho do nome ou do prontu&aacute;rio">'
   + '<button type="button" class="ui-bt" data-fp="limpar">' + frase('limpar') + '</button>'
   + '<span class="ui-fp-ord" role="group" aria-label="ordenar">'
   + '<button type="button" data-ord="nome" aria-pressed="false">' + frase('Nome') + '</button>'
   + '<button type="button" data-ord="data" aria-pressed="true">' + frase('Data') + '</button></span></div>'
   + '<div class="ui-fp-cabl">' + frase('Nome') + frase('Modificada em') + '</div>'
   + '<div class="ui-fp-lista" role="listbox" aria-label="pastas"></div>'
   + '<div class="ui-fp-msg"></div></section></div>'
   + '<div class="ui-fp-pe"><button type="button" class="ui-bt" data-fp="favoritar"'
   + '>'
   + ico('estrela') + frase('marcar como favorita') + '</button><span class="ui-fp-esp"></span>'
   + '<button type="button" class="ui-bt" data-fp="cancelar">' + frase('Cancelar') + '</button>'
   + '<button type="button" class="ui-bt pri" data-fp="usar">' + frase('Usar esta pasta') + '</button></div>';
  return r;
 }
 function fpQ(s){ return FP.raiz.querySelector(s) }
 function fpErro(el, rotulo, detalhe){
  var h = frase(rotulo) + (detalhe ? ' <code data-radai-t="1" translate="no">' + esc(detalhe) + '</code>' : '');
  if(window.uiHTML) window.uiHTML(el, h); else el.innerHTML = h;
  traduzir();
 }
 function fpBotoes(){
  var aberta = !!FP.aberta && fpQ('.ui-fp-cam').value.trim() === FP.aberta;
  var c=fpQ('.ui-fp-cam').value.trim();
  fpQ('[data-fp="usar"]').disabled = !c || !!FP.carregando || c===FP.falha;
  fpQ('[data-fp="favoritar"]').disabled = !aberta;
  fpQ('.ui-fp-busca').disabled = !aberta && !FP.carregando;
  fpQ('[data-fp="limpar"]').disabled = !aberta;
  fpQ('[data-fp="volta"]').disabled = !(FP.pos > 0);
  fpQ('[data-fp="frente"]').disabled = !(FP.pos < FP.hist.length - 1);
  fpQ('[data-fp="sobe"]').disabled = !FP.pai;
  var bf = fpQ('[data-fp="fav"]'), tf = FP.fav ? 'ir para a pasta favorita'
                                                : 'Nenhuma pasta favorita configurada';
  bf.disabled = !FP.fav;
  bf.setAttribute('title', tf); bf.setAttribute('aria-label', tf);
  Array.prototype.forEach.call(FP.raiz.querySelectorAll('.ui-fp-ord button'), function(b){
   var on = (b.getAttribute('data-ord') === FP.ordem);
   b.setAttribute('aria-pressed', on ? 'true' : 'false');
   b.setAttribute('data-sentido', on ? FP.sentido : '');
  });
 }
 function fpMarcar(){
  var atual = fpNorm(fpQ('.ui-fp-cam').value);
  Array.prototype.forEach.call(FP.raiz.querySelectorAll('.ui-fp-no'), function(n){
   n.classList.toggle('atual', !!atual && fpNorm(n.getAttribute('data-c')) === atual);
  });
 }
 function fpNo(c, rotulo){
  var cx = document.createElement('div');
  cx.innerHTML = '<div class="ui-fp-no" role="treeitem" aria-expanded="false" data-c="'
   + esc(c) + '"><button type="button" class="ui-fp-tg" aria-label="abrir">&#9656;</button>'
   + '<span class="ui-fp-nm" tabindex="0">' + esc(rotulo)
   + '</span></div><div class="ui-fp-filhos" hidden></div>';
  return cx;
 }
 function fpArvore(fresco){
  var arv = fpQ('.ui-fp-arvore');
  arv.innerHTML = '<div class="ui-esqueleto ui-esq-l"></div><div class="ui-esqueleto ui-esq-l"></div>';
  return fpPedir({caminho:'', unidades:true, fresco:!!fresco}, 'arvore').then(function(d){
   arv.innerHTML = '';
   (d.unidades || []).forEach(function(u){ arv.appendChild(fpNo(u.raiz, u.raiz)) });
   fpMarcar(); traduzir();
  }).catch(function(e){ if(e.name!=='AbortError' && FP){
   fpErro(arv, 'Não consegui listar as unidades.', e.message);
   arv.insertAdjacentHTML('beforeend','<button type="button" data-fp="unidades">'+frase('Tentar novamente')+'</button>');
  } });
 }
 function fpExpandir(no){
  var filhos = no.parentNode.querySelector('.ui-fp-filhos'), tg = no.querySelector('.ui-fp-tg');
  if(!filhos.hidden){ var pedido=FP.pedidos.get(no); if(pedido)pedido.abort(); filhos.hidden = true; tg.innerHTML = '&#9656;';
   no.setAttribute('aria-expanded', 'false'); return }
  filhos.hidden = false; tg.innerHTML = '&#9662;'; no.setAttribute('aria-expanded', 'true');
  if(filhos.getAttribute('data-veio')) return;
  filhos.innerHTML = '<div class="ui-esqueleto ui-esq-l"></div>';
  fpPedir({caminho: no.getAttribute('data-c'), ordem:'nome'}, no).then(function(d){
   filhos.setAttribute('data-veio', '1'); filhos.innerHTML = '';
   (d.pastas || []).forEach(function(p){ filhos.appendChild(fpNo(p.caminho, p.nome)) });
   if(!(d.pastas || []).length){ filhos.hidden = true; tg.disabled = true }
   fpMarcar();
  }).catch(function(e){ if(e.name!=='AbortError' && FP){
   filhos.innerHTML = ''; filhos.hidden = true; tg.innerHTML='&#9656;'; no.setAttribute('aria-expanded','false');
   fpErro(fpQ('.ui-fp-msg'), 'Não consegui listar a pasta.', e.message);
  } });
 }
 function fpLista(d){
  var q = (fpQ('.ui-fp-busca').value || '').trim(), partes = [];
  if(q && d.achados >= 0) partes.push('<b>' + esc(d.achados) + '</b> ' + frase('pasta(s) com o termo')
   + ' &laquo;' + esc(q) + '&raquo;');
  if(d.mostrando) partes.push(frase('mostrando') + ' <b>' + esc(d.mostrando) + '</b> '
   + frase('de') + ' <b>' + esc(d.total) + '</b> ' + frase('pastas'));
  if(d.ocultas_data) partes.push(esc(d.ocultas_data)+' '+frase('pasta(s) fora do período'));
  if(d.sem_data) partes.push(esc(d.sem_data)+' '+frase('pasta(s) sem data de modificação'));
  if(d.dica) partes.push(frase(d.dica));
  if(d.erro) partes.push(frase(d.erro) + (d.tipo ? ' <code>' + esc(d.tipo) + '</code>' : ''));
  var m = fpQ('.ui-fp-msg');
  if(window.uiHTML) window.uiHTML(m, partes.join(' &mdash; ')); else m.innerHTML = partes.join(' &mdash; ');
  var pasta = ico('pasta'), h = '';
  (d.pastas || []).forEach(function(p){
   h += '<div class="ui-fp-item" role="option" tabindex="0" data-c="' + esc(p.caminho) + '">'
    + '<span class="ui-fp-n">' + pasta + '<span>' + esc(p.nome) + '</span></span>'
    + '<span class="ui-fp-d">' + (p.data ? esc(p.data) : frase('Data desconhecida')) + '</span></div>';
  });
  if(!h) h = '<div class="ui-fp-item vazio">' + frase(d.caminho ? '(nenhuma subpasta aqui)'
   : 'Escolha uma unidade à esquerda para começar.') + '</div>';
  var l = fpQ('.ui-fp-lista');
  if(window.uiHTML) window.uiHTML(l, h); else l.innerHTML = h;
  traduzir();
 }
 function fpCarregar(c,usar){
  c = String(c || '').trim();
  if(!c) return;
  if(FP.carregando===c){ if(usar) FP.usarAoAbrir=true; return }
  clearTimeout(FP.t);
  FP.carregando=c; FP.usarAoAbrir=!!usar; FP.falha=''; FP.aberta=''; FP.pai='';
  fpQ('.ui-fp-cam').value=c; fpQ('.ui-fp-msg').textContent=''; fpBotoes();
  fpPedir({caminho:c, busca:(fpQ('.ui-fp-busca').value || '').trim(),
           ordem:FP.ordem, sentido:FP.sentido}, 'lista').then(function(d){
   FP.carregando=''; FP.aberta = d.caminho || c;
   fpQ('.ui-fp-cam').value = FP.aberta;
   FP.pai = d.pai || '';
   fpBotoes(); fpLista(d); fpMarcar();
   if(FP.procurar) fpProcurar(d);
   if(FP.usarAoAbrir) fpAcao('usar');
  }).catch(function(e){ if(e.name!=='AbortError' && FP){
   FP.carregando=''; FP.falha=c; FP.usarAoAbrir=false; fpBotoes();
   fpQ('.ui-fp-lista').innerHTML='';
   var m=fpQ('.ui-fp-msg');
   fpErro(m, 'Não consegui listar a pasta.', e.message);
   m.insertAdjacentHTML('beforeend',' <button type="button" class="ui-bt" data-fp="ir">'+frase('Tentar novamente')+'</button>');
  } });
 }
 /* Do que foi arrastado só chega o nome: procura na pasta aberta, na que está acima e na favorita.
    GUARDA: abre a pasta, mas quem confirma é a pessoa; duas pastas podem ter o mesmo nome. */
 function fpProcurar(d){
  var nome = FP.procurar.toLowerCase(), base = fpNorm(d.caminho).split(/[\\\\/]/).pop();
  var igual = base === nome ? d.caminho : ((d.pastas || []).filter(function(p){ return p.nome.toLowerCase() === nome })[0] || {}).caminho;
  FP.vistas.push(d.caminho);
  var outra = !igual && [d.pai, FP.fav].filter(function(c){ return c && FP.vistas.map(fpNorm).indexOf(fpNorm(c)) < 0 })[0];
  if(!outra){ FP.procurar = ''; fpQ('.ui-fp-busca').value = '' }
  if(igual === d.caminho) fpCarregar(igual); else fpNavegar(igual || outra || FP.vistas[0]);
 }
 function fpNavegar(c){
  FP.hist = FP.hist.slice(0, FP.pos + 1);
  if(FP.hist[FP.hist.length - 1] !== c) FP.hist.push(c);
  FP.pos = FP.hist.length - 1;
  fpCarregar(c);
 }
 function fpAcao(a){
  if(a === 'volta' && FP.pos > 0){ FP.pos--; fpCarregar(FP.hist[FP.pos]) }
  else if(a === 'frente' && FP.pos < FP.hist.length - 1){ FP.pos++; fpCarregar(FP.hist[FP.pos]) }
  else if(a === 'sobe' && FP.pai) fpNavegar(FP.pai);
  else if(a === 'fav' && FP.fav) fpNavegar(FP.fav);
  else if(a === 'ir') fpNavegar(fpQ('.ui-fp-cam').value || '');
  else if(a === 'unidades') fpArvore(true);
  else if(a === 'limpar'){ fpQ('.ui-fp-busca').value = ''; fpCarregar(fpQ('.ui-fp-cam').value || '') }
  else if(a === 'cancelar') FP.modal.fechar();
  else if(a === 'usar'){
   var c = fpQ('.ui-fp-cam').value.trim(), o = FP.o, referencia=FP.referencia;
   if(!c || c===FP.falha) return;
   if(c!==FP.aberta){fpCarregar(c,true); return}
   FP.modal.fechar();
   try{ if(o.aoUsar) o.aoUsar(c,referencia) }catch(e){}
  } else if(a === 'favoritar'){
   var cf = fpQ('.ui-fp-cam').value || '';
   if(!cf) return;
   var dono=FP;
   fetch('/api/lote/favorita', {method:'POST',signal:dono.vida.signal, headers:{'Content-Type':'application/json'},
    body: JSON.stringify({caminho:cf})}).then(function(r){ return r.json() }).then(function(d){
    if(FP!==dono) return;
    if(d && d.erro){ fpErro(fpQ('.ui-fp-msg'), 'Não consegui marcar a pasta como favorita.', d.erro); return }
    FP.fav = (d && d.favorita) || cf; fpBotoes();
   }).catch(function(){});
  } else if(a === 'mapear'){
   var eu = FP, bm = fpQ('[data-fp="mapear"]'), mm = fpQ('.ui-fp-mapa');
   bm.disabled = true;
   fpErro(mm, 'A janela do Windows abriu: escolha a letra e a pasta de rede. Se ela não aparecer, procure na barra de tarefas.');
   fetch('/api/pastas/mapear', {method:'POST', signal:eu.vida.signal, headers:{'Content-Type':'application/json'},
    body:'{}'}).then(function(r){ return r.json() }).then(function(d){
    if(FP !== eu) return;
    bm.disabled = false;
    var novas = (d && d.novas) || [];
    var h = novas.length ? frase('Unidade mapeada:') + ' <b translate="no">' + esc(novas.join(' ')) + '</b>'
            : ((d && d.erro) ? frase(d.erro) : '');
    if(window.uiHTML) window.uiHTML(mm, h); else mm.innerHTML = h;
    traduzir();
    fpArvore(true);
   }).catch(function(e){
    if(FP !== eu) return;
    bm.disabled = false;
    fpErro(mm, 'Não consegui abrir o mapeamento de unidade.', e);
   });
  }
 }
 window.uiExplorador = function(o){
  o = o || {};
  if(FP && FP.modal) FP.modal.fechar();
  var raiz = fpMontar();
  var dono=FP = {o:o, raiz:raiz, hist:[], pos:-1, pai:'', aberta:'', fav:'', ordem:'nome', sentido:'asc', t:null,
                 pedidos:new Map(), vida:new AbortController(), referencia:Date.now()/1000,
                 procurar:o.procurar || '', vistas:[]};
  var filtro=o.filtroDias, grupo=filtro && filtro.closest('.ui-dias'), marcador;
  function aplicarData(){
   if(FP!==dono)return;
   var c=dono.carregando || dono.aberta || fpQ('.ui-fp-cam').value;
   dono.carregando=''; dono.usarAoAbrir=false;
   dono.pedidos.forEach(function(ctrl){ctrl.abort()});
   fpArvore(false);
   if(c)fpCarregar(c);
  }
  if(grupo){
   if(o.diasPadrao!=null && window.uiDias) window.uiDias(filtro, o.diasPadrao);
   if(window.uiDataDeHoje)window.uiDataDeHoje(filtro,dono.referencia*1000);
   marcador=document.createComment('filtro de data');grupo.before(marcador);
   var rotulo=grupo.querySelector('.ui-dias-rot');if(rotulo){if(window.uiTexto)window.uiTexto(rotulo,'Pastas modificadas');else rotulo.textContent='Pastas modificadas';}
   raiz.querySelector('.ui-fp-corpo').before(grupo);grupo.style.display='';
   filtro.addEventListener('change',aplicarData);
   dono.ordem='data';dono.sentido='desc';
  }
  function descartar(){
   if(grupo && marcador.parentNode){
    filtro.removeEventListener('change',aplicarData);
    grupo.style.display='none';marcador.replaceWith(grupo);
   }
   clearTimeout(dono.t); dono.vida.abort();
   dono.pedidos.forEach(function(p){p.abort()}); dono.pedidos.clear();
   window.removeEventListener('pagehide',descartar);
   document.removeEventListener('visibilitychange', ocultar);
   if(FP===dono) FP=null;
  }
  window.addEventListener('pagehide',descartar);
  function ocultar(){ if(document.hidden && FP===dono) dono.modal.fechar() }
  document.addEventListener('visibilitychange',ocultar);
  FP.modal = window.uiModal({titulo: o.titulo || 'Escolher a pasta', no: raiz, largura: 940,
   origem: o.origem, classe:'ui-fp-modal', aoFechar:descartar});
  raiz.addEventListener('click', function(e){
   if(FP!==dono) return;
   var b = e.target.closest ? e.target.closest('[data-fp]') : null;
   if(b){ fpAcao(b.getAttribute('data-fp')); return }
   var ord = e.target.closest ? e.target.closest('.ui-fp-ord button') : null;
   if(ord){
    var k = ord.getAttribute('data-ord');
    if(FP.ordem === k) FP.sentido = (FP.sentido === 'asc') ? 'desc' : 'asc';
    else { FP.ordem = k; FP.sentido = (k === 'data') ? 'desc' : 'asc' }
    fpBotoes(); if(FP.aberta) fpCarregar(FP.aberta); return;
   }
   var tg = e.target.closest ? e.target.closest('.ui-fp-tg') : null;
   if(tg){ fpExpandir(tg.parentNode); return }
   var nm = e.target.closest ? e.target.closest('.ui-fp-nm') : null;
   if(nm){ fpNavegar(nm.parentNode.getAttribute('data-c')); return }
   var it = e.target.closest ? e.target.closest('.ui-fp-item[data-c]') : null;
   if(it) fpNavegar(it.getAttribute('data-c'));
  });
  raiz.addEventListener('keydown', function(e){
   if(FP!==dono) return;
   if(e.key !== 'Enter' && e.key !== ' ') return;
   var it = e.target.closest ? e.target.closest('.ui-fp-item[data-c], .ui-fp-nm') : null;
   if(!it) return;
   e.preventDefault();
   var c = it.getAttribute('data-c') || it.parentNode.getAttribute('data-c');
   fpNavegar(c);
  });
  raiz.addEventListener('dblclick',function(e){
   var it=e.target.closest('.ui-fp-item[data-c]');
   if(FP===dono && it) fpCarregar(it.getAttribute('data-c'),true);
  });
  fpQ('.ui-fp-cam').addEventListener('input',function(){
   if(FP!==dono) return;
   clearTimeout(dono.t);
   var pedido=dono.pedidos.get('lista'); if(pedido) pedido.abort();
   dono.carregando=''; dono.falha=''; dono.usarAoAbrir=false; dono.aberta=''; dono.pai='';
   fpQ('.ui-fp-lista').innerHTML=''; fpQ('.ui-fp-msg').textContent=''; fpBotoes();
  });
  fpQ('.ui-fp-cam').addEventListener('keydown', function(e){
   if(FP===dono && e.key === 'Enter'){ e.preventDefault(); fpAcao('ir') } });
  fpQ('.ui-fp-busca').addEventListener('input', function(){
   if(FP!==dono) return;
   if(FP.t) clearTimeout(FP.t);
   var pasta=dono.aberta||dono.carregando||fpQ('.ui-fp-cam').value, antiga=dono.pedidos.get('lista');
   if(antiga)antiga.abort();
   dono.carregando='';dono.usarAoAbrir=false;
   FP.t = setTimeout(function(){if(FP===dono && pasta)fpCarregar(pasta)},260);
  });
  fpQ('.ui-fp-cam').value=o.inicial || '';
  fpQ('.ui-fp-busca').value=dono.procurar;
  fpBotoes();
  fpArvore();
  fpLista({pastas:[], caminho:''});
  // GUARDA: a pasta já escolhida abre listada; antes só a troca do filtro de data a listava.
  if(String(o.inicial || '').trim()) fpNavegar(String(o.inicial).trim());
  fetch('/api/lote/favorita', {method:'POST', signal:dono.vida.signal, headers:{'Content-Type':'application/json'},
   body:'{}'}).then(function(r){ return r.json() }).then(function(d){
    if(FP!==dono)return;
    FP.fav = (d && d.favorita) || ''; fpBotoes();
    if(FP.fav && FP.pos < 0 && !fpQ('.ui-fp-cam').value) fpNavegar(FP.fav);
   }).catch(function(){});
  return { fechar: FP.modal.fechar };
 };
})();
</script>
"""

ICONES_DOS_COMPONENTES = (u"fechar", u"esquerda", u"direita", u"acima",
                          u"estrela", u"pasta", u"subir", u"mais",
                          u"alerta", u"desmarcar", u"sol", u"lua", u"monitor",
                          u"rede", u"buscar")


def moldes_de_icone():
    return u"".join(u'<template id="ui-ico-%s">%s</template>' % (n, icone(n))
                    for n in ICONES_DOS_COMPONENTES)


CSS_EXPLORADOR = u"""
.ui-fp-modal .ui-modal-corpo{padding:14px 16px 16px}
.ui-fp-nav{display:flex;align-items:center;gap:6px;margin:0 0 10px}
.ui-fp-nav .ui-bt{padding:7px 9px;min-width:32px}
.ui-fp-nav .ui-bt .ui-ic{margin:0}
.ui-fp-nav .ui-bt:disabled{opacity:.35}
.ui-fp-cam{flex:1 1 auto;min-width:0}
.ui-fp-corpo{display:grid;grid-template-columns:220px minmax(0,1fr);gap:12px}
.ui-fp-lado{border:1px solid var(--line);border-radius:var(--r-md);
 background:var(--bg-1);padding:6px;max-height:420px;overflow:auto}
.ui-fp-sec{font:600 10px/1.4 var(--font-mono);letter-spacing:.5px;
 text-transform:uppercase;color:var(--text-dim);padding:4px 6px 6px}
.ui-fp-no{display:flex;align-items:center;gap:2px;border-radius:5px;
 font-size:12px;color:var(--text-muted);min-height:26px}
.ui-fp-no.atual{background:var(--accent-fraco);color:var(--text)}
.ui-fp-tg{background:none;border:0;color:var(--text-dim);width:20px;height:22px;
 padding:0;font-size:10px;cursor:pointer;flex:0 0 auto}
.ui-fp-tg:hover{color:var(--accent)}
.ui-fp-tg[disabled]{visibility:hidden}
.ui-fp-nm{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;
 white-space:nowrap;cursor:pointer;padding:3px 4px;border-radius:4px}
.ui-fp-nm:hover{color:var(--text)}
.ui-fp-tipo{font:400 9.5px/1 var(--font-mono);color:var(--text-dim);margin-left:6px;
 text-transform:uppercase;letter-spacing:.4px}
.ui-fp-filhos{padding-left:14px}
.ui-fp-dir{min-width:0;display:flex;flex-direction:column}
.ui-fp-ferr{display:flex;align-items:center;gap:8px;margin:0 0 8px;flex-wrap:wrap}
.ui-fp-busca{flex:1 1 180px;min-width:0}
.ui-fp-ord{display:inline-flex;border:1px solid var(--line-strong);
 border-radius:var(--r-md);overflow:hidden}
.ui-fp-ord button{border:0;padding:7px 11px;font-size:12px;cursor:pointer;
 background:var(--panel-2);color:var(--text-muted)}
.ui-fp-ord button + button{border-left:1px solid var(--line-strong)}
.ui-fp-ord button[aria-pressed="true"]{background:var(--accent-fraco);color:var(--text)}
.ui-fp-ord button[data-sentido="asc"]::after{content:" ▲";font-size:9px}
.ui-fp-ord button[data-sentido="desc"]::after{content:" ▼";font-size:9px}
.ui-fp-cabl{display:grid;grid-template-columns:minmax(0,1fr) 128px;gap:8px;
 padding:5px 10px;font:600 10px/1.4 var(--font-mono);letter-spacing:.4px;
 text-transform:uppercase;color:var(--text-dim);border-bottom:1px solid var(--line)}
.ui-fp-lista{max-height:360px;min-height:180px;overflow:auto;
 border:1px solid var(--line);border-top:0;border-radius:0 0 var(--r-md) var(--r-md);
 padding:4px}
.ui-fp-item{display:grid;grid-template-columns:minmax(0,1fr) 128px;gap:8px;
 align-items:center;padding:6px 10px;border-radius:6px;cursor:pointer;
 font-size:12.5px;color:var(--text-muted)}
.ui-fp-item .ui-fp-n{display:flex;align-items:center;gap:7px;min-width:0;
 overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ui-fp-item .ui-fp-d{font:400 11.5px/1.3 var(--font-mono);color:var(--text-dim);
 font-variant-numeric:tabular-nums}
.ui-fp-item:hover,.ui-fp-item:focus-visible{background:var(--panel-2);
 color:var(--text);outline:0}
.ui-fp-item.vazio{cursor:default;display:block;color:var(--text-dim)}
.ui-fp-msg{font-size:12px;color:var(--text-dim);margin:6px 0 0;min-height:16px}
.ui-fp-pe{display:flex;align-items:center;gap:8px;margin-top:12px;flex-wrap:wrap}
.ui-fp-esp{flex:1 1 auto}
@media (max-width:640px){
 .ui-fp-corpo{grid-template-columns:1fr}
 .ui-fp-lado{max-height:150px}
 .ui-fp-cabl,.ui-fp-item{grid-template-columns:minmax(0,1fr) 104px}
}
.ui-fp-mapear{width:100%;justify-content:flex-start;margin:8px 0 0;padding:7px 9px;
 font-size:12px;text-align:left}
.ui-fp-mapear .ui-ic{margin-right:6px}
.ui-fp-mapa{font-size:11.5px;line-height:1.45;color:var(--text-dim);padding:6px 4px 0}
.ui-fp-mapa:empty{display:none}
.ui-fp-mapa b{color:var(--text)}
"""


CSS_VARREDURA = u"""
 [data-ui-carregando]{opacity:.7;cursor:progress}
 .ui-numero-pop{display:inline-block;animation:uiNumeroPop .22s cubic-bezier(.22,1,.36,1)}
 @keyframes uiNumeroPop{from{opacity:.3;transform:translateY(4px) scale(.88)}to{opacity:1;transform:none}}
 @media(prefers-reduced-motion:reduce){.ui-numero-pop{animation:none}}
 .ui-pensa{--ui-pensa-troca:150ms;--ui-pensa-curva:ease-in-out;
 --ui-pensa-dist:8px;--ui-pensa-borra:2px;--ui-pensa-brilho:2000ms;
 position:relative;display:block;width:100%;height:1.5em;
 font:500 14px/1.5 var(--font-display);color:var(--text-muted);text-align:center}
.ui-pensa-linha{position:absolute;left:0;right:0;top:0;display:block;
 white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
 transform:translateY(0);filter:blur(0);opacity:1;
 transition:transform var(--ui-pensa-troca) var(--ui-pensa-curva),
  filter var(--ui-pensa-troca) var(--ui-pensa-curva),
  opacity var(--ui-pensa-troca) var(--ui-pensa-curva)}
.ui-pensa-linha::before{content:attr(data-t);position:absolute;inset:0;
 pointer-events:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
 background-image:linear-gradient(90deg,transparent 0%,transparent 40%,
  var(--text) 50%,transparent 60%,transparent 100%);
 background-size:400% 100%;background-repeat:no-repeat;
 -webkit-background-clip:text;background-clip:text;color:transparent;
 -webkit-text-fill-color:transparent;
 animation:uiPensaBrilho var(--ui-pensa-brilho) linear infinite}
@keyframes uiPensaBrilho{from{background-position:100% 0}to{background-position:0% 0}}
.ui-pensa-linha.sai{transform:translateY(calc(var(--ui-pensa-dist) * -1));
 filter:blur(var(--ui-pensa-borra));opacity:0}
.ui-pensa-linha.entra{transition:none;transform:translateY(var(--ui-pensa-dist));
 filter:blur(var(--ui-pensa-borra));opacity:0}
.ui-pensa.parou .ui-pensa-linha::before{display:none}
.ui-pensa.parou .ui-pensa-linha{color:var(--text)}

.ui-troca{transform:translateY(0);filter:blur(0);opacity:1;
 transition:transform 150ms ease-in-out,filter 150ms ease-in-out,
  opacity 150ms ease-in-out}
.ui-troca.ui-troca-sai{transform:translateY(-4px);filter:blur(2px);opacity:0}
.ui-troca.ui-troca-entra{transition:none;transform:translateY(4px);
 filter:blur(2px);opacity:0}

.ui-certo{--ui-certo-l:24;display:inline-grid;place-items:center;width:44px;
 height:44px;box-sizing:border-box;border-radius:50%;
 background:var(--fundo-ok);border:1px solid var(--borda-ok);
 color:var(--success);opacity:0;transform-origin:center}
.ui-certo svg{display:block;overflow:visible;width:24px;height:24px}
.ui-certo svg path{stroke-dasharray:var(--ui-certo-l);
 stroke-dashoffset:var(--ui-certo-l)}
.ui-certo.on{animation:uiCertoNasce 500ms cubic-bezier(.22,1,.36,1) forwards,
 uiCertoGira 500ms cubic-bezier(.22,1,.36,1) forwards,
 uiCertoBorra 500ms cubic-bezier(.22,1,.36,1) forwards,
 uiCertoSobe 500ms cubic-bezier(.34,1.35,.64,1) forwards}
.ui-certo.on svg path{animation:uiCertoTraca 500ms cubic-bezier(.22,1,.36,1) 80ms forwards}
@keyframes uiCertoNasce{from{opacity:0}to{opacity:1}}
@keyframes uiCertoGira{from{transform:rotate(80deg)}to{transform:rotate(0deg)}}
@keyframes uiCertoBorra{from{filter:blur(10px)}to{filter:blur(0)}}
@keyframes uiCertoSobe{from{translate:0 40px}to{translate:0 0}}
@keyframes uiCertoTraca{to{stroke-dashoffset:0}}

.ui-ler{position:relative;isolation:isolate;overflow:hidden;display:flex;
 flex-direction:column;align-items:center;justify-content:center;gap:8px;
 min-height:176px;padding:20px;box-sizing:border-box;
 border-radius:var(--r-xl);border:1px solid var(--line);background:var(--panel-2)}
.ui-ler::before,.ui-ler::after{content:"";position:absolute;z-index:-1;
 width:70%;height:90%;border-radius:50%;filter:blur(38px);opacity:.5;
 background:radial-gradient(circle at 50% 50%,var(--accent),transparent 68%);
 transition:opacity .4s ease}
.ui-ler::before{left:-10%;top:-30%;animation:uiOrgA 7.5s ease-in-out infinite alternate}
.ui-ler::after{right:-12%;bottom:-34%;
 background:radial-gradient(circle at 50% 50%,var(--mod-bridge),transparent 66%);
 animation:uiOrgB 9s ease-in-out infinite alternate}
.ui-ler.pronto::before,.ui-ler.pronto::after{animation-play-state:paused;opacity:.3}
.ui-ler-marca{display:grid;place-items:center;height:44px}
.ui-ler-pensa{display:block;width:100%;max-width:560px}
.ui-ler-conta{display:flex;flex-wrap:wrap;justify-content:center;gap:0 4px;
 min-height:17px;font:400 12px/1.4 var(--font-mono);color:var(--text-dim);
 font-variant-numeric:tabular-nums}
.ui-ler-conta>span+span::before{content:"\\00B7";margin-right:4px;color:var(--text-dim)}
.ui-ler-lista{list-style:none;margin:10px 0 0;padding:0;max-height:168px;
 overflow:auto;border-top:1px solid var(--line)}
.ui-ler-lista:empty{display:none}
.ui-ler-lista li{display:grid;grid-template-columns:34px minmax(0,1fr) auto auto;
 gap:10px;align-items:baseline;padding:6px 4px;border-bottom:1px solid var(--line);
 font-size:12.5px;color:var(--text-muted);
 animation:uiRevela .34s cubic-bezier(.22,1,.36,1) both}
.ui-ler-lista .md{font:600 10.5px/1 var(--font-mono);letter-spacing:.06em;
 color:var(--text-dim)}
.ui-ler-lista .ds{color:var(--text);overflow:hidden;text-overflow:ellipsis;
 white-space:nowrap}
.ui-ler-lista .nm{font-family:var(--font-mono);font-variant-numeric:tabular-nums;
 color:var(--text-dim);white-space:nowrap}

.ui-dias{display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;
 font-size:12.5px;color:var(--text-muted)}
.ui-dias-rot{white-space:nowrap}
.ui-dias .ui-seg>button{padding:5px 10px;font-size:12px}
.ui-vl-est{display:flex;align-items:center;gap:8px 10px;flex-wrap:wrap;
 min-height:30px;margin:0 0 8px;font-size:12.5px;color:var(--text-muted)}
.ui-vl-est:empty{display:none}
.ui-vl-est .ui-vl-n{display:inline-flex;gap:0 4px;flex-wrap:wrap}
.ui-vl-est .ui-vl-n>span+span::before{content:"\\00B7";margin-right:4px}
.ui-vl-est .ui-bt{padding:5px 11px;font-size:12px}
.ui-vl-aviso{display:block;width:100%;color:var(--text-dim)}
.ui-carregar [hidden]{display:none !important}
.ui-carregar-form{display:flex;flex-direction:column;gap:14px;align-items:flex-start}
.ui-carregar-linha{display:flex;gap:8px;width:100%;flex-wrap:wrap}
.ui-carregar-linha input{flex:1;min-width:180px}
.ui-carregar-form[hidden]{display:none}
.ui-fav{padding:7px 9px;min-width:34px}
.ui-fav .ui-ic{margin:0}
.ui-fav:not(:disabled) .ui-ic{color:var(--warn)}

@media (prefers-reduced-motion:reduce){
 .ui-pensa-linha{transition:none !important;transform:none !important;
  filter:none !important}
 .ui-pensa-linha::before{display:none !important}
 .ui-troca{transition:none !important}
 .ui-certo.on{animation:none !important;opacity:1}
 .ui-certo.on svg path{animation:none !important;stroke-dashoffset:0 !important}
 .ui-ler::before,.ui-ler::after{animation:none;transition:none}
 .ui-ler-lista li{animation:none}
}
"""


VARREDURA_JS = u"""
<script id="radai-ui-varrer-js">
(function(){
 function $(id){ return document.getElementById(id) }
 function no(a){ return (typeof a === 'string') ? $(a) : a }
 function esc(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;')
  .replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;') }
 function traduzir(){ try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){} }
 function frase(t){ return '<span data-radai-frase>' + esc(t) + '</span>' }
 function calmo(){
  try{ return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) }
  catch(e){ return false }
 }
 function texto(alvo, t){ if(window.uiTexto) window.uiTexto(alvo, t); else alvo.textContent = t }
 function html(alvo, h){ if(window.uiHTML) window.uiHTML(alvo, h); else alvo.innerHTML = h }
 function post(url, corpo, signal){
  return fetch(url, {method:'POST', signal:signal, headers:{'Content-Type':'application/json'},
                     body: JSON.stringify(corpo || {})}).then(function(r){ return r.json() });
 }
 function molde(t, vals){
  var k = 0;
  return String(t).replace(/%s/g, function(){ var v = vals[k++]; return v == null ? '' : String(v) });
 }
 window.uiMolde = function(t, vals){
  var chave = window.radaiFrase ? window.radaiFrase(t) : t;
  return molde(chave, vals);
 };

 window.UI_PENSA_SEGURA_MS = 2000;
 window.UI_PENSA_TROCA_MS = 150;
 window.UI_PENSA_FOLGA_MS = 50;
 window.UI_TROCA_MS = 150;
 window.UI_CERTO_MS = 580;

 window.uiAnel = function(canvas, opcoes){
  const g=canvas?.getContext?.('2d');
  if(!g)return {pulso(){},parar(){}};
  const preferencia=window.matchMedia('(prefers-reduced-motion: reduce)');
  let vivo=true,raf=0,timer=0,energia=0,marca=0;
  function frear(){clearTimeout(timer);cancelAnimationFrame(raf);timer=0;raf=0}
  function desenho(ms){
   if(!vivo||document.hidden)return;
   const mov=!preferencia.matches&&!opcoes?.estatico;
   const w=canvas.width,h=canvas.height,d=Math.min(w,h),cx=w/2,cy=h/2,t=mov?ms*.00035:0;
   g.clearRect(0,0,w,h);
   const grad=g.createLinearGradient(.16*w,.60*h,.80*w,.31*h);
   grad.addColorStop(0,'#4da3ff');grad.addColorStop(.48,'#3dd9f0');grad.addColorStop(1,'#9d8bff');
   g.strokeStyle=grad;
   for(let k=0;k<3;k++){
    g.beginPath();g.lineWidth=d*(.006+.003*k);g.globalAlpha=.44+k*.21;
    for(let i=0;i<=80;i++){
     const a=2*Math.PI*i/80;
     const r=d*(.333+k*.012+(.016+.013*energia)*Math.sin(a*3+t+k*.7)+.009*Math.sin(a*5-t*1.3+k*.4));
     const x=cx+Math.cos(a)*r,y=cy+Math.sin(a)*r;
     if(i)g.lineTo(x,y);else g.moveTo(x,y);
    }
    g.closePath();g.stroke();
   }
   const ang=mov?ms*.0018:marca;
   g.globalAlpha=.4+.5*energia;g.beginPath();g.strokeStyle='#e2f2ff';g.lineWidth=d*.008;
   g.arc(cx,cy,d*.343,ang,ang+.72);g.stroke();g.globalAlpha=1;
   if(mov){energia*=.86;timer=setTimeout(()=>{raf=requestAnimationFrame(desenho)},80)}
  }
  function renovar(){frear();if(vivo&&!document.hidden)desenho(performance.now())}
  preferencia.addEventListener('change',renovar);document.addEventListener('visibilitychange',renovar);
  renovar();
  return {
   pulso(){if(!vivo||document.hidden)return;energia=Math.min(1,energia+.55);marca=(marca+.63)%(2*Math.PI);if(preferencia.matches)renovar()},
   parar(){vivo=false;frear();preferencia.removeEventListener('change',renovar);document.removeEventListener('visibilitychange',renovar)}
  };
 };

 function pintarLinha(linha, entrada){
  var cru=!!(entrada && entrada.cru===true), t=cru?entrada.t:entrada;
  linha.setAttribute('data-fonte',t);
  if(cru){
   linha.textContent=t;linha.setAttribute('translate','no');linha.setAttribute('data-radai-t','1');
   linha.removeAttribute('data-radai-frase');linha.removeAttribute('data-radai-tr');linha.setAttribute('data-t',t);
   return;
  }
  linha.removeAttribute('translate');linha.removeAttribute('data-radai-t');
  texto(linha, t);
  linha.setAttribute('data-radai-frase', '');
  traduzir();
  // GUARDA: o brilho repete o texto por attr(); sem copiar depois da tradução ele brilha em português.
  linha.setAttribute('data-t', linha.textContent);
 }

 window.uiPensando = function(alvo, opcoes){
  var e = no(alvo);
  if(!e) return null;
  e.innerHTML = '<span class="ui-pensa"><span class="ui-pensa-linha"></span></span>';
  var cx = e.firstChild, atual = cx.firstChild;
  var estados = [], i = 0, timer = null, vivo = true;
  function agendar(){
   clearTimeout(timer);
   if(vivo && estados.length > 1) timer = setTimeout(trocar, (opcoes && opcoes.segurarMs) || window.UI_PENSA_SEGURA_MS);
  }
  function trocar(){
   if(!vivo || estados.length < 2) return;
   var velha = atual;
   var nova = document.createElement('span');
   nova.className = 'ui-pensa-linha entra';
   i = (i + 1) % estados.length;
   cx.appendChild(nova);
   pintarLinha(nova, estados[i]);
   atual = nova;
   if(calmo()){
    if(velha.parentNode) velha.parentNode.removeChild(velha);
    nova.classList.remove('entra');
    agendar();
    return;
   }
   velha.classList.add('sai');
   void nova.offsetWidth;
   setTimeout(function(){ nova.classList.remove('entra') }, window.UI_PENSA_FOLGA_MS);
   setTimeout(function(){ if(velha.parentNode) velha.parentNode.removeChild(velha) },
              window.UI_PENSA_TROCA_MS + window.UI_PENSA_FOLGA_MS);
   agendar();
  }
  var api = {
   dizer: function(lista){
    var novos = (lista || []).filter(function(x){ return x });
    var antes = estados.length;
    estados = novos;
    if(i >= estados.length) i = 0;
    var t = estados[i] || '';
    var cru=!!(t && t.cru===true), fonte=cru?t.t:t;
    if(atual.getAttribute('data-fonte')!==fonte || (atual.getAttribute('translate')==='no')!==cru)
     pintarLinha(atual,t);
    if(estados.length > 1 && (antes < 2 || !timer)) agendar();
    if(estados.length < 2){ clearTimeout(timer); timer = null }
    return api;
   },
   parar: function(){
    vivo = false; clearTimeout(timer); timer = null;
    cx.classList.add('parou');
    var sobra = cx.querySelectorAll('.ui-pensa-linha');
    for(var k = 0; k < sobra.length; k++) if(sobra[k] !== atual && sobra[k].parentNode) sobra[k].parentNode.removeChild(sobra[k]);
    atual.classList.remove('sai'); atual.classList.remove('entra');
    return api;
   },
   linha: function(){ return atual },
   estados: function(){ return estados.slice() },
   caixa: cx
  };
  return api;
 };

 window.uiTrocarTexto = function(alvo, t, o){
  o = o || {};
  var e = no(alvo);
  if(!e) return Promise.resolve(null);
  function pintar(){
   if(o.html) html(e, t); else texto(e, t);
   if(e.classList.contains('ui-pensa-linha')){ e.setAttribute('data-fonte', t) }
   traduzir();
   if(e.hasAttribute('data-t')) e.setAttribute('data-t', e.textContent);
  }
  if(calmo()){ pintar(); return Promise.resolve(e) }
  return new Promise(function(ok){
   e.classList.add('ui-troca');
   e.classList.remove('ui-troca-entra');
   void e.offsetWidth;
   e.classList.add('ui-troca-sai');
   setTimeout(function(){
    pintar();
    e.classList.remove('ui-troca-sai');
    e.classList.add('ui-troca-entra');
    void e.offsetWidth;
    e.classList.remove('ui-troca-entra');
    setTimeout(function(){ ok(e) }, window.UI_TROCA_MS);
   }, window.UI_TROCA_MS);
  });
 };

 var CERTO_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
  + 'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" '
  + 'aria-hidden="true" focusable="false"><path d="M5.5 12.6l4.2 4.1 8.8-9.3"/></svg>';
 window.uiCerto = function(alvo){
  var e = no(alvo);
  if(!e) return Promise.resolve(null);
  var c = e.classList && e.classList.contains('ui-certo') ? e : e.querySelector('.ui-certo');
  if(!c){
   c = document.createElement('span');
   c.className = 'ui-certo';
   c.setAttribute('aria-hidden', 'true');
   c.innerHTML = CERTO_SVG;
   e.appendChild(c);
  }
  try{
   var p = c.querySelector('path');
   c.style.setProperty('--ui-certo-l', String(Math.ceil(p.getTotalLength()) + 1));
  }catch(x){}
  c.classList.remove('on');
  void c.offsetWidth;
  c.classList.add('on');
  return new Promise(function(ok){
   setTimeout(function(){ ok(c) }, calmo() ? 0 : window.UI_CERTO_MS);
  });
 };

 window.uiLeitura = function(alvo){
  var e = no(alvo);
  if(!e) return null;
  e.innerHTML = '<div class="ui-ler" role="status" aria-live="polite">'
   + '<span class="ui-ler-marca"></span><span class="ui-ler-pensa"></span>'
   + '<span class="ui-ler-conta"></span></div><ol class="ui-ler-lista"></ol>';
  var cx = e.firstChild, marca = cx.querySelector('.ui-ler-marca');
  var conta = cx.querySelector('.ui-ler-conta'), lista = e.querySelector('.ui-ler-lista');
  var pensa = window.uiPensando(cx.querySelector('.ui-ler-pensa'));
  var contas = '', vistos = {};
  return {
   estados: function(l){ pensa.dizer(l) },
   conta: function(frases){
    var h = (frases || []).filter(function(x){ return x }).map(frase).join('');
    if(h === contas) return;
    contas = h;
    html(conta, h);
    traduzir();
   },
   series: function(linhas, desenhar){
    (linhas || []).forEach(function(s){
     var k = String(s.uid || s.curto || s.bilhete || '');
     var h = desenhar(s);
     var li = vistos[k];
     if(!li){
      li = document.createElement('li');
      vistos[k] = li;
      lista.appendChild(li);
     } else if(li.getAttribute('data-h') === h) return;
     li.setAttribute('data-h', h);
     li.innerHTML = h;
    });
    traduzir();
   },
   pronto: function(t){
    pensa.parar();
    cx.classList.add('pronto');
    return window.uiCerto(marca).then(function(){
     return window.uiTrocarTexto(pensa.linha(), t);
    });
   },
   parar: function(){ pensa.parar() },
   caixa: cx,
   lista: lista
  };
 };

 var UI_VARRE = {}, UI_VARRE_ANTERIOR = {};
 document.addEventListener('ui-fechar-leituras', function(ev){
  Object.keys(UI_VARRE).forEach(function(k){
   var ctl=UI_VARRE[k]; if(ctl.dono && ev.target.contains(ctl.dono)) ctl.parar(true);
  });
 });
 function pararLeiturasDaPagina(){
  Object.keys(UI_VARRE).forEach(function(k){ UI_VARRE[k].parar(true) });
 }
 window.addEventListener('pagehide', pararLeiturasDaPagina);
 document.addEventListener('visibilitychange',function(){ if(document.hidden) Object.keys(UI_VARRE).forEach(function(k){UI_VARRE[k].parar(false)}) });
 function avisarParada(id){
  return fetch('/api/varrer/parar',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({v:id}),keepalive:true}).then(function(r){return r.json()});
 }
 window.UI_VARRER_INTERVALO_MS = 400;
 window.uiVarrer = function(o){
  o = o || {};
  var chave = o.chave || o.uso || 'series';
  if(UI_VARRE[chave]) UI_VARRE[chave].parar(true);
  var anterior = UI_VARRE_ANTERIOR[chave]; delete UI_VARRE_ANTERIOR[chave];
  var st = {v: '', versao: null, linhas: [], vivo: true, t: null, leitura:null, pedido: false, erros: 0};
  function chamar(nome, d){ try{ if(o[nome]) o[nome](st.linhas, d) }catch(e){} }
  function erro(msg, d){ try{ if(o.aoErro) o.aoErro(msg, d || {}) }catch(e){} }
  function agendar(){
   clearTimeout(st.t);
   if(st.vivo) st.t = setTimeout(consultar, window.UI_VARRER_INTERVALO_MS);
  }
  function tratar(d){
   if(!st.vivo) return;
   d = d || {};
   if(d.v) st.v = d.v;
   if(d.linhas){ st.linhas = d.linhas; chamar('aoParcial', d) }
   if(d.versao != null) st.versao = d.versao;
   try{ if(o.aoProgresso) o.aoProgresso(d) }catch(e){}
   if(!d.fim){ agendar(); return }
   st.vivo = false;
   if(UI_VARRE[chave] === ctl) delete UI_VARRE[chave];
   if(d.erro && !(st.linhas || []).length) erro(d.erro, d);
   else chamar('aoFim', d);
  }
  function consultar(){
   if(!st.vivo || !st.v) return;
   var consulta=st.leitura=new AbortController();
   post('/api/varrer/estado', {v: st.v, versao: st.versao}, consulta.signal).then(function(d){
    if(d && !d.v && !d.fim) d = {fim: true, erro: d.erro || d.detail || '?'};
    st.erros = 0; tratar(d);
   }).catch(function(){
    if(!st.vivo) return;
    if(++st.erros < 3) st.t = setTimeout(consultar, 1200);
    else { ctl.parar(true); erro('Não consegui concluir a leitura.', {}) }
   }).finally(function(){if(st.leitura===consulta)st.leitura=null});
  }
  var ctl = {
   parar: function(calado){
    if(!st.vivo) return;
    st.vivo=false; clearTimeout(st.t); st.pedido=true;
    if(st.leitura)st.leitura.abort();
    UI_VARRE_ANTERIOR[chave] = inicio.then(function(d){return d && d.v}, function(){return null});
    if(UI_VARRE[chave]===ctl) delete UI_VARRE[chave];
    if(st.v) avisarParada(st.v).catch(function(){});
    if(!calado){
     st.linhas=st.linhas.filter(function(l){return !l.carregando});
     chamar('aoFim',{v:st.v, fim:true,final:true,parado:true,series:st.linhas.length,avisos:[]});
    }
   },
   dono: no(o.dono),
   v: function(){ return st.v },
   vivo: function(){ return st.vivo }
  };
  UI_VARRE[chave] = ctl;
  var inicio = Promise.resolve(anterior).then(function(v){
   if(!st.vivo) return {v:v || ''};
   return post('/api/varrer/iniciar', {uso: o.uso || 'series', pasta: o.pasta || '',
       dias: (o.dias == null ? 7 : o.dias), opcoes: o.opcoes || {}, substitui:v || ''});
  });
  inicio.then(function(d){
    if(!st.vivo) { if(d && d.v) avisarParada(d.v).catch(function(){}); return }
    if(!d || !d.v){
     st.vivo = false;
     if(UI_VARRE[chave] === ctl) delete UI_VARRE[chave];
     erro((d && (d.erro || d.detail)) || '?', d || {});
     return;
    }
    tratar(d);
   })
   .catch(function(e){
    if(!st.vivo)return;
    st.vivo = false;
    if(UI_VARRE[chave] === ctl) delete UI_VARRE[chave];
    erro(String(e && e.message || e), {});
   });
  return ctl;
 };

 var DIAS_CHAVE = 'radai_varrer_dias';
 var DIAS_VALEM = {'-1': 1, '0': 1, '1': 1, '3': 1, '7': 1, '30': 1};
 window.uiDiasGuardado = function(){
  try{ var v = localStorage.getItem(DIAS_CHAVE); if(DIAS_VALEM[v]) return v }catch(e){}
  return null;
 };
 window.uiDias = function(alvo, valor){
  var s = no(alvo);
  if(!s) return 7;
  if(valor != null && DIAS_VALEM[String(valor)]){
   s.value = String(valor);
   var ev;
   try{ ev = new Event('change', {bubbles: true}) }
   catch(x){ ev = document.createEvent('HTMLEvents'); ev.initEvent('change', true, false) }
   s.dispatchEvent(ev);
  }
  var n = parseInt(s.value, 10);
  return isNaN(n) ? 7 : n;
 };
 window.uiDataDeHoje = function(s, referencia){
  var grupo = window.uiSegmentado && window.uiSegmentado(s);
  var botao = grupo && grupo.querySelector('button[data-v="-1"]');
  if(!botao) return;
  var data = botao.querySelector('time');
  if(!data){
   data = document.createElement('time'); data.translate = false;
   botao.appendChild(document.createTextNode(' ')); botao.appendChild(data);
  }
  var hoje = new Date(referencia);
  data.textContent = hoje.toLocaleDateString(document.documentElement.lang || navigator.language);
 };
 function diasLigar(s){
  if(!s || s._uiDias) return;
  s._uiDias = true;
  window.uiDataDeHoje(s, Date.now());
  var g = window.uiDiasGuardado();
  if(g !== null && s.value !== g) window.uiDias(s, g);
  s.addEventListener('change', function(){
   try{ if(DIAS_VALEM[s.value]) localStorage.setItem(DIAS_CHAVE, s.value) }catch(e){}
  });
 }
 window.uiDiasLigar = diasLigar;
 document.addEventListener('DOMContentLoaded', function(){
  var l = document.querySelectorAll('select[data-ui-dias]');
  for(var i = 0; i < l.length; i++) diasLigar(l[i]);
 });

 var FAV = {valor: null, pedido: null};
 window.uiFavorita = function(fresca){
  if(FAV.pedido && !fresca) return FAV.pedido;
  FAV.pedido = post('/api/lote/favorita', {}).then(function(d){
   FAV.valor = (d && d.favorita) || '';
   return FAV.valor;
  }).catch(function(){ FAV.valor = ''; return '' });
  return FAV.pedido;
 };
 function favPintar(b, fav){
  b.disabled = !fav;
  var t = fav ? 'Preencher com a pasta favorita' : 'Nenhuma pasta favorita configurada';
  b.setAttribute('title', t);
  b.setAttribute('aria-label', t);
 }
 window.uiFavoritaLigar = function(b){
  b = no(b);
  if(!b || b._uiFav) return;
  b._uiFav = true;
  window.uiFavorita().then(function(f){ favPintar(b, f); traduzir() });
  b.addEventListener('click', function(e){
   e.preventDefault();
   var campo = $(b.getAttribute('data-ui-fav'));
   window.uiFavorita(true).then(function(f){
    favPintar(b, f);
    if(!f || !campo) return;
    campo.value = f;
    var ev;
    try{ ev = new Event('input', {bubbles: true}) }
    catch(x){ ev = document.createEvent('HTMLEvents'); ev.initEvent('input', true, false) }
    campo.dispatchEvent(ev);
    try{ campo.focus() }catch(x){}
    try{ if(b._uiAoPreencher) b._uiAoPreencher(f) }catch(x){}
   });
  });
 };
 document.addEventListener('DOMContentLoaded', function(){
  var l = document.querySelectorAll('button[data-ui-fav]');
  for(var i = 0; i < l.length; i++) window.uiFavoritaLigar(l[i]);
 });


 window.uiCarregarImagens = function(prefixo, o){
  o = o || {};
  var raiz = $(prefixo), campo = $(prefixo + '_pasta');
  if(!raiz || !campo) return null;
  if(raiz._uiCarregar) return raiz._uiCarregar;
  var ctl = null, leitura = null, geracao = 0, linhas = [], resultado = null;
  var formulario = $(prefixo + '_form'), progresso = $(prefixo + '_progresso');
  var parar = $(prefixo + '_parar'), mensagem = $(prefixo + '_mensagem');
  var fora = $(prefixo + '_fora'), contexto = null;
  function notificar(nome){
   if(typeof o[nome] === 'function') o[nome].apply(null, Array.prototype.slice.call(arguments, 1));
  }
  function modo(rodando){
   formulario.hidden = !!rodando; progresso.hidden = !rodando;
   parar.disabled = !rodando; raiz.setAttribute('aria-busy', rodando ? 'true' : 'false');
  }
  function cancelar(calado){
   if(ctl && ctl.vivo()) ctl.parar(!!calado);
   parar.disabled = true;
   if(calado){
    geracao++; if(leitura && leitura.parar) leitura.parar(); leitura = null; modo(false);
   }
  }
  var recolhendo = false;
  var popup = window.uiPopupSerie(prefixo, {aoFechar: function(){
   if(recolhendo) return;
   cancelar(true); notificar('aoFechar');
  }});
  function conta(d){
   return [molde('%s série(s) achada(s)', [d.series || 0]),
           molde('%s pasta(s) olhada(s)', [d.pastas || 0])];
  }
  function linha(s){
   if(o.linha) return o.linha(s);
   return '<span class="md">' + esc(s.modalidade || s.mod || '') + '</span>'
    + '<span class="ds">' + esc(s.desc || s.descricao || '') + '</span>'
    + '<span class="nm">' + esc(s.cortes || 0) + ' ' + frase('cortes') + '</span>';
  }
  function varrer(referencia){
   var pasta = campo.value.trim();
   if(!pasta){ texto(mensagem, 'informe a pasta'); window.uiTremer(campo); campo.focus(); return null }
   cancelar(true);
   var minha = ++geracao;
   contexto = {pasta: pasta, dias: window.uiDias(prefixo + '_dias')};
   notificar('aoIniciar', contexto);
   linhas = []; resultado = null; texto(mensagem, ''); fora.hidden = true;
   modo(true); leitura = window.uiLeitura(prefixo + '_leitura');
   leitura.estados(['Lendo os cabeçalhos dos arquivos…', 'Procurando séries nas subpastas…']);
   leitura.conta(conta({}));
   ctl = window.uiVarrer({dono:raiz, uso: o.uso || 'series', chave: o.chave || ('carregar:' + prefixo),
    pasta: contexto.pasta, dias: contexto.dias,
    opcoes: referencia && o.uso==='lote' ? Object.assign({},o.opcoes,{referencia_filtro:referencia}) : (o.opcoes || {}),
    aoProgresso: function(d){
     if(minha !== geracao) return;
     if(d.etapa === 'fechando') leitura.estados(['Conferindo as séries achadas…']);
     if(d.etapa === 'antigas') leitura.estados([d.no_periodo ? 'O que é do período já está na lista. Buscando imagens mais antigas nesta pasta…'
      : 'Nada no período escolhido. Buscando imagens mais antigas nesta pasta…']);
     leitura.conta(conta(d)); notificar('aoProgresso', d);
    },
    aoParcial: function(l, d){
     if(minha !== geracao) return;
     if(!d.final) leitura.series(l, linha);
     notificar('aoParcial', l, d);
    },
    aoFim: function(l, d){
     if(minha !== geracao) return;
     resultado = d; linhas = d.final ? (l || []).filter(function(s){ return !s.carregando }) : [];
     parar.disabled = true;
     var t = d.parado ? 'A busca foi interrompida: a lista tem só o que foi achado até ali.'
      : (!linhas.length ? 'Nenhuma série nesta pasta.'
      : (d.no_periodo === 0 ? 'Nada no período escolhido: estas imagens são mais antigas.' : 'Séries encontradas'));
     var unica = linhas.filter(function(s){ return s.arquivo_unico })[0];
     leitura.pronto(t); texto(mensagem, unica ? unica.recusa : t); modo(false);
     fora.hidden = !(d.fora_da_data && contexto.dias);
     traduzir(); notificar('aoFim', linhas, d, contexto);
    },
    aoErro: function(m, d){
     if(minha !== geracao) return;
     leitura.pronto(m); modo(false); texto(mensagem, m); notificar('aoErro', m, d);
    }});
   return ctl;
  }
  formulario.addEventListener('submit', function(e){ e.preventDefault(); varrer() });
  campo.addEventListener('keydown', function(e){
   if(e.key === 'Enter'){ e.preventDefault(); e.stopPropagation(); varrer() }
  });
  $(prefixo + '_procurar').addEventListener('click', function(e){
   window.uiExplorador({zip:true, inicial: campo.value, origem: e.currentTarget,
    filtroDias:o.uso==='lote' ? $(prefixo+'_dias') : null, diasPadrao:o.uso==='lote' ? 3 : null,
    aoUsar: function(p,referencia){
     if(!p) return;
     campo.value = p; campo.dispatchEvent(new Event('change', {bubbles:true})); varrer(referencia);
    }});
  });
  parar.addEventListener('click', function(){ cancelar(false) });
  fora.addEventListener('click', function(){ window.uiDias(prefixo + '_dias', 0); varrer() });
  if(window.uiDiasLigar) window.uiDiasLigar($(prefixo + '_dias'));
  var favorita = raiz.querySelector('[data-ui-fav]');
  if(favorita){
   favorita._uiAoPreencher = function(){ texto(mensagem, 'Pasta favorita preenchida'); traduzir() };
   if(window.uiFavoritaLigar) window.uiFavoritaLigar(favorita);
  }
  var filtro = $(prefixo + '_dias');
  if(filtro && o.uso==='lote') filtro.closest('.ui-dias').style.display='none';
  if(filtro) filtro.addEventListener('change', function(){
   if(o.uso==='lote') return;
   if(resultado && campo.value.trim()) varrer();
  });
  var api = {abrir: function(origem){ return popup.abrir(origem) }, fechar: popup.fechar,
   recolher: function(){
    // GUARDA: fechar a janela encerra a busca que mora nela. Recolher solta a busca antes, e ela segue até o fim.
    recolhendo=true; if(ctl) ctl.dono=null;
    try{ popup.fechar() }finally{ recolhendo=false }
   },
   varrer: varrer, parar: function(calado){ cancelar(!!calado) },
   pasta: function(valor){ if(valor != null) campo.value = String(valor); return campo.value },
   dados: function(){ return {linhas: linhas.slice(), resultado: resultado, contexto: contexto} }};
  raiz._uiCarregar = api;
  return api;
 };

 window.uiVarrerLista = function(o){
  o = o || {};
  var alvo = no(o.alvo), est = no(o.estado);
  if(!alvo && !o.pintar) return null;
  var dias = (o.dias == null) ? 7 : (typeof o.dias === 'number' ? o.dias : window.uiDias(o.dias));
  var vistos = {}, n = 0, ctl = null;
  if(alvo){
   alvo.innerHTML = '';
   if(alvo.classList && !o.pintar) alvo.classList.add('ui-revelar-lista');
  }
  function contas(d){
   var p = [molde('%s série(s) achada(s)', [d.series || 0]),
            molde('%s pasta(s) olhada(s)', [d.pastas || 0])];
   if(d.fora_da_data) p.push(molde('%s pasta(s) ficaram fora do filtro de data.', [d.fora_da_data]));
   return '<span class="ui-vl-n">' + p.map(frase).join('') + '</span>';
  }
  function pintarEstado(d, rodando){
   if(!est) return;
   var h = '';
   if(rodando){
    h = '<span class="ui-gira" aria-hidden="true"></span>' + contas(d)
      + (d.etapa === 'antigas' ? '<span>' + frase('Buscando imagens mais antigas nesta pasta…') + '</span>' : '')
      + '<button type="button" class="ui-bt" data-ui-vl="parar">' + frase('Parar a leitura') + '</button>';
   } else {
    h = contas(d);
    if(d.fora_da_data && dias)
     h += '<button type="button" class="ui-bt" data-ui-vl="todas">' + frase('Ler todas as datas') + '</button>';
    (d.avisos || []).forEach(function(a){ h += '<span class="ui-vl-aviso">' + frase(a) + '</span>' });
   }
   html(est, h);
   traduzir();
  }
  function aoParcial(linhas, d){
   if(o.pintar){
    n = (linhas || []).length;
    try{ o.pintar(linhas || [], d || {}) }catch(e){}
    traduzir();
    return;
   }
    var presentes = {};
    (linhas || []).forEach(function(s){
     var k = String(s.uid || s.bilhete || s.curto || '');
     presentes[k] = true;
    var h = o.linha ? o.linha(s) : esc(s.desc || s.descricao || k);
    var assinatura = h + '|carregando:' + !!s.carregando;
     var velho = vistos[k];
    if(velho && velho.getAttribute('data-h') === assinatura) return;
    var cx = document.createElement('div');
    cx.innerHTML = h;
     var novo = cx.firstElementChild || cx;
     novo.setAttribute('data-h', assinatura);
     if(s.carregando){
      novo.setAttribute('data-ui-carregando', '1');
      novo.setAttribute('aria-disabled', 'true');
      if('disabled' in novo) novo.disabled = true;
      Array.prototype.forEach.call(novo.querySelectorAll('button,input,select,a,[data-b],[data-bilhete]'), function(el){
       if('disabled' in el) el.disabled = true;
       el.setAttribute('tabindex', '-1');
       el.removeAttribute('href'); el.removeAttribute('data-b'); el.removeAttribute('data-bilhete');
      });
     }
     if(s.recusa && !s.carregando){
      novo.setAttribute('aria-disabled', 'true');
      if('disabled' in novo) novo.disabled = true;
      novo.removeAttribute('data-b'); novo.removeAttribute('data-bilhete');
      var porque = document.createElement('small');
      porque.className = 'sub'; porque.style.display = 'block';
      porque.setAttribute('data-radai-frase', ''); porque.textContent = s.recusa;
      novo.appendChild(porque);
     }
     if(velho && velho.getAttribute('data-h') !== assinatura){
      var numerais = novo.querySelectorAll('b,.num,[data-c="cortes"],.r3-i-meta');
      Array.prototype.forEach.call(numerais, function(el){ el.classList.add('ui-numero-pop') });
     }
    if(velho && velho.parentNode) velho.parentNode.replaceChild(novo, velho);
    else { alvo.appendChild(novo); n++ }
     vistos[k] = novo;
    });
    Object.keys(vistos).forEach(function(k){
     if(!presentes[k] && vistos[k].hasAttribute('data-ui-carregando')){
      if(vistos[k].parentNode) vistos[k].parentNode.removeChild(vistos[k]);
      delete vistos[k]; n--;
     }
    });
    traduzir();
  }
   if(alvo && !alvo._uiVlSeguro){
    alvo._uiVlSeguro = true;
    function impedirParcial(e){
     if(e.target && e.target.closest && e.target.closest('[data-ui-carregando]')){
      e.preventDefault(); e.stopImmediatePropagation();
     }
    }
    alvo.addEventListener('click', impedirParcial, true);
    alvo.addEventListener('keydown', impedirParcial, true);
   }
   if(est && !est._uiVl){
   est._uiVl = true;
   est.addEventListener('click', function(e){
    var b = e.target.closest ? e.target.closest('[data-ui-vl]') : null;
    if(!b) return;
    var a = b.getAttribute('data-ui-vl');
    if(a === 'parar' && est._uiCtl){ b.disabled = true; est._uiCtl.parar() }
    else if(a === 'todas' && est._uiDeNovo) est._uiDeNovo();
   });
  }
  if(est) est._uiDeNovo = function(){
   if(typeof o.dias === 'string' || (o.dias && o.dias.tagName)) window.uiDias(o.dias, 0);
   var o2 = {}; for(var k in o) if(Object.prototype.hasOwnProperty.call(o, k)) o2[k] = o[k];
   o2.dias = 0;
   window.uiVarrerLista(o2);
  };
  pintarEstado({series: 0, pastas: 0}, true);
  ctl = window.uiVarrer({dono:est || alvo, uso: o.uso || 'series', chave: o.chave || ('lista:' + ((alvo || est).id || '')),
   pasta: o.pasta, dias: dias, opcoes: o.opcoes,
   aoParcial: aoParcial,
   aoProgresso: function(d){ if(!d.fim) pintarEstado(d, true) },
   aoFim: function(linhas, d){
    pintarEstado(d, false);
    if(!n && o.vazio && alvo) html(alvo, '<p class="ui-vl-vazio">' + frase(o.vazio) + '</p>');
    traduzir();
    try{ if(o.aoFim) o.aoFim(linhas, d) }catch(e){}
   },
   aoErro: function(msg, d){
    if(est) html(est, '<span class="ui-vl-aviso">' + frase(msg) + '</span>');
    traduzir();
    try{ if(o.aoErro) o.aoErro(msg, d) }catch(e){}
   }});
  if(est) est._uiCtl = ctl;
  return ctl;
 };
})();
</script>
"""


FILTRO_DE_DATA = ((u"-1", u"Hoje"), (u"1", u"1 dia"), (u"3", u"3 dias"), (u"7", u"7 dias"),
                  (u"30", u"30 dias"), (u"0", u"Todas as datas"))


def filtro_de_data(ident, valor=u"7"):
    sel = segmentado(ident, FILTRO_DE_DATA, valor=valor,
                     rotulo=u"Pastas dos últimos")
    sel = sel.replace(u"<select ", u'<select data-ui-dias ', 1)
    return (u'<div class="ui-dias" title="Lê só as pastas modificadas no '
            u'período; a data é a da pasta, sem abrir o DICOM">'
            u'<span class="ui-dias-rot" data-radai-frase>Pastas dos últimos'
            u'</span>%s</div>' % sel)


def botao_favorita(campo):
    return (u'<button type="button" class="ui-bt ui-fav" data-ui-fav="%s" '
            u'disabled title="Nenhuma pasta favorita configurada" '
            u'aria-label="Nenhuma pasta favorita configurada">%s</button>'
            % (_esc(campo), icone(u"estrela")))


def formulario_carregar_imagens(prefixo, pasta=u"", dias=u"7",
                                titulo=u"Adicionar novas séries", envolver=None):
    import re
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", str(prefixo)):
        raise ValueError("prefixo inválido")
    p = _esc(prefixo)
    corpo = (u'<form id="{p}_form" class="ui-carregar-form">'
             u'<label for="{p}_pasta" data-radai-frase>Pasta com as séries</label>'
             u'<div class="ui-carregar-linha"><input id="{p}_pasta" type="text" '
             u'autocomplete="off" spellcheck="false" value="{pasta}" '
             u'placeholder="cole o caminho da pasta, ou use o Procurar ao lado">{favorita}'
             u'<button id="{p}_procurar" class="ui-bt" type="button">{icone}'
             u'<span data-radai-frase>Procurar…</span></button></div>{datas}'
             u'</form>'
             u'<div id="{p}_progresso" hidden><div id="{p}_leitura"></div>'
             u'<button id="{p}_parar" class="ui-bt" type="button" '
             u'data-radai-frase>Parar a leitura</button></div>'
             u'<p id="{p}_mensagem" role="status" aria-live="polite"></p>'
             u'<button id="{p}_fora" class="ui-bt" type="button" hidden '
             u'data-radai-frase>Ler todas as datas</button>').format(
                 p=p, pasta=_esc(pasta), favorita=botao_favorita(prefixo + "_pasta"),
                 icone=icone(u"pasta"), datas=filtro_de_data(prefixo + "_dias", dias))
    corpo = u'<div class="ui-carregar">' + corpo + u'</div>'
    if envolver is not None:
        corpo = envolver(corpo)
    return popup_de_serie(prefixo, corpo, titulo=titulo, largura=920)


def tag_de_funcao(icone_txt, nome, chave_modulo=u""):
    cor, fraca = _COR_DO_MODULO.get(chave_modulo, (u"--accent", u"--accent-fraco"))
    return (u'<h1 class="ui-fn-tag" style="--ui-fn-cor:var(%s);--ui-fn-fraco:var(%s)">'
            u'<span class="ui-fn-ic" aria-hidden="true">%s</span>'
            u'<span data-radai-frase>%s</span></h1>'
            % (cor, fraca, icone_de(icone_txt), _esc(nome)))


def cabeca_de_funcao(icone_txt, nome, frase, ajuda_html=u"", chave_modulo=u""):
    return (u'<header class="ui-fn">'
            u'<div class="ui-fn-tit">%s%s</div>'
            u'<p class="ui-fn-frase" data-radai-frase>%s</p></header>'
            % (tag_de_funcao(icone_txt, nome, chave_modulo), ajuda_html,
               _esc(frase)))


def alerta(html, esquerda=False):
    # GUARDA: `div` e não `p` — `p` é bloco do tradutor e perderia o ponto.
    return (u'<div class="ui-alerta%s"><span class="pt" aria-hidden="true"></span>'
            u'<span data-radai-frase>%s</span></div>'
            % (u" esq" if esquerda else u"", html))


def guias(ident, abas, ativa=None, cor_var=u"", esquerda=False, lembrar=False):
    ident = _esc(ident)
    if ativa is None and abas:
        ativa = abas[0][0]
    faixa, paineis = [], []
    for chave, rotulo, html in abas:
        k = _esc(chave)
        sel = (chave == ativa)
        faixa.append(
            u'<button type="button" role="tab" class="ui-guia" id="%s-t-%s" '
            u'data-guia="%s" aria-controls="%s-p-%s" aria-selected="%s" '
            u'tabindex="%s"><span data-radai-frase>%s</span></button>'
            % (ident, k, k, ident, k, u"true" if sel else u"false",
               u"0" if sel else u"-1", _esc(rotulo)))
        paineis.append(
            u'<div class="ui-guias-painel" role="tabpanel" id="%s-p-%s" '
            u'aria-labelledby="%s-t-%s"%s>%s</div>'
            % (ident, k, ident, k, u"" if sel else u" hidden", html))
    estilo = (u' style="--ui-guia-cor:var(%s)"' % cor_var) if cor_var else u""
    return (u'<div class="ui-guias%s" id="%s" data-ativa="%s"%s%s>'
            u'<div class="ui-guias-faixa" role="tablist">%s</div>%s</div>'
            % (u" esq" if esquerda else u"", ident, _esc(ativa or u""), estilo,
               u" data-lembrar" if lembrar else u"", u"".join(faixa),
               u"".join(paineis)))


TITULO_DO_POPUP_DE_SERIE = u"Escolher a série"


def abas_de_serie(ident, abas, padrao=None, cor_var=u"", lembrar=False):
    return guias(ident, abas, ativa=padrao, cor_var=cor_var, esquerda=True,
                 lembrar=lembrar)


def popup_de_serie(ident, corpo, titulo=TITULO_DO_POPUP_DE_SERIE,
                   sozinho=False, largura=1180):
    ident = _esc(ident)
    return (u'<div class="ui-ps-casa" id="%s_casa" hidden>'
            u'<div class="ui-ps" id="%s" data-ui-ps data-titulo="%s" '
            u'data-largura="%d"%s>%s</div></div>'
            % (ident, ident, _esc(titulo), int(largura),
               u" data-sozinho" if sozinho else u"", corpo))


def cartao_de_serie(ident, popup, titulo, vazio=u"nenhuma série aberta",
                    icone_nome=u"pasta", chave_modulo=u"", contexto=u"",
                    numero=u"", ident_rot=u"", acao=u""):
    import re
    if acao and not re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*", acao):
        raise ValueError("ação de carregamento inválida")
    destino = (u'onclick="%s()"' % acao if acao else
               u'data-ui-ps-abre="%s"' % _esc(popup))
    cor, fraca = _COR_DO_MODULO.get(chave_modulo, (u"--accent", u"--accent-fraco"))
    marca = _esc(numero) if numero else icone(icone_nome)
    return (u'<button type="button" class="ui-cartao" id="%s" '
            u'%s%s aria-haspopup="dialog" '
            u'aria-expanded="false" '
            u'style="--ui-cartao-cor:var(%s);--ui-cartao-fraco:var(%s)">'
            u'<span class="ui-cartao-ic" aria-hidden="true">%s</span>'
            u'<span class="ui-cartao-tx"><span class="ui-cartao-tit" '
            u'data-radai-frase>%s</span><span class="ui-cartao-rot"%s>'
            u'<span data-radai-frase>%s</span></span></span>'
            u'<span class="ui-cartao-seta" aria-hidden="true">%s</span>'
            u'</button>'
            % (_esc(ident), destino,
               (u' data-ui-ps-ctx="%s"' % _esc(contexto)) if contexto else u"",
               cor, fraca, marca, _esc(titulo),
               (u' id="%s"' % _esc(ident_rot)) if ident_rot else u"",
               _esc(vazio), icone(u"direita")))


def area_de_envio(ident, titulo=u"Arraste para cá, ou clique para carregar",
                  dica=u"Pastas, vários arquivos ou um .zip do exame",
                  aceita=u"", extra=u"", imagens=u"", pasta_local=False):
    ac = (u' accept="%s"' % _esc(aceita)) if aceita else u""
    dir_inp = (u'' if pasta_local else
               u'<input type="file" class="ui-envio-dir" webkitdirectory multiple>')
    img_inp, img_bt = u"", u""
    if imagens:
        img_inp = (u'<input type="file" class="ui-envio-img" multiple '
                   u'accept="%s">' % _esc(imagens))
        img_bt = (u'<button type="button" class="ui-bt" data-envio="imagem" '
                  u'title="JPEG, PNG, TIFF ou BMP, pelo explorador do Windows">'
                  u'%s<span data-radai-frase>Importar imagem</span></button>'
                  % icone(u"imagem"))
    return (u'<div class="ui-envio" id="%s" tabindex="0" role="button" '
            u'aria-label="%s">'
            u'<input type="file" class="ui-envio-arq" multiple%s>'
            u'%s%s'
            u'<span class="ui-envio-ic" aria-hidden="true">%s</span>'
            u'<span class="ui-envio-tit" data-radai-frase>%s</span>'
            u'<span class="ui-envio-dica" data-radai-frase>%s</span>'
            u'<span class="ui-envio-bts">'
            u'<button type="button" class="ui-bt" data-envio="arquivos">%s'
            u'<span data-radai-frase>Escolher arquivos</span></button>'
            u'<button type="button" class="ui-bt" data-envio="pasta">%s'
            u'<span data-radai-frase>Escolher pasta</span></button>%s%s</span>'
            u'<span class="ui-envio-barra"><i></i></span>'
            u'<span class="ui-envio-est" role="status"></span></div>'
            % (_esc(ident), _esc(titulo), ac, dir_inp, img_inp, icone(u"pasta" if pasta_local else u"subir"),
               _esc(titulo), _esc(dica), icone(u"arquivo"), icone(u"pasta"),
               extra or u"", img_bt))


_COR_DO_MODULO = {
    u"bridge": (u"--mod-bridge", u"--mod-bridge-fraco"),
    u"autocontorno": (u"--mod-auto", u"--mod-auto-fraco"),
    u"recon3d": (u"--mod-recon", u"--mod-recon-fraco"),
    u"nidus": (u"--mod-nidus", u"--mod-nidus-fraco"),
    u"elastic": (u"--mod-elastic", u"--mod-elastic-fraco"),
    u"lung": (u"--mod-recon", u"--mod-recon-fraco"),
    u"estudo": (u"--mod-recon", u"--mod-recon-fraco"),
    u"bolus": (u"--mod-bolus", u"--mod-bolus-fraco"),
}


IDENTIDADE = u"""
:root:not([data-tema="claro"]) body[data-ls-identidade="trabalho"]{
 --ls-chrome:#08111f; --ls-divisor:#29374d; --ls-borda-painel:#2c3a51;
 --ls-ouro-discreto:rgba(181,156,121,.4); --ls-icone-neutro:#9bb0cc}
:root:not([data-tema="claro"]) body[data-ls-identidade="trabalho"] :is(.rc-topo,.ui-topo,.radai-menu,.radai-tarefas){
 background-color:var(--ls-chrome);border-color:var(--ls-divisor)}
:root:not([data-tema="claro"]) body[data-ls-identidade="trabalho"] .rc-marca .g{
 background-image:linear-gradient(100deg,#66c4ff,#7da4f8 48%,#b49aec)}
:root:not([data-tema="claro"]) body[data-ls-identidade="trabalho"] .radai-menu a:not(.on):not(:hover) .ico{
 color:var(--ls-icone-neutro)}
:root:not([data-tema="claro"]) body[data-ls-identidade="trabalho"] .radai-menu a.on{
 border-color:var(--ls-ouro-discreto)}
:root:not([data-tema="claro"]) body[data-ls-identidade="trabalho"] :is(.ps-cx,.pp-etapa){
 border-color:var(--ls-borda-painel)}
:root:not([data-tema="claro"]) body[data-ls-identidade="trabalho"] .ui-modal{
 border-color:var(--ls-ouro-discreto)}
:root:not([data-tema="claro"]) body[data-ls-identidade="trabalho"] .ui-modal-cab{
 border-bottom-color:var(--ls-divisor)}
"""


def folha():
    return (u'<style id="%s">' % MARCA_CSS) + TOKENS + CASCA + PASSOS \
        + AJUDA + BOTOES + MOVIMENTO + CONTROLES + TRANSICOES + CSS_ICONES \
        + COMPONENTES + CSS_EXPLORADOR + CSS_VARREDURA + IDENTIDADE \
        + u"</style>"


def _esc(t):
    return (str(t if t is not None else u"").replace(u"&", u"&amp;")
            .replace(u"<", u"&lt;").replace(u">", u"&gt;").replace(u'"', u"&quot;"))


def ajuda(*paragrafos, **kw):
    direita = kw.get("direita", False)
    corpo = u"".join(u"<p>%s</p>" % p for p in paragrafos if p)
    return (u'<span class="ui-ajuda%s" tabindex="0" aria-label="ajuda">?'
            u'<span class="ui-balao">%s</span></span>'
            % (u" dir" if direita else u"", corpo))


def passo(num, titulo, corpo, ident=u"", sub=u"", ajuda_html=u"",
          fechado=False, inativo=False):
    classes = u"ps-cx"
    if fechado or inativo:
        classes += u" fechado"
    if inativo:
        classes += u" inativo"
    return (u'<section class="%s"%s>'
            u'<h2 class="ps-cab"%s><span class="ps-num">%s</span>'
            u'<span data-radai-frase>%s</span>%s%s'
            u'<span class="ps-seta">&#9662;</span></h2>'
            u'<div class="ps-corpo">%s</div></section>'
            % (classes, (u' id="%s"' % _esc(ident)) if ident else u"",
               u"" if inativo else u' tabindex="0" role="button"',
               _esc(num), _esc(titulo),
               (u'<span class="ps-sub">%s</span>' % _esc(sub)) if sub else u"",
               ajuda_html, corpo))


_ATRIBUTOS_DA_OPCAO = ((u"icone", u"data-ui-icone"), (u"balao", u"data-ui-balao"),
                       (u"titulo", u"title"))


def segmentado(ident, opcoes, valor=None, rotulo=u"", embaralhar=False):
    partes = []
    for op in opcoes:
        v, txt = op[0], op[1]
        extra = (op[2] if len(op) > 2 else None) or {}
        attrs = u"".join(u' %s="%s"' % (nome, _esc(extra[chave]))
                         for chave, nome in _ATRIBUTOS_DA_OPCAO if extra.get(chave))
        partes.append(u'<option value="%s"%s%s>%s</option>'
                      % (_esc(v), attrs,
                         u" selected" if (valor is not None and v == valor) else u"",
                         _esc(txt)))
    return (u'<select id="%s" data-ui-seg%s%s>%s</select>'
            % (_esc(ident), u'="embaralhar"' if embaralhar else u"",
               (u' aria-label="%s"' % _esc(rotulo)) if rotulo else u"",
               u"".join(partes)))


_PREFIXO_ICO = u"@ICO_"


def _resolver_icones(pagina):
    if not pagina or _PREFIXO_ICO not in pagina:
        return pagina
    for nome in _TRACOS:
        marca = u"@ICO_%s@" % nome.upper()
        if marca in pagina:
            pagina = pagina.replace(marca, icone(nome))
    return pagina


PECAS_DA_CASCA = ("radai_janela", "radai_roteiro", "radai_novidades", "radai_atualizar")


def da_casca():
    pedacos = []
    for nome in PECAS_DA_CASCA:
        try:
            pedacos.append(getattr(__import__(nome), "PARA_A_CASCA", u"") or u"")
        except Exception:
            continue
    return u"".join(pedacos)


def aplicar(pagina):
    pagina = _resolver_icones(pagina)
    pagina = _pendurar_icone(pagina)
    if not pagina or MARCA_CSS in pagina:
        return pagina
    import re
    import radai_cover
    pagina = re.sub(r'<a\b[^>]*\bclass="rc-marca"[^>]*>.*?</a>',
                    lambda _m: radai_cover.marca(), pagina, flags=re.S)
    baixa = pagina.lower()
    fim_head = baixa.find(u"</head>")
    if fim_head < 0:
        return pagina
    saida = (pagina[:fim_head] + TEMA_JS + folha() + JS + COMPONENTES_JS
             + VARREDURA_JS + da_casca() + pagina[fim_head:])
    fim_corpo = saida.lower().rfind(u"</body>")
    if fim_corpo < 0:
        return saida
    return saida[:fim_corpo] + VEU + moldes_de_icone() + saida[fim_corpo:]


_SVG = (u'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        u'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" '
        u'width="1em" height="1em" aria-hidden="true" focusable="false" '
        u'class="ui-ic">%s</svg>')

_TRACOS = {
    u"power":   u'<path d="M12 4v8"/><path d="M6.3 7.3a8 8 0 1 0 11.4 0"/>',
    u"lua":     u'<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a6.8 6.8 0 0 0 10.5 10.5z"/>',
    u"sol":     u'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4'
                u'M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    u"monitor": u'<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    u"pasta":  u'<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    u"disco":  u'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.4"/>'
               u'<path d="M12 6.2a5.8 5.8 0 0 1 5.8 5.8"/>',
    u"mover":   u'<path d="M12 3v18M3 12h18"/><path d="M9 6l3-3 3 3M9 18l3 3 3-3'
                u'M6 9l-3 3 3 3M18 9l3 3-3 3"/>',
    u"duvida":  u'<circle cx="12" cy="12" r="9"/><path d="M9.2 9.3a2.9 2.9 0 0 1 5.6 1'
                u'c0 1.9-2.8 2.3-2.8 4"/><path d="M12 17.6h.01"/>',
    u"estrela": u'<path d="M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8'
                u'-4.2-4.1 5.8-.8z"/>',
    u"buscar": u'<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.3 15.3L20 20"/>',
    u"zoom_mais":  u'<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.3 15.3L20 20M10.5 7.8v5.4M7.8 10.5h5.4"/>',
    u"zoom_menos": u'<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.3 15.3L20 20M7.8 10.5h5.4"/>',
    u"inverter":   u'<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5a8.5 8.5 0 0 1 0 17z" fill="currentColor"/>',
    u"caixa":      u'<path d="M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4"/><rect x="8.5" y="8.5" width="7" height="7" rx="1"/>',
    u"manual":  u'<path d="M4 4.5A1.5 1.5 0 0 1 5.5 3H19v15H5.5A1.5 1.5 0 0 0 4 19.5z"/>'
                u'<path d="M4 19.5A1.5 1.5 0 0 1 5.5 18H19v3H5.5A1.5 1.5 0 0 1 4 19.5z"/>'
                u'<path d="M8 7.5h7M8 10.5h7"/>',
    u"forja":   u'<g transform="translate(1 3) scale(.265)" stroke="none"><g fill="currentColor"><path d="M4 40H26V36H70V45H64Q50 46 49 56Q49 61 60 63V69H19V63Q30 61 30 56Q30 52 27 51C17 51 9 47 4 40Z"/><path d="M16 71H63V74H16Z"/><g transform="translate(-1 -4) rotate(-32 37 19)"><path d="M35 15H74Q78 15 78 19Q78 23 74 23L35 21Z"/><path d="M25 2H39V6H38V25L41 27V33H23V27L26 25V6H25Z"/></g></g><g fill="none" stroke="currentColor" stroke-linecap="round" stroke-width="2.6"><path d="M24 32L19 27M15 35L9 34M49 30L55 26"/></g></g>',
    u"obra":    u'<path d="M3 20h18"/><path d="M5 20V9.5L12 5l7 4.5V20"/>'
                u'<path d="M5 12.5l14 5M19 12.5l-14 5"/>',
    u"pacote":  u'<path d="M21 8.5v7a1.5 1.5 0 0 1-.8 1.3l-7.5 4a1.5 1.5 0 0 1-1.4 0'
                u'l-7.5-4A1.5 1.5 0 0 1 3 15.5v-7"/>'
                u'<path d="M3.3 7.7l8 4.3a1.5 1.5 0 0 0 1.4 0l8-4.3"/>'
                u'<path d="M12 12.4V21"/>'
                u'<path d="M11.3 3.2l-7.5 4a1.5 1.5 0 0 0 0 2.6"/>'
                u'<path d="M12.7 3.2l7.5 4a1.5 1.5 0 0 1 0 2.6"/>',
    u"fechar":   u'<path d="M6 6l12 12M18 6L6 18"/>',
    u"esquerda": u'<path d="M19 12H5M11 6l-6 6 6 6"/>',
    u"direita":  u'<path d="M5 12h14M13 6l6 6-6 6"/>',
    u"acima":    u'<path d="M12 19V5M6 11l6-6 6 6"/>',
    u"subir":    u'<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
    u"mais":     u'<path d="M12 5v14M5 12h14"/>',
    u"arquivo":  u'<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>',
    u"rodar":    u'<path d="M7 4.8v14.4a.8.8 0 0 0 1.2.7l11.3-7.2a.8.8 0 0 0 0-1.4L8.2 4.1A.8.8 0 0 0 7 4.8z"/>',
    u"carrinho": u'<path d="M4 6h16M4 12h16M4 18h10"/>',
    u"alerta":   u'<path d="M10.3 4.2L2.6 17.6A2 2 0 0 0 4.3 20.6h15.4a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0z"/>'
                 u'<path d="M12 9.5v4.5M12 17.2h.01"/>',
    u"desmarcar": u'<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>',
    u"contornos": u'<path d="M4.5 15.5C3 11 6 5.5 11.5 4.8s9 2.3 9 6.4-3.3 8-8.3 8-6.6-1.4-7.7-3.7z"/>'
                  u'<path d="M8.3 14.4c-.7-2.6 1.2-5.3 4.3-5.5s5 1.4 5 3.6-2.1 4.2-4.8 4.2-3.9-.6-4.5-2.3z"/>'
                  u'<circle cx="12.9" cy="12.6" r="1.1"/>',
    u"glioma":   u'<path d="M6 5c2-2 5 0 7-1 3-1 4 2 5 4s3 3 2 6-4 2-5 4-2 3-4 2-3-4-5-4-3-2-2-4 0-5 2-7z"/>'
                  u'<path d="M9 9c3-2 7 1 6 4s-4 4-6 1-1-4 0-5z"/>',
    u"metastases": u'<circle cx="7" cy="8" r="3.1"/><circle cx="17" cy="7" r="2.3"/>'
                   u'<circle cx="16" cy="16.5" r="3.6"/><circle cx="6" cy="17.5" r="1.7"/>',
    u"meningioma": u'<path d="M3 15C5 8 10 4 19 4l2 3C13 6 7 10 5 17z"/>'
                   u'<path d="M10 11c.4 4.5 6.3 5.5 8.5.8l1.5-3.6"/>',
    u"neuro_anatomia": u'<path d="M12 5c-1.7-2.7-5.6-2-6.2.9C3 6 2.8 9.9 4.3 11c-2 2-.7 5.6 1.8 6.1'
                       u'.8 3.5 4.8 4.1 5.9 1.9 1.1 2.2 5.1 1.6 5.9-1.9 2.5-.5 3.8-4.1 1.8-6.1'
                       u'1.5-1.1 1.3-5-.5-5.1C17.6 3 13.7 2.3 12 5zm0 0v14"/>'
                       u'<path d="M7 9c2 0 3 1 3 3m7-3c-2 0-3 1-3 3M7 15c1.4 0 2.3.7 2.3 2m7.7-2c-1.4 0-2.3.7-2.3 2"/>',
    u"nidus_vasos": u'<path d="M3 5c4 0 4 4 7 5m-7 9c4 0 4-4 7-5m4-4c3-1 3-5 7-5m-7 9c3 1 3 5 7 5M12 3v6m0 6v6"/>'
                    u'<circle cx="12" cy="12" r="3"/>',
    u"aplicador": u'<path d="M3 11c4-5 14-5 18 0v6c-4-4-14-4-18 0z"/>'
                   u'<path d="M7 5v7m5-8v7m5-6v7"/>',
    u"ponte":    u'<path d="M4 8h14M14 4l4 4-4 4"/><path d="M20 16H6M10 12l-4 4 4 4"/>',
    u"cubo":     u'<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
    u"corpo":    u'<circle cx="12" cy="4.6" r="2.4"/><path d="M10.9 7v1.2C8 8.8 6.3 9.4 5.6 11.4L4 18M13.1 7v1.2c2.9.6 4.6 1.2 5.3 3.2L20 18"/>'
                u'<path d="M12 9.6v7M8.8 11.5l3.2-.7 3.2.7M9 14.1l3-.7 3 .7M8.2 12.4V21M15.8 12.4V21M9.4 19.2c1.6-1.6 3.6-1.6 5.2 0"/>',
    u"pulmoes":  u'<path d="M12 3.5V11M12 9.5c-.8 1.3-2 1.9-3 1.9M12 9.5c.8 1.3 2 1.9 3 1.9"/>'
                 u'<path d="M9.6 6.6C6.2 7.4 4 11.6 4 16.6c0 2.1 1.1 3.4 3 3.4 2.4 0 3.6-1.8 3.6-4.7V8"/>'
                 u'<path d="M14.4 6.6c3.4.8 5.6 5 5.6 10 0 2.1-1.1 3.4-3 3.4-2.4 0-3.6-1.8-3.6-4.7V8"/>',
    u"vaso":     u'<path d="M12 21v-5.5c0-2.2-1.2-3.3-3.2-4.6S5 7.6 5 4"/>'
                 u'<path d="M12 15.5c0-2.2 1.2-3.3 3.2-4.6S19 7.6 19 4"/>'
                 u'<path d="M8.8 10.9C8.8 8.4 10 6.3 12 4.2M15.2 10.9c.2-1.6 1.1-3 2.4-4"/>',
    u"cruzamento": u'<ellipse cx="12" cy="12" rx="9" ry="3.6" transform="rotate(32 12 12)"/>'
                   u'<ellipse cx="12" cy="12" rx="9" ry="3.6" transform="rotate(-32 12 12)"/>'
                   u'<circle cx="12" cy="12" r="1.4" fill="currentColor"/>',
    u"malha":    u'<path d="M4 6.5c3 1.2 5-1 8 0s5 1.2 8 0M4 12c3 1.6 5-1.6 8 0s5 1.6 8 0M4 17.5c3 1.2 5-1 8 0s5 1.2 8 0"/>'
                 u'<path d="M6.5 4c1.2 3-1 5 0 8s1.2 5 0 8M12 4c1.6 3-1.6 5 0 8s1.6 5 0 8M17.5 4c1.2 3-1 5 0 8s1.2 5 0 8"/>',
    u"camadas":  u'<path d="M3 19.5c2-6.5 16-6.5 18 0"/><path d="M3 15c2-6.5 16-6.5 18 0"/>'
                 u'<path d="M3 15v4.5M21 15v4.5"/>',
    # GUARDA: o desenho mora em 84 unidades (o da porta); o traco 5.6 na escala da 1,6 dos outros.
    u"bolus":    u'<g transform="scale(.2857142857)" stroke-width="5.6">'
                 u'<path d="M13 56q-3 10 6 13l25 9q4 2 9-1l19-12q4-3 1-9L43 37Z"/>'
                 u'<path d="M13 48q-3 10 6 13l25 9q4 2 9-1l19-12q4-3 1-9L43 29Z"/>'
                 u'<path d="M15 37q-5 8 3 13l25 12q4 2 9-1l19-14q4-3-1-9L45 19q-5-3-9 0Z"/>'
                 u'<path d="m20 35 19-12q5-3 10 1l17 13q5 4-1 8L50 55q-5 3-10 0L20 44q-6-3 0-9Z"'
                 u' fill="currentColor" fill-opacity=".08"/></g>',
    u"exportar": u'<path d="M3 12h12.5M11.5 7l5 5-5 5M20 4.5v15"/>',
    u"converter": u'<rect x="3" y="3.5" width="8" height="8" rx="1.5"/><path d="M5.2 9.7l1.9-2.4 1.7 1.7"/>'
                  u'<path d="M7 14.5v1.5a2 2 0 0 0 2 2h4M11 16l2 2-2 2"/>'
                  u'<rect x="15" y="12" width="6" height="9" rx="1.2"/><path d="M17 15h2M17 17.5h2"/>',
    u"engrenagem": u'<path d="M9.3 3l.6-1h4.2l.6 2 1.8 1 2-.4 2.1 3.6-1.4 1.6v2.1l1.4 1.6-2.1 3.6-2-.4'
                   u'-1.8 1-.6 2H9.9l-.6-2-1.8-1-2 .4L3.4 14l1.4-1.6v-2.1L3.4 8.7l2.1-3.6 2 .4 1.8-1Z"/>'
                   u'<circle cx="12" cy="10.9" r="3"/>',
    u"inicio":   u'<path d="M4 11l8-7 8 7"/><path d="M6 9.5V20h12V9.5"/>',
    u"olho":     u'<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/>'
                 u'<circle cx="12" cy="12" r="3"/>',
    u"lapis":    u'<path d="M15.5 4.5l4 4L8 20H4v-4z"/><path d="M13 7l4 4"/>',
    u"rede":     u'<rect x="4" y="3.5" width="16" height="8" rx="2"/><path d="M8 7.5h.01'
                 u'M12 11.5v5M3.5 19h6M14.5 19h6"/><circle cx="12" cy="19" r="2.5"/>',
    u"imagem":   u'<rect x="3.5" y="4.5" width="17" height="15" rx="2"/>'
                 u'<circle cx="9" cy="9.5" r="1.6"/><path d="M4 17l5-5 4 4 2.5-2.5L20 17"/>',
    u"atraves":  u'<circle cx="9" cy="12" r="6"/><circle cx="15" cy="12" r="6" stroke-dasharray="2.2 2.2"/>',
    u"sala":     u'<path d="M15.5 4.6a8 8 0 1 0 0 14.8"/><rect x="13.5" y="2.5" width="6" height="4" rx="1"/>'
                 u'<rect x="14.5" y="17.5" width="4" height="4" rx="1"/><path d="M12 12h.01"/>',
    u"detector": u'<rect x="3.5" y="5" width="9" height="14" rx="1.2"/><path d="M15 12h6M18 9l3 3-3 3"/>',
    u"guardar":  u'<path d="M12 4v11M7 10l5 5 5-5"/><path d="M5 19h14"/>',
}


def icone(nome):
    tracos = _TRACOS.get(nome)
    return (_SVG % tracos) if tracos else u""


GLIFOS = {
    u"◈": u"contornos", u"⇄": u"ponte", u"◧": u"cubo", u"◑": u"pulmoes",
    u"⌇": u"vaso", u"◎": u"cruzamento", u"⧉": u"malha", u"◒": u"camadas",
    u"⇥": u"exportar", u"⚙": u"engrenagem", u"⌂": u"inicio", u"◉": u"olho",
    u"▶": u"rodar", u"◐": u"lua", u"✎": u"lapis",
}


def icone_de(valor):
    v = valor or u""
    if v in _TRACOS:
        return icone(v)
    if v in GLIFOS:
        return icone(GLIFOS[v])
    return v


CSS_ICONES = u"""
.ui-ic{display:inline-block;vertical-align:-.13em;flex:0 0 auto}
.ui-ic + *{margin-left:.5em}
button .ui-ic,.ui-bt .ui-ic,.btn .ui-ic{margin-right:.5em}
.ui-envio .ui-envio-ic>.ui-ic{margin:0;display:block}
"""


MARCA_ICONE = u'rel="icon" href="/favicon.svg"'

LINKS_ICONE = u"""
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="alternate icon" href="/favicon.ico" sizes="any">
<link rel="apple-touch-icon" href="/favicon.png">
"""


def _pendurar_icone(pagina):
    if not pagina or MARCA_ICONE in pagina:
        return pagina
    fim = pagina.lower().find(u"</head>")
    if fim < 0:
        return pagina
    return pagina[:fim] + LINKS_ICONE + pagina[fim:]


def montar_icone(app):
    import os
    from fastapi.responses import Response

    AQUI = os.path.dirname(os.path.abspath(__file__))
    TIPOS = {"favicon.svg": "image/svg+xml",
             "favicon.ico": "image/x-icon",
             "favicon.png": "image/png"}
    _marcas = {}

    def _servir(nome):
        caminho = os.path.join(AQUI, nome)
        try:
            with open(caminho, "rb") as f:
                dados = f.read()
        except Exception:
            return Response(status_code=404)
        if nome not in _marcas:
            import hashlib
            _marcas[nome] = '"%s"' % hashlib.sha256(dados).hexdigest()[:20]
        return Response(
            content=dados, media_type=TIPOS[nome],
            headers={"ETag": _marcas[nome],
                     "Cache-Control": "no-cache"})

    @app.get("/favicon.svg")
    def _fav_svg():
        return _servir("favicon.svg")

    @app.get("/favicon.ico")
    def _fav_ico():
        return _servir("favicon.ico")

    @app.get("/favicon.png")
    def _fav_png():
        return _servir("favicon.png")
