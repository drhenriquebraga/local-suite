"""A rede de músculos do ombro no app: quando roda, o que ela vê da TC, o lado, o cache, o cancelar, a memória e o peso.

A rede daqui é de mentira: cada canal responde ao tom de cinza do ponto. O que se confere é o caminho em volta dela.
"""
import gzip
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import _componentes  # noqa: E402

_componentes.ligar_caminho()

import numpy as np  # noqa: E402
import SimpleITK as sitk  # noqa: E402

import engine  # noqa: E402
import radai_batch as lote  # noqa: E402
import radai_cache_tasks as cache  # noqa: E402
import radai_musculos_ombro as O  # noqa: E402
import radai_v9_motores as motores  # noqa: E402

TONS = (20, 120, 220)
NOMES = ("levator scapulae", "deltoid")
FORMA = (60, 70, 80)


class Falsa:
    canais = len(TONS)

    def __init__(self, pasta=None, dispositivo="cpu"):
        self.pasta = pasta

    def __call__(self, x):
        return -np.abs(x - Falsa.tons)


def tc():
    """TC em LPS com dois músculos: o elevador à esquerda do paciente (x alto) e o deltoide à direita, em cortes diferentes."""
    hu = np.full(FORMA, -1000, np.int16)
    hu[:, 5:65, 5:75] = TONS[0]
    hu[28:32, 20:35, 50:60] = TONS[1]
    hu[33:38, 20:35, 15:25] = TONS[2]
    img = sitk.GetImageFromArray(hu)
    img.SetSpacing((1.0, 1.0, 4.0))
    img.SetOrigin((-40.0, -35.0, 100.0))
    return img


def base():
    osso = np.zeros(FORMA, bool)
    osso[30:36, 30:35, 30:35] = True
    return {n: osso for n in ("scapula_left", "clavicula_right", "sternum")}


