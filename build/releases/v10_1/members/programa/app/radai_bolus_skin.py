"""Skin picking uses the visible physical ray hit, never a medical contour."""
import json

TEXT = {
 'pt-BR': ['Pintar pele','Apagar pintura','Girar','Limpar pintura','Gerar pela pintura','Diâmetro (mm)','Margem da caixa (mm)','Pinte a pele para definir a região. A pintura cria uma caixa; não altera contornos.','Pinte uma região da pele primeiro.','Aguarde a superfície terminar de carregar.','Limite de pintura atingido; apague uma parte ou gere a caixa.','Cobertura central','Ajustes automáticos','Espessura do corpo','Distância à pele','Diâmetro do canal'],
 'en': ['Paint skin','Erase paint','Rotate','Clear paint','Generate from paint','Diameter (mm)','Box margin (mm)','Paint the skin to select the region. Painting defines a box; it does not edit contours.','Paint a skin region first.','Wait for the surface to finish loading.','Paint limit reached; erase part of it or generate the box.','Central coverage','Automatic adjustments','Body thickness','Distance to skin','Channel diameter'],
 'es': ['Pintar piel','Borrar pintura','Girar','Limpiar pintura','Generar desde la pintura','Diámetro (mm)','Margen de la caja (mm)','Pinte la piel para seleccionar la región. La pintura define una caja; no modifica contornos.','Pinte primero una región de la piel.','Espere a que termine de cargar la superficie.','Límite de pintura alcanzado; borre una parte o genere la caja.','Cobertura central','Ajustes automáticos','Espesor del cuerpo','Distancia a la piel','Diámetro del canal'],
 'fr': ['Peindre la peau','Effacer la peinture','Tourner','Effacer tout','Générer depuis la peinture','Diamètre (mm)','Marge de la boîte (mm)','Peignez la peau pour sélectionner la région. La peinture définit une boîte ; elle ne modifie pas les contours.','Peignez d’abord une région de peau.','Attendez la fin du chargement de la surface.','Limite atteinte ; effacez une partie ou générez la boîte.','Couverture centrale','Ajustements automatiques','Épaisseur du corps','Distance à la peau','Diamètre du canal'],
 'de': ['Haut bemalen','Markierung radieren','Drehen','Markierung löschen','Aus Markierung erzeugen','Durchmesser (mm)','Boxrand (mm)','Markieren Sie die Hautregion. Die Markierung definiert eine Box und ändert keine Konturen.','Markieren Sie zuerst eine Hautregion.','Warten Sie, bis die Oberfläche geladen ist.','Markierungslimit erreicht; löschen Sie einen Teil oder erzeugen Sie die Box.','Zentrale Abdeckung','Automatische Anpassungen','Körperdicke','Hautabstand','Kanaldurchmesser'],
 'it': ['Dipingere la pelle','Cancellare la pittura','Ruotare','Cancella tutto','Genera dalla pittura','Diametro (mm)','Margine del riquadro (mm)','Dipinga la pelle per selezionare la regione. La pittura definisce un riquadro; non modifica i contorni.','Dipinga prima una regione cutanea.','Attenda il completamento del caricamento della superficie.','Limite raggiunto; cancelli una parte o generi il riquadro.','Copertura centrale','Regolazioni automatiche','Spessore del corpo','Distanza dalla pelle','Diametro del canale'],
 'pl': ['Maluj skórę','Wymaż zaznaczenie','Obróć','Wyczyść zaznaczenie','Generuj z zaznaczenia','Średnica (mm)','Margines pola (mm)','Pomaluj skórę, aby wybrać obszar. Zaznaczenie wyznacza pole i nie zmienia konturów.','Najpierw zaznacz obszar skóry.','Poczekaj na załadowanie powierzchni.','Osiągnięto limit; usuń część zaznaczenia lub wygeneruj pole.','Pokrycie środka','Automatyczne korekty','Grubość korpusu','Odległość od skóry','Średnica kanału'],
 'ar': ['تلوين الجلد','محو التلوين','تدوير','مسح التلوين','إنشاء من التلوين','القطر (مم)','هامش الصندوق (مم)','لوّن الجلد لتحديد المنطقة. يحدد التلوين صندوقًا ولا يغير الحدود.','لوّن منطقة من الجلد أولًا.','انتظر اكتمال تحميل السطح.','تم بلوغ حد التلوين؛ امحُ جزءًا أو أنشئ الصندوق.','التغطية المركزية','تعديلات تلقائية','سمك الجسم','المسافة عن الجلد','قطر القناة'],
 'bn': ['ত্বক রং করুন','রং মুছুন','ঘোরান','সব রং মুছুন','রং থেকে তৈরি করুন','ব্যাস (মিমি)','বাক্সের মার্জিন (মিমি)','অঞ্চল নির্বাচন করতে ত্বকে রং করুন। রং একটি বাক্স নির্ধারণ করে; কনট্যুর বদলায় না।','প্রথমে ত্বকের একটি অঞ্চল রং করুন।','পৃষ্ঠ লোড হওয়া পর্যন্ত অপেক্ষা করুন।','রঙের সীমায় পৌঁছেছে; কিছু অংশ মুছুন অথবা বাক্স তৈরি করুন।','কেন্দ্রীয় কভারেজ','স্বয়ংক্রিয় সমন্বয়','দেহের পুরুত্ব','ত্বক থেকে দূরত্ব','চ্যানেলের ব্যাস'],
 'ko': ['피부 칠하기','칠한 부분 지우기','회전','모두 지우기','칠한 영역으로 생성','직경 (mm)','상자 여백 (mm)','피부를 칠해 영역을 선택하세요. 칠하기는 상자를 정의하며 윤곽을 변경하지 않습니다.','먼저 피부 영역을 칠하세요.','표면 로딩이 끝날 때까지 기다리세요.','한도에 도달했습니다. 일부를 지우거나 상자를 생성하세요.','중앙 범위','자동 조정','본체 두께','피부와의 거리','채널 직경'],
 'zh-CN': ['涂画皮肤','擦除涂画','旋转','清空涂画','按涂画生成','直径（mm）','边框余量（mm）','涂画皮肤以选择区域。涂画用于确定边框，不修改轮廓。','请先涂画皮肤区域。','请等待表面加载完成。','已达涂画上限；请擦除部分内容或生成边框。','中心覆盖','自动调整','主体厚度','距皮肤距离','通道直径'],
 'ja': ['皮膚に描画','描画を消す','回転','すべて消去','描画から生成','直径 (mm)','ボックス余白 (mm)','皮膚を塗って領域を選びます。描画はボックスを定義し、輪郭は変更しません。','最初に皮膚領域を塗ってください。','表面の読み込み完了をお待ちください。','描画上限です。一部を消すかボックスを生成してください。','中央の範囲','自動調整','本体の厚さ','皮膚からの距離','チャンネル径'],
}

