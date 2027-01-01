"""Grupos da lista e modos do 3D do Estudo de caso, conferidos pelas chaves que os motores entregam de verdade."""
import json
import os
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import _cleanup

os.environ.setdefault("RADAI_CALIB_DIR", _cleanup.temporaria("radai_estudo_modos_"))
import engine
import radai_estudo_cardiaco
import radai_estudo_modos as modos
import radai_recon3d

SYNTHSEG = ["%s_%s" % (lado, parte) for lado in ("left", "right") for parte in (
    "cerebral_white_matter", "cerebral_cortex", "lateral_ventricle", "inferior_lateral_ventricle", "cerebellum_white_matter",
    "cerebellum_cortex", "thalamus", "caudate", "putamen", "pallidum", "hippocampus", "amygdala", "accumbens_area",
    "ventral_DC")] + ["3rd_ventricle", "4th_ventricle", "brain-stem", "CSF"]
# GUARDA: fora do estudo por decisão clínica: dente a dente não entra.
SEM_ESTUDO = ("teeth",)
CORACAO = [modos.CORACAO + k for _roi, k, _nome, _cor in radai_estudo_cardiaco.ESTRUTURAS] + [modos.LINHA_DA]
TORAX = ["Skin", "ribs_left", "ribs_right", "sternum", "costal_cartilages", "lung_left", "lung_right", "heart", "pericardium",
         "great_arteries", "great_veins", "lung_arteries", "lung_veins", "liver", "vertebrae_thoracic", "prv_da"] + CORACAO


def modo(chaves, codigo):
    return next(m for m in modos.regras(chaves)["modos"] if m["codigo"] == codigo)


class Grupos(unittest.TestCase):
    def test_toda_chave_dos_motores_tem_grupo_escrito_na_tabela(self):
        classes = json.loads((RAIZ / "app/radai_task_classes.json").read_text(encoding="utf-8"))["classes"]
        nomes = json.loads((RAIZ / "app/data/nomes_anatomicos.json").read_text(encoding="utf-8"))["nomes"]
        chaves = set(nomes) | set(engine.TS_MAP) | set(engine.COMPOSTOS) | set(engine.DERIVADAS) | set(SYNTHSEG)
        chaves.update(c for t, lista in classes.items() if t not in SEM_ESTUDO for c in lista)
        self.assertGreater(len(chaves), 400)
        self.assertEqual([], sorted(c for c in chaves if modos._canonica(c) not in modos._GRUPO_DE))

    def test_cada_chave_mora_num_grupo_so(self):
        todas = [c for _cod, _nome, chaves in modos.GRUPOS for c in chaves]
        self.assertEqual(len(todas), len(set(todas)))
        self.assertEqual(21, len(modos.GRUPOS))

    def test_grupo_de_chave_conhecida_desconhecida_e_do_coracao(self):
        for chave, grupo in (("iliac_crest_left", "ossos"), ("iliac_artery_left", "vasos"), ("LN_IliacCom_L", "cadeias"),
                             ("Lvl_II_L", "niveis"), ("left_thalamus", "nucleos"), ("brain-stem", "tronco"),
                             ("lung_nodules", "achados"), ("small_bowel", "visceras"), ("coracao:aorta", "coracao"),
                             ("estrutura_nova", modos.RESERVA)):
            self.assertEqual(grupo, modos.grupo(chave), chave)

    def test_uma_estrutura_de_cada_grupo(self):
        exemplos = dict(vasos="common_carotid_artery_left", coracao="heart", pulmoes="trachea", nervoso="spinal_cord", nucleos="left_putamen",
                        limbico="right_amygdala", ventriculos="3rd_ventricle", tronco="left_cerebellum_cortex",
                        hemisferios="left_cerebral_cortex", orbita="optic_chiasm", glandulas="parotid_gland_left", niveis="Lvl_Ia",
                        visceras="liver", pelve="prostate", cadeias="LN_Presacral", drenagens_mama="LN_Ax_L2_R", ossos="rib_left_3", coluna="sacrum",
                        musculos="gluteus_maximus_left", achados="liver_lesions", pele="Skin")
        self.assertEqual([cod for cod, _nome, _c in modos.GRUPOS], list(exemplos))
        self.assertEqual(exemplos, {modos.grupo(c): c for c in exemplos.values()})

    def test_lista_vem_na_ordem_e_so_com_grupo_que_tem_estrutura(self):
        r = modos.regras(["Skin", "sternum", "aorta", "heart"])
        self.assertEqual(["vasos", "coracao", "ossos", "pele"], [g["codigo"] for g in r["grupos"]])
        self.assertEqual(["aorta"], r["grupos"][0]["chaves"])


