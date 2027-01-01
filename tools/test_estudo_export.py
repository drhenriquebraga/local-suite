"""Exportar RTSTRUCT do Estudo Anatômico: o mesmo traço, os mesmos textos, e o Rodar agora sem mudança nenhuma."""
import glob
import hashlib
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

import test_estudo_formato as T
import _cleanup
import numpy as np
import pydicom

import engine
import radai_estudo_export as X
import radai_estudo_formato as F
import radai_sets
import radai_topography


T.PACIENTE.update(StudyDate="20200101", StudyTime="101112", StudyID="1", SeriesNumber=2, PatientSex="O")
caixa, bloco = T.caixa, T.bloco
CORACAO, PRV = bloco(2, 8, 4.5, 4.5, 34.5, 32.5), bloco(3, 7, 10.3, 10.2, 14.7, 15.1)
ROIS = [("Heart_ai", CORACAO, dict(cor=(200, 10, 20), observacao="RadAI: Heart revisado. RadAI: outra nota", descricao_roi="Heart_ai - sugestao")),
        ("PRV_DA_ai", PRV, dict(cor=(1, 2, 3), descricao="PRV_DA / contornos subpixel 1", observacao="RadAI: margem de 5 mm")),
        ("Liver_ai", {**bloco(6, 9, 5, 5, 20, 20), 9: [caixa(4.5, 4.5, 30.5, 30.5), caixa(9.5, 9.5, 20.5, 20.5)[::-1]]},
         dict(descricao="Local Suite / TotalSegmentator")),
        ("Haste_ai", {z: [caixa(20.1, 20.1, 20.4, 20.4)] for z in range(4, 8)}, dict(cor=(9, 8, 7)))]
CHAVES = {"heart": "Heart_ai", "prv_da": "PRV_DA_ai", "liver": "Liver_ai", "pituitary_stalk": "Haste_ai"}


def pacote(cortes):
    return X._pacote([(z, np.array(a, float)) for z, aneis in cortes.items() for a in aneis])


def mascara(cortes, forma=(12, 40, 52)):
    m = np.zeros(forma, bool)
    for z, ((x0, y0), _b, (x1, y1), _d) in ((z, a[0]) for z, a in cortes.items()):
        m[z, int(np.ceil(y0)):int(np.floor(y1)) + 1, int(np.ceil(x0)):int(np.floor(x1)) + 1] = True
    return m


def ler(caminho):
    """{ROIName: (roi, observação, contornos)}"""
    ds = pydicom.dcmread(str(caminho))
    obs = {int(o.ReferencedROINumber): o for o in ds.RTROIObservationsSequence}
    con = {int(c.ReferencedROINumber): c for c in ds.ROIContourSequence}
    return ds, {str(r.ROIName): (r, obs[int(r.ROINumber)], con[int(r.ROINumber)]) for r in ds.StructureSetROISequence}


def pontos(contornos):
    return [np.array(c.ContourData, float).reshape(-1, 3) for c in contornos.ContourSequence]


def arquivos(pasta):
    return sorted(os.path.relpath(os.path.join(r, a), pasta) for r, _d, nomes in os.walk(pasta) for a in nomes)


class Base(unittest.TestCase):
    def setUp(self):
        t = mock.patch.dict(os.environ, RADAI_TPS_DESTINO="eclipse")
        t.start()
        self.addCleanup(t.stop)

    def motor(self, masks, aneis, textos=None, log=None, **k):
        """O motor direto, sem o módulo que exporta."""
        self.serie = getattr(self, "serie", None) or T.Serie()
        nomes = {n: n + "_ai" for n in masks}
        rt, _n = engine.build_rtstruct(
            self.serie.pasta, masks, modalidade="CT", rotulo=radai_sets.ROTULO_DO_ESTUDO, nomes_por_roi=nomes,
            cores_por_roi={n: [1, 2, 3] for n in masks}, aneis_prontos={n: pacote(c) for n, c in aneis.items()},
            aneis_literais=True, textos_por_roi=textos, log=log, **k)
        self.addCleanup(_cleanup.apagar_arvore, os.path.dirname(rt))
        return ler(rt)[1]


