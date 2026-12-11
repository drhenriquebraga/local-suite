"""Referência visual adquirida, independente das coordenadas do desenho."""
NIDUS_APARELHO_JS = r"""
var NidusAparelho=(function(){
 'use strict';
 var vistas=[], requisicao=null, oculto=false, exibida=null;
 function esconder(){
  var painel=ndEl('nd_aparelho');
  if(!painel)return;
  if(document.fullscreenElement===painel)document.exitFullscreen().catch(function(){});
  painel.hidden=true;
  ndEl('nd_aparelho_img').removeAttribute('href');
  exibida=null;
 }
 function atualizar(){
  var painel=ndEl('nd_aparelho'),abrir=ndEl('nd_aparelho_abrir');
  if(!painel||!abrir)return;
  var angulo=ND.ver||{}, vista=null;
  if(ndDisponivel() && !ND.projetando && !ND.previa && ND.modo==='mip' && !ND.laje &&
     (!ND.caixa||ndCaixaCheia(ND.caixa)) && ND.principal===null){
   vista=vistas.find(function(v){return v.lao===angulo.lao&&v.cra===angulo.cra});
  }
  abrir.hidden=!vista||!oculto;
  if(!vista||oculto){if(exibida)esconder();return}
  if(exibida===vista)return;
  exibida=vista;
  var svg=ndEl('nd_aparelho_tela'),img=ndEl('nd_aparelho_img');
  svg.setAttribute('viewBox','0 0 '+vista.proporcao+' 1');
  img.setAttribute('width',String(vista.proporcao));
  img.setAttribute('height','1');
  img.setAttribute('href','data:image/png;base64,'+vista.png);
  var nome=ND_INCIDENCIAS.find(function(i){return i[1]===vista.lao&&i[2]===vista.cra});
  ndTexto(ndEl('nd_aparelho_angulo'),nome?nome[0]:'');
  painel.hidden=false;
 }
 function limpar(){
  if(requisicao)requisicao.abort();
  requisicao=null;vistas=[];oculto=false;esconder();atualizar();
 }
 async function descobrir(serie, carga){
  if(!serie||!serie.bilhete||ND.modalidade!=='MR')return;
  var ctl=new AbortController();requisicao=ctl;
  var origem=serie.origem||'pasta',itens=((ND.aparelhoSeries||{})[origem]||{})[serie.bilhete]||[];
  try{
   var r=await fetch('/api/nidus/projecoes-aparelho',{method:'POST',signal:ctl.signal,cache:'no-store',
    headers:{'Content-Type':'application/json'},body:JSON.stringify({ancora:{bilhete:serie.bilhete,origem:origem},
     itens:itens.map(function(b){return {bilhete:b,origem:origem}})})});
   if(!r.ok)return;
   var d=await r.json();
   if(ctl.signal.aborted||carga!==ND.carga||serie.bilhete!==ND.b)return;
   vistas=Array.isArray(d.vistas)?d.vistas:[];atualizar();
  }catch(e){/* A referência opcional pode faltar. A reconstrução usa o volume aberto. */}
 }
 return {limpar:limpar,descobrir:descobrir,atualizar:atualizar,alternar:function(visivel){
  oculto=!visivel;atualizar();
 },ampliar:function(){
  var p=ndEl('nd_aparelho');
  if(document.fullscreenElement===p)document.exitFullscreen().catch(function(){});
  else if(p.requestFullscreen)p.requestFullscreen().catch(function(){});
 }};
})();
"""
