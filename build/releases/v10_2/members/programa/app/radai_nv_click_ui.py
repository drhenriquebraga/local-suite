"""Interactive CT prompt panel shared by all entry points into the suite editor."""
LANGS = ("pt-BR","en","es","de","fr","it","pl","ja","zh-CN","ar","ko","bn")
_ROWS = {
"nvTitle":"Segmentar com Click AI|Segment with Click AI|Segmentar con IA|Mit KI segmentieren|Segmenter avec l’IA|Segmenta con IA|Segmentuj z AI|AIでセグメント化|AI 分割|التقسيم بالذكاء الاصطناعي|AI 분할|এআই দিয়ে সেগমেন্ট করুন",
"layoutTitle":"Vista|View|Vista|Ansicht|Vue|Vista|Widok|表示|视图|العرض|보기|দৃশ্য",
"layoutThree":"Três planos lado a lado|Three planes side by side|Tres planos lado a lado|Drei Ebenen nebeneinander|Trois plans côte à côte|Tre piani affiancati|Trzy płaszczyzny obok siebie|3 断面を横並び|三个平面并排|ثلاثة مستويات جنبًا إلى جنب|세 단면 나란히|তিনটি তল পাশাপাশি",
"layoutLarge":"Um plano grande e dois menores|One large plane and two small ones|Un plano grande y dos pequeños|Eine große Ebene und zwei kleine|Un grand plan et deux petits|Un piano grande e due piccoli|Jedna duża płaszczyzna i dwie małe|大きな断面1つと小さな断面2つ|一个大平面和两个小平面|مستوى كبير واثنان صغيران|큰 단면 하나와 작은 단면 두 개|একটি বড় তল ও দুটি ছোট তল",
"layoutSolo":"Maximizar o plano ativo|Maximize the active plane|Maximizar el plano activo|Aktive Ebene maximieren|Agrandir le plan actif|Massimizza il piano attivo|Maksymalizuj aktywną płaszczyznę|アクティブな断面を最大化|最大化当前平面|تكبير المستوى النشط|활성 단면 최대화|সক্রিয় তল বড় করুন",
"NV_TERMS":"Consulte os termos do NV-Segment-CT nas configurações.|Review NV-Segment-CT terms in Settings.|Revise los términos de NV-Segment-CT en ajustes.|NV-Segment-CT-Bedingungen in den Einstellungen prüfen.|Consultez les conditions de NV-Segment-CT dans les réglages.|Consulta i termini NV-Segment-CT nelle impostazioni.|Sprawdź warunki NV-Segment-CT w ustawieniach.|設定でNV-Segment-CTの利用条件をご確認ください。|在设置中查看 NV-Segment-CT 条款。|راجع شروط NV-Segment-CT في الإعدادات.|설정에서 NV-Segment-CT 약관을 확인하세요.|সেটিংসে NV-Segment-CT-এর শর্ত দেখুন।",
"NV_ABSENT":"Pesos do NV-Segment-CT indisponíveis.|NV-Segment-CT weights unavailable.|Pesos de NV-Segment-CT no disponibles.|NV-Segment-CT-Gewichte fehlen.|Poids NV-Segment-CT indisponibles.|Pesi NV-Segment-CT assenti.|Brak wag NV-Segment-CT.|NV-Segment-CTの重みがありません。|缺少 NV-Segment-CT 权重。|أوزان النموذج غير متاحة.|NV-Segment-CT 가중치 없음.|NV-Segment-CT ওজন নেই।",
"NV_CT":"Disponível para TC.|Available for CT.|Disponible para TC.|Für CT verfügbar.|Disponible en TDM.|Disponibile per TC.|Dostępne dla TK.|CTで使用できます。|适用于 CT。|متاح للتصوير المقطعي.|CT에서 사용 가능.|সিটির জন্য উপলব্ধ।",
"NV_UNKNOWN":"Nenhuma estrutura reconhecida neste ponto.|No structure recognized at this point.|No se reconoció una estructura en este punto.|Hier wurde keine Struktur erkannt.|Aucune structure reconnue ici.|Nessuna struttura riconosciuta qui.|Nie rozpoznano struktury w tym punkcie.|この点で構造を認識できません。|此处未识别出结构。|لم يتم التعرّف على بنية في هذه النقطة.|이 지점에서 구조가 인식되지 않았습니다.|এই বিন্দুতে কোনো গঠন শনাক্ত হয়নি।",
"NV_POINT":"Escolha um ponto dentro da região selecionada.|Choose a point inside the selected region.|Elija un punto en la región seleccionada.|Punkt im gewählten Bereich wählen.|Choisissez un point dans la région sélectionnée.|Scegli un punto nella regione selezionata.|Wybierz punkt w wybranym obszarze.|選択範囲内をクリックしてください。|请在所选区域内选点。|اختر نقطة داخل المنطقة المحددة.|선택 영역 안의 점을 선택하세요.|নির্বাচিত অঞ্চলে একটি বিন্দু বাছুন।",
"studioNotice":"Não é dispositivo médico|Not a medical device|No es un dispositivo médico|Kein Medizinprodukt|Pas un dispositif médical|Non è un dispositivo medico|To nie jest wyrób medyczny|医療機器ではありません|非医疗器械|ليس جهازًا طبيًا|의료기기가 아닙니다|চিকিৎসা যন্ত্র নয়",
"opacity":"Opacidade 3D|3D opacity|Opacidad 3D|3D-Deckkraft|Opacité 3D|Opacità 3D|Krycie 3D|3D不透明度|3D 不透明度|عتامة ثلاثية الأبعاد|3D 불투명도|৩ডি অস্বচ্ছতা",
"nvQueueHelp":"Revise cada sugestão e adicione ao caso. Só Salvar grava um novo RTSTRUCT.|Review and add each suggestion. Only Save writes a new RTSTRUCT.|Revise y añada cada sugerencia. Solo Guardar crea un RTSTRUCT.|Vorschläge prüfen und hinzufügen. Erst Speichern erstellt ein RTSTRUCT.|Vérifiez et ajoutez chaque proposition. Enregistrez pour créer un RTSTRUCT.|Controlla e aggiungi le proposte. Salva per creare un RTSTRUCT.|Sprawdź i dodaj sugestie. Zapisz, aby utworzyć RTSTRUCT.|候補を確認、追加。保存でRTSTRUCTを作成します。|检查并添加建议，保存时才写入 RTSTRUCT。|راجع الاقتراحات وأضفها ثم احفظ لإنشاء RTSTRUCT.|검토 후 추가하세요. 저장하면 RTSTRUCT가 생성됩니다.|যাচাই করে যোগ করুন। সংরক্ষণে RTSTRUCT তৈরি হবে।",
"studioHelp":"Alterne a vista principal pelo botão de ampliar. Clique com o botão direito para ver as ferramentas. As sugestões da IA já vêm suavizadas e exigem revisão.|Enlarge a view to swap it with the main view. Right-click for tools. Review the smoothed AI suggestions.|Amplíe una vista para intercambiarla. Clic derecho para herramientas. Revise las sugerencias suavizadas.|Ansicht vergrößern. Rechtsklick öffnet Werkzeuge. Geglättete Vorschläge prüfen.|Agrandissez une vue. Clic droit pour les outils. Vérifiez les propositions lissées.|Ingrandisci una vista. Tasto destro per gli strumenti. Verifica le proposte smussate.|Powiększ widok. Prawy przycisk otwiera narzędzia. Sprawdź wygładzone sugestie.|拡大で主画面を切替。右クリックでツール。平滑化した候補を確認してください。|放大切换主视图。右键打开工具。请检查平滑后的建议。|كبّر العرض للتبديل. زر الفأرة الأيمن للأدوات. راجع الاقتراحات المنعّمة.|확대하여 보기를 전환하세요. 오른쪽 클릭으로 도구를 열고 보정된 제안을 검토하세요.|বড় করে দৃশ্য বদলান। ডান ক্লিকে সরঞ্জাম খুলুন। মসৃণ প্রস্তাব যাচাই করুন।",
"ck_abrir":"Click AI|Click AI|Click AI|Click AI|Click AI|Click AI|Click AI|Click AI|Click AI|Click AI|Click AI|Click AI",
"ck_fechar":"Fechar o Click AI|Close Click AI|Cerrar Click AI|Click AI schließen|Fermer Click AI|Chiudi Click AI|Zamknij Click AI|Click AI を閉じる|关闭 Click AI|إغلاق Click AI|Click AI 닫기|Click AI বন্ধ করুন",
"ck_auto":"Identificar pelo clique|Identify at click|Identificar al hacer clic|Am Klick erkennen|Identifier au clic|Identifica al clic|Rozpoznaj kliknięciem|クリックで識別|点击识别|تحديد بالنقر|클릭으로 식별|ক্লিক করে শনাক্ত করুন",
"ck_p_clique":"Clique na estrutura|Click the structure|Haga clic en la estructura|Struktur anklicken|Cliquez sur la structure|Fai clic sulla struttura|Kliknij strukturę|構造をクリック|点击结构|انقر على البنية|구조를 클릭하세요|গঠনে ক্লিক করুন",
"ck_p_auto":"Clique em qualquer estrutura|Click any structure|Haga clic en cualquier estructura|Beliebige Struktur anklicken|Cliquez sur une structure|Fai clic su una struttura|Kliknij dowolną strukturę|任意の構造をクリック|点击任意结构|انقر على أي بنية|아무 구조나 클릭하세요|যেকোনো গঠনে ক্লিক করুন",
"ck_p_agora":"Clique agora|Click now|Haga clic ahora|Jetzt anklicken|Cliquez maintenant|Fai clic ora|Kliknij teraz|今クリック|现在点击|انقر الآن|지금 클릭하세요|এখন ক্লিক করুন",
"ck_p_identificando":"Identificando a estrutura|Identifying the structure|Identificando la estructura|Struktur wird erkannt|Identification de la structure|Identificazione della struttura|Rozpoznawanie struktury|構造を識別中|正在识别结构|جارٍ تحديد البنية|구조 식별 중|গঠন শনাক্ত হচ্ছে",
"ck_p_termos":"Falta aceitar os termos|Terms not accepted yet|Falta aceptar los términos|Bedingungen noch nicht akzeptiert|Conditions à accepter|Condizioni da accettare|Warunki niezaakceptowane|利用条件が未同意です|尚未接受条款|لم تُقبل الشروط بعد|약관 동의 필요|শর্ত এখনও গৃহীত হয়নি",
"ck_p_revisar":"Falta revisar|Waiting for review|Falta revisar|Noch zu prüfen|À vérifier|Da verificare|Do sprawdzenia|確認待ち|等待检查|بانتظار المراجعة|검토 대기|পর্যালোচনা বাকি",
"ck_ninguem":"Nada em andamento|Nothing in progress|Nada en curso|Zurzeit läuft nichts|Rien en cours|Niente in corso|Nic nie jest w toku|処理中のものはありません|没有正在处理的项目|لا شيء قيد المعالجة|진행 중인 항목 없음|এখন কিছু চলছে না",
"ck_levou":"levou|took|tardó|Dauer|durée|durata|czas|所要時間|用时|استغرق|소요 시간|সময় লেগেছে",
"ck_ficha":"Rascunho com {m} de suavização. Blocos lidos: {a}, {d}.|Draft with {m} smoothing. Blocks read: {a}, {d}.|Borrador con {m} de suavizado. Bloques leídos: {a}, {d}.|Entwurf mit {m} Glättung. Gelesene Blöcke: {a}, {d}.|Ébauche avec {m} de lissage. Blocs lus : {a}, {d}.|Bozza con {m} di levigatura. Blocchi letti: {a}, {d}.|Szkic, wygładzanie {m}. Odczytane bloki: {a}, {d}.|下書き、平滑化 {m}。読み取ったブロック：{a}、{d}。|草稿，平滑 {m}。已读取的块：{a}，{d}。|مسودة بتنعيم {m}. الكتل المقروءة: {a}، {d}.|초안, 다듬기 {m}. 읽은 블록: {a}, {d}.|খসড়া, মসৃণকরণ {m}। পড়া ব্লক: {a}, {d}।",
"ck_depois":"Depois: {n}|Next: {n}|Después: {n}|Danach: {n}|Ensuite : {n}|Poi: {n}|Potem: {n}|次：{n}|接下来：{n}|التالي: {n}|다음: {n}|এরপর: {n}",
"ck_outro_ponto":"Para usar outro ponto, clique na imagem.|To use another point, click the image.|Para usar otro punto, haga clic en la imagen.|Für einen anderen Punkt ins Bild klicken.|Pour choisir un autre point, cliquez sur l’image.|Per usare un altro punto, fai clic sull’immagine.|Aby użyć innego punktu, kliknij na obrazie.|別の点を使うには画像をクリックします。|如需使用其他点，请点击图像。|لاستخدام نقطة أخرى، انقر على الصورة.|다른 지점을 쓰려면 영상을 클릭하세요.|অন্য বিন্দু ব্যবহার করতে ছবিতে ক্লিক করুন।",
"ck_n_caso":"{n} entrou no caso · {v} · {t}|{n} added to the case · {v} · {t}|{n} añadida al caso · {v} · {t}|{n} zum Fall hinzugefügt · {v} · {t}|{n} ajouté au cas · {v} · {t}|{n} aggiunto al caso · {v} · {t}|{n} dodano do przypadku · {v} · {t}|{n}をケースに追加しました · {v} · {t}|{n}已添加到病例 · {v} · {t}|أُضيف {n} إلى الحالة · {v} · {t}|{n} 케이스에 추가됨 · {v} · {t}|{n} কেসে যোগ হয়েছে · {v} · {t}",
"ck_e_termos":"Aceite os termos do Click AI nas Configurações e abra o caso de novo.|Accept the Click AI terms in Settings and reopen the case.|Acepte los términos de Click AI en Ajustes y vuelva a abrir el caso.|Akzeptieren Sie die Bedingungen von Click AI in den Einstellungen und öffnen Sie den Fall erneut.|Acceptez les conditions de Click AI dans les Réglages, puis rouvrez le cas.|Accetta le condizioni di Click AI nelle Impostazioni e riapri il caso.|Zaakceptuj warunki Click AI w Ustawieniach i otwórz przypadek ponownie.|設定で Click AI の利用条件に同意し、ケースを開き直してください。|请在设置中接受 Click AI 条款，然后重新打开病例。|اقبل شروط Click AI في الإعدادات ثم افتح الحالة من جديد.|설정에서 Click AI 약관에 동의한 뒤 케이스를 다시 여세요.|সেটিংসে Click AI-এর শর্ত গ্রহণ করে কেসটি আবার খুলুন।",
"ck_e_vazio":"Nenhum contorno saiu deste ponto. Clique mais perto do centro da estrutura.|No contour came from this point. Click closer to the centre of the structure.|No salió ningún contorno de este punto. Haga clic más cerca del centro de la estructura.|An diesem Punkt entstand keine Kontur. Klicken Sie näher an die Mitte der Struktur.|Aucun contour n’est sorti de ce point. Cliquez plus près du centre de la structure.|Nessun contorno da questo punto. Fai clic più vicino al centro della struttura.|W tym punkcie nie powstał kontur. Kliknij bliżej środka struktury.|この点からは輪郭が得られませんでした。構造の中心に近い位置をクリックしてください。|该点未生成轮廓。请点击更靠近结构中心的位置。|لم ينتج محيط من هذه النقطة. انقر أقرب إلى مركز البنية.|이 지점에서 윤곽이 나오지 않았습니다. 구조 중심에 더 가깝게 클릭하세요.|এই বিন্দু থেকে কোনো কনট্যুর আসেনি। গঠনের কেন্দ্রের আরও কাছে ক্লিক করুন।",
"ck_e_antes":"O primeiro clique é dentro da estrutura. Com a prévia na imagem, Alt + clique exclui.|The first click goes inside the structure. Once the preview is on the image, Alt + click excludes.|El primer clic va dentro de la estructura. Con la vista previa en la imagen, Alt + clic excluye.|Der erste Klick gehört in die Struktur. Sobald die Vorschau im Bild ist, schließt Alt + Klick aus.|Le premier clic se fait dans la structure. Une fois l’aperçu affiché, Alt + clic exclut.|Il primo clic va dentro la struttura. Con l’anteprima sull’immagine, Alt + clic esclude.|Pierwsze kliknięcie musi trafić w strukturę. Gdy widać podgląd, Alt + klik wyklucza.|最初のクリックは構造の内側です。プレビュー表示後は Alt + クリックで除外できます。|第一次点击应在结构内。预览显示后，Alt + 点击可排除。|النقرة الأولى داخل البنية. بعد ظهور المعاينة يستبعد Alt مع النقر.|첫 클릭은 구조 안쪽에 하세요. 미리보기가 나온 뒤에는 Alt + 클릭으로 제외합니다.|প্রথম ক্লিক গঠনের ভেতরে দিন। পূর্বরূপ দেখা গেলে Alt + ক্লিক বাদ দেয়।",
"ck_p_abrindo":"Abrindo o Click AI|Opening Click AI|Abriendo Click AI|Click AI wird geöffnet|Ouverture de Click AI|Apertura di Click AI|Otwieranie Click AI|Click AI を起動中|正在打开 Click AI|جارٍ فتح Click AI|Click AI 여는 중|Click AI খোলা হচ্ছে",
"ck_p_preparando":"Preparando a imagem|Preparing the image|Preparando la imagen|Bild wird vorbereitet|Préparation de l’image|Preparazione dell’immagine|Przygotowanie obrazu|画像を準備中|正在准备图像|تجهيز الصورة|영상 준비 중|ছবি প্রস্তুত হচ্ছে",
"ck_p_procurando":"Procurando a estrutura|Looking for the structure|Buscando la estructura|Struktur wird gesucht|Recherche de la structure|Ricerca della struttura|Szukanie struktury|構造を検索中|正在查找结构|البحث عن البنية|구조 찾는 중|গঠন খোঁজা হচ্ছে",
"ck_p_desenhando":"Desenhando o contorno|Drawing the contour|Dibujando el contorno|Kontur wird gezeichnet|Tracé du contour|Disegno del contorno|Rysowanie konturu|輪郭を描画中|正在绘制轮廓|رسم المحيط|윤곽 그리는 중|কনট্যুর আঁকা হচ্ছে",
"ck_p_pronta":"Pronto. Confira na imagem|Ready. Check it on the image|Listo. Revíselo en la imagen|Fertig. Im Bild prüfen|Prêt. Vérifiez sur l’image|Pronto. Controlla sull’immagine|Gotowe. Sprawdź na obrazie|完了。画像で確認してください|完成。请在图像上检查|جاهز. راجعه على الصورة|완료. 영상에서 확인하세요|প্রস্তুত। ছবিতে যাচাই করুন",
"ck_p_bordas":"Pronto. Confira as bordas|Ready. Check the edges|Listo. Revise los bordes|Fertig. Ränder prüfen|Prêt. Vérifiez les bords|Pronto. Controlla i bordi|Gotowe. Sprawdź brzegi|完了。端を確認してください|完成。请检查边缘|جاهز. راجع الحواف|완료. 가장자리를 확인하세요|প্রস্তুত। প্রান্ত যাচাই করুন",
"ck_p_fundo":"Clique no que deve sair|Click what should be left out|Haga clic en lo que debe salir|Anklicken, was nicht dazugehört|Cliquez sur ce qui doit sortir|Fai clic su ciò che va escluso|Kliknij to, co usunąć|除外する部分をクリック|点击应排除的部分|انقر على ما يجب استبعاده|제외할 부분을 클릭하세요|যা বাদ যাবে তাতে ক্লিক করুন",
"ck_p_falhou":"Não terminou|Did not finish|No terminó|Nicht fertig geworden|Non terminé|Non completato|Nie ukończono|完了しませんでした|未完成|لم يكتمل|완료되지 않음|শেষ হয়নি",
"ck_p_ausente":"Indisponível nesta estação|Not available on this workstation|No disponible en esta estación|Auf dieser Station nicht verfügbar|Indisponible sur ce poste|Non disponibile su questa stazione|Niedostępne na tej stacji|この端末では使用できません|此工作站不可用|غير متاح في هذه المحطة|이 장비에서 사용할 수 없음|এই ওয়ার্কস্টেশনে নেই",
"ck_p_serie":"Indisponível nesta série|Not available for this series|No disponible para esta serie|Für diese Serie nicht verfügbar|Indisponible pour cette série|Non disponibile per questa serie|Niedostępne dla tej serii|このシリーズでは使用できません|不适用于此序列|غير متاح لهذه السلسلة|이 시리즈에서 사용할 수 없음|এই সিরিজে ব্যবহারযোগ্য নয়",
"ck_p_comecar":"Lista pronta para começar|List ready to start|Lista preparada|Liste bereit|Liste prête|Elenco pronto|Lista gotowa do startu|リストの準備完了|列表已就绪|القائمة جاهزة للبدء|목록 준비됨|তালিকা প্রস্তুত",
"ck_p_andamento":"Nada a clicar agora|Nothing to click right now|Nada que clicar ahora|Zurzeit nichts anzuklicken|Rien à cliquer pour l’instant|Niente da cliccare ora|Teraz nic do kliknięcia|今クリックするものはありません|当前无需点击|لا شيء للنقر الآن|지금 클릭할 항목 없음|এখন ক্লিক করার কিছু নেই",
"ck_p_fim":"Lista concluída|List complete|Lista completada|Liste abgeschlossen|Liste terminée|Elenco completato|Lista ukończona|リスト完了|列表已完成|اكتملت القائمة|목록 완료|তালিকা সম্পূর্ণ",
"ck_bloco":"Bloco {a}|Block {a}|Bloque {a}|Block {a}|Bloc {a}|Blocco {a}|Blok {a}|ブロック {a}|第 {a} 块|الكتلة {a}|블록 {a}|ব্লক {a}",
"ck_ate":"de até {b}|of up to {b}|de hasta {b}|von höchstens {b}|sur {b} au plus|su {b} al massimo|z najwyżej {b}|最大 {b}|最多 {b} 块|من {b} كحد أقصى|최대 {b}|সর্বোচ্চ {b}",
"ck_parou":"parou no bloco {a}|stopped at block {a}|paró en el bloque {a}|gestoppt bei Block {a}|arrêt au bloc {a}|fermo al blocco {a}|zatrzymano na bloku {a}|ブロック {a} で停止|停在第 {a} 块|توقف عند الكتلة {a}|블록 {a}에서 멈춤|ব্লক {a}-এ থেমেছে",
"ck_decorrido":"tempo decorrido|elapsed time|tiempo transcurrido|verstrichene Zeit|temps écoulé|tempo trascorso|czas trwania|経過時間|已用时间|الوقت المنقضي|경과 시간|অতিবাহিত সময়",
"ck_cancelar":"Cancelar|Cancel|Cancelar|Abbrechen|Annuler|Annulla|Anuluj|キャンセル|取消|إلغاء|취소|বাতিল",
"ck_cancelar_previa":"Cancelar prévia|Cancel preview|Cancelar vista previa|Vorschau verwerfen|Annuler l’aperçu|Annulla anteprima|Anuluj podgląd|プレビューを取り消す|取消预览|إلغاء المعاينة|미리보기 취소|পূর্বরূপ বাতিল করুন",
"ck_adicionar":"Adicionar ao caso|Add to case|Añadir al caso|Zum Fall hinzufügen|Ajouter au cas|Aggiungi al caso|Dodaj do przypadku|ケースに追加|添加到病例|إضافة إلى الحالة|케이스에 추가|কেসে যোগ করুন",
"ck_voltar_fila":"Voltar à fila|Back to queue|Volver a la cola|Zurück zur Liste|Retour à la file|Torna alla coda|Wróć do kolejki|キューに戻る|返回队列|العودة إلى القائمة|대기열로|সারিতে ফিরুন",
"ck_espera":"Pode percorrer os cortes. O contorno aparece na imagem quando terminar.|You can keep scrolling through the slices. The contour appears on the image when it is ready.|Puede recorrer los cortes. El contorno aparece en la imagen al terminar.|Sie können weiter durch die Schichten blättern. Die Kontur erscheint im Bild, sobald sie fertig ist.|Vous pouvez parcourir les coupes. Le contour apparaît sur l’image une fois prêt.|Puoi scorrere le sezioni. Il contorno compare sull’immagine quando è pronto.|Możesz przeglądać warstwy. Kontur pojawi się na obrazie, gdy będzie gotowy.|断面は自由に移動できます。完了すると輪郭が画像に表示されます。|可以继续浏览断层。完成后轮廓会显示在图像上。|يمكنك تصفح المقاطع. يظهر المحيط على الصورة عند الانتهاء.|단면을 계속 넘겨 보셔도 됩니다. 완료되면 윤곽이 영상에 나타납니다.|আপনি স্লাইস দেখতে থাকতে পারেন। শেষ হলে কনট্যুর ছবিতে দেখা যাবে।",
"ck_demora":"Sem placa de vídeo, cada clique levou de 30 segundos a 11 minutos nos testes.|Without a graphics card, each click took 30 seconds to 11 minutes in tests.|Sin tarjeta gráfica, cada clic tardó de 30 segundos a 11 minutos en las pruebas.|Ohne Grafikkarte dauerte ein Klick in Tests 30 Sekunden bis 11 Minuten.|Sans carte graphique, chaque clic a pris de 30 secondes à 11 minutes lors des essais.|Senza scheda grafica, ogni clic ha richiesto da 30 secondi a 11 minuti nelle prove.|Bez karty graficznej kliknięcie trwało w testach od 30 sekund do 11 minut.|グラフィックカードなしの試験では、1 クリックに 30 秒から 11 分かかりました。|测试中，没有显卡时每次点击用时 30 秒到 11 分钟。|من دون بطاقة رسومات استغرقت كل نقرة في الاختبارات من 30 ثانية إلى 11 دقيقة.|그래픽 카드가 없으면 시험에서 클릭당 30초에서 11분이 걸렸습니다.|গ্রাফিক্স কার্ড ছাড়া পরীক্ষায় প্রতি ক্লিকে ৩০ সেকেন্ড থেকে ১১ মিনিট লেগেছে।",
"ck_frio":"O primeiro clique demora mais, porque o Click AI ainda está abrindo. Os próximos começam logo.|The first click takes longer because Click AI is still opening. The next ones start right away.|El primer clic tarda más porque Click AI todavía se está abriendo. Los siguientes empiezan enseguida.|Der erste Klick dauert länger, weil Click AI noch geöffnet wird. Die nächsten beginnen sofort.|Le premier clic est plus long, car Click AI est encore en cours d’ouverture. Les suivants démarrent aussitôt.|Il primo clic richiede più tempo perché Click AI si sta ancora aprendo. I successivi partono subito.|Pierwsze kliknięcie trwa dłużej, bo Click AI dopiero się otwiera. Następne zaczną się od razu.|Click AI の起動中のため、最初のクリックは時間がかかります。次からはすぐに始まります。|Click AI 仍在打开，第一次点击需要更长时间。之后的点击会立即开始。|تستغرق النقرة الأولى وقتًا أطول لأن Click AI ما زال يُفتح. تبدأ النقرات التالية فورًا.|Click AI가 아직 열리는 중이라 첫 클릭은 더 오래 걸립니다. 다음부터는 바로 시작합니다.|Click AI এখনও খুলছে, তাই প্রথম ক্লিকে বেশি সময় লাগে। পরেরগুলো সঙ্গে সঙ্গে শুরু হবে।",
"ck_limite":"O desenho bateu no limite da região lida. Pode faltar um pedaço na borda.|The drawing reached the edge of the region read. A piece may be missing at the border.|El dibujo llegó al límite de la región leída. Puede faltar un trozo en el borde.|Die Kontur hat den Rand des gelesenen Bereichs erreicht. Am Rand kann ein Stück fehlen.|Le tracé a atteint la limite de la zone lue. Un morceau peut manquer au bord.|Il disegno ha raggiunto il limite della regione letta. Può mancare un pezzo al bordo.|Kontur sięgnął granicy odczytanego obszaru. Na brzegu może brakować fragmentu.|描画が読み取り範囲の端に達しました。端の一部が欠けている可能性があります。|轮廓已到达读取区域的边界，边缘可能缺少一部分。|بلغ الرسم حد المنطقة المقروءة. قد ينقص جزء عند الحافة.|윤곽이 읽은 영역의 경계에 닿았습니다. 가장자리 일부가 빠졌을 수 있습니다.|আঁকা কনট্যুর পড়া অঞ্চলের সীমায় পৌঁছেছে। প্রান্তে কিছু অংশ বাদ পড়তে পারে।",
"ck_proximo":"Próximo clique|Next click|Próximo clic|Nächster Klick|Prochain clic|Prossimo clic|Następne kliknięcie|次のクリック|下一次点击|النقرة التالية|다음 클릭|পরের ক্লিক",
"ck_incluir":"Incluir|Include|Incluir|Einschließen|Inclure|Includi|Dołącz|含める|包含|تضمين|포함|যোগ করুন",
"ck_excluir":"Excluir|Exclude|Excluir|Ausschließen|Exclure|Escludi|Wyklucz|除外|排除|استبعاد|제외|বাদ দিন",
"ck_alt":"Alt + clique também exclui.|Alt + click also excludes.|Alt + clic también excluye.|Alt + Klick schließt ebenfalls aus.|Alt + clic exclut aussi.|Anche Alt + clic esclude.|Alt + klik także wyklucza.|Alt + クリックでも除外できます。|Alt + 点击也可排除。|يستبعد Alt مع النقر أيضًا.|Alt + 클릭으로도 제외됩니다.|Alt + ক্লিকেও বাদ যায়।",
"ck_suav":"Suavização|Smoothing|Suavizado|Glättung|Lissage|Levigatura|Wygładzanie|平滑化|平滑|التنعيم|다듬기|মসৃণকরণ",
"ck_suav_menos":"Suavizar menos|Smooth less|Suavizar menos|Weniger glätten|Moins de lissage|Meno levigatura|Mniej wygładzania|平滑化を弱く|减少平滑|تنعيم أقل|덜 다듬기|কম মসৃণ",
"ck_suav_mais":"Suavizar mais|Smooth more|Suavizar más|Mehr glätten|Plus de lissage|Più levigatura|Więcej wygładzania|平滑化を強く|增加平滑|تنعيم أكثر|더 다듬기|বেশি মসৃণ",
"ck_placa":"na placa de vídeo|on the graphics card|en la tarjeta gráfica|auf der Grafikkarte|sur la carte graphique|sulla scheda grafica|na karcie graficznej|グラフィックカード使用|使用显卡|على بطاقة الرسومات|그래픽 카드 사용|গ্রাফিক্স কার্ডে",
"ck_cpu":"no processador|on the processor|en el procesador|auf dem Prozessor|sur le processeur|sul processore|na procesorze|プロセッサ使用|使用处理器|على المعالج|프로세서 사용|প্রসেসরে",
"ck_estruturas":"Estruturas|Structures|Estructuras|Strukturen|Structures|Strutture|Struktury|構造|结构|البنى|구조|গঠন",
"ck_listas":"Listas|Lists|Listas|Listen|Listes|Elenchi|Listy|リスト|列表|القوائم|목록|তালিকা",
"ck_buscar":"Buscar estrutura|Search structure|Buscar estructura|Struktur suchen|Chercher une structure|Cerca struttura|Szukaj struktury|構造を検索|搜索结构|البحث عن بنية|구조 검색|গঠন খুঁজুন",
"ck_nada":"Nenhuma estrutura com esse nome.|No structure with this name.|Ninguna estructura con ese nombre.|Keine Struktur mit diesem Namen.|Aucune structure à ce nom.|Nessuna struttura con questo nome.|Brak struktury o tej nazwie.|この名前の構造はありません。|没有此名称的结构。|لا توجد بنية بهذا الاسم.|이 이름의 구조가 없습니다.|এই নামে কোনো গঠন নেই।",
"ck_por":"Pôr {n} na fila|Add {n} to the queue|Poner {n} en la cola|{n} in die Liste aufnehmen|Ajouter {n} à la file|Aggiungi {n} alla coda|Dodaj do kolejki: {n}|{n}をキューに追加|将{n}加入队列|إضافة {n} إلى القائمة|{n} 대기열에 추가|{n} সারিতে যোগ করুন",
"ck_g_anatomy":"Anatomia|Anatomy|Anatomía|Anatomie|Anatomie|Anatomia|Anatomia|解剖|解剖|التشريح|해부학|শারীরস্থান",
"ck_g_chest":"Tórax e vasos|Chest and vessels|Tórax y vasos|Thorax und Gefäße|Thorax et vaisseaux|Torace e vasi|Klatka i naczynia|胸部と血管|胸部与血管|الصدر والأوعية|흉부 및 혈관|বক্ষ ও রক্তনালি",
"ck_g_bones":"Ossos|Bones|Huesos|Knochen|Os|Ossa|Kości|骨|骨骼|العظام|뼈|হাড়",
"ck_g_findings":"Achados tumorais|Tumor findings|Hallazgos tumorales|Tumorbefunde|Lésions tumorales|Reperti tumorali|Zmiany nowotworowe|腫瘍所見|肿瘤所见|موجودات ورمية|종양 소견|টিউমার-সংক্রান্ত ফলাফল",
"ck_o_click":"Protocolos do Click|Click protocols|Protocolos de Click|Click-Protokolle|Protocoles Click|Protocolli Click|Protokoły Click|Click プロトコル|Click 协议|بروتوكولات Click|Click 프로토콜|Click প্রোটোকল",
"ck_o_padrao":"Protocolos padrão|Default protocols|Protocolos predeterminados|Standardprotokolle|Protocoles par défaut|Protocolli predefiniti|Protokoły domyślne|標準プロトコル|默认协议|البروتوكولات الافتراضية|기본 프로토콜|ডিফল্ট প্রোটোকল",
"ck_o_proprio":"Protocolos próprios|Custom protocols|Protocolos propios|Eigene Protokolle|Protocoles personnels|Protocolli personali|Własne protokoły|独自プロトコル|自定义协议|بروتوكولات خاصة|사용자 프로토콜|নিজস্ব প্রোটোকল",
"ck_lista":"Lista de cliques|Click list|Lista de clics|Klickliste|Liste de clics|Elenco di clic|Lista kliknięć|クリックリスト|点击列表|قائمة النقرات|클릭 목록|ক্লিক তালিকা",
"ck_no_caso":"{a} de {b} no caso|{a} of {b} in the case|{a} de {b} en el caso|{a} von {b} im Fall|{a} sur {b} dans le cas|{a} di {b} nel caso|{a} z {b} w przypadku|{b} 件中 {a} 件をケースに追加済み|病例中 {a} / {b}|{a} من {b} في الحالة|케이스에 {b}개 중 {a}개|{b}টির মধ্যে {a}টি কেসে",
"ck_fast":"Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click|Fast Click",
"ck_pular":"Pular|Skip|Saltar|Überspringen|Passer|Salta|Pomiń|スキップ|跳过|تخطٍّ|건너뛰기|বাদ দিন",
"ck_revisar_n":"Revisar prontas ({a})|Review ready ({a})|Revisar listas ({a})|Fertige prüfen ({a})|Vérifier les prêtes ({a})|Verifica pronte ({a})|Sprawdź gotowe ({a})|完了分を確認 ({a})|检查已完成 ({a})|مراجعة الجاهزة ({a})|완료 항목 검토 ({a})|প্রস্তুতগুলো দেখুন ({a})",
"ck_mais":"Adicionar|Add|Añadir|Hinzufügen|Ajouter|Aggiungi|Dodaj|追加|添加|إضافة|추가|যোগ করুন",
"ck_limpar":"Limpar lista|Clear list|Vaciar lista|Liste leeren|Vider la liste|Svuota elenco|Wyczyść listę|リストを消去|清空列表|مسح القائمة|목록 지우기|তালিকা মুছুন",
"ck_concluir":"Voltar|Back|Volver|Zurück|Retour|Indietro|Wróć|戻る|返回|رجوع|돌아가기|ফিরুন",
"ck_s_todo":"a clicar|to click|por clicar|anzuklicken|à cliquer|da cliccare|do kliknięcia|未クリック|待点击|للنقر|클릭 대기|ক্লিক বাকি",
"ck_s_agora":"clique agora|click now|clic ahora|jetzt klicken|cliquez|clicca ora|kliknij teraz|今クリック|现在点击|انقر الآن|지금 클릭|এখন ক্লিক",
"ck_s_queued":"na fila|queued|en cola|wartet|en file|in coda|w kolejce|待機中|排队中|في الانتظار|대기 중|সারিতে",
"ck_s_running":"processando|processing|procesando|läuft|en cours|in corso|w toku|処理中|处理中|قيد المعالجة|처리 중|চলছে",
"ck_s_ready":"revisar|review|revisar|prüfen|à vérifier|verifica|sprawdź|確認|检查|مراجعة|검토|দেখুন",
"ck_s_limite":"ver bordas|check edges|ver bordes|Ränder prüfen|voir les bords|vedi bordi|sprawdź brzegi|端を確認|检查边缘|راجع الحواف|경계 확인|প্রান্ত দেখুন",
"ck_s_applying":"entrando no caso|being added|añadiendo|wird übernommen|ajout en cours|in aggiunta|dodawanie|追加中|正在添加|جارٍ الإضافة|추가 중|যোগ হচ্ছে",
"ck_s_done":"no caso|in the case|en el caso|im Fall|dans le cas|nel caso|w przypadku|ケース内|已在病例中|في الحالة|케이스에 있음|কেসে আছে",
"ck_s_failed":"falhou|failed|falló|Fehler|échec|non riuscito|błąd|失敗|失败|فشل|실패|ব্যর্থ",
"ck_tentar_n":"Tentar as {a} de novo|Try all {a} again|Reintentar las {a}|Alle {a} wiederholen|Réessayer les {a}|Riprova tutte ({a})|Ponów wszystkie ({a})|{a} 件すべて再試行|全部重试 ({a})|إعادة محاولة الكل ({a})|{a}개 모두 다시 시도|{a}টি আবার চেষ্টা করুন",
"ck_s_skipped":"pulada|skipped|omitida|übersprungen|passée|saltata|pominięto|スキップ|已跳过|تم التخطي|건너뜀|বাদ",
"ck_tentar":"Tentar de novo|Try again|Reintentar|Wiederholen|Réessayer|Riprova|Ponów|再試行|重试|إعادة المحاولة|다시 시도|আবার চেষ্টা",
"ck_e_memoria":"Falta memória livre nesta estação. Feche outros programas e tente de novo.|There is not enough free memory on this workstation. Close other programs and try again.|Falta memoria libre en esta estación. Cierre otros programas e inténtelo de nuevo.|Auf dieser Station ist zu wenig Arbeitsspeicher frei. Schließen Sie andere Programme und versuchen Sie es erneut.|La mémoire libre de ce poste est insuffisante. Fermez d’autres programmes et réessayez.|Manca memoria libera su questa stazione. Chiudi altri programmi e riprova.|Na tej stacji brakuje wolnej pamięci. Zamknij inne programy i spróbuj ponownie.|この端末の空きメモリが不足しています。他のプログラムを閉じて再試行してください。|此工作站的可用内存不足。请关闭其他程序后重试。|الذاكرة المتاحة في هذه المحطة غير كافية. أغلق البرامج الأخرى وحاول مرة أخرى.|이 장비의 여유 메모리가 부족합니다. 다른 프로그램을 닫고 다시 시도하세요.|এই ওয়ার্কস্টেশনে খালি মেমরি কম। অন্য প্রোগ্রাম বন্ধ করে আবার চেষ্টা করুন।",
"ck_e_geral":"Não foi possível concluir. Tente de novo.|Could not finish. Try again.|No se pudo completar. Inténtelo de nuevo.|Vorgang fehlgeschlagen. Bitte erneut versuchen.|L’opération n’a pas abouti. Réessayez.|Impossibile completare. Riprova.|Nie udało się ukończyć. Spróbuj ponownie.|完了できませんでした。もう一度お試しください。|未能完成。请重试。|تعذر الإكمال. حاول مرة أخرى.|완료하지 못했습니다. 다시 시도하세요.|শেষ করা যায়নি। আবার চেষ্টা করুন।",
"ck_e_ausente":"Faltam os arquivos do Click AI nesta estação. Baixe-os nas Configurações e abra o caso de novo.|The Click AI files are missing on this workstation. Download them in Settings and reopen the case.|Faltan los archivos de Click AI en esta estación. Descárguelos en Ajustes y vuelva a abrir el caso.|Auf dieser Station fehlen die Dateien von Click AI. Laden Sie sie in den Einstellungen und öffnen Sie den Fall erneut.|Les fichiers de Click AI manquent sur ce poste. Téléchargez-les dans les Réglages, puis rouvrez le cas.|Su questa stazione mancano i file di Click AI. Scaricali nelle Impostazioni e riapri il caso.|Na tej stacji brakuje plików Click AI. Pobierz je w Ustawieniach i otwórz przypadek ponownie.|この端末に Click AI のファイルがありません。設定からダウンロードし、ケースを開き直してください。|此工作站缺少 Click AI 文件。请在设置中下载，然后重新打开病例。|ملفات Click AI غير موجودة في هذه المحطة. نزّلها من الإعدادات ثم افتح الحالة من جديد.|이 장비에 Click AI 파일이 없습니다. 설정에서 내려받은 뒤 케이스를 다시 여세요.|এই ওয়ার্কস্টেশনে Click AI-এর ফাইল নেই। সেটিংস থেকে ডাউনলোড করে কেসটি আবার খুলুন।",
"ck_config":"Abrir Configurações|Open Settings|Abrir Ajustes|Einstellungen öffnen|Ouvrir les Réglages|Apri Impostazioni|Otwórz Ustawienia|設定を開く|打开设置|فتح الإعدادات|설정 열기|সেটিংস খুলুন",
"ck_e_ct":"O Click AI trabalha só com tomografia. Esta série é de outro tipo.|Click AI works only with CT. This series is of another type.|Click AI solo trabaja con tomografía. Esta serie es de otro tipo.|Click AI arbeitet nur mit CT. Diese Serie ist von anderer Art.|Click AI ne fonctionne qu’avec le scanner. Cette série est d’un autre type.|Click AI funziona solo con la TC. Questa serie è di altro tipo.|Click AI działa tylko z tomografią. Ta seria jest innego typu.|Click AI は CT 専用です。このシリーズは別の種類です。|Click AI 仅适用于 CT。此序列为其他类型。|يعمل Click AI مع التصوير المقطعي فقط. هذه السلسلة من نوع آخر.|Click AI는 CT에서만 작동합니다. 이 시리즈는 다른 종류입니다.|Click AI শুধু CT-তে কাজ করে। এই সিরিজটি অন্য ধরনের।",
"ck_e_ponto":"O ponto ficou fora da imagem ou da região lida. Clique dentro da estrutura.|The point is outside the image or the region read. Click inside the structure.|El punto quedó fuera de la imagen o de la región leída. Haga clic dentro de la estructura.|Der Punkt liegt außerhalb des Bildes oder des gelesenen Bereichs. Klicken Sie in die Struktur.|Le point est hors de l’image ou de la zone lue. Cliquez dans la structure.|Il punto è fuori dall’immagine o dalla regione letta. Fai clic dentro la struttura.|Punkt leży poza obrazem lub odczytanym obszarem. Kliknij wewnątrz struktury.|点が画像または読み取り範囲の外にあります。構造の内側をクリックしてください。|该点在图像或读取区域之外。请点击结构内部。|النقطة خارج الصورة أو المنطقة المقروءة. انقر داخل البنية.|지점이 영상이나 읽은 영역 밖에 있습니다. 구조 안쪽을 클릭하세요.|বিন্দুটি ছবি বা পড়া অঞ্চলের বাইরে। গঠনের ভেতরে ক্লিক করুন।",
"ck_e_nada":"Nenhuma estrutura reconhecida neste ponto. Escolha o nome na lista e clique de novo.|No structure recognised at this point. Choose the name in the list and click again.|No se reconoció ninguna estructura en este punto. Elija el nombre en la lista y haga clic de nuevo.|Hier wurde keine Struktur erkannt. Wählen Sie den Namen in der Liste und klicken Sie erneut.|Aucune structure reconnue à ce point. Choisissez le nom dans la liste et cliquez à nouveau.|Nessuna struttura riconosciuta in questo punto. Scegli il nome dall’elenco e fai di nuovo clic.|W tym punkcie nie rozpoznano struktury. Wybierz nazwę z listy i kliknij ponownie.|この点では構造を識別できませんでした。リストから名前を選び、もう一度クリックしてください。|该点未识别到结构。请在列表中选择名称后再次点击。|لم يتم التعرّف على بنية هنا. اختر الاسم من القائمة وانقر من جديد.|이 지점에서 구조를 식별하지 못했습니다. 목록에서 이름을 고르고 다시 클릭하세요.|এই বিন্দুতে কোনো গঠন শনাক্ত হয়নি। তালিকা থেকে নাম বেছে আবার ক্লিক করুন।",
"ck_e_ocupado":"Ainda há um clique em andamento. Espere terminar ou cancele.|A click is still in progress. Wait for it to finish or cancel it.|Todavía hay un clic en curso. Espere a que termine o cancélelo.|Ein Klick läuft noch. Warten Sie oder brechen Sie ihn ab.|Un clic est encore en cours. Attendez la fin ou annulez.|C’è ancora un clic in corso. Attendi la fine o annullalo.|Poprzednie kliknięcie jeszcze trwa. Poczekaj lub anuluj.|前のクリックを処理中です。完了を待つか、キャンセルしてください。|仍有点击正在处理。请等待完成或取消。|ما زالت نقرة قيد المعالجة. انتظر أو ألغها.|클릭 하나가 아직 진행 중입니다. 끝날 때까지 기다리거나 취소하세요.|একটি ক্লিক এখনও চলছে। শেষ হওয়া পর্যন্ত অপেক্ষা করুন বা বাতিল করুন।",
"ck_ajuda":"Ajuda|Help|Ayuda|Hilfe|Aide|Aiuto|Pomoc|ヘルプ|帮助|مساعدة|도움말|সহায়তা",
"ck_a1":"Escolha o nome e clique dentro da estrutura, em qualquer plano. Sem nome escolhido, o Click AI identifica pelo ponto.|Choose the name and click inside the structure, in any plane. With no name chosen, Click AI identifies it from the point.|Elija el nombre y haga clic dentro de la estructura, en cualquier plano. Sin nombre elegido, Click AI la identifica por el punto.|Namen wählen und in beliebiger Ebene in die Struktur klicken. Ohne Namen erkennt Click AI die Struktur am Punkt.|Choisissez le nom et cliquez dans la structure, dans n’importe quel plan. Sans nom choisi, Click AI l’identifie d’après le point.|Scegli il nome e fai clic dentro la struttura, in qualsiasi piano. Senza nome, Click AI la identifica dal punto.|Wybierz nazwę i kliknij wewnątrz struktury w dowolnej płaszczyźnie. Bez nazwy Click AI rozpozna ją po punkcie.|名前を選び、いずれかの断面で構造の内側をクリックします。名前を選ばない場合は、点から識別します。|选择名称，然后在任一平面点击结构内部。未选择名称时，Click AI 会根据该点识别。|اختر الاسم وانقر داخل البنية في أي مستوى. من دون اسم يحددها Click AI من النقطة.|이름을 고르고 아무 평면에서나 구조 안쪽을 클릭하세요. 이름을 고르지 않으면 지점으로 식별합니다.|নাম বেছে যেকোনো তলে গঠনের ভেতরে ক্লিক করুন। নাম না বাছলে Click AI বিন্দু থেকে শনাক্ত করে।",
"ck_a2":"Com placa de vídeo é rápido. No processador, cada clique levou de 30 segundos a 11 minutos nos testes. Cliques próximos são feitos juntos.|With a graphics card it is fast. On the processor, each click took 30 seconds to 11 minutes in tests. Nearby clicks are done together.|Con tarjeta gráfica es rápido. En el procesador, cada clic tardó de 30 segundos a 11 minutos en las pruebas. Los clics cercanos se hacen juntos.|Mit Grafikkarte geht es schnell. Auf dem Prozessor dauerte ein Klick in Tests 30 Sekunden bis 11 Minuten. Nahe Klicks laufen gemeinsam.|Avec une carte graphique, c’est rapide. Sur le processeur, chaque clic a pris de 30 secondes à 11 minutes lors des essais. Les clics proches sont traités ensemble.|Con la scheda grafica è veloce. Sul processore ogni clic ha richiesto da 30 secondi a 11 minuti nelle prove. I clic vicini vengono elaborati insieme.|Z kartą graficzną jest szybko. Na procesorze kliknięcie trwało w testach od 30 sekund do 11 minut. Bliskie kliknięcia są liczone razem.|グラフィックカードがあれば短時間です。プロセッサでは試験で 1 クリック 30 秒から 11 分でした。近いクリックはまとめて処理します。|有显卡时很快。测试中，使用处理器时每次点击用时 30 秒到 11 分钟。相近的点击会一起处理。|مع بطاقة الرسومات يكون سريعًا. على المعالج استغرقت كل نقرة في الاختبارات من 30 ثانية إلى 11 دقيقة. تُعالَج النقرات المتقاربة معًا.|그래픽 카드가 있으면 빠릅니다. 프로세서에서는 시험에서 클릭당 30초에서 11분이 걸렸습니다. 가까운 클릭은 함께 처리합니다.|গ্রাফিক্স কার্ডে দ্রুত হয়। প্রসেসরে পরীক্ষায় প্রতি ক্লিকে ৩০ সেকেন্ড থেকে ১১ মিনিট লেগেছে। কাছাকাছি ক্লিক একসঙ্গে হয়।",
"ck_a3":"O contorno é um rascunho. Confira antes de adicionar. Só Salvar grava um novo RTSTRUCT.|The contour is a draft. Check it before adding. Only Save writes a new RTSTRUCT.|El contorno es un borrador. Revíselo antes de añadirlo. Solo Guardar crea un RTSTRUCT nuevo.|Die Kontur ist ein Entwurf. Vor dem Hinzufügen prüfen. Erst Speichern erstellt ein neues RTSTRUCT.|Le contour est une ébauche. Vérifiez-le avant de l’ajouter. Seul Enregistrer crée un nouveau RTSTRUCT.|Il contorno è una bozza. Controllalo prima di aggiungerlo. Solo Salva crea un nuovo RTSTRUCT.|Kontur to szkic. Sprawdź go przed dodaniem. Dopiero Zapisz tworzy nowy RTSTRUCT.|輪郭は下書きです。追加前に確認してください。新しい RTSTRUCT は「保存」でのみ作成されます。|轮廓为草稿，添加前请检查。只有“保存”才会生成新的 RTSTRUCT。|المحيط مسودة. راجعه قبل الإضافة. الحفظ وحده ينشئ RTSTRUCT جديدًا.|윤곽은 초안입니다. 추가하기 전에 확인하세요. 저장해야만 새 RTSTRUCT가 만들어집니다.|কনট্যুরটি খসড়া। যোগ করার আগে যাচাই করুন। শুধু সংরক্ষণ করলে নতুন RTSTRUCT তৈরি হয়।",
"ck_a4":"A imagem é lida em blocos, no máximo 8. O desenho pode terminar antes.|The image is read in blocks, 8 at most. The drawing can finish before that.|La imagen se lee por bloques, 8 como máximo. El dibujo puede terminar antes.|Das Bild wird in Blöcken gelesen, höchstens 8. Die Kontur kann früher fertig sein.|L’image est lue par blocs, 8 au plus. Le tracé peut se terminer avant.|L’immagine viene letta a blocchi, al massimo 8. Il disegno può finire prima.|Obraz jest czytany blokami, najwyżej 8. Kontur może być gotowy wcześniej.|画像は最大 8 ブロックに分けて読み取ります。描画はそれより早く終わることがあります。|图像按块读取，最多 8 块。绘制可能提前完成。|تُقرأ الصورة على كتل، 8 كحد أقصى. قد ينتهي الرسم قبل ذلك.|영상은 최대 8개 블록으로 나누어 읽습니다. 그 전에 끝날 수도 있습니다.|ছবি ব্লকে ভাগ করে পড়া হয়, সর্বোচ্চ ৮টি। তার আগেই আঁকা শেষ হতে পারে।",
"ck_k_barra":"busca pelo nome|searches by name|busca por nombre|nach Namen suchen|cherche par nom|cerca per nome|szuka po nazwie|名前で検索|按名称搜索|يبحث بالاسم|이름으로 검색|নাম দিয়ে খোঁজে",
"ck_lente":"Voltar ao corte do ponto|Back to the slice of the point|Volver al corte del punto|Zurück zur Schicht des Punkts|Revenir à la coupe du point|Torna alla sezione del punto|Wróć do warstwy z punktem|点の断面に戻る|返回该点所在断层|العودة إلى مقطع النقطة|지점의 단면으로 돌아가기|বিন্দুর স্লাইসে ফিরুন",
"ck_neste_caso":"Neste caso|In this case|En este caso|In diesem Fall|Dans ce cas|In questo caso|W tym przypadku|このケース|本病例|في هذه الحالة|이 케이스|এই কেসে",
"ck_e_soma":"Esta estrutura é a soma de outras e não aceita exclusão.|This structure is the sum of others and does not accept exclusion.|Esta estructura es la suma de otras y no admite exclusión.|Diese Struktur ist die Summe anderer und lässt kein Ausschließen zu.|Cette structure est la somme d’autres et n’accepte pas d’exclusion.|Questa struttura è la somma di altre e non accetta esclusioni.|Ta struktura jest sumą innych i nie pozwala na wykluczanie.|この構造は複数の構造の合計のため、除外は使えません。|该结构由其他结构合并而成，不支持排除。|هذه البنية مجموع بنى أخرى ولا تقبل الاستبعاد.|여러 구조를 합친 항목이라 제외할 수 없습니다.|এটি একাধিক গঠনের সমষ্টি, তাই বাদ দেওয়া যায় না।",
"ck_e_cheia":"A fila está cheia. Adicione ou descarte uma prévia antes.|The queue is full. Add or discard a finished preview first.|La cola está llena. Añada o descarte antes una vista previa.|Die Liste ist voll. Fügen Sie zuerst eine Vorschau hinzu oder verwerfen Sie sie.|La file est pleine. Ajoutez ou rejetez d’abord un aperçu.|La coda è piena. Prima aggiungi o scarta un’anteprima.|Kolejka jest pełna. Najpierw dodaj lub odrzuć podgląd.|キューがいっぱいです。先にプレビューを追加または破棄してください。|队列已满。请先添加或放弃一个预览。|القائمة ممتلئة. أضف معاينة أو تجاهلها أولًا.|대기열이 가득 찼습니다. 먼저 미리보기를 추가하거나 버리세요.|সারি পূর্ণ। আগে একটি পূর্বরূপ যোগ করুন বা বাতিল করুন।",
"ck_k_enter":"adiciona ao caso|adds to the case|añade al caso|zum Fall hinzufügen|ajoute au cas|aggiunge al caso|dodaje do przypadku|ケースに追加|添加到病例|يضيف إلى الحالة|케이스에 추가|কেসে যোগ করে",
"ck_k_esc":"cancela, pula ou fecha|cancels, skips or closes|cancela, salta o cierra|abbrechen, überspringen, schließen|annule, passe ou ferme|annulla, salta o chiude|anuluje, pomija lub zamyka|取り消し、スキップ、閉じる|取消、跳过或关闭|يلغي أو يتخطى أو يغلق|취소, 건너뛰기 또는 닫기|বাতিল, বাদ বা বন্ধ করে",
"ck_k_alt":"clique que exclui|click that excludes|clic que excluye|Klick zum Ausschließen|clic qui exclut|clic che esclude|kliknięcie wykluczające|除外クリック|排除点击|نقرة استبعاد|제외 클릭|বাদ দেওয়ার ক্লিক",
"ck_clique":"clique|click|clic|Klick|clic|clic|klik|クリック|点击|نقر|클릭|ক্লিক",
"ck_r3d":"Reconstrução 3D|3D reconstruction|Reconstrucción 3D|3D-Rekonstruktion|Reconstruction 3D|Ricostruzione 3D|Rekonstrukcja 3D|3D 再構成|三维重建|إعادة بناء ثلاثية الأبعاد|3D 재구성|3D পুনর্গঠন",
"ck_n_pronta":"{n}, contorno pronto em {t}, volume {v}|{n}, contour ready in {t}, volume {v}|{n}, contorno listo en {t}, volumen {v}|{n}, Kontur fertig nach {t}, Volumen {v}|{n}, contour prêt en {t}, volume {v}|{n}, contorno pronto in {t}, volume {v}|{n}, kontur gotowy po {t}, objętość {v}|{n}、輪郭完了、所要時間 {t}、体積 {v}|{n}，轮廓完成，用时 {t}，体积 {v}|{n}، المحيط جاهز خلال {t}، الحجم {v}|{n}, 윤곽 완료, 소요 시간 {t}, 부피 {v}|{n}, কনট্যুর প্রস্তুত, সময় {t}, আয়তন {v}",
}
def extend(text,errors):
    for key,row in _ROWS.items():
        tr=dict(zip(LANGS,row.split("|"),strict=True))
        if key.startswith("NV_"): errors[key]=tr
        for lang,val in tr.items(): text[lang][key]=val
    for k in ("NV_CANCEL","NV_ERROR","NV_BUSY"):
        errors[k]={lang:text[lang][{"NV_CANCEL":"cancel","NV_ERROR":"failed","NV_BUSY":"busy"}[k]] for lang in LANGS}

