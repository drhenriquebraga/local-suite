"""O estudo cardíaco: câmaras e linha da DA gravadas com todo Heart_ai, sempre fora do RTSTRUCT."""
import gzip
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
import _cleanup

os.environ.setdefault("RADAI_CALIB_DIR", _cleanup.temporaria("radai_estudo_calib_"))
import numpy as np
import pydicom
import SimpleITK as sitk

import engine
import make_test_series as fantoma
import radai_estudo_cardiaco as estudo
import radai_pos_filho
import radai_prv_da
from radai_output import Saida
from test_prv_sulco import coracao

UID = "1.2.826.0.1.3680043.8.498.1"
NOMES = {"heart_myocardium", "heart_ventricle_left", "heart_ventricle_right", "heart_atrium_left",
         "heart_atrium_right", "aorta", "pulmonary_artery", "atrial_appendage_left"}


def grade(forma, esp=(1.5, 1.25, 2.5), origem=(-80.0, -120.5, 30.0), graus=0.0):
    """TC vazia (z, y, x) com a direção girada em torno do eixo do paciente."""
    img = sitk.GetImageFromArray(np.zeros(forma, np.int16))
    a = np.deg2rad(graus)
    img.SetSpacing(esp)
    img.SetOrigin(origem)
    img.SetDirection((np.cos(a), -np.sin(a), 0, np.sin(a), np.cos(a), 0, 0, 0, 1))
    return img


def camaras_simples():
    m = np.zeros((30, 40, 44), np.uint8)
    for rotulo, (z, y, x) in {1: (6, 10, 8), 4: (6, 10, 18), 5: (6, 22, 8), 2: (18, 10, 8),
                              3: (18, 22, 8), 6: (18, 10, 20), 13: (18, 22, 20)}.items():
        m[z:z + 8, y:y + 9, x:x + 8] = rotulo
    return m


def centro_mm(mascara, img):
    return np.array(img.TransformContinuousIndexToPhysicalPoint(np.argwhere(mascara).mean(0)[::-1].tolist()))


