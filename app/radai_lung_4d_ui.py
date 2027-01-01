"""A tela do 4D aberto: o cine nos três planos, o nódulo em cada fase, a curva do movimento, o 3D e o ITV."""

CSS = r'''
main.lung-page.aberto{width:calc(100% - 24px);margin:8px auto;padding-bottom:12px}
.aberto .ui-fn,.aberto #intro{display:none}
.aberto #lung_cartao{min-height:0;padding:6px 12px;margin:0 0 6px}
.aberto #lung_cartao .ui-cartao-ic{width:26px;height:26px}
main.aberto>section.q4{border:0;padding:0;margin:0}
.q4-corpo{display:grid;grid-template-columns:minmax(0,1fr) 336px;gap:10px;height:calc(100vh - var(--ui-topo,60px) - 112px);min-height:520px}
.q4-visor{display:flex;flex-direction:column;gap:6px;min-width:0;min-height:0}
.q4-linha{display:flex;flex-wrap:wrap;align-items:center;gap:8px;font-size:13px}
.q4-linha label{display:flex;align-items:center;gap:6px;font-weight:500}
.q4 :is(button,select,input[type=number],input[type=text]){font-size:13px;padding:5px 9px;min-width:0}
.q4-linha .rdt-toolbar{padding:2px 4px}
.q4-quadros{flex:1;min-height:0;display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;gap:6px}
.q4-quadro{position:relative;margin:0;min-width:0;min-height:0;overflow:hidden;background:var(--img-fundo,#000);border:1px solid var(--line);border-radius:8px}
.q4-quadro>canvas{position:absolute;inset:0;width:100%;height:100%;display:block;touch-action:none}
.q4-quadro>canvas:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.q4-quadro figcaption{position:absolute;inset-block-start:5px;inset-inline-start:8px;font-size:12px;color:var(--img-texto,#e6edf7);pointer-events:none;text-shadow:0 1px 2px #000;z-index:1}
.q4-quadro.falta figcaption::after{content:' · ' attr(data-falta)}
.q4-3d p{position:absolute;inset:0;margin:auto;height:max-content;max-width:34ch;text-align:center;font-size:13px;color:var(--img-texto-fraco,#a3b1c6)}
.q4-3d.velho>canvas{opacity:.45}
.q4-3d>button:not(.q4-ampliar){position:absolute;inset:0;margin:auto;width:max-content;max-width:88%;height:max-content;z-index:2;background:rgba(6,13,26,.82);color:var(--img-texto,#e6edf7);border:1px solid var(--accent)}
.q4-3d>.q4-vistas{position:absolute;inset-block-end:6px;inset-inline-end:6px;display:flex;gap:4px;z-index:2}
.q4-vistas button{padding:3px 8px;background:rgba(6,13,26,.7);color:var(--img-texto,#e6edf7);border-color:rgba(230,237,247,.35)}
.q4-fases{display:flex;flex-wrap:wrap;gap:3px;flex:1;min-width:260px}
.q4-tempo .q4-fases.muitas{flex-basis:100%;order:-1;flex-wrap:nowrap}
.q4 .q4-tempo .muitas button{flex:1 1 0;min-width:0}
.q4-quadro>.q4-ampliar{position:absolute;inset-block-start:4px;inset-inline-end:4px;z-index:3;padding:1px 7px;background:rgba(6,13,26,.7);color:var(--img-texto,#e6edf7);border-color:rgba(230,237,247,.35)}
.q4-quadros.solo{grid-template:1fr/1fr}
.q4-quadros.solo>:not(.so){display:none}
.q4 :is(button,select,input):focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.q4 .q4-fases button{padding:3px 0;min-width:38px;font-size:12px;font-variant-numeric:tabular-nums;border-radius:6px;font-weight:500}
.q4-fases button[aria-pressed=true]{background:var(--accent);color:var(--bg-0);border-color:var(--accent)}
.q4-fases button.tem{box-shadow:inset 0 -3px 0 var(--mod-recon)}
.q4-fases button.vazia{border-style:dashed}
.q4-fases button.carregando{color:var(--text-dim)}
.q4-lado{overflow:auto;min-height:0;display:flex;flex-direction:column;gap:8px;font-size:13px;padding-inline-end:2px}
.q4-lado>:is(details,div){border:1px solid var(--line);border-radius:10px;background:var(--panel);padding:8px 10px;flex:none}
.q4-lado summary{cursor:pointer;font-weight:600;font-size:14px}
.q4-lado p{margin:6px 0;line-height:1.4}
.q4-lado :is(.q4-linha,#gravar button){margin-block:8px}
.q4-lado .fraco{color:var(--text-muted)}
.q4-lado .aviso,.q4-nodulo small.aviso{color:var(--aviso)}
.q4-lado .feito:not(:has(#statusGravar:empty)){border-inline-start:4px solid var(--ok)}
.q4-lado .feito:has(#statusGravar:empty){border:0;padding:0;margin:0}
.q4-lado .feito b{overflow-wrap:anywhere}
.q4-lado progress{width:100%;height:6px;accent-color:var(--accent)}
.q4-series{list-style:none;margin:6px 0 0;padding:0}
.q4-series li{padding:3px 0}
.q4-series li.papel{font-weight:600;color:var(--text-muted);padding-top:8px}
.q4-series label{display:flex;gap:7px;align-items:baseline;font-weight:400}
.q4-series .lung-nota{padding-inline-start:22px}
.q4-nodulo{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:7px;align-items:center;padding:5px;border:1px solid transparent;border-radius:8px}
.q4-nodulo[aria-current=true]{border-color:var(--accent-line);background:var(--accent-fraco)}
.q4-nodulo i{width:12px;height:12px;border-radius:50%}
.q4-nodulo small{grid-column:2/-1;color:var(--text-muted)}
.q4-curva{width:100%;height:auto;display:block;font-size:10px;direction:ltr}
.q4-legenda{display:grid;grid-template-columns:auto 1fr auto auto;gap:1px 8px;font-variant-numeric:tabular-nums;margin:4px 0}
.q4-legenda i{width:16px;height:0;border-top:3px solid;align-self:center}
.q4-legenda .num{text-align:end}
.q4-lado table{font-variant-numeric:tabular-nums;margin-top:6px}
.q4-lado td,.q4-lado th{padding:3px 4px;font-size:12.5px}
.q4-lado td:last-child,.q4-lado th:last-child{text-align:end}
.q4-rascunho{border-inline-start:3px solid var(--aviso);padding-inline-start:8px;font-weight:600}
.q4 [hidden]{display:none!important}
@media(max-width:1000px){.q4-corpo{grid-template-columns:minmax(0,1fr);height:auto}.q4-quadros{height:640px;flex:none}}
@media(max-width:620px){.q4-quadros{grid-template-columns:1fr;grid-template-rows:repeat(4,240px);height:auto}}
'''

