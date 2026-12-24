"""O pacote de treino da PRV_DA numa bancada sintética: fila, rótulos, dobras sem vazamento, licenças, hashes e medidor."""
import concurrent.futures as cf
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import nibabel as nib
import numpy as np
from scipy import ndimage as ndi

sys.dont_write_bytecode = True
RAIZ = Path(__file__).resolve().parents[1]
TREINO = RAIZ / "forge/treino/prv_da"
AFIM = np.diag([2.0, 2.0, 3.0, 1.0])
FORMA = (44, 44, 34)


def bola(centro, raio):
    g = np.meshgrid(*[np.arange(n) * s for n, s in zip(FORMA, (2.0, 2.0, 3.0))], indexing="ij")
    return sum((q - c) ** 2 for q, c in zip(g, centro)) <= raio ** 2


def linha_do_vaso():
    t = np.linspace(0, 1, 121)[:, None]
    return (1 - t) * np.array([34.0, 48.0, 66.0]) + t * np.array([24.0, 62.0, 24.0])


def caso(pasta, nome, semente, conjunto="treino", colecao="acervo_a", contraste="sem", aprovado=True, aorta_solta=False, vazado=False):
    """Um caso como a bancada grava. A mesma semente dá a mesma TC."""
    d = pasta / "casos" / nome
    d.mkdir(parents=True)
    camaras = np.zeros(FORMA, np.uint8)
    for rotulo, centro, raio in ((2, (52, 28, 54), 12), (3, (62, 44, 48), 12), (5, (52, 58, 44), 14), (1, (32, 48, 42), 17), (4, (32, 48, 42), 9),
                                 (13, (40, 60, 76), 8), (6, (54, 44, 76), 8)):
        camaras[bola(centro, raio)] = rotulo
    if aorta_solta:
        for k in range(5):
            camaras[4 + 8 * k:8 + 8 * k, 1:4, 1:6] = 6
    apendice, pericardio = bola((36, 30, 60), 7), bola((44, 46, 48), 40)
    if vazado:
        pericardio[:12, :12, :10] = True
    linha = linha_do_vaso()
    prv = np.zeros(FORMA, bool)
    for p in linha[::4]:
        prv |= bola(p, 5)

    hu = np.random.default_rng(semente).normal(0, 1, FORMA)
    hu = np.clip(40 + 150 * ndi.gaussian_filter(hu, 3) / ndi.gaussian_filter(hu, 3).std(), -900, 900).astype(np.int16)
    for vol, arq in ((hu, "tc"), (camaras, "camaras"), (apendice.astype(np.uint8), "apendice"), (pericardio.astype(np.uint8), "pericardio"), (prv.astype(np.uint8), "prv_da")):
        nib.save(nib.Nifti1Image(vol, AFIM), str(d / (arq + ".nii.gz")))
    (d / "linha_central.json").write_text(json.dumps(dict(linha_mm=linha.tolist())), encoding="utf-8")
    (d / "ficha.json").write_text(json.dumps(dict(
        id=nome, conjunto=conjunto, contraste=contraste, hu_aorta=40, cortes_somados=1, aprovado=aprovado, motivos=[] if aprovado else ["curva de 90 graus"],
        origem=dict(origem="idc", colecao=colecao, serie="1.2.3." + nome, licenca="CC BY 4.0", fonte="https://doi.org/10.0/" + colecao, corte_mm=3.0, pixel_mm=2.0),
        prv=dict(comprimento_mm=45.0, tronco_mm=10.0, volume_ml=5.0), gerado_em="2026-01-01T00:00:00")), encoding="utf-8")


def rodar(script, *argumentos):
    r = subprocess.run([sys.executable, "-B", str(TREINO / script), *map(str, argumentos)], capture_output=True, text=True, encoding="utf-8", timeout=300,
                       env=dict(os.environ, PYTHONUTF8="1"))
    if r.returncode:
        raise AssertionError(r.stdout + r.stderr)
    return r.stdout


