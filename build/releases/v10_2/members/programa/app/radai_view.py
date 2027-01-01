# -*- coding: utf-8 -*-
import radai_menu

CSS = u"""
.wrap{max-width:1500px;margin:0 auto;padding:0 16px 10px 16px}
button{font:inherit;font-size:12.5px;padding:7px 13px;border-radius:6px;
 border:1px solid var(--line-strong,#2a3a55);background:var(--panel-2,#0f1729);
 color:var(--text,#e6edf7);cursor:pointer}
button:hover{border-color:var(--accent,#4DA3FF);color:var(--text,#e6edf7)}
button:focus-visible{outline:2px solid var(--accent,#4DA3FF);outline-offset:2px}
button[disabled]{opacity:.45;cursor:not-allowed}
.vr .ui-bt.mini{padding:5px 12px;font-size:12px}
.rc-frase{color:var(--text-muted);font-size:13px;line-height:1.65;margin:0 0 14px 0}
.vr-lista{max-height:330px;margin-top:10px}
.vr-lista .ua-acao .ui-bt:disabled{width:max-content;max-width:330px;white-space:normal;text-align:start;line-height:1.4;opacity:.85}
.vr-vazio{border:1px dashed var(--line);border-radius:10px;padding:26px;
 text-align:center;color:var(--text-dim);font-size:12.5px;line-height:1.6}
.vr-vazio b{display:block;color:var(--text-muted);font-size:13.5px;margin-bottom:6px}

.vr-rolar{max-height:420px;overflow:auto}
.vr .ps-cx{min-width:0}.vr-neuro-pair{display:grid;grid-template-columns:1fr 1fr;gap:10px}.vr-neuro-pair figure{margin:0}.vr-neuro-pair img{display:block;width:100%;max-height:60vh;object-fit:contain;background:#04070c}#vr_revisao label{display:inline-flex;padding:5px;gap:4px}#vr_revisao a,#vr_revisao select,#vr_revisao input[type=range]{margin:7px}
.vr .vr-cartoes{margin:0;gap:10px}
.vr .vr-cartoes .ui-cartao{flex:1 1 190px;min-width:0;min-height:56px;padding:9px 14px}
.vr .vr-cartoes .ui-cartao:first-child{flex:1.3 1 230px}
.vr .vr-cartoes .ui-cartao-tx{min-width:0}
.vr .vr-cartoes .ui-cartao-rot{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.vr-import{position:relative;cursor:pointer}
.vr-import input[type=file]{position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer}
.vr-import[aria-disabled="true"]{opacity:.5;cursor:not-allowed}
.vr-import[aria-disabled="true"] input[type=file]{cursor:not-allowed}
.vr-import:focus-within{outline:2px solid var(--accent,#4DA3FF);outline-offset:2px}
.vr-editor{text-decoration:none}
#cx_verseg .rdt-viewer-tools{display:none !important}
.vr #cx_verseg{padding:12px 16px;margin-bottom:8px}
.vr #cx_verseg > .ps-cab{padding-bottom:8px}
.vr #cx_verseg > .ps-corpo{padding-top:10px}
.vr > .ui-alerta{margin-top:10px;padding-top:10px}
.vr > .ui-fn{margin:14px 0 14px}
.vr .ui-fn-frase:empty{display:none}
.vr-rolar{scrollbar-color:var(--line-strong) transparent}
.vr-busca{display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap}
.vr-campo{flex:1 1 240px;min-width:0}
.vr-busca input{width:100%;box-sizing:border-box}
.vr-busca label{display:block;font-size:11px;color:var(--text-dim);
 margin:0 0 4px;font-family:var(--font-mono,monospace);text-transform:uppercase;
 letter-spacing:.3px}
.vr-bts{display:flex;gap:6px;flex-wrap:wrap}
.vr .vr-busca{align-items:flex-start}
.vr .vr-bts{padding-top:19px}
.vr .vr-bts .ui-bt{min-height:34px}
#vr_msg,#vr_acervo_msg{font-size:12.5px;color:var(--text-dim)}
.vr-sub{font-size:13px;font-weight:650;margin:16px 0 0;color:var(--text);
 display:flex;align-items:center;gap:8px}
/* GUARDA: o popup das séries fica fora de .vr. */
.vr-sub.oculto,.vr-vazio.oculto,.vr .oculto{display:none !important}
.vr-serie{margin:6px 0 12px}
.vr-ps{position:relative}
.vr-ps-ajuda{position:absolute;right:4px;top:8px;z-index:2}
.vr-campo-l{display:flex;gap:6px;align-items:stretch}
.vr-campo-l input{flex:1 1 auto;min-width:0}
.vr-filtro{margin:10px 0 0}
.vr-sem{display:flex;align-items:center;justify-content:space-between;gap:8px 14px;flex-wrap:wrap;margin:0 0 10px;font-size:12.5px;color:var(--text-dim)}
#vr_est{margin:8px 0 0}
"""

PAGINA = u"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<title>Ver segmentação · Local Suite</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
@VERCSS@
@VISORCSS@
</style></head><body><div class="wrap vr">

@CABECA@



<div class="vr-serie" id="cx_vr0">@CARTAO@</div>

@VERSEG@

@ALERTA@

</div>
@POPUP@
<script>
@VISORJS@
@VERSEGJS@
@VERJS@
</script>
</body></html>"""

ACERVO_HTML = u"""
 <div class="vr-sem"><span data-radai-frase>Aqui ficam as séries já segmentadas nesta estação.</span>
  <button type="button" class="ui-bt" onclick="vrSemSegmentacao()" data-radai-frase>Abrir TC ou RM sem segmentação</button></div>
 @TABELA@
 <div id="vr_acervo_msg" class="sub" role="status" style="margin-top:8px"></div>
