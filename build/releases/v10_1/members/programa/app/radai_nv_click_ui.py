"""Interactive CT prompt panel shared by all entry points into the suite editor."""
LANGS = ("pt-BR","en","es","de","fr","it","pl","ja","zh-CN","ar","ko","bn")
_ROWS = {
"nvTitle":"Segmentar com Click AI|Segment with Click AI|Segmentar con IA|Mit KI segmentieren|Segmenter avec l’IA|Segmenta con IA|Segmentuj z AI|AIでセグメント化|AI 分割|التقسيم بالذكاء الاصطناعي|AI 분할|এআই দিয়ে সেগমেন্ট করুন",
"nvApply":"Aplicar contorno|Apply contour|Aplicar contorno|Kontur übernehmen|Appliquer le contour|Applica contorno|Zastosuj kontur|輪郭を適用|应用轮廓|تطبيق المحيط|윤곽 적용|কনট্যুর প্রয়োগ করুন",
"nvWait":"Em CPU, cada clique levou de 30 segundos a 11 minutos nos testes, conforme a estação. Cliques próximos rodam juntos. Você pode cancelar a prévia.|On CPU, each click took 30 seconds to 11 minutes in testing, depending on the workstation. Nearby clicks run together. You can cancel the preview.|En CPU, cada clic tardó de 30 segundos a 11 minutos en las pruebas, según la estación. Los clics cercanos se procesan juntos. Puede cancelar la vista previa.|Auf der CPU dauerte jeder Klick in Tests 30 Sekunden bis 11 Minuten, je nach Workstation. Nahe Klicks laufen gemeinsam. Sie können die Vorschau abbrechen.|Sur CPU, chaque clic a pris de 30 secondes à 11 minutes lors des essais, selon la station. Les clics proches sont traités ensemble. Vous pouvez annuler l’aperçu.|Su CPU ogni clic ha richiesto da 30 secondi a 11 minuti nei test, a seconda della postazione. I clic vicini vengono elaborati insieme. Puoi annullare l’anteprima.|Na CPU każdy klik trwał w testach od 30 sekund do 11 minut, zależnie od stacji. Bliskie kliknięcia są przetwarzane razem. Podgląd można anulować.|CPU での試験では 1 クリックに 30 秒～11 分かかりました（端末により異なります）。近くのクリックはまとめて処理されます。プレビューはキャンセルできます。|CPU 测试中每次点击需 30 秒至 11 分钟，取决于工作站。相近的点击会一起处理。可取消预览。|على المعالج المركزي استغرقت كل نقرة في الاختبارات من 30 ثانية إلى 11 دقيقة حسب محطة العمل. تُعالَج النقرات المتقاربة معًا. يمكنك إلغاء المعاينة.|CPU 테스트에서는 클릭당 30초에서 11분이 걸렸으며 워크스테이션에 따라 다릅니다. 가까운 클릭은 함께 처리됩니다. 미리보기를 취소할 수 있습니다.|সিপিইউ পরীক্ষায় প্রতি ক্লিকে ৩০ সেকেন্ড থেকে ১১ মিনিট লেগেছে, ওয়ার্কস্টেশনভেদে। কাছাকাছি ক্লিক একসাথে চলে। প্রিভিউ বাতিল করা যায়।",
"nvAuto":"Identificar pelo clique|Identify at click|Identificar al hacer clic|Am Klick erkennen|Identifier au clic|Identifica al clic|Rozpoznaj kliknięciem|クリックで識別|点击识别|تحديد بالنقر|클릭으로 식별|ক্লিক করে শনাক্ত করুন",
"nvClick":"Clique na estrutura|Click the structure|Haga clic en la estructura|Struktur anklicken|Cliquez sur la structure|Fai clic sulla struttura|Kliknij strukturę|構造をクリック|点击结构|انقر على البنية|구조를 클릭하세요|গঠনে ক্লিক করুন",
"nvHint":"Alt + clique ou Excluir marca o fundo.|Alt-click or Exclude marks background.|Alt + clic o Excluir para el fondo.|Alt-Klick oder Ausschließen für Hintergrund.|Alt + clic ou Exclure pour le fond.|Alt + clic o Escludi per lo sfondo.|Alt + klik lub Wyklucz dla tła.|Altクリックで背景を指定|Alt + 单击标记背景|Alt مع النقر لتحديد الخلفية|Alt 클릭으로 배경 지정|পটভূমিতে Alt ক্লিক",
"nvTime":"Último clique|Last click|Último clic|Letzter Klick|Dernier clic|Ultimo clic|Ostatnie kliknięcie|直前のクリック|上次点击|آخر نقرة|마지막 클릭|শেষ ক্লিক",
"nvTemplate":"Lista de cliques|Click list|Lista de clics|Klickliste|Liste de clics|Elenco di clic|Lista kliknięć|クリックリスト|点击列表|قائمة النقرات|클릭 목록|ক্লিক তালিকা",
"nvNoTemplate":"Sem lista: uma estrutura por vez|No list: one structure at a time|Sin lista: una estructura a la vez|Ohne Liste: eine Struktur nach der anderen|Sans liste : une structure à la fois|Senza elenco: una struttura alla volta|Bez listy: jedna struktura naraz|リストなし：1 構造ずつ|无列表：一次一个结构|بلا قائمة: بنية واحدة في كل مرة|목록 없음: 한 번에 구조 하나|তালিকা ছাড়া: একবারে একটি কাঠামো",
"nvDefaults":"Protocolos padrão|Default protocols|Protocolos predeterminados|Standardprotokolle|Protocoles par défaut|Protocolli predefiniti|Protokoły domyślne|標準プロトコル|默认协议|البروتوكولات الافتراضية|기본 프로토콜|ডিফল্ট প্রোটোকল",
"nvOwn":"Protocolos próprios|Custom protocols|Protocolos propios|Eigene Protokolle|Protocoles personnels|Protocolli personali|Własne protokoły|独自プロトコル|自定义协议|بروتوكولات خاصة|사용자 프로토콜|নিজস্ব প্রোটোকল",
"nvQueueHint":"Clique na estrutura destacada. O processamento começa no clique e a próxima já fica ativa.|Click the highlighted structure. Processing starts on the click and the next one becomes active.|Haga clic en la estructura resaltada. El procesamiento empieza con el clic y la siguiente queda activa.|Klicken Sie auf die markierte Struktur. Die Verarbeitung beginnt mit dem Klick, und die nächste wird aktiv.|Cliquez sur la structure en surbrillance. Le traitement démarre au clic et la suivante devient active.|Fai clic sulla struttura evidenziata. L’elaborazione parte al clic e la successiva diventa attiva.|Kliknij wyróżnioną strukturę. Przetwarzanie zaczyna się od kliknięcia, a następna staje się aktywna.|強調表示された構造をクリックしてください。クリックで処理が始まり、次の構造が選択されます。|点击高亮的结构。点击即开始处理，并自动选中下一个。|انقر على البنية المميزة. تبدأ المعالجة عند النقر وتصبح البنية التالية نشطة.|강조 표시된 구조를 클릭하세요. 클릭하면 처리가 시작되고 다음 구조가 활성화됩니다.|হাইলাইট করা কাঠামোয় ক্লিক করুন। ক্লিকেই প্রক্রিয়া শুরু হয় এবং পরেরটি সক্রিয় হয়।",
"nvQueueWait":"Processando a lista. Revise os itens prontos.|Processing. Review ready items.|Revise los elementos listos.|Fertige Einträge prüfen.|Vérifiez les éléments prêts.|Verifica gli elementi pronti.|Sprawdź gotowe pozycje.|完了した候補を確認|请检查已完成的项目|راجع العناصر الجاهزة|완료 항목 검토|প্রস্তুত আইটেম যাচাই করুন",
"nvQueueDone":"Lista concluída.|List complete.|Lista completada.|Liste abgeschlossen.|Liste terminée.|Elenco completato.|Lista ukończona.|リストが完了しました。|列表已完成。|اكتملت القائمة.|목록이 완료되었습니다.|তালিকা সম্পূর্ণ।",
"nvClearQueue":"Limpar lista|Clear list|Vaciar lista|Liste leeren|Vider la liste|Svuota elenco|Wyczyść listę|リストを消去|清空列表|مسح القائمة|목록 지우기|তালিকা মুছুন",
"nvInProgress":"em processamento|in progress|en proceso|in Bearbeitung|en cours|in elaborazione|w toku|処理中|处理中|قيد المعالجة|처리 중|প্রক্রিয়াধীন",
"nvBatched":"várias estruturas numa inferência|several structures in one inference|varias estructuras en una inferencia|mehrere Strukturen in einer Inferenz|plusieurs structures en une inférence|più strutture in un’unica inferenza|kilka struktur w jednej inferencji|1 回の推論で複数の構造|一次推理多个结构|عدة بنى في استدلال واحد|한 번의 추론으로 여러 구조|এক অনুমানে একাধিক কাঠামো",
"nvStateTodo":"A clicar|To click|Por hacer clic|Noch zu klicken|À cliquer|Da cliccare|Do kliknięcia|未クリック|待点击|بانتظار النقر|클릭 대기|ক্লিক বাকি",
"nvStateQueued":"Na fila|Queued|En cola|In der Warteschlange|En file d’attente|In coda|W kolejce|待機中|排队中|في الانتظار|대기 중|সারিতে",
"nvStateRunning":"Processando|Processing|Procesando|Wird verarbeitet|Traitement|In elaborazione|Przetwarzanie|処理中|处理中|جارٍ المعالجة|처리 중|প্রক্রিয়া চলছে",
"nvStateDone":"Inserida na lista|Added to the list|Insertada en la lista|Zur Liste hinzugefügt|Ajoutée à la liste|Aggiunta all’elenco|Dodano do listy|リストに追加済み|已加入列表|أُضيفت إلى القائمة|목록에 추가됨|তালিকায় যোগ হয়েছে",
"nvStateFailed":"Falhou; clique de novo|Failed; click again|Falló; haga clic de nuevo|Fehlgeschlagen; erneut klicken|Échec ; cliquez à nouveau|Non riuscito; fai di nuovo clic|Nie powiodło się; kliknij ponownie|失敗しました。もう一度クリックしてください|失败；请再次点击|فشل؛ انقر مرة أخرى|실패했습니다. 다시 클릭하세요|ব্যর্থ; আবার ক্লিক করুন",
"nvFast":"Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click",
"nvRetry":"Tentar de novo|Try again|Reintentar|Erneut versuchen|Réessayer|Riprova|Spróbuj ponownie|再試行|重试|إعادة المحاولة|다시 시도|আবার চেষ্টা করুন",
"nvSkip":"Pular (Esc)|Skip (Esc)|Saltar (Esc)|Überspringen (Esc)|Passer (Échap)|Salta (Esc)|Pomiń (Esc)|スキップ (Esc)|跳过 (Esc)|تخطٍّ (Esc)|건너뛰기 (Esc)|বাদ দিন (Esc)",
"nvClickProtocols":"Protocolos do Click|Click protocols|Protocolos de Click|Click-Protokolle|Protocoles Click|Protocolli Click|Protokoły Click|Click プロトコル|Click 协议|بروتوكولات Click|Click 프로토콜|Click প্রোটোকল",
"nvFastHint":"Aperte Fast Click para começar pela primeira estrutura.|Press Fast Click to start with the first structure.|Pulse Fast Click para empezar por la primera estructura.|Drücken Sie Fast Click, um mit der ersten Struktur zu beginnen.|Appuyez sur Fast Click pour commencer par la première structure.|Premi Fast Click per iniziare dalla prima struttura.|Naciśnij Fast Click, aby zacząć od pierwszej struktury.|Fast Click を押すと最初の構造から始まります。|按 Fast Click 从第一个结构开始。|اضغط Fast Click للبدء بالبنية الأولى.|Fast Click을 누르면 첫 번째 구조부터 시작합니다.|প্রথম কাঠামো থেকে শুরু করতে Fast Click চাপুন।",
"nvStateSkipped":"Pulada; clique no card para voltar|Skipped; click the card to return|Omitida; haga clic en la tarjeta para volver|Übersprungen; Karte anklicken, um zurückzukehren|Passée ; cliquez sur la carte pour y revenir|Saltata; fai clic sulla scheda per tornare|Pominięto; kliknij kartę, aby wrócić|スキップ済み。カードをクリックすると戻ります|已跳过；点击卡片返回|تم التخطي؛ انقر على البطاقة للعودة|건너뜀. 카드를 클릭하면 돌아갑니다|বাদ দেওয়া হয়েছে; ফিরতে কার্ডে ক্লিক করুন",
"nvSkippedCount":"pulada(s)|skipped|omitida(s)|übersprungen|passée(s)|saltata/e|pominięte|スキップ|已跳过|متخطاة|건너뜀|বাদ",
"layoutTitle":"Vista|View|Vista|Ansicht|Vue|Vista|Widok|表示|视图|العرض|보기|দৃশ্য",
"layoutThree":"Três planos lado a lado|Three planes side by side|Tres planos lado a lado|Drei Ebenen nebeneinander|Trois plans côte à côte|Tre piani affiancati|Trzy płaszczyzny obok siebie|3 断面を横並び|三个平面并排|ثلاثة مستويات جنبًا إلى جنب|세 단면 나란히|তিনটি তল পাশাপাশি",
"layoutLarge":"Vista grande com 3D|Large view with 3D|Vista grande con 3D|Große Ansicht mit 3D|Grande vue avec 3D|Vista grande con 3D|Duży widok z 3D|3D 付き大画面|带 3D 的大视图|عرض كبير مع ثلاثي الأبعاد|3D 포함 큰 보기|3D সহ বড় দৃশ্য",
"layoutSolo":"Maximizar o plano ativo|Maximize the active plane|Maximizar el plano activo|Aktive Ebene maximieren|Agrandir le plan actif|Massimizza il piano attivo|Maksymalizuj aktywną płaszczyznę|アクティブな断面を最大化|最大化当前平面|تكبير المستوى النشط|활성 단면 최대화|সক্রিয় তল বড় করুন",
"nv_anatomy":"Anatomia|Anatomy|Anatomía|Anatomie|Anatomie|Anatomia|Anatomia|解剖|解剖|التشريح|해부|শারীরস্থান",
"nv_chest":"Tórax e vasos|Chest and vessels|Tórax y vasos|Thorax und Gefäße|Thorax et vaisseaux|Torace e vasi|Klatka i naczynia|胸部と血管|胸部和血管|الصدر والأوعية|흉부 및 혈관|বক্ষ ও রক্তনালি",
"nv_findings":"Achados tumorais|Tumor findings|Hallazgos tumorales|Tumorbefunde|Lésions tumorales|Reperti tumorali|Zmiany nowotworowe|腫瘍所見|肿瘤发现|موجودات ورمية|종양 소견|টিউমার সংক্রান্ত প্রাপ্তি",
"nv_bones":"Ossos|Bones|Huesos|Knochen|Os|Ossa|Kości|骨|骨骼|العظام|뼈|হাড়",
"NV_TERMS":"Consulte os termos do NV-Segment-CT nas configurações.|Review NV-Segment-CT terms in Settings.|Revise los términos de NV-Segment-CT en ajustes.|NV-Segment-CT-Bedingungen in den Einstellungen prüfen.|Consultez les conditions de NV-Segment-CT dans les réglages.|Consulta i termini NV-Segment-CT nelle impostazioni.|Sprawdź warunki NV-Segment-CT w ustawieniach.|設定でNV-Segment-CTの利用条件をご確認ください。|在设置中查看 NV-Segment-CT 条款。|راجع شروط NV-Segment-CT في الإعدادات.|설정에서 NV-Segment-CT 약관을 확인하세요.|সেটিংসে NV-Segment-CT-এর শর্ত দেখুন।",
"NV_ABSENT":"Pesos do NV-Segment-CT indisponíveis.|NV-Segment-CT weights unavailable.|Pesos de NV-Segment-CT no disponibles.|NV-Segment-CT-Gewichte fehlen.|Poids NV-Segment-CT indisponibles.|Pesi NV-Segment-CT assenti.|Brak wag NV-Segment-CT.|NV-Segment-CTの重みがありません。|缺少 NV-Segment-CT 权重。|أوزان النموذج غير متاحة.|NV-Segment-CT 가중치 없음.|NV-Segment-CT ওজন নেই।",
"NV_CT":"Disponível para TC.|Available for CT.|Disponible para TC.|Für CT verfügbar.|Disponible en TDM.|Disponibile per TC.|Dostępne dla TK.|CTで使用できます。|适用于 CT。|متاح للتصوير المقطعي.|CT에서 사용 가능.|সিটির জন্য উপলব্ধ।",
"NV_UNKNOWN":"Nenhuma estrutura reconhecida neste ponto.|No structure recognized at this point.|No se reconoció una estructura en este punto.|Hier wurde keine Struktur erkannt.|Aucune structure reconnue ici.|Nessuna struttura riconosciuta qui.|Nie rozpoznano struktury w tym punkcie.|この点で構造を認識できません。|此处未识别出结构。|لم يتم التعرّف على بنية في هذه النقطة.|이 지점에서 구조가 인식되지 않았습니다.|এই বিন্দুতে কোনো গঠন শনাক্ত হয়নি।",
"NV_POINT":"Escolha um ponto dentro da região selecionada.|Choose a point inside the selected region.|Elija un punto en la región seleccionada.|Punkt im gewählten Bereich wählen.|Choisissez un point dans la région sélectionnée.|Scegli un punto nella regione selezionata.|Wybierz punkt w wybranym obszarze.|選択範囲内をクリックしてください。|请在所选区域内选点。|اختر نقطة داخل المنطقة المحددة.|선택 영역 안의 점을 선택하세요.|নির্বাচিত অঞ্চলে একটি বিন্দু বাছুন।",
"studioNotice":"Não é dispositivo médico|Not a medical device|No es un dispositivo médico|Kein Medizinprodukt|Pas un dispositif médical|Non è un dispositivo medico|To nie jest wyrób medyczny|医療機器ではありません|非医疗器械|ليس جهازًا طبيًا|의료기기가 아닙니다|চিকিৎসা যন্ত্র নয়",
"opacity":"Opacidade 3D|3D opacity|Opacidad 3D|3D-Deckkraft|Opacité 3D|Opacità 3D|Krycie 3D|3D不透明度|3D 不透明度|عتامة ثلاثية الأبعاد|3D 불투명도|৩ডি অস্বচ্ছতা",
"nvExclude":"Excluir|Exclude|Excluir|Ausschließen|Exclure|Escludi|Wyklucz|除外|排除|استبعاد|제외|বাদ দিন",
"nvAdd":"Adicionar à fila|Add to queue|Añadir a la cola|Einreihen|Ajouter à la file|Aggiungi alla coda|Dodaj do kolejki|キューに追加|加入队列|إضافة إلى القائمة|대기열에 추가|সারিতে যোগ করুন",
"nvReview":"Revisar|Review|Revisar|Prüfen|Vérifier|Verifica|Sprawdź|確認|检查|مراجعة|검토|পর্যালোচনা",
"nvTruncated":"Limite do recorte atingido. Revise as bordas antes de adicionar.|Crop limit reached. Check the edges before adding.|Límite de recorte alcanzado. Revise los bordes.|Ausschnittgrenze erreicht. Ränder prüfen.|Limite de recadrage atteinte. Vérifiez les bords.|Limite raggiunto. Controlla i bordi.|Osiągnięto granicę. Sprawdź krawędzie.|切り取り範囲の端を確認してください|已达裁剪边界，请检查边缘|بلغ حد القص. راجع الحواف|잘라내기 경계를 확인하세요|সীমানা পরীক্ষা করুন",
"nvBlocks":"Blocos|Blocks|Bloques|Blöcke|Blocs|Blocchi|Bloki|ブロック|块|كتل|블록|ব্লক",
"nvAccept":"Adicionar ao caso|Add to case|Añadir al caso|Zum Fall hinzufügen|Ajouter au cas|Aggiungi al caso|Dodaj do przypadku|ケースに追加|添加到病例|إضافة إلى الحالة|케이스에 추가|কেসে যোগ করুন",
"nvQueueHelp":"Revise cada sugestão e adicione ao caso. Só Salvar grava um novo RTSTRUCT.|Review and add each suggestion. Only Save writes a new RTSTRUCT.|Revise y añada cada sugerencia. Solo Guardar crea un RTSTRUCT.|Vorschläge prüfen und hinzufügen. Erst Speichern erstellt ein RTSTRUCT.|Vérifiez et ajoutez chaque proposition. Enregistrez pour créer un RTSTRUCT.|Controlla e aggiungi le proposte. Salva per creare un RTSTRUCT.|Sprawdź i dodaj sugestie. Zapisz, aby utworzyć RTSTRUCT.|候補を確認、追加。保存でRTSTRUCTを作成します。|检查并添加建议，保存时才写入 RTSTRUCT。|راجع الاقتراحات وأضفها ثم احفظ لإنشاء RTSTRUCT.|검토 후 추가하세요. 저장하면 RTSTRUCT가 생성됩니다.|যাচাই করে যোগ করুন। সংরক্ষণে RTSTRUCT তৈরি হবে।",
"nvBack":"Voltar à fila|Back to queue|Volver a la cola|Zurück zur Liste|Retour à la file|Torna alla coda|Wróć do kolejki|キューに戻る|返回队列|العودة للقائمة|대기열로|সারিতে ফিরুন",
"studioHelp":"Alterne a vista principal pelo botão de ampliar. Clique com o botão direito para ver as ferramentas. As sugestões da IA já vêm suavizadas e exigem revisão.|Enlarge a view to swap it with the main view. Right-click for tools. Review the smoothed AI suggestions.|Amplíe una vista para intercambiarla. Clic derecho para herramientas. Revise las sugerencias suavizadas.|Ansicht vergrößern. Rechtsklick öffnet Werkzeuge. Geglättete Vorschläge prüfen.|Agrandissez une vue. Clic droit pour les outils. Vérifiez les propositions lissées.|Ingrandisci una vista. Tasto destro per gli strumenti. Verifica le proposte smussate.|Powiększ widok. Prawy przycisk otwiera narzędzia. Sprawdź wygładzone sugestie.|拡大で主画面を切替。右クリックでツール。平滑化した候補を確認してください。|放大切换主视图。右键打开工具。请检查平滑后的建议。|كبّر العرض للتبديل. زر الفأرة الأيمن للأدوات. راجع الاقتراحات المنعّمة.|확대하여 보기를 전환하세요. 오른쪽 클릭으로 도구를 열고 보정된 제안을 검토하세요.|বড় করে দৃশ্য বদলান। ডান ক্লিকে সরঞ্জাম খুলুন। মসৃণ প্রস্তাব যাচাই করুন।",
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
.rce-nv-card[data-state=done]{opacity:.6}.rce-dialog button.rce-nv-card[data-state=skipped]{border-style:dashed;color:#9fb4d1}
.rce-nv-card[data-state=skipped] .rce-nv-card-mark{color:#d8b46a}
.rce-nv-bar[data-armed=true] .rce-nv-fast{box-shadow:0 0 0 3px #4da3ff55}
.rce-dialog button.rce-nv-fast{font-weight:600;letter-spacing:.01em;background:#13304f;color:#a9d4ff;border-color:#2f5f93}.rce-dialog button.rce-nv-fast:hover:not(:disabled){background:#183d63}
.rce-nv-field optgroup.rce-nv-findings{color:var(--warn,#E1B23B);font-weight:700}.rce-nv-field optgroup.rce-nv-findings option{color:#e3edf9;font-weight:400}
.rce-tool-row{display:flex;align-items:center;gap:8px;min-width:0}.rce-tool-slot{flex:1;min-width:0}
.rce-layout{display:flex;gap:2px;flex:none;padding:2px;border:1px solid #2b3c56;border-radius:8px;background:#0b1626}
.rce-dialog button.rce-layout-bt{width:30px;height:28px;display:grid;place-items:center;padding:0;border:0;border-radius:6px;background:transparent;color:#9cb7d4;cursor:pointer;transition:background-color 150ms,color 150ms}
.rce-dialog button.rce-layout-bt svg{width:19px;height:19px}.rce-dialog button.rce-layout-bt:hover{color:#dce8fa;background:#16263b}
.rce-dialog button.rce-layout-bt[aria-checked=true]{background:#16314d;color:#fff;box-shadow:inset 0 0 0 1px var(--accent,#4da3ff)}
.rce-dialog button.rce-layout-bt:focus-visible{outline:2px solid var(--accent,#4da3ff);outline-offset:1px}
.rce-plane-frame .rce-planes[data-layout=tres]{grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:minmax(0,1fr)}
.rce-plane-frame .rce-planes[data-layout=tres]>.rce-pane[data-slot]{grid-row:1;grid-column:auto;display:flex}
.rce-plane-frame .rce-planes[data-layout=tres]>.rce-pane[data-plane=scene]{display:none}
@media(max-width:680px){.rce-plane-frame .rce-planes[data-layout=tres]{grid-template-columns:1fr;grid-template-rows:repeat(3,minmax(0,1fr))}}.rce-dialog button.rce-nv-card[data-state=failed]{border-color:#a2525b;color:#ffb3ba}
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
  var nv={choice:null,active:false,open:false,automatic:false,points:[],request:null,serial:0,roi:0,smooth:nvStoredSmooth(),batch:0,review:null,labels:[],templates:[],tpl:null,cur:-1,fast:false,jobs:new Map(),poll:0,pollFails:0,applying:false};
  function nvStoredSmooth(){try{const v=Number(localStorage.getItem('radai.editor.nvSmooth'));return Number.isFinite(v)&&v>=.5&&v<=10?Math.round(v*2)/2:1}catch(_){return 1}}
  const nvToggle=button('nvTitle',()=>toggleNV(!nv.open)),nvBar=node('section','rce-nv-bar'),nvInner=node('div','rce-nv-inner'),nvContent=node('div','rce-nv-content');
  const nvText=node('div','rce-nv-text'),nvBanner=node('div','rce-nv-banner',t('nvTitle')),nvHint=node('p','rce-nv-hint',t('nvHint')),nvWait=node('small','rce-nv-wait',t('nvWait'));
  const nvControls=node('div','rce-nv-controls'),nvPickLabel=node('label','rce-nv-field rce-nv-pick',t('nvStructure')),nvPick=node('select'),nvTplLabel=node('label','rce-nv-field rce-nv-tpl',t('nvTemplate')),nvTpl=node('select'),nvInfo=node('small','rce-nv-info');
  const nvSmooth=node('div','rce-nv-smooth'),nvStepper=node('div','rce-nv-stepper'),nvLess=iconButton(t('smoothLess'),'\u2212','rce-nv-step'),nvMore=iconButton(t('smoothMore'),'+','rce-nv-step');
  const nvSmoothOut=node('div','rce-smooth-value rce-nv-smooth-value'),nvDigits=node('span','rce-digits'),nvUnit=node('span','rce-smooth-unit','mm');
  const nvQueue=node('div','rce-nv-queue'),nvQueueHead=node('div','rce-nv-queue-head'),nvQueueTitle=node('span','rce-nv-queue-title'),nvQueueCount=node('span','rce-nv-queue-count'),nvQueueClear=button('nvClearQueue',()=>chooseTemplate('')),nvCards=node('div','rce-nv-cards'),nvRetry=button('nvRetry',retryFailed);
  const nvActions=node('div','rce-nv-actions'),nvClose=button('nvClose',()=>toggleNV(false)),nvApply=button('nvAccept',applyNV,true);
  const nvFast=button('nvFast',()=>beginFast(true)),nvSkip=button('nvSkip',skipCard);nvFast.classList.add('rce-nv-fast');nvSkip.classList.add('rce-nv-skip');nvFast.hidden=true;nvSkip.hidden=true;
  nvToggle.classList.add('rce-nv-toggle');nvToggle.disabled=true;nvToggle.setAttribute('aria-expanded','false');nvApply.disabled=true;
  nvBar.dataset.open='false';nvBar.inert=true;nvBar.setAttribute('aria-label',t('nvTitle'));nvBanner.setAttribute('role','status');nvInfo.setAttribute('aria-live','polite');
  nvSmoothOut.tabIndex=0;nvSmoothOut.setAttribute('role','spinbutton');nvSmoothOut.setAttribute('aria-label',t('smoothBefore'));nvSmoothOut.setAttribute('aria-valuemin','0.5');nvSmoothOut.setAttribute('aria-valuemax','10');
  nvSmoothOut.append(nvDigits,nvUnit);nvStepper.append(nvLess,nvSmoothOut,nvMore);nvSmooth.append(node('span','rce-nv-smooth-name',t('smoothBefore')),nvStepper);
  nvQueue.hidden=true;nvTplLabel.hidden=true;nvCards.setAttribute('aria-label',t('nvTemplate'));nvQueueHead.append(nvQueueTitle,nvQueueCount,nvRetry,nvQueueClear);nvRetry.hidden=true;nvQueue.append(nvQueueHead,nvCards);
  const nvAdd=button('nvAdd',()=>{const item=nv.labels.find(l=>String(l.id)===nvPick.value);if(item)appendLabels([item.id],t('nvTemplate'));});
  const nvExclude=button('nvExclude',()=>{nvExclude.setAttribute('aria-pressed',String(nvExclude.getAttribute('aria-pressed')!=='true'));});
  const nvCancel=button('cancel',()=>{if(nv.review)clearReview();else chooseNV(nv.choice);});
  const help=node('details','rce-nv-help'),summary=node('summary','','?');summary.title=t('nvTitle');
  help.append(summary,nvHint,nvWait,node('p','',t('nvQueueHelp')),nvSmooth);
  nvPickLabel.append(nvPick);nvTplLabel.append(nvTpl);nvText.append(nvBanner,help);
  nvControls.append(nvTplLabel,nvPickLabel,nvAdd,nvExclude,nvInfo);
  nvActions.append(nvClose,nvSkip,nvFast,nvCancel,nvApply);nvCancel.hidden=true;nvAdd.disabled=true;
  nvContent.append(nvText,nvControls,nvActions,nvQueue);nvInner.append(nvContent);nvBar.append(nvInner);tabs.before(nvToggle);
  nvPick.onchange=()=>{nvAdd.disabled=!nvPick.value;if(!nv.tpl)chooseNV(nv.labels.find(i=>String(i.id)===nvPick.value)||null);};
  nvTpl.onchange=()=>chooseTemplate(nvTpl.value);
  // GUARDA: a suavizacao fica na estacao e vale para toda estrutura inserida, sem voltar a zero entre elas.
  function setNVSmooth(x,dir){x=Math.round(Math.max(.5,Math.min(10,Number(x)||1))*2)/2;const first=!nvDigits.dataset.text;if(x===nv.smooth&&!first)return;nv.smooth=x;
   try{localStorage.setItem('radai.editor.nvSmooth',String(x))}catch(_){}
   paintDigits(nvDigits,Number(x).toLocaleString(document.documentElement.lang||'pt-BR',{minimumFractionDigits:1,maximumFractionDigits:1}),dir||1);
   nvSmoothOut.setAttribute('aria-valuenow',String(x));nvSmoothOut.setAttribute('aria-valuetext',x?formatMM(x):t('smoothOff'));nvSmoothOut.title=x?formatMM(x):t('smoothOff');nvSmoothOut.dataset.off=String(!x);nvLess.disabled=x<=.5;nvMore.disabled=x>=10;}
  nvLess.onclick=()=>setNVSmooth(nv.smooth-.5,-1);nvMore.onclick=()=>setNVSmooth(nv.smooth+.5,1);
  nvSmoothOut.addEventListener('keydown',e=>{const k=e.key;if(k==='ArrowUp'||k==='ArrowRight'){e.preventDefault();setNVSmooth(nv.smooth+.5,1)}else if(k==='ArrowDown'||k==='ArrowLeft'){e.preventDefault();setNVSmooth(nv.smooth-.5,-1)}else if(k==='Home'){e.preventDefault();setNVSmooth(0,-1)}else if(k==='End'){e.preventDefault();setNVSmooth(10,1)}});
  setNVSmooth(nv.smooth,1);
  function nvAuth(){return {s:E.session.session,csrf:E.session.csrf,revision:E.session.revision,lang:document.documentElement.lang||'pt-BR'}}
  function queueCall(path,data){return call(path,Object.assign({s:E.session.session,csrf:E.session.csrf},data))}
  function tplName(tp){return tp.origin!=='proprio'&&window.radaiFrase?window.radaiFrase(tp.name):tp.name}
  async function setupNV(){
   clearTimeout(nv.poll);nv.poll=0;nv.jobs.clear();nv.tpl=null;nv.cur=-1;nvCards.replaceChildren();
   try{const data=await call('nv-catalog',nvAuth());if(E.closed)return;nvToggle.disabled=!!data.error_code;nvToggle.title=data.error_code?t(data.error_code):'';
    if(data.error_code){nvToggle.setAttribute('aria-label',t('nvTitle')+' · '+t(data.error_code));return;}
    nv.labels=data.labels||[];const auto=node('option','',t('nvAuto'));auto.value='';nvPick.replaceChildren(auto);
    for(const key of ['anatomy','chest','bones','findings']){
     const group=node('optgroup');group.label=t('nv_'+key);if(key==='findings')group.className='rce-nv-findings';
     for(const item of nv.labels.filter(i=>i.group===key).sort((a,b)=>a.name.localeCompare(b.name,document.documentElement.lang||'pt-BR'))){const o=node('option','',item.name);o.value=String(item.id);group.append(o)}
     if(group.children.length)nvPick.append(group);
    }
    nv.templates=(data.templates||[]).filter(tp=>(tp.labels||[]).some(i=>nv.labels.some(l=>l.id===i)));
    const none=node('option','',t('nvNoTemplate'));none.value='';nvTpl.replaceChildren(none);
    for(const origin of ['click','padrao','proprio']){
     const group=node('optgroup');group.label=t({click:'nvClickProtocols',padrao:'nvDefaults',proprio:'nvOwn'}[origin]);
     for(const tp of nv.templates.filter(x=>x.origin===origin)){const o=node('option','',tplName(tp)+' · '+tp.labels.length);o.value=tp.id;group.append(o)}
     if(group.children.length)nvTpl.append(group);
    }
    nvTplLabel.hidden=!nv.templates.length;paintQueue();
    // Só o atalho explícito de segmentação abre o painel de IA.
    if(cfg.nvFirst&&!nv.open&&!E.closed)toggleNV(true);
   }catch(err){nvToggle.title=err.message;}
  }
  function toggleNV(open){
   open=!!open&&!nvToggle.disabled&&!!E.session&&E.initialReady;
   if(!open&&nvBar.contains(document.activeElement))nvToggle.focus({preventScroll:true});
   nv.open=open;syncDock();nvBar.dataset.open=String(open);nvBar.inert=!open;nvToggle.setAttribute('aria-expanded',String(open));
   if(open){E.showClickPlane?.();closeMenu(false);inter.hidden=true;if(nv.tpl){resetNV(false,true);nv.active=true;d.dataset.wand='true';paintQueue();}else chooseNV(null);}else resetNV(true);
   refreshControls();
  }
  function stopNVThinking(){nv.thinking?.parar();nv.thinking=null}
  function queueBusy(){for(const c of nv.tpl?.cards||[])if(['queued','running','ready','applying'].includes(c.state))return true;return false}
  function resetNV(release,quiet){
   stopNVThinking();clearInterval(nv.manualTimer);nv.manualTimer=null;nv.review=null;
   nvCancel.hidden=true;nvExclude.setAttribute('aria-pressed','false');nvBar.removeAttribute('aria-busy');
   nv.serial++;nv.request?.abort();nv.request=null;nv.points=[];nv.active=false;nv.choice=null;nv.automatic=false;nv.roi=0;
   nvApply.disabled=true;d.dataset.wand='false';E.preview=null;nvInfo.textContent='';
   // A fila pode terminar em segundo plano. Só uma confirmação adiciona a sugestão à sessão.
   if(release&&E.session&&!queueBusy())nv.releasing=call('nv-release',nvAuth()).catch(()=>{});if(!quiet&&E.initialReady&&!E.closed&&!E.suspended)showPlanes();
  }
  function chooseNV(item,quiet){
   resetNV(false,quiet);nv.active=nv.open;nv.automatic=!item;nv.choice=item;d.dataset.wand=String(nv.open);nvPick.value=item?String(item.id):'';nvAdd.disabled=!item;
   nvExclude.disabled=!item||!!(item.parts?.length&&!item.point);
   nvBanner.textContent=item?t('nvClick')+' · '+item.name:t('nvAuto');
   if(nv.open&&!quiet)E.planes[E.active]?.canvas.focus({preventScroll:true});
  }
  function clearReview(){
   nv.review=null;E.preview=null;nvApply.disabled=true;nvCancel.hidden=true;nvInfo.textContent='';paintQueue();showPlanes();
  }
  function appendLabels(ids,title){
   if(nv.applying||E.busy||nv.request)return;
   if(!nv.tpl){resetNV(false,true);nv.tpl={name:title,cards:[]};nv.fast=false;nv.cur=-1;nv.active=nv.open;d.dataset.wand=String(nv.open);}
   const cards=nv.tpl.cards,seen=new Set(cards.map(c=>c.item.id));
   for(const id of ids){
    const item=nv.labels.find(l=>l.id===id);if(!item||seen.has(id))continue;
    seen.add(id);cards.push({item,state:'todo',job:null,roi:null,error:'',el:null});
   }
   if(title!==nv.tpl.name)nv.tpl.name=t('nvTemplate');
   if(nv.fast&&nv.cur<0)advanceCard();
   nvPick.value='';nvAdd.disabled=true;nvTpl.value='';paintQueue();showPlanes();
  }
  function clearJobs(){
   nv.batch++;clearTimeout(nv.poll);
   const jobs=[...nv.jobs.keys()];nv.jobs.clear();
   if(jobs.length&&E.session)queueCall('nv-queue-cancel',{jobs}).catch(()=>{});
   nv.tpl=null;nv.cur=-1;nv.fast=false;nv.review=null;nv.lastCur=-1;nvCards.replaceChildren();
  }
  function chooseTemplate(id){
   if(nv.applying||E.busy)return;
   const tp=nv.templates.find(x=>x.id===id);
   if(tp)appendLabels(tp.labels,tplName(tp));
   else if(!id){clearJobs();nvTpl.value='';chooseNV(null);paintQueue();}
  }
  function cardMark(state){return {todo:'nvStateTodo',queued:'nvStateQueued',running:'nvStateRunning',ready:'nvReview',applying:'nvStateRunning',done:'nvStateDone',failed:'nvStateFailed',skipped:'nvStateSkipped'}[state]||'nvStateTodo'}
  function firstOpen(){const cards=nv.tpl?nv.tpl.cards:[];let i=cards.findIndex(c=>['todo','failed'].includes(c.state));if(i<0)i=cards.findIndex(c=>c.state==='skipped');return i}
  function beginFast(focus){
   if(!nv.tpl)return false;const i=firstOpen();if(i<0){status(t('nvQueueDone'));return false}
   nv.fast=true;nv.cur=i;if(!nv.open)toggleNV(true);nv.active=nv.open;d.dataset.wand=String(nv.open);paintQueue();
   if(focus)E.planes[E.active]?.canvas.focus({preventScroll:true});return true;
  }
  function skipCard(){
   const c=nv.tpl?.cards[nv.cur];if(!c||!nv.fast)return;
   c.state='skipped';advanceCard();paintQueue();E.planes[E.active]?.canvas.focus({preventScroll:true});
  }
  function paintQueue(){
   const on=!!nv.tpl;nvQueue.hidden=!on;
   nvBar.dataset.review=String(!!nv.review);
   if(nvTpl.options.length)nvTpl.options[0].textContent=on?'+ '+t('nvTemplate'):t('nvNoTemplate');
   nvPickLabel.hidden=false;nvExclude.hidden=on;nvApply.hidden=on&&!nv.review;nvQueueClear.disabled=nv.applying;nvRetry.hidden=!canRetry().length;nvRetry.disabled=nv.applying||!!nv.review;nvFast.hidden=!on;nvSkip.hidden=!on;nvBar.dataset.queue=String(on);nvHint.textContent=t(on?'nvQueueHint':'nvHint');
   if(!on){nvBar.dataset.armed='false';return;}
   const cards=nv.tpl.cards,done=cards.filter(c=>c.state==='done').length,ready=cards.filter(c=>c.state==='ready').length,work=cards.filter(c=>['queued','running','applying'].includes(c.state)).length,skipped=cards.filter(c=>c.state==='skipped').length;
   const armed=!nv.fast&&firstOpen()>=0;nvBar.dataset.armed=String(armed);nvFast.disabled=firstOpen()<0||(nv.fast&&nv.cur>=0);nvSkip.disabled=!(nv.fast&&nv.cur>=0);
   nvQueueTitle.textContent=nv.tpl.name;nvQueueCount.textContent=done+' / '+cards.length+(ready?' · '+t('nvReview')+' '+ready:'')+(work?' · '+work+' '+t('nvInProgress'):'')+(skipped?' · '+skipped+' '+t('nvSkippedCount'):'');
   cards.forEach((c,i)=>{
    if(!c.el){c.el=node('button','rce-nv-card');c.el.type='button';const dot=node('i','rce-nv-card-dot');dot.style.background='rgb('+(c.item.color||[255,197,67]).join(',')+')';
     c.el.append(dot,node('span','rce-nv-card-name',c.item.card||c.item.name),node('span','rce-nv-card-mark'));c.el.onclick=()=>pickCard(i);nvCards.append(c.el);}
    c.el.dataset.state=c.state;c.el.dataset.truncated=String(!!c.truncated);c.el.setAttribute('aria-pressed',String(nv.review===c));if(i===nv.cur)c.el.setAttribute('aria-current','step');else c.el.removeAttribute('aria-current');
    const mark=c.el.lastChild;mark.textContent=c.state==='ready'?(c.truncated?'!':'＋'):c.state==='done'?'\u2713':c.state==='failed'?'!':c.state==='skipped'?'\u00bb':'';
    c.el.title=(c.item.label||c.item.roi)+' · '+t(cardMark(c.state))+(c.truncated?' · '+t('nvTruncated'):'')+(c.state==='failed'&&c.error?' · '+c.error:'');c.el.setAttribute('aria-label',(c.item.card||c.item.name)+' · '+t(cardMark(c.state)));
   });
   if(!nv.review&&nv.lastCur!==nv.cur)nv.tpl.cards[nv.cur]?.el?.scrollIntoView({block:'nearest',inline:'nearest'});nv.lastCur=nv.cur;
   nvBanner.textContent=nv.review?t('nvReview')+' · '+nv.review.item.name:nv.cur>=0?t('nvClick')+' · '+(nv.tpl.cards[nv.cur].item.card||nv.tpl.cards[nv.cur].item.name):t(armed?'nvFastHint':work?'nvQueueWait':ready?'nvReview':'nvQueueDone');
  }
  function pickCard(i){
   const c=nv.tpl?.cards[i];if(!c||E.busy||nv.applying||['queued','running','applying','done'].includes(c.state))return;
   if(c.state==='ready'&&c.preview){
    nv.review=c;E.preview=c.preview;nv.roi=0;nv.shown=null;nvApply.disabled=true;
    if(c.sample){const pane=E.planes[c.sample.plane];pane.index=c.sample.index;activate(c.sample.plane);}
    nvCancel.hidden=false;nvCancel.textContent=t('nvBack');
    nvInfo.textContent=nvResult(c);nvInfo.dataset.warning=String(!!c.truncated);paintQueue();dock.scrollTop=0;showPlanes();return;
   }
   if(nv.review)clearReview();
   if(!nv.open)toggleNV(true);nv.fast=true;nv.cur=i;nv.active=nv.open;d.dataset.wand=String(nv.open);paintQueue();E.planes[E.active]?.canvas.focus({preventScroll:true});
  }
  function advanceCard(){const cards=nv.tpl.cards,n=cards.length;for(let k=1;k<=n;k++){const j=(nv.cur+k)%n;if(['todo','failed'].includes(cards[j].state)){nv.cur=j;return}}nv.cur=-1}
  async function queueClick(a,e){
   e.preventDefault();if(e.button!==0||e.altKey||!E.session||E.closed)return;
   if(nv.review||nv.applying||E.busy||(!nv.fast&&!beginFast(false)))return;
   const card=nv.tpl.cards[nv.cur];if(!card){status(t('nvQueueDone'));return;}
   const p=E.planes[a],f=point(p,e);if(!p.loaded||!f)return;
   p.canvas.focus({preventScroll:true});
   card.sample={plane:a,index:p.index,x:f[0],y:f[1],label:1};sendCard(card);
  }
  function canRetry(){return (nv.tpl?.cards||[]).filter(c=>c.state==='failed'&&c.sample)}
  function retryFailed(){if(!nv.review&&!nv.applying&&!E.busy&&E.session&&!E.closed)canRetry().forEach(sendCard);}
  async function sendCard(card){
   card.state='queued';card.error='';card.job=null;if(nv.fast&&nv.tpl.cards[nv.cur]===card)advanceCard();paintQueue();
   const batch=nv.batch,revision=E.session.revision;
   try{await nv.releasing;if(batch!==nv.batch||E.closed)return;const r=await queueCall('nv-queue',{revision,smooth_mm:nv.smooth,label:card.item.id,lang:document.documentElement.lang||'pt-BR',sample:card.sample});
    if(E.closed||batch!==nv.batch){if(!E.closed)queueCall('nv-queue-cancel',{jobs:[r.job]}).catch(()=>{});return;}
    card.job=r.job;nv.jobs.set(r.job,card);syncQueue(r,false);
   }catch(err){if(E.closed||batch!==nv.batch)return;card.state='failed';card.error=err.message;status(err.message,true);if(nv.cur<0)nv.cur=nv.tpl?.cards.indexOf(card)??-1;paintQueue();}
  }
  function syncQueue(r,polled){
   const drop=[];
   for(const j of (r&&r.jobs)||[]){const c=nv.jobs.get(j.job);if(!c||c.state==='ready')continue;
    if(['applying','done'].includes(c.state))continue;
    c.truncated=j.truncated;c.smooth_mm=j.smooth_mm;c.blocks=j.blocks;c.max_blocks=j.max_blocks;
    c.state=j.state==='cancelled'?'failed':j.state;c.preview=j.preview_id;c.seconds=j.seconds;c.device=j.device;c.grouped=!!j.group;
    if(c.state==='failed'){c.error=errorText(j.error_code||'NV_ERROR');drop.push(j.job);}
   }
   for(const [id,c] of nv.jobs){
    if(polled&&polled.has(id)&&!r.jobs.some(j=>j.job===id)&&['queued','running'].includes(c.state)){c.state='failed';c.error=errorText('NV_CANCEL');}
    if(c.state==='failed')nv.jobs.delete(id);
   }
   if(drop.length)queueCall('nv-queue-cancel',{jobs:drop}).catch(()=>{});
   if(nv.tpl&&nv.fast&&nv.cur<0)advanceCard();
   if(!nv.review){
    const running=[...nv.jobs.values()].find(x=>x.state==='running');
    const ready=[...nv.jobs.values()].filter(x=>x.state==='ready');
    nvInfo.textContent=running?.blocks?nvResult(running):ready.length?t('nvReview')+' · '+ready.length:'';
   }
   paintQueue();schedulePoll();
  }
  function schedulePoll(){
   clearTimeout(nv.poll);nv.poll=0;if(E.closed||E.suspended||!E.session)return;
   for(const c of nv.jobs.values())if(['queued','running'].includes(c.state)){nv.poll=setTimeout(pollQueue,1200);return}
  }
  async function pollQueue(){
   nv.poll=0;if(E.closed||!E.session)return;
   const batch=nv.batch,ids=new Set(nv.jobs.keys());
   try{const r=await queueCall('nv-queue-state',{});if(batch!==nv.batch||E.closed)return;nv.pollFails=0;syncQueue(r,ids);}
   catch(err){if(batch!==nv.batch||E.closed)return;if(++nv.pollFails>=5){
     const pending=[];
     for(const [id,c] of nv.jobs)if(['queued','running'].includes(c.state)){
      pending.push(id);c.state='failed';c.error=err.message;nv.jobs.delete(id);
     }
     if(pending.length)queueCall('nv-queue-cancel',{jobs:pending}).catch(()=>{});
     nv.pollFails=0;paintQueue();status(err.message,true);return;
    }schedulePoll();}
  }
  async function applyQueue(){
   if(nv.applying||E.closed||E.suspended||!E.session||!E.initialReady||E.busy||hasDrag())return;
   const c=nv.review;if(!c||c.state!=='ready'||!c.preview||E.preview!==c.preview)return;
   nv.applying=true;c.state='applying';paintQueue();
   try{
    const before=new Set((E.session.rois||[]).map(r=>r.id)),r=await mutate('nv-apply',{preview_id:c.preview});
    if(E.closed)return;
    if(!r){c.state='failed';c.error=t('failed');queueCall('nv-queue-cancel',{jobs:[c.job]}).catch(()=>{});}
    else{const added=(r.rois||[]).find(i=>!before.has(i.id));c.state='done';c.roi=added?.id??null;if(added){E.roi=added.id;E.visible.add(added.id);setTab(false);}consume(r);
     nvInfo.textContent=t('nvTime')+' · '+c.seconds+' s · '+String(c.device||'').toUpperCase()+(c.grouped?' · '+t('nvBatched'):'');
     if(added)status(t('nvInserted')+' · '+added.name);}
    nv.jobs.delete(c.job);
   }finally{nv.applying=false;if(!E.closed)clearReview();}
  }
  function nvResult(item){
   const blocks=item.blocks?t('nvBlocks')+' '+item.blocks+(item.max_blocks?' / '+item.max_blocks:''):'';
   return [item.truncated?t('nvTruncated'):'',blocks,item.smooth_mm?formatMM(item.smooth_mm):'',item.seconds!=null?item.seconds+' s':'',String(item.device||'').toUpperCase()].filter(Boolean).join(' · ');
  }
  function previewDrawn(token,layer,plane){
   if(!nv.active||!token||E.preview!==token||E.closed||E.suspended||nv.request||nv.applying)return;
   if((layer.polygons?.length||layer.points?.length)&&E.planes[plane].canvas.clientWidth){
    nv.shown=token;nvApply.disabled=false;
   }
  }
  function previewFailed(token){
   if(!token||token!==E.preview||!nv.active||E.closed||E.suspended)return;
   if(nv.shown!==token){nvApply.disabled=true;status(t('failed'),true);}
  }
  async function nvClick(a,e,fixed){
   if(nv.tpl){queueClick(a,e);return;}
   e.preventDefault();if(e.button!==0||!E.session||E.busy||nv.request)return;
   const p=E.planes[a],f=fixed?null:point(p,e);if(!fixed&&(!p.loaded||!f))return;
   const revision=E.session.revision;
   p.canvas.focus();const sample=fixed||{plane:a,index:p.index,x:f[0],y:f[1],label:e.altKey||nvExclude.getAttribute('aria-pressed')==='true'?0:1};
   if(!sample.label&&(nvExclude.disabled||!nv.points.length)){status(t('NV_POINT'),true);return;}
   const samples=[...nv.points,sample],seq=++nv.serial,ctrl=new AbortController();nv.request=ctrl;
   nvApply.disabled=true;nvInfo.textContent=t('busy');nvBar.setAttribute('aria-busy','true');if(window.uiPensando){nv.thinking=window.uiPensando(nvInfo);nv.thinking.dizer([t('busy')]);}
   nvCancel.hidden=false;nvCancel.textContent=t('cancel');nvInfo.dataset.warning='false';
   const timer=nv.manualTimer=setInterval(async()=>{
    if(seq!==nv.serial||!nv.request||nv.pollingManual)return;
    nv.pollingManual=true;
    try{const state=await queueCall('nv-queue-state',{});if(seq===nv.serial&&nv.request&&state.manual?.blocks){stopNVThinking();nvInfo.textContent=nvResult(state.manual);}}
    catch(_){}finally{nv.pollingManual=false;}
   },1200);
   try{await nv.releasing;if(seq!==nv.serial||E.closed)return;const resp=await fetch('/api/contour-edit/ai-point',{method:'POST',headers:{'Content-Type':'application/json'},signal:ctrl.signal,body:JSON.stringify(Object.assign(nvAuth(),{samples,label:nv.choice?.id??null,roi:0,smooth_mm:nv.smooth}))});
    const data=await resp.json();if(seq!==nv.serial||E.closed)return;if(!resp.ok)throw Error(errorText(data.error));
    nv.request=null;stopNVThinking();
    if(data.identified){chooseNV(data.identified);nvInfo.textContent=data.identified.name;
     if(!data.cached&&!fixed&&revision===E.session.revision)await nvClick(a,e,sample);
    }else{nv.points=samples;E.preview=data.preview_id;nv.shown=null;nvApply.disabled=true;nvInfo.textContent=nvResult(data);nvInfo.dataset.warning=String(!!data.truncated);showPlanes();}
   }catch(err){if(seq===nv.serial&&err.name!=='AbortError'){status(err.message,true);stopNVThinking();nvInfo.textContent=err.message;E.preview=null;nvApply.disabled=true;showPlanes()}}
   finally{clearInterval(timer);if(seq===nv.serial){nv.request=null;nvCancel.hidden=true;nvBar.removeAttribute('aria-busy')}}
  }
  async function applyNV(){
   if(nvApply.disabled||!E.preview||!nv.open||nv.shown!==E.preview||E.busy)return;
   if(nv.tpl)return applyQueue();
   const before=new Set((E.session.rois||[]).map(r=>r.id)),r=await mutate('nv-apply',{preview_id:E.preview});
   if(!r)return;const added=(r.rois||[]).find(i=>!before.has(i.id));
   if(added){E.roi=added.id;E.visible.add(added.id);}
   chooseNV(null,true);setTab(false);consume(r);
   if(added){status(t('nvInserted')+' · '+added.name);rois.querySelector('[data-roi="'+added.id+'"]')?.scrollIntoView({block:'nearest'});}
   E.planes[E.active]?.canvas.focus({preventScroll:true});
  }
  d.addEventListener('contextmenu',e=>{if(nv.active&&e.target.classList.contains('rce-canvas'))e.preventDefault()});
  d.addEventListener('keydown',e=>{if(!nv.open||floating||['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName))return;if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();if(nv.review)clearReview();else if(nv.tpl&&nv.fast&&nv.cur>=0)skipCard();else toggleNV(false)}if(e.key==='Enter'&&e.target.tagName!=='BUTTON'){e.preventDefault();applyNV()}},true);
"""