@unittest.skipUnless(TREINO.is_dir(), "a pasta de treino só existe na oficina")
class PacoteDeTreino(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dados = Path(cls.tmp.name) / "bancada"
        for k in range(6):
            caso(cls.dados, "a%02d" % k, k, contraste="com" if k % 2 else "sem")
        caso(cls.dados, "b01", 20, colecao="acervo_b")
        caso(cls.dados, "b02", 3, colecao="acervo_b")
        caso(cls.dados, "b03", 40, colecao="acervo_b")
        caso(cls.dados, "b04", 50, colecao="acervo_b", aorta_solta=True)
        caso(cls.dados, "b05", 60, colecao="acervo_b", aprovado=False)
        caso(cls.dados, "b06", 70, colecao="acervo_b", vazado=True)
        caso(cls.dados, "t01", 40, "teste", "acervo_t")
        caso(cls.dados, "t02", 41, "teste", "acervo_t")
        (cls.dados / "recusados.jsonl").write_text(json.dumps(dict(id="z01", colecao="acervo_a", motivo="coração cortado")) + "\n", encoding="utf-8")
        cls.raw = Path(cls.tmp.name) / "nnUNet_raw"
        cls.saida = rodar("exportar.py", "--dados", cls.dados, "--saida", cls.raw, "--processos", 2)
        cls.conjunto = cls.raw / "Dataset510_PRV_DA"
        cls.ficha = json.loads((cls.conjunto / "procedencia.json").read_text(encoding="utf-8"))
        cls.dobras = json.loads((cls.conjunto / "splits_final.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def nomes(self, parte):
        im = {p.name.removesuffix("_0000.nii.gz") for p in (self.conjunto / ("images" + parte)).iterdir()}
        ro = {p.name.removesuffix(".nii.gz") for p in (self.conjunto / ("labels" + parte)).iterdir()}
        self.assertEqual(im, ro)
        return im

    def test_quem_entra_e_quem_fica_de_fora(self):
        self.assertEqual(self.nomes("Tr"), {"a00", "a01", "a02", "a03", "a04", "a05", "b01", "b02"})
        self.assertEqual(self.nomes("Ts"), {"t01", "t02"})
        fora = self.ficha["fora"]
        self.assertEqual(set(fora), {"b03", "b04", "b05", "b06", "z01"})
        self.assertIn("está no teste", fora["b03"])
        self.assertIn("aorta em pedaços", fora["b04"])
        self.assertIn("curva de 90 graus", fora["b05"])
        self.assertIn("pericárdio vazou", fora["b06"])
        self.assertIn("coração cortado", fora["z01"])

    def test_dobras_cobrem_tudo_sem_vazar(self):
        treino = self.nomes("Tr")
        self.assertEqual(len(self.dobras), 5)
        self.assertEqual(sorted(n for d in self.dobras for n in d["val"]), sorted(treino))
        for d in self.dobras:
            self.assertFalse(set(d["train"]) & set(d["val"]))
            self.assertEqual(set(d["train"]) | set(d["val"]), treino)
            self.assertEqual("a03" in d["val"], "b02" in d["val"], "a mesma TC em lados diferentes da dobra")

    def test_um_rotulo_por_voxel_com_a_prv_por_cima(self):
        d = json.loads((self.conjunto / "dataset.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(d["labels"].values()), list(range(11)))
        self.assertEqual(d["numTraining"], 8)
        r = np.asarray(nib.load(str(self.conjunto / "labelsTr/a00.nii.gz")).dataobj)
        ler = lambda n: np.asarray(nib.load(str(self.dados / "casos/a00" / (n + ".nii.gz"))).dataobj)
        camaras, prv, apendice, pericardio = ler("camaras"), ler("prv_da") > 0, ler("apendice") > 0, ler("pericardio") > 0
        self.assertTrue((r[prv] == d["labels"]["prv_lad"]).all())
        self.assertTrue((r[(camaras == 1) & ~prv] == d["labels"]["heart_myocardium"]).all())
        self.assertTrue((r[apendice & np.isin(camaras, (0, 2)) & ~prv] == d["labels"]["atrial_appendage_left"]).all())
        self.assertTrue((r[pericardio & (camaras == 0) & ~prv & ~apendice] == d["labels"]["pericardium"]).all())
        self.assertFalse(r[~pericardio & (camaras == 0) & ~prv & ~apendice].any())

    def test_tc_por_vinculo_e_hashes_conferem(self):
        self.assertTrue(os.path.samefile(self.conjunto / "imagesTr/a00_0000.nii.gz", self.dados / "casos/a00/tc.nii.gz"))
        linhas = (self.conjunto / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(linhas), 2 * 10 + 5)
        for linha in linhas:
            h, nome = linha.split("  ", 1)
            self.assertEqual(hashlib.sha256((self.conjunto / nome).read_bytes()).hexdigest(), h, nome)
        licencas = (self.conjunto / "LICENCAS.md").read_text(encoding="utf-8")
        for q in ("acervo_a | 6 | CC BY 4.0", "acervo_b | 2 |", "acervo_t | 2 |", "MOOSE", "TotalSegmentator", "nnU-Net"):
            self.assertIn(q, licencas)

    def test_medidor_separa_o_certo_do_cortado(self):
        pasta = Path(self.tmp.name) / "predicao"
        pasta.mkdir()
        im = nib.load(str(self.conjunto / "labelsTs/t01.nii.gz"))
        r = np.asarray(im.dataobj).copy()
        nib.save(im, str(pasta / "t01.nii.gz"))
        meio = r[:, :, 10:14]
        meio[meio == 10] = 1
        nib.save(nib.Nifti1Image(r, im.affine), str(pasta / "t02.nii.gz"))
        rodar("avaliar.py", "--conjunto", self.conjunto, "--predicao", pasta, "--saida", Path(self.tmp.name) / "medidas", "--processos", 1)
        d = json.loads((Path(self.tmp.name) / "medidas/resumo.json").read_text(encoding="utf-8"))
        por = {q["caso"]: q for q in d["piores"]}
        self.assertFalse(d["falhas"])
        self.assertEqual((por["t01"]["dice"], por["t01"]["pecas"], por["t01"]["linha_coberta"], por["t01"]["maior_falha_mm"]), (1.0, 1, 1.0, 0.0))
        self.assertEqual((por["t02"]["pecas"], por["t02"]["tronco_coberto"]), (2, 1.0))
        self.assertGreater(por["t02"]["maior_falha_mm"], 5)
        self.assertEqual(d["piores"][0]["caso"], "t02")
        self.assertEqual(d["geral"]["continuos"], 0.5)

    def test_nao_mistura_versoes_do_tracado(self):
        with tempfile.TemporaryDirectory() as t:
            for k in range(6):
                caso(Path(t), "m%02d" % k, k)
            ficha = Path(t) / "casos/m03/ficha.json"
            ficha.write_text(json.dumps(dict(json.loads(ficha.read_text(encoding="utf-8")), tracado="outra")), encoding="utf-8")
            with self.assertRaisesRegex(AssertionError, "2 versões do traçado"):
                rodar("exportar.py", "--dados", t, "--saida", Path(t) / "raw", "--processos", 1)

    def test_roteiro_da_nuvem(self):
        b = (TREINO / "nuvem.sh").read_bytes()
        self.assertNotIn(b"\r", b, "com CRLF o bash da máquina alugada não roda")
        t = b.decode("utf-8")
        self.assertIn('TREINADOR="nnUNetTrainerNoMirroring"', t)
        self.assertIn("splits_final.json", t)
        self.assertNotRegex(t, r"(?i)api[_-]?key|token|senha=|password")

    def test_processos_de_dados_pela_cota_da_maquina(self):
        bash = shutil.which("bash")
        if not bash or "system32" in bash.lower():
            self.skipTest("sem bash nesta máquina")
        funcao = re.search(r"^processadores\(\) \{.*?^\}", (TREINO / "nuvem.sh").read_text(encoding="utf-8"), re.S | re.M)[0]
        with tempfile.TemporaryDirectory() as t:
            for nome, texto in (("dezesseis", "1600000 100000\n"), ("livre", "max 100000\n"), ("meio", "50000 100000\n")):
                (Path(t) / nome).write_text(texto, encoding="ascii", newline="\n")
            for maquina, cota, certo in ((9, "nao_existe", 9), (64, "nao_existe", 32), (64, "dezesseis", 16), (8, "dezesseis", 8), (20, "livre", 20), (20, "meio", 1)):
                r = subprocess.run([bash, "-euo", "pipefail", "-c", funcao + "\nprocessadores " + cota], cwd=t, capture_output=True, text=True,
                                   env=dict(os.environ, RUNPOD_CPU_COUNT=str(maquina)))
                self.assertEqual(r.stdout.strip(), str(certo), (maquina, cota, r.stderr))


@unittest.skipUnless(TREINO.is_dir(), "a pasta de treino só existe na oficina")
class Retracado(unittest.TestCase):
    def test_so_os_casos_de_outra_versao_do_tracado_sao_refeitos(self):
        sys.path[:0] = [str(TREINO), str(Path(__file__).parent)]
        import bancada
        from test_prv_sulco import coracao
        versao = bancada.versao_do_tracado()
        with tempfile.TemporaryDirectory() as t:
            dados = Path(t)
            hu, camaras, pericardio = coracao((1.5, 1.5, 1.5))
            base = dict(id="x01", conjunto="treino", contraste="sem", origem=dict(colecao="acervo_a"), aprovado=False, motivos=["motivo antigo"])
            for nome in ("x01", "x02"):
                (dados / "casos" / nome).mkdir(parents=True)
                (dados / "casos" / nome / "ficha.json").write_text(json.dumps(dict(base, id=nome, tracado="outra")), encoding="utf-8")
            for vol, arq in ((hu.astype(np.int16), "tc"), (camaras.astype(np.uint8), "camaras"), (np.zeros(hu.shape, np.uint8), "apendice"), (pericardio.astype(np.uint8), "pericardio")):
                nib.save(nib.Nifti1Image(vol, np.diag([1.5, 1.5, 1.5, 1.0])), str(dados / "casos/x01" / (arq + ".nii.gz")))
            bancada.retracar(dados, versao, 1)
            ficha = json.loads((dados / "casos/x01/ficha.json").read_text(encoding="utf-8"))
            self.assertEqual((ficha["tracado"], ficha["origem"], ficha["conjunto"]), (versao, dict(colecao="acervo_a"), "treino"))
            self.assertGreater(ficha["prv"]["tronco_mm"], 3)
            self.assertNotIn("motivo antigo", ficha["motivos"])
            linha = np.array(json.loads((dados / "casos/x01/linha_central.json").read_text(encoding="utf-8"))["linha"], float)
            sem = "sem o tronco da coronária esquerda"
            curto = dict(ficha["prv"], tronco_mm=0.0)
            conferir = lambda f: bancada.conferir(camaras, pericardio, None, f, linha, np.full(3, 1.5))[0]
            self.assertNotIn(sem, conferir(curto), "bifurcação junto do óstio não é falta de tronco")
            curto["metodo"] = dict(trechos=dict(origem="alto do sulco; falta o arco proximal"))
            self.assertIn(sem, conferir(curto))
            self.assertEqual({p.name for p in (dados / "casos/x01").iterdir()},
                             {"tc.nii.gz", "camaras.nii.gz", "apendice.nii.gz", "pericardio.nii.gz", "prv_da.nii.gz", "linha_central.json", "miniatura.png", "ficha.json"})
            self.assertEqual(json.loads((dados / "casos/x02/ficha.json").read_text(encoding="utf-8"))["tracado"], "outra", "sem estruturas não há o que retraçar")
            antes = (dados / "casos/x01/ficha.json").stat().st_mtime_ns
            bancada.retracar(dados, versao, 1)
            self.assertEqual((dados / "casos/x01/ficha.json").stat().st_mtime_ns, antes, "o que já está na versão atual não se refaz")
        with unittest.mock.patch.dict(bancada.TRACADO, margem_mm=4.0):
            self.assertNotEqual(bancada.versao_do_tracado(), versao, "mudar a margem muda a versão")


@unittest.skipUnless(TREINO.is_dir(), "a pasta de treino só existe na oficina")
class FilaSemNinguemOlhando(unittest.TestCase):
    """O laço da fila de verdade, com rede, redes neurais e acabamento de mentira."""

    def rodar_fila(self, pasta, casos, internet=lambda: None):
        sys.path[:0] = [str(TREINO)]
        import bancada
        baixou, acabou, esperas = Counter(), Counter(), []

        def trazer(item, a):
            baixou[item["id"]] += 1
            if casos[item["id"]].get("rede", 0) >= baixou[item["id"]]:
                raise OSError("conexão perdida")
            return b"", 0.0

        def ler(item, chegou, a):
            chegou.result()
            if casos[item["id"]].get("sem_coracao"):
                raise bancada.sg.SemCaso("sem coração na imagem")
            return np.zeros((4, 4, 4), np.int16), np.ones(3), np.zeros(3), 1, 0.0

        def acabar(destino, item, *resto):
            acabou[item["id"]] += 1
            if casos[item["id"]].get("fim", 0) >= acabou[item["id"]]:
                raise MemoryError("sem memória")
            (destino / item["id"]).mkdir(parents=True)
            (destino / item["id"] / "ficha.json").write_text(json.dumps(dict(id=item["id"], tracado=bancada.versao_do_tracado())), encoding="utf-8")
            return item["id"], [], 0.0, 0.0

        def conectar(*a, **k):
            internet()
            return SimpleNamespace(close=lambda: None)
        (pasta / "selecao.json").write_text(json.dumps(dict(itens=[dict(id=n, colecao="acervo", origem="idc") for n in casos])), encoding="utf-8")
        opcoes = SimpleNamespace(selecao=pasta / "selecao.json", dados=pasta, redes=None, aparelho="CPU", suite=None, so=None, adiante=2, limite=0, livre_gb=0)
        troca, saida = unittest.mock.patch.object, io.StringIO()
        with troca(bancada, "PORTA_DA_FILA", 0), troca(bancada, "prioridade_baixa", lambda: None), troca(bancada, "trazer", trazer), \
                troca(bancada, "ler", ler), troca(bancada, "acabar_caso", acabar), troca(bancada.sg, "carregar_redes", lambda *a: dict(localizador=None)), \
                troca(bancada.sg, "localizar", lambda v, *a: ((slice(None),) * 3, {})), troca(bancada.sg, "reamostrar", lambda *a: None), \
                troca(bancada.sg, "pontuar", lambda *a: None), troca(bancada.cf, "ProcessPoolExecutor", lambda n, initializer=None: cf.ThreadPoolExecutor(n)), \
                troca(bancada.socket, "create_connection", conectar), troca(bancada.time, "sleep", esperas.append), contextlib.redirect_stdout(saida):
            bancada.main(opcoes)
        prontos = {p.parent.name for p in (pasta / "casos").glob("*/ficha.json")}
        diario = pasta / "recusados.jsonl"
        recusados = [json.loads(l)["id"] for l in diario.read_text(encoding="utf-8").splitlines()] if diario.is_file() else []
        return prontos, recusados, baixou, esperas, saida.getvalue()

    def test_falha_passageira_volta_para_a_fila(self):
        with tempfile.TemporaryDirectory() as t:
            casos = dict(bom1={}, caiu_uma=dict(rede=1), caiu_sempre=dict(rede=99), sem=dict(sem_coracao=True), quebrou_no_fim=dict(fim=1), bom2={})
            prontos, recusados, baixou, _, saida = self.rodar_fila(Path(t), casos)
            self.assertEqual(prontos, {"bom1", "bom2", "caiu_uma", "quebrou_no_fim"})
            self.assertEqual(recusados, ["sem"], "falha de rede não é recusa: o caso tem de poder voltar")
            self.assertEqual(dict(baixou), dict(bom1=1, bom2=1, caiu_uma=2, quebrou_no_fim=2, sem=1, caiu_sempre=3))
            self.assertIn("1 casos falharam 3 vezes", saida)
            prontos, _, baixou, _, _ = self.rodar_fila(Path(t), dict(casos, caiu_sempre={}))
            self.assertIn("caiu_sempre", prontos)
            self.assertEqual(dict(baixou), dict(caiu_sempre=1), "o que já está pronto ou recusado não se refaz")

    def test_sem_internet_a_fila_espera(self):
        with tempfile.TemporaryDirectory() as t:
            quedas = iter([True] * 5)

            def internet():
                if next(quedas, False):
                    raise OSError("sem rota")
            prontos, _, _, esperas, saida = self.rodar_fila(Path(t), dict(a=dict(rede=1), b={}), internet)
            self.assertEqual((prontos, esperas.count(60)), ({"a", "b"}, 5))
            self.assertEqual(saida.count("sem internet"), 1)

    def test_parar_nao_prende_a_fila_sem_internet(self):
        with tempfile.TemporaryDirectory() as t:
            def internet():
                (Path(t) / "PARAR").touch()
                raise OSError("sem rota")
            prontos, _, baixou, _, _ = self.rodar_fila(Path(t), {n: dict(rede=99) for n in "abcdefgh"}, internet)
            self.assertFalse(prontos)
            self.assertLess(len(baixou), 8)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
