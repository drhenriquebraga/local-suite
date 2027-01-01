"""Via óptica, cóclea, cristalino, hipófise e a ponta das glândulas no RTSTRUCT relido: redondos, na área certa e com as pontes."""
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pydicom
from scipy import ndimage as ndi
from skimage.draw import polygon

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "app"), str(Path(__file__).resolve().parent)]
import engine
import make_test_series as serie
import radai_geom
import radai_output as saida
import radai_rt
import radai_via_optica as via

PIXEL, CORTE = 1.17, 3.0
ESPACO = np.array([CORTE, PIXEL, PIXEL])
FORMA = (20, 128, 128)
FINO = 10
CANTO, LADO = 32, 64
NE, ND, Q, TE, TD = NOMES = ("optic_nerve_left", "optic_nerve_right", "optic_chiasm", "optic_tract_left", "optic_tract_right")
NO_ARQUIVO = dict(zip(NOMES, ("OpticNrv_L_ai", "OpticNrv_R_ai", "OpticChiasm_ai", "OpticTract_L_ai", "OpticTract_R_ai")))


def desenho(*linhas, em=(8, 60, 55)):
    """Máscara a partir de um corte escrito em letras."""
    m = np.zeros(FORMA, bool)
    a = np.array([[c == "#" for c in linha] for linha in linhas])
    m[em[0], em[1]:em[1] + a.shape[0], em[2]:em[2] + a.shape[1]] = a
    return m


def gravar(masks, **opcoes):
    """{nome no arquivo: {corte: [pontos em pixels]}} do RTSTRUCT relido, e o arquivo."""
    with tempfile.TemporaryDirectory() as pasta, patch.object(serie, "PIXEL_MM", PIXEL), patch.object(serie, "THICK_MM", CORTE):
        serie.escreve_serie(pasta, "PAC_MIUDAS", datetime(2026, 12, 1), FORMA[0])
        arquivo, _ = engine.build_rtstruct(pasta, masks, origem=dict.fromkeys(masks, "cads_558"), suavizar_mm=1.0, **opcoes)
        ds = pydicom.dcmread(str(arquivo))
    nome, lidos = {r.ROINumber: str(r.ROIName) for r in ds.StructureSetROISequence}, {}
    for r in ds.ROIContourSequence:
        for c in r.get("ContourSequence", []):
            p = np.array(c.ContourData, float).reshape(-1, 3)
            lidos.setdefault(nome[r.ReferencedROINumber], {}).setdefault(int(round(p[0, 2] / CORTE)), []).append(p[:, :2] / PIXEL + 64)
    return lidos, ds


def area(p):
    q = np.roll(p, -1, 0)
    return abs(float(np.dot(p[:, 0], q[:, 1]) - np.dot(q[:, 0], p[:, 1]))) / 2


def quina(p):
    d = np.roll(p, -1, 0) - p
    a = np.arctan2(d[:, 1], d[:, 0])
    return np.degrees(np.abs((np.roll(a, -1) - a + np.pi) % (2 * np.pi) - np.pi)).max()


def pintar(aneis):
    m = np.zeros((LADO * FINO, LADO * FINO), bool)
    for p in aneis:
        m[polygon((p[:, 1] + .5 - CANTO) * FINO, (p[:, 0] + .5 - CANTO) * FINO, m.shape)] = True
    return m


