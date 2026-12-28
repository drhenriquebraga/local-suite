"""Quem recebe os vasos do pulmão em volta do nódulo: o pedido, a prévia e o arquivo contam a mesma coisa."""
import ast
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

RAIZ = Path(__file__).resolve().parents[1]
_PERFIL = tempfile.TemporaryDirectory(prefix="radai_so_sbrt_test_", ignore_cleanup_errors=True)
for _k in ("LOCALAPPDATA", "APPDATA", "RADAI_TMP", "RADAI_CALIB_DIR", "RADAI_REGISTRO_DIR"):
    os.environ[_k] = str(Path(_PERFIL.name) / _k)
    Path(os.environ[_k]).mkdir()
os.environ.update(RADAI_URL_VERSOES="0", RADAI_NOTIFICACAO="0")
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import _componentes
_componentes.ligar_caminho()
import numpy as np
import engine
import radai_batch as lote
import radai_config
import radai_lung as lung
import radai_modes as modos
import radai_output
import radai_phrases

NODULO, VASOS = "lung_nodules", {"lung_arteries", "lung_veins"}
ARVORE = VASOS | {"lung_airways", "lung_airways_wall"}
SO_NODULO, COM_VASOS = [NODULO], [NODULO, "lung_vessels"]
ROTULOS = {1: "lung_airways", 2: "lung_airways_wall", 3: "lung_arteries", 4: "lung_veins"}
NOMES = {NODULO: "lung_nodules_ai", "lung_arteries": "LungArteries_ai", "lung_veins": "LungVeins_ai",
         "lung_airways": "Airways_ai", "lung_airways_wall": engine.nome_clinico("lung_airways_wall")}
A_MAO = dict(tasks={NODULO: 1, "lung_vessels": 1}, tasks_marcadas=COM_VASOS)
DO_10_1 = dict(tasks={NODULO: 1, "lung_vessels": 1}, tasks_marcadas=[NODULO])


def proprio(*estruturas, **k):
    return dict(dict(id="p1", nome="Da estação", modalidade="CT", estruturas=["Esophagus_ai", *estruturas], merges=[],
                     derivadas=[], vazias=[], tem_achado=False), **k)


