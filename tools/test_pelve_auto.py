"""Roteamento com cabeçalhos e máscaras artificiais. Usar pasta temporária de exames."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import warnings

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hn_study_protocol import E, OUTPUT, cube, series, rois, pydicom
import radai_topography as topo
import radai_v9_motores as motores


class PelveAuto(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.root = Path(pasta.name)
        self.ct = self.root / "sort"
        series(self.root / "entrada")
        E.copy_sorted(sorted((self.root / "entrada").glob("*.dcm")), self.ct)
        self.files = sorted(self.ct.glob("slice_*.dcm"))
        self.uid = str(pydicom.dcmread(self.files[0]).SeriesInstanceUID)
        self.base = dict(modo="auto", modalidade="CT", protocolos=(), tasks={})
        self.reg = ("abdome", "pelve")

    def paciente(self, *valores):
        for i, f in enumerate(self.files):
            ds = pydicom.dcmread(f)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                if valores[i % len(valores)] is not None:
                    ds.PatientSex = valores[i % len(valores)]
                elif "PatientSex" in ds:
                    del ds.PatientSex
                ds.SeriesDescription = "FEMALE PROSTATA M"
                ds.save_as(f, enforce_file_format=True)

    def perfil(self):
        return topo.rotear_pelve_auto(self.base, self.reg, self.ct, self.uid)

    def test_aliases_e_conflitos_na_serie(self):
        for sexos, expected in [
                (("M", " Male ", "Masc", "masc.", "Masculino", "m"), "prostata"),
                (("F", "Female", "Fem", "fem.", "feminino", "f"), "ginecologica"),
                ((None, "", "F"), "ginecologica"),
                ((None, ""), "pelve"), (("O",), "pelve"), (("F", "M"), "pelve"),
                (("Male", "FEMALE"), "pelve"), (("M", "UNKNOWN"), "pelve")]:
            with self.subTest(sexos=sexos):
                self.paciente(*sexos)
                e = self.perfil()
                self.assertEqual(e["pelve_auto"], expected)
                self.assertNotIn("pelve_auto", self.base)
                self.assertEqual("cads_556_prostate" in motores.pedidos(e, self.reg), expected == "prostata")
        self.paciente("M")
        self.assertEqual(topo.rotear_pelve_auto(self.base, self.reg, self.ct, "1.2.9")["pelve_auto"], "pelve")
        self.files[-1].write_bytes(b"ilegivel")
        self.assertEqual(self.perfil()["pelve_auto"], "pelve")

    def test_modalidade_topografia_e_modo(self):
        with patch.object(topo, "_perfil_pelve_dicom", side_effect=AssertionError):
            for escolha, reg in [(dict(self.base, modalidade="MR"), self.reg),
                                  (dict(self.base, modo="perso"), self.reg),
                                  (self.base, ("torax",)), (self.base, ())]:
                self.assertIs(topo.rotear_pelve_auto(escolha, reg, self.ct, self.uid), escolha)
        self.assertNotIn("cads_556_prostate", motores.pedidos(self.base, self.reg))
        e = dict(self.base, pelve_auto="prostata")
        self.assertNotIn("cads_556_prostate", motores.pedidos(e, ("torax",)))
        self.assertNotIn("cads_556_prostate", motores.pedidos(dict(e, tasks={"cads_556_prostate": False}), self.reg))

    def test_previa_indica_condicao_sem_abrir_dicom(self):
        import radai_batch as lote
        with patch.object(topo, "_perfil_pelve_dicom", side_effect=AssertionError):
            previa = lote.previa_da_entrega(dict(modo="auto", modalidade="CT"))
        self.assertIn("PatientSex", previa["nota"])
        for chave in ("prostate", "seminal_vesicles"):
            itens = [v for v in previa["oar"]["estruturas"] if v["chave"] == chave]
            self.assertEqual(len(itens), 1)
            self.assertIn("DICOM", itens[0]["condicao"])

    def test_perfis_c19_e_avulsas(self):
        import radai_batch as batch
        import radai_pelve as p
        for perfil, (base, _, chave, _, nome) in p.PERFIS.items():
            serie = dict(modo="perso", modalidade="CT", protocolos=[perfil], tasks={chave:1})
            # GUARDA: sem o patch o pedido segue na série; é a execução que recusa e diz o que faltou.
            for instalado in (False, True):
                with patch.object(p, "disponivel", return_value=instalado):
                    e = batch.escolha_da_serie(serie)
                    self.assertEqual(e["pelve_c19"], dict(perfil=perfil, avulsa=False))
                    self.assertEqual(e["protocolos"], (base,))
                    self.assertFalse(p.CHAVES & set(e["tasks"]))
                    self.assertTrue(batch.escolha_da_serie(dict(serie, protocolos=[base]))["pelve_c19"]["avulsa"])
                    for sem in (dict(serie, tasks={chave:0}), dict(serie, modalidade="MR")):
                        self.assertNotIn("pelve_c19", batch.escolha_da_serie(sem))
                    dois = batch.escolha_da_serie(dict(serie, tasks={k:1 for k in p.CHAVES}))
                    self.assertEqual(dois["pelve_c19"], dict(perfil=None, conflito=True))
            for avulsa in (False, True):
                with self.subTest(perfil=perfil, avulsa=avulsa):
                    pr, nodes = cube(4,21,23), np.zeros((16,64,64), bool)
                    nodes[5:11, 24:42, 22:40] = True
                    partes = np.zeros(nodes.shape, np.uint8)
                    for i in range(1, 10):
                        partes[:, 24+(i-1)//3*6:30+(i-1)//3*6, 22+(i-1)%3*6:28+(i-1)%3*6] = i
                    extras = p.estruturas(perfil, avulsa=avulsa, primario_confiavel=True,
                                          cadeias=nodes, uniao=pr|nodes, primario=pr,
                                          separadas=np.where(nodes, partes, 0))
                    self.assertEqual(tuple(sorted(extras)), tuple(sorted(p.entregas(perfil, avulsa))))
                    mapas = {"total_v3":{"urinary_bladder":cube(4,11,11)}}
                    writer = OUTPUT.Saida(E, self.ct, self.root, "RS_"+perfil+str(avulsa)+".dcm",
                                          modalidade="CT", tasks=list(mapas), suavizar_mm=1.5)
                    res = writer.full_e_oar(mapas, modo="perso", protocolos=(base,), regioes=self.reg,
                                            extras=p.juntar(None,extras), esforco="maximo", reto_jhu=False)
                    nomes, contornos, _ = rois(pydicom.dcmread(res["entregue"]))
                    self.assertEqual(nomes & p._NOMES, set(extras))
                    self.assertTrue(nomes - set(extras))
                    for n in extras:
                        self.assertTrue(contornos[n].ContourSequence)

    def test_pedido_e_rtstruct_relido(self):
        for valor in ("M", "F", "O"):
            with self.subTest(valor=valor):
                self.paciente(valor)
                e = self.perfil()
                mapas = {"total_v3": {"urinary_bladder": cube(4, 11, 11), "prostate": cube(5, 28, 29)}}
                cads = {"prostate": cube(5, 28, 33), "seminal_vesicle": cube(6, 25, 19)}
                with patch.object(motores, "contornar", return_value=cads) as motor:
                    motores.executar_selecao(e, self.reg, None, mapas, device="cpu")
                    self.assertEqual(motor.call_count, int(valor == "M"))
                    if valor == "M":
                        self.assertEqual(motor.call_args.kwargs["destinos"], set(cads))

                mapas["cads_556_prostate"] = cads
                writer = OUTPUT.Saida(E, self.ct, self.root, "RS_"+valor+".dcm", modalidade="CT",
                                      tasks=list(mapas), suavizar_mm=1.5)
                res = writer.full_e_oar(mapas, modo="auto", pelve_auto=e["pelve_auto"], regioes=self.reg,
                                        esforco="maximo", reto_jhu=False)
                nomes, _, obs = rois(pydicom.dcmread(res["entregue"]))
                self.assertEqual("SeminalVes_ai" in nomes, valor == "M", nomes)
                self.assertEqual("ProstaticArea_ai" in nomes, valor == "M", nomes)
                self.assertTrue(any("Bladder" in n for n in nomes), nomes)
                if valor == "M":
                    self.assertIn("CADS 556", obs["ProstaticArea_ai"].ROIObservationDescription)


if __name__ == "__main__":
    unittest.main()
