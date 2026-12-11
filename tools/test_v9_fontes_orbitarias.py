"""Contratos D62–D64 e D70 na seleção de campos e no RTSTRUCT relido."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hn_study_protocol import E, OUTPUT, cube, np, pydicom, rois, series
import radai_config
import radai_fontes_v9 as fontes
import radai_v9_ts as ts


class FontesOrbitarias(unittest.TestCase):
    def test_recortes_de_esforco_fechados_no_maximo_e_ultra(self):
        from radai_velocidade_tc import permite_caixa_de_esforco
        for nivel in ("leve","medio","alto","extra"):
            self.assertTrue(permite_caixa_de_esforco(nivel),nivel)
        for nivel in ("maximo","ultra",None,"","inexistente"):
            self.assertFalse(permite_caixa_de_esforco(nivel),nivel)

    def test_atlas_exige_cada_alvo_antes_do_cache_e_da_uniao(self):
        import SimpleITK as sitk
        from radai_recortes_ct import CampoCompletoNecessario, conferir_saida
        ref = sitk.Image([48, 48, 48], sitk.sitkInt16)
        cx = ((6, 42),) * 3
        grupos = (("orbitas", (1, 2, 3, 4, 5, 6)),)
        with patch.object(ts.campos, "caixa_de_grupo", return_value=cx), patch.object(
                ts.campos, "margem_do_grupo", return_value=15):
            caixa, = ts.campos_para(ref, {"brain": 1}, grupos, "head_glands_cavities")
        arr = np.zeros((36, 36, 36), dtype=np.uint8)
        arr[14, 16, 10:16] = list(range(1, 7))
        conferir_saida(arr, ref, caixa)
        for classe in range(1, 7):
            with self.subTest(classe=classe):
                parcial = arr.copy()
                parcial[parcial == classe] = 0
                with self.assertRaisesRegex(CampoCompletoNecessario, "classe necessária"):
                    conferir_saida(parcial, ref, caixa)
        with patch.object(ts.campos, "caixa_de_grupo", return_value=cx), patch.object(
                ts.campos, "margem_do_grupo", return_value=15), patch.object(ts, "custo_janelas", return_value=1):
            junta, = ts.campos_para(ref, {"brain": 1}, grupos + (("hipofaringe", (13,)),), "head_glands_cavities")
        with self.assertRaisesRegex(CampoCompletoNecessario, "13"):
            conferir_saida(arr, ref, junta)

    def test_caixas_e_localizador_por_destino(self):
        from types import SimpleNamespace
        prot = {"modo":"perso", "modalidade":"CT", "protocolos":["cabeca_pescoco_simples"]}
        cranio = dict(prot, protocolos=["cranio"])
        task = "head_glands_cavities"
        olho = ("olhos_cristalinos", (1,2,3,4))
        self.assertEqual(ts.perfil(prot, (), task), (olho, ("hipofaringe", (13,))))
        for modo in ("fast", "auto"):
            self.assertEqual(ts.perfil({"modo":modo}, ("cabeca_pescoco",), task), ts.perfil(prot, (), task))
            self.assertEqual(ts.perfil({"modo":modo}, ("cranio",), task), ts.perfil(cranio, (), task))
        self.assertEqual(ts.perfil(dict(prot, oar_fora=["larynx", "eye_left"]), (), task),
                         (("olhos_cristalinos", (2,3,4)),))
        orbitas = ("orbitas", (1,2,3,4,5,6))
        canais = ("condutos_nativos", (16,17))
        self.assertEqual(ts.perfil(cranio, (), task), (orbitas, canais))
        self.assertEqual(ts.perfil(dict(cranio, oar_fora=["auditory_canal_left","auditory_canal_right"]), (), task),
                         (orbitas,))
        ref = SimpleNamespace(GetSize=lambda: (100,100,100))
        with patch.object(ts.campos, "caixa_de_grupo", return_value=((20,40),)*3), \
                patch.object(ts.campos, "margem_do_grupo", return_value=15):
            caixas = ts.campos_para(ref, {"brain":1}, (orbitas,canais), task)
            self.assertEqual(caixas[0]["margem_mm"],15)
            self.assertTrue(caixas[0]["sem_localizador"])
            self.assertFalse(caixas[1]["sem_localizador"])
            self.assertEqual(caixas[1]["zyx"], ((0,100),)*3)
        with patch.object(ts.campos, "caixa_de_grupo", return_value=None):
            self.assertEqual(ts.campos_para(ref, {"brain":1}, (olho,), task), [])
        self.assertEqual(fontes.alvos_do_protocolo(("optic_nerve_left",), ("cranio",)), {})

    def test_estudo_relido_separa_as_fontes_dos_olhos_e_dos_nervos(self):

        olho = cube(4, 15, 42)
        ts_nervo = cube(6, 27, 42)
        cub_nervo = cube(6, 39, 42)
        ouvido = cube(7, 32, 44)
        base = {"total_v3": {"brain": cube(10, 30, 32)},
                "head_glands_cavities": {"eye_left": olho, "eye_lens_left": olho,
                                         "optic_nerve_left": ts_nervo}}
        cub = {"optic_nerve_left":cub_nervo, "eye_left":cube(4,40,42), "inner_ear_left":ouvido}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            series(raiz/"CT")
            cab = [pydicom.dcmread(f,stop_before_pixels=True) for f in sorted((raiz/"CT").glob("*.dcm"))]
            for preset, modo, regioes in (("cranio","perso",("cranio",)),("cabeca_pescoco","perso",("cabeca_pescoco",)),
                    ("cabeca_pescoco_simples","perso",("cabeca_pescoco",)), (None,"auto",("cabeca_pescoco",))):
                cp = preset != "cranio"
                cruas = dict(base, cubero_hn=cub) if cp else base
                writer = OUTPUT.Saida(E,raiz/"CT",raiz,"RS_teste.dcm",modalidade="CT",tasks=list(cruas))
                r = writer.full_e_oar(cruas, modo=modo, protocolos=[preset] if preset else (), regioes=regioes,
                                     esforco="maximo", reto_jhu=False, coronaria_rocards=False)
                ds = pydicom.dcmread(r["entregue"])
                nomes, _, obs = rois(ds)
                self.assertIn("OpticNrv_L_ai", nomes)
                self.assertEqual("Ear_Internal_L_ai" in nomes, preset == "cabeca_pescoco")
                self.assertEqual("Cubero" in obs["OpticNrv_L_ai"].get("ROIObservationDescription", ""), cp)
                nomes_olho = [E.nome_clinico(k) for k in ("eye_left", "eye_lens_left")]
                r = E._raster_do_dataset(ds,cab,writer.grade(),olho.shape,["OpticNrv_L_ai", *nomes_olho],None)
                for nome, esperada in [("OpticNrv_L_ai", cub_nervo if cp else ts_nervo), *[(n,olho) for n in nomes_olho]]:
                    m = np.asarray(r[nome])
                    self.assertGreater((m & esperada).sum(), .8*m.sum())

    def test_reserva_por_lado_no_rtstruct_e_no_registro(self):
        import radai_records as registros
        vazio = np.zeros_like(cube(4, 14, 42))
        reservado_olho, principal_olho = cube(4, 15, 42), cube(4, 44, 23)
        reservado_nervo, principal_nervo = cube(7, 24, 44), cube(7, 45, 18)
        cruas = {"head_glands_cavities": {"eye_left": vazio, "eye_right": principal_olho,
                    "optic_nerve_left": reservado_nervo, "optic_nerve_right": cube(7, 17, 27)},
                 "cubero_hn": {"eye_left": reservado_olho, "eye_right": cube(4, 19, 22),
                    "optic_nerve_left": vazio, "optic_nerve_right": principal_nervo}}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            series(raiz/"CT")
            cab = [pydicom.dcmread(f,stop_before_pixels=True) for f in sorted((raiz/"CT").glob("*.dcm"))]
            writer = OUTPUT.Saida(E,raiz/"CT",raiz,"RS_teste.dcm",modalidade="CT",tasks=list(cruas))
            def gravar():
                return writer.full_e_oar(cruas, modo="perso", protocolos=["cabeca_pescoco_simples"],
                    regioes=["cabeca_pescoco"], esforco="maximo", reto_jhu=False, coronaria_rocards=False)
            entrega = gravar()
            self.assertEqual(set(entrega["recuperadas_por_fonte"]), {"eye_left", "optic_nerve_left"})
            ds = pydicom.dcmread(entrega["entregue"])
            _, _, obs = rois(ds)
            esperadas = {"eye_left": reservado_olho, "eye_right": principal_olho,
                         "optic_nerve_left": reservado_nervo, "optic_nerve_right": principal_nervo}
            raster = E._raster_do_dataset(ds,cab,writer.grade(),vazio.shape,[E.nome_clinico(k) for k in esperadas],None)
            for chave, mascara in esperadas.items():
                nome = E.nome_clinico(chave)
                r = np.asarray(raster[nome])
                self.assertGreater((r & mascara).sum(), .8*r.sum())
            self.assertIn("Fonte: Cubero. Reserva", obs[E.nome_clinico("eye_left")].ROIObservationDescription)
            self.assertIn("Fonte: TotalSegmentator. Reserva", obs[E.nome_clinico("optic_nerve_left")].ROIObservationDescription)
            del cruas["cubero_hn"]
            falha = gravar()
            self.assertNotIn(E.nome_clinico("eye_left"), falha["estruturas"])
            self.assertIn("eye_left", falha["rois_sem_contorno"])
            self.assertEqual(set(falha["recuperadas_por_fonte"]), set(fontes.NERVOS_OPTICOS))
            faltas = registros.faltou_da_serie([{"task":"cubero_hn","classe":"falhou"}],
                estruturas_da_task=lambda _: ["optic_nerve_left", "parotid_gland_left"],
                recuperadas_por_fonte=falha["recuperadas_por_fonte"])
            self.assertEqual([x["estrutura"] for x in faltas], ["parotid_gland_left"])

    def test_cubero_reserva_de_uma_passagem_com_guarda_separada_por_lado(self):
        import SimpleITK as sitk
        import radai_v9_motores as motores
        ref = sitk.Image([52,52,52],sitk.sitkInt16)
        caixa = ((4,48),)*3
        chamadas = []
        def compacto(xs):
            m = np.zeros((52,52,52),bool)
            m[23:26,23:26,xs] = True
            return E.MascaraCompacta.de(m)
        def prever(task, rec, c, forma, exe, device, log, cancel, raiz, espelho,
                   tabela, timeout, dados, ampla, reservas):
            chamadas.append((espelho,ampla))
            self.assertEqual(set(tabela.values()), {"lips"})
            self.assertEqual(set(reservas.values()), {"eye"})
            return {"lips": compacto(slice(20,29)), "eye": compacto([5,6,33,34])}
        with patch.object(motores,"disponivel", return_value=(True,"")), patch.object(motores,"_caixa", return_value=caixa), patch.object(
                motores.campos,"limites_fisicos",return_value=((26,0,0),(26,0,0))), patch.object(motores,"_prever", side_effect=prever):
            out = motores.contornar("cubero_hn",ref,{"total_v3":{"brain":1}},destinos={"lips"},
                reservas={"eye_left","eye_right"},ao_medir=lambda *a,**kw:None)
        self.assertEqual(set(out), {"lips", "eye_left"})
        self.assertEqual(chamadas, [(False, False)])

    def test_cads_so_oferece_globo_completo_no_lado_correto(self):
        import SimpleITK as sitk
        import radai_v9_motores as motores
        ref = sitk.Image([52,52,52],sitk.sitkInt16)
        caixa = ((4,48),)*3
        def compacto(x):
            m = np.zeros((52,52,52),bool)
            m[23:26,23:26,x:x+2] = True
            return E.MascaraCompacta.de(m)
        for posterior, x, esperado in ((True,14,True),(False,14,False),(True,32,False)):
            chamadas = []
            def prever(task, rec, c, forma, exe, device, log, cancel, raiz, espelho,
                       tabela, timeout, dados, ampla, reservas):
                chamadas.append((espelho,ampla))
                self.assertEqual(set(reservas), {13,15,26})
                out = {"mandible": compacto(22), "eye_anterior_right": compacto(x),
                       "optic_nerve_right": compacto(17)}
                if posterior:
                    out["eye_posterior_right"] = compacto(x+2)
                return out
            with patch.object(motores,"disponivel", return_value=(True,"")), patch.object(motores,"_caixa", return_value=caixa), patch.object(
                    motores.campos,"limites_fisicos",return_value=((26,0,0),(26,0,0))), patch.object(motores,"_prever", side_effect=prever):
                out = motores.contornar("cads_558",ref,{"total_v3":{"brain":1}},destinos={"mandible"},
                    reservas={"eye_left","eye_right",*fontes.NERVOS_OPTICOS},ao_medir=lambda *a,**kw:None)
            self.assertEqual(chamadas, [(False,False)])
            self.assertEqual(set(out), {"mandible","optic_nerve_right"} | ({"eye_right"} if esperado else set()))

    def test_ts_so_retem_o_nervo_inteiro_da_mesma_caixa(self):
        import SimpleITK as sitk
        ref = sitk.Image([50,50,50],sitk.sitkInt16)
        tabela = E.TS_CLASS_MAP[E._nome_biblioteca("head_glands_cavities")]
        arr = np.zeros((50,50,50),np.uint8)
        arr[24,24,20:25] = [1,2,3,4,5]
        arr[10,24,25] = 6
        def rodar(ref, task, dispositivo, jid, **kw):
            kw["cruas"][task] = E.MasksCruas(arr,tabela)
        cx = dict(zyx=((8,42),)*3,rotulos_vigiados=(1,2,3,4),ancora="olhos_cristalinos")
        mapas = {}
        ts.rodar_grupos(rodar,ref,"head_glands_cavities","cpu","sintetico",
                        {"cruas":mapas,"suavizar":False},[cx])
        obtido = mapas["head_glands_cavities"]
        self.assertIn("optic_nerve_left", obtido)
        self.assertNotIn("optic_nerve_right", obtido)

    def test_cranio_usa_reservas_de_buti_sem_trocar_nervo_presente(self):
        import radai_cranio_engine as buti
        arr = np.zeros((12,12,12),np.uint8)
        arr[3:6,3:6,3:6] = 5
        arr[6:9,3:6,3:6] = 6
        reservas = {}
        buti.masks_do_mapa(arr, buti.ROTULOS_CONFERIDOS, reservas=reservas)
        ts = np.zeros_like(arr, dtype=bool)
        ts[3,9,9] = True
        cruas = {"head_glands_cavities":{"optic_nerve_right":ts}}
        v = OUTPUT.vocabulario_do_full(cruas, cranio=True, extras={"reservas":reservas})
        self.assertIs(v["optic_nerve_right"], ts)
        self.assertIs(v["optic_nerve_left"], reservas["optic_nerve_left"])
        self.assertNotIn("eye_lens_left", v)

    def test_buti_segmentar_serie_conserva_reserva_valida(self):
        import SimpleITK as sitk
        import radai_cache_tasks as cache
        import radai_cranio_engine as buti
        from radai_geom import Grade
        ref = sitk.Image([48,48,48],sitk.sitkInt16)
        campos = {"brain": np.ones((48,48,48),bool)}
        reservas = {}
        def mapa(task, caixa, forma, device, versao, pesos, executar):
            self.assertEqual(task,"cranio_ct")
            arr = np.zeros(forma,np.uint8)
            arr[14:17,14:17,14:17] = 5
            arr[0,14:17,22:25] = 6
            arr[12,12,12] = 2
            return arr
        with patch.object(buti,"encefalo_no_campo",return_value=(True,"QA",150)), patch.object(
                buti,"disponivel",return_value=(True,"")), patch.object(
                buti,"caixa",return_value=(5,43,5,43,5,43)) as recortar, patch.object(
                buti,"rotulos",return_value=buti.ROTULOS_CONFERIDOS), patch.object(cache,"rotulos_de_motor",side_effect=mapa):
            org = buti.segmentar_serie(ref,campos,Grade.de_sitk(ref),reservas=reservas)
        recortar.assert_called_once()
        self.assertEqual(set(reservas), {"optic_nerve_left"})
        self.assertEqual(set(org), {"brain_brainstem"})

    def test_protocolo_cranio_mantem_ts_e_buti_com_cubero_ja_executado(self):
        from radai_motores_full import COD_CRANIO
        tsn, cbn = cube(4,14,42), cube(4,42,18)
        butit, cbt = cube(7,28,26), cube(7,13,42)
        cruas = {"cubero_hn":{"optic_nerve_left":cbn,"brain_brainstem":cbt,"parotid_gland_left":cbn},
                 "head_glands_cavities":{"optic_nerve_left":tsn}}
        perfil = {"nome":"Neuro","modalidade":"CT","estruturas":["optic_nerve_left","brain_brainstem","parotid_gland_left"]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            series(raiz/"CT")
            cab = [pydicom.dcmread(f,stop_before_pixels=True) for f in sorted((raiz/"CT").glob("*.dcm"))]
            writer = OUTPUT.Saida(E,raiz/"CT",raiz,"RS.dcm",modalidade="CT",tasks=list(cruas))
            r = writer.full_e_oar(cruas,modo="perso",protocolo=perfil,regioes=["cranio"],
                extras={"orgaos":{"brain_brainstem":butit},"origem":{"brain_brainstem":COD_CRANIO}})
            ds = pydicom.dcmread(r["entregue"])
            self.assertIn(E.nome_clinico("parotid_gland_left"), r["estruturas"])
            nomes = ["OpticNrv_L_ai",E.nome_clinico("brain_brainstem")]
            ras = E._raster_do_dataset(ds,cab,writer.grade(),tsn.shape,nomes,None)
            for nome,m in zip(nomes,(tsn,butit)):
                real = np.asarray(ras[nome])
                self.assertGreater((real & m).sum(),.8*real.sum())

    def test_cartao_da_task_recuperada_usa_as_rois_gravadas(self):
        import radai_queue as Q
        import radai_queue_state as fila
        import radai_records as rec
        import radai_failure_report as feedback
        cub, ts = "cubero_hn", "head_glands_cavities"
        tecnico = [{"task":cub, "classe":"falhou"}]
        perfil = {"nome":"Órbita","modalidade":"CT","estruturas":list(fontes.NERVOS_OPTICOS)}
        esqu,dir = cube(4,33,32), cube(4,18,28)
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            series(raiz/"CT")
            writer = OUTPUT.Saida(E,raiz/"CT",raiz,"RS.dcm",modalidade="CT",tasks=[cub,ts])
            for presente in (True,False):
                cruas = {ts:{"optic_nerve_left":esqu}}
                if presente:
                    cruas[ts]["optic_nerve_right"] = dir
                r = writer.full_e_oar(cruas,modo="perso",protocolo=perfil,regioes=["cabeca_pescoco"])
                faltou = rec.faltou_da_serie(tecnico, estruturas_da_task=E.estruturas_da_task,
                    recuperadas_por_fonte=r["recuperadas_por_fonte"],tarefas_recuperadas=r["tarefas_recuperadas"])
                c = fila._aplicar_desfecho(Q.novo_card(Q.SERIE,uid="1.2.3"), Q.PRONTO,
                    faltou=[f["estrutura"] for f in faltou], sem_estrutura=r["rois_sem_contorno"])
                self.assertEqual(c["estado"], Q.PRONTO if presente else Q.PARCIAL)
                if not presente:
                    self.assertIn("optic_nerve_right",r["rois_sem_contorno"])
                with patch.object(feedback,"report") as enviar:
                    feedback.report_result(c,"batch",{"tasks_falharam":tecnico})
                self.assertIn(cub, enviar.call_args.kwargs["tasks"])

    def test_prostata_combina_apenas_glandulas_presentes_na_grade(self):
        ts = cube(4,25,32)
        segunda = cube(7,34,25)
        zero = np.zeros_like(ts)
        for primaria, extra in ((zero,segunda),(ts,zero),(ts,segunda)):
            cruas = {"total_v3":{"prostate":zero}, "total_v2":{"prostate":primaria},
                     "cads_556_prostate":{"prostate":extra}}
            vocab = OUTPUT.vocabulario_do_full(cruas,E.TS_MAP)
            masks, origem = {}, {}
            OUTPUT._unir_prostata_do_protocolo(E, cruas, masks, origem, lambda _:None, vocab)
            np.testing.assert_array_equal(np.asarray(masks["prostate"]), primaria | extra)

    def test_duas_tasks_ts_respeitam_volume_e_equivalencia(self):
        zero = np.zeros((20,20,20),bool)
        alt = zero.copy()
        alt[7:12,7:12,7:12] = True
        prim = zero.copy()
        prim[2:6,2:6,2:6] = True
        for base in (prim,zero,None):
            fontes_ts = {"craniofacial_structures":{"skull":alt},"total_v2":{"spinal_cord":alt},
                         "total_v3":({} if base is None else {"skull":base,"spinal_cord":base})}
            v = OUTPUT.vocabulario_do_full(fontes_ts, E.TS_MAP)
            self.assertIs(v["skull"], prim if base is prim else alt)
            self.assertIs(v["spinal_cord"], prim if base is prim else alt)
        sem_medula = OUTPUT.vocabulario_do_full({"cubero_hn":{"spinal_canal":alt}},E.TS_MAP,cp=True)
        self.assertNotIn("spinal_cord",sem_medula)

    def test_preserva_nomes_e_cores_anteriores_do_ouvido(self):
        for lado, letra in (("left","L"), ("right","R")):
            nome = E.nome_clinico("inner_ear_"+lado)
            self.assertEqual(nome, "Ear_Internal_"+letra+"_ai")
            antigo = "InnerEar_"+letra+"_ai"
            self.assertEqual(radai_config._limpar_nomes({antigo:"Ouvido"}), {nome:"Ouvido"})
            self.assertEqual(radai_config._limpar_cores({antigo:[1,2,3]}), {nome:[1,2,3]})
            comparador = E.nome_clinico("inner_ear_"+lado+"@cub")
            self.assertEqual(radai_config._limpar_nomes({"InnerEar_"+letra+"_cub":"Ref"}), {comparador:"Ref"})


if __name__ == "__main__":
    unittest.main()