class Motor(Base):
    def test_prv_dentro_do_coracao_e_das_grandes_arterias_sai_inteira(self):
        prv = {3: PRV[3], 4: PRV[4], 5: [caixa(40.2, 10.2, 44.6, 15.1)]}
        roi = self.motor({"great_arteries": mascara(CORACAO), "heart": mascara(CORACAO), "prv_da": mascara(prv)}, {"prv_da": prv})["prv_da_ai"]
        lidos = pontos(roi[2])
        self.assertEqual(len(lidos), 3)
        for q, (z, (certo,)) in zip(lidos, prv.items()):
            np.testing.assert_allclose(q, self.serie.mm(z, certo), atol=1e-4)

    def test_cada_estrutura_fica_com_a_procedencia_dela(self):
        textos = {"liver": dict(descricao="Local Suite / outro motor", descricao_roi="Liver_ai - sugestao", tipo_rt="CONTROL")}
        r, o, _c = self.motor({"liver": mascara(CORACAO)}, {"liver": CORACAO}, textos, observacoes={"liver": "RadAI: nota"})["liver_ai"]
        self.assertEqual((r.ROIGenerationDescription, r.ROIDescription, r.ROIGenerationAlgorithm, o.RTROIInterpretedType, o.ROIObservationDescription),
                         ("Local Suite / outro motor", "Liver_ai - sugestao", "AUTOMATIC", "CONTROL", "RadAI: nota"))

    def test_estrutura_minima_sai_com_todos_os_aneis(self):
        haste = ROIS[3][1]
        for nome, m in (("sem voxel", np.zeros((12, 40, 52), bool)), ("dois voxels", mascara({4: [caixa(20, 20, 21, 20)]}))):
            with self.subTest(nome):
                self.assertEqual(len(pontos(self.motor({"pituitary_stalk": m}, {"pituitary_stalk": haste})["pituitary_stalk_ai"][2])), 4)

    def test_anel_invalido_da_erro_com_o_nome_e_nada_fica(self):
        bom, meio = mascara(CORACAO), caixa(5, 5, 9, 9)
        ruins = dict(corte_a_mais={2: [meio], 12: [meio]}, corte_negativo={-1: [meio]}, dois_pontos={2: [meio[:2]]},
                     sem_area={2: [[(5, 5), (9, 9), (7, 7)]]}, infinito={2: [[(5, 5), (np.inf, 9), (7, 7)]]})
        self.serie, temp = T.Serie(), _cleanup.temporaria("radai_estudo_temp_")
        with mock.patch.object(tempfile, "tempdir", temp), self.assertRaises(engine.EstruturasRecusadas) as erro:
            self.motor(dict.fromkeys(["certo", *ruins], bom), dict(ruins, certo=CORACAO))
        self.assertEqual([n for n, _m in erro.exception.estruturas], [n + "_ai" for n in ruins])
        self.assertTrue(all(n in str(erro.exception) and m for n, m in erro.exception.estruturas))
        self.assertEqual(os.listdir(temp), [])

    def test_sem_a_versao_certa_do_gravador_da_erro_claro(self):
        with mock.patch.object(engine, "_rt_utils_instalado", return_value="1.2.6"), self.assertRaisesRegex(RuntimeError, "Repare a instalação"):
            self.motor({"heart": mascara(CORACAO)}, {"heart": CORACAO})

    def test_nada_do_acabamento_roda(self):
        """Fúrcula, medula, contenção e recortes mudariam o que já está pronto; o aviso de observação sem ROI seria falso."""
        falas, aneis = [], {"spinal_cord": bloco(1, 11, 20.2, 20.2, 24.7, 24.7), "heart": CORACAO, "esophagus": bloco(1, 11, 30.1, 20.2, 36.7, 24.7),
                            "lung_arteries": bloco(3, 6, 6.2, 6.2, 9.8, 9.8), "aorta": bloco(1, 11, 24.2, 20.2, 31.7, 25.7)}
        rois = self.motor({n: mascara(c) for n, c in aneis.items()}, aneis, log=falas.append, observacoes={"heart": "x"})
        self.assertEqual(sorted(rois), sorted(n + "_ai" for n in aneis))
        for n, cortes in aneis.items():
            for q, (z, (certo,)) in zip(pontos(rois[n + "_ai"][2]), cortes.items(), strict=True):
                np.testing.assert_allclose(q, self.serie.mm(z, certo), atol=1e-4)
        self.assertFalse([f for f in falas if "nao entrou" in f or "SUSPEITA" in f or "SOBREPOSICAO" in f])


