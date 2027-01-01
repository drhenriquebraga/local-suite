"""As drenagens da mama do pedido à entrega: escolha, fila, prévia, protocolo da estação, Vigia e o pedido que não as tem."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import _cleanup
os.environ["RADAI_CALIB_DIR"] = _cleanup.temporaria("radai_drenagens_mama_")
import _componentes
_componentes.ligar_caminho()
import radai_axila as axila
import radai_batch as lote
import radai_config as config
import radai_musculos_ombro as ombro
import radai_phrases
import radai_queue_state as fila
import radai_review as revisao
import radai_sets as conjuntos
import radai_todo as todo

DIREITA, ESQUERDA = (set(axila.chaves((lado,))) for lado in ("right", "left"))


def serie(*protocolos, modo="perso", **mais):
    return dict(modalidade="CT", modo=modo, uid="1.2.3", pasta="fantoma", protocolos=list(protocolos), tasks={}, **mais)


def previa(s):
    return lote.previa_da_entrega(s)


def niveis(d, onde="estruturas"):
    return {x["chave"] for x in d["oar"][onde] if axila.e_volume(x["chave"])}


class NoPedido(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(ombro, "disponivel", return_value=(True, "")))

    def test_um_lado_o_outro_e_os_dois(self):
        for cod, pedido, lados, saem in (("mama_direita", ["right"], ("right",), DIREITA), ("mama_esquerda", ["left"], ("left",), ESQUERDA),
                                         ("mama", ["right", "left"], ("right", "left"), DIREITA | ESQUERDA), ("mama", ["left"], ("left",), ESQUERDA),

                                         ("mama_direita", ["left"], (), set()), ("torax", ["right"], (), set())):
            with self.subTest(protocolo=cod, pedido=pedido):
                sem, com = serie(cod), serie(cod, mama_drenagens=pedido)
                self.assertEqual(set(lote.escolha_da_serie(com).get("mama_drenagens") or ()), set(lados))
                a, b = previa(sem), previa(com)
                self.assertEqual(niveis(b) - niveis(a), saem)
                self.assertEqual([x for x in b["oar"]["estruturas"] if x["chave"] not in saem], a["oar"]["estruturas"])
                self.assertEqual("minutos_das_drenagens" in b, bool(lados))
                self.assertEqual(set(b["tasks"]) - set(a["tasks"]), set(axila.DO_TOTALSEGMENTATOR) - set(a["tasks"]) if lados else set())

    def test_o_que_a_pessoa_tira_da_lista_fica_fora(self):
        d = previa(serie("mama_direita", mama_drenagens=["right"], oar_fora=["LN_IMN_R"]))
        self.assertEqual(niveis(d), DIREITA - {"LN_IMN_R"})

    def test_dois_lados_custam_mais_do_que_um(self):
        um, dois = axila.minutos_a_mais(["right"]), axila.minutos_a_mais(["right", "left"])
        self.assertEqual(set(um), set(dois))
        for placa in um:
            self.assertGreater(um[placa], 0)
            self.assertGreater(dois[placa], um[placa])

    def test_o_vigia_e_o_auto_nao_levam_drenagem(self):
        for modo in ("auto", "full"):
            s = serie("mama", modo=modo, mama_drenagens=["right", "left"])
            self.assertFalse(lote.escolha_da_serie(s).get("mama_drenagens"))
            self.assertFalse(niveis(previa(s)))

    def test_a_rede_que_falta_e_dita_na_previa(self):
        with patch.object(ombro, "disponivel", return_value=(False, "Falta o peso.")):
            self.assertIn("Falta o peso.", previa(serie("mama", mama_drenagens=["left"]))["avisos_protocolo"])
            self.assertNotIn("Falta o peso.", previa(serie("mama"))["avisos_protocolo"])


class NoProtocoloDaEstacao(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(ombro, "disponivel", return_value=(True, "")))
        self.por = {p["id"]: p for p in config.protocolos_prontos()}
        self.enterContext(patch.object(conjuntos, "protocolo_proprio", side_effect=lambda i, *a, **k: self.por.get(i)))

    def test_o_protocolo_diz_o_lado_e_entrega_so_o_que_lista(self):
        self.por["so_um"] = dict(self.por["exemplo_mama_direita"], id="so_um", estruturas=["Heart_ai", "LN_Ax_L2_R_ai"])
        for cod, lados, saem in (("exemplo_mama_direita", (), set()), ("exemplo_mama_direita_drenagens", ("right",), DIREITA),
                                 ("exemplo_mama_esquerda_drenagens", ("left",), ESQUERDA), ("so_um", ("right",), {"LN_Ax_L2_R"})):
            with self.subTest(protocolo=cod):
                s = serie(protocolo_proprio=cod)
                self.assertEqual(tuple(lote.escolha_da_serie(s).get("mama_drenagens") or ()), lados)
                d = previa(s)
                self.assertEqual(niveis(d), saem)
                self.assertEqual(set(axila.DO_TOTALSEGMENTATOR) <= set(d["tasks"]), bool(lados))
                self.assertNotIn(axila.ORIGEM, d["tasks"])

    def test_a_tabela_oferece_os_niveis_so_em_tc(self):
        ct = {x["nome_padrao"] for x in conjuntos.estruturas_para_tabela("CT")}
        rm = {x["nome_padrao"] for x in conjuntos.estruturas_para_tabela("MR")}
        self.assertLessEqual(set(axila.entregas(axila.LADOS)), ct)
        self.assertFalse(set(axila.entregas(axila.LADOS)) & rm)


class NaTelaDaFila(unittest.TestCase):
    def test_a_etiqueta_diz_o_lado(self):
        for lados, cod in ((["right"], "drenagens_mama_direita"), (["left"], "drenagens_mama_esquerda"), (["right", "left"], "drenagens_mama")):
            self.assertEqual(axila.protocolos_pedidos(["mama"], lados), ["mama", cod])
            self.assertIn(axila.ETIQUETAS[cod], todo._resto())
            self.assertEqual(revisao._estudos_da_fila({"perso:" + cod: 1})[0]["rotulo"], axila.ETIQUETAS[cod])
        self.assertEqual(axila.protocolos_pedidos(["mama"], None), ["mama"])
        self.assertEqual(axila.protocolos_pedidos(["mama_direita"], ["right", "left"]), ["mama_direita", "drenagens_mama_direita"])
        self.assertEqual(axila.protocolos_pedidos(["torax"], ["left"]), ["torax"])

    def test_o_pedido_guardado_volta_igual(self):
        self.assertIn(ombro.CHAVE, fila._ESCOLHA)

    def test_as_frases_novas_estao_nas_doze_linguas(self):
        tabela = {linha[0]: linha for linha in radai_phrases.TABELA}
        for frase in (*axila.ETIQUETAS.values(), "Identificando os músculos do ombro", "Desenhando as drenagens da mama",
                      "As drenagens são rascunhos feitos por regras anatômicas, sem rede treinada, para revisão médica.",
                      "Tempo a mais das drenagens da mama, estimado: %s."):
            self.assertEqual(len([t for t in tabela[frase] if t.strip()]), 12, frase)
        self.assertFalse([f for f in tabela if "o modelo está em treinamento" in f])


if __name__ == "__main__":
    unittest.main(verbosity=2)
