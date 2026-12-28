"""O contorno gravado guarda a área da máscara, inclusive nas estruturas de poucos pixels."""
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np
from pydicom.dataset import Dataset

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "app"), str(Path(__file__).resolve().parent)]
import engine
import radai_geom
from radai_contour_edit import writer_add_roi
from radai_rt import PlanoDaImagem, centros_no_poligono
from test_rtstruct_pixel_spacing import synthetic_rt

Y, X = np.mgrid[:30, :42]


def bloco(alto, largo=None):
    m = np.zeros((30, 42), bool)
    m[8:8 + alto, 12:12 + (largo or alto)] = True
    return m


def disco(raio):
    return (X - 20) ** 2 + (Y - 14) ** 2 <= raio * raio


FORMAS = {
    "1 pixel": bloco(1), "1 x 2": bloco(1, 2), "2 x 2": bloco(2), "3 x 3": bloco(3), "4 x 4": bloco(4),
    "1 x 8": bloco(1, 8), "10 x 10": bloco(10), "disco 2": disco(2), "disco 3": disco(3), "disco 5": disco(5),
    "disco 10": disco(10), "anel com furo": disco(9) & ~disco(5),
}


def area_dos_aneis(aneis):
    """Área líquida: o furo gira ao contrário e desconta."""
    soma = 0.0
    for p in aneis:
        x, y = p[:, 0], p[:, 1]
        soma += 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    return abs(soma)


def centros(m, qual=0):
    aneis = cv2.findContours(m.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)[-2]
    return sorted((a.reshape(-1, 2).astype(float) for a in aneis), key=radai_geom.area_poligono, reverse=True)[qual]


def pela_tc(m, espaco=(.8, .8), **opcoes):
    """Anéis da máscara depois do acabamento comum da TC, em pixels."""
    ds, roi, pontos = Dataset(), Dataset(), []
    for anel in cv2.findContours(m.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)[-2]:
        c, p = Dataset(), anel.reshape(-1, 2) * np.asarray(espaco)
        c.ContourData = [float(v) for v in np.column_stack((p, np.zeros(len(p)))).ravel()]
        pontos.append(c)
    roi.ReferencedROINumber, roi.ContourSequence = 1, pontos
    ds.ROIContourSequence = [roi]
    engine._suavizar_contornos(ds, espaco, **dict(dict(perfil="padrao", fast_nivel=4), **opcoes))
    return [np.asarray(c.ContourData, float).reshape(-1, 3)[:, :2] / espaco for c in ds.ROIContourSequence[0].ContourSequence]


def releitura(aneis, forma):
    m = np.zeros(forma, bool)
    for p in aneis:
        m ^= centros_no_poligono(p, 0, forma[1] - 1, 0, forma[0] - 1)
    return m


