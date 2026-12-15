/* A Forja: editor de uma estrutura sobre a TC, com guias somente leitura.
   Volume em RAS, índice (z*ny + y)*nx + x. Telas na convenção radiológica: direita do paciente à esquerda da tela,
   anterior no alto da axial, superior no alto da coronal e da sagital, anterior à esquerda da sagital. */
(function () {
  'use strict';
  const limpos = (...f) => f.flat(Infinity).filter((x) => x != null && x !== false);
  const CAMINHOS = {
    pointer: 'M4 3l15 9-7 2-3 7z', pencil: 'M4 16L16 4l4 4L8 20H4zM14 6l4 4',
    brush: 'M14 4l6 6-8 8-6-6zM6 12c-5 0-1 8-5 9 6 1 11-1 11-3', eraser: 'M3 14L14 3l7 7-11 11H6zM8 9l7 7M10 21h11',
    pan: 'M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3',
    window: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 3v18M15 5v14M18 8v8',
    zoomIn: 'M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM15 15l6 6M10 7v6M7 10h6', zoomOut: 'M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM15 15l6 6M7 10h6',
    fit: 'M3 9V3h6M15 3h6v6M21 15v6h-6M9 21H3v-6M7 7h10v10H7z', interpolate: 'M3 4h18M3 20h18M5 8h14M7 12h10M5 16h14',
    undo: 'M8 4L3 9l5 5M3 9h10a7 7 0 0 1 0 14', redo: 'M16 4l5 5-5 5M21 9H11a7 7 0 0 0 0 14',
    maximizar: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5', olho: 'M2 12s4-6 10-6 10 6 10 6-4 6-10 6S2 12 2 12ZM12 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4',
    olhoFechado: 'M2 12s4 5 10 5 10-5 10-5M4 20 20 4', layout: 'M3 4h18v16H3zM14 4v16M14 12h7', voltar: 'M19 12H5M11 6l-6 6 6 6',
  };
  const NOMES = {
    pointer: 'Navegar (V)', pencil: 'Lápis: contorno fechado (P; Alt apaga)', brush: 'Pincel (B)', eraser: 'Borracha (E)', pan: 'Arrastar (H ou espaço)',
    window: 'Janela e nível (W)', zoomIn: 'Aproximar', zoomOut: 'Afastar', fit: 'Enquadrar (F)', interpolate: 'Interpolar cortes vazios (I)',
    undo: 'Desfazer (Ctrl+Z)', redo: 'Refazer (Ctrl+Y)',
  };
  const svg = (k, tam) => `<svg viewBox="0 0 24 24" ${tam ? `width="${tam}" height="${tam}"` : ''} fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${CAMINHOS[k]}"/></svg>`;
  const JANELAS = [['Angio', 800, 200], ['Mediastino', 350, 40], ['Pulmão', 1500, -600], ['Osso', 1800, 400]];

  function h(tag, attrs, ...filhos) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === 'class') el.className = v; else if (k === 'html') el.innerHTML = v;
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v); else el.setAttribute(k, v === true ? '' : v);
    }
    for (const f of filhos.flat(Infinity)) if (f != null && f !== false) el.append(f instanceof Node ? f : document.createTextNode(String(f)));
    return el;
  }
  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

  // ---------------------------------------------------------------- contorno suave
  // Marching squares e dois passos de Chaikin. A camada editável usa a fatia ampliada 2x (vizinho mais próximo);
  // as guias, a grade original, que corta a escada de voxel em diagonal.
  // GUARDA: a ampliação 2x mantém a extensão de um voxel isolado; sem ela, um vaso de 1 a 3 voxels encolhe pela metade.
  const SEG = { 8: [['L', 'T']], 4: [['T', 'R']], 2: [['R', 'B']], 1: [['B', 'L']], 7: [['T', 'L']], 11: [['R', 'T']], 13: [['B', 'R']], 14: [['L', 'B']],
    12: [['L', 'R']], 3: [['R', 'L']], 6: [['T', 'B']], 9: [['B', 'T']], 10: [['L', 'T'], ['R', 'B']], 5: [['T', 'R'], ['B', 'L']] };
  function contornos(campo, w, h, F = 2) {
    const W = w * F, H = h * F;
    const v = (I, J) => (I < 0 || J < 0 || I >= W || J >= H) ? 0 : campo[Math.floor(J / F) * w + Math.floor(I / F)];
    const prox = new Map();
    const chave = (X, Y) => (X + 2) * 65536 + (Y + 2);
    const ponto = { T: (i, j) => chave(2 * i + 1, 2 * j), R: (i, j) => chave(2 * i + 2, 2 * j + 1), B: (i, j) => chave(2 * i + 1, 2 * j + 2), L: (i, j) => chave(2 * i, 2 * j + 1) };
    for (let j = -1; j < H; j++) for (let i = -1; i < W; i++) {
      const c = v(i, j) * 8 + v(i + 1, j) * 4 + v(i + 1, j + 1) * 2 + v(i, j + 1);
      const s = SEG[c]; if (!s) continue;
      for (const [a, b] of s) prox.set(ponto[a](i, j), ponto[b](i, j));
    }
    const laços = [], visto = new Set();
    for (const ini of prox.keys()) {
      if (visto.has(ini)) continue;
      const laço = []; let k = ini;
      while (k !== undefined && !visto.has(k)) {
        visto.add(k);
        // GUARDA: o ponto vem em coordenada dobrada de sub-célula; o centro da sub-célula I fica no voxel (I + 0.5) / F - 0.5.
        laço.push([((Math.floor(k / 65536) - 2) / 2 + 0.5) / F - 0.5, (((k % 65536) - 2) / 2 + 0.5) / F - 0.5]);
        k = prox.get(k);
      }
      if (laço.length > 2) laços.push(chaikin(chaikin(laço)));
    }
    return laços;
  }
  function chaikin(p) {
    const q = [], n = p.length;
    for (let i = 0; i < n; i++) {
      const a = p[i], b = p[(i + 1) % n];
      q.push([0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]], [0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]]);
    }
    return q;
  }

  // ---------------------------------------------------------------- editor
  function montar(raiz, pid, cid, opcoes) {
    const E = {
      ferramenta: 'brush', diametro: Number(localStorage.getItem('forja.diametro')) || 3, wl: null, suave: true, cruz: true,
      opacGuias: 0.9, visiveis: new Set(), editavelVisivel: true, desfazer: [], refazer: [], sujo: false, versao: 0,
      ativo: 'axial', layout: 'tres', maximo: null, ocupado: false, fechado: false, segundos: 0, ultimoToque: 0,
    };
    let meta, nx, ny, nz, sp, vol, cam, mask, pos;
    const planos = {}, controle = new AbortController(), observadores = [];
    const requisitar = (url, opcoes = {}) => fetch(url, { ...opcoes, signal: controle.signal, headers: { ...opcoes.headers, 'X-Forge-Acao': '1' } });
    async function binario(url) {
      const resp = await requisitar(url);
      if (!resp.ok) throw new Error((await resp.json()).erro);
      return resp.arrayBuffer();
    }
    const cacheImg = new Map(), cacheLaços = new Map();
    let pedido = false, traço = null, espaço = false, radial = null, hover = null;

    // ------------------------------------------------ estrutura
    const ferramentas = h('div', { class: 'ferramentas', role: 'toolbar', 'aria-label': 'Ferramentas' });
    const area = h('div', { class: 'planos', 'data-layout': 'tres' });
    const lateral = h('aside', { class: 'lateral' });
    const status = { pos: h('span', {}, ''), hu: h('span', {}, ''), wl: h('span', {}, ''), zoom: h('span', {}, ''), tempo: h('span', {}, ''), msg: h('span', { class: 'msg' }, '') };
    const titulo = h('div', { class: 'titulo' }, 'Carregando…');
    const seletorEstrutura = h('span', {});
    // GUARDA: toda chamada leva a estrutura; sem ela o servidor abre a primeira, e o salvar iria para outra máscara.
    const qEstr = () => (meta && meta.estrutura) || opcoes.estrutura ? 'estrutura=' + encodeURIComponent((meta && meta.estrutura) || opcoes.estrutura) : '';
    const raizForja = h('div', { class: 'forja' },
      h('div', { class: 'forja-topo' }, h('a', { class: 'marca', href: '#/', translate: 'no' }, 'THE FORGE'), titulo,
        h('div', { class: 'direita' },
          h('button', { class: 'botao fantasma', title: 'Alternar entre axial grande com coronal e sagital, ou só a axial (M)', html: svg('layout', 16) + 'Layout', onclick: () => alternarLayout() }),
          seletorEstrutura,
          opcoes.segmentar ? h('button', { class: 'botao fantasma', title: 'Pede a segmentação automática do projeto para esta série; o resultado aparece como guia ao reabrir', onclick: async (e) => {
            const b = e.currentTarget; b.disabled = true;
            try { aviso(await opcoes.segmentar(), 'ok'); } catch (erro) { aviso('Falha ao pedir a segmentação: ' + erro.message, 'erro'); } finally { b.disabled = false; }
          } }, 'Segmentar esta série') : null,
          h('button', { class: 'botao', html: svg('voltar', 16) + 'Projeto', onclick: () => opcoes.aoSair() }),
          opcoes.voltarSuite ? h('button', { class: 'botao', title: 'Volta para a página inicial da Local Suite', onclick: () => opcoes.voltarSuite() }, 'Voltar') : null)),
      ferramentas, area, lateral,
      h('div', { class: 'forja-status' }, status.pos, status.hu, status.wl, status.zoom, status.tempo, status.msg));
    raiz.append(raizForja);
    const carregando = h('div', { class: 'carregando' }, 'Carregando a TC…');
    area.append(carregando);

    function aviso(texto, tipo) { status.msg.textContent = texto; status.msg.className = 'msg ' + (tipo || ''); }

    // ------------------------------------------------ geometria dos planos
    const PL = {
      axial: { nome: 'Axial', w: () => nx, h: () => ny, sw: () => sp[0], sh: () => sp[1], fixo: 2,
        vox: (u, v) => [nx - 1 - u, ny - 1 - v, pos[2]], uv: (x, y, z) => [nx - 1 - x, ny - 1 - y], letras: ['D', 'E', 'A', 'P'] },
      coronal: { nome: 'Coronal', w: () => nx, h: () => nz, sw: () => sp[0], sh: () => sp[2], fixo: 1,
        vox: (u, v) => [nx - 1 - u, pos[1], nz - 1 - v], uv: (x, y, z) => [nx - 1 - x, nz - 1 - z], letras: ['D', 'E', 'S', 'I'] },
      sagital: { nome: 'Sagital', w: () => ny, h: () => nz, sw: () => sp[1], sh: () => sp[2], fixo: 0,
        vox: (u, v) => [pos[0], ny - 1 - u, nz - 1 - v], uv: (x, y, z) => [ny - 1 - y, nz - 1 - z], letras: ['A', 'P', 'S', 'I'] },
    };
    const idx = (x, y, z) => (z * ny + y) * nx + x;
    const dentro = (x, y, z) => x >= 0 && y >= 0 && z >= 0 && x < nx && y < ny && z < nz;
    const totalCortes = (k) => meta.forma_total[PL[k].fixo];
    const corteTC = (k) => pos[PL[k].fixo] + meta.caixa[PL[k].fixo][0];

    function criarPlano(k) {
      const canvas = h('canvas', {});
      const rotulo = h('div', { class: 'rotulo' });
      const corte = h('input', { type: 'range', min: 0, step: 1, 'aria-label': 'Corte ' + PL[k].nome });
      const letras = PL[k].letras.map((l, i) => h('span', { class: 'orientacao ' + ['o-e', 'o-d', 'o-c', 'o-b'][i] }, l));
      const max = h('button', { class: 'olho', title: 'Maximizar este plano', style: 'position:absolute;right:6px;top:6px;z-index:2', html: svg('maximizar', 16), onclick: () => maximizar(k) });
      const el = h('div', { class: 'plano', 'data-plano': k }, canvas, rotulo, letras, h('div', { class: 'corte' }, corte), max);
      area.append(el);
      const P = planos[k] = { k, el, canvas, ctx: canvas.getContext('2d'), rotulo, corte, zoom: 1, panX: 0, panY: 0, cw: 1, ch: 1, dpr: 1 };
      ajustarTamanho(P);
      corte.addEventListener('input', () => { pos[PL[k].fixo] = Number(corte.value); desenhar(); });
      const observador = new ResizeObserver(() => { if (!E.fechado) { ajustarTamanho(P); desenhar(); } });
      observador.observe(el); observadores.push(observador);
      canvas.addEventListener('pointerdown', (e) => apertar(P, e));
      canvas.addEventListener('pointermove', (e) => mover(P, e));
      canvas.addEventListener('pointerup', (e) => soltar(P, e));
      canvas.addEventListener('pointercancel', (e) => soltar(P, e));
      canvas.addEventListener('pointerleave', () => { if (hover && hover.P === P) { hover = null; desenhar(); } });
      canvas.addEventListener('wheel', (e) => roda(P, e), { passive: false });
      canvas.addEventListener('contextmenu', (e) => { e.preventDefault(); abrirRadial(P, e); });
      canvas.addEventListener('dblclick', () => { if (E.ferramenta === 'pointer' || E.ferramenta === 'pan') maximizar(k); });
    }
    function ajustarTamanho(P) {
      const r = P.el.getBoundingClientRect(); P.dpr = window.devicePixelRatio || 1;
      P.cw = Math.max(r.width, 1); P.ch = Math.max(r.height, 1);
      P.canvas.width = Math.round(P.cw * P.dpr); P.canvas.height = Math.round(P.ch * P.dpr);
    }
    function escala(P) {
      const G = PL[P.k];
      return Math.min(P.cw / (G.w() * G.sw()), P.ch / (G.h() * G.sh())) * 0.96 * P.zoom;
    }
    function origem(P) {
      const G = PL[P.k], S = escala(P);
      return [P.cw / 2 + P.panX - ((G.w() - 1) / 2) * G.sw() * S, P.ch / 2 + P.panY - ((G.h() - 1) / 2) * G.sh() * S];
    }
    function telaParaUV(P, X, Y) {
      const G = PL[P.k], S = escala(P), [ox, oy] = origem(P);
      return [(X - ox) / (G.sw() * S), (Y - oy) / (G.sh() * S)];
    }
    function uvParaTela(P, u, v) {
      const G = PL[P.k], S = escala(P), [ox, oy] = origem(P);
      return [ox + u * G.sw() * S, oy + v * G.sh() * S];
    }
    function ponteiro(P, e) { const r = P.canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }

    // ------------------------------------------------ fatias
    function fatiaImagem(k) {
      const G = PL[k], w = G.w(), hh = G.h(), chaveC = `${k}|${pos[G.fixo]}|${E.wl.w}|${E.wl.l}`;
      let c = cacheImg.get(k);
      if (c && c.chave === chaveC) return c.canvas;
      if (!c) { c = { canvas: document.createElement('canvas') }; cacheImg.set(k, c); }
      c.canvas.width = w; c.canvas.height = hh;
      const ctx = c.canvas.getContext('2d'), img = ctx.createImageData(w, hh), d = img.data;
      const lo = E.wl.l - E.wl.w / 2, f = 255 / E.wl.w;
      for (let v = 0; v < hh; v++) for (let u = 0; u < w; u++) {
        const [x, y, z] = G.vox(u, v), hu = vol[idx(x, y, z)];
        const g = Math.max(0, Math.min(255, (hu - lo) * f)), o = (v * w + u) * 4;
        d[o] = d[o + 1] = d[o + 2] = g; d[o + 3] = 255;
      }
      ctx.putImageData(img, 0, 0); c.chave = chaveC;
      return c.canvas;
    }
    function campo(k, teste) {
      const G = PL[k], w = G.w(), hh = G.h(), f = new Uint8Array(w * hh);
      for (let v = 0; v < hh; v++) for (let u = 0; u < w; u++) { const [x, y, z] = G.vox(u, v); f[v * w + u] = teste(idx(x, y, z)) ? 1 : 0; }
      return f;
    }
    function laços(k, camada) {
      const G = PL[k], chaveC = `${k}|${pos[G.fixo]}|${camada}|${camada === 0 ? E.versao : ''}`;
      const c = cacheLaços.get(chaveC); if (c) return c;
      const f = camada === 0 ? campo(k, (i) => mask[i]) : campo(k, (i) => (cam[i] >> camada) & 1);
      const r = contornos(f, G.w(), G.h(), camada === 0 ? 2 : 1);
      if (cacheLaços.size > 600) cacheLaços.clear();
      cacheLaços.set(chaveC, r);
      return r;
    }
    function imagemMascara(k) {
      const G = PL[k], w = G.w(), hh = G.h(), c = document.createElement('canvas'); c.width = w; c.height = hh;
      const ctx = c.getContext('2d'), img = ctx.createImageData(w, hh), [r, g, b] = rgb(meta.editavel.cor);
      for (let v = 0; v < hh; v++) for (let u = 0; u < w; u++) {
        const [x, y, z] = G.vox(u, v);
        if (mask[idx(x, y, z)]) { const o = (v * w + u) * 4; img.data[o] = r; img.data[o + 1] = g; img.data[o + 2] = b; img.data[o + 3] = 120; }
      }
      ctx.putImageData(img, 0, 0); return c;
    }

    // ------------------------------------------------ desenho
    function desenhar() { if (!pedido && !E.fechado) { pedido = true; requestAnimationFrame(() => { pedido = false; if (meta) for (const k in planos) desenharPlano(planos[k]); }); } }
    function caminhoLaços(ctx, P, ls) {
      ctx.beginPath();
      for (const l of ls) { l.forEach(([u, v], i) => { const [X, Y] = uvParaTela(P, u, v); i ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y); }); ctx.closePath(); }
    }
    function desenharPlano(P) {
      const G = PL[P.k], ctx = P.ctx, S = escala(P), w = G.w(), hh = G.h();
      if (P.el.offsetParent === null) return;
      ctx.setTransform(P.dpr, 0, 0, P.dpr, 0, 0);
      ctx.fillStyle = '#000'; ctx.fillRect(0, 0, P.cw, P.ch);
      const [ox, oy] = origem(P);
      ctx.imageSmoothingEnabled = E.suave; ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(fatiaImagem(P.k), ox - 0.5 * G.sw() * S, oy - 0.5 * G.sh() * S, w * G.sw() * S, hh * G.sh() * S);
      ctx.lineJoin = 'round';
      for (const g of meta.guias) {
        if (!E.visiveis.has(g.bit)) continue;
        caminhoLaços(ctx, P, laços(P.k, g.bit));
        ctx.globalAlpha = E.opacGuias; ctx.strokeStyle = g.cor; ctx.lineWidth = 1.15; ctx.stroke(); ctx.globalAlpha = 1;
      }
      if (E.editavelVisivel) {
        if (E.suave) {
          caminhoLaços(ctx, P, laços(P.k, 0));
          const [r, g, b] = rgb(meta.editavel.cor);
          ctx.fillStyle = `rgba(${r},${g},${b},.30)`; ctx.fill('evenodd');
          ctx.strokeStyle = meta.editavel.cor; ctx.lineWidth = 1.6; ctx.stroke();
        } else {
          ctx.imageSmoothingEnabled = false;
          ctx.drawImage(imagemMascara(P.k), ox - 0.5 * G.sw() * S, oy - 0.5 * G.sh() * S, w * G.sw() * S, hh * G.sh() * S);
        }
      }
      if (E.cruz) {
        ctx.save(); ctx.setLineDash([4, 5]); ctx.lineWidth = 1; ctx.strokeStyle = 'rgba(216,180,106,.45)';
        const [cu, cv] = G.uv(pos[0], pos[1], pos[2]), [X, Y] = uvParaTela(P, cu, cv);
        ctx.beginPath(); ctx.moveTo(X, 0); ctx.lineTo(X, P.ch); ctx.moveTo(0, Y); ctx.lineTo(P.cw, Y); ctx.stroke(); ctx.restore();
      }
      if (traço && traço.P === P && traço.ferramenta === 'pencil' && traço.pontos.length > 1) {
        ctx.beginPath(); traço.pontos.forEach(([u, v], i) => { const [X, Y] = uvParaTela(P, u, v); i ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y); });
        ctx.strokeStyle = traço.apagar ? '#ffffff' : meta.editavel.cor; ctx.lineWidth = 1.5; ctx.globalAlpha = 0.85; ctx.stroke(); ctx.globalAlpha = 1;
      }
      if (hover && hover.P === P) {
        const [X, Y] = uvParaTela(P, hover.u, hover.v);
        if (E.ferramenta === 'brush' || E.ferramenta === 'eraser') {
          const rx = (E.diametro / 2) * S;
          ctx.beginPath(); ctx.arc(X, Y, Math.max(rx, 1.5), 0, Math.PI * 2);
          ctx.strokeStyle = E.ferramenta === 'eraser' ? '#ffffff' : meta.editavel.cor; ctx.lineWidth = 1.2; ctx.stroke();
          ctx.beginPath(); ctx.arc(X, Y, 1.2, 0, Math.PI * 2); ctx.fillStyle = ctx.strokeStyle; ctx.fill();
        } else if (E.ferramenta === 'pencil') {
          ctx.beginPath(); ctx.moveTo(X - 6, Y); ctx.lineTo(X + 6, Y); ctx.moveTo(X, Y - 6); ctx.lineTo(X, Y + 6);
          ctx.strokeStyle = meta.editavel.cor; ctx.lineWidth = 1; ctx.stroke();
        }
      }
      P.rotulo.innerHTML = `<b>${G.nome.toUpperCase()}</b> &nbsp;${corteTC(P.k) + 1} / ${totalCortes(P.k)}`;
      P.corte.max = String(nz && [nx, ny, nz][G.fixo] - 1); P.corte.value = String(pos[G.fixo]);
      P.el.classList.toggle('ativo', E.ativo === P.k);
    }

    // ------------------------------------------------ edição
    function novaAcao() { return { mudou: new Map() }; }
    function marcar(acao, i, valor) {
      if (mask[i] === valor) return;
      if (!acao.mudou.has(i)) acao.mudou.set(i, mask[i]);
      mask[i] = valor;
    }
    function carimbo(P, acao, u, v, valor) {
      const G = PL[P.k], r = E.diametro / 2, sw = G.sw(), sh = G.sh();
      const ru = Math.ceil(r / sw), rv = Math.ceil(r / sh);
      let algum = false;
      for (let iv = Math.floor(v) - rv; iv <= Math.ceil(v) + rv; iv++) for (let iu = Math.floor(u) - ru; iu <= Math.ceil(u) + ru; iu++) {
        if (((iu - u) * sw) ** 2 + ((iv - v) * sh) ** 2 > r * r) continue;
        const [x, y, z] = G.vox(iu, iv); if (!dentro(x, y, z)) continue;
        marcar(acao, idx(x, y, z), valor); algum = true;
      }
      if (!algum) { const [x, y, z] = G.vox(Math.round(u), Math.round(v)); if (dentro(x, y, z)) marcar(acao, idx(x, y, z), valor); }
    }
    function pincelar(P, u, v) {
      const valor = E.ferramenta === 'eraser' ? 0 : 1, G = PL[P.k];
      if (traço.ultimo) {
        const [u0, v0] = traço.ultimo, dist = Math.hypot((u - u0) * G.sw(), (v - v0) * G.sh()), passo = Math.max(Math.min(E.diametro / 3, 0.5), 0.2);
        const n = Math.max(1, Math.ceil(dist / passo));
        for (let i = 1; i <= n; i++) carimbo(P, traço.acao, u0 + (u - u0) * i / n, v0 + (v - v0) * i / n, valor);
      } else carimbo(P, traço.acao, u, v, valor);
      traço.ultimo = [u, v]; E.versao++;
    }
    function preencherPoligono(P, pts, valor, acao) {
      const G = PL[P.k];
      let u0 = Infinity, u1 = -Infinity, v0 = Infinity, v1 = -Infinity;
      for (const [u, v] of pts) { u0 = Math.min(u0, u); u1 = Math.max(u1, u); v0 = Math.min(v0, v); v1 = Math.max(v1, v); }
      let algum = false;
      for (let iv = Math.ceil(v0); iv <= Math.floor(v1); iv++) for (let iu = Math.ceil(u0); iu <= Math.floor(u1); iu++) {
        let dentroP = false;
        for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
          const [ui, vi] = pts[i], [uj, vj] = pts[j];
          if ((vi > iv) !== (vj > iv) && iu < (uj - ui) * (iv - vi) / (vj - vi) + ui) dentroP = !dentroP;
        }
        if (!dentroP) continue;
        const [x, y, z] = G.vox(iu, iv); if (dentro(x, y, z)) { marcar(acao, idx(x, y, z), valor); algum = true; }
      }
      if (!algum) {
        const cu = pts.reduce((s, p) => s + p[0], 0) / pts.length, cv = pts.reduce((s, p) => s + p[1], 0) / pts.length;
        const [x, y, z] = G.vox(Math.round(cu), Math.round(cv)); if (dentro(x, y, z)) marcar(acao, idx(x, y, z), valor);
      }
      E.versao++;
    }
    function fecharAcao(acao, nome) {
      if (!acao.mudou.size) return;
      const indices = Int32Array.from(acao.mudou.keys()), antes = Uint8Array.from(acao.mudou.values());
      const depois = new Uint8Array(indices.length); indices.forEach((i, k) => { depois[k] = mask[i]; });
      E.desfazer.push({ nome, indices, antes, depois }); if (E.desfazer.length > 200) E.desfazer.shift();
      E.refazer = []; E.sujo = true; atualizarLateral();
    }
    function aplicar(pilhaDe, pilhaPara, campoValor) {
      const a = pilhaDe.pop(); if (!a) return;
      a.indices.forEach((i, k) => { mask[i] = a[campoValor][k]; });
      pilhaPara.push(a); E.versao++; E.sujo = true; atualizarLateral(); desenhar();
      aviso((campoValor === 'antes' ? 'Desfeito: ' : 'Refeito: ') + a.nome);
    }
    const desfazer = () => aplicar(E.desfazer, E.refazer, 'antes');
    const refazer = () => aplicar(E.refazer, E.desfazer, 'depois');

    async function interpolar() {
      if (E.ocupado) return; E.ocupado = true; aviso('Interpolando…');
      try {
        const r = await requisitar(`api/caso/${encodeURIComponent(pid)}/${encodeURIComponent(cid)}/interpolar?${qEstr()}`, { method: 'POST', body: mask });
        if (!r.ok) throw new Error((await r.json()).erro);
        const novo = new Uint8Array(await r.arrayBuffer()), cortes = JSON.parse(r.headers.get('X-Forge-Cortes') || '[]');
        const acao = novaAcao(); for (let i = 0; i < novo.length; i++) if (novo[i] !== mask[i]) marcar(acao, i, novo[i]);
        E.versao++; fecharAcao(acao, 'interpolação'); desenhar();
        aviso(cortes.length ? `Interpolados ${cortes.length} cortes axiais: ${cortes.map((z) => z + meta.caixa[2][0] + 1).join(', ')}` : 'Nenhum corte vazio entre cortes desenhados.', 'ok');
      } catch (e) { aviso('Falha ao interpolar: ' + e.message, 'erro'); }
      E.ocupado = false;
    }

    // ------------------------------------------------ ponteiro
    function tocar() { const t = performance.now(); if (E.ultimoToque && t - E.ultimoToque < 60000) E.segundos += (t - E.ultimoToque) / 1000; E.ultimoToque = t; }
    function apertar(P, e) {
      fecharRadial(); E.ativo = P.k; tocar();
      if (e.button === 2) return;
      const [X, Y] = ponteiro(P, e), [u, v] = telaParaUV(P, X, Y);
      const ferr = (e.button === 1 || espaço) ? 'pan' : E.ferramenta;
      P.canvas.setPointerCapture(e.pointerId);
      traço = { P, ferramenta: ferr, X0: X, Y0: Y, panX: P.panX, panY: P.panY, wl: { ...E.wl }, pontos: [[u, v]], ultimo: null, acao: novaAcao(), apagar: e.altKey };
      if (ferr === 'brush' || ferr === 'eraser') { pincelar(P, u, v); desenhar(); }
      else if (ferr === 'pointer') navegar(P, u, v);
    }
    function mover(P, e) {
      const [X, Y] = ponteiro(P, e), [u, v] = telaParaUV(P, X, Y);
      hover = { P, u, v }; leitura(P, u, v);
      if (!traço || traço.P !== P) { desenhar(); return; }
      tocar();
      const f = traço.ferramenta;
      if (f === 'pan') { P.panX = traço.panX + X - traço.X0; P.panY = traço.panY + Y - traço.Y0; }
      else if (f === 'window') { E.wl = { w: Math.max(1, traço.wl.w + (X - traço.X0) * 4), l: traço.wl.l - (Y - traço.Y0) * 2 }; mostrarJanela(); }
      else if (f === 'brush' || f === 'eraser') pincelar(P, u, v);
      else if (f === 'pencil') { const ul = traço.pontos[traço.pontos.length - 1]; if (Math.hypot(u - ul[0], v - ul[1]) > 0.15) traço.pontos.push([u, v]); }
      else if (f === 'pointer') navegar(P, u, v);
      desenhar();
    }
    function soltar(P, e) {
      if (!traço || traço.P !== P) return;
      const t = traço; traço = null;
      if (t.ferramenta === 'brush' || t.ferramenta === 'eraser') fecharAcao(t.acao, t.ferramenta === 'brush' ? 'pincel' : 'borracha');
      else if (t.ferramenta === 'pencil' && t.pontos.length >= 3) { preencherPoligono(P, t.pontos, t.apagar ? 0 : 1, t.acao); fecharAcao(t.acao, t.apagar ? 'lápis (apagar)' : 'lápis'); }
      desenhar();
    }
    function navegar(P, u, v) {
      const [x, y, z] = PL[P.k].vox(Math.round(u), Math.round(v));
      if (!dentro(x, y, z)) return;
      pos = [x, y, z]; desenhar();
    }
    function leitura(P, u, v) {
      const [x, y, z] = PL[P.k].vox(Math.round(u), Math.round(v));
      if (!dentro(x, y, z)) { status.hu.textContent = ''; return; }
      const c = meta.caixa;
      status.pos.textContent = `x ${x + c[0][0]} · y ${y + c[1][0]} · z ${z + c[2][0]} (TC) · corte axial ${z + c[2][0] + 1}`;
      const marcas = meta.guias.filter((g) => (cam[idx(x, y, z)] >> g.bit) & 1).map((g) => g.nome);
      status.hu.textContent = `${vol[idx(x, y, z)]} HU` + (mask[idx(x, y, z)] ? ` · ${meta.editavel.nome}` : '') + (marcas.length ? ` · ${marcas.join(', ')}` : '');
    }
    function roda(P, e) {
      e.preventDefault(); fecharRadial(); E.ativo = P.k;
      const sobe = e.deltaY < 0;
      if ((e.ctrlKey && (E.ferramenta === 'brush' || E.ferramenta === 'eraser')) || e.shiftKey && e.altKey) { mudarDiametro(sobe ? 1 : -1); return; }
      if (e.ctrlKey || e.altKey) { const [X, Y] = ponteiro(P, e); zoomEm(P, X, Y, sobe ? 1.15 : 1 / 1.15); return; }
      const G = PL[P.k], n = [nx, ny, nz][G.fixo], passo = e.shiftKey ? 5 : 1;
      // GUARDA: rolar para cima sobe na anatomia (corte superior, anterior ou à esquerda do paciente conforme o plano).
      pos[G.fixo] = Math.max(0, Math.min(n - 1, pos[G.fixo] + (sobe ? passo : -passo)));
      if (hover && hover.P === P) leitura(P, hover.u, hover.v);
      desenhar();
    }
    function zoomEm(P, X, Y, f) {
      const z = Math.max(0.5, Math.min(40, P.zoom * f)), f2 = z / P.zoom;
      P.panX = X - P.cw / 2 - (X - P.cw / 2 - P.panX) * f2; P.panY = Y - P.ch / 2 - (Y - P.ch / 2 - P.panY) * f2;
      P.zoom = z; status.zoom.textContent = `zoom ${z.toFixed(1)}×`; desenhar();
    }
    function enquadrar() { for (const k in planos) Object.assign(planos[k], { zoom: 1, panX: 0, panY: 0 }); desenhar(); }
    function mudarDiametro(sinal) {
      const passos = [0.5, 0.75, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30];
      let i = passos.findIndex((p) => p >= E.diametro - 1e-6); if (i < 0) i = passos.length - 1;
      E.diametro = passos[Math.max(0, Math.min(passos.length - 1, i + sinal))];
      localStorage.setItem('forja.diametro', String(E.diametro)); campoDiametro.value = String(E.diametro);
      aviso(`Pincel ${E.diametro} mm`); desenhar();
    }
    function mostrarJanela() { status.wl.textContent = `J ${Math.round(E.wl.w)} / N ${Math.round(E.wl.l)}`; }
    function maximizar(k) {
      E.maximo = E.maximo === k ? null : k;
      if (E.maximo) area.dataset.maximo = k; else delete area.dataset.maximo;
      for (const p in planos) { if (p === E.maximo) planos[p].el.dataset.maximo = ''; else delete planos[p].el.dataset.maximo; }
      requestAnimationFrame(() => { for (const p in planos) ajustarTamanho(planos[p]); desenhar(); });
    }
    function alternarLayout() { E.layout = E.layout === 'tres' ? 'axial' : 'tres'; area.dataset.layout = E.layout; requestAnimationFrame(() => { for (const p in planos) ajustarTamanho(planos[p]); desenhar(); }); }

    // ------------------------------------------------ menu radial (mesmo gesto da Local Suite)
    function abrirRadial(P, e) {
      fecharRadial(true); E.ativo = P.k;
      const ox = e.clientX, oy = e.clientY, tam = 184, raio = 68;
      const itens = [
        ['brush', () => escolher('brush')], ['eraser', () => escolher('eraser')], ['pencil', () => escolher('pencil')], ['pointer', () => escolher('pointer')],
        ['pan', () => escolher('pan')], ['zoomIn', () => { const [X, Y] = ponteiro(P, e); zoomEm(P, X, Y, 1.25); }], ['zoomOut', () => { const [X, Y] = ponteiro(P, e); zoomEm(P, X, Y, 0.8); }],
        ['interpolate', interpolar], ['undo', desfazer]];
      const menu = h('div', { class: 'radial', role: 'group', 'aria-label': 'Ferramentas' }), nome = h('span', { class: 'radial-nome' });
      menu.style.setProperty('--s', tam + 'px'); menu.append(h('span', { class: 'radial-centro' }), nome);
      itens.forEach(([k, acao], i) => {
        const ang = -Math.PI / 2 + i * 2 * Math.PI / itens.length;
        const b = h('button', { type: 'button', title: NOMES[k], 'aria-label': NOMES[k], html: svg(k),
          'aria-pressed': ['brush', 'eraser', 'pencil', 'pointer', 'pan'].includes(k) ? String(E.ferramenta === k) : null,
          disabled: (k === 'undo' && !E.desfazer.length) ? true : null,
          onclick: () => { fecharRadial(); acao(); }, onpointerenter: () => { nome.textContent = NOMES[k].split(' (')[0]; }, onpointerleave: () => { nome.textContent = ''; } });
        b.style.setProperty('--x', (Math.cos(ang) * raio).toFixed(1) + 'px'); b.style.setProperty('--y', (Math.sin(ang) * raio).toFixed(1) + 'px');
        b.style.setProperty('--i', i); b.style.setProperty('--r', itens.length - 1 - i); menu.append(b);
      });
      document.body.append(menu);
      menu.style.left = Math.max(4, Math.min(ox - tam / 2, innerWidth - tam - 4)) + 'px';
      menu.style.top = Math.max(4, Math.min(oy - tam / 2, innerHeight - tam - 4)) + 'px';
      menu.getBoundingClientRect(); menu.dataset.aberto = 'true';
      menu.addEventListener('keydown', (ev) => {
        if (!['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp'].includes(ev.key)) return;
        ev.preventDefault(); const bs = [...menu.querySelectorAll('button:not(:disabled)')], i = bs.indexOf(document.activeElement);
        bs[(i + bs.length + (ev.key === 'ArrowLeft' || ev.key === 'ArrowUp' ? -1 : 1)) % bs.length]?.focus();
      });
      radial = menu;
    }
    function fecharRadial(imediato) {
      if (!radial) return; const m = radial; radial = null;
      if (imediato || matchMedia('(prefers-reduced-motion: reduce)').matches) { m.remove(); return; }
      m.dataset.fechando = 'true'; setTimeout(() => m.remove(), 340);
    }
    const foraDoRadial = (e) => { if (radial && !radial.contains(e.target)) fecharRadial(); };
    document.addEventListener('pointerdown', foraDoRadial, true);

    // ------------------------------------------------ barra de ferramentas
    const botoes = {};
    let campoDiametro;
    function escolher(k) {
      E.ferramenta = k; for (const b in botoes) if (['pointer', 'pencil', 'brush', 'eraser', 'pan', 'window'].includes(b)) botoes[b].setAttribute('aria-pressed', String(b === k));
      for (const P of Object.values(planos)) P.canvas.style.cursor = (k === 'brush' || k === 'eraser') ? 'none' : k === 'pan' ? 'grab' : 'crosshair';
      desenhar();
    }
    function montarFerramentas() {
      const grupos = [['pointer', 'pencil', 'brush', 'eraser'], ['pan', 'window', 'zoomIn', 'zoomOut', 'fit'], ['interpolate', 'undo', 'redo']];
      const acoes = { zoomIn: () => { const P = planos[E.ativo]; zoomEm(P, P.cw / 2, P.ch / 2, 1.25); }, zoomOut: () => { const P = planos[E.ativo]; zoomEm(P, P.cw / 2, P.ch / 2, 0.8); },
        fit: enquadrar, interpolate: interpolar, undo: desfazer, redo: refazer };
      grupos.forEach((g, gi) => {
        if (gi) ferramentas.append(h('div', { class: 'separador' }));
        for (const k of g) {
          const b = h('button', { class: 'ferramenta', type: 'button', 'aria-label': NOMES[k], html: svg(k) + `<span class="dica">${NOMES[k]}</span>`,
            onclick: () => (acoes[k] ? acoes[k]() : escolher(k)) });
          if (!acoes[k]) b.setAttribute('aria-pressed', 'false');
          botoes[k] = b; ferramentas.append(b);
        }
        if (gi === 0) {
          campoDiametro = h('input', { type: 'number', min: 0.5, max: 30, step: 0.5, value: E.diametro, title: 'Diâmetro do pincel em mm · Ctrl+roda · [ ]',
            onchange: (e) => { E.diametro = Math.max(0.5, Math.min(30, Number(e.target.value) || 3)); localStorage.setItem('forja.diametro', String(E.diametro)); desenhar(); } });
          ferramentas.append(h('label', { class: 'diametro' }, campoDiametro, 'mm'));
        }
      });
    }

    // ------------------------------------------------ painel lateral
    const vol1 = () => sp[0] * sp[1] * sp[2] / 1000;
    let infoEditavel, campoObs, tempoEl;
    function atualizarLateral() {
      if (!infoEditavel) return;
      let n = 0; for (let i = 0; i < mask.length; i++) n += mask[i];
      infoEditavel.textContent = `${n} vox · ${(n * vol1()).toFixed(2)} ml`;
      botoes.undo && (botoes.undo.disabled = !E.desfazer.length); botoes.redo && (botoes.redo.disabled = !E.refazer.length);
    }
    function olho(ativo, aoMudar) {
      const b = h('button', { class: 'olho', type: 'button', 'aria-pressed': String(ativo), html: svg(ativo ? 'olho' : 'olhoFechado', 16), title: 'Mostrar ou ocultar' });
      b.addEventListener('click', () => { const v = b.getAttribute('aria-pressed') !== 'true'; b.setAttribute('aria-pressed', String(v)); b.innerHTML = svg(v ? 'olho' : 'olhoFechado', 16); aoMudar(v); desenhar(); });
      return b;
    }
    function montarLateral() {
      infoEditavel = h('span', { class: 'info' });
      const editavel = h('div', { class: 'camada editavel' }, h('span', { class: 'cor', style: `background:${meta.editavel.cor}` }),
        h('span', { class: 'nome' }, h('b', {}, meta.editavel.nome), ' · editável'), infoEditavel, olho(true, (v) => { E.editavelVisivel = v; }));
      const guias = meta.guias.map((g) => h('div', { class: 'camada', title: g.fonte }, h('span', { class: 'cor', style: `background:${g.cor}` }),
        h('span', { class: 'nome' }, g.nome), olho(E.visiveis.has(g.bit), (v) => { v ? E.visiveis.add(g.bit) : E.visiveis.delete(g.bit); })));
      const opac = h('input', { type: 'range', min: 0.1, max: 1, step: 0.05, value: E.opacGuias, style: 'width:90px;accent-color:var(--ouro)', oninput: (e) => { E.opacGuias = Number(e.target.value); desenhar(); } });
      campoObs = h('textarea', { placeholder: 'Observações do caso (opcional)' }); campoObs.value = meta.observacoes || '';
      campoObs.addEventListener('input', () => { E.versao++; E.sujo = true; });
      tempoEl = h('dd', {}, '');
      const autoria = meta.autoria || {};
      const partidaTxt = { vazio: 'vazio (desenho do zero)', rascunho_ia: 'rascunho de IA', revisao_anterior: 'revisão anterior' }[meta.partida.tipo] || meta.partida.tipo;
      lateral.replaceChildren(...limpos(
        h('div', { class: 'bloco' }, h('h4', {}, 'Camadas', h('span', { class: 'direita' }, opac)), editavel, h('div', { style: 'height:6px' }), guias),
        h('div', { class: 'bloco' }, h('h4', {}, 'Visualização'),
          h('label', { class: 'alternar' }, h('input', { type: 'checkbox', checked: true, onchange: (e) => { E.suave = e.target.checked; desenhar(); } }), 'Contorno suave e imagem interpolada'),
          h('label', { class: 'alternar' }, h('input', { type: 'checkbox', checked: true, onchange: (e) => { E.cruz = e.target.checked; desenhar(); } }), 'Linhas de referência dos planos'),
          h('div', { class: 'janelas', style: 'margin-top:8px' }, JANELAS.map(([n, w, l]) => h('button', { type: 'button', onclick: () => { E.wl = { w, l }; mostrarJanela(); desenhar(); } }, n)))),
        h('div', { class: 'bloco ficha' }, h('h4', {}, 'Ficha'),
          h('dl', {},
            h('dt', {}, 'Caso'), h('dd', {}, meta.caso),
            h('dt', {}, 'Acervo'), h('dd', {}, `${meta.acervo} · ${meta.licenca_acervo}`),
            h('dt', {}, 'Partida'), h('dd', { title: meta.partida.sha256 || '' }, partidaTxt + (meta.partida.arquivo ? ` (${meta.partida.arquivo})` : '')),
            autoria.desenho ? [h('dt', {}, 'Desenho'), h('dd', {}, autoria.desenho)] : null,
            h('dt', {}, 'Revisão'), h('dd', {}, meta.revisao_anterior ? `${meta.revisao_anterior.status} por ${meta.revisao_anterior.revisor}` : `pendente · ${meta.revisor}`),
            h('dt', {}, 'Sala limpa'), h('dd', {}, meta.sala_limpa ? 'sim: o servidor recusa fontes antigas' : 'não'),
            h('dt', {}, 'Guias'), h('dd', {}, [...new Set(meta.guias.map((g) => g.fonte))].join('; ') || 'nenhuma'),
            h('dt', {}, 'Tempo ativo'), tempoEl),
          h('div', { style: 'margin-top:8px' }, campoObs)),
        h('div', { class: 'bloco' }, h('h4', {}, 'Salvar'),
          h('div', { class: 'salvar' },
            h('button', { class: 'botao largo', type: 'button', onclick: () => salvar('rascunho') }, 'Salvar rascunho (Ctrl+S)'),
            h('button', { class: 'botao', type: 'button', onclick: () => salvar('duvida') }, 'Dúvida'),
            h('button', { class: 'botao', type: 'button', onclick: () => salvar('descartado') }, 'Descartar'),
            h('button', { class: 'botao verde largo', type: 'button', onclick: () => salvar('revisado') }, 'Revisado')),
          h('p', { class: 'aviso-ia', style: 'margin:10px 0 0' }, 'O rascunho de IA é sujeito a revisão médica. «Revisado» registra a sua decisão, com o DSC entre a partida e o final, os voxels acrescentados e removidos e o tempo ativo.')),
        h('div', { class: 'bloco aviso-ia' }, 'Pincel e borracha: clique e arraste. Lápis: contorno fechado, Alt apaga. Roda: corte (Shift ×5). Ctrl+roda: diâmetro no pincel, zoom nas outras. Botão direito: menu radial. Espaço ou botão do meio: arrastar. M: layout. 1 a 4: janelas.')));
      atualizarLateral();
    }
    const relogio = setInterval(() => { if (tempoEl) tempoEl.textContent = `${((meta ? meta.minutos_anteriores : 0) + E.segundos / 60).toFixed(1)} min`; }, 1000);

    async function salvar(st) {
      if (E.ocupado || !meta || !mask || traço) return;
      if (st === 'descartado' && !confirm('Descartar este caso? Ele sai do treino.')) return;
      E.ocupado = true; aviso('Salvando…');
      try {
        const enviada = E.versao;
        const ficha = encodeURIComponent(JSON.stringify({ versao: meta.versao, caixa: meta.caixa, minutos: Math.round(((meta.minutos_anteriores || 0) + E.segundos / 60) * 10) / 10, observacoes: campoObs.value }));
        const r = await requisitar(`api/caso/${encodeURIComponent(pid)}/${encodeURIComponent(cid)}/salvar?status=${st}&${qEstr()}`, { method: 'POST', body: mask, headers: { 'X-Forge-Ficha': ficha } });
        const j = await r.json(); if (!r.ok) throw new Error(j.erro);
        meta.versao = j.versao;
        E.sujo = E.versao !== enviada;
        aviso(E.sujo ? 'Versão enviada salva. Há novas alterações.' : st === 'rascunho' ? 'Rascunho salvo.' : `Salvo como ${st}: ${j.voxels} voxels, ${j.volume_ml} ml.`, 'ok');
      } catch (e) { aviso('Falha ao salvar: ' + e.message, 'erro'); }
      E.ocupado = false;
    }

    // ------------------------------------------------ teclado
    function tecla(e) {
      if (E.fechado) return;
      const alvo = e.target; if (alvo && (alvo.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(alvo.tagName))) return;
      const k = e.key.toLowerCase();
      if ((e.ctrlKey || e.metaKey) && k === 'z') { e.preventDefault(); e.shiftKey ? refazer() : desfazer(); return; }
      if ((e.ctrlKey || e.metaKey) && k === 'y') { e.preventDefault(); refazer(); return; }
      if ((e.ctrlKey || e.metaKey) && k === 's') { e.preventDefault(); salvar('rascunho'); return; }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const mapa = { v: 'pointer', p: 'pencil', b: 'brush', e: 'eraser', h: 'pan', w: 'window' };
      if (mapa[k]) { escolher(mapa[k]); return; }
      if (k === 'i') return interpolar();
      if (k === 'f') return enquadrar();
      if (k === 'm') return alternarLayout();
      if (k === 'escape') return fecharRadial();
      if (k === '[' || k === ',') return mudarDiametro(-1);
      if (k === ']' || k === '.') return mudarDiametro(1);
      if ('1234'.includes(k)) { const [, w, l] = JANELAS[Number(k) - 1]; E.wl = { w, l }; mostrarJanela(); desenhar(); return; }
      if (k === ' ') { espaço = true; e.preventDefault(); return; }
      const G = PL[E.ativo];
      if (['arrowup', 'pageup', 'arrowdown', 'pagedown'].includes(k)) {
        e.preventDefault(); const n = [nx, ny, nz][G.fixo], d = (k === 'arrowup' || k === 'pageup' ? 1 : -1) * (k.startsWith('page') ? 5 : 1);
        pos[G.fixo] = Math.max(0, Math.min(n - 1, pos[G.fixo] + d)); desenhar();
      }
    }
    const teclaSolta = (e) => { if (e.key === ' ') espaço = false; };
    document.addEventListener('keydown', tecla);
    document.addEventListener('keyup', teclaSolta);

    // ------------------------------------------------ carga
    (async () => {
      try {
        const base = `api/caso/${encodeURIComponent(pid)}/${encodeURIComponent(cid)}/`;
        const q = opcoes.estrutura ? '?estrutura=' + encodeURIComponent(opcoes.estrutura) : '';
        const r = await requisitar(base + 'meta' + q); meta = await r.json(); if (!r.ok) throw new Error(meta.erro);
        [nx, ny, nz] = meta.forma; sp = meta.espacamento;
        const qe = '?' + qEstr() + '&versao=' + meta.versao;
        const [bv, bc] = await Promise.all([binario(base + 'volume' + qe), binario(base + 'camadas' + qe)]);
        if ((meta.estruturas || []).length > 1 && opcoes.trocarEstrutura) {
          seletorEstrutura.replaceChildren(h('select', { class: 'seletor-estrutura', 'aria-label': 'Estrutura em edição', title: 'Estrutura em edição; as outras aparecem como guia',
            onchange: (e) => opcoes.trocarEstrutura(e.target.value) },
            meta.estruturas.map((x) => h('option', { value: x.id, selected: x.id === meta.estrutura }, `${x.nome} · ${({ vazio: 'vazio', rascunho_ia: 'rascunho de IA', em_edicao: 'em edição', revisado: 'revisado', duvida: 'dúvida', descartado: 'descartado' })[x.estado] || x.estado}`))));
        }
        vol = new Int16Array(bv); cam = new Uint16Array(bc);
        if (vol.length !== nx * ny * nz || cam.length !== vol.length) throw new Error('Volume com tamanho inesperado.');
        mask = new Uint8Array(vol.length); for (let i = 0; i < cam.length; i++) mask[i] = cam[i] & 1;
        E.wl = { w: meta.janela.largura, l: meta.janela.nivel };
        meta.guias.forEach((g) => { if (g.visivel !== false) E.visiveis.add(g.bit); });
        pos = posicaoInicial();
        titulo.replaceChildren(...limpos(h('b', {}, meta.caso), h('span', {}, `· ${meta.projeto} · ${meta.editavel.nome}`),
          meta.sala_limpa ? h('span', { class: 'chip ok' }, 'Sala limpa') : null, meta.rascunho_em_curso ? h('span', { class: 'chip alerta' }, 'Rascunho em curso') : null));
        carregando.remove();
        for (const k of ['axial', 'coronal', 'sagital']) criarPlano(k);
        montarFerramentas(); montarLateral(); escolher(E.ferramenta); mostrarJanela();
        aviso(meta.partida.tipo === 'vazio' ? 'Camada vazia: desenho do zero.' : `Carregado a partir de ${meta.partida.tipo.replace('_', ' ')}.`);
        desenhar();
      } catch (e) { carregando.textContent = 'Não foi possível abrir o caso: ' + e.message; }
    })();
    function posicaoInicial() {
      let sx = 0, sy = 0, sz = 0, n = 0;
      for (let z = 0; z < nz; z++) for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) if (mask[idx(x, y, z)]) { sx += x; sy += y; sz += z; n++; }
      if (!n) return [nx >> 1, ny >> 1, nz >> 1];
      const c = [sx / n, sy / n, sz / n]; let melhor = null, d = Infinity;
      for (let z = 0; z < nz; z++) for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) if (mask[idx(x, y, z)]) {
        const dd = (x - c[0]) ** 2 + (y - c[1]) ** 2 + (z - c[2]) ** 2; if (dd < d) { d = dd; melhor = [x, y, z]; }
      }
      return melhor;
    }

    return {
      sujo: () => E.sujo,
      desmontar() {
        E.fechado = true; clearInterval(relogio); controle.abort();
        observadores.forEach((o) => o.disconnect()); fecharRadial(true);
        document.removeEventListener('keydown', tecla); document.removeEventListener('keyup', teclaSolta);
        document.removeEventListener('pointerdown', foraDoRadial, true);
      },
    };
  }

  window.Forja = { montar, _contornos: contornos };
})();
