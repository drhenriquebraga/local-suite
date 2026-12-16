"""Visor local das superfícies do editor. A câmera opera em coordenadas LPS."""
import json

from radai_projection import INCIDENCIAS, JS_CONVENCAO


CSS = r'''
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
.rce-camera [role=status]{font-size:11px;color:#9fb8d5}.rce-camera [role=status]:empty{display:none}
.rce-dialog .rce-camera button.rce-rec[aria-pressed=true]{background:#5a2031;color:#ffd2d5;border-color:#d57c89}
'''

_JS = r'''
(function(){'use strict';if(window.RadaiContourScene)return;
__CONVENCAO__
const projections=__INCIDENCIAS__, scenes=new WeakMap();
const home=[-23,30],views={ant:[0,0],post:[180,0],esq:[90,0],dir:[-90,0],sup:[180,90],inf:[0,-90],inicial:home};
const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
function create(canvas){
 const gl=canvas.getContext('webgl',{alpha:false,antialias:true,preserveDrawingBuffer:false});
 if(!gl)throw Error('WEBGL_UNAVAILABLE');
 const program=gl.createProgram();
 function shader(type,source){
  const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);
  const ok=gl.getShaderParameter(s,gl.COMPILE_STATUS);
  if(ok)gl.attachShader(program,s);
  gl.deleteShader(s);
  if(!ok){gl.deleteProgram(program);throw Error('WEBGL_UNAVAILABLE');}
 }
 shader(gl.VERTEX_SHADER,[
  'attribute vec3 p,n;uniform vec3 target,scale,right,up,front;uniform vec2 pan;varying vec3 nrm;',
  'vec3 rotate(vec3 v){return vec3(dot(right,v),dot(up,v),dot(front,v));}',
  'void main(){gl_Position=vec4(rotate(p-target)*scale+vec3(pan,0.),1.);nrm=rotate(n);}'
 ].join('\n'));
 shader(gl.FRAGMENT_SHADER,[
  'precision mediump float;uniform vec3 color;uniform float alpha;varying vec3 nrm;',
  'void main(){vec3 n=normalize(nrm);if(n.z<0.)n=-n;vec3 L=normalize(vec3(-.35,.5,1.));',
  'vec3 H=normalize(L+vec3(0.,0.,1.));float d=max(dot(n,L),0.);float s=pow(max(dot(n,H),0.),40.);',
  'gl_FragColor=vec4(min(color*(.26+.74*d)+vec3(.36)*s,vec3(1.)),alpha);}'
 ].join('\n'));
 gl.linkProgram(program);
 if(!gl.getProgramParameter(program,gl.LINK_STATUS)){gl.deleteProgram(program);throw Error('WEBGL_UNAVAILABLE');}
 const attrs=['p','n'].map(k=>gl.getAttribLocation(program,k)),u={};
 for(const k of ['target','scale','right','up','front','pan','color','alpha'])u[k]=gl.getUniformLocation(program,k);
 const buffers=new Map(),alphas=new Map(),link={canvas,panel:null},events=new AbortController();
 let uploads=0,count=0,target=[0,0,0],extent=100,midpoint=target,diameter=extent,session=null;
 let [lao,cra]=home,zoom=1,pan=[0,0],mode='orbit',drag=null,disposed=false;
 function render(item,alpha){
  gl.bindBuffer(gl.ARRAY_BUFFER,item.buffer);
  attrs.forEach((a,i)=>{gl.enableVertexAttribArray(a);gl.vertexAttribPointer(a,3,gl.FLOAT,false,24,i*12);});
  gl.uniform3fv(u.color,item.color);gl.uniform1f(u.alpha,alpha);
  gl.drawArrays(item.lines?gl.LINES:gl.TRIANGLES,0,item.count);
 }
 function draw(){
  if(disposed)return false;
  link.panel?.sync({lao,cra,zoom,mode,count});
  const rect=canvas.getBoundingClientRect(),ratio=Math.min(2,window.devicePixelRatio||1);
  if(!rect.width||!rect.height)return false;
  const w=Math.max(1,Math.round(rect.width*ratio)),h=Math.max(1,Math.round(rect.height*ratio));
  if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
  gl.viewport(0,0,w,h);gl.clearColor(.015,.025,.045,1);gl.enable(gl.DEPTH_TEST);
  gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  if(!count)return false;
  const axes=radaiIncidencia(lao,cra),k=1.7*zoom*Math.min(w,h)/extent;
  gl.useProgram(program);gl.uniform3fv(u.target,target);
  gl.uniform3fv(u.right,axes.r);gl.uniform3fv(u.up,axes.u);gl.uniform3fv(u.front,axes.d);
  gl.uniform3f(u.scale,k/w,k/h,-.7/extent);gl.uniform2f(u.pan,2*pan[0]/rect.width,-2*pan[1]/rect.height);
  const transparent=[];
  for(const [id,item] of buffers){
   const alpha=alphas.get(id)??1;
   if(!item.count||alpha===0)continue;
   if(alpha===1){render(item,1);continue;}
   const z=axes.d.reduce((s,d,j)=>s+d*(item.low[j]+item.high[j])/2,0);
   transparent.push({item,alpha,z});
  }
  if(transparent.length){
   transparent.sort((a,b)=>a.z-b.z);
   gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.depthMask(false);
   for(const {item,alpha} of transparent){
    if(item.lines){render(item,alpha);continue;}
    gl.enable(gl.CULL_FACE);gl.cullFace(gl.FRONT);render(item,alpha);
    gl.cullFace(gl.BACK);render(item,alpha);gl.disable(gl.CULL_FACE);
   }
   gl.depthMask(true);gl.disable(gl.BLEND);
  }
  // GUARDA: ler o canvas durante o desenho, antes de o compositor limpar o WebGL.
  link.panel?.frame();
  return true;
 }
 function upload(m){
  const vertices=m.vertices||[],faces=m.faces||[],rings=m.lines||[];
  const lines=rings.reduce((n,r)=>n+r.length,0);
  const data=new Float32Array(faces.length*18+lines*12),low=[Infinity,Infinity,Infinity],high=[-Infinity,-Infinity,-Infinity];
  let offset=0;
  function bounds(p){for(let j=0;j<3;j++){low[j]=Math.min(low[j],p[j]);high[j]=Math.max(high[j],p[j]);}}
  function vertex(p,n){data.set(p,offset);data.set(n,offset+3);offset+=6;}
  vertices.forEach(bounds);
  for(const f of faces){
   const a=vertices[f[0]],b=vertices[f[1]],c=vertices[f[2]],ab=b.map((x,j)=>x-a[j]),ac=c.map((x,j)=>x-a[j]);
   const n=[ab[1]*ac[2]-ab[2]*ac[1],ab[2]*ac[0]-ab[0]*ac[2],ab[0]*ac[1]-ab[1]*ac[0]],len=Math.hypot(...n)||1;
   const normal=n.map(x=>x/len);
   vertex(a,normal);vertex(b,normal);vertex(c,normal);
  }
  for(const ring of rings)ring.forEach((p,i)=>{bounds(p);vertex(p,[0,0,1]);vertex(ring[(i+1)%ring.length],[0,0,1]);});
  const buffer=gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);uploads++;
  return {buffer,lines:!!lines,count:data.length/6,revision:m.geometry_revision,low,high};
 }
 function clearBuffers(){buffers.forEach(item=>gl.deleteBuffer(item.buffer));buffers.clear();alphas.clear();count=0;}
 function update(next){
  if(disposed)return;
  const meshes=next.meshes||[];
  const total=meshes.reduce((sum,m)=>sum+(m.faces||[]).length+(m.lines||[]).reduce((n,r)=>n+r.length,0),0);
  if(total>500000)throw Error('RESOURCE_LIMIT');
  if(session!==null&&session!==next.session){
   link.panel?.cancel();clearBuffers();[lao,cra]=home;zoom=1;pan=[0,0];mode='orbit';
  }
  session=next.session;
  const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity],present=new Set();
  for(const m of meshes){
   const id=String(m.roi);present.add(id);
   let item=buffers.get(id);
   if(!item||item.revision!==m.geometry_revision){
    if(item)gl.deleteBuffer(item.buffer);
    item=upload(m);buffers.set(id,item);
   }
   item.color=m.color.map(v=>v/255);
   for(let j=0;j<3;j++){lo[j]=Math.min(lo[j],item.low[j]);hi[j]=Math.max(hi[j],item.high[j]);}
  }
  for(const [id,item] of buffers)if(!present.has(id)){gl.deleteBuffer(item.buffer);buffers.delete(id);}
  if(total){
   diameter=Math.max(1,Math.hypot(hi[0]-lo[0],hi[1]-lo[1],hi[2]-lo[2]));
   midpoint=lo.map((x,j)=>(x+hi[j])/2);
   if(!count||diameter>extent*1.15){target=midpoint;extent=diameter;pan=[0,0];}
  }else link.panel?.cancel();
  count=total;draw();
 }
 function opacity(id,alpha){
  if(disposed||!Number.isFinite(alpha))return;
  id=String(id);alpha=clamp(alpha,0,1);
  if((alphas.get(id)??1)===alpha)return;
  if(alpha===1)alphas.delete(id);else alphas.set(id,alpha);
  if(buffers.has(id))draw();
 }
 function center(p){target=p.slice();pan=[0,0];draw();}
 function recenter(){center(midpoint);}
 function fit(){zoom=1;extent=diameter;recenter();}
 function view(name){
  if(!Object.hasOwn(views,name))return;
  [lao,cra]=views[name];pan=[0,0];
  if(name==='inicial')fit();else draw();
 }
 function angles(a,b){
  if(!Number.isFinite(a)||!Number.isFinite(b))return;
  lao=clamp(a,-180,180);cra=clamp(b,-90,90);draw();
 }
 function magnify(factor){if(Number.isFinite(factor)&&factor>0){zoom=clamp(zoom*factor,.2,25);draw();}}
 function interaction(value){mode=value==='pan'?'pan':'orbit';canvas.style.cursor=mode==='pan'?'move':'grab';draw();}
 function down(e){
  if(drag||e.button>2)return;
  e.preventDefault();drag={x:e.clientX,y:e.clientY,pan,lao,cra,id:e.pointerId,move:e.shiftKey||e.button!==0||mode==='pan'};
  link.dragged=false;
  try{canvas.setPointerCapture(e.pointerId);}catch(_){}
 }
 function move(e){
  if(!drag||e.pointerId!==drag.id)return;
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
  if(Math.hypot(dx,dy)>3)link.dragged=true;
  if(drag.move){pan=[drag.pan[0]+dx,drag.pan[1]+dy];draw();}
  else angles(((drag.lao-dx*.45+180)%360+360)%360-180,drag.cra+dy*.45);
 }
 function up(e){
  if(!drag||e.pointerId!==drag.id)return;
  drag=null;try{canvas.releasePointerCapture(e.pointerId);}catch(_){}
 }
 function wheel(e){e.preventDefault();magnify(e.deltaY<0?1.12:1/1.12);}
 function dispose(){
  if(disposed)return;
  disposed=true;link.panel?.dispose();events.abort();if(drag)up({pointerId:drag.id});
  canvas.style.cursor=oldCursor;clearBuffers();gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  gl.useProgram(null);gl.deleteProgram(program);scenes.delete(api);
 }
 const oldCursor=canvas.style.cursor;canvas.style.cursor='grab';
 for(const [type,fn] of Object.entries({pointerdown:down,pointermove:move,pointerup:up,pointercancel:up,lostpointercapture:up,wheel})){
  canvas.addEventListener(type,fn,{signal:events.signal,passive:false});
 }
 const api={update,draw,center,recenter,fit,view,angles,magnify,interaction,opacity,dispose,
  get triangles(){return count;},get uploads(){return uploads;}};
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
function controls(host,viewer,lang){
 const link=scenes.get(viewer),canvas=link.canvas,tools=window.RadaiDicomToolbar;
 link.panel?.dispose();
 const root=el(host,'div','rce-camera'),events=new AbortController(),signal=events.signal;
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
 preset.onchange=()=>{const p=projections[preset.value];if(p)viewer.angles(p[1],p[2]);};
 const video=recording(root,canvas,viewer);
 let last='',menu=null,menuEvents=null;
 function sync(camera){
  const {mode,zoom:scale,count}=camera,x=Math.round(camera.lao),y=Math.round(camera.cra);
  video.available(!!count);
  const key=[x,y,scale,mode].join(',');
  if(key===last)return;
  last=key;zoom.textContent=Math.round(scale*100)+'%';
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
  const choices=commands.map(c=>({label:c.label,icon:c.icon,
   pressed:buttons[c.key].hasAttribute('aria-pressed')?buttons[c.key].getAttribute('aria-pressed')==='true':undefined,
   select:()=>{closeMenu(true);c.select();}}));
  menu=tools.radial(parent,parent.getBoundingClientRect(),e.clientX,e.clientY,phrase('Rotação 3D'),choices);
  menuEvents=new AbortController();
  const options={capture:true,signal:menuEvents.signal};
  document.addEventListener('pointerdown',event=>{if(!menu.contains(event.target))closeMenu();},options);
  document.addEventListener('keydown',event=>{
   if(event.key==='Escape'){event.preventDefault();event.stopPropagation();closeMenu(true);}
  },options);
  document.addEventListener('scroll',()=>closeMenu(),options);
  window.addEventListener('resize',()=>closeMenu(),options);
 }
 function cancel(){closeMenu();video.cancel();}
 function dispose(){
  if(signal.aborted)return;
  events.abort();closeMenu();video.dispose();root.remove();link.panel=null;
 }
 canvas.addEventListener('contextmenu',openMenu,{signal});
 canvas.addEventListener('wheel',()=>closeMenu(),{signal});
 canvas.addEventListener('webglcontextlost',cancel,{signal});
 window.addEventListener('pagehide',cancel,{signal});
 link.panel={sync,frame:video.frame,cancel,dispose};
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
 el(warning,'summary','',phrase('pode conter o rosto; é dado de paciente'));
 el(warning,'div','',phrase('O vídeo pode mostrar o rosto do paciente: é dado de paciente. Ele vai para a pasta de downloads do navegador, que pode estar numa pasta que sincroniza com a nuvem.'));
 const consent=el(root,'label','rce-cam-consent'),check=el(consent,'input');check.type='checkbox';check.autocomplete='off';
 el(consent,'span','',phrase('Entendo que este vídeo é dado de paciente e declaro esta gravação.'));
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
window.RadaiContourScene={create,controls};
})();
'''

JS = (_JS.replace('__CONVENCAO__', JS_CONVENCAO)
      .replace('__INCIDENCIAS__', json.dumps(INCIDENCIAS, ensure_ascii=False)))
