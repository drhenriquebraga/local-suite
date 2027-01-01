/* THE FORGE: landing page, catálogo de imagens, projetos e roteamento. A Forja (editor) mora em forja.js. */
(function () {
  'use strict';
  const limpos = (...f) => f.flat(Infinity).filter((x) => x != null && x !== false);
  const app = document.getElementById('app');
  let estado = null, forjaAtual = null;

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
  const icone = (d, extra = '') => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"${extra}><path d="${d}"/></svg>`;
  const ICONES = {
    novo: 'M12 5v14M5 12h14M4 4h16v16H4z', carregar: 'M4 7h6l2 2h8v10H4zM12 12v5M9.5 14.5 12 17l2.5-2.5',
    imagens: 'M3 5h18v14H3zM3 15l5-5 4 4 3-3 6 6M15.5 8.5h.01', seta: 'M5 12h14M13 6l6 6-6 6',
    gpu: 'M4 7h16v10H4zM8 7V4M12 7V4M16 7V4M8 20v-3M12 20v-3M16 20v-3M8 10h8v4H8z', voltar: 'M19 12H5M11 6l-6 6 6 6',
    forja: 'M4 16L16 4l4 4L8 20H4zM14 6l4 4', baixar: 'M12 4v11M7 10l5 5 5-5M5 20h14',
    banco: 'M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
    pasta: 'M3 6h6l2 2h10v11H3zM12 11v5M9.5 13.5 12 11l2.5 2.5',
  };
  // GUARDA: dentro da Local Suite a Forge roda num iframe servido em /forge/app/; caminho relativo vale nos dois modos.
  const EMBUTIDO = new URLSearchParams(location.search).get('embutido') === 'suite';
  if (EMBUTIDO) {
    document.documentElement.dataset.embutido = 'suite';
    try {
      const pai = getComputedStyle(window.parent.document.documentElement), raiz = document.documentElement.style;
      const fonte = pai.getPropertyValue('--font-display').trim();
      if (fonte) raiz.setProperty('--ui', fonte);
      for (const [daSuite, daForge] of [['--font-mono', '--mono'], ['--accent', '--acento-suite'], ['--line', '--linha-suite']]) {
        const v = pai.getPropertyValue(daSuite).trim(); if (v) raiz.setProperty(daForge, v);
      }
    } catch (e) { /* outra origem: fica com os tokens da Forge */ }
  }
  // Uma janela da estação usa o servidor local independente. A fila da suíte só
  // existe quando o host também publica a API no mesmo endereço da página.
  const NA_JANELA = new URLSearchParams(location.search).get('janela') === 'suite' && parent !== window;
  const hostSuite = NA_JANELA && document.referrer ? new URL(document.referrer).origin : '';
  const naSuite = NA_JANELA || EMBUTIDO;
  function sinalizar(tipo) {
    if (NA_JANELA) parent.postMessage('forge:' + tipo, hostSuite || '*');
  }
  function voltarParaSuite() {
    if (NA_JANELA) sinalizar('inicio');
    else if (EMBUTIDO) window.top.location.href = '/';
  }
  async function api(caminho, opcoes) {
    if (opcoes?.method === 'POST') opcoes.headers = { ...opcoes.headers, 'X-Forge-Acao': '1' };
    const r = await fetch('api/' + caminho, opcoes);
    const tipo = r.headers.get('Content-Type') || '';
    const corpo = tipo.includes('json') ? await r.json() : await r.text();
    if (!r.ok) throw new Error((corpo && corpo.erro) || r.statusText);
    return corpo;
  }
  const fmt = (n, d = 0) => n == null ? '—' : Number(n).toLocaleString('pt-BR', { maximumFractionDigits: d, minimumFractionDigits: d });
  const tcs = (n) => `${fmt(n)} ${n === 1 ? 'TC' : 'TCs'}`;
  const NOMES_TOPO = { cranio: 'Crânio', pescoco: 'Pescoço', torax: 'Tórax', abdome: 'Abdome', pelve: 'Pelve', membros_inferiores: 'Membros inferiores', corpo_inteiro: 'Corpo inteiro', coluna: 'Coluna' };
  const NOMES_ESTADO = { automatico: 'Automático, sem revisão', invalido: 'Conferir origem', pendente: 'Pendente', ausente: 'Ausência registrada', vazio: 'Vazio', rascunho_ia: 'Rascunho de IA', em_edicao: 'Em edição', revisado: 'Revisado', vazia: 'Vazia, a confirmar', duvida: 'Dúvida', descartado: 'Descartado' };
  const CLASSE_ESTADO = { automatico: 'alerta', invalido: 'erro', pendente: 'alerta', ausente: 'alerta', revisado: 'ok', duvida: 'alerta', descartado: 'erro', em_edicao: 'alerta', vazia: 'alerta', rascunho_ia: '', vazio: '' };

  // ------------------------------------------------------------ topo e rodapé
  function topo(atual) {
    const ls = estado && estado.local_suite;
    return h('header', { class: 'topo' },
      h('a', { class: 'marca', href: '#/', translate: 'no' }, 'THE FORGE'),
      h('nav', {},
        h('a', { href: '#/projetos', 'aria-current': atual === 'projetos' ? 'page' : null }, 'Projetos'),
        h('a', { href: '#/banco', 'aria-current': atual === 'banco' ? 'page' : null }, 'DataBase Local'),
        h('a', { href: '#/publicos', 'aria-current': atual === 'publicos' ? 'page' : null }, 'Acervos Públicos'),
        h('a', { href: '#/acervo', 'aria-current': atual === 'acervo' ? 'page' : null }, 'Imagens'),
        h('a', { href: '#/gpu', 'aria-current': atual === 'gpu' ? 'page' : null }, 'GPU na nuvem')),
      h('div', { class: 'estado' },
        h('span', { class: 'chip ' + (ls ? 'ok' : 'alerta'), title: ls ? 'Local Suite instalada: lotes de segmentação aberta disponíveis' : 'Instale a Local Suite para rodar lotes de segmentação' }, ls ? 'Local Suite' : 'Local Suite ausente'),
        h('span', { class: 'chip liso' }, 'v' + (estado ? estado.versao : '…')),
        naSuite ? h('button', { class: 'botao voltar-suite', type: 'button', title: 'Volta para a página inicial da Local Suite', onclick: voltarParaSuite, html: icone(ICONES.voltar) + 'Voltar' }) : null));
  }
  function rodape() {
    return h('footer', { class: 'rodape-pagina' },
      h('span', {}, h('strong', {}, 'Toda saída de IA é rascunho sujeito a revisão médica.')),
      h('a', { href: '#/' }, 'Voltar à THE FORGE'),
      h('span', {}, 'Tipografia Anton (SIL OFL 1.1).'));
  }

  function landing() {
    const tela = h('canvas', { class: 'portal-cosmos', 'aria-hidden': 'true' });
    const voltar = naSuite
      ? h('button', { class: 'portal-voltar', onclick: voltarParaSuite, type: 'button' }, h('span', { html: icone(ICONES.voltar) }), 'Local Suite')
      : h('span', { class: 'portal-versao' }, 'THE FORGE ' + (estado?.versao || ''));
    const raiz = h('main', { class: 'portal' },
      h('img', { class: 'portal-arte', src: 'img/forge-hero.png', fetchpriority: 'high', alt: '' }), tela,
      h('header', { class: 'portal-barra' }, voltar,
        h('a', { href: '#/gpu' }, h('span', { html: icone(ICONES.gpu) }), 'GPU na nuvem')),
      h('section', { class: 'portal-centro', 'aria-label': 'THE FORGE' },
        h('div', { class: 'portal-titulo' },
          h('span', { class: 'portal-assinatura', translate: 'no' }, "DR. BRAGA'S"),
          h('h1', {}, 'THE FORGE')),
        h('nav', { class: 'md-grade', 'aria-label': 'Ferramentas da THE FORGE' },
          cartaoAcao('#/novo', 'M3 20V5a1 1 0 0 1 1-1h6l3 3h7a1 1 0 0 1 1 1v12ZM8 13h8m-4-4v8', 'Treinar um novo modelo'),
          cartaoAcao('#/projetos', 'M3 19V6a1 1 0 0 1 1-1h6l3 3h6a1 1 0 0 1 1 1v2M3 19l3-7h16l-3 8H3Z', 'Abrir projeto'),
          cartaoAcao('#/banco', ICONES.banco, 'DataBase Local'),
          cartaoAcao('#/publicos', 'M22 12A10 10 0 1 1 2 12a10 10 0 0 1 20 0ZM2 12h20M12 2C5 8 5 16 12 22c7-6 7-14 0-20Z', 'Acervos Públicos'))),
      h('footer', { class: 'portal-rodape' },
        h('span', {}, 'Toda saída de IA é um rascunho sujeito a revisão médica.')));
    montar(raiz);
    if (window.ForgePortal) aoSair = window.ForgePortal.montar(raiz, tela);
  }
  function cartaoAcao(href, desenho, texto) {
    return h('a', { class: 'md-fer', href },
      h('span', { class: 'md-visual', 'aria-hidden': 'true', html: icone(desenho) }),
      h('span', { class: 'ic', 'aria-hidden': 'true', html: icone(desenho) }),
      h('div', { class: 'cab' }, h('h2', {}, texto)),
      h('span', { class: 'md-abrir', 'aria-hidden': 'true', html: icone(ICONES.seta) }));
  }
  const miniatura = (pid, cid) => `api/caso/${encodeURIComponent(pid)}/${encodeURIComponent(cid)}/miniatura`;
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
      (p.amostra || []).length ? h('div', { class: 'mosaico', 'aria-hidden': 'true' }, p.amostra.map((c) => h('img', { src: miniatura(p.id, c), alt: '', loading: 'lazy' }))) : null,
      h('div', { class: 'projeto-cab' }, h('h3', {}, p.nome), h('span', { class: 'versao' }, 'v' + (p.versao || '?'))),
      h('p', { class: 'estrutura' }, p.estrutura || ''),
      h('div', { class: 'chips' }, chips),
      h('p', { class: 'descricao' }, p.descricao || '')];
    if (p.editavel) {
      const meta = p.meta || Math.max(p.casos, 1);
      corpo.push(h('div', {}, h('div', { class: 'barra' }, h('i', { style: `width:${Math.min(100, 100 * p.revisados / meta).toFixed(1)}%` })),
        h('div', { class: 'barra-legenda' }, h('span', {}, `${p.revisados} de ${tcs(meta)} com tudo revisado`), h('span', {}, `${tcs(p.casos)} no projeto`))));
      if ((p.por_estrutura || []).length > 1) {
        const lista = h('div', { class: 'por-estrutura' }, p.por_estrutura.map((s) => [h('span', {}, h('i', { style: `background:${s.cor}` }), s.nome), h('span', {}, `${s.revisados} revisada${s.revisados === 1 ? '' : 's'}`)]));
        corpo.push(p.por_estrutura.length > 6 ? h('details', {}, h('summary', {}, `${p.por_estrutura.length} estruturas`), lista) : lista);
      }
      corpo.push(h('div', { class: 'rodape' }, h('a', { class: 'botao primario', href: '#/projeto/' + p.id }, 'Abrir projeto'),
        h('a', { class: 'botao', href: '#/acervo?projeto=' + p.id }, 'Adicionar imagens')));
    } else {
      corpo.push(h('div', { class: 'legenda-leitura' }, h('b', {}, tcs(p.casos)), h('span', {}, p.procedencia || '')));
    }
    return h('article', { class: 'projeto' + (p.editavel ? ' editavel' : '') }, corpo);
  }

  // ------------------------------------------------------------ projetos
  async function paginaProjetos() {
    const grade = h('div', { class: 'grade-projetos' }, h('div', { class: 'vazio' }, 'Carregando…'));
    montar(h('div', {}, topo('projetos'), h('main', { class: 'pagina' },
      h('h1', {}, 'Abrir projeto'), h('p', { class: 'lead' }, 'Escolha o projeto para ver a lista de TCs e desenhar na Forja.'),
      h('div', { style: 'margin-bottom:18px' }, h('a', { class: 'botao primario', href: '#/novo', html: icone(ICONES.novo) + 'Treinar um novo modelo' })), grade), rodape()));
    try { const l = await api('projetos'); l.sort((a, b) => (b.editavel === true) - (a.editavel === true) || (a.ordem ?? 100) - (b.ordem ?? 100)); preencherProjetos(grade, l); }
    catch (e) { grade.replaceChildren(...limpos(h('div', { class: 'vazio' }, e.message))); }
  }

  async function paginaProjeto(pid) {
    const main = h('main', { class: 'pagina' }, h('div', { class: 'vazio' }, 'Carregando…'));
    montar(h('div', {}, topo('projetos'), main, rodape()));
    let p;
    try { p = await api('projeto/' + encodeURIComponent(pid)); } catch (e) { main.replaceChildren(...limpos(h('div', { class: 'vazio' }, e.message))); return; }
    if (!p.editavel) { main.replaceChildren(...limpos(h('h1', {}, p.nome), h('p', { class: 'lead' }, p.descricao || ''), h('p', {}, 'Coorte somente leitura.'))); return; }
    const estrs = p.estruturas_lista || [];
    const editaveis = estrs.filter((e) => (e.origem || 'desenho') === 'desenho' || e.revisar);
    const linkForja = (cid, eid) => `#/forja/${encodeURIComponent(pid)}/${encodeURIComponent(cid)}` + (eid && editaveis.length > 1 ? '?estrutura=' + encodeURIComponent(eid) : '');
    const temSeg = (p.segmentacoes || []).length > 0;
    const segmentarCasos = async (casos, botao) => {
      if (botao) botao.disabled = true;
      try { window.Forja.avisar(avisoSegmentacao(await segmentar(pid, casos))); atualizarLote(); }
      catch (e) { window.Forja.avisar(e.message); } finally { if (botao) botao.disabled = false; }
    };
    const estadoDe = (c, e) => ((c.estruturas || {})[e.id] || {}).estado || 'vazio';
    const sugestaoDe = (c, e) => ((c.estruturas || {})[e.id] || {}).sugestao;
    const comSugestao = (c) => editaveis.filter((e) => sugestaoDe(c, e));
    const acordo = (s) => `acordo ${fmt(s.dice, 2)}, acrescenta ${fmt(s.acrescenta_ml, 1)} mL, tira ${fmt(s.tira_ml, 1)} mL`;
    const cartoes = p.casos.map((c) => {
      const proximaEstr = editaveis.find((e) => !['revisado', 'descartado'].includes(estadoDe(c, e))) || editaveis[0], i = c.item || {};
      const imagem = h('img', { src: miniatura(pid, c.id), alt: '', loading: 'lazy' });
      const quadro = h('a', { class: 'imagem', href: proximaEstr ? linkForja(c.id, proximaEstr.id) : null, title: 'Abrir na Forja', 'aria-label': `Abrir ${c.original || c.id} na Forja` }, imagem);
      imagem.addEventListener('error', () => { quadro.classList.add('sem'); quadro.replaceChildren('Abrir na Forja'); });
      const el = h('article', { class: 'tc' }, quadro, h('div', { class: 'corpo' },
        h('div', { class: 'linha1' }, h('b', { title: c.acervo }, c.original || c.id), h('span', {}, [{ m: 'Homem', f: 'Mulher' }[i.sexo], i.idade ? `${Math.round(i.idade)} anos` : null].filter(Boolean).join(', '))),
        h('div', { class: 'detalhe' }, [i.exame, i.posicao, i.espacamento_mm ? `cortes de ${fmt(i.espacamento_mm[2], 1)} mm` : null, i.extensao_z_mm ? `${fmt(i.extensao_z_mm / 10, 0)} cm` : null].filter(Boolean).join(' · ') || c.acervo),
        i.nota ? h('div', { class: 'detalhe' }, i.nota) : null,
        comSugestao(c).length ? h('div', { class: 'detalhe', title: comSugestao(c).map((e) => `${e.nome}: ${acordo(sugestaoDe(c, e))}`).join('\n') }, h('span', { class: 'marca-sugestao' }, 'sugestão nova'),
          ' Acordo: ' + comSugestao(c).map((e) => `${e.nome} ${fmt(sugestaoDe(c, e).dice, 2)}`).join(' · ')) : null,
        c.bloqueio ? h('div', { class: 'bloqueio' }, c.bloqueio) : null,
        h('div', { class: 'pontos' }, editaveis.map((e) => { const s = estadoDe(c, e); return h('a', { href: linkForja(c.id, e.id), title: `${e.nome}: ${NOMES_ESTADO[s] || s}` + (sugestaoDe(c, e) ? `. Sugestão nova do código: ${acordo(sugestaoDe(c, e))}` : '') }, h('i', { style: `background:${e.cor}` }), e.nome, h('span', { class: 'estado-ponto estado-' + s })); })),
        temSeg ? h('button', { class: 'botao fantasma mini-b', type: 'button', title: 'Pede a segmentação automática do projeto para este caso', onclick: (e) => segmentarCasos([c.id], e.currentTarget) }, (c.segmentado || []).length ? 'Segmentar de novo' : 'Segmentar') : null));
      return { c, el, texto: `${c.original || c.id} ${c.acervo} ${i.exame || ''} ${i.nota || ''} ${i.posicao || ''}`.toLowerCase(), sexo: i.sexo || '' };
    });
    const filtro = { estado: '', sexo: '', texto: '' }, contagem = h('span', { class: 'direita' }), gradeTcs = h('div', { class: 'grade-tcs' });
    const GRUPOS_ESTADO = { '': () => true, falta: (c) => !['revisado', 'descartado'].includes(c.estado), edicao: (c) => editaveis.some((e) => ['em_edicao', 'vazia', 'duvida'].includes(estadoDe(c, e))), revisado: (c) => c.estado === 'revisado', sugestao: (c) => comSugestao(c).length > 0 };
    const mostrar = () => {
      const quais = cartoes.filter((k) => GRUPOS_ESTADO[filtro.estado](k.c) && (!filtro.sexo || k.sexo === filtro.sexo) && k.texto.includes(filtro.texto));
      gradeTcs.replaceChildren(...(quais.length ? quais.map((k) => k.el) : [h('div', { class: 'vazio', style: 'grid-column:1/-1' }, cartoes.length ? 'Nenhuma TC com esse filtro.' : 'Nenhuma TC ainda. Adicione pelo catálogo de imagens.')]));
      contagem.textContent = quais.length === cartoes.length ? tcs(cartoes.length) : `${quais.length} de ${tcs(cartoes.length)}`;
      for (const b of cabLista.querySelectorAll('[data-filtro]')) b.setAttribute('aria-pressed', String(filtro[b.dataset.filtro] === b.dataset.valor));
    };
    const opcao = (campo, valor, texto) => h('button', { class: 'opcao', type: 'button', 'data-filtro': campo, 'data-valor': valor, onclick: () => { filtro[campo] = valor; mostrar(); } }, texto);
    const cabLista = h('div', { class: 'lista-cab' }, h('input', { type: 'search', placeholder: 'Procurar TC', 'aria-label': 'Procurar TC', oninput: (e) => { filtro.texto = e.target.value.trim().toLowerCase(); mostrar(); } }),
      opcao('estado', '', 'Todas'), opcao('estado', 'falta', 'Falta desenhar'), opcao('estado', 'edicao', 'Em edição'), opcao('estado', 'revisado', 'Revisadas'), p.casos.some((c) => comSugestao(c).length) ? opcao('estado', 'sugestao', 'Com sugestão nova') : null,
      cartoes.some((k) => k.sexo === 'm') && cartoes.some((k) => k.sexo === 'f') ? [opcao('sexo', '', 'Os dois sexos'), opcao('sexo', 'f', 'Mulheres'), opcao('sexo', 'm', 'Homens')] : null, contagem);
    mostrar();
    const medir = async (e, botao) => {
      botao.disabled = true;
      try { window.Forja.abrirEstudoDoProjeto(await api(`projeto/${encodeURIComponent(pid)}/estudo/${encodeURIComponent(e.id)}`), e.cor); } catch (erro) { window.Forja.avisar(erro.message); } finally { botao.disabled = false; }
    };
    // Continua no que já foi começado; sem nada em curso, na primeira TC que falta.
    const proxima = editaveis.length && (p.casos.find((c) => editaveis.some((e) => estadoDe(c, e) === 'em_edicao')) || p.casos.find((c) => !['revisado', 'descartado'].includes(c.estado)));
    const painelLote = h('div', { class: 'painel', style: 'margin-bottom:16px;display:flex;align-items:center;gap:14px;flex-wrap:wrap' }, 'Lendo as guias…');
    let espera = null;
    const atualizarLote = async () => {
      if (!document.body.contains(painelLote)) { clearInterval(espera); return; }
      let L; try { L = await api(`projeto/${encodeURIComponent(pid)}/lote`); } catch (e) { painelLote.replaceChildren(e.message); return; }
      const pr = L.progresso || {}, pct = L.rodando && pr.total ? 100 * pr.feitos / pr.total : 0;
      painelLote.replaceChildren(...limpos(
        h('div', { style: 'flex:1;min-width:260px' }, h('b', {}, 'Lote e segmentação'), ` · ${[...(L.etapas || []), ...(p.segmentacoes || []).map((s) => 'segmentação ' + s.nome)].join(' → ') || 'nada definido'}`,
          h('div', { style: 'color:var(--tx-3);font-size:12.5px' }, L.rodando ? `Rodando: ${pr.feitos} de ${pr.total}${pr.atual ? ' · agora ' + pr.atual : ''}` :
            L.segmentacao_pendente ? `${L.segmentacao_pendente} ${L.segmentacao_pendente === 1 ? 'caso aguardando' : 'casos aguardando'} segmentação.` : L.pendentes ? `${L.pendentes} casos com etapa pendente (${L.tarefas} tarefas).` : 'Nenhuma etapa pendente.', pr.falhas && pr.falhas.length ? ` ${pr.falhas.length} falha(s) no último lote. ${pr.falhas[0].erro || ''}` : ''),
          L.rodando ? h('div', { class: 'barra', style: 'margin-top:6px' }, h('i', { style: `width:${pct.toFixed(1)}%` })) : null),
        L.etapas && L.etapas.length ? h('button', { class: 'botao', type: 'button', disabled: L.rodando || !L.pendentes || !L.local_suite,
          title: L.local_suite ? 'Roda as etapas na CPU, com os modelos abertos da Local Suite' : 'Instale a Local Suite para rodar lotes',
          onclick: async () => { try { await api(`projeto/${encodeURIComponent(pid)}/lote`, { method: 'POST' }); atualizarLote(); } catch (e) { window.Forja.avisar(e.message); } } },
          L.rodando ? 'Rodando…' : `Rodar o lote em ${L.pendentes} casos`) : null,
        temSeg ? h('button', { class: 'botao primario', type: 'button', disabled: L.rodando || !L.segmentacao_pendente,
          title: (p.segmentacoes || []).map((s) => `${s.nome}${s.pos_processamento ? ' com acabamento' : ''}`).join('; '),
          onclick: (e) => segmentarCasos(null, e.currentTarget) }, L.segmentacao_pendente ? `Segmentar todo o projeto (${L.segmentacao_pendente} casos)` : 'Projeto todo segmentado') : null));
      if (L.rodando && !espera) espera = setInterval(atualizarLote, 3000);
      if (!L.rodando && espera) { clearInterval(espera); espera = null; }
    };
    requestAnimationFrame(atualizarLote);
    main.replaceChildren(...limpos(
      h('a', { class: 'botao fantasma', href: '#/projetos', html: icone(ICONES.voltar) + 'Projetos', style: 'margin-bottom:14px' }),
      h('div', { class: 'projeto-cab', style: 'gap:14px;align-items:center' }, h('h1', {}, p.nome), h('span', { class: 'versao', style: 'font-size:15px' }, 'v' + p.versao)),
      h('p', { class: 'lead' }, p.descricao),
      h('div', { style: 'display:flex;gap:8px;margin-bottom:20px;flex-wrap:wrap' },
        proxima ? h('a', { class: 'botao primario', href: linkForja(proxima.id, (editaveis.find((e) => !['revisado', 'descartado'].includes(estadoDe(proxima, e))) || editaveis[0]).id), html: icone(ICONES.forja) + 'Continuar em ' + (proxima.original || proxima.id) }) : null,
        h('a', { class: 'botao', href: '#/acervo?projeto=' + encodeURIComponent(pid), html: icone(ICONES.imagens) + 'Adicionar imagens' }),
        editaveis.map((e) => h('button', { class: 'botao fantasma', type: 'button', title: 'O que os seus desenhos revisados têm em comum: volume, níveis, densidade e vizinhos', onclick: (ev) => medir(e, ev.currentTarget) }, h('span', { class: 'ponto', style: `background:${e.cor}` }), 'Medidas: ' + e.nome))),
      cabLista, gradeTcs,
      h('details', { class: 'fontes', style: 'margin-top:26px' }, h('summary', {}, 'Lote, licença e exportação para o treino'), h('div', { class: 'fontes-corpo' },
        h('div', { class: 'chips' },
          p.sala_limpa ? h('span', { class: 'chip ok' }, `Sala limpa: ${p.fontes_proibidas.length} fontes bloqueadas`) : null,
          ...estrs.map((e) => h('span', { class: 'chip liso', title: e.origem === 'modelo' ? `De ${e.modelo.tarefa} (${e.modelo.nome_original || e.modelo.estrutura}), pesos ${e.modelo.licenca}` : (e.partida && e.partida.tarefa ? `Desenho a partir de ${e.partida.tarefa}` : 'Desenho') },
            h('span', { class: 'ponto', style: `background:${e.cor}` }), e.nome, e.origem === 'modelo' ? ' · ' + (e.modelo.modelo || e.modelo.tarefa) + (e.modelo.pos_processamento ? ' · Dr. Braga' : ' · bruta') : '')),
          h('span', { class: 'chip liso' }, 'Licença alvo: ' + p.licenca_alvo),
          h('span', { class: 'chip liso' }, 'Acervos: ' + (p.acervos_permitidos.join(', ') || 'todos')),
          ...p.guias.map((g) => h('span', { class: 'chip liso', title: g.fonte }, 'Guia: ' + g.nome))),
        painelLote,
        campoLicenca(p.licenca_alvo, null, async licenca_alvo => {
          try {
            await pedirAcao('projeto/' + encodeURIComponent(pid) + '/config', { licenca_alvo });
            if (main.isConnected) paginaProjeto(pid);
          } catch (erro) { window.Forja.avisar(erro.message); }
        }).bloco,
        p.licenca_alvo === 'Decidir depois' ? h('p', { class: 'ajuda' }, 'Escolha e salve uma licença para habilitar a exportação.') : painelExportar(pid, p)))));
  }

  // ------------------------------------------------------------ segmentação automática: catálogo e fila
  function classeLicenca(txt) {
    const t = String(txt || '').toLowerCase();
    if (/\bnc\b|non-?commercial|by-nc|não comercial/.test(t)) return 'nao_comercial';
    if (/by-sa|sharealike/.test(t)) return 'compartilha_igual';
    if (/\bcc0\b|\bmit\b|apache|cc by 4|cc-by-4|cc by 3/.test(t)) return 'aberta';
    return 'verificar';
  }
  const normTarefa = (t) => ({ ...t, licenca: t.licenca || t.licenca_pesos || t.licenca_id || '', classe: t.classe || classeLicenca(t.licenca || t.licenca_pesos || t.licenca_id),
    estruturas: (t.estruturas || []).map((e) => typeof e === 'string' ? { id: e, nome: e } : { ...e, id: e.id || e.nome, nome: e.nome || e.id }) });
  let catalogoCache = null;
  // GUARDA: dentro da Local Suite o catálogo e a fila são dela (/api na raiz); fora, a reserva é o lote da Forge.
  async function catalogoSegmentacao() {
    if (catalogoCache) return catalogoCache;
    if (EMBUTIDO) {
      try {
        const r = await fetch('/api/forge/segmentacao/catalogo');
        if (r.ok) {
          const c = await r.json(), tarefas = Array.isArray(c) ? c : (c.tarefas || []);
          if (tarefas.length) return (catalogoCache = { via: 'suite', pos_processamento_disponivel: !!c.pos_processamento_disponivel, nv_disponivel: !!c.nv_disponivel, tarefas: tarefas.filter((t) => t.instalada !== false).map(normTarefa) });
        }
      } catch (e) { /* segue para a reserva */ }
    }
    const c = await api('segmentacao/catalogo');
    return (catalogoCache = { ...c, tarefas: c.tarefas.map(normTarefa) });
  }
  async function segmentar(pid, casos) {
    const r = await api(`projeto/${encodeURIComponent(pid)}/segmentacao/itens`, { method: 'POST', body: JSON.stringify({ casos }) });
    if (!r.itens.length && !EMBUTIDO) return { n: 0, via: 'nada' };
    if (EMBUTIDO) {
      const rota = "projeto/" + encodeURIComponent(pid) + "/segmentacao/enviada";
      const chave = "forge.fila." + pid;
      const uids = r.itens.map((i) => i.uid);
      const registrar = async (pedido) => {
        await api(rota, { method: 'POST', body: JSON.stringify(pedido) });
        sessionStorage.removeItem(chave);
        return { n: pedido.uids.length, via: 'suite' };
      };
      const anterior = JSON.parse(sessionStorage.getItem(chave) || "null");
      if (anterior && anterior.cartoes) return registrar(anterior);
      if (!r.itens.length) {
        sessionStorage.removeItem(chave);
        return { n: 0, via: 'nada' };
      }
      const pedido = anterior || { uids, via: 'suite', pedido: crypto.randomUUID() };
      if (anterior && JSON.stringify(uids) !== JSON.stringify(anterior.uids))
        throw new Error("Confira o pedido anterior na fila antes de enviar outro.");
      sessionStorage.setItem(chave, JSON.stringify(pedido));
      let resp;
      try {
        resp = anterior
          ? await fetch('/api/forge/segmentacao/pedidos/' + encodeURIComponent(pedido.pedido),
              { cache: 'no-store', signal: AbortSignal.timeout(10000) })
          : await fetch('/api/forge/segmentar', { method: 'POST', headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ itens: r.itens, pedido: pedido.pedido }), signal: AbortSignal.timeout(30000) });
      } catch (e) {
        throw new Error("Sem confirmação. Confira o pedido " + pedido.pedido + " na fila. O lote local não foi iniciado.");
      }
      if (anterior && !resp.ok)
        throw new Error("Confirme o estado do pedido " + pedido.pedido + " na fila antes de prosseguir.");
      if (!anterior && (resp.status === 404 || resp.status === 405)) {
        sessionStorage.removeItem(chave);
      } else {
        const j = await resp.json();
        if (!resp.ok || !j.ok || !j.cartoes?.length) throw new Error(j.erro || "Confirme o estado do pedido na fila.");
        if (j.pedido && j.pedido !== pedido.pedido) throw new Error("O identificador da fila diverge do pedido.");
        pedido.cartoes = j.cartoes.map((c) => c.id);
        sessionStorage.setItem(chave, JSON.stringify(pedido));
        return registrar(pedido);
      }
    }
    await pedirAcao(`projeto/${encodeURIComponent(pid)}/segmentar`, { casos });
    return { n: r.itens.length, via: 'forge' };
  }
  function avisoSegmentacao(r) {
    if (r.via === 'nada') return 'Esses casos já têm a segmentação do projeto.';
    if (r.via === 'suite') return `${r.n} pedidos na fila da Local Suite. Acompanhe na barra da direita; o resultado aparece como guia na Forja.`;
    return `${r.n} pedidos no lote local da THE FORGE. O resultado aparece como guia na Forja.`;
  }

  function painelExportar(pid, p) {
    const prontos = p.casos.filter((c) => c.exportavel).length;
    const prioridades = {};
    const conflito = h('div', { class: 'linha-acoes', 'aria-live': 'polite' });
    const numero = h('input', { type: 'number', min: 100, max: 999, required: true, value: 501, style: 'width:80px', 'aria-label': 'Número do Dataset' });
    const cascata = h('input', { type: 'checkbox' });
    const duvida = h('input', { type: 'checkbox', onchange: () => vigiar() });
    const estadoEl = h('div', { class: 'sub' });
    const botao = h('button', { class: 'botao', type: 'button', disabled: !prontos, html: icone(ICONES.baixar) + 'Exportar para treino', onclick: async () => {
      if (!numero.reportValidity()) return;
      botao.disabled = true;
      try { await pedirAcao(`projeto/${encodeURIComponent(pid)}/exportar`, { dataset: Number(numero.value), prioridades, prv_da: cascata.checked, incluir_duvida: duvida.checked }); vigiar(); }
      catch (e) { window.Forja.avisar(e.message); botao.disabled = false; }
    } });
    const painel = h('div', { class: 'painel', style: 'margin-bottom:16px;display:flex;align-items:center;gap:14px;flex-wrap:wrap' },
      h('div', { style: 'flex:1;min-width:260px' }, h('b', {}, 'Exportar para treino'), ` · ${prontos} casos com rótulos disponíveis, inclusive automáticos. Confira a origem e a divisão antes do treino.`,
        h('div', { class: 'sub' }, 'Conjunto local nnU-Net v2. Confira pixels, rótulos e licenças antes de transferir. A auditoria local contém identificação e deve ficar na estação. ',
          h('a', { href: '#/gpu' }, 'GPU na nuvem'), '.'), estadoEl, conflito),
      h('label', { class: 'faixa' }, h('span', {}, 'Dataset'), numero),
      h('label', { class: 'linha' }, cascata, 'PRV_DA · TC e câmaras'),
      h('label', { class: 'linha', title: 'Inclui os casos marcados como dúvida' }, duvida, 'com dúvidas'), botao);
    let relogio = null;
    async function vigiar() {
      clearTimeout(relogio);
      if (!document.body.contains(painel)) return;
      let E; try { E = await api(`projeto/${encodeURIComponent(pid)}/exportacao`); } catch (e) { return; }
      const pr = E.progresso || {};
      estadoEl.replaceChildren(...limpos(E.rodando ? `Exportando: ${pr.feitos || 0} de ${pr.total || '?'} casos…` :
        pr.erro ? h('span', { class: 'fontes-erro' }, 'A última exportação parou: ' + pr.erro) :
          pr.fim ? `Última exportação: ${pr.incluidos} casos em ${pr.destino}` + (pr.pulados && pr.pulados.length ? ` (${pr.pulados.length} pulados)` : '') : ''));
      conflito.replaceChildren();
      const c = pr.conflito;
      if (!E.rodando && c && pr.erro && !prioridades[c.chave]) {
        conflito.append('Só na cópia de treino, priorizar ', ...Object.entries(c.opcoes).map(([valor, nome]) =>
          h('button', { type: 'button', class: 'botao', onclick: () => {
            prioridades[c.chave] = Number(valor);
            conflito.replaceChildren('Prioridade para ' + nome + '. Clique em Exportar para treino para confirmar.');
          } }, nome)));
      }
      botao.disabled = E.rodando || (!prontos && !(duvida.checked && p.casos.some(c => c.exportavel_com_duvida)));
      if (E.rodando) relogio = setTimeout(vigiar, 2000);
    }
    requestAnimationFrame(vigiar);
    return painel;
  }

  const LICENCAS = [
    ['Decidir depois', 'Prepare o projeto e revise as imagens. Escolha a licença antes de exportar.'],
    ['Apache-2.0', 'Permite uso comercial e modificações. Preserve a licença e os avisos aplicáveis, identifique alterações e confira as condições sobre patentes.', 'https://www.apache.org/licenses/LICENSE-2.0'],
    ['MIT', 'Permite uso comercial e modificações. Mantenha o aviso de direitos autorais e a permissão nas cópias ou partes substanciais.', 'https://opensource.org/license/mit'],
    ['CC BY 4.0', 'Permite uso comercial e adaptações com crédito, referência à licença e indicação de mudanças.', 'by'],
    ['CC BY-SA 4.0', 'Exige os créditos de CC BY e, ao compartilhar adaptações, a mesma licença ou uma compatível.', 'by-sa'],
    ['CC BY-NC 4.0', 'Permite compartilhamento e adaptações com crédito e indicação das mudanças, apenas para fins não comerciais.', 'by-nc'],
    ['CC BY-NC-SA 4.0', 'Usos não comerciais com crédito e indicação das mudanças. Distribua adaptações sob a mesma licença ou uma compatível.', 'by-nc-sa'],
    ['Pesquisa não comercial', 'Regra interna de pesquisa. Defina os termos de distribuição com sua instituição antes de publicar.'],
  ];

  let idAjuda = 0;
  function pergunta(titulo, painel) {
    painel.id = 'ajuda-forge-' + (++idAjuda);
    painel.hidden = true;
    const btn = h('button', { class: 'pergunta', type: 'button', title: titulo, 'aria-label': titulo,
      'aria-controls': painel.id, 'aria-expanded': 'false', onclick: () => {
        painel.hidden = !painel.hidden;
        btn.setAttribute('aria-expanded', String(!painel.hidden));
      } }, '?');
    const fechar = e => {
      if (e.key === 'Escape' && !painel.hidden) { btn.click(); btn.focus(); e.stopPropagation(); }
    };
    btn.addEventListener('keydown', fechar);
    painel.addEventListener('keydown', fechar);
    return btn;
  }
  function campoLicenca(valor, mudar, salvar) {
    const sel = h('select', { name: 'licenca_alvo', 'aria-label': 'Licença pretendida para o modelo', onchange: mudar },
      LICENCAS.map(([nome]) => h('option', { selected: nome === valor }, nome)));
    const ajuda = h('div', { class: 'guia-licenca', hidden: true },
      h('p', {}, 'Confira os termos das imagens e dos pesos. O vínculo com uma universidade, por si só, não torna o uso não comercial.'),
      h('dl', {}, LICENCAS.map(([nome, descricao, url]) => [
        h('dt', {}, url ? h('a', { href: url.startsWith('https:') ? url : 'https://creativecommons.org/licenses/' + url + '/4.0/deed.pt-br', target: '_blank', rel: 'noopener noreferrer' }, nome) : nome),
        h('dd', {}, descricao)])));
    const botao = pergunta('Entender as licenças', ajuda);
    return { sel, bloco: h('div', { class: 'campo-licenca' }, h('div', { class: 'linha-acoes' },
      h('label', {}, 'Licença pretendida para o modelo', sel), botao,
      salvar && h('button', { class: 'botao', type: 'button', onclick: () => salvar(sel.value) }, 'Salvar licença')), ajuda) };
  }

  async function paginaNovo() {
    const main = h('main', { class: 'pagina' }, h('h1', {}, 'Treinar um novo modelo'), h('div', { class: 'vazio' }, 'Lendo o catálogo de imagens e de modelos…'));
    montar(h('div', {}, topo('projetos'), main, rodape()));
    let indice, catalogo, atual;
    try {
      [indice, catalogo, atual] = await Promise.all([api('acervo/indice'), catalogoSegmentacao(), api('estado')]);
      if (!main.isConnected) return;
      estado = atual;
    } catch (e) { main.replaceChildren(...limpos(h('h1', {}, 'Treinar um novo modelo'), h('div', { class: 'vazio' }, e.message))); return; }
    let acervos = (estado && estado.acervos) || [];
    const est = { filtros: {}, faixa: { esp_max: null, idade_min: null, idade_max: null, hu_min: null }, busca: '', estrutura: '', estrutura_ml: null };
    const permitidos = new Set();
    const tarefas = catalogo.tarefas;
    const tarefaPorId = Object.fromEntries(tarefas.map((t) => [t.tarefa, t]));
    const CORES = ['#ff3b3b', '#5b8cff', '#feca57', '#1dd1a1', '#e056fd', '#ff9f43', '#48dbfb', '#ff6b81', '#a29bfe', '#7bed9f'];

    // ---- 1. o projeto
    const { sel: licenca, bloco: controleLicenca } = campoLicenca('Decidir depois', () => desenharEstruturas());
    const meta = h('input', { type: 'number', name: 'meta_casos', id: 'meta-casos', required: true, value: 30, min: 1, oninput: () => atualizarContagem(true) });
    const guiaMeta = h('div', { class: 'guia-licenca inteira' },
      h('p', {}, '30 é uma meta inicial de revisão. Ajuste-a ao projeto. Atingir a meta não garante qualidade nem valida o modelo. Confira quantos casos revisados de cada estrutura realmente entraram no treino.'),
      h('p', {}, 'Inclua variações de anatomia, equipamento e protocolo. Mantenha todos os exames de cada paciente no mesmo grupo. Use a validação para ajustar o modelo e reserve o teste para a avaliação final.'),
      h('p', {}, 'Compare cada estrutura com a referência revisada. O Dice mede a sobreposição (1 indica coincidência). A distância de superfície em milímetros mostra o desvio das bordas. Inspecione também os piores casos.'));
    const guiaPos = h('div', { class: 'guia-licenca' },
      h('p', {}, 'Bruta é a máscara que sai diretamente do modelo. O pós-processamento do Dr. Braga aplica as regras da Local Suite para a estrutura, como suavizar o contorno ou combinar máscaras para construir uma nova região.'),
      h('p', {}, 'As saídas diretas começam em Bruta. Estruturas construídas exigem o processamento. Confira a escolha em cada linha e revise a máscara antes de aprová-la. A seleção define os rótulos de partida, sem transferir pesos para o treino.'));
    const sec1 = h('fieldset', { class: 'secao inteira' }, h('legend', {}, '1 · O projeto'),
      h('div', { class: 'form-grade' },
        h('label', {}, 'Nome do projeto', h('input', { type: 'text', name: 'nome', required: true, placeholder: 'Ex.: Plexo braquial livre' })),
        h('label', {}, 'Assunto', h('input', { type: 'text', name: 'estrutura', placeholder: 'Ex.: Plexo braquial e vizinhos' })),
        controleLicenca,
        h('div', {}, h('div', { class: 'titulo-ajuda' }, h('label', { for: 'meta-casos' }, 'Meta de casos revisados'), pergunta('Entender a meta de casos revisados', guiaMeta)), meta),
        guiaMeta,
        h('label', { class: 'inteira' }, 'Descrição', h('textarea', { name: 'descricao', placeholder: 'O que o modelo vai contornar, em que TC, com que protocolo.' }))));

    // ---- 2. estruturas do modelo novo
    const novas = [], retreino = new Map();
    const corNova = () => CORES[(novas.length + retreino.size) % CORES.length];
    const incluir = () => novas.push({ nome: '', cor: corNova(), origem: 'desenho', revisar: true });
    incluir();
    const desenho = h('div', { class: 'lista-desenho' });
    const resumo = h('div', { class: 'lista-desenho' });
    const limpar = s => String(s).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    const opcoes = tarefas.flatMap(t => t.estruturas.map(e => ({
      t, e, chave: t.tarefa + '|' + e.id,
      termos: limpar([e.nome, e.id, e.padrao, t.nome, t.tarefa, t.modalidade, ...(t.modelos || []), ...(e.tasks || [])].join(' '))
    }))).sort((a,b) => a.e.nome.localeCompare(b.e.nome, 'pt-BR'));
    const serve = t => ['aberta','compartilha_igual'].includes(t.classe) &&
      (t.classe !== 'compartilha_igual' || ['Decidir depois','CC BY-SA 4.0'].includes(licenca.value));
    const busca = h('input', { type: 'search', placeholder: 'Buscar estrutura, nome padrão ou tarefa', 'aria-label': 'Buscar estrutura ou tarefa', oninput: pintarCatalogo });
    const filtroTask = h('select', { 'aria-label': 'Filtrar por tarefa', onchange: pintarCatalogo },
      h('option', { value: '' }, 'Todas as tarefas'),
      [...new Set(tarefas.map(t => (t.modalidade || 'TC') + ' · ' + t.nome))].sort().map(rotulo => h('option', {}, rotulo)));
    const corpoTabela = h('tbody', {});
    const contagemTabela = h('span', { class: 'ajuda', role: 'status' });
    const tabela = h('div', { class: 'tabela-protocolo' }, h('table', { class: 'tabela' },
      h('thead', {}, h('tr', {}, ['Usar','Estrutura','Nome padrão','Tarefa','Modelo','Pesos e licença'].map(t => h('th', {}, t)))), corpoTabela));
    const grupos = new Map(), preferencias = new Map();
    for (const o of opcoes) {
      const identidade = (o.t.modalidade || 'TC') + '|' + (o.e.id.startsWith('achado_') ? o.e.id : o.e.chave || o.e.id);
      if (!grupos.has(identidade)) grupos.set(identidade, []);
      grupos.get(identidade).push(o);
    }
    const modeloDe = t => (t.modelos || [t.nome]).join(' + ');
    const tarefaDe = o => (o.e.tasks || [o.t.tarefa]).join(' + ');
    const bloqueio = o => o.e.bloqueio || (!serve(o.t) ? (o.t.classe === 'compartilha_igual' ? 'Requer CC BY-SA 4.0' : 'Licença a verificar') : '');
    const instalado = o => o.e.instalada !== false && o.t.instalada !== false;
    function prioridade(o) {
      const cranio = /^(brain|skull|cranium|cranio)(_|$)/i.test(regiao.value);
      const ordem = cranio ? o.e.prioridade_cranio : o.e.prioridade;
      return (bloqueio(o) ? 10000 : 0) + (instalado(o) ? 0 : 1000) + (ordem ?? 100) * 2 + (o.t.motor === 'suite' ? 0 : 1);
    }
    function pintarCatalogo() {
      const termos = limpar(busca.value).trim().split(/\s+/);
      const visiveis = [...grupos].filter(([, fontes]) => fontes.some(o =>
        (!filtroTask.value || (o.t.modalidade || 'TC') + ' · ' + o.t.nome === filtroTask.value) && termos.every(x => o.termos.includes(x))));
      contagemTabela.textContent = visiveis.length + ' de ' + grupos.size + ' estruturas · ' + retreino.size + ' selecionadas';
      corpoTabela.replaceChildren(...visiveis.map(([id, fontes]) => {
        const ordem = fontes.slice().sort((a,b) => prioridade(a) - prioridade(b));
        const ativo = fontes.find(o => retreino.has(o.chave));
        const preferido = fontes.find(o => o.chave === preferencias.get(id) && !bloqueio(o));
        const atual = ativo || preferido || ordem[0];
        const { e, t, chave } = atual;
        const motivo = bloqueio(atual);
        const empate = !ativo && !preferido && !motivo && ordem.length > 1 && prioridade(ordem[0]) === prioridade(ordem[1]);
        const detalhes = h('details', {}, h('summary', {}, empate ? 'Escolha a fonte' : 'Detalhes'));
        function escolher(o) {
          const anterior = ativo && retreino.get(ativo.chave);
          if (ativo) retreino.delete(ativo.chave);
          preferencias.set(id, o.chave);
          if (novas.length === 1 && !novas[0].nome.trim()) novas.pop();
          retreino.set(o.chave, { nome: o.e.padrao || o.e.nome, cor: corNova(), origem: 'modelo', revisar: true,
            ...anterior, fonte: o.chave, pos: !!o.e.somente_pos });
          desenharEstruturas();
        }
        if (fontes.length > 1) for (const o of ordem) {
          detalhes.append(h('button', { class: 'fonte-alternativa', type: 'button', disabled: !!bloqueio(o) || o === ativo,
            onclick: () => escolher(o) }, tarefaDe(o) + ' · ' + modeloDe(o), h('small', {}, bloqueio(o) || (instalado(o) ? 'Disponível' : 'Requer instalação'))));
        }
        const selecionar = h('input', { type: 'checkbox', 'aria-label': e.nome + ' · ' + (t.modalidade || 'TC'), checked: !!ativo, disabled: !ativo && !!motivo,
          onchange: () => {
            if (!selecionar.checked) { retreino.delete(chave); desenharEstruturas(); }
            else if (empate) { selecionar.checked = false; detalhes.open = true; detalhes.querySelector('button:not(:disabled)').focus(); }
            else escolher(atual);
          } });
        return h('tr', { class: ativo ? 'escolhida' : '' }, h('td', {}, selecionar),
          h('td', {}, h('label', { onclick: () => selecionar.click() }, e.nome), h('div', { class: 'sub' }, t.modalidade || 'TC')),
          h('td', {}, e.padrao || e.id), h('td', {}, tarefaDe(atual)), h('td', {}, modeloDe(t), fontes.length > 1 && detalhes),
          h('td', {}, h('span', { class: 'sub', title: t.licenca }, (t.licenca || 'A verificar').split(/[,;]| para a tarefa/)[0]),
          h('div', { class: motivo ? 'aviso-erro' : 'sub' }, motivo || (instalado(atual) ? 'Disponível' : 'Requer instalação'))));
      }));
      if (!visiveis.length) corpoTabela.append(h('tr', {}, h('td', { colspan: 6 }, 'Nenhuma estrutura encontrada.')));
    }
    function linha(l, i) {
      const o = l.fonte && opcoes.find(x => x.chave === l.fonte);
      const nome = h('input', { type: 'text', value: l.nome, required: true, placeholder: 'Insira o nome da estrutura', 'aria-label': 'Nome da estrutura ' + i, oninput: e => { l.nome = e.target.value; } });
      const remover = h('button', { class: 'botao fantasma', type: 'button', 'aria-label': 'Remover estrutura ' + i, onclick: () => {
        if (o) retreino.delete(l.fonte); else novas.splice(novas.indexOf(l), 1);
        desenharEstruturas();
      } }, '×');
      return h('div', { class: 'rotulo-forge' }, h('span', { class: 'ordem' }, i),
        h('input', { type: 'color', value: l.cor, 'aria-label': 'Cor da estrutura ' + i, oninput: e => { l.cor = e.target.value; } }), nome,
        o && h('div', { class: 'origem-modelo' }, h('b', {}, o.e.nome), h('div', { class: 'sub' }, (o.e.tasks || [o.t.nome]).join(' + ')),
          !serve(o.t) && h('small', { class: 'aviso-erro' }, 'Licença incompatível')),
        o && h('select', { 'aria-label': 'Processamento de ' + o.e.nome, onchange: e => { l.pos = e.target.value === 'pos'; } },
          h('option', { value: 'bruta', selected: !l.pos, disabled: !!o.e.somente_pos }, 'Bruta'),
          h('option', { value: 'pos', selected: l.pos, disabled: !catalogo.pos_processamento_disponivel }, 'Pós-processamento do Dr. Braga')),
        remover);
    }
    function desenharEstruturas() {
      desenho.replaceChildren(...novas.map((l, i) => linha(l, i + 1)));
      resumo.replaceChildren(...[...retreino.values()].map((l, i) => linha(l, novas.length + i + 1)));
      if (!retreino.size) resumo.append(h('p', { class: 'ajuda' }, 'Marque estruturas na tabela para incluí-las aqui.'));
      pintarCatalogo();
    }
    const sec2e = h('fieldset', { class: 'secao inteira' }, h('legend', {}, '2 · Estruturas novas para desenhar'),
      desenho, h('div', { class: 'linha-acoes' }, h('button', { class: 'botao', type: 'button', onclick: () => {
        incluir(); desenharEstruturas(); desenho.lastElementChild.querySelector('input[type=text]').focus();
      } }, '+ Adicionar estrutura'), h('span', { class: 'ajuda' }, 'Cada estrutura terá uma cor e um rótulo no treino.')));
    const sec4 = h('fieldset', { class: 'secao inteira' }, h('legend', {}, '3 · Adicionar estruturas de modelos já existentes'),
      h('h3', { class: 'titulo-ajuda' }, 'Estruturas para retreinar', pergunta('Entender o pós-processamento do Dr. Braga', guiaPos)), guiaPos, resumo,
      h('p', { class: 'ajuda' }, 'Escolha a saída de cada estrutura. As máscaras entram na Forja para revisão antes do treino. Estruturas construídas exigem pós-processamento.'),
      h('div', { class: 'barra-protocolo' }, busca, filtroTask), contagemTabela, tabela);

    const facetasBox = h('div', { class: 'grade-filtros' }), contagem = h('div', { class: 'contagem', role: 'status' });
    const amostraN = h('select', { 'aria-label': 'Imagens sorteadas' });
    const regiao = h('select', { 'aria-label': 'Região de trabalho', onchange: pintarCatalogo });
    const semente = h('select', { 'aria-label': 'Semente do sorteio' });
    let amostraTocada = false, escopo = 'publico';
    const origemAcervo = h('select', { 'aria-label': 'Origem das imagens', onchange: () => { escopo = origemAcervo.value; reiniciar(); } },
      h('option', { value: 'publico' }, 'Acervo público'), h('option', { value: 'proprio' }, 'Acervo próprio · uso local'));
    const daOrigem = a => (a.classe_licenca === 'propria' || a.id.startsWith('proprio_')) === (escopo === 'proprio');
    const nomesAcervo = new Map();
    const atualizarOrigens = () => {
      permitidos.clear(); nomesAcervo.clear();
      for (const a of acervos.filter(daOrigem)) { nomesAcervo.set(a.id, a.nome); permitidos.add(a.id); }
      origemAcervo.disabled = !indice.imagens.length;
      origemAcervo.hidden = !acervos.some(a => a.classe_licenca === 'propria' || a.id.startsWith('proprio_'));
    };
    atualizarOrigens();
    const camposProjeto = [...FACETAS,
      ...[['estudo', 'Tipo de estudo'], ['fabricante','Fabricante'], ['equipamento','Equipamento'],
          ['patologia','Patologia'], ['local_patologia','Local da patologia']].map(([k, titulo]) =>
            [k, titulo, i => typeof i[k] === 'string' && i[k].trim() ? [i[k].trim()] : []])];
    est.campos = camposProjeto;
    const daBase = () => indice.imagens.filter(i => permitidos.has(i.acervo));
    const filtrados = () => daBase().filter(i => passaFiltro(i, est));
    function reiniciar() {
      est.filtros = {}; est.faixa = {}; est.estrutura = ''; est.estrutura_ml = null;
      regiao.value = ''; semente.value = '1'; amostraTocada = false;
      atualizarOrigens(); atualizarContagem();
    }
    function preencher(el, opcoes, atual, vazio) {
      el.disabled = !opcoes.length;
      el.replaceChildren(...limpos(vazio != null || el.disabled ? h('option', { value: '' }, el.disabled ? '—' : vazio) : null,
        opcoes.map(([v, label]) => h('option', { value: v, selected: String(v) === String(atual) }, label ?? v))));
    }
    function desenharFacetas(base) {
      const unicos = valores => [...new Set(valores.filter(x => x != null && x !== ''))].sort((a,b) => String(a).localeCompare(String(b),'pt-BR',{numeric:true}));
      const campos = camposProjeto.map(([k, titulo, f, todas]) => {
        const sel = est.filtros[k] || new Set();
        const cont = new Map();
        for (const i of base) if (passaFiltro(i, est, todas ? null : k)) for (const v of (f(i) || [])) {
          if (['fase', 'sexo', 'divisao'].includes(k) && !i[k]) continue;
          if (v != null && v !== '') cont.set(v, (cont.get(v) || 0) + 1);
        }
        const vals = unicos([...cont.keys(), ...sel]);
        const campo = h('select', { 'aria-label': titulo, onchange: e => {
          const v = e.target.value;
          if (!todas || !v) sel.clear();
          if (v) sel.has(v) ? sel.delete(v) : sel.add(v);
          est.filtros[k] = sel; atualizarContagem();
        } });
        preencher(campo, vals.map(v => [v, (todas && sel.has(v) ? '✓ ' : '') + (k === 'acervo' ? nomesAcervo.get(v) : ROTULOS_VALOR[v] || v) + ' (' + (cont.get(v) || 0) + ')']),
          todas ? '' : [...sel][0], 'Todos');
        return h('label', {}, titulo, campo, todas && sel.size > 0 && h('small', {}, [...sel].map(v => ROTULOS_VALOR[v] || v).join(' · ')));
      });
      for (const [titulo, k, ler] of [['Corte até (mm)','esp_max',i => i.espacamento_mm?.[2]],['Idade mínima','idade_min',i => i.idade],
          ['Idade máxima','idade_max',i => i.idade],['HU mínima da aorta','hu_min',i => i.hu_aorta]]) {
        const outros = { ...est, faixa: { ...est.faixa, [k]: null } };
        const op = unicos(base.filter(i => passaFiltro(i, outros)).map(ler).filter(Number.isFinite)).map(v => [v]);
        const campo = h('select', { 'aria-label': titulo, onchange: e => { est.faixa[k] = e.target.value === '' ? null : Number(e.target.value); atualizarContagem(); } });
        preencher(campo, op, est.faixa[k], 'Qualquer'); campos.push(h('label', {}, titulo, campo));
      }
      const candidatas = base.filter(i => passaFiltro(i, { ...est, estrutura: '' }));
      const volumes = (rows, de = i => i.volumes_ml || {}) => unicos(rows.flatMap(i => Object.keys(de(i)).filter(k => de(i)[k] > 0))).map(k => [k]);
      const estrutura = h('select', { 'aria-label': 'Estrutura no campo', onchange: e => { est.estrutura = e.target.value; est.estrutura_ml = null; atualizarContagem(); } });
      preencher(estrutura, volumes(candidatas, medidas), est.estrutura, 'Qualquer');
      const volume = h('select', { 'aria-label': 'Volume mínimo (ml)', onchange: e => { est.estrutura_ml = e.target.value ? Number(e.target.value) : null; atualizarContagem(); } });
      preencher(volume, unicos(candidatas.map(i => medidas(i)[est.estrutura]).filter(v => Number.isFinite(v) && v > 0)).map(v => [v]), est.estrutura_ml, 'Qualquer');
      campos.push(h('label', {}, 'Estrutura no campo', estrutura), h('label', {}, 'Volume mínimo (ml)', volume));
      facetasBox.replaceChildren(...campos);
      preencher(regiao, volumes(filtrados()), regiao.value, 'Imagem inteira');
    }
    function amostra(lista) {
      const n = Math.max(0, Math.min(Number(amostraN.value) || 0, lista.length));
      let a = (Number(semente.value) || 1) >>> 0;
      const rnd = () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
      const ids = lista.map((i) => i).sort((x, y) => (x.acervo.localeCompare(y.acervo) || x.id.localeCompare(y.id)));
      for (let i = ids.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [ids[i], ids[j]] = [ids[j], ids[i]]; }
      return ids.slice(0, n);
    }
    function atualizarContagem(soMeta) {
      sec3.querySelector('legend').textContent = escopo === 'publico' ? '4 · Filtros do acervo público' : '4 · Filtros do acervo próprio';
      const base = daBase(), lista = filtrados();
      if (!soMeta) desenharFacetas(base);
      const max = lista.length, alvo = Math.min(Number(meta.value) || 0, max);
      const n = amostraTocada ? Math.min(Number(amostraN.value), max) : alvo;
      const tamanhos = Array.from({length: max ? Math.min(max, 500) + 1 : 0}, (_,i) => [i]);
      if (max > 500) for (const v of [...new Set([alvo, n, max])].sort((a,b) => a-b)) if (v > 500) tamanhos.push([v]);
      preencher(amostraN, tamanhos, n);
      preencher(semente, max ? Array.from({length: 100}, (_,i) => [i + 1]) : [], semente.value || 1);
      const sorteio = amostra(lista);
      contagem.replaceChildren(...limpos(base.length ? h('b', {}, fmt(max) + ' de ' + fmt(base.length) + (base.length === 1 ? ' imagem' : ' imagens')) : 'Nenhuma imagem indexada neste acervo. Importe ou baixe imagens e atualize os filtros.',
        sorteio.length ? ' · Amostra de ' + sorteio.length + (sorteio.length === 1 ? ' imagem' : ' imagens') : null));
    }
    amostraN.onchange = () => { amostraTocada = true; atualizarContagem(true); };
    semente.onchange = () => atualizarContagem(true);
    async function lerImagens() {
      const [atualizado, novo] = await Promise.all([api('acervo/indice'), api('estado')]);
      if (!main.isConnected) return;
      indice = atualizado; acervos = novo.acervos || [];
      if (escopo === 'proprio' && !acervos.some(daOrigem)) { origemAcervo.value = 'publico'; escopo = 'publico'; }
      reiniciar();
    }
    let relogio;
    async function acompanharImagens() {
      if (!main.isConnected) return;
      try {
        if (!document.hidden) {
          const versao = await api('acervo/versao');
          if (versao.total !== indice.imagens.length || versao.gerado_em !== indice.gerado_em) await lerImagens();
        }
      } catch { /* O botão Atualizar imagens permite tentar novamente se o serviço estiver reiniciando. */ }
      if (main.isConnected) relogio = setTimeout(acompanharImagens, 5000);
    }
    relogio = setTimeout(acompanharImagens, 5000);
    aoSair = () => clearTimeout(relogio);
    const sec3 = h('fieldset', { class: 'secao inteira filtros-novo' }, h('legend', {}, '4 · Filtros do acervo público'),
      h('div', { class: 'linha-acoes' }, origemAcervo, h('button', { class: 'botao', type: 'button', onclick: async () => {
        try {
          await lerImagens();
        } catch (erro) { window.Forja.avisar(erro.message); }
      } }, 'Atualizar imagens'), h('button', { class: 'botao fantasma', type: 'button', onclick: reiniciar }, 'Limpar filtros')),
      contagem, facetasBox,
      h('div', { class: 'grade-filtros' }, h('label', {}, 'Imagens sorteadas', amostraN), h('label', {}, 'Semente do sorteio', semente), h('label', {}, 'Região de trabalho', regiao)));

    // ---- sala limpa e criação
    const salaLimpa = h('input', { type: 'checkbox', checked: true });
    const form = h('form', { class: 'form painel novo' }, sec1, sec2e, sec4, sec3,
      h('label', { class: 'linha inteira' }, salaLimpa, 'Sala limpa: o servidor recusa abrir pré-rótulos e coortes anteriores neste projeto'),
      h('small', { class: 'inteira' }, 'A licença do modelo depende da licença das imagens, dos pesos de partida e dos modelos que deram rótulo ou rascunho. A exportação para o treino grava tudo isso no LICENCAS.md.'),
      h('div', { class: 'inteira' }, h('button', { class: 'botao primario', type: 'submit' }, 'Criar projeto')));
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const erro = window.uiErroCampo;
      if (!form.elements.nome.value.trim()) return erro(form.elements.nome, 'Informe o nome do projeto.');
      const f = new FormData(form);
      const corpo = Object.fromEntries([...f.entries()]);
      const lista = filtrados(), sorteio = amostra(lista);
      const modalidades = new Set([...retreino.keys()].map(chave => tarefaPorId[chave.split('|')[0]].modalidade || 'TC'));
      if (modalidades.size > 1 || (modalidades.size && sorteio.some(i => !modalidades.has(i.modalidade)))) {
        erro(busca, 'As imagens e as tarefas devem ter a mesma modalidade. Confira o filtro de TC ou RM.'); return;
      }
      const ref = (fonte) => { const [tarefa, id] = fonte.split('|'); const t = tarefaPorId[tarefa], es = t.estruturas.find((x) => x.id === id) || { nome: id };
        return { tarefa, estrutura: id, nome_original: es.nome, motor: t.motor, licenca: t.licenca, modelo: modeloDe(t) }; };
      const linhas = [...novas, ...retreino.values()];
      if (!linhas.length || linhas.length > 255) { erro(sec2e.querySelector('.linha-acoes button'), 'Escolha de 1 a 255 estruturas.'); return; }
      if (linhas.some(l => l.fonte && !serve(tarefaPorId[l.fonte.split('|')[0]]))) { erro(licenca, 'A licença escolhida é incompatível com as tarefas selecionadas.'); return; }
      const usados = new Set();
      for (const [i,l] of linhas.entries()) {
        const chave = l.nome.trim().toLocaleLowerCase('pt-BR');
        const campo = form.querySelectorAll('.rotulo-forge input[type=text]')[i];
        if (!chave) return erro(campo, 'Dê nome à estrutura.');
        if (usados.has(chave) || chave === 'background') return erro(campo, 'Escolha um nome único e diferente de background.');
        usados.add(chave);
        if (l.origem === 'modelo' && !l.fonte) return erro(busca, 'Escolha a fonte da estrutura.');
      }
      const estruturas = linhas.map((l) => ({ nome: l.nome.trim(), cor: l.cor, origem: l.origem, revisar: l.revisar,
        ...(l.fonte ? (l.origem === 'modelo' ? { modelo: { ...ref(l.fonte), pos_processamento: !!l.pos } } : { partida: { tipo: 'segmentacao', ...ref(l.fonte) } }) : {}) }));
      Object.assign(corpo, {
        estrutura: corpo.estrutura || estruturas.map((x) => x.nome).join(', '),
        rotulo: estruturas[0].nome, cor: estruturas[0].cor, estruturas,
        segmentacoes: [],
        acervos_permitidos: est.filtros.acervo?.size ? [...est.filtros.acervo] : [...permitidos], sala_limpa: salaLimpa.checked,
        filtro_acervo: { chaves: Object.fromEntries(Object.entries(est.filtros).filter(([, v]) => v.size).map(([k, v]) => [k, [...v]])), faixas: est.faixa,
          estrutura_no_campo: est.estrutura ? { nome: est.estrutura, ml_minimo: est.estrutura_ml } : null },
        total_filtrado: lista.length, amostra: { n: sorteio.length, semente: Number(semente.value) || 1 },
        casos: sorteio.map((i) => ({ id: i.id, acervo: i.acervo })),
        regiao_trabalho: regiao.value ? `segmentations/${regiao.value}.nii.gz` : '',
        guias_modelos: [], partida: { tipo: 'vazio' }, modelo_base: null,
      });
      const criar = form.querySelector('button[type=submit]');
      if (criar.disabled) return;
      criar.disabled = true;
      try { const r = await api('projetos', { method: 'POST', body: JSON.stringify(corpo) }); if (main.isConnected) location.hash = '#/projeto/' + r.id; }
      catch (err) {
        criar.disabled = false;
        erro(/licen/i.test(err.message) ? licenca : /estrutura/i.test(err.message) ? busca : form.elements.nome, err.message);
      }
    });
    main.replaceChildren(...limpos(h('h1', {}, 'Treinar um novo modelo'),
      h('p', { class: 'lead' }, 'Escolha as estruturas, a licença do modelo e os acervos de origem. Monte a coorte e defina o protocolo de desenho antes do treino.'), form));
    desenharEstruturas();
    atualizarContagem();
  }

  // filtro do catálogo, o mesmo no catálogo e no Novo projeto
  /* As medidas do que a base publicou e do que os projetos já deixaram guardado na TC. */
  const medidas = i => ({ ...i.volumes_ml, ...i.guardadas_ml });
  function passaFiltro(i, est, ignorar) {
    for (const [k, , f, todas] of est.campos || FACETAS) {
      if (k === ignorar || !est.filtros[k] || !est.filtros[k].size) continue;
      const v = f(i) || [];
      if (todas ? ![...est.filtros[k]].every((x) => v.includes(x)) : !v.some((x) => est.filtros[k].has(x))) return false;
    }
    const fx = est.faixa;
    if (fx.esp_max != null && !(i.espacamento_mm?.[2] <= fx.esp_max)) return false;
    if (fx.idade_min != null && (i.idade == null || i.idade < fx.idade_min)) return false;
    if (fx.idade_max != null && (i.idade == null || i.idade > fx.idade_max)) return false;
    if (fx.hu_min != null && (i.hu_aorta == null || i.hu_aorta < fx.hu_min)) return false;
    if (est.estrutura && !(medidas(i)[est.estrutura] >= (est.estrutura_ml || 0.001))) return false;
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

  // ------------------------------------------------------------ banco local
  const ESTADO_DOWNLOAD = { 'na fila': 'Na fila', baixando: 'Baixando', reconectando: 'Reconectando', 'conferindo MD5': 'Conferindo o MD5',
    extraindo: 'Extraindo', convertendo: 'Convertendo DICOM', indexando: 'Indexando', pronto: 'Pronto' };
  const ESTADO_IMPORTACAO = { 'lendo a pasta': 'Lendo a pasta', 'lendo o DICOM': 'Lendo o DICOM', 'convertendo o DICOM': 'Convertendo o DICOM',
    'importando NIfTI': 'Importando NIfTI', indexando: 'Indexando', pronto: 'Pronto', falhou: 'Falhou' };
  const gb = (b) => b == null ? '—' : b >= 1e9 ? fmt(b / 1e9, b >= 1e11 ? 0 : 1) + ' GB' : fmt(b / 1e6, 0) + ' MB';
  const NOMES_MOD = { TC: 'TC', RM: 'RM' };
  const pedirAcao = (rota, dados) => api(rota, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Forge-Acao': '1' }, body: JSON.stringify(dados || {}) });

  async function paginaBanco(publicos = false) {
    const titulo = publicos ? 'Acervos Públicos' : 'DataBase Local';
    const main = h('main', { class: 'pagina banco' }, h('h1', {}, titulo), h('div', { class: 'vazio' }, 'Lendo o banco…'));
    montar(h('div', {}, topo(publicos ? 'publicos' : 'banco'), main, rodape()));
    const sel = new Set();
    let relogio = null, ultimo = null, filtroFonte = '', geracao = 0;
    aoSair = () => { clearTimeout(relogio); geracao++; };
    // campos do formulário de importação sobrevivem ao redesenho do progresso
    const pastaImp = h('input', { type: 'text', placeholder: 'Ex.: E:\\Exportacao_TPS\\Pelve_2026', 'aria-label': 'Pasta com DICOM ou NIfTI' });
    const nomeImp = h('input', { type: 'text', placeholder: 'Ex.: Pelve do serviço, 2026', 'aria-label': 'Nome do acervo importado' });
    const licImp = h('select', { 'aria-label': 'Licença ou regra de uso' },
      ['Própria do serviço: não distribuir', 'CC BY 4.0', 'CC0 1.0', 'CC BY-SA 4.0'].map((l) => h('option', {}, l)));
    async function desenhar(vez) {
      let b;
      try { b = await api('banco'); } catch (e) {
        if (vez !== geracao || !main.isConnected) return false;
        main.replaceChildren(...limpos(h('h1', {}, titulo), h('div', { class: 'vazio' }, e.message))); return false; }
      if (vez !== geracao || !main.isConnected) return false;
      ultimo = b;
      const dl = b.download || {}, prog = (dl.progresso && dl.progresso.fontes) || {}, imp = b.importacao || {};
      const presentes = b.locais.filter((a) => a.presente);
      const ocupado = presentes.reduce((s, a) => s + (a.tamanho_bytes || 0), 0);
      const totalCasos = presentes.reduce((s, a) => s + (a.casos || 0), 0), comEst = presentes.reduce((s, a) => s + (a.com_estruturas || 0), 0);

      // ---- neste computador
      const linhasLocais = b.locais.map((a) => h('tr', {},
        h('td', {}, h('b', {}, a.nome), h('div', { class: 'sub' }, a.origem || a.id)),
        h('td', {}, h('span', { class: 'chip ' + (a.classe_licenca === 'aberta' ? 'ok' : a.classe_licenca === 'propria' ? 'liso' : 'alerta'), title: a.atribuicao || '' }, a.licenca || '—')),
        h('td', { class: 'num' }, fmt(a.casos)),
        h('td', { class: 'num' }, a.com_estruturas ? fmt(a.com_estruturas) : h('span', { class: 'sub' }, 'nenhum')),
        h('td', {}, listaEstruturas(a.estruturas)),
        h('td', {}, (a.modalidades || []).map((m) => NOMES_MOD[m] || m).join(', ') || '—'),
        h('td', { class: 'num' }, a.presente ? gb(a.tamanho_bytes) : h('span', { class: 'chip erro', title: 'A pasta registrada não existe mais nesta estação' }, 'ausente')),
        h('td', {}, a.presente && a.casos ? h('a', { class: 'botao', href: '#/acervo?acervo=' + encodeURIComponent(a.id), html: icone(ICONES.imagens) + 'Ver imagens' }) : null)));
      const secLocal = h('section', { class: 'painel banco-secao' },
        h('div', { class: 'secao-cab' }, h('h2', {}, 'Neste computador'),
          h('div', { class: 'chips' }, h('span', { class: 'chip liso' }, `${presentes.length} acervos`), h('span', { class: 'chip liso' }, `${fmt(totalCasos)} imagens`),
            h('span', { class: 'chip ok' }, `${fmt(comEst)} com estruturas`), h('span', { class: 'chip liso' }, `${gb(ocupado)} ocupados`),
            h('span', { class: 'chip ' + (b.livre_bytes != null && b.livre_bytes < 20e9 ? 'alerta' : 'liso'), title: b.dados }, `${gb(b.livre_bytes)} livres no disco dos dados`))),
        linhasLocais.length ? h('table', { class: 'tabela' }, h('thead', {}, h('tr', {}, ['Acervo', 'Licença', 'Imagens', 'Com estruturas', 'Estruturas', 'Modalidade', 'Disco', ''].map((x) => h('th', {}, x)))),
          h('tbody', {}, linhasLocais)) : h('p', { class: 'ajuda' }, 'Nenhum acervo ainda. Importe uma pasta ou abra ',
          h('a', { href: '#/publicos' }, 'Acervos Públicos'), '.'));

      // ---- importar
      const impRodando = imp.rodando, ip = imp.progresso || {};
      const situacaoImp = ip.estado ? h('div', { class: 'progresso-linha' },
        h('span', { class: 'chip ' + (ip.estado === 'pronto' ? 'ok' : ip.estado === 'falhou' ? 'erro' : 'alerta') }, ESTADO_IMPORTACAO[ip.estado] || ip.estado),
        ip.total ? ` ${ip.feitos || 0} de ${ip.total} casos` : '', ip.acervo ? h('span', { class: 'sub' }, ' · ' + ip.acervo) : null,
        ip.erro ? h('span', { class: 'fontes-erro' }, ' ' + ip.erro) : null,
        ip.falhas && ip.falhas.length ? h('details', {}, h('summary', {}, `${ip.falhas.length} avisos`), h('ul', {}, ip.falhas.map((f) => h('li', {}, f)))) : null,
        impRodando && ip.total ? h('div', { class: 'barra' }, h('i', { style: `width:${(100 * (ip.feitos || 0) / ip.total).toFixed(1)}%` })) : null) : null;
      const secImp = h('section', { class: 'painel banco-secao' },
        h('div', { class: 'secao-cab' }, h('h2', {}, 'Importar imagens e estruturas próprias')),
        h('p', { class: 'ajuda' }, h('b', {}, 'DICOM: '), 'uma pasta com as séries de TC ou RM e, se houver, o RTSTRUCT ou o DICOM SEG. Cada série vira um caso, e cada estrutura vira uma máscara na grade da imagem. ',
          h('b', {}, 'NIfTI: '), 'uma pasta por caso com a imagem (imagem.nii.gz ou ct.nii.gz) e uma subpasta estruturas/ ou segmentations/ com uma máscara por estrutura. ',
          'O código do caso é um pseudônimo. Revise os pixels, os nomes e os textos antes de qualquer transferência autorizada. A DataBase Local pode conter dados identificáveis.'),
        h('div', { class: 'form form-grade' },
          h('label', { class: 'inteira' }, 'Pasta', h('div', { class: 'campo-com-botao' }, pastaImp,
            h('button', { class: 'botao', type: 'button', html: icone(ICONES.pasta) + 'Procurar…', onclick: async (e) => {
              e.currentTarget.disabled = true;
              try { const r = await pedirAcao('acervo/escolher_pasta'); if (r.pasta) { pastaImp.value = r.pasta; } }
              catch (erro) { window.Forja.avisar(erro.message); } finally { e.target.closest('button').disabled = false; }
            } }))),
          h('label', {}, 'Nome do acervo', nomeImp),
          h('label', {}, 'Licença ou regra de uso', licImp)),
        h('div', { class: 'linha-acoes' },
          h('button', { class: 'botao primario', type: 'button', disabled: impRodando, onclick: async (e) => {
            if (!pastaImp.value.trim()) { pastaImp.focus(); return; }
            if (!nomeImp.value.trim()) { nomeImp.focus(); return; }
            e.target.disabled = true;
            try { await pedirAcao('acervo/importar', { pasta: pastaImp.value.trim(), nome: nomeImp.value.trim(), licenca: licImp.value }); vigiar(); }
            catch (erro) { window.Forja.avisar(erro.message); e.target.disabled = false; }
          } }, impRodando ? 'Importando…' : 'Importar'),
          h('span', { class: 'ajuda' }, 'A imagem de outro serviço só entra no treino com a autorização dele. O modelo treinado com imagens próprias não leva as imagens, mas a licença dele é decisão do serviço.')),
        situacaoImp);

      // ---- acervos públicos
      const termo = filtroFonte.trim().toLowerCase();
      const fontes = b.fontes.filter((f) => !termo || [f.nome, f.descricao, (f.regiao || []).join(' '), (f.modalidade || []).join(' '), (f.estruturas_publicadas || []).join(' ')].join(' ').toLowerCase().includes(termo));
      const selecionadas = b.fontes.filter((f) => sel.has(f.id));
      const somaSel = selecionadas.reduce((s, f) => s + (f.tamanho_disco || f.tamanho_download || 0), 0);
      const cartaoFonte = (f) => {
        const p = dl.rodando ? prog[f.id] : null;
        const precisa = f.tamanho_disco || f.tamanho_download || 0;
        const semEspaco = b.livre_bytes != null && precisa > b.livre_bytes;
        const automatico = ['zenodo', 'tcia', 'http'].includes(f.tipo);
        let situacao, barra = null;
        if (p) {
          const pct = p.casos_total ? 100 * (p.casos_feitos || 0) / p.casos_total : p.total ? 100 * (p.baixado || 0) / p.total : 0;
          situacao = h('span', { class: 'chip alerta' }, (ESTADO_DOWNLOAD[p.estado] || p.estado) + (p.casos_total ? ` · ${p.casos_feitos || 0} de ${p.casos_total} estudos` : p.total ? ` · ${Math.floor(pct)}%` : ''));
          barra = h('div', { class: 'barra' }, h('i', { style: `width:${pct.toFixed(1)}%` }));
        } else if (f.presente) situacao = h('span', { class: 'chip ok' }, 'Nesta estação');
        else situacao = h('span', { class: 'chip liso' }, automatico ? 'Não baixado' : 'Download manual');
        const acao = !automatico
          ? h('a', { class: 'botao fantasma', href: f.fonte, target: '_blank', rel: 'noopener noreferrer' }, 'Abrir a fonte')
          : f.presente ? h('a', { class: 'botao', href: '#/acervo?acervo=' + encodeURIComponent(f.id) }, 'Ver imagens')
            : h('button', { class: 'botao primario', type: 'button', disabled: dl.rodando || semEspaco, title: semEspaco ? 'Espaço livre insuficiente no disco dos dados' : null,
              html: icone(ICONES.baixar) + 'Baixar', onclick: async (e) => {
                e.currentTarget.disabled = true;
                try { await pedirAcao('acervo/baixar', { fontes: [f.id] }); vigiar(); } catch (erro) { window.Forja.avisar(erro.message); e.target.closest('button').disabled = false; }
              } });
        return h('article', { class: 'fonte-cartao' + (f.presente ? ' presente' : '') },
          h('div', { class: 'fonte-cab' },
            automatico && !f.presente ? h('input', { type: 'checkbox', checked: sel.has(f.id), disabled: dl.rodando, 'aria-label': 'Selecionar ' + f.nome,
              onchange: (e) => { e.target.checked ? sel.add(f.id) : sel.delete(f.id); vigiar(); } }) : null,
            h('h3', {}, f.nome)),
          h('div', { class: 'chips' },
            h('span', { class: 'chip ' + (f.classe_licenca === 'aberta' ? 'ok' : 'alerta'), title: f.classe_licenca === 'compartilha_igual' ? 'CC BY-SA: o modelo treinado com estas imagens sai sob CC BY-SA' : f.atribuicao }, f.licenca),
            (f.modalidade || []).map((m) => h('span', { class: 'chip liso' }, NOMES_MOD[m] || m)),
            (f.regiao || []).map((r) => h('span', { class: 'chip liso' }, NOMES_TOPO[r] || r)),
            f.formato_estruturas ? h('span', { class: 'chip liso', title: 'Formato das estruturas na fonte; a THE FORGE converte para NIfTI' }, f.formato_estruturas) : null),
          h('p', {}, f.descricao),
          h('p', { class: 'fonte-estruturas' }, h('b', {}, 'Estruturas: '), (f.estruturas_publicadas || []).join(', ') || '—'),
          h('div', { class: 'fonte-rodape' },
            h('div', { class: 'fonte-numeros' },
              h('span', {}, h('b', {}, f.casos != null ? fmt(f.casos) : '—'), ' casos'),
              h('span', { title: 'Tamanho do download' }, h('b', {}, gb(f.tamanho_download)), ' de download'),
              h('span', { title: 'Espaço que o acervo ocupa no disco depois de convertido' }, h('b', {}, gb(f.tamanho_disco)), ' no disco')),
            situacao, acao),
          barra,
          p && p.aviso ? h('p', { class: 'sub' }, p.aviso) : null);
      };
      const erroDl = dl.progresso && dl.progresso.erro && !dl.rodando ? h('p', { class: 'fontes-erro' }, 'O último download parou: ' + dl.progresso.erro) : null;
      const secPublicos = h('section', { class: 'painel banco-secao' },
        h('div', { class: 'secao-cab' }, h('h2', {}, 'Acervos públicos para baixar'),
          h('input', { type: 'search', class: 'busca-fonte', placeholder: 'Filtrar: pelve, RM, fígado, RTSTRUCT…', value: filtroFonte,
            oninput: (e) => { filtroFonte = e.target.value; clearTimeout(relogio); relogio = setTimeout(vigiar, 250); } })),
        h('p', { class: 'fontes-alerta' }, h('strong', {}, 'Só licenças que permitem uso comercial. '),
          'A THE FORGE não redistribui imagens: o download sai da fonte original direto para este computador, e só roda online. Do TCIA, cada série tem a licença conferida, e a não comercial é recusada. Para uma estação sem internet, use os botões de pacote offline acima.'),
        erroDl,
        selecionadas.length ? h('div', { class: 'barra-selecao' },
          h('span', {}, h('b', {}, selecionadas.length), ` selecionados · cerca de ${gb(somaSel)} no disco · ${gb(b.livre_bytes)} livres`),
          h('button', { class: 'botao primario', type: 'button', disabled: dl.rodando || (b.livre_bytes != null && somaSel > b.livre_bytes), onclick: async (e) => {
            e.target.disabled = true;
            try { await pedirAcao('acervo/baixar', { fontes: [...sel] }); sel.clear(); vigiar(); } catch (erro) { window.Forja.avisar(erro.message); e.target.disabled = false; }
          } }, 'Baixar os selecionados'),
          h('button', { class: 'botao fantasma', type: 'button', onclick: () => { sel.clear(); vigiar(); } }, 'Limpar')) : null,
        h('div', { class: 'grade-fontes' }, fontes.map(cartaoFonte)),
        b.excluidos && b.excluidos.length ? h('details', { class: 'excluidos' },
          h('summary', {}, `Fora da lista por licença não comercial (${b.excluidos.length})`),
          h('ul', {}, b.excluidos.map((x) => h('li', {}, h('b', {}, x.nome), ' · ', x.licenca, x.motivo ? ' · ' + x.motivo : '')))) : null);

      // ---- levar offline
      const pacote = b.transporte || {};
      const ocupadoOffline = !!(pacote.rodando || dl.rodando || imp.rodando);
      const chegou = pacote.modo === 'instalar';
      const secOffline = h('section', { class: 'painel banco-secao offline' },
        h('div', { class: 'secao-cab' }, h('h2', {}, 'Pacote offline'),
          h('div', { class: 'linha-acoes' }, ...[true, false].map(importar =>
            h('button', { type: 'button', class: 'botao' + (importar ? ' primario' : ''),
              disabled: ocupadoOffline || (!importar && !presentes.some(a => a.classe_licenca !== 'propria' && a.casos)),
              onclick: async e => {
                const botao = e.currentTarget;
                botao.disabled = true;
                try {
                  const { pasta } = await pedirAcao('acervo/escolher_pasta');
                  if (!pasta) return;
                  await pedirAcao(importar ? 'acervo/instalar_offline' : 'acervo/bundle_offline', importar ? { pasta } : { destino: pasta });
                  vigiar();
                } catch (erro) { window.Forja.avisar(erro.message); } finally { botao.disabled = false; }
              } }, importar ? 'Importar pacote offline' : 'Montar pacote offline')))),
        h('p', { class: 'ajuda' }, 'Para importar, escolha a pasta TheForge_Offline que contém o manifesto. Para montar, escolha o destino. Só entram acervos públicos autorizados.'),
        h('div', { role: 'status', class: pacote.erro ? 'aviso-erro' : 'ajuda' }, pacote.rodando ?
          (chegou ? 'Verificando os arquivos e indexando as imagens…' : 'Copiando os casos e calculando as somas de verificação…') :
          pacote.erro || (pacote.resultado ? (chegou ? 'Pacote importado. Imagens disponíveis na DataBase Local.' : 'Pacote criado em ' + pacote.resultado) : '')));

      const busca = main.querySelector('.busca-fonte');
      const foco = busca && document.activeElement === busca;
      const descricao = publicos
        ? 'Explore as fontes de TC e RM, confira a licença e o espaço em disco e escolha o que baixar. Os acervos instalados ficam disponíveis na DataBase Local.'
        : 'Consulte as imagens e estruturas deste computador e importe arquivos DICOM, RTSTRUCT ou NIfTI. Abra o índice para filtrar por modalidade, região e contraste.';
      main.replaceChildren(...limpos(
        h('h1', {}, titulo), h('p', { class: 'lead' }, descricao),
        h('div', { class: 'atalhos-banco' },
          h('a', { class: 'botao', href: publicos ? '#/banco' : '#/publicos' }, publicos ? 'DataBase Local' : 'Acervos Públicos'),
          h('a', { class: 'botao', href: '#/acervo' }, 'Explorar imagens indexadas')),
        publicos ? [secOffline, secPublicos] : [secLocal, secImp, secOffline]));
      if (foco) {
        const campo = main.querySelector('.busca-fonte');
        campo.focus({ preventScroll: true });
        campo.setSelectionRange(busca.selectionStart, busca.selectionEnd);
      }
      return dl.rodando || imp.rodando || pacote.rodando;
    }
    function listaEstruturas(lista) {
      if (!lista || !lista.length) return h('span', { class: 'sub' }, '—');
      const mostrar = lista.slice(0, 6);
      return h('div', { class: 'mini-lista', title: lista.join(', ') }, mostrar.map((e) => h('span', { class: 'mini' }, e)),
        lista.length > mostrar.length ? h('span', { class: 'sub' }, ` +${lista.length - mostrar.length}`) : null);
    }
    async function vigiar() {
      clearTimeout(relogio);
      const vez = ++geracao;
      const rodando = await desenhar(vez);
      if (!main.isConnected || vez !== geracao) return;
      if (rodando && vez === geracao && main.isConnected) relogio = setTimeout(vigiar, 2500);
    }
    vigiar();
  }

  async function paginaAcervo(params) {
    const projetoAlvo = params.get('projeto');
    const filtros = {}, faixa = { esp_max: null, idade_min: null, idade_max: null, hu_min: null }, sel = new Set();
    let busca = '', limite = 200;
    const lado = h('aside', { class: 'filtros' }), area = h('section', {});
    montar(h('div', {}, topo('acervo'), h('main', { class: 'pagina' },
      h('h1', {}, 'Imagens disponíveis'),
      h('p', { class: 'lead' }, 'Imagens indexadas no computador. Filtre por modalidade, topografia, contraste, espessura de corte e licença. Confira a estimativa de contraste na imagem.'),
      h('p', { class: 'atalho-banco' }, 'Para baixar acervos públicos, importar as imagens do serviço ou levar o banco offline, abra o ',
        h('a', { href: '#/banco' }, 'DataBase Local'), '.'),
      h('div', { class: 'acervo' }, lado, area)), rodape()));
    if (params.get('acervo')) filtros.acervo = new Set([params.get('acervo')]);
    area.append(h('div', { class: 'vazio' }, 'Lendo o índice…'));
    let indice;
    try { indice = await api('acervo/indice'); if (!area.isConnected) return; } catch (e) { area.replaceChildren(...limpos(h('div', { class: 'vazio' }, e.message))); return; }
    if (!indice.imagens.length) { area.replaceChildren(...limpos(h('div', { class: 'vazio' }, 'Índice vazio. Importe uma pasta na DataBase Local ou baixe uma fonte em Acervos Públicos.'))); return; }
    let projeto = null;
    if (projetoAlvo) { try { projeto = await api('projeto/' + encodeURIComponent(projetoAlvo)); } catch (e) { projeto = null; } }
    const chaveCaso = (c) => JSON.stringify([c.acervo, c.original || c.id]);
    const jaNoProjeto = new Set(projeto ? projeto.casos.map(chaveCaso) : []);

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
        acoes.push(h('button', { class: 'botao', type: 'button', onclick: () => { lista.slice(0, 500).forEach((i) => sel.add(chaveCaso(i))); atualizar(); } }, 'Marcar os filtrados (até 500)'),
          h('button', { class: 'botao primario', type: 'button', disabled: !novos.length, onclick: async () => {
            const casos = indice.imagens.filter((i) => novos.includes(chaveCaso(i))).map((i) => ({ id: i.id, acervo: i.acervo }));
            try { const r = await api(`projeto/${encodeURIComponent(projeto.id)}/casos`, { method: 'POST', body: JSON.stringify({ casos }) }); location.hash = '#/projeto/' + projeto.id; window.Forja.avisar(`${r.adicionados} imagens adicionadas.`); }
            catch (e) { window.Forja.avisar(e.message); }
          } }, `Adicionar ${novos.length} a ${projeto.nome}`));
      }
      acoes.push(h('button', { class: 'botao fantasma', type: 'button', html: icone(ICONES.baixar) + 'Baixar lista (JSON)', onclick: () => baixar(lista) }));
      area.replaceChildren(...limpos(
        h('div', { class: 'resultado-cab' }, h('b', {}, fmt(lista.length)), ` de ${fmt(indice.total)} imagens`, projeto ? h('span', { class: 'chip ok' }, 'Escolhendo para ' + projeto.nome) : null,
          h('div', { class: 'direita' }, acoes)),
        h('table', { class: 'tabela' },
          h('thead', {}, h('tr', {}, (projeto ? [''] : []).concat(['Imagem', 'Estudo', 'Topografias', 'Contraste', 'Voxel (mm)', 'Cortes', 'Idade', 'Sexo', 'Patologia', 'Licença']).map((t) => h('th', {}, t)))),
          h('tbody', {}, lista.slice(0, limite).map((i) => h('tr', {},
            projeto ? h('td', {}, jaNoProjeto.has(chaveCaso(i)) ? h('span', { title: 'Já está no projeto' }, '✓') :
              h('input', { type: 'checkbox', checked: sel.has(chaveCaso(i)), onchange: (e) => { e.target.checked ? sel.add(chaveCaso(i)) : sel.delete(chaveCaso(i)); atualizar(); } })) : null,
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
    const main = h('main', { class: 'pagina gpu' }, h('h1', {}, 'GPU na nuvem'),
      h('p', { class: 'lead' }, 'Planeje o experimento com seu agente, uma pergunta por vez. Compare alternativas e defina os limites antes de escrever código ou alugar uma GPU.'));
    montar(h('div', {}, topo('gpu'), main, rodape()));
    const doc = h('article', { class: 'doc' }, h('p', {}, 'Carregando roteiro…'));
    main.append(doc);
    let guia;
    try { guia = await api('docs/gpu'); } catch (e) { doc.textContent = e.message; return; }
    if (!main.isConnected) return;
    const partes = guia.split(/^## Referência técnica\s*$/m);
    const roteiro = partes[0].trim();
    const modos = [
      ['Começar do zero', 'Comece pela finalidade e investigue as premissas comigo.'],
      ['Retomar o debate', 'Peça meu resumo de retomada sem dados privados. Identifique o que mudou e a decisão pendente.'],
      ['Questionar um plano', 'Peça meu plano sem dados privados. Procure a hipótese mais frágil e pergunte como poderíamos refutá-la.']
    ];
    const lista = h('select', { id: 'gpu-modo' }, modos.map(([nome], i) => h('option', { value: i }, nome)));
    const aviso = h('p', { role: 'status', class: 'gpu-status' });
    const texto = () => '# THE FORGE · Debate antes da execução\n\n' + modos[lista.selectedIndex][1] +
      '\n\nA primeira mensagem deve conter exatamente uma pergunta. Aguarde a minha resposta.\n\n' + roteiro;
    const campo = h('textarea', { class: 'gpu-copia', readonly: true, hidden: true, 'aria-label': 'Roteiro para copiar' });
    const ver = h('details', {}, h('summary', {}, 'Ler as nove rodadas de discussão'), doc);
    function atualizar() {
      campo.hidden = true; aviso.textContent = '';
      doc.innerHTML = markdown(texto().replace(/^# .*\n/, '').replace(/^# GPU na nuvem\s*$/m, ''));
    }
    lista.addEventListener('change', atualizar);
    const copiar = h('button', { class: 'botao primario', type: 'button', onclick: async () => {
      try {
        await navigator.clipboard.writeText(texto());
        campo.hidden = true; aviso.textContent = 'Roteiro copiado. Cole no agente e responda à primeira pergunta.';
      } catch (_) {
        campo.hidden = false; campo.value = texto(); campo.focus(); campo.select();
        aviso.textContent = 'Copie o texto selecionado com Ctrl+C e cole no seu agente.';
      }
    } }, 'Copiar para o agente');
    const baixar = h('button', { class: 'botao', type: 'button', onclick: () => {
      const url = URL.createObjectURL(new Blob([texto()], { type: 'text/markdown;charset=utf-8' }));
      const a = h('a', { href: url, download: 'THE-FORGE-debate-GPU.md' });
      a.click(); setTimeout(() => URL.revokeObjectURL(url), 3000);
    } }, 'Baixar roteiro .md');
    main.append(h('section', { class: 'painel gpu-painel' },
      h('label', { for: 'gpu-modo' }, 'Onde você quer começar?'),
      h('div', { class: 'linha-acoes' }, lista, copiar, baixar),
      h('p', {}, 'Cole o roteiro no Codex, Claude ou outro agente. No fim da sessão, peça um resumo para retomar depois.'),
      h('p', { class: 'ajuda' }, 'Apenas o roteiro é copiado. Nenhum projeto é enviado e nenhuma GPU é contratada. Não cole dados de pacientes nem credenciais.'),
      aviso, campo), ver);
    atualizar();
    if (partes[1]) main.append(h('details', {}, h('summary', {}, 'Consultar o guia técnico após o planejamento'),
      h('article', { class: 'doc', html: markdown(partes[1]) })));
  }

  // ------------------------------------------------------------ forja
  function paginaForja(pid, cid, eid) {
    const raiz = h('div', {}), endereco = (caso, est) => `#/forja/${encodeURIComponent(pid)}/${encodeURIComponent(caso)}` + (est ? '?estrutura=' + encodeURIComponent(est) : '');
    montar(raiz);
    forjaAtual = window.Forja.montar(raiz, pid, cid, {
      estrutura: eid || null,
      aoSair: () => { location.hash = '#/projeto/' + encodeURIComponent(pid); },
      abrirCaso: (caso, est) => { location.hash = endereco(caso, est); },
      // O endereço acompanha a estrutura em edição sem reabrir a TC.
      aoTrocarEstrutura: (est) => { hashAnterior = endereco(cid, est); history.replaceState(null, '', hashAnterior); },
      segmentar: async () => avisoSegmentacao(await segmentar(pid, [cid])),
      voltarSuite: naSuite ? voltarParaSuite : null,
    });
  }

  // ------------------------------------------------------------ roteamento
  let aoSair = null;
  function montar(no) {
    if (aoSair) { aoSair(); aoSair = null; }
    app.replaceChildren(...limpos(no)); window.scrollTo(0, 0); rolagem();
    sinalizar('pronta');
  }
  function rolagem() { const t = document.querySelector('.topo'); if (t) t.classList.toggle('rolado', window.scrollY > 24); }
  window.addEventListener('scroll', rolagem, { passive: true });
  let hashAnterior = location.hash, saindo = false;
  async function rotear() {
    if (saindo) return;  // vale o último endereço pedido, lido quando a gravação terminar
    if (forjaAtual) {
      saindo = true;
      try {
        const falha = await forjaAtual.salvarTudo();
        if (falha && !await window.Forja.perguntar(`O desenho não foi salvo: ${falha}. Sair e perder as mudanças?`, 'Sair sem salvar', 'Ficar aqui')) { history.replaceState(null, '', hashAnterior); return; }
      } finally { saindo = false; }
      forjaAtual.desmontar(); forjaAtual = null;
    }
    hashAnterior = location.hash;
    const [caminho, consulta] = (location.hash.replace(/^#/, '') || '/').split('?');
    const partes = caminho.split('/').filter(Boolean).map(decodeURIComponent);
    const telas = ['projetos','projeto','novo','acervo','banco','publicos','gpu','forja'];
    sinalizar('guia:' + (telas.includes(partes[0]) ? partes[0] : ''));
    const params = new URLSearchParams(consulta || '');
    document.title = 'THE FORGE';
    if (!partes.length) return landing();
    if (partes[0] === 'projetos') return paginaProjetos();
    if (partes[0] === 'projeto' && partes[1]) return paginaProjeto(partes[1]);
    if (partes[0] === 'novo') return paginaNovo();
    if (partes[0] === 'acervo') return paginaAcervo(params);
    if (partes[0] === 'banco') return paginaBanco();
    if (partes[0] === 'publicos') return paginaBanco(true);
    if (partes[0] === 'gpu') return paginaGpu();
    if (partes[0] === 'forja' && partes[2]) { document.title = `${partes[2]} · Forja`; return paginaForja(partes[1], partes[2], params.get('estrutura')); }
    return landing();
  }
  window.addEventListener('hashchange', rotear);
  window.addEventListener('beforeunload', (e) => { if (forjaAtual && forjaAtual.sujo()) { e.preventDefault(); e.returnValue = ''; } });
  (async () => {
    try { estado = await api('estado'); } catch (e) { estado = null; }
    rotear();
  })();
})();
