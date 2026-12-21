"""Rebuild em instalações novas e antigas. Configuração descartável, sem acesso à rede."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import radai_primeiro_uso as pu
import radai_porta


class Rebuild(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg = Path(tmp.name) / "teste.config"
        self.antigo = "TPS_DESTINO=monaco\nENVIO_EXTERNO=0\nPASTA_FAVORITA=Z:\\arquivo\n"
        self.cfg.write_text(self.antigo, encoding="utf8")
        self.app = FastAPI()
        pu.montar(self.app, str(self.cfg))
        for rota in ["/", "/suite", "/forge", "/config", "/lung", "/aceite", "/api/status"]:
            self.app.add_api_route(rota, lambda: {"ok": True})
        self.app.add_api_route("/api/lote/iniciar", lambda: {"ok": True}, methods=["POST"])
        self.c = TestClient(self.app, follow_redirects=False)
        self.addCleanup(self.c.close)

    def salvar(self, nome):
        return self.c.post(pu.ROTA_API, json={"rebuild": {"ativo": True, "clinica": nome}})

    def test_migracao(self):
        self.assertFalse(self.c.get(pu.ROTA_API).json()["feito"])
        for path in ["/", "/suite", "/forge?origem=home", "/config", "/lung"]:
            r = self.c.get(path)
            self.assertEqual(r.status_code, 303, path)
            self.assertTrue(r.headers["location"].startswith("/primeiro-uso?de=/"))
        for path in [pu.ROTA, "/aceite", "/api/status"]:
            self.assertEqual(self.c.get(path).status_code, 200)
        self.assertEqual(self.c.post("/api/lote/iniciar").status_code, 409)

    def test_incompletos(self):
        for payload in ({}, {"pular": True}, {"rebuild": {"ativo": False}}, {"rebuild": []}):
            self.assertEqual(self.c.post(pu.ROTA_API, json=payload).status_code, 400)
        for nome in ("", "   ", ".....", "x\n=y", "A"*61, "<i>", 55):
            self.assertEqual(self.salvar(nome).status_code, 400, repr(nome))
        self.assertEqual(self.cfg.read_text(encoding="utf8"), self.antigo)

    def test_preserva_escolhas(self):
        r = self.salvar(" Clínica  Aurora ")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertNotIn("Clínica", pu.linha_do_registro(r.json()))
        self.assertEqual(self.c.get("/").status_code, 200)
        self.assertEqual(self.c.post("/api/lote/iniciar").status_code, 200)
        d = pu.estado(str(self.cfg))
        self.assertEqual((d["feito"],d["envio"],d["tps"],d["pasta"]), (True,False,"monaco",r"Z:\arquivo"))
        self.assertEqual(d["rebuild"]["titulo"], "Clínica Aurora • In-house rebuild from open-source code")
        self.assertEqual(self.c.post(pu.ROTA_API, json={"rebuild":{"ativo":False}}).status_code, 400)
        with patch.dict(os.environ, RADAI_CONFIG=str(self.cfg)):
            self.assertIn(d["rebuild"]["titulo"], radai_porta.pagina())

    def test_nova_e_reabertura(self):
        self.cfg.write_text("", encoding="utf8")
        self.assertEqual(self.salvar("João Silva").status_code, 200)
        self.assertTrue(pu.estado(str(self.cfg))["feito"])
        self.assertEqual(self.c.get("/forge").status_code, 200)
        self.assertEqual(self.c.post(pu.ROTA_API, json={"pular": True}).status_code, 200)
        self.assertEqual(pu.estado(str(self.cfg))["rebuild"]["clinica"], "João Silva")

    def test_registro_antigo_incompleto(self):
        for valor in ("IN_HOUSE_REBUILD=1\n", "IN_HOUSE_REBUILD=0\nCLINICA_REBUILD=Hospital\n",
                      "IN_HOUSE_REBUILD=1\nCLINICA_REBUILD=---\n"):
            self.cfg.write_text(self.antigo + valor, encoding="utf8")
            self.assertFalse(pu.estado(str(self.cfg))["feito"])


if __name__ == "__main__":
    unittest.main()
