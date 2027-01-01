"""Estudo de caso no servidor: abrir, só leitura, planos, malhas, coração, projeção, capa, lista e exportação."""
import base64
import errno
import io
import json
import logging
import os
import re
import shutil
import struct
import threading
import time
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import test_estudo_formato as T
import _cleanup
import numpy as np
import pydicom
from fastapi import FastAPI
from fastapi.testclient import TestClient

import engine
import radai_contour_edit as editor
import radai_contour_edit_api as api
import radai_estudo as E
import radai_estudo_cardiaco as cardiaco
import radai_estudo_formato as F
import radai_estudo_indice as indice
import radai_estudo_modos as modos
import radai_nv_click
import radai_thumbnail
from radai_mpr_geometry import display_crop


T.PACIENTE.update(StudyDate="20200101", StudyTime="101112", StudyID="1", SeriesNumber=2, PatientSex="O", StudyDescription="TC DE PROVA")
caixa, bloco = T.caixa, T.bloco
EDITOR, ESTUDO = "/api/contour-edit/", "/api/estudo/"

ACEITAS = {"state", "image", "volume", "roi-bits", "overlay", "center", "scene", "cardiac-study", "prepare-roi", "close", "leave", "attach"}
CORACAO = bloco(2, 8, 4.5, 4.5, 34.5, 32.5)
ROIS = [("Heart_ai", CORACAO, dict(cor=(200, 10, 20))),
        ("PRV_DA_ai", bloco(3, 7, 10.3, 10.2, 14.7, 15.1), dict(cor=(1, 2, 3))),
        ("Liver_ai", {**bloco(6, 9, 5, 5, 20, 20), 9: [caixa(4.5, 4.5, 30.5, 30.5), caixa(9.5, 9.5, 20.5, 20.5)[::-1]]}),
        ("Aorta_ai", bloco(1, 11, 36.2, 20.2, 41.7, 25.7)),
        ("Haste_ai", {z: [caixa(20.1, 20.1, 20.4, 20.4)] for z in range(4, 8)}, dict(cor=(9, 8, 7)))]
CHAVES = {"heart": "Heart_ai", "prv_da": "PRV_DA_ai", "liver": "Liver_ai", "aorta": "Aorta_ai", "pituitary_stalk": "Haste_ai"}


def pintar(serie):
    """Troca o fundo liso por pontos sorteados, para um corte trocado ou virado mudar a imagem."""
    acaso = np.random.default_rng(7)
    for p in Path(serie.pasta).glob("*.dcm"):
        ds = pydicom.dcmread(p)
        ds.PixelData = acaso.integers(-900, 1200, (ds.Rows, ds.Columns)).astype("<i2").tobytes()
        ds.save_as(p)


def arquivo_do_coracao(serie):
    import SimpleITK as sitk
    m = np.zeros((20, 30, 30), np.uint8)
    m[4:16, 5:25, 5:14], m[4:16, 5:25, 15:25] = 4, 5
    return cardiaco.montar(serie.uid, sitk.GetImageFromArray(m), m, linha=[(1, 2, 3), (4, 5, 6)])


