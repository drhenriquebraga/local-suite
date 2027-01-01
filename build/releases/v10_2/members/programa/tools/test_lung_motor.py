"""Motor de nódulos por comando: recusas, saída completa, nenhum dado do paciente e nenhuma rede externa. A rede neural é trocada por uma falsa."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import _cleanup
import _componentes
_componentes.ligar_caminho()

import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid
import engine
import radai_lung_motor as M

PACIENTE, NOME = "PACIENTE-INVENTADO-77", "SOBRENOME^INVENTADO"
SP, FORMA = (3.0, 2.5, 2.5), (60, 110, 130)


def torax(nodulos=((30, 55, 35, 6.0),), pulmao=True):
    """Corpo elíptico com dois pulmões e esferas de tecido. Cada nódulo é (z, y, x, raio em mm)."""
    z, y, x = np.ogrid[:FORMA[0], :FORMA[1], :FORMA[2]]
    v = np.full(FORMA, -1000, np.int16)
    v[np.broadcast_to(((y - 55) / 48) ** 2 + ((x - 65) / 60) ** 2 < 1, FORMA)] = 30
    m = np.zeros(FORMA, bool)
    if pulmao:
        for cx in (35, 95):
            m |= ((z - 30) / 24) ** 2 + ((y - 55) / 32) ** 2 + ((x - cx) / 20) ** 2 < 1
        v[m] = -850
    n = np.zeros(FORMA, bool)
    for a, b, c, r in nodulos:
        n |= ((z - a) * SP[0]) ** 2 + ((y - b) * SP[1]) ** 2 + ((x - c) * SP[2]) ** 2 < r * r
    v[n] = 40
    return v, m & ~n, n


def gravar(pasta, v, serie=None, sem=(), descricao="TORAX", pid=PACIENTE, estudo=None, quadro=None):
    pasta.mkdir(parents=True, exist_ok=True)
    serie, estudo, quadro = serie or generate_uid(), estudo or generate_uid(), quadro or generate_uid()
    for i, corte in enumerate(v):
        if i in sem:
            continue
        meta = Dataset()
        meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.2"
        meta.MediaStorageSOPInstanceUID = generate_uid()
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        meta.ImplementationClassUID = "1.2.3.4"
        ds = FileDataset(None, {}, file_meta=meta, preamble=b"\0" * 128)
        ds.SOPClassUID, ds.SOPInstanceUID = meta.MediaStorageSOPClassUID, meta.MediaStorageSOPInstanceUID
        ds.Modality, ds.PatientName, ds.PatientID = "CT", NOME, pid
        ds.StudyInstanceUID, ds.SeriesInstanceUID, ds.FrameOfReferenceUID = estudo, serie, quadro
        ds.SeriesDescription, ds.InstanceNumber, ds.SeriesDate = descricao, i + 1, "20200102"
        ds.ImagePositionPatient = [-160.0, -140.0, -500.0 + i * SP[0]]
        ds.ImageOrientationPatient, ds.PixelSpacing = [1, 0, 0, 0, 1, 0], [SP[1], SP[2]]
        ds.SliceThickness, ds.Rows, ds.Columns = SP[0], v.shape[1], v.shape[2]
        ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
        ds.BitsAllocated = ds.BitsStored = 16
        ds.HighBit, ds.PixelRepresentation, ds.RescaleIntercept, ds.RescaleSlope = 15, 1, 0, 1
        ds.ConvolutionKernel = "B31f"
        ds.PixelData = corte.astype(np.int16).tobytes()
        nome = str(pasta / ("%s_%04d.dcm" % (serie[-6:], i)))
        try:
            ds.save_as(nome, enforce_file_format=True)
        except TypeError:
            ds.save_as(nome, write_like_original=False)
    return serie, estudo, quadro


class Motor(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(_cleanup.temporaria("motor_teste_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.entrada, self.saida, self.temp = self.tmp / "serie", self.tmp / "saida", self.tmp / "temp"
        self.temp.mkdir()
        temporario = patch.object(tempfile, "tempdir", str(self.temp))
        temporario.start()
        self.addCleanup(temporario.stop)
        pesos = self.tmp / "pesos"
        import radai_tasks
        for n in radai_tasks.datasets_necessarios("lung_nodules", recorte_no_corpo=False):
            p = pesos / ("Dataset%03d_x" % n) / "treino" / "fold_0"
            p.mkdir(parents=True)
            (p / "checkpoint_final.pth").write_bytes(b"peso %d" % n)
        self.pesos = pesos
        ambiente = patch.dict(os.environ, {"TOTALSEG_WEIGHTS_PATH": str(pesos)})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        rede = patch.object(M, "sem_rede")
        rede.start()
        self.addCleanup(rede.stop)
        vez = patch.object(M.Vez, "__init__", lambda s, pasta=None: s.__dict__.update(caminho=self.tmp / "vez", arquivo=None))
        vez.start()
        self.addCleanup(vez.stop)

    def chamar(self, *opcoes, nodulos=None, pulmoes=None, rede=None):
        """Roda o comando com a rede trocada. Devolve o código, a última linha e tudo o que foi impresso."""
        import radai_lung

        def falsa(ref, cfg):
            self.assertTrue(list(self.temp.iterdir()), "a série deveria estar na pasta temporária")
            if rede is not None:
                return rede(ref, cfg)
            cfg["receber_pulmoes"](pulmoes)
            cfg["receber_pontos_fora"](3)
            return nodulos if nodulos is not None and nodulos.any() else None

        saida, erros = io.StringIO(), io.StringIO()
        saida.reconfigure = lambda **_: None
        with patch.object(radai_lung, "inferir", falsa), contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erros):
            codigo = M.main([str(self.entrada), str(self.saida), *opcoes])
        tudo = saida.getvalue() + erros.getvalue()
        self.assertEqual(list(self.temp.iterdir()), [], "sobrou pasta temporária")
        return codigo, json.loads(saida.getvalue().strip().splitlines()[-1]), tudo

    def recusou(self, motivo, **mais):
        codigo, fim, tudo = self.chamar(**mais)
        self.assertEqual((codigo, fim["motivo"]), (M.CODIGOS[motivo], motivo), fim)
        self.assertFalse((self.saida / "nodulos.json").exists())
        self.limpo(tudo)
        return fim

    def limpo(self, texto):
        for proibido in (PACIENTE, "INVENTADO", str(self.tmp), self.tmp.name):
            self.assertNotIn(proibido, texto)


    def test_pasta_sem_tc(self):
        self.entrada.mkdir()
        (self.entrada / "leia.txt").write_text("nada")
        self.recusou("serie_invalida")

    def test_duas_series(self):
        v, *_ = torax()
        _, estudo, quadro = gravar(self.entrada, v)
        gravar(self.entrada, v, estudo=estudo, quadro=quadro)
        self.assertIn("2 séries", self.recusou("mais_de_uma_serie")["texto"])

    def test_corte_faltando(self):
        gravar(self.entrada, torax()[0], sem=(30,))
        self.assertIn("6.0 mm", self.recusou("corte_faltando")["texto"])

    def test_poucos_cortes(self):
        gravar(self.entrada, torax()[0][:12])
        self.recusou("serie_invalida")

    def test_fase_de_4d(self):
        gravar(self.entrada, torax()[0], descricao="Resp 30%")
        self.recusou("fase_de_4d")

    def test_sem_pulmao_nao_chama_a_rede(self):
        gravar(self.entrada, torax(pulmao=False)[0])
        self.recusou("nao_e_torax", rede=lambda *_: self.fail("a rede rodou fora do tórax"))

    def test_rede_sem_pulmao(self):
        gravar(self.entrada, torax()[0])
        self.recusou("nao_e_torax", pulmoes=None)

    def test_peso_faltando(self):
        gravar(self.entrada, torax()[0])
        nome = sorted(self.pesos.iterdir())[0]
        next(nome.rglob("*.pth")).unlink()
        self.assertIn(nome.name, self.recusou("peso_faltando")["texto"])

    def test_motor_ocupado(self):
        gravar(self.entrada, torax()[0])
        with M.Vez():
            self.recusou("motor_ocupado")

    def test_saida_ocupada_fica_como_estava(self):
        gravar(self.entrada, torax()[0])
        self.saida.mkdir()
        (self.saida / "meu.txt").write_text("fica")
        self.recusou("saida_ocupada")
        self.assertEqual([p.name for p in self.saida.iterdir()], ["meu.txt"])


    def test_dois_nodulos(self):
        lugares = ((30, 55, 35, 6.0), (24, 40, 95, 4.5))
        v, pulmoes, nod = torax(lugares)
        serie, estudo, quadro = gravar(self.entrada, v)
        codigo, fim, tudo = self.chamar("--quadros", nodulos=nod, pulmoes=pulmoes)
        self.assertEqual((codigo, fim["nodulos"]), (0, 2), fim)
        self.limpo(tudo)
        r = json.loads((self.saida / "nodulos.json").read_text(encoding="utf-8"))
        self.assertEqual((r["esquema"], r["estado"], r["frase"]), (1, "terminada", "a busca encontrou 2 nódulos"))
        self.assertEqual(r["busca"], dict(menor_mm=3.0, pontos_fora=3))
        self.assertEqual([r["serie"][k] for k in ("serie_uid", "estudo_uid", "referencial_uid", "cortes", "data", "filtro")],
                         [serie, estudo, quadro, FORMA[0], "20200102", "B31f"])
        self.assertEqual(r["paciente"], dict(chave=hashlib.sha256((PACIENTE + "\0").encode()).hexdigest(),
                                             origem="paciente", entre_datas=True))
        self.limpo(json.dumps(r, ensure_ascii=False))
        import SimpleITK as sitk
        mapa = sitk.ReadImage(str(self.saida / "nodulos.nii.gz"))
        rotulos = sitk.GetArrayFromImage(mapa)
        self.assertTrue(np.array_equal(rotulos > 0, nod))
        self.assertTrue(np.allclose(mapa.GetOrigin(), (-160, -140, -500)))
        for i, (it, (z, y, x, raio), lado) in enumerate(zip(r["nodulos"], lugares, ("direito", "esquerdo")), 1):
            self.assertEqual((it["id"], it["lado"]), ("N%d" % i, lado))
            certo = np.array([-160 + x * SP[2], -140 + y * SP[1], -500 + z * SP[0]])
            self.assertLess(np.abs(np.array(it["centro_lps_mm"]) - certo).max(), .11)
            self.assertAlmostEqual(it["volume_mm3"], (rotulos == i).sum() * np.prod(SP), delta=.06)
            self.assertAlmostEqual(it["eixo_longo_mm"], 2 * raio, delta=3)
            corte = pydicom.dcmread(next(p for p in self.entrada.iterdir()
                                         if pydicom.dcmread(p, stop_before_pixels=True).SOPInstanceUID == it["sop_uid"]),
                                    stop_before_pixels=True)
            self.assertAlmostEqual(float(corte.ImagePositionPatient[2]), -500 + it["corte"] * SP[0], places=3)
            for nome in it["quadros"].values():
                self.assertEqual((self.saida / nome).read_bytes()[:4], b"\x89PNG")
        self.assertEqual(len(r["motor"]["pesos"]), len(list(self.pesos.iterdir())))
        self.assertTrue(all(len(p["sha256"]) == 64 for p in r["motor"]["pesos"]))
        self.assertFalse([p for p in self.saida.rglob("*") if p.name.endswith(".parcial")])

    def test_nenhum_nodulo(self):
        v, pulmoes, nod = torax(())
        gravar(self.entrada, v)
        codigo, fim, _ = self.chamar(nodulos=nod, pulmoes=pulmoes)
        self.assertEqual((codigo, fim["texto"]), (0, "a busca não encontrou nódulo"))
        r = json.loads((self.saida / "nodulos.json").read_text(encoding="utf-8"))
        self.assertEqual((r["nodulos"], r["estado"]), ([], "terminada"))
        self.assertIn("não exclui nódulo", r["aviso"])

    def test_sem_numero_de_paciente_a_chave_e_do_estudo(self):
        v, pulmoes, nod = torax()
        _, estudo, _ = gravar(self.entrada, v, pid="")
        self.assertEqual(self.chamar(nodulos=nod, pulmoes=pulmoes)[0], 0)
        p = json.loads((self.saida / "nodulos.json").read_text(encoding="utf-8"))["paciente"]
        self.assertEqual(p, dict(chave=hashlib.sha256(("estudo\0" + estudo).encode()).hexdigest(), origem="estudo", entre_datas=False))

    def test_falha_no_meio_devolve_a_pasta_vazia_e_nao_conta_o_paciente(self):
        v, pulmoes, nod = torax()
        gravar(self.entrada, v)
        with patch.object(M, "quadros", side_effect=RuntimeError("erro em %s de %s" % (self.entrada, PACIENTE))):
            codigo, fim, tudo = self.chamar("--quadros", nodulos=nod, pulmoes=pulmoes)
        self.assertEqual((codigo, fim["estado"]), (30, "falhou"))
        self.assertEqual(list(self.saida.iterdir()), [])
        self.limpo(tudo)

    def test_falha_da_rede(self):
        gravar(self.entrada, torax()[0])

        def cai(ref, cfg):
            raise RuntimeError("caiu em %s" % self.entrada)

        codigo, fim, tudo = self.chamar(rede=cai)
        self.assertEqual((codigo, fim["motivo"]), (30, "falha"))
        self.limpo(tudo)

    def test_nao_carrega_tela(self):
        for nome in ("radai_panel", "radai_menu", "radai_watcher", "radai_batch", "radai_lung_screen", "fastapi", "uvicorn"):
            self.assertNotIn(nome, sys.modules)


class Rede(unittest.TestCase):
    def test_so_a_propria_maquina(self):
        import socket
        import subprocess
        codigo = ("import sys; sys.path[:0]=%r; import _componentes; _componentes.ligar_caminho()\n"
                  "import socket, threading, radai_lung_motor as M\nM.sem_rede()\n"
                  "s = socket.socket(); s.settimeout(3)\n"
                  "for destino in (('192.0.2.1', 80), ('exemplo.invalid', 443)):\n"
                  "    try: s.connect(destino); print('saiu')\n"
                  "    except OSError as e: print('barrado' if 'não usa a rede' in str(e) else 'outro ' + str(e))\n"
                  "a = socket.socket(); a.bind(('127.0.0.1', 0)); a.listen(1)\n"
                  "b = socket.socket(); b.connect(a.getsockname()); print('local')\n"
                  % [str(RAIZ / "app"), str(RAIZ / "tools")])
        r = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", codigo], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.stdout.split("\n")[:3], ["barrado", "barrado", "local"], r.stdout + r.stderr[-800:])


class RespostaDoMotor(unittest.TestCase):
    """A busca lê o que o motor devolve de verdade: só a rede é trocada, e não o que o motor faz com a resposta dela."""

    def buscar(self, mapa):
        import radai_lung
        import SimpleITK as sitk
        ref = sitk.GetImageFromArray(np.zeros(FORMA, np.int16))
        ref.SetSpacing(SP[::-1])
        recebido = {}

        def rede(ref, task, device, jid, cruas=None, **resto):
            return engine._mascaras_do_arr(mapa, task, jid, cruas, False, espacamento=ref.GetSpacing())
        with patch.object(engine, "run_ts_task", rede):
            nod = radai_lung.inferir(ref, dict(device="cpu", receber_pulmoes=lambda m: recebido.update(pulmoes=m)))
        return nod, recebido["pulmoes"]

    def test_nodulo_e_pulmao_chegam(self):
        mapa = np.zeros(FORMA, np.uint8)
        mapa[10:50, 30:80, 20:50] = 1
        mapa[28:34, 50:58, 30:38] = 2
        nod, pulmoes = self.buscar(mapa)
        self.assertEqual(int(nod.sum()), int((mapa == 2).sum()))
        self.assertGreaterEqual(int(pulmoes.sum()), int((mapa == 1).sum()))

    def test_pulmao_sem_nodulo(self):
        mapa = np.zeros(FORMA, np.uint8)
        mapa[10:50, 30:80, 20:50] = 1
        nod, pulmoes = self.buscar(mapa)
        self.assertIsNone(nod)
        self.assertTrue(pulmoes.any())

    def test_busca_sem_resposta_nao_sai_como_vazia(self):
        import radai_lung
        import SimpleITK as sitk
        ref = sitk.GetImageFromArray(np.zeros(FORMA, np.int16))
        with patch.object(engine, "run_ts_task", return_value={}), self.assertRaises(RuntimeError):
            radai_lung.inferir(ref, dict(device="cpu"))


if __name__ == "__main__":
    unittest.main()
