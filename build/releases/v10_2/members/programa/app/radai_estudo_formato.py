# -*- coding: utf-8 -*-
"""Arquivo do Estudo Anatômico: mapas de rótulos em NIfTI, em camadas, dentro de _RadAI/estudo ao lado da série.

Cada camada é um NIfTI comum na grade da imagem. A tabela das estruturas vai em JSON na primeira extensão do cabeçalho
e o traço de cada uma, em subpixel, na segunda: é o traço que devolve o mesmo contorno na exportação.
Ao lado, `.tabela.gz` repete o cabeçalho com as duas extensões, para quando outro programa salva a camada sem elas.
As máscaras andam em (z, y, x) e os traços em índice contínuo (coluna, linha) do corte.
Tudo aqui é rascunho sujeito a revisão médica.
"""
import gzip
import hashlib
import io
import itertools
import json
import math
import os
import re
import secrets
import shutil
import struct
import time
import zlib

import numpy as np

FORMATO = 1
PASTA = ("_RadAI", "estudo")
AVISO = "Rascunho sujeito a revisão médica."
MODOS = ("anatomia", "vascular", "cardiaco", "neuro")
ACHADOS = frozenset(("lung_nodules", "liver_lesion", "liver_lesions", "liver_lesions_mr"))
# GUARDA: a ordem decide quem fica na camada 1 quando dois se cruzam; ela é a que se abre sozinha em outro programa.
PRINCIPAIS = ("brain", "brainstem", "cerebellum", "spinal_cord", "eye_left", "eye_right", "parotid_gland_left",
              "parotid_gland_right", "mandible", "thyroid_gland", "heart", "lung_left", "lung_right", "esophagus", "aorta",
              "liver", "spleen", "stomach", "pancreas", "kidney_left", "kidney_right", "urinary_bladder", "prostate",
              "rectum", "femur_left", "femur_right")
PASSO_MM = .005
MAX_JSON, MAX_TRACO = 4 * 1024 ** 2, 64 * 1024 ** 2
MAX_ROTULOS, MAX_CAMADAS = 255, 64
PARCIAL_VELHO_S = 24 * 3600
RAS = np.diag([-1., -1., 1., 1.])
_CONJUNTO = re.compile(r"\d{8}-\d{6}-[0-9a-f]{4}")

ASSINATURA = b"LSM1"
TETO_TRIANGULOS = 2_500_000
RENDE = .85
PISO_TRIANGULOS = 40_000
VASO = dict(passo_mm=.6, suavizar_mm=.3, teto_celulas=6e7)
# GUARDA: a casca lisa do hemisfério existe só no 3D; não é estrutura e não vai para a exportação.
CASCAS = {"casca_esquerda": ("left_cerebral_cortex", "left_cerebral_white_matter"),
          "casca_direita": ("right_cerebral_cortex", "right_cerebral_white_matter")}
FECHAR_CASCA_MM = 4.

MENSAGENS = {
    "SEM_ESTUDO": "Esta série não tem estudo anatômico gravado.",
    "SEM_IMAGENS": "As imagens desta série não estão mais na pasta. O estudo não abre sem elas.",
    "IMAGENS_MUDARAM": "As imagens da pasta não são as mesmas deste estudo. Refaça a segmentação.",
    "INCOMPLETO": "O estudo está incompleto. Refaça a segmentação.",
    "VERSAO_NOVA": "Este estudo foi feito por uma versão mais nova da Local Suite.",
    "TROCADO": "Este estudo foi refeito. Abra o caso de novo.",
    "NUVEM": "Esta pasta sincroniza com a nuvem. Leve o exame para uma pasta local.",
    "DESTINO": "O estudo não pode ser gravado nesta pasta. Leve o exame para uma pasta de trabalho local.",
}

MONTANDO_O_3D = "Montando o 3D do estudo."


class _Mudou(Exception):
    """Outro conjunto foi publicado enquanto este era montado sobre o anterior."""


class Recusa(ValueError):
    """`codigo` é uma chave de MENSAGENS; `detalhe` vai só para o registro."""

    def __init__(self, codigo, detalhe=""):
        super().__init__(MENSAGENS[codigo])
        self.codigo, self.detalhe = codigo, detalhe




def base(pasta, uid):
    from radai_bridge_entrada import _com_prefixo
    # GUARDA: com o prefixo sempre, a pasta do estudo cabe mesmo quando a da série já está perto do limite do Windows.
    return _com_prefixo(os.path.join(str(pasta), *PASTA, hashlib.sha1(str(uid).encode("ascii")).hexdigest()[:16]))


def _insistir(acao, *a):
    # GUARDA: no Windows, leitor ou antivírus com o arquivo aberto nega a troca por um instante.
    for espera in (.05, .1, .2, .4, .8):
        try:
            return acao(*a)
        except PermissionError:
            time.sleep(espera)
    return acao(*a)


def _apagar(caminho):
    shutil.rmtree(caminho, ignore_errors=True)


def _escrever(caminho, *partes):
    with open(caminho, "wb") as f:
        for p in partes:
            f.write(p)
        f.flush()
        os.fsync(f.fileno())


def _atual(raiz):
    def ler():
        with open(os.path.join(raiz, "atual.json"), "rb") as f:
            return f.read(65536)
    try:
        d = json.loads(_insistir(ler))
        formato = d["formato"]
        if type(formato) is int and formato > FORMATO:
            raise Recusa("VERSAO_NOVA")
        if formato != FORMATO or not _CONJUNTO.fullmatch(d["conjunto"]) or type(d["camadas"]) is not int \
                or not 1 <= d["camadas"] <= MAX_CAMADAS:
            raise Recusa("INCOMPLETO", "atual.json")
        return d
    except (FileNotFoundError, NotADirectoryError):
        raise Recusa("SEM_ESTUDO") from None
    except (ValueError, KeyError, TypeError, RecursionError) as erro:
        if isinstance(erro, Recusa):
            raise
        raise Recusa("INCOMPLETO", "atual.json") from erro


def existe(pasta, uid):
    try:
        return bool(_atual(base(pasta, uid)))
    except (Recusa, OSError):
        return False


def serie(pasta, uid):
    """A grade das imagens da pasta, só pelo cabeçalho. EditError quando o editor não abre a série."""
    import radai_rt
    from radai_contour_edit import header_geometry
    arquivos = radai_rt.fatias_da_serie(pasta, uid)
    if not arquivos:
        raise Recusa("SEM_IMAGENS")
    return header_geometry(arquivos, str(uid))


def _forma(geo):
    h = geo["headers"]
    return len(h), int(h[0].Rows), int(h[0].Columns)


def _afim(geo):
    a = np.eye(4)
    a[:3, :3] = geo["direction"] * np.asarray(geo["spacing"][::-1], float)
    a[:3, 3] = geo["origin"]
    return a


def _mesma_grade(a, b, forma):
    """Compara onde caem os cantos do volume: o erro de passo cresce com o número de voxels."""
    cantos = np.array([(*c, 1) for c in itertools.product(*((0, n - 1) for n in forma[::-1]))], float)
    return bool(np.allclose(cantos @ np.asarray(a).T, cantos @ np.asarray(b).T, rtol=0, atol=.01))


def _soma_dos_cortes(geo):
    return hashlib.sha256("\n".join(str(h.SOPInstanceUID) for h in geo["headers"]).encode("ascii")).hexdigest()


def _posicoes(geo):
    return [round(float(np.dot(np.asarray(h.ImagePositionPatient, float), geo["direction"][:, 2])), 4) for h in geo["headers"]]


def em_mm(geo, z, xy):
    """Pontos (coluna, linha) do corte `z` em mm LPS, como o DICOM os guarda."""
    p = np.column_stack([np.asarray(xy, float), np.full(len(xy), float(z))])
    return geo["origin"] + p * np.asarray(geo["spacing"][::-1], float) @ geo["direction"].T




