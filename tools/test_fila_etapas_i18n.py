"""Etapas do cartão da fila: toda etapa que o lote grava sai traduzida na tela.

Lê as chamadas de `_passo` do `radai_batch.py`, roda no Node o tradutor real do cartão
(`radaiFilaEtapa`, do JS de `radai_todo.py`) com a tabela de frases em inglês e acusa
qualquer etapa nova sem linha na tabela.
"""
from pathlib import Path
import ast
import json
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'app')]
sys.stdout.reconfigure(encoding="utf-8")
import radai_phrases
import radai_todo


SEM_TRADUCAO = ('RadAI_STUDY', 'RadAI_FULL', 'NEURO RT', 'SynthSeg')
PREFIXOS_SEM_TRADUCAO = ('MOOSE (',)


def _amostra(no, constantes={}):
    """Texto que a chamada grava, com 'total_v3' no lugar de cada valor variável."""
    if isinstance(no, ast.Constant) and isinstance(no.value, str):
        return [no.value]
    if isinstance(no, ast.BinOp) and isinstance(no.op, ast.Mod):
        return [s % 'total_v3' for s in _amostra(no.left)]
    if isinstance(no, ast.BinOp) and isinstance(no.op, ast.Add):
        return [a + b for a in _amostra(no.left) for b in _amostra(no.right)]
    if isinstance(no, ast.IfExp):
        return _amostra(no.body) + _amostra(no.orelse)
    if isinstance(no, ast.Name) and no.id in constantes:
        return [constantes[no.id]]
    return ['total_v3']


def etapas_do_lote():
    arvore = ast.parse((ROOT / 'app' / 'radai_batch.py').read_text(encoding='utf-8'))
    constantes = {n.targets[0].id: n.value.value for n in arvore.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                  and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)}
    fora = []
    for no in ast.walk(arvore):
        if (isinstance(no, ast.Call) and isinstance(no.func, ast.Name) and no.func.id == '_passo'
                and no.args):
            fora.extend(_amostra(no.args[0], constantes))
    return sorted(set(fora))


def tradutor_do_cartao():
    js = radai_todo._resto()
    inicio = js.index('function radaiFilaFrase(pt){')
    fim = js.index('window.radaiFilaEtapa = radaiFilaEtapa;')
    return js[inicio:fim]


def traduzir(etapas, idioma=1):
    tabela = {linha[0]: linha[idioma] for linha in radai_phrases.TABELA}
    programa = (
        'var TABELA = %s, PEDIDAS = [];\n'
        'var window = {radaiFrase: function(pt){ PEDIDAS.push(pt); return TABELA[pt] || pt }};\n'
        '%s\n'
        'var fora = %s.map(function(e){ PEDIDAS = []; return {etapa: e, tela: radaiFilaEtapa(e), pedidas: PEDIDAS} });\n'
        'process.stdout.write(JSON.stringify(fora));\n'
    ) % (json.dumps(tabela, ensure_ascii=False), tradutor_do_cartao(), json.dumps(etapas, ensure_ascii=False))
    r = subprocess.run(['node', '-'], input=programa.encode('utf-8'), capture_output=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr.decode('utf-8', 'replace'))
    return json.loads(r.stdout.decode('utf-8'))


