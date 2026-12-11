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
"nvTemplate":"Lista de cliques|Click list|Lista de clics|Klickliste|Liste de clics|Elenco di clic|Lista kliknięć|クリックリスト|点击列表|قائمة النقرات|클릭 목록|ক্লিক তালিকা",
"nvNoTemplate":"Sem lista: uma estrutura por vez|No list: one structure at a time|Sin lista: una estructura a la vez|Ohne Liste: eine Struktur nach der anderen|Sans liste : une structure à la fois|Senza elenco: una struttura alla volta|Bez listy: jedna struktura naraz|リストなし：1 構造ずつ|无列表：一次一个结构|بلا قائمة: بنية واحدة في كل مرة|목록 없음: 한 번에 구조 하나|তালিকা ছাড়া: একবারে একটি কাঠামো",
"nvDefaults":"Protocolos padrão|Default protocols|Protocolos predeterminados|Standardprotokolle|Protocoles par défaut|Protocolli predefiniti|Protokoły domyślne|標準プロトコル|默认协议|البروتوكولات الافتراضية|기본 프로토콜|ডিফল্ট প্রোটোকল",
"nvOwn":"Protocolos próprios|Custom protocols|Protocolos propios|Eigene Protokolle|Protocoles personnels|Protocolli personali|Własne protokoły|独自プロトコル|自定义协议|بروتوكولات خاصة|사용자 프로토콜|নিজস্ব প্রোটোকল",
"nvQueueHint":"Clique na estrutura destacada. O processamento começa no clique e a próxima já fica ativa.|Click the highlighted structure. Processing starts on the click and the next one becomes active.|Haga clic en la estructura resaltada. El procesamiento empieza con el clic y la siguiente queda activa.|Klicken Sie auf die markierte Struktur. Die Verarbeitung beginnt mit dem Klick, und die nächste wird aktiv.|Cliquez sur la structure en surbrillance. Le traitement démarre au clic et la suivante devient active.|Fai clic sulla struttura evidenziata. L’elaborazione parte al clic e la successiva diventa attiva.|Kliknij wyróżnioną strukturę. Przetwarzanie zaczyna się od kliknięcia, a następna staje się aktywna.|強調表示された構造をクリックしてください。クリックで処理が始まり、次の構造が選択されます。|点击高亮的结构。点击即开始处理，并自动选中下一个。|انقر على البنية المميزة. تبدأ المعالجة عند النقر وتصبح البنية التالية نشطة.|강조 표시된 구조를 클릭하세요. 클릭하면 처리가 시작되고 다음 구조가 활성화됩니다.|হাইলাইট করা কাঠামোয় ক্লিক করুন। ক্লিকেই প্রক্রিয়া শুরু হয় এবং পরেরটি সক্রিয় হয়।",
"nvQueueWait":"Processando a lista. Cada estrutura entra na lista assim que fica pronta.|Processing the list. Each structure is added as soon as it is ready.|Procesando la lista. Cada estructura se añade en cuanto está lista.|Liste wird verarbeitet. Jede Struktur wird hinzugefügt, sobald sie fertig ist.|Traitement de la liste. Chaque structure est ajoutée dès qu’elle est prête.|Elaborazione dell’elenco. Ogni struttura viene aggiunta appena pronta.|Przetwarzanie listy. Każda struktura jest dodawana, gdy będzie gotowa.|リストを処理中です。各構造は完成しだい追加されます。|正在处理列表。每个结构完成后立即加入。|جارٍ معالجة القائمة. تُضاف كل بنية فور جاهزيتها.|목록을 처리하는 중입니다. 각 구조는 준비되는 대로 추가됩니다.|তালিকা প্রক্রিয়া হচ্ছে। প্রতিটি কাঠামো তৈরি হলেই যোগ হয়।",
"nvQueueDone":"Lista concluída.|List complete.|Lista completada.|Liste abgeschlossen.|Liste terminée.|Elenco completato.|Lista ukończona.|リストが完了しました。|列表已完成。|اكتملت القائمة.|목록이 완료되었습니다.|তালিকা সম্পূর্ণ।",
"nvClearQueue":"Limpar lista|Clear list|Vaciar lista|Liste leeren|Vider la liste|Svuota elenco|Wyczyść listę|リストを消去|清空列表|مسح القائمة|목록 지우기|তালিকা মুছুন",
"nvInProgress":"em processamento|in progress|en proceso|in Bearbeitung|en cours|in elaborazione|w toku|処理中|处理中|قيد المعالجة|처리 중|প্রক্রিয়াধীন",
"nvBatched":"várias estruturas numa inferência|several structures in one inference|varias estructuras en una inferencia|mehrere Strukturen in einer Inferenz|plusieurs structures en une inférence|più strutture in un’unica inferenza|kilka struktur w jednej inferencji|1 回の推論で複数の構造|一次推理多个结构|عدة بنى في استدلال واحد|한 번의 추론으로 여러 구조|এক অনুমানে একাধিক কাঠামো",
"nvStateTodo":"A clicar|To click|Por hacer clic|Noch zu klicken|À cliquer|Da cliccare|Do kliknięcia|未クリック|待点击|بانتظار النقر|클릭 대기|ক্লিক বাকি",
"nvStateQueued":"Na fila|Queued|En cola|In der Warteschlange|En file d’attente|In coda|W kolejce|待機中|排队中|في الانتظار|대기 중|সারিতে",
"nvStateRunning":"Processando|Processing|Procesando|Wird verarbeitet|Traitement|In elaborazione|Przetwarzanie|処理中|处理中|جارٍ المعالجة|처리 중|প্রক্রিয়া চলছে",
"nvStateDone":"Inserida na lista|Added to the list|Insertada en la lista|Zur Liste hinzugefügt|Ajoutée à la liste|Aggiunta all’elenco|Dodano do listy|リストに追加済み|已加入列表|أُضيفت إلى القائمة|목록에 추가됨|তালিকায় যোগ হয়েছে",
"nvStateFailed":"Falhou; clique de novo|Failed; click again|Falló; haga clic de nuevo|Fehlgeschlagen; erneut klicken|Échec ; cliquez à nouveau|Non riuscito; fai di nuovo clic|Nie powiodło się; kliknij ponownie|失敗しました。もう一度クリックしてください|失败；请再次点击|فشل؛ انقر مرة أخرى|실패했습니다. 다시 클릭하세요|ব্যর্থ; আবার ক্লিক করুন",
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
.rce-nv-smooth{display:flex;flex-direction:column;flex:none;white-space:nowrap}.rce-nv-smooth-name{font-size:12px;color:#a4b6ce}
.rce-nv-stepper{display:flex;align-items:center;gap:4px;margin-top:3px}
.rce-dialog button.rce-nv-step{--press-scale:.95;width:30px;height:30px;flex:none;border-radius:50%;padding:0;display:grid;place-items:center;font:inherit;font-size:17px;line-height:1;background:#18304a;border:1px solid #3e5d80;color:#e7f1ff;cursor:pointer;transition:transform 150ms cubic-bezier(.22,1,.36,1),border-color 150ms}
.rce-dialog button.rce-nv-step:hover:not(:disabled){border-color:var(--accent,#4da3ff)}.rce-dialog button.rce-nv-step:active:not(:disabled){transform:scale(var(--press-scale))}
.rce-nv-smooth-value{font-size:17px;min-width:4.4em;justify-content:center;padding:2px 4px}.rce-nv-smooth-value[data-off=true]{color:#8ea3bf}
.rce-nv-info{flex-basis:100%;min-height:15px;font-size:11px;color:#9fb4d1}
.rce-nv-queue{grid-column:1/-1;display:grid;gap:7px;padding-top:8px;border-top:1px solid #2c4664}
.rce-nv-queue-head{display:flex;align-items:center;gap:10px;font-size:12px;color:#a9bdd6}.rce-nv-queue-title{font-weight:600;color:#dce8fa}
.rce-nv-queue-count{margin-inline-end:auto;font-variant-numeric:tabular-nums}.rce-dialog .rce-nv-queue-head button.rce-button{padding:4px 9px;font-size:12px}
.rce-nv-cards{display:flex;flex-wrap:wrap;gap:6px;max-height:98px;overflow:auto;padding:2px}
.rce-dialog button.rce-nv-card{display:inline-flex;align-items:center;gap:7px;padding:5px 11px;border:1px solid #2f4866;border-radius:999px;background:#0d1b2d;color:#c7d7ea;font:inherit;font-size:12px;cursor:pointer;
 transition:border-color 150ms ease-out,background-color 150ms ease-out,box-shadow 200ms ease-out,opacity 200ms ease-out}
.rce-dialog button.rce-nv-card:hover{border-color:#4f77a3}.rce-nv-card-dot{flex:none;width:9px;height:9px;border-radius:50%}
.rce-dialog button.rce-nv-card[aria-current=step]{border-color:var(--accent,#4da3ff);background:#16314d;color:#fff;box-shadow:0 0 0 3px #4da3ff40}
.rce-dialog button.rce-nv-card:is([data-state=queued],[data-state=running],[data-state=ready],[data-state=applying]){cursor:progress}
.rce-nv-card[data-state=done]{opacity:.6}.rce-dialog button.rce-nv-card[data-state=failed]{border-color:#a2525b;color:#ffb3ba}
.rce-nv-card-mark{display:none;flex:none;width:12px;height:12px;place-items:center;box-sizing:border-box;font-size:11px;font-weight:700;line-height:1}
.rce-nv-card:not([data-state=todo]) .rce-nv-card-mark{display:grid}.rce-nv-card[data-state=done] .rce-nv-card-mark{color:#86e5ca}
.rce-nv-card:is([data-state=queued],[data-state=running],[data-state=ready],[data-state=applying]) .rce-nv-card-mark{border:2px solid #4da3ff40;border-top-color:#4da3ff;border-radius:50%;animation:rce-nv-spin 800ms linear infinite}
.rce-nv-card[data-state=queued] .rce-nv-card-mark{border-top-color:#9fb4d1;animation-duration:1600ms}
@keyframes rce-nv-spin{to{transform:rotate(360deg)}}
.rce-nv-actions{display:flex;gap:6px;align-items:center;justify-content:flex-end;flex-wrap:wrap}
@media(max-width:1000px){.rce-nv-content{grid-template-columns:minmax(0,1fr) auto}.rce-nv-text{grid-column:1/-1}}
.rce-dialog[data-wand=true] .rce-canvas{cursor:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='26' height='26' viewBox='0 0 26 26'%3E%3Cpath d='M2 2l17 17-3 3L1 4z' fill='%23ffe486' stroke='%23232c3d'/%3E%3Cpath d='M12 2v5m-2-2h5' stroke='white'/%3E%3C/svg%3E") 1 2,crosshair}
.rce-dialog[data-wand=true] .rce-nv-banner{background:linear-gradient(90deg,currentColor 40%,var(--accent,#519eea) 50%,currentColor 60%) 0/400% 100%;background-clip:text;-webkit-text-fill-color:transparent;animation:rce-nv-shimmer 2000ms linear infinite}
@keyframes rce-nv-shimmer{to{background-position:100%}}
@media(prefers-reduced-motion:reduce){.rce-nv-bar{transition:none}.rce-nv-card-mark{animation-duration:3s!important}.rce-dialog[data-wand=true] .rce-nv-banner{animation:none;background:none;-webkit-text-fill-color:currentColor}}
"""

JS = r"""
  var nv={choice:null,active:false,open:false,automatic:false,points:[],request:null,serial:0,roi:0,smooth:nvStoredSmooth(),labels:[],templates:[],tpl:null,cur:-1,jobs:new Map(),poll:0,pollFails:0,applying:false};
  function nvStoredSmooth(){try{const v=Number(localStorage.getItem('radai.editor.nvSmooth'));return Number.isFinite(v)&&v>=0&&v<=10?Math.round(v*2)/2:0}catch(_){return 0}}
  const nvToggle=button('nvTitle',()=>toggleNV(!nv.open)),nvBar=node('section','rce-nv-bar'),nvInner=node('div','rce-nv-inner'),nvContent=node('div','rce-nv-content');
  const nvText=node('div','rce-nv-text'),nvBanner=node('div','rce-nv-banner',t('nvTitle')),nvHint=node('p','rce-nv-hint',t('nvHint')),nvWait=node('small','rce-nv-wait',t('nvWait'));
  const nvControls=node('div','rce-nv-controls'),nvPickLabel=node('label','rce-nv-field rce-nv-pick',t('nvStructure')),nvPick=node('select'),nvTplLabel=node('label','rce-nv-field rce-nv-tpl',t('nvTemplate')),nvTpl=node('select'),nvInfo=node('small','rce-nv-info');
  const nvSmooth=node('div','rce-nv-smooth'),nvStepper=node('div','rce-nv-stepper'),nvLess=iconButton(t('smoothLess'),'\u2212','rce-nv-step'),nvMore=iconButton(t('smoothMore'),'+','rce-nv-step');
  const nvSmoothOut=node('div','rce-smooth-value rce-nv-smooth-value'),nvDigits=node('span','rce-digits'),nvUnit=node('span','rce-smooth-unit','mm');
  const nvQueue=node('div','rce-nv-queue'),nvQueueHead=node('div','rce-nv-queue-head'),nvQueueTitle=node('span','rce-nv-queue-title'),nvQueueCount=node('span','rce-nv-queue-count'),nvQueueClear=button('nvClearQueue',()=>chooseTemplate('')),nvCards=node('div','rce-nv-cards');
  const nvActions=node('div','rce-nv-actions'),nvClose=button('nvClose',()=>toggleNV(false)),nvApply=button('nvAccept',applyNV,true);
  nvToggle.classList.add('rce-nv-toggle');nvToggle.disabled=true;nvToggle.setAttribute('aria-expanded','false');nvApply.disabled=true;
  nvBar.dataset.open='false';nvBar.inert=true;nvBar.setAttribute('aria-label',t('nvTitle'));nvBanner.setAttribute('role','status');nvInfo.setAttribute('aria-live','polite');
  nvSmoothOut.tabIndex=0;nvSmoothOut.setAttribute('role','spinbutton');nvSmoothOut.setAttribute('aria-label',t('smoothBefore'));nvSmoothOut.setAttribute('aria-valuemin','0');nvSmoothOut.setAttribute('aria-valuemax','10');
  nvSmoothOut.append(nvDigits,nvUnit);nvStepper.append(nvLess,nvSmoothOut,nvMore);nvSmooth.append(node('span','rce-nv-smooth-name',t('smoothBefore')),nvStepper);
  nvQueue.hidden=true;nvTplLabel.hidden=true;nvCards.setAttribute('aria-label',t('nvTemplate'));nvQueueHead.append(nvQueueTitle,nvQueueCount,nvQueueClear);nvQueue.append(nvQueueHead,nvCards);
  nvPickLabel.append(nvPick);nvTplLabel.append(nvTpl);nvText.append(nvBanner,nvHint,nvWait);nvControls.append(nvTplLabel,nvPickLabel,nvSmooth,nvInfo);nvActions.append(nvClose,nvApply);
  nvContent.append(nvText,nvControls,nvActions,nvQueue);nvInner.append(nvContent);nvBar.append(nvInner);tabs.before(nvToggle);
  nvPick.onchange=()=>chooseNV(nv.labels.find(i=>String(i.id)===nvPick.value)||null);
  nvTpl.onchange=()=>chooseTemplate(nvTpl.value);
  // GUARDA: a suavizacao fica na estacao e vale para toda estrutura inserida, sem voltar a zero entre elas.
  function setNVSmooth(x,dir){x=Math.round(Math.max(0,Math.min(10,Number(x)||0))*2)/2;const first=!nvDigits.dataset.text;if(x===nv.smooth&&!first)return;nv.smooth=x;
   try{localStorage.setItem('radai.editor.nvSmooth',String(x))}catch(_){}
   paintDigits(nvDigits,Number(x).toLocaleString(document.documentElement.lang||'pt-BR',{minimumFractionDigits:1,maximumFractionDigits:1}),dir||1);
   nvSmoothOut.setAttribute('aria-valuenow',String(x));nvSmoothOut.setAttribute('aria-valuetext',x?formatMM(x):t('smoothOff'));nvSmoothOut.title=x?formatMM(x):t('smoothOff');nvSmoothOut.dataset.off=String(!x);nvLess.disabled=x<=0;nvMore.disabled=x>=10;}
  nvLess.onclick=()=>setNVSmooth(nv.smooth-.5,-1);nvMore.onclick=()=>setNVSmooth(nv.smooth+.5,1);
  nvSmoothOut.addEventListener('keydown',e=>{const k=e.key;if(k==='ArrowUp'||k==='ArrowRight'){e.preventDefault();setNVSmooth(nv.smooth+.5,1)}else if(k==='ArrowDown'||k==='ArrowLeft'){e.preventDefault();setNVSmooth(nv.smooth-.5,-1)}else if(k==='Home'){e.preventDefault();setNVSmooth(0,-1)}else if(k==='End'){e.preventDefault();setNVSmooth(10,1)}});
  setNVSmooth(nv.smooth,1);
  function nvAuth(){return {s:E.session.session,csrf:E.session.csrf,revision:E.session.revision,lang:document.documentElement.lang||'en'}}
  function queueCall(path,data){return call(path,Object.assign({s:E.session.session,csrf:E.session.csrf},data))}
  function tplName(tp){return tp.origin==='padrao'&&window.radaiFrase?window.radaiFrase(tp.name):tp.name}
  async function setupNV(){
   clearTimeout(nv.poll);nv.poll=0;nv.jobs.clear();nv.tpl=null;nv.cur=-1;nvCards.replaceChildren();
   try{const data=await call('nv-catalog',nvAuth());if(E.closed)return;nvToggle.disabled=!!data.error_code;nvToggle.title=data.error_code?t(data.error_code):'';
    if(data.error_code){nvToggle.setAttribute('aria-label',t('nvTitle')+' · '+t(data.error_code));return;}
    nv.labels=data.labels||[];const auto=node('option','',t('nvAuto'));auto.value='';nvPick.replaceChildren(auto);
    for(const key of ['anatomy','chest','bones']){
     const group=node('optgroup');group.label=t('nv_'+key);
     for(const item of nv.labels.filter(i=>i.group===key).sort((a,b)=>a.name.localeCompare(b.name,document.documentElement.lang||'en'))){const o=node('option','',item.name);o.value=String(item.id);group.append(o)}
     if(group.children.length)nvPick.append(group);
    }
    nv.templates=(data.templates||[]).filter(tp=>(tp.labels||[]).some(i=>nv.labels.some(l=>l.id===i)));
    const none=node('option','',t('nvNoTemplate'));none.value='';nvTpl.replaceChildren(none);
    for(const origin of ['padrao','proprio']){
     const group=node('optgroup');group.label=t(origin==='padrao'?'nvDefaults':'nvOwn');
     for(const tp of nv.templates.filter(x=>x.origin===origin)){const o=node('option','',tplName(tp)+' · '+tp.labels.length);o.value=tp.id;group.append(o)}
     if(group.children.length)nvTpl.append(group);
    }
    nvTplLabel.hidden=!nv.templates.length;paintQueue();
   }catch(err){nvToggle.title=err.message;}
  }
  function toggleNV(open){
   open=!!open&&!nvToggle.disabled&&!!E.session&&E.initialReady;
   if(!open&&nvBar.contains(document.activeElement))nvToggle.focus({preventScroll:true});
   nv.open=open;nvBar.dataset.open=String(open);nvBar.inert=!open;nvToggle.setAttribute('aria-expanded',String(open));
   if(open){closeMenu(false);inter.hidden=true;if(nv.tpl){resetNV(false,true);nv.active=true;d.dataset.wand='true';paintQueue();}else chooseNV(null);}else resetNV(true);
   refreshControls();
  }
  function stopNVThinking(){nv.thinking?.parar();nv.thinking=null}
  function queueBusy(){for(const c of nv.jobs.values())if(['queued','running','ready','applying'].includes(c.state))return true;return false}
  function resetNV(release,quiet){
   stopNVThinking();
   nv.serial++;nv.request?.abort();nv.request=null;nv.points=[];nv.active=false;nv.choice=null;nv.automatic=false;nv.roi=0;
   nvApply.disabled=true;d.dataset.wand='false';E.preview=null;nvInfo.textContent='';
   // GUARDA: com a fila trabalhando, fechar a barra nao derruba o motor; o resultado ainda entra na lista.
   if(release&&E.session&&!queueBusy())call('nv-release',nvAuth()).catch(()=>{});if(!quiet&&E.initialReady&&!E.closed&&!E.suspended)showPlanes();
  }
  function chooseNV(item,quiet){
   resetNV(false,quiet);nv.active=nv.open;nv.automatic=!item;nv.choice=item;d.dataset.wand=String(nv.open);nvPick.value=item?String(item.id):'';
   nvBanner.textContent=item?t('nvClick')+' · '+item.name:t('nvAuto');
   if(nv.open&&!quiet)E.planes[E.active]?.canvas.focus({preventScroll:true});
  }
  function chooseTemplate(id){
   const tp=nv.templates.find(x=>x.id===id)||null;
   if(nv.tpl){
    const drop=nv.tpl.cards.filter(c=>c.job&&['queued','running','ready'].includes(c.state)).map(c=>c.job);
    drop.forEach(j=>nv.jobs.delete(j));if(drop.length&&E.session)queueCall('nv-queue-cancel',{jobs:drop}).catch(()=>{});
   }
   nvCards.replaceChildren();
   nv.tpl=tp?{id:tp.id,name:tplName(tp),cards:tp.labels.map(i=>nv.labels.find(l=>l.id===i)).filter(Boolean).map(item=>({item,state:'todo',job:null,roi:null,error:'',el:null}))}:null;
   nvTpl.value=nv.tpl?tp.id:'';nv.cur=nv.tpl&&nv.tpl.cards.length?0:-1;
   if(nv.tpl){resetNV(false,true);nv.active=nv.open;d.dataset.wand=String(nv.open);}else chooseNV(null,true);
   paintQueue();if(nv.open)E.planes[E.active]?.canvas.focus({preventScroll:true});
  }
  function cardMark(state){return {todo:'nvStateTodo',queued:'nvStateQueued',running:'nvStateRunning',ready:'nvStateRunning',applying:'nvStateRunning',done:'nvStateDone',failed:'nvStateFailed'}[state]||'nvStateTodo'}
  function paintQueue(){
   const on=!!nv.tpl;nvQueue.hidden=!on;nvPickLabel.hidden=on;nvApply.hidden=on;nvBar.dataset.queue=String(on);nvHint.textContent=t(on?'nvQueueHint':'nvHint');
   if(!on)return;
   const cards=nv.tpl.cards,done=cards.filter(c=>c.state==='done').length,work=cards.filter(c=>['queued','running','ready','applying'].includes(c.state)).length;
   nvQueueTitle.textContent=nv.tpl.name;nvQueueCount.textContent=done+' / '+cards.length+(work?' · '+work+' '+t('nvInProgress'):'');
   cards.forEach((c,i)=>{
    if(!c.el){c.el=node('button','rce-nv-card');c.el.type='button';const dot=node('i','rce-nv-card-dot');dot.style.background='rgb('+(c.item.color||[255,197,67]).join(',')+')';
     c.el.append(dot,node('span','rce-nv-card-name',c.item.name),node('span','rce-nv-card-mark'));c.el.onclick=()=>pickCard(i);nvCards.append(c.el);}
    c.el.dataset.state=c.state;if(i===nv.cur)c.el.setAttribute('aria-current','step');else c.el.removeAttribute('aria-current');
    const mark=c.el.lastChild;mark.textContent=c.state==='done'?'\u2713':c.state==='failed'?'!':'';
    c.el.title=(c.item.label||c.item.roi)+' · '+t(cardMark(c.state))+(c.state==='failed'&&c.error?' · '+c.error:'');c.el.setAttribute('aria-label',c.item.name+' · '+t(cardMark(c.state)));
   });
   nv.tpl.cards[nv.cur]?.el?.scrollIntoView({block:'nearest',inline:'nearest'});
   nvBanner.textContent=nv.cur>=0?t('nvClick')+' · '+nv.tpl.cards[nv.cur].item.name:t(work?'nvQueueWait':'nvQueueDone');
  }
  function pickCard(i){
   const c=nv.tpl?.cards[i];if(!c||['queued','running','ready','applying'].includes(c.state))return;
   nv.cur=i;paintQueue();if(!nv.open)toggleNV(true);E.planes[E.active]?.canvas.focus({preventScroll:true});
  }
  function advanceCard(){const cards=nv.tpl.cards,n=cards.length;for(let k=1;k<=n;k++){const j=(nv.cur+k)%n;if(['todo','failed'].includes(cards[j].state)){nv.cur=j;return}}nv.cur=-1}
  async function queueClick(a,e){
   e.preventDefault();if(e.button!==0||e.altKey||!E.session||E.closed)return;
   const card=nv.tpl.cards[nv.cur];if(!card){status(t('nvQueueDone'));return;}
   const p=E.planes[a],f=point(p,e);if(!p.loaded||!f)return;
   p.canvas.focus({preventScroll:true});
   card.state='queued';card.error='';card.job=null;advanceCard();paintQueue();
   try{const r=await queueCall('nv-queue',{label:card.item.id,lang:document.documentElement.lang||'en',sample:{plane:a,index:p.index,x:f[0],y:f[1],label:1}});
    if(E.closed)return;card.job=r.job;nv.jobs.set(r.job,card);syncQueue(r);
   }catch(err){if(E.closed)return;card.state='failed';card.error=err.message;status(err.message,true);if(nv.cur<0)nv.cur=nv.tpl?.cards.indexOf(card)??-1;paintQueue();}
  }
  function syncQueue(r){
   const seen=new Set(),drop=[];
   for(const j of (r&&r.jobs)||[]){const c=nv.jobs.get(j.job);if(!c)continue;seen.add(j.job);
    if(['applying','done'].includes(c.state))continue;
    c.state=j.state==='cancelled'?'failed':j.state;c.preview=j.preview_id;c.seconds=j.seconds;c.device=j.device;c.grouped=!!j.group;
    if(c.state==='failed'){c.error=errorText(j.error_code||'NV_ERROR');drop.push(j.job);}
   }
   for(const [id,c] of nv.jobs){
    if(!seen.has(id)&&['queued','running','ready'].includes(c.state)){c.state='failed';c.error=errorText('NV_CANCEL');}
    if(c.state==='failed')nv.jobs.delete(id);
   }
   if(drop.length)queueCall('nv-queue-cancel',{jobs:drop}).catch(()=>{});
   if(nv.tpl&&nv.cur<0)advanceCard();
   paintQueue();applyQueue();schedulePoll();
  }
  function schedulePoll(){
   clearTimeout(nv.poll);nv.poll=0;if(E.closed||!E.session)return;
   for(const c of nv.jobs.values())if(['queued','running','ready'].includes(c.state)){nv.poll=setTimeout(pollQueue,1200);return}
  }
  async function pollQueue(){
   nv.poll=0;if(E.closed||!E.session)return;
   try{const r=await queueCall('nv-queue-state',{});nv.pollFails=0;syncQueue(r);}
   catch(err){if(++nv.pollFails>=5){for(const c of nv.jobs.values()){c.state='failed';c.error=err.message;}nv.jobs.clear();nv.pollFails=0;paintQueue();status(err.message,true);return;}schedulePoll();}
  }
  async function applyQueue(){
   if(nv.applying||E.closed||E.suspended||!E.session||!E.initialReady||E.busy||hasDrag())return;
   let c=null;for(const x of nv.jobs.values())if(x.state==='ready'&&x.preview){c=x;break}
   if(!c)return;
   nv.applying=true;c.state='applying';paintQueue();
   try{
    const before=new Set((E.session.rois||[]).map(r=>r.id)),r=await mutate('nv-apply',{preview_id:c.preview,smooth_mm:nv.smooth});
    if(E.closed)return;
    if(!r){c.state='failed';c.error=t('failed');queueCall('nv-queue-cancel',{jobs:[c.job]}).catch(()=>{});}
    else{const added=(r.rois||[]).find(i=>!before.has(i.id));c.state='done';c.roi=added?.id??null;if(added)E.visible.add(added.id);consume(r);
     nvInfo.textContent=t('nvTime')+' · '+c.seconds+' s · '+String(c.device||'').toUpperCase()+(c.grouped?' · '+t('nvBatched'):'');
     if(added)status(t('nvInserted')+' · '+added.name);}
    nv.jobs.delete(c.job);
   }finally{nv.applying=false;}
   paintQueue();
   for(const x of nv.jobs.values())if(x.state==='ready'){setTimeout(applyQueue,0);break}
  }
  async function nvClick(a,e){
   if(nv.tpl){queueClick(a,e);return;}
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
   if(nv.tpl||nvApply.disabled||!E.preview||!nv.open)return;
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
