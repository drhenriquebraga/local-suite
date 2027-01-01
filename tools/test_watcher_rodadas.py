# -*- coding: utf-8 -*-
"""As rodadas do Watcher com motor de mentira: ordem, exame novo, pedido à mão, pausa, falha e o turno da noite."""
from contextlib import ExitStack
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
RECEITA = "receita"


def serie(n, data, modalidade="CT"):
    uid = "1.2.840.9.%d" % n
    return dict(uid=uid, curto=uid[-8:], pasta="exame%d" % n, dirs={}, pid="P%d" % n, nome="", date=data, cortes=80, desc="CT",
                estudo=uid, espessura_mm=3.0, modalidade=modalidade, mais_novo=0.0)


class Rodadas(unittest.TestCase):
    def setUp(self):
        self.pilha = ExitStack()
        self.addCleanup(self.pilha.close)
        import radai_batch
        import radai_guarda as G
        import radai_queue_state as F
        import radai_rodadas as R
        import radai_watcher as W
        self.G, self.F, self.R, self.W = G, F, R, W
        self.guarda, self.series, self.feitos, self.gancho, self.falhar = {}, [], [], None, set()
        self.regioes = ["cranio"]
        troca = self.pilha.enter_context
        cfg = dict(aprovado=True, ao_abrir=True, dias=5, busca_min=60, pasta="favorita")
        for alvo, nome, valor in (
                (R, "configuracao", lambda: dict(cfg)), (R, "_receita", lambda: RECEITA),
                (R, "_recusa_da_pasta", lambda p: ""), (R, "procurar", lambda pastas, dias, parar=None: list(self.series)),
                (R, "_rodar_passo", self.motor), (R, "_prioridade_da_linha", lambda: None),
                (G, "estado", lambda pasta, uid: self.copia(uid)), (G, "recusa", lambda pasta, b=0: ""),
                (G, "anotar", self.anotar), (G, "pediram_a_vez", lambda p, u: False), (G, "faxina", lambda **k: {}),
                (F, "_gravar", lambda notificar=True: True)):
            troca(patch.object(alvo, nome, valor))
        self.zerar()
        self.addCleanup(self.fechar)

    def zerar(self):
        R = self.R
        R._FIM.clear(), R._ACORDAR.clear(), R._BUSCAR.clear()
        for d in (R._SERIES, R._ESTADOS, R._TENTOU, R._ESPERA, R._FORA, R._SONDADAS):
            d.clear()
        R._L.update(linhas=[], job=None, uid="", turno=None, do_turno=False, primeira=0.0, buscou=False, duracao=0.0)
        R.ESTADO.update(ligado=False, pausado=False, rodada=0, faltam=0, atual=None, recusa="", ultima_busca=0.0)
        self.F.limpar()
        self.F._VEZ.update(dono=None, lote_quer=False, turno_ate=0.0, esperando=[])

    def fechar(self):
        self.assertTrue(self.R.encerrar(10))
        self.zerar()

    def copia(self, uid):
        d = self.guarda.get(uid)
        return dict(d, passos={k: dict(v) for k, v in d["passos"].items()}) if d else {}

    def anotar(self, pasta, uid, passo=None, resultado=None, **mais):
        d = self.guarda.setdefault(uid, {"passos": {}})
        d.update(mais)
        antes = d["passos"].get(passo) or {}
        d["passos"][passo] = dict(resultado, receita=RECEITA, tentativas=int(antes.get("tentativas") or 0) + 1)
        self.R._ESTADOS.pop(uid, None)
        return True

    def motor(self, s, passo, job):
        chave = (s["uid"][-1], passo["cod"])
        self.feitos.append(chave)
        if self.gancho:
            fim = time.monotonic() + 15
            self.gancho(chave)
            while chave == self.segurar and time.monotonic() < fim and not job["pausar"]:
                time.sleep(0.02)
        if job["pausar"]:
            return {"pausado": True}
        if chave in self.falhar:
            return {"erro": "RuntimeError: rede de mentira"}
        self.anotar(s["pasta"], s["uid"], passo["cod"], {"estado": "pronto"}, regioes=self.regioes, perfil_pelve="pelve")
        return {}

    def ate(self, condicao, prazo=25):
        fim = time.monotonic() + prazo
        while time.monotonic() < fim:
            if condicao():
                return
            time.sleep(0.02)
        self.fail("nao chegou: %s" % self.feitos)

    def acabou(self):
        return self.R.ESTADO["ultima_busca"] and not self.R.pendentes() and self.R._L["job"] is None

    def test_ordem_das_rodadas(self):
        self.series = [serie(1, "20260103"), serie(2, "20260105"), serie(3, "20260104")]
        self.assertTrue(self.R.ligar()["ok"])
        self.ate(self.acabou)
        self.assertEqual(self.feitos, [(n, "total") for n in "231"] + [(n, "auto") for n in "231"] + [(n, "cranio") for n in "231"]
                         + [(n, c) for n in "231" for c in ("restante", "estudo")])
        self.ate(lambda: [c["estado"] for c in self.F.cards()] == ["pronto"] * 3)
        self.assertEqual(self.F.resumo()["esperando"], 0)

    def test_exame_novo_no_meio(self):
        self.series = [serie(1, "20260103"), serie(2, "20260105")]
        self.segurar = ("2", "cranio")

        def chegou(chave):
            if chave == self.segurar and len(self.series) == 2:
                self.series.append(serie(3, "20260101"))
                self.R.procurar_agora()
        self.gancho = chegou
        self.R.ligar()
        self.ate(lambda: ("3", "auto") in self.feitos)
        self.segurar = None
        self.ate(self.acabou)
        k = self.feitos.index(("2", "cranio"))
        self.assertEqual(self.feitos[k:k + 4], [("2", "cranio"), ("3", "total"), ("3", "auto"), ("2", "cranio")])
        self.assertEqual(self.feitos.count(("2", "cranio")), 2)

    def test_pedido_a_mao_no_meio(self):
        self.series, self.segurar = [serie(1, "20260103")], ("1", "auto")
        comecou, soltou = threading.Event(), []
        self.gancho = lambda chave: chave == ("1", "auto") and comecou.set()
        self.R.ligar()
        self.assertTrue(comecou.wait(10))
        self.assertEqual(self.R.em_curso()["rotulo"], "CT")
        self.assertEqual(self.W.quem_esta_segmentando()["quem"], "watcher")
        self.assertFalse(self.W.fila_ocupada())
        avisos = []
        t = time.monotonic()
        self.assertTrue(self.F.esperar_a_vez("lote", ao_esperar=avisos.append))
        self.assertLess(time.monotonic() - t, 5)
        self.assertEqual(avisos, ["watcher"])
        self.segurar = None
        n = len(self.feitos)
        time.sleep(1.5)
        self.assertEqual(len(self.feitos), n, soltou)
        self.F.soltar_a_vez("lote")
        self.ate(self.acabou)
        self.assertEqual([c for _n, c in self.feitos], ["total", "auto", "auto", "cranio", "restante", "estudo"])

    def test_pausar_e_continuar(self):
        self.series, self.segurar = [serie(1, "20260103")], ("1", "auto")
        comecou = threading.Event()
        self.gancho = lambda chave: chave == ("1", "auto") and comecou.set()
        self.R.ligar()
        self.assertTrue(comecou.wait(10))
        self.assertTrue(self.R.pausar(True)["pausado"])
        self.assertTrue(self.W.STATE["paused"])
        self.ate(lambda: self.R._L["job"] is None)
        self.segurar = None
        n = len(self.feitos)
        time.sleep(1.5)
        self.assertEqual(len(self.feitos), n)
        self.assertTrue(self.F.tentar_a_vez("lote"))
        self.F.soltar_a_vez("lote")
        self.assertFalse(self.R.pausar(False)["pausado"])
        self.ate(self.acabou)

    def test_falha_marca_e_segue(self):
        self.series = [serie(1, "20260103"), serie(2, "20260105")]
        self.falhar = {("2", "cranio")}
        self.R.ligar()
        self.ate(self.acabou)
        self.assertEqual([x for x in self.feitos if x[1] == "cranio"], [("2", "cranio"), ("1", "cranio"), ("2", "cranio")])
        self.assertIn(("2", "estudo"), self.feitos)
        self.assertEqual([a["id"][-1] for a in self.R.avisos()], ["2"])
        self.ate(lambda: sorted(c["estado"] for c in self.F.cards()) == ["parcial", "pronto"])

    def test_o_turno_grava_o_que_ficou_pronto(self):
        self.series, self.segurar = [serie(1, "20260103"), serie(2, "20260105")], ("2", "total")
        fila = [dict(uid=s["uid"], dir=s["pasta"]) for s in reversed(self.series)]
        self.gancho = lambda chave: None
        self.assertEqual(self.W._proxima_do_turno(fila), ("segmentar", 0))
        self.assertTrue(self.R.turno_abriu(["pasta"], 0))
        self.ate(lambda: ("2", "total") in self.feitos)
        self.assertEqual(self.W._proxima_do_turno(fila), ("esperar", 0))
        self.segurar = None
        self.ate(lambda: ("2", "auto") in self.feitos and self.R.auto_pronto("exame2", self.series[1]["uid"]))
        self.assertEqual(self.W._proxima_do_turno(fila), ("gravar", 0))
        self.ate(lambda: self.R.auto_pronto("exame1", self.series[0]["uid"]))
        fora = [dict(uid="1.2.840.9.77", dir="outra")]
        self.assertEqual(self.W._proxima_do_turno(fora), ("segmentar", 0))
        self.R.turno_fechou()
        self.assertFalse(self.R.ESTADO["ligado"])

    def test_sem_aprovacao_nao_liga(self):
        with patch.object(self.R, "configuracao", lambda: dict(aprovado=None, ao_abrir=True, dias=5, busca_min=5, pasta="x")):
            self.assertEqual(self.R.ligar(), {"ok": False, "falta": "aprovacao"})
            self.assertFalse(self.R.turno_abriu(["x"], 5))
            self.assertFalse(self.R.arrancar())
            self.assertTrue(self.R.situacao()["perguntar"])
        self.assertEqual(self.feitos, [])