def empacotar(aneis, esp):
    """[(z, xy)] -> bytes: passo fixo em mm, diferença entre vizinhos, zigue-zague, bytes agrupados por ordem."""
    e = np.array([esp[2], esp[1]]) / PASSO_MM
    q = [np.rint(np.asarray(p) * e).astype(np.int32) for _z, p in aneis]
    if not q:
        return b""
    d = np.concatenate([np.diff(p, axis=0, prepend=np.zeros((1, 2), np.int32)) for p in q]).astype("<i4").ravel()
    cab = np.array([(z, len(p)) for (z, _), p in zip(aneis, q)], "<i4")
    d = ((d << 1) ^ (d >> 31)).astype("<u4").view(np.uint8).reshape(-1, 4).T
    return len(cab).to_bytes(4, "little") + cab.T.tobytes() + d.tobytes()


def desempacotar(b, esp):
    if not b:
        return []
    n = int.from_bytes(b[:4], "little")
    cab = np.frombuffer(b, "<i4", 2 * n, 4).reshape(2, n)
    t = 2 * int(cab[1].sum())
    if (cab[1] < 1).any() or len(b) != 4 + 8 * n + 4 * t:
        raise ValueError("traço de tamanho errado")
    u = np.ascontiguousarray(np.frombuffer(b, np.uint8, 4 * t, 4 + 8 * n).reshape(4, t).T).view("<u4").ravel()
    d = ((u >> 1).astype(np.int32) ^ -(u & 1).astype(np.int32)).reshape(-1, 2)
    e, i, fora = PASSO_MM / np.array([esp[2], esp[1]]), 0, []
    for z, m in cab.T.tolist():
        fora.append((z, np.cumsum(d[i:i + m], 0) * e))
        i += m
    return fora


def _bits(caixa, sub):
    """Máscara em bits, com a coluna alinhada em 8: duas se comparam direto, sem abrir nenhuma."""
    z, y, x = caixa
    folga = x.start % 8
    b = np.packbits(np.pad(sub, ((0, 0), (0, 0), (folga, 0))) if folga else sub, axis=2)
    return (z.start, z.stop, y.start, y.stop, x.start, x.stop), b


def _soma(m):
    return zlib.crc32(np.ascontiguousarray(m[1]), zlib.crc32(np.array(m[0], "<i4").tobytes()))