class ComPeso(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        (self.pasta / (O.MODELO + ".pth")).write_bytes(b"peso de mentira")
        ficha = dict(labels=[dict(value=9, anatomy="deltoid", side="right"), dict(value=2, anatomy="levator scapulae", side="left")])
        (self.pasta / (O.MODELO + ".json")).write_text(json.dumps(ficha), encoding="utf-8")
        from hashlib import sha256
        novos = {n: dict(bytes=(self.pasta / n).stat().st_size, sha256=sha256((self.pasta / n).read_bytes()).hexdigest()) for n in O.ARQUIVOS}
        self.ligar(mock.patch.object(O, "ARQUIVOS", novos))
        self.ligar(mock.patch.object(O, "_conferir_memoria", lambda: None))
        self.rodadas = []

    def ligar(self, remendo):
        self.addCleanup(remendo.stop)
        return remendo.start()

    def rede_no_processo(self):
        def rodar(entrada, saida, medidas, pasta, **opcoes):
            self.rodadas.append(opcoes["dispositivo"])
            hu = sitk.GetArrayFromImage(sitk.ReadImage(str(entrada)))
            self.vistos = hu.shape[0]
            v = hu[hu != 0].astype(np.float64)
            Falsa.tons = ((np.array(TONS) - v.mean()) / v.std()).astype(np.float32)[None, :, None, None]
            ficha = Path(entrada).with_name("ficha.json")
            with mock.patch.object(O, "Rede", Falsa):
                O._worker(str(entrada), str(saida), str(ficha), str(pasta), "cpu")
            medidas.update(json.loads(ficha.read_text(encoding="utf-8")))
            return True, ""
        self.ligar(mock.patch.object(O, "rodar", rodar))

    def contornar(self, ref, b, **op):
        return O.contornar(ref, b, pasta_pesos=self.pasta, destinos={"levator_scapulae_left", "deltoid_right"}, **op)


class Desenho(ComPeso):
    def test_cada_musculo_no_lugar_e_no_lado_certos_em_qualquer_ordem_de_cortes(self):
        self.rede_no_processo()
        for orienta in ("LPS", "RAS", "LPI"):
            with self.subTest(orienta):
                ref = sitk.DICOMOrient(tc(), orienta)
                deitar = lambda m: sitk.GetArrayFromImage(sitk.DICOMOrient(self.como(m), orienta)) > 0
                saiu = self.contornar(ref, {n: deitar(m) for n, m in base().items()})
                hu = sitk.GetArrayFromImage(ref)
                self.assertEqual(set(saiu), {"levator_scapulae_left", "deltoid_right"})
                np.testing.assert_array_equal(np.asarray(saiu["levator_scapulae_left"]), hu == TONS[1])
                np.testing.assert_array_equal(np.asarray(saiu["deltoid_right"]), hu == TONS[2])

    def como(self, m):
        img = sitk.GetImageFromArray(m.astype(np.uint8))
        img.CopyInformation(tc())
        return img

    def test_a_rede_so_ve_a_altura_da_axila(self):
        self.rede_no_processo()
        self.contornar(tc(), base())
        self.assertEqual(self.vistos, 26)
        self.assertEqual(O.caixa_da_axila(tc(), base()), ((20, 46), (0, 70), (0, 80)))

    def test_sem_o_ombro_no_campo_a_rede_nao_abre(self):
        self.rede_no_processo()
        for b in ({}, {"sternum": base()["sternum"]}, None):
            with self.assertRaises(motores.AnatomiaAusente):
                self.contornar(tc(), b)
        self.assertEqual(self.rodadas, [])

    def test_a_segunda_rodada_da_mesma_tc_vem_do_cache(self):
        self.rede_no_processo()
        with tempfile.TemporaryDirectory() as onde, mock.patch.object(cache, "armado", lambda: True), mock.patch.object(cache, "pasta", lambda: Path(onde)):
            ref = tc()

            @cache.por_serie
            def serie(_s):
                cache.volume_dos_motores(ref)
                duas = self.contornar(ref, base()), self.contornar(ref, base())
                self.assertIn(O.IDENT, cache.motores_usados())
                self.assertIn(O.IDENT, cache.participacoes_v9())
                return duas
            uma, outra = serie({})
        self.assertEqual(self.rodadas, ["cpu"])
        for n in uma:
            np.testing.assert_array_equal(np.asarray(uma[n]), np.asarray(outra[n]))

    def test_placa_que_recusa_a_rede_repete_no_processador(self):
        self.rede_no_processo()
        boa = O.rodar

        def rodar(*a, **k):
            if k["dispositivo"] == "gpu":
                self.rodadas.append("gpu")
                return False, "a rede de músculos do ombro terminou com codigo 1: CUDA out of memory"
            return boa(*a, **k)
        with mock.patch.object(O, "rodar", rodar):
            self.assertTrue(self.contornar(tc(), base(), dispositivo="gpu"))
        self.assertEqual(self.rodadas, ["gpu", "cpu"])


class Processo(ComPeso):
    def script(self, texto):
        arq = self.pasta / "rede.py"
        arq.write_text(texto, encoding="utf-8")
        self.ligar(mock.patch.object(O, "__file__", str(arq)))

    def test_cancelar_fecha_a_rede(self):
        self.script("import time\nprint('corte 25 de 300', flush=True)\ntime.sleep(90)\n")
        linhas, inicio = [], time.monotonic()
        ok, motivo = O.rodar("a", "b", {}, self.pasta, log=linhas.append, cancelado=lambda: time.monotonic() - inicio > 4)
        self.assertFalse(ok)
        self.assertIn("a pedido", motivo)
        self.assertLess(time.monotonic() - inicio, 45)
        self.assertTrue(any("corte 25 de 300" in x for x in linhas), linhas)

    def test_a_queda_da_rede_conta_o_motivo(self):
        self.script("raise SystemExit('disco cheio')\n")
        ok, motivo = O.rodar("a", "b", {}, self.pasta)
        self.assertFalse(ok)
        self.assertRegex(motivo, "terminou com codigo 1: disco cheio")

    def test_a_queda_com_a_placa_intel_repete_no_processador(self):
        self.script("import os, sys\nfrom pathlib import Path\nif os.environ.get('RADAI_EXECUTOR'): os._exit(3)\n"
                    "Path(sys.argv[2]).write_text('x'); Path(sys.argv[3]).write_text('{\"dispositivo\": \"cpu\"}')\n")
        medidas = {}
        with mock.patch.dict(os.environ, RADAI_EXECUTOR="openvino_gpu"):
            ok, motivo = O.rodar(self.pasta / "tc", self.pasta / "saida", medidas, self.pasta)
        self.assertTrue(ok, motivo)
        self.assertEqual(medidas, {"dispositivo": "cpu"})

    def test_sem_memoria_a_rede_nao_abre(self):
        mock.patch.stopall()
        with mock.patch.object(engine, "memoria_e_commit", lambda: dict(total_mb=8000, livre_mb=300, commit_total_mb=9000, commit_livre_mb=500)):
            with self.assertRaises(engine.RecursoPrevisto):
                O._conferir_memoria()
        with mock.patch.object(engine, "memoria_e_commit", lambda: dict(total_mb=32000, livre_mb=20000, commit_total_mb=40000, commit_livre_mb=30000)):
            O._conferir_memoria()


class Peso(ComPeso):
    def test_peso_trocado_nao_chega_a_ser_aberto(self):
        import torch
        (self.pasta / (O.MODELO + ".pth")).write_bytes(b"peso DE mentira")
        with mock.patch.object(torch, "load", side_effect=AssertionError("abriu")):
            with self.assertRaisesRegex(ValueError, "Integridade"):
                O.Rede(self.pasta)

    def test_abre_so_como_tabela_de_numeros(self):
        import torch
        modelo = dict(out_channels=3, channels=[4, 8], act="LeakyReLU", strides=[2], num_res_units=1)
        (self.pasta / (O.MODELO + ".json")).write_text(json.dumps(dict(model=modelo, labels=[])), encoding="utf-8")
        with mock.patch.object(O, "conferir_pesos"), mock.patch.object(torch, "load", side_effect=InterruptedError) as abrir:
            with self.assertRaises(InterruptedError):
                O.Rede(self.pasta)
        self.assertIs(abrir.call_args.kwargs["weights_only"], True)

    def test_estacao_sem_o_peso_diz_o_que_falta_e_a_serie_segue(self):
        (self.pasta / (O.MODELO + ".pth")).unlink()
        ok, motivo = O.disponivel(self.pasta)
        self.assertFalse(ok)
        self.assertIn("pendrive", motivo)
        estados, erros = [], []
        with mock.patch.object(O, "_pasta", lambda p=None: self.pasta):
            motores.executar_selecao(dict(modalidade="CT", modo="perso", protocolos=("mama_direita",), tasks={"moose_lv": 0}, mama_drenagens=("right",)),
                                     (), tc(), {"total_v3": base()}, device="cpu", progresso=lambda t, e: estados.append((t[0], e)),
                                     avisar=lambda t, e: erros.append((t, str(e))))
        self.assertEqual(estados, [(O.IDENT, "running"), (O.IDENT, "missing_weights")])
        self.assertEqual([t for t, _ in erros], [O.IDENT])


class Pedido(unittest.TestCase):
    def escolha(self, **k):
        return lote.escolha_da_serie(dict(modalidade="CT", modo="perso", **k))

    def test_so_o_lado_irradiado_e_pedido_conta(self):
        for protocolo, pedido, certo in (("mama", ["left", "right"], ("left", "right")), ("mama", ["right"], ("right",)), ("mama_direita", ["left", "right"], ("right",)),
                                         ("mama_esquerda", ["right"], None), ("mama_esquerda", [], None), ("mama", "left", None), ("prostata", ["left"], None)):
            with self.subTest(protocolo=protocolo, pedido=pedido):
                self.assertEqual(self.escolha(protocolos=[protocolo], mama_drenagens=pedido).get(O.CHAVE), certo)

    def test_sem_drenagem_a_rede_nao_entra(self):
        for e in (self.escolha(protocolos=["mama"]), lote.escolha_da_serie(dict(modalidade="CT", modo="auto", mama_drenagens=["left"]))):
            self.assertNotIn(O.IDENT, motores.pedidos(e, ("torax",)))
        self.assertIn(O.IDENT, motores.pedidos(self.escolha(protocolos=["mama"], mama_drenagens=["left"]), ("torax",)))

    def test_o_pedido_sobrevive_a_fila(self):
        import radai_queue_state as fila
        s = dict(uid="1", pasta="p", modalidade="CT", modo="perso", protocolos=["mama_direita"], mama_drenagens=["right"])
        self.assertIn(O.CHAVE, fila.ESCOLHA_PERSISTIDA)
        self.assertIn(O.CHAVE, fila._ESCOLHA)
        self.assertEqual(lote._com_escolhas_da_tela({"series": [s]})[0].get(O.CHAVE), ["right"])


class Produto(unittest.TestCase):
    """O peso no registro, no pacote do pendrive, no complemento, nas licenças e na tela."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(RAIZ / "build"))
        import artefatos
        import configurar_ambiente
        import patch_bundle
        import radai_models
        import requisitos
        cls.modelos, cls.artefatos, cls.preparar, cls.patch, cls.requisitos = (
            radai_models, artefatos, configurar_ambiente, patch_bundle, requisitos)
        cls.ficha = radai_models.MODELOS[O.IDENT]

    def test_o_registro_baixa_da_fonte_publica_os_mesmos_arquivos_que_o_app_confere(self):
        self.assertEqual({n: (b, self.ficha["sha256"][n]) for n, b in self.ficha["arquivos"]},
                         {n: (f["bytes"], f["sha256"]) for n, f in O.ARQUIVOS.items()})
        self.assertEqual(self.ficha["url_por_arquivo"], {n: O.FONTE + "/files/" + n for n in O.ARQUIVOS})
        self.assertEqual(self.ficha["uso_permitido"], "livre")

    def test_entra_no_pacote_completo_e_nao_no_de_pulmao(self):
        self.assertIn(O.IDENT, self.preparar.modelos_do_perfil({"profile": "full"}))
        self.assertNotIn(O.IDENT, self.preparar.modelos_do_perfil({"profile": "lung-rt"}))
        inventario = json.loads(gzip.decompress((RAIZ / "build/inventario-portatil.json.gz").read_bytes()))
        for nome, f in O.ARQUIVOS.items():
            self.assertEqual(inventario["files"]["modelos/%s/%s" % (O.IDENT, nome)], [f["bytes"], f["sha256"]])
        impressao = self.requisitos.calcular(str(RAIZ))["impressao"]
        self.assertEqual({inventario["fingerprint"], self.requisitos.ler(str(RAIZ))["impressao"]}, {impressao})

    def test_chega_a_estacao_ja_instalada_como_complemento(self):
        itens = {k: v for k, v in self.patch.APROVADOS.items() if k.startswith("modelos/%s/" % O.IDENT)}
        self.assertEqual({k.rsplit("/", 1)[1]: v[:2] for k, v in itens.items()}, {n: (f["bytes"], f["sha256"]) for n, f in O.ARQUIVOS.items()})
        self.assertIn(O.IDENT, self.patch.plano(RAIZ)[0]["modelos"])

    def test_licenca_e_credito(self):
        texto = (RAIZ / "app/data/LICENCA-MUSCLEMAP.txt").read_text(encoding="utf-8")
        self.assertIn("MIT License", texto)
        self.assertIn("Copyright (c) 2023 MuscleMap", texto)
        for onde in ("NOTICE", "app/radai_credits.py", "app/data/bibliography.json"):
            conteudo = (RAIZ / onde).read_text(encoding="utf-8-sig")
            for parte in ("MuscleMap", "10.3390/jimaging10110262", "MIT"):
                self.assertIn(parte, conteudo, onde)
        catalogo = json.loads((RAIZ / "app/data/licencas_suite.json").read_text(encoding="utf-8-sig"))["itens"]
        item = next(i for i in catalogo if i["id"] == O.IDENT)
        self.assertEqual((item["licenca_codigo"], item["licenca_pesos"][:4]), ("MIT", "MIT,"))
        self.assertTrue(any(a["origem"] == O.FONTE and a["licenca"] == "MIT" and a["restritiva"] is False for a in self.artefatos.LICENCAS))

    def test_a_tela_recebe_o_que_falta_em_todas_as_linguas(self):
        import radai_phrases
        frases = {f[0]: f for f in radai_phrases.TABELA}
        for texto in (O.INDISPONIVEL + O.COMO_TRAZER, "Músculos do ombro"):
            self.assertEqual(len(set(frases[texto])), 12)
        for resposta in ((False, O.INDISPONIVEL + O.COMO_TRAZER), (True, "")):
            with mock.patch.object(O, "disponivel", lambda pasta_pesos=None: resposta):
                protos = {p["cod"]: p for p in lote.opcoes_da_tela("CT")["protocolos"]}
            self.assertEqual(protos["mama"]["bloqueio_drenagens"], resposta[1])
            self.assertNotIn("bloqueio_drenagens", protos["prostata"])


if __name__ == "__main__":
    unittest.main()
