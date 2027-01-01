"""Carótida e jugular: um tubo contínuo do arco à base do crânio, sem degrau na bifurcação e com a parede medida em mm, não em pixels."""
from pathlib import Path
import json
import re
import sys
import unittest
from itertools import count
from unittest.mock import patch

import numpy as np
import SimpleITK as sitk
from scipy import ndimage as ndi

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'app'), str(Path(__file__).resolve().parent)]
import engine as E
import radai_geom
import radai_vasos as V
from test_rtstruct_pixel_spacing import synthetic_rt

SP, FORMA = (2.5, 1.17, 1.17), (84, 96, 96)
BASE, BIFURCA, TOPO = 26.0, 118.0, 196.0
COMUM, INTERNA, JUGULAR = 'common_carotid_artery_left', 'internal_carotid_artery_left', 'internal_jugular_vein_left'
TRECHOS = (COMUM, 40, 105), (INTERNA, 135, 185), (JUGULAR, 60, 185)


def eixo_da_arteria(z):
    return 58 + 4 * np.sin(z / 28) + np.clip(z - BIFURCA, 0, None) * .06, 44 - (z - 30) * .05 - 5 * np.exp(-((z - 140) / 22) ** 2)


def raio(z):
    return np.interp(z, [BASE, BIFURCA - 12, BIFURCA - 3, BIFURCA + 12, TOPO], [3.2, 3.2, 3.9, 2.5, 2.4])


def ate_a_arteria(p):
    z, y, x = p
    cy, cx = eixo_da_arteria(z)
    return np.hypot(y - cy, x - cx) - raio(z)


def ate_a_veia(p):
    z, y, x = p
    cy, cx = eixo_da_arteria(z)
    a, b = 5.6 + 1.2 * np.sin(z / 30), 3.6 + .5 * np.cos(z / 22)
    q = np.hypot((y - cy + 1 - 3 * np.sin(z / 40)) / b, (x - cx + 11.5 + 1.5 * np.sin(z / 25)) / a)
    return (q - 1) * np.minimum(a, b)


def da_rede(distancia, grade, z0, z1, semente, ruido):
    """O vaso como a rede o vê na grade dela, com a parede irregular, devolvido à TC pelo vizinho mais próximo."""
    n = [int(np.ceil(f * s / r)) + 1 for f, s, r in zip(FORMA, SP, grade)]
    g = np.meshgrid(*(np.arange(k) * s for k, s in zip(n, grade)), indexing='ij', sparse=True)
    w = ndi.gaussian_filter(np.random.default_rng(semente).normal(size=n).astype(np.float32), [1.6 / s for s in grade])
    m = (distancia(g) + w * ruido / w.std() < 0) & (g[0] >= z0) & (g[0] <= z1)
    return m[np.ix_(*(np.clip(np.round(np.arange(f) * s / r).astype(int), 0, k - 1) for f, s, r, k in zip(FORMA, SP, grade, n)))]


def grade_da_tc(pes_primeiro=False, z0=-100.):
    """A grade como o app a lê da série: a mesma TC, com o corte zero embaixo ou em cima."""
    img = sitk.Image(4, 4, FORMA[0], sitk.sitkUInt8)
    img.SetSpacing(SP[::-1])
    img.SetDirection((-1, 0, 0, 0, 1, 0, 0, 0, -1) if pes_primeiro else (1, 0, 0, 0, 1, 0, 0, 0, 1))
    img.SetOrigin((0, 0, z0 + (FORMA[0] - 1) * SP[0] if pes_primeiro else z0))
    return radai_geom.Grade.de_sitk(img)


class Altura(unittest.TestCase):
    def test_a_grade_sabe_a_altura_do_corte_tambem_no_processo_da_montagem(self):
        import radai_pos_filho
        mapas = radai_pos_filho.Mapas('.')
        for pes in (False, True):
            g = mapas.ler(json.loads(json.dumps(mapas.preparar(grade_da_tc(pes)))))
            self.assertEqual([g.altura(k) for k in (0, 10)], [107.5, 82.5] if pes else [-100, -75])
            self.assertEqual((g.spacing, g.sentido[0]), (SP, 'inf' if pes else 'sup'))
        self.assertIsNone(mapas.ler(['grade', SP, ['sup', 'post', 'esq']]).altura(3), 'o pedido gravado antes não traz a altura')

    def test_a_altura_vai_por_extenso(self):
        self.assertEqual(V.onde([[9, 19], [30, 30]], grade_da_tc()), 'de z -78 a -52 mm (cortes 10 a 20) e em z -25 mm (corte 31)')
        self.assertEqual(V.onde([[9, 19]], radai_geom.Grade(SP)), 'cortes 10 a 20')