class RmDeCranio(unittest.TestCase):
    TAREFAS = ("neuro_oars", "neuro_hipocampos", "neuro_anatomia", "neuro_metastases", "neuro_vasos", "neuro_gbm")

    def test_entra_da_segunda_rodada_em_diante_com_o_que_o_exame_permite(self):
        import radai_rodadas as R
        estado = dict(regioes=[], base_rm=["encefalo"], neuro=list(self.TAREFAS), passos={})
        self.assertEqual([p["cod"] for p in R.passos_da_serie("MR", {})], ["auto"])
        passos = [(p["rodada"], p["cod"]) for p in R.passos_da_serie("MR", estado)]
        self.assertEqual(passos, [(2, "auto"), (2, "snc_rm"), (3, "neuro_nucleos_rm"), (3, "hipocampos_rm"), (4, "metastases_rm"),
                                  (4, "glioma_rm"), (5, "estudo")])
        self.assertEqual([p["cod"] for p in R.passos_da_serie("MR", dict(estado, neuro=[]))], ["auto", "estudo"])

    def test_a_tc_do_paciente_passa_antes(self):
        import radai_rodadas as R
        rm, tc = dict(serie(1, "20251231", "MR"), data_do_paciente="20251231"), dict(serie(2, "20251230"), data_do_paciente="20251231")
        ordem = R.ordenar([(rm, {"rodada": 2, "cod": "auto"}), (tc, {"rodada": 2, "cod": "auto"})])
        self.assertEqual([s["modalidade"] for s, _p in ordem], ["CT", "MR"])