class Acabamento(unittest.TestCase):
    """O arquivo sai liso e limpo sem mudar de lugar, de volume nem de vizinhança."""
    ESP = (2.5, 1.25, 1.5)

    def bloco(self, *caixas, forma=(40, 60, 60)):
        m = np.zeros(forma, np.uint8)
        for rotulo, z, y, x in caixas:
            m[slice(*z), slice(*y), slice(*x)] = rotulo
        return m

    def volume(self, m, rotulo, esp=(1, 1, 1)):
        return float((m == rotulo).sum() * np.prod(esp)) / 1000

    def test_guarda_o_volume_e_a_parede_entre_vizinhas(self):
        m = self.bloco((1, (8, 28), (10, 40), (8, 24)), (2, (8, 28), (10, 40), (24, 44)))
        suave, canto = estudo.acabar(m, self.ESP)
        for rotulo in (1, 2):
            self.assertAlmostEqual(self.volume(suave, rotulo) / self.volume(m, rotulo, self.ESP), 1, delta=.06)
        parede = np.arange(suave.shape[2]) + canto[2]
        meio = suave[suave.shape[0] // 2, suave.shape[1] // 2]
        troca = parede[np.flatnonzero((meio[:-1] == 1) & (meio[1:] == 2))]
        self.assertEqual(len(troca), 1, "sobrou fresta entre duas peças que se tocam")
        self.assertAlmostEqual(troca[0] + .5, 23.5 * 1.5, delta=1)

    def test_o_vao_que_a_rede_deixou_continua_aberto(self):
        m = self.bloco((6, (8, 28), (10, 40), (8, 24)), (7, (8, 28), (10, 40), (26, 44)))
        suave, canto = estudo.acabar(m, self.ESP)
        k = int(round(24.5 * 1.5 - canto[2]))
        self.assertFalse(suave[:, :, k].any(), "as duas peças se encostaram")

    def test_ilha_e_furo_pequenos_somem_e_a_peca_grande_fica(self):
        m = self.bloco((6, (4, 34), (6, 24), (6, 22)), (6, (4, 34), (34, 52), (34, 50)), (1, (20, 22), (44, 46), (8, 10)))
        m[18:20, 14:17, 12:15] = 0
        suave, canto = estudo.acabar(m, self.ESP)
        from scipy import ndimage
        self.assertEqual(ndimage.label(suave == 6)[1], 2, "a aorta ascendente e a descendente são duas peças")
        dentro = np.rint((np.array([18.5, 15, 13]) * self.ESP - canto)).astype(int)
        self.assertEqual(suave[tuple(dentro)], 6, "o furo ficou")
        ilha = self.bloco((1, (8, 28), (10, 40), (8, 24)), (1, (32, 34), (50, 52), (50, 52)), (3, (14, 15), (20, 22), (15, 16)),
                          (3, (8, 28), (10, 40), (30, 50)))
        suave, _ = estudo.acabar(ilha, self.ESP)
        self.assertEqual([ndimage.label(suave == r)[1] for r in (1, 3)], [1, 1])

    def test_peca_pequena_e_unica_nao_some(self):
        m = self.bloco((8, (10, 14), (20, 28), (20, 27)), (4, (14, 30), (10, 40), (10, 40)))
        suave, _ = estudo.acabar(m, self.ESP)
        self.assertAlmostEqual(self.volume(suave, 8) / self.volume(m, 8, self.ESP), 1, delta=.12)

    def test_corte_grosso_sai_sem_degrau(self):
        esp = (5.0, 1.0, 1.0)
        z, y, x = np.indices((16, 60, 120))
        m = np.where((y - 30) ** 2 + (x - 20 - 5 * z) ** 2 < 12 ** 2, 6, 0).astype(np.uint8)
        m[[0, 1, -2, -1]] = 0
        suave, _ = estudo.acabar(m, esp)
        centros = [np.argwhere(corte)[:, 1].mean() for corte in suave == 6 if corte.sum() > 200]
        self.assertGreater(len(centros), 45)
        self.assertLess(np.abs(np.diff(centros)[4:-4]).max(), 2, "o vaso inclinado anda aos saltos de um corte")


class Malha(unittest.TestCase):
    """A superfície da tela é fechada, aponta para fora, tem o volume da peça e não faz dente na quina fina."""

    def test_fechada_para_fora_e_com_o_volume(self):
        z, y, x = np.indices((40, 44, 50))
        campo = np.sqrt(((z - 20) / 12) ** 2 + ((y - 22) / 15) ** 2 + ((x - 25) / 18) ** 2) - 1
        pontos, faces = estudo._superficie(campo.astype(np.float32))
        a, b, c = pontos[faces].transpose(1, 0, 2)
        self.assertAlmostEqual((a * np.cross(b, c)).sum() / 6 / (4 / 3 * np.pi * 12 * 15 * 18), 1, delta=.02)
        self.assertLess(np.abs(pontos.mean(0) - (25, 22, 20)).max(), .1, "a ordem dos eixos é x, y, z")
        arestas = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
        ida, volta = ({tuple(e) for e in lado.tolist()} for lado in (arestas, arestas[:, ::-1]))
        self.assertEqual(ida, volta, "a malha tem borda aberta")

    def test_quina_fina_sai_sem_dentes(self):
        z, y, x = np.indices((90, 70, 110))
        lamina = np.abs(y - 34 - .075 * (z - 45)) < (45 + .7 * z - x) * .2
        m = ((x > 8) & (z > 5) & (z < 84) & lamina).astype(np.uint8) * 3
        texto = {"estruturas": [{"rotulo": 3}]}
        with mock.patch.object(estudo, "ler", lambda *_: (m, np.ones(3), np.zeros(3), np.eye(3), texto)):
            pontos = np.array(estudo.cena("", UID)["meshes"][0]["vertices"])
        alturas = np.arange(14, 76, 2)
        quina = [pontos[np.abs(pontos[:, 2] - h) < 1.2, 0].max() for h in alturas]
        desvio = quina - np.polyval(np.polyfit(alturas, quina, 1), alturas)
        self.assertLess(np.abs(desvio).max(), .9)


class Arquivo(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory(prefix="estudo cardíaco ")
        self.addCleanup(self.pasta.cleanup)

    def test_vai_e_volta_no_mesmo_ponto_do_paciente(self):
        m, ref = camaras_simples(), grade((30, 40, 44), graus=12)
        linha = [ref.TransformContinuousIndexToPhysicalPoint((10.0 + k, 12.0, 8.0)) for k in range(6)]
        bruto = estudo.montar(UID, ref, m, linha=linha, dados={"comprimento_mm": 7.5, "tronco_mm": 3})
        alvo = Path(estudo.publicar(bruto, self.pasta.name, UID))
        self.assertEqual(alvo.relative_to(self.pasta.name).parts, ("_RadAI", "cardiaco", UID + ".nii.gz"))
        self.assertEqual([p.name for p in alvo.parent.iterdir()], [alvo.name], "sobrou arquivo temporário")
        volta, esp, origem, direcao, texto = estudo.ler(self.pasta.name, UID)
        self.assertEqual(texto["aviso"], estudo.AVISO)
        self.assertEqual((texto["linha_da"]["comprimento_mm"], texto["linha_da"]["tronco_mm"]), (7.5, 3))
        np.testing.assert_allclose(texto["linha_da"]["pontos"], linha, atol=.006)
        np.testing.assert_allclose(esp, 1)
        for rotulo, chave, fonte, _cor in estudo.ESTRUTURAS[:-1]:
            zyx = np.argwhere(volta == rotulo)
            centro = origem + direcao @ (zyx.mean(0) * esp)[::-1]
            self.assertLess(np.linalg.norm(centro - centro_mm(m == fonte, ref)), .7, chave)
            volume = (m == fonte).sum() * np.prod(ref.GetSpacing())
            self.assertAlmostEqual(len(zyx) / volume, 1, delta=.06, msg=chave)

    def test_abre_em_outro_programa_na_orientacao_certa(self):
        m, ref = camaras_simples(), grade((30, 40, 44))
        with tempfile.TemporaryDirectory(prefix="estudo_") as limpa:
            lido = sitk.ReadImage(estudo.publicar(estudo.montar(UID, ref, m), limpa, UID))
        volta = sitk.GetArrayFromImage(lido)
        for rotulo, chave, fonte, _cor in estudo.ESTRUTURAS[:-1]:
            self.assertLess(np.linalg.norm(centro_mm(volta == rotulo, lido) - centro_mm(m == fonte, ref)), .7, chave)

    def test_apendice_toma_do_atrio_e_nunca_do_ventriculo(self):
        m, ap = camaras_simples(), np.zeros((30, 40, 44), bool)
        ap[16:22, 8:14, 6:12] = True
        ap[8:10, 12:14, 10:12] = True
        with mock.patch.object(estudo, "acabar", lambda mapa, _esp: (mapa, np.zeros(3))):
            estudo.publicar(estudo.montar(UID, grade(m.shape), m, ap), self.pasta.name, UID)
        volta, *_ = estudo.ler(self.pasta.name, UID)
        self.assertEqual(int((volta == 1).sum()), int((m == 1).sum()))
        self.assertEqual(int((volta == 8).sum()), int((ap & np.isin(m, (0, 2))).sum()))

    def test_cena_traz_as_oito_estruturas_a_linha_e_mais_nada(self):
        m, ref = camaras_simples(), grade((30, 40, 44))
        m[2, 2, 2] = 1
        ap = np.zeros(m.shape, bool)
        ap[26:29, 30:36, 30:36] = True
        linha = [ref.TransformContinuousIndexToPhysicalPoint((10.0 + k, 12.0, 8.0)) for k in range(6)]
        estudo.publicar(estudo.montar(UID, ref, m, ap, linha), self.pasta.name, UID)
        cena = estudo.cena(self.pasta.name, UID)
        self.assertEqual({x["name"] for x in cena["meshes"]}, NOMES)
        self.assertEqual([c["name"] for c in cena["curves"]], ["linha_da"])
        longe = ref.TransformIndexToPhysicalPoint((2, 2, 2))
        miocardio = np.array(next(x["vertices"] for x in cena["meshes"] if x["name"] == "heart_myocardium"))
        self.assertGreater(np.linalg.norm(miocardio - longe, axis=1).min(), 8)
        centro = miocardio.mean(0)
        esperado = np.mean([ref.TransformIndexToPhysicalPoint([int(v) for v in p[::-1]])
                            for p in np.argwhere(m == 1) if tuple(p) != (2, 2, 2)], axis=0)
        self.assertLess(np.linalg.norm(centro - esperado), 1.0)
        with self.assertRaises(InterruptedError):
            estudo.cena(self.pasta.name, UID, mock.Mock(side_effect=InterruptedError))

    def test_recusa_uid_invalido_outra_serie_e_arquivo_estranho(self):
        for uid in ("", "../fora", "1.2/3", "a" * 5, None, "1" * 65):
            self.assertFalse(estudo.existe(self.pasta.name, uid), uid)
            with self.assertRaises(ValueError):
                estudo.caminho(self.pasta.name, uid)
        ref, m = grade((30, 40, 44)), camaras_simples()
        estudo.publicar(estudo.montar(UID, ref, m), self.pasta.name, UID + ".9")
        with self.assertRaises(ValueError):
            estudo.ler(self.pasta.name, UID + ".9")
        estudo.publicar(gzip.compress(b"nada"), self.pasta.name, UID)
        with self.assertRaises(Exception):
            estudo.ler(self.pasta.name, UID)
        danificado = bytearray(estudo.montar(UID, ref, m))
        danificado[10] = 0xff
        estudo.publicar(bytes(danificado), self.pasta.name, UID)
        with self.assertRaises((OSError, EOFError, ValueError)):
            estudo.ler(self.pasta.name, UID)
        with mock.patch.object(estudo, "MAX_VOXELS", 10), mock.patch.object(estudo, "MAX_TEXTO", 10):
            estudo.publicar(estudo.montar(UID, ref, m), self.pasta.name, UID)
            with self.assertRaisesRegex(ValueError, "grande demais"):
                estudo.ler(self.pasta.name, UID)

    def test_dono_que_encerrou_nao_publica(self):
        bruto = estudo.montar(UID, grade((30, 40, 44)), camaras_simples())
        with self.assertRaises(RuntimeError):
            estudo.publicar(bruto, self.pasta.name, UID, mock.Mock(side_effect=RuntimeError("encerrou")))
        self.assertFalse(estudo.existe(self.pasta.name, UID))
        self.assertEqual(list((Path(self.pasta.name) / "_RadAI" / "cardiaco").iterdir()), [])


ESP = 2.0


def serie_do_coracao(pasta):
    """TC sintética com o coração do teste do traçado. Devolve as câmaras e o pericárdio em (z, y, x) LPS."""
    hu, cam, peri = coracao((ESP,) * 3)
    para_lps = lambda a: np.ascontiguousarray(a[::-1, ::-1].transpose(2, 1, 0))
    hu, cam, peri = map(para_lps, (hu, cam, peri))
    n, linhas, colunas = hu.shape
    with mock.patch.multiple(fantoma, ROWS=linhas, COLS=colunas, PIXEL_MM=ESP, THICK_MM=ESP,
                             fatia=lambda i, _n: hu[i].astype(np.int16)):
        fantoma.escreve_serie(str(pasta), "FANTOMA_CORACAO", datetime(2026, 12, 24, 9, 0), n)
    return cam.astype(np.uint8), peri


def camaras_de_teste(cam):
    def rede(recorte, caixa, *_):
        return cam[caixa].copy(), False
    return rede


class Entrega(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="estudo_entrega_")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.raiz = Path(cls.temp.name)
        cls.serie = cls.raiz / "serie"
        cls.serie.mkdir()
        cls.cam, cls.peri = serie_do_coracao(cls.serie)
        cls.uid = str(pydicom.dcmread(next(cls.serie.glob("*.dcm")), stop_before_pixels=True).SeriesInstanceUID)

    def cruas(self):
        total = np.where(self.peri, 1, 0).astype(np.int16)
        total[self.cam == 6] = 2
        return {"total_v3": engine.MasksCruas(total, {1: "heart", 2: "aorta"}),
                "trunk_cavities": engine.MasksCruas(self.peri.astype(np.int16), {1: "pericardium"})}

    def entregar(self, nome, executar=None, **opcoes):
        destino = self.raiz / nome
        destino.mkdir()
        self.linhas = []
        saida = Saida(engine, self.serie, destino, "RS_RadAI_teste.dcm", tasks=["total_v3"], modalidade="CT",
                      log=self.linhas.append)
        self.tarefas = []
        saida.ao_progresso = lambda tarefa, estado: self.tarefas.append((tarefa, estado))
        # GUARDA: a vista dos pixels so vale enquanto a imagem existe.
        imagem = engine.load_sitk(str(self.serie))
        hu = sitk.GetArrayViewFromImage(imagem)
        opcoes = dict(dict(modo="auto", regioes=("torax",), volume_hu=hu, arcos_costais_moose=False, reto_jhu=False,
                           prv_da=True), **opcoes)
        with mock.patch.object(radai_prv_da, "_camaras_moose", camaras_de_teste(self.cam)):
            retorno = (executar or Saida.full_e_oar)(saida, self.cruas(), **opcoes)
        return destino, retorno, saida

    def nomes(self, arquivo):
        return {str(r.ROIName) for r in pydicom.dcmread(str(arquivo)).StructureSetROISequence}

    def conferir_estudo(self, destino, com_linha=True):
        mapa, _esp, _origem, _direcao, texto = estudo.ler(destino, self.uid)
        self.assertTrue({1, 2, 3, 4, 6, 7} <= set(np.unique(mapa).tolist()))
        self.assertEqual(len(texto["linha_da"]["pontos"]) > 50, com_linha)
        self.assertEqual([p.name for p in (destino / "_RadAI" / "cardiaco").iterdir()], [self.uid + ".nii.gz"])

    def test_sai_com_o_coracao_e_as_camaras_ficam_fora_do_rtstruct(self):
        destino, retorno, saida = self.entregar("auto")
        nomes = self.nomes(retorno["entregue"])
        self.assertTrue({"Heart_ai", "PRV_DA_ai"} <= nomes, nomes)
        self.assertFalse([n for n in nomes if "trium" in n or "entric" in n or "yoc" in n or "Pulmonary" in n], nomes)
        self.conferir_estudo(destino)
        self.assertIn(("prv_da", "completed"), self.tarefas)
        self.assertTrue(any("Estudo cardíaco gravado" in x for x in self.linhas))
        self.assertIsNone(saida.estudo_cardiaco, "as câmaras ficaram presas na memória")

    def test_sai_mesmo_quando_a_pessoa_excluiu_o_prv_da(self):
        destino, retorno, _ = self.entregar("sem_prv", oar_fora=["prv_da"])
        nomes = self.nomes(retorno["entregue"])
        self.assertIn("Heart_ai", nomes)
        self.assertNotIn("PRV_DA_ai", nomes)
        self.conferir_estudo(destino)
        self.assertFalse([t for t in self.tarefas if t[0] == "prv_da"], "o cartão mostrou uma PRV que não foi pedida")

    def descricao(self, retorno):
        rt = pydicom.dcmread(str(retorno["entregue"]))
        numero = next(r.ROINumber for r in rt.StructureSetROISequence if r.ROIName == "PRV_DA_ai")
        return next(str(o.ROIObservationDescription) for o in rt.RTROIObservationsSequence if o.ReferencedROINumber == numero)

    def test_prv_sem_o_tronco_avisa_e_diz_isso_na_estrutura(self):
        _, retorno, _ = self.entregar("com_tronco")
        self.assertIn("rascunho: tronco da coronaria esquerda e descendente anterior por regras", self.descricao(retorno))
        self.assertFalse([x for x in self.linhas if "sem o tronco" in x])
        real = radai_prv_da.tracar

        def com(**mudou):
            def tracar(*a, **k):
                mascara, ficha = real(*a, **k)
                return mascara, dict(ficha, **mudou)
            return mock.patch.object(radai_prv_da, "tracar", tracar)
        with com(tronco_mm=0.0):
            _, retorno, _ = self.entregar("tronco_curto")
        self.assertIn("rascunho: tronco da coronaria esquerda e", self.descricao(retorno), "a linha sai do óstio: o tronco está na PRV")
        self.assertFalse([x for x in self.linhas if "sem o tronco" in x])
        self.assertFalse([x for x in self.linhas if "tapam parte do sulco" in x])
        with com(tronco_mm=0.0, com_tronco=False, sulco_tapado=True):
            _, retorno, _ = self.entregar("sem_tronco")
        self.assertIn("rascunho: descendente anterior, sem o tronco da coronaria esquerda, por regras", self.descricao(retorno))
        self.assertTrue([x for x in self.linhas if "Aviso: PRV_DA sem o tronco da coronária esquerda" in x], self.linhas)
        self.assertTrue([x for x in self.linhas if "Aviso: PRV_DA: as câmaras" in x and "tapam parte do sulco" in x], self.linhas)

    def test_uma_vez_so_quando_ha_full(self):
        vezes = []
        real = radai_prv_da.tracar
        contar = lambda *a, **k: vezes.append(1) or real(*a, **k)
        with mock.patch.object(radai_prv_da, "tracar", contar):
            destino, retorno, _ = self.entregar("full", modo="perso", protocolos=("torax",), anatomia_geral_full=True,
                                                oar_fora=["prv_da"])
        self.assertTrue(retorno.get("full"), retorno)
        self.assertEqual(len(vezes), 1)
        self.conferir_estudo(destino)

    def test_sem_tracado_as_camaras_ainda_saem(self):
        with mock.patch.object(radai_prv_da.subprocess, "run", return_value=SimpleNamespace(
                returncode=1, stdout="", stderr="traçado recusado")):
            destino, retorno, _ = self.entregar("sem_linha")
        self.assertIn("Heart_ai", self.nomes(retorno["entregue"]))
        self.conferir_estudo(destino, com_linha=False)
        self.assertTrue(any("sem a linha da DA" in x for x in self.linhas))

    def test_falha_do_estudo_nao_muda_a_entrega(self):
        with mock.patch.object(estudo, "montar", side_effect=OSError("disco cheio")):
            destino, retorno, saida = self.entregar("falha")
        self.assertTrue({"Heart_ai", "PRV_DA_ai"} <= self.nomes(retorno["entregue"]))
        self.assertEqual(saida.gravados, ["oar"])
        self.assertFalse(estudo.existe(destino, self.uid))
        self.assertTrue(any("estudo cardíaco não gravado" in x and "A entrega não mudou" in x for x in self.linhas))

    def test_processo_filho_entrega_o_estudo_pela_mao_do_dono(self):
        np.save(self.raiz / "camaras.npy", self.cam)
        filho = self.raiz / "filho.py"
        filho.write_text("import sys\nfrom pathlib import Path\nsys.path[:0]=%r\nimport numpy as np\n"
                         "import radai_prv_da,radai_pos_filho\ncam=np.load(%r)\n"
                         "radai_prv_da._camaras_moose=lambda r,c,*_:(cam[c].copy(),False)\n"
                         "radai_pos_filho._filho(Path(sys.argv[1]))\n"
                         % ([str(AQUI.parent / "app"), str(AQUI)], str(self.raiz / "camaras.npy")), encoding="utf-8")
        conferido = []

        def executar(saida, cruas, **opcoes):
            saida.conferir_promocao = lambda: conferido.append(1)
            with mock.patch.object(radai_pos_filho, "__file__", str(filho)):
                return radai_pos_filho.executar(saida, cruas, _local=lambda *a, **k: self.fail("não usou o filho"),
                                                **opcoes)
        destino, retorno, _ = self.entregar("filho", executar)
        self.assertTrue({"Heart_ai", "PRV_DA_ai"} <= self.nomes(retorno["entregue"]))
        self.conferir_estudo(destino)
        self.assertGreaterEqual(len(conferido), 2, "a entrega e o estudo conferem o dono antes de promover")


if __name__ == "__main__":
    unittest.main(verbosity=2)