class Vasos(unittest.TestCase):
    def test_crista_iliaca_e_cadeia_iliaca_nao_sao_vaso(self):
        for nome in ("iliac_crest_left", "IliacCrest_L", "LN_IliacCom_L", "LN_IliacExt_R_ai", "Musc_Iliops_L", "iliacus_left",
                     "Linfonodo_Iliaco_D", "Iliac LN", "Osso_Iliaco_L"):
            self.assertFalse(radai_recon3d.e_vaso(nome), nome)

    def test_vaso_iliaco_com_nome_do_usuario_continua_vaso(self):
        for nome in ("Vasos_Iliacos_L", "VASOS ILIACOS", "ILIACA EXTERNA D", "IliacArt_L", "CommonIliac_L", "Iliac_Ext_R",
                     "A_Iliac_L_ai", "V_Iliac_R_ai"):
            self.assertTrue(radai_recon3d.e_vaso(nome), nome)

    def test_todo_vaso_da_tabela_e_vaso_no_3d(self):
        for chave in next(c for cod, _nome, c in modos.GRUPOS if cod == "vasos"):
            self.assertTrue(radai_recon3d.e_vaso(chave), chave)
            self.assertTrue(radai_recon3d.e_vaso(engine.TG263.get(chave, chave) + "_ai"), chave)


