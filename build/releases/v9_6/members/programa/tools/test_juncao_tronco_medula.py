"""Junção na grade de origem. Todos os volumes deste teste são sintéticos."""
import os
import sys
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pydicom
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "app"), str(Path(__file__).resolve().parent)]
import engine
import make_test_series as fantoma
import radai_geom
import radai_juncao
import radai_rt
from engine import MascaraCompacta
from radai_geom import Grade
from radai_juncao import reconstruir, grade_axial


class TestJuncao(unittest.TestCase):
    def setUp(self):
        self.volumes = [np.zeros((64, 30, 32), bool) for _ in range(5)]
        a, b, c1, c2, cranio = self.volumes
        a[36:60, 11:19, 11:21] = True
        b[2:32, 10:18, 11:21] = True
        c1[33:35, 10:13, 10:14] = True
        c2[20:34, 6:9, 11:19] = True
        cranio[36:40, 21:25, 10:20] = True

    def executar(self, invertida=False):
        volumes = [MascaraCompacta.de(x[::-1] if invertida else x) for x in self.volumes]
        grade = Grade((1.5, .8, 1.2), ("inf" if invertida else "sup", "post", "esq"))
        return reconstruir(*volumes[:2], volumes[2:], grade)

    def test_passo_fisico_osso_e_ordem_invertida(self):
        original, motivo = self.executar()
        self.assertIsNone(motivo)
        invertida, motivo = self.executar(True)
        self.assertIsNone(motivo)
        forma = self.volumes[0].shape
        u, v = [np.asarray(x) for x in original[0]]
        self.assertTrue((u[34] & v[33]).any())
        self.assertFalse((u & v).any())
        novos = (u | v) & ~(self.volumes[0] | self.volumes[1])
        self.assertTrue(novos.any())
        self.assertFalse((novos & np.logical_or.reduce(self.volumes[2:])).any())
        self.assertEqual(invertida[2], forma[0]-1-original[2])
        for m, n in zip(original[0], invertida[0]):
            self.assertTrue(np.array_equal(np.asarray(m), np.asarray(n)[::-1]))
        self.assertEqual({forma[0]-1-z for z in original[1]}, invertida[1])

    def test_particao_original_continua_e_preservada(self):
        a, b = self.volumes[:2]
        b[32:34] = b[31]
        a[34:36] = a[36]
        self.assertIsNone(self.executar()[0])

    def test_marcos_e_ancoras_invalidos_conservam_origens(self):
        self.volumes[2][:] = False
        self.assertIsNone(self.executar()[0])
        self.setUp()
        self.volumes[1][24:] = False
        self.volumes[0][:50] = False
        antes = [x.copy() for x in self.volumes[:2]]
        self.assertIsNone(self.executar()[0])
        for orig, atual in zip(antes, self.volumes):
            self.assertTrue(np.array_equal(orig, atual))

    def test_grade_obliqua_ou_irregular_nao_define_plano_axial(self):
        def imagens(zs, cos=(1,0,0,0,1,0)):
            return [SimpleNamespace(ImagePositionPatient=(0,0,z), ImageOrientationPatient=cos,
                                    PixelSpacing=(.8,1.2)) for z in zs]
        grade = Grade((1.5,.8,1.2))
        self.assertTrue(grade_axial(imagens([0,1.5,3]), grade))
        self.assertFalse(grade_axial(imagens([0,1.5,4]), grade))
        self.assertFalse(grade_axial(imagens([0,1.5,3], (1,0,0,0,.8,.6)), grade))

    def test_par_manual_ou_releitura_divergente_conserva_os_dois_contornos(self):
        imagens = [SimpleNamespace(ImagePositionPatient=(0, 0, i*1.5), ImageOrientationPatient=(1, 0, 0, 0, 1, 0),
                                   PixelSpacing=(.8, 1.2), Rows=30, Columns=32) for i in range(64)]
        grade = Grade((1.5, .8, 1.2))
        nomes = {radai_juncao.TRONCO: "Tronco", radai_juncao.MEDULA: "Medula"}
        originais = {nome: MascaraCompacta.de(m) for nome, m in zip(nomes.values(), self.volumes)}
        ossos = [MascaraCompacta.de(m) for m in self.volumes[2:]]
        rois = [SimpleNamespace(ROIName=n, ROINumber=i, ROIGenerationAlgorithm="AUTOMATIC")
                for i, n in enumerate(nomes.values())]
        contornos = [SimpleNamespace(ReferencedROINumber=i, ROIDisplayColor=[0, 0, 0], ContourSequence=[i])
                     for i in range(2)]
        ds = SimpleNamespace(StructureSetROISequence=rois, ROIContourSequence=contornos)
        args = ds, imagens, grade, nomes, ossos, None, (1.2, .8), engine.TPS_ECLIPSE

        def trocar(ds, imagens, nome, numero, *args, **kwargs):
            contornos[numero].ContourSequence = ["novo"]

        with patch.object(engine, "_raster_do_dataset", return_value=originais), patch.object(
                engine, "_trocar_mascara_terminal", side_effect=trocar) as escrita:
            rois[1].ROIGenerationAlgorithm = "MANUAL"
            self.assertFalse(radai_juncao.finalizar(*args)["aplicada"])
            escrita.assert_not_called()
            rois[1].ROIGenerationAlgorithm = "AUTOMATIC"
            self.assertIn("releitura divergente", radai_juncao.finalizar(*args)["motivo"])
            self.assertEqual(escrita.call_count, 2)
        self.assertEqual([c.ContourSequence for c in contornos], [[0], [1]])

    def test_aneis_com_furo_e_ramo_de_um_voxel(self):
        y, x = np.indices((46, 42))
        corte = (x-20)**2 + (y-14)**2 < 121
        corte[13:16, 17:21] = False
        corte[17, 26:39] = True
        nativos = list(engine._aneis_nativos_plano(corte))
        for nivel in (0, 1, 4):
            with self.subTest(nivel=nivel):
                aneis = engine._aneis_suaves_do_plano(corte, np.asarray, nivel)
                self.assertEqual(engine.aninhamento(aneis)[1], [[], [0]])
                self.assertFalse(radai_geom.aneis_em_contato(*aneis))
                self.assertEqual(not np.array_equal(aneis[0], nativos[0]), nivel > 0)
                exato, convencional = np.zeros_like(corte), np.zeros_like(corte)
                for xy, anterior in zip(aneis, nativos):
                    self.assertFalse(radai_geom.aneis_em_contato(xy))
                    area = radai_geom.area_poligono(anterior)
                    self.assertLessEqual(abs(radai_geom.area_poligono(xy) - area), .005 * area)
                    exato ^= radai_rt.centros_no_poligono(xy, 0, 41, 0, 45)
                    convencional ^= radai_rt.rasterizar_poligono_xy(xy, 0, 41, 0, 45, radai_rt.SessaoRT.SUB)
                np.testing.assert_array_equal(exato, corte)
                np.testing.assert_array_equal(convencional, corte)
        with patch.object(engine, "_suavizar_anel_subpixel", return_value=nativos[0]):
            rejeitados = engine._aneis_suaves_do_plano(corte, np.asarray, 4)
        for anel, nativo in zip(rejeitados, nativos):
            np.testing.assert_array_equal(anel, nativo)

    def test_vermelho_das_cocleas_na_tabela_e_na_exportacao(self):
        for lado, letra in (("left", "L"), ("right", "R")):
            for nome in ("cochlea_" + lado, "cochlea_" + lado + "@558", "Cochlea_" + letra,
                         "Cochlea_" + letra + "_ai", "Cochlea_" + letra + "_558"):
                self.assertEqual(engine._color(nome), [255, 0, 0], nome)
            self.assertNotEqual(engine._color("inner_ear_" + lado), [255, 0, 0])

    def test_juncao_e_cores_apos_reabrir_study(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(tempfile, "tempdir", tmp), patch.dict(
                os.environ, {"RADAI_CALIB_DIR": tmp, "RADAI_REGISTRO_DIR": tmp}):
            ct = Path(tmp) / "ct"
            with patch.multiple(fantoma, ROWS=30, COLS=32, PIXEL_MM=.8, THICK_MM=1.5):
                fantoma.escreve_serie(str(ct), "FANTOMA", datetime(2026, 1, 1), 64)
            for tps, nivel, mm in ((engine.TPS_ECLIPSE, 4, 1.5), (engine.TPS_MONACO, 4, 1.5),
                                   (engine.TPS_ECLIPSE, 0, 1.5), (engine.TPS_ECLIPSE, 4, 0)):
                with self.subTest(tps=tps, nivel=nivel, mm=mm), patch.object(engine, "tps_destino", return_value=tps):
                    self._conferir_study(ct, nivel, mm)

    def _conferir_study(self, ct, nivel, mm):
        a, b = self.volumes[:2]
        ossos = [MascaraCompacta.de(m) for m in self.volumes[2:]]
        z, y, x = np.indices(a.shape)
        entradas = {radai_juncao.TRONCO: a.copy(), radai_juncao.MEDULA: b.copy(),
                    "cochlea_left": (x-6)**2 + (y-10)**2 + (z-44)**2 < 8,
                    "cochlea_right": (x-23)**2 + (y-10)**2 + (z-44)**2 < 8}
        cfg = {"modo": "proprios", "cores": {"Cochlea_L_ai": [42, 74, 19]}}
        arquivo = ct.parent / "study.dcm"
        meta, antes = {}, {}
        finalizar = radai_juncao.finalizar

        def registrar(ds, imagens, grade, *args, **kwargs):
            antes.update(ds=deepcopy(ds), imagens=imagens, grade=grade)
            return finalizar(ds, imagens, grade, *args, **kwargs)

        with patch("radai_config.ler_nomes", return_value=cfg), patch.object(radai_juncao, "finalizar", registrar):
            preparo, _ = engine.build_rtstruct(str(ct), entradas, suavizar_mm=mm, adiar=True,
                modalidade="CT", externo=np.ones_like(a), exigir_grade=True, meta=meta,
                origem={radai_juncao.TRONCO: "cubero_hn"}, ossos_juncao=ossos,
                perfil_contornos="padrao" if nivel else "fast", fast_nivel=nivel)
            try:
                mapa, _ = preparo.gravar_selecao(set(entradas), str(arquivo), nomes={"Brainstem_ai": "Tronco"})
            finally:
                preparo.liberar()
        ds = pydicom.dcmread(arquivo)
        self.assertTrue(meta["juncao_tronco_medula"]["aplicada"])
        imagens, grade = antes["imagens"], antes["grade"]
        nomes = [mapa[k] for k in (radai_juncao.TRONCO, radai_juncao.MEDULA)]
        self.assertEqual(nomes[0], "Tronco")
        originais = engine._raster_do_dataset(antes["ds"], imagens, grade, a.shape, nomes, None)
        (novas, fatias, topo), _ = reconstruir(*(originais[n] for n in nomes), ossos, grade)
        relidas = engine._raster_do_dataset(ds, imagens, grade, a.shape, nomes, None)
        self.assertTrue((relidas[nomes[0]].fatia_z(topo+1) & relidas[nomes[1]].fatia_z(topo)).any())
        por_sop = {im.SOPInstanceUID: i for i, im in enumerate(imagens)}

        def aneis(roi):
            return {por_sop[c.ContourImageSequence[0].ReferencedSOPInstanceUID]: c for c in roi.ContourSequence}

        rois = {r.ROIName: r for r in ds.StructureSetROISequence}
        seq = {r.ReferencedROINumber: r for r in ds.ROIContourSequence}
        self.assertEqual(list(seq[rois[mapa["cochlea_left"]].ROINumber].ROIDisplayColor), [42, 74, 19])
        self.assertEqual(list(seq[rois[mapa["cochlea_right"]].ROINumber].ROIDisplayColor), [255, 0, 0])
        for nome, nova in zip(nomes, novas):
            roi = rois[nome]
            anterior = next(r for r in antes["ds"].StructureSetROISequence if r.ROIName == nome)
            self.assertEqual(roi.ROIGenerationDescription, anterior.ROIGenerationDescription)
            self.assertIn("Juncao tronco-medula", roi.ROIDescription)
            orig = aneis(next(r for r in antes["ds"].ROIContourSequence if r.ReferencedROINumber == roi.ROINumber))
            atual = aneis(seq[roi.ROINumber])
            for i in range(len(imagens)):
                esperado = nova.fatia_z(i) if i in fatias else originais[nome].fatia_z(i)
                np.testing.assert_array_equal(relidas[nome].fatia_z(i), esperado)
                if not esperado.any():
                    continue
                pts = np.asarray(atual[i].ContourData, float)
                if np.array_equal(esperado, originais[nome].fatia_z(i)):
                    np.testing.assert_array_equal(pts, np.asarray(orig[i].ContourData, float))
                    continue
                xy = radai_rt.PlanoDaImagem(imagens[i]).pixels(pts.reshape(-1, 3))
                nativo, = engine._aneis_nativos_plano(esperado)
                exato = radai_rt.centros_no_poligono(xy, 0, 31, 0, 29)
                np.testing.assert_array_equal(exato, esperado)
                self.assertFalse(radai_geom.aneis_em_contato(xy))
                if i in (topo, topo+1):
                    alvo = radai_geom.suavizar_anel_de_entrega(nativo) if nivel > 0 and mm > 0 else nativo
                    np.testing.assert_allclose(xy, alvo, atol=.001)


if __name__ == "__main__":
    unittest.main()
