"""A anatomia guardada de cada TC: o que um projeto faz aparece pronto no seguinte, e o trabalho do médico nunca cede para o automático."""
import sys
sys.stdout.reconfigure(encoding="utf-8")

import csv
import json
import os
import shutil
import subprocess
import tempfile
import time
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

import nibabel as nib
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_forge_bancada as T
from forge_integridade import Conflito
import forge_anatomia as A
import forge_exportar as X
import forge_servidor as S

AFF = np.diag([*T.SP, 1.0])
MENOR = T.bloco((22, 38), (12, 24), (10, 30))


def nii(arr, destino):
    destino.parent.mkdir(parents=True, exist_ok=True)
    nib.save(nib.Nifti1Image(np.asarray(arr, np.uint8), AFF), str(destino))
    return destino


def ler(arq):
    return np.asarray(nib.load(str(arq)).dataobj) > 0


class OndeCopiar(unittest.TestCase):
    """A cópia dos desenhos não depende de por qual atalho a Forja foi aberta."""

    def abrir(self, config, ao_lado):
        with tempfile.TemporaryDirectory() as t:
            dados, caminho = Path(t) / "dados", Path(t) / "forge.json"
            dados.mkdir()
            caminho.write_text(json.dumps(dict(dados_forge=str(dados), **config)), encoding="utf-8")
            if ao_lado is not None:
                (dados / "nuvem.json").write_text(ao_lado, encoding="utf-8")
            with patch.dict(os.environ):
                os.environ.pop("FORGE_DADOS", None)
                return S.carregar_config(caminho)["nuvem"]

    def test_vale_a_pasta_escrita_ao_lado_dos_dados(self):
        self.assertEqual(self.abrir({}, json.dumps({"pasta": "X:/THE FORGE"})), "X:/THE FORGE")

    def test_a_configuracao_de_quem_abriu_ganha(self):
        self.assertEqual(self.abrir({"nuvem": "Y:/OUTRA"}, json.dumps({"pasta": "X:/THE FORGE"})), "Y:/OUTRA")

    def test_sem_o_arquivo_ou_com_ele_estragado_nao_copia(self):
        for texto in (None, "", "{", "[]", json.dumps({"pasta": 3}), json.dumps({"outra": "X:/"})):
            with self.subTest(texto=texto):
                self.assertEqual(self.abrir({}, texto), "")


