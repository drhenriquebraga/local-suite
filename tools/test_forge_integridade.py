"""Regressão com volumes artificiais e objetos DICOM em memória."""
import sys
sys.stdout.reconfigure(encoding="utf-8")

import argparse
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

import nibabel as nib
import numpy as np
import SimpleITK as sitk

RAIZ = Path(__file__).resolve().parents[1]
APP = RAIZ / "app/forge"
if not (APP / "forge_servidor.py").is_file():
    APP = RAIZ / "forge/app"
sys.path.insert(0, str(APP))

import forge_acervo
import forge_baixar
import forge_dicom as dc
import forge_importar
import forge_lote
import forge_offline
from forge_integridade import Conflito, copia_tecnica, pasta_local
from forge_servidor import Forge, gravar_json, ler_json, sha
from forge_exportar import Exportacao


def volume(p, arr, affine=None):
    p.parent.mkdir(parents=True, exist_ok=True)
    img = nib.Nifti1Image(arr, np.diag([-10., 10., -10., 1.]) if affine is None else affine)
    img.header["descrip"] = b"texto_privado"
    img.header.extensions.append(nib.nifti1.Nifti1Extension(6, b"marcador"))
    nib.save(img, str(p))
    return p


class Integridade(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.d = Path(temp.name)
        self.f = Forge(dict(dados=self.d, revisor="Teste"))
        self.a = np.zeros((9, 9, 9), np.uint8)
        self.a[4, 4, 4] = 1
        acs = []
        for i, aid in enumerate(("A", "B")):
            raiz = self.d / aid
            volume(raiz / "um/imagem.nii.gz", self.a + i)
            volume(raiz / "um/ref.nii.gz", self.a)
            acs.append(dict(id=aid, nome=aid, raiz=str(raiz), formato="pastas", tc="{id}/imagem.nii.gz",
                            licenca="CC BY 4.0", classe_licenca="aberta"))
        gravar_json(self.d / "acervo/acervos.json", dict(acervos=acs))
        casos = [dict(id="um", acervo=a) for a in ("A", "B")]
        self.pid = self.f.criar_projeto(dict(nome="Teste", casos=casos, regiao_trabalho="ref.nii.gz",
                                             estruturas=[dict(nome="PRV_DA")]))["id"]
        self.p = self.f.projeto(self.pid)
        self.c, self.b = self.p["casos"]
        self.cid = self.c["id"]
        self.pasta = self.p["_pasta"] / "casos" / self.cid
        self.arq = self.pasta / "revisao/PRV_DA_revisada.nii.gz"

    def abrir(self):
        return self.f.abrir_caso(self.pid, self.cid)

    def salvar(self, ab, status="revisado", ponto=False):
        arr = (np.frombuffer(ab["camadas"], "<u2") & 1).astype("u1")
        if ponto:
            arr[0] ^= 1
        return self.f.salvar(self.pid, self.cid, arr.tobytes(), status,
                             dict(minutos=5, observacoes="nota", sha256_tc=ab["meta"]["sha256_tc"], gravada=ab["meta"]["estruturas"][0]["gravada"]),
                             caixa=json.loads(json.dumps(ab["meta"]["caixa"])))

    def exportar(self, cascata=False):
        exp = Exportacao(Obj(dados=self.d, projeto=self.pid, dataset=501, incluir_duvida=False, prv_da=cascata))
        exp.rodar()
        return Path(exp.estado["destino"])

    def test_prioridade_explicita_so_na_copia(self):
        pid = self.f.criar_projeto(dict(nome="Duas", casos=[dict(id="um", acervo="A")],
            estruturas=[dict(nome="Alfa"), dict(nome="Beta")]))["id"]
        projeto = self.f.projeto(pid)
        cid = projeto["casos"][0]["id"]
        for est in projeto["estruturas"]:
            ab = self.f.abrir_caso(pid, cid, est["id"])
            m = np.zeros(len(ab["camadas"]) // 2, dtype="u1")
            m[0:4] = 1
            m[5+est["valor"]] = 1
            gravada = next(x["gravada"] for x in ab["meta"]["estruturas"] if x["id"] == est["id"])
            self.f.salvar(pid, cid, m.tobytes(), "revisado", dict(sha256_tc=ab["meta"]["sha256_tc"], gravada=gravada), est["id"])
        originais = {f: f.read_bytes() for f in projeto["_pasta"].rglob("*_revisada.nii.gz")}
        self.assertEqual(len([f for f in originais if f.parent.name == "revisao"]), 2)
        a = Obj(dados=self.d, projeto=pid, dataset=501, incluir_duvida=False)
        exp = Exportacao(a)
        with self.assertRaisesRegex(ValueError, "4 voxels"):
            exp.rodar()
        self.assertEqual(list((self.d / "exportacao").iterdir()), [])
        chave = exp.estado["conflito"]["chave"]
        for valor in (1, 2):
            a.prioridades = json.dumps({chave: valor})
            exp = Exportacao(a)
            exp.rodar()
            ds = Path(exp.estado["destino"])
            dados = np.asarray(nib.load(str(next((ds / "labelsTr").glob("*.nii.gz")))).dataobj)
            self.assertEqual(int((dados == valor).sum()), 5)
            self.assertEqual(int((dados == 3 - valor).sum()), 1)
            self.assertEqual(originais, {f: f.read_bytes() for f in originais})

    def test_recorte_e_historico(self):
        a = self.a.copy()
        a[:, 4, 4] = 1
        volume(self.pasta / "rascunho/prv_da/mascara.nii.gz", a)
        ab = self.abrir()
        self.assertEqual(ab["meta"]["forma"], [9, 7, 7])
        self.salvar(ab)
        img = nib.load(str(self.arq))
        np.testing.assert_array_equal(img.dataobj, a)
        np.testing.assert_array_equal(img.affine, ab["ct"].affine)
        self.salvar(self.abrir(), ponto=True)
        self.assertEqual(np.count_nonzero(np.asarray(nib.load(str(self.arq)).dataobj) != a), 1)
        self.assertEqual(len(list((self.pasta / "historico").rglob("ficha.json"))), 2)

    def test_rascunho_conflito(self):
        velho = self.abrir()
        self.salvar(velho, "rascunho", True)
        atual = self.abrir()
        self.assertEqual(atual["meta"]["minutos_anteriores"], 5)
        self.assertEqual(atual["meta"]["observacoes"], "nota")
        self.assertEqual(np.frombuffer(atual["camadas"], "<u2").sum(), 1)
        with self.assertRaises(Conflito):
            self.salvar(velho)
        self.salvar(atual)
        self.salvar(self.abrir(), "rascunho")
        self.assertFalse(self.f.estado_caso(self.p, self.c)["exportavel"])

    def test_homonimos_exportacao_e_adulteracao(self):
        self.assertNotEqual(self.cid, self.b["id"])
        self.salvar(self.abrir(), ponto=True)
        self.assertFalse(self.f.estado_caso(self.p, self.b)["exportavel"])
        ds = self.exportar()
        self.assertEqual(len(list((ds / "labelsTr").iterdir())), 1)
        imagem = next((ds / "imagesTr").iterdir())
        self.assertFalse(nib.load(str(imagem)).header.extensions)
        self.assertEqual(ler_json(ds / "procedencia.json")["casos"][0]["hashes"][imagem.name], sha(imagem))
        volume(self.arq, self.a)
        self.assertFalse(self.f.estado_caso(self.p, self.c)["exportavel"])
        with self.assertRaises(SystemExit):
            self.exportar()

    def test_sala_limpa_e_troca_imagem(self):
        self.salvar(self.abrir(), ponto=True)
        gravar_json(self.p["_pasta"] / "projeto.json", dict(ler_json(self.p["_pasta"] / "projeto.json"), fontes_proibidas=["A"]))
        with self.assertRaises(SystemExit):
            self.exportar()
        volume(self.d / "A/um/imagem.nii.gz", self.a + 3)
        self.assertFalse(self.f.estado_caso(self.p, self.c)["exportavel"])

    def test_migracao_sem_sobrescrever(self):
        arq = self.p["_pasta"] / "projeto.json"
        gravar_json(arq, dict(ler_json(arq), casos=[dict(acervo="A", id="um")]))
        base = self.pasta.parent / "um/rascunho/prv_da/mascara.nii.gz"
        volume(base, self.a)
        anterior = arq.read_bytes()
        self.assertEqual(self.f.migrar_casos(self.pid), 1)
        self.assertEqual(self.f.migrar_casos(self.pid), 0)
        self.assertEqual(next(arq.parent.glob("projeto_antes_*")).read_bytes(), anterior)
        self.assertEqual(sha(base), sha(self.pasta / "rascunho/prv_da/mascara.nii.gz"))
        self.assertEqual(np.frombuffer(self.abrir()["camadas"], "<u2").sum(), 1)

    def test_ambiguo_legado(self):
        arq = self.p["_pasta"] / "projeto.json"
        gravar_json(arq, dict(ler_json(arq), casos=[dict(acervo=a, id="um") for a in ("A", "B")]))
        with self.assertRaises(Conflito):
            self.f.projeto(self.pid)
        with self.assertRaises(Conflito):
            self.f.migrar_casos(self.pid)

    def test_nifti_misto(self):
        orig = self.d / "entrada"
        for i, ext in enumerate(("nii", "nii.gz")):
            volume(orig / str(i) / ("ct." + ext), self.a + i)
        self.assertEqual(forge_importar.main(Obj(dados=self.d, pasta=orig, nome="Local", licenca="")), 0)
        self.assertEqual(ler_json(self.d / "acervo/indice.json")["total"], 2)
        for p in (self.d / "acervo/proprio").rglob("imagem.nii.gz"):
            img = nib.load(str(p))
            self.assertFalse(img.header.extensions)
            self.assertFalse(img.header["descrip"].item())

    def test_nnunet(self):
        raiz = self.d / "nn"
        for cid in ("amos_0001", "amos_0123", "caso_0000"):
            volume(raiz / "imagesTr" / (cid + ".nii.gz"), self.a)
        self.assertEqual([a[0] for a in forge_acervo.casos_nnunet(raiz)], ["amos_0001", "amos_0123", "caso"])
        gravar_json(raiz / "dataset.json", dict(channel_names={"0":"CT"}))
        volume(raiz / "imagesTr/caso_0001.nii.gz", self.a)
        self.assertEqual([a[0] for a in forge_acervo.casos_nnunet(raiz)], ["amos_0001", "amos_0123", "caso"])
        fontes = [a for a in forge_offline.FONTES.values() if a["formato"] == "nnunet"]
        self.assertEqual(len(fontes), 9)
        for a in fontes:
            ac = dict(a, raiz=str(raiz))
            gravar_json(self.d / "acervo/acervos.json", dict(acervos=[ac]))
            gravar_json(self.d / "acervo/indice.json", dict(imagens=[dict(acervo=a["id"], id="amos_0001", arquivo_imagem="imagesTr/amos_0001.nii.gz")]))
            lote = forge_lote.Lote(Obj(dados=self.d, projeto=self.pid, casos=[], threads=1))
            self.assertTrue(lote.caminhos(dict(id="amos_0001", acervo=a["id"]))[2].is_file())

    def test_offline(self):
        aid = "atlas_cardiaco_aberto"
        f = forge_offline.FONTES[aid]
        raiz = self.d / "atlas"
        for cid in ("LUNG1-FAKE", "LCTSC-FAKE"):
            volume(raiz / cid / "IMAGES/CT.nii.gz", self.a)
        forge_baixar.registrar(self.d, f, raiz)
        self.assertEqual(len(forge_acervo.tarefas_do_acervo(dict(f, raiz=str(raiz)))[1]), 1)
        idx = dict(acervos={aid: {}, "privado": {}}, falhas=[dict(acervo="privado")],
                   imagens=[dict(acervo=aid, id="LCTSC-FAKE", licenca=f["licenca"]), dict(acervo="privado", id="privado")])
        gravar_json(self.d / "acervo/indice.json", idx)
        reg = self.f.acervos() + [dict(id="privado", raiz=str(self.d / "A"), classe_licenca="propria")]
        gravar_json(self.d / "acervo/acervos.json", dict(acervos=reg))
        pacote = forge_offline.montar(self.d, self.d / "saida")
        for p in pacote.rglob("*"):
            self.assertNotIn("privado", p.name)
            self.assertNotIn("LUNG1", p.name)
            if p.suffix == ".json":
                self.assertNotIn("privado", p.read_text(encoding="utf-8"))
        with patch.object(forge_offline, "reindexar", side_effect=ValueError("interrupção")):
            with self.assertRaises(ValueError):
                forge_offline.instalar(self.d / "nova", pacote)
        self.assertEqual(ler_json(self.d / "nova/acervo/acervos.json")["acervos"], [])
        forge_offline.instalar(self.d / "nova", pacote)
        self.assertEqual(ler_json(self.d / "nova/acervo/indice.json")["total"], 1)
        manifesto = ler_json(pacote / "manifesto.json")
        gravar_json(pacote / "manifesto.json", dict(manifesto, sha256={**manifesto["sha256"], "../x": "a"*64}))
        with self.assertRaisesRegex(ValueError, "Caminho"):
            forge_offline.instalar(self.d / "nova", pacote)
        gravar_json(pacote / "manifesto.json", manifesto)
        original = (pacote / "indice.json").read_bytes()
        (pacote / "indice.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "alterado"):
            forge_offline.instalar(self.d / "nova", pacote)
        self.assertEqual(ler_json(self.d / "nova/acervo/indice.json")["total"], 1)
        (pacote / "indice.json").write_bytes(original)
        reg[-1]["raiz"] = str(self.d / "desconectado")
        gravar_json(self.d / "acervo/acervos.json", dict(acervos=reg))
        with patch.object(forge_offline, "reindexar", return_value=ler_json(pacote / "indice.json")):
            outro = forge_offline.montar(self.d, self.d / "saida")
        self.assertNotEqual(pacote, outro)
        self.assertNotIn("privado", (outro / "acervos_bundle.json").read_text(encoding="utf-8"))
        with self.assertRaises(PermissionError):
            pasta_local(self.d / "OneDrive" / "saida")

    def test_cascata_e_reserva(self):
        self.salvar(self.abrir(), ponto=True)
        guia = volume(self.pasta / "guias/MOOSE_cardiaco.nii.gz", self.a)
        imagem = self.d / "A/um/imagem.nii.gz"
        gravar_json(guia.parent / "guias.json", {guia.name: dict(sha256_tc=sha(imagem), sha256=sha(guia), modelo="moose-cardiac")})
        item = dict(acervo="A", id="um", modalidade="TC", divisao="treino")
        gravar_json(self.d / "acervo/indice.json", dict(imagens=[item]))
        with patch("forge_modelos.catalogo", return_value=[dict(id="moose-cardiac", nome="Câmaras", classe="aberta",
                                                               licenca_pesos="CC BY 4.0")]):
            ds = self.exportar(True)
        self.assertEqual(len(ler_json(ds / "dataset.json")["channel_names"]), 2)
        self.assertEqual(len(list((ds / "imagesTr").glob("*.nii.gz"))), 2)
        item["divisao"] = "teste"
        gravar_json(self.d / "acervo/indice.json", dict(imagens=[item]))
        self.assertFalse(self.f.estado_caso(self.p, self.c)["exportavel"])
        with self.assertRaises(SystemExit):
            self.exportar()

    def test_automatico_ausente_e_orfao(self):
        arq = self.pasta / "segmentacao/m/Alvo.nii.gz"
        volume(arq, self.a)
        est = dict(id="alvo", nome="Alvo", valor=1, origem="modelo", modelo=dict(tarefa="m", estrutura="Alvo"))
        proj = dict(self.p, estruturas=[est], segmentacoes=[dict(tarefa="m", estruturas=["Alvo"])], casos=[self.c])
        ficha = dict(tarefa="m", status="rascunho", concluida=True, caso=self.cid, projeto=self.pid, acervo="A",
                     licenca_modelo="CC BY 4.0", sha256_pesos="a" * 64, sha256_tc=sha(self.d / "A/um/imagem.nii.gz"),
                     rotulos={"1": "Alvo"}, estruturas={"Alvo": dict(nome="Alvo", sha256=sha(arq))})
        def estado():
            return self.f.estado_caso(proj, self.c)["estado"]
        with patch("forge_modelos.catalogo", return_value=[dict(id="m", nome="Modelo", classe="aberta", licenca_pesos="CC BY 4.0")]):
            self.assertEqual(estado(), "pendente")
            gravar_json(arq.parent / "ficha.json", ficha)
            self.assertEqual(estado(), "automatico")
            arq.unlink()
            self.assertEqual(estado(), "pendente")
            self.assertTrue(forge_lote.pendencias(proj, proj["_pasta"], segmentar=True, forge=self.f))
            gravar_json(arq.parent / "ficha.json", dict(ficha, estruturas={}, ausentes=["Alvo"]))
            self.assertEqual(estado(), "ausente")
            self.assertFalse(forge_lote.pendencias(proj, proj["_pasta"], segmentar=True, forge=self.f))

    def test_sem_recorte_e_alteracao_externa(self):
        (self.d / "A/um/ref.nii.gz").unlink()
        ab = self.abrir()
        self.assertEqual(ab["meta"]["forma"], [9, 9, 9])
        self.salvar(ab, ponto=True)
        self.assertEqual(np.count_nonzero(nib.load(str(self.arq)).dataobj), 1)
        anterior = self.abrir()
        volume(self.pasta / "guias/nova.nii.gz", self.a)
        self.salvar(anterior)
        anterior = self.abrir()
        volume(self.d / "A/um/imagem.nii.gz", self.a + 5)
        with self.assertRaises(Conflito):
            self.salvar(anterior)

    def test_pedido_unico(self):
        dados = dict(pedido="teste", cartoes=["c1"], uids=["u1"])
        self.f.segmentacao_enviada(self.pid, dados)
        self.assertTrue(self.f.segmentacao_enviada(self.pid, dados)["repetido"])
        self.assertEqual(ler_json(self.p["_pasta"] / "segmentacao_fila.json")["cartoes"], ["c1"])

    def test_registro_concorrente(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda a: forge_baixar.registrar(self.d, dict(id=a), self.d / a), ["C", "D"]))
        self.assertEqual({a["id"] for a in self.f.acervos()}, {"A", "B", "C", "D"})

    def test_licenca_adiada_e_retomada(self):
        self.f.configurar(self.pid, dict(licenca_alvo="Decidir depois"))
        p = self.f.projeto(self.pid)
        with self.assertRaisesRegex(ValueError, "licença"):
            self.f.conferir_exportacao(p, self.c)
        with self.assertRaisesRegex(ValueError, "licença"):
            self.f.exportar(self.pid, {})
        with self.assertRaisesRegex(ValueError, "licença"):
            self.f.configurar(self.pid, dict(licenca_alvo="Livre inventada"))
        self.assertEqual(self.f.projeto(self.pid)["licenca_alvo"], "Decidir depois")
        for lic in ("CC BY-NC 4.0", "CC BY-NC-SA 4.0", "Pesquisa não comercial"):
            self.f.configurar(self.pid, dict(licenca_alvo=lic))
            self.assertEqual(self.f.projeto(self.pid)["licenca_alvo"], lic)
        self.assertRaises(ValueError, self.f.criar_projeto, dict(nome="Repetido", estruturas=[dict(nome="X"), dict(nome="x")]))
        self.assertRaises(ValueError, self.f.criar_projeto, dict(nome="Vazio", estruturas=[]))

    def test_protocolo_da_suite(self):
        import forge_protocolo as fp
        import forge_servidor as servidor
        ls = servidor.achar_local_suite()
        self.assertTrue(fp.codigo_suite(ls))
        import engine
        import radai_config
        ts = [t for t in self.f.catalogo_segmentacao()["tarefas"] if t["motor"] == "suite"]
        for mod, nome in (("CT", "TC"), ("MR", "RM")):
            real = [(t["nome"], e["padrao"]) for t in ts if t["modalidade"] == nome for e in t["estruturas"]]
            self.assertCountEqual(real, [(e["task"], e["nome_padrao"]) for e in radai_config.linhas_da_tabela(mod)[0]])
        t = next(t for t in ts if t["nome"] == "total_v3")
        def existente(nome, pos):
            return dict(nome=nome, origem="modelo", revisar=True,
                        modelo=dict(tarefa=t["tarefa"], estrutura=nome, pos_processamento=pos))
        with self.assertRaises(ValueError):
            self.f.criar_projeto(dict(nome="Inválido", estruturas=[existente("inventada", False)]))
        x = np.zeros((29, 24, 21), dtype=np.int16)
        x[2:10, 3:13, 4:14] = 1
        x[12:24, 4:17, 4:15] = 2
        volume(self.d / "A/um/imagem.nii.gz", x)
        gravar_json(self.d / "acervo/indice.json", dict(imagens=[dict(id="um", acervo="A", modalidade="TC")]))
        pid = self.f.criar_projeto(dict(nome="Quatro", casos=[dict(acervo="A", id="um")],
            estruturas=[dict(nome="Nova A"),dict(nome="Nova B"),existente("spleen", False), existente("liver", True)]))["id"]
        proj = self.f.projeto(pid)
        self.assertEqual([e["valor"] for e in proj["estruturas"]], [1,2,3,4])
        etapa, = forge_lote.etapas_do_projeto(proj, True)
        self.assertEqual(etapa["pos_por_estrutura"], dict(spleen=False, liver=True))
        lote = forge_lote.Lote(Obj(dados=self.d, projeto=pid, threads=1, casos=[], segmentar=True))
        lote.ls = ls
        caso = proj["casos"][0]
        def inferir(ref, task, device, jid, cruas, suavizar):
            cruas[task] = {"spleen": (x == 1).T, "liver": (x == 2).T}
        with patch.dict(t, instalada=True), patch.object(fp, "assinatura", return_value="b"*64), patch.object(engine, "run_ts_task", side_effect=inferir) as rede:
            lote.etapa_segmentacao(caso, etapa)
            rede.assert_called_once()
        ficha = self.f.segmentacao_valida(proj, caso, etapa["modelo"], ["spleen","liver"])
        self.assertEqual(ficha["pos_por_estrutura"],etapa["pos_por_estrutura"])
        self.assertFalse(ficha["ausentes"])
        raiz = proj["_pasta"] / "casos" / caso["id"] / "segmentacao" / etapa["modelo"]
        np.testing.assert_array_equal(np.asarray(nib.load(str(raiz / "spleen.nii.gz")).dataobj), x == 1)
        self.assertTrue((raiz / "liver.nii.gz").exists())
        self.assertEqual(self.f.abrir_caso(pid, caso["id"], "spleen")["meta"]["partida"]["tipo"], "rascunho_ia")
        proj["segmentacoes"][0]["pos_por_estrutura"]["spleen"] = True
        self.assertIsNone(self.f.segmentacao_valida(proj, caso, etapa["modelo"], ["spleen"]))
        with self.assertRaises(ValueError):
            fp.verificar_modalidade(self.d, caso, "RM")

    def test_licenca(self):
        for t in ("restrita", "indefinida", "", "CC BY-NC 3.0"):
            self.assertFalse(forge_baixar.licenca_comercial(t))
        with self.assertRaises(ValueError):
            self.f.conferir_licenca_derivado(dict(tarefa="inventada", licenca="CC BY 4.0"), self.p, "X")

    def test_contornos(self):
        img = sitk.Image([10, 10, 3], sitk.sitkInt16)
        def quadrado(a, b, tipo):
            return Obj(ContourGeometricType=tipo, ContourData=[a,a,1,b,a,1,b,b,1,a,b,1])
        roi = Obj(ReferencedROINumber=1, ContourSequence=[])
        ds = Obj(ROIContourSequence=[roi])
        with patch.object(dc.pydicom, "dcmread", return_value=ds):
            for tipo in ("OPEN_PLANAR", "OPEN_NONPLANAR"):
                roi.ContourSequence = [quadrado(1,7,tipo)]
                with self.assertRaises(ValueError):
                    dc.rtstruct_para_mascaras("teste", img)
            roi.ContourSequence = [quadrado(1,7,"CLOSED_PLANAR")]
            self.assertEqual(dc.rtstruct_para_mascaras("teste",img)["ROI_1"].sum(), 49)
            roi.ContourSequence = [quadrado(1,7,"CLOSEDPLANAR_XOR"), quadrado(3,5,"CLOSEDPLANAR_XOR")]
            self.assertEqual(dc.rtstruct_para_mascaras("teste",img)["ROI_1"].sum(), 40)

    def test_seg(self):
        img = sitk.Image([9, 9, 3], sitk.sitkInt16)
        fg = Obj(SegmentIdentificationSequence=[Obj(ReferencedSegmentNumber=1)],
                 PlanePositionSequence=[Obj(ImagePositionPatient=[0,0,1])], PixelMeasuresSequence=[Obj(PixelSpacing=[1,1])],
                 PlaneOrientationSequence=[Obj(ImageOrientationPatient=[1,0,0,0,1,0])])
        ds = Obj(SegmentSequence=[Obj(SegmentNumber=1, SegmentLabel="A")], pixel_array=self.a[4], PerFrameFunctionalGroupsSequence=[fg])
        with patch.object(dc.pydicom, "dcmread", return_value=ds):
            self.assertTrue(dc.seg_para_mascaras("teste", img)["A"][1,4,4])
            fg.PlaneOrientationSequence[0].ImageOrientationPatient = [-1,0,0,0,-1,0]
            with self.assertRaises(ValueError):
                dc.seg_para_mascaras("teste", img)
        pares = dc.casar({i: dict(estudo="a", quadro=i) for i in ("x", "y")}, [dict(tipo="SEG", estudo="a", refs=set())])
        self.assertFalse(any(p[2] for p in pares))


if __name__ == "__main__":
    unittest.main(verbosity=2)
