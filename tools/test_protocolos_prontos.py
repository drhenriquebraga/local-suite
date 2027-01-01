"""Protocolos que a suíte deixa prontos na lista da estação: editar, apagar, exportar e resolver a fila antiga."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / "app"
sys.path[:0] = [str(APP), str(Path(__file__).resolve().parent)]
import _cleanup
os.environ["RADAI_CALIB_DIR"] = _cleanup.temporaria("radai_protocolos_prontos_")
import radai_config as config
import radai_sets as sets

PRONTOS = ["exemplo_mama_direita", "exemplo_mama_esquerda", "exemplo_mama_direita_drenagens",
           "exemplo_mama_esquerda_drenagens", "exemplo_neuro_eixo"]


class ProtocolosProntos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.linhas = config.linhas_da_tabela("CT")[0]

    def estacao(self, protocolos=None):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        cfg = Path(pasta.name) / "radai_watcher.config"
        cfg.write_text("", encoding="utf-8")
        if protocolos is not None:
            cfg.with_name(config.NOME_DOS_PROTOCOLOS).write_text(
                json.dumps({"versao": 1, "protocolos": protocolos}), encoding="utf-8")
        return cfg

    def ids(self, cfg):
        return [p["id"] for p in config.ler_protocolos(cfg)]

    def test_estacao_nova_lista_os_exemplos_sem_gravar(self):
        cfg = self.estacao()
        self.assertEqual(self.ids(cfg), PRONTOS)
        self.assertEqual(config.protocolos_proprios("MR", cfg), [])
        self.assertFalse(cfg.with_name(config.NOME_DOS_PROTOCOLOS).exists())
        for p in config.ler_protocolos(cfg):
            self.assertFalse(config.conferir_protocolo(p, self.linhas)[1], p["nome"])
            self.assertFalse(sets.selecao_do_protocolo(p)["recusadas"], p["nome"])

    def test_so_os_exemplos_com_drenagens_pedem_os_niveis_do_seu_lado(self):
        import radai_axila
        por = {p["id"]: p for p in config.protocolos_prontos()}
        self.assertEqual({i: radai_axila.lados_do_protocolo(p) for i, p in por.items()},
                         {**dict.fromkeys(PRONTOS, ()), PRONTOS[2]: ("right",), PRONTOS[3]: ("left",)})
        for sem, com, lado in ((PRONTOS[0], PRONTOS[2], "right"), (PRONTOS[1], PRONTOS[3], "left")):
            self.assertEqual(set(por[com]["estruturas"]) - set(por[sem]["estruturas"]), set(radai_axila.entregas((lado,))))
            self.assertLessEqual(set(por[sem]["estruturas"]), set(por[com]["estruturas"]))

    def test_lista_ja_gravada_fica_como_esta_e_os_novos_aparecem_em_duplicar(self):
        cfg = self.estacao()
        antiga = [p for p in config.ler_protocolos(cfg) if not p["id"].endswith("_drenagens")]
        cfg.with_name(config.NOME_DOS_PROTOCOLOS).write_text(
            json.dumps({"versao": 1, "prontos": True, "protocolos": antiga}), encoding="utf-8")
        self.assertEqual(config.ler_protocolos(cfg), antiga)
        copias = {p["cod"] for p in config.protocolos_padrao_como_proprios()}
        self.assertLessEqual(set(PRONTOS[2:4]), copias)

    def test_editar_e_apagar_valem_como_nos_outros(self):
        cfg = self.estacao()
        p = dict(config.ler_protocolos(cfg)[0], nome="Mama D da clínica", estruturas=["Heart_ai", "Lung_R_ai"])
        self.assertTrue(config.gravar_protocolo(p, self.linhas, cfg)[0])
        self.assertEqual(self.ids(cfg), PRONTOS)
        self.assertEqual(config.ler_protocolos(cfg)[0]["nome"], "Mama D da clínica")
        self.assertEqual(config.ler_protocolos(cfg)[0]["estruturas"], ["Heart_ai", "Lung_R_ai"])
        for i in PRONTOS:
            self.assertTrue(config.apagar_protocolo(i, cfg)[0])
            self.assertNotIn(i, self.ids(cfg))
        self.assertEqual(self.ids(cfg), [], "o que a estação apagou não volta")

    def test_estacao_que_ja_tinha_lista_propria(self):
        meu = {"id": "meu", "nome": "mama direita", "modalidade": "CT", "estruturas": ["Heart_ai"], "merges": []}
        cfg = self.estacao([meu])
        self.assertEqual(self.ids(cfg), ["meu"] + PRONTOS[1:], "o nome que a estação já usa não se repete")
        self.assertTrue(config.apagar_protocolo("meu", cfg)[0])
        self.assertEqual(self.ids(cfg), PRONTOS[1:])

    def test_exportar_leva_e_importar_nao_duplica(self):
        a, b = self.estacao(), self.estacao()
        pacote = config.exportar_personalizadas(a)
        self.assertEqual([p["id"] for p in pacote["secoes"]["protocolos"]], PRONTOS)
        previa = config.transferir_personalizadas({"dados": pacote}, b, {"CT": self.linhas})
        self.assertEqual((previa["novos"], previa["conflitos"], len(previa["iguais"])), ([], [], len(PRONTOS)))

        pacote["secoes"]["protocolos"] = [{"id": "x", "nome": "Outro", "modalidade": "CT",
                                           "estruturas": ["Heart_ai"], "merges": []}]
        revisao = config.transferir_personalizadas({"dados": pacote}, b, {"CT": self.linhas})["revisao"]
        config.transferir_personalizadas({"dados": pacote, "revisao": revisao}, b, {"CT": self.linhas}, aplicar=True)
        self.assertEqual(self.ids(b), PRONTOS + ["x"])

    def test_fila_gravada_na_versao_anterior(self):
        cfg = self.estacao()
        with patch.dict("os.environ", {"RADAI_CONFIG": str(cfg)}):
            for i in PRONTOS:
                self.assertEqual(sets.protocolo_proprio("@suite:" + i, "CT")["id"], i)
            p = dict(config.ler_protocolos(cfg)[0], nome="Minha", estruturas=["Heart_ai"])
            config.gravar_protocolo(p, self.linhas, cfg)
            self.assertEqual(sets.protocolo_proprio("@suite:" + PRONTOS[0], "CT")["nome"], "Minha")
            config.apagar_protocolo(PRONTOS[0], cfg)
            self.assertEqual(sets.protocolo_proprio("@suite:" + PRONTOS[0], "CT")["nome"], "Mama Direita")
            self.assertIsNone(sets.protocolo_proprio(PRONTOS[0], "CT"))

    def test_configuracoes_oferecem_copia_so_do_que_foi_apagado(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import radai_config_estacao as est
        cfg, app = self.estacao(), FastAPI()
        est.montar(app, str(cfg))
        api = TestClient(app)
        def padrao():

            return [p["cod"] for p in api.get("/api/config/protocolos/padrao").json()["protocolos"]
                    if p.get("exemplo") and p["cod"] != "exemplo_poupar_hipocampos"]
        self.assertEqual([p["id"] for p in api.get("/api/config/protocolos").json()["protocolos"]], PRONTOS)
        self.assertEqual(padrao(), [])
        self.assertTrue(api.post("/api/config/protocolos/apagar", json={"id": PRONTOS[-1]}).json()["ok"])
        self.assertEqual(padrao(), PRONTOS[-1:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
