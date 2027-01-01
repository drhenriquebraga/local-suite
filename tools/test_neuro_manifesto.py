"""Gerador do inventário do NEURO RT: o que está gravado é o do código, e a lista de confiança só cresce."""
import ast
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / 'build'), str(RAIZ / 'modulos/NEURO_RT/code')]
import gerar_manifesto_neuro as gerador


def lista(fonte):
    return ast.literal_eval(re.search(rb'^TRUSTED_CODE_INVENTORIES = frozenset\((\[[^\]]*\])\)', fonte, re.M).group(1).decode())


class Manifesto(unittest.TestCase):
    def test_o_que_esta_gravado_e_o_do_codigo(self):
        self.assertEqual(gerador.main(['--conferir']), 0, 'rode build/gerar_manifesto_neuro.py e build/gerar_plugin_seeds.py')

    def test_o_inventario_e_o_que_o_plugin_confere(self):
        from neuro_rt.external_install import code_inventory_sha256
        dados = gerador.manifesto()
        self.assertEqual(gerador.inventario(dados), code_inventory_sha256(dados))
        self.assertIn(gerador.inventario(dados), lista(gerador.CONFIANCA.read_bytes()))

    def test_a_confianca_nao_perde_os_antigos_nem_o_fim_de_linha(self):
        fonte = gerador.CONFIANCA.read_bytes()
        nova = gerador.confiar(fonte, 'f' * 64)
        self.assertEqual(lista(nova), ['f' * 64] + lista(fonte))
        self.assertEqual(gerador.confiar(nova, 'f' * 64), nova)
        self.assertEqual(nova.replace(b"'" + b'f' * 64 + b"', ", b''), fonte)

    def test_versao_dividida_e_arquivo_estranho_param_a_geracao(self):
        with tempfile.TemporaryDirectory(prefix='radai_neuro_manifesto_') as pasta:
            plugin = Path(pasta) / 'NEURO_RT'
            (plugin / 'code/neuro_rt').mkdir(parents=True)
            shutil.copyfile(gerador.PLUGIN / 'release-manifest.json', plugin / 'release-manifest.json')
            (plugin / 'code/module.json').write_text(json.dumps({'version': '9.9.9'}))
            versao = plugin / 'code/neuro_rt/__init__.py'
            versao.write_text("__version__ = '9.9.8'\n")
            with self.assertRaisesRegex(ValueError, 'são diferentes'):
                gerador.manifesto(plugin)
            versao.write_text("__version__ = '9.9.9'\n")
            self.assertEqual([r['path'] for r in gerador.manifesto(plugin)['files']], ['code/module.json', 'code/neuro_rt/__init__.py'])
            (plugin / 'code/neuro_rt/exame.dcm').write_bytes(b'x')
            with self.assertRaisesRegex(ValueError, 'exame.dcm'):
                gerador.manifesto(plugin)


if __name__ == '__main__':
    unittest.main()