CSS = r"""
.rce-tool-row{display:flex;align-items:center;gap:8px;min-width:0}.rce-tool-slot{flex:1;min-width:0}
.rce-layout{display:flex;gap:2px;flex:none;padding:2px;border:1px solid #2b3c56;border-radius:8px;background:#0b1626}
.rce-dialog button.rce-layout-bt{width:30px;height:28px;display:grid;place-items:center;padding:0;border:0;border-radius:6px;background:transparent;color:#9cb7d4;cursor:pointer;transition:background-color 150ms,color 150ms}
.rce-dialog button.rce-layout-bt svg{width:19px;height:19px}.rce-dialog button.rce-layout-bt:hover{color:#dce8fa;background:#16263b}
.rce-dialog button.rce-layout-bt[aria-checked=true]{background:#16314d;color:#fff;box-shadow:inset 0 0 0 1px var(--accent,#4da3ff)}
.rce-dialog button.rce-layout-bt:focus-visible{outline:2px solid var(--accent,#4da3ff);outline-offset:1px}
.rce-plane-frame .rce-planes[data-layout=tres]{grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:minmax(0,1fr)}
.rce-plane-frame .rce-planes[data-layout=tres]>.rce-pane[data-slot]{grid-row:1;grid-column:auto;display:flex}
.rce-plane-frame .rce-planes[data-layout=tres]>.rce-pane[data-plane=scene]{display:none}
@media(max-width:680px){.rce-plane-frame .rce-planes[data-layout=tres]{grid-template-columns:1fr;grid-template-rows:repeat(3,minmax(0,1fr))}}
.rce-ck{--sai:cubic-bezier(.23,1,.32,1);--m:14px;--tinta:color-mix(in srgb,var(--text) 8%,transparent);--tinta-2:color-mix(in srgb,var(--text) 14%,transparent);
 display:flex;flex-direction:column;min-height:0;min-width:0;height:100%;background:var(--panel);border-radius:8px;overflow:hidden;font-variant-numeric:tabular-nums lining-nums}
.rce-ck button{font:inherit;color:inherit;border:0;background:none;padding:0;margin:0;border-radius:6px;cursor:pointer;text-align:start;transition:background-color 120ms ease,color 120ms ease,transform 120ms var(--sai)}
.rce-ck button:active:not(:disabled){transform:scale(.975)}
.rce-ck button:disabled{opacity:.45;cursor:default}
.rce-ck :focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.rce-ck ::selection{background:var(--accent-fraco)}
.ck-visor{flex:none;padding:9px var(--m) 0;display:grid;grid-template-columns:minmax(0,1fr) auto}
.ck-nome{display:flex;gap:9px;min-height:28px;padding-block:4px;font-size:16px;line-height:20px;font-weight:600;overflow-wrap:anywhere}
.ck-nome .ck-arco{margin-top:3px}
.ck-nome>span{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}
.rce-ck .ck-x{width:28px;height:28px;margin-inline-end:-8px;display:grid;place-items:center;color:var(--text-dim)}
.ck-passo{grid-column:1/-1;display:flex;align-items:center;min-height:28px;margin:0;color:var(--text-muted)}
.ck-passo>span{flex:1;line-height:17px}
.ck-passo[data-tom=ok]>span{color:var(--success)}.ck-passo[data-tom=aviso]>span{color:var(--aviso)}.ck-passo[data-tom=perigo]>span{color:var(--perigo)}.ck-passo[data-tom=acao]>span{color:var(--text)}
.ck-leitura{grid-column:1/-1;display:flex;align-items:flex-end;justify-content:space-between;gap:8px;height:46px}
.ck-leitura[data-forma=""]{height:0;overflow:hidden}
.ck-leitura[data-forma=fila]{align-items:center}.ck-leitura[data-forma=fila] .ck-lado{order:-1;flex:1;padding:0;text-align:start}
.ck-leitura[data-forma=fila] .ck-lado b{display:flex;gap:8px;line-height:18px;color:var(--text)}.ck-leitura[data-forma=fila] .ck-lado b .ck-arco{margin-top:2px}.ck-lado em{font-style:normal;font-weight:400;color:var(--text-muted)}
.ck-leitura[data-forma=fila] .ck-lado b span{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:1;overflow:hidden}
.ck-leitura[data-forma=fila] .ck-lado small{display:block;font-size:12px;line-height:16px;padding-inline-start:22px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.ck-leitura[data-forma=fila] .ck-lado small:only-child{padding:0;color:var(--text-dim)}
.ck-leitura[data-forma=fila] .ck-tempo{font-size:27px;line-height:32px;font-weight:350;margin:0}
.ck-tempo{font-size:42px;line-height:46px;font-weight:300;letter-spacing:-.025em;direction:ltr;unicode-bidi:isolate;margin-inline-start:-2px}
.ck-valor{font-size:42px;line-height:46px;font-weight:300;letter-spacing:-.025em;white-space:nowrap;margin-inline-start:-2px}.ck-valor:empty{display:none}.ck-valor bdi{line-height:0}.ck-valor small{font-size:16px;line-height:0;font-weight:400;letter-spacing:0;color:var(--text-muted)}
.ck-tempo[data-longo=true]{font-size:34px}
.ck-lado{min-width:0;padding-bottom:6px;text-align:end;font-size:12px;line-height:15px;color:var(--text-muted);overflow-wrap:anywhere}
.ck-lado b{display:block;font-weight:600;color:var(--text)}
.ck-regua{grid-column:1/-1;height:12px;display:flex;align-items:center;gap:0}
.ck-regua i{flex:1;height:1px;background:var(--line-strong);transform-origin:50% 50%}
.ck-regua[data-ligada=true]{gap:3px}
.ck-regua[data-ligada=true] i{height:3px}
.ck-regua i.ck-lido{background:var(--text)}
.ck-regua i.ck-agora{background:var(--accent);animation:rce-ck-pulsa 1.5s ease-in-out infinite alternate}
@keyframes rce-ck-pulsa{to{opacity:.35}}
.rce-ck[data-curto=true] .ck-visor{grid-template-columns:minmax(0,1fr) auto auto;align-items:center;padding-bottom:2px}
.rce-ck[data-curto=true] .ck-leitura{grid-area:1/2;height:28px}.rce-ck[data-quieto=true] .ck-visor{display:none}.rce-ck[data-curto=true] :is(.ck-x,.ck-valor small){display:none}.rce-ck[data-curto=true] :is(.ck-valor,.ck-leitura[data-forma=fila] .ck-tempo){font-size:19px;line-height:28px;font-weight:400}.rce-ck[data-curto=true] .ck-tempo{font-size:19px;line-height:28px;font-weight:400}
.rce-ck[data-curto=true] :is(.ck-passo,.ck-lado){display:none}
:root[data-tema="claro"] .rce-ck .ck-arco{filter:drop-shadow(0 0 .6px #16202ecc)}:root[data-tema="claro"] .rce-ck .ck-ponto{box-shadow:0 0 0 1px #16202e55}
.ck-arco{flex:none;width:14px;height:14px;display:block;overflow:visible;color:var(--cor,var(--text-dim))}
.ck-arco circle{fill:transparent;stroke:currentColor;stroke-width:2;stroke-dasharray:100 0;transition:stroke-dasharray 220ms var(--sai),fill 220ms var(--sai);transform-origin:50% 50%}
.ck-arco .ck-trilho{display:none}.ck-arco[data-e=run] .ck-trilho{display:block;opacity:.28;stroke-dasharray:none!important;animation:none!important}
.ck-arco[data-e=run] circle{stroke-dasharray:58 42;animation:rce-ck-gira 1.1s linear infinite}
.ck-arco[data-e=queued] circle{stroke-dasharray:6 10.67;stroke:var(--text-dim)}
.ck-arco[data-e=ready] circle,.ck-arco[data-e=ok] circle{fill:currentColor}
.ck-arco path{fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
@keyframes rce-ck-gira{to{transform:rotate(360deg)}}
.ck-corpo{flex:1;min-height:0;display:flex;flex-direction:column;overflow:hidden}
.ck-pagina{flex:1;min-height:0;display:flex;flex-direction:column;padding:6px var(--m) 8px;overflow-y:auto;scrollbar-width:thin;scrollbar-color:var(--line-strong) transparent;overscroll-behavior:contain;opacity:1;transition:opacity 140ms var(--sai)}
@starting-style{.ck-corpo[data-nova=true]>.ck-pagina{opacity:0}}
.ck-pagina p{margin:0 0 9px;color:var(--text-muted);line-height:18px;text-wrap:pretty}
.ck-pagina p.ck-forte{color:var(--text)}.ck-pagina p.ck-aviso{color:var(--aviso)}.ck-pagina p.ck-fraco{color:var(--text-dim);font-size:12px;line-height:16px}
.ck-teclas{display:grid;gap:4px;margin:2px 0 12px}
.rce-ck .ck-tecla{min-height:34px;padding:6px 11px;display:flex;align-items:center;gap:8px;background:var(--tinta);line-height:17px}
.rce-ck{--chave:color-mix(in srgb,var(--text) 90%,var(--panel))}.rce-ck .ck-tecla.ck-mestra{min-height:38px;background:var(--chave);color:var(--bg-0);font-weight:600}
.ck-tecla kbd,.ck-pular kbd{margin-inline-start:auto;font:inherit;font-size:11.5px;font-weight:400;opacity:.78;direction:ltr}
.ck-enquanto{display:grid;grid-template-columns:14px minmax(0,1fr) auto;gap:9px;margin-top:4px;padding-top:10px;border-top:1px solid var(--line);line-height:18px}.ck-enquanto .ck-arco{margin-top:2px}
.ck-titulo{font-size:12px;line-height:18px;color:var(--text-muted);margin:0 0 4px}
.ck-par{display:grid;grid-template-columns:1fr 1fr;gap:2px;padding:2px;border-radius:8px;background:var(--tinta);margin-bottom:6px}
.rce-ck .ck-par button{min-height:30px;padding:4px 6px;text-align:center;color:var(--text-muted);overflow-wrap:anywhere}
.rce-ck .ck-par button:is([aria-checked=true],[aria-selected=true]){background:var(--tinta-2);color:var(--text);font-weight:600}
.rce-ck .ck-par button.ck-fora[aria-checked=true]{background:var(--chave);color:var(--bg-0)}
.rce-ck .ck-lente{position:relative;flex:0 100 132px;min-height:0;margin-top:auto;border-radius:6px;overflow:hidden;background:#000;--cor:#fff}.rce-ck .ck-lente:active:not(:disabled){transform:none}
.ck-lente canvas{position:absolute;inset:0;width:100%;height:100%}.ck-lente .ck-arco{position:absolute;left:50%;top:50%;width:20px;height:20px;margin:-10px 0 0 -10px;filter:drop-shadow(0 0 1px #000)}.ck-lente .ck-arco circle{stroke-width:1.4}.ck-lente .ck-miolo{stroke:none!important;fill:#fff!important}
.ck-escolha{padding-inline:0;padding-bottom:0;overflow:hidden}
.ck-escolha>.ck-par{margin-inline:var(--m);flex:none}
.rce-ck .ck-busca{flex:none;display:flex;align-items:center;gap:8px;margin:0 var(--m);height:30px;border-bottom:1px solid var(--line-strong);color:var(--text-dim)}
.ck-busca:focus-within{border-color:var(--accent)}
.ck-busca svg{flex:none;width:14px;height:14px}
.rce-ck .ck-busca input[type=search]{flex:1;min-width:0;height:28px;margin:0;border:0!important;outline:0;background:none!important;padding:0!important;color:var(--text)!important;caret-color:var(--accent)}
.ck-busca input::placeholder{color:var(--text-dim);opacity:1}.ck-busca input::-webkit-search-cancel-button{display:none}
.ck-rol{flex:1;min-height:0;overflow-y:auto;padding:4px calc(var(--m) - 8px) 8px;scrollbar-width:thin;scrollbar-color:var(--line-strong) transparent;overscroll-behavior:contain}
.ck-rol h4,.ck-pagina h4{position:sticky;top:-4px;z-index:1;margin:0;padding:9px 8px 5px;font-size:12px;line-height:16px;font-weight:400;color:var(--text-dim);background:var(--panel)}
.ck-item{display:grid;grid-template-columns:minmax(0,1fr) 28px;border-radius:6px}
.rce-ck .ck-item>button:first-child{min-height:28px;padding:5px 8px;display:flex;align-items:flex-start;gap:9px;line-height:18px;overflow-wrap:anywhere}
.ck-ponto{flex:none;width:8px;height:8px;margin-top:5px;border-radius:50%;background:var(--cor)}
.ck-item[data-sel=true]{background:var(--tinta-2)}.ck-item[data-sel=true]>button:first-child{font-weight:600}
.rce-ck .ck-item>.ck-por{min-height:28px;display:grid;place-items:center;color:var(--text-dim)}
.ck-por svg,.ck-x svg{width:12px;height:12px}
.rce-ck .ck-linha-lista{width:100%;min-height:30px;padding:6px 8px;display:flex;gap:10px;line-height:18px}.ck-linha-lista span{flex:1;overflow-wrap:anywhere}.ck-linha-lista em{font-style:normal;color:var(--text-dim)}
.ck-fila{padding-bottom:0;overflow:hidden}
.ck-fila-topo{flex:none;display:grid;grid-template-columns:minmax(0,1fr);margin-bottom:6px}
.ck-fila-topo strong{font-weight:600;line-height:18px;overflow-wrap:anywhere}.ck-fila-topo span{font-size:12px;line-height:17px;color:var(--text-muted)}
.ck-fila>.ck-teclas{flex:none;margin-bottom:6px}
.ck-fila .ck-rol{margin-inline:calc(var(--m)*-1);padding-top:0}
.rce-ck .ck-carta{width:100%;min-height:29px;padding:5px 8px;display:grid;grid-template-columns:14px minmax(0,1fr) auto;gap:0 9px;line-height:18px}
.ck-carta .ck-arco{margin-top:2px}
.ck-carta .ck-n{overflow-wrap:anywhere;hyphens:auto}.ck-carta .ck-s{font-size:12px;color:var(--text-dim);text-align:end;max-width:104px}
.ck-cartao{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:start}.ck-por-que{grid-column:1/-1;margin:0;padding-block:0 4px;padding-inline:31px 8px;font-size:12px;line-height:16px;color:var(--text-muted)}
.rce-ck .ck-de-novo{max-width:112px;min-height:28px;padding:5px 8px;background:var(--tinta);color:var(--text);line-height:18px;font-size:12px}
.ck-carta[data-e=done] .ck-n,.ck-carta[data-e=skipped] .ck-n{color:var(--text-muted)}
.ck-carta[data-e=ready] .ck-s{color:var(--success)}.ck-carta[data-e=ready][data-limite=true] .ck-s{color:var(--aviso)}.ck-carta[data-e=failed] .ck-s{color:var(--perigo)}
.ck-carta:is([data-e=run],[data-e=applying]) .ck-s{color:var(--text);direction:ltr}
.ck-carta[aria-current=step]{background:var(--tinta-2)}.ck-carta[aria-current=step] .ck-n{font-weight:600}.ck-carta[aria-current=step] .ck-s{color:var(--text)}
.ck-fila-pe{flex:none;display:flex;justify-content:space-between;gap:6px;margin-inline:-8px;padding:2px 0 4px}
.rce-ck .ck-fila-pe button,.rce-ck .ck-pular{min-height:28px;padding:4px 8px;color:var(--text-muted);font-size:12px;line-height:16px}
.rce-ck .ck-pular{display:flex;align-items:center;gap:7px;margin-inline-end:-8px;color:var(--text);background:var(--tinta);flex:none}
.ck-pe{flex:none;display:grid;grid-template-columns:minmax(0,1fr) 28px auto 28px 30px;align-items:center;height:36px;padding-inline:var(--m) 7px;border-top:1px solid var(--line);font-size:12px;color:var(--text-muted)}
.ck-pe .ck-rot{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rce-ck .ck-pe button{height:28px;display:grid;place-items:center;color:var(--text-muted)}.ck-pe svg{width:11px;height:11px}.rce-ck .ck-pe .ck-aj{font-size:14px;margin-inline-start:2px}
.ck-pe output{min-width:50px;height:28px;line-height:28px;text-align:center;color:var(--text);direction:ltr;border-radius:6px;font-size:13px}.ck-pe output small{font-size:12px;color:var(--text-muted)}
.rce-ck .ck-pe .ck-aj[aria-expanded=true]{background:var(--tinta-2);color:var(--text)}
.rce-ck input[type=range]{width:100%;margin:6px 0 10px;height:16px;accent-color:var(--text-muted)}
.ck-atalhos{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;margin:0 0 10px;font-size:12px;line-height:18px}.ck-atalhos dt{direction:ltr}.ck-atalhos dd{margin:0;color:var(--text-muted)}
.rce-ck[data-curto=true] .ck-pe{display:none}
.ck-sinal{position:absolute;width:0;height:0;color:var(--cor);pointer-events:none}
.ck-sinal .ck-arco{position:absolute;left:-13px;top:-13px;width:26px;height:26px;filter:drop-shadow(0 0 1px #000) drop-shadow(0 0 1px #000);transition:transform 180ms cubic-bezier(.23,1,.32,1),opacity 180ms cubic-bezier(.23,1,.32,1),scale 220ms cubic-bezier(.23,1,.32,1)}
@starting-style{.ck-sinal .ck-arco{transform:scale(1.7);opacity:0}}
.ck-sinal .ck-arco circle{stroke-width:1.6}
.ck-sinal .ck-arco .ck-miolo{stroke:none;fill:#fff;animation:none!important}
.ck-sinal[data-e=ready] .ck-arco{scale:.34}.ck-sinal[data-e=ready] .ck-arco circle{fill:transparent;stroke-width:4;stroke:#fff}
.ck-sinal .ck-traco{display:none;stroke:#fff;stroke-width:2.2}.ck-sinal[data-e=fora] .ck-arco{scale:.62}.ck-sinal[data-e=fora] .ck-arco circle{stroke:#fff;stroke-width:1.8}.ck-sinal[data-e=fora] .ck-miolo{display:none}.ck-sinal[data-e=fora] .ck-traco{display:block}
.ck-sinal span{position:absolute;left:19px;top:-9px;white-space:nowrap;color:#fff;font-size:12.5px;line-height:18px;font-weight:600;font-variant-numeric:tabular-nums;text-shadow:0 0 2px #000,0 0 3px #000,0 1px 4px #000}
.ck-sinal span i{position:absolute;bottom:16px;left:0;font-style:normal;font-weight:400;font-size:12px;opacity:1;transition:opacity 400ms ease}
.ck-sinal span i[data-some=true]{opacity:0}
.ck-legenda-img{position:absolute;inset-inline-start:9px;bottom:7px;max-width:calc(100% - 18px);color:var(--img-texto);font-size:12px;line-height:16px;text-shadow:0 0 2px #000,0 0 3px #000;pointer-events:none;font-variant-numeric:tabular-nums}
.ck-legenda-img b{font-weight:600}
.ck-seta{position:absolute;pointer-events:none;color:#fff;font-size:12px;line-height:16px;text-shadow:0 0 2px #000,0 0 3px #000;white-space:nowrap;transform:translate(15px,14px)}
@media (hover:hover) and (pointer:fine){
 .rce-ck .ck-x:hover,.rce-ck .ck-de-novo:hover,.rce-ck .ck-item>button:hover,.rce-ck .ck-linha-lista:hover,.rce-ck .ck-carta:hover,.rce-ck .ck-fila-pe button:hover{background:var(--tinta);color:var(--text)}
 .rce-ck .ck-tecla:not(.ck-mestra):hover:not(:disabled),.rce-ck .ck-pular:hover,.rce-ck .ck-pe button:hover:not(:disabled){background:var(--tinta-2)}
 .rce-ck .ck-tecla.ck-mestra:hover{background:var(--text)}
 .rce-ck .ck-par button:hover{color:var(--text)}.rce-ck .ck-par button.ck-fora[aria-checked=true]:hover{color:var(--bg-0)}
}
.rce-dialog[data-wand=true] .rce-canvas{cursor:crosshair}
.rce-pane{position:relative}
.ck-so-leitor{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.ck-sinais{position:absolute;overflow:hidden;pointer-events:none}
.rce-ck[data-curto=true]{height:auto;flex:none}.rce-ck[data-curto=true] .ck-corpo{display:none}
.rce-dialog .rdt-toolbar .rce-nv-toggle{display:inline-flex;align-items:center}.rce-nv-toggle .ck-arco{width:13px;height:13px;vertical-align:-2px;margin-inline-end:5px}.rce-nv-toggle [data-t]{font-variant-numeric:tabular-nums;margin-inline-start:4px}
@media (prefers-reduced-motion:reduce){.rce-ck *,.ck-sinal,.ck-sinal *{animation:none!important;transition:none!important}}
"""

