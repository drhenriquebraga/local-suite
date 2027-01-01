"""Refinamento dos vasos: completa o que a rede partiu, não mexe no que está inteiro e não vaza para os vizinhos."""
from pathlib import Path
import sys
import unittest

import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import radai_vasos as V

SP = (2.0, 1.5, 1.5)
FORMA = (90, 70, 90)


def tubo(pontos, raio):
    """Tubo ao longo de uma linha em mm (z, y, x)."""
    linha = V.reamostrar(np.array(pontos, float), 0.5)
    m = np.zeros(FORMA, bool)
    m[tuple(np.clip(np.round(linha / SP).astype(int), 0, np.array(FORMA) - 1).T)] = True
    return ndi.distance_transform_edt(~m, sampling=SP) <= raio


class Fantoma(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.aorta = tubo([(178, 50, 67), (120, 50, 67)], 8)
        cls.direita = tubo([(122, 50, 65), (90, 52, 50), (50, 40, 38), (6, 30, 30)], 5) & ~cls.aorta
        cls.esquerda = tubo([(122, 50, 69), (90, 52, 84), (50, 40, 96), (6, 30, 104)], 5) & ~cls.aorta
        cls.veia = tubo([(178, 66, 58), (60, 58, 40), (6, 44, 32)], 5) & ~(cls.aorta | cls.direita | cls.esquerda)
        cls.hu = np.full(FORMA, -100, np.int16)
        cls.hu[cls.aorta | cls.direita | cls.esquerda | cls.veia] = 45
        cls.hu = (cls.hu + np.random.default_rng(3).normal(0, 12, FORMA)).astype(np.int16)

    def setUp(self):
        self.falha = slice(30, 42)
        partida = self.direita.copy()
        partida[self.falha] = False
        self.masks = {'aorta': self.aorta.copy(), 'iliac_artery_right': partida,
                      'iliac_artery_left': self.esquerda.copy(), 'iliac_vena_right': self.veia.copy()}
        self.linhas = []


class NaSerie(Fantoma):
    def rodar(self, **kw):
        return V.na_serie(self.masks, SP, self.hu, log=self.linhas.append, **kw)

    def test_vaso_partido_fica_continuo_e_com_nota(self):
        esquerda, veia = self.masks['iliac_artery_left'], self.masks['iliac_vena_right']
        notas = self.rodar()
        m = self.masks['iliac_artery_right']
        self.assertEqual(ndi.label(m, V.VIZ)[1], 1)
        self.assertTrue(m[self.falha].any((1, 2)).all())
        alvo = self.direita[self.falha]
        dice = 2 * (m[self.falha] & alvo).sum() / (m[self.falha].sum() + alvo.sum())
        self.assertGreater(dice, .75)
        self.assertEqual(list(notas), ['iliac_artery_right'])
        self.assertIn('conferir', notas['iliac_artery_right'])

        self.assertIs(self.masks['iliac_artery_left'], esquerda)
        self.assertIs(self.masks['iliac_vena_right'], veia)
        self.assertFalse((m & (self.aorta | self.esquerda | self.veia)).any())

    def test_nao_entra_em_gordura(self):
        self.rodar()
        m = self.masks['iliac_artery_right']
        self.assertLess((m & (ndi.gaussian_filter(self.hu.astype(np.float32), 1) < -60)).sum() / m.sum(), .03)

    def test_pedaco_longe_nao_e_ligado_por_atalho(self):
        """Fragmento separado do vaso por gordura, sem nada que pareça vaso no caminho, não vira ramo."""
        solto = np.zeros(FORMA, bool)
        solto[20:26, 60:64, 70:74] = True
        self.masks['iliac_artery_right'] = self.direita | solto
        self.rodar()
        self.assertFalse(self.masks['iliac_artery_right'][:, 56:, 66:].any())

    def test_calibre_irregular_e_estabilizado(self):
        z = np.arange(FORMA[0])[:, None, None]
        grosso, fino = ndi.binary_dilation(self.direita, iterations=1) & ~self.aorta & ~self.veia, ndi.binary_erosion(self.direita)
        self.masks['iliac_artery_right'] = np.where((z // 4) % 2 == 0, grosso, fino)
        antes = V.oscilacao(self.masks['iliac_artery_right'], SP)[1]
        self.assertGreater(antes, V.OSCILA_MAX)
        self.rodar()
        self.assertLess(V.oscilacao(self.masks['iliac_artery_right'], SP)[1], .6 * antes)

    def test_prazo_esgotado_mantem_a_rede(self):
        antes = self.masks['iliac_artery_right']
        self.assertEqual(self.rodar(prazo_s=-1), {})
        self.assertIs(self.masks['iliac_artery_right'], antes)
        self.assertIn('prazo', self.linhas[0])

    def test_fragmento_sem_linha_central_fica_como_veio(self):
        """Pedaço pequeno demais para ter linha central não interrompe a série."""
        solto = np.zeros(FORMA, bool)
        solto[80:83, 5:8, 5:8] = True
        self.masks['iliac_artery_right'] = solto.copy()
        self.assertNotIn('iliac_artery_right', self.rodar())
        self.assertTrue(np.array_equal(self.masks['iliac_artery_right'], solto))

    def test_corte_grosso_nao_afina_o_vaso(self):
        """Em TC de 5 mm o vaso inteiro volta como entrou, e o partido chega ao volume certo."""
        for sp, raio in (((5, .7, .7), 3.0), ((5, .7, .7), 3.5), ((5, .98, .98), 3.5), ((3, .49, .49), 3.0)):
            sp = np.array(sp, float)
            forma = tuple(int(a / b) for a, b in zip((200, 100, 100), sp))
            z = np.arange(forma[0]) * sp[0]
            t = np.clip((170 - z) / 150, 0, 1)[:, None, None]
            y, x = np.ogrid[:forma[1], :forma[2]]
            perto = np.hypot(y * sp[1] - 45 - 20 * t, x * sp[2] - 50 + 15 * t - 6 * np.sin(3 * t))
            alto = z[:, None, None]
            origem = (perto <= 9) & (alto >= 170)
            certo = (perto <= raio) & (alto >= 20) & (alto < 170)
            hu = np.where(certo | origem, 45, -90) + np.random.default_rng(0).normal(0, 8, forma)
            partido = certo & ~((alto > 80) & (alto < 95))
            for entra, folga in ((certo, 0), (partido, .06)):
                with self.subTest(espacamento=tuple(sp), raio=raio, partido=entra is partido):
                    masks = {'aorta': origem, 'iliac_artery_right': entra.copy()}
                    V.na_serie(masks, sp, hu.astype(np.float32))
                    self.assertLessEqual(abs(masks['iliac_artery_right'].sum() / certo.sum() - 1), folga)

    def test_sem_vasos_nao_faz_nada(self):
        self.masks = {'liver': self.aorta}
        self.assertEqual((self.rodar(), self.linhas), ({}, []))


class NoMotor(Fantoma):
    def preparar(self, modalidade='CT'):
        import engine
        import radai_geom
        return engine.preparar_full(dict(self.masks), radai_geom.Grade(SP), log=self.linhas.append,
                                    volume_hu=self.hu, modalidade=modalidade)

    def test_o_motor_completa_antes_da_margem_e_avisa_no_composto(self):
        import engine
        ordem = [e for e, _v in engine.ORDEM_DO_FULL]
        self.assertLess(ordem.index('refino'), ordem.index('vasos'))
        self.assertLess(ordem.index('vasos'), ordem.index('margens'))
        self.assertLess(ordem.index('margens'), ordem.index('compostos'))
        fora, meta = self.preparar()
        m = np.asarray(fora['iliac_artery_right'], bool)
        self.assertTrue(m[self.falha].any((1, 2)).all())
        self.assertIn('completado por codigo', meta['observacoes']['iliac_artery_right'])
        self.assertIn('1 vaso(s) do composto com trecho completado', meta['observacoes']['great_arteries'])
        self.assertNotIn('completado', meta['observacoes'].get('great_veins', ''))
        self.assertTrue(np.asarray(fora['great_arteries'], bool)[self.falha][m[self.falha]].all())

    def test_ressonancia_fica_como_veio(self):
        fora, meta = self.preparar('MR')
        self.assertFalse(np.asarray(fora['iliac_artery_right'], bool)[33:39].any())
        self.assertNotIn('vasos_completados', meta)


class PortaEEsplenica(unittest.TestCase):
    """Veia deitada atrás do pâncreas, com a mesma densidade dele, partida em duas pela rede."""

    def setUp(self):
        sp = self.sp = (2.0, 1.5, 1.5)
        forma = (36, 70, 130)
        z, y, x = np.mgrid[:36, :70, :130].astype(np.float32)
        self.eixo = lambda i: (36.0 + 6 * np.sin(i / 20.0), 50.0 + 0.12 * i)
        cz, cy = self.eixo(x * sp[2])
        d = np.sqrt((z * sp[0] - cz) ** 2 + (y * sp[1] - cy) ** 2)
        self.inteira = (d <= 4.0) & (x > 12) & (x < 116)
        self.falha = (x >= 55) & (x < 72)
        pancreas = (np.sqrt((z * sp[0] - cz) ** 2 + ((y * sp[1] - cy + 11) / 1.4) ** 2) <= 9) & (x > 20) & (x < 105)
        self.aorta = (np.hypot(y * sp[1] - 78, x * sp[2] - 95) <= 9)
        self.hu = np.where(self.inteira | pancreas, 42.0, np.where(self.aorta, 45.0, -95.0)).astype(np.float32)
        self.rede = self.inteira & ~self.falha

        self.pancreas = (pancreas & ~self.rede) | (self.inteira & self.falha)
        self.masks = {'portal_vein_and_splenic_vein': self.rede.copy(), 'pancreas': self.pancreas.copy(), 'aorta': self.aorta}
        self.linhas = []

    def rodar(self):
        import radai_vasos
        return radai_vasos.na_serie(self.masks, self.sp, self.hu, log=self.linhas.append)

    @staticmethod
    def pecas(m):
        from scipy import ndimage
        return ndimage.label(m, np.ones((3, 3, 3)))[1]

    def test_a_falha_e_preenchida_e_o_resto_fica_igual(self):
        self.assertEqual(self.pecas(self.rede), 2)
        notas = self.rodar()
        m = np.asarray(self.masks['portal_vein_and_splenic_vein'], bool)
        self.assertEqual(self.pecas(m), 1)
        self.assertTrue(m[self.rede].all())
        falta = self.inteira & self.falha
        self.assertGreater((m & falta).sum(), 0.55 * falta.sum())
        z, y, x = np.argwhere(m & ~self.rede).T * np.array(self.sp)[:, None]
        cz, cy = self.eixo(x)
        self.assertLess(np.percentile(np.hypot(z - cz, y - cy), 95), 6.5)
        self.assertTrue(m[:, :, 55:72].any((0, 1)).all())
        self.assertIn('completado por codigo', notas['portal_vein_and_splenic_vein'])
        self.assertTrue(any('1 falha(s) ligada(s)' in t for t in self.linhas), self.linhas)

    def test_o_pancreas_devolve_o_que_e_da_veia(self):
        self.rodar()
        m, p = (np.asarray(self.masks[k], bool) for k in ('portal_vein_and_splenic_vein', 'pancreas'))
        self.assertFalse((m & p).any())
        self.assertEqual((self.pancreas & ~p).sum(), (self.pancreas & m).sum())

    def test_veia_inteira_nao_muda(self):
        self.masks['portal_vein_and_splenic_vein'] = self.inteira.copy()
        self.assertEqual(self.rodar(), {})
        np.testing.assert_array_equal(self.masks['portal_vein_and_splenic_vein'], self.inteira)

    def test_vao_grande_demais_nao_e_inventado(self):
        import radai_vasos
        x = np.arange(130)
        longe = self.inteira & ((x < 30) | (x > 85))
        self.masks['portal_vein_and_splenic_vein'] = longe.copy()
        self.assertGreater(56 * 1.5, radai_vasos.PORTA_MAX_MM)
        self.rodar()
        np.testing.assert_array_equal(self.masks['portal_vein_and_splenic_vein'], longe)

    def test_nao_entra_no_orgao_vizinho(self):
        self.masks['aorta'] = self.aorta | (self.inteira & (np.arange(130) >= 60) & (np.arange(130) < 64))
        self.rodar()
        self.assertFalse((np.asarray(self.masks['portal_vein_and_splenic_vein'], bool) & np.asarray(self.masks['aorta'], bool)).any())

    def test_o_motor_completa_a_porta(self):
        import engine
        import radai_geom
        fora, meta = engine.preparar_full(dict(self.masks), radai_geom.Grade(self.sp), log=self.linhas.append, volume_hu=self.hu, modalidade='CT')
        self.assertTrue(np.asarray(fora['portal_vein_and_splenic_vein'], bool)[:, :, 55:72].any((0, 1)).all())
        self.assertIn('completado por codigo', meta['observacoes']['portal_vein_and_splenic_vein'])


class OQueConsulta(unittest.TestCase):
    """Pedido só o vaso, o que o refinamento lê dele chega junto, sem trazer o que não tem a ver."""

    @staticmethod
    def plano(pedido, disponiveis):
        import engine
        return engine.plano_de_rotulos(pedido, disponiveis)

    def test_a_iliaca_traz_origem_companheira_psoas_e_paredes(self):
        tudo = {*V.BARREIRAS, *V.CEDEM, *dict(V.VASOS_DA_SERIE), "liver", "stomach"}
        plano = self.plano(["iliac_artery_left"], tudo)
        self.assertLessEqual({"aorta", "iliac_vena_left", "iliopsoas_left", "iliopsoas_right", "sacrum", "urinary_bladder"}, plano)
        self.assertFalse({"heart", "liver", "stomach", "thyroid_gland"} & plano, plano)

    def test_o_pescoco_traz_traqueia_e_nao_o_psoas(self):
        tudo = {*V.BARREIRAS, *V.CEDEM, *dict(V.VASOS_DA_SERIE)}
        plano = self.plano(["carotids"], tudo)
        self.assertLessEqual({"aorta", "brachiocephalic_trunk", "trachea", "esophagus"}, plano)
        self.assertFalse({"iliopsoas_left", "hip_left"} & plano, plano)

    def test_a_veia_pedida_sozinha_traz_a_arteria_ao_lado(self):
        plano = self.plano(["iliac_vena_left"], {*V.BARREIRAS, *V.CEDEM, *dict(V.VASOS_DA_SERIE), "liver"})
        self.assertLessEqual({"iliac_artery_left", "iliac_artery_right", "iliac_vena_right", "inferior_vena_cava", "aorta"}, plano)
        self.assertFalse({"liver", "common_carotid_artery_left"} & plano, plano)

    def test_orgao_que_nao_e_vaso_nao_muda(self):
        self.assertEqual(V.consulta("liver"), ())
        self.assertEqual(self.plano(["liver"], {"liver", *V.BARREIRAS, *V.CEDEM}), {"liver"})


class Espremido(unittest.TestCase):
    """Sem contraste o psoas tem a densidade da artéria. A rede dá ao músculo parte do vaso, que afina e quase some."""
    MM = (1.5, 1.5, 1.5)

    @classmethod
    def setUpClass(cls):
        z, y, x = (g * 1.5 for g in np.ogrid[:88, :56, :60])
        disco = lambda cy, cx, r: np.broadcast_to(np.hypot(y - cy, x - cx) <= r, (88, 56, 60)).copy()
        cls.arteria, cls.veia, cls.musculo = disco(42, 34, 5), disco(54, 30, 6), disco(42, 57, 17)
        cls.arteria[:6] = cls.veia[:6] = False
        cls.aorta = disco(42, 34, 5)
        cls.aorta[:82] = False
        cls.arteria[82:] = False
        cls.hu = np.full(cls.arteria.shape, -95.0)
        cls.hu[cls.arteria | cls.veia | cls.musculo | cls.aorta] = 45
        cls.hu = (ndi.gaussian_filter(cls.hu, .5) + np.random.default_rng(5).normal(0, 9, cls.hu.shape)).astype(np.int16)
        cls.trecho = slice(28, 62)

    def setUp(self):
        self.masks = {'aorta': self.aorta.copy(), 'iliac_artery_left': self.arteria.copy(), 'iliac_vena_left': self.veia.copy(),
                      'iliopsoas_left': self.musculo.copy()}

    def tomar(self, de_onde, quem):
        """A rede dá a `quem` o que há da artéria além de `de_onde` mm, no trecho."""
        tomado = np.zeros_like(self.arteria)
        eixo, limite = de_onde
        corte = [slice(None)] * 3
        corte[0], corte[eixo] = self.trecho, slice(int(limite / 1.5), None)
        tomado[tuple(corte)] = self.arteria[tuple(corte)]
        self.masks['iliac_artery_left'] &= ~tomado
        self.masks[quem] |= tomado
        return tomado

    def area(self, nome):
        return self.masks[nome][self.trecho].sum((1, 2)) * 1.5 ** 2

    def test_o_musculo_devolve_o_vaso(self):
        self.tomar((2, 33.5), 'iliopsoas_left')
        self.assertLess(self.area('iliac_artery_left').max(), 45)
        notas = V.na_serie(self.masks, self.MM, self.hu)
        a, certa = self.masks['iliac_artery_left'], self.arteria
        self.assertGreater(self.area('iliac_artery_left').min(), 55)
        self.assertGreater(2 * (a & certa).sum() / (a.sum() + certa.sum()), .9)
        self.assertFalse((a & self.masks['iliopsoas_left']).any())

        self.assertLess((self.musculo & ~self.masks['iliopsoas_left']).sum(), .02 * self.musculo.sum())
        self.assertIn('iliac_artery_left', notas)

    def test_a_veia_devolve_o_pedaco_da_arteria(self):
        self.tomar((1, 41.5), 'iliac_vena_left')
        V.na_serie(self.masks, self.MM, self.hu)
        a = self.masks['iliac_artery_left']
        self.assertGreater(self.area('iliac_artery_left').min(), 55)
        self.assertGreater(2 * (a & self.arteria).sum() / (a.sum() + self.arteria.sum()), .88)
        self.assertGreater((self.masks['iliac_vena_left'] & self.veia).sum(), .95 * self.veia.sum())

    def test_vaso_inteiro_encostado_no_musculo_nao_muda(self):
        antes = dict(self.masks)
        self.assertEqual(V.na_serie(self.masks, self.MM, self.hu), {})
        self.assertTrue(all(self.masks[k] is antes[k] for k in antes))

    def test_vaso_fino_longe_do_musculo_nao_e_espremido(self):
        """Veia achatada pela anatomia não vira tubo redondo: sem músculo encostado, afinar é normal."""
        self.masks['iliopsoas_left'] = np.roll(self.musculo, 12, axis=2) & ~self.arteria
        fina = self.arteria.copy()
        fina[self.trecho] &= (np.ogrid[:88, :56, :60][2] * 1.5 < 33.5)[0]
        self.assertNotEqual(V.motivo(fina, self.aorta, self.MM, self.masks['iliopsoas_left']), 'espremido')


if __name__ == '__main__':
    unittest.main()