"""

PASTA_HTML = u"""
 <div class="vr-busca">
  <div class="vr-campo">
   <label for="vr_pasta">Pasta do exame, ou o <b>.zip</b> dele</label>
   <div class="vr-campo-l"><input type="text" id="vr_pasta" spellcheck="false"
    placeholder="cole o caminho da pasta, ou use o Procurar ao lado">@FAV@</div>
  </div>
  <div class="vr-bts">
   <button type="button" class="ui-bt" id="vr_procurar" onclick="vrProcurar(this)">Procurar&hellip;</button>
  </div>
 </div>
 <div class="vr-filtro">@FILTRO@</div>
 <div id="vr_msg" class="sub" role="status" style="margin-top:8px"></div>
 <div id="vr_est" class="ui-vl-est" role="status" aria-live="polite"></div>
 <h3 class="vr-sub oculto" id="vr_sub_encontradas">Séries encontradas
  <span class="ui-ajuda dir" tabindex="0" aria-label="ajuda">?<span class="ui-balao"><p data-radai-frase>Escolha a série de TC ou RM. Ela abre com os contornos que tiver; sem nenhum, abre só a imagem.</p></span></span></h3>
 <div id="vr_vazio" class="vr-vazio oculto"></div>
 <div id="vr_lista" class="ui-acervo vr-lista" aria-label="séries da pasta" hidden></div>
"""

JS = u"""
// O pedido de comparar vale para a primeira série aberta, e não para todas as que vierem depois.
var VR = {series: [], escolhida: -1, uidPedido: '', handoff: false, pedido: 0,
 comparar: new URLSearchParams(location.search).get('comparar') === '1'};
function vrPedidoDeComparar(){ const sim = VR.comparar; VR.comparar = false; return sim; }
function vrPopup(){ return window.uiPopupSerie ? uiPopupSerie('vr_escolha') : null }

function esc(s){
 return String(s == null ? '' : s)
  .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;');
}

// GUARDA: quem lista é o servidor, por POST e só pastas; caminho de paciente não vai em GET.
function vrProcurar(bt){
 var campo = vrEl('vr_pasta');
 if(!window.uiExplorador){ vrMsg('não consegui abrir o seletor de pastas', false); return; }
 window.uiExplorador({titulo: 'Escolher a pasta', origem: bt || null,
  inicial: ((campo && campo.value) || '').trim(),
  aoUsar: function(c){
   if(!c) return;
   if(campo) campo.value = c;
   vrVarrer();
  }});
}
document.addEventListener('keydown', function(ev){
 if(ev.key === 'Enter' && ev.target && ev.target.id === 'vr_pasta'){
  ev.preventDefault(); vrVarrer();
 }
});

function vrEl(id){ return document.getElementById(id) }
function vrMsg(t, ok){
 var e = vrEl('vr_msg');
 if(window.uiTexto) window.uiTexto(e, t || ''); else e.textContent = t || '';
 try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(x){}
 e.style.color = (ok === false) ? 'var(--perigo,#E96A5C)' : 'var(--text-dim)';
}



function vrDataBr(d){
 d = (d==null?'':(''+d)).trim();
 var m = /^(\\d{4})(\\d{2})(\\d{2})/.exec(d);
 return m ? (m[3]+'/'+m[2]+'/'+m[1]) : d;
}
var VR_TABELA = null, vrPedidoAbrir=null;
document.addEventListener('ui-fechar-leituras',function(ev){
 if(vrPedidoAbrir && ev.target.contains(vrEl('vr_acervo'))){ vrPedidoAbrir.abort();vrPedidoAbrir=null;vrCarregandoVisor(false) }
});
function vrAcervo(){
 if(window.uiPopupSerie)
  uiPopupSerie('vr_escolha', {sozinho: function(){ return !VR.handoff }});
 if(window.psAbrir) psAbrir('cx_verseg');
 if(!window.uiTabelaAcervo || !vrEl('vr_acervo')) return;
 VR_TABELA = window.uiTabelaAcervo('vr_acervo', {url:vrEl('editor_conteudo')?'/api/ver/editaveis':'/api/ver/acervo',aoAbrir: vrAbrirDoAcervo,
  vazio: window.uiAjudaAcervoVazio});
 var fav = document.querySelector('[data-ui-fav="vr_pasta"]');
 if(fav) fav._uiAoPreencher = function(){ vrMsg('Pasta favorita preenchida') };
 var dates = vrEl('vr_dias');
 if(dates) dates.onchange = function(){ if(vrEl('vr_pasta').value.trim()) vrVarrer() };
}