JS = r"""
  // Fases do clique único: idle, run, ready, failed; notice quando a estação ou a série não permite.
  var nv={open:false,parked:false,active:false,phase:'idle',choice:null,points:[],t0:0,end:null,stage:null,blocks:0,note:'',error:'',exclude:false,truncated:false,volume:null,device:'',usedSmooth:null,token:null,revision:null,
   request:null,serial:0,roi:0,smooth:nvStoredSmooth(),labels:[],templates:[],why:'',station:null,sheet:null,tab:'est',search:'',tpl:null,cur:-1,fast:false,jobs:new Map(),batch:0,poll:0,pollFails:0,applying:false,review:null,readyAt:0,shown:null,inCase:[],keys:0};
  function nvStoredSmooth(){try{const v=Number(localStorage.getItem('radai.editor.nvSmooth'));return Number.isFinite(v)&&v>=.5&&v<=10?Math.round(v*2)/2:1}catch(_){return 1}}
  function nvDevice(name){try{if(name)localStorage.setItem('radai.editor.nvDevice',String(name).toLowerCase());return localStorage.getItem('radai.editor.nvDevice')||''}catch(_){return ''}}
  const nvLang=()=>document.documentElement.lang||'pt-BR',nvNow=()=>performance.now()/1000;
  const nvDigits=s=>nvLang()==='bn'?String(s).replace(/\d/g,x=>'০১২৩৪৫৬৭৮৯'[x]):String(s);
  const nt=(k,v={})=>{let s=t('ck_'+k);for(const [a,b] of Object.entries(v))s=s.replace('{'+a+'}',()=>typeof b==='number'?nvDigits(b):b);return s};
  const nvEsc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const nvNum=(x,n=1)=>Number(x).toLocaleString(nvLang()==='ar'?'ar-u-nu-latn':nvLang(),{minimumFractionDigits:n,maximumFractionDigits:n});
  const nvML=v=>'\u2066'+nvNum(v,v>=1000?0:v<.1?2:1)+'\u00a0mL\u2069',nvMM=x=>'\u2066'+nvNum(x)+'\u00a0mm\u2069';
  const nvClock=s=>{s=Math.max(0,Math.floor(s));const h=Math.floor(s/3600),m=Math.floor(s/60)%60,z=x=>String(x).padStart(2,'0');return nvDigits((h?h+':'+z(m):m)+':'+z(s%60))};
  const NV_TIME=/>[\d০-৯:]+</g,nvAt=(s,r)=>r.querySelector(s);
  const NV_ICON={x:'<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2 2l8 8M10 2l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>',
   more:'<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M6 1.5v9M1.5 6h9" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>',
   less:'<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M1.5 6h9" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>',
   lens:'<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M9.4 9.4L13 13M10.7 6a4.7 4.7 0 1 1-9.4 0 4.7 4.7 0 0 1 9.4 0z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>'};
  function nvArc(e,c,extra=''){const mark={done:'M3.4 7.4l2.5 2.5 4.8-5.6',failed:'M7 3v4.6M7 10.7v.1',skipped:'M3.6 7h6.8'}[e];
   return '<svg class="ck-arco" viewBox="0 0 14 14" data-e="'+e+'" style="'+(c?'--cor:rgb('+c+')':'')+(e==='failed'?';--cor:var(--perigo)':'')+'" aria-hidden="true">'+(mark?'<path d="'+mark+'"/>':'<circle class="ck-trilho" cx="7" cy="7" r="5.6"/><circle cx="7" cy="7" r="5.6" pathLength="100"/>')+extra+'</svg>'}
  const nvName=i=>i?i.card||i.name:nt('auto'),nvColor=i=>i?(i.color||[255,197,67]).join(','):null;
  const nvSum=i=>!!i&&!!i.parts?.length&&!i.point;
  const nvToggle=button('nvTitle',()=>{if(E.sceneEnabled&&!cfg.externalScene){showScene(false);toggleNV(true);}else toggleNV(!nv.open);}),nvBar=node('section','rce-ck');
  nvToggle.classList.add('rce-nv-toggle');nvToggle.disabled=true;nvToggle.setAttribute('aria-expanded','false');tabs.before(nvToggle);
  nvBar.setAttribute('aria-label','Click AI');nvBar.hidden=true;
  nvBar.innerHTML='<header class="ck-visor"><div class="ck-nome"></div><button type="button" class="ck-x" data-f="close">'+NV_ICON.x+'</button><p class="ck-passo"></p><div class="ck-leitura"><div class="ck-tempo" role="timer" aria-live="off"></div><div class="ck-valor"></div><div class="ck-lado"></div></div><div class="ck-regua" role="img">'+'<i></i>'.repeat(8)+'</div></header><div class="ck-corpo"></div><footer class="ck-pe"><span class="ck-rot" id="rce-ck-suav">'+nvEsc(nt('suav'))+'</span><button type="button" data-f="smooth" data-v="-0.5" data-fk="s-" aria-label="'+nvEsc(nt('suav_menos'))+'">'+NV_ICON.less+'</button><output role="spinbutton" tabindex="0" data-fk="faixa" aria-labelledby="rce-ck-suav" aria-valuemin="0.5" aria-valuemax="10"></output><button type="button" data-f="smooth" data-v="0.5" data-fk="s+" aria-label="'+nvEsc(nt('suav_mais'))+'">'+NV_ICON.more+'</button><button type="button" class="ck-aj" data-f="sheet" data-v="ajuda" data-fk="f3" aria-label="'+nvEsc(nt('ajuda'))+'" title="'+nvEsc(nt('ajuda'))+'">?</button></footer><div class="ck-so-leitor" role="status" aria-live="polite"></div>';
  nvAt('.ck-x',nvBar).title=nt('fechar');nvAt('.ck-x',nvBar).setAttribute('aria-label',nt('fechar'));
  // GUARDA: a suavizacao fica na estacao e vale para toda estrutura inserida, sem voltar a zero entre elas.
  function setNVSmooth(x){nv.smooth=Math.round(Math.max(.5,Math.min(10,Number(x)||.5))*2)/2;try{localStorage.setItem('radai.editor.nvSmooth',String(nv.smooth))}catch(_){}paintNV();}
  // GUARDA: sem resultado anterior não se sabe onde a estação processa, e o primeiro clique numa placa também demora enquanto os pesos carregam.
  function nvPatience(){
   const known=nvDevice();if(known&&known!=='cpu')return;
   clearTimeout(nv.slow);nv.slow=setTimeout(()=>{if(nv.open&&!E.closed&&!E.suspended&&nvWorking())window.radaiFala?.dizer('editor.clique_demora');},known?8000:30000);
  }
  const nvPlaced=()=>/^(cuda|gpu)/.test(nv.station||nvDevice());
  function nvAuth(){return {s:E.session.session,csrf:E.session.csrf,revision:E.session.revision,lang:nvLang()}}
  function queueCall(path,data){return nvPost(path,Object.assign({s:E.session.session,csrf:E.session.csrf},data))}
  async function nvPost(path,data,signal){
   const r=await fetch('/api/contour-edit/'+path,{method:'POST',headers:{'Content-Type':'application/json'},signal,body:JSON.stringify(data)});let j;
   try{j=await r.json()}catch(_){j={error:'NV_ERROR'}}
   if(!r.ok||j.error||j.erro){const code=j.error||'NV_ERROR';throw Object.assign(Error(code),{code})}return j;
  }
  function nvReason(code,where){
   const key={LOW_MEMORY:'e_memoria',RESOURCE_LIMIT:'e_memoria',NV_POINT:'e_ponto',NV_BUSY:where==='fila'?'e_cheia':'e_ocupado',NV_UNKNOWN:where==='auto'?'e_nada':'e_vazio',NV_TERMS:'e_termos',NV_ABSENT:'e_ausente',NV_CT:'e_ct'}[code];
   if(key)return nt(key);
   return errors[code]&&!['NV_ERROR','NV_CANCEL','EDIT_FAILED'].includes(code)?errorText(code):nt('e_geral');
  }
  function tplName(tp){return tp.origin!=='proprio'&&window.radaiFrase?window.radaiFrase(tp.name):tp.name}
  const nvCards=()=>nv.tpl?nv.tpl.cards:[];
  const nvRunning=()=>nvCards().find(c=>c.state==='running'),nvReadyCards=()=>nvCards().filter(c=>c.state==='ready');
  const nvWorking=()=>nv.phase==='run'||nvCards().some(c=>['queued','running'].includes(c.state));
  const nvWaiting=()=>nvWorking()||nv.phase==='ready'||nvReadyCards().length>0;
  function setNV(values){Object.assign(nv,{phase:'idle',choice:null,points:[],t0:0,end:null,stage:null,blocks:0,note:'',error:'',exclude:false,truncated:false,volume:null,token:null,revision:null},values)}

  async function setupNV(){
   clearTimeout(nv.poll);nv.poll=0;nv.jobs.clear();nv.tpl=null;nv.cur=-1;nvSpots();
   try{const data=await call('nv-catalog',nvAuth());if(E.closed)return;nvToggle.disabled=false;nvToggle.title='';
    if(data.error_code){nv.why=t(data.error_code);setNV({phase:'notice',error:data.error_code});}
    else{
     nv.why='';nv.labels=data.labels||[];nv.station=data.device||null;if(nv.station)nvDevice(nv.station);
     nv.templates=(data.templates||[]).filter(tp=>(tp.labels||[]).some(i=>nv.labels.some(l=>l.id===i)));
    }
    paintNV();
    // Só o atalho explícito de segmentação abre o painel de IA.
    if(cfg.nvFirst&&!nv.open&&!E.closed)toggleNV(true);
   }catch(err){nvToggle.title=err.message;}
  }
  function nvCamera(){return !!E.sceneEnabled&&!cfg.externalScene}
  // Fechar a barra não interrompe nada: só Cancelar interrompe.
  function toggleNV(open,park){
   open=!!open&&!nvToggle.disabled&&!!E.session&&E.initialReady&&!E.copying;
   if(!open&&nvBar.contains(document.activeElement))nvToggle.focus({preventScroll:true});
   if(open&&nvCamera())showScene(false);
   nv.open=nv.active=open;nv.parked=!open&&!!park;syncDock();nvToggle.setAttribute('aria-expanded',String(open));d.dataset.wand=String(open);
   if(open){E.showClickPlane?.();closeMenu(false);inter.hidden=true;nv.sheet=null;
    if(nv.phase==='ready'){if(nv.revision===E.session.revision)nvShow(nv.token);else Object.assign(nv,{phase:'failed',error:nt('e_geral'),token:null});}
   }else{
    nv.review=null;E.preview=null;nv.shown=null;
    if(!nvWaiting()&&!park&&E.session&&!E.closed)nv.releasing=call('nv-release',nvAuth()).catch(()=>{});
   }
   paintNV();if(E.initialReady&&!E.closed&&!E.suspended)showPlanes();refreshControls();
  }
  function nvShow(token){E.preview=token;nv.shown=null;nv.roi=0;nv.readyAt=nvNow();if(!matchMedia('(prefers-reduced-motion:reduce)').matches)E.opacity.set(0,0);}
  function nvEmerge(){
   if(!E.opacity.has(0))return;const start=nvNow(),token=E.preview;
   (function step(){if(E.closed||E.preview!==token||!E.opacity.has(0)){E.opacity.delete(0);return}
    const k=Math.min(1,(nvNow()-start)/.22);if(k<1)E.opacity.set(0,1-(1-k)**3);else E.opacity.delete(0);
    for(const a in E.planes)draw(a);if(k<1)requestAnimationFrame(step);})();
  }
  function nvFocus(){E.planes[E.active]?.canvas.focus({preventScroll:true})}
  function nvSay(s){nvAt('.ck-so-leitor',nvBar).textContent=s}
  function chooseNV(item){
   nv.serial++;nv.request?.abort();nv.request=null;E.preview=null;nv.shown=null;setNV({choice:item});paintNV();if(E.initialReady&&!E.closed&&!E.suspended)showPlanes();
  }
  function nvKeep(entry){nv.inCase.push(entry);nvSay(nt('n_caso',{n:nvName(entry.item),v:nvML(entry.volume??0),t:nvClock(entry.seconds||0)}))}

  /* fila */
  function appendLabels(ids,title){
   if(nv.applying||E.busy||nv.request)return;
   if(!nv.tpl){E.preview=null;setNV({});nv.tpl={name:title,cards:[]};nv.fast=false;nv.cur=-1;}
   const cards=nv.tpl.cards,seen=new Set(cards.map(c=>c.item.id));
   for(const id of ids){
    const item=nv.labels.find(l=>l.id===id);if(!item||seen.has(id))continue;
    seen.add(id);cards.push({item,k:String(++nv.keys),state:'todo',job:null,sample:null,error:'',preview:null,seconds:null,volume:null,blocks:0,stage:null,t0:0,truncated:false});
   }
   if(title!==nv.tpl.name)nv.tpl.name=nt('lista');
   if(nv.fast&&nv.cur<0)advanceCard();
   paintNV();showPlanes();
  }
  function clearJobs(){
   nv.batch++;nv.serial++;clearTimeout(nv.poll);nv.request?.abort();nv.request=null;
   const jobs=[...nv.jobs.keys()];nv.jobs.clear();
   if(jobs.length&&E.session)queueCall('nv-queue-cancel',{jobs}).catch(()=>{});
   nv.tpl=null;nv.cur=-1;nv.fast=false;nv.review=null;nv.sheet=null;nv.lastCur=-1;if(nv.phase!=='notice')setNV({});
  }
  function firstOpen(){const cards=nvCards();let i=cards.findIndex(c=>['todo','failed'].includes(c.state));if(i<0)i=cards.findIndex(c=>c.state==='skipped');return i}
  function beginFast(){const i=firstOpen();if(!nv.tpl||i<0)return false;nv.fast=true;nv.cur=i;return true}
  function advanceCard(){const cards=nvCards(),n=cards.length;for(let k=1;k<=n;k++){const j=(nv.cur+k+n)%n;if(['todo','failed'].includes(cards[j].state)){nv.cur=j;return}}nv.cur=-1}
  function nextReady(from){const l=nvCards(),n=l.length,i=l.indexOf(from);for(let k=1;k<n;k++){const c=l[(i+k)%n];if(c.state==='ready'&&c.preview)return c}return null}
  function clearReview(){nv.review=null;E.preview=null;nv.shown=null;paintNV();showPlanes();}
  function pickCard(c){
   if(!c||E.busy||nv.applying)return;
   if(c.state==='ready'&&c.preview){nv.review=c;nv.sheet=null;nvShow(c.preview);if(c.sample){activate(c.sample.plane);nvGo(c.sample);}else showPlanes();paintNV();return;}
   if(!['todo','failed','skipped'].includes(c.state))return;
   if(c.state==='skipped')c.state='todo';nv.fast=true;nv.cur=nvCards().indexOf(c);paintNV();
  }
  async function sendCard(card){
   Object.assign(card,{state:'queued',error:'',job:null,preview:null,blocks:0,stage:null,t0:0,seconds:null,volume:null});
   if(nv.fast&&nvCards()[nv.cur]===card)advanceCard();paintNV();
   const batch=nv.batch,revision=E.session.revision;
   try{await nv.releasing;if(batch!==nv.batch||E.closed)return;const r=await queueCall('nv-queue',{revision,smooth_mm:nv.smooth,label:card.item.id,lang:nvLang(),sample:nvSample(card.sample)});
    if(E.closed||batch!==nv.batch){if(!E.closed)queueCall('nv-queue-cancel',{jobs:[r.job]}).catch(()=>{});return;}
    card.job=r.job;nv.jobs.set(r.job,card);nvPatience();syncQueue(r,false);
   }catch(err){if(E.closed||batch!==nv.batch)return;card.state='failed';card.error=nvReason(err.code,'fila');nvSay(nvName(card.item)+', '+nt('s_failed'));if(nv.cur<0)nv.cur=nvCards().indexOf(card);paintNV();}
  }
  function syncQueue(r,polled){
   const drop=[];
   for(const j of (r&&r.jobs)||[]){const c=nv.jobs.get(j.job);if(!c||['ready','applying','done'].includes(c.state))continue;
    const before=c.state;Object.assign(c,{truncated:!!j.truncated,smooth_mm:j.smooth_mm,blocks:j.blocks||0,stage:j.stage||null,volume:j.volume_ml??null,preview:j.preview_id,seconds:j.seconds,device:j.device});
    c.state=j.state==='cancelled'?'failed':j.state;nvDevice(j.device);
    if(c.state==='running'){const at=nvNow()-(j.elapsed??0);if(before!=='running'||!c.t0||(j.elapsed!=null&&Math.abs(at-c.t0)>1.5))c.t0=at;}
    if(c.state==='ready'&&before!=='ready')nvSay(c.volume!=null?nt('n_pronta',{n:nvName(c.item),t:nvClock(c.seconds||0),v:nvML(c.volume)}):nvName(c.item)+', '+nt('p_pronta'));
    if(c.state==='failed'){c.end=c.t0?nvNow()-c.t0:null;c.error=nvReason(j.error_code||'NV_ERROR');nvSay(nvName(c.item)+', '+nt('s_failed'));drop.push(j.job);}
   }
   for(const [id,c] of nv.jobs){
    if(polled&&polled.has(id)&&!r.jobs.some(j=>j.job===id)&&['queued','running'].includes(c.state)){c.state='failed';c.error=nt('e_geral');}
    if(c.state==='failed')nv.jobs.delete(id);
   }
   if(drop.length)queueCall('nv-queue-cancel',{jobs:drop}).catch(()=>{});
   if(nv.tpl&&nv.fast&&nv.cur<0&&!nvWorking())advanceCard();
   paintNV();schedulePoll();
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
     for(const [id,c] of nv.jobs)if(['queued','running'].includes(c.state)){pending.push(id);c.state='failed';c.error=nt('e_geral');nv.jobs.delete(id);}
     if(pending.length)queueCall('nv-queue-cancel',{jobs:pending}).catch(()=>{});
     nv.pollFails=0;paintNV();return;
    }schedulePoll();}
  }

  /* clique único: identificar e desenhar são dois pedidos do mesmo clique, com um relógio só */
  const nvSample=s=>({plane:s.plane,index:s.index,x:s.x,y:s.y,label:s.label});
  function nvClick(a,e){
   e.preventDefault();if(e.button!==0||!E.session||E.busy||nv.applying||nv.phase==='notice')return;
   const p=E.planes[a],f=point(p,e);activate(a);p.canvas.focus({preventScroll:true});if(!p.loaded)return;nv.sheet=null;
   if(nv.tpl){
    if(nv.review||e.altKey)return;if(!f){nv.note=nt('e_ponto');paintNV();return;}
    if(!nv.fast&&!beginFast())return;const card=nvCards()[nv.cur];if(!card)return;
    nv.note='';card.sample=nvTake(a,f,1);sendCard(card);nvGo(card.sample,a);return;
   }
   if(nv.phase==='run'){nv.note=nt('e_ocupado');paintNV();return;}
   const out=e.altKey||nv.exclude,refine=nv.phase==='ready';
   const refuse=!f?'e_ponto':out&&!refine?'e_antes':out&&nvSum(nv.choice)?'e_soma':'';
   if(refuse){nv.note=nt(refuse);paintNV();return;}
   const sample=nvTake(a,f,out?0:1),points=refine?[...nv.points,sample]:[sample];
   nvStart(points);nvGo(sample,a);
  }
  function nvStart(points){
   E.preview=null;nv.shown=null;
   Object.assign(nv,{phase:'run',points,t0:nvNow(),end:null,stage:null,blocks:0,note:'',error:'',exclude:false,truncated:false,volume:null,token:null,usedSmooth:nv.smooth});
   nvSay(nvName(nv.choice)+', '+nt(nvStep(nv)));paintNV();nvPatience();nvAsk();
  }
  async function nvAsk(){
   const seq=++nv.serial,ctrl=new AbortController(),mine=()=>seq===nv.serial&&!E.closed;nv.request=ctrl;
   let asking=false;const look=async()=>{
    if(!mine()||!nv.request||asking)return;asking=true;
    try{const s=(await queueCall('nv-queue-state',{})).manual;if(mine()&&nv.request&&s){const was=nvStep(nv);nv.stage=s.stage||null;nv.blocks=s.blocks||0;if(nvStep(nv)!==was)nvSay(nvName(nv.choice)+', '+nt(nvStep(nv)));paintNV();}}
    catch(_){}finally{asking=false}
   },timer=setInterval(look,1200),early=setTimeout(look,350);
   try{
    await nv.releasing;if(!mine())return;
    const data=await nvPost('ai-point',Object.assign(nvAuth(),{samples:nv.points.map(nvSample),label:nv.choice?.id??null,roi:0,smooth_mm:nv.usedSmooth}),ctrl.signal);
    if(mine())nvGot(data);
   }catch(err){if(mine()&&err.name!=='AbortError')nvLost(err);}
   finally{clearInterval(timer);clearTimeout(early);}
  }
  function nvGot(data,ago=0){
    nvDevice(data.device);
    if(data.identified){nv.choice=nv.labels.find(l=>l.id===data.identified.id)||data.identified;nv.stage=null;nv.blocks=0;paintNV();nvAsk();return;}
    nv.request=null;Object.assign(nv,{phase:'ready',end:nvNow()-nv.t0-ago,blocks:data.blocks||0,truncated:!!data.truncated,volume:data.volume_ml??null,device:data.device||'',usedSmooth:data.smooth_mm||nv.usedSmooth,token:data.preview_id,revision:E.session.revision});
    nvSay(nv.volume!=null?nt('n_pronta',{n:nvName(nv.choice),t:nvClock(nv.end),v:nvML(nv.volume)}):nvName(nv.choice)+', '+nt('p_pronta'));
    if(nv.open){nvShow(nv.token);showPlanes();}paintNV();
  }
  function nvLost(err){
    nv.request=null;const why=nvReason(err.code,nv.choice?'':'auto'),more=nv.points.length>1;
    // O ponto recusado sai da lista, e tentar de novo refaz o contorno de antes dele.
    if(['NV_POINT','NV_UNKNOWN'].includes(err.code)&&!more)setNV({choice:nv.choice,note:why});
    else Object.assign(nv,{phase:'failed',end:nvNow()-nv.t0,error:why,token:null,points:more&&['NV_POINT','NV_UNKNOWN'].includes(err.code)?nv.points.slice(0,-1):nv.points});
    nvSay(nvName(nv.choice)+', '+why);paintNV();
  }
  // O clique que atravessou uma recarga: a resposta não chega mais a esta página, e o servidor diz em que pé ela está.
  async function nvFollow(){
   const seq=++nv.serial,ctrl=new AbortController(),mine=()=>seq===nv.serial&&!E.closed;nv.request=ctrl;
   ctrl.signal.addEventListener('abort',()=>{nv.releasing=call('nv-release',nvAuth()).catch(()=>{});});
   for(let lost=0;mine();){
    let c=null;
    try{const r=await queueCall('nv-queue-state',{click:true});if(!mine())return;c=r.click;if(r.manual){nv.stage=r.manual.stage||null;nv.blocks=r.manual.blocks||0;}}catch(_){if(!mine())return;}
    if(c?.state==='done'){if(c.error_code)nvLost({code:c.error_code});else nvGot(c.data,c.ago);return;}
    lost=c?0:lost+1;if(lost>=5){nvLost({code:'NV_ERROR'});return;}
    paintNV();await new Promise(r=>setTimeout(r,1000));
   }
  }
  const NV_CARD=['state','job','error','preview','seconds','volume','truncated','smooth_mm','device','end','roi'];
  const nvOnly=(o,keys)=>Object.fromEntries(keys.map(k=>[k,o[k]??null]));
  function nvPack(){
   if(nv.phase==='notice')return null;const thin=s=>s?nvSample(s):null;
   return Object.assign(nvOnly(nv,['phase','end','truncated','volume','device','usedSmooth','token','revision','exclude','error','fast','cur']),{
    open:nv.open||nv.parked,choice:nv.choice?.id??null,points:nv.points.map(thin),spent:nv.t0?nvNow()-nv.t0:0,
    inCase:nv.inCase.map(c=>({id:c.item.id,volume:c.volume,seconds:c.seconds,sample:thin(c.sample)})),
    tpl:nv.tpl&&{name:nv.tpl.name,cards:nvCards().map(c=>Object.assign(nvOnly(c,NV_CARD),{id:c.item.id,sample:thin(c.sample)}))}});
  }
  async function nvRestore(o,away){
   if(!o||nv.phase==='notice'||!nv.labels.length)return;
   const item=id=>nv.labels.find(l=>l.id===id)||null;let n=0;
   const take=s=>{if(!s)return null;const p=E.planes[s.plane],w=E.session.window||{};let img=p.img;
    if(E.vol)img=window.RadaiEditorVolume.render(E.vol,s.plane,s.index,p.center??w.center,p.width??w.width,document.createElement('canvas'));
    const q=nvTake(s.plane,[s.x,s.y],s.label,s.index,img);q.born+=++n/1000;return q;};
   nv.inCase=o.inCase.filter(c=>item(c.id)).map(c=>({item:item(c.id),volume:c.volume,seconds:c.seconds,sample:take(c.sample)}));
   if(o.tpl){
    const cards=o.tpl.cards.filter(c=>item(c.id)).map(c=>Object.assign({blocks:0,stage:null,t0:0,k:String(++nv.keys)},nvOnly(c,NV_CARD),{item:item(c.id),sample:take(c.sample)}));
    Object.assign(nv,{tpl:{name:o.tpl.name,cards},fast:o.fast,cur:cards.length===o.tpl.cards.length?o.cur:-1});
    let r={jobs:[]};try{r=await queueCall('nv-queue-state',{});}catch(_){}if(E.closed||nv.tpl?.cards!==cards)return;
    const loose=r.jobs.filter(j=>!cards.some(c=>c.job===j.job));
    for(const c of cards){
     // O pedido que saiu junto com a recarga entrou na fila sem que a página soubesse o número dele.
     if(c.state==='queued'&&!c.job){const i=loose.findIndex(j=>j.label===c.item.id);if(i<0)c.state='todo';else c.job=loose.splice(i,1)[0].job;}
     const there=r.jobs.some(j=>j.job===c.job);
     if(c.state==='applying')c.state=there?'ready':'done';
     if(c.state==='ready'&&!there)c.state='todo';
     if(['queued','running','ready'].includes(c.state))nv.jobs.set(c.job,c);
    }
    syncQueue(r,new Set(nv.jobs.keys()));
   }else if(o.phase!=='idle'&&!(o.phase==='ready'&&o.revision!==E.session.revision)){
    setNV(Object.assign(nvOnly(o,['phase','end','volume','token','revision']),{choice:item(o.choice),points:o.points.map(take),truncated:!!o.truncated,exclude:!!o.exclude,error:o.error||'',t0:nvNow()-o.spent-away}));
    nv.device=o.device||'';nv.usedSmooth=o.usedSmooth;if(nv.phase==='run')nvFollow();
   }else nv.choice=item(o.choice);
   if(o.open)toggleNV(true);else paintNV();
  }
  function previewDrawn(token,layer,plane){
   if(!nv.active||!token||E.preview!==token||E.closed||E.suspended||nv.request||nv.applying)return;
   if((layer.polygons?.length||layer.points?.length)&&E.planes[plane].canvas.clientWidth){
    const s=nvTarget()?.sample;if(s&&s.plane===plane&&s.index===E.planes[plane].index&&s.lens&&s.lens.token!==token){s.lens.token=token;s.lens.polygons=layer.polygons||[];nvLens();}
    if(nv.shown!==token){nv.shown=token;nvEmerge();paintNV();}
   }
  }
  function previewFailed(token){
   if(!token||token!==E.preview||!nv.active||E.closed||E.suspended)return;
   if(nv.shown!==token)status(t('failed'),true);
  }
  async function applyNV(){
   const c=nv.review;
   if(!nv.open||nv.applying||E.busy||hasDrag()||!E.preview||nv.shown!==E.preview||(nv.tpl?!c||c.state!=='ready':nv.phase!=='ready'))return;
   const done=c?{item:c.item,volume:c.volume,seconds:c.seconds,sample:c.sample}:{item:nv.choice,volume:nv.volume,seconds:nv.end,sample:nv.points[0]};
   nv.applying=true;if(c)c.state='applying';paintNV();let next=null;
   try{
    const before=new Set((E.session.rois||[]).map(r=>r.id)),r=await mutate('nv-apply',{preview_id:E.preview});if(E.closed)return;
    if(!r){if(c){c.state='failed';c.error=nt('e_geral');queueCall('nv-queue-cancel',{jobs:[c.job]}).catch(()=>{});nv.jobs.delete(c.job);}else Object.assign(nv,{phase:'failed',error:nt('e_geral'),token:null});E.preview=null;nv.review=null;return;}
    const added=(r.rois||[]).find(i=>!before.has(i.id));if(added){E.roi=added.id;E.visible.add(added.id);}
    if(c){c.state='done';c.roi=added?.id??null;nv.jobs.delete(c.job);next=nextReady(c);nv.review=null;}else setNV({});
    E.preview=null;nv.shown=null;setTab(false);consume(r);nvKeep(done);
    status(nt('n_caso',{n:nvName(done.item),v:nvML(done.volume??0),t:nvClock(done.seconds||0)}).replace(done.volume==null?/ · [^·]*mL\u2069/:/$^/,''));
    if(added)rois.querySelector('[data-roi="'+added.id+'"]')?.scrollIntoView({block:'nearest'});
   }finally{nv.applying=false;if(!E.closed){if(next)pickCard(next);paintNV();showPlanes();nvFocus();}}
  }

  /* o ponto clicado, nos três planos: coordenada contínua do volume mostrado, [corte, linha, coluna] */
  function nvVoxel(s){const p=E.planes[s.plane],k=s.index+.5,u=s.x*p.w,v=s.y*p.h;return s.plane==='axial'?[k,v,u]:s.plane==='coronal'?[p.h-v,k,u]:[p.h-v,u,k]}
  function nvPlace(a,q){const p=E.planes[a];return a==='axial'?{u:q[2]/p.w,v:q[1]/p.h,off:Math.abs(p.index+.5-q[0])}:a==='coronal'?{u:q[2]/p.w,v:1-q[0]/p.h,off:Math.abs(p.index+.5-q[1])}:{u:q[1]/p.w,v:1-q[0]/p.h,off:Math.abs(p.index+.5-q[2])}}
  function nvGo(s,except){
   if(!s||E.busy)return;const q=s.voxel;E.measure=null;const moved=[];
   for(const [a,i] of [['axial',0],['coronal',1],['sagittal',2]]){const p=E.planes[a];if(a===except||!p.n)continue;p.index=Math.max(0,Math.min(p.n-1,Math.floor(q[i])));moved.push(a);loadPlane(a);}
   panToCrossing(moved.filter(a=>E.planes[a].zoom>1));Object.keys(E.planes).forEach(draw);
  }
  function nvTake(a,f,label,index=E.planes[a].index,img=E.planes[a].img){
   const p=E.planes[a],s={plane:a,index,x:f[0],y:f[1],label,born:nvNow()};s.voxel=nvVoxel(s);
   // Recorte de 120 mm congelado no clique, da imagem que já está na tela.
   try{const w=120/p.sx,h=100/p.sy,c=document.createElement('canvas');c.width=360;c.height=300;const g=c.getContext('2d'),kx=(img.naturalWidth||img.width)/p.w,ky=(img.naturalHeight||img.height)/p.h;
    g.imageSmoothingQuality='high';g.fillStyle='#000';g.fillRect(0,0,360,300);g.drawImage(img,(f[0]*p.w-w/2)*kx,(f[1]*p.h-h/2)*ky,w*kx,h*ky,0,0,360,300);
    s.lens={image:c,polygons:null,token:null,w,h,pw:p.w,ph:p.h};}catch(_){s.lens=null}
   return s;
  }
  const nvTarget=()=>nv.tpl?(nv.review?{item:nv.review.item,sample:nv.review.sample}:null):['run','ready','failed'].includes(nv.phase)&&nv.points.length?{item:nv.choice,sample:nv.points[0]}:null;
  function nvLens(){
   const b=nvAt('.ck-lente',nvBar),a=nvTarget();if(!b||!a?.sample?.lens)return;b.hidden=false;const W=b.clientWidth,H=b.clientHeight;if(H<64){b.hidden=true;return}
   const l=a.sample.lens,[c1,c2]=b.querySelectorAll('canvas'),ratio=Math.min(2,devicePixelRatio||1),k=W/360;
   for(const c of [c1,c2]){c.width=W*ratio;c.height=H*ratio;}
   const g=c1.getContext('2d');g.scale(ratio,ratio);g.imageSmoothingQuality='high';g.drawImage(l.image,0,(H-300*k)/2,360*k,300*k);
   if(!l.polygons||l.token!==E.preview||!E.preview)return;
   const o=c2.getContext('2d');o.scale(ratio,ratio);const sx=W/l.w,sy=300*k/l.h,X=u=>W/2+(u-a.sample.x)*l.pw*sx,Y=v=>H/2+(v-a.sample.y)*l.ph*sy;
   o.beginPath();for(const poly of l.polygons){poly.forEach((q,i)=>i?o.lineTo(X(q[0]),Y(q[1])):o.moveTo(X(q[0]),Y(q[1])));o.closePath();}
   o.fillStyle=o.strokeStyle='rgb('+nvColor(a.item)+')';o.globalAlpha=.2;o.fill('evenodd');o.globalAlpha=1;o.lineWidth=2;o.lineJoin='round';o.stroke();
  }
  function nvMarks(){
   if(nv.tpl){const r=nv.review;return nvCards().filter(c=>c.sample&&(r?c===r:['queued','running'].includes(c.state)||(nv.open&&c.state==='failed'))).map(c=>({k:'f'+c.k+c.sample.born,item:c.item,s:c.sample,e:c.state==='running'?'run':c.state==='ready'||c.state==='applying'?'ready':c.state,key:c.k}))}
   if(!nv.open&&nv.phase!=='run')return [];
   return nv.points.map((s,i)=>({k:'u'+s.born,item:nv.choice,s,e:!s.label?'fora':nv.phase==='run'?(i===nv.points.length-1?'run':'ready'):nv.phase==='ready'?'ready':nv.phase==='failed'?'failed':'todo',key:'S'}))
  }
  function nvNext(){if(!nv.open||nvCamera()||nv.review||nv.phase==='notice')return '';if(nv.tpl)return nvCards()[nv.cur]?nvName(nvCards()[nv.cur].item):'';if(nv.phase==='ready'&&nv.exclude)return nt('excluir');return nv.phase==='idle'&&nv.choice?nvName(nv.choice):''}
  // Camada por cima de cada plano. Nada nela recebe clique.
  function nvSpots(){
   for(const a in E.planes){const p=E.planes[a];if(p.spots)continue;const box=p.spots=node('div','ck-sinais'),tag=node('div','ck-seta');tag.hidden=true;box.append(node('div','ck-pontos'),Object.assign(node('div','ck-legenda-img'),{dir:'auto',hidden:true}),tag);p.canvas.after(box);
    p.canvas.addEventListener('pointermove',e=>{const s=nvNext(),r=p.canvas.getBoundingClientRect();tag.hidden=!s;if(s){tag.textContent=s;tag.style.left=e.clientX-r.left+'px';tag.style.top=e.clientY-r.top+'px';}});
    p.canvas.addEventListener('pointerleave',()=>{tag.hidden=true});}
  }
  function nvSignals(a){
   const p=E.planes[a],box=p.spots;if(!box)return;const list=nvMarks(),host=box.firstChild,caption=box.children[1];
   if(!list.length&&!host.children.length&&caption.hidden)return;
   const m=matrix(p);if(!m)return;Object.assign(box.style,{left:p.canvas.offsetLeft+'px',top:p.canvas.offsetTop+'px',width:m.width+'px',height:m.height+'px'});
   const seen=list.map(x=>Object.assign(x,nvPlace(a,x.s.voxel))).filter(x=>x.off<=.5001);
   for(const e of [...host.children])if(!seen.some(x=>x.k===e.dataset.k))e.remove();
   for(const x of seen){
    let e=[...host.children].find(q=>q.dataset.k===x.k);
    if(!e){e=node('div','ck-sinal');e.dataset.k=x.k;e.innerHTML=nvArc('run',null,'<circle class="ck-miolo" cx="7" cy="7" r=".9"/><path class="ck-traco" d="M4.4 7h5.2"/>')+'<span><i></i><b></b></span>';host.append(e);e._born=x.s.born;}
    e.style.left=m.x+x.u*p.w*m.sx+'px';e.style.top=m.y+x.v*p.h*m.sy+'px';e.dataset.e=x.e;e.style.opacity=x.e==='failed'?.6:1;
    nvAt('.ck-arco',e).dataset.e=['fora','failed'].includes(x.e)?'todo':x.e;
    const label=nvAt('span',e),id=String(x.item?.id);
    if(e._id!==id){e.style.setProperty('--cor',x.item?'rgb('+nvColor(x.item)+')':'#fff');nvAt('i',label).textContent=nvName(x.item);if(e._id!==undefined)e._born=nvNow();e._id=id;}
    label.hidden=a!==E.active||!['run','queued'].includes(x.e);
    const b=nvAt('b',label);if(x.e==='run')b.dataset.t=x.key;else{delete b.dataset.t;b.textContent='';}
   }
   const who=a!==E.active||nv.review?null:nv.tpl?nvRunning():nv.phase==='run'?nv:null;caption.hidden=!who;
   if(who){const far=!seen.some(x=>x.e==='run'),h='<b>'+nvEsc(nvName(who.item||who.choice))+'</b> · '+nvEsc(nt(nvStep(who)))+(far?' · <span data-t="'+(who.k||'S')+'"></span>':'');if(caption._h!==h)caption.innerHTML=caption._h=h;}
   nvTick();
  }

  /* o que o visor diz */
  const nvSpent=o=>o===nv?(nv.end!=null?nv.end:nv.t0?nvNow()-nv.t0:0):o.state==='running'?(o.t0?nvNow()-o.t0:0):o.seconds??o.end??0;
  function nvStep(o){
   const item=o===nv?nv.choice:o.item;if(o.stage==='opening')return 'p_abrindo';
   if(!item)return 'p_identificando';if(o.stage==='preparing')return 'p_preparando';
   return o.stage==='drawing'||o.blocks>1?'p_desenhando':'p_procurando';
  }
  const nvTitleOf=()=>nv.tpl.name;
  function nvView(){
   const r={item:nv.choice,mark:'todo',step:'',tone:'',form:'',time:null,value:null,side:'',block:0,skip:false};
   const made=(o,item)=>{const s=nvSpent(o);return Object.assign(r,{item,mark:'ready',form:o.volume==null?'tempo':'valor',time:o.volume==null?o:null,value:o.volume,step:o.truncated?'p_bordas':'p_pronta',tone:o.truncated?'aviso':'ok',side:o.volume==null?'':nvEsc(nt('levou'))+'<b><bdi>'+nvClock(s)+'</bdi></b>'})};
   if(nv.phase==='notice')return Object.assign(r,{name:nt('abrir'),mark:null,step:{NV_CT:'p_serie',NV_TERMS:'p_termos'}[nv.error]||'p_ausente'});
   if(nv.tpl){
    if(nv.review)return made(nv.review,nv.review.item);
    if(nvCamera()){const run=nvRunning(),ready=nvReadyCards()[0];if(run)return Object.assign(r,{item:run.item,mark:'run',step:nvStep(run),form:'tempo',time:run,block:run.blocks});if(ready)return made(ready,ready.item);}
    const cards=nvCards(),run=nvRunning(),n=cards.filter(c=>c.state==='running').length,c=nv.fast?cards[nv.cur]:null,armed=!nv.fast&&firstOpen()>=0;
    if(c)Object.assign(r,{item:c.item,step:'p_agora',tone:'acao',skip:true,form:'fila'});
    else Object.assign(r,{item:null,name:nvTitleOf(),mark:null,step:armed?'p_comecar':nvWorking()?'p_andamento':nvReadyCards().length?'p_revisar':'p_fim',form:run?'fila':''});
    if(run)Object.assign(r,{time:run,block:run.blocks,side:'<b>'+nvArc('run',nvColor(run.item))+'<span>'+nvEsc(nvName(run.item))+(n>1?' <em>+'+nvDigits(n-1)+'</em>':'')+'</span></b><small>'+nvEsc(run.blocks>1?nt('bloco',{a:run.blocks})+' '+nt('ate',{b:8}):nt(nvStep(run)))+'</small>'});
    else if(r.form)r.side='<small>'+nvEsc(nt('ninguem'))+'</small>';
    return r;
   }
   if(nv.phase==='run')return Object.assign(r,{mark:'run',step:nvStep(nv),form:'tempo',time:nv,block:nv.blocks,side:nv.blocks>1?'<b>'+nvEsc(nt('bloco',{a:nv.blocks}))+'</b>'+nvEsc(nt('ate',{b:8})):''});
   if(nv.phase==='ready'){made(nv,nv.choice);if(nv.exclude)Object.assign(r,{step:'p_fundo',tone:'acao'});return r}
   if(nv.phase==='failed')return Object.assign(r,{mark:'failed',step:'p_falhou',tone:'perigo',form:'tempo',time:nv,side:nv.blocks>1?nvEsc(nt('parou',{a:nv.blocks})):''});
   return Object.assign(r,{step:nv.choice?'p_clique':'p_auto',tone:'acao'});
  }

  /* corpo */
  const nvKey=(k,f,cls='',kbd='',fala='')=>'<button type="button" class="ck-tecla '+cls+'" data-f="'+f+'" data-fk="'+f+'"'+(fala?' data-fala="'+fala+'"':'')+(f==='apply'&&(!E.preview||nv.shown!==E.preview)?' disabled':'')+'>'+nvEsc(k)+(kbd?'<kbd>'+kbd+'</kbd>':'')+'</button>';
  const nvPlain=s=>s.toLocaleLowerCase(nvLang()).normalize('NFD').replace(/\p{M}/gu,'');
  // Começo de palavra: «rim» não traz «primário». Escrita sem espaço, ou com artigo colado, casa em qualquer ponto.
  const nvMatch=(x,b)=>/^(ar|ja|zh|ko|bn)/.test(nvLang())?nvPlain(x).includes(b):b.split(/\s+/).every(p=>nvPlain(x).split(/[^\p{L}\p{N}]+/u).some(w=>w.startsWith(p)));
  const nvMade=(v,s)=>(v==null?'':'<bdi>'+nvML(v)+'</bdi> · ')+'<bdi>'+nvClock(s||0)+'</bdi>';
  const nvHead=(k)=>'<h4>'+nvEsc(nt(k))+'</h4>';
  function nvList(){const b=nvPlain(nv.search.trim());let h='',n=0;
   const row=(i,name)=>{const on=!nv.tpl&&(nv.choice?.id??null)===(i?.id??null),id=i?i.id:'';return '<div class="ck-item" data-sel="'+on+'"><button type="button" data-f="choose" data-id="'+id+'" data-fk="e'+id+'"'+(on?' aria-current="true"':'')+'><i class="ck-ponto" style="--cor:'+(i?'rgb('+nvColor(i)+')':'transparent;box-shadow:inset 0 0 0 1.5px var(--text-dim)')+'"></i><span>'+nvEsc(name)+'</span></button>'+(i?'<button type="button" class="ck-por" data-f="queue" data-id="'+id+'" data-fk="p'+id+'" aria-label="'+nvEsc(nt('por',{n:name}))+'" title="'+nvEsc(nt('por',{n:name}))+'">'+NV_ICON.more+'</button>':'')+'</div>'};
   if(!b){h+=row(null,nt('auto'));if(nv.inCase.length)h+=nvHead('neste_caso')+nv.inCase.map((c,i)=>[c,i]).slice(-3).reverse().map(([c,i])=>'<button type="button" class="ck-carta" data-f="revisit" data-i="'+i+'" data-fk="v'+i+'" data-e="done">'+nvArc('done',nvColor(c.item))+'<span class="ck-n">'+nvEsc(nvName(c.item))+'</span><span class="ck-s">'+nvMade(c.volume,c.seconds)+'</span></button>').join('');}
   for(const g of ['anatomy','chest','bones','findings']){const l=nv.labels.filter(i=>i.group===g&&(!b||nvMatch(i.name,b))).sort((x,y)=>x.name.localeCompare(y.name,nvLang(),{numeric:true}));if(l.length){n+=l.length;h+=nvHead('g_'+g)+l.map(i=>row(i,i.name)).join('');}}
   return n?h:h+'<p style="padding:10px 8px">'+nvEsc(nt('nada'))+'</p>'}
  function nvChoose(){const L=nv.tab==='listas';return '<div class="ck-pagina ck-escolha">'+(nv.note?'<p class="ck-aviso" role="alert" style="margin-inline:var(--m)">'+nvEsc(nv.note)+'</p>':'')+
   (nv.templates.length?'<div class="ck-par" role="tablist"><button type="button" role="tab" aria-selected="'+!L+'" data-f="tab" data-v="est" data-fk="aba1">'+nvEsc(nt('estruturas'))+'</button><button type="button" role="tab" aria-selected="'+L+'" data-f="tab" data-v="listas" data-fk="aba2">'+nvEsc(nt('listas'))+'</button></div>':'')+
   (L?'<div class="ck-rol" data-rol="listas">'+[['click','o_click'],['padrao','o_padrao'],['proprio','o_proprio']].map(([o,k])=>{const l=nv.templates.filter(p=>p.origin===o);return l.length?nvHead(k)+l.map(p=>'<button type="button" class="ck-linha-lista" data-f="template" data-id="'+nvEsc(p.id)+'" data-fk="l'+nvEsc(p.id)+'"><span>'+nvEsc(tplName(p))+'</span><em>'+nvDigits(p.labels.length)+'</em></button>').join(''):''}).join('')+'</div>'
    :'<label class="ck-busca">'+NV_ICON.lens+'<input type="search" data-fk="busca" placeholder="'+nvEsc(nt('buscar'))+'" aria-label="'+nvEsc(nt('buscar'))+'" value="'+nvEsc(nv.search)+'"></label><div class="ck-rol" data-rol="est">'+nvList()+'</div>')+
   (nv.tpl?'<div class="ck-fila-pe" style="margin:0 6px"><button type="button" data-f="sheet" data-v="mais" data-fk="fim">'+nvEsc(nt('concluir'))+'</button></div>':'')+'</div>'}
  const nvSheet=(o,mm)=>'<p class="ck-fraco">'+nvEsc(nt('ficha',{m:nvMM(mm||1),a:o.blocks||1,d:nt(/^(cuda|gpu)/.test(o.device||'')?'placa':'cpu')}))+'</p>';
  const nvLensHTML=()=>nvTarget()?.sample?.lens?'<button type="button" class="ck-lente" data-f="lens" data-fk="lente" aria-label="'+nvEsc(nt('lente'))+'" title="'+nvEsc(nt('lente'))+'"><canvas></canvas><canvas></canvas>'+nvArc('todo',null,'<circle class="ck-miolo" cx="7" cy="7" r=".9"/>')+'</button>':'';
  function nvBody(){
   if(nv.sheet==='ajuda')return '<div class="ck-pagina"><p class="ck-forte">'+nvEsc(nt('a1'))+'</p><dl class="ck-atalhos"><dt>Enter</dt><dd>'+nvEsc(nt('k_enter'))+'</dd><dt>Esc</dt><dd>'+nvEsc(nt('k_esc'))+'</dd><dt>Alt + '+nvEsc(nt('clique'))+'</dt><dd>'+nvEsc(nt('k_alt'))+'</dd><dt>/</dt><dd>'+nvEsc(nt('k_barra'))+'</dd></dl><p>'+nvEsc(nt('a2'))+'</p><p>'+nvEsc(nt('a4'))+'</p><p>'+nvEsc(nt('a3'))+'</p></div>';
   if(nv.phase==='notice')return '<div class="ck-pagina"><p class="ck-forte">'+nvEsc(nvReason(nv.error))+'</p>'+(nv.error!=='NV_CT'?'<div class="ck-teclas">'+nvKey(nt('config'),'settings','ck-mestra')+'</div>':'')+'</div>';
   if(nv.tpl){
    if(nv.sheet==='mais')return nvChoose();
    const cards=nvCards(),run=nvRunning();
    if(nv.review){const c=nv.review,after=nextReady(c);return '<div class="ck-pagina">'+(c.truncated?'<p class="ck-aviso">'+nvEsc(nt('limite'))+'</p>':'')+'<div class="ck-teclas">'+nvKey(nt('adicionar'),'apply','ck-mestra','Enter','editor.adicionar')+nvKey(nt('voltar_fila'),'back','','Esc')+'</div>'+nvSheet(c,c.smooth_mm)+(after?'<p class="ck-fraco">'+nvEsc(nt('depois',{n:nvName(after.item)}))+'</p>':'')+(run?'<div class="ck-enquanto">'+nvArc('run',nvColor(run.item))+'<span>'+nvEsc(nvName(run.item))+'</span><span data-t="'+run.k+'">'+nvClock(nvSpent(run))+'</span></div>':'')+nvLensHTML()+'</div>'}
    const done=cards.filter(c=>c.state==='done').length,ready=nvReadyCards().length,open=firstOpen()>=0,again=nvRetriable().length,now=nv.fast?cards[nv.cur]:null;
    let h='<div class="ck-pagina ck-fila">'+(nv.note?'<p class="ck-aviso" role="alert">'+nvEsc(nv.note)+'</p>':'')+'<div class="ck-fila-topo">'+(now?'<strong>'+nvEsc(nvTitleOf())+'</strong>':'')+'<span>'+nvEsc(nt('no_caso',{a:done,b:cards.length}))+(now?' · '+nvEsc(nt('fast')):'')+'</span></div>';
    if(ready||again>1||(!nv.fast&&open))h+='<div class="ck-teclas">'+(!nv.fast&&open?nvKey(nt('fast'),'fast','ck-mestra'):'')+(ready?nvKey(nt('revisar_n',{a:ready}),'review'):'')+(again>1?nvKey(nt('tentar_n',{a:again}),'retryAll'):'')+'</div>';
    h+='<div class="ck-rol" data-rol="fila" role="list">'+cards.map((c,i)=>{const at=c===now,e=c.state==='running'?'run':c.state,name=nvName(c.item),retry=c.state==='failed'&&c.sample,word=at?nt('s_agora'):nt(c.state==='ready'&&c.truncated?'s_limite':'s_'+c.state);
     return '<div role="listitem" class="ck-cartao"><button type="button" class="ck-carta" data-f="card" data-i="'+i+'" data-fk="c'+c.k+'" data-e="'+e+'" data-limite="'+c.truncated+'"'+(at?' aria-current="step"':'')+' aria-label="'+nvEsc(name+', '+word)+'">'+nvArc(e==='applying'?'run':e,e==='skipped'?null:nvColor(c.item))+'<span class="ck-n">'+nvEsc(name)+'</span>'+(retry?'':'<span class="ck-s"'+(e==='run'?' data-t="'+c.k+'">'+nvClock(nvSpent(c)):'>'+(e==='done'?nvMade(c.volume,c.seconds):nvEsc(word)))+'</span>')+'</button>'+(retry?'<button type="button" class="ck-de-novo" data-f="retryOne" data-i="'+i+'" data-fk="t'+c.k+'" aria-label="'+nvEsc(nt('tentar')+': '+name)+'">'+nvEsc(nt('tentar'))+'</button>':'')+(c.error&&c.state==='failed'?'<p class="ck-por-que">'+nvEsc(c.error)+'</p>':'')+'</div>'}).join('')+'</div>';
    return h+'<div class="ck-fila-pe"><button type="button" data-f="sheet" data-v="mais" data-fk="mais">'+nvEsc(nt('mais'))+'</button><button type="button" data-f="clear" data-fk="limpar">'+nvEsc(nt('limpar'))+'</button></div></div>';
   }
   if(nv.phase==='run')return '<div class="ck-pagina">'+(nv.note?'<p class="ck-aviso" role="alert">'+nvEsc(nv.note)+'</p>':'')+(nv.stage==='opening'?'<p class="ck-forte">'+nvEsc(nt('frio'))+'</p>':'')+'<p>'+nvEsc(nt('espera'))+'</p><div class="ck-teclas">'+nvKey(nt('cancelar'),'cancel','','Esc')+'</div>'+(nvPlaced()?'':'<p class="ck-fraco">'+nvEsc(nt('demora'))+'</p>')+nvLensHTML()+'</div>';
   if(nv.phase==='failed')return '<div class="ck-pagina"><p class="ck-forte" role="alert">'+nvEsc(nv.error)+'</p><div class="ck-teclas">'+nvKey(nt('tentar'),'retry','ck-mestra')+nvKey(nt('cancelar'),'cancel','','Esc')+'</div><p class="ck-fraco">'+nvEsc(nt('outro_ponto'))+'</p>'+nvLensHTML()+'</div>';
   if(nv.phase==='ready'){const sum=nvSum(nv.choice);return '<div class="ck-pagina">'+(nv.note?'<p class="ck-aviso" role="alert">'+nvEsc(nv.note)+'</p>':'')+(nv.truncated?'<p class="ck-aviso">'+nvEsc(nt('limite'))+'</p>':'')+'<div class="ck-teclas">'+nvKey(nt('adicionar'),'apply','ck-mestra','Enter','editor.adicionar')+nvKey(nt('cancelar_previa'),'cancel','','Esc')+'</div><div class="ck-titulo" id="rce-ck-prox">'+nvEsc(nt('proximo'))+'</div><div class="ck-par" role="radiogroup" aria-labelledby="rce-ck-prox"><button type="button" role="radio" aria-checked="'+!nv.exclude+'" data-f="sign" data-v="1" data-fk="inc">'+nvEsc(nt('incluir'))+'</button><button type="button" role="radio" class="ck-fora" aria-checked="'+nv.exclude+'" data-f="sign" data-v="0" data-fk="exc" data-fala="editor.excluir"'+(sum?' disabled':'')+'>'+nvEsc(nt('excluir'))+'</button></div>'+(sum||!nv.truncated?'<p class="ck-fraco">'+nvEsc(nt(sum?'e_soma':'alt'))+'</p>':'')+nvSheet(nv,nv.usedSmooth)+nvLensHTML()+'</div>'}
   return nvChoose()}

  /* montar e atualizar */
  function paintNV(){
   const camera=nvCamera(),run=nv.tpl?nvRunning():nv.phase==='run'?nv:null,ready=nv.open?null:nv.tpl?nvReadyCards()[0]:nv.phase==='ready'?nv:null,who=run||ready;
   nvBar.hidden=!nv.open&&!(camera&&nvWaiting());nvBar.dataset.curto=String(camera);
   const face=(who?nvArc(run?'run':'ready',nvColor(who.item||who.choice)):'')+'<span>Click AI</span>'+(run&&!nv.open?' <span data-t="'+(run.k||'S')+'">'+nvClock(nvSpent(run))+'</span>':'');if(nvToggle._h!==face.replace(NV_TIME,'')){nvToggle._h=face.replace(NV_TIME,'');nvToggle.innerHTML=face;}
   const v=nvView(),box=nvAt('.ck-nome',nvBar),name=v.name??nvName(v.item),color=nvColor(v.item);
   if(box.dataset.k!==name+v.mark){const a=nvAt('.ck-arco',box);if(a&&box.dataset.n===name&&v.mark&&v.mark!=='failed'&&!nvAt('path',a))a.dataset.e=v.mark;else box.innerHTML=(v.mark?nvArc(v.mark,color):'')+'<span title="'+nvEsc(name)+'">'+nvEsc(name)+'</span>';box.dataset.k=name+v.mark;box.dataset.n=name;}
   const step=nvAt('.ck-passo',nvBar),key=v.step+v.skip;if(step.dataset.k!==key){step.dataset.k=key;step.innerHTML='<span>'+nvEsc(nt(v.step))+'</span>'+(v.skip?'<button type="button" class="ck-pular" data-f="skip" data-fk="pular">'+nvEsc(nt('pular'))+'<kbd>Esc</kbd></button>':'');}step.dataset.tom=v.tone;
   nvAt('.ck-leitura',nvBar).dataset.forma=v.form;const T=nvAt('.ck-tempo',nvBar);T._o=v.time;T.hidden=!v.time;T.setAttribute('aria-label',nt('decorrido'));nvAt('.ck-valor',nvBar).innerHTML=v.value==null?'':'<bdi>'+nvML(v.value).replace('\u00a0mL','<small>\u00a0mL</small>')+'</bdi>';
   const side=nvAt('.ck-lado',nvBar);if(side._h!==v.side){side._h=v.side;side.innerHTML=v.side;}
   const rule=nvAt('.ck-regua',nvBar),on=v.block>1;rule.dataset.ligada=on;if(on)rule.setAttribute('aria-label',nt('bloco',{a:v.block})+' '+nt('ate',{b:8}));else rule.removeAttribute('aria-label');[...rule.children].forEach((i,k)=>{i.className=on?(k<v.block-1?'ck-lido':k===v.block-1?'ck-agora':''):''});
   const html=camera?'':nvBody(),plain=html.replace(NV_TIME,'');if(nvBar._h!==plain){nvBar._h=plain;nvSwap(html);}
   const out=nvAt('.ck-pe output',nvBar);out.innerHTML=nvNum(nv.smooth)+' <small>mm</small>';out.setAttribute('aria-valuenow',nv.smooth);out.setAttribute('aria-valuetext',nvMM(nv.smooth));nvAt('[data-fk="s-"]',nvBar).disabled=nv.smooth<=.5;nvAt('[data-fk="s+"]',nvBar).disabled=nv.smooth>=10;nvAt('.ck-aj',nvBar).setAttribute('aria-expanded',String(nv.sheet==='ajuda'));
   for(const a in E.planes){const tag=E.planes[a].spots?.lastChild;if(tag&&!tag.hidden){tag.textContent=nvNext();tag.hidden=!tag.textContent;}nvSignals(a);}
   nvTick();nvLens();
  }
  function nvSwap(html){const b=nvAt('.ck-corpo',nvBar),had=b.contains(document.activeElement)?document.activeElement:null,f=had?.dataset?.fk,sel=had?.type==='search'?had.selectionStart:null,tops={};for(const r of b.querySelectorAll('[data-rol]'))tops[r.dataset.rol]=r.scrollTop;
   const kind=[!!nv.tpl,nv.phase,nv.sheet,nv.review?.k,nv.tab].join();b.dataset.nova=String(b._kind!==kind);b._kind=kind;b.innerHTML=html;nvRove(b);
   for(const r of b.querySelectorAll('[data-rol]')){if(tops[r.dataset.rol]!=null)r.scrollTop=tops[r.dataset.rol];else{const a=r.querySelector('[data-sel=true]');if(a)r.scrollTop=a.offsetTop-r.offsetTop-86;}
    const at=r.querySelector('[aria-current=step]');if(at&&nv.lastCur!==nv.cur){nv.lastCur=nv.cur;const y=at.getBoundingClientRect().top-r.getBoundingClientRect().top;if(y<20||y>r.clientHeight-60)r.scrollTop+=y-r.clientHeight*.55;}}
   if(had){const e=f&&b.querySelector('[data-fk="'+CSS.escape(f)+'"]');if(e){e.focus({preventScroll:true});if(sel!=null&&e.type==='search')e.setSelectionRange(sel,sel);}else nvFocus();}}
  // A lista é uma parada só do Tab; as setas andam nela.
  function nvRove(b){for(const r of b.querySelectorAll('.ck-rol')){const l=[...r.querySelectorAll('button')],a=l.find(x=>x.closest('[data-sel=true]')||x.getAttribute('aria-current'))||l[0];l.forEach(x=>{x.tabIndex=x===a?0:-1});}}
  function nvArrows(e){const r=e.target.closest?.('.ck-rol'),search=e.target.matches?.('.ck-busca input');if(!r&&!search)return false;const R=r||nvAt('.ck-rol',nvBar),l=[...R.querySelectorAll('button')],main=l.filter(x=>!x.matches('.ck-por,.ck-de-novo')),row=e.target.parentElement;let n;
   if(search)n=e.key==='ArrowDown'?main[0]:null;else{const me=e.target.matches('.ck-por,.ck-de-novo')?row.querySelector('button'):e.target,i=main.indexOf(me);n={ArrowDown:main[i+1],ArrowUp:main[i-1]||nvAt('.ck-busca input',nvBar),Home:main[0],End:main.at(-1)}[e.key];if(/Arrow(Left|Right)/.test(e.key)&&row!==R)n=[...row.querySelectorAll('button')].find(x=>x!==e.target);}
   if(!n)return false;if(n.tagName==='BUTTON'){l.forEach(x=>{x.tabIndex=x===n?0:-1});const y=n.getBoundingClientRect(),z=R.getBoundingClientRect();if(y.top<z.top+30)R.scrollTop-=z.top+30-y.top;else if(y.bottom>z.bottom)R.scrollTop+=y.bottom-z.bottom+4;}n.focus({preventScroll:true});return true}
  function nvTick(){
   if(E.closed)return;const T=nvAt('.ck-tempo',nvBar);if(T._o){const s=nvClock(nvSpent(T._o));if(T.textContent!==s){T.textContent=s;T.dataset.longo=String(s.length>6);}}
   for(const e of d.querySelectorAll('[data-t]')){const k=e.dataset.t,o=k==='S'?nv:nvCards().find(c=>c.k===k);if(o){const s=nvClock(nvSpent(o));if(e.textContent!==s)e.textContent=s;}}
   for(const e of d.querySelectorAll('.ck-sinal')){const i=nvAt('i',e),old=String(nvNow()-e._born>4);if(i.dataset.some!==old)i.dataset.some=old;}
   if(nvWorking()&&!nv.tick)nv.tick=setTimeout(()=>{nv.tick=0;nvTick();},200);
  }
  function nvRetriable(){return nvCards().filter(c=>c.state==='failed'&&c.sample)}
  const nvDo={
   close:()=>toggleNV(false),settings:()=>{location.assign('/config#ps_atualizar')},
   choose(b){const item=nv.labels.find(l=>String(l.id)===b.dataset.id)||null;if(nv.tpl){if(item)appendLabels([item.id],nv.tpl.name);}else{chooseNV(item);}},
   queue:b=>appendLabels([Number(b.dataset.id)],nv.tpl?nv.tpl.name:nt('lista')),
   template(b){const tp=nv.templates.find(x=>x.id===b.dataset.id);if(tp){appendLabels(tp.labels,tplName(tp));nv.sheet=null;}},
   tab(b){nv.tab=b.dataset.v},sheet(b){nv.sheet=nv.sheet===b.dataset.v?null:b.dataset.v},smooth:b=>setNVSmooth(nv.smooth+Number(b.dataset.v)),
   sign(b){nv.exclude=b.dataset.v==='0';nv.note=''},cancel(){chooseNV(nv.choice);nvFocus();},retry:()=>nvStart(nv.points),apply:applyNV,
   lens(){const a=nvTarget();if(a){activate(a.sample.plane);nvGo(a.sample);nvFocus();}},revisit(b){nvGo(nv.inCase[Number(b.dataset.i)]?.sample);nvFocus();},
   back(){clearReview();nvFocus();},review:()=>pickCard(nvReadyCards()[0]),fast(){beginFast();nvFocus();},
   skip(){const c=nvCards()[nv.cur];if(!c||!nv.fast)return;c.state='skipped';advanceCard();nvFocus();},
   card(b){pickCard(nvCards()[Number(b.dataset.i)]);},retryOne(b){const c=nvCards()[Number(b.dataset.i)];if(c&&!E.busy&&!nv.applying)sendCard(c);},
   retryAll(){if(!nv.applying&&!E.busy)nvRetriable().forEach(sendCard);},clear(){if(nv.applying||E.busy)return;clearJobs();E.preview=null;showPlanes();}
  };
  nvBar.addEventListener('click',e=>{const b=e.target.closest('[data-f]');if(!b||b.disabled)return;if(b._held){b._held=false;return}nvDo[b.dataset.f](b);paintNV();});
  nvBar.addEventListener('input',e=>{if(e.target.dataset.fk!=='busca')return;nv.search=e.target.value;const r=nvAt('[data-rol=est]',nvBar);r.innerHTML=nvList();r.scrollTop=0;nvRove(nvBar);nvBar._h=null;});
  // Segurar − ou + repete.
  nvBar.addEventListener('pointerdown',e=>{const b=e.target.closest('.ck-pe [data-f=smooth]');if(b)nv.hold=setTimeout(function again(){if(!b.disabled){nvDo.smooth(b);b._held=true;nv.hold=setTimeout(again,90);}},420)});
  for(const x of ['pointerup','pointercancel','pointerleave'])nvBar.addEventListener(x,()=>clearTimeout(nv.hold));
  d.addEventListener('contextmenu',e=>{if(nv.active&&e.target.classList.contains('rce-canvas'))e.preventDefault()});
  d.addEventListener('keydown',e=>{
   if(!nv.open||floating)return;const mine=nvBar.contains(e.target),stop=()=>{e.preventDefault();e.stopImmediatePropagation();};
   if(mine&&e.target.dataset.fk==='faixa'){const v={ArrowUp:nv.smooth+.5,ArrowRight:nv.smooth+.5,ArrowDown:nv.smooth-.5,ArrowLeft:nv.smooth-.5,Home:.5,End:10}[e.key];if(v!=null){stop();setNVSmooth(v);return}}
   if(mine&&nvArrows(e)){stop();return}
   const typing=['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName)&&e.target.type!=='range';
   if(typing&&!(mine&&e.key==='Escape'))return;
   if(e.key==='/'&&!typing){const q=nvAt('.ck-busca input',nvBar);if(q){stop();q.focus();}return}
   if(e.key==='Escape'){stop();
    if(typing&&nv.search){e.target.value=nv.search='';e.target.dispatchEvent(new Event('input',{bubbles:true}));return}
    if(nv.sheet)nv.sheet=null;else if(nv.review)clearReview();else if(!nv.tpl&&['run','ready','failed'].includes(nv.phase))nvDo.cancel();else if(nv.tpl&&nv.fast&&nv.cur>=0)nvDo.skip();else toggleNV(false);paintNV();return}
   if(e.key==='Enter'&&e.target.tagName!=='BUTTON'&&E.preview){stop();if(!e.repeat&&nvNow()-nv.readyAt>.3)applyNV();return}
   if(['ArrowLeft','ArrowRight'].includes(e.key)&&e.target.matches?.('.ck-par button')){const o=e.target.nextElementSibling||e.target.previousElementSibling;if(o&&!o.disabled){stop();o.focus();o.click();}}
  },true);
  let nvWidth=0;new ResizeObserver(()=>{const w=nvBar.clientWidth+'x'+nvBar.clientHeight;if(w!==nvWidth){nvWidth=w;nvLens();}}).observe(nvBar);
"""
