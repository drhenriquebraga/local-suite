"""Imagens do 4D para o cine: qualquer série do estudo, nos três planos, em 8 bits e no mesmo lugar do paciente.

A grade é a do paciente (LPS, mm), comum a todas as séries. Fase com um corte a mais ou a menos cai no lugar certo.
O axial sai do arquivo do corte. O coronal e o sagital saem de um volume reduzido da fase, montado no primeiro pedido.
Cada pixel é um código de 0 a 255, e NIVEIS diz quantos HU ele vale: a janela fica com a tela, que a troca sem pedir de novo.
"""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import os
import threading
import time

import numpy as np

import radai_lung as L

PLANOS = {"axial": 2, "coronal": 1, "sagital": 0}
LADO_MAXIMO = 1024
LADO_DO_VOLUME = 256
MEMORIA = 192 << 20
SOLTAR_APOS_S = 10 * 60

NIVEIS = np.concatenate([[-2048], np.arange(-1024, -200, 8), np.arange(-200, 300, 5), np.linspace(300, 2200, 52)]).astype(np.float32)
_CODIGO = np.maximum(np.searchsorted(NIVEIS, np.arange(-32768, 32768), "right") - 1, 1).astype(np.uint8)


class Cine:
    def __init__(self, series):
        self.series = {s["_lung_id"]: s for s in series if s.get("arquivos")}
        if not self.series:
            raise L.Explicado("Esta série mudou ou não está mais aberta. Abra a pasta de novo.")
        cantos = [c for s in self.series.values() for c in self._cantos(s)]
        self.de, self.ate = np.min(cantos, axis=0), np.max(cantos, axis=0)
        fases = [s for s in self.series.values() if s.get("marcada")] or list(self.series.values())
        self.passo = max(min(s["passo_mm"] for s in fases), .5)
        self.pixel = min(min(s["plano"]["pixel_mm"]) for s in fases)
        self.pixel_do_volume = max(self.pixel, float(max(self.ate[:2] - self.de[:2])) / (LADO_DO_VOLUME - 1))
        self._volumes, self._travas = OrderedDict(), {k: threading.Lock() for k in self.series}
        self._trava, self._uso, self._relogio = threading.Lock(), time.monotonic(), None

    @staticmethod
    def _cantos(s):
        p = s["plano"]
        canto, u, v = np.array(p["canto"]), np.array(p["orientacao"][:3]), np.array(p["orientacao"][3:])
        fim = canto + u * p["pixel_mm"][1] * (p["colunas"] - 1) + v * p["pixel_mm"][0] * (p["linhas"] - 1)
        return [[canto[0], canto[1], s["arquivos"][0][1]], [fim[0], fim[1], s["arquivos"][-1][1]]]

    def descrever(self):
        """Limites, em mm do paciente, para a tela montar os controles e desenhar na proporção certa."""
        return {"de_mm": [round(float(v), 2) for v in self.de], "ate_mm": [round(float(v), 2) for v in self.ate],
                "passo_mm": [round(self.pixel_do_volume, 3), round(self.pixel_do_volume, 3), round(self.passo, 3)],
                "niveis": [round(float(v), 1) for v in NIVEIS]}

    def _ler(self, s, arquivo, pixel):
        """Um corte em HU, na grade do paciente com o pixel pedido."""
        import cv2
        import radai_thumbnail
        ds = radai_thumbnail._ler_corte(os.path.join(s["pasta"], arquivo))
        if str(ds.get("SeriesInstanceUID", "")) != s["uid"]:
            raise L.Explicado("Esta série mudou ou não está mais aberta. Abra a pasta de novo.")
        hu, p = radai_thumbnail._hu(ds), s["plano"]
        dl, dc = p["pixel_mm"]
        n = max(1, int(pixel / max(dl, dc)))
        if n > 1:
            hu = cv2.resize(hu[:hu.shape[0] // n * n, :hu.shape[1] // n * n], None, fx=1 / n, fy=1 / n, interpolation=cv2.INTER_AREA)
        inversa = np.linalg.inv(np.array([[p["orientacao"][0] * dc, p["orientacao"][3] * dl], [p["orientacao"][1] * dc, p["orientacao"][4] * dl]]))
        inicio = (inversa @ (self.de[:2] - p["canto"][:2]) + .5) / n - .5
        lados = tuple(int(round(v / pixel)) + 1 for v in self.ate[:2] - self.de[:2])
        return cv2.warpAffine(hu, np.column_stack([inversa * pixel / n, inicio]).astype(np.float32), lados,
                              flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=-1000)

    def _montar(self, s):
        zs = self.de[2] + np.arange(int(round((self.ate[2] - self.de[2]) / self.passo)) + 1) * self.passo
        volume = None
        antes = None
        with ThreadPoolExecutor(max_workers=3) as pool:
            for (_, z), hu in zip(s["arquivos"], pool.map(lambda a: self._ler(s, a[0], self.pixel_do_volume), s["arquivos"])):
                if volume is None:
                    volume = np.zeros((len(zs),) + hu.shape, np.uint8)
                perto = np.abs(zs - z) <= s["passo_mm"] / 2 + 1e-3
                if antes is not None and z - antes[0] <= 1.6 * s["passo_mm"]:

                    for k in np.flatnonzero((zs > antes[0]) & (zs < z)):
                        peso = (zs[k] - antes[0]) / (z - antes[0])
                        volume[k] = self._codificar(antes[1] * (1 - peso) + hu * peso)
                        perto[k] = False
                    perto &= zs >= z
                for k in np.flatnonzero(perto):
                    volume[k] = self._codificar(hu)
                antes = z, hu
        return volume

    @staticmethod
    def _codificar(hu):
        return _CODIGO[np.clip(hu, -32768, 32767).astype(np.int32) + 32768]

    def _volume(self, id_):
        with self._travas[id_]:
            with self._trava:
                if id_ in self._volumes:
                    self._volumes.move_to_end(id_)
                    return self._volumes[id_]
            volume = self._montar(self.series[id_])
            with self._trava:
                self._volumes[id_] = volume
                while len(self._volumes) > 1 and self.memoria() > MEMORIA:
                    self._volumes.popitem(last=False)
            return volume

    def memoria(self):
        return sum(v.nbytes for v in self._volumes.values())

    def imagem(self, id_, plano, mm, lado=512):
        """Códigos do corte (linhas, colunas) e onde ele está. `mm` é a posição no paciente: x no sagital, y no coronal, z no axial."""
        if id_ not in self.series or plano not in PLANOS:
            raise L.Explicado("Esta série mudou ou não está mais aberta. Abra a pasta de novo.")
        s, eixo = self.series[id_], PLANOS[plano]
        self._usar()
        mm = float(np.clip(mm, self.de[eixo], self.ate[eixo]))
        if plano == "axial":
            pixel = max(self.pixel, float(max(self.ate[:2] - self.de[:2])) / (min(max(int(lado), 64), LADO_MAXIMO) - 1))
            arquivo, z = min(s["arquivos"], key=lambda a: abs(a[1] - mm))
            if abs(z - mm) > .75 * s["passo_mm"]:
                return np.zeros((1, 1), np.uint8), None
            return self._codificar(self._ler(s, arquivo, pixel)), z
        volume = self._volume(id_)
        k = int(np.clip(round((mm - self.de[eixo]) / self.pixel_do_volume), 0, volume.shape[2 - eixo] - 1))
        return volume[::-1, k] if plano == "coronal" else volume[::-1, :, k], float(self.de[eixo] + k * self.pixel_do_volume)

    def _usar(self):
        with self._trava:
            self._uso = time.monotonic()
            if self._relogio is None:
                self._armar(SOLTAR_APOS_S)

    def _armar(self, espera):
        self._relogio = threading.Timer(espera, self._conferir_uso)
        self._relogio.daemon = True
        self._relogio.start()

    def _conferir_uso(self):
        with self._trava:
            falta = SOLTAR_APOS_S - (time.monotonic() - self._uso)
            if falta > 1:
                self._armar(falta)
                return
            self._volumes.clear()
            self._relogio = None

    def fechar(self):
        with self._trava:
            self._volumes.clear()
            if self._relogio is not None:
                self._relogio.cancel()
                self._relogio = None
