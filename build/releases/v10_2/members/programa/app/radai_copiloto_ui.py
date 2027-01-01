"""Bloco Copiloto da coluna da direita: medidas de cada nódulo de pulmão, nas 12 línguas."""
LANGS = ("pt-BR", "en", "es", "de", "fr", "it", "pl", "ja", "zh-CN", "ar", "ko", "bn")

_ROWS = {
    "cop": "Copiloto|Copilot|Copiloto|Copilot|Copilote|Copilota|Kopilot|コパイロット|副驾驶|المساعد|코파일럿|কোপাইলট",
    "copNone": "sem nódulo a medir|no nodule to measure|sin nódulo que medir|kein Rundherd zu messen|aucun nodule à mesurer|nessun nodulo da misurare|brak guzka do pomiaru|計測できる結節なし|没有可测量的结节|لا توجد عقيدة للقياس|측정할 결절 없음|মাপার মতো নোডিউল নেই",
    "copOne": "1 nódulo|1 nodule|1 nódulo|1 Rundherd|1 nodule|1 nodulo|1 guzek|結節 1個|1个结节|عقيدة واحدة|결절 1개|১টি নোডিউল",
    "copMany": "{n} nódulos|{n} nodules|{n} nódulos|{n} Rundherde|{n} nodules|{n} noduli|guzki: {n}|結節 {n}個|{n}个结节|العقيدات: {n}|결절 {n}개|{n}টি নোডিউল",
    "copBusy": "Medindo os nódulos…|Measuring the nodules…|Midiendo los nódulos…|Rundherde werden gemessen…|Mesure des nodules…|Misurazione dei noduli…|Pomiar guzków…|結節を計測中…|正在测量结节…|جارٍ قياس العقيدات…|결절 측정 중…|নোডিউল মাপা হচ্ছে…",
    "copFail": "Não foi possível medir os nódulos.|The nodules could not be measured.|No se pudieron medir los nódulos.|Die Rundherde konnten nicht gemessen werden.|Les nodules n’ont pas pu être mesurés.|Non è stato possibile misurare i noduli.|Nie udało się zmierzyć guzków.|結節を計測できませんでした。|未能测量结节。|تعذر قياس العقيدات.|결절을 측정하지 못했습니다.|নোডিউল মাপা যায়নি।",
    "copOld": "O contorno mudou.|The contour changed.|El contorno cambió.|Die Kontur wurde geändert.|Le contour a changé.|Il contorno è cambiato.|Kontur się zmienił.|輪郭が変わりました。|轮廓已更改。|تغيّر الحد المرسوم.|윤곽이 바뀌었습니다.|কনট্যুর বদলেছে।",
    "copAgain": "Medir de novo|Measure again|Medir de nuevo|Neu messen|Mesurer à nouveau|Misura di nuovo|Zmierz ponownie|再計測|重新测量|القياس مرة أخرى|다시 측정|আবার মাপুন",
    "copPrev": "Nódulo anterior|Previous nodule|Nódulo anterior|Voriger Rundherd|Nodule précédent|Nodulo precedente|Poprzedni guzek|前の結節|上一个结节|العقيدة السابقة|이전 결절|আগের নোডিউল",
    "copNext": "Próximo nódulo|Next nodule|Nódulo siguiente|Nächster Rundherd|Nodule suivant|Nodulo successivo|Następny guzek|次の結節|下一个结节|العقيدة التالية|다음 결절|পরের নোডিউল",
    "copGo": "Ver nos três planos|Show in the three planes|Ver en los tres planos|In den drei Ebenen zeigen|Voir dans les trois plans|Mostra nei tre piani|Pokaż w trzech płaszczyznach|3断面で表示|在三个平面中查看|عرض في المستويات الثلاثة|세 평면에서 보기|তিনটি তলে দেখুন",
    "copNodule": "Nódulo {n}|Nodule {n}|Nódulo {n}|Rundherd {n}|Nodule {n}|Nodulo {n}|Guzek {n}|結節 {n}|结节 {n}|العقيدة {n}|결절 {n}|নোডিউল {n}",
    "copAxes": "Maior eixo e perpendicular|Longest axis and perpendicular|Eje mayor y perpendicular|Längste Achse und senkrecht dazu|Grand axe et perpendiculaire|Asse maggiore e perpendicolare|Najdłuższa oś i prostopadła|長径と直交径|最长径与垂直径|أطول محور والعمودي عليه|장축과 직교 축|দীর্ঘতম অক্ষ ও লম্ব অক্ষ",
    "copExtent": "Extensão lateral, AP e craniocaudal|Lateral, AP and craniocaudal extent|Extensión lateral, AP y craneocaudal|Ausdehnung lateral, AP und kraniokaudal|Étendue latérale, AP et craniocaudale|Estensione laterale, AP e craniocaudale|Wymiar boczny, AP i czaszkowo-ogonowy|左右・前後・頭尾の広がり|左右、前后、头足范围|الامتداد الجانبي والأمامي الخلفي والرأسي الذيلي|좌우, 전후, 두미 범위|পার্শ্বীয়, AP ও ক্রেনিওকডাল বিস্তার",
    "copVolume": "Volume|Volume|Volumen|Volumen|Volume|Volume|Objętość|体積|体积|الحجم|부피|আয়তন",
    "copPlace": "Posição|Location|Posición|Lage|Position|Posizione|Położenie|位置|位置|الموضع|위치|অবস্থান",
    "copFissure": "junto à cissura|next to the fissure|junto a la cisura|an der Fissur|contre la scissure|vicino alla scissura|przy szczelinie|葉間裂に近接|邻近叶间裂|بجوار الشق|엽간열 인접|ফিশারের পাশে",
    "copSurface": "Superfície do pulmão|Lung surface|Superficie del pulmón|Lungenoberfläche|Surface du poumon|Superficie del polmone|Powierzchnia płuca|肺表面|肺表面|سطح الرئة|폐 표면|ফুসফুসের পৃষ্ঠ",
    "copArtery": "Artéria mais próxima|Nearest artery|Arteria más cercana|Nächste Arterie|Artère la plus proche|Arteria più vicina|Najbliższa tętnica|最も近い動脈|最近的动脉|أقرب شريان|가장 가까운 동맥|নিকটতম ধমনি",
    "copVein": "Veia mais próxima|Nearest vein|Vena más cercana|Nächste Vene|Veine la plus proche|Vena più vicina|Najbliższa żyła|最も近い静脈|最近的静脉|أقرب وريد|가장 가까운 정맥|নিকটতম শিরা",
    "copAirway": "Via aérea mais próxima|Nearest airway|Vía aérea más cercana|Nächster Atemweg|Voie aérienne la plus proche|Via aerea più vicina|Najbliższe drogi oddechowe|最も近い気道|最近的气道|أقرب مجرى هوائي|가장 가까운 기도|নিকটতম শ্বাসনালি",
    "copTouch": "encosta|touching|en contacto|berührt|au contact|a contatto|styka się|接触|相接触|ملامس|접촉|লেগে আছে",
    "copOver": "mais de {v}|more than {v}|más de {v}|mehr als {v}|plus de {v}|oltre {v}|ponad {v}|{v}超|超过{v}|أكثر من {v}|{v} 초과|{v}-এর বেশি",
    "copCaliber": "calibre {v}|caliber {v}|calibre {v}|Kaliber {v}|calibre {v}|calibro {v}|średnica {v}|径 {v}|管径 {v}|القطر {v}|직경 {v}|ব্যাস {v}",
    "copRight": "Pulmão direito|Right lung|Pulmón derecho|Rechte Lunge|Poumon droit|Polmone destro|Płuco prawe|右肺|右肺|الرئة اليمنى|오른쪽 폐|ডান ফুসফুস",
    "copLeft": "Pulmão esquerdo|Left lung|Pulmón izquierdo|Linke Lunge|Poumon gauche|Polmone sinistro|Płuco lewe|左肺|左肺|الرئة اليسرى|왼쪽 폐|বাম ফুসফুস",
    "cop_lung_upper_lobe_right": "Lobo superior direito|Right upper lobe|Lóbulo superior derecho|Rechter Oberlappen|Lobe supérieur droit|Lobo superiore destro|Płat górny prawy|右上葉|右肺上叶|الفص العلوي الأيمن|우상엽|ডান উপরের লোব",
    "cop_lung_middle_lobe_right": "Lobo médio|Middle lobe|Lóbulo medio|Mittellappen|Lobe moyen|Lobo medio|Płat środkowy|中葉|右肺中叶|الفص الأوسط|우중엽|মাঝের লোব",
    "cop_lung_lower_lobe_right": "Lobo inferior direito|Right lower lobe|Lóbulo inferior derecho|Rechter Unterlappen|Lobe inférieur droit|Lobo inferiore destro|Płat dolny prawy|右下葉|右肺下叶|الفص السفلي الأيمن|우하엽|ডান নিচের লোব",
    "cop_lung_upper_lobe_left": "Lobo superior esquerdo|Left upper lobe|Lóbulo superior izquierdo|Linker Oberlappen|Lobe supérieur gauche|Lobo superiore sinistro|Płat górny lewy|左上葉|左肺上叶|الفص العلوي الأيسر|좌상엽|বাম উপরের লোব",
    "cop_lung_lower_lobe_left": "Lobo inferior esquerdo|Left lower lobe|Lóbulo inferior izquierdo|Linker Unterlappen|Lobe inférieur gauche|Lobo inferiore sinistro|Płat dolny lewy|左下葉|左肺下叶|الفص السفلي الأيسر|좌하엽|বাম নিচের লোব",
    "copMiss": "Falta neste caso: {l}.|Missing in this case: {l}.|Falta en este caso: {l}.|Fehlt in diesem Fall: {l}.|Absent de ce cas : {l}.|Manca in questo caso: {l}.|Brak w tym przypadku: {l}.|この症例にないもの：{l}。|本病例缺少：{l}。|غير موجود في هذه الحالة: {l}.|이 증례에 없음: {l}.|এই কেসে নেই: {l}।",
    "copUnread": "Contorno que não pôde ser lido: {l}.|Contour that could not be read: {l}.|Contorno que no se pudo leer: {l}.|Nicht lesbare Kontur: {l}.|Contour illisible : {l}.|Contorno non leggibile: {l}.|Kontur, którego nie udało się odczytać: {l}.|読み取れなかった輪郭：{l}。|无法读取的轮廓：{l}。|حد مرسوم تعذرت قراءته: {l}.|읽을 수 없는 윤곽: {l}.|যে কনট্যুর পড়া যায়নি: {l}।",
    "cop_l_nodulo": "nódulo|nodule|nódulo|Rundherd|nodule|nodulo|guzek|結節|结节|العقيدة|결절|নোডিউল",
    "cop_l_pulmao": "pulmões|lungs|pulmones|Lungen|poumons|polmoni|płuca|肺|肺|الرئتان|폐|ফুসফুস",
    "cop_l_lobos": "lobos|lobes|lóbulos|Lappen|lobes|lobi|płaty|肺葉|肺叶|الفصوص|폐엽|লোব",
    "cop_l_arteria": "artérias|arteries|arterias|Arterien|artères|arterie|tętnice|動脈|动脉|الشرايين|동맥|ধমনি",
    "cop_l_veia": "veias|veins|venas|Venen|veines|vene|żyły|静脈|静脉|الأوردة|정맥|শিরা",
    "cop_l_via": "vias aéreas|airways|vías aéreas|Atemwege|voies aériennes|vie aeree|drogi oddechowe|気道|气道|المجاري الهوائية|기도|শ্বাসনালি",
    "copSmall": "Pontos com menos de 3 mm ficam fora.|Spots smaller than 3 mm are left out.|Los puntos de menos de 3 mm quedan fuera.|Punkte unter 3 mm bleiben unberücksichtigt.|Les points de moins de 3 mm sont écartés.|I punti sotto i 3 mm sono esclusi.|Punkty poniżej 3 mm są pominięte.|3 mm未満の点は除外。|小于3 mm的点不计入。|تُستبعد النقاط الأصغر من 3 مم.|3 mm 미만의 점은 제외됩니다.|৩ মিমি-র ছোট বিন্দু বাদ দেওয়া হয়।",
    "copDraft": "Rascunho para revisão médica.|Draft for physician review.|Borrador para revisión médica.|Entwurf zur ärztlichen Prüfung.|Brouillon à vérifier par le médecin.|Bozza per revisione medica.|Szkic do weryfikacji przez lekarza.|医師の確認が必要な下書きです。|草稿，须经医生审核。|مسودة لمراجعة الطبيب.|의사 검토용 초안입니다.|চিকিৎসকের পর্যালোচনার জন্য খসড়া।",
}


