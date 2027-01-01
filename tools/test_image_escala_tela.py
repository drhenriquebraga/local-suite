# -*- coding: utf-8 -*-
"""A escala da imagem achada pela TC: rotas, fusão, recibo e a tela no navegador.

O motor é um dublê que cumpre o contrato; aqui se mede o que cerca o motor.
"""
import io
import json
import os
import socket
import sys
import tempfile
import threading
import time
import types
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _cleanup
_cleanup.adotar_prefixo("radai_esc_tela_")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "app"))
BASE = tempfile.mkdtemp(prefix="radai_esc_tela_")
for nome in ("RADAI_CALIB_DIR", "RADAI_REGISTRO_DIR", "RADAI_TMP", "LOCALAPPDATA_TESTE"):
    os.environ[nome] = os.path.join(BASE, nome.lower())
    os.makedirs(os.environ[nome])

import numpy as np
import radai_image as RI
import radai_image_screen as T

FALHAS, OK = [], []
ESCALA, ENTRE = 2.0833, 6.6


def checar(nome, cond, detalhe=""):
    (OK if cond else FALHAS).append(nome)
    print(("    OK     " if cond else "    FALHA  ") + nome
          + ("" if cond else "  " + str(detalhe)[:400]))


def secao(t):
    print("\n  -- " + t)


def corpo(x, y, z):
    """Fantoma de abdome em mm do paciente: (HU, brilho na RM)."""
    hu = np.full(np.broadcast(x, y, z).shape, -1000., np.float32)
    rm = np.zeros_like(hu)

    def por(cond, h, m):
        hu[cond], rm[cond] = h, m
    elipse = lambda cx, cy, cz, a, b, c: (((x - cx) / a) ** 2 + ((y - cy) / b) ** 2
                                          + ((z - cz) / c) ** 2) < 1
    forma = 1 - .0009 * abs(z)
    por(((x / (165 * forma)) ** 2 + (y / (112 * forma)) ** 2 < 1) & (abs(z) < 130), -90, 215)
    por(((x / (145 * forma)) ** 2 + ((y - 4) / (90 * forma)) ** 2 < 1) & (abs(z) < 130), 35, 80)
    por(elipse(-70, -18, 45, 66, 58, 62), 70, 120)
    por(elipse(92, 12, 50, 32, 40, 40), 55, 165)
    por(elipse(-62, 48, -10, 24, 24, 48), 40, 190)
    por(elipse(64, 46, 2, 24, 24, 48), 40, 190)
    por(((x + 14) ** 2 + (y - 20) ** 2 < 11 ** 2) & (abs(z) < 130), 45, 20)
    por(((x - 14) ** 2 + (y - 22) ** 2 < 10 ** 2) & (abs(z) < 130), 45, 15)
    por((x ** 2 / 24 ** 2 + (y - 52) ** 2 / 20 ** 2 < 1) & (abs(z) < 130)
        & (np.mod(z + 200, 32) > 6), 420, 55)
    por(x ** 2 + (y - 82) ** 2 < 9 ** 2, 20, 230)
    return hu, rm


def escrever_tc(pasta, n=70, lado=128, mm=3.2, passo=3.5, troca=None):
    import pydicom
    from pydicom.dataset import FileDataset, FileMetaDataset
    from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid
    os.makedirs(pasta, exist_ok=True)
    serie, estudo, quadro = generate_uid(), generate_uid(), generate_uid()
    eixo = (np.arange(lado) - (lado - 1) / 2.) * mm
    y, x = np.meshgrid(eixo, eixo, indexing="ij")
    for k in range(n):
        z = (k - (n - 1) / 2.) * passo
        meta = FileMetaDataset()
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        meta.MediaStorageSOPClassUID = CTImageStorage
        meta.MediaStorageSOPInstanceUID = generate_uid()
        ds = FileDataset(None, {}, file_meta=meta, preamble=b"\0" * 128)
        ds.SOPClassUID, ds.SOPInstanceUID = CTImageStorage, meta.MediaStorageSOPInstanceUID
        ds.SeriesInstanceUID, ds.StudyInstanceUID, ds.FrameOfReferenceUID = serie, estudo, quadro
        ds.Modality, ds.SeriesDescription, ds.SeriesNumber = "CT", "TC SIMULACAO", 3
        ds.PatientName, ds.PatientID, ds.InstanceNumber = "ISCA^FULANO", "ISCA-77", k + 1
        ds.ImagePositionPatient = [float(eixo[0]), float(eixo[0]), float(z)]
        ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
        ds.PixelSpacing, ds.SliceThickness = [mm, mm], passo
        ds.Rows = ds.Columns = lado
        ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
        ds.BitsAllocated = ds.BitsStored = 16
        ds.HighBit, ds.PixelRepresentation = 15, 1
        ds.RescaleSlope, ds.RescaleIntercept = 1, -1024
        ds.PixelData = (corpo(x, y, z)[0] + 1024).astype(np.int16).tobytes()
        if troca:
            troca(ds, k)
        ds.save_as(os.path.join(pasta, "CT%04d.dcm" % k), enforce_file_format=True)
    return pasta


def escrever_pilha(pasta, n=24, lado=192):
    from PIL import Image
    os.makedirs(pasta, exist_ok=True)
    eixo = (np.arange(lado) - (lado - 1) / 2.) * ESCALA
    y, x = np.meshgrid(eixo, eixo, indexing="ij")
    for k in range(n):
        rm = corpo(x, y, (k - (n - 1) / 2.) * ENTRE)[1]
        Image.fromarray(rm.astype(np.uint8)).save(os.path.join(pasta, "img_%04d.png" % (k + 1)))
    return pasta


class Cancelado(Exception):
    pass


MOTOR = types.ModuleType("radai_image_escala")
MOTOR.Cancelado = Cancelado
MOTOR.caso, MOTOR.passos, MOTOR.pedidos = "bom", 3, []


