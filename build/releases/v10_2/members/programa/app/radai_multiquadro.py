# -*- coding: utf-8 -*-
"""Lê a série de TC ou RM que vem com todos os cortes num arquivo só e grava um arquivo por corte."""
import os
import re
import shutil
import tempfile
import threading
import time

FRASE_ABRIR = (u"Esta série vem num arquivo só. Abra no DicomBridge para "
               u"separar os cortes.")

MR, CT = "1.2.840.10008.5.1.4.1.1.4", "1.2.840.10008.5.1.4.1.1.2"
CLASSE_DE_SAIDA = {MR: MR, MR + ".1": MR, MR + ".3": MR, MR + ".4": MR,
                   CT: CT, CT + ".1": CT, CT + ".2": CT}
_CLASSE_PET = ("1.2.840.10008.5.1.4.1.1.128",
               "1.2.840.10008.5.1.4.1.1.130")
_CLASSE_ULTRASSOM = "1.2.840.10008.5.1.4.1.1.3"
_CLASSE_ANGIO = "1.2.840.10008.5.1.4.1.1.12"
_CLASSE_CAPTURA = "1.2.840.10008.5.1.4.1.1.7"
SEM_IMAGEM = frozenset(("RTSTRUCT", "RTPLAN", "RTDOSE", "RTRECORD", "SR", "KO",
                        "PR", "REG", "SEG", "RWV", "FID", "DOC"))

PREFIXO = "mq_"
TETO_DESCRICAO = 51
TETO_SEPARACOES = 32
USO_RECENTE_S = 6 * 3600
FOLGA_NO_DISCO = 1024 ** 3

_IMPLICITA, _EXPLICITA = "1.2.840.10008.1.2", "1.2.840.10008.1.2.1"
_FIXO, _POR_QUADRO, _PIXEL = 0x52009229, 0x52009230, 0x7FE00010

NAO_VOLUME = (u"a conversão PARA: isto não é um volume de cortes de TC ou RM, "
              u"e a posição de cada imagem no paciente não se conhece.")
EXPORTAR = (u"a conversão PARA: sem isso, um corte chegaria ao TPS fora do "
            u"lugar. Exporte a série de novo no aparelho, com um arquivo por "
            u"corte.")
COPIAR = (u"a conversão PARA: faltaria corte no TPS. Copie ou exporte a série "
          u"de novo da origem.")
RECUSAS = {
    "ultrassom": (u"Ultrassom com várias imagens num arquivo só.", NAO_VOLUME),
    "angiografia": (u"Angiografia com várias imagens num arquivo só.", NAO_VOLUME),
    "captura": (u"Captura de tela com várias imagens num arquivo só.", NAO_VOLUME),
    "pet": (u"PET com todos os cortes num arquivo só: esta versão separa TC e RM.",
            u"a conversão PARA. Exporte a série de novo no aparelho, com um "
            u"arquivo por corte."),
    "outro": (u"Arquivo com vários quadros, sem a posição de cada um no paciente.",
              NAO_VOLUME),
    "posicao": (u"O quadro %d não traz a posição no paciente.", EXPORTAR),
    "orientacao": (u"O quadro %d não traz a orientação no paciente.", EXPORTAR),
    "espacamento": (u"O quadro %d não traz o tamanho do pixel.", EXPORTAR),
    "descritos": (u"O arquivo declara %d quadros e descreve %d.", EXPORTAR),
    "imagem": (u"O arquivo declara %d quadros e traz a imagem de %d.", COPIAR),
    "truncado": (u"O arquivo acaba antes do fim da imagem.", COPIAR),
    "partes": (u"Esta série foi dividida em partes, e faltam partes na pasta.", COPIAR),
    "espaco": (u"Não há espaço no disco para separar os cortes.",
               u"a conversão PARA. Libere espaço no disco desta estação e leia a "
               u"pasta de novo."),
    "conflito": (u"Conflito de UID: arquivos diferentes usam o mesmo identificador de "
                 u"instância. Exporte as séries novamente na origem.", COPIAR),
    "leitura": (u"Não consegui separar os cortes deste arquivo.", COPIAR),
    "inteiro": (u"Esta série vem num arquivo só, e os cortes ainda não foram separados.",
                u"a conversão PARA: leia a pasta de novo no DicomBridge."),
}
ALERTA_REESCALA = u"A reescala muda de um corte para outro."
DETALHE_REESCALA = u"slope de %s a %s"
FAZ_REESCALA = (u"a conversão guarda em cada corte a reescala que o aparelho "
                u"gravou. O TPS pode ignorar a reescala em RM, e então o brilho "
                u"muda de um corte para outro")
CAMPO_QUADROS = u"Quadros no arquivo"
CAMPO_ORIGEM = u"Origem dos cortes"
TEXTO_ORIGEM = u"%d quadros num arquivo só, volume %d de %d"
FRASES = ((FRASE_ABRIR, ALERTA_REESCALA, DETALHE_REESCALA, FAZ_REESCALA,
           CAMPO_QUADROS, CAMPO_ORIGEM, TEXTO_ORIGEM)
          + tuple(dict.fromkeys(t for par in RECUSAS.values() for t in par)))

_TRAVA = threading.Lock()
_PRONTAS = {}


class NaoSepara(Exception):
    def __init__(self, motivo, *numeros):
        Exception.__init__(self, motivo)
        self.motivo, self.numeros = motivo, numeros


def _primeiro_que_ha(*valores):
    return next((v for v in valores if v is not None), None)


