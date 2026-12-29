"""Toda chamada de um módulo do app a outro encontra a função e respeita os argumentos dela.

Tirar um parâmetro ou uma função e esquecer quem a chama só aparece na tela, muitas vezes engolido por um `except`.
"""
import ast
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
APP = RAIZ / "app"
FUNCAO = (ast.FunctionDef, ast.AsyncFunctionDef)


def ligados(no):
    """Nomes que a função cria por conta própria: não são o módulo nem a função do arquivo."""
    a = no.args
    nomes = {x.arg for x in a.args + a.kwonlyargs + a.posonlyargs} | {x.arg for x in (a.vararg, a.kwarg) if x}
    corpo = no.body if isinstance(no.body, list) else [no.body]
    fila, globais = list(corpo), set()
    while fila:
        n = fila.pop()
        if isinstance(n, FUNCAO + (ast.ClassDef,)):
            nomes.add(n.name)
            continue
        if isinstance(n, ast.Lambda):
            continue
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            nomes.add(n.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            nomes.add(n.name)
        elif isinstance(n, ast.Global):
            globais.update(n.names)
        fila.extend(ast.iter_child_nodes(n))
    return nomes - globais


def importados(corpo, modulos):
    """Apelidos de módulo e nomes trazidos por `import`, só deste escopo."""
    mod, nome, fila = {}, {}, list(corpo)
    while fila:
        n = fila.pop()
        if isinstance(n, FUNCAO + (ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(n, ast.Import):
            mod.update({a.asname or a.name: a.name for a in n.names if a.name in modulos})
        elif isinstance(n, ast.ImportFrom) and not n.level:
            for a in n.names:
                if n.module in modulos:
                    nome[a.asname or a.name] = (n.module, a.name)
        fila.extend(ast.iter_child_nodes(n))
    return mod, nome


def erros(modulos):
    """`modulos`: {nome: árvore}. Devolve as chamadas que não encontram a função ou que ela não aceita."""
    funcoes, vistos, dinamicos, escritos = {}, {}, set(), set()
    for m, t in modulos.items():
        contagem = {}
        for n in t.body:
            if isinstance(n, FUNCAO):
                contagem[n.name] = contagem.get(n.name, 0) + 1
                funcoes[m, n.name] = n
        for n in ast.walk(t):
            if isinstance(n, FUNCAO + (ast.ClassDef,)):
                vistos.setdefault(m, set()).add(n.name)
            elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                vistos.setdefault(m, set()).add(n.id)
                funcoes.pop((m, n.id), None) if n.col_offset == 0 else None
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                vistos.setdefault(m, set()).update(a.asname or a.name.split(".")[0] for a in n.names)
                if any(a.name == "*" for a in n.names):
                    dinamicos.add(m)
            elif isinstance(n, ast.Global):
                vistos.setdefault(m, set()).update(n.names)
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("globals", "setattr"):
                dinamicos.add(m)
            elif isinstance(n, ast.FunctionDef) and n.name == "__getattr__":
                dinamicos.add(m)
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                escritos.add(n.value)
        for nome, vezes in contagem.items():
            if vezes > 1:
                funcoes.pop((m, nome), None)
    fora = []

    def conferir(m, n, alvo):
        d = funcoes.get(alvo)
        if d is None:

            if alvo[1] not in vistos.get(alvo[0], ()) and (alvo[0] not in dinamicos or alvo[1] not in escritos):
                fora.append(f"{m}.py:{n.lineno} chama {alvo[0]}.{alvo[1]}, que não existe")
            return
        if d.decorator_list:
            return
        a, estrela = d.args, any(isinstance(x, ast.Starred) for x in n.args)
        posicoes = [x.arg for x in a.posonlyargs + a.args]
        nomeados = {k.arg for k in n.keywords}
        for k in sorted(k for k in nomeados if k and not a.kwarg and k not in posicoes and k not in {x.arg for x in a.kwonlyargs}):
            fora.append(f"{m}.py:{n.lineno} passa {k}= a {alvo[0]}.{alvo[1]}, que não aceita")
        if not a.vararg and not estrela and len(n.args) > len(posicoes):
            fora.append(f"{m}.py:{n.lineno} passa {len(n.args)} argumentos a {alvo[0]}.{alvo[1]}, que aceita {len(posicoes)}")
        if None not in nomeados and not estrela:
            obrigatorios = posicoes[:len(posicoes) - len(a.defaults)][len(n.args):] + [x.arg for x, v in zip(a.kwonlyargs, a.kw_defaults) if v is None]
            faltam = [x for x in obrigatorios if x not in nomeados]
            if faltam:
                fora.append(f"{m}.py:{n.lineno} chama {alvo[0]}.{alvo[1]} sem {', '.join(faltam)}")

    def andar(m, no, mod, nome, do_arquivo):
        """Desce por um escopo: função e lambda abrem outro, com os nomes que criam escondendo os de fora."""
        for n in ast.iter_child_nodes(no):
            if isinstance(n, FUNCAO + (ast.Lambda,)):
                for x in getattr(n, "decorator_list", []) + n.args.defaults + [v for v in n.args.kw_defaults if v]:
                    andar(m, ast.Expr(x), mod, nome, do_arquivo)
                corpo = n.body if isinstance(n.body, list) else [n.body]
                seus = ligados(n)
                mod2, nome2 = importados(corpo, modulos)
                andar(m, ast.Module(corpo, []), {**{k: v for k, v in mod.items() if k not in seus}, **mod2},
                      {**{k: v for k, v in nome.items() if k not in seus}, **nome2}, do_arquivo - seus - set(nome2) - set(mod2))
                continue
            if isinstance(n, ast.Call):
                f = n.func
                if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in mod:
                    conferir(m, n, (mod[f.value.id], f.attr))
                elif isinstance(f, ast.Name) and f.id in nome:
                    conferir(m, n, nome[f.id])
                elif isinstance(f, ast.Name) and f.id in do_arquivo:
                    conferir(m, n, (m, f.id))
            andar(m, n, mod, nome, do_arquivo)

    for m, t in modulos.items():
        mod, nome = importados(t.body, modulos)
        andar(m, t, mod, nome, {n.name for n in t.body if isinstance(n, FUNCAO)} - set(nome))
    return sorted(set(fora))


class ChamadasInternas(unittest.TestCase):
    def test_o_app_inteiro(self):
        modulos = {a.stem: ast.parse(a.read_text("utf-8-sig")) for a in sorted(APP.glob("*.py"))}
        self.assertGreater(len(modulos), 150)
        self.assertEqual(erros(modulos), [])

    def test_o_teste_sabe_reprovar(self):
        def m(**fontes):
            return erros({k: ast.parse(v) for k, v in fontes.items()})
        b = "def ler(pasta, uid=None, *, parar=None): pass\n"
        self.assertEqual(m(a="import b\ndef f(): return b.ler('x', parar=1)", b=b), [])
        self.assertEqual(m(a="import b\ndef f(): return b.ler('x', teto=1)", b=b), ["a.py:2 passa teto= a b.ler, que não aceita"])
        self.assertEqual(m(a="import b\ndef f(): return b.ler(1, 2, 3)", b=b), ["a.py:2 passa 3 argumentos a b.ler, que aceita 2"])
        self.assertEqual(m(a="def f():\n from b import ler\n return ler()", b=b), ["a.py:3 chama b.ler sem pasta"])
        self.assertEqual(m(a="import b\ndef f(): return b.sumiu()", b=b), ["a.py:2 chama b.sumiu, que não existe"])

        c = "def g():\n globals()['nasce'] = 1\n"
        self.assertEqual(m(a="import b\ndef f(): return b.nasce(), b.sumiu()", b=c), ["a.py:2 chama b.sumiu, que não existe"])

        self.assertEqual(m(a="import b\ndef f(b): return b.sumiu()\ndef g(k): return b.ler(**k)", b=b), [])


if __name__ == "__main__":
    unittest.main()
