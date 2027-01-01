"""Copiar o contorno para o corte vizinho: servidor, desfazer, RTSTRUCT e séries oblíquas."""
from pathlib import Path
import hashlib
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.stdout.reconfigure(encoding="utf-8")
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "app"), str(Path(__file__).resolve().parent)]
import _cleanup

os.environ.setdefault("RADAI_CALIB_DIR", _cleanup.temporaria("radai_copiar_calib_"))
import numpy as np
import pydicom
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, MRImageStorage, generate_uid

import radai_contour_edit as nucleo

PLANOS = {"axial": 0, "coronal": 1, "sagittal": 2}
RETA = np.eye(3)
PES_PRIMEIRO = np.diag([-1., 1., -1.])


def giro(em_x, em_y=0):
    cx, sx, cy, sy = [f(np.deg2rad(g)) for g in (em_x, em_y) for f in (np.cos, np.sin)]
    return np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])


def serie(pasta, forma=(9, 32, 36), espaco=(3., 1., 1.), direcao=RETA, modalidade="CT", pixels=None):
    """Série sintética em disco. Devolve (uid, arquivos)."""
    estudo, uid, quadro = [generate_uid() for _ in range(3)]
    classe = CTImageStorage if modalidade == "CT" else MRImageStorage
    arquivos = []
    for k in range(forma[0]):
        meta = FileMetaDataset()
        meta.TransferSyntaxUID, meta.MediaStorageSOPClassUID = ExplicitVRLittleEndian, classe
        meta.MediaStorageSOPInstanceUID = generate_uid()
        arquivo = Path(pasta) / ("CT_%03d.dcm" % k)
        ds = FileDataset(str(arquivo), {}, file_meta=meta, preamble=bytes(128))
        ds.SOPInstanceUID, ds.SOPClassUID = meta.MediaStorageSOPInstanceUID, classe
        ds.SeriesInstanceUID, ds.StudyInstanceUID, ds.FrameOfReferenceUID = uid, estudo, quadro
        ds.PatientName = ds.PatientID = "SINTETICO"
        ds.PatientBirthDate = ds.StudyDate = ds.SeriesDate = "20000101"
        ds.StudyTime = ds.SeriesTime = "120000"
        ds.StudyID, ds.SeriesNumber, ds.InstanceNumber, ds.Modality = "1", 1, k + 1, modalidade
        ds.SeriesDescription = ds.StudyDescription = "Serie sintetica"
        ds.PatientSex = ""
        ds.Rows, ds.Columns = forma[1:]
        ds.PixelSpacing, ds.SliceThickness = list(espaco[1:]), espaco[0]
        ds.ImageOrientationPatient = [float(v) for v in direcao[:, :2].T.ravel()]
        ds.ImagePositionPatient = [float(v) for v in np.array([-20., 15., 40.]) + k * espaco[0] * direcao[:, 2]]
        ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
        ds.BitsAllocated = ds.BitsStored = 16
        ds.HighBit, ds.PixelRepresentation = 15, 1
        ds.RescaleSlope, ds.RescaleIntercept = 1, 0
        ds.PixelData = (np.zeros(forma[1:]) if pixels is None else pixels[k]).astype("<i2").tobytes()
        pydicom.dcmwrite(arquivo, ds, write_like_original=False)
        arquivos.append(arquivo)
    return uid, arquivos


def sessao(forma=(7, 12, 14), espaco=(3., 1., 1.), direcao=RETA):
    """Sessão só em memória, com A (a copiada) e B (a que não pode mudar)."""
    geo = dict(volume=np.zeros(forma, np.int16), spacing=espaco, origin=np.zeros(3), direction=direcao, files=[],
               headers=[{}], uid="1.2.3", frame="1.2.4", mono1=False)
    with mock.patch.object(nucleo, "load_geometry", return_value=geo), \
            mock.patch.object(nucleo.Session, "_find_rs", return_value={}):
        s = nucleo.Session(Path("."), "1.2.3", [])
    s.new_roi("A_ai", [255, 60, 60])
    s.new_roi("B_ai", [60, 160, 255])
    rng = np.random.default_rng(3)
    for n in (1, 2):
        s.mask(n)[:] = rng.random(forma) < .3
        s.bump(n)
    s.undo_stack.clear()
    return s