def _numero(v, padrao=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return padrao


def quadros_do_cabecalho(ds):
    """Quantos quadros o arquivo tem, ou 0 quando ele já é um corte comum."""
    if (str(ds.get("Modality") or "").upper() in SEM_IMAGEM
            or not ds.get("Rows") or not ds.get("Columns")):
        return 0
    n = int(_numero(ds.get("NumberOfFrames"), 1) or 1)
    return max(n, 1) if n > 1 or _POR_QUADRO in ds or _FIXO in ds else 0


def parte_do_cabecalho(ds):
    """(objeto, número, total) quando o arquivo é uma parte de um objeto dividido."""
    uid = str(ds.get("ConcatenationUID") or "")
    return (uid, int(_numero(ds.get("InConcatenationNumber"), 0) or 0),
            int(_numero(ds.get("InConcatenationTotalNumber"), 0) or 0)) if uid else None


def quadros_num_arquivo_so(serie, piso=1):
    """Total de quadros, quando sem os arquivos únicos a série não chega ao mínimo de cortes."""
    arqs = serie.get("arquivos") or ()
    unicos = [int(a["quadros"]) for a in arqs if int(a.get("quadros") or 0) > 1]
    return sum(unicos) if unicos and len(arqs) - len(unicos) < max(1, piso) else 0


def contar_quadros(registro, ds):
    """Soma no registro da série os arquivos que trazem vários quadros e os quadros deles."""
    try:
        n = int(getattr(ds, "NumberOfFrames", None) or 1)
    except (TypeError, ValueError):
        n = 1
    if n > 1 and str(getattr(ds, "Modality", None) or "").upper() not in SEM_IMAGEM:
        registro["unicos"] = registro.get("unicos", 0) + 1
        registro["quadros"] = registro.get("quadros", 0) + n


def so_arquivo_unico(cortes, registro, piso):
    unicos = int(registro.get("unicos") or 0)
    return bool(unicos) and cortes - unicos < max(1, piso)


def recusa_da_serie(serie):
    if not any(a.get("quadros") for a in serie.get("arquivos") or ()):
        return None
    motivo, numeros = serie.get("nao_separa") or ("inteiro", ())
    titulo, faz = RECUSAS[motivo]
    return (titulo % tuple(numeros) if numeros else titulo), faz




def _item(grupos, sequencia):
    for g in grupos:
        itens = g.get(sequencia) if g is not None else None
        if itens:
            return itens[0]
    return None


def _valor(grupos, sequencia, campo):
    i = _item(grupos, sequencia)
    v = i.get(campo) if i is not None else None
    return None if v is None or v == "" else v


def _vetor(v, n):
    try:
        r = [float(x) for x in v]
    except (TypeError, ValueError):
        return None
    return r if len(r) == n and all(x == x and abs(x) < 1e9 for x in r) else None


_POSICIONAIS = frozenset((0x00209056, 0x00209057, 0x00200032, 0x00200037, 0x00209128,
                          0x00189074, 0x00189151, 0x00209153, 0x00200013, 0x00209301))


class _Quadro(object):
    __slots__ = ("fonte", "indice", "grupos", "pos", "iop", "ps", "forte", "fraco",
                 "altura")


def _tipo(grupos):
    for seq in ("MRImageFrameTypeSequence", "CTImageFrameTypeSequence"):
        i = _item(grupos, seq)
        if i is not None and i.get("FrameType"):
            v = i.FrameType
            v = [v] if isinstance(v, str) else list(v)
            return tuple(str(x) for x in v), str(i.get("ComplexImageComponent") or "")
    return (), ""


def _ler_quadros(fonte):
    ds, n = fonte["ds"], fonte["n"]
    comum = (ds.get("SharedFunctionalGroupsSequence") or [None])[0]
    cada = list(ds.get("PerFrameFunctionalGroupsSequence") or ())
    if len(cada) != n and not (n == 1 and not cada):
        raise NaoSepara("descritos", n, len(cada))
    dims = [(k, int(d.DimensionIndexPointer))
            for k, d in enumerate(ds.get("DimensionIndexSequence") or ())
            if d.get("DimensionIndexPointer") is not None
            and int(d.DimensionIndexPointer) not in _POSICIONAIS]
    fora = []
    for i in range(n):
        g = (cada[i] if cada else None, comum)
        raiz = (ds,) if n == 1 else ()
        q = _Quadro()
        q.fonte, q.indice, q.grupos = fonte, i, g
        q.pos = _valor(g, "PlanePositionSequence", "ImagePositionPatient")
        if q.pos is None and raiz:
            q.pos = ds.get("ImagePositionPatient")
        q.iop = _valor(g, "PlaneOrientationSequence", "ImageOrientationPatient")
        if q.iop is None:
            q.iop = ds.get("ImageOrientationPatient")
        q.ps = _valor(g, "PixelMeasuresSequence", "PixelSpacing")
        if q.ps is None:
            q.ps = ds.get("PixelSpacing")
        from radai_dicom import _iop_valida
        if _vetor(q.pos, 3) is None:
            raise NaoSepara("posicao", i + 1)
        if _vetor(q.iop, 6) is None or not _iop_valida(_vetor(q.iop, 6)):
            raise NaoSepara("orientacao", i + 1)
        if _vetor(q.ps, 2) is None or min(_vetor(q.ps, 2)) <= 0:
            raise NaoSepara("espacamento", i + 1)
        direcao = _valor(g, "MRDiffusionSequence", "DiffusionGradientDirectionSequence")
        direcao = direcao[0].get("DiffusionGradientOrientation") if direcao else None
        q.forte = {
            "pilha": str(_valor(g, "FrameContentSequence", "StackID") or ""),
            "tipo": _tipo(g),
            "eco": _numero(_valor(g, "MREchoSequence", "EffectiveEchoTime")),
            "b": _numero(_valor(g, "MRDiffusionSequence", "DiffusionBValue")),
            "dir": _vetor(direcao, 3)}
        indices = _valor(g, "FrameContentSequence", "DimensionIndexValues")
        indices = [indices] if isinstance(indices, int) else list(indices or ())
        q.fraco = {
            "tempo": _numero(_valor(g, "FrameContentSequence", "TemporalPositionIndex")),
            "fase": _numero(_primeiro_que_ha(
                _valor(g, "CardiacSynchronizationSequence", "NominalPercentageOfCardiacPhase"),
                _valor(g, "CardiacSynchronizationSequence", "NominalCardiacTriggerDelayTime"))),
            "fase resp": _numero(_valor(g, "RespiratorySynchronizationSequence",
                                        "NominalPercentageOfRespiratoryPhase")),
            "TI": _numero(_primeiro(_valor(g, "MRModifierSequence", "InversionTimes"))),
            "flip": _numero(_valor(g, "MRTimingAndRelatedParametersSequence", "FlipAngle")),
            "TR": _numero(_valor(g, "MRTimingAndRelatedParametersSequence",
                                 "RepetitionTime")),
            "grupo": tuple(int(indices[k]) for k, _p in dims if k < len(indices))}
        fora.append(q)
    return fora


def _primeiro(v):
    if v is None or isinstance(v, (str, int, float)):
        return v
    try:
        return v[0]
    except (TypeError, IndexError):
        return v




def _faixas(valores, tolerancia):
    """Número da faixa de cada valor, em ordem crescente; sem valor fica None."""
    postos, faixa, anterior = {}, 0, None
    for v in sorted(set(x for x in valores if x is not None)):
        if anterior is None or v - anterior > tolerancia:
            faixa += 1
        postos[v] = faixa
        anterior = v
    return [postos.get(v) for v in valores]


def _iguais_perto(vetores, tolerancia):
    """Número do primeiro vetor igual, por ordem de chegada; sem vetor fica None."""
    vistos, saida = [], []
    for v in vetores:
        if v is None:
            saida.append(None)
            continue
        for k, r in enumerate(vistos):
            if all(abs(a - b) <= tolerancia for a, b in zip(v, r)):
                break
        else:
            k = len(vistos)
            vistos.append(v)
        saida.append(k + 1)
    return saida


def _plano(iop):
    r, c = iop[:3], iop[3:]
    n = [abs(r[1] * c[2] - r[2] * c[1]), abs(r[2] * c[0] - r[0] * c[2]),
         abs(r[0] * c[1] - r[1] * c[0])]
    return ("sagital", "coronal", "axial")[n.index(max(n))]


def _alturas(quadros):
    for q in quadros:
        r, c = _vetor(q.iop, 6)[:3], _vetor(q.iop, 6)[3:]
        p = _vetor(q.pos, 3)
        q.altura = (p[0] * (r[1] * c[2] - r[2] * c[1]) + p[1] * (r[2] * c[0] - r[0] * c[2])
                    + p[2] * (r[0] * c[1] - r[1] * c[0]))


def _repeticao(quadros):
    conta = {}
    for f in _faixas([q.altura for q in quadros], 0.01):
        conta[f] = conta.get(f, 0) + 1
    return max(conta.values()), sum(n - 1 for n in conta.values())


_TOLERANCIA_FRACA = {"tempo": 0, "fase": 0.01, "fase resp": 0.01, "TI": 0.5, "flip": 0.01,
                     "TR": 0.5}


def _partir(quadros, dims, rotulos):
    # GUARDA: tempo, fase e hora podem mudar a cada corte de um volume só; eles
    # separam apenas quadros que ocupam a mesma posição.
    vezes, sobra = _repeticao(quadros)
    if not sobra or not dims:
        return [(quadros, rotulos)]
    dim, resto = dims[0], dims[1:]
    if dim == "grupo":
        valores = [q.fraco[dim] for q in quadros]
        ordem = dict((v, k + 1) for k, v in enumerate(sorted(set(valores))))
        faixas = [ordem[v] for v in valores]
    else:
        faixas = _faixas([q.fraco[dim] for q in quadros], _TOLERANCIA_FRACA[dim])
    partes = {}
    for q, f in zip(quadros, faixas):
        partes.setdefault(f, []).append(q)
    if (1 < len(partes) <= vezes and None not in partes
            and sum(_repeticao(p)[1] for p in partes.values()) < sobra):
        return [v for f, p in partes.items()
                for v in _partir(p, resto, dict(rotulos, **{dim: f}))]
    return _partir(quadros, resto, rotulos)


def _volumes(quadros):
    _alturas(quadros)
    iops = _iguais_perto([_vetor(q.iop, 6) for q in quadros], 1e-3)
    grades = _iguais_perto([_vetor(q.ps, 2) for q in quadros], 1e-4)
    ecos = _faixas([q.forte["eco"] for q in quadros], 0.01)
    bs = _faixas([q.forte["b"] for q in quadros], 1.0)
    direcoes = [None] * len(quadros)
    for b in set(bs):
        com = [k for k, x in enumerate(bs) if x == b]
        for k, d in zip(com, _iguais_perto([quadros[k].forte["dir"] for k in com], 1e-3)):
            direcoes[k] = d
    pilhas = _ordem_de_chegada([q.forte["pilha"] for q in quadros])
    tipos = [q.forte["tipo"] for q in quadros]
    grupos = {}
    for k, q in enumerate(quadros):
        chave = (iops[k], pilhas[k], tipos[k], ecos[k], bs[k], direcoes[k], grades[k])
        grupos.setdefault(chave, []).append(k)
    fora = []
    for chave, ks in grupos.items():
        iop, pilha, tipo, eco, _b, direcao, grade = chave
        rot = {"iop": iop, "pilha": pilha, "tipo": tipo, "eco": eco,
               "b": quadros[ks[0]].forte["b"], "dir": direcao, "grade": grade,
               "plano": _plano(_vetor(quadros[ks[0]].iop, 6))}
        fora += _partir([quadros[k] for k in ks],
                        ("tempo", "fase", "fase resp", "TI", "flip", "TR", "grupo"), rot)
    chegada = dict((id(q), k) for k, q in enumerate(quadros))
    fora.sort(key=lambda v: chegada[id(v[0][0])])
    return [(qs, sufixo) for (qs, _r), sufixo in zip(fora, _sufixos([r for _q, r in fora]))]


def _ordem_de_chegada(valores):
    ordem = {}
    return [ordem.setdefault(v, len(ordem) + 1) for v in valores]


def _nomes_de_tipo(tipos):
    """O pedaço do tipo de imagem que muda de um volume para outro."""
    linhas = [tuple(t[0]) + ("",) * (6 - len(t[0])) + (t[1],) for t in tipos]
    mudam = [k for k in range(7) if len(set(l[k] for l in linhas)) > 1]
    nomes = [" ".join(l[k] for k in mudam if l[k]) for l in linhas]
    nomes = [_ascii(n)[:20].strip() for n in nomes]
    if len(set(nomes)) < len(set(tipos)):
        nomes = [str(n) for n in _ordem_de_chegada(tipos)]
    return nomes


def _ascii(t):
    import unicodedata
    return unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode("ascii")


def _sufixos(rotulos):
    n = len(rotulos)
    if n < 2:
        return [u""] * n
    planos = {}
    for r in rotulos:
        planos.setdefault(r["plano"], []).append(r["iop"])
    textos = {
        "plano": [r["plano"] + (" %d" % (sorted(set(planos[r["plano"]])).index(r["iop"]) + 1)
                                if len(set(planos[r["plano"]])) > 1 else "") for r in rotulos],
        "pilha": ["pilha %d" % r["pilha"] for r in rotulos],
        "tipo": [("tipo " + t) if t else "" for t in _nomes_de_tipo([r["tipo"] for r in rotulos])],
        "eco": ["eco %d" % r["eco"] if r["eco"] else "" for r in rotulos],
        "b": ["b %.0f" % r["b"] if r["b"] is not None else "" for r in rotulos],
        "dir": ["dir %d" % r["dir"] if r["dir"] else "" for r in rotulos]}
    ordem = ["plano", "pilha", "tipo", "eco", "b", "dir"]
    for dim in ("tempo", "fase", "fase resp", "TI", "flip", "TR", "grupo"):
        textos[dim] = ["%s %d" % (dim, r[dim]) if r.get(dim) else "" for r in rotulos]
        ordem.append(dim)
    textos["grade"] = ["grade %d" % r["grade"] for r in rotulos]
    ordem.append("grade")
    partes, distintos = [()] * n, 1
    for dim in ordem:
        mais = [p + ((t,) if t else ()) for p, t in zip(partes, textos[dim])]
        if len(set(mais)) > distintos:
            partes, distintos = mais, len(set(mais))
    saida = [u" ".join(p) for p in partes]
    if distintos < n:
        saida = [(u"%s volume %d" % (s, k + 1)).strip() for k, s in enumerate(saida)]
    return saida


def _descricao(base, sufixo):
    if not sufixo:
        return base
    base = str(base or "")[:max(0, TETO_DESCRICAO - len(sufixo) - 1)].strip()
    return (base + u" " + sufixo).strip()[-TETO_DESCRICAO:]




_FORA = ("NumberOfFrames", "SharedFunctionalGroupsSequence",
         "PerFrameFunctionalGroupsSequence", "DimensionOrganizationSequence",
         "DimensionIndexSequence", "DimensionOrganizationType", "FrameIncrementPointer",
         "ConcatenationUID", "SOPInstanceUIDOfConcatenationSource",
         "InConcatenationNumber", "InConcatenationTotalNumber",
         "ConcatenationFrameOffsetNumber", "RepresentativeFrameNumber",
         "ExtendedOffsetTable", "ExtendedOffsetTableLengths", "SmallestImagePixelValue",
         "LargestImagePixelValue", "SmallestPixelValueInSeries",
         "LargestPixelValueInSeries", "IconImageSequence", "PixelPresentation",
         "VolumetricProperties", "VolumeBasedCalculationTechnique",
         "ComplexImageComponent", "AcquisitionContrast", "NumberOfTemporalPositions",
         "ReferencedImageEvidenceSequence", "SourceImageEvidenceSequence",
         "ReferencedPresentationStateSequence", "DataPointRows", "DataPointColumns")

_COPIAS = (
    ("PixelMeasuresSequence", ("SliceThickness", "SpacingBetweenSlices")),
    ("PixelValueTransformationSequence", ("RescaleIntercept", "RescaleSlope", "RescaleType")),
    ("FrameVOILUTSequence", ("WindowCenter", "WindowWidth",
                             "WindowCenterWidthExplanation", "VOILUTFunction")),
    ("FrameContentSequence", (("FrameAcquisitionNumber", "AcquisitionNumber"),
                              ("FrameComments", "ImageComments"),
                              ("TemporalPositionIndex", "TemporalPositionIdentifier"))),
    ("CardiacSynchronizationSequence", (("NominalCardiacTriggerDelayTime", "TriggerTime"),)),
)
_COPIAS_MR = (
    ("MREchoSequence", (("EffectiveEchoTime", "EchoTime"),)),
    ("MRTimingAndRelatedParametersSequence", ("RepetitionTime", "FlipAngle",
                                              "EchoTrainLength")),
    ("MRModifierSequence", (("InversionTimes", "InversionTime"),)),
    ("MRAveragesSequence", ("NumberOfAverages",)),
    ("MRImagingModifierSequence", ("PixelBandwidth",
                                   ("TransmitterFrequency", "ImagingFrequency"))),
    ("MRReceiveCoilSequence", ("ReceiveCoilName",)),
    ("MRTransmitCoilSequence", ("TransmitCoilName",)),
    ("MRFOVGeometrySequence", ("PercentSampling", "PercentPhaseFieldOfView")),
    ("MRDiffusionSequence", ("DiffusionBValue",)),
)
_COPIAS_CT = (
    ("CTXRayDetailsSequence", ("KVP", "FilterType", "FocalSpots")),
    ("CTExposureSequence", (("ExposureTimeInms", "ExposureTime"),
                            ("XRayTubeCurrentInmA", "XRayTubeCurrent"),
                            ("ExposureInmAs", "Exposure"), "CTDIvol",
                            "ExposureModulationType")),
    ("CTReconstructionSequence", ("ConvolutionKernel", "ConvolutionKernelGroup",
                                  "ReconstructionDiameter")),
    ("CTAcquisitionDetailsSequence", ("GantryDetectorTilt", "TableHeight",
                                      "RotationDirection", "DataCollectionDiameter",
                                      "RevolutionTime", "SingleCollimationWidth",
                                      "TotalCollimationWidth")),
    ("CTTableDynamicsSequence", ("TableSpeed", "TableFeedPerRotation", "SpiralPitchFactor")),
    ("CTGeometrySequence", ("DistanceSourceToDetector",)),
)
_DA_LISTA = ("SeriesDescription", "Modality", "SeriesNumber", "SeriesDate", "StudyDate",
             "PatientID", "PatientName", "SpecificCharacterSet", "SliceThickness",
             "FrameOfReferenceUID", "Rows", "Columns", "RescaleSlope", "RescaleIntercept",
             "PatientPosition", "SamplesPerPixel", "PhotometricInterpretation", "SOPClassUID",
             "ConversionType", "SliceLocation", "SpacingBetweenSlices", "BurnedInAnnotation")
_VAZIOS_DO_ESTUDO = ("PatientName", "PatientID", "PatientBirthDate", "PatientSex", "StudyDate",
                     "StudyTime", "StudyID", "AccessionNumber", "ReferringPhysicianName",
                     "Manufacturer", "SeriesNumber")
_VAZIOS = {MR: ("ScanningSequence", "SequenceVariant", "ScanOptions", "MRAcquisitionType",
                "EchoTime", "EchoTrainLength"),
           CT: ("KVP",)}
_SEQUENCIA = {"SPIN": ["SE"], "GRADIENT": ["GR"], "BOTH": ["SE", "GR"]}


def _por(ds, campo, valor):
    from pydicom.datadict import dictionary_VR
    if valor is None or valor == "":
        return
    if dictionary_VR(campo) == "IS" and not isinstance(valor, str):
        v = _numero(valor)
        if v is None:
            return
        valor = int(round(v))
    setattr(ds, campo, valor)


def _copiar(ds, grupos, tabela):
    for seq, campos in tabela:
        i = _item(grupos, seq)
        if i is None:
            continue
        for c in campos:
            de, para = c if isinstance(c, tuple) else (c, c)
            if i.get(de) not in (None, ""):
                _por(ds, para, i.get(de))


def _cabecalho_base(ds, classe):
    from pydicom.dataset import Dataset
    from pydicom.tag import Tag
    from pydicom.datadict import tag_for_keyword
    fora = set(Tag(tag_for_keyword(c)) for c in _FORA)
    base = Dataset()
    for tag in ds.keys():
        if (tag not in fora and tag.element != 0 and tag.group not in (0x7FE0, 0xFFFC)
                and not 0x6000 <= tag.group <= 0x60FF):
            base[tag] = ds.get_item(tag)
    # GUARDA: elemento ainda cru seria regravado com a ordem de bytes da origem.
    for _e in base.iterall():
        pass
    # GUARDA: atribuir a um campo que já existe muda o elemento no lugar, e ele é o
    # mesmo do cabeçalho de origem.
    del base.SOPClassUID
    base.SOPClassUID = classe
    if classe == MR:
        _por(base, "ImagedNucleus", ds.get("ResonantNucleus"))
        seq = list(_SEQUENCIA.get(str(ds.get("EchoPulseSequence") or ""), ()))
        if seq and str(ds.get("EchoPlanarPulseSequence") or "") == "YES":
            seq.append("EP")
        if seq and "ScanningSequence" not in base:
            base.ScanningSequence = seq
    comum = list(ds.get("SharedFunctionalGroupsSequence") or ())[:1]
    _copiar(base, comum, _COPIAS)
    _copiar(base, comum, _COPIAS_MR if classe == MR else _COPIAS_CT)
    for campo in _VAZIOS_DO_ESTUDO + _VAZIOS[classe]:
        if campo not in base:
            setattr(base, campo, None)
    return base


def _cabecalho_do_corte(q, base, classe):
    """Só os campos que mudam de um corte para outro; o resto vem de `base`."""
    from pydicom.dataset import Dataset
    ds = Dataset()
    g = q.grupos
    ds.ImagePositionPatient = q.pos
    ds.ImageOrientationPatient = q.iop
    ds.PixelSpacing = q.ps
    _copiar(ds, g[:1], _COPIAS)
    _copiar(ds, g[:1], _COPIAS_MR if classe == MR else _COPIAS_CT)
    if classe == MR:
        if (_valor(g, "MRModifierSequence", "InversionRecovery") == "YES"
                and base.get("ScanningSequence")):
            v = base.ScanningSequence
            ds.ScanningSequence = ([v] if isinstance(v, str) else list(v)) + ["IR"]
        fase = _valor(g, "MRFOVGeometrySequence", "InPlanePhaseEncodingDirection")
        if fase in ("ROW", "COLUMN"):
            ds.InPlanePhaseEncodingDirection = "COL" if fase == "COLUMN" else "ROW"
        if q.forte["dir"]:
            ds.DiffusionGradientOrientation = q.forte["dir"]
    reais = [i for gg in g if gg is not None for i in gg.get("RealWorldValueMappingSequence") or ()]
    if reais:
        ds.RealWorldValueMappingSequence = reais
    if q.forte["tipo"][0]:
        ds.ImageType = list(q.forte["tipo"][0])
    quando = re.match(r"^(\d{8})(\d{2,6}(?:\.\d{1,6})?)?",
                      str(_valor(g, "FrameContentSequence", "FrameAcquisitionDateTime") or ""))
    if quando:
        ds.AcquisitionDate = quando.group(1)
        if quando.group(2):
            ds.AcquisitionTime = quando.group(2)
    return ds




def _quadros_da_imagem(fonte, parar):
    """Entrega (bytes, ajustes do cabeçalho) de um quadro por vez, na ordem do arquivo."""
    import pydicom
    from radai_dicom import _VRS_DO_PIXEL, _bytes_esperados, verificar_leitura
    ds, n, caminho = fonte["ds"], fonte["n"], fonte["caminho"]
    sintaxe = str(ds.file_meta.get("TransferSyntaxUID") or _IMPLICITA)
    if sintaxe in (_IMPLICITA, _EXPLICITA):
        total = _bytes_esperados(ds)
        if not total or total % n:
            raise NaoSepara("leitura")
        tamanho = total // n
        with open(caminho, "rb") as f:
            f.seek(fonte["pixel"])
            cab = f.read(12)
            explicita = cab[4:6] in _VRS_DO_PIXEL and cab[6:8] == b"\x00\x00"
            comp = int.from_bytes(cab[8:12] if explicita else cab[4:8], "little")
            tem = comp // tamanho
            if cab[:4] != b"\xe0\x7f\x10\x00" or tem != n:
                raise NaoSepara("imagem", n, tem)
            f.seek(fonte["pixel"] + (12 if explicita else 8))
            for _k in range(n):
                verificar_leitura(parar)
                dados = f.read(tamanho)
                if len(dados) != tamanho:
                    raise NaoSepara("truncado")
                yield dados, {}
        return
    from pydicom.pixels import get_decoder
    inteiro = pydicom.dcmread(caminho, force=True)
    decodifica = get_decoder(sintaxe)
    k = 0
    for arr, props in decodifica.iter_array(inteiro, raw=True):
        verificar_leitura(parar)
        k += 1
        if k > n:
            break
        if arr.dtype.byteorder == ">":
            arr = arr.astype(arr.dtype.newbyteorder("<"))
        ajustes = {"BitsAllocated": arr.dtype.itemsize * 8,
                   "PhotometricInterpretation": str(props["photometric_interpretation"])}
        if arr.ndim == 3:
            ajustes["PlanarConfiguration"] = 0
        yield arr.tobytes(), ajustes
    if k != n:
        raise NaoSepara("imagem", n, k)




def _abrir(arq):
    import pydicom
    import radai_dicom
    with open(arq["caminho"], "rb") as f:
        ds = pydicom.dcmread(f, stop_before_pixels=True, force=True)
        fim = f.tell()
    n = int(_numero(ds.get("NumberOfFrames"), 1) or 1)
    classe = CLASSE_DE_SAIDA.get(str(ds.get("SOPClassUID") or ""))
    if classe is None:
        raise NaoSepara(_motivo_da_classe(str(ds.get("SOPClassUID") or "")))
    if _POR_QUADRO not in ds and _FIXO not in ds:
        raise NaoSepara("outro")
    if int(ds.get("BitsAllocated") or 0) not in (8, 16, 32):
        raise NaoSepara("leitura")
    if arq.get("pixel") == radai_dicom.PIXEL_TRUNCADO:
        raise NaoSepara("truncado")
    if arq.get("pixel") == radai_dicom.PIXEL_AUSENTE:
        raise NaoSepara("imagem", n, 0)
    return {"caminho": arq["caminho"], "ds": ds, "n": n, "pixel": fim, "classe": classe,
            "sop": str(ds.get("SOPInstanceUID") or arq.get("sop") or "")}


def _motivo_da_classe(classe):
    def e(raiz):
        return classe == raiz or classe.startswith(raiz + ".")
    if e(_CLASSE_ULTRASSOM):
        return "ultrassom"
    if e(_CLASSE_ANGIO) or classe.startswith("1.2.840.10008.5.1.4.1.1.13.1"):
        return "angiografia"
    if e(_CLASSE_CAPTURA):
        return "captura"
    return "pet" if any(e(c) for c in _CLASSE_PET) else "outro"


def _uid(*partes):
    from pydicom.uid import generate_uid
    return str(generate_uid(entropy_srcs=[u"radai-multiquadro-1"] + [str(p) for p in partes]))


def _conferir_espaco(fontes, pasta):
    from radai_dicom import _bytes_esperados
    precisa = sum(int((_bytes_esperados(f["ds"]) or 0) * 1.1) for f in fontes)
    if shutil.disk_usage(pasta).free < precisa + FOLGA_NO_DISCO:
        raise NaoSepara("espaco")


def _gravar(fontes, pasta, parar):
    """Grava um arquivo por quadro e devolve uma série por volume."""
    from radai_dicom import verificar_leitura
    quadros = []
    for f in fontes:
        verificar_leitura(parar)
        quadros += _ler_quadros(f)
    if len(set((f["classe"], f["ds"].Rows, f["ds"].Columns) for f in fontes)) > 1:
        raise NaoSepara("leitura")
    _conferir_espaco(fontes, pasta)
    volumes, destino = [], {}
    for v, (qs, sufixo) in enumerate(_volumes(quadros)):
        subindo = sorted(range(len(qs)), key=lambda k: (qs[k].altura, k))
        if qs[subindo[0]].altura != qs[0].altura and qs[subindo[-1]].altura == qs[0].altura:
            subindo = sorted(range(len(qs)), key=lambda k: (-qs[k].altura, k))
        serie = _uid("serie", *["%s/%d" % (q.fonte["sop"], q.indice + 1) for q in qs])
        nomes = []
        for ordem, k in enumerate(subindo):
            nome = os.path.join("v%03d" % (v + 1), "IM%05d.dcm" % (ordem + 1))
            destino[id(qs[k])] = (nome, serie, ordem + 1, sufixo)
            nomes.append(nome)
        os.makedirs(os.path.join(pasta, "v%03d" % (v + 1)))
        volumes.append((nomes, serie))
    por_fonte = {}
    for q in quadros:
        por_fonte.setdefault(id(q.fonte), []).append(q)
    lidas = {}
    for f in fontes:
        modelo = _Modelo(f)
        # GUARDA: a imagem vem primeiro no zip; só assim a contagem final dela é conferida.
        for (dados, ajustes), q in zip(_quadros_da_imagem(f, parar), por_fonte[id(f)]):
            nome, serie, numero, sufixo = destino[id(q)]
            modelo.gravar(q, dados, ajustes, os.path.join(pasta, nome), serie, numero,
                          sufixo, lidas)
    return [lidas[serie] for _nomes, serie in volumes]


class _Modelo(object):
    """Cabeçalho comum já codificado: cada corte codifica só o que é dele."""

    def __init__(self, fonte):
        from pydicom.charset import convert_encodings
        from pydicom.filewriter import correct_ambiguous_vr
        self.fonte = fonte
        self.base = correct_ambiguous_vr(_cabecalho_base(fonte["ds"], fonte["classe"]), True)
        self.letras = convert_encodings(self.base.get("SpecificCharacterSet") or "ISO_IR 6")
        self.pronto = self._codificar(self.base)
        self.da_lista = [self.base[c] for c in _DA_LISTA if c in self.base]

    def _codificar(self, ds):
        from pydicom.filebase import DicomBytesIO
        from pydicom.filewriter import write_data_element
        fora = {}
        for elemento in ds:
            f = DicomBytesIO()
            f.is_little_endian, f.is_implicit_VR = True, False
            write_data_element(f, elemento, self.letras)
            fora[int(elemento.tag)] = f.getvalue()
        return fora

    def gravar(self, q, dados, ajustes, caminho, serie, numero, sufixo, lidas):
        from pydicom.dataset import Dataset, FileMetaDataset
        from pydicom.filebase import DicomBytesIO
        from pydicom.filewriter import correct_ambiguous_vr, write_file_meta_info
        import radai_dicom
        f = self.fonte
        ds = _cabecalho_do_corte(q, self.base, f["classe"])
        ds.SeriesInstanceUID = serie
        ds.SOPInstanceUID = _uid("corte", f["sop"], q.indice + 1)
        ds.InstanceNumber = numero
        if sufixo:
            ds.SeriesDescription = _descricao(self.base.get("SeriesDescription"), sufixo)
        origem = Dataset()
        origem.ReferencedSOPClassUID = f["ds"].SOPClassUID
        origem.ReferencedSOPInstanceUID = f["sop"]
        origem.ReferencedFrameNumber = q.indice + 1
        ds.SourceImageSequence = [origem]
        ds.PixelRepresentation = self.base.PixelRepresentation
        for campo, valor in ajustes.items():
            setattr(ds, campo, valor)
        ds = correct_ambiguous_vr(ds, True)
        partes = dict(self.pronto)
        partes.update(self._codificar(ds))
        ds.file_meta = FileMetaDataset()
        ds.file_meta.MediaStorageSOPClassUID = f["classe"]
        ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID
        ds.file_meta.TransferSyntaxUID = _EXPLICITA
        inicio = DicomBytesIO()
        write_file_meta_info(inicio, ds.file_meta, enforce_standard=True)
        dados += b"\0" if len(dados) % 2 else b""
        bits = ds.get("BitsAllocated") or self.base.BitsAllocated
        with open(caminho, "wb") as saida:
            saida.write(b"\0" * 128 + b"DICM" + inicio.getvalue())
            saida.write(b"".join(partes[tag] for tag in sorted(partes)))
            saida.write(b"\xe0\x7f\x10\x00" + (b"OB" if bits == 8 else b"OW") + b"\0\0"
                        + len(dados).to_bytes(4, "little"))
            saida.write(dados)
        for elemento in self.da_lista:
            if elemento.tag not in ds:
                ds[elemento.tag] = elemento
        radai_dicom._registrar_corte(ds, caminho, u"", lidas)




def _chave(arqs):
    fora = []
    for a in arqs:
        st = os.stat(a["caminho"])
        fora.append((os.path.normcase(os.path.abspath(a["caminho"])), st.st_size,
                     st.st_mtime_ns))
    return tuple(sorted(fora))


def _parada(pasta):
    try:
        return time.time() - os.stat(pasta).st_mtime > USO_RECENTE_S
    except OSError:
        return True


def _guardada(chave):
    with _TRAVA:
        pronta = _PRONTAS.get(chave)
    if pronta is None:
        return None
    pasta, series = pronta
    if all(os.path.exists(a["caminho"]) for s in series for a in s["arquivos"]):
        try:
            os.utime(pasta)
            return series
        except OSError:
            pass
    with _TRAVA:
        _PRONTAS.pop(chave, None)
    return None


def esquecer():
    with _TRAVA:
        pastas = [p for p, _s in _PRONTAS.values()]
        _PRONTAS.clear()
    import radai_bridge_entrada
    for p in pastas:
        radai_bridge_entrada.apagar_separacao(p)


def _separar_unidade(arqs, parar):
    """Séries comuns, uma por volume, de arquivos que formam um objeto só."""
    import radai_bridge_entrada as entrada
    import radai_dicom
    from radai_leitura_ativa import lendo_chave
    chave = _chave(arqs)
    with lendo_chave(("multiquadro", chave), parar):
        pronta = _guardada(chave)
        if pronta is not None:
            return pronta
        fontes = [_abrir(a) for a in arqs]
        fontes.sort(key=lambda f: (int(f["ds"].get("ConcatenationFrameOffsetNumber") or 0),
                                   int(_numero(f["ds"].get("InstanceNumber"), 0) or 0), f["sop"]))
        pasta = entrada.nova_separacao(PREFIXO)
        try:
            lidas = _gravar(fontes, pasta, parar)
            total = sum(f["n"] for f in fontes)
            series = []
            for v, s in enumerate(lidas):
                radai_dicom._fechar({s["uid"]: s}, [])
                s["separada"] = {"quadros": total, "volume": v + 1, "volumes": len(lidas)}
                series.append(s)
        except BaseException:
            entrada.apagar_separacao(pasta)
            raise
        with _TRAVA:
            _PRONTAS[chave] = (pasta, series)
            # GUARDA: a pasta recém-usada fica mesmo acima do teto; ela está na lista
            # aberta, e a conversão ainda vai ler os cortes dela.
            velhas = [_PRONTAS.pop(k) for k in list(_PRONTAS)[:-TETO_SEPARACOES]
                      if _parada(_PRONTAS[k][0])]
        for p, _s in velhas:
            entrada.apagar_separacao(p)
        return series


def _unidades(arqs):
    """Arquivos que formam um objeto: partes de uma concatenação, ou um quadro por arquivo."""
    soltos, partes, unidades = [], {}, []
    for a in arqs:
        if a.get("parte"):
            uid, numero, total = a["parte"]
            if uid not in partes:
                partes[uid] = {"arqs": [], "numeros": set(), "total": 0}
                unidades.append(("parte", uid))
            p = partes[uid]
            p["arqs"].append(a)
            p["numeros"].add(numero)
            p["total"] = max(p["total"], total)
        elif a["quadros"] > 1 or a["sop_classe"] not in CLASSE_DE_SAIDA:
            unidades.append(("arquivo", [a]))
        else:
            if not soltos:
                unidades.append(("soltos", soltos))
            soltos.append(a)
    fora = []
    for tipo, u in unidades:
        if tipo != "parte":
            fora.append((tipo, u, False))
            continue
        p = partes[u]
        falta = p["numeros"] != set(range(1, (p["total"] or len(p["arqs"])) + 1))
        fora.append((tipo, p["arqs"], falta))
    return fora


def _sem_repetidos(arqs):
    from radai_bridge_uids import _iguais
    vistos, conflito = {}, set()
    for a in arqs:
        outro = vistos.setdefault(a["sop"] or a["caminho"], a)
        if outro is not a and not _iguais(outro["caminho"], a["caminho"]):
            conflito.add(a["sop"])
    return ([a for s, a in vistos.items() if s not in conflito],
            [a for a in arqs if a["sop"] in conflito])


def separar_serie(serie, parar=None, completa=True):
    """A série no lugar dela e, para cada volume do arquivo único, uma série comum.

    Com `completa=False` só sai o que não depende de arquivo que ainda não foi lido.
    """
    import radai_dicom
    unicos = [a for a in serie["arquivos"] if a.get("quadros")]
    if not unicos:
        return [serie]
    comuns = [a for a in serie["arquivos"] if not a.get("quadros")]
    fora, recusados, motivo = [], [], None
    if comuns:
        s = dict(serie, arquivos=comuns)
        radai_dicom._fechar({s["uid"]: s}, [])
        fora.append(s)
    unicos, conflito = _sem_repetidos(unicos)
    if conflito:
        recusados, motivo = list(conflito), ("conflito", ())
    for tipo, arqs, falta in _unidades(unicos):
        radai_dicom.verificar_leitura(parar)
        if not completa and tipo != "arquivo":
            continue
        try:
            if falta:
                raise NaoSepara("partes")
            fora += [dict(s, arquivos=list(s["arquivos"])) for s in _separar_unidade(arqs, parar)]
        except InterruptedError:
            raise
        except NaoSepara as e:
            recusados += arqs
            motivo = motivo or (e.motivo, e.numeros)
        except Exception:
            radai_dicom.verificar_leitura(parar)
            recusados += arqs
            motivo = motivo or ("leitura", ())
    if recusados and completa:
        s = dict(serie, arquivos=recusados, nao_separa=motivo)
        if comuns:
            s["uid"] = _uid("recusada", serie["uid"])
        radai_dicom._fechar({s["uid"]: s}, [])
        fora.append(s)
    return fora


def separar_varredura(r, parar=None):
    if not any(a.get("quadros") for s in r["series"] for a in s["arquivos"]):
        return r
    return dict(r, series=[x for s in r["series"] for x in separar_serie(s, parar)])
