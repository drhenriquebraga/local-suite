"""Referência visual adquirida, independente das coordenadas do desenho."""
NIDUS_APARELHO_JS = r"""
var NidusAparelho=(function(){
 'use strict';
 var vistas=[], requisicao=null, oculto=false, exibida=null;
 let largura=1, fator=1, origem=[0,0], mover=false, arrasto=null;
 function enquadrar(){
  const tela=ndEl('nd_aparelho_tela'),w=largura/fator,h=1/fator;
  origem=[Math.max(0,Math.min(largura-w,origem[0])),Math.max(0,Math.min(1-h,origem[1]))];
  tela.setAttribute('viewBox',[...origem,w,h].join(' '));
  tela.style.cursor=mover?(arrasto?'grabbing':'grab'):'default';
 }
 function ferramenta(key,x,y){
  const tela=ndEl('nd_aparelho_tela');
  if(!exibida)return;
  if(key==='pan'||key==='pointer'){mover=key==='pan';enquadrar();return}
  if(key==='fit'){fator=1;origem=[0,0];enquadrar();return}
  const matriz=tela.getScreenCTM();if(!matriz)return;
  const centro=new DOMPoint(x,y).matrixTransform(matriz.inverse()),anterior=fator;
  fator=Math.max(1,Math.min(8,fator*(key==='zoomIn'?1.25:.8)));
  origem=[centro.x-(centro.x-origem[0])*anterior/fator,centro.y-(centro.y-origem[1])*anterior/fator];enquadrar();
 }
 window.addEventListener('DOMContentLoaded',()=>{
  const tela=ndEl('nd_aparelho_tela');if(!tela)return;
  tela.style.touchAction='none';
  tela.addEventListener('wheel',e=>{if(!e.ctrlKey||!exibida)return;e.preventDefault();ferramenta(e.deltaY<0?'zoomIn':'zoomOut',e.clientX,e.clientY)},{passive:false});
  tela.addEventListener('pointerdown',e=>{
   if(!exibida||!(e.button===1||e.button===0&&(mover||e.shiftKey)))return;
   const m=tela.getScreenCTM();if(!m)return;e.preventDefault();
   arrasto={id:e.pointerId,x:e.clientX,y:e.clientY,origem:origem.slice(),inversa:m.inverse()};tela.setPointerCapture(e.pointerId);enquadrar();
  });
  tela.addEventListener('pointermove',e=>{
   if(!arrasto||e.pointerId!==arrasto.id)return;
   const delta=new DOMPoint(e.clientX-arrasto.x,e.clientY-arrasto.y,0,0).matrixTransform(arrasto.inversa);
   origem=[arrasto.origem[0]-delta.x,arrasto.origem[1]-delta.y];enquadrar();
  });
  tela.addEventListener('lostpointercapture',()=>{arrasto=null;enquadrar()});
 });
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
  largura=vista.proporcao;fator=1;origem=[0,0];arrasto=null;mover=false;enquadrar();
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
 return {ferramenta:ferramenta,cursor:()=>mover?'pan':'pointer',disponivel:()=>!!exibida,limpar:limpar,descobrir:descobrir,atualizar:atualizar,alternar:function(visivel){
  oculto=!visivel;atualizar();
 },ampliar:function(){
  var p=ndEl('nd_aparelho');
  if(document.fullscreenElement===p)document.exitFullscreen().catch(function(){});
  else if(p.requestFullscreen)p.requestFullscreen().catch(function(){});
 }};
})();
"""