def detectar(cortes, tc, *, plano, escala_mm, espacamento_mm, progresso=None, cancelar=None):
    MOTOR.pedidos.append(dict(forma=cortes.shape, tipo=str(cortes.dtype), tc=tc.GetSize(),
                              plano=plano, escala_mm=escala_mm, espacamento_mm=espacamento_mm))
    for i in range(MOTOR.passos):
        if cancelar and cancelar():
            raise Cancelado()
        if progresso:
            progresso((i + 1.) / (MOTOR.passos + 1), u"Testando o ajuste padrão")
        time.sleep(.12)
    if MOTOR.caso == "quebra":
        raise ValueError("C:/segredo/ISCA^FULANO")
    n, alt, larg = cortes.shape
    m = np.eye(4)
    m[:3, :3] = np.diag([escala_mm * 0 + ESCALA, ESCALA, ENTRE])
    m[:3, 3] = [-(larg - 1) / 2. * ESCALA, -(alt - 1) / 2. * ESCALA, -(n - 1) / 2. * ENTRE]
    achado = {"escala_mm": ESCALA, "espacamento_mm": ENTRE, "ordem": 1, "nota": .71,
              "incerteza": {"escala_pct": 1.2, "espacamento_pct": 4.0}}
    r = {"confiavel": True, "motivo": "ok", "padrao": {"nota": np.float64(.22), "encaixa": np.bool_(False)},
         "achado": achado, "matriz": m.tolist(), "segundos": 1.5,
         "metodos": {"anatomia": {"nota": .7}, "gradiente": {"nota": .72}}}
    if MOTOR.caso == "duvida":
        r.update(confiavel=False, motivo="tronco")
        achado["espacamento_mm"] = 5.2
        m[2, 2], m[2, 3] = 5.2, -(n - 1) / 2. * 5.2
        r["matriz"] = m.tolist()
    if MOTOR.caso == "fraca":
        r.update(confiavel=False, motivo="nota_baixa")
        achado["fraco"] = True
    if MOTOR.caso == "nada":
        r.update(confiavel=False, motivo="pouca_anatomia", achado=None, matriz=None)
    return r


def fundir(cortes, tc, matriz, *, plano, indice, eixo, lado_px):
    from scipy.ndimage import map_coordinates
    import SimpleITK as sitk
    m = np.array(matriz, float)
    n, alt, larg = cortes.shape
    centro = np.array([(larg - 1) / 2., (alt - 1) / 2., (n - 1) / 2.])
    centro[2 - eixo] = indice
    nomes = RI.PLANOS_DO_MPR[plano]
    tela = RI.EIXOS_NA_TELA[(plano, nomes["linha"], nomes["coluna"])[eixo]]
    meio = m[:3, :3] @ centro + m[:3, 3]
    lado = max(np.linalg.norm(m[:3, i]) * v for i, v in enumerate((larg, alt, n)))
    u = (np.arange(lado_px) + .5) / lado_px * lado - lado / 2.
    p = (meio + u[:, None, None] * np.array(tela["baixo"], float)
         + u[None, :, None] * np.array(tela["direita"], float))
    i = np.linalg.inv(m[:3, :3]) @ (p.reshape(-1, 3) - m[:3, 3]).T
    a = map_coordinates(cortes.astype(np.float32), i[::-1], order=1, cval=0)
    d = np.array(tc.GetDirection()).reshape(3, 3) * np.array(tc.GetSpacing())
    i = np.linalg.inv(d) @ (p.reshape(-1, 3) - np.array(tc.GetOrigin())).T
    b = map_coordinates(sitk.GetArrayViewFromImage(tc).astype(np.float32), i[::-1], order=1,
                        cval=-1000)
    b = np.clip((b + 160) / 400 * 255, 0, 255)
    return (a.reshape(lado_px, lado_px).astype(np.uint8),
            b.reshape(lado_px, lado_px).astype(np.uint8))


MOTOR.detectar, MOTOR.fundir = detectar, fundir
sys.modules["radai_image_escala"] = MOTOR


def ler_tc_da_pasta(pasta):
    import radai_dicom
    import radai_thumbnail
    r = radai_dicom.varrer(pasta)
    b = radai_thumbnail.registrar_series(pasta, r["series"])
    return r["series"][0], b[r["series"][0]["uid"]]


def recusa(funcao, *a):
    try:
        funcao(*a)
    except RI.Recusa as e:
        return str(e)
    return ""


def teste_a_tc_entra_como_e(pasta_tc):
    secao("a TC: só com orientação, espaçamento e HU válidos")
    s, b = ler_tc_da_pasta(pasta_tc)
    img = T.ler_tc(b)
    checar("lê em HU, com o espaçamento e a origem do cabeçalho",
           img.GetSize() == (128, 128, 70) and np.allclose(img.GetSpacing(), (3.2, 3.2, 3.5))
           and abs(img.GetOrigin()[2] + 34.5 * 3.5) < 1e-6
           and img[2, 2, 35] == -1000 and img[43, 58, 47] == 70,
           (img.GetSize(), img.GetSpacing(), img.GetOrigin(), img[43, 58, 47]))
    casos = (("RM não entra", T.NAO_E_TC, lambda ds, k: setattr(ds, "Modality", "MR")),
             ("sem escala Hounsfield não entra", T.TC_SEM_GEOMETRIA,
              lambda ds, k: ds.__delitem__("RescaleSlope")),
             ("sem orientação não entra", T.TC_SEM_GEOMETRIA,
              lambda ds, k: ds.__delitem__("ImageOrientationPatient")),
             ("inclinada não entra", T.TC_SEM_GEOMETRIA,
              lambda ds, k: setattr(ds, "ImagePositionPatient", [0, k * 1.2, k * 3.5])),
             ("com corte faltando não entra", T.TC_DESIGUAL,
              lambda ds, k: setattr(ds, "ImagePositionPatient", [0, 0, (k + (k > 6)) * 3.5])))
    for nome, frase, troca in casos:
        s, b = ler_tc_da_pasta(escrever_tc(tempfile.mkdtemp(prefix="radai_esc_tela_"), n=12,
                                           lado=16, troca=troca))
        disse = recusa(T.ler_tc, b)
        checar(nome, disse == frase, disse)
    checar("bilhete morto pede a escolha de novo", recusa(T.ler_tc, "x") == T.TC_SUMIU)


def teste_a_conta(serie):
    secao("a pilha reduzida e a matriz ajustada")
    pilha, passo = T.pilha_da_escala(serie, lado=64)
    checar("reduz por média de blocos, sem mudar o número de cortes",
           pilha.shape == (24, 64, 64) and passo == 3 and pilha.dtype == np.uint8,
           (pilha.shape, passo))
    m = np.eye(4)
    m[:3, :3] = np.diag([2., 2., 5.])
    m[:3, 3] = [10, 20, 30]
    centro = np.array([31.5, 31.5, 11.5, 1])
    nova = T.matriz_ajustada(m, (24, 64, 64), 3., 4., False)
    checar("mudar escala e distância mantém o centro da pilha no lugar",
           np.allclose(nova @ centro, m @ centro) and np.allclose(np.diag(nova)[:3], (3, 3, 4)))
    vira = T.matriz_ajustada(m, (24, 64, 64), 2., 5., True)
    checar("inverter a ordem troca o primeiro corte pelo último",
           np.allclose(vira @ [0, 0, 0, 1], m @ [0, 0, 23, 1]))


