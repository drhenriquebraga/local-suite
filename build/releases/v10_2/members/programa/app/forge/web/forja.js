/* A Forja: editor das estruturas de um projeto sobre a TC, com órgãos e guias somente leitura.
   Volume em RAS, índice (z*ny + y)*nx + x. Telas na convenção radiológica: direita do paciente à esquerda da tela,
   anterior no alto da axial, superior no alto da coronal e da sagital, anterior à esquerda da sagital. */
(function () {
  'use strict';
  const limpos = (...f) => f.flat(Infinity).filter((x) => x != null && x !== false);
  const CAMINHOS = {
    pointer: 'M4 3l15 9-7 2-3 7z', pencil: 'M4 16L16 4l4 4L8 20H4zM14 6l4 4',
    brush: 'M14 4l6 6-8 8-6-6zM6 12c-5 0-1 8-5 9 6 1 11-1 11-3', eraser: 'M3 14L14 3l7 7-11 11H6zM8 9l7 7M10 21h11',
    puxar: 'M3 20c5 0 5-8 9-8s4 8 9 8M12 12V3M9 6l3-3 3 3', ruler: 'M3 16 16 3l5 5L8 21zM7 12l2 2M10 9l2 2M13 6l2 2',
    pan: 'M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3',
    window: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 3v18M15 5v14M18 8v8',
    zoomIn: 'M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM15 15l6 6M10 7v6M7 10h6', zoomOut: 'M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM15 15l6 6M7 10h6',
    fit: 'M3 9V3h6M15 3h6v6M21 15v6h-6M9 21H3v-6M7 7h10v10H7z', interpolate: 'M3 4h18M3 20h18M5 8h14M7 12h10M5 16h14',
    undo: 'M8 4L3 9l5 5M3 9h10a7 7 0 0 1 0 14', redo: 'M16 4l5 5-5 5M21 9H11a7 7 0 0 0 0 14',
    maximizar: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5', olho: 'M2 12s4-6 10-6 10 6 10 6-4 6-10 6S2 12 2 12ZM12 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4',
    olhoFechado: 'M2 12s4 5 10 5 10-5 10-5M4 20 20 4', layout: 'M3 4h18v16H3zM14 4v16M14 12h7', voltar: 'M19 12H5M11 6l-6 6 6 6',
    contornos: 'M4 7.5 12 4l8 3.5-8 3.5zM4 12l8 3.5 8-3.5M4 16.5 12 20l8-3.5',
    cadeado: 'M6 11h12v9H6zM8 11V8a4 4 0 0 1 8 0v3', aberto: 'M6 11h12v9H6zM8 11V8a4 4 0 0 1 7.5-2', anterior: 'M15 5l-7 7 7 7', proximo: 'M9 5l7 7-7 7',
    acima: 'M12 19V6M6 12l6-6 6 6', abaixo: 'M12 5v13M6 12l6 6 6-6', limpar: 'M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13', fechar: 'M6 6l12 12M18 6 6 18',
  };
  const NOMES = {
    pointer: 'Navegar (V)', pencil: 'Lápis (P; Alt retira)', brush: 'Pincel (B; Ctrl segurado: borracha)', eraser: 'Borracha (E)', puxar: 'Deformar contorno em 3D (D)', ruler: 'Medir distância (R)', pan: 'Arrastar (H ou espaço)',
    window: 'Janela / nível (W)', zoomIn: 'Aproximar (Ctrl+roda)', zoomOut: 'Afastar (Ctrl+roda)', fit: 'Ajustar à tela (F)', interpolate: 'Interpolar contornos (I)',
    undo: 'Desfazer (Ctrl+Z)', redo: 'Refazer (Ctrl+Y)', contornos: 'Contornos',
  };
  const FERRAMENTAS = ['pointer', 'pencil', 'brush', 'eraser', 'puxar', 'ruler', 'pan', 'window'];
  const DESENHAM = ['brush', 'eraser', 'pencil', 'puxar'];
  const svg = (k, tam) => `<svg viewBox="0 0 24 24" ${tam ? `width="${tam}" height="${tam}"` : ''} fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${CAMINHOS[k]}"/></svg>`;
  const JANELAS = [['Partes moles', 400, 40], ['Gordura e fáscias', 300, -40], ['Osso', 1800, 400], ['Pulmão', 1500, -600], ['Angio', 800, 200]];
  const FAIXAS_HU = [['', 'Qualquer densidade', null], ['gordura', 'Gordura (−150 a −30 HU)', [-150, -30]], ['moles', 'Partes moles (0 a 100 HU)', [0, 100]],
    ['osso', 'Osso (acima de 150 HU)', [150, 3000]], ['sua', 'Faixa sua', null]];
  const ESTADOS = { vazio: 'Vazio', rascunho_ia: 'Rascunho automático', em_edicao: 'Em edição', revisado: 'Revisado', vazia: 'Vazia, a confirmar', duvida: 'Dúvida', descartado: 'Descartado', invalido: 'Conferir origem' };
  const OPERACOES = [['somar', 'Somar'], ['retirar', 'Retirar'], ['recortar', 'Ficar só dentro de'], ['margem', 'Margem nesta estrutura'], ['alisar', 'Alisar'], ['maior_peca', 'Ficar só com a maior peça']];
  const LADOS = [['esquerda', 'Esq.'], ['direita', 'Dir.'], ['frente', 'Frente'], ['tras', 'Trás'], ['cima', 'Cima'], ['baixo', 'Baixo']];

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
  const num = (v, d = 1) => v == null ? '—' : Number(v).toLocaleString('pt-BR', { maximumFractionDigits: d, minimumFractionDigits: 0 });
  const emMl = (v) => (v > 0 && v < 0.01 ? '< 0,01' : num(v, v < 10 ? 2 : 1)) + ' mL';  // cadeia pequena precisa da segunda casa
  const quantos = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
  const guardado = (k, padrao) => { try { return JSON.parse(localStorage.getItem('forja.' + k)) ?? padrao; } catch (e) { return padrao; } };
  const guardar = (k, v) => { try { localStorage.setItem('forja.' + k, JSON.stringify(v)); } catch (e) { /* sem espaço: a preferência não persiste */ } };

  // ---------------------------------------------------------------- contorno suave
  // Marching squares na borda do voxel e, por cima, um alisamento ao longo da linha. As camadas editáveis usam a fatia
  // ampliada 2x (vizinho mais próximo); as guias, a grade original. Só o desenho muda: a máscara gravada é a dos voxels.
  // GUARDA: a ampliação 2x mantém a extensão de um voxel isolado; sem ela, um vaso de 1 a 3 voxels encolhe pela metade.
  const SEG = { 8: [['L', 'T']], 4: [['T', 'R']], 2: [['R', 'B']], 1: [['B', 'L']], 7: [['T', 'L']], 11: [['R', 'T']], 13: [['B', 'R']], 14: [['L', 'B']],
    12: [['L', 'R']], 3: [['R', 'L']], 6: [['T', 'B']], 9: [['B', 'T']], 10: [['L', 'T'], ['R', 'B']], 5: [['T', 'R'], ['B', 'L']] };
  function contornos(campo, w, h, F = 2, fino = null) {
    const prox = new Map();
    const chave = (X, Y) => (X + 2) * 65536 + (Y + 2);
    const ponto = { T: (i, j) => chave(2 * i + 1, 2 * j), R: (i, j) => chave(2 * i + 2, 2 * j + 1), B: (i, j) => chave(2 * i + 1, 2 * j + 2), L: (i, j) => chave(2 * i, 2 * j + 1) };
    // Só a caixa do que está marcado: fora dela não há borda, e o resultado é o mesmo.
    let x0 = w, x1 = -1, y0 = h, y1 = -1;
    for (let y = 0, o = 0; y < h; y++) for (let x = 0; x < w; x++, o++) if (campo[o]) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; y1 = y; }
    const q = x1 - x0 + 3, cheio = new Uint8Array(q * (y1 - y0 + 3)); for (let y = y0; y <= y1; y++) cheio.set(campo.subarray(y * w + x0, y * w + x1 + 1), (y - y0 + 1) * q + 1);
    for (let y = y0 - 1; y <= y1; y++) for (let x = x0 - 1, o = (y - y0 + 1) * q; x <= x1; x++, o++) {
      const quatro = cheio[o] + cheio[o + 1] + cheio[o + q] + cheio[o + q + 1]; if (!quatro || quatro === 4) continue;
      for (let j = F * y; j < F * y + F; j++) for (let i = F * x; i < F * x + F; i++) {
        const b = i === F * x + F - 1 ? o + 1 : o, d = j === F * y + F - 1 ? q : 0, s = SEG[cheio[o] * 8 + cheio[b] * 4 + cheio[b + d] * 2 + cheio[o + d]];
        if (s) for (const [de, ate] of s) prox.set(ponto[de](i, j), ponto[ate](i, j));
      }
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
      if (laço.length < 3) continue;
      const liso = laço.length < 16 ? chaikin(chaikin(laço)) : alisarLinha(laço, Math.min(1.5 * F, laço.length / 14));
      laços.push(fino ? comFino(laço, liso, fino) : liso);
    }
    return laços;
  }
  const NUCLEOS = new Map();
  /* GUARDA: o núcleo é 2G − G∗G. A gaussiana sozinha encolhe a curva, e a linha mostraria um volume menor que o gravado. */
  function nucleo(s) {
    const c = Math.round(s * 8), pronto = NUCLEOS.get(c); if (pronto) return pronto;
    const v = (c / 8) ** 2, r = Math.ceil(4.2 * c / 8), g = (x, q) => Math.exp(-x * x / (2 * q)) / Math.sqrt(q), k = [];
    for (let i = -r; i <= r; i++) k.push(2 * g(i, v) - g(i, 2 * v));
    const t = k.reduce((a, b) => a + b, 0), n = Float64Array.from(k, (x) => x / t); NUCLEOS.set(c, n); return n;
  }
  function alisarLinha(p, s) {
    const k = nucleo(s), r = (k.length - 1) / 2, n = p.length, q = new Array(n), volta = n * Math.ceil(r / n + 1);
    for (let i = 0; i < n; i++) {
      let x = 0, y = 0;
      for (let j = 0, o = (i - r + volta) % n; j < k.length; j++) { const a = p[o], f = k[j]; x += a[0] * f; y += a[1] * f; if (++o === n) o = 0; }
      q[i] = [x, y];
    }
    return q;
  }
  function chaikin(p) {
    const q = [], n = p.length;
    for (let i = 0; i < n; i++) {
      const a = p[i], b = p[(i + 1) % n];
      q.push([0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]], [0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]]);
    }
    return q;
  }

  // ---------------------------------------------------------------- borda fina
  /* A máscara só guarda voxels inteiros, e o arrasto de menos de um voxel sumiria nela. Perto da linha puxada, cada voxel leva um bloco de
     27 nós: nove em cada plano, três por eixo, com a distância até a linha daquele plano, em voxels e positiva do lado de dentro.
     O desenho passa por onde ela é zero. Depois dos nós vem 1 se o voxel foi tomado da vizinha: ali a divisa é uma linha só. GUARDA: os nós correm no sentido da tela, que é o contrário do volume nos três eixos. */
  const FAIXA = 1.5, UNIDADE = 126 / FAIXA, SEM_NO = -128;
  /* De cada nó de uma caixa do corte, n por voxel em cada eixo: está dentro da linha? */
  function dentroDaLinha(ls, u0, v0, w, h, n) {
    const W = w * n, H = h * n, meio = (n - 1) / 2, r = new Uint8Array(W * H);
    for (const l of ls) for (let i = 0, j = l.length - 1; i < l.length; j = i++) {
      const xa = (l[j][0] - u0) * n + meio, ya = (l[j][1] - v0) * n + meio, xb = (l[i][0] - u0) * n + meio, yb = (l[i][1] - v0) * n + meio;
      for (let y = Math.max(0, Math.ceil(Math.min(ya, yb))), f = Math.min(H, Math.ceil(Math.max(ya, yb))); y < f; y++) {
        const x = Math.max(0, Math.ceil(xa + (xb - xa) * (y - ya) / (yb - ya))); if (x < W) r[y * W + x] ^= 1;
      }
    }
    for (let y = 0, o = 0; y < H; y++) for (let x = 0, p = 0; x < W; x++, o++) r[o] = p ^= r[o];
    return r;
  }
  function distanciaDaLinha(ls, u0, v0, w, h) {
    const W = w * 3, H = h * 3, b = FAIXA * 3, longe = b * b, d = new Float32Array(W * H).fill(longe), r = new Int8Array(W * H), dentro = dentroDaLinha(ls, u0, v0, w, h, 3);
    for (const l of ls) for (let i = 0, j = l.length - 1; i < l.length; j = i++) {
      const xa = (l[j][0] - u0) * 3 + 1, ya = (l[j][1] - v0) * 3 + 1, dx = (l[i][0] - l[j][0]) * 3, dy = (l[i][1] - l[j][1]) * 3, q = dx * dx + dy * dy || 1;
      const x0 = Math.max(0, Math.ceil(xa + Math.min(dx, 0) - b)), x1 = Math.min(W - 1, Math.floor(xa + Math.max(dx, 0) + b)), y1 = Math.min(H - 1, Math.floor(ya + Math.max(dy, 0) + b));
      for (let y = Math.max(0, Math.ceil(ya + Math.min(dy, 0) - b)); y <= y1; y++) for (let x = x0, o = y * W + x0; x <= x1; x++, o++) {
        const t = Math.max(0, Math.min(1, ((x - xa) * dx + (y - ya) * dy) / q)), s = (x - xa - t * dx) ** 2 + (y - ya - t * dy) ** 2; if (s < d[o]) d[o] = s;
      }
    }
    for (let o = 0; o < r.length; o++) { const v = d[o] < longe ? Math.max(1, Math.round(Math.sqrt(d[o]) / 3 * UNIDADE)) : 126; r[o] = dentro[o] ? v : -v; }
    return r;
  }
  /* De um ponto até a linha, em voxels. */
  function longeDaLinha(ls, u, v) {
    let d = Infinity;
    for (const l of ls) for (let i = 0, j = l.length - 1; i < l.length; j = i++) {
      const x = l[j][0] - u, y = l[j][1] - v, a = l[i][0] - l[j][0], b = l[i][1] - l[j][1], s = Math.max(0, Math.min(1, -(x * a + y * b) / (a * a + b * b || 1)));
      d = Math.min(d, (x + s * a) ** 2 + (y + s * b) ** 2);
    }
    return Math.sqrt(d);
  }
  /* A distância entre quatro nós de um corte com W por H deles. */
  function entreNos(d, W, H, x, y) {
    x = Math.max(0, Math.min(W - 1, x)); y = Math.max(0, Math.min(H - 1, y));
    const a = Math.min(Math.floor(x), W - 2), b = Math.min(Math.floor(y), H - 2), s = x - a, t = y - b, o = b * W + a;
    return (d[o] * (1 - s) + d[o + 1] * s) * (1 - t) + (d[o + W] * (1 - s) + d[o + W + 1] * s) * t;
  }
  /* Leva um ponto até a linha fina, seguindo a distância; null onde faltam nós em volta dele. */
  function assentar(valor, [u, v]) {
    for (let j = 0; j < 12; j++) {
      const [f, a, b] = valor(u, v), g = a * a + b * b; if (!(g > 1e-3)) return null;
      if (Math.abs(f) < 0.005) return [u, v];
      const s = Math.min(1, 0.5 * Math.sqrt(g) / Math.abs(f)) * f / g; u -= s * a; v -= s * b;
    }
    return Math.abs(valor(u, v)[0]) < 0.1 ? [u, v] : null;
  }
  /* A linha de um laço: onde há borda fina, passa por ela; no resto, é a dos voxels, já alisada. */
  function comFino(cru, liso, fino) {
    const onde = cru.map(([u, v]) => fino(u, v)), p = cru.map((a, i) => onde[i] ? assentar(onde[i], a) : null), q = [];
    if (cru.length !== liso.length && p.includes(null)) return liso;
    /* O que falta da linha entre dois pontos está na perpendicular, para fora se o meio deles é de dentro. GUARDA: a ponta mais estreita do que
       um voxel não tem outro caminho até ela; seguindo a distância, o meio cairia num dos lados e a ponta sairia cortada. */
    const meio = (f, a, b, n) => {
      const x = b[0] - a[0], y = b[1] - a[1], d = Math.hypot(x, y); if (!n || d < 0.3) return;
      let u = (a[0] + b[0]) / 2, v = (a[1] + b[1]) / 2, falta = f(u, v)[0]; if (Math.abs(falta) < 0.02) return;
      for (let j = 0; j < 20 && Math.abs(falta) > 0.005; j++) { const era = Math.abs(falta); u -= falta * y / d; v += falta * x / d; falta = f(u, v)[0]; if (Math.abs(falta) > era + 0.02) return; }
      if (Math.abs(falta) < 0.1) { const m = [u, v]; meio(f, a, m, n - 1); q.push(m); meio(f, m, b, n - 1); }
    };
    p.forEach((a, i) => { const b = p[(i + 1) % p.length]; q.push(a || liso[i]); if (a && b) meio(onde[i], a, b, 3); });
    return q;
  }
  /* A área dentro da linha, em voxels do corte, sem o que passa da borda da imagem. */
  function areaDe(ls, w, h) {
    const x = (p) => Math.max(-0.5, Math.min(w - 0.5, p[0])), y = (p) => Math.max(-0.5, Math.min(h - 0.5, p[1])); let s = 0;
    for (const l of ls) for (let i = 0, j = l.length - 1; i < l.length; j = i++) s += x(l[j]) * y(l[i]) - x(l[i]) * y(l[j]);
    return Math.abs(s / 2);
  }
  /* A linha depois do arrasto: anda diz para onde vai cada ponto, ou null se ele fica. O trecho que estica ganha pontos. */
  function levarLaço(l, anda, passo) {
    const foi = l.map(anda), q = [];
    l.forEach((a, i) => {
      const k = (i + 1) % l.length, b = l[k], p = foi[i], r = foi[k]; q.push(p || a); if (!p && !r) return;
      const n = Math.ceil(Math.max(Math.hypot(a[0] - b[0], a[1] - b[1]), Math.hypot((p || a)[0] - (r || b)[0], (p || a)[1] - (r || b)[1])) / passo);
      for (let j = 1; j < n; j++) { const m = [a[0] + (b[0] - a[0]) * j / n, a[1] + (b[1] - a[1]) * j / n]; q.push(anda(m) || m); }
    });
    return q;
  }

  // ---------------------------------------------------------------- estudo: janela com as medidas
  function janela(titulo, ...corpo) {
    const d = h('dialog', { class: 'estudo' }, h('div', { class: 'estudo-cab' }, h('h3', {}, titulo),
      h('button', { class: 'olho', type: 'button', title: 'Fechar', html: svg('fechar', 18), onclick: () => d.close() })), h('div', { class: 'estudo-corpo' }, corpo));
    d.addEventListener('close', () => d.remove());
    d.addEventListener('click', (e) => { if (e.target === d) d.close(); });
    document.body.append(d); d.showModal();
    return d;
  }
  function histograma(series) {
    const W = 560, H = 150, B = 22, { inicio, passo, contagem } = series[0].hist, n = contagem.length;
    const maximo = Math.max(1, ...series.flatMap((s) => s.hist.contagem)), lw = W / n;
    const NS = 'http://www.w3.org/2000/svg', el = document.createElementNS(NS, 'svg');
    el.setAttribute('viewBox', `0 0 ${W} ${H + B}`); el.setAttribute('class', 'histograma'); el.setAttribute('role', 'img');
    el.setAttribute('aria-label', 'Distribuição das densidades em HU');
    const novo = (tag, at, texto) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); if (texto) e.textContent = texto; el.append(e); return e; };
    series.forEach((s, j) => s.hist.contagem.forEach((c, i) => {
      if (!c) return;
      const alt = Math.max(1, H * c / maximo), larg = Math.max(1, (lw - 2) / series.length);
      const r = novo('rect', { x: (i * lw + 1 + j * larg).toFixed(1), y: (H - alt).toFixed(1), width: larg.toFixed(1), height: alt.toFixed(1), rx: 1.5, fill: s.cor });
      const t = document.createElementNS(NS, 'title'); t.textContent = `${s.nome}: ${inicio + i * passo} a ${inicio + (i + 1) * passo} HU, ${num(c, 0)} voxels`; r.append(t);
    }));
    novo('line', { x1: 0, x2: W, y1: H + .5, y2: H + .5, stroke: '#31445f' });
    for (let hu = Math.ceil(inicio / 100) * 100; hu <= inicio + n * passo; hu += 100) novo('text', { x: Math.min(W - 14, Math.max(12, (hu - inicio) / passo * lw)), y: H + 15, 'text-anchor': 'middle', fill: '#8fa3bf', 'font-size': 11 }, String(hu));
    return el;
  }
  function tabela(cabecalho, linhas) {
    return h('table', { class: 'tabela-estudo' }, h('thead', {}, h('tr', {}, cabecalho.map((c) => h('th', {}, c)))), h('tbody', {}, linhas.map((l) => h('tr', {}, l.map((c) => h('td', {}, c))))));
  }
  const secao = (titulo, ...x) => h('section', {}, h('h4', {}, titulo), x);
  function baixarJson(nome, obj) {
    const a = h('a', { href: URL.createObjectURL(new Blob([JSON.stringify(obj, null, 1)], { type: 'application/json' })), download: nome });
    document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }
  const NIVEL = { limite_superior: 'Limite de cima', limite_inferior: 'Limite de baixo' }, MEDIDA = { do_topo_mm: 'topo', da_base_mm: 'base' };
  const acima = (mm) => Math.abs(mm) < 0.05 ? 'na mesma altura' : `${num(Math.abs(mm))} mm ${mm > 0 ? 'acima' : 'abaixo'}`;

  function abrirEstudo(e, cor, nome, caso) {
    if (!e.voxels) { janela('Estudo dos voxels', h('p', {}, 'Esta estrutura está vazia neste caso.')); return; }
    const series = [{ nome: 'Desenho', cor, hist: e.tecido.histograma }], M = e.mudancas;
    if (M?.incluido?.tecido) series.push({ nome: 'Incluído', cor: '#79d2b0', hist: M.incluido.tecido.histograma });
    if (M?.retirado?.tecido) series.push({ nome: 'Retirado', cor: '#ff7b7b', hist: M.retirado.tecido.histograma });
    const onde = (g) => g?.onde?.length ? g.onde.slice(0, 5).map((o) => `${o.estrutura} ${num(o.pct)}%`).join(', ') : 'fora dos órgãos marcados';
    janela(`${nome} · ${caso}`,
      h('div', { class: 'cartoes' }, [['Volume', emMl(e.volume_ml)], ['Altura', num(e.altura_mm) + ' mm'], ['Largura', num(e.tamanho_mm.largura) + ' mm'], ['Profundidade', num(e.tamanho_mm.profundidade) + ' mm'],
        ['Densidade mediana', num(e.tecido.mediana, 0) + ' HU'], ['Peças', num(e.pecas, 0)], ['Cortes vazios no meio', num(e.cortes_vazios, 0)]].map(([a, b]) => h('div', {}, h('span', {}, a), h('b', {}, b)))),
      secao('Densidade dos voxels', series.length > 1 ? h('div', { class: 'legenda' }, series.map((s) => h('span', {}, h('i', { style: `background:${s.cor}` }), s.nome))) : null, histograma(series),
        tabela(['Tecido', 'Parte do desenho'], Object.entries(e.tecido.tecidos).map(([k, v]) => [k, num(v) + '%']))),
      M ? secao('O que você mudou em relação à partida', tabela(['', 'Volume', 'Densidade mediana', 'Onde estava'],
        [['Incluído', M.incluido], ['Retirado', M.retirado]].map(([t, g]) => [t, emMl(g.ml), g.tecido ? num(g.tecido.mediana, 0) + ' HU' : '—', g.ml ? onde(g) : '—'])),
      h('p', { class: 'nota' }, `Concordância com a partida (Dice): ${num(M.dice, 3)}.`)) : null,
      secao('O que o desenho cobre', e.cobre.length ? tabela(['Estrutura', 'Volume', 'Parte do desenho'], e.cobre.slice(0, 12).map((o) => [o.estrutura, num(o.ml, 2) + ' mL', num(o.pct) + '%'])) : h('p', { class: 'nota' }, 'Só tecido fora dos órgãos marcados.')),
      secao('Distância dos vizinhos', tabela(['Estrutura', 'Menor distância', 'Superfície encostada'], e.vizinhos.slice(0, 14).map((o) => [o.estrutura, num(o.distancia_mm) + ' mm', num(o.contato_pct) + '%']))),
      e.niveis.length ? secao('Níveis', tabela(['Marco', 'Limite de cima do desenho', 'Limite de baixo do desenho'], e.niveis.map((o) => [o.estrutura,
        `${acima(o.limite_superior.do_topo_mm)} do topo; ${acima(o.limite_superior.da_base_mm)} da base`, `${acima(o.limite_inferior.do_topo_mm)} do topo; ${acima(o.limite_inferior.da_base_mm)} da base`]))) : null,
      h('div', { class: 'rodape-estudo' }, h('button', { class: 'botao', type: 'button', onclick: () => baixarJson(`${caso}_${nome}_estudo.json`, e) }, 'Baixar as medidas (JSON)')));
  }
  function abrirEstudoDoProjeto(e, cor) {
    const nome = e.estrutura.nome;
    if (!e.casos) { janela(`${nome} · projeto`, h('p', {}, 'Nenhum caso revisado desta estrutura ainda. As medidas aparecem quando você marca o primeiro como «Revisado».')); return; }
    const f = (r, u) => r ? `${num(r.mediana)} ${u}` : '—', faixa = (r, u) => r ? `${num(r.q1)} a ${num(r.q3)} ${u}` : '—';
    janela(`${nome} · ${e.casos} caso${e.casos > 1 ? 's' : ''} revisado${e.casos > 1 ? 's' : ''}`,
      h('p', { class: 'nota' }, 'A regra que os seus desenhos seguem: a mediana e a faixa em que ficou a metade central dos casos.'),
      tabela(['Medida', 'Mediana', 'Metade central'], [['Volume', e.volume_ml, 'mL'], ['Altura', e.altura_mm, 'mm'], ['Largura', e.largura_mm, 'mm'], ['Profundidade', e.profundidade_mm, 'mm'], ['Densidade mediana', e.hu_mediana, 'HU'],
        ['Densidade mais baixa (P5)', e.hu_p5, 'HU'], ['Densidade mais alta (P95)', e.hu_p95, 'HU'], ['Dice com a partida', e.dice_com_a_partida, '']].map(([a, r, u]) => [a, f(r, u), faixa(r, u)])),
      secao('Densidade dos voxels, todos os casos', histograma([{ nome, cor, hist: e.histograma }])),
      secao('Níveis que menos variam', e.niveis.length ? tabela(['Limite', 'Em relação a', 'Mediana', 'Metade central'], e.niveis.map((l) => [NIVEL[l.limite], `${MEDIDA[l.medida]} de ${l.estrutura}`, acima(l.mediana), `${num(l.q1)} a ${num(l.q3)} mm`]))
        : h('p', { class: 'nota' }, 'Aparecem a partir de dois casos.')),
      secao('Vizinhos', tabela(['Estrutura', 'Casos', 'Menor distância', 'Superfície encostada'], e.vizinhos.map((v) => [v.estrutura, num(v.em_casos, 0), f(v.distancia_mm, 'mm'), f(v.contato_pct, '%')]))),
      secao('O que o desenho cobre', tabela(['Estrutura', 'Casos', 'Parte do desenho'], e.cobre.map((v) => [v.estrutura, num(v.em_casos, 0), f(v, '%')]))),
      h('div', { class: 'rodape-estudo' }, h('button', { class: 'botao', type: 'button', onclick: () => baixarJson(`${e.projeto}_${e.estrutura.id}_regras.json`, e) }, 'Baixar as regras medidas (JSON)')));
  }

  // ---------------------------------------------------------------- editor
  function montar(raiz, pid, cid, opcoes) {
    const E = {
      ferramenta: 'brush', diametro: 5, espessura: 1, puxao: guardado('puxao', 30), alcance: guardado('alcance', 'raio'), wl: null, suave: true, cruz: true,
      opacGuias: 0.9, linha: guardado('linha', 2.5), preenche: guardado('preenche', 0.2), visiveis: new Set(), travados: new Set(), travasEst: new Map(), dentro: '', faixa: '', hu: [-150, -30], desfazer: [], refazer: [], versao: 0, ctrl: false, copiando: null, respondeu: null,
      ativo: 'axial', layout: guardado('layout', 'quatro'), maximo: null, ocupado: false, salvando: null, sujoDesde: 0, fechado: false, ultimoToque: 0, regua: null,
      giro: 0.5, inclina: 0.25, zoom3: 1, quadro3: null, ossos3: guardado('ossos3', true),
    };
    const EST = new Map(), CAM = new Map();
    let at = null, meta, nx, ny, nz, nxy, sp, vol, cam, org, pos;
    const planos = {}, controle = new AbortController(), observadores = [];
    /* GUARDA: toda conversa leva a região de trabalho desta tela. O caso pode ter crescido em outra janela, e a máscara cairia no lugar errado. */
    const rota = (acao, est) => `api/caso/${encodeURIComponent(pid)}/${encodeURIComponent(cid)}/${acao}?` + new URLSearchParams({ ...(est ? { estrutura: est } : {}), ...(meta ? { caixa: meta.caixa.flat().join(',') } : {}) });
    async function pedir(url, op = {}) {
      const r = await fetch(url, { ...op, signal: controle.signal, headers: { ...op.headers, 'X-Forge-Acao': '1' } });
      if (!r.ok) { const dados = await r.json().catch(() => ({})); throw Object.assign(new Error(dados.erro || r.statusText), { status: r.status, dados }); }
      return r;
    }
    const cacheImg = new Map();
    let pedido = false, pedido3 = false, traço = null, espaço = false, radial = null, hover = null, direito = null;

    // ------------------------------------------------ estrutura da página
    const ferramentas = h('div', { class: 'ferramentas', role: 'toolbar', 'aria-label': 'Ferramentas' });
    const area = h('div', { class: 'planos', 'data-layout': E.layout });
    const lateral = h('aside', { class: 'lateral' });
    const status = { pos: h('span', {}, ''), hu: h('span', {}, ''), wl: h('span', {}, ''), zoom: h('span', {}, ''), msg: h('span', { class: 'msg' }, '') };
    const titulo = h('div', { class: 'titulo' }, 'Carregando…'), vizinhos = h('div', { class: 'vizinhos' });
    raiz.append(h('div', { class: 'forja' },
      h('div', { class: 'forja-topo' }, h('a', { class: 'marca', href: '#/', translate: 'no' }, 'THE FORGE'), titulo,
        h('div', { class: 'direita' }, vizinhos,
          h('button', { class: 'botao fantasma', title: 'Alternar entre axial, coronal, sagital e 3D; três planos; ou só a axial (M)', html: svg('layout', 16) + 'Layout', onclick: () => alternarLayout() }),
          opcoes.segmentar ? h('button', { class: 'botao fantasma', title: 'Pede a segmentação automática do projeto para esta série; o resultado aparece como guia ao reabrir', onclick: async (e) => {
            const b = e.currentTarget; b.disabled = true;
            try { aviso(await opcoes.segmentar(), 'ok'); } catch (erro) { aviso('Falha ao pedir a segmentação: ' + erro.message, 'erro'); } finally { b.disabled = false; }
          } }, 'Segmentar esta série') : null,
          h('button', { class: 'botao', html: svg('voltar', 16) + 'Lista de imagens', onclick: () => opcoes.aoSair() }),
          opcoes.voltarSuite ? h('button', { class: 'botao', title: 'Volta para a página inicial da Local Suite', onclick: () => opcoes.voltarSuite() }, 'Local Suite') : null)),
      ferramentas, area, lateral,
      h('div', { class: 'forja-status' }, status.pos, status.hu, status.wl, status.zoom, status.msg)));
    const carregando = h('div', { class: 'carregando' }, 'Carregando a TC…');
    area.append(carregando);
    function aviso(texto, tipo) { status.msg.textContent = texto; status.msg.className = 'msg ' + (tipo || ''); }

    // ------------------------------------------------ geometria dos planos
    const PL = {
      axial: { nome: 'Axial', w: () => nx, h: () => ny, sw: () => sp[0], sh: () => sp[1], fixo: 2, eu: 0, ev: 1,
        vox: (u, v) => [nx - 1 - u, ny - 1 - v, pos[2]], uv: (x, y, z) => [nx - 1 - x, ny - 1 - y], base: (c) => [idx(nx - 1, ny - 1, c), -1, -nx], letras: ['D', 'E', 'A', 'P'] },
      coronal: { nome: 'Coronal', w: () => nx, h: () => nz, sw: () => sp[0], sh: () => sp[2], fixo: 1, eu: 0, ev: 2,
        vox: (u, v) => [nx - 1 - u, pos[1], nz - 1 - v], uv: (x, y, z) => [nx - 1 - x, nz - 1 - z], base: (c) => [idx(nx - 1, c, nz - 1), -1, -nxy], letras: ['D', 'E', 'S', 'I'] },
      sagital: { nome: 'Sagital', w: () => ny, h: () => nz, sw: () => sp[1], sh: () => sp[2], fixo: 0, eu: 1, ev: 2,
        vox: (u, v) => [pos[0], ny - 1 - u, nz - 1 - v], uv: (x, y, z) => [ny - 1 - y, nz - 1 - z], base: (c) => [idx(c, ny - 1, nz - 1), -nx, -nxy], letras: ['A', 'P', 'S', 'I'] },
    };
    const idx = (x, y, z) => (z * ny + y) * nx + x;
    const dentro = (x, y, z) => x >= 0 && y >= 0 && z >= 0 && x < nx && y < ny && z < nz;
    const dim = (d) => [nx, ny, nz][d];
    const naTC = (k, c) => c + meta.caixa[PL[k].fixo][0];

    function criarPlano(k) {
      const canvas = h('canvas', {}), rotulo = h('div', { class: 'rotulo' });
      const max = h('button', { class: 'olho', title: 'Maximizar', style: 'position:absolute;right:6px;top:6px;z-index:2', html: svg('maximizar', 16), onclick: () => maximizar(k) });
      const corte = k === 'tresd' ? null : h('input', { type: 'range', min: 0, step: 1, 'aria-label': 'Corte ' + PL[k].nome });
      const letras = k === 'tresd' ? [] : PL[k].letras.map((l, i) => h('span', { class: 'orientacao ' + ['o-e', 'o-d', 'o-c', 'o-b'][i] }, l));
      const el = h('div', { class: 'plano', 'data-plano': k }, canvas, rotulo, letras, corte ? h('div', { class: 'corte' }, corte) : null, max);
      area.append(el);
      const P = planos[k] = { k, el, canvas, ctx: canvas.getContext('2d'), rotulo, corte, zoom: 1, panX: 0, panY: 0, cw: 1, ch: 1, dpr: 1 };
      ajustarTamanho(P);
      const observador = new ResizeObserver(() => { if (!E.fechado) { ajustarTamanho(P); desenhar(); desenhar3(); } });
      observador.observe(el); observadores.push(observador);
      if (k === 'tresd') { ligar3(P); return; }
      corte.addEventListener('input', () => { pos[PL[k].fixo] = Number(corte.value); desenhar(); });
      canvas.addEventListener('pointerdown', (e) => apertar(P, e));
      canvas.addEventListener('pointermove', (e) => mover(P, e));
      canvas.addEventListener('pointerup', (e) => soltar(P, e));
      canvas.addEventListener('pointercancel', (e) => soltar(P, e));
      canvas.addEventListener('pointerleave', () => { if (hover && hover.P === P) { hover = null; desenhar(); } });
      canvas.addEventListener('wheel', (e) => roda(P, e), { passive: false });
      canvas.addEventListener('contextmenu', (e) => { e.preventDefault(); if (direito && !direito.solto) direito.menu = e; else if (!direito?.moveu) abrirRadial(P, e); });
      canvas.addEventListener('dblclick', () => { if (E.ferramenta === 'pointer' || E.ferramenta === 'pan') maximizar(k); });
    }
    function ajustarTamanho(P) {
      const r = P.el.getBoundingClientRect(); P.dpr = window.devicePixelRatio || 1;
      P.cw = Math.max(r.width, 1); P.ch = Math.max(r.height, 1);
      P.canvas.width = Math.round(P.cw * P.dpr); P.canvas.height = Math.round(P.ch * P.dpr);
    }
    function escala(P) { const G = PL[P.k]; return Math.min(P.cw / (G.w() * G.sw()), P.ch / (G.h() * G.sh())) * 0.96 * P.zoom; }
    function origem(P) {
      const G = PL[P.k], S = escala(P);
      return [P.cw / 2 + P.panX - ((G.w() - 1) / 2) * G.sw() * S, P.ch / 2 + P.panY - ((G.h() - 1) / 2) * G.sh() * S];
    }
    function telaParaUV(P, X, Y) { const G = PL[P.k], S = escala(P), [ox, oy] = origem(P); return [(X - ox) / (G.sw() * S), (Y - oy) / (G.sh() * S)]; }
    function uvParaTela(P, u, v) { const G = PL[P.k], S = escala(P), [ox, oy] = origem(P); return [ox + u * G.sw() * S, oy + v * G.sh() * S]; }
    function ponteiro(P, e) { const r = P.canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }

    // ------------------------------------------------ fatias e contornos
    function fatiaImagem(k) {
      const G = PL[k], w = G.w(), hh = G.h(), corte = pos[G.fixo], chaveC = `${corte}|${E.wl.w}|${E.wl.l}`;
      let c = cacheImg.get(k);
      if (c && c.chave === chaveC) return c.canvas;
      if (!c) { c = { canvas: document.createElement('canvas') }; c.canvas.width = w; c.canvas.height = hh; c.ctx = c.canvas.getContext('2d'); c.img = c.ctx.createImageData(w, hh); cacheImg.set(k, c); }
      const d = new Uint32Array(c.img.data.buffer), lo = E.wl.l - E.wl.w / 2, f = 255 / E.wl.w, [i0, su, sv] = G.base(corte);
      for (let v = 0, o = 0; v < hh; v++) for (let u = 0, i = i0 + v * sv; u < w; u++, i += su, o++) {
        const g = (vol[i] - lo) * f, b = g < 0 ? 0 : g > 255 ? 255 : g | 0;
        d[o] = 0xff000000 | (b << 16) | (b << 8) | b;
      }
      c.ctx.putImageData(c.img, 0, 0); c.chave = chaveC;
      return c.canvas;
    }
    const tem = (c, i) => c.tipo === 'org' ? org[i] === c.r : c.tipo === 'bit' ? (cam[i] >> c.r) & 1 : c.mask ? c.mask[i] : 0;
    /* Quem diz, num ponto entre dois voxels, por onde passa a borda fina: a própria estrutura ou, onde a linha da vizinha entrou nesta, a vizinha.
       O ponto vem contado a partir do voxel (u0, v0) do corte. */
    function finoDe(e, k, corte, u0, v0) {
      const donas = divisas(e).filter((o) => o.fina.size); if (!e.fina.size && !donas.length) return null;
      const G = PL[k], w = G.w(), hh = G.h(), [i0, su, sv] = G.base(corte), n = 9 * G.fixo;
      const valor = ({ fina }, lado) => {
        let aqui = -1, c;
        const no = (a, b) => {
          const U = Math.floor(a / 3), V = Math.floor(b / 3), i = U >= 0 && V >= 0 && U < w && V < hh ? i0 + U * su + V * sv : -1; if (i !== aqui) { aqui = i; c = fina.get(i); }
          const f = c ? c[n + 3 * (b - 3 * V) + a - 3 * U] : SEM_NO; return f === SEM_NO ? NaN : f;
        };
        // O nó que falta logo depois do último segue a reta dos dois antes dele, num eixo ou no outro.
        const segue = (f, a, b, s, t) => { const g = f === f ? f : 2 * no(a + s, b) - no(a + 2 * s, b); return g === g ? g : 2 * no(a, b + t) - no(a, b + 2 * t); };
        return (u, v) => {
          const x = 3 * (u + u0) + 1, y = 3 * (v + v0) + 1, a = Math.floor(x), b = Math.floor(y), s = x - a, t = y - b; let p = no(a, b), q = no(a + 1, b), r = no(a, b + 1), z = no(a + 1, b + 1);
          if (p !== p && q !== q && r !== r && z !== z) return [NaN];
          p = segue(p, a, b, 1, 1); q = segue(q, a + 1, b, -1, 1); r = segue(r, a, b + 1, 1, -1); z = segue(z, a + 1, b + 1, -1, -1);
          return [((p * (1 - s) + q * s) * (1 - t) + (r * (1 - s) + z * s) * t) * lado, ((q - p) * (1 - t) + (z - r) * t) * 3 * lado, ((r - p) * (1 - s) + (z - q) * s) * 3 * lado];
        };
      };
      // O que é dentro da vizinha é fora desta. Entre as duas vale a linha dela onde entrou nesta e na face dos voxels que ela tomou desta.
      const minha = valor(e, 1 / UNIDADE), outras = donas.map((o) => [valor(o, -1 / UNIDADE), o]);
      return (u, v) => {
        // O ponto fica na face entre dois voxels. GUARDA: o que foi pintado ou apagado não tem nós, e a linha na face dele é a dos voxels, ainda que o do lado tenha os seus.
        const deitada = Math.abs(u % 1) === 0.5, dois = [-0.5, 0.5].map((d) => { const a = u0 + Math.round(deitada ? u + d : u), b = v0 + Math.round(deitada ? v : v + d); return a >= 0 && b >= 0 && a < w && b < hh ? i0 + a * su + b * sv : -1; });
        const vale = ({ fina }) => dois.every((i) => fina.has(i) && fina.get(i)[n + 4] !== SEM_NO); if (vale(e)) return minha;
        return (outras.find(([f, o]) => vale(o) && dois.some((i) => o.mask[i]) && (f(u, v)[0] < 0 || dois.some((i) => o.fina.get(i)[27] > 0))) || [null])[0];
      };
    }
    /* Os laços de uma camada num corte. Órgão e guia não mudam; estrutura em edição guarda uma versão por corte axial. */
    function laços(k, corte, c) {
      if (resto && c.tipo === 'est' && corte !== resto.t.vistos[PL[k].fixo]) terminar();
      const G = PL[k], chaveC = `${k}|${corte}|${c.tipo === 'est' ? (k === 'axial' ? c.vz[corte] : c.versao) : ''}`;
      const pronto = c.cache.get(chaveC); if (pronto) return pronto;
      let u0 = 0, v0 = 0, u1 = G.w() - 1, v1 = G.h() - 1;
      if (c.caixa) {
        const b = c.caixa;
        if (corte < b[2 * G.fixo] || corte > b[2 * G.fixo + 1]) return [];
        u0 = dim(G.eu) - 1 - b[2 * G.eu + 1]; u1 = dim(G.eu) - 1 - b[2 * G.eu]; v0 = dim(G.ev) - 1 - b[2 * G.ev + 1]; v1 = dim(G.ev) - 1 - b[2 * G.ev];
      }
      const w = u1 - u0 + 1, hh = v1 - v0 + 1, f = new Uint8Array(w * hh), [i0, su, sv] = G.base(corte), m = c.tipo === 'est' && c.mask;
      let algum = 0;
      for (let v = 0, o = 0; v < hh; v++) for (let u = 0, i = i0 + (v + v0) * sv + u0 * su; u < w; u++, i += su, o++) if (m ? m[i] : tem(c, i)) { f[o] = 1; algum = 1; }
      const r = algum ? c.tipo === 'est' ? contornos(f, w, hh, 2, finoDe(c, k, corte, u0, v0)) : contornos(f, w, hh, 1) : [];
      if (u0 || v0) for (const l of r) for (const p of l) { p[0] += u0; p[1] += v0; }
      if (c.cache.size > 1500) c.cache.clear();
      c.cache.set(chaveC, r);
      return r;
    }
    function imagemMascara(k, c) {
      const G = PL[k], w = G.w(), hh = G.h(), tela = document.createElement('canvas'); tela.width = w; tela.height = hh;
      const ctx = tela.getContext('2d'), img = ctx.createImageData(w, hh), [r, g, b] = rgb(c.cor), [i0, su, sv] = G.base(pos[G.fixo]);
      for (let v = 0, o = 0; v < hh; v++) for (let u = 0, i = i0 + v * sv; u < w; u++, i += su, o += 4) if (tem(c, i)) { img.data[o] = r; img.data[o + 1] = g; img.data[o + 2] = b; img.data[o + 3] = 40 + 215 * E.preenche; }
      ctx.putImageData(img, 0, 0); return tela;
    }
    /* A caixa de cada órgão, numa passada só: o contorno depois percorre só o pedaço dele. */
    function caixasDosOrgaos() {
      const b = new Int32Array(256 * 6); for (let r = 0; r < 256; r++) for (let d = 0; d < 3; d++) { b[r * 6 + 2 * d] = 1e6; b[r * 6 + 2 * d + 1] = -1; }
      for (let z = 0, i = 0; z < nz; z++) for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++, i++) {
        const r = org[i]; if (!r) continue; const o = r * 6;
        if (x < b[o]) b[o] = x; if (x > b[o + 1]) b[o + 1] = x; if (y < b[o + 2]) b[o + 2] = y; if (y > b[o + 3]) b[o + 3] = y; if (z < b[o + 4]) b[o + 4] = z; if (z > b[o + 5]) b[o + 5] = z;
      }
      for (const c of CAM.values()) if (c.tipo === 'org') c.caixa = Array.from(b.subarray(c.r * 6, c.r * 6 + 6));
    }

    // ------------------------------------------------ desenho
    function desenhar() { if (!pedido && !E.fechado) { pedido = true; requestAnimationFrame(() => { pedido = false; if (meta && at) { for (const k in PL) desenharPlano(planos[k]); pintarCorte(); if (tela3.z !== pos[2]) cortar3(); } }); } }
    function caminhoLaços(ctx, P, ls) {
      const G = PL[P.k], S = escala(P), [ox, oy] = origem(P), a = G.sw() * S, b = G.sh() * S;
      ctx.beginPath();
      for (const l of ls) { ctx.moveTo(ox + l[0][0] * a, oy + l[0][1] * b); for (let i = 1; i < l.length; i++) ctx.lineTo(ox + l[i][0] * a, oy + l[i][1] * b); ctx.closePath(); }
    }
    function preencher(ctx, cor, quanto) { const [r, g, b] = rgb(cor); ctx.fillStyle = `rgba(${r},${g},${b},${quanto})`; ctx.fill('evenodd'); }
    /* A linha leva uma borda escura: sem ela, a cor clara some sobre o osso e o contraste. */
    function riscar(ctx, cor, largura) { ctx.strokeStyle = 'rgba(3,8,18,.6)'; ctx.lineWidth = largura + 1.4; ctx.stroke(); ctx.strokeStyle = cor; ctx.lineWidth = largura; ctx.stroke(); }
    function desenharPlano(P) {
      const G = PL[P.k], ctx = P.ctx, S = escala(P), w = G.w(), hh = G.h(), corte = pos[G.fixo];
      if (P.el.offsetParent === null) return;
      ctx.setTransform(P.dpr, 0, 0, P.dpr, 0, 0);
      ctx.fillStyle = '#000'; ctx.fillRect(0, 0, P.cw, P.ch);
      const [ox, oy] = origem(P), quadro = [ox - 0.5 * G.sw() * S, oy - 0.5 * G.sh() * S, w * G.sw() * S, hh * G.sh() * S];
      ctx.imageSmoothingEnabled = E.suave; ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(fatiaImagem(P.k), ...quadro);
      ctx.lineJoin = 'round';
      // Primeiro os preenchimentos dos órgãos, depois as linhas: a cor de um nunca esconde o contorno do outro.
      const vistos = [...CAM.values()].filter((c) => E.visiveis.has(c.id)).map((c) => [c, laços(P.k, corte, c)]).filter(([, ls]) => ls.length);
      if (E.preenche) for (const [c, ls] of vistos) { caminhoLaços(ctx, P, ls); preencher(ctx, c.cor, E.preenche ** 1.6 * E.opacGuias); }
      for (const [c, ls] of vistos) { caminhoLaços(ctx, P, ls); ctx.globalAlpha = E.opacGuias; riscar(ctx, c.cor, E.linha * 0.8); ctx.globalAlpha = 1; }
      for (const e of [...EST.values()].filter((x) => x !== at).concat(at)) {
        if (!e.visivel || !e.mask) continue;
        if (E.suave) {
          const ls = laços(P.k, corte, e); if (!ls.length) continue;
          caminhoLaços(ctx, P, ls);
          preencher(ctx, e.cor, e === at ? E.preenche : E.preenche ** 1.6); riscar(ctx, e.cor, e === at ? E.linha * 1.15 : E.linha * 0.9);
        } else { ctx.imageSmoothingEnabled = false; ctx.drawImage(imagemMascara(P.k, e), ...quadro); }
      }
      if (at.sug?.visivel && at.sug.mask && !E.copiando) {
        const ls = laços(P.k, corte, at.sug);
        if (ls.length) { ctx.save(); ctx.setLineDash([7, 4]); caminhoLaços(ctx, P, ls); riscar(ctx, '#ffffff', Math.max(1.4, E.linha * 0.8)); ctx.restore(); }
      }
      if (E.copiando?.k === P.k) { ctx.save(); ctx.setLineDash([6, 4]); caminhoLaços(ctx, P, E.copiando.ls); riscar(ctx, '#ffffff', 1.6); ctx.restore(); }
      if (E.cruz) {
        ctx.save(); ctx.setLineDash([4, 5]); ctx.lineWidth = 1; ctx.strokeStyle = 'rgba(216,180,106,.45)';
        const [cu, cv] = G.uv(pos[0], pos[1], pos[2]), [X, Y] = uvParaTela(P, cu, cv);
        ctx.beginPath(); ctx.moveTo(X, 0); ctx.lineTo(X, P.ch); ctx.moveTo(0, Y); ctx.lineTo(P.cw, Y); ctx.stroke(); ctx.restore();
      }
      if (traço && traço.P === P && traço.ferramenta === 'pencil' && traço.pontos.length > 1) {
        ctx.beginPath(); traço.pontos.forEach(([u, v], i) => { const [X, Y] = uvParaTela(P, u, v); i ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y); });
        ctx.strokeStyle = traço.apagar ? '#ffffff' : at.cor; ctx.lineWidth = 1.5; ctx.globalAlpha = 0.85; ctx.stroke(); ctx.globalAlpha = 1;
      }
      const R = E.regua;
      if (R && R.k === P.k && R.corte === corte) {
        const [xa, ya] = uvParaTela(P, ...R.a), [xb, yb] = uvParaTela(P, ...R.b), mm = Math.hypot((R.a[0] - R.b[0]) * G.sw(), (R.a[1] - R.b[1]) * G.sh());
        ctx.strokeStyle = '#ffe08a'; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(xa, ya); ctx.lineTo(xb, yb); ctx.stroke();
        for (const [x, y] of [[xa, ya], [xb, yb]]) { ctx.beginPath(); ctx.arc(x, y, 3, 0, 7); ctx.fillStyle = '#ffe08a'; ctx.fill(); }
        const t = `${num(mm)} mm`; ctx.font = '600 13px system-ui,sans-serif'; const lt = ctx.measureText(t).width;
        ctx.fillStyle = '#071021dd'; ctx.fillRect((xa + xb) / 2 + 8, (ya + yb) / 2 - 20, lt + 12, 20); ctx.fillStyle = '#ffe08a'; ctx.fillText(t, (xa + xb) / 2 + 14, (ya + yb) / 2 - 5);
      }
      if (hover && hover.P === P) {
        const [X, Y] = uvParaTela(P, hover.u, hover.v);
        const medindo = direito?.moveu && !direito.solto;
        if (medindo || E.ferramenta === 'brush' || E.ferramenta === 'eraser' || puxando()) {
          const raio = Math.max((tamanho() / 2) * S, 1.5);
          ctx.beginPath(); ctx.arc(X, Y, raio, 0, Math.PI * 2);
          if (medindo) preencher(ctx, at.cor, 0.22);
          riscar(ctx, apagando() ? '#ffffff' : at.cor, 1.4);
          if (medindo) { ctx.font = '600 13px system-ui,sans-serif'; ctx.fillStyle = '#fff'; ctx.fillText(`${num(tamanho(), 1)} mm`, X + 6, Y - 8); }
          ctx.beginPath(); ctx.arc(X, Y, 1.2, 0, Math.PI * 2); ctx.fillStyle = ctx.strokeStyle; ctx.fill();
        } else if (E.ferramenta === 'pencil') {
          ctx.beginPath(); ctx.moveTo(X - 6, Y); ctx.lineTo(X + 6, Y); ctx.moveTo(X, Y - 6); ctx.lineTo(X, Y + 6);
          ctx.strokeStyle = at.cor; ctx.lineWidth = 1; ctx.stroke();
        }
      }
      P.rotulo.innerHTML = `<b>${G.nome.toUpperCase()}</b> &nbsp;${naTC(P.k, corte) + 1} / ${meta.forma_total[G.fixo]}`;
      P.corte.max = String(dim(G.fixo) - 1); P.corte.value = String(corte);
      P.el.classList.toggle('ativo', E.ativo === P.k);
    }

    // ------------------------------------------------ silhuetas em 3D: os contornos axiais empilhados, girando com o mouse
    function ligar3(P) {
      let g = null;
      P.canvas.style.cursor = 'grab';
      P.rotulo.innerHTML = '<b>3D</b> &nbsp;arraste para girar';
      P.canvas.addEventListener('pointerdown', (e) => { g = { X: e.clientX, Y: e.clientY, a: E.giro, b: E.inclina, px: P.panX, py: P.panY, mover: e.button !== 0 || e.shiftKey || espaço }; P.canvas.setPointerCapture(e.pointerId); });
      P.canvas.addEventListener('pointermove', (e) => {
        if (!g) return; const dx = e.clientX - g.X, dy = e.clientY - g.Y;
        if (g.mover) { P.panX = g.px + dx; P.panY = g.py + dy; } else { E.giro = g.a + dx * 0.01; E.inclina = Math.max(-1.55, Math.min(1.55, g.b + dy * 0.01)); }
        girar3();
      });
      for (const t of ['pointerup', 'pointercancel']) P.canvas.addEventListener(t, () => { g = null; });
      P.canvas.addEventListener('contextmenu', (e) => e.preventDefault());
      P.canvas.addEventListener('wheel', (e) => { e.preventDefault(); E.zoom3 = Math.max(0.4, Math.min(8, E.zoom3 * (e.deltaY < 0 ? 1.12 : 1 / 1.12))); girar3(); }, { passive: false });
      P.canvas.addEventListener('dblclick', () => { E.giro = 0.5; E.inclina = 0.25; E.zoom3 = 1; E.quadro3 = null; P.panX = P.panY = 0; girar3(); });
    }
    /* GUARDA: trocar de corte e pintar não refazem o 3D. As silhuetas ficam prontas numa tela à parte, e o corte em tela é riscado por cima dela.
       Quando a estrutura muda, a tela é refeita depois que a mão para, um pouco por quadro, e só então trocada. */
    const tela3 = { pronta: null, obra: null, espera: 0, mexeu: 0, z: -1 };
    function camadas3() {
      return [...CAM.values()].filter((c) => c.em_3d === 'contexto' ? E.ossos3 : c.em_3d !== 'nao' && E.visiveis.has(c.id)).concat([...EST.values()].filter((e) => e.visivel && e.mask && e.n && e !== at), at.visivel && at.n ? [at] : []);
    }
    function alturas3(c, perto) { const b = c.caixa; return c.tipo === 'est' ? [0, nz - 1] : [Math.max(perto[0], b ? b[4] : 0), Math.min(perto[1], b ? b[5] : nz - 1)]; }
    function vista3(P) {
      const { C, tam, perto } = quadro3();
      return { P, C, tam, perto, S: Math.min(P.cw, P.ch) / tam * E.zoom3, ca: Math.cos(E.giro), sa: Math.sin(E.giro), cb: Math.cos(E.inclina), sb: Math.sin(E.inclina) };
    }
    const visivel3 = () => { const P = planos.tresd; return P && meta && at && !E.fechado && P.el.offsetParent !== null ? P : null; };
    function silhueta(ctx, V, c, z, noCorte) {
      const { P, C, tam, S, ca, sa, cb, sb } = V, est = c.tipo === 'est', zr = z * sp[2] - C[2];
      ctx.strokeStyle = c.cor;
      for (const l of laços('axial', z, c)) {
        const n = l.length, salto = Math.max(1, Math.floor((V.grosso ? 4 : 1.6) / Math.max(0.2, Math.hypot((l[1][0] - l[0][0]) * sp[0], (l[1][1] - l[0][1]) * sp[1]))));
        let fundo = 0, cont = 0; ctx.beginPath();
        for (let i = 0; i < n; i += salto) {
          const x = (nx - 1 - l[i][0]) * sp[0] - C[0], y = (ny - 1 - l[i][1]) * sp[1] - C[1], xr = ca * x + sa * y, yr = -sa * x + ca * y;
          const X = P.cw / 2 + P.panX - xr * S, Y = P.ch / 2 + P.panY - (zr * cb - yr * sb) * S; fundo += yr * cb + zr * sb; cont++;
          i ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y);
        }
        ctx.closePath();
        const p = Math.max(0, Math.min(1, 0.5 + fundo / Math.max(cont, 1) / (tam * 0.9)));
        ctx.globalAlpha = noCorte ? 1 : (est ? 0.35 + 0.6 * p : 0.12 + 0.4 * p) * (est || E.opacGuias); ctx.lineWidth = (noCorte ? 1.3 : est ? 0.65 : 0.45) * E.linha; ctx.stroke();
      }
    }
    function novaObra(P, grosso) {
      const tela = document.createElement('canvas'), ctx = tela.getContext('2d'), V = { ...vista3(P), grosso }, passo = Math.max(1, Math.round((grosso ? 9 : 3) / sp[2])), fila = [];
      tela.width = P.canvas.width; tela.height = P.canvas.height;
      ctx.setTransform(P.dpr, 0, 0, P.dpr, 0, 0); ctx.lineJoin = 'round';
      for (const c of camadas3()) { const [z0, z1] = alturas3(c, V.perto); for (let z = Math.ceil(z0 / passo) * passo; z <= z1; z += passo) fila.push([c, z]); }
      return { tela, ctx, V, fila, i: 0 };
    }
    function andarObra(o, ate) { while (o.i < o.fila.length && performance.now() < ate) { const [c, z] = o.fila[o.i++]; silhueta(o.ctx, o.V, c, z); } return o.i >= o.fila.length; }
    function seguirObra() {
      const o = tela3.obra; if (!o) return;
      if (!visivel3()) { tela3.obra = null; return; }
      const pintando = traço && DESENHAM.includes(traço.ferramenta);
      if (pintando || performance.now() - tela3.mexeu < 300) { setTimeout(() => { if (tela3.obra === o) requestAnimationFrame(seguirObra); }, 200); return; }
      const acabou = andarObra(o, performance.now() + 9);
      if (acabou) { tela3.pronta = o.tela; tela3.obra = null; }
      if (acabou || !tela3.pronta) mostrar3(o.tela);
      if (!acabou) requestAnimationFrame(seguirObra);
    }
    /* Refaz as silhuetas depois da espera, em ms; um pedido novo substitui o que ainda não terminou. */
    function desenhar3(espera = 0) {
      if (E.fechado) return;
      clearTimeout(tela3.espera); tela3.obra = null;
      tela3.espera = setTimeout(() => { const P = visivel3(); if (!P) return; tela3.obra = novaObra(P, false); requestAnimationFrame(seguirObra); }, espera);
    }
    function mostrar3(parcial) {
      const P = visivel3(); if (!P) return;
      const ctx = P.ctx, tela = parcial || tela3.pronta, V = vista3(P), z = pos[2];
      ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; ctx.fillStyle = '#02050b'; ctx.fillRect(0, 0, P.canvas.width, P.canvas.height);
      if (tela) ctx.drawImage(tela, 0, 0, P.canvas.width, P.canvas.height);
      ctx.setTransform(P.dpr, 0, 0, P.dpr, 0, 0); ctx.lineJoin = 'round';
      for (const c of camadas3()) if (c.tipo === 'est') silhueta(ctx, V, c, z, true);
      ctx.globalAlpha = 1;
    }
    /* Outro corte: só o anel dele muda de lugar. */
    function cortar3() { tela3.mexeu = performance.now(); tela3.z = pos[2]; if (!pedido3) { pedido3 = true; requestAnimationFrame(() => { pedido3 = false; mostrar3(); }); } }
    /* Girando com a mão: menos cortes e menos pontos, para acompanhar o mouse; a imagem inteira volta quando a mão para. */
    function girar3() {
      if (pedido3) return; pedido3 = true;
      requestAnimationFrame(() => {
        pedido3 = false; const P = visivel3(); if (!P) return;
        const o = novaObra(P, true); andarObra(o, performance.now() + 60); tela3.pronta = o.tela; mostrar3(); desenhar3(220);
      });
    }
    /* O enquadramento segue a estrutura em edição e fica parado enquanto ela é pintada; dos órgãos aparecem só os cortes perto dela.
       Estrutura vazia usa a vizinhança do ponto onde o caso abriu. */
    function quadro3() {
      if (E.quadro3?.est === at.id) return E.quadro3;
      const b = at.n ? caixaDe(at) : null, folga = (mm) => Math.round(mm / sp[2]), m = b ? centro(at) : pos;
      return (E.quadro3 = { est: at.id, C: m.map((c, d) => c * sp[d]), perto: b ? [b[4] - folga(20), b[5] + folga(20)] : [m[2] - folga(100), m[2] + folga(100)],
        tam: b ? Math.max(70, 1.25 * Math.hypot((b[1] - b[0]) * sp[0], (b[3] - b[2]) * sp[1], (b[5] - b[4]) * sp[2])) : 260 });
    }
    function caixaDe(e) {
      const b = [nx, 0, ny, 0, nz, 0], m = e.mask;
      for (let i = m ? m.indexOf(1) : -1; i >= 0;) { const f = Math.floor(i / nx) * nx; crescer(b, i); crescer(b, m.lastIndexOf(1, f + nx - 1)); i = m.indexOf(1, f + nx); }
      return b;
    }
    function crescer(b, i) { [i % nx, ((i / nx) | 0) % ny, (i / nxy) | 0].forEach((c, d) => { if (c < b[2 * d]) b[2 * d] = c; if (c > b[2 * d + 1]) b[2 * d + 1] = c; }); }
    /* O centro do volume de uma estrutura, de um órgão ou de uma guia. */
    function centro(e) {
      if (e.centro && e.centroVersao === e.versao) return e.centro;
      let sx = 0, sy = 0, sz = 0, n = 0; const [x0, x1, y0, y1, z0, z1] = e.caixa || [0, nx - 1, 0, ny - 1, 0, nz - 1];
      // De dois em dois voxels basta, menos no que é pequeno a ponto de escapar.
      for (let p = 2; p && !n; p--) for (let z = z0; z <= z1; z++) for (let y = y0; y <= y1; y += p) for (let x = x0, i = idx(0, y, z); x <= x1; x += p) if (tem(e, i + x)) { sx += x; sy += y; sz += z; n++; }
      e.centroVersao = e.versao;
      return (e.centro = n ? [sx / n, sy / n, sz / n] : null);
    }

    // ------------------------------------------------ edição
    /* O que o pincel respeita no momento do traço. Travar um órgão vale para incluir; densidade e 'só dentro de' valem também para retirar. */
    /* O cadeado de um órgão vale para o projeto todo. O de outra estrutura vale para a que está em edição: ao desenhar um nível, os vizinhos ficam de
       fora; a que o projeto declara dentro da outra, ou que pode cobrir a outra, começa aberta. */
    const deEstrutura = (id) => id.startsWith('editavel:');
    /* Estruturas que repartem o mesmo volume, como as cadeias de linfonodos: cada voxel é de uma só. Pintar uma leva a divisa junto, porque o voxel
       sai da vizinha no mesmo traço e volta se o traço for desfeito. A vizinha com o cadeado fechado não cede. A estrutura que fica dentro da vizinha
       cede junto: sem isso ela sobraria para fora da outra, e a exportação recusaria o caso. */
    const reparte = (e) => (meta.reparte || []).includes(e.id) ? meta.reparte.filter((id) => id !== e.id) : [];
    const dentroDeUma = (o, ids) => { for (; o; o = EST.get(o.dentro_de)) if (ids.includes(o.id)) return true; return false; };
    const vizinhasDe = (e) => { const ids = reparte(e); return [...EST.values()].filter((o) => o !== e && !o.erro && dentroDeUma(o, ids)); };
    /* Quem tem divisa com esta estrutura: entre as duas passa uma linha só, e a borda fina de uma pode ser a da outra. */
    const divisas = (e) => (meta.reparte || []).length ? [...EST.values()].filter((o) => o !== e && o.mask && (vizinhasDe(e).includes(o) || vizinhasDe(o).includes(e))) : [];
    function travasDe(e) {
      if (!E.travasEst.has(e.id)) {
        // O que a pessoa escolheu vale para as estruturas que ela já viu; estrutura nova no projeto entra travada, como as outras.
        const livres = new Set([...(e.relacionadas || []), ...reparte(e)]), g = guardado(`travas.${pid}.${e.id}`, null), vistas = new Set(g?.vistas || []);
        E.travasEst.set(e.id, new Set([...(g?.travadas || []), ...[...EST.values()].filter((o) => o !== e && !livres.has(o.id) && !vistas.has(o.id)).map((o) => 'editavel:' + o.id)]));
      }
      return E.travasEst.get(e.id);
    }
    const travado = (id) => deEstrutura(id) ? !!at && travasDe(at).has(id) : E.travados.has(id);
    function travar(id, sim) { const s = deEstrutura(id) ? travasDe(at) : E.travados; if (sim) s.add(id); else s.delete(id); }
    /* Órgão travado barra o pincel, menos o que a estrutura em edição pode atravessar: o vaso passa por dentro do contorno do psoas. */
    const asTravas = () => [...E.travados, ...(at ? travasDe(at) : [])].filter((id) => camada(id) && camada(id) !== at && !(at && (at.livre_em || []).includes(id.replace('orgao:', ''))));
    function limitesDoPincel() {
      const L = { dentro: E.dentro ? camada(E.dentro) : null, hu: E.faixa === 'sua' ? E.hu.slice().sort((a, b) => a - b) : (FAIXAS_HU.find((f) => f[0] === E.faixa) || [])[2] || null, org: null, bits: 0, est: [], nomes: [] };
      for (const id of asTravas()) {
        const c = camada(id);
        L.nomes.push(id);
        if (c.tipo === 'guardada' && !c.mask) L.espera = true;
        if (c.tipo === 'org') (L.org || (L.org = new Uint8Array(256)))[c.r] = 1; else if (c.tipo === 'bit') L.bits |= 1 << c.r; else if (c.mask) L.est.push(c.mask);
      }
      return L;
    }
    function permitido(i, valor, L) {
      if (L.espera) return false;
      if (L.hu && (vol[i] < L.hu[0] || vol[i] > L.hu[1])) return false;
      if (L.dentro && !tem(L.dentro, i)) return false;
      if (valor) {
        if (L.org && L.org[org[i]]) return false;
        if (cam[i] & L.bits) return false;
        for (const m of L.est) if (m[i]) return false;
      }
      return true;
    }
    const novaAcao = (L) => {
      terminar(); const vizinhas = vizinhasDe(at).filter((o) => o.mask), presa = (o) => travado('editavel:' + o.id);
      return { est: at, mudou: new Map(), L: L || null, cedem: vizinhas.filter((o) => !presa(o)), presas: vizinhas.filter(presa), cedeu: new Map(), tomou: new Set(), finos: new Map(), divisas: divisas(at) };
    };
    function pode(acao, i, valor) {
      if (acao.L && !permitido(i, valor, acao.L)) { acao.barrou = true; return false; }
      // Copiar corte, interpolar e as operações não passam pelos limites do pincel, e nem por isso um voxel fica com duas donas.
      if (valor && acao.presas.some((o) => o.mask[i])) { acao.presa = true; return false; }
      return true;
    }
    function marcar(acao, i, valor) {
      const e = acao.est, m = e.mask, igual = m[i] === valor;
      if (igual && !e.fina.has(i) || !pode(acao, i, valor)) return;
      // Pintar por cima da borda fina deixa valer a da pintura, mesmo onde o voxel já tinha este valor.
      trocarFino(acao, e, i); if (igual) return;
      if (!acao.mudou.has(i)) acao.mudou.set(i, m[i]);
      m[i] = valor; e.n += valor ? 1 : -1; e.vz[(i / nxy) | 0]++;
      // GUARDA: a caixa só cresce. O desfazer traz de volta o voxel apagado, e fora dela ele não seria desenhado.
      if (valor) crescer(e.caixa, i);
      if (valor) for (const o of acao.cedem) if (o.mask[i]) {
        o.mask[i] = 0; o.n--; o.vz[(i / nxy) | 0]++; o.versao++; trocarFino(acao, o, i); acao.tomou.add(i);
        const l = acao.cedeu.get(o); l ? l.push(i) : acao.cedeu.set(o, [i]);
      }
    }
    /* O bloco fino de um voxel, ou nada. A linha de quem tem divisa com ela e algum voxel a até dois deste, no mesmo corte, pode mudar, e é redesenhada junto. */
    const PASSOS = [-2, -1, 0, 1, 2].flatMap((z) => [-2, -1, 0, 1, 2].flatMap((y) => [-2, -1, 0, 1, 2].filter((x) => !(x * y * z)).map((x) => [x, y, z])));
    const perto = (m, i) => { for (const [x, y, z] of PASSOS) if (m[i + z * nxy + y * nx + x]) return true; return false; };
    function porFino(e, i, bloco, juntas) {
      const z = (i / nxy) | 0; if (bloco) e.fina.set(i, bloco); else e.fina.delete(i);
      e.vz[z]++; e.versao++; for (const o of juntas) if (perto(o.mask, i)) { o.vz[z]++; o.versao++; }
    }
    function trocarFino(acao, e, i, bloco) {
      const era = e.fina.get(i); if (!era && !bloco) return;
      let l = acao.finos.get(e); if (!l) acao.finos.set(e, l = new Map()); if (!l.has(i)) l.set(i, era);
      porFino(e, i, bloco, acao.divisas);
    }
    /* O passo que fica no código da vizinha: para quem e quanto ela cedeu neste traço. */
    const cedido = (a, o) => ({ op: 'cedeu', para: a.est, ...(a.passo.plano ? { plano: a.passo.plano } : {}), ...(a.passo.cortes ? { cortes: a.passo.cortes } : {}), incluidos: 0, retirados: o.indices.length, minuto: a.passo.minuto });
    function fatias(k) { const c = pos[PL[k].fixo], m = (E.espessura - 1) >> 1, r = []; for (let d = -m; d <= m; d++) if (c + d >= 0 && c + d < dim(PL[k].fixo)) r.push(c + d); return r; }
    function carimbo(P, acao, u, v, valor) {
      const G = PL[P.k], r = E.diametro / 2, sw = G.sw(), sh = G.sh(), w = G.w(), hh = G.h();
      const ru = Math.ceil(r / sw), rv = Math.ceil(r / sh), pts = [];
      for (let iv = Math.max(0, Math.floor(v) - rv); iv <= Math.min(hh - 1, Math.ceil(v) + rv); iv++) for (let iu = Math.max(0, Math.floor(u) - ru); iu <= Math.min(w - 1, Math.ceil(u) + ru); iu++)
        if (((iu - u) * sw) ** 2 + ((iv - v) * sh) ** 2 <= r * r) pts.push([iu, iv]);
      if (!pts.length) { const iu = Math.round(u), iv = Math.round(v); if (iu >= 0 && iv >= 0 && iu < w && iv < hh) pts.push([iu, iv]); }
      for (const c of fatias(P.k)) { const [i0, su, sv] = G.base(c); for (const [iu, iv] of pts) marcar(acao, i0 + iu * su + iv * sv, valor); }
    }
    /* O pincel com Ctrl é borracha enquanto a tecla estiver apertada, também no meio do traço: o que já foi pintado fecha ali, e o resto é outro passo. */
    const apagando = () => E.ferramenta === 'eraser' || E.ferramenta === 'brush' && E.ctrl;
    const naMao = () => apagando() ? 'eraser' : E.ferramenta;
    const mostrarFerramenta = () => { for (const b of FERRAMENTAS) botoes[b]?.setAttribute('aria-pressed', String(b === naMao())); };
    function vigiarCtrl(e) {
      const sim = e.type !== 'blur' && !!(e.ctrlKey || e.metaKey); if (E.ctrl === sim) return; E.ctrl = sim;
      if (E.ferramenta !== 'brush' || !at) return;
      mostrarFerramenta();
      if (traço?.ferramenta === 'brush' || traço?.ferramenta === 'eraser') { fecharPintura(traço); traço.ferramenta = naMao(); traço.acao = novaAcao(traço.acao.L); }
      desenhar();
    }
    const fecharPintura = (t) => { const inclui = t.ferramenta === 'brush'; return fecharAcao(t.acao, inclui ? 'pincel' : 'borracha', passoDoTraço(t, inclui ? 'incluir' : 'retirar')); };
    function pincelar(P, u, v) {
      const valor = traço.ferramenta === 'eraser' ? 0 : 1, G = PL[P.k];
      if (traço.ultimo) {
        const [u0, v0] = traço.ultimo, dist = Math.hypot((u - u0) * G.sw(), (v - v0) * G.sh()), passo = Math.max(Math.min(E.diametro / 3, 0.5 * Math.max(G.sw(), 1)), 0.2);
        const n = Math.max(1, Math.ceil(dist / passo));
        for (let i = 1; i <= n; i++) carimbo(P, traço.acao, u0 + (u - u0) * i / n, v0 + (v - v0) * i / n, valor);
      } else carimbo(P, traço.acao, u, v, valor);
      traço.ultimo = [u, v]; at.versao++; for (const o of traço.acao.cedeu.keys()) o.versao++;
    }
    function preencherPoligono(P, pts, valor, acao) {
      const G = PL[P.k], w = G.w(), hh = G.h(), alvo = [];
      let u0 = Infinity, u1 = -Infinity, v0 = Infinity, v1 = -Infinity;
      for (const [u, v] of pts) { u0 = Math.min(u0, u); u1 = Math.max(u1, u); v0 = Math.min(v0, v); v1 = Math.max(v1, v); }
      for (let iv = Math.max(0, Math.ceil(v0)); iv <= Math.min(hh - 1, Math.floor(v1)); iv++) for (let iu = Math.max(0, Math.ceil(u0)); iu <= Math.min(w - 1, Math.floor(u1)); iu++) {
        let dentroP = false;
        for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
          const [ui, vi] = pts[i], [uj, vj] = pts[j];
          if ((vi > iv) !== (vj > iv) && iu < (uj - ui) * (iv - vi) / (vj - vi) + ui) dentroP = !dentroP;
        }
        if (dentroP) alvo.push([iu, iv]);
      }
      if (!alvo.length) {
        const iu = Math.round(pts.reduce((s, p) => s + p[0], 0) / pts.length), iv = Math.round(pts.reduce((s, p) => s + p[1], 0) / pts.length);
        if (iu >= 0 && iv >= 0 && iu < w && iv < hh) alvo.push([iu, iv]);
      }
      for (const c of fatias(P.k)) { const [i0, su, sv] = G.base(c); for (const [iu, iv] of alvo) marcar(acao, i0 + iu * su + iv * sv, valor); }
      at.versao++;
    }
    /* Puxar: enquanto a mão arrasta, cada movimento parte da linha do início, e só o último fica.
       A borda fina vai SOBRA voxels além do que anda: até ali a linha é a de antes, e o alisamento do resto não sente o que mudou. */
    const SOBRA = 3;
    function pegarBorda(t, u, v) {
      const G = PL[t.P.k], c = pos[G.fixo], fim = dim(G.fixo) - 1, raio = E.puxao / 2, alcance = E.alcance === 'raio' ? raio : Number(E.alcance), n = Math.floor(alcance / sp[G.fixo]);
      if (!at.n) { aviso('Esta estrutura está vazia: desenhe um corte antes de puxar.'); return false; }
      Object.assign(t, { puxao: new window.RadaiPuxao(at.mask, [nx, ny, nz], sp, G.vox(u, v), G.fixo, raio, alcance), de: [u, v], corte: c, cortes: [Math.max(0, c - n), Math.min(fim, c + n)], linhas: new Map(), eram: new Map(), outras: new Map(), finos: new Map() });
      for (let z = Math.max(0, t.cortes[0] - SOBRA); z <= Math.min(fim, t.cortes[1] + SOBRA); z++) { t.linhas.set(z, laços(t.P.k, z, at)); t.finos.set(z, []); }
      for (const i of at.fina.keys()) t.finos.get([i % nx, ((i / nx) | 0) % ny, (i / nxy) | 0][G.fixo])?.push(i);
      const noCirculo = ([z, ls]) => z >= t.cortes[0] && z <= t.cortes[1] && ls.some((l) => l.some(([a, b]) => t.puxao.lado((a - u) * G.sw(), (b - v) * G.sh(), (z - c) * sp[G.fixo], 0) < 1));
      if ([...t.linhas].some(noCirculo)) { aviso(''); return true; }
      aviso('A borda do contorno precisa estar dentro do círculo. Chegue mais perto ou aumente o círculo.'); return false;
    }
    function devolver(acao) {
      const e = acao.est;
      for (const [i, v] of acao.mudou) { e.mask[i] = v; e.n += v ? 1 : -1; e.vz[(i / nxy) | 0]++; }
      for (const [o, l] of acao.cedeu) { o.versao++; for (const i of l) { o.mask[i] = 1; o.n++; o.vz[(i / nxy) | 0]++; } }
      for (const [o, l] of acao.finos) for (const [i, era] of l) porFino(o, i, era, acao.divisas);
      acao.mudou.clear(); acao.cedeu.clear(); acao.tomou.clear(); acao.finos.clear(); acao.barrou = acao.presa = false; e.versao++;
    }
    /* A linha de cada corte anda o que a curva manda. A máscara é a linha nova arredondada: muda o voxel cujo centro ela atravessou, e a fração
       que não coube fica na borda fina. Nos outros dois planos, cada nó vale o que a linha deles valia no lugar de onde ele veio.
       Aqui a borda fina sai só nos cortes que estão na tela. A dos outros fica por fazer, em t.resto. */
    function puxarAte(t, u, v, tudo) {
      const a = t.acao, est = a.est, m = est.mask, prazo = performance.now() + 4; devolver(a); t.ate = [u, v]; t.andou = t.resto = null; t.falta = false; t.vistos = pos.slice();
      const G = PL[t.P.k], { puxao, linhas, corte, cortes: [de, ate], de: [u0, v0] } = t, rumo = puxao.rumo(G.vox(u, v)); if (!rumo) return;
      const { dir, total, passos, tam } = rumo, sw = G.sw(), sh = G.sh(), ru = puxao.raio / sw, rv = puxao.raio / sh, largura = G.w(), altura = G.h(), fundo = dim(G.fixo) - 1;
      const U = Math.max(0, Math.floor(Math.min(u0, u) - ru) - SOBRA), V = Math.max(0, Math.floor(Math.min(v0, v) - rv) - SOBRA), passo = Math.min(0.51, ru / 16, rv / 16);
      const w = Math.min(largura - 1, Math.ceil(Math.max(u0, u) + ru) + SOBRA) - U + 1, h = Math.min(altura - 1, Math.ceil(Math.max(v0, v) + rv) + SOBRA) - V + 1; if (w < 1 || h < 1) return;
      let adiante, lado;
      const alcanca = (x, y, mm) => { const p = (u0 - x) * sw, q = (v0 - y) * sh; adiante = p * dir[G.eu] + q * dir[G.ev]; lado = puxao.lado(p, q, mm, adiante); return puxao.alcanca(adiante, lado, total); };
      const caixa = []; caixa[G.eu] = [U, w]; caixa[G.ev] = [V, h]; caixa[G.fixo] = [fundo - Math.max(...linhas.keys()), linhas.size];
      const outros = Object.keys(PL).filter((k) => PL[k] !== G).map((k) => {
        const Q = PL[k], e = Q.fixo, [ua, na] = caixa[Q.eu], [va, nb] = caixa[Q.ev], [p0, np] = caixa[e], tela = dim(e) - 1 - pos[e], vem = tela + total * dir[e] / sp[e], campos = new Map();
        /* GUARDA: a linha de antes se lê aqui, enquanto a máscara é a de antes; no resto, ela já é a nova. Ler todos os cortes de uma vez prenderia
           o primeiro movimento: os que a tela não pede vêm aos poucos, e ao soltar vem o que falta. */
        for (let s = p0; s < p0 + np; s++) if (!t.outras.has(k + s)) {
          if (!tudo && (s < Math.floor(Math.min(tela, vem)) || s > Math.ceil(Math.max(tela, vem))) && performance.now() > prazo) t.falta = true; else t.outras.set(k + s, laços(k, dim(e) - 1 - s, est));
        }
        const campo = (s) => { let d = campos.get(s); if (!d) campos.set(s, d = distanciaDaLinha(t.outras.get(k + s), ua, va, na, nb)); return d; };
        const valor = (p) => {
          const z = Math.max(p0, Math.min(p0 + np - 1, p[e])), s = Math.floor(z), f = z - s, no = (c) => entreNos(campo(c), 3 * na, 3 * nb, 3 * (p[Q.eu] - ua) + 1, 3 * (p[Q.ev] - va) + 1);
          return Math.round(f ? no(s) * (1 - f) + no(s + 1) * f : no(s));
        };
        return { Q, tela, valor, campo, p0, np, faixa: e === G.eu ? [tela, V, 1, h] : [U, tela, w, 1] };
      });
      // GUARDA: a conta é feita duas vezes no mesmo voxel, na tela e no resto, e tem de dar o mesmo: ela parte do bloco de antes do arrasto, e não do que já foi trocado.
      const velho = (i) => { const l = a.finos.get(est); return a.mudou.has(i) ? undefined : l?.has(i) ? l.get(i) : est.fina.get(i); };
      // A divisa com a vizinha de cadeado fechado não avança.
      const parada = (i, f, su, sv) => { const era = velho(i); return era?.[27] > 0 && f > era[9 * G.fixo + 4] && a.presas.some((z) => z.mask[i + su] || z.mask[i - su] || z.mask[i + sv] || z.mask[i - sv]); };
      /* A borda fina de um pedaço do corte c: nos outros dois planos, só a dos cortes que estão na tela, ou tudo. */
      const borda = (c, novas, mexe, [ua, va, na, nb], tudo) => {
        const mm = (c - corte) * sp[G.fixo], [i0, su, sv] = G.base(c), d = distanciaDaLinha(novas, ua, va, na, nb), W = 3 * na;
        for (let y = va; y < va + nb; y++) for (let x = ua; x < ua + na; x++) {
          const o = (3 * (y - va) + 1) * W + 3 * (x - ua) + 1; if (d[o] === 126 || d[o] === -126) continue;
          const i = i0 + x * su + y * sv, vai = mexe && alcanca(x, y, mm), era = velho(i); if (!vai && era) continue;
          // A linha só entra no voxel que o pincel poderia mudar. Nos outros, a borda fina fica como estava.
          const entra = vai && (d[o] > 0 !== !!m[i] || Math.abs(d[o]) <= UNIDADE / 2);
          if (entra && !pode(a, i, m[i] ? 0 : 1)) continue;
          if (vai && parada(i, d[o], su, sv)) { a.presa = true; continue; }
          if (entra && !(t.andou && c >= t.andou[0] && c <= t.andou[1]) && puxao.anda(adiante, lado, passos, tam) > 0.01) t.andou = [Math.min(c, t.andou ? t.andou[0] : c), Math.max(c, t.andou ? t.andou[1] : c)];
          const novo = new Int8Array(28).fill(SEM_NO), aqui = []; novo[27] = a.tomou.has(i) || era?.[27] > 0 ? 1 : 0; aqui[G.eu] = x; aqui[G.ev] = y; aqui[G.fixo] = fundo - c;
          for (let j = 0; j < 9; j++) novo[9 * G.fixo + j] = d[o + (((j / 3) | 0) - 1) * W + j % 3 - 1];
          for (const { Q, tela, valor } of outros) if (tudo || aqui[Q.fixo] === tela) for (let j = 0; j < 9; j++) {
            const p = aqui.slice(); p[Q.eu] += (j % 3 - 1) / 3; p[Q.ev] += (((j / 3) | 0) - 1) / 3;
            if (vai && alcanca(p[G.eu], p[G.ev], (fundo - p[G.fixo] - corte) * sp[G.fixo])) { const q = adiante - puxao.origem(adiante, lado, passos, tam); p[G.eu] += q * dir[G.eu] / sw; p[G.ev] += q * dir[G.ev] / sh; }
            novo[9 * Q.fixo + j] = valor(p);
          }
          // Nas pontas os três planos discordam um pouco entre si: em nenhum deles a linha deixa mais de meio voxel do lado contrário ao da máscara.
          for (let s = 4; s < 27; s += 9) {
            const falta = novo[s] === SEM_NO ? 0 : m[i] ? Math.max(0, -UNIDADE / 2 - novo[s]) : Math.min(0, UNIDADE / 2 - novo[s]);
            if (falta) for (let j = s - 4; j < s + 5; j++) novo[j] = Math.max(-126, Math.min(126, novo[j] + falta));
          }
          trocarFino(a, est, i, novo);
          // A vizinha perde a borda fina que tinha onde esta linha entrou nela.
          for (const z of a.divisas) if (z.fina.get(i)?.some((f, j) => j < 27 && f !== SEM_NO && novo[j] !== SEM_NO && f + novo[j] > 0.15 * UNIDADE)) trocarFino(a, z, i);
        }
        if (mexe) for (const i of t.finos.get(c)) {
          const q = [i % nx, ((i / nx) | 0) % ny, (i / nxy) | 0], x = largura - 1 - q[G.eu] - ua, y = altura - 1 - q[G.ev] - va;
          const f = x >= 0 && y >= 0 && x < na && y < nb ? d[(3 * y + 1) * W + 3 * x + 1] : 0;
          if (Math.abs(f) === 126 && f > 0 === !!m[i] && !parada(i, f, su, sv)) trocarFino(a, est, i);
        }
      };
      const cruzam = outros.filter(({ faixa: [x, y] }) => x >= U && y >= V && x < U + w && y < V + h).map((o) => o.faixa), feitas = []; est.versao++;
      for (const [c, ls] of linhas) {
        const mexe = c >= de && c <= ate, mm = (c - corte) * sp[G.fixo], [i0, su, sv] = G.base(c);
        const leva = ([x, y]) => { if (!alcanca(x, y, mm)) return null; const q = puxao.anda(adiante, lado, passos, tam); return [x - q * dir[G.eu] / sw, y - q * dir[G.ev] / sh]; }, novas = mexe ? ls.map((l) => levarLaço(l, leva, passo)) : ls;
        if (mexe) {
          if (!t.eram.has(c)) t.eram.set(c, [dentroDaLinha(ls, 0, 0, largura, altura, 1), areaDe(ls, largura, altura)]);
          const [antes, area] = t.eram.get(c), depois = dentroDaLinha(novas, U, V, w, h, 1), muda = new Map(); let cheios = 0, falta = areaDe(novas, largura, altura) - area;
          for (let y = 0, j = 0; y < h; y++) for (let x = 0; x < w; x++, j++) {
            const fica = depois[j], i = i0 + (x + U) * su + (y + V) * sv; cheios += fica; if (m[i] === fica) continue;
            if (fica !== antes[(y + V) * largura + x + U]) { falta -= fica - m[i]; muda.set(i, fica); continue; }
            // O voxel que já estava do lado contrário, por um triz, vai junto quando a linha se afasta dele; ficando, sobraria solto.
            const longe = longeDaLinha(novas, x + U, y + V); if (longe > 0.25 && longe > longeDaLinha(ls, x + U, y + V) + 0.005) muda.set(i, fica);
          }
          // GUARDA: estrutura de um ou dois voxels some ao andar meio voxel. Passando de 3% do volume, ela ganha ou perde os voxels mais perto da linha.
          falta = Math.round(falta);
          if (Math.abs(falta) > 0.03 * cheios) {
            const d = distanciaDaLinha(novas, U, V, w, h), ganha = falta > 0 ? 1 : 0, perto = [];
            for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = i0 + (x + U) * su + (y + V) * sv, f = Math.abs(d[(9 * y + 3) * w + 3 * x + 1]); if (f < 126 && (muda.has(i) ? muda.get(i) : m[i]) !== ganha && depois[y * w + x] !== ganha && alcanca(x + U, y + V, mm)) perto.push([f, i]); }
            perto.sort((p, q) => p[0] - q[0]).slice(0, Math.abs(falta)).forEach(([, i]) => { if (!muda.delete(i)) muda.set(i, ganha); });
          }
          for (const [i, v] of muda) marcar(a, i, v);
        }
        feitas.push([c, novas, mexe]); for (const pedaço of c === corte ? [[U, V, w, h]] : cruzam) borda(c, novas, mexe, pedaço, false);
      }
      t.resto = function* () {
        for (const { campo, p0, np } of outros) for (let s = p0; s < p0 + np; s++) { campo(s); yield; }
        for (const [c, novas, mexe] of feitas) { borda(c, novas, mexe, [U, V, w, h], true); yield; }
      };
      nadaAndou(t);
    }
    function nadaAndou(t) { const a = t.acao, { barrou, presa } = a; if (t.andou || a.mudou.size) return; devolver(a); Object.assign(a, { barrou, presa }); }
    /* Ao soltar, o que está na tela já está pronto, e o resto da borda fina sai em pedaços curtos, um por quadro. GUARDA: quem lê a borda fina de outro corte,
       começa outra ação, desfaz ou grava os passos chama terminar() antes, e o resto sai de uma vez. */
    let resto = null;
    function terminar(ate = Infinity) {
      if (!resto) return;
      while (!resto.passos.next().done) if (performance.now() > ate) return;
      const { t, registro } = resto; resto = null;
      registro.finos = finosDe(t.acao); registro.passo.cortes = passoDoTraço(t, 'puxar').cortes; desenhar();
    }
    function seguirResto() { terminar(performance.now() + 8); if (resto && !E.fechado) requestAnimationFrame(seguirResto); }
    function fecharPuxao(t) {
      const G = PL[t.P.k], [u, v] = t.vai;
      // Um clique com a mão tremendo não é um arrasto.
      if (Math.hypot((u - t.de[0]) * G.sw(), (v - t.de[1]) * G.sh()) < 0.2) return devolver(t.acao);
      if (t.falta || t.ate?.[0] !== u || t.ate[1] !== v) puxarAte(t, u, v, true);
      const passos = t.resto ? t.resto() : [].values();
      // Nada andou nos cortes que estão na tela: só o resto diz se algum outro andou.
      if (!t.andou && !t.acao.mudou.size) { while (!passos.next().done); nadaAndou(t); }
      if (fecharAcao(t.acao, 'puxar em 3D', passoDoTraço(t, 'puxar'))) { resto = { t, passos, registro: E.desfazer.at(-1) }; requestAnimationFrame(seguirResto); }
    }
    function largarPuxao() { const t = traço; traço = null; devolver(t.acao); aviso('Nada mudou: o arrasto foi cancelado.'); desenhar(); }
    function mudou(e) {
      e.versao++; e.sujo = true; E.ultimaMudanca = performance.now(); E.sujoDesde = E.sujoDesde || E.ultimaMudanca; pintarSalvo();
      if (e === at && e.sug?.mask) { clearTimeout(E.contaSug); E.contaSug = setTimeout(contarSugestao, 600); }
    }
    const finosDe = (acao) => [...acao.finos].map(([o, l]) => ({ est: o.id, indices: [...l.keys()], antes: [...l.values()], depois: Array.from(l.keys(), (i) => o.fina.get(i)) }));
    function fecharAcao(acao, nome, passo) {
      const e = acao.est;
      if (!acao.mudou.size && !acao.finos.size) {
        if (acao.barrou || acao.presa) aviso(acao.barrou ? 'Nada mudou: os limites do pincel barraram estes voxels.' : 'Nada mudou: a estrutura vizinha está com o cadeado fechado.');
        return false;
      }
      const indices = Int32Array.from(acao.mudou.keys()), antes = Uint8Array.from(acao.mudou.values()), depois = new Uint8Array(indices.length);
      let entrou = 0; indices.forEach((i, k) => { depois[k] = e.mask[i]; entrou += e.mask[i]; });
      const L = acao.L, limites = L && (L.hu || L.dentro || L.nomes.length) ? { ...(L.dentro ? { dentro: L.dentro.id } : {}), ...(L.nomes.length ? { fora: L.nomes } : {}), ...(L.hu ? { hu: L.hu } : {}) } : undefined;
      E.desfazer.push({ est: e.id, nome, indices, antes, depois, outras: [...acao.cedeu].map(([o, l]) => ({ est: o.id, indices: Int32Array.from(l) })), finos: finosDe(acao), passo: { ...passo, ...(limites ? { limites } : {}), incluidos: entrou, retirados: indices.length - entrou, minuto: Math.round(minutos(e) * 10) / 10 } });
      if (E.desfazer.length > 200) { const velha = E.desfazer.shift(); EST.get(velha.est)?.passos.push(velha.passo); for (const o of velha.outras) EST.get(o.est)?.passos.push(cedido(velha, o)); }
      for (const o of acao.cedeu.keys()) mudou(o);
      E.refazer = []; mudou(e); pintarEstruturas(); pintarPassos(); cortar3(); desenhar3(900);
      return true;
    }
    function passoDoTraço(t, op) {
      const f = PL[t.P.k].fixo, c = fatias(t.P.k), o = meta.caixa[f][0];
      if (t.puxao) {
        const naTc = ([u, v]) => PL[t.P.k].vox(u, v).map((x, d) => Math.round((x + meta.caixa[d][0]) * 100) / 100); let [menor, maior] = t.acao.mudou.size || !t.andou ? [Infinity, -Infinity] : t.andou;
        for (const i of t.acao.mudou.keys()) { const k = [i % nx, ((i / nx) | 0) % ny, (i / nxy) | 0][f]; if (k < menor) menor = k; if (k > maior) maior = k; }
        return { op, ferramenta: 'puxar', plano: t.P.k, cortes: [menor + o, maior + o], de: naTc(t.de), ate: naTc(t.ate), raio_mm: t.puxao.raio, alcance_mm: t.puxao.alcance };
      }
      return { op, ferramenta: t.ferramenta === 'pencil' ? 'lapis' : 'pincel', plano: t.P.k, cortes: [c[0] + o, c[c.length - 1] + o], ...(t.ferramenta === 'pencil' ? {} : { diametro_mm: E.diametro }) };
    }
    function parado() { if (!E.ocupado && !traço) return true; aviso('Aguarde o que está em andamento terminar.'); return false; }
    function aplicar(pilhaDe, pilhaPara, campoValor) {
      if (!parado()) return;
      terminar(); const a = pilhaDe.pop(); if (!a) return;
      const e = EST.get(a.est); if (e !== at) ativar(e.id);
      a.indices.forEach((i, k) => { const v = a[campoValor][k]; if (e.mask[i] !== v) { e.mask[i] = v; e.n += v ? 1 : -1; e.vz[(i / nxy) | 0]++; } });
      for (const o of a.outras) {
        const viz = EST.get(o.est), v = campoValor === 'antes' ? 1 : 0;
        for (const i of o.indices) if (viz.mask[i] !== v) { viz.mask[i] = v; viz.n += v ? 1 : -1; viz.vz[(i / nxy) | 0]++; }
        mudou(viz);
      }
      for (const f of a.finos) { const o = EST.get(f.est), juntas = divisas(o); f.indices.forEach((i, k) => porFino(o, i, f[campoValor][k], juntas)); }
      pilhaPara.push(a); mudou(e); pintarEstruturas(); pintarPassos(); desenhar(); cortar3(); desenhar3(900);
      aviso((campoValor === 'antes' ? 'Desfeito: ' : 'Refeito: ') + a.nome);
    }
    const desfazer = () => aplicar(E.desfazer, E.refazer, 'antes');
    const refazer = () => aplicar(E.refazer, E.desfazer, 'depois');
    function trocarMascara(novo, nome, passo) {
      const acao = novaAcao(), m = at.mask; for (let i = 0; i < novo.length; i++) if (novo[i] !== m[i]) marcar(acao, i, novo[i]);
      const mudou = fecharAcao(acao, nome, passo); desenhar(); return mudou ? acao.mudou.size : 0;
    }
    async function ocupar(texto, fazer) {
      if (!at || !parado()) return;
      E.ocupado = true; aviso(texto); raiz.classList.add('ocupada');
      try { await E.salvando; await fazer(); } catch (e) { if (e.name !== 'AbortError') aviso(e.message, 'erro'); } finally { E.ocupado = false; raiz.classList.remove('ocupada'); }
    }
    const interpolar = () => ocupar('Interpolando…', async () => {
      const r = await pedir(rota('interpolar', at.id), { method: 'POST', body: at.mask }), cortes = JSON.parse(r.headers.get('X-Forge-Cortes') || '[]');
      trocarMascara(new Uint8Array(await r.arrayBuffer()), 'interpolação', { op: 'interpolar', plano: 'axial', cortes: cortes.map((z) => z + meta.caixa[2][0]) });
      aviso(cortes.length ? `Interpolação: ${quantos(cortes.length, 'corte axial preenchido', 'cortes axiais preenchidos')}: ${cortes.map((z) => z + meta.caixa[2][0] + 1).join(', ')}` : 'Nenhum corte vazio entre cortes desenhados.', 'ok');
    });
    /* O corte para recebe o que está em de, ou fica vazio. A borda fina vem junto; nos outros dois planos, a linha dele passa a ser a dos voxels. */
    function porNoCorte(k, para, de, nome, op, somar) {
      const acao = novaAcao(), G = PL[k], [a, su, sv] = G.base(para), m = at.mask, n = 9 * G.fixo, b = de === null ? null : G.base(de)[0];
      for (let v = 0; v < G.h(); v++) for (let u = 0; u < G.w(); u++) {
        const i = a + u * su + v * sv, j = b + u * su + v * sv, vem = b === null ? 0 : m[j]; if (somar && !vem) continue;
        marcar(acao, i, vem);
        const fino = b !== null && !somar && m[i] === vem && at.fina.get(j); if (fino) trocarFino(acao, at, i, fino.map((x, q) => q === 27 ? acao.tomou.has(i) : q >= n && q < n + 9 ? x : SEM_NO));
      }
      const mudou = fecharAcao(acao, nome, { op, plano: k, cortes: [naTC(k, para), naTC(k, para)], ...(somar ? { modo: 'somar' } : {}) }); desenhar();
      return mudou ? 'mudou' : acao.presa ? 'presa' : '';
    }
    function doCorte(de, nome, op) {
      if (!parado() || de !== null && (de < 0 || de >= nz)) return;
      const r = porNoCorte('axial', pos[2], de, nome, op); if (r === 'mudou') aviso(nome[0].toUpperCase() + nome.slice(1) + '.', 'ok'); else if (!r) aviso('Nada mudou neste corte.');
    }
    const copiarCorte = (d) => doCorte(pos[2] + d, `corte copiado do ${d > 0 ? 'de cima' : 'de baixo'}`, d > 0 ? 'copiar_de_cima' : 'copiar_de_baixo');
    /* Leva o contorno do corte em tela para o vizinho e vai atrás dele. O plano é o último em que a mão mexeu, e para cima é o mesmo lado da roda. */
    async function levarAoVizinho(d) {
      if (!parado()) return;
      const k = emUso(), G = PL[k], de = pos[G.fixo], para = de + d, ls = laços(k, de, at), [a, su, sv] = G.base(de), b = G.base(para)[0];
      if (!ls.length) return aviso('Este corte não tem contorno desta estrutura.');
      if (para < 0 || para >= dim(G.fixo)) return aviso('Não há corte vizinho deste lado.');
      let ocupado = false, igual = true;
      for (let v = 0; v < G.h(); v++) for (let u = 0; u < G.w(); u++) { const o = u * su + v * sv; if (at.mask[b + o]) ocupado = true; if (at.mask[a + o] !== at.mask[b + o]) igual = false; }
      if (!at.visivel) { at.visivel = true; pintarEstruturas(); }
      irPara(G.fixo, para);
      const modo = ocupado && !igual ? await perguntarCopia(k, para, ls) : 'substituir'; if (!modo) return irPara(G.fixo, de);
      const r = porNoCorte(k, para, de, 'corte copiado', d > 0 ? 'copiar_de_baixo' : 'copiar_de_cima', modo === 'somar');
      if (r === 'mudou') aviso(`Contorno copiado do corte ${naTC(k, de) + 1} para o corte ${naTC(k, para) + 1}.`, 'ok'); else if (!r) aviso(`O corte ${naTC(k, para) + 1} já tem este contorno. Nada mudou.`);
    }
    function perguntarCopia(k, corte, ls) {
      return new Promise((responder) => {
        const texto = `O corte ${naTC(k, corte) + 1} já tem contorno de ${at.nome}.`, fim = (modo, e) => { E.copiando = null; E.respondeu = e; d.remove(); desenhar(); responder(modo); };
        const b = (nome, modo) => h('button', { class: 'botao mini-b', type: 'button', onclick: (e) => fim(modo, e) }, nome), desistir = b('Cancelar', '');
        const d = h('dialog', { class: 'copia-corte', role: 'alertdialog', 'aria-label': texto, oncancel: (e) => { e.preventDefault(); fim('', e); } }, h('p', {}, texto), h('p', { class: 'nota' }, 'O tracejado branco é o contorno que vai ser copiado.'),
          h('div', { class: 'linha-botoes' }, b('Substituir', 'substituir'), b('Somar', 'somar'), desistir));
        // No lado oposto ao do plano, para não cobrir os dois contornos.
        const q = area.getBoundingClientRect(), p = planos[k].el.getBoundingClientRect(), esquerda = p.left + p.right > q.left + q.right + 1;
        Object.assign(d.style, { [esquerda ? 'left' : 'right']: (esquerda ? q.left : innerWidth - q.right) + 12 + 'px', bottom: innerHeight - q.bottom + 34 + 'px' });
        E.copiando = { k, ls }; document.body.append(d); d.showModal(); desistir.focus(); desenhar();
      });
    }
    // ------------------------------------------------ sugestão do código, ao lado do desenho
    // GUARDA: a sugestão mora em e.sug, fora de EST e de CAM: assim não entra nas medidas, nos cadeados, no 3D nem no que é gravado.
    async function trazerSugestao(e) {
      if (!e.sug.mask) {
        const m = new Uint8Array(await (await pedir(rota('sugestao', e.id) + '&sha256=' + e.sug.sha256)).arrayBuffer());
        if (m.length !== vol.length) throw new Error('Sugestão com tamanho inesperado.');
        e.sug.mask = m; e.sug.caixa = caixaDe(e.sug);
      }
      return e.sug;
    }
    /* O acordo com o desenho que está na tela agora. */
    function contarSugestao() {
      const s = at?.sug, m = at?.mask; if (!s?.mask || !m || E.fechado) return;
      let dois = 0, mais = 0, menos = 0; for (let i = 0; i < m.length; i++) if (s.mask[i]) m[i] ? dois++ : mais++; else if (m[i]) menos++;
      Object.assign(s, { dice: dois + mais + menos ? 2 * dois / (2 * dois + mais + menos) : 1, acrescenta_ml: mais * mlPorVoxel(), tira_ml: menos * mlPorVoxel() }); pintarSugestao();
    }
    const acordoDe = (s) => `acordo ${Number(s.dice).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} · acrescenta ${num(s.acrescenta_ml)} mL, tira ${num(s.tira_ml)} mL`;
    function pintarSugestao() {
      const s = at?.sug; faixaSug.hidden = !s; if (!s) return;
      const b = (nome, dica, fazer, mais) => h('button', { class: 'botao mini-b', type: 'button', title: dica, onclick: fazer, ...mais }, nome), igual = !s.acrescenta_ml && !s.tira_ml;
      faixaSug.replaceChildren(...limpos(h('p', {}, h('b', {}, 'Sugestão nova do código'), igual ? ' · igual ao seu desenho' : ' · ' + acordoDe(s)),
        h('div', { class: 'linha-botoes' }, b(s.visivel ? 'Esconder' : 'Mostrar', 'Tracejado branco por cima do seu desenho, nos três planos. O desenho não muda.', verSugestao, { 'aria-pressed': String(s.visivel) }),
          igual ? null : b('Usar neste corte', 'Põe a sugestão no lugar do seu contorno, só no corte do plano em uso. Ctrl+Z desfaz.', () => usarSugestao(false)),
          igual ? null : b('Usar na estrutura toda', 'Põe a sugestão no lugar do seu desenho, em todos os cortes. Ctrl+Z desfaz.', () => usarSugestao(true)),
          b('Dispensar', 'Tira esta sugestão da tela e da lista. O seu desenho não muda, e a próxima sugestão diferente aparece.', dispensarSugestao))));
    }
    const dispensarSugestao = () => ocupar('Dispensando a sugestão…', async () => {
      const e = at; await pedir(rota('dispensar', e.id) + '&sha256=' + e.sug.sha256, { method: 'POST' });
      e.sug = null; pintarEstruturas(); pintarSugestao(); desenhar(); aviso('Sugestão dispensada. O seu desenho não mudou.', 'ok');
    });
    const verSugestao = () => {
      if (at.sug.visivel) { at.sug.visivel = false; pintarSugestao(); return desenhar(); }
      return ocupar('Trazendo a sugestão…', async () => { (await trazerSugestao(at)).visivel = true; contarSugestao(); desenhar(); aviso('Sugestão do código em tracejado branco.', 'ok'); });
    };
    const usarSugestao = (toda) => {
      // O corte é o que estava na tela no clique, e não o de quando a sugestão chegar.
      const k = emUso(), G = PL[k], corte = pos[G.fixo], nome = toda ? 'sugestão do código na estrutura toda' : `sugestão do código no corte ${naTC(k, corte) + 1}`;
      return ocupar('Trazendo a sugestão…', async () => {
        const s = await trazerSugestao(at), acao = novaAcao(), passo = { op: 'sugestao', sugestao: s.sha256, plano: toda ? 'axial' : k, cortes: toda ? [meta.caixa[2][0], meta.caixa[2][1] - 1] : [naTC(k, corte), naTC(k, corte)], ...(toda ? { toda: true } : {}) };
        if (toda) { for (let i = 0; i < s.mask.length; i++) if (s.mask[i] !== at.mask[i]) marcar(acao, i, s.mask[i]); }
        else { const [a, su, sv] = G.base(corte); for (let v = 0; v < G.h(); v++) for (let u = 0; u < G.w(); u++) { const i = a + u * su + v * sv; marcar(acao, i, s.mask[i]); } }
        const feito = fecharAcao(acao, nome, passo); contarSugestao(); desenhar();
        if (feito) aviso(`${nome[0].toUpperCase() + nome.slice(1)}: ${num(acao.mudou.size * mlPorVoxel(), 2)} mL mudaram${acao.presa ? '; o que está em estrutura com cadeado ficou como estava' : ''}. Ctrl+Z desfaz.`, 'ok');
        else if (!acao.presa) aviso('Neste corte a sugestão é igual ao seu desenho.');
      });
    };
    async function operar(passo, nome) {
      await ocupar('Calculando…', async () => {
        // O servidor faz a conta com o que está gravado: a outra estrutura com mudança na tela é salva antes.
        for (const id of new Set([passo.estrutura, ...(passo.fora_de || [])].filter((x) => x && deEstrutura(x)))) { const outra = EST.get(id.slice(9)); if (outra?.sujo) await enviar('rascunho', outra); }
        const r = await pedir(rota('operar', at.id), { method: 'POST', body: new Blob([at.mask, JSON.stringify({ passo })]) });
        const mudou = trocarMascara(new Uint8Array(await r.arrayBuffer()), nome, { op: 'operacao', ...passo });
        aviso(mudou ? `${nome}: ${num(mudou * mlPorVoxel(), 2)} mL mudaram.` : 'A operação não mudou nada.', 'ok');
      });
    }

    // ------------------------------------------------ ponteiro
    function tocar() { const t = performance.now(); if (E.ultimoToque && at && t - E.ultimoToque < 60000) at.segundos += (t - E.ultimoToque) / 1000; E.ultimoToque = t; }
    const minutos = (e) => (e.minutos_anteriores || 0) + e.segundos / 60;
    function apertar(P, e) {
      // GUARDA: o segundo clique de um clique duplo na resposta da cópia cai no visor que estava atrás dela, e pintaria nele.
      if (E.respondeu && e.timeStamp - E.respondeu.timeStamp < 700 && Math.hypot(e.clientX - E.respondeu.clientX, e.clientY - E.respondeu.clientY) < 8) return;
      if (traço) { if (e.pointerId !== traço.ponteiro) return; soltar(traço.P, e); }
      // O que acabou de ser digitado num campo (diâmetro, densidade) entra em vigor antes do traço, e não no meio dele.
      if (/^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement?.tagName || '')) document.activeElement.blur();
      fecharRadial(); E.ativo = P.k; tocar(); esperada = null;
      if (!at) return;
      vigiarCtrl(e);
      const [X, Y] = ponteiro(P, e), [u, v] = telaParaUV(P, X, Y), ferr = (e.button === 1 || espaço) ? 'pan' : naMao();
      // Botão direito: arrastar para os lados muda o diâmetro, com o círculo à vista; clicar parado abre o menu.
      direito = e.button === 2 ? { P, ponteiro: e.pointerId, X, u, v, d: tamanho(), moveu: false, solto: false, menu: null } : null;
      if (direito) { P.canvas.setPointerCapture(e.pointerId); return; }
      if (E.ocupado && DESENHAM.includes(ferr)) return;
      P.canvas.setPointerCapture(e.pointerId);
      traço = { P, ponteiro: e.pointerId, ferramenta: ferr, X0: X, Y0: Y, panX: P.panX, panY: P.panY, wl: { ...E.wl }, pontos: [[u, v]], ultimo: null, acao: novaAcao(limitesDoPincel()), apagar: e.altKey };
      if (DESENHAM.includes(ferr) && !at.visivel) { at.visivel = true; pintarEstruturas(); }
      if (ferr === 'brush' || ferr === 'eraser') { pincelar(P, u, v); desenhar(); }
      else if (ferr === 'puxar') { if (!pegarBorda(traço, u, v)) traço = null; }
      else if (ferr === 'pointer') navegar(P, u, v);
      else if (ferr === 'ruler') {
        // Arrastando, ou em dois cliques: o segundo fecha a medida que ainda é um ponto.
        const R = E.regua, corte = pos[PL[P.k].fixo], segundo = R && R.k === P.k && R.corte === corte && R.a[0] === R.b[0] && R.a[1] === R.b[1];
        E.regua = { k: P.k, corte, a: segundo ? R.a : [u, v], b: [u, v] };
      }
    }
    function mover(P, e) {
      if (traço && e.pointerId !== traço.ponteiro) return;
      // O navegador pode não avisar que o botão foi solto, como na troca de janela no meio do arrasto: sem botão apertado, o traço acabou.
      if (!e.buttons && (traço || (direito && !direito.solto && e.pointerId === direito.ponteiro))) soltar(traço ? traço.P : direito.P, e);
      const [X, Y] = ponteiro(P, e), [u, v] = telaParaUV(P, X, Y);
      if (direito && !direito.solto && e.pointerId === direito.ponteiro) {
        const dx = X - direito.X; if (Math.abs(dx) > 4) direito.moveu = true;
        if (direito.moveu) { hover = { P, u: direito.u, v: direito.v }; porDiametro(Math.round((direito.d + 2 * dx / escala(P)) * 10) / 10); mostrarTamanho(); }
        return;
      }
      hover = { P, u, v }; vigiarCtrl(e); leitura(P, u, v);
      if (!traço || traço.P !== P) { desenhar(); return; }
      tocar();
      const f = traço.ferramenta;
      if (f === 'pan') { P.panX = traço.panX + X - traço.X0; P.panY = traço.panY + Y - traço.Y0; }
      else if (f === 'window') { E.wl = { w: Math.max(1, traço.wl.w + (X - traço.X0) * 4), l: traço.wl.l - (Y - traço.Y0) * 2 }; mostrarJanela(); }
      else if (f === 'brush' || f === 'eraser') pincelar(P, u, v);
      else if (f === 'puxar') {
        // O ponteiro anda mais depressa do que a conta: vale a última posição, uma vez por quadro da tela.
        const t = traço; t.vai = [u, v]; if (t.espera) return; t.espera = true;
        requestAnimationFrame(() => { t.espera = false; if (traço === t) { puxarAte(t, ...t.vai); desenhar(); cortar3(); } }); return;
      } else if (f === 'pencil') { const ul = traço.pontos[traço.pontos.length - 1]; if (Math.hypot(u - ul[0], v - ul[1]) > 0.15) traço.pontos.push([u, v]); }
      else if (f === 'pointer') navegar(P, u, v);
      else if (f === 'ruler') E.regua.b = [u, v];
      desenhar();
    }
    function soltar(P, e) {
      if (direito && !direito.solto && e.pointerId === direito.ponteiro) {
        direito.solto = true; direito.fim = performance.now(); desenhar();
        if (direito.menu && !direito.moveu) abrirRadial(P, direito.menu);
        return;
      }
      if (!traço || traço.P !== P || e.pointerId !== traço.ponteiro) return;
      const t = traço; traço = null;
      if (t.ferramenta === 'brush' || t.ferramenta === 'eraser') fecharPintura(t);
      else if (t.puxao) { if (t.vai) fecharPuxao(t); }
      else if (t.ferramenta === 'pointer') {
        // Um clique parado põe em edição o contorno que está sob o ponteiro.
        const [X, Y] = ponteiro(P, e), aqui = Math.hypot(X - t.X0, Y - t.Y0) < 4 && sobPonteiro(P, X, Y);
        if (aqui && aqui !== at) { ativar(aqui.id); if (aqui === at) aviso(`Em edição: ${aqui.nome}.`); }
      } else if (t.ferramenta === 'pencil' && t.pontos.length >= 3) { preencherPoligono(P, t.pontos, t.apagar ? 0 : 1, t.acao); fecharAcao(t.acao, t.apagar ? 'lápis (retirar)' : 'lápis', passoDoTraço(t, t.apagar ? 'retirar' : 'incluir')); }
      desenhar();
    }
    /* A linha visível mais perto do ponteiro, até 6 px; longe de todas, o menor dos contornos que contêm o ponto. Fora da imagem, nada. */
    function sobPonteiro(P, X, Y) {
      const G = PL[P.k], [u, v] = telaParaUV(P, X, Y), p = G.vox(Math.round(u), Math.round(v)); if (!dentro(...p)) return null;
      const a = G.sw() * escala(P), b = G.sh() * escala(P), i = idx(...p), px = (l) => l.map(([x, y]) => [x * a, y * b]);
      return [...EST.values()].filter((o) => o.visivel && o.mask).map((o) => ({ o, tem: o.mask[i], longe: Math.min(7, Math.ceil(longeDaLinha(laços(P.k, pos[G.fixo], o).map(px), u * a, v * b))) }))
        .filter((c) => c.tem || c.longe < 7).sort((c, d) => c.longe - d.longe || d.tem - c.tem || c.o.n - d.o.n)[0]?.o;
    }
    function navegar(P, u, v) { const [x, y, z] = PL[P.k].vox(Math.round(u), Math.round(v)); if (dentro(x, y, z)) { pos = [x, y, z]; desenhar(); } }
    function leitura(P, u, v) {
      const [x, y, z] = PL[P.k].vox(Math.round(u), Math.round(v));
      if (!dentro(x, y, z)) { status.hu.textContent = ''; return; }
      const c = meta.caixa, i = idx(x, y, z), marcas = [...EST.values(), ...CAM.values()].filter((k) => tem(k, i)).map((k) => k.nome);
      status.pos.textContent = `corte axial ${z + c[2][0] + 1} · x ${x + c[0][0]} y ${y + c[1][0]}`;
      status.hu.textContent = `${vol[i]} HU` + (marcas.length ? ` · ${marcas.slice(0, 4).join(', ')}` : '');
    }
    function roda(P, e) {
      e.preventDefault(); fecharRadial(); E.ativo = P.k;
      const sobe = e.deltaY < 0;
      if (e.shiftKey && e.altKey) { mudarDiametro(sobe ? 1 : -1); return; }
      if (e.ctrlKey || e.altKey) { const [X, Y] = ponteiro(P, e); zoomEm(P, X, Y, sobe ? 1.15 : 1 / 1.15); return; }
      const G = PL[P.k], passo = e.shiftKey ? 5 : 1;
      // GUARDA: rolar para cima sobe na anatomia (corte superior, anterior ou à esquerda do paciente conforme o plano).
      irPara(G.fixo, pos[G.fixo] + (sobe ? passo : -passo));
      if (hover && hover.P === P) leitura(P, hover.u, hover.v);
    }
    /* O plano em que a mão mexeu por último; se ele está escondido, o que está à vista. */
    const emUso = () => [E.ativo, ...Object.keys(PL)].find((k) => planos[k].el.offsetParent) || 'axial';
    function irPara(d, c) { if (traço && DESENHAM.includes(traço.ferramenta)) return; pos[d] = Math.max(0, Math.min(dim(d) - 1, c)); desenhar(); }
    function zoomEm(P, X, Y, f) {
      const z = Math.max(0.5, Math.min(40, P.zoom * f)), f2 = z / P.zoom;
      P.panX = X - P.cw / 2 - (X - P.cw / 2 - P.panX) * f2; P.panY = Y - P.ch / 2 - (Y - P.ch / 2 - P.panY) * f2;
      P.zoom = z; status.zoom.textContent = `zoom ${z.toFixed(1)}×`; desenhar();
    }
    /* Põe o cruzamento das três linhas no meio dos visores: em todos, ou só nos que têm zoom. */
    function centralizar(todos) {
      const aqui = hover && uvParaTela(hover.P, hover.u, hover.v);
      for (const k in PL) { const P = planos[k], G = PL[k], S = escala(P), [u, v] = G.uv(...pos), anda = todos || P.zoom > 1; P.panX = anda ? ((G.w() - 1) / 2 - u) * G.sw() * S : 0; P.panY = anda ? ((G.h() - 1) / 2 - v) * G.sh() * S : 0; }
      // A imagem andou debaixo do ponteiro: o círculo e a leitura são do lugar novo.
      if (hover) [hover.u, hover.v] = telaParaUV(hover.P, ...aqui);
      leitura(...(hover ? [hover.P, hover.u, hover.v] : [planos.axial, ...PL.axial.uv(...pos)]));
      desenhar();
    }
    const irAoPonto = (p, todos) => { pos = p.map((c, d) => Math.max(0, Math.min(dim(d) - 1, Math.round(c)))); centralizar(todos); };
    function enquadrar() { for (const k in PL) Object.assign(planos[k], { zoom: 1, panX: 0, panY: 0 }); desenhar(); }
    const puxando = () => E.ferramenta === 'puxar', tamanho = () => puxando() ? E.puxao : E.diametro;
    const mostrarDiametro = () => { for (const c of camposDiametro) c.value = String(tamanho()); };
    function porDiametro(mm) {
      if (puxando()) { E.puxao = Math.max(4, Math.min(120, Number(mm) || 30)); guardar('puxao', E.puxao); }
      else { E.diametro = Math.max(0.5, Math.min(60, Number(mm) || 5)); guardar(`diametro.${pid}.${at.id}`, E.diametro); }
      mostrarDiametro(); desenhar();
    }
    const mostrarTamanho = () => aviso(`${puxando() ? 'Círculo' : 'Pincel'} ${num(tamanho(), 2)} mm`);
    function mudarDiametro(sinal) {
      const passos = [0.5, 0.75, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 80, 100, 120];
      let i = passos.findIndex((p) => p >= tamanho() - 1e-6); if (i < 0) i = passos.length - 1;
      porDiametro(passos[Math.max(0, Math.min(passos.length - 1, i + sinal))]); mostrarTamanho();
    }
    function mostrarJanela() { status.wl.textContent = `J ${Math.round(E.wl.w)} / N ${Math.round(E.wl.l)}`; }
    const reajustar = () => requestAnimationFrame(() => { for (const p in planos) ajustarTamanho(planos[p]); desenhar(); desenhar3(); });
    function maximizar(k) {
      E.maximo = E.maximo === k ? null : k;
      if (E.maximo) area.dataset.maximo = k; else delete area.dataset.maximo;
      for (const p in planos) { if (p === E.maximo) planos[p].el.dataset.maximo = ''; else delete planos[p].el.dataset.maximo; }
      reajustar();
    }
    function alternarLayout() { const o = ['quatro', 'tres', 'axial']; E.layout = o[(o.indexOf(E.layout) + 1) % 3]; area.dataset.layout = E.layout; guardar('layout', E.layout); reajustar(); }

    // ------------------------------------------------ menu radial (mesmo gesto da Local Suite)
    function abrirMenu(menu, x, y) {
      document.body.append(menu); radial = menu;
      menu.style.left = Math.max(4, Math.min(x, innerWidth - menu.offsetWidth - 4)) + 'px'; menu.style.top = Math.max(4, Math.min(y, innerHeight - menu.offsetHeight - 4)) + 'px';
      menu.addEventListener('keydown', (e) => {
        if (e.key === ' ' || e.key === 'Enter') e.stopPropagation();
        if (!e.key.startsWith('Arrow')) return;
        // Sem parar aqui, a seta também trocaria o corte.
        e.preventDefault(); e.stopPropagation(); const bs = [...menu.querySelectorAll('button:not(:disabled)')], i = bs.indexOf(document.activeElement);
        bs[(i + bs.length + (e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 1)) % bs.length]?.focus();
      });
      menu.dataset.aberto = 'true'; (menu.querySelector('[aria-selected=true]') || menu.querySelector('button:not(:disabled)'))?.focus();
    }
    function abrirRadial(P, e) {
      fecharRadial(true); E.ativo = P.k;
      const ox = e.clientX, oy = e.clientY, zoom = (f) => () => { const [X, Y] = ponteiro(P, e); zoomEm(P, X, Y, f); }, fecha = (f) => () => { fecharRadial(); f(); };
      const acoes = { contornos: fecha(() => escolherContorno(ox, oy)), zoomIn: zoom(1.25), zoomOut: zoom(0.8), interpolate: fecha(interpolar), undo: fecha(desfazer) };
      const itens = ['brush', 'eraser', 'puxar', 'contornos', 'pan', 'window', 'zoomIn', 'zoomOut', 'interpolate', 'pencil', 'pointer', 'undo'], raio = Math.max(64, Math.round(itens.length * 7.2)), tam = 2 * raio + 44;
      // O miolo escreve o nome da ferramenta sob o ponteiro ou em foco: só com ícones ninguém adivinha.
      const miolo = h('span', { class: 'radial-centro' }), nomear = (e) => { const b = e.target.closest('button'); if (b) miolo.textContent = b.getAttribute('aria-label'); };
      const menu = h('div', { class: 'radial', role: 'group', 'aria-label': 'Ferramentas no cursor', style: `--s:${tam}px`, onpointermove: nomear, onfocusin: nomear }, miolo, itens.map((k, i) => {
        const ang = -Math.PI / 2 + i * 2 * Math.PI / itens.length;
        return h('button', { type: 'button', title: NOMES[k], 'aria-label': NOMES[k].split(' (')[0], html: svg(k), style: `--x:${(Math.cos(ang) * raio).toFixed(1)}px;--y:${(Math.sin(ang) * raio).toFixed(1)}px;--i:${i};--r:${itens.length - 1 - i}`,
          'aria-pressed': FERRAMENTAS.includes(k) ? String(E.ferramenta === k) : null, disabled: k === 'undo' && !E.desfazer.length, onclick: acoes[k] || fecha(() => escolher(k)) });
      }));
      abrirMenu(menu, ox - tam / 2, oy - tam / 2);
    }
    /* A lista do que há para ver nesta TC. Estrutura entra em edição; órgão ou guia só acende. Nos dois casos os três planos vão ao centro do volume. */
    function escolherContorno(x, y) {
      const linha = (c, escolher) => h('button', { type: 'button', role: 'option', 'aria-selected': String(c === at), title: c.nome, onclick: () => { fecharRadial(); if (parado()) escolher(c); } }, h('i', { style: `background:${c.cor}` }), h('span', {}, c.nome));
      abrirMenu(h('div', { class: 'lista-contornos', role: 'listbox', 'aria-label': 'Contornos' }, [...EST.values()].filter((e) => !e.erro).map((e) => linha(e, () => { ativar(e.id); irAoCentro(e); })),
        [...CAM.values()].filter((c) => !c.caixa || c.caixa[1] >= 0).map((c) => linha(c, () => { E.visiveis.add(c.id); lembrarCamadas(); pintarOrgaos(); irAoCentro(c); desenhar3(); }))), x, y);
    }
    /* A guardada escolhida ainda vem do servidor. Quando chega, os planos só vão a ela se a mão não fez outra coisa no caminho. */
    let esperada = null;
    function irAoCentro(c) {
      esperada = c.tipo === 'guardada' && !c.mask ? { c, onde: pos.join() } : null; if (esperada) return;
      const m = centro(c); if (m) irAoPonto(m); aviso(m ? `Planos no centro de ${c.nome}.` : `${c.nome}: nada para mostrar nesta TC.`);
    }
    function fecharRadial(imediato) {
      if (!radial) return; const m = radial; radial = null; if (m.contains(document.activeElement)) document.activeElement.blur();
      if (imediato || matchMedia('(prefers-reduced-motion: reduce)').matches) { m.remove(); return; }
      m.dataset.fechando = 'true'; setTimeout(() => m.remove(), 340);
    }
    // Depois de mudar o diâmetro, o botão direito pode ser solto fora do visor: o menu do navegador não abre por cima do desenho.
    const menuCalado = (e) => { if (direito?.moveu && e.target.tagName !== 'CANVAS' && (!direito.solto || performance.now() - direito.fim < 400)) e.preventDefault(); };
    document.addEventListener('contextmenu', menuCalado, true);
    const foraDoRadial = (e) => { if (radial && !radial.contains(e.target)) fecharRadial(); };
    document.addEventListener('pointerdown', foraDoRadial, true);

    // ------------------------------------------------ barra de ferramentas
    const botoes = {}, camposDiametro = [];
    const espessura = h('select', { 'aria-label': 'Cortes pintados de uma vez', onchange: (e) => { E.espessura = Number(e.target.value); } }, [1, 3, 5, 7, 9].map((n) => h('option', { value: n }, n === 1 ? '1 corte' : `${n} cortes`)));
    const seletorAlcance = h('select', { 'aria-label': 'Até onde os cortes vizinhos acompanham', onchange: (e) => { E.alcance = e.target.value; guardar('alcance', E.alcance); } },
      [['raio', 'Igual ao círculo'], ['5', 'Até 5 mm'], ['10', 'Até 10 mm'], ['20', 'Até 20 mm'], ['0', 'Só este corte']].map(([v, t]) => h('option', { value: v }, t)));
    seletorAlcance.value = E.alcance; if (seletorAlcance.selectedIndex < 0) seletorAlcance.value = E.alcance = 'raio';
    const linhaAlcance = h('div', { class: 'par', hidden: true }, 'Cortes vizinhos', seletorAlcance);
    function escolher(k) {
      E.ferramenta = k; mostrarFerramenta();
      for (const p in PL) planos[p].canvas.style.cursor = (k === 'brush' || k === 'eraser' || k === 'puxar') ? 'none' : k === 'pan' ? 'grab' : 'crosshair';
      if (k !== 'ruler') E.regua = null;
      linhaAlcance.hidden = !puxando(); espessura.hidden = puxando(); mostrarDiametro();
      if (puxando()) aviso('Deformar em 3D: aperte perto da borda e arraste. A força fica no centro do círculo, e os cortes vizinhos acompanham.');
      desenhar();
    }
    function campoDiametro(largo) {
      const c = h('input', { type: 'number', min: 0.5, max: 120, step: 0.5, value: tamanho(), title: 'Diâmetro do pincel em mm · segure o botão direito e arraste · , e . · [ ]', 'aria-label': 'Diâmetro do pincel em mm', class: largo ? 'curto' : null, onchange: (e) => porDiametro(e.target.value) });
      camposDiametro.push(c); return c;
    }
    function montarFerramentas() {
      const grupos = [['pointer', 'pencil', 'brush', 'eraser', 'puxar', 'ruler'], ['pan', 'window', 'zoomIn', 'zoomOut', 'fit'], ['interpolate', 'undo', 'redo']];
      const plano = () => planos[emUso()];
      const acoes = { zoomIn: () => { const P = plano(); zoomEm(P, P.cw / 2, P.ch / 2, 1.25); }, zoomOut: () => { const P = plano(); zoomEm(P, P.cw / 2, P.ch / 2, 0.8); },
        fit: enquadrar, interpolate: interpolar, undo: desfazer, redo: refazer };
      const legenda = ({ currentTarget: b }) => { const r = b.getBoundingClientRect(); b.lastChild.style.top = (r.top + r.bottom) / 2 + 'px'; };
      grupos.forEach((g, gi) => {
        if (gi) ferramentas.append(h('div', { class: 'separador' }));
        for (const k of g) {
          const b = h('button', { class: 'ferramenta', type: 'button', 'aria-label': NOMES[k], html: svg(k) + `<span class="dica">${NOMES[k]}</span>`, onpointerenter: legenda, onclick: () => (acoes[k] ? acoes[k]() : escolher(k)) });
          if (!acoes[k]) b.setAttribute('aria-pressed', 'false');
          botoes[k] = b; ferramentas.append(b);
        }
        if (gi === 0) ferramentas.append(h('label', { class: 'diametro' }, campoDiametro(), 'mm'));
      });
    }

    // ------------------------------------------------ painel lateral
    const mlPorVoxel = () => sp[0] * sp[1] * sp[2] / 1000;
    const camada = (id) => id.startsWith('editavel:') ? EST.get(id.slice(9)) : CAM.get(id);
    function olho(ativo, aoMudar, nome) {
      const b = h('button', { class: 'olho', type: 'button', 'aria-pressed': String(ativo), html: svg(ativo ? 'olho' : 'olhoFechado', 16), title: 'Mostrar ou ocultar' + (nome ? ' ' + nome : ''), 'aria-label': 'Mostrar ou ocultar' + (nome ? ' ' + nome : '') });
      b.addEventListener('click', (ev) => { ev.stopPropagation(); const v = b.getAttribute('aria-pressed') !== 'true'; b.setAttribute('aria-pressed', String(v)); b.innerHTML = svg(v ? 'olho' : 'olhoFechado', 16); aoMudar(v); desenhar(); desenhar3(); });
      return b;
    }
    function cadeado(id, nome) {
      const b = h('button', { class: 'olho cadeado', type: 'button', title: `Travar ${nome}: o pincel e o lápis não entram nela`, 'aria-label': `Travar ${nome}` });
      const pintar = () => { const v = travado(id); b.setAttribute('aria-pressed', String(v)); b.innerHTML = svg(v ? 'cadeado' : 'aberto', 15); };
      b.addEventListener('click', (ev) => { ev.stopPropagation(); travar(id, !travado(id)); pintar(); lembrarCamadas(); pintarTravas(); });
      pintar(); b.pintar = pintar; return b;
    }
    /* As estruturas guardadas na TC chegam quando alguém as usa: lidas todas de uma vez, a TC demoraria a abrir. */
    function buscarGuardadas() {
      for (const c of CAM.values()) if (c.tipo === 'guardada' && !c.mask && !c.pedida && (E.visiveis.has(c.id) || E.travados.has(c.id) || E.dentro === c.id)) {
        c.pedida = true;
        pedir(rota('guardada', at.id) + '&camada=' + encodeURIComponent(c.id)).then((r) => r.arrayBuffer()).then((b) => { c.mask = new Uint8Array(b); c.cache.clear(); desenhar(); desenhar3(); if (esperada?.c === c && esperada.onde === pos.join()) irAoCentro(c); })
          .catch((erro) => { if (erro.name === 'AbortError') return; E.visiveis.delete(c.id); E.travados.delete(c.id); c.pedida = false; if (E.dentro === c.id) E.dentro = ''; pintarOrgaos(); pintarTravas(); pintarSeletores(); aviso(`${c.nome}: ${erro.message}`, 'erro'); });
      }
    }
    const lembrarCamadas = () => {
      buscarGuardadas();
      // Nem toda TC tem os mesmos órgãos: a escolha feita para os que esta não tem continua guardada.
      const g = guardado('camadas.' + pid, {});
      guardar('camadas.' + pid, { visiveis: [...E.visiveis, ...(g.visiveis || []).filter((id) => !CAM.has(id))], travados: [...E.travados], nomes: [...new Set([...(g.nomes || []), ...CAM.keys()])] });
      if (at) guardar(`travas.${pid}.${at.id}`, { travadas: [...travasDe(at)], vistas: [...EST.keys()] });
    };
    function bloco(chave, tituloBloco, aberto, ...corpo) {
      const d = h('details', { class: 'bloco', open: guardado('bloco.' + chave, aberto) }, h('summary', {}, tituloBloco), corpo);
      d.addEventListener('toggle', () => guardar('bloco.' + chave, d.open)); return d;
    }
    const lista = h('div', { class: 'estruturas' }), quadroCorte = h('div', {}), quadroPassos = h('div', {}), quadroTravas = h('div', { class: 'travas' }), quadroFicha = h('div', {}), ajudaEst = h('p', { class: 'aviso-ia' }), faixaSug = h('div', { class: 'faixa-sugestao', role: 'group', 'aria-label': 'Sugestão nova do código', hidden: true });
    const salvoEm = h('span', { class: 'salvo' }), campoObs = h('textarea', { placeholder: 'Observações desta estrutura (opcional)', 'aria-label': 'Observações desta estrutura' });
    campoObs.addEventListener('input', () => { if (at) { at.observacoes = campoObs.value; mudou(at); } });
    function pintarSalvo() {
      salvoEm.textContent = at.sujo ? 'Mudanças não salvas' : at.salvo ? 'Salvo às ' + at.salvo : ESTADOS[at.estado] || ''; salvoEm.classList.toggle('pendente', !!at.sujo);
    }
    function pintarEstruturas() {
      const trava = (e) => { const b = cadeado('editavel:' + e.id, e.nome); if (e === at) { b.disabled = true; b.style.visibility = 'hidden'; } return b; };
      lista.replaceChildren(...[...EST.values()].map((e) => h('div', { class: 'linha-estrutura' + (e === at ? ' ativa' : ''), style: `--cor:${e.cor}` },
        h('button', { class: 'escolher', type: 'button', disabled: e.erro ? true : null, title: e.erro || (e === at ? 'Em edição' : `Editar ${e.nome}`), 'aria-pressed': String(e === at), onclick: () => ativar(e.id) },
          h('span', { class: 'cor', style: `background:${e.cor}` }), h('span', { class: 'nome' }, e.nome), e.sug ? h('span', { class: 'marca-sugestao', title: 'Sugestão nova do código, ' + acordoDe(e.sug) }, 'nova') : null,
          h('span', { class: 'info' }, e.n ? emMl(e.n * mlPorVoxel()) : ''), h('span', { class: 'estado-ponto estado-' + (e.sujo ? 'em_edicao' : e.estado), title: (e.sujo ? 'Com mudanças não salvas' : ESTADOS[e.estado] || e.estado) })),
        trava(e), olho(e.visivel, (v) => { e.visivel = v; }, e.nome))));
      if (at) {
        pintarSalvo(); ajudaEst.textContent = at.ajuda || ''; ajudaEst.hidden = !at.ajuda;
      }
      if (botoes.undo) { botoes.undo.disabled = !E.desfazer.length; botoes.redo.disabled = !E.refazer.length; }
    }
    let corteMostrado = null;
    function pintarCorte(forcar) {
      const z = pos[2] + meta.caixa[2][0], chaveC = `${at.id}|${z}`; if (chaveC === corteMostrado && !forcar) return;
      corteMostrado = chaveC;
      const texto = h('textarea', { placeholder: `Comentário do corte ${z + 1}: o que decide o limite aqui`, 'aria-label': `Comentário do corte ${z + 1}`, oninput: (e) => {
        const v = e.target.value.trim(); if (v) at.comentarios[z] = v; else delete at.comentarios[z]; mudou(at); } });
      texto.value = at.comentarios[z] || '';
      const outros = Object.keys(at.comentarios).map(Number).sort((a, b) => b - a);
      quadroCorte.replaceChildren(...limpos(
        h('div', { class: 'linha-botoes' }, h('button', { class: 'botao mini-b', type: 'button', title: 'Traz para este corte o contorno do corte de cima. Para levar o deste ao vizinho: Ctrl+↑ ou Ctrl+↓', html: svg('acima', 14) + 'Copiar do de cima', onclick: () => copiarCorte(1) }),
          h('button', { class: 'botao mini-b', type: 'button', title: 'Traz para este corte o contorno do corte de baixo. Para levar o deste ao vizinho: Ctrl+↑ ou Ctrl+↓', html: svg('abaixo', 14) + 'Copiar do de baixo', onclick: () => copiarCorte(-1) }),
          h('button', { class: 'botao mini-b', type: 'button', html: svg('limpar', 14) + 'Limpar o corte', onclick: () => doCorte(null, 'corte limpo', 'limpar_corte') })),
        texto, outros.length ? h('div', { class: 'comentados' }, 'Comentados: ', outros.map((c) => h('button', { type: 'button', title: at.comentarios[c], onclick: () => irPara(2, c - meta.caixa[2][0]) }, String(c + 1)))) : null));
    }
    /* O que o pincel não invade. Com muita coisa travada (as costelas, por exemplo) a lista vem por grupo. */
    function pintarTravas() {
      const ids = asTravas();
      const soltar = (l) => { for (const id of l) travar(id, false); lembrarCamadas(); pintarTravas(); pintarOrgaos(); pintarEstruturas(); };
      const chip = (l, nome, dica) => h('button', { type: 'button', class: 'trava', title: dica, onclick: () => soltar(l) }, nome, ' ×');
      const grupos = new Map(); for (const id of ids) { const g = camada(id).grupo || 'Estruturas do projeto'; if (!grupos.has(g)) grupos.set(g, []); grupos.get(g).push(id); }
      const porGrupo = ids.length > 10;
      quadroTravas.replaceChildren(...limpos(h('span', { class: 'rot' }, 'Não entra em'),
        !ids.length ? h('span', { class: 'nota' }, at && vizinhasDe(at).length ? 'nada travado; pintar tira o voxel da estrutura vizinha, e o cadeado dela impede' : 'nada travado; use o cadeado na lista de órgãos')
          : [...grupos].flatMap(([g, l]) => porGrupo && l.length > 2 ? [chip(l, `${g}: ${l.length}`, 'Destravar todos: ' + l.map((id) => camada(id).nome).join(', '))] : l.map((id) => chip([id], camada(id).nome, 'Destravar')))));
    }
    /* Onde o pincel pode agir e as outras estruturas que uma operação aceita: as editáveis, os órgãos e as guias. */
    function opcoesDeCamada(semEsta) {
      const grupos = new Map([['Estruturas do projeto', [...EST.values()].filter((e) => !e.erro && !(semEsta && e === at)).map((e) => ['editavel:' + e.id, e.nome])]]);
      for (const c of CAM.values()) { if (!grupos.has(c.grupo)) grupos.set(c.grupo, []); grupos.get(c.grupo).push([c.id, c.nome]); }
      return [...grupos].filter(([, l]) => l.length).map(([g, l]) => h('optgroup', { label: g }, l.map(([v, t]) => h('option', { value: v }, t))));
    }
    let seletorDentro, seletorOutra;
    function pintarSeletores() {
      seletorDentro.replaceChildren(h('option', { value: '' }, 'Qualquer lugar'), ...opcoesDeCamada(true)); seletorDentro.value = E.dentro; if (seletorDentro.selectedIndex < 0) { E.dentro = ''; seletorDentro.value = ''; }
      const antes = seletorOutra.value; seletorOutra.replaceChildren(...opcoesDeCamada(true)); if (antes) seletorOutra.value = antes; if (seletorOutra.selectedIndex < 0) seletorOutra.selectedIndex = 0;
    }
    const passosDe = (e) => e.passos.concat(E.desfazer.flatMap((a) => a.est === e.id ? [a.passo] : a.outras.filter((o) => o.est === e.id).map((o) => cedido(a, o))));
    const nomeDe = (id) => camada(id)?.nome || String(id || '').split(':').pop();
    function textoDoPasso(p) {
      if (p.op === 'operacao') {
        const m = p.margem_mm, mm = m == null || m === 0 ? '' : typeof m === 'number' ? ` com ${num(m)} mm` : ` com ${LADOS.filter(([k]) => m[k]).map(([k, t]) => `${t.toLowerCase()} ${num(m[k])}`).join(', ')} mm`;
        return `${(OPERACOES.find((o) => o[0] === p.operacao) || [])[1] || p.operacao}${p.estrutura ? ' ' + nomeDe(p.estrutura) : ''}${mm}${p.cortes ? `, cortes ${p.cortes[0] + 1} a ${p.cortes[1] + 1}` : ''}${p.fora_de?.length ? ', fora do que está travado' : ''}`;
      }
      return p.op;
    }
    function pintarPassos() {
      if (!at) return;
      const todos = passosDe(at), ops = todos.filter((p) => p.op === 'operacao'), doCodigo = todos.filter((p) => p.op === 'sugestao').length, mao = todos.length - ops.length - doCodigo;
      quadroPassos.replaceChildren(...limpos(
        ops.length ? h('ol', { class: 'passos' }, ops.map((p) => h('li', {}, textoDoPasso(p)))) : null,
        h('p', { class: 'nota' }, ops.length ? `${quantos(ops.length, 'operação', 'operações')} e ${quantos(mao, 'traço', 'traços')} à mão neste desenho. Tudo vai para o código ao salvar.` : mao ? `${quantos(mao, 'traço', 'traços')} à mão neste desenho. Tudo vai para o código ao salvar.` : 'Some, retire ou recorte com outra estrutura e margem. Cada operação fica no código do desenho e pode ser repetida nas outras TCs.'),
        doCodigo ? h('p', { class: 'nota' }, `${quantos(doCodigo, 'parte veio', 'partes vieram')} da sugestão do código. A ficha do desenho guarda quais.`) : null,
        ops.length ? h('button', { class: 'botao mini-b', type: 'button', onclick: () => repetir(ops) }, 'Repetir nas TCs ainda sem desenho') : null));
    }
    async function repetir(ops) {
      if (!await perguntar(`Repetir ${quantos(ops.length, 'operação', 'operações')} de «${at.nome}» nas outras TCs do projeto que ainda não têm desenho desta estrutura? O resultado entra como rascunho automático, para você revisar.`, 'Repetir')) return;
      await ocupar('Repetindo nas outras TCs…', async () => {
        for (const e of EST.values()) if (e.sujo) await enviar('rascunho', e);
        const passos = ops.map(({ op, incluidos, retirados, minuto, ...p }) => p), r = { feitos: [], pulados: [] }, outros = meta.casos.filter((c) => c !== cid);
        for (let i = 0; i < outros.length; i += 3) {
          aviso(`Repetindo nas outras TCs: ${i} de ${outros.length}…`);
          const parte = await (await pedir(`api/projeto/${encodeURIComponent(pid)}/receita`, { method: 'POST', body: JSON.stringify({ estrutura: at.id, origem: cid, do_zero: at.do_zero, casos: outros.slice(i, i + 3), passos }) })).json();
          r.feitos.push(...parte.feitos); r.pulados.push(...parte.pulados);
        }
        const motivos = new Map(); for (const p of r.pulados) motivos.set(p.motivo.replace(/\.$/, ''), (motivos.get(p.motivo.replace(/\.$/, '')) || 0) + 1);
        const porque = [...motivos].map(([t, n]) => motivos.size > 1 ? `${n}: ${t}` : t).join('; ');
        aviso(`Rascunho pronto em ${quantos(r.feitos.length, 'TC', 'TCs')}${motivos.size ? `; ${quantos(r.pulados.length, 'ficou como estava', 'ficaram como estavam')} (${porque})` : ''}.`, 'ok');
      });
    }
    const quadroOrgaos = h('div', {}); let busca = '';
    function pintarOrgaos() {
      const grupos = new Map(); for (const c of CAM.values()) { if (busca && !semAcento(c.nome).includes(semAcento(busca))) continue; if (!grupos.has(c.grupo)) grupos.set(c.grupo, []); grupos.get(c.grupo).push(c); }
      quadroOrgaos.replaceChildren(...[...grupos].map(([g, l]) => {
        const acesos = l.filter((c) => E.visiveis.has(c.id)).length;
        const d = h('details', { class: 'grupo', open: !!busca || guardado('grupo.' + g, g !== 'Ossos' && g !== 'Músculos') },
          h('summary', {}, h('span', { class: 'nome' }, g), h('span', { class: 'info' }, `${acesos} de ${l.length}`), olho(acesos > 0, (v) => { for (const c of l) v ? E.visiveis.add(c.id) : E.visiveis.delete(c.id); lembrarCamadas(); pintarOrgaos(); }, g)),
          l.map((c) => h('div', { class: 'camada', title: c.fonte }, h('span', { class: 'cor', style: `background:${c.cor}` }), h('span', { class: 'nome' }, c.nome), c.ml ? h('span', { class: 'info' }, num(c.ml, c.ml < 10 ? 1 : 0)) : null,
            cadeado(c.id, c.nome), olho(E.visiveis.has(c.id), (v) => { v ? E.visiveis.add(c.id) : E.visiveis.delete(c.id); lembrarCamadas(); }, c.nome))));
        d.addEventListener('toggle', () => { if (!busca) guardar('grupo.' + g, d.open); }); return d;
      }));
      if (!grupos.size) quadroOrgaos.append(h('p', { class: 'nota' }, busca ? 'Nenhum órgão com esse nome.' : 'Este caso não traz órgãos segmentados.'));
    }
    const semAcento = (t) => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    const daTC = (e) => (e.partida.arquivo || '').startsWith('guardada/');
    function pintarFicha() {
      const a = at.autoria || {}, i = meta.item || {}, partida = { vazio: 'do zero', rascunho_ia: 'rascunho automático', revisao_anterior: 'revisão anterior' }[at.partida.tipo] || at.partida.tipo;
      quadroFicha.replaceChildren(h('dl', {}, limpos(
        [h('dt', {}, 'TC'), h('dd', {}, meta.original)], [h('dt', {}, 'Paciente'), h('dd', {}, [{ m: 'homem', f: 'mulher' }[i.sexo], i.idade ? Math.round(i.idade) + ' anos' : null].filter(Boolean).join(', ') || 'não informado')],
        i.exame ? [h('dt', {}, 'Exame'), h('dd', {}, i.exame)] : null, i.nota ? [h('dt', {}, 'Nota'), h('dd', {}, i.nota)] : null,
        [h('dt', {}, 'Grade'), h('dd', {}, sp.map((s) => num(s, 2)).join(' × ') + ' mm')],
        [h('dt', {}, 'Acervo'), h('dd', {}, `${meta.acervo} · ${meta.licenca_acervo}`)], [h('dt', {}, 'Partida'), h('dd', {}, daTC(at) ? 'guardada nesta TC' : partida)],
        a.desenho ? [h('dt', {}, 'Desenho'), h('dd', {}, a.desenho)] : null,
        [h('dt', {}, 'Revisão'), h('dd', {}, at.revisao_anterior ? `${(ESTADOS[at.revisao_anterior.status] || at.revisao_anterior.status).toLowerCase()} por ${at.revisao_anterior.revisor}` : `pendente · ${meta.revisor}`)],
        [h('dt', {}, 'Tempo ativo'), h('dd', {}, num(minutos(at)) + ' min')])));
    }
    function montarLateral() {
      seletorDentro = h('select', { class: 'largo', 'aria-label': 'Pintar só dentro de', onchange: (e) => { E.dentro = e.target.value; buscarGuardadas(); } });
      const faixa = h('select', { class: 'largo', 'aria-label': 'Pintar só nesta densidade', onchange: (e) => { E.faixa = e.target.value; sua.hidden = E.faixa !== 'sua'; } }, FAIXAS_HU.map(([v, t]) => h('option', { value: v }, t)));
      const campoHU = (k) => h('input', { type: 'number', class: 'curto', value: E.hu[k], 'aria-label': k ? 'HU máximo' : 'HU mínimo', onchange: (e) => { E.hu[k] = Number(e.target.value) || 0; } });
      const sua = h('div', { class: 'par', hidden: true }, campoHU(0), 'a', campoHU(1), 'HU');
      // operação
      const op = h('select', { class: 'largo', 'aria-label': 'Operação', onchange: () => ajustarOp() }, OPERACOES.map(([v, t]) => h('option', { value: v }, t)));
      seletorOutra = h('select', { class: 'largo', 'aria-label': 'Com qual estrutura' });
      const mm = h('input', { type: 'number', class: 'curto', value: 0, step: 0.5, min: -100, max: 100, 'aria-label': 'Margem em mm' }), porLado = h('input', { type: 'checkbox', onchange: () => ajustarOp() });
      const respeita = h('input', { type: 'checkbox', checked: true }), linhaRespeita = h('label', { class: 'alternar', title: 'O que a operação acrescenta para na borda do que está com o cadeado fechado' }, respeita, 'Não entrar no que está travado');
      const lados = h('div', { class: 'lados', hidden: true }, LADOS.map(([k, t]) => h('label', {}, t, h('input', { type: 'number', value: 0, step: 0.5, min: -100, max: 100, 'data-lado': k }))));
      const deCorte = h('input', { type: 'number', class: 'curto', placeholder: 'de', 'aria-label': 'Do corte' }), ateCorte = h('input', { type: 'number', class: 'curto', placeholder: 'até', 'aria-label': 'Até o corte' });
      const rotMm = h('span', {}, 'Margem'), linhaOutra = h('div', {}, seletorOutra), linhaMm = h('div', { class: 'par' }, rotMm, mm, 'mm', h('label', { class: 'alternar' }, porLado, 'por lado')), linhaCortes = h('div', { class: 'par' }, 'Só nos cortes', deCorte, 'a', ateCorte);
      const ajustarOp = () => {
        const o = op.value; linhaOutra.hidden = !['somar', 'retirar', 'recortar'].includes(o); linhaMm.hidden = o === 'maior_peca'; linhaRespeita.hidden = !['somar', 'margem', 'alisar'].includes(o); porLado.parentElement.hidden = o === 'alisar'; rotMm.textContent = o === 'alisar' ? 'Raio' : 'Margem';
        const l = porLado.checked && o !== 'alisar' && o !== 'maior_peca'; lados.hidden = !l; mm.hidden = l;
      };
      const aplicarOp = () => {
        const passo = { operacao: op.value }, z = [deCorte.value, ateCorte.value];
        if (!linhaOutra.hidden) { if (!seletorOutra.value) return aviso('Escolha a outra estrutura.', 'erro'); passo.estrutura = seletorOutra.value; }
        if (op.value !== 'maior_peca') passo.margem_mm = lados.hidden ? Number(mm.value) || 0 : Object.fromEntries([...lados.querySelectorAll('input')].map((c) => [c.dataset.lado, Number(c.value) || 0]));
        if (z[0] !== '' || z[1] !== '') passo.cortes = [z[0] === '' ? meta.caixa[2][0] : Number(z[0]) - 1, z[1] === '' ? meta.caixa[2][1] - 1 : Number(z[1]) - 1];
        // A própria estrutura da operação não barra a operação. A vizinha só cede ao pincel: margem que engole a divisa de uma cadeia não é desenho.
        const fora = [...new Set([...asTravas(), ...vizinhasDe(at).filter((o) => o.n).map((o) => 'editavel:' + o.id)])].filter((id) => id !== passo.estrutura);
        if (!linhaRespeita.hidden && respeita.checked && fora.length) passo.fora_de = fora;
        operar(passo, textoDoPasso({ op: 'operacao', ...passo }));
      };
      const opac = h('input', { type: 'range', min: 0.1, max: 1, step: 0.05, value: E.opacGuias, 'aria-label': 'Opacidade dos órgãos', oninput: (e) => { E.opacGuias = Number(e.target.value); desenhar(); desenhar3(); } });
      const regular = (nome, chave, min, max, passo) => h('label', { class: 'regular' }, nome, h('input', { type: 'range', min, max, step: passo, value: E[chave], 'aria-label': nome,
        oninput: (e) => { E[chave] = Number(e.target.value); guardar(chave, E[chave]); desenhar(); desenhar3(); } }));
      lateral.replaceChildren(
        h('div', { class: 'bloco fixo' }, h('h4', {}, 'Estruturas', h('span', { class: 'direita' }, salvoEm)), lista, ajudaEst, faixaSug,
          h('div', { class: 'contorno' }, regular('Espessura da linha', 'linha', 0.5, 6, 0.25), regular('Preenchimento', 'preenche', 0, 1, 0.05)),
          h('div', { class: 'salvar' },
            h('button', { class: 'botao', type: 'button', title: 'Ctrl+S. A Forja também salva sozinha enquanto você trabalha.', onclick: () => salvar('rascunho') }, 'Salvar rascunho'),
            h('button', { class: 'botao verde', type: 'button', onclick: () => salvar('revisado') }, 'Revisado'),
            h('button', { class: 'botao', type: 'button', onclick: () => salvar('duvida') }, 'Dúvida'),
            h('button', { class: 'botao', type: 'button', onclick: () => salvar('descartado') }, 'Descartar'),
            meta.reparte?.length ? h('button', { class: 'botao verde largo', type: 'button', title: 'Grava como revisadas todas as estruturas que repartem este volume', onclick: revisarTodas }, 'Revisadas: todas as cadeias') : null)),
        bloco('pincel', 'Pincel', true,
          h('div', { class: 'par' }, 'Diâmetro', campoDiametro(true), 'mm', espessura), linhaAlcance, h('span', { class: 'rot' }, 'Pinta e retira só dentro de'), seletorDentro, h('span', { class: 'rot' }, 'Só nesta densidade'), faixa, sua, quadroTravas),
        bloco('corte', 'Corte atual', true, quadroCorte),
        bloco('operacao', 'Operações e código', true, op, linhaOutra, linhaMm, lados, linhaCortes, linhaRespeita, h('button', { class: 'botao primario largo', type: 'button', onclick: aplicarOp }, 'Aplicar'), quadroPassos),
        bloco('orgaos', 'Órgãos e guias', true, h('div', { class: 'par' }, h('input', { type: 'search', class: 'largo', placeholder: 'Procurar órgão', 'aria-label': 'Procurar órgão', oninput: (e) => { busca = e.target.value.trim(); pintarOrgaos(); } }), opac), quadroOrgaos),
        bloco('estudo', 'Estudo dos voxels', true, h('div', { class: 'linha-botoes' },
          h('button', { class: 'botao mini-b', type: 'button', onclick: () => ocupar('Medindo…', async () => { const r = await (await pedir(rota('estudo', at.id), { method: 'POST', body: at.mask })).json(); aviso(''); abrirEstudo(r, at.cor, at.nome, meta.original); }) }, 'Medir este desenho'),
          h('button', { class: 'botao mini-b', type: 'button', onclick: () => ocupar('Lendo os casos revisados…', async () => { const r = await (await pedir(`api/projeto/${encodeURIComponent(pid)}/estudo/${encodeURIComponent(at.id)}`)).json(); aviso(''); abrirEstudoDoProjeto(r, at.cor); }) }, 'Medidas do projeto'))),
        bloco('arquivos', 'Arquivos', true, h('p', { class: 'nota' }, 'Cada estrutura é gravada em NIfTI, na grade da TC, com o código do desenho em JSON ao lado.'),
          h('button', { class: 'botao mini-b', type: 'button', onclick: baixarPacote }, 'Baixar NIfTI e códigos (.zip)')),
        bloco('visual', 'Visualização', false,
          h('label', { class: 'alternar' }, h('input', { type: 'checkbox', checked: true, onchange: (e) => { E.suave = e.target.checked; desenhar(); } }), 'Contorno suave e imagem interpolada'),
          h('label', { class: 'alternar' }, h('input', { type: 'checkbox', checked: true, onchange: (e) => { E.cruz = e.target.checked; desenhar(); } }), 'Linhas de referência dos planos'),
          h('label', { class: 'alternar' }, h('input', { type: 'checkbox', checked: E.ossos3, onchange: (e) => { E.ossos3 = e.target.checked; guardar('ossos3', E.ossos3); desenhar3(); } }), 'Ossos de referência no 3D'),
          h('div', { class: 'janelas', style: 'margin-top:8px' }, JANELAS.map(([n, w, l]) => h('button', { type: 'button', onclick: () => porJanela(w, l) }, n)))),
        bloco('ficha', 'Ficha', false, h('div', { class: 'ficha' }, quadroFicha), campoObs),
        h('div', { class: 'bloco aviso-ia' }, h('p', {}, 'Rascunho automático é sujeito a revisão médica. «Revisado» registra a sua decisão.'),
          h('p', {}, 'Teclas: B pincel (com Ctrl segurado, borracha), E borracha, X alterna os dois, P lápis (Alt retira), D deforma o contorno em 3D (Esc cancela o arrasto), V navega, R mede, S próxima estrutura, I interpola, M layout, 1 a 5 janelas. L centraliza os três planos no ponto do mouse. Diâmetro: , e . mudam meio milímetro, [ ] mudam mais. Ctrl+↑ e Ctrl+↓ copiam o contorno para o corte vizinho e perguntam antes se ele já tem contorno. Ctrl+Z desfaz, Ctrl+Y refaz, Ctrl+S salva. Roda muda o corte (Shift ×5); Ctrl+roda amplia no ponto do mouse. Segure o botão direito e arraste para os lados para mudar o diâmetro do pincel; um clique direito abre as ferramentas e a lista de contornos.')));
      ajustarOp(); pintarTravas(); pintarSeletores(); pintarOrgaos();
    }
    function porJanela(w, l) { E.wl = { w, l }; mostrarJanela(); desenhar(); }
    const baixarPacote = () => ocupar('Preparando o pacote…', async () => {
      for (const e of EST.values()) if (e.sujo) await enviar('rascunho', e);
      const b = await (await pedir(rota('pacote'))).blob(), a = h('a', { href: URL.createObjectURL(b), download: `${pid}_${meta.original}.zip` });
      document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 8000); aviso('Pacote baixado.', 'ok');
    });

    // ------------------------------------------------ estrutura em edição e salvamento
    function garantir(e) { if (!e.mask) e.mask = new Uint8Array(vol.length); }
    function ativar(id) {
      const e = EST.get(id); if (!e || e.erro || E.ocupado && at || traço) return;
      garantir(e); at = e; e.visivel = true; esperada = null; if (E.dentro === 'editavel:' + id) E.dentro = '';
      E.diametro = Math.max(0.5, Math.min(60, Number(guardado(`diametro.${pid}.${id}`, e.pincel_mm)) || 5)); mostrarDiametro();
      campoObs.value = e.observacoes || ''; pintarEstruturas(); pintarTravas(); pintarSeletores(); pintarPassos(); pintarCorte(true); pintarFicha(); pintarSugestao();
      titulo.replaceChildren(...limpos(h('b', {}, meta.original), h('span', {}, `· ${meta.nome_projeto} · ${e.nome}`), meta.sala_limpa ? h('span', { class: 'chip ok' }, 'Sala limpa') : null));
      opcoes.aoTrocarEstrutura?.(id); desenhar(); desenhar3();
    }
    /* A ficha leva a TC, a gravação e a partida que esta tela conhece. Só outra TC no lugar desta, ou a mesma estrutura gravada em outra janela, recusam. */
    async function enviar(st, e, porCima, vazia) {
      terminar(); const enviada = e.versao;
      const ficha = encodeURIComponent(JSON.stringify({ sha256_tc: meta.sha256_tc, gravada: e.gravada, partida: e.partida, ...(porCima ? { por_cima: true } : {}), minutos: Math.round(minutos(e) * 10) / 10, observacoes: e.observacoes || '' }));
      garantir(e);
      const r = await pedir(rota('salvar', e.id) + '&status=' + st + (vazia ? '&vazia=1' : ''), { method: 'POST', body: new Blob([e.mask.slice(), JSON.stringify({ passos: passosDe(e), comentarios: e.comentarios })]), headers: { 'X-Forge-Ficha': ficha } });
      const j = await r.json(); e.gravada = j.gravada; if (j.partida) e.partida = j.partida;
      e.sujo = e.versao !== enviada; e.estado = st === 'rascunho' ? 'em_edicao' : st; e.salvo = new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
      E.sujoDesde = [...EST.values()].some((x) => x.sujo) ? performance.now() : 0;
      if (st !== 'rascunho') e.revisao_anterior = { status: st, revisor: meta.revisor };
      pintarEstruturas(); if (j.anatomia) setTimeout(() => aviso(j.anatomia, 'erro'), 1500); return j;
    }
    const salvar = async (st, e = at) => {
      if (st === 'descartado' && !await perguntar(`Descartar «${e.nome}» neste caso? Ela sai do treino.`, 'Descartar')) return;
      // Um clique em 'Revisado' na estrutura errada ensinaria à rede que ela não existe nesta TC.
      const vazia = st === 'revisado' && !e.n;
      if (vazia && !await perguntar(`«${e.nome}» está vazia nesta TC. Gravar como revisada, dizendo que ela não existe aqui?`, 'Gravar como revisada')) return;
      return ocupar('Salvando…', async () => {
        for (const o of vizinhasDe(e)) if (o.sujo) await enviar('rascunho', o);
        const j = await enviar(st, e, false, vazia).catch(async (erro) => {
          if (!erro.dados?.gravada) throw erro;
          if (!await perguntar(`«${e.nome}» foi gravada em outra janela depois de aberta nesta. Gravar este desenho por cima? O da outra janela fica guardado no histórico do caso.`, 'Gravar este')) throw new Error(`«${e.nome}» não foi salva: vale o desenho da outra janela.`);
          e.gravada = erro.dados.gravada; return enviar(st, e, true, vazia);
        });
        aviso(e.sujo ? 'Versão enviada salva. Há novas alterações.' : st === 'rascunho' ? `Rascunho de ${e.nome} salvo, com o código.` : `${e.nome}: ${ESTADOS[st].toLowerCase()}, ${num(j.volume_ml)} mL. NIfTI e código gravados.`, 'ok');
        pintarFicha();
      });
    };
    /* As cadeias valem juntas: a divisa de uma é a da vizinha. */
    async function revisarTodas() {
      const todas = meta.reparte.map((id) => EST.get(id)).filter((e) => e && !e.erro), vazias = todas.filter((e) => !e.n);
      if (vazias.length && !await perguntar(`Vazias nesta TC: ${vazias.map((e) => e.nome).join(', ')}. Gravar também como revisadas, dizendo que não existem aqui?`, 'Gravar todas')) return;
      return ocupar('Salvando…', async () => {
        for (const e of todas) await enviar('revisado', e, false, !e.n);
        aviso(`${quantos(todas.length, 'estrutura revisada', 'estruturas revisadas')}. NIfTI e código gravados.`, 'ok'); pintarFicha();
      });
    }
    /* Salva sozinha o que mudou: quando a mão para, ou a cada minuto de trabalho seguido. O pincel continua livre enquanto ela grava. */
    function salvarSozinha(ja) {
      const agora = performance.now();
      if (E.fechado || E.ocupado || E.salvando || traço || !E.sujoDesde || !ja && agora - E.ultimaMudanca < 20000 && agora - E.sujoDesde < 60000) return;
      const e = [...EST.values()].find((x) => x.sujo); if (!e) return;
      E.salvando = enviar('rascunho', e).then(() => aviso(`Rascunho de ${e.nome} salvo sozinho às ${e.salvo}.`), (erro) => {
        if (erro.name !== 'AbortError') { aviso('Não consegui salvar sozinha: ' + erro.message, 'erro'); E.sujoDesde = E.ultimaMudanca = performance.now(); }
      }).finally(() => { E.salvando = null; });
    }
    const relogio = setInterval(salvarSozinha, 5000);
    const escondeu = () => { if (document.hidden) salvarSozinha(true); };
    document.addEventListener('visibilitychange', escondeu);
    /* Antes de sair desta TC. Devolve o motivo quando não consegue. */
    async function salvarTudo() {
      await E.salvando;
      for (let espera = 0; E.ocupado; espera++) { if (espera > 150) return 'há uma operação em andamento'; await new Promise((ok) => setTimeout(ok, 100)); }
      const sujas = [...EST.values()].filter((e) => e.sujo); if (!sujas.length) return '';
      E.ocupado = true; raiz.classList.add('ocupada'); aviso('Salvando antes de sair…');
      try { for (const e of sujas) await enviar('rascunho', e); return ''; } catch (erro) { aviso(erro.message, 'erro'); return erro.message; } finally { E.ocupado = false; raiz.classList.remove('ocupada'); }
    }

    // ------------------------------------------------ teclado
    function tecla(e) {
      if (E.fechado || !at || document.querySelector('dialog[open]')) return;
      const alvo = e.target, k = e.key.toLowerCase(), combina = e.ctrlKey || e.metaKey || e.altKey;
      // Depois de mexer num número ou numa lista o foco fica neles; só quem está escrevendo recebe o L.
      if (k === 'l' && !combina && !alvo.isContentEditable && !alvo.matches?.('textarea,input:not([type=range],[type=number],[type=checkbox])')) {
        if (!hover || traço || E.ocupado) return;
        e.preventDefault(); irAoPonto(PL[hover.P.k].vox(hover.u, hover.v), true); return aviso('Planos centralizados no cursor (L).');
      }
      if (alvo && (alvo.isContentEditable || (alvo.tagName === 'INPUT' && alvo.type !== 'checkbox' && alvo.type !== 'range') || ['TEXTAREA', 'SELECT'].includes(alvo.tagName))) return;
      if ((e.ctrlKey || e.metaKey) && k === 'z') { e.preventDefault(); e.shiftKey ? refazer() : desfazer(); return; }
      if ((e.ctrlKey || e.metaKey) && k === 'y') { e.preventDefault(); refazer(); return; }
      if ((e.ctrlKey || e.metaKey) && k === 's') { e.preventDefault(); salvar('rascunho'); return; }
      if (e.ctrlKey && !e.altKey && !e.shiftKey && !e.metaKey && (k === 'arrowup' || k === 'arrowdown')) { e.preventDefault(); if (!e.repeat) levarAoVizinho(k === 'arrowup' ? 1 : -1); return; }
      if (combina) return;
      const mapa = { v: 'pointer', p: 'pencil', b: 'brush', e: 'eraser', d: 'puxar', r: 'ruler', h: 'pan', w: 'window', x: E.ferramenta === 'brush' ? 'eraser' : 'brush' };
      if (mapa[k]) { escolher(mapa[k]); return; }
      if (k === 's') { const v = [...EST.values()].filter((x) => !x.erro); ativar(v[(v.indexOf(at) + 1) % v.length].id); return; }
      if (k === 'i') return interpolar();
      if (k === 'f') return enquadrar();
      if (k === 'm') return alternarLayout();
      if (k === 'escape') { if (traço?.puxao) return largarPuxao(); if (radial) return fecharRadial(); E.regua = null; return desenhar(); }
      if (k === '[') return mudarDiametro(-1);
      if (k === ']') return mudarDiametro(1);
      const meio = e.code === 'Comma' || k === ',' || k === '<' ? -0.5 : e.code === 'Period' || k === '.' || k === '>' ? 0.5 : 0; if (meio) { porDiametro(Math.round(2 * (tamanho() + meio)) / 2); return mostrarTamanho(); }
      if ('12345'.includes(k)) return porJanela(JANELAS[Number(k) - 1][1], JANELAS[Number(k) - 1][2]);
      if (k === ' ') { espaço = true; e.preventDefault(); return; }
      if (['arrowup', 'pageup', 'arrowdown', 'pagedown'].includes(k)) {
        e.preventDefault(); const d = PL[emUso()].fixo;
        irPara(d, pos[d] + (k === 'arrowup' || k === 'pageup' ? 1 : -1) * (k.startsWith('page') ? 5 : 1));
      }
    }
    const teclaSolta = (e) => { if (e.key === ' ' || e.type === 'blur') espaço = false; vigiarCtrl(e); };
    document.addEventListener('keydown', vigiarCtrl); document.addEventListener('keydown', tecla);
    document.addEventListener('keyup', teclaSolta); window.addEventListener('blur', teclaSolta);

    // ------------------------------------------------ carga
    (async () => {
      try {
        // Endereço guardado com uma estrutura que o projeto não tem mais, ou que não abre: entra pela primeira que abre, e diz por quê.
        let motivo = '';
        meta = await (await pedir(rota('meta', opcoes.estrutura)).catch((erro) => { if (!opcoes.estrutura || erro.name === 'AbortError') throw erro; motivo = erro.message; return pedir(rota('meta')); })).json();
        [nx, ny, nz] = meta.forma; nxy = nx * ny; sp = meta.espacamento; const total = nxy * nz;
        const ler = async (acao, est) => (await pedir(rota(acao, est))).arrayBuffer();
        const comMascara = meta.estruturas.filter((e) => e.tem);
        const [bv, bc, bo, ...bm] = await Promise.all([ler('volume', meta.estrutura), ler('camadas', meta.estrutura), ler('orgaos', meta.estrutura), ...comMascara.map((e) => ler('mascara', e.id))]);
        vol = new Int16Array(bv); cam = new Uint16Array(bc); org = bo.byteLength ? new Uint8Array(bo) : new Uint8Array(total);
        if (vol.length !== total || cam.length !== total || org.length !== total) throw new Error('Volume com tamanho inesperado.');
        for (const e of meta.estruturas) {
          const k = comMascara.indexOf(e), mask = k >= 0 ? new Uint8Array(bm[k]) : null; let n = 0; const porCorte = new Uint32Array(nz);
          if (mask) for (let i = 0; i < total; i++) n += mask[i];
          EST.set(e.id, { ...e, tipo: 'est', mask, n, vz: porCorte, versao: 0, fina: new Map(), cache: new Map(), visivel: true, sujo: false, segundos: 0, passos: e.passos || [], comentarios: { ...(e.comentarios || {}) },
            sug: e.sugestao ? { ...e.sugestao, id: 'sugestao', tipo: 'sugestao', mask: null, cache: new Map(), visivel: false } : null });
          EST.get(e.id).caixa = caixaDe(EST.get(e.id));
        }
        for (const o of meta.orgaos) CAM.set(o.id, { ...o, tipo: 'org', r: o.rotulo, cache: new Map(), fonte: '' });
        for (const g of meta.guias) CAM.set(g.id, { ...g, tipo: 'bit', r: g.bit, cache: new Map(), grupo: 'Guias' });
        for (const g of meta.guardadas || []) CAM.set(g.id, { ...g, tipo: 'guardada', mask: null, cache: new Map(), visivel: false, grupo: 'Guardadas nesta TC' });
        caixasDosOrgaos();
        // A escolha de olhos e cadeados vale para o projeto; órgão que a pessoa nunca viu entra como o projeto manda.
        const antes = guardado('camadas.' + pid, null), conhecidos = new Set(antes?.nomes || []);
        for (const c of CAM.values()) if (conhecidos.has(c.id) ? antes.visiveis.includes(c.id) : c.visivel !== false) E.visiveis.add(c.id);
        for (const id of antes ? antes.travados.filter((id) => !deEstrutura(id)) : [...CAM.values()].filter((c) => c.travado).map((c) => c.id)) E.travados.add(id);
        for (const c of CAM.values()) if (antes && !conhecidos.has(c.id) && c.travado) E.travados.add(c.id);
        E.wl = { w: meta.janela.largura, l: meta.janela.nivel };
        const primeira = EST.get(meta.estrutura);
        pos = primeira.n ? centro(primeira).map(Math.round) : (meta.inicio ? meta.inicio.map((c, d) => Math.max(0, Math.min(dim(d) - 1, c - meta.caixa[d][0]))) : [nx >> 1, ny >> 1, nz >> 1]);
        const V = meta.vizinhos;
        if (V) vizinhos.replaceChildren(...limpos(
          h('button', { class: 'botao fantasma', type: 'button', title: 'Imagem anterior do projeto', disabled: V.anterior ? null : true, html: svg('anterior', 16), onclick: () => opcoes.abrirCaso?.(V.anterior, at.id) }), h('span', {}, `${V.posicao} de ${V.total}`),
          h('button', { class: 'botao fantasma', type: 'button', title: 'Próxima imagem do projeto', disabled: V.proximo ? null : true, html: svg('proximo', 16), onclick: () => opcoes.abrirCaso?.(V.proximo, at.id) })));
        carregando.remove();
        for (const k of ['axial', 'coronal', 'sagital', 'tresd']) criarPlano(k);
        montarFerramentas(); montarLateral(); ativar(meta.estrutura); escolher(E.ferramenta); mostrarJanela(); buscarGuardadas();
        if (motivo || meta.aviso) aviso(motivo || meta.aviso, 'erro');
        else aviso(primeira.rascunho_em_curso ? `${primeira.nome}: continua do seu último rascunho salvo.` : primeira.partida.tipo === 'vazio' ? 'Camada vazia: desenho do zero.'
          : daTC(primeira) ? `${primeira.nome}: parte do que esta TC já tinha guardado (${primeira.autoria?.desenho || 'outro projeto'}).`
          : `${primeira.nome}: carregada a partir ${{ rascunho_ia: 'do rascunho automático', revisao_anterior: 'da revisão gravada' }[primeira.partida.tipo]}.`);
      } catch (e) { if (e.name !== 'AbortError') { carregando.textContent = 'Não foi possível abrir o caso: ' + e.message; console.error(e); } }
    })();

    return {
      sujo: () => [...EST.values()].some((e) => e.sujo), salvarTudo,
      desmontar() {
        E.fechado = true; clearInterval(relogio); clearTimeout(E.contaSug); controle.abort();
        observadores.forEach((o) => o.disconnect()); fecharRadial(true); document.querySelectorAll('dialog.estudo, dialog.copia-corte').forEach((d) => d.remove());
        document.removeEventListener('keydown', vigiarCtrl); document.removeEventListener('keydown', tecla); document.removeEventListener('keyup', teclaSolta); window.removeEventListener('blur', teclaSolta); document.removeEventListener('visibilitychange', escondeu);
        document.removeEventListener('pointerdown', foraDoRadial, true); document.removeEventListener('contextmenu', menuCalado, true);
      },
    };
  }

  /* Pergunta e aviso numa janela da própria Forja. O botão que não muda nada vem em foco, e Esc responde por ele. */
  function perguntar(texto, sim, nao = 'Voltar') {
    return new Promise((responder) => {
      const antes = document.activeElement, fim = (r) => { d.remove(); antes?.focus?.(); responder(r); };
      const b = (nome, r) => h('button', { class: 'botao mini-b', type: 'button', onclick: () => fim(r) }, nome), foco = b(nao || sim, !nao);
      const d = h('dialog', { class: 'copia-corte janela-pergunta', role: 'alertdialog', 'aria-label': texto, oncancel: (e) => { e.preventDefault(); fim(false); } },
        h('p', {}, texto), h('div', { class: 'linha-botoes' }, nao ? b(sim, true) : null, foco));
      document.body.append(d); d.showModal(); foco.focus();
    });
  }
  const avisar = (texto) => perguntar(texto, 'Entendi', '');

  window.Forja = { montar, abrirEstudoDoProjeto, perguntar, avisar, _contornos: contornos };
})();
