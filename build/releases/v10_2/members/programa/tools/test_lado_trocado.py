"""O lado das estruturas: a conta no RTSTRUCT, o caminho até o cartão da fila e o que fica gravado."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
import numpy as np
import pydicom
from pydicom.dataset import Dataset
import test_fila_simulacao as Sim
import radai_lado
import radai_phrases

F, Q = Sim.F, Sim.Q
AVISO = [{"tipo": "par", "nomes": ["Kidney_L_ai", "Kidney_R_ai"], "mm": 52.0}]


def rtstruct(rois, plano="axial"):
    """rois: nome → centro em X, em mm; None é a ROI sem contorno."""
    ds = Dataset()
    ds.StructureSetROISequence, ds.ROIContourSequence = [], []
    for n, (nome, x) in enumerate(rois.items(), 1):
        a, c = Dataset(), Dataset()
        a.ROINumber, a.ROIName, c.ReferencedROINumber = n, nome, n
        if x is not None:
            c.ContourSequence = []
            for z in (0, 3, 6):
                p = Dataset()
                p.ContourGeometricType, p.NumberOfContourPoints = "CLOSED_PLANAR", 4
                p.ContourData = ([x - 5, 0, z, x + 5, 0, z, x + 5, 10, z, x - 5, 10, z] if plano == "axial"
                                 else [x - 3 + z, 0, 0, x - 3 + z, 9, 0, x - 3 + z, 9, 9, x - 3 + z, 0, 9])
                c.ContourSequence.append(p)
        ds.StructureSetROISequence.append(a)
        ds.ROIContourSequence.append(c)
    bruto = io.BytesIO()
    ds.save_as(bruto, implicit_vr=True, little_endian=True)
    return pydicom.dcmread(io.BytesIO(bruto.getvalue()), force=True)


def conferir(rois, nomes=None, **k):
    return radai_lado.conferir(rtstruct(rois, **k), nomes or {n: n for n in rois})


def resumo(avisos):
    return [(a["tipo"], a["nomes"], a["mm"]) for a in avisos]


class Conta(unittest.TestCase):
    def test_par_trocado_e_par_certo(self):
        for plano in ("axial", "sagital"):
            self.assertEqual(resumo(conferir({"kidney_left": -26, "kidney_right": 26}, plano=plano)),
                             [("par", ["kidney_left", "kidney_right"], 52.0)])
            self.assertEqual(conferir({"kidney_left": 26, "kidney_right": -26}, plano=plano), [])

    def test_par_colado_na_linha_media_nao_avisa(self):
        for dif in (3, 0, -3):
            self.assertEqual(conferir({"iliac_artery_left": -dif / 2, "iliac_artery_right": dif / 2}), [], dif)
        self.assertEqual(len(conferir({"iliac_artery_left": -2, "iliac_artery_right": 2})), 1)

    def test_o_nome_da_clinica_nao_conta(self):
        rois = {"Rim E": -30, "Rim D": 30}
        self.assertEqual(resumo(conferir(rois, {"kidney_left": "Rim E", "kidney_right": "Rim D"})),
                         [("par", ["Rim E", "Rim D"], 60.0)])
        self.assertEqual(conferir({"kidney_left": -30, "kidney_right": 30},
                                  {"kidney_right": "kidney_left", "kidney_left": "kidney_right"}), [])

    def test_so_um_lado(self):
        meio = {"vertebrae_L1": 0}
        self.assertEqual(conferir(dict(meio, kidney_left=-15)), [])
        self.assertEqual(resumo(conferir(dict(meio, kidney_left=-16))), [("sozinha", ["kidney_left"], 16.0)])
        self.assertEqual(resumo(conferir({"spinal_cord": 100, "kidney_right": 120})), [("sozinha", ["kidney_right"], 20.0)])
        self.assertEqual(conferir({"kidney_left": -90}), [], "sem linha média não há com que comparar")
        self.assertEqual(conferir(dict(meio, heart_ventricle_right=38)), [], "câmara do coração passa da linha média")

    def test_figado_e_baco(self):
        self.assertEqual(resumo(conferir({"liver": 60, "spleen": -80})), [("figado", ["liver", "spleen"], 140.0)])
        self.assertEqual(conferir({"liver": -60, "spleen": 80}), [])
        self.assertEqual(conferir({"liver": 60}), [])

    def test_roi_vazia_costelas_e_niveis(self):
        self.assertEqual(conferir({"kidney_left": -30, "kidney_right": None}), [])
        self.assertEqual(resumo(conferir({"rib_left_1": -40, "rib_right_1": 40, "Lvl_II_L": -20, "Lvl_II_R": 20})),
                         [("par", ["Lvl_II_L", "Lvl_II_R"], 40.0), ("par", ["rib_left_1", "rib_right_1"], 80.0)])

    def test_serie_real_em_quatro_posicoes(self):
        """Da máscara ao arquivo entregue: supino, prono e pés primeiro usam a posição gravada na imagem."""
        import engine
        from radai_output import Saida
        from test_hn_study_protocol import series, cube
        with tempfile.TemporaryDirectory() as tmp:
            for posicao, eixo in (("HFS", [1, 0, 0, 0, 1, 0]), ("HFP", [-1, 0, 0, 0, -1, 0]),
                                  ("FFS", [-1, 0, 0, 0, 1, 0]), ("FFP", [1, 0, 0, 0, -1, 0])):
                pasta = Path(tmp) / posicao
                series(pasta)
                for arq in pasta.iterdir():
                    ds = pydicom.dcmread(arq)
                    ds.ImageOrientationPatient, ds.PatientPosition = eixo, posicao
                    ds.ImagePositionPatient = [-64.0 * eixo[0], -64.0 * eixo[4], ds.ImagePositionPatient[2]]
                    ds.save_as(arq)
                esquerda, direita = (45, 12) if eixo[0] > 0 else (12, 45)
                for trocado in (False, True):
                    out = Path(tmp) / ("%s_%d" % (posicao, trocado))
                    out.mkdir()
                    log = []
                    s = Saida(engine, pasta, out, "RS_RadAI_qa.dcm", tasks=["total_v3"], modalidade="CT", log=log.append)
                    a, b = (direita, esquerda) if trocado else (esquerda, direita)
                    with patch.object(engine, "curar", side_effect=lambda m, extras, log=None: (dict(m), {k: "ts" for k in m})), \
                         patch.object(engine, "preparar_full", side_effect=lambda m, **k: (dict(m), {})):
                        r = s.full_e_oar({"total_v3": {"kidney_left": cube(8, 25, a), "kidney_right": cube(8, 25, b)}},
                                         modo="perso", protocolo={"modalidade": "CT", "estruturas": ["kidney_left", "kidney_right"]},
                                         prv_da=False, arcos_costais_moose=False, reto_jhu=False)
                    self.assertTrue(Path(r["entregue"]).is_file())
                    self.assertEqual([x["tipo"] for x in s.lados], ["par"] if trocado else [], posicao)
                    self.assertEqual(sum("Conferir o lado" in str(x) for x in log), int(trocado), posicao)
            nomes = [str(x.ROIName) for x in pydicom.dcmread(r["entregue"]).StructureSetROISequence]
            self.assertEqual(s.lados[0]["nomes"], nomes, "o aviso não muda o arquivo")
            propostas = {"kidney_left": nomes[0], "kidney_right": nomes[1]}
            with patch.object(radai_lado, "conferir", side_effect=ValueError("x")):
                self.assertTrue(s._publicar_entrega(r["entregue"], out / "releitura.dcm", propostas))
            self.assertTrue((out / "releitura.dcm").is_file(), "a conta que falha não segura a entrega")
            self.assertTrue(any("não foi conferido" in str(x) for x in log))


class Caminho(unittest.TestCase):
    def test_o_aviso_volta_do_processo_do_acabamento(self):
        import engine
        from radai_output import Saida
        from radai_pos_filho import executar
        from test_hn_study_protocol import series
        with tempfile.TemporaryDirectory() as tmp:
            pasta, out = Path(tmp) / "serie", Path(tmp) / "out"
            series(pasta)
            out.mkdir()
            rotulos = np.zeros((16, 64, 64), np.int16)
            rotulos[3:13, 25:39, 6:20], rotulos[3:13, 25:39, 44:58] = 1, 2
            s = Saida(engine, pasta, out, "RS_RadAI_qa.dcm", tasks=["total_v3"], modalidade="CT")
            executar(s, {"total_v3": engine.MasksCruas(rotulos, {1: "kidney_left", 2: "kidney_right"})},
                     _local=lambda *a, **k: self.fail("o acabamento não rodou no outro processo"),
                     modo="auto", prv_da=False, arcos_costais_moose=False, reto_jhu=False)
        self.assertEqual([(a["tipo"], a["nomes"]) for a in s.lados], [("par", ["Kidney_L_ai", "Kidney_R_ai"])])
        self.assertAlmostEqual(s.lados[0]["mm"], 76, delta=2)

    def test_rodar_agora(self):
        Sim._zerar()
        self.addCleanup(Sim._zerar)
        uids = ["1.2.840.77.1", "1.2.840.77.2"]
        F.enfileirar([{"uid": u, "rotulo": "TC", "pasta": Sim._pasta(u)} for u in uids], origem=Q.RODAR_AGORA)
        with Sim.Lote(Sim.Duble({uids[0]: {"lados": AVISO}})) as lote:
            lote.iniciar()
            self.assertTrue(Sim.esperar(lambda: [e for _u, e in Sim._estados()] == [Q.PRONTO] * 2), Sim._estados())
        por = {c["uid"]: c for c in F.cards()}
        self.assertEqual(por[uids[0]].get("lados"), AVISO)
        self.assertNotIn("lados", por[uids[1]])
        self.assertTrue(por[uids[1]].get("entregue_em"))
        self.assertEqual([c.get("lados") for c in F.para_tela(F.cards()) if c.get("lados")], [AVISO])

    def test_vigia_e_a_serie_refeita(self):
        Sim._zerar()
        self.addCleanup(Sim._zerar)
        vigia, uid, pasta = Sim._vigia("PC_LADO"), "1.2.840.78.1", Sim._pasta("lado")
        for lados in (AVISO, None):
            F.vigia_comecou(uid, "vigia", pasta)
            vigia.ULTIMO_DESFECHO.clear()
            vigia.ULTIMO_DESFECHO.update(dict(ok=True, uid=uid, **({"lados": lados} if lados else {})))
            vigia._contar_o_desfecho_a_fila(uid)
            self.assertEqual([c["lados"] for c in F.cards() if c.get("lados")], [lados] if lados else [])
        self.assertTrue(all(c["estado"] == Q.PRONTO for c in F.cards()))

    def test_motor_do_vigia_e_do_lote(self):
        import test_watcher as W
        aviso = Mock(return_value=True)
        with patch.object(radai_lado, "conferir", return_value=AVISO):
            r = W._uma_saida("lado", antes=lambda mod, s, motor: setattr(mod, "notificar", aviso))
            self.assertTrue(r["ok"], r["log"][-800:])
            self.assertEqual(r["desfecho"].get("lados"), AVISO)
            self.assertIn("ok_aviso", [a for c in aviso.call_args_list for a in c.args])
            with tempfile.TemporaryDirectory() as motor, tempfile.TemporaryDirectory() as registro, \
                 patch("radai_notify.notificar", aviso):
                aviso.reset_mock()
                caso = W._caso_do_lote_sobre(r["s"], W._MotorComRegras(motor, {"torax"}), registro)
        self.assertEqual(caso["_res"].get("lados"), AVISO, caso["_linhas"][-6:])
        self.assertIn("Kidney_L_ai", json.dumps(dict(caso, _linhas=None, _res=None), default=str), "o caso guarda o aviso")
        self.assertIn("ok_aviso", [a for c in aviso.call_args_list for a in c.args])


class Gravado(unittest.TestCase):
    def setUp(self):
        Sim._zerar()
        self.addCleanup(Sim._zerar)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch.dict(os.environ, RADAI_FILA_DIR=self.tmp.name)
        p.start()
        self.addCleanup(p.stop)
        F._PERSISTIR["ligada"] = True

    def entregar(self, uid, lados=None):
        F.enfileirar([{"uid": uid, "rotulo": "TC", "pasta": Sim._pasta(uid)}], origem=Q.RODAR_AGORA)
        F.marcar(uid, Q.RODANDO)
        F.marcar(uid, Q.PRONTO, lados=lados)

    def reabrir(self):
        F.ao_fechar()
        with F._TRAVA:
            del F._CARDS[:]
        F.carregar()
        return {c["uid"]: c for c in F.cards()}

    def test_sobrevive_a_reabrir_e_some_quando_refeita(self):
        self.entregar("1.2.840.79.1", AVISO)
        self.entregar("1.2.840.79.2")
        for _ in range(2):
            por = self.reabrir()
            self.assertEqual(list(por), ["1.2.840.79.1"], "a entregue sem aviso sai da fila ao fechar, como antes")
            c = por["1.2.840.79.1"]
            self.assertEqual((c["estado"], c["lados"], bool(c["entregue_em"])), (Q.PRONTO, AVISO, True))
        self.entregar("1.2.840.79.1")
        self.assertFalse([c for c in F.cards() if c.get("lados")])
        self.assertEqual(self.reabrir(), {})

    def test_o_nome_da_estrutura_fica_no_acervo_e_nao_no_arquivo_da_fila(self):
        self.entregar("1.2.840.79.3", AVISO)
        fila = Path(F.arquivo_da_fila()).read_text(encoding="utf-8")
        self.assertNotIn("Kidney_L_ai", fila)
        self.assertIn("Kidney_L_ai", Path(F.arquivo_do_indice()).read_text(encoding="utf-8"))

    def test_registro_da_serie(self):
        import radai_records
        self.assertEqual(radai_records.resultado_do_campo({"lados": AVISO})["lados"], AVISO)
        self.assertNotIn("lados", radai_records.resultado_do_campo({}))
        self.assertNotIn("lados", json.dumps(radai_records.resultado_do_campo({"lados": None})))


class Frases(unittest.TestCase):
    def test_doze_linguas(self):
        import radai_notify
        import radai_pelve
        import radai_pelve_exec
        tabela = {linha[0]: linha for linha in radai_phrases.TABELA}
        for frase in ("Conferir o lado: %s", "Avisos novos: %s", "Atenção",
                      "RTSTRUCT entregue com aviso. O que conferir está no cartão da fila.",
                      "Fígado à esquerda do baço: a série pode estar espelhada, ou é situs inversus.",
                      radai_notify.FRASES["ok_aviso"], radai_pelve.DRENAGENS_DE_RESERVA, radai_pelve.NAO_SE_FORMARAM,
                      *(c[:1].lower() + c[1:].rstrip(".") for c in (*radai_pelve_exec.CAUSAS_DA_RECUSA, radai_pelve.SEM_COMPOSICAO))):
            linha = tabela[frase]
            self.assertEqual(len(linha), 12)
            self.assertTrue(all(linha))
            for molde in ("%s", "{0}", "{1}"):
                self.assertTrue(all((molde in frase) == (molde in x) for x in linha), (frase, molde))


if __name__ == "__main__":
    unittest.main(verbosity=2)
