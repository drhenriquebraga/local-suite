"""O que o Watcher preparou, no Rodar agora e no Click AI Studio: entrega direta, estimativa e edição guardada."""
import glob
import os
import unittest
from unittest import mock

import test_estudo_formato as T
import numpy as np
import pydicom

import engine
import radai_batch as B
import radai_contour_edit as editor
import radai_entrega_pronta as P
import radai_estudo_formato as F
import radai_guarda as G
import radai_vertebras

T.PACIENTE.update(StudyDate="20200101", StudyTime="101112", StudyID="1", SeriesNumber=2, PatientSex="O")
bloco = T.bloco
OPCOES = {"tasks": [{"task": "vertebrae"}], "protocolos": [], "protocolos_sem_extras_de_tronco": [], "ligadas_de_fabrica": []}


class Base(unittest.TestCase):
    def setUp(self):
        for m in (mock.patch.dict(os.environ, RADAI_TPS_DESTINO="eclipse"), mock.patch.object(G, "_opcoes", return_value=OPCOES)):
            m.start()
            self.addCleanup(m.stop)
        self.serie = T.Serie()
        self.uid = str(self.serie.uid)

    def dados(self, **k):
        return dict(uid=self.uid, pasta=self.serie.pasta, curto=self.uid[-8:], date="20200101", pid="X", cortes=12,
                    modalidade="CT", modo="personalizado", **k)


class Entrega(Base):
    def setUp(self):
        super().setUp()
        self.chaves = {radai_vertebras.chave(c): "Vertebra_%s" % c for c in ("L3", "L4")}
        rt = self.serie.rt([(n, bloco(2 + 4 * i, 5 + 4 * i, 5, 5, 20, 20)) for i, n in enumerate(self.chaves.values())])
        s = self.dados(protocolos=["coluna"], tasks={"vertebrae": 1})
        ok, motivo = G.guardar_entrega(self.serie.pasta, self.uid, G.assinatura_da_escolha(s), "oar", rt, dict(
            nomes=dict(chaves=self.chaves, origem={}), estruturas=sorted(self.chaves.values()), lados=[], faltou=[],
            campos=dict(tasks=["vertebrae"], tasks_ok=["vertebrae"], finished="velho", cortes=12)))
        self.assertTrue(ok, motivo)
        self.pedido = s

    def test_a_coluna_com_a_vertebra_marcada_so_troca_cor_e_descricao(self):
        s = dict(self.pedido, vertebras_alvo=["L3"])
        pronta = P.achar(s)
        self.assertEqual(pronta["recolorir"], ["L3"])
        r = P.entregar(s, pronta, None, "ESTACAO")
        ds = pydicom.dcmread(os.path.join(self.serie.pasta, r["rs"]))
        cores = {str(a.ROIName): list(c.ROIDisplayColor) for a, c in zip(ds.StructureSetROISequence, ds.ROIContourSequence)}
        certas = radai_vertebras.cores(["L3"])
        for k, nome in self.chaves.items():
            self.assertEqual(cores[nome], list(certas[k]))
        notas = [str(o.get("ROIObservationDescription", "")) for o in ds.RTROIObservationsSequence]
        self.assertTrue(notas[0])
        self.assertNotEqual(notas[0], notas[1])
        self.assertEqual((r["estruturas"], r["aviso_pronto"]), (2, P.AVISO))

    def test_a_mesma_escolha_sai_direto_e_refazer_do_zero_nao(self):
        self.assertEqual(P.achar(self.pedido)["recolorir"], [])
        self.assertIsNone(P.achar(dict(self.pedido, do_zero=True)))
        self.assertIsNone(P.achar(dict(self.pedido, vertebras_alvo=["T8"])))

    def test_a_previa_conta_so_o_que_falta(self):
        with mock.patch.object(G, "resumo", return_value=dict(rodada=1, prontas=["total"], editadas=0)), \
                mock.patch.object(B, "tasks_previstas", return_value=["total", "vertebrae"]), \
                mock.patch.object(P, "tarefas_guardadas", return_value={"total"}):
            self.assertEqual(P.previa([self.pedido])[self.uid], dict(rodada=1, prontas=["total"], editadas=0, direto=True, faltam=[]))
            outra = P.previa([dict(self.pedido, protocolos=["torax"])])[self.uid]
            self.assertEqual((outra["direto"], outra["faltam"]), (False, ["vertebrae"]))
            self.assertEqual(P.previa([dict(self.pedido, do_zero=True)])[self.uid]["faltam"], ["total", "vertebrae"])


