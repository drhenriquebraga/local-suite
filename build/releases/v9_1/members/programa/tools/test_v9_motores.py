"""Regressões das caixas e da lateralidade na grade física do DICOM."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import os

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import numpy as np
import SimpleITK as sitk
import engine
import radai_v9_motores as motores
import radai_v9_caixas as caixas
import radai_v9_ts as ts
import radai_ts_runner as runner
from radai_recortes_ct import CampoCompletoNecessario, conferir_saida


def imagem():
    a = np.zeros((16, 20, 24), dtype=np.int16)
    a[6:11, 7:15, 4:9] = 3
    a[7,8,14] = 9
    img = sitk.GetImageFromArray(a)
    img.SetSpacing((1.3, 1.1, 2.5))
    img.SetOrigin((-110.3, 34.7, 82.1))
    return img


class MotoresV9(unittest.TestCase):
    def test_ras_e_espelho_voltam_ao_voxel_original(self):
        for orientacao in ("LPS","RAS","LPI","RPI","PSL"):
            for angulo in (0, .19):
                img = imagem()
                co, si = np.cos(angulo), np.sin(angulo)
                img.SetDirection((co,-si,0,si,co,0,0,0,1))
                img = sitk.DICOMOrient(img,orientacao)
                a = sitk.GetArrayFromImage(img)
                for espelho in (True,False):
                    entrada = motores.reorientar(img,"RAS")
                    if espelho:
                        entrada = motores.espelhar_x(entrada)
                    volta = motores.voltar_grade(entrada,entrada,img,espelho)
                    np.testing.assert_array_equal(a,sitk.GetArrayFromImage(volta))
                    self.assertTrue(engine._mesma_grade_para_rotulos(volta,img))
    def test_deslocamento_reprovado(self):
        img = imagem()
        pred = sitk.Image(img)
        pred.SetOrigin((2,2,2))
        with self.assertRaises(ValueError):
            motores.voltar_grade(pred,img,img)
    def test_bilateral_paciente_e_isca(self):
        for ori in ("LPS","RAS","LPI","PSL"):
            img = sitk.DICOMOrient(imagem(),ori)
            m = engine.MascaraCompacta.de(sitk.GetArrayFromImage(img)>0)
            centro = imagem().TransformIndexToPhysicalPoint((12,0,0))[0]
            pares = dict(motores._dividir(m,img,centro))
            self.assertGreater(motores._ponto_x(img,pares["left"]),centro)
            self.assertLess(motores._ponto_x(img,pares["right"]),centro)
            self.assertEqual(pares["left"].sum(),1)
            self.assertGreater(pares["right"].sum(),1)
    def test_778_mesma_numeracao_restaura_config(self):
        import totalsegmentator.python_api as api
        antes = api.get_task_config
        nativa = antes("headneck_muscles", quiet=True)
        self.assertEqual(nativa["task_id"], [778, 779])
        self.assertTrue(nativa["crop"])
        for flag, partes in (("", [778, 779]), ("headneck_muscles", [778])):
            with patch.dict(os.environ, {"RADAI_TS_REDE_778": flag, "RADAI_TS_CAMPO_VALIDADO": ""}), runner._campo_externo():
                config = api.get_task_config("headneck_muscles", quiet=True)
                self.assertEqual(config["task_id"], partes)
                self.assertEqual(config["crop"], nativa["crop"])
        with patch.dict(os.environ,{"RADAI_TS_REDE_778":"headneck_muscles",
                                    "RADAI_TS_CAMPO_VALIDADO":"head_glands_cavities"}), runner._campo_externo():
            c = api.get_task_config("headneck_muscles",quiet=True)
            self.assertEqual(c["task_id"],[778])
            self.assertEqual(c["crop"], nativa["crop"])
            self.assertIsNone(api.get_task_config("head_glands_cavities",quiet=True)["crop"])
        self.assertIs(api.get_task_config,antes)
        for task in ("lung_nodules", "headneck_muscles", "teeth"):
            with self.subTest(task=task), self.assertRaises(ValueError), runner._campo_externo(task, caixa=True):
                self.fail("O recorte não qualificado chegou à rede.")
        chamadas = []
        def ts_cli():
            self.assertNotIn("--radai-campo-validado",sys.argv)
            chamadas.append(api.get_task_config("head_glands_cavities",quiet=True)["crop"])
        codigo = runner.rodar(ts_cli, ["--task","head_glands_cavities","--radai-campo-validado"])
        self.assertEqual((codigo,chamadas),(0,[None]))
        self.assertIs(api.get_task_config,antes)
    def test_faces_conferem_so_rotulos_pedidos(self):
        img = imagem()
        b = {"zyx": ((3,14),(2,19),(1,23)), "rotulos_vigiados": (4,)}
        a=np.zeros((11,17,22),np.uint8)
        a[0,:,:]=3
        a[5,8,10]=4
        conferir_saida(a,img,b)
        a[0,8,10]=4
        with self.assertRaises(CampoCompletoNecessario):
            conferir_saida(a,img,b)
    def test_protocolos_full_e_avulsa(self):
        p={"modo":"perso","modalidade":"CT","protocolos":["cabeca_pescoco"]}
        self.assertIn("cads_558",motores.pedidos(p,()))
        self.assertNotIn("moose_lv",motores.pedidos({"modo":"auto"},("torax",)))
        self.assertNotIn("moose_lv",motores.pedidos(dict(p,protocolos=["torax_mama","sbrt_pulmao"]),()))
        self.assertIn("moose_lv",motores.pedidos(dict(p,tasks_marcadas=["moose_lv"]),()))
        self.assertNotIn("cads_556_prostate",motores.pedidos({"modo":"auto"},("pelve",)))
        self.assertNotIn("cads_558",motores.pedidos(dict(p,tasks={"cads_558":0}),()))
        for escolha in (p, dict(p, tasks_marcadas=["headneck_muscles"]), dict(p, anatomia_geral_full=True)):
            grupos = ts.perfil(escolha, (), "headneck_muscles")
            self.assertEqual(grupos, (("musculos_completos", ()),))
            self.assertEqual(ts.campos_para(imagem(), {"brain": True}, grupos, "headneck_muscles"), [])
    def test_vesicula_avulsa_explicita_campo_inteiro(self):
        p={"modalidade":"CT","modo":"perso","protocolos":["prostata"]}
        with patch.object(motores,"CAIXA_DA_VESICULA",None):
            self.assertNotIn("cads_556_prostate",motores.pedidos(p,()))
            p.update(tasks_marcadas=["cads_556_prostate"],tasks={"cads_556_prostate":1})
            self.assertTrue(motores.pedidos(p,())["cads_556_prostate"])
            cx=motores._caixa("cads_556_prostate",imagem(),{},{},True)
            self.assertEqual(cx,((0,16),(0,20),(0,24)))
            self.assertIsNone(motores._caixa("cads_556_prostate",imagem(),{},{},False))
            p["tasks"]["cads_556_prostate"]=0
            self.assertNotIn("cads_556_prostate",motores.pedidos(p,()))

    def test_recuo_registra_janelas_sem_perder_lados_da_vesicula(self):
        import radai_cads_engine
        import radai_records
        img=imagem()
        rota=[]

        def rodar(entrada,saida,*,dispositivo,medidas,**kw):
            rota.append(dispositivo)
            if dispositivo=="cuda":
                return False,"CUDA out of memory"
            ref=sitk.ReadImage(entrada)
            a=sitk.GetArrayFromImage(ref)
            r=sitk.GetImageFromArray(np.where(a,8,0).astype(np.uint8))
            r.CopyInformation(ref)
            sitk.WriteImage(r,saida)
            medidas.update(janelas=7,commit_mb=101,ws_mb=90)
            return True,""

        perfil={"tasks":{}}
        token=radai_records._perfil_ativo.set(perfil)
        try:
            with patch.object(motores,"disponivel",return_value=(True,"")), patch.object(
                    radai_cads_engine,"rodar",side_effect=rodar):
                # A série sintética mede 31 mm de largura. Os cinco marcos já cobrem o campo.
                marco = np.ones(tuple(reversed(img.GetSize())), dtype=bool)
                base = {k: marco for k in ("prostate", "urinary_bladder", "sacrum", "hip_left", "hip_right")}
                m=motores.contornar("cads_556_prostate",img,{"total_v3":base},
                                    dispositivo="cuda",avulsa=True)
        finally:
            radai_records._perfil_ativo.reset(token)
        np.testing.assert_array_equal(np.asarray(m["seminal_vesicle"]), sitk.GetArrayFromImage(img)>0)
        self.assertEqual(rota,["cuda","cpu"])
        d=perfil["tasks"]["cads_556_prostate"]
        self.assertTrue(d["recuo_cpu"])
        self.assertEqual(d["dispositivo"],"cpu")
        self.assertEqual(d["campos"][0]["janelas"],7)
        self.assertEqual(d["campos"][0]["fracao"],1)
        self.assertEqual(d["commit_mb"],101)
        self.assertFalse(d["cache"])

    def test_cads_556_cache_das_duas_classes_preserva_pedido_e_mapa_antigo(self):
        from tempfile import TemporaryDirectory
        import radai_cache_tasks as cache
        import radai_cads_engine

        task = "cads_556_prostate"
        img = imagem()
        forma = tuple(reversed(img.GetSize()))
        grade_original = sitk.GetArrayFromImage(img)
        esperado = np.zeros(forma, dtype=np.uint8)
        esperado[grade_original == 3] = 7
        esperado[grade_original == 9] = 8
        caixa = tuple((0, n) for n in forma)

        def rede(entrada, saida, **kw):
            rec = sitk.ReadImage(entrada)
            a = sitk.GetArrayFromImage(rec)
            pred = sitk.GetImageFromArray(np.where(a == 3, 7, np.where(a == 9, 8, 0)).astype(np.uint8))
            pred.CopyInformation(rec)
            sitk.WriteImage(pred, saida)
            return True, ""

        @cache.por_serie
        def obter(serie, tabela):
            cache.volume_dos_motores(img)
            m = motores._prever(task,img,caixa,forma,None,"cpu",None,None,None,False,tabela,None)
            self.assertEqual(set(m), set(tabela.values()))
            for classe, nome in tabela.items():
                np.testing.assert_array_equal(np.asarray(m[nome]), esperado == classe)
            return cache.motores_usados()

        with TemporaryDirectory() as temp, patch.dict(os.environ, {"RADAI_CACHE_TASKS_DIR": str(Path(temp)/"cache")}), \
                patch.object(cache, "_livre_gb", return_value=cache.FOLGA_DO_DISCO_GB + 1), \
                patch.object(cache, "armado", return_value=True), patch.object(motores, "pasta", return_value=Path(temp)), \
                patch.object(radai_cads_engine, "rodar", side_effect=rede) as inferencia:
            pesos = [Path(temp)/p for p in ("plans.json", "dataset.json", "fold_all/checkpoint_final.pth")]
            for peso in pesos:
                peso.parent.mkdir(exist_ok=True)
                peso.write_bytes(b"teste")
            salvo = obter({}, {8:"seminal_vesicle"})
            self.assertIn(task, salvo)
            self.assertEqual(obter({}, motores.CADS556), salvo)
            self.assertEqual(obter({"so_pos": True, "so_pos_motores": salvo}, {7:"prostate"}), salvo)
            self.assertEqual(inferencia.call_count, 1)

            @cache.por_serie
            def criar_antigo(serie):
                cache.volume_dos_motores(img)
                cache.rotulos_de_motor(task, [v for eixo in caixa for v in eixo], forma, "cpu", "v9a-dicom:8",
                    lambda: pesos, lambda: np.where(esperado == 8, 8, 0).astype(np.uint8))
                return cache.motores_usados()

            antigo = criar_antigo({})
            self.assertNotEqual(antigo[task], salvo[task])
            somente_pos = {"so_pos": True, "so_pos_motores": antigo}
            self.assertEqual(obter(somente_pos, {8:"seminal_vesicle"}), antigo)
            with self.assertRaises(cache.ReprocessamentoSemMapa):
                obter(somente_pos, motores.CADS556)
            self.assertEqual(inferencia.call_count, 1)

    def test_ve_usa_heart_ai_depois_da_construcao_e_reaproveita(self):
        img = sitk.Image((120,100,80),sitk.sitkInt16)
        oar = np.zeros((80,100,120),bool)
        oar[33:41,52:63,54:66]=1
        cru = np.zeros_like(oar); cru[40,40,40]=1
        resultado = engine.MascaraCompacta.de(oar)
        src = {"total_v3":{"heart":engine.MascaraCompacta.de(cru)}}
        estados = []
        with patch.object(motores,"contornar",return_value={"heart_ventricle_left":resultado}) as chamada:
            motores.executar_selecao({"modo":"personalizado","modalidade":"CT","tasks_marcadas":["moose_lv"]},(),img,src,
                                      device="cpu", progresso=lambda ts,v:estados.append(v))
            self.assertEqual(chamada.call_count,0)
            self.assertEqual(estados,[])
            pendente=src["moose_lv"]
            pendente.aplicar(resultado); pendente.aplicar(resultado)
            self.assertEqual(chamada.call_count,1)
            self.assertIs(chamada.call_args.kwargs["heart_ai"],resultado)
            self.assertEqual(estados,["running","completed"])
        real = motores._caixa("moose_lv",img,src["total_v3"],src,False,resultado)
        da_base = caixas.caixa_ancoras(img,src["total_v3"],("heart",),20)
        self.assertNotEqual(da_base,real)
        self.assertIsNone(motores._caixa("moose_lv",img,src["total_v3"],src,False))

    def test_pos_filho_transporta_so_subvolume_e_opcoes_do_ve(self):
        import json
        import tempfile
        from radai_pos_filho import Mapas
        img=imagem()
        ref=sitk.GetArrayFromImage(img)
        m=engine.MascaraCompacta.de(ref>0)
        ve=motores.VentriculoPendente(img,{"heart":m},{
            "log":self.fail,"cancelado":lambda:False,"python_exe":"motor",
            "dispositivo":"cpu","avulsa":False,"destinos":{"heart_ventricle_left"}},None,None)
        with tempfile.TemporaryDirectory() as pasta:
            prod=Mapas(pasta)
            pacote=prod.preparar({"cubero_hn":{"lips":m},"moose_lv":ve})
            prod.gravar()
            self.assertEqual(len(list(Path(pasta).glob("*.npy"))),1)
            self.assertEqual(prod.bytes,m._sub.nbytes)
            desc=json.loads(json.dumps(pacote))
            visto=Mapas(pasta).ler(desc)
            np.testing.assert_array_equal(np.asarray(visto["cubero_hn"]["lips"]),ref>0)
            self.assertEqual(visto["moose_lv"].opcoes_portateis(),ve.opcoes_portateis())
            del visto

    def test_guarda_ignora_limite_natural(self):
        m=engine.MascaraCompacta.de(sitk.GetArrayFromImage(imagem())>0)
        forma=m.shape
        self.assertEqual(motores.face_artificial({"vesicula":m},((0,16),(0,20),(0,24)),
                                                  forma,(1,1,1)), (None,None))
        self.assertEqual(motores.face_artificial({"vesicula":m},((5,16),(0,20),(0,24)),
                                                  forma,(1,1,1)), ("vesicula","z"))

    def test_caixa_fisica_ancora_e_margem(self):
        for ori in ("LPS","RAS","LPI","PSL"):
            img = sitk.DICOMOrient(imagem(),ori)
            a = sitk.GetArrayFromImage(img)
            base={"heart": engine.MascaraCompacta.de(a==3)}
            b=caixas.caixa_ancoras(img,base,("heart",),2)
            self.assertEqual(np.count_nonzero(a[tuple(slice(lo,hi) for lo,hi in b)]==3), np.count_nonzero(a==3))
            self.assertIsNone(caixas.caixa_ancoras(img,base,("quartodireito",),2))
    def test_tabela_de_classes_e_modelos(self):
        for task in motores.MODELOS:
            nomes=motores.estruturas(task)
            self.assertEqual(len(nomes),len(set(nomes)))
        self.assertEqual(motores.CADS558[4],"mandible")
        self.assertEqual(motores.CUBERO[6],"inner_ear")
        self.assertEqual(motores.MARGEM_DO_VE_MM,30)


if __name__ == "__main__":
    unittest.main(verbosity=2)
