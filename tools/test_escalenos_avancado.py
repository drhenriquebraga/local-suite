"""Confere a entrega de seis escalenos pelos RTSTRUCTs reais do preset de cabeça e pescoço."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hn_study_protocol import E, OUTPUT, cube, np, pydicom, rois, series


# Uma ROI de fábrica por músculo e lado.
MUSCULOS = {
    "sternocleidomastoid_right": "Sclmast_R_ai",
    "sternocleidomastoid_left": "Sclmast_L_ai",
    "platysma_right": "Platysma_R_ai",
    "platysma_left": "Platysma_L_ai",
    "anterior_scalene_right": "Scalene_A_R_ai",
    "anterior_scalene_left": "Scalene_A_L_ai",
    "middle_scalene_right": "Scalene_M_R_ai",
    "middle_scalene_left": "Scalene_M_L_ai",
    "posterior_scalene_right": "Scalene_P_R_ai",
    "posterior_scalene_left": "Scalene_P_L_ai",
}

ROTULOS_TS = {
    1: "sternocleidomastoid_right", 2: "sternocleidomastoid_left",
    8: "platysma_right", 9: "platysma_left",
    12: "anterior_scalene_right", 13: "anterior_scalene_left",
    14: "middle_scalene_right", 15: "middle_scalene_left",
    16: "posterior_scalene_right", 17: "posterior_scalene_left",
}


class EscalenosNoStudy(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.tc = self.root / "tc"
        series(self.tc)
        # No DICOM HFS de series(), x crescente é esquerda do paciente.
        self.musculos = {}
        for i, chave in enumerate(MUSCULOS):
            esquerda = chave.endswith("_left")
            self.musculos[chave] = cube(4, 6 + (i // 2) * 11, 44 if esquerda else 10)
        self.outros = {"brain": cube(9, 37, 30)}

    def gravar(self, modo, protocolos, excluir=()):
        out = self.root / f"saida-{len(list(self.root.iterdir()))}"
        out.mkdir()
        arr = np.zeros(self.outros["brain"].shape, dtype=np.uint8)
        for numero, chave in ROTULOS_TS.items():
            self.assertEqual(E.TS_CLASS_MAP["headneck_muscles"][numero], chave)
            arr[self.musculos[chave]] = numero
        arr[cube(5, 45, 28)] = 7  # trapezius_left
        arr[cube(5, 15, 28)] = 20  # thyrohyoid_right
        rotulos = {"total_v3": self.outros, "cubero_hn": {"lips": cube(8, 21, 30)}}
        m = E._mascaras_do_arr(arr, "headneck_muscles", None, rotulos, False)
        self.assertNotIsInstance(m, E.SemEstrutura)
        self.assertTrue(set(ROTULOS_TS.values()) <= set(rotulos["headneck_muscles"].keys()))
        saida = OUTPUT.Saida(E, self.tc, out, "RS_Study.dcm", modalidade="CT", tasks=tuple(rotulos))
        resposta = saida.full_e_oar(rotulos, modo=modo, protocolos=protocolos,
                                    regioes=("cabeca_pescoco",), esforco="maximo", oar_fora=excluir,
                                    reto_jhu=False, coronaria_rocards=False)
        return pydicom.dcmread(resposta["oar"]), saida.grade()

    def test_rede_779_com_so_escalenos_tem_anatomia(self):
        arr = np.zeros(self.outros["brain"].shape, dtype=np.uint8)
        for numero, chave in ROTULOS_TS.items():
            if numero >= 12:
                arr[self.musculos[chave]] = numero
        cruas = {}
        resposta = E._mascaras_do_arr(arr, "headneck_muscles", None, cruas, False)
        self.assertNotIsInstance(resposta, E.SemEstrutura)
        escalenos = {k for n, k in ROTULOS_TS.items() if n >= 12}
        self.assertEqual(set(cruas["headneck_muscles"].keys()), escalenos)
        self.assertEqual(set(resposta), escalenos)
        vazio = E._mascaras_do_arr(np.zeros_like(arr), "headneck_muscles", None, {}, False)
        self.assertIsInstance(vazio, E.SemEstrutura)

    def test_avancado_preserva_nomes_lados_e_exclusao_individual(self):
        rt, grade = self.gravar("perso", ("cabeca_pescoco",))
        nomes = rois(rt)[0]
        self.assertTrue(set(MUSCULOS.values()) <= nomes, nomes)
        self.assertTrue({E.nome_clinico("trapezius_left"), E.nome_clinico("thyrohyoid_right")}.isdisjoint(nomes))
        cab = [pydicom.dcmread(f, stop_before_pixels=True) for f in sorted(self.tc.glob("*.dcm"))]
        raster = E._raster_do_dataset(rt, cab, grade, self.outros["brain"].shape, tuple(MUSCULOS.values()), None)
        for chave, nome in MUSCULOS.items():
            with self.subTest(estrutura=nome):
                m = np.asarray(raster[nome])
                alvo = self.musculos[chave]
                self.assertGreater(np.count_nonzero(m & alvo), 0.7 * np.count_nonzero(alvo))
                outros = [v for k, v in self.musculos.items() if k != chave]
                self.assertFalse(np.any(m & np.logical_or.reduce(outros)))
        for antigo_ou_atual in ("middle_scalene_left", "middle_scal_L_ai"):
            with self.subTest(exclusao=antigo_ou_atual):
                sem_um, _ = self.gravar("perso", ("cabeca_pescoco",), excluir=(antigo_ou_atual,))
                self.assertEqual(rois(sem_um)[0], nomes - {"Scalene_M_L_ai"})

    def test_preferencias_antigas_e_protecao_da_lamina_do_platisma(self):
        import radai_names
        import radai_sets
        legados = {"anterior_sc_L_ai": "Scalene_A_L_ai", "middle_scal_R_ai": "Scalene_M_R_ai",
                   "posterior_s_L_ai": "Scalene_P_L_ai", "sternocleid_R_ai": "Sclmast_R_ai",
                   "platysma_left_ts": "Platysma_L_ts"}
        for antigo, novo in legados.items():
            with self.subTest(nome=antigo):
                self.assertEqual(radai_names.atualizar_nomes_musculares({antigo:"NomeLocal"}), {novo:"NomeLocal"})
                self.assertEqual(radai_names.atualizar_nomes_musculares({antigo:"Antigo",novo:"MaisRecente"}),
                                 {novo:"MaisRecente"})
        self.assertEqual(radai_sets.chave_de_roi_antiga("middle_scal_L_ai"), "middle_scalene_left")
        for side in ("left", "right"):
            self.assertEqual(E.suavizacao_de("platysma_"+side), 0)

    def test_simples_e_auto_nao_promovem_mascaras_presentes(self):
        for modo, protocolos in (("auto", ()), ("perso", ("cabeca_pescoco_simples",))):
            with self.subTest(modo=modo):
                rt, _ = self.gravar(modo, protocolos)
                nomes = rois(rt)[0]
                self.assertIn(E.nome_clinico("lips"), nomes)
                self.assertTrue(set(MUSCULOS.values()).isdisjoint(nomes), nomes)


if __name__ == "__main__":
    unittest.main()
