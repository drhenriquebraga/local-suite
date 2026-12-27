"""Vértebras marcadas como alvo: escolha, cores e separação no RTSTRUCT, com exame sintético."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hn_study_protocol import series, E, OUTPUT
import numpy as np
import pydicom
import radai_batch as batch
import radai_modes as modes
import radai_queue_state as fila
import radai_vertebras as v


def pedido(**k):
    return dict({"modo": "perso", "modalidade": "CT", "protocolos": ["coluna"], "pasta": "x", "uid": "1.2"}, **k)


class Escolha(unittest.TestCase):
    def test_codigos(self):
        self.assertEqual(len(v.CODIGOS), 25)
        self.assertEqual(v.normalizar(["l1", " T10 ", "T10", "X9", None, "T13", "S"]), ("T10", "L1", "S"))
        self.assertEqual(v.normalizar("T11; t9"), ("T9", "T11"))
        for ruim in (None, 5, {}, "", [[]]):
            self.assertEqual(v.normalizar(ruim), ())
        self.assertEqual(v.chaves(("C1", "S")), ("vertebrae_C1", "sacrum"))
        self.assertTrue(set(v.chaves(v.CODIGOS)) <= set(E.TS_MAP) | {"sacrum"})

    def test_vermelhos_que_se_distinguem(self):
        cor = np.array(v.VERMELHOS, float)
        self.assertTrue((cor[:, 0] > cor[:, 1:].max(1) + 40).all())
        for i in range(len(cor)):
            self.assertGreater(np.linalg.norm(cor[i] - cor[(i + 1) % len(cor)]), 90, i)
            for j in range(i):
                self.assertGreater(np.linalg.norm(cor[i] - cor[j]), 45, (i, j))
        self.assertEqual(set(v.cores(v.CODIGOS).values()), set(v.VERMELHOS))
        duas = v.cores(["T9", "T8"])
        self.assertEqual((len(duas), duas["vertebrae_T8"], duas["vertebrae_T9"]), (25, *v.VERMELHOS[:2]))

        nenhuma = [v.cores(())[k] for k in v.chaves(v.CODIGOS)]
        self.assertEqual(set(nenhuma), set(v.OSSO))
        self.assertTrue(all(a != b for a, b in zip(nenhuma, nenhuma[1:])))

    def test_so_vale_no_protocolo_dele(self):
        e = batch.escolha_da_serie(pedido(vertebras_alvo=["T10", "L1"]))
        self.assertEqual(e["vertebras_alvo"], ("T10", "L1"))
        self.assertTrue({*v.chaves(v.CODIGOS), "sacrum", "spinal_cord", "heart", "vertebrae_body", "intervertebral_discs"} <= batch.escopo_da_escolha(e))
        self.assertFalse(v.GRUPOS & batch.escopo_da_escolha(e))

        junto = batch.escopo_da_escolha(batch.escolha_da_serie(pedido(protocolos=["abdome", "coluna"])))
        self.assertFalse(v.GRUPOS & junto)
        self.assertIn("vertebrae_lumbar", batch.escopo_da_escolha(batch.escolha_da_serie(pedido(protocolos=["abdome"]))))
        for outro in (dict(protocolos=["abdome"]), dict(modo="auto"), dict(protocolos=[])):
            self.assertEqual(batch.escolha_da_serie(pedido(vertebras_alvo=["T10"], **outro))["vertebras_alvo"], ())
        derivada = batch.escolha_da_serie(pedido(protocolos=[], personalizado_derivado=True, vertebras_alvo=["C7"],
                                                 origem_personalizada={"protocolos": ["coluna"]}))
        self.assertEqual(derivada["vertebras_alvo"], ("C7",))

    def test_previa_mostra_cada_vertebra(self):
        def nomes(**k):
            return [x["nome"] for x in batch.previa_da_entrega(pedido(**k))["oar"]["estruturas"]]
        sem, com = nomes(), nomes(vertebras_alvo=["T10", "L1"])
        self.assertEqual(sem, com)
        self.assertEqual([n for n in sem if n.startswith("Vertebrae_")], ["Vertebrae_%s_ai" % c for c in v.CODIGOS[:-1]])
        self.assertEqual({"Sacrum_ai", "SpinalCord_ai", "CaudaEquina_ai", "Heart_ai", "Esophagus_ai", "Kidney_L_ai"} - set(sem), set())
        self.assertNotIn("Vertebrae_T9_ai", nomes(oar_fora=["vertebrae_T9"]))

        rm = nomes(modalidade="MR", protocolos=["coluna_rm"], vertebras_alvo=["T10"])
        self.assertEqual([n for n in rm if n.startswith("Vertebrae_")], ["Vertebrae_%s_ai" % c for c in v.CODIGOS[:-1]])
        self.assertEqual({"Sacrum_ai", "SpinalCord_ai"} - set(rm), set())
        self.assertNotIn("Heart_ai", rm)

    def test_a_escolha_passa_pela_fila_e_pelo_arquivo_dela(self):
        for extra, espera in (({}, ["T10", "L1"]), ({"protocolos": ["abdome"]}, None), ({"modo": "auto"}, None)):
            s, = batch._com_escolhas_da_tela({"series": [pedido(vertebras_alvo=["l1", "T10", "zz"], **extra)]})
            self.assertEqual(s.get("vertebras_alvo"), espera)
        self.assertIn("vertebras_alvo", fila._ESCOLHA)
        self.assertIn("vertebras_alvo", fila.ESCOLHA_PERSISTIDA)
        a, b = (fila._projecao_da_escolha(pedido(vertebras_alvo=x)) for x in (["T10"], ["T11"]))
        self.assertNotEqual(a, b)

    def test_a_tela_recebe_a_lista_e_as_cores(self):
        for modalidade, cod in (("CT", "coluna"), ("MR", "coluna_rm")):
            p, = [p for p in batch.opcoes_da_tela(modalidade)["protocolos"] if p.get("expande") == "vertebras"]
            self.assertEqual((p["cod"], p["rotulo"]), (cod, "Coluna"))
            self.assertEqual([len(x) for x in p["vertebras"]], [7, 12, 5, 1])
            self.assertEqual(p["cores_alvo"][0], list(v.VERMELHOS[0]))
        self.assertEqual({p["cod"] for p in modes.PROTOCOLOS if p.get("expande")}, v.PROTOCOLOS)


class Entrega(unittest.TestCase):
    def test_cada_vertebra_na_sua_roi_e_a_marcada_em_vermelho(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            series(root / "tc")
            forma = None
            from test_hn_study_protocol import cube
            forma = cube(5, 20, 20).shape
            z, y, x = np.ogrid[:forma[0], :forma[1], :forma[2]]
            def bloco(a, b):
                return (z >= a) & (z < b) & (abs(y - forma[1] // 2) < 7) & (abs(x - forma[2] // 2) < 7)
            passo = max(forma[0] // 4, 2)
            mapas = {"total_v3": {"vertebrae_" + n: bloco(i * passo, (i + 1) * passo) for i, n in enumerate(("L1", "T12", "T11", "T10"))}}
            saida = OUTPUT.Saida(E, root / "tc", root, "RS_RadAI_20200101_12345678.dcm", tasks=["total_v3"],
                                 versao="teste", suavizar_mm=0, modalidade="CT")
            res = saida.full_e_oar(mapas, modo="perso", protocolos=["coluna"], prv_da=False, vertebras_alvo=("T9", "T11", "T12"))

            self.assertEqual(res["rois_sem_contorno"], ["vertebrae_T9"])
            ds = pydicom.dcmread(res["entregue"])
            nome = {r.ROINumber: r.ROIName for r in ds.StructureSetROISequence}
            cor = {nome[c.ReferencedROINumber]: tuple(int(i) for i in c.ROIDisplayColor) for c in ds.ROIContourSequence}
            cortes = {nome[c.ReferencedROINumber]: {round(float(k.ContourData[2]), 2) for k in c.ContourSequence}
                      for c in ds.ROIContourSequence if "ContourSequence" in c}
            self.assertEqual(set(cortes), {"Vertebrae_%s_ai" % c for c in ("L1", "T10", "T11", "T12")})
            self.assertEqual(cor, {"Vertebrae_T11_ai": v.VERMELHOS[1], "Vertebrae_T12_ai": v.VERMELHOS[2],
                                   "Vertebrae_T10_ai": v.cores(())["vertebrae_T10"], "Vertebrae_L1_ai": v.cores(())["vertebrae_L1"]})

            self.assertEqual({len(c) for c in cortes.values()}, {passo})
            self.assertEqual(len(set().union(*cortes.values())), 4 * passo)
            nota = {nome[r.ReferencedROINumber]: str(getattr(r, "ROIObservationDescription", "")) for r in ds.RTROIObservationsSequence}
            self.assertIn("alvo", nota["Vertebrae_T11_ai"])
            self.assertNotIn("alvo", nota["Vertebrae_T10_ai"])

            res = OUTPUT.Saida(E, root / "tc", root, "RS_RadAI_20200101_87654321.dcm", tasks=["total_v3"], versao="teste",
                               suavizar_mm=0, modalidade="CT").full_e_oar(mapas, modo="perso", protocolos=["coluna"], prv_da=False)
            ds = pydicom.dcmread(res["entregue"])
            self.assertEqual({r.ROIName for r in ds.StructureSetROISequence}, set(cortes))
            self.assertEqual({tuple(int(i) for i in c.ROIDisplayColor) for c in ds.ROIContourSequence}, set(v.OSSO))
            self.assertEqual(res["rois_sem_contorno"], [])

            proprio = {"id": "meu", "nome": "Meu", "modalidade": "CT", "estruturas": ["Vertebrae_T10_ai", "Vertebrae_L1_ai"], "merges": []}
            res = OUTPUT.Saida(E, root / "tc", root, "RS_RadAI_20200101_11112222.dcm", tasks=["total_v3"], versao="teste",
                               suavizar_mm=0, modalidade="CT").full_e_oar(mapas, modo="perso", protocolo=proprio, prv_da=False)
            ds = pydicom.dcmread(res["entregue"])
            self.assertEqual({r.ROIName for r in ds.StructureSetROISequence}, {"Vertebrae_T10_ai", "Vertebrae_L1_ai"})
            with patch.object(batch, "protocolo_proprio_da_escolha", return_value=proprio):
                previa = batch.previa_da_entrega(pedido(protocolos=[], protocolo_proprio="meu"))
            self.assertEqual({x["nome"] for x in previa["oar"]["estruturas"]}, {"Vertebrae_T10_ai", "Vertebrae_L1_ai"})


if __name__ == "__main__":
    unittest.main()
