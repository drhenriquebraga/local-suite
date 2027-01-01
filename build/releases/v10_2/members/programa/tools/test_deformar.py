"""Puxar a estrutura em 3D: anda o que se pediu, acompanha nos vizinhos e não estraga o resto."""
import pathlib
import sys
import time
import unittest

import numpy as np
from scipy import ndimage as nd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app"))
import radai_deformar as D


def bola(forma, sp, centro, raio):
    z, y, x = np.indices(forma)
    c = np.asarray(centro, float)
    return ((z - c[0]) * sp[0]) ** 2 + ((y - c[1]) * sp[1]) ** 2 + ((x - c[2]) * sp[2]) ** 2 <= raio ** 2


def borda(linha, sp):
    """Onde a estrutura acaba na linha, em mm, do lado de maior índice."""
    return (np.flatnonzero(linha).max() + 0.5) * sp


def curva(rho):
    """A força a rho raios do centro, escrita à parte da do app."""
    return np.cos(np.pi / 2 * np.minimum(rho, 1)) ** 4


AXIAL = (1, 0, 0)


class Puxar(unittest.TestCase):
    def test_a_forca_se_concentra_no_centro(self):
        p = D.Puxao(bola((40, 90, 90), (2, 1, 1), (20, 45, 45), 20), (2, 1, 1), (20, 45, 65), AXIAL, 12, 9)
        rho = np.linspace(0, 1, 2001)
        w = p._peso(np.zeros(2001), rho ** 2)[0]
        np.testing.assert_allclose(w, curva(rho), atol=1e-12)
        self.assertTrue((np.diff(w) <= 0).all())
        self.assertAlmostEqual(float(np.interp(0.5, w[::-1], rho[::-1])), 1 / 3, delta=0.05)
        self.assertLess(w[rho >= 0.8].max(), 0.01)
        self.assertGreater(w[rho <= 0.05].min(), 0.98)

    def test_um_passo_nao_dobra_o_contorno(self):
        """Dois pontos em fila na direção do arrasto nunca trocam de ordem, e o passo guarda metade da folga entre eles."""
        p = D.Puxao(bola((40, 90, 90), (2, 1, 1), (20, 45, 45), 20), (2, 1, 1), (20, 45, 65), AXIAL, 12, 9)
        y = np.linspace(-12, 16, 4001)
        folga = np.diff(p._de_onde_veio(y, np.zeros(4001), 1, D.PASSO_DO_RAIO * p.raio)) / (y[1] - y[0])
        self.assertGreater(folga.min(), 0.5)
        self.assertLess(folga.max(), 2)

    def test_o_arrasto_de_volta_desfaz_o_de_ida(self):
        p = D.Puxao(bola((40, 90, 90), (2, 1, 1), (20, 45, 45), 20), (2, 1, 1), (20, 45, 65), AXIAL, 12, 9)
        gerador = np.random.default_rng(5)
        adiante, lado = gerador.uniform(-14, 40, 4000), gerador.uniform(0, 1, 4000)
        for total in (0.6, 1.9, 3.3, 11, 30):
            passos = max(1, int(np.ceil(total / (D.PASSO_DO_RAIO * p.raio))))
            antes = p._de_onde_veio(adiante, lado, passos, total / passos)
            np.testing.assert_allclose(total - p._de_onde_veio(total - antes, lado, passos, total / passos), adiante, atol=1e-3)

    def test_ponto_clicado_anda_o_que_o_ponteiro_andou(self):
        sp = (1.0, 0.5, 0.5)
        m = bola((60, 130, 130), sp, (30, 64, 64), 20)
        x0 = borda(m[30, 64], sp[2]) / sp[2] - 0.5
        for mm in (2, 5, 9, -5, -9):
            n = D.puxar(m, sp, (30, 64, x0), (30, 64, x0 + mm / sp[2]), AXIAL, 15, 15)
            self.assertAlmostEqual(borda(n[30, 64], sp[2]) - borda(m[30, 64], sp[2]), mm, delta=0.3)

    def test_fora_do_raio_nada_muda(self):
        sp = (2.0, 1.0, 1.0)
        m = bola((40, 90, 90), sp, (20, 45, 45), 25)
        c, alvo, raio, alcance = np.array((20, 45, 70)), np.array((20, 47, 77)), 12, 8
        n = D.puxar(m, sp, c, alvo, AXIAL, raio, alcance)
        z, y, x = np.indices(m.shape)
        perto = np.zeros(m.shape, bool)
        for t in np.linspace(0, 1, 40):
            p = c + (alvo - c) * t
            perto |= (((y - p[1]) * sp[1]) ** 2 + ((x - p[2]) * sp[2]) ** 2) / raio ** 2 + ((z - p[0]) * sp[0] / alcance) ** 2 < 1
        self.assertTrue((n != m).any())
        self.assertFalse(((n != m) & ~perto).any())

    def test_voltar_ao_comeco_devolve_igual(self):
        sp = (3.0, 0.9, 0.9)
        m = bola((20, 80, 80), sp, (10, 40, 40), 22)
        p = D.Puxao(m, sp, (10, 40, 64), AXIAL, 15, 12)
        fatia, longe = p.ate((10, 44, 75))
        self.assertFalse(np.array_equal(longe, m[fatia]))
        fatia, volta = p.ate((10, 40, 64))
        np.testing.assert_array_equal(volta, m[fatia])

    def test_corte_vizinho_segue_a_curva_em_milimetros(self):
        for passo in (1.0, 3.0, 5.0):
            sp = (passo, 0.5, 0.5)
            nz = int(60 / passo) | 1
            m = np.zeros((nz, 100, 120), bool)
            m[:, :, :60] = True
            k = nz // 2
            n = D.puxar(m, sp, (k, 50, 59.5), (k, 50, 59.5 + 12), AXIAL, 20, 15)
            for j in range(nz):
                d = abs(j - k) * passo
                previsto = 6 * curva(d / 15)
                andou = borda(n[j, 50], 0.5) - 30
                self.assertAlmostEqual(andou, previsto, delta=0.75, msg=f"corte de {passo} mm, a {d} mm")

    def test_alcance_zero_muda_so_o_corte(self):
        sp = (3.0, 1.0, 1.0)
        m = bola((21, 80, 80), sp, (10, 40, 40), 25)
        n = D.puxar(m, sp, (10, 40, 65), (10, 40, 71), AXIAL, 12, 0)
        self.assertEqual(set(np.flatnonzero((n != m).any((1, 2)))), {10})

    def test_puxa_no_coronal_e_no_sagital(self):
        sp = (2.0, 1.0, 1.0)
        m = bola((50, 100, 100), sp, (25, 50, 50), 24)
        for normal, eixo in (((0, 1, 0), 2), ((0, 0, 1), 1), ((0, 1, 0), 0)):
            c = np.array((25.0, 50.0, 50.0))
            c[eixo] += 24 / sp[eixo]
            alvo = c.copy()
            alvo[eixo] += 6 / sp[eixo]
            n = D.puxar(m, sp, c, alvo, normal, 14, 10)
            linha = [25, 50, 50]
            linha[eixo] = slice(None)
            andou = borda(n[tuple(linha)], sp[eixo]) - borda(m[tuple(linha)], sp[eixo])
            self.assertAlmostEqual(andou, 6, delta=sp[eixo] / 2 + 0.3)

    def test_serie_obliqua_puxa_no_plano_da_tela(self):
        sp = (1.0, 1.0, 1.0)
        m = bola((80, 90, 90), sp, (40, 45, 45), 22)
        normal = np.array((np.cos(0.4), np.sin(0.4), 0))
        no_plano = np.array((-np.sin(0.4), np.cos(0.4), 0))
        c = np.array((40.0, 45, 45)) + 22 * no_plano
        n = D.puxar(m, sp, c, c + 6 * no_plano, normal, 14, 10)
        self.assertTrue(n[tuple(np.round(c + 5 * no_plano).astype(int))])
        self.assertFalse(m[tuple(np.round(c + 5 * no_plano).astype(int))])
        self.assertGreater(n.sum(), m.sum())

    def test_sobra_fora_do_plano_nao_muda_nada(self):
        sp = (2.0, 1.0, 1.0)
        m = bola((40, 90, 90), sp, (20, 45, 45), 25)
        no_plano = D.puxar(m, sp, (20, 45, 70), (20, 47, 77), AXIAL, 12, 8)
        np.testing.assert_array_equal(D.puxar(m, sp, (20, 45, 70), (21.2, 47, 77), AXIAL, 12, 8), no_plano)

    def test_arrasto_longo_nao_dobra_nem_solta_ilha(self):
        sp = (2.0, 1.0, 1.0)
        m = bola((40, 140, 180), sp, (20, 70, 60), 28)
        for alvo in ((20, 70, 88 + 30), (20, 95, 88 + 20), (20, 70, 88 - 40), (20, 81, 88 + 11), (20, 60, 88 + 23)):
            n = D.puxar(m, sp, (20, 70, 88), alvo, AXIAL, 10, 10)

            self.assertEqual(nd.label(n, np.ones((3, 3, 3)))[1], 1, alvo)
            self.assertEqual(nd.label(~np.pad(n, 1))[1], 1, alvo)

    def test_estrutura_fina_nao_some(self):
        sp = (3.0, 1.0, 1.0)
        for largura in (1, 2, 3):
            m = np.zeros((12, 60, 60), bool)
            m[2:10, 30:30 + largura, 30:30 + largura] = True
            for dy, dx in ((0.5, 0.5), (1.3, 0.7), (3.4, 2.6), (6, 0)):
                n = D.puxar(m, sp, (6, 30, 30), (6, 30 + dy, 30 + dx), AXIAL, 12, 12)
                por_corte = n[2:10].sum((1, 2))
                self.assertTrue((por_corte > 0).all(), (largura, dy, dx, por_corte))
                self.assertLessEqual(abs(int(n.sum()) - int(m.sum())), 0.35 * m.sum() + 1, (largura, dy, dx))

    def test_nervo_atravessado_no_corte_continua_inteiro(self):
        sp = (1.0, 0.7, 0.7)
        m = np.zeros((15, 80, 80), bool)
        m[7, 38:41, 10:70] = True
        n = D.puxar(m, sp, (7, 39, 40), (7, 45, 40), AXIAL, 9, 3)
        self.assertEqual(nd.label(n, np.ones((3, 3, 3)))[1], 1)

    def test_furo_continua_furo(self):
        sp = (1.0, 1.0, 1.0)
        m = bola((50, 90, 90), sp, (25, 45, 45), 24) & ~bola((50, 90, 90), sp, (25, 45, 45), 12)
        n = D.puxar(m, sp, (25, 45, 69), (25, 45, 76), AXIAL, 18, 14)
        self.assertEqual(nd.label(~n[25])[1], 2)

    def test_longe_do_contorno_recusa(self):
        sp = (1.0, 1.0, 1.0)
        m = bola((60, 90, 90), sp, (30, 45, 45), 20)
        for c in ((30, 45, 45), (30, 45, 88)):
            with self.assertRaises(D.Longe):
                D.Puxao(m, sp, c, AXIAL, 10, 10)

    def test_medida_invalida_recusa(self):
        m = bola((30, 30, 30), (1, 1, 1), (15, 15, 15), 8)
        for ruim in (dict(raio_mm=0), dict(raio_mm=float("nan")), dict(raio_mm=500), dict(alcance_mm=-1), dict(normal=(0, 0, 0)), dict(centro=(float("inf"), 1, 1))):
            with self.assertRaises(ValueError):
                D.Puxao(**dict(dict(mascara=m, espacamento=(1, 1, 1), centro=(15, 15, 23), normal=AXIAL, raio_mm=6, alcance_mm=6), **ruim))
        with self.assertRaises(ValueError):
            D.Puxao(m, (1, 1, 1), (15, 15, 23), AXIAL, 6, 6).ate((15, 15, float("nan")))

    def test_encostada_na_borda_da_imagem_nao_abre_vao(self):
        m = np.zeros((20, 60, 60), bool)
        m[:, :, :30] = True
        n = D.puxar(m, (2, 1, 1), (10, 3, 29.5), (10, 3, 34.5), AXIAL, 12, 12)
        self.assertTrue(n[10, 0, :30].all())
        self.assertGreater(n[10, 3].sum(), 33)

    def test_a_de_entrada_nao_muda(self):
        m = bola((30, 60, 60), (1, 1, 1), (15, 30, 30), 14)
        copia = m.copy()
        D.puxar(m, (1, 1, 1), (15, 30, 44), (15, 30, 50), AXIAL, 10, 6)
        np.testing.assert_array_equal(m, copia)

    def test_volta_pela_conta_exata(self):
        """O ponto de origem, levado pelo arrasto, cai no voxel de onde se partiu."""
        p = D.Puxao(bola((40, 90, 90), (2, 1, 1), (20, 45, 45), 20), (2, 1, 1), (20, 45, 65), AXIAL, 12, 9)
        gerador = np.random.default_rng(4)
        adiante, lado = gerador.uniform(-14, 40, 4000), gerador.uniform(0, 1, 4000)
        for total in (0.4, 3.6, 11, 30):
            passos = max(1, int(np.ceil(total / (D.PASSO_DO_RAIO * p.raio))))
            tam = total / passos
            y = p._de_onde_veio(adiante, lado, passos, tam)
            for i in range(passos):
                antes = y
                for _ in range(40):
                    y = antes + tam * curva(np.sqrt(lado + (((antes + y) / 2 - (i + 0.5) * tam) / p.raio) ** 2))
            np.testing.assert_allclose(y, adiante, atol=1e-3)

    def test_confere_com_a_esfera_exata(self):
        """Arrastos sorteados, nos três planos e em grade oblíqua, contra a esfera deformada pela fórmula."""
        gerador = np.random.default_rng(11)
        for caso in range(14):
            sp = gerador.uniform(1.3, 3.0, 3)
            forma = np.ceil(np.array((84.0, 84, 84)) / sp).astype(int)
            meio = forma * sp / 2
            raio_da_bola = gerador.uniform(11, 22)
            grade = np.stack(np.meshgrid(*(np.arange(n) * s for n, s in zip(forma, sp)), indexing="ij"), -1)
            m = ((grade - meio) ** 2).sum(-1) <= raio_da_bola ** 2
            normal = np.eye(3)[caso % 3] if caso % 4 else gerador.normal(size=3)
            normal = normal / np.linalg.norm(normal)
            sai = np.cross(normal, gerador.normal(size=3))
            sai /= np.linalg.norm(sai)
            raio, alcance = gerador.uniform(6, 20), gerador.uniform(4, 20)
            c = meio + raio_da_bola * sai
            anda = np.cross(normal, gerador.normal(size=3))
            anda *= gerador.uniform(1, 1.2 * raio) / np.linalg.norm(anda)
            n = D.puxar(m, sp, c / sp, (c + anda) / sp, normal, raio, alcance)

            y = grade.reshape(-1, 3).copy()
            passos = max(1, int(np.ceil(np.linalg.norm(anda) / (D.PASSO_DO_RAIO * raio))))
            for i in reversed(range(passos)):
                alvo, centro, v = y, c + anda * i / passos, anda / passos
                for _ in range(40):
                    r = (y + alvo) / 2 - (centro + v / 2)
                    fora = r @ normal
                    rho = np.sqrt(np.maximum((r * r).sum(1) - fora ** 2, 0) / raio ** 2 + (fora / alcance) ** 2)
                    y = alvo - curva(rho)[:, None] * v
            folga = np.linalg.norm(y - meio, axis=1) - raio_da_bola
            errado = n.ravel() != (folga <= 0)
            self.assertLess(np.abs(folga[errado]).max(initial=0), 0.75 * np.linalg.norm(sp), (caso, sp))
            exato = int((folga <= 0).sum())
            self.assertLess(abs(int(n.sum()) - exato), 0.02 * exato + 5, (caso, sp))

    def test_tempo_de_um_quadro(self):
        sp = (2.0, 0.98, 0.98)
        m = np.zeros((200, 512, 512), bool)
        m[54:147, 162:351, 162:351] = bola((93, 189, 189), sp, (46, 94, 94), 90)
        p = D.Puxao(m, sp, (100, 256, 256 + 90 / 0.98), AXIAL, 20, 20)
        p.ate((100, 256, 256 + 95 / 0.98))

        gastos = []
        for i in range(5):
            t = time.process_time()
            p.ate((100, 256 + i, 256 + (92 + 2 * i) / 0.98))
            gastos.append(time.process_time() - t)
        self.assertLess(min(gastos), 0.4)


if __name__ == "__main__":
    unittest.main()
