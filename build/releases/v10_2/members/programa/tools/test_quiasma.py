"""Via óptica e hipófise pela base do crânio, num fantoma feito do próprio modelo ósseo."""
import json
import sys
import unittest
from pathlib import Path

import numpy as np
import SimpleITK as sitk

APP = Path(__file__).resolve().parents[1] / "app"
sys.path[:0] = [str(APP), str(APP.parent / "build")]
import radai_motores_full as motores
import radai_output as saida
import radai_quiasma as Q
import radai_via_optica as via
from engine import FONTE_PADRAO, MascaraCompacta
from radai_fontes_v9 import BUTI, QUIASMA

FORMA = (100, 140, 130)
SELA = np.array([50.0, 78.0, 64.0])


def fantoma(recuo=(0.0, 0.0)):
    """Base do crânio do modelo no meio, órbitas de lado e nervos em tubo, cada um podendo parar `recuo` mm antes."""
    m = Q.modelo()
    q = np.stack(np.meshgrid(*[np.arange(n, dtype=float) for n in FORMA], indexing="ij"), -1) - SELA
    hu = np.full(FORMA, 30, np.float32)
    casca = np.sqrt((q[..., 0] / 44) ** 2 + (q[..., 1] / 58) ** 2 + (q[..., 2] / 56) ** 2)
    hu[(casca > 0.92) & (casca < 1.0)] = 900
    hu[casca >= 1.0] = -1000
    for lado in (-1, 1):
        orbita = (q[..., 0] + 2) ** 2 + (q[..., 1] + 42) ** 2 + (q[..., 2] - 27 * lado) ** 2
        hu[orbita < 13 ** 2] = -80
    for nome in ("osso", "mole"):
        eixos = Q._grade(m, nome)
        centro = np.zeros(3) if nome == "osso" else np.array([m["reta_z"][0], m["reta_y"][0], 0.0])
        c = np.stack([(q[..., i] - centro[i] - eixos[i][0]) / (eixos[i][1] - eixos[i][0]) for i in range(3)])
        dentro = np.all([(c[i] >= 0) & (c[i] <= len(eixos[i]) - 1) for i in range(3)], 0)
        valor = Q.ndi.map_coordinates(m[nome], c[:, dentro], order=1)
        if nome == "osso":
            valor = (valor + Q.ndi.map_coordinates(m[nome], np.stack([c[0], c[1], len(eixos[2]) - 1 - c[2]])[:, dentro], order=1)) / 2
            hu[dentro] = valor
        else:
            hu[dentro] = np.where(hu[dentro] < 150, valor, hu[dentro])
    centro = np.array([m["reta_z"][0], m["reta_y"][0], 0.0])
    nervos = []
    for i, lado in enumerate((1, -1)):
        ponta = centro + [-Q.SUBIDA_MM, -Q.RECUO_MM, 8.0 * lado]
        orbita = np.array([-2.0, -36.0, 24.0 * lado])
        u = (orbita - ponta) / np.linalg.norm(orbita - ponta)
        nervos.append(via.tubo(FORMA, np.ones(3), np.stack([SELA + ponta + recuo[i] * u, SELA + orbita]), 2.0))
    return hu, nervos, SELA + centro


def tronco():
    """Tronco encefálico na direção em que ele fica com a cabeça reta, visto das pontas dos nervos."""
    a = np.radians(Q.RETA_DO_TRONCO)
    centro = SELA + [-2.0, -9.0, 0.0] + 45 * np.array([np.sin(a), np.cos(a), 0.0])
    q = np.stack(np.meshgrid(*[np.arange(n, dtype=float) for n in FORMA], indexing="ij"), -1) - centro
    return (np.abs(q[..., 0]) <= 20) & (q[..., 1] ** 2 + q[..., 2] ** 2 <= 12 ** 2)


def fletir(vol, graus, ordem=0):
    """O mesmo volume com a cabeça girada para cima ou para baixo em volta da sela."""
    q = np.stack(np.meshgrid(*[np.arange(n, dtype=float) for n in FORMA], indexing="ij"), -1) - SELA
    p = (q @ Q._inclinar(graus) + SELA).transpose(3, 0, 1, 2)
    return Q.ndi.map_coordinates(vol.astype(np.float32), p, order=ordem, mode="nearest")


