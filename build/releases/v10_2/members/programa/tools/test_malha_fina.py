"""3D feito dos contornos do RTSTRUCT: vaso fino, metástase pequena e faixa fina de drenagem saem inteiros; o resto continua alisado."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
import radai_contour_scene as cena
import radai_recon3d as R

VOLTA = np.linspace(0, 2 * np.pi, 40, endpoint=False)


def disco(x, y, z, raio):
    return np.column_stack([x + raio * np.cos(VOLTA), y + raio * np.sin(VOLTA), np.full(40, float(z))])


def tubo(raio, cortes=40):
    """Vaso inclinado que atravessa cortes de 1 mm."""
    return [disco(50 + .5 * z, 50, z, raio) for z in range(10, 10 + cortes)]


def esfera(raio):
    return [disco(50, 50, z, (raio ** 2 - (z - 30) ** 2) ** .5) for z in range(31 - int(raio), 30 + int(raio))]


def volume(lps, faces):
    t = np.asarray(lps)[faces]
    return abs(float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum())) / 6


def faixa(espessura=2.6, raio=90.):
    """Faixa rente a uma parede curva, em cortes de 1,5 mm, que recua de um corte para o outro."""
    fora = []
    for n in range(30):
        a = np.linspace(.2 + .012 * n, 1.1, 50)
        r = raio - .9 * n
        arco = lambda x, b: np.column_stack([x * np.cos(b), x * np.sin(b)])
        fora.append(np.column_stack([np.vstack([arco(r, a), arco(r + espessura, a[::-1])]), np.full(100, 15 + 1.5 * n)]))
    return fora


def pecas(lps, faces):
    """(número de peças soltas, número de buracos) da superfície."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    f = np.asarray(faces)
    arestas = np.sort(np.vstack([f[:, :2], f[:, 1:], f[:, ::2]]), 1)
    usados = np.unique(f)
    n = connected_components(coo_matrix((np.ones(len(arestas)), arestas.T), shape=(len(lps),) * 2), directed=False)[1]
    soltas = len(np.unique(n[usados]))
    euler = len(usados) - len(np.unique(arestas, axis=0)) + len(f)
    return soltas, soltas - euler // 2


class MalhaFina(unittest.TestCase):
    def pela_serie(self, nome, contornos):
        conjunto = {"contornos": {nome: contornos}, "grade_z": np.arange(60.), "plano": None}
        return volume(*R.malha_do_conjunto(conjunto, nome)[:2])

    def pelo_editor(self, nome, contornos):
        from pydicom.dataset import Dataset
        sequencia = []
        for p in contornos:
            c, imagem = Dataset(), Dataset()
            imagem.ReferencedSOPInstanceUID = "1.%d" % round(p[0, 2])
            c.ContourGeometricType, c.ContourImageSequence, c.ContourData = "CLOSED_PLANAR", [imagem], [round(float(v), 4) for v in p.ravel()]
            sequencia.append(c)
        roi = Dataset()
        roi.ContourSequence = sequencia
        geo = dict(headers=[SimpleNamespace(SOPInstanceUID="1.%d" % z) for z in range(60)], spacing=(1., 1., 1.),
                   volume=np.zeros((60, 100, 100), np.int8), origin=np.zeros(3), direction=np.eye(3))
        sessao = SimpleNamespace(dirty=set(), geo=geo, _memory=lambda n: None,
                                 original={"Manufacturer": "Local Suite", "ManufacturerModelName": "RadAI motor"})
        return volume(*cena._original_surface(sessao, 1, {"name": nome, "contours": roi}, 80000))

    def test_vaso_fino_e_metastase_pequena_mantem_o_volume(self):
        for nome, contornos, certo in (("BrainVessels_ai", tubo(1.4), np.pi * 1.4 ** 2 * 40), ("Metastasis_ai", esfera(3.), 4 / 3 * np.pi * 27)):
            for caminho in (self.pela_serie, self.pelo_editor):
                with self.subTest(nome=nome, caminho=caminho.__name__):
                    self.assertAlmostEqual(caminho(nome, contornos) / certo, 1, delta=.15)

    def test_faixa_fina_de_drenagem_nao_fura_nem_solta_lasca(self):
        contornos = faixa()
        certo = sum(abs(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - p[:, 1] * np.roll(p[:, 0], -1))) / 2 * 1.5 for p in contornos)
        for nome in ("LN_Ax_L2_R_ai", "LN_IliacExt_L_ai"):
            malha = R.malha_do_conjunto({"contornos": {nome: contornos}, "grade_z": np.arange(60) * 1.5, "plano": None}, nome)[:2]
            self.assertEqual(pecas(*malha), (1, 0), nome)
            self.assertAlmostEqual(volume(*malha) / certo, 1, delta=.15)
        padrao = R.malha_da_estrutura(contornos, np.arange(60) * 1.5)[:2]
        self.assertNotEqual(pecas(*padrao), (1, 0), "a malha padrão deveria furar: o teste não discrimina")

    def test_o_resto_continua_como_era(self):
        for nome, contornos in (("Aorta_ai", tubo(9.)), ("SpinalCord_ai", tubo(3.))):
            self.assertEqual(R.opcoes_da_malha(nome, contornos), {})


if __name__ == "__main__":
    unittest.main()