class Pescoco(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = np.meshgrid(*(np.arange(f) * s for f, s in zip(FORMA, SP)), indexing='ij', sparse=True)
        z, y, x = p
        arco = (np.hypot(z - 20, y - 60) <= 9) & (np.abs(x - 50) < 30)
        cls.tireoide = (np.hypot((y - 52) / 12, (x - 58) / 8) < 1) & (z > 60) & (z < 100) & (ate_a_arteria(p) > .6)
        musculo = np.broadcast_to(np.hypot((y - 40) / 8, (x - 24) / 18) < 1, FORMA)
        hu = np.full(FORMA, -95, np.float32)
        hu[musculo], hu[cls.tireoide], hu[arco] = 58, 90, 42
        hu[(ate_a_veia(p) < .4) | (ate_a_arteria(p) < .7)] = 42
        cls.hu = (ndi.gaussian_filter(hu, [.3, .5, .5]) + np.random.default_rng(1).normal(0, 11, FORMA)).astype(np.int16)
        cls.rede = {'aorta': arco, 'thyroid_gland': cls.tireoide,
                    COMUM: da_rede(ate_a_arteria, (1.5, 1.5, 1.5), BASE, BIFURCA - 3, 11, .45) & ~arco,
                    INTERNA: da_rede(ate_a_arteria, (1.0, .75, .75), BIFURCA + 3, TOPO, 21, .6),
                    'brachiocephalic_vein_left': da_rede(ate_a_veia, (1.5, 1.5, 1.5), BASE, 47, 41, .45) & ~arco}
        cls.rede[JUGULAR] = da_rede(ate_a_veia, (1.0, .75, .75), 50, TOPO, 31, .7) & ~cls.rede[COMUM] & ~cls.rede[INTERNA]
        cls.dist = ate_a_arteria(p)
        cls.fim, cls.meta = cls.preparar(cls.rede, cls.hu)

    @staticmethod
    def preparar(masks, hu, grade=None):
        return E.preparar_full({k: v.copy() for k, v in masks.items()}, grade or radai_geom.Grade(SP), volume_hu=hu, modalidade='CT')

    def arteria(self, d):
        return np.asarray(d[COMUM], bool) | np.asarray(d[INTERNA], bool)

    def diametros(self, m, z0, z1):
        """Diâmetro equivalente em cada corte entre z0 e z1 mm; zero onde o vaso falta."""
        k = np.arange(int(np.ceil(z0 / SP[0])), int(z1 / SP[0]) + 1)
        return k * SP[0], 2 * np.sqrt(np.asarray(m, bool)[k].sum((1, 2)) * SP[1] * SP[2] / np.pi)

    def test_comum_e_interna_sao_um_tubo_so(self):
        a = self.arteria(self.fim)
        z, d = self.diametros(a, 35, TOPO - 5)
        self.assertGreater(d.min(), 0, 'falta a artéria em algum corte')
        self.assertEqual(ndi.label(a, V.VIZ)[1], 1)
        salto = np.abs(np.diff(d - 2 * raio(z)))
        self.assertLess(salto.max(), 1.6, 'degrau de %.1f mm no diâmetro em z = %.0f mm' % (salto.max(), z[salto.argmax()]))

    def ganho(self, feito, k, z0, z1):
        """Quanto o diâmetro cresceu, em média, sobre o que a rede entregou."""
        return float(np.mean(self.diametros(feito[k], z0, z1)[1] - self.diametros(self.rede[k], z0, z1)[1]))

    def test_a_parede_nao_se_perde_no_pixel(self):

        for k, z0, z1 in TRECHOS:
            self.assertAlmostEqual(self.ganho(self.fim, k, z0, z1), 2 * 0.5, delta=0.45, msg=k)
            self.assertNotIn('Margem de convencao', self.meta['observacoes'].get(k, ''))
        um = V.do_pescoco(self.rede, SP, self.hu, 1.0)
        for k, z0, z1 in TRECHOS:
            self.assertAlmostEqual(self.ganho(um, k, z0, z1), 2 * 1.0, delta=0.45, msg=k)

    def test_arteria_e_veia_nao_se_sobrepoem_nem_entram_na_tireoide(self):
        a, v = self.arteria(self.fim), np.asarray(self.fim[JUGULAR], bool)
        self.assertFalse((a & v).any())
        self.assertFalse(((a | v) & self.tireoide & ~self.arteria(self.rede) & ~self.rede[JUGULAR]).any())
        self.assertFalse((np.asarray(self.fim[COMUM], bool) & np.asarray(self.fim[INTERNA], bool)).any())

    def test_a_parede_para_no_musculo(self):
        musculo = ndi.binary_dilation(self.rede[JUGULAR], iterations=4) & ~self.rede[JUGULAR]
        musculo[:, 50:] = False
        eixos = []
        V.na_serie(dict(self.rede, sternocleidomastoid_left=musculo), SP, self.hu, so=(JUGULAR,), eixos=eixos)
        tubo, parede = (dict(V.com_parede(eixos, FORMA, SP, mm))[JUGULAR] for mm in (0.0, 1.0))
        ganhou = parede & ~tubo
        self.assertTrue(ganhou.any())
        self.assertFalse((ganhou & musculo).any())

    def test_os_vizinhos_da_parede_sao_lidos_mesmo_sem_pedido(self):
        plano = E.plano_de_rotulos(['carotids'], {*self.rede, *V.ENCOSTAM, 'liver'})
        self.assertLessEqual(set(V.ENCOSTAM), plano)
        self.assertNotIn('liver', plano)

    def test_o_trecho_completado_aparece_na_observacao(self):
        self.assertIn('Vaso completado por codigo', self.meta['observacoes'][INTERNA] + self.meta['observacoes'][COMUM])
        self.assertIn('trecho completado por codigo', self.meta['observacoes']['carotids'])
        self.assertIn('trecho completado por codigo', self.meta['observacoes']['great_arteries'])

    def test_a_observacao_diz_em_que_altura_conferir(self):

        masks = {k: v.copy() for k, v in self.rede.items()}
        masks[COMUM][38:], masks[INTERNA][:56] = False, False
        for k, r in ((35, 2.6), (36, 2.0), (37, 1.4)):
            masks[COMUM][k] &= self.dist[k] < r - raio(k * SP[0])
        ditas = {}
        for pes in (False, True):
            v = (lambda a: a[::-1].copy()) if pes else (lambda a: a)
            obs = self.preparar({k: v(m) for k, m in masks.items()}, v(self.hu), grade_da_tc(pes))[1]['observacoes']
            for k in ('great_arteries', 'carotids'):
                ditas[k, pes] = [[int(n) for n in q] for q in re.findall(r'carotida esquerda, de z (-?\d+) a (-?\d+) mm \(cortes (\d+) a (\d+)\)', obs[k])]
        (z0, z1, k0, k1), = ditas['great_arteries', False]
        self.assertIn(k0, (35, 36, 37))
        self.assertIn(k1, (56, 57, 58))
        self.assertEqual((z0, z1), tuple(round(-100 + SP[0] * (k - 1)) for k in (k0, k1)))
        self.assertEqual(ditas['great_arteries', True], [[z0, z1, FORMA[0] + 1 - k1, FORMA[0] + 1 - k0]])
        self.assertEqual(ditas['carotids', False][0][0], z0)

    def test_a_ordem_dos_cortes_nao_muda_o_vaso(self):

        fim, _meta = self.preparar({k: v[::-1] for k, v in self.rede.items()}, self.hu[::-1].copy(), radai_geom.Grade(SP, ('inf', 'post', 'dir')))
        for k in (COMUM, INTERNA, JUGULAR):
            np.testing.assert_array_equal(np.asarray(fim[k], bool)[::-1], np.asarray(self.fim[k], bool), k)

    def cortes(self, m):
        k = np.flatnonzero(np.asarray(m).any((1, 2)))
        return k[0], k[-1], len(k)

    def test_sem_torax_os_nomes_nao_trocam_e_o_vaso_acaba_onde_a_rede_acabou(self):
        masks = {k: v.copy() for k, v in self.rede.items() if k not in ('aorta', 'brachiocephalic_vein_left')}
        for m in masks.values():
            m[:14] = False
        antes = {k: v.copy() for k, v in masks.items()}
        masks = V.do_pescoco(masks, SP, self.hu)
        self.assertFalse((masks[COMUM] & antes[INTERNA]).any() or (masks[INTERNA] & antes[COMUM]).any())
        self.assertEqual(self.cortes(masks[JUGULAR]), self.cortes(antes[JUGULAR]))
        self.assertEqual((self.cortes(masks[COMUM])[0], self.cortes(masks[INTERNA])[1]), (14, self.cortes(antes[INTERNA])[1]))

    def so_gordura_no_meio(self):
        masks, hu = {k: v.copy() for k, v in self.rede.items()}, self.hu.copy()
        masks[COMUM][44:], masks[INTERNA][:58] = False, False
        hu[44:58] = np.where(hu[44:58] > -40, -95, hu[44:58])
        return masks, hu

    def test_o_que_a_imagem_nao_sustenta_nao_e_inventado(self):
        masks, hu = self.so_gordura_no_meio()
        feito = V.do_pescoco(masks, SP, hu)
        self.assertFalse(self.arteria(feito)[45:57].any())
        self.assertTrue(feito[COMUM].any() and feito[INTERNA].any())

    def test_o_vaso_que_fica_sem_contorno_e_avisado(self):
        meta = self.preparar(*self.so_gordura_no_meio(), grade_da_tc())[1]
        for k in (COMUM, INTERNA, 'carotids', 'great_arteries'):
            self.assertRegex(meta['observacoes'][k], r'Falta contorno.* de z 10 a 42 mm \(cortes 45 a 58\)', k)
        self.assertNotIn('Falta contorno', meta['observacoes'].get(JUGULAR, ''))

        self.assertRegex(meta['observacoes']['great_veins'], r'Falta contorno: jugular interna direita, de z [^;]*\)\. Conferir')

        alto, baixo = np.zeros((2, *FORMA), bool)
        alto[50:70, 40:50, 40:50] = baixo[20:44, 40:50, 40:50] = True
        notas = V.nos_niveis({'III': (alto, (JUGULAR, COMUM, INTERNA)), 'IV': (baixo, (JUGULAR, COMUM, INTERNA))}, meta['faixas_dos_vasos'], grade_da_tc())
        self.assertEqual(list(notas), ['III'])
        self.assertIn('nao inclui a carotida esquerda, de z 25 a 42 mm (cortes 51 a 58)', notas['III'])

    def test_a_carotida_que_some_antes_do_cranio_e_avisada(self):

        vertebra = np.zeros(FORMA, bool)
        vertebra[70:78, 70:80, 60:70] = True
        masks = dict(self.rede, vertebrae_C1=vertebra)
        masks[INTERNA], masks[COMUM] = np.zeros(FORMA, bool), self.rede[COMUM] & (np.arange(FORMA[0]) < 40)[:, None, None]
        log = []
        V.na_serie(masks, SP, self.hu, log=log.append)
        self.assertIn(COMUM + ' sem contorno: cortes 41 a 71', ' '.join(log))
        self.assertNotIn(JUGULAR + ' sem contorno', ' '.join(log))

    def test_falha_longa_nao_deixa_buraco_nem_trecho_fino(self):

        masks = {k: v.copy() for k, v in self.rede.items()}
        masks[COMUM][38:], masks[INTERNA][:56] = False, False
        for k in range(56, 68):
            inteira = masks[INTERNA][k].copy()
            y, x = np.round(ndi.center_of_mass(inteira)).astype(int)
            masks[INTERNA][k] = False
            masks[INTERNA][k, y:y + 2, x:x + 2 * (k % 3 > 0)] = True
        feito = V.do_pescoco(masks, SP, self.hu)
        z, d = self.diametros(self.arteria(feito), 80, TOPO - 5)
        self.assertGreater(d.min(), 0, 'falta a artéria no corte %d' % (z[d.argmin()] / SP[0]))
        self.assertGreater((d / (2 * raio(z))).min(), 0.75, 'a artéria afina em z = %.0f mm' % z[(d / raio(z)).argmin()])

    def test_migalhas_e_falha_de_mais_de_80_mm_nao_encerram_a_carotida(self):

        masks, topo = {k: v[:72].copy() for k, v in self.rede.items()}, 72
        masks[COMUM][30:] = False
        for k in range(topo):
            y, x = np.round(ndi.center_of_mass(self.dist[k] < 0)).astype(int) if 65 <= k < 70 else (0, 0)
            masks[INTERNA][k] = False
            masks[INTERNA][k, y, x:x + 2] = 65 <= k < 70
        a = self.arteria(V.do_pescoco(masks, SP, self.hu[:topo]))
        d = 2 * np.sqrt(a[12:70].sum((1, 2)) * SP[1] * SP[2] / np.pi)
        self.assertGreater(d.min(), 0, 'falta a artéria no corte %d' % (12 + d.argmin()))
        self.assertGreater((d / (2 * raio(np.arange(12, 70) * SP[0]))).min(), 0.75)

    def test_a_comum_nao_afina_no_trecho_completado(self):

        masks = {k: v.copy() for k, v in self.rede.items()}
        masks[COMUM][30:44], masks[INTERNA][:60] = False, False
        z, d = self.diametros(self.arteria(V.do_pescoco(masks, SP, self.hu)), 75, 105)
        self.assertGreater((d / (2 * raio(z))).min(), 0.93, 'a comum afina em z = %.0f mm' % z[(d / raio(z)).argmin()])

    def test_a_interna_que_a_rede_viu_fina_sai_com_calibre_de_vaso(self):

        masks = {k: v.copy() for k, v in self.rede.items()}
        masks[INTERNA] = (self.dist < 1.3 - raio(np.arange(FORMA[0]) * SP[0])[:, None, None]) & self.rede[INTERNA].any((1, 2))[:, None, None]
        faixas = {}
        V.na_serie(masks, SP, self.hu, grade=grade_da_tc(), faixas=faixas)
        z, d = self.diametros(masks[INTERNA], 135, TOPO - 10)
        self.assertGreater((d / (2 * raio(z))).min(), 0.72, 'interna de %.1f mm' % d.min())
        self.assertGreaterEqual(faixas[INTERNA]['estimado'][-1][1], (TOPO - 10) // SP[0])

    def test_o_trecho_completado_sai_da_gordura(self):

        masks = {k: v.copy() for k, v in self.rede.items()}
        masks[COMUM][38:], masks[INTERNA][:56] = False, False
        for k in range(32, 38):
            y = np.arange(FORMA[1]) * SP[1]
            masks[COMUM][k] &= (y > eixo_da_arteria(k * SP[0])[0] + (k - 32) * .5)[:, None]
        a = self.arteria(V.do_pescoco(masks, SP, self.hu, 0.5))
        fora = [100 * (a[k] & (self.dist[k] > 1.2)).sum() / a[k].sum() for k in range(32, 44)]
        self.assertLess(max(fora), 12, fora)

    def test_o_trecho_completado_nao_passa_por_dentro_do_musculo(self):

        masks, hu, veia = {k: v.copy() for k, v in self.rede.items()}, self.hu.copy(), self.rede[JUGULAR]
        musculo = ndi.binary_dilation(veia, V.VIZ[:1], 11) & ~ndi.binary_dilation(veia, V.VIZ[:1], 1)
        musculo[:, :, 28:] = False
        masks[JUGULAR][28:44] = False
        hu[musculo & (hu < -40)] += 137
        hu[28:44][veia[28:44]] -= 26
        feito = V.do_pescoco(dict(masks, sternocleidomastoid_left=musculo), SP, hu)[JUGULAR]
        self.assertTrue(feito[28:44].any((1, 2)).all())
        self.assertLess((feito & musculo).sum() / feito[28:44].sum(), .15)

    def test_a_veia_e_refeita_mesmo_longe_da_origem(self):
        masks, hu = {k: v.copy() for k, v in self.rede.items()}, self.hu.copy()
        masks[JUGULAR][:26] = False
        hu[17:26] = np.where(hu[17:26] > -40, -95, hu[17:26])
        masks['brachiocephalic_vein_left'][17:] = False
        reg = []
        feito = V.do_pescoco(masks, SP, hu, 0.5, log=reg.append)
        self.assertGreater(self.ganho(feito, JUGULAR, 75, 185), 0.5, reg)
        self.assertFalse(feito[JUGULAR][17:26].any())

    def test_nao_falta_corte_entre_a_jugular_e_a_braquicefalica(self):
        veias = np.asarray(self.fim[JUGULAR], bool) | np.asarray(self.fim['brachiocephalic_vein_left'], bool)
        k = np.flatnonzero(veias.any((1, 2)))
        self.assertEqual(len(k), k[-1] - k[0] + 1, 'cortes sem veia')

    def test_a_maquina_ocupada_nao_deixa_vaso_sem_tratar(self):
        log = []
        with patch.object(V.time, 'time', side_effect=count(0, 1000)):
            V.na_serie(dict(self.rede), SP, self.hu, log=log.append, so=(COMUM, JUGULAR))
        self.assertIn(JUGULAR + ' num eixo só', ' '.join(log))

    def test_tratar_antes_dos_niveis_nao_mexe_nas_mascaras_da_serie(self):
        antes = {k: v.copy() for k, v in self.rede.items()}
        feito = V.do_pescoco(self.rede, SP, self.hu, 1.0)
        self.assertEqual(set(feito), {COMUM, INTERNA, JUGULAR})
        for k, v in antes.items():
            np.testing.assert_array_equal(v, self.rede[k])
        self.assertGreater(feito[COMUM].sum(), 1.2 * antes[COMUM].sum())


class Uniao(unittest.TestCase):
    """O contorno de GreatArteries_ai no corte em que dois vasos encostam."""
    def aneis_do_corte(self, a, b):
        nomes, cor = {COMUM: 'A', 'subclavian_artery_left': 'B', 'great_arteries': 'soma'}, dict.fromkeys(('A', 'B', 'soma'), [200, 0, 0])
        masks, numeros, rt = {k: np.stack([m] * 3) for k, m in zip(nomes, (a, b, a | b))}, {'A': 1, 'B': 2, 'soma': 3}, synthetic_rt([1.2, 1.2])
        for k, nome in nomes.items():
            E._trocar_mascara_terminal(rt.ds, rt.series_data, nome, numeros[nome], masks[k], cor[nome], None, (1.2, 1.2), medida_vascular={})
        E._finalizar_rois_terminais(rt.ds, rt.series_data, radai_geom.Grade((2.5, 1.2, 1.2)), masks, nomes, {}, {}, None, (1.2, 1.2),
                                    numeros, cor)
        meio = rt.series_data[1].SOPInstanceUID
        return [[{tuple(p) for p in np.reshape(c.ContourData, (-1, 3)).astype(float).round(3)} for c in rc.ContourSequence
                 if c.ContourImageSequence[0].ReferencedSOPInstanceUID == meio] for rc in rt.ds.ROIContourSequence]

    def setUp(self):
        y, x = np.mgrid[:30, :42]
        self.a = np.hypot(y - 14, x - 14) < 7.3
        self.b = (np.hypot(y - 15, x - 26) < 5.4) & ~self.a

    def test_o_contorno_segue_o_de_cada_vaso_e_nao_o_do_pixel(self):
        (a,), (b,), (soma,) = self.aneis_do_corte(self.a, self.b)
        for vaso in (a, b):
            self.assertGreater(len(vaso & soma) / len(vaso), .8)

    def test_o_pixel_cercado_pelos_dois_nao_vira_anel(self):
        self.b[14, 22] = False
        self.assertEqual(len(self.aneis_do_corte(self.a, self.b)[2]), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