class Rotas(object):
    def __init__(self, porta):
        self.url = "http://127.0.0.1:%d" % porta

    def get(self, rota, cru=False):
        try:
            r = urllib.request.urlopen(self.url + rota, timeout=60)
        except urllib.error.HTTPError as e:
            return (e.code, b"") if cru else {"status": e.code}
        d = r.read()
        return (r.status, d) if cru else json.loads(d)

    def post(self, rota, corpo):
        p = urllib.request.Request(self.url + rota, json.dumps(corpo).encode(),
                                   {"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(p, timeout=120).read())

    def esperar(self, j, prazo=40):
        fim = time.time() + prazo
        while time.time() < fim:
            d = self.get("/api/imagem/escala/estado?j=" + j)
            if d.get("fim") or d.get("sumiu"):
                return d
            time.sleep(.05)
        return {"tarde": True}


def subir():
    import uvicorn
    from fastapi import FastAPI
    import radai_bridge
    import radai_languages
    import radai_varrer
    api = FastAPI()
    radai_languages.montar(api)
    radai_bridge.montar(api)
    radai_varrer.montar(api)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(32)
    servidor = uvicorn.Server(uvicorn.Config(api, log_level="error", access_log=False,
                                             lifespan="off", ws="none"))
    threading.Thread(target=servidor.run, kwargs={"sockets": [sock]}, daemon=True).start()
    while not servidor.started:
        time.sleep(.05)
    return servidor, sock.getsockname()[1]


def teste_as_rotas(rotas, estudo):
    import pydicom
    import radai_atualizar
    import radai_queue_state as fila
    secao("as rotas: um trabalho por vez, a vez da fila, o cancelamento e o recibo")
    r = rotas.post("/api/bridge/varrer", {"pasta": estudo})
    img = r["imagens"][0]
    tc = [s for s in r["series"] if s["modalidade"] == "CT"][0]
    pedido = {"b": img["bilhete"], "tc": tc["bilhete"], "modalidade": "MR",
              "orientacao": "axial", "descricao": img["descricao"]}
    checar("sem TC, a rota pede a TC",
           rotas.post("/api/imagem/escala/iniciar", dict(pedido, tc="")).get("erro") == T.ESCOLHA_A_TC)
    checar("sem orientação, a rota pede a orientação",
           rotas.post("/api/imagem/escala/iniciar",
                      dict(pedido, orientacao="")).get("erro") == T.SEM_ORIENTACAO)
    d = rotas.esperar(rotas.post("/api/imagem/escala/iniciar", dict(pedido, tc="nada"))["j"])
    checar("TC que sumiu vira frase, e não trabalho pendurado", d.get("erro") == T.TC_SUMIU, d)

    fila.esperar_a_vez("lote")
    MOTOR.pedidos.clear()
    j = rotas.post("/api/imagem/escala/iniciar", pedido)["j"]
    espera, fim = False, time.time() + 20
    while not espera and time.time() < fim:
        espera = rotas.get("/api/imagem/escala/estado?j=" + j).get("espera")
        time.sleep(.05)
    checar("com a fila ocupada, a detecção espera a vez", espera and not MOTOR.pedidos)
    checar("  e um segundo pedido é recusado",
           rotas.post("/api/imagem/escala/iniciar", pedido) == {
               "erro": T.DETECCAO_EM_OUTRA, "ocupada": img["bilhete"]})
    fila.soltar_a_vez("lote")
    d = rotas.esperar(j)
    r = d.get("resultado") or {}
    checar("liberada a vez, o resultado chega na escala do pixel do arquivo",
           r.get("confiavel") is True and r["achado"]["escala_mm"] == ESCALA
           and r["achado"]["espacamento_mm"] == ENTRE and r["achado"]["campo_mm"] == [400, 400]
           and [p["n"] for p in r["planos"]] == [24, 192, 192]
           and [p["nome"] for p in r["planos"]] == ["axial", "coronal", "sagital"], d)
    checar("  e a vez volta para a fila", fila.quem_tem_a_vez()["dono"] is None)
    p = MOTOR.pedidos[-1]
    checar("o motor recebe a pilha, a TC em HU e o ajuste padrão",
           p["forma"] == (24, 192, 192) and p["tc"] == (128, 128, 70)
           and p["escala_mm"] == 1.25 and p["espacamento_mm"] == 5.0
           and p["plano"] == "axial", p)

    url = "/api/imagem/escala/fusao?j=%s&eixo=%d&k=%d&esc=%s&entre=%s&inv=%d"
    codigo, png = rotas.get(url % (j, 0, 12, ESCALA, ENTRE, 0), cru=True)
    from PIL import Image
    par = np.asarray(Image.open(io.BytesIO(png)))
    metade = par.shape[0] // 2
    corpo_tc, corpo_rm = par[:metade] > 20, par[metade:] > 20
    igual = (corpo_tc & corpo_rm).sum() * 2. / (corpo_tc.sum() + corpo_rm.sum())
    checar("a fusão traz a TC em cima e a imagem embaixo, no mesmo quadro",
           codigo == 200 and par.shape == (768, 384) and igual > .97, (codigo, par.shape, igual))
    codigo, png = rotas.get(url % (j, 0, 12, 1.25, 5, 0), cru=True)
    par = np.asarray(Image.open(io.BytesIO(png)))
    menor = (par[metade:] > 20).sum() / float((par[:metade] > 20).sum())
    checar("  e com a escala trocada à mão a imagem muda de tamanho sobre a TC",
           menor < .6 or menor > 1.4, menor)
    checar("  valor absurdo é recusado",
           rotas.get(url % (j, 0, 1, 0, 5, 0), cru=True)[0] == 422)

    def converter(**geo):
        g = {"espacamento_mm": [ESCALA, ESCALA], "espessura_mm": 5, "entre_cortes_mm": ENTRE,
             "orientacao": "axial", "posicao_paciente": "HFS", "deteccao": j, "vista_na_tc": True}
        g.update(geo)
        c = rotas.post("/api/bridge/etapa/converter", {"pasta": estudo, "series": [
            {"b": img["bilhete"], "imagem": {"geometria": g, "modalidade": "MR", "como": "sc",
                                             "descricao": "RM"}}]})
        destino = tempfile.mkdtemp(prefix="radai_esc_tela_")
        e = rotas.post("/api/bridge/etapa/entregar",
                       {"conversao": c["conversao"], "destinos": [destino]})
        pasta = os.path.join(destino, e["nome"], "IMAGEM")
        ds = pydicom.dcmread(os.path.join(pasta, "IM00001.dcm"))
        with open(os.path.join(pasta, "_RadAI", RI.NOME_RECIBO), encoding="utf-8") as f:
            texto = f.read()
        return ds, json.loads(texto)[-1], texto

    fontes = (("confirmada sem mexer", {}, "tc"),
              ("ajustada olhando a fusão", {"entre_cortes_mm": 6.2}, "tc_ajustada"),
              ("ordem trocada olhando a fusão", {"ordem_invertida": True}, "tc_ajustada"),
              ("mexida sem a fusão à vista", {"entre_cortes_mm": 6.2, "vista_na_tc": False}, "operador"),
              ("às cegas", {"deteccao": ""}, "operador"),
              ("com detecção inventada", {"deteccao": "abc"}, "operador"))
    quadros = set()
    for nome, geo, fonte in fontes:
        ds, recibo, texto = converter(**geo)
        quadros.add(str(ds.FrameOfReferenceUID))
        checar("%s: o DICOM e o recibo dizem a fonte certa" % nome,
               RI.FONTES_DA_GEOMETRIA[fonte][1] in ds.DerivationDescription
               and recibo["geometria_informada"]["fonte"] == RI.FONTES_DA_GEOMETRIA[fonte][0]
               and bool(recibo["estimativa_pela_tc"]) == (fonte != "operador"),
               (ds.DerivationDescription, recibo["geometria_informada"]["fonte"]))
        checar("  sem nome, ID nem quadro da TC",
               "ISCA" not in texto and "ISCA" not in str(ds) and ds.PatientName == "DESCONHECIDO")
    origem = pydicom.dcmread(os.path.join(estudo, "TC", "CT0000.dcm"))
    checar("o Frame of Reference é próprio em toda conversão",
           len(quadros) == len(fontes) and str(origem.FrameOfReferenceUID) not in quadros)

    MOTOR.passos = 80
    j2 = rotas.post("/api/imagem/escala/iniciar", pedido)["j"]
    T._soltar_pixels()
    checar("detectar outra não apaga a anterior: o resultado fica e a fusão se refaz do disco",
           rotas.get("/api/imagem/escala/estado?j=" + j).get("resultado")
           and rotas.get(url % (j, 0, 12, ESCALA, ENTRE, 0), cru=True)[0] == 200)
    rotas.post("/api/imagem/escala/cancelar", {"j": j})
    checar("  e soltar a anterior some com ela, sem parar a que está rodando",
           rotas.get(url % (j, 0, 12, ESCALA, ENTRE, 0), cru=True)[0] == 404
           and not rotas.get("/api/imagem/escala/estado?j=" + j2).get("sumiu"))
    time.sleep(.6)
    rotas.post("/api/imagem/escala/cancelar", {"j": j2})
    d = rotas.esperar(j2)
    checar("cancelar para o motor, solta a vez e não vira erro",
           d.get("cancelada") and not d.get("erro") and fila.quem_tem_a_vez()["dono"] is None, d)
    j2, fim = rotas.post("/api/imagem/escala/iniciar", pedido)["j"], time.time() + 20
    while fila.quem_tem_a_vez()["dono"] != T.DONO_DA_ESCALA and time.time() < fim:
        time.sleep(.05)
    segura = radai_atualizar.o_que_segura({})
    checar("com a detecção rodando, atualizar o app espera por ela", segura == radai_atualizar.SEGURA_ESCALA, segura)
    rotas.post("/api/imagem/escala/cancelar", {"j": j2})
    MOTOR.passos = 1
    nova = rotas.post("/api/imagem/escala/iniciar", pedido)
    checar("cancelar e detectar de novo em seguida não esbarra na que ainda está fechando",
           nova.get("j") and rotas.esperar(nova["j"]).get("resultado")
           and fila.quem_tem_a_vez()["dono"] is None, nova)
    fila.pausar_neuro(True)
    try:
        d = rotas.esperar(rotas.post("/api/imagem/escala/iniciar", pedido)["j"])
        checar("com a fila pausada, a detecção pedida na tela anda", bool(d.get("resultado")), d)
    finally:
        fila.pausar_neuro(False)

    alvo = os.path.join(estudo, "RM_T2_AXIAL", "img_0007.png")
    with open(alvo, "rb") as f:
        inteiro = f.read()
    erro, sys.stderr = sys.stderr, io.StringIO()
    try:
        with open(alvo, "wb") as f:
            f.write(inteiro[:len(inteiro) * 6 // 10])
        d = rotas.esperar(rotas.post("/api/imagem/escala/iniciar", pedido)["j"])
        log = sys.stderr.getvalue()
        c = rotas.post("/api/bridge/etapa/converter", {"pasta": estudo, "series": [{"b": img["bilhete"], "imagem": {
            "selo": img["selo"], "geometria": {"espacamento_mm": [2, 2], "espessura_mm": 5, "orientacao": "axial",
                                               "posicao_paciente": "HFS"}}}]})
        i = rotas.post("/api/imagem/escala/iniciar", dict(pedido, selo=img["selo"]))
    finally:
        sys.stderr = erro
        with open(alvo, "wb") as f:
            f.write(inteiro)
    checar("imagem cortada: a frase diz qual corte, e o registro também, sem caminho",
           d.get("erro") == T.CORTE_DA_IMAGEM_ILEGIVEL % 7 and "corte 7" in log and "RM_T2" not in log, (d, log))
    checar("imagem trocada na pasta depois de carregada: nem converte nem detecta",
           T.IMAGENS_MUDARAM in str(c.get("erro")) and i.get("erro") == T.IMAGENS_MUDARAM, (c, i))

    MOTOR.passos, MOTOR.caso = 1, "quebra"
    erro, sys.stderr = sys.stderr, io.StringIO()
    try:
        d = rotas.esperar(rotas.post("/api/imagem/escala/iniciar", pedido)["j"])
        log = sys.stderr.getvalue()
    finally:
        sys.stderr = erro
    checar("o motor que quebra vira frase, sem caminho nem nome na tela e no log",
           d.get("erro") == T.DETECCAO_FALHOU and "ValueError" in log
           and "ISCA" not in json.dumps(d) + log, (d, log))
    MOTOR.passos, MOTOR.caso = 3, "bom"


def teste_toda_frase_tem_traducao():
    secao("as frases da detecção nas doze línguas")
    import re
    import radai_atualizar
    import radai_phrases as F
    import radai_queue_state as fila
    tabela = {F.normalizar(l[0]): l for l in F.TABELA}
    textos = set(T.TEXTOS.values()) | set(T.MOTIVOS.values()) | {
        radai_atualizar.SEGURA_ESCALA, fila.FRASE_ESPERA_A_ESCALA, fila.FRASE_DETECTANDO_A_ESCALA,
        T.IMAGENS_MUDARAM, T.CORTE_DA_TC_ILEGIVEL, T.CORTE_DA_IMAGEM_ILEGIVEL,
        T.COBRA_O_CAMINHO, T.SEM_ORIENTACAO, T.TC_SUMIU, T.NAO_E_TC, T.TC_SEM_GEOMETRIA, T.TC_DESIGUAL, T.IMAGEM_SUMIU, T.IMAGENS_DESIGUAIS,
        u"campo de visão", u"escala (mm por pixel)", u"distância entre cortes",
        u"ordem dos cortes", u"a dos arquivos", u"invertida", u"ajuste padrão", u"achado na TC",
        u"corte axial", u"corte coronal", u"corte sagital", u"axial", u"coronal", u"sagital"}
    html = T._deteccao()
    textos |= {re.sub(r"\s+", " ", t).strip() for t in
               re.findall(r"data-radai-frase>([^<]+)<", html) + re.findall(r'aria-label="([^"]+)"', html)}
    falta = sorted(t for t in textos
                   if len([x for x in tabela.get(F.normalizar(t), ()) if x]) != 12)
    checar("%d frases, onze traduções cada" % len(textos), not falta,
           len(falta) and falta[:6])


def _foto(pg, pasta, nome, alvo="#im_auto"):
    """O que cabe na tela com o alvo no alto dela."""
    if pasta:
        os.makedirs(pasta, exist_ok=True)
        if pg.is_visible("#im_mpr_linha"):
            pg.wait_for_function("imMprEstado(IM.atual)==='pronto'", timeout=20000)
        pg.locator(alvo).evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
        pg.wait_for_timeout(450)
        pg.screenshot(path=os.path.join(pasta, nome + ".png"))


def _abrir(pg, url, estudo, idioma="pt-BR", tema=None):
    pg.goto(url + "/bridge/laudo", wait_until="load")
    pg.evaluate("a=>{localStorage.setItem('radai_idioma',a[0]);"
                "a[1]?localStorage.setItem('radai_tema',a[1]):localStorage.removeItem('radai_tema')}",
                [idioma, tema])
    pg.goto(url + "/bridge/laudo", wait_until="load")
    pg.fill("#dc_pasta", estudo)
    pg.click("#dc_carregar")
    pg.wait_for_function("DC.series.some(s=>s.imagem) && !DC.varre", timeout=30000)
    i = pg.evaluate("DC.series.findIndex(s=>s.imagem)")
    pg.click("#dcs%d" % i)
    pg.wait_for_timeout(450)
    pg.click("#dc_avancar")
    pg.wait_for_function("IM.atual && !document.getElementById('dc_bloco_imagem').hidden")
    pg.wait_for_function("(document.querySelector('#im_visor .ue-img')||{}).naturalWidth>0")


TELA = {"width": 1366, "height": 768}
VISIVEL = "id=>{var e=document.getElementById(id);return !!e&&e.getClientRects().length>0}"
PRONTA = "IM.fus&&IM.fus.planos.every(p=>p.chave&&!p.ctl&&!p.falhou)"
FUSAO = "**/api/imagem/escala/fusao*"


def _sem_corte_lateral(pg):
    return pg.evaluate("""()=>{var w=document.documentElement.clientWidth, fora=[];
      if(document.documentElement.scrollWidth>w+1) fora.push('pagina '+document.documentElement.scrollWidth);
      document.querySelectorAll('#im_auto *, #im_mao *').forEach(function(e){
       var r=e.getBoundingClientRect(); if(r.width&&(r.right>w+1||r.left<-1)) fora.push(e.id||e.className||e.tagName)});
      return fora.slice(0,6)}""")


def teste_no_navegador(rotas, estudo, so_imagem, pasta_tc, fotos):
    secao("a tela no navegador")
    from test_editor_cursor_ia_browser import _chromium
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("    PULADO  Playwright ausente")
        return
    exe = _chromium()
    if not exe:
        print("    PULADO  sem o Chromium do Playwright")
        return
    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=exe, headless=True)
        ctx = nav.new_context(viewport=dict(TELA), reduced_motion="reduce")
        pg = ctx.new_page()
        erros = []
        pg.on("pageerror", lambda e: erros.append(str(e)[:300]))
        ver = lambda i: pg.evaluate(VISIVEL, i)

        _abrir(pg, rotas.url, estudo)
        checar("a detecção é o primeiro passo, com a TC da pasta já escolhida",
               ver("im_detectar") and "TC SIMULACAO" in pg.locator("#im_tc option").first.inner_text()
               and not ver("im_mao") and not ver("im_esc"))
        pg.click("#dc_converter")
        pg.wait_for_timeout(300)
        checar("sem escolher um caminho, «Converter» não converte e aponta para a detecção",
               pg.evaluate("!DC.conversao") and T.COBRA_O_CAMINHO in pg.inner_text("#im_auto_msg"))
        _foto(pg, fotos, "01_inicio_1366_pt")

        MOTOR.passos = 14
        pg.click("#im_detectar")
        pg.wait_for_function("parseInt(document.getElementById('im_barra').getAttribute('aria-valuenow'))>5",
                             timeout=20000)
        checar("o andamento diz a fase e dá para cancelar",
               ver("im_cancelar") and "ajuste padrão" in pg.inner_text("#im_fase")
               and pg.evaluate("document.activeElement.id") == "im_cancelar", pg.inner_text("#im_fase"))
        _foto(pg, fotos, "02_andamento_1366_pt")
        pg.click("#im_cancelar")
        pg.wait_for_function("!document.getElementById('im_auto_ini').hidden")
        checar("cancelada, volta ao começo com os campos como estavam",
               T.TEXTOS["cancelada"] in pg.inner_text("#im_auto_msg")
               and pg.input_value("#im_esc") == "1,25")

        MOTOR.passos = 2
        pg.click("#im_detectar")
        pg.wait_for_function("imSobreTc(imEstado(IM.atual))", timeout=20000)
        pg.wait_for_function(PRONTA, timeout=20000)
        txt = pg.inner_text("#im_res")
        checar("o resultado compara o padrão com o achado",
               all(t in txt for t in (T.TEXTOS["encaixa"], T.TEXTOS["padrao_nao_serve"],
                                      "240 × 240 mm", "400 × 400 mm", "2,083", "6,6 mm", "±4%")), txt)
        checar("três planos sobre a TC, com transparência e passagem de cortes",
               pg.locator("#im_fusao_q canvas").count() == 3 and ver("im_mistura")
               and pg.locator("#im_fusao_q input[type=range]").count() == 3)
        checar("a margem de erro vem explicada e a fusão diz os lados do paciente",
               T.TEXTOS["margem"] in txt and pg.locator("#im_fusao_q [data-im-borda]").count() == 12
               and "direita do paciente" in pg.locator("#im_fusao_q figure").first.inner_text().lower())
        pg.select_option("#im_mod", "CT")
        checar("trocar a modalidade não joga a detecção fora",
               pg.evaluate("imSobreTc(imEstado(IM.atual))") and pg.input_value("#im_esc") == "2,0833")
        pg.select_option("#im_mod", "MR")
        checar("nada se aplica sozinho: ainda falta confirmar",
               pg.evaluate("imFalta(IM.atual)") == "modo" and not ver("im_mao"))
        _foto(pg, fotos, "03_resultado_1366_pt")
        soma = ("e=>{var c=document.getElementById('im_fus_c0');"
                "return c.getContext('2d').getImageData(0,0,c.width,c.height).data.reduce((a,b)=>a+b,0)}")
        a = pg.evaluate(soma)
        pg.evaluate("e=>{var m=document.getElementById('im_mistura');m.value=0;m.oninput()}")
        b = pg.evaluate(soma)
        pg.evaluate("e=>{var m=document.getElementById('im_mistura');m.value=50;m.oninput()}")
        c = pg.evaluate(soma)
        checar("a transparência mistura sem pedir a imagem de novo",
               abs(a - b) > .02 * a and abs(a - c) < .01 * a, (a, b, c))
        pg.focus("#im_fus_k0")
        pg.keyboard.press("ArrowRight")
        pg.wait_for_function(PRONTA)
        checar("a seta do teclado passa o corte",
               pg.evaluate("IM.fus.planos[0].k") == 13 and pg.evaluate(soma) != a)
        contorno = pg.evaluate("getComputedStyle(document.activeElement).outlineStyle")
        checar("o foco do teclado aparece", contorno != "none", contorno)

        pg.click("#im_refazer")
        modo, presos = ["prende"], []

        def servidor(r):
            if modo[0] == "prende":
                presos.append(r)
            elif modo[0] == "falha" and "eixo=0&" in r.request.url:
                r.fulfill(status=500)
            else:
                r.continue_()
        pg.route(FUSAO, servidor)
        pg.click("#im_detectar")
        pg.wait_for_function("imSobreTc(imEstado(IM.atual))", timeout=20000)
        pg.wait_for_timeout(300)
        checar("na segunda detecção, «Usar estes valores» espera a fusão dela aparecer",
               ver("im_usar") and pg.is_disabled("#im_usar"))
        modo[0] = "falha"
        for r in presos:
            servidor(r)
        pg.wait_for_selector("#im_fusao_bt", timeout=20000)
        pg.wait_for_timeout(T.INTERVALO_DO_MPR_MS + 300)
        pg.wait_for_function("IM.fus.planos.every(p=>!p.ctl)")
        checar("plano que falhou: a tela diz, oferece tentar de novo e não deixa validar",
               T.TEXTOS["fusao_falhou"] in pg.inner_text("#im_fusao") and pg.is_disabled("#im_usar"))
        modo[0] = "solta"
        pg.click("#im_fusao_bt")
        pg.wait_for_function(PRONTA + "&&!document.getElementById('im_usar').disabled", timeout=20000)
        checar("  e tentar de novo completa os três planos",
               not ver("im_fusao_bt") and T.TEXTOS["fusao_falhou"] not in pg.inner_text("#im_fusao"))
        pg.unroute(FUSAO)

        pg.click("#im_usar")
        pg.wait_for_timeout(700)
        checar("«Usar estes valores» confirma e a imagem fica pronta para converter",
               pg.evaluate("imFalta(IM.atual)") == "" and T.TEXTOS["em_uso"] in pg.inner_text("#im_res")
               and pg.evaluate("imPedido(IM.atual).geometria.vista_na_tc") is True
               and pg.evaluate("imPedido(IM.atual).geometria.espessura_mm") == ENTRE)
        _foto(pg, fotos, "04_em_uso_1366_pt")
        pg.click("#dc_converter")
        pg.wait_for_function("DC.conversao", timeout=30000)
        import radai_bridge_entrada as E
        recibo = os.path.join(E.pasta_da_conversao(pg.evaluate("DC.conversao")), "IMAGEM", "_RadAI",
                              RI.NOME_RECIBO)
        with open(recibo, encoding="utf-8") as f:
            fonte = json.load(f)[-1]["geometria_informada"]["fonte"]
        checar("a conversão pela tela grava a fonte: estimada pela TC e confirmada",
               fonte == RI.FONTES_DA_GEOMETRIA["tc"][0], fonte)

        pg.click("#im_abrir_mao")
        checar("«Ajustar à mão» abre os campos com os valores achados e pede nova confirmação",
               ver("im_esc") and not ver("im_mpr_linha") and pg.input_value("#im_esc") == "2,0833"
               and pg.input_value("#im_entre") == "6,6" and pg.evaluate("imFalta(IM.atual)") == "escala"
               and pg.inner_text("#im_conf_escala").strip() == T.TEXTOS["conferi_na_fusao"])
        lugar = [pg.locator(a).bounding_box() for a in ("#im_fusao", "#im_conf_escala")]
        checar("  com a fusão, os campos e a confirmação juntos na tela, abaixo do topo fixo",
               lugar[0]["y"] >= 60 and lugar[1]["y"] + lugar[1]["height"] <= TELA["height"], lugar)
        antes = pg.evaluate(soma)
        pg.fill("#im_esc", "1,7")
        pg.wait_for_function("IM.fus.planos.every(p=>p.chave&&p.chave.indexOf('1.7|')===0)", timeout=15000)
        checar("mexer na escala refaz a fusão", pg.evaluate(soma) != antes)
        aviso, nota = pg.inner_text("#im_res_aviso"), pg.inner_text("#im_esc_nota").strip()
        checar("  e a tela não diz mais que estes valores encaixam, nem que a escala é a sugerida",
               T.TEXTOS["mudou"] in aviso and T.TEXTOS["cobra_na_fusao"] in aviso
               and T.TEXTOS["encaixa"] not in aviso and nota == "", (aviso, nota))
        pg.click("#im_conf_escala")
        checar("conferida na fusão, o pedido sai como ajustado sobre a TC",
               pg.evaluate("imFalta(IM.atual)") == ""
               and pg.inner_text("#im_res_aviso").split("\n") == [T.TEXTOS["em_uso"], T.TEXTOS["os_seus"]]
               and pg.evaluate("imPedido(IM.atual).geometria.vista_na_tc") is True, pg.inner_text("#im_res_aviso"))
        pg.fill("#im_esc", "2,0833")
        checar("voltar ao valor achado devolve o encaixe, sem a confirmação",
               T.TEXTOS["encaixa"] in pg.inner_text("#im_res_aviso")
               and pg.evaluate("imFalta(IM.atual)") == "escala", pg.inner_text("#im_res_aviso"))
        pg.fill("#im_entre", "5,5")
        checar("mexer na distância depois de confirmar pede a confirmação de novo",
               pg.evaluate("imFalta(IM.atual)") == "escala")
        checar("  e a espessura, que ninguém digitou, acompanha a distância",
               pg.input_value("#im_esp") == "5,5", pg.input_value("#im_esp"))
        pg.wait_for_function("IM.fus.planos.every(p=>p.chave&&p.chave.indexOf('|5.5|')>0)", timeout=15000)
        _foto(pg, fotos, "05_a_mao_1366_pt")
        _foto(pg, fotos, "05b_a_mao_campos_1366_pt", "#im_fusao")
        for larg in (390, 768, 1366):
            pg.set_viewport_size({"width": larg, "height": TELA["height"]})
            pg.wait_for_timeout(250)
            fora = _sem_corte_lateral(pg)
            checar("a %d px nada passa da largura da tela" % larg, not fora, fora)
            if larg != 1366:
                _foto(pg, fotos, "06_a_mao_%d_pt" % larg)
        pg.fill("#im_esp", "4")
        pg.fill("#im_entre", "5,6")
        checar("a espessura que a pessoa digitou não acompanha", pg.input_value("#im_esp") == "4",
               pg.input_value("#im_esp"))
        pg.select_option("#im_ori", "coronal")
        checar("  nem se perde quando a detecção é descartada", pg.input_value("#im_esp") == "4",
               pg.input_value("#im_esp"))
        checar("trocar a orientação descarta a detecção e devolve os campos",
               pg.evaluate("!imEstado(IM.atual).det") and pg.input_value("#im_esc") == "1,25"
               and T.TEXTOS["refazer"] in pg.inner_text("#im_auto_msg"), pg.inner_text("#im_auto_msg"))
        pg.select_option("#im_ori", "axial")

        MOTOR.caso = "duvida"
        pg.click("#im_detectar")
        pg.wait_for_function("imSobreTc(imEstado(IM.atual))", timeout=20000)
        pg.wait_for_function(PRONTA, timeout=20000)
        txt = pg.inner_text("#im_res")
        checar("sem confirmar o encaixe, a tela diz, mostra o palpite e abre o ajuste à mão",
               T.TEXTOS["nao_confirmado"] in txt and T.MOTIVOS["tronco"] in txt
               and ver("im_esc") and pg.input_value("#im_entre") == "5,2" and not ver("im_usar")
               and pg.evaluate("imFalta(IM.atual)") == "escala", txt)
        _foto(pg, fotos, "07_nao_confirmado_1366_pt")
        _foto(pg, fotos, "07b_nao_confirmado_campos_1366_pt", "#im_fusao")
        pg.click("#im_conf_escala")
        checar("  e a confirmação da pessoa vale: valores em uso",
               pg.inner_text("#im_res_aviso").strip() == T.TEXTOS["em_uso"]
               and pg.evaluate("imFalta(IM.atual)") == "", pg.inner_text("#im_res_aviso"))
        T._ESCALA["job"] = None
        T._FEITAS.clear()
        pg.fill("#im_entre", "5,4")
        pg.wait_for_function("!imSobreTc(imEstado(IM.atual))", timeout=20000)
        checar("a fusão que sai da memória não leva os valores: a conferência passa ao MPR",
               T.TEXTOS["fusao_saiu"] in pg.inner_text("#im_auto_msg") and not ver("im_fusao")
               and pg.input_value("#im_entre") == "5,4" and ver("im_mpr_linha")
               and pg.inner_text("#im_conf_escala").strip() == T.BOTAO_CONFIRMAR)
        pg.click("#im_refazer")
        checar("«Detectar de novo» volta ao começo com os valores de antes",
               ver("im_detectar") and pg.input_value("#im_esc") == "1,25" and not ver("im_mao"))
        MOTOR.caso = "fraca"
        pg.click("#im_detectar")
        pg.wait_for_function("imSobreTc(imEstado(IM.atual))", timeout=20000)
        txt = pg.inner_text("#im_res")
        checar("encaixe fraco: pede para conferir o paciente e o lado, e não preenche os campos",
               T.MOTIVOS["nota_baixa"] in txt and T.TEXTOS["sem_preencher"] in txt and "±" not in txt
               and pg.input_value("#im_esc") == "1,25" and ver("im_fusao") and ver("im_esc"), txt)
        pg.click("#im_refazer")
        MOTOR.caso = "nada"
        pg.click("#im_detectar")
        pg.wait_for_function("(imEstado(IM.atual).det||{}).r", timeout=20000)
        checar("sem palpite, abre os campos com o ajuste padrão e sem fusão",
               ver("im_esc") and not ver("im_fusao") and pg.input_value("#im_esc") == "1,25"
               and T.TEXTOS["sem_palpite"] in pg.inner_text("#im_res"))
        pg.click("#im_refazer")
        MOTOR.caso = "quebra"
        erro, sys.stderr = sys.stderr, io.StringIO()
        try:
            pg.click("#im_detectar")
            pg.wait_for_selector("#im_esc", timeout=20000)
        finally:
            sys.stderr = erro
        checar("a detecção que não chega ao fim diz isso e abre o ajuste à mão",
               T.DETECCAO_FALHOU in pg.inner_text("#im_auto_msg") and ver("im_mpr_linha")
               and ver("im_detectar") and not ver("im_sem_tc") and pg.input_value("#im_esc") == "1,25")
        _foto(pg, fotos, "07c_nao_detectou_1366_pt")
        _abrir(pg, rotas.url, estudo)
        pg.click("#im_sem_tc")
        checar("«Seguir sem TC» é o ajuste às cegas, com o aviso e a conferência no MPR",
               ver("im_esc") and ver("im_mpr_linha") and not ver("im_fusao")
               and T.NOTA_DA_CONFIRMACAO in pg.inner_text("#im_mao")
               and pg.inner_text("#im_conf_escala").strip() == T.BOTAO_CONFIRMAR
               and pg.evaluate("imPedido(IM.atual).geometria.deteccao") == "")
        _foto(pg, fotos, "08_sem_tc_1366_pt")
        _foto(pg, fotos, "08b_sem_tc_campos_1366_pt", "#im_mao")

        MOTOR.caso, MOTOR.passos = "bom", 25
        escrever_pilha(os.path.join(estudo, "RM_T1_AXIAL"))
        _abrir(pg, rotas.url, estudo)
        i, k = pg.evaluate("DC.series.map((s,i)=>s.imagem?i:-1).filter(i=>i>=0)")
        pg.evaluate("i=>dcAbrir(i)", i)
        pg.click("#im_detectar")
        pg.wait_for_function("(imEstado(IM.atual).det||{}).j")
        pg.evaluate("i=>dcAbrir(i)", k)
        pg.click("#im_detectar")
        pg.wait_for_selector("#im_ir_outra", timeout=20000)
        checar("com outra série detectando, a tela diz e oferece ir até ela",
               T.DETECCAO_EM_OUTRA in pg.inner_text("#im_auto_msg"))
        pg.click("#im_ir_outra")
        checar("  e o botão leva à série que está detectando", pg.evaluate("DC.sel") == i and ver("im_cancelar"))
        MOTOR.passos = 2
        pg.wait_for_function("imSobreTc(imEstado(IM.atual))", timeout=20000)
        pg.evaluate("i=>dcAbrir(i)", k)
        pg.click("#im_detectar")
        pg.wait_for_function("imSobreTc(imEstado(IM.atual))", timeout=20000)
        pg.evaluate("i=>dcAbrir(i)", i)
        pg.wait_for_function(PRONTA, timeout=20000)
        checar("detectar a segunda série não perde a primeira", pg.input_value("#im_esc") == "2,0833"
               and pg.is_enabled("#im_usar"))
        for a in os.listdir(os.path.join(estudo, "RM_T1_AXIAL")):
            os.remove(os.path.join(estudo, "RM_T1_AXIAL", a))
        _abrir(pg, rotas.url, so_imagem, "en", "claro")
        checar("pasta sem TC: a tela diz e o botão espera a escolha",
               pg.is_disabled("#im_detectar") and pg.is_enabled("#im_tc_outra"))
        _foto(pg, fotos, "09_sem_tc_na_pasta_1366_en_claro")
        pg.evaluate("p=>{window.uiExplorador=o=>o.aoUsar(p)}", pasta_tc)
        pg.click("#im_tc_outra")
        pg.wait_for_function("!document.getElementById('im_detectar').disabled", timeout=20000)
        checar("a TC de outra pasta entra na lista", "TC SIMULACAO" in pg.inner_text("#im_tc"))
        pg.click("#im_detectar")
        pg.wait_for_function("imSobreTc(imEstado(IM.atual))", timeout=20000)
        pg.wait_for_function(PRONTA, timeout=20000)
        import radai_phrases as F
        en = F.construir()["en"]
        checar("em inglês, o resultado sai traduzido",
               en[F.normalizar(T.TEXTOS["encaixa"])] in pg.inner_text("#im_res")
               and en[F.normalizar(T.BOTAO_USAR)] in pg.inner_text("#im_res_bts"))
        for larg in (1366, 768, 390):
            pg.set_viewport_size({"width": larg, "height": TELA["height"]})
            pg.wait_for_timeout(250)
            fora = _sem_corte_lateral(pg)
            checar("resultado em inglês a %d px sem corte" % larg, not fora, fora)
            _foto(pg, fotos, "10_resultado_%d_en_claro" % larg)
        pg.set_viewport_size(TELA)
        pg.click("#im_abrir_mao")
        pg.wait_for_function("document.querySelector('#im_mpr_linha img')")
        _foto(pg, fotos, "11_a_mao_1366_en_claro")
        j = pg.evaluate("imEstado(IM.atual).det.j")
        pg.click("#dc_limpar")
        pg.wait_for_timeout(500)
        checar("«Limpar carregamentos» solta a TC da memória",
               rotas.get("/api/imagem/escala/estado?j=" + j).get("sumiu") is True)
        checar("nenhum erro de JavaScript", not erros, erros)
        nav.close()


def main():
    fotos = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else os.environ.get(
        "RADAI_FOTOS_DA_ESCALA")
    estudo = os.path.join(BASE, "ESTUDO")
    pasta_tc = escrever_tc(os.path.join(estudo, "TC"))
    escrever_pilha(os.path.join(estudo, "RM_T2_AXIAL"))
    so_imagem = os.path.join(BASE, "SO_IMAGEM")
    pilha = escrever_pilha(os.path.join(so_imagem, "RM_T1_AXIAL"))
    teste_a_tc_entra_como_e(pasta_tc)
    teste_a_conta(RI.varrer(pilha)["series"][0])
    teste_toda_frase_tem_traducao()
    servidor, porta = subir()
    rotas = Rotas(porta)
    try:
        teste_as_rotas(rotas, estudo)
        teste_no_navegador(rotas, estudo, so_imagem, pasta_tc, fotos)
    finally:
        servidor.should_exit = True
    print("\nFALHOU: %d de %d" % (len(FALHAS), len(OK) + len(FALHAS)) if FALHAS
          else "\nOK: %d checagens, todas passaram" % len(OK))
    return 1 if FALHAS else 0


if __name__ == "__main__":
    sys.exit(main())
