"""Visor local das superfícies do editor. A câmera opera em coordenadas LPS."""
import json

from radai_recon3d_gl import JS as RECON_GL, JS_LUZ
from radai_projection import INCIDENCIAS, JS_CONVENCAO


CSS = r'''
.rce-explode{display:grid;grid-template-columns:1fr auto;align-items:center;gap:5px;padding:8px 0;border-block:1px solid #375067}
.rce-explode output{grid-area:1/2;text-align:right}
.rce-explode input{grid-column:1/-1;min-width:0;width:100%;accent-color:#68cacf}
.rce-explode button{grid-column:1/-1}
.rce-camera{display:grid;align-content:start;gap:7px;min-width:0;min-height:0;max-height:100%;overflow:auto;
 padding:8px;box-sizing:border-box;font-size:12px;color:var(--text,#dce8fa);background:var(--panel,#0d1626);font-variant-numeric:tabular-nums}
.rce-camera>*{min-width:0}.rce-camera .rce-cam-row{display:flex;gap:3px;align-items:center}
.rce-camera .rce-cam-row>b{flex:1;letter-spacing:.02em}.rce-camera output{color:#9fb8d5}
.rce-dialog .rce-camera button.rce-button{padding:3px;min-height:27px;flex:1;min-width:0;display:grid;place-items:center;font-size:12px}
.rce-camera button svg{width:17px;height:17px}.rce-dialog .rce-camera button[aria-pressed=true]{
 background:#16362f;border-color:#2f7d67;color:#a6f3d5}
.rce-dialog .rce-camera button:focus-visible{outline:2px solid var(--accent,#4da3ff);outline-offset:1px}
.rce-camera .rce-cam-angle{display:grid;grid-template-columns:25px minmax(0,1fr) 25px 53px;align-items:center;gap:4px;font-size:11px;color:#9fb8d5}
.rce-camera .rce-cam-angle output{text-align:right;color:#dce8fa}
.rce-dialog .rce-camera input[type=range]{margin:0;width:100%;min-width:0;accent-color:var(--accent,#4da3ff)}
.rce-dialog .rce-camera select{margin:0;padding:4px;min-width:0;font-size:12px}
.rce-camera .rce-rec-title{border-top:1px solid #2b3c56;padding-top:8px}
.rce-camera .rce-rec-title[data-recording=true] output{color:#ff929c;font-weight:600}
.rce-dialog .rce-camera label.rce-cam-consent{display:flex;gap:6px;align-items:start;line-height:1.4;margin:0;font-size:11px;color:inherit}
.rce-dialog .rce-camera input[type=checkbox]{width:15px;height:15px;margin:1px 0 0;flex:none;accent-color:#4da3ff}
.rce-camera details{font-size:11px;color:#e5bf78}.rce-camera summary{cursor:pointer}.rce-camera details div{color:#bdcede;margin-top:4px}
.rce-camera .rce-cam-style button.rce-button{font-size:12px;padding:5px 3px}
.rce-camera [role=status]{font-size:11px;color:#9fb8d5}.rce-camera [role=status]:empty{display:none}
.rce-dialog .rce-camera button.rce-rec[aria-pressed=true]{background:#5a2031;color:#ffd2d5;border-color:#d57c89}
'''

