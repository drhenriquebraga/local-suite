"""Junção na grade de origem. Todos os volumes deste teste são sintéticos."""
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pydicom
from scipy import ndimage as ndi
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "app"), str(Path(__file__).resolve().parent)]
import engine
import make_test_series as fantoma
import radai_juncao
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

    def anatomia(self, dz=2.5, arteria=False):
        """Tronco e medula de seção oval, com a ponta afinada que as redes entregam e 5 mm de desvio lateral entre os dois."""
        z, y, x = np.indices((round(84/dz), 44, 48))
        mm = z*dz + 30
        def oval(area, cx):
            r = np.sqrt(np.maximum(area, 0)/np.pi)
            return ((y-22)/np.maximum(.85*r, .1))**2 + ((x-cx)/np.maximum(r/.85, .1))**2 <= 1
        ponta = np.clip((mm-72)/5, 0, 1), np.clip((78-mm)/5, 0, 1)
        tronco = oval(ponta[0]*(120+2.2*np.maximum(mm-78, 0)), 26.5) & (mm > 72)
        medula = oval(ponta[1]*330, 21.5) & (mm < 78)
        c1, c2, cranio = np.zeros((3,)+z.shape, bool)
        c1[(mm > 70) & (mm < 78) & (y > 4) & (y < 9) & (x > 12) & (x < 36)] = True
        c2[(mm > 50) & (mm < 75) & (y > 4) & (y < 9) & (x > 18) & (x < 30)] = True
        cranio[(mm > 82) & (y > 38) & (x > 12) & (x < 36)] = True
        if arteria:
            c1[(np.abs(mm-73) < 4) & ((y-20)**2 + (x-22)**2 <= 3)] = True
        return [tronco, medula, c1, c2, cranio], Grade((dz, 1., 1.), ("sup", "post", "esq"))

    def ligada(self, **opcoes):
        volumes, grade = self.anatomia(**opcoes)
        proposta, motivo = reconstruir(*(MascaraCompacta.de(v) for v in volumes[:2]), [MascaraCompacta.de(v) for v in volumes[2:]], grade)
        self.assertIsNone(motivo)
        tronco, medula = (np.asarray(m) for m in proposta[0])
        return tronco, medula, sorted(proposta[1]), proposta[2], grade

    def test_a_area_e_o_centro_passam_sem_degrau(self):
        for dz in (1.5, 2.5, 3.):
            with self.subTest(dz=dz):
                tronco, medula, fatias, topo, grade = self.ligada(dz=dz)
                faixa = range(fatias[0]-1, fatias[-1]+2)
                area = np.array([(tronco[z] | medula[z]).sum() for z in faixa], float)
                centro = np.array([ndi.center_of_mass(tronco[z] | medula[z]) for z in faixa])
                raio = np.diff(np.sqrt(area))
                self.assertLess(np.abs(raio).max(), 1.5*np.abs(raio).mean() + .1)
                self.assertLess(np.hypot(*np.diff(centro, axis=0).T).max(), .5*dz)
                self.assertFalse(tronco[:topo+1].any() or medula[topo+1:].any())
                self.assertTrue((medula[topo] & tronco[topo+1]).any())

    def test_arteria_rotulada_como_osso_nao_fura_a_medula(self):
        tronco, medula, fatias, _, _ = self.ligada(arteria=True)
        for z in fatias:
            corte = tronco[z] | medula[z]
            np.testing.assert_array_equal(ndi.binary_fill_holes(corte), corte)

    def test_sem_marco_ou_sem_plano_axial_o_par_fica_como_veio(self):
        volumes, grade = self.anatomia()
        imagens = [SimpleNamespace(ImagePositionPatient=(0, 0, 2.5*i), ImageOrientationPatient=(1, 0, 0, 0, 1, 0),
                                   PixelSpacing=(1., 1.)) for i in range(len(volumes[0]))]
        for torta, ossos in ((True, volumes[2:]), (False, [np.zeros_like(volumes[2])]*3)):
            with self.subTest(torta=torta):
                if torta:
                    imagens[0].ImageOrientationPatient = (1, 0, 0, 0, .8, .6)
                masks, notas = dict(zip((radai_juncao.TRONCO, radai_juncao.MEDULA), volumes)), {}
                saida = radai_juncao.ligar(masks, notas, imagens, grade, [MascaraCompacta.de(o) for o in ossos])
                self.assertFalse(saida["aplicada"])
                self.assertTrue(saida["motivo"])
                self.assertEqual(notas, {})
                self.assertIs(masks[radai_juncao.TRONCO], volumes[0])
                self.assertIs(masks[radai_juncao.MEDULA], volumes[1])
                imagens[0].ImageOrientationPatient = (1, 0, 0, 0, 1, 0)

    def topo(self, dz=2., marcada=True, inverter=False):
        """Medula cheia até o meio do C1 e, acima, o que a rede entrega: dois anéis, um C e uma casca, dentro do canal ósseo."""
        z, y, x = np.indices((round(80/dz), 44, 48))
        mm = z*dz
        raio = np.hypot((y-24)/.9, x-24-.12*(mm-40))
        medula = (raio < 8) & (mm < 50)
        oca = (raio < 8.5) & ((raio > 4) | (y > 24+8*(mm < 54)))
        medula |= oca & (mm >= 50) & (mm < 54)
        medula |= (raio < 8) & (raio > 5) & (y < 20) & (mm >= 54) & (mm < 58)
        c1 = (np.hypot(y-24, x-24) > 13) & (np.hypot(y-24, x-24) < 18) & (mm >= 46) & (mm < 60)
        c2 = (y > 6) & (y < 11) & (abs(x-24) < 5) & (mm >= 30) & (mm < 62 if marcada else mm < 90)
        volumes, sentido = [medula, c1, c2, np.zeros_like(c1)], ("inf" if inverter else "sup", "post", "esq")
        if inverter:
            volumes = [np.ascontiguousarray(v[::-1]) for v in volumes]
        return [MascaraCompacta.de(v) for v in volumes], Grade((dz, 1., 1.), sentido)

    def test_o_alto_da_medula_fecha_cheio_no_topo_de_c2(self):
        for dz in (1., 2., 3.):
            with self.subTest(dz=dz):
                (medula, *ossos), grade = self.topo(dz)
                (nova, fatias, fim), motivo = radai_juncao.fechar(medula, ossos, grade)
                self.assertIsNone(motivo)
                antes, m, osso = np.asarray(medula.cheia()), np.asarray(nova.cheia()), np.logical_or.reduce([o.cheia() for o in ossos])
                topo = np.flatnonzero(np.asarray(ossos[1].cheia()).any(axis=(1, 2)))[-1]
                cheios = np.flatnonzero(m.any(axis=(1, 2)))
                self.assertEqual((cheios[-1], fim), (topo, topo))
                self.assertEqual(len(cheios), cheios[-1]-cheios[0]+1)
                area = m.sum(axis=(1, 2))[cheios].astype(float)
                self.assertLess(np.abs(area/np.median(area)-1).max(), .2)
                for corte in m[cheios]:
                    self.assertEqual(ndi.label(corte)[1], 1)
                    np.testing.assert_array_equal(ndi.binary_fill_holes(corte), corte)
                self.assertFalse((m & ~antes & osso).any())
                centro = np.array([ndi.center_of_mass(c)[1] for c in m[cheios]])
                self.assertLess(np.abs(centro - (24 + .12*(cheios*dz-40))).max(), 2.5, "o trecho novo segue o eixo do canal")
                baixo = min(fatias)
                np.testing.assert_array_equal(m[:baixo], antes[:baixo])

    def test_o_fecho_e_o_mesmo_na_serie_invertida(self):
        a, b = (radai_juncao.fechar(v[0], v[1:], g)[0] for v, g in (self.topo(), self.topo(inverter=True)))
        np.testing.assert_array_equal(np.asarray(a[0].cheia()), np.asarray(b[0].cheia())[::-1])

    def test_sem_o_topo_de_c2_completa_so_o_que_a_rede_marcou(self):
        (medula, *ossos), grade = self.topo(marcada=False)
        antes = np.asarray(medula.cheia())
        nova, fatias, fim = radai_juncao.fechar(medula, ossos, grade)[0]
        m = np.asarray(nova.cheia())
        self.assertEqual(np.flatnonzero(m.any(axis=(1, 2)))[-1], np.flatnonzero(antes.any(axis=(1, 2)))[-1])
        self.assertTrue(fatias)

    def test_medula_ja_plana_no_topo_de_c2_nao_muda(self):
        (medula, *ossos), grade = self.topo()
        m = np.asarray(medula.cheia()).copy()
        m[25:31] = m[24]
        nova, motivo = radai_juncao.fechar(MascaraCompacta.de(m), ossos, grade)
        self.assertIsNone(nova)
        self.assertEqual(motivo, radai_juncao.ESTAVEL)

    def test_sem_tronco_na_entrega_a_medula_sai_fechada_no_arquivo(self):
        (medula, *ossos), _ = self.topo(dz=1.5)
        with tempfile.TemporaryDirectory() as tmp, patch.object(tempfile, "tempdir", tmp), patch.dict(
                os.environ, {"RADAI_CALIB_DIR": tmp, "RADAI_REGISTRO_DIR": tmp}):
            ct, forma, meta = Path(tmp) / "ct", medula.shape, {}
            with patch.multiple(fantoma, ROWS=forma[1], COLS=forma[2], PIXEL_MM=1., THICK_MM=1.5):
                fantoma.escreve_serie(str(ct), "FANTOMA", datetime(2026, 1, 1), forma[0])
            arquivo, mapa = engine.build_rtstruct(
                str(ct), {radai_juncao.MEDULA: np.asarray(medula.cheia()).copy()}, suavizar_mm=1., modalidade="CT",
                externo=np.ones(forma, bool), exigir_grade=True, meta=meta, ossos_juncao=ossos)
            self.assertTrue(meta["juncao_tronco_medula"]["topo_da_medula"]["aplicada"])
            ds = pydicom.dcmread(arquivo)
            por_z = {}
            for c in ds.ROIContourSequence[0].ContourSequence:
                p = np.asarray(c.ContourData, float).reshape(-1, 3)
                por_z.setdefault(round(p[0, 2], 2), []).append(np.ptp(p[:, :2], axis=0).prod())
            self.assertTrue(all(len(v) == 1 for v in por_z.values()), "um contorno por corte, sem furo")
            alto = [por_z[z][0] for z in sorted(por_z)[-8:]]
            self.assertLess(max(alto)/min(alto), 1.25)
            nota = str(ds.RTROIObservationsSequence[0].get("ROIObservationDescription", ""))
            self.assertIn("Topo da medula", nota)

    def test_na_ressonancia_o_alto_da_medula_tambem_fecha(self):
        import radai_output
        (medula, c1, c2, cranio), _ = self.topo(dz=3.)

        cruas = {"total_mr": {radai_juncao.MEDULA: medula}, "vertebrae_mr": {"vertebrae_C1": c1, "vertebrae_C2": c2}}
        ossos = radai_output.ossos_da_medula("MR", cruas)
        self.assertIs(ossos["vertebrae_C2"], c2)
        self.assertEqual(radai_output.ossos_da_medula("MR", {"total_mr": {}}), {})
        self.assertIs(radai_output.ossos_da_medula("CT", {"total_v3": {"vertebrae_C2": c1}})["vertebrae_C2"], c1)
        vazia = MascaraCompacta(medula.shape, None, None)
        with tempfile.TemporaryDirectory() as tmp, patch.object(tempfile, "tempdir", tmp), patch.dict(
                os.environ, {"RADAI_CALIB_DIR": tmp, "RADAI_REGISTRO_DIR": tmp}):
            rm, forma, meta = Path(tmp) / "rm", medula.shape, {}
            with patch.multiple(fantoma, ROWS=forma[1], COLS=forma[2], PIXEL_MM=1., THICK_MM=3.):
                fantoma.escreve_serie(str(rm), "FANTOMA", datetime(2026, 1, 1), forma[0])
            for f in rm.iterdir():
                ds = pydicom.dcmread(f)
                ds.Modality, ds.SOPClassUID = "MR", "1.2.840.10008.5.1.4.1.1.4"
                ds.file_meta.MediaStorageSOPClassUID = ds.SOPClassUID
                del ds.RescaleIntercept, ds.RescaleSlope
                ds.save_as(f)
            arquivo, _ = engine.build_rtstruct(
                str(rm), {radai_juncao.MEDULA: np.asarray(medula.cheia()).copy()}, suavizar_mm=1., modalidade="MR",
                exigir_grade=True, meta=meta, ossos_juncao=[ossos.get(k, vazia) for k in radai_juncao.OSSOS])
            self.assertTrue(meta["juncao_tronco_medula"]["topo_da_medula"]["aplicada"])
            por_z = {}
            for c in pydicom.dcmread(arquivo).ROIContourSequence[0].ContourSequence:
                p = np.asarray(c.ContourData, float).reshape(-1, 3)
                por_z.setdefault(round(p[0, 2], 2), []).append(np.ptp(p[:, :2], axis=0).prod())
            self.assertTrue(all(len(v) == 1 for v in por_z.values()), "um contorno por corte, sem furo")
            alto = [por_z[z][0] for z in sorted(por_z)[-5:]]
            self.assertLess(max(alto)/min(alto), 1.25)

    def test_vermelho_das_cocleas_na_tabela_e_na_exportacao(self):
        for lado, letra in (("left", "L"), ("right", "R")):
            for nome in ("cochlea_" + lado, "cochlea_" + lado + "@558", "Cochlea_" + letra,
                         "Cochlea_" + letra + "_ai", "Cochlea_" + letra + "_558"):
                self.assertEqual(engine._color(nome), [255, 0, 0], nome)
            self.assertNotEqual(engine._color("inner_ear_" + lado), [255, 0, 0])

    def test_o_trecho_novo_tem_o_mesmo_tracado_no_arquivo(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(tempfile, "tempdir", tmp), patch.dict(
                os.environ, {"RADAI_CALIB_DIR": tmp, "RADAI_REGISTRO_DIR": tmp}):
            ct = Path(tmp) / "ct"
            volumes, _ = self.anatomia(dz=1.5)
            with patch.multiple(fantoma, ROWS=volumes[0].shape[1], COLS=volumes[0].shape[2], PIXEL_MM=1., THICK_MM=1.5):
                fantoma.escreve_serie(str(ct), "FANTOMA", datetime(2026, 1, 1), len(volumes[0]))
            for tps, nivel, mm in ((engine.TPS_ECLIPSE, 4, 1.), (engine.TPS_MONACO, 4, 1.),
                                   (engine.TPS_ECLIPSE, 0, 1.), (engine.TPS_ECLIPSE, 4, 0)):
                with self.subTest(tps=tps, nivel=nivel, mm=mm), patch.object(engine, "tps_destino", return_value=tps):
                    self._conferir_study(ct, volumes, nivel, mm)

    def _conferir_study(self, ct, volumes, nivel, mm):
        z, y, x = np.indices(volumes[0].shape)
        entradas = {radai_juncao.TRONCO: volumes[0], radai_juncao.MEDULA: volumes[1],
                    "cochlea_left": (x-38)**2 + (y-22)**2 + 2*(z-44)**2 < 12,
                    "cochlea_right": (x-8)**2 + (y-22)**2 + 2*(z-44)**2 < 12}
        cfg = {"modo": "proprios", "cores": {"Cochlea_L_ai": [42, 74, 19]}}

        def gravar(nome, ossos):
            arquivo, meta = ct.parent / nome, {}
            with patch("radai_config.ler_nomes", return_value=cfg):
                preparo, _ = engine.build_rtstruct(str(ct), {k: m.copy() for k, m in entradas.items()}, suavizar_mm=mm, adiar=True,
                    modalidade="CT", externo=np.ones_like(volumes[0]), exigir_grade=True, meta=meta,
                    origem={radai_juncao.TRONCO: "cubero_hn"}, ossos_juncao=ossos,
                    perfil_contornos="padrao" if nivel else "fast", fast_nivel=nivel)
                try:
                    mapa, _ = preparo.gravar_selecao(set(entradas), str(arquivo), nomes={"Brainstem_ai": "Tronco"})
                finally:
                    preparo.liberar()
            ds = pydicom.dcmread(arquivo)
            numero = {r.ROIName: r.ROINumber for r in ds.StructureSetROISequence}
            seq = {r.ReferencedROINumber: r for r in ds.ROIContourSequence}
            notas = {o.ReferencedROINumber: str(getattr(o, "ROIObservationDescription", "")) for o in ds.RTROIObservationsSequence}
            return meta, mapa, {k: (seq[numero[n]], notas[numero[n]]) for k, n in mapa.items()}

        meta, mapa, novo = gravar("com.dcm", [MascaraCompacta.de(o) for o in volumes[2:]])
        _, _, sem = gravar("sem.dcm", None)
        juncao = meta["juncao_tronco_medula"]
        self.assertTrue(juncao["aplicada"])
        self.assertEqual(mapa[radai_juncao.TRONCO], "Tronco")
        self.assertEqual(list(novo["cochlea_left"][0].ROIDisplayColor), [42, 74, 19])
        self.assertEqual(list(novo["cochlea_right"][0].ROIDisplayColor), [255, 0, 0])
        de_z = {round(float(pydicom.dcmread(f, stop_before_pixels=True).ImagePositionPatient[2]), 2): f for f in ct.glob("*.dcm")}
        ordem = sorted(de_z)

        def aneis(roi):
            saida = {}
            for c in roi.ContourSequence:
                p = np.asarray(c.ContourData, float).reshape(-1, 3)
                saida.setdefault(ordem.index(round(p[0, 2], 2)), []).append(p[:, :2])
            return saida

        def tracado(p):
            v = np.roll(p, -1, axis=0) - p
            ang = np.angle(np.exp(1j*np.diff(np.unwrap(np.arctan2(v[:, 1], v[:, 0])), append=np.arctan2(*v[0][::-1]))))
            return np.hypot(*v.T).mean(), np.abs(ang).sum()/(2*np.pi)

        passos = {True: [], False: []}
        for k in (radai_juncao.TRONCO, radai_juncao.MEDULA):
            atual, original = aneis(novo[k][0]), aneis(sem[k][0])
            for i, grupo in atual.items():
                self.assertEqual(len(grupo), 1, (k, i))
                passo, giro = tracado(grupo[0])
                passos[i in juncao["fatias"]].append(passo)
                if nivel and mm:
                    self.assertLess(giro, 1.2, (k, i))
                if i not in juncao["fatias"]:
                    np.testing.assert_array_equal(grupo[0], original[i][0])
        self.assertTrue(passos[True])
        self.assertAlmostEqual(np.median(passos[True])/np.median(passos[False]), 1, delta=.2)
        for k in (radai_juncao.TRONCO, radai_juncao.MEDULA):
            self.assertIn("Juncao tronco-medula", novo[k][1])


if __name__ == "__main__":
    unittest.main()
