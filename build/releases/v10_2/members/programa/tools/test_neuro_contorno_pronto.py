"""Contorno pronto do NEURO RT no gravador: sai ponto a ponto quando contém a máscara, e pela máscara quando não contém."""
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
import unittest

RAIZ = Path(__file__).resolve().parents[1]
os.environ.setdefault("OMP_NUM_THREADS", "2")
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools"), str(RAIZ / "modulos" / "NEURO_RT" / "code")]
import numpy as np
import pydicom

import engine
import make_test_series
import radai_rt
from radai_lung_vasos import empacotar
from neuro_rt.export import mask_matches_contours, source_planes, temporary_writer_result

NOME = "Metastasis_ai"
NOTA = "Sugestao nao aprovada. NeuroRT / modelo MRI_Metastasis / classe tumor / revisao 1."


def circulo(raio, cx=60.3, cy=50.4, n=48):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.c_[cx + raio * np.cos(a), cy + raio * np.sin(a)]


def area(xy):
    x, y = xy.T
    return .5 * float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


class ContornoPronto(unittest.TestCase):
    INCLINADA = False

    @classmethod
    def setUpClass(cls):
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(pasta.cleanup)
        cls.serie = Path(pasta.name) / "serie"
        make_test_series.escreve_serie(str(cls.serie), "SYNTHETIC", datetime(2026, 12, 30), 10)
        arquivos = sorted(cls.serie.iterdir())
        if cls.INCLINADA:
            c, s = np.cos(.2), np.sin(.2)
            linha, coluna = np.array([c, s, 0.]), np.array([-s * np.cos(.15), c * np.cos(.15), np.sin(.15)])
            normal = np.cross(linha, coluna)
            for i, f in enumerate(arquivos):
                ds = pydicom.dcmread(f)
                ds.ImageOrientationPatient = [round(float(v), 8) for v in (*linha, *coluna)]
                ds.ImagePositionPatient = [round(float(v), 6) for v in np.array([-40., -35., 12.]) + i * 2.5 * normal]
                ds.save_as(f)
        ds = pydicom.dcmread(arquivos[0])
        cls.forma = (len(arquivos), int(ds.Rows), int(ds.Columns))
        cls.fonte = {"dicom_files": [str(f) for f in arquivos],
                     "sop_uids": [str(pydicom.dcmread(f, stop_before_pixels=True).SOPInstanceUID) for f in arquivos]}

    def mascara(self, aneis):
        m = np.zeros(self.forma, bool)
        for z, xy in aneis:
            m[z] ^= radai_rt.centros_no_poligono(xy, 0, self.forma[2] - 1, 0, self.forma[1] - 1)
        return m

    def gravar(self, aneis, mascara):
        self.registro = []
        pronto = empacotar([(z, xy, a) for z, xy, a in aneis])
        feito = engine.build_rtstruct(
            str(self.serie), {"Metastasis": engine.MascaraCompacta.de(mascara, 10 ** 8)}, cru=True, descontar=False, suavizar_mm=0.,
            modalidade="CT", rotulo="RadAI_NEURO", origem={"Metastasis": "neuro-rt"}, observacoes={"Metastasis": NOTA},
            decimar_mm=0., contornos_subpixel=True, cores_por_roi={"Metastasis": (239, 123, 253)},
            nomes_por_roi={"Metastasis": NOME}, aneis_prontos={"Metastasis": pronto}, log=self.registro.append)
        with temporary_writer_result(feito) as (caminho, _):
            ds = pydicom.dcmread(caminho)
        self.assertEqual([str(r.ROIName) for r in ds.StructureSetROISequence], [NOME])
        self.procedencia = str(ds.StructureSetROISequence[0].ROIGenerationDescription)
        self.assertTrue(radai_rt.usa_plano_da_imagem(ds.StructureSetROISequence[0]), 'a leitura tem de usar o plano da imagem')
        self.assertIn(NOTA, str(ds.RTROIObservationsSequence[0].ROIObservationDescription))
        rc = ds.ROIContourSequence[0]
        self.assertEqual([int(v) for v in rc.ROIDisplayColor], [239, 123, 253])
        self.assertTrue(mask_matches_contours(rc, mascara, source_planes(self.fonte)), "o arquivo tem de devolver a máscara")
        return rc.ContourSequence

    def pontos(self, sequencia):
        por_uid = {str(f.SOPInstanceUID): (z, radai_rt.PlanoDaImagem(f)) for z, f in enumerate(
            sorted((pydicom.dcmread(p) for p in self.fonte["dicom_files"]), key=lambda d: int(d.InstanceNumber)))}
        saida = []
        for c in sequencia:
            z, plano = por_uid[str(c.ContourImageSequence[0].ReferencedSOPInstanceUID)]
            saida.append((z, plano.pixels(np.array(c.ContourData, float).reshape(-1, 3))))
        return saida

    def test_sai_como_foi_calculado(self):
        aneis = [(z, circulo(r), area(circulo(r))) for z, r in ((3, 4.2), (4, 6.7), (5, 3.1))]
        mascara = self.mascara([a[:2] for a in aneis])
        lidos = dict(self.pontos(self.gravar(aneis, mascara)))
        self.assertEqual(sorted(lidos), [3, 4, 5])
        for z, xy, _ in aneis:
            longe = np.linalg.norm(lidos[z][:, None] - xy[None], axis=2).min(1)
            self.assertLess(longe.max(), .002, "o ponto gravado é o ponto calculado")
            self.assertEqual(len(lidos[z]), len(xy))
        self.assertEqual(self.procedencia, radai_rt.PROCEDENCIA_SUBPIXEL_LESAO)
        self.assertFalse([linha for linha in self.registro if "recusado" in linha])

    def test_furo_sai_ligado_por_fenda(self):
        fora, dentro = circulo(9.3), circulo(4.4)[::-1]
        aneis = [(4, fora, area(fora)), (4, dentro, area(dentro))]
        mascara = self.mascara([a[:2] for a in aneis])
        self.assertFalse(mascara[4, 50, 60])
        lidos = self.pontos(self.gravar(aneis, mascara))
        self.assertEqual(len(lidos), 1, "um contorno só no corte")
        self.assertEqual(self.procedencia, radai_rt.PROCEDENCIA_SUBPIXEL_LESAO)

    def test_diferente_da_mascara_sai_pela_mascara_e_avisa(self):
        aneis = [(4, circulo(6.7), area(circulo(6.7)))]
        mascara = self.mascara([a[:2] for a in aneis])
        mascara[4, 50, 70] = True
        self.gravar(aneis, mascara)
        self.assertNotEqual(self.procedencia, radai_rt.PROCEDENCIA_SUBPIXEL_LESAO)
        self.assertTrue(any("contorno pronto recusado" in linha and "corte 5" in linha for linha in self.registro), self.registro)

    def test_corte_que_falta_ou_contorno_invalido_sai_pela_mascara(self):
        aneis = [(4, circulo(6.7), area(circulo(6.7)))]
        mascara = self.mascara([(4, circulo(6.7)), (5, circulo(6.7))])
        self.gravar(aneis, mascara)
        self.assertNotEqual(self.procedencia, radai_rt.PROCEDENCIA_SUBPIXEL_LESAO)
        ruim = circulo(6.7)
        ruim[3] = np.nan
        self.gravar([(4, ruim, 100.)], self.mascara([(4, circulo(6.7))]))
        self.assertNotEqual(self.procedencia, radai_rt.PROCEDENCIA_SUBPIXEL_LESAO)


class ContornoProntoNaSerieInclinada(ContornoPronto):
    INCLINADA = True


if __name__ == "__main__":
    unittest.main()
