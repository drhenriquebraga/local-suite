"""O que o Watcher guarda ao lado da série: aproveitar, recusar o que mudou e nunca deixar arquivo pela metade. As redes são falsas."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
import test_estudo_rodada as base
import engine
import pydicom
import radai_batch as lote
import radai_cache_tasks as cache
import radai_estudo_formato as formato
import radai_guarda as guarda

REGIOES = ("abdome", "pelve")
AUTO = dict(modo="auto")


def perso(cod):
    return dict(modo="perso", protocolos=[cod], tasks={}, tasks_marcadas=[])


class ComGuarda(base.Rodada):
    def setUp(self):
        super().setUp()
        guarda._DESTINOS.clear()
        self.nomes_da_rede, self.aprovado = {}, True
        for alvo, nome, valor in ((guarda, "autorizada", lambda: self.aprovado), (guarda, "FOLGA_GB", 0),
                                  (guarda, "_instalados", lambda _m: []), (lote._cache_motores, "volume_dos_motores", lambda _r: None)):
            p = mock.patch.object(alvo, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        self.serie = base.escrever_serie(self.raiz)

    def com_a_guarda(self):
        """A rede falsa passa pela mesma consulta e pela mesma gravação de `run_ts_task`."""
        falsa = engine.run_ts_task

        def rede(ref, task, device=None, jid=None, cruas=None, caixa=None, **k):
            ctx = engine._contexto_do_cache(ref, task, False, caixa, jid)
            if ctx and ctx["lido"]:
                cruas[task] = engine.MasksCruas(ctx["lido"][0], self.nomes_da_rede[task])
                return {n: cruas[task][n] for n in cruas[task]}
            fora = falsa(ref, task, device, jid, cruas=cruas, caixa=caixa, **k)
            self.nomes_da_rede[task] = {int(i): n for n, i in cruas[task]._nomes.items()}
            engine._gravar_na_serie(ctx, cruas[task]._arr, task, jid, "teste", False)
            return fora
        return mock.patch.object(engine, "run_ts_task", rede)

    def preparar(self, carga, passo, serie=None, job=None):
        with self.redes(REGIOES), self.com_a_guarda(), mock.patch.dict(
                lote._CFG, marcadores=self.marcadores, maquina="TESTE", device="cpu", python_exe=sys.executable, log=self.registro.append):
            return lote.preparar_uma(dict(serie or self.serie, passo=passo, **carga), job if job is not None else {}, self.registro.append)

    def pedir(self, carga, serie=None, **mais):
        s = lote._com_escolhas_da_tela({"series": [guarda.como_a_tela(dict(serie or self.serie, substituir=True, **carga, **mais))]})[0]
        self.pedidas.clear()
        with self.redes(REGIOES), self.com_a_guarda():
            r = lote._uma_serie(s, False, None, "cpu", sys.executable, 60, 60, self.registro.append, self.marcadores, "TESTE", 3600)
        self.assertFalse(r.get("erro"), "%s\n%s" % (r.get("erro"), "\n".join(map(str, self.registro[-25:]))))
        return r

    def contornos(self, r, serie=None):
        ds = pydicom.dcmread(os.path.join((serie or self.serie)["pasta"], r["rs"]))
        nomes = {int(x.ROINumber): str(x.ROIName) for x in ds.StructureSetROISequence}
        return {nomes[int(c.ReferencedROINumber)]: [list(map(float, k.ContourData)) for k in c.get("ContourSequence", ())]
                for c in ds.ROIContourSequence}

    def bom(self, r):
        self.assertEqual(r.get("passo_estado"), guarda.PRONTO, "%s\n%s" % (r, "\n".join(map(str, self.registro[-25:]))))
        return r


class Aproveita(ComGuarda):
    def test_o_protocolo_pedido_depois_sai_igual_sem_rodar_a_rede(self):
        do_zero = self.contornos(self.pedir(perso("prostata"), do_zero=True))
        outra = base.escrever_serie(self.raiz, nome="outra")
        self.pedidas.clear()
        self.bom(self.preparar(AUTO, "auto", outra))
        self.assertEqual([p for p in os.listdir(outra["pasta"]) if p.upper().startswith("RS")], [])
        self.assertTrue(formato.abrir(outra["pasta"], outra["uid"]).camadas)
        preparadas = set(self.pedidas)
        r = self.pedir(perso("prostata"), outra)
        self.assertFalse(preparadas & set(self.pedidas), self.pedidas)
        depois = self.contornos(r, outra)
        self.assertEqual(sorted(do_zero), sorted(depois))
        for n in do_zero:
            self.assertEqual([len(a) for a in do_zero[n]], [len(a) for a in depois[n]], n)
            for a, b in zip(do_zero[n], depois[n]):
                np.testing.assert_allclose(a, b, atol=1e-6, err_msg=n)

        self.pedir(perso("prostata"), outra)
        self.assertEqual(self.pedidas, [])
        self.assertTrue(any("sem rodar rede" in str(x) for x in self.registro))

    def test_a_escolha_preparada_e_a_da_tela_tem_a_mesma_assinatura(self):
        r = self.bom(self.preparar(perso("prostata"), "prostata"))
        self.assertTrue(r["assinatura_da_escolha"])
        self.assertTrue(guarda.entrega_pronta(self.serie["pasta"], self.serie["uid"], r["assinatura_da_escolha"]))
        self.pedir(perso("prostata"))
        self.assertEqual(self.pedidas, [])
        self.assertTrue(any("sem rodar rede" in str(x) for x in self.registro))

    def test_a_edicao_sobrevive_a_outra_rodada(self):
        self.bom(self.preparar(AUTO, "auto"))
        estudo = formato.abrir(self.serie["pasta"], self.serie["uid"])
        nome = estudo.ler(1).estruturas[0]["nome"]
        for e in estudo.ler(1).estruturas:
            self.assertFalse(e["alterada"])
        r = self.pedir(AUTO)
        rt = os.path.join(self.serie["pasta"], r["rs"])
        antes = {e["nome"] for e in estudo.ler(1).estruturas}
        formato.gravar(self.serie["pasta"], self.serie["uid"], [dict(rt=rt, chaves={}, origem={})], ["anatomia"], manter="tudo", trocar=True,
                       editadas=[nome], malhas=False)
        self.bom(self.preparar(perso("prostata"), "prostata"))
        depois = {e["nome"]: e for c in range(1, 9) for e in self.camada(c)}
        self.assertTrue(depois[nome].get("editada"))
        self.assertLessEqual(antes, set(depois))
        self.assertEqual(guarda.resumo(self.serie["pasta"], self.serie["uid"])["editadas"], 1)

    def camada(self, n):
        e = formato.abrir(self.serie["pasta"], self.serie["uid"])
        return e.ler(n).estruturas if n <= e.camadas else []


class Corrigida(ComGuarda):
    """A estrutura corrigida à mão entra na entrega seguinte, e quem pede a do código a recebe."""

    def corrigir(self, *nomes):
        """Encolhe as estruturas pelo meio, como uma edição do Click AI Studio levada ao NIfTI. Devolve os contornos novos."""
        r = self.pedir(AUTO)
        rt = os.path.join(self.serie["pasta"], r["rs"])
        ds = pydicom.dcmread(rt)
        numeros = {int(x.ROINumber): str(x.ROIName) for x in ds.StructureSetROISequence}
        novos = {}
        for c in ds.ROIContourSequence:
            nome = numeros[int(c.ReferencedROINumber)]
            if nome not in nomes:
                continue
            for k in c.ContourSequence:
                p = np.reshape(list(map(float, k.ContourData)), (-1, 3))
                meio = p.mean(0)
                k.ContourData = ["%.4f" % v for v in (meio + (p - meio) * (.6, .6, 1)).ravel()]
            novos[nome] = [list(map(float, k.ContourData)) for k in c.ContourSequence]
        self.assertEqual(set(novos), set(nomes))
        parte = os.path.join(self.raiz, "editada.dcm")
        ds.save_as(parte)
        estudo = formato.abrir(self.serie["pasta"], self.serie["uid"])
        chaves = {e["chave"]: e["nome"] for e in estudo.estruturas if e["nome"] in nomes}
        formato.gravar(self.serie["pasta"], self.serie["uid"], [dict(rt=parte, chaves=chaves, origem={})], ["anatomia"], manter="tudo", trocar=True,
                       editadas=list(nomes), malhas=False)
        return novos

    def descricoes(self, r):
        ds = pydicom.dcmread(os.path.join(self.serie["pasta"], r["rs"]))
        return {str(x.ROIName): str(x.get("ROIDescription", "")) for x in ds.StructureSetROISequence}

    def area(self, aneis):
        return sum(abs(engine._area_assinada(np.reshape(a, (-1, 3))[:, :2])) for a in aneis)

    def conferir(self, r, novos, codigo):
        saiu = self.contornos(r)
        for nome, aneis in novos.items():
            self.assertAlmostEqual(self.area(saiu[nome]), self.area(aneis), delta=.02 * self.area(aneis))
            self.assertIn("Corrigida a mao no Click AI Studio", engine.texto_ascii(self.descricoes(r)[nome]))
            self.assertLess(self.area(saiu[nome]), .5 * self.area(codigo[nome]))
        self.assertEqual(sorted(r["corrigidas"]["entraram"]), sorted(novos))

    def test_entra_no_protocolo_pedido_depois_e_a_do_codigo_continua_a_mao(self):
        import radai_corrigidas
        self.bom(self.preparar(AUTO, "auto"))
        codigo = self.contornos(self.pedir(AUTO))
        figado, baco = (next(n for n in codigo if n.lower().startswith(p)) for p in ("liver", "spleen"))
        novos = self.corrigir(figado, baco)

        self.registro.clear()
        r = self.pedir(AUTO)
        self.assertTrue(any("sem rodar rede" in str(x) for x in self.registro))
        self.conferir(r, novos, codigo)

        r = self.pedir(perso("abdome"))
        self.conferir(r, novos, codigo)
        depois = {e["nome"]: e for e in formato.abrir(self.serie["pasta"], self.serie["uid"]).estruturas}
        self.assertTrue(depois[figado].get("editada"))

        r = self.pedir(perso("abdome"))
        self.conferir(r, novos, codigo)
        self.assertEqual(self.descricoes(r)[figado].count("Corrigida"), 1)

        r = self.pedir(perso("abdome"), sem_corrigidas=True)
        self.assertNotIn("corrigidas", r)
        self.assertAlmostEqual(self.area(self.contornos(r)[figado]), self.area(codigo[figado]), delta=.02 * self.area(codigo[figado]))
        chave = depois[figado]["chave"]
        m = radai_corrigidas.do_codigo(self.serie["pasta"], self.serie["uid"], chave)
        self.assertGreater(int(m.sum()), 2 * depois[figado]["voxels"])
        self.derivadas(r, figado, baco, novos)
        self.no_click_ai(figado, baco)

    def no_click_ai(self, figado, baco):
        """No Click AI Studio, a que volta ao contorno automático deixa de contar como corrigida; a outra continua."""
        import radai_contour_edit as editor
        arquivos = sorted(str(p) for p in Path(self.serie["pasta"]).glob("*.dcm") if not p.name.startswith("RS"))
        s = editor.Session(self.serie["pasta"], self.serie["uid"], arquivos)
        s.import_rs(editor.PREPARED)
        numero = next(i for i, x in s.rois.items() if x["name"] == figado)
        antes = int(s.mask(numero).sum())
        self.assertTrue(next(x for x in s.state()["rois"] if x["id"] == numero)["hand_edited"])
        s.to_code(numero)
        self.assertGreater(int(s.mask(numero).sum()), 2 * antes)
        s.save([numero])
        depois = {e["nome"]: bool(e.get("editada")) for e in formato.abrir(self.serie["pasta"], self.serie["uid"]).estruturas}
        self.assertEqual((depois[figado], depois[baco]), (False, True))
        self.assertEqual(self.pedir(perso("abdome"))["corrigidas"]["entraram"], [baco])

    def derivadas(self, r, figado, baco, novos):
        """A união é refeita com as corrigidas; a margem também; a bolsa, que perdeu vizinhas, fica como estava e diz isso."""
        import radai_corrigidas
        soma, bolsa = [n for n in self.contornos(r) if n not in novos and not n.lower().startswith("liver")][:2]

        def trocar(receita):
            ds = pydicom.dcmread(os.path.join(self.serie["pasta"], r["rs"]))
            numero = {str(x.ROIName): int(x.ROINumber) for x in ds.StructureSetROISequence}
            itens = {int(c.ReferencedROINumber): c for c in ds.ROIContourSequence}
            itens[numero[soma]].ContourSequence = pydicom.sequence.Sequence(
                list(itens[numero[figado]].ContourSequence) + list(itens[numero[baco]].ContourSequence))
            nomes = dict(chaves={"liver": figado, "spleen": baco, "uniao:Soma": soma, "bag_bowel": bolsa}, origem={})
            feito = radai_corrigidas.no_dataset(ds, self.serie["pasta"], self.serie["uid"], nomes, {"Soma": receita})
            self.assertEqual((sorted(feito["entraram"]), feito["refeitas"], feito["do_codigo"]), (sorted(novos), [soma], [bolsa]))
            return self.area([list(map(float, k.ContourData)) for k in itens[numero[soma]].ContourSequence])
        esperada = sum(self.area(a) for a in novos.values())
        uniao = trocar(dict(nome="Soma", de=["liver", "spleen"]))
        self.assertAlmostEqual(uniao, esperada, delta=.12 * esperada)
        self.assertGreater(trocar(dict(nome="Soma", de=["liver", "spleen"], derivada=dict(forma="solida", mm=4))), 1.2 * uniao)


class Recusa(ComGuarda):
    def test_imagem_trocada_nao_aproveita(self):
        self.bom(self.preparar(AUTO, "auto"))
        um = sorted(Path(self.serie["pasta"]).glob("*.dcm"))[3]
        ds = pydicom.dcmread(um)
        px = ds.pixel_array.copy()
        px[:20, :20] += 40
        ds.PixelData = px.tobytes()
        ds.SOPInstanceUID = ds.file_meta.MediaStorageSOPInstanceUID = pydicom.uid.generate_uid()
        ds.save_as(um)
        self.assertEqual(guarda.estado(self.serie["pasta"], self.serie["uid"]), {})
        self.pedir(AUTO)
        self.assertIn("total_v3", self.pedidas)

    def test_limpar_a_mao_tira_mapas_e_entregas_e_deixa_as_estruturas(self):
        self.bom(self.preparar(perso("abdome"), "abdome"))
        pasta, uid = self.serie["pasta"], self.serie["uid"]
        linha = guarda.listar()[0]
        self.assertEqual((linha["cortes"] > 0, linha["estruturas"] > 0, linha["limpa"]), (True, True, False))
        self.assertGreater(linha["bytes_limpar"], 0)
        self.assertEqual(guarda.faxina(agora=4e9)["apagadas"], 0)
        estruturas = {e["nome"] for e in formato.abrir(pasta, uid).estruturas}
        self.assertGreater(guarda.limpar(uid), 0)
        self.assertEqual(guarda._guardados(guarda.base(pasta, uid)), [])
        self.assertTrue(guarda.estado(pasta, uid)["limpa"])
        self.assertEqual({e["nome"] for e in formato.abrir(pasta, uid).estruturas}, estruturas)

    def test_so_mapa_de_rotulos_entra_na_pasta(self):
        with guarda.por_serie(self.serie["pasta"], self.serie["uid"]):
            self.assertEqual(guarda.gravar_mapa("a" * 64, "x", {}, np.ones((2, 2, 2), np.float32), {}), (False, ""))
            self.assertEqual(guarda.gravar_mapa("a" * 64, "x", {}, np.full((2, 2, 2), -900, np.int16), {}), (False, ""))

    def test_gravacao_cortada_deixa_o_mapa_antigo(self):
        rec = {"task": "total_v3", "body_seg": False}
        a, b = np.ones((3, 4, 5), np.int16), np.full((3, 4, 5), 2, np.int16)
        with guarda.por_serie(self.serie["pasta"], self.serie["uid"], ler=True, gravar=True):
            self.assertEqual(guarda.gravar_mapa("v", "total_v3", rec, a, {}), (True, ""))
            for onde in ("numpy.savez_compressed", "os.rename"):
                with mock.patch(onde, side_effect=OSError(28, "cheio")):
                    self.assertFalse(guarda.gravar_mapa("v", "total_v3", rec, b, {})[0])
                np.testing.assert_array_equal(guarda.ler_mapa("v", "total_v3", rec)[0], a)
            self.assertTrue(guarda.gravar_mapa("v", "total_v3", rec, b, {})[0])
            np.testing.assert_array_equal(guarda.ler_mapa("v", "total_v3", rec)[0], b)
        raiz = Path(guarda.base(self.serie["pasta"], self.serie["uid"])) / "redes"
        self.assertEqual(len(list(raiz.iterdir())), 1)

    def test_sem_aprovacao_a_pasta_nao_ganha_arquivo_novo(self):
        self.aprovado = False
        self.pedir(AUTO)
        self.assertFalse((Path(self.serie["pasta"]) / "_RadAI" / "redes").exists())
        self.assertFalse((Path(self.serie["pasta"]) / "_RadAI" / "estudo").exists())

    def test_pausar_solta_a_vez_e_nao_conta_tentativa(self):
        job = {}
        self.bases["total_v3"] = lambda: (job.update(pausar=True), base.BASES["total_v3"]())[1]
        r = self.preparar(AUTO, "auto", job=job)
        self.assertTrue(r.get("pausado"), r)
        self.assertNotIn("auto", guarda.estado(self.serie["pasta"], self.serie["uid"]).get("passos", {}))
        self.bases["total_v3"] = base.BASES["total_v3"]
        self.pedidas.clear()
        self.bom(self.preparar(AUTO, "auto"))
        self.assertNotIn("total_v3", self.pedidas)


if __name__ == "__main__":
    unittest.main()
