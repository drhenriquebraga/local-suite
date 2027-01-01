"""A bancada da Forja em volumes artificiais: contas do desenho, código, receita, medidas e o caso de ponta a ponta."""
import sys
sys.stdout.reconfigure(encoding="utf-8")

import io
import json
import socket
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import nibabel as nib
import numpy as np
from scipy import ndimage as ndi

RAIZ = Path(__file__).resolve().parents[1]
APP = RAIZ / "app/forge"
if not (APP / "forge_servidor.py").is_file():
    APP = RAIZ / "forge/app"
sys.path.insert(0, str(APP))

import forge_bancada as B
import forge_servidor as S
from forge_integridade import Conflito, trava
from forge_servidor import Forge, gravar_json, ler_json, sha

SP = (1.0, 1.0, 2.0)
FORMA = (60, 50, 40)
ORGAOS = {"1": dict(chave="osso", nome="Osso", grupo="Ossos", cor="#eeeeee"), "2": dict(chave="reto", nome="Reto", grupo="Pelve", cor="#cc6633"),
          "3": dict(chave="bexiga", nome="Bexiga", grupo="Pelve", cor="#ffd23f")}


def bloco(x, y, z):
    m = np.zeros(FORMA, bool)
    m[slice(*x), slice(*y), slice(*z)] = True
    return m



OSSO, RETO, BEXIGA = bloco((20, 40), (5, 10), (5, 35)), bloco((26, 34), (14, 22), (8, 30)), bloco((22, 38), (28, 40), (10, 20))
ALVO = bloco((20, 40), (11, 26), (8, 32))


def montar(raiz, tcs=("t1", "t2", "t3"), com_rascunho=("t1", "t2")):
    """Um projeto com três TCs, mapa de órgãos e rascunho automático em duas delas."""
    acervo = raiz / "acervo_tc"
    aff = np.diag([*SP, 1.0])
    hu = np.full(FORMA, -100, np.int16)
    hu[OSSO], hu[RETO], hu[BEXIGA] = 600, 40, 10
    mapa = np.zeros(FORMA, np.uint8)
    mapa[OSSO], mapa[RETO], mapa[BEXIGA] = 1, 2, 3

    def nii(arr, destino):
        destino.parent.mkdir(parents=True, exist_ok=True)
        nib.save(nib.Nifti1Image(arr, aff), str(destino))
    for n, t in enumerate(tcs):
        nii(hu + n, acervo / t / "ct.nii.gz")
        nii(mapa, raiz / "derivados/A" / t / "orgaos.nii.gz")
    gravar_json(raiz / "derivados/orgaos.json", ORGAOS)
    gravar_json(raiz / "acervo/acervos.json", dict(acervos=[dict(id="A", nome="Acervo", raiz=str(acervo), formato="pastas", tc="{id}/ct.nii.gz",
                                                                 licenca="CC BY 4.0", classe_licenca="aberta")]))
    forge = Forge(dict(dados=raiz, revisor="Teste"))
    pid = forge.criar_projeto(dict(nome="Alvo de teste", casos=[dict(id=t, acervo="A") for t in tcs], estruturas=[dict(nome="CTV"), dict(nome="Outra")]))["id"]
    pasta = forge.projeto(pid)["_pasta"]
    info = ler_json(pasta / "projeto.json")
    info.update(orgaos_visiveis=["reto"], orgaos_travados=["osso"], orgaos_contexto_3d=["osso"], orgaos_fora_do_3d=["bexiga"], inicio_em=["reto"], marcos=["osso", "reto"])
    eid = info["estruturas"][0]["id"]
    for c in info["casos"]:
        if c["original"] in com_rascunho:
            nii(ALVO.astype(np.uint8), pasta / "casos" / c["id"] / "automatico/CTV.nii.gz")
            c["partidas"] = {eid: "automatico/CTV.nii.gz"}
    gravar_json(pasta / "projeto.json", info)
    return forge, pid, [e["id"] for e in info["estruturas"]], {c["original"]: c["id"] for c in info["casos"]}, pasta


def da_tela(aberto, est, **mais):
    """O que a tela manda junto do desenho: a TC e a gravação que ela conhece."""
    return dict(sha256_tc=aberto["meta"]["sha256_tc"], gravada=next(e["gravada"] for e in aberto["meta"]["estruturas"] if e["id"] == est), **mais)


class Contas(unittest.TestCase):
    def test_margem_por_lado(self):
        m = bloco((20, 30), (20, 30), (10, 20))
        g = B.expandir(m, SP, dict(esquerda=3, direita=1, frente=2, tras=0, cima=4, baixo=2))
        eixo = [np.flatnonzero(g.any(axis=tuple(i for i in range(3) if i != d))) for d in range(3)]
        self.assertEqual([(int(e[0]), int(e[-1])) for e in eixo], [(17, 30), (20, 31), (9, 21)])
        self.assertEqual(int(B.expandir(m, SP, -2).sum()), 6 * 6 * 8)
        np.testing.assert_array_equal(B.expandir(m, SP, 0), m)

    def test_sinais_das_margens(self):
        with self.assertRaisesRegex(ValueError, "todas para fora ou todas para dentro"):
            B.margens(dict(cima=5, baixo=-5))

        self.assertEqual(B.seis_lados(dict(cima=-60, baixo=30))["cima"], -60)
        with self.assertRaises(ValueError):
            B.seis_lados(1000)

    def test_operacoes(self):
        camadas = {"reto": RETO, "osso": OSSO}
        faz = lambda m, **p: B.operar(m, p, camadas.get, SP)
        np.testing.assert_array_equal(faz(ALVO, operacao="somar", estrutura="osso"), ALVO | OSSO)
        np.testing.assert_array_equal(faz(ALVO, operacao="retirar", estrutura="reto", margem_mm=2), ALVO & ~B.expandir(RETO, SP, 2))
        np.testing.assert_array_equal(faz(ALVO, operacao="recortar", estrutura="reto"), ALVO & RETO)
        duas = bloco((2, 10), (2, 10), (2, 10)) | bloco((40, 43), (40, 43), (30, 33))
        np.testing.assert_array_equal(faz(duas, operacao="maior_peca"), bloco((2, 10), (2, 10), (2, 10)))
        so_alguns = faz(ALVO, operacao="retirar", estrutura="reto", cortes=[10, 12])
        self.assertEqual(set(np.flatnonzero((ALVO & ~so_alguns).any(axis=(0, 1))).tolist()), {10, 11, 12})
        with self.assertRaises(ValueError):
            faz(ALVO, operacao="somar", estrutura="nao_existe")

        cresce = faz(ALVO, operacao="margem", margem_mm=4, fora_de=["osso", "reto", "nao_existe"])
        np.testing.assert_array_equal(cresce, ALVO | B.expandir(ALVO, SP, 4) & ~OSSO & ~RETO)
        self.assertTrue((cresce & RETO).any() and (B.expandir(ALVO, SP, 4) & OSSO).any())

    def test_faixas_refazem_a_mascara(self):
        m = np.random.default_rng(5).random((23, 17, 11)) > 0.6
        np.testing.assert_array_equal(B.de_faixas(json.loads(json.dumps(B.faixas(m))), m.shape), m)

    def test_estudo_igual_a_conta_direta(self):
        rng = np.random.default_rng(2)
        hu = rng.integers(-300, 700, FORMA).astype(np.int16)
        camadas = {"Osso": OSSO, "Reto": RETO, "Bexiga": BEXIGA, "Longe": bloco((0, 2), (45, 50), (38, 40)), "Vazia": np.zeros(FORMA, bool)}
        depois = ALVO & ~bloco((20, 24), (11, 26), (8, 32)) | bloco((40, 43), (15, 20), (12, 20))
        e = B.estudar(depois, ALVO, hu, SP, lambda: iter(camadas.items()), {"Osso": (5, 35)})
        self.assertEqual(e["voxels"], int(depois.sum()))
        self.assertEqual(e["volume_ml"], round(depois.sum() * 2 / 1000, 2))
        self.assertEqual(e["tecido"]["media"], round(float(hu[depois].mean()), 1))
        cobre = {d["estrutura"]: d["ml"] for d in e["cobre"]}
        self.assertEqual(cobre, {"Reto": round((RETO & depois).sum() * 2 / 1000, 2)})
        longe = ndi.distance_transform_edt(~depois, sampling=SP)
        perto = {d["estrutura"]: d for d in e["vizinhos"]}
        self.assertEqual(set(perto), {n for n, m in camadas.items() if (m & ~depois).any() and longe[m & ~depois].min() <= B.VIZINHO_MAX_MM})
        pele = depois & ~ndi.binary_erosion(depois)
        for nome, d in perto.items():
            fora = camadas[nome] & ~depois
            self.assertEqual(d["distancia_mm"], round(float(longe[fora].min()), 1))
            junto = ndi.distance_transform_edt(~fora, sampling=SP)[pele] <= 1.8 * max(SP)
            self.assertEqual(d["contato_pct"], round(100 * float(junto.mean()), 1), nome)
        nivel = e["niveis"][0]
        self.assertEqual((nivel["limite_superior"]["do_topo_mm"], nivel["limite_inferior"]["da_base_mm"]), ((32 - 35) * 2, (8 - 5) * 2))
        self.assertEqual(e["mudancas"]["incluido"]["ml"], round((depois & ~ALVO).sum() * 2 / 1000, 2))
        self.assertEqual(e["mudancas"]["dice"], round(2 * (depois & ALVO).sum() / (depois.sum() + ALVO.sum()), 4))

    def test_medidas_de_varios_casos(self):
        estudos = [B.estudar(np.roll(ALVO, k, 2), None, np.zeros(FORMA, np.int16), SP, lambda: iter([("Osso", OSSO)]), {"Osso": (5, 35)}) for k in (0, 1, 2)]
        a = B.agregar(estudos + [None, dict(voxels=0)])
        self.assertEqual(a["casos"], 3)
        self.assertEqual(a["volume_ml"]["mediana"], round(ALVO.sum() * 2 / 1000, 1))
        topo = next(n for n in a["niveis"] if n["limite"] == "limite_superior" and n["medida"] == "do_topo_mm")
        self.assertEqual((topo["menor"], topo["mediana"], topo["maior"]), (-6, -4, -2))
        self.assertEqual(B.agregar([]), dict(casos=0))


