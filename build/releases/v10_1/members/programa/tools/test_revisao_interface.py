"""Guardas do encerramento, do volume inteiro no Click AI e das frases da cena."""
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import numpy as np


class Encerramento(unittest.TestCase):
    def vigia(self, consulta):
        import radai_pulso as P

        class Pulso:
            tolerancia_s = 1.0
        return P, P.Vigilancia(Pulso(), lambda: None, lambda: False, em_curso=consulta)

    def test_falha_passageira_segura_e_falha_permanente_libera(self):
        def quebra():
            raise OSError("leitura")
        P, v = self.vigia(quebra)
        self.assertTrue(all(v._adiar(u"teste") for _ in range(P.FALHAS_DA_CONSULTA - 1)))
        self.assertFalse(v._adiar(u"teste"))

    def test_resposta_boa_zera_a_contagem(self):
        estado = {"falha": True}

        def consulta():
            if estado["falha"]:
                raise OSError("leitura")
            return u"uma serie esta rodando"
        P, v = self.vigia(consulta)
        for _ in range(P.FALHAS_DA_CONSULTA - 1):
            v._adiar(u"teste")
        estado["falha"] = False
        self.assertTrue(v._adiar(u"teste"))
        self.assertEqual(v.consultas_falhas, 0)


class ClickAI(unittest.TestCase):
    def test_volume_inteiro_interpola_como_o_decimal(self):
        import radai_nv_click as N
        r = np.random.default_rng(2)
        v = r.integers(-900, 900, (24, 40, 40)).astype(np.int16)
        ponto = np.array([[10, 20, 20]])
        for sp in ((3., 1., 1.), (1.5, .7, .7)):
            a = N.model_input(v, sp, np.eye(4), ponto)[0]
            b = N.model_input(v.astype(np.float32), sp, np.eye(4), ponto)[0]
            self.assertEqual(a.dtype, np.float32)
            np.testing.assert_allclose(a, b, atol=1e-3)


class Traducao(unittest.TestCase):
    def test_textos_da_cena_em_todos_os_idiomas(self):
        import radai_contour_edit_i18n as I
        import radai_contour_editor_ui as U
        for chave in ("recon3d", "update3d", "sceneChanged", "sceneOut"):
            self.assertRegex(U._JS, r"(?:\bt|\badd)\('%s'" % chave)
            self.assertTrue(all(t.get(chave) for t in I.TEXT.values()), chave)
        self.assertNotIn("nvToggle.textContent=", U._JS)


if __name__ == "__main__":
    unittest.main()