class Base(unittest.TestCase):
    def setUp(self):
        for troca in (mock.patch.dict(os.environ, RADAI_TPS_DESTINO="eclipse", RADAI_CALIB_DIR=_cleanup.temporaria("radai_estudo_calib_")),):
            troca.start()
            self.addCleanup(troca.stop)
        app = FastAPI()
        api.montar(app)
        self.app, self.c = app, TestClient(app)
        self.addCleanup(lambda: [editor.close_session(s) for s in list(editor._SESSIONS)])

    def estudo(self, rois=ROIS, iop=T.AXIAL, chaves=CHAVES, coracao=False, malhas=False, **k):
        s = T.Serie(iop=iop, **k)
        pintar(s)
        s.gravar(rois, chaves=chaves, malhas=malhas, coracao=arquivo_do_coracao(s) if coracao else None)
        s.b = radai_thumbnail.bilhete(s.pasta, s.uid)
        return s

    def abrir(self, s, **k):
        r = self.c.post(ESTUDO + "abrir", json=dict(dict(b=s.b), **k))
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        s.sessao, s.d = editor._SESSIONS[d["session"]], d
        s.chaves = dict(s=d["session"], csrf=d["csrf"], revision=d["revision"])
        s.num = {r["name"]: r["id"] for r in d["rois"]}
        return d

    def aberto(self, *a, **k):
        s = self.estudo(*a, **k)
        self.abrir(s)
        return s

    def pedir(self, s, operacao, **k):
        return self.c.post(EDITOR + operacao, json=dict(s.chaves, **k))

    def bits(self, s, roi):
        r = self.c.get(EDITOR + "roi-bits", params=dict(s=s.d["session"], roi=roi))
        self.assertEqual(r.status_code, 200, r.text)
        n = int.from_bytes(r.content[:4], "little")
        h = json.loads(r.content[4:4 + n])
        z, y, x = h["box"][3:]
        corte = np.unpackbits(np.frombuffer(r.content[4 + n:], np.uint8).reshape(z, y, (x + 7) // 8), axis=2, count=x) if z else np.zeros((0, 0, 0))
        return h, corte.astype(bool)

    def camada_de(self, s, nome):
        """O arquivo da camada em que a estrutura está, e o item dela."""
        estudo = s.abrir()
        e = next(e for e in estudo.estruturas if e["nome"] == nome)
        return s.base() / estudo.conjunto / (F._nome_da_camada(e["camada"], estudo.camadas) + ".nii.gz"), e

    def recusa(self, r, codigo, status=409):
        self.assertEqual((r.status_code, r.json().get("error")), (status, codigo), r.text)
        self.assertTrue(r.json()["erro"])

    def esperar(self, s, cliente=None):
        for _ in range(600):
            r = (cliente or self.c).get(ESTUDO + "malhas", params=dict(s=s.d["session"]))
            if r.status_code != 202:
                return r
            self.assertEqual(r.json()["estado"], "montando")
            self.assertTrue(0 <= r.json()["feito"] < 1)
            time.sleep(.05)
        self.fail("as malhas não ficaram prontas")


class SemSegmentacao(Base):
    def test_o_exame_abre_so_para_ver(self):
        s = T.Serie()
        pintar(s)
        s.b = radai_thumbnail.bilhete(s.pasta, s.uid)
        self.recusa(self.c.post(ESTUDO + "abrir", json=dict(b=s.b)), "SEM_ESTUDO", 404)
        d = self.abrir(s, exame=True)
        self.assertEqual((d["read_only"], d["rois"], d["estudo"]["sem_estudo"], d["identity"]["patient_name"]), (True, [], True, "Zuleica Quintanilha"))
        self.recusa(self.c.get(ESTUDO + "malhas/lista", params=dict(s=d["session"])), "SEM_ESTUDO", 404)
        self.recusa(self.c.get(ESTUDO + "densidade", params=dict(s=d["session"], camada="ar")), "INVALID_INPUT", 400)
        self.recusa(self.pedir(s, "undo"), "READ_ONLY")
        self.assertEqual(s.sessao.rois, {})


class PorPartes(Base):
    def test_as_partes_somadas_sao_as_malhas_gravadas(self):
        s = self.aberto(malhas=True)
        chave = dict(s=s.d["session"])
        lista = self.c.get(ESTUDO + "malhas/lista", params=chave).json()
        n = len(lista["itens"])
        inteiro = (s.base() / s.conjuntos()[0] / "malhas.bin").read_bytes()
        for i in range(n):
            r = self.c.get(ESTUDO + "malhas/partes", params=dict(chave, soma=lista["soma"], i=i))
            self.assertEqual(r.status_code, 200, r.text[:200])
            self.assertEqual(len(r.content), 12 * (lista["itens"][i]["nv"] + lista["itens"][i]["nt"]))
            self.assertIn(r.content[:12 * lista["itens"][i]["nv"]], inteiro)
        self.recusa(self.c.get(ESTUDO + "malhas/partes", params=dict(chave, soma=lista["soma"] + 1, i=0)), "MALHAS_NOVAS")
        self.recusa(self.c.get(ESTUDO + "malhas/partes", params=dict(chave, soma=lista["soma"], i=n)), "INVALID_INPUT", 400)

    def test_regioes_somam_as_anotadas_com_as_medidas(self):
        import radai_estudo
        e = lambda chave, ml: dict(chave=chave, volume_ml=ml)
        self.assertEqual(radai_estudo.regioes_do_caso(["torax"], []), ["torax"])
        self.assertEqual(radai_estudo.regioes_do_caso(["torax"], [e("liver", 1400), e("sacrum", 200), e("hip_left", 300), e("hip_right", 300)]),
                         ["torax", "abdome", "pelve"])


class Abrir(Base):
    def test_o_estudo_abre_como_sessao_do_editor(self):
        s = self.estudo()
        r = self.c.post(EDITOR + "open", json=dict(b=s.b, source="estudo"))
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertEqual((sorted(x["name"] for x in d["rois"]), d["uid"], d["shape"], d["read_only"], d["rs_files"], d["cardiac_study"]),
                         (sorted(CHAVES.values()), s.uid, [12, 40, 52], True, [], False))
        por_nome = {x["name"]: x for x in d["rois"]}
        self.assertEqual((por_nome["Heart_ai"]["key"], por_nome["Heart_ai"]["color"], por_nome["Heart_ai"]["altered"]), ("heart", [200, 10, 20], None))
        self.assertRegex(por_nome["Heart_ai"]["mesh"], r"^\d+:\d+$")
        self.assertEqual(len({x["mesh"] for x in d["rois"]}), 5)

    def test_o_que_a_tela_recebe_pronto(self):
        s = self.estudo(coracao=True)
        d = self.abrir(s, idioma="en")
        e, n = d["estudo"], s.num
        certo = {m["codigo"]: m for m in modos.regras([*CHAVES, "coracao:heart_ventricle_left", "coracao:heart_ventricle_right", modos.LINHA_DA])["modos"]}
        por_id = {str(n[nome]): chave for chave, nome in CHAVES.items()}
        for m in e["modos"]:
            c = certo[m["codigo"]]
            self.assertEqual((m["nome"], m["tem"], m["falta"], m["recuo"], m["borda"]), (c["nome"], c["tem"], c["falta"], c["recuo"], c["borda"]))
            self.assertEqual({por_id.get(i, i): v for i, v in m["opacidades"].items()}, c["opacidades"])
        self.assertEqual([m["codigo"] for m in e["modos"] if m["tem"]], ["anatomia", "vascular", "cardiaco"])
        self.assertEqual([m["camera"]["foco"] for m in e["modos"] if m["codigo"] == "cardiaco"], [["coracao:heart_ventricle_left", "coracao:heart_ventricle_right"]])
        listadas = [i for g in e["grupos"] for i in g["estruturas"]]
        self.assertEqual(sorted(map(str, listadas)), sorted([*por_id, *(x["id"] for x in e["so_ver"])]))
        self.assertEqual([x["id"] for x in e["so_ver"]], ["coracao:heart_ventricle_left", "coracao:heart_ventricle_right", modos.LINHA_DA])
        self.assertEqual((e["abre"], e["juntas"], e["faltou"], e["capa"], e["nomes"][str(n["Liver_ai"])]),
                         ("anatomia", {str(n["Heart_ai"]): [n["PRV_DA_ai"]]}, [], False, "Liver"))
        self.assertTrue(d["cardiac_study"])
        self.assertEqual([x["cor"] for x in e["so_ver"]], [[205, 150, 255], [150, 170, 255], [255, 225, 77]])

    def test_o_que_faltou_e_o_achado_chegam_a_tela(self):
        s = self.estudo()
        s.gravar([*ROIS, ("Nodulo_ai", bloco(2, 5, 44, 5, 48, 9))], chaves=dict(CHAVES, lung_nodules="Nodulo_ai"), regioes=["torax"],
                 faltou=[dict(tarefa="lung_vessels", motivo="peso ausente")])
        shutil.copy(s.rt(ROIS), Path(s.pasta) / "RS_outro.dcm")
        d = self.abrir(s)
        self.assertEqual((d["estudo"]["faltou"], d["estudo"]["regioes"]), ([dict(tarefa="lung_vessels", motivo="peso ausente")], ["torax"]))
        self.assertEqual({r["name"]: r["finding"] for r in d["rois"]}, dict({n: False for n in CHAVES.values()}, Nodulo_ai=True))

        self.assertEqual((d["rs_files"], d["source_rtstruct"]), ([], ""))

    def test_sem_vaga_a_recusa_vem_antes_de_ler_a_serie(self):
        s = self.estudo()
        self.abrir(s)
        self.abrir(s)
        with mock.patch.object(editor, "_working", return_value=True), \
                mock.patch.object(editor, "header_geometry", side_effect=AssertionError("leu os cabeçalhos")), \
                mock.patch.object(editor, "resolve_ticket", side_effect=AssertionError("procurou as imagens")):
            self.recusa(self.c.post(ESTUDO + "abrir", json=dict(b=s.b)), "SESSION_LIMIT")
        self.assertEqual(len(editor._SESSIONS), 2)

    def test_pasta_fora_do_ar_nao_manda_refazer_o_estudo(self):
        s = self.aberto(coracao=True)
        fora = s.pasta + "_fora"
        os.rename(s.pasta, fora)
        try:
            for r in (self.c.get(EDITOR + "roi-bits", params=dict(s=s.d["session"], roi=1)), self.pedir(s, "scene", rois=[1]), self.pedir(s, "center", roi=1),
                      self.pedir(s, "cardiac-study"), self.c.get(ESTUDO + "malhas", params=dict(s=s.d["session"])), self.c.post(ESTUDO + "pasta", json=s.chaves),
                      self.c.post(ESTUDO + "exportar", json=dict(s.chaves, rois=[1])), self.c.post(ESTUDO + "abrir", json=dict(b=s.b))):
                with self.subTest(str(r.request.url).split("?")[0]):
                    self.recusa(r, "SEM_PASTA", 404)
            self.assertEqual(self.c.get(ESTUDO + "capa", params=dict(b=s.b)).status_code, 404)
        finally:
            os.rename(fora, s.pasta)
        self.bits(s, 1)

        self.bits(s, 5)
        for i in s.num.values():
            self.bits(s, i)
        os.rename(s.pasta, fora)
        try:
            self.recusa(self.esperar(s), "SEM_PASTA", 404)
        finally:
            os.rename(fora, s.pasta)
        self.assertEqual(self.esperar(s).status_code, 200)

    def test_erro_de_disco_na_camada_nao_leva_a_pasta_ao_registro(self):
        s, falas = self.estudo(), io.StringIO()
        registro = logging.StreamHandler(falas)
        logging.getLogger().addHandler(registro)
        self.addCleanup(logging.getLogger().removeHandler, registro)
        negado = PermissionError(errno.EACCES, "Acesso negado", os.path.join(s.pasta, "x"))
        with mock.patch.object(F, "abrir", side_effect=negado):
            self.recusa(self.c.post(EDITOR + "open", json=dict(b=s.b, source="estudo")), "LER_ESTUDO")
        self.abrir(s)
        with mock.patch.object(F.Estudo, "ler", side_effect=negado):
            self.recusa(self.c.get(EDITOR + "roi-bits", params=dict(s=s.d["session"], roi=1)), "LER_ESTUDO")
            self.recusa(self.pedir(s, "scene", rois=[1]), "LER_ESTUDO")
        self.assertNotIn(os.path.basename(s.pasta), falas.getvalue())

    def test_casca_do_hemisferio_entra_no_3d_e_fica_fora_da_lista(self):
        s = self.estudo([("Cort_L_ai", bloco(2, 9, 5, 5, 20, 30), dict(cor=(7, 8, 9)))], chaves={"left_cerebral_cortex": "Cort_L_ai"})
        e = self.abrir(s)["estudo"]
        self.assertEqual(e["so_ver"], [dict(id="casca_esquerda", cor=[7, 8, 9])])
        self.assertEqual([g["estruturas"] for g in e["grupos"]], [[1]])
        neuro = next(m for m in e["modos"] if m["codigo"] == "neuro")
        self.assertEqual((e["abre"], neuro["opacidades"]["casca_esquerda"], neuro["camera"]["foco"]), ("neuro", .13, ["casca_esquerda"]))

    def test_estrutura_sem_chave_e_duas_com_a_mesma_continuam_na_lista(self):
        s = self.estudo([("Minha_ai", CORACAO), ("Aorta_ai", bloco(1, 11, 36.2, 20.2, 41.7, 25.7))], chaves={"aorta": "Aorta_ai"})
        e = self.abrir(s)["estudo"]
        self.assertEqual(sorted(i for g in e["grupos"] for i in g["estruturas"]), [1, 2])
        self.assertEqual([e["nomes"][str(s.num[n])] for n in ("Minha_ai", "Aorta_ai")], ["Minha_ai", "Aorta"])

        fontes = [dict(rt=s.rt([("Aorta_ai", CORACAO)], "a.dcm"), chaves={"aorta": "Aorta_ai"}), dict(rt=s.rt([("Aorta_B", CORACAO)], "b.dcm"), chaves={"aorta": "Aorta_B"})]
        F.gravar(s.pasta, s.uid, fontes, ["anatomia"], malhas=False)
        e = self.abrir(s)["estudo"]
        self.assertEqual([g["estruturas"] for g in e["grupos"]], [[1, 2]])
        self.assertEqual(e["modos"][1]["opacidades"], {"1": 1, "2": 1})

    def test_cada_recusa_tem_o_seu_codigo(self):
        def pedir(s):
            r = self.c.post(ESTUDO + "abrir", json=dict(b=s.b))
            self.assertEqual(r.json(), {k: v for k, v in self.c.post(EDITOR + "open", json=dict(b=s.b, source="estudo")).json().items()})
            self.assertEqual(editor._SESSIONS, {})
            return r
        s = self.estudo()
        self.recusa(self.c.post(ESTUDO + "abrir", json=dict(b="0" * 32)), "INVALID_TICKET", 400)
        self.recusa(self.c.post(ESTUDO + "abrir", json={}), "INVALID_TICKET", 400)
        self.recusa(self.c.post(EDITOR + "open", json=dict(b=s.b, source="estudo", uid="1.2.3")), "INVALID_TICKET", 400)
        um = Path(s.pasta) / "0001.dcm"
        ds = pydicom.dcmread(um)
        ds.SOPInstanceUID = ds.file_meta.MediaStorageSOPInstanceUID = "1.2.3.4"
        ds.save_as(um)
        self.recusa(pedir(s), "IMAGENS_MUDARAM")
        (Path(s.pasta) / "0005.dcm").unlink()
        self.recusa(pedir(s), "IMAGENS_MUDARAM")
        for p in Path(s.pasta).glob("*.dcm"):
            p.unlink()
        self.recusa(pedir(s), "SEM_IMAGENS", 404)
        novo = T.Serie()
        novo.b = radai_thumbnail.bilhete(novo.pasta, novo.uid)
        self.recusa(pedir(novo), "SEM_ESTUDO", 404)
        s = self.estudo()
        atual = s.base() / "atual.json"
        guardado = atual.read_text()
        self.assertIn('"formato": 1', guardado)
        atual.write_text(guardado.replace('"formato": 1', '"formato": 2'))
        self.recusa(pedir(s), "VERSAO_NOVA")
        atual.write_text(guardado)
        next((s.base() / s.conjuntos()[0]).glob("camada_01*.nii.gz")).write_bytes(b"x")
        self.recusa(pedir(s), "INCOMPLETO")

    def test_recusa_vem_antes_de_ler_um_pixel(self):
        s = T.Serie()
        with mock.patch.object(editor, "load_geometry", side_effect=AssertionError("leu os pixels")), \
                mock.patch.object(editor, "header_geometry", side_effect=AssertionError("leu os cabeçalhos")):
            self.recusa(self.c.post(ESTUDO + "abrir", json=dict(b=radai_thumbnail.bilhete(s.pasta, s.uid))), "SEM_ESTUDO", 404)

    def test_estudo_refeito_com_o_caso_aberto_pede_para_abrir_de_novo(self):
        s = self.aberto()
        s.gravar(ROIS[:1], chaves=CHAVES)
        self.recusa(self.c.get(EDITOR + "roi-bits", params=dict(s=s.d["session"], roi=1)), "TROCADO")
        self.recusa(self.pedir(s, "scene", rois=[1]), "TROCADO")
        self.recusa(self.c.get(ESTUDO + "malhas", params=dict(s=s.d["session"])), "TROCADO")
        self.recusa(self.c.post(ESTUDO + "exportar", json=dict(s.chaves, rois=[1])), "TROCADO")
        s = self.aberto(coracao=True)
        s.gravar(ROIS[:1], chaves=CHAVES, coracao=arquivo_do_coracao(s))
        self.recusa(self.pedir(s, "cardiac-study"), "TROCADO")

    def test_falha_ao_montar_a_resposta_nao_deixa_sessao_presa(self):
        s = self.estudo()
        with mock.patch.object(E, "da_tela", side_effect=KeyError("x")):
            self.recusa(self.c.post(ESTUDO + "abrir", json=dict(b=s.b)), "ESTUDO", 500)
        self.assertEqual(editor._SESSIONS, {})

    def test_o_click_ai_nao_muda(self):
        s = self.estudo()
        rs = pydicom.dcmread(s.rt(ROIS))
        for x in rs.StructureSetROISequence:
            x.ReferencedFrameOfReferenceUID = s.quadro
        rs.save_as(Path(s.pasta) / "RS_a.dcm")
        d = self.c.post(EDITOR + "open", json=dict(b=s.b, rs="RS_a.dcm")).json()
        self.assertFalse({"read_only", "unnamed"} & d.keys())
        self.assertFalse({"key", "mesh", "altered", "volume_ml", "finding"} & d["rois"][0].keys())
        self.assertEqual([f["name"] for f in d["rs_files"]], [editor.PREPARED, "RS_a.dcm"])
        base = dict(s=d["session"], csrf=d["csrf"], revision=d["revision"])
        r = self.c.post(EDITOR + "stroke", json=dict(base, roi=1, plane="axial", index=4, points=[[.9, .9]], operation="brush"))
        self.assertEqual((r.status_code, r.json().get("revision")), (200, d["revision"] + 1), r.text)
        self.assertNotIn("altered", self.c.get(EDITOR + "roi-bits", params=dict(s=d["session"], roi=2)).text[:400])
        self.recusa(self.c.get(ESTUDO + "malhas", params=dict(s=d["session"])), "INVALID_OPERATION", 400)
        self.recusa(self.c.post(ESTUDO + "exportar", json=dict(base, rois=[1])), "INVALID_OPERATION", 400)


class SoLeitura(Base):
    def rotas(self, prefixo):
        return [(r.path, m) for r in self.app.routes if r.path.startswith(prefixo) for m in sorted(r.methods - {"HEAD", "OPTIONS"})]

    def test_editar_e_salvar_dao_409(self):
        s = self.aberto()
        for operacao, dados in (("stroke", dict(roi=1, plane="axial", index=4, points=[[.5, .5]])), ("save", {}), ("rename", dict(roi=1, name="Outro")),
                                ("copy-slice", dict(roi=1, plane="axial", index=4, step=1)), ("nv-prompt", dict(points=[[.5, .5]], labels=[1], plane="axial", index=4))):
            with self.subTest(operacao):
                self.recusa(self.pedir(s, operacao, **dados), "READ_ONLY")

    def test_de_todas_as_rotas_do_editor_so_passam_as_da_lista(self):
        s = self.aberto(coracao=True)
        antes = {str(p): (p.stat().st_size, p.stat().st_mtime_ns) for p in Path(s.pasta).rglob("*")}
        rotas, passaram = self.rotas(EDITOR), set()
        self.assertGreater(len(rotas), 25)
        dados = dict(roi=1, plane="axial", index=4, points=[[.5, .5]], labels=[1], step=1, mode="add", start=[.5, .5], end=[.6, .6], name="Outro",
                     color=[1, 2, 3], mm=2, rs="", discard=True, preview_id="x", apply=True, jobs=[], rois=[1], file="x", sample={}, label=1)
        # GUARDA: fechar por último; os outros pedidos precisam da sessão viva para a recusa ser a da leitura.
        for caminho, metodo in sorted(rotas, key=lambda r: r[0].endswith("/close")):
            nome = caminho[len(EDITOR):]
            if nome == "open":
                continue
            with self.subTest(nome):
                r = (self.c.get(caminho, params=dict(dados, s=s.d["session"])) if metodo == "GET" else self.c.post(caminho, json=dict(dados, **s.chaves)))
                if nome in ACEITAS:
                    passaram.add(nome)
                    self.assertNotEqual((r.status_code, r.headers["content-type"][:16] == "application/json" and r.json().get("error")), (409, "READ_ONLY"))
                    self.assertLess(r.status_code, 500)
                else:
                    self.recusa(r, "READ_ONLY")
        self.assertEqual(passaram, ACEITAS)
        self.assertEqual({str(p): (p.stat().st_size, p.stat().st_mtime_ns) for p in Path(s.pasta).rglob("*")}, antes)
        self.assertEqual((s.sessao.dirty, s.sessao.undo_stack, s.sessao.revision, s.sessao.renamed), (set(), [], s.d["revision"], set()))

    def test_operacao_criada_depois_nasce_recusada(self):
        s = self.aberto()
        for chamada in ((s.d["session"],), (s.d["session"], "operacao-nova"), (s.d["session"], "nodes"), (s.d["session"], "pull"), (s.d["session"], "compare")):
            with self.assertRaises(editor.EditError) as erro:
                editor.get_session(*chamada)
            self.assertEqual((erro.exception.code, erro.exception.status), ("READ_ONLY", 409))

    def test_chave_e_revisao_continuam_valendo(self):
        s = self.aberto()
        for onde, dados in ((EDITOR + "scene", dict(rois=[1])), (ESTUDO + "exportar", dict(rois=[1])), (ESTUDO + "capa", dict(png="")), (ESTUDO + "pasta", {})):
            with self.subTest(onde), mock.patch.object(os, "startfile", side_effect=AssertionError, create=True):
                self.recusa(self.c.post(onde, json=dict(s.chaves, csrf="x", **dados)), "INVALID_TOKEN", 403)
                self.recusa(self.c.post(onde, json=dict(s.chaves, revision=99, **dados)), "STALE_REVISION")
                self.recusa(self.c.post(onde, json=dict(s.chaves, s="x", **dados)), "SESSION_EXPIRED", 404)

    def test_pedido_de_outro_site_e_recusado_em_toda_rota_do_estudo(self):
        s = self.aberto()
        rotas = self.rotas(ESTUDO)
        self.assertEqual(len(rotas), 12)
        for caminho, metodo in rotas:
            for cabecalho in ({"origin": "http://outro.exemplo"}, {"sec-fetch-site": "cross-site"}):
                with self.subTest(caminho, **cabecalho):
                    r = (self.c.get(caminho, params=dict(s=s.d["session"], b=s.b), headers=cabecalho) if metodo == "GET"
                         else self.c.post(caminho, json=dict(s.chaves, b=s.b, rois=[1]), headers=cabecalho))
                    self.recusa(r, "INVALID_ORIGIN", 403)

    def test_nada_que_sai_traz_caminho_nem_paciente_no_registro(self):
        s, saidas, falas = self.estudo(coracao=True), [], io.StringIO()
        indice.registrar(s.uid, s.pasta, "c", pid="P1", modalidade="CT", modos=["anatomia"], estruturas=5, cortes=12)
        registro = logging.StreamHandler(falas)
        logging.getLogger().addHandler(registro)
        self.addCleanup(logging.getLogger().removeHandler, registro)

        def guardar(r):
            saidas.append(r.content + repr(sorted(r.headers.items())).encode())
            return r
        guardar(self.c.post(ESTUDO + "abrir", json=dict(b=s.b)))
        self.abrir(s)
        q = dict(s=s.d["session"])
        for r in ("state", "image", "roi-bits?roi=1", "overlay?roi=1&plane=lps_axial&index=4"):
            guardar(self.c.get(EDITOR + r, params=q))
        for r in ("scene", "cardiac-study", "center", "prepare-roi", "save"):
            guardar(self.pedir(s, r, roi=1, rois=[1]))
        guardar(self.esperar(s))
        for r in ("casos", "caso?b=" + s.b, "capa?b=" + s.b):
            guardar(self.c.get(ESTUDO + r))
        guardar(self.c.get(ESTUDO + "projecao", params=q))
        negado = PermissionError(errno.EACCES, "Acesso negado", os.path.join(s.pasta, "x"))
        with mock.patch.object(F, "_escrever", side_effect=negado):
            guardar(self.c.post(ESTUDO + "capa", json=dict(s.chaves, png=png())))
            guardar(self.c.post(ESTUDO + "exportar", json=dict(s.chaves, rois=[1])))
        with mock.patch.object(E, "projecao", side_effect=negado):
            guardar(self.c.get(ESTUDO + "projecao", params=q))
        guardar(self.c.post(ESTUDO + "exportar", json=dict(s.chaves, rois=[1])))
        tudo = b"".join(saidas)
        self.assertGreater(len(saidas), 15)
        for segredo in (os.path.basename(s.pasta), "/_RadAI", "\\_RadAI", "camada_0"):
            self.assertNotIn(segredo.encode(), tudo)
        for segredo in (os.path.basename(s.pasta), "Zuleica", "PRONT778899", s.uid):
            self.assertNotIn(segredo, falas.getvalue())


class Planos(Base):
    def test_voxels_da_camada_e_linha_do_traco(self):
        for nome, iop in (("axial", T.AXIAL), ("prona", T.PRONA), ("sagital", T.SAGITAL), ("obliqua", T.OBLIQUA)):
            s = self.aberto(iop=iop)
            gravado = T.tudo(s.abrir())
            for roi, i in s.num.items():
                with self.subTest(nome, roi=roi):
                    (item, mascara, aneis), = gravado[roi]
                    h, bits = self.bits(s, i)
                    caixa_certa, certo = display_crop(s.sessao.display, mascara)
                    self.assertEqual((h["altered"], h["trace_only"]), (False, roi == "Haste_ai"))
                    if roi != "Haste_ai":
                        self.assertEqual(h["box"], caixa_certa)
                        np.testing.assert_array_equal(bits, certo)
                    if nome in ("axial", "prona"):
                        self.linha(s, h["rings"], aneis)
                    else:
                        self.assertIsNone(h["rings"])
            self.pedir(s, "close")

    def linha(self, s, rings, aneis):
        g = s.sessao.display
        lidos = [(int(k), np.asarray(a) * [g.shape[2], g.shape[1]] - .5) for k, lista in rings.items() for a in lista]
        self.assertEqual(len(lidos), len(aneis))
        mm = [np.column_stack([q * [g.spacing[2], g.spacing[1]], np.full(len(q), k * g.spacing[0])]) + g.lower for k, q in lidos]
        certos = [s.mm(z, q) for z, q in aneis]
        for certo in certos:
            self.assertLess(min(np.abs(p - certo).max() for p in mm if p.shape == certo.shape), .001)

    def test_o_que_aparece_nos_outros_planos_sai_dos_voxels(self):
        s = self.aberto()
        for plano, eixo in (("lps_coronal", 1), ("lps_sagittal", 2), ("lps_axial", 0)):
            r = self.c.get(EDITOR + "overlay", params=dict(s=s.d["session"], roi=s.num["Liver_ai"], plane=plano, index=(9, 12, 12)[eixo]))
            self.assertEqual(r.status_code, 200, r.text)
            self.assertTrue(r.json()["polygons"])

        self.assertEqual([len(p) for p in r.json()["polygons"]], [4, 4])

    def test_peca_menor_que_o_voxel_aparece_e_centraliza(self):
        s = self.aberto()
        i = s.num["Haste_ai"]
        h, bits = self.bits(s, i)
        self.assertEqual((bits.sum(), sorted(h["rings"])), (4, ["4", "5", "6", "7"]))
        r = self.pedir(s, "center", roi=i).json()
        np.testing.assert_allclose(r["center_lps"], s.mm(5.5, [(20.25, 20.25)])[0], atol=.01)
        r = self.pedir(s, "center", roi=s.num["Aorta_ai"]).json()
        np.testing.assert_allclose(r["center_lps"], s.mm(5.5, [(39, 23)])[0], atol=.01)

    def test_peca_menor_que_o_voxel_aparece_nos_tres_planos_de_qualquer_serie(self):
        fita = {5: [caixa(8.1, 30.1, 24.4, 30.4)]}
        for nome, iop in (("axial", T.AXIAL), ("prona", T.PRONA), ("sagital", T.SAGITAL), ("obliqua", T.OBLIQUA)):
            s = self.estudo([*ROIS, ("Fita_ai", fita)], iop=iop)
            self.abrir(s)
            self.assertEqual({r["name"] for r in s.d["rois"] if r["trace_only"]}, {"Haste_ai", "Fita_ai"})
            g = s.sessao.display
            for roi, cortes in (("Haste_ai", ROIS[4][1]), ("Fita_ai", fita)):
                with self.subTest(nome, roi=roi):
                    h, bits = self.bits(s, s.num[roi])
                    self.assertTrue(h["trace_only"] and bits.any())
                    onde = np.argwhere(bits) + h["box"][:3]
                    mm = onde[:, ::-1] * np.array(g.spacing)[::-1] + g.lower

                    traco = np.concatenate([s.mm(z, [(x, y) for x in np.linspace(a[0][0], a[1][0], 80) for y in (a[0][1], a[2][1])])
                                            for z, aneis in cortes.items() for a in aneis])
                    folga = np.array(g.spacing)[::-1] * .5 + .02
                    self.assertTrue(all((np.abs(traco - p) <= folga + .1).all(1).any() for p in mm))
                    self.assertTrue(all((np.abs(mm - p) <= 2 * folga).all(1).any() for p in traco))
                    alvo = onde[len(onde) // 2]
                    for eixo, plano in enumerate(("lps_axial", "lps_coronal", "lps_sagittal")):
                        r = self.c.get(EDITOR + "overlay", params=dict(s=s.d["session"], roi=s.num[roi], plane=plano, index=int(alvo[eixo]))).json()
                        self.assertTrue(r["polygons"], plano)
                        y, x = (alvo[k] for k in range(3) if k != eixo)
                        h_, w_ = (g.shape[k] for k in range(3) if k != eixo)
                        certo = ((x + .5) / w_, ((h_ - 1 - y if eixo else y) + .5) / h_)
                        pontos = np.concatenate([np.array(p) for p in r["polygons"]])
                        lo, hi = pontos.min(0) - 1.01 / np.array([w_, h_]), pontos.max(0) + 1.01 / np.array([w_, h_])
                        self.assertTrue((lo <= certo).all() and (certo <= hi).all(), (plano, lo, certo, hi))
                        r = self.c.get(EDITOR + "overlay", params=dict(s=s.d["session"], roi=s.num[roi], plane=plano, index=0)).json()
                        self.assertEqual(r["polygons"], [], plano)
            self.pedir(s, "close")

    def test_mascara_apagada_em_outro_programa_nao_volta_pelo_traco(self):
        s = self.estudo()
        arquivo, e = self.camada_de(s, "Liver_ai")

        def apagar(_texto, dados):
            dados[dados == e["rotulo"]] = 0
        T.refazer(arquivo, apagar)
        self.abrir(s)
        i = s.num["Liver_ai"]
        h, bits = self.bits(s, i)
        self.assertEqual((h["altered"], h["trace_only"], h["rings"], bits.size), (True, False, None, 0))
        self.assertEqual(self.pedir(s, "scene", rois=[i], studio=[i]).json()["skipped"], [dict(roi=i, reason="EMPTY_STRUCTURE")])
        self.recusa(self.pedir(s, "center", roi=i), "EMPTY_STRUCTURE", 400)

    def test_centralizar_nao_guarda_a_mascara(self):
        s = self.aberto()
        for i in s.num.values():
            self.bits(s, i)
        ocupa = s.sessao.geo["volume"].nbytes + sum(r["voxels"][1].nbytes for r in s.sessao.rois.values())

        with mock.patch.object(editor, "MAX_MEMORY", ocupa + int(1.5 * s.sessao.geo["volume"].size)):
            for i in [*s.num.values()] * 2:
                self.assertEqual(self.pedir(s, "center", roi=i).status_code, 200)
                self.bits(s, i)
        self.assertEqual(s.sessao.masks, {})

    def test_sem_memoria_a_camada_nem_e_aberta(self):
        s = self.aberto()
        with mock.patch.object(editor, "MAX_MEMORY", s.sessao.geo["volume"].nbytes + s.sessao.geo["volume"].size - 1), \
                mock.patch.object(F.Estudo, "ler", side_effect=AssertionError("abriu a camada")):
            self.recusa(self.c.get(EDITOR + "roi-bits", params=dict(s=s.d["session"], roi=1)), "RESOURCE_LIMIT", 400)

    def test_rotulo_sem_nome_de_cada_camada(self):
        s = self.estudo()
        total = s.abrir().camadas
        self.assertGreater(total, 1)
        for n in range(1, total + 1):
            def pintar_mais(_texto, dados, n=n):
                dados[50, 38, 0] = 100 + n
            T.refazer(s.base() / s.conjuntos()[0] / (F._nome_da_camada(n, total) + ".nii.gz"), pintar_mais)
        self.abrir(s)
        for i in s.num.values():
            self.bits(s, i)
        d = self.c.get(EDITOR + "state", params=dict(s=s.d["session"])).json()
        self.assertEqual(sorted(d["unnamed"]), ["%d:%d" % (n, 100 + n) for n in range(1, total + 1)])

    def test_as_camadas_entram_uma_por_vez_e_so_quando_se_pede(self):
        s = self.estudo()
        self.assertGreater(s.abrir().camadas, 1)
        with mock.patch.object(F.Estudo, "ler", autospec=True, side_effect=F.Estudo.ler) as ler:
            self.abrir(s)
            self.assertEqual(ler.call_count, 0)
            for i in s.num.values():
                self.bits(s, i)
                self.pedir(s, "prepare-roi", roi=i)
            self.assertEqual(sorted(c.args[1] for c in ler.call_args_list), list(range(1, s.sessao.estudo.camadas + 1)))
        self.assertEqual(s.sessao.masks, {})
        self.assertEqual(s.sessao.prepared, {})

    def test_o_estudo_conta_no_teto_de_memoria_da_sessao(self):
        s = self.aberto()
        ocupa = s.sessao.geo["volume"].nbytes
        self.bits(s, 1)
        s.sessao._memory()
        voxels = sum(r["voxels"][1].nbytes for r in s.sessao.rois.values() if "voxels" in r)
        self.assertGreater(voxels, 0)
        with mock.patch.object(editor, "MAX_MEMORY", ocupa + voxels - 1), self.assertRaises(editor.EditError) as erro:
            s.sessao._memory()
        self.assertEqual(erro.exception.code, "RESOURCE_LIMIT")
        with mock.patch.object(editor, "MAX_MEMORY", ocupa + voxels):
            s.sessao._memory()

    def test_mascara_mudada_em_outro_programa_vale_mais_que_o_traco(self):
        s = self.estudo()
        e = next(e for e in s.abrir().estruturas if e["nome"] == "Liver_ai")
        camada = s.base() / s.conjuntos()[0] / (F._nome_da_camada(e["camada"], s.abrir().camadas) + ".nii.gz")

        def mudar(_texto, dados):
            dados[dados == e["rotulo"]] = 0
            dados[2:6, 3:9, 5:8] = e["rotulo"]
            dados[50, 38, 0] = 200
        T.refazer(camada, mudar)
        self.abrir(s)
        h, bits = self.bits(s, s.num["Liver_ai"])
        self.assertEqual((h["altered"], h["rings"], h["box"], bits.all()), (True, None, [5, 3, 2, 3, 6, 4], True))
        d = self.c.get(EDITOR + "state", params=dict(s=s.d["session"])).json()
        item = next(r for r in d["rois"] if r["name"] == "Liver_ai")
        self.assertEqual((item["altered"], item["volume_ml"], d["unnamed"]), (True, round(72 * 1.5 * 1.25 * 3 / 1000, 4), ["%d:200" % e["camada"]]))
        r = self.pedir(s, "scene", rois=[s.num["Liver_ai"]], studio=[s.num["Liver_ai"]])
        self.assertEqual(len(r.json()["meshes"]), 1, r.text[:300])


class Cena(Base):
    def test_malhas_prontas_saem_como_estao_no_disco(self):
        s = self.aberto(malhas=True)
        r = self.c.get(ESTUDO + "malhas", params=dict(s=s.d["session"]))
        gravadas = (s.base() / s.conjuntos()[0] / "malhas.bin").read_bytes()
        self.assertEqual((r.status_code, r.content == gravadas, r.headers["cache-control"], int(r.headers["content-length"])), (200, True, "no-store", len(gravadas)))
        texto = json.loads(r.content[8:8 + struct.unpack("<I", r.content[4:8])[0]])
        self.assertEqual({"%d:%d" % (i["camada"], i["rotulo"]) for i in texto["itens"]}, {x["mesh"] for x in s.d["rois"]})

    def test_malha_que_falta_e_refeita_em_segundo_plano(self):
        s = self.aberto(malhas=True)
        arquivo = s.base() / s.conjuntos()[0] / "malhas.bin"
        certo = arquivo.read_bytes()
        arquivo.write_bytes(certo[:-9])
        solta, chamadas = threading.Event(), []
        real = F.gravar_malhas

        def lenta(*a):
            chamadas.append(1)
            solta.wait(20)
            return real(*a)
        with mock.patch.object(F, "gravar_malhas", lenta):
            for _ in range(3):
                r = self.c.get(ESTUDO + "malhas", params=dict(s=s.d["session"]))
                self.assertEqual((r.status_code, r.json()), (202, dict(estado="montando", feito=0)))

            self.assertEqual(self.c.get(EDITOR + "image", params=dict(s=s.d["session"], index=3)).status_code, 200)
            self.bits(s, 1)
            solta.set()
            r = self.esperar(s)
        self.assertEqual((r.status_code, r.content == certo, len(chamadas), E._MONTANDO), (200, True, 1, {}))

    def test_malha_de_antes_da_mascara_mudar_nao_serve(self):
        s = self.estudo(malhas=True)
        e = next(e for e in s.abrir().estruturas if e["nome"] == "Aorta_ai")
        pasta = s.base() / s.conjuntos()[0]
        antes = (pasta / "malhas.bin").read_bytes()

        def mudar(_texto, dados):
            dados[37:39][dados[37:39] == e["rotulo"]] = 0
        T.refazer(pasta / (F._nome_da_camada(e["camada"], s.abrir().camadas) + ".nii.gz"), mudar)
        self.abrir(s)
        r = self.c.get(ESTUDO + "malhas", params=dict(s=s.d["session"]))
        self.assertEqual(r.status_code, 202)
        self.assertNotEqual(self.esperar(s).content, antes)

    def test_falha_e_dita_uma_vez_e_pode_ser_tentada_de_novo(self):
        s = self.aberto()
        with mock.patch.object(F, "gravar_malhas", side_effect=PermissionError(13, "x", s.pasta)):
            self.recusa(self.esperar(s), "MALHAS")
        self.assertEqual(self.esperar(s).status_code, 200)
        with mock.patch.object(F, "malhas_prontas", return_value=""), mock.patch.object(F, "gravar_malhas", side_effect=F.Recusa("TROCADO")):
            self.recusa(self.esperar(s), "TROCADO")

    def test_camada_salva_com_o_caso_aberto_nao_deixa_o_3d_montando_sem_fim(self):
        s = self.aberto()
        for i in s.num.values():
            self.bits(s, i)
        arquivo, e = self.camada_de(s, "Aorta_ai")

        def cortar(_texto, dados):
            dados[37:39][dados[37:39] == e["rotulo"]] = 0
        T.refazer(arquivo, cortar)
        with mock.patch.object(F, "gravar_malhas", side_effect=F.gravar_malhas) as monta:
            self.recusa(self.esperar(s), "TROCADO")
            self.assertEqual(monta.call_count, 1)
        self.pedir(s, "close")
        self.abrir(s)
        self.assertEqual(self.esperar(s).status_code, 200)

    def test_erro_da_montagem_nao_passa_para_quem_reabre_o_caso(self):
        s = self.aberto()
        with mock.patch.object(F, "gravar_malhas", side_effect=MemoryError()):
            self.assertEqual(self.c.get(ESTUDO + "malhas", params=dict(s=s.d["session"])).status_code, 202)
            for _ in range(400):
                if not E._MONTANDO:
                    break
                time.sleep(.01)
        self.assertEqual(E._MONTANDO, {})
        self.pedir(s, "close")
        self.abrir(s)
        self.assertEqual(self.esperar(s).status_code, 200)

    def test_pasta_que_nao_deixa_gravar_e_descoberta_antes_de_montar(self):
        s = self.aberto()
        with mock.patch.object(F, "_escrever", side_effect=PermissionError(13, "x")), mock.patch.object(F, "gravar_malhas") as monta:
            self.recusa(self.esperar(s), "MALHAS")
        self.assertEqual(monta.call_count, 0)
        self.assertEqual(self.esperar(s).status_code, 200)
        self.assertFalse(list(s.base().rglob("*.parcial")))

    def test_dois_casos_montam_um_de_cada_vez_e_sem_mexer_na_tabela_da_tela(self):
        casos, dentro, pico = [self.aberto(), self.aberto()], [], []

        def montar(estudo, _conferir):
            dentro.append(1)
            pico.append(len(dentro))
            estudo.estruturas[0]["voxels"] = -7
            time.sleep(.3)
            dentro.pop()
            raise OSError("fim")
        with mock.patch.object(F, "gravar_malhas", montar):
            for s in casos:
                self.assertEqual(self.c.get(ESTUDO + "malhas", params=dict(s=s.d["session"])).status_code, 202)
            for s in casos:
                self.recusa(self.esperar(s), "MALHAS")
        self.assertEqual(pico, [1, 1])
        self.assertFalse([s for s in casos if any(e["voxels"] == -7 for e in s.sessao.estudo.estruturas)])

    def test_cena_do_editor_nao_perde_a_peca_minima_e_le_as_vizinhas(self):
        s = self.aberto()
        i, vizinhas = s.num["Haste_ai"], [n for n in s.num.values() if n != s.num["Haste_ai"]]
        r = self.pedir(s, "scene", rois=[i], studio=[i, *vizinhas]).json()
        self.assertEqual((r["skipped"], len(r["meshes"])), ([], 1))
        v = np.array(r["meshes"][0]["vertices"])
        self.assertGreater(len(r["meshes"][0]["faces"]), 20)
        np.testing.assert_allclose((v.min(0) + v.max(0)) / 2, s.mm(5.5, [(20.25, 20.25)])[0], atol=.3)

        self.assertTrue(all("voxels" in s.sessao.rois[n] for n in vizinhas))

    def test_fechar_o_caso_para_a_montagem(self):
        s = self.aberto()
        parou, comecou = [], threading.Event()

        def sem_fim(_estudo, conferir):
            comecou.set()
            for _ in range(2000):
                try:
                    conferir()
                except InterruptedError:
                    parou.append(1)
                    raise
                time.sleep(.005)
        with mock.patch.object(F, "gravar_malhas", sem_fim):
            self.assertEqual(self.c.get(ESTUDO + "malhas", params=dict(s=s.d["session"])).status_code, 202)
            self.assertTrue(comecou.wait(5))
            self.assertEqual(self.pedir(s, "close").json(), {"closed": True})
            for _ in range(400):
                if parou and not E._MONTANDO:
                    break
                time.sleep(.01)
        self.assertEqual((parou, E._MONTANDO), ([1], {}))

    def test_coracao_e_o_do_estudo_e_nao_o_da_serie(self):
        s = self.estudo(coracao=True)
        cardiaco.publicar(b"outro arquivo", s.pasta, s.uid)
        self.abrir(s)
        r = self.pedir(s, "cardiac-study")
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertEqual(([m["roi"] for m in d["meshes"]], [c["roi"] for c in d["curves"]]),
                         (["coracao:heart_ventricle_left", "coracao:heart_ventricle_right"], [modos.LINHA_DA]))
        self.assertEqual({x["id"] for x in s.d["estudo"]["so_ver"]}, {m["roi"] for m in d["meshes"] + d["curves"]})
        sem = self.estudo()
        cardiaco.publicar(arquivo_do_coracao(sem), sem.pasta, sem.uid)
        self.abrir(sem)
        self.assertFalse(sem.d["cardiac_study"])
        self.recusa(self.pedir(sem, "cardiac-study"), "CARDIAC_STUDY")

    def test_coracao_estragado_nao_impede_o_caso_de_abrir(self):
        s = self.estudo(coracao=True)
        (s.base() / s.conjuntos()[0] / "coracao.nii.gz").write_bytes(b"x")
        self.abrir(s)
        self.assertEqual(s.d["estudo"]["so_ver"], [])
        self.recusa(self.pedir(s, "cardiac-study"), "CARDIAC_STUDY")

    def test_sem_malhas_a_cena_do_editor_usa_o_traco(self):
        s = self.aberto()
        i = s.num["Liver_ai"]
        r = self.pedir(s, "scene", rois=[i], studio=[i]).json()
        self.assertEqual((r["skipped"], [m["roi"] for m in r["meshes"]]), ([], [i]))
        v, f = np.array(r["meshes"][0]["vertices"]), np.array(r["meshes"][0]["faces"])
        a, b, c = (v[f[:, k]] - v.mean(0) for k in range(3))
        ml = abs(np.einsum("ij,ij->", a, np.cross(b, c)) / 6000)
        self.assertLess(abs(ml / next(x["volume_ml"] for x in s.d["rois"] if x["id"] == i) - 1), .06)
        with mock.patch("radai_contour_scene._studio_surface", side_effect=AssertionError("usou os voxels")):
            self.assertEqual(self.pedir(s, "scene", rois=[i], studio=[i]).json()["skipped"], [])


class Projecao(Base):
    def rota_de_hoje(self, s, **k):
        if not hasattr(self, "recon"):
            import radai_recon3d_screen
            app = FastAPI()
            radai_recon3d_screen.montar(app)
            self.recon = TestClient(app)
            self.addCleanup(radai_recon3d_screen._soltar_cache_visual)
        r = self.recon.get("/api/recon3d/projecao", params=dict(b=s.b, **k))
        self.assertEqual(r.status_code, 200)
        return r.content

    def nossa(self, s, **k):
        r = self.c.get(ESTUDO + "projecao", params=dict(s=s.d["session"], **k))
        self.assertEqual((r.status_code, r.headers["content-type"], r.headers["cache-control"]), (200, "image/png", "no-store"), r.text[:200] if r.status_code != 200 else "")
        return r.content

    def test_mip_e_minip_iguais_aos_da_rota_de_hoje(self):
        import cv2
        vistas = set()
        for nome, iop in (("axial", T.AXIAL), ("prona", T.PRONA), ("sagital", T.SAGITAL), ("obliqua", T.OBLIQUA)):
            s = self.aberto(iop=iop)
            for modo in ("mip", "minip"):
                for eixo, laje, pos, janela in ((0, 9, .5, "mediastino"), (0, 1, 0, "cerebro"), (1, 20, .8, "pulmao"), (2, 100, 1, "osso")):
                    with self.subTest(nome, modo=modo, eixo=eixo):
                        k = dict(modo=modo, eixo=eixo, laje=laje, pos=pos, janela=janela)
                        a, hoje = self.nossa(s, **k), self.rota_de_hoje(s, **k)
                        if nome == "obliqua":

                            x, y = (cv2.imdecode(np.frombuffer(p, np.uint8), cv2.IMREAD_UNCHANGED).astype(int) for p in (a, hoje))
                            self.assertEqual(x.shape, y.shape)
                            self.assertLessEqual((np.abs(x - y).max(), np.count_nonzero(x != y)), (1, x.size // 1000))
                        else:
                            self.assertEqual(a, hoje)
                        vistas.add(a)
            self.pedir(s, "close")

        self.assertGreater(len(vistas), 24)

    def test_media_e_a_media_dos_cortes(self):
        import cv2
        import radai_recon3d as recon
        s = self.aberto()
        v = s.sessao.geo["volume"].astype(float)
        for eixo, laje, pos, quais in ((0, 12, .5, slice(4, 8)), (1, 15, .5, slice(15, 25)), (2, 1, 0, slice(0, 1))):
            with self.subTest(eixo=eixo):
                a = v[(slice(None),) * eixo + (quais,)].mean(eixo)
                certo = recon.plano_para_a_tela(a.astype(np.float32), eixo, s.sessao.display.spacing, ("sup", "post", "esq"))
                w = s.sessao.window
                certo = np.clip((certo - w["center"]) / w["width"] + .5, 0, 1) * 255
                saiu = cv2.imdecode(np.frombuffer(self.nossa(s, modo="media", eixo=eixo, laje=laje, pos=pos), np.uint8), cv2.IMREAD_UNCHANGED)
                self.assertEqual(saiu.shape[:2], certo.shape)
                self.assertLessEqual(np.abs(saiu.astype(float) - certo).max(), 1.01)

    def test_laje_tem_piso_e_teto(self):
        s = self.aberto(n=60)
        with mock.patch.object(type(s.sessao.display), "sample", autospec=True, side_effect=type(s.sessao.display).sample) as cortes:
            for laje, quantos in ((-5, 1), (0, 1), (120, 40), (9999, 40)):
                cortes.reset_mock()
                self.nossa(s, modo="mip", eixo=0, laje=laje)
                self.assertEqual(cortes.call_count, quantos)

    def test_pedido_errado_e_recusado(self):
        s = self.aberto()
        for k, codigo in ((dict(modo="soma"), "INVALID_INPUT"), (dict(eixo=3), "INVALID_INPUT"), (dict(laje="nan"), "INVALID_INPUT"), (dict(pos="inf"), "INVALID_INPUT"),
                          (dict(eixo="x"), "INVALID_INPUT"), (dict(laje=""), "INVALID_INPUT"), (dict(pos="1,5"), "INVALID_INPUT"), (dict(janela="x"), "INVALID_WINDOW")):
            with self.subTest(k):
                self.recusa(self.c.get(ESTUDO + "projecao", params=dict(s=s.d["session"], **k)), codigo, 400)
        self.recusa(self.c.get(ESTUDO + "casos?limite=x"), "INVALID_INPUT", 400)

    def test_projecao_para_quando_a_tela_desiste(self):
        s, vezes = self.aberto(), []
        with self.assertRaises(InterruptedError):
            E.projecao(s.sessao, "mip", 1, 60, .5, "auto", parar=lambda: vezes.append(1) or len(vezes) > 2)
        self.assertEqual(len(vezes), 3)


def png(lado=(900, 500), **k):
    from PIL import Image
    f = io.BytesIO()
    Image.new("RGBA", lado, (200, 30, 40, 255)).save(f, "PNG", **k)
    return base64.b64encode(f.getvalue()).decode()


class Casos(Base):
    def capa(self, s, dado):
        return self.c.post(ESTUDO + "capa", json=dict(s.chaves, png=dado))

    def test_lista_da_estacao(self):
        s, fora = self.estudo(), T.Serie()
        shutil.rmtree(fora.pasta)
        indice.registrar(fora.uid, fora.pasta, "c", pid="P9", modalidade="CT", regioes=["torax"], modos=["anatomia"], estruturas=3, cortes=9)
        indice.registrar(s.uid, s.pasta, "c", pid="P1", date="20200101", modalidade="CT", regioes=["torax"], modos=["anatomia", "vascular"], estruturas=5, cortes=12)
        with mock.patch.object(os.path, "isdir", side_effect=AssertionError("abriu a pasta")):
            lista = self.c.get(ESTUDO + "casos").json()["casos"]
        self.assertEqual([(c["id"], c["cortes"], c["estruturas"], c["modos"]) for c in lista], [("P1", 12, 5, ["anatomia", "vascular"]), ("P9", 9, 3, ["anatomia"])])
        self.assertEqual(len(self.c.get(ESTUDO + "casos?limite=1").json()["casos"]), 1)
        bom, sumido = (self.c.get(ESTUDO + "caso", params=dict(b=c["b"])).json() for c in lista)
        self.assertEqual((bom["situacao"], bom["paciente"], bom["id"], bom["exame"], bom["data"], bom["cortes"], bom["modos"], bom["capa"]),
                         ("", "Zuleica Quintanilha", "PRONT778899", "TC DE PROVA", "20200101", 12, ["anatomia"], False))
        self.assertEqual((sumido["situacao"], sumido["texto"]), ("SEM_PASTA", "A pasta deste caso não está acessível."))
        self.assertEqual(self.c.post(ESTUDO + "abrir", json=dict(b=lista[0]["b"])).status_code, 200)

    def test_a_lista_tem_teto(self):
        with mock.patch.object(indice, "listar", return_value=[]) as listar:
            for pedido in ("", "?limite=999999", "?limite=-3"):
                self.assertEqual(self.c.get(ESTUDO + "casos" + pedido).json(), dict(casos=[]))
        self.assertEqual([c.args[0] for c in listar.call_args_list], [200, 1000, 1])

    def test_situacao_do_cartao(self):
        s, sem = self.estudo(), T.Serie()
        total = s.abrir().camadas
        ultima = s.base() / s.conjuntos()[0] / (F._nome_da_camada(total, total) + ".nii.gz")
        ver = lambda x: self.c.get(ESTUDO + "caso", params=dict(b=radai_thumbnail.bilhete(x.pasta, x.uid))).json()
        self.assertEqual((ver(sem)["situacao"], ver(sem)["paciente"]), ("SEM_ESTUDO", "Zuleica Quintanilha"))
        self.assertEqual(self.c.get(ESTUDO + "capa", params=dict(b=radai_thumbnail.bilhete(sem.pasta, sem.uid))).status_code, 404)
        self.assertGreater(total, 1)
        self.assertEqual(ver(s)["situacao"], "")
        os.rename(ultima, str(ultima) + "_")
        self.assertEqual(ver(s)["situacao"], "INCOMPLETO")
        os.rename(str(ultima) + "_", ultima)
        for p in Path(s.pasta).glob("*.dcm"):
            p.unlink()
        self.assertEqual(ver(s)["situacao"], "SEM_IMAGENS")
        self.recusa(self.c.get(ESTUDO + "caso?b=x"), "INVALID_TICKET", 400)

    def test_capa_e_regravada_sem_o_que_veio_junto(self):
        from PIL import Image
        from PIL.PngImagePlugin import PngInfo
        s = self.aberto()
        self.assertEqual(self.c.get(ESTUDO + "capa", params=dict(b=s.b)).status_code, 404)
        info = PngInfo()
        info.add_text("Paciente", "Zuleica")
        self.assertEqual(self.capa(s, png(pnginfo=info)).json(), dict(gravada=True))
        r = self.c.get(ESTUDO + "capa", params=dict(b=s.b))
        self.assertEqual(r.headers["cache-control"], "no-store")
        self.assertEqual((r.status_code, r.headers["content-type"], b"Zuleica" in r.content, b"tEXt" in r.content), (200, "image/png", False, False))
        self.assertEqual((Image.open(io.BytesIO(r.content)).size, Image.open(io.BytesIO(r.content)).getpixel((9, 9))), ((640, 356), (200, 30, 40)))
        self.assertTrue(self.c.get(ESTUDO + "caso", params=dict(b=s.b)).json()["capa"])
        self.pedir(s, "close")
        self.assertTrue(self.abrir(s)["estudo"]["capa"])
        self.assertEqual(s.abrir().camadas, s.sessao.estudo.camadas)

    def test_capa_errada_e_recusada(self):
        from PIL import Image
        s, larga = self.aberto(), io.BytesIO()
        Image.new("1", (5000, 4000)).save(larga, "PNG")
        self.assertLess(len(larga.getvalue()), E.CAPA_BYTES)
        self.recusa(self.capa(s, base64.b64encode(larga.getvalue()).decode()), "PAYLOAD_LIMIT", 413)
        grande = base64.b64encode(b"\x89PNG\r\n\x1a\n" + os.urandom(E.CAPA_BYTES)).decode()
        self.recusa(self.capa(s, grande), "PAYLOAD_LIMIT", 413)
        self.recusa(self.capa(s, "A" * (2 * E.CAPA_BYTES)), "PAYLOAD_LIMIT", 413)
        bomba = zlib.compress(b"\0" * 1000)
        cabeca = b"IHDR" + struct.pack(">IIBBBBB", 60000, 60000, 8, 2, 0, 0, 0)
        bomba = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + cabeca + struct.pack(">I", zlib.crc32(cabeca)) + struct.pack(">I", len(bomba)) + b"IDAT" + bomba + b"\0\0\0\0"
        for ruim in (base64.b64encode(b"GIF89a" + b"\0" * 50).decode(), "não é base64", None, 7, "", base64.b64encode(bomba).decode()):
            r = self.capa(s, ruim)
            self.assertIn((r.status_code, r.json()["error"]), ((400, "INVALID_INPUT"), (413, "PAYLOAD_LIMIT")))
        self.assertFalse(list(s.base().rglob("capa.png*")))

    def test_pasta_so_de_leitura_fica_sem_capa_e_sem_erro(self):
        s = self.aberto()
        with mock.patch.object(F, "_escrever", side_effect=PermissionError(13, "x")):
            self.assertEqual(self.capa(s, png()).json(), dict(gravada=False))
        with mock.patch.object(F, "_insistir", side_effect=PermissionError(13, "x")):
            self.assertEqual(self.capa(s, png()).json(), dict(gravada=False))
        self.assertFalse(list(s.base().rglob("capa.png*")))

    def test_abrir_a_pasta(self):
        s = self.aberto()
        with mock.patch.object(os, "startfile", create=True) as abre:
            self.assertEqual(self.c.post(ESTUDO + "pasta", json=dict(s.chaves, pasta="C:/Windows")).json(), dict(aberta=True))
        abre.assert_called_once_with(str(Path(s.pasta).resolve()))


class Exportar(Base):
    def exportar(self, s, rois, **k):
        return self.c.post(ESTUDO + "exportar", json=dict(s.chaves, rois=rois, **k))

    def dicom(self, s):
        return sorted(p.name for p in Path(s.pasta).glob("*") if not re.fullmatch(r"\d{4}\.dcm|_RadAI", p.name))

    def test_grava_ao_lado_da_serie_e_leva_a_prv(self):
        s = self.aberto()
        r = self.exportar(s, [s.num["Heart_ai"], s.num["Haste_ai"]])
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertEqual((sorted(d["estruturas"]), d["alteradas"], self.dicom(s)), (["Haste_ai", "Heart_ai", "PRV_DA_ai"], [], [d["arquivo"]]))
        self.assertRegex(d["arquivo"], r"^RS_RadAI_ESTUDO_\d{8}-\d{6}_\d{8}\.dcm$")
        ds = pydicom.dcmread(Path(s.pasta) / d["arquivo"])
        nomes = {int(x.ROINumber): str(x.ROIName) for x in ds.StructureSetROISequence}
        aneis = {nomes[int(c.ReferencedROINumber)]: c.ContourSequence for c in ds.ROIContourSequence}
        np.testing.assert_allclose(np.reshape(aneis["Haste_ai"][0].ContourData, (-1, 3)), s.mm(4, caixa(20.1, 20.1, 20.4, 20.4)), atol=.005)
        self.assertEqual(ds.ApprovalStatus, "UNAPPROVED")

    def test_pedido_errado_nao_grava(self):
        s = self.aberto()
        for rois, codigo in (([], "INVALID_INPUT"), (None, "INVALID_INPUT"), ("1", "INVALID_INPUT"), ([99], "INVALID_ROI"), (["C:/x"], "INVALID_ROI"), ([True], "INVALID_ROI"),
                             ([1, "coracao:aorta"], "INVALID_ROI"), ([[1, 1]], "INVALID_ROI")):
            with self.subTest(rois):
                self.recusa(self.exportar(s, rois), codigo, 400)
        self.assertEqual(self.dicom(s), [])

    def test_motivo_de_cada_falha(self):
        s = self.aberto()
        for falha, codigo in ((PermissionError(errno.EACCES, "x"), "SEM_PERMISSAO"), (OSError(errno.EPERM, "x"), "SEM_PERMISSAO"),
                              (OSError(errno.EROFS, "x"), "SEM_PERMISSAO"), (OSError(errno.ENOSPC, "x"), "DISCO_CHEIO"), (OSError(errno.EIO, "x"), "EXPORTAR"),
                              (RuntimeError(s.pasta), "EXPORTAR"), (ValueError(s.pasta), "EXPORTAR"), (F.Recusa("NUVEM"), "NUVEM")):
            with self.subTest(codigo), mock.patch("radai_estudo_export._publicar", side_effect=falha):
                r = self.exportar(s, [s.num["Liver_ai"]])
                self.recusa(r, codigo)
                self.assertNotIn(os.path.basename(s.pasta), r.text)
        with mock.patch("radai_estudo_export.exportar", side_effect=engine.EstruturasRecusadas([("Liver_ai", "sem contorno")])):
            r = self.exportar(s, [s.num["Liver_ai"]])
        self.recusa(r, "ESTRUTURAS_RECUSADAS")
        self.assertEqual(r.json()["estruturas"], [dict(nome="Liver_ai", motivo="sem contorno")])
        self.assertEqual(self.dicom(s), [])
        self.assertEqual(self.exportar(s, [s.num["Liver_ai"]]).status_code, 200)

    def test_uma_exportacao_por_vez(self):
        s = self.aberto()
        E._EXPORTANDO.acquire()
        try:
            self.recusa(self.exportar(s, [1]), "EXPORTANDO")
        finally:
            E._EXPORTANDO.release()
        self.assertEqual(self.exportar(s, [1]).status_code, 200)

    def test_cancelar_no_meio_nao_grava(self):
        s = self.aberto()
        vezes = []
        with self.assertRaises(InterruptedError):
            E.exportar(s.sessao, [s.num["Liver_ai"]], parar=lambda: vezes.append(1) or len(vezes) > 2)
        self.assertEqual((self.dicom(s), E._EXPORTANDO.locked()), ([], False))


if __name__ == "__main__":
    unittest.main()
