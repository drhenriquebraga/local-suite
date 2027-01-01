"""Perfil pélvico da tela ao RTSTRUCT, com a série artificial e sem rede nenhuma."""
import json
import sys
import tempfile
import types
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _componentes
_componentes.ligar_caminho()
import numpy as np
import pydicom
import engine as E
import radai_batch as B
import radai_pelve as P
import radai_queue_state as Q
import radai_topography as topo
import radai_v9_motores as motores
from make_test_series import escreve_serie
from test_campo import _marcadores_em_disco

FORMA = (30, 128, 128)


def bloco(z, y, x, dz=4, dy=10, dx=10):
    m = np.zeros(FORMA, bool)
    m[z - dz:z + dz, y - dy:y + dy, x - dx:x + dx] = True
    return m


def pela_fila(serie):
    """O pedido como a tela o manda, gravado na fila e lido de volta depois de o app reabrir."""
    pedido, = B._com_escolhas_da_tela({"series": [serie]})
    cartao = {"carga": pedido}
    guardado = {**Q._ao_indice(cartao).get("carga", {}), **Q._ao_arquivo(cartao).get("escolha", {})}
    return {**pedido, **json.loads(json.dumps(guardado))}


def tela(protocolos=(), **mais):
    return dict(dict(modo="perso", modalidade="CT", protocolos=list(protocolos), tasks={}, tasks_marcadas=[]), **mais)


