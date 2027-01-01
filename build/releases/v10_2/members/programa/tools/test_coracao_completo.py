# -*- coding: utf-8 -*-
"""A chave da segmentação cardíaca completa: o que ela liga, o que entrega e o que deixou de ser comparação."""
import os
import sys
import unittest
from unittest import mock

import numpy as np
import SimpleITK as sitk

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(AQUI), "app"), AQUI]

import radai_batch as B
import radai_output as S
import radai_v9_motores as V
from radai_fontes_v9 import CORACAO_COMPLETO, DO_CORACAO_COMPLETO, SO_DA_REDE_CARDIACA


def pedido(**x):
    return dict({"modalidade": "CT", "modo": "perso", "tasks": {}, "tasks_marcadas": []}, **x)


class Escolha(unittest.TestCase):
    def ligada(self, e):
        self.assertEqual({k: e["tasks"].get(k) for k in (CORACAO_COMPLETO, "moose_lv", "prv_da")},
                         {CORACAO_COMPLETO: 1, "moose_lv": 1, "prv_da": 1})
        self.assertLessEqual({CORACAO_COMPLETO, "moose_lv", "prv_da"}, set(e["tasks_marcadas"]))

    def test_leva_os_ventriculos_e_a_coronaria(self):
        e = B.escolha_da_serie(pedido(tasks={CORACAO_COMPLETO: 1}, tasks_marcadas=[CORACAO_COMPLETO],
                                      oar_fora=["prv_da", "spleen"]))
        self.ligada(e)
        self.assertEqual(e["oar_fora"], ("spleen",), "a coronária não se desliga com a chave ligada")

    def test_chave_que_chega_so_nas_marcadas_da_tela(self):
        self.ligada(B.escolha_da_serie(pedido(tasks={CORACAO_COMPLETO: True, "prv_da": 0}, tasks_marcadas=[CORACAO_COMPLETO])))

    def test_pedido_antigo_de_comparacao_vira_a_chave(self):
        for comp in ({"mse": 1, "mse_cardiac": 1, "mse_body_composition": 0}, {"mse": 1}):
            e = B.escolha_da_serie(pedido(comparacao=comp))
            self.ligada(e)
        self.assertEqual(B.comparadores_moose(e), ("body_composition",))
        e = B.escolha_da_serie(pedido(comparacao={"mse": 1, "mse_cardiac": 0, "mse_body_composition": 1}))
        self.assertNotIn(CORACAO_COMPLETO, e["tasks"])
        self.assertEqual(B.comparadores_moose(e), ("body_composition",))

    def test_desligada_ou_em_rm_nao_liga_nada(self):
        for s in (pedido(tasks={CORACAO_COMPLETO: 0}, comparacao={"mse_cardiac": 1}), pedido(),
                  pedido(modalidade="MR", tasks={CORACAO_COMPLETO: 1})):
            e = B.escolha_da_serie(s)
            self.assertFalse(e["tasks"].get("moose_lv") or e["tasks"].get("prv_da") or e["tasks"].get(CORACAO_COMPLETO))


