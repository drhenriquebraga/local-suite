"""Verifica a abertura manual do bundle com um lançador descartável no Windows."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
RAIZ = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "nt", "usa o console do Windows")
class AberturaManual(unittest.TestCase):
    def test_apenas_termino_manual_abre_a_suite(self):
        instalador = (RAIZ / "installer/INSTALL.ps1").read_text(encoding="utf-8-sig")
        lote = (RAIZ / "installer/INSTALL.cmd").read_text(encoding="ascii")
        self.assertIn('-File "%PS1%" -AbrirAoFinal', lote)
        parametro, _, _ = instalador.partition("\n")
        self.assertIn("[switch]$AbrirAoFinal", parametro)
        self.assertEqual(instalador.count('Anote "OK"'), 1)
        conclusao = instalador.split('Anote "OK"', 1)[1]

        with tempfile.TemporaryDirectory(prefix="suite manual ") as tmp:
            estacao = Path(tmp)
            teste = estacao / "concluir.ps1"
            marcador = estacao / "aberturas.txt"
            lancador = estacao / "RADIOTERAPIA_AI_LOCAL_SUITE.cmd"
            lancador.write_bytes(b'@echo off\r\n>>"%~dp0aberturas.txt" echo %CD%\r\n')
            teste.write_text(parametro + """
$ErrorActionPreference = 'Stop'
$DESTINO = $PSScriptRoot
$NO_LUGAR = $env:RADAI_INSTALAR_NO_LUGAR
function Diga($msg) { throw $msg }
""" + conclusao, encoding="utf-8-sig")
            base = {k: v for k, v in os.environ.items() if not k.startswith("RADAI_")}
            comando = ["powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy",
                       "Bypass", "-File", str(teste)]
            janela = subprocess.STARTUPINFO()
            janela.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            janela.wShowWindow = 0
            cenarios = [
                ("interno", [], {}, False),
                ("diagnostico", ["-AbrirAoFinal"], {"RADAI_PREPARADOR_AUTOTESTE": "1"}, False),
                ("instalar no lugar", ["-AbrirAoFinal"], {"RADAI_INSTALAR_NO_LUGAR": tmp}, False),
                ("automacao", ["-AbrirAoFinal"], {"RADAI_DESTINO_AUTO": "1"}, False),
                ("saida redirecionada", ["-AbrirAoFinal"], {}, True),
                ("manual", ["-AbrirAoFinal"], {}, False),
            ]
            for nome, argumentos, ambiente, redirecionar in cenarios:
                with self.subTest(nome=nome):
                    retorno = subprocess.run(
                        [*comando, *argumentos], env={**base, **ambiente},
                        cwd=RAIZ, creationflags=subprocess.CREATE_NEW_CONSOLE,
                        startupinfo=janela, stdout=subprocess.PIPE if redirecionar else None,
                        timeout=25,
                    )
                    self.assertEqual(retorno.returncode, 0)
                    if nome != "manual":
                        self.assertFalse(marcador.exists())
            inicio = time.monotonic()
            while not marcador.exists() and time.monotonic() - inicio < 5:
                time.sleep(0.05)
            self.assertTrue(marcador.is_file(), "o lançador da estação não abriu")
            chamadas = marcador.read_text(encoding="oem").splitlines()
            self.assertEqual([os.path.normcase(p) for p in chamadas], [os.path.normcase(tmp)])


if __name__ == "__main__":
    unittest.main()