def desenhar(s, plano, indice, mascara):
    """Troca só um corte, sem passar pelo histórico."""
    nucleo._plane(s.mask(1), PLANOS[plano], indice)[:] = mascara
    s.bump(1)


def corte(m, plano, indice):
    return nucleo._plane(m, PLANOS[plano], indice)


class Copiar(unittest.TestCase):
    def recusa(self, codigo, s, *args):
        antes = (s.mask(1).copy(), s.revision, len(s.undo_stack))
        with self.assertRaises(nucleo.EditError) as erro:
            s.copy_slice(*args)
        self.assertEqual(erro.exception.code, codigo)
        np.testing.assert_array_equal(s.mask(1), antes[0])
        self.assertEqual((s.revision, len(s.undo_stack)), antes[1:])

    def test_os_tres_planos_e_os_dois_sentidos(self):
        for plano, eixo in PLANOS.items():
            for prefixo in ("lps_", ""):
                for passo in (1, -1):
                    with self.subTest(plano=prefixo + plano, passo=passo):
                        s = sessao()
                        i = 3
                        desenhar(s, plano, i + passo, False)
                        antes, outra, origem = s.mask(1).copy(), s.mask(2).copy(), corte(s.mask(1), plano, i).copy()
                        r = s.copy_slice(1, prefixo + plano, i, passo)
                        esperado = antes.copy()
                        corte(esperado, plano, i + passo)[:] = origem
                        np.testing.assert_array_equal(s.mask(1), esperado)
                        np.testing.assert_array_equal(s.mask(2), outra)
                        self.assertEqual(r["copied"], {"from": i, "to": i + passo, "changed": int(origem.sum())})
                        self.assertEqual((len(s.undo_stack), r["can_undo"], r["revision"]), (1, True, s.revision))
                        self.assertEqual(s.anchors[1], {(eixo + (3 if prefixo else 0), i + passo)})

    def test_primeiro_e_ultimo_corte_nao_tem_vizinho_de_um_lado(self):
        s = sessao()
        for plano, eixo in PLANOS.items():
            for prefixo in ("lps_", ""):
                self.recusa("NO_NEIGHBOR_SLICE", s, 1, prefixo + plano, 0, -1)
                self.recusa("NO_NEIGHBOR_SLICE", s, 1, prefixo + plano, s.mask(1).shape[eixo] - 1, 1)
        for passo, i in ((1, 0), (-1, 6)):
            self.assertEqual(s.copy_slice(1, "lps_axial", i, passo, "replace")["copied"]["to"], i + passo)

    def test_origem_vazia(self):
        s = sessao()
        desenhar(s, "axial", 3, False)
        for modo in (None, "replace", "add"):
            self.recusa("EMPTY_SLICE", s, 1, "lps_axial", 3, 1, modo)

    def test_destino_ocupado_so_muda_com_a_resposta(self):
        for plano in PLANOS:
            for prefixo in ("lps_", ""):
                with self.subTest(plano=prefixo + plano):
                    s = sessao()
                    antes, outra, rev = s.mask(1).copy(), s.mask(2).copy(), s.revision
                    r = s.copy_slice(1, prefixo + plano, 3, 1)
                    self.assertEqual(r, dict(occupied=True, target=4, session=s.id, revision=rev,
                                             polygons=s.overlay(1, prefixo + plano, 3)["polygons"]))
                    np.testing.assert_array_equal(s.mask(1), antes)
                    self.assertEqual((s.revision, s.undo_stack), (rev, []))
                    for modo in ("replace", "add"):
                        r = s.copy_slice(1, prefixo + plano, 3, 1, modo)
                        esperado, a, b = antes.copy(), corte(antes, plano, 3), corte(antes, plano, 4)
                        corte(esperado, plano, 4)[:] = a if modo == "replace" else a | b
                        np.testing.assert_array_equal(s.mask(1), esperado)
                        self.assertEqual(r["polygons"], s.overlay(1, prefixo + plano, 4)["polygons"])
                        self.assertEqual(r["copied"]["changed"], int((a != b).sum() if modo == "replace" else (a & ~b).sum()))
                        s.history()
                    np.testing.assert_array_equal(s.mask(2), outra)

    def test_origem_igual_ao_destino_nao_cria_desfazer(self):
        s = sessao()
        desenhar(s, "axial", 4, corte(s.mask(1), "axial", 3))
        rev = s.revision
        for modo in (None, "replace", "add"):
            r = s.copy_slice(1, "lps_axial", 3, 1, modo)
            self.assertEqual(r["copied"], {"from": 3, "to": 4, "changed": 0})
            self.assertEqual((s.revision, s.undo_stack, r["can_undo"]), (rev, [], False))

    def test_entrada_invalida(self):
        s = sessao()
        desenhar(s, "axial", 4, False)
        for passo in (0, 2, -2, True, 1.0, "1", None, [1]):
            self.recusa("INVALID_INPUT", s, 1, "lps_axial", 3, passo)
        for modo in ("", "Replace", True, 0, ["add"], {}):
            self.recusa("INVALID_INPUT", s, 1, "lps_axial", 3, 1, modo)
        self.recusa("INVALID_PLANE", s, 1, "lps_outro", 3, 1)
        self.recusa("INVALID_SLICE", s, 1, "lps_axial", 7, -1)
        self.recusa("INVALID_SLICE", s, 1, "lps_axial", 3., 1)
        self.recusa("INVALID_ROI", s, 9, "lps_axial", 3, 1)

    def test_estrutura_so_para_ver(self):
        s = sessao()
        desenhar(s, "axial", 4, False)
        s.rois[1].update(editable=False, reason="Contorno original.")
        with self.assertRaises(nucleo.EditError) as erro:
            s.copy_slice(1, "lps_axial", 3, 1)
        self.assertEqual((erro.exception.code, s.undo_stack), ("UNSUPPORTED_CONTOUR", []))

    def test_dois_contornos_e_um_furo_saem_iguais_voxel_a_voxel(self):
        for plano, eixo in PLANOS.items():
            with self.subTest(plano=plano):
                s = sessao((24, 24, 24))
                s.mask(1)[:] = False
                figura = np.zeros((24, 24), bool)
                figura[3:13, 2:12] = True
                figura[6:10, 5:9] = False
                figura[7, 6] = True
                figura[15:20, 14:22] = True
                desenhar(s, plano, 10, figura)
                for passo, i in ((1, 10), (1, 11), (-1, 10)):
                    s.copy_slice(1, "lps_" + plano, i, passo)
                for i in range(24):
                    np.testing.assert_array_equal(corte(s.mask(1), plano, i), figura if 9 <= i <= 12 else False)
                self.assertEqual(len(s.overlay(1, "lps_" + plano, 12)["polygons"]), 4)

    def test_desfazer_e_refazer_uma_copia_por_vez(self):
        s = sessao((9, 12, 14))
        for i in range(4, 7):
            desenhar(s, "axial", i, False)
        outra = s.mask(2).copy()
        guardados = [s.mask(1).copy()]
        for i in range(3, 6):
            s.copy_slice(1, "lps_axial", i, 1)
            guardados.append(s.mask(1).copy())
        self.assertEqual([len(s.undo_stack), len(s.redo_stack)], [3, 0])
        for refazer, ordem in ((False, (2, 1, 0)), (True, (1, 2, 3))):
            for n in ordem:
                s.history(refazer)
                np.testing.assert_array_equal(s.mask(1), guardados[n])
                np.testing.assert_array_equal(s.mask(2), outra)
                self.assertEqual(s.anchors.get(1, set()), {(3, i) for i in range(4, 4 + n)})
        for i in (0, 1, 2, 3, 7, 8):
            np.testing.assert_array_equal(s.mask(1)[i], guardados[0][i])

    def test_a_interpolacao_parte_do_corte_copiado(self):
        s = sessao((12, 24, 24))
        s.mask(1)[:] = False
        s.bump(1)
        s.stroke(1, "lps_axial", 2, [[.3, .3]], 6)
        s.copy_slice(1, "lps_axial", 2, 1)
        s.stroke(1, "lps_axial", 8, [[.6, .6]], 6)
        self.assertEqual(s.interpolate(1, "lps_axial")["intervals"], [[3, 8]])

    def test_copias_em_sequencia_nao_impedem_a_interpolacao_de_estrutura_de_arquivo(self):
        s = sessao((14, 24, 24))
        s.mask(1)[:] = False
        s.mask(1)[2, 5:12, 5:12] = s.mask(1)[9, 10:20, 10:20] = True
        s.bump(1)
        for i, esperado in ((2, [[3, 9]]), (3, [[4, 9]]), (4, [[5, 9]])):
            s.copy_slice(1, "lps_axial", i, 1)
            self.assertEqual(s.interpolate(1, "lps_axial")["intervals"], esperado)

    def test_a_memoria_e_contada_antes_de_copiar(self):
        s = sessao()
        with mock.patch.object(nucleo, "MAX_MEMORY", 0):
            self.recusa("RESOURCE_LIMIT", s, 1, "lps_axial", 3, 1)