function vrImportar(ligado){
 var c = document.querySelector('.vr-import'); if(!c) return;
 var i = c.querySelector('input'); if(i) i.disabled = !ligado;
 c.setAttribute('aria-disabled', ligado ? 'false' : 'true');
}
document.addEventListener('click', function(ev){
 var a = ev.target && ev.target.closest ? ev.target.closest('#vr_editor') : null;
 if(!a || typeof CP === 'undefined' || !CP.serie || !CP.serie.b) return;
 var entrada = document.querySelector('#cx_verseg .rdt-editor-entry');
 if(!entrada) return;
 ev.preventDefault();
 if(!entrada.disabled) entrada.click();
});
function vrAcervoMsg(t, ok){
 var e = vrEl('vr_acervo_msg'); if(!e) return;
 if(window.uiTexto) window.uiTexto(e, t || ''); else e.textContent = t || '';
 e.style.color = (ok === false) ? 'var(--perigo,#E96A5C)' : 'var(--text-dim)';
}
function vrCarregandoVisor(ligado){
 try{
  var cx = vrEl('cx_verseg'), raiz = vrEl('cp_raiz');
  var aberto = !!(raiz && raiz.classList && !raiz.classList.contains('cp-oculto'));
  var alvos = aberto ? [vrEl('cp_visor0'), vrEl('cp_visor1')] : [vrEl('cp_vazio')];
  if(!ligado) alvos = [vrEl('cp_vazio'), vrEl('cp_visor0'), vrEl('cp_visor1')];
  if(ligado && window.psAbrir) window.psAbrir('cx_verseg');
  alvos.forEach(function(a){
   if(a && window.uiCarregando) window.uiCarregando(a, !!ligado, 'abrindo a série…');
  });
  if(ligado && cx && cx.scrollIntoView) cx.scrollIntoView({block: 'start', behavior: 'smooth'});
 }catch(e){}
}
function vrMarcarAcervo(i){
 try{ if(VR_TABELA) VR_TABELA.marcar(i == null ? null : i) }catch(e){}
}
function vrFalhaAoAbrir(e){
 vrCarregandoVisor(false);
 // GUARDA: a frase e a exceção em nós separados; colados, não casam a chave.
 var m = vrEl('vr_acervo_msg'); if(!m) return;
 var h = '<span data-radai-frase>não consegui abrir a série</span> <code></code>';
 if(window.uiHTML) window.uiHTML(m, h); else m.innerHTML = h;
 m.querySelector('code').textContent = String((e && e.message) || e || '');
 m.style.color = 'var(--perigo,#E96A5C)';
}
// GUARDA: a linha do acervo leva só o bilhete; a pasta e o UID ficam no servidor.
async function vrNeuroReview(linha){
 const ticket=linha.bilhete,container=vrEl('vr_revisao'),pick=++VR.pedido;
 if(!container)return;
 vrPopup()?.fechar();vrAcervoMsg('');vrCarregandoVisor(true);
 try{
  const get=async(path,options)=>{const r=await fetch(path,options);if(!r.ok)throw Error(r.status+' '+r.statusText);return r.json()};
  const base='/api/recon3d/',state=await get(base+'estado?b='+encodeURIComponent(ticket));
  const model=await get(base+'estruturas',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({b:ticket,rs:'neuro'})});
  if(pick!==VR.pedido)return;
  const make=(tag,txt)=>{const e=document.createElement(tag);if(txt)e.textContent=txt;return e;};
  container.replaceChildren();container.hidden=false;vrEl('cx_verseg').hidden=true;window.CP.serie=null;
  vrImportar(false);
  const title=make('h2',linha.desc||'NEURO RT'),link=make('a','3D');
  link.href='/recon3d/anatomia?b='+encodeURIComponent(ticket);container.append(title,link);
  const select=make('select'),slider=make('input'),mark=make('output'),panels=make('div');slider.type='range';panels.className='vr-neuro-pair';
  for(const text of ['Axial','Coronal','Sagital'])select.append(make('option',window.radaiFrase?.(text)||text));
  container.append(select,slider,mark,panels);
  const sides=[false,true].map(over=>{const pane=make('figure'),im=make('img');im.alt=linha.desc||'NEURO RT';pane.append(im);panels.append(pane);return {im,over}});
  let names=null;
  const filter=make('details'),summary=make('summary',window.radaiFrase?.('Estruturas')||'Estruturas');filter.append(summary);
  for(const roi of model.estruturas||[]){const label=make('label'),ck=make('input');ck.type='checkbox';ck.value=roi.nome;ck.checked=true;label.append(ck,document.createTextNode(roi.nome));filter.append(label)}
  container.append(filter);filter.onchange=()=>{names=[...filter.querySelectorAll('input:checked')].map(n=>n.value);draw()};
  function draw(){const axis=select.selectedIndex,last=Math.max(0,state.forma[axis]-1),idx=Number(slider.value);mark.textContent=(idx+1)+' / '+(last+1);
   for(const s of sides){const q=new URLSearchParams({b:ticket,eixo:axis,pos:last?idx/last:0,laje:0,rs:'neuro',segmentacao:s.over});
    if(names&&s.over)q.set('nomes',JSON.stringify(names));s.im.src=base+'projecao?'+q}
  }
  function plane(){slider.min=0;slider.max=state.forma[select.selectedIndex]-1;slider.value=Math.floor(Number(slider.max)/2);draw()}
  select.onchange=plane;slider.oninput=draw;panels.onwheel=e=>{e.preventDefault();slider.value=Number(slider.value)+Math.sign(e.deltaY);draw()};plane();
  window.uiCartaoRotulo?.('vr_cartao',linha.desc||'NEURO RT');
 }catch(e){if(pick===VR.pedido)vrFalhaAoAbrir(e)}finally{if(pick===VR.pedido)vrCarregandoVisor(false)}
}
function vrAbrirDoAcervo(linha, i){
 if(!linha || !linha.bilhete && !linha.fila) return;
 if(linha.revisao_neuro){
  vrNeuroReview(linha);return;
 }
 vrAcervoMsg('');
 vrCarregandoVisor(true);
 if(vrPedidoAbrir)vrPedidoAbrir.abort();
 var pedido=vrPedidoAbrir=new AbortController();
 return fetch('/api/ver/abrir', {method:'POST',signal:pedido.signal,
   headers:{'Content-Type':'application/json'},
   body: JSON.stringify({bilhete: linha.bilhete, fila: linha.fila})})
  .then(function(r){ return r.json() })
  .then(function(d){
   if(pedido.signal.aborted)return; vrPedidoAbrir=null;
   var s = d && d.serie;
   if(!s){
    vrCarregandoVisor(false);
    vrMarcarAcervo(null);
    vrAcervoMsg(d?.erro||'não consegui abrir a série', false);
    return;
   }
   vrMarcarAcervo(i);
   VR.escolhida = -1;
   if(VR.series.length) vrPintar();
   vrAbrirSerie([s], 0);
   return true;
  })
  .catch(function(e){if(!pedido.signal.aborted)vrFalhaAoAbrir(e)});
}
document.addEventListener('DOMContentLoaded', vrAcervo);
document.addEventListener('DOMContentLoaded',function(){
 const root=document.getElementById('editor_conteudo');
 if(!root)return;
 const header=document.querySelector('.rce-entry'),note=root.nextElementSibling;
 const help=header.querySelector('[data-rce-help]');
 if(help&&window.RadaiContourEditor)help.textContent=['studioHelp','nvQueueHelp','scenePartial'].map(RadaiContourEditor.text).join(' ');
 function fit(){
  const tail=note?Math.max(0,note.offsetHeight+parseFloat(getComputedStyle(note).marginTop||0)+parseFloat(getComputedStyle(note).marginBottom||0)):0;
  const dock=matchMedia('(max-width:1100px)').matches&&document.querySelector('aside.radai-tarefas')?43:0;
  root.style.height=Math.max(0,document.documentElement.clientHeight-root.getBoundingClientRect().top-tail-dock-3)+'px';
 }
 fit();const observer=new ResizeObserver(fit);observer.observe(header);if(note)observer.observe(note);
 if(document.body.firstElementChild&&document.body.firstElementChild!==root)observer.observe(document.body.firstElementChild);
 window.addEventListener('resize',fit);
});