class QuemRecebe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import make_test_series
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(pasta.cleanup)
        cls.raiz = Path(pasta.name)
        make_test_series.escreve_serie(str(cls.raiz / "tc"), "SYNTHETIC", datetime(2026, 11, 8), 12)

    def tarefas(self, serie):
        tasks = list(lote.tasks_iniciais(serie)[0])
        if serie["modo"] == "auto":
            tasks += lote.tasks_depois_da_base("auto", ("torax",))
        return [t for t in tasks if t.startswith("lung")]

    def previa(self, serie):
        return {x["chave"] for x in lote.previa_da_entrega(serie)["oar"]["estruturas"]} & (ARVORE | {NODULO})

    def arquivo(self, serie, tarefas, protocolo=None):
        """As estruturas do pulmão no STUDY e no FULL, gravados com as máscaras só das tarefas que o pedido roda."""
        import pydicom
        e = lote.escolha_da_serie(serie)
        base, nod, vasos = (np.zeros((12, 128, 128), np.uint8) for _ in range(3))
        base[3:9, 90:100, 60:70] = 1
        nod[4:8, 60:68, 60:68] = 2
        for rotulo in ROTULOS:
            vasos[3:9, 20 + 12 * rotulo:26 + 12 * rotulo, 70:90] = rotulo
        cruas = {"total_v3": engine.MasksCruas(base, {1: "esophagus"})}
        if NODULO in tarefas:
            cruas[NODULO] = engine.MasksCruas(nod, {1: "lung", 2: NODULO})
        if "lung_vessels" in tarefas:
            cruas["lung_vessels"] = engine.MasksCruas(vasos, ROTULOS)
            if NODULO in tarefas and lote.vasos_so_no_nodulo(e):
                cruas["lung_vessels"].no_nodulo = {"aneis": {}, "nodulos": []}
        marcadas = set(e["tasks_marcadas"])
        if e["protocolos_3d"]:
            marcadas.update(modos.tasks_do_estudo_3d(e["protocolos_3d"], "CT")[1:])
        saida = radai_output.Saida(engine, self.raiz / "tc", Path(tempfile.mkdtemp(dir=self.raiz)),
                                   "RS_RadAI_20261108_12345678.dcm", tasks=list(cruas), versao="teste", suavizar_mm=0, modalidade="CT")
        with patch.object(engine, "preparar_full", side_effect=lambda masks, **k: (dict(masks), {})):
            r = saida.full_e_oar(cruas, modo=e["modo"], regioes=["torax"], prv_da=False, protocolos=e["protocolos"],
                                 protocolos_3d=e["protocolos_3d"], protocolo=protocolo, oar_fora=e["oar_fora"],
                                 tasks_marcadas=sorted(marcadas), tasks_explicitas=sorted(marcadas),
                                 tasks_desligadas=[t for t, on in e["tasks"].items() if not on],
                                 anatomia_geral_full=e["anatomia_geral_full"])
        do_pulmao = lambda caminho: {c for x in pydicom.dcmread(caminho).StructureSetROISequence for c, n in NOMES.items() if n == x.ROIName}
        return do_pulmao(r["entregue"]), do_pulmao(r["full"]) if e["anatomia_geral_full"] else None

    def conferir(self, tarefas, estruturas, protocolo=None, no_full=None, **pedido):
        serie = dict(dict(modo="perso", modalidade="CT"), **pedido)
        with patch.object(lote, "protocolo_proprio_da_escolha", return_value=protocolo):
            self.assertEqual(self.tarefas(serie), tarefas, "tarefas")
            self.assertEqual(self.previa(serie), set(estruturas), "prévia")
            study, full = self.arquivo(serie, tarefas, protocolo)
        self.assertEqual(study, set(estruturas), "STUDY")
        self.assertEqual(full, no_full, "FULL")

    def test_a_tabela(self):
        so, com = {NODULO}, {NODULO} | VASOS
        for nome, tarefas, estruturas, pedido in (
                ("SBRT de tórax", COM_VASOS, com, dict(protocolos=["sbrt_pulmao"])),
                ("sbrt antigo", COM_VASOS, com, dict(protocolos=["sbrt"])),
                ("Tórax", SO_NODULO, so, dict(protocolos=["torax"])),
                ("Tórax / Mama antigo", SO_NODULO, so, dict(protocolos=["torax_mama"])),
                ("Mama", [], set(), dict(protocolos=["mama"])),
                ("SBRT de fígado", [], set(), dict(protocolos=["sbrt_figado"])),
                ("Tórax e SBRT de tórax", COM_VASOS, com, dict(protocolos=["torax", "sbrt_pulmao"])),
                ("Mama e SBRT de tórax", COM_VASOS, com, dict(protocolos=["mama", "sbrt_pulmao"])),
                ("Mama e Tórax", SO_NODULO, so, dict(protocolos=["mama", "torax"])),
                ("Mama com o nódulo marcado", SO_NODULO, so, dict(protocolos=["mama"], tasks={NODULO: 1}, tasks_marcadas=[NODULO])),
                ("Mama com os dois marcados", COM_VASOS, {NODULO} | ARVORE, dict(protocolos=["mama"], **A_MAO)),
                ("Tórax com os vasos marcados", COM_VASOS, {NODULO} | ARVORE, dict(protocolos=["torax"], **A_MAO)),
                ("sem protocolo, só o nódulo", SO_NODULO, so, dict(tasks={NODULO: 1}, tasks_marcadas=[NODULO])),
                ("Anatomia Torácica", ["lung_vessels", NODULO], {NODULO} | ARVORE, dict(protocolos_3d=["anatomia_toracica"]))):
            with self.subTest(nome):
                self.conferir(tarefas, estruturas, **pedido)

    def test_o_auto(self):
        serie = dict(modo="auto", modalidade="CT")
        self.assertEqual(self.tarefas(serie), SO_NODULO)
        self.assertEqual(self.previa(serie), {NODULO})
        self.assertEqual(self.arquivo(serie, SO_NODULO), ({NODULO}, None))

    def test_o_vigia(self):
        import radai_topography
        fonte = (RAIZ / "app" / "radai_watcher.py").read_text(encoding="utf-8")
        funcao = [n for n in ast.parse(fonte).body if getattr(n, "name", "") == "_tasks_pela_anatomia"]
        ns = {"wlog": lambda *a: None, "tasks_pela_modalidade": lambda t, *a, **k: t, "espessura_da_serie": lambda ref: 1.0}
        exec(compile(ast.Module(body=funcao, type_ignores=[]), "radai_watcher.py", "exec"), ns)
        anatomia = {"regioes": ["torax"], "laudo": [], "coracao_cm3": 0}
        with patch.object(radai_topography, "anatomia_da_base", return_value=anatomia), patch("radai_geom.Grade.de_sitk"):
            tasks = ns["_tasks_pela_anatomia"](Mock(TASKS_DE_ACHADO=set()), {}, {}, None, {"modalidade": "CT"}, [])
        self.assertIn(NODULO, tasks)
        self.assertNotIn("lung_vessels", tasks)
        self.assertEqual(modos.tasks_do_nodulo(modos.TOPOGRAFIAS), (NODULO,), "o tempo previsto da noite sai daqui")

    def test_o_full_leva_a_arvore_inteira(self):
        """O STUDY que acompanha o FULL segue o protocolo, e a prévia conta o que está no STUDY."""
        full = dict(anatomia_geral_full=True, no_full={NODULO} | ARVORE)
        marcado = dict(tasks={NODULO: 1}, tasks_marcadas=[NODULO])
        for nome, study, pedido in (
                ("SBRT", {NODULO} | VASOS, dict(protocolos=["sbrt_pulmao"])),
                ("Tórax", {NODULO}, dict(protocolos=["torax"])),
                ("Tórax / Mama", {NODULO}, dict(protocolos=["torax_mama"])),
                ("Tórax pela tela", {NODULO}, dict(protocolos=["torax"], tasks={NODULO: 1, "lung_vessels": 1}, tasks_marcadas=[])),
                ("Mama com o nódulo", {NODULO}, dict(protocolos=["mama"], **marcado)),
                ("sem protocolo, só o nódulo", {NODULO}, marcado),
                ("sem protocolo, com os vasos", {NODULO} | ARVORE, A_MAO)):
            with self.subTest(nome):
                self.conferir(COM_VASOS, study, **full, **pedido)
        self.conferir(COM_VASOS, {NODULO}, proprio("lung_nodules_ai"), protocolo_proprio="p1", **full)
        self.conferir(COM_VASOS, {NODULO} | VASOS, proprio("lung_nodules_ai", "LungArteries_ai", "LungVeins_ai"),
                      protocolo_proprio="p1", **full)
        full["no_full"] = {NODULO}
        self.conferir(SO_NODULO, {NODULO}, protocolos=["torax"], tasks={"lung_vessels": 0}, **full)
        full["no_full"] = set()
        self.conferir([], set(), protocolos=["mama"], **full)

    def test_desligar_e_marcar_a_mao(self):
        self.conferir([], set(), protocolos=["torax"], tasks={NODULO: 0}, tasks_marcadas=[])
        self.conferir([], set(), protocolos=["sbrt_pulmao"], tasks={NODULO: 0}, tasks_marcadas=[])
        self.conferir([], set(), protocolos=["sbrt_pulmao"], oar_fora=[NODULO])
        self.conferir(SO_NODULO, {NODULO}, protocolos=["sbrt_pulmao"], tasks={"lung_vessels": 0}, tasks_marcadas=[])
        self.conferir(COM_VASOS, {NODULO, "lung_veins"}, protocolos=["sbrt_pulmao"], oar_fora=["lung_arteries"])
        sem_vasos = dict(protocolos=["sbrt_pulmao"], oar_fora=sorted(VASOS))
        self.conferir(SO_NODULO, {NODULO}, **sem_vasos)
        previa = lote.previa_da_entrega(dict(sem_vasos, modo="perso", modalidade="CT"))
        self.assertEqual(VASOS, {x["chave"] for x in previa["oar"]["fora"]} & (ARVORE | {NODULO}), "voltam com um clique")
        self.assertEqual(previa["tasks_paradas"], ["lung_vessels"])
        self.conferir(SO_NODULO, {NODULO}, protocolos=["torax"], oar_fora=["lung_arteries"])
        self.conferir(["lung_vessels"], ARVORE, protocolos=["torax"], tasks={NODULO: 0, "lung_vessels": 1},
                      tasks_marcadas=["lung_vessels"])

    def test_a_fila_da_versao_anterior(self):
        """A tela ligava os vasos junto com o nódulo sem que a pessoa os marcasse."""
        for origem in ([], ["mama"], ["torax"]):
            pedido = dict(personalizado_derivado=True, origem_personalizada={"protocolos": origem}, **DO_10_1)
            with self.subTest(origem):
                self.conferir(SO_NODULO, {NODULO}, **pedido)
                guardado = lote.escolha_da_serie(dict(pedido, modo="perso", modalidade="CT"))
                self.assertNotIn("lung_vessels", guardado["tasks"])
        self.conferir(COM_VASOS, {NODULO} | VASOS, personalizado_derivado=True,
                      origem_personalizada={"protocolos": ["sbrt_pulmao"]}, **DO_10_1)
        self.assertIn("lung_vessels", self.tarefas(dict(modo="perso", modalidade="CT", personalizado_derivado=True,
                                                        origem_personalizada={"protocolos_3d": ["anatomia_toracica"]}, **DO_10_1)))

    def test_a_fila_que_perdeu_a_marcacao(self):
        """Regravada pela versão anterior, a fila não diz o que foi marcado: o nódulo não vira marcação dos vasos."""
        import radai_queue_state
        ligadas = {NODULO: 1, "lung_vessels": 1}
        self.conferir(SO_NODULO, {NODULO}, protocolos=["torax"], tasks=ligadas)
        self.conferir(SO_NODULO, {NODULO}, tasks=ligadas)
        self.conferir(COM_VASOS, {NODULO} | VASOS, protocolos=["sbrt_pulmao"], tasks=ligadas)
        self.conferir(["lung_vessels"], ARVORE, protocolos=["torax"], tasks={NODULO: 0, "lung_vessels": 1})
        for marcadas in ([], [NODULO], COM_VASOS):
            pedido = dict(modo="perso", modalidade="CT", protocolos=["torax"], tasks=ligadas, tasks_marcadas=marcadas)
            relido = json.loads(json.dumps(radai_queue_state._ao_arquivo({"carga": pedido})))["escolha"]
            with self.subTest(marcadas):
                self.assertEqual(relido["tasks_marcadas"], marcadas)
                self.assertEqual(self.tarefas(relido), self.tarefas(pedido))

    def test_o_protocolo_proprio(self):
        nod, vasos = "lung_nodules_ai", ("LungArteries_ai", "LungVeins_ai")
        pedido = dict(protocolo_proprio="p1")
        self.conferir(SO_NODULO, {NODULO}, proprio(nod), **pedido)
        self.conferir(COM_VASOS, {NODULO} | VASOS, proprio(nod, *vasos), **pedido)
        gravado = radai_config._limpar_protocolo(proprio(nod, "lung_arteries_ai", "lung_veins_ai"))
        self.assertEqual(gravado["estruturas"][-2:], list(vasos), "o protocolo da versão anterior mantém os vasos")
        self.conferir(COM_VASOS, {NODULO} | VASOS, gravado, **pedido)
        self.conferir(SO_NODULO, {NODULO}, proprio(nod, *vasos), oar_fora=sorted(VASOS), **pedido)
        self.conferir(COM_VASOS, {NODULO, "lung_airways"}, proprio(nod, "Airways_ai", *vasos), oar_fora=sorted(VASOS), **pedido)
        unido = proprio(nod, *vasos, merges=[{"nome": "Vasos", "de": list(vasos)}])
        self.conferir(COM_VASOS, {NODULO}, unido, oar_fora=sorted(VASOS), **pedido)
        derivado = dict(pedido, personalizado_derivado=True, origem_personalizada=dict(pedido))
        self.conferir(SO_NODULO, {NODULO}, proprio(), **derivado, **DO_10_1)
        self.conferir(COM_VASOS, {NODULO} | ARVORE, proprio(), **derivado, **A_MAO)
        self.conferir(COM_VASOS, {NODULO} | VASOS, proprio(nod, *vasos), **derivado, **DO_10_1)

    def test_as_copias_prontas(self):
        prontas = {p["cod"]: set(p["estruturas"]) for p in radai_config.protocolos_padrao_como_proprios()}
        vasos = {"LungArteries_ai", "LungVeins_ai"}
        self.assertIn("lung_nodules_ai", prontas["torax"])
        self.assertFalse(vasos & prontas["torax"])
        self.assertLessEqual(vasos | {"lung_nodules_ai"}, prontas["sbrt_pulmao"])

    def test_a_tela_de_nodulos_nao_pede_vasos(self):
        import make_test_series
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            make_test_series.escreve_serie(pasta, "SYNTHETIC", datetime(2026, 11, 8), 12)
            marcas = {k: Mock(return_value=True) for k in ("claim", "renovar", "unclaim")}
            cfg = {"min_cortes": 5, "marcadores": dict(marcas, lock_e_meu=Mock(return_value=(True, "synthetic")))}
            nod = np.zeros((12, 128, 128), bool)
            nod[4:8, 60:68, 60:68] = True
            with patch.object(lung, "inferir", return_value=nod), patch.object(lung, "vasos_em_volta") as vasos:
                r = lung.processar_serie(lung.varrer(pasta, cfg)[0], cfg)
            vasos.assert_not_called()
            self.assertEqual((r["estado"], r["vasos"]), ("positivo", "nao_pedido"))


