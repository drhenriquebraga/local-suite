"""As primitivas rápidas da pelve devolvem exatamente o que o SciPy devolve."""
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import numpy as np
from scipy import ndimage as nd
import radai_pelve_compor as M


class Morfologia(unittest.TestCase):
    def setUp(self):
        self.r = np.random.default_rng(7)

    def mascaras(self, n=60):
        for i in range(n):
            forma = tuple(self.r.integers(6, 34, 3))
            a = self.r.random(forma) > self.r.choice([.5, .9, .97, .999])
            if i % 5 == 0:
                a[:] = i % 10 == 0
            yield a

    def test_rotulos_na_mesma_ordem(self):
        for a in self.mascaras():
            for b, v in ((a, None), (a, M.NB), (a[3], None), (a[3], M.PL)):
                l, n = M.rotular(b, v)
                esperado, m = nd.label(b, v)
                self.assertEqual(n, m)
                np.testing.assert_array_equal(l, esperado)

    def test_dilatar_e_erodir(self):
        for a in self.mascaras():
            for v, plano in ((None, None), (M.NB, M.PL)):
                k = int(self.r.integers(1, 5))
                np.testing.assert_array_equal(M.dilatar(a, v, iterations=k), nd.binary_dilation(a, v, iterations=k))
                np.testing.assert_array_equal(M.dilatar(a[2], plano, iterations=k), nd.binary_dilation(a[2], plano, iterations=k))
            np.testing.assert_array_equal(M.erodir(a), nd.binary_erosion(a))
            np.testing.assert_array_equal(M.erodir(a[2]), nd.binary_erosion(a[2]))
            np.testing.assert_array_equal(M.erodir(a[2], border_value=1), nd.binary_erosion(a[2], border_value=1))

    def test_caixa_e_gaussiana(self):
        for a in self.mascaras():
            z = tuple(int(v) for v in self.r.choice([1, 3, 5, 7], 3))
            np.testing.assert_array_equal(M.vizinhos(a, z), nd.maximum_filter(a, size=z))
            for s, c in (((1.2, 1., 1.), 3), ((1.18, .82, .82), 2.7)):
                np.testing.assert_array_equal(M.filtrar(a, s, c), nd.gaussian_filter(a.astype("f"), s, mode="nearest", truncate=c))

    def test_pecas_ligadas(self):
        a = np.zeros((6, 12, 12), bool)
        a[0:4, 1:4, 1:4] = True
        a[2, 7:10, 7:10] = True
        ref = np.zeros_like(a)
        ref[2, 2, 2] = ref[2, 8, 8] = True
        self.assertEqual(int(M.ligado(a, ref).sum()), 45)
        self.assertEqual(int(M.ligado(a, ref, 2).sum()), 36)
        self.assertEqual(int(M.maior(a).sum()), 36)
        self.assertFalse(M.ligado(a, np.zeros_like(a)).any())


if __name__ == "__main__":
    unittest.main()
