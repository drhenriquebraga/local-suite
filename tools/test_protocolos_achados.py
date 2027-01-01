"""Protocolos de achados: só o que foi marcado entra no arquivo, com exame sintético e sem rede."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_pelve_lote as lote
import pydicom
import engine as E
import radai_batch as B
import radai_pelve as P
import radai_queue_state as Q

BASE = {"lung_upper_lobe_left": lote.bloco(20, 60, 64), "heart": lote.bloco(10, 60, 64)}


def tela(*tarefas, **mais):
    return lote.tela(tasks={t: 1 for t in tarefas}, tasks_marcadas=list(tarefas), so_achados=True, **mais)


def nomes(serie):
    return {x["nome"] for x in B.previa_da_entrega(lote.pela_fila(serie))["oar"]["estruturas"]}


class Escolha(unittest.TestCase):
    def setUp(self):
        p = patch.object(P, "disponivel", return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def test_a_previa_so_tem_o_que_foi_marcado(self):
        self.assertEqual(nomes(tela("lung_nodules")), {"lung_nodules_ai"})
        self.assertEqual(nomes(tela("liver_lesions")), {"liver_lesions_ai"})
        self.assertEqual(nomes(tela("lung_nodules", "liver_lesions")), {"lung_nodules_ai", "liver_lesions_ai"})
        self.assertEqual(nomes(tela("liver_lesions_mr", modalidade="MR")), {"liver_lesions_ai"})
        niveis = nomes(tela("hnlnl"))
        self.assertIn("Lvl_II_L_ai", niveis)
        self.assertFalse([n for n in niveis if not n.startswith(("Lvl_", "LNL_", "BED_"))], niveis)
        for cod, perfil in P.PERFIS.items():
            self.assertEqual(nomes(tela(perfil[2])), set(P.entregas(cod, avulsa=True)))

    def test_outra_tarefa_no_pedido_nao_entra(self):
        s = tela("lung_nodules", "total_v3", "cranio_ct", "vertebrae_body", anatomia_geral_full=True,
                 protocolos=["torax"], protocolos_3d=["anatomia_toracica"], comparacao=["x"], vertebras_alvo=["T10"])
        self.assertEqual(nomes(s), {"lung_nodules_ai"})
        e = B.escolha_da_serie(s)
        self.assertEqual((e["protocolos"], e["protocolos_3d"], e["anatomia_geral_full"]), ((), (), False))
        self.assertFalse(any(e["comparacao"].values()))
        self.assertEqual({t for t, on in e["tasks"].items() if on}, {"lung_nodules"})

    def test_passa_pela_fila_e_so_vale_no_personalizado(self):
        s = lote.pela_fila(tela("lung_nodules"))
        self.assertTrue(B.escolha_da_serie(lote.pela_fila(s))["so_achados"])
        self.assertNotEqual(*(Q._projecao_da_escolha(dict(s, so_achados=x)) for x in (True, False)))
        auto = lote.pela_fila(tela("lung_nodules", modo="auto"))
        self.assertNotIn("so_achados", auto)

        antigo = tela("lung_nodules", protocolos=["torax"])
        del antigo["so_achados"]
        self.assertIn("lung_nodules_ai", nomes(antigo))
        self.assertGreater(len(nomes(antigo)), 5)

    def test_sem_marcar_nada_o_envio_diz_o_que_falta(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        app = FastAPI()
        B.montar(app)
        api = TestClient(app)
        with patch.object(B, "por_na_fila", return_value={"ok": True}) as fila:
            vazio = dict(tela("cranio_ct"), pasta="x", uid="1.2")
            r = api.post("/api/lote/enfileirar", json={"series": [vazio]})
            self.assertIn("Marque pelo menos uma tarefa em Achados de volumes de interesse.", r.text)
            fila.assert_not_called()
            r = api.post("/api/lote/enfileirar", json={"series": [dict(tela("lung_nodules"), pasta="x", uid="1.2")]})
            self.assertEqual(r.json(), {"ok": True})

            with patch.object(B, "pos_refazivel", return_value={"refazivel": True, "motivo": ""}):
                r = api.post("/api/lote/refazer_pos", json={"series": [dict(tela("lnl_pelvis_m"), pasta="x", uid="1.2")]})
                self.assertEqual((r.status_code, r.json()["erro"]), (409, P.SEM_CACHE))
                r = api.post("/api/lote/refazer_pos", json={"series": [dict(tela("lung_nodules"), pasta="x", uid="1.2")]})
                self.assertEqual(r.json(), {"ok": True})

        self.assertEqual(len(B.exigir_achado_marcado([lote.tela(["torax"]), lote.tela(modo="auto")])), 2)

    def test_so_a_busca_que_terminou_diz_que_nada_foi_contornado(self):
        falhou, memoria = [{"task": "lung_nodules"}], [{"task": "liver_lesions"}]
        fora = [{"task": "liver_lesions", "motivo": E.FRASE_DO_PORTAO + ": figado 0 cm3"}]
        vazia = [{"task": "liver_lesions", "motivo": "nenhuma estrutura no campo"}]
        self.assertEqual(B.busca_que_nao_rodou([], [], vazia), "")
        self.assertEqual(B.busca_que_nao_rodou([], [], vazia + fora), B.FRASE_BUSCA_FORA_DO_CAMPO)
        self.assertEqual(B.busca_que_nao_rodou([], memoria, fora), B.FRASE_BUSCA_SEM_MEMORIA)
        self.assertEqual(B.busca_que_nao_rodou(falhou, memoria, fora), B.FRASE_BUSCA_FALHOU)
        import radai_phrases
        linhas = {l[0]: l for l in radai_phrases.TABELA}
        for frase in (B.FRASE_SEM_ACHADO, B.FRASE_BUSCA_FALHOU, B.FRASE_BUSCA_SEM_MEMORIA, B.FRASE_BUSCA_FORA_DO_CAMPO):
            self.assertLessEqual(len(frase), 200, "o cartão da fila corta em 200 letras, e a frase cortada fica sem tradução")
            self.assertEqual(len(set(linhas[frase])), 12)

    def test_convive_com_as_pecas_da_pelve_e_com_o_estudo(self):
        soma = {"somar": ["comum", "externa", "inguinal"]}

        s = lote.pela_fila(lote.tela(tasks={"vertebrae_body": 1}, tasks_marcadas=["vertebrae_body"], personalizado_derivado=True,
                                     origem_personalizada={"protocolos": ["prostata_pelve"]}, pelve_c19=soma,
                                     vertebras_alvo=["L5", "S"], vertebras_so_marcadas=True))
        juntos = nomes(s)
        self.assertEqual({n for n in juntos if n.startswith(("Vertebrae_", "VB_", "Sacrum"))}, {"Vertebrae_L5_ai", "Sacrum_ai"})
        self.assertLessEqual(set(P.entregas("prostata_pelve", avulsa=False, somar=soma["somar"])), juntos)

        self.assertEqual(nomes(tela("lnl_pelvis_m", pelve_c19=soma)), nomes(tela("lnl_pelvis_m")))

        estudo = lote.pela_fila(tela("lung_nodules", estudo_anatomico=True, pelve_do_estudo="prostata", vertebras_alvo=["L5"],
                                     vertebras_so_marcadas=True, pelve_c19=soma))
        self.assertFalse({"so_achados", "vertebras_alvo", "vertebras_so_marcadas", "pelve_c19"} & set(estudo))
        e = B.escolha_da_serie(estudo)
        self.assertEqual((e["modo"], e["so_achados"], e["vertebras_alvo"], e["anatomia_geral_full"]), ("auto", False, (), True))
        self.assertEqual(len(B.exigir_achado_marcado([estudo])), 1)


class NoArquivo(lote.Serie):
    """A volta inteira da série: a anatomia de apoio roda, e o arquivo leva só o marcado."""
    def contornar(self, serie, achado):
        def rede(ref, tarefa, cruas=None, **k):
            mascaras = {"total_v3": BASE, "lung_nodules": achado}.get(tarefa, {})
            self.rodaram.append(tarefa)
            if isinstance(mascaras, Exception):
                raise mascaras
            if cruas is not None:
                mapa = lote.np.zeros(lote.FORMA, lote.np.uint8)
                for i, m in enumerate(mascaras.values(), 1):
                    mapa[m] = i
                cruas[tarefa] = E.MasksCruas(mapa, dict(enumerate(mascaras, 1)))
            return dict(mascaras)
        self.rodaram = []
        s = dict(lote.pela_fila(dict(serie, uid=self.uid, pasta=self.pasta, pid="PAC_TESTE", curto=self.uid[-8:],
                                     date="20261201")), substituir=True)
        torax = {"regioes": ("torax",), "laudo": [], "coracao_cm3": None, "pescoco": (False, "")}
        with patch("radai_archive._livre_gb", return_value=100.0), \
                patch.object(E, "run_ts_task", side_effect=rede), \
                patch.object(E, "base_eleita", return_value=None), \
                patch.object(lote.topo, "anatomia_da_base", return_value=torax), \
                patch.object(lote.motores, "executar_selecao", return_value=()):
            r = B._uma_serie(s, False, ["total_v3"], "cpu", None, 600, 600, None, self.marcadores, "BATERIA", 3600, 1.5)
        rois = [{str(x.ROIName) for x in pydicom.dcmread(f).StructureSetROISequence}
                for f in sorted(Path(self.pasta).glob("RS_RadAI_*.dcm"))]
        return r, rois

    def test_so_o_nodulo_entra(self):
        nodulo = {"lung_nodules": lote.bloco(20, 60, 64, 2, 4, 4)}
        r, rois = self.contornar(tela("lung_nodules"), nodulo)
        self.assertFalse(r.get("erro"), r.get("erro"))
        self.assertEqual(rois, [{"lung_nodules_ai"}])
        self.assertIn("lung_nodules", self.rodaram)

    def test_a_drenagem_sai_sem_a_anatomia_de_apoio(self):
        def drenagem(pedido, motivos):
            fica = P.entregas(pedido["perfil"], pedido["avulsa"])
            return {n: m for n, m in self.inteiro(pedido, motivos).items() if n in fica}
        r, _, rois = self.rodar(tela("lnl_pelvis_m"), drenagem)
        self.assertEqual(self.pedidos, [dict(perfil="prostata_pelve", avulsa=True)])
        self.assertEqual(rois, [set(P.entregas("prostata_pelve", avulsa=True))])
        self.assertFalse(r.get("faltou") or r.get("tasks_falharam"))

    def test_sem_achado_nao_e_falha(self):
        r, rois = self.contornar(tela("lung_nodules"), {})
        self.assertFalse(r.get("erro"), r.get("erro"))
        self.assertEqual(rois, [])
        self.assertIn("não exclui lesão", r["sem_achado"])

    def test_busca_que_nao_rodou_e_dita(self):

        r, rois = self.contornar(tela("liver_lesions"), {})
        self.assertNotIn("liver_lesions", self.rodaram)
        self.assertEqual((r["erro"], r["pulada"], rois), (B.FRASE_BUSCA_FORA_DO_CAMPO, "", []))

        r, rois = self.contornar(tela("lung_nodules", "liver_lesions"), {"lung_nodules": lote.bloco(20, 60, 64, 2, 4, 4)})
        self.assertEqual((r["erro"], rois), ("", [{"lung_nodules_ai"}]))
        self.assertEqual([x["task"] for x in r["tasks_sem_estrutura"]], ["liver_lesions"])

    def test_busca_sem_memoria_nao_diz_que_nada_havia(self):
        r, rois = self.contornar(tela("lung_nodules"), E.RecursoPrevisto("lung_nodules", 9000, 2500, 2500))
        self.assertEqual((r["erro"], r["pulada"], rois), (B.FRASE_BUSCA_SEM_MEMORIA, "", []))


def load_tests(loader, _testes, _padrao):
    return unittest.TestSuite(loader.loadTestsFromTestCase(c) if c is Escolha else
                              unittest.TestSuite(map(c, ("test_so_o_nodulo_entra", "test_a_drenagem_sai_sem_a_anatomia_de_apoio",
                                                     "test_sem_achado_nao_e_falha", "test_busca_que_nao_rodou_e_dita",
                                                     "test_busca_sem_memoria_nao_diz_que_nada_havia")))
                              for c in (Escolha, NoArquivo))


if __name__ == "__main__":
    unittest.main(verbosity=2)