INCOMPLETE = {
 'pt-BR':'Região central incompleta: {n}/{total} canais. Faixa sem canal: até {gap} mm. Margem lateral: 10 mm. A peça não foi gerada.',
 'en':'Incomplete central region: {n}/{total} channels. Missing channel strip: up to {gap} mm. Lateral margin: 10 mm. The part was not generated.',
 'es':'Región central incompleta: {n}/{total} canales. Franja sin canal: hasta {gap} mm. Margen lateral: 10 mm. No se generó la pieza.',
 'fr':'Région centrale incomplète : {n}/{total} canaux. Bande sans canal : jusqu’à {gap} mm. Marge latérale : 10 mm. La pièce n’a pas été générée.',
 'de':'Unvollständiger Mittelbereich: {n}/{total} Kanäle. Bereich ohne Kanal: bis {gap} mm. Seitenrand: 10 mm. Das Teil wurde nicht erzeugt.',
 'it':'Regione centrale incompleta: {n}/{total} canali. Fascia senza canale: fino a {gap} mm. Margine laterale: 10 mm. Il pezzo non è stato generato.',
 'pl':'Niepełny obszar środkowy: {n}/{total} kanałów. Pas bez kanału: do {gap} mm. Margines boczny: 10 mm. Nie wygenerowano elementu.',
 'ar':'المنطقة المركزية غير مكتملة: {n}/{total} قناة. شريط دون قناة: حتى {gap} مم. الهامش الجانبي: 10 مم. لم يتم إنشاء القطعة.',
 'bn':'কেন্দ্রীয় অঞ্চল অসম্পূর্ণ: {n}/{total} চ্যানেল। চ্যানেলবিহীন অংশ: সর্বোচ্চ {gap} মিমি। পাশের মার্জিন: 10 মিমি। অংশটি তৈরি হয়নি।',
 'ko':'중앙 영역이 불완전합니다: {n}/{total}개 채널. 채널 없는 구간: 최대 {gap} mm. 측면 여백: 10 mm. 부품을 생성하지 않았습니다.',
 'zh-CN':'中心区域不完整：{n}/{total} 条通道。无通道条带：最多 {gap} mm。侧边余量：10 mm。未生成部件。',
 'ja':'中央領域が不完全です：{n}/{total} 本のチャンネル。チャンネルのない帯：最大 {gap} mm。側面余白：10 mm。部品は生成されませんでした。',
}
for _language in TEXT:
    TEXT[_language].append(INCOMPLETE[_language])