class Rede(unittest.TestCase):
    def test_a_chave_pede_atrios_e_pulmonar(self):
        for tasks, quer in (({CORACAO_COMPLETO: 1}, SO_DA_REDE_CARDIACA),
                            ({"moose_lv": 1}, SO_DA_REDE_CARDIACA - {"heart_atrium_left", "heart_atrium_right", "pulmonary_artery"})):
            e = B.escolha_da_serie(pedido(tasks=tasks, tasks_marcadas=list(tasks)))
            cruas = {"total_v3": {}}
            with mock.patch.object(V, "contornar") as rede:
                V.executar_selecao(e, ("torax",), None, cruas, device="cpu")
            self.assertEqual(set(cruas["moose_lv"].opcoes_portateis()["destinos"]), set(quer))
            self.assertFalse(rede.called, "a rede cardíaca espera o Heart_ai")

    def test_lado_trocado_derruba_tambem_os_atrios(self):
        forma = (20, 40, 40)
        ref = sitk.GetImageFromArray(np.zeros(forma, np.int16)); ref.SetSpacing((3., 3., 3.))

        def bola(x):
            m = np.zeros(forma, bool); m[8:12, 18:22, x:x + 4] = True
            return m
        coracao = np.zeros(forma, bool); coracao[6:14, 14:26, 10:30] = True
        for esq, dir_, fica in ((24, 12, True), (12, 24, False)):
            saida = {1: bola(18), 2: bola(esq), 3: bola(dir_), 4: bola(esq), 5: bola(dir_), 13: bola(18)}
            pedidas = []

            def prever(task, rec, caixa, forma_, python_exe, device, log, cancelado, raiz, espelho, tabela, *a, **k):
                pedidas.append(set(tabela))
                from engine import MascaraCompacta
                return {n: MascaraCompacta.de(saida[i]) for i, n in tabela.items()}
            with mock.patch.object(V, "disponivel", return_value=(True, "")), mock.patch.object(V, "_prever", prever):
                out = V.contornar("moose_lv", ref, {"total_v3": {"heart": coracao}}, heart_ai=coracao, destinos=set(SO_DA_REDE_CARDIACA))
            self.assertEqual(pedidas[0], {1, 2, 3, 4, 5, 13})
            self.assertEqual({"heart_atrium_left", "heart_atrium_right", "pulmonary_artery"} <= set(out), fica)


class Entrega(unittest.TestCase):
    def test_as_treze_estruturas(self):
        self.assertEqual(len(DO_CORACAO_COMPLETO), 13)
        self.assertEqual(S.rotulos_da_task_marcada(CORACAO_COMPLETO), DO_CORACAO_COMPLETO)

    def test_a_previa_mostra_tudo_e_a_coronaria(self):
        d = B.previa_da_entrega(pedido(tasks={CORACAO_COMPLETO: 1}, tasks_marcadas=[CORACAO_COMPLETO], oar_fora=["prv_da"]))
        chaves = {x["chave"] for x in d["oar"]["estruturas"]}
        self.assertLessEqual(DO_CORACAO_COMPLETO | {"prv_da"}, chaves)
        self.assertNotIn("prv_da", {x["chave"] for x in d["oar"]["fora"]})

    def test_mama_sem_o_ventriculo_direito(self):
        for prot in ("mama", "mama_esquerda", "mama_direita"):
            chaves = {x["chave"] for x in B.previa_da_entrega(pedido(protocolos=[prot]))["oar"]["estruturas"]}
            self.assertNotIn("heart_ventricle_right", chaves, prot)
            self.assertEqual("heart_ventricle_left" in chaves, prot != "mama_direita", prot)
            self.assertIn("prv_da", chaves)


class Tela(unittest.TestCase):
    def test_comparacao_sem_ts_cru_e_sem_a_rede_cardiaca(self):
        for mod in ("CT", "MR"):
            itens = {c["cod"]: c for c in B.comparacao_da_tela(mod)}
            self.assertEqual(set(itens), {"nv", "cads", "mse"})
        self.assertEqual([t["cod"] for t in itens["mse"]["tarefas"]], ["mse_body_composition"])
        self.assertNotIn("ts", B.normalizar_comparacao({"ts": 1}))

    def test_a_chave_entra_nas_avulsas_e_a_rede_some_da_lista(self):
        d = B.opcoes_da_tela("CT")
        por = {t["task"]: t for t in d["tasks"]}
        self.assertEqual((por[CORACAO_COMPLETO]["leva"], por[CORACAO_COMPLETO]["protocolos"]), (["prv_da"], []))
        self.assertTrue(por["moose_lv"]["oculta"])
        self.assertFalse(por["prv_da"].get("oculta"))


if __name__ == "__main__":
    unittest.main()