class Estudio(Base):
    def setUp(self):
        super().setUp()
        self.serie.gravar([("Heart_ai", bloco(2, 8, 4.5, 4.5, 34.5, 32.5)), ("Liver_ai", bloco(6, 9, 5, 5, 20, 20)),
                           ("PRV_DA_ai", bloco(3, 7, 10.3, 10.2, 14.7, 15.1))],
                          chaves={"heart": "Heart_ai", "liver": "Liver_ai", "prv_da": "PRV_DA_ai"})
        self.s = editor.Session(self.serie.pasta, self.uid, sorted(glob.glob(self.serie.pasta + "/*.dcm")))
        self.s.import_rs(editor.PREPARED)

    def por_nome(self):
        return {r["name"]: r["id"] for r in self.s.state()["rois"]}

    def rs(self, recibo):
        return [str(r.ROIName) for r in pydicom.dcmread(os.path.join(self.serie.pasta, recibo["basename"])).StructureSetROISequence]

    def test_abre_sem_rtstruct_e_grava_so_as_pedidas_sem_mexer_no_nifti(self):
        estado, antes = self.s.state(), self.serie.conjuntos()
        self.assertTrue(estado["prepared"])
        self.assertEqual(estado["source_rtstruct"], editor.PREPARED)
        self.assertNotIn("read_only", estado)
        self.assertEqual(self.rs(self.s.save([self.por_nome()["Heart_ai"]])), ["Heart_ai"])
        self.assertEqual(self.serie.conjuntos(), antes)

    def test_editar_somar_renomear_e_o_watcher_nao_passa_por_cima(self):
        ids = self.por_nome()
        self.s.stroke(ids["Liver_ai"], "axial", 7, [[0.58, 0.75], [0.65, 0.75]], 8)
        editado = self.s.mask(ids["Liver_ai"]).copy()
        self.s.rename(ids["PRV_DA_ai"], "PRV_meu")
        novo = self.s.new_roi("Nova", [1, 200, 3])
        novo = novo if isinstance(novo, int) else self.por_nome()["Nova"]
        self.s.stroke(novo, "axial", 4, [[0.77, 0.75], [0.85, 0.75]], 8)
        recibo = self.s.save([ids["Liver_ai"], novo])
        self.assertEqual(sorted(self.rs(recibo)), ["Liver_ai", "Nova"])
        marcadas = {r["name"]: r["hand_edited"] for r in recibo["rois"]}
        self.assertEqual(marcadas, {"Heart_ai": False, "Liver_ai": True, "PRV_meu": True, "Nova": True})
        F.gravar(self.serie.pasta, self.uid, [dict(rt=self.serie.rt([("Liver_ai", bloco(6, 9, 5, 5, 9, 9)), ("Lung_ai", bloco(1, 3, 5, 5, 9, 9))]),
                                                   chaves={"liver": "Liver_ai", "lung": "Lung_ai"})], ("anatomia",), malhas=False, manter="tudo")
        outra = editor.Session(self.serie.pasta, self.uid, self.s.geo["files"])
        outra.import_rs(editor.PREPARED)
        de = {r["name"]: r["id"] for r in outra.state()["rois"]}
        self.assertEqual(sorted(de), ["Heart_ai", "Liver_ai", "Lung_ai", "Nova", "PRV_meu"])
        np.testing.assert_array_equal(outra.mask(de["Liver_ai"]), editado)

        self.s.mask(ids["Heart_ai"])
        self.s.stroke(ids["Liver_ai"], "axial", 7, [[0.19, 0.85], [0.27, 0.85]], 8)
        self.s.save([ids["Liver_ai"]])
        final = {e["nome"] for e in self.serie.abrir().estruturas}
        self.assertEqual(final, {"Heart_ai", "Liver_ai", "Lung_ai", "Nova", "PRV_meu"})

    def test_nada_a_vista_diz_o_que_fazer(self):
        with self.assertRaises(editor.EditError) as erro:
            self.s.save([])
        self.assertEqual(erro.exception.code, "NO_SELECTION")

    def test_edicao_de_um_rtstruct_tambem_vai_ao_nifti(self):
        rt = pydicom.dcmread(self.serie.rt([("Liver_ai", bloco(6, 9, 5, 5, 20, 20))]))
        rt.StructureSetROISequence[0].ReferencedFrameOfReferenceUID = self.serie.quadro
        rt.save_as(os.path.join(self.serie.pasta, "RS_x.dcm"))
        s = editor.Session(self.serie.pasta, self.uid, self.s.geo["files"])
        s.import_rs(next(f["id"] for f in s.state()["rs_files"] if f["name"] == "RS_x.dcm"))
        n = s.state()["rois"][0]["id"]
        s.stroke(n, "axial", 7, [[0.58, 0.75], [0.65, 0.75]], 8)
        s.save()
        self.assertEqual({e["nome"]: bool(e.get("editada")) for e in self.serie.abrir().estruturas},
                         {"Heart_ai": False, "Liver_ai": True, "PRV_DA_ai": False})


if __name__ == "__main__":
    unittest.main(verbosity=1)
