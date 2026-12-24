# -*- coding: utf-8 -*-

JS = u"""
var R3G_VS = ['attribute vec3 aPos;', 'attribute vec3 aNrm;',
 'uniform mat4 uMVP;', 'uniform mat3 uNrm;', 'uniform mat4 uParaCaixa;',
 'varying vec3 vN;', 'varying vec3 vF;',
 'void main(){', ' vN = uNrm * aNrm;',
 ' vF = (uParaCaixa * vec4(aPos, 1.0)).xyz;',
 ' gl_Position = uMVP * vec4(aPos, 1.0);', '}'].join(' ');
var R3G_FS = ['precision mediump float;', 'uniform vec3 uCor;',
 'uniform float uAlfa;', 'uniform float uCorte;', 'uniform vec3 uMin;',
 'uniform vec3 uMax;', 'uniform float uLiso;',
 'varying vec3 vN;', 'varying vec3 vF;', 'void main(){',
 ' if(uCorte > 0.5){ if(any(lessThan(vF, uMin)) || any(greaterThan(vF, uMax))) discard; }',
 ' if(uLiso > 0.5){ gl_FragColor = vec4(uCor, uAlfa); return; }',
 ' vec3 n = normalize(vN);', ' if(n.z < 0.0) n = -n;',
 ' vec3 L = normalize(vec3(-0.35, 0.5, 1.0));',
 ' vec3 H = normalize(L + vec3(0.0, 0.0, 1.0));',
 ' float d = max(dot(n, L), 0.0);',
 ' float s = pow(max(dot(n, H), 0.0), 40.0);',
 ' vec3 c = uCor * (0.26 + 0.74 * d) + vec3(0.36) * s;',
 ' gl_FragColor = vec4(min(c, vec3(1.0)), uAlfa);', '}'].join(' ');
var R3G_IDENTIDADE = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];

function r3gLerStl(buf){
 if(!buf || buf.byteLength < 84) throw new Error('STL curto');
 var dv = new DataView(buf);
 var T = dv.getUint32(80, true);
 if(84 + 50 * T !== buf.byteLength) throw new Error('STL de tamanho errado');
 var cap = 1024; while(cap < T * 6) cap *= 2;
 var mask = cap - 1, tab = new Int32Array(cap);
 for(var q = 0; q < cap; q++) tab[q] = -1;
 var bits = new Uint32Array(T * 9), pos = new Float32Array(T * 9);
 var idx = new Uint32Array(T * 3), nv = 0;
 var lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
 for(var t = 0; t < T; t++){
  for(var k = 0; k < 3; k++){
   var o = 84 + 50 * t + 12 + 12 * k;
   var a = dv.getUint32(o, true), b = dv.getUint32(o + 4, true),
       c = dv.getUint32(o + 8, true);
   var h = (Math.imul(a, 73856093) ^ Math.imul(b, 19349663)
            ^ Math.imul(c, 83492791)) & mask;
   var j = tab[h];
   while(j >= 0 && !(bits[3*j] === a && bits[3*j+1] === b && bits[3*j+2] === c)){
    h = (h + 1) & mask; j = tab[h];
   }
   if(j < 0){
    j = nv++; tab[h] = j;
    bits[3*j] = a; bits[3*j+1] = b; bits[3*j+2] = c;
    for(var e = 0; e < 3; e++){
     var x = dv.getFloat32(o + 4 * e, true);
     pos[3*j+e] = x;
     if(x < lo[e]) lo[e] = x;
     if(x > hi[e]) hi[e] = x;
    }
   }
   idx[3*t+k] = j;
  }
 }
 pos = pos.slice(0, nv * 3);
 var nrm = r3gNormais(pos,idx);
 var centro = T ? [(lo[0]+hi[0])/2, (lo[1]+hi[1])/2, (lo[2]+hi[2])/2] : [0, 0, 0];
 return {pos: pos, nrm: nrm, idx: idx, nv: nv, T: T, lo: lo, hi: hi, centro: centro};
}

function r3gNormais(pos,idx){
 var nv=pos.length/3,T=idx.length/3,nrm = new Float32Array(nv * 3);
 for(var f = 0; f < T; f++){
  var i0 = 3*idx[3*f], i1 = 3*idx[3*f+1], i2 = 3*idx[3*f+2];
  var ux = pos[i1] - pos[i0], uy = pos[i1+1] - pos[i0+1], uz = pos[i1+2] - pos[i0+2];
  var vx = pos[i2] - pos[i0], vy = pos[i2+1] - pos[i0+1], vz = pos[i2+2] - pos[i0+2];
  var nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
  nrm[i0] += nx; nrm[i0+1] += ny; nrm[i0+2] += nz;
  nrm[i1] += nx; nrm[i1+1] += ny; nrm[i1+2] += nz;
  nrm[i2] += nx; nrm[i2+1] += ny; nrm[i2+2] += nz;
 }
 for(var v = 0; v < nv; v++){
  var l = Math.sqrt(nrm[3*v]*nrm[3*v] + nrm[3*v+1]*nrm[3*v+1] + nrm[3*v+2]*nrm[3*v+2]);
  if(l > 1e-12){ nrm[3*v] /= l; nrm[3*v+1] /= l; nrm[3*v+2] /= l }
  else { nrm[3*v] = 0; nrm[3*v+1] = 0; nrm[3*v+2] = 1 }
 }
 return nrm;
}

function r3gMalhaDe(pos, nrm, idx, linhas){
 var p = new Float32Array(pos), n = new Float32Array(nrm), i = new Uint32Array(idx);
 return {pos: p, nrm: n, idx: i, nv: p.length / 3, T: linhas ? 0 : i.length / 3,
         linhas: !!linhas, centro: [0, 0, 0]};
}

function r3gCompilar(gl, tipo, fonte){
 var s = gl.createShader(tipo);
 gl.shaderSource(s, fonte); gl.compileShader(s);
 if(!gl.getShaderParameter(s, gl.COMPILE_STATUS)) return null;
 return s;
}
function r3gPrograma(V, gl){
 var vs = r3gCompilar(gl, gl.VERTEX_SHADER, R3G_VS);
 var fs = r3gCompilar(gl, gl.FRAGMENT_SHADER, R3G_FS);
 if(!vs || !fs) return 'o WebGL deste navegador não compilou o sombreador';
 var p = gl.createProgram();
 gl.attachShader(p, vs); gl.attachShader(p, fs); gl.linkProgram(p);
 if(!gl.getProgramParameter(p, gl.LINK_STATUS))
  return 'o WebGL deste navegador não ligou o sombreador';
 V.gl = gl; V.prog = p; V.loc = {};
 V.u32 = gl.getExtension('OES_element_index_uint');
 ['aPos', 'aNrm'].forEach(function(n){ V.loc[n] = gl.getAttribLocation(p, n) });
 ['uMVP', 'uNrm', 'uParaCaixa', 'uCor', 'uAlfa', 'uCorte', 'uMin', 'uMax',
  'uLiso'].forEach(function(n){ V.loc[n] = gl.getUniformLocation(p, n) });
 return '';
}

function r3gAjustar(c){
 var r = c.getBoundingClientRect(), d = window.devicePixelRatio || 1;
 var w = Math.max(80, Math.round(r.width * d)), h = Math.max(80, Math.round(r.height * d));
 if(c.width !== w || c.height !== h){ c.width = w; c.height = h }
}

function r3gSubirEm(V, m, cor){
 var gl = V.gl; if(!gl) return null;
 var o = {n: 0, tipo: null, cor: cor || [170, 170, 170], centro: m.centro,
          linhas: !!m.linhas, lo: m.lo, hi: m.hi};
 var pos = m.pos, nrm = m.nrm, n = m.linhas ? m.idx.length : m.T * 3;
 if(m.nv > 65535 && !V.u32){
  pos = new Float32Array(n * 3); nrm = new Float32Array(n * 3);
  for(var i = 0; i < n; i++){
   var v = m.idx[i];
   for(var e = 0; e < 3; e++){ pos[3*i+e] = m.pos[3*v+e]; nrm[3*i+e] = m.nrm[3*v+e] }
  }
  o.n = n;
 } else {
  o.ibo = gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, o.ibo);
  if(m.nv <= 65535){
   gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(m.idx), gl.STATIC_DRAW);
   o.tipo = gl.UNSIGNED_SHORT;
  } else {
   gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, m.idx, gl.STATIC_DRAW);
   o.tipo = gl.UNSIGNED_INT;
  }
  o.n = n;
 }
 o.vbo = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, o.vbo);
 gl.bufferData(gl.ARRAY_BUFFER, pos, gl.STATIC_DRAW);
 o.nbo = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, o.nbo);
 gl.bufferData(gl.ARRAY_BUFFER, nrm, gl.STATIC_DRAW);
 return o;
}
function r3gSoltarObj(V, o){
 var gl = V.gl; if(!o || !gl) return;
 [o.vbo, o.nbo, o.ibo].forEach(function(b){ if(b) gl.deleteBuffer(b) });
}

function r3gUmEm(V, o, alfa){
 var gl = V.gl, L = V.loc;
 gl.bindBuffer(gl.ARRAY_BUFFER, o.vbo);
 gl.vertexAttribPointer(L.aPos, 3, gl.FLOAT, false, 0, 0);
 gl.bindBuffer(gl.ARRAY_BUFFER, o.nbo);
 gl.vertexAttribPointer(L.aNrm, 3, gl.FLOAT, false, 0, 0);
 gl.uniform3f(L.uCor, o.cor[0] / 255, o.cor[1] / 255, o.cor[2] / 255);
 gl.uniform1f(L.uAlfa, alfa);
 var modo = o.linhas ? gl.LINES : gl.TRIANGLES;
 if(o.tipo){
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, o.ibo);
  gl.drawElements(modo, o.n, o.tipo, 0);
 } else {
  gl.drawArrays(modo, 0, o.n);
 }
}
// GUARDA: translúcido sem escrever profundidade, a face de trás antes da da frente.
function r3gTranslucidoEm(V, o, alfa){
 var gl = V.gl;
 if(alfa <= 0.005) return;
 gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
 gl.depthMask(false); gl.enable(gl.CULL_FACE);
 gl.cullFace(gl.FRONT); r3gUmEm(V, o, alfa);
 gl.cullFace(gl.BACK); r3gUmEm(V, o, alfa);
 gl.depthMask(true); gl.disable(gl.CULL_FACE);
}

function r3gCamera(V, mvp, nrm){
 var gl = V.gl, L = V.loc;
 gl.uniformMatrix4fv(L.uMVP, false, mvp);
 gl.uniformMatrix3fv(L.uNrm, false, nrm);
}
function r3gCorte(V, paraCaixa, lo, hi){
 var gl = V.gl, L = V.loc;
 gl.uniform1f(L.uCorte, paraCaixa ? 1 : 0);
 gl.uniformMatrix4fv(L.uParaCaixa, false, paraCaixa || R3G_IDENTIDADE);
 lo = lo || [0, 0, 0]; hi = hi || [1, 1, 1];
 gl.uniform3f(L.uMin, lo[0], lo[1], lo[2]);
 gl.uniform3f(L.uMax, hi[0], hi[1], hi[2]);
}
function r3gLiso(V, liso){ V.gl.uniform1f(V.loc.uLiso, liso ? 1 : 0) }

function r3gColunas(linhas){
 return [linhas[0], linhas[4], linhas[8], linhas[12],
         linhas[1], linhas[5], linhas[9], linhas[13],
         linhas[2], linhas[6], linhas[10], linhas[14],
         linhas[3], linhas[7], linhas[11], linhas[15]];
}
// GUARDA: câmera ortográfica; as linhas de M são a direita, o alto e a frente da tela no LPS.
function r3gOrto(M, centro, ex, ey, dx, dy, prof){
 var c = centro, l = [];
 var t0 = M[0]*c[0] + M[1]*c[1] + M[2]*c[2];
 var t1 = M[3]*c[0] + M[4]*c[1] + M[5]*c[2];
 var t2 = M[6]*c[0] + M[7]*c[1] + M[8]*c[2];
 l = [ex*M[0], ex*M[1], ex*M[2], dx - ex*t0,
      ey*M[3], ey*M[4], ey*M[5], dy - ey*t1,
      -prof*M[6], -prof*M[7], -prof*M[8], prof*t2,
      0, 0, 0, 1];
 return r3gColunas(l);
}
function r3gNrmDe(M){ return [M[0], M[3], M[6], M[1], M[4], M[7], M[2], M[5], M[8]] }
function r3gM4mul(a, b){
 var o = [];
 for(var c = 0; c < 4; c++) for(var r = 0; r < 4; r++){
  var s = 0; for(var k = 0; k < 4; k++) s += a[k*4 + r] * b[c*4 + k]; o[c*4 + r] = s }
 return o;
}
function r3gM4base(X, Y, Z, T){
 return [X[0], X[1], X[2], 0, Y[0], Y[1], Y[2], 0, Z[0], Z[1], Z[2], 0, T[0], T[1], T[2], 1];
}
function r3gVista(r, u, f, olho){
 var z = [-f[0], -f[1], -f[2]];
 function pe(a, b){ return a[0]*b[0] + a[1]*b[1] + a[2]*b[2] }
 return [r[0], u[0], z[0], 0, r[1], u[1], z[1], 0, r[2], u[2], z[2], 0,
         -pe(r, olho), -pe(u, olho), -pe(z, olho), 1];
}
function r3gPersp(fov, asp, perto, longe){
 var f = 1 / Math.tan(fov / 2);
 return [f / asp, 0, 0, 0, 0, f, 0, 0, 0, 0, (longe + perto) / (perto - longe), -1,
         0, 0, 2 * longe * perto / (perto - longe), 0];
}
function r3gNrmV(A){ return [A[0], A[1], A[2], A[4], A[5], A[6], A[8], A[9], A[10]] }

// Contorno: a borda da projeção de cada estrutura, na cor dela. Cada uma é pintada sozinha
// numa textura e só a borda vai à tela, então uma estrutura não esconde a outra.
var R3G_BORDA_VS = ['attribute vec2 aPos;', 'varying vec2 vT;',
 'void main(){ vT = aPos * 0.5 + 0.5; gl_Position = vec4(aPos, 0.0, 1.0); }'].join(' ');
var R3G_BORDA_FS = ['precision highp float;', 'uniform sampler2D uTex;', 'uniform vec2 uRaio;',
 'uniform vec3 uCor;', 'uniform float uAlfa;', 'varying vec2 vT;', 'void main(){',
 ' float s = texture2D(uTex, vT).r;',
 ' for(int i = 0; i < 12; i++){', '  float t = float(i) * 0.5235988;',
 '  vec2 d = vec2(cos(t), sin(t)) * uRaio;',
 '  s += texture2D(uTex, vT + d).r + texture2D(uTex, vT + d * 0.55).r;', ' }',
 ' float b = uAlfa * smoothstep(0.1, 0.65, 1.0 - abs(2.0 * s / 25.0 - 1.0));',
 ' if(b < 0.004) discard;',
 ' gl_FragColor = vec4(uCor * b, b);', '}'].join(' ');
// Fenda mais estreita que uns poucos pixels da tela conta como parte da estrutura; sem isso sairia como
// um risco solto dentro do contorno. Primeiro alarga, depois estreita o mesmo tanto (uFora = 0 e 1).
var R3G_FENDA_FS = ['precision highp float;', 'uniform sampler2D uTex;', 'uniform vec2 uRaio;', 'uniform float uFora;',
 'varying vec2 vT;', 'float v(vec2 d){ return abs(uFora - texture2D(uTex, vT + d).r); }', 'void main(){',
 ' float s = v(vec2(0.0));',
 ' for(int i = 0; i < 16; i++){', '  float t = float(i) * 0.3926991;',
 '  vec2 d = vec2(cos(t), sin(t)) * uRaio;', '  s = max(s, max(v(d), v(d * 0.5)));', ' }',
 ' gl_FragColor = vec4(abs(uFora - s));', '}'].join(' ');
var R3G_N3 = [1, 0, 0, 0, 1, 0, 0, 0, 1];

function r3gProgramaDeTela(V, fonte, nomes){
 var gl = V.gl, vs = r3gCompilar(gl, gl.VERTEX_SHADER, R3G_BORDA_VS), fs = r3gCompilar(gl, gl.FRAGMENT_SHADER, fonte);
 if(!vs || !fs) return null;
 var p = gl.createProgram(), loc = {};
 gl.attachShader(p, vs); gl.attachShader(p, fs);
 // GUARDA: a posição fica no mesmo índice do outro programa; o vetor dela já está ligado.
 gl.bindAttribLocation(p, V.loc.aPos, 'aPos'); gl.linkProgram(p);
 if(!gl.getProgramParameter(p, gl.LINK_STATUS)) return null;
 nomes.forEach(function(n){ loc[n] = gl.getUniformLocation(p, n) });
 return {prog: p, loc: loc};
}
function r3gBorda(V, w, h){
 var gl = V.gl, B = V.borda;
 if(B === undefined){
  V.borda = null;
  var borda = r3gProgramaDeTela(V, R3G_BORDA_FS, ['uTex', 'uRaio', 'uCor', 'uAlfa']),
      fenda = r3gProgramaDeTela(V, R3G_FENDA_FS, ['uTex', 'uRaio', 'uFora']);
  if(!borda || !fenda) return null;
  B = V.borda = {borda: borda, fenda: fenda, w: 0, h: 0, vbo: gl.createBuffer(),
   telas: [0, 1].map(function(){ return {tex: gl.createTexture(), fb: gl.createFramebuffer()} })};
  gl.bindBuffer(gl.ARRAY_BUFFER, B.vbo);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
 }
 if(!B || (B.w === w && B.h === h)) return B;
 var ok = B.telas.every(function(tela){
  gl.bindTexture(gl.TEXTURE_2D, tela.tex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
  [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
   [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]].forEach(function(q){
   gl.texParameteri(gl.TEXTURE_2D, q[0], q[1]) });
  gl.bindFramebuffer(gl.FRAMEBUFFER, tela.fb);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tela.tex, 0);
  return gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
 });
 gl.bindFramebuffer(gl.FRAMEBUFFER, null);
 if(!ok) return null;
 B.w = w; B.h = h;
 return B;
}
function r3gSoltarBorda(V){
 var gl = V.gl, B = V.borda; if(!gl) return;
 if(B){
  B.telas.forEach(function(tela){ gl.deleteTexture(tela.tex); gl.deleteFramebuffer(tela.fb) });
  gl.deleteBuffer(B.vbo); gl.deleteProgram(B.borda.prog); gl.deleteProgram(B.fenda.prog);
 }
 if(V.fita) gl.deleteBuffer(V.fita);
 V.borda = undefined; V.fita = null;
}
// Retângulo da tela, em pixels, que cobre a caixa lo-hi da estrutura.
function r3gRetangulo(mvp, lo, hi, w, h, folga){
 if(!lo || !hi) return [0, 0, w, h];
 var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
 for(var k = 0; k < 8; k++){
  var a = k & 1 ? hi[0] : lo[0], b = k & 2 ? hi[1] : lo[1], c = k & 4 ? hi[2] : lo[2];
  var q = mvp[3]*a + mvp[7]*b + mvp[11]*c + mvp[15];
  if(!(q > 1e-6)) return [0, 0, w, h];
  var x = ((mvp[0]*a + mvp[4]*b + mvp[8]*c + mvp[12]) / q * 0.5 + 0.5) * w,
      y = ((mvp[1]*a + mvp[5]*b + mvp[9]*c + mvp[13]) / q * 0.5 + 0.5) * h;
  if(x < x0) x0 = x; if(x > x1) x1 = x; if(y < y0) y0 = y; if(y > y1) y1 = y;
 }
 x0 = Math.max(0, Math.floor(x0 - folga)); y0 = Math.max(0, Math.floor(y0 - folga));
 x1 = Math.min(w, Math.ceil(x1 + folga)); y1 = Math.min(h, Math.ceil(y1 + folga));
 return (x1 > x0 && y1 > y0) ? [x0, y0, x1 - x0, y1 - y0] : null;
}
// `raio` é a espessura do traço em pixels da tela. Devolve false quando o navegador não aceita a textura.
function r3gContorno(V, o, mvp, alfa, raio, lo, hi){
 var gl = V.gl, w = gl.drawingBufferWidth, h = gl.drawingBufferHeight, B = r3gBorda(V, w, h);
 if(!B) return false;
 if(alfa <= 0.005 || !o || !o.n) return true;
 // GUARDA: cada passada lê além do que pinta; a limpeza cobre essa sobra, senão acharia a estrutura anterior.
 var fenda = 3 * raio, F = B.fenda, P = B.borda, cor = o.cor;
 var area = [2 * raio + 2 * fenda + 7, 2 * raio + fenda + 5, 2 * raio + 3, raio + 1].map(function(folga){
  return r3gRetangulo(mvp, lo, hi, w, h, folga) });
 if(area.indexOf(null) >= 0) return true;
 function recortar(i){ gl.scissor(area[i][0], area[i][1], area[i][2], area[i][3]) }
 gl.enable(gl.SCISSOR_TEST); recortar(0);
 gl.bindFramebuffer(gl.FRAMEBUFFER, B.telas[0].fb);
 gl.disable(gl.DEPTH_TEST); gl.disable(gl.BLEND); gl.disable(gl.CULL_FACE);
 gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
 gl.useProgram(V.prog); r3gCamera(V, mvp, R3G_N3); r3gLiso(V, true);
 o.cor = [255, 255, 255]; r3gUmEm(V, o, 1); o.cor = cor;
 gl.activeTexture(gl.TEXTURE0); gl.bindBuffer(gl.ARRAY_BUFFER, B.vbo);
 gl.vertexAttribPointer(V.loc.aPos, 2, gl.FLOAT, false, 0, 0);
 gl.useProgram(F.prog); gl.uniform1i(F.loc.uTex, 0); gl.uniform2f(F.loc.uRaio, fenda / w, fenda / h);
 [1, 0].forEach(function(destino, fora){
  gl.bindFramebuffer(gl.FRAMEBUFFER, B.telas[destino].fb); recortar(fora + 1);
  gl.bindTexture(gl.TEXTURE_2D, B.telas[1 - destino].tex); gl.uniform1f(F.loc.uFora, fora);
  gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
 });
 gl.bindFramebuffer(gl.FRAMEBUFFER, null); recortar(3);
 gl.useProgram(P.prog); gl.bindTexture(gl.TEXTURE_2D, B.telas[0].tex);
 gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
 gl.uniform1i(P.loc.uTex, 0); gl.uniform2f(P.loc.uRaio, raio / w, raio / h);
 gl.uniform3f(P.loc.uCor, cor[0] / 255, cor[1] / 255, cor[2] / 255); gl.uniform1f(P.loc.uAlfa, alfa);
 gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
 gl.bindTexture(gl.TEXTURE_2D, null);
 gl.disable(gl.BLEND); gl.disable(gl.SCISSOR_TEST);
 gl.useProgram(V.prog); r3gLiso(V, false);
 return true;
}
// Linha de espessura fixa na tela. O WebGL só garante 1 pixel, então a fita é montada a cada
// quadro: um retângulo por trecho e um disco por ponto, sem falha nas curvas fechadas.
// `traco` desenha uma sim, uma não, a cada tantos pontos.
function r3gFita(mvp, pts, w, h, meia, traco){
 var n = pts.length / 3, p = new Float32Array(n * 3), L = 10, k = 0;
 for(var i = 0; i < n; i++){
  var a = pts[3*i], b = pts[3*i+1], c = pts[3*i+2], q = mvp[3]*a + mvp[7]*b + mvp[11]*c + mvp[15] || 1;
  p[3*i] = (mvp[0]*a + mvp[4]*b + mvp[8]*c + mvp[12]) / q;
  p[3*i+1] = (mvp[1]*a + mvp[5]*b + mvp[9]*c + mvp[13]) / q;
  p[3*i+2] = (mvp[2]*a + mvp[6]*b + mvp[10]*c + mvp[14]) / q;
 }
 var d = new Float32Array((n - 1) * 18 + n * L * 9), sx = 2 * meia / w, sy = 2 * meia / h;
 function ponto(j, u, v){ d[k++] = p[3*j] + u * sx; d[k++] = p[3*j+1] + v * sy; d[k++] = p[3*j+2] }
 function pula(j){ return traco && Math.floor(j / traco) % 2 === 1 }
 for(var s = 0; s < n - 1; s++){
  if(pula(s) || pula(s + 1)) continue;
  var ex = (p[3*s+3] - p[3*s]) * w, ey = (p[3*s+4] - p[3*s+1]) * h, l = Math.sqrt(ex*ex + ey*ey);
  if(l < 1e-6) continue;
  var u = -ey / l, v = ex / l;
  ponto(s, u, v); ponto(s, -u, -v); ponto(s+1, u, v);
  ponto(s+1, u, v); ponto(s, -u, -v); ponto(s+1, -u, -v);
 }
 for(var j = 0; j < n; j++) for(var g = 0; g < L && !pula(j); g++){
  var t0 = g * 2 * Math.PI / L, t1 = (g + 1) * 2 * Math.PI / L;
  ponto(j, 0, 0); ponto(j, Math.cos(t0), Math.sin(t0)); ponto(j, Math.cos(t1), Math.sin(t1));
 }
 return d.subarray(0, k);
}
function r3gLinha(V, pts, mvp, px, cor, traco){
 var gl = V.gl, d = r3gFita(mvp, pts, gl.drawingBufferWidth, gl.drawingBufferHeight, px / 2, traco);
 if(!V.fita) V.fita = gl.createBuffer();
 gl.bindBuffer(gl.ARRAY_BUFFER, V.fita);
 gl.bufferData(gl.ARRAY_BUFFER, d, gl.STREAM_DRAW);
 r3gCamera(V, R3G_IDENTIDADE, R3G_N3); r3gLiso(V, true);
 gl.vertexAttribPointer(V.loc.aPos, 3, gl.FLOAT, false, 0, 0);
 gl.vertexAttribPointer(V.loc.aNrm, 3, gl.FLOAT, false, 0, 0);
 gl.uniform3f(V.loc.uCor, cor[0] / 255, cor[1] / 255, cor[2] / 255);
 gl.uniform1f(V.loc.uAlfa, 1);
 gl.drawArrays(gl.TRIANGLES, 0, d.length / 3);
 r3gLiso(V, false);
}
"""
