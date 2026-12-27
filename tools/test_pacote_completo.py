"""Todo módulo da casa que o pacote usa vai no pacote."""
from pathlib import Path
import sys
import unittest

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "build"), str(RAIZ / "tools")]
import empacotar_instalador as pacote
import forge_fonte


def da_oficina():
    app = RAIZ / "app"
    fontes = {"programa/app/" + p.relative_to(app).as_posix(): p.read_bytes()
              for p in app.rglob("*.py") if pacote.entra(p.relative_to(app))}
    fontes.update({"programa/app/forge/" + rel: p.read_bytes() for rel, p in forge_fonte.itens(RAIZ) if rel.endswith(".py")})
    return fontes


class PacoteCompleto(unittest.TestCase):
    def test_cada_forma_de_uso_e_vista(self):
        for uso in (b"import radai_x", b"import os, radai_x as y", b"from radai_x import a", b"def f():\n    from radai_x import a",
                    b"import radai_x.parte", b"p = pasta.with_name('radai_x.py')"):
            with self.subTest(uso):
                self.assertEqual(pacote.modulos_que_faltam({"programa/app/a.py": uso}), ["radai_x.py (usado por programa/app/a.py)"])
                self.assertEqual(pacote.modulos_que_faltam({"programa/app/a.py": uso, "programa/app/radai_x.py": b""}), [])
        self.assertEqual(pacote.modulos_que_faltam({"programa/app/a.py": b"import numpy\nx = 'radai_texto'"}), [])

    def test_a_oficina_de_hoje_esta_completa_e_a_falta_de_um_modulo_novo_aparece(self):
        fontes = da_oficina()
        self.assertGreater(len(fontes), 200)
        self.assertEqual(pacote.modulos_que_faltam(fontes), [])
        novos = ("app/radai_lung_vasos.py", "app/radai_lung_medidas.py", "app/radai_quiasma.py", "app/forge/forge_bancada.py")
        faltam = pacote.modulos_que_faltam({n: c for n, c in fontes.items() if n not in {"programa/" + x for x in novos}})
        self.assertEqual({f.split(" ")[0] for f in faltam}, {x.rsplit("/", 1)[-1] for x in novos})


if __name__ == "__main__":
    unittest.main(verbosity=2)