def extend(text):
    for chave, linha in _ROWS.items():
        for lang, valor in zip(LANGS, linha.split("|"), strict=True):
            text[lang][chave] = valor


CSS = r"""
.rce-cop{flex:none;max-height:64%;display:flex;flex-direction:column;min-height:0;border-top:1px solid var(--line-strong,#2b3c56);color:var(--text,#dce8fa);font-size:12px;font-variant-numeric:tabular-nums lining-nums}
.rce-cop:only-child,.rce-cop[data-so=true]{max-height:100%;border-top:0}
.rce-cop button{font:inherit;color:inherit;border:0;background:none;margin:0;padding:0;cursor:pointer;text-align:start;border-radius:6px;transition:background-color 120ms ease}
.rce-cop button:focus-visible{outline:2px solid var(--accent,#4da3ff);outline-offset:-2px}
.cop-topo{flex:none;display:flex;align-items:center}
.rce-cop .cop-abre{flex:1;min-width:0;display:flex;align-items:center;gap:7px;min-height:36px;padding:0 10px;font-size:13px}
.cop-abre b{font-weight:600}.cop-abre span{color:var(--text-muted,#9fb8d5);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.cop-abre svg{flex:none;width:11px;height:11px;margin-inline-start:auto;transition:transform 160ms cubic-bezier(.23,1,.32,1)}
.cop-abre[aria-expanded=false] svg{transform:rotate(180deg)}
.rce-cop .cop-bt{flex:none;width:30px;height:30px;display:grid;place-items:center;color:var(--text-muted,#9fb8d5)}
.cop-bt svg{width:12px;height:12px}
.rce-cop button:hover{background:color-mix(in srgb,var(--text,#dce8fa) 8%,transparent)}
.cop-corpo{min-height:0;overflow:auto;scrollbar-width:thin;padding:0 10px 6px}
.cop-qual{display:flex;align-items:center;gap:2px;margin:0 -6px 2px}
.rce-cop .cop-vai{flex:1;min-width:0;display:flex;align-items:center;gap:7px;min-height:30px;padding:3px 6px;font-size:14px;font-weight:600}
.cop-vai svg,.cop-linha svg{flex:none;width:13px;height:13px;color:var(--accent,#4da3ff)}
.cop-vai span{flex:none;white-space:nowrap}
.cop-vai small{font-size:12px;font-weight:400;color:var(--text-muted,#9fb8d5);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
[dir=rtl] .cop-seta svg{transform:scaleX(-1)}
.rce-cop .cop-linha{width:calc(100% + 12px);margin:0 -6px;box-sizing:border-box;display:grid;grid-template-columns:minmax(0,1fr) 13px;align-items:center;gap:0 6px;padding:2px 6px;line-height:16px}
.cop-linha small{grid-column:1/-1;font-size:11px;color:var(--text-muted,#9fb8d5)}
.cop-linha b{font-size:13px;font-weight:500;overflow-wrap:anywhere}
.cop-linha b[data-toca=true]{color:var(--aviso,#E8A33D)}
.cop-aviso{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;margin:0 0 6px;padding:7px 9px;border:1px solid var(--aviso,#E8A33D);border-radius:8px;line-height:16px}
.cop-aviso span{flex:1 1 100px}
.rce-cop .cop-aviso button{min-height:28px;padding:0 9px;border:1px solid var(--line-strong,#2b3c56)}
.cop-linhas[data-velho=true]{opacity:.5}
.cop-pe{margin:7px 0 0;padding-top:7px;border-top:1px solid var(--line,#1f2e44);font-size:11px;line-height:15px;color:var(--text-muted,#9fb8d5)}.cop-pe p{margin:0}
.cop-rascunho{flex:none;margin:0;padding:6px 10px 8px;border-top:1px solid var(--line,#1f2e44);font-size:11px;line-height:14px;color:var(--text-muted,#9fb8d5)}
@media(prefers-reduced-motion:reduce){.rce-cop *{transition:none!important}}
"""