class Base(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.raiz = Path(self._t.name).resolve()
        self.forge, self.pid, (self.ctv, self.outra), self.casos, self.pasta = T.montar(self.raiz)

    def salvar(self, pid, cid, eid, m, status="revisado", **mais):
        aberto = self.forge.abrir_caso(pid, cid, eid)
        return self.forge.salvar(pid, cid, S.para_tela(m[aberto["corte"]].astype(np.uint8)), status, T.da_tela(aberto, eid), eid, **mais)

    def projeto(self, *nomes, casos=("t1",), **mais):
        pid = self.forge.criar_projeto(dict(nome="Seguinte", casos=[dict(id=t, acervo="A") for t in casos], estruturas=[dict(nome=n) for n in nomes], **mais))["id"]
        proj = self.forge.projeto(pid)
        return pid, {c["original"]: c["id"] for c in proj["casos"]}, [e["id"] for e in proj["estruturas"]]


class Entre(Base):
    def test_a_revisao_de_um_projeto_e_a_partida_do_seguinte(self):
        self.assertNotIn("anatomia", self.salvar(self.pid, self.casos["t1"], self.ctv, MENOR))
        pid, casos, (ctv, nova) = self.projeto("CTV", "Nova")
        e = self.forge.abrir_caso(pid, casos["t1"], ctv)
        np.testing.assert_array_equal(e["carregada"], MENOR)
        self.assertEqual(e["meta"]["partida"]["arquivo"], "guardada/guardada_ctv.nii.gz")
        self.assertRegex(e["meta"]["autoria"]["desenho"], r"revisada por Teste, \d\d/\d\d/\d{4}, projeto Alvo de teste")
        self.assertEqual(self.forge.estados_dos_casos(self.forge.projeto(pid), self.forge.projeto(pid)["casos"])[0]["estruturas"][ctv]["estado"], "rascunho_ia")
        self.assertIsNone(self.forge.abrir_caso(pid, casos["t1"], nova)["carregada"])

    def test_o_que_o_projeto_nao_tem_aparece_como_camada_e_serve_nas_operacoes(self):
        self.salvar(self.pid, self.casos["t1"], self.ctv, MENOR)
        pid, casos, (nova,) = self.projeto("Nova")
        aberto = self.forge.abrir_caso(pid, casos["t1"], nova)
        g = next(g for g in aberto["meta"]["guardadas"] if g["id"] == "guardada:ctv")
        self.assertEqual((g["nome"], g["ml"]), ("CTV", round(MENOR.sum() * 2 / 1000, 2)))
        np.testing.assert_array_equal(self.forge.camada_do_caso(aberto, "guardada:ctv"), MENOR[aberto["corte"]])
        m = self.forge.aplicar_passo(aberto, T.ALVO[aberto["corte"]], dict(operacao="retirar", estrutura="guardada:ctv", margem_mm=2))
        np.testing.assert_array_equal(m, (T.ALVO & ~T.B.expandir(MENOR, T.SP, 2))[aberto["corte"]])
        self.assertIsNone(self.forge.camada_do_caso(aberto, "guardada:nao_existe"))

    def test_o_orgao_de_mesmo_nome_e_a_partida_quando_ninguem_desenhou(self):
        pid, casos, (reto,) = self.projeto("Reto")
        np.testing.assert_array_equal(self.forge.abrir_caso(pid, casos["t1"], reto)["carregada"], T.RETO)

    def test_quem_ja_desenhou_no_projeto_nao_perde_para_o_guardado(self):
        pid, casos, (ctv,) = self.projeto("CTV")
        self.salvar(pid, casos["t1"], ctv, T.RETO, "rascunho")
        self.salvar(self.pid, self.casos["t1"], self.ctv, MENOR)
        self.forge.trazer_guardadas(pid, [casos["t1"]])
        np.testing.assert_array_equal(self.forge.abrir_caso(pid, casos["t1"], ctv)["carregada"], T.RETO)

    def test_a_receita_repetida_aqui_vale_mais_que_a_revisao_de_outro_projeto(self):
        pid, casos, (ctv,) = self.projeto("CTV", casos=("t1", "t2"))
        self.salvar(self.pid, self.casos["t2"], self.ctv, MENOR)
        self.forge.trazer_guardadas(pid, list(casos.values()))
        r = self.forge.aplicar_receita(pid, dict(estrutura=ctv, origem=casos["t1"], do_zero=False, casos=[casos["t2"]], passos=[dict(op="operacao", operacao="margem", margem_mm=2)]))
        self.assertEqual(r["feitos"], [casos["t2"]])
        np.testing.assert_array_equal(self.forge.abrir_caso(pid, casos["t2"], ctv)["carregada"], T.B.expandir(MENOR, T.SP, 2))

    def test_a_falha_ao_guardar_nao_perde_o_desenho_e_e_dita(self):
        for erro in (OSError("disco cheio"), Conflito("ocupado")):
            with patch.object(A, "guardar", side_effect=erro):
                r = self.salvar(self.pid, self.casos["t1"], self.ctv, MENOR)
            self.assertTrue(r["ok"])
            self.assertIn(str(erro), r["anatomia"])
        np.testing.assert_array_equal(self.forge.abrir_caso(self.pid, self.casos["t1"], self.ctv)["carregada"], MENOR)

    def test_pela_rede(self):
        self.salvar(self.pid, self.casos["t1"], self.ctv, MENOR)
        pid, casos, (nova,) = self.projeto("Nova")
        srv = S.abrir_servidor(0, S.criar_handler(self.forge))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_address[1]}/api/"
        ler_url = lambda u: urllib.request.urlopen(base + u, timeout=20).read()
        meta = json.loads(ler_url(f"caso/{pid}/{casos['t1']}/meta?estrutura={nova}"))
        self.assertEqual(meta["aviso"], "")
        b = np.frombuffer(ler_url(f"caso/{pid}/{casos['t1']}/guardada?estrutura={nova}&camada=guardada:ctv"), np.uint8).reshape(meta["forma"][::-1]).transpose(2, 1, 0)
        self.assertEqual(int(b.sum()), int(MENOR.sum()))
        with self.assertRaises(urllib.error.HTTPError):
            ler_url(f"caso/{pid}/{casos['t1']}/guardada?estrutura={nova}&camada=guardada:nada")


