"""Puxa uma estrutura em 3D: campo de distância local, com a força toda no centro do círculo e nenhuma na borda dele, em milímetros."""
import math

import numpy as np
from scipy.ndimage import distance_transform_edt, map_coordinates

RAIO_MINIMO_MM = 1.0
RAIO_MAXIMO_MM = 60.0
# GUARDA: acima de 0,98 do raio num passo só, que é 2 sobre a maior inclinação da curva, o contorno se dobra sobre si mesmo.
PASSO_DO_RAIO = 0.3
PRECISAO_MM = 1e-3
FOLGA = 2


class Longe(ValueError):
    pass


def _numero(valor, minimo, maximo):
    valor = float(valor)
    if not math.isfinite(valor) or not minimo <= valor <= maximo:
        raise ValueError("medida fora do limite")
    return valor


def _soma_dos_eixos(por_eixo):
    return por_eixo[0][:, None, None] + por_eixo[1][None, :, None] + por_eixo[2][None, None, :]


class Puxao:
    """Um arrasto. O resultado depende só do ponto de partida e de onde o ponteiro está agora."""

    def __init__(self, mascara, espacamento, centro, normal, raio_mm, alcance_mm):
        self.m = np.asarray(mascara, dtype=bool)
        self.sp = np.asarray([_numero(s, 1e-3, 100.0) for s in espacamento])
        self.centro = np.asarray(centro, dtype=float)
        n = np.asarray(normal, dtype=float)
        if (self.m.ndim != 3 or self.sp.shape != (3,) or self.centro.shape != (3,) or n.shape != (3,)
                or not np.isfinite(self.centro).all() or not np.isfinite(n).all() or not np.linalg.norm(n)):
            raise ValueError("geometria inválida")
        self.centro = self.centro * self.sp
        self.normal = n / np.linalg.norm(n)
        self.raio = _numero(raio_mm, RAIO_MINIMO_MM, RAIO_MAXIMO_MM)
        self.alcance = _numero(alcance_mm, 0.0, RAIO_MAXIMO_MM)
        self.eixo = int(np.argmax(np.abs(self.normal)))
        self.alinhado = abs(self.normal[self.eixo]) > 1 - 1e-6
        self._campo = self._canto = None
        if not self._toca():
            raise Longe("o contorno está fora do raio")

    def _caixa(self, andou):

        meia = np.sqrt(self.raio ** 2 * (1 - self.normal ** 2) + self.alcance ** 2 * self.normal ** 2)
        baixo = np.floor((self.centro + np.minimum(andou, 0) - meia) / self.sp).astype(int) - FOLGA
        alto = np.ceil((self.centro + np.maximum(andou, 0) + meia) / self.sp).astype(int) + FOLGA + 1
        if not self.alcance and self.alinhado:
            k = int(round(self.centro[self.eixo] / self.sp[self.eixo]))
            baixo[self.eixo], alto[self.eixo] = k, k + 1
        return np.clip(baixo, 0, self.m.shape), np.clip(alto, 0, self.m.shape)

    def _medidas(self, baixo, alto, direcao):
        """De cada voxel: quanto está adiante na direção do arrasto (mm) e o quanto está de lado (raio ao quadrado)."""
        r = [np.arange(a, b) * s - c for a, b, s, c in zip(baixo, alto, self.sp, self.centro)]
        adiante = _soma_dos_eixos([v * d for v, d in zip(r, direcao)])
        fora = _soma_dos_eixos([v * n for v, n in zip(r, self.normal)])
        lado = np.maximum(_soma_dos_eixos([v * v for v in r]) - fora * fora - adiante * adiante, 0) / self.raio ** 2
        if self.alcance:
            lado += (fora / self.alcance) ** 2
        else:
            lado[np.abs(fora) > self.sp @ np.abs(self.normal) / 2 + 1e-9] = 4.0
        return adiante, lado

    def _toca(self):
        baixo, alto = self._caixa(np.zeros(3))
        if (alto <= baixo).any():
            return False
        d = self.m[tuple(slice(a, b) for a, b in zip(baixo, alto))]

        dentro = self._medidas(baixo, alto, np.zeros(3))[1] < 1
        return bool((d & dentro).any() and (~d & dentro).any())

    def _peso(self, adiante, lado):
        """A força do arrasto e a derivada dela na direção dele: cosseno à quarta, metade a 0,36 do raio e menos de um centésimo a 0,8."""
        rho = np.sqrt(np.minimum(lado + (adiante / self.raio) ** 2, 1.0))
        meia = 0.5 * (1 + np.cos(np.pi * rho))
        return meia ** 2, -np.pi * np.sin(np.pi * rho) * meia * adiante / (self.raio ** 2 * np.maximum(rho, 1e-9))

    def _no_meio(self, y, lado, meio):
        """Onde o ponto está, em relação ao centro do círculo, quando os dois vão a meio do passo; meio é metade do passo, negativa para voltar."""
        # GUARDA: a força é a desse lugar. Medida na partida, puxar e devolver não deixaria o contorno onde estava.
        m = y
        for _ in range(8):
            w, inclina = self._peso(m, lado)
            erro = (m - meio * w - y) / (1 - meio * inclina)
            m = m - erro
            if not len(erro) or np.abs(erro).max() < PRECISAO_MM:
                break
        return m

    def _de_onde_veio(self, adiante, lado, passos, tamanho):
        for i in reversed(range(passos)):
            y = adiante - (i + 0.5) * tamanho
            adiante = adiante + 2 * (self._no_meio(y, lado, -tamanho / 2) - y)
        return adiante

    def _quanto_cresce(self, adiante, lado, passos, tamanho):
        """Quanto volume cada voxel vira depois do arrasto."""
        cresce = np.ones(len(adiante))
        for i in range(passos):
            y = adiante - (i + 0.5) * tamanho
            m = self._no_meio(y, lado, tamanho / 2)
            a = tamanho / 2 * self._peso(m, lado)[1]
            cresce *= (1 + a) / (1 - a)
            adiante = adiante + 2 * (m - y)
        return cresce

    def _preparar(self, baixo, alto, direcao):
        if self._campo is not None:
            if (baixo >= self._canto[0]).all() and (alto <= self._canto[1]).all():
                return
            baixo, alto = np.minimum(baixo, self._canto[0]), np.maximum(alto, self._canto[1])

        sobra = np.round(direcao * self.raio / 2 / self.sp).astype(int)
        baixo = np.clip(baixo + np.minimum(sobra, 0), 0, self.m.shape)
        alto = np.clip(alto + np.maximum(sobra, 0), 0, self.m.shape)
        d = self.m[tuple(slice(a, b) for a, b in zip(baixo, alto))]
        if d.shape[self.eixo] == 1:
            ds, sp = d.squeeze(self.eixo), np.delete(self.sp, self.eixo)
        else:
            ds, sp = d, self.sp
        campo = distance_transform_edt(ds, sampling=sp) - distance_transform_edt(~ds, sampling=sp)
        self._campo, self._canto = campo.reshape(d.shape), (baixo, alto)

    def ate(self, destino):
        """Caixa e máscara nova dentro dela para o ponteiro em destino (índice zyx)."""
        destino = np.asarray(destino, dtype=float)
        if destino.shape != (3,) or not np.isfinite(destino).all():
            raise ValueError("geometria inválida")
        andou = destino * self.sp - self.centro
        # GUARDA: o ponteiro anda no plano da tela; sobra de arredondamento na normal faria o corte vizinho escorregar.
        andou = andou - self.normal * (andou @ self.normal)
        baixo, alto = self._caixa(andou)
        fatia = tuple(slice(a, max(a, b)) for a, b in zip(baixo, alto))
        novo = self.m[fatia].copy()
        total = float(np.linalg.norm(andou))
        if not novo.size or total < 1e-6:
            return fatia, novo
        direcao = andou / total
        self._preparar(baixo, alto, direcao)
        adiante, lado = self._medidas(baixo, alto, direcao)

        depois = adiante - np.clip(adiante, 0, total)
        quais = np.flatnonzero(lado + (depois / self.raio) ** 2 < 1)
        if not len(quais):
            return fatia, novo
        adiante, lado = adiante.ravel()[quais], lado.ravel()[quais]
        passos = max(1, int(math.ceil(total / (PASSO_DO_RAIO * self.raio))))
        onde = np.stack(np.unravel_index(quais, novo.shape))
        lugar = onde + (baixo - self._canto[0])[:, None]
        campo = self._campo[tuple(lugar)]
        dentro = campo > 0

        perto = np.flatnonzero(np.abs(campo) <= total * self._peso(0.0, lado)[0] + np.linalg.norm(self.sp))
        volta = adiante[perto] - self._de_onde_veio(adiante[perto], lado[perto], passos, total / passos)
        valor = map_coordinates(self._campo, lugar[:, perto] - volta * (direcao / self.sp)[:, None], order=1, mode="nearest")
        corte = onde[self.eixo] if self.alinhado else np.zeros(len(quais), int)
        quantos = int(corte.max()) + 1
        cresce = self._quanto_cresce(adiante[dentro], lado[dentro], passos, total / passos)
        previsto = np.bincount(corte[dentro], cresce, minlength=quantos)
        dentro[perto] = valor > 0
        falta = np.rint(previsto).astype(int) - np.bincount(corte[dentro], minlength=quantos)
        self._acertar_volume(dentro, perto, valor, corte, falta)
        novo.ravel()[quais] = dentro
        return fatia, novo

    def _acertar_volume(self, dentro, perto, valor, corte, falta):
        # GUARDA: estrutura de um ou dois voxels some ao andar meio voxel; o volume que a deformação prevê diz quantos ficam.
        borda = np.flatnonzero(np.abs(valor) < float(self.sp.min()))
        perto, valor, corte = perto[borda], valor[borda], corte[perto[borda]]
        for k in np.flatnonzero(falta):
            deste = np.flatnonzero((corte == k) & ((valor > 0) if falta[k] < 0 else (valor <= 0)))
            deste = deste[np.argsort(np.abs(valor[deste]), kind="stable")[:abs(falta[k])]]
            dentro[perto[deste]] = falta[k] > 0


def puxar(mascara, espacamento, centro, destino, normal, raio_mm, alcance_mm):
    """Máscara inteira depois do arrasto, sem mudar a de entrada."""
    fatia, novo = Puxao(mascara, espacamento, centro, normal, raio_mm, alcance_mm).ate(destino)
    saida = np.array(mascara, dtype=bool)
    saida[fatia] = novo
    return saida
