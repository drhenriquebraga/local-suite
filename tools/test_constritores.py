"""Parede da faringe ligada em todo corte. Todos os volumes deste teste são sintéticos."""
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import pydicom
from scipy import ndimage as ndi

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "app"), str(Path(__file__).resolve().parent)]
import radai_geom

SP = (2.5, 1.0, 1.0)
S, M, I = PARTES = tuple("pharyngeal_constrictor_" + p for p in ("superior", "middle", "inferior"))


class Caso(object):
    """Faringe com ar, coluna logo atrás e os três constritores em volta: o vão da linha média, um corte vazio, outro com um
    pixel só, a cauda solta e uma ponta do superior com o rótulo do inferior."""

    def __init__(self):
        z, y, x = np.indices((30, 64, 70))
        self.z, self.meio = z, np.abs(x - 35)
        luz = ((y - 25) / 6.5)**2 + ((x - 35) / 11.5)**2 <= 1
        self.osso = (y > 34) & (y < 52) & (self.meio < 14)
        self.carotida = (y - 36)**2 + (x - 18)**2 <= 9
        self.hu = np.where(luz, -1000., np.where(self.osso, 600., 50.)).astype(np.float32)
        perto = ndi.distance_transform_edt(~luz[0])
        lamina = np.broadcast_to((perto > 0) & (perto <= 3) & (y[0] >= 27), z.shape) & ~self.osso & ~self.carotida
        self.inteira = lamina & (z >= 3) & (z <= 27)
        self.masks = {S: lamina & (z >= 20) & (z <= 27), M: lamina & (z >= 11) & (z <= 19), I: lamina & (z >= 3) & (z <= 10)}
        troca = lamina & ((z == 19) | (z == 20))
        self.masks[S] = (self.masks[S] & ~troca) | (troca & (x > 35))
        self.masks[M] = (self.masks[M] & ~troca) | (troca & (x <= 35))
        vao = ((z >= 18) & (z <= 21) & (self.meio < 6)) | (z == 10) | ((z == 3) & (self.meio < 8))
        vao |= (z == 14) & ~((y == 33) & (x == 35))
        for k in PARTES:
            self.masks[k] &= ~vao
        self.masks[I][2, 33, 35] = True
        trocado = self.masks[S] & (z == 26) & (x < 24)
        self.masks[S] &= ~trocado
        self.masks[I] |= trocado
        self.falhas = (3, 10, 14, 18, 19, 20, 21)
        self.masks.update({"vertebrae_C3": self.osso, "common_carotid_artery_left": self.carotida})

    def parede(self, masks):
        return np.logical_or.reduce([masks[k] for k in PARTES])


def pecas(m):
    """Partes da parede em cada corte. Menos de 4 mm² não é parede."""
    return [ndi.label(c, np.ones((3, 3)))[1] if c.sum() >= 4 else 0 for c in m]