class Modos(unittest.TestCase):
    def confere(self, codigo, **esperado):
        alfa = modo(TORAX, codigo)["opacidades"]
        self.assertEqual(set(TORAX), set(alfa))
        for chave, valor in esperado.items():
            self.assertAlmostEqual(valor, alfa[chave], msg="%s · %s" % (codigo, chave))

    def test_tabela_inteira_estrutura_por_estrutura(self):
        dois = lambda texto: {c.replace("*", lado) for c in texto.split() for lado in ("left", "right")}
        ocultas = dois("""pericardium mediastinum thoracic_cavity abdominal_cavity head ChestWall_L ChestWall_R breast breast_*
            subcutaneous_fat visceral_fat skeletal_muscle subarachnoid_space CSF lung_airways_wall prv_da atrial_appendage_left
            heart_myocardium heart_ventricle_* heart_atrium_* *_cerebral_white_matter *_cerebellum_white_matter""")
        cascas = {"casca_esquerda", "casca_direita"}
        gradil = {"rib_%s_%d" % (l, n) for l in ("left", "right") for n in range(1, 13)} | dois("ribs_* sternum costal_cartilages")
        pulmao = dois("lungs lung lung_* lung_pleural lung_upper_lobe_* lung_middle_lobe_right lung_lower_lobe_*")
        coracao = {"heart", "heart_model"}
        arterias = dois("""great_arteries aorta brachiocephalic_trunk carotids carotid_artery_* common_carotid_artery_*
            internal_carotid_artery_* subclavian_artery_* iliac_artery_* pulmonary_artery""")
        veias = dois("""great_veins brachiocephalic_vein_* internal_jugular_vein_* superior_vena_cava inferior_vena_cava
            portal_vein_and_splenic_vein iliac_vena_* pulmonary_vein venous_sinuses""")
        neuro = dois("""*_thalamus *_caudate *_putamen *_pallidum *_accumbens_area *_ventral_DC thalamus thalamus_* globus_pallidus
            caudate_nucleus lentiform_nucleus *_hippocampus *_amygdala hippocampus_* amygdala_* *_lateral_ventricle
            *_inferior_lateral_ventricle 3rd_ventricle 4th_ventricle ventricular_system ventricle brain_ventricles
            ventricle_temporal_horn_* ventricle_trigone_* septum_pellucidum brain-stem brainstem brain_brainstem cerebellum
            brain_cerebellum""")
        esperado = {
            "anatomia": (1, {.05: {"Skin"}, .16: gradil, .09: pulmao, 0: ocultas | cascas}),
            "vascular": (.10, {.035: {"Skin"}, .07: pulmao, .20: coracao, 0: ocultas | cascas,
                               1: arterias | veias | {"lung_arteries", "lung_veins"}}),
            "cardiaco": (0, {.20: arterias, .16: veias, .05: gradil}),
            "neuro": (0, {1: neuro, .30: dois("*_cerebellum_cortex"), .13: cascas})}
        for m in modos.MODOS:
            resto, valores = esperado[m["codigo"]]
            certo = {c: v for v, chaves in valores.items() for c in chaves}
            self.assertEqual(set(), certo.keys() - modos._GRUPO_DE.keys())
            saiu = {c: modos._opacidades(m, {c: c}, {})[c] for c in modos._GRUPO_DE}
            self.assertEqual({}, {c: (v, certo.get(c, resto)) for c, v in saiu.items() if v != certo.get(c, resto)}, m["codigo"])

    def test_lesao_do_figado_aparece_atraves_dele(self):
        for lesao in ("liver_lesions", "liver_lesions_mr"):
            alfa = modo(["liver_segment_1", "liver_segment_8", "spleen", lesao], "anatomia")["opacidades"]
            self.assertEqual([.1, .1, 1, 1], list(alfa.values()))
            self.assertEqual([.1, 1], list(modo(["liver", lesao], "anatomia")["opacidades"].values()))
        self.assertEqual([1, 1], list(modo(["liver", "lung_nodules"], "anatomia")["opacidades"].values()))

    def test_tronco_pulmonar_do_coracao_cobre_a_falta_da_arvore(self):
        tronco = "coracao:pulmonary_artery"
        sem = [c for c in TORAX if c != "lung_arteries"]
        self.assertEqual([1, 0], [modo(c, "vascular")["opacidades"][tronco] for c in (sem, TORAX)])
        self.assertEqual([0, 1], [modo(sem, m)["opacidades"][tronco] for m in ("anatomia", "cardiaco")])

    def test_anatomia(self):
        self.confere("anatomia", Skin=.05, ribs_left=.16, sternum=.16, costal_cartilages=.16, lung_left=.09, heart=1,
                     great_arteries=1, great_veins=1, liver=1, vertebrae_thoracic=1, prv_da=0, pericardium=0,
                     **{modos.LINHA_DA: 0, "coracao:heart_ventricle_left": 0, "coracao:heart_myocardium": 0})

    def test_vascular(self):
        self.confere("vascular", Skin=.035, ribs_left=.10, sternum=.10, lung_left=.07, heart=.20, great_arteries=1,
                     great_veins=1, lung_arteries=1, lung_veins=1, liver=.10, vertebrae_thoracic=.10, prv_da=0,
                     **{modos.LINHA_DA: 1, "coracao:heart_ventricle_left": 0, "coracao:heart_myocardium": 0, "coracao:aorta": 0})

    def test_cardiaco(self):
        self.confere("cardiaco", Skin=0, ribs_left=.05, sternum=.05, lung_left=0, heart=0, great_arteries=.20, great_veins=.16,
                     liver=0, vertebrae_thoracic=0, prv_da=0,
                     **{modos.LINHA_DA: 1, "coracao:heart_ventricle_left": 1, "coracao:heart_myocardium": .34, "coracao:aorta": 1,
                        "coracao:pulmonary_artery": 1})

    def test_neuro(self):
        alfa = modo(SYNTHSEG + ["casca_esquerda", "casca_direita", "Skin"], "neuro")["opacidades"]
        for chave, valor in (("left_thalamus", 1), ("right_amygdala", 1), ("3rd_ventricle", 1), ("brain-stem", 1), ("Skin", 0),
                             ("left_cerebellum_cortex", .30), ("left_cerebral_cortex", 0), ("left_cerebral_white_matter", 0),
                             ("casca_esquerda", .13), ("CSF", 0)):
            self.assertAlmostEqual(valor, alfa[chave], msg=chave)
        anatomia = modo(SYNTHSEG + ["casca_esquerda"], "anatomia")["opacidades"]
        self.assertEqual([1, 0, 1, 0], [anatomia[c] for c in ("left_cerebral_cortex", "left_cerebral_white_matter",
                                                               "left_cerebellum_cortex", "casca_esquerda")])

    def test_recuo_camera_e_borda(self):
        r = {m["codigo"]: m for m in modos.regras(TORAX + SYNTHSEG)["modos"]}
        self.assertEqual({"anatomia": .10, "vascular": .22, "cardiaco": .16, "neuro": .16}, {c: m["recuo"] for c, m in r.items()})
        self.assertEqual(["vascular"], [c for c, m in r.items() if m["borda"]])
        self.assertEqual({"anatomia": (-20, 8), "vascular": (-20, 6), "cardiaco": (-35, 12), "neuro": (-38, 16)},
                         {c: (m["camera"]["lao"], m["camera"]["cra"]) for c, m in r.items()})
        self.assertEqual([[], []], [r[c]["camera"]["foco"] for c in ("anatomia", "vascular")])
        self.assertEqual(["casca_direita"], modo(SYNTHSEG + ["casca_direita"], "neuro")["camera"]["foco"])
        self.assertIn("coracao:heart_ventricle_left", r["cardiaco"]["camera"]["foco"])
        self.assertNotIn(modos.LINHA_DA, r["cardiaco"]["camera"]["foco"])

    def test_vascular_fora_do_torax_sai_da_chave(self):
        alfa = modo(["internal_carotid_artery_left", "iliac_vena_right", "portal_vein_and_splenic_vein", "iliac_crest_left",
                     "mandible", "Lvl_II_L"], "vascular")["opacidades"]
        self.assertEqual([1, 1, 1, .1, .1, .1], list(alfa.values()))

    def test_uniao_e_parte_nunca_aparecem_juntas(self):
        unioes = modos._unioes()
        self.assertGreater(len(unioes), 30)
        for uniao, partes in unioes.items():
            for parte in partes:
                for m in modos.regras([uniao, parte])["modos"]:
                    alfa = m["opacidades"]
                    self.assertFalse(alfa and alfa[uniao] and alfa[parte], "%s: %s com %s" % (m["codigo"], uniao, parte))
        for dentro, fora in (("heart_model", "heart"), ("trachea", "lung_airways"), ("psoas_major_left", "iliopsoas_left"),
                             ("iliac_crest_right", "hip_right"), ("eye_lens_left", "eyeball_left"), ("vertebrae_S1", "sacrum"),
                             ("carotids", "great_arteries"), ("brain_brainstem", "brain"), ("hard_palate", "skull"),
                             ("bag_bowel_oar", "bag_bowel"), ("LNL_PELVIS", "PELVIS_UNION"), ("LNL_PELVIS_F", "PelvisUnion_F")):
            self.assertEqual({dentro: 0, fora: 1}, modo([dentro, fora], "anatomia")["opacidades"])
            self.assertEqual({dentro: 1}, modo([dentro], "anatomia")["opacidades"])
        self.assertEqual({"liver": 0, "liver_segment_1": 1}, modo(["liver", "liver_segment_1"], "anatomia")["opacidades"])
        self.assertEqual({"liver": 1}, modo(["liver"], "anatomia")["opacidades"])

    def test_modos_que_o_caso_tem_e_o_de_abertura(self):
        self.assertEqual(["anatomia"], modos.modos_do_caso(["liver", "iliac_crest_left"]))
        self.assertEqual(["anatomia", "vascular"], modos.modos_do_caso(["aorta"]))
        self.assertEqual(["anatomia", "vascular", "cardiaco"], modos.modos_do_caso(TORAX))
        self.assertEqual(["anatomia", "neuro"], modos.modos_do_caso(SYNTHSEG))
        self.assertEqual(["anatomia"], modos.modos_do_caso([modos.LINHA_DA, "brain"]))
        self.assertEqual("neuro", modos.regras(SYNTHSEG)["abre"])
        self.assertEqual("anatomia", modos.regras(TORAX)["abre"])

    def test_modo_ausente_diz_por_que_e_nao_traz_opacidade(self):
        r = {m["codigo"]: m for m in modos.regras(["liver"])["modos"]}
        self.assertEqual((True, ""), (r["anatomia"]["tem"], r["anatomia"]["falta"]))
        for codigo in ("vascular", "cardiaco", "neuro"):
            self.assertFalse(r[codigo]["tem"])
            self.assertEqual({}, r[codigo]["opacidades"])
        self.assertEqual(["", "Sem vasos contornados neste caso", "Sem câmaras do coração neste caso", "Precisa de RM de crânio em T1"],
                         [m["falta"] for m in r.values()])


if __name__ == "__main__":
    unittest.main()
