(function () {
  'use strict';
  const MM = 32, ZERO = 128, FINER = 3;
  const PLANES = [
    {name:'axial', title:'Axial', slice:'Corte axial', fixed:2, across:0, down:1, up:false},
    {name:'coronal', title:'Coronal', slice:'Corte coronal', fixed:1, across:0, down:2, up:true},
    {name:'sagittal', title:'Sagital', slice:'Corte sagital', fixed:0, across:1, down:2, up:true}
  ];
  const SIDES = [['dir','esq'],['ant','post'],['inf','sup']];
  const SIDE_LETTERS = {sup:'S', inf:'I', ant:'A', post:'P', esq:'E', dir:'D'};
  const REASONS = {
    realce_fraco:'O realce é fraco demais para medir a borda.',
    sem_borda:'A imagem não mostra a borda.',
    passou_do_limite:'A borda nova se afastou demais do contorno inicial.',
    nao_convergiu:'O cálculo não chegou a uma borda estável.',
    partiu:'A lesão se partiria em pedaços.',
    pequena:'A lesão é pequena demais para esta imagem.',
    corte_grosso:'O corte passa de 1,5 mm.',
    sem_contraste:'O vaso não brilha nesta série.',
    encefalo_vazio:'Faltou a máscara do encéfalo.',
    encefalo_invalido:'Faltou a máscara do encéfalo.',
    erro:'O cálculo desta lesão falhou.'
  };
  const WARNINGS = {
    borda_incerta:'Parte da borda não aparece bem na imagem.',
    depende_da_partida:'O volume muda conforme o contorno inicial.',
    separada_de_outra:'A rede marcou duas lesões juntas; aqui elas estão separadas.',
    vaso_separado:'Um vaso colado à lesão foi retirado dela.',
    encosta_em_estrutura_que_realca:'Encosta em estrutura que realça: vaso, dura ou plexo.',
    forma_de_vaso:'Tem forma de vaso: confira se é lesão.',
    volume_pouco_confiavel:'Lesão pequena: volume pouco confiável.',
    sem_vasos:'Os vasos em volta não foram calculados.',
    nenhum_vaso_visto:'Nenhum vaso visto em volta. Isso não prova que não exista.',
    corte_grosso:'Corte acima de 1 mm: borda menos precisa.',
    erro:'O cálculo desta lesão falhou.'
  };
  const VESSELS = {
    corte_grosso:'O corte passa de 1,5 mm: a borda fina e os vasos não foram calculados.',
    sem_contraste:'O vaso não brilha nesta série: os vasos não foram calculados.',
    encefalo_vazio:'Faltou a máscara do encéfalo: a borda fina e os vasos não foram calculados.',
    encefalo_invalido:'Faltou a máscara do encéfalo: a borda fina e os vasos não foram calculados.',
    nenhum_visto:'Nenhum vaso apareceu em volta das lesões. Isso não prova que não exista.',
    erro:'Parte do cálculo falhou. Confira as lesões com aviso.'
  };
  const NOTICES = {
    host_outdated:'Metástases com a borda inicial: atualize o Local Suite para calcular a borda fina e os vasos.',
    failed:'Metástases com a borda inicial: o cálculo da borda fina falhou.',
    thick_slices:'Metástases com a borda inicial: o corte passa de 1,5 mm.',
    no_brain:'Metástases com a borda inicial: faltou a máscara do encéfalo.',
    no_contrast:'Metástases com a borda inicial: o vaso não brilha nesta série.',
    none_found:'O estudo mais novo desta série não marcou metástases. Isso não prova que não existam.'
  };
  const AGAIN = 'Segmente de novo para tentar outra vez.';
  const UNKNOWN = 'Confira esta lesão: aviso %s.';
  const DEFAULT_COLORS = {lesion:[239,123,253], vessel:[92,178,99]};

  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const language = () => document.documentElement.lang || 'pt-BR';
  const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
  const isolate = text => '\u2066' + text + '\u2069';
  const number = (value, digits) => new Intl.NumberFormat(language(), digits).format(value);
  const missing = value => value == null;
  const mm = value => missing(value) ? '–' : isolate(number(value, {minimumFractionDigits:1, maximumFractionDigits:1}));
  const volume = value => missing(value) ? '–' : isolate(number(value, {minimumSignificantDigits:2, maximumSignificantDigits:3}));
  const spacing = values => {
    const same = Math.max(...values) - Math.min(...values) < .05;
    return isolate((same ? values.slice(0, 1) : values).map(v => number(v, {minimumFractionDigits:1, maximumFractionDigits:2})).join(' × '));
  };

  let phrases = null;
  function t(text, value) {
    const table = phrases && phrases[language()];
    const found = (table && table[text]) || (window.radaiFrase ? window.radaiFrase(text) : text);
    return value === undefined ? found : [].concat(value).reduce((line, part) => line.replace('%s', () => part), found);
  }
  async function resources() {
    if (!document.querySelector('link[data-neuro-lesions]')) {
      const link = document.createElement('link');
      link.rel = 'stylesheet'; link.href = '/neuro/lesions.css'; link.dataset.neuroLesions = '';
      document.head.append(link);
      await new Promise(done => { link.onload = link.onerror = done; });
    }
    if (!phrases) phrases = await fetch('/neuro/lesions-i18n.json').then(r => r.ok ? r.json() : null).catch(() => null);
  }

  // GUARDA: os eixos do arquivo vêm na ordem z, y, x da matriz, e cada um pode apontar para qualquer lado do paciente.
  function geometry(lesion) {
    const axis = [], sign = [];
    const free = new Set([0, 1, 2]);
    lesion.axes_lps.map((v, k) => ({v, k, most:Math.max(...v.map(Math.abs))})).sort((a, b) => b.most - a.most).forEach(({v, k}) => {
      const side = [...free].sort((a, b) => Math.abs(v[b]) - Math.abs(v[a]))[0];
      free.delete(side); axis[side] = k; sign[side] = v[side] < 0 ? -1 : 1;
    });
    const [nz, ny, nx] = lesion.shape, strides = [ny * nx, nx, 1];
    const size = axis.map(k => lesion.shape[k]), step = axis.map(k => lesion.spacing_mm[k]);
    const start = axis.reduce((sum, k, side) => sum + (sign[side] < 0 ? (size[side] - 1) * strides[k] : 0), 0);
    const stride = axis.map((k, side) => sign[side] * strides[k]);
    function index(lps) {
      const from = lps.map((v, i) => v - lesion.origin_lps[i]);
      return axis.map((k, side) => {
        const along = from.reduce((sum, v, i) => sum + v * lesion.axes_lps[k][i], 0) / step[side];
        return sign[side] < 0 ? size[side] - 1 - along : along;
      });
    }
    return {size, step, start, stride, index, total:nz * ny * nx};
  }
  function section(volume8, g, plane, at) {
    const w = g.size[plane.across], h = g.size[plane.down], out = new Uint8Array(w * h);
    let row = g.start + at * g.stride[plane.fixed] + (plane.up ? (h - 1) * g.stride[plane.down] : 0);
    const down = plane.up ? -g.stride[plane.down] : g.stride[plane.down];
    for (let y = 0, o = 0; y < h; y++, row += down) for (let x = 0, i = row; x < w; x++, i += g.stride[plane.across]) out[o++] = volume8[i];
    return {w, h, data:out};
  }

  const cubic = f => { const f2 = f * f, f3 = f2 * f; return [(-f3 + 2 * f2 - f) / 2, (3 * f3 - 5 * f2 + 2) / 2, (-3 * f3 + 4 * f2 + f) / 2, (f3 - f2) / 2]; };
  const KERNELS = Array.from({length:FINER}, (_, k) => cubic(k / FINER));
  function finer(cut) {
    const w = (cut.w - 1) * FINER + 1, h = (cut.h - 1) * FINER + 1, half = new Float32Array(w * cut.h), out = new Float32Array(w * h);
    for (let y = 0; y < cut.h; y++) for (let x = 0; x < w; x++) {
      const at = Math.floor(x / FINER), kernel = KERNELS[x % FINER];
      let sum = 0;
      for (let n = 0; n < 4; n++) sum += kernel[n] * cut.data[y * cut.w + clamp(at + n - 1, 0, cut.w - 1)];
      half[y * w + x] = sum - ZERO;
    }
    for (let y = 0; y < h; y++) {
      const at = Math.floor(y / FINER), kernel = KERNELS[y % FINER];
      const rows = [0, 1, 2, 3].map(n => clamp(at + n - 1, 0, cut.h - 1) * w);
      for (let x = 0; x < w; x++) out[y * w + x] = kernel[0] * half[rows[0] + x] + kernel[1] * half[rows[1] + x] + kernel[2] * half[rows[2] + x] + kernel[3] * half[rows[3] + x];
    }
    return {w, h, data:out};
  }
  // GUARDA: a moldura extra em volta do corte fecha o vaso que sai do recorte, para o preenchimento; o traço não passa por ela.
  function outline(cut) {
    if (!cut.data.some(v => v < ZERO)) return null;
    const f = finer(cut), W = f.w + 2, H = f.h + 2;
    const value = (x, y) => x < 1 || y < 1 || x > f.w || y > f.h ? 1 : f.data[(y - 1) * f.w + x - 1] || 1e-3;
    const place = (v, n) => clamp(v - 1, 0, n - 1) / FINER;
    const next = new Map(), points = new Map();
    const crossing = (id, x0, y0, x1, y1) => {
      if (!points.has(id)) {
        const a = value(x0, y0), b = value(x1, y1), k = a / (a - b);
        points.set(id, [place(x0, f.w) + k * (place(x1, f.w) - place(x0, f.w)), place(y0, f.h) + k * (place(y1, f.h) - place(y0, f.h))]);
      }
      return id;
    };
    for (let y = 0; y < H - 1; y++) for (let x = 0; x < W - 1; x++) {
      const a = value(x, y) < 0, b = value(x + 1, y) < 0, c = value(x + 1, y + 1) < 0, d = value(x, y + 1) < 0;
      if (a === b && b === c && c === d) continue;
      const cell = y * W + x, frame = x < 1 || y < 1 || x >= f.w || y >= f.h, edges = [];
      if (a !== b) edges.push([crossing(2 * cell, x, y, x + 1, y), a]);
      if (b !== c) edges.push([crossing(2 * (cell + 1) + 1, x + 1, y, x + 1, y + 1), b]);
      if (c !== d) edges.push([crossing(2 * (cell + W), x + 1, y + 1, x, y + 1), c]);
      if (d !== a) edges.push([crossing(2 * cell + 1, x, y + 1, x, y), d]);
      const joined = edges.length === 4 && value(x, y) + value(x + 1, y) + value(x + 1, y + 1) + value(x, y + 1) < 0;
      edges.forEach(([id, leaves], i) => { if (leaves) next.set(id, [edges[(i + (joined || edges.length === 2 ? 1 : 3)) % edges.length][0], frame]); });
    }
    const loops = [];
    while (next.size) {
      const loop = [], first = next.keys().next().value;
      for (let id = first; next.has(id);) { const [to, frame] = next.get(id); next.delete(id); loop.push([...points.get(id), frame]); id = to; }
      if (loop.length > 2) loops.push(loop);
    }
    return loops;
  }
  function paths(loops, sx, sy) {
    const fill = new Path2D(), line = new Path2D();
    for (const loop of loops || []) {
      loop.forEach(([x, y], i) => fill[i ? 'lineTo' : 'moveTo'](x * sx, y * sy)); fill.closePath();
      const open = loop.findIndex(point => point[2]), n = loop.length;
      let pen = false;
      for (let i = 0; i < n; i++) {
        const a = loop[(i + open + 1) % n], b = loop[(i + open + 2) % n];
        if (a[2]) { pen = false; continue; }
        if (!pen) line.moveTo(a[0] * sx, a[1] * sy);
        line.lineTo(b[0] * sx, b[1] * sy); pen = true;
      }
      if (open < 0) line.closePath();
    }
    return {fill, line};
  }

  function mount(options) {
    const {host, lesions, vessels, acquired} = options;
    const colors = {...DEFAULT_COLORS, ...options.colors}, css = color => 'rgb(' + color.map(Number).join(',') + ')';
    const view = {lesion:null, g:null, blocks:null, cross:[0,0,0], center:[0,0,0], scale:8, fitted:true, show:{lesion:true, vessel:true}, fill:.15, far:[0,0], cache:new Map(), request:0};
    let frame = 0;
    const find = selector => host.querySelector(selector);
    const all = selector => [...host.querySelectorAll(selector)];

    function vesselCell(lesion) {
      const v = lesion.vessel || {};
      if (v.distance_mm == null && !v.touches) return '<span>' + esc(t((lesion.warnings || []).includes('sem_vasos') ? 'Não calculado' : 'Nenhum vaso visto')) + '</span>';
      const size = v.caliber_mm == null ? t('Fino: calibre sem medida') : t('Calibre: %s mm', mm(v.caliber_mm));
      return '<span>' + esc(v.touches ? t('Realce encostado na lesão') : t('A %s mm da lesão', mm(v.distance_mm))) + '</span><small>' + esc(size) + '</small>';
    }
    function edgeCell(lesion) {
      if (lesion.state !== 'refined') return '<span>' + esc(t('Mantida a inicial')) + '</span><small>' + esc(REASONS[lesion.reason] ? t(REASONS[lesion.reason]) : lesion.reason ? t(UNKNOWN, lesion.reason) : '') + '</small>';
      return '<span>' + esc(t('Ajustada pela imagem')) + '</span>' + (lesion.uncertain >= .005 ? '<small>' + esc(t('%s da borda sem apoio na imagem', isolate(number(lesion.uncertain, {style:'percent'})))) + '</small>' : '');
    }
    function warningCell(lesion) {
      const list = (lesion.warnings || []).filter(code => code !== 'borda_mantida' && !(code === 'erro' && lesion.reason === 'erro'));
      return list.length ? '<ul>' + list.map(code => '<li>' + esc(WARNINGS[code] ? t(WARNINGS[code]) : t(UNKNOWN, code)) + '</li>').join('') + '</ul>' : '<span aria-hidden="true">–</span><span class="nl-hidden">' + esc(t('Sem avisos')) + '</span>';
    }
    function rowHTML(lesion) {
      const cell = (label, body) => '<td data-label="' + esc(t(label)) + '">' + body + '</td>';
      return '<tr data-lesion="' + Number(lesion.number) + '"><th scope="row"><button type="button" class="ui-bt" aria-pressed="false" aria-controls="nl-zoom">' + esc(t('Lesão %s', isolate(number(lesion.number)))) + '</button></th>' +
        cell('Volume', '<span>' + esc(volume(lesion.volume_cm3)) + ' cm³</span><small>' + esc(t('Contorno inicial: %s cm³', volume(lesion.network_volume_cm3))) + '</small>') +
        cell('Eixos no corte', '<span>' + esc(isolate(mm(lesion.long_axis_mm) + ' × ' + mm(lesion.short_axis_mm) + ' mm')) + '</span><small>' + esc(t('Maior medida em 3D: %s mm', mm(lesion.diameter_3d_mm))) + '</small>') +
        cell('Vaso mais próximo', vesselCell(lesion)) + cell('Borda', edgeCell(lesion)) + cell('Avisos', warningCell(lesion)) + '</tr>';
    }
    function planeHTML(plane) {
      return '<section class="nl-plane" data-nl-plane="' + plane.name + '"><h4>' + esc(t(plane.title)) + '</h4><canvas tabindex="0" role="application" aria-label="' + esc(t(plane.title)) + '" aria-describedby="nl-keys nl-point"></canvas>' +
        '<input type="range" min="0" value="0" aria-label="' + esc(t(plane.slice)) + '"><output></output></section>';
    }
    const legend = (key, title, dash) => '<label class="nr-switch nl-key"><input type="checkbox" role="switch" checked data-nl-show="' + key + '"><span class="nr-switch-track" aria-hidden="true"></span>' +
      '<svg width="34" height="14" aria-hidden="true"><rect x="1" y="1" width="32" height="12" fill="' + css(colors[key]) + '" fill-opacity=".25"/><path d="M1 7H33" stroke="' + css(colors[key]) + '" stroke-width="3"' + (dash ? ' stroke-dasharray="6 4"' : '') + '/></svg><span>' + esc(t(title)) + '</span></label>';
    host.innerHTML = '<h3>' + esc(t('Metástases')) + '</h3><p class="nl-note">' + esc(t('Clique numa lesão para levar os cortes até ela e abrir a imagem ampliada.')) + '</p>' +
      (VESSELS[vessels] ? '<p class="nr-warning">' + esc(t(VESSELS[vessels])) + '</p>' : vessels && vessels !== 'ok' ? '<p class="nr-warning">' + esc(t(UNKNOWN, vessels)) + '</p>' : '') +
      '<div class="nl-table"><table><thead><tr>' + ['Lesão','Volume','Eixos no corte','Vaso mais próximo','Borda','Avisos'].map(title => '<th scope="col">' + esc(t(title)) + '</th>').join('') + '</tr></thead><tbody>' + lesions.map(rowHTML).join('') + '</tbody></table></div>' +
      '<section id="nl-zoom" class="nl-zoom" tabindex="-1" aria-labelledby="nl-title" hidden><div class="nr-toolbar"><h3 id="nl-title"></h3><span id="nl-size"></span><button type="button" class="ui-bt" data-nl="close">' + esc(t('Fechar')) + '</button></div>' +
      '<p id="nl-status" role="status" aria-live="polite"></p><div id="nl-body"><div class="nr-toolbar nl-tools">' + legend('lesion', 'Nódulo: linha cheia', false) + legend('vessel', 'Vaso: linha tracejada', true) +
      '<label class="nl-fill"><span>' + esc(t('Preenchimento')) + '</span><input type="range" min="0" max="60" step="5" value="15" data-nl-fill></label>' +
      '<button type="button" class="ui-bt" data-nl="out" aria-label="' + esc(t('Afastar')) + '">−</button><button type="button" class="ui-bt" data-nl="in" aria-label="' + esc(t('Aproximar')) + '">+</button>' +
      '<button type="button" class="ui-bt" data-nl="fit">' + esc(t('Enquadrar a lesão')) + '</button>' + (options.show3D ? '<button type="button" class="ui-bt" data-nl="3d">' + esc(t('Ver a lesão no 3D')) + '</button>' : '') + '</div>' +
      '<div class="nl-planes">' + PLANES.map(planeHTML).join('') + '</div><p id="nl-point" class="nl-note" aria-live="polite"></p>' +
      '<div class="nl-foot"><span id="nl-resolution"></span><span class="nl-ramp"><span>' + esc(t('Menos brilho')) + '</span><i aria-hidden="true"></i><span>' + esc(t('Mais brilho')) + '</span></span></div>' +
      '<p id="nl-keys" class="nl-note">' + esc(t('Roda do mouse: muda o corte. Ctrl com a roda: zoom. Clique: leva os outros planos ao ponto. No teclado, as setas movem o ponto, Page Up e Page Down mudam o corte, + e − mudam o zoom.')) + '</p></div></section>' +
      '<p class="nl-note">' + esc(t('Rascunho para revisão médica. Artéria, veia, dura e plexo realçam igual nesta imagem: o desenho não separa um do outro. Vaso fino pode sair falhado ou não aparecer.')) + '</p>';
    host.setAttribute('translate', 'no');
    host.hidden = false;

    const panels = PLANES.map(plane => {
      const root = find('[data-nl-plane="' + plane.name + '"]');
      return {plane, root, canvas:root.querySelector('canvas'), range:root.querySelector('input'), output:root.querySelector('output'), bitmap:document.createElement('canvas')};
    });
    const extent = side => view.g.size[side] * view.g.step[side];
    const position = side => (view.cross[side] + .5) * view.g.step[side];
    const downward = (panel, mmDown) => panel.plane.up ? extent(panel.plane.down) - mmDown : mmDown;
    function sheet(panel) {
      const {plane} = panel, at = view.cross[plane.fixed], key = plane.name + at;
      if (!view.cache.has(key)) {
        if (view.cache.size > 90) view.cache.clear();
        const sx = view.g.step[plane.across], sy = view.g.step[plane.down];
        const cut = block => section(view.blocks[block], view.g, plane, at);
        view.cache.set(key, {image:cut(0), lesion:paths(outline(cut(1)), sx, sy), vessel:paths(outline(cut(2)), sx, sy)});
      }
      return view.cache.get(key);
    }
    function label(ctx, text, x, y, align) {
      ctx.textAlign = align; ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(0,0,0,.75)'; ctx.fillStyle = '#e6edf7';
      ctx.strokeText(text, x, y); ctx.fillText(text, x, y);
    }
    function drawPlane(panel) {
      const {canvas, plane} = panel, ratio = window.devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
      if (!W || !H) return;
      if (canvas.width !== Math.round(W * ratio) || canvas.height !== Math.round(H * ratio)) { canvas.width = Math.round(W * ratio); canvas.height = Math.round(H * ratio); }
      const ctx = canvas.getContext('2d'), page = sheet(panel), {image} = page, scale = view.scale;
      const sx = view.g.step[plane.across], sy = view.g.step[plane.down];
      const left = W / 2 - view.center[plane.across] * scale, top = H / 2 - downward(panel, view.center[plane.down]) * scale;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H);
      if (panel.bitmap.key !== page) {
        panel.bitmap.key = page; panel.bitmap.width = image.w; panel.bitmap.height = image.h;
        const pixels = new ImageData(image.w, image.h), words = new Uint32Array(pixels.data.buffer);
        for (let i = 0; i < words.length; i++) words[i] = 0xff000000 | image.data[i] * 0x010101;
        panel.bitmap.getContext('2d').putImageData(pixels, 0, 0);
      }
      ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(panel.bitmap, left, top, image.w * sx * scale, image.h * sy * scale);
      for (const key of ['vessel', 'lesion']) {
        if (!view.show[key]) continue;
        ctx.save(); ctx.translate(left + sx / 2 * scale, top + sy / 2 * scale); ctx.scale(scale, scale);
        ctx.fillStyle = css(colors[key]); ctx.globalAlpha = view.fill; ctx.fill(page[key].fill, 'evenodd'); ctx.globalAlpha = 1;
        ctx.lineJoin = 'round';
        if (key === 'vessel') ctx.setLineDash([6 / scale, 3.5 / scale]);
        ctx.strokeStyle = 'rgba(0,0,0,.6)'; ctx.lineWidth = (key === 'lesion' ? 4 : 3.4) / scale; ctx.stroke(page[key].line);
        ctx.strokeStyle = css(colors[key]); ctx.lineWidth = (key === 'lesion' ? 2.2 : 1.6) / scale; ctx.stroke(page[key].line);
        ctx.restore();
      }
      const px = left + position(plane.across) * scale, py = top + downward(panel, position(plane.down)) * scale;
      ctx.strokeStyle = 'rgba(230,237,247,.45)'; ctx.lineWidth = 1; ctx.beginPath();
      ctx.moveTo(0, py); ctx.lineTo(px - 12, py); ctx.moveTo(px + 12, py); ctx.lineTo(W, py);
      ctx.moveTo(px, 0); ctx.lineTo(px, py - 12); ctx.moveTo(px, py + 12); ctx.lineTo(px, H); ctx.stroke();
      ctx.font = '600 12px system-ui, sans-serif'; ctx.textBaseline = 'middle';
      for (const other of lesions) {
        if (other === view.lesion) continue;
        const at = view.g.index(other.center_lps);
        if (Math.abs(at[plane.fixed] - view.cross[plane.fixed]) * view.g.step[plane.fixed] > other.long_axis_mm / 2) continue;
        const x = left + (at[plane.across] + .5) * sx * scale, y = top + downward(panel, (at[plane.down] + .5) * sy) * scale;
        if (at.every((v, side) => v >= 0 && v < view.g.size[side])) label(ctx, t('Lesão %s', isolate(number(other.number))), x, y, 'center');
      }
      const letters = window.n3Lados ? window.n3Lados() : SIDE_LETTERS, across = SIDES[plane.across], down = SIDES[plane.down];
      label(ctx, letters[across[0]], 8, H / 2, 'left'); label(ctx, letters[across[1]], W - 8, H / 2, 'right');
      label(ctx, letters[down[plane.up ? 1 : 0]], W / 2, 12, 'center'); label(ctx, letters[down[plane.up ? 0 : 1]], W / 2, H - 12, 'center');
      const bar = [1, 2, 5, 10, 20, 50].find(length => length * scale >= 45) || 50;
      ctx.lineCap = 'butt';
      for (const [style, width] of [['rgba(0,0,0,.75)', 5], ['#e6edf7', 2]]) { ctx.strokeStyle = style; ctx.lineWidth = width; ctx.beginPath(); ctx.moveTo(10, H - 12); ctx.lineTo(10 + bar * scale, H - 12); ctx.stroke(); }
      label(ctx, isolate(number(bar) + ' mm'), 10, H - 24, 'left');
      canvas.dataset.barMm = bar; canvas.dataset.barPx = bar * scale;
      panel.range.value = view.cross[plane.fixed];
      panel.output.textContent = isolate(number(view.cross[plane.fixed] + 1) + ' / ' + number(view.g.size[plane.fixed]));
      panel.range.setAttribute('aria-valuetext', panel.output.textContent);
    }
    function pointText() {
      const g = view.g, at = g.start + view.cross.reduce((sum, v, side) => sum + v * g.stride[side], 0);
      const lines = [], away = block => (view.blocks[block][at] - ZERO) / MM;
      const lesion = away(1), vessel = away(2), limit = view.far;
      const far = Math.abs(lesion) >= limit[0];
      const other = lesion < 0 ? null : lesions.find(row => row !== view.lesion && row.short_axis_mm > 0 &&
        Math.hypot(...g.index(row.center_lps).map((v, side) => (v - view.cross[side]) * g.step[side])) <= row.short_axis_mm / 2);
      lines.push(other ? t('O ponto está na lesão %s.', isolate(number(other.number))) : t(lesion < 0 ? (far ? 'Ponto dentro do nódulo, a mais de %s mm da borda.' : 'Ponto dentro do nódulo, a %s mm da borda.') : (far ? 'Ponto fora do nódulo, a mais de %s mm da borda.' : 'Ponto fora do nódulo, a %s mm da borda.'), mm(Math.min(Math.abs(lesion), limit[0]))));
      if (view.blocks[2].seen) lines.push(vessel < 0 ? t('Ponto dentro do vaso.') : t(vessel >= limit[1] ? 'Vaso a mais de %s mm.' : 'Vaso a %s mm.', mm(Math.min(vessel, limit[1]))));
      return lines.join(' ');
    }
    function draw() {
      frame = 0;
      if (!view.blocks) return;
      panels.forEach(drawPlane);
      find('#nl-point').textContent = pointText();
    }
    const redraw = () => { frame = frame || requestAnimationFrame(draw); };
    function move(cross) {
      view.cross = cross.map((v, side) => clamp(Math.round(v), 0, view.g.size[side] - 1));
      for (const {canvas, plane} of panels) for (const [side, length] of [[plane.across, canvas.clientWidth], [plane.down, canvas.clientHeight]]) {
        const room = Math.max(0, length / 2 / view.scale - 1);
        view.center[side] = clamp(view.center[side], position(side) - room, position(side) + room);
      }
      redraw();
    }
    function zoom(factor, panel, x, y) {
      const widest = Math.max(extent(0), extent(1), extent(2)), {canvas} = panels[0];
      const scale = clamp(view.scale * factor, Math.min(canvas.clientWidth, canvas.clientHeight) / widest, 60);
      if (panel) {
        const {plane} = panel, change = 1 / view.scale - 1 / scale;
        view.center[plane.across] += (x - canvas.clientWidth / 2) * change;
        view.center[plane.down] += (y - canvas.clientHeight / 2) * change * (plane.up ? -1 : 1);
      }
      view.scale = scale; view.fitted = false;
      redraw();
    }
    function frameLesion() {
      const {canvas} = panels[0];
      view.scale = Math.min(canvas.clientWidth, canvas.clientHeight) / Math.max(24, 2.2 * (view.lesion.diameter_3d_mm || 0));
      redraw();
    }
    function fit() {
      view.fitted = true;
      view.cross = view.g.index(view.lesion.center_lps).map((v, side) => clamp(Math.round(v), 0, view.g.size[side] - 1));
      view.center = [0, 1, 2].map(position);
      frameLesion();
    }
    function pick(panel, event) {
      const box = panel.canvas.getBoundingClientRect(), {plane} = panel, next = view.cross.slice();
      const across = view.center[plane.across] + (event.clientX - box.left - box.width / 2) / view.scale;
      const down = view.center[plane.down] + (event.clientY - box.top - box.height / 2) / view.scale * (plane.up ? -1 : 1);
      next[plane.across] = across / view.g.step[plane.across] - .5; next[plane.down] = down / view.g.step[plane.down] - .5;
      move(next);
    }
    function shift(side, by) { const next = view.cross.slice(); next[side] += by; move(next); }

    panels.forEach(panel => {
      const {canvas, plane, range} = panel;
      let travel = 0;
      canvas.addEventListener('wheel', event => {
        if (!view.blocks) return;
        event.preventDefault();
        if (event.ctrlKey) { const box = canvas.getBoundingClientRect(); zoom(event.deltaY < 0 ? 1.15 : 1 / 1.15, panel, event.clientX - box.left, event.clientY - box.top); return; }
        travel += event.deltaMode ? Math.sign(event.deltaY) * 40 : event.deltaY;
        if (Math.abs(travel) < 40) return;
        shift(plane.fixed, travel > 0 ? 1 : -1); travel = 0;
      }, {passive:false});
      canvas.addEventListener('pointerdown', event => { if (!view.blocks || event.button) return; canvas.setPointerCapture(event.pointerId); pick(panel, event); });
      canvas.addEventListener('pointermove', event => { if (view.blocks && event.buttons & 1 && canvas.hasPointerCapture(event.pointerId)) pick(panel, event); });
      canvas.addEventListener('keydown', event => {
        const up = plane.up ? 1 : -1;
        const action = {ArrowLeft:() => shift(plane.across, -1), ArrowRight:() => shift(plane.across, 1), ArrowUp:() => shift(plane.down, up), ArrowDown:() => shift(plane.down, -up),
          PageUp:() => shift(plane.fixed, 1), PageDown:() => shift(plane.fixed, -1), '+':() => zoom(1.25), '=':() => zoom(1.25), '-':() => zoom(.8), Home:fit}[event.key];
        if (!action || !view.blocks || event.ctrlKey || event.altKey || event.metaKey) return;
        event.preventDefault(); action();
      });
      range.addEventListener('input', () => { if (!view.blocks) return; const next = view.cross.slice(); next[plane.fixed] = +range.value; move(next); });
    });
    const resize = new ResizeObserver(() => { if (view.blocks) view.fitted ? frameLesion() : redraw(); });
    panels.forEach(panel => resize.observe(panel.canvas));

    function mark(lesion) {
      all('[data-lesion]').forEach(row => {
        const on = !!lesion && Number(row.dataset.lesion) === lesion.number;
        row.classList.toggle('nl-on', on); row.querySelector('button').setAttribute('aria-pressed', String(on));
      });
    }
    async function open(lesion) {
      const request = ++view.request, status = find('#nl-status'), body = find('#nl-body');
      view.lesion = lesion; view.blocks = null; view.cache.clear();
      mark(lesion);
      find('#nl-title').textContent = t('Lesão %s ampliada', isolate(number(lesion.number)));
      find('#nl-size').textContent = isolate(volume(lesion.volume_cm3) + ' cm³ · ' + mm(lesion.long_axis_mm) + ' × ' + mm(lesion.short_axis_mm) + ' mm');
      find('#nl-zoom').hidden = false; body.hidden = true;
      status.textContent = lesion.file ? t('Abrindo a imagem ampliada…') : t('Esta lesão não tem imagem ampliada. Os cortes do estudo continuam disponíveis.');
      if (options.goTo) options.goTo(lesion);
      if (!lesion.file) return;
      const from = window.scrollY;
      try {
        const bytes = new Uint8Array(await options.load(lesion.file)), g = geometry(lesion);
        if (request !== view.request) return;
        if (bytes.length !== 3 * g.total) throw Error('size');
        view.g = g;
        view.blocks = [0, 1, 2].map(k => bytes.subarray(k * g.total, (k + 1) * g.total));
        view.far = [1, 2].map(k => { const values = view.blocks[k]; let top = 0; for (let i = 0; i < values.length; i++) if (values[i] > top) top = values[i]; return (top - ZERO) / MM; });
        view.blocks[2].seen = view.blocks[2].some(v => v < ZERO);
        find('[data-nl-show="vessel"]').disabled = !view.blocks[2].seen;
        panels.forEach(({range, plane}) => { range.max = g.size[plane.fixed] - 1; });
        find('#nl-resolution').textContent = acquired ? t('Calculado em %s mm; adquirido em %s mm.', [spacing(g.step), spacing(acquired)]) : t('Calculado em %s mm.', spacing(g.step));
        const still = Math.abs(window.scrollY - from) < 4;
        status.textContent = ''; body.hidden = false;
        fit();
        if (still) find('#nl-zoom').scrollIntoView({block:'nearest'});
      } catch (error) {
        if (request === view.request) status.textContent = t('Não foi possível abrir a imagem ampliada. Os cortes do estudo continuam disponíveis.');
      }
    }
    function close() {
      const row = view.lesion && find('[data-lesion="' + view.lesion.number + '"] button');
      view.request++; view.lesion = null; view.blocks = null; view.cache.clear();
      find('#nl-zoom').hidden = true; mark(null);
      if (row) row.focus();
    }
    function onClick(event) {
      const row = event.target.closest('[data-lesion]'), button = event.target.closest('[data-nl]');
      if (row) open(lesions.find(lesion => lesion.number === Number(row.dataset.lesion)));
      else if (button) ({close, fit, in:() => zoom(1.25), out:() => zoom(.8), '3d':() => options.show3D(view.lesion)})[button.dataset.nl]();
    }
    function onInput(event) {
      if (event.target.dataset.nlShow) { view.show[event.target.dataset.nlShow] = event.target.checked; redraw(); }
      if (event.target.hasAttribute('data-nl-fill')) { view.fill = event.target.value / 100; redraw(); }
    }
    function onKey(event) { if (event.key === 'Escape' && view.lesion && find('#nl-zoom').contains(event.target)) close(); }
    let tools = null;
    if (options.bar) {
      tools = document.createElement('span');
      tools.className = 'nl-3d'; tools.setAttribute('translate', 'no');
      tools.innerHTML = '<button type="button" class="ui-bt" data-nl-aim>' + esc(t('Centrar na lesão')) + '</button><button type="button" class="ui-bt" data-nl-home>' + esc(t('Ver tudo')) + '</button>';
      tools.firstChild.addEventListener('click', () => aim(view.lesion || lesions[0]));
      tools.lastChild.addEventListener('click', options.home);
      options.bar.append(tools);
    }
    host.addEventListener('click', onClick); host.addEventListener('input', onInput); host.addEventListener('keydown', onKey);
    return {
      view,
      get selected() { return view.lesion; },
      clear() {
        if (tools) tools.remove();
        view.request++; view.blocks = null; resize.disconnect(); cancelAnimationFrame(frame);
        host.removeEventListener('click', onClick); host.removeEventListener('input', onInput); host.removeEventListener('keydown', onKey);
        host.replaceChildren(); host.hidden = true;
      }
    };
  }

  function aim(lesion) {
    if (!window.R3G || !R3G.gl) return;
    R3G.centro = lesion.center_lps.map(Number); R3G.ux = 0; R3G.uy = 0; R3G.anim = null;
    R3G.zoom = clamp(R3G.raio / Math.max(12, 1.3 * (lesion.diameter_3d_mm || 0)), .2, 25);
    r3gPedir();
  }
  function announce(host, code) {
    const again = code === 'failed' || code === 'host_outdated' ? ' ' + t(AGAIN) : '';
    host.innerHTML = '<h3>' + esc(t('Metástases')) + '</h3><p class="nr-warning" role="status">' + esc(t(NOTICES[code] || NOTICES.failed) + again) + '</p>';
    host.setAttribute('translate', 'no'); host.hidden = false;
    return {selected:null, clear() { host.replaceChildren(); host.hidden = true; }};
  }
  async function show(options) {
    const {data} = options;
    if (!data || data.schema !== 'neuro-rt/lesions/1' || !Array.isArray(data.lesions) || !data.lesions.length && !data.notice) return null;
    await resources();
    if (options.signal && options.signal.aborted) return null;
    if (!data.lesions.length) return announce(options.host, data.notice);
    return mount({...options, lesions:data.lesions, vessels:data.vessels});
  }
  window.NeuroLesions = {show, aim, t, outline, geometry, section};
}());
