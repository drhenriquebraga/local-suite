"""Rodada do Estudo Anatômico: fila, tarefas por região, pelve, neuroanatomia, contorno, cancelamento. As redes são falsas."""
import contextlib
import hashlib
import itertools
import json
import os
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
import _cleanup

for _k in ("RADAI_CALIB_DIR", "RADAI_REGISTRO_DIR", "RADAI_TMP", "LOCALAPPDATA"):
    os.environ[_k] = _cleanup.temporaria("radai_rodada_")
os.environ.update(RADAI_NOTIFICACAO="0", RADAI_URL_VERSOES="0", OPENBLAS_NUM_THREADS="1")
os.environ.pop("RADAI_RAIZES_NUVEM", None)
import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

import engine
import radai_batch as lote
import radai_cache_tasks
import radai_estudo_cardiaco
import radai_estudo_formato as formato
import radai_estudo_indice as indice
import radai_modes as md
import radai_output
import radai_pelve
import radai_pos_filho
import radai_queue as Q
import radai_queue_state as fila
import radai_snc_rm as snc
import radai_tasks
import radai_topography

CORTES, LADO = 14, 96
LADOS = "left", "right"
REGIOES = ("cranio", "cabeca_pescoco", "torax", "abdome", "pelve", "membros")
A_MAIS = {"cranio": {"oculomotor_muscles", "craniofacial_structures", "head_muscles"},
          "cabeca_pescoco": {"headneck_muscles", "oculomotor_muscles", "craniofacial_structures", "head_muscles"},
          "torax": {"lung_vessels", "vertebrae_body", "abdominal_muscles"},
          "abdome": {"liver_segments", "vertebrae_body", "abdominal_muscles"},
          "pelve": {"abdominal_muscles"}, "membros": set()}
SO_PEDIDAS = {"Prostate_ai", "ProstaticArea_ai", "SeminalVes_ai", "SeminalVesicles_ai", "ProstateSV_ai", "ProstateBed_ai", "BED_UNION_ai",
              "UterusRef_ai", "PELVIS_UNION_ai"}


def quadro(z0, z1, y, x, lado=12):
    return slice(z0, z1), slice(y, y + lado), slice(x, x + lado)


def mapa(**partes):
    """MasksCruas com uma caixa por estrutura; a de um lado só tem o outro ao lado dela."""
    arr, nomes = np.zeros((CORTES, LADO, LADO), np.uint8), {}
    for i, (nome, onde) in enumerate(partes.items(), 1):
        arr[onde], nomes[i] = i, nome
    return engine.MasksCruas(arr, nomes)


BASES = {
    "total_v3": lambda: mapa(liver=quadro(2, 9, 20, 10, 20), spleen=quadro(2, 9, 20, 70), urinary_bladder=quadro(2, 6, 60, 40),
                             prostate=quadro(6, 9, 60, 40, 8), aorta=quadro(1, 12, 45, 45, 6), vertebrae_L3=quadro(3, 8, 75, 42, 14)),
    "total_mr": lambda: mapa(brain=quadro(2, 12, 20, 20, 50), vertebrae=quadro(0, 2, 75, 42), prostate=quadro(0, 2, 60, 10)),
    "lung_vessels": lambda: mapa(lung_arteries=quadro(2, 10, 8, 30, 5), lung_veins=quadro(2, 10, 8, 60, 5)),
    "lung_nodules": lambda: mapa(lung=quadro(1, 12, 2, 20, 16)),
    "abdominal_muscles": lambda: mapa(rectus_abdominis_left=quadro(2, 9, 4, 50, 8), rectus_abdominis_right=quadro(2, 9, 4, 36, 8)),
    "liver_segments": lambda: mapa(liver_segment_1=quadro(2, 9, 22, 12, 8), liver_segment_2=quadro(2, 9, 30, 20, 8)),
    "vertebrae_body": lambda: mapa(vertebrae_body=quadro(3, 8, 75, 42, 8)),
    "vertebrae_mr": lambda: mapa(vertebrae_C2=quadro(0, 2, 75, 42, 8)),
    "head_muscles": lambda: mapa(masseter_left=quadro(2, 8, 30, 70, 8), masseter_right=quadro(2, 8, 30, 16, 8)),
}
TC, RM = "1.2.840.10008.5.1.4.1.1.2", "1.2.840.10008.5.1.4.1.1.4"


def escrever_serie(raiz, modalidade="CT", descricao="", sexo="O", nome="serie"):
    pasta, uid, estudo, frame = Path(raiz) / nome, generate_uid(), generate_uid(), generate_uid()
    pasta.mkdir(parents=True)
    ruido = np.random.default_rng(3)
    for k in range(CORTES):
        ds = Dataset()
        ds.SOPClassUID, ds.SOPInstanceUID, ds.Modality = (TC if modalidade == "CT" else RM), generate_uid(), modalidade
        ds.PatientName, ds.PatientID, ds.PatientSex = "FANTOMA^TESTE", "FANTOMA_ESTUDO", sexo
        ds.StudyInstanceUID, ds.SeriesInstanceUID, ds.FrameOfReferenceUID = estudo, uid, frame
        ds.StudyTime, ds.StudyID, ds.AccessionNumber, ds.PatientBirthDate, ds.StudyDescription = "120000", "1", "", "", "FANTOMA"
        ds.StudyDate, ds.SeriesDescription, ds.InstanceNumber = "20261230", descricao, k + 1
        ds.ImageOrientationPatient, ds.ImagePositionPatient = [1, 0, 0, 0, 1, 0], [-100, -100, 3 * k]
        ds.PixelSpacing, ds.SliceThickness, ds.Rows, ds.Columns = [2, 2], 3, LADO, LADO
        ds.SamplesPerPixel, ds.PhotometricInterpretation, ds.PixelRepresentation = 1, "MONOCHROME2", 1
        ds.BitsAllocated = ds.BitsStored = 16
        ds.HighBit, ds.RescaleSlope, ds.RescaleIntercept = 15, 1, 0
        ds.PixelData = ruido.integers(20, 60, (LADO, LADO)).astype("<i2").tobytes()
        ds.file_meta = FileMetaDataset()
        ds.file_meta.MediaStorageSOPClassUID, ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPClassUID, ds.SOPInstanceUID
        ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds.save_as(str(pasta / ("%04d.dcm" % k)), enforce_file_format=True)
    return dict(uid=str(uid), pasta=str(pasta), modalidade=modalidade, pid="FANTOMA_ESTUDO", curto=str(uid)[-8:], date="20261230")


class Marcadores(dict):
    """Os marcadores em arquivo, com a lista do que se criou ou se tirou além da trava."""

    def __init__(self):
        self.tocados = []
        super().__init__(has_marker=lambda p, u, k: self.caminho(p, u, k).exists(), read_marker=lambda p, u, k: None,
                         claim=self.claim, unclaim=lambda p, u: self.caminho(p, u, "lock").unlink(), renovar=lambda *a, **k: True,
                         m_path=self.m_path, lock_e_meu=lambda p, u: (True, ""), reservar_entrega=self.reservar,
                         soltar_entrega=lambda p, u: self.tocados.append("soltar_entrega"))

    @staticmethod
    def caminho(p, u, k):
        return Path(p, "_RadAI", "%s.%s.json" % (u, k))

    def m_path(self, p, u, k, criar=False):
        if criar:
            self.caminho(p, u, k).parent.mkdir(parents=True, exist_ok=True)
        if k not in ("lock", "log"):
            self.tocados.append(k)
        return self.caminho(p, u, k)

    def claim(self, p, u, _info):
        self.m_path(p, u, "lock", criar=True).write_text("{}")
        return True

    def reservar(self, p, u):
        self.tocados.append("reservar_entrega")
        return True, ""


