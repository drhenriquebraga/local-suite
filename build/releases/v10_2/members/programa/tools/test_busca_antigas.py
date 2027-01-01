"""A busca pelo período continua pelas imagens mais antigas da pasta, e quem espera pode interromper."""
import os
import sys
import threading
import time
import unittest

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _cleanup
_cleanup.adotar_prefixo("radai_varrer_")
import _componentes
_componentes.ligar_caminho()
os.environ["RADAI_CALIB_DIR"] = _cleanup.temporaria("radai_varrer_")

from datetime import datetime

import make_test_series as M
import radai_batch
import radai_varrer as V

N = 24
V.registrar("lote", radai_batch._lote_ler, radai_batch._lote_linhas, fechar=radai_batch._lote_fechar, iniciar=radai_batch._lote_iniciar)
V.registrar_series_de_pasta("series")


def serie(raiz, nome, pid, dias):
    """Um exame cuja pasta tem a idade pedida; a pasta de cima fica com a data de hoje, como quando um serviço a renomeia todo dia."""
    pasta = os.path.join(raiz, nome, "CT")
    M.escreve_serie(pasta, pid, datetime.now(), N)
    t = time.time() - dias * 86400
    for a in os.listdir(pasta):
        os.utime(os.path.join(pasta, a), (t, t))
    os.utime(pasta, (t, t))
    return pasta


class Ampliar(unittest.TestCase):
    def setUp(self):
        self.raiz = _cleanup.temporaria("radai_varrer_")

    def buscar(self, uso="lote", dias=3):
        d = V.iniciar(uso, self.raiz, dias=dias, em_segundo_plano=False)
        self.assertTrue(d["fim"] and not d.get("erro"), d.get("erro"))
        return d

    def test_pasta_de_cima_recente_com_exame_antigo_dentro_e_achado(self):
        serie(self.raiz, "PACIENTE", "PAC_A", 40)
        for uso in ("lote", "series"):
            d = self.buscar(uso)
            self.assertEqual((d["series"], d["no_periodo"], d["fora_da_data"]), (1, 0, 0), uso)
        self.assertTrue(self.buscar()["linhas"][0]["antiga"])

    def test_o_periodo_vem_antes_e_o_antigo_do_mais_novo_ao_mais_velho(self):
        for nome, dias in (("A", 90), ("B", 0), ("C", 30), ("D", 200)):
            serie(self.raiz, nome, "PAC_" + nome, dias)
        ordem, original = [], radai_batch.ler_pasta_do_lote
        def lendo(achados, zips, pasta, *a, **k):
            ordem.append(os.path.basename(os.path.dirname(pasta)))
            return original(achados, zips, pasta, *a, **k)
        radai_batch.ler_pasta_do_lote = lendo
        self.addCleanup(setattr, radai_batch, "ler_pasta_do_lote", original)
        d = self.buscar()
        self.assertEqual((d["series"], d["no_periodo"]), (4, 1))
        self.assertEqual(ordem[0], "B")
        self.assertEqual({s["pid"]: bool(s.get("antiga")) for s in d["linhas"]}, {"PAC_A": True, "PAC_B": False, "PAC_C": True, "PAC_D": True})

    def test_sem_nada_fora_do_periodo_nao_ha_segunda_etapa(self):
        serie(self.raiz, "A", "PAC_A", 0)
        d = self.buscar()
        self.assertEqual((d["series"], d["no_periodo"]), (1, None))
        d = self.buscar(dias=0)
        self.assertEqual((d["series"], d["no_periodo"]), (1, None))

    def test_interromper_guarda_o_que_ja_foi_lido(self):
        for nome, dias in (("A", 0), ("C", 30), ("D", 200)):
            serie(self.raiz, nome, "PAC_" + nome, dias)
        chegou, soltar, original = threading.Event(), threading.Event(), radai_batch.ler_pasta_do_lote
        def lendo(achados, zips, pasta, *a, **k):
            if "PAC_A" not in str(pasta) and os.sep + "A" + os.sep not in pasta:
                chegou.set()
                soltar.wait(20)
            return original(achados, zips, pasta, *a, **k)
        radai_batch.ler_pasta_do_lote = lendo
        self.addCleanup(setattr, radai_batch, "ler_pasta_do_lote", original)
        v = V.iniciar("lote", self.raiz, dias=3)["v"]
        self.assertTrue(chegou.wait(20))
        d = V.estado(v)
        self.assertEqual((d["etapa"], d["no_periodo"], d["fim"]), ("antigas", 1, False))
        self.assertEqual([s["pid"] for s in d["linhas"] if not s["carregando"]], ["PAC_A"], "o do período aparece antes de a busca acabar")
        V.parar(v)
        soltar.set()
        limite = time.time() + 20
        while not V.estado(v)["fim"] and time.time() < limite:
            time.sleep(.05)
        d = V.estado(v)
        self.assertTrue(d["fim"] and d["parado"] and d["final"], d.get("erro"))
        self.assertIn("PAC_A", [s["pid"] for s in d["linhas"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