function vrVarrer(o){
 o = o || {};
 var p = (vrEl('vr_pasta').value || '').trim();
 if(!p){ vrMsg('diga onde procurar', false); if(window.uiTremer) uiTremer(vrEl('vr_pasta')); return; }
 if(!window.uiVarrerLista){ vrMsg('não consegui procurar nesta pasta', false); return; }
 vrMsg('');
 var pedido = ++VR.pedido;
 VR.series = []; VR.escolhida = -1;
 vrEl('vr_lista').hidden = true;
 vrEl('vr_vazio').className = 'vr-vazio oculto';
 vrEl('vr_sub_encontradas').className = 'vr-sub oculto';
 window.uiVarrerLista({estado: 'vr_est', uso: @USO_JS@, chave: 'verseg', pasta: p,
  dias: (o.dias == null) ? 'vr_dias' : o.dias,
  pintar: function(linhas){
   if(pedido !== VR.pedido || !linhas.length) return;
   VR.series = linhas;
   // A pasta que mostrou séries volta preenchida na próxima visita; a que veio do Rodar agora, não.
   if(!VR.handoff) try{ localStorage.setItem('radai_ver_ultima_pasta', p) }catch(e){}
   vrEl('vr_sub_encontradas').className = 'vr-sub';
   vrPintar();
  },
  aoFim: function(linhas,d){ if(pedido !== VR.pedido)return; if(d.parado){VR.handoff=false;VR.uidPedido=''} vrFimDaBusca(linhas || [], p) },
  aoErro: function(){ if(pedido === VR.pedido) vrFimDaBusca([], p) }});
}
function vrFimDaBusca(linhas, p){
 VR.series = linhas;
 if(!VR.series.length){
  if(VR.handoff){ VR.handoff = false; VR.uidPedido = ''; vrEscolherDeNovo(); }
  vrEl('vr_lista').hidden = true;
  vrEl('vr_vazio').innerHTML = '<b data-radai-frase>Nenhuma TC ou RM nesta pasta</b>'
    + '<span data-radai-frase>' + esc(uiMolde(@NENHUMA_JS@, [p])) + '</span>';
  vrEl('vr_vazio').className = 'vr-vazio';
  vrEl('vr_sub_encontradas').className = 'vr-sub';
  try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){}
  return;
 }
 vrEl('vr_sub_encontradas').className = 'vr-sub';
 vrPintar();
 if(VR.uidPedido){
  var k = -1;
  VR.series.forEach(function(x, j){ if(k < 0 && x.uid === VR.uidPedido) k = j; });
  VR.uidPedido = '';
  if(vrSerieDisponivel(VR.series[k])){ VR.escolhida = k; vrPintar(); vrAbrirSerie(VR.series, k); }
  else vrEscolherDeNovo();
 } else if(VR.handoff) vrEscolherDeNovo();
 VR.handoff = false;
}

function vrSerieDisponivel(s){ return !!(s && !s.carregando && s.b); }

function vrPintar(){
 uiTabelaDaPasta('vr_lista', VR.series, function(s, i){
  if(!vrSerieDisponivel(s)) return;
  VR.escolhida = i;
  vrPintar();
  vrMarcarAcervo(null);
  vrAbrirSerie(VR.series, i);
 }, VR.escolhida);
}

