/* Puxar o contorno em 3D: a borda anda com o ponteiro e os cortes vizinhos acompanham, com a força toda no centro do círculo e nenhuma na borda dele.
   A mesma conta de app/radai_deformar.py, em mm, para arrasto num plano da grade. Volume em (z*ny + y)*nx + x. */
(function () {
  'use strict';
  // GUARDA: acima de 0,98 do raio num passo só, que é 2 sobre a maior inclinação da curva, o contorno se dobra sobre si mesmo.
  const PASSO_DO_RAIO = 0.3, PRECISAO_MM = 1e-3, FOLGA = 2, LONGE = 1e12;

  /* A força a rho raios do centro: cosseno à quarta. Metade a 0,36 do raio, menos de um centésimo a 0,8, e sem bico no centro. */
  const peso = (rho) => (0.5 * (1 + Math.cos(Math.PI * rho))) ** 2;
  /* Quanto ela muda por mm na direção do arrasto, para quem está y mm adiante do centro. */
  const inclina = (rho, y, R) => -0.5 * Math.PI * Math.sin(Math.PI * rho) * (1 + Math.cos(Math.PI * rho)) * y / (R * R * Math.max(rho, 1e-9));

  /* Distância em mm de cada voxel ao mais próximo com valor igual a alvo. Exata, um eixo por vez. */
  function distancia(d, alvo, t, sp) {
    const n = d.length, f = new Float64Array(n), maior = Math.max(...t), v = new Int32Array(maior), z = new Float64Array(maior + 1), g = new Float64Array(maior);
    for (let i = 0; i < n; i++) f[i] = d[i] === alvo ? 0 : LONGE;
    const passo = [1, t[0], t[0] * t[1]];
    for (let e = 0; e < 3; e++) {
      const m = t[e], s = passo[e], q = sp[e] * sp[e], [a, b] = [0, 1, 2].filter((k) => k !== e);
      if (m < 2) continue;
      for (let j = 0; j < t[b]; j++) for (let i = 0; i < t[a]; i++) {
        const o = i * passo[a] + j * passo[b];
        let k = 0; v[0] = 0; z[0] = -Infinity; z[1] = Infinity;
        for (let c = 0; c < m; c++) g[c] = f[o + c * s];
        for (let c = 1; c < m; c++) {
          let x;
          do { const r = v[k]; x = (g[c] - g[r] + q * (c * c - r * r)) / (2 * q * (c - r)); } while (x <= z[k] && --k >= 0);
          k++; v[k] = c; z[k] = x; z[k + 1] = Infinity;
        }
        for (let c = 0, r = 0; c < m; c++) { while (z[r + 1] < c) r++; f[o + c * s] = q * (c - v[r]) ** 2 + g[v[r]]; }
      }
    }
    for (let i = 0; i < n; i++) f[i] = Math.sqrt(f[i]);
    return f;
  }

  /* Um arrasto. O resultado depende só do ponto de partida e de onde o ponteiro está agora.
     mascara: Uint8Array, sem mudar durante o arrasto; dim e sp em x, y, z; centro em índice, com fração; eixo: o fixo do plano. */
  class Puxao {
    constructor(mascara, dim, sp, centro, eixo, raio, alcance) {
      Object.assign(this, { m: mascara, dim, sp, eixo, raio, alcance, centro: centro.map((c, i) => c * sp[i]), campo: null });
      [this.a, this.b] = [0, 1, 2].filter((k) => k !== eixo);
    }

    caixa(andou) {
      const baixo = [0, 0, 0], alto = [0, 0, 0];
      for (let k = 0; k < 3; k++) {
        const meia = k === this.eixo ? this.alcance : this.raio;
        baixo[k] = Math.floor((this.centro[k] + Math.min(andou[k], 0) - meia) / this.sp[k]) - FOLGA;
        alto[k] = Math.ceil((this.centro[k] + Math.max(andou[k], 0) + meia) / this.sp[k]) + FOLGA + 1;
      }
      if (!this.alcance) { const c = Math.round(this.centro[this.eixo] / this.sp[this.eixo]); baixo[this.eixo] = c; alto[this.eixo] = c + 1; }
      return this.caber(baixo, alto);
    }

    caber(baixo, alto) { const c = (v, k) => Math.max(0, Math.min(this.dim[k], v)); return [baixo.map(c), alto.map((v, k) => Math.max(c(v, k), c(baixo[k], k)))]; }

    /* A borda do contorno está dentro do círculo? */
    toca() {
      const [p, q] = this.caixa([0, 0, 0]), [nx, ny] = this.dim; let tem = false, falta = false;
      for (let z = p[2]; z < q[2]; z++) for (let y = p[1]; y < q[1]; y++) for (let x = p[0]; x < q[0]; x++) {
        const r = [x * this.sp[0] - this.centro[0], y * this.sp[1] - this.centro[1], z * this.sp[2] - this.centro[2]], n = r[this.eixo];
        if ((r[this.a] ** 2 + r[this.b] ** 2) / this.raio ** 2 + (this.alcance ? (n / this.alcance) ** 2 : 0) >= 1) continue;
        if (this.m[(z * ny + y) * nx + x]) tem = true; else falta = true;
        if (tem && falta) return true;
      }
      return false;
    }

    preparar(p, q, dir) {
      if (this.campo && p.every((v, k) => v >= this.p[k]) && q.every((v, k) => v <= this.q[k])) return;
      if (this.campo) { p = p.map((v, k) => Math.min(v, this.p[k])); q = q.map((v, k) => Math.max(v, this.q[k])); }
      // Sobra para onde o ponteiro vai: sem ela o campo seria refeito a cada movimento.
      const sobra = dir.map((d, k) => Math.round(d * this.raio / 2 / this.sp[k]));
      [p, q] = this.caber(p.map((v, k) => v + Math.min(sobra[k], 0)), q.map((v, k) => v + Math.max(sobra[k], 0)));
      const t = q.map((v, k) => v - p[k]), d = new Uint8Array(t[0] * t[1] * t[2]), [nx, ny] = this.dim;
      for (let z = 0, i = 0; z < t[2]; z++) for (let y = 0; y < t[1]; y++, i += t[0]) { const o = ((z + p[2]) * ny + y + p[1]) * nx + p[0]; d.set(this.m.subarray(o, o + t[0]), i); }
      const fora = distancia(d, 0, t, this.sp), dentro = distancia(d, 1, t, this.sp);
      for (let i = 0; i < fora.length; i++) fora[i] -= dentro[i];
      Object.assign(this, { campo: fora, p, q, t });
    }

    /* Valor do campo num ponto da caixa dele, entre os oito vizinhos. */
    valor(x, y, z) {
      const [tx, ty, tz] = this.t, f = this.campo;
      x = Math.max(0, Math.min(tx - 1, x)); y = Math.max(0, Math.min(ty - 1, y)); z = Math.max(0, Math.min(tz - 1, z));
      const i = Math.min(Math.floor(x), Math.max(tx - 2, 0)), j = Math.min(Math.floor(y), Math.max(ty - 2, 0)), k = Math.min(Math.floor(z), Math.max(tz - 2, 0));
      const a = x - i, b = y - j, c = z - k, dx = tx > 1 ? 1 : 0, dy = ty > 1 ? tx : 0, dz = tz > 1 ? tx * ty : 0, o = (k * ty + j) * tx + i;
      const l = (p) => f[p] * (1 - a) + f[p + dx] * a;
      return (l(o) * (1 - b) + l(o + dy) * b) * (1 - c) + (l(o + dz) * (1 - b) + l(o + dy + dz) * b) * c;
    }

    /* O arrasto até destino (índice com fração): direção, tamanho e passos. null se o ponteiro não saiu do lugar. */
    rumo(destino) {
      const andou = destino.map((d, k) => k === this.eixo ? 0 : d * this.sp[k] - this.centro[k]), total = Math.hypot(...andou), passos = Math.max(1, Math.ceil(total / (PASSO_DO_RAIO * this.raio)));
      return total < 1e-6 ? null : { andou, total, dir: andou.map((v) => v / total), passos, tam: total / passos };
    }

    /* De um ponto a a, b mm do centro no plano e n mm na normal: o quanto está de lado, em raios ao quadrado. */
    lado(a, b, n, adiante) { return Math.max(a * a + b * b - adiante * adiante, 0) / (this.raio * this.raio) + (this.alcance ? (n / this.alcance) ** 2 : 0); }

    /* O arrasto alcança este ponto? A até um raio da linha entre a partida e o ponteiro. */
    alcanca(adiante, lado, total) { return lado + ((adiante - Math.max(0, Math.min(total, adiante))) / this.raio) ** 2 < 1; }

    /* Onde o ponto está, em relação ao centro do círculo, quando os dois vão a meio do passo; meio é metade do passo, negativa para voltar.
       GUARDA: a força é a desse lugar. Medida na partida, puxar e devolver não deixaria o contorno onde estava. */
    noMeio(y, lado, meio) {
      const R = this.raio; let m = y;
      for (let v = 0; v < 8; v++) {
        const rho = Math.sqrt(Math.min(lado + (m / R) ** 2, 1)), erro = (m - meio * peso(rho) - y) / (1 - meio * inclina(rho, m, R));
        m -= erro; if (Math.abs(erro) < PRECISAO_MM) break;
      }
      return m;
    }

    /* Quantos mm anda, na direção do arrasto, o ponto que estava em adiante. */
    anda(adiante, lado, passos, tam) {
      let andou = 0; for (let i = 0; i < passos; i++) { const y = adiante + andou - (i + 0.5) * tam; andou += 2 * (this.noMeio(y, lado, tam / 2) - y); }
      return andou;
    }

    /* Onde estava, na direção do arrasto, o ponto que hoje está em adiante. */
    origem(adiante, lado, passos, tam) {
      for (let i = passos - 1; i >= 0; i--) { const y = adiante - (i + 0.5) * tam; adiante += 2 * (this.noMeio(y, lado, -tam / 2) - y); }
      return adiante;
    }

    /* Quanto volume o voxel vira depois do arrasto. */
    cresce(adiante, lado, passos, tam) {
      const R = this.raio; let c = 1;
      for (let i = 0; i < passos; i++) {
        const y = adiante - (i + 0.5) * tam, m = this.noMeio(y, lado, tam / 2), a = tam / 2 * inclina(Math.sqrt(Math.min(lado + (m / R) ** 2, 1)), m, R);
        c *= (1 + a) / (1 - a); adiante += 2 * (m - y);
      }
      return c;
    }

    /* [índice no volume, valor novo, …] só dos voxels que mudam, com o ponteiro em destino (índice com fração). */
    ate(destino) {
      const { sp, eixo, a, b, m } = this, [nx, ny] = this.dim, mudam = [], rumo = this.rumo(destino); if (!rumo) return mudam;
      const { andou, total, dir, passos, tam } = rumo, [p, q] = this.caixa(andou);
      if (p.some((v, k) => v >= q[k])) return mudam;
      this.preparar(p, q, dir);
      const folga = Math.hypot(...sp), menor = Math.min(...sp);
      const nc = q[eixo] - p[eixo], previsto = new Float64Array(nc), quantos = new Int32Array(nc), borda = Array.from({ length: nc }, () => []), novo = new Map();
      for (let z = p[2]; z < q[2]; z++) for (let y = p[1]; y < q[1]; y++) for (let x = p[0]; x < q[0]; x++) {
        const r = [x * sp[0] - this.centro[0], y * sp[1] - this.centro[1], z * sp[2] - this.centro[2]];
        const adiante = r[a] * dir[a] + r[b] * dir[b], lado = this.lado(r[a], r[b], r[eixo], adiante); if (!this.alcanca(adiante, lado, total)) continue;
        const i = (z * ny + y) * nx + x, corte = [x, y, z][eixo] - p[eixo], lx = x - this.p[0], ly = y - this.p[1], lz = z - this.p[2], aqui = this.campo[(lz * this.t[1] + ly) * this.t[0] + lx];
        let fica = aqui > 0;
        if (fica) previsto[corte] += this.cresce(adiante, lado, passos, tam);
        // Mais fundo do que isto, nenhum dos oito vizinhos do ponto de origem está do outro lado da borda.
        if (Math.abs(aqui) <= total * peso(Math.sqrt(Math.min(lado, 1))) + folga) {
          const volta = adiante - this.origem(adiante, lado, passos, tam);
          const v = this.valor(lx - volta * dir[0] / sp[0], ly - volta * dir[1] / sp[1], lz - volta * dir[2] / sp[2]);
          fica = v > 0; if (Math.abs(v) < menor) borda[corte].push([i, v]);
        }
        if (fica) quantos[corte]++;
        novo.set(i, fica ? 1 : 0);
      }
      // GUARDA: estrutura de um ou dois voxels some ao andar meio voxel; o volume que a deformação prevê diz quantos ficam.
      for (let c = 0; c < nc; c++) {
        const falta = Math.round(previsto[c]) - quantos[c]; if (!falta) continue;
        borda[c].filter(([, v]) => falta < 0 ? v > 0 : v <= 0).sort((s, t) => Math.abs(s[1]) - Math.abs(t[1])).slice(0, Math.abs(falta)).forEach(([i]) => novo.set(i, falta > 0 ? 1 : 0));
      }
      for (const [i, v] of novo) if (m[i] !== v) mudam.push(i, v);
      return mudam;
    }
  }
  window.RadaiPuxao = Puxao;
})();
