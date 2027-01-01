"""Fila: ao lado do giro vai o que está sendo feito, em palavras. Acusa toda tarefa do catálogo sem frase própria."""
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "tools")]
sys.stdout.reconfigure(encoding="utf-8")
import radai_batch
import radai_modes
import radai_pelve
import radai_phrases
import radai_queue_state
import radai_tasks
import radai_todo

GERAL = "Segmentando estruturas"


def tarefas():
    cods = {t["task"] for t in radai_tasks.CATALOGO_SUITE}
    cods |= set(radai_batch.COMPLEMENTOS_CT) | set(radai_pelve.CHAVES) | {p[2] for p in radai_pelve.PERFIS.values()}
    cods |= set(radai_batch.MODELOS_DE_COMPARACAO_MOOSE.values()) | set(radai_batch.CHAVES_DOS_MOTORES_DO_FULL)
    cods |= {radai_batch.CHAVE_DOS_NIVEIS, "total_v3", "total_v2", "total_mr"}

    fonte = (ROOT / "app" / "radai_batch.py").read_text(encoding="utf-8")
    for lista in re.findall(r"_registrar_tarefas\(\[([^\]]*)\]", fonte):
        cods |= set(re.findall(r'"([\w-]+)"', lista))
    return sorted(cods | set(radai_queue_state._MODELOS_NEURO))


@unittest.skipUnless(shutil.which("node"), "o Node não está instalado nesta máquina")
class FrasesDaFila(unittest.TestCase):
    def tela(self, cartao, idioma=0):
        js = radai_todo._resto()
        inicio = min(js.index(m) for m in ("var RADAI_FILA_FAZENDO", "function radaiFilaEtapas(c){") if m in js)
        estados = re.search(r"var RADAI_FILA_MODELO_ESTADO = \{.*?\};", js, re.S).group()
        js = estados + js[inicio:js.index("window.radaiFilaEtapa = radaiFilaEtapa;")]
        tabela = {linha[0]: linha[idioma] for linha in radai_phrases.TABELA}
        programa = ("const TABELA = %s; const window = {radaiFrase: p => TABELA[p] || p};\n"
                    "const radaiTfEsc = x => String(x);\n%s\nprocess.stdout.write(%s.map(radaiFilaEtapas).join('\\n@@\\n'));"
                    % (json.dumps(tabela, ensure_ascii=False), js, json.dumps(cartao, ensure_ascii=False)))
        r = subprocess.run(["node", "-"], input=programa.encode(), capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace")[-1500:])
        return r.stdout.decode().split("\n@@\n")

    def rotulos(self, cartoes, idioma=0):
        return [re.findall(r"<li.*?</span>\s*<span[^>]*>(.*?)</span>", h, re.S) for h in self.tela(cartoes, idioma)]

    def test_toda_tarefa_tem_frase_propria(self):
        nomes = tarefas()
        self.assertGreater(len(nomes), 45)
        ditas = self.rotulos([{"andamento": {"tarefas": {n: "running"}}} for n in nomes])
        faltam = [n for n, d in zip(nomes, ditas) if d in ([GERAL], [n], [])]
        self.assertEqual(faltam, [], "tarefa sem frase própria na fila")

    def test_as_frases_existem_nas_doze_linguas(self):
        nomes = tarefas()
        cartoes = [{"andamento": {"tarefas": {n: "running"}}} for n in nomes]
        ditas = {d[0] for d in self.rotulos(cartoes)}
        linhas = {linha[0]: linha for linha in radai_phrases.TABELA}
        self.assertEqual(sorted(ditas - set(linhas)), [])
        for frase in ditas | {GERAL, "Lendo a série"}:
            self.assertEqual(len([t for t in linhas[frase] if t.strip()]), 12, frase)
            self.assertLessEqual(max(map(len, linhas[frase])), 50, frase)

    def test_nenhum_cartao_tem_duas_linhas_iguais(self):
        nomes = tarefas()
        neuro = [{"detalhe": {"modelos": [dict(id=m, status="running", rotulo=r[0]) for m, r in
                                         radai_queue_state._MODELOS_NEURO.items()]}}]
        for idioma in range(12):
            for ditas in self.rotulos([{"andamento": {"tarefas": {n: "running" for n in nomes}}}] + neuro, idioma):
                self.assertEqual(len(set(ditas)), len(ditas), sorted(d for d in ditas if ditas.count(d) > 1))
        self.assertIn('title="Metástases (QTIM)"', self.tela(neuro)[0])

    def test_tarefa_desconhecida_cai_na_frase_geral(self):
        self.assertEqual(self.rotulos([{"andamento": {"tarefas": {"rede_nova": "running"}}}]), [[GERAL]])
        self.assertEqual(self.rotulos([{"andamento": {"tarefas": {"constructor": "running"}}}]), [[GERAL]])

    def test_ler_acabar_e_gravar(self):
        lendo, fim, parado = self.rotulos([
            {"andamento": {"etapa": "copiando a serie"}},
            {"andamento": {"tarefas": {"total_v3": "completed", "__pos": "completed", "__gravar": "running"}, "entrega": {"x": 1}}},
            {"andamento": {}}])
        self.assertEqual(lendo, ["Lendo a série"])
        self.assertEqual(fim, ["Identificando estruturas corporais", "Dando o acabamento dos contornos", "Gravando estruturas"])
        self.assertEqual(parado, [])

    def test_a_linha_verde_e_o_texto_gravado_nao_mudam(self):
        fonte = (ROOT / "app" / "radai_batch.py").read_text(encoding="utf-8")
        self.assertIn('_passo("segmentando: %s" % base, rotulo)', fonte)
        js = radai_todo._resto()
        self.assertIn("Segmentando: %s (pronta)", js)


if __name__ == "__main__":
    unittest.main(verbosity=2)