// A comparação abre no próprio estúdio, com o paciente que já está na tela.
function vrComparar(){
 const aberto = window.RadaiContourEditor && window.RadaiContourEditor.current();
 if(aberto){ aberto.startCompare(); return; }
 VR.comparar = true; vrEscolherDeNovo();
}
// Série sem segmentação se abre pela pasta; com a pasta já preenchida, a lista sai na hora.
function vrSemSegmentacao(){
 window.uiGuia('vr_guias', 'pasta');
 vrEl('vr_pasta').focus();
 if(vrEl('vr_pasta').value.trim()) vrVarrer();
}
function vrEscolherDeNovo(){
 var p = vrPopup(); if(p) p.abrir(vrEl('vr_cartao'));
}
function vrNoEditor(cfg){
 const editor=cfg.inlineRoot;
 uiCartaoRotulo('vr_cartao',cfg.rotulo);
 window.uiLado?.('0');window.uiDireita?.('1',false);
 VR.convite=VR.convite||editor.firstElementChild;
 editor.replaceChildren();
 // Desenho retomado já está pronto, e o teclado segue nele: o botão que o abriu saiu da tela.
 return window.RadaiContourEditor.open(cfg).then(E=>{if(E.initialReady)E.planes[E.active].canvas.focus({preventScroll:true});});
}
// Recarregada, a página volta ao desenho que estava aberto, com o clique que ficou em andamento.
document.addEventListener('DOMContentLoaded',()=>{
 const editor=vrEl('editor_conteudo');if(!editor||!window.RadaiContourEditor?.back)return;
 VR.volta=window.RadaiContourEditor.back(s=>{
  const i=s.identity||{};
  return {inlineRoot:editor,rotulo:[vrDataBr(i.study_date),i.patient_id,i.series_description].filter(x=>x).join(' · '),chooseSeries:vrEscolherDeNovo,onClose:()=>{if(!window.RadaiContourEditor.current())vrSemSerie();}};
 }).then(cfg=>{
  const meu=VR.retomando;VR.retomando=false;if(meu)VR.handoff=false;
  if(window.RadaiContourEditor.current())return false;
  if(cfg){vrNoEditor(cfg);return true;}
  if(meu){if(window.RadaiContourEditor.drafts().length)vrSemSerie();else vrEscolherDeNovo();}
  return false;
 }).catch(()=>false);
});
// Sem série aberta fica o convite do começo ou, havendo desenho não gravado, a volta a cada um.
function vrSemSerie(){
 const guardados=window.RadaiContourEditor.drafts();
 VR.convite=VR.convite||vrEl('editor_conteudo').firstElementChild;
 let no=VR.convite;
 if(guardados.length){
  no=document.createElement('div');no.className='rce-empty-studio';
  no.innerHTML='<div class="rce-kept">'
   +(guardados.length>1?'<p id="vr_guardado" data-radai-frase>Rascunhos guardados nesta sessão</p>':'<p id="vr_guardado" data-radai-frase>Rascunho guardado nesta sessão</p>')
   +guardados.map((g,i)=>'<div class="rce-kept-one"><span id="vr_guardado_'+i+'" translate="no">'+esc(g.cfg.rotulo)+'</span>'
    +'<button type="button" class="ui-bt pri" aria-describedby="vr_guardado vr_guardado_'+i+'" data-radai-frase>Continuar o desenho</button></div>').join('')
   +'<button type="button" class="ui-bt" onclick="vrEscolherDeNovo()" data-radai-frase>Escolher outra série</button></div>';
  no.querySelectorAll('.pri').forEach((b,i)=>b.onclick=()=>vrNoEditor(guardados[i].cfg));
 }
 uiCartaoRotulo('vr_cartao','');
 vrEl('editor_conteudo').replaceChildren(no);
 window.radaiRetraduzir?.();
 no.querySelector('button').focus({preventScroll:true});
}
async function vrAbrirSerie(lista, i){
 var s = (lista || [])[i];
 if(!vrSerieDisponivel(s)) return;
 var pp = vrPopup(); if(pp) pp.fechar();
 var editor=vrEl('editor_conteudo');
 if(editor){
   const current=window.RadaiContourEditor.current();
   if(current?.cfg.b===s.b&&current.initialReady)return;
   if(current){
    if(current.busy||current.dirty&&!await window.RadaiContourEditor.ask('editor.trocar_serie','trocar','discard'))return;
    if(window.RadaiContourEditor.current()!==current)return;
    current.close(true);if(window.RadaiContourEditor.current())return;
   }
 }
 if(!editor&&window.uiCartaoRotulo) uiCartaoRotulo('vr_cartao', 'Trocar a série', true);
 VR.pedido++;const review=vrEl('vr_revisao');if(review){review.hidden=true;vrEl('cx_verseg').hidden=false;}
 if(editor){
   const sets=(s.rs||[]).filter(r=>r.arquivo&&!r.mapa&&r.cod!=='rotulos'&&r.arquivo!=='@rotulos'&&!/[.]npz$/i.test(r.arquivo));
   // Das cópias gravadas no editor, abre a mais recente: o nome traz a data, e a lista vem da mais antiga.
   const chosen=sets[0]?.cod==='manual'?sets.filter(r=>r.cod==='manual').at(-1):sets[0];
   // O desenho desta série que ficou guardado continua de onde parou.
   const guardado=window.RadaiContourEditor.drafts().find(g=>g.cfg.b===s.b);
   const cfg={inlineRoot:editor,rotulo:[vrDataBr(s.date),s.pid,s.desc].filter(x=>x).join(' · '),chooseSeries:vrEscolherDeNovo,compare:vrPedidoDeComparar(),nvFirst:new URLSearchParams(location.search).get('tool')==='click',b:s.b,source:'thumbnail',rs:guardado?guardado.cfg.rs:chosen?.arquivo||(s.preparada?'preparado':'')};
   cfg.onClose=receipt=>{
    // O que foi gravado ou importado entra na linha da lista, e a série reabre nele.
    const saved=receipt?.basename&&!receipt.fallback,file=saved?receipt.basename:cfg.rs;
    if(file&&file!=='preparado'&&!sets.some(r=>r.arquivo===file)){
     s.rs=[...(s.rs||[]),{arquivo:file,cod:saved?'manual':'importado',curto:file,rotulo:file}];s.sem_contorno=false;
     if(VR.series.length)vrPintar();
    }
    if(!window.RadaiContourEditor.current())vrSemSerie();};
   vrNoEditor(cfg).then(()=>{if(guardado&&cfg.compare)vrComparar();});return;
 }
 vrImportar(true);
 vrCarregandoVisor(false);
 if(window.psAbrir) psAbrir('cx_verseg');
 if(typeof cpAbrirSerie === 'function') cpAbrirSerie(s);
 var cx = vrEl('cx_verseg');
 if(cx && cx.scrollIntoView){
  try{ cx.scrollIntoView({block: 'start', behavior: 'smooth'}); }catch(e){}
 }
}