class Ligacao(unittest.TestCase):
    def roda(self, caso, vira=(1, 1, 1)):
        import radai_constritores as C
        sentido = tuple(p if v == 1 else o for v, p, o in zip(vira, ("sup", "post", "esq"), ("inf", "ant", "dir")))
        corte = tuple(slice(None, None, v) for v in vira)
        masks, falas = {k: m[corte].copy() for k, m in caso.masks.items()}, []
        notas = C.na_serie(masks, radai_geom.Grade(SP, sentido), caso.hu[corte], log=falas.append)
        return {k: np.asarray(m)[corte] for k, m in masks.items()}, notas, falas

    def test_todo_corte_sai_ligado_e_os_tres_se_tocam(self):
        caso = Caso()
        antes = pecas(caso.parede(caso.masks))
        self.assertTrue(all(antes[z] != 1 for z in caso.falhas))
        for vira in ((1, 1, 1), (-1, -1, -1)):
            with self.subTest(vira=vira):
                masks, notas, _ = self.roda(caso, vira)
                parede = caso.parede(masks)
                self.assertEqual(pecas(parede), [int(3 <= z <= 27) for z in range(30)])
                self.assertTrue(all((a & b).any() for a, b in zip(parede[3:27], parede[4:28])))
                for a, b in ((S, M), (M, I)):
                    self.assertTrue((ndi.binary_dilation(masks[a]) & masks[b]).any(), (a, b))
                    self.assertFalse((masks[a] & masks[b]).any())

                dono = [[k for k in PARTES if masks[k][z].any()] for z in range(27, 2, -1)]
                self.assertTrue(all(len(d) == 1 for d in dono))
                self.assertEqual([d[0] for d in dono], sorted((d[0] for d in dono), key=PARTES.index))
                self.assertIn("ligada por codigo", notas[S])
                self.assertIn("conferir", notas[I])

    def test_so_entra_o_que_falta_e_so_no_tecido(self):
        caso = Caso()
        masks, _, _ = self.roda(caso)
        antes, depois = caso.parede(caso.masks), caso.parede(masks)
        novo = depois & ~antes
        bons = [z for z in range(3, 28) if z not in caso.falhas]
        np.testing.assert_array_equal(depois[bons], antes[bons])
        self.assertTrue(depois[antes & (caso.z > 2)].all())
        self.assertFalse(depois[2].any())
        self.assertTrue(((caso.hu[novo] > -200) & (caso.hu[novo] < 250)).all())
        self.assertFalse((novo & (caso.osso | caso.carotida)).any())
        for k in ("vertebrae_C3", "common_carotid_artery_left"):
            np.testing.assert_array_equal(masks[k], caso.masks[k])
        self.assertGreater((novo & caso.inteira).sum(), .75 * novo.sum())
        for z in (18, 19, 20, 21):
            meio = depois[z][:, 32:39].sum(0)
            self.assertTrue((meio >= 2).all() and (meio <= 4).all(), (z, meio))

    def test_vertebra_que_chega_a_luz_e_ruido_da_tc_nao_interrompem_a_faixa(self):
        caso = Caso()
        clara = (caso.z >= 18) & (caso.z <= 21) & (np.indices(caso.z.shape)[1] < 36) & (caso.meio < 7) & (caso.hu > -200)
        caso.hu += np.random.default_rng(1).normal(0, 60, caso.hu.shape).astype(np.float32)
        caso.hu[clara] = 320
        caso.masks["vertebrae_C3"] = caso.osso | (clara & (np.indices(caso.z.shape)[1] > 25))
        masks, _, _ = self.roda(caso)
        antes, parede = caso.parede(caso.masks), caso.parede(masks)
        self.assertEqual(pecas(parede), [int(3 <= z <= 27) for z in range(30)])
        da_luz = ndi.distance_transform_edt(caso.hu > -200, sampling=SP)
        self.assertLessEqual(da_luz[parede & ~antes & caso.masks["vertebrae_C3"]].max(), 2.5)
        for z in caso.falhas:
            np.testing.assert_array_equal(ndi.binary_fill_holes(parede[z]), parede[z])
            self.assertGreaterEqual(parede[z][:, 32:39].sum(0).min(), 2, z)

    def test_vao_ocupado_por_outro_orgao_fica_e_o_medico_e_avisado(self):
        caso = Caso()
        outro = caso.masks["esophagus"] = (caso.meio < 9) & (np.indices(caso.z.shape)[1] > 25) & (caso.hu > -200) & ~caso.osso
        for k in PARTES:
            caso.masks[k] &= ~outro
        masks, notas, _ = self.roda(caso)
        self.assertTrue(all("aberta: conferir" in notas[k] for k in PARTES))
        self.assertFalse((caso.parede(masks) & outro).any())

    def test_musculo_que_a_rede_nao_achou_nao_e_inventado(self):
        for falta in PARTES:
            with self.subTest(falta=falta):
                caso = Caso()
                caso.masks.pop(falta)
                masks, notas, _ = self.roda(caso)
                self.assertNotIn(falta, masks)
                self.assertNotIn(falta, notas)

    def test_musculos_lado_a_lado_nos_mesmos_cortes_nao_somem(self):
        caso = Caso()
        lado = np.indices(caso.z.shape)[2]
        for k, perto in zip(PARTES, (lado < 30, (lado >= 30) & (lado <= 40), lado > 40)):
            caso.masks[k] = caso.inteira & perto & (caso.z != 14)
        for vira in ((1, 1, 1), (-1, -1, -1)):
            with self.subTest(vira=vira):
                masks, notas, _ = self.roda(caso, vira)
                for k in PARTES:
                    self.assertTrue(masks[k][caso.masks[k]].all(), k)
                    self.assertTrue(masks[k][14].any(), k)
                    self.assertIn("ligada por codigo em 1 corte(s)", notas[k])
                self.assertEqual(pecas(caso.parede(masks)), [int(3 <= z <= 27) for z in range(30)])
                self.assertEqual(sum(m.sum() for m in map(masks.get, PARTES)), caso.parede(masks).sum())

    def test_parede_inteira_nao_muda(self):
        caso = Caso()
        for k, (a, b) in zip(PARTES, ((20, 27), (11, 19), (3, 10))):
            caso.masks[k] = caso.inteira & (caso.z >= a) & (caso.z <= b)
        masks, notas, falas = self.roda(caso)
        self.assertEqual((notas, falas), ({}, []))
        for k in PARTES:
            np.testing.assert_array_equal(masks[k], caso.masks[k])


