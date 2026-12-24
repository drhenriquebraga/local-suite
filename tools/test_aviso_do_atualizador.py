"""O motivo de uma atualização que não aconteceu chega ao registro do instalador."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _componentes

SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@unittest.skipUnless(sys.platform == "win32", "o atualizador é do Windows")
class AvisoDoAtualizador(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="radai_aviso_")
        self.addCleanup(tmp.cleanup)
        self.pacote = Path(tmp.name) / "programa"
        (self.pacote / "app").mkdir(parents=True)
        (self.pacote / "packager").mkdir()
        shutil.copyfile(_componentes.fonte("packager/UPDATE.ps1"), self.pacote / "packager/UPDATE.ps1")

    def rodar(self, *extras):
        r = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(self.pacote / "packager/UPDATE.ps1"), "-Destino", str(self.pacote), "-SemPerguntar", *extras],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=SEM_JANELA, timeout=60)
        return r.returncode, (r.stdout + r.stderr).decode("cp850", "replace")

    def test_o_motivo_aparece_quando_o_instalador_chama(self):
        codigo, saida = self.rodar("-PeloPreparo")
        self.assertEqual(codigo, 1)
        self.assertIn("THE UPDATE DID NOT HAPPEN", saida)
        self.assertIn("Missing: tools", saida)

    def test_a_falha_com_reabrir_nao_espera_tecla_em_janela_oculta(self):
        codigo, saida = self.rodar("-PeloPreparo", "-Reabrir")
        self.assertEqual(codigo, 1)
        self.assertIn("Missing: tools", saida)
        self.assertNotIn("Enter", saida)

    def test_o_instalador_se_identifica_ao_atualizador(self):
        texto = Path(_componentes.fonte("packager/prepare.ps1")).read_text(encoding="utf-8-sig")
        corpo = texto.split("function RodarAtualizador {")[1].split("\nfunction ")[0]
        self.assertIn("-PeloPreparo", corpo)

    def test_a_recusa_pela_porta_diz_quem_esta_nela(self):
        texto = Path(_componentes.fonte("packager/UPDATE.ps1")).read_text(encoding="utf-8-sig")
        self.assertIn("function QuemAtende($p)", texto)
        self.assertEqual(texto.count('until a restart." + $quem)'), 2)


if __name__ == "__main__":
    unittest.main()
