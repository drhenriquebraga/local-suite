"""Neuroanatomia e achados do NEURO RT no Rodar agora: escolha, sequências e entrega. Sem rede e sem paciente."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hn_study_protocol import cube, rois, series, E, OUTPUT
import pydicom
from rt_utils import RTStructBuilder
import radai_batch as lote
import radai_modes as modos
import radai_neuro_rodar as neuro
import radai_neuro_rodar_i18n as frases_neuro
import radai_phrases as frases

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "modulos" / "NEURO_RT" / "code"))


class NeuroNoRodarAgora(unittest.TestCase):
    def test_estruturas_iguais_as_do_neuro_rt(self):
        from neuro_rt.model_registry import load_catalog
        from neuro_rt.study_protocols import plan_outputs
        saidas = plan_outputs("MR", {m["id"]: m for m in load_catalog()})
        for opcao, classes in neuro.CLASSES.items():
            tem = {r["class_id"] for r in saidas[opcao]}
            self.assertEqual([i for i, _nome in classes if i not in tem], [], opcao)
        for nomes in (neuro.estruturas([t]) for t in neuro.TAREFAS):
            self.assertTrue(nomes)
            self.assertFalse([n for n in nomes.values() if len(n) > 16])

    def test_protocolo_liga_as_tarefas_e_a_tela_apaga_sem_o_patch(self):
        escolha = lote.escolha_da_serie({"modo": "perso", "modalidade": "MR", "protocolos": ["metastases_rm"]})
        self.assertEqual(set(lote.neuro_da_escolha(escolha)), {"neuro_oars", "neuro_metastases", "neuro_vasos"})
        for tem in (frozenset(), frozenset(neuro.TAREFAS)):
            with patch.object(neuro, "disponiveis", return_value=tem):
                tela = lote.opcoes_da_tela("MR")
            itens = {t["task"]: t for t in tela["tasks"] if t["task"] in neuro.TAREFAS}
            self.assertEqual(set(itens), set(neuro.TAREFAS))
            self.assertEqual({bool(t["permitida"]) for t in itens.values()}, {bool(tem)})
        self.assertFalse([p["cod"] for p in modos.protocolos_de("CT") if p.get("neuro")])

    def test_textos_em_todos_os_idiomas(self):
        tem = {linha[0] for linha in frases.TABELA}
        with patch.object(neuro, "disponiveis", return_value=frozenset()):
            tela = lote.opcoes_da_tela("MR")
        textos = [x for t in tela["tasks"] if t["task"] in neuro.TAREFAS for x in (t["rotulo"], t["ajuda"], *t["avisos"])]
        textos += [x for p in tela["protocolos"] for x in (p["rotulo"], p["ajuda"])]
        self.assertEqual([x for x in textos if x and x not in tem], [])
        self.assertFalse([linha[0] for linha in frases_neuro.FRASES if len(linha) != 12 or not all(linha)])

    def test_entrega_soma_no_arquivo_da_serie(self):
        with tempfile.TemporaryDirectory(prefix="neuro-rodar-sintetico-") as tmp:
            base = Path(tmp)
            series(base / "serie", "MR")
            rt = RTStructBuilder.create_new(dicom_series_path=str(base / "serie"))
            for n, nome in enumerate(("Metastasis_ai", "Hippocampus_L_ai", "Fora_ai")):
                rt.add_roi(mask=cube(4, 8 + 12 * n, 10).transpose(1, 2, 0), color=[255, 255, 0], name=nome)
            rt.ds.FrameOfReferenceUID = rt.series_data[0].FrameOfReferenceUID
            rt.save(str(base / "neuro.dcm"))
            pedido = {"rts": [str(base / "neuro.dcm")],
                      "nomes": {"neuro:Metastasis": "Metastasis_ai", "neuro:Hippocampus_L": "Hippocampus_L_ai"}}
            for cruas in ({}, {"total_mr": {"brain": cube(9, 26, 26)}}):
                saida = base / ("saida%d" % len(cruas))
                saida.mkdir()
                escritor = OUTPUT.Saida(E, base / "serie", saida, "RS_RadAI_20200101_12345678.dcm", tasks=("total_mr",),
                                        versao="SYNTHETIC TEST", suavizar_mm=0, log=lambda _l: None, modalidade="MR")
                with patch.object(E, "curar", side_effect=lambda m, extras, log=None: (dict(m), {n: "ts" for n in m})), \
                        patch.object(E, "preparar_full", side_effect=lambda m, **kw: (dict(m), {})):
                    feito = escritor.full_e_oar(cruas, modo="perso", neuro=pedido, tasks_explicitas=("total_mr",) if cruas else ())
                nomes, contornos, _obs = rois(pydicom.dcmread(feito["entregue"]))
                self.assertLessEqual({"Metastasis_ai", "Hippocampus_L_ai"}, nomes)
                self.assertNotIn("Fora_ai", nomes)
                self.assertEqual([int(v) for v in contornos["Metastasis_ai"].ROIDisplayColor], [255, 255, 0])

    def entregar_unioes(self, base, unioes, pecas, cruas, nomes=None, protocolo=None):
        """Entrega sintética com as máscaras do NEURO RT em `pecas`. Devolve (nomes, contornos, retorno)."""
        rt = RTStructBuilder.create_new(dicom_series_path=str(base / "serie"))
        for k, m in pecas.items():
            rt.add_roi(mask=m.transpose(1, 2, 0), color=[255, 255, 0], name=neuro.nome_da_roi(k))
        rt.ds.FrameOfReferenceUID = rt.series_data[0].FrameOfReferenceUID
        rt.save(str(base / "neuro.dcm"))
        neuro.guardar_mascaras(base / "pecas.npz", pecas)
        saida = Path(tempfile.mkdtemp(dir=base))
        escritor = OUTPUT.Saida(E, base / "serie", saida, "RS_RadAI_20200101_12345678.dcm", tasks=("total_mr",),
                                versao="SYNTHETIC TEST", suavizar_mm=0, log=lambda _l: None, modalidade="MR")
        pedido = {"rts": [str(base / "neuro.dcm")], "nomes": nomes or {}, "unioes": unioes, "mascaras": str(base / "pecas.npz")}
        with patch.object(E, "curar", side_effect=lambda m, extras, log=None: (dict(m), {n: "ts" for n in m})), \
                patch.object(E, "preparar_full", side_effect=lambda m, **kw: (dict(m), {})):
            feito = escritor.full_e_oar(cruas, modo="perso", neuro=pedido, protocolo=protocolo, tasks_explicitas=("total_mr",) if cruas else ())
        return (*rois(pydicom.dcmread(feito["entregue"]))[:2], feito)

    def test_margem_uniao_e_subtracao_com_o_neuro(self):
        import radai_sets
        hipocampos = {"neuro:Hippocampus_L": cube(5, 14, 24), "neuro:Hippocampus_R": cube(5, 34, 24)}
        proprio = {"id": "p1", "nome": "Meu", "modalidade": "MR", "da_com_coracao": False,
                   "estruturas": ["Brain_ai", "Hippocampus_L_ai", "Hippocampus_R_ai"],
                   "merges": [{"nome": "Hippocampi_ai", "de": ["Hippocampus_L_ai", "Hippocampus_R_ai"]}],
                   "derivadas": [{"nome": "Hippo_5mm_ai", "origem": "Hippocampi_ai", "forma": "solida", "mm": 5.0},
                                 {"nome": "Brain-Hippo5_ai", "origem": "Brain_ai", "forma": "menos", "menos": ["Hippocampi_ai"], "mm": 5.0}],
                   "vazias": ["PTV_boost"]}
        sel = radai_sets.selecao_do_protocolo(proprio)
        self.assertEqual([u["nome"] for u in sel["unioes"]], ["Hippocampi_ai", "Hippo_5mm_ai", "Brain-Hippo5_ai", "PTV_boost"])
        self.assertEqual(set(sel["unioes"][2]["menos"]), set(hipocampos))
        cerebro = cube(9, 26, 26)
        cerebro[1:-1, 6:-6, 6:-6] = True
        with tempfile.TemporaryDirectory(prefix="neuro-margem-") as tmp:
            base = Path(tmp)
            series(base / "serie", "MR")
            todas = {"Hippocampi_ai", "Hippo_5mm_ai", "Brain-Hippo5_ai", "PTV_boost"}
            nomes, contornos, feito = self.entregar_unioes(
                base, sel["unioes"], hipocampos, {"total_mr": {"brain": cerebro}}, {k: neuro.nome_da_roi(k) for k in hipocampos}, proprio)
            self.assertLessEqual(todas | {"Hippocampus_L_ai"}, nomes)
            self.assertFalse(feito["rois_sem_contorno"])

            so_neuro = [u for u in sel["unioes"] if u["nome"] != "Brain-Hippo5_ai"]
            nomes, contornos, feito = self.entregar_unioes(base, so_neuro, hipocampos, {})
            self.assertEqual(nomes, todas - {"Brain-Hippo5_ai"})

            so_um = {"neuro:Hippocampus_L": hipocampos["neuro:Hippocampus_L"]}
            nomes, contornos, feito = self.entregar_unioes(base, sel["unioes"], so_um, {"total_mr": {"brain": cerebro}}, None, proprio)
            self.assertNotIn("Brain-Hippo5_ai", nomes)
            self.assertIn("Hippo_5mm_ai", nomes)
            self.assertIn("Hippocampi_ai (falta Hippocampus_R_ai)", feito["rois_sem_contorno"])
            self.assertIn("Brain-Hippo5_ai (falta Hippocampus_R_ai)", feito["rois_sem_contorno"])

    def test_mascaras_do_estudo_chegam_na_ordem_da_serie(self):
        import SimpleITK as sitk
        with tempfile.TemporaryDirectory(prefix="neuro-pecas-") as tmp:
            pasta = Path(tmp)
            (pasta / "masks").mkdir()
            m = cube(5, 14, 24)
            sitk.WriteImage(sitk.GetImageFromArray(m.astype("uint8")), str(pasta / "masks" / "h.nii.gz"))
            ident, tarefas = neuro.ESTRUTURAS["neuro:Hippocampus_L"]
            modelo = neuro.modelo_da(tarefas[0])
            lidas = neuro._pecas_do_estudo(pasta, {modelo: {"masks": [{"model_id": modelo, "class_id": ident, "path": "masks/h.nii.gz"}]}},
                                           tarefas, ["neuro:Hippocampus_L"])
            neuro.guardar_mascaras(pasta / "pecas.npz", lidas)
            self.assertTrue((neuro.ler_mascaras(pasta / "pecas.npz")["neuro:Hippocampus_L"] == m).all())

    def test_margem_em_mm_reais_e_subtracao_que_poupa(self):
        import numpy as np
        import radai_derivadas as D
        import radai_geom
        h = np.zeros((11, 41, 41), bool)
        h[5, 20, 20] = True
        grade = radai_geom.Grade((2.0, 1.0, 1.0))
        cheia = D.mascara(h, D.limpar({"nome": "a", "origem": "b", "forma": "solida", "mm": 5}), grade)
        self.assertTrue(cheia[5, 20, 25] and cheia[7, 20, 20])
        self.assertFalse(cheia[5, 20, 26] or cheia[8, 20, 20])
        sobra = D.mascara(np.ones_like(h), D.limpar({"nome": "a", "origem": "b", "forma": "menos", "menos": ["c"], "mm": 5}), grade, None, h)
        self.assertFalse((sobra & cheia).any())
        self.assertTrue((sobra | cheia).all())
        with self.assertRaises(ValueError):
            D.mascara(np.ones_like(h), D.limpar({"nome": "a", "origem": "b", "forma": "menos", "menos": ["c"], "mm": 5}), grade, None, h & False)

    def test_pedido_que_volta_com_falha_diz_o_que_faltou(self):
        self.assertEqual(neuro.frase_da_falta(["T2"]), "Falta a sequência: T2.")
        self.assertIn(neuro.frase_da_falta(["T1", "T2"]), {linha[0] for linha in frases.TABELA})


class BaseTemposETroca(unittest.TestCase):
    PROPRIO = {"id": "p1", "nome": "Meu", "modalidade": "MR", "estruturas": ["Hippocampus_L_ai", "Thalamus_L_ai"],
               "merges": [], "derivadas": [], "da_com_coracao": False}

    def serie(self, **mais):
        return dict({"modo": "perso", "modalidade": "MR", "pasta": "x", "uid": "1.2"}, **mais)

    def nomes(self, serie):
        previa = lote.previa_da_entrega(serie)
        return previa, {x["nome"] for x in previa["oar"]["estruturas"]}

    def com_o_proprio(self):
        return patch.object(lote, "protocolo_proprio_da_escolha",
                            side_effect=lambda e: self.PROPRIO if e.get("protocolo_proprio") else None)

    def test_base_nao_roda_so_com_encefalo_e_pode_ser_ligada(self):
        so_neuro = self.serie(protocolos=["hipocampos_rm"])
        self.assertEqual(lote.tasks_iniciais(so_neuro, None)[0], ())
        previa, nomes = self.nomes(so_neuro)
        self.assertTrue(previa["base_opcional"])
        self.assertNotIn("Liver_ai", nomes)
        ligada = lote._com_escolhas_da_tela({"series": [dict(so_neuro, tasks={"total_mr": 1})]})[0]
        self.assertEqual(ligada["protocolos"], ["hipocampos_rm"])
        self.assertEqual(lote.tasks_iniciais(ligada, None)[0], ("total_mr",))
        self.assertLess({"Liver_ai", "Hippocampus_L_ai"}, self.nomes(ligada)[1])
        with_body = self.serie(protocolos=["hipocampos_rm", "abdome_rm"])
        self.assertIn("total_mr", lote.tasks_iniciais(with_body, None)[0])

    def test_protocolo_proprio_liga_a_tarefa_e_entrega_so_o_pedido(self):
        with self.com_o_proprio():
            s = self.serie(protocolo_proprio="p1")
            self.assertEqual(self.nomes(s)[1], {"Hippocampus_L_ai", "Thalamus_L_ai"})
            escolha = lote.escolha_da_serie(s)
            ficam = neuro.estruturas(lote.neuro_da_escolha(escolha), lote.neuro_fora(escolha))
            self.assertEqual(set(ficam.values()), {"Hippocampus_L_ai", "Thalamus_L_ai"})
            volta = lote._com_escolhas_da_tela({"series": [dict(s, tasks={"total_mr": 1})]})[0]
            self.assertEqual(self.nomes(volta)[1] & {"Hippocampus_R_ai", "Thalamus_L_ai", "Liver_ai"}, {"Thalamus_L_ai", "Liver_ai"})

    def test_so_a_uniao_liga_a_tarefa_e_a_base_segue_opcional(self):
        proprio = dict(self.PROPRIO, estruturas=[], merges=[{"nome": "Hippocampi_ai", "de": ["Hippocampus_L_ai", "Hippocampus_R_ai"]}],
                       derivadas=[{"nome": "Hippo_5mm_ai", "origem": "Hippocampi_ai", "forma": "solida", "mm": 5.0}])
        with patch.object(lote, "protocolo_proprio_da_escolha", side_effect=lambda e: proprio if e.get("protocolo_proprio") else None):
            s = self.serie(protocolo_proprio="p1")
            escolha = lote.escolha_da_serie(s)
            self.assertTrue(lote.neuro_da_escolha(escolha))
            self.assertTrue(lote.base_opcional(escolha))
            self.assertEqual([u["nome"] for u in lote.unioes_do_neuro(escolha)], ["Hippocampi_ai", "Hippo_5mm_ai"])
            with patch.object(neuro, "disponiveis", return_value=frozenset(neuro.TAREFAS)):
                previa, nomes = self.nomes(s)
                self.assertEqual(nomes, {"Hippocampi_ai", "Hippo_5mm_ai"})
                self.assertFalse(previa["avisos_protocolo"])
                volta = lote._com_escolhas_da_tela({"series": [dict(s, tasks={"total_mr": 1})]})[0]
                self.assertLess({"Hippocampi_ai", "Hippo_5mm_ai", "Liver_ai"}, self.nomes(volta)[1])
            with patch.object(neuro, "disponiveis", return_value=frozenset()):
                self.assertTrue(any(a.startswith("Hippo_5mm_ai depende") for a in self.nomes(s)[0]["avisos_protocolo"]))

    def test_configuracoes_aceita_margem_e_subtracao(self):
        import radai_config
        p = dict(radai_config._POUPAR_HIPOCAMPOS, id="", nome="Meu encéfalo")
        linhas = [dict(x, bloqueio="") for x in radai_config.estruturas_por_modalidade()["MR"]]
        limpo, erros = radai_config.conferir_protocolo(p, linhas)
        self.assertFalse(erros, erros)
        self.assertEqual(limpo["derivadas"][1]["menos"], ["Hippocampi_ai"])
        ruim = dict(p, derivadas=[dict(p["derivadas"][1], menos=["Liver_ai"])])
        self.assertIn("derivada:0", radai_config.conferir_protocolo(ruim, linhas)[1])

    def test_configuracoes_lista_as_estruturas_com_nome_na_lingua(self):
        import radai_config
        import radai_sets
        linhas = {x["nome_padrao"]: x for x in radai_sets.estruturas_para_tabela("MR") if x["fonte"] == "NEURO RT"}
        self.assertEqual(len(linhas), len(neuro.ESTRUTURAS))
        for idioma in frases_neuro.IDIOMAS:
            self.assertFalse([k for k in neuro.ESTRUTURAS if not radai_config.nome_anatomico(k, idioma)], idioma)
        iguais = [k for k in neuro.ESTRUTURAS if radai_config.nome_anatomico(k, "pl") == radai_config.nome_anatomico(k, "en")]
        self.assertFalse(iguais)

    def test_tempo_vira_medido_depois_da_primeira_vez(self):
        with tempfile.TemporaryDirectory(prefix="neuro-tempos-") as tmp, \
                patch.object(neuro, "_arquivo_dos_tempos", return_value=Path(tmp) / "neuro-tempos.json"):
            antes = neuro.tempo(("neuro_metastases",), "gpu")
            self.assertFalse(antes["medido"])
            neuro.guardar_tempos({"MRI_Metastasis": 300, neuro.PREPARO: 20}, "gpu:0")
            self.assertEqual(neuro.tempo(("neuro_metastases",), "gpu"), {"segundos": 320, "medido": True})
            self.assertFalse(neuro.tempo(("neuro_metastases",), "cpu")["medido"])
            import radai_review
            feito = radai_review.montar([self.serie(protocolos=["hipocampos_rm"])], device="cpu")
            self.assertTrue(feito["neuro_min"])
            self.assertEqual(feito["tasks"], ["neuro_hipocampos"])

    def test_troca_de_sequencia_vale_sobre_a_regra(self):
        from types import SimpleNamespace as N
        from neuro_rt.study_types import InputBinding
        auto = [InputBinding("T1c", "a", "certain", "suggested", []), InputBinding("T1", "b", "certain", "suggested", [])]
        series_ = [N(ticket=x) for x in "abc"]
        feito = {b.role: (b.series_ticket, b.association_source) for b in neuro._trocar(auto, {"T1", "T1c"}, {"T1": "a", "T2": "c"}, series_)}
        self.assertEqual(feito, {"T1": ("a", "manual")})
        s = self.serie(protocolos=["glioma_rm"], neuro_series=[{"pasta": "y", "uid": "1.3"}],
                       neuro_papeis={"T1": "1.3", "FLAIR": "9.9", "X": "1.3"})
        with patch.object(lote, "_series_do_mesmo_estudo", return_value=s["neuro_series"]):
            self.assertEqual(lote._com_escolhas_da_tela({"series": [s]})[0]["neuro_papeis"], {"T1": "1.3"})
        import radai_queue_state
        self.assertIn("neuro_papeis", radai_queue_state._ESCOLHA)
        self.assertNotIn("neuro_papeis", radai_queue_state.ESCOLHA_PERSISTIDA)


if __name__ == "__main__":
    unittest.main()
