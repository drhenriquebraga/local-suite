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
        # As duas fontes desenham o nervo em posições distantes; uma troca é visível na releitura.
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