CSS = '''
.bo-skin-tools{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:8px 0}
.bo-skin-tools button{display:inline-flex;align-items:center;gap:5px}
.bo-skin-tools svg{width:17px;height:17px;fill:none;stroke:currentColor;stroke-width:1.7}
.bo-skin-tools label{font-size:11px;color:var(--muted,#91a3bb);display:flex;align-items:center;gap:4px}
.bo-skin-tools input{width:54px;background:var(--panel,#111a28);color:var(--text,#e7eef8);border:1px solid var(--line,#334155);border-radius:5px;padding:4px}
.bo-skin-tools .on{color:var(--mod-bolus,#9ce57c);border-color:currentColor}
.bo-skin-note{font-size:11px;color:var(--muted,#91a3bb);margin:3px 0 8px}
#bo-listar[hidden]{display:none!important}
'''

HTML = '''<div class="bo-skin-tools" translate="no" id="bo-skin-tools">
<button type="button" class="bo-bt2 on" data-skin-tool="rotate" data-skin-label="2"><svg viewBox="0 0 24 24"><path d="M19 8a8 8 0 1 0 1 7M19 3v6h-6"/></svg></button>
<button type="button" class="bo-bt2" data-skin-tool="paint" data-skin-label="0"><svg viewBox="0 0 24 24"><path d="m9 15 9-12 3 3-12 9M8 15c-5-2-2 5-6 6 8 1 8-4 6-6Z"/></svg></button>
<button type="button" class="bo-bt2" data-skin-tool="erase" data-skin-label="1"><svg viewBox="0 0 24 24"><path d="m3 14 10-11 9 8-9 11H9Zm6-7 9 8M13 22h9"/></svg></button>
<label><span data-skin-text="5"></span><input id="bo-skin-diameter" type="number" min="2" max="80" step="2" value="20"></label>
<label><span data-skin-text="6"></span><input id="bo-skin-margin" type="number" min="10" max="50" step="5" value="20"></label>
<button type="button" class="bo-bt2" id="bo-skin-clear" data-skin-label="3"><svg viewBox="0 0 24 24"><path d="M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7"/></svg></button>
<button type="button" class="bo-bt ui-verde" id="bo-skin-generate"><span data-skin-text="4"></span></button>
</div><div class="bo-skin-note" translate="no" data-skin-text="7"></div>'''

