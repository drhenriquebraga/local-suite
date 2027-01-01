"""TC ou RM sem segmentação no Click AI Studio: motivo na lista, convite, primeira estrutura, gravação, acervo, rascunho, reabertura e lista compacta."""
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
import _cleanup

os.environ.setdefault("RADAI_CALIB_DIR", _cleanup.temporaria("radai_sem_seg_calib_"))
import numpy as np
import pydicom

import radai_archive
import radai_contour_edit as nucleo
import radai_dicom
import radai_series_source
import radai_tabela_acervo
import radai_thumbnail
import radai_varrer
import radai_view
from radai_contour_edit_i18n import ERRORS, LANGUAGES, TEXT
from test_copiar_contorno import serie
from test_copiar_contorno_tela import E, FORMA, PARTIDAS, Estudio, imagem
from test_editor_cursor_ia_browser import _chromium

NOME = "GTV_Pulmao_Dir_1"
CONVITE, RECUSA, VAZIO = ".rce-invite", ".rce-load[data-refused=true]", ".rce-empty-studio"
TIPO_2 = ("AccessionNumber", "ReferringPhysicianName", "OperatorsName")


def mudar(arquivos, f):
    for k, arquivo in enumerate(arquivos):
        ds = pydicom.dcmread(arquivo)
        if f(ds, k) is not False:
            ds.save_as(arquivo)


def sem(campo):
    return lambda arquivos: mudar(arquivos, lambda ds, k: delattr(ds, campo))