def imagem(hu, sentido=(1, 1, 1)):
    a = hu[tuple(slice(None, None, s) for s in sentido)]
    im = sitk.GetImageFromArray(np.round(a).astype(np.int16))
    d = np.array(sentido[::-1], float)
    im.SetDirection(np.diag(d).ravel().tolist())
    im.SetOrigin([0.0 if s > 0 else float(n - 1) for s, n in zip(d, hu.shape[::-1])])
    return im


class QuiasmaEHipofise(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hu, cls.nervos, cls.centro = fantoma()

    def test_acha_o_lugar_o_tamanho_e_nao_sobrepoe(self):
        r = Q.montar(self.hu, np.ones(3), self.nervos)
        self.assertTrue(r["confiavel"], r["concordancia"])
        self.assertGreater(r["concordancia"], 0.8)
        achado = np.argwhere(r["quiasma"]).mean(0)
        self.assertLess(np.abs(achado - self.centro)[[0, 2]].max(), 2.0, achado - self.centro)
        self.assertLess(abs(achado - self.centro)[1], 3.5, achado - self.centro)
        self.assertAlmostEqual(r["quiasma"].sum() / 1000, Q.VOLUME_ML, delta=0.12)
        self.assertTrue(0.15 < r["hipofise"].sum() / 1000 < 0.9, r["hipofise"].sum())
        self.assertFalse((r["quiasma"] & r["hipofise"]).any())
        self.assertFalse((r["quiasma"] & (self.hu >= Q.OSSO_HU)).any())
        self.assertGreater(achado[0], np.argwhere(r["hipofise"]).mean(0)[0] + 3)
        self.assertEqual(Q.ndi.label(r["quiasma"], np.ones((3, 3, 3)))[1], 1)

    def inteiro(self, *partes):
        self.assertEqual(Q.ndi.label(np.logical_or.reduce(partes), np.ones((3, 3, 3)))[1], 1)

    def test_o_nervo_chega_ao_quiasma_sem_corte_vazio(self):
        r = Q.montar(self.hu, np.ones(3), self.nervos)
        for i, nervo in enumerate(self.nervos):
            falta, sobra = via.completar(nervo, nervo, r["quiasma"], self.hu, np.ones(3), r["plano"][1], i == 0)
            self.assertFalse(sobra.any())
            self.assertFalse((falta & (nervo | r["quiasma"])).any())
            self.inteiro(nervo, falta, r["quiasma"])

    def test_nervo_em_pedacos_vira_um_so_e_a_lasca_fora_do_eixo_sai(self):
        r = Q.montar(self.hu, np.ones(3), self.nervos)
        nervo = self.nervos[0].copy()
        nervo[:, 55:61] = False
        lasca = np.zeros(FORMA, bool)
        lasca[70:73, 50:53, 100:103] = True
        falta, sobra = via.completar(nervo | lasca, nervo, r["quiasma"], self.hu, np.ones(3), r["plano"][1], True)
        np.testing.assert_array_equal(sobra, lasca)
        self.inteiro(nervo, falta, r["quiasma"])

        longe = Q.ndi.distance_transform_edt(~(self.nervos[0] | r["quiasma"]))
        self.assertLess(longe[falta].max(), 3.0)

    def test_quiasma_longe_demais_nao_recebe_tubo(self):
        longe = np.zeros(FORMA, bool)
        longe[50:53, 125:130, 58:70] = True
        self.assertIsNone(via.completar(self.nervos[0], self.nervos[0], longe, self.hu, np.ones(3), np.eye(3), True))

    def test_a_fronteira_nao_deixa_voxel_solto(self):
        nervo, vizinho = np.zeros((2, 12, 24, 24), bool)
        nervo[6, 2:14, 10:12] = True
        vizinho[5:8, 14:18, 8:16] = True
        solto = nervo.copy()
        solto[6, 18, 12] = True
        limpo, soltos = via.lascas(solto, vizinho)
        np.testing.assert_array_equal(limpo, nervo)
        self.assertEqual(np.argwhere(soltos).tolist(), [[6, 18, 12]])

        nervo[6, 18:22, 10:12] = True
        limpo, soltos = via.lascas(nervo, vizinho)
        np.testing.assert_array_equal(limpo, nervo)
        self.assertFalse(soltos.any())
        self.assertFalse(via.lascas(np.zeros_like(nervo), vizinho)[0].any())

    def test_tratos_e_haste_saem_do_quiasma_sem_sobrepor(self):
        for sp in ((1.0, 1.0, 1.0), (3.0, 1.0, 1.0)):
            with self.subTest(sp=sp):
                passo = int(sp[0])
                r = Q.montar(self.hu[::passo], np.array(sp), [n[::passo] for n in self.nervos], tronco=np.argwhere(tronco()).astype(float))
                partes = [r[k] for k in ("quiasma", "trato_esquerdo", "trato_direito", "hipofise", "haste")]
                self.assertTrue(all(p.any() for p in partes), [int(p.sum()) for p in partes])
                self.assertEqual(int(np.sum(partes, 0).max()), 1, "duas estruturas no mesmo voxel")
                self.inteiro(*partes)
                q, e, d, h, s = (np.argwhere(p).mean(0) * sp for p in partes)
                self.assertGreater(e[2], q[2] + 5)
                self.assertLess(d[2], q[2] - 5)
                self.assertGreater(min(e[1], d[1]), q[1] + 5, "o trato vai para trás")
                self.assertTrue(h[0] < s[0] < q[0] + 0.5, (h, s, q))
                self.assertFalse((r["trato_esquerdo"] & tronco()[::passo]).any())

    def test_o_tronco_da_a_flexao_da_cabeca(self):
        for graus in (-35.0, 35.0):
            with self.subTest(graus=graus):
                hu = fletir(self.hu, graus, 1)
                nervos = [fletir(n, graus) > 0.5 for n in self.nervos]
                centro = SELA + (self.centro - SELA) @ Q._inclinar(graus).T
                r = Q.montar(hu, np.ones(3), nervos, tronco=np.argwhere(fletir(tronco(), graus) > 0.5).astype(float))
                self.assertTrue(r["confiavel"], r["concordancia"])
                erro = np.argwhere(r["quiasma"]).mean(0) - centro
                self.assertLess(np.abs(erro).max(), 3.5, erro)
                self.assertAlmostEqual(abs(r["giro"]), 35, delta=10)
        curto = np.argwhere(tronco())[:5000].astype(float)
        self.assertIsNone(Q.flexao(*Q.lados(self.nervos, np.ones(3)), curto, np.ones(3)), "tronco cortado não serve")

    def test_cabeca_fletida_sem_tronco_nao_passa_por_certa(self):
        erros = []
        for graus in (-35.0, 35.0):
            r = Q.montar(fletir(self.hu, graus, 1), np.ones(3), [fletir(n, graus) > 0.5 for n in self.nervos])
            erro = np.abs(np.argwhere(r["quiasma"]).mean(0) - (SELA + (self.centro - SELA) @ Q._inclinar(graus).T)).max()
            erros.append((graus, r["confiavel"], round(float(erro), 1)))
        self.assertTrue(all(not certo or erro < 3.5 for _, certo, erro in erros), erros)

    def test_nervos_desiguais_nao_levam_o_quiasma_para_o_lado(self):
        hu, nervos, centro = fantoma((0.0, 7.0))
        r = Q.montar(hu, np.ones(3), nervos)
        achado = np.argwhere(r["quiasma"]).mean(0)
        self.assertLess(abs(achado[2] - centro[2]), 2.0, achado - centro)
        self.assertGreater(r["simetria"], Q.SIMETRIA_MIN)

    def test_a_posicao_decide_o_lado_do_nervo(self):
        a = Q.montar(self.hu, np.ones(3), self.nervos)
        b = Q.montar(self.hu, np.ones(3), self.nervos[::-1])
        for k in ("quiasma", "trato_esquerdo", "trato_direito", "haste"):
            np.testing.assert_array_equal(a[k], b[k], k)

    def test_sem_partida_nao_inventa(self):
        im = imagem(self.hu)
        with self.assertRaises(Q.SemPartida):
            Q.na_serie(im, [None, None])
        with self.assertRaises(Q.SemPartida):
            Q.na_serie(im, [np.zeros(FORMA, bool), np.zeros(FORMA, bool)])
        with self.assertRaises(Q.SemPartida):
            Q.na_serie(im, [self.nervos[0], None])
        with self.assertRaises(Q.SemPartida):
            Q.na_serie(imagem(np.full(FORMA, 30, np.float32)), self.nervos)
        inclinada = imagem(self.hu)
        inclinada.SetDirection(sitk.Euler3DTransform((0, 0, 0), 0.6, 0, 0).GetMatrix())
        with self.assertRaises(Q.SemPartida):
            Q.na_serie(inclinada, self.nervos)

    def test_o_sentido_da_grade_nao_muda_o_resultado(self):
        direto = Q.na_serie(imagem(self.hu), self.nervos)
        for sentido in ((1, -1, -1), (-1, 1, 1)):
            vira = tuple(slice(None, None, s) for s in sentido)
            r = Q.na_serie(imagem(self.hu, sentido), [n[vira] for n in self.nervos])
            for k in Q.DESTINOS:
                np.testing.assert_array_equal(np.asarray(r["orgaos"][k])[vira], np.asarray(direto["orgaos"][k]), k)
            self.assertEqual(set(r["nervos"]), set(Q.NERVOS))

    def test_na_serie_troca_o_quiasma_da_rede_e_guarda_a_reserva(self):
        buti = np.zeros(FORMA, bool)
        buti[70:73, 60:64, 60:68] = True
        fora = motores.Extras()
        fora["reservas"] = dict(zip(Q.NERVOS, self.nervos))
        fora["orgaos"]["optic_chiasm"] = buti
        fora["orgaos"]["brain_brainstem"] = MascaraCompacta.de(tronco())
        fora["origem"].update({"optic_chiasm": BUTI, "brain_brainstem": BUTI})
        linhas = []
        curto = self.nervos[0].copy()
        curto[:, 50:] = False
        self.assertTrue(motores.quiasma_na_serie(imagem(self.hu), {"head_glands_cavities": {Q.NERVOS[0]: curto}}, fora, linhas.append))
        self.assertEqual({fora["origem"][k] for k in Q.DESTINOS}, {QUIASMA})
        self.assertIs(fora["reservas"]["optic_chiasm"], buti)
        for k in Q.DESTINOS:
            self.assertIn("Braga", fora["observacoes"][k])
            self.assertTrue(fora["observacoes"][k].isascii(), k)
        self.assertIn("confira na RM", fora["observacoes"]["pituitary_stalk"])
        self.assertIn(FONTE_PADRAO, fora["elos_opticos"])
        self.assertTrue(any("encaixe" in x and "flexão da cabeça" in x and "não medida" not in x for x in linhas), linhas)

        masks = {**{k: fora["orgaos"][k] for k in Q.DESTINOS}, Q.NERVOS[0]: MascaraCompacta.de(curto)}
        antes = int(curto.sum())
        ditas = []
        saida._levar_nervos_ao_quiasma(masks, {"optic_chiasm": QUIASMA, Q.NERVOS[0]: FONTE_PADRAO}, fora)
        saida._soldar_via_optica(masks, np.ones(3), ditas.append)
        nervo, quiasma = np.asarray(masks[Q.NERVOS[0]]), np.asarray(masks["optic_chiasm"])
        self.assertGreater(int(nervo.sum()), antes)
        self.assertFalse((nervo & quiasma).any())
        self.inteiro(nervo, quiasma)
        self.assertEqual(ditas, ["via óptica: nervos, quiasma e tratos numa peça só"])

    def entregar(self, nervos, outra=None, eleita=BUTI, linhas=None):
        """Da saída da rede do encéfalo às máscaras entregues. `outra` são os nervos do TotalSegmentator."""
        fora = motores.Extras()
        fora["reservas"] = {k: MascaraCompacta.de(n) for k, n in zip(Q.NERVOS, nervos)}
        fora["orgaos"]["optic_chiasm"] = MascaraCompacta.de(Q.montar(self.hu, np.ones(3), self.nervos)["quiasma"])
        fora["origem"]["optic_chiasm"] = BUTI
        linhas = [] if linhas is None else linhas
        cruas = {"head_glands_cavities": dict(zip(Q.NERVOS, outra))} if outra else {}
        self.assertTrue(motores.quiasma_na_serie(imagem(self.hu), cruas, fora, linhas.append), linhas)
        dos_nervos = cruas["head_glands_cavities"] if eleita == FONTE_PADRAO else fora["reservas"]
        masks = {**fora["orgaos"], **{k: MascaraCompacta.de(np.asarray(dos_nervos[k])) for k in Q.NERVOS}}
        saida._levar_nervos_ao_quiasma(masks, {**fora["origem"], **dict.fromkeys(Q.NERVOS, eleita)}, fora)
        saida._soldar_via_optica(masks, np.ones(3), linhas.append)
        partes = {k: np.asarray(m) for k, m in masks.items()}
        self.assertEqual(int(np.sum(list(partes.values()), 0).max()), 1, "duas estruturas no mesmo voxel")
        for k in Q.NERVOS:
            self.inteiro(partes[k], partes["optic_chiasm"])
        self.assertIn("via óptica: nervos, quiasma e tratos numa peça só", linhas)
        return partes

    def test_rede_que_troca_o_nome_dos_nervos_nao_troca_o_trecho(self):
        curto = [n.copy() for n in self.nervos]
        for n in curto:
            n[:, 60:] = False
        certo, trocado = self.entregar(curto), self.entregar(curto[::-1])
        for k in Q.NERVOS:
            np.testing.assert_array_equal(trocado[k], certo[k], k)
        self.assertGreater(np.argwhere(certo[Q.NERVOS[0]])[:, 2].min(), SELA[2])
        self.assertLess(np.argwhere(certo[Q.NERVOS[1]])[:, 2].max(), SELA[2])

    def test_voxel_solto_da_rede_nao_encurta_o_nervo(self):
        certo = self.entregar(self.nervos)
        for y, n in ((114, 2), (137, 1)):
            solto = self.nervos[0].copy()
            solto[45:45 + n, y:y + 2, 64:66] = True
            com = self.entregar([solto, self.nervos[1]])
            for k in Q.NERVOS:
                np.testing.assert_array_equal(com[k], certo[k], "%s com %d voxels em y %d" % (k, 4 * n, y))

    def test_nervo_que_passa_do_quiasma_nao_cobre_os_tratos_nem_a_hipofise(self):
        def com_mais(a, b):
            return [n | via.tubo(FORMA, np.ones(3), np.array([self.centro + [*p[:2], p[2] * s] for p in (a, b)]), 2.0)
                    for n, s in zip(self.nervos, (1, -1))]
        for nome, outra in (("trato", com_mais((0, -8, 7), (2, 14, 9))), ("hipófise", com_mais((-1, -8, 8), (-7, -3, 5)))):
            with self.subTest(nome):
                partes = self.entregar(self.nervos, outra, FONTE_PADRAO)
                atras = np.argwhere(partes["optic_chiasm"]).mean(0)[1]
                for k in Q.NERVOS:
                    self.assertLessEqual(np.argwhere(partes[k])[:, 1].max(), atras + 1.5, "atrás do quiasma não há nervo")

    def test_nervos_que_se_tocam_na_linha_media(self):
        def ate_o_meio(lado):
            return via.tubo(FORMA, np.ones(3), np.array([self.centro + [-1, -9, 8 * lado], self.centro + [0, -5, lado]]), 2.0)
        juntos = [self.nervos[0] | ate_o_meio(1), self.nervos[1] | ate_o_meio(-1)]
        self.assertEqual(Q.ndi.label(juntos[0] | juntos[1], np.ones((3, 3, 3)))[1], 1)
        partes = self.entregar(juntos)
        erro = np.argwhere(partes["optic_chiasm"]).mean(0) - self.centro
        self.assertLess(np.abs(erro).max(), 3.5, erro)

        metade = np.arange(FORMA[1])[None, :, None] < 58
        with self.assertRaises(Q.SemPartida):
            Q.lados([self.nervos[0] & metade, self.nervos[0] & ~metade], np.ones(3))

    def test_a_falha_de_um_nervo_e_dita_pelo_lado(self):
        r = Q.montar(self.hu, np.ones(3), self.nervos)
        curto = self.nervos[1].copy()
        curto[:, 60:] = False
        masks = {"optic_chiasm": MascaraCompacta.de(r["quiasma"]), Q.NERVOS[0]: MascaraCompacta.de(self.nervos[0]), Q.NERVOS[1]: MascaraCompacta.de(curto)}
        falta, _ = via.completar(self.nervos[0], self.nervos[0], r["quiasma"], self.hu, np.ones(3), r["plano"][1], True)
        ditas = []
        saida._levar_nervos_ao_quiasma(masks, {"optic_chiasm": QUIASMA, **dict.fromkeys(Q.NERVOS, BUTI)},
                                       {"elos_opticos": {BUTI: {Q.NERVOS[0]: falta}}})
        saida._soldar_via_optica(masks, np.ones(3), ditas.append)
        self.assertEqual(ditas, ["via óptica: ainda há falha entre o nervo direito e o quiasma; confira o trajeto"])

    def test_haste_de_poucos_voxels_vai_ao_arquivo(self):
        import tempfile
        from datetime import datetime
        import engine
        import pydicom
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from make_test_series import escreve_serie
        haste = np.zeros((40, 128, 128), bool)
        haste[20:23, 60, 60:62] = haste[20:23, 61, 60] = True
        quiasma = np.zeros_like(haste)
        quiasma[23:26, 58:64, 54:68] = True
        masks = {"pituitary_stalk": haste, "optic_chiasm": quiasma, "eye_lens_left": np.roll(haste, 30, 2)}
        with tempfile.TemporaryDirectory() as pasta:
            escreve_serie(pasta, "PAC_HASTE", datetime(2026, 12, 1), len(haste))
            arquivo, _ = engine.build_rtstruct(pasta, masks, origem=dict.fromkeys(masks, QUIASMA))
            ds = pydicom.dcmread(arquivo)
        nomes = {r.ROINumber: r.ROIName for r in ds.StructureSetROISequence}
        cortes = {nomes[r.ReferencedROINumber]: [len(c.ContourData) // 3 for c in r.get("ContourSequence", [])] for r in ds.ROIContourSequence}
        self.assertEqual(len(cortes["PituitStalk_ai"]), 3, cortes)
        self.assertGreaterEqual(min(cortes["PituitStalk_ai"]), 3)
        self.assertFalse([n for n in cortes if n.startswith("Lens")], "o piso das outras estruturas não muda")

    def test_sem_confirmacao_o_nervo_chega_ao_quiasma_da_rede(self):
        hu = np.full(FORMA, 30, np.float32)
        buti = Q.montar(self.hu, np.ones(3), self.nervos)["quiasma"]
        fora = motores.Extras()
        curto = [n.copy() for n in self.nervos]
        for n in curto:
            n[:, 60:] = False
        fora["reservas"] = dict(zip(Q.NERVOS, curto))
        fora["orgaos"]["optic_chiasm"] = MascaraCompacta.de(buti)
        fora["origem"]["optic_chiasm"] = BUTI
        linhas = []
        self.assertFalse(motores.quiasma_na_serie(imagem(hu), {}, fora, linhas.append))
        self.assertEqual(fora["origem"], {"optic_chiasm": BUTI})
        self.assertEqual(set(fora["orgaos"]), {"optic_chiasm"})
        self.assertTrue(any("com os nervos ligados a ele" in x for x in linhas), linhas)
        masks = {"optic_chiasm": fora["orgaos"]["optic_chiasm"], **{k: fora["reservas"][k] for k in Q.NERVOS}}
        self.assertGreater(Q.ndi.label(np.logical_or.reduce([np.asarray(m) for m in masks.values()]), np.ones((3, 3, 3)))[1], 1)
        saida._levar_nervos_ao_quiasma(masks, {"optic_chiasm": BUTI, **{k: BUTI for k in Q.NERVOS}}, fora)
        self.inteiro(*masks.values())

        antes = dict(masks)
        saida._levar_nervos_ao_quiasma(masks, {"optic_chiasm": "cads_558", **{k: BUTI for k in Q.NERVOS}}, fora)
        self.assertEqual({k: id(v) for k, v in masks.items()}, {k: id(v) for k, v in antes.items()})

    def test_sem_confirmacao_fica_o_quiasma_da_rede_e_a_hipofise_nao_sai(self):
        buti = np.zeros(FORMA, bool)
        fora = motores.Extras()
        fora["reservas"] = dict(zip(Q.NERVOS, self.nervos))
        fora["orgaos"]["optic_chiasm"] = buti
        fora["origem"]["optic_chiasm"] = BUTI
        linhas = []
        self.assertFalse(motores.quiasma_na_serie(imagem(np.full(FORMA, 30, np.float32)), {}, fora, linhas.append))
        self.assertIs(fora["orgaos"]["optic_chiasm"], buti)
        self.assertEqual(fora["origem"], {"optic_chiasm": BUTI})
        self.assertNotIn("pituitary", fora["orgaos"])
        self.assertFalse(fora["falhas"])
        self.assertTrue(any("não saem nesta série" in x for x in linhas))

    def test_o_modelo_entra_no_pacote_e_traz_a_origem_dos_dados(self):
        import empacotar_instalador as pacote
        nome = "app/data/" + Q.MODELO.name
        self.assertTrue(pacote.entra(nome))
        pacote.conferir_sem_phi([(nome, Q.MODELO)])
        self.assertEqual(Q.MODELO.suffix, ".json", "o preparador da estação só copia .json da pasta de dados")
        origem = json.loads(Q.MODELO.read_text(encoding="utf-8"))["origem"]
        aviso = (APP.parent / "NOTICE").read_text(encoding="utf-8")
        for campo in ("dados", "url", "licenca", "licenca_url"):
            self.assertIn(origem[campo], aviso)


if __name__ == "__main__":
    unittest.main(verbosity=2)