HTML = r'''
<div class="row"><button id="retomar" type="button" data-radai-frase hidden>Continuar o último exame</button></div>
<section id="selecao" class="q4" aria-label="4D CT & ITV" hidden>
<div id="semFases" class="q4-lado" hidden><div><p class="aviso" data-radai-frase>Esta pasta não tem as fases do 4D. Abra a pasta que reúne as fases do exame, ou a que está acima dela.</p>
<button id="outraPasta" type="button" data-radai-frase>Escolher outra pasta</button></div></div>
<div class="q4-corpo">
<div class="q4-visor" id="visor">
<div class="q4-linha" id="ferramentas">
<label id="grupoRow" hidden><span data-radai-frase>Estudo</span><select id="grupo"></select></label>
<label><span data-radai-frase>Janela</span><select id="janela"></select></label>
<span id="janelaValor" dir="ltr"></span><span id="carregadas" role="status" aria-live="polite"></span></div>
<div class="q4-quadros">
<figure class="q4-quadro" data-plano="axial"><canvas tabindex="0"></canvas><figcaption dir="ltr"></figcaption><button class="q4-ampliar" type="button">⤢</button></figure>
<figure class="q4-quadro" data-plano="coronal"><canvas tabindex="0"></canvas><figcaption dir="ltr"></figcaption><button class="q4-ampliar" type="button">⤢</button></figure>
<figure class="q4-quadro" data-plano="sagital"><canvas tabindex="0"></canvas><figcaption dir="ltr"></figcaption><button class="q4-ampliar" type="button">⤢</button></figure>
<div class="q4-quadro q4-3d" id="quadro3d"><canvas id="cena" tabindex="0"></canvas><figcaption id="fase3d" dir="ltr"></figcaption><button class="q4-ampliar" type="button">⤢</button>
<p id="vazio3d" data-radai-frase>O nódulo aparece aqui em 3D depois de achado ou contornado.</p>
<button id="atualizar3d" type="button" data-radai-frase hidden>Clique para atualizar a reconstrução 3D</button>
<div class="q4-vistas" id="vistas" dir="ltr" hidden></div></div>
</div>
<div class="q4-linha q4-tempo">
<button id="tocar" class="ui-bt pri" type="button" data-radai-frase>Tocar</button>
<div class="q4-fases" id="fases" dir="ltr" role="group"></div>
<label><span data-radai-frase>Fases por segundo</span><select id="velocidade"><option>2</option><option>5</option><option selected>10</option><option>15</option><option>20</option></select></label>
<label><input id="volta" type="checkbox"><span data-radai-frase>Ida e volta</span></label>
</div></div>
<aside class="q4-lado" aria-label="Nódulos e ITV">
<div id="avisos" role="status" hidden></div>
<details open id="caixaNodulos"><summary data-radai-frase>Nódulo em cada fase</summary>
<p class="fraco" id="convite" data-radai-frase>Procure o nódulo nas fases marcadas. O achado é rascunho: a ausência de contorno não exclui nódulo.</p>
<div class="q4-linha"><button id="rodar" class="ui-bt pri" type="button" data-radai-frase>Procurar o nódulo em cada fase</button>
<button id="contornos" class="ui-bt pri" type="button" data-radai-frase hidden>Usar o nódulo já contornado</button>
<button id="parar" type="button" data-radai-frase hidden>Cancelar</button></div>
<progress id="andamento" hidden></progress><p id="status" role="status" aria-live="polite"></p>
<div id="nodulos"></div>
<div id="movimento" hidden>
<p><b data-radai-frase>Movimento do nódulo, em mm</b></p>
<svg class="q4-curva" id="curva" viewBox="0 0 310 132" role="img"></svg>
<div class="q4-legenda" id="legenda"></div><p class="fraco" id="lacunas"></p><p class="aviso" id="falhas"></p><p class="fraco" id="semArquivo"></p>
<div id="corrigir"></div></div>
<details id="opcoes"><summary data-radai-frase>Contornar também a anatomia (STUDY)</summary>
<p class="fraco" data-radai-frase>Opcional. Contorna a anatomia numa série deste exame, junto da busca do nódulo.</p>
<label class="q4-linha"><span data-radai-frase>Série para o STUDY</span><select id="sbrt"></select></label>
<label class="q4-linha"><span data-radai-frase>Protocolo</span><select id="protocolo"><option value="sbrt_pulmao" data-radai-frase>SBRT de tórax</option><option value="torax_mama" data-radai-frase>Tórax / Mama</option></select></label>
<div id="esforco"></div></details>
</details>
<details id="caixaItv"><summary data-radai-frase>Montar ITV</summary>
<p class="q4-rascunho" data-radai-frase>Rascunho para revisão médica.</p>
<div id="itvForma"><p id="itvNodulo"></p>
<p data-radai-frase>Fases que entram na soma:</p><div class="q4-fases" id="itvFases" dir="ltr" role="group"></div>
<label class="q4-linha"><span data-radai-frase>Margem</span><input id="margem" type="number" min="0" max="30" step="0.5" value="0" size="4"><span>mm</span></label>
<label class="q4-linha"><span data-radai-frase>Série de referência</span><select id="alvo"></select></label>
<div class="q4-linha"><button id="montar" class="ui-bt pri" type="button" data-radai-frase>Montar ITV</button></div></div>
<div id="itvs"></div>
<div id="gravar" hidden><label class="q4-linha"><input id="comFases" type="checkbox"><span data-radai-frase>Gravar também o contorno de cada fase</span></label>
<p class="aviso" id="ressalva"></p>
<button id="exportar" class="ui-bt pri" type="button" data-radai-frase>Gravar na série de referência</button></div>
<div class="feito" id="feito"><p id="statusGravar" role="status" aria-live="polite"></p>
<div id="gravado" hidden><p><b id="gravadoArquivo" translate="no" dir="ltr"></b></p><p class="fraco" translate="no" dir="ltr" id="gravadoPasta"></p>
<button id="abrirPasta" type="button" data-radai-frase>Abrir a pasta</button></div></div>
</details>
<details id="caixaSeries"><summary data-radai-frase>Séries do exame</summary><ul class="q4-series" id="series"></ul></details>
</aside></div></section>
'''

