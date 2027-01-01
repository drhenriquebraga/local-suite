"""Protocolos de fábrica, migração e saídas pessoais com máscaras artificiais."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pydicom

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import engine
import radai_config as cfg
import radai_sets as sets
import radai_pelve as pelve
import radai_output as out
import radai_hnlnl as hn
import radai_batch as batch
import test_hn_study_protocol as sintetico


def pessoal(*nomes):
    return dict(id="meu", nome="Meu", modalidade="CT", estruturas=list(nomes), merges=[])


class CatalogoPessoal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.linhas = cfg.estruturas_por_modalidade()
        cls.copias = {p["cod"]: p for p in cfg.protocolos_padrao_como_proprios()}

    def test_copias_completas(self):
        for cod, n in dict(cabeca_pescoco=65, cabeca_pescoco_simples=53, cranio=17, sbrt_figado=41,
                           abdome=36, coluna_rm=27, mama=17, exemplo_neuro_eixo=40,
                           exemplo_mama_esquerda=16, exemplo_mama_direita=15,
                           exemplo_mama_esquerda_drenagens=22, exemplo_mama_direita_drenagens=21).items():
            with self.subTest(cod=cod):
                p = self.copias[cod]
                q, erros = cfg.conferir_protocolo(p, self.linhas[p["modalidade"]])
                self.assertFalse(erros)
                r = sets.selecao_do_protocolo(q)
                self.assertFalse(r["recusadas"])
                self.assertEqual(len(r["chaves"]), n)
        self.assertIn("vertebrae_mr", sets.tasks_do_protocolo(self.copias["coluna_rm"]))
        self.assertIn("liver_segments", sets.tasks_do_protocolo(self.copias["abdome"]))
        self.assertIn("cads_556_prostate", sets.tasks_do_protocolo(pessoal("ProstaticArea_ai")))
        for nome in ("PRV_DA_ai","Ventricle_L_ai","Ventricle_R_ai","Myocardium_ai"):
            self.assertIn("trunk_cavities", sets.tasks_do_protocolo(pessoal(nome)))
        self.assertNotIn("LNL_UNION_ai", [l["nome_padrao"] for l in self.linhas["CT"]])
        self.assertFalse(set(hn.NOMES_STUDY) & {l["nome_padrao"] for l in self.linhas["MR"]})

    def test_catalogo_sem_colisoes_e_exemplos_por_lado(self):
        for mod, linhas in self.linhas.items():
            nomes = [l["nome_padrao"] for l in linhas if l["protocolo"]]
            self.assertEqual(len(nomes),len(set(nomes)))
            chaves, achados, recusas, _, _ = sets._resolver(nomes, mod)
            self.assertFalse(recusas)
            self.assertEqual(len(nomes), len(chaves)+len(achados))
        self.assertEqual({cod for cod,p in self.copias.items() if p.get("exemplo")},
                         {"exemplo_mama_direita","exemplo_mama_esquerda","exemplo_mama_direita_drenagens",
                          "exemplo_mama_esquerda_drenagens","exemplo_neuro_eixo","exemplo_poupar_hipocampos"})
        mama = set(self.copias["mama"]["estruturas"])
        extras = {"Ventricle_L_ai","PRV_DA_ai"}
        self.assertNotIn("Ventricle_R_ai", mama)
        self.assertTrue(extras | {"Liver_ai","Spleen_ai","Esophagus_ai","Stomach_ai"} <= mama)
        self.assertEqual(set(self.copias["exemplo_mama_direita"]["estruturas"]),
                         mama - {"Ventricle_L_ai","Spleen_ai"})
        self.assertEqual(set(self.copias["exemplo_mama_esquerda"]["estruturas"]),mama - {"Liver_ai"})
        for cod, p in self.copias.items():
            if p["modalidade"] == "CT" and "Heart_ai" in p["estruturas"]:
                self.assertIn("PRV_DA_ai", p["estruturas"], cod)

    def test_copias_reproduzem_previa_da_fabrica(self):
        for cod, p in self.copias.items():
            if p.get("exemplo") or cod in pelve.PERFIS:
                continue
            with self.subTest(cod=cod):
                pedido = dict(modo="perso",modalidade=p["modalidade"])
                original = batch.previa_da_entrega(dict(pedido,protocolos=[cod]))
                with patch.object(sets,"protocolo_proprio",return_value=dict(p,id="meu")):
                    copia = batch.previa_da_entrega(dict(pedido,protocolo_proprio="meu"))
                self.assertEqual({x["nome"] for x in original["oar"]["estruturas"]},
                                 {x["nome"] for x in copia["oar"]["estruturas"]})

    def test_migracao_e_releitura(self):
        p = pessoal("Brain_ai","LNL_Union_ai","Lvl_Ia_ai")
        p["merges"] = [{"nome":"ComBrain", "de":["Brain_ai","LNL_UNION_ai"]}]
        p["derivadas"] = [dict(nome="Anel", forma="anel", origem="LNL_UNION_ai", de_mm=1, ate_mm=3)]
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp)/"config.txt"
            caminho = config.with_name(cfg.NOME_DOS_PROTOCOLOS)
            anterior = json.dumps({"protocolos":[p]}).encode()
            caminho.write_bytes(anterior)
            cfg.migrar_protocolos(str(config))
            nova = caminho.read_bytes()
            cfg.migrar_protocolos(str(config))
            self.assertEqual(nova, caminho.read_bytes())
            self.assertEqual([x.read_bytes() for x in Path(tmp).glob("*.bak")], [anterior])
            novo = cfg.ler_protocolos(str(config))[0]
            self.assertEqual(novo["estruturas"], ["Brain_ai",*hn.NOMES_STUDY])
            self.assertEqual(novo["merges"][0]["de"], novo["estruturas"])
            q, erros = cfg.conferir_protocolo(novo, self.linhas["CT"])
            self.assertFalse(erros)
            self.assertEqual(sets.selecao_do_protocolo(q)["unioes"][1]["de"],list(hn.NIVEIS_STUDY))
            self.assertIn("hnlnl",sets.motores_do_protocolo(q))
            self.assertEqual(cfg._protocolos_do_pacote([p])[0], novo)

    def test_transferencia_de_estacao_antiga_e_reexportacao(self):
        p = pessoal("LNL_UNION_ai", "ProstateSV_ai", "UterusRef_ai")
        p["derivadas"] = [dict(nome="Anel", forma="anel", origem="LNL_UNION_ai", de_mm=1, ate_mm=3)]
        with tempfile.TemporaryDirectory() as tmp:
            doc = cfg.exportar_personalizadas(str(Path(tmp)/"config.txt"))
            doc["secoes"]["protocolos"] = [p]
            doc["secoes"]["nomes"].update(nomes={"Lvl_II_L_ai":"NivelIIe", "LNL_UNION_ai":"Antiga"},
                cores={"Lvl_II_L_ai":[12,78,102], "LNL_UNION_ai":[107,97,87]})
            for estacao in ("A", "B"):
                pasta = Path(tmp)/estacao
                pasta.mkdir()
                config = str(pasta/"config.txt")
                pedido = dict(dados=doc)
                previa = cfg.transferir_personalizadas(pedido, config, self.linhas)
                pedido["revisao"] = previa["revisao"]
                resultado = cfg.transferir_personalizadas(pedido, config, self.linhas, aplicar=True)
                self.assertEqual(resultado["adicionados"], 1)
                doc = cfg.exportar_personalizadas(config)
                nomes = doc["secoes"]["nomes"]
                self.assertEqual(nomes["cores"], {"Lvl_II_L_ai":[12,78,102]})
                self.assertEqual(nomes["nomes"], {"Lvl_II_L_ai":"NivelIIe"})
                q = doc["secoes"]["protocolos"][-1]
                self.assertEqual(q["estruturas"], [*hn.NOMES_STUDY,"ProstateSV_ai","UterusRef_ai"])
                self.assertEqual(sets.selecao_do_protocolo(q)["unioes"][0]["de"],list(hn.NIVEIS_STUDY))

    def test_sem_comandos_em_uniao(self):
        p = pessoal("Liver_ai")
        p["merges"] = [{"nome":"Outra", "de":["Liver_ai","ACHADO:liver_lesions"]}]
        self.assertIn("uniao:0",cfg.conferir_protocolo(p,self.linhas["CT"])[1])
        self.assertFalse(sets.selecao_do_protocolo(p)["unioes"])

    def test_previa_full_nao_altera_study(self):
        for mod, nome in (("CT","Liver_ai"),("CT","Rectum_ai"),("MR","SpinalCord_ai")):
            p = dict(pessoal(nome), modalidade=mod)
            with patch.object(sets, "protocolo_proprio", return_value=p):
                for full in (False, True):
                    r = batch.previa_da_entrega(dict(modo="perso", modalidade=mod,
                        protocolo_proprio=p["id"], anatomia_geral_full=full))
                    self.assertEqual([e["nome"] for e in r["oar"]["estruturas"]],[nome])
                    self.assertFalse(r["complementos_previstos"]["prv_da"])
                    self.assertEqual(r["complementos_previstos"]["jhu_rectum"], nome=="Rectum_ai")

    def test_pelve_dupla_e_ausente(self):
        nomes = [k+"_ai" for k in pelve.CHAVES_PESSOAIS]
        self.assertEqual(len(set(nomes)), 23)
        self.assertTrue(all(len(k)<=16 for k in nomes))
        p = pessoal(*nomes, "Brain_ai")

        self.assertEqual([x["perfil"] for x in pelve.pedidos_pessoais(p)], list(pelve.PERFIS))
        self.assertTrue(set(pelve.CADEIAS) <= set(pelve.pedidos_pessoais(p)[0]["destinos"]))
        with patch.object(sets,"protocolo_proprio",return_value=p),patch.object(pelve,"disponivel",return_value=False):
            r = batch.previa_da_entrega(dict(modo="perso",modalidade="CT",protocolo_proprio="meu"))
            self.assertTrue(r["avisos_protocolo"])
            self.assertEqual([x["chave"] for x in r["oar"]["estruturas"]],["brain"])
            self.assertEqual(len([l for l in cfg.linhas_da_tabela("CT")[0] if l.get("bloqueio") and l["nome_padrao"] in nomes]),23)
        self.assertEqual(set(cfg.conferir_protocolo(p, self.linhas["CT"])[0]["estruturas"]),set(p["estruturas"]))

    def test_dicom_copia_e_selecao(self):
        fixture = sintetico.HeadNeckStudy
        fixture.setUpClass()
        self.addCleanup(fixture.tearDownClass)
        def gravar(p, extras=None):
            with tempfile.TemporaryDirectory() as tmp:
                w = out.Saida(engine,fixture.input,Path(tmp),"RS_teste.dcm",modalidade="CT",
                              tasks=list(fixture.crude),suavizar_mm=0)
                r = w.full_e_oar(fixture.crude,cervicais=fixture.levels,modo="perso",
                                 protocolo=p,regioes=("cabeca_pescoco",),prv_da=False,extras=extras)
                return sintetico.rois(pydicom.dcmread(r["oar"]))[0]
        self.assertEqual(gravar(pessoal("Lvl_II_L_ai")),{"Lvl_II_L_ai"})
        self.assertEqual(gravar(pessoal(*hn.NOMES_STUDY)),set(hn.NOMES_STUDY))
        p = pessoal(*hn.NOMES_STUDY)
        p["derivadas"] = [dict(nome="Anel", forma="anel", origem=hn.ORIGEM_LEGADA, de_mm=1, ate_mm=3)]
        self.assertEqual(gravar(p), set(hn.NOMES_STUDY) | {"Anel"})
        nomes = [k+"_ai" for k in pelve.CHAVES_PESSOAIS]
        extras = None
        for j,n in enumerate(nomes):
            extras=pelve.juntar(extras,{n:np.asarray(sintetico.cube(5, 15+j%8*4, 18+j//8*8),dtype=bool)})
        self.assertEqual(gravar(pessoal(*nomes),extras),set(nomes))
        self.assertEqual(gravar(pessoal("LNL_PELVIS_M_ai"),extras),{"LNL_PELVIS_M_ai"})


if __name__ == "__main__":
    unittest.main()