class Caso(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.f, self.pid, (self.eid, self.outra), self.casos, self.pasta = montar(Path(temp.name))

    def local(self, ab, est=None):
        e = ab["estruturas"][est or self.eid]
        return (e["carregada"][ab["corte"]] if e["carregada"] is not None else np.zeros(ab["meta"]["forma"], bool)).copy()

    def bytes(self, m, **extra):
        return m.astype(np.uint8).tobytes(order="F") + json.dumps(extra).encode("utf-8")

    def salvar(self, tc, m, status="rascunho", est=None, **extra):
        est = est or self.eid
        ab = self.f.abrir_caso(self.pid, self.casos[tc], est)
        return self.gravar(ab, m, status, est, **extra)

    def gravar(self, ab, m, status="rascunho", est=None, ficha=None, **extra):
        est = est or self.eid
        return self.f.salvar(self.pid, ab["meta"]["caso"], self.bytes(m, **extra), status, da_tela(ab, est, **(ficha or {})), est, ab["meta"]["caixa"])

    def operar(self, tc, m, **passo):
        saida = self.f.operar(self.pid, self.casos[tc], self.bytes(m, passo=passo), self.eid)
        return np.frombuffer(saida, np.uint8).reshape(m.shape, order="F") > 0

    def test_o_que_o_editor_recebe(self):
        meta = self.f.abrir_caso(self.pid, self.casos["t1"], self.eid)["meta"]
        o = {x["id"]: x for x in meta["orgaos"]}
        self.assertEqual(sorted(o), ["orgao:bexiga", "orgao:osso", "orgao:reto"])
        self.assertTrue(o["orgao:osso"]["travado"] and o["orgao:reto"]["visivel"] and not o["orgao:bexiga"]["visivel"])
        self.assertEqual([o[f"orgao:{k}"]["em_3d"] for k in ("osso", "reto", "bexiga")], ["contexto", "", "nao"])
        self.assertEqual(o["orgao:reto"]["ml"], round(RETO.sum() * 2 / 1000, 1))
        self.assertEqual(meta["inicio"], [30, 18, 19])
        self.assertEqual((meta["vizinhos"]["posicao"], meta["vizinhos"]["total"], len(meta["casos"])), (1, 3, 3))
        self.assertEqual([(e["id"], e["tem"], e["do_zero"]) for e in meta["estruturas"]], [(self.eid, True, False), (self.outra, False, True)])
        json.dumps(meta)

    def test_regiao_de_trabalho(self):
        info = ler_json(self.pasta / "projeto.json")
        info["regiao_trabalho"] = dict(orgaos=["osso"], margem_mm=dict(esquerda=5, direita=5, frente=20, tras=2, cima=-20, baixo=4))
        gravar_json(self.pasta / "projeto.json", info)
        caixa = self.f.abrir_caso(self.pid, self.casos["t3"], self.eid)["meta"]["caixa"]


        self.assertEqual(caixa, [[0, 60], [0, 50], [3, 25]])

        info["regiao_trabalho"]["margem_mm"]["cima"] = -36
        gravar_json(self.pasta / "projeto.json", info)
        self.assertEqual(self.f.abrir_caso(self.pid, self.casos["t3"], self.eid)["meta"]["caixa"][2], [0, 40])
        info["regiao_trabalho"].update(orgaos=["reto"], margem_mm=dict(esquerda=5, direita=5, frente=30, tras=20, cima=0, baixo=-4))
        gravar_json(self.pasta / "projeto.json", info)
        self.assertEqual(self.f.abrir_caso(self.pid, self.casos["t3"], self.eid)["meta"]["caixa"][2], [10, 30])
        self.assertEqual(self.f.abrir_caso(self.pid, self.casos["t1"], self.eid)["meta"]["caixa"][2], [0, 40])

    def test_o_codigo_refaz_o_desenho(self):
        ab = self.f.abrir_caso(self.pid, self.casos["t1"], self.eid)
        m = self.operar("t1", self.local(ab), operacao="retirar", estrutura="orgao:reto", margem_mm=2)
        np.testing.assert_array_equal(m, (ALVO & ~B.expandir(RETO, SP, 2))[ab["corte"]])
        m[0:3, 0:3, 0:3] = True
        passos = [dict(op="operacao", operacao="retirar", estrutura="orgao:reto", margem_mm=2), dict(op="incluir", ferramenta="pincel")]
        self.salvar("t1", m, "revisado", passos=passos, comentarios={"7": "limite"})
        caso = self.pasta / "casos" / self.casos["t1"]
        img = nib.load(str(caso / "revisao/CTV_revisada.nii.gz"))
        ct = nib.load(str(self.f.abrir_caso(self.pid, self.casos["t1"], self.eid)["imagem"]))
        self.assertEqual(img.shape, ct.shape)
        np.testing.assert_allclose(img.affine, ct.affine)
        cheio = np.zeros(FORMA, bool)
        cheio[ab["corte"]] = m
        np.testing.assert_array_equal(np.asarray(img.dataobj) > 0, cheio)
        c = ler_json(caso / f"revisao/codigo_{self.eid}.json")
        self.assertEqual((c["esquema"], c["passos"], c["comentarios"], c["partida"]["tipo"]), (B.ESQUEMA, passos, {"7": "limite"}, "rascunho_ia"))
        refeito = (ALVO | B.de_faixas(c["diferencas"]["incluir"], FORMA)) & ~B.de_faixas(c["diferencas"]["retirar"], FORMA)
        np.testing.assert_array_equal(refeito, cheio)
        self.assertEqual(c["estudo"]["mudancas"]["retirado"]["ml"], round((ALVO & ~cheio).sum() * 2 / 1000, 2))

        e = next(x for x in self.f.abrir_caso(self.pid, self.casos["t1"], self.eid)["meta"]["estruturas"] if x["id"] == self.eid)
        self.assertEqual((e["passos"], e["comentarios"], e["estado"], e["partida"]["tipo"]), (passos, {"7": "limite"}, "revisado", "revisao_anterior"))

    def test_operacao_respeita_as_travas(self):
        ab = self.f.abrir_caso(self.pid, self.casos["t1"], self.outra)
        vizinho = bloco((20, 40), (11, 26), (32, 38))
        self.gravar(ab, vizinho[ab["corte"]], est=self.outra)
        ab = self.f.abrir_caso(self.pid, self.casos["t1"], self.eid)
        fora = ["orgao:osso", "editavel:" + self.outra, "orgao:que_esta_tc_nao_tem"]
        m = self.operar("t1", self.local(ab), operacao="margem", margem_mm=6, fora_de=fora)
        np.testing.assert_array_equal(m, (ALVO | B.expandir(ALVO, SP, 6) & ~OSSO & ~vizinho)[ab["corte"]])

        r = self.f.aplicar_receita(self.pid, dict(estrutura=self.eid, origem=self.casos["t1"], passos=[dict(operacao="margem", margem_mm=6, fora_de=fora)]))
        self.assertEqual(r["feitos"], [self.casos["t2"]])
        np.testing.assert_array_equal(self.f.abrir_caso(self.pid, self.casos["t2"], self.eid)["carregada"], ALVO | B.expandir(ALVO, SP, 6) & ~OSSO)

    def test_relacoes_do_projeto_chegam_ao_editor(self):
        ver = lambda: {e["id"]: e["relacionadas"] for e in self.f.abrir_caso(self.pid, self.casos["t1"], self.eid)["meta"]["estruturas"]}
        self.assertEqual(ver(), {self.eid: [], self.outra: []})
        info = ler_json(self.pasta / "projeto.json")
        info["estruturas"][1]["dentro_de"] = self.eid
        gravar_json(self.pasta / "projeto.json", info)
        self.assertEqual(ver(), {self.eid: [self.outra], self.outra: [self.eid]})

    def test_estudo_compara_com_o_rascunho_mesmo_depois_da_revisao(self):
        ab = self.f.abrir_caso(self.pid, self.casos["t1"], self.eid)
        m = self.local(ab)
        m[:, :, : m.shape[2] // 2] = False
        self.salvar("t1", m, "revisado")
        primeiro = ler_json(self.pasta / "casos" / self.casos["t1"] / f"revisao/codigo_{self.eid}.json")
        self.salvar("t1", m, "revisado")
        segundo = ler_json(self.pasta / "casos" / self.casos["t1"] / f"revisao/codigo_{self.eid}.json")
        self.assertEqual((primeiro["partida"]["tipo"], segundo["partida"]["tipo"]), ("rascunho_ia", "revisao_anterior"))
        self.assertEqual(segundo["primeira_partida"], primeiro["partida"])
        self.assertEqual(segundo["estudo"]["mudancas"], primeiro["estudo"]["mudancas"])
        self.assertLess(segundo["estudo"]["mudancas"]["dice"], 1)

    def test_receita_parte_do_rascunho_de_cada_tc(self):
        ab = self.f.abrir_caso(self.pid, self.casos["t1"], self.eid)
        passos = [dict(operacao="retirar", estrutura="orgao:reto", margem_mm=2), dict(operacao="margem", margem_mm=2)]
        self.salvar("t1", self.operar("t1", self.local(ab), **passos[0]), passos=passos)
        original = (self.pasta / "casos" / self.casos["t2"] / "automatico/CTV.nii.gz").read_bytes()
        for vez in range(2):
            r = self.f.aplicar_receita(self.pid, dict(estrutura=self.eid, origem=self.casos["t1"], passos=passos))
            self.assertEqual(r["feitos"], [self.casos["t2"]])
            self.assertEqual(r["pulados"], [dict(caso=self.casos["t3"], motivo="sem rascunho de partida")])
            ab2 = self.f.abrir_caso(self.pid, self.casos["t2"], self.eid)
            np.testing.assert_array_equal(ab2["carregada"], B.expandir(ALVO & ~B.expandir(RETO, SP, 2), SP, 2))
        self.assertIn("Receita de Teste", ab2["meta"]["autoria"]["desenho"])
        self.assertEqual((self.pasta / "casos" / self.casos["t2"] / "automatico/CTV.nii.gz").read_bytes(), original)
        self.assertFalse((self.pasta / "casos" / self.casos["t2"] / "revisao").exists())

    def test_receita_do_zero_e_desenho_que_fica(self):
        passos = [dict(operacao="somar", estrutura="orgao:reto", margem_mm=3)]
        feito = self.local(self.f.abrir_caso(self.pid, self.casos["t2"], self.outra), self.outra)
        feito[5:9, 5:9, 5:9] = True
        self.salvar("t2", feito, "rascunho", self.outra)
        r = self.f.aplicar_receita(self.pid, dict(estrutura=self.outra, do_zero=True, passos=passos))
        self.assertEqual((sorted(r["feitos"]), r["pulados"]), (sorted([self.casos["t1"], self.casos["t3"]]), [dict(caso=self.casos["t2"], motivo="já tem desenho")]))
        ab = self.f.abrir_caso(self.pid, self.casos["t3"], self.outra)
        np.testing.assert_array_equal(ab["carregada"], B.expandir(RETO, SP, 3))
        self.assertEqual(ab["meta"]["partida"]["tipo"], "rascunho_ia")
        with self.assertRaisesRegex(ValueError, "não tem operação"):
            self.f.aplicar_receita(self.pid, dict(estrutura=self.outra, do_zero=True, passos=[dict(op="incluir", ferramenta="pincel")]))



    def arqs(self, est=None):
        from forge_servidor import arquivos_da_estrutura
        proj = self.f.projeto(self.pid)
        return {k: self.pasta / "casos" / self.casos["t1"] / v for k, v in arquivos_da_estrutura(proj, next(e for e in proj["estruturas"] if e["id"] == (est or self.eid))).items()}

    def tela(self, tc="t1", est=None, forge=None, caixa=None):
        """O caso aberto por um programa que acabou de ligar: nada na memória."""
        return (forge or Forge(self.f.cfg)).abrir_caso(self.pid, self.casos[tc], est or self.eid, caixa)

    def estado(self, ab, est=None):
        return next(e for e in ab["meta"]["estruturas"] if e["id"] == (est or self.eid))

    def desenho(self, k):
        """Um desenho diferente para cada k, na grade inteira."""
        return ALVO | bloco((42, 46), (30, 34), (10, 11 + k))

    def test_parada_entre_a_ficha_e_a_troca_da_mascara(self):
        import forge_servidor as S
        ab = self.tela()
        self.salvar("t1", self.desenho(1)[ab["corte"]])
        normal = S.trocar

        def presa(novo, path, tentativas=10):
            """O arquivo principal da máscara está em uso por outro programa."""
            if Path(path) in (self.arqs()["rascunho"], self.arqs()["revisao"]) and preso:
                raise PermissionError(path)
            return normal(novo, path, tentativas)
        with patch.object(S, "trocar", presa):
            preso = True
            self.salvar("t1", self.desenho(2)[ab["corte"]], comentarios={"3": "dois"})
            self.assertEqual(sha(self.arqs()["rascunho"]) == ler_json(self.arqs()["ficha_rascunho"])["sha256"], False)
            nova = self.tela()
            np.testing.assert_array_equal(nova["carregada"], self.desenho(2))
            self.assertEqual((self.estado(nova)["comentarios"], self.estado(nova)["estado"]), ({"3": "dois"}, "em_edicao"))

            with self.assertRaises(PermissionError):
                self.salvar("t1", self.desenho(3)[ab["corte"]])
            np.testing.assert_array_equal(self.tela()["carregada"], self.desenho(2))
            preso = False
            self.salvar("t1", self.desenho(3)[ab["corte"]])
            np.testing.assert_array_equal(self.tela()["carregada"], self.desenho(3))

            preso = True
            self.salvar("t1", self.desenho(4)[ab["corte"]], "revisado")
            nova = self.tela()
            np.testing.assert_array_equal(nova["carregada"], self.desenho(4))
            self.assertEqual(self.estado(nova)["estado"], "revisado")
            proj, caso = self.f.projeto(self.pid), next(c for c in self.f.projeto(self.pid)["casos"] if c["id"] == self.casos["t1"])
            arq, estado, _ = self.f.elegibilidade(proj, self.pasta / "casos" / caso["id"], caso, next(e for e in proj["estruturas"] if e["id"] == self.eid))
            np.testing.assert_array_equal(np.asarray(nib.load(str(arq)).dataobj) > 0, self.desenho(4))
            z = zipfile.ZipFile(io.BytesIO(self.f.pacote_do_caso(self.pid, self.casos["t1"])))
            self.assertEqual(sorted(z.namelist()), ["CTV_revisado.nii.gz", "CTV_revisado_codigo.json"])
            preso = False
            self.salvar("t1", self.desenho(5)[ab["corte"]], "revisado")
        np.testing.assert_array_equal(np.asarray(nib.load(str(self.arqs()["revisao"])).dataobj) > 0, self.desenho(5))
        guardadas = [np.asarray(nib.load(str(p)).dataobj) > 0 for p in (self.pasta / "casos" / self.casos["t1"] / "historico").rglob("anterior_CTV_revisada.nii.gz")]
        self.assertEqual(len(guardadas), 1)
        np.testing.assert_array_equal(guardadas[0], self.desenho(4))

    def test_parada_antes_da_ficha_mantem_o_que_valia(self):
        import forge_servidor as S
        ab = self.tela()
        self.salvar("t1", self.desenho(1)[ab["corte"]])
        normal = S.gravar_json
        for status, ficha in (("rascunho", "ficha_rascunho"), ("revisado", "ficha")):
            def cai(path, obj):
                if Path(path) == self.arqs()[ficha]:
                    raise OSError("faltou luz")
                return normal(path, obj)
            with patch.object(S, "gravar_json", cai), self.assertRaises(OSError):
                self.salvar("t1", self.desenho(2)[ab["corte"]], status)
            nova = self.tela()
            np.testing.assert_array_equal(nova["carregada"], self.desenho(1))
            self.assertEqual(self.estado(nova)["estado"], "em_edicao")
        self.salvar("t1", self.desenho(3)[ab["corte"]], "revisado")
        np.testing.assert_array_equal(self.tela()["carregada"], self.desenho(3))

    def test_rascunho_encerrado_nao_volta(self):
        ab = self.tela()
        self.salvar("t1", self.desenho(1)[ab["corte"]])
        normal = Path.unlink
        for preso in ("rascunho", "ficha_rascunho"):
            def nao_sai(arq, missing_ok=False):
                if arq == self.arqs()[preso]:
                    raise PermissionError(arq)
                return normal(arq, missing_ok=missing_ok)
            with patch.object(Path, "unlink", nao_sai):
                self.salvar("t1", self.desenho(2)[ab["corte"]], "revisado", passos=[dict(op="incluir")])
            self.assertTrue(self.arqs()["ficha_rascunho"].is_file())
            nova = self.tela()
            np.testing.assert_array_equal(nova["carregada"], self.desenho(2))
            self.assertEqual((self.estado(nova)["estado"], self.estado(nova)["passos"], self.estado(nova)["rascunho_em_curso"]), ("revisado", [dict(op="incluir")], False))
            self.assertEqual(sorted(zipfile.ZipFile(io.BytesIO(self.f.pacote_do_caso(self.pid, self.casos["t1"]))).namelist())[0], "CTV_revisado.nii.gz")

            self.salvar("t1", self.desenho(3)[ab["corte"]])
            np.testing.assert_array_equal(self.tela()["carregada"], self.desenho(3))

    def test_o_que_muda_em_volta_nao_recusa_o_desenho(self):
        ab = self.f.abrir_caso(self.pid, self.casos["t1"], self.eid)

        self.f.aplicar_receita(self.pid, dict(estrutura=self.outra, do_zero=True, casos=[self.casos["t3"]], passos=[dict(operacao="somar", estrutura="orgao:reto")]))
        mapa = self.f.dados / "derivados/A/t1/orgaos.nii.gz"
        img = nib.load(str(mapa))
        novo = np.asarray(img.dataobj).copy()
        novo[0, 0, 0] = 3
        nib.save(nib.Nifti1Image(novo, img.affine), str(mapa))
        self.gravar(ab, self.desenho(1)[ab["corte"]])
        np.testing.assert_array_equal(self.tela()["carregada"], self.desenho(1))
        self.assertEqual(self.tela()["mapa"][0, 0, 0], 3)

        ab = self.f.abrir_caso(self.pid, self.casos["t1"], self.eid)
        tc = self.f.dados / "acervo_tc/t1/ct.nii.gz"
        nib.save(nib.Nifti1Image(np.asarray(nib.load(str(tc)).dataobj) + 7, nib.load(str(tc)).affine), str(tc))
        with self.assertRaisesRegex(Conflito, "imagem"):
            self.gravar(ab, self.desenho(2)[ab["corte"]])

    def test_duas_janelas(self):
        self.ficha(regiao_trabalho=dict(orgaos=["reto"], margem_mm=dict(esquerda=5, direita=5, frente=30, tras=20, cima=-4, baixo=4)))
        a = self.f.abrir_caso(self.pid, self.casos["t3"], self.eid)
        self.assertEqual(a["meta"]["caixa"][2], [6, 28])

        larga = [a["meta"]["caixa"][0], a["meta"]["caixa"][1], [6, 40]]
        b = self.f.abrir_caso(self.pid, self.casos["t3"], self.outra, larga)
        alto = bloco((28, 32), (16, 20), (30, 40))
        self.gravar(b, alto[b["corte"]], est=self.outra)
        self.assertEqual(self.tela("t3")["meta"]["caixa"][2], [6, 40])
        self.assertEqual(self.f.abrir_caso(self.pid, self.casos["t3"], self.eid)["meta"]["caixa"][2], [6, 40])

        meu = RETO & bloco((0, 60), (0, 50), (10, 20))
        r = self.gravar(a, meu[a["corte"]])
        np.testing.assert_array_equal(self.tela("t3")["carregada"], meu)
        np.testing.assert_array_equal(self.tela("t3", self.outra)["carregada"], alto)
        self.assertEqual(r["gravada"], self.estado(self.tela("t3"))["gravada"])

        with self.assertRaisesRegex(Conflito, "outra janela") as recusa:
            self.gravar(a, (meu & BEXIGA)[a["corte"]])
        self.assertEqual(recusa.exception.dados["gravada"], r["gravada"])
        outro = RETO & bloco((0, 60), (0, 50), (12, 14))
        self.f.salvar(self.pid, self.casos["t3"], self.bytes(outro[a["corte"]]), "rascunho", dict(da_tela(a, self.eid), gravada=r["gravada"], por_cima=True), self.eid, a["meta"]["caixa"])
        np.testing.assert_array_equal(self.tela("t3")["carregada"], outro)
        guardado = next((self.pasta / "casos" / self.casos["t3"] / "historico" / self.eid).rglob("anterior_rascunho.nii.gz"))
        np.testing.assert_array_equal(np.asarray(nib.load(str(guardado)).dataobj) > 0, meu)

    def ficha(self, **campos):
        gravar_json(self.pasta / "projeto.json", dict(ler_json(self.pasta / "projeto.json"), **campos))

    def test_rascunho_que_chega_com_a_tc_aberta(self):
        """A montagem dos rascunhos termina com a TC na tela: o que o médico não viu não entra no desenho dele, nem na ficha."""
        self.ficha(regiao_trabalho=dict(orgaos=["reto"], margem_mm=dict(esquerda=5, direita=5, frente=30, tras=20, cima=-4, baixo=4)))
        vazio = np.zeros(FORMA, bool)
        for status, meu in (("rascunho", RETO & bloco((0, 60), (0, 50), (10, 20))), ("revisado", RETO & bloco((0, 60), (0, 50), (10, 20))), ("revisado", vazio)):
            with self.subTest(status=status, vazio=not meu.any()):
                temp = tempfile.TemporaryDirectory()
                self.addCleanup(temp.cleanup)
                regiao = ler_json(self.pasta / "projeto.json")["regiao_trabalho"]
                self.f, self.pid, (self.eid, self.outra), self.casos, self.pasta = montar(Path(temp.name))
                self.ficha(regiao_trabalho=regiao)
                a, cid = self.f.abrir_caso(self.pid, self.casos["t3"], self.eid), self.casos["t3"]
                self.assertEqual((a["meta"]["caixa"][2], a["meta"]["partida"]), ([6, 28], dict(tipo="vazio")))

                img = nib.load(str(self.f.dados / "acervo_tc/t3/ct.nii.gz"))
                destino = self.pasta / "casos" / cid / "automatico/CTV.nii.gz"
                destino.parent.mkdir(parents=True, exist_ok=True)
                nib.save(nib.Nifti1Image(bloco((20, 40), (11, 26), (8, 38)).astype(np.uint8), img.affine), str(destino))
                info = ler_json(self.pasta / "projeto.json")
                next(c for c in info["casos"] if c["id"] == cid)["partidas"] = {self.eid: "automatico/CTV.nii.gz"}
                gravar_json(self.pasta / "projeto.json", info)
                da_vez = da_tela(a, self.eid, partida=a["meta"]["partida"])
                r = self.f.salvar(self.pid, cid, self.bytes(meu[a["corte"]]), status, da_vez, self.eid, a["meta"]["caixa"], not meu.any())
                nova = self.tela("t3")
                np.testing.assert_array_equal(nova["carregada"], meu)
                fichas = self.pasta / "casos" / cid / ("revisao" if status == "revisado" else "rascunho")
                ficha = nova["estruturas"][self.eid]["revisao_anterior" if status == "revisado" else "em_curso"]
                self.assertEqual(ficha["partida"], dict(tipo="vazio"), fichas)
                self.assertEqual(nova["estruturas"][self.eid]["primeira_partida"], dict(tipo="vazio"))
                if status == "rascunho":
                    self.assertEqual((nova["meta"]["partida"], nova["inicial"]), (dict(tipo="vazio"), None))
                    continue
                self.assertEqual((ficha["voxels"], ficha["voxels_acrescentados"], ficha["voxels_removidos"]), (int(meu.sum()), int(meu.sum()), 0))
                self.assertEqual(ficha.get("vazio_confirmado", False), not meu.any())
                self.assertNotIn("desenho", ficha["autoria"])

                self.assertEqual(r["partida"], nova["meta"]["partida"])
                self.assertEqual(r["partida"]["tipo"], "revisao_anterior")

    def test_rascunho_refeito_com_a_tc_aberta(self):
        """A receita refaz o rascunho automático enquanto o médico desenha: o que ela mudou não conta como dele."""
        aberta, cid = self.tela("t1"), self.casos["t1"]
        de_onde = aberta["meta"]["partida"]
        self.assertEqual(de_onde["tipo"], "rascunho_ia")
        arq = self.pasta / "casos" / cid / "automatico/CTV.nii.gz"
        nib.save(nib.Nifti1Image(bloco((22, 30), (12, 20), (10, 20)).astype(np.uint8), nib.load(str(arq)).affine), str(arq))
        meu = ALVO & bloco((0, 60), (0, 50), (0, 20))
        self.f.salvar(self.pid, cid, self.bytes(meu[aberta["corte"]]), "rascunho", da_tela(aberta, self.eid, partida=de_onde), self.eid, aberta["meta"]["caixa"])
        nova = self.tela("t1")
        np.testing.assert_array_equal(nova["carregada"], meu)
        self.assertEqual((nova["meta"]["partida"], nova["inicial"]), (dict(de_onde, substituida=True), None))
        self.assertIsNone(ler_json(self.pasta / "casos" / cid / f"rascunho/{self.eid}/codigo.json")["diferencas"])
        self.f.salvar(self.pid, cid, self.bytes(meu[nova["corte"]]), "revisado", da_tela(nova, self.eid, partida=nova["meta"]["partida"]), self.eid, nova["meta"]["caixa"])
        ficha, codigo = (ler_json(self.pasta / "casos" / cid / f"revisao/{nome}_{self.eid}.json") for nome in ("ficha", "codigo"))
        self.assertEqual((ficha["partida"]["sha256"], ficha["dsc_partida_final"], ficha["voxels_acrescentados"], ficha["voxels_removidos"]),
                         (de_onde["sha256"], None, None, None))
        self.assertEqual((codigo["diferencas"], codigo["estudo"].get("mudancas")), (None, None))

    def test_regiao_cobre_tudo_e_nao_encolhe(self):
        self.ficha(regiao_trabalho=dict(orgaos=["reto"], margem_mm=dict(esquerda=5, direita=5, frente=30, tras=20, cima=-4, baixo=4)))
        ab = self.tela()

        self.assertEqual(ab["meta"]["caixa"][2], [0, 40])

        self.salvar("t1", (ALVO & bloco((0, 60), (0, 50), (0, 20)))[ab["corte"]])
        self.assertEqual(self.tela()["meta"]["caixa"], ab["meta"]["caixa"])
        self.salvar("t1", ALVO[ab["corte"]], "revisado")
        self.salvar("t1", (ALVO & bloco((0, 60), (0, 50), (0, 20)))[ab["corte"]])
        self.assertEqual(self.tela()["meta"]["caixa"], ab["meta"]["caixa"])

    def test_margem_e_medidas_alem_da_regiao(self):
        """O osso acaba logo fora da região de trabalho: a margem dele entra nela, e os níveis são os da TC inteira."""
        self.ficha(regiao_trabalho=dict(orgaos=["reto"], margem_mm=dict(esquerda=5, direita=5, frente=30, tras=20, cima=0, baixo=-4)))
        mapa = np.zeros(FORMA, np.uint8)
        osso = bloco((26, 34), (14, 22), (0, 8))
        mapa[RETO], mapa[osso] = 2, 1
        nib.save(nib.Nifti1Image(mapa, np.diag([*SP, 1.0])), str(self.f.dados / "derivados/A/t3/orgaos.nii.gz"))
        ab = self.tela("t3", forge=self.f)
        self.assertEqual(ab["meta"]["caixa"][2], [10, 30])
        vazio = np.zeros(ab["meta"]["forma"], bool)
        com = self.operar("t3", vazio, operacao="somar", estrutura="orgao:osso", margem_mm=16)
        np.testing.assert_array_equal(com, B.expandir(osso, SP, 16)[ab["corte"]])
        self.assertTrue(com.any())
        meu = bloco((28, 32), (16, 20), (18, 26))
        e = self.f.estudo_do_caso(self.pid, self.casos["t3"], meu[ab["corte"]].astype(np.uint8).tobytes(order="F"), self.eid, ab["meta"]["caixa"])
        self.assertEqual({n["estrutura"]: n["limite_inferior"]["do_topo_mm"] for n in e["niveis"]}["Osso"], (18 - 8) * 2)
        self.assertEqual({v["estrutura"]: v["distancia_mm"] for v in e["vizinhos"]}["Osso"], 22.0)

    def test_mascara_alterada_por_fora_nao_abre(self):
        ab = self.tela()
        self.salvar("t1", self.desenho(1)[ab["corte"]])
        self.salvar("t1", self.desenho(2)[ab["corte"]], "revisado")
        img = nib.load(str(self.arqs()["revisao"]))
        nib.save(nib.Nifti1Image(self.desenho(5).astype(np.uint8), img.affine), str(self.arqs()["revisao"]))
        with self.assertRaisesRegex(Conflito, "diverge"):
            self.tela()

    def test_observacoes_e_minutos_seguem_depois_da_revisao(self):
        ab = self.tela()
        self.f.salvar(self.pid, self.casos["t1"], self.bytes(ALVO[ab["corte"]]), "revisado", da_tela(ab, self.eid, minutos=12.5, observacoes="limite no S2"), self.eid, ab["meta"]["caixa"])
        e = self.estado(self.tela())
        self.assertEqual((e["minutos_anteriores"], e["observacoes"], e["rascunho_em_curso"]), (12.5, "limite no S2", False))

    def test_revisado_do_zero_nao_inventa_comparacao(self):
        ab = self.tela("t3")
        self.salvar("t3", RETO[ab["corte"]], "revisado")
        self.salvar("t3", (RETO & bloco((0, 60), (0, 50), (0, 20)))[ab["corte"]], "revisado")
        e = ler_json(self.pasta / "casos" / self.casos["t3"] / f"revisao/codigo_{self.eid}.json")["estudo"]
        self.assertIsNone(e.get("mudancas"))
        self.assertIsNone(self.f.estudo_do_projeto(self.pid, self.eid)["dice_com_a_partida"])

    def test_receita_com_rascunho_maior_que_a_regiao(self):
        self.ficha(regiao_trabalho=dict(orgaos=["reto"], margem_mm=dict(esquerda=5, direita=5, frente=30, tras=20, cima=-4, baixo=4)))
        passos = [dict(operacao="margem", margem_mm=2)]
        for vez in range(2):
            self.f.aplicar_receita(self.pid, dict(estrutura=self.eid, origem=self.casos["t1"], passos=passos))
            np.testing.assert_array_equal(self.tela("t2")["carregada"], B.expandir(ALVO, SP, 2))
        ficha = ler_json(self.pasta / "casos" / self.casos["t2"] / f"automatico/ficha_{self.eid}_receita.json")
        self.assertEqual((ficha["partiu_de"], ficha["do_zero"]), ("automatico/CTV.nii.gz", False))

        self.f.aplicar_receita(self.pid, dict(estrutura=self.outra, do_zero=True, casos=[self.casos["t3"]], passos=[dict(operacao="somar", estrutura="orgao:osso", margem_mm=6)]))
        np.testing.assert_array_equal(self.tela("t3", self.outra)["carregada"], B.expandir(OSSO, SP, 6))

    def test_receita_em_projeto_de_uma_estrutura_so(self):
        """O formato antigo, com camada editável e uma partida por caso."""
        info = ler_json(self.pasta / "projeto.json")
        info.pop("estruturas")
        info["camada_editavel"] = dict(nome="CTV", cor="#ff9f43")
        for c in info["casos"]:
            c["partida"] = c.pop("partidas", {}).get(self.eid)
        gravar_json(self.pasta / "projeto.json", info)
        eid = self.f.abrir_caso(self.pid, self.casos["t1"])["est"]["id"]
        r = self.f.aplicar_receita(self.pid, dict(estrutura=eid, origem=self.casos["t1"], passos=[dict(operacao="margem", margem_mm=2)]))
        self.assertEqual(r["feitos"], [self.casos["t2"]])
        np.testing.assert_array_equal(self.f.abrir_caso(self.pid, self.casos["t2"], eid)["carregada"], B.expandir(ALVO, SP, 2))

    def test_pacote_e_medidas_do_projeto(self):
        for t in ("t1", "t2"):
            self.salvar(t, self.local(self.f.abrir_caso(self.pid, self.casos[t], self.eid)), "revisado")
        z = zipfile.ZipFile(io.BytesIO(self.f.pacote_do_caso(self.pid, self.casos["t1"])))
        self.assertEqual(sorted(z.namelist()), ["CTV_revisado.nii.gz", "CTV_revisado_codigo.json"])
        e = self.f.estudo_do_projeto(self.pid, self.eid)
        self.assertEqual((e["casos"], e["volume_ml"]["mediana"], e["dice_com_a_partida"]["mediana"]), (2, round(ALVO.sum() * 2 / 1000, 1), 1.0))
        p = next(p for p in self.f.resumo_projetos() if p["id"] == self.pid)
        self.assertEqual([(s["nome"], s["revisados"]) for s in p["por_estrutura"]], [("CTV", 2), ("Outra", 0)])


class Treino(unittest.TestCase):
    """O conjunto que vai para o nnU-Net: nada do que o médico desenhou se perde, e a mesma pessoa não fica dos dois lados da validação."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.f, self.pid, (self.eid, self.outra), self.casos, self.pasta = montar(Path(temp.name))

    def ficha(self, **campos):
        info = ler_json(self.pasta / "projeto.json")
        for est, muda in campos.pop("estruturas", {}).items():
            next(e for e in info["estruturas"] if e["id"] == est).update(muda)
        gravar_json(self.pasta / "projeto.json", dict(info, **campos))

    def desenhar(self, tc, est, m, vazia=False):
        ab = self.f.abrir_caso(self.pid, self.casos[tc], est)
        self.f.salvar(self.pid, self.casos[tc], m[ab["corte"]].astype(np.uint8).tobytes(order="F") + b"{}", "revisado", da_tela(ab, est), est, ab["meta"]["caixa"], vazia)

    def exportar(self, escolher=None):
        """escolher: a regra de prioridade, que recebe {valor: nome} e devolve o valor que fica com o voxel."""
        from types import SimpleNamespace
        from forge_exportar import Exportacao
        prioridades = {}
        while True:
            exp = Exportacao(SimpleNamespace(dados=self.f.dados, projeto=self.pid, dataset=501, incluir_duvida=False, prioridades=json.dumps(prioridades)))
            try:
                exp.rodar()
                break
            except ValueError:
                conflito = exp.estado.get("conflito")
                if not escolher or not conflito or conflito["chave"] in prioridades:
                    raise
                self.assertGreater(conflito["voxels"], 0)
                prioridades[conflito["chave"]] = escolher({int(v): nome for v, nome in conflito["opcoes"].items()})
        d = Path(exp.estado["destino"])
        ler = lambda p: nib.load(str(p))
        casos = [(c, ler(d / f"imagesTr/{c['caso']}_0000.nii.gz"), ler(d / f"labelsTr/{c['caso']}.nii.gz")) for c in ler_json(d / "procedencia.json")["casos"]]
        return exp.estado, d, casos

    def ida_e_volta(self, d, rotulos):
        """O próprio nnU-Net: do rótulo para as regiões que ele treina, e das regiões de volta para o rótulo."""
        try:
            import torch
            from nnunetv2.utilities.label_handling.label_handling import LabelManager
        except ImportError:
            return
        info = ler_json(d / "dataset.json")
        lm = LabelManager(info["labels"], info["regions_class_order"])
        self.assertTrue(lm.has_regions)
        self.assertEqual(lm.all_labels, list(range(len(lm.all_labels))))
        for r in rotulos:
            certeza = torch.from_numpy(np.stack([np.isin(r, regiao) for regiao in lm.all_regions]).astype(np.float32))
            np.testing.assert_array_equal(lm.convert_probabilities_to_segmentation(certeza).numpy(), r)

    def test_uma_dentro_da_outra(self):
        self.ficha(estruturas={self.outra: dict(dentro_de=self.eid)})
        gravar_json(self.pasta / "casos" / self.casos["t1"] / "automatico/ficha_x.json",
                    dict(arquivo="CTV.nii.gz", autoria=dict(desenho="rede"), redes=[dict(nome="Rede de teste", uso="alvo", licenca="CC BY 4.0", fonte="https://exemplo.org")]))
        for t in self.casos:
            self.desenhar(t, self.eid, ALVO)
            self.desenhar(t, self.outra, RETO & ALVO if t != "t3" else RETO | bloco((0, 3), (0, 3), (10, 12)))
        estado, d, casos = self.exportar()
        self.assertEqual([c["caso"] for c, _, _ in casos], ["Forge_00001", "Forge_00002"])
        self.assertEqual(len(estado["pulados"]), 1)
        self.assertRegex(estado["pulados"][0]["motivo"], "Outra passa 0,04 mL para fora de CTV")
        info = ler_json(d / "dataset.json")
        self.assertEqual((list(info["labels"].items()), info["regions_class_order"]), ([("background", 0), ("CTV", [1, 2]), ("Outra", 2)], [1, 2]))
        for c, _, r in casos:
            r = np.asarray(r.dataobj)
            np.testing.assert_array_equal(r > 0, ALVO)
            np.testing.assert_array_equal(r == 2, RETO & ALVO)
            self.assertEqual([e["voxels"] for e in c["estruturas"]], [int(ALVO.sum()), int((RETO & ALVO).sum())])
        self.ida_e_volta(d, [np.asarray(r.dataobj) for _, _, r in casos])
        self.assertIn("| Rede de teste | rascunho de partida: alvo, em CTV | CC BY 4.0 |", (d / "LICENCAS.md").read_text(encoding="utf-8"))
        partes = ler_json(d / "splits_final.json")
        self.assertEqual(sorted(v for p in partes for v in p["val"]), ["Forge_00001", "Forge_00002"])

    def test_sobreposicao_declarada_nao_perde_nada(self):
        self.ficha(estruturas={self.eid: dict(sobrepoe=[self.outra])})
        baixo, alto = bloco((20, 40), (11, 26), (8, 20)), bloco((20, 40), (11, 26), (16, 32))
        for t in ("t1", "t2"):
            self.desenhar(t, self.eid, baixo)
            self.desenhar(t, self.outra, alto)
        _, d, casos = self.exportar()
        info = ler_json(d / "dataset.json")
        self.assertEqual((info["labels"], info["regions_class_order"]), ({"background": 0, "CTV": [1, 3], "Outra": [2, 3], "CTV + Outra": 3}, [1, 2, 3]))
        r = np.asarray(casos[0][2].dataobj)
        np.testing.assert_array_equal(np.isin(r, [1, 3]), baixo)
        np.testing.assert_array_equal(np.isin(r, [2, 3]), alto)
        self.ida_e_volta(d, [r])

    def test_cada_lado_e_um_caso(self):
        self.ficha(cada_lado_e_um_caso=dict(orgaos=["osso"], margem_mm=6))
        lado = lambda x: (bloco(x, (30, 34), (10, 14)), bloco(x, (36, 40), (10, 14)))
        (da, db), (ea, eb) = lado((44, 50)), lado((10, 16))
        for est, m in ((self.eid, da | ea), (self.outra, db | eb)):
            self.desenhar("t1", est, m)
        for est, m in ((self.eid, ea), (self.outra, eb)):
            self.desenhar("t2", est, m)
        for est, m in ((self.eid, da | ea), (self.outra, db)):
            self.desenhar("t3", est, m)
        estado, d, casos = self.exportar()
        self.assertEqual([(c["lado"], c["espelhado"]) for c, _, _ in casos], [("direito", False), ("esquerdo", True), ("esquerdo", True), ("direito", False)])
        self.assertEqual(estado["pulados"], [dict(caso=self.casos["t3"], motivo="lado esquerdo incompleto: falta Outra")])

        ct = np.asarray(nib.load(str(self.f.dados / "acervo_tc/t1/ct.nii.gz")).dataobj)
        certo = np.where(da, 1, np.where(db, 2, 0))[24:]
        for k, (c, img, r) in enumerate(casos):
            np.testing.assert_array_equal(np.asarray(img.dataobj), ct[24:] + (0, 0, 1, 2)[k])
            np.testing.assert_array_equal(np.asarray(r.dataobj), certo)
            np.testing.assert_allclose(img.affine[:3, 3], [24, 0, 0])
        for p in ler_json(d / "splits_final.json"):
            pessoa = lambda ids: {c["grupo"] for c, _, _ in casos if c["caso"] in ids}
            self.assertFalse(pessoa(p["train"]) & pessoa(p["val"]))
            self.assertEqual(len(p["train"]) + len(p["val"]), 4)

    def test_peca_que_cruza_o_meio_fica_inteira(self):
        self.ficha(cada_lado_e_um_caso=dict(orgaos=["osso"], margem_mm=6))
        axila, medial = bloco((44, 50), (30, 34), (10, 14)), bloco((28, 34), (36, 40), (10, 14))
        outra_axila, outra_medial = bloco((10, 16), (30, 34), (10, 14)), bloco((20, 25), (36, 40), (10, 14))
        self.desenhar("t1", self.eid, axila)
        self.desenhar("t1", self.outra, medial)
        self.desenhar("t2", self.eid, axila | outra_axila)
        self.desenhar("t2", self.outra, medial | outra_medial)
        self.desenhar("t3", self.eid, axila)
        self.desenhar("t3", self.outra, bloco((20, 45), (36, 40), (10, 14)))
        estado, _, casos = self.exportar()
        self.assertEqual([c["lado"] for c, _, _ in casos], ["direito", "direito", "esquerdo"])
        for (c, _, r), m in zip(casos, (medial, medial, outra_medial)):
            self.assertEqual(int((np.asarray(r.dataobj) == 2).sum()), int(m.sum()), c)
        self.assertEqual(estado["pulados"], [dict(caso=self.casos["t3"], motivo="lado direito: o desenho passa do plano mediano mais do que a margem")])

    def test_mapa_ilegivel_pula_so_aquela_tc(self):
        self.ficha(cada_lado_e_um_caso=dict(orgaos=["osso"], margem_mm=6))
        for t in self.casos:
            self.desenhar(t, self.eid, bloco((44, 50), (30, 34), (10, 14)))
            self.desenhar(t, self.outra, bloco((44, 50), (36, 40), (10, 14)))
        mapa = lambda t: self.f.dados / f"derivados/A/{t}/orgaos.nii.gz"
        inteiro = mapa("t1").read_bytes()
        mapa("t1").write_bytes(inteiro[:len(inteiro) // 2])
        img = nib.load(str(mapa("t2")))
        nib.save(nib.Nifti1Image(np.where(np.asarray(img.dataobj) == 1, 0, np.asarray(img.dataobj)).astype(np.uint8), img.affine), str(mapa("t2")))
        estado, _, casos = self.exportar()
        self.assertEqual([c["origem"]["acervo"] for c, _, _ in casos], ["A"])
        self.assertEqual([p["caso"] for p in estado["pulados"]], [self.casos["t1"], self.casos["t2"]])
        self.assertRegex(estado["pulados"][0]["motivo"], "ilegível")
        self.assertRegex(estado["pulados"][1]["motivo"], "plano mediano")

    def test_prioridade_e_contencao(self):
        """Três estruturas no mesmo voxel: a prioridade tira a de fora, mas quem está dentro dela continua certo."""
        info = ler_json(self.pasta / "projeto.json")
        terceira = dict(info["estruturas"][1], id="vizinha", nome="Vizinha", valor=3)
        info["estruturas"][1]["dentro_de"] = self.eid
        gravar_json(self.pasta / "projeto.json", dict(info, estruturas=info["estruturas"] + [terceira]))
        de_dentro, vizinha = bloco((24, 30), (14, 20), (12, 20)), bloco((26, 45), (12, 18), (10, 18))
        self.desenhar("t1", self.eid, ALVO)
        self.desenhar("t1", self.outra, de_dentro)
        self.desenhar("t1", "vizinha", vizinha)

        estado, d, casos = self.exportar(lambda opcoes: 3 if set(opcoes) == {1, 3} else 2)
        self.assertEqual([p["motivo"] for p in estado["pulados"] if "fora de" in p["motivo"]], [])
        r = np.asarray(casos[0][2].dataobj)
        np.testing.assert_array_equal(r == 2, de_dentro)
        np.testing.assert_array_equal(r == 3, vizinha & ~de_dentro)
        np.testing.assert_array_equal(np.isin(r, [1, 2]), ALVO & ~(vizinha & ~de_dentro))
        self.ida_e_volta(d, [r])

    def test_conflito_que_a_prioridade_anterior_resolveu(self):
        info = ler_json(self.pasta / "projeto.json")
        info["estruturas"][0]["sobrepoe"] = [self.outra]
        gravar_json(self.pasta / "projeto.json", dict(info, estruturas=info["estruturas"] + [dict(info["estruturas"][1], id="terceira", nome="Terceira", valor=3)]))
        self.desenhar("t1", self.eid, bloco((20, 40), (11, 26), (8, 20)))
        self.desenhar("t1", self.outra, bloco((20, 40), (11, 26), (16, 32)))
        self.desenhar("t1", "terceira", bloco((39, 45), (12, 18), (17, 19)))
        _, _, casos = self.exportar(min)
        self.assertEqual({k["voxels"] > 0 for k in casos[0][0]["sobreposicao_voxels"]}, {True})

    def test_rotulo_cabe_em_um_byte(self):
        """O teto de 255 vale para o valor que sai, com as sobreposições; antes dele, a conversão virava fundo sem avisar."""
        import forge_exportar as X
        def regioes(n, pares):
            est = [dict(id=f"e{v}", nome=f"E{v}", valor=v) for v in range(1, n + 1)]
            for a, b in pares:
                est[a - 1].setdefault("sobrepoe", []).append(f"e{b}")
            return X.Regioes(est)
        k = lambda *v: frozenset(v)
        self.assertEqual(regioes(255, []).tabela([k(), k(255)], [9, 1]).tolist(), [0, 255])
        self.assertEqual(regioes(254, [(1, 2)]).tabela([k(), k(1), k(1, 2)], [9, 1, 1]).tolist(), [0, 1, 255])
        with self.assertRaisesRegex(ValueError, "passam de 255 valores"):
            regioes(255, [(1, 2)]).tabela([k(), k(1, 2)], [9, 1])

        r = regioes(253, [(1, 2), (3, 4), (5, 6)])
        self.assertEqual(r.tabela([k(), k(1, 2), k(5, 6)], [9, 1, 0]).tolist(), [0, 254, 0])
        self.assertEqual(r.tabela([k(), k(3, 4), k(1, 2)], [9, 1, 1]).tolist(), [0, 255, 254])
        with self.assertRaisesRegex(ValueError, "passam de 255 valores"):
            r.tabela([k(), k(5, 6)], [9, 1])
        for valores in ((1, 256), (0, 1), (1, 1)):
            with self.assertRaisesRegex(ValueError, "de 1 a 255"):
                X.Regioes([dict(id=f"e{n}", nome=f"E{n}", valor=v) for n, v in enumerate(valores)])

    def test_exportacao_para_no_teto_do_rotulo(self):
        import forge_exportar as X
        self.ficha(estruturas={self.eid: dict(sobrepoe=[self.outra])})
        self.desenhar("t1", self.eid, bloco((44, 50), (30, 36), (10, 14)))
        self.desenhar("t1", self.outra, bloco((44, 50), (34, 40), (10, 14)))
        for lados in (None, dict(orgaos=["osso"], margem_mm=6)):
            self.ficha(cada_lado_e_um_caso=lados)
            self.assertEqual(sorted(np.unique(self.exportar()[2][0][2].dataobj).tolist()), [0, 1, 2, 3])
            with patch.object(X, "ROTULO_MAX", 2), self.assertRaisesRegex(ValueError, "passam de 2 valores"):
                self.exportar()

    def test_vazia_so_entra_confirmada(self):
        for t in ("t1", "t2"):
            self.desenhar(t, self.eid, ALVO)
        nada = np.zeros(FORMA, bool)
        with self.assertRaisesRegex(Conflito, "está vazia") as recusa:
            self.desenhar("t1", self.outra, nada)
        self.assertEqual(recusa.exception.dados, dict(vazia=True))
        self.assertFalse(list(self.pasta.rglob("Outra_revisada.nii.gz")))
        for t in ("t1", "t2"):
            self.desenhar(t, self.outra, nada, vazia=True)

        arq = self.pasta / "casos" / self.casos["t2"] / f"revisao/ficha_{self.outra}.json"
        gravar_json(arq, {k: v for k, v in ler_json(arq).items() if k != "vazio_confirmado"})
        resumo = self.f.resumo_projetos()[0]
        self.assertEqual((resumo["revisados"], [e["revisados"] for e in resumo["por_estrutura"]]), (1, [2, 1]))
        self.assertEqual(resumo["vazias_a_confirmar"], [dict(caso=self.casos["t2"], original="t2", estrutura="Outra")])
        self.assertEqual(self.f.estado_caso(self.f.projeto(self.pid), dict(id=self.casos["t2"], acervo="A", original="t2"))["estado"], "vazia")
        estado, _, casos = self.exportar()
        self.assertEqual([c["estruturas"][1].get("vazio_confirmado") for c, _, _ in casos], [True])
        self.assertEqual(estado["pulados"][0], dict(caso=self.casos["t2"], motivo="Outra: máscara vazia, a confirmar na Forja"))

        gravar_json(arq, dict(ler_json(arq), status="duvida"))
        caso = self.f.estado_caso(self.f.projeto(self.pid), dict(id=self.casos["t2"], acervo="A", original="t2"))
        self.assertEqual((caso["estado"], caso["exportavel_com_duvida"]), ("duvida", False))
        self.desenhar("t2", self.outra, nada, vazia=True)
        self.assertEqual(self.f.resumo_projetos()[0]["vazias_a_confirmar"], [])

    def test_o_medico_grava_durante_a_exportacao(self):
        for t in ("t1", "t2", "t3"):
            self.desenhar(t, self.eid, ALVO)
            self.desenhar(t, self.outra, BEXIGA)
        from forge_exportar import Exportacao
        ordem, original = [], Exportacao.gravar

        def gravar(exp, **campos):
            original(exp, **campos)
            if campos.get("atual"):
                ordem.append(campos["atual"])
                if len(ordem) == 1:
                    fio.start()
        fio = threading.Thread(target=lambda: (self.desenhar("t1", self.eid, RETO), ordem.append("gravou")), daemon=True)
        with patch.object(Exportacao, "gravar", gravar):
            estado, _, casos = self.exportar()
        fio.join(30)
        self.assertEqual(len(casos), 3, estado["pulados"])
        self.assertLess(ordem.index("gravou"), ordem.index(self.casos["t3"]), ordem)

        np.testing.assert_array_equal(np.asarray(casos[0][2].dataobj) == 1, ALVO)

    def licencas_com_rede(self, tc, partir):
        """As licenças do conjunto quando só esta TC está pronta e o rascunho dela saiu de uma rede CC BY-SA."""
        gravar_json(self.pasta / "casos" / self.casos[tc] / "automatico/ficha_x.json",
                    dict(arquivo="CTV.nii.gz", redes=[dict(nome="Rede de teste", uso="alvo", licenca="CC BY-SA 4.0", fonte="https://exemplo.org")]))
        partir()
        self.desenhar(tc, self.outra, BEXIGA)
        estado, d, casos = self.exportar()
        self.assertEqual([c["caso"] for c, _, _ in casos], ["Forge_00001"])
        texto = (d / "LICENCAS.md").read_text(encoding="utf-8")
        self.assertEqual("Rede de teste" in texto, "**CC BY-SA 4.0** obrigatória" in texto)
        return texto

    def test_rede_do_rascunho_segue_pela_segunda_revisao(self):
        self.assertIn("Rede de teste", self.licencas_com_rede("t1", lambda: [self.desenhar("t1", self.eid, ALVO) for _ in range(2)]))

    def test_rede_do_rascunho_segue_pela_receita(self):
        for do_zero in (False, True):
            def receita():
                self.f.aplicar_receita(self.pid, dict(estrutura=self.eid, origem=self.casos["t1"], do_zero=do_zero, casos=[self.casos["t2"]],
                                                      passos=[dict(op="operacao", operacao="somar", estrutura="orgao:reto", margem_mm=3)]))
                ab = self.f.abrir_caso(self.pid, self.casos["t2"], self.eid)
                self.assertRegex(ab["meta"]["partida"]["arquivo"], "_receita")
                self.desenhar("t2", self.eid, ALVO | RETO)
            self.assertEqual("Rede de teste" in self.licencas_com_rede("t2", receita), not do_zero)
            self.setUp()

    def test_orientacoes_misturadas_saem_iguais(self):
        arq = self.f.dados / "acervo_tc/t2/ct.nii.gz"
        img = nib.load(str(arq))
        dados = np.asarray(img.dataobj)
        virada = np.diag([-SP[0], -SP[1], SP[2], 1.0])
        virada[:3, 3] = [(FORMA[0] - 1) * SP[0], (FORMA[1] - 1) * SP[1], 0]
        nib.save(nib.Nifti1Image(dados[::-1, ::-1], virada), str(arq))
        nib.save(nib.Nifti1Image(ALVO[::-1, ::-1].astype(np.uint8), virada), str(self.pasta / "casos" / self.casos["t2"] / "automatico/CTV.nii.gz"))
        nib.save(nib.Nifti1Image(np.zeros(FORMA, np.uint8), virada), str(self.f.dados / "derivados/A/t2/orgaos.nii.gz"))
        for t in ("t1", "t2"):
            self.desenhar(t, self.eid, ALVO)
            self.desenhar(t, self.outra, OSSO)
        gravada = nib.load(str(self.pasta / "casos" / self.casos["t2"] / "revisao/CTV_revisada.nii.gz"))
        self.assertEqual(nib.aff2axcodes(gravada.affine), ("L", "P", "S"))
        np.testing.assert_array_equal(np.asarray(gravada.dataobj) > 0, ALVO[::-1, ::-1])
        _, _, casos = self.exportar()
        for c, img, r in casos:
            self.assertEqual(nib.aff2axcodes(img.affine), ("R", "A", "S"))
            np.testing.assert_allclose(r.affine, img.affine)
            np.testing.assert_array_equal(np.asarray(r.dataobj), np.where(ALVO, 1, np.where(OSSO, 2, 0)))


class Servico(unittest.TestCase):
    """O servidor local: um processo de cada vez, pedidos com tamanho são, a porta de um só e projeto arquivado fora da vista."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.d = Path(temp.name) / "dados"
        self.f, self.pid, (self.eid, _), self.casos, self.pasta = montar(self.d)
        self.fora = Path(temp.name) / "fora"
        self.fora.mkdir()

    def servir(self):
        srv = S.Servidor(("127.0.0.1", 0), S.criar_handler(self.f))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def test_amostra_para_na_quarta_miniatura(self):
        tcs = [f"t{i}" for i in range(1, 9)]
        f, pid, _, casos, _ = montar(self.d.parent / "oito", tcs, ())
        for t in tcs[1:]:
            (f.dados / "derivados/A" / t / "miniatura.png").write_bytes(b"x")
        olhadas, original = [], f.arquivo_miniatura
        with patch.object(f, "arquivo_miniatura", lambda proj, c: olhadas.append(c["original"]) or original(proj, c)):
            resumo = f.resumo_projetos()[0]
        self.assertEqual(resumo["amostra"], [casos[t] for t in tcs[1:5]])
        self.assertEqual(olhadas, tcs[:5])
        self.assertEqual([e["id"] for e in f.estados_dos_casos(f.projeto(pid), [])], [])

    def test_a_lista_so_refaz_o_caso_que_mudou(self):
        conferidos, conta, tc = [], self.f.estado_caso, self.d / "acervo_tc"

        def volta():
            conferidos.clear()
            proj = self.f.projeto(self.pid)
            return [e["estado"] for e in self.f.estados_dos_casos(proj, proj["casos"])], sorted(conferidos)
        with patch.object(self.f, "estado_caso", lambda proj, c: conferidos.append(c["original"]) or conta(proj, c)):
            self.assertEqual(volta(), (["rascunho_ia", "rascunho_ia", "vazio"], ["t1", "t2", "t3"]))
            self.assertEqual(volta(), (["rascunho_ia", "rascunho_ia", "vazio"], []))
            (self.pasta / "casos" / self.casos["t2"] / "automatico/CTV.nii.gz").unlink()
            self.assertEqual(volta(), (["rascunho_ia", "vazio", "vazio"], ["t2"]))
            nib.save(nib.Nifti1Image(np.zeros(FORMA, np.int16), np.eye(4)), str(tc / "t1/ct.nii.gz"))
            self.assertEqual(volta()[1], ["t1"])
            guardada = (tc / "t3/ct.nii.gz").rename(tc / "t3/fora.nii.gz")
            self.assertEqual([volta()[1], volta()[1]], [["t3"], []])
            guardada.rename(tc / "t3/ct.nii.gz")
            self.assertEqual([volta()[1], volta()[1]], [["t3"], []])

    def test_dois_pedidos_abrem_um_processo(self):
        abertos = []

        class Processo:
            pid = 1

            def __init__(p, args, stdout, **_):
                time.sleep(0.1)
                abertos.append(stdout)

            def poll(p):
                return None
        fonte = next(f["id"] for f in ler_json(APP / "forge_fontes.json")["fontes"] if f["tipo"] == "zenodo")
        lancar = dict(lote=lambda: self.f.lote_iniciar(self.pid), exportacao=lambda: self.f.exportar(self.pid, {}),
                      importacao=lambda: self.f.importar_iniciar(dict(pasta=str(self.fora), nome="x")), download=lambda: self.f.baixar_iniciar(dict(fontes=[fonte])))
        with patch.object(S.subprocess, "Popen", Processo), patch.object(S, "achar_local_suite", return_value=Path("suite")):
            for nome, faz in lancar.items():
                with self.subTest(nome):
                    abertos.clear()
                    juntos, respostas = threading.Barrier(2), []

                    def pedir():
                        juntos.wait()
                        try:
                            faz()
                            respostas.append("")
                        except ValueError as erro:
                            respostas.append(str(erro))
                    linhas = [threading.Thread(target=pedir) for _ in range(2)]
                    [t.start() for t in linhas]
                    [t.join() for t in linhas]
                    self.assertEqual((len(abertos), abertos[0].closed), (1, True))
                    self.assertRegex(max(respostas), "Já há um")

    def test_servidor_novo_sabe_do_trabalho_em_curso(self):
        """O processo aberto por um servidor que já fechou continua, e a trava dele é o que o seguinte enxerga."""
        novo, acervo = Forge(dict(dados=self.d, revisor="Teste")), self.d / "acervo"
        estados = dict(lote=(self.pasta, lambda: novo.lote_estado(self.pid)), exportacao=(self.pasta, lambda: novo.exportacao_estado(self.pid)),
                       importacao=(acervo, novo.importacao_estado), download=(acervo, novo.download_estado), transporte=(acervo, novo.transporte_estado))
        for nome, (pasta, estado) in estados.items():
            with self.subTest(nome):
                self.assertFalse(estado()["rodando"])
                self.assertFalse((pasta / f".{nome}.lock").exists())
                with trava(pasta, nome):
                    self.assertTrue(estado()["rodando"])
                self.assertFalse(estado()["rodando"])
        with trava(self.pasta, "exportacao"), self.assertRaisesRegex(ValueError, "Já há uma exportação"):
            novo.exportar(self.pid, {})
        with trava(acervo, "transporte"), self.assertRaisesRegex(ValueError, "pacote offline"):
            novo.importar_iniciar(dict(pasta=str(self.fora), nome="x"))

    def test_tamanho_do_pedido(self):
        porta = self.servir().server_address[1]

        def pedir(cabecalho, corpo=b"{}", fechar=False):
            with socket.create_connection(("127.0.0.1", porta), 20) as s:
                s.sendall(f"POST /api/projetos HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Forge-Acao: 1\r\n{cabecalho}\r\n\r\n".encode() + corpo)
                if fechar:
                    s.shutdown(socket.SHUT_WR)
                resposta = b""
                try:
                    while b"}" not in resposta:
                        parte = s.recv(4096)
                        if not parte:
                            break
                        resposta += parte
                except ConnectionError:
                    pass
                return int(resposta.split()[1]), resposta.decode("utf-8")
        for texto in ("-1", "abc", "1_0", "+2"):
            self.assertEqual(pedir("Content-Length: " + texto)[0], 400, texto)
        self.assertEqual(pedir(f"Content-Length: {S.CORPO_MAX + 1}")[0], 413)
        self.assertEqual(pedir("Transfer-Encoding: chunked")[0], 400)
        self.assertEqual(pedir("Content-Length: 50", fechar=True)[0], 400)
        self.assertIn("nome do projeto", pedir("Content-Length: 2")[1])

    def test_uma_porta_um_servidor(self):
        srv = self.servir()
        porta = srv.server_address[1]
        with self.assertRaises(OSError):
            S.Servidor(("127.0.0.1", porta), S.criar_handler(self.f))
        outro = S.abrir_servidor(porta, S.criar_handler(self.f))
        self.addCleanup(outro.server_close)
        self.assertNotIn(outro.server_address[1], (0, porta))

    def test_pacote_parado_e_encerrado(self):
        (self.fora / "forge_offline.py").write_text("import sys, time\nmodo = sys.argv[1]\nif modo == 'parado':\n    time.sleep(60)\n"
                                                    "for n in range(12):\n    print(n)\n    time.sleep(.5)\nif modo == 'erro':\n    raise ValueError('não coube')\nprint('saída')\n", encoding="utf-8")
        self.f.PACOTE_PASSO_S, self.f.PACOTE_PARADO_S = 0.2, 5.0

        def rodar(modo):
            self.f._transporte(modo, self.fora)
            self.assertTrue(self.f.transporte_estado()["rodando"])
            fim = time.monotonic() + 40
            while self.f.transporte_estado()["rodando"] and time.monotonic() < fim:
                time.sleep(0.1)
            return self.f.transporte_estado()
        with patch.object(S, "APP", self.fora):
            self.assertEqual(rodar("lento"), dict(rodando=False, modo="lento", resultado="saída"))
            self.assertRegex(rodar("erro")["erro"], "não coube")
            self.assertRegex(rodar("parado")["erro"], "parou de responder")

    def test_indexacao_e_script_com_prazo(self):
        import subprocess
        import forge_baixar
        import forge_lote
        estouro = subprocess.TimeoutExpired("x", 1)
        with patch.object(subprocess, "run", side_effect=estouro) as rodar:
            with self.assertRaisesRegex(OSError, "6 horas"):
                forge_baixar.indexar_acervos(self.d, ["A"])
            with self.assertRaisesRegex(RuntimeError, "60 minutos"):
                forge_lote.Lote.rodar_script(None, "da_sulco.py")
        self.assertTrue(all(c.kwargs["timeout"] for c in rodar.call_args_list))

    def test_projeto_arquivado(self):
        import urllib.error
        import urllib.request
        antes = {p: p.read_bytes() for p in self.pasta.rglob("*") if p.is_file()}
        arq = self.d / "forge_projetos.json"
        reg = ler_json(arq)
        reg["projetos"][0]["arquivado"] = True
        reg["fontes_proibidas_padrao"] = [reg["projetos"][0]["pasta"]]
        gravar_json(arq, reg)
        base = f"http://127.0.0.1:{self.servir().server_address[1]}/api/"
        with urllib.request.urlopen(base + "projetos") as r:
            self.assertEqual(json.loads(r.read()), [])
        for rota in (f"projeto/{self.pid}", f"projeto/{self.pid}/lote", f"projeto/{self.pid}/exportacao", f"caso/{self.pid}/{self.casos['t1']}/meta"):
            with self.assertRaises(urllib.error.HTTPError) as recusa:
                urllib.request.urlopen(base + rota)
            with recusa.exception as resposta:
                self.assertEqual(resposta.code, 404, rota)
                self.assertIn("arquivado", json.loads(resposta.read())["erro"])

        novo = self.f.criar_projeto(dict(nome="Alvo de teste", casos=[dict(id="t1", acervo="A")], estruturas=[dict(nome="CTV")]))["id"]
        self.assertNotEqual(novo, self.pid)
        proj = self.f.projeto(novo)
        with self.assertRaisesRegex(PermissionError, "sala limpa"):
            self.f.conferir_origem(proj, self.pasta / "projeto.json", self.d / "acervo_tc/t1")
        self.assertEqual(antes, {p: p.read_bytes() for p in antes})
        reg = ler_json(arq)
        reg["projetos"][0].pop("arquivado")
        gravar_json(arq, reg)
        self.assertEqual([p["id"] for p in self.f.resumo_projetos()], [self.pid, novo])


class FichasDosProjetos(unittest.TestCase):
    """As fichas dos projetos de CTV citam órgãos e cadeias que existem no mapa. Só na oficina: a pasta de treino não vai no app."""

    def setUp(self):
        self.pasta = RAIZ / "forge/treino/ctv"
        if not (self.pasta / "projetos.py").is_file():
            self.skipTest("fichas dos projetos só na oficina")
        sys.path.insert(0, str(self.pasta))
        self.addCleanup(sys.path.remove, str(self.pasta))

    def test_chaves_existem(self):
        import orgaos
        import projetos
        chaves = {o["chave"] for o in orgaos.dicionario().values()}
        for pid, p in projetos.PROJETOS.items():
            ids = [e["id"] for e in p["estruturas"]]
            self.assertEqual((len(ids), sorted(e["valor"] for e in p["estruturas"])), (len(set(ids)), list(range(1, len(ids) + 1))), pid)
            for campo in ("orgaos_visiveis", "orgaos_travados", "orgaos_contexto_3d", "orgaos_fora_do_3d", "inicio_em", "marcos"):
                self.assertEqual([c for c in p.get(campo, []) if c not in chaves], [], f"{pid}: {campo}")
            self.assertEqual([c for c in p["regiao_trabalho"]["orgaos"] if c not in chaves], [], pid)
            B.seis_lados(p["regiao_trabalho"]["margem_mm"])
            for e in p["estruturas"]:
                self.assertIn(e.get("dentro_de", ids[0]), ids)
                self.assertLessEqual(set(e.get("sobrepoe", [])), set(ids) - {e["id"]})
                self.assertTrue(e["ajuda"] and 0.5 <= e["pincel_mm"] <= 60, e["id"])


class Discos(unittest.TestCase):
    """O disco achado por código barra as cadeias e o alvo. Só na oficina: a pasta de treino não vai no app."""

    def setUp(self):
        pasta = RAIZ / "forge/treino/ctv"
        if not pasta.is_dir():
            self.skipTest("a pasta de treino só existe na oficina")
        sys.path.insert(0, str(pasta))
        self.addCleanup(sys.path.remove, str(pasta))

    def test_entre_as_vertebras_e_so_partes_moles(self):
        import drenagens
        mm, z, y, x = (1.5,) * 3, *np.ogrid[:70, :60, :60]
        corpo = (np.abs(y - 36) <= 10) & (np.abs(x - 30) <= 14)
        org = dict(sacrum=corpo & (z < 25), spine=corpo & (z >= 33) & (z < 58))
        org.update({n: np.zeros((70, 60, 60), bool) for n in drenagens.VASOS.values()})
        certo = np.broadcast_to(corpo & (z >= 25) & (z < 33), (70, 60, 60))
        ct = np.where(certo | org["sacrum"] | org["spine"], 80, -100).astype(np.int16)
        d = drenagens.discos(ct, org, mm)
        self.assertGreater((d & certo).sum(), .75 * certo.sum())
        self.assertFalse((d & (org["sacrum"] | org["spine"])).any())
        self.assertFalse(d[:, :24].any(), "a gordura da frente não é disco")
        self.assertFalse(d[60:].any(), "acima da última vértebra não há disco")

        org["iliac_artery_left"] = np.broadcast_to((np.abs(y - 28) <= 2) & (np.abs(x - 30) <= 3), (70, 60, 60)) & ~org["sacrum"] & ~org["spine"]
        self.assertFalse((drenagens.discos(ct, org, mm) & org["iliac_artery_left"]).any())

    def test_sem_coluna_no_campo(self):
        import drenagens
        nada = {n: np.zeros((20, 20, 20), bool) for n in ("sacrum", "spine", *drenagens.VASOS.values())}
        self.assertFalse(drenagens.discos(np.zeros((20, 20, 20), np.int16), nada, (1.5,) * 3).any())


class Preparo(unittest.TestCase):
    """O que monta os projetos de CTV: refaz só o que mudou e nunca toca no que é do médico. Só na oficina."""

    FORMA, AFF = (60, 50, 60), np.array([[2., 0, 0, -60], [0, 2., 0, -50], [0, 0, 2., 0], [0, 0, 0, 1]])

    def setUp(self):
        pasta = RAIZ / "forge/treino/ctv"
        if not (pasta / "montar.py").is_file():
            self.skipTest("preparo só na oficina")
        sys.path.insert(0, str(pasta))
        self.addCleanup(sys.path.remove, str(pasta))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        r = Path(temp.name)
        self.acervo, self.dados, self.preparo, self.plano = r / "acervo", r / "dados", r / "preparo", r / "plano.json"
        import orgaos
        cheias = dict(sacrum=((25, 35), (5, 12), (20, 45)), hip_left=((5, 15), (10, 30), (10, 45)), hip_right=((45, 55), (10, 30), (10, 45)), urinary_bladder=((22, 38), (25, 38), (12, 25)),
                      colon=((27, 33), (14, 20), (10, 50)))
        for s in ("s1", "s2"):
            self.nii(np.zeros(self.FORMA, np.int16), self.acervo / s / "ct.nii.gz")
            for n in orgaos.TOTAL:
                self.nii(self.caixa(*cheias[n]) if n in cheias else np.zeros(self.FORMA, np.uint8), self.acervo / s / f"segmentations/{n}.nii.gz")
        gravar_json(self.dados / "acervo/acervos.json", dict(acervos=[dict(id="totalsegmentator_v201", nome="TS", raiz=str(self.acervo), formato="pastas", tc="{id}/ct.nii.gz",
                                                                           licenca="CC BY 4.0", classe_licenca="aberta")]))
        gravar_json(self.dados / "forge_projetos.json", dict(projetos=[]))
        gravar_json(self.plano, dict(pelve=[dict(acervo="totalsegmentator_v201", id=s, sexo="m") for s in ("s1", "s2")] + [dict(acervo="totalsegmentator_v201", id="s3", sexo="f")]))

    def nii(self, arr, destino):
        destino.parent.mkdir(parents=True, exist_ok=True)
        nib.save(nib.Nifti1Image(arr, self.AFF), str(destino))

    def caixa(self, x, y, z):
        m = np.zeros(self.FORMA, np.uint8)
        m[slice(*x), slice(*y), slice(*z)] = 1
        return m

    def rodar(self, *so):
        import argparse
        import concurrent.futures as cf
        import contextlib
        import montar
        a = argparse.Namespace(dados=self.dados, plano=self.plano, acervo=self.acervo, preparo=self.preparo, so=list(so) or ["ctv_reto_masculino"], ids=None, processos=1, revisor="T")
        texto = io.StringIO()
        with patch.object(montar.cf, "ProcessPoolExecutor", cf.ThreadPoolExecutor), contextlib.redirect_stdout(texto):
            montar.main(a)
        return texto.getvalue()

    def pelve(self, sid, m):
        for n in ("ctv_reto", "uniao_reto", "mesorreto", "anatomia", "cadeias", "drenagens"):
            self.nii(m, self.preparo / f"pelve/{sid}/{n}.nii.gz")
        for n in ("ficha", "ficha_ctv_reto"):
            gravar_json(self.preparo / f"pelve/{sid}/{n}.json", dict(redes=[dict(nome="Rede", uso="reto", licenca="CC BY 4.0")]))
        gravar_json(self.preparo / f"pelve/{sid}/ficha_drenagens.json", dict(marcos=dict(promontorio=30)))

    def test_so_o_que_mudou_e_nunca_o_do_medico(self):
        uniao = self.caixa((20, 40), (12, 24), (12, 40))
        self.pelve("s1", uniao)
        self.assertIn("1 com rascunho", self.rodar())
        pid, forge = "ctv_reto_masculino", Forge(dict(dados=self.dados, revisor="T"))
        casos = {c["original"]: c["id"] for c in forge.projeto(pid)["casos"]}
        auto = self.dados / f"projetos/{pid}/casos" / casos["s1"] / "automatico"
        rascunho = next(auto.glob("CTV*.nii.gz"))
        np.testing.assert_array_equal(np.asarray(nib.load(str(rascunho)).dataobj), uniao)

        marcas = lambda: {p: p.stat().st_mtime_ns for p in self.dados.rglob("*") if p.is_file() and not p.name.startswith(".") and p.suffix != ".lock"}
        antes = marcas()
        self.assertEqual(self.rodar().count("em dia"), 2)
        self.assertEqual({p.name for p, t in marcas().items() if antes.get(p) != t}, set())

        info = ler_json(self.dados / f"projetos/{pid}/projeto.json")
        gravar_json(self.dados / f"projetos/{pid}/projeto.json", dict(info, licenca_alvo="CC BY 4.0"))
        self.rodar("ctv_canal_anal_masculino")
        outra = self.dados / "derivados/totalsegmentator_v201/s1/miniatura_ctv_canal_anal_masculino.png"
        velha = outra.read_bytes()
        self.nii(self.caixa((10, 50), (15, 38), (2, 50)), self.acervo / "s1/segmentations/urinary_bladder.nii.gz")
        self.rodar()
        self.assertEqual(ler_json(self.dados / f"projetos/{pid}/projeto.json")["licenca_alvo"], "CC BY 4.0")
        self.assertNotEqual(outra.read_bytes(), velha)

        eid = "ctv_reto"
        ab = forge.abrir_caso(pid, casos["s1"], eid)
        m = np.zeros(ab["meta"]["forma"], np.uint8)
        m[5:9, 5:9, 5:9] = 1
        forge.salvar(pid, casos["s1"], m.tobytes(order="F") + b"{}", "rascunho", da_tela(ab, eid), eid, ab["meta"]["caixa"])
        from forge_servidor import arquivos_da_estrutura
        proj = forge.projeto(pid)
        arqs = arquivos_da_estrutura(proj, next(e for e in proj["estruturas"] if e["id"] == eid))
        caso = auto.parent
        (caso / arqs["reserva"]).parent.mkdir(parents=True, exist_ok=True)
        (caso / arqs["rascunho"]).replace(caso / arqs["reserva"])
        self.pelve("s1", self.caixa((20, 40), (12, 20), (12, 40)))
        self.rodar()
        np.testing.assert_array_equal(np.asarray(nib.load(str(rascunho)).dataobj), uniao)

    def test_rascunho_de_receita_antiga_nao_fica_na_tela(self):
        uniao = self.caixa((20, 40), (12, 24), (12, 40))
        pid = "ctv_reto_masculino"
        partidas = lambda: {c["original"]: sorted(c.get("partidas") or {}) for c in ler_json(self.dados / f"projetos/{pid}/projeto.json")["casos"]}
        self.pelve("s1", uniao * 2)
        self.pelve("s2", uniao * 2)
        self.rodar()
        self.assertEqual(partidas(), dict(s1=["ctv_reto", "mesorreto"], s2=["ctv_reto", "mesorreto"]))
        forge = Forge(dict(dados=self.dados, revisor="T"))
        casos = {c["original"]: c["id"] for c in forge.projeto(pid)["casos"]}

        ab = forge.abrir_caso(pid, casos["s2"], "mesorreto")
        m = np.zeros(ab["meta"]["forma"], np.uint8)
        m[5:9, 5:9, 5:9] = 1
        forge.salvar(pid, casos["s2"], m.tobytes(order="F") + b"{}", "rascunho", da_tela(ab, "mesorreto"), "mesorreto", ab["meta"]["caixa"])
        for s in ("s1", "s2"):
            self.pelve(s, uniao)
        self.rodar()
        self.assertEqual(partidas(), dict(s1=["ctv_reto"], s2=["ctv_reto", "mesorreto"]))
        for s, fica in (("s1", False), ("s2", True)):
            auto = self.dados / f"projetos/{pid}/casos" / casos[s] / "automatico"
            self.assertEqual([(auto / n).is_file() for n in ("Mesorreto.nii.gz", "ficha_mesorreto.json")], [fica] * 2)

    def test_estrutura_que_saiu_da_tabela_nao_repete_valor(self):
        from forge_exportar import Regioes
        pid = "ctv_reto_masculino"
        arq = self.dados / f"projetos/{pid}/projeto.json"
        self.pelve("s1", self.caixa((20, 40), (12, 24), (12, 40)))
        self.rodar()
        info = ler_json(arq)
        antiga, dele = (dict(id=i, nome=n, valor=v, origem="desenho", cor="#ff8800") for i, n, v in (("ctv_antigo", "CTV antigo", 1), ("do_medico", "Do médico", 9)))
        gravar_json(arq, dict(info, estruturas=info["estruturas"] + [antiga, dele]))
        self.rodar()
        estruturas = ler_json(arq)["estruturas"]
        self.assertEqual([e["id"] for e in estruturas], ["ctv_reto", "mesorreto", "do_medico"])
        Regioes(estruturas)

        gravar_json(arq, dict(info, estruturas=info["estruturas"] + [antiga]))
        forge = Forge(dict(dados=self.dados, revisor="T"))
        caso = next(c["id"] for c in forge.projeto(pid)["casos"] if c["original"] == "s1")
        ab = forge.abrir_caso(pid, caso, "ctv_antigo")
        m = np.zeros(ab["meta"]["forma"], np.uint8)
        m[5:9, 5:9, 5:9] = 1
        forge.salvar(pid, caso, m.tobytes(order="F") + b"{}", "revisado", da_tela(ab, "ctv_antigo"), "ctv_antigo", ab["meta"]["caixa"])
        self.rodar()
        self.assertIn("ctv_antigo", [e["id"] for e in ler_json(arq)["estruturas"]])

    def test_gabarito_pela_metade_nao_vira_mapa(self):
        (self.acervo / "s1/segmentations/rib_left_3.nii.gz").unlink()
        texto = self.rodar()
        self.assertRegex(texto, "s1: falhou, ValueError: o gabarito veio pela metade: faltam 1 máscaras, a começar por rib_left_3")
        self.assertFalse((self.dados / "derivados/totalsegmentator_v201/s1/orgaos.nii.gz").is_file())

    def test_preparo_estragado_nao_segura_o_projeto(self):
        for s in ("s1", "s2"):
            self.pelve(s, self.caixa((20, 40), (12, 24), (12, 40)))
        import projetos
        alvo = next(x for x in projetos.PROJETOS["ctv_reto_masculino"]["estruturas"] if x["id"] == "ctv_reto")
        (self.preparo / "pelve/s1" / next(iter(alvo["rascunho"]["arquivos"]))).write_bytes(b"pela metade")
        texto = self.rodar()
        self.assertRegex(texto, "ctv_reto_masculino, s1, ctv_reto: sem rascunho")
        self.assertRegex(texto, "ctv_reto_masculino: 2 TCs, 1 com rascunho")

    def test_o_plano_diz_o_lado_do_musculo(self):
        """Vendo meio corpo, a rede chama o peitoral direito de esquerdo."""
        import argparse
        import torax
        try:
            from totalsegmentator.map_to_binary import class_map
        except ImportError:
            self.skipTest("sem o TotalSegmentator")
        rede = {n: k for k, n in class_map["abdominal_muscles"].items()}
        for n, c in dict(clavicula_left=((5, 25), (30, 34), (48, 52)), clavicula_right=((35, 55), (30, 34), (48, 52)), sternum=((28, 32), (36, 40), (20, 46)),
                         scapula_left=((3, 9), (8, 14), (30, 50)), scapula_right=((51, 57), (8, 14), (30, 50))).items():
            self.nii(self.caixa(*c), self.acervo / f"s1/segmentations/{n}.nii.gz")
        peito = self.caixa((8, 52), (38, 44), (30, 44)).astype(bool)

        def rodar(tarefa, img, pasta, a):
            self.assertEqual(tarefa, "abdominal_muscles")
            x0 = int(round((img.affine[0, 3] + 60) / 2))
            z0 = int(round(img.affine[2, 3] / 2))
            dentro = peito[x0:x0 + img.shape[0], :, z0:z0 + img.shape[2]]
            return np.where(dentro, rede["pectoralis_major_left"], 0).astype(np.uint8)
        a = argparse.Namespace(acervo=self.acervo, saida=self.preparo / "torax", refazer=False, so="musculos", threads=1, placa=None, passo=.5)
        with patch.object(torax, "rodar", rodar):
            torax.um("s1", a)
        r = np.asarray(nib.load(str(self.preparo / "torax/s1/anatomia.nii.gz")).dataobj)
        np.testing.assert_array_equal(r > 0, peito)
        np.testing.assert_array_equal(np.unique(r[30:]), [0, 3])
        np.testing.assert_array_equal(np.unique(r[:30]), [0, 4])


    def mapa(self, **orgaos):
        import orgaos as tabela
        m = np.zeros(self.FORMA, np.uint8)
        for nome, onde in orgaos.items():
            m[self.caixa(*onde) > 0] = tabela.VALOR[nome]
        return m, tabela.VALOR

    def test_o_aviso_do_codigo_vai_para_a_ficha_do_caso(self):
        self.pelve("s1", self.caixa((20, 40), (12, 24), (12, 40)))
        ficha = self.preparo / "pelve/s1/ficha_ctv_reto.json"
        from forge_servidor import resumo_do_item
        notas = lambda: [resumo_do_item({"sexo": "m"}, c).get("nota") for c in ler_json(self.dados / "projetos/ctv_reto_masculino/projeto.json")["casos"] if c["original"] == "s1"]
        self.rodar()
        self.assertEqual(notas(), [None])
        gravar_json(ficha, dict(ler_json(ficha), ml=dict(ctv=55.8, mesorreto=0.0), avisos=["O reto entrava no osso."]))
        self.rodar()
        self.assertEqual(notas(), ["O mesorreto não se formou nesta TC: o rascunho tem só as cadeias. O reto entrava no osso."])
        gravar_json(ficha, dict(ler_json(ficha), ml=dict(ctv=500, mesorreto=200.0), avisos=[]))
        self.rodar()
        self.assertEqual(notas(), [None], "o aviso antigo ficou no caso")
        self.assertEqual(resumo_do_item({"nota": "do acervo"}, {"nota": "do rascunho"})["nota"], "do acervo do rascunho")
        self.assertEqual(resumo_do_item({}, {}), {})

    def test_o_vaso_fica_com_o_voxel_que_era_do_psoas(self):
        import montar
        mapa, v = self.mapa(iliopsoas_left=((10, 20), (20, 30), (10, 40)), iliac_artery_left=((20, 23), (20, 23), (10, 20)), sacrum=((25, 35), (5, 12), (10, 40)))
        base, fontes = self.preparo / "pelve/s1", {}
        montar.vasos_refeitos(mapa, fontes, base)
        self.assertEqual((int((mapa == v["iliac_artery_left"]).sum()), fontes), (3 * 3 * 10, {}))
        inteiro = self.caixa((18, 26), (20, 23), (10, 40))
        self.nii(inteiro * 2, base / "vasos.nii.gz")
        antes = mapa.copy()
        montar.vasos_refeitos(mapa, fontes, base)
        np.testing.assert_array_equal(mapa == v["iliac_artery_left"], (inteiro > 0) & (antes != v["sacrum"]))
        np.testing.assert_array_equal(mapa == v["iliopsoas_left"], (antes == v["iliopsoas_left"]) & (inteiro == 0))
        np.testing.assert_array_equal(mapa == v["sacrum"], antes == v["sacrum"])
        self.assertEqual(list(fontes), ["iliac_artery_left"])

    def test_orgao_do_protocolo_vale_mais_que_o_gabarito(self):
        import montar
        mapa, v = self.mapa(prostate=((25, 35), (15, 25), (10, 20)), urinary_bladder=((22, 38), (25, 38), (12, 25)), hip_left=((5, 15), (10, 30), (10, 45)))
        base, fontes = self.preparo / "pelve/s1", {}
        nova = self.caixa((12, 33), (15, 28), (12, 22))
        self.nii(nova * 2, base / "protocolo.nii.gz")
        gravar_json(base / "ficha_protocolo.json", dict(rotulos={"1": "rectum", "2": "prostate"}, fontes=dict(rectum="R", prostate="P")))
        antes = mapa.copy()
        montar.do_protocolo(mapa, fontes, base, [2., 2., 2.])
        np.testing.assert_array_equal(mapa == v["prostate"], (nova > 0) & (antes != v["hip_left"]))
        np.testing.assert_array_equal(mapa == v["hip_left"], antes == v["hip_left"])
        self.assertEqual(fontes, dict(prostate="P"))

    def test_utero_que_a_rede_chamou_de_alca(self):
        import protocolos
        ut = np.zeros((6, 40, 40), bool)
        ut[1:5, 10:24, 10:24] = True
        ct = np.full(ut.shape, 40, np.int16)
        corpo, longe = np.zeros_like(ut), np.zeros_like(ut)
        corpo[2:4, 12:22, 12:22] = True
        longe[2:4, 30:38, 5:15] = True
        fica = protocolos.alca_sem_utero(corpo | longe, ut, ct)
        np.testing.assert_array_equal(fica, longe)
        for muda in (dict(gas=True), dict(fora=True)):
            with self.subTest(**muda):
                alca, hu = corpo.copy(), ct.copy()
                if muda.get("gas"):
                    hu[2:4, 14:18, 14:18] = -800
                else:
                    alca[2:4, 12:22, 12:40] = True
                np.testing.assert_array_equal(protocolos.alca_sem_utero(alca, ut, hu), alca)

    def test_faixa_pre_sacral_acompanha_o_osso(self):
        import drenagens
        app = str(RAIZ / "app")
        sys.path.insert(0, app)
        self.addCleanup(sys.path.remove, app)
        mm = np.array([2., 2., 2.])
        sacro = np.zeros((60, 60, 60), bool)
        for z in range(5, 45):
            sacro[z, 40 - z // 4:55, 15:45] = True
        sacro[20:24, 30:40, 24:27] = False
        f = drenagens.faixa_presacral(sacro, dict(promontorio=40, meio=30), mm)
        self.assertFalse((f & sacro).any())
        frente = np.where(sacro.any(1), sacro.argmax(1), -1)
        fundo = np.where(f.any(1), f.argmax(1), 999)
        meio = np.s_[18:40, 20:40]
        espessura = (frente - fundo)[meio] * 2
        self.assertTrue(((espessura >= 8) & (espessura <= 14))[np.abs(np.arange(20, 40) - 25)[None].repeat(22, 0) > 3].all(), espessura)
        self.assertFalse(f[41:].any() or f[:10].any(), "do promontório até 55 mm abaixo")
        self.assertFalse(drenagens.faixa_presacral(np.zeros_like(sacro), dict(promontorio=40, meio=30), mm).any())


class Pacote(unittest.TestCase):
    """O que o app importa e o que a página carrega está no manifesto da montagem; sem isso a Forja instalada não abre."""

    def test_nada_fica_de_fora(self):
        import ast
        import re
        if not (RAIZ / "build/forge_fonte.py").is_file():
            self.skipTest("montagem fora deste pacote")
        sys.path.insert(0, str(RAIZ / "build"))
        self.addCleanup(sys.path.remove, str(RAIZ / "build"))
        import forge_fonte
        falta = [f for f in forge_fonte.MANIFESTO if not (APP / f).is_file()]
        locais = {f.stem for f in APP.glob("*.py")}
        for f in (x for x in forge_fonte.MANIFESTO if x.endswith(".py")):
            for no in ast.walk(ast.parse((APP / f).read_text(encoding="utf-8"))):
                nomes = [a.name for a in no.names] if isinstance(no, ast.Import) else [no.module or ""] if isinstance(no, ast.ImportFrom) else []
                falta += [n + ".py" for n in nomes if n in locais and n + ".py" not in forge_fonte.MANIFESTO]
        pagina = (APP / "web/index.html").read_text(encoding="utf-8")
        falta += [u for u in re.findall(r'(?:src|href)="/?([\w./-]+\.(?:js|css|svg|png))', pagina) if "web/" + u not in forge_fonte.MANIFESTO]
        self.assertEqual(sorted(set(falta)), [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