class Ordem(Base):
    def guardar(self, m, estado, projeto="p", em="2026-12-01T10:00:00", nome="Alvo", **mais):
        arq = nii(m, self.raiz / "solta.nii.gz")
        A.guardar(self.raiz, "A", "t1", arq, nome=nome, estado=estado, projeto=projeto, volume_ml=round(float(m.sum()) * 2 / 1000, 2), em=em, revisor="Teste", **mais)
        return A.ler(self.raiz, "A", "t1")["estruturas"][S.slug(nome)]

    def vale(self):
        return ler(A.pasta_da_tc(self.raiz, "A", "t1") / "alvo.nii.gz")

    def test_o_automatico_e_o_rascunho_nunca_tiram_a_revisao(self):
        self.guardar(T.ALVO, "automatica")
        self.guardar(MENOR, "revisada")
        self.guardar(T.RETO, "automatica", em="2026-12-20T10:00:00")
        i = self.guardar(T.BEXIGA, "rascunho", "outro", em="2026-12-21T10:00:00")
        np.testing.assert_array_equal(self.vale(), MENOR)
        self.assertEqual([(v["estado"], v["projeto"]) for v in i["versoes"]], [("rascunho", "outro")])
        np.testing.assert_array_equal(ler(A.pasta_da_tc(self.raiz, "A", "t1") / i["versoes"][0]["arquivo"]), T.BEXIGA)

    def test_a_revisao_nova_entra_e_a_antiga_fica_guardada(self):
        self.guardar(MENOR, "revisada")
        i = self.guardar(T.ALVO, "revisada", "outro", em="2026-12-20T10:00:00")
        np.testing.assert_array_equal(self.vale(), T.ALVO)
        np.testing.assert_array_equal(ler(A.pasta_da_tc(self.raiz, "A", "t1") / i["versoes"][0]["arquivo"]), MENOR)
        self.guardar(T.RETO, "revisada", "terceiro", em="2026-12-02T10:00:00")
        np.testing.assert_array_equal(self.vale(), T.ALVO)

    def test_a_duvida_do_mesmo_projeto_vale_e_a_de_outro_nao(self):
        self.guardar(MENOR, "revisada")
        self.assertEqual(self.guardar(T.RETO, "duvida", "outro", em="2026-12-02T10:00:00")["estado"], "revisada")
        self.assertEqual(self.guardar(T.ALVO, "duvida", em="2026-12-03T10:00:00")["estado"], "duvida")

    def test_salvar_o_rascunho_muitas_vezes_nao_acumula(self):
        self.guardar(MENOR, "revisada")
        for n in range(4):
            i = self.guardar(T.bloco((5, 10 + n), (5, 10), (5, 10)), "rascunho", "outro", em=f"2026-12-2{n}T10:00:00")
        self.assertEqual(len(i["versoes"]), 1)
        self.assertEqual(len(list(A.pasta_da_tc(self.raiz, "A", "t1").rglob("*_rascunho.nii.gz"))), 1)

    def test_outra_imagem_no_lugar_da_tc_nao_mistura(self):
        self.guardar(MENOR, "revisada", sha256_tc="a" * 64)
        with self.assertRaisesRegex(ValueError, "imagem desta TC mudou"):
            self.guardar(T.ALVO, "revisada", em="2026-12-20T10:00:00", sha256_tc="b" * 64)

    def test_licenca_mais_restrita_nao_entra_em_projeto_aberto(self):
        for lic, alvo, entra in (("CC BY-SA 4.0", "Apache-2.0", False), ("CC BY-SA 4.0", "CC BY-SA 4.0", True), ("CC BY-NC 4.0", "CC BY-SA 4.0", False), ("CC BY 4.0", "Apache-2.0", True)):
            with self.subTest(lic=lic, alvo=alvo):
                self.guardar(MENOR, "revisada", nome="Alvo " + lic, redes=[dict(nome="rede", uso="alvo", licenca=lic, fonte="x")])
                pid, casos, (eid,) = self.projeto("Alvo " + lic, licenca_alvo=alvo)
                self.assertEqual(self.forge.abrir_caso(pid, casos["t1"], eid)["carregada"] is not None, entra)

    def test_a_exportacao_sabe_de_que_rede_o_guardado_nasceu(self):
        self.guardar(MENOR, "revisada", redes=[dict(nome="Rede X", uso="alvo", licenca="CC BY 4.0", fonte="x")])
        pid, casos, (eid,) = self.projeto("Alvo")
        self.salvar(pid, casos["t1"], eid, T.ALVO)
        exporta = X.Exportacao.__new__(X.Exportacao)
        exporta.proj = self.forge.projeto(pid)
        redes = exporta.redes_dos_rascunhos([dict(origem=dict(id=casos["t1"]), estruturas=[dict(estrutura="Alvo", partida="rascunho_ia", arquivo_partida="guardada_alvo.nii.gz")])])
        self.assertEqual(list(redes), ["Rede X"])
        self.assertEqual(A.ler(self.raiz, "A", "t1")["estruturas"]["alvo"]["redes"][0]["nome"], "Rede X")


