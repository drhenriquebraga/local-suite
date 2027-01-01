(() => {
  'use strict';
  if (window.radaiNovidades) return;
  const emCasa = /^\/(suite\/?)?$/.test(location.pathname);
  const SETA = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 12H5M11 6l-6 6 6 6"/></svg>';
  const LUPA = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.3 15.3L20 20M10.5 7.8v5.4M7.8 10.5h5.4"/></svg>';
  const VISTA = 'radai_novidades_vista';
  let janela, fechada = Promise.resolve(), vista = false, saindo = false, digitou = -Infinity;
  const lingua = () => document.documentElement.lang || 'pt-BR';
  const numero = n => n.toLocaleString(lingua(), {maximumFractionDigits:1});
  const frase = (t, ...valores) => valores.reduce((s, v) => s.replace('%s', () => v), window.radaiFrase?.(t) || t);
  const pausa = ms => new Promise(ok => setTimeout(ok, ms));
  const ate = async pronto => { while (!pronto()) await pausa(250); };
  function el(tag, cls, texto) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (texto) e.textContent = texto;
    return e;
  }
  function botao(cls, texto, agir) {
    const b = el('button', cls, frase(texto));
    b.type = 'button'; b.onclick = agir;
    return b;
  }
  function link(cls, texto, url) {
    const a = el('a', cls, frase(texto));
    a.href = url; a.target = '_blank'; a.rel = 'noopener';
    return a;
  }
  async function ler() {
    let idioma = '';
    try { idioma = localStorage.getItem('radai_idioma') || ''; } catch {}
    const r = await fetch('/api/novidades?idioma=' + encodeURIComponent(idioma), {cache:'no-store', signal:AbortSignal.timeout?.(8000)});
    if (!r.ok) throw Error(r.status);
    const d = await r.json();
    try { if (d.momento && localStorage.getItem(VISTA) === d.instalada) d.momento = ''; } catch {}
    return d;
  }
  /* O que o servidor não conseguiu gravar fica marcado neste navegador: a mesma página não volta e o aviso da versão seguinte aparece. */
  function registrar(versao) {
    vista = true;
    fetch('/api/novidades/vista', {method:'POST', keepalive:true, headers:{'Content-Type':'application/json'}, body:JSON.stringify({versao})})
      .then(r => { if (!r.ok) throw Error(r.status); }).catch(() => { try { localStorage.setItem(VISTA, versao); } catch {} });
  }
  /* O que a janela abre sozinha espera a tela ficar livre: já na língua certa, sem outra janela aberta ou a caminho, à vista e sem ninguém digitando. */
  const livre = () => (window.radaiFrase || document.readyState === 'complete') && document.visibilityState === 'visible' && performance.now() - digitou > 2500
    && !window.radaiGuiaAbrir?.pedindo && !document.querySelector('dialog[open],.ui-modal-veu,.ui-morfo,#ui-pnl-veu.vis,#rx-veu.on');
  /* O guia de primeiro uso vem antes, e só é pedido depois que a janela do app se anuncia. */
  const guiaPassou = async dados => { if (dados?.guia) await ate(() => typeof window.radaiJanelaDoApp === 'boolean' || performance.now() > 30000); };
  function criar(modo, aviso) {
    const cx = el('dialog', 'rv-aviso');
    let paginas = [], i = 0, dados, voltar, relogio, acabou;
    const fim = new Promise(ok => { acabou = ok; });
    cx.id = 'rv-aviso'; cx.dataset.modo = modo;
    cx.setAttribute('aria-labelledby', 'rv-cab rv-v');
    cx.innerHTML = '<div class="rv-miolo"><div class="rv-cover"><div class="rv-titulo" aria-live="polite" aria-atomic="true"><h2 class="rv-cab" id="rv-cab"></h2>'
      + '<p class="rv-v" id="rv-v"></p><p class="rv-mb"></p></div><img alt="" src="/api/roteiro/avatar/atualizar"></div>'
      + '<div class="rv-nav" hidden><button type="button" class="rv-ir">' + SETA + '<span></span></button><span class="rv-pos"></span>'
      + '<button type="button" class="rv-ir rv-ir-nova"><span></span>' + SETA + '</button></div><div class="rv-corpo"></div></div>'
      + '<div class="rv-pe"><div class="rv-pe-txt"></div><div class="rv-bts"></div><p class="rv-nota"></p></div>';
    const achar = q => cx.querySelector(q);
    const miolo = achar('.rv-miolo'), titulo = achar('.rv-titulo'), nav = achar('.rv-nav'), corpo = achar('.rv-corpo'), setas = [...cx.querySelectorAll('.rv-ir')];
    corpo.tabIndex = -1;
    nav.setAttribute('role', 'group'); nav.setAttribute('aria-label', frase('Novidades das versões'));
    achar('.rv-cab').textContent = frase('O que há de novo');
    achar('.rv-nota').textContent = frase('Os contornos são rascunhos e pedem revisão médica.');
    achar('.rv-cover img').onerror = e => { e.target.hidden = true; };
    const sentido = () => getComputedStyle(cx).direction === 'rtl' ? -1 : 1;

    function guardar() { if (modo !== 'aviso' && dados?.momento && !vista) registrar(dados.instalada); }
    /* Dois segundos à vista valem como lida. */
    function contar() { if (dados && janela?.cx === cx) relogio = setTimeout(guardar, 2000); }
    const imagens = () => Promise.race([pausa(3000), Promise.all([...cx.querySelectorAll('img')].slice(0, 4).map(m => m.decode().catch(() => {})))]);
    function fechar() {
      if (janela?.cx !== cx) return;
      janela = null; clearTimeout(relogio); document.removeEventListener('keydown', escapar, true);
      guardar();
      if (modo !== 'rever' && cx.contains(document.activeElement)) document.getElementById('ui-sino')?.focus();
      cx.classList.remove('vis');
      setTimeout(() => { if (cx.open) cx.close(); cx.remove(); acabou(); }, 240);
    }
    /* Vale só até o dia virar ou sair outra versão. */
    function depois() {
      try { localStorage.setItem('radai_versao_depois', JSON.stringify({versao:aviso.publicada, dia:new Date().toDateString()})); } catch {}
      fechar();
    }
    const sair = aviso ? depois : fechar;
    // GUARDA: o Esc de um menu ou de outra janela fecha só ela; por isso a captura e a conferência do foco.
    function escapar(e) {
      const foco = document.activeElement;
      if (e.key !== 'Escape' || !cx.classList.contains('vis')) return;
      if (modo !== 'rever' && (document.querySelector('.ui-morfo') || (foco && foco !== document.body && !cx.contains(foco)))) return;
      e.preventDefault(); e.stopPropagation();
      (voltar || sair)();
    }

    function ampliar(item, mini) {
      const tela = el('div', 'rv-grande'), figura = el('figure'), legenda = el('figcaption'), img = el('img'), resto = [...miolo.children];
      const volta = botao('rv-sec', 'Voltar', () => voltar());
      voltar = () => { voltar = null; tela.remove(); resto.forEach(n => { n.inert = false; }); mini.focus({preventScroll:true}); };
      img.src = item.imagem; img.alt = item.alt; img.onclick = () => voltar();
      legenda.append(el('strong', '', item.titulo), el('span', '', item.texto));
      figura.append(img, legenda); tela.append(volta, figura);
      resto.forEach(n => { n.inert = true; });
      miolo.append(tela); volta.focus({preventScroll:true});
    }
    function cartao(item) {
      const li = el('li', 'rv-item'), lado = el('div'), h = el('h3');
      if (item.onde) { const a = el('a', '', item.titulo); a.href = item.onde; a.onclick = () => { saindo = true; fechar(); }; h.append(a); }
      else h.textContent = item.titulo;
      lado.append(h, el('p', '', item.texto));
      if (item.imagem) {
        const b = el('button', 'rv-mini'), img = el('img');
        b.type = 'button'; b.innerHTML = LUPA; b.setAttribute('aria-label', frase('Ampliar a imagem') + ': ' + item.alt);
        img.alt = ''; img.src = item.imagem; img.onerror = () => b.remove();
        b.prepend(img); b.onclick = () => ampliar(item, b);
        li.append(b);
      }
      li.append(lado);
      return li;
    }
    function lista(p) {
      const ul = el('ul', p.itens ? 'rv-itens' : 'rv-news');
      if (p.itens) ul.dataset.n = Math.min(p.itens.length, 3); else ul.dir = 'auto';
      ul.append(...(p.itens ? p.itens.map(cartao) : p.notas.map(t => el('li', '', t))));
      return ul;
    }
    function mostrar() {
      const p = paginas[i], linha = [], versoes = [el('code', '', p.versao)];
      const foco = document.activeElement, dentro = cx.contains(foco), aqui = aviso?.aqui || dados?.instalada, bytes = aviso?.bytes_instalador;
      if (p.data) linha.push(new Date(p.data + 'T12:00').toLocaleDateString(lingua(), {day:'numeric', month:'long', year:'numeric'}));
      if (p.nova && aqui) {
        const seta = el('span', 'rv-seta', '\u2192');
        seta.setAttribute('aria-hidden', 'true');
        versoes.unshift(el('code', '', aqui), seta);
      }
      if (p.nova && Number.isSafeInteger(bytes) && bytes > 0) linha.push(frase('Instalador'), el('bdi', '', numero(bytes / 1048576) + ' MiB'));
      achar('.rv-cab').textContent = frase(p.nova ? 'Versão nova disponível' : 'O que há de novo');
      achar('.rv-v').replaceChildren(...versoes);
      achar('.rv-mb').replaceChildren(...linha.flatMap((t, n) => n ? [' · ', t] : t));
      corpo.replaceChildren(lista(p)); corpo.scrollTop = 0;
      cx.removeAttribute('aria-busy');
      if (p.itens) cx.classList.add('rv-cheia');
      nav.hidden = paginas.length < 2;
      achar('.rv-pos').textContent = frase('%s de %s', numero(i + 1), numero(paginas.length));
      setas.forEach((b, n) => {
        const alvo = paginas[n ? i + 1 : i - 1], rotulo = frase(n ? 'Versão mais nova' : 'Versão mais antiga');
        b.disabled = !alvo; b.title = rotulo;
        b.setAttribute('aria-label', rotulo + (alvo ? ': ' + alvo.versao : ''));
        b.querySelector('span').textContent = alvo?.versao || '';
      });
      // GUARDA: seta desligada e miniatura trocada perdem o foco, e com ele as teclas da janela.
      if (dentro && (foco.disabled || !cx.contains(foco))) (foco.disabled && setas.find(b => !b.disabled) || corpo).focus({preventScroll:true});
    }
    function ir(passo) {
      if (voltar || !paginas[i + passo]) return;
      i += passo;
      corpo.style.setProperty('--rv-de', passo * sentido() * 26 + 'px');
      mostrar();
    }
    setas[0].onclick = () => ir(-1);
    setas[1].onclick = () => ir(1);
    cx.addEventListener('keydown', e => {
      const lado = {ArrowLeft:-1, ArrowRight:1}[e.key];
      e.stopPropagation();
      if (!lado || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault(); ir(lado * sentido());
    });
    cx.addEventListener('cancel', e => { e.preventDefault(); sair(); });
    let foraDela = false;
    cx.addEventListener('pointerdown', e => { foraDela = modo === 'rever' && e.target === cx; });
    cx.addEventListener('click', e => { if (foraDela && e.target === cx) fechar(); });

    /* As três linhas de hoje, para quando a página da versão nova não chegou. Fora do português elas vêm em inglês. */
    function notas(d) {
      const pt = /^pt/i.test(lingua()) && Array.isArray(d.novidades_pt) && d.novidades_pt.length, textos = pt ? d.novidades_pt : d.novidades;
      return (Array.isArray(textos) ? textos : []).filter(t => typeof t === 'string' && t.trim()).slice(0, 3).map(t => t.slice(0, 130));
    }
    function encher(d, versao) {
      dados = d;
      paginas = [...(d?.versoes || [])].reverse();
      const instaladas = paginas.length;
      if (d?.pacote?.itens) paginas.push({...d.pacote, nova:true});
      else if (aviso) paginas.push({versao:aviso.publicada, notas:notas(aviso), nova:true});
      i = aviso ? paginas.length - 1 : paginas.findIndex(p => p.versao === (versao || d.instalada));
      if (i < 0) i = instaladas - 1;
      mostrar(); contar();
    }
    function falhar(tentar) {
      const p = el('p', 'rv-txt', frase('O app não respondeu.'));
      p.setAttribute('role', 'alert');
      cx.removeAttribute('aria-busy'); cx.classList.remove('rv-cheia');
      corpo.replaceChildren(p, botao('rv-sec', 'Tentar de novo', () => { esperar(); tentar(); }));
    }
    function esperar() { corpo.replaceChildren(); cx.classList.add('rv-cheia'); cx.setAttribute('aria-busy', 'true'); }
    function abrir() {
      document.body.append(cx);
      if (modo === 'rever') { cx.showModal(); corpo.focus({preventScroll:true}); }
      else {
        cx.setAttribute('open', '');
        // GUARDA: o leitor de tela só anuncia o que muda dentro de uma região que já estava na página.
        setTimeout(() => titulo.replaceChildren(...titulo.childNodes), 120);
      }
      document.addEventListener('keydown', escapar, true);
      requestAnimationFrame(() => requestAnimationFrame(() => { if (janela?.cx === cx) cx.classList.add('vis'); }));
      janela = {cx, fechar}; fechada = fim;
      contar();
    }

    const bts = achar('.rv-bts'), lado = achar('.rv-pe-txt');
    if (aviso) {
      const agora = typeof window.radaiAtualizarAgora === 'function' && !aviso.alterada;
      bts.append(botao('rv-sec', 'Depois', depois));
      if (agora) {
        bts.append(botao('rv-pri', 'Atualizar', () => { fechar(); window.radaiAtualizarAgora(); }));
        lado.append(el('p', 'rv-txt', frase('O app fecha, o código é remontado nesta estação, numa janela do Windows, e o app reabre sozinho, com a sua configuração.')));
      } else if (aviso.link) bts.append(link('rv-pri', aviso.alterada ? 'Ver no GitHub' : 'Baixar o instalador mais recente', aviso.link));
      if (aviso.alterada) lado.append(el('p', 'rv-txt', frase(@M_ALTERADA@)));
      if (agora && aviso.link) { const p = el('p', 'rv-man'); p.append(link('', 'Baixar o instalador mais recente', aviso.link)); achar('.rv-pe').append(p); }
    } else bts.append(botao(modo === 'chegou' ? 'rv-pri' : 'rv-sec', modo === 'chegou' ? 'Entendi' : 'Fechar', fechar));
    return {abrir, encher, falhar, esperar, imagens};
  }

  let revendo, chegando, avisando;
  const rever = versao => revendo ||= (async () => {
    if (janela) { janela.fechar(); await fechada; }
    const j = criar('rever'), carregar = () => ler().then(d => d.versoes.length ? j.encher(d, versao) : j.falhar(carregar), () => j.falhar(carregar));
    j.esperar(); j.abrir(); carregar();
    return fechada;
  })().finally(() => { revendo = null; });
  /* Quem abre sozinha já abre com as imagens no lugar, e olha de novo se a tela continua livre. */
  async function abrirSozinha(modo, dados, aviso) {
    await guiaPassou(dados); await ate(livre);
    const j = criar(modo, aviso);
    j.encher(dados); await j.imagens(); await ate(livre);
    if (modo === 'chegou' && vista) return;
    j.abrir();
    return fechada;
  }
  const chegou = dados => chegando ||= abrirSozinha('chegou', dados);
  const avisar = d => avisando ||= (async () => {
    const limite = performance.now() + 13000;
    let dados = await ler().catch(() => null);
    while (dados?.pacote?.buscando && performance.now() < limite) { await pausa(500); dados = await ler().catch(() => null); }
    if (dados?.momento === 'chegou') return;
    return abrirSozinha('aviso', dados, d);
  })().finally(() => { avisando = null; });

  const primeira = emCasa ? ler().catch(() => null) : null;
  primeira?.then(d => { if (d?.momento === 'chegou') chegou(d); });
  /* A dica do avatar espera aqui a vez dela. Volta falso quando ela deve ficar para a próxima ida à tela inicial. */
  async function vez() {
    const d = await (primeira || ler().catch(() => null));
    if (d?.momento === 'chegou') { if (!emCasa) return false; await chegou(d); }
    await avisando; await fechada;
    return !saindo && livre();
  }
  document.addEventListener('input', () => { digitou = performance.now(); }, true);
  document.addEventListener('click', e => { const b = e.target.closest?.('[data-radai-novidades]'); if (b) rever(b.dataset.radaiNovidades); });
  window.radaiNovidades = {vez, abrir:({modo, versao, aviso} = {}) => modo === 'aviso' ? avisar(aviso) : modo === 'chegou' ? ler().then(chegou) : rever(versao)};
})();