JS = r'''
var SKIN_TEXT = @SKIN_TEXT@;
function skinText(i){var lang=document.documentElement.lang||'pt-BR';return (SKIN_TEXT[lang]||SKIN_TEXT.en)[i]}
function skinTranslate(){
 document.querySelectorAll('[data-skin-text]').forEach(function(x){x.textContent=skinText(+x.dataset.skinText)});
 document.querySelectorAll('[data-skin-label]').forEach(function(x){x.title=skinText(+x.dataset.skinLabel);x.setAttribute('aria-label',x.title)});
 [['bo-skin-diameter',5],['bo-skin-margin',6]].forEach(function(x){el(x[0]).setAttribute('aria-label',skinText(x[1]))});
}
var SKIN={tool:'rotate',points:new Map(),hit:null,painting:false,series:'',pending:false};
function boSkinReset(){SKIN.points.clear();SKIN.hit=null;SKIN.painting=false;SKIN.series=''}
function boSkinPoint(m,cam,x,y){
 var ix=Math.max(0,Math.min(m.W-1,Math.round(x))),iy=Math.max(0,Math.min(m.H-1,Math.round(y))),depth=m.pp[iy*m.W+ix];
 if(depth<0)return null;
 var u=(ix-m.W/2)*m.escala,v=(m.H/2-iy)*m.escala;
 return [0,1,2].map(function(a){return m.C[a]+cam.right[a]*u+cam.up[a]*v+cam.dir[a]*(depth-m.diag)})
}
function boSkinOverlay(){
 var hit=SKIN.hit;if(!hit||hit.series!==BO.b)return;
 var m=hit.m,c=hit.cam,canvas=el('bo-c3d'),g=canvas.getContext('2d');g.putImageData(hit.base,0,0);
 g.fillStyle='rgba(249,120,109,.78)';
 SKIN.points.forEach(function(p){
  var q=p.map(function(v,a){return v-m.C[a]}),x=m.W/2+q.reduce(function(v,n,a){return v+n*c.right[a]},0)/m.escala,
   y=m.H/2-q.reduce(function(v,n,a){return v+n*c.up[a]},0)/m.escala;
  if(x<0||y<0||x>=m.W||y>=m.H)return;
  var front=boSkinPoint(m,c,x,y);if(!front||Math.hypot(front[0]-p[0],front[1]-p[1],front[2]-p[2])>3)return;
  g.beginPath();g.arc(x,y,Math.max(1,1.7/m.escala),0,Math.PI*2);g.fill();
 });
}
function boSkinRendered(canvas,m,cena,cam){
 if(canvas.id!=='bo-c3d'||!BO.corpo)return;
 SKIN.hit={m:m,cam:cam,base:canvas.getContext('2d').getImageData(0,0,m.W,m.H),series:BO.b};boSkinOverlay();
}
function skinPaint(ev){
 var hit=SKIN.hit,canvas=el('bo-c3d');if(!hit||hit.series!==BO.b||BO.gerando){msg(skinText(9));return}
 var box=canvas.getBoundingClientRect(),m=hit.m,c=hit.cam,x=(ev.clientX-box.left)*m.W/box.width,y=(ev.clientY-box.top)*m.H/box.height;
 var diameter=Math.max(2,Math.min(80,+el('bo-skin-diameter').value||20)),radius=diameter/(2*m.escala),centre=boSkinPoint(m,c,x,y);
 if(!centre)return;
 if(SKIN.tool==='erase'){
  SKIN.points.forEach(function(p,k){if(Math.hypot(p[0]-centre[0],p[1]-centre[1],p[2]-centre[2])<=diameter/2+1.7)SKIN.points.delete(k)});
 }else{
  var step=Math.max(1,1.5/m.escala);
  for(var yy=y-radius;yy<=y+radius;yy+=step)for(var xx=x-radius;xx<=x+radius;xx+=step){
   if(Math.hypot(xx-x,yy-y)>radius||xx<0||yy<0||xx>=m.W||yy>=m.H)continue;
   var p=boSkinPoint(m,c,xx,yy);if(!p||Math.hypot(p[0]-centre[0],p[1]-centre[1],p[2]-centre[2])>diameter*.65)continue;
   if(SKIN.points.size>=20000){msg(skinText(10));break}
   SKIN.points.set(p.map(function(n){return Math.round(n/1.5)}).join(':'),p);
  }
 }
 if(!SKIN.pending){SKIN.pending=true;requestAnimationFrame(function(){SKIN.pending=false;boSkinOverlay()})}
}
document.querySelectorAll('[data-skin-tool]').forEach(function(bt){bt.onclick=function(){
 SKIN.tool=bt.dataset.skinTool;SKIN.painting=false;
 document.querySelectorAll('[data-skin-tool]').forEach(function(b){b.classList.toggle('on',b===bt);b.setAttribute('aria-pressed',b===bt?'true':'false')});
 el('bo-c3d').style.cursor=SKIN.tool==='rotate'?'grab':'crosshair';
}});
var skinCanvas=el('bo-c3d');
skinCanvas.addEventListener('pointerdown',function(ev){if(SKIN.tool==='rotate')return;ev.preventDefault();ev.stopImmediatePropagation();if(ev.button!==0)return;SKIN.painting=true;SKIN.series=BO.b;skinCanvas.setPointerCapture(ev.pointerId);skinPaint(ev)},true);
skinCanvas.addEventListener('pointermove',function(ev){if(!SKIN.painting)return;ev.preventDefault();ev.stopImmediatePropagation();if(SKIN.series!==BO.b){SKIN.painting=false;return}skinPaint(ev)},true);
['pointerup','pointercancel','lostpointercapture'].forEach(function(name){skinCanvas.addEventListener(name,function(ev){if(!SKIN.painting)return;SKIN.painting=false;ev.preventDefault();ev.stopImmediatePropagation()},true)});
skinCanvas.addEventListener('wheel',function(ev){
 if(SKIN.painting){ev.preventDefault();ev.stopImmediatePropagation();return}
 if(!ev.ctrlKey||SKIN.tool==='rotate')return;ev.preventDefault();ev.stopImmediatePropagation();
 el('bo-skin-diameter').value=Math.max(2,Math.min(80,(+el('bo-skin-diameter').value||20)+(ev.deltaY<0?2:-2)));
},{capture:true,passive:false});
skinCanvas.addEventListener('dblclick',function(ev){if(SKIN.tool!=='rotate'){ev.preventDefault();ev.stopImmediatePropagation()}},true);
el('bo-skin-clear').onclick=function(){SKIN.points.clear();boSkinOverlay()};
el('bo-skin-generate').onclick=function(){
 if(BO.gerando||!BO.meta)return;if(!SKIN.points.size){msg(skinText(8));return}
 var lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity],margin=Math.max(10,Math.min(50,+el('bo-skin-margin').value||20));
 SKIN.points.forEach(function(p){p.forEach(function(v,a){lo[a]=Math.min(lo[a],v-1.7);hi[a]=Math.max(hi[a],v+1.7)})});
 var extent=BO.meta.extensao||BO.meta.forma.map(function(n,a){return(n-1)*BO.meta.esp[a]});
 var next={};['x','y','z'].forEach(function(k,a){next[k+'0']=Math.max(0,lo[a]-margin);next[k+'1']=Math.min(extent[a],hi[a]+margin)});
 function cut(a){return Math.max(0,Math.min(BO.meta.forma[a]-1,Math.round((lo[a]+hi[a])/2/BO.meta.esp[a])))}
 BO.caixa=next;BO.idx={ax:cut(2),co:cut(1),sa:cut(0)};
 PLANOS.forEach(prepararPlano);desenharCaixas();desenharE(1);
 el(pecaAtual()==='aplicador'?'bo-ap-gerar':'bo-gerar').click();
};
skinTranslate();new MutationObserver(skinTranslate).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
'''


def js():
    return JS.replace('@SKIN_TEXT@', json.dumps(TEXT, ensure_ascii=True))
