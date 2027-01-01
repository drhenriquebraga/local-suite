"""Rotas clínicas 9.0: prévia, entrada do gravador e DICOM relido."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hn_study_protocol import E, OUTPUT, cube, series, rois, np, pydicom
from test_escopo_protocolos import previa
from radai_geom import Grade
import radai_modes as md
import radai_v9_motores as motores


class Clinica9(unittest.TestCase):
    def test_auto_e_simples_destinos_reais_nos_seis_esforcos(self):
        from unittest.mock import patch
        import radai_batch as lote
        from radai_velocidade_tc import NIVEIS
        regioes = ("cabeca_pescoco",)
        tasks = (md.base_de("CT"),) + lote.tasks_depois_da_base("auto", regioes)
        self.assertTrue({"head_glands_cavities", "headneck_bones_vessels",
                         "total_v3", "cubero_hn", "cads_558"} == set(tasks))
        nomes = {"trachea", "thyroid_gland", "Lvl_II_L", "parotid_gland_left", "parotid_gland_right",
                 "lips", "oral_cavity", "tmj_left", "tmj_right", "mandible", "larynx",
                 "pharyngeal_constrictor_superior", "pharyngeal_constrictor_middle",
                 "pharyngeal_constrictor_inferior", "submandibular_gland_left", "submandibular_gland_right",
                 "cochlea_left", "cochlea_right", "optic_chiasm", "esophagus_cervical"}
        class PlanoObtido(Exception):
            pass
        def conferir(masks, *, para, **opcoes):
            raise PlanoObtido(frozenset(para))
        cruas = {"total_v3": {"brain": cube(5, 30, 30)}}
        destinos = []
        with tempfile.TemporaryDirectory() as tmp, patch.object(E, "preparar_full", conferir):
            root = Path(tmp)
            series(root / "tc")
            for esforco, (mm, _) in NIVEIS.items():
                for modo, protocolos in (("auto", ()), ("perso", ("cabeca_pescoco_simples",))):
                    with self.subTest(esforco=esforco, modo=modo):
                        escolha = lote.escolha_da_serie(dict(modo=modo, modalidade="CT",
                                                           protocolos=protocolos, esforco=esforco))
                        self.assertEqual(escolha["esforco"], esforco)
                        if modo == "perso":
                            self.assertEqual(set(lote.tasks_do_perso(escolha)), set(tasks))
                            self.assertTrue(all(lote.motores_do_perso(escolha)[m] for m in ("hnlnl", "cranio_ct")))
                        else:
                            auto, decisao = lote.motores_do_auto_pela_base(
                                {"regioes":regioes, "pescoco":(True,"TC com pescoço")}, "CT")
                            self.assertEqual({k for k,v in auto.items() if v}, {"hnlnl", "cranio_ct"})
                            self.assertTrue(decisao["rodam"])
                        writer = OUTPUT.Saida(E, root/"tc", root, "RS.dcm", modalidade="CT", tasks=tasks)
                        with self.assertRaises(PlanoObtido) as visto:
                            writer.full_e_oar(cruas, modo=modo, protocolos=protocolos, regioes=regioes,
                                              cervicais={"Lvl_II_L": cube(4,13,12)},
                                              esforco=esforco, base_tc_mm=mm, prv_da=False)
                        destino = visto.exception.args[0]
                        self.assertTrue(nomes <= destino, nomes - destino)
                        self.assertFalse({"inner_ear_left", "inner_ear_right", "heart"} & destino)
                        destinos.append(destino)
        self.assertEqual(len(destinos), 12)
        self.assertEqual(len(set(destinos)), 1)
        pedido = lote.escolha_da_serie({"modo":"perso", "modalidade":"CT",
                                       "protocolos":["cabeca_pescoco_simples"], "tasks":{"trunk_cavities":1}})
        self.assertIn("trunk_cavities", lote.tasks_do_perso(pedido))

    def test_musculos_avancado_avulsa_e_full(self):
        import radai_batch as lote
        import radai_v9_ts as ts
        from radai_hnlnl import ESCALENOS, MUSCULOS_STUDY_AVANCADO
        task = "headneck_muscles"
        simples = {"modo": "perso", "protocolos": ["cabeca_pescoco_simples"]}
        avancado = dict(simples, protocolos=["cabeca_pescoco"])
        completas = "musculos_completos"
        omitidos = sorted(MUSCULOS_STUDY_AVANCADO)
        for pedido, ligada, perfil in (
                (simples, False, None),
                (dict(simples, anatomia_geral_full=True), False, None),
                (dict(simples, tasks={task: 1}, tasks_marcadas=[]), False, None),
                (dict(simples, tasks={task: 1}, tasks_marcadas=[task]), True, None),
                (dict(simples, tasks={task: 1}), True, None),
                (avancado, True, completas),
                (dict(avancado, tasks={"hnlnl": 0}, oar_fora=["Parotid_L_ai", "Parotid_R_ai"]), True, completas),
                (dict(avancado, oar_fora=list(ESCALENOS)), True, "musculos_p1"),
                (dict(avancado, oar_fora=omitidos), True, "musculos_dispensados"),
                (dict(avancado, oar_fora=omitidos, tasks_marcadas=[task], tasks={task: 1}), True, completas),
                (dict(avancado, tasks={task: 0}), False, None),
                (dict(avancado, oar_fora=omitidos, anatomia_geral_full=True), True, completas)):
            with self.subTest(pedido=pedido):
                escolha = lote.escolha_da_serie(pedido)
                active = task in lote.tasks_do_perso(escolha)
                self.assertEqual(active, ligada)
                grupos = ts.perfil(escolha, (), task) if active else ()
                self.assertEqual(grupos[0][0] if grupos else None, perfil)

    def test_datasets_do_avancado_no_despacho(self):
        from unittest.mock import patch
        import radai_v9_ts as ts
        from radai_hnlnl import ESCALENOS, MUSCULOS_STUDY_AVANCADO

        task = "headneck_muscles"
        for omitidos, redes in (([], "Dataset778 + Dataset779"), (list(ESCALENOS), "Dataset778"),
                               (sorted(MUSCULOS_STUDY_AVANCADO), None)):
            with self.subTest(omitidos=omitidos):
                pedido = dict(modo="perso", protocolos=["cabeca_pescoco"], oar_fora=omitidos)
                chamadas, log = [], []
                def rodar(ref, t, device, jid, **kw):
                    chamadas.append(kw)
                    return {}
                with patch.object(E, "_log", side_effect=lambda jid, txt: log.append(txt)):
                    saida = E.rodar_tasks(None, [task], "cpu", None, rodar=rodar, portao=False,
                                         perfil_v9=lambda t: ts.perfil(pedido, (), t))
                self.assertFalse(saida["falharam"])
                if redes is None:
                    self.assertEqual(chamadas, [])
                    self.assertEqual([k["task"] for k in saida["puladas"]], [task])
                else:
                    self.assertEqual(len(chamadas), 1)
                    self.assertNotIn("caixa", chamadas[0])
                    self.assertEqual(chamadas[0].get("v9_parte1", False), redes == "Dataset778")
                    self.assertTrue(any(redes + ", localizador nativo" in linha for linha in log), log)

    def test_uniao_cervical_independente_das_dez_rois(self):
        from types import SimpleNamespace
        import radai_hnlnl as hn
        volume = np.ones((3, 4, 5), bool)
        musculo = np.zeros_like(volume)
        osso = np.zeros_like(volume)
        musculo[0, 1, 2] = osso[2, 3, 4] = True
        mascaras = {"posterior_scalene_left": musculo, "mandible": osso}
        grade = SimpleNamespace(spacing=(1, 1, 1))
        for descontar in (True, False):
            acabamento = hn.acabamento_da_uniao_sem_a_clavicula({}, descontar_escalenos=descontar)
            resultado, descricao, _ = acabamento("LNL_UNION", volume, mascaras, grade)
            self.assertFalse(resultado[2, 3, 4])
            self.assertEqual(resultado[0, 1, 2], not descontar)
            self.assertEqual("escalenos" in descricao, descontar)

    def test_parotidas_em_protocolos_salvos_e_previa(self):
        import radai_batch as lote
        import radai_sets as sets
        for chave in ("parotid_lnl_left", "parotid_gland_left", "Parotid_L_ai"):
            with self.subTest(chave=chave):
                self.assertEqual(sets.tasks_de_estruturas([chave]), ("cubero_hn",))
                self.assertEqual(sets.motores_de_estruturas([chave]), ())
                s = sets.selecao_do_protocolo(dict(estruturas=[chave], modalidade="CT"))
                self.assertEqual(s["chaves"], ["parotid_gland_left"])
                ativas, ocultas = lote.estruturas_do_oar_possiveis(
                    "perso", ["cubero_hn"], oar_fora=[chave])
                self.assertIn("parotid_gland_left", {r["chave"] for r in ocultas})
                self.assertIn("parotid_gland_right", {r["chave"] for r in ativas})
        ativas, _ = lote.estruturas_do_oar_possiveis(
            "perso", ["head_glands_cavities", "headneck_muscles", "hnlnl"])
        self.assertFalse(any(r["nome"].startswith("Parotid_") for r in ativas))
        for nome, task in (("Parotid_L_cub", "cubero_hn"), ("Parotid_L_558", "cads_558"),
                           ("Parotid_L_ts", "head_glands_cavities")):
            self.assertEqual(sets.tasks_de_estruturas([nome]), (task,))

    def test_comparacoes_laterais_avulsas_e_full_na_previa(self):
        import radai_batch as lote
        tasks = ["head_glands_cavities", "cubero_hn", "cads_558"]
        pedido = dict(modalidade="CT", modo="perso", protocolos=["cabeca_pescoco_simples"],
                      tasks=dict.fromkeys(tasks, 1), tasks_marcadas=tasks)
        esperados = {"Parotid_%s_%s" % (lado, fonte)
                     for lado in ("L", "R") for fonte in ("ai", "cub", "558", "ts")}
        for full in (False, True):
            resposta = lote.previa_da_entrega(dict(pedido, anatomia_geral_full=full))
            nomes = [r["nome"] for r in resposta["oar"]["estruturas"] if r["nome"].startswith("Parotid_")]
            self.assertCountEqual(nomes, esperados)

    def test_matriz_dos_protocolos_e_modelos(self):
        comuns = {"cochlea_left", "cochlea_right", "larynx", "oral_cavity", "lips", "tmj_left",
                  "tmj_right", "brain_brainstem", "optic_chiasm", "esophagus_cervical"}
        for p in ("cabeca_pescoco_simples", "cabeca_pescoco"):
            ativas = set(md.PROT_POR_COD[p]["tasks"])
            self.assertTrue({"cubero_hn", "cads_558"} <= ativas)
            self.assertEqual("headneck_muscles" in ativas, p == "cabeca_pescoco")
            self.assertFalse(ativas & {"head_muscles", "craniofacial_structures"})
            nomes = previa(p)[0]
            self.assertTrue(comuns <= nomes, comuns - nomes)
            self.assertEqual("inner_ear_left" in nomes, p == "cabeca_pescoco")
        self.assertNotIn("cads_556_prostate", md.tasks_da_topografia(["pelve"]))
        self.assertFalse("craniofacial_structures" in md.tasks_da_topografia(["cranio"]))
        for task in ("cubero_hn", "cads_558"):
            nomes = [E.nome_clinico(k) for k in OUTPUT.rotulos_da_task_marcada(task)]
            self.assertEqual(len(set(nomes)), len(nomes))
            self.assertTrue(all(len(n) <= 16 for n in nomes))
            self.assertEqual(len(nomes), len(motores.estruturas(task)))
        self.assertEqual(E.nome_clinico("carotid_artery_left@558"), "A_Carotid_L_558")
        self.assertEqual(E.nome_clinico("submandibular_gland_left@cub"), "Glnd_Subm_L_cub")

    def test_esofago_em_todas_as_ordens(self):
        es = np.zeros((13, 12, 14), bool)
        es[2:11, 4:7, 4:7] = True
        osso = np.zeros_like(es)
        osso[2:6, 1:4, 1:4] = True
        osso[11, 1, 1] = True
        for eixo in range(3):
            for sinal in (1, -1):
                transform = lambda m: np.swapaxes(m[::sinal], 0, eixo)
                sentidos = ["sup" if sinal == 1 else "inf", "post", "esq"]
                sentidos[0], sentidos[eixo] = sentidos[eixo], sentidos[0]
                grade = Grade((2., 2., 2.), sentidos)
                vezes = E.partir_esofago_na_furcula(transform(es), transform(osso), grade)
                baixo, alto = (np.asarray(m) for m in vezes)
                esperado = es.copy()
                esperado[:6] = False
                np.testing.assert_array_equal(alto, transform(esperado))
                np.testing.assert_array_equal(baixo | alto, transform(es))
                self.assertFalse((baixo & alto).any())
        osso[4:, 1:4, 1:4] = True
        self.assertIsNone(E.partir_esofago_na_furcula(es, osso, Grade((2., 2., 2.))))

    def test_destinos_sem_colisao_e_publicacao_em_ordem(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            series(root / "tc")
            mapas = {"total_v3": {"esophagus": cube(4, 28, 26) | cube(8, 28, 26),
                                  "sternum": cube(3, 15, 22)}}
            writer = OUTPUT.Saida(E, root/"tc", root, "RS_RadAI_001.dcm", modalidade="CT",
                                  tasks=list(mapas), suavizar_mm=0)
            publicados = []
            publicar = writer._publicar_entrega
            def registrar(rt, destino, propostas):
                r = publicar(rt, destino, propostas)
                publicados.append((destino, set(r)))
                return r
            writer._publicar_entrega = registrar
            r = writer.full_e_oar(mapas, modo="perso", protocolos=["torax_mama"],
                                  regioes=["torax"], anatomia_geral_full=True,
                                  prv_da=False)
            self.assertEqual([a for a, _ in publicados], [r["oar"], r["full"]])
            ds = pydicom.dcmread(r["oar"])
            nomes, contornos, _ = rois(ds)
            self.assertIn("Esophagus_ai", nomes)
            self.assertNotIn("Esophagus_C_ai", nomes)
            identificadores = lambda n: {str(c.ContourImageSequence[0].ReferencedSOPInstanceUID)
                                        for c in contornos[n].ContourSequence}
            self.assertEqual(len(identificadores("Esophagus_ai")), 8)
            completo = pydicom.dcmread(r["full"])
            self.assertNotEqual(ds.SOPInstanceUID, completo.SOPInstanceUID)
            nomes_full, contornos_full, _ = rois(completo)
            self.assertTrue(nomes <= nomes_full)
            self.assertEqual(len({r.ROINumber for r in completo.StructureSetROISequence}), len(nomes_full))
            for nome in nomes:
                self.assertEqual(contornos[nome].ContourSequence, contornos_full[nome].ContourSequence)

    def test_esofago_cervical_so_com_pescoco(self):
        ex = OUTPUT.exclusoes_do_contexto_study
        self.assertIn("esophagus_cervical", ex("perso", "CT", ["torax_mama"], ()))
        self.assertIn("esophagus_cervical", ex("perso", "CT", ["sbrt_pulmao"], ()))
        self.assertIn("esophagus_cervical", ex("auto", "CT", (), ("torax",)))
        self.assertNotIn("esophagus_cervical", ex("auto", "CT", (), ("torax", "cabeca_pescoco")))
        self.assertNotIn("esophagus_cervical", ex("perso", "CT", ["torax_mama", "cabeca_pescoco_simples"], ()))
        self.assertNotIn("esophagus_cervical", ex("perso", "CT", ["cabeca_pescoco"], ()))
        self.assertNotIn("esophagus_cervical", ex("perso", "CT", ["torax_mama"], (), full=True))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            series(root / "tc")
            mapas = {"total_v3": {"esophagus": cube(4, 28, 26) | cube(8, 28, 26),
                                  "sternum": cube(3, 15, 22)}}
            writer = OUTPUT.Saida(E, root/"tc", root, "RS_RadAI_001.dcm", modalidade="CT",
                                  tasks=list(mapas), suavizar_mm=0)
            r = writer.full_e_oar(mapas, modo="perso", protocolos=["cabeca_pescoco_simples", "torax_mama"],
                                  regioes=["torax"], prv_da=False)
            nomes, contornos, _ = rois(pydicom.dcmread(r["oar"]))
            self.assertTrue({"Esophagus_C_ai", "Esophagus_ai"} <= nomes)
            ids = lambda n: {str(c.ContourImageSequence[0].ReferencedSOPInstanceUID)
                             for c in contornos[n].ContourSequence}
            self.assertFalse(ids("Esophagus_ai") & ids("Esophagus_C_ai"))

    def test_prostata_sem_recorte_so_se_marcada(self):
        import radai_batch as lote
        from unittest.mock import patch
        with patch.object(motores, "CAIXA_DA_VESICULA", None):
            self.assertNotIn("cads_556_prostate", md.tasks_dos_protocolos(["prostata"]))
            self.assertNotIn("seminal_vesicles", previa("prostata")[0])
            serie = {"modo":"perso", "modalidade":"CT", "protocolos":["prostata"]}
            self.assertNotIn("cads_556_prostate", lote.tasks_do_perso(lote.escolha_da_serie(serie)))
            pedido = lote.escolha_da_serie(dict(serie, tasks={"cads_556_prostate":1}))
            self.assertIn("cads_556_prostate", lote.tasks_do_perso(pedido))
            self.assertIn("cads_556_prostate", pedido["tasks_marcadas"])
            destinos = OUTPUT.escopo_de_fabrica("perso", "CT", ["prostata"], (), marcadas={"cads_556_prostate"})
            self.assertIn("seminal_vesicles", destinos)

    def test_vesiculas_ativadas_so_na_prostata_e_sem_custo_ao_excluir(self):
        from unittest.mock import patch
        import SimpleITK as sitk
        task = "cads_556_prostate"
        p = {"modo": "perso", "modalidade": "CT", "protocolos": ["prostata"]}
        self.assertEqual(motores.CAIXA_DA_VESICULA, "pelve")
        self.assertIn(task, md.tasks_dos_protocolos(["prostata"]))
        self.assertIn("seminal_vesicles", previa("prostata")[0])
        self.assertNotIn("seminal_vesicles", previa("pelve")[0])
        self.assertNotIn("seminal_vesicles", previa("prostata", tasks={task: 0})[0])
        for escolha in (dict(p, tasks={task: 0}), dict(p, oar_fora=["prostate", "seminal_vesicles"]),
                        dict(p, modo="auto", tasks={task: 1}, tasks_marcadas=[task])):
            with patch.object(motores, "contornar") as inferencia:
                motores.executar_selecao(escolha, ["pelve"], None, {}, device="cpu")
                inferencia.assert_not_called()
        import radai_batch as lote
        derivado = lote.escolha_da_serie(dict(p, personalizado_derivado=True,
            origem_personalizada={"protocolos": ["prostata"]}, oar_fora=["seminal_vesicles"]))
        pelve = dict(p, protocolos=["pelve"])
        for escolha, salvas, esperadas in (
                (p, None, {"prostate", "seminal_vesicle"}),
                (derivado, None, {"prostate"}),
                (dict(p, oar_fora=["prostate"]), None, {"seminal_vesicle"}),
                (p, {"prostate"}, {"prostate"}), (p, {"seminal_vesicles"}, {"seminal_vesicle"}),
                (p, {"rectum"}, set()), (pelve, {"prostate"}, {"prostate"}),
                (dict(pelve, tasks_marcadas=[task]), None, {"seminal_vesicle"}),
                (dict(pelve, protocolos=[], protocolo_proprio="pelve anterior"), {"prostate"}, {"prostate"}),
                (dict(p, tasks={task: 0}), {"prostate", "seminal_vesicles"}, set()),
                (dict(p, modo="auto"), {"prostate", "seminal_vesicles"}, set())):
            with self.subTest(escolha=escolha, salvas=salvas), patch.object(motores, "contornar", return_value={}) as inferencia:
                progresso = []
                motores.executar_selecao(escolha, ["pelve"], None, {}, device="cpu", destinos_salvos=salvas,
                                         progresso=lambda tasks, fase: progresso.append((tasks, fase)))
                self.assertEqual(inferencia.call_count, int(bool(esperadas)))
                if esperadas:
                    self.assertEqual(inferencia.call_args.kwargs["destinos"], esperadas)
                    self.assertEqual(progresso[-1], ([task], "empty"))

        ref = sitk.Image((100, 92, 90), sitk.sitkInt16)
        ref.SetSpacing((2, 2, 4))
        marcos = {}
        for i, nome in enumerate(("prostate", "urinary_bladder", "sacrum", "hip_left", "hip_right")):
            m = np.zeros((90, 92, 100), bool)
            m[20+i:24+i, 35:40, 40+i:45+i] = True
            marcos[nome] = m
        self.assertEqual(motores._caixa(task, ref, marcos, {}, False), ((15, 33), (25, 50), (30, 59)))
        del marcos["hip_right"]
        self.assertIsNone(motores._caixa(task, ref, marcos, {}, True))

    def test_vesiculas_preservam_componente_pequena_no_study(self):
        with tempfile.TemporaryDirectory() as pasta:
            root = Path(pasta)
            series(root/"tc")

            vs = cube(4, 24, 18) | cube(6, 25, 19)
            vs[7:9, 28:31, 40:44] = True
            mapas = {"total_v3": {"prostate": cube(5, 28, 29), "urinary_bladder": cube(5, 45, 29)},
                     "cads_556_prostate": {"seminal_vesicle": vs}}
            writer = OUTPUT.Saida(E, root/"tc", root, "RS_prostata.dcm", modalidade="CT",
                                  tasks=list(mapas), suavizar_mm=1.5)
            for modo, protocolos, desligadas, esperada in (("perso", ["prostata"], (), True),
                    ("perso", ["prostata"], ["cads_556_prostate"], False), ("auto", [], (), False)):
                with self.subTest(modo=modo, desligadas=desligadas):
                    res = writer.full_e_oar(mapas, modo=modo, protocolos=protocolos, regioes=["pelve"],
                                           tasks_desligadas=desligadas, esforco="maximo", reto_jhu=False)
                    ds = pydicom.dcmread(res["entregue"])
                    nomes, _, obs = rois(ds)
                    self.assertEqual("SeminalVes_ai" in nomes, esperada)
                    if esperada:
                        self.assertIn("CADS 556", obs["SeminalVes_ai"].ROIObservationDescription)
                        cab = [pydicom.dcmread(f,stop_before_pixels=True) for f in sorted((root/"tc").glob("*.dcm"))]
                        m = E._raster_do_dataset(ds,cab,writer.grade(),vs.shape,("SeminalVes_ai",),None)
                        relida = np.asarray(m["SeminalVes_ai"])
                        self.assertTrue(relida[:, :, :32].any())
                        self.assertTrue(relida[:, :, 32:].any())

    def test_uniao_prostatica_no_study_e_independente_das_vesiculas(self):
        with tempfile.TemporaryDirectory() as pasta:
            root = Path(pasta)
            series(root/"tc")
            base = cube(4, 23, 20) | cube(6, 23, 20)
            cads = cube(4, 23, 24) | cube(6, 23, 24)
            vesiculas = cube(8, 38, 36)
            mapas = {"total_v3": {"prostate": base}, "cads_556_prostate": {
                "prostate": cads, "seminal_vesicle": vesiculas}}
            def gravar(fontes, protocolo="prostata", modo="perso", excluidas=(), desligadas=(), pessoal=None):
                writer = OUTPUT.Saida(E, root/"tc", root, "RS_gl.dcm", modalidade="CT",
                                      tasks=list(fontes), suavizar_mm=1.5)
                entrega = writer.full_e_oar(fontes, modo=modo, protocolos=[] if pessoal else [protocolo],
                    protocolo=pessoal, regioes=["pelve"],
                    oar_fora=excluidas, tasks_desligadas=desligadas, esforco="maximo", reto_jhu=False)
                ds = pydicom.dcmread(entrega["entregue"])
                nomes, _, obs = rois(ds)
                cab = [pydicom.dcmread(f, stop_before_pixels=True) for f in sorted((root/"tc").glob("*.dcm"))]
                mascaras = E._raster_do_dataset(ds, cab, writer.grade(), base.shape, nomes, None)
                self.assertEqual(len(nomes), len(ds.StructureSetROISequence))
                return {n: np.asarray(mascaras[n]) for n in nomes}, obs
            glandula, vs = "ProstaticArea_ai", "SeminalVes_ai"
            anterior, _ = gravar({"total_v3": {"prostate": base}}, protocolo="pelve")
            esperada, _ = gravar({"total_v3": {"prostate": base | cads}}, protocolo="pelve")
            self.assertGreater(np.count_nonzero(esperada[glandula] & ~anterior[glandula]), 0)
            ambas, obs = gravar(mapas)
            self.assertEqual(set(ambas), {glandula, vs})
            np.testing.assert_array_equal(ambas[glandula], esperada[glandula])
            self.assertIn("TotalSegmentator", obs[glandula].ROIObservationDescription)
            self.assertIn("CADS 556", obs[glandula].ROIObservationDescription)
            copia, _ = gravar(mapas, pessoal=dict(modalidade="CT", estruturas=[glandula, vs], merges=[]))
            self.assertEqual(set(copia), set(ambas))
            for estrutura in ambas:
                np.testing.assert_array_equal(copia[estrutura], ambas[estrutura])
            somente, _ = gravar(mapas, excluidas=[vs])
            self.assertEqual(set(somente), {glandula})
            np.testing.assert_array_equal(somente[glandula], esperada[glandula])
            somente, _ = gravar(mapas, excluidas=[glandula])
            self.assertEqual(set(somente), {vs})
            np.testing.assert_array_equal(somente[vs], ambas[vs])
            for opcoes in ({"protocolo": "pelve"}, {"modo": "auto"}, {"desligadas": ["cads_556_prostate"]}):
                with self.subTest(opcoes=opcoes):
                    sem_uniao, _ = gravar(mapas, **opcoes)
                    np.testing.assert_array_equal(sem_uniao[glandula], anterior[glandula])
            ausente, obs = gravar({"total_v3": {"prostate": base},
                                   "cads_556_prostate": {"seminal_vesicle": vesiculas}})
            np.testing.assert_array_equal(ausente[glandula], anterior[glandula])
            self.assertIn("sem contorno", obs[glandula].ROIObservationDescription)
            so_cads, obs = gravar({"total_v3": {"prostate": np.zeros_like(base)},
                                   "cads_556_prostate": mapas["cads_556_prostate"]})
            esperada_cads, _ = gravar({"total_v3": {"prostate": cads}}, protocolo="pelve")
            np.testing.assert_array_equal(so_cads[glandula], esperada_cads[glandula])
            self.assertIn("TotalSegmentator sem contorno", obs[glandula].ROIObservationDescription)
            self.assertIn("Fonte: CADS 556", obs[glandula].ROIObservationDescription)

    def test_task_avulsa_so_comparacao_no_dicom(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            series(root/"tc")
            cruas={"cubero_hn":{"lips":cube(5, 18, 28), "mandible":cube(7, 23, 30)}}
            writer=OUTPUT.Saida(E, root/"tc", root, "RS_RadAI_001.dcm", modalidade="CT",
                                tasks=list(cruas), suavizar_mm=0)
            r=writer.full_e_oar(cruas, modo="perso", regioes=["cabeca_pescoco"],
                tasks_marcadas=["cubero_hn"], tasks_explicitas=["cubero_hn"],
                oar_fora=["mandible@cub"], prv_da=False)
            self.assertEqual(rois(pydicom.dcmread(r["oar"]))[0], {"Lips_cub"})

    def test_full_conserva_a_eleita_e_preserva_os_comparadores_explicitos_no_study(self):
        mapas = {"total_v3":{"brain":cube(4, 25, 30), "skull":cube(8, 10, 14)},
                 "cubero_hn":{"lips":cube(7, 26, 26), "larynx":cube(5, 28, 20)},
                 "cads_558":{"mandible":cube(6, 26, 30), "glottis":cube(3, 39, 24),
                             "pituitary":cube(5, 28, 30), "esophagus":cube(6, 15, 18)}}
        for extras in ([], ["cubero_hn","cads_558"]):
            with self.subTest(extras=extras), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                series(root/"tc")
                writer = OUTPUT.Saida(E, root/"tc", root, "RS_0001.dcm", modalidade="CT",
                                      tasks=list(mapas), suavizar_mm=0)
                arquivos = writer.full_e_oar(mapas, modo="perso", protocolos=["cabeca_pescoco"],
                    regioes=["cabeca_pescoco"], tasks_marcadas=extras, tasks_explicitas=extras,
                    anatomia_geral_full=True, prv_da=False)
                study, full = (pydicom.dcmread(arquivos[k]) for k in ("oar","full"))
                s, sc, _ = rois(study)
                f, fc, _ = rois(full)
                self.assertNotEqual(arquivos["oar"], arquivos["full"])
                self.assertEqual(len(full.StructureSetROISequence), len(f))
                self.assertIn(E.nome_clinico("lips"), f)
                self.assertIn(E.nome_clinico("mandible"), f)
                self.assertNotIn(E.nome_clinico("glottis"), f)
                nomes_modelos = {n for n in f if n.endswith(("_cub","_558"))}
                self.assertFalse(nomes_modelos)
                for sufixada in ("Mandible_558", "Lips_cub"):
                    self.assertEqual(sufixada in s, bool(extras))
                for nome in s & f:
                    self.assertEqual(sc[nome].ContourSequence, fc[nome].ContourSequence)

    def test_full_anatomico_unico_com_quatro_fontes(self):
        mapas = {"total_v3": {"mandible": cube(4, 10, 10)},
                 "craniofacial_structures": {"mandible": cube(5, 20, 20)},
                 "cubero_hn": {"mandible": cube(6, 30, 30), "lips": cube(6, 22, 35)},
                 "cads_558": {"mandible": cube(7, 40, 40)}}
        for protocolos, sem_study in (([], True), (["cabeca_pescoco_simples"], False),
                                       (["cabeca_pescoco_simples"], True)):
            with self.subTest(protocolos=protocolos, sem_study=sem_study), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                series(root / "tc")
                writer = OUTPUT.Saida(E, root/"tc", root, "RS_RadAI_001.dcm", modalidade="CT",
                                     tasks=list(mapas), suavizar_mm=0)
                arquivos = writer.full_e_oar(mapas, modo="perso", protocolos=protocolos,
                    regioes=["cabeca_pescoco"], anatomia_geral_full=True, oar_fora=["mandible", "lips"] if sem_study else ["mandible"],
                    prv_da=False)
                self.assertFalse(arquivos.get("parcial"))
                completo = pydicom.dcmread(arquivos["full"])
                nomes, contornos, obs = rois(completo)
                if not sem_study:
                    nomes_study, _, _ = rois(pydicom.dcmread(arquivos["oar"]))
                    self.assertNotIn(E.nome_clinico("mandible"), nomes_study)
                    self.assertIn(E.nome_clinico("lips"), nomes_study)
                else:
                    self.assertIsNone(arquivos["oar"])
                self.assertNotIn("Lips_cub", nomes)
                self.assertIn(E.nome_clinico("mandible"), nomes)
                self.assertFalse({E.nome_clinico("mandible", sufixo=s) for s in ("_ts", "_t115", "_cub", "_558")} & nomes)
                self.assertIn(E.nome_clinico("lips"), nomes)
                self.assertEqual(len(completo.StructureSetROISequence), len(nomes))
                self.assertTrue(contornos[E.nome_clinico("mandible")].ContourSequence)

    def test_comparador_classico_explicito_no_study_com_eleita(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            series(root / "tc")
            mapas = {"cubero_hn": {"lips": cube(5, 22, 25)}}
            writer = OUTPUT.Saida(E, root/"tc", root, "RS_RadAI_001.dcm", modalidade="CT",
                                  tasks=list(mapas), suavizar_mm=0)
            arquivos = writer.full_e_oar(mapas, modo="perso", protocolos=["cabeca_pescoco_simples"],
                regioes=["cabeca_pescoco"], anatomia_geral_full=True,
                comparadores={"cads": {"lips": cube(7, 32, 36)}}, prv_da=False)
            study, completo = (pydicom.dcmread(arquivos[k]) for k in ("oar", "full"))
            s, sc, _ = rois(study)
            f, fc, _ = rois(completo)
            self.assertFalse(any(n.startswith("CADS_") for n in s))
            cads = writer.comparadores_gravados.get("cads") or {}
            self.assertTrue(cads and any(n.startswith("CADS_") for n in cads["estruturas"]), cads)
            proprio, _pc, _ = rois(pydicom.dcmread(cads["arquivo"]))
            self.assertTrue(proprio and all(n.startswith("CADS_") for n in proprio), proprio)
            self.assertEqual(f, {"Lips_ai"})
            self.assertEqual(sc["Lips_ai"].ContourSequence, fc["Lips_ai"].ContourSequence)

    def test_fonte_de_mandibula_e_comparacao_independente(self):
        cru = {"total_v3":{"brain":cube(2, 12, 17)},
               "craniofacial_structures":{"mandible":cube(2, 18, 30)},
               "cads_558":{"mandible":cube(10, 20, 36), "glottis":cube(8, 31, 13)},
               "cubero_hn":{"mandible":cube(6, 28, 28)}}
        v = OUTPUT.vocabulario_do_full(cru, cp=True, avulsas={"cubero_hn"})
        np.testing.assert_array_equal(v["mandible"], cru["cads_558"]["mandible"])
        np.testing.assert_array_equal(v["mandible@cub"], cru["cubero_hn"]["mandible"])
        self.assertNotIn("mandible@558", v)
        self.assertIn("glottis", E.plano_de_rotulos({"larynx"}, {"hyoid", "cricoid_cartilage","glottis"}))

    def test_protocolo_salvo_seleciona_fontes_e_rois_exatas(self):
        from unittest.mock import patch
        import radai_batch
        import radai_sets
        from radai_fontes_v9 import PARTES_LARINGE
        nome_mandibula = E.nome_clinico("mandible")
        perfil = {"nome":"Estação", "modalidade":"CT", "estruturas":[nome_mandibula, "Lips_cub"],
                  "merges":[{"nome":"MinhaUniao","de":["Larynx_ai","Lips_cub"]}]}
        escolha = {"modo":"perso","modalidade":"CT","tasks":{},"protocolos":[], "oar_fora":[]}
        destinos = radai_batch.destinos_do_esforco(escolha, perfil)
        tarefas = set(radai_sets.tasks_do_protocolo(perfil))
        self.assertTrue({"cads_558","cubero_hn","head_glands_cavities","headneck_bones_vessels"} <= tarefas)
        self.assertNotIn("craniofacial_structures", tarefas)
        self.assertFalse(motores.buti_necessario(escolha,["cabeca_pescoco"],destinos))
        self.assertTrue(motores.buti_necessario(escolha,["cabeca_pescoco"],{"optic_chiasm"}))
        self.assertFalse(motores.buti_necessario(escolha,["cabeca_pescoco"],{"brain_brainstem"}))
        self.assertTrue(motores.buti_necessario(escolha,["cranio"],{"brain_brainstem"}))

        self.assertTrue(motores.buti_necessario(escolha,["cabeca_pescoco"],{"optic_nerve_left"}))
        self.assertFalse(motores.buti_necessario(dict(escolha,tasks={"quiasma_hipofise":0}),["cabeca_pescoco"],{"optic_nerve_left"}))
        self.assertFalse(motores.buti_necessario(dict(escolha,oar_fora=["optic_nerve_left"]),["cabeca_pescoco"],{"optic_nerve_left"}))
        executadas = {}
        def produzir(task, ref, cruas, destinos, **kwargs):
            executadas[task] = destinos
            return {k:cube(6, 18, 28) for k in destinos}
        cruas = {}
        with patch.object(motores, "contornar", side_effect=produzir):
            motores.executar_selecao(escolha,["cabeca_pescoco"],None,cruas,device="cpu",destinos_salvos=destinos)
        self.assertEqual(executadas, {"cubero_hn":{"lips"},"cads_558":{"mandible"} | set(PARTES_LARINGE)})
        perfil["merges"] = []
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            series(root/"tc")
            writer = OUTPUT.Saida(E, root/"tc", root, "RS_RadAI_001.dcm", modalidade="CT",
                                  tasks=list(cruas), suavizar_mm=0)
            r = writer.full_e_oar(cruas, modo="perso", protocolo=perfil, regioes=["cabeca_pescoco"],
                tasks_marcadas=[], tasks_explicitas=[], prv_da=False)
            self.assertEqual(rois(pydicom.dcmread(r["oar"]))[0], {"Lips_cub",nome_mandibula})


if __name__ == "__main__":
    unittest.main()
