"""As drenagens da mama no app: o contrato, a série em qualquer posição, o que falta e o arquivo que sai. O tórax é inventado."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "tools"), str(RAIZ / "app"), str(RAIZ / "forge" / "app"), str(RAIZ / "forge" / "treino" / "ctv")]

import _componentes  # noqa: E402
_componentes.ligar_caminho()

import numpy as np
import SimpleITK as sitk

import engine
import radai_axila as A
from radai_axila_mapa import TOTAL, VALOR

MM = 2.0
DO_TRONCO = ("pectoralis_major", "latissimus_dorsi")


def boneco():
    """(TC, {tarefa: rótulos}) em [z, y, x], com z para a cabeça, y para trás e x para a esquerda: a ordem de uma TC de rotina."""
    from test_forge_axila import tubo, torax
    from test_forge_niveis_axila import corpo
    t = torax()
    t = dict(t, menor=np.zeros_like(t["menor"]), maior=t["da_rede"])
    hu, mapa = corpo(t)
    p = np.mgrid[tuple(slice(0, n) for n in hu.shape)].astype(np.float32) * MM
    meio = hu.shape[2]
    for n in range(1, 9):
        z = 190 - 18 * n
        mapa[(np.abs(p[0] - z) < 7) & (np.abs(p[1] - 14) < 7) & (np.abs(p[2] - meio) < 14)] = VALOR["vertebrae_T%d" % n]
    hu[np.isin(mapa, [VALOR["vertebrae_T%d" % n] for n in range(1, 9)])] = 300
    traqueia = tubo(p, (160, 100, meio), (218, 100, meio), 8)
    hu[traqueia], mapa[traqueia] = -990, VALOR["trachea"]
    v = np.s_[:, ::-1, ::-1]
    quais = {"abdominal_muscles": [VALOR[f"{n}_{l}"] for n in DO_TRONCO for l in ("left", "right")], "musculos_ombro": [VALOR[f"{n}_{l}"] for n in ("subscapularis", "latissimus_dorsi") for l in ("left", "right")]}
    redes = {t: np.where(np.isin(mapa, q), mapa, 0).astype(np.uint8)[v].copy() for t, q in quais.items()}

    dorsal = [VALOR["latissimus_dorsi_left"], VALOR["latissimus_dorsi_right"]]
    for tarefa, corte in (("abdominal_muscles", np.s_[80:]), ("musculos_ombro", np.s_[:60])):
        redes[tarefa][corte][np.isin(redes[tarefa][corte], dorsal)] = 0
    redes["total"] = np.where(mapa <= len(TOTAL), mapa, 0).astype(np.uint8)[v].copy()
    return hu[v].copy(), redes


NOMES = {n: k for k, n in VALOR.items()}


def imagem(a, gira=np.eye(3)):
    """A mesma peça no espaço, guardada noutra ordem de voxels: a matriz diz para onde aponta cada eixo da série."""
    img = sitk.GetImageFromArray(a)
    img.SetSpacing((MM,) * 3)
    if np.allclose(gira, np.eye(3)):
        return img
    img = sitk.DICOMOrient(img, "".join("RLAPIS"[2 * int(np.argmax(np.abs(c))) + int(c[np.argmax(np.abs(c))] > 0)] for c in gira.T))
    return img


class Cena:
    def __init__(self, gira=np.eye(3), mexer=lambda hu, redes: (hu, redes)):
        hu, redes = mexer(*boneco())
        self.ref = imagem(hu, gira)
        self.cruas = {t: engine.MasksCruas(sitk.GetArrayFromImage(imagem(m, gira)).copy(), NOMES) for t, m in redes.items()}
        self.registro = []

    def rodar(self, *lados):
        self.saida, self.ficha = A.processar(self.ref, self.cruas, lados, log=self.registro.append)
        return self.saida

    def no_paciente(self, chave):
        """O meio da estrutura em mm no espaço do paciente e o volume em mL."""
        m = np.argwhere(self.saida[chave].cheia())
        x = np.array([self.ref.TransformIndexToPhysicalPoint([int(v) for v in p[::-1]]) for p in m[::max(1, len(m) // 4000)]])
        return x.mean(0), len(m) * MM ** 3 / 1000


class Contrato(unittest.TestCase):
    def test_nomes_cabem_no_dicom_e_so_saem_do_lado_pedido(self):
        self.assertEqual(A.entregas(("right",)), ["LNL_BREAST_R_ai", "LN_Ax_L1_R_ai", "LN_Ax_L2_R_ai", "LN_Ax_L3_R_ai", "LN_Ax_L4_R_ai", "LN_IMN_R_ai"])
        self.assertEqual(len(A.entregas(("left", "right"))), 12)
        self.assertTrue(all(len(n) <= 16 for n in A.entregas(A.LADOS)))
        self.assertEqual((A.entregas(()), A.normalizar({"left": 1, "right": 0}), A.normalizar("outro")), ([], ("left",), ()))

    def test_a_descricao_cabe_nao_tem_acento_e_diz_limite_e_rascunho(self):
        for chave in A.chaves():
            muitos = ["Conferir a borda de trás, número %d, porque a rede não viu o músculo inteiro nesta TC." % n for n in range(30)]
            for avisos in ((), muitos):
                texto = A.descricao(chave, avisos)
                self.assertLessEqual(len(texto), 1000)
                self.assertTrue(texto.isascii() and texto.endswith("Rascunho para revisao medica."), texto)
                self.assertIn("nao ha rede treinada", texto)
            self.assertIn("Conferir a borda de tras, numero 0,", texto)

    def test_cor_do_nivel_e_a_mesma_nos_dois_lados_e_o_tipo_e_controle(self):
        cores = {}
        for chave in A.chaves():
            self.assertEqual(engine.tipo_interpretado(chave), "CONTROL")
            self.assertEqual(engine.nome_clinico(chave, set(), sufixo="_ai"), chave + "_ai")
            cores.setdefault(chave[:-2], set()).add(tuple(engine._color(chave)))
        self.assertTrue(all(len(c) == 1 for c in cores.values()))
        self.assertEqual(len({c for v in cores.values() for c in v}), 6)

    def test_a_tabela_de_plausibilidade_tem_as_doze(self):
        for chave, (n, _lado) in A._CHAVES.items():
            self.assertEqual(engine.VOLUME_MINIMO_CM3[chave], A.VOLUME_ML[n][0] if n else 10)

    def test_os_doze_idiomas_tem_o_nome_e_o_estudo_tem_o_grupo(self):
        import json
        import radai_estudo_modos
        nomes = json.loads((RAIZ / "app/data/nomes_anatomicos.json").read_text(encoding="utf-8"))
        for chave in A.chaves():
            self.assertEqual(len({*nomes["nomes"][chave]}), len(nomes["idiomas"]))
            self.assertEqual(radai_estudo_modos._GRUPO_DE[chave], "drenagens_mama")

    def test_a_tela_sabe_o_que_faltou_e_que_a_parede_foi_estimada(self):
        ficha = dict(lados=["right"], faltou={}, avisos={}, tempos=[], sem_ombro=False)
        self.assertIsNone(A.pendencia(ficha))
        falta = A.pendencia(dict(ficha, faltou={"LN_Ax_L4_R": "teste", "LN_IMN_R": "teste"}), ["LN_IMN_R"])
        self.assertEqual((falta["task"], falta["estruturas"]), ("drenagens_mama", ["LN_Ax_L4_R_ai"]))
        falta = A.pendencia(dict(ficha, sem_ombro=True))
        self.assertEqual(falta["estruturas"], ["LN_Ax_L1_R_ai (conferir)"])
        self.assertIn(A.SEM_OMBRO, falta["erro"])
        self.assertEqual(A.pendencia(dict(ficha, sem_ombro=True, faltou={"LN_Ax_L1_R": "teste"}))["estruturas"], ["LN_Ax_L1_R_ai"])

    def test_a_regra_mora_num_lugar_so(self):
        import axila
        import niveis_axila
        import orgaos
        import radai_axila_mapa
        import radai_axila_niveis
        import radai_axila_vizinhas
        self.assertIs(niveis_axila.dos_dois_lados, radai_axila_niveis.dos_dois_lados)
        self.assertIs(axila.acabar, radai_axila_vizinhas.acabar)
        self.assertIs(orgaos.VALOR, radai_axila_mapa.VALOR)
        for nome in ("nivel_4.py", "mamaria.py"):
            self.assertFalse((RAIZ / "forge/treino/ctv" / nome).exists())

    def test_a_receita_do_acabamento_muda_com_as_regras(self):
        for modulo in ("radai_axila", "radai_axila_mapa", "radai_axila_vizinhas", "radai_axila_niveis", "radai_axila_iv", "radai_axila_mamaria"):
            self.assertIn(modulo, engine.MODULOS_DO_POS)

    def test_as_redes_dos_niveis_rodam_so_com_o_botao_ligado(self):
        import radai_batch
        def tarefas(**escolha):
            return radai_batch.tasks_iniciais({"modo": "perso", "modalidade": "CT", "uid": "1.2.3", **escolha})[0]
        for protocolo, lado in (("mama", "left"), ("mama_direita", "right"), ("mama_esquerda", "left")):
            sem, com = tarefas(protocolos=[protocolo]), tarefas(protocolos=[protocolo], mama_drenagens=[lado])
            self.assertEqual(set(com) - set(sem), set(A.DO_TOTALSEGMENTATOR), protocolo)
            self.assertEqual([t for t in com if t in sem], list(sem))

        self.assertEqual(tarefas(protocolos=["mama_direita"], mama_drenagens=["left"]), tarefas(protocolos=["mama_direita"]))
        self.assertEqual(tarefas(protocolos=["torax"], mama_drenagens=["left"]), tarefas(protocolos=["torax"]))

    def test_os_escalenos_rodam_sem_o_pescoco_inteiro_so_para_a_drenagem(self):
        rodou = []
        def rodar(ref, tarefa, *_a, **_k):
            rodou.append(tarefa)
            return {}
        for sem_portao, quer in (((), []), (("headneck_muscles",), ["headneck_muscles"])):
            rodou.clear()
            with mock.patch.object(engine, "portao_da_regiao", return_value="sem pescoço"):
                engine.rodar_tasks(sitk.Image(8, 8, 8, sitk.sitkInt16), ["headneck_muscles"], "cpu", None, rodar=rodar, recortar=False, sem_portao=sem_portao, ao_falhar=lambda t, e: False)
            self.assertEqual(rodou, quer)


class NaSerie(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cena = Cena()
        cls.cena.rodar("right")

    def test_so_o_lado_pedido_e_no_lado_certo(self):
        self.assertTrue(self.cena.saida)
        self.assertTrue(all("_R" in k for k in (*self.cena.saida, *self.cena.ficha["faltou"])))
        meio = self.cena.ref.TransformContinuousIndexToPhysicalPoint([(n - 1) / 2 for n in self.cena.ref.GetSize()])[0]
        for chave in ("LN_Ax_L1_R", "LN_Ax_L2_R", "LN_Ax_L3_R"):
            self.assertLess(self.cena.no_paciente(chave)[0][0], meio - 30, chave)

    def test_a_uniao_e_a_soma_e_os_niveis_nao_se_cruzam(self):
        s = {k: m.cheia() for k, m in self.cena.saida.items()}
        uniao = s.pop("LNL_BREAST_R")
        soma = sum(m.astype(np.uint8) for m in s.values())
        self.assertEqual(int(soma.max()), 1)
        np.testing.assert_array_equal(soma > 0, uniao)
        self.assertTrue(all(m.aneis for m in self.cena.saida.values()))

    def test_de_brucos_com_os_pes_primeiro_e_em_outra_ordem_sai_igual(self):
        for nome, gira in (("de bruços", np.diag([-1., -1., 1.])), ("pés primeiro", np.diag([-1., 1., -1.])), ("cortes sagitais", np.array([[0., 0., 1.], [1., 0., 0.], [0., 1., 0.]]))):
            outra = Cena(gira)
            outra.rodar("right")
            with self.subTest(nome):
                self.assertEqual(set(outra.saida), set(self.cena.saida))
                for chave in self.cena.saida:
                    (a, va), (b, vb) = self.cena.no_paciente(chave), outra.no_paciente(chave)
                    self.assertLess(np.abs(a - b).max(), 1.5, chave)
                    self.assertAlmostEqual(vb / va, 1, delta=.04, msg=chave)

    def test_sem_a_rede_do_ombro_sai_com_aviso(self):
        cena = Cena()
        del cena.cruas["musculos_ombro"]
        cena.rodar("right")
        self.assertTrue(cena.ficha["sem_ombro"])
        self.assertIn(A._sem_acento(A.SEM_OMBRO), A.descricao("LN_Ax_L1_R", cena.ficha["avisos"]["LN_Ax_L1_R"]))
        self.assertIn(A.SEM_OMBRO, cena.ficha["avisos"]["LNL_BREAST_R"])
        self.assertNotIn(A.SEM_OMBRO, self.cena.ficha["avisos"]["LN_Ax_L1_R"])

    def test_um_nivel_que_falha_nao_leva_os_outros(self):
        with mock.patch("radai_axila_iv.nivel_4", side_effect=RuntimeError("teste")):
            cena = Cena()
            cena.rodar("right")
        self.assertNotIn("LN_Ax_L4_R", cena.saida)
        self.assertIn("LN_Ax_L4_R", cena.ficha["faltou"])
        self.assertIn("LN_Ax_L1_R", cena.saida)
        self.assertIn("sem LN_Ax_L4", " ".join(cena.ficha["avisos"]["LNL_BREAST_R"]))


class OndeNaoDa(unittest.TestCase):
    def test_cabecalho_que_contradiz_a_anatomia_nao_ganha_nivel(self):
        """O lado, a frente ou a cabeça trocados no cabeçalho: sem nível nenhum, e não com um no lugar errado."""
        for eixo in range(3):
            def trocar(hu, redes, eixo=eixo):
                return np.flip(hu, eixo).copy(), {t: np.flip(m, eixo).copy() for t, m in redes.items()}
            cena = Cena(mexer=trocar)
            with self.subTest(eixo=eixo):
                self.assertEqual(cena.rodar("right", "left"), {})
                self.assertEqual(set(cena.ficha["faltou"].values()), {A.SEM_POSICAO})
                self.assertEqual(len(cena.ficha["faltou"]), 12)

    def test_campo_que_acaba_antes_da_quarta_costela(self):
        """Sem as costelas de baixo não há peitoral menor: os níveis I a III faltam com o motivo, e nada cai fora do lugar."""
        cena = Cena(mexer=lambda hu, redes: (hu[62:].copy(), {t: m[62:].copy() for t, m in redes.items()}))
        cena.rodar("right")
        for chave in ("LN_Ax_L1_R", "LN_Ax_L2_R", "LN_Ax_L3_R"):
            self.assertNotIn(chave, cena.saida)
            self.assertIn("peitoral menor", cena.ficha["faltou"][chave])

    def test_os_niveis_sao_os_mesmos_com_ou_sem_a_mama(self):
        cena = Cena()
        antes = {k: m.cheia() for k, m in cena.rodar("right").items()}
        mama = np.zeros(antes["LN_Ax_L1_R"].shape, np.uint8)

        mama[:, :, :int(np.percentile(np.nonzero(antes["LN_Ax_L1_R"])[2], 30))] = VALOR["breast_right"]
        cena.cruas["breasts"] = engine.MasksCruas(mama.copy(), NOMES)
        depois = {k: m.cheia() for k, m in cena.rodar("right").items()}
        self.assertEqual(set(antes), set(depois))
        for chave in antes:
            np.testing.assert_array_equal(antes[chave], depois[chave], chave)
        self.assertGreater(int((depois["LN_Ax_L1_R"] & (mama > 0)).sum()), 100)
        np.testing.assert_array_equal(cena.cruas["breasts"]._arr, mama)
        self.assertFalse(any("mama" in a.lower() for a in cena.ficha["avisos"]["LN_Ax_L1_R"]))
        self.assertIn("pode se sobrepor", A.descricao("LN_Ax_L1_R"))

    def test_ombro_fora_do_campo(self):
        """A TC cortada por dentro do ombro: o lado inteiro não derruba o outro."""
        def cortar(hu, redes):
            x = 36
            return hu[:, :, x:].copy(), {t: m[:, :, x:].copy() for t, m in redes.items()}
        cena = Cena(mexer=cortar)
        cena.rodar("right", "left")
        self.assertIn("LN_Ax_L1_L", cena.saida)
        self.assertTrue(all(k.endswith("_L") or k in cena.saida or cena.ficha["faltou"].get(k) for k in A.chaves()))

    def test_sem_o_pulmao_do_lado_sai_com_aviso(self):
        def murchar(hu, redes):
            for nome in ("lung_upper_lobe_right", "lung_middle_lobe_right", "lung_lower_lobe_right"):
                m = redes["total"] == VALOR[nome]
                hu[m], redes["total"][m] = 30, 0
            return hu, redes
        cena = Cena(mexer=murchar)
        cena.rodar("right")
        self.assertTrue(any("pulmão deste lado" in a for a in cena.ficha["avisos"]["LNL_BREAST_R"]))
        meio = cena.ref.TransformContinuousIndexToPhysicalPoint([(n - 1) / 2 for n in cena.ref.GetSize()])[0]
        self.assertLess(cena.no_paciente("LNL_BREAST_R")[0][0], meio - 30)

    def test_expansor_atras_do_peitoral_avisa(self):
        hu, redes = boneco()
        z, y, x = np.mgrid[tuple(slice(0, n) for n in hu.shape)].astype(np.float32) * MM
        y, x = (hu.shape[1] - 1) * MM - y, (hu.shape[2] // 2 - 1) * MM - x
        raio, angulo = np.hypot((y - 90) / 1.15, x), np.degrees(np.arctan2(y - 90, x))
        livre = redes["total"] == 0
        mapa = np.where(livre, redes["abdominal_muscles"], redes["total"])[:, ::-1, ::-1]
        self.assertFalse(A.ha_implante(hu[:, ::-1, ::-1], mapa, "right"))
        bolsa = (raio >= 82) & (raio < 124) & (angulo > 30) & (angulo < 80) & (z > 62) & (z < 152) & livre
        hu[(raio < 136) & (hu < -900) & livre & (x > 0)] = -95
        hu[bolsa] = 0
        mapa = np.where(bolsa[:, ::-1, ::-1], 0, mapa)
        self.assertTrue(A.ha_implante(hu[:, ::-1, ::-1], mapa, "right"))

    def test_tc_de_outra_regiao(self):
        cena = Cena(mexer=lambda hu, redes: (hu, {t: np.where(m == VALOR["trachea"], m, 0).astype(np.uint8) for t, m in redes.items()}))
        self.assertEqual(cena.rodar("left"), {})
        self.assertEqual(set(cena.ficha["faltou"].values()), {A.SEM_CAMPO})

    def test_nivel_fora_do_lugar_ou_grande_demais_e_retirado(self):
        mapa = np.zeros((60, 60, 120), np.uint8)
        mapa[:, 50:, 58:62] = VALOR["sternum"]
        mapa[:, 10:30, 90:110] = VALOR["lung_upper_lobe_right"]
        bloco = lambda z, y, x: np.pad(np.ones((14, 14, 14), bool), [(p, n - p - 14) for p, n in zip((z, y, x), mapa.shape)])
        avisos = {}
        fica = A.conferir({1: bloco(10, 35, 75), 2: bloco(10, 35, 20), 3: bloco(10, 12, 92), 5: np.ones(mapa.shape, bool)}, mapa, "right", avisos)
        self.assertEqual(list(fica), [1])
        self.assertIn("outro lado", avisos[2][0])
        self.assertIn("pulmão", avisos[3][0])
        self.assertIn("grande demais", avisos[5][0])

    def test_na_grade_de_1_5_mm_a_mascara_e_a_da_regra(self):
        """Quando a TC já está na grade das regras, o contorno liso devolve os mesmos voxels."""
        z, y, x = np.mgrid[:70, :80, :90]
        niveis = np.zeros(z.shape, np.uint8)
        niveis[((z - 35) / 25) ** 2 + ((y - 40) / 18) ** 2 + ((x - 45) / 30) ** 2 < 1] = 1
        niveis[(niveis > 0) & (x > 45 + (z - 35) / 4)] = 2
        ref = sitk.GetImageFromArray(np.zeros(z.shape, np.int16))
        ref.SetSpacing((1.5,) * 3)
        ref.SetOrigin((-80.3, 12.7, -300.1))
        inteira, tamanho = A.grade(ref)
        self.assertEqual(tuple(tamanho), ref.GetSize())

        orgaos = np.where(niveis > 0, VALOR["costal_cartilages"], 0).astype(np.uint8)
        saida = A.contornar(ref, inteira, (0, 0, 0), niveis, orgaos, orgaos, "L")
        self.assertEqual(sorted(saida), ["LNL_BREAST_L", "LN_Ax_L1_L", "LN_Ax_L2_L"])
        self.assertLess((saida["LN_Ax_L1_L"].cheia() != (niveis == 1)).sum() + (saida["LN_Ax_L2_L"].cheia() != (niveis == 2)).sum(), 10)


class NoArquivo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="axila_")
        cls.raiz = Path(cls.tmp.name)
        cls.cena = Cena()

        total = cls.cena.cruas["total"]._arr.copy()
        ao_lado = np.roll(total == VALOR["trachea"], round(20 / MM), 2) & (total == 0)
        total[ao_lado] = 250
        cls.cena.cruas["total"] = engine.MasksCruas(total, {**NOMES, 250: "superior_vena_cava"})
        cls.pasta = cls.raiz / "tc"
        cls.gravar_tc()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def gravar_tc(cls):
        from pydicom.dataset import FileDataset, FileMetaDataset
        from pydicom.uid import ExplicitVRLittleEndian, generate_uid
        cls.pasta.mkdir()
        estudo, serie, quadro = (generate_uid() for _ in range(3))
        for i, corte in enumerate(sitk.GetArrayFromImage(cls.cena.ref)):
            meta = FileMetaDataset()
            meta.MediaStorageSOPClassUID, meta.MediaStorageSOPInstanceUID = "1.2.840.10008.5.1.4.1.1.2", generate_uid()
            meta.TransferSyntaxUID, meta.ImplementationClassUID = ExplicitVRLittleEndian, generate_uid()
            ds = FileDataset(None, {}, file_meta=meta, preamble=b"\0" * 128)
            ds.SOPClassUID, ds.SOPInstanceUID = meta.MediaStorageSOPClassUID, meta.MediaStorageSOPInstanceUID
            ds.StudyInstanceUID, ds.SeriesInstanceUID, ds.FrameOfReferenceUID = estudo, serie, quadro
            ds.Modality, ds.PatientName, ds.PatientID, ds.PatientSex, ds.PatientBirthDate = "CT", "FANTOMA", "SYNTHETIC", "O", ""
            ds.StudyDate = ds.SeriesDate = "20260101"
            ds.StudyTime = ds.SeriesTime = "120000"
            ds.StudyID, ds.SeriesNumber, ds.InstanceNumber, ds.PatientPosition = "1", 1, i + 1, "HFS"
            ds.ImagePositionPatient, ds.ImageOrientationPatient = [0, 0, i * MM], [1, 0, 0, 0, 1, 0]
            ds.PixelSpacing, ds.SliceThickness = [MM, MM], MM
            ds.Rows, ds.Columns = corte.shape
            ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
            ds.BitsAllocated = ds.BitsStored = 16
            ds.HighBit, ds.PixelRepresentation, ds.RescaleIntercept, ds.RescaleSlope = 15, 1, 0, 1
            ds.PixelData = corte.astype(np.int16).tobytes()
            ds.save_as(cls.pasta / ("%03d.dcm" % i), enforce_file_format=True)

    def entregar(self, nome, **opcoes):
        import pydicom
        import radai_output
        destino = self.raiz / nome
        destino.mkdir()
        registro = []
        saida = radai_output.Saida(engine, self.pasta, destino, "RS_RadAI_20261231_12345678.dcm", tasks=list(self.cena.cruas), versao="teste", modalidade="CT", log=registro.append)
        f = saida.full_e_oar(self.cena.cruas, modo="perso", regioes=["torax"], prv_da=False,
                             **{"protocolos": ["mama_direita"], "com_vasos": bool(opcoes.get("mama_drenagens")), **opcoes})
        return pydicom.dcmread(f["entregue"]), saida, registro

    def test_o_lado_pedido_entra_no_rtstruct_e_o_resto_nao_muda(self):
        sem, _, _ = self.entregar("sem")
        com, saida, _ = self.entregar("com", mama_drenagens=("right",))
        nomes = lambda ds: {str(r.ROIName) for r in ds.StructureSetROISequence}
        novos = nomes(com) - nomes(sem)
        self.assertEqual(nomes(sem) - nomes(com), set())
        self.assertTrue({"LNL_BREAST_R_ai", "LN_Ax_L1_R_ai", "LN_Ax_L2_R_ai", "LN_Ax_L3_R_ai"} <= novos, novos)
        self.assertFalse([n for n in novos if n not in A.entregas(("right",))])
        self.assertEqual(saida.drenagens_mama["lados"], ["right"])
        numero = {int(r.ROINumber): str(r.ROIName) for r in com.StructureSetROISequence}
        for o in com.RTROIObservationsSequence:
            nome = numero[int(o.ReferencedROINumber)]
            if nome in novos:
                self.assertEqual(str(o.RTROIInterpretedType), "CONTROL")
        for r in com.StructureSetROISequence:
            if str(r.ROIName) in novos:
                texto = str(r.get("ROIDescription", ""))
                self.assertLessEqual(len(texto), 1024)
                self.assertIn("Rascunho para revisao medica.", texto + " ".join(str(o.get("ROIObservationDescription", "")) for o in com.RTROIObservationsSequence))
        cores = {numero[int(c.ReferencedROINumber)]: [int(v) for v in c.ROIDisplayColor] for c in com.ROIContourSequence}
        self.assertEqual(cores["LN_Ax_L2_R_ai"], list(A.CORES["LN_Ax_L2"]))

        self.assertEqual((cores["GreatArteries_ai"], cores["GreatVeins_ai"]), ([255, 0, 0], [0, 64, 255]))
        pecas = {engine.nome_clinico(k) for c in ("great_arteries", "great_veins") for k in engine.COMPOSTOS[c]}
        self.assertFalse(pecas & nomes(com))

    def test_a_mama_e_o_nivel_i_saem_inteiros_um_por_cima_do_outro(self):
        nivel = A.processar(self.cena.ref, self.cena.cruas, ("right",))[0]["LN_Ax_L1_R"].cheia()
        z, y, x = (slice(int(k.min()), int(k.max()) + 1) for k in np.nonzero(nivel))
        mama = np.zeros(nivel.shape, np.uint8)
        mama[z, y, max(0, x.start - 12):(x.start + x.stop) // 2] = VALOR["breast_right"]
        mama[sitk.GetArrayFromImage(self.cena.ref) < -500] = 0
        self.assertGreater(int((nivel & (mama > 0)).sum()), 100)
        contornos = []
        with mock.patch.dict(self.cena.cruas, breasts=engine.MasksCruas(mama, NOMES)):
            for nome, lados in (("mama_sem", ()), ("mama_com", ("right",))):
                ds, saida, registro = self.entregar(nome, mama_drenagens=lados)
                numero = {str(r.ROIName): int(r.ROINumber) for r in ds.StructureSetROISequence}
                por_numero = {int(c.ReferencedROINumber): [[float(v) for v in k.ContourData] for k in c.ContourSequence] for c in ds.ROIContourSequence}
                contornos.append({n: por_numero[i] for n, i in numero.items()})
        sem, com = contornos
        self.assertIn("Breast_R_ai", sem)
        self.assertEqual(sem["Breast_R_ai"], com["Breast_R_ai"])
        self.assertIn("LN_Ax_L1_R_ai", com)
        self.assertFalse([t for t in registro if "SOBREPOSICAO" in t and "LN_Ax_L1_R" in t and "breast" in t.lower()])

    def test_o_protocolo_da_estacao_entrega_so_os_niveis_que_lista(self):
        proprio = {"id": "meu", "nome": "Meu", "modalidade": "CT", "estruturas": ["Lung_R_ai", "LN_Ax_L2_R_ai"],
                   "merges": [{"nome": "Axila", "de": ["LN_Ax_L1_R_ai", "LN_Ax_L3_R_ai"]}, {"nome": "Outra", "de": ["LN_Ax_L1_L_ai", "Lung_R_ai"]}]}
        ds, _, _ = self.entregar("proprio", protocolos=(), protocolo=proprio, mama_drenagens=("right",))
        nomes = {str(r.ROIName) for r in ds.StructureSetROISequence}
        self.assertLessEqual({"Lung_R_ai", "LN_Ax_L2_R_ai", "Axila"}, nomes)
        self.assertFalse(nomes & (set(A.entregas(A.LADOS)) - {"LN_Ax_L2_R_ai"}), "só o que o protocolo lista")
        self.assertNotIn("Outra", nomes, "união com um nível que não foi montado não sai pela metade")

    def test_falha_do_motor_nao_segura_a_entrega(self):
        with mock.patch.object(A, "processar", side_effect=MemoryError("teste")):
            ds, saida, registro = self.entregar("falha", mama_drenagens=("right",))
        self.assertTrue(len(ds.StructureSetROISequence))
        self.assertEqual(set(saida.drenagens_mama["faltou"]), set(A.chaves(("right",))))
        self.assertTrue(any("LN_Ax_L1_R_ai não saiu" in t for t in registro))

    def test_sem_lado_pedido_nada_e_calculado(self):
        with mock.patch.object(A, "processar", side_effect=AssertionError("não era para rodar")):
            self.entregar("nada", mama_drenagens=())


if __name__ == "__main__":
    unittest.main(verbosity=2)