def impressao(caminho):
    """Resumo do RTSTRUCT inteiro, sem data nem hora e com os UIDs trocados pela ordem em que aparecem."""
    uids, partes = {}, []

    def andar(ds):
        for el in ds:
            if el.VR == "SQ":
                partes.append("%s[%d" % (el.tag, len(el.value)))
                for item in el.value:
                    andar(item)
            elif el.VR == "UI" and not str(el.value).startswith("1.2.840.10008."):
                partes.append("%s=%d" % (el.tag, uids.setdefault(str(el.value), len(uids))))
            elif el.keyword == "ContourData":

                partes.append("%s=%s" % (el.tag, (np.round(np.array(el.value, float), 4) + 0.).tolist()))
            elif el.VR not in ("DA", "TM"):
                partes.append("%s=%s" % (el.tag, el.value))
    andar(pydicom.dcmread(str(caminho)))
    return hashlib.sha256("\n".join(partes).encode("utf-8")).hexdigest()[:16]


class RodarAgora(Base):
    # GUARDA: resumos do RTSTRUCT que o motor gravava antes de existir `aneis_literais`. Mudança pedida no acabamento os
    # troca; mudança feita para o estudo, não.
    ANTES = {("axial", False): "d58392e4af6b9b7b", ("axial", True): "6bfc6703a46dac6b",
             ("obliqua", False): "c562a1e82f9b58cd", ("obliqua", True): "ad6c8241dcb07410"}

    def test_sem_o_parametro_sai_o_mesmo_arquivo(self):
        def bola(z, y, x, r, passo=(3., 1.5, 1.25)):
            g = np.ogrid[:12, :40, :52]
            return sum(((a - c) * p) ** 2 for a, c, p in zip(g, (z, y, x), passo)) <= r * r
        masks = dict(heart=bola(6, 20, 24, 14), aorta=bola(6, 14, 38, 6), liver=bola(3, 26, 12, 11), spinal_cord=bola(6, 34, 26, 5),
                     lung_left=bola(7, 12, 12, 13), esophagus=bola(6, 28, 30, 4), pituitary_stalk=bola(9, 5, 45, 2),
                     lung_arteries=bola(7, 20, 40, 5), great_arteries=bola(6, 14, 38, 6))
        vasos = {7: [caixa(41.2, 18.3, 44.7, 21.6)], 6: [caixa(37.1, 13.2, 39.3, 15.4)]}
        for nome, iop in dict(axial=T.AXIAL, obliqua=T.OBLIQUA).items():
            for acabado in (False, True):
                with self.subTest(nome, acabado=acabado):
                    k = dict(suavizar_mm=1.5, derivar=True, descontar=True) if acabado else {}
                    rt, _n = engine.build_rtstruct(T.Serie(iop=iop).pasta, {c: m.copy() for c, m in masks.items()}, modalidade="CT", versao_worker="x",
                                                   observacoes={"heart": "nota"}, prv_da_apos_heart=lambda _m: (bola(6, 14, 20, 4), "margem"),
                                                   aneis_prontos={"lung_arteries": pacote(vasos)}, **k)
                    self.addCleanup(_cleanup.apagar_arvore, os.path.dirname(rt))
                    self.assertEqual(impressao(rt), self.ANTES.get((nome, acabado)))


