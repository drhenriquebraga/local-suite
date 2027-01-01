# -*- coding: utf-8 -*-
"""O reto da rede não leva o órgão da frente nem cai fora do intestino."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "tools")]
import engine
import radai_geom
import radai_reto_limite as limite
from radai_rectum_jhu import SemLocalizacao


def pelve(sp=(1.5, 1.5, 1.5), utero=True, parede=2.0):
    """Reto da rede = intestino + parede + canal anal, com um útero de 24 mm grudado na frente em parte da altura."""
    forma = tuple(int(round(mm / s)) for mm, s in zip((120, 120, 120), sp))
    z, y, x = (i * s for i, s in zip(np.indices(forma), sp))
    r = np.hypot(y - 75, x - 60)
    colon = (r <= 12) & (z >= 36) & (z <= 108)
    reto = (r <= 12 + parede) & (z >= 9) & (z <= 96)
    corpo = np.hypot(np.hypot(y - 47, x - 58), z - 70) <= 16
    return reto | (corpo if utero else False), colon, corpo & ~(r <= 12 + parede), reto


def com_pe(z_do_sacro):
    """A pelve com 30 mm de TC a mais embaixo: o reto começa em 39 mm e o sacro fica atrás dele, da altura pedida para cima."""
    rede, colon, _, _ = pelve(utero=False)
    rede, colon = (np.pad(m, ((20, 0), (0, 0), (0, 0))) for m in (rede, colon))
    z, y, x = (i * 1.5 for i in np.indices(rede.shape))
    return rede, colon, (y >= 96) & (abs(x - 60) <= 20) & (z >= z_do_sacro), z


def liso(rede, base=(), utero=None):
    """O que se entrega quando nada foi cortado: a máscara da rede, só alisada."""
    return limite.liso(rede, dict(base).get, radai_geom.Grade((1.5,) * 3), utero)


def ml(m, sp=(1.5, 1.5, 1.5)):
    return np.count_nonzero(m) * np.prod(sp) / 1000


class RetoLimite(unittest.TestCase):
    def test_o_orgao_da_frente_sai_e_o_reto_fica(self):
        for sp in ((1.5, 1.5, 1.5), (3.0, .98, .98), (5.0, 1.17, 1.17)):
            with self.subTest(sp=sp):
                rede, colon, corpo, reto = pelve(sp)
                novo, dados = limite.conferir(rede, {"colon": colon}.get, radai_geom.Grade(sp))
                self.assertLess(ml(novo & corpo, sp), .12 * ml(corpo, sp))
                self.assertLess(ml(reto & ~novo, sp), .01 * ml(reto, sp))
                self.assertFalse((novo & ~rede).any())
                self.assertAlmostEqual(dados["a_frente_ml"], ml(rede & ~novo, sp), delta=.06)
                self.assertIn("útero", dados["aviso"])

    def test_a_ponta_presa_so_por_baixo_nao_fica_solta_no_corte(self):
        rede, colon, corpo, _ = pelve()
        z, y, x = (i * 1.5 for i in np.indices(rede.shape))
        fio = (abs(x - 84.8) <= 1) & (abs(y - 62.2) <= 1) & (z >= 40) & (z <= 70)
        ponte = (abs(z - 41) <= 1.6) & (abs(y - 66) <= 6) & (x >= 66) & (x <= 86)
        grade = radai_geom.Grade((1.5,) * 3)
        novo, _ = limite.conferir(rede | fio | ponte, {"colon": colon}.get, grade)
        cortados = np.flatnonzero((rede & ~limite.conferir(rede, {"colon": colon}.get, grade)[0]).any((1, 2)))
        self.assertGreater(len(cortados), 10)
        self.assertFalse((novo & fio)[cortados].any())
        abaixo = np.zeros_like(fio)
        abaixo[:cortados[0]] = True
        np.testing.assert_array_equal(novo & abaixo, (rede | fio | ponte) & abaixo, "no corte em que nada saiu, tudo fica")

    def test_o_que_o_corte_deixa_solto_acima_sai_junto(self):
        rede, colon, _, _ = pelve()
        z, y, x = (i * 1.5 for i in np.indices(rede.shape))
        ponta = (np.hypot(y - 44, x - 58) <= 2.6) & (z >= 80) & (z <= 100)
        novo, _ = limite.conferir(rede | ponta, {"colon": colon}.get, radai_geom.Grade((1.5,) * 3))
        self.assertFalse((novo & ponta).any())

    def test_a_rede_que_atravessa_o_orgao_da_frente_com_o_reto_atras(self):
        certo, colon, _, _ = pelve(utero=False)
        z, y, x = (i * 1.5 for i in np.indices(certo.shape))
        grade, trecho = radai_geom.Grade((1.5,) * 3), (z > 55) & (z < 75)
        atalho = (np.hypot(y - 38, x - 50) <= 9) & trecho
        rede = (certo & ~trecho) | atalho
        da_frente = (np.hypot(y - 14, x - 50) <= 10) & trecho
        do_lado = (np.hypot(y - 45, x - 72) <= 9) & trecho
        for atras in (colon, colon | da_frente):
            novo, dados = limite.conferir(rede, {"colon": atras}.get, grade)
            self.assertFalse((novo & atalho).any())
            np.testing.assert_array_equal(novo & ~trecho, certo & ~trecho)
            self.assertGreater(dados["a_frente_ml"], 4)

        for alca in (colon & False, do_lado, da_frente):
            np.testing.assert_array_equal(limite.conferir(rede, {"colon": (colon & ~trecho) | alca}.get, grade)[0], rede)

    def test_parede_grossa_junto_do_anus_e_musculo(self):
        rede, colon, _, _ = pelve(utero=False)
        z, y, x = (i * 1.5 for i in np.indices(rede.shape))
        esfincter = (np.hypot(y - 75, x - 60) <= 20) & (z >= 30) & (z <= 46)
        novo, dados = limite.conferir(rede | esfincter, {"colon": colon}.get, radai_geom.Grade((1.5,) * 3))
        np.testing.assert_array_equal(novo, rede | esfincter)
        self.assertEqual(dados, {})

    def test_reto_certo_volta_igual_ate_o_canal_anal(self):
        for parede in (0.0, 2.0, 4.0):
            rede, colon, _, _ = pelve(utero=False, parede=parede)
            novo, dados = limite.conferir(rede, {"colon": colon}.get, radai_geom.Grade((1.5,) * 3))
            np.testing.assert_array_equal(novo, rede)
            self.assertEqual(dados, {})

    def test_vale_para_o_paciente_e_nao_para_a_ordem_dos_cortes(self):
        rede, colon, _, _ = pelve()
        certo = limite.conferir(rede, {"colon": colon}.get, radai_geom.Grade((1.5,) * 3))[0]
        vira = (slice(None, None, -1), slice(None, None, -1), slice(None))
        novo = limite.conferir(rede[vira], {"colon": colon[vira]}.get,
                               radai_geom.Grade((1.5,) * 3, ("inf", "ant", "esq")))[0]
        np.testing.assert_array_equal(novo[vira], certo)
        deitado = (2, 0, 1)
        novo = limite.conferir(rede.transpose(deitado), {"colon": colon.transpose(deitado)}.get,
                               radai_geom.Grade((1.5,) * 3, ("esq", "sup", "post")))[0]
        np.testing.assert_array_equal(novo.transpose(np.argsort(deitado)), certo)

    def test_o_mesmo_volume_atras_do_intestino_nao_sai(self):
        rede, colon, _, _ = pelve()
        contrario = radai_geom.Grade((1.5,) * 3, ("sup", "ant", "esq"))
        np.testing.assert_array_equal(limite.conferir(rede, {"colon": colon}.get, contrario)[0], rede)

    def test_sem_intestino_na_base_o_reto_fica_como_veio(self):
        rede, colon, _, _ = pelve()
        for base in ({}, {"colon": np.zeros_like(colon)}, {"colon": np.roll(colon, 40, 2)}):
            np.testing.assert_array_equal(limite.conferir(rede, base.get, radai_geom.Grade((1.5,) * 3))[0], rede)

    def test_no_protocolo_de_reto_so_avisa(self):
        rede, colon, _, _ = pelve()
        novo, dados = limite.conferir(rede, {"colon": colon}.get, radai_geom.Grade((1.5,) * 3), cortar=False)
        np.testing.assert_array_equal(novo, rede)
        self.assertFalse(dados["retirado"])
        self.assertIn("tumor", dados["aviso"])

    def test_o_que_entra_no_osso_sai_com_o_que_fica_alem_dele(self):
        rede, colon, _, _ = pelve(utero=False)
        z, y, x = (i * 1.5 for i in np.indices(rede.shape))
        ponta = (np.hypot(y - 84, x - 60) <= 5) & (z > 96) & (z <= 116)
        sacro = (z >= 98) & (z <= 107) & (y >= 72)
        grade = radai_geom.Grade((1.5,) * 3)
        novo, dados = limite.conferir(rede | ponta, {"colon": colon & (z < 96), "sacrum": sacro}.get, grade)
        self.assertFalse((novo & (sacro | (z > 107))).any())
        np.testing.assert_array_equal(novo & (z < 96), rede & (z < 96))
        self.assertIn("no osso", dados["aviso"])
        novo, _ = limite.conferir(rede | ponta, {"colon": colon & (z < 96), "sacrum": sacro}.get, grade, cortar=False)
        self.assertFalse((novo & (sacro | (z > 107))).any())
        self.assertTrue((novo & ponta).any())

        novo, _ = limite.conferir(rede | ponta, {"colon": colon | (ponta & (z > 107)), "sacrum": sacro}.get, grade)
        np.testing.assert_array_equal(novo & (z > 107), ponta & (z > 107))

        casca = np.zeros_like(rede)
        casca[30:36] = rede[30:36] & ~np.roll(rede, -1, 1)[30:36]
        self.assertTrue(0 < ml(casca) < .5)
        np.testing.assert_array_equal(limite.conferir(rede, {"colon": colon, "sacrum": casca}.get, grade)[0], rede)

    def test_a_rede_que_entra_no_sacro_sai_dali_para_cima(self):
        rede, colon, _, _ = pelve(utero=False)
        z, y, x = (i * 1.5 for i in np.indices(rede.shape))
        ponta = (np.hypot(y - 75, x - 60) <= 9) & (z > 96) & (z <= 116)
        sacro = (z >= 98) & (y >= 78)
        inteira, abaixo = rede | ponta, z <= 87
        base = {"colon": colon & abaixo, "sacrum": sacro}
        vira, deitado = (slice(None, None, -1),) * 2 + (slice(None),), (2, 0, 1)
        for nome, leva, volta, ordem in (
                ("reta", lambda m: m, lambda m: m, ("sup", "post", "esq")),
                ("de cabeça para baixo", lambda m: m[vira], lambda m: m[vira], ("inf", "ant", "esq")),
                ("sagital", lambda m: m.transpose(deitado), lambda m: m.transpose(np.argsort(deitado)), ("esq", "sup", "post"))):
            with self.subTest(nome):
                grade = radai_geom.Grade((1.5,) * 3, ordem)
                local = {k: leva(m) for k, m in base.items()}
                novo, dados = limite.conferir(leva(inteira), local.get, grade)
                np.testing.assert_array_equal(volta(novo), inteira & abaixo)
                self.assertAlmostEqual(dados["no_osso_ml"], ml(inteira & ~abaixo), delta=.06)

                novo, _ = limite.conferir(leva(inteira), local.get, grade, cortar=False)
                np.testing.assert_array_equal(volta(novo), inteira & ~sacro)
        grade = radai_geom.Grade((1.5,) * 3)

        coccix = (abs(z - 60) <= 6) & (y >= 82)
        novo, _ = limite.conferir(inteira, {"colon": colon & abaixo, "sacrum": coccix}.get, grade)
        np.testing.assert_array_equal(novo, inteira & ~coccix)
        novo, _ = limite.conferir(inteira, {"sacrum": sacro}.get, grade)
        np.testing.assert_array_equal(novo, inteira & ~sacro)

    def test_reto_dentro_de_osso_e_musculo_e_recusado(self):
        rede, colon, _, _ = pelve(utero=False)
        osso = np.zeros_like(rede)
        osso[:, :, :40] = True
        grade = radai_geom.Grade((1.5,) * 3)
        pouco = np.zeros_like(rede)
        pouco[:, :, :34] = True
        self.assertTrue(.02 < (rede & pouco).sum() / rede.sum() < .12)
        np.testing.assert_array_equal(limite.conferir(rede, {"colon": colon, "iliopsoas_left": pouco}.get, grade)[0], rede)
        with self.assertRaises(SemLocalizacao):
            limite.conferir(rede, {"colon": colon, "hip_left": osso}.get, grade)

    def test_a_rede_que_nao_chega_ao_canal_anal_e_recusada(self):
        vira = (slice(None, None, -1),) * 2 + (slice(None),)
        for nome, leva, ordem in (("reta", lambda m: m, ("sup", "post", "esq")), ("de cabeça para baixo", lambda m: m[vira], ("inf", "ant", "esq"))):
            grade = radai_geom.Grade((1.5,) * 3, ordem)

            def conferir(reto, colon, sacro, cortar=True):
                return leva(limite.conferir(leva(reto), {"colon": leva(colon), "sacrum": leva(sacro)}.get, grade, cortar)[0])
            with self.subTest(nome):
                rede, colon, sacro, _ = com_pe(60)
                np.testing.assert_array_equal(conferir(rede, colon, sacro), rede, "passa 21 mm do sacro")
                for z_do_sacro in (45, 20):
                    rede, colon, sacro, _ = com_pe(z_do_sacro)
                    for cortar in (True, False):
                        with self.assertRaisesRegex(SemLocalizacao, "fora do lugar"):
                            conferir(rede, colon, sacro, cortar)

                    curta = [m[24:] for m in (rede, colon, sacro)]
                    np.testing.assert_array_equal(conferir(*curta), curta[0])

                rede, colon, sacro, _ = com_pe(60)
                sacro[4:6, 70:74, 38:42] = True
                np.testing.assert_array_equal(conferir(rede, colon, sacro), rede)

    def test_mascara_compacta_da_base_da_o_mesmo(self):
        rede, colon, _, _ = pelve()
        grade = radai_geom.Grade((1.5,) * 3)
        c = engine.MascaraCompacta.de
        np.testing.assert_array_equal(limite.conferir(c(rede), {"colon": c(colon), "sacrum": c(colon & False)}.get, grade)[0],
                                      limite.conferir(rede, {"colon": colon}.get, grade)[0])


class NaEntrega(unittest.TestCase):
    def aplicar(self, rede, base, **conferir_reto):
        import radai_study_modelos
        falas, estados = [], []
        fonte = SimpleNamespace(engine=engine, modalidade="CT", log=falas.append,
                                informar_tarefa=lambda t, e: estados.append((t, e)),
                                _img_lida=SimpleNamespace(GetSize=lambda: rede.shape[::-1]))
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"RADAI_CALIB_DIR": temp}), \
                patch("radai_rectum_jhu.segmentar", return_value=(rede, {})):
            r = radai_study_modelos.aplicar(fonte, base, {}, {"rectum", "colon"}, {"pelve"},
                                            radai_geom.Grade((1.5,) * 3), "cpu", "", usar_arcos=False,
                                            conferir_reto=conferir_reto)
        return r, base, falas, estados

    def test_o_reto_gravado_nao_leva_o_utero_e_o_registro_diz(self):
        rede, colon, corpo, _ = pelve()
        r, mascaras, falas, estados = self.aplicar(rede, {"colon": colon})
        reto = mascaras["rectum"].cheia()
        self.assertLess(ml(reto & corpo), .12 * ml(corpo))
        self.assertTrue(any("à frente do intestino" in f for f in falas))
        self.assertIn("à frente do intestino", r["observacoes"]["rectum"])
        self.assertGreater(r["detalhes"]["jhu_rectum"]["a_frente_ml"], 5)
        self.assertEqual(estados[-1], ("jhu_rectum", "completed"))

    def test_no_protocolo_de_reto_o_contorno_fica_inteiro(self):
        rede, colon, _, _ = pelve()
        r, mascaras, falas, _ = self.aplicar(rede, {"colon": colon}, tumor=True)
        np.testing.assert_array_equal(mascaras["rectum"].cheia(), liso(rede))
        self.assertLess(ml(rede & ~mascaras["rectum"].cheia()), .03 * ml(rede))
        self.assertTrue(any("tumor" in f for f in falas))

    def test_no_protocolo_de_reto_sai_so_o_utero_confirmado(self):
        rede, colon, corpo, _ = pelve()
        r, mascaras, _, _ = self.aplicar(rede, {"colon": colon}, tumor=True, utero=engine.MascaraCompacta.de(corpo))
        np.testing.assert_array_equal(mascaras["rectum"].cheia(), liso(rede & ~corpo, utero=corpo))
        self.assertFalse((mascaras["rectum"].cheia() & corpo).any())
        self.assertIn("sobre o útero", r["observacoes"]["rectum"])

    def test_reto_fora_do_lugar_nao_e_entregue(self):
        rede, colon, _, _ = pelve(utero=False)
        r, mascaras, falas, estados = self.aplicar(rede, {"colon": np.roll(colon, 30, 2), "hip_left": rede.copy()})
        self.assertNotIn("rectum", mascaras)
        self.assertTrue(any("fora do lugar" in f for f in falas))
        self.assertEqual(estados[-1], ("jhu_rectum", "empty"))


class NaPelve(unittest.TestCase):
    def reto(self, rede, base, cortar, outra=None, **k):
        import SimpleITK as sitk
        import radai_pelve_exec as pelve_exec
        ref = sitk.GetImageFromArray(rede.astype(np.int16))
        ref.SetSpacing((1.5,) * 3)
        cb = np.full(rede.shape, 3, np.uint8) if outra is None else outra * np.uint8(3)
        with patch("radai_rectum_jhu.segmentar", return_value=(rede, {})), \
                patch.object(pelve_exec, "transpor", lambda m, *a, **k: m):
            return pelve_exec.reto_da_tc(ref, ref, base, cb, "", "cpu", lambda t: None, cortar, **k), cb == 3

    def test_o_mesorreto_parte_do_reto_ja_conferido(self):
        rede, colon, corpo, _ = pelve()
        limpo, _ = self.reto(rede, {"colon": colon}, True)
        self.assertLess(ml(limpo & corpo), .12 * ml(corpo))
        np.testing.assert_array_equal(self.reto(rede, {"colon": colon}, False)[0], liso(rede))

    def test_reto_fora_do_lugar_da_vez_ao_da_rede_ginecologica(self):
        rede, colon, _, _ = pelve(utero=False)
        novo, outra = self.reto(rede, {"colon": colon, "sacrum": rede}, True)
        np.testing.assert_array_equal(novo, outra)

    def test_a_rede_de_reserva_avisa_e_tambem_precisa_chegar_embaixo(self):
        import radai_pelve
        rede, colon, sacro, z = com_pe(45)
        for comeca, serve in ((50, True), (75, False)):
            with self.subTest(reserva_comeca_em=comeca):
                avisos = []
                novo, outra = self.reto(rede, {"colon": colon, "sacrum": sacro}, False, rede & (z >= comeca), aviso=avisos.append)
                np.testing.assert_array_equal(novo, outra if serve else np.zeros_like(outra))
                self.assertEqual(avisos, [radai_pelve.RETO_DE_RESERVA] if serve else [])

        rede, colon, sacro, _ = com_pe(60)
        novo, _ = self.reto(rede, {"colon": colon, "sacrum": sacro}, False, rede, aviso=self.fail)
        np.testing.assert_array_equal(novo, liso(rede, {"sacrum": sacro}))



class Liso(unittest.TestCase):
    """O reto entregue não leva o degrau da rede de um corte para o outro."""

    def setUp(self):
        self.rede, self.colon, _, self.reto = pelve(utero=False)
        z, y, x = (i * 1.5 for i in np.indices(self.rede.shape))

        serra = 3 * (-1.0) ** np.round(z / 3)
        self.serrado = (np.hypot(y - 75, x - 60) <= 13 + serra * (z < 40)) & (z >= 9) & (z <= 96)
        self.z, self.y, self.x = z, y, x
        self.grade = radai_geom.Grade((1.5,) * 3)

    @staticmethod
    def degraus(m):
        return int((m[1:] ^ m[:-1]).sum())

    def test_o_degrau_some_e_o_volume_fica(self):
        r = limite.liso(self.serrado, {}.get, self.grade)
        self.assertLess(self.degraus(r), .55 * self.degraus(self.serrado))
        self.assertLess(abs(ml(r) / ml(self.serrado) - 1), .02)

    def test_nao_cresce_para_dentro_do_vizinho_nem_do_osso(self):
        prostata, sacro = self.y <= 60, self.y >= 90
        r = limite.liso(self.serrado, {"prostate": prostata, "sacrum": sacro}.get, self.grade)
        for vizinho in (prostata, sacro):
            self.assertFalse((r & vizinho & ~self.serrado).any())

    def test_vazio_e_compacta(self):
        self.assertFalse(limite.liso(np.zeros((20, 20, 20), bool), {}.get, self.grade).any())
        compacta = engine.MascaraCompacta.de(self.serrado)
        self.assertTrue((limite.liso(compacta, {}.get, self.grade) == limite.liso(self.serrado, {}.get, self.grade)).all())

    def test_o_reto_do_alvo_e_o_da_entrega_saem_lisos(self):
        import radai_pelve_exec as pe
        import radai_rectum_jhu as jhu
        with patch.object(jhu, "segmentar", lambda *a, **k: (self.serrado, {})), patch.object(radai_geom.Grade, "de_sitk", lambda _ref: self.grade):
            r = pe.reto_conferido(None, {}, None, None, None, True, {})
        self.assertLess(self.degraus(r), .55 * self.degraus(self.serrado))


if __name__ == "__main__":
    unittest.main()