class Fila(unittest.TestCase):
    def setUp(self):
        p = patch.object(P, "disponivel", return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def test_o_perfil_chega_ao_outro_lado(self):
        for cod, perfil in P.PERFIS.items():
            for chaves in ({}, {perfil[2]: 1}):
                with self.subTest(perfil=cod, chaves=chaves):
                    e = B.escolha_da_serie(pela_fila(tela([cod], tasks=chaves)))
                    self.assertEqual(e["pelve_c19"], dict(perfil=cod, avulsa=False))
                    self.assertEqual(e["protocolos"], (perfil[0],))
            e = B.escolha_da_serie(pela_fila(tela([perfil[0]], tasks={perfil[2]: 1})))
            self.assertEqual(e["pelve_c19"], dict(perfil=cod, avulsa=True))
            derivada = tela([cod], personalizado_derivado=True, origem_personalizada=dict(protocolos=[cod]))
            self.assertEqual(B.escolha_da_serie(pela_fila(derivada))["pelve_c19"], dict(perfil=cod, avulsa=False))

    def test_passar_duas_vezes_nao_muda(self):
        uma = pela_fila(tela(["reto_pelve"]))
        self.assertEqual(B.escolha_da_serie(pela_fila(uma))["pelve_c19"], dict(perfil="reto_pelve", avulsa=False))

    def test_trocar_ou_desligar_o_perfil(self):
        reto, loja, pelve = (pela_fila(tela([c])) for c in ("reto_pelve", "loja_prostatica", "pelve"))
        vistas = [Q._projecao_da_escolha(x) for x in (reto, loja, pelve)]
        self.assertNotIn(vistas[0], vistas[1:])
        self.assertNotEqual(vistas[1], vistas[2])
        self.assertNotIn("pelve_c19", B.escolha_da_serie(pela_fila(dict(reto, protocolos=["pelve"], tasks={"lnl_pelvis_reto": 0}))))
        self.assertEqual(B.escolha_da_serie(dict(reto, protocolos=["loja_prostatica"]))["pelve_c19"]["perfil"], "loja_prostatica")
        self.assertNotIn("pelve_c19", B.escolha_da_serie(pela_fila(tela(["pelve"]))))

    def test_o_cartao_da_mesma_serie_troca_de_perfil(self):
        Q.limpar()
        self.addCleanup(Q.limpar)
        for cod in ("reto_pelve", "loja_prostatica"):
            pedido, = B._com_escolhas_da_tela({"series": [tela([cod], uid="PV1", pasta="p")]})
            conta = Q.acrescentar_series([pedido])
        self.assertEqual(conta["atualizadas"], 1)
        cargas = [c["carga"] for c in Q._CARDS if (c.get("carga") or {}).get("uid") == "PV1"]
        self.assertEqual([c["pelve_c19"]["perfil"] for c in cargas], ["loja_prostatica"])
        self.assertEqual(Q.detalhe_publico(cargas[0])["protocolos"], ["loja_prostatica"])

    def test_dois_perfis_sao_recusados(self):
        with self.assertRaisesRegex(ValueError, P.CONFLITO):
            B._com_escolhas_da_tela({"series": [tela(["reto_pelve", "loja_prostatica"])]})

    def test_a_tela_recebe_so_a_frase(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        app = FastAPI()
        B.montar(app)
        r = TestClient(app).post("/api/lote/enfileirar", json={"series": [tela(["reto_pelve", "loja_prostatica"])]})
        self.assertEqual(r.json(), {"erro": P.CONFLITO})

    def test_perfil_sem_o_patch_nao_some(self):
        with patch.object(P, "disponivel", return_value=False):
            e = pela_fila(tela(["reto_pelve"]))
            self.assertEqual(B.escolha_da_serie(e)["pelve_c19"]["perfil"], "reto_pelve")
            self.assertTrue(any(P.INDISPONIVEL in a for a in B.previa_da_entrega(e)["avisos_protocolo"]))

    def test_a_previa_mostra_o_alvo(self):
        for cod in P.PERFIS:
            previa = B.previa_da_entrega(pela_fila(tela([cod])))
            nomes = [x["nome"] for x in previa["oar"]["estruturas"]]
            self.assertEqual([n for n in nomes if n in P._NOMES], list(P.entregas(cod)))
            self.assertEqual("ProstaticArea_ai" in nomes, cod in ("prostata_pelve", "reto_pelve"), cod)


class Serie(unittest.TestCase):
    """Uma volta inteira de `_uma_serie`, com as redes trocadas por máscaras prontas."""
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = str(Path(pasta.name) / "serie")
        self.uid = escreve_serie(self.pasta, "PAC_PELVE", datetime(2026, 12, 1), FORMA[0])
        self.marcadores = _marcadores_em_disco()
        self.pedidos = []
        self.notas = {}
        self.memoria = {}

    def rodar(self, serie, pelve, base=None, disponivel=True):
        """pelve recebe (pedido, motivos) e devolve as máscaras, como radai_pelve_exec.processar."""
        def processar(ref, cruas, pedido, *resto, memoria=None, motivos=None, notas=None, avisos=None):
            self.pedidos.append(dict(pedido))
            notas.update(self.notas)
            memoria.update(self.memoria)
            return pelve(pedido, motivos)
        base = base or {"urinary_bladder": bloco(12, 60, 64)}
        rotulos = np.zeros(FORMA, np.uint8)
        for i, m in enumerate(base.values(), 1):
            rotulos[m] = i
        def rede(ref, tarefa, cruas=None, **k):

            if tarefa == "total_v3" and cruas is not None:
                cruas[tarefa] = E.MasksCruas(rotulos.copy(), dict(enumerate(base, 1)))
            return dict(base)
        anatomia = {"regioes": ("abdome", "pelve"), "laudo": [], "coracao_cm3": None, "pescoco": (False, "")}
        s = dict(pela_fila(dict(serie, uid=self.uid, pasta=self.pasta, pid="PAC_PELVE", curto=self.uid[-8:],
                                date="20261201")), substituir=True)
        with patch.dict(sys.modules, radai_pelve_exec=types.SimpleNamespace(processar=processar)), \
                patch.object(P, "disponivel", return_value=disponivel), \
                patch("radai_archive._livre_gb", return_value=100.0), \
                patch.object(E, "run_ts_task", side_effect=rede), \
                patch.object(E, "base_eleita", return_value=None), \
                patch.object(topo, "anatomia_da_base", return_value=anatomia), \
                patch.object(B, "tasks_depois_da_base", return_value=[]), \
                patch.object(motores, "executar_selecao", return_value=()):
            r = B._uma_serie(s, False, ["total_v3"], "cpu", None, 600, 600, None, self.marcadores, "BATERIA", 3600, 1.5)
        self.assertFalse(r.get("erro"), r.get("erro"))
        arquivos = [pydicom.dcmread(f) for f in sorted(Path(self.pasta).glob("RS_RadAI_*.dcm"))]
        rois = [{str(x.ROIName) for x in a.StructureSetROISequence} for a in arquivos]
        self.notas_no_arquivo, self.cores_no_arquivo, self.cortes_no_arquivo = {}, {}, {}
        for a in arquivos:
            nome = {x.ROINumber: str(x.ROIName) for x in a.StructureSetROISequence}
            for x in a.ROIContourSequence:
                self.cores_no_arquivo[nome[x.ReferencedROINumber]] = [int(v) for v in x.ROIDisplayColor]
                self.cortes_no_arquivo[nome[x.ReferencedROINumber]] = {float(c.ContourData[2]) for c in x.ContourSequence}
            for x in a.RTROIObservationsSequence:
                self.notas_no_arquivo[nome[x.ReferencedROINumber]] = str(x.get("ROIObservationDescription", ""))
        return r, self.marcadores["read_marker"](self.pasta, self.uid, "done"), rois

    @staticmethod
    def inteiro(pedido, motivos):
        nos = bloco(12, 80, 64, 6, 18, 18)
        partes = np.zeros(FORMA, np.uint8)
        for i in range(9):
            partes[:, 62 + i // 3 * 12:74 + i // 3 * 12, 46 + i % 3 * 12:58 + i % 3 * 12] = i + 1
        alvo = bloco(12, 80, 64, 4, 6, 6)
        return P.estruturas(pedido["perfil"], avulsa=False, primario_confiavel=True, cadeias=nos, uniao=nos | alvo,
                            primario=alvo, separadas=np.where(nos, partes, 0))

    def test_o_reto_escolhido_na_tela_sai_no_arquivo(self):
        r, pronta, rois = self.rodar(tela(["reto_pelve"]), self.inteiro)
        self.assertEqual([p["perfil"] for p in self.pedidos], ["reto_pelve"])
        self.assertLessEqual(set(P.entregas("reto_pelve")), rois[0])
        self.assertEqual(pronta["protocolos"], ["reto_pelve"])
        self.assertFalse(r.get("faltou") or r.get("tasks_falharam"))

        self.assertEqual(B.pos_refazivel(dict(pronta, modo="auto"))["motivo"], P.SEM_CACHE)

    def test_as_arterias_e_as_veias_saem_somadas_com_as_drenagens(self):
        base = {"urinary_bladder": bloco(12, 60, 64), "aorta": bloco(25, 90, 60, 4, 4, 4), "inferior_vena_cava": bloco(25, 90, 72, 4, 4, 4),
                **{"iliac_%s_%s" % (v, l): bloco(15, 84 + dy, 64 + sinal * 22, 7, 3, 3)
                   for v, dy in (("artery", 0), ("vena", 8)) for l, sinal in (("left", 1), ("right", -1))}}
        vasos = {"GreatArteries_ai": [255, 0, 0], "GreatVeins_ai": [0, 64, 255]}
        for cod, saem in (("loja_sem_drenagens", False), ("prostata_pelve", True), ("reto_pelve", True)):
            with self.subTest(perfil=cod):
                _, _, rois = self.rodar(tela([cod]), self.inteiro, base)
                self.assertEqual({n: c for n, c in self.cores_no_arquivo.items() if n in vasos}, vasos if saem else {})
                soltos = {E.nome_clinico(k) for k in base if k != "urinary_bladder"}
                self.assertFalse(rois[0] & soltos)

        sem, self.memoria = self.cortes_no_arquivo, {"Artérias femorais": {"iliac_artery_left": bloco(5, 84, 86, 3, 3, 3)}}
        _, _, rois = self.rodar(tela(["reto_pelve"]), self.inteiro, base)
        self.assertEqual(self.cortes_no_arquivo["GreatVeins_ai"], sem["GreatVeins_ai"])
        self.assertLess(sem["GreatArteries_ai"], self.cortes_no_arquivo["GreatArteries_ai"])
        self.assertIn("seguida pela imagem", self.notas_no_arquivo["GreatArteries_ai"])
        self.assertFalse(rois[0] & soltos)

    def test_a_conferencia_do_reto_sabe_do_protocolo_e_do_utero(self):
        import json
        import radai_pos_filho
        inteira, vistos = radai_pos_filho.executar, []

        def espia(saida, cruas, *a, **k):

            with tempfile.TemporaryDirectory() as pasta:
                ida, volta = radai_pos_filho.Mapas(pasta), radai_pos_filho.Mapas(pasta)
                dado = json.loads(json.dumps(ida.preparar(k["conferir_reto"])))
                ida.gravar()
                lido = volta.ler(dado)
                vistos.append((lido["tumor"], lido["utero"].cheia().copy() if "utero" in lido else None))
                del lido, volta
            return inteira(saida, cruas, *a, **k)
        utero = bloco(12, 70, 64)
        for cod, confirmado in (("reto_pelve", True), ("reto_pelve", False), ("loja_prostatica", False)):
            self.memoria = {"Reto no útero": utero} if confirmado else {}
            with self.subTest(perfil=cod, utero=confirmado), patch.object(radai_pos_filho, "executar", espia):
                vistos.clear()
                self.rodar(tela([cod]), self.inteiro)
                self.assertEqual([v[0] for v in vistos], [cod == "reto_pelve"])
                np.testing.assert_array_equal(vistos[0][1] if confirmado else utero, utero)
                self.assertEqual(vistos[0][1] is None, not confirmado)

    def test_o_que_nao_saiu_fica_dito(self):
        def so_o_mesorreto(pedido, motivos):
            motivos.append("Cadeias sem separação confiável. Segue só o mesorreto.")
            return {"Mesorectum_ai": bloco(12, 80, 64)}
        r, pronta, rois = self.rodar(tela(["reto_pelve"], oar_fora=["LN_Presacral"]), so_o_mesorreto)
        self.assertIn("Mesorectum_ai", rois[0])
        faltou = [x["estrutura"] for x in r["faltou"]]
        self.assertEqual(faltou, [n for n in P.entregas("reto_pelve") if n not in ("Mesorectum_ai", "LN_Presacral_ai")])
        self.assertIn("Cadeias sem separação", r["tasks_falharam"][0]["erro"])
        self.assertEqual([x["estrutura"] for x in pronta["faltou"]], faltou)
        cartao = Q._aplicar_desfecho({"estado": Q.Q.RODANDO, "tipo": Q.Q.SERIE}, "feito", faltou=faltou)
        self.assertEqual(cartao["estado"], Q.Q.PARCIAL)

    def test_alvo_cortado_fica_parcial_e_leva_a_nota(self):
        self.notas = {n: P.INCOMPLETA + "inferior." for n in ("ProstateBed_ai", "BED_UNION_ai")}
        self.notas["LN_IliacExt_R_ai"] = P.VASO_ESTIMADO
        r, pronta, rois = self.rodar(tela(["loja_prostatica"]), self.inteiro)
        self.assertLessEqual(set(P.entregas("loja_prostatica")), rois[0])
        self.assertEqual([x["estrutura"] for x in pronta["faltou"]], ["BED_UNION_ai (incompleta)", "ProstateBed_ai (incompleta)"])
        self.assertIn("campo termina antes", self.notas_no_arquivo["ProstateBed_ai"])
        self.assertIn("conferir ali", self.notas_no_arquivo["LN_IliacExt_R_ai"])
        self.assertNotIn("conferir ali", self.notas_no_arquivo["LN_IliacExt_L_ai"])

    def test_a_drenagem_marcada_soma_se_ao_protocolo_proprio(self):
        """O protocolo da estação não tem linfonodos pélvicos, ou tem um só, e a pessoa marca as drenagens na tela."""
        prometidas = set(P.entregas("prostata_pelve", True))
        for estruturas in (["Bladder_ai"], ["Bladder_ai", "LN_Obturat_L_ai"]):
            proprio = dict(id="p1", nome="Da estação", modalidade="CT", estruturas=estruturas, merges=[], derivadas=[], vazias=[], tem_achado=False)
            pedido = tela(protocolo_proprio="p1", personalizado_derivado=True, origem_personalizada=dict(protocolo_proprio="p1"),
                          tasks={"lnl_pelvis_m": 1}, tasks_marcadas=["lnl_pelvis_m"])
            with self.subTest(estruturas=estruturas), patch.object(B, "protocolo_proprio_da_escolha", return_value=proprio), \
                    patch.object(P, "disponivel", return_value=True):
                previa = [x["nome"] for x in B.previa_da_entrega(pela_fila(pedido))["oar"]["estruturas"]]
                self.assertEqual(len(previa), len(set(previa)), "nenhuma estrutura repetida na prévia")
                self.assertLessEqual(prometidas, set(previa))
                r, _, rois = self.rodar(pedido, lambda p, m: self.inteiro(dict(p, perfil=p["perfil"] or "prostata_pelve"), m))
                self.assertLessEqual({"Bladder_ai", *prometidas}, rois[0])
                self.assertFalse(r.get("faltou"))

                _, _, rois = self.rodar(dict(pedido, oar_fora=["LN_Presacral"]), lambda p, m: self.inteiro(dict(p, perfil=p["perfil"] or "prostata_pelve"), m))
                self.assertNotIn("LN_Presacral_ai", rois[0])

    def test_o_protocolo_proprio_sozinho_so_traz_o_que_lista(self):
        proprio = dict(id="p1", nome="Da estação", modalidade="CT", estruturas=["Bladder_ai", "LN_Obturat_L_ai"], merges=[], derivadas=[], vazias=[],
                       tem_achado=False)
        with patch.object(B, "protocolo_proprio_da_escolha", return_value=proprio):
            _, _, rois = self.rodar(tela(protocolo_proprio="p1"), lambda p, m: self.inteiro(dict(p, perfil="prostata_pelve"), m))
        self.assertEqual({n for n in rois[0] if n in P._NOMES}, {"LN_Obturat_L_ai"})

    def test_study_automatico_diz_as_cadeias_que_faltam(self):
        def so_os_linfonodos(pedido, motivos):
            motivos.append("Cadeias sem separação confiável. Segue só a união.")
            return {"LNL_PELVIS_ai": bloco(12, 80, 64, 6, 18, 18)}
        with patch.object(topo, "rotear_pelve_auto", side_effect=lambda esc, *resto: dict(esc, pelve_auto="prostata")):
            r, pronta, rois = self.rodar(dict(modo="auto", modalidade="CT", protocolos=[]), so_os_linfonodos)
        self.assertEqual([p.get("auto") for p in self.pedidos], ["prostata"])
        self.assertIn("LNL_PELVIS_ai", rois[0])
        self.assertEqual([x["estrutura"] for x in pronta["faltou"]], list(P.CADEIAS))
        self.assertIn("Cadeias sem separação", r["tasks_falharam"][0]["erro"])

    def test_sem_o_patch_a_falta_aparece(self):
        def recusa(pedido, motivos):
            raise ValueError(P.INDISPONIVEL)
        r, _, rois = self.rodar(tela(["loja_prostatica"]), recusa, disponivel=False)
        self.assertEqual([x["estrutura"] for x in r["faltou"]], list(P.entregas("loja_prostatica")))
        self.assertIn("Bladder_ai", rois[0])

    def test_loja_sem_prostata_no_study_e_no_full(self):
        base = {"urinary_bladder": bloco(20, 60, 64), "prostate": bloco(10, 60, 64),
                "seminal_vesicles": bloco(14, 78, 64, 3, 5, 12)}
        for full in (False, True):
            for cod, sai in (("loja_prostatica", False), ("prostata_pelve", True)):
                with self.subTest(perfil=cod, full=full):
                    _, _, rois = self.rodar(tela([cod], anatomia_geral_full=full), self.inteiro, base)
                    self.assertEqual(len(rois), 1 + full)
                    for nomes in rois:
                        self.assertIn(P.entregas(cod)[0], nomes)
                        self.assertEqual("ProstaticArea_ai" in nomes, sai, sorted(nomes))
                        self.assertTrue(sai or not any(n.startswith("SeminalVes") for n in nomes))


if __name__ == "__main__":
    unittest.main()
