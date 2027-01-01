(() => {
  'use strict';
  if (window.radaiGuiaAbrir) return;
  const tabKey = 'suite.guia.aba';
  const courseKey = 'suite.guia.passo';
  const read = key => { try { return sessionStorage.getItem(key); } catch { return null; } };
  function keep(key, value) {
    try { if (value === null) sessionStorage.removeItem(key); else sessionStorage.setItem(key, value); } catch {}
  }
  const aba = read(tabKey) || (globalThis.crypto?.randomUUID?.() || Date.now() + '-' + Math.random());
  keep(tabKey, aba);
  let catalog, panel, target, previousFocus, starting = false;
  let loading;
  function language() {
    try { return localStorage.getItem('radai_idioma') || document.documentElement.lang || ''; }
    catch { return document.documentElement.lang || ''; }
  }
  const phrase = t => window.radaiFrase?.(t) || t;
  /* As novidades da versão vêm antes da dica. A dica que não aparece agora continua guardada no servidor. */
  const newsDone = async () => await window.radaiNovidades?.vez() ?? true;
  /* Endereços diferentes abrem a mesma tela. Guia, falas e passos do guia inicial usam esta chave. */
  function screenOf(url) {
    const path = url.pathname.replace(/\/+$/,'') || '/', q = new URLSearchParams(url.search);
    if (path === '/suite') return '/';
    if (path === '/neuro' && ['anatomia','glioma','metastasis','meningioma'].includes(q.get('category'))) return '/neuro/anatomia';
    if (path === '/nidus/projecao') return '/neuro/nidus';
    if (path === '/ver') return '/contourlab/editor';
    if (path === '/recon3d/anatomia' && q.get('modo') === 'vascular') return '/recon3d/vascular';
    if (path === '/lung/4d') return '/contourlab/4d';
    return path;
  }
  function dataset() {
    if (!loading) {
      loading = fetch('/api/roteiro/interface?idioma=' + encodeURIComponent(language()), {cache:'no-store'})
        .then(r => { if (!r.ok) throw Error(r.status); return r.json(); })
        .then(data => (catalog = data)).catch(e => { loading = null; throw e; });
    }
    return loading;
  }
  async function request(acao, valor) {
    const r = await fetch('/api/roteiro', {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({acao, aba, valor, sessao:catalog?.sessao || speeches?.sessao}), cache:'no-store'});
    if (!r.ok) throw Error(r.status);
    return r.json();
  }
  function el(tag, text, cls) {
    const e = document.createElement(tag);
    if (text) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }
  function close() {
    if (target) target.classList.remove('rt-tour-target');
    target = null;
    if (panel) { panel.close(); panel.remove(); panel = null; }
    if (previousFocus?.isConnected) previousFocus.focus({preventScroll:true});
  }
  function frame(type, title, detail, cancel) {
    close();
    previousFocus = document.activeElement;
    panel = el('dialog', '', 'rt-tour');
    panel.dataset.type = type;
    panel.lang = catalog.idioma;
    panel.dir = catalog.idioma === 'ar' ? 'rtl' : 'ltr';
    panel.setAttribute('aria-labelledby','suiteTourTitle');
    const article = el('article'), top = el('div','','rt-top');
    top.append(el('span',type === 'tip' ? catalog.labels.tip : catalog.labels.guide));
    if (detail) top.append(el('span',detail));
    const heading = el('h2',title);
    heading.id = 'suiteTourTitle';
    if (type === 'tip') { top.removeChild(top.firstChild); if (!top.hasChildNodes()) top.hidden=true; }
    const actions = el('div','','rt-actions'), status = el('p');
    status.setAttribute('role','status');
    const portrait = el('img','','rt-portrait');
    portrait.alt = '';
    portrait.src = '/api/roteiro/avatar/' + (type === 'guide' ? 'boas-vindas' : 'dicas');
    portrait.addEventListener('error', () => portrait.hidden = true);
    const head = el('div','','rt-head');
    head.append(heading,portrait);
    article.append(top,head,status,actions);
    panel.append(article);
    panel.addEventListener('cancel', e => { e.preventDefault(); cancel(); });
    document.body.append(panel);
    return {article,actions,status,body(node){article.insertBefore(node,status);}};
  }
  function button(box, label, cls, act) {
    const b = el('button',label,cls);
    b.type = 'button';
    b.addEventListener('click',act);
    box.actions.append(b);
    return b;
  }
  function show(focus) {
    panel.showModal();
    focus?.focus({preventScroll:true});
  }
  function gotoStep(index, manual) {
    const p = catalog.passos[index];
    keep(courseKey, JSON.stringify({sessao:catalog.sessao, index, manual}));
    const hash = p.fragmento ? '#' + p.fragmento : '';
    if (screenOf(location) !== screenOf(new URL(p.rota,location.origin))) { location.assign(p.rota + hash); return; }
    if (hash && location.hash !== hash) location.hash = hash;
    const l = catalog.labels;
    let completing = false;
    const finish = async () => {
      if (completing) return;
      completing = true;
      try {
        const next = manual ? null : await request('concluir');
        keep(courseKey,null);
        close();
        if (next?.tipo === 'dica' && await newsDone()) tip(next);
      } catch { completing = false; box.status.textContent = l.savefail; }
    };
    const title = p.nome || l[p.titulo];
    const box = frame('guide',title,(index+1)+' / '+catalog.passos.length, finish);
    panel.dataset.step = String(index);
    box.body(el('p',p.dica ? catalog.tips[p.dica] : l[p.texto]));
    if (p.imagem) {
      const img = el('img');
      img.alt = title; img.src = p.imagem;
      img.addEventListener('error',() => {img.hidden=true;});
      box.body(img);
    }
    if (p.alvo) {
      target = document.querySelector(p.alvo);
      target?.classList.add('rt-tour-target');
    }
    button(box,l.skip,'rt-skip',finish);
    if (index) button(box,l.prev,'',() => gotoStep(index-1,manual));
    const last = index + 1 === catalog.passos.length;
    show(button(box,last ? l.done : l.next,'rt-next',last ? finish : () => gotoStep(index+1,manual)));
  }
  function syncPref(value) {
    const control=document.getElementById('suiteTipsEnabled');
    if (control) control.checked=value;
  }
  function tip(info) {
    const l=catalog.labels, box=frame('tip',l.tip,'',close);
    panel.dataset.tip=info.id;
    box.body(el('p',catalog.tips[info.id]));
    const row=el('label'), disable=el('input');
    disable.type='checkbox';
    row.append(disable,el('span',l.hide)); box.body(row);
    let seen=false;
    // A fila só avança depois que o navegador exibiu esta dica.
    async function acknowledge(){
      if (seen) return true;
      try { await request('exibida',info.id); seen=true; return true; }
      catch { box.status.textContent=l.savefail; return false; }
    }
    disable.addEventListener('change',async () => {
      disable.disabled=true;
      try { await acknowledge(); const d=await request('preferencia',!disable.checked); syncPref(d.mostrar); }
      catch { disable.checked=!disable.checked; box.status.textContent=l.savefail; }
      finally {disable.disabled=false;}
    });
    const finish = async (url) => {
      if (!await acknowledge()) return;
      close(); if(url) location.assign(url);
    };
    if(info.url) button(box,l.open,'',() => finish(info.url));
    show(button(box,l.close,'rt-next',() => finish('')));
    requestAnimationFrame(() => { if(panel?.dataset.tip===info.id) acknowledge(); });
  }
  async function prefs() {
    const control=document.getElementById('suiteTipsEnabled');
    if (!control) return;
    try {
      const d=await dataset(), {mostrar}=await request('estado');
      const replay=document.getElementById('gu_ver');
      if(replay){ replay.removeAttribute('data-radai-frase'); replay.textContent=d.labels.again; }
      document.getElementById('suiteTipsCaption').textContent=d.labels.startup;
      document.getElementById('gu_bloco').hidden=false;
      document.getElementById('suiteTipsPref').hidden=false;
      syncPref(mostrar);
      control.addEventListener('change', async () => {
        control.disabled=true;
        const status=document.getElementById('suiteTipsStatus');
        try { await request('preferencia',control.checked); status.textContent=''; }
        catch {control.checked=!control.checked;status.textContent=d.labels.savefail;}
        finally {control.disabled=false;}
      });
    } catch {}
  }
  /* pedindo: o guia foi pedido e a tela ainda não sabe se ele vem. As novidades da versão esperam por isso. */
  window.radaiGuiaAbrir = async function () {
    try { await dataset(); gotoStep(0,true); } catch {}
  };
  function savedCourse(){
    try {return JSON.parse(read(courseKey));} catch {return null;}
  }
  async function start() {
    if (starting || panel || document.visibilityState==='hidden') return;
    const course=savedCourse(), home=location.pathname==='/' || location.pathname==='/suite';
    const convite=read('suite.guia.abertura');
    if (!course && (!home || (!convite && window.radaiJanelaDoApp!==true))) return;
    if (/^\/(aceite|primeiro-uso|termos)(\/|$)/.test(location.pathname)) return;
    starting=radaiGuiaAbrir.pedindo=true;
    try {
      await dataset();
      if(!convite && course?.sessao===catalog.sessao && Number.isInteger(course.index) && catalog.passos[course.index]) {
        gotoStep(course.index,!!course.manual);
      } else {
        keep(courseKey,null);
        if(!home || (!convite && window.radaiJanelaDoApp!==true)) return;
        const next=await request('inicio',convite);
        keep('suite.guia.abertura',null);
        if(next.tipo==='guia') gotoStep(0,false);
        radaiGuiaAbrir.pedindo=false;
        if(next.tipo==='dica' && await newsDone()) tip(next);
      }
    } catch {} finally {starting=radaiGuiaAbrir.pedindo=false;}
  }
  let pages, pagesFor, pagesIn, launcher, route, help;
  const hideKey = 'suite.ajudante.oculto';
  let hidden = false;
  try { hidden = localStorage.getItem(hideKey)==='1'; } catch {}
  function helperVisibility(value,save=false) {
    hidden=value;
    if(save) try { localStorage.setItem(hideKey,value?'1':'0'); } catch {}
    if(hidden) { dismissHelp(); stopPointing?.(); speech?.close(); }
    if(launcher) launcher.hidden=hidden;
    const options=['restaurarAjudante','ocultarAjudante'].map(id => document.getElementById(id));
    if(options[0] && options[1]) options.forEach((option,i) => {
      const on=hidden===Boolean(i);
      option.setAttribute('aria-checked',String(on));
      option.tabIndex=on?0:-1;
      option.onclick=()=>helperVisibility(Boolean(i),true);
      option.onkeydown=e => {
        if(!e.key.startsWith('Arrow')) return;
        e.preventDefault(); helperVisibility(!i,true); options[1-i].focus();
      };
    });
  }
  window.addEventListener('storage',e=>{if(e.key===hideKey || e.key===null)helperVisibility(e.newValue==='1');});
  function dismissHelp() {
    if (!help) return;
    help.close(); help.remove(); help = null;
    launcher.setAttribute('aria-expanded', 'false');
    launcher.focus({preventScroll:true});
  }
  /* O guia na língua da tela. Quem troca o idioma recebe o guia trocado sem recarregar a página. */
  async function loadPages() {
    const lang=language();
    if (pages && pagesFor===lang) return;
    const r=await fetch('/api/roteiro/telas?idioma='+encodeURIComponent(lang),{cache:'no-cache'});
    if (!r.ok) throw Error(r.status);
    const data=await r.json(), here=screenOf(location), old=location.pathname.replace(/\/+$/,'');
    // A 4D ainda pode ter o guia no endereço antigo.
    if (!data[here] && data[old]) data[here]=data[old];
    pages=data; pagesFor=lang; pagesIn=r.headers.get('content-language') || 'pt-BR';
    if (launcher && pages[route]) { nameLauncher(); if (launcher.classList.contains('rt-ponto')) dot(waiting); }
  }
  function nameLauncher() {
    launcher.title = phrase('Como posso ajudar?') + ' · ' + pages[route][0];
    launcher.setAttribute('aria-label',launcher.title);
  }
  async function openHelp(asked) {
    if (help) return dismissHelp();
    if (pagesFor!==language()) { await Promise.allSettled([loadPages(),loadSpeeches()]); if (help) return; }
    const queued = waiting;
    stopPointing?.(); speech?.close(); dot();
    const active = route === '/config' && document.querySelector('section.ps-cx:not([hidden]):not(.fechado)');
    const [name,...items] = (active && pages[route+'#'+active.id]) || pages[route];
    const box = help = el('dialog','','rt-tour rt-help');
    box.lang = pagesIn; box.dir = pagesIn==='ar' ? 'rtl' : 'ltr';
    box.id = 'suite-page-help';
    box.setAttribute('aria-labelledby','suite-help-title');
    const article = el('article'), head = el('div','','rt-head');
    const title = el('h2',name), portrait = el('img','','rt-portrait');
    title.id = 'suite-help-title';
    portrait.alt = ''; portrait.src = '/api/roteiro/avatar/dicas';
    portrait.onerror = () => { portrait.hidden = true; };
    const label = el('div');
    label.append(own('small','COMO POSSO AJUDAR?'),title);
    head.append(label,portrait);
    const steps = el('ol');
    items.slice(0,3).forEach(text => steps.append(el('li',text)));
    const first = Object.keys(speeches?.falas || {}).find(id => speeches.falas[id].tipo==='primeira_vez' && speeches.falas[id].tela===route);
    article.append(head);
    const opening = queued?.tipo==='primeira_vez' ? queued : first && fill(first);
    for (const say of new Set([asked, opening, queued, notice])) {
      if (!say) continue;
      const part = el('section','','rt-help-fala');
      part.lang = say.idioma; part.dir = say.idioma==='ar' ? 'rtl' : 'ltr';
      if (say===notice) part.append(own('small','Último aviso'));
      part.append(el('p',say.texto,'rt-fala-texto'));
      if (say.itens?.length) part.append(bullets(say.itens));
      if (say.detalhe) part.append(el('p',say.detalhe));
      article.append(part);
      if (say.id) markSeen(say);
    }
    article.append(steps,own('h3','Dúvidas frequentes'));
    for (let i=3; i+1<items.length; i+=2) {
      const faq = el('details');
      faq.append(el('summary',items[i]),el('p',items[i+1]));
      article.append(faq);
    }
    const closeButton = own('button','Voltar à tela','rt-next');
    closeButton.type = 'button';
    closeButton.onclick = dismissHelp;
    const actions=el('div','','rt-actions'), hide=own('button','Ocultar Escudeiro','rt-hide');
    hide.type='button'; hide.title=phrase('Para mostrar de novo, abra Configurações, no item 1.');
    hide.onclick=()=>helperVisibility(true,true);
    if (controls().some(([,f]) => document.querySelector(f.alvo))) {
      const point = own('button','Explicar um botão','rt-explicar');
      point.type = 'button'; point.onclick = pointAt;
      actions.append(point);
    }
    actions.append(closeButton,hide); article.append(actions);
    box.append(article); document.body.append(box);
    box.addEventListener('cancel', e => {e.preventDefault(); dismissHelp();});
    box.addEventListener('click', e => {
      if (e.target !== box) return;
      const r = box.getBoundingClientRect();
      if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom) dismissHelp();
    });
    launcher.setAttribute('aria-expanded','true');
    box.showModal();
    title.tabIndex = -1; title.focus({preventScroll:true}); box.scrollTop = 0;
  }
  function showLauncher(path) {
    if (route === path && launcher?.isConnected) return;
    dismissHelp(); speech?.close(); launcher?.remove(); route = path;
    if (!pages || !Object.hasOwn(pages,path)) return;
    launcher = el('button','','rt-launch');
    launcher.id = 'suite-guide-launch'; launcher.type = 'button';
    launcher.setAttribute('aria-expanded','false');
    launcher.setAttribute('aria-haspopup','dialog');
    nameLauncher();
    const face = el('img'); face.alt=''; face.src='/api/roteiro/avatar/avatar';
    face.onerror=() => {launcher.textContent='?';};
    launcher.append(face); launcher.onclick = () => openHelp();
    launcher.addEventListener('transitionend',()=>speech?.place());
    // A Forge não tem barra lateral e desenha em quadro próprio: o lugar livre em todas as telas dela é o meio da faixa de cima.
    launcher.classList.toggle('rt-no-topo',location.pathname==='/forge');
    launcher.hidden=hidden; document.body.append(launcher);
    stepAside(); clearInterval(watching); watching=setInterval(stepAside,400);
  }
  /* Com a barra recolhida, o ajudante passa para dentro dela assim que algo da tela ficaria embaixo dele. Aberta, a barra tem lugar para ele inteiro. */
  let watching, wide;
  /* Texto, controle, tabela ou imagem da página nesse ponto. Quem passa a barra não conta o que é dela. */
  function busyAt(x,y,menu) {
    for (const e of document.elementsFromPoint(x,y)) {
      if (launcher.contains(e) || e.closest('.rt-fala,.rt-tour,.rt-apontar')) continue;
      if (menu?.contains(e) || e===document.body || e===document.documentElement) return false;
      if (e.matches('a,button,input,select,textarea,label,summary,canvas,img,svg,video,iframe,td,th') || [...e.childNodes].some(n=>n.nodeType===3 && n.data.trim())) return true;
    }
    return false;
  }
  /* Quantos pontos com conteúdo uma caixa desse tamanho taparia ali. */
  function contentUnder(x,y,w,h) {
    const nx=Math.ceil(w/18), ny=Math.ceil(h/12);
    let n=0;
    for (let i=0;i<=nx;i++) for (let j=0;j<=ny;j++) n+=busyAt(x+w*i/nx,y+h*j/ny);
    return n;
  }
  function stepAside() {
    const root=document.documentElement, menu=document.querySelector('.radai-menu'), m=menu?.getBoundingClientRect();
    if (!launcher?.isConnected || launcher.hidden || !m || m.width>m.height) return;
    const open=root.dataset.trilho==='aberto';
    if (open!==wide) { wide=open; root.classList.remove('rt-menu-cheio'); launcher.classList.remove('rt-na-barra'); speech?.place(); }
    // Janela baixa: a lista da barra rola, e o ajudante ganha uma faixa só dele no fim dela.
    if (!root.classList.contains('rt-menu-cheio') && menu.scrollHeight>menu.clientHeight+1) { root.classList.add('rt-menu-cheio'); speech?.place(); }
    if (launcher.classList.contains('rt-na-barra') || document.visibilityState==='hidden' || covered()) return;
    const r=launcher.getBoundingClientRect(), steps=[.03,.2,.35,.5,.65,.8,.97];
    if (!steps.some(i=>steps.some(j=>busyAt(r.left+r.width*i,r.top+r.height*j,menu)))) return;
    launcher.classList.add('rt-na-barra'); speech?.place();
  }
  addEventListener('resize',()=>{ wide=undefined; stepAside(); });
  document.addEventListener('scroll',()=>requestAnimationFrame(stepAside),{capture:true,passive:true});
  const own = (tag, text, cls) => { const e=el(tag,phrase(text),cls); if(e.textContent!==text) e.lang=language(); return e; };
  let desistir, speeches, speechLoad, speechLanguage, speech, notice, waiting, stopPointing, spent=false, typed=false;
  const remembered=new Set(), missed=new Set(), occurrenceKey='suite.falas.ocorrencias';
  document.addEventListener('input',e=>{typed||=e.isTrusted;},true);
  function loadSpeeches() {
    const lang=language();
    if (!speechLoad || speechLanguage!==lang) {
      speechLanguage=lang;
      const load=speechLoad=fetch('/api/roteiro/falas?idioma='+encodeURIComponent(lang),{cache:'no-store',signal:AbortSignal.timeout?.(5000)})
        .then(r=>{ if(!r.ok) throw Error(r.status); return r.json(); }).then(d=>(speeches=d))
        .catch(e=>{ if(speechLoad===load) speechLoad=null; throw e; });
    }
    return speechLoad;
  }
  const controls = () => Object.entries(speeches?.falas || {}).filter(([,f]) => f.tipo==='controle' && (f.tela==='*' || f.tela===route));
  function fill(id, values, occurrence) {
    const f=speeches.falas[id], put=t=>(t||'').replace(/\{(\w+)\}/g,(_,k)=>values?.[k]==null ? '' : '\u2068'+values[k]+'\u2069').trim();
    return {...f, id, key:f.vez==='ocorrencia' ? id+'|'+(occurrence ?? JSON.stringify(values||{})) : id, texto:put(f.texto), detalhe:put(f.detalhe)};
  }
  const occurrences = () => { try { return JSON.parse(read(occurrenceKey)) || []; } catch { return []; } };
  function wasSeen(say) {
    if (!say.vez || say.vez==='sempre') return false;
    return remembered.has(say.key) || (say.vez==='unica' && speeches.vistas.includes(say.id)) || (say.vez==='ocorrencia' && occurrences().includes(say.key));
  }
  function markSeen(say) {
    if (!say.vez || say.vez==='sempre' || wasSeen(say)) return;
    remembered.add(say.key);
    if (say.vez==='unica') request('fala_vista',say.id).catch(()=>{});
    if (say.vez==='ocorrencia') keep(occurrenceKey,JSON.stringify([...occurrences(),say.key].slice(-60)));
  }
  function dot(say) {
    waiting=say;
    if (!launcher) return;
    launcher.classList.toggle('rt-ponto',!!say);
    launcher.setAttribute('aria-label',launcher.title+(say ? ' · '+say.texto : ''));
  }
  /* Janela, camada ou pergunta por cima do ajudante: o ponto do meio dele responde por outro elemento. */
  function covered() {
    if (!launcher?.isConnected || launcher.hidden) return true;
    const r=launcher.getBoundingClientRect();
    return !launcher.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
  }
  /* O que a fala não pode cobrir quando a tela não diz: todo corte, volume ou miniatura grande à vista. */
  function pictures() {
    return [...document.querySelectorAll('canvas,img')].filter(e => {
      if (e.closest('.rt-launch,.rt-tour,.rt-fala') || !(e.checkVisibility?.({visibilityProperty:true}) ?? e.getClientRects().length)) return false;
      const r=e.getBoundingClientRect();
      return r.width>=120 && r.height>=120;
    });
  }
  function rects(avoid) {
    const list=typeof avoid==='function' ? avoid() : avoid;
    return (!list ? [] : list[Symbol.iterator] ? [...list] : [list]).filter(Boolean).map(x => x instanceof Element ? x.getBoundingClientRect() : x);
  }
  /* O que se clica na tela. Entre dois lugares possíveis, a fala fica no que tapa menos controles. */
  function buttons() {
    return [...document.querySelectorAll('button,a[href],input,select,textarea,summary')]
      .filter(e => !e.closest('.rt-launch,.rt-tour,.rt-fala,.radai-menu') && (e.checkVisibility?.({visibilityProperty:true}) ?? true))
      .map(e => e.getBoundingClientRect()).filter(r => r.width && r.bottom>0 && r.top<innerHeight);
  }
  const overlap = (areas,x,y,w,h) => areas.reduce((sum,a) => sum+Math.max(0,Math.min(x+w,a.right)-Math.max(x,a.left))*Math.max(0,Math.min(y+h,a.bottom)-Math.max(y,a.top)),0);
  /* Põe uma caixa já aberta ao lado do ajudante, como fala dele. Sem o ajudante à vista, ela fica onde a página a pôs. */
  function falar(box, options) {
    return !!attach(box,options);
  }
  function attach(box, {evitar, limite, estrito, limpo} = {}) {
    if (!launcher?.isConnected || launcher.hidden || [...document.querySelectorAll('dialog:modal')].some(d => d!==box)) return null;
    const tail = el('i','','rt-fala-ponta');
    tail.setAttribute('aria-hidden','true');
    box.classList.add('rt-fala'); box.append(tail);
    const clamp=(v,min,max)=>Math.max(min,Math.min(v,Math.max(min,max)));
    const size=max=>{ box.style.maxWidth=max+'px'; box.classList.toggle('rt-estreita',max<230); };
    const pick = () => {
      const a=launcher.getBoundingClientRect(), edge=12, gap=18, W=document.documentElement.clientWidth, H=innerHeight;
      const areas = rects(evitar), clicks = buttons(), left = Math.min(a.left+a.width*.12, W/3), room = (limite?.() || 0)-left;
      const under=a.top<H/3, above=room>=230 ? Math.min(room,380) : Math.min(380,W-left-edge), beside=Math.min(380,W-a.right-gap-edge);
      const free=x=>Math.min(380,...areas.filter(r=>r.left>x).map(r=>r.left-x-8));
      const bar=document.querySelector('.radai-menu')?.getBoundingClientRect(), inBar=!under && bar && bar.width<bar.height ? bar.right-2*edge : 0, balloon=box.matches('.rt-balao');
      const spots=[...(under ? [[380,'abaixo',a.left]] : []),[above,'acima',left],[beside,'direita'],[free(left),'acima',left],[free(edge),'acima',edge],[Math.min(beside,free(a.right+gap)),'direita'],...(balloon && inBar>=180 ? [[inBar,'acima',edge]] : [])].map(([max,lado,from]) => {
        size(max); box.style.width='max-content';
        const w=box.offsetWidth, h=box.offsetHeight, up=lado!=='direita';
        const x=up ? clamp(from,edge,W-w-edge) : a.right+gap, y=lado==='abaixo' ? a.bottom+gap : up ? a.top-gap-h : clamp(a.top+a.height*.4-h*.55,edge,H-h-edge);
        return {lado,max,w,h,x,y,texto:balloon ? contentUnder(x,y,w,h) : 0,fora:max<180||y<edge||y+h>H-edge/2||x+w>W-edge/2,cobre:overlap(areas,x,y,w,h),tapa:clicks.filter(r=>overlap([r],x,y,w,h)).length};
      }).sort((p,q) => p.fora-q.fora || p.cobre-q.cobre || p.texto-q.texto || p.tapa-q.tapa);
      return [spots[0],a];
    };
    const place = () => {
      box.classList.remove('rt-curta');
      let [s,a]=pick();
      const livre=()=>!(s.fora || s.cobre || s.texto || s.tapa);
      if (limpo && !livre()) { box.classList.add('rt-curta'); [s,a]=pick(); if (!livre()) return false; }
      if (estrito && (s.fora || s.cobre)) return false;
      const edge=12, gap=18, up=s.lado!=='direita', down=s.lado==='abaixo';
      const tx=up ? clamp(a.left+a.width/2-s.x,26,s.w-26) : 0, ty=down ? 0 : up ? s.h : clamp(a.top+a.height*.42-s.y,24,s.h-24);
      box.dataset.lado=s.lado; size(s.max);
      Object.assign(box.style,{right:'auto',bottom:'auto',left:s.x+'px',top:Math.max(edge,s.y)+'px'});
      box.style.setProperty('--rt-x',tx-1+'px'); box.style.setProperty('--rt-y',ty-1+'px');
      box.style.setProperty('--rt-origem',(up?tx:-gap)+'px '+(down?-gap:up?ty+gap:ty)+'px');
      return true;
    };
    if (!place()) { tail.remove(); box.classList.remove('rt-fala'); return null; }
    const moved=new ResizeObserver(()=>launcher.offsetWidth && again());
    const again=()=>{ if(!box.isConnected) { removeEventListener('resize',again); moved.disconnect(); } else place(); };
    addEventListener('resize',again); moved.observe(launcher);
    return place;
  }
  function bullets(items) {
    const list=el('ul','','rt-fala-itens');
    list.append(...items.map(i=>{ const li=el('li',String(i)); li.dir='auto'; return li; }));
    return list;
  }
  /* Pergunta do ajudante, no lugar da caixa do navegador. Esc e a troca de pergunta respondem como quem desiste. */
  function ask({texto, detalhe, itens, respostas, idioma}, options) {
    desistir?.(); stopPointing?.(); speech?.close();
    return new Promise(done => {
      const box=el('dialog','','rt-pergunta'), body=el('div','','rt-fala-miolo'), row=el('div','','rt-fala-acoes'), before=document.activeElement, alone=covered();
      const end = value => { if(!box.isConnected) return; desistir=null; removeEventListener('keydown',keys,true); box.close(); box.remove(); if(before?.isConnected) before.focus({preventScroll:true}); done(value); };
      if(idioma) { box.lang=idioma; box.dir=idioma==='ar' ? 'rtl' : 'ltr'; }
      body.append(el('p',texto,'rt-fala-texto'));
      if(itens?.length) body.append(bullets(itens));
      if(detalhe) body.append(el('p',detalhe));
      if(body.children.length>1) { [...body.children].slice(1).forEach((n,i)=>{n.id='rt-fala-detalhe'+(i||'');}); box.setAttribute('aria-describedby',[...body.children].slice(1).map(n=>n.id).join(' ')); }
      box.append(body,row);
      box.setAttribute('role','alertdialog'); box.setAttribute('aria-label',texto);
      const buttons=respostas.map(r => {
        const b=el('button',r.texto,r.perigo?'rt-perigo':''); b.type='button'; b.onclick=()=>end(r.valor); row.append(b); return b;
      });
      box.addEventListener('cancel',e => { e.preventDefault(); end(); });
      // GUARDA: na captura da janela, antes de qualquer atalho da tela. Enter, Tab e Esc da pergunta são do navegador e continuam valendo.
      const keys=e => e.stopImmediatePropagation();
      addEventListener('keydown',keys,true);
      document.body.append(box); box.showModal();
      if(alone || !falar(box,options)) box.classList.add('rt-fala','rt-sem-ajudante');
      if(body.scrollHeight>body.clientHeight+1) body.tabIndex=0;
      buttons[Math.max(0,respostas.findIndex(r=>r.foco))].focus({preventScroll:true});
      desistir=end;
    });
  }
  const perguntar = question => ask(question);
  /* Pergunta do catálogo. Rejeita sem o catálogo, e quem chamou abre a caixa antiga. */
  async function pedir(id, valores, {evitar=pictures, limite, itens} = {}) {
    const f=(await loadSpeeches()).falas[id];
    if (!f?.respostas) throw Error('fala '+id);
    return ask({...fill(id,valores), itens, respostas:f.respostas.map(r=>({...r,foco:r.valor===f.foco}))},{evitar,limite});
  }
  function typing() {
    const a=document.activeElement;
    return !!a?.matches('input:not([type=checkbox],[type=radio],[type=range],[type=button],[type=submit],[type=file],[type=color]),textarea,[contenteditable]:not([contenteditable=false])') && (typed || !a.autofocus);
  }
  /* Com o sininho, outra janelinha do topo ou as novidades abertas, o ajudante não puxa assunto. */
  const occupied = () => !!document.querySelector('#rv-aviso[open],.ui-morfo');
  const busy = () => document.visibilityState==='hidden' || document.readyState!=='complete' || typing() || occupied() || covered();
  /* Fala do catálogo, sem tirar o foco da tela. acoes são botões {texto, ao}: qualquer um deles também fecha a fala. */
  async function dizer(id, valores, {evitar=pictures, limite, ocorrencia, itens, acoes} = {}) {
    try { await loadSpeeches(); } catch { return false; }
    if (!speeches.falas[id] || speeches.falas[id].respostas) return false;
    const say={...fill(id,valores,ocorrencia),itens}, first=say.tipo==='primeira_vez';
    say.weight=first ? 1 : say.espontanea ? 2 : 3;
    if (say.vez!=='sempre' && speech?.say.key===say.key) return true;
    if (wasSeen(say) || missed.has(say.key) || (first && (!speeches.dicas || busy()))) return false;
    if (!first) notice=say;
    if (say.espontanea && occupied()) { dot(say); return false; }
    const turn=!stopPointing && !(speech && speech.say.weight>say.weight) && !(first && say.espontanea && spent);
    if (turn && balloon(say,{evitar,limite,acoes,limpo:first})) { if(say.espontanea) spent=true; return true; }
    if (say.vez && say.vez!=='sempre') missed.add(say.key);
    if (!first || turn) dot(say);
    return false;
  }
  /* A fala da primeira vez (limpo) só abre onde não tapa nada: antes encolhe para a frase principal, depois vira o ponto no ajudante. */
  function balloon(say, {evitar, limite, acoes, limpo}) {
    if (covered() && !stopPointing) return false;
    speech?.close();
    const box=el('div','','rt-balao'), body=el('div','','rt-fala-miolo'), x=el('button','×','rt-fala-x');
    box.setAttribute('role','status'); box.lang=say.idioma; box.dir=say.idioma==='ar' ? 'rtl' : 'ltr';
    body.append(el('p',say.texto,'rt-fala-texto'));
    if (say.itens?.length) body.append(bullets(say.itens));
    if (say.detalhe) body.append(el('p',say.detalhe));
    x.type='button'; x.setAttribute('aria-label',phrase('Fechar'));
    box.append(body);
    if (acoes?.length) {
      const row=el('div','','rt-fala-acoes');
      row.append(...acoes.map(a=>{ const b=el('button',a.texto); b.type='button'; b.onclick=()=>a.ao?.(); return b; }));
      box.append(row);
    }
    box.append(x); document.body.append(box);
    const place=attach(box,{evitar,limite,limpo,estrito:true});
    if (!place) { box.remove(); return false; }
    // GUARDA: o leitor de tela só anuncia o que muda dentro de uma região que já estava na página.
    setTimeout(()=>body.replaceChildren(...body.childNodes),120);
    let left=say.fica || say.tipo==='controle' ? Infinity : Math.max(8000,Math.min(16000,(say.texto.length+say.detalhe.length)*60)), seen=0, last=performance.now();
    const close=byHand=>{
      if (speech!==current) return;
      speech=null; clearInterval(clock);
      if (byHand) markSeen(say);
      const back=box.contains(document.activeElement);
      box.remove();
      if (back && !launcher.hidden) launcher.focus({preventScroll:true});
    };
    const clock=setInterval(()=>{
      const now=performance.now(), step=Math.min(now-last,1000);
      last=now;
      if (document.visibilityState==='hidden') return;
      const r=box.getBoundingClientRect();
      if ((covered() && !stopPointing) || ((overlap(rects(evitar),r.left,r.top,r.width,r.height) || limpo && contentUnder(r.left,r.top,r.width,r.height)) && !place())) {
        close();
        if (say.tipo==='momento' || limpo && !wasSeen(say)) dot(say);
        return;
      }
      seen+=step;
      if (seen>=2000) markSeen(say);
      if (!box.matches(':hover') && !box.contains(document.activeElement) && (left-=step)<=0) close();
    },250);
    const current=speech={say,box,close,place};
    box.addEventListener('mousedown',e=>e.preventDefault());
    box.addEventListener('click',()=>close(true));
    return true;
  }
  document.addEventListener('keydown',e=>{ if(e.key==='Escape' && !e.defaultPrevented) speech?.close(true); });
  /* O próximo toque num controle abre a explicação dele, e a camada por cima impede que ele rode. */
  function pointAt() {
    dismissHelp();
    const cover=el('div','','rt-apontar'), any='button,a[href],input,select,textarea,summary,label,[role=button],[role=switch],[role=tab],[role=checkbox],[onclick]';
    let marked;
    const mark=node=>{ if(node===marked) return; marked?.classList.remove('rt-tour-target'); marked=node; node?.classList.add('rt-tour-target'); };
    const under=e=>{
      const top=document.elementsFromPoint(e.clientX,e.clientY).find(n=>n!==cover);
      if (!top || launcher.contains(top) || speech?.box.contains(top)) return null;
      // GUARDA: botão apagado com pointer-events:none não aparece em elementsFromPoint; é achado pela posição.
      return top.closest(any) || controls().map(([,f])=>top.closest(f.alvo)).find(Boolean) || [...top.querySelectorAll(':disabled,[aria-disabled=true]')].find(n=>{
        const r=n.getBoundingClientRect();
        return getComputedStyle(n).pointerEvents==='none' && e.clientX>=r.left && e.clientX<=r.right && e.clientY>=r.top && e.clientY<=r.bottom;
      }) || null;
    };
    const explain=node=>{
      const found=controls().find(([,f])=>node.closest(f.alvo));
      stopPointing();
      const say=found ? fill(found[0]) : {tipo:'controle',texto:phrase('Ainda não há explicação para este controle.'),detalhe:'',idioma:language()};
      if (!balloon({...say,weight:3},{evitar:pictures})) openHelp(say);
    };
    const keys=e=>{
      const node=document.activeElement;
      if (e.key==='Escape') stopPointing();
      else if ((e.key==='Enter' || e.key===' ') && node!==launcher && !speech?.box.contains(node) && node?.matches(any)) explain(node);
      else return;
      e.preventDefault(); e.stopImmediatePropagation();
    };
    cover.addEventListener('pointermove',e=>mark(under(e)));
    cover.addEventListener('click',e=>{ const node=under(e); if(node) explain(node); });
    addEventListener('keydown',keys,true);
    document.body.append(cover); document.documentElement.classList.add('rt-apontando');
    stopPointing=()=>{
      stopPointing=null; mark(null); cover.remove(); speech?.close();
      document.documentElement.classList.remove('rt-apontando'); removeEventListener('keydown',keys,true);
    };
    balloon({tipo:'controle',weight:3,texto:phrase('Clique no controle que você quer entender. Esc sai.'),detalhe:'',idioma:language()},{evitar:pictures});
  }
  /* A tela conta como pronta depois de 1,5 s seguidos sem janela por cima, à vista e sem ninguém digitando. */
  function firstTime() {
    present(Object.keys(speeches.falas).find(i=>speeches.falas[i].tipo==='primeira_vez' && speeches.falas[i].quando==='abrir' && speeches.falas[i].tela===route));
  }
  function present(id, valid) {
    if (!speeches.falas[id] || !speeches.dicas || wasSeen(fill(id))) return;
    const here=route, alone=speeches.falas[id].espontanea;
    let ready=0;
    const wait=setInterval(()=>{
      if ((alone && spent) || route!==here || valid?.()===false) return clearInterval(wait);
      ready=busy() ? 0 : ready+1;
      if (ready>6) { clearInterval(wait); dizer(id); }
    },250);
  }
  /* Primeira vez numa parte da tela: quem chama diz quando ela abriu e, em valida, se ela ainda está aberta. */
  function apresentar(id, valida) { loadSpeeches().then(()=>present(id,valida)).catch(()=>{}); }
  /* O que a fala dizia deixou de valer: ela fecha e sai também da ajuda. */
  function calar(id) {
    if (speech?.say.id===id) speech.close();
    if (notice?.id===id) notice=null;
    if (waiting?.id===id) dot();
  }
  window.radaiFala = {falar, perguntar, pedir, dizer, apresentar, calar};
  async function pageGuide() {
    const path=screenOf(location);
    if (['/','/autocontorno','/bridge','/bolus','/neuro','/lung','/estudo','/primeiro-uso','/aceite','/termos'].includes(path)) return;
    try {
      await loadPages();
      new MutationObserver(async () => {
        if (pagesFor===language()) return;
        await Promise.allSettled([loadPages(),loadSpeeches()]);
        if (help && pagesFor===language()) { dismissHelp(); openHelp(); }
      }).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      if (path==='/forge') {
        const sync=()=>{
          showLauncher('/forge/'+(document.body.dataset.guiaForge||''));
          if (launcher?.isConnected) loadSpeeches().then(firstTime).catch(()=>{});
        };
        window.addEventListener('suite-forge-page',sync); sync();
      } else {
        if (!pages[path]) return;
        showLauncher(path);
        loadSpeeches().then(firstTime).catch(()=>{});
      }
    } catch { /* A ausência do guia não interrompe a tela de trabalho. */ }
  }
  function init(){helperVisibility(hidden);pageGuide();if(location.pathname!=='/forge'){prefs();start();}}
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',init,{once:true}); else init();
  document.addEventListener('radai-janela',start);
  document.addEventListener('visibilitychange',start);
})();
