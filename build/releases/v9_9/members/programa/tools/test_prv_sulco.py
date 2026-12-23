"""O sulco da PRV: um corte fora do lugar sai sozinho e não derruba o resto."""
import importlib.util
import sys
import unittest
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
RAIZ = Path(__file__).resolve().parents[1]
FORGE = next(p for p in ("forge/app", "app/forge") if (RAIZ / p / "da_sulco.py").is_file())
SP = np.array([1.0, 1.0, 3.0])


def carregar(rel):
    arquivo = RAIZ / rel
    sys.path.insert(0, str(arquivo.parent))
    try:
        spec = importlib.util.spec_from_file_location("da_sulco_" + rel.replace("/", "_"), arquivo)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        return modulo
    finally:
        sys.path.pop(0)


class Sulco(unittest.TestCase):
    MODULOS = [carregar(r) for r in ("app/prv_lad_coronary/da_sulco.py", FORGE + "/da_sulco.py")]

    def conferir(self, pontos, esperado):
        for m in self.MODULOS:
            self.assertEqual([p[2] for p in m.sem_saltos(pontos, SP)], esperado, m.__name__)

    def linha(self):
        return {z: (40 + z, 30, z) for z in range(20)}

    def test_linha_continua_fica_inteira(self):
        self.conferir(self.linha(), list(range(19, -1, -1)))

    def test_primeiro_corte_errado_sai_sozinho(self):
        pontos = self.linha()
        pontos[19] = (150, 120, 19)
        self.conferir(pontos, list(range(18, -1, -1)))

    def test_corte_errado_no_meio_sai_sozinho(self):
        pontos = self.linha()
        pontos[9] = (150, 120, 9)
        self.conferir(pontos, [z for z in range(19, -1, -1) if z != 9])

    def test_sem_ponto_nao_ha_sulco(self):
        self.conferir({}, [])


if __name__ == "__main__":
    unittest.main()