_JS = r'''
(function(){'use strict';if(window.RadaiContourScene)return;
__CONVENCAO__
const projections=__INCIDENCIAS__, scenes=new WeakMap();
const home=[-23,30],views={ant:[0,0],post:[180,0],esq:[90,0],dir:[-90,0],sup:[180,90],inf:[0,-90],inicial:home};
const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
// GUARDA: sem {luz:'estudo'} nada pode mudar para quem já usa a cena. Com ela, a cena usa a luz do Estudo de caso; onState recebe {luz,sombra,oclusao} a cada troca, e luz
// vale 'estudo', 'simples' (sem WebGL 2, por software ou depois de perder o contexto) ou 'sem' (não há mais 3D).
function create(canvas,{luz,onState}={}){
 const attributes={alpha:false,antialias:true,preserveDrawingBuffer:false};
 const gl=(luz==='estudo'&&canvas.getContext('webgl2',attributes))||canvas.getContext('webgl',attributes);
 if(!gl)throw Error('WEBGL_UNAVAILABLE');
 const model={};
 function prepare(){
  if(r3gPrograma(model,gl))throw Error('WEBGL_UNAVAILABLE');
  if(gl.fenceSync)model.u32=true;
  gl.useProgram(model.prog);
  gl.enableVertexAttribArray(model.loc.aPos);gl.enableVertexAttribArray(model.loc.aNrm);
  r3gCorte(model,null);
 }
 prepare();
 let light=gl.fenceSync&&!r3lSoftware(gl)?r3lLuz(model):null;
 const TURN_MS=2000;
 let shadow=false,occlusion=true,border=false,chosen=null,moving=false,settling=0,lost=0,waiting=0,turning=0;
 let samples=null,doubt=false,measuring=false;
 let separation=0,style='volumes';
 // 'volumes' desenha as superfícies; 'contornos', só a borda de cada estrutura vista desta câmera.
 function present(value){style=value==='contornos'?'contornos':'volumes';draw();}
 function explode(amount){separation=clamp(Number(amount)||0,0,1);moved();draw();}
 const buffers=new Map(),alphas=new Map(),link={canvas,panel:null},events=new AbortController();
 let uploads=0,count=0,target=[0,0,0],extent=100,midpoint=target,diameter=extent,session=null;
 let [lao,cra]=home,zoom=1,pan=[0,0],mode='orbit',drag=null,disposed=false;
 function render(item,alpha){
  r3gCamera(model,item.mvp,item.normal);
  r3gLiso(model,item.lines);
  r3gUmEm(model,item.object,alpha);
 }
 const HALO=[4,6,11];
 function outline(item,alpha,ratio){
  if(!item.lines&&r3gContorno(model,item.object,item.mvp,alpha,1.7*ratio,item.low,item.high))return;
  gl.disable(gl.DEPTH_TEST);gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
  render(item,alpha);gl.disable(gl.BLEND);
 }
 function state(){return {luz:light?'estudo':lost>1?'sem':'simples',sombra:!!light&&shadow,oclusao:!!light&&occlusion};}
 function shown(id){
  const alpha=alphas.get(id)??1;
  return !buffers.get(chosen?.id)?.count?alpha:id===chosen.id?1:Math.min(alpha*.75,chosen.recuo);
 }
 function moved(){
  if(!light)return;
  moving=true;clearTimeout(settling);if(!drag)settling=setTimeout(still,160);
 }
 function still(){clearTimeout(settling);if(moving){moving=false;if(shadow||occlusion)draw();}}
 function remeasure(){samples=[];doubt=false;}
 function renew(){
  if(!light)return;
  remeasure();if(!occlusion){occlusion=true;onState?.(state());}
 }
 // GUARDA: mede só quadro parado e visível, da ordem de desenho até a placa acabar. Passou de 50 ms na mediana de
 // cinco, e de novo 1,5 s depois, cai a sombra; se continuar, a oclusão. A repetição evita que outro programa, usando a
 // placa por um instante, tire a luz. A oclusão volta a ser tentada em cena, tamanho ou modo novo.
 function measure(start){
  if(!samples||measuring||moving||document.hidden||!(shadow||occlusion))return;
  const sync=gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE,0);gl.flush();measuring=true;
  function poll(){
   if(disposed||!light){measuring=false;return;}
   if(gl.clientWaitSync(sync,0,0)===gl.TIMEOUT_EXPIRED){setTimeout(poll,2);return;}
   gl.deleteSync(sync);measuring=false;
   if(!samples||moving||document.hidden)return;
   samples.push(performance.now()-start);
   const slow=samples.filter(ms=>ms>50).length;
   if(slow<3&&samples.length-slow<3){requestAnimationFrame(draw);return;}
   if(slow<3){samples=null;return;}
   if(!doubt){doubt=true;samples=[];setTimeout(draw,1500);return;}
   if(shadow)shadow=false;else occlusion=false;
   remeasure();onState?.(state());draw();
  }
  setTimeout(poll,0);
 }
 // A linha fica sempre à vista: atrás de uma superfície ela sai tracejada.
 function stroke(item,ratio){
  const flat=style==='contornos',color=item.object.cor;
  gl.disable(gl.BLEND);gl.disable(gl.CULL_FACE);gl.depthMask(false);gl.disable(gl.DEPTH_TEST);
  if(luz==='estudo'&&item.alpha<1){gl.enable(gl.BLEND);gl.blendColor(0,0,0,item.alpha);gl.blendFunc(gl.CONSTANT_ALPHA,gl.ONE_MINUS_CONSTANT_ALPHA);}
  if(!flat){
   r3gLinha(model,item.points,item.mvp,1.6*ratio,color.map(v=>v*.8),5);
   gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);
  }
  r3gLinha(model,item.points,item.mvp,(flat?5:6)*ratio,HALO);
  r3gLinha(model,item.points,item.mvp,(flat?2.6:3.4)*ratio,color);
  gl.depthFunc(gl.LESS);gl.depthMask(true);gl.disable(gl.BLEND);
 }
 function draw(){
  if(disposed||waiting||lost>1)return false;
  const start=performance.now();
  link.panel?.sync({lao,cra,zoom,mode,count,style});
  const rect=canvas.getBoundingClientRect(),ratio=Math.min(2,window.devicePixelRatio||1);
  if(!rect.width||!rect.height)return false;
  const w=Math.max(1,Math.round(rect.width*ratio)),h=Math.max(1,Math.round(rect.height*ratio));
  if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;renew();}
  gl.viewport(0,0,w,h);gl.clearColor(.015,.025,.045,1);gl.enable(gl.DEPTH_TEST);
  gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  if(!count)return false;
  const axes=radaiIncidencia(lao,cra),M=[...axes.r,...axes.u,...axes.d];
  const size=extent*(1+separation*.85),k=1.7*zoom*Math.min(w,h)/size;
  gl.useProgram(model.prog);
  const lit=!!light&&style==='volumes',solid=[],transparent=[],strokes=[],rings=[];
  const found=chosen&&style==='volumes'&&buffers.get(chosen.id),mark=found?.count&&!found.points&&!found.lines?found:null;
  for(const [id,item] of buffers){
   const alpha=shown(id);
   if(!item.count||alpha===0)continue;
   // Deslocamento rígido só na câmera, em milímetros LPS. Nunca modifica as máscaras.
   const delta=item.object.centro.map((x,j)=>x-midpoint[j]);
   const norm=Math.hypot(...delta);
   const offset=delta.map((v,j)=>separation*(norm>.01?v/norm:item.direction[j])*(diameter*.27+norm*.55));
   item.mvp=r3gOrto(M,target.map((v,j)=>v-offset[j]),k/w,k/h,2*pan[0]/rect.width,-2*pan[1]/rect.height,.7/size);
   item.normal=r3gNrmDe(M);item.offset=offset;item.alpha=alpha;
   if(item.points){strokes.push(item);continue;}
   if(style==='contornos'){outline(item,alpha,ratio);continue;}
   if(lit&&item.lines){rings.push(item);continue;}
   if(alpha===1){if(lit)solid.push(item);else render(item,1);continue;}
   const z=axes.d.reduce((s,d,j)=>s+d*(item.object.centro[j]+offset[j]),0);
   transparent.push({item,alpha,z});
  }
  transparent.sort((a,b)=>a.z-b.z);
  if(lit){
   light.desenhar({w,h,k,size,eixos:axes,centro:midpoint,normal:r3gNrmDe(M),solidas:solid,transparentes:transparent.map(t=>t.item),
    sombra:shadow,oclusao:occlusion&&!moving,borda:border,escolhida:mark,orla:2.1*ratio});
   gl.useProgram(model.prog);
   // GUARDA: contorno sem malha não tem triângulo para a luz; sai no desenho comum, por cima das transparentes.
   gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
   for(const item of rings)render(item,item.alpha);
   gl.disable(gl.BLEND);
  }else if(transparent.length){
   gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.depthMask(false);
   for(const {item,alpha} of transparent){
    if(item.lines){render(item,alpha);continue;}
    gl.enable(gl.CULL_FACE);gl.cullFace(gl.FRONT);render(item,alpha);
    gl.cullFace(gl.BACK);render(item,alpha);gl.disable(gl.CULL_FACE);
   }
   gl.depthMask(true);gl.disable(gl.BLEND);
  }
  for(const item of strokes)stroke(item,ratio);
  if(mark&&!lit){
   const {object}=mark,color=object.cor;
   object.cor=[255,226,150];r3gContorno(model,object,mark.mvp,.95,2.1*ratio,mark.low,mark.high);object.cor=color;
  }
  // GUARDA: ler o canvas durante o desenho, antes de o compositor limpar o WebGL.
  link.panel?.frame();
  if(light)measure(start);
  return true;
 }
 // Atenua variações de iluminação da grade da TC. Mantém posições e índices originais.
 function lightingNormals(pos,idx){
  const normals=r3gNormais(pos,idx);
  if(idx.length<3600)return normals;
  const accum=new Float32Array(normals.length);
  for(let pass=0;pass<2;pass++){
   accum.fill(0);
   for(let i=0;i<idx.length;i++){
    const a=3*idx[i],b=3*idx[i%3===2?i-2:i+1];
    const dot=normals[a]*normals[b]+normals[a+1]*normals[b+1]+normals[a+2]*normals[b+2];
    if(dot<.6)continue;
    for(let j=0;j<3;j++){
     accum[a+j]+=normals[b+j];accum[b+j]+=normals[a+j];
    }
   }
   for(let i=0;i<normals.length;i+=3){
    const x=accum[i]+3*normals[i],y=accum[i+1]+3*normals[i+1],z=accum[i+2]+3*normals[i+2];
    const l=Math.hypot(x,y,z)||1;
    normals[i]=x/l;normals[i+1]=y/l;normals[i+2]=z/l;
   }
  }
  return normals;
 }
 function bounds(points){
  const low=[Infinity,Infinity,Infinity],high=[-Infinity,-Infinity,-Infinity];
  for(const p of points)for(let j=0;j<3;j++){low[j]=Math.min(low[j],p[j]);high[j]=Math.max(high[j],p[j]);}
  return {low,high};
 }
 function curve(m){
  const {low,high}=bounds(m.points),points=new Float32Array(m.points.length*3);
  m.points.forEach((p,i)=>points.set(p,3*i));
  return {points,count:m.points.length,revision:m.geometry_revision,low,high,direction:[0,-1,0],
   object:{centro:low.map((v,j)=>(v+high[j])/2),cor:m.color}};
 }
 // GUARDA: a cópia em vetores fica na memória; é dela que o toque lê e que a cena se refaz ao perder o contexto.
 function send(shape,centro,color){
  const {pos,idx,lines}=shape,object=r3gSubirEm(model,{pos,idx,nrm:lines?new Float32Array(pos.length):lightingNormals(pos,idx),
    centro,linhas:lines,T:idx.length/3,nv:pos.length/3},color);
  if(light&&!lines)light.preparar(object);
  return object;
 }
 function release(object){if(object?.vao)gl.deleteVertexArray(object.vao);r3gSoltarObj(model,object);}
 function upload(m){
  const vertices=m.vertices||[],faces=m.faces||[],rings=m.lines||[];
  const lines=rings.reduce((n,r)=>n+r.length,0);
  const low=[Infinity,Infinity,Infinity],high=[-Infinity,-Infinity,-Infinity];
  const pos=m.pos||new Float32Array(3*(lines||vertices.length)),idx=m.idx||new Uint32Array(lines?2*lines:faces.length*3);
  function write(p,i){pos.set(p,i*3);for(let j=0;j<3;j++){low[j]=Math.min(low[j],p[j]);high[j]=Math.max(high[j],p[j]);}}
  if(m.pos){
   for(let i=0;i<pos.length;i+=3)for(let j=0;j<3;j++){const x=pos[i+j];if(x<low[j])low[j]=x;if(x>high[j])high[j]=x;}
  }else if(lines){
   let i=0;for(const ring of rings){const start=i;for(const p of ring){
    write(p,i);idx[2*i]=i;idx[2*i+1]=(i+1-start<ring.length?i+1:start);i++;
   }}
  }else{
   vertices.forEach(write);faces.forEach((f,i)=>idx.set(f,i*3));
  }
  const centro=low.map((v,j)=>(v+high[j])/2);
  const shape={pos,idx,lines:!!lines},object=send(shape,centro,m.color);
  uploads++;
  const phase=(Number(m.roi)||0)*2.399963;
  return {object,lines:!!lines,count:object.n,revision:m.geometry_revision,low,high,direction:[Math.cos(phase),Math.sin(phase),0],shape};
 }
 function clearBuffers(){buffers.forEach(item=>release(item.object));chosen=null;buffers.clear();alphas.clear();count=0;}
 function update(next){
  if(disposed)return;
  const meshes=next.meshes||[],curves=(next.curves||[]).filter(c=>c.points?.length>1);
  const total=meshes.reduce((sum,m)=>sum+(m.idx?m.idx.length/3:(m.faces||[]).length)+(m.lines||[]).reduce((n,r)=>n+r.length,0),0);
  if(total>3000000)throw Error('RESOURCE_LIMIT');
  if(session!==null&&session!==next.session){
   halt();link.panel?.reset();clearBuffers();[lao,cra]=home;zoom=1;pan=[0,0];mode='orbit';
  }
  session=next.session;
  const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity],ids=new Set();
  for(const m of [...meshes,...curves]){
   const id=String(m.roi);ids.add(id);
   let item=buffers.get(id);
   if(!item||item.revision!==m.geometry_revision){
    if(item)release(item.object);
    item=m.points?curve(m):upload(m);buffers.set(id,item);
   }
   item.object.cor=m.color;
   for(let j=0;j<3;j++){lo[j]=Math.min(lo[j],item.low[j]);hi[j]=Math.max(hi[j],item.high[j]);}
  }
  for(const [id,item] of buffers)if(!ids.has(id)){release(item.object);buffers.delete(id);}
  if(total){
   diameter=Math.max(1,Math.hypot(hi[0]-lo[0],hi[1]-lo[1],hi[2]-lo[2]));
   midpoint=lo.map((x,j)=>(x+hi[j])/2);
   if(!count||diameter>extent*1.15){target=midpoint;extent=diameter;pan=[0,0];}
  }else link.panel?.cancel();
  renew();count=total;draw();
 }
 function opacity(id,alpha){
  if(disposed||!Number.isFinite(alpha))return;
  id=String(id);alpha=clamp(alpha,0,1);
  if((alphas.get(id)??1)===alpha)return;
  if(alpha===1)alphas.delete(id);else alphas.set(id,alpha);
  if(buffers.has(id))draw();
 }
 // GUARDA: conta como movimento: a barra chama isto a cada passo, e enquadrar(), que fecha a troca de modo, desenha inteiro.
 function opacities(map,{borda=false}={}){
  for(const [id,alpha] of Object.entries(map))if(Number.isFinite(alpha))alphas.set(id,clamp(alpha,0,1));
  border=!!borda;remeasure();moved();draw();
 }
 // GUARDA: devolve false quando a estrutura não está no 3D; nesse caso nada recua, senão a tela inteira se apagaria.
 function highlight(id,recuo=.16){
  chosen=id==null?null:{id:String(id),recuo};draw();
  return !chosen||!!buffers.get(chosen.id)?.count;
 }
 function shade(on){
  if(!light)return;
  shadow=!!on&&light.temSombra();remeasure();onState?.(state());draw();
 }
 // GUARDA: `rois` é {chave: {roi, color}}; a chave é o nome da estrutura ou, para separar nomes repetidos, 'camada:rotulo'.
 function load(buffer,{session:owner,rois={},meshes=[],curves=[]}={}){
  let info,items;
  try{
   const head=new DataView(buffer),size=head.getUint32(4,true),start=8+size;
   info=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,8,size)));
   if(head.getUint32(0,true)!==0x314d534c||info.formato!==1)throw 0;
   const points=info.itens.reduce((n,i)=>Math.max(n,i.v0+i.nv),0);
   // GUARDA: o JSON tem tamanho qualquer, e vetor de 4 bytes só abre em endereço múltiplo de 4; por isso a cópia.
   const cut=(Kind,at,n)=>{
    const part=new Kind(buffer.slice(start+12*at,start+12*(at+n)));
    if(!(at>=0&&n>0&&part.length===3*n))throw 0;
    return part;
   };
   items=info.itens.map(i=>{
    const roi=rois[i.camada+':'+i.rotulo]||rois[i.nome]||{},pos=cut(Float32Array,i.v0,i.nv),idx=cut(Uint32Array,points+i.t0,i.nt);
    if(!idx.every(k=>k<i.nv))throw 0;
    return {roi:roi.roi??i.nome,color:roi.color||[170,170,170],geometry_revision:info.conjunto,pos,idx};
   });
  }catch(_){throw Error('BAD_MESHES');}
  const all=[...items,...meshes];
  if(new Set([...all,...curves].map(m=>String(m.roi))).size<all.length+curves.length)throw Error('REPEATED_ROI');
  update({session:owner,curves,meshes:all});
  return info;
 }
 function frame({lao:a=lao,cra:b=cra,foco=[]}={}){
  halt();lao=a;cra=b;clearTimeout(settling);moving=false;renew();
  const {r,u}=radaiIncidencia(lao,cra),lists=[foco.map(String),...[1,0].map(least=>[...buffers.keys()].filter(id=>{
   const alpha=alphas.get(id)??1;return least?alpha===1:alpha>0;}))];
  const items=lists.map(ids=>ids.map(id=>buffers.get(id)).filter(item=>item?.count)).find(found=>found.length);
  if(!items){draw();return;}
  const low=[0,1,2].map(j=>Math.min(...items.map(i=>i.low[j]))),high=[0,1,2].map(j=>Math.max(...items.map(i=>i.high[j])));
  const rect=canvas.getBoundingClientRect(),side=Math.min(rect.width,rect.height);
  const span=v=>v.reduce((s,x,j)=>s+Math.abs(x)*(high[j]-low[j]),0);
  // GUARDA: 1,7 é a escala de draw(); mudou lá, muda aqui. O enquadramento deixa 6% de folga.
  extent=diameter;zoom=clamp(1.88/1.7*extent/side*Math.min(rect.width/span(r),rect.height/span(u)),.2,25);
  target=low.map((v,j)=>(v+high[j])/2);pan=[0,0];draw();
 }
 // Estrutura mais à frente sob o cursor e o ponto tocado, em milímetros do paciente, mesmo com a vista separada.
 function pick(x,y,least=0){
  const rect=canvas.getBoundingClientRect(),u=2*(x-rect.left)/rect.width-1,v=1-2*(y-rect.top)/rect.height;
  let best=null;
  for(const [id,item] of buffers){
   const alpha=shown(id);
   if(!item.shape||item.lines||!item.mvp||alpha===0||alpha<least)continue;
   const {pos,idx}=item.shape,m=item.mvp,n=pos.length/3,X=new Float32Array(n),Y=new Float32Array(n);
   for(let i=0;i<n;i++){
    const a=pos[3*i],b=pos[3*i+1],c=pos[3*i+2];
    X[i]=m[0]*a+m[4]*b+m[8]*c+m[12]-u;Y[i]=m[1]*a+m[5]*b+m[9]*c+m[13]-v;
   }
   for(let i=0;i<idx.length;i+=3){
    const a=idx[i],b=idx[i+1],c=idx[i+2];
    const wa=X[b]*Y[c]-X[c]*Y[b],wb=X[c]*Y[a]-X[a]*Y[c],wc=X[a]*Y[b]-X[b]*Y[a];
    if((wa<0||wb<0||wc<0)&&(wa>0||wb>0||wc>0))continue;
    const sum=wa+wb+wc;if(!sum)continue;
    const point=[0,1,2].map(j=>(wa*pos[3*a+j]+wb*pos[3*b+j]+wc*pos[3*c+j])/sum);
    const depth=m[2]*point[0]+m[6]*point[1]+m[10]*point[2]+m[14];
    if(!best||depth<best.depth)best={id,point,depth};
   }
  }
  return best;
 }
 function center(p){halt();target=p.slice();pan=[0,0];draw();}
 function recenter(){center(midpoint);}
 function fit(){halt();zoom=1;extent=diameter;recenter();}
 function halt(){cancelAnimationFrame(turning);turning=0;}
 // Gira pelo caminho mais curto, acelerando e freando; as barras de rotação acompanham a cada quadro.
 function turn(a,b,{home=false,now=false}={}){
  if(!Number.isFinite(a)||!Number.isFinite(b))return;
  halt();b=clamp(b,-90,90);
  if(home){zoom*=diameter/extent;extent=diameter;}
  const from={lao,cra,pan,zoom,target},by=((a-lao+180)%360+360)%360-180,start=performance.now();
  function step(time){
   const t=now?1:clamp((time-start)/TURN_MS,0,1),k=t<.5?4*t*t*t:1-(2-2*t)**3/2;
   lao=t<1?((from.lao+by*k+180)%360+360)%360-180:a;cra=from.cra+(b-from.cra)*k;pan=from.pan.map(v=>v*(1-k));
   if(home){zoom=from.zoom**(1-k);target=from.target.map((v,j)=>v+(midpoint[j]-v)*k);}
   turning=t<1?requestAnimationFrame(step):0;moved();draw();
  }
  now=now||!count||matchMedia('(prefers-reduced-motion: reduce)').matches;step(start);
 }
 function view(name,now=false){if(Object.hasOwn(views,name))turn(...views[name],{home:name==='inicial',now});}
 function angles(a,b){
  halt();if(!Number.isFinite(a)||!Number.isFinite(b))return;
  lao=clamp(a,-180,180);cra=clamp(b,-90,90);moved();draw();
 }
 function magnify(factor){halt();if(Number.isFinite(factor)&&factor>0){zoom=clamp(zoom*factor,.2,25);moved();draw();}}
 function interaction(value){mode=value==='pan'?'pan':'orbit';canvas.style.cursor=mode==='pan'?'move':'grab';draw();}
 function down(e){
  if(drag||e.button>2)return;
  halt();e.preventDefault();drag={x:e.clientX,y:e.clientY,pan,lao,cra,id:e.pointerId,move:e.shiftKey||e.button!==0||mode==='pan'};
  link.dragged=false;
  try{canvas.setPointerCapture(e.pointerId);}catch(_){}
 }
 function move(e){
  if(!drag||e.pointerId!==drag.id)return;
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
  if(Math.hypot(dx,dy)>3)link.dragged=true;
  if(drag.move){pan=[drag.pan[0]+dx,drag.pan[1]+dy];moved();draw();}
  else angles(((drag.lao-dx*.45+180)%360+360)%360-180,drag.cra+dy*.45);
 }
 function up(e){
  if(!drag||e.pointerId!==drag.id)return;
  drag=null;try{canvas.releasePointerCapture(e.pointerId);}catch(_){}
  still();
 }
 function wheel(e){e.preventDefault();magnify(e.deltaY<0?1.12:1/1.12);}
 function dispose(){
  if(disposed)return;
  halt();disposed=true;link.panel?.dispose();events.abort();clearTimeout(settling);clearTimeout(waiting);if(drag)up({pointerId:drag.id});
  canvas.style.cursor=oldCursor;clearBuffers();r3gSoltarBorda(model);light?.soltar();gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  gl.useProgram(null);gl.deleteProgram(model.prog);scenes.delete(api);
 }
 const oldCursor=canvas.style.cursor;canvas.style.cursor='grab';
 for(const [type,fn] of Object.entries({pointerdown:down,pointermove:move,pointerup:up,pointercancel:up,lostpointercapture:up,wheel})){
  canvas.addEventListener(type,fn,{signal:events.signal,passive:false});
 }
 // GUARDA: a cena perdida volta uma vez só, no desenho simples; refazer sem limite prende a tela numa placa que cai.
 function gone(){
  clearTimeout(waiting);waiting=0;lost=2;light=null;onState?.(state());
 }
 function lose(e){
  e.preventDefault();light=null;
  if(++lost>1){gone();return;}
  waiting=setTimeout(gone,5000);
 }
 function rebuild(){
  if(lost>1||disposed)return;
  clearTimeout(waiting);waiting=0;
  try{
   model.borda=undefined;model.fita=null;prepare();
   buffers.forEach(item=>{if(item.shape)item.object=send(item.shape,item.object.centro,item.object.cor);});
  }catch(_){gone();return;}
  onState?.(state());draw();
 }
 if(luz==='estudo'){
  canvas.addEventListener('webglcontextlost',lose,{signal:events.signal});
  canvas.addEventListener('webglcontextrestored',rebuild,{signal:events.signal});
 }
 const api={update,draw,explode,present,pick,center,recenter,fit,view,turn,angles,magnify,interaction,opacity,dispose,
  malhas:load,opacidades:opacities,realce:highlight,sombra:shade,enquadrar:frame,get estado(){return state();},
  get style(){return style;},get session(){return session;},get triangles(){return count;},get uploads(){return uploads;}};
 scenes.set(api,link);
 return api;
}

function el(parent,tag,cls,text){
 const n=document.createElement(tag);
 if(cls)n.className=cls;
 if(text)n.textContent=text;
 parent.append(n);return n;
}
function btn(parent,label,select){
 const b=el(parent,'button','rce-button');b.type='button';b.title=label;b.setAttribute('aria-label',label);b.onclick=select;return b;
}
function phrase(pt){return window.radaiFrase?.(pt)||pt;}
function angleText(v,pos,neg){return (v<0?neg:pos)+' '+Math.abs(v)+'°';}
function controls(host,viewer,lang,options={}){
 const link=scenes.get(viewer),canvas=link.canvas,tools=window.RadaiDicomToolbar;
 link.panel?.dispose();
 const root=el(host,'div','rce-camera'),events=new AbortController(),signal=events.signal;
 const styles={},shown=el(root,'div','rce-cam-row rce-cam-style');
 shown.setAttribute('role','group');shown.setAttribute('aria-label',phrase('Apresentação'));
 for(const [key,label] of [['volumes','Volumes'],['contornos','Contornos']]){
  const b=btn(shown,phrase(label),()=>viewer.present(key));b.textContent=phrase(label);b.dataset.style=key;styles[key]=b;
 }
 const heading=el(root,'div','rce-cam-row');
 el(heading,'b','',phrase('Rotação 3D'));
 const zoom=el(heading,'output');zoom.dir='ltr';
 const actions=el(root,'div','rce-cam-row'),buttons={},viewButtons={};
 const icon=path=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+path+'</svg>';
 const commands=[
  ['orbit','arraste para girar',()=>viewer.interaction('orbit'),icon('<circle cx="12" cy="12" r="7"/><ellipse cx="12" cy="12" rx="11" ry="4" transform="rotate(-26 12 12)"/>')],
  ['pan','mover',()=>viewer.interaction('pan')],
  ['zoomOut','afastar',()=>viewer.magnify(.8)],
  ['zoomIn','aproximar',()=>viewer.magnify(1.25)],
  ['fit','Ajustar à tela',viewer.fit],
  ['inicial','voltar ao início',()=>viewer.view('inicial'),icon('<path d="M4 10a8 8 0 1 1 1.7 7M4 4v6h6"/>')]
 ].map(([key,label,select,svg])=>({key,label:phrase(label),select,icon:svg||tools.icon(key)}));
 for(const c of commands){
  const b=btn(actions,c.label,c.select);b.innerHTML=c.icon;b.dataset.camera=c.key;buttons[c.key]=b;
 }
 const row=el(root,'div','rce-cam-row');row.dir='ltr';row.setAttribute('role','group');row.setAttribute('aria-label',phrase('vistas'));
 const portuguese=(lang||document.documentElement.lang||'pt-BR').startsWith('pt');
 for(const [k,label,letter] of [['ant','anterior','A'],['post','posterior','P'],['esq','esquerda do paciente',portuguese?'E':'L'],
   ['dir','direita do paciente',portuguese?'D':'R'],['sup','superior','S'],['inf','inferior','I']]){
  const b=btn(row,phrase(label),()=>viewer.view(k));b.textContent=letter;b.dataset.view=k;viewButtons[k]=b;
 }
 function slider(neg,pos,limit){
  const line=el(root,'div','rce-cam-angle');line.dir='ltr';el(line,'span','',neg);
  const s=el(line,'input');s.type='range';s.min=-limit;s.max=limit;s.step=1;s.setAttribute('aria-label',neg+' / '+pos);
  el(line,'span','',pos);const val=el(line,'output');
  s.oninput=()=>viewer.angles(+a.input.value,+b.input.value);
  return {input:s,set(v){s.value=v;val.textContent=angleText(v,pos,neg);s.setAttribute('aria-valuetext',val.textContent);}};
 }
 const a=slider('RAO','LAO',180),b=slider('CAU','CRA',90),preset=el(root,'select');
 preset.setAttribute('aria-label',phrase('incidência'));
 const prompt=el(preset,'option','',phrase('incidência'));prompt.value='';prompt.disabled=true;
 for(const [i,[name,x,y]] of projections.entries()){
  const value=x?angleText(x,'LAO','RAO'):y?angleText(y,'CRA','CAU'):'AP';
  const title=portuguese?name:y===90?'SMV':y?name:value;
  el(preset,'option','',title===value?title:title+' · '+value).value=i;
 }
 preset.onchange=()=>{const p=projections[preset.value];if(p)viewer.turn(p[1],p[2]);};
 const section=el(root,'section','rce-explode');
 el(section,'b','',phrase('Vista explodida'));
 const range=el(section,'input'),percent=el(section,'output'),action=el(section,'button','rce-button');
 range.type='range';range.min=0;range.max=100;range.value=0;
 range.setAttribute('aria-label',phrase('Separação das estruturas'));
 action.type='button';
 let raf=0;
 function stop(){cancelAnimationFrame(raf);raf=0;}
 function position(n){
  range.value=n;percent.textContent=range.value+'%';viewer.explode(Number(range.value)/100);
  action.textContent=phrase(Number(range.value)>0?'Reunir':'Separar');
 }
 range.oninput=()=>{stop();position(+range.value);};
 action.onclick=()=>{
  stop();
  const start=+range.value,end=start>0?0:100,t0=performance.now();
  if(matchMedia('(prefers-reduced-motion: reduce)').matches){position(end);return;}
  function frame(t){
   const k=clamp((t-t0)/850,0,1);
   position(start+(end-start)*k*k*(3-2*k));
   if(k<1)raf=requestAnimationFrame(frame);
  }
  raf=requestAnimationFrame(frame);
 };
 position(0);
 const video=recording(root,canvas,viewer);
 let last='',menu=null,menuEvents=null;
 function sync(camera){
  const {mode,zoom:scale,count,style}=camera,x=Math.round(camera.lao),y=Math.round(camera.cra);
  video.available(!!count);
  const key=[x,y,scale,mode,style].join(',');
  if(key===last)return;
  last=key;zoom.textContent=Math.round(scale*100)+'%';
  for(const [k,button] of Object.entries(styles))button.setAttribute('aria-pressed',String(k===style));
  for(const m of ['pan','orbit'])buttons[m].setAttribute('aria-pressed',String(m===mode));
  for(const [k,button] of Object.entries(viewButtons)){
   const [u,v]=views[k];
   button.setAttribute('aria-pressed',String((x===u||x===-180&&u===180)&&y===v));
  }
  a.set(x);b.set(y);
  const index=projections.findIndex(p=>p[1]===x&&p[2]===y);
  preset.value=index<0?'':String(index);
 }
 function closeMenu(restore=false){
  if(!menu)return;
  menuEvents.abort();menuEvents=null;menu.remove();menu=null;
  if(restore)canvas.focus({preventScroll:true});
 }
 function openMenu(e){
  e.preventDefault();closeMenu();
  if(link.dragged&&e.button===2){link.dragged=false;return;}
  const parent=canvas.closest('.rce-dialog,.rce')||document.body;
  const {clientX,clientY}=e,choices=[
   {label:phrase(+range.value>0?'Reunir':'Explodir'),icon:icon('<path d="M9.5 9.5h5v5h-5z"/><path d="M8 8 4 4M4 7V4h3M16 8l4-4M17 4h3v3M8 16l-4 4M4 17v3h3M16 16l4 4M20 17v3h-3"/>'),
    select:()=>{closeMenu(true);action.click();}}];
  if(options.edit)choices.push({label:phrase('Editar contorno'),disabled:options.canEdit?.()===false,
   icon:icon('<path d="M4 20l1-4L16 5l3 3L8 19z"/><path d="m14 7 3 3"/>'),
   select:()=>{closeMenu();options.edit(clientX,clientY);}});
  choices.push(...commands.map(c=>({label:c.label,icon:c.icon,
   pressed:buttons[c.key].hasAttribute('aria-pressed')?buttons[c.key].getAttribute('aria-pressed')==='true':undefined,
   select:()=>{closeMenu(true);c.select();}})));
  menu=tools.radial(parent,parent.getBoundingClientRect(),e.clientX,e.clientY,phrase('Rotação 3D'),choices);
  menuEvents=new AbortController();
  const closes={capture:true,signal:menuEvents.signal};
  document.addEventListener('pointerdown',event=>{if(!menu.contains(event.target))closeMenu();},closes);
  document.addEventListener('keydown',event=>{
   if(event.key==='Escape'){event.preventDefault();event.stopPropagation();closeMenu(true);}
  },closes);
  document.addEventListener('scroll',()=>closeMenu(),closes);
  window.addEventListener('resize',()=>closeMenu(),closes);
 }
 function cancel(){stop();closeMenu();video.cancel();}
 function reset(){cancel();position(0);}
 function dispose(){
  if(signal.aborted)return;
  events.abort();stop();closeMenu();video.dispose();root.remove();link.panel=null;
 }
 canvas.addEventListener('contextmenu',openMenu,{signal});
 canvas.addEventListener('wheel',()=>closeMenu(),{signal});
 canvas.addEventListener('webglcontextlost',cancel,{signal});
 window.addEventListener('pagehide',cancel,{signal});
 link.panel={sync,frame:video.frame,cancel,reset,dispose};
 viewer.draw();return {cancel,dispose};
}

function recording(root,canvas,viewer){
 const title=el(root,'div','rce-cam-row rce-rec-title');el(title,'b','',phrase('Gravação do visor'));
 const time=el(title,'output','','00:00');time.dir='ltr';
 const formats=el(root,'div','rce-cam-row'),choices={};
 formats.setAttribute('role','group');formats.setAttribute('aria-label',phrase('formato do vídeo'));
 const codecs={mp4:['video/mp4;codecs=avc1.42E01E','video/mp4;codecs=avc1','video/mp4'],
               webm:['video/webm;codecs=vp9','video/webm;codecs=vp8','video/webm']};
 let selected='',job=null,ready=false;
 const downloads=new Map();
 for(const [fmt,list] of Object.entries(codecs)){
  const name=fmt==='mp4'?'MP4':'WebM',button=btn(formats,name,()=>{selected=fmt;refresh();});button.textContent=name;
  const mime=canvas.captureStream&&list.find(type=>window.MediaRecorder?.isTypeSupported?.(type));
  if(mime&&!selected)selected=fmt;
  choices[fmt]={button,mime};
 }
 const warning=el(root,'details');
 el(warning,'summary','',phrase('pode conter o rosto; trate como dado de paciente'));
 el(warning,'div','',phrase('O vídeo pode mostrar o rosto: trate como dado de paciente. Ele vai para a pasta de downloads do navegador, que pode estar numa pasta que sincroniza com a nuvem.'));
 const consent=el(root,'label','rce-cam-consent'),check=el(consent,'input');check.type='checkbox';check.autocomplete='off';
 el(consent,'span','',phrase('Vou tratar este vídeo como dado de paciente e declaro esta gravação.'));
 const actions=el(root,'div','rce-cam-row'),record=btn(actions,'',()=>job?stop():begin()),discard=btn(actions,phrase('Cancelar'),()=>cancel());
 record.classList.add('rce-rec');discard.textContent='×';discard.style.flex='0 0 28px';
 const status=el(root,'div');status.setAttribute('role','status');
 const unavailable=phrase('este navegador não grava vídeo'),empty=phrase('nada foi gravado');
 check.onchange=refresh;
 function refresh(){
  const active=!!job?.recorder&&!job.stopping;
  for(const [fmt,{button,mime}] of Object.entries(choices)){
   button.disabled=!!job||!mime;button.setAttribute('aria-pressed',String(fmt===selected));
  }
  check.disabled=!!job||!ready||!selected;
  record.disabled=job?!active:check.disabled||!check.checked;
  record.textContent=record.title=job?.stopping?phrase('Gravando os arquivos de saída…'):phrase(active?'Parar e salvar':'Iniciar gravação');
  record.setAttribute('aria-label',record.title);record.setAttribute('aria-pressed',String(active));
  discard.hidden=!job;title.dataset.recording=String(active);
  if(!selected)status.textContent=unavailable;
 }
 function revoke(url){
  clearTimeout(downloads.get(url));downloads.delete(url);URL.revokeObjectURL(url);
 }
 function cancel(message=''){
  const j=job;job=null;
  if(j){
   j.abort.abort();clearInterval(j.timer);clearTimeout(j.flushTimer);
   if(j.recorder){
    j.recorder.onstop=j.recorder.ondataavailable=j.recorder.onerror=null;
    if(j.recorder.state!=='inactive')try{j.recorder.stop();}catch(_){}
   }
   j.stream?.getTracks().forEach(t=>t.stop());j.parts.length=0;
  }
  check.checked=false;time.textContent='00:00';status.textContent=message;refresh();
 }
 function frame(){
  if(!job?.recorder||job.stopping)return;
  const {ctx,surface}=job,w=surface.width,h=surface.height,k=Math.min(w/canvas.width,h/canvas.height);
  const dw=k*canvas.width,dh=k*canvas.height;
  ctx.fillStyle='black';ctx.fillRect(0,0,w,h);ctx.drawImage(canvas,(w-dw)/2,(h-dh)/2,dw,dh);
 }
 function finish(j){
  if(j!==job)return;
  if(!j.stopping||!j.hasData){cancel(empty);return;}
  const file=new Blob(j.parts,{type:j.mime.split(';')[0]});
  const a=document.createElement('a'),url=URL.createObjectURL(file);
  const stamp=new Date().toISOString().replace(/\D/g,'').slice(0,14);
  a.download='radioterapia_ai_3d_'+stamp+'.'+j.fmt;a.href=url;a.hidden=true;
  document.body.append(a);a.click();a.remove();
  downloads.set(url,setTimeout(()=>revoke(url),4000));
  cancel(phrase('o vídeo foi para a pasta de downloads do navegador'));
 }
 function stop(){
  const j=job;
  if(!j?.recorder||j.stopping)return;
  j.stopping=true;clearInterval(j.timer);status.textContent='';refresh();
  // GUARDA: o primeiro bloco do codificador pode vir vazio. A partir de Parar,
  // só o último quadro já capturado pode alimentar o codificador.
  const deadline=performance.now()+3000;
  function flush(){
   if(j!==job)return;
   if(!j.hasData&&performance.now()<deadline){
    j.ctx.drawImage(j.surface,0,0);j.flushTimer=setTimeout(flush,150);return;
   }
   try{j.recorder.stop();}catch(_){cancel(empty);}
  }
  flush();
 }
 function tick(){
  const seconds=Math.floor((performance.now()-job.start)/1000);
  if(seconds>=600){stop();return;}
  if(!canvas.isConnected||!root.getClientRects().length||!viewer.draw()){cancel(empty);return;}
  time.textContent=[Math.floor(seconds/60),seconds%60].map(n=>String(n).padStart(2,'0')).join(':');
 }
 async function begin(){
  if(job||!selected||!check.checked||!ready)return;
  const j={abort:new AbortController(),fmt:selected,mime:choices[selected].mime,parts:[],stopping:false};
  job=j;refresh();status.textContent='…';
  // GUARDA: registrar cada declaração antes de capturar. Nenhum dado da cena vai na requisição.
  try{
   const response=await fetch('/api/recon3d/ato-de-gravacao',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({formato:j.fmt}),signal:j.abort.signal});
   if(!response.ok||(await response.json()).ok!==true)throw Error();
  }catch(_){
   if(job===j)cancel(phrase('o ato não pôde ser registrado; a gravação não começou'));
   return;
  }
  if(job!==j)return;
  if(!check.checked||!canvas.isConnected||!root.getClientRects().length||!viewer.draw()){cancel(empty);return;}
  try{
   // GUARDA: só a malha renderizada no canvas 3D, sem o cabeçalho de identificação nem áudio.
   const surface=j.surface=document.createElement('canvas');
   const scale=Math.min(1,1920/Math.max(canvas.width,canvas.height));
   surface.width=Math.max(2,2*Math.floor(canvas.width*scale/2));surface.height=Math.max(2,2*Math.floor(canvas.height*scale/2));
   j.ctx=surface.getContext('2d');j.stream=surface.captureStream(30);
   const rec=j.recorder=new MediaRecorder(j.stream,{mimeType:j.mime,videoBitsPerSecond:8000000});
   rec.ondataavailable=e=>{
    if(j!==job||!e.data?.size)return;
    j.parts.push(e.data);
    if(e.data.size>1)j.hasData=true;
   };
   rec.onerror=()=>{if(j===job)cancel(empty);};rec.onstop=()=>finish(j);
   rec.start(1000);j.start=performance.now();
   j.timer=setInterval(tick,250);refresh();status.textContent=phrase('gravando o visor 3D');tick();
  }catch(_){cancel(unavailable);}
 }
 function dispose(){cancel();for(const url of downloads.keys())revoke(url);}
 function available(value){if(ready!==value){ready=value;refresh();}}
 refresh();
 return {frame,available,cancel,dispose};
}
// Só o gravador, para a tela que tem a própria barra; `camera` recebe {lao,cra,zoom,...} a cada desenho.
function recorder(host,viewer,camera){
 const link=scenes.get(viewer),video=recording(host,link.canvas,viewer);
 link.panel?.dispose();
 link.panel={sync:c=>{video.available(!!c.count);camera?.(c);},frame:video.frame,cancel:()=>video.cancel(),reset:()=>video.cancel(),dispose:video.dispose};
 viewer.draw();return video;
}
window.RadaiContourScene={create,controls,recorder};
})();
'''

JS = (_JS.replace('__CONVENCAO__', JS_CONVENCAO + '\n' + RECON_GL + JS_LUZ)
      .replace('__INCIDENCIAS__', json.dumps(INCIDENCIAS, ensure_ascii=False)))
