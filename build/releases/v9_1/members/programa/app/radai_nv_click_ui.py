"""Interactive CT prompt panel shared by all entry points into the suite editor."""
LANGS = ("pt-BR","en","es","de","fr","it","pl","ja","zh-CN","ar","ko","bn")
_ROWS = {
"nvTitle":"Segmentar com IA|Segment with AI|Segmentar con IA|Mit KI segmentieren|Segmenter avec l’IA|Segmenta con IA|Segmentuj z AI|AIでセグメント化|AI 分割|التقسيم بالذكاء الاصطناعي|AI 분할|এআই দিয়ে সেগমেন্ট করুন",
"nvApply":"Aplicar contorno|Apply contour|Aplicar contorno|Kontur übernehmen|Appliquer le contour|Applica contorno|Zastosuj kontur|輪郭を適用|应用轮廓|تطبيق المحيط|윤곽 적용|কনট্যুর প্রয়োগ করুন",
"nvWait":"Em CPU, os testes levaram cerca de 4 a 11 minutos por clique. O tempo varia conforme a estação. Você pode cancelar a prévia.|CPU tests took about 4–11 minutes per click. Time varies by workstation. You can cancel the preview.|Las pruebas en CPU tardaron entre 4 y 11 minutos por clic. El tiempo depende de la estación. Puede cancelar la vista previa.|CPU-Tests dauerten etwa 4 bis 11 Minuten pro Klick. Die Dauer hängt von der Workstation ab. Sie können die Vorschau abbrechen.|Lors des essais sur CPU, chaque clic a pris environ 4 à 11 minutes. La durée dépend de la station. Vous pouvez annuler l’aperçu.|Nei test su CPU ogni clic ha richiesto circa 4–11 minuti. Il tempo varia in base alla postazione. Puoi annullare l’anteprima.|W testach na CPU jeden klik trwał około 4–11 minut. Czas zależy od stacji. Podgląd można anulować.|CPU での試験では 1 クリックに約 4～11 分かかりました。時間は端末によって異なります。プレビューはキャンセルできます。|CPU 测试中每次点击约需 4 至 11 分钟，具体时间取决于工作站。可取消预览。|استغرقت الاختبارات على المعالج المركزي نحو 4 إلى 11 دقيقة لكل نقرة. يختلف الوقت حسب محطة العمل. يمكنك إلغاء المعاينة.|CPU 테스트에서는 클릭당 약 4~11분이 걸렸습니다. 시간은 워크스테이션에 따라 달라집니다. 미리보기를 취소할 수 있습니다.|সিপিইউ পরীক্ষায় প্রতি ক্লিকে প্রায় ৪–১১ মিনিট লেগেছে। ওয়ার্কস্টেশনভেদে সময় বদলায়। প্রিভিউ বাতিল করা যায়।",
"nvAuto":"Identificar pelo clique|Identify at click|Identificar al hacer clic|Am Klick erkennen|Identifier au clic|Identifica al clic|Rozpoznaj kliknięciem|クリックで識別|点击识别|تحديد بالنقر|클릭으로 식별|ক্লিক করে শনাক্ত করুন",
"nvClick":"Clique na estrutura|Click the structure|Haga clic en la estructura|Struktur anklicken|Cliquez sur la structure|Fai clic sulla struttura|Kliknij strukturę|構造をクリック|点击结构|انقر على البنية|구조를 클릭하세요|গঠনে ক্লিক করুন",
"nvHint":"Clique inclui. Alt + clique ou botão direito marca o fundo.|Click to include. Alt-click or right-click marks background.|Clic para incluir. Alt + clic o clic derecho marca fondo.|Klick einschließen. Alt-Klick oder Rechtsklick markiert Hintergrund.|Cliquez pour inclure. Alt-clic ou clic droit marque le fond.|Clic per includere. Alt-clic o clic destro indica lo sfondo.|Kliknięcie dodaje. Alt lub prawy przycisk zaznacza tło.|クリックで対象、Altクリックまたは右クリックで背景。|单击包含，Alt 单击或右键标记背景。|انقر للتضمين. انقر مع Alt أو بزر الفأرة الأيمن لتحديد الخلفية.|클릭으로 포함하고 Alt 클릭 또는 우클릭으로 배경을 표시합니다.|অন্তর্ভুক্ত করতে ক্লিক করুন। Alt-ক্লিক বা ডান-ক্লিক করে পটভূমি চিহ্নিত করুন।",
"nvTime":"Último clique|Last click|Último clic|Letzter Klick|Dernier clic|Ultimo clic|Ostatnie kliknięcie|直前のクリック|上次点击|آخر نقرة|마지막 클릭|শেষ ক্লিক",
"nv_anatomy":"Anatomia|Anatomy|Anatomía|Anatomie|Anatomie|Anatomia|Anatomia|解剖|解剖|التشريح|해부|শারীরস্থান",
"nv_chest":"Tórax e vasos|Chest and vessels|Tórax y vasos|Thorax und Gefäße|Thorax et vaisseaux|Torace e vasi|Klatka i naczynia|胸部と血管|胸部和血管|الصدر والأوعية|흉부 및 혈관|বক্ষ ও রক্তনালি",
"nv_bones":"Ossos|Bones|Huesos|Knochen|Os|Ossa|Kości|骨|骨骼|العظام|뼈|হাড়",
"NV_TERMS":"Consulte os termos do NV-Segment-CT nas configurações.|Review NV-Segment-CT terms in Settings.|Revise los términos de NV-Segment-CT en ajustes.|NV-Segment-CT-Bedingungen in den Einstellungen prüfen.|Consultez les conditions de NV-Segment-CT dans les réglages.|Consulta i termini NV-Segment-CT nelle impostazioni.|Sprawdź warunki NV-Segment-CT w ustawieniach.|設定でNV-Segment-CTの利用条件をご確認ください。|在设置中查看 NV-Segment-CT 条款。|راجع شروط NV-Segment-CT في الإعدادات.|설정에서 NV-Segment-CT 약관을 확인하세요.|সেটিংসে NV-Segment-CT-এর শর্ত দেখুন।",
"NV_ABSENT":"Pesos do NV-Segment-CT indisponíveis.|NV-Segment-CT weights unavailable.|Pesos de NV-Segment-CT no disponibles.|NV-Segment-CT-Gewichte fehlen.|Poids NV-Segment-CT indisponibles.|Pesi NV-Segment-CT assenti.|Brak wag NV-Segment-CT.|NV-Segment-CTの重みがありません。|缺少 NV-Segment-CT 权重。|أوزان النموذج غير متاحة.|NV-Segment-CT 가중치 없음.|NV-Segment-CT ওজন নেই।",
"NV_CT":"Disponível para TC.|Available for CT.|Disponible para TC.|Für CT verfügbar.|Disponible en TDM.|Disponibile per TC.|Dostępne dla TK.|CTで使用できます。|适用于 CT。|متاح للتصوير المقطعي.|CT에서 사용 가능.|সিটির জন্য উপলব্ধ।",
"NV_UNKNOWN":"Nenhuma estrutura reconhecida neste ponto.|No structure recognized at this point.|No se reconoció una estructura en este punto.|Hier wurde keine Struktur erkannt.|Aucune structure reconnue ici.|Nessuna struttura riconosciuta qui.|Nie rozpoznano struktury w tym punkcie.|この点で構造を認識できません。|此处未识别出结构。|لم يتم التعرّف على بنية في هذه النقطة.|이 지점에서 구조가 인식되지 않았습니다.|এই বিন্দুতে কোনো গঠন শনাক্ত হয়নি।",
"NV_POINT":"Escolha um ponto dentro da região selecionada.|Choose a point inside the selected region.|Elija un punto en la región seleccionada.|Punkt im gewählten Bereich wählen.|Choisissez un point dans la région sélectionnée.|Scegli un punto nella regione selezionata.|Wybierz punkt w wybranym obszarze.|選択範囲内をクリックしてください。|请在所选区域内选点。|اختر نقطة داخل المنطقة المحددة.|선택 영역 안의 점을 선택하세요.|নির্বাচিত অঞ্চলে একটি বিন্দু বাছুন।",
}
def extend(text,errors):
    for key,row in _ROWS.items():
        tr=dict(zip(LANGS,row.split("|"),strict=True))
        if key.startswith("NV_"): errors[key]=tr
        for lang,val in tr.items(): text[lang][key]=val
    for k in ("NV_CANCEL","NV_ERROR","NV_BUSY"):
        errors[k]={lang:text[lang][{"NV_CANCEL":"cancel","NV_ERROR":"failed","NV_BUSY":"busy"}[k]] for lang in LANGS}

