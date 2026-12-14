/* The Forge: landing page, catálogo de imagens, projetos e roteamento. A Forja (editor) mora em forja.js. */
(function () {
  'use strict';
  const limpos = (...f) => f.flat(Infinity).filter((x) => x != null && x !== false);
  const app = document.getElementById('app');
  let estado = null, forjaAtual = null, indiceCache = null;

  // ------------------------------------------------------------ utilidades
  function h(tag, attrs, ...filhos) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === 'class') el.className = v;
      else if (k === 'html') el.innerHTML = v;
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? '' : v);
    }
    for (const f of filhos.flat(Infinity)) if (f != null && f !== false) el.append(f instanceof Node ? f : document.createTextNode(String(f)));
    return el;
  }
  const svgNS = 'http://www.w3.org/2000/svg';
  function s(tag, attrs, ...filhos) {
    const el = document.createElementNS(svgNS, tag);
    for (const [k, v] of Object.entries(attrs || {})) el.setAttribute(k, v);
    for (const f of filhos.flat()) if (f) el.append(f);
    return el;
  }
  const icone = (d, extra = '') => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"${extra}><path d="${d}"/></svg>`;
  const ICONES = {
    novo: 'M12 5v14M5 12h14M4 4h16v16H4z', carregar: 'M4 7h6l2 2h8v10H4zM12 12v5M9.5 14.5 12 17l2.5-2.5',
    imagens: 'M3 5h18v14H3zM3 15l5-5 4 4 3-3 6 6M15.5 8.5h.01', seta: 'M5 12h14M13 6l6 6-6 6',
    gpu: 'M4 7h16v10H4zM8 7V4M12 7V4M16 7V4M8 20v-3M12 20v-3M16 20v-3M8 10h8v4H8z', voltar: 'M19 12H5M11 6l-6 6 6 6',
    forja: 'M4 16L16 4l4 4L8 20H4zM14 6l4 4', baixar: 'M12 4v11M7 10l5 5 5-5M5 20h14',
  };
  async function api(caminho, opcoes) {
    const r = await fetch('/api/' + caminho, opcoes);
    const tipo = r.headers.get('Content-Type') || '';
    const corpo = tipo.includes('json') ? await r.json() : await r.text();
    if (!r.ok) throw new Error((corpo && corpo.erro) || r.statusText);
    return corpo;
  }
  const fmt = (n, d = 0) => n == null ? '—' : Number(n).toLocaleString('pt-BR', { maximumFractionDigits: d, minimumFractionDigits: d });
  const NOMES_TOPO = { cranio: 'Crânio', pescoco: 'Pescoço', torax: 'Tórax', abdome: 'Abdome', pelve: 'Pelve', membros_inferiores: 'Membros inferiores', corpo_inteiro: 'Corpo inteiro', coluna: 'Coluna' };
  const NOMES_ESTADO = { vazio: 'Vazio', rascunho_ia: 'Rascunho de IA', em_edicao: 'Em edição', revisado: 'Revisado', duvida: 'Dúvida', descartado: 'Descartado' };
  const CLASSE_ESTADO = { revisado: 'ok', duvida: 'alerta', descartado: 'erro', em_edicao: 'alerta', rascunho_ia: '', vazio: '' };

  // ------------------------------------------------------------ órbitas (arte da landing)
  const ORBITAS = [
    { d: 'M856 134 C712 149 616 197 734 271 C870 355 1138 435 1370 466 C1502 485 1515 418 1430 377', dur: 18, atraso: -5, cor: 'gelo', traco: '#8fdfff' },
    { d: 'M1222 301 C1355 348 1556 390 1608 362 C1630 346 1550 302 1462 281', dur: 14, atraso: -8, cor: 'violeta', traco: '#baa8ff' },
    { d: 'M879 347 C1025 423 1285 532 1572 557 C1698 575 1811 584 1916 584', dur: 23, atraso: -12, cor: 'ouro', traco: '#edcf9c' },
  ];
  function orbitas() {
    const caixa = h('div', { class: 'orbitas', 'aria-hidden': 'true', 'data-rodando': 'true' });
    const svg = s('svg', { viewBox: '0 0 1916 821', preserveAspectRatio: 'none', focusable: 'false' });
    const defs = s('defs');
    for (const [nome, cor] of [['gelo', '#76d5ff'], ['violeta', '#b8a0ff'], ['ouro', '#f2d4a1']]) {
      defs.append(s('radialGradient', { id: 'fo-' + nome },
        s('stop', { 'stop-color': cor, 'stop-opacity': '.65' }), s('stop', { offset: '.22', 'stop-color': cor, 'stop-opacity': '.22' }),
        s('stop', { offset: '1', 'stop-color': cor, 'stop-opacity': '0' })));
    }
    defs.append(s('linearGradient', { id: 'fo-feixe' },
      s('stop', { 'stop-color': '#70d2ff', 'stop-opacity': '0' }), s('stop', { offset: '.35', 'stop-color': '#7ecaff', 'stop-opacity': '.48' }),
      s('stop', { offset: '.7', 'stop-color': '#b9a2ff', 'stop-opacity': '.4' }), s('stop', { offset: '1', 'stop-color': '#efd6a8', 'stop-opacity': '0' })));
    svg.append(defs);
    svg.append(s('g', { class: 'orbita-ambiente' },
      s('ellipse', { cx: 1460, cy: 320, rx: 350, ry: 300, fill: 'url(#fo-gelo)', opacity: '.12' }),
      s('ellipse', { cx: 1240, cy: 520, rx: 310, ry: 160, fill: 'url(#fo-violeta)', opacity: '.16' })));
    ORBITAS.forEach((o, i) => {
      const g = s('g');
      g.append(s('path', { d: o.d, stroke: 'url(#fo-feixe)', fill: 'none', 'stroke-width': '1.2' }));
      const rastro = s('path', { class: 'orbita-rastro', d: o.d, pathLength: '1000', stroke: o.traco, 'stroke-width': '1.8', 'stroke-linecap': 'round', 'stroke-dasharray': '70 930', fill: 'none',
        style: `animation-duration:${o.dur}s;animation-delay:${o.atraso}s` });
      rastro.append(s('animate', { attributeName: 'stroke-dashoffset', from: '70', to: '-930', dur: o.dur + 's', begin: o.atraso + 's', repeatCount: 'indefinite' }));
      const viajante = s('g', { class: 'orbita-viajante', style: `animation-duration:${o.dur}s;animation-delay:${o.atraso}s` });
      viajante.append(s('animateMotion', { path: o.d, dur: o.dur + 's', begin: o.atraso + 's', repeatCount: 'indefinite', calcMode: 'linear' }),
        s('circle', { r: i === 1 ? 22 : 29, fill: `url(#fo-${o.cor})` }), s('circle', { r: 3, fill: '#f6f9ff' }),
        s('path', { d: 'M-13 0H13M0-7V7', stroke: '#e8f4ff', 'stroke-width': '.7', opacity: '.65' }));
      g.append(rastro, viajante);
      svg.append(g);
    });
    svg.append(s('g', { class: 'orbita-faisca' },
      s('circle', { cx: 880, cy: 344, r: 48, fill: 'url(#fo-gelo)' }), s('circle', { cx: 1370, cy: 468, r: 42, fill: 'url(#fo-gelo)' })));
    svg.append(s('g', { class: 'orbita-faisca orbita-faisca-ouro' },
      s('circle', { cx: 1572, cy: 557, r: 38, fill: 'url(#fo-ouro)' }), s('circle', { cx: 1072, cy: 414, r: 38, fill: 'url(#fo-violeta)' })));
    caixa.append(svg);
    // GUARDA: o viewBox acompanha o object-fit:cover e o object-position da imagem; sem isso as órbitas descolam dos anéis.
    const ajustar = () => {
      const pai = caixa.parentElement; if (!pai) return;
      const { width, height } = pai.getBoundingClientRect(); if (!width || !height) return;
      const esc = Math.max(width / 1916, height / 821), lw = width / esc, lh = height / esc;
      svg.setAttribute('viewBox', `${(1916 - lw) * 0.62} ${(821 - lh) / 2} ${lw} ${lh}`);
    };
    const obs = new ResizeObserver(ajustar);
    requestAnimationFrame(() => { ajustar(); if (caixa.parentElement) obs.observe(caixa.parentElement); });
    const pausado = () => localStorage.getItem('forge.orbitas-pausadas') === 'true';
    const aplicar = () => { const rodar = !pausado() && !document.hidden; caixa.dataset.rodando = rodar; rodar ? svg.unpauseAnimations() : svg.pauseAnimations(); };
    document.addEventListener('visibilitychange', aplicar);
    caixa.alternar = () => { localStorage.setItem('forge.orbitas-pausadas', String(!pausado())); aplicar(); return pausado(); };
    caixa.pausado = pausado;
    requestAnimationFrame(aplicar);
    return caixa;
  }

  // ------------------------------------------------------------ topo e rodapé
  function topo(atual) {
    const ls = estado && estado.local_suite;
    return h('header', { class: 'topo' },
      h('a', { class: 'marca', href: '#/', html: '<img src="img/icone.svg" alt="" width="24" height="24">THE FORGE' }),
      h('nav', {},
        h('a', { href: '#/projetos', 'aria-current': atual === 'projetos' ? 'page' : null }, 'Projetos'),
        h('a', { href: '#/acervo', 'aria-current': atual === 'acervo' ? 'page' : null }, 'Imagens'),
        h('a', { href: '#/gpu', 'aria-current': atual === 'gpu' ? 'page' : null }, 'GPU na nuvem')),
      h('div', { class: 'estado' },
        h('span', { class: 'chip ' + (ls ? 'ok' : 'alerta'), title: ls ? 'Local Suite instalada: lotes de segmentação aberta disponíveis' : 'Instale a Local Suite para rodar lotes de segmentação' }, ls ? 'Local Suite' : 'Local Suite ausente'),
        h('span', { class: 'chip liso' }, 'v' + (estado ? estado.versao : '…'))));
  }
  function rodape(orb) {
    const botao = orb ? h('button', { onclick: (e) => { e.target.textContent = orb.alternar() ? 'Retomar animação' : 'Pausar animação'; } }, orb.pausado() ? 'Retomar animação' : 'Pausar animação') : null;
    return h('footer', { class: 'rodape-pagina' },
      h('span', {}, h('strong', {}, 'Toda saída de IA é rascunho sujeito a revisão médica.'), ' Nada aqui substitui o julgamento clínico.'),
      h('span', {}, 'Roda no seu computador. As imagens não saem dele.'),
      h('span', {}, 'Tipografia Anton (SIL OFL 1.1).'), botao);
  }

  // ------------------------------------------------------------ landing
  async function landing() {
    const orb = orbitas();
    const raiz = h('div', { class: 'landing' },
      h('img', { class: 'heroi-arte', src: 'img/forge-hero.png', alt: '', decoding: 'async' }),
      h('div', { class: 'heroi-sombra' }), orb, topo('inicio'),
      h('section', { class: 'heroi' },
        h('div', {},
          h('div', { class: 'sobrelinha' }, 'Ecossistema Radioterapia.ai · roda no seu computador'),
          h('h1', {}, h('small', {}, 'Radioterapia.ai'), 'The Forge'),
          h('p', { class: 'lead' }, 'Monte a coorte, desenhe as estruturas e treine o seu próprio modelo de contorno. ',
            'Use bibliotecas de TC de uso livre ou as imagens do seu serviço, com a procedência de cada rótulo registrada.')),
        h('div', { class: 'acoes' },
          cartaoAcao('#/novo', ICONES.novo, 'Comece do zero', 'Novo projeto', 'Escolha a estrutura, a licença do modelo e de quais acervos as imagens podem vir.'),
          cartaoAcao('#/projetos', ICONES.carregar, 'Continue de onde parou', 'Carregar projeto em curso', 'Abra a coorte, veja o que falta revisar e siga na Forja.'),
          cartaoAcao('#/acervo', ICONES.imagens, 'Bibliotecas indexadas', 'Ver imagens disponíveis', 'Filtre por contraste, modalidade, topografia, espessura de corte e licença.'))),
      h('section', { class: 'secao', id: 'projetos' },
        h('div', { class: 'secao-cab' }, h('h2', {}, 'Projetos e versões'), h('p', {}, 'Cada coorte, com a versão e a procedência dos dados.'),
          h('a', { class: 'botao fantasma direita', href: '#/gpu', html: icone(ICONES.gpu) + 'Como treinar numa GPU alugada' })),
        h('div', { class: 'grade-projetos', id: 'grade' }, h('div', { class: 'vazio' }, 'Carregando projetos…'))),
      rodape(orb));
    montar(raiz);
    try { preencherProjetos(document.getElementById('grade'), await api('projetos')); }
    catch (e) { document.getElementById('grade').replaceChildren(...limpos(h('div', { class: 'vazio' }, 'Falha ao ler os projetos: ' + e.message))); }
  }
  function cartaoAcao(href, d, sobre, titulo, texto) {
    return h('a', { class: 'acao', href },
      h('div', { class: 'topo-card', html: icone(d) + `<span>${sobre}</span>` + `<span class="seta">${icone(ICONES.seta)}</span>` }),
      h('h2', {}, titulo), h('p', {}, texto));
  }
  function preencherProjetos(grade, lista) {
    grade.replaceChildren(...limpos(...lista.map(cartaoProjeto)));
    if (!lista.length) grade.append(h('div', { class: 'vazio' }, 'Nenhum projeto ainda.'));
  }
  function cartaoProjeto(p) {
    if (p.erro) return h('article', { class: 'projeto' }, h('h3', {}, p.nome), h('p', { class: 'descricao' }, 'Erro: ' + p.erro));
    const chips = [];
    if (p.editavel) {
      if (p.sala_limpa) chips.push(h('span', { class: 'chip ok', title: 'O servidor recusa abrir pré-rótulos e coortes antigas neste projeto' }, 'Sala limpa'));
    } else chips.push(h('span', { class: 'chip' }, p.estado || 'somente leitura'));
    if (p.licenca_alvo) chips.push(h('span', { class: 'chip liso', title: 'Licença pretendida para o modelo' }, p.licenca_alvo));
    const corpo = [
      h('div', { class: 'projeto-cab' }, h('h3', {}, p.nome), h('span', { class: 'versao' }, 'v' + (p.versao || '?'))),
      h('p', { class: 'estrutura' }, p.estrutura || ''),
      h('div', { class: 'chips' }, chips),
      h('p', { class: 'descricao' }, p.descricao || '')];
    if (p.editavel) {
      const meta = p.meta || Math.max(p.casos, 1);
      corpo.push(h('div', {}, h('div', { class: 'barra' }, h('i', { style: `width:${Math.min(100, 100 * p.revisados / meta).toFixed(1)}%` })),
        h('div', { class: 'barra-legenda' }, h('span', {}, `${p.revisados} revisados de ${meta}`), h('span', {}, `${p.casos} na coorte · ${p.rascunhos} em rascunho`))));
      corpo.push(h('div', { class: 'rodape' }, h('a', { class: 'botao primario', href: '#/projeto/' + p.id }, 'Abrir projeto'),
        h('a', { class: 'botao', href: '#/acervo?projeto=' + p.id }, 'Adicionar imagens')));
    } else {
      corpo.push(h('div', { class: 'legenda-leitura' }, h('b', {}, `${fmt(p.casos)} TCs`), h('span', {}, p.procedencia || '')));
    }
    return h('article', { class: 'projeto' + (p.editavel ? ' editavel' : '') }, corpo);
  }

  // ------------------------------------------------------------ projetos
  async function paginaProjetos() {
    const grade = h('div', { class: 'grade-projetos' }, h('div', { class: 'vazio' }, 'Carregando…'));
    montar(h('div', {}, topo('projetos'), h('main', { class: 'pagina' },
      h('h1', {}, 'Projetos'), h('p', { class: 'lead' }, 'Os projetos editáveis abrem na Forja. As coortes antigas ficam visíveis, somente para leitura.'),
      h('div', { style: 'margin-bottom:18px' }, h('a', { class: 'botao primario', href: '#/novo', html: icone(ICONES.novo) + 'Novo projeto' })), grade), rodape()));
    try { const l = await api('projetos'); l.sort((a, b) => (b.editavel === true) - (a.editavel === true)); preencherProjetos(grade, l); }
    catch (e) { grade.replaceChildren(...limpos(h('div', { class: 'vazio' }, e.message))); }
  }

  async function paginaProjeto(pid) {
    const main = h('main', { class: 'pagina' }, h('div', { class: 'vazio' }, 'Carregando…'));
    montar(h('div', {}, topo('projetos'), main, rodape()));
    let p;
    try { p = await api('projeto/' + encodeURIComponent(pid)); } catch (e) { main.replaceChildren(...limpos(h('div', { class: 'vazio' }, e.message))); return; }
    if (!p.editavel) { main.replaceChildren(...limpos(h('h1', {}, p.nome), h('p', { class: 'lead' }, p.descricao || ''), h('p', {}, 'Coorte somente leitura.'))); return; }
    const linhas = p.casos.map((c) => h('tr', {},
      h('td', {}, h('b', {}, c.id)), h('td', {}, c.acervo),
      h('td', {}, h('span', { class: 'chip ' + (CLASSE_ESTADO[c.estado] || '') }, NOMES_ESTADO[c.estado] || c.estado)),
      h('td', {}, c.revisor || ''), h('td', {}, c.fim ? new Date(c.fim).toLocaleString('pt-BR') : ''),
      h('td', {}, h('a', { class: 'botao', href: `#/forja/${encodeURIComponent(pid)}/${encodeURIComponent(c.id)}`, html: icone(ICONES.forja) + 'Abrir na Forja' }))));
    const proxima = p.casos.find((c) => !['revisado', 'descartado'].includes(c.estado));
    const painelLote = h('div', { class: 'painel', style: 'margin-bottom:16px;display:flex;align-items:center;gap:14px;flex-wrap:wrap' }, 'Lendo as guias…');
    let espera = null;
    const atualizarLote = async () => {
      if (!document.body.contains(painelLote)) { clearInterval(espera); return; }
      let L; try { L = await api(`projeto/${encodeURIComponent(pid)}/lote`); } catch (e) { painelLote.replaceChildren(e.message); return; }
      const pr = L.progresso || {}, pct = L.rodando && pr.total ? 100 * pr.feitos / pr.total : 0;
      painelLote.replaceChildren(...limpos(
        h('div', { style: 'flex:1;min-width:260px' }, h('b', {}, 'Lote da Local Suite'), ` · ${(L.etapas || [L.motor]).join(' → ')}`,
          h('div', { style: 'color:var(--tx-3);font-size:12.5px' }, L.rodando ? `Rodando: ${pr.feitos} de ${pr.total}${pr.atual ? ' · agora ' + pr.atual : ''}` :
            L.pendentes ? `${L.pendentes} casos com etapa pendente (${L.tarefas} tarefas).` : 'Todos os casos têm as etapas do lote.', pr.falhas && pr.falhas.length ? ` ${pr.falhas.length} falhas no último lote.` : ''),
          L.rodando ? h('div', { class: 'barra', style: 'margin-top:6px' }, h('i', { style: `width:${pct.toFixed(1)}%` })) : null),
        h('button', { class: 'botao', type: 'button', disabled: L.rodando || !L.pendentes || !L.local_suite,
          title: L.local_suite ? 'Roda as etapas na CPU, com os modelos abertos da Local Suite' : 'Instale a Local Suite para rodar lotes',
          onclick: async () => { try { await api(`projeto/${encodeURIComponent(pid)}/lote`, { method: 'POST' }); atualizarLote(); } catch (e) { alert(e.message); } } },
          L.rodando ? 'Rodando…' : `Rodar o lote em ${L.pendentes} casos`)));
      if (L.rodando && !espera) espera = setInterval(atualizarLote, 3000);
      if (!L.rodando && espera) { clearInterval(espera); espera = null; }
    };
    requestAnimationFrame(atualizarLote);
    main.replaceChildren(...limpos(
      h('a', { class: 'botao fantasma', href: '#/projetos', html: icone(ICONES.voltar) + 'Projetos', style: 'margin-bottom:14px' }),
      h('div', { class: 'projeto-cab', style: 'gap:14px;align-items:center' }, h('h1', {}, p.nome), h('span', { class: 'versao', style: 'font-size:15px' }, 'v' + p.versao)),
      h('p', { class: 'lead' }, p.descricao),
      h('div', { class: 'chips', style: 'margin-bottom:18px' },
        p.sala_limpa ? h('span', { class: 'chip ok' }, `Sala limpa: ${p.fontes_proibidas.length} fontes bloqueadas`) : null,
        h('span', { class: 'chip liso' }, p.estrutura), h('span', { class: 'chip liso' }, 'Licença alvo: ' + p.licenca_alvo),
        h('span', { class: 'chip liso' }, 'Acervos: ' + (p.acervos_permitidos.join(', ') || 'todos')),
        ...p.guias.map((g) => h('span', { class: 'chip liso', title: g.fonte }, 'Guia: ' + g.nome))),
      h('div', { style: 'display:flex;gap:8px;margin-bottom:16px' },
        proxima ? h('a', { class: 'botao primario', href: `#/forja/${encodeURIComponent(pid)}/${encodeURIComponent(proxima.id)}`, html: icone(ICONES.forja) + 'Continuar em ' + proxima.id }) : null,
        h('a', { class: 'botao', href: '#/acervo?projeto=' + encodeURIComponent(pid), html: icone(ICONES.imagens) + 'Adicionar imagens' })),
      painelLote,
      h('div', { class: 'painel', style: 'padding:6px 10px' },
        h('table', { class: 'tabela' }, h('thead', {}, h('tr', {}, ['Caso', 'Acervo', 'Estado', 'Revisor', 'Quando', ''].map((t) => h('th', { style: 'top:0' }, t)))),
          h('tbody', {}, linhas.length ? linhas : h('tr', {}, h('td', { colspan: 6, class: 'vazio' }, 'Nenhuma imagem ainda. Adicione pelo catálogo.')))))));
  }

  async function paginaNovo() {
    const main = h('main', { class: 'pagina' }, h('h1', {}, 'Novo projeto'), h('div', { class: 'vazio' }, 'Lendo o catálogo de imagens e de modelos…'));
    montar(h('div', {}, topo('projetos'), main, rodape()));
    let indice, modelos;
    try {
      [indice, modelos] = await Promise.all([indiceCache || api('acervo/indice'), api('modelos')]);
      indiceCache = indice;
    } catch (e) { main.replaceChildren(...limpos(h('h1', {}, 'Novo projeto'), h('div', { class: 'vazio' }, e.message))); return; }
    const acervos = (estado && estado.acervos) || [];
    const est = { filtros: {}, faixa: { esp_max: null, idade_min: null, idade_max: null, hu_min: null }, busca: '', estrutura: '', estrutura_ml: null };
    const permitidos = new Set(acervos.map((a) => a.id));
    const instalados = modelos.filter((m) => m.instalado);
    const estruturas = [...new Set(indice.imagens.flatMap((i) => Object.keys(i.volumes_ml || {})))].sort();

    // ---- 1. o que vai ser desenhado
    const licenca = h('select', { name: 'licenca_alvo', onchange: () => desenharModelos() },
      ['Apache-2.0', 'MIT', 'CC BY 4.0', 'CC BY-SA 4.0', 'Pesquisa não comercial'].map((l) => h('option', {}, l)));
    const meta = h('input', { type: 'number', name: 'meta_casos', value: 30, min: 1, oninput: () => atualizarContagem(true) });
    const sec1 = h('fieldset', { class: 'secao inteira' }, h('legend', {}, '1 · O que vai ser desenhado'),
      h('div', { class: 'form-grade' },
        h('label', {}, 'Nome do projeto', h('input', { type: 'text', name: 'nome', required: true, placeholder: 'Ex.: Plexo braquial livre' })),
        h('label', {}, 'Estrutura', h('input', { type: 'text', name: 'estrutura', placeholder: 'Ex.: Plexo braquial direito' })),
        h('label', {}, 'Nome da camada desenhada', h('input', { type: 'text', name: 'rotulo', value: 'Estrutura' })),
        h('label', {}, 'Cor', h('input', { type: 'color', name: 'cor', value: '#ff3b3b', style: 'width:64px;height:34px;padding:0;border:0;background:none' })),
        h('label', {}, 'Licença pretendida para o modelo', licenca),
        h('label', {}, 'Meta de casos revisados', meta),
        h('label', { class: 'inteira' }, 'Descrição', h('textarea', { name: 'descricao', placeholder: 'O que o modelo vai contornar, em que TC, com que protocolo.' }))));

    // ---- 2. chaves do acervo
    const facetasBox = h('div', {}), contagem = h('div', { class: 'contagem' }), amostraN = h('input', { type: 'number', min: 0, value: 0, style: 'width:90px' });
    const semente = h('input', { type: 'number', min: 1, value: 1, style: 'width:70px' });
    const regiao = h('select', {}, h('option', { value: '' }, 'TC inteira'), estruturas.map((e) => h('option', { value: e, selected: e === 'heart' }, e)));
    let amostraTocada = false;
    amostraN.addEventListener('input', () => { amostraTocada = true; atualizarContagem(); });
    semente.addEventListener('input', () => atualizarContagem());
    const filtrados = () => indice.imagens.filter((i) => permitidos.has(i.acervo) && passaFiltro(i, est));
    function desenharFacetas() {
      facetasBox.replaceChildren(...limpos(
        h('div', { class: 'filtro' }, h('h4', {}, 'Acervos permitidos'), h('div', { class: 'opcoes' }, acervos.map((a) => h('button', {
          class: 'opcao', type: 'button', 'aria-pressed': String(permitidos.has(a.id)), title: a.licenca,
          onclick: () => { permitidos.has(a.id) ? permitidos.delete(a.id) : permitidos.add(a.id); atualizarContagem(); } }, a.nome)))),
        ...FACETAS.filter(([k]) => !['acervo', 'licenca'].includes(k)).map(([k, titulo, f]) => {
          const cont = new Map();
          for (const i of indice.imagens) if (permitidos.has(i.acervo) && passaFiltro(i, est, k)) for (const v of f(i)) cont.set(v, (cont.get(v) || 0) + 1);
          const todos = new Set([...cont.keys(), ...(est.filtros[k] || [])]);
          if (todos.size < 2 && !(est.filtros[k] && est.filtros[k].size)) return null;
          return h('div', { class: 'filtro' }, h('h4', {}, titulo), h('div', { class: 'opcoes' },
            [...todos].sort((a, b) => (cont.get(b) || 0) - (cont.get(a) || 0)).map((v) => h('button', {
              class: 'opcao', type: 'button', 'aria-pressed': String(!!(est.filtros[k] && est.filtros[k].has(v))),
              onclick: () => { est.filtros[k] = est.filtros[k] || new Set(); est.filtros[k].has(v) ? est.filtros[k].delete(v) : est.filtros[k].add(v); atualizarContagem(); },
            }, ROTULOS_VALOR[v] || v, h('span', { class: 'n' }, cont.get(v) || 0)))));
        }),
        h('div', { class: 'filtro' }, h('h4', {}, 'Faixas'), h('div', { class: 'faixas' },
          [['Corte até (mm)', 'esp_max', 0.1], ['Idade mínima', 'idade_min', 1], ['Idade máxima', 'idade_max', 1], ['HU aorta mínima', 'hu_min', 10]].map(([r, k, passo]) =>
            h('label', { class: 'faixa' }, h('span', {}, r), h('input', { type: 'number', step: passo, value: est.faixa[k] ?? '',
              onchange: (e) => { est.faixa[k] = e.target.value === '' ? null : Number(e.target.value); atualizarContagem(); } }))),
          h('label', { class: 'faixa' }, h('span', {}, 'Estrutura no campo'),
            h('select', { onchange: (e) => { est.estrutura = e.target.value; atualizarContagem(); } }, h('option', { value: '' }, 'qualquer'),
              estruturas.map((e) => h('option', { value: e, selected: e === est.estrutura }, e)))),
          h('label', { class: 'faixa' }, h('span', {}, 'com pelo menos (ml)'), h('input', { type: 'number', step: 10, value: est.estrutura_ml ?? '',
            onchange: (e) => { est.estrutura_ml = e.target.value === '' ? null : Number(e.target.value); atualizarContagem(); } }))))));
    }
    function amostra(lista) {
      const n = Math.max(0, Math.min(Number(amostraN.value) || 0, lista.length));
      let a = (Number(semente.value) || 1) >>> 0;
      const rnd = () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
      const ids = lista.map((i) => i).sort((x, y) => (x.id < y.id ? -1 : 1));
      for (let i = ids.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [ids[i], ids[j]] = [ids[j], ids[i]]; }
      return ids.slice(0, n);
    }
    function atualizarContagem(soMeta) {
      if (!soMeta) desenharFacetas();
      const lista = filtrados();
      if (!amostraTocada) amostraN.value = Math.min(Number(meta.value) || 0, lista.length);
      const sorteio = amostra(lista);
      contagem.replaceChildren(...limpos(h('b', {}, fmt(lista.length)), ` imagens passam nas chaves, de ${fmt(indice.total)} no índice. `,
        sorteio.length ? h('span', { style: 'color:var(--tx-3)' }, 'Primeiras do sorteio: ' + sorteio.slice(0, 8).map((i) => i.id).join(', ') + (sorteio.length > 8 ? '…' : '')) : null));
    }
    const sec2 = h('fieldset', { class: 'secao inteira' }, h('legend', {}, '2 · Imagens: as chaves para abrir o acervo'),
      h('p', { class: 'ajuda' }, 'Cada chave vem do índice dos acervos. O contraste é estimado pela HU mediana da aorta; a topografia, pelo volume das estruturas do TotalSegmentator. As chaves ficam gravadas no projeto, para refazer a seleção.'),
      facetasBox, contagem,
      h('div', { class: 'linha-acoes' }, h('label', { class: 'faixa' }, h('span', {}, 'Começar com'), amostraN, h('span', {}, 'imagens sorteadas, semente'), semente),
        h('label', { class: 'faixa' }, h('span', {}, 'Região de trabalho (recorte)'), regiao)));

    // ---- 3. ponto de partida e reaproveitamento de pesos publicados
    const modoPartida = h('div', { class: 'opcoes' }), modelosBox = h('div', {}), guiasBox = h('div', { class: 'opcoes' });
    let partida = 'vazio', modeloSel = '', rotulosSel = new Set(), ajusteFino = false;
    const guiasSel = new Set();
    // guia só orienta; rascunho e ajuste fino fazem do modelo novo um derivado, e CC BY-SA exige derivado CC BY-SA
    const serveAqui = (m, guia) => licenca.value === 'Pesquisa não comercial' ||
      (m.serve_aberto && (guia || m.classe !== 'compartilha_igual' || licenca.value === 'CC BY-SA 4.0'));
    function chipLicenca(m) { return h('span', { class: 'chip ' + (serveAqui(m) ? (m.classe === 'aberta' ? 'ok' : 'alerta') : 'erro'), title: m.nota }, m.licenca_pesos.split(/[,;]|\.\s/)[0]); }
    function desenharModelos() {
      modoPartida.replaceChildren(...[['vazio', 'Desenho do zero, sobre as guias'], ['modelo', 'Rascunho de um modelo aberto já publicado']].map(([v, t]) =>
        h('button', { class: 'opcao', type: 'button', 'aria-pressed': String(partida === v), onclick: () => { partida = v; desenharModelos(); } }, t)));
      guiasBox.replaceChildren(...instalados.map((m) => h('button', { class: 'opcao', type: 'button', 'aria-pressed': String(guiasSel.has(m.id)), disabled: !serveAqui(m, true),
        title: `${m.nota} ${Object.keys(m.rotulos).length} rótulos.`, onclick: () => { guiasSel.has(m.id) ? guiasSel.delete(m.id) : guiasSel.add(m.id); desenharModelos(); } },
        m.nome, h('span', { class: 'n' }, m.regiao))));
      const m = instalados.find((x) => x.id === modeloSel);
      modelosBox.replaceChildren(...limpos(partida !== 'modelo' ? h('p', { class: 'ajuda' }, 'Sem rascunho: a pessoa desenha sobre a TC e as guias. É o caminho para estruturas que nenhum modelo aberto contorna.') : [
        h('label', { class: 'faixa' }, h('span', {}, 'Modelo'), h('select', { onchange: (e) => { modeloSel = e.target.value; rotulosSel = new Set(); desenharModelos(); } },
          h('option', { value: '' }, 'escolha…'),
          instalados.map((x) => h('option', { value: x.id, selected: x.id === modeloSel, disabled: !serveAqui(x) }, `${x.nome} · ${x.licenca_pesos.split(/[,;]|\.\s/)[0]}${serveAqui(x) ? '' : ' (não serve a esta licença)'}`)))),
        m ? h('div', { class: 'linha-acoes' }, chipLicenca(m), h('span', { class: 'ajuda' }, m.nota)) : null,
        m ? h('div', { class: 'filtro' }, h('h4', {}, 'Rótulos que viram o rascunho'), h('div', { class: 'opcoes rotulos' },
          Object.entries(m.rotulos).sort((a, b) => Number(a[0]) - Number(b[0])).map(([k, v]) => h('button', { class: 'opcao', type: 'button', 'aria-pressed': String(rotulosSel.has(k)),
            onclick: () => { rotulosSel.has(k) ? rotulosSel.delete(k) : rotulosSel.add(k); desenharModelos(); } }, v)))) : null,
        m ? h('label', { class: 'linha' }, h('input', { type: 'checkbox', checked: ajusteFino, onchange: (e) => { ajusteFino = e.target.checked; } }),
          'Ajuste fino a partir dos pesos deste modelo: o treino começa de onde ele parou, em vez de do zero') : null]));
    }
    const sec3 = h('fieldset', { class: 'secao inteira' }, h('legend', {}, '3 · Ponto de partida e pesos já publicados'),
      h('p', { class: 'ajuda' }, 'Estrutura que já tem pesos publicados não precisa ser redesenhada do zero: o modelo aberto entrega o rascunho, a pessoa corrige, e o treino pode partir dos pesos dele. Os modelos vêm da Local Suite instalada; a licença, do catálogo dela.'),
      modoPartida, modelosBox,
      h('div', { class: 'filtro', style: 'margin-top:12px' }, h('h4', {}, 'Guias para orientar o desenho (rodam no lote, na CPU)'), guiasBox));

    // ---- 4. sala limpa e criação
    const salaLimpa = h('input', { type: 'checkbox', checked: true });
    const form = h('form', { class: 'form painel novo' }, sec1, sec2, sec3,
      h('label', { class: 'linha inteira' }, salaLimpa, 'Sala limpa: o servidor recusa abrir pré-rótulos e coortes anteriores neste projeto'),
      h('small', { class: 'inteira' }, 'A licença do modelo depende da licença das imagens, dos pesos de partida e de tudo o que orientou o desenho. A ficha de cada caso registra o que foi consultado.'),
      h('div', { class: 'inteira' }, h('button', { class: 'botao primario', type: 'submit' }, 'Criar projeto')));
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const f = new FormData(form);
      const corpo = Object.fromEntries([...f.entries()]);
      const lista = filtrados(), sorteio = amostra(lista);
      Object.assign(corpo, {
        acervos_permitidos: [...permitidos], sala_limpa: salaLimpa.checked,
        filtro_acervo: { chaves: Object.fromEntries(Object.entries(est.filtros).filter(([, v]) => v.size).map(([k, v]) => [k, [...v]])), faixas: est.faixa,
          estrutura_no_campo: est.estrutura ? { nome: est.estrutura, ml_minimo: est.estrutura_ml } : null },
        total_filtrado: lista.length, amostra: { n: sorteio.length, semente: Number(semente.value) || 1 },
        casos: sorteio.map((i) => ({ id: i.id, acervo: i.acervo })),
        regiao_trabalho: regiao.value ? `segmentations/${regiao.value}.nii.gz` : '',
        guias_modelos: [...guiasSel],
        partida: partida === 'modelo' ? { tipo: 'modelo', modelo: modeloSel, rotulos: [...rotulosSel] } : { tipo: 'vazio' },
        modelo_base: partida === 'modelo' && ajusteFino ? modeloSel : null,
      });
      if (partida === 'modelo' && (!modeloSel || !rotulosSel.size)) { alert('Escolha o modelo e o rótulo que vira o rascunho.'); return; }
      try { const r = await api('projetos', { method: 'POST', body: JSON.stringify(corpo) }); location.hash = '#/projeto/' + r.id; }
      catch (err) { alert(err.message); }
    });
    main.replaceChildren(...limpos(h('h1', {}, 'Novo projeto'),
      h('p', { class: 'lead' }, 'Um projeto é uma coorte: uma estrutura, um protocolo de desenho e as imagens de onde ela vem.'), form));
    desenharModelos();
    atualizarContagem();
  }

  // filtro do catálogo, o mesmo no catálogo e no Novo projeto
  function passaFiltro(i, est, ignorar) {
    for (const [k, , f, todas] of FACETAS) {
      if (k === ignorar || !est.filtros[k] || !est.filtros[k].size) continue;
      const v = f(i);
      if (todas ? ![...est.filtros[k]].every((x) => v.includes(x)) : !v.some((x) => est.filtros[k].has(x))) return false;
    }
    const fx = est.faixa;
    if (fx.esp_max != null && i.espacamento_mm[2] > fx.esp_max) return false;
    if (fx.idade_min != null && (i.idade == null || i.idade < fx.idade_min)) return false;
    if (fx.idade_max != null && (i.idade == null || i.idade > fx.idade_max)) return false;
    if (fx.hu_min != null && (i.hu_aorta == null || i.hu_aorta < fx.hu_min)) return false;
    if (est.estrutura && !((i.volumes_ml || {})[est.estrutura] >= (est.estrutura_ml || 0.001))) return false;
    if (est.busca) {
      const t = [i.id, i.estudo, i.patologia, i.local_patologia, i.equipamento, i.fabricante, (i.estruturas_marcadoras || []).join(' ')].join(' ').toLowerCase();
      if (!est.busca.split(/\s+/).every((p) => t.includes(p))) return false;
    }
    return true;
  }

  // ------------------------------------------------------------ catálogo de imagens
  const FACETAS = [
    ['acervo', 'Acervo', (i) => [i.acervo]],
    ['modalidade', 'Modalidade', (i) => [i.modalidade]],
    ['topografias', 'Topografia (todas as marcadas)', (i) => i.topografias, true],
    ['contraste', 'Contraste estimado', (i) => [i.contraste]],
    ['fase', 'Fase', (i) => [i.fase || 'sem fase']],
    ['sexo', 'Sexo', (i) => [i.sexo || 'não informado']],
    ['licenca', 'Licença', (i) => [i.licenca]],
    ['divisao', 'Divisão do acervo', (i) => [i.divisao || '—']],
  ];
  const ROTULOS_VALOR = { com: 'Com contraste', sem: 'Sem contraste', indeterminado: 'Indeterminado', m: 'Masculino', f: 'Feminino', TC: 'TC', RM: 'RM', portal_ou_tardia: 'Portal ou tardia', arterial: 'Arterial', ...NOMES_TOPO };

  // ------------------------------------------------------------ acervos: download online e bundle offline
  const ESTADO_DOWNLOAD = { 'na fila': 'Na fila', baixando: 'Baixando', reconectando: 'Reconectando', 'conferindo MD5': 'Conferindo o MD5',
    extraindo: 'Extraindo', indexando: 'Indexando', pronto: 'Pronto' };
  function painelFontes() {
    const corpo = h('div', { class: 'fontes-corpo' }, h('div', { class: 'vazio' }, 'Lendo as fontes…'));
    const painel = h('details', { class: 'fontes' },
      h('summary', {}, h('span', { html: icone(ICONES.baixar) }), 'Baixar acervos e levar offline'), corpo);
    let relogio = null;
    const pedir = (rota, dados) => api(rota, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Forge-Acao': '1' }, body: JSON.stringify(dados) });
    async function desenhar() {
      let fontes, dl;
      try { [fontes, dl] = await Promise.all([api('acervo/fontes'), api('acervo/download')]); }
      catch (e) { corpo.replaceChildren(h('div', { class: 'vazio' }, e.message)); return; }
      const prog = (dl.progresso && dl.progresso.fontes) || {};
      const linha = (f) => {
        const p = dl.rodando ? prog[f.id] : null;
        let situacao;
        if (p) {
          const pct = p.total ? Math.floor(100 * (p.baixado || 0) / p.total) : null;
          situacao = h('span', { class: 'chip alerta' }, (ESTADO_DOWNLOAD[p.estado] || p.estado) + (pct != null && p.estado === 'baixando' ? ` ${pct}%` : ''));
        } else if (f.presente) situacao = h('span', { class: 'chip ok' }, 'Nesta estação');
        else situacao = h('span', { class: 'chip liso' }, f.tipo === 'manual' ? 'Download manual' : 'Não baixado');
        const acao = f.tipo === 'zenodo'
          ? h('button', { class: 'botao', disabled: dl.rodando || f.presente, onclick: async (e) => {
              e.target.disabled = true;
              try { await pedir('acervo/baixar', { fontes: [f.id] }); vigiar(); } catch (erro) { alert(erro.message); e.target.disabled = false; }
            } }, f.presente ? 'Baixado' : 'Baixar (online)')
          : h('a', { class: 'botao fantasma', href: f.fonte, target: '_blank', rel: 'noopener noreferrer' }, 'Abrir a fonte');
        return h('div', { class: 'fonte' },
          h('div', {}, h('strong', {}, f.nome), ' ', h('span', { class: 'fonte-lic' }, f.licenca), h('p', {}, f.descricao)),
          situacao, acao);
      };
      const destino = h('input', { type: 'text', placeholder: 'Pasta de destino, de preferência num disco externo (ex.: E:\\TheForge)', 'aria-label': 'Pasta de destino do bundle offline' });
      const temAcervo = fontes.some((f) => f.presente) || (estado && estado.acervos || []).length > 0;
      const erro = dl.progresso && dl.progresso.erro && !dl.rodando ? h('p', { class: 'fontes-erro' }, 'O último download parou: ' + dl.progresso.erro) : null;
      corpo.replaceChildren(...limpos(
        h('p', { class: 'fontes-alerta' }, h('strong', {}, 'O download só roda online, pelo app. '),
          'Rode a partir de um computador com Internet e livre acesso aos repositórios. Numa estação sem internet, o acervo chega pelo bundle offline.'),
        erro,
        fontes.map(linha),
        h('div', { class: 'fonte bundle' },
          h('div', {}, h('strong', {}, 'Montar bundle para levar offline'),
            h('p', {}, 'Copia os acervos desta estação, o registro e o índice para uma pasta que se leva num disco. Abre uma janela do PowerShell com o progresso; na estação offline, rode o Forge-Offline.ps1 que vai dentro da pasta, com -Instalar.')),
          destino,
          h('button', { class: 'botao primario', disabled: !temAcervo || dl.rodando, onclick: async (e) => {
            if (!destino.value.trim()) { destino.focus(); return; }
            e.target.disabled = true;
            try { const r = await pedir('acervo/bundle_offline', { destino: destino.value.trim() }); e.target.textContent = 'Montando em ' + r.destino; }
            catch (erro) { alert(erro.message); e.target.disabled = false; }
          } }, 'Montar bundle para levar offline'))));
      return dl.rodando;
    }
    async function vigiar() {
      clearTimeout(relogio);
      const rodando = await desenhar();
      if (rodando && document.body.contains(painel)) relogio = setTimeout(vigiar, 3000);
      else if (rodando === false) indiceCache = null;
    }
    painel.addEventListener('toggle', () => { if (painel.open) vigiar(); else clearTimeout(relogio); });
    return painel;
  }

  async function paginaAcervo(params) {
    const projetoAlvo = params.get('projeto');
    const filtros = {}, faixa = { esp_max: null, idade_min: null, idade_max: null, hu_min: null }, sel = new Set();
    let busca = '', limite = 200;
    const lado = h('aside', { class: 'filtros' }), area = h('section', {});
    montar(h('div', {}, topo('acervo'), h('main', { class: 'pagina' },
      h('h1', {}, 'Imagens disponíveis'),
      h('p', { class: 'lead' }, 'Bibliotecas de uso livre, indexadas no seu computador. O contraste é estimado pela HU mediana da aorta: confira na imagem antes de usar.'),
      painelFontes(),
      h('div', { class: 'acervo' }, lado, area)), rodape()));
    area.append(h('div', { class: 'vazio' }, 'Lendo o índice…'));
    let indice;
    try { indice = indiceCache || await api('acervo/indice'); indiceCache = indice; } catch (e) { area.replaceChildren(...limpos(h('div', { class: 'vazio' }, e.message))); return; }
    if (!indice.imagens.length) { area.replaceChildren(...limpos(h('div', { class: 'vazio' }, 'Índice vazio. Rode forge_acervo.py para indexar os acervos.'))); return; }
    let projeto = null;
    if (projetoAlvo) { try { projeto = await api('projeto/' + encodeURIComponent(projetoAlvo)); } catch (e) { projeto = null; } }
    const jaNoProjeto = new Set(projeto ? projeto.casos.map((c) => c.id) : []);

    const passa = (i, ignorar) => passaFiltro(i, { filtros, faixa, busca }, ignorar);
    function desenharFiltros() {
      lado.replaceChildren(...limpos(
        h('div', { class: 'filtro' }, h('h4', {}, 'Buscar'), h('input', { type: 'search', placeholder: 'id, estudo, patologia, equipamento…', value: busca,
          oninput: (e) => { busca = e.target.value.trim().toLowerCase(); limite = 200; atualizar(); } })),
        ...FACETAS.map(([k, titulo, f]) => {
          const cont = new Map();
          for (const i of indice.imagens) if (passa(i, k)) for (const v of f(i)) cont.set(v, (cont.get(v) || 0) + 1);
          const todos = new Set([...cont.keys(), ...(filtros[k] || [])]);
          if (todos.size < 2 && !(filtros[k] && filtros[k].size)) return null;
          return h('div', { class: 'filtro' }, h('h4', {}, titulo), h('div', { class: 'opcoes' },
            [...todos].sort((a, b) => (cont.get(b) || 0) - (cont.get(a) || 0)).map((v) => h('button', {
              class: 'opcao', type: 'button', 'aria-pressed': String(!!(filtros[k] && filtros[k].has(v))),
              onclick: () => { filtros[k] = filtros[k] || new Set(); filtros[k].has(v) ? filtros[k].delete(v) : filtros[k].add(v); limite = 200; atualizar(); },
            }, ROTULOS_VALOR[v] || v, h('span', { class: 'n' }, cont.get(v) || 0)))));
        }),
        h('div', { class: 'filtro' }, h('h4', {}, 'Faixas'),
          campoFaixa('Corte até (mm)', 'esp_max', 0.1), campoFaixa('Idade mínima', 'idade_min', 1), campoFaixa('Idade máxima', 'idade_max', 1), campoFaixa('HU aorta mínima', 'hu_min', 10)),
        h('button', { class: 'botao fantasma', type: 'button', onclick: () => { for (const k in filtros) delete filtros[k]; for (const k in faixa) faixa[k] = null; busca = ''; atualizar(); } }, 'Limpar filtros'),
        h('p', { style: 'color:var(--tx-3);font-size:12px;margin:0' }, `Índice de ${new Date(indice.gerado_em).toLocaleString('pt-BR')}. ${indice.nota}`)));
    }
    function campoFaixa(rotulo, chave, passo) {
      return h('label', { class: 'faixa' }, h('span', { style: 'flex:1' }, rotulo),
        h('input', { type: 'number', step: passo, value: faixa[chave] ?? '', onchange: (e) => { faixa[chave] = e.target.value === '' ? null : Number(e.target.value); atualizar(); } }));
    }
    function atualizar() {
      desenharFiltros();
      const lista = indice.imagens.filter((i) => passa(i));
      const acoes = [];
      if (projeto) {
        const novos = [...sel].filter((id) => !jaNoProjeto.has(id));
        acoes.push(h('button', { class: 'botao', type: 'button', onclick: () => { lista.slice(0, 500).forEach((i) => sel.add(i.id)); atualizar(); } }, 'Marcar os filtrados (até 500)'),
          h('button', { class: 'botao primario', type: 'button', disabled: !novos.length, onclick: async () => {
            const casos = indice.imagens.filter((i) => novos.includes(i.id)).map((i) => ({ id: i.id, acervo: i.acervo }));
            try { const r = await api(`projeto/${encodeURIComponent(projeto.id)}/casos`, { method: 'POST', body: JSON.stringify({ casos }) }); location.hash = '#/projeto/' + projeto.id; alert(`${r.adicionados} imagens adicionadas.`); }
            catch (e) { alert(e.message); }
          } }, `Adicionar ${novos.length} a ${projeto.nome}`));
      }
      acoes.push(h('button', { class: 'botao fantasma', type: 'button', html: icone(ICONES.baixar) + 'Baixar lista (JSON)', onclick: () => baixar(lista) }));
      area.replaceChildren(...limpos(
        h('div', { class: 'resultado-cab' }, h('b', {}, fmt(lista.length)), ` de ${fmt(indice.total)} imagens`, projeto ? h('span', { class: 'chip ok' }, 'Escolhendo para ' + projeto.nome) : null,
          h('div', { class: 'direita' }, acoes)),
        h('table', { class: 'tabela' },
          h('thead', {}, h('tr', {}, (projeto ? [''] : []).concat(['Imagem', 'Estudo', 'Topografias', 'Contraste', 'Voxel (mm)', 'Cortes', 'Idade', 'Sexo', 'Patologia', 'Licença']).map((t) => h('th', {}, t)))),
          h('tbody', {}, lista.slice(0, limite).map((i) => h('tr', {},
            projeto ? h('td', {}, jaNoProjeto.has(i.id) ? h('span', { title: 'Já está no projeto' }, '✓') :
              h('input', { type: 'checkbox', checked: sel.has(i.id), onchange: (e) => { e.target.checked ? sel.add(i.id) : sel.delete(i.id); atualizar(); } })) : null,
            h('td', {}, h('b', {}, i.id), h('div', { style: 'color:var(--tx-3);font-size:11.5px' }, i.acervo)),
            h('td', {}, i.estudo || '—'),
            h('td', {}, i.topografias.map((t) => h('span', { class: 'mini' }, NOMES_TOPO[t] || t))),
            h('td', { class: 'contraste-' + i.contraste }, ROTULOS_VALOR[i.contraste], i.hu_aorta != null ? h('div', { style: 'color:var(--tx-3);font-size:11.5px' }, `aorta ${i.hu_aorta} HU`) : null),
            h('td', {}, i.espacamento_mm.map((v) => fmt(v, 2)).join(' × ')),
            h('td', {}, i.forma[2]), h('td', {}, i.idade != null ? fmt(i.idade) : '—'), h('td', {}, i.sexo || '—'),
            h('td', {}, i.patologia && i.patologia !== 'no_pathology' ? i.patologia : '—'), h('td', {}, i.licenca)))),
        ),
        lista.length > limite ? h('div', { style: 'text-align:center;margin:14px' }, h('button', { class: 'botao', onclick: () => { limite += 400; atualizar(); } }, `Mostrar mais (${fmt(lista.length - limite)} restantes)`)) : null));
    }
    function baixar(lista) {
      const blob = new Blob([JSON.stringify({ gerado_em: new Date().toISOString(), filtros: Object.fromEntries(Object.entries(filtros).map(([k, v]) => [k, [...v]])), imagens: lista.map((i) => ({ id: i.id, acervo: i.acervo, licenca: i.licenca })) }, null, 2)], { type: 'application/json' });
      const a = h('a', { href: URL.createObjectURL(blob), download: 'forge_selecao_imagens.json' }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    }
    atualizar();
  }

  // ------------------------------------------------------------ documento (markdown simples)
  function markdown(md) {
    const esc = (t) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    const inline = (t) => esc(t).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    const linhas = md.replace(/\r/g, '').split('\n'), out = [];
    for (let i = 0; i < linhas.length;) {
      const l = linhas[i];
      if (l.startsWith('```')) { const bloco = []; i++; while (i < linhas.length && !linhas[i].startsWith('```')) bloco.push(linhas[i++]); i++; out.push('<pre><code>' + esc(bloco.join('\n')) + '</code></pre>'); continue; }
      const t = /^(#{1,3})\s+(.*)$/.exec(l); if (t) { out.push(`<h${t[1].length}>${inline(t[2])}</h${t[1].length}>`); i++; continue; }
      if (/^\s*\|/.test(l)) { const rows = []; while (i < linhas.length && /^\s*\|/.test(linhas[i])) rows.push(linhas[i++]); out.push('<table>' + rows.filter((r) => !/^\s*\|[\s:|-]+\|\s*$/.test(r)).map((r, k) => '<tr>' + r.trim().replace(/^\||\|$/g, '').split('|').map((c) => k === 0 ? `<th>${inline(c.trim())}</th>` : `<td>${inline(c.trim())}</td>`).join('') + '</tr>').join('') + '</table>'); continue; }
      if (/^\s*([-*]|\d+\.)\s+/.test(l)) { const ord = /^\s*\d+\./.test(l), itens = []; while (i < linhas.length && /^\s*([-*]|\d+\.)\s+/.test(linhas[i])) itens.push(linhas[i++].replace(/^\s*([-*]|\d+\.)\s+/, '')); out.push(`<${ord ? 'ol' : 'ul'}>` + itens.map((x) => `<li>${inline(x)}</li>`).join('') + `</${ord ? 'ol' : 'ul'}>`); continue; }
      if (l.startsWith('>')) { const b = []; while (i < linhas.length && linhas[i].startsWith('>')) b.push(linhas[i++].replace(/^>\s?/, '')); out.push('<blockquote>' + inline(b.join(' ')) + '</blockquote>'); continue; }
      if (!l.trim()) { i++; continue; }
      const p = []; while (i < linhas.length && linhas[i].trim() && !/^(#|```|\s*\||\s*([-*]|\d+\.)\s|>)/.test(linhas[i])) p.push(linhas[i++]);
      out.push('<p>' + inline(p.join(' ')) + '</p>');
    }
    return out.join('\n');
  }
  async function paginaGpu() {
    const doc = h('article', { class: 'doc' }, h('div', { class: 'vazio' }, 'Carregando…'));
    montar(h('div', {}, topo('gpu'), h('main', { class: 'pagina' }, doc), rodape()));
    try { doc.innerHTML = markdown(await api('docs/gpu')); } catch (e) { doc.textContent = e.message; }
  }

  // ------------------------------------------------------------ forja
  function paginaForja(pid, cid) {
    const raiz = h('div', {});
    montar(raiz);
    forjaAtual = window.Forja.montar(raiz, pid, cid, { aoSair: () => { location.hash = '#/projeto/' + encodeURIComponent(pid); } });
  }

  // ------------------------------------------------------------ roteamento
  function montar(no) { app.replaceChildren(...limpos(no)); window.scrollTo(0, 0); rolagem(); }
  function rolagem() { const t = document.querySelector('.topo'); if (t) t.classList.toggle('rolado', window.scrollY > 24); }
  window.addEventListener('scroll', rolagem, { passive: true });
  let hashAnterior = location.hash;
  async function rotear() {
    if (forjaAtual) {
      if (forjaAtual.sujo() && !confirm('Há alterações não salvas na Forja. Sair mesmo assim?')) { history.replaceState(null, '', hashAnterior); return; }
      forjaAtual.desmontar(); forjaAtual = null;
    }
    hashAnterior = location.hash;
    const [caminho, consulta] = (location.hash.replace(/^#/, '') || '/').split('?');
    const partes = caminho.split('/').filter(Boolean).map(decodeURIComponent);
    const params = new URLSearchParams(consulta || '');
    document.title = 'The Forge';
    if (!partes.length) return landing();
    if (partes[0] === 'projetos') return paginaProjetos();
    if (partes[0] === 'projeto' && partes[1]) return paginaProjeto(partes[1]);
    if (partes[0] === 'novo') return paginaNovo();
    if (partes[0] === 'acervo') return paginaAcervo(params);
    if (partes[0] === 'gpu') return paginaGpu();
    if (partes[0] === 'forja' && partes[2]) { document.title = `${partes[2]} · Forja`; return paginaForja(partes[1], partes[2]); }
    return landing();
  }
  window.addEventListener('hashchange', rotear);
  window.addEventListener('beforeunload', (e) => { if (forjaAtual && forjaAtual.sujo()) { e.preventDefault(); e.returnValue = ''; } });
  (async () => {
    try { estado = await api('estado'); } catch (e) { estado = null; }
    rotear();
  })();
})();
