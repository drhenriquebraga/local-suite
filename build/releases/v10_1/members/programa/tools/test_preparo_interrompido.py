"""Queda no meio do preparo: o Python portátil e a conversão de pesos retomam em vez de ficar valendo pela metade."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "build"), str(RAIZ / "tools")]
import _cleanup
BASE = Path(_cleanup.temporaria("radai_preparo_interrompido_"))
os.environ["RADAI_CALIB_DIR"] = str(BASE / "calib")
import configurar_ambiente as preparo
import radai_cubero_preparo as cubero
import radai_models as modelos
import radai_snc_rm as snc

MEMBROS = {"python.exe": b"exe", "python310.dll": b"dll", "python310._pth": b"python310.zip\n.\n#import site\n"}


class Queda(BaseException):
    pass


class PythonPortatil(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp(dir=BASE))
        self.zip = self.pasta / "embed.zip"
        with zipfile.ZipFile(self.zip, "w") as z:
            for nome, dado in MEMBROS.items():
                z.writestr(nome, dado)
        for nome, valor in (("baixar", lambda *a, **k: self.zip), ("log", lambda *a: None), ("titulo", lambda *a: None)):
            p = patch.object(preparo, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        self.ctx = {"bundle": self.pasta / "estacao", "cache": self.pasta}
        self.py = self.ctx["bundle"] / "python"

    def conferir(self):
        self.assertEqual({p.name for p in self.py.iterdir()}, set(MEMBROS) | {"Lib"})
        self.assertEqual((self.py / "python.exe").read_bytes(), b"exe")
        pth = (self.py / "python310._pth").read_text(encoding="utf-8").splitlines()
        self.assertEqual((pth.count("import site"), pth.count("Lib\\site-packages")), (1, 1))

    def test_instala_e_repete_sem_mexer(self):
        for _ in range(2):
            preparo.etapa_runtime(self.ctx)
            self.conferir()

    def test_queda_em_qualquer_ponto_da_extracao_e_retomada(self):
        original = zipfile.ZipFile._extract_member
        for ate in range(len(MEMBROS) - 1):
            with self.subTest(membros_antes_da_queda=ate):
                self.ctx["bundle"] = self.pasta / ("estacao%d" % ate)
                self.py = self.ctx["bundle"] / "python"
                feitos = []

                def cair(z, membro, destino, senha):
                    if len(feitos) == ate:
                        raise Queda
                    feitos.append(membro)
                    return original(z, membro, destino, senha)
                with patch.object(zipfile.ZipFile, "_extract_member", cair), self.assertRaises(Queda):
                    preparo.etapa_runtime(self.ctx)
                preparo.etapa_runtime(self.ctx)
                self.conferir()

    def test_queda_ao_gravar_o_pth_e_retomada(self):
        with patch.object(Path, "write_text", side_effect=Queda), self.assertRaises(Queda):
            preparo.etapa_runtime(self.ctx)
        preparo.etapa_runtime(self.ctx)
        self.conferir()


class PesosEmZip(unittest.TestCase):
    def test_extracao_interrompida_nao_conta_como_instalada(self):
        """A marca só nasce depois de tudo extraído, e o ZIP continua na pasta para a próxima passada."""
        m = {"nome": "x", "motor": "x", "licenca": "x", "uso_permitido": "x", "extrair": "pesos.zip", "arquivos": [("pesos.zip", 0)]}
        raiz = Path(tempfile.mkdtemp(dir=BASE))
        with patch.dict(modelos.MODELOS, {"faz_de_conta": m}), patch.dict(os.environ, {"RADAI_MODELOS_DIR": str(raiz)}):
            destino = modelos.pasta_do_modelo("faz_de_conta", criar=True)
            with zipfile.ZipFile(destino / "pesos.zip", "w") as z:
                z.writestr("D/plans.json", "{}")
                z.writestr("D/checkpoint.pth", b"p" * 5000)
            original = zipfile.ZipFile._extract_member

            def cair(z, membro, alvo, senha):
                if str(getattr(membro, "filename", membro)).endswith(".pth"):
                    (destino / "D").mkdir(exist_ok=True)
                    (destino / "D/checkpoint.pth").write_bytes(b"p" * 100)
                    raise Queda
                return original(z, membro, alvo, senha)
            with patch.object(zipfile.ZipFile, "_extract_member", cair), self.assertRaises(Queda):
                modelos._extrair_se_preciso("faz_de_conta", m, destino)
            self.assertTrue((destino / "pesos.zip").is_file())
            self.assertFalse(any(destino.glob("pesos_extraidos*")))
            modelos._extrair_se_preciso("faz_de_conta", m, destino)
            self.assertEqual((destino / "D/checkpoint.pth").stat().st_size, 5000)
            self.assertTrue(modelos.estado_do_modelo("faz_de_conta")["instalado"])


class ConversaoDoCubero(unittest.TestCase):
    def test_conversor_travado_vira_erro_e_nao_deixa_peso(self):
        destino = Path(tempfile.mkdtemp(dir=BASE))
        with zipfile.ZipFile(destino / "models.zip", "w") as z:
            for nome in ("plans.pkl", "fold_0/model_final_checkpoint.model"):
                z.writestr(cubero.ORIGEM + nome, b"x")
        tetos = []

        def travar(comando, check, timeout):
            tetos.append(timeout)
            raise subprocess.TimeoutExpired(comando, timeout)
        with patch.object(cubero.subprocess, "run", travar), self.assertRaises(subprocess.TimeoutExpired):
            cubero.converter(destino / "models.zip", destino)
        self.assertEqual(tetos, [cubero.TETO_S])
        self.assertEqual([p.name for p in destino.iterdir()], ["models.zip"])


class AnatomiaTravada(unittest.TestCase):
    def test_motor_travado_vira_erro_conhecido_e_o_teto_de_dentro_vence_primeiro(self):
        raiz = Path(tempfile.mkdtemp(dir=BASE))
        (raiz / "python").mkdir()
        (raiz / "python/python.exe").touch()
        tetos = []

        def travar(comando, **k):
            tetos.append(k["timeout"])
            raise subprocess.TimeoutExpired(comando, k["timeout"])
        with patch.object(snc, "disponivel", return_value=True), patch.object(snc, "sequencia_t1", return_value=True), \
                patch.object(snc.subprocess, "run", travar), self.assertRaisesRegex(RuntimeError, "^O processo da anatomia SNC foi interrompido.$"):
            snc.segmentar(raiz, "1.2", raiz_suite=raiz, pasta_trabalho=raiz / "trabalho")
        self.assertGreater(tetos[0], snc.TETO_DO_MOTOR_S)
        self.assertEqual(list((raiz / "trabalho").iterdir()), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