class NoMotor(unittest.TestCase):
    """A ligação com a montagem e o contorno que sai no arquivo."""

    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory(prefix="radai_constritores_", ignore_cleanup_errors=True)
        os.environ.setdefault("RADAI_CALIB_DIR", cls.pasta.name)
        import engine
        cls.E = engine

    def test_vem_depois_da_laringe_e_entra_na_receita(self):
        self.assertGreater(self.E.ORDEM_DO_FULL.index(("constritores", "parede da faringe ligada")),
                           self.E.ORDEM_DO_FULL.index(("construcoes", "no_fim")))
        self.assertIn("radai_constritores", self.E.MODULOS_DO_POS)

    def test_o_que_a_ligacao_le_continua_na_memoria_e_nao_faz_rodar_outra_rede(self):
        E, tem = self.E, {S, M, I, "vertebrae_C3", "trachea", "thyroid_gland", "femur_left", "hyoid", "cricoid_cartilage"}
        plano = E.plano_de_rotulos({S}, tem)
        self.assertTrue({S, M, I, "vertebrae_C3", "trachea", "thyroid_gland"} <= plano)
        self.assertFalse({"femur_left", "hyoid", "cricoid_cartilage"} & plano)
        self.assertNotIn(S, E.plano_de_rotulos({"trachea"}, tem))

    def test_todo_corte_do_arquivo_tem_a_parede_ligada(self):
        import make_test_series as fantoma
        E, caso = self.E, Caso()
        grade = radai_geom.Grade(SP, ("sup", "post", "esq"))
        fora, meta = E.preparar_full(dict(caso.masks), grade=grade, volume_hu=caso.hu, modalidade="CT", para=set(PARTES))
        ct = Path(self.pasta.name) / "ct"
        with patch.multiple(fantoma, ROWS=64, COLS=70, PIXEL_MM=1., THICK_MM=2.5):
            fantoma.escreve_serie(str(ct), "FANTOMA", datetime(2026, 1, 1), 30)
        for tps in (E.TPS_ECLIPSE, E.TPS_MONACO):
            with self.subTest(tps=tps), patch.object(E, "tps_destino", return_value=tps):
                arquivo = str(ct.parent / ("%s.dcm" % tps))
                preparo, _ = E.build_rtstruct(str(ct), {k: np.asarray(fora[k]) for k in PARTES}, suavizar_mm=1., adiar=True,
                                              modalidade="CT", externo=np.ones(caso.hu.shape, bool), exigir_grade=True,
                                              observacoes=meta["observacoes"])
                try:
                    preparo.gravar_selecao(set(PARTES), arquivo)
                finally:
                    preparo.liberar()
                ds = pydicom.dcmread(arquivo)
                fino = {}
                for roi in ds.ROIContourSequence:
                    for c in roi.ContourSequence:
                        p = np.asarray(c.ContourData, float).reshape(-1, 3)
                        img = fino.setdefault(round(p[0, 2], 2), np.zeros((700, 700), np.uint8))
                        cv2.fillPoly(img, [np.round((p[:, :2] + 120) * 3).astype(np.int32)], 1)
                partidos = [z for z, img in fino.items() if ndi.label(img, np.ones((3, 3)))[1] != 1]
                self.assertEqual((len(fino), partidos), (25, []))
                self.assertTrue(any("Parede da faringe ligada" in str(getattr(o, "ROIObservationDescription", ""))
                                    for o in ds.RTROIObservationsSequence))


if __name__ == "__main__":
    unittest.main(verbosity=1)