class Exportar(Base):
    def caso(self, rois=ROIS, chaves=CHAVES, iop=T.AXIAL, **k):
        s = T.Serie(iop=iop, **k)
        s.gravar(rois, chaves=chaves)
        return s

    def quais(self, s, *nomes):
        return [(e["camada"], e["rotulo"]) for e in s.abrir().estruturas if not nomes or e["nome"] in nomes]

    def exportar(self, s, *nomes, **k):
        return X.exportar(s.pasta, s.uid, self.quais(s, *nomes), **k)

    def test_mesmos_aneis_em_cada_orientacao(self):
        for nome, iop in dict(axial=T.AXIAL, prona=T.PRONA, sagital=T.SAGITAL, de_pe=T.DE_PE, obliqua=T.OBLIQUA).items():
            with self.subTest(nome):
                s = self.caso(iop=iop)
                ds, rois = ler(os.path.join(s.pasta, self.exportar(s)["arquivo"]))
                self.assertEqual(sorted(rois), sorted(n for n, *_ in ROIS))
                for roi, ((_e, _m, aneis),) in T.tudo(s.abrir()).items():
                    itens = rois[roi][2].ContourSequence
                    for c, q, (z, xy) in zip(itens, pontos(rois[roi][2]), aneis, strict=True):
                        self.assertEqual(c.ContourImageSequence[0].ReferencedSOPInstanceUID, s.sops[z])
                        self.assertEqual(c.ContourGeometricType, "CLOSED_PLANAR")
                        np.testing.assert_allclose(q, s.mm(z, xy), atol=1e-4)

    def test_textos_cores_e_rascunho(self):
        s = self.caso()
        antes = {str(r.ROIName): (r, o, c) for r, o, c in ler(os.path.join(s.saida, "rs.dcm"))[1].values()}
        antes["Liver_ai"][1].RTROIInterpretedType = "ORGAN"
        ds, rois = ler(os.path.join(s.pasta, self.exportar(s)["arquivo"]))
        for n, (r, o, c) in antes.items():
            r2, o2, c2 = rois[n]
            self.assertEqual((r2.ROIGenerationDescription, r2.ROIDescription, o2.get("ROIObservationDescription", ""), o2.RTROIInterpretedType, c2.ROIDisplayColor),
                             (r.ROIGenerationDescription, r.ROIDescription, o.ROIObservationDescription, o.RTROIInterpretedType, c.ROIDisplayColor), n)
        self.assertEqual((ds.ApprovalStatus, ds.StructureSetLabel, ds.StructureSetName, ds.SeriesDescription),
                         ("UNAPPROVED", "ESTUDO ANATOMICO", "ESTUDO ANATOMICO - RASCUNHO", "ESTUDO ANATOMICO - RASCUNHO"))
        self.assertIn("NAO APROVADA", ds.StructureSetDescription)
        self.assertEqual((ds.StudyInstanceUID, ds.FrameOfReferenceUID, ds.PatientID, str(ds.PatientName)),
                         (s.estudo, s.quadro, T.PACIENTE["PatientID"], T.PACIENTE["PatientName"]))

    def test_tipo_da_roi_vem_do_estudo(self):
        s = T.Serie()
        rt = s.rt([("Lvl_II_ai", CORACAO)])
        ds = pydicom.dcmread(rt)
        ds.RTROIObservationsSequence[0].RTROIInterpretedType = "CONTROL"
        ds.save_as(rt)
        F.gravar(s.pasta, s.uid, [dict(rt=rt, chaves={"x": "Lvl_II_ai"})], ["anatomia"], malhas=False)
        self.assertEqual(ler(os.path.join(s.pasta, self.exportar(s)["arquivo"]))[1]["Lvl_II_ai"][1].RTROIInterpretedType, "CONTROL")

    def test_o_coracao_leva_a_prv_e_ela_vai_sozinha(self):
        s = self.caso()
        self.assertEqual(self.exportar(s, "Heart_ai")["estruturas"], ["Heart_ai", "PRV_DA_ai"])
        self.assertEqual(self.exportar(s, "PRV_DA_ai")["estruturas"], ["PRV_DA_ai"])
        r = self.exportar(s, "Liver_ai", "Haste_ai")
        self.assertEqual(r["estruturas"], ["Liver_ai", "Haste_ai"])
        self.assertEqual(sorted(ler(os.path.join(s.pasta, r["arquivo"]))[1]), ["Haste_ai", "Liver_ai"])

    def test_duas_exportacoes_no_mesmo_segundo_sao_dois_arquivos(self):
        s = self.caso()
        agora = time.time()
        with mock.patch.object(X.time, "time", return_value=agora):
            um = self.exportar(s, "Liver_ai")["arquivo"]
            with open(os.path.join(s.pasta, um), "rb") as f:
                conteudo = f.read()
            dois = self.exportar(s)["arquivo"]
        self.assertNotEqual(um, dois)
        for n in (um, dois):
            self.assertRegex(n, r"^RS_RadAI_ESTUDO_\d{8}-\d{6}_%s\.dcm$" % s.uid[-8:].replace(".", r"\."))
        with open(os.path.join(s.pasta, um), "rb") as f:
            self.assertEqual(f.read(), conteudo)

    def test_so_o_arquivo_novo_muda_na_pasta(self):
        s = self.caso()
        entrega = os.path.join(s.pasta, "RS_RadAI_20200101_%s.dcm" % s.uid[-8:])
        with open(entrega, "wb") as f:
            f.write(b"entrega")
        temp, antes = _cleanup.temporaria("radai_estudo_temp_"), arquivos(s.pasta)
        with mock.patch.object(tempfile, "tempdir", temp):
            r = self.exportar(s)
        self.assertEqual(sorted(set(arquivos(s.pasta)) ^ set(antes)), [r["arquivo"]])
        self.assertEqual(os.listdir(temp), [])

    def test_mascara_mudada_em_outro_programa_sai_pela_mascara(self):
        s = self.caso([("Liver_ai", bloco(6, 9, 5, 5, 20, 20)), ("Spleen_ai", bloco(6, 9, 30, 5, 40, 20)), ("Um_ai", bloco(2, 3, 30, 5, 34, 9))], {})

        def mexer(texto, dados):
            rotulo = {e["nome"]: e["rotulo"] for e in texto["estruturas"]}
            dados[dados == rotulo["Liver_ai"]] = 0
            dados[8:12, 6:10, 7] = rotulo["Liver_ai"]
            dados[dados == rotulo["Um_ai"]] = 0
            dados[31, 6, 2] = rotulo["Um_ai"]
        T.refazer(glob.glob(glob.escape(str(s.base())) + "/*/camada_01_de_01.nii.gz")[0], mexer)
        r = self.exportar(s)
        self.assertEqual(r["alteradas"], ["Liver_ai", "Um_ai"])
        rois = ler(os.path.join(s.pasta, r["arquivo"]))[1]
        self.assertEqual([rois[n][0].ROIGenerationDescription for n in ("Liver_ai", "Spleen_ai")], [X.ALTERADA, "AI / contornos subpixel 1"])
        for n, z, certo in (("Liver_ai", 7, (7.5, 5.5, 11.5, 9.5)), ("Um_ai", 2, (30.5, 5.5, 31.5, 6.5))):
            q, = pontos(rois[n][2])
            lim = s.mm(z, [certo[:2], certo[2:]])
            np.testing.assert_allclose([q.min(0), q.max(0)], [lim.min(0), lim.max(0)], atol=1e-3)

    def test_mascara_apagada_recusa_e_diz_qual(self):
        s = self.caso([("Liver_ai", bloco(6, 9, 5, 5, 20, 20)), ("Spleen_ai", bloco(6, 9, 30, 5, 40, 20))], {})

        def apagar(texto, dados):
            dados[dados == texto["estruturas"][0]["rotulo"]] = 0
        T.refazer(glob.glob(glob.escape(str(s.base())) + "/*/camada_01_de_01.nii.gz")[0], apagar)
        self.recusa(s, engine.EstruturasRecusadas, [("Liver_ai", X.APAGADA)])

    def recusa(self, s, tipo, estruturas=None, quais=None, **k):
        antes = arquivos(s.pasta)
        with self.assertRaises(tipo) as erro:
            X.exportar(s.pasta, s.uid, self.quais(s) if quais is None else quais, **k)
        if estruturas:
            self.assertEqual(erro.exception.estruturas, estruturas)
        self.assertEqual(arquivos(s.pasta), antes)
        return erro.exception

    def test_nome_repetido_diz_as_duas(self):
        s = self.caso([("Coração", CORACAO), ("Coracao ", PRV), ("Liver_ai", PRV)], {"heart": "Coração", "liver": "Liver_ai"})
        erro = self.recusa(s, engine.EstruturasRecusadas)
        self.assertEqual({n.strip() for n, _m in erro.estruturas}, {"Coração", "Coracao"})
        self.assertEqual(self.exportar(s, "Coração", "Liver_ai")["estruturas"], ["Coracao", "Liver_ai"])

    def test_pedido_que_nao_vale(self):
        s = self.caso()
        self.recusa(s, ValueError, quais=[])
        self.assertEqual(self.recusa(s, F.Recusa, quais=[(1, 200)]).codigo, "TROCADO")
        self.assertEqual(self.recusa(s, F.Recusa, conjunto="20200101-000000-abcd").codigo, "TROCADO")
        self.exportar(s, "Liver_ai", conjunto=s.abrir().conjunto)
        with mock.patch.object(F, "_recusar_destino", side_effect=F.Recusa("NUVEM")):
            self.assertEqual(self.recusa(s, F.Recusa).codigo, "NUVEM")

    def test_cancelar_em_qualquer_ponto_nao_deixa_nada(self):
        s = self.caso()
        passos = []
        self.exportar(s, conferir=lambda: passos.append(1))
        self.assertGreaterEqual(len(passos), 4)
        for n in range(len(passos)):
            conta = iter(range(len(passos)))

            def parar():
                if next(conta) == n:
                    raise InterruptedError
            self.recusa(s, InterruptedError, conferir=parar)

    def test_arquivo_gerado_que_nao_confere_nao_e_gravado(self):
        s, certo = self.caso(), engine.build_rtstruct

        def estragar(mudar):
            def f(*a, **k):
                rt, nomes = certo(*a, **k)
                ds = pydicom.dcmread(rt)
                mudar(ds)
                ds.save_as(rt)
                return rt, nomes
            return mock.patch.object(engine, "build_rtstruct", f)

        def sem_contorno(ds):
            ds.ROIContourSequence[0].ContourSequence = []

        def a_mais(ds):
            ds.StructureSetROISequence[0].ROIName = "Outra"
            ds.StructureSetROISequence.append(pydicom.Dataset())
            ds.StructureSetROISequence[-1].ROIName, ds.StructureSetROISequence[-1].ROINumber = "Heart_ai", 1

        def outra_serie(ds):
            ds.ReferencedFrameOfReferenceSequence[0].RTReferencedStudySequence[0].RTReferencedSeriesSequence[0].SeriesInstanceUID = "1.2.3"

        def outro_corte(ds):
            ds.ROIContourSequence[1].ContourSequence[0].ContourImageSequence[0].ReferencedSOPInstanceUID = "1.2.3"
        with estragar(sem_contorno):
            self.recusa(s, engine.EstruturasRecusadas, [("Heart_ai", X.SEM_CONTORNO)])
        for mudar in (a_mais, outra_serie, outro_corte):
            with self.subTest(mudar.__name__), estragar(mudar):
                self.recusa(s, ValueError)

    def test_furo_ligado_a_borda_quando_o_destino_pede(self):
        s = self.caso()
        with mock.patch.dict(os.environ, RADAI_TPS_DESTINO="monaco"):
            r = self.exportar(s, "Liver_ai")
        c = ler(os.path.join(s.pasta, r["arquivo"]))[1]["Liver_ai"][2]
        self.assertEqual(len(c.ContourSequence), 4)
        q = pontos(c)[-1] - s.origem
        area = abs(engine._area_assinada(q[:, :2])) / (1.5 * 1.25)
        self.assertAlmostEqual(area, 26 * 26 - 11 * 11, delta=.05)

    @unittest.skipUnless(os.name == "nt", "permissão do Windows")
    def test_pasta_sem_permissao_nao_deixa_parcial(self):
        s = self.caso(n=10)
        quais, antes = self.quais(s), arquivos(s.pasta)
        negar = subprocess.run(["icacls", s.pasta, "/deny", "*S-1-1-0:(OI)(CI)(WD,AD)"], capture_output=True)
        self.addCleanup(subprocess.run, ["icacls", s.pasta, "/remove:d", "*S-1-1-0"], capture_output=True)
        self.assertEqual(negar.returncode, 0)
        with self.assertRaises(PermissionError):
            X.exportar(s.pasta, s.uid, quais)
        self.assertEqual(arquivos(s.pasta), antes)

    def test_disco_cheio_no_fim_nao_deixa_parcial(self):
        s = self.caso()
        with mock.patch.object(X.os, "rename", side_effect=OSError(28, "sem espaço")):
            self.recusa(s, OSError)
        with mock.patch.object(F, "_escrever", side_effect=OSError(28, "sem espaço")):
            self.recusa(s, OSError)


