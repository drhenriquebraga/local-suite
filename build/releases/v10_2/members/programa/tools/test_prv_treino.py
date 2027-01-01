"""O pacote de treino da PRV_DA numa bancada sintética: fila, rótulos, dobras sem vazamento, licenças, hashes, medidor, revisões do médico
e o roteiro da máquina alugada."""
import argparse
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
import time
import unittest
import unittest.mock
from collections import Counter
from importlib import metadata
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


def caso(pasta, nome, semente, conjunto="treino", colecao="acervo_a", contraste="sem", aprovado=True, aorta_solta=False, vazado=False, tracado="v1"):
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
    (d / "miniatura.png").write_bytes(b"figura")
    (d / "ficha.json").write_text(json.dumps(dict(
        id=nome, conjunto=conjunto, contraste=contraste, hu_aorta=40, cortes_somados=1, aprovado=aprovado, motivos=[] if aprovado else ["curva de 90 graus"],
        origem=dict(origem="idc", colecao=colecao, serie="1.2.3." + nome, licenca="CC BY 4.0", fonte="https://doi.org/10.0/" + colecao, corte_mm=3.0, pixel_mm=2.0),
        prv=dict(comprimento_mm=45.0, tronco_mm=10.0, volume_ml=5.0, gerado_em="2026-01-01T00:00:00", autoria={}), tracado=tracado, medidas={},
        gerado_em="2026-01-01T00:00:00")), encoding="utf-8")


def rodar(script, *argumentos):
    r = subprocess.run([sys.executable, "-B", str(TREINO / script), *map(str, argumentos)], capture_output=True, text=True, encoding="utf-8", timeout=300,
                       env=dict(os.environ, PYTHONUTF8="1"))
    if r.returncode:
        raise AssertionError("%s saiu com %#x\n%s%s" % (script, r.returncode, r.stdout, r.stderr))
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

    def test_falta_de_memoria_para_em_vez_de_perder_o_caso(self):
        sys.path[:0] = [str(TREINO)]
        import exportar
        de_verdade = exportar.um_caso

        def um_caso(pasta, *resto):
            if pasta.name == "a02":
                raise MemoryError
            return de_verdade(pasta, *resto)
        trocar = unittest.mock.patch.object
        with tempfile.TemporaryDirectory() as t, trocar(exportar, "um_caso", um_caso), trocar(exportar.cf, "ProcessPoolExecutor", cf.ThreadPoolExecutor), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(SystemExit, "Faltou memória para exportar: a02"):
                exportar.main(SimpleNamespace(dados=self.dados, saida=Path(t), forge=None, numero=510, processos=2, sem_somas=True, minimo=(10, 5)))
            self.assertFalse((Path(t) / "Dataset510_PRV_DA/dataset.json").exists(), "um conjunto com um caso a menos não pode parecer pronto")

    def test_roteiro_da_nuvem(self):
        b = (TREINO / "nuvem.sh").read_bytes()
        self.assertNotIn(b"\r", b, "com CRLF o bash da máquina alugada não roda")
        t = b.decode("utf-8")
        treinadores = (TREINO / "forja_treinadores.py").read_text(encoding="utf-8")
        for nome, base in re.findall(r"^class (nnUNetTrainerForja\w*)\((?:_Prova, )?(\w+)\)", treinadores, re.M):
            self.assertTrue(base.startswith("nnUNetTrainerForja") or base == "nnUNetTrainerNoMirroring", nome + " espelharia o lado da artéria")
        for nome in re.findall(r'(?:TREINO|AJUSTE)="(nnUNet\w+)"', t):
            self.assertRegex(treinadores, r"(?m)^class %s\(" % nome)
        self.assertIn("splits_final.json", t)
        self.assertNotRegex(t, r"(?i)api[_-]?key|token|senha=|password")

    def test_maquina_alugada_instala_as_versoes_daqui(self):
        """O que lê, reamostra e grava os volumes, e o nnU-Net que abre o modelo. O batchgeneratorsv2 é outro de propósito, com o motivo no roteiro."""
        fixas = dict(re.findall(r"([\w-]+)==([\w.]+)", re.search(r'^VERSOES="([^"]+)"', (TREINO / "nuvem.sh").read_text(encoding="utf-8"), re.M)[1]))
        for nome in ("nnunetv2", "batchgenerators", "acvl-utils", "dynamic-network-architectures", "SimpleITK", "blosc2", "scipy", "scikit-image"):
            try:
                aqui = metadata.version(nome)
            except metadata.PackageNotFoundError:
                self.skipTest("sem o nnU-Net completo nesta máquina")
            self.assertEqual(fixas.get(nome), aqui, nome)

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

    def test_comando_por_ssh_acha_as_variaveis_da_maquina(self):
        """Sem o número da máquina, DESLIGAR=1 não desliga nada, e ela fica cobrando depois do fim."""
        bash = shutil.which("bash")
        if not bash or "system32" in bash.lower():
            self.skipTest("sem bash nesta máquina")
        funcao = re.search(r"^variaveis_da_runpod\(\) \{.*?^\}", (TREINO / "nuvem.sh").read_text(encoding="utf-8"), re.S | re.M)[0]
        ver = "\nvariaveis_da_runpod $1\nbash -c 'echo \"${RUNPOD_POD_ID:-nada}|${RUNPOD_API_KEY:-nada}|${OUTRA:-nada}|${PATH##*:}\"'"
        limpo = {k: v for k, v in os.environ.items() if not k.startswith("RUNPOD_")}
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "environ").write_bytes(b"RUNPOD_POD_ID=abc123\0RUNPOD_API_KEY=duas palavras\0OUTRA=1\0PATH=/da/imagem\0")
            for arquivo, antes, certo in (("environ", {}, "abc123|duas palavras|nada|/da/imagem"), ("environ", {"RUNPOD_POD_ID": "ja_tinha"}, "ja_tinha|nada|nada"),
                                          ("nao_existe", {}, "nada|nada|nada")):
                r = subprocess.run([bash, "-euo", "pipefail", "-c", funcao + ver, "x", arquivo], cwd=t, capture_output=True, text=True, env=dict(limpo, **antes))
                self.assertEqual(r.stdout.strip()[:len(certo)], certo, (arquivo, antes, r.stderr))


