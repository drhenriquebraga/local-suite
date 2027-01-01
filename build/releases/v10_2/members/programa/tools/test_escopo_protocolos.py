"""A seleção da quarta coluna e o destino dos contornos usam o mesmo protocolo."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hn_study_protocol import series, cube, rois, E, OUTPUT
import pydicom
import radai_batch as batch
import radai_modes as modes
import radai_sets as sets


def previa(cod, modalidade="CT", **opcoes):
    dados = {"modo": "perso", "modalidade": modalidade, "protocolos": [cod], **opcoes}
    grupos = batch.previa_da_entrega(dados)["oar"]
    return [{r["chave"] for r in grupos[g]} for g in ("estruturas", "fora")]


class EscopoProtocolos(unittest.TestCase):
    def test_todos_os_presets_visiveis_tem_destinos(self):
        matriz = {
            "cranio": ("optic_chiasm", "heart"), "cabeca_pescoco_simples": ("Lvl_IVa_L", "LNL_UNION"),
            "cabeca_pescoco": ("Lvl_IVa_L", "kidney_left"), "torax": ("heart", "breast_left"),
            "mama": ("heart_ventricle_left", "bag_bowel_oar"),
            "mama_direita": ("liver", "spleen"), "mama_esquerda": ("spleen", "liver"),
            "sbrt_pulmao": ("liver", "kidney_left"), "sbrt_figado": ("liver_segment_8", "anus"),
            "abdome": ("liver_segment_1", "rectum"), "pelve": ("rectum", "heart"),
            "prostata": ("rectum", "heart"),
            "coluna": ("intervertebral_discs", "urinary_bladder"),
            "snc_rm": ("neuro:Brainstem", "liver"), "neuro_completa_rm": ("neuro:CChiasm_L", "liver"),
            "neuro_nucleos_rm": ("neuro:Hippocamp_L", "liver"), "hipocampos_rm": ("neuro:Hippocampus_L", "liver"),
            "quiasma_rm": ("neuro:CChiasm_L", "liver"), "metastases_rm": ("neuro:Metastasis", "liver"),
            "glioma_rm": ("neuro:Brainstem", "liver"), "glioma_pos_rm": ("neuro:Brainstem", "liver"),
            "meningioma_rm": ("neuro:Brainstem", "liver"), "pelve_rm": ("prostate", "heart"), "corpo_rm": ("liver", "breast_left"),
            "coluna_rm": ("vertebrae_T4", "liver"),
            "abdome_rm": ("liver_segment_8", "sacrum"), "anatomia_toracica": ("lung_arteries", "abdominal_cavity"),
        }
        protocolos = [p for p in modes.PROTOCOLOS if not p.get("legado")] + list(modes.PROTOCOLOS_3D)
        self.assertEqual(set(matriz), {p["cod"] for p in protocolos})
        for p in protocolos:
            cod = p["cod"]
            with self.subTest(protocolo=cod):
                opts = {"protocolos": [], "protocolos_3d": [cod]} if cod in modes.PROT_3D_POR_COD else {}
                incluir, recusar = matriz[cod]
                sim, fora = previa(cod, p["modalidade"], oar_fora=[recusar], **opts)
                self.assertIn(incluir, sim)
                self.assertNotIn(recusar, sim | fora)

    def test_estomago_e_duodeno_nunca_saem_sem_o_pancreas(self):
        for cod, destinos in OUTPUT.DESTINOS_DOS_PROTOCOLOS.items():
            if {"stomach", "duodenum"} <= destinos:
                self.assertIn("pancreas", destinos, cod)
        self.assertIn("pancreas", previa("coluna")[0])

    def test_todo_protocolo_com_drenagem_mostra_as_arterias_e_as_veias_somadas(self):
        import radai_pelve
        vasos = {"great_arteries", "great_veins"}
        pecas = {k for c in vasos for k in E.COMPOSTOS[c]}
        with patch.object(radai_pelve, "disponivel", return_value=True):
            for cod in radai_pelve.PERFIS:
                sim = previa(cod)[0]
                self.assertLessEqual(vasos, sim, cod)
                self.assertFalse(pecas & sim, cod)
                self.assertEqual(previa(cod, oar_fora=["great_veins"])[0] & vasos, {"great_arteries"}, "o que se tira na tela continua fora")
            for cod in (radai_pelve.SEM_DRENAGENS, "pelve", "prostata"):
                self.assertFalse(vasos & previa(cod)[0], cod)
        for lados in (["right"], ["left"], ["right", "left"]):
            sim = previa("mama", mama_drenagens=lados)[0]
            self.assertLessEqual(vasos, sim)
            self.assertFalse(pecas & sim)

    def test_mama_completa_e_pedidos_antigos(self):
        import radai_v9_motores as motores
        antigos, _ = previa("torax_mama")
        mama, _ = previa("mama")
        cor = {"heart_ventricle_left"}
        self.assertTrue({"breast_left", "breast_right", "heart", "prv_da"} <= antigos)
        self.assertFalse(antigos & (cor | {"liver"}))
        nodulo, vasos = {"lung_nodules"}, {"lung_arteries", "lung_veins"}
        torax = previa("torax")[0]
        self.assertLessEqual(nodulo, antigos & torax)
        self.assertFalse(vasos & (antigos | torax), "os vasos em volta do nódulo são do SBRT de tórax")
        self.assertLessEqual(nodulo | vasos, previa("sbrt_pulmao")[0])
        self.assertEqual((antigos - {"esophagus_cervical"} - nodulo) | cor | {"liver", "spleen", "stomach"}, mama)
        self.assertNotIn("esophagus_cervical", previa("torax")[0])
        self.assertFalse(cor & previa("mama",tasks={"moose_lv": 0})[0])
        self.assertFalse(cor & previa("torax")[0])
        self.assertNotIn("moose_lv", motores.pedidos({"modo":"auto"}, ["torax"]))
        self.assertIn("moose_lv", motores.pedidos({"modo":"perso","protocolos":["mama"]}, ["torax"]))
        self.assertNotIn("moose_lv", motores.pedidos({"modo":"perso","protocolos":["torax_mama"]}, ["torax"]))
        self.assertNotIn("breasts", modes.tasks_dos_protocolos(["torax"]))
        self.assertIn("breasts", modes.tasks_dos_protocolos(["torax_mama"]))

    def test_prontos_seguem_o_protocolo_de_mama(self):
        import radai_config as config
        exemplos = {p["cod"]: p for p in config.protocolos_padrao_como_proprios() if p.get("exemplo")}
        self.assertEqual(set(exemplos), {"exemplo_mama_direita", "exemplo_mama_esquerda", "exemplo_mama_direita_drenagens",
                                         "exemplo_mama_esquerda_drenagens", "exemplo_neuro_eixo", "exemplo_poupar_hipocampos"})
        self.assertFalse(set(exemplos).intersection(modes.PROT_POR_COD))
        linhas, erro = config.linhas_da_tabela("CT")
        self.assertFalse(erro)
        neuro = exemplos.pop("exemplo_neuro_eixo")
        self.assertEqual(exemplos.pop("exemplo_poupar_hipocampos")["modalidade"], "MR")
        self.assertEqual(len(set(neuro["estruturas"])), 40)
        self.assertTrue(neuro["da_com_coracao"])
        self.assertIn("PRV_DA_ai", neuro["estruturas"])
        self.assertFalse(sets.selecao_do_protocolo(neuro)["recusadas"])
        for cod, p in exemplos.items():
            esquerda = "esquerda" in cod
            salvo, erros = config.conferir_protocolo(p, linhas)
            self.assertFalse(erros)
            self.assertTrue(salvo.get("da_com_coracao", True))
            self.assertEqual("moose_lv" in sets.tasks_do_protocolo(salvo), esquerda)
            self.assertEqual(set(salvo["estruturas"]), set(p["estruturas"]))
            resolucao = sets.selecao_do_protocolo(salvo)
            self.assertFalse(resolucao["recusadas"])
            self.assertEqual("heart_ventricle_left" in resolucao["chaves"], esquerda)
            self.assertNotIn("heart_ventricle_right", resolucao["chaves"])
            self.assertIn("prv_da", resolucao["chaves"])
            self.assertEqual("liver" in resolucao["chaves"], not esquerda)
            self.assertTrue(p["da_com_coracao"])
            self.assertTrue({"Heart_ai", "PRV_DA_ai", "Breast_L_ai", "Breast_R_ai"} <= set(p["estruturas"]))
            self.assertEqual("Ventricle_L_ai" in p["estruturas"], esquerda)
            self.assertNotIn("Ventricle_R_ai", p["estruturas"])
            self.assertEqual("Liver_ai" in p["estruturas"], not esquerda)
            self.assertEqual("Spleen_ai" in p["estruturas"], esquerda)
            self.assertIn("Stomach_ai", p["estruturas"])

    def test_ouvido_interno_apenas_no_pescoco_avancado(self):
        self.assertIn("inner_ear_left", previa("cabeca_pescoco")[0])
        self.assertNotIn("inner_ear_left", previa("cabeca_pescoco_simples")[0])
        auto = OUTPUT.escopo_de_fabrica("auto", "CT", regioes=("cabeca_pescoco",))
        simples = OUTPUT.escopo_de_fabrica("perso", "CT", ("cabeca_pescoco_simples",))
        self.assertEqual(auto, simples)
        self.assertTrue({"oral_cavity","lips","larynx","cochlea_left","Lvl_IVa_L"} <= auto)
        self.assertFalse({"LNL_UNION","inner_ear_left","inner_ear_right"} & auto)

    def test_rm_de_pelve_sem_baco_incidental_e_aviso_de_cobertura(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            series(root / "mr", modality="MR")
            prostata = cube(4,20,20)
            prostata[5:] = False
            mapas = {"total_mr": {"spleen": cube(6,40,40), "prostate": prostata,
                                   "urinary_bladder": cube(9,28,28)}}
            log = []
            saida = OUTPUT.Saida(E, root / "mr", root, "RS_pelve.dcm", tasks=["total_mr"],
                                  versao="teste", suavizar_mm=0, modalidade="MR", log=log.append)
            with patch.object(E, "preparar_full", side_effect=lambda masks, **kw: (dict(masks), {})):
                res = saida.full_e_oar(mapas, modo="perso", regioes=["pelve"], prv_da=False)
            gravadas, _, _ = rois(pydicom.dcmread(res["entregue"]))
            self.assertNotIn(E.nome_clinico("spleen"), gravadas)
            self.assertIn(E.nome_clinico("prostate"), gravadas)
            self.assertTrue(any("apenas 1 plano(s)" in msg for msg in log))

    def test_fila_sem_lista_de_marcadas_e_exclusao_manual(self):
        opcoes = {"tasks": {"trunk_cavities": 1, "breasts": 1}, "oar_fora": ["heart", "anus"]}
        sim, fora = previa("torax_mama", **opcoes)
        self.assertIn("heart", fora)
        self.assertNotIn("anus", sim | fora)
        self.assertNotIn("abdominal_cavity", sim | fora)
        e = batch.escolha_da_serie(dict(modo="perso", modalidade="CT", protocolos=["torax_mama"], **opcoes))
        self.assertNotIn("gallbladder", batch.destinos_do_esforco(e))
        self.assertTrue(batch.so_pericardio_na_serie(e, {"torax", "abdome"}))

    def test_tarefa_marcada_a_mao_e_full(self):
        opcoes = dict(personalizado_derivado=True, origem_personalizada={"protocolos": ["torax_mama"]},
                      tasks={"trunk_cavities": 1}, tasks_marcadas=["trunk_cavities"])
        sim, _ = previa("torax_mama", **opcoes)
        self.assertIn("abdominal_cavity", sim)
        self.assertNotIn("urinary_bladder", sim)
        full, _ = previa("torax_mama", anatomia_geral_full=True)
        self.assertEqual(full, previa("torax_mama")[0])
        dados = {"modo": "perso", "modalidade": "CT", "protocolos": ["torax_mama"],
                 "comparacao": {"ts": 1}}
        r = batch.previa_da_entrega(dados)
        self.assertFalse([a for a in r["arquivos"] if a.get("cod") == "ts"])
        no_study = {e["chave"] for e in r["oar"]["estruturas"]}
        self.assertFalse({"urinary_bladder", "ts:urinary_bladder"} & no_study)

    def test_protocolo_da_estacao_pode_incluir_todas_as_estruturas_reservadas(self):
        p = {"estruturas": list(sets.SO_NOS_SBRT | {"heart"}), "modalidade": "CT"}
        with patch.object(batch, "protocolo_proprio_da_escolha", return_value=p):
            sim, _ = previa(None, protocolos=[], protocolo_proprio="estacao")
        self.assertTrue(sets.SO_NOS_SBRT <= sim)
        e = batch.escolha_da_serie(dict(modo="perso", modalidade="CT", protocolo_proprio="estacao"))
        self.assertFalse(batch.so_pericardio_na_serie(e, {"torax", "abdome"}, p))

    def test_gravador_rele_dicom_com_bexiga_incidental(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            series(root / "tc")
            mapas = {"total_v3": {"esophagus": cube(5, 20, 20),
                                  "urinary_bladder": cube(5, 40, 40)}}
            saida = OUTPUT.Saida(E, root / "tc", root, "RS_RadAI_20200101_12345678.dcm",
                                 tasks=["total_v3"], versao="teste", suavizar_mm=0, modalidade="CT")
            with patch.object(E, "preparar_full", side_effect=lambda masks, **kw: (dict(masks), {})) as preparo:
                res = saida.full_e_oar(mapas, modo="perso", protocolos=["torax_mama"],
                                       regioes=["torax", "pelve"], prv_da=False)
            self.assertNotIn("urinary_bladder", preparo.call_args.kwargs["para"])
            gravadas, _, _ = rois(pydicom.dcmread(res["entregue"]))
            self.assertEqual(gravadas, {E.nome_clinico("esophagus")})


if __name__ == "__main__":
    unittest.main()