(function(){
 try{
  var p = sessionStorage.getItem('radai_ver_pasta');
  var u = sessionStorage.getItem('radai_ver_uid') || '';
  sessionStorage.removeItem('radai_ver_uid');
  var alvo = document.getElementById('vr_pasta');
  if(!alvo) return;
  if(!p){ alvo.value = localStorage.getItem('radai_ver_ultima_pasta') || ''; return; }
  sessionStorage.removeItem('radai_ver_pasta');
  if(window.uiGuia) window.uiGuia('vr_guias', 'pasta');
  alvo.value = p;
  VR.uidPedido = u;
  VR.handoff = true;
  if(typeof vrVarrer === 'function'){ vrVarrer({dias: 0}); }
 }catch(e){}
})();
(function(){
 // GUARDA: o endereço leva só o número do cartão da fila; a pasta e o UID ficam no servidor.
 var f = new URLSearchParams(location.search).get('fila');
 if(!f) return;
 VR.handoff = true;
 document.addEventListener('DOMContentLoaded', function(){
  Promise.resolve(VR.volta).then(function(voltou){
  if(voltou){ VR.handoff = false; return; }
  window.uiCarregando('editor_conteudo', true, 'abrindo a série…');
  return vrAbrirDoAcervo({fila: f}).then(function(abriu){
   VR.handoff = false;
   window.uiCarregando('editor_conteudo', false);
   if(!abriu) vrEscolherDeNovo();
  });
  });
 });
})();
// GUARDA: é a última a rodar antes de a página carregar. Depois disso a lista de séries já teria aberto por cima do desenho retomado.
try{ if(!VR.handoff && vrEl('editor_conteudo') && sessionStorage.getItem('radai.editor.kept')) VR.retomando = VR.handoff = true; }catch(e){}
"""


def _estilo_do_cartao():
    return (u'style="--ui-cartao-cor:var(--mod-auto);'
            u'--ui-cartao-fraco:var(--mod-auto-fraco)"')


def _cartao_importar(radai_ui, radai_rt_importar):
    # GUARDA: o rótulo leva o status do importador; o campo só liga com uma série aberta.
    return (u'<label class="ui-cartao vr-import" aria-disabled="true" %s>'
            u'<span class="ui-cartao-ic" aria-hidden="true">%s</span>'
            u'<span class="ui-cartao-tx"><span class="ui-cartao-tit" '
            u'data-radai-frase>Importar RTSTRUCT</span>'
            u'<span class="ui-cartao-rot"><span data-rs-status role="status" '
            u'aria-live="polite"><span data-radai-frase>Um arquivo .dcm desta série'
            u'</span></span></span></span>'
            u'<input type="file" data-rs-import disabled accept="%s" '
            u'aria-label="Importar RTSTRUCT"></label>'
            % (_estilo_do_cartao(), radai_ui.icone(u"mais"),
               radai_rt_importar.ACEITA))


def _cartao_editor(radai_ui):
    return (u'<a class="ui-cartao vr-editor" id="vr_editor" '
            u'href="/contourlab/editor" %s>'
            u'<span class="ui-cartao-ic" aria-hidden="true">%s</span>'
            u'<span class="ui-cartao-tx"><span class="ui-cartao-tit" '
            u'data-radai-frase>Click AI Studio</span>'
            u'<span class="ui-cartao-rot" data-radai-frase>Segmente com a IA e salve um novo '
            u'RTSTRUCT</span></span>'
            u'<span class="ui-cartao-seta" aria-hidden="true">%s</span></a>'
            % (_estilo_do_cartao(), radai_ui.icone(u"contornos"),
               radai_ui.icone(u"direita")))


def _pagina(editor=False):
    import json
    css_visor, js_visor, bloco, js_verseg = u"", u"", u"", u""
    try:
        import radai_viewseg
        bloco = radai_viewseg.bloco(numero=u"2")
        css_visor = css_visor + radai_viewseg.CSS
        js_verseg = radai_viewseg.JS
    except Exception as e:
        bloco = (u'<section class="ps-cx"><h2 class="ps-cab">'
                 u'<span class="ps-num">2</span>Visor</h2><div class="ps-corpo">'
                 u'indisponível nesta instalação (%s)</div></section>'
                 % type(e).__name__)
    cabeca, guias, ajuda_serie, alerta = _partes_do_padrao()
    import radai_ui
    cartao = radai_ui.cartao_de_serie(u"vr_cartao", u"vr_escolha",
                                      u"Escolha a série",
                                      chave_modulo=u"autocontorno", numero=u"1")
    import radai_rt_importar
    pagina = PAGINA
    if editor:
        pagina=pagina.replace('<title>Ver segmentação','<title>Click AI Studio').replace(
            '@CABECA@','<div class="rce-entry">@CABECA@<div id="cx_vr0">@CARTAO@</div></div>').replace(
            '<div class="vr-serie" id="cx_vr0">@CARTAO@</div>','')
        cabeca=radai_ui.cabeca_de_funcao(ICONE,u"Click AI Studio",u"",radai_ui.ajuda(u"Clique em cada estrutura e a IA contorna; edite o que precisar e salve um novo RTSTRUCT."),u"autocontorno")
        cabeca=cabeca.replace('</p></span></span>', '</p><p data-rce-help></p></span></span>', 1)
        cartao = ('<div class="rce-series-actions">' + cartao +
                  '<a class="ui-bt op" href="/lote" data-radai-frase>Segmentar novo caso</a><button type="button" class="ui-bt op" onclick="vrComparar()" data-radai-frase>Comparar segmentações</button></div>')
        bloco='<div id="editor_conteudo"><div class="rce-empty-studio"><button type="button" class="rce-start" onclick="vrEscolherDeNovo()">' + radai_ui.icone(u"contornos") + '<span data-radai-frase>Escolha a série</span></button></div></div>'
        alerta=''
    else:
        bloco += '<section id="vr_revisao" hidden></section>'
        cartao = (u'<div class="ui-cartoes vr-cartoes">' + cartao
                  + _cartao_importar(radai_ui, radai_rt_importar)
                  + _cartao_editor(radai_ui) + u'</div>')
    popup = radai_ui.popup_de_serie(
        u"vr_escolha", u'<div class="vr-ps"><div class="vr-ps-ajuda">%s</div>%s</div>'
        % (ajuda_serie, guias), sozinho=True)
    return (pagina.replace("@VERCSS@", CSS)
                  .replace("@VISORCSS@", css_visor)
                  .replace("@VISORJS@", js_visor)
                  .replace("@VERSEGJS@", js_verseg)
                  .replace("@VERJS@", JS.replace("@USO_JS@", json.dumps(USO_DA_VARREDURA))
                                     .replace("@NENHUMA_JS@", json.dumps(
                                         NENHUMA_CONTORNADA, ensure_ascii=False)))
                  .replace("@CABECA@", cabeca)
                  .replace("@CARTAO@", cartao)
                  .replace("@POPUP@", popup)
                  .replace("@ALERTA@", alerta)
                  .replace("@VERSEG@", bloco))


ICONE = u"&#9673;"
NOME = u"Ver segmentação"
FRASE = (u"Avalie os resultados comparando diferentes processamentos em cortes "
         u"axiais lado a lado, e veja como eles se comportam.")
AJUDA = (
    u"Escolha uma série já contornada — no Acervo Local desta estação ou "
    u"apontando a pasta de outra — e ela abre em dois visores axiais, no "
    u"mesmo corte.",
    u"Cada visor mostra um arquivo da série: o STUDY, o FULL, o TS cru, os "
    u"outros modelos, os plugins e o mapa de rótulos dos estudos 3D. Ligue, "
    u"desligue e espelhe as estruturas de um lado no outro, ou leve o "
    u"conjunto visível às Reconstruções 3D.",
    u"Aqui se olha: nada nesta tela mede, aprova ou grava.",
)
AJUDA_DA_SERIE = (
    u"No Acervo Local estão as séries que este programa contornou nesta "
    u"estação.",
    u"A série que o Vigia já preparou também aparece, mesmo sem RTSTRUCT: "
    u"ela abre com as estruturas prontas para ver, editar e gravar.",
    u"Série contornada em outra estação, ou que ainda não tem segmentação, "
    u"não aparece no acervo: para essa, use a aba Aponte uma pasta.",
    u"O nome do paciente, a modalidade e a espessura são lidos da série na "
    u"hora em que a lista abre, e não ficam gravados no acervo.",
)


def _acervo_html():
    try:
        import radai_tabela_acervo
        tabela = radai_tabela_acervo.html(u"vr_acervo", u"vr-rolar")
    except Exception:
        tabela = u'<div class="ui-acervo vr-rolar" id="vr_acervo"></div>'
    return ACERVO_HTML.replace(u"@TABELA@", tabela)


def _partes_do_padrao():
    import radai_ui
    import radai_modules
    cabeca = radai_ui.cabeca_de_funcao(ICONE, NOME, u"",
                                       radai_ui.ajuda(FRASE, *AJUDA),
                                       u"autocontorno")
    pasta = (PASTA_HTML.replace(u"@FAV@", radai_ui.botao_favorita(u"vr_pasta"))
             .replace(u"@FILTRO@", radai_ui.filtro_de_data(u"vr_dias")))
    guias = radai_ui.abas_de_serie(u"vr_guias", [
        (u"acervo", u"Acervo Local", _acervo_html()),
        (u"pasta", u"Aponte uma pasta", pasta),
    ], padrao=u"acervo", cor_var=u"--mod-auto")
    return (cabeca, guias, radai_ui.ajuda(*AJUDA_DA_SERIE, direita=True),
            radai_modules.linha_clinica(u"autocontorno"))


USO_DA_VARREDURA = "verseg"
MIN_CORTES = 2
NENHUMA_CONTORNADA = u"Confira se %s é a pasta do exame, com os arquivos DICOM."
SO_TC_E_RM = u"Aqui só abrem séries de TC e RM."


def motivo_para_nao_abrir(serie):
    """Frase da série que o editor nunca abre; vazia quando ela abre ou não é de imagem."""
    from radai_contour_edit_i18n import error_message
    from radai_multiquadro import SEM_IMAGEM, quadros_num_arquivo_so
    mod = str(serie.get("modalidade") or u"").upper()
    if mod not in ("CT", "MR"):
        return SO_TC_E_RM if mod and mod not in SEM_IMAGEM else u""
    if quadros_num_arquivo_so(serie):
        return u""
    if int(serie.get("cortes") or 0) < MIN_CORTES:
        return error_message("ONE_IMAGE")
    return error_message("NO_PIXELS") if all(a.get("pixel") for a in serie["arquivos"]) else u""


def _preparada(pasta, uid):
    """A série tem as estruturas guardadas ao lado, prontas para abrir no editor mesmo sem RTSTRUCT."""
    from radai_estudo_formato import existe
    try:
        return existe(pasta, uid)
    except (OSError, ValueError):
        return False


def linha_contornada(linha, pasta, s):
    import radai_viewseg
    if int(s.get("cortes") or 0) < MIN_CORTES:
        return False
    arquivos = radai_viewseg.arquivos_contornados(
        pasta, s.get("uid"), s.get("irmas") or ())
    b = linha.get("bilhete") or u""
    preparada = _preparada(pasta, s.get("uid"))
    linha.update({"b": b, "rs": arquivos, "preparada": preparada, "sem_contorno": not arquivos and not preparada})
    radai_viewseg.lembrar_modalidade(b, linha.get("modalidade"))
    return True


def registrar_varredura():
    import radai_varrer
    import radai_viewseg
    return radai_varrer.registrar_series_de_pasta(
        USO_DA_VARREDURA, enriquecer=linha_contornada,
        resolver=radai_viewseg.resolver_pasta_do_exame, recusar=motivo_para_nao_abrir)


def serie_do_acervo(bilhete, parar=None):
    import radai_tabela_acervo
    import radai_viewseg
    pasta, uid = radai_tabela_acervo.resolver(bilhete)
    if not pasta:
        return None
    lista, _erro = radai_viewseg.series_contornadas(pasta,sem_contorno=True,parar=parar)
    for s in lista:
        if str(s.get("uid") or u"") != str(uid):
            continue
        s = radai_viewseg.anotar_bilhete(dict(s))
        s["preparada"] = _preparada(pasta, uid)
        s["sem_contorno"] = bool(s.get("sem_contorno")) and not s["preparada"]
        s.pop("pasta", None)
        return s
    return None


def bilhete_da_fila(cartao):
    """Bilhete da série de um cartão da fila, na pasta em que o acervo a guardou."""
    import radai_archive
    import radai_queue_state
    import radai_thumbnail
    uid = next((c.get("uid") for c in radai_queue_state.cards() if c.get("id") == cartao), u"")
    reg = next((r for r in radai_archive.iterar_acervo() if uid and r.get("uid") == uid), None)
    return radai_thumbnail.bilhete(reg.get("pasta"), uid) if reg else u""


def montar(app):
    from fastapi import Request
    from fastapi.responses import HTMLResponse

    @app.get("/contourlab/editor",response_class=HTMLResponse)
    def editor_page():
        return radai_menu.aplicar(_pagina(editor=True),"editor_contornos")

    @app.post("/api/ver/editaveis")
    async def _editaveis(request: Request):
        import radai_tabela_acervo
        from radai_leitura_ativa import executar
        try:
            return await executar(request, radai_tabela_acervo.linhas_editaveis)
        except (OSError, RuntimeError) as e:
            return {"series": [], "sumiram": 0, "erro": str(e)}

    @app.get("/estudo/caso", response_class=HTMLResponse)
    def estudo_de_caso():
        import radai_estudo_ui
        return radai_menu.aplicar(radai_estudo_ui.pagina(), "estudo_caso")

    @app.post("/api/ver/acervo")
    async def archive(request:Request):
        import radai_web,radai_tabela_acervo,radai_thumbnail
        from pathlib import Path
        from radai_leitura_ativa import executar
        try:
            data=await executar(request,radai_tabela_acervo.linhas_editaveis)
        except (OSError, RuntimeError) as e:
            return {"series": [], "sumiram": 0, "erro": str(e)}
        leitor=getattr(app.state,"neuro_native_review",None)
        if leitor and leitor.authorize(request):
            sources=[radai_thumbnail.resolver(row["bilhete"]) for row in data["series"]]
            existing={(Path(folder),uid):row for row,(folder,uid) in zip(data["series"],sources) if folder and uid}
            from radai_historico_leitura import complementar_sem_falhar
            extras, aviso = await complementar_sem_falhar(request,leitor,60,existing)
            data["series"].extend(extras)
            if aviso:
                data["aviso_neuro"] = aviso
        return data

    @app.post("/api/ver/abrir")
    async def _api_abrir(request: Request):
        try:
            c = await request.json() or {}
            b = str((c or {}).get("bilhete") or u"") or bilhete_da_fila(c.get("fila"))
            import radai_web
            from radai_leitura_ativa import executar, bilhete_de_rede
            s = await executar(request,serie_do_acervo, b, rede=bilhete_de_rede(b))
        except Exception as e:
            return {"serie": None, "erro": type(e).__name__}
        if not s:
            return {"serie": None, "erro": u"a série não está mais no acervo"}
        return {"serie": s}

    @app.get("/ver", response_class=HTMLResponse)
    def _tela(comparar: bool = False):
        if comparar:
            from fastapi.responses import RedirectResponse
            return RedirectResponse("/contourlab/editor?comparar=1", status_code=307)
        return editor_page()

    registrar_varredura()

    return app