@unittest.skipUnless(shutil.which('node'), 'o Node não está instalado nesta máquina')
class EtapasDoCartao(unittest.TestCase):
    def test_o_lote_ainda_grava_as_etapas_conhecidas(self):
        etapas = etapas_do_lote()
        for esperada in ('copiando a serie', 'segmentando: total_v3', 'segmentando: total_v3 (pronta)',
                         'CADS (comparacao)', 'NV-Segment-CT (comparacao)', 'niveis cervicais',
                         'motores do FULL'):
            self.assertIn(esperada, etapas)

    def test_toda_etapa_do_lote_tem_traducao(self):
        tabela = {linha[0] for linha in radai_phrases.TABELA}
        faltam = []
        for item in traduzir(etapas_do_lote()):
            for pedida in item['pedidas']:
                if pedida in tabela or pedida in SEM_TRADUCAO or pedida.startswith(PREFIXOS_SEM_TRADUCAO):
                    continue
                faltam.append((item['etapa'], pedida))
        self.assertEqual(faltam, [], 'etapa do lote sem linha na tabela de frases')

    def test_ingles_por_partes(self):
        nivel = next(linha[1] for linha in radai_phrases.TABELA if linha[0] == 'Níveis cervicais')
        esperado = {
            'copiando a serie': 'Copying the series',
            'segmentando: total_v3': 'Segmenting: total_v3',
            'segmentando: total_v3 (pronta)': 'Segmenting: total_v3 (done)',
            'CADS (comparacao)': 'CADS (comparison)',
            'NV-Segment-CT (comparacao)': 'NV-Segment-CT (comparison)',
            'niveis cervicais': nivel,
            'motores do FULL': 'FULL engines',
            'RadAI_STUDY': 'RadAI_STUDY',
            'Pós-processamento': 'Post-processing',
        }
        tela = {item['etapa']: item['tela'] for item in traduzir(list(esperado))}
        self.assertEqual(tela, esperado)

    def test_portugues_sai_com_acento(self):
        tela = {item['etapa']: item['tela'] for item in traduzir(['copiando a serie', 'CADS (comparacao)'], idioma=0)}
        self.assertEqual(tela, {'copiando a serie': 'Copiando a série', 'CADS (comparacao)': 'CADS (comparação)'})

    def test_todas_as_linguas_tem_as_linhas_novas(self):
        for chave in ('Copiando a série', 'Segmentando: %s', 'Segmentando: %s (pronta)',
                      'Motores do FULL', '%s (comparação)'):
            linha = next(l for l in radai_phrases.TABELA if l[0] == chave)
            self.assertEqual(len(linha), 12, chave)
            for texto in linha:
                self.assertTrue(texto.strip(), chave)
                self.assertEqual(texto.count('%s'), chave.count('%s'), (chave, texto))
        for idioma in range(1, 12):
            tela = traduzir(['segmentando: total_v3'], idioma)[0]['tela']
            self.assertIn('total_v3', tela)
            self.assertNotIn('segmentando', tela)

    def test_frases_do_neuro_e_nidus_com_os_numeros_do_plugin(self):
        import radai_languages

        casos = [
            ('Glioblastoma pré-operatório', ()),
            ('Resultado pronto para revisão.', ()),
            ('Projeção vascular', ()),
            ('%d pedido(s) do NEURO RT na fila. Nada começou ainda.', (2,)),
            ('1 incidência guardada — gire o gantry e marque outra para começar a cruzar', ()),
            ('traço fechado: %d pontos afinados para %d vértices — Guardar guarda esta incidência, ou trace de novo por cima', (32, 8)),
            ('%d incidências cruzadas — a linha grossa é onde TODAS se encontram; cada linha fina é uma delas', (3,)),
            ('incidência %d guardada — %s', (4, 'LAO 25° / CRA 10°')),
        ]
        tabela = {linha[0]: linha for linha in radai_phrases.TABELA}
        amostras = []
        for frase, valores in casos:
            textos = tabela[frase]
            self.assertEqual(len(textos), 1 + len(radai_phrases.CODIGOS), frase)
            for codigo, texto in zip(['pt-BR', *radai_phrases.CODIGOS], textos):
                self.assertTrue(texto.strip(), (codigo, frase))
                amostras.append([codigo, frase % valores, texto % valores])

        programa = """
const assert = require('node:assert/strict');
let idioma;
const localStorage = {getItem(){return idioma;}};
const document = {querySelectorAll(){return [];}, readyState:'loading', addEventListener(){}};
const window = {};
""" + radai_languages.corpo_js() + """
for (const [codigo, frase, esperado] of """ + json.dumps(amostras) + """) {
    idioma = codigo;
    assert.equal(window.radaiFrase(frase), esperado, codigo + ' · ' + frase);
}
"""
        resultado = subprocess.run(['node', '-'], input=programa.encode('utf-8'),
                                   capture_output=True, timeout=60)
        self.assertEqual(resultado.returncode, 0, resultado.stderr.decode('utf-8', 'replace'))

    def test_dialogo_de_revisao_usa_o_mesmo_tradutor(self):
        texto = (ROOT / 'app' / 'radai_review.py').read_text(encoding='utf-8')
        self.assertIn('radaiFilaEtapa(oc.etapa)', texto)


if __name__ == '__main__':
    unittest.main(verbosity=2)