def revisar(dados, desenhos):
    """O que o médico faz na Forja: abre o caso, muda o desenho e marca como revisado, ou só salva o rascunho."""
    sys.path[:0] = [str(RAIZ / "forge/app")]
    from forge_servidor import Forge
    forja = Forge(dict(dados=dados, revisor="Médica do teste", porta=0, config=""))
    for caso_forja in forja.projeto("prv_da")["casos"]:
        if caso_forja["original"] in desenhos:
            mudar, estado = desenhos[caso_forja["original"]]
            aberto = forja.abrir_caso("prv_da", caso_forja["id"], "prv_da")
            m = mudar(aberto["estruturas"]["prv_da"]["carregada"][aberto["corte"]].copy())
            gravada = next(e["gravada"] for e in aberto["meta"]["estruturas"] if e["id"] == "prv_da")
            forja.salvar("prv_da", caso_forja["id"], m.astype(np.uint8).tobytes(order="F"), estado, dict(minutos=3, sha256_tc=aberto["sha256_tc"], gravada=gravada),
                         "prv_da", aberto["meta"]["caixa"])


@unittest.skipUnless(TREINO.is_dir(), "a pasta de treino só existe na oficina")
class RevisaoDoMedico(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        sys.path[:0] = [str(TREINO)]
        import bancada
        versao = bancada.versao_do_tracado()
        cls.forja = Path(cls.tmp.name) / "forja"
        cls.banco = cls.forja / "PRV_DA_v5"
        for k in range(6):
            caso(cls.banco, "a%02d" % k, k, tracado=versao)
        for k in range(3):
            caso(cls.banco, "t%02d" % k, 40 + k, "teste", "acervo_t", tracado=versao)
        rodar("projeto.py", "--dados", cls.forja)

        def engrossar(m):
            return ndi.binary_dilation(m)

        def partir(m):
            m[:, :, m.shape[2] // 2 - 2:m.shape[2] // 2 + 2] = False
            return m
        revisar(cls.forja, dict(a00=(engrossar, "revisado"), a01=(engrossar, "revisado"), a02=(partir, "revisado"), a03=(engrossar, "rascunho"),
                                a04=(engrossar, "duvida"), t00=(engrossar, "revisado"), t01=(engrossar, "revisado")))
        cls.pacote, cls.preparo = Path(cls.tmp.name) / "pacote", Path(cls.tmp.name) / "preparo"
        cls.comum = ["--bancada", cls.banco, "--preparo", cls.preparo, "--forge", cls.forja, "--processos", 2]
        cls.saida = rodar("pacote.py", *cls.comum, "--saida", cls.pacote, "--minimo", 2, 2)
        cls.principal, cls.conjunto = (cls.pacote / "nnUNet_raw" / n for n in ("Dataset510_PRV_DA", "Dataset511_PRV_DA_REVISADA"))

    @staticmethod
    def mascara(arquivo, valor=10):
        return np.asarray(nib.load(str(arquivo)).dataobj) == valor

    def test_so_o_que_o_medico_deu_por_revisado(self):
        nomes = lambda p: {q.name.split(".")[0].removesuffix("_0000") for q in (self.conjunto / p).iterdir()}
        self.assertEqual((nomes("imagesTr"), nomes("labelsTr")), ({"a00", "a01"},) * 2)
        self.assertEqual((nomes("imagesTs"), nomes("labelsTs"), nomes("codigoTs")), ({"t00", "t01"},) * 3)
        self.assertIn("a02 | a PRV revisada está vazia ou em mais de uma peça", self.saida)
        self.assertNotIn("a03", self.saida, "rascunho em curso não é revisão")
        procedencia = json.loads((self.conjunto / "procedencia.json").read_text(encoding="utf-8"))
        self.assertEqual((procedencia["revisao_medica"], set(procedencia["revisoes_sha256"])), ("feita", {"a00", "a01", "t00", "t01"}))
        self.assertIn("revisada por médico", (self.conjunto / "LICENCAS.md").read_text(encoding="utf-8"))

    def test_o_desenho_do_medico_e_o_rotulo_e_o_do_codigo_fica_para_comparar(self):
        do_codigo = self.mascara(self.banco / "casos/t00/prv_da.nii.gz", 1)
        do_medico = ndi.binary_dilation(do_codigo)
        np.testing.assert_array_equal(self.mascara(self.conjunto / "labelsTs/t00.nii.gz"), do_medico)
        np.testing.assert_array_equal(self.mascara(self.conjunto / "codigoTs/t00.nii.gz"), do_codigo)
        np.testing.assert_array_equal(self.mascara(self.principal / "labelsTs/t00.nii.gz"), do_codigo, "o primeiro treino não pode ver a revisão dos casos de teste")
        linhas = json.loads((self.conjunto / "linhas.json").read_text(encoding="utf-8"))
        t = np.linspace(0, 1, 200)[:, None]
        certa = (1 - t) * linha_do_vaso()[0] + t * linha_do_vaso()[-1]
        longe = np.linalg.norm(np.array(linhas["t00"])[:, None] - certa[None], axis=2).min(1)
        self.assertLess(longe.max(), 2.5, "a linha do meio saiu do vaso")
        self.assertLess(np.linalg.norm(np.array(linhas["t00"][0]) - certa[0]), 9, "a linha não começa no óstio")
        self.assertLess(np.linalg.norm(np.array(linhas["t00"][-1]) - certa[-1]), 9)

    def test_o_medidor_diz_quem_ficou_mais_perto_do_medico(self):
        rede = Path(self.tmp.name) / "rede"
        rede.mkdir()
        for n in ("t00", "t01"):
            shutil.copyfile(self.conjunto / "labelsTs" / (n + ".nii.gz"), rede / (n + ".nii.gz"))
        torto = Path(self.tmp.name) / "torto"
        torto.mkdir()
        for n in ("t00", "t01"):
            im = nib.load(str(self.conjunto / "labelsTs" / (n + ".nii.gz")))
            nib.save(nib.Nifti1Image(np.roll(np.asarray(im.dataobj), 3, 0), im.affine), str(torto / (n + ".nii.gz")))
        saida = rodar("avaliar.py", "--conjunto", self.conjunto, "--predicao", rede, "--saida", Path(self.tmp.name) / "medidas", "--processos", 1,
                      "--comparar", "codigo=%s" % (self.conjunto / "codigoTs"), "torto=%s" % torto)
        d = json.loads((Path(self.tmp.name) / "medidas/resumo.json").read_text(encoding="utf-8"))
        self.assertEqual(d["geral"]["dice"]["mediana"], 1.0)
        self.assertLess(d["rivais"]["codigo"]["dice"]["mediana"], 0.95)
        self.assertEqual(d["rivais"]["torto"]["contra a rede"], dict(casos=2, rede_mais_perto=2, rede_mais_longe=0))
        self.assertIn("mais perto da referência em 2 de 2 casos", saida)
        self.assertIn("desenho revisado pelo médico", saida)

    def test_segunda_volta_leva_so_o_revisado_e_a_rede(self):
        modelo = Path(self.tmp.name) / "PRV_DA_modelo.zip"
        modelo.write_bytes(b"rede")
        menor = Path(self.tmp.name) / "menor"
        rodar("pacote.py", *self.comum, "--saida", menor, "--modelo", modelo, "--minimo", 2, 2)
        self.assertEqual([p.name for p in (menor / "nnUNet_raw").iterdir()], ["Dataset511_PRV_DA_REVISADA"])
        somas = {l.split("  ", 1)[1]: l.split("  ", 1)[0] for l in (menor / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()}
        self.assertEqual(set(somas), {"nuvem.sh", "avaliar.py", "forja_treinadores.py", "LEIA-ME.txt", "PRV_DA_modelo.zip"})
        for nome, h in somas.items():
            self.assertEqual(hashlib.sha256((menor / nome).read_bytes()).hexdigest(), h)

    def test_poucos_revisados_nao_viram_ajuste(self):
        fora = Path(self.tmp.name) / "poucos"
        saida = rodar("exportar.py", "--dados", self.preparo, "--saida", fora, "--forge", self.forja, "--processos", 1)
        self.assertIn("há 2 revisados de treino e 2 de teste; pede pelo menos 10 e 5", saida)
        self.assertEqual([p.name for p in fora.glob("Dataset*")], ["Dataset510_PRV_DA"])

    def test_o_preparo_nao_muda_a_bancada(self):
        origem, copia = self.banco / "casos/a00", self.preparo / "casos/a00"
        self.assertTrue(os.path.samefile(origem / "tc.nii.gz", copia / "tc.nii.gz"))
        for nome in ("prv_da.nii.gz", "linha_central.json", "ficha.json"):
            self.assertFalse(os.path.samefile(origem / nome, copia / nome), nome + " por vínculo: o retraçado mudaria a bancada")


@unittest.skipUnless(TREINO.is_dir(), "a pasta de treino só existe na oficina")
class RoteiroDaMaquina(unittest.TestCase):
    """O nuvem.sh de verdade, com um nnU-Net de mentira que cai, trava ou termina na hora marcada."""
    TREINO_FALSO = '''#!/usr/bin/env bash
pasta="$nnUNet_results/$1/$7__$5__$2/fold_$3"; mkdir -p "$pasta/validation"
echo "vez ${10:-}" >> "$RAIZ/chamadas"; vez=$(grep -c vez "$RAIZ/chamadas"); echo "$$" > "$RAIZ/pid"
gravar() { echo "$vez" >> "$pasta/checkpoint_$1.pth"; }
travar() { sleep 280 > /dev/null 2>&1; }
'''
    PYTHON_FALSO = '''#!/usr/bin/env bash
case "$1" in
  -c) echo "$RAIZ/pacote" ;;
  -) cat > /dev/null; for a in "$@"; do case "$a" in *.zip) : > "$a" ;; esac; done ;;
esac
'''

    def setUp(self):
        self.bash = shutil.which("bash")
        if not self.bash or "system32" in self.bash.lower():
            self.skipTest("sem bash nesta máquina")
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        shutil.copyfile(TREINO / "nuvem.sh", self.raiz / "nuvem.sh")
        for p in ("bin", "pacote/training/nnUNetTrainer", "nnUNet_raw/Dataset510_PRV_DA", "nnUNet_preprocessed/Dataset510_PRV_DA"):
            (self.raiz / p).mkdir(parents=True)
        (self.raiz / "forja_treinadores.py").touch()
        (self.raiz / "nnUNet_preprocessed/Dataset510_PRV_DA/pronto_M").touch()
        conjunto = self.raiz / "nnUNet_raw/Dataset510_PRV_DA"
        (conjunto / "dataset.json").write_text("{}", encoding="ascii")
        (conjunto / "SHA256SUMS.txt").write_text(hashlib.sha256(b"{}").hexdigest() + "  dataset.json\n", encoding="ascii", newline="\n")
        self.programa("python", self.PYTHON_FALSO)
        self.programa("nnUNetv2_predict_from_modelfolder", "#!/usr/bin/env bash\n")
        self.programa("runpodctl", '#!/usr/bin/env bash\necho "$*" >> "$RAIZ/runpod"\n')

    def programa(self, nome, texto):
        (self.raiz / "bin" / nome).write_text(texto, encoding="utf-8", newline="\n")
        (self.raiz / "bin" / nome).chmod(0o755)

    def rodar(self, etapa, treino, **variaveis):
        self.programa("nnUNetv2_train", self.TREINO_FALSO + treino)
        ambiente = dict(os.environ, PATH=str(self.raiz / "bin") + os.pathsep + os.environ["PATH"], RAIZ=self.raiz.as_posix(), PROVA="1", INSTALAR="0", ESPERA="0",
                        SOLTO="1", MINUTO="1") | variaveis
        r = subprocess.run([self.bash, (self.raiz / "nuvem.sh").as_posix(), etapa], env=ambiente, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=300)
        feitas = self.raiz / "chamadas"
        return r.returncode, r.stdout.decode("utf-8", "replace"), [l.removeprefix("vez ").strip() for l in feitas.read_text().splitlines()] if feitas.is_file() else []

    def test_queda_continua_do_ultimo_ponto_gravado(self):
        saiu, texto, chamadas = self.rodar("treinar", '''case "$vez" in
  1) gravar latest; exit 1 ;;
  2) gravar final; rm "$pasta/checkpoint_latest.pth"; exit 1 ;;
  3) echo {} > "$pasta/validation/summary.json" ;;
esac''')
        self.assertEqual((saiu, chamadas), (0, ["", "--c", "--val"]), texto)
        self.assertIn("pronta", texto)
        self.assertEqual(self.rodar("treinar", "")[2], chamadas, "o que já terminou não se treina de novo")

    def test_cair_andando_nao_conta_como_defeito(self):
        saiu, texto, chamadas = self.rodar("treinar", '''if [ "$vez" -lt 6 ]; then gravar latest; exit 1; fi
gravar final; echo {} > "$pasta/validation/summary.json"''')
        self.assertEqual((saiu, len(chamadas)), (0, 6), texto)

    def test_defeito_repetido_para_em_vez_de_gastar(self):
        saiu, texto, chamadas = self.rodar("treinar", "exit 1")
        self.assertNotEqual(saiu, 0)
        self.assertEqual(len(chamadas), 3, texto)
        self.assertIn("três quedas no mesmo ponto", texto)

    def test_teto_de_gasto_para_tudo_e_desliga(self):
        saiu, texto, chamadas = self.rodar("tudo", "travar", PRECO="60", TETO="12", DESLIGAR="1", RUNPOD_POD_ID="maquina")
        self.assertNotEqual(saiu, 0)
        self.assertEqual(len(chamadas), 1)
        self.assertIn("Chegou ao teto", texto)
        self.assertIn("pod stop maquina", (self.raiz / "runpod").read_text())
        self.assertEqual((self.raiz / "segundos_ligada").read_text().strip(), "720")
        vivo = subprocess.run([self.bash, "-c", "kill -0 " + (self.raiz / "pid").read_text().strip()], capture_output=True).returncode == 0
        self.assertFalse(vivo, "o treino seguiu rodando depois do teto")

    def test_erro_da_tempo_de_ler_e_nao_derruba_quem_recomecou(self):
        self.programa("flock", '#!/usr/bin/env bash\n[ ! -f "$RAIZ/outro" ]\n')
        comeco = time.monotonic()
        saiu, texto, _ = self.rodar("tudo", "exit 1", DESLIGAR="1", RUNPOD_POD_ID="maquina", ESPERA="1")
        self.assertNotEqual(saiu, 0)
        self.assertGreater(time.monotonic() - comeco, 15, "a máquina parou antes de dar para ler o motivo")
        self.assertLess(texto.index("A máquina para em 15 minutos"), texto.index("Parando a máquina"))
        self.assertIn("pod stop maquina", (self.raiz / "runpod").read_text())
        (self.raiz / "runpod").unlink()
        self.rodar("tudo", 'touch "$RAIZ/outro"; exit 1', DESLIGAR="1", RUNPOD_POD_ID="maquina")
        self.assertFalse((self.raiz / "runpod").exists(), "parou a máquina com outro treino rodando nela")

    def test_processo_que_sobrou_nao_segura_a_maquina_ligada(self):
        """O treino acaba e deixa um processo vivo, que herdou a trava. Aqui não há o flock do Linux; o do perl do Git trava do mesmo jeito."""
        if subprocess.run([self.bash, "-c", "perl -MFcntl -e 1"], capture_output=True).returncode:
            self.skipTest("sem perl nesta máquina")
        self.programa("flock", '''#!/usr/bin/env perl
use Fcntl ':flock';
my ($op, $alvo, @cmd) = @ARGV; my $f;
if ($alvo =~ /^\\d+$/) { open($f, ">&=", $alvo) or exit 1; exit(flock($f, $op eq "-u" ? LOCK_UN : LOCK_EX | LOCK_NB) ? 0 : 1); }
open($f, ">>", $alvo) or exit 1;
exit(flock($f, LOCK_EX | LOCK_NB) ? system(@cmd) >> 8 : 1);
''')
        saiu, texto, _ = self.rodar("tudo", '''sleep 280 > /dev/null 2>&1 & echo "$!" > "$RAIZ/sobrou"
gravar final; echo {} > "$pasta/validation/summary.json"''', DESLIGAR="1", RUNPOD_POD_ID="maquina")
        vivo = subprocess.run([self.bash, "-c", "kill " + (self.raiz / "sobrou").read_text().strip()], capture_output=True).returncode == 0
        self.assertEqual((saiu, vivo), (0, True), texto)
        self.assertTrue((self.raiz / "runpod").is_file(), "a máquina ficou ligada, cobrando: " + texto)

    def test_travado_e_derrubado_e_continua(self):
        saiu, texto, chamadas = self.rodar("tudo", '''if [ "$vez" = 1 ]; then gravar latest; travar; fi
gravar final; echo {} > "$pasta/validation/summary.json"''', PARADO="0.2")
        self.assertEqual((saiu, chamadas), (0, ["", "--c"]), texto)
        self.assertIn("Nada foi gravado", texto)
        self.assertTrue((self.raiz / "PRV_DA_modelo.zip").is_file())

    def test_avisa_quando_a_maquina_tem_poucos_processadores(self):
        """Na RunPod a RTX 4090 vem com 6 e a RTX 3090 com 16: a placa mais rápida ficaria parada, e a hora dela corre."""
        for processos, avisa in (("6", True), ("16", False)):
            saiu, texto, _ = self.rodar("conferir", "", PROVA="0", PROCESSOS=processos)
            self.assertEqual(saiu, 0, texto)
            self.assertEqual("processadores: a placa vai passar parte da hora paga esperando" in texto, avisa, texto)

    def test_ensaio_da_a_conta_e_respeita_o_teto(self):
        ensaiar = lambda epoca, teto: self.rodar("ensaio", 'echo "{\\"x\\": {\\"gpu_name\\": \\"Placa\\", \\"fastest_epoch\\": $EPOCA}}" > "$pasta/benchmark_result.json"', PROVA="0",
                                                 PYTHON=Path(sys.executable).as_posix(), PYTHONUTF8="1", PRECO="0.5", DOBRAS="0 1", EPOCA=epoca, TETO=teto)
        saiu, texto, chamadas = ensaiar('"Not enough VRAM!"', "20")
        self.assertNotEqual(saiu, 0)
        self.assertIn("o ensaio caiu", texto)
        saiu, texto, chamadas = ensaiar("36", "10")
        self.assertEqual(len(chamadas), 2, "a falha do primeiro ensaio não pode valer para o segundo")
        self.assertNotEqual(saiu, 0, texto)
        self.assertIn("Passa do teto de US$ 10", texto)
        saiu, texto, chamadas = ensaiar("36", "20")
        self.assertEqual((saiu, len(chamadas)), (0, 2), texto)
        self.assertIn("36 s por época, perto de 11 h por dobra", texto)
        self.assertIn("US$ 11 no que falta (2)", texto)

    def test_o_combinado_vale_na_volta(self):
        self.rodar("tudo", "exit 1", PRECO="0.89", TETO="20", DOBRAS="0 1")
        combinado = (self.raiz / "combinado").read_text()
        for q in ("PRECO:=0.89", "TETO:=20", "DOBRAS:=0 1", "PRESET:=M"):
            self.assertIn(q, combinado)
        ver = subprocess.run([self.bash, "-c", 'eval "$(sed -n "/^RAIZ=/,/^PARADO=/p" nuvem.sh)"; echo "$PRECO $TETO $DOBRAS $PRESET"'], cwd=self.raiz, capture_output=True, text=True,
                             env=dict(os.environ, AQUI=".", TETO="5"))
        self.assertEqual(ver.stdout.strip(), "0.89 5 0 1 M", ver.stderr)

    def test_o_nnunet_de_verdade_entende_cada_comando(self):
        """O de mentira aceita qualquer coisa. Aqui cada comando do roteiro passa pela leitura de argumentos do nnU-Net instalado."""
        try:
            entradas = {x.name: x for x in metadata.distribution("nnunetv2").entry_points}
            import nnunetv2.run.run_training  # noqa: F401
        except (ImportError, metadata.PackageNotFoundError) as erro:
            self.skipTest("sem o nnU-Net nesta máquina: %s" % erro)
        anotar = '(printf "%s" "${0##*/}"; printf "\\t%s" "$@"; echo) >> "$RAIZ/comandos"\n'
        (self.raiz / "nnUNet_preprocessed/Dataset510_PRV_DA/pronto_M").unlink()
        shutil.copytree(self.raiz / "nnUNet_raw/Dataset510_PRV_DA", self.raiz / "nnUNet_raw/Dataset511_PRV_DA_REVISADA")
        (self.raiz / "nnUNet_preprocessed/Dataset511_PRV_DA_REVISADA").mkdir()
        for p in ("nnUNet_raw/Dataset510_PRV_DA", "nnUNet_raw/Dataset511_PRV_DA_REVISADA", "nnUNet_preprocessed/Dataset510_PRV_DA"):
            (self.raiz / p / "splits_final.json").write_text("[]", encoding="ascii")
        for nome in ("plan_and_preprocess", "extract_fingerprint", "preprocess", "move_plans_between_datasets", "predict_from_modelfolder"):
            self.programa("nnUNetv2_" + nome, "#!/usr/bin/env bash\n" + anotar)

        self.programa("nnUNetv2_plan_and_preprocess", "#!/usr/bin/env bash\n" + anotar + '[ "$nnUNet_n_proc_DA" -ge 1 ]\n')
        saiu, texto, _ = self.rodar("tudo", anotar + 'gravar final; echo {} > "$pasta/../plans.json"; echo {} > "$pasta/validation/summary.json"')
        self.assertEqual(saiu, 0, texto)
        comandos = [l.split("\t") for l in (self.raiz / "comandos").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([c[0].removeprefix("nnUNetv2_") for c in comandos], ["plan_and_preprocess", "train", "extract_fingerprint", "move_plans_between_datasets", "preprocess", "train"]
                         + ["predict_from_modelfolder"] * 3, texto)

        class Entendeu(Exception):
            pass
        de_verdade = argparse.ArgumentParser.parse_known_args

        def ler(*a, **k):
            sobra = de_verdade(*a, **k)[1]
            raise AssertionError("o nnU-Net não conhece %s" % sobra) if sobra else Entendeu
        for comando in comandos:
            with self.subTest(" ".join(comando)), unittest.mock.patch.object(argparse.ArgumentParser, "parse_known_args", ler), unittest.mock.patch.object(sys, "argv", comando), \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(Entendeu):
                entradas[comando[0]].load()()


@unittest.skipUnless(TREINO.is_dir(), "a pasta de treino só existe na oficina")
class Treinadores(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path[:0] = [str(TREINO)]
        try:
            import forja_treinadores
        except ImportError as erro:
            raise unittest.SkipTest("sem o nnU-Net nesta máquina: %s" % erro)
        cls.modulo = forja_treinadores

    def test_a_taxa_sobe_devagar_e_desce_ate_o_fim(self):
        import torch
        otimizador = torch.optim.SGD([torch.nn.Parameter(torch.zeros(1))], lr=1e-3)
        curva = self.modulo.SubirEDescer(otimizador, 1e-3, 250, 50)
        taxas = []
        for epoca in range(250):
            curva.step(epoca)
            taxas.append(otimizador.param_groups[0]["lr"])
        self.assertAlmostEqual(taxas[0], 1e-3 / 50)
        self.assertAlmostEqual(max(taxas), 1e-3)
        self.assertEqual(int(np.argmax(taxas)), 49)
        self.assertTrue(all(a < b for a, b in zip(taxas[:49], taxas[1:50])) and all(a > b for a, b in zip(taxas[50:], taxas[51:])))
        self.assertGreater(taxas[-1], 0)

    def test_queda_no_meio_da_gravacao_nao_estraga_o_ponto_antigo(self):
        treinador = object.__new__(self.modulo.nnUNetTrainerForja)

        def gravar(quebra):
            def salvar(eu, arquivo):
                Path(arquivo).write_text("novo")
                if quebra:
                    raise OSError("disco cheio")
            return unittest.mock.patch.object(self.modulo.nnUNetTrainerNoMirroring, "save_checkpoint", salvar)
        with tempfile.TemporaryDirectory() as t:
            ponto = Path(t) / "checkpoint_latest.pth"
            ponto.write_text("antigo")
            with gravar(True), self.assertRaises(OSError):
                treinador.save_checkpoint(str(ponto))
            self.assertEqual(ponto.read_text(), "antigo")
            with gravar(False):
                treinador.save_checkpoint(str(ponto))
            self.assertEqual((ponto.read_text(), len(list(Path(t).iterdir()))), ("novo", 1))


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