class NomeDoArquivo(unittest.TestCase):
    ESTUDO, STUDY = "RS_RadAI_ESTUDO_20261228-101112_12345678.dcm", "RS_RadAI_20261228_12345678.dcm"

    def test_nao_conta_como_entrega(self):
        self.assertEqual(radai_topography.entregas_a_substituir(["RS_RadAI_ESTUDO_x_12345678.dcm", self.ESTUDO, self.STUDY]), [self.STUDY])
        self.assertEqual(radai_sets.arquivos_da_serie([self.ESTUDO, self.STUDY], "1.2.12345678"), [self.STUDY])
        import radai_watcher
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, self.ESTUDO), "wb").close()
            self.assertFalse(radai_watcher._rtstruct_da_serie_em(d, "1.2.12345678"))
            open(os.path.join(d, self.STUDY), "wb").close()
            self.assertTrue(radai_watcher._rtstruct_da_serie_em(d, "1.2.12345678"))

    def test_as_telas_reconhecem_o_nome(self):
        import radai_viewseg
        c = radai_sets.do_arquivo(self.ESTUDO)
        self.assertEqual((c["rotulo"], c["nome"], c["entregue"]), ("Estudo Anatômico, exportado",) * 2 + (False,))
        self.assertFalse(radai_sets.e_entregue(self.ESTUDO))
        r = radai_viewseg.rotulo_do_arquivo(self.ESTUDO)
        self.assertEqual((r["rotulo"], r["entregue"], r["plugin"]), ("Estudo Anatômico, exportado", False, False))
        self.assertEqual(radai_sets.do_arquivo(self.STUDY)["cod"], "oar")


if __name__ == "__main__":
    unittest.main()