class Busca(unittest.TestCase):
    def test_uma_tc_e_uma_rm_por_paciente(self):
        import pydicom
        from pydicom.dataset import FileDataset, FileMetaDataset
        from pydicom.uid import ExplicitVRLittleEndian, generate_uid
        import radai_rodadas as R
        import radai_watcher as W
        with tempfile.TemporaryDirectory() as raiz:
            uids = {}
            for nome, pid, mod, data, esp in (("a", "P1", "CT", "20251230", 3), ("b", "P1", "CT", "20251231", 3), ("c", "P1", "MR", "20251231", 3),
                                              ("d", "P2", "MR", "20251229", 3), ("velha", "P3", "CT", "20200101", 3)):
                pasta, uid, estudo = Path(raiz, pid, nome), generate_uid(), generate_uid()
                pasta.mkdir(parents=True)
                uids[nome] = uid
                for k in range(3):
                    meta = FileMetaDataset()
                    meta.TransferSyntaxUID, meta.MediaStorageSOPInstanceUID = ExplicitVRLittleEndian, generate_uid()
                    meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.2"
                    ds = FileDataset("", {}, file_meta=meta, preamble=b"\0" * 128)
                    ds.SOPInstanceUID, ds.SOPClassUID = meta.MediaStorageSOPInstanceUID, meta.MediaStorageSOPClassUID
                    ds.SeriesInstanceUID, ds.StudyInstanceUID, ds.PatientID, ds.Modality = uid, estudo, pid, mod
                    ds.SeriesDate, ds.SliceThickness, ds.SpacingBetweenSlices = data, esp, esp
                    ds.ImagePositionPatient, ds.ImageOrientationPatient = [0, 0, k * esp], [1, 0, 0, 0, 1, 0]
                    ds.SeriesDescription = nome
                    ds.save_as(str(pasta / ("%d.dcm" % k)), enforce_file_format=True)
            antes = dict(W.STATE)
            with patch.object(W, "CACHE_PATH", Path(raiz) / "index.json"), patch.object(W, "MIN_SLICES", 2), \
                    patch.object(W, "QUIET_S", 0), patch.object(W.time, "time", lambda: 1767225600.0 + 86400):
                achadas = R.procurar([raiz], 5)
            self.assertEqual([s["uid"] for s in achadas], [uids["b"], uids["c"], uids["d"]])
            self.assertEqual([s["modalidade"] for s in achadas], ["CT", "MR", "MR"])
            self.assertEqual(antes.get("series_total"), W.STATE.get("series_total"))
            self.assertFalse((Path(raiz) / "index.json").exists())


if __name__ == "__main__":
    unittest.main()