def arquivos(pasta):
    return {str(p.relative_to(pasta)): hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(pasta).rglob("*.dcm")}


def pelve_falsa(_ref, _cruas, pedido, *_a, **_k):
    """O que a rede da pelve devolveria: tudo o que o perfil promete, e no automático também o que não se pediu."""
    nomes = (radai_pelve.entregas(pedido["perfil"]) if pedido.get("perfil")
             else (*radai_pelve.RESULTADOS, *radai_pelve.CADEIAS, "ProstateSV_ai", "UterusRef_ai", "ProstateBed_ai"))
    fora = {}
    for i, nome in enumerate(nomes):
        m = np.zeros((CORTES, LADO, LADO), bool)
        m[2:7, 4 + 7 * (i // 8):9 + 7 * (i // 8), 5 + 11 * (i % 8):12 + 11 * (i % 8)] = True
        fora[nome] = m
    return fora


def prostata_falsa(escolha, _regioes, _ref, cruas, **_k):
    if "cads_556_prostate" not in escolha["tasks_marcadas"]:
        return []
    cruas["cads_556_prostate"] = mapa(prostate=quadro(6, 9, 60, 40, 9), seminal_vesicle=quadro(9, 11, 58, 40, 9))
    return ["cads_556_prostate"]


class Rodada(unittest.TestCase):
    encefalo = False

    def setUp(self):
        self.raiz = _cleanup.temporaria("radai_rodada_serie_")
        self.marcadores, self.registro, self.pedidas, self.bases = Marcadores(), [], [], dict(BASES)
        self.neuro_pronto = self.patch = True
        self.acervo, self.viu_parcial, self.no_filho, self.acabamento_no_filho = [], False, False, False

        self.durante, self.redes_paradas = {}, 0

        self.addCleanup(lote._JOB.update, cancelar=False)

    @contextlib.contextmanager
    def redes(self, regioes, falhar=None, t1=None):
        def rede(_ref, task, device=None, jid=None, cruas=None, **_k):
            self.pedidas.append(task)
            erro = (falhar or {}).get(task)
            if erro:
                raise erro
            cruas[task] = self.bases.get(task, lambda: mapa(**{task + "_x": quadro(3, 6, 50, 80, 6)}))()
            return {k: cruas[task][k] for k in cruas[task]}

        def pelve(*a, **k):
            self.durante.get("pelve", lambda: None)()
            return pelve_falsa(*a, **k)

        def neuro(_stage, _uid, log=None, conjunto=None, **_k):
            self.durante.get("neuro", lambda: None)()
            if _k["cancelado"]():
                self.redes_paradas += 1
                raise engine.Cancelado("a rede ouviu")
            classes = [l + "_" + n for l in LADOS for n in ("thalamus", "caudate", "cerebral_cortex", "hippocampus", "ventral_DC")]
            classes += ["brain-stem", "3rd_ventricle"]
            classes += ["classe_%d" % i for i in range(32 - len(classes))]
            fora = {}
            for i, c in enumerate(classes):
                m = np.zeros((CORTES, LADO, LADO), bool)
                m[3:9, 22 + 8 * (i // 6):28 + 8 * (i // 6), 22 + 8 * (i % 6):28 + 8 * (i % 6)] = True
                fora[c] = m
            return fora, {"nomes": {c: "N_%d_ai" % i if c.startswith("classe") else c.title() + "_ai" for i, c in enumerate(classes)}}

        anatomia = {"regioes": tuple(regioes), "coracao_cm3": None, "pescoco": None, "laudo": []}
        with contextlib.ExitStack() as p:
            for alvo, nome, valor in (
                    (engine, "run_ts_task", rede), (engine, "portao_da_regiao", lambda *a, **k: None),
                    (radai_tasks, "base_no_disco", lambda m="CT", *a, **k: "total_mr" if m == "MR" else "total_v3"),
                    (engine, "_resolve_device", lambda _d: "cpu"),
                    (radai_topography, "anatomia_da_base", lambda *a, **k: dict(anatomia)),

                    (radai_cache_tasks, "conferir_pasta", lambda _p: (self.acabamento_no_filho, "teste")),
                    (radai_pelve, "disponivel", lambda: self.patch), (snc, "disponivel", lambda *a, **k: self.neuro_pronto),
                    (snc, "segmentar", neuro)):
                p.enter_context(mock.patch.object(alvo, nome, valor))
            for alvo, novo in (("radai_v9_motores.executar_selecao", prostata_falsa), ("radai_v9_motores.tem_encefalo", lambda *a: self.encefalo),
                               ("radai_pelve_exec.processar", pelve), ("radai_output.niveis_cervicais_da_serie", lambda *a, **k: {}),
                               ("radai_archive.registrar_serie", lambda **k: self.acervo.append(k)),
                               ("radai_archive.conferir_espaco_da_serie", lambda *a, **k: (0., 0.)),
                               ("radai_study_modelos.aplicar", lambda *a, **k: {"limites": {}, "pelve_jhu": False, "tempos": [],
                                                                                "avisos": [], "detalhes": {}})):
                p.enter_context(mock.patch(alvo, novo))
            if not self.no_filho:
                p.enter_context(mock.patch.object(radai_pos_filho, "gravar_estudo",
                                                  lambda _u, pedido, log=None, **_k: radai_pos_filho.montar_estudo(dict(pedido, malhas=False), log), create=True))
            yield

    def rodar(self, serie, regioes, falhar=None, estudo=True, **escolha):
        marca = dict(estudo_anatomico=True) if estudo else {}
        s = lote._com_escolhas_da_tela({"series": [dict(serie, **marca, **escolha)]})[0]
        with self.redes(regioes, falhar):
            return lote._uma_serie(s, False, None, "cpu", sys.executable, 60, 60, self.registro.append, self.marcadores, "TESTE", 3600)

    def estudo_de(self, serie):
        return formato.abrir(serie["pasta"], serie["uid"])

    def nomes(self, serie):
        estudo = self.estudo_de(serie)
        return {e["nome"]: e["chave"] for c in range(1, estudo.camadas + 1) for e in estudo.ler(c).estruturas}

    def pronto(self, res):
        self.assertFalse(res.get("erro"), "%s\n%s" % (res.get("erro"), "\n".join(map(str, self.registro[-30:]))))
        self.assertIn("estudo", res)
        return res


class ComContorno(Rodada):
    def test_a_pasta_da_serie_nao_muda_e_o_estudo_fica_pronto(self):
        s, self.no_filho = escrever_serie(self.raiz), True
        velho = Path(s["pasta"], "RS_RadAI_20260101_%s.dcm" % s["uid"][-8:])
        velho.write_bytes(b"entrega antiga da estacao")
        feita = self.marcadores.caminho(s["pasta"], s["uid"], "done")
        feita.parent.mkdir()
        feita.write_text('{"antes": 1}')
        antes, temporarias = arquivos(s["pasta"]), set(os.listdir(os.environ["RADAI_TMP"]))
        with mock.patch("radai_records.registrar_serie") as registro, mock.patch("radai_notify.notificar") as aviso:
            res = self.pronto(self.rodar(s, ["abdome"]))
        self.assertEqual(registro.call_args.kwargs["execucao"]["origem"], "estudo anatomico")
        self.assertEqual([c.args[:2] for c in aviso.call_args_list], [lote.ESTUDO_AVISO_OK])
        self.assertEqual(arquivos(s["pasta"]), antes, "nenhum .dcm novo, apagado ou alterado")
        self.assertEqual(feita.read_text(), '{"antes": 1}')
        self.assertEqual(self.marcadores.tocados, [], "o estudo não reserva a entrega nem mexe em marcador")
        self.assertFalse(self.marcadores.caminho(s["pasta"], s["uid"], "lock").exists())
        self.assertEqual(self.acervo, [])
        self.assertEqual(set(os.listdir(os.environ["RADAI_TMP"])) - temporarias, set())
        self.assertEqual((res["rs"], res["estudo"]["regioes"]), ("", ["abdome"]))
        self.assertEqual(res["estudo"]["conjunto"], self.estudo_de(s).conjunto)
        achado = [r for r in indice.listar() if r["uid"] == s["uid"]]
        self.assertEqual([(r["conjunto"], r["estruturas"]) for r in achado], [(res["estudo"]["conjunto"], res["estruturas"])])
        nomes = self.nomes(s)
        self.assertEqual(nomes["Liver_ai"], "liver")
        self.assertTrue({"rectus_abdominis_left", "liver_segment_1", "vertebrae_body"} <= set(nomes.values()), nomes)

    def test_com_o_acabamento_no_outro_processo_toda_estrutura_volta_com_a_chave(self):
        s, self.no_filho, self.acabamento_no_filho = escrever_serie(self.raiz), True, True
        self.pronto(self.rodar(s, ["abdome"]))
        self.assertTrue(any("Acabamento em processo separado" in str(l) for l in self.registro))
        nomes = self.nomes(s)
        self.assertGreater(len(nomes), 5)
        self.assertEqual([n for n, chave in nomes.items() if not chave], [])

    def test_o_aviso_de_lado_fica_gravado_na_estrutura(self):
        self.bases["total_v3"] = lambda: mapa(liver=quadro(2, 9, 20, 66, 20), spleen=quadro(2, 9, 20, 10), urinary_bladder=quadro(2, 6, 60, 40))
        s, original = escrever_serie(self.raiz), radai_pos_filho.montar_estudo

        def com_observacao_anterior(pedido, log=None):
            for fonte in pedido["fontes"]:
                ds = pydicom.dcmread(fonte["rt"])
                for o in ds.RTROIObservationsSequence:
                    o.ROIObservationDescription = "nota da entrega " + "x" * 1008
                ds.save_as(fonte["rt"])
            return original(pedido, log)

        with mock.patch.object(radai_pos_filho, "montar_estudo", com_observacao_anterior):
            res = self.pronto(self.rodar(s, ["abdome"]))
        self.assertIn(["Liver_ai", "Spleen_ai"], [a["nomes"] for a in res["lados"]])
        estudo = self.estudo_de(s)
        notas = {e["nome"]: e["observacao"] for c in range(1, estudo.camadas + 1) for e in estudo.ler(c).estruturas}
        for nome in ("Liver_ai", "Spleen_ai"):
            self.assertIn("Conferir o lado: Liver_ai e Spleen_ai (", notas[nome])
        self.assertTrue(notas["Liver_ai"].startswith("nota da entrega xx") and notas["Liver_ai"].endswith(" mm)."), notas["Liver_ai"][-60:])
        self.assertEqual(max(map(len, notas.values())), 1024)
        self.assertNotIn("Conferir o lado", notas["Bladder_ai"])

    def test_motor_que_falha_e_entrega_parcial_ficam_escritos_no_estudo(self):
        import radai_motores_full as motores
        s, original = escrever_serie(self.raiz), radai_output.Saida.full_e_oar

        def parcial(saida, *a, **k):
            return dict(original(saida, *a, **k), parcial={"conjunto": "full", "motivo": "faltou espaço"})

        def quebra(*_a, **_k):
            raise RuntimeError("motor quebrou em C:\\pacientes\\FULANO")

        with mock.patch.object(radai_output.Saida, "full_e_oar", parcial), mock.patch.object(motores, "motores_na_serie", quebra), \
                mock.patch("radai_v9_motores.buti_necessario", lambda *a, **k: True), mock.patch.object(self, "encefalo", True):
            res = self.pronto(self.rodar(s, ["cranio"]))
        no_estudo = {f["tarefa"]: f["motivo"] for f in self.estudo_de(s).texto["faltou"]}
        self.assertEqual(no_estudo["full"], "faltou espaço")
        self.assertTrue(no_estudo["cranio_ct"].startswith("RuntimeError: motor quebrou"), no_estudo)
        self.assertNotIn("FULANO", json.dumps(no_estudo))
        self.assertTrue([f for f in res["faltou"] if f["porque"].startswith("cranio_ct")], "o cartão continua dizendo")

    def test_contorno_que_a_conversao_deixou_fora_aparece_no_cartao(self):
        original = radai_pos_filho.montar_estudo

        def montar(pedido, log=None):
            return dict(original(pedido, log), sem_contorno=["Spleen_ai"], aneis_ignorados={"Spleen_ai": 1, "Liver_ai": 2})

        with mock.patch.object(radai_pos_filho, "montar_estudo", montar):
            res = self.pronto(self.rodar(escrever_serie(self.raiz), ["abdome"]))
        self.assertEqual([f["estrutura"] for f in res["faltou"]], ["Spleen_ai", "Liver_ai (incompleta)"])

    def test_disco_e_pasta_que_nao_gravam_tem_frase_propria(self):
        cheio = OSError(28, "No space left on device", "C:\\pacientes\\FULANO")
        for nome, frase in (("disco", lote.ESTUDO_SEM_DISCO), ("pasta", lote.ESTUDO_SEM_PASTA)):
            with self.subTest(nome):
                s = escrever_serie(self.raiz, nome=nome)
                raiz = Path(formato.base(s["pasta"], s["uid"]))
                troca = mock.patch.object(formato, "_gravar_camada", side_effect=cheio) if nome == "disco" else contextlib.nullcontext()
                self.no_filho = nome == "pasta"
                if self.no_filho:
                    raiz.parent.mkdir(parents=True)
                    raiz.write_text("um arquivo no lugar da pasta")
                with troca:
                    res = self.rodar(s, ["abdome"])
                self.assertEqual(res["erro"], frase)
                self.assertNotIn("estudo", res)
                self.assertFalse(any("FULANO" in str(l) for l in self.registro))

    def test_mesmo_contorno_da_entrega_com_full(self):
        for regioes in (["torax", "abdome"], ["cabeca_pescoco"], ["pelve"]):
            with self.subTest(regioes=regioes):
                self.patch = False
                s = escrever_serie(self.raiz, nome="e_" + regioes[0])
                self.pronto(self.rodar(s, regioes))
                comum = dict(escrever_serie(self.raiz, nome="r_" + regioes[0]))
                extras = sorted({t for r in regioes for t in A_MAIS[r]} | {"lung_nodules"} & ({"lung_nodules"} if "torax" in regioes else set()))
                do_auto = [t for t in lote.tasks_depois_da_base("auto", regioes) if t not in extras]
                tarefas = [*extras, *do_auto]
                pedido = dict(modo="perso", anatomia_geral_full=True, tasks={t: 1 for t in tarefas}, tasks_marcadas=[],
                              protocolos_3d=["anatomia_toracica"] if "torax" in regioes else [])
                res = self.rodar(comum, regioes, estudo=False, **pedido)
                self.assertFalse(res.get("erro"), res.get("erro"))
                rs, = Path(comum["pasta"]).glob("RS_*FULL*.dcm")
                do_full, do_estudo = self.contornos_do_rs(rs, comum), self.contornos_do_estudo(s)

                self.assertLessEqual(set(do_full) - set(do_estudo), {"pleural_peric_ai", "trunk_cavitie_ai"})
                self.assertEqual({k: do_full.get(k) for k in do_estudo}, do_estudo)
                self.assertGreater(len(do_estudo), 5)

    def contornos_do_rs(self, rs, serie):
        ds = pydicom.dcmread(str(rs))
        cortes = {str(pydicom.dcmread(str(p), stop_before_pixels=True).SOPInstanceUID): int(p.stem) for p in Path(serie["pasta"]).glob("0*.dcm")}
        nomes = {int(r.ROINumber): str(r.ROIName) for r in ds.StructureSetROISequence}
        fora = {}
        for r in ds.ROIContourSequence:
            for c in r.ContourSequence:
                z = cortes[str(c.ContourImageSequence[0].ReferencedSOPInstanceUID)]
                xyz = np.array(c.ContourData, float).reshape(-1, 3)
                fora.setdefault(nomes[int(r.ReferencedROINumber)], []).append((z, *self.resumo(xyz)))
        return {k: sorted(v) for k, v in fora.items()}

    def contornos_do_estudo(self, serie):
        estudo, fora = self.estudo_de(serie), {}
        for c in range(1, estudo.camadas + 1):
            camada = estudo.ler(c)
            for e in camada.estruturas:
                fora[e["nome"]] = sorted((int(z), *self.resumo(formato.em_mm(estudo.geo, z, q))) for z, q in camada.aneis(e))
        return fora

    @staticmethod
    def resumo(xyz):
        x, y = xyz[:, 0] - xyz[0, 0], xyz[:, 1] - xyz[0, 1]
        area = abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) / 2
        return (len(xyz), *np.round([*xyz[:, :2].min(0), *xyz[:, :2].max(0)], 1).tolist(), int(round(area / 2)))

    def test_torax_traz_a_arvore_inteira_tambem_sem_nodulo(self):
        vasos = []
        original = engine.rodar_tasks

        def espiar(*a, **k):
            vasos.append(k["vasos_no_nodulo"])
            return original(*a, **k)

        s = escrever_serie(self.raiz)
        with mock.patch.object(engine, "rodar_tasks", espiar):
            self.pronto(self.rodar(s, ["torax"]))
        self.assertEqual(vasos, [False])
        self.assertIn("lung_nodules", self.pedidas)
        self.assertTrue({"lung_arteries", "lung_veins"} <= set(self.nomes(s).values()))
        self.assertIsNone(lote.cavidades_na_serie(lote.escolha_da_serie(dict(s, estudo_anatomico=True)), ["torax"]))

    def test_vaso_do_pulmao_nao_entra_no_coracao(self):
        self.bases["total_v3"] = lambda: mapa(heart=quadro(2, 12, 24, 26, 44), aorta=quadro(1, 13, 78, 45, 6))
        self.bases["lung_vessels"] = lambda: mapa(lung_arteries=(slice(2, 12), slice(40, 46), slice(10, 50)))
        s = escrever_serie(self.raiz)
        with mock.patch("radai_study_modelos.preparar_prv_da", lambda *a, **k: None):
            self.pronto(self.rodar(s, ["torax"]))
        estudo, mascaras = self.estudo_de(s), {}
        for c in range(1, estudo.camadas + 1):
            camada = estudo.ler(c)
            mascaras.update((e["chave"], camada.mascara(e)) for e in camada.estruturas)
        self.assertGreater(np.count_nonzero(mascaras["lung_arteries"]), 500)
        dentro = np.count_nonzero(mascaras["lung_arteries"] & mascaras["heart"]) * float(np.prod(estudo.geo["spacing"])) / 1000
        self.assertLessEqual(dentro, .1)

    def test_o_arquivo_do_coracao_vai_com_o_estudo(self):
        s = escrever_serie(self.raiz)

        def camaras(saida, _rt):
            import SimpleITK as sitk
            if getattr(saida, "estudo_cardiaco_gravado", False):
                return
            saida.estudo_cardiaco_gravado = True
            m = np.zeros((30, 40, 40), np.uint8)
            m[4:26, 6:34, 6:20], m[4:26, 6:34, 20:34] = 4, 5
            radai_estudo_cardiaco.publicar(radai_estudo_cardiaco.montar(s["uid"], sitk.GetImageFromArray(m), m), saida.destino, s["uid"])

        with mock.patch("radai_estudo_cardiaco.entregar", camaras):
            res = self.pronto(self.rodar(s, ["torax"]))
        self.assertIn("cardiaco", res["estudo"]["modos"])
        self.assertTrue(self.estudo_de(s).coracao)
        self.assertFalse(radai_estudo_cardiaco.existe(s["pasta"], s["uid"]), "a pasta da série não recebe o arquivo cardíaco solto")

    def test_a_regra_da_pelve_e_a_mesma_para_qualquer_sexo(self):
        esperado = {"": set(), "prostata": {"ProstateSV_ai", "PELVIS_UNION_ai"}, "loja_prostatica": {"ProstateBed_ai", "BED_UNION_ai"},
                    "pelve_ginecologica": {"UterusRef_ai", "PELVIS_UNION_ai"}}
        orgaos = {}
        for (opcao, montadas), sexo in itertools.product(esperado.items(), ("M", "F", "O", "")):
            with self.subTest(opcao=opcao, sexo=sexo):
                s = escrever_serie(self.raiz, sexo=sexo, nome="p_%s_%s" % (opcao, sexo or "vazio"))
                res = self.pronto(self.rodar(s, ["pelve"], pelve_do_estudo=opcao))
                nomes = set(self.nomes(s))
                self.assertTrue(set(radai_pelve.CADEIAS) <= nomes, "as cadeias saem em qualquer opção")
                glandulas = {n for n, k in self.nomes(s).items() if k in ("prostate", "seminal_vesicles")}
                self.assertEqual(len(glandulas), 2 if opcao == "prostata" else 0)
                self.assertEqual((nomes & SO_PEDIDAS) - glandulas, montadas)
                self.assertNotIn("faltou", res)
                orgaos.setdefault(opcao, set()).add(frozenset(nomes))
        self.assertEqual([len(v) for v in orgaos.values()], [1] * 4, "o sexo do cabeçalho não muda a lista")
        comuns = [next(iter(v)) - SO_PEDIDAS for v in orgaos.values()]
        self.assertEqual(len(set(comuns)), 1, "o resto da pelve é igual nas quatro opções")

    def test_pelve_sem_o_patch_avisa_e_entrega_o_resto(self):
        self.patch = False
        s = escrever_serie(self.raiz)
        res = self.pronto(self.rodar(s, ["pelve"], pelve_do_estudo="loja_prostatica"))
        self.assertEqual([f["estrutura"] for f in res["faltou"]], ["Drenagens pélvicas"])
        self.assertIn({"tarefa": "pelve_c19", "motivo": radai_pelve.INDISPONIVEL}, self.estudo_de(s).texto["faltou"])
        self.assertIn("Bladder_ai", self.nomes(s))
        self.assertFalse(set(self.nomes(s)) & SO_PEDIDAS)

    def test_tc_sem_pelve_ignora_a_escolha_sem_aviso(self):
        s = escrever_serie(self.raiz)
        res = self.pronto(self.rodar(s, ["abdome"], pelve_do_estudo="prostata"))
        self.assertNotIn("faltou", res)
        self.assertFalse(set(self.nomes(s)) & SO_PEDIDAS)

    def test_rm_de_cranio_que_nao_e_t1_sai_com_a_anatomia_geral_e_um_aviso(self):
        for descricao, pronto, motivo in (("AX FLAIR", True, lote.ESTUDO_SEM_T1), ("SAG T1 MPRAGE", False, lote.ESTUDO_SEM_NEURO)):
            with self.subTest(descricao):
                self.neuro_pronto = pronto
                s = escrever_serie(self.raiz, "MR", descricao, nome=descricao.split()[1])
                res = self.pronto(self.rodar(s, ["cranio"]))
                self.assertEqual([f["estrutura"] for f in res["faltou"]], ["SynthSeg"])
                self.assertEqual(self.estudo_de(s).texto["faltou"], [{"tarefa": "SynthSeg", "motivo": motivo}])
                self.assertTrue(any(motivo in str(l) for l in self.registro))
                self.assertIn("brain", self.nomes(s).values())
                self.assertNotIn("neuro", res["estudo"]["modos"])

    def test_rm_t1_traz_a_anatomia_geral_e_as_32(self):
        s = escrever_serie(self.raiz, "MR", "SAG T1 MPRAGE")
        res = self.pronto(self.rodar(s, ["cranio"]))
        chaves = set(self.nomes(s).values())
        self.assertTrue({"brain", "left_thalamus", "3rd_ventricle", "vertebrae_C2"} <= chaves, chaves)
        self.assertEqual(sum(o == snc.SYNTHSEG for o in self.origens(s).values()), 32)
        self.assertIn("neuro", res["estudo"]["modos"])
        self.assertNotIn("faltou", res)
        self.assertNotIn("prostate", chaves)

    def origens(self, serie):
        estudo = self.estudo_de(serie)
        return {e["nome"]: e["origem"] for c in range(1, estudo.camadas + 1) for e in estudo.ler(c).estruturas}

    def test_rm_do_pescoco_sem_encefalo_nao_pede_neuroanatomia(self):
        self.bases["total_mr"] = lambda: mapa(vertebrae=quadro(0, 12, 75, 42), spinal_cord=quadro(0, 12, 60, 45, 6))
        s = escrever_serie(self.raiz, "MR", "SAG T2")
        res = self.pronto(self.rodar(s, ["cabeca_pescoco"]))
        self.assertNotIn("faltou", res)

    def test_a_prostata_da_rm_so_sai_com_a_escolha(self):
        for opcao in ("", "loja_prostatica", "prostata"):
            s = escrever_serie(self.raiz, "MR", "AX T2", nome="rm_" + opcao)
            self.pronto(self.rodar(s, ["pelve"], pelve_do_estudo=opcao))
            self.assertEqual("prostate" in self.nomes(s).values(), opcao == "prostata", opcao)

    def test_sem_memoria_a_tarefa_e_pulada_e_o_resto_sai(self):
        falta = engine.RecursoPrevisto("liver_segments", 9000, 100, 100)
        s = escrever_serie(self.raiz)
        res = self.pronto(self.rodar(s, ["abdome"], falhar={"liver_segments": falta, "abdominal_muscles": RuntimeError("peso ausente")}))
        self.assertEqual([p["task"] for p in res["tasks_puladas_por_memoria"]], ["liver_segments"])
        faltou = {f["tarefa"]: f["motivo"] for f in self.estudo_de(s).texto["faltou"]}
        self.assertEqual(faltou["liver_segments"], lote.ESTUDO_SEM_MEMORIA)
        self.assertIn("abdominal_muscles", faltou)
        self.assertIn("vertebrae_body", self.nomes(s).values())

    def test_cancelar_em_tres_pontos_nao_deixa_sobra(self):
        def na_rede(_s):
            return {"falhar": {"abdominal_muscles": engine.Cancelado("parar")}}, contextlib.nullcontext()

        def no_acabamento(_s):
            return {}, mock.patch.object(radai_output.Saida, "_publicar_entrega", side_effect=engine.Cancelado("parar"))

        def na_gravacao(s):
            original = radai_pos_filho.gravar_estudo

            def gravar(*a, **k):
                raiz = Path(formato.base(s["pasta"], s["uid"]))

                def derrubar():
                    fim = time.time() + 60
                    while time.time() < fim and not (raiz.is_dir() and any(raiz.glob("*.parcial"))):
                        time.sleep(.002)
                    self.viu_parcial = raiz.is_dir() and any(raiz.glob("*.parcial"))
                    lote.cancelar_serie(s["uid"])
                threading.Thread(target=derrubar, daemon=True).start()
                return original(*a, **k)
            return {}, mock.patch.object(radai_pos_filho, "gravar_estudo", gravar)

        self.no_filho = True
        for ponto in (na_rede, no_acabamento, na_gravacao):
            for ja_havia in (False, True):
                with self.subTest(ponto=ponto.__name__, ja_havia=ja_havia):
                    s = escrever_serie(self.raiz, nome="%s_%d" % (ponto.__name__, ja_havia))
                    if ja_havia:
                        self.pronto(self.rodar(s, ["abdome"]))
                    raiz = Path(formato.base(s["pasta"], s["uid"]))
                    antes = sorted(p.name for p in raiz.iterdir()) if ja_havia else []
                    temporarias, dcm = set(os.listdir(os.environ["RADAI_TMP"])), arquivos(s["pasta"])
                    opcoes, troca = ponto(s)
                    with troca:
                        res = self.rodar(s, ["abdome"], **opcoes)
                    self.assertTrue(res.get("cancelado"), (res, self.registro[-10:]))
                    self.assertNotIn("estudo", res)
                    self.assertEqual(sorted(p.name for p in raiz.iterdir()) if raiz.is_dir() else [], antes)
                    self.assertEqual(formato.existe(s["pasta"], s["uid"]), ja_havia)
                    self.assertEqual(set(os.listdir(os.environ["RADAI_TMP"])) - temporarias, set())
                    self.assertEqual(arquivos(s["pasta"]), dcm)
                    self.assertFalse(self.marcadores.caminho(s["pasta"], s["uid"], "lock").exists())
        self.assertTrue(self.viu_parcial, "o cancelamento precisa pegar o estudo pela metade")

    def test_parar_fora_das_redes_conserva_o_estudo_anterior(self):
        """A neuroanatomia e as drenagens levam minutos, e nenhuma delas é tarefa da rede geral."""
        respostas = []

        def so_a_serie():
            respostas.append(lote.cancelar_serie(self.serie["uid"]))

        def o_lote():
            lote._JOB["cancelar"] = True

        def perder_a_trava():
            self.marcadores["lock_e_meu"] = lambda p, u: (False, "outra")

        for ponto, modalidade, regiao in (("neuro", "MR", "cranio"), ("pelve", "CT", "pelve")):
            self.durante.clear()
            self.serie = s = escrever_serie(self.raiz, modalidade, "SAG T1 MPRAGE", nome=ponto)
            anterior = self.pronto(self.rodar(s, [regiao]))["estudo"]["conjunto"]
            for pedido in (so_a_serie, o_lote, perder_a_trava):
                with self.subTest(ponto=ponto, pedido=pedido.__name__):
                    self.durante[ponto] = pedido
                    res = self.rodar(s, [regiao])
                    lote._JOB["cancelar"] = False
                    self.marcadores["lock_e_meu"] = lambda p, u: (True, "")
                    self.assertNotIn("estudo", res)
                    self.assertEqual(self.estudo_de(s).conjunto, anterior)
                    if pedido is perder_a_trava:
                        self.assertIn("reserva", res["erro"])
                    else:
                        self.assertTrue(res.get("cancelado"), res)
        self.assertEqual(respostas, [True, True])
        self.assertEqual(self.redes_paradas, 2, "a rede da neuroanatomia precisa parar no meio, e não só deixar de gravar")
        self.assertFalse(lote.cancelar_serie(self.serie["uid"]), "depois da rodada não há o que cancelar")

    def test_parar_durante_o_acabamento_conserva_o_estudo_anterior(self):
        s, original = escrever_serie(self.raiz), radai_output.Saida.full_e_oar
        anterior = self.pronto(self.rodar(s, ["abdome"]))["estudo"]["conjunto"]

        def entrega(saida, *a, **k):
            pronta = original(saida, *a, **k)
            self.assertTrue(lote.cancelar_serie(s["uid"]))
            return pronta

        with mock.patch.object(radai_output.Saida, "full_e_oar", entrega):
            self.assertTrue(self.rodar(s, ["abdome"]).get("cancelado"))
        self.assertEqual(self.estudo_de(s).conjunto, anterior)

    def test_neuroanatomia_que_nao_desenha_deixa_a_anatomia_geral(self):
        s = escrever_serie(self.raiz, "MR", "SAG T1 MPRAGE")
        with mock.patch.object(radai_output.Saida, "_entregar_snc", side_effect=RuntimeError("quebrou")):
            res = self.pronto(self.rodar(s, ["cranio"]))
        self.assertEqual([f["estrutura"] for f in res["faltou"]], ["SynthSeg"])
        self.assertEqual(self.estudo_de(s).texto["faltou"], [{"tarefa": "SynthSeg", "motivo": "RuntimeError: quebrou"}])
        self.assertIn("brain", self.nomes(s).values())

    def test_a_escolha_da_pelve_separa_o_cache_das_redes(self):
        assinaturas, original = {}, engine.configurar_cache_entrega

        def anotar(jid, **opcoes):
            original(jid, **opcoes)
            assinaturas[self.caso] = engine._CACHE_ENTREGA[jid]["assinatura"]
            raise engine.Cancelado("basta a assinatura")

        s = escrever_serie(self.raiz)
        with mock.patch.object(engine, "configurar_cache_entrega", anotar):
            for self.caso, escolha in (("nada", {}), ("prostata", dict(pelve_do_estudo="prostata")), ("utero", dict(pelve_do_estudo="pelve_ginecologica")),
                                       ("entrega", dict(estudo=False)), ("nada de novo", {})):
                self.rodar(s, ["pelve"], **escolha)
        self.assertEqual(assinaturas.pop("nada de novo"), assinaturas["nada"])
        self.assertEqual(len(set(assinaturas.values())), 4, assinaturas)

    def test_recusas_antes_de_rodar(self):
        torta = escrever_serie(self.raiz, nome="torta")
        corte = Path(torta["pasta"], "0005.dcm")
        ds = pydicom.dcmread(str(corte))
        ds.ImagePositionPatient = [-100, -100, 13.2]
        ds.save_as(str(corte))
        nuvem = escrever_serie(self.raiz, nome="nuvem")
        for serie, texto, ambiente in ((dict(torta), "não abre esta série", {}), (dict(nuvem), "nuvem", {"RADAI_RAIZES_NUVEM": nuvem["pasta"]}),
                                       (dict(nuvem, zip="exame.zip", pasta="x"), ".zip", {})):
            with self.subTest(texto), mock.patch.dict(os.environ, ambiente):
                res = self.rodar(serie, ["abdome"])
                self.assertIn(texto, res["erro"])
                self.assertNotIn(serie["uid"], res["erro"])
                self.assertEqual(self.pedidas, [])
                self.assertFalse(Path(nuvem["pasta"], "_RadAI").exists() or Path(torta["pasta"], "_RadAI").exists())
        self.assertFalse(lote.por_na_fila([dict(nuvem, zip="exame.zip", estudo_anatomico=True)])["ok"])


class PelaFila(Rodada):
    """O caminho da estação: o cartão entra por `por_na_fila` e quem roda é `_rodar_tudo`."""

    def setUp(self):
        super().setUp()
        fila.limpar()
        self.addCleanup(fila.limpar)
        lote._JOB.update(cancelar=False, pausar=False, rodando=False, resultados=[], feitas=0)

    def girar(self, *series, da_fila=True, **redes):
        with self.redes(["abdome"], **redes):
            lote._rodar_tudo(list(series), False, None, "cpu", sys.executable, 60, 60, self.registro.append, self.marcadores, "TESTE", 3600, 1.5,
                             da_fila=da_fila)

    def cartoes(self):
        return {("estudo" if fila.e_estudo(c) else "entrega"): c["estado"] for c in fila.cards()}

    def test_o_estudo_roda_sozinho_e_ao_lado_da_entrega_da_mesma_serie(self):
        for n, quais in enumerate((("estudo",), ("estudo", "entrega"), ("entrega", "estudo"), ("lista",))):
            with self.subTest(quais=quais):
                fila.limpar()
                s = escrever_serie(self.raiz, nome="f%d" % n)
                marcada = dict(s, estudo_anatomico=True)
                series = lote._com_escolhas_da_tela({"series": [s if q == "entrega" else marcada for q in quais]})
                self.assertTrue(lote.por_na_fila(series)["ok"])
                if quais == ("lista",):
                    self.girar(*series, da_fila=False)
                else:
                    self.girar()
                self.assertEqual(set(self.cartoes().values()), {Q.PRONTO}, (self.cartoes(), self.registro[-5:]))
                self.assertTrue(formato.existe(s["pasta"], s["uid"]))
                self.assertEqual(len(list(Path(s["pasta"]).glob("RS*.dcm"))), int("entrega" in quais))

    def test_o_que_nao_coube_na_memoria_volta_como_estudo(self):
        s = escrever_serie(self.raiz)
        falta = engine.RecursoPrevisto("liver_segments", 9000, 100, 100)
        lote.por_na_fila(lote._com_escolhas_da_tela({"series": [dict(s, estudo_anatomico=True)]}))
        self.girar(falhar={"liver_segments": falta})
        self.assertEqual(self.cartoes(), {"estudo": Q.PARCIAL})
        primeiro = self.estudo_de(s).conjunto
        for aceito in (False, True):
            def iniciar(series, **_k):
                self.assertTrue(series[0]["estudo_anatomico"])
                if aceito:
                    self.girar()
                return {"ok": aceito}
            with mock.patch.dict(lote._CFG, marcadores=self.marcadores, ocupado=None), mock.patch.object(lote, "iniciar", iniciar), \
                    mock.patch.object(fila, "INTERVALO_DO_COMPLEMENTO_S", 0):
                self.assertEqual(lote.tentar_complemento(livre_gib=64), {"ok": aceito})
            self.assertEqual(self.cartoes(), {"estudo": Q.PRONTO if aceito else Q.PARCIAL})
        self.assertNotEqual(self.estudo_de(s).conjunto, primeiro)
        self.assertIn("liver_segment_1", self.nomes(s).values())
        self.assertEqual(list(Path(s["pasta"]).glob("RS*.dcm")), [])


class SemMarca(Rodada):
    def test_a_entrega_de_sempre_continua_na_pasta_e_marca_concluida(self):
        s = escrever_serie(self.raiz)
        res = self.rodar(s, ["abdome"], estudo=False)
        self.assertFalse(res.get("erro"), res.get("erro"))
        self.assertTrue(Path(s["pasta"], res["rs"]).is_file())
        self.assertIn("done", self.marcadores.tocados)
        self.assertEqual(len(self.acervo), 1)
        self.assertFalse(set(self.pedidas) & A_MAIS["abdome"])
        self.assertFalse(formato.existe(s["pasta"], s["uid"]))

    def test_rm_sem_t1_continua_caindo_no_rodar_agora(self):
        s = escrever_serie(self.raiz, "MR", "AX FLAIR")
        self.assertTrue(self.rodar(s, ["cranio"], estudo=False)["erro"])


class Tarefas(unittest.TestCase):
    def test_por_regiao(self):
        for r in REGIOES:
            self.assertEqual(set(md.tasks_do_estudo_anatomico((r,))), A_MAIS[r], r)
        todas = md.tasks_do_estudo_anatomico(REGIOES)
        self.assertEqual((set(todas), len(todas)), (set().union(*A_MAIS.values()), len(set(todas))))
        self.assertFalse(set(todas) & {"teeth", "liver_lesions", "hip_implant", "total_v2"})
        self.assertFalse(set(todas) - set(engine.TASKS_PERMITIDAS))

    def test_os_dentes_ligam_por_uma_constante(self):
        with mock.patch.object(md, "DENTES_NO_ESTUDO", True):
            self.assertEqual([r for r in REGIOES if "teeth" in md.tasks_do_estudo_anatomico((r,))], ["cranio", "cabeca_pescoco"])

    def test_rm_so_leva_a_coluna_quando_ela_esta_no_campo(self):
        self.assertEqual(md.tasks_do_estudo_anatomico(REGIOES, "MR"), ())
        self.assertEqual(md.tasks_do_estudo_anatomico((), "MR", cruas={"total_mr": BASES["total_mr"]()}), ("vertebrae_mr",))


class Escolha(unittest.TestCase):
    def test_a_marca_vence_o_que_vem_junto(self):
        pedido = dict(uid="1.2", pasta="x", modalidade="CT", estudo_anatomico=True, modo="perso", protocolos=["prostata"],
                      tasks={"teeth": 1}, tasks_marcadas=["teeth"], oar_fora=["liver"], esforco="leve", pelve_do_estudo="qualquer")
        s, = lote._com_escolhas_da_tela({"series": [pedido]})
        self.assertEqual((s["modo"], s["estudo_anatomico"]), ("auto", True))
        self.assertFalse({"protocolos", "tasks", "tasks_marcadas", "oar_fora", "pelve_do_estudo"} & set(s))
        self.assertEqual(s["esforco"], lote.escolha_da_serie(dict(uid="1.2", modalidade="CT"))["esforco"])
        e = lote.escolha_da_serie(s)
        self.assertEqual((e["anatomia_geral_full"], e["pelve_do_estudo"], e["protocolos"], e["oar_fora"]), (True, "", (), ()))
        self.assertFalse(lote.vasos_so_no_nodulo(e))

    def test_o_estudo_nao_refaz_so_o_acabamento(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        pedido = dict(uid="1.2", pasta="x", modalidade="CT", estudo_anatomico=True, so_pos=True, so_pos_motores={}, so_pos_base_mm="1.5")
        s, = lote._com_escolhas_da_tela({"series": [pedido]})
        self.assertEqual([k for k in s if k.startswith("so_pos")], [])
        s, = lote._com_escolhas_da_tela({"series": [dict(pedido, estudo_anatomico=False)]})
        self.assertTrue(s["so_pos"], "a entrega de sempre continua refazendo")
        app, antes = FastAPI(), dict(lote._CFG)
        self.addCleanup(lambda: (lote._CFG.clear(), lote._CFG.update(antes)))
        lido = []
        lote.montar(app, dict(marcadores={"read_marker": lambda *a: lido.append(a)}))
        r = TestClient(app).post("/api/lote/refazer_pos", json={"series": [pedido]})
        self.assertEqual((r.status_code, r.json()), (409, {"ok": False, "erro": lote.ESTUDO_SEM_SO_POS}))
        self.assertEqual(lido, [])

    def test_so_o_encefalo_de_verdade_pede_a_neuroanatomia(self):
        import SimpleITK as sitk
        ref = sitk.Image(LADO, LADO, CORTES, sitk.sitkInt16)
        ref.SetSpacing((2, 2, 3))
        for partes, pede in ((dict(brain=quadro(2, 12, 20, 20, 50)), True), (dict(brain=quadro(2, 4, 20, 20, 10)), False),
                             (dict(vertebrae=quadro(0, 12, 20, 20, 50)), False)):
            self.assertEqual(lote._encefalo_na_rm(ref, {"total_mr": mapa(**partes)}), pede, partes)

    def test_sem_a_marca_nada_muda(self):
        for falso in (False, "true", 1, None):
            s, = lote._com_escolhas_da_tela({"series": [dict(uid="1.2", modalidade="CT", estudo_anatomico=falso, pelve_do_estudo="prostata")]})
            self.assertFalse({"estudo_anatomico", "pelve_do_estudo"} & set(s))
            self.assertFalse(lote.escolha_da_serie(s)["anatomia_geral_full"])


class Fila(unittest.TestCase):
    def setUp(self):
        self.pasta = _cleanup.temporaria("radai_rodada_fila_")
        fila.limpar()
        self.addCleanup(fila.limpar)
        self.comum = dict(uid="1.2.3.4", pasta=self.pasta, modalidade="CT", modo="auto")
        self.marcada = dict(self.comum, estudo_anatomico=True, pelve_do_estudo="loja_prostatica")

    def por(self, *series):
        return fila.acrescentar_series(lote._com_escolhas_da_tela({"series": list(series)}))

    def estados(self):
        return {bool((c.get("carga") or {}).get("estudo_anatomico")): c["estado"] for c in fila.cards()}

    def test_a_mesma_serie_cabe_nas_duas_formas(self):
        self.assertEqual(self.por(self.comum, self.marcada)["novos"], 2)
        self.assertEqual(self.por(self.comum, self.marcada)["novos"], 0)
        self.assertEqual(self.por(dict(self.marcada, pelve_do_estudo="prostata"))["atualizadas"], 1)
        excluir = {lote._chave_na_fila(self.comum)}
        self.assertTrue(fila.proxima_esperando(excluir=excluir)["estudo_anatomico"])
        self.assertFalse(fila.proxima_esperando(excluir={lote._chave_na_fila(self.marcada)}).get("estudo_anatomico"))

    def test_mexer_num_cartao_nao_mexe_no_outro(self):
        for alvo, outro in ((True, False), (False, True)):
            marca = {"estudo": True} if alvo else {}
            uid, pasta = self.comum["uid"], self.pasta
            for acao in (lambda: fila.marcar(uid, "pronto", pasta, **marca), lambda: fila.remover(uid, pasta, **marca),
                         lambda: fila.assumir(uid, pasta, **marca), lambda: fila.skipped(uid, dono="x", **marca),
                         lambda: lote._fila_diz("falhou", uid, pasta=pasta, **marca)):
                fila.limpar()
                self.por(self.comum, self.marcada)
                acao()
                self.assertEqual(self.estados().get(outro), Q.ESPERANDO)
                self.assertNotEqual(self.estados().get(alvo), Q.ESPERANDO)
        fila.limpar()
        self.por(self.comum)
        self.assertFalse(fila.ainda_esperando(self.comum["uid"], self.pasta, estudo=True))

    def test_a_lista_do_lote_acha_o_estudo_que_espera(self):
        self.por(self.marcada)
        self.assertEqual(list(lote._series_a_rodar([self.marcada], False)), [self.marcada])
        self.assertEqual(list(lote._series_a_rodar([self.comum], False)), [])

    def test_o_estudo_so_volta_quando_a_trava_solta(self):
        for trava, livre in (("vivo", False), ("morto", True)):
            m = dict(has_marker=lambda p, u, k: True, diagnostico=lambda p, u: (trava, {}))
            self.assertEqual(lote._lock_liberou(self.marcada, m), livre, trava)
            self.assertTrue(lote._lock_liberou(self.comum, m), "a entrega concluída por outra estação já responde")

    def test_a_marca_sobrevive_ao_arquivo_da_fila(self):
        self.por(self.marcada)
        c = json.loads(json.dumps(fila._ao_arquivo(fila._CARDS[0])))
        self.assertEqual((c["escolha"]["estudo_anatomico"], c["escolha"]["pelve_do_estudo"]), (True, "loja_prostatica"))
        self.assertEqual(fila.detalhe_publico(fila._CARDS[0]["carga"])["pelve_do_estudo"], "loja_prostatica")
        cid = fila._CARDS[0]["id"]
        fila.marcar(self.comum["uid"], "falhou", self.pasta, estudo=True)
        fila.repor(cid)
        self.assertTrue(fila.series_esperando()[0]["estudo_anatomico"])

    def test_o_estudo_nao_copia_rtstruct(self):
        destino = _cleanup.temporaria("radai_rodada_copia_")
        Path(self.pasta, "RS_RadAI_20261230_%s.dcm" % self.comum["uid"][-8:]).write_bytes(b"x")
        self.por(dict(self.marcada, copiar_rs_para=[destino]))
        lote._fila_diz("pronto", self.comum["uid"], pasta=self.pasta, estudo=True)
        self.assertEqual(os.listdir(destino), [])


class Sobra(unittest.TestCase):
    def test_o_estudo_publicado_no_ultimo_instante_nao_e_apagado(self):
        raiz = Path(_cleanup.temporaria("radai_rodada_sobra_"))
        velho, novo, meio = "20261230-100000-aaaa", "20261230-110000-bbbb", "20261230-120000-cccc.parcial"
        for nome in (velho, novo, meio):
            (raiz / nome).mkdir()
        (raiz / "atual.json").write_text(json.dumps(dict(formato=formato.FORMATO, conjunto=novo, camadas=1)))
        radai_pos_filho._limpar_estudo_interrompido(str(raiz), {velho})
        self.assertEqual(sorted(p.name for p in raiz.iterdir()), [velho, novo, "atual.json"])


    def test_o_cancelamento_que_chega_antes_do_processo_de_gravacao_vale(self):
        pasta = _cleanup.temporaria("radai_rodada_cedo_")
        with self.assertRaises(engine.Cancelado):
            radai_pos_filho.gravar_estudo("1", dict(pasta=pasta, uid="1", fontes=[]), cancelado=lambda: True)


class MotorDaNeuroanatomia(unittest.TestCase):
    def test_cancelar_derruba_o_processo_e_o_motor_que_ele_abriu(self):
        """O programa é o verdadeiro; só o plugin é de mentira, e abre um motor que não termina sozinho."""
        import ctypes
        import shutil
        copia = Path(_cleanup.temporaria("radai_rodada_motor_"))
        for nome in ("radai_snc_rm.py", "radai_job.py"):
            shutil.copy(AQUI.parent / "app" / nome, copia / nome)
        (copia / "radai_plugins.py").write_text(
            "import os, subprocess, sys\n_host_info = lambda *a: {}\n"
            "def discover_plugin(*a, **k):\n"
            "    motor = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
            "    open(os.path.join(os.path.dirname(__file__), 'pid.tmp'), 'w').write(str(motor.pid))\n"
            "    os.replace(os.path.join(os.path.dirname(__file__), 'pid.tmp'), os.path.join(os.path.dirname(__file__), 'pid'))\n"
            "    motor.wait()\n")

        class Raiz:
            def __truediv__(self, _nome):
                return Path(sys.executable)

        def vivo(pid):
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.OpenProcess.restype, k.WaitForSingleObject.argtypes = ctypes.c_void_p, (ctypes.c_void_p, ctypes.c_uint32)
            k.CloseHandle.argtypes = (ctypes.c_void_p,)
            h = k.OpenProcess(0x00100000, False, pid)
            try:
                return bool(h) and k.WaitForSingleObject(h, 15000) == 0x102
            finally:
                if h:
                    k.CloseHandle(h)

        inicio = time.time()
        with mock.patch.multiple(snc, __file__=str(copia / "radai_snc_rm.py"), _raiz=lambda _r: Raiz(), disponivel=lambda *a: True,
                                 sequencia_t1=lambda *a: True):
            with self.assertRaises(engine.Cancelado):
                snc.segmentar(str(copia), "1", conjunto="estudo", cancelado=lambda: (copia / "pid").exists() or time.time() - inicio > 90)
        self.assertTrue((copia / "pid").exists(), "o motor precisa ter começado")
        self.assertFalse(vivo(int((copia / "pid").read_text())), "o motor filho ficou rodando sozinho")


class Neuroanatomia(unittest.TestCase):
    """O lado que roda no Python isolado, com o plugin trocado por um de mentira que segue o contrato do verdadeiro."""

    def test_uma_estrutura_por_classe_com_nome_legivel(self):
        import types
        import SimpleITK as sitk
        job = Path(_cleanup.temporaria("radai_rodada_snc_"))
        classes = [{"class_id": "classe_%d" % i, "value": i} for i in range(1, 33)]
        spec = dict(id=snc.SYNTHSEG, classes=classes, revision="r1", runtime_id="r")
        imagem = sitk.Image(16, 16, 16, sitk.sitkUInt8)
        mascaras = []
        for c in classes[:-1]:
            m = np.zeros((16, 16, 16), np.uint8)
            m[c["value"] % 16, c["value"] // 16] = 1
            sitk.WriteImage(sitk.GetImageFromArray(m), str(job / (c["class_id"] + ".nii")))
            mascaras.append(types.SimpleNamespace(class_id=c["class_id"], path=str(job / (c["class_id"] + ".nii"))))
        (job / "model-result.json").write_text("{}")
        pedidos = []

        def identidade(modelo, classe, revisao, *, catalog=None, protocol=None):
            pedidos.append(protocol)
            return types.SimpleNamespace(roi_name=classe.title() + "_ai" if protocol else "Nabc_ai")

        neutro = lambda **k: types.SimpleNamespace(**k)
        descritor = types.SimpleNamespace(to_dict=lambda: {})
        modulos = {
            "neuro_rt": types.ModuleType("neuro_rt"),
            "neuro_rt.plugin_consent": neutro(accepted=lambda *a: True),
            "neuro_rt.contracts": neutro(validate_model_result=lambda _d, _s: neutro(masks=mascaras)),
            "neuro_rt.imaging": neutro(geometry=lambda _i: {}, validate_mask=lambda *a: None,
                                       load_input=lambda *a, **k: (imagem, dict(series_uid="1", frame_uid="2", sop_uids=["a"]))),
            "neuro_rt.model_registry": neutro(get_model_spec=lambda _m: spec),
            "neuro_rt.plugin_paths": neutro(resolve_plugin_paths=lambda *a, **k: neutro(config_dir=job, models_dir=job)),
            "neuro_rt.service": neutro(Settings=lambda *a, **k: neutro(
                model_runtime_status=lambda _s: {"available": True},
                worker_command=lambda *a, **k: [sys.executable, "-c", "pass"])),
            "neuro_rt.study_types": neutro(SeriesDescriptor=lambda *a, **k: descritor),
            "neuro_rt.roi_registry": neutro(make_roi_identity=identidade),
            "neuro_rt.study_protocols": neutro(ADVANCED="snc_rm_avancado")}
        modulos["neuro_rt"].plugin_consent = modulos["neuro_rt.plugin_consent"]
        import radai_plugins
        caminho = list(sys.path)
        self.addCleanup(sys.path.__setitem__, slice(None), caminho)
        with mock.patch.dict(sys.modules, modulos), mock.patch.object(radai_plugins, "_host_info", lambda *a: {}), \
                mock.patch.object(radai_plugins, "discover_plugin", lambda *a, **k: dict(
                    state="ready", code_dir=str(job), installation_state={}, active_version="1")):
            pedido = dict(raiz_suite=str(job), modelo=snc.SYNTHSEG, stage=str(job), uid="1", destinos=[], conjunto="estudo")
            snc._executar(job, pedido)
            estudo = json.loads((job / "resultado.json").read_text())
            snc._executar(job, dict(pedido, destinos=list(snc.NOMES_TPS), conjunto=None))
            sempre = json.loads((job / "resultado.json").read_text())
        self.assertEqual(len(estudo["nomes"]), 32)
        self.assertEqual(estudo["nomes"]["classe_1"], "Classe_1_ai")
        self.assertEqual(set(pedidos), {"snc_rm_avancado"})
        self.assertEqual(estudo["faltantes"], ["classe_32"])
        self.assertEqual(len(list(job.glob("classe_*.npy"))), 31)
        self.assertNotIn("nomes", sempre)
        self.assertEqual(len(list(job.glob("*.npy"))) - 31, 10 - len(sempre["faltantes"]))


if __name__ == "__main__":
    unittest.main()