class AreaDoContorno(unittest.TestCase):
    def conferir(self, aneis, m, folga=.01):
        np.testing.assert_array_equal(releitura(aneis, m.shape), m)
        self.assertAlmostEqual(area_dos_aneis(aneis) / m.sum(), 1.0, delta=folga)

    def test_o_anel_nativo_passa_na_borda_do_pixel(self):
        for n in (1, 2, 3, 10):
            with self.subTest(n):
                anel, = engine._aneis_nativos_plano(bloco(n))
                np.testing.assert_allclose(anel.min(0), [11.5, 7.5], atol=1e-9)
                np.testing.assert_allclose(anel.max(0), [11.5 + n, 7.5 + n], atol=1e-9)
        for nome, m in FORMAS.items():
            with self.subTest(nome):

                self.conferir(list(engine._aneis_nativos_plano(m)), m, folga=.04)

    def test_o_acabamento_do_neuro_devolve_a_area(self):
        for nome, m in FORMAS.items():
            with self.subTest(nome):
                self.conferir(list(engine.aneis_subpixel_plano(m)), m)

    def test_o_anel_de_poucos_pixels_segue_liso(self):

        m = disco(5)
        nativo, = engine._aneis_nativos_plano(m)
        novo, = engine.aneis_subpixel_plano(m)

        def giro(p):
            d = np.roll(p, -1, 0) - p
            a = np.arctan2(d[:, 1], d[:, 0])
            return np.abs((np.roll(a, -1) - a + np.pi) % (2 * np.pi) - np.pi).sum() / (2 * np.pi)
        self.assertLess(giro(novo), .75 * giro(nativo))

    def test_o_arquivo_do_editor_e_o_do_neuro_guardam_a_area(self):
        espaco = [1.2, 0.7]
        masks = np.stack([bloco(3), disco(3), disco(9) & ~disco(5)])
        for rota in ("editor", "neuro", "terminal"):
            with self.subTest(rota):
                rt = synthetic_rt(espaco)
                if rota == "editor":
                    geometria = dict(direction=np.array([[.8, -.6, 0], [.6, .8, 0], [0, 0, 1]]),
                                     spacing=(2.5, *espaco), origin=rt.series_data[0].ImagePositionPatient)
                    writer_add_roi(engine, rt, masks, "Lesao", [120, 40, 160], geometria)
                else:
                    engine._trocar_mascara_terminal(rt.ds, rt.series_data, "Lesao", 1, engine.MascaraCompacta.de(masks),
                                                    [120, 40, 160], None, None if rota == "neuro" else espaco[::-1],
                                                    medida_vascular={}, por_imagem=rota == "neuro", nivel=4)
                por_corte = {}
                for c in rt.ds.ROIContourSequence[0].ContourSequence:
                    por_corte.setdefault(str(c.ContourImageSequence[0].ReferencedSOPInstanceUID), []).append(c)
                for im, m in zip(rt.series_data, masks):
                    plano = PlanoDaImagem(im)
                    aneis = [plano.pixels(np.asarray(c.ContourData, float).reshape(-1, 3))
                             for c in por_corte[str(im.SOPInstanceUID)]]
                    self.conferir(aneis, m, folga=.04 if rota == "editor" else .01)

    def test_a_conta_dos_pixels_pelo_anel(self):
        for nome, m in FORMAS.items():
            with self.subTest(nome):
                if nome == "anel com furo":
                    self.assertAlmostEqual(engine._area_dos_pixels(centros(m, 1), (1, 1), furo=True), disco(5).sum())
                    m = m | disco(5)
                if m.sum() > 2:
                    self.assertAlmostEqual(engine._area_dos_pixels(centros(m) * [.8, 1.3], (.8, 1.3)), m.sum() * .8 * 1.3)

    def test_o_acabamento_da_tc_nao_encolhe_a_estrutura_pequena(self):
        for raio in (1.5, 2, 2.3, 2.6, 3, 5):
            for espaco in ((.8, .8), (1.2, .7)):
                for opcoes in ({}, {"fast_nivel": 1, "perfil": "fast"}, {"perfil": None}):
                    with self.subTest(raio=raio, espaco=espaco, **opcoes):
                        anel, = pela_tc(disco(raio), espaco, **opcoes)
                        self.assertGreater(radai_geom.area_poligono(anel) / disco(raio).sum(), .985)

    def test_quem_nao_encolheu_fica_como_estava(self):

        for m in (disco(5), disco(10), np.eye(30, 42, dtype=bool)):
            with self.subTest(int(m.sum())):
                esperado = radai_geom.suavizar_anel_de_entrega(radai_geom.expandir_meio_pixel(centros(m) * .8, .8, .8))
                obtido, = pela_tc(m, detalhe_ultra=True)
                np.testing.assert_allclose(obtido * .8, esperado, atol=1e-6)

    def test_o_acabamento_da_tc_guarda_a_area_do_furo(self):
        for raio in (2, 3):
            with self.subTest(raio):
                fora, dentro = sorted(map(radai_geom.area_poligono, pela_tc(disco(9) & ~disco(raio))), reverse=True)
                self.assertAlmostEqual(dentro / disco(raio).sum(), 1.0, delta=.015)
                self.assertGreater(fora, dentro)

    def test_devolver_area_para_nos_dois_sentidos(self):
        anel, = engine._aneis_nativos_plano(disco(5))
        for alvo in (70.0, 95.0):
            with self.subTest(alvo):
                novo = engine._devolver_area(anel, alvo)
                self.assertAlmostEqual(radai_geom.area_poligono(novo), alvo, delta=.01 * alvo)
                self.assertEqual(radai_geom.sentido_poligono(novo), radai_geom.sentido_poligono(anel))


if __name__ == "__main__":
    unittest.main()