def pecas(lidos, nomes=NOMES):
    """Peças do conjunto relido. Só vale a ligação com mais de um pixel de largura, no corte e de um corte ao outro."""
    cortes = [np.logical_or.reduce([pintar(lidos.get(NO_ARQUIVO[n], {}).get(z, [])) for n in nomes]) for z in range(FORMA[0])]
    return ndi.label(np.stack([ndi.binary_erosion(c, iterations=FINO // 2) for c in cortes]))[1]


def via_optica(solta=False):
    """Quiasma em dois cortes, com um nervo e um trato de cada lado, que sobem um corte. Solta: um pixel só segura cada parte."""
    m, d = {n: np.zeros(FORMA, bool) for n in NOMES}, 3 if solta else 0
    m[Q][8:10, 60:68, 58:70] = True
    for i in range(16):
        x = 66 + d + i // 2
        m[NE][9, 59 - i, x:x + 4] = i < 8
        m[NE][10, 59 - i, x + d:x + d + 4] = i >= (7 if solta else 5)
    m[TE][9, 68:74, 66 + d:69 + d] = True
    m[TE][10, 73 if solta else 71:80, 66 + 2 * d - solta:69 + 2 * d - solta] = True
    m[ND], m[TD] = m[NE][:, :, ::-1].copy(), m[TE][:, :, ::-1].copy()
    return m


def nervo_na_grade_da_rede(canal=False):
    """Nervo de 3,6 mm, inclinado, e o quiasma onde ele chega, como a rede de 1,5 mm entrega: em degraus na TC. Com `canal`, um
    trecho é tão fino que os pixels dele só se tocam pela quina."""
    y, x = (np.round(k * PIXEL / 1.5) * 1.5 for k in np.indices(FORMA[1:]))
    u, v = np.array([-.8, .6]), np.array([.6, .8])
    p = np.stack((y - 73.5, x - 69), -1)
    ao_longo, ao_lado = p @ u, np.abs(p @ v)
    m = {n: np.zeros(FORMA, bool) for n in (Q, NE)}
    m[NE][8] = (ao_longo > 0) & (ao_longo < 30) & (ao_lado <= np.where(canal & (ao_longo > 12) & (ao_longo < 18), .6, 1.8))
    m[Q][8, 61:69, 52:62] = True
    m[NE] &= ~m[Q]
    return m


def voltas(p):
    """Quanto o anel gira, em voltas: 1 numa forma sem reentrância, mais a cada ondulação da borda."""
    p = np.vstack((p, p[:1])) * PIXEL
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    d = np.diff(np.stack([np.interp(np.arange(0, s[-1], .5), s, k) for k in p.T], 1), axis=0)
    a = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    return np.abs(np.diff(a)).sum() / (2 * np.pi)


class EstruturasMiudas(unittest.TestCase):
    def test_poucos_pixels_saem_redondos(self):
        formas = (("##", "##"), ("#.", "##"), ("###", "###"), (".#.", "###", ".#."), ("###",), (".##.", "####", "####", ".##."))
        masks = {n: np.zeros(FORMA, bool) for n in ("cochlea_left", "cochlea_right", "eye_lens_left", "pituitary")}
        for i, (nome, m) in enumerate(masks.items()):
            for z, f in enumerate(formas):
                m |= desenho(*f, em=(5 + z, 50 + 8 * i, 45 + 8 * i))
        lidos, ds = gravar(masks)
        self.assertEqual(len(lidos), 4, sorted(lidos))
        for (nome, cortes), m in zip(sorted(lidos.items()), (masks[k] for k in ("cochlea_left", "cochlea_right", "eye_lens_left", "pituitary"))):
            for z, f in enumerate(formas, 5):
                with self.subTest(nome, forma=f):
                    p, = cortes[z]
                    self.assertGreaterEqual(len(p), 12)
                    self.assertLess(quina(p), 40)
                    self.assertAlmostEqual(area(p) / m[z].sum(), 1, delta=.07)
                    y, x = np.nonzero(pintar([p]))
                    centro = np.argwhere(m[z]).mean(0) - CANTO
                    self.assertLess(np.hypot(y.mean() / FINO - .5 - centro[0], x.mean() / FINO - .5 - centro[1]), .25)
        for r in ds.StructureSetROISequence:
            self.assertEqual(r.ROIGenerationDescription, "cads_558 / contornos subpixel 1")
            self.assertTrue(radai_rt.usa_plano_da_imagem(r))

    def test_a_mesma_estrutura_de_outra_rede_tambem_sai_redonda(self):
        m = np.zeros(FORMA, bool)
        m[8:11, 60:62, 60:62] = True
        lidos, ds = gravar({"cochlea_left": m, "cochlea_left@558": m})
        self.assertEqual(len(lidos), 2, sorted(lidos))
        self.assertTrue(all(len(p) >= 12 and quina(p) < 40 for cortes in lidos.values() for (p,) in cortes.values()))
        self.assertTrue(all(map(radai_rt.usa_plano_da_imagem, ds.StructureSetROISequence)))

    def test_vizinhas_dividem_uma_borda_so(self):
        m = via_optica()
        lidos, _ = gravar(m)
        for z in (8, 9, 10):
            pintadas = {n: pintar(lidos[NO_ARQUIVO[n]][z]) for n in NOMES if m[n][z].any()}
            soma = np.sum(list(pintadas.values()), 0)
            self.assertLess((soma > 1).sum() / FINO ** 2, .3, "duas estruturas no mesmo lugar, corte %d" % z)
            for n in pintadas:
                self.assertAlmostEqual(pintadas[n].sum() / FINO ** 2 / m[n][z].sum(), 1, delta=.05)
            if Q in pintadas:
                for n in set(pintadas) - {Q}:
                    encosto = (ndi.binary_dilation(pintadas[n], np.ones((3, 3))) & pintadas[Q]).sum() / FINO
                    self.assertGreater(encosto, 2, "%s mal encosta no quiasma" % n)
        self.assertEqual(pecas(lidos), 1)

    def test_nervo_sai_como_tubo(self):
        disco = np.hypot(*np.indices((19, 19)) - 9) * PIXEL / FINO <= .95
        for canal in (False, True):
            m = nervo_na_grade_da_rede(canal)
            self.assertEqual(ndi.label(m[NE][8])[1] > 1, canal, "o caso não reproduz o trecho preso pela quina")
            lidos, _ = gravar(m)
            (p,), (q,) = lidos[NO_ARQUIVO[NE]][8], lidos[NO_ARQUIVO[Q]][8]
            nervo, quiasma = pintar([p]), pintar([q])
            with self.subTest(canal=canal):
                self.assertLess(voltas(p), 1.6, "a borda ondula")
                partes = ndi.label(ndi.binary_erosion(nervo, disco))[1]
                self.assertEqual(partes, 1, "o nervo tem menos de 2 mm em algum ponto")
                self.assertGreater((ndi.binary_dilation(nervo, np.ones((3, 3))) & quiasma).sum() / FINO, 2.5)
                self.assertAlmostEqual(area(q) / m[Q][8].sum(), 1, delta=.05)

    def test_nervo_dobrado_nao_perde_uma_perna(self):
        m = np.zeros(FORMA, bool)
        m[8, 50:70, 60:63] = m[8, 50:70, 68:71] = m[8, 67:70, 60:71] = True
        (p,), = gravar({NE: m})[0][NO_ARQUIVO[NE]].values()
        pixels = np.kron(m[8, CANTO:CANTO + LADO, CANTO:CANTO + LADO], np.ones((FINO, FINO), bool))
        self.assertGreater((pintar([p]) & pixels).sum() / pixels.sum(), .9)

    def test_ligacao_pela_quina_ganha_ponte_fora_do_quiasma(self):
        m = via_optica(solta=True)
        m["pituitary"] = desenho("####", "####", "####", em=(7, 62, 62))
        soltas = gravar(m)[0]
        self.assertGreater(pecas(soltas), 1, "o caso não reproduz a ligação que some")
        masks, linhas = {k: engine.MascaraCompacta.de(v) for k, v in m.items()}, []
        saida._soldar_via_optica(masks, ESPACO, linhas.append)
        self.assertEqual(linhas, ["via óptica: nervos, quiasma e tratos numa peça só"])
        self.assertEqual(pecas(gravar(masks)[0]), 1)
        novas = {k: np.asarray(v) for k, v in masks.items()}
        self.assertFalse((novas[Q] & ~m[Q]).any(), "o quiasma engordou")
        np.testing.assert_array_equal(novas["pituitary"], m["pituitary"])
        self.assertEqual(int(np.sum(list(novas.values()), 0).max()), 1)
        antes, depois = (sum(int(v[k].sum()) for k in NOMES) for v in (m, novas))
        self.assertLess(depois, 1.12 * antes)

    def test_o_que_ja_liga_nao_muda(self):
        masks = {k: engine.MascaraCompacta.de(v) for k, v in via_optica().items()}
        antes = dict(masks)
        saida._soldar_via_optica(masks, ESPACO)
        self.assertEqual({k: id(v) for k, v in masks.items()}, {k: id(v) for k, v in antes.items()})

    def test_longe_nao_liga_e_diz_qual(self):
        m = via_optica()
        m[ND][:, 48:] = False
        masks, linhas = {k: engine.MascaraCompacta.de(v) for k, v in m.items()}, []
        saida._soldar_via_optica(masks, ESPACO, linhas.append)
        self.assertEqual(linhas, ["via óptica: ainda há falha entre o nervo direito e o quiasma; confira o trajeto"])
        np.testing.assert_array_equal(np.asarray(masks[ND]), m[ND])

    def test_pedaco_solto_de_poucos_pixels_sai(self):
        m = via_optica()
        m[NE][12, 40, 80:82] = True
        partes, soltas = via.soldar(m, ESPACO, np.zeros(FORMA, bool))
        self.assertFalse(soltas)
        self.assertFalse(partes[NE][12].any())

    def test_coclea_de_um_corte_so_ganha_o_vizinho_em_que_o_osso_repete(self):
        sorte = np.random.default_rng(4)
        hu = sorte.normal(1100, 250, FORMA)
        hu[9] = hu[8] + sorte.normal(0, 120, FORMA[1:])
        m = desenho(".##.", "####", "####", ".##.")
        for espaco, cortes in ((ESPACO, [8, 9]), (np.array([5., PIXEL, PIXEL]), [8])):
            masks = {"cochlea_right": engine.MascaraCompacta.de(m)}
            saida._coclea_em_dois_cortes(masks, radai_geom.Grade(espaco, ("sup", "post", "esq")), hu)
            nova = np.asarray(masks["cochlea_right"])
            self.assertEqual(np.flatnonzero(nova.any((1, 2))).tolist(), cortes)
            np.testing.assert_array_equal(nova[8], m[8])
            if len(cortes) == 2:
                self.assertFalse((nova[9] & ~m[8]).any())
                self.assertEqual(nova[9].sum(), 6)
                duas, lidos = dict(masks), gravar(masks)[0]["Cochlea_R_ai"]
                self.assertEqual(sorted(lidos), [8, 9])
                self.assertTrue(all(len(p) >= 12 and quina(p) < 40 for (p,) in lidos.values()))
                saida._coclea_em_dois_cortes(masks, radai_geom.Grade(espaco, ("sup", "post", "esq")), hu)
                self.assertIs(masks["cochlea_right"], duas["cochlea_right"])

    def test_a_fonte_continua_no_arquivo(self):
        for fonte, fica in (("Local Suite / encefalo TC (Buti et al. 2025)", "encefalo TC (Buti et al. 2025)"),
                            ("Braga, regras anatomicas (nervos opticos, sela e cisterna)", "Braga, regras anatomicas"),
                            ("Local Suite / TotalSegmentator", "TotalSegmentator")):
            texto = radai_rt.procedencia_subpixel(fonte)
            self.assertEqual(texto, fica + " / contornos subpixel 1")
            self.assertLessEqual(len(texto), 64)

    def test_a_ponta_da_glandula_continua_no_arquivo(self):
        y, x = np.ogrid[:FORMA[1], :FORMA[2]]
        m = np.zeros(FORMA, bool)
        for i, raio in enumerate((1.6, 3.5, 6, 8, 8.5, 8, 6.5, 4, 2)):
            m[5 + i] = (y - 58 - i) ** 2 + (x - 56 - 1.5 * i) ** 2 / 1.7 <= raio ** 2
        for nome in ("parotid_gland_left", "submandibular_gland_right", "brain_brainstem"):
            cortes, = gravar({nome: m})[0].values()
            for z in np.flatnonzero(m.any((1, 2))):
                with self.subTest(nome, corte=z):
                    self.assertAlmostEqual(sum(map(area, cortes.get(z, []))), m[z].sum(), delta=max(1.5, .06 * m[z].sum()))

    def test_o_cru_continua_cru(self):
        m = {"cochlea_left": desenho("##", "##", em=(8, 60, 60)) | desenho("##", "##", em=(9, 60, 60)) | desenho("##", "##", em=(10, 60, 60))}
        lidos, ds = gravar(m, cru=True)
        self.assertFalse(radai_rt.usa_plano_da_imagem(ds.StructureSetROISequence[0]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