class Disco(Base):
    def test_juntar_pega_o_melhor_de_cada_projeto_e_repete_sem_refazer(self):
        with patch.object(A, "guardar"):
            self.salvar(self.pid, self.casos["t2"], self.ctv, MENOR)

        ficha = self.pasta / "casos" / self.casos["t3"] / "revisao/ficha_ctv.json"
        S.gravar_json(ficha, dict(status="revisado", voxels=0, revisor="Teste", fim="2026-12-01T10:00:00", sha256=S.sha(nii(np.zeros(T.FORMA), ficha.parent / "CTV_revisada.nii.gz"))))
        self.assertEqual(A.juntar(self.raiz, avisar=lambda t: None), (2, []))
        estado = lambda t: A.ler(self.raiz, "A", t)["estruturas"].get("ctv", {}).get("estado")
        self.assertEqual([estado(t) for t in ("t1", "t2", "t3")], ["automatica", "revisada", None])
        self.assertEqual(A.juntar(self.raiz, avisar=lambda t: None), (0, []))

    def test_do_projeto_arquivado_vem_so_o_que_o_medico_fez(self):
        with patch.object(A, "guardar"):
            self.salvar(self.pid, self.casos["t2"], self.ctv, MENOR)
        reg = S.ler_json(self.raiz / "forge_projetos.json")
        reg["projetos"][0]["arquivado"] = True
        S.gravar_json(self.raiz / "forge_projetos.json", reg)
        self.assertEqual(A.juntar(self.raiz, avisar=lambda t: None)[0], 1)
        self.assertEqual(A.ler(self.raiz, "A", "t2")["estruturas"]["ctv"]["estado"], "revisada")

    def publicar(self):
        cobre = T.bloco((26, 34), (18, 30), (8, 30))
        for nome, m in dict(osso=T.OSSO, reto=T.RETO, lesao=cobre, vazia=np.zeros(T.FORMA)).items():
            nii(m, self.raiz / "acervo_tc/t1/segmentations" / f"{nome}.nii.gz")
        S.gravar_json(self.raiz / "acervo/indice.json", dict(imagens=[dict(id=t, acervo="A", espacamento_mm=list(T.SP), modalidade="TC", topografias=["pelve"], sexo="f") for t in ("t1", "t2", "t3")]))
        (self.raiz / "derivados/A/t1/orgaos.nii.gz").unlink()
        self.assertEqual(A.publicadas(self.raiz, 1, avisar=lambda t: None), (1, []))
        return cobre

    def test_as_mascaras_da_base_num_mapa_so_iguais_uma_a_uma(self):
        cobre = self.publicar()
        pasta = A.pasta_da_tc(self.raiz, "A", "t1")
        p = S.ler_json(pasta / "publicadas.json")
        self.assertEqual((sorted(p["estruturas"]), len(p["mapas"])), (["lesao", "osso", "reto"], 2))
        for nome, m in dict(osso=T.OSSO, reto=T.RETO, lesao=cobre).items():
            r = p["estruturas"][nome]
            np.testing.assert_array_equal(np.asarray(nib.load(str(pasta / r["mapa"])).dataobj) == r["valor"], m)

        aberto = self.forge.abrir_caso(self.pid, self.casos["t1"], self.ctv)
        self.assertEqual({o["nome"] for o in aberto["meta"]["orgaos"]}, {"Osso", "Reto"})
        self.assertEqual([g["id"] for g in aberto["meta"]["guardadas"]], ["publicada:lesao"])
        np.testing.assert_array_equal(self.forge.camada_do_caso(aberto, "publicada:lesao"), cobre[aberto["corte"]])

    def test_indice_acha_por_estrutura(self):
        self.publicar()
        self.salvar(self.pid, self.casos["t2"], self.ctv, MENOR)
        n, m = A.gravar_indice(self.raiz, self.raiz / "INDICE")
        with open(self.raiz / "INDICE/estruturas.csv", encoding="utf-8-sig") as f:
            linhas = list(csv.DictReader(f, delimiter=";"))
        self.assertEqual((n, m), (3, len(linhas)))
        self.assertIn(("t2", "ctv", "revisada", "CASOS/A/t2/anatomia/ctv.nii.gz"), {(x["caso"], x["estrutura"], x["estado"], x["arquivo"]) for x in linhas})
        self.assertIn(("t1", "lesao", "publicada"), {(x["caso"], x["estrutura"], x["estado"]) for x in linhas})
        self.assertIn('"CTV"', (self.raiz / "INDICE/buscar.html").read_text(encoding="utf-8"))

    def test_a_copia_leva_so_o_publico_e_so_o_que_mudou(self):
        self.publicar()
        self.salvar(self.pid, self.casos["t2"], self.ctv, MENOR)
        acervos = S.ler_json(self.raiz / "acervo/acervos.json")
        acervos["acervos"].append(dict(acervos["acervos"][0], id="CLINICA", licenca="", classe_licenca="propria"))
        S.gravar_json(self.raiz / "acervo/acervos.json", acervos)
        S.gravar_json(self.raiz / "acervo/indice.json", dict(imagens=[dict(id="t1", acervo="A"), dict(id="t2", acervo="A"), dict(id="t3", acervo="CLINICA")]))
        particular = self.forge.criar_projeto(dict(nome="Da clinica", casos=[dict(id="t3", acervo="CLINICA")], estruturas=[dict(nome="CTV")]))["id"]
        destino, mudo = self.raiz / "nuvem", lambda t: None
        self.assertGreater(A.copiar(self.raiz, destino, folga_gb=0, avisar=mudo)[0], 0)
        feitos = {p.relative_to(destino).as_posix() for p in destino.rglob("*") if p.is_file()}
        self.assertTrue({"CASOS/A/t1/tc.nii.gz", "CASOS/A/t1/publicadas.nii.gz", "CASOS/A/t2/anatomia/ctv.nii.gz", "CASOS/A/t2/orgaos.nii.gz", "INDICE/buscar.html", "LEIA-ME.txt"} <= feitos)
        self.assertTrue(any(f.startswith(f"PROJETOS/{self.pid}/") and f.endswith("CTV_revisada.nii.gz") for f in feitos))
        self.assertFalse([f for f in feitos if "CLINICA" in f or particular in f])
        self.assertEqual(A.copiar(self.raiz, destino, folga_gb=0, avisar=mudo)[0], 0)
        self.salvar(self.pid, self.casos["t2"], self.ctv, T.ALVO)
        A.copiar(self.raiz, destino, folga_gb=0, avisar=mudo)
        np.testing.assert_array_equal(ler(destino / "CASOS/A/t2/anatomia/ctv.nii.gz"), T.ALVO)

    def test_a_copia_do_acervo_espera_quando_falta_memoria(self):
        copiar_de_verdade, vezes, avisos, destino = shutil.copyfile, [], [], self.raiz / "nuvem"

        def falhar(quantas):
            vezes.clear()

            def copia(de, para):
                vezes.append(str(de))
                if len(vezes) <= quantas:
                    raise MemoryError()
                return copiar_de_verdade(de, para)
            return patch.object(A.shutil, "copyfile", copia)
        with falhar(9), self.assertRaises(MemoryError):
            A.copiar(self.raiz, destino, folga_gb=0, espera_s=0, avisar=avisos.append)
        self.assertEqual((len(vezes), len(set(vezes))), (A.Nuvem.TENTATIVAS, 1))
        with falhar(2):
            n, _ = A.copiar(self.raiz, destino, folga_gb=0, espera_s=0, avisar=avisos.append)
        self.assertEqual(len(vezes), n + 2)
        self.assertTrue(any("faltou memória" in t for t in avisos))
        self.assertEqual(A.copiar(self.raiz, destino, folga_gb=0, espera_s=0, avisar=avisos.append)[0], 0, "nada ficou para trás")

    def test_abrir_a_forja_nao_reserva_memoria_por_nucleo(self):
        codigo = ("import sys; sys.path.insert(0, sys.argv[1]); import forge_servidor; from threadpoolctl import threadpool_info; "
                  "print(sorted({x['num_threads'] for x in threadpool_info() if x['internal_api'] == 'openblas'}))")
        for escolha, espera in ((None, "[1]"), ("2", "[2]")):
            amb = {k: v for k, v in os.environ.items() if k != "OPENBLAS_NUM_THREADS"}
            r = subprocess.run([sys.executable, "-B", "-c", codigo, str(Path(A.__file__).parent)], env=dict(amb, **({"OPENBLAS_NUM_THREADS": escolha} if escolha else {})),
                               capture_output=True, text=True, timeout=180)
            self.assertEqual(r.stdout.strip(), espera, r.stderr[-400:])

    def test_cada_desenho_salvo_vai_sozinho_para_a_pasta_do_exame(self):
        destino = self.raiz / "nuvem"
        destino.mkdir()
        self.forge.nuvem = A.Nuvem(self.raiz, destino)
        self.forge.nuvem.ESPERA_S = .2
        chegou, arq = lambda: not self.forge.nuvem.vivo, destino / "CASOS/A/t2/anatomia/ctv.nii.gz"
        for m in (MENOR, T.ALVO):
            self.salvar(self.pid, self.casos["t2"], self.ctv, m)
            fim = time.monotonic() + 20
            while not chegou() and time.monotonic() < fim:
                time.sleep(.05)
            np.testing.assert_array_equal(ler(arq), m)
        self.assertEqual(self.forge.nuvem.levar("A", "t2"), 0, "nada mudou, nada a copiar")
        self.assertFalse(list(destino.rglob("tc.nii.gz")), "a imagem vai pela cópia do acervo")

    def test_o_drive_preso_por_um_instante_tem_outra_tentativa(self):
        n, vezes = A.Nuvem(self.raiz, self.raiz / "nuvem"), []
        n.ESPERA_S = .05
        for falham, tentadas in ((2, 3), (9, n.TENTATIVAS)):
            vezes.clear()

            def levar(aid, cid, falham=falham):
                vezes.append((aid, cid))
                if len(vezes) <= falham:
                    raise OSError("arquivo em uso") if len(vezes) % 2 else MemoryError()
            n.levar = levar
            n.pedir("A", "t2")
            fim = time.monotonic() + 20
            while n.vivo and time.monotonic() < fim:
                time.sleep(.02)
            self.assertEqual((len(vezes), n.vivo, n.fila), (tentadas, False, {}))

    def test_so_a_base_publica_vai_e_o_drive_fechado_nao_atrapalha(self):
        acervos = S.ler_json(self.raiz / "acervo/acervos.json")
        S.gravar_json(self.raiz / "acervo/acervos.json", dict(acervos, acervos=[dict(a, licenca="", classe_licenca="propria") for a in acervos["acervos"]]))
        n = A.Nuvem(self.raiz, self.raiz / "nuvem")
        n.pedir("A", "t2")
        self.assertEqual((n.fila, n.vivo), ({}, False))
        S.gravar_json(self.raiz / "acervo/acervos.json", acervos)
        with self.assertRaises(OSError):
            n.levar("A", "t2")
        self.forge.nuvem = n
        self.assertTrue(self.salvar(self.pid, self.casos["t2"], self.ctv, MENOR)["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