JS = r'''
const PLANOS={axial:[0,1,2],coronal:[0,2,1],sagital:[1,2,0]};
const PAPEIS={fase:'Fases da respiração',media:'Média das fases',completa:'Tórax completo',projecao:'Projeções (MIP e MinIP)'};
const JANELAS=[['pulmão',-600,1500],['mediastino',40,400],['osso',400,1800]];
const EIXOS=[['Laterolateral','--accent','0',[ 'esquerda','direita']],['Anteroposterior','--mod-recon','5 3',['posterior','anterior']],['Craniocaudal','--aviso','2 2',['cranial','caudal']]];
const GUARDADOS=96<<20;
const FORA=[['nao_procuradas','Não procuradas: %s.'],['falharam','A busca falhou: %s.'],['com_defeito','Com defeito na série: %s.'],['desmarcadas','Desmarcadas: %s.'],['sem_contorno','Sem contorno: %s.']];
let cine=null,fases=[],vista='',pos=[0,0,0],centro=[0,0,0],zoom=1,janela=[-600,1500],ferramenta='pointer',plano='axial';
let quadros=new Map(),pesoQuadros=0,fila=[],emCurso=new Map(),paleta=null,rodando=false,rumo=1,ultimo=0,pintadas=0;
let resultado=null,escolhido='',cena=null,montado='',montando=false,barra=null;
const frase=t=>window.radaiFrase?radaiFrase(t):t, num=(v,d=1)=>v.toLocaleString(document.documentElement.lang||'pt-BR',{minimumFractionDigits:d,maximumFractionDigits:d});
const porcento=id=>{const s=dados.find(x=>x.id===id);return s?.rotulo||'';};
const lista=()=>dados.filter(s=>String(s.grupo)===get('grupo').value), corDe=id=>resultado.nodulos.find(n=>n.id===id)?.cor||[255,255,0],cor=id=>'rgb('+corDe(id)+')';
const doExame=()=>lista().filter(s=>s.papel==='fase'&&s.no_cine).map(s=>s.id), confirmar=corpo=>new Promise(r=>uiConfirmar({titulo:'4D CT & ITV',corpo,aoSim:()=>r(true),aoNao:()=>r(false)}));
const nomeDe=n=>n.nome||molde('Nódulo %s',[String(Number(n.id.slice(1)))]);
const telas=Object.fromEntries([...document.querySelectorAll('[data-plano]')].map(f=>[f.dataset.plano,{figura:f,canvas:f.querySelector('canvas'),rotulo:f.querySelector('figcaption'),miolo:document.createElement('canvas')}]));

const chave=(serie,p)=>serie+'|'+p+'|'+pos[PLANOS[p][2]].toFixed(1);
const pronta=id=>Object.keys(PLANOS).every(p=>quadros.has(chave(id,p)));
function guardar(k,q){
 quadros.set(k,q);pesoQuadros+=q.codigos.length;
 for(const [velho,v] of quadros){if(pesoQuadros<=GUARDADOS)break;if(velho===k)continue;quadros.delete(velho);pesoQuadros-=v.codigos.length;}
}
/* A fase à vista vem primeiro, e as outras em volta dela: dá para tocar o que já chegou. */
function enfileirar(){
 if(!cine)return;
 const i=Math.max(0,fases.indexOf(vista)),ordem=[vista,...fases.slice(i),...fases.slice(0,i)].filter((x,j,t)=>t.indexOf(x)===j);
 fila=[];
 for(const id of ordem)for(const p in PLANOS){const k=chave(id,p);if(!quadros.has(k)&&!emCurso.has(k))fila.push([k,id,p]);}
 baixar();
}
function baixar(){
 while(fila.length&&emCurso.size<4){
  // Um reformatado novo ocupa o servidor por um a dois segundos: dois por vez deixam caminho para o corte axial.
  const pesados=[...emCurso.values()].filter(p=>p!=='axial').length,i=fila.findIndex(x=>x[2]==='axial'||pesados<2);
  if(i<0)break;
  const [k,id,p]=fila.splice(i,1)[0],dono=ficha;emCurso.set(k,p);
  fetch('/api/lung/4d/imagem?'+new URLSearchParams({ficha,serie:id,plano:p,mm:pos[PLANOS[p][2]].toFixed(2),lado:512}),{cache:'no-store'}).then(async r=>{
   if(!r.ok){const j=await r.json();throw Object.assign(Error(j.erro),{molde:j.erro_molde,valores:j.erro_valores});}
   const [h,w]=r.headers.get('X-Forma').split(',').map(Number),codigos=new Uint8Array(await r.arrayBuffer());
   if(dono===ficha)guardar(k,{codigos,h,w,onde:r.headers.get('X-Posicao-Mm')});
  }).catch(e=>{if(dono===ficha){guardar(k,{codigos:new Uint8Array(1),h:1,w:1,onde:''});erro(e);}})
   .finally(()=>{emCurso.delete(k);if(dono===ficha){desenhar();andamentoDaCarga();baixar();}});
 }
}
function andamentoDaCarga(){
 const n=fases.filter(pronta).length;
 fases.forEach(id=>get('fases').querySelector('[data-fase="'+id+'"]')?.classList.toggle('carregando',!pronta(id)));
 texto(get('carregadas'),n<fases.length?'Fases carregadas: %s de %s':'',n<fases.length?[n,fases.length]:[]);
}
function montarPaleta(){
 paleta=new Uint32Array(256);const [c,l]=janela;
 cine.niveis.forEach((hu,i)=>{const g=i?Math.max(0,Math.min(255,Math.round((hu-c+l/2)*255/l))):0;paleta[i]=(0xFF000000|g<<16|g<<8|g)>>>0;});
 get('janelaValor').textContent=Math.round(c)+' / '+Math.round(l);
}
function escala(){
 const e=Object.entries(telas).filter(([,t])=>t.figura.offsetParent).map(([p,t])=>{const [h,v]=PLANOS[p];return Math.min(t.canvas.width/(cine.ate[h]-cine.de[h]),t.canvas.height/(cine.ate[v]-cine.de[v]));});
 return (e.length?Math.min(...e):1)*zoom;
}
/* mm do paciente para o ponto da tela e de volta. No coronal e no sagital a cabeça fica em cima. */
function mapa(p,s){
 const t=telas[p].canvas,[h,v]=PLANOS[p],sinal=v===2?-1:1;
 return {s,x:mm=>t.width/2+(mm-centro[h])*s,y:mm=>t.height/2+sinal*(mm-centro[v])*s,
  mm:(x,y)=>[centro[h]+(x-t.width/2)/s,centro[v]+sinal*(y-t.height/2)/s]};
}
function desenhar(){if(cine&&paleta){const s=escala();for(const p in PLANOS)pintar(p,s);}}
function pintar(p,s){
 const t=telas[p],c=t.canvas.getContext('2d'),q=quadros.get(chave(vista,p)),[h,v,n]=PLANOS[p],m=mapa(p,s),W=t.canvas.width,H=t.canvas.height,dpr=devicePixelRatio||1;
 c.setTransform(1,0,0,1,0,0);c.fillStyle='#000';c.fillRect(0,0,W,H);t.figura.classList.toggle('falta',!q||!q.onde);
 t.rotulo.dataset.falta=q?frase('sem corte aqui'):frase('carregando');
 t.rotulo.textContent=frase(p)+'\u200e · '+num(pos[n])+' mm · '+(porcento(vista)||frase(PAPEIS[dados.find(x=>x.id===vista)?.papel]||''));
 if(q&&q.onde){
  t.miolo.width=q.w;t.miolo.height=q.h;const mc=t.miolo.getContext('2d'),im=mc.createImageData(q.w,q.h),px=new Uint32Array(im.data.buffer);
  for(let i=0;i<px.length;i++)px[i]=paleta[q.codigos[i]];
  mc.putImageData(im,0,0);
  const dx=(cine.ate[h]-cine.de[h])/(q.w-1),dy=(cine.ate[v]-cine.de[v])/(q.h-1);
  c.imageSmoothingEnabled=true;c.drawImage(t.miolo,m.x(cine.de[h]-dx/2),v===2?m.y(cine.ate[v]+dy/2):m.y(cine.de[v]-dy/2),q.w*dx*s,q.h*dy*s);
 }
 if(!q)return;
 c.lineWidth=dpr;c.strokeStyle='rgba(77,163,255,.45)';c.beginPath();
 c.moveTo(m.x(pos[h]),0);c.lineTo(m.x(pos[h]),H);c.moveTo(0,m.y(pos[v]));c.lineTo(W,m.y(pos[v]));c.stroke();
 const f=resultado?.fases[vista];
 for(const peca of f?.pecas||[])if(peca.nodulo)contornar(c,p,m,peca,cor(peca.nodulo),2*dpr,[]);
 for(const itv of resultado?.itvs||[])contornar(c,p,m,itv,cor(itv.nodulo),1.5*dpr,[6*dpr,4*dpr]);
 const pt=(document.documentElement.lang||'pt').startsWith('pt'),L=p==='sagital'?['A','P','S','I']:[pt?'D':'R',pt?'E':'L',p==='axial'?'A':'S',p==='axial'?'P':'I'];
 c.setLineDash([]);c.fillStyle='rgba(230,237,247,.75)';c.font=12*dpr+'px system-ui';c.textAlign='center';
 c.fillText(L[0],10*dpr,H/2-6*dpr);c.fillText(L[1],W-10*dpr,H/2-6*dpr);c.fillText(L[2],W/2+12*dpr,16*dpr);c.fillText(L[3],W/2+12*dpr,H-8*dpr);
}
function contornar(c,p,m,peca,estilo,largura,traco){
 const [bz,by,bx]=peca.forma,[h,v,n]=PLANOS[p],k=Math.round((pos[n]-peca.de_mm[n])/peca.passo_mm[n]);
 peca.entrada=peca.entrada||{box:[0,0,0,bz,by,bx],rb:Math.ceil(bx/8),bits:Uint8Array.from(atob(peca.bits),x=>x.charCodeAt(0))};
 if(k<0||k>=[bx,by,bz][n])return;
 const corte=RadaiEditorVolume.slice(peca.entrada,peca.forma,{axial:'axial',coronal:'coronal',sagital:'sagittal'}[p],k);if(!corte)return;
 c.strokeStyle=estilo;c.lineWidth=largura;c.setLineDash(traco);c.beginPath();
 for(const volta of RadaiEditorVolume.contours(corte,1,1)){
  volta.forEach(([x,y],i)=>{const a=m.x(peca.de_mm[h]+(x-.5)*peca.passo_mm[h]),b=m.y(v===2?peca.de_mm[v]+(bz-y-.5)*peca.passo_mm[v]:peca.de_mm[v]+(y-.5)*peca.passo_mm[v]);i?c.lineTo(a,b):c.moveTo(a,b);});c.closePath();}
 c.stroke();
}
function medirTelas(){for(const t of Object.values(telas)){const r=t.canvas.getBoundingClientRect(),d=devicePixelRatio||1;t.canvas.width=Math.max(1,Math.round(r.width*d));t.canvas.height=Math.max(1,Math.round(r.height*d));}desenhar();}
new ResizeObserver(medirTelas).observe(document.querySelector('.q4-quadros'));
function ampliar(quadro){
 const caixa=document.querySelector('.q4-quadros'),so=quadro&&!quadro.classList.contains('so');caixa.classList.toggle('solo',!!so);
 for(const q of caixa.children){const eu=so&&q===quadro;q.classList.toggle('so',eu);const b=q.querySelector('.q4-ampliar');b.setAttribute('aria-pressed',String(eu));b.title=frase(eu?'Voltar aos quatro quadros':'Ampliar este quadro');b.setAttribute('aria-label',b.title);}
 medirTelas();
}
document.querySelectorAll('.q4-ampliar').forEach(b=>b.onclick=()=>ampliar(b.parentElement));

/* Os mesmos gestos do Click AI Studio. */
function mover(p,passos){const n=PLANOS[p][2];irPara(n,pos[n]+passos*cine.passo[n]);}
function irPara(n,mm){
 const passo=cine.passo[n];mm=cine.de[n]+Math.round((mm-cine.de[n])/passo)*passo;
 pos[n]=Math.max(cine.de[n],Math.min(cine.ate[n],mm));enfileirar();desenhar();andamentoDaCarga();
}
function ligar(p,x,y){const [h,v]=PLANOS[p],[a,b]=mapa(p,escala()).mm(x,y);irPara(h,a);irPara(v,b);}
function aproximar(f,p,x,y){
 const antes=p&&mapa(p,escala()).mm(x,y);zoom=Math.max(.5,Math.min(12,zoom*f));
 if(p){const depois=mapa(p,escala()).mm(x,y),[h,v]=PLANOS[p];centro[h]+=antes[0]-depois[0];centro[v]+=antes[1]-depois[1];}
 desenhar();
}
function ajustar(){zoom=1;centro=cine.de.map((d,i)=>(d+cine.ate[i])/2);desenhar();}
const ponto=e=>{const r=e.currentTarget.getBoundingClientRect(),d=devicePixelRatio||1;return [(e.clientX-r.left)*d,(e.clientY-r.top)*d];};
let cursor=null;
for(const [p,t] of Object.entries(telas)){
 let puxa=null;
 t.canvas.addEventListener('focus',()=>plano=p);t.canvas.addEventListener('dblclick',()=>ampliar(t.figura));
 t.canvas.addEventListener('wheel',e=>{
  if(!cine)return;e.preventDefault();plano=p;
  if(e.ctrlKey)aproximar(e.deltaY<0?1.15:1/1.15,p,...ponto(e));else mover(p,(e.deltaY<0?1:-1)*(e.shiftKey?10:1));
 },{passive:false});
 t.canvas.addEventListener('pointerdown',e=>{
  if(!cine||e.button>1)return;e.preventDefault();t.canvas.focus({preventScroll:true});t.canvas.setPointerCapture(e.pointerId);
  const como=e.button===1?'pan':ferramenta;puxa={como,x:e.clientX,y:e.clientY,centro:[...centro],janela:[...janela]};if(como==='pointer')ligar(p,...ponto(e));
 });
 t.canvas.addEventListener('pointermove',e=>{
  if(!cine)return;cursor=[p,...ponto(e)];if(!puxa)return;
  const dx=e.clientX-puxa.x,dy=e.clientY-puxa.y,s=escala()/(devicePixelRatio||1),[h,v]=PLANOS[p];
  if(puxa.como==='pan'){centro[h]=puxa.centro[h]-dx/s;centro[v]=puxa.centro[v]-(v===2?-1:1)*dy/s;desenhar();}
  else if(puxa.como==='window'){const l=puxa.janela[1];janela=[puxa.janela[0]+dy*l/300,Math.max(10,l+dx*l/200)];get('janela').value='';montarPaleta();desenhar();}
  else ligar(p,...ponto(e));
 });
 for(const fim of ['pointerup','pointercancel'])t.canvas.addEventListener(fim,()=>puxa=null);
 t.canvas.addEventListener('pointerleave',()=>cursor=null);
}
JANELAS.forEach(([n,c,l])=>{const o=el('option');texto(o,n);o.value=c+','+l;get('janela').append(o);});
{const o=el('option');texto(o,'outra');o.value='';o.hidden=true;get('janela').append(o);}
get('janela').onchange=e=>{if(!e.target.value)return;janela=e.target.value.split(',').map(Number);montarPaleta();desenhar();};
document.addEventListener('DOMContentLoaded',()=>{
 barra=RadaiDicomToolbar.mount(get('ferramentas'),{tools:['pointer','pan','window','zoomOut','zoomIn','fit'],scope:get('visor'),
  onTool:k=>ferramenta=k,onAction:k=>k==='fit'?ajustar():aproximar(k==='zoomIn'?1.25:.8)});
});

function verFase(id){
 vista=id;
 get('fases').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.fase===id)));
 if(!pronta(id))enfileirar();
 desenhar();marcarNaCurva();mostrarNo3d();if(!rodando)corrigir();
}
function vizinha(passo){
 if(!fases.length)return;const i=fases.indexOf(vista);
 verFase(fases[i<0?0:(i+passo+fases.length)%fases.length]);
}
function tocar(liga){
 rodando=liga&&fases.length>1;ultimo=0;rumo=1;texto(get('tocar'),rodando?'Parar':'Tocar');get('tocar').setAttribute('aria-pressed',String(rodando));
 if(rodando){if(!fases.includes(vista))verFase(fases[0]);requestAnimationFrame(quadro);}else corrigir();
}
/* Só entram as fases que já chegaram: enquanto o resto carrega, o cine toca o que tem. */
function quadro(agora){
 if(!rodando)return;
 const passo=1000/Number(get('velocidade').value);
 if(!ultimo)ultimo=agora;
 if(agora-ultimo>=passo-2){
  ultimo=Math.max(ultimo+passo,agora-passo);
  const prontas=fases.filter(pronta);let i=prontas.indexOf(vista);
  if(prontas.length>1){
   if(get('volta').checked){if(i+rumo<0||i+rumo>=prontas.length)rumo=-rumo;i+=rumo;}else i=(i+1)%prontas.length;
   verFase(prontas[Math.max(0,i)]);pintadas++;
  }
 }
 requestAnimationFrame(quadro);
}
get('tocar').onclick=()=>tocar(!rodando);
document.addEventListener('visibilitychange',()=>{if(document.hidden&&rodando)tocar(false);});
document.addEventListener('keydown',e=>{
 if(!cine||e.defaultPrevented||e.ctrlKey||e.altKey||e.metaKey||[...document.querySelectorAll('dialog[open],[aria-modal=true]')].some(d=>d.checkVisibility({visibilityProperty:true,opacityProperty:true})))return;
 const a=e.target,nos=a.closest?.('.q4-visor'),campo=a.matches?.('input,select,textarea,summary,[contenteditable=true]')||a.id==='cena';
 if(campo||(a.matches?.('button,a[href]')&&!nos))return;
 const k=e.key;
 if(k===' '){if(a===get('tocar')||a.matches?.('#ferramentas button,#quadro3d button'))return;tocar(!rodando);}
 else if(k==='ArrowRight'||k==='ArrowLeft'){tocar(false);vizinha(k==='ArrowRight'?1:-1);}
 else if(k==='ArrowUp'||k==='ArrowDown')mover(plano,(k==='ArrowUp'?1:-1)*(e.shiftKey?10:1));
 else if(k==='Escape'&&document.querySelector('.q4-quadros.solo'))ampliar(null);
 else if(k==='PageUp'||k==='PageDown')mover(plano,k==='PageUp'?10:-10);
 else if(k.toLowerCase()==='l'&&cursor)ligar(...cursor);
 else return;
 e.preventDefault();
});

async function lerNodulos(){
 const dono=ficha,r=await fetch('/api/lung/4d/nodulos?'+new URLSearchParams({ficha,grupo:get('grupo').value}),{cache:'no-store'}),j=await r.json();
 if(dono===ficha&&r.ok)receber(j);
}
function receber(j){
 const antes=resultado;resultado=j;
 if(!j.nodulos.some(n=>n.id===escolhido))escolhido=j.nodulos[0]?.id||'';
 if(escolhido&&!antes?.nodulos.length)irAoNodulo();
 if(!antes?.nodulos.length&&j.nodulos.length)get('convite').hidden=true;
 for(const li of get('series').querySelectorAll('[data-serie]')){
  const r=j.fases[li.dataset.serie],velho=li.querySelector('[data-motivo]');velho?.remove();
  if(r?.estado==='falha'){const n=el('small');n.className='lung-nota aviso';n.dataset.motivo='';texto(n,...r.motivo);li.append(n);}
 }
 pintarFases();pintarNodulos();pintarItv();desenhar();avisar3d();habilitar();
}
/* O nódulo em cada fase. Contorno partido soma o volume, e o centro é o do conjunto. */
const linhas=id=>fases.map(f=>{
 const ps=(resultado?.fases[f]?.pecas||[]).filter(p=>p.nodulo===id),v=ps.reduce((s,p)=>s+p.volume_ml,0);
 return ps.length?{volume_ml:v,centro:[0,1,2].map(k=>v?ps.reduce((s,p)=>s+p.centro[k]*p.volume_ml,0)/v:ps[0].centro[k])}:null;});
function irAoNodulo(){
 const i=fases.indexOf(vista),l=linhas(escolhido),j=l[i]?i:l.findIndex(Boolean);if(j<0)return;
 if(j!==i&&!rodando)verFase(fases[j]);
 l[j].centro.forEach((mm,n)=>irPara(n,mm));
}
function pintarFases(){
 get('fases').classList.toggle('muitas',fases.length>12);get('fases').replaceChildren(...[...fases,...lista().filter(s=>cine?.series.includes(s.id)&&s.papel!=='fase').map(s=>s.id)].map(id=>{
  const s=dados.find(x=>x.id===id),b=el('button'),r=resultado?.fases[id];b.type='button';b.dataset.fase=id;
  if(s.papel==='fase')b.textContent=s.rotulo;else{texto(b,{media:'Média',completa:'Completa',projecao:'Projeção'}[s.papel]||'Outra');b.style.minWidth='62px';b.title=s.descricao||'';}
  b.classList.toggle('tem',!!r?.pecas.some(p=>p.nodulo));b.classList.toggle('vazia',!!r&&!r.pecas.some(p=>p.nodulo));
  if(r&&!r.pecas.some(p=>p.nodulo))b.title=r.estado==='falha'?dito(...r.motivo):frase('Fase sem contorno de nódulo');
  if(s.problema)b.title=dito(...s.problema);
  b.setAttribute('aria-pressed',String(id===vista));b.onclick=()=>{tocar(false);verFase(id);};return b;
 }));
 get('fases').setAttribute('aria-label',frase('Fases da respiração'));andamentoDaCarga();
}
async function agir(d){
 erro('');
 try{receber(await pedir({ficha,grupo:Number(get('grupo').value),...d}));return true;}catch(e){erro(e);return false;}
}
function pintarNodulos(){
 const caixa=get('nodulos');caixa.replaceChildren();
 const feitas=fases.filter(f=>resultado.fases[f]);
 for(const n of resultado.nodulos){
  const linha=el('div'),ponto=el('i'),nome=el('input'),ver=el('button'),pe=el('small');linha.className='q4-nodulo';linha.dataset.nodulo=n.id;
  linha.setAttribute('aria-current',String(n.id===escolhido));ponto.style.background=cor(n.id);
  nome.type='text';nome.maxLength=9;nome.value=nomeDe(n);nome.disabled=ativo;nome.setAttribute('aria-label',frase('Nome do nódulo'));nome.title=frase('Até 9 letras ou números');
  nome.onfocus=()=>{if(!n.nome)nome.select();};nome.onchange=async()=>{if(!await agir({acao:'nomear',nodulo:n.id,nome:nome.value}))nome.value=nomeDe(n);};
  nome.onkeydown=e=>{if(e.key==='Enter')nome.blur();};
  ver.type='button';texto(ver,'Ver');ver.onclick=()=>{escolhido=n.id;irAoNodulo();pintarNodulos();pintarItv();};
  texto(pe,'Contorno em %s de %s fases procuradas',[n.fases.length,feitas.length]);
  linha.append(ponto,nome,ver,pe);caixa.append(linha);
  if(n.duvidas.length){const w=el('small');w.className='aviso';texto(w,'A ligação entre as fases não é segura em %s. Confira se é o mesmo nódulo.',[n.duvidas.map(porcento).join(', ')]);linha.append(w);}
 }
 get('movimento').hidden=!escolhido;if(escolhido)pintarCurva();
}
/* Deslocamento do centro desde a primeira fase com contorno. A fase sem contorno interrompe a linha. */
function pintarCurva(){
 const svg=get('curva'),l=linhas(escolhido),base=l.find(Boolean),W=310,H=132,esq=26,alto=108,NS='http://www.w3.org/2000/svg';
 const x=i=>esq+6+i*(W-esq-24)/Math.max(1,fases.length-1),d=l.map(r=>r&&r.centro.map((c,k)=>c-base.centro[k]));
 const todos=d.filter(Boolean).flat(),teto=Math.max(2,Math.ceil(Math.max(...todos.map(Math.abs)))),y=v=>8+(teto-v)*(alto-8)/(2*teto);
 const por=(tag,a,t)=>{const e=document.createElementNS(NS,tag);for(const k in a)e.setAttribute(k,a[k]);if(t!=null)e.textContent=t;svg.append(e);return e;};
 svg.replaceChildren();svg.setAttribute('aria-label',frase('Movimento do nódulo, em mm'));
 l.forEach((r,i)=>{if(!r&&resultado.fases[fases[i]])por('rect',{x:x(i)-5,y:8,width:10,height:alto-8,fill:'var(--fundo-aviso)',stroke:'var(--borda-aviso)','stroke-dasharray':'2 2'});});
 for(const v of [teto,0,-teto]){por('line',{x1:esq,x2:W,y1:y(v),y2:y(v),stroke:'var(--line)'});por('text',{x:esq-3,y:y(v)+3,'text-anchor':'end',fill:'var(--text-muted)'},num(v,0));}
 const cada=Math.ceil(fases.length/5);
 fases.forEach((f,i)=>{if(i%cada===0||i===fases.length-1&&i%cada>cada/2)por('text',{x:x(i),y:H-8,'text-anchor':'middle',fill:'var(--text-muted)'},porcento(f));});
 por('line',{id:'agora',y1:4,y2:alto+2,stroke:'var(--text)','stroke-width':1.5});
 EIXOS.forEach(([,c,traco],k)=>{let caminho='',solto=true;d.forEach((r,i)=>{if(!r){solto=true;return;}caminho+=(solto?'M':'L')+x(i)+' '+y(r[k]);solto=false;});
  por('path',{d:caminho,fill:'none',stroke:'var('+c+')','stroke-width':2,'stroke-dasharray':traco});
  d.forEach((r,i)=>{if(r)por('circle',{cx:x(i),cy:y(r[k]),r:1.8,fill:'var('+c+')'});});});
 fases.forEach((f,i)=>{const z=por('rect',{x:x(i)-(W-esq)/fases.length/2,y:0,width:(W-esq)/fases.length,height:H,fill:'transparent'});z.style.cursor='pointer';z.onclick=()=>{tocar(false);verFase(f);};});
 svg._x=x;svg._d=d;
 const estado=(f,i)=>!l[i]&&resultado.fases[f]?.estado,semContorno=fases.filter((f,i)=>estado(f,i)&&estado(f,i)!=='falha'),falharam=fases.filter((f,i)=>estado(f,i)==='falha'),semArquivo=fases.filter(f=>resultado.fases[f]?.sem_arquivo);
 texto(get('falhas'),falharam.length?'A busca falhou: %s.':'',[falharam.map(porcento).join(', ')]);
 texto(get('semArquivo'),semArquivo.length?'Sem arquivo de contorno próprio: %s. O contorno destas fases vale para o ITV.':'',[semArquivo.map(porcento).join(', ')]);
 texto(get('lacunas'),semContorno.length?'Sem contorno deste nódulo: %s. A curva fica interrompida nelas.':'',semContorno.length?[semContorno.map(porcento).join(', ')]:[]);
 marcarNaCurva();corrigir();
}
function marcarNaCurva(){
 const svg=get('curva'),i=fases.indexOf(vista),m=svg.querySelector('#agora');if(!m||!svg._d||!escolhido)return;
 m.setAttribute('visibility',i<0?'hidden':'visible');if(i>=0){m.setAttribute('x1',svg._x(i));m.setAttribute('x2',svg._x(i));}
 const agora=svg._d[i],todos=svg._d.filter(Boolean),L=get('legenda');
 if(!L.childElementCount||L.dataset.de!==escolhido+resultado.revisao){
  L.replaceChildren();L.dataset.de=escolhido+resultado.revisao;
  const topo=(t)=>{const e=el('span');e.className='num fraco';texto(e,t);return e;};L.append(el('span'),el('span'),topo('nesta fase'),topo('amplitude'));
  EIXOS.forEach(([nome,c,traco],k)=>{const r=el('i'),t=el('span'),v=el('span'),a=el('b');r.style.borderColor='var('+c+')';r.style.borderTopStyle=traco==='0'?'solid':k===1?'dashed':'dotted';
   texto(t,nome);v.className=a.className='num';v.dataset.eixo=k;const vs=todos.map(x=>x[k]);a.textContent=num(Math.max(...vs)-Math.min(...vs));L.append(r,t,v,a);});
 }
 L.querySelectorAll('[data-eixo]').forEach(v=>{const x=agora?.[v.dataset.eixo];v.textContent=x==null?'·':Math.abs(x)<.05?num(0):num(Math.abs(x))+' '+frase(EIXOS[v.dataset.eixo][3][x>0?0:1]);});
}
/* De quem é cada marca da fase à vista: a pessoa troca, cria um nódulo novo ou diz que não é nódulo. */
function corrigir(){
 const c=get('corrigir'),pecas=resultado?.fases[vista]?.pecas||[];c.replaceChildren();if(!pecas.length||ativo)return;
 const t=el('p');t.className='fraco';texto(t,'Na fase %s, confira a quem pertence cada contorno. A suíte só sugere:',[porcento(vista)]);c.append(t);
 const adiante=el('label'),marca=el('input'),dizer=el('span');adiante.className='q4-linha';marca.type='checkbox';marca.id='emDiante';texto(dizer,'Valer também para as fases seguintes');adiante.append(marca,dizer);
 pecas.forEach(p=>{
  const l=el('label'),s=el('select'),v=el('span',num(p.volume_ml,2)+' mL');l.className='q4-linha';s.dataset.componente=p.componente;
  const opcao=(valor,nome,vals)=>{const o=el('option');vals?texto(o,nome,vals):o.textContent=nome;o.value=valor;s.append(o);};
  for(const n of resultado.nodulos){
   // O destino que já tem marca nesta fase aceita as duas: juntar o que o contorno partiu, ou trocar quem é quem.
   if(n.id!==p.nodulo&&pecas.some(q=>q!==p&&q.nodulo===n.id)){opcao('juntar|'+n.id,'Juntar com %s',[nomeDe(n)]);if(p.nodulo)opcao('trocar|'+n.id,'Trocar com %s',[nomeDe(n)]);}
   else opcao('|'+n.id,nomeDe(n));}
  opcao('|novo','Nódulo novo',[]);opcao('|','Não é nódulo',[]);
  s.value='|'+(p.nodulo||'');s.onchange=()=>{const [como,destino]=s.value.split('|');agir({acao:'associar',fase:vista,componente:p.componente,destino,trocar:como==='trocar',em_diante:marca.checked});};
  const alvo=el('button');alvo.type='button';texto(alvo,'Ver');alvo.onclick=()=>p.centro.forEach((mm,n)=>irPara(n,mm));
  l.append(s,v,alvo);c.append(l);
 });
 c.append(adiante);
}

function pintarItv(){
 const n=resultado.nodulos.find(x=>x.id===escolhido),forma=get('itvForma');forma.hidden=!n;
 if(n){
  texto(get('itvNodulo'),'Soma do %s, na série de referência.',[nomeDe(n)]);
  const l=linhas(n.id),pronto=resultado.itvs.find(v=>v.nodulo===n.id);
  get('itvFases').replaceChildren(...doExame().map(f=>{
   const b=el('button',porcento(f)),tem=!!l[fases.indexOf(f)];b.type='button';b.dataset.fase=f;b.disabled=!tem||ativo;b.classList.toggle('vazia',!tem);
   if(!tem)b.title=frase(resultado.fases[f]?'Fase sem contorno de nódulo':'Fase não procurada');
   b.setAttribute('aria-pressed',String(tem&&(!pronto||pronto.fases.includes(f))));b.onclick=()=>b.setAttribute('aria-pressed',String(b.getAttribute('aria-pressed')!=='true'));return b;}));
 }
 get('itvs').replaceChildren(...resultado.itvs.map(v=>{
  const quem=resultado.nodulos.find(x=>x.id===v.nodulo),cx=el('div'),t=el('p'),a=el('p'),onde=el('p'),tab=el('table'),r=el('p');cx.dataset.itv=v.nodulo;
  const forte=el('b');texto(forte,'ITV de %s: %s mL',[nomeDe(quem),num(v.volume_ml,2)]);t.append(forte);
  texto(a,'Amplitude: laterolateral %s mm, anteroposterior %s mm, craniocaudal %s mm. Margem: %s mm.',[...v.amplitude_mm.map(x=>num(x)),num(v.margem_mm)]);
  texto(onde,'Na série %s.',[dados.find(s=>s.id===v.alvo)?.descricao||'']);onde.className='fraco';
  const l=linhas(v.nodulo),cab=el('tr');['Fase','Volume, mL'].forEach(x=>{const e=el('th');texto(e,x);cab.append(e);});tab.append(cab);
  v.fases.forEach(f=>{const tr=el('tr'),vol=el('td'),p=l[fases.indexOf(f)];vol.textContent=p?num(p.volume_ml,2):'·';tr.append(el('td',porcento(f)),vol);tab.append(tr);});
  const d=el('details'),su=el('summary');texto(su,'Volume de cada fase');su.style.fontSize='13px';d.append(su,tab);
  r.className='q4-rascunho';texto(r,'Rascunho para revisão médica.');cx.append(t,a,onde);
  if(v.partes>1){const w=el('p');w.className='aviso';texto(w,'A soma ficou em %s pedaços: entre as fases marcadas o nódulo anda mais que o próprio tamanho. Marque mais fases.',[v.partes]);cx.append(w);}
  const w=el('p');w.className=v.fases.length<v.total?'aviso':'';w.dataset.fora='';w.textContent=somadas(v);cx.append(w);
  for(const [m,vals] of v.avisos){const x=el('p');x.className='aviso';texto(x,m,vals);cx.append(x);}
  cx.append(d,r);return cx;}));
 if(resultado.refazer_itv){const w=el('p');w.className='aviso';texto(w,'O nódulo mudou depois da soma. Monte o ITV de novo.');get('itvs').prepend(w);}
 get('gravar').hidden=!resultado.itvs.length;get('ressalva').textContent=ressalva();
}
const somadas=v=>[molde('Somadas %s de %s fases.',[v.fases.length,v.total]),...FORA.filter(([k])=>v.fora[k].length).map(([k,m])=>molde(m,[v.fora[k].map(porcento).join(', ')]))].join(' ');
/* O ITV que não soma todas as fases diz isso também ao lado do botão de gravar e na pergunta. */
function ressalvas(){return resultado.itvs.filter(v=>v.fases.length<v.total).map(v=>nomeDe(resultado.nodulos.find(n=>n.id===v.nodulo))+': '+somadas(v));}
const ressalva=()=>ressalvas().join(' ');
get('montar').onclick=async()=>{
 const outro=resultado.itvs.find(v=>v.alvo!==get('alvo').value);
 if(outro&&!await confirmar(molde('O arquivo do ITV vale para uma série só. Montar em outra tira o ITV já montado em %s. Continuar?',[dados.find(s=>s.id===outro.alvo)?.descricao||''])))return;
 // A fase sem contorno vai junto no pedido: ela aparece no resultado em vez de sumir em silêncio.
 const fs=[...get('itvFases').children].filter(b=>b.getAttribute('aria-pressed')==='true'||b.classList.contains('vazia')).map(b=>b.dataset.fase);
 agir({acao:'montar',nodulo:escolhido,fases:fs,margem:Number(get('margem').value)||0,alvo:get('alvo').value});
};
get('exportar').onclick=()=>executar({acao:'exportar',ficha,grupo:Number(get('grupo').value),com_as_fases:get('comFases').checked},frase('Gravar o ITV como RTSTRUCT ao lado da série de referência? É rascunho e precisa de revisão médica.')+' '+ressalva(),[],'quatrod.exportar','gravar',ressalvas());
get('abrirPasta').onclick=()=>pedir({acao:'abrir_pasta',ficha}).catch(erro);
get('contornos').onclick=()=>agir({acao:'contornos',ids:campos().ids,arquivos:Object.fromEntries([...document.querySelectorAll('[data-arquivos-de]')].filter(s=>s.value).map(s=>[s.dataset.arquivosDe,Number(s.value)]))}).then(ok=>{if(ok&&!resultado.nodulos.length)erro(Error(frase('Nenhum contorno de nódulo foi achado nas fases marcadas.')));});
get('rodar').onclick=()=>{
 const c=campos(),faltam=c.ids.filter(f=>!resultado?.fases[f]||resultado.fases[f].estado==='falha'),ids=faltam.length?faltam:c.ids;
 executar({acao:'4d',ficha,...c,ids,refazer:!faltam.length},faltam.length?'Procurar o nódulo nas fases marcadas? Fases: %s. Pode demorar, e dá para cancelar.':'As fases marcadas já foram procuradas. Procurar de novo? Fases: %s. As correções feitas nelas se perdem.',[ids.length],faltam.length?'quatrod.processar':'quatrod.refazer','processar');
};

/* O 3D só monta quando a pessoa clica. */
const assinatura3d=()=>resultado?JSON.stringify([fases.map(f=>resultado.fases[f]?.pecas.filter(p=>p.nodulo).map(p=>[p.componente,p.nodulo,p.volume_ml])),resultado.itvs.map(v=>[v.nodulo,v.volume_ml,v.margem_mm,v.fases])]):'';
function avisar3d(){
 const tem=!!resultado&&(resultado.nodulos.length>0),velho=tem&&montado!==assinatura3d();
 get('vazio3d').hidden=tem||!!montado;get('quadro3d').classList.toggle('velho',velho);get('atualizar3d').hidden=!velho;
 get('atualizar3d').disabled=montando;if(!montando)texto(get('atualizar3d'),'Clique para atualizar a reconstrução 3D');
}
async function montar3d(){
 if(montando)return;montando=true;avisar3d();
 const dono=ficha,assinatura=assinatura3d(),grupo=get('grupo').value,meshes=[],com=fases.filter(f=>resultado.fases[f]&&(resultado.fases[f].pecas.length||resultado.fases[f].pulmoes));
 const pegar=async extra=>{const r=await fetch('/api/lung/4d/malhas?'+new URLSearchParams({ficha,grupo,...extra}),{cache:'no-store'}),j=await r.json();if(!r.ok)throw Object.assign(Error(j.erro),{molde:j.erro_molde,valores:j.erro_valores});return j.malhas;};
 try{
  for(const [i,f] of com.entries()){
   texto(get('atualizar3d'),'Montando o 3D: fase %s de %s',[i+1,com.length]);
   for(const m of await pegar({fase:f})){
    const p=resultado.fases[f].pecas.find(x=>x.componente===m.peca);if(m.peca!=='pulmoes'&&!p?.nodulo)continue;
    meshes.push({roi:f+'|'+m.peca,color:p?corDe(p.nodulo):[120,165,210],geometry_revision:assinatura,vertices:m.vertices,faces:m.faces});}
  }
  for(const v of resultado.itvs)for(const m of await pegar({itv:v.nodulo}))meshes.push({roi:'itv|'+v.nodulo,color:[235,240,250],geometry_revision:assinatura,vertices:m.vertices,faces:m.faces});
  if(dono!==ficha)return;
  if(!cena){cena=RadaiContourScene.create(get('cena'));
   const pt=(document.documentElement.lang||'pt').startsWith('pt');
   [['ant','A','anterior'],['post','P','posterior'],['esq',pt?'E':'L','esquerda do paciente'],['dir',pt?'D':'R','direita do paciente'],['sup','S','superior'],['inf','I','inferior']].forEach(([k,l,dica])=>{const b=el('button',l);b.type='button';b.title=frase(dica);b.setAttribute('aria-label',b.title);b.onclick=()=>cena.view(k);get('vistas').append(b);});}
  cena.update({session:ficha,meshes});cena.ids=meshes.map(m=>m.roi);montado=assinatura;get('vistas').hidden=false;mostrarNo3d();
 }catch(e){erro(e);}finally{montando=false;avisar3d();}
}
function mostrarNo3d(){
 if(!cena||!montado)return;const f=fases.includes(vista)?vista:fases[0],a={};
 for(const id of cena.ids){const [de,peca]=id.split('|');a[id]=de==='itv'?.28:de!==f?0:peca==='pulmoes'?.2:1;}
 cena.opacidades(a);get('fase3d').textContent=porcento(f);
}
function limpar3d(){if(cena)cena.update({session:'',meshes:[]});montado='';get('vistas').hidden=true;get('fase3d').textContent='';}
get('atualizar3d').onclick=montar3d;

function campos(){return {ids:[...get('series').querySelectorAll('[name=incluir]:checked')].map(x=>x.value),
 sbrt:get('sbrt').value,protocolo:get('protocolo').value,esforco};}
tela.limpar=()=>{
 tocar(false);cine=null;fases=[];vista='';quadros=new Map();pesoQuadros=0;fila=[];emCurso=new Map();resultado=null;escolhido='';
 limpar3d();ampliar(null);get('retomar').hidden=true;get('convite').hidden=false;get('nodulos').replaceChildren();get('movimento').hidden=true;avisar3d();
 document.querySelector('main').classList.remove('aberto');
};
tela.podeTrocar=()=>!(resultado?.pendente||guardado?.pendente)||confirmar(frase('Abrir outro exame apaga os nomes, as correções e o ITV que ainda não foram gravados neste. Abrir outro?'));
get('retomar').onclick=()=>{const g=guardado;if(g&&!carregando){erro('');get('retomar').hidden=true;abrir(g);habilitar();}};
get('outraPasta').onclick=()=>get('lung_cartao').click();
/* As fases do cine e da curva são as marcadas. A que tem vão só toca. */
function escolherFases(){
 const marcadas=new Set([...get('series').querySelectorAll('[name=incluir]:checked,[name=ver]:checked')].map(x=>x.value));
 fases=doExame().filter(f=>marcadas.has(f));if(!fases.includes(vista)&&dados.find(s=>s.id===vista)?.papel==='fase')vista=fases[0]||cine.series[0];
}
tela.habilitar=()=>{
 const n=campos().ids.length;get('rodar').disabled=ativo||carregando||!ficha||!cine||!n;get('contornos').disabled=ativo||!cine;
 for(const id of ['montar','exportar','margem','alvo','sbrt','protocolo','grupo'])get(id).disabled=ativo;
 get('esforco').inert=ativo;get('series').inert=ativo;
};
tela.estado=d=>{
 const mostrar=ativo&&d.modo==='4d';get('andamento').hidden=!mostrar;get('andamento').max=d.total||1;get('andamento').value=d.feitas||0;
 const g=d.gravado?.ficha===ficha&&d.gravado,novo=g&&get('gravado').hidden;get('gravado').hidden=!g;if(g){get('gravadoArquivo').textContent=g.arquivo;get('gravadoPasta').textContent=g.pasta;if(novo)get('feito').scrollIntoView({block:'nearest'});}
 if(ficha&&resultado&&d.modo==='4d'&&d.revisao&&d.revisao!==resultado.revisao)lerNodulos();
};
tela.fim=()=>{if(resultado){pintarNodulos();pintarItv();}};
tela.render=()=>{
 const l=lista(),estudo=estudos.find(e=>String(e.grupo)===get('grupo').value),avisos=estudo?.avisos||[],nos=l.some(s=>s.papel==='fase'&&s.no_cine&&(s.contornos||[]).some(k=>k.nodulos.length)),soltas=!l.some(s=>s.marcada);
 document.querySelector('main').classList.add('aberto');get('grupoRow').hidden=estudos.length<2;
 get('avisos').hidden=!avisos.length;get('avisos').replaceChildren(...avisos.map(([m,v])=>{const p=el('p');texto(p,m,v);return p;}));
 tocar(false);limpar3d();if(!ativo){viu=false;texto(get('status'),'');texto(get('statusGravar'),'');get('gravado').hidden=true;}
 const ul=get('series');ul.replaceChildren();let papel='';
 l.forEach((s,i)=>{
  if(s.papel!==papel){papel=s.papel;const f=el('li');f.className='papel';texto(f,PAPEIS[papel]||'Outras séries');ul.append(f);}
  const li=el('li'),r=el('label'),nome=el('span',s.descricao||molde('Série %s',[s.numero||i+1]));
  if(s.papel==='fase'){const m=el('input');m.type='checkbox';const soVe=!!s.problema||soltas;m.name=soVe?'ver':'incluir';m.value=s.id;m.checked=soVe?s.no_cine:s.marcada;m.disabled=!s.no_cine;
   m.onchange=()=>{if(cine){tocar(false);escolherFases();pintarFases();verFase(vista);if(resultado){pintarNodulos();pintarItv();avisar3d();}}habilitar();};r.append(m);}
  r.append(nome);li.append(r);
  const nota=(par,aviso)=>{if(!par)return;const n=el('small');n.className='lung-nota'+(aviso?' aviso':'');texto(n,par[0],par[1]);li.append(n);};
  nota(['%s cortes',[s.cortes]]);nota(s.problema,true);nota(s.nota);
  const com=(s.contornos||[]).map((k,j)=>[k,j]).filter(([k])=>k.nodulos.length),nodulos=[...new Set(com.flatMap(([k])=>k.nodulos))];
  if(nodulos.length)nota(['Já tem o nódulo contornado: %s',[nodulos.join(', ')]]);
  if(com.length>1&&s.papel==='fase'){
   nota(['Há %s arquivos com o nódulo nesta fase. Sem escolha sua, vale o desenhado à mão; sem ele, o automático mais recente.',[com.length]],true);
   const e=el('select'),o=el('option');texto(o,'A suíte escolhe');o.value='';e.append(o);e.dataset.arquivosDe=s.id;e.setAttribute('aria-label',frase('Arquivo do nódulo'));
   com.forEach(([k,j])=>{const q=k.quando||'',x=el('option',[q.length>=12&&q.slice(6,8)+'/'+q.slice(4,6)+'/'+q.slice(0,4)+' '+q.slice(8,10)+':'+q.slice(10,12),frase(k.da_suite?'automático':'desenhado à mão'),k.nodulos.join(', ')].filter(Boolean).join(' · '));x.value=j;e.append(x);});li.append(e);}
  li.dataset.serie=s.id;ul.append(li);
 });
 const boas=l.filter(s=>s.regular),alvo=get('alvo'),sbrt=get('sbrt'),opcao=(s,i)=>{const o=el('option',(s.descricao||molde('Série %s',[s.numero||i+1]))+(s.passo_mm?' · '+num(s.passo_mm)+' mm':''));o.value=s.id;return o;};
 alvo.replaceChildren(...boas.map(opcao));const nao=el('option');texto(nao,'Não gravar');nao.value='';sbrt.replaceChildren(nao,...boas.map(opcao));
 cine=estudo?.cine?{de:estudo.cine.de_mm,ate:estudo.cine.ate_mm,passo:estudo.cine.passo_mm,niveis:estudo.cine.niveis,series:estudo.cine.series}:null;
 // O tórax completo é a série do planejamento; sem ele, a média. Série de outra referência espacial fica por último.
 const dentro=boas.filter(s=>cine?.series.includes(s.id)),melhor=dentro.filter(s=>s.papel==='completa').sort((a,b)=>a.passo_mm-b.passo_mm)[0]||dentro.find(s=>s.papel==='media')||dentro[0];if(melhor)alvo.value=melhor.id;
 get('semFases').hidden=!!cine;get('contornos').hidden=!nos;get('caixaSeries').open=!cine;get('caixaNodulos').hidden=get('caixaItv').hidden=!cine;document.querySelector('.q4-visor').hidden=!cine;
 resultado=null;escolhido='';montado='';
 if(cine){
  vista='';escolherFases();vista=fases[0]||cine.series[0];
  pos=cine.de.map((d,i)=>{const p=cine.passo[i];return d+Math.round((cine.ate[i]-d)/2/p)*p;});ajustar();
  janela=[-600,1500];get('janela').value='-600,1500';montarPaleta();pintarFases();medirTelas();verFase(vista);lerNodulos();
 }
 avisar3d();
};
document.addEventListener('DOMContentLoaded',()=>{if(window.radaiMiniEsforco)get('esforco').innerHTML=radaiMiniEsforco(0,esforco);});
'''