def _cruzam(a, b):
    if a is None or b is None:
        return False
    (az, aZ, ay, aY, ax, aX), p = a
    (bz, bZ, by, bY, bx, bX), q = b
    z, Z, y, Y, x, X = max(az, bz), min(aZ, bZ), max(ay, by), min(aY, bY), max(ax // 8, bx // 8), min((aX + 7) // 8, (bX + 7) // 8)
    if z >= Z or y >= Y or x >= X:
        return False
    return bool((p[z - az:Z - az, y - ay:Y - ay, x - ax // 8:X - ax // 8]
                 & q[z - bz:Z - bz, y - by:Y - by, x - bx // 8:X - bx // 8]).any())


def _camadas(cruza, tamanhos, primeiros=()):
    """Camada de cada estrutura. As que se cruzam nunca dividem a mesma; `primeiros` ocupam a primeira."""
    n = len(tamanhos)
    vizinhos = [np.flatnonzero(cruza[i]) for i in range(n)]
    camada, perto = [None] * n, [set() for _ in range(n)]
    cheia = []

    def por(i, c):
        if c == len(cheia):
            cheia.append([0, 0])
        camada[i] = c
        cheia[c][0] += 1
        cheia[c][1] += tamanhos[i]
        for j in vizinhos[i]:
            perto[j].add(c)

    def cabe(i, c):
        return c not in perto[i] and (c == len(cheia) or cheia[c][0] < MAX_ROTULOS and cheia[c][1] + tamanhos[i] <= MAX_TRACO - 1)

    for i in primeiros:
        if cabe(i, 0):
            por(i, 0)
    falta = {i for i in range(n) if camada[i] is None}
    while falta:
        i = max(falta, key=lambda k: (len(perto[k]), len(vizinhos[k]), -k))
        falta.remove(i)
        por(i, next(c for c in range(len(cheia) + 1) if cabe(i, c)))
    return camada




def _por_dentro(q, area):
    """Três pontos logo para dentro do anel, junto das arestas mais compridas."""
    d = np.roll(q, -1, 0) - q
    lado = np.hypot(*d.T)
    i = np.argsort(lado)[-3:]
    return q[i] + d[i] / 2 + .01 * np.sign(area) * d[i][:, ::-1] * [-1, 1] / np.maximum(lado[i], 1e-9)[:, None]


def _ml(aneis, esp):
    """Volume pelo traço, com a mesma regra da máscara: o anel de dentro desconta, e a ilha dentro do furo volta a somar."""
    from engine import _area_assinada, _ponto_dentro
    por_corte, total = {}, 0.
    for z, q in aneis:
        por_corte.setdefault(z, []).append(q)
    for grupo in por_corte.values():
        areas = [_area_assinada(q) for q in grupo]
        caixas = [(q.min(0) - .01, q.max(0) + .01) for q in grupo]
        for m, q in enumerate(grupo):
            fundo, pontos = 0, None
            for k, fora in enumerate(grupo):
                if (abs(areas[k]), m) <= (abs(areas[m]), k) or (q.min(0) < caixas[k][0]).any() or (q.max(0) > caixas[k][1]).any():
                    continue
                # GUARDA: furo que encosta na borda tem vértice em cima dela; só o lado de dentro da aresta diz quem contém quem.
                pontos = _por_dentro(q, areas[m]) if pontos is None else pontos
                fundo += sum(_ponto_dentro(p, fora) for p in pontos) >= 2
            total += -abs(areas[m]) if fundo % 2 else abs(areas[m])
    return round(total * float(np.prod(esp)) / 1000, 4)


def _estruturas(fonte, geo, achados, conferir):
    """As ROIs de um RTSTRUCT da suíte, uma por vez: tabela, máscara em bits, traço e quantos anéis ficaram de fora."""
    import pydicom
    from types import SimpleNamespace
    from engine import _raster_do_dataset
    from radai_recon3d import _TAG_CONTOUR_DATA, _numeros_crus
    ds = pydicom.dcmread(str(fonte["rt"]))
    refs = {str(s.SeriesInstanceUID) for q in ds.get("ReferencedFrameOfReferenceSequence", ())
            for e in q.get("RTReferencedStudySequence", ()) for s in e.get("RTReferencedSeriesSequence", ())}
    if ds.get("Modality") != "RTSTRUCT" or refs != {geo["uid"]}:
        raise ValueError("O RTSTRUCT não é desta série.")
    chaves = {}
    for chave, nome in dict(fonte.get("chaves") or {}).items():
        chaves.setdefault(str(nome).strip(), str(chave))
    origem = dict(fonte.get("origem") or {})
    forma, esp = _forma(geo), np.asarray(geo["spacing"], float)
    cortes = {str(h.SOPInstanceUID): i for i, h in enumerate(geo["headers"])}
    contornos = {int(c.ReferencedROINumber): c for c in ds.get("ROIContourSequence", ())}
    obs = {int(o.ReferencedROINumber): o for o in ds.get("RTROIObservationsSequence", ())}
    for roi in ds.get("StructureSetROISequence", ()):
        if conferir:
            conferir()
        numero, nome = int(roi.ROINumber), str(roi.get("ROIName", ""))
        rc, o = contornos.get(numero), obs.get(numero, {})
        aneis, leves, pulados = [], [], 0
        for c in (rc.get("ContourSequence", ()) if rc is not None else ()):
            # GUARDA: os números saem dos bytes; pelo pydicom, cada um viraria um objeto e o caso grande estouraria a memória.
            valores = _numeros_crus(c, _TAG_CONTOUR_DATA) or []
            tipo = str(c.get("ContourGeometricType", "")).strip().upper()
            if len(valores) < 9 or len(valores) % 3 or tipo not in ("CLOSED_PLANAR", "CLOSEDPLANAR_XOR"):
                pulados += 1
                continue
            p = (np.reshape(valores, (-1, 3)) - geo["origin"]) @ geo["direction"] / esp[::-1]
            imagem = c.get("ContourImageSequence") or ()
            z = cortes.get(str(imagem[0].ReferencedSOPInstanceUID)) if imagem else int(round(float(p[:, 2].mean())))
            if z is None or not 0 <= z < forma[0] or not np.abs(p[:, 2] - z).max() * esp[0] <= .05 or np.abs(p).max() > 1e5:
                raise ValueError("Contorno de %s fora dos cortes da série." % nome)
            aneis.append((z, p[:, :2]))
            leves.append(SimpleNamespace(ContourData=valores, ContourImageSequence=imagem))
        item = dict(chave=chaves.get(nome.strip(), ""), nome=nome,
                    cor=[int(v) for v in ((rc.get("ROIDisplayColor") if rc is not None else None) or (255, 190, 64))])
        item.update(origem=str(origem.get(item["chave"], "")), descricao=str(roi.get("ROIGenerationDescription", "")),
                    descricao_roi=str(roi.get("ROIDescription", "")), observacao=str(o.get("ROIObservationDescription", "")),
                    tipo_rt=str(o.get("RTROIInterpretedType", "")), achado=item["chave"] in achados, volume_ml=_ml(aneis, esp))
        mascara = None
        if aneis:
            # GUARDA: uma ROI por vez, com a sequência só dela: dois nomes iguais no arquivo não se confundem.
            so = SimpleNamespace(StructureSetROISequence=[roi], ROIContourSequence=[
                SimpleNamespace(ReferencedROINumber=numero, ContourSequence=leves)])
            m = _raster_do_dataset(so, geo["headers"], None, forma, (nome,), None)[nome]
            if m.caixa is not None:
                mascara = _bits(m.caixa, m.recorte(m.caixa))
        yield item, mascara, aneis, pulados




def _nome_da_camada(n, total):
    return "camada_%02d_de_%02d" % (n, total)


def _gravar_camada(caminho, texto, tracos, volume, geo):
    from nibabel.nifti1 import Nifti1Extension, Nifti1Header
    # GUARDA: o NIfTI guarda o mundo em RAS; a tela e o DICOM usam LPS.
    ras = RAS @ _afim(geo)
    h = Nifti1Header()
    h.set_data_dtype(np.uint8)
    h.set_data_shape(volume.shape[::-1])
    h.set_zooms([float(v) for v in geo["spacing"][::-1]])
    h.set_sform(ras, 1)
    h.set_qform(ras, 1)
    h.set_xyzt_units("mm")
    h["intent_code"], h["descrip"] = 1002, b"Local Suite - RASCUNHO, revisao medica"
    h.extensions.append(Nifti1Extension("comment", json.dumps(texto, ensure_ascii=True).encode("ascii")))
    # GUARDA: quem lê pelo nibabel perde os zeros do fim da extensão; o byte 1 os protege.
    h.extensions.append(Nifti1Extension(0, b"".join(tracos) + b"\1"))
    cabecalho = io.BytesIO()
    h.write_to(cabecalho)
    cabecalho = cabecalho.getvalue()
    # GUARDA: quem grava pela ITK joga fora as extensões; sem esta cópia, salvar a camada em outro programa perderia o estudo.
    _escrever(caminho + ".tabela.gz", gzip.compress(cabecalho, 6, mtime=0))
    with open(caminho + ".nii.gz", "wb") as f:
        with gzip.GzipFile("", "wb", 6, f, mtime=0) as g:
            g.write(cabecalho)
            # GUARDA: (z, y, x) em ordem C tem os mesmos bytes de (x, y, z) na ordem do NIfTI, com a coluna andando primeiro.
            g.write(np.ascontiguousarray(volume))
        f.flush()
        os.fsync(f.fileno())
    linhas = ['%d %d %d %d 1 1 1 "%s"\n' % (e["rotulo"], *e["cor"], re.sub(r'["\s]+', " ", e["nome"])) for e in texto["estruturas"]]
    _escrever(caminho + ".txt", ('0 0 0 0 0 0 0 "Clear Label"\n' + "".join(linhas)).encode("utf-8"))


def _recusar_destino(pasta):
    import radai_archive
    import radai_batch
    from radai_bridge_entrada import mesma_arvore, sem_prefixo
    # GUARDA: prefixo de caminho longo, junção e maiúsculas escondem a pasta proibida de quem compara o texto do caminho.
    dito = os.path.abspath(sem_prefixo(pasta))
    real = sem_prefixo(os.path.realpath(dito))
    if any(radai_archive.em_pasta_sincronizada(p)[0] for p in (dito, real)):
        raise Recusa("NUVEM")
    proibidas = os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.environ.get("RADAI_ARVORE_SINCRONIZADA")
    if any(radai_batch._destino_pode_receber_paciente(p) for p in (dito, real)) \
            or any(r and mesma_arvore(os.path.realpath(r), real) for r in proibidas):
        raise Recusa("DESTINO")


def _conjunto_atual(raiz):
    try:
        return _atual(raiz)["conjunto"]
    except Recusa:
        return ""


def _publicar(raiz, conjunto, camadas, esperado=None):
    import radai_archive
    alvo = os.path.join(raiz, "atual.json")
    # GUARDA: sem a trava, quem termina junto apagaria o conjunto que o outro acabou de renomear e ainda não apontou.
    with radai_archive._travar_indice(alvo):
        if esperado is not None and _conjunto_atual(raiz) != esperado:
            raise _Mudou()
        _insistir(os.rename, os.path.join(raiz, conjunto + ".parcial"), os.path.join(raiz, conjunto))
        novo = alvo + ".parcial"
        try:
            _escrever(novo, json.dumps(dict(formato=FORMATO, conjunto=conjunto, camadas=camadas)).encode("ascii"))
            _insistir(os.replace, novo, alvo)
        except OSError:
            # GUARDA: ninguém aponta para este conjunto; sem isto, ele ficaria ocupando o disco.
            _apagar(os.path.join(raiz, conjunto))
            raise
        for nome in os.listdir(raiz):
            velho = os.path.join(raiz, nome)
            parcial = nome.endswith(".parcial") and _CONJUNTO.fullmatch(nome[:-8])
            if parcial and time.time() - os.path.getmtime(velho) > PARCIAL_VELHO_S or _CONJUNTO.fullmatch(nome) and nome != conjunto:
                _apagar(velho)


MANTER = ("", "editadas", "tudo")
_DO_CONJUNTO = ("rotulo", "voxels", "traco", "traco_soma", "camada", "caixa", "mascara_lida", "alterada", "mascara_soma")


def _do_anterior(raiz, geo, conferir):
    """O conjunto publicado, pronto para receber mais: [(item, máscara em bits, traço)], o texto e os bytes do coração.

    None quando não há estudo, ele não se lê ou é de outras imagens."""
    try:
        atual = _atual(raiz)
        estudo = _abrir_conjunto(raiz, atual["conjunto"], atual["conjunto"], atual["camadas"], geo)
        fora = []
        for n in range(1, estudo.camadas + 1):
            conferir()
            camada = estudo.ler(n)
            for e in camada.estruturas:
                m = None if e["caixa"] is None else _bits(e["caixa"], camada.volume[e["caixa"]] == e["rotulo"])
                item = {k: v for k, v in e.items() if k not in _DO_CONJUNTO}
                if e["alterada"]:
                    # GUARDA: a soma antiga é o que diz que a máscara de agora vale mais que o traço.
                    item.update(editada=True, _soma=e["mascara_soma"])
                fora.append((item, m, camada.traco(e)))
            for r in camada.sem_nome:
                onde = np.nonzero(camada.volume == r)
                caixa = tuple(slice(int(v.min()), int(v.max()) + 1) for v in onde)
                m = _bits(caixa, camada.volume[caixa] == r)
                ml = round(len(onde[0]) * float(np.prod(geo["spacing"])) / 1000, 4)
                fora.append((dict(chave="", nome="Rotulo_%d_%d" % (n, r), cor=[255, 190, 64], origem="", descricao="", descricao_roi="",
                                  observacao="", tipo_rt="", achado=False, volume_ml=ml, editada=True, _soma=_soma(m) ^ 1), m, b""))
        return estudo.conjunto, fora, estudo.texto, estudo.ler_coracao()
    except Recusa as erro:
        # GUARDA: estudo de versão mais nova, ou disco que não respondeu, não é estudo vazio; começar do zero apagaria a edição.
        if erro.codigo == "VERSAO_NOVA":
            raise
        return None


def _somar(antes, novos, manter, trocar, editadas, tirar):
    """As estruturas do conjunto seguinte. A editada à mão só sai por outra edição."""
    editadas, tirar = {str(n).strip() for n in editadas}, set(tirar)
    ficam = [a for a in antes if (manter == "tudo" or a[0].get("editada")) and (a[0]["chave"] or a[0]["nome"]) not in tirar]
    fora = []
    for novo in novos:
        item = novo[0]
        mesmas = [a for a in ficam if item["chave"] and a[0]["chave"] == item["chave"] or a[0]["nome"].strip() == item["nome"].strip()]
        if item["nome"].strip() in editadas:
            item["editada"] = True
            for a in mesmas[:1]:
                item["chave"], item["origem"] = item["chave"] or a[0]["chave"], item["origem"] or a[0]["origem"]
        elif any(a[0].get("editada") for a in mesmas) or mesmas and not trocar:
            continue
        ficam = [a for a in ficam if not any(a is m for m in mesmas)]
        fora.append(novo)
    return ficam + fora


def gravar(pasta, uid, fontes, modos, regioes=(), faltou=(), coracao=None, achados=ACHADOS, tps=None, versao="",
           malhas=True, log=None, conferir=None, manter="", trocar=True, editadas=(), tirar=()):
    """Monta o estudo a partir de um ou mais RTSTRUCT da série e o publica; o anterior só sai depois do novo inteiro.

    `fontes`: [{"rt": caminho, "chaves": {chave do motor: ROIName}, "origem": {chave: tarefa}}]. `coracao`: caminho ou
    bytes do NIfTI do estudo cardíaco. `conferir` é chamada entre as etapas e cancela levantando exceção.
    `manter`: "" começa do zero; "editadas" conserva o que a pessoa editou; "tudo" soma ao que já está gravado.
    `trocar`: a estrutura que já existe dá lugar à nova; sem ele, só entra a que falta. `editadas`: os nomes que entram
    como editados à mão. `tirar`: chave, ou nome de quem não tem chave, das que saem.
    """
    if manter not in MANTER:
        raise ValueError("Modo de soma desconhecido.")
    for vez in range(3):
        try:
            return _gravar_uma_vez(pasta, uid, fontes, modos, regioes, faltou, coracao, achados, tps, versao, malhas, log, conferir,
                                   manter, trocar, editadas, tirar)
        except _Mudou:
            continue
    raise OSError("O estudo está sendo gravado por outro programa.")


def _gravar_uma_vez(pasta, uid, fontes, modos, regioes, faltou, coracao, achados, tps, versao, malhas, log, conferir,
                    manter, trocar, editadas, tirar):
    log = log or (lambda _t: None)
    conferir = conferir or (lambda: None)
    inicio, modos = time.time(), list(modos)
    if not modos or set(modos) - set(MODOS):
        raise ValueError("Modo de estudo desconhecido.")
    _recusar_destino(pasta)
    geo = serie(pasta, uid)
    raiz = base(pasta, uid)
    os.makedirs(raiz, exist_ok=True)
    conjunto = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
    parcial = os.path.join(raiz, conjunto + ".parcial")
    os.mkdir(parcial)
    try:
        novos, vazias, ignorados = [], [], {}
        esperado = _conjunto_atual(raiz) if manter else None
        anterior = _do_anterior(raiz, geo, conferir) if manter else None
        if anterior and anterior[0] != esperado:
            raise _Mudou()
        if anterior:
            texto = anterior[2]
            regioes = list(dict.fromkeys([*texto["regioes"], *regioes]))
            modos = [m for m in MODOS if m in {*texto["modos"], *modos}]
            coracao = coracao if coracao is not None else anterior[3] or None
        coracao_soma = 0 if coracao is None else _levar_coracao(coracao, geo["uid"], os.path.join(parcial, "coracao.nii.gz"))
        for fonte in fontes:
            for item, mascara, aneis, pulados in _estruturas(fonte, geo, achados, conferir):
                if pulados:
                    ignorados[item["nome"]] = ignorados.get(item["nome"], 0) + pulados
                    log("Aviso: %d contornos de %s ignorados, sem formato de anel fechado." % (pulados, item["nome"]))
                if not aneis:
                    vazias.append(item["nome"])
                    continue
                novos.append((item, mascara, empacotar(aneis, geo["spacing"])))
        todas = _somar(anterior[1] if anterior else [], novos, manter, trocar, editadas, tirar)
        itens, mascaras, tracos = ([t[k] for t in todas] for k in range(3))
        somas = [item.pop("_soma", None) for item in itens]
        if anterior:
            sairam = {item["origem"] for item in itens} | {item["chave"] for item in itens}
            deste = {str(f["tarefa"]) for f in faltou}
            faltou = [*(f for f in anterior[2]["faltou"] if f["tarefa"] not in deste | sairam), *faltou]
        del novos, todas
        if not itens:
            raise ValueError("Nenhuma estrutura com contorno.")
        n = len(itens)
        cruza = np.zeros((n, n), bool)
        for i in range(n):
            conferir()
            for j in range(i):
                cruza[i, j] = cruza[j, i] = _cruzam(mascaras[i], mascaras[j])
        ordem = {c: k for k, c in enumerate(PRINCIPAIS)}
        primeiros = sorted((i for i in range(n) if itens[i]["chave"] in ordem), key=lambda i: ordem[itens[i]["chave"]])
        camada = _camadas(cruza, [len(t) for t in tracos], primeiros)
        total = max(camada) + 1
        if total > MAX_CAMADAS or max(map(len, tracos)) >= MAX_TRACO:
            raise ValueError("Estruturas demais para o formato do estudo.")
        if tps is None:
            import engine
            tps = engine.tps_destino()
        h = geo["headers"][0]
        comum = dict(formato=FORMATO, tipo="estudo_anatomico", conjunto=conjunto, camada=0, camadas=total, serie=geo["uid"],
                     estudo=geo["study"], quadro=geo["frame"], modalidade=str(h.Modality), cortes=len(geo["headers"]),
                     cortes_soma=_soma_dos_cortes(geo), posicoes_mm=_posicoes(geo), tps=str(tps), regioes=list(regioes),
                     modos=modos, faltou=[dict(tarefa=str(f["tarefa"]), motivo=str(f["motivo"])) for f in faltou],
                     coracao_soma=coracao_soma, editadas=sum(bool(item.get("editada")) for item in itens), total=n, estruturas=[], programa=str(versao), gravado=time.strftime("%Y-%m-%dT%H:%M:%S"), aviso=AVISO)
        for c in range(total):
            conferir()
            volume, tabela, pacote, fim = np.zeros(_forma(geo), np.uint8), [], [], 0
            for i in (i for i in range(n) if camada[i] == c):
                m, rotulo, voxels = mascaras[i], len(tabela) + 1, 0
                if m is not None:
                    z, Z, y, Y, x, X = m[0]
                    x0 = x - x % 8
                    aberta = np.unpackbits(m[1], axis=2, count=X - x0).view(bool)
                    voxels = int(np.count_nonzero(aberta))
                    np.copyto(volume[z:Z, y:Y, x0:X], rotulo, where=aberta)
                tabela.append(dict(rotulo=rotulo, **itens[i], voxels=voxels, mascara_soma=somas[i] if somas[i] is not None else _soma(m) if m is not None else 0,
                                   traco=[fim, len(tracos[i])], traco_soma=zlib.crc32(tracos[i])))
                pacote.append(tracos[i])
                fim += len(tracos[i])
            _gravar_camada(os.path.join(parcial, _nome_da_camada(c + 1, total)), dict(comum, camada=c + 1, estruturas=tabela),
                           pacote, volume, geo)
        mudadas = {itens[i]["nome"] for i in range(n) if somas[i] is not None}
        del mascaras, volume, anterior
        estudo = _abrir_conjunto(raiz, conjunto + ".parcial", conjunto, total, geo)
        for c in range(1, total + 1):
            conferir()
            if any(e["alterada"] and e["nome"] not in mudadas for e in estudo.ler(c).estruturas):
                raise Recusa("INCOMPLETO", "a camada %d não voltou igual" % c)
        prontas, sem_malha = False, []
        if malhas:
            log(MONTANDO_O_3D)
            try:
                with open(gravar_malhas(estudo, conferir), "rb") as f:
                    sem_malha = [i["nome"] for i in _texto_das_malhas(f)[0]["sem_malha"]]
                prontas = True
                if sem_malha:
                    log("Aviso: sem malha no 3D: %s." % ", ".join(sem_malha))
            except (ValueError, MemoryError, OSError) as erro:
                # GUARDA: o 3D se refaz na abertura; falha nele não pode derrubar o estudo.
                log("Aviso: malhas do estudo não gravadas (%s)." % type(erro).__name__)
        ocupa = sum(os.path.getsize(os.path.join(parcial, a)) for a in os.listdir(parcial))
        conferir()
        _publicar(raiz, conjunto, total, esperado)
    except BaseException:
        _apagar(parcial)
        raise
    log("Estudo anatômico gravado: %d estruturas em %d camadas, %.1f MB." % (n, total, ocupa / 2 ** 20))
    return dict(conjunto=conjunto, camadas=total, estruturas=n, cortes=comum["cortes"], modalidade=comum["modalidade"],
                regioes=comum["regioes"], modos=modos, editadas=comum["editadas"], sem_contorno=vazias, sem_chave=[e["nome"] for e in itens if not e["chave"]],
                aneis_ignorados=ignorados, malhas=prontas, sem_malha=sem_malha, bytes=ocupa, secs=round(time.time() - inicio, 1))


def _levar_coracao(origem, uid, alvo):
    if not isinstance(origem, (bytes, bytearray)):
        with open(origem, "rb") as f:
            origem = f.read()
    try:
        bruto = gzip.decompress(origem)
        texto = json.loads(bruto[360:352 + struct.unpack("<i", bruto[352:356])[0]].rstrip(b"\0"))
        certo = texto["serie"] == uid
    except (OSError, EOFError, zlib.error, struct.error, ValueError, KeyError, TypeError) as erro:
        raise ValueError("Arquivo do estudo cardíaco danificado.") from erro
    if not certo:
        raise ValueError("O estudo cardíaco é de outra série.")
    _escrever(alvo, origem)
    return zlib.crc32(origem)




_DANOS = (gzip.BadGzipFile, EOFError, zlib.error, struct.error, KeyError, TypeError, IndexError, UnicodeError, OverflowError,
          RecursionError)
_NO_TEXTO = dict(conjunto=str, camada=int, camadas=int, serie=str, modalidade=str, cortes=int, cortes_soma=str, posicoes_mm=list,
                 tps=str, regioes=list, modos=list, faltou=list, coracao_soma=int, estruturas=list)
_NO_ITEM = dict(rotulo=int, chave=str, nome=str, cor=list, origem=str, descricao=str, descricao_roi=str, observacao=str,
                tipo_rt=str, achado=bool, volume_ml=float, voxels=int, mascara_soma=int, traco=list, traco_soma=int)


class _SemTabela(ValueError):
    """NIfTI inteiro, mas regravado por programa que joga fora as extensões ou troca o tipo do voxel."""


def _tipos(d, regra):
    return all(type(d[k]) is t or t is float and type(d[k]) is int for k, t in regra.items())


def _item_certo(e):
    return (_tipos(e, _NO_ITEM) and 1 <= e["rotulo"] <= MAX_ROTULOS and math.isfinite(e["volume_ml"])
            and len(e["cor"]) == 3 and all(type(v) is int and 0 <= v <= 255 for v in e["cor"])
            and len(e["traco"]) == 2 and all(type(v) is int and v >= 0 for v in e["traco"]))


def _exato(g, n):
    b = g.read(n)
    if len(b) != n:
        raise EOFError("arquivo curto")
    return b


def _cabecalho(g):
    """Cabeçalho NIfTI, JSON da camada e quantos bytes de extensão ainda faltam."""
    from nibabel.nifti1 import Nifti1Header
    b = _exato(g, 352)
    h = Nifti1Header(b[:348], endianness="<", check=False)
    falta = int(h["vox_offset"]) - 352
    if h["sizeof_hdr"] != 348 or h["magic"] != b"n+1" or h["dim"][0] != 3 or not 0 <= falta <= MAX_JSON + MAX_TRACO + 64:
        raise ValueError("cabeçalho")
    if falta < 16 or h["datatype"] != 2:
        raise _SemTabela(h)
    tamanho, codigo = struct.unpack("<2i", _exato(g, 8))
    if codigo != 6 or not 16 <= tamanho <= min(falta, MAX_JSON + 32):
        raise ValueError("extensão")
    texto = json.loads(_exato(g, tamanho - 8).rstrip(b"\0"))
    if type(texto["formato"]) is int and texto["formato"] > FORMATO:
        raise Recusa("VERSAO_NOVA")
    if texto["formato"] != FORMATO or texto["tipo"] != "estudo_anatomico" or not _tipos(texto, _NO_TEXTO) \
            or not all(map(_item_certo, texto["estruturas"])) \
            or len({e["rotulo"] for e in texto["estruturas"]}) != len(texto["estruturas"]):
        raise ValueError("tabela")
    return h, texto, falta - tamanho


def _recompor(g, h, caminho):
    """A camada salva em outro programa, com o cabeçalho e as extensões da cópia e os voxels de agora."""
    from nibabel.nifti1 import Nifti1Header
    from radai_contour_edit import MAX_VOXELS
    with gzip.open(caminho[:-len(".nii.gz")] + ".tabela.gz") as f:
        cabecalho = f.read(MAX_JSON + MAX_TRACO + 1024)
    certo, tipo, voxels = Nifti1Header(cabecalho[:348], endianness="<", check=False), h.get_data_dtype(), math.prod(h.get_data_shape())
    if h.get_data_shape() != certo.get_data_shape() or voxels > MAX_VOXELS or tipo.kind not in "iuf" \
            or h.get_slope_inter() not in ((None, None), (1, 0)) \
            or not _mesma_grade(h.get_best_affine(), certo.get_sform(), certo.get_data_shape()[::-1]):
        raise ValueError("camada regravada em outra grade")
    g.seek(int(h["vox_offset"]))
    dados = np.frombuffer(_exato(g, voxels * tipo.itemsize), tipo)
    if dados.min() < 0 or dados.max() > MAX_ROTULOS or (tipo.kind == "f" and (dados != np.rint(dados)).any()):
        raise ValueError("camada regravada com outros valores")
    return io.BytesIO(cabecalho + dados.astype(np.uint8).tobytes())


def _de_arquivo(caminho, acao):
    try:
        with _insistir(open, caminho, "rb") as f, gzip.GzipFile(fileobj=f) as g:
            try:
                return acao(g)
            except _SemTabela as erro:
                inteira = _recompor(g, erro.args[0], caminho)
            return acao(inteira)
    except (FileNotFoundError, *_DANOS) as erro:
        raise Recusa("INCOMPLETO", "%s: %s" % (os.path.basename(caminho), type(erro).__name__)) from erro
    except ValueError as erro:
        if isinstance(erro, Recusa):
            raise
        raise Recusa("INCOMPLETO", "%s: %s" % (os.path.basename(caminho), erro)) from erro


class Camada:
    """Uma camada aberta. `estruturas` são os itens da tabela, com `caixa` e `alterada` (máscara mudada em outro programa).

    Na alterada, `voxels` e `volume_ml` são os da máscara de agora, e o traço é o antigo. `sem_nome` são os rótulos pintados
    que não estão na tabela."""

    def __init__(self, volume, estruturas, tracos, esp, sem_nome=()):
        self.volume, self.estruturas, self._tracos, self._esp, self.sem_nome = volume, estruturas, tracos, esp, list(sem_nome)

    def mascara(self, item):
        from engine import MascaraCompacta
        caixa = item["caixa"]
        return MascaraCompacta(self.volume.shape, caixa, None if caixa is None else self.volume[caixa] == item["rotulo"])

    def traco(self, item):
        i, n = item["traco"]
        return self._tracos[i:i + n]

    def aneis(self, item):
        """[(corte, pontos (coluna, linha))]; `em_mm` leva ao paciente."""
        return desempacotar(self.traco(item), self._esp)


class Estudo:
    """Um conjunto conferido contra as imagens. `estruturas` traz a tabela de todas as camadas, sem abrir nenhuma.

    Nela, `alterada` é None até a camada ser lida: só os voxels dizem se a máscara mudou. `ler` a acerta, com o volume."""

    def __init__(self, raiz, pasta, conjunto, geo, textos):
        self.raiz, self.pasta, self.conjunto, self.geo, self.camadas = raiz, pasta, conjunto, geo, len(textos)
        self.texto = {k: v for k, v in textos[0].items() if k not in ("estruturas", "camada")}
        self.estruturas = [dict(e, camada=t["camada"], alterada=None) for t in textos for e in t["estruturas"]]
        coracao = os.path.join(pasta, "coracao.nii.gz")
        self.coracao = coracao if self.texto["coracao_soma"] and os.path.isfile(coracao) else ""

    def _se_refeito(self):
        # GUARDA: o conjunto velho sai arquivo por arquivo; a pasta pela metade é estudo refeito, e não estudo incompleto.
        if not self.pasta.endswith(".parcial") and _refeito(self.raiz, self.conjunto):
            raise Recusa("TROCADO") from None

    def ler_coracao(self):
        """Os bytes do estudo cardíaco, conferidos; vazio quando o caso não tem."""
        if not self.texto["coracao_soma"]:
            return b""
        try:
            with _insistir(open, os.path.join(self.pasta, "coracao.nii.gz"), "rb") as f:
                b = f.read()
        except FileNotFoundError:
            b = b""
        if zlib.crc32(b) != self.texto["coracao_soma"]:
            self._se_refeito()
            raise Recusa("INCOMPLETO", "coracao.nii.gz")
        return b

    def ler(self, n):
        """Abre a camada `n`, contada a partir de 1. Quem chama guarda uma por vez."""
        from scipy import ndimage
        forma = _forma(self.geo)

        def abrir_uma(g):
            _h, texto, falta = _cabecalho(g)
            tracos = b""
            while falta > 0:
                tamanho, codigo = struct.unpack("<2i", _exato(g, 8))
                if not 16 <= tamanho <= falta:
                    raise ValueError("extensão")
                conteudo = _exato(g, tamanho - 8)
                tracos = conteudo if codigo == 0 and not tracos else tracos
                falta -= tamanho
            bruto = _exato(g, int(np.prod(forma)))
            if g.read(1):
                raise ValueError("sobra")
            if texto["conjunto"] != self.conjunto or texto["camada"] != n:
                raise ValueError("conjunto")
            volume = np.frombuffer(bruto, np.uint8).reshape(forma)
            caixas = ndimage.find_objects(volume, max_label=MAX_ROTULOS)
            for e in texto["estruturas"]:
                e["camada"], e["caixa"] = n, caixas[e["rotulo"] - 1]
                ini, tam = e["traco"]
                if zlib.crc32(tracos[ini:ini + tam]) != e["traco_soma"]:
                    raise ValueError("traço")
                m = None if e["caixa"] is None else volume[e["caixa"]] == e["rotulo"]
                e["mascara_lida"] = 0 if m is None else _soma(_bits(e["caixa"], m))
                e["alterada"] = e["mascara_lida"] != e["mascara_soma"]
                if e["alterada"]:
                    e["voxels"] = 0 if m is None else int(np.count_nonzero(m))
                    e["volume_ml"] = round(e["voxels"] * float(np.prod(self.geo["spacing"])) / 1000, 4)
            nomes = {e["rotulo"] for e in texto["estruturas"]}
            return Camada(volume, texto["estruturas"], tracos, self.geo["spacing"],
                          [r for r, c in enumerate(caixas, 1) if c is not None and r not in nomes])
        try:
            camada = _de_arquivo(os.path.join(self.pasta, _nome_da_camada(n, self.camadas) + ".nii.gz"), abrir_uma)
        except Recusa:
            self._se_refeito()
            raise
        lidos = {e["rotulo"]: e for e in camada.estruturas}
        for e in self.estruturas:
            if e["camada"] == n:
                e.update({k: lidos[e["rotulo"]][k] for k in ("alterada", "voxels", "volume_ml", "mascara_lida")})
        return camada


def _refeito(raiz, conjunto):
    try:
        return _atual(raiz)["conjunto"] != conjunto
    except Recusa:
        return False


def _abrir_conjunto(raiz, pasta, conjunto, total, geo):
    pasta, textos = os.path.join(raiz, pasta), []
    for n in range(1, total + 1):
        h, texto, _ = _de_arquivo(os.path.join(pasta, _nome_da_camada(n, total) + ".nii.gz"), _cabecalho)
        try:
            if (texto["conjunto"], texto["camada"], texto["camadas"]) != (conjunto, n, total):
                raise Recusa("INCOMPLETO", "camadas de conjuntos diferentes")
            if texto["serie"] != geo["uid"] or tuple(h["dim"][3:0:-1].tolist()) != _forma(geo) \
                    or texto["cortes_soma"] != _soma_dos_cortes(geo) or texto["cortes"] != len(texto["posicoes_mm"]) \
                    or not np.allclose(texto["posicoes_mm"], _posicoes(geo), rtol=0, atol=.01):
                raise Recusa("IMAGENS_MUDARAM")
            if not _mesma_grade(RAS @ h.get_sform(), _afim(geo), _forma(geo)):
                raise Recusa("IMAGENS_MUDARAM", "geometria da camada")
        except (ValueError, *_DANOS) as erro:
            if isinstance(erro, Recusa):
                raise
            raise Recusa("INCOMPLETO", "tabela") from erro
        textos.append(texto)
    return Estudo(raiz, pasta, conjunto, geo, textos)


def abrir(pasta, uid, geo=None):
    """O estudo da série, já conferido contra as imagens; Recusa com o motivo quando não pode abrir.

    `geo` é a de `serie` ou a de `load_geometry`. As camadas vêm depois, uma por vez, por `Estudo.ler`.
    """
    from radai_contour_edit import EditError
    raiz = base(pasta, uid)
    atual = _atual(raiz)
    if geo is None:
        try:
            geo = serie(pasta, uid)
        except EditError as erro:
            raise Recusa("IMAGENS_MUDARAM", erro.code) from erro
    while True:
        try:
            return _abrir_conjunto(raiz, atual["conjunto"], atual["conjunto"], atual["camadas"], geo)
        except Recusa:
            # GUARDA: o estudo pode ser refeito entre a leitura do atual.json e a das camadas; aí vale o conjunto novo.
            novo = _atual(raiz)
            if novo["conjunto"] == atual["conjunto"]:
                raise
            atual = novo


def conferir(pasta, uid, geo=None, fundo=False):
    """Código da recusa (chave de MENSAGENS), ou vazio quando o estudo abre. `fundo` relê também os voxels e o coração."""
    try:
        estudo = abrir(pasta, uid, geo)
        for n in range(1, estudo.camadas + 1 if fundo else 1):
            estudo.ler(n)
        if fundo:
            estudo.ler_coracao()
    except Recusa as recusa:
        return recusa.codigo
    return ""


def resumo(pasta, uid, tabela=False):
    """O texto da camada 1, sem olhar as imagens; a tabela dela só com `tabela`. None quando não há estudo legível."""
    try:
        raiz = base(pasta, uid)
        atual = _atual(raiz)
        def da_camada(c):
            return _de_arquivo(os.path.join(raiz, atual["conjunto"], _nome_da_camada(c, atual["camadas"]) + ".nii.gz"), _cabecalho)[1]
        texto = da_camada(1)
        if "total" not in texto:
            texto["total"] = sum(len((texto if c == 1 else da_camada(c))["estruturas"]) for c in range(1, atual["camadas"] + 1))
    except (Recusa, OSError):
        return None
    return {k: v for k, v in texto.items() if k not in ("camada", "posicoes_mm") + (() if tabela else ("estruturas",))}




def _tetos(itens, total):
    """Teto de triângulos por estrutura: a pequena sai inteira e as grandes dividem o resto.

    Os vasos têm metade do caso, ou mais quando sobra; nos outros, `piso` guarda o mínimo de quem precisa de mais."""
    from radai_recon3d import teto_por_estrutura
    vasos, outros = ([t["pede"] for t in itens if t["vaso"] is v] for v in (True, False))
    do_vaso = teto_por_estrutura(vasos, max(total / 2, total - sum(outros)))
    total -= sum(min(p, do_vaso) for p in vasos)
    pisos = [min(t["piso"], t["pede"]) for t in itens]
    aperto = min(1, total / 2 / max(1, sum(p for p, t in zip(pisos, itens) if not t["vaso"])))
    presos = {}
    while True:
        soltos = [i for i, t in enumerate(itens) if not t["vaso"] and i not in presos]
        comum = teto_por_estrutura([itens[i]["pede"] for i in soltos], total - sum(presos.values()))
        novos = {i: pisos[i] * aperto for i in soltos if pisos[i] * aperto > comum}
        if not novos:
            return [do_vaso if t["vaso"] else presos.get(i, comum) for i, t in enumerate(itens)]
        presos.update(novos)


def _malha(aneis, geo, vaso, casca, teto):
    import radai_recon3d as recon
    esp = np.asarray(geo["spacing"], float)
    corte = [np.column_stack([q * [esp[2], esp[1]], np.full(len(q), z * esp[0])]) for z, q in aneis]
    niveis = np.arange(len(geo["headers"])) * esp[0]
    v, f = recon.malha_da_estrutura(corte, niveis, teto_triangulos=teto, face_externa=casca, **(VASO if vaso else {}))[:2]
    if len(f):
        return v, f
    # GUARDA: peça menor que a célula some inteira do 3D; a célula acompanha o lado menor dela.
    lado = min(float(np.ptp(p[:, :2], axis=0).min()) for p in corte)
    return recon.malha_da_estrutura(corte, niveis, passo_mm=max(lado / 6, .05), suavizar_mm=0, teto_triangulos=teto)[:2]


def _malha_da_mascara(mascara, esp, teto):
    import radai_recon3d as recon
    if mascara.caixa is None:
        return np.zeros((0, 3)), np.zeros((0, 3), int)
    m = mascara.recorte(mascara.caixa)
    v, f = recon.malha_de_rotulo(m, esp, teto_triangulos=teto)[:2]
    if not len(f):
        v, f = recon.malha_de_rotulo(m, esp, teto_triangulos=teto, passos_mm=(min(esp) / 2, 1., 2.), suavizar_mm=0)[:2]
    return v + np.array([s.start for s in mascara.caixa][::-1]) * esp[::-1], f


def _casca(partes, geo):
    """Superfície lisa em volta do hemisfério: a máscara fechada em `FECHAR_CASCA_MM` e sem furo por dentro."""
    from scipy import ndimage
    import radai_recon3d as recon
    esp = np.asarray(geo["spacing"], float)
    folga = np.ceil(2 * FECHAR_CASCA_MM / esp).astype(int)
    lo = np.min([[s.start for s in c] for c, _m in partes], 0) - folga
    hi = np.max([[s.stop for s in c] for c, _m in partes], 0) + folga
    m = np.zeros(hi - lo, bool)
    for caixa, sub in partes:
        m[tuple(slice(s.start - a, s.stop - a) for s, a in zip(caixa, lo))] |= sub
    d = ndimage.distance_transform_edt(~m, sampling=esp) <= FECHAR_CASCA_MM
    m = ndimage.binary_fill_holes(ndimage.distance_transform_edt(d, sampling=esp) > FECHAR_CASCA_MM)
    return recon.malha_de_rotulo(m, esp, geo["origin"] + geo["direction"] @ (lo * esp)[::-1], geo["direction"],
                                 teto_triangulos=PISO_TRIANGULOS, passos_mm=(2., 3., 4.), suavizar_mm=2.)[:2]


def gravar_malhas(estudo, conferir=None, reaproveitar=True):
    """Escreve malhas.bin do conjunto e devolve o caminho. Descartável: `malhas_prontas` diz se precisa refazer."""
    import engine
    import radai_recon3d as recon
    conferir = conferir or (lambda: None)
    geo, esp = estudo.geo, np.asarray(estudo.geo["spacing"], float)
    lados, donas = {c: [] for c in CASCAS}, {c: [] for c in CASCAS}
    guardadas, itens = _malhas_guardadas(estudo) if reaproveitar else {}, []

    def guardada(e):
        velha = guardadas.get((e["camada"], e["rotulo"]))
        return velha[1:] if velha and velha[0] == e["mascara_lida"] else None
    for n in range(1, estudo.camadas + 1):
        conferir()
        camada = estudo.ler(n)
        for e in camada.estruturas:
            for lado, chaves in CASCAS.items():
                if e["chave"] in chaves and e["caixa"] is not None:
                    lados[lado].append((e["caixa"], camada.volume[e["caixa"]] == e["rotulo"]))
                    donas[lado].append(e)
            pronta = guardada(e)
            if pronta:
                itens.append(dict(e=e, pronta=pronta, vaso=False, casca=False, pede=len(pronta[1]), piso=len(pronta[1])))
                continue
            quem = e["chave"] or e["nome"]
            vaso, casca = recon.e_vaso(quem), recon.e_casca(quem)
            por_corte = {}
            for z, q in camada.aneis(e):
                por_corte.setdefault(z, []).append(q * [esp[2], esp[1]])
            niveis = sorted(por_corte.items())
            area = recon._area_lateral(niveis, esp[0])
            faces = RENDE * recon.K_TRIANGULOS_POR_AREA * area
            passo = VASO["passo_mm"] if vaso else recon._passo_da_forma(recon._tamanho_tipico(niveis))
            if casca or engine.familia_de(quem.lower()) == "musculo":
                piso = PISO_TRIANGULOS
            else:
                # GUARDA: com a célula maior que um quarto da espessura, a peça fina e larga (gradil, escápula) some em parte.
                piso = faces / max(1000 * e["volume_ml"] / max(area, 1.), 1.) ** 2
            itens.append(dict(e=e, traco=camada.traco(e), mascara=camada.mascara(e) if e["alterada"] else None, vaso=vaso,
                              casca=casca, pede=faces / passo ** 2, piso=piso))
        del camada
    cascas = [(lado, *(guardadas[0, lado][1:] if (0, lado) in guardadas and all(map(guardada, donas[lado])) else _casca(partes, geo)))
              for lado, partes in lados.items() if partes]
    prontas = [None] * len(itens)
    livre = TETO_TRIANGULOS - sum(len(f) for _l, _v, f in cascas)

    def fazer(i, teto):
        conferir()
        t = itens[i]
        if "pronta" in t:
            prontas[i] = t["pronta"]
            return
        if t["mascara"] is not None:
            v, f = _malha_da_mascara(t["mascara"], esp, teto)
        else:
            v, f = _malha(desempacotar(t["traco"], esp), geo, t["vaso"], t["casca"], teto)
        prontas[i] = (geo["origin"] + v @ geo["direction"].T).astype("<f4"), f.astype("<u4")

    tetos = [max(t / RENDE, 500) for t in _tetos(itens, livre)]
    for i, teto in enumerate(tetos):
        fazer(i, teto)
    # GUARDA: a conta pela área é estimativa; o navegador recusa a cena inteira quando a soma passa do limite dele.
    while sum(len(p[1]) for p in prontas) > livre:
        # GUARDA: a guardada não encolhe; quando as novas não bastam para caber, refaz tudo sem ela.
        novas = [k for k, t in enumerate(itens) if "pronta" not in t and len(prontas[k][1]) > 500]
        if guardadas and not novas:
            return gravar_malhas(estudo, conferir, reaproveitar=False)
        i = max(novas or range(len(itens)), key=lambda k: len(prontas[k][1]))
        # GUARDA: parte sempre do menor entre o pedido e o que saiu; assim cada volta encolhe e o laço acaba.
        tetos[i] = min(tetos[i], len(prontas[i][1])) / 3
        if tetos[i] < 50:
            raise ValueError("malhas grandes demais para o 3D")
        fazer(i, tetos[i])
    lista, sem_malha, v0, t0, partes = [], [], 0, 0, []
    for quem, (v, f) in (
            [({k: t["e"][k] for k in ("chave", "nome", "camada", "rotulo", "mascara_lida")}, p) for t, p in zip(itens, prontas)]
            + [(dict(chave=lado, nome=lado, camada=0, rotulo=0, mascara_lida=0), (v.astype("<f4"), f.astype("<u4")))
               for lado, v, f in cascas]):
        if not len(f):
            sem_malha.append(quem)
            continue
        lo, hi = v.min(0).astype(float), v.max(0).astype(float)
        lista.append(dict(quem, v0=v0, nv=len(v), t0=t0, nt=len(f),
                          **{k: np.round(p, 2).tolist() for k, p in (("min", lo), ("max", hi), ("centro", (lo + hi) / 2))}))
        partes.append((v, f))
        v0, t0 = v0 + len(v), t0 + len(f)
    dados = [v.tobytes() for v, _f in partes] + [f.tobytes() for _v, f in partes]
    texto = dict(formato=FORMATO, conjunto=estudo.conjunto, itens=lista, sem_malha=sem_malha)
    soma = _soma_do_texto(texto)
    for d in dados:
        soma = zlib.crc32(d, soma)
    texto = json.dumps(dict(texto, soma=soma), ensure_ascii=True).encode("ascii")
    # GUARDA: o navegador só abre número de 4 bytes em posição múltipla de 4.
    texto += b" " * (-len(texto) % 4)
    alvo = os.path.join(estudo.pasta, "malhas.bin")
    parcial = "%s.%s.parcial" % (alvo, secrets.token_hex(4))
    try:
        _escrever(parcial, ASSINATURA, struct.pack("<I", len(texto)), texto, *dados)
        _insistir(os.replace, parcial, alvo)
    finally:
        if os.path.exists(parcial):
            os.remove(parcial)
    return alvo


def _malhas_guardadas(estudo):
    """{(camada, rótulo): (máscara lida, vértices, triângulos)} do malhas.bin deste conjunto; a casca entra por (0, nome)."""
    try:
        texto, v, f = ler_malhas(os.path.join(estudo.pasta, "malhas.bin"))
        if (texto["formato"], texto["conjunto"]) != (FORMATO, estudo.conjunto):
            return {}
        return {(i["camada"], i["rotulo"] or i["chave"]): (i["mascara_lida"], v[i["v0"]:i["v0"] + i["nv"]], f[i["t0"]:i["t0"] + i["nt"]])
                for i in texto["itens"]}
    except (OSError, ValueError, *_DANOS):
        return {}


def _soma_do_texto(texto):
    return zlib.crc32(json.dumps({k: v for k, v in texto.items() if k != "soma"}, sort_keys=True).encode("ascii"))


def _texto_das_malhas(f):
    """O texto de malhas.bin, já conferido com os dados; o arquivo fica no começo dos vértices."""
    if f.read(4) != ASSINATURA:
        raise ValueError("assinatura")
    tamanho = struct.unpack("<I", _exato(f, 4))[0]
    if tamanho > MAX_JSON:
        raise ValueError("tamanho")
    texto = json.loads(_exato(f, tamanho))
    nv, nt = sum(i["nv"] for i in texto["itens"]), sum(i["nt"] for i in texto["itens"])
    if os.fstat(f.fileno()).st_size != 8 + tamanho + 12 * (nv + nt):
        raise ValueError("tamanho")
    soma = _soma_do_texto(texto)
    while b := f.read(1 << 20):
        soma = zlib.crc32(b, soma)
    if soma != texto["soma"]:
        raise ValueError("soma")
    f.seek(8 + tamanho)
    return texto, nv, nt


def malhas_prontas(estudo):
    """Caminho de malhas.bin quando serve a este conjunto e às máscaras já lidas dele; vazio pede `gravar_malhas`."""
    alvo = os.path.join(estudo.pasta, "malhas.bin")
    try:
        with open(alvo, "rb") as f:
            texto = _texto_das_malhas(f)[0]
        feitas = {(i["camada"], i["rotulo"]): i["mascara_lida"] for i in texto["itens"] + texto["sem_malha"]}
        serve = (texto["formato"], texto["conjunto"]) == (FORMATO, estudo.conjunto) and all(
            feitas[e["camada"], e["rotulo"]] == e["mascara_lida"] for e in estudo.estruturas if e["alterada"] is not None)
        return alvo if serve else ""
    except (OSError, ValueError, *_DANOS):
        return ""


def lista_das_malhas(caminho):
    """O texto de malhas.bin, sem reler os dados; quem chama já passou por `malhas_prontas`."""
    with open(caminho, "rb") as f:
        if f.read(4) != ASSINATURA:
            raise ValueError("assinatura")
        tamanho = struct.unpack("<I", _exato(f, 4))[0]
        if tamanho > MAX_JSON:
            raise ValueError("tamanho")
        return dict(json.loads(_exato(f, tamanho)), inicio=8 + tamanho)


def partes_das_malhas(caminho, texto, quais):
    """Os bytes das estruturas pedidas, uma atrás da outra: vértices e triângulos de cada uma."""
    itens, base = texto["itens"], texto["inicio"]
    nv = sum(i["nv"] for i in itens)
    with open(caminho, "rb") as f:
        fora = []
        for n in quais:
            i = itens[n]
            for onde, quantos in ((base + 12 * i["v0"], i["nv"]), (base + 12 * (nv + i["t0"]), i["nt"])):
                f.seek(onde)
                fora.append(_exato(f, 12 * quantos))
        return b"".join(fora)


def ler_malhas(caminho):
    """(texto, vértices em mm LPS, triângulos). Os índices de cada item contam a partir do `v0` dele."""
    with open(caminho, "rb") as f:
        texto, nv, nt = _texto_das_malhas(f)
        return (texto, np.frombuffer(_exato(f, 12 * nv), "<f4").reshape(-1, 3),
                np.frombuffer(_exato(f, 12 * nt), "<u4").reshape(-1, 3))