CSS = r"""
.rce-nv-toggle{border-color:var(--accent,#549fe8)!important;margin:6px 0;width:100%}.rce-nv-toggle[aria-expanded=true]{background:#16314d!important;color:#d4e9ff}
.rce-nv-bar{--open:400ms;--close:350ms;--out:cubic-bezier(.22,1,.36,1);flex:none;display:grid;grid-template-rows:0fr;opacity:0;filter:blur(2px);transition:grid-template-rows var(--close) var(--out),opacity var(--close) var(--out),filter var(--close) var(--out)}
.rce-nv-bar[data-open=true]{grid-template-rows:1fr;opacity:1;filter:none;transition-duration:var(--open)}
.rce-nv-inner{min-height:0;overflow:hidden}
.rce-nv-content{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1.4fr) auto;gap:6px 16px;align-items:center;margin-top:3px;padding:9px 12px;border:1px solid #3a5a7d;border-radius:9px;background:linear-gradient(180deg,#10233a,#0b1828)}
.rce-nv-text{min-width:0}.rce-nv-banner{color:var(--text,#dce8fa);font-weight:600}
.rce-nv-hint{margin:2px 0 0;font-size:11px;color:#a9bdd6}.rce-nv-wait{display:block;font-size:10px;line-height:1.35;color:#7f97b6}
.rce-nv-controls{display:flex;align-items:end;gap:8px;min-width:0;flex-wrap:wrap}
.rce-dialog label.rce-nv-field{margin:0;flex:1 1 170px;min-width:140px}.rce-nv-field select{margin-top:3px!important;padding:6px!important}
.rce-nv-smooth{white-space:nowrap}.rce-nv-info{flex-basis:100%;min-height:15px;font-size:11px;color:#9fb4d1}
.rce-nv-actions{display:flex;gap:6px;align-items:center;justify-content:flex-end;flex-wrap:wrap}
@media(max-width:1000px){.rce-nv-content{grid-template-columns:minmax(0,1fr) auto}.rce-nv-text{grid-column:1/-1}}
.rce-dialog[data-wand=true] .rce-canvas{cursor:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='26' height='26' viewBox='0 0 26 26'%3E%3Cpath d='M2 2l17 17-3 3L1 4z' fill='%23ffe486' stroke='%23232c3d'/%3E%3Cpath d='M12 2v5m-2-2h5' stroke='white'/%3E%3C/svg%3E") 1 2,crosshair}
.rce-dialog[data-wand=true] .rce-nv-banner{background:linear-gradient(90deg,currentColor 40%,var(--accent,#519eea) 50%,currentColor 60%) 0/400% 100%;background-clip:text;-webkit-text-fill-color:transparent;animation:rce-nv-shimmer 2000ms linear infinite}
@keyframes rce-nv-shimmer{to{background-position:100%}}
@media(prefers-reduced-motion:reduce){.rce-nv-bar{transition:none}.rce-dialog[data-wand=true] .rce-nv-banner{animation:none;background:none;-webkit-text-fill-color:currentColor}}
"""