class SeriesGiradas(unittest.TestCase):
    """O destino é conferido pela posição de cada voxel no paciente, sem usar a grade do editor."""

    def alturas(self, s, m, eixo):
        i = np.argwhere(m)[:, ::-1] * s.geo["spacing"][::-1]
        lps = i @ s.geo["direction"].T + s.geo["origin"]
        cantos = np.array(np.meshgrid(*[(0, n - 1) for n in m.shape], indexing="ij")).reshape(3, -1).T
        menor = (cantos[:, ::-1] * s.geo["spacing"][::-1] @ s.geo["direction"].T + s.geo["origin"]).min(axis=0)
        k = (lps - menor)[:, 2 - eixo] / s.display.spacing[eixo]
        return np.floor(k + .5).astype(int), np.delete(lps, 2 - eixo, axis=1)

    def test_o_destino_e_a_fatia_vizinha_e_nada_sai_do_lugar(self):
        casos = {"mesa inclinada": giro(20), "RM obliqua": giro(35, 15), "RM coronal": giro(78), "pes primeiro": PES_PRIMEIRO}
        for nome, direcao in casos.items():
            for plano, eixo in PLANOS.items():
                for passo in (1, -1):
                    with self.subTest(serie=nome, plano=plano, passo=passo):
                        s = sessao((40, 96, 96), direcao=direcao)
                        s.mask(1)[:] = False
                        s.bump(1)
                        outra, meio = s.mask(2).copy(), s.display.shape[eixo] // 2
                        lados = [s.display.shape[j] * s.display.spacing[j] for j in range(3) if j != eixo]
                        t = np.linspace(0, 2 * np.pi, 60)
                        s.stroke(1, "lps_" + plano, meio, np.c_[.5 + 15 * np.cos(t) / lados[1], .5 + 15 * np.sin(t) / lados[0]].tolist(),
                                 operation="polygon")
                        origem = s.mask(1).copy()
                        _, ref = self.alturas(s, origem, eixo)
                        for n in range(1, 7):
                            antes = s.mask(1).copy()
                            r = s.copy_slice(1, "lps_" + plano, meio + (n - 1) * passo, passo)
                            novo = s.mask(1) & ~antes
                            self.assertFalse((antes & ~s.mask(1)).any())
                            self.assertEqual(r["copied"]["changed"], int(novo.sum()))
                            fatia, onde = self.alturas(s, novo, eixo)
                            self.assertEqual(set(fatia), {meio + n * passo})
                            self.assertLess(np.abs(onde.mean(0) - ref.mean(0)).max(), 2.1, n)
                            self.assertTrue(.75 < len(onde) / len(ref) < 1.3, (n, len(onde), len(ref)))
                        np.testing.assert_array_equal(s.mask(1) & origem, origem)
                        np.testing.assert_array_equal(s.mask(2), outra)
                        for _ in range(6):
                            s.history()
                        np.testing.assert_array_equal(s.mask(1), origem)

    def cilindro(self, forma, espaco, direcao, eixo, furo=0):
        """Sessão com um cilindro de 15 mm de raio, perpendicular ao plano, em todos os cortes."""
        s = sessao(forma, espaco, direcao)
        i = np.argwhere(np.ones(forma, bool))[:, ::-1] * espaco[::-1] @ direcao.T
        r = np.delete(i - i.mean(0), 2 - eixo, axis=1)
        s.mask(1)[:] = (((r ** 2).sum(1) <= 225) & ((r ** 2).sum(1) >= furo ** 2)).reshape(forma)
        s.bump(1)
        return s

    def disco(self, s, eixo, indice, raio, centro=(0, 0), numero=1, operacao="polygon"):
        lados = [s.display.shape[j] * s.display.spacing[j] for j in range(3) if j != eixo]
        t = np.linspace(0, 2 * np.pi, 60)
        s.stroke(numero, "lps_" + list(PLANOS)[eixo], indice, np.c_[.5 + (centro[1] + raio * np.cos(t)) / lados[1],
                                                                    .5 + (centro[0] + raio * np.sin(t)) / lados[0]].tolist(), operation=operacao)

    def test_a_fatia_e_a_mesma_que_o_pincel_alcanca(self):
        for forma, espaco, direcao in (((9, 12, 14), (3., 1., 1.), RETA), ((9, 12, 14), (3., 1., 1.), PES_PRIMEIRO), ((12, 60, 60), (5., .5, .5), giro(-15)),
                                       ((12, 40, 40), (5., 1., 1.), giro(80, 20)), ((20, 40, 40), (2., 1., 1.), giro(45, 45))):
            g = sessao(forma, espaco, direcao).display
            for eixo in range(3):
                for k in (0, g.shape[eixo] // 2, g.shape[eixo] - 1):
                    onde, y, x = g.slab(eixo, k)
                    escolha = np.random.default_rng(k).random([n for j, n in enumerate(g.shape) if j != eixo]) < .5
                    for quais in (escolha, ~escolha):
                        pincel, fatia = np.zeros(forma, bool), np.zeros(forma, bool)
                        g.apply_plane(pincel, eixo, k, quais, True)
                        fatia.ravel()[onde] = quais[y, x]
                        np.testing.assert_array_equal(fatia, pincel)
                    self.assertEqual(len(np.unique(onde)), len(onde))

    def test_estrutura_continua_com_corte_grosso_copia_o_que_esta_na_tela(self):
        from scipy.ndimage import distance_transform_edt, label
        for nome, direcao in {"mesa 15": giro(-15), "mesa 10": giro(10), "RM 10 e 5": giro(10, 5)}.items():
            for plano, eixo in PLANOS.items():
                s = self.cilindro((24, 130, 130), (5., .5, .5), direcao, eixo, furo=4)
                cheio, meio = s.mask(1).copy(), s.display.shape[eixo] // 2
                for i in range(meio - 12, meio + 12):
                    np.testing.assert_array_equal(s.display.trace(cheio, eixo, i), s.display.sample(cheio, eixo, i), "%s %s %d" % (nome, plano, i))
                for i in range(meio - 2, meio + 2):
                    with self.subTest(serie=nome, plano=plano, corte=i):
                        s.mask(1)[:] = cheio
                        s.bump(1)
                        s.copied = None
                        tela = s.display.sample(cheio, eixo, i)
                        ask = s.copy_slice(1, "lps_" + plano, i, 1)
                        if ask.get("occupied"):
                            self.assertEqual(ask["polygons"], s.overlay(1, "lps_" + plano, i)["polygons"])
                        s.copy_slice(1, "lps_" + plano, i, 1, "replace")
                        onde, y, x = s.display.slab(eixo, i + 1)
                        np.testing.assert_array_equal(s.mask(1).ravel()[onde], tela[y, x])
                        fora = distance_transform_edt(~tela, sampling=np.delete(s.display.spacing, eixo))
                        destino = s.display.sample(s.mask(1), eixo, i + 1)
                        self.assertLess(fora[destino].max(), 2.6 if eixo else 1.1)
                        self.assertEqual(label(~destino)[1], 2)

    def test_no_fim_da_estrutura_a_copia_sai_inteira(self):
        for direcao in (giro(-15), giro(10, 5)):
            s = self.cilindro((24, 130, 130), (5., .5, .5), direcao, 0)
            cheio, meio = s.mask(1).copy(), s.display.shape[0] // 2
            for k in range(meio + 1, s.display.shape[0]):
                s.mask(1).ravel()[s.display.slab(0, k)[0]] = False
            s.bump(1)
            for i in range(meio, meio + 3):
                self.assertTrue(s.copy_slice(1, "lps_axial", i, 1)["copied"]["changed"])
                onde = s.display.slab(0, i + 1)[0]
                a, b = s.mask(1).ravel()[onde], cheio.ravel()[onde]
                self.assertGreater(2 * (a & b).sum() / (a.sum() + b.sum()), .85)

    def test_contorno_novo_ao_lado_de_outro_que_continua_nos_vizinhos(self):
        s = self.cilindro((24, 160, 160), (5., .5, .5), giro(-15), 0)
        meio = s.display.shape[0] // 2
        antes = s.mask(1).copy()
        self.disco(s, 0, meio, 9, (0, 28))
        self.assertTrue(s.copy_slice(1, "lps_axial", meio, 1, "replace")["copied"]["changed"])
        onde, y, x = s.display.slab(0, meio + 1)
        ao_lado = x > (s.display.shape[2] - 1) / 2 + 18 / s.display.spacing[2]
        self.assertFalse(antes.ravel()[onde][ao_lado].any())
        esperado = np.hypot((y - (s.display.shape[1] - 1) / 2) * s.display.spacing[1], (x - (s.display.shape[2] - 1) / 2) * s.display.spacing[2] - 28) <= 9
        a = s.mask(1).ravel()[onde][ao_lado]
        self.assertGreater(2 * (a & esperado[ao_lado]).sum() / (a.sum() + esperado[ao_lado].sum()), .6)

    def test_o_que_falta_vem_do_ponto_mais_proximo_em_milimetros(self):
        s = sessao((24, 60, 60), (4., .5, .5), giro(10, 20))
        s.mask(1)[:] = False
        eixo, meio = 1, s.display.shape[1] // 2
        self.disco(s, eixo, meio, 12)
        fatia = np.zeros(s.mask(1).shape, bool)
        fatia.ravel()[s.display.slab(eixo, meio)[0]] = True
        sabe = np.argwhere(s.display.sample(fatia, eixo, meio))
        tela, forma = s.display.sample(s.mask(1), eixo, meio), s.display.trace(s.mask(1), eixo, meio)
        self.assertGreater(forma.sum(), tela.sum())
        lado = np.delete(s.display.spacing, eixo)
        self.assertGreater(max(lado) / min(lado), 1.3)
        for p in np.argwhere(forma & ~tela):
            d = np.hypot(*((sabe - p) * lado).T)
            self.assertTrue(tela[tuple(sabe[d < d.min() + 1e-6].T)].any(), p)

    def test_a_forma_guardada_so_vale_para_a_copia_seguinte(self):
        def montar():
            s = sessao((40, 60, 60), direcao=giro(20))
            s.mask(1)[:] = s.mask(2)[:] = False
            meio = s.display.shape[0] // 2
            self.disco(s, 0, meio, 12)
            self.disco(s, 0, meio + 1, 6, (3, 14), numero=2)
            return s, meio

        s, meio = montar()
        forma = s.display.trace(s.mask(1), 0, meio)
        for i in range(meio, meio + 3):
            s.copy_slice(1, "lps_axial", i, 1)
            onde, y, x = s.display.slab(0, i + 1)
            np.testing.assert_array_equal(s.mask(1).ravel()[onde], forma[y, x])

        def editar(s, meio):
            self.disco(s, 0, meio + 1, 5, operacao="polygon-erase")
            return 1, "lps_axial", meio + 1

        def somar(s, meio):
            s.history()
            self.disco(s, 0, meio + 1, 6, (0, 16))
            vizinho = s.mask(1).ravel()[s.display.slab(0, meio + 1)[0]].copy()
            s.copy_slice(1, "lps_axial", meio, 1, "add")
            self.assertFalse((vizinho & ~s.mask(1).ravel()[s.display.slab(0, meio + 1)[0]]).any())
            return 1, "lps_axial", meio + 1

        def outro_plano(s, meio):
            s.mask(1)[:, :, 20:40] = True
            return 1, "lps_coronal", meio + 1

        casos = {"editar": editar, "somar": somar, "outra estrutura": lambda s, meio: (2, "lps_axial", meio + 1),
                 "outro plano": outro_plano, "desfazer": lambda s, meio: s.history() and (1, "lps_axial", meio)}
        for nome, mexer in casos.items():
            with self.subTest(depois=nome):
                saida = []
                for esquecer in (False, True):
                    s, meio = montar()
                    s.copy_slice(1, "lps_axial", meio, 1)
                    numero, plano, indice = mexer(s, meio)
                    if esquecer:
                        s.copied = None
                    s.copy_slice(numero, plano, indice, 1, "replace")
                    saida.append(s.mask(numero).copy())
                np.testing.assert_array_equal(*saida)

    def test_a_copia_obliqua_nao_varre_o_volume(self):
        s = self.cilindro((24, 60, 60), (3., 1., 1.), giro(15), 0)
        with mock.patch.object(type(s.display), "apply_plane", side_effect=AssertionError("varreu o volume")):
            self.assertTrue(s.copy_slice(1, "lps_axial", s.display.shape[0] // 2, 1, "replace")["copied"])

    def test_voxel_que_o_plano_nao_mostra_tambem_ocupa_o_destino(self):
        s = sessao((40, 60, 60), (1., 1., 1.), giro(35, 15))
        meio = s.display.shape[0] // 2
        numeros = np.arange(1, s.mask(1).size + 1, dtype=np.int32).reshape(s.mask(1).shape)

        def fatia(k):
            m = np.zeros(numeros.shape, bool)
            s.display.apply_plane(m, 0, k, np.ones(s.display.shape[1:], bool), True)
            return m
        no_destino = np.isin(numeros, s.display.sample(numeros, 0, meio + 1))
        escondido = tuple(np.argwhere(fatia(meio + 1) & ~no_destino)[0])
        origem = fatia(meio) & np.isin(numeros, s.display.sample(numeros, 0, meio)) & ~no_destino
        self.assertTrue(origem.any(), "a série não tem voxel só da origem: o teste perdeu o caso")
        for com_escondido in (False, True):
            s.mask(1)[:] = origem
            s.mask(1)[escondido] = com_escondido
            s.bump(1)
            self.assertFalse(s.display.sample(s.mask(1), 0, meio + 1).any())
            self.assertEqual("occupied" in s.copy_slice(1, "lps_axial", meio, 1), com_escondido)

    def test_contorno_que_nao_cabe_no_corte_vizinho_nao_apaga_nada(self):
        s = sessao((40, 60, 60), direcao=giro(20))
        s.mask(1)[:] = False
        s.bump(1)
        meio = s.display.shape[0] // 2
        fatia = np.zeros(s.mask(1).shape, bool)
        s.display.apply_plane(fatia, 0, meio, np.ones(s.display.shape[1:], bool), True)
        recusas = 0
        for v in np.argwhere(fatia)[::37]:
            s.mask(1)[:] = False
            s.mask(1)[tuple(v)] = True
            s.bump(1)
            try:
                r = s.copy_slice(1, "lps_axial", meio, 1)
                self.assertTrue(r["copied"]["changed"])
            except nucleo.EditError as erro:
                self.assertIn(erro.code, ("UNWRITABLE_ROI", "EMPTY_SLICE"))
                self.assertEqual(int(s.mask(1).sum()), 1)
                recusas += erro.code == "UNWRITABLE_ROI"
        self.assertTrue(recusas)


class ArquivoEServidor(unittest.TestCase):
    def pasta(self, **k):
        tmp = tempfile.TemporaryDirectory(prefix="copiar_contorno_")
        self.addCleanup(tmp.cleanup)
        return (Path(tmp.name), *serie(tmp.name, **k))

    def test_ida_e_volta_do_rtstruct(self):
        for nome, k in {"TC": {}, "pes primeiro": dict(direcao=PES_PRIMEIRO), "RM obliqua": dict(direcao=giro(35, 15), modalidade="MR")}.items():
            with self.subTest(serie=nome):
                pasta, uid, arquivos = self.pasta(**k)
                s = nucleo.Session(pasta, uid, arquivos)
                for n, x in ((1, 4), (2, 20)):
                    s.new_roi("R%d_ai" % n, [200, 40 * n, 40])
                    s.mask(n)[3, 5:20, x:x + 12] = True
                    s.mask(n)[3, 9:14, x + 4:x + 8] = False
                    s.mask(n)[3, 24:28, x:x + 5] = True
                    s.bump(n)
                original = pasta / s.save()["basename"]
                marca = hashlib.sha256(original.read_bytes()).hexdigest()
                s = nucleo.Session(pasta, uid, arquivos)
                s.import_rs(original.name)
                antes = s.mask(1).copy()
                s.copy_slice(1, "axial", 3, 1)
                s.copy_slice(1, "axial", 4, 1)
                np.testing.assert_array_equal(s.mask(1)[5], antes[3])
                r = s.copy_slice(1, "lps_axial", s.display.shape[0] // 2, 1) if nome != "RM obliqua" else None
                self.assertFalse(r and r.get("occupied"))
                esperado = {n: s.mask(n).copy() for n in (1, 2)}
                salvo = s.save()["basename"]
                novo = nucleo.Session(pasta, uid, arquivos)
                novo.import_rs(salvo)
                for n in (1, 2):
                    np.testing.assert_array_equal(novo.mask(n), esperado[n])
                self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(), marca)
                self.assertEqual(pydicom.dcmread(pasta / salvo).ApprovalStatus, "UNAPPROVED")

    def test_contorno_de_arquivo_menor_que_um_voxel_tambem_pergunta(self):
        pasta, uid, arquivos = self.pasta()
        s = nucleo.Session(pasta, uid, arquivos)
        s.new_roi("A_ai", [200, 40, 40])
        s.mask(1)[3:5, 5:15, 5:15] = True
        s.bump(1)
        rs = pasta / s.save()["basename"]
        ds = pydicom.dcmread(rs)
        for c in ds.ROIContourSequence[0].ContourSequence:
            pontos = np.array(c.ContourData, float).reshape(-1, 3)
            if abs(pontos[0, 2] - 52) < .1:
                pontos[:, :2] = [-11.6, 23.4] + .5 * (pontos[:, :2] > pontos[:, :2].mean(0))
                c.ContourData = ["%.3f" % v for v in pontos.ravel()]
        ds.save_as(rs)
        s = nucleo.Session(pasta, uid, arquivos)
        s.import_rs(rs.name)
        self.assertFalse(s.mask(1)[4].any())
        self.assertTrue(s.overlay(1, "lps_axial", 4)["polygons"])
        self.assertTrue(s.copy_slice(1, "lps_axial", 3, 1).get("occupied"))
        self.assertEqual(s.undo_stack, [])
        self.assertTrue(s.copy_slice(1, "lps_axial", 3, 1, "replace")["copied"]["changed"])
        self.assertFalse(s.copy_slice(1, "lps_axial", 3, -1).get("occupied"))

    def test_rota_revisao_velha_e_erros_publicos(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import radai_contour_edit_api
        import radai_thumbnail
        pasta, uid, arquivos = self.pasta()
        app = FastAPI()
        radai_contour_edit_api.montar(app)
        c = TestClient(app)
        self.addCleanup(lambda: [nucleo.close_session(k) for k in list(nucleo._SESSIONS)])

        def pedir(rota, **d):
            r = c.post("/api/contour-edit/" + rota, json=d)
            return r.status_code, r.json()

        s = pedir("open", b=radai_thumbnail.bilhete(str(pasta), uid))[1]
        base = dict(s=s["session"], csrf=s["csrf"])
        s = pedir("new-roi", **base, revision=0, name="A_ai", color=[200, 40, 40])[1]
        s = pedir("stroke", **base, revision=s["revision"], roi=1, plane="lps_axial", index=4, points=[[.5, .5]], diameter_mm=8)[1]
        copia = dict(base, roi=1, plane="lps_axial", index=4, step=1)
        self.assertEqual([pedir("copy-slice", **copia, revision=s["revision"] - 1)[0], pedir("copy-slice", **copia, revision=s["revision"] - 1)[1]["error"]],
                         [409, "STALE_REVISION"])
        self.assertEqual(pedir("copy-slice", **dict(copia, csrf="x"), revision=s["revision"])[0], 403)
        codigo, r = pedir("copy-slice", **copia, revision=s["revision"])
        self.assertEqual((codigo, r["copied"]["to"], r["revision"]), (200, 5, s["revision"] + 1))
        for muda, erro in ((dict(index=8), "NO_NEIGHBOR_SLICE"), (dict(index=0), "EMPTY_SLICE"), (dict(step=2), "INVALID_INPUT"),
                           (dict(mode="trocar"), "INVALID_INPUT")):
            self.assertEqual(pedir("copy-slice", **dict(copia, **muda), revision=r["revision"])[1]["error"], erro)
        pedir("stroke", **base, revision=r["revision"], roi=1, plane="lps_axial", index=5, points=[[.2, .2]], diameter_mm=4)
        codigo, o = pedir("copy-slice", **copia, revision=r["revision"] + 1)
        self.assertTrue(o.pop("polygons"))
        self.assertEqual((codigo, o), (200, dict(occupied=True, target=5, session=base["s"], revision=r["revision"] + 1)))
        self.assertTrue(pedir("copy-slice", **copia, revision=o["revision"], mode="replace")[1]["copied"]["changed"])


if __name__ == "__main__":
    unittest.main()