class OsTextos(unittest.TestCase):
    def test_so_o_sbrt_promete_vasos(self):
        ajuda = {p["cod"]: p.get("ajuda") or "" for p in modos.PROTOCOLOS}
        self.assertEqual({c for c, a in ajuda.items() if "veias do pulmão" in a}, {"sbrt_pulmao"})
        for arquivo in ("radai_menu.py", "radai_modules.py"):
            self.assertNotIn("com os vasos em volta", (RAIZ / "app" / arquivo).read_text(encoding="utf-8"))

    def test_as_frases_novas_estao_nas_doze_linguas(self):
        linhas = {l[0]: l for l in radai_phrases.TABELA}
        ajuda = modos.PROT_POR_COD["torax"]["ajuda"]
        for frase in (ajuda, "Os nódulos pulmonares agora saem no contorno de tórax.",
                      "Contorne nódulos pulmonares e estude o movimento na TC 4D, com sugestão de ITV.",
                      "Os vasos do pulmão saíram com o nódulo, porque são contornados em volta dele. "
                      "Para levar a árvore inteira, marque-os de novo."):
            with self.subTest(frase):
                self.assertEqual(len(linhas[frase]), 12)
                self.assertEqual(len(set(linhas[frase])), 12)
                fontes = [p for p in (RAIZ / "app").glob("*.py") if p.name != "radai_phrases.py"
                          and frase in p.read_text(encoding="utf-8")]
                self.assertTrue(fontes, "frase sem uso")

    def test_a_dica_cita_o_sbrt_em_cada_lingua(self):
        dados = json.loads((RAIZ / "app" / "data" / "dicas-suite.json").read_text(encoding="utf-8"))
        achadas = []

        def descer(x):
            for k, v in x.items():
                if isinstance(v, dict):
                    descer(v)
                elif k == "nodules" and isinstance(v, str) and "STUDY" in v:
                    achadas.append(v)
        descer(dados)
        self.assertEqual(len(achadas), 12)
        self.assertTrue(all("SBRT" in v for v in achadas))


if __name__ == "__main__":
    unittest.main()
