# -*- coding: utf-8 -*-
"""Rodar segmentação anatômica: a página em modo estudo, o que a tabela pergunta e o cartão da fila."""
import os
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "app"))
sys.stdout.reconfigure(encoding="utf-8")

import radai_batch as rb
import radai_estudo_formato as F
import radai_estudo_pagina as P
import radai_queue_state as QS


class Pagina(unittest.TestCase):
    def test_a_pagina_de_sempre_nao_leva_nada_do_estudo(self):
        self.assertNotIn("LT_ESTUDO", rb._pagina())
        self.assertNotIn("radai_estudo_", rb._pagina())

    def test_modo_estudo(self):
        pag = rb._pagina(estudo=True)
        for trecho in ("var LT_ESTUDO = true", "O RTSTRUCT da série não muda.", "Se houver pelve, contornar também",
                       'href="/estudo/caso"', "radai_estudo_rascunho", "radai_estudo_enviadas"):
            self.assertIn(trecho, pag)
        for fora in ("radai_lote_rascunho_v814", "radai_lote_enviadas", "@CABECA@", "@CARREGAR@", "AutoContorno - Rodar Agora"):
            self.assertNotIn(fora, pag)

    def test_tempo_da_estacao_toma_o_lugar_do_tempo_de_fabrica(self):
        import radai_estudo_indice
        with mock.patch.object(radai_estudo_indice, "tempos", return_value=[]):
            self.assertIn("50 min ou mais", P._tempos())
        with mock.patch.object(radai_estudo_indice, "tempos", return_value=[dict(modalidade="CT", regioes=["torax"], secs=4320, vezes=1)]):
            quadro = P._tempos()
        self.assertIn("1 h 12 min", quadro)
        self.assertIn("Medido nesta estação:", quadro)
        self.assertNotIn("50 min ou mais", quadro)

    def test_frases_nas_doze_linguas(self):
        import radai_phrases
        tabela = {l[0]: l for l in radai_phrases.TABELA}
        frases = [P.TITULO, P.FRASE, P.NAO_ABRE, *P.AJUDA, *P.AJUDA_DA_LISTA, *P.RECUSAS.values(), *(n for _, n, _ in P.PELVES), *(t for _, _, t in P.TEMPOS)]
        self.assertEqual([f for f in frases if len([c for c in tabela.get(f, ()) if c]) != 12], [])


class Situacao(unittest.TestCase):
    def test_recusa_em_palavras_de_medico(self):
        self.assertEqual(P._recusa("NUVEM", ""), F.MENSAGENS["NUVEM"])
        self.assertIn("irregulares", P._recusa("UNEVEN_SLICES", ""))
        self.assertIn("Enhanced", P._recusa("UNSUPPORTED_GEOMETRY", "Séries Enhanced ou de captura de tela não são editáveis."))
        self.assertEqual(P._recusa("ERRO", "x"), P.NAO_ABRE)
        self.assertEqual(P._recusa("", ""), "")

    def test_pasta_sem_imagem_nao_se_aplica(self):
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(F, "_recusar_destino"):
            r = P.situacao(dict(pasta=pasta, uid="1.2.3", modalidade="CT"), cabecalho=True)
        self.assertEqual((r["motivo"], r["pronto"], r["fila"]), (F.MENSAGENS["SEM_IMAGENS"], 0, None))

    def test_fila_do_estudo_nao_se_confunde_com_a_do_rtstruct(self):
        def cartao(estado, estudo, fim=0):
            return dict(id=estado, tipo=QS.Q.SERIE, estado=estado, uid="1.2.3", pasta="C:/ex/a", fim=fim, criado=1,
                        mensagem="", carga=dict(estudo_anatomico=estudo))
        with mock.patch.object(QS, "_CARDS", [cartao(QS.Q.RODANDO, False)]):
            self.assertIsNone(QS.estudo_na_fila("1.2.3", "C:/ex/a"))
        with mock.patch.object(QS, "_CARDS", [cartao(QS.Q.FALHOU, True, 5), cartao(QS.Q.PRONTO, True, 9)]):
            self.assertEqual(QS.estudo_na_fila("1.2.3", "C:/ex/a")["estado"], QS.Q.PRONTO)
        with mock.patch.object(QS, "_CARDS", [cartao(QS.Q.FALHOU, True, 5), cartao(QS.Q.ESPERANDO, True)]):
            self.assertEqual(QS.estudo_na_fila("1.2.3", "C:/ex/a")["estado"], QS.Q.ESPERANDO)


class Modulo(unittest.TestCase):
    def test_dois_cartoes_e_na_tela_inicial(self):
        import radai_menu
        import radai_modules
        pag = radai_modules.pagina_completa("estudo")
        self.assertIn('href="/estudo/rodar"', pag)
        self.assertIn('href="/estudo/caso"', pag)
        self.assertIn("estudo", radai_menu.MODULOS_HOME)


if __name__ == "__main__":
    unittest.main(verbosity=2)
