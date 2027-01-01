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

# GUARDA: separada de JS porque as outras telas embutem JS inteiro e têm de continuar iguais. Só WebGL 2.
JS_LUZ = r"""
const R3L_VS=`#version 300 es
in vec3 aPos; in vec3 aNrm; uniform mat4 uMVP; uniform mat3 uNrm; out vec3 vN;
#ifdef SOMBRA
uniform mat4 uLuz; out vec3 vS;
#endif
void main(){
#ifdef SOMBRA
 vS=(uLuz*vec4(aPos+aNrm,1.)).xyz*.5+.5;
#endif
 vN=uNrm*aNrm; gl_Position=uMVP*vec4(aPos,1.); }`;
const R3L_FS=`#version 300 es
precision highp float; precision highp sampler2DShadow;
uniform vec3 uCor; uniform float uAlfa; uniform bool uBorda;
in vec3 vN; out vec4 oCor;
#ifdef OCLUSAO
uniform sampler2D uAO;
#endif
#ifdef SOMBRA
uniform sampler2DShadow uMapa; uniform float uSuave; in vec3 vS;
#endif
void main(){
 vec3 n=normalize(vN); if(n.z<0.) n=-n;
 float ao=1., som=1.;
#ifdef OCLUSAO
 { vec2 t=gl_FragCoord.xy*.5-.5; ivec2 i=ivec2(floor(t)), lim=textureSize(uAO,0)-1; vec2 f=fract(t); float s=0., w=0.;
   for(int k=0;k<4;k++){ ivec2 d=ivec2(k&1,k>>1); vec4 v=texelFetch(uAO,clamp(i+d,ivec2(0),lim),0);
    vec2 g=mix(1.-f,f,vec2(d)); float p=(g.x*g.y+.02)/(1e-4+abs(dot(v.gba,vec3(1.,1./255.,1./65025.))-gl_FragCoord.z));
    s+=v.r*p; w+=p; }
   ao=pow(s/w,.75); }
#endif
#ifdef SOMBRA
 { float a=fract(52.9829189*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))))*6.2831853, s=0.;
   for(int k=0;k<8;k++){ float r=sqrt((float(k)+.5)/8.)*uSuave, t=a+float(k)*2.3999632;
     s+=texture(uMapa,vec3(vS.xy+r*vec2(cos(t),sin(t)),vS.z)); }
   som=mix(1.,s/8.,.42); }
#endif
 vec3 L=normalize(vec3(-.35,.5,1.));
 float d=max(dot(n,L),0.), s=pow(max(dot(n,normalize(L+vec3(0.,0.,1.))),0.),40.);
 float lado=max(dot(n,normalize(vec3(.8,.05,.6))),0.), tras=max(dot(n,normalize(vec3(.25,.75,-.45))),0.);
 vec3 c=uCor*((.26+n.y*.05+lado*.06+tras*.10)*ao+.74*d*mix(1.,som,.8)*mix(1.,ao,.8))+.36*mix(vec3(1.),uCor,.45)*s*som*ao;
 oCor=vec4(min(c,vec3(1.)), uBorda ? clamp(uAlfa*mix(.55,3.2,pow(1.-n.z,2.2)),0.,.85) : uAlfa);
}`;
const R3L_VS_Z=`#version 300 es
in vec3 aPos; uniform mat4 uMVP; void main(){ gl_Position=uMVP*vec4(aPos,1.); }`;
const R3L_FS_Z=`#version 300 es
precision mediump float; void main(){}`;
const R3L_VS_ORLA=`#version 300 es
in vec3 aPos; in vec3 aNrm; uniform mat4 uMVP; uniform mat3 uNrm; uniform vec2 uPasso;
void main(){ vec2 n=(uNrm*aNrm).xy; gl_Position=uMVP*vec4(aPos,1.); gl_Position.xy+=n/max(length(n),1e-4)*uPasso; }`;
const R3L_FS_ORLA=`#version 300 es
precision mediump float; out vec4 o; void main(){ o=vec4(1.,.886,.588,1.); }`;
const R3L_VS_TELA=`#version 300 es
void main(){ gl_Position=vec4(vec2((gl_VertexID&1)*4-1,(gl_VertexID>>1)*4-1),0.,1.); }`;
const R3L_FS_FUNDO=`#version 300 es
precision highp float; uniform vec2 uTela; out vec4 o;
void main(){ vec2 p=gl_FragCoord.xy/uTela-vec2(.5,.54); p.x*=uTela.x/uTela.y;
 float r=fract(52.9829189*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))))-.5;
 o=vec4(mix(vec3(.062,.098,.158),vec3(.012,.02,.036),smoothstep(.05,.95,length(p)))+r/255.,1.); }`;
const R3L_FS_AO=`#version 300 es
precision highp float; uniform highp sampler2D uZ; uniform vec3 uMM; out vec4 o;
vec3 P(ivec2 q){ return vec3(vec2(q)*uMM.xy,-texelFetch(uZ,q,0).r*uMM.z); }
void main(){ const float RAIO=64.; ivec2 q=ivec2(gl_FragCoord.xy), T=textureSize(uZ,0)-1; float z0=texelFetch(uZ,q,0).r;
 if(z0>=1.){ o=vec4(1.); return; }
 vec3 p=P(q), l=p-P(max(q-ivec2(1,0),ivec2(0))), r=P(min(q+ivec2(1,0),T))-p,
      d=p-P(max(q-ivec2(0,1),ivec2(0))), u=P(min(q+ivec2(0,1),T))-p;
 vec3 n=normalize(cross(abs(l.z)<abs(r.z)?l:r, abs(d.z)<abs(u.z)?d:u));
 float a0=fract(52.9829189*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))))*6.2831853, s=0., pr=min(RAIO/uMM.x,96.);
 for(int k=0;k<14;k++){ float t=(float(k)+.5)/14., a=a0+float(k)*5.0832;
  ivec2 e=clamp(q+ivec2(pr*t*vec2(cos(a),sin(a))),ivec2(0),T); if(texelFetch(uZ,e,0).r>=1.) continue;
  vec3 v=P(e)-p; float vv=dot(v,v);
  s+=max(1.-vv/(RAIO*RAIO),0.)*max(dot(v,n)-.03*RAIO*t-.3,0.)/(sqrt(vv)+.02); }
 vec3 e=fract(z0*vec3(1.,255.,65025.));
 o=vec4(clamp(1.-s*3.6/14.,0.,1.),e-vec3(e.yz/255.,0.)); }`;
const R3L_FS_BORRA=`#version 300 es
precision highp float; uniform highp sampler2D uT; uniform ivec2 uD; uniform float uEsc; out vec4 o;
void main(){ ivec2 q=ivec2(gl_FragCoord.xy), T=textureSize(uT,0)-1; vec4 c=texelFetch(uT,q,0); const vec3 K=vec3(1.,1./255.,1./65025.);
 float z=dot(c.gba,K), s=c.r, w=1.;
 for(int k=-3;k<=3;k++){ if(k==0) continue; vec4 v=texelFetch(uT,clamp(q+uD*k,ivec2(0),T),0);
  float g=exp(-float(k*k)*.12)*max(0.,1.-abs(dot(v.gba,K)-z)*uEsc); s+=v.r*g; w+=g; }
 o=vec4(s/w,c.gba); }`;

function r3lSoftware(gl){
 const info=gl.getExtension('WEBGL_debug_renderer_info');
 return /swiftshader|llvmpipe|basic render|software/i.test(info?gl.getParameter(info.UNMASKED_RENDERER_WEBGL):'');
}
function r3lLuz(V){
 const gl=V.gl,LADO=1024,vazio=gl.createVertexArray(),programas=[];
 function programa(vs,fs){
  const p=gl.createProgram(),v=r3gCompilar(gl,gl.VERTEX_SHADER,vs),f=r3gCompilar(gl,gl.FRAGMENT_SHADER,fs);
  if(!v||!f)throw Error('LUZ');
  gl.attachShader(p,v);gl.attachShader(p,f);gl.bindAttribLocation(p,0,'aPos');gl.bindAttribLocation(p,1,'aNrm');gl.linkProgram(p);
  gl.deleteShader(v);gl.deleteShader(f);
  if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error('LUZ');
  const L={};programas.push(p);
  for(let i=gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS)-1;i>=0;i--){const n=gl.getActiveUniform(p,i).name;L[n]=gl.getUniformLocation(p,n);}
  return {p,L};
 }
 const pronto=[],doTipo=i=>{
  const com=t=>t.replace('\n','\n'+(i&1?'#define OCLUSAO\n':'')+(i&2?'#define SOMBRA\n':''));
  return pronto[i]||(pronto[i]=programa(com(R3L_VS),com(R3L_FS)));
 };
 let z,fundo,ao,borra,orla,telas=null,mapa=null;
 function textura(w,h,interno,formato,tipo,filtro){
  const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.texImage2D(gl.TEXTURE_2D,0,interno,w,h,0,formato,tipo,null);
  for(const [q,x] of [['MIN_FILTER',filtro],['MAG_FILTER',filtro],['WRAP_S',gl.CLAMP_TO_EDGE],['WRAP_T',gl.CLAMP_TO_EDGE]])
   gl.texParameteri(gl.TEXTURE_2D,gl['TEXTURE_'+q],x);
  return t;
 }
 function alvo(w,h,deCor,filtro){
  const t=deCor?textura(w,h,gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,filtro):textura(w,h,gl.DEPTH_COMPONENT24,gl.DEPTH_COMPONENT,gl.UNSIGNED_INT,filtro);
  const f=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,f);
  gl.framebufferTexture2D(gl.FRAMEBUFFER,deCor?gl.COLOR_ATTACHMENT0:gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,t,0);
  gl.drawBuffers([deCor?gl.COLOR_ATTACHMENT0:gl.NONE]);
  return {t,f};
 }
 function soltarAlvos(lista){lista.forEach(a=>{gl.deleteTexture(a.t);gl.deleteFramebuffer(a.f);});}
 function usar(P,texturas){
  gl.useProgram(P.p);
  texturas.forEach(([nome,t,i])=>{if(!P.L[nome])return;gl.activeTexture(gl.TEXTURE0+i);gl.bindTexture(gl.TEXTURE_2D,t);gl.uniform1i(P.L[nome],i);});
  gl.activeTexture(gl.TEXTURE0);
 }
 function malha(o){gl.bindVertexArray(o.vao);gl.drawElements(gl.TRIANGLES,o.n,o.tipo,0);}
 function tela(P){gl.bindVertexArray(vazio);gl.disable(gl.DEPTH_TEST);gl.disable(gl.BLEND);gl.drawArrays(gl.TRIANGLES,0,3);}
 function profundidade(lista,matriz){
  gl.enable(gl.DEPTH_TEST);gl.depthMask(true);gl.disable(gl.BLEND);gl.clear(gl.DEPTH_BUFFER_BIT);
  gl.useProgram(z.p);for(const i of lista){gl.uniformMatrix4fv(z.L.uMVP,false,matriz(i));malha(i.object);}
 }
 function oclusao(c){
  const w=Math.max(1,c.w>>1),h=Math.max(1,c.h>>1);
  if(!telas||telas.w!==w||telas.h!==h){
   if(telas)soltarAlvos(telas.lista);
   telas={w,h,lista:[alvo(w,h,false,gl.NEAREST),alvo(w,h,true,gl.NEAREST),alvo(w,h,true,gl.NEAREST)]};
  }
  const [fundura,a,b]=telas.lista,mm=2/c.k,porZ=2*c.size/.7;
  gl.bindFramebuffer(gl.FRAMEBUFFER,fundura.f);gl.viewport(0,0,w,h);profundidade(c.solidas,i=>i.mvp);
  gl.bindFramebuffer(gl.FRAMEBUFFER,a.f);usar(ao,[['uZ',fundura.t,0]]);gl.uniform3f(ao.L.uMM,mm*c.w/w,mm*c.h/h,porZ);tela();
  for(const [de,para,x,y] of [[a,b,1,0],[b,a,0,1]]){
   gl.bindFramebuffer(gl.FRAMEBUFFER,para.f);usar(borra,[['uT',de.t,0]]);
   gl.uniform2i(borra.L.uD,x,y);gl.uniform1f(borra.L.uEsc,porZ/8);tela();
  }
  return a.t;
 }
 function sombra(c){
  if(!mapa){
   mapa=alvo(LADO,LADO,false,gl.LINEAR);gl.bindTexture(gl.TEXTURE_2D,mapa.t);
   gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_COMPARE_MODE,gl.COMPARE_REF_TO_TEXTURE);
  }
  const {r,u,d}=c.eixos,soma=r.map((v,j)=>-.5*v+.62*u[j]+.8*d[j]),n=Math.hypot(...soma),f=soma.map(v=>v/n);
  const base=Math.abs(f[2])>.9?[0,1,0]:[0,0,1],vet=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const x=vet(base,f),lx=Math.hypot(...x),dir=x.map(v=>v/lx),alto=vet(f,dir),k=2/c.size;
  for(const i of c.solidas)i.luz=r3gOrto([...dir,...alto,...f],c.centro.map((v,j)=>v-i.offset[j]),k,k,0,0,k);
  gl.bindFramebuffer(gl.FRAMEBUFFER,mapa.f);gl.viewport(0,0,LADO,LADO);
  gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(1.5,2);profundidade(c.solidas,i=>i.luz);gl.disable(gl.POLYGON_OFFSET_FILL);
 }
 function pintar(c,tipo,texturas,borda){
  const P=doTipo(tipo),L=P.L;usar(P,texturas);
  gl.uniformMatrix3fv(L.uNrm,false,c.normal);gl.uniform1i(L.uBorda,borda?1:0);
  if(L.uSuave)gl.uniform1f(L.uSuave,5/c.size);
  return i=>{
   gl.uniformMatrix4fv(L.uMVP,false,i.mvp);if(L.uLuz)gl.uniformMatrix4fv(L.uLuz,false,i.luz);
   gl.uniform3f(L.uCor,i.object.cor[0]/255,i.object.cor[1]/255,i.object.cor[2]/255);gl.uniform1f(L.uAlfa,i.alpha);
   malha(i.object);
  };
 }
 try{
  z=programa(R3L_VS_Z,R3L_FS_Z);fundo=programa(R3L_VS_TELA,R3L_FS_FUNDO);ao=programa(R3L_VS_TELA,R3L_FS_AO);
  borra=programa(R3L_VS_TELA,R3L_FS_BORRA);orla=programa(R3L_VS_ORLA,R3L_FS_ORLA);doTipo(0);doTipo(1);
 }catch(_){return null;}
 return {
  temSombra(){try{return !!(doTipo(2)&&doTipo(3));}catch(_){return false;}},
  preparar(o){
   o.vao=gl.createVertexArray();gl.bindVertexArray(o.vao);
   [o.vbo,o.nbo].forEach((b,i)=>{gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,3,gl.FLOAT,false,0,0);});
   gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,o.ibo);gl.bindVertexArray(null);
  },
  // GUARDA: sai com o VAO padrão ligado e a profundidade das sólidas na tela, que a linha usa depois.
  desenhar(c){
   const usaAO=c.oclusao&&c.solidas.length>0,usaSombra=c.sombra&&c.solidas.length>0,texturas=[];
   if(usaSombra){sombra(c);texturas.push(['uMapa',mapa.t,2]);}
   if(usaAO)texturas.push(['uAO',oclusao(c),1]);
   gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.viewport(0,0,c.w,c.h);
   usar(fundo,[]);gl.uniform2f(fundo.L.uTela,c.w,c.h);tela();
   if(c.escolhida){
    // GUARDA: vai sem profundidade e antes da própria estrutura, que a cobre; depois dela, pintaria por cima.
    usar(orla,[]);gl.uniformMatrix4fv(orla.L.uMVP,false,c.escolhida.mvp);gl.uniformMatrix3fv(orla.L.uNrm,false,c.normal);
    gl.uniform2f(orla.L.uPasso,2*c.orla/c.w,2*c.orla/c.h);malha(c.escolhida.object);
   }
   gl.enable(gl.DEPTH_TEST);gl.depthMask(true);gl.depthFunc(gl.LESS);gl.disable(gl.CULL_FACE);
   if(c.solidas.length)c.solidas.forEach(pintar(c,(usaAO?1:0)+(usaSombra?2:0),texturas,false));
   if(c.transparentes.length){
    const umaVez=pintar(c,0,[],c.borda);
    // GUARDA: meio milímetro para trás; o miocárdio encosta na cavidade sólida, e a disputa das duas faces vira mancha.
    gl.depthRange(.7/c.size,1);
    gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.depthMask(false);gl.enable(gl.CULL_FACE);
    for(const i of c.transparentes){gl.cullFace(gl.FRONT);umaVez(i);gl.cullFace(gl.BACK);umaVez(i);}
    gl.depthRange(0,1);gl.depthMask(true);gl.disable(gl.BLEND);gl.disable(gl.CULL_FACE);
   }
   gl.bindVertexArray(null);
  },
  soltar(){
   if(telas)soltarAlvos(telas.lista);if(mapa)soltarAlvos([mapa]);
   gl.deleteVertexArray(vazio);programas.forEach(p=>gl.deleteProgram(p));
  }
 };
}
"""