JS = r"""
  // keep: a coluna segue aberta nos cortes depois que o médico pediu para ver o nódulo ou o vizinho dele.
  const cop={open:false,keep:false,data:null,key:null,asked:null,cur:0,running:false,failed:false,abort:null},copBox=node('section','rce-cop');
  try{cop.open=localStorage.getItem('radai.editor.copiloto')==='1'}catch(_){}
  copBox.hidden=true;copBox.setAttribute('aria-label',t('cop'));
  const COP_ICON={seta:'<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2 4l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
   antes:'<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M7.5 2l-4 4 4 4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
   depois:'<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M4.5 2l4 4-4 4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
   mira:'<svg viewBox="0 0 14 14" aria-hidden="true"><circle cx="7" cy="7" r="3.6" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="M7 .8v3M7 10.2v3M.8 7h3M10.2 7h3" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>'};
  const copRois=papel=>(E.session?.rois||[]).filter(r=>r.lung===papel).map(r=>r.id);
  const copKey=()=>(E.session?.rois||[]).filter(r=>r.lung).map(r=>[r.id,r.lung,r.geometry].join(':')).join();
  function copShown(camera){
   const has=copRois('nodulo').length>0;if(!has||nv.open||camera)cop.keep=false;
   return has&&(camera?!E.study3d:cop.keep);
  }
  function copReset(){cop.abort?.abort();Object.assign(cop,{data:null,key:null,asked:null,cur:0,running:false,failed:false,abort:null});}
  async function copMeasure(){
   if(cop.running||E.closed||!E.session)return;
   const key=copKey(),session=E.session.session,abort=new AbortController();
   Object.assign(cop,{running:true,failed:false,asked:key,abort});paintCop();
   let data=null;
   try{
    const r=await fetch('/api/contour-edit/copilot',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({s:session,csrf:E.session.csrf}),signal:abort.signal});
    data=await r.json();if(!r.ok||data.error)data=null;
   }catch(_){data=null}
   if(cop.abort!==abort||E.closed)return;
   cop.running=false;cop.abort=null;
   if(data){cop.data=data;cop.key=key;cop.cur=Math.min(cop.cur,Math.max(0,data.nodulos.length-1));}else cop.failed=true;
   paintCop();
  }
  // Leva os cortes ao ponto. Do 3D, a tela passa aos cortes e a coluna fica.
  function copGo(lps,papel,roi){
   if(!lps||E.busy||hasDrag()||!E.initialReady)return;
   cop.keep=true;if(E.sceneEnabled)showScene(false);else syncDock();
   const ids=roi?[roi]:copRois(papel);ids.forEach(id=>E.visible.add(id));
   consume(E.session);E.lit=new Set(ids);E.sceneViewer?.center(lps);goTo(lps);
  }
  function copNear(v,limit){
   if(!v)return null;const far=v.distancia_mm==null||v.distancia_mm>limit;
   const text=far?copyText('copOver',{v:nvMM(limit)}):v.contato?t('copTouch'):nvMM(v.distancia_mm);
   return {far,touch:!far&&v.contato,text:text+(!far&&v.calibre?' · '+copyText('copCaliber',{v:nvMM(v.calibre)}):'')};
  }
  function copLine(label,text,touch,go){
   const row=node(go?'button':'div','cop-linha'),value=node('b','',text);
   if(touch)value.dataset.toca='true';row.append(node('small','',t(label)),value);
   if(go){row.type='button';row.title=t('copGo');row.insertAdjacentHTML('beforeend',COP_ICON.mira);row.onclick=go;}
   return row;
  }
  function copIcon(label,icon,cls,go){const b=node('button','cop-bt '+cls);b.type='button';b.title=t(label);b.setAttribute('aria-label',t(label));b.innerHTML=icon;b.onclick=go;return b;}
  function copWarn(text){
   const box=node('div','cop-aviso'),again=node('button','',t('copAgain'));again.type='button';again.onclick=copMeasure;
   box.setAttribute('role','status');box.append(node('span','',text),again);return box;
  }
  function copStep(n){const all=cop.data.nodulos;cop.cur=(cop.cur+n+all.length)%all.length;paintCop(n<0?'.cop-antes':'.cop-depois');}
  function paintCop(focus){
   if(copBox.hidden)return;
   const had=focus||(copBox.contains(document.activeElement)&&document.activeElement.className?'.'+document.activeElement.className.trim().split(/\s+/).pop():''),scroll=copBox.querySelector('.cop-corpo')?.scrollTop||0;
   const list=cop.data?.nodulos,count=list&&list.length,old=!!cop.data&&!cop.running&&cop.key!==copKey();
   const summary=cop.running?t('copBusy'):old?t('copOld'):!list?(cop.failed?t('copFail'):''):!count?t('copNone'):count===1?t('copOne'):copyText('copMany',{n:nvDigits(count)});
   const top=node('div','cop-topo'),toggle=node('button','cop-abre');toggle.type='button';toggle.setAttribute('aria-expanded',String(cop.open));
   toggle.append(node('b','',t('cop')),node('span','',summary?'· '+summary:''));toggle.insertAdjacentHTML('beforeend',COP_ICON.seta);
   toggle.onclick=()=>{cop.open=!cop.open;try{localStorage.setItem('radai.editor.copiloto',cop.open?'1':'0')}catch(_){}paintCop();};
   top.append(toggle);if(cop.keep&&!E.sceneEnabled)top.append(copIcon('close',NV_ICON.x,'cop-fecha',()=>{cop.keep=false;syncDock();}));
   copBox.replaceChildren(top);copBox.dataset.so=String(!E.sceneEnabled);
   if(cop.open){
    const body=node('div','cop-corpo');
    if(cop.running&&!list)body.append(node('p','cop-pe',t('copBusy')));
    else if(cop.failed&&!cop.running)body.append(copWarn(t('copFail')));
    else if(old)body.append(copWarn(t('copOld')));
    if(count)body.append(...copNodule(list[cop.cur],count,old));
    const foot=node('div','cop-pe'),names=keys=>keys.map(k=>t('cop_l_'+k)).join(', ');
    if(list){
     const missing=cop.data.falta.filter(k=>!cop.data.ilegivel.includes(k));
     if(count&&missing.length)foot.append(node('p','',copyText('copMiss',{l:names(missing)})));
     if(cop.data.ilegivel.length)foot.append(node('p','',copyText('copUnread',{l:names(cop.data.ilegivel)})));
     if(cop.data.pequenos)foot.append(node('p','',t('copSmall')));
    }
    if(foot.firstChild)body.append(foot);copBox.append(body,node('p','cop-rascunho',t('copDraft')));body.scrollTop=scroll;
   }
   if(had)copBox.querySelector('button'+had)?.focus({preventScroll:true});
  }
  function copNodule(n,count,old){
   const head=node('div','cop-qual'),go=node('button','cop-vai'),rows=node('div','cop-linhas'),limit=n.alcance_mm;rows.dataset.velho=String(old);
   go.type='button';go.title=t('copGo');go.innerHTML=COP_ICON.mira;go.append(node('span','',copyText('copNodule',{n:nvDigits(cop.cur+1)+(count>1?' / '+nvDigits(count):'')})),node('small','',E.session.rois.find(r=>r.id===n.roi)?.name||''));
   go.onclick=()=>copGo(n.center_lps,'nodulo',n.roi);head.append(go);
   if(count>1)head.append(copIcon('copPrev',COP_ICON.antes,'cop-seta cop-antes',()=>copStep(-1)),copIcon('copNext',COP_ICON.depois,'cop-seta cop-depois',()=>copStep(1)));
   const size=v=>'\u2066'+v.map(x=>nvNum(x)).join(' × ')+'\u00a0mm\u2069';
   rows.append(copLine('copAxes',size(n.eixos_mm)),copLine('copExtent',size(n.extensao_mm)),
    copLine('copVolume','\u2066'+(n.volume_mm3<1000?nvNum(n.volume_mm3)+'\u00a0mm³':nvNum(n.volume_mm3/1000)+'\u00a0mL')+'\u2069'));
   if(n.lado)rows.append(copLine('copPlace',t(n.lobo?'cop_'+n.lobo:n.lado==='direito'?'copRight':'copLeft')+(n.cissura?' · '+t('copFissure'):'')));
   if(n.superficie_mm!=null){const s=copNear({distancia_mm:n.superficie_mm>=limit?null:n.superficie_mm,contato:n.superficie_mm<=.5},limit);rows.append(copLine('copSurface',s.text,s.touch));}
   for(const [papel,label] of [['arteria','copArtery'],['veia','copVein'],['via','copAirway']]){
    const v=n[papel],s=copNear(v&&{distancia_mm:v.distancia_mm,contato:v.contato,calibre:papel==='via'?0:v.calibre_mm},limit);
    if(s)rows.append(copLine(label,s.text,s.touch,s.far?null:()=>copGo(v.ponto_lps_mm,papel)));
   }
   return [head,rows];
  }
  function syncCop(camera){
   copBox.hidden=!copShown(camera);if(copBox.hidden)return;
   if(cop.asked===null&&!cop.running)setTimeout(copMeasure,0);
   paintCop();
  }
"""