def cortado(ds, k):
    ds.PixelData = ds.PixelData[:len(ds.PixelData) // 4 * 2] if k == 3 else ds.PixelData


def localizador(ds, k):
    if k:
        return False
    ds.ImageOrientationPatient = [0, 1, 0, 0, 0, -1]


def topograma(pasta, corte):
    """O topograma que alguns aparelhos e exportações deixam com o identificador dos cortes."""
    ds = pydicom.dcmread(corte)
    localizador(ds, 0)
    ds.ImageType = ["ORIGINAL", "PRIMARY", "LOCALIZER"]
    ds.SOPInstanceUID = ds.file_meta.MediaStorageSOPInstanceUID = pydicom.uid.generate_uid()
    ds.save_as(Path(pasta) / "CT_topograma.dcm")
    return Path(pasta) / "CT_topograma.dcm", str(ds.SOPInstanceUID)


def inclinado(ds, k):
    x, y, z = ds.ImagePositionPatient
    ds.ImagePositionPatient = [x, float(y) + .6 * k, z]


def pet(ds, k):
    ds.Modality = "PT"
    ds.SOPClassUID = ds.file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.128"



NAO_ABREM = {
    "uma imagem só": ("ONE_IMAGE", lambda arquivos: [a.unlink() for a in arquivos[1:]]),
    "sem imagem nos arquivos": ("NO_PIXELS", sem("PixelData")),
    "um arquivo cortado": ("NO_PIXELS", lambda arquivos: mudar(arquivos, cortado)),
    "sem posição": ("NO_POSITION", sem("ImagePositionPatient")),
    "sem direção": ("NO_POSITION", sem("ImageOrientationPatient")),
    "sem tamanho do pixel": ("NO_POSITION", sem("PixelSpacing")),
    "sem referência espacial": ("NO_POSITION", sem("FrameOfReferenceUID")),
    "localizador junto dos cortes": ("MIXED_SERIES", lambda arquivos: mudar(arquivos, localizador)),
    "falta um corte": ("UNEVEN_SLICES", lambda arquivos: arquivos[4].unlink()),
    "cortes desalinhados": ("TILTED_SLICES", lambda arquivos: mudar(arquivos, inclinado)),
    "outra modalidade": ("UNSUPPORTED_GEOMETRY", lambda arquivos: mudar(arquivos, pet)),
}


def fechar_sessoes():
    for k in list(nucleo._SESSIONS):
        nucleo.close_session(k)


def valores(arquivo, campos):
    ds = pydicom.dcmread(arquivo)
    return [str(ds[campo].value or "") for campo in campos]


def acervo_proprio(teste):
    """O índice do acervo numa pasta só deste teste."""
    pasta = tempfile.TemporaryDirectory()
    teste.addCleanup(pasta.cleanup)
    ambiente = mock.patch.dict(os.environ, RADAI_CALIB_DIR=pasta.name)
    ambiente.start()
    teste.addCleanup(ambiente.stop)


class Motivo(unittest.TestCase):
    def test_cada_serie_que_nao_abre_diz_o_seu_motivo(self):
        for caso, (codigo, estragar) in NAO_ABREM.items():
            with self.subTest(caso), tempfile.TemporaryDirectory() as pasta:
                uid, arquivos = serie(pasta)
                estragar(arquivos)
                with self.assertRaises(nucleo.EditError) as erro:
                    nucleo.Session(Path(pasta), uid, [a for a in arquivos if a.exists()])
                self.assertEqual((erro.exception.code, erro.exception.status), (codigo, 400))

    def test_o_topograma_com_o_identificador_dos_cortes_fica_de_fora(self):
        with tempfile.TemporaryDirectory() as pasta:
            uid, arquivos = serie(pasta)
            so_cortes = nucleo.load_geometry(arquivos, uid)
            extra, _ = topograma(pasta, arquivos[0])
            for ordem in ([extra, *arquivos], [*arquivos, extra]):
                geo = nucleo.load_geometry(ordem, uid)
                self.assertEqual((geo["files"], geo["volume"].shape, geo["spacing"]), (so_cortes["files"], so_cortes["volume"].shape, so_cortes["spacing"]))

            mudar(arquivos[4:5], lambda ds, k: setattr(ds, "ImageType", ["ORIGINAL", "PRIMARY", "LOCALIZER"]))
            self.assertEqual(len(nucleo.header_geometry(arquivos, uid)["files"]), len(arquivos))

    def test_o_motivo_existe_nas_doze_linguas_e_cabe_em_duas_frases(self):
        for codigo in {c for c, _ in NAO_ABREM.values()}:
            for lingua in LANGUAGES:
                with self.subTest(codigo=codigo, lingua=lingua):
                    texto = ERRORS[codigo][lingua]
                    self.assertNotEqual(texto, ERRORS["EDIT_FAILED"][lingua])
                    self.assertLessEqual(sum(texto.count(p) for p in ".。।"), 2)


class Lista(unittest.TestCase):
    """A lista da aba Aponte uma pasta."""

    def buscar(self, uso, pasta):
        d = radai_varrer.iniciar(uso, str(pasta), dias=0, em_segundo_plano=False)
        return radai_varrer.estado(d["v"])["linhas"]

    def test_o_que_abre_vem_primeiro_e_o_resto_diz_por_que_nao_abre(self):
        with tempfile.TemporaryDirectory() as base:
            base = Path(base)
            uids = {}
            for nome, modalidade in (("a_um_corte", "CT"), ("b_sem_imagem", "CT"), ("c_pet", "CT"), ("d_dose", "CT"), ("e_tc", "CT"), ("f_rm", "MR")):
                (base / nome).mkdir()
                uids[nome], arquivos = serie(base / nome, modalidade=modalidade)
                if nome == "a_um_corte":
                    NAO_ABREM["uma imagem só"][1](arquivos)
                elif nome == "b_sem_imagem":
                    sem("PixelData")(arquivos)
                elif nome == "c_pet":
                    mudar(arquivos, pet)
                elif nome == "d_dose":
                    mudar(arquivos, lambda ds, k: setattr(ds, "Modality", "RTDOSE"))
            radai_view.registrar_varredura()
            linhas = self.buscar(radai_view.USO_DA_VARREDURA, base)
            self.assertEqual({l["uid"] for l in linhas[:2]}, {uids["e_tc"], uids["f_rm"]})
            for l in linhas[:2]:
                self.assertTrue(l["b"] and l["sem_contorno"] and not l.get("recusa"), l)
            motivos = {l["uid"]: l["recusa"] for l in linhas[2:]}
            self.assertEqual(motivos, {uids["a_um_corte"]: ERRORS["ONE_IMAGE"]["pt-BR"], uids["b_sem_imagem"]: ERRORS["NO_PIXELS"]["pt-BR"],
                                       uids["c_pet"]: radai_view.SO_TC_E_RM})
            self.assertFalse([l for l in linhas[2:] if l["bilhete"] or l.get("b")])

            outras = self.buscar("series", base)
            self.assertNotIn(uids["c_pet"], {l["uid"] for l in outras})
            self.assertFalse([l for l in outras if l.get("nunca_abre")])

    def test_muita_serie_recusada_nao_esconde_as_que_abrem(self):
        linhas = {str(i): dict(uid=str(i), nunca_abre=i % 3 > 0) for i in range(300)}
        saida = radai_varrer._linhas_series(dict(dados=dict(trava=threading.RLock(), por_uid=linhas)))
        self.assertEqual([l["uid"] for l in saida[:100]], [str(i) for i in range(0, 300, 3)])
        self.assertEqual(len(saida), 100 + radai_varrer.TETO_RECUSADAS)

    def test_os_motivos_e_os_textos_do_popup_tem_as_doze_linguas(self):
        import re
        import radai_phrases as frases
        tabela = {frases.normalizar(l[0]): l for l in frases.TABELA}
        ditas = [ERRORS["ONE_IMAGE"]["pt-BR"], ERRORS["NO_PIXELS"]["pt-BR"], radai_view.SO_TC_E_RM, radai_view.NENHUMA_CONTORNADA, *radai_view.AJUDA_DA_SERIE]
        ditas += re.findall(r"data-radai-frase>([^<]+)<", radai_view.ACERVO_HTML + radai_view.PASTA_HTML + "<b data-radai-frase>Nenhuma TC ou RM nesta pasta<")
        for frase in ditas:
            with self.subTest(frase=frase):
                linha = tabela[frases.normalizar(frase)]
                self.assertEqual(len([c for c in linha if c.strip()]), 12)


class Gravar(unittest.TestCase):
    def test_a_primeira_gravacao_cria_um_rtstruct_ligado_a_serie(self):
        for modalidade in ("CT", "MR"):
            with self.subTest(modalidade), tempfile.TemporaryDirectory() as pasta:
                uid, arquivos = serie(pasta, (20, 60, 64), (3., 1.5, 1.5), modalidade=modalidade)
                antes = {a.name: a.read_bytes() for a in arquivos}
                s = nucleo.Session(Path(pasta), uid, arquivos)
                self.assertEqual((s.state()["rois"], s.state()["rs_files"]), ([], []))
                s.new_roi(NOME, [255, 61, 77])
                z, y, x = np.ogrid[:20, :60, :64]
                bola = ((z - 9) * 3.) ** 2 + ((y - 30) * 1.5) ** 2 + ((x - 34) * 1.5) ** 2 <= 18 ** 2
                s.mask(1)[:] = bola
                s.bump(1)
                nome = s.save()["basename"]
                ds = pydicom.dcmread(Path(pasta) / nome)
                cab = {str(c.SOPInstanceUID): c for c in (pydicom.dcmread(a, stop_before_pixels=True) for a in arquivos)}
                um = next(iter(cab.values()))
                self.assertEqual((ds.Modality, ds.StudyInstanceUID, ds.PatientID, ds.ApprovalStatus),
                                 ("RTSTRUCT", um.StudyInstanceUID, um.PatientID, "UNAPPROVED"))
                quadro, = ds.ReferencedFrameOfReferenceSequence
                estudo, = quadro.RTReferencedStudySequence
                ligada, = estudo.RTReferencedSeriesSequence
                self.assertEqual((quadro.FrameOfReferenceUID, estudo.ReferencedSOPInstanceUID, ligada.SeriesInstanceUID),
                                 (um.FrameOfReferenceUID, um.StudyInstanceUID, uid))
                self.assertEqual({(i.ReferencedSOPClassUID, i.ReferencedSOPInstanceUID) for i in ligada.ContourImageSequence},
                                 {(c.SOPClassUID, c.SOPInstanceUID) for c in cab.values()})
                roi, = ds.StructureSetROISequence
                self.assertEqual((roi.ROIName, roi.ReferencedFrameOfReferenceUID), (NOME, um.FrameOfReferenceUID))
                contornos = ds.ROIContourSequence[0].ContourSequence
                self.assertEqual(len(contornos), int(bola.any(axis=(1, 2)).sum()))
                for c in contornos:
                    imagem = cab[c.ContourImageSequence[0].ReferencedSOPInstanceUID]
                    self.assertEqual({round(float(v), 3) for v in c.ContourData[2::3]}, {round(float(imagem.ImagePositionPatient[2]), 3)})
                outra = nucleo.Session(Path(pasta), uid, arquivos)
                outra.import_rs(nome)
                np.testing.assert_array_equal(outra.mask(1), bola)
                self.assertEqual([(r["name"], list(r["color"])) for r in outra.state()["rois"]], [(NOME, [255, 61, 77])])
                self.assertEqual({a.name: a.read_bytes() for a in arquivos}, antes)

    def test_grava_em_serie_anonimizada_e_com_topograma(self):
        with tempfile.TemporaryDirectory() as pasta:
            uid, arquivos = serie(pasta)
            for campo in ("StudyDate", "StudyTime", "StudyID"):
                sem(campo)(arquivos)
            extra, sop = topograma(pasta, arquivos[0])
            s = nucleo.Session(Path(pasta), uid, [extra, *arquivos])
            s.new_roi(NOME, [255, 61, 77])
            s.mask(1)[2:6, 8:20, 8:20] = True
            s.bump(1)
            recibo = s.save()
            ds = pydicom.dcmread(Path(pasta) / recibo["basename"])
            self.assertEqual(valores(Path(pasta) / recibo["basename"], ("StudyDate", "StudyTime", "StudyID", *TIPO_2)), [""] * 6)
            ligadas = ds.ReferencedFrameOfReferenceSequence[0].RTReferencedStudySequence[0].RTReferencedSeriesSequence[0].ContourImageSequence
            self.assertEqual(len(ligadas), len(arquivos))
            self.assertNotIn(sop, {i.ReferencedSOPInstanceUID for i in ligadas})

            novo, = recibo["rs_files"]
            self.assertEqual((novo["name"], s.state()["rs_files"]), (recibo["basename"], [novo]))
            outra = nucleo.Session(Path(pasta), uid, arquivos)
            outra.import_rs(recibo["basename"])
            np.testing.assert_array_equal(outra.mask(1), s.mask(1))

    def test_leva_da_imagem_o_numero_de_acesso_e_o_medico_solicitante(self):
        def preencher(ds, k):
            ds.SpecificCharacterSet = "ISO_IR 100"
            ds.AccessionNumber, ds.ReferringPhysicianName, ds.OperatorsName = "ACESSO123", "Solicitação^João", "Técnico^Sala"


        certo = ["ACESSO123", "Solicitação^João", ""]
        with tempfile.TemporaryDirectory() as pasta:
            pasta = Path(pasta)
            uid, arquivos = serie(pasta)
            mudar(arquivos, preencher)
            s = nucleo.Session(pasta, uid, arquivos)
            s.new_roi(NOME, [255, 61, 77])
            s.mask(1)[2:6, 8:20, 8:20] = True
            s.bump(1)
            primeira = pasta / s.save()["basename"]
            self.assertEqual(valores(primeira, TIPO_2), certo)

            ds = pydicom.dcmread(primeira)
            for campo in TIPO_2:
                delattr(ds, campo)
            ds.save_as(pasta / "RS_antiga.dcm")

            ds.AccessionNumber, ds.ReferringPhysicianName, ds.OperatorsName = "OUTRO", "", "Físico"
            ds.save_as(pasta / "RS_completa.dcm")
            for origem, esperado in (("RS_antiga.dcm", certo), ("RS_completa.dcm", ["OUTRO", "", "Físico"])):
                with self.subTest(origem):
                    outra = nucleo.Session(pasta, uid, arquivos)
                    outra.import_rs(origem)
                    outra.mask(1)[7, 8:20, 8:20] = True
                    outra.dirty.add(1)
                    outra.bump(1)
                    self.assertEqual(valores(pasta / outra.save()["basename"], TIPO_2), esperado)

    def test_arquivo_que_chegou_com_a_serie_aberta_pode_ser_aberto(self):
        with tempfile.TemporaryDirectory() as pasta:
            uid, arquivos = serie(pasta)
            aberta = nucleo.Session(Path(pasta), uid, arquivos)
            outra = nucleo.Session(Path(pasta), uid, arquivos)
            outra.new_roi(NOME, [255, 61, 77])
            outra.mask(1)[2:6, 8:20, 8:20] = True
            outra.bump(1)
            nome = outra.save()["basename"]
            estado = aberta.import_rs(nome)
            self.assertEqual((estado["source_rtstruct"], [r["name"] for r in estado["rois"]]), (nome, [NOME]))


class Acervo(unittest.TestCase):
    """A série gravada aqui entra no índice de onde sai a lista do Acervo Local."""

    def setUp(self):
        acervo_proprio(self)

    def gravar(self, pasta, uid=None, arquivos=None):
        if uid is None:
            uid, arquivos = serie(pasta)

        s = nucleo.Session(Path(radai_dicom.caminho_longo(pasta)), uid, arquivos)
        s.new_roi(NOME, [255, 61, 77])
        s.new_roi("Vazia", [70, 170, 255])
        s.mask(1)[2:6, 8:20, 8:20] = True
        s.bump(1)
        recibo = s.save()
        nucleo.list_in_archive(s, recibo)
        return recibo

    def linhas(self):
        return radai_tabela_acervo.linhas(com_arquivo=True)["series"]

    def test_a_linha_traz_o_que_foi_gravado_e_abre_a_serie(self):
        with tempfile.TemporaryDirectory() as pasta:
            recibo = self.gravar(pasta)
            linha, = self.linhas()
            self.assertEqual([linha[k] for k in ("pid", "date", "modalidade", "estruturas", "arquivo_indexado")],
                             ["SINTETICO", "20000101", "CT", 1, recibo["basename"]])
            self.assertTrue(radai_view.serie_do_acervo(linha["bilhete"])["b"])

    def test_o_que_a_fila_anotou_da_serie_continua(self):
        with tempfile.TemporaryDirectory() as pasta, tempfile.TemporaryDirectory() as copia:
            uid, arquivos = serie(pasta)
            anotar = lambda onde: radai_archive.registrar_serie(uid, onde, "RS_fila.dcm", estruturas=104, secs=312, modalidade="CT", esforco="maximo")
            anotar(pasta)
            self.gravar(pasta, uid, arquivos)
            linha, = self.linhas()
            self.assertEqual((linha["secs"], linha["esforco"], linha["estruturas"]), (312, "maximo", 1))

            anotar(copia)
            self.gravar(pasta, uid, arquivos)
            linha, = self.linhas()
            self.assertEqual((linha["secs"], linha["esforco"]), (0, None))

    def test_so_entra_o_que_vai_continuar_ao_lado_da_serie(self):
        publicar = nucleo.Session._publish_copy

        def protegida(s, origem, destino):
            if destino.parent == s.folder:
                raise PermissionError()
            publicar(s, origem, destino)

        for prefixo in (radai_archive.PREFIXO_DA_EXTRACAO, radai_series_source.PREFIX):
            with tempfile.TemporaryDirectory(prefix=prefixo) as de_zip:
                self.assertTrue(self.gravar(de_zip)["from_zip"])
        with tempfile.TemporaryDirectory() as pasta, tempfile.TemporaryDirectory() as temp, \
                mock.patch.object(nucleo.Session, "_publish_copy", protegida), mock.patch.object(tempfile, "tempdir", temp):
            self.assertTrue(self.gravar(pasta)["fallback"])
        self.assertEqual(self.linhas(), [])

    def test_sem_conseguir_anotar_a_gravacao_continua_valendo(self):
        for falha in (dict(return_value=False), dict(side_effect=RuntimeError)):
            with self.subTest(**falha), tempfile.TemporaryDirectory() as pasta, mock.patch.object(radai_archive, "registrar_serie", **falha), \
                    self.assertLogs("radai_contour_edit", "WARNING"):
                self.assertTrue((Path(pasta) / self.gravar(pasta)["basename"]).is_file())


class Vagas(unittest.TestCase):
    """Duas sessões por vez: a esquecida cede o lugar; a que tem trabalho não gravado, só depois de uma hora parada e na falta de vaga."""

    def test_sessao_parada_cede_a_vaga_e_a_que_tem_trabalho_fica(self):
        import radai_nv_click as nv
        self.addCleanup(fechar_sessoes)
        fechar_sessoes()
        with tempfile.TemporaryDirectory() as pasta:
            uid, _ = serie(pasta)
            abrir = lambda: nucleo.open_session(radai_thumbnail.bilhete(pasta, uid))["session"]
            velha, nova = abrir(), abrir()
            nucleo._SESSIONS[velha].touched -= 60
            terceira = abrir()
            self.assertEqual(set(nucleo._SESSIONS), {nova, terceira})
            nucleo._SESSIONS[nova].new_roi(NOME, [255, 61, 77])
            nucleo._SESSIONS[nova].touched -= 600
            quarta = abrir()
            self.assertEqual(set(nucleo._SESSIONS), {nova, quarta})

            nv._queue_of(quarta, create=True).jobs.append(dict(job="1", state="ready", preview_id=None))
            with self.assertRaises(nucleo.EditError) as erro:
                abrir()
            self.assertEqual((erro.exception.code, set(nucleo._SESSIONS)), ("SESSION_LIMIT", {nova, quarta}))

    def test_desenho_parado_por_horas_continua_ate_faltar_vaga(self):
        self.addCleanup(fechar_sessoes)
        fechar_sessoes()
        with tempfile.TemporaryDirectory() as pasta:
            uid, _ = serie(pasta)
            abrir = lambda drafts=None: nucleo.open_session(radai_thumbnail.bilhete(pasta, uid), drafts=drafts)["session"]

            def desenhar_e_parar(*sessoes):
                for k in sessoes:
                    if not nucleo._SESSIONS[k].rois:
                        nucleo._SESSIONS[k].new_roi(NOME, [255, 61, 77])
                    nucleo._SESSIONS[k].touched -= 2 * nucleo.TTL

            vista, um = abrir(), abrir()
            desenhar_e_parar(um)
            nucleo._SESSIONS[vista].touched -= 2 * nucleo.TTL
            self.assertEqual(nucleo.get_session(um).id, um)
            with self.assertRaises(nucleo.EditError):
                nucleo.get_session(vista)
            desenhar_e_parar(um)
            dois = abrir()
            desenhar_e_parar(dois)

            with self.assertRaises(nucleo.EditError) as erro:
                abrir([um, dois])
            self.assertEqual((erro.exception.code, set(nucleo._SESSIONS)), ("SESSION_LIMIT", {um, dois}))
            desenhar_e_parar(um, dois, dois)
            self.assertEqual({um, abrir()}, set(nucleo._SESSIONS))


@unittest.skipUnless(_chromium(), "Chromium do Playwright ausente")
class Tela(Estudio):
    @classmethod
    def setUpClass(cls):
        import radai_contour_edit_api as api
        import radai_rt_importar
        montar = api.montar
        partes = montar, radai_rt_importar.montar, radai_view.montar, radai_tabela_acervo.montar, radai_varrer.montar
        with mock.patch.object(api, "montar", lambda app: [parte(app) for parte in partes]):
            super().setUpClass()

    def so_abrir(self, pasta, uid, extra="", **tela):
        self.fechar()
        self.p = self.nav.new_page(viewport=dict(dict(width=1366, height=768), **tela))
        self.p.set_default_timeout(15000)
        self.erros = []
        self.p.on("pageerror", lambda e: self.erros.append(str(e)))
        self.p.goto(self.url)
        self.p.evaluate("b=>{window.saidas=[];RadaiContourEditor.open({inlineRoot:document.getElementById('root'),b,%s})}" % extra, radai_thumbnail.bilhete(str(pasta), uid))

    def exame(self, descricao):
        """Uma pasta nova com uma TC sem segmentação."""
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        _, arquivos = serie(pasta.name, FORMA, (3., 2.5, 2.5), pixels=imagem())
        mudar(arquivos, lambda ds, k: setattr(ds, "SeriesDescription", descricao))
        return Path(pasta.name)

    def pagina(self):
        """A página do Click AI Studio como a estação a serve, com a busca de pastas e o acervo."""
        acervo_proprio(self)
        self.fechar()
        self.p = self.nav.new_page(viewport=dict(width=1366, height=768), reduced_motion="reduce")
        self.p.set_default_timeout(15000)
        self.erros, self.avisos = [], []
        self.p.on("pageerror", lambda e: self.erros.append(str(e)))
        self.p.on("dialog", lambda d: (self.avisos.append(d.message), d.accept()))
        self.entrar()

    def entrar(self):
        self.p.goto(self.url + "contourlab/editor")
        self.p.wait_for_selector(".ui-modal-veu.vis")

    def buscar(self, pasta):
        self.p.evaluate("uiGuia('vr_guias','pasta')")
        self.p.locator("#vr_pasta").fill(str(pasta))
        self.p.locator("#vr_pasta").press("Enter")

    def escolher(self, pasta):
        self.buscar(pasta)
        self.p.locator("#vr_lista tbody tr button:enabled").first.click()
        self.pronta()

    def pronta(self):
        self.p.wait_for_function(E + "?.initialReady&&!%s.busy" % E)
        self.s = nucleo._SESSIONS[self.p.evaluate(E + ".session.session")]

    def desenhar(self):
        self.criar()
        self.pintar()
        self.assertGreater(self.mascara().sum(), 0)
        return self.mascara()

    def gravar(self, estado="saved"):
        self.p.get_by_role("button", name=TEXT["pt-BR"]["save"], exact=True).click()
        self.esperar_estado(TEXT["pt-BR"][estado])

    def sair(self):
        self.p.get_by_role("button", name="Fechar a série", exact=True).click()
        self.p.wait_for_function("!RadaiContourEditor.current()")

    def vazio(self):
        return [t for t in self.p.locator(VAZIO).inner_text().splitlines() if t.strip()]

    def foco(self):
        return self.p.evaluate("document.activeElement.textContent.trim()")

    def cartao(self):
        return self.p.locator("#vr_cartao .ui-cartao-rot").inner_text()

    def convite(self):
        return self.p.locator(CONVITE).is_visible()

    def nomes(self):
        return self.p.locator(".rce-roi-row .rce-roi-name").all_inner_texts()

    def criar(self, nome=NOME):
        self.p.locator(CONVITE).get_by_role("button", name="Desenhar nova").click()
        self.p.get_by_label(TEXT["pt-BR"]["name"]).fill(nome)
        self.p.get_by_role("button", name=TEXT["pt-BR"]["create"], exact=True).press("Enter")
        self.livre()
        self.assertEqual(self.p.evaluate("document.activeElement.closest('.rce-pane')?.dataset.plane"), "axial")

    def pintar(self):
        c = self.p.locator('.rce-pane[data-plane="axial"] canvas').bounding_box()
        self.p.mouse.move(c["x"] + c["width"] * .45, c["y"] + c["height"] * .5)
        self.p.mouse.down()
        self.p.mouse.move(c["x"] + c["width"] * .55, c["y"] + c["height"] * .5, steps=6)
        self.p.mouse.up()
        self.livre()

    def cortados(self):
        return self.p.evaluate("[...document.querySelectorAll('.rce-roi-name')].filter(n=>n.scrollWidth>n.clientWidth).map(n=>n.textContent)")

    def test_recarregar_a_pagina_volta_ao_desenho(self):
        self.pagina()
        self.escolher(self.exame("Torax um"))
        desenho, titulo, sessao = self.desenhar(), self.cartao(), self.s.id
        self.p.reload()
        self.pronta()
        self.p.wait_for_timeout(400)
        self.assertEqual(self.p.locator(".ui-modal-veu.vis").count(), 0)
        self.assertEqual((self.s.id, self.nomes(), self.cartao()), (sessao, [NOME], titulo))
        self.assertTrue(self.p.evaluate(E + ".dirty"))
        np.testing.assert_array_equal(self.mascara(), desenho)

    def test_a_imagem_abre_sozinha_com_o_convite(self):
        for largura, altura in ((1366, 768), (1920, 1080)):
            with self.subTest(largura=largura):
                self.abrir(com_rs=False, largura=largura, altura=altura)
                self.assertTrue(self.convite())
                self.assertEqual(self.p.locator(CONVITE + " button").all_inner_texts(), ["Segmentar com Click AI", "Desenhar nova", "Importar RTSTRUCT"])
                self.assertTrue(all(self.p.locator(CONVITE + " button").nth(i).is_enabled() for i in range(3)))
                self.assertEqual(self.p.locator(".rce-tabs [aria-selected=true]").inner_text(), "Editar existentes")

                for sobra in (".rce-filter", ".rce-look", ".rce-rois"):
                    self.assertFalse([i for i in range(self.p.locator(sobra).count()) if self.p.locator(sobra).nth(i).is_visible()], sobra)
                self.assertEqual(self.p.evaluate("[...document.querySelectorAll('.rce-pane canvas')].filter(c=>c.clientHeight>40).length") >= 3, True)
                self.p.locator(".rce-recon-toggle").click()
                self.p.wait_for_function("document.querySelector('.rce-scene-message').textContent.includes('Desenhe uma estrutura')")

    def test_em_janela_estreita_o_convite_tambem_aparece(self):
        self.abrir(com_rs=False, largura=910, altura=512)
        self.assertTrue(self.convite())
        self.assertGreater(self.p.locator('.rce-pane[data-plane="axial"] canvas').bounding_box()["width"], 200)

        self.abrir(largura=910, altura=512)
        self.assertFalse(self.p.locator(".rce-side").is_visible())

    def test_comparar_sem_nenhum_rtstruct_diz_o_que_falta(self):
        with tempfile.TemporaryDirectory() as pasta:
            uid, _ = serie(pasta)
            self.so_abrir(pasta, uid)
            self.p.wait_for_function(E + "?.initialReady&&!%s.busy" % E)
            self.p.evaluate(E + ".startCompare()")
            self.esperar_estado(TEXT["pt-BR"]["compareNone"])
            self.fechar()

    def test_o_convite_cabe_nas_doze_linguas(self):
        for lingua in LANGUAGES:
            with self.subTest(lingua):
                self.abrir(lingua, com_rs=False, largura=1366, altura=768)
                self.assertIn(TEXT[lingua]["inviteTitle"], self.p.locator(CONVITE).inner_text())
                self.assertFalse(self.p.evaluate("s=>{const b=document.querySelector(s),l=b.closest('.rce-side');return l.scrollWidth>l.clientWidth+1||[...b.querySelectorAll('*')].some(n=>n.scrollWidth>n.clientWidth+1)}", CONVITE))
                if lingua not in ("ja", "zh-CN"):
                    self.assertEqual(self.p.locator(CONVITE).evaluate(PARTIDAS), [])

    def test_da_primeira_estrutura_ao_arquivo_gravado(self):
        self.abrir(com_rs=False, largura=1366, altura=768)
        antes = set(self.pasta.glob("RS_*.dcm"))
        self.addCleanup(lambda: [f.unlink() for f in set(self.pasta.glob("RS_*.dcm")) - antes])
        self.criar()
        self.assertEqual((self.nomes(), self.cortados(), self.convite()), ([NOME], [], False))
        self.pintar()
        pintado = self.mascara()
        self.assertGreater(pintado.sum(), 0)

        while self.p.locator('[data-dicom-tool="undo"]').is_enabled():
            self.p.locator('[data-dicom-tool="undo"]').click()
            self.livre()
        self.assertEqual((self.nomes(), self.convite()), ([], True))
        while self.p.locator('[data-dicom-tool="redo"]').is_enabled():
            self.p.locator('[data-dicom-tool="redo"]').click()
            self.livre()
        self.assertEqual((self.nomes(), self.convite()), ([NOME], False))
        np.testing.assert_array_equal(self.mascara(), pintado)
        self.p.get_by_role("button", name=TEXT["pt-BR"]["save"], exact=True).click()
        self.esperar_estado(TEXT["pt-BR"]["saved"])
        novo, = set(self.pasta.glob("RS_*.dcm")) - antes

        self.assertIn(novo.name, self.p.locator(".rce-side select").first.locator("option").all_inner_texts())
        self.assertEqual((self.nomes(), self.p.evaluate(E + ".dirty")), ([NOME], False))
        lida = nucleo.Session(self.pasta, self.uid, sorted(self.pasta.glob("CT_*.dcm")))
        lida.import_rs(novo.name)
        np.testing.assert_array_equal(lida.mask(1), pintado)

    def test_a_varinha_tambem_cria_a_primeira_estrutura(self):
        import nibabel as nib
        import radai_nv_click as nv
        figado = dict(id=5, key="liver", roi="Liver_ai", label="Liver_ai", name="Fígado", color=[180, 90, 60], group="anatomy")

        def responder(motor, pedido):

            forma = nib.load(str(motor.folder / "crop.nii.gz")).shape[::-1]
            x, y, z = pedido["points"][0]
            zz, yy, xx = np.ogrid[tuple(slice(n) for n in forma)]
            return (((zz - z) ** 2 + (yy - y) ** 2 + (xx - x) ** 2 <= 100) * 5).astype(np.uint8), "cpu"

        with mock.patch.object(nv, "catalog", lambda *_: dict(labels=[figado])), mock.patch.object(nv.Worker, "run", responder):
            self.abrir(com_rs=False, largura=1366, altura=768)
            self.p.locator(CONVITE).get_by_role("button", name=TEXT["pt-BR"]["nvTitle"]).click()
            self.p.locator('.ck-item button[data-id="5"]').first.click()
            self.p.mouse.click(*self.meio("axial"))
            aceitar = self.p.locator('.rce-ck [data-f="apply"]')
            aceitar.click(timeout=20000)
            self.p.wait_for_selector('.rce-roi-row[data-name="liver_ai"]')
            self.livre()
        self.assertEqual((self.nomes(), self.convite()), (["Liver_ai"], False))
        self.assertTrue(self.mascara().any())

    def test_o_convite_importa_um_rtstruct_e_o_abre_para_editar(self):
        with tempfile.TemporaryDirectory() as fora:
            origem = Path(fora) / "de_outro_sistema.dcm"
            shutil.copyfile(self.pasta / self.rs, origem)
            self.abrir(com_rs=False)
            self.addCleanup(lambda: [f.unlink() for f in self.pasta.glob("RS_IMPORT_*.dcm")])
            with self.p.expect_file_chooser() as escolha:
                self.p.locator(CONVITE).get_by_role("button", name="Importar RTSTRUCT").click()
            escolha.value.set_files(str(origem))
            self.p.wait_for_selector('.rce-roi-row[data-name="heart_ai"]')
            self.livre()
        self.assertEqual((self.nomes(), self.convite()), (["Heart_ai", "Lung_L_ai", "Clip_ai"], False))
        fonte = self.p.evaluate("document.querySelector('.rce-side select').selectedOptions[0].textContent")
        self.assertTrue(fonte.startswith("RS_IMPORT_"), fonte)
        self.assertFalse(self.p.evaluate(E + ".dirty"))

        with self.p.expect_file_chooser():
            self.p.locator(".rce-side select").first.select_option(label="Importar RTSTRUCT")
        self.assertEqual(self.p.evaluate("document.querySelector('.rce-side select').selectedOptions[0].textContent"), fonte)

    def test_sem_a_ia_na_estacao_o_convite_diz_por_que(self):
        with mock.patch("radai_nv_click.catalog", lambda *_: dict(error_code="NV_TERMS")):
            self.so_abrir(self.pasta, self.uid)
            self.p.wait_for_function("document.querySelector('.rce-invite small')?.textContent")
        botoes = self.p.locator(CONVITE + " button")
        self.assertEqual([botoes.nth(i).is_enabled() for i in range(3)], [False, True, True])
        self.assertEqual(self.p.locator(CONVITE + " small").inner_text(), TEXT["pt-BR"]["NV_TERMS"])

    def test_a_serie_que_nao_abre_mostra_so_o_motivo_e_a_saida(self):
        with tempfile.TemporaryDirectory() as pasta:
            uid, arquivos = serie(pasta)
            arquivos[4].unlink()
            for escolher, saida, fechar in ((True, "Escolha a série", "Fechar a série"), (False, TEXT["pt-BR"]["close"], TEXT["pt-BR"]["close"])):
                with self.subTest(saida):
                    self.so_abrir(pasta, uid, "onClose:()=>saidas.push('fechou')," + "chooseSeries:()=>saidas.push('escolher')" * escolher)
                    self.p.wait_for_selector(RECUSA)
                    self.assertEqual(self.p.locator(RECUSA + " [role=alert]").inner_text(), ERRORS["UNEVEN_SLICES"]["pt-BR"])
                    self.assertFalse(self.p.locator(".rce-side").is_visible())
                    self.assertEqual(self.p.locator(".rce-head button:visible").all_inner_texts(), [fechar])

                    self.assertFalse(self.p.locator(".rce-pane canvas").first.is_visible())
                    self.assertTrue(self.p.evaluate("s=>{const a=document.querySelector(s).getBoundingClientRect(),b=document.querySelector('.rce-main').getBoundingClientRect();"
                                                    "return a.top<=b.top+1&&a.bottom>=b.bottom-1&&a.left<=b.left+1&&a.right>=b.right-1}", RECUSA))
                    self.assertTrue(self.p.evaluate("[...document.querySelector('.rce-main').children].every(n=>n.inert||n.matches('.rce-load'))"))
                    self.assertEqual(self.p.evaluate("document.activeElement.textContent"), saida)
                    self.p.keyboard.press("Enter")
                    self.p.wait_for_function("!RadaiContourEditor.current()")
                    self.assertEqual(self.p.evaluate("saidas"), ["fechou", "escolher"] if escolher else ["fechou"])

    def test_o_popup_so_mostra_o_aviso_de_pasta_vazia_quando_ela_esta_vazia(self):
        self.fechar()
        self.p, self.erros = self.nav.new_page(), []
        self.p.set_content("<style>%s</style>%s" % (radai_view.CSS, radai_view.PASTA_HTML))
        aviso = self.p.locator("#vr_vazio")
        self.assertFalse(aviso.is_visible())
        aviso.evaluate("n=>{n.className='vr-vazio'}")
        self.assertTrue(aviso.is_visible())

    def test_fechar_a_serie_guarda_o_rascunho_e_mostra_como_voltar_a_ele(self):
        pasta = self.exame("Torax")
        self.pagina()
        self.escolher(pasta)
        pintado, sessao = self.desenhar(), self.s.id
        self.sair()
        self.assertEqual(self.vazio(), ["Rascunho guardado nesta sessão", "01/01/2000 · SINTETICO · Torax", "Continuar o desenho", "Escolher outra série"])
        self.assertEqual((self.foco(), self.cartao()), ("Continuar o desenho", "nenhuma série aberta"))
        self.assertEqual(self.p.evaluate("document.activeElement.getAttribute('aria-describedby').split(' ').map(i=>document.getElementById(i).textContent)"),
                         self.vazio()[:2])
        self.p.keyboard.press("Enter")
        self.pronta()
        self.assertEqual((self.s.id, self.nomes(), self.p.evaluate(E + ".dirty")), (sessao, [NOME], True))
        np.testing.assert_array_equal(self.mascara(), pintado)
        self.assertEqual(self.cartao(), "01/01/2000 · SINTETICO · Torax")
        self.assertEqual(self.p.evaluate("document.activeElement.closest('.rce-pane')?.dataset.plane"), "axial")

        self.gravar()
        self.sair()
        self.assertEqual((self.vazio(), self.foco(), self.cartao()), (["Escolha a série"], "Escolha a série", "nenhuma série aberta"))
        self.assertEqual((self.avisos, nucleo._SESSIONS), ([], {}))

    def test_dois_rascunhos_ficam_a_mao_mesmo_parados_por_horas(self):
        casos, pintados = [self.exame("Torax"), self.exame("Pelve")], []
        self.pagina()

        def outra():
            self.p.get_by_role("button", name="Escolher outra série").click()
            self.p.wait_for_selector(".ui-modal-veu.vis")

        for k, pasta in enumerate(casos):
            if k:
                outra()
            self.escolher(pasta)
            pintados.append(self.desenhar())
            self.s.touched -= 2 * nucleo.TTL
            self.sair()
        torax, pelve = rotulos = ["01/01/2000 · SINTETICO · Torax", "01/01/2000 · SINTETICO · Pelve"]
        guardados = lambda: [t for t in self.vazio() if "·" in t]
        self.assertEqual((self.vazio()[0], guardados()), ("Rascunhos guardados nesta sessão", rotulos))

        outra()
        self.buscar(self.exame("Cranio"))
        self.p.locator("#vr_lista tbody tr button:enabled").first.click()
        self.p.wait_for_selector(RECUSA)
        self.assertIn(ERRORS["SESSION_LIMIT"]["pt-BR"], self.p.locator(RECUSA).inner_text())
        self.sair()
        self.assertEqual(guardados(), rotulos)
        self.p.get_by_role("button", name="Continuar o desenho").first.click()
        self.pronta()
        self.assertEqual(self.cartao(), torax)
        np.testing.assert_array_equal(self.mascara(), pintados[0])

        self.s.touched -= 2 * nucleo.TTL
        self.gravar()
        self.sair()

        self.assertEqual(guardados(), [pelve])
        outra()
        self.p.keyboard.press("Escape")
        self.assertEqual(self.foco(), "Escolher outra série")
        outra()
        self.escolher(casos[1])
        np.testing.assert_array_equal(self.mascara(), pintados[1])
        self.assertEqual((len(nucleo._SESSIONS), self.p.evaluate(E + ".dirty"), self.avisos), (1, True, []))

    def test_aberto_de_um_visor_o_editor_continua_voltando_ao_visor(self):

        for janela in (False, True):
            with self.subTest(janela=janela):
                self.fechar()
                self.abrir(janela=janela)
                self.assertEqual(self.p.locator(".rce-head button:visible").all_inner_texts()[-1], TEXT["pt-BR"]["close"])

    def test_a_serie_gravada_volta_a_abrir_pelo_acervo_local(self):
        pasta = self.exame("Torax")
        self.pagina()
        self.p.get_by_text("Nenhuma série foi contornada nesta máquina ainda.").wait_for()
        self.escolher(pasta)
        pintado = self.desenhar()
        self.gravar()
        self.sair()
        self.entrar()
        linha = self.p.locator("#vr_acervo tbody tr")
        linha.first.wait_for()
        self.assertEqual(linha.count(), 1)
        self.assertIn("SINTETICO", linha.inner_text())
        linha.get_by_role("button", name="Abrir").click()
        self.pronta()
        self.assertEqual(self.nomes(), [NOME])
        np.testing.assert_array_equal(self.mascara(), pintado)

    def test_serie_vinda_de_um_zip_pede_para_baixar_a_copia(self):
        pasta = self.exame("Torax")
        with tempfile.TemporaryDirectory() as temporaria, mock.patch.object(tempfile, "tempdir", temporaria):
            exame = shutil.make_archive(os.path.join(temporaria, "exame"), "zip", pasta)
            self.pagina()
            self.escolher(exame)
            self.desenhar()
            self.gravar("zipSaved")
            self.assertTrue(self.p.get_by_role("link", name=TEXT["pt-BR"]["download"], exact=True).is_visible())
            copia, = self.s.saved.values()
            self.assertTrue(copia.is_file())
            self.assertEqual(radai_tabela_acervo.linhas()["series"], [])

            self.fechar()
            radai_series_source.close()
            radai_archive.limpar_temporaria(temporaria, idade_h=-1, teto_s=60)
            self.assertFalse(copia.exists())

    def test_a_ultima_pasta_com_series_volta_preenchida(self):
        pasta, da_fila = self.exame("Torax"), self.exame("Pelve")
        lista = "#vr_lista tbody tr"
        self.pagina()
        self.assertEqual(self.p.input_value("#vr_pasta"), "")
        self.buscar(pasta)
        self.p.wait_for_selector(lista)

        self.buscar(pasta / "nao_existe")
        self.p.wait_for_function("document.querySelector('#vr_vazio').offsetHeight||document.querySelector('#vr_est .ui-vl-aviso')")
        self.entrar()
        self.assertEqual((self.p.input_value("#vr_pasta"), self.p.locator(lista).count()), (str(pasta), 0))
        self.p.get_by_role("button", name="Abrir TC ou RM sem segmentação").click()
        self.p.wait_for_selector(lista)

        self.p.evaluate("p=>sessionStorage.setItem('radai_ver_pasta',p)", str(da_fila))
        self.p.goto(self.url + "contourlab/editor")
        self.p.wait_for_selector(lista)
        self.assertEqual(self.p.input_value("#vr_pasta"), str(da_fila))
        self.entrar()
        self.assertEqual(self.p.input_value("#vr_pasta"), str(pasta))

    def test_pedir_uma_serie_sem_segmentacao_leva_o_foco_para_a_pasta(self):
        self.pagina()
        for pasta in ("", str(self.pasta)):
            with self.subTest(preenchida=bool(pasta)):
                self.p.evaluate("v=>{uiGuia('vr_guias','acervo');document.getElementById('vr_pasta').value=v}", pasta)
                self.p.get_by_role("button", name="Abrir TC ou RM sem segmentação").press("Enter")
                self.assertEqual(self.p.evaluate("document.activeElement.id"), "vr_pasta")

    def test_linhas_juntas_com_o_nome_inteiro_e_alvos_de_clique_bons(self):
        for largura, altura in ((1366, 768), (1920, 1080)):
            with self.subTest(largura=largura):
                self.abrir(largura=largura, altura=altura)
                self.p.evaluate("n=>{const E=%s;E.session.rois[0].name=n}" % E, NOME)
                self.p.evaluate("()=>{const E=%s;E.sized=false;document.querySelector('.rce-roi-row [data-roi]').click()}" % E)
                self.assertEqual((self.nomes()[0], self.cortados()), (NOME, []))
                linhas = self.p.evaluate("[...document.querySelectorAll('.rce-roi-row')].map(l=>{const r=l.getBoundingClientRect();return [r.top,r.height]})")
                self.assertLessEqual(max(h for _, h in linhas), 28)
                for (a, _), (b, _) in zip(linhas, linhas[1:]):
                    self.assertTrue(26 <= b - a <= 28, b - a)
                for alvo in ("input.rce-swatch", ".rce-focus", ".rce-eye", ".rce-dots"):
                    for caixa in self.p.locator(".rce-roi-row " + alvo).evaluate_all("l=>l.map(n=>{const r=n.getBoundingClientRect();return [r.width,r.height]})"):
                        self.assertGreaterEqual(min(caixa), 24, alvo)

                self.assertFalse(self.p.evaluate("[...document.querySelectorAll('.rce-roi-row')].some(l=>[...l.children].some(n=>n.getClientRects().length&&n.getBoundingClientRect().right>l.getBoundingClientRect().right+1))"))
                self.assertGreaterEqual(self.p.locator(".rce-roi-row .rce-alpha").first.bounding_box()["width"], 30)
                self.p.mouse.click(*self.meio("axial"), button="right")
                self.p.wait_for_selector(".rce-radial[data-open=true]")
                self.p.locator(".rce-radial button[aria-label='Contornos']").click()
                self.p.wait_for_selector(".rce-pick-menu[data-open=true]")
                self.p.wait_for_timeout(450)
                itens = self.p.evaluate("[...document.querySelectorAll('.rce-pick-item')].map(l=>{const r=l.getBoundingClientRect();return [r.top,r.height]})")
                for (a, h), (b, _) in zip(itens, itens[1:]):
                    self.assertTrue(24 <= h <= 28 and b - a <= 28, (h, b - a))


if __name__ == "__main__":
    unittest.main()
