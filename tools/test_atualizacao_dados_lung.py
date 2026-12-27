"""O que o plugin LUNG RT deixou numa estação sobrevive à atualização e à reinstalação; só dados sintéticos."""
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cleanup
import test_installer as I

RAIZ = Path(I.RAIZ)
APP_ANTIGO = ("radai_lung_plugin.py", "radai_lung_install.py", "data/licencas_lung/HAI-DEF-Terms.html",
              "data/licencas_lung/HAI-DEF-Prohibited-Use-Policy.html", "tools/test_lung_install.py")


def plantar(inst):
    plugin = inst / "Plugins/LUNG RT"
    arquivos = {
        "module.json": b'{"id":"lung-rt","version":"1.1.4"}',
        "installation.json": b'{"schema":"lung-rt/installation/1","reports_installed":true}',
        "app/lung_rt/__pycache__/fila.cpython-310.pyc": b"antigo",
        "app/lung_rt/__init__.py": b"VERSAO = 'antiga'\n",
        "resources/" + "a" * 64 + "/modelo.onnx": bytes(range(256)) * 40,
        "data/imagens/SINTETICO-01.png": b"\x89PNG sintetico",
        "data/exportacoes/acompanhamento.csv": "caso;diametro_mm\r\nSINTÉTICO-01;7,2\r\n".encode("utf-8-sig"),
    }
    for nome, dado in arquivos.items():
        f = plugin / nome
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(dado)
    banco = sqlite3.connect(plugin / "data/rastreio.sqlite")
    with banco:
        banco.execute("create table casos (id text, diametro real)")
        banco.execute("insert into casos values ('SINTETICO-01', 7.2)")
    banco.close()
    for nome in APP_ANTIGO:
        f = inst / nome
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("versao anterior\n", encoding="utf-8")
    return plugin


def retrato(pasta):
    return {f.relative_to(pasta).as_posix(): (f.stat().st_size, f.stat().st_mtime_ns, hashlib.sha256(f.read_bytes()).hexdigest())
            for f in pasta.rglob("*") if f.is_file()}


class DadosDoPulmao(unittest.TestCase):
    def pasta(self, nome):
        return Path(_cleanup.temporaria("radai_inst_%s_" % nome))

    def conferir(self, inst, plugin, antes, saida):
        self.assertEqual(retrato(plugin), antes, saida[-600:])
        self.assertEqual([n for n in APP_ANTIGO if (inst / n).exists()], [])

    def test_a_atualizacao_guarda_os_dados_e_tira_so_o_codigo_do_app(self):
        for perfil in ("full", "lung-rt"):
            with self.subTest(perfil=perfil):
                base = self.pasta("dados")
                pacote = I.montar_pacote_leve(str(base), "10.1")
                (Path(pacote) / "packager/TERMOS_SUITE.ps1").write_text(
                    "function Solicitar-TermosSuite { return 'fixture' }\n", encoding="ascii")
                inst = Path(I.montar_instalacao_leve(str(base), "10.0", pacote, I._porta_livre())[1])

                (Path(pacote) / "build/requisitos.py").write_text("def comparar_estacao(p, i):\n    return True, []\n", encoding="ascii")
                (Path(pacote) / "build/galeria_publica.py").write_text("raise SystemExit(0)\n", encoding="ascii")
                carimbo = json.dumps({"schema": "local-suite/profile/1", "profile": perfil})
                (inst / "suite-profile.json").write_text(carimbo, encoding="utf-8")
                plugin = plantar(inst)
                antes = retrato(plugin)
                rc, saida = I._rodar_atualizar(pacote, ["-Destino", str(inst), "-Python", sys.executable, "-SemPerguntar"],
                                               {"LOCALAPPDATA": str(base / "ad"), "RADAI_ATALHOS_NA_RAIZ": "1"})
                self.assertEqual(rc, 0, saida[-1500:])
                self.assertIn("versao 10.1", (inst / "engine.py").read_text(encoding="utf-8"))
                self.assertEqual((inst / "suite-profile.json").read_text(encoding="utf-8"), carimbo)
                self.conferir(inst, plugin, antes, saida)

    def test_a_reinstalacao_pelo_pacote_guarda_os_dados(self):
        base = self.pasta("rz")
        carga, inst = base / "carga", base / "LOCAL_SUITE"
        for nome in ("engine.py", "Plugins/LUNG RT/data/rastreio.sqlite", "Plugins/LUNG RT/data/novo.csv"):
            f = carga / nome
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("do pacote\n", encoding="utf-8")
        plugin = plantar(inst)
        antes = retrato(plugin)

        texto = (RAIZ / "installer/INSTALL.ps1").read_text(encoding="utf-8-sig")
        copia = texto[texto.index("function ArgumentosCopiaDoPacote"):texto.index("$argsDaCopia = @(")]
        limpeza = texto[texto.index("$raizCachesBase ="):texto.index('Passo "Checking the installation"')]
        roteiro = base / "instalar.ps1"
        roteiro.write_text("""$ErrorActionPreference='Stop'
function Diga([string]$t) { $t }
function Anote([string]$t) { }
$DESTINO='%s'
%s
& robocopy.exe @(ArgumentosCopiaDoPacote '%s' $DESTINO) | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy $LASTEXITCODE" }
%s
exit 0
""" % (inst, copia, carga, limpeza), encoding="utf-8-sig")
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(roteiro)],
                           capture_output=True, text=True, errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((inst / "engine.py").read_text(encoding="utf-8"), "do pacote\n")
        self.conferir(inst, plugin, antes, r.stdout)

    def test_nenhuma_lista_de_limpeza_alcanca_os_plugins(self):
        for rel in ("packager/UPDATE.ps1", "installer/INSTALL.ps1"):
            texto = (RAIZ / rel).read_text(encoding="utf-8-sig")
            for lista in ("ORFAOS", "PASTAS_ORFAS"):
                itens = re.findall(r'"([^"]+)"', re.search(r"\$%s\s*=\s*@\((.*?)\)" % lista, texto, re.S).group(1))
                self.assertTrue(itens)
                self.assertEqual([i for i in itens if i.lower().startswith("plugins")], [], rel)


if __name__ == "__main__":
    unittest.main()