JS = r"""
  var nv={choice:null,active:false,open:false,automatic:false,points:[],request:null,serial:0,roi:0,smooth:0,labels:[]};
  const nvToggle=button('nvTitle',()=>toggleNV(!nv.open)),nvBar=node('section','rce-nv-bar'),nvInner=node('div','rce-nv-inner'),nvContent=node('div','rce-nv-content');
  const nvText=node('div','rce-nv-text'),nvBanner=node('div','rce-nv-banner',t('nvTitle')),nvHint=node('p','rce-nv-hint',t('nvHint')),nvWait=node('small','rce-nv-wait',t('nvWait'));
  const nvControls=node('div','rce-nv-controls'),nvPickLabel=node('label','rce-nv-field',t('nvStructure')),nvPick=node('select'),nvSmooth=node('button','rce-button rce-nv-smooth'),nvInfo=node('small','rce-nv-info');
  const nvActions=node('div','rce-nv-actions'),nvClose=button('nvClose',()=>toggleNV(false)),nvApply=button('nvAccept',applyNV,true);
  nvToggle.classList.add('rce-nv-toggle');nvToggle.disabled=true;nvToggle.setAttribute('aria-expanded','false');nvApply.disabled=true;nvSmooth.type='button';
  nvBar.dataset.open='false';nvBar.inert=true;nvBar.setAttribute('aria-label',t('nvTitle'));nvBanner.setAttribute('role','status');nvInfo.setAttribute('aria-live','polite');
  nvPickLabel.append(nvPick);nvText.append(nvBanner,nvHint,nvWait);nvControls.append(nvPickLabel,nvSmooth,nvInfo);nvActions.append(nvClose,nvApply);
  nvContent.append(nvText,nvControls,nvActions);nvInner.append(nvContent);nvBar.append(nvInner);tabs.before(nvToggle);
  nvPick.onchange=()=>chooseNV(nv.labels.find(i=>String(i.id)===nvPick.value)||null);
  nvSmooth.onclick=()=>openSmooth(nvSmooth,nv.smooth,v=>{nv.smooth=v;paintNVSmooth();},{min:0,apply:'applyAction',above:true});
  function paintNVSmooth(){nvSmooth.textContent=t('smoothBefore')+': '+(nv.smooth?formatMM(nv.smooth):t('smoothOff'));}
  paintNVSmooth();
  function nvAuth(){return {s:E.session.session,csrf:E.session.csrf,revision:E.session.revision,lang:document.documentElement.lang||'en'}}
  async function setupNV(){
   try{const data=await call('nv-catalog',nvAuth());if(E.closed)return;nvToggle.disabled=!!data.error_code;nvToggle.title=data.error_code?t(data.error_code):'';
    if(data.error_code){nvToggle.setAttribute('aria-label',t('nvTitle')+' · '+t(data.error_code));return;}
    nv.labels=data.labels||[];const auto=node('option','',t('nvAuto'));auto.value='';nvPick.replaceChildren(auto);
    for(const key of ['anatomy','chest','bones']){
     const group=node('optgroup');group.label=t('nv_'+key);
     for(const item of nv.labels.filter(i=>i.group===key).sort((a,b)=>a.name.localeCompare(b.name,document.documentElement.lang||'en'))){const o=node('option','',item.name);o.value=String(item.id);group.append(o)}
     if(group.children.length)nvPick.append(group);
    }
   }catch(err){nvToggle.title=err.message;}
  }
  function toggleNV(open){
   open=!!open&&!nvToggle.disabled&&!!E.session&&E.initialReady;
   if(!open&&nvBar.contains(document.activeElement))nvToggle.focus({preventScroll:true});
   nv.open=open;nvBar.dataset.open=String(open);nvBar.inert=!open;nvToggle.setAttribute('aria-expanded',String(open));
   if(open){closeMenu(false);inter.hidden=true;chooseNV(null);}else resetNV(true);
   refreshControls();
  }
  function stopNVThinking(){nv.thinking?.parar();nv.thinking=null}
  function resetNV(release,quiet){
   stopNVThinking();
   nv.serial++;nv.request?.abort();nv.request=null;nv.points=[];nv.active=false;nv.choice=null;nv.automatic=false;nv.roi=0;
   nvApply.disabled=true;d.dataset.wand='false';E.preview=null;nvInfo.textContent='';
   if(release&&E.session)call('nv-release',nvAuth()).catch(()=>{});if(!quiet&&E.initialReady&&!E.closed&&!E.suspended)showPlanes();
  }
  function chooseNV(item,quiet){
   resetNV(false,quiet);nv.active=nv.open;nv.automatic=!item;nv.choice=item;d.dataset.wand=String(nv.open);nvPick.value=item?String(item.id):'';
   nvBanner.textContent=item?t('nvClick')+' · '+item.name:t('nvAuto');
   if(nv.open&&!quiet)E.planes[E.active]?.canvas.focus({preventScroll:true});
  }
  async function nvClick(a,e){
   e.preventDefault();if(![0,2].includes(e.button)||!E.session||E.busy||nv.request)return;
   const p=E.planes[a],f=point(p,e);if(!p.loaded||!f)return;
   p.canvas.focus();const sample={plane:a,index:p.index,x:f[0],y:f[1],label:e.button===2||e.altKey?0:1};
   if(!sample.label&&!nv.points.length){status(t('NV_POINT'),true);return;}
   const samples=[...nv.points,sample],seq=++nv.serial,ctrl=new AbortController();nv.request=ctrl;
   nvApply.disabled=true;nvInfo.textContent=t('busy');nvBar.setAttribute('aria-busy','true');if(window.uiPensando){nv.thinking=window.uiPensando(nvInfo);nv.thinking.dizer([t('busy')]);}
   try{const resp=await fetch('/api/contour-edit/ai-point',{method:'POST',headers:{'Content-Type':'application/json'},signal:ctrl.signal,body:JSON.stringify(Object.assign(nvAuth(),{samples,label:nv.choice?.id??null,roi:0}))});
    const data=await resp.json();if(seq!==nv.serial||E.closed)return;if(!resp.ok)throw Error(errorText(data.error));
    nv.request=null;stopNVThinking();
    if(data.identified){chooseNV(data.identified);nvInfo.textContent=data.identified.name;
     if(!data.cached)await nvClick(a,e);
    }else{nv.points=samples;E.preview=data.preview_id;nvApply.disabled=false;nvInfo.textContent=t('nvTime')+' · '+data.seconds+' s · '+data.device.toUpperCase();showPlanes();}
   }catch(err){if(seq===nv.serial&&err.name!=='AbortError'){status(err.message,true);stopNVThinking();nvInfo.textContent=err.message;E.preview=null;nvApply.disabled=true;showPlanes()}}
   finally{if(seq===nv.serial)nv.request=null;nvBar.removeAttribute('aria-busy')}
  }
  async function applyNV(){
   if(nvApply.disabled||!E.preview||!nv.open)return;
   const before=new Set((E.session.rois||[]).map(r=>r.id)),r=await mutate('nv-apply',{preview_id:E.preview,smooth_mm:nv.smooth});
   if(!r)return;const added=(r.rois||[]).find(i=>!before.has(i.id));
   if(added){E.roi=added.id;E.visible.add(added.id);}
   chooseNV(null,true);setTab(false);consume(r);
   if(added){status(t('nvInserted')+' · '+added.name);rois.querySelector('[data-roi="'+added.id+'"]')?.scrollIntoView({block:'nearest'});}
   E.planes[E.active]?.canvas.focus({preventScroll:true});
  }
  d.addEventListener('contextmenu',e=>{if(nv.active&&e.target.classList.contains('rce-canvas'))e.preventDefault()});
  d.addEventListener('keydown',e=>{if(!nv.open||floating||['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName))return;if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();toggleNV(false)}if(e.key==='Enter'&&e.target.tagName!=='BUTTON'){e.preventDefault();applyNV()}},true);
"""
