"""Verifica o acabamento das glândulas na grade DICOM, inclusive com nomes da estação."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hn_study_protocol import E, OUTPUT, SETS, cube, np, pydicom, rois, series
from radai_geom import Grade
from radai_velocidade_tc import NIVEIS


class ParotidasCubero(unittest.TestCase):
    def test_releitura_sem_osso_e_com_nome_da_estacao(self):
        k = "parotid_gland_left"
        glandula = cube(3, 21, 39) | cube(5, 23, 40) | cube(7, 21, 39)
        mandibula = cube(4, 19, 37)
        arco = cube(7, 25, 41)
        self.assertTrue((glandula & mandibula).any())
        self.assertTrue((glandula & arco).any())
        cruas = {"cubero_hn": {k: glandula},
                 "cads_558": {"mandible": mandibula},
                 "total_v3": {"brain": cube(10, 25, 30), "vertebrae_C3": arco}}
        with tempfile.TemporaryDirectory() as work:
            raiz = Path(work)
            pasta = raiz / "CT"
            series(pasta)
            cab = [pydicom.dcmread(f, stop_before_pixels=True) for f in sorted(pasta.glob("*.dcm"))]
            nome_osso = E.nome_clinico("mandible")
            proprio = {"id": "pescoço", "nome": "Pescoço", "modalidade": "CT",
                       "estruturas": ["parotid_lnl_left", "mandible"],
                       "merges": [{"nome": "Glande", "de": ["parotid_lnl_left"]},
                                  {"nome": "GlandeOsso", "de": ["parotid_lnl_left", "mandible"]}]}
            for esforco, (mm, _) in NIVEIS.items():
                with self.subTest(esforco=esforco):
                    saida = OUTPUT.Saida(E, pasta, raiz, "RS_"+esforco+".dcm", tasks=list(cruas),
                                         modalidade="CT", suavizar_mm=1.5)
                    with patch.object(SETS, "nomes_proprios_em_vigor", return_value={"Parotid_L_ai": "ParotidaE"}):
                        res = saida.full_e_oar(cruas, modo="perso", protocolo=proprio,
                                              regioes=("cabeca_pescoco",), esforco=esforco, base_tc_mm=mm,
                                              arcos_costais_moose=False, reto_jhu=False, coronaria_rocards=False)
                    ds = pydicom.dcmread(res["entregue"])
                    nomes, _, obs = rois(ds)
                    self.assertIn("ParotidaE", nomes)
                    self.assertIn("Cubero", obs["ParotidaE"].ROIObservationDescription)
                    self.assertNotIn("Parotid_R_ai", nomes)
                    r = E._raster_do_dataset(ds, cab, saida.grade(), glandula.shape,
                                             ("ParotidaE", nome_osso, "Glande", "GlandeOsso"), None)
                    osso = np.asarray(r[nome_osso])
                    veto = mandibula | arco | osso
                    for nome in ("ParotidaE", "Glande"):
                        esquerda = np.asarray(r[nome])
                        self.assertGreater(esquerda.sum(), glandula.sum() // 3)
                        self.assertFalse((esquerda & veto).any())
                    self.assertGreater((np.asarray(r["GlandeOsso"]) & osso).sum(), osso.sum() * 0.9)

    def test_origem_exclusoes_e_acabamento_de_estruturas_finas(self):
        from radai_fontes_v9 import alvos_do_protocolo
        k = "parotid_gland_left"
        self.assertEqual(alvos_do_protocolo(["parotid_lnl_left"]), {"cubero_hn": {k}})
        self.assertEqual(E.suavizacao_de(k), E._S_PARENQUIMA)
        self.assertEqual(E.suavizacao_de(k+"@cub"), E.suavizacao_de(k))
        self.assertEqual(E.suavizacao_de(k), E.suavizacao_de(k+"@ts"))
        self.assertEqual(E.suavizacao_de("optic_nerve_left@cub"), E.suavizacao_de("optic_nerve_left"))
        self.assertEqual(E.suavizacao_de("tmj_right@cub"), E.suavizacao_de("skull"))
        m = cube(3, 40, 40)
        for origem, alvos in (({k: "cads_558"}, {k}), ({k: "cubero_hn"}, set())):
            self.assertFalse(E.vetos_das_parotidas({k: m, "mandible": m}, origem, Grade((3, 2, 2)), alvos))


if __name__ == "__main__":
    unittest.main()
