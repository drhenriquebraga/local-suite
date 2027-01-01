"""As chaves Próstata e Mama, da tela ao RTSTRUCT, e o que só sai por protocolo. Séries artificiais, sem rede nenhuma."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hn_study_protocol import E, OUTPUT, cube, rois, series, pydicom
import numpy as np
import radai_batch as B
import radai_modes as M
import radai_pelve as P
import radai_phrases as F
import radai_queue_state as Q
import radai_review as R
import radai_sets as S
import radai_topography as topo
import radai_v9_motores as motores
import test_pelve_lote as lote
from test_pelve_lote import FORMA, bloco, pela_fila, tela

VENTRICULO = {"heart_ventricle_left"}
SO_POR_PROTOCOLO = {"ProstaticArea_ai", "SeminalVes_ai", "ProstateSV_ai", "ProstateBed_ai", "BED_UNION_ai", "UterusRef_ai", "PELVIS_UNION_ai"}

CODIGOS = {
    "prostata": ("", "prostata", None, "Próstata"),
    "prostata_pelve": ("prostata", "prostata", dict(perfil="prostata_pelve", avulsa=False), "Próstata com Pelve"),
    "loja_prostatica": ("prostata", "pelve", dict(perfil="loja_prostatica", avulsa=False), "Loja Prostática"),
    "loja_sem_drenagens": ("prostata", "pelve", dict(perfil="loja_prostatica", avulsa=False, drenagens=False), "Loja Prostática sem drenagens"),
    "mama": ("", "mama", None, "Mama"),
    "mama_direita": ("mama", "mama_direita", None, "Mama Direita"),
    "mama_esquerda": ("mama", "mama_esquerda", None, "Mama Esquerda"),
}


def com_o_patch(caso):
    p = patch.object(P, "disponivel", return_value=True)
    p.start()
    caso.addCleanup(p.stop)


def escopo(cod):
    return B.escopo_da_escolha(B.escolha_da_serie(pela_fila(tela([cod]))))


def previa(cod, **mais):
    return {x["nome"] for x in B.previa_da_entrega(pela_fila(tela([cod] if cod else [], **mais)))["oar"]["estruturas"]}


class TabelaDeCodigos(unittest.TestCase):
    def setUp(self):
        com_o_patch(self)

    def test_ida_e_volta_pela_fila(self):
        for cod, (_, base, pedido, rotulo) in CODIGOS.items():
            uma = pela_fila(tela([cod]))

            for vez, s in (("gravada", uma), ("repetida", pela_fila(uma)), ("copiada", pela_fila(dict(uma, uid="OUTRA")))):
                with self.subTest(cod=cod, vez=vez):
                    e = B.escolha_da_serie(s)
                    self.assertEqual(e["protocolos"], (base,))
                    self.assertEqual(e.get("pelve_c19"), pedido)
                    self.assertEqual(Q.detalhe_publico(s)["protocolos"], [cod])
                    _, _, estudos, problemas = B.conferencia_das_series([s])
                    self.assertFalse(problemas)
                    self.assertIn(rotulo, str(R._estudos_da_fila(estudos)))

    def test_escolha_livre_que_nasceu_do_protocolo(self):
        for cod, (_, base, pedido, _) in CODIGOS.items():
            with self.subTest(cod=cod):
                s = pela_fila(pela_fila(tela(personalizado_derivado=True, origem_personalizada=dict(protocolos=[cod]))))
                e = B.escolha_da_serie(s)
                self.assertEqual((e["protocolos"], e.get("pelve_c19")), ((base,), pedido))

    def test_trocar_a_escolha_de_uma_serie_da_fila(self):
        """A tela conserva o pedido pélvico que a série já tinha; quem vale é o código novo."""
        for antes in CODIGOS:
            for depois, (_, base, pedido, _) in CODIGOS.items():
                tarefas = {P.PERFIS[c][2]: 0 for c in P.PERFIS}
                if depois in P.PERFIS:
                    tarefas[P.PERFIS[depois][2]] = 1
                with self.subTest(antes=antes, depois=depois):
                    e = B.escolha_da_serie(pela_fila(dict(pela_fila(tela([antes])), protocolos=[depois], tasks=tarefas)))
                    self.assertEqual((e["protocolos"], e.get("pelve_c19")), ((base,), pedido))

    def test_o_cartao_distingue_as_escolhas(self):
        projecoes = [Q._projecao_da_escolha(pela_fila(tela([c]))) for c in CODIGOS]
        for i, a in enumerate(projecoes):
            self.assertNotIn(a, projecoes[:i])

    def test_loja_com_a_tarefa_das_drenagens_ligada(self):
        com = B.escolha_da_serie(tela(["loja_sem_drenagens"], tasks={"lnl_pelvis_loja": 1}))
        self.assertEqual(com["pelve_c19"], dict(perfil="loja_prostatica", avulsa=False))
        with self.assertRaisesRegex(ValueError, P.CONFLITO):
            B._com_escolhas_da_tela({"series": [tela(["loja_sem_drenagens"], tasks={"lnl_pelvis_reto": 1})]})

    def test_pedidos_antigos(self):
        """Como a versão anterior os deixou na fila."""
        for base, pedido in (("prostata", None), ("prostata", dict(perfil="prostata_pelve", avulsa=False)), ("mama", None),
                             ("pelve", dict(perfil="loja_prostatica", avulsa=False)), ("pelve", dict(perfil="loja_prostatica", avulsa=True)),
                             ("pelve", dict(perfil="reto_pelve", avulsa=False))):
            with self.subTest(base=base, pedido=pedido):
                s = tela([base], **({"pelve_c19": pedido} if pedido else {}))
                e = B.escolha_da_serie(json.loads(json.dumps(s)))
                self.assertEqual((e["protocolos"], e.get("pelve_c19")), ((base,), pedido))


class ListasDaTela(unittest.TestCase):
    def test_a_que_chave_cada_codigo_pertence(self):
        for instalado in (False, True):
            with patch.object(P, "disponivel", return_value=instalado):
                protos = {p["cod"]: p for p in B.opcoes_da_tela("CT")["protocolos"]}
            for cod, (chave, _, pedido, rotulo) in CODIGOS.items():
                with self.subTest(cod=cod, instalado=instalado):
                    p = protos[cod]
                    self.assertEqual((p["chave"], p["rotulo"]), (chave, rotulo))
                    self.assertEqual(p["expande"], cod if cod in ("prostata", "mama") else "")
                    if pedido:
                        self.assertEqual((p["disponivel"], bool(p["bloqueio"])), (instalado, not instalado))
            self.assertEqual({p["cod"] for p in protos.values() if p["chave"]}, {c for c, v in CODIGOS.items() if v[0]})
            self.assertEqual(set(protos["loja_prostatica"]["tasks"]) - set(protos["loja_sem_drenagens"]["tasks"]), {"lnl_pelvis_loja"})
            self.assertEqual(set(protos["mama"]["tasks"]) - set(protos["mama_direita"]["tasks"]), {"moose_lv"})

    def test_codigo_de_dentro_da_chave_nao_e_linha_propria(self):
        import radai_config
        dentro = {"mama_direita", "mama_esquerda", "loja_sem_drenagens"}
        self.assertFalse(dentro & {p["cod"] for p in M.protocolos_de("CT")})
        self.assertFalse(dentro & {p["cod"] for p in radai_config.protocolos_padrao_como_proprios()})

    def test_os_textos_novos_tem_todas_as_linguas(self):
        with patch.object(P, "disponivel", return_value=True):
            o = B.opcoes_da_tela("CT")
        textos = [p["rotulo"] for p in o["protocolos"] if p["cod"] in CODIGOS]
        textos += [p["ajuda"] for p in o["protocolos"] if p["cod"] in ("mama_direita", "mama_esquerda", "loja_sem_drenagens")]
        textos += [o["modos"][0]["ajuda"], B.previa_da_entrega(dict(modo="auto", modalidade="CT"))["nota"]]
        linguas = F.construir()
        for t in textos:

            faltam = [c for c, d in linguas.items() if F.normalizar(t) not in d and not (c == "es" and t in ("Mama", "Próstata"))]
            self.assertEqual(faltam, [], t)


class Mama(unittest.TestCase):
    def setUp(self):
        com_o_patch(self)

    def test_o_que_cada_lado_deixa_de_levar(self):
        inteira = escopo("mama")
        self.assertLessEqual({"liver", "spleen", "heart", "prv_da", "breast_left", "breast_right"} | VENTRICULO, inteira)
        self.assertEqual(inteira - escopo("mama_direita"), {"spleen"} | VENTRICULO)
        self.assertNotIn("heart_ventricle_right", inteira)
        self.assertEqual(inteira - escopo("mama_esquerda"), {"liver"})
        self.assertFalse((escopo("mama_direita") | escopo("mama_esquerda")) - inteira)
        juntas = B.escopo_da_escolha(B.escolha_da_serie(tela(["mama_direita", "mama_esquerda"])))
        self.assertEqual(juntas, inteira)

    def test_a_previa_segue_a_lista(self):
        inteira = previa("mama")
        self.assertIn("PRV_DA_ai", previa("mama_direita") & previa("mama_esquerda") & inteira)
        self.assertEqual(inteira - previa("mama_direita"), {E.nome_clinico(k) for k in {"spleen"} | VENTRICULO})
        self.assertEqual(inteira - previa("mama_esquerda"), {E.nome_clinico("liver")})

    def test_as_tarefas_que_rodam(self):
        for cod, roda in (("mama", True), ("mama_direita", False), ("mama_esquerda", True)):
            with self.subTest(cod=cod):
                e = B.escolha_da_serie(pela_fila(tela([cod])))
                self.assertEqual("moose_lv" in motores.pedidos(e, ["torax"]), roda)
                self.assertTrue(B.prv_da_solicitado(e))
                tarefas = B.tasks_iniciais(pela_fila(tela([cod])), None)[0]
                self.assertIn("breasts", tarefas)
                self.assertNotIn("lung_nodules", tarefas)
                self.assertEqual("moose_lv" in tarefas, "moose_lv" in B.tasks_iniciais(pela_fila(tela(["mama"])), None)[0] and roda)


class LojaSemDrenagens(unittest.TestCase):
    """A mesma bacia de test_pelve_estruturas, com as redes trocadas por leituras da TC."""
    def test_a_mesma_loja_sem_as_cadeias(self):
        import test_pelve_estruturas as pe
        pe.Posicoes.setUpClass()
        bancada = pe.Posicoes()
        import radai_pelve_exec as px
        original = px.executar
        def rodar(recusa=None, **extra):
            motivos, notas = [], {}
            with patch.object(px, "executar", lambda ref, cruas, pedido, *resto, **k: original(ref, cruas, dict(pedido, **extra), *resto, **k)):
                return bancada.rodar("HFS", "loja_prostatica", recusa=recusa, motivos=motivos, notas=notas), motivos
        (com, m1), (sem, m2) = rodar(), rodar(drenagens=False)
        self.assertEqual(tuple(com), P.entregas("loja_prostatica"))
        self.assertEqual(tuple(sem), ("ProstateBed_ai",))
        self.assertGreater(com["ProstateBed_ai"].sum(), 100)
        np.testing.assert_array_equal(com["ProstateBed_ai"], sem["ProstateBed_ai"])

        (com, m1), (sem, m2) = rodar(ValueError("sem apoio")), rodar(ValueError("sem apoio"), drenagens=False)
        self.assertIn("Drenagens sem confirmação", " ".join(m1))
        self.assertEqual((tuple(sem), m2), (("ProstateBed_ai",), []))
        np.testing.assert_array_equal(com["ProstateBed_ai"], sem["ProstateBed_ai"])

    def test_o_que_falta_e_so_a_loja(self):
        pedido = dict(perfil="loja_prostatica", avulsa=False, drenagens=False)
        self.assertEqual(P.faltas(pedido, {"ProstateBed_ai": 1}), [])
        self.assertEqual(P.faltas(pedido, {}), ["ProstateBed_ai"])

    def test_a_previa_mostra_so_a_loja(self):
        com_o_patch(self)
        self.assertEqual(previa("loja_prostatica") - previa("loja_sem_drenagens"), {"BED_UNION_ai", "LNL_PELVIS_ai", "GreatArteries_ai", "GreatVeins_ai", *P.CADEIAS})
        self.assertIn("ProstateBed_ai", previa("loja_sem_drenagens"))
        self.assertNotIn("ProstaticArea_ai", previa("loja_sem_drenagens"))


class SeriePelvica(lote.Serie):
    """Uma volta inteira de `_uma_serie`: o que a pessoa escolhe e o que está no arquivo."""
    BASE = {"urinary_bladder": bloco(20, 60, 64), "prostate": bloco(10, 60, 64), "seminal_vesicles": bloco(14, 78, 64, 3, 5, 12)}

    def do_perfil(self, pedido, motivos):
        r = self.inteiro(dict(pedido, perfil=pedido.get("perfil") or "prostata_pelve"), motivos)
        return {n: m for n, m in r.items() if pedido.get("drenagens", True) or n == "ProstateBed_ai"}

    def test_loja_sem_drenagens_no_arquivo(self):
        for full in (False, True):
            with self.subTest(full=full):
                r, pronta, rois_ = self.rodar(tela(["loja_sem_drenagens"], anatomia_geral_full=full), self.do_perfil, self.BASE)
                self.assertEqual(self.pedidos[-1], dict(perfil="loja_prostatica", avulsa=False, drenagens=False))
                for nomes in rois_:
                    self.assertEqual(nomes & (P._NOMES | SO_POR_PROTOCOLO), {"ProstateBed_ai"})
                self.assertEqual(pronta["protocolos"], ["loja_sem_drenagens"])
                self.assertFalse(r.get("faltou") or r.get("tasks_falharam"))

    def test_auto_leva_as_drenagens_e_mais_nada_da_pelve(self):
        for sexo in ("prostata", "ginecologica", "pelve"):
            with self.subTest(sexo=sexo), patch.object(topo, "_perfil_pelve_dicom", return_value=(sexo, "teste")):
                def auto(pedido, motivos):
                    perfil = "pelve_ginecologica" if sexo == "ginecologica" else "prostata_pelve"
                    return self.inteiro(dict(pedido, perfil=perfil), motivos)
                r, pronta, (nomes,) = self.rodar(dict(modo="auto", modalidade="CT", protocolos=[]), auto, self.BASE)
                self.assertEqual(self.pedidos[-1], dict(auto=sexo, avulsa=False))
                self.assertFalse(nomes & SO_POR_PROTOCOLO, nomes)
                self.assertLessEqual({"Bladder_ai", "LNL_PELVIS_ai", *P.CADEIAS}, nomes)
                self.assertFalse(r.get("faltou"))
                self.assertFalse(pronta.get("protocolos"))

    def test_auto_sem_o_patch_nao_le_o_sexo(self):
        with patch.object(topo, "_perfil_pelve_dicom", side_effect=AssertionError("ninguém usa o sexo aqui")):
            _, _, (nomes,) = self.rodar(dict(modo="auto", modalidade="CT", protocolos=[]), self.do_perfil, self.BASE, disponivel=False)
        self.assertIn("Bladder_ai", nomes)
        self.assertFalse(nomes & SO_POR_PROTOCOLO, nomes)

    def test_full_com_e_sem_protocolo(self):
        for protocolos, mais, saem in (
                ([], {}, set()),
                (["abdome"], {}, set()),
                (["pelve"], {}, {"ProstaticArea_ai"}),
                (["prostata"], {}, {"ProstaticArea_ai"}),
                (["prostata_pelve"], {}, {"ProstaticArea_ai", "ProstateSV_ai", "PELVIS_UNION_ai"}),
                (["loja_prostatica"], {}, {"ProstateBed_ai", "BED_UNION_ai"}),
                (["pelve_ginecologica"], {}, {"UterusRef_ai", "PELVIS_UNION_ai"})):
            with self.subTest(protocolos=protocolos):
                _, _, arquivos = self.rodar(tela(protocolos, anatomia_geral_full=True, **mais), self.do_perfil, self.BASE)
                juntos = set().union(*arquivos)
                self.assertEqual(juntos & SO_POR_PROTOCOLO - {"SeminalVes_ai"}, saem)
                self.assertEqual({n for n in juntos if n.startswith("SeminalVes")} != set(), "prostata" in protocolos or "prostata_pelve" in protocolos)


    for _nome in dir(lote.Serie):
        if _nome.startswith("test_"):
            locals()[_nome] = None
    del _nome


class SoPorProtocolo(unittest.TestCase):
    """O AUTO e o FULL sem o que só sai por protocolo, e os vizinhos iguais."""
    PELVE = ("abdome", "pelve")
    PERSO = dict(modo="perso", esforco="maximo", reto_jhu=False)

    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.root = Path(pasta.name)
        self.ct = self.root / "sort"
        series(self.root / "entrada")
        E.copy_sorted(sorted((self.root / "entrada").glob("*.dcm")), self.ct)
        self.vez = 0

    def gravar(self, cads=False, **opcoes):
        """Os nomes e os contornos de cada arquivo gravado."""
        mapas = {"total_v3": {"urinary_bladder": cube(4, 11, 11), "prostate": cube(5, 28, 29), "colon": cube(8, 40, 40)}}
        if cads:
            mapas["cads_556_prostate"] = {"prostate": cube(5, 28, 33), "seminal_vesicle": cube(6, 25, 19)}
        self.vez += 1
        saida = self.root / str(self.vez)
        saida.mkdir()
        writer = OUTPUT.Saida(E, self.ct, saida, "RS_1.dcm", modalidade="CT", tasks=list(mapas), suavizar_mm=1.5)
        writer.full_e_oar(mapas, regioes=self.PELVE, **opcoes)
        return [set(rois(pydicom.dcmread(f))[0]) for f in sorted(saida.glob("*.dcm"))]

    def test_a_regra_num_lugar_so(self):
        todas = {"prostate", "seminal_vesicles", *(n[:-3] for n in SO_POR_PROTOCOLO if n not in ("ProstaticArea_ai", "SeminalVes_ai"))}
        self.assertEqual(S.SO_POR_PROTOCOLO, todas)
        fora = OUTPUT.fora_sem_protocolo
        self.assertEqual(fora(), todas)
        self.assertEqual(fora(["torax", "abdome", "mama"]), todas)
        self.assertEqual(todas - fora(["pelve"]), {"prostate"})
        self.assertEqual(todas - fora(["prostata"]), {"prostate", "seminal_vesicles"})
        self.assertEqual(todas - fora(marcadas=["cads_556_prostate"]), {"prostate", "seminal_vesicles"})
        self.assertEqual(todas - fora(pedidas=["UterusRef", "liver"]), {"UterusRef"})

        self.assertEqual(fora(modo="auto", modalidade="MR"), todas)
        self.assertEqual(fora(modo="perso", modalidade="MR", full=True), todas)
        self.assertFalse(fora(modo="perso", modalidade="MR"))
        nomes = lambda modo: {x["nome"] for x in B.previa_da_entrega(dict(modo=modo, modalidade="MR"))["oar"]["estruturas"]}
        self.assertIn("ProstaticArea_ai", nomes("perso"))
        self.assertNotIn("ProstaticArea_ai", nomes("auto"))

    def test_auto_no_rodar_agora_e_no_vigia(self):
        for esforco in ("maximo", "rapido"):
            nomes, = self.gravar(cads=True, modo="auto", esforco=esforco, reto_jhu=False)
            self.assertFalse(nomes & SO_POR_PROTOCOLO, nomes)
            self.assertIn("Bladder_ai", nomes)

        fonte = (Path(__file__).resolve().parents[1] / "app/radai_watcher.py").read_text(encoding="utf-8")
        self.assertNotIn("pelve_auto", fonte)

    def test_personalizado(self):
        casos = ((dict(protocolos=("pelve",)), {"ProstaticArea_ai"}),
                 (dict(protocolos=("prostata",)), {"ProstaticArea_ai", "SeminalVes_ai"}),
                 (dict(protocolos=("abdome",)), set()), (dict(), set()),
                 (dict(tasks_marcadas=("cads_556_prostate",)), {"ProstaticArea_ai", "SeminalVes_ai"}))
        for opcoes, saem in casos:
            for full in (False, True):
                with self.subTest(opcoes=opcoes, full=full):
                    arquivos = self.gravar(cads=True, anatomia_geral_full=full, **self.PERSO, **opcoes)
                    self.assertEqual(set().union(*arquivos) & SO_POR_PROTOCOLO, saem)

    def test_protocolo_proprio_que_as_lista(self):
        proprio = dict(id="p1", nome="Da estação", modalidade="CT", estruturas=["Bladder_ai", "ProstaticArea_ai", "SeminalVes_ai"],
                       merges=[], derivadas=[], vazias=[], tem_achado=False)
        for full in (False, True):
            for protocolo, saem in ((proprio, {"ProstaticArea_ai", "SeminalVes_ai"}), (dict(proprio, estruturas=["Bladder_ai"]), set())):
                with self.subTest(full=full, estruturas=protocolo["estruturas"]):
                    arquivos = self.gravar(cads=True, protocolo=protocolo, anatomia_geral_full=full, **self.PERSO)
                    self.assertEqual(set().union(*arquivos) & SO_POR_PROTOCOLO, saem)

    def test_a_rede_que_so_servia_a_elas_nao_roda(self):
        for escolha in (dict(modo="auto"), dict(modo="auto", pelve_auto="prostata"), dict(modo="perso", anatomia_geral_full=True)):
            with self.subTest(escolha=escolha):
                self.assertNotIn("cads_556_prostate", motores.pedidos(dict(escolha, modalidade="CT", protocolos=(), tasks={}), self.PELVE))
        for escolha in (dict(protocolos=("prostata",), tasks={}), dict(protocolos=(), tasks={"cads_556_prostate": 1}, tasks_marcadas=("cads_556_prostate",))):
            self.assertIn("cads_556_prostate", motores.pedidos(dict(escolha, modo="perso", modalidade="CT"), self.PELVE))

    def test_a_previa_do_auto_e_do_full(self):
        auto = B.previa_da_entrega(dict(modo="auto", modalidade="CT"))
        self.assertIn("pelo protocolo Próstata ou Pelve Ginecológica", auto["nota"])
        self.assertNotIn("PatientSex", auto["nota"])
        self.assertIn("pelo protocolo Próstata ou Pelve Ginecológica", B.opcoes_da_tela("CT")["modos"][0]["ajuda"])
        self.assertNotIn("Próstata", B.opcoes_da_tela("MR")["modos"][0]["ajuda"])
        for p in (auto, B.previa_da_entrega(tela(anatomia_geral_full=True))):
            nomes = {x["nome"] for x in p["oar"]["estruturas"] + p["oar"]["fora"]}
            self.assertFalse(nomes & SO_POR_PROTOCOLO, nomes & SO_POR_PROTOCOLO)
            self.assertIn("Bladder_ai", nomes)
        self.assertLessEqual({"ProstaticArea_ai", "SeminalVes_ai"}, previa("prostata"))
        self.assertIn("ProstaticArea_ai", previa("pelve"))

    def test_recibo_antigo_do_auto_refaz_o_acabamento(self):
        import radai_cache_tasks as cache
        estado = {"apenas_pos": True, "esperados": {"cads_556_prostate": "x", "cranio_ct": "y"}, "usados": {"cranio_ct": "y"}, "ref": None}
        token = cache._MOTORES.set(estado)
        self.addCleanup(cache._MOTORES.reset, token)
        cache.conferir_refeito(["cranio_ct"])


if __name__ == "__main__":
    unittest.main()
