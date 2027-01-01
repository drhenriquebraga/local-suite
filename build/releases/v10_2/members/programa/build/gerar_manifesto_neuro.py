"""Refaz o inventário do código do NEURO RT e o acrescenta à lista de confiança da suíte.

Uso: python build/gerar_manifesto_neuro.py             grava release-manifest.json e a lista de confiança
     python build/gerar_manifesto_neuro.py --conferir  só confere, e termina com erro quando algo está velho

Rode depois da última mudança em modulos/NEURO_RT/code e antes de build/gerar_plugin_seeds.py.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / 'modulos/NEURO_RT'
CONFIANCA = ROOT / 'app/radai_neuro_install.py'
# GUARDA: a lista do que entra é fechada. Arquivo de outro tipo dentro da pasta para a geração em vez de ir para a estação.
SOLTOS = {'module.json', 'LICENSE', 'NOTICE', 'models.lock.json', 'requirements.txt'}
PASTAS = {'neuro_rt': {'.py'}, 'integration': {'.py'}, 'app': {'.py'}, 'web': {'.html', '.js', '.css', '.svg', '.json'},
          'licenses': {'.txt', '.md', '.html'}, 'catalog': {'.json'}, 'installer': {'.cmd', '.ps1'}}


def _json(dados):
    return (json.dumps(dados, ensure_ascii=True, separators=(',', ':'), sort_keys=True) + '\n').encode()


def arquivos(codigo):
    registros = []
    for caminho in sorted(p for p in codigo.rglob('*') if p.is_file() and '__pycache__' not in p.parts):
        nome = caminho.relative_to(codigo)
        if not (nome.as_posix() in SOLTOS or len(nome.parts) > 1 and caminho.suffix.lower() in PASTAS.get(nome.parts[0], ())):
            raise ValueError('Arquivo fora do que o plugin entrega: ' + nome.as_posix())
        if caminho.is_symlink():
            raise ValueError('Atalho não entra no plugin: ' + nome.as_posix())
        conteudo = caminho.read_bytes()
        registros.append({'path': 'code/' + nome.as_posix(), 'size': len(conteudo), 'sha256': hashlib.sha256(conteudo).hexdigest()})
    return sorted(registros, key=lambda r: r['path'])


def manifesto(plugin=PLUGIN):
    antes = json.loads((plugin / 'release-manifest.json').read_text(encoding='utf-8'))
    codigo = plugin / 'code'
    versao = json.loads((codigo / 'module.json').read_text(encoding='utf-8'))['version']
    declarada = re.search(r"^__version__ = '([^']+)'", (codigo / 'neuro_rt/__init__.py').read_text(encoding='utf-8'), re.M)
    if not declarada or declarada.group(1) != versao:
        raise ValueError('A versão de module.json e a de neuro_rt/__init__.py são diferentes.')
    return dict(antes, version=versao, files=arquivos(codigo))


def inventario(dados):
    registros = [{k: r[k] for k in ('path', 'size', 'sha256')} for r in dados['files'] if r['path'].startswith('code/')]
    return hashlib.sha256(_json(sorted(registros, key=lambda r: r['path']))).hexdigest()


def confiar(fonte, sha):
    """O texto do instalador com `sha` na lista. Os que já estavam continuam: há estação com cada um deles."""
    achado = re.search(rb'^TRUSTED_CODE_INVENTORIES = frozenset\((\[[^\]]*\])\)', fonte, re.M)
    if not achado:
        raise ValueError('Lista de confiança do NEURO RT não encontrada.')
    lista = ast.literal_eval(achado.group(1).decode())
    if sha in lista:
        return fonte
    return fonte[:achado.start(1)] + repr([sha] + lista).encode() + fonte[achado.end(1):]


def main(argumentos=None):
    opcoes = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    opcoes.add_argument('--conferir', action='store_true')
    opcoes = opcoes.parse_args(argumentos)
    dados = manifesto()
    sha, destino = inventario(dados), PLUGIN / 'release-manifest.json'
    novo, fonte = _json(dados), CONFIANCA.read_bytes()
    confiavel = confiar(fonte, sha)
    velho = [str(p.relative_to(ROOT)) for p, a, b in ((destino, destino.read_bytes(), novo), (CONFIANCA, fonte, confiavel)) if a != b]
    if not opcoes.conferir:
        destino.write_bytes(novo)
        CONFIANCA.write_bytes(confiavel)
    print('NEURO RT %s, %d arquivos, inventário %s' % (dados['version'], len(dados['files']), sha))
    print(('Velho: ' if opcoes.conferir else 'Atualizado: ') + (', '.join(velho) or 'nada'))
    return 1 if opcoes.conferir and velho else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
