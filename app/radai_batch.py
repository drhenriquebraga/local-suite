# -*- coding: utf-8 -*-
import json
import os
import re
import shutil
import tempfile
import threading
import time
import zipfile
from datetime import datetime

import radai_menu
import radai_pulso
from radai_archive import itens_da_precarga, precarga as _pre_carga
import radai_web
from radai_dicom import nome_de_pessoa as _nome_de_pessoa
from radai_fontes_v9 import CORACAO_COMPLETO
from radai_memory_history import phase as _memory_phase

VERSAO_LOTE = "1.0"

_TRAVA = threading.Lock()
_EXECUCOES = {}
_JOB = {"rodando": False, "cancelar": False, "pausar": False,
        "total": 0, "feitas": 0,
        "atual": "", "etapa": "", "comecou": "", "terminou": "",
        "resultados": [], "erro": "",
        "serie_desde": 0.0, "parte": ""}


_EXTRAIDOS = {}

_NAO_E_IMAGEM = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".ico", ".pdf",
                 ".html", ".htm", ".txt", ".xml", ".log", ".dll", ".ocx",
                 ".exe", ".lic", ".manifest", ".ini", ".cfg", ".zip", ".chm",
                 ".css", ".js"}


def _destino_pode_receber_paciente(destino):
    alvo = os.path.abspath(str(destino))
    raiz = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    if _dentro(alvo, raiz):
        return (u"Não extraio exame para dentro da pasta do programa (%s). "
                u"Escolha uma pasta de trabalho fora dela." % raiz)
    sincronizada = os.environ.get("RADAI_ARVORE_SINCRONIZADA", "")
    if sincronizada and _dentro(alvo, os.path.abspath(sincronizada)):
        return (u"Não extraio exame para dentro de %s: essa árvore sincroniza "
                u"com a nuvem, e o exame iria junto." % os.path.abspath(sincronizada))
    return ""


def _dentro(alvo, pasta):
    return alvo == pasta or alvo.startswith(pasta + os.sep)


def preparar_zip(caminho, destino=None):
    caminho = str(caminho)
    if not os.path.isfile(caminho):
        return "", u"Não achei o arquivo %s." % caminho

    fora = _NAO_E_IMAGEM
    chave, estavel = None, None
    if destino is None:
        try:
            st = os.stat(caminho)
            chave = (os.path.abspath(caminho), int(st.st_mtime), st.st_size)
            import radai_archive as _arq
            estavel = _arq.pasta_da_extracao_do_zip(caminho) or None
        except Exception:
            chave, estavel = None, None
        if chave in _EXTRAIDOS and os.path.isdir(_EXTRAIDOS[chave]):
            return _EXTRAIDOS[chave], ""
        if estavel and os.path.isdir(estavel) and os.listdir(estavel):
            _EXTRAIDOS[chave] = estavel
            return estavel, ""

    base = destino or estavel or tempfile.mkdtemp(prefix="radai_portal_")
    if base is estavel:
        os.makedirs(base, exist_ok=True)
    erro = _destino_pode_receber_paciente(base)
    if erro:
        return "", erro
    try:
        with zipfile.ZipFile(caminho) as z:
            n = 0
            imagens = [i for i in z.infolist() if not i.is_dir()
                       and os.path.splitext(i.filename)[1].lower() not in fora]
            os.makedirs(base, exist_ok=True)
            livre = shutil.disk_usage(base).free
            if sum(i.file_size for i in imagens) > livre - 256 * 1024 ** 2:
                return "", (u"Pouco espaço em %s: %s GB livres. A cópia de trabalho e o temporário do modelo precisam de disco."
                            % (os.path.splitdrive(os.path.abspath(base))[0] + os.sep, ("%.1f" % (livre / 1e9)).replace(".", ",")))
            for info in imagens:
                alvo = os.path.abspath(os.path.join(base, info.filename))
                if not alvo.startswith(os.path.abspath(base) + os.sep):
                    continue
                z.extract(info, base)
                n += 1
    except zipfile.BadZipFile:
        return "", u"O arquivo não é um .zip válido."
    except Exception as e:
        if destino is None:
            # GUARDA: uma extração pela metade seria reaproveitada como exame completo na próxima abertura.
            shutil.rmtree(base, ignore_errors=True)
        return "", u"Não consegui extrair: %s" % e
    if not n:
        return "", u"O .zip não tem nenhum arquivo que possa ser imagem."
    if chave is not None:
        _EXTRAIDOS[chave] = base
    return base, ""


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


PASTAS_DE_SISTEMA = frozenset((
    "windows", "program files", "program files (x86)", "programdata",
    "$recycle.bin", "system volume information", "recovery",
    "msocache", "perflogs", "appdata", "site-packages", "__pycache__",
    ".git", "node_modules",
))

TETO_ARQUIVOS = 200_000

_TAGS = ["SeriesInstanceUID", "Modality", "PatientID", "PatientName",
         "SeriesDate", "SeriesTime",
         "StudyDate", "NumberOfSeriesRelatedInstances",
         "SeriesDescription", "SeriesNumber", "SliceThickness",
         "ConvolutionKernel", "StudyInstanceUID", "ImagePositionPatient",
         "ImageOrientationPatient", "NumberOfFrames",
         "NominalPercentageOfRespiratoryPhase", "ImageType"]


def _cabecalho(fonte):
    import pydicom
    if isinstance(fonte, str):
        try:
            import radai_dicom
            vale, _porque = radai_dicom.vale_abrir(fonte)
            if not vale:
                return None
        except Exception:
            pass
    try:
        return pydicom.dcmread(fonte, stop_before_pixels=True, force=True,
                               specific_tags=_TAGS)
    except Exception:
        return None


def _juntar(achados, ds, pasta, zip_="", modalidades=("CT",)):
    if ds is None:
        return False
    mod = str(getattr(ds, "Modality", "")).upper()
    if mod not in modalidades:
        return False
    uid = str(getattr(ds, "SeriesInstanceUID", "") or "")
    if not uid:
        return False
    k = getattr(ds, "ConvolutionKernel", "")
    if isinstance(k, (list, tuple)):
        k = k[0] if k else ""
    s = achados.setdefault(uid, {
        "uid": uid, "pasta": pasta, "zip": zip_, "cortes": 0,
        "modalidade": mod,
        "posicao_paciente": str(getattr(ds, "PatientPosition", "") or ""),
        "pid": str(getattr(ds, "PatientID", "") or ""),
        "nome": _nome_de_pessoa(getattr(ds, "PatientName", None)),
        "date": str(getattr(ds, "SeriesDate", "")
                    or getattr(ds, "StudyDate", "") or ""),
        "hora": str(getattr(ds, "SeriesTime", "") or "")[:6],
        "desc": str(getattr(ds, "SeriesDescription", "") or "")[:60],
        "numero": _num(getattr(ds, "SeriesNumber", None)),
        "espessura_mm": _num(getattr(ds, "SliceThickness", None)),
        "kernel": str(k or "")[:20],
        "estudo": str(getattr(ds, "StudyInstanceUID", "") or ""),
        "_zs": set(), "axial": _e_axial(ds)})
    if "fase_cabecalho" not in s:
        from radai_lung_4d import fase_do_cabecalho
        s["fase_cabecalho"] = fase_do_cabecalho(ds)
        import radai_triage
        s["tipo_imagem"] = radai_triage.tipo_da_imagem(ds)
    s["cortes"] += 1
    import radai_multiquadro
    radai_multiquadro.contar_quadros(s, ds)
    try:
        declarado = int(getattr(ds, "NumberOfSeriesRelatedInstances", 0) or 0)
        if declarado > 0:
            s["instancias_esperadas"] = max(s.get("instancias_esperadas", 0), declarado)
    except (ValueError, TypeError):
        pass
    try:
        s["_zs"].add(_posicao_na_normal(ds))
    except Exception:
        pass
    return True


def _posicao_na_normal(ds):
    p = [float(v) for v in getattr(ds, "ImagePositionPatient")]
    try:
        o = [float(v) for v in getattr(ds, "ImageOrientationPatient")]
    except Exception:
        o = []
    if len(o) != 6 or len(p) != 3:
        return round(p[2], 3)
    r, c = o[:3], o[3:]
    n = (r[1] * c[2] - r[2] * c[1],
         r[2] * c[0] - r[0] * c[2],
         r[0] * c[1] - r[1] * c[0])
    norma = (n[0] ** 2 + n[1] ** 2 + n[2] ** 2) ** 0.5
    if norma < 1e-6:
        return round(p[2], 3)
    return round((p[0] * n[0] + p[1] * n[1] + p[2] * n[2]) / norma, 3)


def _e_axial(ds):
    import radai_triage
    return radai_triage.orientacao_axial(
        getattr(ds, "ImageOrientationPatient", None))


def _espessura_real(s):
    zs = s.get("_zs") or set()
    if len(zs) < 2:
        return None
    d = (max(zs) - min(zs)) / (len(zs) - 1)
    return d if 0.05 <= d <= 20.0 else None


def espiar_zip(caminho, teto=500, modalidades=("CT",), parar=None):
    achados = {}
    try:
        with zipfile.ZipFile(caminho) as z:
            for info in z.infolist():
                if parar is not None and parar():
                    return [], ""
                if info.is_dir() or info.file_size < 256:
                    continue
                if os.path.splitext(info.filename)[1].lower() in _NAO_E_IMAGEM:
                    continue
                try:
                    with z.open(info) as f:
                        ds = _cabecalho(f)
                except Exception:
                    continue
                _juntar(achados, ds, os.path.dirname(info.filename),
                        zip_=caminho, modalidades=modalidades)
                if len(achados) > teto:
                    break
    except zipfile.BadZipFile:
        return [], u"%s não é um .zip válido." % os.path.basename(caminho)
    except Exception as e:
        return [], u"Não consegui ler %s: %s" % (os.path.basename(caminho), e)
    return list(achados.values()), ""


def resolver_pasta(s):
    if not (s or {}).get("zip"):
        return (s or {}).get("pasta", ""), ""
    ja = (s or {}).get("pasta") or ""
    if ja and os.path.isabs(ja) and os.path.isdir(ja):
        return ja, ""
    base, erro = preparar_zip(s["zip"])
    if erro:
        return "", erro
    dentro = os.path.join(base, *[p for p in (s.get("pasta") or "").split("/") if p])
    return (dentro if os.path.isdir(dentro) else base), ""


MODALIDADES_DA_TELA = ("CT", "MR")


def pulada_no_lote(nome):
    return nome == "_RadAI" or nome.lower() in PASTAS_DE_SISTEMA


def ler_pasta_do_lote(achados, zips, raiz, arquivos, modalidades=("CT",),
                      incluir_zips=False, teto=500, parar=None, ao_ler=None,
                      ao_atualizar=None, finalizar_encontradas=False,
                      indice_visual=None):
    vistos = 0
    aceitas_ao_parar = None
    ultima = 0.0
    ignorados = []

    def aceitar(ds):
        if (aceitas_ao_parar is not None
                and str(getattr(ds, "SeriesInstanceUID", "")) not in aceitas_ao_parar):
            return False
        return _juntar(achados, ds, raiz, modalidades=modalidades)

    if indice_visual is not None:
        from radai_dicom import _ler_arquivo

    for nome in arquivos:
        if parar is not None and parar():
            if not finalizar_encontradas:
                break
            if aceitas_ao_parar is None:
                aceitas_ao_parar = set(achados)
            if not aceitas_ao_parar:
                break
        fp = os.path.join(raiz, nome)
        if incluir_zips and nome.lower().endswith(".zip"):
            zips.append(fp)
            continue
        vistos += 1
        if ao_ler is not None:
            ao_ler()
        if indice_visual is None:
            aceitar(_cabecalho(fp))
        else:
            _ler_arquivo(fp, nome, indice_visual, ignorados, aceitar_cabecalho=aceitar)
        if (ao_atualizar is not None and any(s["cortes"] >= 2 for s in achados.values())
                and time.monotonic() - ultima >= 0.25):
            ao_atualizar(achados)
            ultima = time.monotonic()
        if len(achados) > teto:
            break
    return vistos


def varrer(pasta, modalidades=("CT",), min_cortes=20, teto=500, marcadores=None,
           incluir_zips=False, descartadas=None, parar=None):
    achados = {}
    zips = []
    vistos = 0
    for raiz, dirs, arquivos in os.walk(str(pasta)):
        if parar and parar():
            return []
        dirs[:] = [d for d in dirs if not pulada_no_lote(d)]
        vistos += ler_pasta_do_lote(achados, zips, raiz, arquivos, modalidades,
                                    incluir_zips, teto, parar=parar)
        if vistos > TETO_ARQUIVOS:
            print("[varrer] parei em %d arquivos vistos em %s - o teto "
                  "e %d. Aponte a pasta do exame, e nao a raiz do disco."
                  % (vistos, pasta, TETO_ARQUIVOS))
            break
    return fechar_varredura_do_lote(achados, zips, modalidades, min_cortes,
                                    teto, marcadores, descartadas, parar=parar)


def _num_arquivo_so(s, min_cortes):
    import radai_multiquadro
    return radai_multiquadro.so_arquivo_unico(s["cortes"], s, min_cortes)


def fechar_varredura_do_lote(achados, zips, modalidades=("CT",), min_cortes=20,
                             teto=500, marcadores=None, descartadas=None,
                             parar=None):
    unicas = [dict(s) for s in achados.values() if _num_arquivo_so(s, min_cortes)]
    fora = [s for s in achados.values() if s["cortes"] >= min_cortes
            and not _num_arquivo_so(s, min_cortes)]
    if descartadas is not None:
        for s in achados.values():
            if s["cortes"] < min_cortes and not _num_arquivo_so(s, min_cortes):
                descartadas.append({"cortes": s["cortes"],
                                    "pasta": s.get("pasta", "")})
    for s in fora:
        if parar is not None and parar():
            return []
        s["curto"] = s["uid"][-8:]
        s["tem_rs"] = bool(_rs_da_serie(s["pasta"], s["uid"]))
        _fixar_espessura(s)
        s.update(_situacao(s, marcadores))

    for z in zips:
        if parar is not None and parar():
            break
        dentro, erro = espiar_zip(z, teto=teto, modalidades=modalidades, parar=parar)
        if erro:
            continue
        for s in dentro:
            if _num_arquivo_so(s, min_cortes):
                unicas.append(s)
                continue
            if s["cortes"] < min_cortes:
                continue
            s["curto"] = s["uid"][-8:]
            _fixar_espessura(s)
            s["tem_rs"] = False
            s.update(_situacao(s, None))
            fora.append(s)

    import radai_multiquadro
    for s in unicas:
        s.update(curto=s["uid"][-8:], cortes=s["quadros"], tem_rs=False, b=None,
                 arquivo_unico=True, incompleta=True,
                 recusa=radai_multiquadro.FRASE_ABRIR)
        _fixar_espessura(s)
        s["espessura_mm"] = s["espessura_declarada_mm"]
        fora.append(s)

    try:
        import radai_topography as _tp
        for x in fora:
            if parar is not None and parar():
                return []
            x["radai_na_pasta"] = _tp.entregas_a_substituir(
                _rs_da_serie(x.get("pasta"), x.get("uid")))
    except Exception:
        for x in fora:
            x.setdefault("radai_na_pasta", [])
    return sorted(fora, key=lambda s: (s["pid"], s["date"], s["uid"]))


TETO_SERIES_DA_TELA = 500


_FRASE_SERIE_INCOMPLETA = "Série incompleta. Reúna os cortes da mesma série em uma pasta e faça a busca novamente."


def _identidades_do_grupo(arquivos):
    import hashlib
    campos = ("sop", "frame_ref", "linhas", "colunas", "iop", "ipp", "pixel_spacing",
              "slope", "intercept", "instancia")
    identidades = set()
    sops = set()
    for a in arquivos:
        if not a.get("sop") or a["sop"] in sops:
            return None
        sops.add(a["sop"])
        valor = repr(tuple(a.get(c) for c in campos)).encode("utf8")
        identidades.add(hashlib.blake2b(valor, digest_size=16).digest())
    return identidades


def _representante_do_lote(grupos):

    candidatos = [grupos[p] for p in sorted(grupos)]
    esperados = max(int(s.get("instancias_esperadas") or 0) for s, _ in candidatos)
    if len(candidatos) == 1:
        s, ids = candidatos[0]
        if (ids is None and not esperados) or (ids is not None and len(ids) >= esperados):
            return s
    uniao = set()
    for _, ids in candidatos:
        if ids is not None:
            uniao.update(ids)
    for s, ids in candidatos:
        if (ids is not None and ids == uniao and len(ids) >= esperados
                and all(outros is not None for _, outros in candidatos)):
            return s
    s = dict(candidatos[0][0])
    s.update(incompleta=True, recusa=_FRASE_SERIE_INCOMPLETA, cortes=max(s["cortes"], len(uniao)))
    return s


def _lote_iniciar(job):
    alvo = job["pasta"]
    if alvo.lower().endswith(".zip") and os.path.isfile(alvo):
        from radai_series_source import resolve_folder
        alvo, erro = resolve_folder(alvo, cancelled=lambda: job["parado"])
        if erro:
            job["erro"] = erro
            return
    job["raiz"] = alvo
    job["dados"] = {"achados": {}, "zips": [],
                    "piso": int(_CFG.get("min_cortes", 20)),
                    "trava": threading.RLock(), "parciais": {}, "prontas": {}, "grupos": {}}


def _lote_ler(job, pasta, nomes):
    import radai_varrer
    import radai_dicom
    import radai_thumbnail
    d = job["dados"]
    achados, zips, indice_visual = {}, [], {}
    def parcial(atual):
        with d["trava"]:
            d["parciais"][pasta] = [dict(s) for s in atual.values() if s["cortes"] >= 2]
        radai_varrer.publicar_linhas(job, _lote_linhas)
    n = ler_pasta_do_lote(
        achados, zips, pasta, nomes, MODALIDADES_DA_TELA, True,
        TETO_SERIES_DA_TELA, parar=lambda: job["parado"],
        ao_ler=lambda: radai_varrer.contar_arquivo(job),
        ao_atualizar=parcial, indice_visual=indice_visual)
    if job["parado"]:
        return False
    identidades = {uid: _identidades_do_grupo(s["arquivos"]) for uid, s in indice_visual.items()}
    visiveis = {uid: s for uid, s in indice_visual.items()
                if len(s["arquivos"]) >= d["piso"]}
    catalogo = radai_dicom._fechar(visiveis, [])["series"]
    radai_thumbnail.registrar_series(pasta, catalogo)
    copia = {u: dict(s, _zs=set(s.get("_zs") or ())) for u, s in achados.items()}
    fechadas = fechar_varredura_do_lote(copia, [], MODALIDADES_DA_TELA,
                                        d["piso"], TETO_SERIES_DA_TELA,
                                        _CFG.get("marcadores"), parar=lambda: job["parado"])
    if job["parado"]:
        return False
    prontas = completar_da_tela(fechadas, job["raiz"], d["piso"], [])["series"]
    if job.get("etapa") == "antigas":
        for s in (*prontas, *achados.values()):
            s["antiga"] = True
    with d["trava"]:
        d["parciais"].pop(pasta, None)
        d["zips"].extend(zips)
        for uid, s in achados.items():
            grupos = d["grupos"].setdefault(uid, {})
            grupos[pasta] = (s, identidades.get(uid))
            d["achados"][uid] = _representante_do_lote(grupos)
        d["prontas"][pasta] = prontas
    return n > 0


def _lote_linhas(job):
    d = job["dados"]
    with d["trava"]:
        fora = []
        for grupo in d["prontas"].values():
            for pronta in grupo:
                fonte = d["achados"][pronta["uid"]]
                if pronta["pasta"] != fonte["pasta"]:
                    continue
                s = dict(pronta, carregando=False, busca_do_lote=job.get("v"))
                if fonte.get("incompleta"):
                    s.update(incompleta=True, recusa=_FRASE_SERIE_INCOMPLETA, b=None, cortes=fonte["cortes"])
                fora.append(s)
        for grupo in d["parciais"].values():
            fora.extend({"uid": s["uid"], "curto": s["uid"][-8:],
                         "nome": s.get("nome") or u"", "pid": s.get("pid") or u"",
                         "desc": s.get("desc") or u"",
                         "modalidade": s.get("modalidade") or u"",
                         "cortes": s["cortes"], "date": s.get("date") or u"",
                         "hora": s.get("hora") or "", "estudo": s.get("estudo") or "",
                         "carregando": True, "bilhete": None,
                         "recusa": u"Lendo os cortes da série…"} for s in grupo)
        por_uid = {}
        for s in fora:
            atual = por_uid.get(s["uid"])
            if atual is None or (atual["carregando"], -atual["cortes"]) > (s["carregando"], -s["cortes"]):
                por_uid[s["uid"]] = s
        return list(por_uid.values())


def _lote_fechar(job):
    d = job["dados"]
    curtas = []
    series = fechar_varredura_do_lote(
        d["achados"], d["zips"], MODALIDADES_DA_TELA, d["piso"],
        TETO_SERIES_DA_TELA, _CFG.get("marcadores"), curtas,
        parar=lambda: job["parado"])
    r = completar_da_tela(series, job["raiz"], d["piso"], curtas)
    d["grupos"].clear()
    return r.pop("series"), r


def completar_da_tela(series, alvo, piso, curtas):
    estudos = set(s.get("estudo") or s.get("pid") or "" for s in series)
    um_exame = len(estudos) == 1 and len(series) > 1
    try:
        import radai_triage
        series = radai_triage.escolher_para_contorno(series)
    except Exception:
        pass
    try:
        import radai_dicom as _rd
        for _s in series:
            _s["espessura_laudo"] = _rd.laudo_de_espessura(
                _s.get("espessura_mm"))
    except Exception:
        pass
    _com_bilhete(series)
    return {"series": series, "pasta": alvo, "um_exame": um_exame,
            "piso": piso,
            "curtas": sorted((c["cortes"] for c in curtas),
                             reverse=True)[:20]}


def _fixar_espessura(s):
    real = _espessura_real(s)
    s["espessura_declarada_mm"] = s.get("espessura_mm")
    if real is not None:
        s["espessura_mm"] = round(real, 2)
    s["posicoes"] = len(s.get("_zs") or ())
    s.pop("_zs", None)
    return s


def _maquina_desta_estacao():
    return str(_CFG.get("maquina") or "")





def _desconto_do_entregue():
    try:
        import radai_sets
        return radai_sets.desconto_do_entregue()
    except Exception:
        return False


AJUDA_PRV_DA = ("Feito pelo Dr. Henrique Braga (PRV LAD Coronary, github.com/drhenriquebraga/prv-lad-coronary): PRV da DA por regras anatômicas sobre as câmaras do MOOSE, "
                "sem pesos treinados. Rascunho sujeito a revisão médica.")
AJUDA_QUIASMA = ("Feito pelo Dr. Henrique Braga: quiasma, tratos ópticos, hipófise e haste por regras anatômicas, a partir dos nervos ópticos, do osso da sela túrcica e da cisterna, sem rede própria. "
                 "Completa cada nervo óptico até o quiasma. Tratos e haste não aparecem na TC: confira na RM. Acompanha o encéfalo em TC do Buti. "
                 "Se o osso não confirmar a posição, fica o quiasma do Buti, sem tratos, hipófise e haste. Rascunho sujeito a revisão médica.")
AJUDA_CORACAO_COMPLETO = ("Entrega no STUDY tudo o que a rede cardíaca do MOOSE desenha: miocárdio, os dois ventrículos, os dois átrios e a artéria pulmonar. "
                          "A aorta, a cava inferior, a porta com a esplênica e as ilíacas saem com o tratamento de vasos da suíte. "
                          "A PRV_DA acompanha sempre. Rascunho sujeito a revisão médica.")
CHAVES_DA_COMPARACAO = ("nv", "cads", "mse")
MODELOS_DE_COMPARACAO_MOOSE = {"mse_body_composition": "body_composition"}
MOTORES_DO_LOTE = ("nv", "cads", "mse", "hnlnl", "cranio_ct")
CHAVES_DOS_MOTORES_DO_FULL = ("cranio_ct",)
MOTORES_DA_COMPARACAO = ("nv", "cads", "mse")
CHAVE_DOS_NIVEIS = "hnlnl"
COMPLEMENTOS_CT = {
    "quiasma_hipofise": {"rotulo": "Quiasma óptico e hipófise", "modelo": "Braga",
                         "task": "OpticChiasm_Pituitary",
                         "estruturas": ["OpticChiasm", "OpticTract_L", "OpticTract_R", "Pituitary", "PituitStalk"],
                         "ajuda": AJUDA_QUIASMA, "peso": "cranio_buti", "acompanha": "cranio_ct",
                         "protocolos": ["cranio", "cabeca_pescoco", "cabeca_pescoco_simples"]},
    "prv_da": {"rotulo": "Coronária descendente anterior", "modelo": "Braga · PRV LAD Coronary",
               "task": "PRV_DA", "estruturas": ["PRV_DA"],
               "ajuda": AJUDA_PRV_DA,
               "protocolos": ["torax", "mama", "mama_direita", "mama_esquerda", "torax_mama", "sbrt_pulmao", "sbrt"]},
    "moose_ribs": {"rotulo": "Arcos costais MOOSE", "modelo": "MOOSE", "task": "Dataset444",
                   "estruturas": ["Ribs_L", "Ribs_R"],
                   "ajuda": "Completa a extremidade posterior das costelas selecionadas no STUDY, junto às vértebras. O arco do TotalSegmentator é preservado. Pode ser desligado. Marcada à mão, entrega também cada costela com o seu número e lado, separada da vizinha.",
                   "protocolos": ["sbrt_pulmao", "sbrt_figado"]},
    "jhu_rectum": {"rotulo": "Reto pélvico (Johns Hopkins)", "modelo": "Johns Hopkins / MICA",
                   "task": "TwoStepMalePelvicCTSeg", "estruturas": ["Rectum"],
                   "ajuda": "Segmenta o reto em TC de pelve. O delgado tem prioridade. Apenas pequenas ilhas isoladas do cólon passam ao reto; interfaces extensas e lacunas são mantidas. O reto termina no último corte com as duas tuberosidades isquiáticas. Esse limite local pode ficar acima do limite GU do atlas em pelves assimétricas. Modelo desenvolvido para planejamento prostático masculino.",
                   "protocolos": ["pelve"]},
    CORACAO_COMPLETO: {"rotulo": "Segmentação cardíaca completa", "modelo": "MOOSE · Braga", "task": "Dataset888_Cardiac",
                       "estruturas": ["Myocardium", "Ventricle_L", "Ventricle_R", "Atrium_L", "Atrium_R", "A_Pulmonary", "A_Aorta",
                                      "V_Venacava_I", "V_Portal", "A_Iliac_L", "A_Iliac_R", "V_Iliac_L", "V_Iliac_R", "PRV_DA"],
                       "ajuda": AJUDA_CORACAO_COMPLETO, "leva": ["prv_da"], "protocolos": []},
}

DENTRO_DE_OUTRA_CHAVE = frozenset(("moose_lv",))

CAPTURAS_LOCAIS = {
    "costelas-modelos": ("moose_ribs", "b9ceca17ba7246d7c597c268c5eea1b4d1661a531f424911cfff21f5d3fc2e2b",
                         "TC, arco do TotalSegmentator e previsão do MOOSE na articulação costovertebral."),
    "costelas-complemento": ("moose_ribs", "de1c9e128d0a4cd247c73ad183c910ba2b9c6992eb6dc952a778e2daf2533eb8",
                             "Contorno do TotalSegmentator e arco com a extremidade posterior complementada."),
    "pulmoes": ("total_v3", "89bf68c854c8fc465eaab9a896a2f446fe69329d8105404d14a74cc89d23a68f",
                "Exemplo de pulmões da base na TC, com o acabamento do contorno."),
}
FIGURAS_DAS_TASKS = {}
with open(os.path.join(os.path.dirname(__file__), "data", "ajuda-tasks", "fontes.json"), encoding="utf-8") as _figuras:
    FONTES_DAS_FIGURAS = json.load(_figuras)
for _id_figura, _credito in FONTES_DAS_FIGURAS.items():
    for _task in _credito["tasks"]:
        FIGURAS_DAS_TASKS.setdefault(_task, []).append((_id_figura, _credito["tipo"]))


def figuras_da_ajuda(cod, locais=()):
    """Figuras da janela de ajuda: a tira da TC, as capturas da estação e os atlas."""
    figuras = FIGURAS_DAS_TASKS.get(cod, [])
    tiras = [f for f in figuras if "cores" in FONTES_DAS_FIGURAS[f[0]]]
    return [{"url": "/api/lote/ajuda/" + ident, "legenda": legenda, "fonte": FONTES_DAS_FIGURAS.get(ident)}
            for ident, legenda in tiras + list(locais) + [f for f in figuras if f not in tiras]]


def _captura_local(ident):
    """Somente as capturas conhecidas, instaladas manualmente no acervo desta estação."""
    from hashlib import sha256
    import radai_archive
    entrada = CAPTURAS_LOCAIS.get(ident)
    if not entrada:
        return None
    caminho = os.path.join(radai_archive.raiz(), "ajudas-locais", ident + ".png")
    try:
        with open(caminho, "rb") as arquivo:
            dados = arquivo.read(512 * 1024)
            if arquivo.read(1):
                return None
    except OSError:
        return None
    return dados if sha256(dados).hexdigest() == entrada[1] else None


PROTOCOLO_TORAX = "torax_mama"
CHAVES_LEGADAS_DA_V82 = ("estudos", "tasks_extra", "motores_extra",
                         "modo_v81", "topo", "topo_motivo")
TETO_OAR_FORA = 2048


def _md():
    import radai_modes
    return radai_modes


def _sim(v):
    if isinstance(v, bool):
        return v
    try:
        return str(v).strip().lower() in ("1", "true", "sim", "on", "yes")
    except Exception:
        return False


def _modalidade_da_serie(serie):
    return _md()._modalidade((serie or {}).get("modalidade") or "CT")


def normalizar_comparacao(valor, modalidade="CT"):
    fora = dict((k, 0) for k in CHAVES_DA_COMPARACAO)
    if isinstance(valor, dict):
        for k in CHAVES_DA_COMPARACAO:
            fora[k] = 1 if _sim(valor.get(k)) else 0
    elif valor:
        for k in _md().normalizar_escolhidas(valor):
            if k in fora:
                fora[k] = 1
    sub = {k: int(_sim(valor.get(k))) for k in MODELOS_DE_COMPARACAO_MOOSE if isinstance(valor, dict) and k in valor}
    if sub:
        fora.update(sub)
        fora["mse"] = int(any(sub.values()))
    if _md()._modalidade(modalidade) == "MR":
        for k in (*MOTORES_DA_COMPARACAO, *sub):
            fora[k] = 0
    return fora


def comparadores_moose(escolha):
    comp = escolha.get("comparacao") or {}
    if any(k in comp for k in MODELOS_DE_COMPARACAO_MOOSE):
        return tuple(modelo for k, modelo in MODELOS_DE_COMPARACAO_MOOSE.items() if comp.get(k))
    return tuple(MODELOS_DE_COMPARACAO_MOOSE.values()) if comp.get("mse") else ()


def normalizar_oar_fora(valor):
    from radai_names import CHAVES_MUSCULOS_ANTIGOS
    fora = []
    for k in _md().normalizar_escolhidas(valor):
        k = str(k)[:256]
        k = CHAVES_MUSCULOS_ANTIGOS.get(k, k)
        if k and k not in fora:
            fora.append(k)
        if len(fora) >= TETO_OAR_FORA:
            break
    return tuple(fora)


def _ligar_o_coracao_completo(e, comparacao):
    """A chave leva consigo os ventrículos e a PRV_DA, que não se desliga enquanto ela estiver ligada."""
    antiga = comparacao if isinstance(comparacao, dict) else {}
    # GUARDA: pedido gravado antes trazia a rede cardíaca inteira como comparação de modelos. Ele vira esta chave.
    if _sim(antiga.get("mse_cardiac")) or (_sim(antiga.get("mse")) and not any(k.startswith("mse_") for k in antiga)):
        e["tasks"].setdefault(CORACAO_COMPLETO, 1)
    if e["modalidade"] != "CT":
        e["tasks"].pop(CORACAO_COMPLETO, None)
    if not e["tasks"].get(CORACAO_COMPLETO):
        return
    e["tasks"].update({CORACAO_COMPLETO: 1, "moose_lv": 1, "prv_da": 1})
    e["tasks_marcadas"] = tuple(sorted({*e["tasks_marcadas"], CORACAO_COMPLETO, "moose_lv", "prv_da"}))
    e["oar_fora"] = tuple(k for k in e["oar_fora"] if k != "prv_da")



PELVES_DO_ESTUDO = {"prostata": "prostata_pelve", "loja_prostatica": "loja_prostatica", "pelve_ginecologica": "pelve_ginecologica"}
ESTUDO_SEM_ZIP = u"Extraia o .zip numa pasta: o estudo precisa das imagens para abrir."
ESTUDO_NAO_ABRE = u"O Estudo de caso não abre esta série. %s"
ESTUDO_SEM_T1 = u"Esta RM não é T1: o estudo saiu só com a anatomia geral."
ESTUDO_SEM_NEURO = u"Sem o NEURO RT, o estudo saiu só com a anatomia geral."
ESTUDO_SEM_MEMORIA = u"Não coube na memória livre desta estação."
ESTUDO_SEM_DISCO = u"Sem espaço no disco para gravar o estudo."
ESTUDO_SEM_PASTA = u"Não foi possível gravar o estudo na pasta da série. Confira a permissão da pasta."
ESTUDO_SEM_SO_POS = u"O estudo anatômico não refaz só o acabamento. Rode a segmentação anatômica de novo."
ESTUDO_AVISO_OK = (u"Local Suite: estudo pronto", u"Série …{0}: estudo anatômico gravado. Rascunho sujeito a revisão médica.")
ESTUDO_AVISO_FALHOU = (u"Local Suite: estudo não saiu", u"Série …{0}: o estudo anatômico não terminou. O motivo está no cartão da fila.")



_PARAR_ESTUDO = {}


def e_estudo(serie):
    return (serie or {}).get("estudo_anatomico") is True


def _marca_do_estudo(serie):
    """A marca para a fila, que guarda a mesma série como RTSTRUCT e como estudo."""
    return {"estudo": True} if e_estudo(serie) else {}


def _chave_na_fila(serie):
    s = serie or {}
    return (str(s.get("uid") or ""), str(s.get("pasta") or "")) + (("estudo",) if e_estudo(s) else ())


def motivo_da_recusa(serie):
    """Código e frase de por que esta série não vira estudo, ou vazios. Só cabeçalho: não grava nada na pasta."""
    import radai_estudo_formato as formato
    from radai_contour_edit import EditError
    if serie.get("zip"):
        return "ZIP", ESTUDO_SEM_ZIP
    try:
        formato._recusar_destino(serie.get("pasta") or u"")
        formato.serie(serie.get("pasta") or u"", serie.get("uid") or u"")
    except EditError as erro:
        return erro.code, ESTUDO_NAO_ABRE % erro
    except formato.Recusa as erro:
        return erro.codigo, str(erro)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as erro:
        return "ERRO", ESTUDO_NAO_ABRE % type(erro).__name__
    return u"", u""


def recusa_do_estudo(serie):
    return motivo_da_recusa(serie)[1]


def _cronometrar_estudo(estudo, nomes, estado):
    """Segundos gastos em cada etapa do estudo em curso, para o cartão da fila."""
    inicios, gastos, agora = estudo.setdefault("inicios", {}), estudo.setdefault("gastos", {}), time.time()
    for nome in nomes:
        if estado == "running":
            inicios[nome] = agora
        elif estado and nome in inicios:
            gastos[nome] = gastos.get(nome, 0) + int(round(agora - inicios.pop(nome)))


def _snc_do_estudo(stage, uid, log, cancelado=None):
    """Máscaras e nomes das classes do SynthSeg, e o motivo quando a série fica só com a anatomia geral."""
    import radai_snc_rm as snc
    if not snc.sequencia_t1(stage, uid):
        return {}, {}, ESTUDO_SEM_T1
    if not snc.disponivel():
        return {}, {}, ESTUDO_SEM_NEURO
    mascaras, meta = snc.segmentar(stage, uid, log=log, conjunto="estudo", cancelado=cancelado)
    return mascaras, meta["nomes"], u""


def _encefalo_na_rm(ref, cruas):
    import math
    import numpy as np
    import engine
    base = (cruas or {}).get("total_mr") or {}
    if "brain" not in base:
        return False
    return float(np.count_nonzero(base["brain"])) * math.prod(ref.GetSpacing()) / 1000 >= engine.VOLUME_MINIMO_DA_CABECA_CM3


def _fonte_do_estudo(saida, entrega):
    nomes = getattr(saida, "nomes_da_entrega", None) or {}
    rt = str(entrega.get("full") or entrega.get("oar") or entrega.get("entregue"))
    corrigir = getattr(saida, "corrigir", None)
    # GUARDA: o que se guarda e o que se soma ao NIfTI é o desenho do código; a corrigida já está lá, e o guardado serve a quem pedir a do código.
    return {"rt": str(corrigir.original(rt) if corrigir else rt),
            "chaves": dict(nomes.get("chaves") or {}), "origem": dict(nomes.get("origem") or {})}


def _gravar_o_estudo(s, fontes, temporaria, regioes, faltou, segundos, log, lados=(), cancelado=None, manter="editadas",
                     trocar=True, malhas=True, anotar=True):
    """Junta os RTSTRUCT da pasta temporária num estudo da série e o anota no índice da estação."""
    import errno
    import radai_archive
    import radai_estudo_cardiaco as cardiaco
    import radai_estudo_indice
    import radai_estudo_modos as modos
    import radai_pos_filho
    chaves, coracao = [k for f in fontes for k in f["chaves"]], None
    if cardiaco.existe(temporaria, s["uid"]):
        try:
            camaras = cardiaco.ler(temporaria, s["uid"])[4]["estruturas"]
            chaves += [modos.CORACAO + e["chave"] for e in camaras]
            coracao = cardiaco.caminho(temporaria, s["uid"])
        except (OSError, ValueError, KeyError, TypeError) as erro:
            faltou = faltou + [{"tarefa": "coracao", "motivo": type(erro).__name__}]
    try:
        feito = radai_pos_filho.gravar_estudo(s["uid"], dict(
            pasta=s["pasta"], uid=s["uid"], fontes=fontes, modos=modos.modos_do_caso(chaves), regioes=list(regioes or ()),
            faltou=faltou, coracao=coracao, versao="lote " + VERSAO_LOTE, lados=list(lados),
            manter=manter, trocar=trocar, malhas=malhas), log, cancelado=cancelado)
    except OSError as erro:
        if log:
            log("o estudo nao foi gravado: " + _motivo_do_erro(erro)[:300])
        if erro.errno in (errno.ENOSPC, errno.EDQUOT):
            raise radai_archive.TemporarioCurto(ESTUDO_SEM_DISCO) from erro
        raise radai_archive.DestinoSemEscrita(ESTUDO_SEM_PASTA) from erro
    if anotar and not radai_estudo_indice.registrar(
            s["uid"], s["pasta"], feito["conjunto"], pid=s.get("pid", ""), date=s.get("date", ""),
            modalidade=feito["modalidade"], regioes=feito["regioes"], modos=feito["modos"],
            estruturas=feito["estruturas"], cortes=feito["cortes"], secs=int(segundos())) and log:
        log("nao anotei o estudo no indice da estacao -- ele esta gravado na pasta da serie")
    return feito


FRASE_SEM_ACHADO = "Nada foi contornado nesta série, e nenhum arquivo foi gravado. Isso não exclui lesão na imagem."
FRASE_BUSCA_FALHOU = "Uma tarefa marcada falhou antes do fim, e nenhum arquivo foi gravado. O motivo está no LOG."
FRASE_BUSCA_SEM_MEMORIA = "Uma tarefa marcada não rodou por falta de memória livre, e nenhum arquivo foi gravado. Feche outros programas e ponha a série na fila de novo."
FRASE_BUSCA_FORA_DO_CAMPO = "Uma tarefa marcada não rodou, porque a região dela não aparece nesta série. Nenhum arquivo foi gravado."
FRASE_SEM_ACHADO_MARCADO = "Marque pelo menos uma tarefa em Achados de volumes de interesse."


def tarefas_de_achado(modalidade):
    """As tarefas do bloco Achados de volumes de interesse: achados, níveis cervicais e drenagens da pelve."""
    import engine
    import radai_neuro_rodar
    import radai_pelve
    tarefas = set(engine.TASKS_DE_ACHADO)
    return tarefas | ({CHAVE_DOS_NIVEIS, *radai_pelve.CHAVES} if _md()._modalidade(modalidade) == "CT" else radai_neuro_rodar.ACHADOS)


def _escolha_so_dos_achados(e, s):
    """O arquivo leva só o que foi marcado no bloco dos achados. As redes de que ele depende rodam sem entrar."""
    import radai_pelve
    md, mod = _md(), e["modalidade"]
    marcadas = {t for t, on in md.normalizar_chaves(s.get("tasks")).items() if on} & tarefas_de_achado(mod)

    e["tasks"] = {t: 0 for t in (*md.ligadas_de_fabrica(mod), *(COMPLEMENTOS_CT if mod == "CT" else ()))}
    e["tasks"].update({t: 1 for t in marcadas})
    if mod == "CT":
        _, pedido = radai_pelve.selecao((), e["tasks"], s.get("pelve_c19"))
        if pedido:
            e["pelve_c19"] = pedido
    e["tasks_marcadas"] = tuple(sorted(marcadas - radai_pelve.CHAVES))
    e["acabamento"] = "fast" if s.get("acabamento") == "fast" else "padrao"
    e["oar_fora"] = normalizar_oar_fora(s.get("oar_fora"))
    e["so_achados"] = True
    return e


def busca_que_nao_rodou(falharam, sem_memoria, sem_estrutura):
    """Por que a tarefa marcada não foi até o fim, ou vazio quando todas rodaram e nada foi contornado."""
    import engine
    if falharam:
        return FRASE_BUSCA_FALHOU
    if sem_memoria:
        return FRASE_BUSCA_SEM_MEMORIA
    return FRASE_BUSCA_FORA_DO_CAMPO if any(engine.FRASE_DO_PORTAO in x["motivo"] for x in sem_estrutura) else ""


def exigir_achado_marcado(series):
    for s in series:
        e = escolha_da_serie(s)
        if e["so_achados"] and not e["tasks_marcadas"] and not e.get("pelve_c19"):
            raise ValueError(FRASE_SEM_ACHADO_MARCADO)
    return series


def escolha_da_serie(serie):
    from radai_fast_config import nivel
    from radai_velocidade_tc import CHAVE, mm_config, esforco_atual, normalizar_esforco
    md = _md()
    s = serie or {}
    mod = md._modalidade(s.get("modalidade") or "CT")
    estudo = e_estudo(s)
    modo = md.MODO_AUTO if estudo else md.normalizar_modo(s.get("modo"))
    e = {"modo": modo, "modalidade": mod, "protocolos": (), "tasks": {},
         "comparacao": normalizar_comparacao({}, mod), "oar_fora": (),
         "protocolos_3d": (), "protocolo_proprio": u"",
         "acabamento": "padrao", "anatomia_geral_full": False, "tasks_marcadas": (),
         "esforco": (normalizar_esforco(s["esforco"]) if s.get("esforco") else esforco_atual()) if mod == "CT" else "maximo",
         "fast_nivel": nivel({"FAST_NIVEL": s.get("fast_nivel", 2)}),
         "fast_tc_mm": mm_config({CHAVE: s.get("fast_tc_mm", "1.5")}),
         "achado_declarado": False, "personalizado_derivado": False, "vertebras_alvo": (),
         "vertebras_so_marcadas": False, "so_achados": False}
    if estudo:
        # GUARDA: é esta chave que solta a árvore de vasos, as cavidades e as redes da cabeça do campo reduzido do AUTO.
        e.update(estudo_anatomico=True, anatomia_geral_full=True,
                 pelve_do_estudo=s["pelve_do_estudo"] if s.get("pelve_do_estudo") in PELVES_DO_ESTUDO else u"")
    if modo != md.MODO_PERSO:
        return e
    if s.get("so_achados") is True:
        return _escolha_so_dos_achados(e, s)
    e["personalizado_derivado"] = s.get("personalizado_derivado") is True
    origem = s.get("origem_personalizada")
    fonte = origem if e["personalizado_derivado"] and isinstance(origem, dict) else s
    e["protocolo_proprio"] = str(fonte.get("protocolo_proprio") or u"")[:64]
    # GUARDA: so o `true` literal: a tela so o manda depois da confirmacao.
    e["achado_declarado"] = s.get("achado_declarado") is True
    e["protocolos"] = (() if e["protocolo_proprio"] else
                       tuple(md.normalizar_protocolos(fonte.get("protocolos"),
                                                      mod)))
    e["protocolos_3d"] = tuple(md.normalizar_protocolos_3d(
        fonte.get("protocolos_3d"), mod))
    e["tasks"] = dict(md.normalizar_chaves(s.get("tasks")))
    import radai_pelve
    if mod == "CT":
        bases, pedido = radai_pelve.selecao(
            md.normalizar_escolhidas(fonte.get("protocolos")) if not e["protocolo_proprio"] else (),
            e["tasks"], s.get("pelve_c19"))
        e["protocolos"] = tuple(md.normalizar_protocolos(bases, mod))
        if pedido:
            e["pelve_c19"] = pedido
        import radai_axila, radai_musculos_ombro
        drenagens = (radai_axila.lados_do_protocolo(protocolo_proprio_da_escolha(e)) if e["protocolo_proprio"] else
                     radai_musculos_ombro.lados_validos(e["protocolos"], fonte.get(radai_musculos_ombro.CHAVE)))
        if drenagens:
            e[radai_musculos_ombro.CHAVE] = drenagens
    else:
        for tarefa in radai_pelve.CHAVES:
            e["tasks"].pop(tarefa, None)
    e["acabamento"] = "fast" if s.get("acabamento") == "fast" else "padrao"
    antigas = set(md.normalizar_escolhidas(s.get("protocolos_3d")))
    e["anatomia_geral_full"] = s.get("anatomia_geral_full") is True or bool(
        antigas & {"anatomia_geral", "anatomia_geral_rm"})
    inscritas = {t for t, ligado in e["tasks"].items() if ligado}


    herdadas = set()
    if e["protocolos"] or e["protocolos_3d"]:
        for cod in e["protocolos"] + e["protocolos_3d"]:
            item = md.PROT_POR_COD.get(cod) or md.PROT_3D_POR_COD[cod]
            herdadas.update(md.tasks_do_preset(item))
            herdadas.update(item.get("neuro", ()))
            herdadas.update(item.get("motores", ()))
        herdadas.update(md.ligadas_de_fabrica(mod, e["protocolos"] if not e["protocolos_3d"] else ()))
        herdadas.add(md.base_de(mod))
    # GUARDA: a fila antiga pode chegar sem dizer o que foi marcado. Nela o nódulo ligava os vasos, e isso não é marcação.
    if "lung_nodules" in inscritas:
        herdadas.add("lung_vessels")
    marcadas = md.normalizar_escolhidas(s.get("tasks_marcadas", sorted(inscritas - herdadas)))


    if (e["protocolos"] == ("cabeca_pescoco_simples",) and "tasks_marcadas" in s
            and not e["personalizado_derivado"] and "headneck_muscles" not in marcadas
            and e["tasks"].get("headneck_muscles") == 1):
        e["tasks"].pop("headneck_muscles")
    e["tasks_marcadas"] = tuple(sorted(inscritas & set(marcadas)))
    # GUARDA: fila antiga liga os vasos do pulmão junto com o nódulo. Ligados sem marcação, eles valem só pelo protocolo.
    if e["tasks"].get("lung_vessels") and "lung_vessels" not in marcadas:
        e["tasks"].pop("lung_vessels")
    e["comparacao"] = normalizar_comparacao(s.get("comparacao"), mod)
    e["oar_fora"] = normalizar_oar_fora(s.get("oar_fora"))
    _ligar_o_coracao_completo(e, s.get("comparacao"))
    import radai_vertebras
    so_marcadas = s.get("vertebras_so_marcadas") is True and (e["personalizado_derivado"] or bool(e["protocolo_proprio"]))
    if so_marcadas or radai_vertebras.PROTOCOLOS.intersection(e["protocolos"]):
        e["vertebras_alvo"] = radai_vertebras.normalizar(s.get("vertebras_alvo"), com_corpo=mod == "CT")
        if radai_vertebras.corpos(e["vertebras_alvo"]):
            e["tasks"]["vertebrae_body"] = 1
        e["vertebras_so_marcadas"] = so_marcadas and bool(e["vertebras_alvo"])
    if mod == "MR" and e["tasks"].get(md.base_de(mod)) == 1:
        e = _com_a_base_ligada(e)
    return e


def _com_a_base_ligada(e):
    """A pessoa ligou a base numa série só de encéfalo: as tarefas do protocolo viram seleção, e os órgãos da base entram."""
    if not base_opcional(e):
        return e
    ligadas = neuro_da_escolha(e)
    return dict(e, neuro_nao_pedidas=tuple(k for k in neuro_fora(e) if k not in e["oar_fora"]),
                da_tela={k: e[k] for k in ("tasks", "protocolos", "protocolo_proprio")}, unioes_de=e["protocolo_proprio"],
                tasks={**e["tasks"], **{t: 1 for t in ligadas}}, protocolos=(), protocolo_proprio="")


def _so_as_vertebras_marcadas(destinos, escolha):
    if not escolha.get("vertebras_so_marcadas"):
        return destinos
    import radai_vertebras
    return radai_vertebras.so_as_marcadas(destinos, escolha["vertebras_alvo"])


def escopo_da_escolha(escolha):
    from radai_output import VASOS_DAS_DRENAGENS, escopo_de_fabrica, tem_drenagem
    from radai_pelve import NAO_SAEM
    escopo = escopo_de_fabrica(escolha["modo"], escolha["modalidade"],
        escolha["protocolos"], escolha["protocolos_3d"], marcadas=escolha["tasks_marcadas"],
        desligadas=[t for t, on in escolha["tasks"].items() if not on],
        full=escolha["anatomia_geral_full"], proprio=bool(escolha["protocolo_proprio"]),
        so_achados=escolha.get("so_achados", False))
    if escopo is None:
        return None
    if not escolha.get("so_achados") and tem_drenagem(escolha.get("pelve_c19"), escolha.get("mama_drenagens")):
        escopo |= VASOS_DAS_DRENAGENS
    return _so_as_vertebras_marcadas(escopo - NAO_SAEM.get((escolha.get("pelve_c19") or {}).get("perfil"), frozenset()), escolha)


def destinos_do_esforco(escolha, protocolo=None):
    """Destinos declarados e dependências das uniões antes da inferência."""
    import radai_sets
    if escolha.get("anatomia_geral_full"):
        return set(radai_sets.PERMITIDOS_NO_OAR) | {"gallbladder", "abdominal_cavity"}
    if protocolo:
        from radai_output import permitidos_do_protocolo
        chaves, _, unioes = permitidos_do_protocolo(protocolo, escolha.get("oar_fora"))
        return set(_so_as_vertebras_marcadas(chaves, escolha)) | {k for u in unioes for k in u.get("de", ())
                              if "uniao:" + u["nome"] not in escolha.get("oar_fora", ())}
    from radai_output import permitidos_do_oar
    escopo = escopo_da_escolha(escolha)
    chaves, _ = permitidos_do_oar(escolha.get("oar_fora"), adicionais=escopo or ())
    return set(_so_as_vertebras_marcadas(chaves, escolha)) if escopo is None else escopo.intersection(chaves)


def cavidades_na_serie(escolha, regioes, protocolo=None, marcadas=(), explicitas=()):
    """Destinos e insumos de trunk_cavities. None conserva o campo habitual."""
    import engine
    import radai_output as saida
    if (escolha["modalidade"] != "CT" or not regioes or escolha["anatomia_geral_full"]
            or escolha["tasks"].get("trunk_cavities") == 0):
        return None
    excluidas = set(escolha["oar_fora"])
    tarefas = set(escolha["tasks_marcadas"]) | set(marcadas) | set(explicitas)
    if escolha["protocolos_3d"]:
        tarefas.update(t for t in _md().tasks_do_estudo_3d(escolha["protocolos_3d"], "CT")
                       if escolha["tasks"].get(t, 1) and t != _md().base_de("CT"))
    adicionais = set()
    for t in tarefas:
        if t == "moose_ribs":
            from radai_study_modelos import COSTELAS
            adicionais.update(COSTELAS)
        elif t == "jhu_rectum":
            adicionais.add("rectum")
        elif t == "prv_da":
            adicionais.add(t)
        else:
            adicionais.update(saida.rotulos_da_task_marcada(t))
    escopo = escopo_da_escolha(escolha)
    permitidos, _ = saida.permitidos_do_oar(excluidas, engine=engine, adicionais=adicionais | (escopo or set()))
    if escopo is not None:
        permitidos = permitidos.intersection(escopo)
    membros = set()
    if protocolo is not None:
        escolhidas, _, unioes = saida.permitidos_do_protocolo(protocolo, excluidas)
        permitidos = set(escolhidas) | (set(permitidos) & adicionais)
        membros = {k for u in unioes if "uniao:" + u["nome"] not in excluidas for k in u["de"]}
    fora = saida.exclusoes_do_contexto_study(escolha["modo"], "CT", escolha["protocolos"], regioes)
    if protocolo is not None:
        import radai_sets
        fora.difference_update(radai_sets.SO_NOS_SBRT.intersection(escolhidas))
        fora.difference_update({"esophagus_cervical"}.intersection(escolhidas))
    destinos = (set(permitidos) - fora - excluidas) | membros
    cavidades = saida.rotulos_da_task_marcada("trunk_cavities")
    from radai_fontes_v9 import ELEITAS
    if "prv_da" in destinos or destinos.intersection(ELEITAS["moose_lv"]):
        destinos.update(("heart", "pericardium"))



    catalogo = set(engine.TS_MAP) | set(engine.COMPOSTOS) | set(engine.CONSTRUCOES_POR_SAIDA())
    necessarias = engine.plano_de_rotulos(destinos, catalogo | cavidades) & cavidades
    return frozenset(necessarias)


def so_pericardio_na_serie(escolha, regioes, protocolo=None, marcadas=(), explicitas=()):
    return cavidades_na_serie(escolha, regioes, protocolo, marcadas, explicitas) == {"pericardium"}


def vasos_so_no_nodulo(escolha):
    """Pedidos junto com a busca de nódulos, os vasos do pulmão saem em volta deles. O FULL e o estudo 3D levam a árvore inteira."""
    return not escolha.get("anatomia_geral_full") and not escolha.get("protocolos_3d")


def quiasma_solicitado(escolha):
    return bool(escolha["tasks"].get("quiasma_hipofise", 1))


def _da_na_escolha(escolha):
    return (escolha["modalidade"] == "CT"
            and escolha["tasks"].get("prv_da", 1) == 1
            and not {"prv_da", "da_ai"}.intersection(k.casefold() for k in escolha["oar_fora"]))


def prv_da_solicitado(escolha):
    return _da_na_escolha(escolha)


def _fabrica_no_cranio(escolha, origem):
    """A origem esparsa distingue fábrica de marcação explícita em pedidos personalizados."""
    md = _md()
    if (origem != md.MODO_PERSO or escolha["modalidade"] != "CT"
            or escolha["protocolo_proprio"] or escolha["protocolos_3d"]):
        return ()
    pedidas = set(escolha["tasks"])
    for cod in escolha["protocolos"]:
        pedidas.update(md.PROT_POR_COD[cod].get("tasks") or ())
    for task, ligada in escolha["tasks"].items():
        if ligada:
            pedidas.update(md.ao_ligar(task))
    return tuple(task for task in ('trunk_cavities', 'pleural_pericard_effusion') if task not in pedidas
                 and task in md.ligadas_de_fabrica("CT"))


def _sem_tronco_na_base(base, engine):


    if not isinstance(base, engine.MasksCruas):
        return False
    nomes = set(base.keys())
    ancoras = (*engine._PULMOES, "heart", "liver", "colon", "small_bowel", "urinary_bladder")
    return {"brain", "skull"} <= nomes and nomes.isdisjoint(ancoras)


def tela_declarou(serie):
    return bool(str((serie or {}).get("modo") or u"").strip())


def quem_decide_as_tasks(lista_explicita, serie):
    return "lista" if (lista_explicita and not tela_declarou(serie)) \
        else "modo"


def base_alimenta_o_entregue(modalidade):
    import engine
    import radai_modes as _md
    return bool(engine.alimenta_o_entregue(_md.base_de(modalidade)))


def _achados_e_permitidas():
    try:
        import engine
        return (getattr(engine, "TASKS_PERMITIDAS", None),
                tuple(getattr(engine, "TASKS_DE_ACHADO", ()) or ()))
    except Exception:
        return None, ()


def neuro_da_escolha(escolha):
    """Tarefas do NEURO RT ligadas nesta série. Só em RM e só no PERSONALIZADO: o AUTO não as chama."""
    if escolha["modalidade"] != "MR" or escolha["modo"] != _md().MODO_PERSO:
        return ()
    import radai_neuro_rodar
    pedidas = set(radai_neuro_rodar.selecao(escolha["protocolos"], escolha["tasks"]))
    if escolha["protocolo_proprio"]:
        pedidas.update(t for t in radai_neuro_rodar.tarefas_das_estruturas(_neuro_do_protocolo_proprio(escolha, True))
                       if escolha["tasks"].get(t, 1) or not escolha["personalizado_derivado"])
    return tuple(t for t in radai_neuro_rodar.TAREFAS if t in pedidas)


def _neuro_do_protocolo_proprio(escolha, com_insumos=False):
    """As estruturas do NEURO RT escritas no protocolo próprio desta série, e também as que só entram nas uniões dele."""
    p = protocolo_proprio_da_escolha(escolha)
    if p is None:
        return ()
    from radai_neuro_rodar import ESTRUTURAS, nome_da_roi
    escritas = set(p.get("estruturas") or ())
    usadas = insumos_das_unioes(escolha) if com_insumos else ()
    return tuple(k for k in ESTRUTURAS if nome_da_roi(k) in escritas or k in usadas)


def _protocolo_das_unioes(escolha):
    # GUARDA: com a base ligada à mão, o protocolo vira seleção. As uniões dele continuam na entrega por aqui.
    p = protocolo_proprio_da_escolha(escolha)
    if p is None and escolha.get("unioes_de"):
        p = protocolo_proprio_da_escolha(dict(escolha, protocolo_proprio=escolha["unioes_de"]))
    return p


def unioes_do_neuro(escolha):
    """As uniões, margens e subtrações que usam estrutura do NEURO RT. Quando só ele desenha, vão todas, com as vazias."""
    p = _protocolo_das_unioes(escolha) if escolha["modalidade"] == "MR" else None
    if p is None:
        return []
    import radai_sets
    fora = escolha.get("oar_fora") or ()
    todas = [u for u in radai_sets.selecao_do_protocolo(p)["unioes"] if u"uniao:%s" % u["nome"] not in fora]
    if escolha.get("unioes_de") or sem_a_base(escolha):
        return todas
    return [u for u in todas if any(k.startswith("neuro:") for k in u["de"])]


def neuro_fora(escolha):
    """O que não vai ao arquivo: o que a pessoa tirou e, no protocolo próprio, o que ele não pede e ninguém marcou."""
    fora = [*escolha["oar_fora"], *(k for k in escolha.get("neuro_nao_pedidas", ()) if k not in escolha["oar_fora"])]
    if escolha["protocolo_proprio"]:
        import radai_neuro_rodar
        ligadas = neuro_da_escolha(escolha)
        ficam = {*_neuro_do_protocolo_proprio(escolha),
                 *radai_neuro_rodar.estruturas([t for t in ligadas if t in escolha["tasks_marcadas"]])}
        fora += [k for k in radai_neuro_rodar.estruturas(ligadas) if k not in ficam and k not in fora]
    return tuple(fora)


def base_opcional(escolha):
    """Só há tarefa de encéfalo do NEURO RT ligada: a base de corpo inteiro não entrega nada e fica à escolha."""
    md = _md()
    if (not neuro_da_escolha(escolha) or escolha["anatomia_geral_full"] or escolha["protocolos_3d"]
            or any(escolha["comparacao"].values()) or any(not md.PROT_POR_COD[c].get("neuro") for c in escolha["protocolos"])):
        return False
    p = protocolo_proprio_da_escolha(escolha)
    if p is not None:
        import radai_sets
        sel = radai_sets.selecao_do_protocolo(p)
        pecas = {*sel["chaves"], *(k for u in sel["unioes"] for k in u["de"])}
        if sel["achados"] or any(not k.startswith("neuro:") for k in pecas):
            return False
    permitidas, achados = _achados_e_permitidas()
    return set(tasks_do_perso(escolha, permitidas=permitidas, achados=achados, catalogo=_catalogo_de_tasks())) <= {md.base_de("MR")}


def sem_a_base(escolha):
    return base_opcional(escolha) and escolha["tasks"].get(_md().base_de("MR")) != 1


def _chaves_de_task(escolha):
    # GUARDA: a tarefa do NEURO RT não existe no catálogo da base. Se passar daqui, o motor recusa a série.
    from radai_neuro_rodar import CHAVES as DO_NEURO
    return dict((t, v) for t, v in (escolha.get("tasks") or {}).items()
                if t != CHAVE_DOS_NIVEIS and t not in DO_NEURO
                and t not in CHAVES_DOS_MOTORES_DO_FULL and t not in COMPLEMENTOS_CT)


def protocolo_proprio_da_escolha(escolha, log=None):
    ident = (escolha or {}).get("protocolo_proprio")
    if not ident:
        return None
    try:
        import radai_sets as _rs
        p = _rs.protocolo_proprio(ident, (escolha or {}).get("modalidade")
                                  or "CT")
    except Exception:
        p = None
    if p is None and log:
        log(u"ALERTA: o protocolo proprio %s nao existe nesta estacao para "
            u"esta modalidade: o STUDY sai pela lista padrao" % ident)
    return p


def tasks_do_protocolo_proprio(escolha, achados=()):
    p = protocolo_proprio_da_escolha(escolha)
    if p is None:
        return (), ()
    import radai_sets as _rs
    ts = _rs.tasks_do_protocolo(p)
    if escolha.get("personalizado_derivado"):
        ts = tuple(t for t in ts if escolha["tasks"].get(t, 1))
    ach = set(achados or ()) - _md().ACHADOS_SEM_DECLARAR
    return (tuple(t for t in ts if t not in ach),
            tuple(t for t in ts if t in ach))


def insumos_das_unioes(escolha):
    """O que as uniões pedidas do protocolo próprio usam, mesmo com a estrutura fora da entrega."""
    p = _protocolo_das_unioes(escolha)
    if p is None:
        return set()
    import radai_sets as _rs
    fora = escolha.get("oar_fora") or ()
    return {k for u in _rs.selecao_do_protocolo(p)["unioes"]
            if u"uniao:%s" % u["nome"] not in fora for k in u["de"]}


def sem_o_nodulo_tirado(tasks, escolha):
    """Quem tira o nódulo da lista de estruturas não espera a busca dele, nem a dos vasos que só saem em volta dele.

    Quem tira todos os vasos da lista também não espera a rede deles.
    """
    from radai_output import VASOS_DO_NODULO, rotulos_da_task_marcada
    tiradas = set(escolha.get("oar_fora") or ())
    if "lung_nodules" not in tasks or not tiradas & (VASOS_DO_NODULO | {"lung_nodules"}):
        return tuple(tasks)
    usadas = insumos_das_unioes(escolha)
    fora = {"lung_nodules"} & tiradas - usadas
    vasos, p = VASOS_DO_NODULO, protocolo_proprio_da_escolha(escolha)
    if p is not None:
        import radai_sets as _rs
        vasos = rotulos_da_task_marcada("lung_vessels").intersection(_rs.selecao_do_protocolo(p)["chaves"])
    if (vasos_so_no_nodulo(escolha) and not usadas & VASOS_DO_NODULO and (fora or vasos <= tiradas)
            and "lung_vessels" not in (escolha.get("tasks_marcadas") or ())):
        fora.add("lung_vessels")
    return tuple(t for t in tasks if t not in fora)


def tasks_do_perso(escolha, permitidas=None, achados=(), catalogo=None):
    md = _md()

    sozinhas = () if vasos_so_no_nodulo(escolha) else ("lung_vessels",)
    fora = list(md.tasks_do_personalizado(
        escolha.get("protocolos") or (), _chaves_de_task(escolha),
        escolha.get("modalidade") or "CT", permitidas=permitidas,
        achados=achados, catalogo=catalogo, marcadas=tuple(escolha.get("tasks_marcadas") or ()) + sozinhas))
    anat, de_achado = tasks_do_protocolo_proprio(escolha, achados)
    md.conferir_regra_a(md.PROTOCOLO, set(anat) - md.ACHADOS_SEM_DECLARAR, achados)
    # GUARDA: fora o nodulo pulmonar, o achado do protocolo proprio roda so declarado nesta execucao.
    extra = list(anat) + (list(de_achado) if escolha.get("achado_declarado")
                          else [])
    if extra:
        extra = list(md._filtrar(extra, md._modalidade(
            escolha.get("modalidade") or "CT"), permitidas, catalogo))
        md.conferir_regra_a(md.MARCADO, extra, ())
    for t in extra:
        if t not in fora:
            fora.append(t)
    com_nodulo = {*fora, *md.achados_declarados(escolha.get("protocolos") or ())}
    if escolha.get("anatomia_geral_full") and "lung_nodules" in com_nodulo and (escolha.get("tasks") or {}).get("lung_vessels", 1):
        fora += [t for t in md._filtrar(("lung_vessels",), md._modalidade(
            escolha.get("modalidade") or "CT"), permitidas, catalogo) if t not in fora]
    return sem_o_nodulo_tirado(fora, escolha)


def motores_do_perso(escolha, com_estudo=True):
    md = _md()
    mod = escolha.get("modalidade") or "CT"
    comp = escolha.get("comparacao") or {}
    fora = dict((m, bool(comp.get(m))) for m in MOTORES_DA_COMPARACAO)
    hnl = CHAVE_DOS_NIVEIS in md.motores_dos_protocolos(
        escolha.get("protocolos") or (), mod)
    chaves = escolha.get("tasks") or {}
    if CHAVE_DOS_NIVEIS in chaves:
        hnl = bool(chaves[CHAVE_DOS_NIVEIS])
    if com_estudo and CHAVE_DOS_NIVEIS in md.motores_do_estudo_3d(
            escolha.get("protocolos_3d") or (), mod):
        hnl = True
    fora["hnlnl"] = bool(hnl) and md._modalidade(mod) == "CT"
    dos_protocolos = md.motores_dos_protocolos(escolha.get("protocolos") or (),
                                               mod)
    for c in CHAVES_DOS_MOTORES_DO_FULL:
        liga = c in dos_protocolos
        if c in chaves:
            liga = bool(chaves[c])
        fora[c] = bool(liga) and md._modalidade(mod) == "CT"
    _pp = protocolo_proprio_da_escolha(escolha)
    if _pp is not None and md._modalidade(mod) == "CT":
        import radai_sets as _rs
        for c in _rs.motores_do_protocolo(_pp):
            if c in fora and (not escolha.get("personalizado_derivado") or chaves.get(c, 1)):
                fora[c] = True
    return fora


def niveis_so_do_estudo(serie):
    return False


def niveis_pedidos_no_study(escolha):
    if escolha["modo"] != _md().MODO_PERSO:
        return False
    return (bool({"cabeca_pescoco", "cabeca_pescoco_simples"}.intersection(escolha["protocolos"])) or
            CHAVE_DOS_NIVEIS in escolha.get("tasks_marcadas", ())) and bool(
                motores_do_perso(escolha, com_estudo=False).get(CHAVE_DOS_NIVEIS))


def _snc_pedido(escolha, regioes):
    return (escolha["modalidade"] == "MR" and escolha["modo"] == _md().MODO_AUTO
            and bool({"cranio", "cabeca_pescoco"} & set(regioes)))


def _segmentar_snc(stage, uid, excluidas, log):
    import radai_snc_rm as snc
    if not snc.disponivel():
        raise RuntimeError(u"Instale o NEURO RT com os recursos de anatomia.")
    if not snc.sequencia_t1(stage, uid):
        raise RuntimeError(u"O protocolo de SNC em RM precisa de uma série T1.")
    tiradas = {str(k).casefold() for k in excluidas}
    escolhidas = {k for k, nome in snc.NOMES_TPS.items()
                  if k.casefold() not in tiradas and nome.casefold() not in tiradas}
    if not escolhidas:
        raise RuntimeError(u"Nenhuma estrutura selecionada para o RTSTRUCT.")
    mascaras, metadados = snc.segmentar(stage, uid, log=log, estruturas=sorted(escolhidas))
    return mascaras


def _rodar_neuro(tarefas, s, stage, escolha, dev, log, cancelado, progresso):
    """Chama o NEURO RT para as tarefas ligadas. Falha vira o que faltou, e o resto da série é entregue."""
    import radai_neuro_rodar as neuro
    from engine import Cancelado
    fora = neuro_fora(escolha)
    prontas = [t for t in tarefas if t in neuro.disponiveis()]
    faltou = [{"task": t, "classe": "nao_instalado", "erro": neuro.INDISPONIVEL + neuro.ONDE_INSTALAR,
               "estruturas": list(neuro.estruturas((t,), fora).values())} for t in tarefas if t not in prontas]
    feito = {"rts": [], "nomes": {}, "falhas": [], "prontas": [], "vazias": [], "mascaras": ""}
    if prontas:
        progresso(prontas, "running")
        try:
            # GUARDA: a pasta nasce na temporária da série, que o fim da série apaga. A entrega ainda lê os arquivos dela.
            feito = neuro.rodar(stage, s["uid"], prontas, tempfile.mkdtemp(prefix="radai_neuro_"),
                                companheiras=s.get("neuro_series") or (), oar_fora=fora,
                                dispositivo=_CFG.get("device") or dev, placa=dev, papeis=s.get("neuro_papeis"),
                                insumos=insumos_das_unioes(escolha), log=log, cancelado=cancelado, progresso=progresso)
            feito = neuro.com_os_nomes_da_estacao(feito)
        except Cancelado:
            raise
        except Exception as e:
            feito["falhas"] = [{"task": t, "classe": _classe_do_erro(e), "erro": _motivo_do_erro(e)[:300],
                                "estruturas": list(neuro.estruturas((t,), fora).values())} for t in prontas]
        progresso(feito["prontas"], "completed")
        progresso(feito["vazias"], "empty")
    falhas = feito["falhas"] + faltou
    progresso([f["task"] for f in falhas], "failed")
    if log:
        for f in falhas:
            log("NEURO RT: %s não saiu. %s" % (neuro.TAREFAS[f["task"]]["rotulo"], f["erro"]))
    return dict(feito, falhas=falhas)


def motores_do_auto_pela_base(anatomia, modalidade):
    pescoco = anatomia.get("pescoco")
    if str(modalidade).upper() in ("MR", "MRI", "RM"):
        rodam, motivo = False, u"so em TC (o modelo dos niveis e de tomografia)"
    elif pescoco is not None:
        rodam, motivo = bool(pescoco[0]), pescoco[1]
    else:
        rodam, motivo = False, u"nao consegui medir o pescoco"
    motores = {k: True for k in _md().motores_do_auto(anatomia["regioes"], modalidade)}
    motores["hnlnl"] = rodam
    return motores, {"rodam": rodam, "motivo": motivo}


def motores_da_serie(serie, incluir_nv=None, regioes=()):
    e = escolha_da_serie(serie)
    if e["modo"] == _md().MODO_PERSO:
        return motores_do_perso(e), e["modo"]
    fora = dict((m, False) for m in MOTORES_DO_LOTE)
    return fora, e["modo"]


def torax_pedido(serie):
    e = escolha_da_serie(serie)
    if e["modo"] == _md().MODO_PERSO and set(e["protocolos"]) & {"sbrt_pulmao", "sbrt_figado"}:
        return True
    return None


def tasks_iniciais(serie, lista_explicita=None, log=None):
    md = _md()
    s = serie or {}
    lista = [t for t in (lista_explicita or ()) if t]
    mod = _modalidade_da_serie(s)
    if quem_decide_as_tasks(lista, s) == "lista":
        if log:
            log("lista explicita do chamador: %s (a serie nao declarou modo)"
                % ", ".join(lista))
        return _pela_modalidade(lista, mod, log), "lista"
    e = escolha_da_serie(s)
    if e["modo"] != md.MODO_PERSO:
        return _pela_modalidade((md.base_de(mod),), mod, log), e["modo"]
    if sem_a_base(e):
        if log:
            log("só tarefas do NEURO RT nesta série: a base não roda")
        return (), e["modo"]
    permitidas, achados = _achados_e_permitidas()
    tasks = tasks_do_perso(e, permitidas=permitidas, achados=achados,
                           catalogo=_catalogo_de_tasks())
    if log:
        log(md.descricao_da_escolha(md.MARCADO, tasks, achados,
                                    protocolos=e["protocolos"]))
        if e.get("mama_drenagens"):
            log("Drenagens da mama pedidas: rodam também " + ", ".join(t for t in _tarefas_das_drenagens(permitidas) if t not in tasks))
        _fr_per = md.frase_do_pericardio_desligado(
            _chaves_de_task(e), e.get("modalidade") or mod,
            protocolos=e.get("protocolos") or (),
            protocolos_3d=e.get("protocolos_3d") or ())
        if _fr_per:
            log(_fr_per)
        _pp = protocolo_proprio_da_escolha(e, log=log)
        if _pp is not None:
            _anat, _ach = tasks_do_protocolo_proprio(e, achados)
            log(u"protocolo proprio «%s»: tasks %s"
                % (_pp.get("nome") or e["protocolo_proprio"],
                   u", ".join(_anat) or u"so a base"))
            if _ach and e.get("achado_declarado"):
                log(u"ACHADO: %s declarado no protocolo proprio «%s» nesta "
                    u"execucao" % (u", ".join(_ach), _pp.get("nome") or u"?"))
            elif _ach:
                log(u"ACHADO do protocolo proprio «%s» (%s) NAO roda: a "
                    u"deteccao nao foi declarada nesta execucao"
                    % (_pp.get("nome") or u"?", u", ".join(_ach)))
    if e["protocolos_3d"]:
        est = md.tasks_do_estudo_3d(e["protocolos_3d"], mod,
                                    permitidas=permitidas, achados=achados,
                                    catalogo=_catalogo_de_tasks())
        if log:
            log(md.descricao_da_escolha(md.ESTUDO, est, achados,
                                        protocolos=e["protocolos_3d"]))
        tasks = sem_o_nodulo_tirado(
            tuple(tasks) + tuple(t for t in est if t not in tasks and e['tasks'].get(t, 1)), e)
    if e.get("mama_drenagens"):
        tasks = tuple(dict.fromkeys((*tasks, *_tarefas_das_drenagens(permitidas))))
    return _pela_modalidade(tasks, mod, log), e["modo"]


def _tarefas_das_drenagens(permitidas=None):
    """As redes do TotalSegmentator de que os níveis da mama partem. Sem lado pedido, elas não entram na lista."""
    import radai_axila
    return tuple(t for t in radai_axila.DO_TOTALSEGMENTATOR if permitidas is None or t in permitidas)


def tasks_so_do_estudo(serie):
    return ()


def cruas_do_entregue(cruas, so_do_estudo):
    return dict(cruas or {})


def tasks_depois_da_base(modo, regioes, coracao_cm3=None, modalidade="CT",
                         permitidas=None, achados=(), catalogo=None):
    md = _md()
    if modo != "lista" and md.normalizar_modo(modo) == md.MODO_AUTO:
        lista = md.tasks_da_topografia(regioes, modalidade,
                                       permitidas=permitidas,
                                       achados=achados, catalogo=catalogo,
                                       coracao_cm3=coracao_cm3)
        nodulo = md.tasks_do_nodulo(regioes, modalidade, permitidas, catalogo)
        return tuple(lista[1:]) + tuple(t for t in nodulo if t not in lista)
    return ()


def tasks_previstas(serie, lista_explicita=None):
    try:
        tasks, _origem = tasks_iniciais(serie, lista_explicita)
    except Exception:
        raise
    return tuple(tasks)


def recorte_no_corpo_da_estacao():
    v = _CFG.get("recorte_no_corpo")
    return None if v is None else bool(v)


def _pela_modalidade(tasks, modalidade, log=None):
    try:
        import radai_tasks as _rt
        fn = _rt.tasks_da_serie
    except Exception as e:
        if log:
            log("nao consegui aplicar a regra da modalidade (%s: %s) - a "
                "lista segue como veio: %s"
                % (type(e).__name__, str(e)[:80], ", ".join(tasks)))
        return tuple(tasks)
    saida = tuple(fn(list(tasks), modalidade, log=log) or ())
    if log and list(saida) != list(tasks):
        log("pela modalidade da serie (%s): %s -> %s"
            % (modalidade, ", ".join(tasks) or "(vazio)",
               ", ".join(saida) or "(vazio)"))
    return saida


def _series_do_mesmo_estudo(serie):
    """As outras séries de RM que a tela mandou, para o NEURO RT procurar as sequências que faltam."""
    fora = []
    for c in (serie.get("neuro_series") or ())[:40]:
        if isinstance(c, dict) and c.get("pasta") and c.get("uid") and c["uid"] != serie.get("uid"):
            fora.append({"pasta": str(c["pasta"]), "uid": str(c["uid"])})
    return fora


def _com_escolhas_da_tela(corpo):
    md = _md()
    series = list((corpo or {}).get("series") or [])
    modo_do_corpo = str((corpo or {}).get("modo") or u"").strip()
    fora = []
    for s in series:
        d = dict(s or {})
        legado = [k for k in CHAVES_LEGADAS_DA_V82 if k in d]
        for k in legado:
            d.pop(k, None)
        if not str(d.get("modo") or u"").strip() and modo_do_corpo:
            d["modo"] = modo_do_corpo
        if md.normalizar_modo(d.get("modo")) != md.MODO_PERSO or e_estudo(d):
            d.pop("esforco", None)
        e = escolha_da_serie(d)
        # GUARDA: a fila guarda o pedido como a tela o mandou. Já convertido, ele perderia o protocolo ao ser lido de novo.
        e = dict(e, **e.pop("da_tela", {}))
        d["modo"] = e["modo"]
        if e["modalidade"] == "CT":
            d["esforco"] = e["esforco"]
        else:
            d.pop("esforco", None)
        if e["modo"] == md.MODO_PERSO:
            d["protocolos"] = list(e["protocolos"])
            d["tasks"] = dict(e["tasks"])
            for chave in ("acabamento", "anatomia_geral_full", "tasks_marcadas"):
                d[chave] = e[chave]
            d["neuro_series"] = _series_do_mesmo_estudo(d) if neuro_da_escolha(e) else []
            from radai_neuro_rodar import papeis_validos
            do_estudo = {d.get("uid"), *(c["uid"] for c in d["neuro_series"])}
            d["neuro_papeis"] = {p: u for p, u in papeis_validos(d.get("neuro_papeis")).items()
                                 if d["neuro_series"] and u in do_estudo}
            d["comparacao"] = dict(e["comparacao"])
            d["oar_fora"] = list(e["oar_fora"])
            # GUARDA: os protocolos seguem como as bases; sem este campo o perfil pélvico se perde na fila.
            if e.get("pelve_c19"):
                if e["pelve_c19"].get("conflito"):
                    import radai_pelve
                    raise ValueError(radai_pelve.CONFLITO)
                d["pelve_c19"] = dict(e["pelve_c19"])
            else:
                d.pop("pelve_c19", None)
            if e.get("mama_drenagens"):
                d["mama_drenagens"] = list(e["mama_drenagens"])
            else:
                d.pop("mama_drenagens", None)
            if e["vertebras_alvo"]:
                d["vertebras_alvo"] = list(e["vertebras_alvo"])
            else:
                d.pop("vertebras_alvo", None)
            if e["protocolos_3d"]:
                d["protocolos_3d"] = list(e["protocolos_3d"])
            else:
                d.pop("protocolos_3d", None)
            for k in ("protocolo_proprio", "achado_declarado", "personalizado_derivado", "vertebras_so_marcadas", "so_achados"):
                if e[k]:
                    d[k] = e[k]
                else:
                    d.pop(k, None)
            if e["personalizado_derivado"]:
                d["origem_personalizada"] = {
                    k: d.pop(k) for k in ("protocolos", "protocolos_3d", "protocolo_proprio", "mama_drenagens") if k in d}
            else:
                d.pop("origem_personalizada", None)
        else:
            for k in ("acabamento", "anatomia_geral_full", "tasks_marcadas", "neuro_series", "neuro_papeis",
                      "protocolos", "tasks", "comparacao", "oar_fora", "vertebras_alvo", "vertebras_so_marcadas", "so_achados", "pelve_c19", "mama_drenagens",
                      "protocolos_3d", "protocolo_proprio",
                      "achado_declarado", "personalizado_derivado", "origem_personalizada"):
                d.pop(k, None)
        for k in ("estudo_anatomico", "pelve_do_estudo"):
            if e.get(k):
                d[k] = e[k]
            else:
                d.pop(k, None)
        if e_estudo(d):
            for k in [k for k in d if k.startswith("so_pos")]:
                d.pop(k)
        if legado:
            d["legado_v82"] = sorted(legado)
        else:
            d.pop("legado_v82", None)
        if d.get("substituir") is True:
            d["substituir"] = True
        else:
            d.pop("substituir", None)
        fora.append(d)
    return fora


def _catalogo_de_tasks():
    try:
        import radai_tasks
        return radai_tasks.CATALOGO_SUITE
    except Exception:
        return None



AJUDA_DOS_MODOS = u"Escolha o modo de processamento desta série."
MODOS_DA_TELA = (
    {"cod": "auto", "rotulo": u"AUTO",
     "ajuda": u"Reconhece a anatomia e grava o RadAI_STUDY."},
    {"cod": "perso", "rotulo": u"PERSONALIZADO",
     "ajuda": u"Escolha o protocolo, as tarefas, as estruturas e o acabamento."},
)



FORA_DO_AUTO_NA_TC = u" Próstata, vesículas seminais, loja prostática e útero saem pelo protocolo Próstata ou Pelve Ginecológica."


COMPARACAO_DA_TELA = (
    {"cod": "nv", "rotulo": u"NV-Segment-CT", "modelo": "nv_segment_ct",
     "so_tc": True, "ajuda": None},
    {"cod": "cads", "rotulo": u"CADS Open · radioterapia (T556)", "modelo": "cads_open",
     "so_tc": True, "ajuda": None},
    {"cod": "mse", "rotulo": u"MOOSE · Composição corporal", "modelo": "moose",
     "so_tc": True, "ajuda": None},
)


FONTE_DA_VELOCIDADE_DO_MOTOR = (u"declarada lenta no registro do motor; não "
                                u"medida contra a base")


def versao_do_totalsegmentator():
    try:
        from importlib import metadata
        return str(metadata.version("TotalSegmentator"))
    except Exception:
        pass
    try:
        import json
        import radai_records as _rg
        p = os.path.join(_rg._raiz_do_programa(), "_requisitos.json")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                v = json.load(f).get("totalsegmentator")
            if v:
                return str(v)
    except Exception:
        pass
    return None


def estruturas_da_task(task):
    from radai_fontes_v9 import FONTES
    if task in FONTES:
        import radai_output
        return sorted(radai_output.rotulos_da_task_marcada(task)), FONTES[task]
    try:
        import engine
        import radai_tasks as _rt
    except Exception:
        return [], u""
    try:
        cm = (engine.TS_CLASS_MAP or {}).get(
            _rt.nome_na_biblioteca(task))
        if cm:
            return [str(v) for _k, v in sorted(dict(cm).items())], u"class_map"
    except Exception:
        pass
    try:
        fam = _rt.familia_da_task(task)
        nomes = sorted(k for k, fontes in (engine.TS_MAP or {}).items()
                       if task in (fontes or {}) or fam in (fontes or {}))
        if nomes:
            return nomes, u"ts_map"
    except Exception:
        pass
    return [], u""


def _o_que_alimenta(task):
    return "entrega", "RTSTRUCT"


def _avisos_da_task(task, item):
    fora = []
    if item.get("achado"):
        fora.append(u"ACHADO: detecção de alteração. " + (
            u"Roda em toda TC de tórax. Para não rodar, tire o nódulo no PERSONALIZADO."
            if task in _md().ACHADOS_SEM_DECLARAR else
            u"Só roda com esta tarefa ligada, à mão ou por um protocolo que a inclui."))
    c = item.get("contraste")
    if c and c != "nao":
        try:
            import radai_tasks as _rt
            txt = _rt.AJUDA_CONTRASTE.get(c)
        except Exception:
            txt = None
        fora.append(txt or (u"contraste: %s" % c))
    try:
        import radai_tasks as _rt
        fino = _rt.pede_corte_fino(task)
        if fino:
            fora.append(u"treinado em corte mais fino que a TC de "
                        u"planejamento")
    except Exception:
        pass
    return fora


def _item_da_tela(task, d, achados, permitidas, est, contraste, entregues,
                  recorte, versao_ts, protocolos=(), travada=False):
    md = _md()
    it = md._item_de_task(task, d, achados, permitidas, est, contraste,
                          entregues, recorte)
    nomes, fonte = estruturas_da_task(task)
    alim, arquivo = _o_que_alimenta(task)
    try:
        import radai_tasks as _rt
        na_bib = _rt.nome_na_biblioteca(task)
    except Exception:
        na_bib = task
    it.update({
        "estruturas": nomes, "estruturas_fonte": fonte,
        "alimenta": alim, "arquivo": arquivo,
        "modelo": {"nome": u"TotalSegmentator", "versao": versao_ts,
                   "task": na_bib},
        "avisos": _avisos_da_task(task, it),
        "protocolos": [p for p in protocolos],
        "arrasta": list(md.ao_ligar(task)),
        "motor": False, "travada": bool(travada),
    })
    import radai_task_help
    radai_task_help.completar_item(it)
    from radai_fontes_v9 import FONTES
    if task in FONTES:
        from radai_models import MODELOS as pesos
        from radai_v9_motores import CAIXA_DA_VESICULA, MODELOS, disponivel
        peso, treinador, _ = MODELOS[task]
        dataset = treinador.split("/", 1)[0]
        it["modelo"] = {"nome": FONTES[task], "versao": pesos[peso]["versao_publicada"], "task": dataset}
        it["datasets"] = [int(dataset.split("_", 1)[0].removeprefix("Dataset"))]
        it["ficha"] = [
            {"rot": "conjunto de dados", "val": dataset, "frase": False},
            {"rot": "tempo contra a base", "val": "não medido", "frase": True},
        ]
        instalado, motivo = disponivel(task)
        campo_inteiro = task == "cads_556_prostate" and CAIXA_DA_VESICULA is None
        it["permitida"] = bool(instalado)
        it["bloqueio_do_peso"] = "Peso indisponível" if not instalado else ""
        it["avisos"] = ([motivo] if not instalado else []) + (
            [md.AVISO_CADS_TC_INTEIRA] if campo_inteiro else [])
        if task == "cads_556_prostate":
            it["estruturas"] = sorted(set(it["estruturas"]) | {"prostate"})
            it["avisos"].append(md.AJUDA_PROSTATA_CADS)
            if instalado and not campo_inteiro:
                it["avisos"].append("A CADS 556 processa o recorte da pelve uma única vez para as estruturas selecionadas.")
    return it


def _item_dos_niveis(modalidade="CT"):
    md = _md()
    if md._modalidade(modalidade) != "CT":
        return None
    m = md.MOT_POR_COD.get("hnlnl") or {}
    protos = [p["cod"] for p in md.protocolos_de(modalidade)
              if "hnlnl" in (p.get("motores") or ())]
    try:
        import radai_models
        inst = bool(radai_models.estado_do_modelo("hnlnl").get("instalado"))
    except Exception:
        inst = None
    return {"task": CHAVE_DOS_NIVEIS, "rotulo": m.get("rotulo") or u"hnlnl",
            "caixa": m.get("caixa") or m.get("rotulo") or u"",
            "motor": True, "achado": False, "alerta_anatomico": True, "permitida": True,
            "instalado": inst, "ajuda": m.get("ajuda") or u"",
            "estruturas": _estruturas_dos_niveis(),
            "estruturas_fonte": u"motor",
            "alimenta": "entrega", "arquivo": "RTSTRUCT",
            "modelo": {"nome": u"níveis cervicais (Weissmann et al. 2023)",
                       "versao": None, "task": "hnlnl"},
            "avisos": ["Os níveis cervicais são uma sugestão anatômica não aprovada, com os nomes de Grégoire, para revisão médica."],
            "protocolos": protos, "arrasta": [],
            "velocidade": None, "velocidade_rotulo": u"", "ficha": [],
            "travada": False}


def _estruturas_dos_niveis():
    try:
        import radai_hnlnl as _hn
        return list(_hn.NIVEIS_STUDY)
    except Exception:
        return []


MODELO_DOS_MOTORES_DO_FULL = {
    "cranio_ct": (u"CT Brain Segmentation Radiotherapy (Buti et al. 2025)",
                  "cranio_buti"),
}
AVISO_DOS_MOTORES_DO_FULL = {
    "cranio_ct": u"só sai com o encéfalo no campo; tronco e quiasma vão também "
                 u"ao STUDY",
}


def _itens_dos_motores_do_full(modalidade="CT"):
    md = _md()
    if md._modalidade(modalidade) != "CT":
        return []
    try:
        import radai_motores_full as _rmf
        no_full = _rmf.estruturas_no_full()
    except Exception:
        no_full = {}
    fora = []
    for cod in CHAVES_DOS_MOTORES_DO_FULL:
        m = md.MOT_POR_COD.get(cod) or {}
        protos = [p["cod"] for p in md.protocolos_de(modalidade)
                  if cod in (p.get("motores") or ())]
        nome, ident = MODELO_DOS_MOTORES_DO_FULL[cod]
        try:
            import radai_models
            inst = bool(radai_models.estado_do_modelo(ident).get("instalado"))
        except Exception:
            inst = None
        fora.append({
            "task": cod, "rotulo": m.get("rotulo") or cod,
            "caixa": m.get("caixa") or m.get("rotulo") or u"",
            "motor": True, "achado": False, "permitida": True,
            "instalado": inst, "ajuda": m.get("ajuda") or u"",
            "estruturas": list(no_full.get(cod, ())),
            "estruturas_fonte": u"motor",
            "alimenta": "entrega", "arquivo": "RTSTRUCT",
            "modelo": {"nome": nome, "versao": None, "task": cod},
            "avisos": [AVISO_DOS_MOTORES_DO_FULL[cod]],
            "protocolos": protos, "arrasta": [],
            "velocidade": "slow" if m.get("lento") else None,
            "velocidade_rotulo": u"~slow" if m.get("lento") else u"",
            "ficha": [], "travada": False})
    return fora


def comparacao_da_tela(modalidade="CT"):
    md = _md()
    mod = md._modalidade(modalidade)
    try:
        import engine
        alimentam = tuple(engine.motores_que_alimentam())
    except Exception:
        alimentam = None
    fora = []
    for c in COMPARACAO_DA_TELA:
        it = {"cod": c["cod"], "rotulo": c["rotulo"], "so_tc": c["so_tc"],
              "velocidade": None, "velocidade_rotulo": u"",
              "velocidade_fonte": u""}
        if (md.MOT_POR_COD.get(c["cod"]) or {}).get("lento"):
            it.update({"velocidade": "slow",
                       "velocidade_rotulo": u"~slow",
                       "velocidade_fonte": FONTE_DA_VELOCIDADE_DO_MOTOR})
        try:
            import radai_models
            em = radai_models.estado_do_modelo(c["modelo"])
            it["instalado"] = bool(em.get("instalado"))
            it["licenca"] = em.get("licenca") or u""
        except Exception:
            it["instalado"], it["licenca"] = None, u""
        if c["cod"] == "mse":
            from pathlib import Path
            import radai_models
            import radai_moose
            raiz = Path(radai_models.pasta_do_modelo("moose"))
            it["tarefas"] = []
            for cod, modelo in MODELOS_DE_COMPARACAO_MOOSE.items():
                registro = radai_moose.MODELOS[modelo]
                pasta = raiz / registro["pasta"] / registro["treinador"]
                pronta = all((pasta / nome).is_file() for nome in
                             ("dataset.json", "plans.json", "fold_all/checkpoint_final.pth"))
                it["tarefas"].append({"cod": cod, "task": registro["pasta"].split("_", 1)[0], "instalado": pronta,
                                      "rotulo": "Composição corporal"})
            it["instalado"] = any(t["instalado"] for t in it["tarefas"])
        pode = (mod == "CT") or not c["so_tc"]
        it["disponivel"] = bool(pode)
        it["porque_nao"] = (u"" if pode else
                            u"só em TC: os pesos deste modelo são de "
                            u"tomografia")
        fora.append(it)
    return fora


def custo_das_tasks_3d(tasks, device="auto"):
    import radai_review as revisao
    import radai_tasks
    unicas = tuple(dict.fromkeys(tasks))
    bases = sum(radai_tasks.peso_em_bases(t) for t in unicas)


    minutos = {}
    pedido = str(device or "auto").lower()
    dispositivos = (("cpu",) if pedido == "cpu" else ("gpu",)
                    if pedido == "gpu" or pedido.startswith("cuda") else ("cpu", "gpu"))
    for nome in dispositivos:
        valor, _ = revisao.estimativa(1, bases, nome)
        if valor is not None:
            minutos[nome] = valor
    return {"tasks": len(unicas), "bases": round(bases, 2), "minutos": minutos}


def _expansao_do_protocolo(p):
    """Escolhas que o protocolo abre na tela quando é ligado."""
    if p.get("expande") != "vertebras":
        return {}
    import radai_vertebras as v
    return {"vertebras": [[c for c in v.CODIGOS if c[0] == letra] for letra in ("C", "T", "L", v.SACRO)],
            "cores_alvo": [list(c) for c in v.VERMELHOS],
            "com_corpo": [c for c in v.CODIGOS if c not in v.SEM_CORPO] if p["cod"] == "coluna" else []}


def opcoes_da_tela(modalidade="CT"):
    from radai_velocidade_tc import esforco_atual
    md = _md()
    mod = md._modalidade(modalidade)
    permitidas, achados, entregues = None, (), None
    recorte = recorte_no_corpo_da_estacao()
    try:
        import engine
        permitidas = getattr(engine, "TASKS_PERMITIDAS", None)
        achados = tuple(getattr(engine, "TASKS_DE_ACHADO", ()) or ())
        if recorte is None:
            recorte = getattr(engine, "RECORTE_NO_CORPO_PADRAO", None)
        inv = {}
        for _amigavel, _fontes in (getattr(engine, "TS_MAP", {}) or {}).items():
            for _t in (_fontes or {}):
                inv[_t] = inv.get(_t, 0) + 1
        entregues = {d["task"]: inv.get(d["task"], 0)
                     for d in (_catalogo_de_tasks() or ())}
    except Exception:
        pass
    cat = _catalogo_de_tasks()
    if cat:
        md.conferir_protocolos(cat, achados)
    try:
        import radai_tasks as _rt
        _vels = list(getattr(_rt, "VELOCIDADES", ()) or ())
        reservas = set(getattr(_rt, "RESERVAS", ()) or ())
        contraste = dict(getattr(_rt, "CONTRASTE_TASK", {}) or {})
    except Exception:
        _vels, reservas, contraste = [], set(), {}
    est = {}
    try:
        import radai_tasks as _rt
        for x in (_rt.estado() or ()):
            est[x.get("task")] = x
    except Exception:
        est = {}
    versao_ts = versao_do_totalsegmentator()
    protos = md.protocolos_de(mod, com_opcoes=True)
    if mod == "CT":
        import radai_musculos_ombro
        for p in protos:
            if p.get("expande") == "mama":
                p["bloqueio_drenagens"] = radai_musculos_ombro.disponivel()[1]
    por_task_prot = {}
    for p in protos:
        for t in p.get("tasks") or ():
            por_task_prot.setdefault(t, []).append(p["cod"])
    base = md.base_de(mod)
    por_nome = dict((d.get("task"), d) for d in (cat or ()))
    ordem = []
    for p in protos:
        for t in p.get("tasks") or ():
            if t not in ordem:
                ordem.append(t)
    avulsas, de_achado = [], []
    for d in (cat or ()):
        t = d.get("task")
        if (t in ordem or t == base or t in reservas
                or md._modalidade(d.get("modalidade")) != mod):
            continue
        (de_achado if t in achados else avulsas).append(t)
    tasks = []
    for t in ordem + avulsas + de_achado:
        d = por_nome.get(t)
        if d is None and cat:
            continue
        if d is not None and md._modalidade(d.get("modalidade")) != mod:
            continue
        tasks.append(dict(_item_da_tela(t, d, achados, permitidas, est, contraste,
                                        entregues, recorte, versao_ts,
                                        protocolos=por_task_prot.get(t, ())), oculta=t in DENTRO_DE_OUTRA_CHAVE))
    niveis = _item_dos_niveis(mod)
    if niveis is not None:
        tasks.append(niveis)
    if mod == "CT":
        import radai_pelve
        protos = list(protos)
        radai_pelve.estender(protos, tasks)
    if mod == "MR":
        import radai_neuro_rodar
        for p in protos:

            p["achados"] += [t for t in p["neuro"] if t in radai_neuro_rodar.ACHADOS]
            p["tasks"] += p["neuro"]
        radai_neuro_rodar.acertar_protocolos(protos)
        tasks.extend(radai_neuro_rodar.itens_da_tela(protos))
    tasks.extend(_itens_dos_motores_do_full(mod))
    if mod == "CT":
        import radai_models
        import radai_prv_da
        for cod, fonte in COMPLEMENTOS_CT.items():
            instalado = (radai_prv_da.instalado() if cod in (radai_prv_da.CHAVE, CORACAO_COMPLETO)
                         else bool(radai_models.estado_do_modelo(fonte.get("peso", cod)).get("instalado")))
            tasks.append({"task": cod, "rotulo": fonte["rotulo"], "estruturas": fonte["estruturas"],
                          "modelo": {"nome": fonte["modelo"], "task": fonte["task"]},
                          "protocolos": fonte["protocolos"], "complemento": True, "achado": False,
                          "acompanha": fonte.get("acompanha", ""), "leva": fonte.get("leva", []),
                          "instalado": instalado, "permitida": True, "alimenta": "entrega",
                          "arquivo": "RTSTRUCT STUDY", "avisos": [fonte["ajuda"]] +
                          ([] if instalado else ["Peso não instalado nesta estação."])})
    base_item = _item_da_tela(base, por_nome.get(base), achados, permitidas,
                              est, contraste, entregues, recorte, versao_ts,
                              travada=True)
    base_item["por_que_travada"] = POR_QUE_A_BASE_RODA_NA_RM if mod == "MR" else POR_QUE_A_BASE_RODA_SEMPRE
    fontes_breves = {"cranio_ct": "Buti", CHAVE_DOS_NIVEIS: "Weissmann",
                     "jhu_rectum": "Johns Hopkins", "moose_ribs": "MOOSE", "prv_da": "Braga",
                     "quiasma_hipofise": "Braga"}
    locais = {}
    for ident, (task, _, legenda) in CAPTURAS_LOCAIS.items():
        if _captura_local(ident):
            locais.setdefault(task, []).append((ident, legenda))
    for item in [base_item] + tasks:
        item["fonte_breve"] = fontes_breves.get(item["task"], (item.get("modelo") or {}).get("nome", ""))
        item["figuras"] = figuras_da_ajuda(item["task"], locais.get(item["task"], ()))
        if item.get("pelve"):
            item["figuras"].append({"url": "/api/lote/ajuda/" + item["task"],
                                    "legenda": "A linha pontilhada indica a referência opcional do protocolo completo.",
                                    "fonte": None})
        if mod == "CT" and (item is base_item or item["task"] in ("breasts", "trunk_cavities")):
            from radai_fast_i18n import ROWS
            amostra = "bowel" if item["task"] == "trunk_cavities" else "thorax"
            item["figuras"].append({"url": "/api/fast/preview/%s/2" % amostra,
                                    "legenda": ROWS[amostra+"Alt"][0], "fonte": None})
    protocolos_3d = []
    for p in md.protocolos_3d_de(mod):
        ts = list(md.tasks_do_estudo_3d((p["cod"],), mod, permitidas=permitidas,
                                        achados=achados, catalogo=cat))
        protocolos_3d.append({"cod": p["cod"], "rotulo": p["rotulo"], "ajuda": p.get("ajuda") or "",
                             "tasks": ts, "motores": list(p.get("motores") or ()),
                             "custo": custo_das_tasks_3d(ts, _CFG.get("device"))})
    comparacao = comparacao_da_tela(mod)
    ajudas = [x["cod"] for x in (*protos, *protocolos_3d, *comparacao)] + ["study", "full", "pp", "achados"] + (["mama_drenagens"] if mod == "CT" else []) + sorted({"peca_" + p["cod"] for x in protos for p in x.get("pecas") or ()})
    return {
        "modalidade": mod,
        "modos": [dict(m, ajuda=m["ajuda"] + (FORA_DO_AUTO_NA_TC if mod == "CT" and m["cod"] == md.MODO_AUTO else u""))
                  for m in MODOS_DA_TELA],
        "modo_de_fabrica": md.MODO_DE_FABRICA,
        "esforco": esforco_atual() if mod == "CT" else "maximo",
        "ajuda_dos_modos": AJUDA_DOS_MODOS,
        "base": base,
        "base_item": base_item,
        "protocolos": [dict(p, **_expansao_do_protocolo(p)) for p in protos],
        "tasks": tasks,
        "ao_ligar": dict((t, list(v))
                         for t, v in md.DEPENDENCIAS_AO_LIGAR.items()),
        "so_com": dict(md.SO_COM),
        "ligadas_de_fabrica": list(md.ligadas_de_fabrica(mod)),
        "protocolos_sem_extras_de_tronco": sorted(md.PROTOCOLOS_SEM_EXTRAS_DE_TRONCO),
        "comparacao": comparacao,
        "figuras_da_ajuda": {c: figuras_da_ajuda(c + "_rm" if mod != "CT" and c in ("study", "full", "pp", "achados") else c)
                             for c in ajudas},
        "categorias": [dict(c) for c in md.CATEGORIAS_DE_PROTOCOLO],
        "protocolos_3d": protocolos_3d,
        "velocidades": _vels,
        "chave_dos_niveis": CHAVE_DOS_NIVEIS,
        "protocolos_proprios": protocolos_proprios_da_tela(mod),
    }


def _vertebras_do_protocolo(p):
    """Vértebras soltas que o protocolo da estação entrega, na ordem da coluna."""
    import radai_sets as _rs
    import radai_vertebras as _vt
    chaves = set(_rs.selecao_do_protocolo(p)["chaves"])
    return [c for c in _vt.CODIGOS if _vt.chave(c) in chaves]


def protocolos_proprios_da_tela(modalidade="CT"):
    md = _md()
    mod = md._modalidade(modalidade)
    try:
        import radai_config as _c
        import radai_sets as _rs
        lista = _c.protocolos_proprios(mod)
    except Exception:
        return []
    _perm, achados = _achados_e_permitidas()
    a_declarar = set(achados or ()) - md.ACHADOS_SEM_DECLARAR
    fora = []
    for p in lista:
        p = dict(p or {})
        if not p.get("id") or md._modalidade(p.get("modalidade")) != mod:
            continue
        try:
            ts = _rs.tasks_do_protocolo(p)
            mot = _rs.motores_do_protocolo(p)
        except Exception:
            continue
        ach = [t for t in ts if t in a_declarar]
        do_neuro = neuro_da_escolha(dict(escolha_da_serie({"modo": md.MODO_PERSO, "modalidade": mod}),
                                         protocolo_proprio=p["id"])) if mod == "MR" else ()
        fora.append({"id": (u"%s" % p["id"])[:64],
                     "nome": u"%s" % (p.get("nome") or p["id"]),
                     "tasks": [t for t in ts if t not in ach] + list(do_neuro),
                     "motores": list(mot), "achados": ach,
                     "vertebras": _vertebras_do_protocolo(p),
                     "tem_achado": bool(ach),
                     "n_estruturas": len(p.get("estruturas") or ()),
                     "n_unioes": len(p.get("merges") or ())})
    return fora


POR_QUE_A_BASE_RODA_NA_RM = (
    "Na RM, a base roda sempre que há tarefa do corpo ligada: é dela que saem o contorno do corpo e os órgãos. "
    "Só com tarefas do encéfalo, ela fica desligada, e você pode ligar.")
POR_QUE_A_BASE_RODA_SEMPRE = (
    u"A base roda em toda série e não se desliga: é dela que saem a anatomia "
    u"que decide as outras tasks, o contorno do corpo e os órgãos do FULL. "
    u"Sem ela não há o que pós-processar.")


def _liga_por_omissao(motor):
    try:
        import engine
        return motor in engine.motores_que_alimentam()
    except Exception:
        return False



EXIGENCIAS_NA_PREVIA = {
    "ChestWall_L": {"tasks": ("trunk_cavities",), "torax": True,
                    "so_tc": True},
    "ChestWall_R": {"tasks": ("trunk_cavities",), "torax": True,
                    "so_tc": True},
    "breast_left": {"tasks": ("breasts",)},
    "breast_right": {"tasks": ("breasts",)},
    "bag_bowel_oar": {"tasks": ("trunk_cavities",)},
    "Skin": {"tasks": ("base",), "so_tc": True},
    "rectum": {"estruturas": ("colon",)},
    "parotid_gland_left": {"tasks": ("cubero_hn",), "so_tc": True},
    "parotid_gland_right": {"tasks": ("cubero_hn",), "so_tc": True},
}


def _tasks_da_estrutura(nome, engine=None):
    try:
        import engine as _e
        engine = engine or _e
    except Exception:
        return set()
    fora = set()
    from radai_fontes_v9 import ELEITAS
    fora.update(task for task, rotulos in ELEITAS.items() if nome in rotulos)
    if nome == "esophagus_cervical":
        fora.add("total_v3")
    if nome.startswith("vertebrae_"):
        from radai_output import rotulos_da_task_marcada
        if nome in rotulos_da_task_marcada("vertebrae_mr"):
            fora.add("vertebrae_mr")
    for f in ((engine.TS_MAP or {}).get(nome) or {}):
        fora.add(f)
    for task, labels in ROTULOS_ADICIONAIS_NO_STUDY.items():
        if nome in labels:
            fora.add(task)
    for parte in (getattr(engine, "COMPOSTOS", {}) or {}).get(nome) or ():
        if parte != nome:
            fora |= _tasks_da_estrutura(parte, engine)
    return fora


ROTULOS_ADICIONAIS_NO_STUDY = {
    'lung_nodules': ('lung_nodules',),
    'lung_vessels': ('lung_arteries', 'lung_veins'),
    'liver_segments_mr': tuple('liver_segment_%d' % i for i in range(1, 9)),
    'liver_lesions_mr': ('liver_lesions',),
}


def _roda(task_ou_familia, rodam):
    try:
        import radai_tasks as _rt
        fam = _rt.familia_da_task
    except Exception:
        fam = lambda t: t
    alvo = fam(task_ou_familia)
    return any(t == task_ou_familia or fam(t) == alvo for t in rodam)


def _estrutura_possivel(nome, rodam, engine):
    for alt in str(nome).split("|"):
        fontes = _tasks_da_estrutura(alt, engine)
        if any(_roda(f, rodam) for f in fontes):
            return True
    return False


CONDICAO_DA_REGIAO_NA_PREVIA = {
    "pelve": u"só com a pelve identificada",
    None: u"só com a região identificada pela anatomia",
}
CONDICAO_DO_ENCEFALO_NA_PREVIA = u"só com o encéfalo no campo"
CONDICAO_DO_PESCOCO_NA_PREVIA = u"só com o pescoço confirmado"
REGIAO_DO_PESCOCO_NA_PREVIA = "pescoco"


def _tasks_com_portao(regiao, engine):
    return set(t for t, r in (getattr(engine, "REGIAO_DA_TASK", None)
                              or {}).items() if r == regiao)


def so_com_o_pescoco(k, rodam, engine):
    presas = _tasks_com_portao(REGIAO_DO_PESCOCO_NA_PREVIA, engine)
    if not presas:
        return False
    ex = EXIGENCIAS_NA_PREVIA.get(k)
    if ex is not None and ex.get("tasks"):
        return any(t in presas for t in ex["tasks"])
    fontes = set()
    for alt in str(k).split("|"):
        fontes |= _tasks_da_estrutura(alt, engine)
    vivas = [f for f in fontes if _roda(f, rodam)]
    return bool(vivas) and all(f in presas for f in vivas)


def estruturas_dos_motores_no_oar(modo, modalidade, motores, oar_fora=()):
    md = _md()
    if md._modalidade(modalidade) != "CT":
        return []
    try:
        import engine
        import radai_motores_full as _rmf
        import radai_sets as _rs
        no_oar = _rmf.estruturas_no_oar()
    except Exception:
        return []
    permitidos = _rs.PERMITIDOS_NO_OAR
    fora = []
    for cod in md.MOTORES_NO_FULL:
        if not (motores or {}).get(cod):
            continue
        for k in no_oar.get(cod, ()):
            if k not in permitidos or k in set(oar_fora or ()):
                continue
            try:
                nome = engine.nome_clinico(k)
            except Exception:
                nome = k
            fora.append({"chave": k, "nome": nome, "construcao": False,
                         "condicao": CONDICAO_DO_ENCEFALO_NA_PREVIA})
    return fora

CHAVE_DO_HEART_AI_NA_PREVIA = "heart"
VARIANTE_DO_HEART_AI_NA_PREVIA = {
    "com": u"com pericárdio",
    "desligada": u"sem pericárdio: a cavidade do tronco foi desligada",
    "rm": u"sem pericárdio: na RM a cavidade do tronco não roda",
}


def _variante_do_heart_ai(modalidade, rodam):
    md = _md()
    if md._modalidade(modalidade) != "CT":
        return False, VARIANTE_DO_HEART_AI_NA_PREVIA["rm"]
    if _roda(md.TASK_DO_PERICARDIO, rodam):
        return True, VARIANTE_DO_HEART_AI_NA_PREVIA["com"]
    return False, VARIANTE_DO_HEART_AI_NA_PREVIA["desligada"]


def estruturas_do_oar_possiveis(modo, tasks, modalidade="CT", torax=None,
                                oar_fora=(), regioes=None):
    md = _md()
    try:
        import engine
        import radai_sets as _rs
    except Exception:
        return [], []
    mod = md._modalidade(modalidade)
    base = md.base_de(mod)
    rodam = [base] + [t for t in (tasks or ()) if t and t != base]
    lista = set(_rs.PERMITIDOS_NO_OAR)
    if mod == "CT":
        from radai_fontes_v9 import ELEITAS
        for task in set(rodam).intersection(ELEITAS):
            lista.update(ELEITAS[task])
    if "lung_nodules" in rodam:
        lista.add("lung_nodules")
        if "lung_vessels" in rodam:
            lista.update(ROTULOS_ADICIONAIS_NO_STUDY["lung_vessels"])
    if mod == "MR":
        for task in ("liver_segments_mr", "liver_lesions_mr"):
            if task in rodam:
                lista.update(ROTULOS_ADICIONAIS_NO_STUDY[task])
    if mod == "MR":
        lista.difference_update(("iliopsoas_left", "iliopsoas_right"))
    saidas = {}
    for c in getattr(engine, "CONSTRUCOES", ()) or ():
        for k in (c.get("saidas") or {}):
            saidas[k] = c
    possiveis = []
    for k in sorted(lista):
        ex = EXIGENCIAS_NA_PREVIA.get(k)
        c = saidas.get(k)
        if ex is not None:
            if ex.get("so_tc") and mod != "CT":
                continue
            ok = all(_roda(base if t == "base" else t, rodam)
                     for t in ex.get("tasks") or ())
            ok = ok and all(_estrutura_possivel(n, rodam, engine)
                            for n in ex.get("estruturas") or ())
            if ex.get("torax"):
                if torax is not True and regioes is not None \
                        and "torax" not in set(regioes):
                    ok = False
            if not ok:
                continue
        elif c is not None:
            if c.get("exige_hu") and mod != "CT":
                continue
            if not all(_estrutura_possivel(n, rodam, engine)
                       for n in (c.get("exige") or ())):
                continue
        elif not _estrutura_possivel(k, rodam, engine):
            continue
        _reg_exigida = (getattr(engine, "REGIAO_EXIGIDA_NO_OAR", {})
                        or {}).get(k)
        if (_reg_exigida and regioes is not None
                and _reg_exigida not in set(regioes)):
            continue
        if (regioes is not None and "cabeca_pescoco" not in set(regioes)
                and so_com_o_pescoco(k, rodam, engine)):
            continue
        if k in (getattr(engine, "FORA_DO_OAR_NA_MODALIDADE", None)
                 or {}).get(mod, ()):
            continue
        possiveis.append(k)
    _subst = dict(getattr(_rs, "MESMA_ROI_NO_OAR", None) or {})
    possiveis = [k for k in possiveis
                 if not any(v == k and s in possiveis
                            for s, v in _subst.items())]
    tiradas = set()
    if oar_fora:
        try:
            import radai_output as _ro
            perm, _tir = _ro.permitidos_do_oar(oar_fora, engine=engine, adicionais=possiveis)
            tiradas = set(k for k in possiveis if k not in set(perm))
        except Exception:
            tiradas = set(k for k in possiveis if k in set(oar_fora))

    def _item(k):
        try:
            nome = engine.nome_clinico(k)
        except Exception:
            nome = k
        it = {"chave": k, "nome": nome,
              "construcao": bool(k in saidas or k in EXIGENCIAS_NA_PREVIA)}
        _cod = (getattr(engine, "REGIAO_EXIGIDA_NO_OAR", {}) or {}).get(k)
        if _cod and regioes is None:
            it["condicao"] = CONDICAO_DA_REGIAO_NA_PREVIA.get(
                _cod, CONDICAO_DA_REGIAO_NA_PREVIA[None])
        elif so_com_o_pescoco(k, rodam, engine):
            it["condicao"] = CONDICAO_DO_PESCOCO_NA_PREVIA
        if k == CHAVE_DO_HEART_AI_NA_PREVIA:
            it["pericardio"], it["variante"] = _variante_do_heart_ai(mod,
                                                                     rodam)
        return it
    return ([_item(k) for k in possiveis if k not in tiradas],
            [_item(k) for k in possiveis if k in tiradas])


ROTULO_DO_MAPA_3D = u"mapa de rótulos das Reconstruções 3D"


def arquivos_da_escolha(serie, tasks=(), motores=None):
    md = _md()
    import radai_sets as _rs
    e = escolha_da_serie(serie)
    s = serie or {}
    data = _rs.data_do_nome(s)
    curto = str(s.get("curto") or (s.get("uid") or u"")[-8:] or u"serie")

    def _arq(cod):
        reg = _rs.POR_COD.get(cod) or {}
        try:
            nome = _rs.nome_do_arquivo(cod, data, curto)
        except Exception:
            nome = u"RS_RadAI_%s%s_%s.dcm" % (reg.get("infixo", u""),
                                             data or _rs.SEM_DATA, curto)
        return {"cod": cod, "nome": reg.get("rotulo_curto") or cod,
                "arquivo": nome, "entregue": bool(reg.get("entregue"))}
    full = e["anatomia_geral_full"]
    # GUARDA: o STUDY é sempre gravado; FULL e cada comparador ligado são arquivos a mais.
    arquivos = [_arq("oar")] + ([_arq("full")] if full else [])
    arquivos += [_arq(f) for f in FONTES_DE_COMPARACAO if (e.get("comparacao") or {}).get(f)]
    return [dict(arq, entregue=True) for arq in arquivos]


from radai_sets import FONTES_DE_COMPARACAO


def fonte_de_comparacao(chave):
    c = str(chave or "")
    f = c.split(":", 1)[0]
    return f if ":" in c and f in FONTES_DE_COMPARACAO else None


FALTA_PECA = "%s depende de estrutura que não sai nesta série: %s."


def estruturas_do_protocolo_na_previa(protocolo, oar_fora=()):
    import radai_sets as _rs
    try:
        import engine
        _nome = engine.nome_clinico
    except Exception:
        _nome = lambda k: k
    sel = _rs.selecao_do_protocolo(protocolo)
    import radai_output
    permitidos, unioes = radai_output.filtro_study_modalidade(
        sel['chaves'], sel['unioes'], _md()._modalidade(protocolo.get('modalidade')))
    sel = dict(sel, chaves=[k for k in permitidos if not k.startswith("neuro:")], unioes=unioes)
    tiradas = set(oar_fora or ())
    ests, fora = [], []
    for k in sel["chaves"]:
        it = {"chave": k, "nome": _nome(k), "construcao": False}
        (fora if k in tiradas else ests).append(it)
    das_unioes, fora_das_unioes = _unioes_na_previa(sel["unioes"], _nome, tiradas)
    return ests + das_unioes, fora + fora_das_unioes


def _unioes_na_previa(unioes, _nome, tiradas=()):
    ests, fora = [], []
    for u in unioes:
        chave = u"uniao:%s" % u["nome"]
        item = {"chave": chave, "nome": u["nome"], "construcao": True,
                "uniao": True, "de": [_nome(k) for k in u["de"]], "insumos": list(u["de"])}
        if u.get("vazia"):
            item.update(vazia=True, variante=u"∅")
        elif u.get("derivada"):
            import radai_derivadas
            item.update(derivada=True, variante=radai_derivadas.rotulo_curto(u["derivada"]))
        (fora if chave in tiradas else ests).append(item)
    return ests, fora


def _com_os_nomes_proprios(ests, fora):
    import radai_sets as _rs
    proprios = _rs.nomes_proprios_em_vigor()
    if not proprios:
        return ests, fora
    todos = list(ests) + list(fora)
    aceitos, _r = _rs.validar_nomes_proprios(
        proprios, [x["nome"] for x in todos if not x.get("uniao")],
        outros=[x["nome"] for x in todos if x.get("uniao")])

    def _troca(x):
        if x.get("uniao") or x["nome"] not in aceitos:
            return x
        return dict(x, nome=aceitos[x["nome"]], nome_padrao=x["nome"])
    return [_troca(x) for x in ests], [_troca(x) for x in fora]


def previa_da_entrega(serie):
    md = _md()
    s = dict(serie or {})
    e = escolha_da_serie(s)
    mod = e["modalidade"]
    permitidas, achados = _achados_e_permitidas()
    cat = _catalogo_de_tasks()
    tasks, _origem = tasks_iniciais(s, None)
    tasks = list(tasks)
    paradas = []
    from radai_output import VASOS_DO_NODULO
    do_pulmao = VASOS_DO_NODULO | {"lung_nodules"}
    if do_pulmao.intersection(e["oar_fora"]):
        com_tudo = dict(s, oar_fora=[k for k in e["oar_fora"] if k not in do_pulmao])
        paradas = [t for t in tasks_iniciais(com_tudo, None)[0] if t not in tasks]
    possiveis = []
    if e["modo"] == md.MODO_AUTO:
        possiveis = list(md.tasks_da_topografia(
            md.TOPOGRAFIAS, mod, permitidas=permitidas, achados=achados,
            catalogo=cat)[1:])
        possiveis += [t for t in md.tasks_do_nodulo(md.TOPOGRAFIAS, mod, permitidas, cat) if t not in possiveis]
    if mod == "MR" and not e["protocolo_proprio"]:
        possiveis += [t for t in ("liver_segments_mr", "liver_lesions_mr") if t not in tasks + possiveis]
    todas = tasks + [t for t in possiveis if t not in tasks]
    mot, _o = motores_da_serie(s)
    if e["modo"] == md.MODO_AUTO and mod == "CT":
        mot = dict(mot, hnlnl=True)
        for _c in md.motores_do_auto(md.TOPOGRAFIAS, mod):
            mot[_c] = True
    arquivos = arquivos_da_escolha(s, todas, mot)
    so_do_estudo = set(tasks_so_do_estudo(s))

    _niv = ([CHAVE_DOS_NIVEIS] if (mot.get(CHAVE_DOS_NIVEIS)
                                   and not niveis_so_do_estudo(s)) else [])

    so_do_full = {"lung_vessels"} if e["anatomia_geral_full"] else set()
    ests, fora = estruturas_do_oar_possiveis(
        e["modo"], [t for t in todas if t not in so_do_estudo | so_do_full] + _niv, mod,
        torax=torax_pedido(s), oar_fora=e["oar_fora"])
    _ja = set(x["chave"] for x in ests)
    from radai_quiasma import SO_DAQUI
    for x in estruturas_dos_motores_no_oar(e["modo"], mod, mot):
        if x["chave"] not in _ja and (x["chave"] not in SO_DAQUI or quiasma_solicitado(e)):
            (fora if x["chave"] in e["oar_fora"] else ests).append(x)
    if _niv:
        import engine
        import radai_output
        adicionais = radai_output.niveis_no_study(
            e["modo"], mod, e["protocolos"],
            niveis_pedidos=niveis_pedidos_no_study(e))
        permitidos, _tiradas = radai_output.permitidos_do_oar(
            e["oar_fora"], engine=engine, adicionais=adicionais)
        for chave in sorted(adicionais):
            item = {"chave": chave, "nome": engine.nome_clinico(chave),
                    "construcao": False, "condicao": CONDICAO_DO_PESCOCO_NA_PREVIA}
            (ests if chave in permitidos else fora).append(item)
    if "sbrt_figado" in e["protocolos"] and "liver_segments" in tasks:
        import engine
        import radai_output
        adicionais = {"liver_segment_%d" % i for i in range(1, 9)}
        permitidos, _tiradas = radai_output.permitidos_do_oar(
            e["oar_fora"], engine=engine, adicionais=adicionais)
        existentes = {x["chave"] for x in ests + fora}
        for chave in sorted(adicionais - existentes):
            item = {"chave": chave, "nome": engine.nome_clinico(chave),
                    "construcao": False, "condicao": ""}
            (ests if chave in permitidos else fora).append(item)
    _pp = protocolo_proprio_da_escolha(e)
    prv_do_protocolo = mod == "CT" and bool(
        set(e["protocolos"]) & set(COMPLEMENTOS_CT["prv_da"]["protocolos"]))
    prv_em_uniao = False
    avisos_protocolo = []
    if e.get("mama_drenagens"):
        import radai_musculos_ombro
        tem_a_rede, motivo = radai_musculos_ombro.disponivel()
        if not tem_a_rede:
            avisos_protocolo.append(motivo)
    if _pp is not None:
        _pp = dict(_pp, modalidade=mod)
        ests, fora = estruturas_do_protocolo_na_previa(_pp, e["oar_fora"])
        if e["personalizado_derivado"]:
            import radai_output
            sem = set()
            for t, chaves in (("lung_nodules", {"lung_nodules"}), ("lung_vessels", radai_output.VASOS_DO_NODULO)):
                if e["tasks"].get(t) == 0:
                    sem |= chaves
            ests = [it for it in ests if not sem.intersection(it.get("insumos") or [it["chave"]])]
        prv_do_protocolo = any(it["chave"] == "prv_da" for it in ests)
        prv_em_uniao = any("prv_da" in it.get("insumos", ()) for it in ests)
        import radai_pelve
        if radai_pelve.pedidos_pessoais(_pp) and not radai_pelve.disponivel():
            avisos_protocolo.append("Entrega parcial. " + radai_pelve.INDISPONIVEL + radai_pelve.ONDE_INSTALAR)
            ests = [it for it in ests if not ({it["chave"], *it.get("insumos", ())} & radai_pelve.CHAVES_PESSOAIS.keys())]
        if mod == "MR":
            ests = [x for x in ests if x['chave'] not in ("iliopsoas_left", "iliopsoas_right")]
    import radai_sets
    import radai_output
    import engine
    inclusas = set()
    for task in set(e["tasks_marcadas"]) | set(tasks_so_do_estudo(s)):
        if task in COMPLEMENTOS_CT and mod == "CT" and not e["anatomia_geral_full"]:
            if task == "moose_ribs":
                from radai_study_modelos import COSTELAS
                inclusas.update(COSTELAS)
            elif task == "jhu_rectum":
                inclusas.add("rectum")
            elif task == CORACAO_COMPLETO or (task == "quiasma_hipofise" and mot.get("cranio_ct")):
                inclusas.update(radai_output.rotulos_da_task_marcada(task))
        elif task in todas:
            inclusas.update(radai_output.rotulos_da_task_marcada(task))
    if e["protocolos_3d"]:
        for task in (set(tasks) & set(md.tasks_do_estudo_3d(e["protocolos_3d"], mod))) - {md.base_de(mod)}:
            inclusas.update(radai_output.rotulos_da_task_marcada(task))
    escopo = escopo_da_escolha(dict(e, anatomia_geral_full=False))
    if escopo is not None:


        for task in tasks:
            inclusas.update((escopo - radai_sets.PERMITIDOS_NO_OAR).intersection(
                radai_output.rotulos_da_task_marcada(task)))
    import radai_vertebras
    so_marcadas = e["vertebras_so_marcadas"]
    vertebras = (radai_vertebras.chaves(e["vertebras_alvo"]) if so_marcadas else
                 radai_vertebras.lista(e["vertebras_alvo"]) if radai_vertebras.PROTOCOLOS.intersection(e["protocolos"]) else ())
    if so_marcadas:
        ficam = radai_vertebras.so_as_marcadas({x["chave"] for x in ests + fora}, e["vertebras_alvo"])
        ests, fora = ([x for x in lado if x["chave"] in ficam] for lado in (ests, fora))
    existentes = {x["chave"] for x in ests + fora}
    das_vertebras = {*vertebras, *radai_vertebras.chaves(radai_vertebras.CODIGOS)} if vertebras else set()
    if so_marcadas:
        das_vertebras |= inclusas - radai_vertebras.so_as_marcadas(inclusas, ())
    for chave in sorted(inclusas - existentes - das_vertebras) + [k for k in vertebras if k not in existentes]:
        item = {"chave": chave, "nome": engine.nome_clinico(chave)}
        (fora if chave in e["oar_fora"] else ests).append(item)
    if not set(e["protocolos"]) & {"sbrt", "sbrt_pulmao", "sbrt_figado"}:
        proibidas = set(radai_sets.SO_NOS_SBRT)
        if _pp is not None:
            selecionadas, _, _ = radai_output.permitidos_do_protocolo(_pp)
            proibidas.difference_update(selecionadas)
        if "moose_ribs" in e["tasks_marcadas"]:
            proibidas -= {"ribs_left", "ribs_right"}
        ests = [x for x in ests if x["chave"] not in proibidas]
        fora = [x for x in fora if x["chave"] not in proibidas]
    if _pp is None:
        so_pedidas = radai_output.fora_sem_protocolo(e["protocolos"], e["protocolos_3d"], e["tasks_marcadas"],
                                                     modo=e["modo"], modalidade=mod)
        ests = [x for x in ests if x["chave"] not in so_pedidas]
        fora = [x for x in fora if x["chave"] not in so_pedidas]
    if escopo is not None:
        ests = [it for it in ests if it["chave"] in escopo or it["chave"] in vertebras]
        fora = [it for it in fora if it["chave"] in escopo or it["chave"] in vertebras]
    do_neuro = neuro_da_escolha(e)
    if do_neuro:
        import radai_neuro_rodar
        if sem_a_base(e):
            ests, fora = ([it for it in lado if it.get("uniao")] for lado in (ests, fora))
        elif e.get("unioes_de"):
            import radai_sets
            das_unioes = _unioes_na_previa(radai_sets.selecao_do_protocolo(_protocolo_das_unioes(e))["unioes"],
                                           engine.nome_clinico, set(e["oar_fora"]))
            ests, fora = ests + das_unioes[0], fora + das_unioes[1]
        nao_pedidas = set(neuro_fora(e)) - set(e["oar_fora"])
        for k, nome in radai_neuro_rodar.estruturas(do_neuro).items():
            if k not in nao_pedidas:
                (fora if k in e["oar_fora"] else ests).append({"chave": k, "nome": nome})
        do_neuro = dict(radai_neuro_rodar.tempo(do_neuro, _CFG.get("device")))
        do_neuro["minutos"] = radai_neuro_rodar.minutos(do_neuro.pop("segundos"))
        if not radai_neuro_rodar.disponiveis().issuperset(neuro_da_escolha(e)):
            avisos_protocolo.append("Entrega parcial. " + radai_neuro_rodar.INDISPONIVEL + radai_neuro_rodar.ONDE_INSTALAR)
    do_encefalo = {k for k in insumos_das_unioes(e) if k.startswith("neuro:")}
    if do_encefalo:
        import radai_neuro_rodar
        prontas = set(neuro_da_escolha(e)) & radai_neuro_rodar.disponiveis()
        faltam = do_encefalo - set(radai_neuro_rodar.estruturas(prontas))
        for it in ests:
            sem = [engine.nome_clinico(k) for k in it.get("insumos") or () if k in faltam]
            if sem:
                avisos_protocolo.append(FALTA_PECA % (it["nome"], ", ".join(sem)))
    pedido_pelve = e.get("pelve_c19") or {}
    if pedido_pelve.get("perfil"):
        import radai_pelve
        if radai_pelve.disponivel():
            ja = {it["chave"] for it in ests + fora}
            for nome in radai_pelve.entregas(pedido_pelve["perfil"], pedido_pelve["avulsa"],
                                             pedido_pelve.get("drenagens", True), pedido_pelve.get("somar")):
                if nome[:-3] not in ja:
                    (fora if nome[:-3] in e["oar_fora"] else ests).append({"chave": nome[:-3], "nome": nome})
        else:
            aviso = "Entrega parcial. " + radai_pelve.INDISPONIVEL + radai_pelve.ONDE_INSTALAR
            if aviso not in avisos_protocolo:
                avisos_protocolo.append(aviso)
    if e.get("mama_drenagens") and _pp is None:
        import radai_axila
        for nome in radai_axila.entregas(e["mama_drenagens"]):
            (fora if nome[:-3] in e["oar_fora"] else ests).append({"chave": nome[:-3], "nome": nome})
    if any(e["comparacao"].values()):
        import radai_moose
        import radai_nv_engine
        import radai_cads_engine
        import radai_terms
        fontes = {}
        if e["comparacao"].get("nv"):
            try:
                fontes["nv"] = {engine.PREFIXO_NV + radai_terms.normalizar(n)
                                for n in radai_nv_engine.classes()}
            except (OSError, ValueError):
                fontes["nv"] = set()
        if e["comparacao"].get("cads"):
            fontes["cads"] = set(radai_cads_engine.rotulos().values())
        if e["comparacao"].get("mse"):
            fontes["mse"] = {k for modelo in comparadores_moose(e) for k in radai_moose.estruturas_de(modelo)}
        for fonte, rotulos in fontes.items():
            prefixo = {"nv": "NV_", "cads": "CADS_", "mse": "MOOSE_"}[fonte]
            usados = set()
            for rotulo in sorted(rotulos - {"body", "external"} - set(engine.INDICE_26)):
                chave = fonte + ":" + rotulo
                nome = prefixo + engine.nome_clinico(rotulo, usados, sufixo="",
                                                     limite=engine.LIMITE_NOME-len(prefixo))
                (fora if chave in e["oar_fora"] else ests).append({"chave": chave, "nome": nome})


    ests = [it for it in ests if it["chave"] != "prv_da"]
    fora = [it for it in fora if it["chave"] != "prv_da"]
    coracao_na_entrega = mod == "CT" and any(it["chave"] == CHAVE_DO_HEART_AI_NA_PREVIA for it in ests)
    marcada_na_serie = "prv_da" in e["tasks_marcadas"]
    pedido_explicito = prv_do_protocolo or marcada_na_serie
    from radai_study_modelos import entregar_da
    plugin_disponivel = mod == "CT"
    da_autorizada = plugin_disponivel and _da_na_escolha(e)
    if not da_autorizada:

        ests = [it for it in ests if "prv_da" not in it.get("insumos", ())]
        fora = [it for it in fora if "prv_da" not in it.get("insumos", ())]
    prv_pedido = da_autorizada and entregar_da(
        _pp, coracao_na_entrega, prv_do_protocolo, marcada_na_serie)
    if plugin_disponivel and (coracao_na_entrega or pedido_explicito or "prv_da" in e["oar_fora"]):
        (ests if prv_pedido else fora).append({"chave": "prv_da", "nome": engine.nome_clinico("prv_da")})
    arq_oar = next((a for a in arquivos if a.get("entregue")), None)
    minutos_das_drenagens = None
    if e.get("mama_drenagens"):
        import radai_axila
        minutos_das_drenagens = radai_axila.minutos_a_mais(e["mama_drenagens"], _CFG.get("device"))
    anat = e["modo"] != md.MODO_PERSO
    if paradas:

        sem = {"lung_nodules"} & {*paradas} | (VASOS_DO_NODULO if "lung_vessels" in paradas else set())
        ests = [it for it in ests if it["chave"] not in sem]
        fora = [it for it in fora if it["chave"] not in sem]
        fora += [{"chave": k, "nome": engine.nome_clinico(k)}
                 for k in (("lung_nodules",) if "lung_nodules" in paradas else sorted(VASOS_DO_NODULO.intersection(e["oar_fora"])))]
    ests, fora = _com_os_nomes_proprios(ests, fora)
    custo = custo_das_tasks_3d(tasks, _CFG.get("device")) if e.get("protocolos_3d") else None
    pelve_prevista = ("pelve" in e["protocolos"] or "pelve" in (s.get("regioes") or ())
                      or _pp is not None or "jhu_rectum" in e["tasks_marcadas"])
    por_fonte = {}
    for it in ests:
        fonte = fonte_de_comparacao(it.get("chave"))
        if fonte:
            por_fonte.setdefault(fonte, []).append(it)
    ests = [it for it in ests if not fonte_de_comparacao(it.get("chave"))]
    for arq in arquivos:
        if arq["cod"] in FONTES_DE_COMPARACAO:
            arq["estruturas"] = sorted(por_fonte.get(arq["cod"], []), key=lambda x: str(x.get("nome")))
        elif arq["cod"] == "oar":
            arq["n"] = len(ests)
    arquivos = [a for a in arquivos if a["cod"] not in FONTES_DE_COMPARACAO or a.get("estruturas")]
    destinos_previstos = {it["chave"] for it in ests}
    destinos_previstos.update(k for it in ests for k in it.get("insumos", ()))
    from radai_study_modelos import COSTELAS
    return {"modo": e["modo"], "modalidade": mod, "custo_3d": custo, "avisos_protocolo": avisos_protocolo,
            "coracao_na_entrega": coracao_na_entrega,
            "complementos_previstos": {
                "prv_da": prv_pedido or (prv_em_uniao and da_autorizada),
                "moose_ribs": bool(destinos_previstos & COSTELAS),
                "jhu_rectum": pelve_prevista and "rectum" in destinos_previstos},
            "tasks": tasks, "tasks_depois_da_base": possiveis, "tasks_paradas": paradas,
            "motores": mot, "arquivos": arquivos,
            "oar": {"arquivo": arq_oar, "estruturas": ests, "fora": fora},
            **({"minutos_das_drenagens": minutos_das_drenagens} if minutos_das_drenagens else {}),
            **({"tempo_do_neuro": do_neuro, "base_opcional": base_opcional(e)} if do_neuro else {}),
            "depende_da_anatomia": True,
            "nota": ("Na TC, o AUTO seleciona as tarefas pela anatomia." + FORA_DO_AUTO_NA_TC
                     if e["modo"] == md.MODO_AUTO and mod == "CT" else
                     u"a base mede a anatomia da série e decide quais tasks "
                     u"rodam; aqui está o que esta escolha pode produzir"
                     if anat else
                     u"o que existe na série depende da anatomia: aqui está "
                     u"o que esta escolha pode produzir")}


def pos_refazivel(done):
    done = done or {}
    fora = {"refazivel": False, "motivo": u"", "receita_mudou": False}
    try:
        import engine as _e
        atual = getattr(_e, "VERSAO_DA_RECEITA_POS", u"")
    except Exception:
        atual = u""
    rec = done.get("receita_pos")
    fora["receita_mudou"] = bool(rec and atual and rec != atual)
    if str(done.get("modo") or u"") not in ("auto", "fast"):
        fora["motivo"] = u"Refaça a série personalizada com as novas escolhas."
        return fora
    import radai_pelve
    if radai_pelve.contem(done.get("structures")):
        fora["motivo"] = radai_pelve.SEM_CACHE
        return fora
    chaves = dict(done.get("cache_das_tasks") or {})
    if not chaves:
        fora["motivo"] = u"a entrega nao guardou o cache das tasks"
        return fora
    fora_do_ts = set(done.get("motores_fora_do_ts") or ())
    motores = done.get("cache_dos_motores") or {}
    try:
        import radai_cache_tasks as _ct
        ausentes = sorted(m for m in fora_do_ts if not _ct.caminho_motor_valido(motores.get(m)))
        if ausentes:
            fora["motivo"] = u"sem o cache dos motores %s nesta estação: refaça a série inteira" % ", ".join(ausentes)
            return fora
        if not _ct.armado():
            fora["motivo"] = u"o cache por task esta desligado nesta estacao"
            return fora
        agora = _ct.da_estacao(_e.RUNNER_TS if os.path.isfile(_e.RUNNER_TS) else None, _e.codigo_da_volta_a_grade())
        faltam = [t for t, c in chaves.items() if not _ct.serve(c, agora)]
    except Exception as e:
        fora["motivo"] = u"nao consegui ler o cache (%s)" % type(e).__name__
        return fora
    if faltam:
        fora["motivo"] = (u"sem o cache de %s nesta estacao: refaca a serie "
                          u"inteira" % u", ".join(sorted(faltam)))
        return fora
    fora["refazivel"] = True
    return fora


def _falharam_do_done(done):
    fora = []
    for f in (done or {}).get("tasks_falharam") or ():
        if isinstance(f, dict) and f.get("task"):
            fora.append({"task": u"%s" % f["task"],
                         "erro": u"%s" % (f.get("erro") or u""),
                         "classe": u"%s" % (f.get("classe") or u"")})
    return fora


def _situacao(s, marcadores):
    d = _situacao_dos_marcadores(s, marcadores)
    if marcadores and not s.get("zip"):
        try:
            import radai_guarda
            pronta = radai_guarda.resumo(s["pasta"], s["uid"]) or {}
        except Exception:
            pronta = {}
        if pronta.get("prontas"):
            d["pronta"] = {"rodada": pronta.get("rodada") or 0, "prontas": list(pronta["prontas"]),
                           "editadas": int(pronta.get("editadas") or 0)}
    return d


def _situacao_dos_marcadores(s, marcadores):
    d = {"situacao": "livre", "detalhe": ""}
    if not marcadores:
        return d
    try:
        _sem_rs = marcadores.get("sem_rtstruct")
        _afastado = marcadores.get("sem_rtstruct_afastado")
        sem_rs = bool((_sem_rs and _sem_rs(s["pasta"], s["uid"]))
                      or (_afastado and _afastado(s["pasta"], s["uid"])))
        if sem_rs:
            d = {"situacao": "refazer", "detalhe": ""}
        if (not sem_rs
                and marcadores["has_marker"](s["pasta"], s["uid"], "done")):
            reg = (marcadores.get("read_marker") or (lambda *a: None))(
                s["pasta"], s["uid"], "done") or {}
            fora = {"situacao": "concluida",
                    "detalhe": "%s · %s" % (reg.get("finished", ""),
                                            reg.get("machine", "")),
                    "pos": pos_refazivel(reg)}
            try:
                import radai_records as _rg_s
                _falt = _rg_s.nomes_do_faltou(reg)
            except Exception:
                _falt = []
            if _falt:
                fora["faltou"] = _falt[:60]
            return fora
        if marcadores["has_marker"](s["pasta"], s["uid"], "lock"):
            reg = (marcadores.get("read_marker") or (lambda *a: None))(
                s["pasta"], s["uid"], "lock") or {}
            # GUARDA: a trava do Watcher cede no fim da tarefa em curso; a série continua livre para o pedido da pessoa.
            if reg.get("origem") == "watcher":
                return d
            quem = reg.get("machine", "?")
            desde = reg.get("start", "?")
            diag = marcadores.get("diagnostico")
            if diag:
                try:
                    estado, dado = diag(s["pasta"], s["uid"])
                except Exception:
                    estado, dado = "trabalhando", {}
                if estado in ("travado", "morto"):
                    import time as _t
                    hb = float(dado.get("heartbeat") or 0)
                    min_parado = (_t.time() - hb) / 60.0 if hb else 0.0
                    minha = str(quem) == str(_maquina_desta_estacao())
                    return {"situacao": "retomavel", "minha": bool(minha),
                            "detalhe": ("%s parou aqui em %s"
                                        % (quem, desde)
                                        + (" — sem sinal de vida há %.0f min"
                                           % min_parado if min_parado else "")
                                        + ("; incluir retoma do começo"
                                           if minha else
                                           "; incluir ASSUME a série dela"))}
            return {"situacao": "processando",
                    "detalhe": "%s desde %s" % (quem, desde)}
        # GUARDA: has_marker responde False também quando o disco não responde. Sem esta conferência a série pronta apareceria livre.
        caminho = marcadores.get("m_path")
        for tipo in ("done", "lock") if caminho else ():
            caminho(s["pasta"], s["uid"], tipo).exists()
    except Exception as e:
        print("[varrer] serie ...%s: nao consegui ler os marcadores (%s)"
              % (str(s.get("uid") or "")[-8:], type(e).__name__))
        return {"situacao": "incerta", "detalhe": ""}
    return d


def _rs_existente(pasta):
    try:
        return sorted(p for p in os.listdir(str(pasta))
                      if p.startswith("RS_RadAI_") and p.lower().endswith(".dcm"))
    except Exception:
        return []


def _rs_da_serie(pasta, uid):
    import radai_sets as _rs_s
    return _rs_s.arquivos_da_serie(_rs_existente(pasta), uid)


def atividade():
    with _TRAVA:
        return {"rodando": bool(_JOB["rodando"]), "fila": bool(_FILA),
                "serie_em_execucao": bool(_JOB.get("rodando") and _JOB.get("serie_desde")),
                "atual": _JOB.get("atual"), "etapa": _JOB.get("etapa")}


def estado():
    with _TRAVA:
        d = dict(_JOB)
        d["tarefas_progresso"] = dict(_JOB.get("tarefas_progresso") or {})
    d.pop("permitidos_dedicado", None)
    d["resultados"] = d["resultados"][-60:]
    d["fila"] = [{"uid": i["serie"].get("uid", ""),
                  "curto": (i["serie"].get("uid") or "")[-12:],
                  "cortes": i["serie"].get("cortes", 0)}
                 for i in list(_FILA)]
    d["ultimo_erro"] = ""
    for r in reversed(d["resultados"]):
        if (r or {}).get("erro"):
            d["ultimo_erro"] = r["erro"]
            break
    return d


DETALHE_DO_ZIP_OMITIDO = (u"(o detalhe do .zip foi omitido: ele nomeia um "
                          u"arquivo de dentro dele, que pode ser o do "
                          u"paciente)")
_FRASES_DA_EXTRACAO = (u"Não consegui extrair: ", u"Nao consegui extrair: ",
                       u"não consegui extrair: ", u"nao consegui extrair: ")


def sem_detalhe_do_zip(texto, de_zip=False):
    s = u"%s" % (texto or u"")
    if de_zip:
        if u": " in s:
            return s.split(u": ", 1)[0] + u": " + DETALHE_DO_ZIP_OMITIDO
        return s
    for frase in _FRASES_DA_EXTRACAO:
        i = s.find(frase)
        if i >= 0:
            return s[:i + len(frase)] + DETALHE_DO_ZIP_OMITIDO
    return s


def pausar(valor=True):
    with _TRAVA:
        _JOB["pausar"] = bool(valor)
        rodando = bool(_JOB["rodando"])
        jids = tuple(_EXECUCOES.values())
    if jids:
        import engine
        for jid in jids:
            engine._set(jid, pausar=bool(valor))
    if valor:
        _pre_carga.cancelar("lote")
    radai_pulso.notificar_mudanca("fila")
    return {"ok": True, "pausado": bool(valor), "rodando": rodando}


def cancelar_serie(uid):
    import radai_pos_filho
    with _TRAVA:
        jid = _EXECUCOES.get(uid)
        parar = _PARAR_ESTUDO.get(uid)
    if parar:
        parar.set()
    if jid:
        import engine
        engine._set(jid, cancelar=True)
    return radai_pos_filho.cancelar(uid) or bool(jid or parar)


def cancelar():
    with _TRAVA:
        if not _JOB["rodando"]:
            return {"ok": False, "erro": "nao ha nada rodando"}
        _JOB["cancelar"] = True
        jids = tuple(_EXECUCOES.values()) or ((_JOB["jid"],) if _JOB.get("jid") else ())
        uid_lote = _JOB.get("uid_atual")
    _pre_carga.cancelar("lote")
    import radai_pos_filho
    matou = bool(uid_lote and radai_pos_filho.cancelar(uid_lote))
    for jid in jids:
        try:
            import engine
            engine._set(jid, cancelar=True)
            matou = True
        except Exception:
            pass
    with _TRAVA:
        descartadas = len(_FILA)
        del _FILA[:]
    radai_pulso.notificar_mudanca("fila")
    return {"ok": True, "matou_a_atual": matou, "descartadas": descartadas,
            "aviso": ("interrompendo a série em curso (até 2 s)" if matou
                      else "vai parar ao terminar a série atual")
                     + ((" e descartando %d da fila" % descartadas)
                        if descartadas else "")}


def _passo(etapa, atual=None, job=None):
    job = _JOB if job is None else job
    with _TRAVA:
        job["etapa"] = etapa
        if atual is not None:
            job["atual"] = atual
        job["parte"] = ""
    radai_pulso.notificar_mudanca("fila")
    _cronometrar(etapa)
    lg, caso = _DA_SERIE_DO_LOTE
    if lg is not None:
        lg(u"etapa: %s" % etapa)
    if caso is not None:
        caso.etapa(etapa)


_DA_SERIE_DO_LOTE = [None, None]


def _origem_do_registro(s):
    if s.get("preparar"):
        return u"watcher"
    return u"estudo anatomico" if e_estudo(s) else u"rodar agora"


def _abrir_log_e_caso_do_lote(s, marcadores, log):
    _DA_SERIE_DO_LOTE[:] = [None, None]
    try:
        import radai_records as _rg_and
    except Exception:
        return log
    lg = None
    try:
        lock = marcadores["m_path"](s["pasta"], s["uid"], "lock")
        lg = _rg_and.LogDaSerie(
            os.path.dirname(str(lock)), s["uid"],
            identificadores=(s.get("pid", ""), s.get("uid", ""),
                             s.get("nome", ""), s.get("nascimento", "")),
            so_trocar=_pastas_para_trocar(s))
        if not lg.abrir():
            if log:
                log("log da serie: nao abri o arquivo na _RadAI (%s) - o log "
                    "geral continua" % lg.erro)
            lg = None
    except Exception as e:
        lg = None
        if log:
            log("log da serie: indisponivel nesta serie (%s) - o log geral "
                "continua" % type(e).__name__)
    caso = None
    try:
        caso = _rg_and.CasoEmAndamento(uid=s.get("uid", ""),
                                       origem=_origem_do_registro(s),
                                       modo=s.get("modo") or None)
        if s.get("preparar") or not caso.abrir():
            caso = None
    except Exception:
        caso = None
    _DA_SERIE_DO_LOTE[:] = [lg, caso]
    if lg is None:
        return log

    def _log_com_arquivo(msg):
        if log:
            log(msg)
        lg(msg)
    _CRONOMETRO_DA_SERIE[1] = (_log_com_arquivo
                               if _CRONOMETRO_DA_SERIE[0] is not None
                               else _CRONOMETRO_DA_SERIE[1])
    return _log_com_arquivo


def _fechar_log_e_caso_do_lote(res=None):
    lg, caso = _DA_SERIE_DO_LOTE
    _DA_SERIE_DO_LOTE[:] = [None, None]
    if lg is not None:
        r = res or {}
        if r.get("erro"):
            fim = u"falhou: %s" % (u"%s" % r["erro"])[:160]
        elif r.get("cancelado"):
            fim = u"interrompida pelo operador"
        elif r.get("pulada"):
            fim = u"pulada: %s" % (u"%s" % r["pulada"])[:120]
        else:
            fim = u"pronta"
        lg(u"fim da serie: %s; trava solta" % fim)
        lg.fechar()
    if caso is not None:
        try:
            caso.fechar()
        except Exception:
            pass


_CRONOMETRO_DA_SERIE = [None, None]


def _abrir_cronometro(log):
    try:
        import radai_etapas
        c = radai_etapas.Cronometro()
        c.etapa(u"preparo")
        _CRONOMETRO_DA_SERIE[:] = [c, log]
    except Exception:
        _CRONOMETRO_DA_SERIE[:] = [None, None]


def _cronometrar(etapa):
    c, log = _CRONOMETRO_DA_SERIE
    if c is None or not log:
        return
    try:
        import radai_etapas
        fechada = c.etapa(etapa)
        if fechada:
            log(radai_etapas.linha(fechada))
    except Exception:
        pass


def _fechar_cronometro():
    c, log = _CRONOMETRO_DA_SERIE
    _CRONOMETRO_DA_SERIE[:] = [None, None]
    if c is None or not log:
        return
    try:
        import radai_etapas
        fechada = c.fechar()
        if fechada:
            log(radai_etapas.linha(fechada))
        log(c.resumo())
    except Exception:
        pass


def andamento():
    with _TRAVA:
        rodando = bool(_JOB.get("rodando"))
        desde = float(_JOB.get("serie_desde") or 0.0)
        segundos = int(max(0.0, time.time() - desde)) if rodando and desde else None
        estudo = _JOB.get("estudo") if rodando else None
        # GUARDA: só há tempo restante quando esta estação já mediu as mesmas regiões, e só enquanto ele não passou.
        falta = (estudo or {}).get("previsto") and max(0, int(estudo["previsto"]) - (segundos or 0))
        return {**({"estudo": {"regioes": list(estudo.get("regioes") or ()), "gastos": dict(estudo.get("gastos") or {}),
                               "restante": falta or None}} if estudo else {}),
                "rodando": rodando,
                "pausar": bool(_JOB.get("pausar")),
                "cancelar": bool(_JOB.get("cancelar")),
                "etapa": str(_JOB.get("etapa") or ""),
                "tarefas_progresso": dict(_JOB.get("tarefas_progresso", {})),
                "parte": str(_JOB.get("parte") or ""),
                "segundos": segundos,
                "feitas": int(_JOB.get("feitas") or 0),
                "total": int(_JOB.get("total") or 0),
                "terminando": bool(_JOB.get("terminando"))}


_PARTE = re.compile(r"\bpart[e]?\s*(\d{1,3})\s*(?:/|de|of)\s*(\d{1,3})\b",
                    re.I)


_SONDA_AVISOU = []


def _sondar_parte(linha):
    try:
        m = _PARTE.search(str(linha or ""))
        if m and 0 < int(m.group(1)) <= int(m.group(2)):
            with _TRAVA:
                _JOB["parte"] = "%s/%s" % (m.group(1), m.group(2))
            radai_pulso.notificar_mudanca("fila")
    except Exception as e:
        if not _SONDA_AVISOU:
            _SONDA_AVISOU.append(1)
            try:
                print(u"[lote] a sonda da parte i/N falhou (%s: %s) -- o card "
                      u"segue so com a etapa e o relogio"
                      % (type(e).__name__, str(e)[:120]))
            except Exception:
                pass


def _com_sonda(log):
    if not log:
        return log

    def _log(msg):
        _sondar_parte(msg)
        return log(msg)
    return _log


MARCADORES_EXIGIDOS = ("claim", "unclaim", "has_marker", "m_path", "renovar")

_RECADO_AMBIENTE = (
    u"Este Python não consegue rodar o TotalSegmentator, então não há como "
    u"segmentar aqui — e NENHUMA série foi marcada como falha: o problema é do "
    u"ambiente, não das imagens.\n\n%s\n\n"
    u"Rode o aplicativo com o Python do bundle (start_watcher.cmd na pasta "
    u"instalada, ou rodar_com_bundle.cmd no repositório).")


def pode_segmentar(python_exe=None):
    import subprocess
    import sys
    exe = python_exe or sys.executable
    try:
        r = subprocess.run([exe, "-c", "import totalsegmentator"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=300)
        if r.returncode == 0:
            return True, ""
        saida = (r.stderr or b"").decode("utf-8", "replace").strip()
        return False, (saida.splitlines()[-1] if saida
                       else "codigo %d" % r.returncode)[:300]
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)

_CFG = {}


_FILA = []


def fila():
    with _TRAVA:
        return [dict(i["serie"]) for i in _FILA]


def _congelar_fast(serie, legado=False):
    from radai_fast_config import nivel_atual
    from radai_velocidade_tc import PADRAO, mm_atual, esforco_legado, esforco_atual, normalizar_esforco
    serie = dict(serie or {})
    if not legado and (e_estudo(serie) or _md().normalizar_modo(serie.get("modo")) != _md().MODO_PERSO):
        serie["esforco"] = esforco_atual()
    elif serie.get("esforco"):
        serie["esforco"] = normalizar_esforco(serie["esforco"])
    else:
        serie["esforco"] = esforco_legado(serie) if legado else esforco_atual()
    if "fast_nivel" not in serie:
        serie["fast_nivel"] = 2 if legado else nivel_atual()
    if "fast_tc_mm" not in serie:
        serie["fast_tc_mm"] = PADRAO if legado else mm_atual()
    return serie


def enfileirar(serie, tasks=None, incluir_nv=None):
    serie = _congelar_fast(serie)
    with _TRAVA:
        rodando = _JOB["rodando"]
        if rodando:
            uid = (serie or {}).get("uid")
            if uid and (uid == (_JOB.get("uid_atual") or "")
                        or any(i["serie"].get("uid") == uid for i in _FILA)):
                return {"ok": True, "enfileirada": True, "duplicada": True,
                        "posicao": len(_FILA),
                        "aviso": u"essa série já está na fila"}
            _FILA.append({"serie": dict(serie or {}), "tasks": tasks,
                          "incluir_vista": incluir_nv})
            return {"ok": True, "enfileirada": True, "posicao": len(_FILA)}
    r = iniciar_uma(serie, tasks=tasks, incluir_nv=incluir_nv) or {}
    r["enfileirada"] = False
    return r


def _proxima_da_fila():
    with _TRAVA:
        if (_JOB["cancelar"] or _JOB.get("pausar") or _JOB.get("rodando")
                or _JOB.get("avancando_legado") or not _FILA):
            return False
        _JOB["avancando_legado"] = True
        item = _FILA.pop(0)
    iniciou = False
    try:
        r = iniciar_uma(item["serie"], tasks=item["tasks"], incluir_nv=item["incluir_vista"])
        iniciou = bool((r or {}).get("ok"))
        return iniciou
    finally:
        with _TRAVA:
            if not iniciou and not _JOB["cancelar"]:
                _FILA.insert(0, item)
            _JOB.pop("avancando_legado", None)


def iniciar_uma(serie, tasks=None, incluir_nv=None):
    if not _CFG:
        return {"ok": False,
                "erro": "o lote nao foi montado nesta instalacao — nao tenho a "
                        "coordenacao por marcadores para processar com seguranca"}
    return iniciar([serie],
                   incluir_nv=incluir_nv,
                   tasks=tasks,
                   device=_CFG.get("device", "auto"),
                   python_exe=_CFG.get("python_exe"),
                   timeout_task_s=_CFG.get("timeout_task_s", 10800),
                   timeout_nv_s=_CFG.get("timeout_task_s", 10800),
                   log=_CFG.get("log"), marcadores=_CFG.get("marcadores"),
                   maquina=_CFG.get("maquina", ""),
                   heartbeat_s=_CFG.get("heartbeat_s", 300),
                   suavizar_mm=_CFG.get("suavizar_mm", 1.5))


INTERVALO_DO_RELOGIO_S = 300.0
_RELOGIO = {"thread": None}


def _memoria_livre_gib():
    try:
        import radai_cleaner
        m = radai_cleaner.memoria_da_estacao() or {}
        if m.get("livre_mb"):
            return float(m["livre_mb"]) / 1024.0
    except Exception:
        pass
    return None


def tentar_complemento(livre_gib=None, agora=None):
    if not _CFG:
        return None
    with _TRAVA:
        if _JOB["rodando"]:
            return None
    try:
        oc = _CFG["ocupado"]() if callable(_CFG.get("ocupado")) else None
    except Exception:
        oc = {"quem": "?"}
    # GUARDA: o Watcher cede a vez; contado como ocupação, o complemento esperaria por ele o tempo todo.
    if oc and oc.get("quem") != "watcher":
        return None
    try:
        import radai_queue_state as _fila
    except Exception:
        return None
    if _fila.ha_manual_esperando() or _fila.quem_tem_a_vez().get("dono") not in (None, "watcher"):
        return None
    livre = _memoria_livre_gib() if livre_gib is None else livre_gib
    c = _fila.complemento_na_vez(livre, agora=agora)
    if not c:
        return None
    pendentes = list(c.get("pendentes_por_memoria") or ())
    s = _fila.preparar_complemento(c["id"])
    if not s:
        return None
    log = _CFG.get("log")
    if callable(log):
        try:
            log(u"a task que ficou de fora por memoria cabe agora (%.1f GiB "
                u"livres): rodo o complemento da serie ...%s, e a entrega "
                u"parcial e substituida" % (float(livre or 0),
                                             str(s.get("uid") or "")[-8:]))
        except Exception:
            pass
    r = iniciar([s], ja_na_fila=True, incluir_nv=None, tasks=None,
                device=_CFG.get("device", "auto"),
                python_exe=_CFG.get("python_exe"),
                timeout_task_s=_CFG.get("timeout_task_s", 10800),
                timeout_nv_s=_CFG.get("timeout_task_s", 10800),
                log=log, marcadores=_CFG.get("marcadores"),
                maquina=_CFG.get("maquina", ""),
                heartbeat_s=_CFG.get("heartbeat_s", 300),
                suavizar_mm=_CFG.get("suavizar_mm", 1.0),
                ocupado=_CFG.get("ocupado")) or {}
    if not r.get("ok"):
        _fila.marcar(s.get("uid"), "parcial", s.get("pasta") or u"",
                     pendentes=pendentes, **_marca_do_estudo(s))
    return r


def _relogio_do_complemento():
    while True:
        time.sleep(INTERVALO_DO_RELOGIO_S)
        try:
            tentar_complemento()
        except Exception:
            pass


def armar_relogio_do_complemento():
    if _RELOGIO["thread"] is not None:
        return False
    t = threading.Thread(target=_relogio_do_complemento, daemon=True)
    t.start()
    _RELOGIO["thread"] = t
    return True


def por_na_fila(series):
    try:
        import radai_queue_state as _fila
    except Exception as e:
        return {"ok": False, "erro": u"%s: %s" % (type(e).__name__, e)}
    lista = list(series or [])
    if not lista:
        return {"ok": False, "erro": u"nenhuma serie foi incluida"}
    for s in lista:
        if e_estudo(s) and s.get("zip"):
            return {"ok": False, "erro": ESTUDO_SEM_ZIP}
        if s.get("arquivo_unico"):
            import radai_multiquadro
            return {"ok": False, "erro": radai_multiquadro.FRASE_ABRIR}
        if s.get("incompleta") or s.get("carregando"):
            return {"ok": False, "erro": _FRASE_SERIE_INCOMPLETA}
        busca = s.get("busca_do_lote")
        if busca:
            import radai_varrer
            fim = radai_varrer.estado(busca)
            if not fim.get("final"):
                return {"ok": False, "erro": "Lendo os cortes da série…"}
            if not any(r.get("uid") == s.get("uid") and r.get("pasta") == s.get("pasta")
                       and r.get("b") and not r.get("incompleta") for r in fim.get("linhas", ())):
                return {"ok": False, "erro": _FRASE_SERIE_INCOMPLETA}
    conta = _fila.acrescentar_series(lista)
    _and = andamento()
    return {"ok": True, "enfileiradas": conta.get("novos", 0),
            "repetidas": conta.get("repetidas", 0),
            "atualizadas": conta.get("atualizadas", 0),
            "cards": _fila.com_andamento(_fila.para_tela(_fila.cards()), _and),
            "resumo": _fila.resumo(), "lote": _fila.botoes_do_lote(_and)}


def iniciar(series, incluir_nv=None, tasks=None, device="auto",
            python_exe=None, timeout_task_s=10800, timeout_nv_s=10800,
            log=None, marcadores=None, maquina="", heartbeat_s=300,
            suavizar_mm=1.5, ocupado=None, ja_na_fila=False, permitidos=None):
    try:
        oc = ocupado() if callable(ocupado) else None
    except Exception:
        oc = None
    faltam = [k for k in MARCADORES_EXIGIDOS if k not in (marcadores or {})]
    if faltam:
        return {"ok": False,
                "erro": ("sem a coordenacao por marcadores (%s): nao vou processar "
                         "sem lock, senao duas estacoes podem pegar a mesma serie"
                         % ", ".join(faltam))}
    if series:
        series = [_congelar_fast(s, legado=ja_na_fila) for s in series]
        ok, detalhe = pode_segmentar(python_exe)
        if not ok:
            return {"ok": False, "ambiente": True, "erro": _RECADO_AMBIENTE % detalhe}
    with _TRAVA:
        if _JOB["rodando"]:
            return {"ok": False, "erro": "ja ha um processamento rodando nesta estacao"}
        _JOB.update({"permitidos_dedicado": permitidos, "rodando": True, "cancelar": False, "pausar": False,
                     "parou_ao_fechar": False,
                     "total": len(series or []),
                     "feitas": 0, "atual": "", "etapa": "preparando",
                     "comecou": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                     "terminou": "", "resultados": [], "erro": ""})
    radai_pulso.notificar_mudanca("fila")
    try:
        import radai_queue_state as _fila
        _fila.querer_a_vez("lote")
        if not ja_na_fila:
            _fila.pedir(list(series or []))
    except Exception:
        pass
    def _alvo():
        try:
            _rodar_tudo(list(series or []), bool(incluir_nv), tasks, device,
                        python_exe, timeout_task_s, timeout_nv_s, log,
                        dict(marcadores), str(maquina or ""), float(heartbeat_s),
                        float(suavizar_mm or 0), da_fila=bool(ja_na_fila))
        except BaseException as e:
            with _TRAVA:
                _JOB["erro"] = "%s: %s" % (type(e).__name__, str(e)[:250])
                _JOB["rodando"] = False
                _JOB["etapa"] = "erro"
                _JOB["terminou"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            _soltar_a_vez_do_lote()
            radai_pulso.notificar_mudanca("fila")

    threading.Thread(target=_alvo, daemon=True).start()
    fora = {"ok": True, "total": len(series or [])}
    if oc and oc.get("quem") == "vigia":
        fora["espera_o_vigia"] = True
        fora["aviso"] = (u"a série do Vigia em curso termina primeiro; as "
                         u"pedidas à mão começam logo depois")
    elif oc and oc.get("quem") == "watcher":
        import radai_queue_state as _fila
        fora["aviso"] = _fila.FRASE_ESPERA_O_WATCHER
    return fora




FRASE_DO_CANCELADO = (u"interrompida pelo operador; o que ela fez foi "
                      u"descartado")


def _fila_diz(o_que, uid, dono=u"", pasta=u"", motivo=u"", faltou=None,
              sem_estrutura=None, nao_contornavel=u"", mensagem=u"",
              pendentes=None, parcial=u"", diagnostico=None, lados=None, corrigidas=None, estudo=False):
    if not uid:
        return
    marca = {"estudo": True} if estudo else {}
    try:
        import radai_queue_state as fila
    except Exception:
        return
    try:
        if o_que == "skipped":
            fila.skipped(uid, dono=dono, motivo=motivo, **marca)
        elif o_que == "cancelado":
            fila.marcar(uid, "cancelado", pasta, mensagem=FRASE_DO_CANCELADO, **marca)
        elif o_que == "concluida":
            fila.marcar(uid, "pronto", pasta, ja_concluida=True, **marca)
        else:
            fila.marcar(uid, o_que, pasta, faltou=faltou,
                        sem_estrutura=sem_estrutura,
                        nao_contornavel=nao_contornavel,
                        mensagem=mensagem, pendentes=pendentes,
                        parcial=parcial, **({"diagnostico": diagnostico} if diagnostico else {}),
                        **({"lados": lados} if lados else {}), **({"corrigidas": corrigidas} if corrigidas else {}), **marca)
            if o_que in ("pronto", "feito"):
                fila.copiar_entrega(uid, pasta, **marca)
    except Exception:
        pass


def _soltar_a_vez_do_lote():
    try:
        import radai_queue_state as _fila
        _fila.soltar_a_vez("lote")
    except Exception:
        pass


def _parar_de_esperar():
    with _TRAVA:
        return bool(_JOB.get("cancelar") or _JOB.get("pausar"))


def _esperar_a_vez_do_lote(log=None):
    try:
        import radai_queue_state as _fila
    except Exception:
        return True, False

    esperou = False

    def _ao_esperar(dono):
        nonlocal esperou
        esperou = True
        escala = dono == "bridge-escala"
        frase = {"bridge-escala": _fila.FRASE_ESPERA_A_ESCALA, "watcher": _fila.FRASE_ESPERA_O_WATCHER}.get(dono)
        with _TRAVA:
            _JOB["etapa"] = frase or u"esperando a série do Vigia terminar"
        try:
            _fila.avisar_espera(frase) if frase else _fila.avisar_espera()
        except Exception:
            pass
        if log:
            try:
                log((u"a deteccao da escala no DicomBridge" if escala
                     else u"a tarefa do Vigia em curso" if dono == "watcher" else u"a serie do vigia em curso")
                    + u" termina primeiro; as pedidas a mao comecam em seguida (ela nao e interrompida)")
            except Exception:
                pass
    ok = _fila.esperar_a_vez("lote", parar=_parar_de_esperar,
                             ao_esperar=_ao_esperar)
    try:
        _fila.apagar_aviso_de_espera()
    except Exception:
        pass
    return ok, esperou


def _pendentes_por_memoria(*fontes):
    fora, vistas = [], set()
    for f in fontes:
        for p in ((f or {}).get("tasks_puladas_por_memoria") or ()):
            if isinstance(p, dict) and p.get("task") \
                    and p["task"] not in vistas:
                vistas.add(p["task"])
                fora.append(dict(p))
    return fora


def _fila_assume(s, log=None, permitidos=None):
    uid = str((s or {}).get("uid") or "")
    if not uid:
        return None
    try:
        import radai_queue_state as fila
    except Exception:
        return None
    try:
        escopo = {"permitidos": permitidos} if permitidos is not None else {}
        return fila.assumir(uid, str((s or {}).get("pasta") or ""), **escopo, **_marca_do_estudo(s))
    except Exception as e:
        if log:
            try:
                log(u"a fila nao marcou o comeco da serie ...%s (%s: %s) -- "
                    u"falha ao conferir o cartão" % (uid[-8:],
                                                      type(e).__name__,
                                                      str(e)[:120]))
            except Exception:
                pass
        return None if permitidos is None else False


_MAX_RETOMADAS = 2


def _dono_do_lock(s, marcadores):
    ler = (marcadores or {}).get("read_marker")
    if not ler:
        return u""
    try:
        reg = ler((s or {}).get("pasta", ""), (s or {}).get("uid", ""),
                  "lock") or {}
        return str(reg.get("machine") or u"")
    except Exception:
        return u""


def _dono_da_entrega(s, marcadores, motivo=u"", maquina=u""):
    eu = u"%s" % (maquina or u"")
    ler = (marcadores or {}).get("read_marker")
    if ler is not None:
        try:
            reg = ler((s or {}).get("pasta", ""), (s or {}).get("uid", ""),
                      "entrega") or {}
            quem = u"%s" % (reg.get("machine") or u"")
            if quem and quem != eu:
                return quem
        except Exception:
            pass
    m = re.search(u"`([^`]{1,60})`", u"%s" % (motivo or u""))
    if m and m.group(1) != eu:
        return m.group(1)
    return u""


def _lock_liberou(carga, marcadores):
    m = marcadores or {}
    s = dict(carga or {})
    if not s.get("uid") or "has_marker" not in m:
        return False
    try:
        if s.get("zip"):
            real, erro = resolver_pasta(s)
            if erro or not real:
                return False
            s["pasta"] = real
        pasta, uid = s.get("pasta", ""), s["uid"]
        # GUARDA: o estudo roda também sobre a série concluída, e para ele só a trava conta.
        if not e_estudo(s) and m["has_marker"](pasta, uid, "done"):
            return True
        if not m["has_marker"](pasta, uid, "lock"):
            return True
        diag = m.get("diagnostico")
        if not diag:
            return False
        estado, _dado = diag(pasta, uid)
        return estado in ("livre", "travado", "morto")
    except Exception:
        return False


def _devolver_os_liberados(fila, marcadores, tentadas, retomadas, log=None, permitidos=None):
    def _livre(carga):
        chave = _chave_na_fila(carga)
        if retomadas.get(chave, 0) >= _MAX_RETOMADAS:
            return False
        return _lock_liberou(carga, marcadores)
    try:
        escopo = {"permitidos": permitidos} if permitidos is not None else {}
        voltaram = fila.troca_de_paciente(livre=_livre, **escopo) or []
    except Exception as e:
        if log:
            try:
                log(u"a troca de paciente nao devolveu os pulados (%s: %s) -- "
                    u"eles ficam pulados" % (type(e).__name__, str(e)[:120]))
            except Exception:
                pass
        return []
    for chave in voltaram:
        tentadas.discard(chave)
        retomadas[chave] = retomadas.get(chave, 0) + 1
        if log:
            try:
                log(u"serie ...%s voltou a esperar: o lock que a pulou "
                    u"liberou (concluida, solto ou sem sinal de vida)"
                    % str(chave[0])[-8:])
            except Exception:
                pass
    return voltaram


def _series_a_rodar(series, da_fila, marcadores=None, log=None, permitidos=None):
    escopo = {"permitidos": permitidos} if permitidos is not None else {}
    try:
        import radai_queue_state as fila
    except Exception:
        fila = None
    if da_fila and fila is not None:
        tentadas = set()
        retomadas = {}
        while True:
            if _parar_de_esperar() or _fechando_ao_fim(fila, log):
                return
            _devolver_os_liberados(fila, marcadores, tentadas, retomadas, log, **escopo)
            try:
                s = fila.proxima_esperando(excluir=tentadas, **escopo)
            except Exception as e:
                raise RuntimeError(
                    u"a fila nao foi lida (%s: %s) -- o lote parou, e as "
                    u"series que esperavam continuam na fila"
                    % (type(e).__name__, str(e)[:160]))
            if not s:
                return
            tentadas.add(_chave_na_fila(s))
            yield s
        return
    for s in (series or ()):
        if _fechando_ao_fim(fila, log):
            return
        if fila is not None:
            try:
                quer = fila.ainda_esperando((s or {}).get("uid", ""),
                                            (s or {}).get("pasta", ""), **_marca_do_estudo(s))
            except Exception:
                quer = True
            if not quer and (s or {}).get("uid"):
                continue
        yield s


FRASE_DO_FECHAR_AO_FIM = (u"o navegador foi fechado: o lote nao comeca a "
                          u"proxima serie, e o programa se encerra")
FRASE_DO_LOTE_RETOMADO = (u"uma tela voltou a responder: o encerramento foi "
                          u"cancelado, e o lote que parou entre series segue")


def _fechando_ao_fim(fila, log=None):
    try:
        sim = bool(fila is not None and fila.fechando_ao_fim())
    except Exception:
        sim = False
    if sim:
        with _TRAVA:
            _JOB["parou_ao_fechar"] = True
        if log:
            try:
                log(FRASE_DO_FECHAR_AO_FIM)
            except Exception:
                pass
    return sim


def _rodar_tudo(series, incluir_nv, tasks, device, python_exe,
                timeout_task_s, timeout_nv_s, log, marcadores, maquina,
                heartbeat_s, suavizar_mm, da_fila=False):
    with _TRAVA:
        permitidos = _JOB.get("permitidos_dedicado") if da_fila else None
    escopo = {"permitidos": permitidos} if permitidos is not None else {}
    try:
        _tem_a_vez, esperou = _esperar_a_vez_do_lote(log)
        primeiro = True
        if not _tem_a_vez and log:
            try:
                log(u"o lote parou antes de comecar: pausado ou cancelado "
                    u"enquanto esperava a serie do vigia")
            except Exception:
                pass
        for s in (_series_a_rodar(series, da_fila, marcadores=marcadores,
                                  log=log, **escopo) if _tem_a_vez else ()):
            _restam = None
            if da_fila:
                try:
                    import radai_queue_state as _fq
                    _restam = len(_fq.series_esperando(**escopo))
                except Exception:
                    _restam = None
            with _TRAVA:
                if _JOB["cancelar"]:
                    break
                if _restam is not None:
                    _JOB["total"] = int(_JOB.get("feitas") or 0) + _restam
                if _JOB.get("pausar"):
                    if log:
                        try:
                            log(u"pausado pelo operador — a serie atual "
                                u"terminou e a proxima nao comeca")
                        except Exception:
                            pass
                    break
            if _fila_assume(s, log, **escopo) is False:
                if log:
                    try:
                        log(u"serie ...%s saiu da fila antes de comecar -- "
                            u"nao roda" % str((s or {}).get("uid", ""))[-8:])
                    except Exception:
                        pass
                continue
            if primeiro:
                primeiro = False
                if callable(_CFG.get("preparar_primeiro_processamento")):
                    _CFG["preparar_primeiro_processamento"]()

            with _TRAVA:
                _JOB["uid_atual"] = (s or {}).get("uid", "")
                _JOB["serie_desde"] = time.time()
                _JOB["tarefas_progresso"] = {}
                _JOB["estudo"] = {}
                _JOB["parte"] = ""
            import radai_queue_state
            radai_queue_state.avisar_ocupacao()
            try:
                import radai_archive as _arq
                _n, _e = _arq.limpar_temporaria()
                if _n and log:
                    log("faxina: %d pasta(s) temporaria(s) de execucoes "
                        "anteriores removida(s)%s"
                        % (_n, (" (%d recusaram)" % _e) if _e else ""))
            except Exception:
                pass
            def proxima():
                if _JOB.get("pausar") or _JOB.get("cancelar"):
                    return None
                if da_fila:
                    import radai_queue_state as fila
                    if fila.fechando_ao_fim():
                        return None
                    return fila.proxima_esperando(**escopo)
                for indice, item in enumerate(series[:-1]):
                    if _chave_na_fila(item) == _chave_na_fila(s):
                        return series[indice + 1]
                return None

            with _pre_carga.durante_serie(proxima):
                r = _uma_serie(s, incluir_nv, tasks, device, python_exe,
                               timeout_task_s, timeout_nv_s, log, marcadores,
                               maquina, heartbeat_s, suavizar_mm)
            if (r or {}).get("pausado"):
                _fila_diz("esperando", s.get("uid"), pasta=s.get("pasta", ""), **_marca_do_estudo(s))
                break
            with _TRAVA:
                _JOB["resultados"].append(r)
                del _JOB["resultados"][:-60]
                _JOB["feitas"] += 1
            _uid = (s or {}).get("uid", "")
            _pst = (s or {}).get("pasta", "")
            _est = _marca_do_estudo(s)
            if (r or {}).get("cancelado"):
                _fila_diz("cancelado", _uid, pasta=_pst, **_est)
            elif (r or {}).get("pulo") == "outra":
                _fila_diz("skipped", _uid, dono=(r or {}).get("dono", ""),
                          pasta=_pst, motivo=(r or {}).get("pulada", ""), **_est)
            elif (r or {}).get("pulo") == "concluida":
                _fila_diz("concluida", _uid, pasta=_pst, **_est)
            elif (r or {}).get("pulada"):
                _fila_diz("feito", _uid, pasta=_pst, mensagem=r.get("sem_achado", ""), **_est)
            elif (r or {}).get("erro"):
                _fila_diz("falhou", _uid, pasta=_pst, diagnostico=r, **_est,
                          nao_contornavel=(r or {}).get("nao_contornavel")
                          or u"",
                          mensagem=_sem_caminho_nem_uid(
                              u"%s" % ((r or {}).get("erro") or u""))[:200])
            else:
                _voltou = _CFG.get("recurso_voltou")
                if callable(_voltou):
                    try:
                        _voltou()
                    except Exception:
                        pass
                _fila_diz("pronto", _uid, pasta=_pst, diagnostico=r, **_est,
                          faltou=[f.get("estrutura") for f in
                                  (r or {}).get("faltou") or ()],
                          sem_estrutura=[f.get("task") for f in
                                         (r or {}).get("tasks_sem_estrutura")
                                         or ()] + list((r or {}).get("rois_sem_contorno") or ()),
                          pendentes=_pendentes_por_memoria(r),
                          lados=(r or {}).get("lados"), corrigidas=(r or {}).get("corrigidas"),
                          mensagem=(r or {}).get("aviso_pronto") or u"",
                          parcial=((r or {}).get("parcial") or {}).get(
                              "motivo") or u"")
    except Exception as e:
        with _TRAVA:
            _JOB["erro"] = "%s: %s" % (type(e).__name__, str(e)[:250])
        if log:
            try:
                log(u"o lote parou: %s: %s" % (type(e).__name__, str(e)[:250]))
            except Exception:
                pass
    finally:
        _pre_carga.cancelar("lote")
        with _TRAVA:
            _JOB["terminando"] = True
            _JOB["rodando"] = False
            _JOB["etapa"] = "pronto"
            _JOB["uid_atual"] = ""
            _JOB["serie_desde"] = 0.0
            _JOB["parte"] = ""
            _JOB["terminou"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            _erro_do_lote = _JOB.get("erro") or u""
        try:
            import radai_queue_state as _fq_fim
            _fq_fim.fechar_rodando_do_lote(
                (u"o lote parou: " + _sem_caminho_nem_uid(_erro_do_lote)[:160])
                if _erro_do_lote else u"o lote parou no meio desta serie")
        except Exception:
            pass
        _soltar_a_vez_do_lote()
        soltar_extracoes_do_lote()
        _comecou_outra = False
        try:
            try:
                if permitidos is None:
                    _comecou_outra = bool(_proxima_da_fila())
            except Exception:
                pass
            if not _comecou_outra:
                _turno_na_vez(log, **escopo)
        finally:
            with _TRAVA:
                _JOB["terminando"] = False
            radai_pulso.notificar_mudanca("fila")


def retomar_o_lote_que_parou_ao_fechar(log=None):
    with _TRAVA:
        if not _JOB.get("parou_ao_fechar"):
            return None
        _JOB["parou_ao_fechar"] = False
        if _JOB["rodando"] or _JOB.get("cancelar"):
            return None
    try:
        import radai_queue_state as _fila
        if _fila.fechando_ao_fim():
            return None
        permitidos = _JOB.get("permitidos_dedicado")
        escopo = {"permitidos": permitidos} if permitidos is not None else {}
        series = _fila.series_esperando(**escopo)
    except Exception:
        return None
    if not series or not _CFG:
        return None
    if log:
        try:
            log(FRASE_DO_LOTE_RETOMADO)
        except Exception:
            pass
    return iniciar(series, ja_na_fila=True, incluir_nv=None, tasks=None, **escopo,
                   device=_CFG.get("device", "auto"),
                   python_exe=_CFG.get("python_exe"),
                   timeout_task_s=_CFG.get("timeout_task_s", 10800),
                   timeout_nv_s=_CFG.get("timeout_task_s", 10800),
                   log=_CFG.get("log"), marcadores=_CFG.get("marcadores"),
                   maquina=_CFG.get("maquina", ""),
                   heartbeat_s=_CFG.get("heartbeat_s", 300),
                   suavizar_mm=_CFG.get("suavizar_mm", 1.0),
                   ocupado=_CFG.get("ocupado"))


def _turno_na_vez(log=None, permitidos=None):
    with _TRAVA:
        if (_JOB.get("rodando") or _JOB.get("cancelar") or _JOB.get("pausar")
                or _JOB.get("erro")):
            return None
    abrir = _CFG.get("abrir_turno")
    if not callable(abrir):
        return None
    try:
        import radai_queue_state as _fila
        escopo = {"permitidos": permitidos} if permitidos is not None else {}
        if not _fila.turno_na_vez(**escopo):
            return None
    except Exception:
        return None
    if log:
        try:
            log(u"a fila chegou no card do Overnight Run: abrindo o turno")
        except Exception:
            pass
    try:
        return abrir()
    except Exception as e:
        motivo = _sem_caminho_nem_uid(u"%s: %s" % (type(e).__name__,
                                                   str(e)[:200]))
        try:
            import radai_queue_state as _fila
            _fila.fechar_turno("falhou", motivo)
        except Exception:
            pass
        if log:
            try:
                log(u"o turno da noite nao abriu: %s" % motivo)
            except Exception:
                pass
        return {"ok": False, "erro": motivo}


def _pastas_para_trocar(s):
    import radai_records
    try:
        tmp = [tempfile.gettempdir()]
    except Exception:
        tmp = []
    return radai_records.pastas_para_trocar(
        [(s or {}).get("pasta"), (s or {}).get("zip")], prefixos=tmp)





def bater_lock(renovar, pasta, uid, parar, intervalo_s, log=None,
               entrega=None):
    falhas = 0
    u8 = str(uid or "")[-8:]
    while not parar.is_set():
        try:
            ok = bool(renovar(pasta, uid))
        except Exception:
            ok = False
        if ok:
            if falhas >= 2 and log:
                log("   o sinal de vida da serie ...%s voltou a ser gravado "
                    "(falhou %d vez(es) seguidas)" % (u8, falhas))
            falhas = 0
        else:
            falhas += 1
            if falhas == 2 and log:
                log("   NAO consigo gravar o sinal de vida da serie ...%s ha "
                    "%.0f min. Se o lock envelhecer, outra maquina pode "
                    "assumir esta serie e o trabalho sai dobrado. Confira o "
                    "acesso de escrita a pasta _RadAI."
                    % (u8, falhas * float(intervalo_s) / 60.0))
        if entrega is not None:
            try:
                entrega()
            except Exception:
                pass
        parar.wait(intervalo_s)


class PrimeiraEntregaValeu(Exception):
    pass


def reservar_a_entrega(marcadores, pasta, uid, log=None):
    m = marcadores or {}
    u8 = str(uid or "")[-8:]
    reservar = m.get("reservar_entrega")
    if reservar is None:
        if log:
            log("   serie ...%s: sem a reserva de entrega (o vigia desta "
                "estacao nao a injeta) -- publico sem conferir se outra "
                "maquina ja entregou" % u8)
        return True, False, u""
    try:
        pode, motivo = reservar(pasta, uid)
    except Exception as e:
        return False, False, (u"nao consegui reservar a entrega (%s)"
                              % type(e).__name__)
    if not pode:
        return False, False, (str(motivo or u"")[:200]
                              or u"outra maquina entregou esta serie")
    meu = m.get("lock_e_meu")
    if meu is not None:
        try:
            e_meu, dono = meu(pasta, uid)
        except Exception:
            e_meu, dono = True, u""
        if not e_meu and log:
            log("   serie ...%s: o lock agora e de `%s` (o sinal de vida "
                "desta maquina falhou e ela assumiu). Ninguem entregou "
                "ainda, e a primeira entrega vale: esta maquina publica, e a "
                "outra descarta quando terminar." % (u8, str(dono)[:60]))
    return True, True, u""


def _afastar_o_done(marcadores, pasta, uid, maquina=u""):
    m = marcadores or {}
    if not m["has_marker"](pasta, uid, "done"):
        return None
    atual = str(m["m_path"](pasta, uid, "done"))
    quem = re.sub(r"[^A-Za-z0-9_-]", u"", u"%s" % (maquina or u""))[:40]
    lado = u"%s.substituido.%s.%d" % (atual, quem or u"maquina", os.getpid())
    os.replace(atual, lado)
    return lado


def _devolver_o_done(marcadores, pasta, uid, lado, entregou, log=None):
    if not lado:
        return
    m = marcadores or {}
    try:
        if entregou or m["has_marker"](pasta, uid, "done"):
            os.remove(lado)
        else:
            os.replace(lado, str(m["m_path"](pasta, uid, "done")))
            if log:
                log("   serie ...%s: esta execucao nao entregou -- o marcador "
                    "de conclusao anterior voltou, e a serie fica como "
                    "estava" % str(uid or "")[-8:])
    except Exception as e:
        if log:
            log("   serie ...%s: nao consegui arrumar o marcador de conclusao "
                "anterior (%s)" % (str(uid or "")[-8:], type(e).__name__))


def _soltar_a_entrega(marcadores, pasta, uid):
    f = (marcadores or {}).get("soltar_entrega")
    if f is None:
        return
    try:
        f(pasta, uid)
    except Exception:
        pass


def _extracao_em_uso(caminho):
    try:
        import radai_archive as _arq
        _arq.marcar_em_uso(caminho)
    except Exception:
        return
    with _TRAVA:
        _JOB.setdefault("em_uso", []).append(str(caminho))


def soltar_extracoes_do_lote():
    with _TRAVA:
        lista = list(_JOB.get("em_uso") or [])
        _JOB["em_uso"] = []
    try:
        import radai_archive as _arq
    except Exception:
        return
    for c in lista:
        try:
            _arq.soltar_em_uso(c)
        except Exception:
            pass


def _task_marcada_pode_falhar(e):
    if type(e).__name__ == "Cancelado":
        return False
    with _TRAVA:
        if _JOB.get("cancelar"):
            return False
    f = _CFG.get("erro_de_ambiente")
    if callable(f):
        try:
            if f(e):
                return False
        except Exception:
            pass
    return True


def _classe_do_erro(e):
    f = _CFG.get("classificar_erro")
    if callable(f):
        try:
            return str(f(e))
        except Exception:
            pass
    return u"nao_classificada"


def _motivo_do_erro(e):
    txt = u"%s: %s" % (type(e).__name__, e)
    f = _CFG.get("limpar_erro")
    if callable(f):
        try:
            txt = str(f(txt)) or type(e).__name__
        except Exception:
            pass
    return _sem_caminho_nem_uid(txt)


_UID_NO_TEXTO = re.compile(r"(?<![\d.])\d+(?:\.\d+){4,}(?![\d.])")


def _sem_caminho_nem_uid(texto):
    t = str(texto or u"")
    if not t:
        return t
    try:
        import radai_records
        t = radai_records.sem_caminhos(t)
    except Exception:
        t = re.sub(r"(?:[A-Za-z]:[\\/]|\\\\[^\\/\s]+[\\/])[^\r\n]*",
                   u"<caminho>", t)
    return _UID_NO_TEXTO.sub(u"<uid>", t)


def _trava_do_lote():
    t = _CFG.get("trava")
    if not isinstance(t, dict):
        return None
    fora = {}
    for k_min, k_s in (("sem_pulso_min", "sem_pulso_s"),
                       ("paginando_min", "paginando_s")):
        try:
            if t.get(k_min) is not None:
                fora[k_min] = float(t[k_min])
            elif t.get(k_s) is not None:
                fora[k_min] = float(t[k_s]) / 60.0
        except (TypeError, ValueError):
            pass
    try:
        if t.get("ram_pct") is not None:
            fora["ram_pct"] = float(t["ram_pct"])
    except (TypeError, ValueError):
        pass
    return fora or None





MOTIVO_DOS_NIVEIS_FORA_DO_MODO = {
    "lista": u"a lista do chamador nao pede os niveis cervicais",
}


def processamento_do_caso(escolha, origem, tasks=(), travamentos=(),
                          recortes=None, meta_entrega=None, oar_fora=(),
                          niveis=None, do_job=None, log_motor=(),
                          dispositivo=None, oar_fora_por_regiao=None):
    import radai_records as _RG
    md = _md()
    e = escolha or {}
    pr = {"modo": origem if origem in md.MODOS_DA_SERIE else None,
          "tasks_ligadas": [t for t in (tasks or ()) if t]}
    if origem == md.MODO_PERSO:
        import radai_axila, radai_pelve
        pr["protocolos"] = radai_axila.protocolos_pedidos(radai_pelve.protocolos_pedidos(e.get("protocolos"), e.get("pelve_c19")),
                                                          e.get("mama_drenagens"))
        pr["tasks_desligadas"] = sorted(
            t for t, v in (e.get("tasks") or {}).items() if not v)
        pr["comparacao"] = dict(e.get("comparacao") or {})
        pr["oar_fora"] = list(oar_fora or ())
    elif origem in md.MODOS_DA_SERIE:
        pr["comparacao"] = dict((k, 0) for k in CHAVES_DA_COMPARACAO)
    try:
        import engine
        _entrada = getattr(engine, "entrada_do_recorte", None)
    except Exception:
        _entrada = None
    cb = _RG.clip_box_do_caso(recortes, modo=origem, entrada=_entrada)
    if cb:
        pr["clip_box"] = cb
    m = meta_entrega or {}
    if "regras_de_gravacao" in m:
        pr["remocoes"] = _RG.remocoes_do_full(m.get("regras_de_gravacao"))
    if "ilhas_em_revisao" in m:
        pr["ilhas_em_revisao"] = _RG.ilhas_do_full(m.get("ilhas_em_revisao"))
    if m.get("acabamento"):
        pr["acabamento"] = _RG.acabamento_do_caso(m.get("acabamento"))
    if oar_fora_por_regiao is not None:
        pr["oar_fora_por_regiao"] = _RG.oar_fora_por_regiao_do_caso(
            oar_fora_por_regiao)
    trv = []
    for x in travamentos or ():
        x = dict(x or {})
        trv.append({"task": x.get("task"), "motivo": x.get("motivo"),
                    "onde": x.get("onde"), "retomada": x.get("retomada"),
                    "numeros": x.get("numeros")})
    pr["travamentos"] = trv
    try:
        pico = _RG.pico_de_memoria(log_motor)
    except Exception:
        pico = None
    if pico:
        pr["pico_memoria"] = pico
    dj = do_job or {}
    _pl = _RG.plano_do_caso(dj.get("plano"), dj.get("_planos"),
                            dispositivo=dispositivo)
    if _pl:
        pr["plano_dispositivo"] = _pl
    if niveis:
        pr["niveis_cervicais"] = dict(niveis)
    return pr


def _notificar_a_serie(chave_texto, s, log, gravados=None, aviso=False):
    try:
        import radai_notify as _rn
        args = [str((s or {}).get("uid") or u"")[-8:]]
        if e_estudo(s):
            return _rn.notificar(*(ESTUDO_AVISO_OK if chave_texto == "ok" else ESTUDO_AVISO_FALHOU), *args, log=log)
        if chave_texto == "ok":
            args.append(u" + ".join(_rn.rotulo_do_gravado(g)
                                    for g in list(gravados or [])))
        return _rn.notificar(
            "titulo_ok" if chave_texto == "ok" else "titulo_erro",
            "ok_aviso" if aviso else chave_texto, *args, log=log)
    except Exception:
        return False


import radai_records as _desempenho
import radai_cache_tasks as _cache_motores


FRASE_PREPARANDO_EM_OUTRA = (u"Esta série está sendo preparada em outra estação. A vez passa no fim da tarefa em curso.")
ESPERA_DO_WATCHER_S = 30 * 60


def _esperar_o_watcher_soltar(s, marcadores, reivindicar, avisar, parar, log):
    """A trava é do Watcher de outra estação: pede a vez e tenta de novo. True quando a série passou para cá."""
    import radai_guarda
    ler = marcadores.get("read_marker") or (lambda *_a: None)

    def do_watcher():
        return (ler(s["pasta"], s["uid"], "lock") or {}).get("origem") == "watcher"
    if not do_watcher():
        return False
    avisar()
    if log:
        log("a serie esta com o Watcher de outra estacao: pedi a vez e espero a tarefa em curso terminar")
    fim = time.time() + ESPERA_DO_WATCHER_S
    try:
        while time.time() < fim and not parar():
            radai_guarda.pedir_vez(s["pasta"], s["uid"])
            for _ in range(10):
                time.sleep(.5)
                if parar():
                    return False
            if reivindicar():
                return True
            dono = ler(s["pasta"], s["uid"], "lock")
            if dono and dono.get("origem") != "watcher":
                return False
        return False
    finally:
        radai_guarda.limpar_pedido(s["pasta"], s["uid"])


def _com_guarda(fn):
    """Arma a guarda ao lado da série para tudo o que rodar em `fn`."""
    from functools import wraps

    @wraps(fn)
    def executar(s, *args, **kwargs):
        import contextlib
        import radai_guarda
        if s.get("zip") or not s.get("pasta") or not s.get("uid"):
            return fn(s, *args, **kwargs)
        # GUARDA: sem a aprovação do Watcher, nenhum arquivo novo vai à pasta do paciente. Ler o que já está lá pode.
        gravar = s.get("preparar") is True or radai_guarda.autorizada()
        so_ela = _cache_motores.so_na_guarda() if s.get("preparar") else contextlib.nullcontext()
        with radai_guarda.por_serie(s["pasta"], s["uid"], ler=s.get("do_zero") is not True, gravar=gravar), so_ela:
            return fn(s, *args, **kwargs)
    return executar


def _antes_de_rodar(s, preparar, assinatura_lung, log):
    """O que esta execução vai guardar no fim: {"gravar": bool, "assinatura": texto}. O preparo recusado levanta aqui."""
    import radai_guarda
    fora = {"gravar": False, "assinatura": ""}
    if assinatura_lung is not None or s.get("so_pos") or s.get("zip") or not tela_declarou(s) or (e_estudo(s) and not preparar):
        return fora
    if not preparar and not radai_guarda.autorizada():
        return fora
    try:
        motivo = radai_guarda.recusa(s["pasta"], 1 << 28)
        if not motivo and not radai_guarda.imagem_da_serie(s["pasta"], s["uid"]):
            motivo = radai_guarda.SEM_GRADE
        if motivo and preparar:
            raise radai_guarda.Recusada(motivo)
        if motivo:
            if log:
                log("nada fica guardado ao lado desta serie (%s)" % motivo)
            return fora
        return {"gravar": True, "assinatura": "" if e_estudo(s) else radai_guarda.assinatura_da_escolha(s)}
    except radai_guarda.Recusada:
        raise
    except Exception as erro:
        if preparar:
            raise
        if log:
            log("nada fica guardado ao lado desta serie (%s)" % type(erro).__name__)
        return fora


def _anotar_as_regioes(s, regioes, cruas, stage, log, ref=None):
    import radai_guarda
    import radai_topography
    try:
        rm = str(s.get("modalidade") or "CT").upper() == "MR"
        base = (cruas or {}).get("total_mr") or {}
        base_rm = [nome for nome, tem in (("coluna", any(str(k).startswith(("vertebrae", "sacrum")) for k in base)),
                                          ("figado", "liver" in base),
                                          ("encefalo", ref is not None and _encefalo_na_rm(ref, cruas))) if tem] if rm else None
        radai_guarda.anotar(s["pasta"], s["uid"], regioes=regioes, base_rm=base_rm,
                            perfil_pelve=None if rm else radai_topography._perfil_pelve_dicom(stage, s["uid"])[0])
    except Exception as erro:
        if log:
            log("nao anotei as regioes ao lado da serie (%s)" % type(erro).__name__)



_FALHA_QUE_FICA = frozenset(("inelegivel", "nao_instalado", "parcial", "lateralidade_recusada", "nao_rodou", "pacote_incompleto"))


def _so_falta_sequencia(falharam):
    """O exame não tem a sequência de RM que a tarefa pede: rodar de novo não muda, e a série não fica como falha."""
    classes = {f.get("classe") for f in falharam or ()}
    return "sem_sequencia" in classes and classes - {"sem_sequencia"} <= _FALHA_QUE_FICA


def _guardar_o_feito(s, res, da_escolha, sd, fontes, temporaria, regioes, faltou, campos, segundos, log, cancelado):
    """A entrega desta escolha e a soma ao NIfTI. No pedido à mão, erro aqui vai ao registro e não muda o desfecho."""
    import radai_guarda
    preparar, passo = s.get("preparar") is True, str(s.get("passo") or "")
    passageira = bool(campos.get("tasks_puladas_por_memoria") or campos.get("parcial")
                      or any(f.get("classe") not in _FALHA_QUE_FICA for f in campos.get("tasks_falharam") or ()))
    try:
        if not e_estudo(s):
            rt = fontes[0]["rt"]
            if passageira:
                if log:
                    log("a entrega nao fica guardada como pronta: faltou tarefa que ainda pode rodar")
            else:
                nomes = getattr(sd, "nomes_da_entrega", None) or {}
                ok, motivo = radai_guarda.guardar_entrega(
                    s["pasta"], s["uid"], da_escolha["assinatura"], (list(sd.gravados or ()) or ["oar"])[0], rt,
                    dict(nomes={k: dict(nomes.get(k) or {}) for k in ("chaves", "origem")}, passo=passo,
                         estruturas=res.get("estruturas"), lados=list(res.get("lados") or ()),
                         faltou=list(res.get("faltou") or ()), campos=campos))
                if not ok:
                    raise OSError("entrega nao guardada: %s" % (motivo or "sem assinatura"))
            with tempfile.TemporaryDirectory(prefix="radai_soma_") as copia:
                # GUARDA: a soma escreve avisos no RTSTRUCT que lê; o da pasta do paciente já foi conferido e não muda mais.
                de_fora = os.path.join(copia, "entrega.dcm")
                shutil.copy2(rt, de_fora)
                _gravar_o_estudo(s, [dict(fontes[0], rt=de_fora)], temporaria, regioes, faltou, segundos, log,
                                 lados=res.get("lados") or (), cancelado=cancelado, manter="tudo", trocar=preparar,
                                 malhas=False, anotar=False)
            if not preparar:
                radai_guarda.medir_de_novo(s["pasta"], s["uid"])
        if preparar:
            res["assinatura_da_escolha"] = da_escolha["assinatura"]
            if passageira and not _so_falta_sequencia(campos.get("tasks_falharam")):
                res["falta_tentar"] = True
            res["rs"] = ""
    except Exception as erro:
        if preparar:
            raise
        if log:
            log("nao guardei esta entrega para a proxima vez (%s: %s)" % (type(erro).__name__, _motivo_do_erro(erro)[:160]))


def _anotar_o_passo(s, res, log):
    """O desfecho do preparo na lista da série. Pausado, cancelado ou com outra estação não conta como tentativa."""
    import radai_guarda as g
    if not s.get("passo") or res.get("pausado") or res.get("cancelado") or res.get("pulo") or res.get("recusa") in g.PASSAGEIRAS:
        return
    motivo = str(res.get("erro") or "")[:200]
    if res.get("recusa") or res.get("nao_contornavel") or (motivo and _so_falta_sequencia(res.get("tasks_falharam"))):
        como = g.NAO_CABE
    elif motivo or res.get("falta_tentar"):
        como = g.FALHOU
    else:
        como = g.SEM_ACHADO if res.get("sem_achado") else g.PRONTO
    res["passo_estado"] = como
    try:
        feito = g.anotar(s["pasta"], s["uid"], passo=str(s["passo"]), resultado=dict(
            estado=como, motivo=motivo, assinatura=res.get("assinatura_da_escolha") or ""))
    except Exception as erro:
        feito = False
        motivo = type(erro).__name__
    if not feito and log:
        log("nao anotei o passo %s ao lado da serie (%s)" % (s["passo"], motivo))


def preparar_uma(serie, job, log=None):
    """Roda uma escolha de uma série e a guarda ao lado dela, sem RTSTRUCT. `serie` leva a carga e `passo`.

    `job` é o andamento de quem prepara: {"pausar": True} solta a vez no fim da tarefa em curso. Devolve o `res` de
    `_uma_serie`, com `passo_estado`, e `recusa` quando a pasta não aceita a guarda."""
    import radai_devices
    import radai_guarda
    extra = {k: serie[k] for k in ("passo",) if serie.get(k)}
    s = _com_escolhas_da_tela({"series": [radai_guarda.como_a_tela(dict(serie, substituir=False))]})[0]
    s = dict(_congelar_fast(s), preparar=True, **extra)
    s.setdefault("curto", str(s.get("uid") or "")[-8:])
    for k, v in (("cancelar", False), ("pausar", False), ("tarefas_progresso", {}), ("etapa", ""), ("atual", ""), ("parte", "")):
        job.setdefault(k, v)
    with radai_devices.baixa_prioridade():
        return _uma_serie(s, False, None, _CFG.get("device", "auto"), _CFG.get("python_exe"),
                          _CFG.get("timeout_task_s", 10800), _CFG.get("timeout_task_s", 10800), log or _CFG.get("log"),
                          _CFG.get("marcadores") or {}, str(_CFG.get("maquina") or ""), float(_CFG.get("heartbeat_s", 300)),
                          float(_CFG.get("suavizar_mm", 1.0) or 0), job=job)


@_desempenho.perfilar_serie
@_cache_motores.por_serie
@_com_guarda
@_memory_phase("pipeline")
def _uma_serie(s, incluir_nv, tasks, device, python_exe,
               timeout_task_s, timeout_nv_s, log, marcadores, maquina,
               heartbeat_s, suavizar_mm=1.5, ao_receber_nodulos=None, ao_receber_4d=None, assinatura_lung=None, job=None):
    """`preparar` na série: o mesmo caminho da entrega, com o resultado ao lado da série e nenhum RTSTRUCT na pasta.

    `job`: o andamento de quem prepara. Sem ele, o preparo escreveria no cartão do pedido à mão."""
    import engine
    import radai_guarda
    preparar = s.get("preparar") is True
    if preparar and job is None:
        raise ValueError("O preparo precisa do seu próprio andamento.")
    # GUARDA: nome local de propósito: daqui para baixo, `_JOB` e `_passo` são os desta execução, inclusive nas funções de dentro.
    _JOB = globals()["_JOB"] if job is None else job

    def _passo(etapa, atual=None):
        return globals()["_passo"](etapa, atual) if job is None else globals()["_passo"](etapa, atual, job=job)
    t0 = time.time()
    _coletor = None
    try:
        import radai_records
        _coletor = radai_records.Coletor(log)
        log = _coletor
    except Exception:
        pass
    log = _com_sonda(log) if job is None else log
    rotulo = "%s · %s" % (s.get("pid", "?"), s.get("curto", ""))
    _abrir_cronometro(log)

    estudo = e_estudo(s)
    if estudo:
        s = dict(s, modo="auto")
        _recusa = recusa_do_estudo(s)
        if _recusa:
            if log:
                log("nao rodei %s: %s" % (rotulo, _recusa))
            return {"uid": s["uid"], "pid": s.get("pid", ""), "curto": s.get("curto", ""), "pasta": s.get("pasta", ""),
                    "rs": "", "estruturas": 0, "v3d": 0, "segundos": 0.0, "pulada": "", "pulo": "", "erro": _recusa}
    if s.get("zip"):
        _real, _erro_zip = resolver_pasta(s)
        if _erro_zip or not _real or not os.path.isabs(_real):
            res = {"uid": s["uid"], "pid": s.get("pid", ""),
                   "curto": s.get("curto", ""), "pasta": s.get("pasta", ""),
                   "rs": "", "estruturas": 0, "v3d": 0, "segundos": 0.0,
                   "pulada": "", "pulo": "", "erro": ""}
            res["erro"] = ("nao consegui abrir o pacote da serie (%s) — nada "
                           "foi gravado" % (_erro_zip or "caminho relativo"))
            if log:
                log("pulei %s: %s" % (rotulo, res["erro"]))
            return res
        s = dict(s)
        s["pasta"] = _real
        _extracao_em_uso(_real)

    res = {"uid": s["uid"], "pid": s.get("pid", ""), "curto": s.get("curto", ""),
           "pasta": s["pasta"], "rs": "", "estruturas": 0, "v3d": 0,
           "segundos": 0.0, "erro": "", "pulada": "", "pulo": ""}
    stage, tenho_lock, parar_hb, _corretor = None, False, threading.Event(), None
    import radai_archive as _arq_serie
    _tmp_serie = _arq_serie.TemporariaDaSerie()




    adicional = estudo or preparar or assinatura_lung is not None
    _substituir = (not adicional and s.get("substituir") is True)
    _subst = {"lado": None, "entregou": False}
    _resolver_afastado = (marcadores or {}).get("resolver_done_afastado")
    if not adicional and _resolver_afastado is not None:
        try:
            _resolver_afastado(s["pasta"], s["uid"])
        except Exception:
            pass
    _afastar_sem_rs = (marcadores or {}).get("afastar_sem_rtstruct")
    if not adicional and _afastar_sem_rs is not None:
        try:
            if _afastar_sem_rs(s["pasta"], s["uid"]) and log:
                log("%s tinha o marcador de pronta sem nenhum RTSTRUCT RadAI "
                    "no disco: nao vale como pronta, e eu refaco" % rotulo)
        except Exception:
            pass
    try:
        if _substituir and marcadores["has_marker"](s["pasta"], s["uid"], "done"):
            if log:
                log("%s ja estava concluida, e o «Substituir» foi confirmado "
                    "na tela: refaco. O marcador anterior sai so na hora de "
                    "gravar, e volta se esta execucao nao entregar" % rotulo)
        elif not adicional and marcadores["has_marker"](s["pasta"], s["uid"], "done"):
            res["pulada"] = "ja concluida (marcador done)"
            res["pulo"] = "concluida"
            if log:
                log("pulei %s: %s" % (rotulo, res["pulada"]))
            return res
    except Exception:
        pass

    def _reivindicar():
        return bool(marcadores["claim"](
            s["pasta"], s["uid"],
            {"machine": maquina, "origem": "watcher" if preparar else "rodar agora",
             "start": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}))

    if preparar and radai_guarda.pediram_a_vez(s["pasta"], s["uid"]):
        res["pulada"], res["pulo"] = "outra estacao pediu esta serie a mao", "outra"
        return res
    try:
        tenho_lock = _reivindicar()
        if not tenho_lock and not preparar:
            tenho_lock = _esperar_o_watcher_soltar(s, marcadores, _reivindicar, lambda: _passo(FRASE_PREPARANDO_EM_OUTRA, rotulo),
                                                   lambda: _JOB.get("cancelar") or _JOB.get("pausar"), log)
    except Exception as e:
        res["erro"] = "nao consegui reivindicar: %s" % str(e)[:150]
        return res
    if not tenho_lock:
        res["pulada"] = "outra estacao esta processando (ou pasta sem permissao)"
        res["pulo"] = "outra"
        res["dono"] = _dono_do_lock(s, marcadores)
        if log:
            log("pulei %s: %s%s" % (rotulo, res["pulada"],
                                    (" -- lock de %s" % res["dono"])
                                    if res["dono"] else ""))
        return res

    _entrega = {"reservada": False}
    _entrega_trava = threading.Lock()
    _renovar_entrega = marcadores.get("renovar_entrega")

    _parar = threading.Event()
    if estudo:
        with _TRAVA:
            _PARAR_ESTUDO[s["uid"]] = _parar

    def _cancelou():
        return bool(_JOB.get("cancelar") or _parar.is_set())

    def _parar_o_estudo():
        # GUARDA: fora das redes ninguém mais ouve o cancelamento, e o estudo novo trocaria o anterior.
        if (estudo or preparar) and _cancelou():
            raise engine.Cancelado("Interrompido antes da gravação do estudo.")
        if preparar and _JOB.get("pausar"):
            raise engine.PausaDaFila("Preparo pausado entre tarefas. O que terminou está guardado.")

    def _bater_entrega():
        with _entrega_trava:
            if _entrega["reservada"] and _renovar_entrega is not None:
                _renovar_entrega(s["pasta"], s["uid"])
    _hb = None
    dev = None
    _do_job = {}
    _escolha_da_serie = None
    _passos_do_full = None
    _seg_full = None
    _etapas_ts = []
    _tasks_ok = []
    _tasks_falharam = []
    _medidas = {}
    _esc = None
    jid = None
    _origem = None
    _anat = {"regioes": (), "coracao_cm3": None, "pescoco": None,
             "laudo": []}
    _niveis = None
    _mot = None
    _travamentos = []
    _recortes = {}
    _puladas = []
    _meta_da_entrega = {}
    _sem_estrutura = []
    _do_cache = []
    _chaves_do_cache = {}
    _faltou = []
    _pul_mem = []
    _parcial_da_entrega = {}
    _oar_fora_valeu = []
    _fora_por_regiao = [None]
    _neuro = ()
    _log_motor = []
    # GUARDA: tudo o que pode levantar depois do claim fica dentro do try; so o finally solta a trava.
    try:
        log = _abrir_log_e_caso_do_lote(s, marcadores, log)
        _hb = threading.Thread(
            target=bater_lock,
            args=(marcadores["renovar"], s["pasta"], s["uid"], parar_hb,
                  heartbeat_s, log),
            kwargs={"entrega": _bater_entrega},
            daemon=True)
        _hb.start()
        _arq_serie.conferir_escrita_no_destino(s["pasta"])
        if not adicional and not s.get("so_pos") and tela_declarou(s) and not s.get("zip"):
            import radai_entrega_pronta
            # GUARDA: a entrega pronta só vale para a mesma escolha, na mesma receita e com as mesmas imagens.
            _pronta = None if s.get("do_zero") else radai_entrega_pronta.achar(s)
            if _pronta:
                _passo("Gravando estruturas", rotulo)
                try:
                    res.update(radai_entrega_pronta.entregar(s, _pronta, marcadores, maquina, log=log, inicio=t0))
                    _subst["entregou"] = True
                    _notificar_a_serie("ok", s, log, gravados=res.get("conjuntos"), aviso=bool(res.get("lados")))
                    return res
                except (PrimeiraEntregaValeu, _arq_serie.TemporarioCurto, _arq_serie.DestinoSemEscrita):
                    raise
                except Exception as erro:
                    # GUARDA: o que está guardado é atalho; se ele não serve, a série roda como sempre.
                    if log:
                        log("a entrega guardada nao serviu (%s): a serie roda do começo" % type(erro).__name__)
        _da_escolha = _antes_de_rodar(s, preparar, assinatura_lung, log)
        _passo("copiando a serie", rotulo)
        pasta_real, erro_zip = resolver_pasta(s)
        if erro_zip:
            raise RuntimeError("nao consegui abrir o pacote da serie: %s"
                               % erro_zip)
        if not pasta_real or not os.path.isdir(pasta_real):
            raise RuntimeError("nao achei a pasta da serie (%s)"
                               % (pasta_real or s.get("pasta") or "?"))
        if adicional:
            import radai_lung
        if assinatura_lung is not None:
            if radai_lung._inspecionar(s)[2] != assinatura_lung:
                raise ValueError("A série mudou após a seleção. Recarregue a pasta.")
        s, arquivos = _arquivos_para_copia(s, pasta_real)
        s = _metadados_da_serie(s, arquivos)
        _tmp_serie.abrir()
        reserva, _ = _arq_serie.conferir_espaco_da_serie(arquivos, n_tasks=len(tasks or []))
        stage = tempfile.mkdtemp(prefix="radai_lote_")
        if preparar:
            _desempenho.medir_io("copia", engine.copy_sorted, arquivos, stage)
        else:
            _desempenho.medir_io("copia", _pre_carga.copiar, "lote", s, arquivos, stage, engine.copy_sorted)
        ref = _desempenho.medir_io("leitura", engine.load_sitk, stage)
        _cache_motores.volume_dos_motores(ref)
        engine.conferir_volume_contornavel(
            ref, min_cortes=5, modalidade=str(s.get("modalidade") or "CT"))
        try:
            import radai_records as _reg_med
            _medidas.update(_reg_med.medidas_da_imagem(ref, len(arquivos)))
        except Exception:
            pass

        dev = engine._resolve_device(device)
        masks = {}
        jid = engine._job_new()
        if hasattr(engine, "registrar_serie"):
            engine.registrar_serie(jid, s["uid"])
        with _TRAVA:
            if job is None:
                _EXECUCOES[s["uid"]] = jid
            _JOB["jid"] = jid
            if _JOB.get("pausar") and hasattr(engine, "registrar_serie"):
                engine._set(jid, pausar=True)
            if _parar.is_set():
                engine._set(jid, cancelar=True)

        parar_dren = threading.Event()
        _drenador = None
        if log:
            _drenador = threading.Thread(
                target=engine.drenar_log,
                args=(jid, (lambda ln: log("   " + ln)), parar_dren),
                daemon=True)
            _drenador.start()
        import radai_modes as _md

        _esc = escolha_da_serie(s)
        _desempenho.medir_esforco(_esc["esforco"])
        marcadas = set(_esc["tasks_marcadas"])
        if _esc["protocolos_3d"]:
            marcadas.update(t for t in _md.tasks_do_estudo_3d(
                _esc["protocolos_3d"], _esc["modalidade"]) if t != _md.base_de(_esc["modalidade"]) and _esc["tasks"].get(t, 1))
        _pp_da_vez = protocolo_proprio_da_escolha(_esc)
        escopo_study = escopo_da_escolha(_esc)
        opcoes_do_cache = {"escopo_fabrica": escopo_study} if escopo_study is not None else {}
        import radai_axila, radai_pelve
        if _esc["modalidade"] == "CT":
            # GUARDA: o cache guarda só os rótulos lidos, e a tarefa pélvica lê outros.
            opcoes_do_cache["pelve"] = [_esc.get("pelve_c19"), radai_pelve.disponivel()]
            if _esc.get("mama_drenagens"):
                opcoes_do_cache["mama_drenagens"] = list(_esc["mama_drenagens"])
        if estudo:
            opcoes_do_cache["estudo"] = _esc["pelve_do_estudo"]
        if _esc["vertebras_so_marcadas"]:
            opcoes_do_cache["vertebras"] = list(_esc["vertebras_alvo"])
        engine.configurar_cache_entrega(jid, modo=_esc["modo"], oar_fora=_esc["oar_fora"],
                                       prv_da=prv_da_solicitado(_esc),
                                       protocolos=_esc["protocolos"], protocolo=_pp_da_vez,
                                       tasks_marcadas=sorted(marcadas),
                                       anatomia_geral_full=_esc["anatomia_geral_full"],
                                       modalidade=_esc["modalidade"], tasks=sorted(
                                           {t for t, on in _esc["tasks"].items() if on}),
                                       comparadores=[c for c, on in _esc["comparacao"].items() if on],
                                       **opcoes_do_cache)
        _escolha_da_serie = dict(_esc)
        if _esc["modo"] == _md.MODO_PERSO:
            _escolha_da_serie.pop("da_tela", None)
            _escolha_da_serie.update({
                "protocolos": list(_esc["protocolos"]),
                "tasks": dict(_esc["tasks"]),
                "comparacao": dict(_esc["comparacao"]),
                "oar_fora": list(_esc["oar_fora"])})
        if log and s.get("legado_v82"):
            log("a serie veio com a escolha da v8.2 (%s), que saiu: ela roda "
                "no modo %s" % (", ".join(s.get("legado_v82") or ()),
                                _esc["modo"].upper()))
        modalidade = str(s.get("modalidade") or "CT")
        base = _md.base_de(modalidade)
        try:
            import radai_tasks as _rt
            base = (_rt.lista_para_rodar([base], log=log) or [base])[0]
        except Exception:
            pass
        from radai_velocidade_tc import base_para_o_esforco, incompatibilidade_do_cache, mm_da_escolha
        base = base_para_o_esforco(_esc, base)
        base_tc_mm = mm_da_escolha(_esc, base)
        if s.get("so_pos"):
            divergencia = incompatibilidade_do_cache(
                _esc, s.get("so_pos_base_mm", "1.5"), s.get("so_pos_body_ultra", False))
            if divergencia:
                raise ValueError(divergencia)
        _escolha_da_serie["base_tc_mm"] = base_tc_mm

        if not base_alimenta_o_entregue(modalidade):
            raise RuntimeError(
                "a base desta modalidade nao chega ao contorno entregue "
                "(%s -> %s): %s nao tem rotulo em engine.TS_MAP, entao o "
                "RTSTRUCT sairia vazio. Falta mapear as estruturas de %s "
                "para TG-263." % (modalidade, base, base, base))

        _lista_explicita = [t for t in (tasks or ()) if t]

        _recorte = recorte_no_corpo_da_estacao()
        cruas = {}

        tasks, _origem = tasks_iniciais(s, _lista_explicita, log)
        try:
            tasks = list(_rt.lista_para_rodar(list(tasks), log=log))
        except Exception:
            tasks = list(tasks)
        try:
            _fam_base = _rt.familia_da_task(base)
            tasks = [base] + [t for t in tasks
                              if _rt.familia_da_task(t) != _fam_base]
        except Exception:
            tasks = [base] + [t for t in tasks if t != base]
        # GUARDA: `sem_a_base` só vale com tarefa do NEURO RT ligada; sem ela a série ficaria sem nada para entregar.
        _sem_base = _origem == "perso" and sem_a_base(_esc)
        if _sem_base:
            tasks = []
        if log:
            log("modo da serie: %s | base | %s" % (
                {"auto": "AUTO",
                 "perso": "PERSONALIZADO"}.get(_origem, _origem), "nao roda" if _sem_base else base))

        _anat = {"regioes": (), "coracao_cm3": None, "pescoco": None,
                 "laudo": []}
        _neuro = neuro_da_escolha(_esc)
        permitidas_, achados_ = _achados_e_permitidas()
        de_fabrica = _fabrica_no_cranio(_esc, _origem) if base == "total_v3" else ()
        sem_tronco = set()

        def _antes_da_task(task, _masks, _cruas):
            if task in sem_tronco:
                return u"base de crânio sem rótulos de tronco; tarefa de fábrica dispensada"
            return None

        def _depois_da_base(t, masks_ate_aqui, cruas_ate_aqui):
            try:
                if _rt.familia_da_task(t) != _rt.familia_da_task(base):
                    return []
            except Exception:
                if t != base:
                    return []
            try:
                import radai_geom as _geom
                _grade_b = _geom.Grade.de_sitk(ref)
            except Exception:
                _grade_b = None
            import radai_topography as _tp_anat
            _an = _tp_anat.anatomia_da_base(
                masks_ate_aqui, _grade_b, cruas=cruas_ate_aqui, motor=engine)
            reg, laudo = _an["regioes"], list(_an["laudo"])
            cor, pes = _an["coracao_cm3"], _an["pescoco"]
            _anat.update({"regioes": tuple(reg), "laudo": list(laudo),
                          "coracao_cm3": cor, "pescoco": pes})
            if estudo:
                import radai_estudo_indice
                with _TRAVA:
                    _JOB.setdefault("estudo", {}).update(
                        regioes=list(reg), previsto=radai_estudo_indice.tempo_medido(modalidade, reg))
            if log:
                log("anatomia da serie (depois da base): %s"
                    % (", ".join(reg) or "nenhuma regiao com lista"))
                for ln in laudo:
                    log("   " + ln)
            if de_fabrica and _sem_tronco_na_base(cruas_ate_aqui.get(base), engine):
                sem_tronco.update(de_fabrica)
            hepaticas = list(_md.complementos_hepaticos_mr(cruas_ate_aqui, modalidade, _origem))
            if _origem != _md.MODO_AUTO:
                if escopo_study is not None or _pp_da_vez is not None:



                    return []
                return hepaticas
            novas = list(tasks_depois_da_base(
                _origem, reg, cor, modalidade, permitidas=permitidas_,
                achados=achados_, catalogo=_catalogo_de_tasks())) + hepaticas
            if estudo:
                novas += [t for t in _md.tasks_do_estudo_anatomico(
                    reg, modalidade, permitidas=permitidas_, achados=achados_, catalogo=_catalogo_de_tasks(),
                    cruas=cruas_ate_aqui) if t not in novas]
            try:
                novas = list(_rt.lista_para_rodar(novas, log=log))
            except Exception:
                pass
            if log:
                log("pela anatomia (%s): %s"
                    % (_origem.upper(), ", ".join(novas) or "so a base"))
            _registrar_tarefas(novas)
            if _origem == _md.MODO_AUTO:
                adicionais = list(_md.motores_do_auto(reg, modalidade))
                if pes and pes[0] and modalidade == "CT":
                    adicionais.append("hnlnl")
                _registrar_tarefas(adicionais)
            return novas

        _obrig = tuple(tasks) if _origem == "lista" else ()
        _erros_das_tasks = {}
        _falharam_antes = dict(
            (f["task"], f) for f in (s.get("so_pos_falharam") or ())
            if isinstance(f, dict) and f.get("task")) if s.get("so_pos") else {}

        def _registrar_tarefas(nomes, estado=None):
            if estado in ("completed", "empty") and "moose_lv" in nomes and "moose_lv" not in _tasks_ok:
                _tasks_ok.append("moose_lv")
            with _TRAVA:
                progresso = _JOB.setdefault("tarefas_progresso", {})
                for nome in nomes:
                    if estado:
                        progresso[nome] = estado
                    else:
                        progresso.setdefault(nome, "queued")
                if estudo and not preparar:
                    _cronometrar_estudo(_JOB.setdefault("estudo", {}), nomes, estado)
            radai_pulso.notificar_mudanca("fila")

        def _motor_comecou(nomes, estado=None):
            if estado == "running":
                _parar_o_estudo()
            _registrar_tarefas(nomes, estado)

        def _rodar_uma(ref_, t, device_, jid_, **kw):
            _parar_o_estudo()
            _registrar_tarefas([t], "running")
            if not s.get("so_pos") and not preparar:
                _pre_carga.adiantar("lote", lambda proxima: _arquivos_para_copia(proxima, proxima["pasta"])[1],
                                    engine.copy_sorted, reserva, permitido=lambda: not _parar_de_esperar())
            if s.get("so_pos"):
                kw["so_cache"] = True
            try:
                return engine.run_ts_task(ref_, t, device=device_, jid=jid_,
                                          **kw)
            except BaseException as _e_t:
                _erros_das_tasks[t] = _e_t
                raise

        def _ao_terminar(t, dados):
            _registrar_tarefas([t], "completed" if dados.get("ok") else "failed")
            try:
                import radai_records as _reg_t
                try:
                    _job_t = engine._job(jid) or {}
                except Exception:
                    _job_t = {}
                _etapas_ts.append(_reg_t.etapa_da_task(
                    t, float(dados.get("segundos") or 0.0),
                    maquina or _maquina_desta_estacao(),
                    _reg_t.dispositivo_da_task(_job_t, t, dev),
                    falhou=not dados.get("ok")))
            except Exception:
                pass
            if dados.get("ok"):
                _passo("segmentando: %s (pronta)" % t, rotulo)

        def _ao_falhar(t, e_t):
            _registrar_tarefas([t], "failed")
            if t == "lung_nodules":
                if log:
                    log("ACHADO: nódulos falharam; a anatomia segue independente (%s)." % type(e_t).__name__)
                return False
            if not _task_marcada_pode_falhar(e_t):
                return True
            if type(e_t).__name__ == "SemCacheParaOPos":
                # GUARDA: a task que ja tinha falhado na entrega volta como
                # a mesma falha registrada; qualquer outra sem cache derruba.
                if t not in _falharam_antes:
                    return True
                if log:
                    log("a task `%s` tinha falhado na entrega e nao esta no "
                        "cache: fica de fora de novo, com o mesmo motivo" % t)
                return False
            if log:
                log("a task `%s` FALHOU nesta serie (%s: %s) — a serie "
                    "segue: o entregue sai sem o que ela daria"
                    % (t, _classe_do_erro(e_t), _motivo_do_erro(e_t)[:200]))
                try:
                    import traceback as _tb
                    for _l in _tb.format_exception(
                            type(e_t), e_t, e_t.__traceback__):
                        for _ll in str(_l).rstrip().splitlines():
                            log("   " + _ll)
                except Exception:
                    pass
            return False

        _registrar_tarefas(([] if _sem_base else [base]) + list(tasks or ()) + list(_neuro))
        if _origem == _md.MODO_PERSO:
            planejados = motores_do_perso(_esc)
            _registrar_tarefas([nome for nome in ("hnlnl", "cranio_ct") if planejados.get(nome)])
        if not _sem_base:
            _passo("segmentando: %s" % base, rotulo)
        import radai_v9_ts
        try:
            _res_t = engine.rodar_tasks(
                ref, tasks, dev, jid, timeout_s=timeout_task_s,
                perfil_v9=lambda t: radai_v9_ts.perfil(_esc, _anat["regioes"], t),
                trava=_trava_do_lote(), rodar=_rodar_uma,
                depois_de=_depois_da_base, antes_de=_antes_da_task,
                ao_terminar=_ao_terminar,
                ao_falhar=_ao_falhar, classificar=_classe_do_erro,
                obrigatorias=_obrig, modo=_origem, cruas=cruas,
                recorte_no_corpo=_recorte, base_tc_mm=base_tc_mm,
                destinos_base=destinos_do_esforco(_esc, _pp_da_vez) if not s.get("so_pos") else (),
                esforco=_esc["esforco"],
                cavidades_necessarias=lambda: cavidades_na_serie(_esc, _anat["regioes"], _pp_da_vez, marcadas, _lista_explicita),
                vasos_no_nodulo=vasos_so_no_nodulo(_esc),

                sem_portao=("headneck_muscles",) if _esc.get("mama_drenagens") else (),
                body_ultra=(_esc["modalidade"] == "CT" and (s.get("so_pos_body_ultra") if s.get("so_pos") else _esc["esforco"] == "ultra")))
            base_tc_mm = _res_t.get("base_tc_mm", base_tc_mm)
            _escolha_da_serie["base_tc_mm"] = base_tc_mm
            masks = dict(_res_t.get("masks") or {})
            _tasks_ok.extend(_res_t.get("rodaram") or ())
            for _f in _res_t.get("falharam") or ():
                _t = (_f or {}).get("task")
                _ex = _erros_das_tasks.get(_t)
                if (_t in _falharam_antes
                        and type(_ex).__name__ == "SemCacheParaOPos"):
                    _tasks_falharam.append(dict(_falharam_antes[_t]))
                    continue
                _tasks_falharam.append({
                    "task": _t,
                    "erro": (_motivo_do_erro(_ex) if _ex is not None
                             else _sem_caminho_nem_uid(
                                 str((_f or {}).get("erro") or u"")))[:300],
                    "classe": str((_f or {}).get("classe") or u"")})
            _travamentos.extend(dict(x) for x in
                                (_res_t.get("travamentos") or ()))
            _recortes.update(dict(_res_t.get("recortes") or {}))
            _puladas.extend(dict(x) for x in (_res_t.get("puladas") or ()))
            _pul_mem[:] = _pendentes_por_memoria({"tasks_puladas_por_memoria":
                                                  _pul_mem}, _res_t)
            _sem_estrutura.extend(dict(x) for x in
                                  (_res_t.get("ausentes") or ()))

            _sem_estrutura.extend(dict(x) for x in _puladas if x["task"] in _esc["tasks_marcadas"]
                                  and engine.FRASE_DO_PORTAO in x["motivo"])
            tasks = list(tasks) + [t for t in _tasks_ok if t not in tasks] \
                + [f.get("task") for f in _tasks_falharam
                   if f.get("task") not in tasks]
        finally:
            parar_dren.set()
            if _drenador is not None:
                try:
                    _drenador.join(timeout=10.0)
                except Exception:
                    pass
            try:
                import radai_records as _reg
                _job_fim = engine._job(jid)
                del _log_motor[:]
                _log_motor.extend(str(x) for x in
                                  ((_job_fim or {}).get("log") or ()))
                _do_job.update(_reg.do_job(_job_fim))
                _pul_mem[:] = _pendentes_por_memoria(
                    {"tasks_puladas_por_memoria": _pul_mem}, _job_fim)
                for _k in ("planos", "travamentos", "recortes"):
                    if (_job_fim or {}).get(_k):
                        _do_job.setdefault("_" + _k, _job_fim.get(_k))
                _do_cache[:] = sorted(
                    t for t, v in dict((_job_fim or {}).get("cache")
                                       or {}).items()
                    if (v or {}).get("lido"))
                _chaves_do_cache.update(
                    (t, (v or {}).get("chave")) for t, v in
                    dict((_job_fim or {}).get("cache") or {}).items()
                    if (v or {}).get("chave"))
            except Exception as _e:
                _do_job["job_ilegivel"] = type(_e).__name__
            try:
                with _TRAVA:
                    if job is None:
                        _EXECUCOES.pop(s["uid"], None)
                    if _JOB.get("jid") == jid:
                        _JOB.pop("jid", None)
                engine._job_del(jid)
            except Exception:
                pass
        if not masks and not _neuro:
            res["tasks_falharam"] = [dict(f) for f in _tasks_falharam]
            raise RuntimeError("nenhuma estrutura gerada")
        # GUARDA: sem a base não há região medida; anotar o vazio apagaria o que o AUTO já disse desta série.
        if _da_escolha["gravar"] and not _sem_base:
            _anotar_as_regioes(s, _anat["regioes"], cruas, stage, log, ref)
        if log:
            log("%d mascara(s) da inferencia (do modelo, antes do "
                "pos-processamento do FULL)" % len(masks))

        import radai_sets as _rs_nome
        rs_name = "RS_RadAI_%s_%s.dcm" % (_rs_nome.data_do_nome(s),
                                          s.get("curto", "serie"))

        if assinatura_lung is not None:
            from uuid import uuid4
            rs_name = "RS_RadAI_STUDY_LUNG_%s_%s.dcm" % (uuid4().hex, s["uid"][-8:])

        _mot, _mot_origem = motores_da_serie(s, incluir_nv, _anat["regioes"])
        _niveis = {"rodam": False, "motivo": u""}
        if _origem == _md.MODO_AUTO:
            ligados, _niveis = motores_do_auto_pela_base(_anat, modalidade)
            _mot.update(ligados)
        elif _origem == _md.MODO_PERSO:
            _niveis = {"rodam": bool(_mot.get("hnlnl")),
                       "motivo": u"pela escolha da serie (protocolo ou chave)"}
        else:
            _niveis = {"rodam": False,
                       "motivo": MOTIVO_DOS_NIVEIS_FORA_DO_MODO.get(
                           _origem, MOTIVO_DOS_NIVEIS_FORA_DO_MODO["lista"])}
        if log:
            _ligados = [m for m in MOTORES_DO_LOTE if _mot.get(m)]
            log("motores adicionais desta serie: %s (%s)"
                % (", ".join(_ligados) or "nenhum",
                   {"perso": "pela escolha da serie, no PERSONALIZADO",
                    "auto": "no AUTO os niveis cervicais pelo pescoco e o "
                            "encefalo em TC pela anatomia",
                    "lista": "a lista do chamador nao pede motor"}.get(
                        _mot_origem, _mot_origem)))
            if _origem == _md.MODO_AUTO and _niveis.get("motivo"):
                log("niveis cervicais: %s — %s"
                    % (u"rodam (níveis individuais no STUDY)"
                       if _niveis["rodam"] else u"nao rodam",
                       _niveis["motivo"]))

        try:
            import radai_geom
            _grade = radai_geom.Grade.de_sitk(ref)
        except Exception:
            _grade = None

        def _rodar_cads():
            try:
                import radai_cads_engine as CM
                _registrar_tarefas(["CADS"], "running")
                _passo("CADS (comparacao)", rotulo)
                resultado = CM.contornar(
                    stage, python_exe=python_exe,
                    dispositivo=engine._resolve_device(device),
                    timeout_s=None, log=log, ref=ref,
                    cancelado=lambda: bool(_JOB.get("cancelar"))) or {}
                _registrar_tarefas(["CADS"], "completed" if resultado else "empty")
                return resultado
            except Exception as e:
                _registrar_tarefas(["CADS"], "failed")
                _tasks_falharam.append({"task": "CADS", "classe": _classe_do_erro(e), "erro": _motivo_do_erro(e)})
                if log:
                    log("CADS nao rodou nesta serie (%s) — os outros "
                        "conjuntos nao foram afetados" % str(e)[:120])
                return {}
        cads_da_vez = {}
        _cads_antes = bool(_mot.get("cads")) and _liga_por_omissao("cads")
        if _cads_antes:
            cads_da_vez = _rodar_cads()

        try:
            import SimpleITK as _sitk
            _hu = _sitk.GetArrayViewFromImage(ref)
        except MemoryError:
            raise
        except Exception:
            _hu = None
        _mod_serie = str(s.get("modalidade") or "").strip().upper() or None

        try:
            import radai_topography as _tp
            _velhos = [] if adicional else list(_tp.entregas_a_substituir(
                _rs_da_serie(s["pasta"], s["uid"])))
        except Exception as _e:
            _velhos = []
            if log:
                log("nao consegui listar a entrega anterior (%s)" % str(_e)[:100])

        if s.get("so_pos"):

            _mot = dict(_mot)
            for cod in ("hnlnl", "cranio_ct"):
                _mot[cod] = cod in (s.get("so_pos_motores") or {})
        import radai_v9_motores as _v9m
        if _mot.get("cranio_ct"):
            depende = _v9m.buti_necessario(_esc, _anat["regioes"],
                destinos_do_esforco(_esc, _pp_da_vez) if _pp_da_vez else None)
            if not depende or not _v9m.tem_encefalo(ref,cruas):
                _mot["cranio_ct"] = False
                if log:
                    log("Buti dispensado: nenhuma estrutura solicitada depende dele." if not depende
                        else "Buti dispensado: encéfalo fora do campo.")
        def _falha_v9(t, e):
            _v9m.registrar_evento(res, _tasks_falharam, t, e)
        _tasks_ok.extend(_v9m.executar_selecao(
            _esc, _anat["regioes"], ref, cruas, device=dev, python_exe=python_exe,
            log=log, progresso=_motor_comecou, avisar=_falha_v9,
            avulso_salvo=_rs_nome.tasks_do_protocolo(_pp_da_vez) if _pp_da_vez else (),
            destinos_salvos=destinos_do_esforco(_esc, _pp_da_vez) if _pp_da_vez and not _esc["anatomia_geral_full"] else None,
            apenas_cache=s.get("so_pos_motores", {}) if s.get("so_pos") else None,
            cancelado=_cancelou))
        # GUARDA: a escolha da pelve vale só com pelve no campo. O sexo escrito no cabeçalho não decide o que sai.
        _pelve_pedida = _esc.get("pelve_do_estudo") if _esc["modalidade"] == "MR" or "pelve" in _anat["regioes"] else u""
        if _pelve_pedida == "prostata" and _esc["modalidade"] == "CT":
            _tasks_ok.extend(_v9m.executar_selecao(
                dict(_esc, modo=_md.MODO_PERSO, protocolos=("prostata",), tasks={}, tasks_marcadas=("cads_556_prostate",)),
                _anat["regioes"], ref, cruas, device=dev, python_exe=python_exe, log=log, progresso=_motor_comecou,
                avisar=_falha_v9, cancelado=_cancelou))
        _parar_o_estudo()
        hnl_da_vez = {}
        if _mot.get("hnlnl"):
            try:
                _registrar_tarefas(["hnlnl"], "running")
                _passo("niveis cervicais", rotulo)
                import radai_output as _ro_hnl
                hnl_da_vez = _ro_hnl.niveis_cervicais_da_serie(
                    ref, cruas, device=dev, log=log) or {}
                _registrar_tarefas(["hnlnl"], "completed" if hnl_da_vez else "empty")
            except Exception as e:
                _registrar_tarefas(["hnlnl"], "failed")
                _tasks_falharam.append({"task": "hnlnl", "classe": _classe_do_erro(e), "erro": _motivo_do_erro(e)})
                hnl_da_vez = {}
                if log:
                    log("niveis cervicais nao rodaram nesta serie (%s) — os "
                        "outros conjuntos nao foram afetados" % str(e)[:140])

        _parar_o_estudo()
        extras_da_vez = None
        _motores_full = [c for c in _md.MOTORES_NO_FULL if _mot.get(c)]
        if _motores_full:
            _registrar_tarefas(_motores_full, "running")
            try:
                _passo("motores do FULL", rotulo)
                import radai_motores_full as _rmf
                extras_da_vez = _rmf.motores_na_serie(
                    ref, cruas, _motores_full, device=dev, log=log,
                    modalidade=_mod_serie or "CT", python_exe=python_exe,
                    quiasma=quiasma_solicitado(_esc), progresso=_registrar_tarefas)
                falhos = {f["motor"] for f in _rmf.falhas_dos_extras(extras_da_vez)}
                for nome in _motores_full:
                    _registrar_tarefas([nome], "failed" if nome in falhos else "completed")
            except Exception as e:
                _registrar_tarefas(_motores_full, "failed")
                extras_da_vez = None
                if log:
                    log("motores do FULL nao rodaram nesta serie (%s) — os "
                        "outros conjuntos nao foram afetados" % str(e)[:140])
                try:
                    import radai_motores_full as _rmf
                    extras_da_vez = _rmf.falha_de_todos(
                        _motores_full, _rmf.FALHOU,
                        "%s: %s" % (type(e).__name__, str(e)[:140]))
                except Exception:
                    extras_da_vez = None
        _parar_o_estudo()

        if s.get("so_pos"):
            _cache_motores.conferir_refeito(_desempenho.motores_que_desenharam(hnl_da_vez, extras_da_vez) + _v9m.assinaturas_usadas())
        if _substituir:
            try:
                _subst["lado"] = _afastar_o_done(marcadores, s["pasta"],
                                                 s["uid"], maquina)
            except Exception as _e_sub:
                raise RuntimeError(
                    "nao consegui tirar o marcador de conclusao anterior "
                    "(%s): a entrega anterior fica como estava"
                    % type(_e_sub).__name__)
        if adicional:
            if not radai_lung.lock_proprio(marcadores["lock_e_meu"](s["pasta"], s["uid"])):
                raise RuntimeError("A reserva da série deixou de pertencer a esta estação.")
        else:
            _pode, _entrega["reservada"], _porque = reservar_a_entrega(
                marcadores, s["pasta"], s["uid"], log)
            if not _pode:
                raise PrimeiraEntregaValeu(_porque)
        import radai_output
        # GUARDA: o RTSTRUCT do estudo é matéria-prima. Nenhum .dcm pode aparecer na pasta da série.
        _destino = tempfile.mkdtemp(prefix="radai_estudo_") if estudo or preparar else s["pasta"]
        sd = radai_output.Saida(
            engine, stage, _destino, rs_name, tasks=tasks,
            versao="lote " + VERSAO_LOTE, suavizar_mm=suavizar_mm,
            log=log, grade=_grade, modalidade=_mod_serie)
        if not adicional:
            import radai_corrigidas
            _corretor = sd.corrigir = radai_corrigidas.da_serie(s, _pp_da_vez, log)
        if not adicional and _entrega["reservada"] and marcadores.get("conferir_dono_entrega"):
            sd.conferir_promocao = lambda: marcadores["conferir_dono_entrega"](s["pasta"], s["uid"])
        _passo("RadAI_FULL" if _esc["anatomia_geral_full"] else "RadAI_STUDY", rotulo)
        _torax = torax_pedido(s)
        _modo_da_saida = (_origem if _origem in _md.MODOS_DA_SERIE
                          else _md.MODO_AUTO)
        _so_estudo = ()
        _hnl_so_estudo = niveis_so_do_estudo(s)
        cruas_ent = cruas_do_entregue(cruas, _so_estudo)
        if ao_receber_4d is not None:
            _nod = cruas_ent.get("lung_nodules") or {}
            ao_receber_4d(ref, _nod.get("lung_nodules"), _nod.get("lung"))
        if ao_receber_nodulos is not None:
            if "lung_nodules" not in _tasks_ok:
                raise RuntimeError(u"A fase SBRT não concluiu a task de nódulos pulmonares.")
            ao_receber_nodulos(ref, (cruas_ent.get("lung_nodules") or {}).get("lung_nodules"))
        if log and _so_estudo:
            log("estudo 3D: %s so no mapa de rotulos, fora do entregue"
                % ", ".join(_so_estudo))
        _opcoes_entrega = dict(esforco=_esc["esforco"], acabamento=_esc["acabamento"], fast_nivel=_esc["fast_nivel"], base_tc_mm=base_tc_mm, regioes=_anat["regioes"],
                              anatomia_geral_full=_esc["anatomia_geral_full"],
                              tasks_marcadas=sorted(marcadas),
                              protocolos_3d=_esc["protocolos_3d"], tasks_explicitas=_esc["tasks_marcadas"],
                              tasks_desligadas=[t for t, on in _esc["tasks"].items() if not on],
                              arcos_costais_moose=_esc["modalidade"] == "CT" and bool(_esc["tasks"].get("moose_ribs", 1)),
                              reto_jhu=_esc["modalidade"] == "CT" and bool(_esc["tasks"].get("jhu_rectum", 1)),
                              prv_da=prv_da_solicitado(_esc),
                              dispositivo_modelos=dev, python_modelos=python_exe)
        nao_saem = set(radai_pelve.NAO_SAEM.get((_esc.get("pelve_c19") or {}).get("perfil")) or ())
        if _esc.get("mama_drenagens") and "cabeca_pescoco" not in _anat["regioes"]:
            # GUARDA: sem o pescoço confirmado, esta rede só serve de limite às drenagens. O que ela marcou não é estrutura para entregar.
            from radai_output import rotulos_da_task_marcada
            nao_saem |= rotulos_da_task_marcada("headneck_muscles")
        if nao_saem:
            _opcoes_entrega["nao_saem"] = sorted(nao_saem)
        if radai_output.tem_drenagem(_esc.get("pelve_c19"), _esc.get("mama_drenagens")):
            _opcoes_entrega["com_vasos"] = True
        _snc_estudo, _nomes_snc = {}, {}
        if estudo:
            _opcoes_entrega["estudo"] = True
            if _snc_pedido(_esc, _anat["regioes"]) and _encefalo_na_rm(ref, cruas):
                _registrar_tarefas(["SynthSeg"], "running")
                _passo("SynthSeg", rotulo)
                try:
                    _snc_estudo, _nomes_snc, _sem_snc = _snc_do_estudo(stage, s["uid"], log, _cancelou)
                    _classe_snc = "nao_rodou"
                except engine.Cancelado:
                    raise
                except Exception as e:
                    _sem_snc, _classe_snc = _motivo_do_erro(e), _classe_do_erro(e)
                _registrar_tarefas(["SynthSeg"], "failed" if _sem_snc else "completed")
                if _sem_snc:
                    _tasks_falharam.append({"task": "SynthSeg", "classe": _classe_snc, "erro": _sem_snc,
                                            "estruturas": ["SynthSeg"]})
                    if log:
                        log("Aviso: neuroanatomia fora deste estudo. " + _sem_snc)
        elif _snc_pedido(_esc, _anat["regioes"]):
            _registrar_tarefas(["SynthSeg"], "running")
            _opcoes_entrega["snc"] = _segmentar_snc(stage, s["uid"], _esc["oar_fora"], log)
            _registrar_tarefas(["SynthSeg"], "completed")
        elif _neuro and not s.get("so_pos"):
            _passo("NEURO RT", rotulo)
            _feito_neuro = _rodar_neuro(_neuro, s, stage, _esc, dev, log, _cancelou, _registrar_tarefas)
            _tasks_ok.extend(_feito_neuro["prontas"])
            _tasks_falharam.extend(_feito_neuro["falhas"])
            _sem_estrutura.extend({"task": t, "motivo": "Nada foi contornado."} for t in _feito_neuro["vazias"])
            _opcoes_entrega["neuro"] = {"rts": _feito_neuro["rts"], "nomes": _feito_neuro["nomes"],
                                        "mascaras": _feito_neuro["mascaras"], "unioes": unioes_do_neuro(_esc)}

        _niveis_principais = niveis_pedidos_no_study(_esc)
        if _niveis_principais:
            _opcoes_entrega["niveis_pedidos"] = True
        if _pp_da_vez is not None:
            _opcoes_entrega["protocolo"] = _pp_da_vez
        if _esc["vertebras_alvo"]:
            _opcoes_entrega["vertebras_alvo"] = _esc["vertebras_alvo"]
        if _esc.get("mama_drenagens"):
            _opcoes_entrega["mama_drenagens"] = tuple(_esc["mama_drenagens"])
        if _esc["vertebras_so_marcadas"]:
            _opcoes_entrega["vertebras_so_marcadas"] = True
        if _esc["so_achados"]:
            _opcoes_entrega["so_achados"] = True
        comparadores = {}
        if _origem == _md.MODO_PERSO:
            if _mot.get("nv"):
                _registrar_tarefas(["NV-Segment-CT"], "running")
                _passo("NV-Segment-CT (comparacao)", rotulo)
                nv_da_vez = _rodar_nv(s, stage, ref, masks, python_exe,
                                      timeout_task_s, res, log,
                                      rs_name=rs_name)
                if res.get("falha_nv"):
                    _registrar_tarefas(["NV-Segment-CT"], "failed")
                    _tasks_falharam.append({"task": "NV-Segment-CT", "classe": "falhou", "erro": res["falha_nv"]})
                else:
                    _registrar_tarefas(["NV-Segment-CT"], "completed" if nv_da_vez is not None and len(nv_da_vez) else "empty")
                if nv_da_vez is not None and len(nv_da_vez):
                    comparadores["nv"] = nv_da_vez
            if _mot.get("cads"):
                if not _cads_antes:
                    cads_da_vez = _rodar_cads()
                if cads_da_vez:
                    comparadores["cads"] = cads_da_vez
            if _mot.get("mse"):
                modelos_moose = []
                try:
                    import radai_moose_engine as MM
                    modelos_moose = comparadores_moose(_esc)
                    _registrar_tarefas(modelos_moose, "running")
                    _passo("MOOSE (" + ", ".join(modelos_moose) + ")", rotulo)
                    mse_da_vez = MM.contornar(
                        stage, python_exe=python_exe,
                        dispositivo=engine._resolve_device(device),
                        timeout_s=timeout_task_s, log=log, ref=ref, modelos=modelos_moose,
                        cancelado=lambda: bool(_JOB.get("cancelar"))) or {}
                    _registrar_tarefas(modelos_moose, "completed" if mse_da_vez else "empty")
                    if mse_da_vez:
                        comparadores["mse"] = mse_da_vez
                except Exception as e:
                    _registrar_tarefas(modelos_moose or ["MOOSE"], "failed")
                    _tasks_falharam.append({"task": "MOOSE", "classe": _classe_do_erro(e), "erro": _motivo_do_erro(e)})
                    if log:
                        log("MOOSE nao rodou nesta serie (%s) — os outros "
                            "conjuntos nao foram afetados" % str(e)[:120])
        if comparadores:
            _opcoes_entrega["comparadores"] = comparadores
        def progresso_saida(nome, estado):
            if estado == "running" and nome in ("__pos", "__gravar"):
                with _TRAVA:
                    _JOB["etapa"] = "Pós-processamento" if nome == "__pos" else "Gravando estruturas"
                    _JOB["parte"] = ""
            _registrar_tarefas([nome], estado)

        sd.uid_execucao = s["uid"]
        sd.ao_progresso = progresso_saida
        pedido_pelve = _esc.get("pelve_c19")
        _com_patch = _origem == _md.MODO_AUTO and assinatura_lung is None and radai_pelve.disponivel()
        if estudo and _esc["modalidade"] == "CT" and "pelve" in _anat["regioes"] and not _com_patch:
            _tasks_falharam.append({"task": "pelve_c19", "classe": "nao_instalado", "erro": radai_pelve.INDISPONIVEL,
                                    "estruturas": ["Drenagens pélvicas"]})
            if log:
                log("Drenagens pélvicas. " + radai_pelve.INDISPONIVEL)
        if estudo and _com_patch and _pelve_pedida and _esc["modalidade"] == "CT":
            pedido_pelve = dict(perfil=PELVES_DO_ESTUDO[_pelve_pedida], avulsa=False)
        elif _com_patch:
            from radai_topography import rotear_pelve_auto
            auto_pelve = rotear_pelve_auto(_esc, _anat["regioes"], stage, s["uid"], log).get("pelve_auto")
            if auto_pelve:
                pedido_pelve = dict(auto=auto_pelve, avulsa=False)
        pedidos_pelve = radai_pelve.pedidos_pessoais(_pp_da_vez)
        if pedido_pelve:

            pedidos_pelve.append(pedido_pelve)
        memoria_pelve, avisos_pelve = {}, []
        # GUARDA: vai como argumento da entrega, que roda em outro processo e não vê o que se pendura em sd.
        conferir_reto = _opcoes_entrega["conferir_reto"] = {
            "tumor": any(p.get("perfil") == "reto_pelve" for p in pedidos_pelve)}
        for pedido_pelve in pedidos_pelve:
            if assinatura_lung is not None or s.get("so_pos"):
                break
            tarefa = radai_pelve.PERFIS.get(pedido_pelve.get("perfil"), ("","","pelve_c19"))[2]
            _registrar_tarefas([tarefa], "running")
            _passo("Drenagens pélvicas", rotulo)
            motivos_pelve, notas_pelve = [], {}
            destinos_pelve = pedido_pelve.get("destinos") or {}
            faltam = list(destinos_pelve.values()) or radai_pelve.faltas(pedido_pelve, (), _esc["oar_fora"])
            try:
                if pedido_pelve.get("conflito"):
                    raise ValueError(radai_pelve.CONFLITO)
                from radai_pelve_exec import processar as executar_pelve
                adicionais = executar_pelve(ref, cruas, pedido_pelve, python_exe, dev, log,
                                            _cancelou, memoria=memoria_pelve,
                                            motivos=motivos_pelve, notas=notas_pelve, avisos=avisos_pelve)
                if "Reto no útero" in memoria_pelve:
                    conferir_reto["utero"] = engine.MascaraCompacta.de(memoria_pelve["Reto no útero"])
                if memoria_pelve.get("Artérias femorais"):
                    extras_da_vez = dict(extras_da_vez or {}, vasos_seguidos={
                        k: engine.MascaraCompacta.de(m) for k, m in memoria_pelve["Artérias femorais"].items()})
                if not adicionais:
                    raise ValueError(" ".join(motivos_pelve) or "Sem cadeias válidas para esta TC.")
                if destinos_pelve:
                    faltam = [nome for k, nome in destinos_pelve.items() if k not in adicionais]
                    adicionais = {nome: adicionais[k] for k, nome in destinos_pelve.items() if k in adicionais}
                    notas_pelve = {destinos_pelve.get(k, k): t for k, t in notas_pelve.items()}
                else:
                    faltam = radai_pelve.faltas(pedido_pelve, adicionais, _esc["oar_fora"])
                faltam = radai_pelve.com_o_motivo(faltam, notas_pelve)
                if estudo and not pedido_pelve.get("perfil"):
                    # GUARDA: o FULL leva tudo o que a rede da pelve devolve; sem escolha, próstata, loja e útero ficam aqui.
                    adicionais = {n: m for n, m in adicionais.items() if n[:-3] not in _rs_nome.SO_POR_PROTOCOLO}
                incompletas = [n + " (incompleta)" for n in adicionais
                               if notas_pelve.get(n, "").startswith(radai_pelve.INCOMPLETA)]
                if faltam or incompletas:
                    ausentes = ["Revisar estruturas ausentes: " + ", ".join(faltam) + "."] if faltam else []
                    _tasks_falharam.append({"task": tarefa, "classe": "parcial", "estruturas": faltam + incompletas,
                                           "erro": " ".join(ausentes + motivos_pelve)})
                    if log:
                        log("Drenagens pélvicas. " + _tasks_falharam[-1]["erro"])
                extras_da_vez = radai_pelve.juntar(extras_da_vez, adicionais, notas_pelve, da_tela=not destinos_pelve)
                _registrar_tarefas([tarefa], "completed")
            except engine.Cancelado:
                raise
            except Exception as erro_pelve:
                _registrar_tarefas([tarefa], "failed")
                _tasks_falharam.append({"task": tarefa, "classe": _classe_do_erro(erro_pelve),
                                       "erro": _motivo_do_erro(erro_pelve), "estruturas": faltam})
                if log:
                    log("Drenagens pélvicas indisponíveis nesta série. Demais estruturas preservadas. " +
                        type(erro_pelve).__name__)
        _parar_o_estudo()
        progresso_saida("__pos", "running")
        entrega = sd.full_e_oar(cruas_ent, volume_hu=_hu, cads=cads_da_vez,
                                cervicais=(None if _hnl_so_estudo
                                           else (hnl_da_vez or None)),
                                torax=_torax, modo=_modo_da_saida,
                                oar_fora=list(_esc["oar_fora"]) or None,
                                protocolos=("prostata",) if _pelve_pedida == "prostata" else _esc["protocolos"],
                                extras=extras_da_vez,
                                **_opcoes_entrega) or {}
        _fontes = [_fonte_do_estudo(sd, entrega)] if estudo or _da_escolha["gravar"] else []
        _parciais = [entrega.get("parcial")]
        if _snc_estudo:
            try:
                # GUARDA: com snc na mesma chamada, a entrega leva só a neuroanatomia. Por isso ela tem arquivo próprio.
                sd_snc = radai_output.Saida(
                    engine, stage, _destino, "RS_RadAI_SNC_%s.dcm" % s.get("curto", "serie"), tasks=["SynthSeg"],
                    versao="lote " + VERSAO_LOTE, suavizar_mm=suavizar_mm, log=log, grade=_grade, modalidade=_mod_serie)
                sd_snc.uid_execucao = s["uid"]
                _entrega_snc = sd_snc.full_e_oar({}, snc=_snc_estudo, snc_nomes=_nomes_snc, modo=_modo_da_saida, estudo=True)
                _fontes.append(_fonte_do_estudo(sd_snc, _entrega_snc))
                _parciais.append(_entrega_snc.get("parcial"))
            except engine.Cancelado:
                raise
            except Exception as e:
                _tasks_falharam.append({"task": "SynthSeg", "classe": _classe_do_erro(e), "erro": _motivo_do_erro(e),
                                        "estruturas": ["SynthSeg"]})
                if log:
                    log("Aviso: neuroanatomia fora deste estudo. " + _motivo_do_erro(e)[:200])
        if entrega.get("rois_sem_contorno"):
            res["rois_sem_contorno"] = list(entrega["rois_sem_contorno"])
        if entrega.get("drenagens_mama"):
            res["drenagens_mama"] = entrega["drenagens_mama"]
            nao_pedidas = set(radai_axila.chaves()) - radai_axila.pedidas_no_protocolo(_pp_da_vez) if _pp_da_vez else ()
            falta = radai_axila.pendencia(entrega["drenagens_mama"], {*_esc["oar_fora"], *nao_pedidas})
            if falta:
                _tasks_falharam.append(falta)
        if avisos_pelve or getattr(sd, "lados", None):
            res["lados"] = avisos_pelve + list(sd.lados)
        if _corretor is not None and _corretor.feito():
            res["corrigidas"] = _corretor.feito()
        if isinstance(entrega.get("parcial"), dict):
            _parcial_da_entrega.update(entrega["parcial"])
        _passos_do_full = list(entrega.get("etapas") or [])
        _seg_full = entrega.get("segundos")
        _m_ent = getattr(sd, "meta_do_full", None)
        _meta_da_entrega.clear()
        if isinstance(_m_ent, dict):
            _meta_da_entrega.update(_m_ent)
        if isinstance(entrega.get("decimacao"), dict):
            _meta_da_entrega["decimacao"] = dict(entrega["decimacao"])
        try:
            import radai_records as _rg_f
            import radai_motores_full as _rmf_f
            _faltou[:] = _rg_f.faltou_da_serie(
                _tasks_falharam, _meta_da_entrega.get("nao_sairam"),
                estruturas_da_task=engine.estruturas_da_task,
                saidas_da_construcao=engine.saidas_da_construcao,
                motores_falharam=_rmf_f.falhas_dos_extras(extras_da_vez),
                estruturas_do_motor=_rmf_f.estruturas_do_motor,
                recuperadas_por_fonte=entrega.get("recuperadas_por_fonte", ()),
                tarefas_recuperadas=entrega.get("tarefas_recuperadas", ()))
            if _faltou and log:
                log(_rg_f.linha_do_parcial(rotulo, _faltou))
        except Exception as _e_f:
            if log:
                log("nao consegui montar o que faltou nesta serie (%s)"
                    % type(_e_f).__name__)
        del _oar_fora_valeu[:]
        _oar_fora_valeu.extend(entrega.get("oar_fora") or [])
        if "oar_fora_por_regiao" in entrega:
            _fora_por_regiao[0] = dict(entrega.get("oar_fora_por_regiao")
                                       or {})
        nomes = dict((i, n) for i, n in
                     enumerate(entrega.get("estruturas") or []))
        res["estruturas"] = len(nomes)
        rs_entregue = (os.path.basename(str(entrega.get("entregue") or u""))
                       or rs_name)
        res["rs"] = rs_entregue

        if log:
            log(radai_output.relatorio(sd.gravados))
        res["conjuntos"] = list(sd.gravados or [])
        if adicional:
            res["nodulo_no_study"] = "lung_nodules" in getattr(sd, "rois_do_study", ())
        # GUARDA: marcador de pronta so com RTSTRUCT conferido no disco.
        exigir_rtstruct_no_disco(sd, u"%s" % (_parcial_da_entrega.get("motivo")
                                              or u""))
        _subst["entregou"] = not (estudo or preparar)
        _chaves_do_cache.update(engine.finalizar_cache_entrega(jid, cruas, sd))
        _nao_saiu = []
        if estudo or _da_escolha["gravar"]:
            _nao_saiu = ([{"tarefa": f["task"], "motivo": _sem_caminho_nem_uid(f.get("erro") or f.get("classe"))[:300]} for f in _tasks_falharam]
                         + [{"tarefa": f["task"], "motivo": ESTUDO_SEM_MEMORIA} for f in _pul_mem])
            import radai_motores_full as _rmf_e
            _nao_saiu += [{"tarefa": f["motor"], "motivo": _sem_caminho_nem_uid(f.get("motivo") or f.get("classe"))[:300]}
                          for f in _rmf_e.falhas_dos_extras(extras_da_vez)]
            _nao_saiu += [{"tarefa": str(p.get("conjunto") or ""), "motivo": _sem_caminho_nem_uid(p.get("motivo"))[:300]}
                          for p in _parciais if p]
        if estudo:
            for _mapas in (cruas, cruas_ent, masks, _snc_estudo):
                _mapas.clear()
            _parar_o_estudo()
            if not radai_lung.lock_proprio(marcadores["lock_e_meu"](s["pasta"], s["uid"])):
                raise RuntimeError("A reserva da série deixou de pertencer a esta estação.")
            _passo("Gravando o estudo", rotulo)
            _registrar_tarefas(["__estudo"], "running")
            import radai_estudo_formato

            def _log_do_estudo(linha):
                if linha == radai_estudo_formato.MONTANDO_O_3D:
                    _registrar_tarefas(["__estudo"], "completed")
                    _registrar_tarefas(["__estudo_3d"], "running")
                if log:
                    log(linha)

            _feito = _gravar_o_estudo(s, _fontes, _destino, _anat["regioes"], _nao_saiu, lambda: time.time() - t0, _log_do_estudo,
                                      lados=res.get("lados") or (), cancelado=_cancelou,
                                      manter="tudo" if preparar else "editadas")
            _registrar_tarefas(["__estudo", "__estudo_3d"], "completed")
            res["estudo"] = {k: _feito[k] for k in ("conjunto", "estruturas", "cortes", "modalidade", "regioes", "modos", "bytes",
                                                    "sem_contorno", "aneis_ignorados")}
            _faltou.extend({"estrutura": n, "porque": "contorno fora do estudo"} for n in _feito["sem_contorno"])
            _faltou.extend({"estrutura": n + " (incompleta)", "porque": "%d contornos fora do estudo" % q}
                           for n, q in _feito["aneis_ignorados"].items() if n not in _feito["sem_contorno"])
            res["rs"], rs_entregue = "", "estudo " + _feito["conjunto"]
            res["estruturas"] = _feito["estruturas"]
            _subst["entregou"] = True

        try:
            import radai_sets as _rc
            _novos = set()
            for _c in (sd.gravados or []):
                _reg = _rc.POR_COD.get(_c)
                if _reg is not None:
                    _novos.add(os.path.basename(sd._alvo(_reg["infixo"])))
            _sobras = [v for v in _velhos if v not in _novos]
            for _v in _sobras:
                try:
                    os.remove(os.path.join(s["pasta"], _v))
                except Exception as _e:
                    if log:
                        log("nao consegui apagar %s (%s) — ele fica ao lado "
                            "da entrega nova" % (_v, str(_e)[:80]))
            if log and (_velhos or _sobras):
                log("substituindo: %d arquivo(s) RadAI da execucao anterior "
                    "reescritos, %d apagados por nao terem sido produzidos "
                    "agora%s" % (len(_velhos) - len(_sobras), len(_sobras),
                                 (" (%s)" % ", ".join(_sobras[:4]))
                                 if _sobras else ""))
        except Exception as _e:
            if log:
                log("nao consegui limpar a entrega anterior (%s)" % str(_e)[:100])

        res["tx"] = ""

        _campos_done = None
        try:
            import radai_records as _rg_done
            import radai_output as _ro_done
            _pai_done = _ro_done.PAI_DOS_PASSOS
            _campos_done = _rg_done.campos_do_done(
                modalidade=modalidade, tasks_da_serie=tasks,
                plano=_do_job.get("plano"), dispositivo=dev,
                gravados=getattr(sd, "gravados", None),
                travamentos=_travamentos, regioes=_anat.get("regioes"),
                protocolos=(radai_axila.protocolos_pedidos(radai_pelve.protocolos_pedidos(_esc["protocolos"], _esc.get("pelve_c19")),
                                                           _esc.get("mama_drenagens"))
                            + list(_esc["protocolos_3d"])),
                tasks_sem_estrutura=_sem_estrutura, faltou=_faltou,
                tasks_do_cache=_do_cache,
                receita_pos=getattr(engine, "VERSAO_DA_RECEITA_POS", u""),
                cache_das_tasks=_chaves_do_cache,
                cache_dos_motores=_cache_motores.motores_usados(),
                motores_fora_do_ts=_rg_done.motores_que_desenharam(
                    hnl_da_vez, extras_da_vez) + _v9m.assinaturas_usadas(),
                etapas=list(_etapas_ts) + [{
                    "etapa": _pai_done,
                    "segundos": float(_seg_full or 0.0),
                    "maquina": maquina or _maquina_desta_estacao(),
                    "dispositivo": "cpu"}])
        except Exception as _e_cd:
            if log:
                log("o `done` desta serie sai sem os campos do vigia (%s)"
                    % type(_e_cd).__name__)
        if _campos_done is not None:
            if _pul_mem:
                _campos_done["tasks_puladas_por_memoria"] = [
                    dict(f) for f in _pul_mem]
            if _parcial_da_entrega:
                _campos_done["parcial"] = {
                    "conjunto": u"%s" % (_parcial_da_entrega.get("conjunto")
                                         or u""),
                    "motivo": _sem_caminho_nem_uid(u"%s" % (
                        _parcial_da_entrega.get("motivo") or u""))[:240]}
        _campos_done = dict(_campos_done or {}, esforco=_esc["esforco"], base_tc_mm=base_tc_mm,
                            body_ultra=bool(s.get("so_pos_body_ultra") if s.get("so_pos") else _esc["esforco"] == "ultra" and _esc["modalidade"] == "CT"))
        _campos_done["eventos_motores"] = list(res.get("eventos_motores") or [])
        if not adicional:
            if res.get("corrigidas"):
                _campos_done["corrigidas"] = res["corrigidas"]
            _marcar_done(s, marcadores, maquina, rs_entregue,
                         sorted(nomes.values()),
                         len(arquivos), tasks, int(time.time() - t0), log,
                         tasks_ok=_tasks_ok, tasks_falharam=_tasks_falharam,
                         modo=(_origem if _origem in _md.MODOS_DA_SERIE
                               else _md.MODO_AUTO), campos=_campos_done)
        if _tasks_falharam:
            res["tasks_falharam"] = [dict(f) for f in _tasks_falharam]
        if _faltou:
            res["faltou"] = [dict(f) for f in _faltou]
        if _pul_mem:
            res["tasks_puladas_por_memoria"] = [dict(f) for f in _pul_mem]
        if _parcial_da_entrega:
            res["parcial"] = dict(_parcial_da_entrega)
        if _sem_estrutura:
            res["tasks_sem_estrutura"] = [dict(f) for f in _sem_estrutura]
        if _da_escolha["gravar"] or preparar:
            _campos_da_guarda = dict(_campos_done, cortes=len(arquivos), tasks=list(tasks), tasks_ok=list(_tasks_ok),
                                     tasks_falharam=[dict(f) for f in _tasks_falharam])
            _campos_da_guarda.pop("corrigidas", None)
        with _entrega_trava:
            if _entrega["reservada"]:
                _soltar_a_entrega(marcadores, s["pasta"], s["uid"])
                _entrega["reservada"] = False
        try:
            import radai_archive
            if not estudo and not preparar:
                radai_archive.registrar_serie(
                    uid=s["uid"], pasta=s["pasta"], rs=rs_entregue,
                    date=s.get("date", ""),
                    pid=s.get("pid", ""), estruturas=len(nomes),
                    modalidade=_esc["modalidade"], esforco=_esc["esforco"],
                    secs=int(time.time() - t0), maquina=maquina, ver="lote " + VERSAO_LOTE)
        except Exception as e:
            if log:
                log("nao anotei %s no acervo (%s) — o RTSTRUCT esta gravado" % (rotulo, e))
        if log:
            log("OK %s -> %s (%d estruturas)%s"
                % (rotulo, rs_entregue, res["estruturas"],
                   (" | SEM a task: %s" % ", ".join(
                       f.get("task", "?") for f in _tasks_falharam))
                   if _tasks_falharam else ""))
        if not preparar:
            _notificar_a_serie("ok", s, log,
                               gravados=getattr(sd, "gravados", None), aviso=bool(res.get("lados")))
        if _da_escolha["gravar"]:
            _passo("Guardando para a próxima vez", rotulo)
            for _mapas in (cruas, cruas_ent, masks):
                _mapas.clear()
            _guardar_o_feito(s, res, _da_escolha, sd, _fontes, _destino, _anat["regioes"], _nao_saiu, _campos_da_guarda,
                             lambda: time.time() - t0, log, _cancelou)
            if preparar:
                _subst["entregou"] = not res.get("erro")
    except (_arq_serie.TemporarioCurto, _arq_serie.DestinoSemEscrita) as e:
        res["erro"] = str(e)[:250]
        if log:
            log("ADIADA %s: %s" % (rotulo, res["erro"]))
        if not preparar:
            _notificar_a_serie("falhou_lote", s, log)
    except PrimeiraEntregaValeu as e:
        res["pulada"] = "a primeira entrega vale: %s" % str(e)[:200]
        try:
            _feita = bool(marcadores["has_marker"](s["pasta"], s["uid"],
                                                   "done"))
        except Exception:
            _feita = False
        res["pulo"] = "concluida" if _feita else "outra"
        if not _feita:
            res["dono"] = _dono_da_entrega(s, marcadores, str(e), maquina)
        if log:
            log("DESCARTADA %s: %s -- nada foi gravado, e nao conta como "
                "falha" % (rotulo, str(e)[:200]))
    except Exception as e:
        if type(e).__name__ == "PausaDaFila":
            res["pausado"] = True
            if log:
                log(str(e))
        elif type(e).__name__ == "Recusada":
            res["recusa"], res["erro"] = e.motivo, str(e)
            if log:
                log("%s: %s (%s)" % (rotulo, e, e.motivo))
        elif type(e).__name__ == "Cancelado":
            res["cancelado"] = True
            if log:
                log("INTERROMPIDO %s: %s" % (rotulo, str(e)[:160]))
        elif type(e).__name__ == "SemContornoSelecionado" and (preparar or (_escolha_da_serie or {}).get("so_achados") or _neuro):
            # GUARDA: só a busca que foi até o fim pode dizer que nada foi contornado. A que não rodou é falha.
            res["erro"] = (next((f["erro"] for f in _tasks_falharam if f.get("task") in _neuro), "")
                           or busca_que_nao_rodou(_tasks_falharam, _pul_mem, _sem_estrutura))
            res["tasks_falharam"] = [dict(f) for f in _tasks_falharam]
            if not res["erro"]:
                res["pulada"] = res["sem_achado"] = FRASE_SEM_ACHADO
            if log:
                log("%s %s: %s" % ("FALHOU" if res["erro"] else "SEM ACHADO", rotulo, res["erro"] or FRASE_SEM_ACHADO))
            if res["erro"] and not preparar:
                _notificar_a_serie("falhou_lote", s, log)
        else:
            res["erro"] = _motivo_do_erro(e)[:250]
            try:
                import radai_falhas as _fa
                res["classe"] = _fa.classificar_falha(e)
                res["assinatura"] = _fa.assinatura_da_falha(e, res["classe"])
                res["tipo_da_falha"] = _fa.causa_da_falha(e)[0]
                if res["classe"] == _fa.INELEGIVEL:
                    _mot = getattr(e, "motivo", None) or res["erro"]
                    res["nao_contornavel"] = _sem_caminho_nem_uid(
                        getattr(e, "tela", None) or _mot)[:200]
                    res["erro"] = (u"Não contornável: %s"
                                   % _sem_caminho_nem_uid(_mot))[:250]
            except Exception:
                pass
            if log:
                log("FALHOU %s: %s%s" % (rotulo, res["erro"],
                                         (" | %s, assinatura %s"
                                          % (res.get("classe"),
                                             res.get("assinatura")))
                                         if res.get("assinatura") else ""))
            if not preparar:
                _notificar_a_serie("falhou_lote", s, log)
    finally:
        if preparar:
            _anotar_o_passo(s, res, log)
        with _TRAVA:
            if _PARAR_ESTUDO.get(s["uid"]) is _parar:
                del _PARAR_ESTUDO[s["uid"]]
        if jid is not None:
            engine.liberar_cache_entrega(jid)
            if (_subst.get("entregou") or res.get("cancelado") or res.get("pulo") == "concluida"
                    or res.get("classe") == "deterministico"):

                import radai_rotas
                radai_rotas.descartar_apos_entrega(s.get("uid"), log)
        parar_hb.set()
        if _hb is not None:
            try:
                _hb.join(timeout=30.0)
            except Exception:
                pass
        res["segundos"] = round(time.time() - t0, 1)
        if _corretor is not None:
            _corretor.fechar()
        if stage:
            shutil.rmtree(stage, ignore_errors=True)
        _fechar_cronometro()
        _tmp_serie.fechar()
        _devolver_o_done(marcadores, s["pasta"], s["uid"], _subst["lado"],
                         _subst["entregou"], log)
        if _entrega["reservada"]:
            _soltar_a_entrega(marcadores, s["pasta"], s["uid"])
            _entrega["reservada"] = False
        if tenho_lock:
            try:
                marcadores["unclaim"](s["pasta"], s["uid"])
            except Exception:
                pass
        _fechar_log_e_caso_do_lote(res)
        if preparar:
            return res
        try:
            import radai_records
            _linhas = list(_coletor.linhas) if _coletor is not None else []
            _pedido = recorte_no_corpo_da_estacao()
            if _pedido is None:
                _pedido = getattr(engine, "RECORTE_NO_CORPO_PADRAO", None)
            _execucao = {
                "origem": _origem_do_registro(s),
                "modalidade": (str(s.get("modalidade") or "").upper()
                               or None),
                "escolha_da_serie": _escolha_da_serie,
                "dispositivo_pedido": str(device or "auto"),
                "dispositivo": dev,
            }
            _execucao.update(radai_records.execucao_do_motor(
                _do_job, recorte_pedido=_pedido))
            _execucao.update({
                "fallbacks": radai_records.achar_fallbacks(_linhas),
                "tasks_pedidas": list(tasks or []),
                "tasks_rodadas": list(_tasks_ok),
                "eventos_motores": list(res.get("eventos_motores", ())),
                "tasks_falharam": [dict(f) for f in _tasks_falharam],
            })
            import radai_output as _ro_caso
            _etapas_do_caso = _ro_caso.etapas_do_caso(
                list(_etapas_ts), _passos_do_full, segundos=_seg_full) + [
                    {"etapa": "serie inteira",
                     "segundos": res.get("segundos")}]
            _proc = None
            try:
                _proc = processamento_do_caso(
                    _esc, _origem, tasks=(_tasks_ok or tasks or ()),
                    travamentos=_travamentos, recortes=_recortes,
                    meta_entrega=_meta_da_entrega, oar_fora=_oar_fora_valeu,
                    niveis=_niveis, do_job=_do_job, log_motor=_log_motor,
                    dispositivo=dev, oar_fora_por_regiao=_fora_por_regiao[0])
            except Exception as _e_pr:
                if log:
                    log("registro de casos: o processamento nao entrou no "
                        "caso (%s)" % type(_e_pr).__name__)
            radai_records.registrar_serie(
                uid=s.get("uid", ""),
                identificadores=(s.get("pid", ""), s.get("uid", ""),
                                 s.get("nome", ""), s.get("nascimento", "")),
                so_trocar=_pastas_para_trocar(s),
                serie=radai_records.medir_serie(s, dict(res, **_medidas),
                                                origem=_origem_do_registro(s)),
                resultado={"ok": not res.get("erro"),
                           "erro": res.get("erro", ""),
                           "cancelado": bool(res.get("cancelado")),
                           "estruturas": res.get("estruturas"),
                           "v3d": res.get("v3d"),
                           "conjuntos": res.get("conjuntos"),
                           "pulada": res.get("pulada", ""),
                           **radai_records.resultado_do_campo({
                               "faltou": _faltou,
                               "tasks_sem_estrutura": _sem_estrutura,
                               "lados": res.get("lados"),
                               "regioes": _anat.get("regioes"),
                               "tasks_do_cache": _do_cache,
                               "classe": res.get("classe"),
                               "assinatura": res.get("assinatura"),
                               "tipo_da_falha": res.get("tipo_da_falha")})},
                etapas=_etapas_do_caso,
                execucao=_execucao,
                processamento=_proc,
                coletor=_coletor,
                tasks=tuple(_tasks_ok or tasks or ()),
                segundos_totais=res.get("segundos"),
                log=(_coletor._log if _coletor else None))
        except Exception as e:
            if log:
                try:
                    log("registro de casos: nao consegui montar o caso desta "
                        "serie (%s) - o contorno nao foi afetado"
                        % type(e).__name__)
                except Exception:
                    pass
    return res


FRASE_SEM_RTSTRUCT_NO_DISCO = (
    u"nenhum RTSTRUCT RadAI desta serie esta gravado no disco%s: a serie NAO "
    u"e marcada pronta nem parcial, e conta como falha")


def rtstruct_no_disco(sd):
    import pydicom
    import radai_sets as _rs_cf
    conferidos, faltam = [], []
    for cod in list(getattr(sd, "gravados", None) or ()):
        reg = _rs_cf.POR_COD.get(cod)
        if not reg:
            continue
        try:
            alvo = sd._alvo(reg["infixo"])
        except Exception:
            continue
        nome = os.path.basename(str(alvo))
        if not (nome.startswith(u"RS_RadAI_") and nome.lower().endswith(".dcm")):
            continue
        try:
            esperado = getattr(sd, "tamanhos_publicados", {}).get(os.path.abspath(alvo))
            if esperado is not None:
                _rs_cf.conferir_tamanho(alvo, esperado)
            if os.path.getsize(alvo) > 132:
                tags = ["SOPClassUID"] if esperado is not None else [
                    "SOPClassUID", "StructureSetROISequence", "ROIContourSequence"]
                ds = pydicom.dcmread(alvo, specific_tags=tags, stop_before_pixels=True)
                if str(getattr(ds, "SOPClassUID", "")) == str(pydicom.uid.RTStructureSetStorage):
                    if esperado is not None or any(
                            int(getattr(c, "NumberOfContourPoints", 0)) >= 3
                            for r in getattr(ds, "ROIContourSequence", ())
                            for c in getattr(r, "ContourSequence", ())):
                        conferidos.append(cod)
                        continue
        except (OSError, ValueError, EOFError, AttributeError, pydicom.errors.InvalidDicomError):
            pass
        faltam.append(cod)
    return conferidos, faltam


def exigir_rtstruct_no_disco(sd, motivo_do_parcial=u""):
    conferidos, faltam = rtstruct_no_disco(sd)
    if conferidos and not faltam:
        return conferidos
    partes = []
    if faltam:
        partes.append(u"%d conjunto(s) anunciado(s) sem arquivo: %s"
                      % (len(faltam), u", ".join(faltam[:6])))
    if motivo_do_parcial:
        partes.append(u"a entrega disse: %s" % motivo_do_parcial[:160])
    raise RuntimeError(FRASE_SEM_RTSTRUCT_NO_DISCO
                       % ((u" (%s)" % u"; ".join(partes)) if partes else u""))


def _metadados_da_serie(serie, arquivos):
    """Recover missing receipt fields when a queued job was restored by UID."""
    if not arquivos or (serie.get("pid") and serie.get("date")):
        return serie
    import pydicom
    result = dict(serie)
    for path in arquivos:
        try:
            head = pydicom.dcmread(path, stop_before_pixels=True,
                                   specific_tags=["SeriesInstanceUID", "PatientID", "StudyDate", "SeriesDate"])
        except (OSError, ValueError, EOFError, pydicom.errors.InvalidDicomError):
            continue
        if str(head.get("SeriesInstanceUID", "")) != str(serie.get("uid", "")):
            continue
        for field, value in (("pid", head.get("PatientID")), ("date", head.get("StudyDate") or head.get("SeriesDate"))):
            if not result.get(field) and value:
                result[field] = str(value)
        break
    return result


def _marcar_done(s, marcadores, maquina, rs_name, estruturas, cortes, tasks,
                 secs, log, tasks_ok=None, tasks_falharam=None, modo=None,
                 campos=None):
    import json
    try:
        done = {"uid": s["uid"], "date": s.get("date", ""), "pid": s.get("pid", ""),
                "machine": maquina, "origem": "rodar agora",
                "finished": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "secs": secs, "rs": rs_name, "tasks": list(tasks or []),
                "tasks_ok": list(tasks if tasks_ok is None else tasks_ok),
                "cortes": cortes,
                "structures": estruturas, "ver": "lote " + VERSAO_LOTE,
                "dry_run": False}
        if campos:
            done.update(dict(campos))
        if modo:
            done["modo"] = str(modo)
        if s.get("so_pos"):
            done["origem"] = "refeito_pos"
        import radai_records as _reg_done
        done["tasks_falharam"] = []
        for f in (tasks_falharam or []):
            done["tasks_falharam"].append({
                "task": str((f or {}).get("task") or u""),
                "erro": _reg_done.sem_caminhos(
                    str((f or {}).get("erro") or u""))[:300],
                "classe": str((f or {}).get("classe") or u"")})
        marcadores["m_path"](s["pasta"], s["uid"], "done", criar=True).write_text(
            json.dumps(done, ensure_ascii=False), encoding="utf-8")
        _tirar = marcadores.get("tirar_sem_rtstruct")
        if _tirar is not None:
            _tirar(s["pasta"], s["uid"])
    except Exception as e:
        if log:
            log("nao consegui marcar %s como concluida (%s): o vigia pode "
                "refazer esta serie de madrugada" % (s.get("curto", ""), e))


def _arquivos_para_copia(s, pasta_real):
    arquivos = [os.path.join(pasta_real, f)
                for f in itens_da_precarga(sorted(os.listdir(pasta_real)))
                if os.path.isfile(os.path.join(pasta_real, f))]
    if not s.get("modalidade"):
        _mod_lida = _modalidade_lida_dos_cortes(arquivos, s["uid"])
        if _mod_lida:
            s = dict(s)
            s["modalidade"] = _mod_lida
    arquivos = _so_da_serie(arquivos, s["uid"], s.get("modalidade"))
    if len(arquivos) < 5:
        fundo = []
        for raiz, _d, fs in itens_da_precarga(os.walk(pasta_real)):
            fundo += [os.path.join(raiz, f) for f in sorted(fs)]
        if len(fundo) > len(arquivos):
            arquivos = _so_da_serie(fundo, s["uid"], s.get("modalidade"))
    if len(arquivos) < 5:
        raise RuntimeError(
            "achei so %d corte(s) da serie em %s"
            % (len(arquivos), pasta_real))
    return s, arquivos


def _modalidade_lida_dos_cortes(arquivos, uid, teto=400):
    try:
        import pydicom
    except Exception:
        return ""
    for fp in itens_da_precarga(list(arquivos or ())[:teto]):
        try:
            ds = pydicom.dcmread(fp, stop_before_pixels=True, force=True,
                                 specific_tags=["SeriesInstanceUID", "Modality"])
        except Exception:
            continue
        if str(getattr(ds, "SeriesInstanceUID", "")) == uid:
            m = str(getattr(ds, "Modality", "") or "").upper()
            if m:
                return m
    return ""


def _so_da_serie(arquivos, uid, modalidade="CT"):
    import pydicom
    alvo = str(modalidade or "CT").upper()
    fora = []
    for fp in itens_da_precarga(arquivos):
        try:
            ds = pydicom.dcmread(fp, stop_before_pixels=True, force=True,
                                 specific_tags=["SeriesInstanceUID", "Modality"])
            if (str(getattr(ds, "Modality", "")).upper() == alvo
                    and str(getattr(ds, "SeriesInstanceUID", "")) == uid):
                fora.append(fp)
        except Exception:
            pass
    return fora


def _rodar_nv(s, stage, ref, masks, python_exe, timeout_s, res, log,
                 rs_name=""):
    try:
        import radai_compare
        import radai_geom
        forma = tuple(int(v) for v in reversed(ref.GetSize()))
        grade = radai_geom.Grade.de_sitk(ref)
        nv, r = radai_compare.rodar_para_entrega(
            pasta_limpa=stage, forma=forma, grade=grade, uid=s["uid"],
            masks_nossas=masks, pasta_serie=s["pasta"], rs_nome=rs_name,
            python_exe=python_exe, log=log, timeout_s=timeout_s)
        if r.get("erro"):
            res["falha_nv"] = _sem_caminho_nem_uid(str(r["erro"]))[:180]
            if log:
                log("VISTA-3D nao rodou (%s) — segue so com o nosso" % r["erro"])
            return None
        res["v3d"] = r.get("classes", 0)
        return nv if len(nv) else None
    except Exception as e:
        res["falha_nv"] = _motivo_do_erro(e)
        if log:
            log("VISTA-3D falhou (%s) — segue so com o nosso" % str(e)[:150])
        return None


def conferir_pasta_sem_gravar(caminho):
    r = {"vazio": False, "existe": False, "leitura": False, "erro": u"",
         "codigo": u""}
    c = (u"%s" % (caminho or u"")).strip().strip('"')
    if not c:
        r["vazio"] = True
        return r
    try:
        if not os.path.isdir(c):
            r["erro"] = u"A pasta não existe ou não está acessível desta máquina."
            r["codigo"] = u"nao_existe"
            return r
        r["existe"] = True
        with os.scandir(c) as it:
            next(iter(it), None)
        r["leitura"] = True
    except Exception as e:
        r["erro"] = u"Não consegui ler a pasta (%s)." % type(e).__name__
        r["codigo"] = u"sem_leitura"
    return r


def _abrir_ct(pasta, uid):
    import SimpleITK as sitk
    import numpy as np
    import engine
    todos = [os.path.join(pasta, f) for f in sorted(os.listdir(pasta))
             if os.path.isfile(os.path.join(pasta, f))]
    arquivos = _so_da_serie(todos, uid,
                            _modalidade_lida_dos_cortes(todos, uid) or "CT")
    if len(arquivos) < 3:
        raise ValueError("nao achei cortes da serie em %s" % pasta)
    stage = tempfile.mkdtemp(prefix="radai_prev_")
    try:
        engine.copy_sorted(arquivos, stage)
        img = engine.load_sitk(stage)
        a = sitk.GetArrayFromImage(img)
        if a.dtype != np.int16 and a.size and (a.max() > 32767
                                               or a.min() < -32768):
            a = np.clip(a, -32768, 32767)
        return a.astype(np.int16, copy=False), img
    finally:
        shutil.rmtree(stage, ignore_errors=True)


PAGINA = u"""<!doctype html><html><head><meta charset="utf-8">
<title>AutoContorno - Rodar Agora · Local Suite</title><style>
:root{--bg-0:var(--bg-0,#060d1a);--bg-1:var(--bg-1,#0a1120);--panel:var(--panel,#0c1322);--panel-2:var(--panel-2,#0f1729);--line:var(--line,#1e293b);
--line-strong:var(--line-strong,#2a3a55);--text:var(--text,#e6edf7);--text-muted:var(--text-muted,#a3b1c6);--text-dim:var(--text-dim,#72829b);
--accent:var(--accent,#4DA3FF);--accent-soft:rgba(77,163,255,.10);--accent-line:rgba(77,163,255,.35);
--success:#5BC57F;--warn:#E1B23B;--error:var(--perigo,#E96A5C);--r-md:10px;--r-xl:18px;
--font-display:'Inter',system-ui,'Segoe UI',Arial,sans-serif;
--font-mono:'JetBrains Mono',ui-monospace,Consolas,monospace}
*{box-sizing:border-box}
.p4-perfil{display:grid;gap:.4rem;margin:.4rem 0 .8rem}
.p4-perfil>label{font-weight:600}
.pronta-l{display:flex;flex-wrap:wrap;align-items:center;gap:3px 8px;margin-top:4px;color:var(--text-dim,#72829b);font-size:12px;line-height:1.35}
.pronta-l .do-zero{padding:1px 6px;font-size:11px}.pronta-l .do-zero[aria-pressed=true]{border-color:var(--warn,#E1B23B);color:var(--warn,#E1B23B)}
.pronta-l.ignora>span{text-decoration:line-through;opacity:.7}
.pronta-l .so-codigo{padding:1px 6px;font-size:11px}.pronta-l .so-codigo[aria-pressed=true]{border-color:var(--warn,#E1B23B);color:var(--warn,#E1B23B)}
.pronta-l .editadas.ignora{text-decoration:line-through;opacity:.7}
.sit-parcial{display:inline-block;margin-left:4px;padding:0 5px;border:1px solid var(--warn);
 border-radius:4px;color:var(--warn);font-size:10.5px;line-height:1.5;cursor:help}
html,body{background:var(--bg-0);color:var(--text);font-family:var(--font-display);margin:0}
.wrap{--lote-recuo:clamp(12px,2vw,28px);width:100%;min-width:0;margin:0 auto;padding-bottom:30px}
.wrap #cx2,.wrap>.rc-cards,.wrap>.ui-fn{margin-inline:var(--lote-recuo)}
 .col-pipe{max-height:none;overflow:visible}
}
.rt-topbar{display:flex;align-items:center;justify-content:space-between;padding:16px 28px;
border-bottom:1px solid var(--line);background:var(--bg-1)}
.rt-logo{font-size:15px;font-weight:700}.rt-logo .ai{color:var(--accent)}
a.rt-gear{text-decoration:none;color:var(--text-muted);background:var(--panel);
border:1px solid var(--line);border-radius:var(--r-md);padding:7px 12px;font-size:12px}
a.rt-gear:hover{color:var(--text);border-color:var(--accent-line)}
h1{font-size:26px;margin:24px 28px 4px;font-weight:800;letter-spacing:-0.02em}
.sub{color:var(--text-muted);font-size:13px;margin:0 28px 14px;line-height:1.55}
.sub b{color:var(--text)}
.cx{background:var(--panel);border:1px solid var(--line);border-radius:var(--r-xl);
padding:20px;margin:0 28px 14px}
.cx h2{font-size:12px;margin:0 0 10px;color:var(--accent);text-transform:uppercase;
letter-spacing:.5px;font-family:var(--font-mono)}

.tab-rola{-webkit-overflow-scrolling:touch}

.lt-num{display:inline-block;font-variant-numeric:tabular-nums}
.lt-num.nova{animation:lt-num-entra .18s ease-out}
@keyframes lt-num-entra{from{opacity:0;transform:translateY(4px) scale(.92)}to{opacity:1;transform:none}}
@media(prefers-reduced-motion:reduce){.lt-num.nova{animation:none}}
.rc-cards{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;
 margin:0 28px 16px}
@media (max-width:900px){.rc-cards{grid-template-columns:1fr}}
.rc-card{display:flex;align-items:flex-start;gap:12px;padding:14px 16px;
 background:var(--panel);border:1px solid var(--line);border-radius:var(--r-xl)}
.rc-card{text-decoration:none;color:inherit}
.rc-card.acao{cursor:pointer;transition:border-color .16s ease,
 background .16s ease,transform .16s ease}
.rc-card.acao:hover{border-color:var(--accent-line);background:var(--panel-2);
 transform:translateY(-1px)}
.rc-card.acao:active{transform:none}
.rc-card.acao:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.rc-card-ic{flex:0 0 auto;width:30px;height:30px;display:grid;place-items:center;
 border-radius:50%;background:var(--accent-soft);color:var(--accent);font-size:15px}
.rc-card-tx{min-width:0}
.rc-card-tx b{display:block;font-size:13px;margin:0 0 3px}
.rc-card-tx .tec2{display:block;font-size:11.5px;line-height:1.45;
 color:var(--text-dim)}

.lt-filtro{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:10px 0 0}
#lt_ler[hidden],#lt_form[hidden]{display:none}
.lt-ler-bts{display:flex;justify-content:center;gap:8px;margin:12px 0 0}
.lt-dica{margin:10px 0 0;text-align:center;font-size:12px;color:var(--text-dim)}
#lt_ler.feito .lt-dica,#lt_ler.feito .lt-ler-bts{visibility:hidden}
.lt-ler-bts button{margin:0}
.lt-fora{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:8px 0 0;
 font-size:12.5px;color:var(--text-muted)}
.lt-fora:empty{display:none}
.lt-fora button{margin:0}
.lt-antigas{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:0 0 10px;font-size:12.5px;color:var(--text-muted)}
.lt-antigas[hidden]{display:none}
.lt-antigas button{margin:0}

.cart-cx{display:flex;align-items:center;gap:10px;margin:14px 0 0;
 padding:10px 12px;border-radius:var(--r-md);font-size:12.5px;
 background:var(--accent-soft);border:1px solid var(--accent-line);
 color:var(--text-muted);flex-wrap:wrap}
.cart-cx b{color:var(--text)}
.cart-ic{color:var(--accent);flex:0 0 auto;display:grid;place-items:center;
 width:30px;height:30px;border-radius:var(--r-md);background:var(--accent-fraco)}
.cart-cx #cartxt{flex:1 1 220px;min-width:0}
.cart-acoes{display:flex;align-items:center;gap:6px;margin-left:auto;
 flex:0 1 auto;flex-wrap:wrap;justify-content:flex-end}
.cart-acoes button{margin:0}
#cartmsg{flex:1 0 100%;min-height:0}
#cartmsg:empty{display:none}
@media (max-width:640px){.cart-acoes{flex:1 1 100%;justify-content:stretch}
 .cart-acoes button{flex:1 1 auto}}
.cart-lista{margin:8px 0 0;max-height:210px;overflow-y:auto;
 border:1px solid var(--line);border-radius:var(--r-md);background:var(--panel-2)}
.cart-l{display:flex;align-items:center;gap:10px;padding:6px 10px;
 border-bottom:1px solid var(--line);font-size:12px}
.cart-l:last-child{border-bottom:0}
.cart-l b{flex:0 0 auto;color:var(--text)}
.cart-l .tec2{flex:1 1 0;min-width:0;overflow:hidden;text-overflow:ellipsis;
 white-space:nowrap}
.cart-l button{flex:0 0 auto}
label{display:block;font-size:11px;color:var(--text-dim);margin:10px 0 4px;
font-family:var(--font-mono);text-transform:uppercase;letter-spacing:.3px}
input,select{width:100%;box-sizing:border-box;background:var(--panel-2);color:var(--text);
border:1px solid var(--line);border-radius:var(--r-md);padding:9px 10px;font-size:13px;
font-family:var(--font-mono)}
input:focus,select:focus{outline:0;border-color:var(--accent)}
button{background:var(--panel-2);color:var(--text);border:1px solid var(--line-strong);
border-radius:var(--r-md);padding:10px 15px;font-size:13px;font-weight:600;cursor:pointer;
margin-right:6px;margin-top:10px}
button.pri{background:var(--ok);border-color:var(--ok);color:var(--ok-txt)}
button.pri:hover:not(:disabled){filter:brightness(1.08)}
button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
button.perigo{background:transparent;border-color:rgba(233,106,92,.5);color:var(--error)}
button:disabled{background:transparent;border-style:dashed;color:var(--text-dim);cursor:default}
button.mini{padding:5px 10px;font-size:12px;margin:0}
table{width:100%;border-collapse:collapse;font-size:12px;margin-top:8px}
td.mod{white-space:nowrap;font-family:var(--font-mono);letter-spacing:.5px}
td.modo{white-space:nowrap;text-align:right;padding-right:10px !important}
.md-cx{position:relative;display:inline-flex;align-items:center;gap:7px;
 vertical-align:middle}
.md-cx button{margin:0}
.md-cx select{width:auto}
.md-cx .ui-seg>button{padding:5px 10px;font-size:11px;letter-spacing:.04em;
 font-weight:600}
.md-cx.md-off .ui-seg{filter:grayscale(1);opacity:.45}
.md-cx.md-off .ui-seg>button{cursor:not-allowed}
.md-aj{position:relative;flex:0 0 auto;width:20px;height:20px;padding:0;
 border-radius:50%;border:1px solid var(--line-strong);background:transparent;
 color:var(--text-dim);font:600 11px/1 var(--font-display);cursor:pointer;
 display:inline-grid;place-items:center;
 transition:color .16s ease,border-color .16s ease,background .16s ease}
.md-aj::after{content:'';position:absolute;inset:-4px}
.md-aj:hover,.md-aj:focus-visible,.md-aj[aria-expanded="true"]{
 color:var(--accent);border-color:var(--accent);background:var(--accent-soft);
 outline:0}
#md_balao{position:fixed;z-index:60;width:min(390px,calc(100vw - 32px));
 max-height:min(70vh,520px);overflow:auto;padding:13px 15px;
 border-radius:var(--r-md);border:1px solid var(--line-strong);
 background:var(--panel);color:var(--text-muted);font-size:12.5px;
 line-height:1.55;box-shadow:var(--sombra,0 18px 48px rgba(0,0,0,.5));
 white-space:normal;text-align:left}
#md_balao[hidden]{display:none}
#md_balao:focus{outline:0}
#md_balao .mb-tit{margin:0 0 9px;font:700 13px/1.3 var(--font-display);
 color:var(--text)}
#md_balao dl{margin:0}
#md_balao dt{font:700 10.5px/1.3 var(--font-mono);letter-spacing:.6px;
 color:var(--accent);margin:0 0 2px}
#md_balao dd{margin:0 0 10px}
#md_balao .mb-rodape{margin:2px 0 0;padding-top:9px;
 border-top:1px solid var(--line);color:var(--text-dim);font-size:11.5px}

tr.perso>td{background:var(--bg-1);padding:14px 16px 16px !important;
 white-space:normal;border-bottom:1px solid var(--line-strong)}
.p4{position:sticky;left:0;box-sizing:border-box;width:var(--p4-larg,100%);
 display:grid;gap:12px;
 grid-template-columns:minmax(0,.9fr) minmax(0,1.45fr) minmax(0,1fr) minmax(0,1.35fr)}
.p4 button{margin:0}
.p4 .p4-comp[hidden]{display:none}
.p4 .p4-tasks h4{flex-wrap:wrap}
.p4 button.p4-comparar{padding:5px 9px;border-radius:7px;border:1px solid var(--line-strong);
 color:var(--accent,#56dcce);font:600 12px var(--font-sans,sans-serif);background:var(--bg-1);cursor:pointer}
.p4 button.p4-comparar[aria-expanded=true],.p4 button.p4-comparar:hover{border-color:currentColor}
.p4 .p4-comparar:before{content:"+";margin-right:5px}
.p4 .p4-comparar[aria-expanded=true]:before{content:"−"}
.p4 .p4-comparar b:not(:empty){margin-left:5px;color:var(--text);font-variant-numeric:tabular-nums}
@media (min-width:1100px){.p4:not(.p4-expandida){grid-template-columns:minmax(0,1fr) minmax(0,1.32fr) minmax(0,1.28fr)}}
.p4-col{min-width:0;display:flex;flex-direction:column;
 background:var(--panel);border:1px solid var(--line);
 border-radius:var(--r-md);padding:12px 14px 13px}
.p4-col h4{display:flex;align-items:center;gap:8px;margin:0 0 9px;
 font:600 10.5px/1.3 var(--font-mono);letter-spacing:.6px;
 text-transform:uppercase;color:var(--accent)}
.p4-col h4 .p4-n{margin-left:auto;color:var(--text-dim);letter-spacing:0;
 font-weight:500;text-transform:none}
.p4-rola{min-width:0;overflow:visible}
.p4-ln{display:flex;align-items:center;flex-wrap:wrap;gap:4px 8px;
 min-height:30px;padding:3px 0}
.p4-comp-tarefas{margin:0 0 5px 12px;border-left:1px solid var(--line);padding-left:10px}
.p4-comp-tarefas summary{cursor:pointer;color:var(--text-dim);font-size:12px;padding:4px 0}
.p4-comp-tarefas code{flex-basis:100%;padding-left:43px;font-size:10px;color:var(--text-dim);overflow-wrap:anywhere}
.p4-grupo{margin:12px 0 3px;font:600 9.5px/1.3 var(--font-mono);
 letter-spacing:.5px;text-transform:uppercase;color:var(--text-dim)}
.p4-rola>.p4-grupo:first-child,.p4-anat>.p4-grupo:first-child{margin-top:0}
.p4-anat[hidden],.p4-ln-full[hidden],.p4-tasks .p4-comparar[hidden]{display:none}
/* Com a chave dos achados, a lista curta desce para o lado dela, no fim da primeira coluna. */
.p4.so-achados>.p4-col:not(:first-child){align-self:end}
.p4-tasks{scroll-margin:200px 0 12px}.p4-ac{scroll-margin-bottom:6px}
.p4-grupo.achado{color:var(--warn)}
.p4-nota{margin:10px 0 0;padding-top:9px;border-top:1px dashed var(--line);
 font-size:11px;line-height:1.5;color:var(--text-dim)}
.p4-vazio{margin:0;font-size:11.5px;color:var(--text-dim)}
.p4-fonte{font:italic 10.5px/1.3 var(--font-display);color:var(--text-dim)}
.p4-trava{order:3;flex:1 0 100%;padding-left:43px;margin-top:-4px;
 font-size:10.5px;line-height:1.3;color:var(--text-dim)}
.p4 label.sw{display:flex;align-items:center;gap:9px;flex:1 1 0;min-width:0;
 margin:0;cursor:pointer;font:500 12.5px/1.35 var(--font-display);
 color:var(--text);text-transform:none;letter-spacing:0}
.p4 label.sw input{position:absolute;opacity:0;width:1px;height:1px;
 margin:0;padding:0;border:0}
.p4 label.sw .tr{flex:none;position:relative;width:34px;height:19px;
 border-radius:10px;background:var(--panel-2);
 border:1px solid var(--line-strong);transition:background .16s,border-color .16s}
.p4 label.sw .tr::after{content:"";position:absolute;top:1px;left:1px;
 width:15px;height:15px;border-radius:50%;background:var(--text-muted);
 transition:transform .2s cubic-bezier(.22,1,.36,1),background .16s}
.p4 label.sw input:checked + .tr{background:var(--ok);border-color:var(--ok)}
.p4 label.sw input:checked + .tr::after{transform:translateX(15px);
 background:var(--ok-txt,#fff)}
.p4 label.sw input:focus-visible + .tr{outline:2px solid var(--accent);
 outline-offset:2px}
.p4 label.sw input:disabled + .tr{opacity:.5}
.p4 label.sw.travada{cursor:default;color:var(--text-dim)}
.p4 .sw-rot{min-width:0;overflow:hidden;white-space:normal;
 display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.p4 .p4-comp .sw-rot{display:block;overflow:visible;overflow-wrap:anywhere}
.oar-tags{display:flex;flex-wrap:wrap;gap:9px 8px;padding:6px 6px 2px 0}
.oar-tag{position:relative;display:inline-flex;align-items:center;
 padding:3px 10px;border-radius:999px;font:500 11px/1.4 var(--font-mono);
 color:var(--success);background:var(--fundo-ok);border:1px solid var(--borda-ok)}
.oar-tag.fora{color:var(--text-dim);background:transparent;
 border-style:dashed;border-color:var(--line-strong)}
.oar-tag.fora .oar-nome{text-decoration:line-through}
.oar-cond{margin-left:6px;font:italic 400 10px/1.3 var(--font-display);
 color:var(--text-dim)}
.oar-var.sem{font-style:normal;font-weight:600;color:var(--text-muted)}
.oar-x,.oar-volta{position:absolute;top:-7px;right:-7px;width:16px;
 height:16px;padding:0;border-radius:50%;display:grid;place-items:center;
 font:700 10px/1 var(--font-display);cursor:pointer;
 background:var(--panel);color:var(--text-dim);border:1px solid var(--line-strong);
 transition:background .14s,color .14s,border-color .14s}
.oar-x::after,.oar-volta::after{content:'';position:absolute;inset:-5px}
.oar-x:hover,.oar-x:focus-visible{background:var(--perigo);border-color:var(--perigo);
 color:var(--ok-txt,#fff);outline:0}
.oar-volta:hover,.oar-volta:focus-visible{background:var(--ok);border-color:var(--ok);
 color:var(--ok-txt,#fff);outline:0}
.p4-ent-corpo{transition:opacity .16s ease}
.p4-ent-corpo.carregando{opacity:.55}
.ent-arqs{list-style:none;margin:0 0 10px;padding:0;display:flex;
 flex-direction:column;gap:5px}
.ent-arq{display:flex;flex-direction:column;gap:1px;padding:6px 9px;
 border-radius:var(--r-sm,5px);border:1px solid var(--line);
 background:var(--panel-2)}
.ent-arq.entregue{border-color:var(--ok);background:var(--fundo-ok)}
.ent-rot{font-size:12px;font-weight:600;color:var(--text)}
.ent-nome{font:400 10.5px/1.35 var(--font-mono);color:var(--text-dim);
 overflow-wrap:anywhere}
.ent-sub{margin:8px 0 2px;font-size:11px;color:var(--text-muted)}
.ent-sub b{color:var(--text);font-variant-numeric:tabular-nums}
.ent-nota{margin:10px 0 0;font-size:11px;line-height:1.45;color:var(--text-dim)}
.ent-erro{margin:0;font-size:12px;color:var(--error)}
.p4-rola.ent-rola{max-height:none}
.p4-ent{height:0;min-height:max(100%,320px)}
.p4-ent .p4-ent-corpo{flex:1 1 auto;min-height:0;overflow-y:auto;overscroll-behavior:contain;
 padding-right:6px;scrollbar-gutter:stable}
.p4-ent .ent-arqs{position:sticky;top:0;z-index:1;margin:0;padding-bottom:8px;background:var(--panel)}
.ent-n{font-weight:500;font-size:10.5px;color:var(--text-dim)}
.ent-sub-arq{margin-top:14px;padding-top:9px;border-top:1px dashed var(--line)}
.p4-grav{margin-bottom:6px}
.p4-ent .effort-miniform{box-sizing:border-box;width:100%}.p4-ent .oar-tag{max-width:100%;box-sizing:border-box}.p4-ent .oar-nome{overflow-wrap:anywhere}.p4 .p4-achado label.sw input:checked + .tr{background:#c76a26;border-color:#c76a26}.p4 .p4-grupo.achado{color:var(--warn)}
.sr{position:absolute;width:1px;height:1px;margin:-1px;padding:0;
 overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}
@media (prefers-reduced-motion:reduce){
 .p4 label.sw .tr,.p4 label.sw .tr::after{transition:none}
}
@media (max-width:1180px){
 .p4{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
}
@media (max-width:640px){
 .p4{grid-template-columns:minmax(0,1fr)}
 tr.perso>td{padding:10px 8px 12px !important}
}
td,th{padding:6px 7px;border-bottom:1px solid var(--line);text-align:left}
th{color:var(--text-dim);font-size:10px;text-transform:uppercase;letter-spacing:.4px;
font-family:var(--font-mono)}
.linha{display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap}
.linha>div{flex:1;min-width:220px}
#msg{font-size:12.5px;min-height:16px;margin:8px var(--lote-recuo,0) 0}
#msg:not(:empty){margin-bottom:12px}
#lt_achou{margin:0 0 10px}
#lt_achou:empty{display:none}
#lt_achou .lt-conta{font-size:12.5px;color:var(--success,#5BC57F)}
.aviso{background:var(--panel-2);border:1px solid var(--accent-line);
border-radius:var(--r-md);padding:11px 13px;font-size:12px;color:var(--text-muted);
line-height:1.55;margin-top:10px}
.aviso b{color:var(--text)}
.aviso.clin{border-left-color:var(--warn,#E1B23B);margin-top:0;
 margin-bottom:12px}
.aviso.clin code{font-size:11.5px;color:var(--text-dim,#72829b)}
.mpr{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;
margin-top:10px}
.mpr img{width:100%;image-rendering:pixelated;background:#000;border-radius:var(--r-md);
border:1px solid var(--line);display:block}
.mpr .rot{font-size:10px;font-weight:700;letter-spacing:.5px;color:var(--accent);
margin-bottom:4px;font-family:var(--font-mono)}
.mpr input[type=range]{width:100%;margin-top:6px}
.mpr .cnt{margin:2px 0 0}
.pin{display:inline-block;width:9px;height:9px;border-radius:2px;flex:0 0 auto}

.tec2{font-size:10.5px;font-family:var(--font-mono,monospace);color:var(--text-dim)}
td.acoes{text-align:right}
td.acoes .acoes-bts{display:inline-flex;flex-wrap:wrap;justify-content:flex-end;
 gap:5px;vertical-align:middle}
td.acoes .mini{margin:0;white-space:nowrap}
td.desc{width:240px;min-width:160px}
td.desc .desc-cx{width:0;min-width:100%}
td.desc .desc-t{display:-webkit-box;-webkit-box-orient:vertical;
 -webkit-line-clamp:2;line-clamp:2;overflow:hidden;overflow-wrap:anywhere}
td.desc .desc-l{display:block;white-space:nowrap;overflow:hidden;
 text-overflow:ellipsis;margin:0}
.mini.dentro{border-color:var(--borda-ok,#24422f);background:var(--fundo-ok,#0d1a12);color:var(--success,#5BC57F)}
tr.linhaon td{background:rgba(91,197,127,.05);--text-dim:var(--text-muted)}
.fora-nota{margin-top:8px;padding:8px 12px;border-radius:var(--r-md,6px);
 border:1px solid var(--line,#1e293b);background:var(--panel-2,#0f1729);
 color:var(--text-muted,#a3b1c6);font-size:12.5px;line-height:1.5}
.prev-cx{padding:10px 12px !important;background:var(--bg-0,#060d1a)}
.prev-cx .ue-caixa{max-width:min(640px,calc(100vw - 64px))}
.selo-achado{font-family:var(--font-mono,monospace);font-size:9.5px;
 letter-spacing:.6px;padding:2px 6px;border-radius:4px;
 border:1px solid rgba(225,178,59,.45);color:var(--warn,#E1B23B);
 background:rgba(225,178,59,.08);flex:0 0 auto}
@TASKHELPCSS@
@VISORCSS@

.wrap > .ui-fn{margin:28px var(--lote-recuo) 22px}
.cam-rot{margin:2px 0 6px}
.cam-linha{align-items:center;flex-wrap:wrap;row-gap:4px}
.cam-linha > input{flex:1 1 260px;min-width:0;display:block}
.cam-linha button{margin:0;flex:0 0 auto;white-space:nowrap}
.rc-card-tx .tec2{font-family:var(--font-display);letter-spacing:0}
.ps-cab #cx2_n:not(:empty){margin-left:10px}
.rc-gancho{margin:44px 28px 0;line-height:1.7}
.rc-gancho .sep{margin:0 8px;color:var(--text-dim)}
td.serie{width:76px;padding-top:4px !important;padding-bottom:4px !important}
.mini-serie{display:block;width:64px;height:64px;padding:0;margin:0;
 border-radius:var(--r-md);border:1px solid var(--line-strong);background:#000;
 overflow:hidden;cursor:zoom-in;transition:border-color .16s ease,transform .16s ease}
.mini-serie img{display:block;width:100%;height:100%;object-fit:contain;
 user-select:none;-webkit-user-drag:none}
.mini-serie:hover{border-color:var(--accent);transform:translateY(-1px)}
.mini-serie:active{transform:none}
.mini-serie.sem{background:var(--panel-2);cursor:default}
.mini-serie.sem img{visibility:hidden}
.p4-col h4.p4-h3d{margin-top:16px;padding-top:12px;border-top:1px solid var(--line)}
.p4-rt3d{margin:8px 0 4px;padding:8px 10px;border-radius:var(--r-md);
 background:var(--panel-2);border:1px solid var(--line);font-size:12.5px;
 line-height:1.5;color:var(--text)}
.p4-vert,.p4-op,.p4-pc{display:grid;gap:4px;margin:2px 0 8px;padding:9px 10px;border-radius:var(--r-md);background:var(--panel-2);border:1px solid var(--line)}
.p4-vert[hidden],.p4-op[hidden],.p4-pc[hidden]{display:none}
.p4-vert-t{margin:0 0 2px;font-size:12px;font-weight:600;line-height:1.35;color:var(--text)}
.p4-vert:not(.no-proprio) .p4-vert-t{display:none}
.p4-vert-l{display:flex;flex-wrap:wrap;gap:4px}
.p4 button.p4-vt{min-width:34px;min-height:28px;padding:3px 6px;margin:0;border:1px solid var(--line-strong);border-radius:7px;
 background:var(--panel);color:var(--text);font:600 11.5px/1.2 var(--font-mono);cursor:pointer;transition:background .16s,border-color .16s}
.p4 button.p4-vt:hover{border-color:var(--accent)}
.p4 button.p4-vt:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.p4 button.p4-vt[aria-pressed=true]{border-color:transparent}
.p4 .guardadas button.p4-vt[aria-pressed=true]{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}
.p4-vc{display:grid;gap:4px;margin-top:4px;padding-top:7px;border-top:1px solid var(--line)}
.p4-vc[hidden]{display:none}
.p4-vc-l{display:grid;grid-template-columns:26px repeat(2,minmax(0,1fr));align-items:center;gap:4px}
.p4-vc-l b{font:600 11.5px/1.2 var(--font-mono)}
.p4-vc-t{align-items:end;font-size:10.5px;letter-spacing:-.1px;line-height:1.25;color:var(--text-muted);text-align:center;overflow-wrap:break-word;hyphens:auto}
.p4 button.p4-vc-b{display:grid;place-items:center;min-height:28px;margin:0;padding:0;border:1px solid var(--line-strong);border-radius:7px;background:var(--panel);
 cursor:pointer;transition:background .16s,border-color .16s}
.p4 button.p4-vc-b::before{content:"";box-sizing:border-box;width:12px;height:12px;border:1.5px solid var(--text-muted);border-radius:50%}
.p4 button.p4-vc-b:hover{border-color:var(--accent)}
.p4 button.p4-vc-b:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.p4 button.p4-vc-b[aria-checked=true]{border-color:var(--accent)}
.p4 button.p4-vc-b[aria-checked=true]::before{border:4px solid var(--accent)}
.p4-vert-n{margin:3px 0 0;font-size:11.5px;line-height:1.4;color:var(--text-muted)}
.p4-op[data-op-chave]{gap:6px}
.p4-op-l{display:flex;flex-wrap:wrap;gap:6px}
.p4-op-l.lados,.lados .p4-op-l{flex-flow:column}
.p4-op-l [data-op^="dren_"]{margin-inline-start:18px}
.p4 button.p4-ob{display:inline-flex;align-items:center;gap:7px;flex:1 1 auto;min-width:0;min-height:28px;overflow-wrap:anywhere;padding:4px 10px;border:1px solid var(--line-strong);border-radius:7px;
 background:var(--panel);color:var(--text);font:600 12px/1.25 var(--font-display);text-align:start;cursor:pointer;transition:background .16s,border-color .16s}
.p4 button.p4-ob::before{content:"";flex:none;box-sizing:border-box;width:11px;height:11px;border:1.5px solid currentColor;border-radius:3px}
.p4 button.p4-ob[role=radio]::before{border-radius:50%}
.p4 button.p4-ob:hover{border-color:var(--accent)}
.p4 button.p4-ob:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.p4 button.p4-ob:is([aria-pressed=true],[aria-checked=true]){background:var(--ok);border-color:var(--ok);color:var(--ok-txt,#fff)}
.p4 button.p4-ob:is([aria-pressed=true],[aria-checked=true])::before{background:currentColor;box-shadow:inset 0 0 0 1.5px var(--ok)}
.p4 button.p4-ob[aria-disabled=true]{background:transparent;border:1px dashed var(--line-strong);color:var(--text-dim);cursor:default}
.p4-pc b{font:600 11.5px/1.4 var(--font-display);color:var(--text-muted)}
.p4-pc-l{display:flex;align-items:center;gap:8px}
.p4-op-n{display:grid}
.p4-op-n>*{grid-area:1/1}
.p4-op-n>[aria-hidden]{visibility:hidden}
.p4-pp{display:flex;align-items:center;gap:9px;min-height:30px}
.p4 .p4-pp label.sw{flex:none;gap:0}
.p4 select.p4-pp-sel{flex:1 1 0;width:0;min-width:0;margin:0;padding:6px 8px;font:500 12.5px/1.35 var(--font-display);text-overflow:ellipsis}
.p4-h3d .ui-ajuda{margin-left:auto}
.p4-pp-nota{display:flex;align-items:baseline;gap:7px;margin:8px 0 2px;
 font-size:11.5px;line-height:1.45;color:var(--text-muted)}
.oar-tag.uniao{color:var(--text);background:var(--panel-2);
 border-color:var(--line-strong)}
#tab.p4-estreito .p4{gap:8px;grid-template-columns:minmax(0,1fr) minmax(0,1.2fr) minmax(0,1.13fr)}
#tab.p4-estreito .p4-expandida{grid-template-columns:repeat(2,minmax(0,1fr))}
#tab.p4-estreito .p4-col{padding:10px 9px}
#tab.p4-estreito .p4-col h4{flex-wrap:wrap;gap:5px}
#tab.p4-estreito .p4 .sw-rot{display:block;overflow:visible;overflow-wrap:anywhere}
#tab.p4-estreito .p4-fonte{order:2;flex-basis:100%;padding-left:43px}
#tab.p4-estreito .p4-ent .ent-arqs{overflow-wrap:anywhere;white-space:normal}
#tab.p4-estreito .p4-ent .p4-ent-corpo{scrollbar-gutter:auto}
#tab.p4-estreito .oar-tag{flex-wrap:wrap}
#tab.p4-estreito .oar-cond{margin-left:0;flex-basis:100%}
.p4 .effort-track{overflow-x:clip}
#tab .modo button,#tab .acoes button,#tab .ciclo-bt{scroll-margin-top:190px}
#ft_cx{position:sticky;top:var(--ui-topo,60px);z-index:5}
#ft_cx :is(th,td){background:var(--panel)}
#ft_cx th{border-bottom:0;padding-bottom:3px;vertical-align:bottom}
:is(#ft_h_pac,#ft_h_sit){min-width:92px}
#ft_nomes>:is(#ft_h_data,#ft_h_mod,:nth-child(5)){min-width:72px}
#ft_cx td{padding:0 3px 7px;border-bottom:1px solid var(--line-strong);vertical-align:middle}
#tab tr[hidden],#ft_nota[hidden],#ft_per[hidden]{display:none}
#ft_linha :is(input[type=search],select,.ft-data){display:block;box-sizing:border-box;width:100%;min-width:0;min-height:30px;margin:0;
 padding:3px 6px;font:400 12px/1.3 var(--font-display);text-align:start;text-overflow:ellipsis;border:1px solid var(--line-strong);
 border-radius:var(--r-sm,5px);background:var(--panel-2);color:var(--text)}
#ft_linha :is(input,select,button):focus-visible{outline:2px solid var(--accent);outline-offset:1px}
#ft_linha input::placeholder{font-family:var(--font-display)}
#ft_linha .usado{border-color:var(--accent);background:var(--accent-soft)}
#ft_linha .ft-data{white-space:pre-line;font-variant-numeric:tabular-nums}
#ft_linha .ft-data.usado{font-size:11px}
#ft_linha .ft-cel{position:relative}
#ft_per{position:absolute;inset-inline-start:3px;top:calc(100% + 1px);z-index:1;display:grid;gap:8px;width:186px;padding:12px;
 background:var(--panel);border:1px solid var(--line-strong);border-radius:var(--r-md);box-shadow:0 10px 28px rgba(0,0,0,.35)}
#ft_per label{margin:0;font:600 11.5px/1.3 var(--font-display);color:var(--text-muted)}
#ft_per input{display:block;box-sizing:border-box;width:100%;height:32px;margin:4px 0 0;padding:3px 7px;font:400 12.5px/1.3 var(--font-display);
 border:1px solid var(--line-strong);border-radius:var(--r-sm,5px);color-scheme:dark}
:root[data-tema="claro"] #ft_per input{color-scheme:light}
#ft_linha .ft-pe{text-align:end;font-size:12px;color:var(--text-muted);font-variant-numeric:tabular-nums}
#ft_linha .ft-pe button{margin-inline-start:10px}
#ft_linha .ft-pe button.sem{visibility:hidden}
#ft_nota{flex:1 0 100%;display:flex;align-items:center;flex-wrap:wrap;gap:6px 10px;color:var(--aviso)}
#ft_nota button{margin:0}
.rec-l{display:block}
#tab .rec-l .desc-l{display:inline;white-space:normal}
#tab .nr-seq{display:block}
#tab .nr-seq .desc-l{display:block;margin-top:3px;white-space:normal;font:400 11px/1.4 var(--font-display);color:var(--text-dim)}
#tab .nr-seq .nr-falta{color:var(--warn)}
#tab .nr-seq .mini{margin:5px 0 0}
#tab .nr-troca{display:grid;grid-template-columns:auto minmax(0,1fr);gap:5px 8px;align-items:center;margin-top:6px;font:400 11px/1.4 var(--font-display);color:var(--text-dim)}
#tab .nr-troca select{font-size:12px;padding:4px 6px;min-width:0}
#tab tr.recom>td:first-child,#tab tr.fase>td:first-child{border-inline-start:3px solid var(--success)}
#tab tr.fase>td:first-child{border-inline-start-color:var(--line-strong)}
#tab tr.fase>td{background:color-mix(in srgb,var(--panel-2) 55%,transparent)}
#tab button.ciclo-bt{display:inline-flex;align-items:center;gap:8px;min-height:30px;margin:0;padding:5px 11px;font-size:12.5px;text-align:start}
.ciclo-bt i{font-style:normal;color:var(--text-dim);transition:transform .16s ease}
.ciclo-bt[aria-expanded=true] i{transform:rotate(90deg)}
[dir=rtl] .ciclo-bt i{scale:-1 1}
.ciclo-n{margin-inline-start:10px;color:var(--success)}
@media (prefers-reduced-motion:reduce){.ciclo-bt i{transition:none}}
/* GUARDA: com pouca largura cada série vira duas linhas, a de baixo com ações e modo; sem isso a tabela rola de lado e esconde os botões. */
#tab.p4-estreito,#tab.p4-estreito :is(thead,tbody),#tab.p4-estreito tr:not([hidden]),#tab.p4-estreito tr>td[colspan="10"]{display:block}
#tab.p4-estreito :is(#ft_cx tr,tr[id^=linha_],tr[id^=ciclo_]):not([hidden]){display:grid;
 grid-template-columns:minmax(0,1.2fr) 79px 76px 60px 66px minmax(0,1.85fr) 78px minmax(0,1.05fr)}
#tab.p4-estreito :is(#ft_cx tr,tr[id^=linha_],tr[id^=ciclo_])>*{width:auto;min-width:0;margin:0;box-sizing:border-box;overflow-wrap:anywhere}
#tab.p4-estreito #ft_nomes>:is(.acoes,.modo){display:none}
#tab.p4-estreito #ft_nomes>th{align-content:end;padding-inline:4px;letter-spacing:0}
#tab.p4-estreito td.mod{white-space:normal}
#tab.p4-estreito #ft_linha>td{border-bottom:0}
#tab.p4-estreito #ft_linha{background:var(--panel);border-bottom:1px solid var(--line-strong)}
#tab.p4-estreito #ft_linha>.ft-pe{grid-column:1/-1;display:flex;align-items:center;justify-content:flex-end;min-height:28px}
#tab.p4-estreito :is(tr[id^=linha_],tr[id^=ciclo_]){border-bottom:1px solid var(--line)}
#tab.p4-estreito :is(tr[id^=linha_],tr[id^=ciclo_])>td{border-bottom:0;align-content:center}
#tab.p4-estreito tr[id^=linha_]>td.acoes{grid-column:1/6;text-align:start;padding-top:0;padding-bottom:8px}
#tab.p4-estreito tr[id^=linha_]>td.acoes .acoes-bts{justify-content:flex-start}
#tab.p4-estreito tr[id^=linha_]>td.modo{grid-column:6/-1;padding-top:0;padding-bottom:8px}
#tab.p4-estreito tr[id^=ciclo_]>td[colspan]{grid-column:6/-1}
#tab.p4-estreito tr[aria-busy]>td.serie{display:none}
#tab.p4-estreito tr[aria-busy]>td[colspan]{grid-column:7/-1}
#tab.p4-estreito :is(tr.recom,tr.fase)>td:first-child{border-inline-start:0}
#tab.p4-estreito tr.recom{border-inline-start:3px solid var(--success)}
#tab.p4-estreito tr.fase{border-inline-start:3px solid var(--line-strong)}
.tab-rola:has(>.p4-minimo){overflow-x:auto}
#tab.p4-minimo{min-width:620px}
#tab.p4-minimo .p4{grid-template-columns:minmax(0,1fr)}
#tab.p4-minimo .p4-ent{height:auto;min-height:320px}
@media (prefers-reduced-motion:reduce){.mini-serie{transition:none}}
</style></head><body><div class="wrap">
<header class="rc-topo"><a class="rc-marca" href="/" title="Local Suite"><span class="rc-nome">Local <span class="g">Suite</span></span></a><span class="rc-seta">&#8594;</span><span class="rc-tela">Rodar agora</span><div class="dir"><a class="rc-voltar" href="/">&#8592; Voltar ao menu</a></div></header>

@CABECA@

<div class="rc-cards">
 @CARREGAR@
</div>

@ESCOLHA@

<div class="ps-cx fechado" id="cx2">
 <h2 class="ps-cab" data-cx="cx2"><span class="ps-num">2</span>
  <span id="cx2_tit" data-radai-frase>Séries encontradas</span><span class="ps-sub" id="cx2_n"></span>
  <span class="ui-ajuda" tabindex="0" aria-label="ajuda">?<span class="ui-balao"><p>A coordenação é a mesma do Vigia: enquanto uma série processa, ela fica marcada como em processamento para todas as estações, e ao terminar fica concluída — a Ronda Automática não vai refazê-la.</p><p>Série travada por outra estação não pode ser selecionada aqui; série já concluída não vem marcada. Reprocessar <b>substitui</b>: os RTSTRUCT RadAI que estiverem na pasta são apagados e os novos entram no lugar — a tela pergunta antes. O exame, e contorno que outra pessoa tenha posto ali, não são tocados.</p></span></span><span class="ps-seta">&#9662;</span></h2>
 <div class="ps-corpo">
 <div id="lt_achou" role="status"></div>
 <div id="lt_antigas" class="lt-antigas" role="status" hidden><span class="ui-gira" aria-hidden="true"></span>
  <span data-radai-frase>Buscando imagens mais antigas nesta pasta…</span><span id="lt_antigas_n"></span>
  <button type="button" class="mini" id="lt_antigas_parar" onclick="ltPararAntigas()" data-radai-frase>Interromper a busca</button></div>
 <div class="tab-rola"><table id="tab">
  <thead id="ft_cx" hidden>
   <tr id="ft_nomes"><th id="ft_h_pac">Paciente</th><th id="ft_h_data">Data</th><th id="ft_h_mod">Modalidade</th><th>Cortes</th><th data-radai-frase>Espessura (mm)</th><th id="ft_h_desc">Descrição</th><th>Série</th><th id="ft_h_sit">Situação</th><th class="acoes">Ações</th><th class="modo">Modo</th></tr>
   <tr id="ft_linha">
    <td><input type="search" id="ft_pac" aria-labelledby="ft_h_pac" autocomplete="off" spellcheck="false" placeholder="nome ou ID"></td>
    <td class="ft-cel"><button type="button" class="ft-data" id="ft_data" aria-expanded="false" aria-controls="ft_per" aria-labelledby="ft_h_data ft_data" onclick="ftPeriodo()"></button>
     <div id="ft_per" role="group" aria-labelledby="ft_h_data" hidden>
      <label><span data-radai-frase>Data, desde</span><input type="date" id="ft_de"></label>
      <label><span data-radai-frase>Data, até</span><input type="date" id="ft_ate"></label>
     </div></td>
    <td><select id="ft_mod" aria-labelledby="ft_h_mod"></select></td><td></td><td></td>
    <td><input type="search" id="ft_desc" aria-labelledby="ft_h_desc" autocomplete="off" spellcheck="false" placeholder="parte do nome"></td><td></td>
    <td><select id="ft_sit" aria-labelledby="ft_h_sit"></select></td>
    <td class="ft-pe" colspan="2"><span id="ft_n" role="status"></span><button type="button" class="mini sem" id="ft_limpar" onclick="ftLimpar(true)" data-radai-frase>Limpar filtros</button></td>
   </tr>
  </thead>
  <tbody id="tab_corpo"></tbody>
 </table></div>
 <div id="cartcx" class="cart-cx">
  <span class="cart-ic" aria-hidden="true">@ICO_CARRINHO@</span>
  <span id="cartxt"></span>
  <div class="cart-acoes">
   <button class="pri" id="btrodar" onclick="rodar()" disabled><span data-radai-frase>Adicionar as selecionadas à fila</span> <span id="nSelecionadas" translate="no">(0)</span></button>
   <button class="mini" id="cartsel" onclick="marcar(true)" data-radai-frase>Selecionar todas as séries</button>
   <button class="mini" id="cartesv" onclick="esvaziarSelecao()" data-radai-frase>Esvaziar seleção</button>
  </div>
  <div id="ft_nota" role="status" hidden><span id="ft_nota_t"></span>
   <button type="button" class="mini" onclick="ftMostrarMarcadas()" data-radai-frase>Mostrar</button></div>
  <span id="cartmsg" class="tec2" role="status"></span>
 </div>
 </div>
</div>


<div class="rc-nota rc-gancho">
 <b><span data-radai-frase>Terminou de processar?</span></b>
 <span data-radai-frase>Exercite o aprendizado em:</span>
 <a href="/contourlab/editor">Click AI Studio</a>
</div>

@ALERTA@

<template id="fp_ico">@ICO_PASTA@</template>
<script>@VISORJS@</script>
<script>
var SERIES=[], INCL={};

var CARRINHO = {};
var ENVIANDO_PARA_FILA = false;
var VISTAS = {};
var ENVIADAS = {};
try{ ENVIADAS = JSON.parse(sessionStorage.getItem('radai_lote_enviadas') || '{}') || {} }catch(e){ ENVIADAS = {} }
function chaveEnviada(s){ return (s && s.pasta || '') + String.fromCharCode(1) + (s && s.uid || '') }
function jaEnviada(s){ return !!ENVIADAS[chaveEnviada(s)] }
function marcarEnviadas(L){
 (L || []).forEach(function(s){ ENVIADAS[chaveEnviada(s)] = 1 });
 try{ sessionStorage.setItem('radai_lote_enviadas', JSON.stringify(ENVIADAS)) }catch(e){}
}
// GUARDA: o que volta sozinho ao carrinho segue a regra da selecao automatica; concluida e enviada so por clique.
function podeVoltarAoCarrinho(s){
 return s.situacao !== 'processando' && s.situacao !== 'concluida' && s.situacao !== 'incerta'
     && !(s.situacao === 'retomavel' && !s.minha) && !jaEnviada(s);
}
function _semBarraFinal(a){
 a = String(a || '').toLowerCase();
 while(a.length > 3 && (a.slice(-1) === '/' || a.charCodeAt(a.length - 1) === 92)) a = a.slice(0, -1);
 return a;
}

function chaveDe(s){
 if(!s) return '';
 return [s.pasta||'', s.uid||s.curto||'', (s.n==null?'':s.n)]
        .join(String.fromCharCode(1));
}
function noCarrinho(s){ return !!CARRINHO[chaveDe(s)] }
function porNoCarrinho(s, dentro){
 if(dentro && (s.carregando || s.b === null || s.bilhete === null)) return;
 var k = chaveDe(s); if(!k) return;
 if(dentro){
  if(!s._raiz) s._raiz = window.PASTA_VARRIDA || '';
  CARRINHO[k] = s;
  if(window.radaiMarcoDeUso) window.radaiMarcoDeUso("selecao_aceita");
  var e = escolhaDe(s);
  if(!e.modo) e.modo = MODO_DE_FABRICA;
 } else { delete CARRINHO[k] }
}
function carrinhoLista(){
 return Object.keys(CARRINHO).map(function(k){ return CARRINHO[k] });
}
function carrinhoRaizes(){
 var r = {}, n = 0;
 carrinhoLista().forEach(function(s){
   var v = s._raiz || s.pasta || ''; if(!r[v]){ r[v] = true; n++ } });
 return n;
}
function sincronizarIncl(){
 INCL = {};
 SERIES.forEach(function(s,i){ if(noCarrinho(s)) INCL[i] = true });
}
function perguntar(o){
 o = o || {};
 if(window.uiConfirmar) return window.uiConfirmar(o);
 var txt = [o.titulo, o.corpo].filter(Boolean).join(String.fromCharCode(10,10));
 var ok = confirm(txt);
 try{ if(ok && o.aoSim) o.aoSim(); else if(!ok && o.aoNao) o.aoNao(); }catch(e){}
 return null;
}

function limparSelecao(){
 CARRINHO = {}; sincronizarIncl(); pintarTabela();
}
// GUARDA: esvaziar tira so as series da lista a vista, sem pergunta; as de outras pastas e a fila ficam.
function esvaziarSelecao(){
 var desta = SERIES.filter(function(s){ return noCarrinho(s) && !s._fora });
 if(!desta.length) return;
 desta.forEach(function(s){ porNoCarrinho(s, false) });
 sincronizarIncl(); pintarTabela();
}
function el(i){return document.getElementById(i)}

var LT_CHEGOU_COM_SERIES = false;
var LT_LISTA = 0;
function ltEscolha(){
 var p=carregarComumLote();
 if(p){p.pasta(el('pasta').value);p.abrir(el('cd_add'));}
 return p;
}
function novasSeries(){
 LT_LISTA++;
 if(LT_CARREGAR) LT_CARREGAR.parar(true);
 // GUARDA: o rascunho so restaura a tela de onde se saiu; uma serie nova pelo item 1 o descarta.
 LT_RASCUNHO = null;
 try{ sessionStorage.removeItem('radai_lote_rascunho_v814') }catch(e){}
 CARRINHO = {}; VISTAS = {}; ESCOLHA = {};
 LT_BUSCA_DA_TABELA = null; ftLimpar();
 SERIES = []; window.CURTAS = []; window.PASTA_VARRIDA = '';
 SELECAO_DA_FICHA = false;
 try{ sessionStorage.removeItem('radai_lote_pasta') }catch(e){}
 var c = el('pasta'); if(c) c.value = FP_FAV || '';
 LT_LER = null; _ltModo(false); _ltFora(null, 0);
 _notaNoPopup('');
 _achouNaTela('', '');
 sincronizarIncl(); pintarTabela(); _tituloDoPasso2(false);
 if(window.psFechar) psFechar('cx2');
 ltEscolha();
 try{ if(c) c.focus() }catch(e){}
}
var SELECAO_DA_FICHA = false;
function _tituloDoPasso2(daFicha){
 SELECAO_DA_FICHA = !!daFicha;
 var t = el('cx2_tit'), n = el('cx2_n');
 if(t) uiTexto(t, daFicha ? 'Séries selecionadas' : 'Séries encontradas');
 if(n) uiTexto(n, SERIES.length ? '%s série(s) nesta lista'.replace('%s', SERIES.length) : '');
 try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){}
}

function esqueleto(alvo, linhas){
 if(!alvo) return;
 var h = '';
 for(var i = 0; i < (linhas || 4); i++)
  h += '<div class="ui-esqueleto ui-esq-l"></div>';
 alvo.innerHTML = '<tr><td colspan="10">' + h + '</td></tr>';
}
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;')}
function msg(t, ok){
 var m = el('msg'); if(!m) return;
 if(window.uiTexto) uiTexto(m, t); else m.textContent = t;
 m.style.color = ok ? 'var(--success,#5BC57F)' : 'var(--perigo,#E96A5C)';
}

function dataBr(d){
 d = (d==null?'':(''+d)).trim();
 var m = /^(\\d{4})(\\d{2})(\\d{2})/.exec(d);
 return m ? (m[3]+'/'+m[2]+'/'+m[1]) : d;
}
function horaBr(t){
 t = (t==null?'':(''+t)).trim();
 var m = /^(\\d{2})(\\d{2})/.exec(t);
 return m ? (m[1]+':'+m[2]) : '';
}

var LT_VARRE = null, LT_LER = null, LT_FECHOU_A_MAO = false;
var LT_CONFIRMACAO_MS = 900;
function _ltModo(lendo){
 var f = el('lt_form'), l = el('lt_ler'), b = el('lt_parar');
 if(f) f.hidden = !!lendo;
 if(l){ l.hidden = !lendo; l.classList.remove('feito') }
 if(b) b.disabled = false;
}
function _ltContas(d){
 var p = [uiMolde('%s pasta(s) olhada(s)', [d.pastas || 0]),
          uiMolde('%s arquivo(s) lido(s)', [d.arquivos || 0]),
          uiMolde('%s série(s) achada(s)', [d.series || 0])];
 if(d.fora_da_data)
  p.push(uiMolde('%s pasta(s) ficaram fora do filtro de data.', [d.fora_da_data]));
 return p;
}
var LT_CONTAGENS = {};
function _ltViva(s){
 var m = modalidadeDe(s);
 var chave = s.uid || s.curto || s.desc || '', n = s.cortes || 0;
 var mudou = LT_CONTAGENS[chave] !== n; LT_CONTAGENS[chave] = n;
 return '<span class="md">' + (m === 'MR' ? 'RM' : (m === 'CT' ? 'TC' : '—')) + '</span>'
  + '<span class="ds">' + esc(s.desc || '') + '</span>'
  + '<span class="nm"><span class="lt-num' + (mudou ? ' nova' : '') + '">' + esc(n)
  + '</span> <span data-radai-frase>cortes</span></span>'
  + '<span class="nm">' + esc(dataBr(s.date)) + '</span>';
}
function _ltFora(d, dias){
 var f = el('lt_fora'); if(!f) return;
 if(!(d && d.fora_da_data && dias)){ f.innerHTML = ''; return }
 uiHTML(f, '<span data-radai-frase>'
  + esc(uiMolde('%s pasta(s) ficaram fora do filtro de data.', [d.fora_da_data]))
  + '</span><button type="button" class="mini" onclick="ltTodasAsDatas()"'
  + ' data-radai-frase>Ler todas as datas</button>');
 try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){}
}
function ltTodasAsDatas(){
 if(window.uiDias) uiDias('cx1_dias', 0);
 varrer();
}
function ltParar(){
 var b = el('lt_parar'); if(b) b.disabled = true;
 if(LT_VARRE && LT_VARRE.vivo()) LT_VARRE.parar();
}
function _ltAoFecharPopup(){
 if(LT_VARRE && LT_VARRE.vivo()){ LT_FECHOU_A_MAO = true; ltParar() }
}
var LT_ABERTURAS = 0;
function _ltAoAbrirPopup(){
 LT_ABERTURAS++;
 if(!(LT_VARRE && LT_VARRE.vivo())) _ltModo(false);
}

var LT_CARREGAR = null, LT_OPCOES = {};
var LT_BUSCA_DA_TABELA = null, LT_RECOLHIDA = null, LT_ANTIGAS = null;
function _ltOrdenar(linhas){
 return linhas.slice().sort(function(a,b){
  var da=String(a.date||'')+String(a.hora||''), db=String(b.date||'')+String(b.hora||'');
  return db.localeCompare(da) || String(a.uid||'').localeCompare(String(b.uid||''));
 });
}
function _ltLinhaDasAntigas(d){
 var cx=el('lt_antigas'), rodando=!!(d && d.etapa==='antigas' && d.no_periodo && !d.fim);
 if(!cx) return;
 cx.hidden=!rodando;
 if(rodando) uiTexto(el('lt_antigas_n'), uiMolde('%s pasta(s) olhada(s)', [d.pastas || 0]));
 else el('lt_antigas_parar').disabled=false;
}
function ltPararAntigas(){
 el('lt_antigas_parar').disabled=true;
 if(LT_CARREGAR) LT_CARREGAR.parar();
}
function _ltSelecionarNovas(umExame, deixar){
 SERIES.forEach(function(s){
  var k = chaveDe(s);
  if(VISTAS[k]) return;
  VISTAS[k] = true;
  if(deixar && deixar(s)) return;
  if(podeVoltarAoCarrinho(s) && (s.sugerida || (!umExame && !s.ciclo_4d))) porNoCarrinho(s, true)});
}
function _ltDuranteBusca(linhas,d){
 if(d.final || !linhas.length) return;
 var doPeriodo=d.etapa==='antigas' && d.no_periodo>0, jaAberta=LT_ANTIGAS===d.v;
 if(doPeriodo){
  linhas=linhas.filter(function(s){return !s.carregando});
  // GUARDA: com a lista em uso, repinta só quando chega série pronta. A cada contagem, o menu aberto pela pessoa se fecharia.
  if(jaAberta && linhas.length===SERIES.length) return;
 }
 var primeira=LT_BUSCA_DA_TABELA!==d.v; LT_BUSCA_DA_TABELA=d.v;
 SERIES=_ltOrdenar(linhas);
 if(doPeriodo && !jaAberta){
  LT_ANTIGAS=d.v; primeira=true;
  window.PASTA_VARRIDA=LT_CARREGAR.pasta();
  var doMesmo=new Set(SERIES.map(function(s){return s.estudo||s.pid||''})).size===1 && SERIES.length>1;
  if(!LT_RASCUNHO) _ltSelecionarNovas(doMesmo, function(s){return s.antiga});
  LT_CARREGAR.recolher(); _ltModo(false);
 }
 sincronizarIncl(); pintarTabela();
 if(primeira && window.psAbrir) psAbrir('cx2',true);
}
function _ltSoltarPixels(){
 var v=LT_BUSCA_DA_TABELA;
 if(v) fetch('/api/lote/pixels/limpar',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({v:v}),keepalive:true}).catch(function(){});
}
function _ltCancelarParcial(){
 if(!LT_BUSCA_DA_TABELA) return;
 SERIES=SERIES.filter(function(s){return !s.carregando}); sincronizarIncl(); pintarTabela();
}
function carregarComumLote(){
 if(!LT_CARREGAR)LT_CARREGAR=uiCarregarImagens('cx1',{uso:'lote',chave:'lote',linha:_ltViva,
  aoIniciar:function(){ LT_LISTA++; _ltLinhaDasAntigas(null); ftLimpar() },
  aoProgresso:_ltLinhaDasAntigas,
  aoParcial:_ltDuranteBusca,
  aoFim:function(linhas,d,contexto){
   LT_BUSCA_DA_TABELA=d.v; _ltLinhaDasAntigas(null);
   el('pasta').value=contexto.pasta;
   var o=LT_OPCOES;LT_OPCOES={};LT_LER=null;
   _ltFim(linhas,d,null,contexto.dias,contexto.pasta,o);
  },aoErro:function(m){_ltLinhaDasAntigas(null);_ltCancelarParcial();msg(m,false)},
  aoFechar:function(){_ltLinhaDasAntigas(null);_ltCancelarParcial();LT_FECHOU_A_MAO=true}});
 return LT_CARREGAR;
}
function varrer(o){
 LT_OPCOES=o||{};LT_LER=null;LT_FECHOU_A_MAO=false;
 var ctl=carregarComumLote();ctl.pasta(el('pasta').value);
 if(!LT_OPCOES.quieto)ctl.abrir(el('cd_add'));
 LT_VARRE=ctl.varrer(LT_OPCOES.referencia);
}
function _ltFim(linhas, d, ler, dias, p, o){
 if(LT_LER !== ler) return;
 d = d || {};
 var r = d.extra || {};
 window.CURTAS = r.curtas || []; window.PISO = r.piso || 20;
 var nota = _notaDasCurtas();
 var interrompida = !!d.parado;
 var series = d.final ? _ltOrdenar(linhas || []) : [];
 if(!series.length){
  SERIES = [];
  sincronizarIncl(); pintarTabela(); _tituloDoPasso2(false);
  if(window.psFechar) psFechar('cx2');
  _achouNaTela('', '');
  _ltModo(false);
  if(LT_FECHOU_A_MAO) return;
  ltEscolha();
  msg(interrompida ? 'A busca foi interrompida: a lista tem só o que foi achado até ali.'
                   : 'Nenhuma série nesta pasta.', false);
  _notaNoPopup(nota);
  _ltFora(d, dias);
  return;
 }
 SERIES = series;
 Object.keys(CARRINHO).forEach(function(k){
  var anterior=CARRINHO[k];
  if(d.v && anterior.busca_do_lote===d.v && !series.some(function(s){return chaveDe(s)===k && !!s.b && !s.incompleta})){
   delete CARRINHO[k];
  }
 });
 if(LT_RASCUNHO && _semBarraFinal(LT_RASCUNHO.pasta) !== _semBarraFinal(r.pasta || p)) LT_RASCUNHO = null;
 if(LT_RASCUNHO){
  var draft = LT_RASCUNHO, versao = LT_LISTA; LT_RASCUNHO = null;
  ESCOLHA = draft.escolhas || {}; VISTAS = {}; CARRINHO = {};
  Object.values(ESCOLHA).forEach(function(e){
    if(e.esforco && e.esforco_manual === undefined && e.modo === 'perso') e.esforco_manual=true;
    if(!e.esforco_manual) delete e.esforco;
  });
  SERIES.forEach(function(s){ var k=chaveDe(s); VISTAS[k]=true;
   var anterior=(draft.selecionadas||[]).find(function(a){return typeof a==='string'?a===k:a.pasta===s.pasta&&a.uid===s.uid});
   if(anterior && podeVoltarAoCarrinho(s)){
    if(anterior.chave&&ESCOLHA[anterior.chave])ESCOLHA[k]=ESCOLHA[anterior.chave];
    porNoCarrinho(s,true);
   } });
  var faltantes=(draft.selecionadas||[]).filter(function(a){return a&&a.pasta&&a.uid&&!SERIES.some(function(s){return s.pasta===a.pasta&&s.uid===a.uid})});
  if(!interrompida && faltantes.length)fetch('/api/lote/rascunho',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({series:faltantes})})
   .then(function(r){return r.json()}).then(function(d){
    if(versao !== LT_LISTA) return;
    (d.series||[]).forEach(function(s){
    var a=faltantes.find(function(a){return a.uid===s.uid && a.pasta===s.pasta}),k=chaveDe(s);
    if(a&&podeVoltarAoCarrinho(s)){if(ESCOLHA[a.chave])ESCOLHA[k]=ESCOLHA[a.chave];porNoCarrinho(s,true);}
   });sincronizarIncl();pintarTabela();}).catch(function(){msg('Algumas séries do rascunho não puderam ser revalidadas.',false)});
  setTimeout(function(){ if(versao === LT_LISTA) window.scrollTo(0,draft.scroll||0) }, 150);
 }
 if(LT_PROTOCOLO_3D && !draft){
  SERIES.forEach(function(s){if(modalidadeDe(s)==='CT'||(LT_PROTOCOLO_3D==='anatomia_geral'&&modalidadeDe(s)==='MR')){
   var e=escolhaDe(s);e.modo='perso';
   if(LT_PROTOCOLO_3D==='anatomia_geral') e.anatomia_geral_full=true;
   else ligarProtocolo3d(s,e,LT_PROTOCOLO_3D,true);
  }});
 }
 window.PASTA_VARRIDA = r.pasta || p;
 try{ sessionStorage.setItem('radai_lote_pasta', window.PASTA_VARRIDA); }
 catch(e){}
 if(!o.quieto && LT_ANTIGAS !== d.v) psAbrir('cx2', true);
 var umExame = !!r.um_exame;
 var molde = umExame
   ? '%s série(s) encontrada(s) — mesmo exame, reconstruído várias vezes'
   : '%s série(s) encontrada(s)';
 _achouNaTela(molde.replace('%s', SERIES.length), nota,
              interrompida ? 'A busca foi interrompida: a lista tem só o que foi achado até ali.' : '');
 _tituloDoPasso2(false);
 // GUARDA: o que veio de fora do período entra na lista sem ir sozinho para a fila. A exceção é a pasta de um só paciente sem nada no período.
 var pessoas = new Set(SERIES.map(function(s){return s.pid || s.nome || ''})).size;
 _ltSelecionarNovas(umExame, function(s){return s.antiga && (LT_ANTIGAS === d.v || pessoas > 1)});
 SERIES.forEach(function(s){
   var k = chaveDe(s); if(!CARRINHO[k]) return;
   var ant = CARRINHO[k];
   s._raiz = ant._raiz || window.PASTA_VARRIDA || '';
   CARRINHO[k] = s});
 sincronizarIncl(); pintarTabela();
 var popup = window.uiPopupSerie ? uiPopupSerie('cx1') : null;
 function fechar(){ if(popup) popup.fechar(); _ltModo(false) }
 if(ler && !interrompida && popup && popup.aberto()){
  var cx = el('lt_ler'); if(cx) cx.classList.add('feito');
  var vez = LT_ABERTURAS;
  ler.pronto(molde.replace('%s', SERIES.length)).then(function(){
   // GUARDA: popup reaberto durante a confirmação é da pessoa; o fechamento automático não o leva.
   setTimeout(function(){ if(LT_LER === ler && LT_ABERTURAS === vez) fechar() }, LT_CONFIRMACAO_MS);
  });
 } else fechar();
}
function _notaDasCurtas(){
 if(!(window.CURTAS && CURTAS.length)) return '';
 return '<b>'+CURTAS.length+'</b> série(s) desta pasta não '
  +'aparecem na lista: elas têm menos de '+PISO+' cortes (a maior tem '
  +CURTAS[0]+'). São localizadores, capturas de tela e reconstruções '
  +'parciais — não exames.'
  +'<span class="ui-ajuda" tabindex="0" aria-label="ajuda">?'
  +'<span class="ui-balao"><p>O piso existe para a lista não encher de '
  +'coisa que não se contorna.</p><p>Se você espera uma série de verdade '
  +'aqui e ela não apareceu, o piso não é a causa: nenhum arquivo é '
  +'descartado por não ser lido.</p></span></span>';
}
function _notaNoPopup(h){
 var fora = el('fpFora'); if(!fora) return;
 fora.style.display = h ? '' : 'none';
 fora.innerHTML = h || '';
}
function _achouNaTela(t, nota, aviso){
 var r = el('lt_achou'); if(!r) return;
 r.innerHTML = '';
 if(t){
  var c = document.createElement('div'); c.className = 'lt-conta';
  if(window.uiTexto) uiTexto(c, t); else c.textContent = t;
  r.appendChild(c);
 }
 if(aviso){
  var a = document.createElement('div'); a.className = 'fora-nota';
  a.setAttribute('data-radai-frase', '');
  a.textContent = aviso; r.appendChild(a);
 }
 if(nota){
  var n = document.createElement('div'); n.className = 'fora-nota';
  n.innerHTML = nota; r.appendChild(n);
 }
}


function modalidadeDe(s){
 var m = String((s&&s.modalidade)||'').toUpperCase();
 return (m==='MR'||m==='MRI') ? 'MR' : (m==='CT' ? 'CT' : '');
}
function celulaModalidade(s){
 var m = modalidadeDe(s);
 if(m) return '<td class="mod">'+(m==='MR'?'RM':'TC')+'</td>';
 return '<td class="mod"><span title="o cabeçalho desta série não declarou a modalidade; o processamento vai seguir como TC">—</span></td>';
}

var CART_CONTOU = false;
function cartMsg(h, ok){
 var m = el('cartmsg'); if(!m) return;
 CART_CONTOU = false;
 uiHTML(m, h || '');
 m.style.color = ok ? 'var(--success,#5BC57F)' : 'var(--perigo,#E96A5C)';
}
function pintarCarrinho(){
 var L = carrinhoLista(), cx = el('cartcx');
 if(!cx) return;
 var r = carrinhoRaizes();
 if(cx.dataset.n !== String(L.length)){
  cx.dataset.n = String(L.length);
  cx.classList.remove('ui-brilho'); void cx.offsetWidth;
  cx.classList.add('ui-brilho');
 }
 if(!L.length){
  uiHTML(cx.querySelector('#cartxt'),
    '<span data-radai-frase>Nenhuma série no carrinho — selecione na tabela acima.</span>');
 } else {
  var _fr = (r > 1) ? '%s série(s) no carrinho, de %s pastas'
                    : '%s série(s) no carrinho';
  var _vs = (r > 1) ? [L.length, r] : [L.length];
  uiHTML(cx.querySelector('#cartxt'), '<span data-radai-frase>'
    + _fr.replace(/%s/g, function(){ return '<b>' + _vs.shift() + '</b>' })
    + '</span>');
 }
 var be = el('cartesv'), bs = el('cartsel'), bt = el('btrodar');
 if(bt){
  el('nSelecionadas').textContent = '(' + L.length + ')';
  bt.disabled = !L.length || ENVIANDO_PARA_FILA || L.some(function(s){return !!s.busca_do_lote});
 }
 // GUARDA: a mensagem do botão de selecionar conta um instante; depois de outra mudança ela contradiria o carrinho.
 if(CART_CONTOU) cartMsg('');
 var filtrada = ftLigado();
 if(be) be.disabled = !SERIES.some(function(s){ return noCarrinho(s) && !s._fora });
 var livres = SERIES.filter(function(s){ return !s.carregando && s.situacao !== 'processando' && _aparece(s) });
 if(bs) uiTexto(bs, filtrada ? 'Selecionar só as que aparecem' : 'Selecionar todas as séries');
 if(be) uiTexto(be, filtrada ? 'Desmarcar só as que aparecem' : 'Esvaziar seleção');
 var nota = el('ft_nota'), fora = SERIES.filter(function(s){ return s._fora && noCarrinho(s) }).length;
 if(nota){
  nota.hidden = !fora;
  if(fora) uiTexto(el('ft_nota_t'), uiMolde('%s série(s) selecionada(s) estão escondidas pelo filtro e também vão para a fila.', [fora]));
 }
 if(bs) bs.disabled = !livres.length
   || livres.every(function(s){ return noCarrinho(s) });
}

var miniaturasLote=null;
function observarMiniaturasLote(tabela){
 if(miniaturasLote)miniaturasLote();
 var imagens=Array.from(tabela.querySelectorAll('[data-mini-src]')), visiveis=new Set(), pedidos=new Map(), pronta=new Map(), descartado=false;
 if(!imagens.length){miniaturasLote=null;return}
 function liberar(img){
  var url=pronta.get(img);if(url){img.removeAttribute('src');URL.revokeObjectURL(url);pronta.delete(img)}
  var pedido=pedidos.get(img);if(pedido)pedido.abort();
 }
 function solicitar(){
  if(descartado || document.hidden || !tabela.getClientRects().length)return;
  for(var img of visiveis){
   if(pedidos.size>=3)return;
   if(pronta.has(img)||pedidos.has(img))continue;
   buscar(img);
  }
 }
 function buscar(img){
  var ctl=new AbortController();pedidos.set(img,ctl);
  fetch(img.dataset.miniSrc,{signal:ctl.signal}).then(function(r){
   if(!r.ok)throw Error(r.status);return r.blob();
  }).then(function(blob){
   if(ctl.signal.aborted || !visiveis.has(img) || !img.isConnected)return;
   var url=URL.createObjectURL(blob);pronta.set(img,url);img.src=url;
  }).catch(function(){
   if(!ctl.signal.aborted){visiveis.delete(img);img.parentElement?.classList.add('sem');}
  }).finally(function(){pedidos.delete(img);solicitar()});
 }
 var observador=new IntersectionObserver(function(itens){
  for(var item of itens){
   if(item.isIntersecting)visiveis.add(item.target);
   else{visiveis.delete(item.target);liberar(item.target)}
  }
  solicitar();
 });
 imagens.forEach(function(img){observador.observe(img)});
 function parar(){imagens.forEach(liberar)}
 function ocultar(){if(document.hidden)parar();else solicitar()}
 function fechar(e){if(e.target.contains(tabela))parar()}
 document.addEventListener('ui-fechar-leituras',fechar);
 document.addEventListener('visibilitychange',ocultar);
 window.addEventListener('pagehide',parar);
 miniaturasLote=function(){
  descartado=true;observador.disconnect();visiveis.clear();parar();
  document.removeEventListener('ui-fechar-leituras',fechar);document.removeEventListener('visibilitychange',ocultar);
  window.removeEventListener('pagehide',parar);
 };
}
function pintarTabela(){
 _abrirNosAchados();
 ftCalcular();
 _soltarSeletores();
 CICLOS = [];
 el('ft_cx').hidden = false;
 el('tab_corpo').innerHTML=''
  +gruposDeEstudo().map(function(g){
    return linhasDoEstudo(g.itens);
   }).join('')
  +(SERIES.length ? '<tr id="ft_vazio" hidden><td colspan="10" class="sub" data-radai-frase>Nenhuma série com estes filtros.</td></tr>' : '');
 if(!SERIES.length){
  var txt;
  if((window.CURTAS||[]).length){
   txt = 'achei '+CURTAS.length+' série(s) nesta pasta, mas a maior tem '
       +CURTAS[0]+' corte(s) e o mínimo é '+PISO+'. '
       +'Abaixo disso entram localizador e captura de tela, e o modelo '
       +'devolve contorno para elas. Se você copiou só um arquivo de '
       +'exemplo, traga a série inteira; se o exame é curto mesmo, baixe '
       +'o mínimo de cortes em Configurações.';
  } else {
   txt = 'nenhuma série de imagem nesta pasta. '
       +'Se o exame veio empacotado, aponte a pasta onde o <code>.zip</code> '
       +'foi salvo — ele é lido sem precisar extrair.';
  }
  el('tab_corpo').innerHTML += '<tr><td colspan="10" style="color:var(--text-dim,#72829b)">'
   +txt+'</td></tr>';
 }
 observarMiniaturasLote(el('tab'));
 _montarSeletores();
 _reporPaineis();
 _reporPrevias();
 ftEsconder();
}

// As sequências que o NEURO RT vai usar, ditas na linha da série escolhida.
var NR_SEQ = {}, NR_T = {}, NR_CHAVE = {};
var NR_NOMES = {T1:'T1', T1c:'T1 com contraste', T2:'T2', FLAIR:'FLAIR'};
function _neuroLigadas(s, e){
 var d = _opcDaSerie(s);
 if(!d || modalidadeDe(s) !== 'MR' || modoDe(s) !== 'perso') return [];
 var on = tasksLigadas(s, e);
 return (d.tasks || []).filter(function(t){ return t.neuro && on[t.task] }).map(function(t){ return t.task });
}
function _seriesDoEstudo(s){
 return SERIES.filter(function(o){
  return o !== s && o.pasta && o.uid && !o.carregando && modalidadeDe(o) === 'MR' && estudoDe(o) === estudoDe(s);
 }).slice(0, 40).map(function(o){ return {pasta:o.pasta, uid:o.uid} });
}
function _seqHTML(i){
 var s = SERIES[i], d = s && INCL[i] ? NR_SEQ[chaveDe(s)] : null;
 if(!d || !_neuroLigadas(s, escolhaDe(s)).length) return '';
 if(d.espera) return '<span class="tec2 desc-l" data-radai-frase>O NEURO RT está abrindo. As sequências aparecem em seguida.</span>';
 var vistos = {}, h = '', e = escolhaDe(s), trocas = e.papeis || {}, papeis = [];
 (d.linhas || []).forEach(function(l){
  (l.papeis || []).forEach(function(p){ if(!papeis.includes(p)) papeis.push(p) });
  var usa = l.usa.map(function(u){
   var outra = SERIES.find(function(o){ return o.uid === u.uid });
   return _nomeNaTela(NR_NOMES[u.papel] || u.papel) + ': ' + (u.esta ? _nomeNaTela('esta série') : (outra && (outra.desc || outra.curto)) || u.uid.slice(-8))
    + (trocas[u.papel] === u.uid ? ' (' + _nomeNaTela('escolhida à mão') + ')' : '');
  }).join(' · ');
  var falta = l.faltam.map(function(p){ return _nomeNaTela(NR_NOMES[p] || p) }).join(', ');
  var chave = usa + '|' + falta;
  if(vistos[chave]){ vistos[chave].push(l.rotulo); return }
  vistos[chave] = [l.rotulo]; vistos[chave].usa = usa; vistos[chave].falta = falta;
 });
 Object.keys(vistos).forEach(function(k){
  var v = vistos[k], nomes = v.map(_nomeNaTela).join(', ');
  h += '<span class="tec2 desc-l' + (v.falta ? ' nr-falta' : '') + '"><b>' + esc(nomes) + '</b> · '
     + (v.falta ? esc(_nomeNaTela('Falta no estudo: %s.').replace('%s', v.falta)) : esc(v.usa)) + '</span>';
 });
 (d.linhas || []).map(function(l){return l.erro || ''}).filter(function(x, n, t){return x && t.indexOf(x) === n}).forEach(function(x){
  h += '<span class="tec2 desc-l nr-falta" data-radai-frase>' + esc(x) + '</span>';
 });
 var outras = papeis.length ? _seriesDoEstudo(s) : [];
 if(!outras.length) return h;
 h += '<button type="button" class="mini" id="nrt_' + i + '" aria-expanded="' + !!e.trocando + '" onclick="abrirTroca(' + i + ')" data-radai-frase>trocar</button>';
 if(!e.trocando) return h;
 var opcoes = [{uid:s.uid, nome:_nomeNaTela('esta série')}].concat(outras.map(function(o){
  var q = SERIES.find(function(x){return x.uid === o.uid}) || {};
  return {uid:o.uid, nome:(q.desc || q.curto || o.uid.slice(-8)) + (q.cortes ? ' (' + q.cortes + ')' : '')};
 }));
 return h + '<span class="nr-troca">' + ['T1', 'T1c', 'T2', 'FLAIR'].filter(function(p){return papeis.includes(p)}).map(function(p){
  var nome = _nomeNaTela(NR_NOMES[p]);
  return '<label for="nrp_' + i + p + '">' + esc(nome) + '</label><select id="nrp_' + i + p + '" onchange="trocarSequencia(' + i + ',\\'' + p + '\\',this.value)" aria-label="'
   + esc(_nomeNaTela('Série para %s').replace('%s', nome)) + '"><option value="">' + esc(_nomeNaTela('Automática')) + '</option>'
   + opcoes.map(function(o){return '<option data-radai-t="1" value="' + esc(o.uid) + '"' + (trocas[p] === o.uid ? ' selected' : '') + '>' + esc(o.nome) + '</option>'}).join('') + '</select>';
 }).join('') + '</span>';
}
function abrirTroca(i){
 var e = escolhaDe(SERIES[i]);
 e.trocando = !e.trocando;
 _pintarSeq(i);
 var bt = el('nrt_' + i); if(bt) bt.focus({preventScroll:true});
}
function trocarSequencia(i, papel, uid){
 var e = escolhaDe(SERIES[i]), t = e.papeis || (e.papeis = {});
 // GUARDA: uma série não serve a duas sequências no mesmo pedido. Vale a última escolha.
 Object.keys(t).forEach(function(p){ if(t[p] === uid) delete t[p] });
 if(uid) t[papel] = uid; else delete t[papel];
 pedirSequencias(i);
}
function _pintarSeq(i){
 var cx = el('nrs_' + i), rf = el('rfz_' + i), s = SERIES[i];
 if(cx) uiHTML(cx, _seqHTML(i));
 if(rf && s) rf.hidden = !!_neuroLigadas(s, escolhaDe(s)).length;
}
function pedirSequencias(i){
 var s = SERIES[i]; if(!s) return;
 var k = chaveDe(s), ligadas = _neuroLigadas(s, escolhaDe(s)), pedido = ligadas.join() + '|' + _seriesDoEstudo(s).length + '|' + JSON.stringify(escolhaDe(s).papeis || {});
 if(!ligadas.length){ delete NR_CHAVE[k]; delete NR_SEQ[k]; _pintarSeq(i); return }
 if(NR_CHAVE[k] === pedido){ _pintarSeq(i); return }
 NR_CHAVE[k] = pedido;
 clearTimeout(NR_T[k]);
 NR_T[k] = setTimeout(function(){
  var j = _indiceDaChave(k); if(j < 0) return;
  fetch('/api/lote/neuro_sequencias', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({serie: payloadDaSerie(SERIES[j])})})
  .then(function(r){ return r.json() }).then(function(d){
   if(NR_CHAVE[k] !== pedido) return;
   NR_SEQ[k] = d;
   if(d.espera || d.erro) delete NR_CHAVE[k];
   if(d.espera) NR_T[k] = setTimeout(function(){ var n = _indiceDaChave(k); if(n >= 0) pedirSequencias(n) }, 4000);
   var n = _indiceDaChave(k); if(n >= 0) _pintarSeq(n);
  }).catch(function(){ delete NR_CHAVE[k] });
 }, 300);
}

function estudoDe(s){
 return String((s && (s.estudo || s.dir || s.pasta)) || '');
}
function gruposDeEstudo(){
 var grupos = [], porChave = {};
 SERIES.forEach(function(s, i){
  var k = estudoDe(s);
  if(!porChave[k]){ porChave[k] = {chave:k, ref:s, itens:[]}; grupos.push(porChave[k]) }
  porChave[k].itens.push(i);
 });
 return grupos;
}

var CICLOS = [], CICLO_ABERTO = {};
function linhasDoEstudo(itens){
 if(!itens.some(function(i){ return SERIES[i].ciclo_4d })) return itens.map(linhaDaSerie).join('');
 var soltas = [], ciclos = {}, ordem = [];
 itens.forEach(function(i){
  var k = SERIES[i].ciclo_4d;
  if(!k){ soltas.push(i); return }
  if(!ciclos[k]){ ciclos[k] = []; ordem.push(k) }
  ciclos[k].push(i);
 });
 function vez(i){ return SERIES[i].sugerida ? 0 : (SERIES[i].media_4d ? 2 : 1) }
 soltas.sort(function(a, b){ return vez(a) - vez(b) || a - b });
 return soltas.map(linhaDaSerie).join('') + ordem.map(function(k){
  var fases = ciclos[k].sort(function(a, b){ return SERIES[a].fase_4d - SERIES[b].fase_4d || a - b });
  if(fases.length < 3) return fases.map(linhaDaSerie).join('');
  CICLOS.push({chave: k, itens: fases});
  return linhaDoCiclo(CICLOS.length - 1) + fases.map(linhaDaSerie).join('');
 }).join('');
}
function linhaDoCiclo(k){
 var itens = CICLOS[k].itens, s = SERIES[itens[0]];
 var n = itens.map(function(i){ return Number(SERIES[i].cortes) || 0 });
 var a = Math.min.apply(null, n), b = Math.max.apply(null, n);
 return '<tr class="fase" id="ciclo_' + k + '"><td>' + (s.nome ? '<b>' + esc(s.nome) + '</b><br><span class="tec2">' + esc(s.pid) + '</span>' : esc(s.pid)) + '</td>'
  + '<td>' + esc(dataBr(s.date)) + (horaBr(s.hora) ? '<div class="tec2">' + esc(horaBr(s.hora)) + '</div>' : '') + '</td>' + celulaModalidade(s)
  + '<td>' + (a === b ? a : a + '–' + b) + '</td><td class="sub"><span class="tec2">'
  + (s.espessura_mm != null ? Number(s.espessura_mm).toFixed(2).replace('.', ',') + ' mm' : '—') + '</span></td>'
  + '<td colspan="5"><button type="button" class="ciclo-bt" onclick="ltAbrirCiclo(' + k + ')"><i aria-hidden="true">▸</i><span class="ciclo-t"></span></button>'
  + '<span class="ciclo-n"></span></td></tr>';
}
function _cicloAberto(k){
 var c = CICLOS[k], v = CICLO_ABERTO[c.chave];
 return v !== undefined ? v : !!FT.desc || c.itens.some(function(i){ return SERIES[i].sugerida });
}
function ltAbrirCiclo(k){
 CICLO_ABERTO[CICLOS[k].chave] = !_cicloAberto(k);
 ftEsconder();
}

// GUARDA: o filtro só esconde linha. Quem decide o que vai para a fila é o carrinho, e nada aqui mexe nele.
var FT = {}, FT_N = 0, FT_T = 0;
var FT_CAMPOS = {ft_pac: 'pac', ft_de: 'de', ft_ate: 'ate', ft_mod: 'mod', ft_desc: 'desc', ft_sit: 'sit'};
function _ftLimpo(t){ return String(t == null ? '' : t).normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase() }
function _ftTem(valor, pedacos){
 var v = _ftLimpo(valor);
 return pedacos.every(function(p){ return v.indexOf(p) >= 0 });
}
function situacoesDe(s){
 if(s.carregando) return ['Lendo os cortes da série…'];
 if(s.incompleta) return ['não pode ser selecionada'];
 var c = {processando: 'em processamento', retomavel: 'parou no meio', refazer: 'a refazer: marcador sem RTSTRUCT',
          concluida: 'já segmentada', incerta: 'não consegui listar esta pasta'}[s.situacao];
 if(!c) c = s.tem_rs ? 'já tem um RTSTRUCT na pasta' : 'livre';
 return s.situacao === 'concluida' && s.faltou && s.faltou.length ? [c, 'Parcial'] : [c];
}
function _ftModalidade(s){ return {CT: 'TC', MR: 'RM'}[modalidadeDe(s)] || '—' }
// GUARDA: fase de um 4D recolhido não está à vista; com filtro ligado, selecionar em bloco não a leva para a fila sem a pessoa ver.
function _aparece(s){ return !s._fora && !(s._recolhida && ftLigado()) }
function ftLigado(){ return !!(FT.pac || FT.de || FT.ate || FT.mod || FT.desc || FT.sit) }
function ftCalcular(){
 var on = ftLigado(), pac = _ftLimpo(FT.pac).split(/\\s+/), desc = _ftLimpo(FT.desc).split(/\\s+/);
 var de = String(FT.de || '').replace(/-/g, ''), ate = String(FT.ate || '').replace(/-/g, '');
 FT_N = 0;
 SERIES.forEach(function(s){
  var d = String(s.date || '').replace(/\\D/g, '').slice(0, 8);
  var passa = !on || (_ftTem((s.nome || '') + ' ' + (s.pid || ''), pac) && _ftTem(s.desc, desc)
   && (!FT.mod || _ftModalidade(s) === FT.mod) && (!FT.sit || situacoesDe(s).indexOf(FT.sit) >= 0)
   && (!de || (d && d >= de)) && (!ate || (d && d <= ate)));
  s._fora = !passa && !(FT.marcadas && FT.marcadas.has(chaveDe(s)));
  if(!s._fora) FT_N++;
 });
}
function _ftLista(id, todas, valores){
 var x = el(id), v = x.value;
 if(v && valores.indexOf(v) < 0) valores.push(v);
 valores.sort();
 if(x.dataset.v === valores.join('|')) return;
 x.dataset.v = valores.join('|');
 x.innerHTML = '<option value="" data-radai-frase>' + todas + '</option>' + valores.map(function(o){
  return '<option value="' + esc(o) + '" data-radai-frase>' + esc(o) + '</option>' }).join('');
 x.value = v;
}
function ftEsconder(){
 var on = ftLigado();
 el('ft_linha').hidden = !SERIES.length;
 SERIES.forEach(function(s){ s._recolhida = false });
 CICLOS.forEach(function(c, k){
  var tr = el('ciclo_' + k), aberto = _cicloAberto(k);
  var vis = c.itens.filter(function(i){ return !SERIES[i]._fora });
  var marcadas = c.itens.filter(function(i){ return noCarrinho(SERIES[i]) }).length;
  c.itens.forEach(function(i){ SERIES[i]._recolhida = !aberto });
  tr.hidden = !vis.length;
  tr.querySelector('.ciclo-bt').setAttribute('aria-expanded', String(aberto));
  uiTexto(tr.querySelector('.ciclo-t'), vis.length < c.itens.length
   ? uiMolde('4D respiratório: %s de %s fases', [vis.length, c.itens.length]) : uiMolde('4D respiratório: %s fases', [c.itens.length]));
  uiTexto(tr.querySelector('.ciclo-n'), marcadas ? uiMolde('%s selecionada(s)', [marcadas]) : '');
 });
 SERIES.forEach(function(s, i){
  ['linha_', 'perso_', 'prev_'].forEach(function(p){
   var tr = el(p + i); if(!tr) return;
   tr.hidden = !!(s._fora || s._recolhida);
  });
 });
 pintarCarrinho();
 if(!SERIES.length) return;
 el('ft_vazio').hidden = SERIES.some(function(s){ return !s._fora });
 _ftLista('ft_mod', 'Todas', Array.from(new Set(SERIES.map(_ftModalidade))));
 _ftLista('ft_sit', 'Todas', Array.from(new Set([].concat.apply([], SERIES.map(situacoesDe)))));
 Object.keys(FT_CAMPOS).forEach(function(id){ el(id).classList.toggle('usado', !!FT[FT_CAMPOS[id]]) });
 var de = dataBr(String(FT.de || '').replace(/-/g, '')), ate = dataBr(String(FT.ate || '').replace(/-/g, '')), bd = el('ft_data');
 bd.classList.toggle('usado', !!(FT.de || FT.ate));
 if(FT.de || FT.ate) bd.textContent = (FT.de ? de : '…') + '\\n' + (FT.ate ? ate : '…');
 else uiTexto(bd, 'Todas');
 uiTexto(el('ft_n'), on ? uiMolde('%s de %s séries', [FT_N, SERIES.length]) : uiMolde('%s série(s)', [SERIES.length]));
 el('ft_limpar').classList.toggle('sem', !on);
}
function ftAplicar(){ ftCalcular(); ftEsconder() }
function ftLimpar(foco){
 clearTimeout(FT_T); FT = {}; if(!foco) CICLO_ABERTO = {};
 Object.keys(FT_CAMPOS).forEach(function(id){ el(id).value = '' });
 ftAplicar();
 if(foco) el('ft_pac').focus();
}
function ftMostrarMarcadas(){
 FT.marcadas = new Set(SERIES.filter(function(s){ return s._fora && noCarrinho(s) }).map(chaveDe));
 ftAplicar();
}
function ftPeriodo(aberto){
 var bt = el('ft_data'), cx = el('ft_per');
 if(aberto === undefined) aberto = cx.hidden;
 cx.hidden = !aberto; bt.setAttribute('aria-expanded', String(aberto));
 if(aberto) el('ft_de').focus();
}
document.addEventListener('pointerdown', function(e){ if(!el('ft_per').hidden && !e.target.closest('.ft-cel')) ftPeriodo(false) });
el('ft_per').addEventListener('keydown', function(e){
 if(e.key === 'Escape'){ e.stopPropagation(); ftPeriodo(false); el('ft_data').focus() }
});
el('ft_per').addEventListener('focusout', function(e){ if(e.relatedTarget && !e.relatedTarget.closest('.ft-cel')) ftPeriodo(false) });
['input', 'change'].forEach(function(ev){
 el('ft_cx').addEventListener(ev, function(e){
  var k = FT_CAMPOS[e.target.id];
  if(!k || (FT[k] || '') === e.target.value) return;
  FT[k] = e.target.value; FT.marcadas = false;
  clearTimeout(FT_T);
  if(SERIES.length > 150) FT_T = setTimeout(ftAplicar, 140); else ftAplicar();
 });
});
// O que o Watcher já deixou pronto, em poucas palavras. O protocolo aparece com o nome dele.
var PASSOS_DO_WATCHER = {total: 'todas as estruturas', auto: 'AUTO', ossos: 'vértebras e costelas', mama_drenagens: 'Drenagens da mama', restante: 'demais estruturas',
 estudo: 'Estudo Anatômico'};
function _nomesDaPronta(p){
 var fr = window.radaiFrase || String, nomes = [];
 (p.prontas || []).forEach(function(c){
  var n = String(c).indexOf('achado') === 0 ? fr('achados')
        : PASSOS_DO_WATCHER[c] ? fr(PASSOS_DO_WATCHER[c]) : window.radaiNomeDoProtocolo ? radaiNomeDoProtocolo(c) : c;
  if(nomes.indexOf(n) < 0) nomes.push(n);
 });
 return nomes;
}
function _htmlDaPronta(s, i){
 var p = s.pronta, ha = p && (p.prontas || []).length; if(!ha && !(p && p.editadas)) return '';
 var nomes = _nomesDaPronta(p), curta = nomes.slice(0, 3).join(', ') + (nomes.length > 3 ? ' +' + (nomes.length - 3) : '');
 return '<div class="pronta-l">' + (ha ? '<span class="' + (s._do_zero ? 'editadas ignora' : '') + '" title="' + esc(nomes.join(', ')) + '">'
  + uiMolde('Pronta: %s', [esc(curta)]) + '</span>' : '')
  + (p.editadas ? '<span class="tec2 editadas' + (s._sem_corrigidas ? ' ignora' : '') + '">' + uiMolde('Editadas à mão: %s', [p.editadas]) + '</span>'
   + '<button type="button" class="mini so-codigo" aria-pressed="' + !!s._sem_corrigidas + '" onclick="alternarDaSerie(' + i + ',\\'_sem_corrigidas\\',\\'.so-codigo\\')"'
   + ' title="Entrega as estruturas com o contorno automático. As suas correções continuam guardadas." data-radai-frase>Usar o contorno automático</button>' : '')
  + (ha ? '<button type="button" class="mini do-zero" aria-pressed="' + !!s._do_zero + '" onclick="alternarDaSerie(' + i + ',\\'_do_zero\\',\\'.do-zero\\')"'
  + ' title="Ignora o que já está pronto e segmenta tudo de novo." data-radai-frase>Refazer do zero</button>' : '') + '</div>';
}
function alternarDaSerie(i, campo, botao){
 var s = SERIES[i]; if(!s) return;
 s[campo] = !s[campo];
 pintarTabela();
 var b = document.querySelector('#linha_' + i + ' ' + botao); if(b) b.focus({preventScroll: true});
}
function linhaDaSerie(i){
   var s = SERIES[i];
   if(!s) return '';
   if(s.carregando || s.incompleta) return '<tr id="linha_'+i+'" aria-busy="'+(s.carregando?'true':'false')+'"><td>'+esc(s.nome||s.pid||'')+'</td><td>'+esc(dataBr(s.date))+'</td>'
    +celulaModalidade(s)+'<td>'+esc(s.cortes)+'</td><td></td><td>'+esc(s.desc||'')+'</td><td class="serie"></td>'
    +'<td colspan="3"><span data-radai-frase>'+esc(s.recusa||'Lendo os cortes da série…')+'</span></td></tr>';
   var trava = (s.situacao==='processando');
   var feita = (s.situacao==='concluida');
   var retom = (s.situacao==='retomavel');
   var refaz = (s.situacao==='refazer');
   var incerta = (s.situacao==='incerta');
   var cor = trava?'var(--perigo,#E96A5C)'
      :((retom||refaz||incerta)?'var(--aviso,#E1B23B)'
      :(feita?'var(--success,#5BC57F)':(s.tem_rs?'var(--warn,#E1B23B)':'var(--text-dim,#72829b)')));
   function sit(glifo, frase, det){
    return (glifo ? '<span aria-hidden="true">'+glifo+'</span> ' : '')
     + '<span data-radai-frase>'+frase+'</span>'
     + (det ? ' · <span>'+esc(det)+'</span>' : '');
   }
   var txt = trava?sit('&#9210;','em processamento',s.detalhe)
      :(retom?sit('&#8635;','parou no meio',s.detalhe)
      :(refaz?sit('&#8635;','a refazer: marcador sem RTSTRUCT','')
      :(feita?sit('&#10003;','já segmentada',s.detalhe)
      :(incerta?sit('&#9888;','não consegui listar esta pasta','')
      :(s.tem_rs?sit('&#9888;','já tem um RTSTRUCT na pasta'):sit('','livre'))))));
   if(feita && s.faltou && s.faltou.length){
    var fr = window.radaiFrase || function(t){ return t; };
    var ftx = fr('Faltou nesta série: %s').replace('%s', s.faltou.join(', ').replace(/\\([^)]+\\)/g, function(p){return fr(p)}));
    txt += ' <span class="sit-parcial" data-radai-frase title="' + esc(ftx)
      + '">Parcial</span><br><span class="tec2 sit-faltou">' + esc(ftx) + '</span>';
   }
   if(feita && s.pos){
    if(s.pos.receita_mudou) txt += '<br><span class="tec2" data-radai-frase>'
      + 'a receita do pós-processamento mudou desde a entrega</span>';
    // GUARDA: o NEURO RT não guarda o que a rede deu. Com tarefa dele ligada, só a série inteira refaz o arquivo.
    if(s.pos.refazivel) txt += '<br><button class="mini" type="button" id="rfz_'+i+'" '+(_neuroLigadas(s, escolhaDe(s)).length ? 'hidden ' : '')
      + 'onclick="refazerPos('+i+')" data-radai-frase>'
      + 'Refazer só o pós-processamento</button>';
   }
   txt += _htmlDaPronta(s, i);
   var lau = s.espessura_laudo || {};
   var marca = (lau.nivel === 'acima' || lau.nivel === 'muito_acima')
             ? ' <span class="tec2" style="opacity:.75">&#9432;</span>' : '';
   var tec = '<span class="tec2"'
           + (lau.frase ? ' title="' + esc(lau.frase.split('**').join(''))
                        + (lau.fonte ? ' — ' + esc(lau.fonte) : '') + '"' : '')
           + '>'
           + (s.espessura_mm!=null? Number(s.espessura_mm).toFixed(2).replace('.',',')+' mm':'—')
           + (s.kernel? ' · '+esc(s.kernel):'') + marca + '</span>';
   var motivo = !s.porque_sugerida ? '' : '<span class="ui-ajuda" tabindex="0" aria-label="ajuda">?<span class="ui-balao">'
      + String(s.porque_sugerida).split('; ').map(function(f){ return '<p data-radai-frase>'+esc(f)+'</p>' }).join('')+'</span></span>';
   var pq = (s.axial===false && modalidadeDe(s)!=='MR')
      ? '<span class="tec2 desc-l" style="color:var(--text-dim,#72829b)" data-radai-frase title="reconstrução coronal ou sagital, não a série axial da aquisição">reconstrução coronal ou sagital, não a série axial da aquisição</span>'
      : (s.sugerida?'<span class="rec-l"><span class="sub desc-l" style="color:var(--success,#5BC57F)" data-radai-frase title="melhor reconstrução deste exame">melhor reconstrução deste exame</span>'+motivo+'</span>'
          +(s.porque_sugerida?'<span class="tec2 desc-l" style="color:var(--text-dim,#72829b)">'
            +String(s.porque_sugerida).split('; ').map(function(f){
               return '<span data-radai-frase title="'+esc(f)+'">'+esc(f)+'</span>' }).join('; ')
            +'</span>':'')
        : (s.media_4d ? '<span class="tec2 desc-l" data-radai-frase>média das fases do 4D</span>' : ''));
   var dentro = !!INCL[i];
   var bt = trava
     ? '<button class="mini" disabled title="outra estação está com esta série">travada</button>'
     : '<button class="mini'+(dentro?' dentro':'')+'" onclick="alternar('+i+')">'
       +(dentro?'<span aria-hidden="true">&#10003;</span> <span data-radai-frase>selecionada</span>'
               :'selecionar para processar')+'</button>';
   var ver = s.tem_rs
     ? '<button class="mini" onclick="verNoPasso4('+i+')">ver contornos</button>'
     : '<button class="mini" id="vi_'+i+'" onclick="verNoPasso4('+i+')">'
       +(PREV_ABERTA[chaveDe(s)] ? 'fechar visualizador' : 'ver imagens')
       +'</button>';
   var classes = [dentro?'linhaon':'', s.sugerida?'recom':(s.ciclo_4d?'fase':'')].filter(Boolean).join(' ');
   return '<tr id="linha_'+i+'"'+(classes?' class="'+classes+'"':'')+'>'
    +'<td>'+(s.nome? ('<b>'+esc(s.nome)+'</b><br><span class="tec2">'
                      +esc(s.pid)+'</span>') : esc(s.pid))+'</td>'
    +'<td>'+esc(dataBr(s.date))
      + (horaBr(s.hora) ? ('<div class="tec2">'+esc(horaBr(s.hora))+'</div>')
                        : '')
      +'</td>'+celulaModalidade(s)
    +'<td>'+esc(s.cortes)+'</td>'
    +'<td class="sub">'+tec+'</td>'
    +'<td class="desc"><div class="desc-cx"><span class="desc-t" data-radai-t="1" title="'
      +esc(s.desc)+'">'+esc(s.desc)+'</span>'+pq+'<span class="nr-seq" id="nrs_'+i+'">'+_seqHTML(i)+'</span></div></td><td class="serie">'+celulaSerie(i)+'</td>'
    +'<td style="color:'+cor+'">'+txt+'</td>'
    +'<td class="acoes"><span class="acoes-bts">'+bt+ver+'</span></td>'
    +'<td class="modo">'+celulaModo(i)+'</td></tr>';
}

function celulaSerie(i){
 var s = SERIES[i]; if(!s) return '';
 if(!s.b) return '<span class="tec2">' + esc(s.curto || '') + '</span>';
 return '<button type="button" class="mini-serie" data-mini-i="' + i + '"'
  + ' title="duplo clique abre a série" aria-label="duplo clique abre a série">'
  + '<img loading="lazy" decoding="async" alt="" draggable="false"'
  + ' data-mini-src="/api/lote/miniatura?b=' + encodeURIComponent(s.b) + '"></button>';
}
document.addEventListener('error', function(ev){
 var t = ev.target;
 if(t && t.tagName === 'IMG' && t.parentNode && t.parentNode.classList
    && t.parentNode.classList.contains('mini-serie')) t.parentNode.classList.add('sem');
}, true);
function _janelasDoVisor(s){
 return modalidadeDe(s) === 'MR'
  ? [{chave:'auto', rotulo:'automática'}]
  : [{chave:'mediastino', rotulo:'mediastino'}, {chave:'pulmao', rotulo:'pulmão'},
     {chave:'osso', rotulo:'osso'}];
}
function abrirVisorDaSerie(i, origem){
 var s = SERIES[i]; if(!s || s.carregando || !s.b || !window.uiVisor) return null;
 var jan = _janelasDoVisor(s), m = modalidadeDe(s);
 var esp = (s.espessura_mm != null)
   ? Number(s.espessura_mm).toFixed(2).replace('.', ',') + ' mm' : '';
 var cab = [['Paciente', s.nome || ''], ['ID', s.pid || ''],
  ['Data', (dataBr(s.date) + ' ' + horaBr(s.hora)).trim()],
  ['Modalidade', m === 'MR' ? 'RM' : (m === 'CT' ? 'TC' : '—')],
  ['Descrição', s.desc || ''], ['Cortes', String(s.cortes || '')],
  ['Espessura', esp], ['Kernel', s.kernel || ''],
  ['Série', s.numero != null ? String(s.numero) : (s.curto || '')]]
  .filter(function(p){ return p[1] !== '' });
 var v = window.uiVisor({
  titulo: s.desc || 'Série', total: Number(s.cortes) || 1,
  janelas: jan, janela: jan[0].chave, cabecalho: cab, origem: origem,
  carregando: 'abrindo a série…', cranial: s.cranial,
  src: function(k, j){
   return '/api/lote/corte?b=' + encodeURIComponent(s.b) + '&corte=' + k
     + '&janela=' + encodeURIComponent(j);
  }});
 if(s.cranial == null && v && v.definirSentido){
  fetch('/api/lote/sentido', {method: 'POST',
    headers: {'Content-Type': 'application/json'}, body: JSON.stringify({b: s.b})})
   .then(function(r){ return r.json() })
   .then(function(d){
    if(!d || (d.cranial !== 1 && d.cranial !== -1)) return;
    s.cranial = d.cranial; v.definirSentido(d.cranial);
   })
   .catch(function(){});
 }
 return v;
}
document.addEventListener('dblclick', function(ev){
 var b = ev.target && ev.target.closest ? ev.target.closest('.mini-serie') : null;
 if(!b) return;
 ev.preventDefault();
 abrirVisorDaSerie(parseInt(b.getAttribute('data-mini-i'), 10), b);
});
document.addEventListener('keydown', function(ev){
 if(ev.key !== 'Enter') return;
 var b = ev.target && ev.target.closest ? ev.target.closest('.mini-serie') : null;
 if(!b || b !== ev.target) return;
 ev.preventDefault();
 abrirVisorDaSerie(parseInt(b.getAttribute('data-mini-i'), 10), b);
});

function alternar(i){
 var s = SERIES[i]; if(!s || s.carregando || s.b === null || s.bilhete === null) return;
 VISTAS[chaveDe(s)]=true;
 porNoCarrinho(s, !noCarrinho(s));
 sincronizarIncl(); pintarTabela() }

// GUARDA: marcar e esvaziar mexem so nas series desta lista; esvaziar o que veio de outra pasta seria apagar escolha que a tela nao mostra.
function marcar(v){
 var n = 0, fases = 0;
 SERIES.forEach(function(s){
   if(s.situacao !== 'processando' && !s.carregando && s.b !== null && s.bilhete !== null && !s._fora){
    if(v && !_aparece(s)){ fases++; return }
    VISTAS[chaveDe(s)]=true; porNoCarrinho(s, !!v); n++;
   }
 });
 sincronizarIncl(); pintarTabela();
 if(v && ftLigado()){
  cartMsg(esc(uiMolde('%s série(s) selecionada(s): só as que aparecem com o filtro.', [n]))
   + (fases ? ' ' + esc(uiMolde('%s fase(s) do 4D recolhido ficaram de fora: abra a linha do 4D para selecioná-las.', [fases])) : ''), true);
  CART_CONTOU = true;
 }
}

function incluidas(){ return carrinhoLista() }

function alvoDaSubstituicao(s){
 var id = [s.nome, s.pid ? 'ID ' + s.pid : '', s.desc, s.uid || s.curto].filter(Boolean);
 return id.join(' · ');
}
function rodar(){
 if(ENVIANDO_PARA_FILA) return;
 var sel=incluidas(), versao = LT_LISTA;
 if(sel.some(function(s){return !!s.busca_do_lote})){
  cartMsg(uiMolde('Lendo os cortes da série…',[]),false); return;
 }
 if(!sel.length){
  cartMsg('<span data-radai-frase>Inclua pelo menos uma série na tabela acima.</span>', false);
  uiTremer(el('btrodar'));
  return }

 if(sel.some(_faltaMarcarAchado)){
  cartMsg('<span data-radai-frase>Marque pelo menos uma tarefa em Achados de volumes de interesse.</span>', false);
  uiTremer(el('btrodar'));
  return }

 var refeitas=sel.filter(function(s){
   return s.situacao==='concluida' || s.tem_rs
       || (s.radai_na_pasta && s.radai_na_pasta.length)});
 if(refeitas.length){
  var nArq=refeitas.reduce(function(a,s){
    return a + ((s.radai_na_pasta||[]).length)}, 0);
  var lista=refeitas.map(function(s){
    return '  · '+alvoDaSubstituicao(s)
         +((s.radai_na_pasta&&s.radai_na_pasta.length)
           ? ('  ('+s.radai_na_pasta.length+' arquivo(s))') : '')}).join('\\n');
  perguntar({
   fala: 'lote.refazer_series', sim: 'substituir', itens: refeitas.map(alvoDaSubstituicao),
   valores: {n: refeitas.length, arquivos: nArq || (window.radaiFrase ? radaiFrase('a entrega anterior') : 'a entrega anterior')},
   titulo: 'Séries já segmentadas',
   corpo: refeitas.length+' das series marcadas JA FORAM SEGMENTADAS:\\n\\n'+lista
    +'\\n\\nRodar de novo leva o mesmo tempo da primeira vez, e vai APAGAR '
    +(nArq?(nArq+' arquivo(s) RadAI da pasta delas'):'a entrega anterior')
    +' para gravar a nova no lugar.\\n\\nO exame e o que nao e nosso nao sao '
    +'tocados.',
   ok: 'Substituir', perigo: true,
   aoSim: function(){ if(versao === LT_LISTA) mandarParaAFila(sel, refeitas) }
  });
  return;
 }
 mandarParaAFila(sel);
}

var CAMPOS_DA_ESCOLHA = ['estudos', 'tasks_extra', 'motores_extra', 'modo',
                         'protocolos', 'protocolos_3d', 'tasks', 'comparacao',
                         'oar_fora', 'vertebras_alvo', 'vertebras_so_marcadas', 'so_achados', 'pelve_c19', 'mama_drenagens', 'neuro_series', 'neuro_papeis', 'acabamento', 'esforco', 'anatomia_geral_full', 'tasks_marcadas', 'protocolo_proprio', 'achado_declarado', 'personalizado_derivado', 'origem_personalizada'];
function chavesDeFabrica(s, e, d){
 var ids = protocolosLigados(s, e), semExtras = d.protocolos_sem_extras_de_tronco || [];
 if(ids.length && !protocolos3dLigados(s,e).length && ids.every(function(id){return semExtras.includes(id)})) return [];
 return d.ligadas_de_fabrica || [];
}
function tasksDeFabrica(s, e){
 var d = _opcDaSerie(s) || {};
 if(e.pp || protocolos3dLigados(s,e).length) return [];
 if(e.livre) return Array.isArray(e.herdadas) ? e.herdadas : [];
 var pedidas = {};
 (d.protocolos || []).forEach(function(p){
  if(e.prot[p.cod]) (p.tasks || []).forEach(function(t){pedidas[t] = true});
 });
 return chavesDeFabrica(s, e, d).filter(function(t){
  return !pedidas[t] && e.mao[t] === undefined && !(s.tasks && t in s.tasks);
 });
}
function payloadDaSerie(s){
 var d = {};
 for(var c in s){
  if(Object.prototype.hasOwnProperty.call(s, c) && c.charAt(0) !== '_') d[c] = s[c];
 }
 CAMPOS_DA_ESCOLHA.forEach(function(k){ delete d[k] });
 delete d.substituir; delete d.pronta; delete d.do_zero; delete d.sem_corrigidas;
 if(s._do_zero) d.do_zero = true;
 if(s._sem_corrigidas) d.sem_corrigidas = true;
 var e = escolhaDe(s);
 d.modo = modoDe(s);
 if(d.modo==='perso' && modalidadeDe(s)==='CT' && e.esforco_manual) d.esforco=e.esforco;
 if(d.modo === 'perso' && _opcDaSerie(s)){
  d.protocolos = protocolosLigados(s, e);
  d.protocolos_3d = protocolos3dLigados(s, e);
  d.tasks = chavesFinais(s, e);
  if(e.achados) d.so_achados = true;
  else if(e.livre){
   d.personalizado_derivado = true;
   d.origem_personalizada = e.origem_personalizada || {};
  }
  d.anatomia_geral_full = !!e.anatomia_geral_full;
  d.tasks_marcadas = Object.keys(e.marcadas).filter(function(t){return e.marcadas[t] && d.tasks[t] === 1});
  // O servidor resolve as chaves de fábrica ausentes. A escolha individual continua explícita.
  tasksDeFabrica(s,e).forEach(function(t){if(d.tasks[t] === 1) delete d.tasks[t]});
  d.comparacao = comparacaoDe(s, e);
  // O servidor aplica os destinos do protocolo tanto à prévia quanto ao STUDY.
  var fora = e.oar_fora || {};
  d.oar_fora = Object.keys(fora).filter(function(k){return fora[k]});
  var alvo = vertebrasDaSerie(s, e);
  if(alvo.length && !_vertebrasGuardadas(s, e).length){
   d.vertebras_alvo = alvo.map(function(v){return v + (_soCorpo(s, e, v) ? ':corpo' : '')});
   if(e.livre || e.pp) d.vertebras_so_marcadas = true;
  }
  if(_neuroLigadas(s, e).length){
   d.neuro_series = _seriesDoEstudo(s);
   if(Object.keys(e.papeis || {}).length) d.neuro_papeis = Object.assign({}, e.papeis);
   if(e.base_opcional && e.base_ligada) d.tasks[_opcDaSerie(s).base_item.task] = 1;
  }
  if(_somaMudou(s, e)) d.pelve_c19 = {somar: _pecasDaSerie(s, e).filter(function(q){return _pecaLigada(e, q)}).map(function(q){return q.cod})};
  var pp = _ppDaSerie(s, e);
  if(pp) d.protocolo_proprio = pp.id;
  var drenagens = _drenagensDaMama(s, e);
  if(drenagens.length) d.mama_drenagens = drenagens;
 }
 return d;
}

function _abrirAFila(){
 if(typeof radaiTfAbrirAba === 'function') radaiTfAbrirAba('fila');
 else if(window.uiDireita) window.uiDireita('0');
}
function refazerPos(i){
 var s = SERIES[i], versao = LT_LISTA; if(!s) return;
 perguntar({
  fala: 'lote.refazer_acabamento', sim: 'substituir', itens: [alvoDaSubstituicao(s)],
  titulo: 'Refazer só o pós-processamento',
  corpo: alvoDaSubstituicao(s)+'\\n\\nO RTSTRUCT entregue desta série será substituído por um novo, refeito do cache desta estação, sem inferência. O exame não é tocado.',
  ok: 'Substituir', perigo: true,
  aoSim: function(){ if(versao === LT_LISTA) _refazerPosJa(s) }
 });
}
function _refazerPosJa(s){
 fetch('/api/lote/refazer_pos',{method:'POST',
   headers:{'Content-Type':'application/json'},
   body:JSON.stringify({series:[payloadDaSerie(s)]})})
 .then(function(r){return r.json()}).then(function(d){
  if(!d.ok){ cartMsg(esc('ERRO: '+(d.erro||'')), false); return }
  if(typeof radaiFilaPintar === 'function') radaiFilaPintar(d);
  _abrirAFila();
 }).catch(function(e){ cartMsg(esc('ERRO: '+e), false) });
}
function _achadosAPedir(sel){
 var itens = [];
 sel.forEach(function(s){
  var pp = _ppDosAchados(s);
  var t = pp && pp.tem_achado ? (pp.nome + ' · ' + (pp.achados || []).join(', ')) : '';
  if(t && itens.indexOf(t) < 0) itens.push(t);
 });
 return itens;
}
function _pedirADeclaracao(itens, aoSim){
 perguntar({fala: 'lote.declarar_achado', sim: 'declarar', itens: itens,
  titulo: 'Detecção (ACHADO) no protocolo próprio', ok: 'Declarar e enviar à fila',
  html: '<div class="tk-b"><p data-radai-frase>A detecção (ACHADO) roda só por ato declarado, e se declara de novo a cada envio à fila. O resultado sai no arquivo próprio.</p>'
   + _chipsHTML(itens) + '</div>',
  aoSim: aoSim});
}
function mandarParaAFila(sel, refazer, declarado){
 sel = (sel || []).filter(function(s){ return !s.carregando && s.b !== null && s.bilhete !== null });
 if(!sel.length || ENVIANDO_PARA_FILA) return;
 var itens = declarado ? [] : _achadosAPedir(sel);
 if(itens.length){
  var versao = LT_LISTA;
  _pedirADeclaracao(itens, function(){ if(versao === LT_LISTA) mandarParaAFila(sel, refazer, true) });
  return;
 }
 var series = sel.map(payloadDaSerie);
 if(refazer) series.forEach(function(d, k){
   if(refazer.indexOf(sel[k]) >= 0) d.substituir = true });
 if(declarado) series.forEach(function(d, k){
   var pp = _ppDosAchados(sel[k]);
   if(pp && pp.tem_achado) d.achado_declarado = true });
 ENVIANDO_PARA_FILA = true;
 pintarCarrinho();
 fetch('/api/lote/enfileirar',{method:'POST',
   headers:{'Content-Type':'application/json'},
   body:JSON.stringify({series:series, incluir_vista:null})})
 .then(function(r){return r.json()}).then(function(d){
  if(!d.ok){ cartMsg(esc('ERRO: '+(d.erro||'')), false); return }
  if(typeof radaiFilaPintar === 'function') radaiFilaPintar(d);
  _abrirAFila();
  if(window.radaiFala && !(d.lote||{}).rodando && !Number((d.resumo||{}).rodando||0)) radaiFala.dizer('lote.fila_parada');
  sel.forEach(function(s){porNoCarrinho(s, false)});
  marcarEnviadas(sel);
  guardarRascunhoLote();
  sincronizarIncl(); pintarTabela();
  var h = '<b>' + (d.enfileiradas||0) + '</b> <span data-radai-frase>enviada(s) para a fila</span>';
  if(d.atualizadas) h += ' · <b>' + d.atualizadas + '</b> <span data-radai-frase>já esperava(m) na fila, e a escolha foi atualizada</span>';
  if(d.repetidas) h += ' · <b>' + d.repetidas + '</b> <span data-radai-frase>já estava(m) na fila</span>';
  cartMsg(h, true);
 }).catch(function(e){
  cartMsg(esc('ERRO: '+e), false);
 }).finally(function(){ ENVIANDO_PARA_FILA = false; pintarCarrinho() });
}

var PREV_ABERTA = {};
function _rotuloVer(i, aberto){
 var b = el('vi_'+i);
 if(b) uiTexto(b, aberto ? 'fechar visualizador' : 'ver imagens');
 try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){}
}
function _linhaPrevia(i){
 var cx = el('prev_'+i);
 if(cx) return cx;
 cx = document.createElement('tr');
 cx.id = 'prev_'+i;
 cx.innerHTML = '<td colspan="10" class="prev-cx"></td>';
 var depois = el('perso_'+i) || el('linha_'+i);
 if(!depois || !depois.parentNode) return null;
 depois.parentNode.insertBefore(cx, depois.nextSibling);
 return cx;
}
function _serieDoVisor(s){
 return {pasta: s.pasta, zip: s.zip || '', uid: s.uid};
}
function _reporPrevias(){
 for(var i = 0; i < SERIES.length; i++){
  var k = chaveDe(SERIES[i]);
  if(!PREV_ABERTA[k]) continue;
  var cx = _linhaPrevia(i); if(!cx) continue;
  umEixoNaCelula(cx.querySelector('td'), k, _serieDoVisor(SERIES[i]));
 }
 umEixoVarrer();
}
function verNoPasso4(i){
 var s = SERIES[i]; if(!s || s.carregando || s.b === null || s.bilhete === null) return;
 if(s.tem_rs){
  try{
   sessionStorage.setItem('radai_ver_pasta', s.pasta || el('pasta').value || '');
   sessionStorage.setItem('radai_ver_uid', s.uid || '');
  }catch(e){}
  location.href = '/ver';
  return;
 }
 var k = chaveDe(s);
 if(PREV_ABERTA[k]){                       // segundo clique fecha
  delete PREV_ABERTA[k];
  umEixoSoltar(k);
  var velha = el('prev_'+i);
  if(velha && velha.parentNode) velha.parentNode.removeChild(velha);
  _rotuloVer(i, false);
  return;
 }
 PREV_ABERTA[k] = true;
 var cx = _linhaPrevia(i);
 if(!cx){ delete PREV_ABERTA[k]; return }
 _rotuloVer(i, true);
 umEixoNaCelula(cx.querySelector('td'), k, _serieDoVisor(s));
}

(function(){
 try{
  var p = sessionStorage.getItem('radai_lote_pasta');
  if(!p) return;
  var campo = el('pasta');
  if(!campo || campo.value) return;   // já preenchida: não atropela
  campo.value = p;
  LT_CHEGOU_COM_SERIES = true;
  if(new URLSearchParams(location.search).get('ficha')) return;
  // Restore the path. Discovery starts when the operator requests it.
 }catch(e){}
})();

if(window.uiPopupSerie)
 uiPopupSerie('cx1', {sozinho: function(){ return !LT_CHEGOU_COM_SERIES }});
document.addEventListener('DOMContentLoaded',function(){carregarComumLote();});
['cx2'].forEach(function(id){
 var c = el(id); if(c) c.classList.add('fechado');
});

fetch('/api/lote/favorita',{method:'POST',
 headers:{'Content-Type':'application/json'},body:'{}'})
.then(function(r){return r.json()}).then(function(d){
 FP_FAV = d.favorita || '';
 var campo = el('pasta');
 if(FP_FAV && campo && !campo.value){
  campo.value = FP_FAV;
 }
}).catch(function(){});

(function(){
 var f = null, versao = LT_LISTA;
 try{ f = new URLSearchParams(location.search).get('ficha') }catch(e){}
 if(!f) return;
 LT_CHEGOU_COM_SERIES = true;
 fetch('/api/lote/selecao/abrir', {method:'POST', headers:{'Content-Type':'application/json'},
   body: JSON.stringify({ficha: f})})
 .then(function(r){ return r.json() }).then(function(d){
  if(versao !== LT_LISTA) return;
  var L = (d && d.series) || [];
  if(!(d && d.ok) || !L.length){
   ltEscolha();
   msg((d && d.erro) || 'a seleção não está mais disponível — escolha as séries de novo no DicomBridge', false);
   return;
  }
  SERIES = L; window.PASTA_VARRIDA = d.pasta || '';
  SERIES.forEach(function(s){
   VISTAS[chaveDe(s)] = true;
   if(s.situacao !== 'processando') porNoCarrinho(s, true);
  });
  sincronizarIncl(); pintarTabela(); _tituloDoPasso2(true);
  _achouNaTela('', '');
  if(window.uiPopupSerie) uiPopupSerie('cx1').fechar();
  psAbrir('cx2', true);
  if(d.aviso) cartMsg('<span data-radai-frase>' + esc(d.aviso) + '</span>', false);
 }).catch(function(e){ if(versao === LT_LISTA){ ltEscolha(); msg('ERRO: ' + e, false) } });
})();

var FP_FAV = '';
function ltProcurar(bt){
 if(!window.uiExplorador){ msg('não consegui abrir o seletor de pastas', false); return }
 window.uiExplorador({titulo: 'Escolher a pasta', origem: bt || el('lt_procurar'),
  inicial: ((el('pasta') || {}).value || FP_FAV || '').trim(),
  filtroDias:el('cx1_dias'), diasPadrao:3,
  aoUsar: function(c,referencia){
   if(!c) return;
   el('pasta').value = c;
   varrer({referencia:referencia});
  }});
}

var OPC={};
var MODALIDADES=['CT','MR'];
var MODO_DE_FABRICA='auto';
var MODOS_RESERVA=[{cod:'auto', rotulo:'AUTO'},
                   {cod:'perso', rotulo:'PERSONALIZADO'}];

function carregarOpcoes(){
 MODALIDADES.forEach(function(m){
  fetch('/api/lote/opcoes?modalidade='+encodeURIComponent(m))
  .then(function(r){return r.json()}).then(function(d){
   if(d.erro){
    cartMsg(esc('Nao consegui montar as opcoes: '+d.erro), false);
    return}
   OPC[m]=d;
   if(m==='CT' && window.radaiEsforcoPreferido) window.radaiEsforcoPreferido(d.esforco);
   if(d.modo_de_fabrica) MODO_DE_FABRICA = d.modo_de_fabrica;
   pintarTabela();
  }).catch(function(e){
   cartMsg(esc('Nao consegui falar com o servidor ('+e+').'), false);
  });
 });
}

var ESCOLHA = {};
var LT_RASCUNHO = null;
var LT_PROTOCOLO_PEDIDO = new URLSearchParams(location.search).get('protocolo_3d');
var LT_ACHADO_PEDIDO = new URLSearchParams(location.search).get('achados') || '', LT_ACHADO_VISTO = {};
if(LT_ACHADO_PEDIDO) history.replaceState(null, '', location.pathname);
var LT_PROTOCOLO_3D = ['anatomia_toracica','anatomia_geral'].includes(LT_PROTOCOLO_PEDIDO) ? LT_PROTOCOLO_PEDIDO : '';
function guardarRascunhoLote(){
 try{sessionStorage.setItem('radai_lote_rascunho_v814',JSON.stringify({
  pasta:el('pasta').value,dias:window.uiDias?uiDias('cx1_dias'):7,
  escolhas:ESCOLHA,selecionadas:carrinhoLista().map(function(s){return {pasta:s.pasta,uid:s.uid,chave:chaveDe(s)}}),scroll:window.scrollY}));}catch(e){}
}
window.addEventListener('pagehide',guardarRascunhoLote);
window.addEventListener('pagehide',_ltSoltarPixels);
try{var draft=JSON.parse(sessionStorage.getItem('radai_lote_rascunho_v814')||'null');
 if(draft&&draft.pasta){LT_RASCUNHO=draft;el('pasta').value=draft.pasta;
  if(window.uiDias)uiDias('cx1_dias',draft.dias);}}
catch(e){}
if(LT_ACHADO_PEDIDO){setTimeout(function(){msg('Selecione as séries. Elas abrem em Protocolos de achados, com a tarefa à vista.',true)},0);}
function _abrirNosAchados(){
 // Vale uma vez por série: depois disso a escolha é da pessoa.
 if(!LT_ACHADO_PEDIDO) return;
 var mostrar = -1;
 SERIES.forEach(function(s, i){
  var d = _opcDaSerie(s), k = chaveDe(s);
  if(!INCL[i] || !d || LT_ACHADO_VISTO[k]) return;
  if(!(d.tasks || []).some(function(t){return t.task === LT_ACHADO_PEDIDO})) return;
  LT_ACHADO_VISTO[k] = true;
  var e = escolhaDe(s); e.modo = 'perso'; ligarAchados(s, e, true);
  if(mostrar < 0) mostrar = i;
 });
 if(mostrar >= 0) setTimeout(function(){
  var tr = el('perso_' + mostrar), linha = tr && tr.querySelector('[data-ln-task="' + CSS.escape(LT_ACHADO_PEDIDO) + '"]');
  if(!linha) return;
  linha.scrollIntoView({block:'center'});
  var ck = linha.querySelector('input'); if(ck) ck.focus({preventScroll:true});
 }, 60);
}
if(LT_PROTOCOLO_3D){setTimeout(function(){msg(LT_PROTOCOLO_3D==='anatomia_geral' ? 'Selecione as séries para preparar Anatomia Geral. Confira as escolhas e adicione à fila quando desejar.' : 'Selecione as séries para preparar Anatomia Torácica. Confira as escolhas e adicione à fila quando desejar.',true)},0);}
function escolhaDe(s){
 var k = chaveDe(s || {});
 if(!ESCOLHA[k]) ESCOLHA[k] = {modo:'', prot:{}, p3d:{}, mao:{}, comp:{}, oar_fora:{},
                               livre:false, pp:''};
 var e = ESCOLHA[k];
 if(!e.p3d) e.p3d = {};
 if(e.p3d.anatomia_geral || e.p3d.anatomia_geral_rm){
  e.anatomia_geral_full = true;
  delete e.p3d.anatomia_geral; delete e.p3d.anatomia_geral_rm;
 }
 if(!e.marcadas) e.marcadas = {};
 if(!e.complementos) e.complementos = {};
 if(e.modo === 'fast') e.modo = 'auto';
 return ESCOLHA[k];
}
function _ehAchado(t){ return !!(t.achado || t.alerta_anatomico) }
function _faltaMarcarAchado(s){
 var e = escolhaDe(s), on = modoDe(s) === 'perso' && e.achados ? tasksLigadas(s, e) : null;
 return !!on && !((_opcDaSerie(s) || {}).tasks || []).some(function(t){return _ehAchado(t) && on[t.task]});
}
// GUARDA: a escolha anterior vai inteira para `antes`, e desligar a devolve como estava. Só o modo da série não volta.
function ligarAchados(s, e, ligar){
 if(!!e.achados === !!ligar) return;
 var antes = ligar ? JSON.parse(JSON.stringify(e)) : e.antes, modo = e.modo;
 Object.keys(e).forEach(function(k){ delete e[k] });
 if(!ligar){ Object.assign(e, antes, {modo:modo}); return }
 Object.assign(e, {modo:modo, prot:{}, p3d:{}, mao:{}, comp:{}, oar_fora:{}, livre:true, pp:'', marcadas:{}, complementos:{},
  herdadas:[], achados:true, antes:antes, esforco:antes.esforco, esforco_manual:antes.esforco_manual});
 ((_opcDaSerie(s) || {}).tasks || []).forEach(function(t){ if(t.complemento) e.complementos[t.task] = false; else e.mao[t.task] = 0 });
}
function _ppsDaSerie(s){ return (_opcDaSerie(s) || {}).protocolos_proprios || [] }
function _ppDaSerie(s, e){
 var id = (e || escolhaDe(s)).pp, achou = null;
 if(!id) return null;
 _ppsDaSerie(s).forEach(function(p){ if(p.id === id) achou = p });
 return achou;
}
function _ppDosAchados(s){
 var e = escolhaDe(s);
 if(!e.livre) return _ppDaSerie(s,e);
 var origem = e.origem_personalizada || {}, p = _ppDaSerie(s,{pp:origem.protocolo_proprio});
 return p && (p.achados || []).some(function(t){return e.mao[t] === 1}) ? p : null;
}
// GUARDA: as tasks que as estruturas do protocolo proprio exigem ficam ligadas e travadas, o nodulo pulmonar inclusive; a deteccao que pede declaracao vem em `achados` e so entra no envio.
function _travadasPeloPp(s, e){
 var pp = _ppDaSerie(s, e), por = _porTask(_opcDaSerie(s) || {}), fora = {};
 if(!pp || e.livre) return fora;
 (pp.tasks || []).concat(pp.motores || []).forEach(function(t){
  if(por[t] && por[t].permitida !== false) fora[t] = 1;
 });
 return fora;
}
function _protocoloDasVertebras(s){
 return ((_opcDaSerie(s) || {}).protocolos || []).find(function(p){return p.expande === 'vertebras'});
}
function _ppDeBase(s, e){
 return _ppDaSerie(s, e.livre ? {pp:(e.origem_personalizada || {}).protocolo_proprio} : e);
}
function _escolheVertebras(s, e){
 var p = _protocoloDasVertebras(s);
 if(!p) return false;
 if(e.prot[p.cod]) return true;
 if(!e.livre && !e.pp) return false;
 var on = tasksLigadas(s, e), mapa = p.cod === 'coluna_rm' ? 'vertebrae_mr' : 'vertebrae_body';
 if(on[mapa]) return true;
 if(mapa === 'vertebrae_mr') return false;
 return ((e.livre && (e.origem_personalizada || {}).protocolos) || []).includes(p.cod) || !!((_ppDeBase(s, e) || {}).vertebras || []).length;
}
// GUARDA: sem mudança nesta série, o protocolo guardado vai sem marcação, e a entrega dele não muda.
function _vertebrasGuardadas(s, e){
 return Object.keys(e.vertebras || {}).length || e.prot[(_protocoloDasVertebras(s) || {}).cod] ? [] : (_ppDeBase(s, e) || {}).vertebras || [];
}
function vertebrasDaSerie(s, e){
 var p = _protocoloDasVertebras(s), marcadas = e.vertebras || {};
 if(!_escolheVertebras(s, e)) return [];
 var guardadas = _vertebrasGuardadas(s, e);
 return [].concat.apply([], p.vertebras).filter(function(v){return guardadas.length ? guardadas.includes(v) : marcadas[v]});
}
function _soCorpo(s, e, v){
 return !!((e.corpos || {})[v] && ((_protocoloDasVertebras(s) || {}).com_corpo || []).includes(v));
}
function _nomesDasVertebras(s, e){
 return vertebrasDaSerie(s, e).map(function(v){return v + (_soCorpo(s, e, v) ? ' (' + _nomeNaTela('corpo') + ')' : '')}).join(' ');
}
function _corposHTML(s, e, alvo){
 var com = ((_protocoloDasVertebras(s) || {}).com_corpo || []).filter(function(v){return alvo.includes(v)});
 var opcoes = [['Toda a vértebra', false], ['Somente o corpo', true]];
 if(!com.length) return '';
 return '<div class="p4-vc-l p4-vc-t" aria-hidden="true"><b></b>'
  + opcoes.map(function(o){return '<span data-radai-frase>' + esc(_nomeNaTela(o[0])) + '</span>'}).join('') + '</div>'
  + com.map(function(v){
  var so = _soCorpo(s, e, v);
  return '<div class="p4-vc-l" role="radiogroup" aria-label="' + v + '"><b>' + v + '</b>'
   + opcoes.map(function(o){
      return '<button type="button" class="p4-vc-b" role="radio" data-corpo="' + v + (o[1] ? ':corpo' : '') + '" aria-checked="' + (o[1] === so) + '" tabindex="'
       + (o[1] === so ? 0 : -1) + '" aria-label="' + esc(_nomeNaTela(o[0])) + '"></button>'}).join('') + '</div>'}).join('');
}
function _escolherCorpo(bt){
 var cx = bt.closest('.p4'), i = parseInt(cx.getAttribute('data-i'), 10), s = SERIES[i]; if(!s) return;
 var e = escolhaDe(s), qual = bt.getAttribute('data-corpo'), v = qual.split(':')[0];
 _assumirGuardadas(s, e);
 (e.corpos || (e.corpos = {}))[v] = qual !== v;
 // GUARDA: o corpo é separado do mapa desta tarefa; desligada, ela contradiria a escolha.
 if(qual !== v && e.livre) e.mao.vertebrae_body = 1;
 invalidarPrevia(i);
 _acertarVertebras(cx, s, e);
 pedirPrevia(i);
 pintarCarrinho();
 var novo = cx.querySelector('[data-corpo="' + qual + '"]'); if(novo) novo.focus({preventScroll: true});
}
function _vertebrasHTML(p, ligado){
 return '<div class="p4-vert" role="group" data-vert-prot="' + esc(p.cod) + '" aria-label="' + esc(_nomeNaTela('Vértebras-alvo')) + '"'
  + (ligado ? '' : ' hidden') + '><p class="p4-vert-t" data-radai-frase>Vértebras no arquivo</p>'
  + p.vertebras.map(function(linha){
     return '<div class="p4-vert-l">' + linha.map(function(v){
      return '<button type="button" class="p4-vt" data-vert="' + v + '" aria-pressed="false" tabindex="-1"'
       + (v === 'S' ? ' data-radai-frase>Sacro' : '>' + v) + '</button>'}).join('') + '</div>'}).join('')
  + '<div class="p4-vc" hidden></div><p class="p4-vert-n" role="status"></p></div>';
}
function _notaDasVertebras(s, e, alvo){
 var origem = (e.livre && (e.origem_personalizada || {}).protocolos) || [], p = _protocoloDasVertebras(s);
 if(!e.livre && !e.pp) return alvo.length ? 'Marcadas em vermelho, as demais em cor de osso.' : 'Nenhuma marcada. Todas saem separadas, em cor de osso.';
 if(_vertebrasGuardadas(s, e).length) return 'As vértebras com que o protocolo foi guardado. O que você mudar aqui vale só para esta série.';
 if(alvo.length) return 'Só as marcadas saem no arquivo, em vermelho.';
 if(origem.includes(p.cod)) return 'Nenhuma marcada. Todas saem separadas, em cor de osso.';
 return ((_ppDeBase(s, e) || {}).vertebras || []).length ? 'Nenhuma marcada. Saem as vértebras com que o protocolo foi guardado.' : 'Nenhuma marcada. Todas as vértebras saem.';
}
function _acertarVertebras(tr, s, e){
 var cx = tr.querySelector('.p4-vert'), p = _protocoloDasVertebras(s); if(!cx || !p) return;
 var linha = tr.querySelector('input[data-prot="' + p.cod + '"]').closest('.p4-ln'), proprio = !e.prot[p.cod];
 var antes = proprio ? tr.querySelector('.p4-pp') : linha;
 if(antes.nextElementSibling !== cx) antes.after(cx);
 cx.classList.toggle('no-proprio', proprio);
 cx.classList.toggle('guardadas', proprio && !!_vertebrasGuardadas(s, e).length);
 cx.hidden = !_escolheVertebras(s, e);
 var alvo = vertebrasDaSerie(s, e), botoes = Array.prototype.slice.call(cx.querySelectorAll('.p4-vt'));
 botoes.forEach(function(b){
  var n = alvo.indexOf(b.getAttribute('data-vert')), cor = n < 0 || cx.classList.contains('guardadas') ? null : p.cores_alvo[n % p.cores_alvo.length];
  b.setAttribute('aria-pressed', String(n >= 0));
  // A mesma cor que a ROI recebe no RTSTRUCT.
  b.style.background = cor ? 'rgb(' + cor.join(',') + ')' : '';
  b.style.color = !cor ? '' : (cor[0] * .3 + cor[1] * .59 + cor[2] * .11 > 130 ? 'var(--img-fundo,#000)' : 'var(--ok-txt,#fff)');
 });
 if(!botoes.some(function(b){return b.tabIndex === 0})) botoes[0].tabIndex = 0;
 var partes = cx.querySelector('.p4-vc'), html = _corposHTML(s, e, alvo);
 if(partes._html !== html){ partes._html = html; partes.innerHTML = html; partes.hidden = !html }
 var nota = cx.querySelector('.p4-vert-n'), texto = _notaDasVertebras(s, e, alvo);
 if(nota.getAttribute('data-texto') !== texto){ nota.setAttribute('data-texto', texto); nota.textContent = _nomeNaTela(texto) }
}
function _assumirGuardadas(s, e){
 var guardadas = _vertebrasGuardadas(s, e);
 if(!e.vertebras) e.vertebras = {};
 guardadas.forEach(function(v){ e.vertebras[v] = true });
}
function _marcarVertebra(bt){
 var cx = bt.closest('.p4'), i = parseInt(cx.getAttribute('data-i'), 10), s = SERIES[i]; if(!s) return;
 var e = escolhaDe(s), v = bt.getAttribute('data-vert');
 _assumirGuardadas(s, e);
 e.vertebras[v] = !e.vertebras[v];
 if(!e.vertebras[v] && e.corpos) delete e.corpos[v];
 _focarVertebra(bt);
 invalidarPrevia(i);
 _acertarVertebras(cx, s, e);
 pedirPrevia(i);
 pintarCarrinho();
}
function _focarVertebra(bt){
 Array.prototype.forEach.call(bt.closest('.p4-vert').querySelectorAll('.p4-vt'), function(b){ b.tabIndex = b === bt ? 0 : -1 });
 bt.focus({preventScroll: true});
}
function _protocolo(s, cod){
 return ((_opcDaSerie(s) || {}).protocolos || []).find(function(p){return p.cod === cod});
}
function _ligadoNaChave(s, e, chave){
 return e.livre ? '' : protocolosLigados(s, e).find(function(c){return c === chave || _protocolo(s, c).chave === chave}) || '';
}
function _opcoesDaChave(s, e, chave){
 var cod = _ligadoNaChave(s, e, chave);
 return chave === 'mama'
  ? Object.assign({direita: !!e.ambas || cod === 'mama_direita', esquerda: !!e.ambas || cod === 'mama_esquerda'}, e.drenagens)
  : {loja: cod === 'loja_prostatica' || cod === 'loja_sem_drenagens', drenagens: cod === 'loja_prostatica' || cod === 'prostata_pelve'};
}
function _codigoDasOpcoes(chave, o){
 if(chave === 'mama') return o.direita === o.esquerda ? 'mama' : o.direita ? 'mama_direita' : 'mama_esquerda';
 return o.loja ? (o.drenagens ? 'loja_prostatica' : 'loja_sem_drenagens') : o.drenagens ? 'prostata_pelve' : 'prostata';
}
function _comAOpcao(s, e, chave, op){
 var o = _opcoesDaChave(s, e, chave);
 if(op === 'prostata' || op === 'loja') o.loja = op === 'loja'; else o[op] = !o[op];
 // A drenagem de um lado liga a mama dele, e desligar a mama leva a drenagem junto.
 if(o[op] && op.indexOf('dren_') === 0) o[op.slice(5)] = true;
 if(!o[op]) delete o['dren_' + op];
 return o;
}
function _drenagensDaMama(s, e){
 var o = _ligadoNaChave(s, e, 'mama') ? _opcoesDaChave(s, e, 'mama') : {};
 return [].concat(o.dren_direita ? 'right' : [], o.dren_esquerda ? 'left' : []);
}
var NOTAS_DA_CHAVE = {
 prostata: 'Saem a próstata, as vesículas seminais e os órgãos de risco da pelve.',
 prostata_pelve: 'Saem a próstata, as vesículas seminais, as drenagens pélvicas e os órgãos de risco da pelve.',
 loja_sem_drenagens: 'Para próstata já operada. Saem a loja prostática e os órgãos de risco da pelve.',
 loja_prostatica: 'Para próstata já operada. Saem a loja prostática, as drenagens pélvicas e os órgãos de risco da pelve.',
 mama: 'Marque o lado a irradiar. Sem marcar, vale como as duas. Saem também fígado, baço e ventrículo esquerdo.',
 ambas: 'As duas mamas marcadas, para irradiação bilateral. Saem também fígado, baço e ventrículo esquerdo.',
 mama_direita: 'A mama esquerda também sai, como órgão de risco. O fígado sai. Baço e ventrículos não saem.',
 mama_esquerda: 'A mama direita também sai, como órgão de risco. Baço e ventrículo esquerdo saem. O fígado não sai.'
};
var VASOS_NA_AJUDA = '<p data-radai-frase>Com drenagens, as artérias e as veias da região saem já somadas: GreatArteries_ai, em vermelho, e GreatVeins_ai, em azul.</p>';
var DRENAGENS_DA_MAMA = 'As drenagens são rascunhos feitos por regras anatômicas, sem rede treinada, para revisão médica.';
function _opcoesHTML(s, p, ligado){
 var chave = p.expande, porque = 'p4o_' + chave + '_' + SERIES.indexOf(s);
 var preso = _opcDaSerie(s).protocolos.find(function(x){return x.chave === chave && x.disponivel === false});
 var motivo = chave === 'mama' ? (p.bloqueio_drenagens || DRENAGENS_DA_MAMA) : preso ? preso.bloqueio : '';
 function bt(op, papel, rotulo, nome){
  return '<button type="button" class="p4-ob" data-op="' + op + '" ' + papel
   + (motivo && (op === 'loja' || op.indexOf('dren') === 0) ? ' aria-describedby="' + porque + '"' : '')
   + (nome ? ' aria-label="' + esc(_nomeNaTela(nome)) + '"' : '') + ' data-radai-frase>' + rotulo + '</button>';
 }
 var linhas = chave === 'mama'
  ? '<div class="p4-op-l lados">'
    + ['direita', 'esquerda'].map(function(lado){
       return '<div class="p4-op-l">' + bt(lado, 'aria-pressed="false"', 'Mama ' + lado)
        + bt('dren_' + lado, 'aria-pressed="false"', 'Incluir drenagens', 'Incluir drenagens da mama ' + lado) + '</div>'}).join('') + '</div>'
  : '<div class="p4-op-l" role="radiogroup" aria-label="' + esc(_nomeNaTela('Alvo')) + '">'
    + bt('prostata', 'role="radio" aria-checked="true"', 'Próstata e vesículas')
    + bt('loja', 'role="radio" aria-checked="false" tabindex="-1"', 'Loja prostática') + '</div>'
    + '<div class="p4-op-l">' + bt('drenagens', 'aria-pressed="false"', 'Incluir drenagens pélvicas') + '</div>';
 var notas = Object.keys(NOTAS_DA_CHAVE).filter(function(c){return c === chave || (c === 'ambas' ? chave === 'mama' : _protocolo(s, c).chave === chave)});
 return '<div class="p4-op" role="group" data-op-chave="' + esc(chave) + '" aria-label="' + esc(_nomeNaTela(p.rotulo)) + '"' + (ligado ? '' : ' hidden') + '>'
  + linhas + (motivo ? '<p class="p4-vert-n" id="' + porque + '" data-radai-frase>' + esc(motivo) + '</p>' : '')
  // GUARDA: todas as notas ficam por baixo, invisíveis. A altura é a da maior, e a lista não anda ao clicar.
  + '<div class="p4-op-n"><p class="p4-vert-n" role="status"></p>'
  + notas.map(function(c){return '<p class="p4-vert-n" aria-hidden="true" data-radai-frase>' + NOTAS_DA_CHAVE[c] + '</p>'}).join('') + '</div></div>';
}
function _acertarOpcoes(tr, s, e){
 Array.prototype.forEach.call(tr.querySelectorAll('.p4-op'), function(cx){
  var chave = cx.getAttribute('data-op-chave'), cod = _ligadoNaChave(s, e, chave), o = _opcoesDaChave(s, e, chave);
  cx.hidden = !cod;
  Array.prototype.forEach.call(cx.querySelectorAll('.p4-ob'), function(b){
   var op = b.getAttribute('data-op'), radio = b.getAttribute('role') === 'radio', ligada = op === 'prostata' ? !o.loja : !!o[op];
   var leva = _protocolo(s, _codigoDasOpcoes(chave, _comAOpcao(s, e, chave, op)));
   b.setAttribute(radio ? 'aria-checked' : 'aria-pressed', String(ligada));
   if(radio) b.tabIndex = ligada ? 0 : -1;
   if(leva.disponivel === false || (op.indexOf('dren_') === 0 && _protocolo(s, chave).bloqueio_drenagens)) b.setAttribute('aria-disabled', 'true'); else b.removeAttribute('aria-disabled');
  });
  var nota = cx.querySelector('[role=status]'), texto = cod ? NOTAS_DA_CHAVE[e.ambas ? 'ambas' : cod] : '';
  if(nota.getAttribute('data-texto') === texto) return;
  nota.setAttribute('data-texto', texto); nota.textContent = _nomeNaTela(texto);
  var ajuda = cx.previousElementSibling.querySelector('.ui-balao');
  if(ajuda) ajuda.remove();
 });
}
function _escolherNaChave(bt){
 var cx = bt.closest('.p4'), i = parseInt(cx.getAttribute('data-i'), 10), s = SERIES[i];
 if(!s || bt.getAttribute('aria-disabled') === 'true' || bt.getAttribute('aria-checked') === 'true') return;
 var e = escolhaDe(s), chave = bt.closest('.p4-op').getAttribute('data-op-chave'), o = _comAOpcao(s, e, chave, bt.getAttribute('data-op'));
 var p = _protocolo(s, _codigoDasOpcoes(chave, o));
 e.ambas = !!(o.direita && o.esquerda);
 e.drenagens = {dren_direita: !!o.dren_direita, dren_esquerda: !!o.dren_esquerda};
 e.prot = {}; e.prot[p.cod] = true;
 _soAsDele(s, e, (p.tasks || []).concat(p.motores || []));
 invalidarPrevia(i);
 _acertarChaves(i);
 pedirPrevia(i);
 pintarCarrinho();
}
var NOTAS_DA_SOMA = ['O resto do volume não muda.', 'Ligue as drenagens pélvicas para somar ou tirar.'];
function _pecasDaSerie(s, e){
 var cods = e.livre ? (e.origem_personalizada || {}).protocolos || [] : protocolosLigados(s, e);
 return cods.reduce(function(a, c){return a.length ? a : (_protocolo(s, c) || {}).pecas || a}, []);
}
function _pecaLigada(e, q){ return Object.hasOwn(e.somar || {}, q.cod) ? e.somar[q.cod] : q.ligada }
function _somaMudou(s, e){ return _pecasDaSerie(s, e).some(function(q){return _pecaLigada(e, q) !== q.ligada}) }
function _pecasHTML(s, p, ligado){
 var com = _opcDaSerie(s).protocolos.find(function(x){return x.pecas && (x.cod === p.cod || x.chave === p.cod)});
 if(!com) return '';
 var nota = 'p4c_' + p.cod + '_' + SERIES.indexOf(s);
 return '<div class="p4-pc" role="group" data-pc="' + esc(p.cod) + '" aria-labelledby="' + nota + '_t"' + (ligado ? '' : ' hidden') + '>'
  + '<b id="' + nota + '_t" data-radai-frase>Somar ao volume</b>'
  + com.pecas.map(function(q){
     return '<div class="p4-pc-l"><button type="button" class="p4-ob" data-peca="' + q.cod + '" aria-pressed="false" aria-describedby="' + nota
      + '" data-radai-frase>' + esc(q.rotulo) + '</button>' + _ajHTML('peca', q.cod, q.rotulo) + '</div>'}).join('')
  + '<div class="p4-op-n"><p class="p4-vert-n" id="' + nota + '" role="status"></p>'
  + NOTAS_DA_SOMA.map(function(t){return '<p class="p4-vert-n" aria-hidden="true" data-radai-frase>' + t + '</p>'}).join('') + '</div></div>';
}
function _acertarPecas(tr, s, e){
 Array.prototype.forEach.call(tr.querySelectorAll('.p4-pc'), function(cx){
  var ligado = _ligadoNaChave(s, e, cx.getAttribute('data-pc')), pecas = ligado ? _pecasDaSerie(s, e) : [];
  cx.hidden = !ligado;
  Array.prototype.forEach.call(cx.querySelectorAll('[data-peca]'), function(b){
   var q = pecas.find(function(x){return x.cod === b.getAttribute('data-peca')});
   b.setAttribute('aria-pressed', String(!!q && _pecaLigada(e, q)));
   if(q) b.removeAttribute('aria-disabled'); else b.setAttribute('aria-disabled', 'true');
  });
  cx.querySelector('[role=status]').textContent = _nomeNaTela(NOTAS_DA_SOMA[pecas.length ? 0 : 1]);
 });
}
function _somarPeca(bt){
 var cx = bt.closest('.p4'), i = parseInt(cx.getAttribute('data-i'), 10), s = SERIES[i];
 if(!s || bt.getAttribute('aria-disabled') === 'true') return;
 var e = escolhaDe(s), peca = bt.getAttribute('data-peca'), liga = bt.getAttribute('aria-pressed') !== 'true';
 // O volume do canal anal é o do reto com os externos, os inguinais e o canal.
 (liga && peca === 'canal' ? ['externa', 'inguinal', 'canal'] : [peca]).forEach(function(p){ (e.somar || (e.somar = {}))[p] = liga });
 invalidarPrevia(i);
 _acertarChaves(i);
 pedirPrevia(i);
 pintarCarrinho();
}
function reiniciarProtocolo(e){
 e.somar = {};
 e.marcadas = {};
 e.vertebras = {};
 e.corpos = {};
 e.ambas = false;
 delete e.drenagens;
 e.oar_fora = {};
 e.complementos = {};
 e.reto_reposto = false;
 delete e.herdadas;
 delete e.base_ligada;
 delete e.destinos_complementos;
 delete e.coracao_na_entrega;
 delete e.origem_personalizada;
 delete e.paradas;
}
function ligarProtocoloProprio(s, e, ligar, id){
 reiniciarProtocolo(e);
 var p = ligar ? _ppDaSerie(s, {pp:id}) : null;
 if(!p){ e.pp = ''; e.mao = {}; return }
 e.pp = p.id; e.prot = {}; e.p3d = {}; e.livre = false;
 _soAsDele(s, e, (p.tasks || []).concat(p.motores || []));
}
function _opcDaSerie(s){ return OPC[modalidadeDe(s) || 'CT'] || null }
function esforcoDaSerie(s,e){
 return modoDe(s)==='perso' && e.esforco_manual ? e.esforco : (_opcDaSerie(s)||{}).esforco;
}
function atualizarEsforcoPreferido(v){
 if(!OPC.CT || !v) return;
 OPC.CT.esforco=v;
 if(window.radaiEsforcoPreferido) window.radaiEsforcoPreferido(v);
 pintarTabela();
}
window.addEventListener('radai-preferencia-esforco',function(ev){atualizarEsforcoPreferido(ev.detail)});
window.addEventListener('storage',function(ev){if(ev.key==='radai_esforco_salvo')atualizarEsforcoPreferido(ev.newValue)});
function modoDe(s){ return escolhaDe(s).modo || MODO_DE_FABRICA }
function _porTask(d){
 var p = {};
 ((d && d.tasks) || []).forEach(function(t){ p[t.task] = t });
 return p;
}
function _arrastavel(t){ return !!t && !t.achado && t.permitida !== false }

// A chave que leva outra a mantém ligada: enquanto a primeira estiver ligada, a segunda não se desliga.
function _levadas(d, on){
 var fora = {};
 (d.tasks || []).forEach(function(t){ if(!on || on[t.task]) (t.leva || []).forEach(function(k){ fora[k] = 1 }) });
 return fora;
}
function complementoLigado(s, e, t, on){
 if(t.instalado === false) return false;
 // O complemento que acompanha outra tarefa liga e desliga com ela; a escolha à mão só o desliga.
 if(t.acompanha) return !!on[t.acompanha] && !(e.complementos && e.complementos[t.task] === false);
 var fora = e.oar_fora || {};
 var previsto = !!(e.destinos_complementos && e.destinos_complementos[t.task]);
 if(t.task === 'prv_da'){
  if(fora.prv_da) return false;
  if(e.complementos && Object.hasOwn(e.complementos,t.task)) return !!e.complementos[t.task];
  return previsto;
 }
 if(t.task === 'moose_ribs' && fora.ribs_left && fora.ribs_right && !previsto) return false;
 if(t.task === 'jhu_rectum' && fora.rectum && !previsto) return false;
 if(e.complementos && Object.prototype.hasOwnProperty.call(e.complementos, t.task))
  return !!e.complementos[t.task];
 if(e.destinos_complementos) return !!e.destinos_complementos[t.task];
 var protocolos = e.livre && e.origem_personalizada ? e.origem_personalizada.protocolos : protocolosLigados(s,e);
 return (t.protocolos || []).some(function(p){return protocolos.includes(p)});
}

function tasksLigadas(s, e){
 var d = _opcDaSerie(s) || {}, por = _porTask(d), on = {}, arr = {};
 (d.protocolos || []).forEach(function(p){
  if(!e.prot[p.cod]) return;
  (p.tasks || []).concat(p.motores || []).forEach(function(t){
   if(_arrastavel(por[t]) || ((p.achados || []).includes(t) && por[t] && por[t].permitida !== false)){ on[t] = 1; arr[t] = 1 }
  });
 });
 chavesDeFabrica(s, e, d).forEach(function(t){
  if(_arrastavel(por[t])) on[t] = 1;
 });
 Object.keys(e.mao).forEach(function(t){
  if(!por[t] || por[t].permitida === false) return;
  if(e.mao[t] === 1) on[t] = 1; else delete on[t];
 });
 var dep = d.ao_ligar || {};
 Object.keys(dep).forEach(function(t){
  if(e.mao[t] !== 1 || arr[t]) return;
  (dep[t] || []).forEach(function(x){
   if(e.mao[x] === undefined && _arrastavel(por[x])) on[x] = 1;
  });
 });
 var trava = _travadasPeloPp(s, e);
 (d.protocolos_3d||[]).forEach(function(p){if((e.p3d||{})[p.cod])
  (p.tasks||[]).concat(p.motores||[]).forEach(function(t){if(por[t]&&por[t].permitida!==false&&e.mao[t]!==0)on[t]=1;});});
 Object.keys(trava).forEach(function(t){ on[t] = 1 });
 // GUARDA: igual a `tasks_do_perso`. No FULL, o nódulo leva a árvore de vasos do pulmão, salvo quando a pessoa os desliga.
 if(e.anatomia_geral_full && on.lung_nodules && e.marcadas.lung_vessels !== false && _arrastavel(por.lung_vessels)) on.lung_vessels = 1;
 (d.tasks || []).forEach(function(t){if(t.complemento){
  if(complementoLigado(s,e,t,on)) on[t.task] = 1; else delete on[t.task];
 }});
 Object.keys(_levadas(d, on)).forEach(function(k){ on[k] = 1 });
 return on;
}
function _acompanhantes(s, e, t, ligar){
 // A busca de nódulos leva os vasos do pulmão ao sair, salvo quando a seleção de origem os pedia sozinhos. Ao voltar, só os traz se a origem os pede.
 var d = _opcDaSerie(s) || {}, o = e.origem_personalizada || {}, cods = (o.protocolos || []).concat(o.protocolos_3d || []);
 var origens = o.protocolo_proprio ? [_ppDaSerie(s, {pp:o.protocolo_proprio})]
  : (d.protocolos || []).concat(d.protocolos_3d || []).filter(function(p){return cods.includes(p.cod)});
 var listas = origens.map(function(p){return (p && p.tasks) || []});
 return Object.keys(d.so_com || {}).filter(function(x){
  return d.so_com[x] === t && !Object.hasOwn(e.marcadas, x)
   && !listas.some(function(ts){return ts.includes(x) && !ts.includes(t)})
   && (!ligar || listas.some(function(ts){return ts.includes(x)})) });
}
function _soAsDele(s, e, lista){
 var d = _opcDaSerie(s) || {}, quer = {};
 (lista || []).forEach(function(t){ quer[t] = 1 });
 e.mao = {};
 (d.tasks || []).forEach(function(t){ if(!quer[t.task]) e.mao[t.task] = 0 });
}
function ligarProtocolo(s, e, cod, ligar){
 var d = _opcDaSerie(s) || {}, p = null;
 (d.protocolos || []).forEach(function(x){ if(x.cod === cod) p = x });
 if(!p || p.disponivel === false) return;
 reiniciarProtocolo(e);
 if(!ligar){ e.prot = {}; e.mao = {}; return }
 e.prot = {}; e.prot[cod] = true; e.comp = {};
 e.p3d = {}; e.livre = false; e.pp = '';
 _soAsDele(s, e, (p.tasks || []).concat(p.motores || []));
}
function ligarSelecaoLivre(s, e, ligar){
 if(!ligar){
  reiniciarProtocolo(e); e.livre = false; e.mao = {}; e.prot = {}; e.pp = ''; e.p3d = {}; return;
 }
 e.herdadas = tasksDeFabrica(s,e);
 var d = _opcDaSerie(s) || {}, on = tasksLigadas(s, Object.assign({}, e, {anatomia_geral_full:false}));
 e.origem_personalizada = {protocolos:protocolosLigados(s,e), protocolos_3d:protocolos3dLigados(s,e),
                           protocolo_proprio:e.pp || ''};
 var drenagens = _drenagensDaMama(s, e);
 if(drenagens.length) e.origem_personalizada.mama_drenagens = drenagens;
 e.mao = {};
 (d.tasks || []).forEach(function(t){ if(!t.complemento) e.mao[t.task] = on[t.task] ? 1 : 0 });
 // O STUDY continua usando as estruturas, exclusões e uniões que originaram a seleção.
 e.prot = {}; e.p3d = {}; e.pp = ''; e.livre = true;
}
function chaveDaTask(s, e, t, ligar){
 var item = _porTask(_opcDaSerie(s))[t], base = _opcDaSerie(s).base_item;
 if(base && base.task === t){ e.base_ligada = !!ligar; return }
 if(item && item.permitida === false) return;
 if(ligar && item && item.pelve){
  (_opcDaSerie(s).tasks || []).forEach(function(other){
   if(other.pelve && other.task !== t){e.mao[other.task]=0;delete e.marcadas[other.task]}
  });
 }
 if(!e.livre) ligarSelecaoLivre(s, e, true);
 if(ligar && item && item.acompanha && !tasksLigadas(s, e)[item.acompanha]) chaveDaTask(s, e, item.acompanha, true);
 (_opcDaSerie(s).tasks || []).forEach(function(outra){
  if(outra.acompanha === t){ delete e.marcadas[outra.task]; if(e.complementos) delete e.complementos[outra.task] }
 });
 e.marcadas[t] = !!ligar;
 if(t === 'vertebrae_body' && !ligar) e.corpos = {};
 if(t === 'prv_da'){
  if(ligar) delete e.oar_fora[t]; else e.oar_fora[t] = true;
 }
 if(ligar) ({lung_nodules:[t], lung_vessels:['lung_arteries', 'lung_veins']}[t] || []).forEach(function(k){ delete e.oar_fora[k] });
 if(item && item.complemento){(e.complementos || (e.complementos={}))[t] = !!ligar; return}
 if(Array.isArray(e.herdadas)) e.herdadas = e.herdadas.filter(function(origem){return origem !== t});
 e.mao[t] = ligar ? 1 : 0;
 _acompanhantes(s, e, t, ligar).forEach(function(x){ e.mao[x] = e.mao[t] });
}
function protocolos3dLigados(s, e){
 return ((_opcDaSerie(s) || {}).protocolos_3d || [])
  .filter(function(p){ return (e.p3d || {})[p.cod] })
  .map(function(p){ return p.cod });
}
// GUARDA: ligar um protocolo das Reconstruções 3D zera a comparação de modelos.
function ligarProtocolo3d(s, e, cod, ligar){
 reiniciarProtocolo(e);
 if(!e.p3d) e.p3d = {};
 if(!ligar){ delete e.p3d[cod]; e.mao = {}; return }
 e.p3d = {}; e.p3d[cod] = true; e.comp = {};
 e.prot = {}; e.livre = false; e.pp = '';
 var p = ((_opcDaSerie(s)||{}).protocolos_3d || []).find(function(x){return x.cod===cod});
 _soAsDele(s, e, p ? (p.tasks||[]).concat(p.motores||[]) : []);
}
function protocolosLigados(s, e){
 return ((_opcDaSerie(s) || {}).protocolos || [])
  .filter(function(p){ return e.prot[p.cod] })
  .map(function(p){ return p.cod });
}
function chavesFinais(s, e){
 var d = _opcDaSerie(s) || {}, on = tasksLigadas(s, e), fora = {};
 (d.tasks || []).forEach(function(t){
  if(t.complemento){
   if(e.complementos && Object.prototype.hasOwnProperty.call(e.complementos,t.task))
    fora[t.task] = e.complementos[t.task] ? 1 : 0;
   return;
  }
  fora[t.task] = (on[t.task] && t.permitida !== false) ? 1 : 0;
 });
 return fora;
}
function _compBloqueada(c){ return c.disponivel === false || c.instalado === false }
function comparacaoDe(s, e){
 var fora = {nv:0, cads:0, mse:0};
 ((_opcDaSerie(s) || {}).comparacao || []).forEach(function(c){
  if(_compBloqueada(c)) return;
  var tarefas = c.tarefas || [];
  var temEscolha = tarefas.some(function(t){return Object.hasOwn(e.comp,t.cod)});
  if(temEscolha){
   tarefas.forEach(function(t){fora[t.cod] = e.comp[t.cod] && t.instalado !== false ? 1 : 0});
   fora[c.cod] = tarefas.some(function(t){return fora[t.cod]}) ? 1 : 0;
  }else if(e.comp[c.cod]) fora[c.cod] = 1;
 });
 return fora;
}
function mudarComparador(s,e,cod,ligar,pai){
 var grupo = ((_opcDaSerie(s)||{}).comparacao||[]).find(function(c){return c.cod === (pai || cod)});
 if(!grupo || _compBloqueada(grupo)) return;
 var tarefas = grupo.tarefas || [];
 if(!tarefas.length){ e.comp[cod] = ligar ? 1 : 0; return }
 var anterior = comparacaoDe(s,e);
 tarefas.forEach(function(t){
  var ativa = Object.hasOwn(anterior,t.cod) ? anterior[t.cod] : anterior[grupo.cod];
  e.comp[t.cod] = t.instalado !== false && ((!pai || cod === t.cod) ? ligar : ativa) ? 1 : 0;
 });
 e.comp[grupo.cod] = tarefas.some(function(t){return e.comp[t.cod]}) ? 1 : 0;
}
function resumoDoModo(s){
 var d = _opcDaSerie(s) || {}, m = modoDe(s), fora = [];
 (d.modos || MODOS_RESERVA).forEach(function(x){ if(x.cod === m) fora.push(x.rotulo) });
 if(m === 'perso'){
  var e = escolhaDe(s);
  var alvo = vertebrasDaSerie(s, e);
  if(e.achados){ fora.push('Protocolos de achados'); return fora }
  if(e.livre){ fora.push('Protocolo personalizado'); return fora.concat(alvo.length ? [_nomesDasVertebras(s, e)] : []) }
  (d.protocolos || []).forEach(function(p){ if(e.prot[p.cod]) fora.push(p.rotulo) });
  if(alvo.length) fora.push(_nomesDasVertebras(s, e));
  var lados = _drenagensDaMama(s, e);
  if(lados.length) fora.push(lados.length > 1 ? 'Drenagens das duas mamas' : lados[0] === 'right' ? 'Drenagens da mama direita' : 'Drenagens da mama esquerda');
  (d.protocolos_3d || []).forEach(function(p){ if((e.p3d || {})[p.cod]) fora.push(p.rotulo) });
  var pp = _ppDaSerie(s, e);
  if(pp) fora.push(pp.nome);
 }
 return fora;
}

function celulaModo(i){
 var s = SERIES[i]; if(!s) return '';
 var inc = !!INCL[i], m = modoDe(s), d = _opcDaSerie(s);
 var h = '<div class="md-cx' + (inc ? '' : ' md-off') + '">'
   + '<select class="md-sel" data-md-i="' + i + '"'
   + ' aria-label="modo de processamento desta série"' + (inc ? '' : ' disabled') + '>';
 ((d && d.modos) || MODOS_RESERVA).forEach(function(x){
  h += '<option value="' + esc(x.cod) + '"' + (x.cod === m ? ' selected' : '')
     + '>'
     + esc(_nomeNaTela(x.rotulo)) + '</option>';
 });
 return h + '</select>'
   + '<button type="button" class="md-aj" data-md-aj="' + i + '"'
   + ' aria-label="o que faz cada modo" aria-haspopup="dialog"'
   + ' aria-expanded="false" aria-controls="md_balao">?</button></div>';
}
function _montarSeletores(){
 if(!window.uiSegmentado) return;
 Array.prototype.forEach.call(document.querySelectorAll('#tab select.md-sel'), function(sel){
  var i = parseInt(sel.getAttribute('data-md-i'), 10);
  var cx = window.uiSegmentado(sel, {embaralhar: true});
  if(!cx) return;
  cx.setAttribute('aria-label', 'modo de processamento desta série');
  sel.tabIndex = -1;
  sel.setAttribute('aria-hidden', 'true');
  if(!INCL[i]){
   cx.setAttribute('aria-disabled', 'true');
   Array.prototype.forEach.call(cx.querySelectorAll('button'), function(b){
    b.disabled = true; b.tabIndex = -1;
   });
  }
 });
 _larguraDoPainel();
}
function _soltarSeletores(){
 Array.prototype.forEach.call(document.querySelectorAll('#tab .ui-seg'), function(cx){
  if(cx._uiSoltar) cx._uiSoltar();
  else if(cx._uiPintar) window.removeEventListener('resize', cx._uiPintar);
 });
}
function _voltarSeletor(sel, valor){
 sel.value = valor;
 var cx = sel.previousElementSibling;
 if(cx && cx._uiPintar) cx._uiPintar();
}
function _mudouModo(sel){
 var i = parseInt(sel.getAttribute('data-md-i'), 10), s = SERIES[i];
 if(!s) return;
 if(!INCL[i]){ _voltarSeletor(sel, modoDe(s)); return }
 if(sel.value === 'perso' && !_opcDaSerie(s)){
  _voltarSeletor(sel, modoDe(s));
  cartMsg('<span data-radai-frase>O PERSONALIZADO precisa das opções desta modalidade, e o servidor ainda não as mandou.</span>', false);
  return;
 }
 escolhaDe(s).modo = sel.value;
 _acertarPainel(i);
 pintarCarrinho();
}

var MD_BALAO_DE = null;
function _balaoDosModos(){
 var b = el('md_balao');
 if(b) return b;
 b = document.createElement('div');
 b.id = 'md_balao'; b.className = 'ui-morf';
 b.setAttribute('role', 'dialog'); b.setAttribute('aria-modal', 'false');
 b.setAttribute('aria-labelledby', 'md_balao_tit');
 b.tabIndex = -1; b.hidden = true;
 document.body.appendChild(b);
 return b;
}
function _posicionarBalao(b, bt){
 var r = bt.getBoundingClientRect();
 var W = window.innerWidth, H = window.innerHeight;
 var w = b.offsetWidth || 390, h = b.offsetHeight || 240;
 var x = Math.min(Math.max(16, r.right - w), W - w - 16);
 var y = r.bottom + 8;
 if(y + h > H - 16 && r.top - 8 - h > 16) y = r.top - 8 - h;
 b.style.left = Math.max(16, x) + 'px';
 b.style.top = Math.max(16, y) + 'px';
}
function balaoDosModos(bt){
 var b = _balaoDosModos();
 if(MD_BALAO_DE === bt && !b.hidden){ fecharBalaoDosModos(true); return }
 var d = OPC.CT || OPC.MR || {};
 var h = '<div class="mb-tit" id="md_balao_tit" data-radai-frase>Modo de processamento</div><dl>';
 (d.modos || MODOS_RESERVA).forEach(function(m){
  h += '<dt>' + esc(_nomeNaTela(m.rotulo)) + '</dt>'
     + (m.ajuda ? ('<dd data-radai-frase>' + esc(m.ajuda) + '</dd>') : '');
 });
 h += '</dl>';
 if(d.ajuda_dos_modos)
  h += '<p class="mb-rodape" data-radai-frase>' + esc(d.ajuda_dos_modos) + '</p>';
 uiHTML(b, h);
 if(MD_BALAO_DE && MD_BALAO_DE !== bt) MD_BALAO_DE.setAttribute('aria-expanded', 'false');
 MD_BALAO_DE = bt;
 bt.setAttribute('aria-expanded', 'true');
 b.hidden = false;
 b.classList.remove('on');
 try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(x){}
 _posicionarBalao(b, bt);
 void b.offsetWidth;
 b.classList.add('on');
 try{ b.focus({preventScroll: true}) }catch(x){ try{ b.focus() }catch(y){} }
}
function fecharBalaoDosModos(devolverFoco){
 var b = el('md_balao');
 if(!b || b.hidden) return;
 b.classList.remove('on');
 b.hidden = true;
 if(MD_BALAO_DE){
  MD_BALAO_DE.setAttribute('aria-expanded', 'false');
  if(devolverFoco){ try{ MD_BALAO_DE.focus() }catch(x){} }
 }
 MD_BALAO_DE = null;
}
document.addEventListener('keydown', function(ev){
 if(ev.key === 'Escape' && el('md_balao') && !el('md_balao').hidden){
  ev.preventDefault(); fecharBalaoDosModos(true);
 }
});
document.addEventListener('keydown', function(ev){
 if(ev.key !== 'Enter' && ev.key !== ' ') return;
 var c = ev.target && ev.target.closest
   ? ev.target.closest('.rc-card.acao[role="button"]') : null;
 if(!c || c !== ev.target) return;
 ev.preventDefault(); c.click();
});
document.addEventListener('scroll', function(ev){
 var b = el('md_balao'), t = ev.target;
 if(!b || b.hidden || !MD_BALAO_DE) return;
 if(!(t === document || t === document.documentElement || t === document.body
      || (t && t.contains && t.contains(MD_BALAO_DE)))) return;
 var r = MD_BALAO_DE.getBoundingClientRect();
 if(r.bottom < 0 || r.top > window.innerHeight || r.right < 0
    || r.left > window.innerWidth){ fecharBalaoDosModos(false); return }
 _posicionarBalao(b, MD_BALAO_DE);
}, true);
window.addEventListener('resize', function(){ fecharBalaoDosModos(false); _larguraDoPainel() });

function _larguraDoPainel(){
 var r = document.querySelector('.tab-rola'), t = el('tab');
 if(!r || !t) return;
 var w = r.clientWidth - 34;
 if(w > 200) t.style.setProperty('--p4-larg', w + 'px');
 t.classList.toggle('p4-estreito', w > 200 && w < 1040);
 t.classList.toggle('p4-minimo', w > 0 && w < 600);
}
if(window.ResizeObserver){
 var rolagemDaTabela = document.querySelector('.tab-rola');
 if(rolagemDaTabela) new ResizeObserver(_larguraDoPainel).observe(rolagemDaTabela);
}
function _painelAberto(i){
 var s = SERIES[i];
 return !!(s && INCL[i] && modoDe(s) === 'perso' && _opcDaSerie(s));
}
function _swHTML(cls, dado, ligada, travada, rotulo, frase){
 return '<label class="sw' + (travada ? ' travada' : '') + '">'
  + '<input type="checkbox" role="switch" class="' + cls + '" ' + dado
  + (ligada ? ' checked' : '') + (travada ? ' disabled' : '') + '>'
  + '<span class="tr" aria-hidden="true"></span>'
  + '<span class="sw-rot"' + (frase ? ' data-radai-frase' : '') + '>'
  + esc(rotulo) + '</span></label>';
}
function _nomeNaTela(t){
 try{ return window.radaiFrase ? window.radaiFrase(t) : t }catch(x){ return t }
}
function _ajHTML(tipo, cod, rotulo){
 var rot = 'abrir a ajuda de %s'.replace('%s', _nomeNaTela(String(rotulo || cod)));
 return '<button type="button" class="tk-aj ui-ajuda" data-p4-aj="' + tipo + '" data-cod="'
  + esc(cod) + '" aria-haspopup="dialog" aria-label="' + esc(rot) + '">?</button>';
}
function _linhaTask(t, ligada, base, travada, levada){
 var proibida = (t.permitida === false || (t.complemento && t.instalado === false));
 var h = '<div class="p4-ln' + (_ehAchado(t) ? ' p4-achado' : '') + '" data-ln-task="'
   + esc(t.task) + '">'
   + _swHTML('p4-task-ck', 'data-task="' + esc(t.task) + '"',
             base || (!proibida && (travada || ligada)), base || proibida || travada || levada,
             t.rotulo || t.task, true);
 if(t.fonte_breve) h += '<em class="p4-fonte">' + esc(t.fonte_breve) + '</em>';
 if(t.achado) h += '<span class="selo-achado">ACHADO</span>';
 if(travada && !base && !proibida) h += '<span class="p4-trava" data-exigida data-radai-frase>exigida pelo protocolo próprio</span>';
 if(!proibida && levada !== undefined) h += '<span class="p4-trava" data-levada data-radai-frase' + (levada ? '' : ' hidden') + '>acompanha a segmentação cardíaca completa</span>';
 if(!base && proibida) h += '<span class="p4-trava" data-radai-frase>'
                          + esc(t.bloqueio_do_peso || (t.complemento && t.instalado === false ? 'não instalado' : 'não permitida neste motor')) + '</span>';
 return h + _ajHTML('task', t.task, t.rotulo || t.task) + '</div>';
}
function seletorAcabamento(i,e){
 return modalidadeDe(SERIES[i])==='CT' ? window.radaiMiniEsforco(i,esforcoDaSerie(SERIES[i],e)) : '';
}
window.addEventListener('radai-esforco-caso',function(event){
 var i=event.detail.indice,s=SERIES[i];
 if(!s || modoDe(s)!=='perso' || modalidadeDe(s)!=='CT')return;
 var e=escolhaDe(s); e.esforco_manual=true; e.esforco=event.detail.valor;
 pedirPrevia(i);pintarCarrinho();
});
function painelPerso(i){
 var s = SERIES[i], e = escolhaDe(s), d = _opcDaSerie(s) || {};
 var on = tasksLigadas(s, e);
 var h = '<div class="p4' + (e.verComparacao ? ' p4-expandida' : '') + (e.achados ? ' so-achados' : '') + '" data-i="' + i + '">';

 var cats = {};
 (d.categorias || []).forEach(function(c){ cats[c.cod] = c.rotulo });
 h += '<section class="p4-col p4-prot" aria-labelledby="p4h_p_' + i + '">'
   + '<h4 id="p4h_p_' + i + '"><span data-radai-frase>' + esc(cats.rt || 'PROTOCOLOS RT')
   + '</span></h4><div>';
 var protos = (d.protocolos || []).filter(function(p){return !p.chave});
 if(!protos.length)
  h += '<p class="p4-vazio" data-radai-frase>Nenhum protocolo nesta modalidade.</p>';
 protos.forEach(function(p){
  var ligado = !!_ligadoNaChave(s, e, p.cod);
  h += '<div class="p4-ln">'
    + _swHTML('p4-prot-ck', 'data-prot="' + esc(p.cod) + '"', ligado, p.disponivel === false,
              p.rotulo || p.cod, true)
    + (p.disponivel === false ? '<span class="p4-trava" data-radai-frase>'+esc(p.bloqueio || 'NEURO RT indisponível')+'</span>' : '')
    + _ajHTML('prot', p.cod, p.rotulo || p.cod) + '</div>'
    + (p.expande === 'vertebras' ? _vertebrasHTML(p, ligado) : p.expande ? _opcoesHTML(s, p, ligado) : '')
    + _pecasHTML(s, p, ligado);
 });
 h += '</div>';
 var p3d = d.protocolos_3d || [];
 if(p3d.length){
  h += '<div>';
  p3d.forEach(function(p){
   h += '<div class="p4-ln">'
     + _swHTML('p4-p3d-ck', 'data-p3d="' + esc(p.cod) + '"', !e.livre && !!(e.p3d || {})[p.cod], false,
               p.rotulo || p.cod, true)
     + _ajHTML('p3d', p.cod, p.rotulo || p.cod) + '</div>';
  });
  h += '</div>';
 }
 var pps = _ppsDaSerie(s), ppAt = e.livre ? null : _ppDaSerie(s, e);
 h += '<h4 class="p4-h3d"><span id="p4h_pp_' + i + '" data-radai-frase>PROTOCOLO PRÓPRIO</span>' + _ajHTML('pp', 'pp', 'Protocolo próprio') + '</h4>'
   + '<div class="p4-pp">' + _swHTML('p4-pp-ck', 'aria-label="Protocolo próprio"', !e.achados && !!(e.livre || ppAt), false, '')
   + '<select class="p4-pp-sel" aria-labelledby="p4h_pp_' + i + '"><option value="">Personalizado</option>';
 if(pps.length){
  h += '<optgroup label="' + esc(_nomeNaTela('Da estação')) + '">';
  pps.forEach(function(p){
   h += '<option value="' + esc(p.id) + '"' + (ppAt && ppAt.id === p.id ? ' selected' : '') + '>'
     + esc(p.nome) + (p.tem_achado ? (' · ' + esc(_nomeNaTela('ACHADO'))) : '') + '</option>';
  });
  h += '</optgroup>';
 }
 h += '</select></div>';
 if(ppAt && ppAt.tem_achado)
  h += '<p class="p4-pp-nota" role="note"><span class="selo-achado">ACHADO</span> <span data-radai-frase>Este protocolo inclui detecção: ela é declarada a cada envio à fila.</span></p>';
 if((d.tasks || []).some(function(t){return !t.oculta && _ehAchado(t)}))
  h += '<h4 class="p4-h3d"><span id="p4h_ac_' + i + '" data-radai-frase>PROTOCOLOS DE ACHADOS</span>' + _ajHTML('achados', 'achados', 'Protocolos de achados') + '</h4>'
    + '<div class="p4-ln p4-ac">' + _swHTML('p4-ac-ck', '', !!e.achados, false, modalidadeDe(s) === 'MR' ? 'Somente achados' : 'Somente achados e drenagens', true) + '</div>'
    + '<p class="p4-vert-n p4-ac-n" data-radai-frase' + (e.achados ? '' : ' hidden') + '>O arquivo traz só o que você marcar em Achados de volumes de interesse.</p>';
 h += '</section>';

 var trava = _travadasPeloPp(s, e), levadas = _levadas(d);
 Object.keys(levadas).forEach(function(k){ levadas[k] = !!_levadas(d, on)[k] });
 var dos = [], avulsas = [], achados = [];
 (d.tasks || []).forEach(function(t){
  if(t.oculta) return;
  (_ehAchado(t) ? achados : ((t.protocolos || []).length ? dos : avulsas)).push(t);
 });
 h += '<section class="p4-col p4-tasks" aria-labelledby="p4h_t_' + i + '">'
   + '<h4 id="p4h_t_' + i + '"><span data-radai-frase>Tasks</span>'
   + '<button type="button" class="p4-comparar" aria-controls="p4cmp_' + i + '" aria-expanded="' + !!e.verComparacao + '"' + (e.achados ? ' hidden' : '') + '><span data-radai-frase>Comparar modelos</span><b></b></button>'
   + '<span class="p4-n" id="p4n_' + i + '"></span></h4><div class="p4-rola">';
 h += '<div class="p4-anat"' + (e.achados ? ' hidden' : '') + '>';
 if(d.base_item) h += '<div class="p4-grupo" data-radai-frase>base</div>'
                   + _linhaTask(d.base_item, true, true)
                   + (modalidadeDe(s) === 'MR' ? '<p class="p4-nota" id="p4b_' + i + '" hidden data-radai-frase>Só há tarefa de encéfalo ligada, e a base não roda. Ligue para levar também os órgãos do corpo.</p>' : '');
 if(dos.length){
  h += '<div class="p4-grupo" data-radai-frase>dos protocolos</div>';
  dos.forEach(function(t){ h += _linhaTask(t, !!on[t.task], false, !!trava[t.task], levadas[t.task]) });
 }
 if(avulsas.length){
  h += '<div class="p4-grupo" data-radai-frase>avulsas</div>';
  avulsas.forEach(function(t){ h += _linhaTask(t, !!on[t.task], false, !!trava[t.task], levadas[t.task]) });
 }
 h += '</div>';
 if(achados.length){
  h += '<div class="p4-grupo achado" data-radai-frase>Achados de volumes de interesse</div>';
  achados.forEach(function(t){ h += _linhaTask(t, !!on[t.task], false, !!trava[t.task], levadas[t.task]) });
 }
 h += '</div></section>';

 // GUARDA: quem roda tudo é o Estudo Anatômico. A chave só aparece quando um pedido antigo já chega com o FULL ligado.
 var gravacoes = '<h4 id="p4h_g_' + i + '"><span data-radai-frase>Gravações para estudo</span></h4><div class="p4-grav">'
   + '<div class="p4-ln">' + _swHTML('p4-study-ck', '', true, true, 'STUDY', true)
   + _ajHTML('grav', 'study', 'STUDY') + '</div>'
   + '<div class="p4-ln p4-ln-full"' + (e.achados || !e.anatomia_geral_full ? ' hidden' : '') + '>' + _swHTML('p4-full-ck', '', !!e.anatomia_geral_full, false, 'FULL', true)
   + '<span class="p4-trava" data-radai-frase>Processamento pesado</span>'
   + _ajHTML('grav', 'full', 'FULL') + '</div></div>';
 h += '<section class="p4-col p4-comp" id="p4cmp_' + i + '" aria-labelledby="p4h_c_' + i + '"' + (e.verComparacao ? '' : ' hidden') + '>'
   + '<h4 id="p4h_c_' + i + '"><span data-radai-frase>Comparação de modelos</span></h4><div>';
 var comp = comparacaoDe(s,e);
 (d.comparacao || []).forEach(function(c){
  var bloq = _compBloqueada(c);
  var motivo = (c.disponivel === false) ? 'só em TC'
             : ((c.instalado === false) ? 'não instalado' : '');
  h += '<div class="p4-ln">'
    + _swHTML('p4-comp-ck', 'data-comp="' + esc(c.cod) + '"', !bloq && !!comp[c.cod],
              bloq, c.rotulo || c.cod, true)
    + (motivo ? ('<span class="p4-trava" data-radai-frase>' + esc(motivo) + '</span>') : '')
    + _ajHTML('comp', c.cod, c.rotulo || c.cod) + '</div>';
  if(c.tarefas && c.tarefas.length > 1){
   h += '<details class="p4-comp-tarefas"><summary data-radai-frase>Tarefas do MOOSE</summary>';
   c.tarefas.forEach(function(t){
    var travado = bloq || t.instalado === false;
    var ativa = Object.hasOwn(comp,t.cod) ? comp[t.cod] : comp[c.cod];
    h += '<div class="p4-ln">' + _swHTML('p4-comp-ck', 'data-comp="' + esc(t.cod) + '" data-grupo="' + esc(c.cod) + '"',
         !travado && !!ativa, travado, t.rotulo, true) + '<code>' + esc(t.task) + '</code></div>';
   });
   h += '</details>';
  }
 });
 h += '</div></section>';

 h += '<section class="p4-col p4-ent" aria-labelledby="p4h_e_' + i + '">'
   + '<h4 id="p4h_e_' + i + '"><span data-radai-frase>Entregas</span></h4>'
   + seletorAcabamento(i,e) + gravacoes
   + '<div class="p4-ent-corpo p4-rola ent-rola" aria-busy="true" id="p4e_' + i + '">'
   + ESQUELETO_ENTREGA + '</div>'
   + '<p class="sr" id="p4v_' + i + '" aria-live="polite"></p></section>';
 return h + '</div>';
}
document.addEventListener('click', function(ev){
 var b = ev.target.closest && ev.target.closest('.p4-comparar');
 if(!b) return;
 var painel = b.closest('.p4'), i = +painel.dataset.i, coluna = el('p4cmp_' + i);
 if(!coluna || !SERIES[i]) return;
 var e = escolhaDe(SERIES[i]);
 e.verComparacao = coluna.hidden;
 coluna.hidden = !e.verComparacao;
 painel.classList.toggle('p4-expandida', e.verComparacao);
 b.setAttribute('aria-expanded', String(e.verComparacao));
});
var P4_VISTO = {};
function _acertarPainel(i){
 var tr = el('perso_' + i);
 if(!_painelAberto(i)){
  if(tr && tr.parentNode) tr.parentNode.removeChild(tr);
  if(SERIES[i]) delete P4_VISTO[chaveDe(SERIES[i])];
  return;
 }
 var k = chaveDe(SERIES[i]), novo = !P4_VISTO[k];
 P4_VISTO[k] = true;
 if(!tr){
  var linha = el('linha_' + i);
  if(!linha || !linha.parentNode) return;
  tr = document.createElement('tr');
  tr.className = 'perso'; tr.id = 'perso_' + i;
  tr.setAttribute('data-i', String(i));
  var td = document.createElement('td'); td.colSpan = 10;
  tr.appendChild(td);
  linha.parentNode.insertBefore(tr, linha.nextSibling);
 }
 uiHTML(tr.firstChild, painelPerso(i));
 _larguraDoPainel();
 _acertarChaves(i);
 var ult = PREV_ULT[chaveDe(SERIES[i])];
 if(ult) _pintarEntregas(i, ult);
 if(novo && window.uiRevelar) window.uiRevelar(tr.querySelector('.p4'), true);
 if(novo && window.radaiFala && radaiFala.apresentar) radaiFala.apresentar('lote.personalizado', function(){ return _painelAberto(i) });
 try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(x){}
 pedirPrevia(i);
}
function _reporPaineis(){
 for(var i = 0; i < SERIES.length; i++) if(_painelAberto(i)) _acertarPainel(i);
}
function _acertarAchados(i, tr, e){
 var ck = tr.querySelector('input.p4-ac-ck'), on = !!e.achados;
 if(!ck) return;
 ck.checked = on;
 tr.querySelector('.p4-ac-n').hidden = !on;
 ['.p4-anat', '.p4-comparar'].forEach(function(q){ tr.querySelector(q).hidden = on });
 tr.querySelector('.p4-ln-full').hidden = on || !e.anatomia_geral_full;
 var aberta = !!e.verComparacao, bt = tr.querySelector('.p4-comparar');
 el('p4cmp_' + i).hidden = !aberta;
 tr.querySelector('.p4').classList.toggle('p4-expandida', aberta);
 tr.querySelector('.p4').classList.toggle('so-achados', on);
 bt.setAttribute('aria-expanded', String(aberta));
 tr.querySelector('input.p4-full-ck').checked = !!e.anatomia_geral_full;
}
function _acertarChaves(i){
 var tr = el('perso_' + i), s = SERIES[i];
 if(!tr || !s) return;
 var e = escolhaDe(s), on = tasksLigadas(s, e), n = 0, tot = 0;
 var comp = comparacaoDe(s,e);
 var contador = tr.querySelector('.p4-comparar b');
 if(contador){
  var ativos = ((_opcDaSerie(s)||{}).comparacao || []).filter(function(c){return comp[c.cod]}).length;
  contador.textContent = ativos ? '(' + ativos + ')' : '';
 }
 Array.prototype.forEach.call(tr.querySelectorAll('input.p4-comp-ck'),function(x){
  var cod=x.getAttribute('data-comp'), pai=x.getAttribute('data-grupo');
  x.checked=!x.disabled && !!(Object.hasOwn(comp,cod) ? comp[cod] : comp[pai]);
 });
 var base = (_opcDaSerie(s) || {}).base_item, paradas = e.paradas || [], levadas = _levadas(_opcDaSerie(s) || {}, on);
 Array.prototype.forEach.call(tr.querySelectorAll('input.p4-task-ck'), function(x){
  var t = x.getAttribute('data-task'), parada = paradas.includes(t);
  if(base && base.task === t){
   var livre = !!e.base_opcional && !!_neuroLigadas(s, e).length, nota = el('p4b_' + i);
   x.disabled = !livre; x.checked = !livre || !!e.base_ligada;
   x.closest('.sw').classList.toggle('travada', !livre);
   if(nota) nota.hidden = !livre || !!e.base_ligada;
   return;
  }
  var exigida = x.closest('.p4-ln').querySelector('[data-exigida]');
  if(exigida){ x.checked = !parada; exigida.hidden = parada }
  var levada = x.closest('.p4-ln').querySelector('[data-levada]');
  if(levada && !exigida && levada.hidden === !!levadas[t]){
   levada.hidden = !levadas[t]; x.disabled = !!levadas[t]; x.closest('.sw').classList.toggle('travada', !!levadas[t]);
  }
  if(x.disabled && !levadas[t]) return;
  x.checked = !!on[t] && !parada;
  if(e.achados && x.closest('.p4-anat')) return;
  tot++; if(x.checked) n++;
 });
 Array.prototype.forEach.call(tr.querySelectorAll('input.p4-prot-ck'), function(x){
  x.checked = !!_ligadoNaChave(s, e, x.getAttribute('data-prot'));
 });
 _acertarVertebras(tr, s, e);
 _acertarOpcoes(tr, s, e);
 _acertarPecas(tr, s, e);
 Array.prototype.forEach.call(tr.querySelectorAll('input.p4-p3d-ck'), function(x){
  x.checked = !e.livre && !!(e.p3d || {})[x.getAttribute('data-p3d')];
 });
 var ppCk = tr.querySelector('input.p4-pp-ck'), ppAt = e.livre ? null : _ppDaSerie(s, e);
 if(ppCk){
  ppCk.checked = !e.achados && !!(e.livre || ppAt);
  tr.querySelector('select.p4-pp-sel').value = ppAt ? ppAt.id : '';
 }
 _acertarAchados(i, tr, e);
 var mini = tr.querySelector('.effort-miniform');
 if(mini) window.radaiMiniAtualizar(mini,esforcoDaSerie(s,e));
 var c = el('p4n_' + i);
 if(c) c.textContent = n + '/' + tot;
}

var PREV_T = {}, PREV_SEQ = {}, PREV_ULT = {};
var ESQUELETO_ENTREGA = '<div class="ui-esqueleto ui-esq-l"></div>'.repeat(3);
function invalidarPrevia(i){
 var s = SERIES[i], k = chaveDe(s), e = escolhaDe(s);
 delete PREV_ULT[k];
 delete e.destinos_complementos;
 delete e.coracao_na_entrega;
 var alvo = el('p4e_' + i), anuncio = el('p4v_' + i);
 if(alvo){
  alvo.setAttribute('aria-busy', 'true');
  uiHTML(alvo, ESQUELETO_ENTREGA);
 }
 if(anuncio) anuncio.textContent = '';
}
function _indiceDaChave(k){
 for(var i = 0; i < SERIES.length; i++) if(chaveDe(SERIES[i]) === k) return i;
 return -1;
}
function pedirPrevia(i){
 var s = SERIES[i]; if(!s) return;
 var k = chaveDe(s);
 pedirSequencias(i);
 var alvo = el('p4e_' + i); if(alvo) alvo.classList.add('carregando');
 clearTimeout(PREV_T[k]);
 var seq = PREV_SEQ[k] = (PREV_SEQ[k] || 0) + 1;
 PREV_T[k] = setTimeout(function(){
  var j0 = _indiceDaChave(k); if(j0 < 0) return;
  fetch('/api/lote/previa_da_entrega', {method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({serie: payloadDaSerie(SERIES[j0])})})
  .then(function(r){ return r.json() }).then(function(d){
   if(PREV_SEQ[k] !== seq) return;
   PREV_ULT[k] = d;
   var j = _indiceDaChave(k); if(j >= 0) _pintarEntregas(j, d);
  }).catch(function(x){
   if(PREV_SEQ[k] !== seq) return;
   var j = _indiceDaChave(k); if(j >= 0) _pintarEntregas(j, {erro: String(x)});
  });
 }, 260);
}
function _condHTML(it){
 return (it.condicao ? '<span class="oar-cond" data-radai-frase>' + esc(it.condicao) + '</span>' : '')
  + (it.variante ? '<span class="oar-cond oar-var' + (it.pericardio === false ? ' sem' : '')
     + '" data-radai-frase>' + esc(it.variante) + '</span>' : '');
}
function _tagHTML(it, fora, levada){
 var nome = esc(it.nome || it.chave);
 if(fora){
  var rv = _nomeNaTela('Incluir %s na entrega').replace('%s', it.nome || it.chave);
  return '<span class="oar-tag fora" role="listitem"><span class="oar-nome">' + nome + '</span>' + _condHTML(it)
   + '<button type="button" class="oar-volta" data-oar-volta="' + esc(it.chave) + '"'
   + ' aria-label="' + esc(rv) + '" title="' + esc(rv) + '">+</button></span>';
 }
 var rx = _nomeNaTela('Remover %s da entrega').replace('%s', it.nome || it.chave);
 return '<span class="oar-tag" role="listitem"><span class="oar-nome">' + nome + '</span>' + _condHTML(it)
   + (levada ? '</span>' : '<button type="button" class="oar-x" data-oar-x="' + esc(it.chave) + '"'
   + ' aria-label="' + esc(rx) + '" title="' + esc(rx) + '">&times;</button></span>');
}
function _porNome(a, b){
 return String(a.nome || a.chave).localeCompare(String(b.nome || b.chave), 'en', {numeric: true, sensitivity: 'base'});
}
// Os achados do encéfalo só têm rede para RM. A TC de crânio diz isso e aponta a RM que já está na lista.
function _rmDoCranioHTML(s){
 var e = escolhaDe(s);
 if(modalidadeDe(s) !== 'CT' || !(e.prot.cranio || (modoDe(s) === 'perso' && tasksLigadas(s, e).cranio_ct))) return '';
 var rms = SERIES.filter(function(o){return !o.carregando && modalidadeDe(o) === 'MR'}), daqui = rms.filter(function(o){return estudoDe(o) === estudoDe(s)});
 var mesmo = daqui.length > 0, lista = mesmo ? daqui : rms.filter(function(o){return s.pid && o.pid === s.pid});
 var nomes = lista.slice(0, 4).map(function(o){return o.desc || o.curto || ''}).filter(Boolean).join(', ') + (lista.length > 4 ? '…' : '');
 return '<p class="ent-nota" data-ent-rm><span data-radai-frase>Na TC sai a anatomia do encéfalo. Metástases, gliomas e meningiomas são procurados só em RM.</span> '
  + (lista.length ? esc(_nomeNaTela(mesmo ? 'RM do mesmo estudo: %s' : 'RM do mesmo paciente: %s').replace('%s', nomes))
     : '<span data-radai-frase>Não há RM deste paciente nesta lista.</span>') + '</p>';
}
function _minutosPorPlaca(m){ return Object.keys(m||{}).map(function(k){return k.toUpperCase()+' ~'+m[k]+' min'}) }
function custo3dHTML(c){
 if(!c) return '';
 var tempos=_minutosPorPlaca(c.minutos);
 return '<p class="ent-nota">'+esc(c.tasks)+' tasks · '+esc(c.bases)+' <span data-radai-frase>bases equivalentes</span>'
  +' · <span data-radai-frase>Inferência de referência</span> (35 Mvox): '+esc(tempos.join(' / '))+'</p>';
}
function _pintarEntregas(i, d, focar){
 var alvo = el('p4e_' + i); if(!alvo) return;
 var at = document.activeElement, foco = focar || null;
 if(!foco && at && alvo.contains(at)){
  foco = at.getAttribute('data-oar-x') ? ['data-oar-x', at.getAttribute('data-oar-x')]
       : (at.getAttribute('data-oar-volta') ? ['data-oar-volta', at.getAttribute('data-oar-volta')] : null);
 }
 alvo.classList.remove('carregando');
 alvo.setAttribute('aria-busy', 'false');
 if(!d || d.erro){
  uiHTML(alvo, '<p class="ent-erro">' + esc('ERRO: ' + ((d && d.erro) || '')) + '</p>');
  return;
 }
 var h = custo3dHTML(d.custo_3d) + '<ul class="ent-arqs">';
 var comparadores = [];
 (d.arquivos || []).forEach(function(a){
  var n = a.estruturas ? a.estruturas.length : a.n;
  if(a.estruturas) comparadores.push(a);
  h += '<li class="ent-arq' + (a.entregue ? ' entregue' : '') + '" data-ent-cod="' + esc(a.cod || '') + '">'
     + '<span class="ent-rot">' + esc(a.nome || a.cod)
     + (n != null ? ' <span class="ent-n">' + esc(_nomeNaTela('%s estruturas').replace('%s', n)) + '</span>' : '')
     + (a.cod === 'full' ? ' <span class="ent-n" data-radai-frase>anatomia após o pós-processamento</span>' : '')
     + '</span><code class="ent-nome">' + esc(a.arquivo || '') + '</code></li>';
 });
 h += '</ul>';
 (d.avisos_protocolo || []).forEach(function(aviso){ h += '<p class="ent-nota" role="status">' + esc(aviso) + '</p>' });
 if(d.minutos_das_drenagens)
  h += '<p class="ent-nota">' + esc(_nomeNaTela('Tempo a mais das drenagens da mama, estimado: %s.').replace('%s', _minutosPorPlaca(d.minutos_das_drenagens).join(' / '))) + '</p>';
 var tn = d.tempo_do_neuro;
 if(tn) h += '<p class="ent-nota">' + esc(_nomeNaTela('Tempo a mais do NEURO RT nesta série: cerca de %s min.').replace('%s', tn.minutos))
  + (tn.medido ? '' : ' <span data-radai-frase>Estimativa inicial. Depois da primeira vez, vale o tempo medido nesta estação.</span>') + '</p>';
 h += _rmDoCranioHTML(SERIES[i]);
 var oar = d.oar || {};
 var serie = SERIES[i], escolha = escolhaDe(serie);
 var destinos = (oar.estruturas || []).map(function(it){return String(it.chave || '').toLowerCase()});
 var previsto = d.complementos_previstos || {};
 escolha.coracao_na_entrega = d.coracao_na_entrega;
 escolha.paradas = d.tasks_paradas || [];
 escolha.base_opcional = !!d.base_opcional;
 escolha.destinos_complementos = {
  prv_da: !!previsto.prv_da,
  moose_ribs: !!previsto.moose_ribs,
  jhu_rectum: !!previsto.jhu_rectum || (!!escolha.reto_reposto && destinos.includes('rectum'))
 };
 _acertarChaves(i);
 var levadas = _levadas(_opcDaSerie(serie) || {}, tasksLigadas(serie, escolha));
 var ests = (oar.estruturas || []).slice().sort(_porNome);
 var fora = (oar.fora || []).slice().sort(_porNome);
 h += '<div class="ent-sub"><b>' + ests.length + '</b> <span data-radai-frase>estruturas no STUDY</span></div>'
    + '<div class="oar-tags" role="list">' + ests.map(function(x){ return _tagHTML(x, false, levadas[x.chave]) }).join('') + '</div>';
 comparadores.forEach(function(a){
  h += '<div class="ent-sub ent-sub-arq"><b>' + a.estruturas.length + '</b> <span>' + esc(_nomeNaTela('estruturas em %s').replace('%s', a.nome || a.cod)) + '</span></div>'
     + '<div class="oar-tags" role="list">' + a.estruturas.slice().sort(_porNome).map(function(x){ return _tagHTML(x, false) }).join('') + '</div>';
 });
 if(fora.length)
  h += '<div class="ent-sub"><b>' + fora.length + '</b> <span data-radai-frase>fora da entrega</span></div>'
     + '<div class="oar-tags" role="list">' + fora.map(function(x){ return _tagHTML(x, true) }).join('') + '</div>';
 if(d.nota) h += '<p class="ent-nota" data-radai-frase>' + esc(d.nota) + '</p>';
 uiHTML(alvo, h);
 var viva = el('p4v_' + i);
 if(viva){
  var fv = _nomeNaTela('%s estruturas na entrega, %s fora').replace('%s', ests.length)
            .replace('%s', fora.length);
  if(window.uiTexto) window.uiTexto(viva, fv); else viva.textContent = fv;
 }
 if(foco){
  var b = alvo.querySelector('[' + foco[0] + '="' + foco[1] + '"]')
       || (foco[2] != null ? alvo.querySelectorAll('[data-oar-x]')[foco[2]] : null)
       || alvo.querySelector('[data-oar-x]') || alvo.querySelector('[data-oar-volta]');
  if(b){ try{ b.focus({preventScroll: true}) }catch(x){ b.focus() } }
 }
 try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(x){}
}
function _tirarDoOar(bt, tirar){
 var cx = bt.closest('.p4'); if(!cx) return;
 var i = parseInt(cx.getAttribute('data-i'), 10), s = SERIES[i]; if(!s) return;
 var e = escolhaDe(s), k = bt.getAttribute(tirar ? 'data-oar-x' : 'data-oar-volta');
 var lista = Array.prototype.slice.call(cx.querySelectorAll(tirar ? '[data-oar-x]' : '[data-oar-volta]'));
 var pos = lista.indexOf(bt);
 e.oar_fora[k] = !!tirar;
 if(k === 'rectum') e.reto_reposto = !tirar;
 if(k === 'prv_da'){
  (e.complementos || (e.complementos={}))[k] = !tirar;
  e.marcadas[k] = !tirar;
 }
 var ult = PREV_ULT[chaveDe(s)];
 if(ult && ult.oar){
  var d = JSON.parse(JSON.stringify(ult)), de = tirar ? 'estruturas' : 'fora',
      para = tirar ? 'fora' : 'estruturas', it = null;
  d.oar[de] = (d.oar[de] || []).filter(function(x){ if(x.chave === k){ it = x; return false } return true });
  if(it) (d.oar[para] = d.oar[para] || []).push(it);
  PREV_ULT[chaveDe(s)] = d;
  _pintarEntregas(i, d, tirar ? ['data-oar-x', '', Math.max(0, Math.min(pos, lista.length - 2))]
                             : ['data-oar-x', k]);
 }
 pedirPrevia(i);
 pintarCarrinho();
}

@TASKHELPJS@
function _ajudaDoPainel(q){
 var cx = q.closest('.p4'); if(!cx) return;
 var s = SERIES[parseInt(cx.getAttribute('data-i'), 10)]; if(!s) return;
 var d = _opcDaSerie(s) || {}, tipo = q.getAttribute('data-p4-aj'), cod = q.getAttribute('data-cod');
 function abrir(o){
  var figuras = (d.figuras_da_ajuda || {})[o.figuras || cod] || [];
  uiAbrirAjudaIlustrada({titulo: o.titulo, html: '<div class="tk-b">' + o.html + _figurasHTML(figuras) + (o.depois || '') + '</div>',
                         figuras: figuras}, q);
 }
 if(tipo === 'task'){
  uiAbrirFichaDaTask((d.base_item && d.base_item.task === cod) ? d.base_item : _porTask(d)[cod], q);
  return;
 }
 if(tipo === 'prot'){
  var p = _protocolo(s, _ligadoNaChave(s, escolhaDe(s), cod) || cod);
  if(!p) return;
  var por = _porTask(d), nomes = (p.tasks || []).concat(p.motores || []).map(function(x){
   return (por[x] && por[x].rotulo) || x });
  abrir({titulo: p.rotulo || p.cod, figuras: cod === 'mama' && _drenagensDaMama(s, escolhaDe(s)).length ? 'mama_drenagens' : p.cod,
   html: (p.ajuda ? ('<p data-radai-frase>' + esc(p.ajuda) + '</p>') : '')
    + (cod === 'mama' ? '<p data-radai-frase>Incluir drenagens acrescenta, do lado ligado, os níveis I, II com o interpeitoral, III e IV da axila, a mamária interna e a união deles.</p>'
     + VASOS_NA_AJUDA + '<p data-radai-frase>Não há rede treinada para esses níveis. São rascunhos feitos por regras anatômicas, para revisão médica. A descrição de cada estrutura no RTSTRUCT diz os limites usados.</p>' : p.pecas ? VASOS_NA_AJUDA : ''),
   depois: '<div class="tk-sec"><span class="tk-k" data-radai-frase>ligar este protocolo liga</span>'
    + _chipsHTML(nomes) + '</div>'});
  return;
 }
 if(tipo === 'peca'){
  var pc = d.protocolos.reduce(function(a, p){return a || (p.pecas || []).find(function(x){return x.cod === cod})}, null);
  if(pc) abrir({titulo: pc.rotulo, figuras: 'peca_' + cod, html: '<p data-radai-frase>' + esc(pc.ajuda) + '</p>', depois: _chipsHTML(pc.nomes)});
  return;
 }
 if(tipo === 'p3d'){
  var q3 = null; (d.protocolos_3d || []).forEach(function(x){ if(x.cod === cod) q3 = x });
  if(!q3) return;
  abrir({titulo: q3.rotulo || q3.cod,
   html: custo3dHTML(q3.custo) + (q3.ajuda ? ('<p data-radai-frase>' + esc(q3.ajuda) + '</p>') : '')});
  return;
 }
 if(tipo === 'grav'){
  abrir(cod === 'full' ? {titulo: 'FULL',
   html: '<p data-radai-frase>Grava um RTSTRUCT a mais com todas as estruturas potenciais das tarefas processadas nesta série: cada parte (lobos, costelas, vértebras) e os compostos, com o pós-processamento.</p>'
    + '<p data-radai-frase>É o conjunto de estudo e revisão. O arquivo é grande e aumenta o tempo de gravação e de importação no TPS.</p>'
    + (modalidadeDe(s) === 'CT' ? '<p data-radai-frase>O AUTO e o FULL não levam próstata, vesículas seminais, loja prostática nem útero: eles saem pelo protocolo Próstata ou Pelve Ginecológica.</p>' : '')}
   : {titulo: 'STUDY',
   html: '<p data-radai-frase>Sempre gravado. É a entrega voltada para radioterapia: os órgãos de risco e as estruturas pedidas pelos protocolos e tarefas desta série, com o acabamento clínico e os nomes TG-263.</p>'
    + '<p data-radai-frase>Cada chave ligada nesta coluna acrescenta um RTSTRUCT separado; o STUDY não recebe as estruturas dos outros arquivos.</p>'});
  return;
 }
 if(tipo === 'pp'){
  abrir({titulo: 'Protocolo próprio',
   html: '<p data-radai-frase>Personalizado vale só para esta série: mexa nas tarefas e o resto continua como estava.</p>'
    + '<p data-radai-frase>Os protocolos da estação ficam em Configurações, Estruturas e Protocolos. É lá que você edita, apaga ou cria outros.</p>'
    + '<p data-radai-frase>As tarefas que o protocolo da estação exige ficam ligadas e travadas.</p>'});
  return;
 }
 if(tipo === 'achados'){
  abrir({titulo: 'Protocolos de achados',
   html: '<p data-radai-frase>Para quem quer só os achados ou as drenagens. A base e as outras tarefas saem da lista e do arquivo. As redes de que a tarefa depende rodam, mas não entram no arquivo.</p>'
    + '<p data-radai-frase>Ao desligar, volta a escolha que estava aqui antes.</p>'
    + '<p data-radai-frase>Se a série já tem contornos do RadAI, o arquivo novo substitui o anterior. Para ter anatomia e achados juntos, use um protocolo e marque o achado nele.</p>'
    + (modalidadeDe(s) === 'CT' ? '<p data-radai-frase>Metástases cerebrais, gliomas e meningiomas são procurados em RM. Selecione a série de RM do mesmo estudo.</p>'
       + '<p data-radai-frase>Os resultados exigem revisão médica. A ausência de contorno não exclui nódulos.</p>'
       : '<p data-radai-frase>Os resultados exigem revisão médica. A ausência de contorno não exclui lesão.</p>')});
  return;
 }
 if(tipo === 'comp'){
  var c = null; (d.comparacao || []).forEach(function(x){ if(x.cod === cod) c = x });
  if(!c) return;
  var h = '';
  var av = [];
  if(c.disponivel === false && c.porque_nao) av.push(c.porque_nao);
  if(c.instalado === false) av.push('não instalado');
  if(av.length) h += '<div class="tk-avisos">' + av.map(function(a){
   return '<div data-radai-frase>' + esc(a) + '</div>' }).join('') + '</div>';
  h += '<p data-radai-frase>Cada comparador ligado grava um RTSTRUCT próprio, com o nome do modelo no arquivo e em cada estrutura.</p>';
  abrir({titulo: c.rotulo || c.cod, html: h,
   depois: c.licenca ? '<div class="tk-l"><span class="tk-k" data-radai-frase>licença</span>'
                  + '<span class="tk-v">' + esc(c.licenca) + '</span></div>' : ''});
 }
}

document.addEventListener('change', function(ev){
 var t = ev.target; if(!t || !t.classList) return;
 if(t.classList.contains('md-sel')){ _mudouModo(t); return }
 var cx = t.closest && t.closest('.p4'); if(!cx) return;
 var i = parseInt(cx.getAttribute('data-i'), 10), s = SERIES[i];
 if(!s) return;
 var e = escolhaDe(s), tinhaPp = !e.livre && !!e.pp;
 var recriar = false, voltou = false;
 if(e.achados && ['p4-p3d-ck', 'p4-pp-ck', 'p4-pp-sel', 'p4-prot-ck'].some(function(c){return t.classList.contains(c)})){
  // GUARDA: ligar outra chave da coluna sai dos achados antes; se era a que já valia, basta devolvê-la.
  ligarAchados(s, e, false);
  voltou = t.classList.contains('p4-pp-ck') ? e.livre || !!e.pp
   : t.classList.contains('p4-p3d-ck') ? !!e.p3d[t.getAttribute('data-p3d')]
   : t.classList.contains('p4-prot-ck') && !!_ligadoNaChave(s, e, t.getAttribute('data-prot'));
 }
 if(voltou) recriar = false;
 else if(t.classList.contains('p4-ac-ck')) ligarAchados(s, e, t.checked);
 else if(t.classList.contains('p4-p3d-ck')){
  ligarProtocolo3d(s, e, t.getAttribute('data-p3d'), t.checked);
  recriar = true;
 }
 else if(t.classList.contains('p4-pp-ck') || t.classList.contains('p4-pp-sel')){
  var ident = cx.querySelector('select.p4-pp-sel').value, ligar = t.tagName === 'SELECT' || t.checked;
  if(ident) ligarProtocoloProprio(s, e, ligar, ident);
  else ligarSelecaoLivre(s, e, ligar);
  recriar = !!e.pp;
 }
 else if(t.classList.contains('p4-full-ck')) e.anatomia_geral_full = t.checked;
 else if(t.classList.contains('p4-prot-ck')) ligarProtocolo(s, e, t.getAttribute('data-prot'), t.checked);
 else if(t.classList.contains('p4-task-ck')) chaveDaTask(s, e, t.getAttribute('data-task'), t.checked);
 else if(t.classList.contains('p4-comp-ck')) mudarComparador(s,e,t.getAttribute('data-comp'),t.checked,t.getAttribute('data-grupo'));
 else return;
 if(e.achados || t.classList.contains('p4-ac-ck')) cartMsg('');
 invalidarPrevia(i);
 if(recriar || tinhaPp !== (!e.livre && !!e.pp)){
  _acertarPainel(i);
  if(t.classList.contains('p4-ac-ck')) el('perso_' + i).querySelector('.p4-ac-ck').focus({preventScroll:true});
 }
 else {
  _acertarChaves(i);
  pedirPrevia(i);
 }
 if(e.achados && t.classList.contains('p4-ac-ck')){
  // GUARDA: o cabeçalho preso da lista de séries cobre o alto da tela. Se a lista não couber inteira, vale o começo dela, com a chave à vista.
  var lista = el('perso_' + i).querySelector('.p4-tasks'), margem = parseFloat(getComputedStyle(lista).scrollMarginTop);
  lista.scrollIntoView({block:'nearest'});
  if(lista.getBoundingClientRect().top < margem) lista.scrollIntoView({block:'start'});
  var linha = el('perso_' + i).querySelector('.p4-ac-ck').closest('.p4-ln'), primeira = [].find.call(lista.querySelectorAll('[data-ln-task]'), function(x){return x.offsetHeight});
  linha.scrollIntoView({block:'nearest'});
  if(primeira && primeira.getBoundingClientRect().top < margem) lista.scrollIntoView({block:'start'});
 }
 pintarCarrinho();
});
document.addEventListener('keydown', function(ev){
 var radio = ev.target && ev.target.closest && ev.target.closest('.p4-ob[role=radio]');
 if(!radio || ['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].indexOf(ev.key) < 0) return;
 ev.preventDefault();
 // GUARDA: o apagado também recebe o foco, para o motivo ser lido. Ele só não é escolhido.
 var outro = radio.nextElementSibling || radio.previousElementSibling;
 outro.focus({preventScroll: true});
 _escolherNaChave(outro);
});
document.addEventListener('keydown', function(ev){
 var bt = ev.target && ev.target.closest && ev.target.closest('.p4-vt');
 if(!bt || ['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].indexOf(ev.key) < 0) return;
 var lista = Array.prototype.slice.call(bt.closest('.p4-vert').querySelectorAll('.p4-vt'));
 var passo = ev.key === 'ArrowLeft' || ev.key === 'ArrowUp' ? -1 : 1, outro = lista[lista.indexOf(bt) + passo];
 ev.preventDefault(); if(outro) _focarVertebra(outro);
});
document.addEventListener('keydown', function(ev){
 var bt = ev.target && ev.target.closest && ev.target.closest('.p4-vc-b');
 if(!bt || ['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].indexOf(ev.key) < 0) return;
 ev.preventDefault(); _escolherCorpo(bt.nextElementSibling || bt.previousElementSibling);
});
document.addEventListener('click', function(ev){
 var t = ev.target; if(!t || !t.closest) return;
 var vt = t.closest('.p4-vt');
 if(vt){ _marcarVertebra(vt); return }
 var vc = t.closest('.p4-vc-b');
 if(vc){ if(vc.getAttribute('aria-checked') !== 'true') _escolherCorpo(vc); return }
 var soma = t.closest('[data-peca]');
 if(soma){ _somarPeca(soma); return }
 var op = t.closest('.p4-ob');
 if(op){ _escolherNaChave(op); return }
 var aj = t.closest('[data-md-aj]');
 if(aj){ ev.preventDefault(); balaoDosModos(aj); return }
 var x = t.closest('[data-oar-x]');
 if(x){ ev.preventDefault(); _tirarDoOar(x, true); return }
 var v = t.closest('[data-oar-volta]');
 if(v){ ev.preventDefault(); _tirarDoOar(v, false); return }
 var q = t.closest('[data-p4-aj]');
 if(q){ ev.preventDefault(); _ajudaDoPainel(q); return }
 if(!t.closest('#md_balao')) fecharBalaoDosModos(false);
});


carregarOpcoes();
</script></div></body></html>"""


FRASE_DA_TELA = (u"Utilize esta ferramenta de segmentação para iniciar os "
                 u"estudos dentro do aplicativo (alimenta os módulos de "
                 u"comparação de segmentações e de reconstruções 3D).")
AJUDA_DA_TELA = (
    u"Escolha uma pasta (ou o .zip do exame), marque as séries e o modo de "
    u"cada uma, e adicione à fila. Quem inicia, pausa e cancela é a barra "
    u"à direita.",
    u"O RTSTRUCT é gravado na pasta de cada série, ao lado dos DICOMs — ele "
    u"acompanha a pasta quando ela é copiada ou importada.",
)
ALERTA_DA_TELA = (u"Não é dispositivo médico — <b>100% local</b>. Nenhuma imagem "
                  u"sai desta rede")
def _cabeca_da_tela():
    import radai_ui
    return radai_ui.cabeca_de_funcao(
        radai_ui.icone(u"rodar"), u"AutoContorno - Rodar Agora", FRASE_DA_TELA,
        radai_ui.ajuda(*AJUDA_DA_TELA), u"autocontorno")


def _alerta_da_tela():
    import radai_ui
    return radai_ui.alerta(ALERTA_DA_TELA)


def tag_da_fronteira(ident=u""):
    import radai_review
    return radai_review.tag_da_fronteira(ident)


ESCOLHA_HTML = u"""<div id="lt_form">
 <label class="cam-rot" for="pasta">Caminho — pasta, ou o <b>.zip</b> do exame</label>
 <div class="linha cam-linha">
  <input id="pasta" autofocus spellcheck="false" placeholder="C:\\...  ou  \\\\servidor\\share\\...  ou  C:\\...\\EXAME.zip">
  @FAV@
  <button id="lt_procurar" onclick="ltProcurar(this)">Procurar…</button>
  <button class="pri" onclick="varrer()">Varrer séries</button>
 </div>
 <div class="lt-filtro">@FILTRO@</div>
 <div id="msg" role="status"></div>
 <div id="lt_fora" class="lt-fora"></div>
 <div id="fpFora" class="fora-nota" style="display:none"></div>
</div>
<div id="lt_ler" hidden>
 <div id="lt_ler_cx"></div>
 <p class="lt-dica" data-radai-frase>Varrendo a pasta: o cabeçalho de cada arquivo é lido, e uma pasta grande pode levar alguns minutos.</p>
 <div class="lt-ler-bts"><button type="button" id="lt_parar" onclick="ltParar()">Parar a leitura</button></div>
</div>
"""


def _escolha():
    import radai_ui
    return ('<input id="pasta" type="hidden"><div id="msg" role="status"></div>'
            + radai_ui.formulario_carregar_imagens("cx1", titulo="Carregar imagens"))


def _pagina(estudo=False):
    import radai_ui
    import radai_task_help
    from radai_fast_ui import page as com_esforco
    css, js = u"", u""
    try:
        import radai_viewer
        css, js = radai_viewer.CSS, radai_viewer.JS
    except Exception:
        pass
    pag, cabeca = PAGINA, _cabeca_da_tela()
    if estudo:
        import radai_estudo_pagina
        pag, cabeca = radai_estudo_pagina.da_pagina(PAGINA), radai_estudo_pagina.cabeca()
        com_esforco = lambda html, caso: html
    return com_esforco(pag.replace("@VISORCSS@", css)
                  .replace("@TASKHELPCSS@", radai_task_help.CSS)
                  .replace("@TASKHELPJS@", radai_task_help.JS)
                  .replace("@VISORJS@", js)
                  .replace("@CABECA@", cabeca)
                  .replace("@ALERTA@", _alerta_da_tela())
                  .replace("@CARREGAR@", radai_ui.cartao_de_serie(
                      "cd_add", "", u"Adicionar novas séries",
                      vazio=u"Pasta com as séries",
                      chave_modulo="recon3d" if estudo else "autocontorno", numero="1", acao="novasSeries"))
                  .replace("@ESCOLHA@", _escolha()), caso=True)


def sentido_do_bilhete(b, parar=None):
    import radai_thumbnail
    from radai_dicom import verificar_leitura
    serie = radai_thumbnail.serie_do_bilhete(b, parar)
    verificar_leitura(parar)
    return radai_thumbnail.sentido_cranial(serie)


def _com_bilhete(series):
    try:
        import radai_thumbnail
    except Exception:
        return series
    for s in series or ():
        try:
            if s.get("incompleta"):
                s["b"] = None
            elif s.get("pasta") and s.get("uid"):
                s["b"] = radai_thumbnail.bilhete(s["pasta"], s["uid"])
        except Exception:
            pass
    return series


def series_da_selecao(pedidas, encontradas):
    fora, vistos = [], set()
    for p in pedidas or ():
        uid = str((p or {}).get("uid") or "")
        pasta = os.path.normcase(os.path.abspath(str((p or {}).get("pasta") or "")))
        for s in encontradas or ():
            if str(s.get("uid") or "") != uid or uid in vistos:
                continue
            sp = os.path.normcase(os.path.abspath(str(s.get("pasta") or "")))
            if sp == pasta or sp.startswith(pasta + os.sep) \
                    or pasta.startswith(sp + os.sep):
                fora.append(s)
                vistos.add(uid)
                break
    return fora


def normalizar_selecao(corpo):
    fora, vistos = [], set()
    for s in ((corpo or {}).get("series") or [])[:TETO_SELECAO]:
        if not isinstance(s, dict):
            continue
        pasta = str(s.get("pasta") or "").strip().strip('"')
        uid = str(s.get("uid") or "").strip()
        if not pasta or not uid or (pasta, uid) in vistos:
            continue
        vistos.add((pasta, uid))
        fora.append({"pasta": pasta, "uid": uid})
    return fora


TETO_SELECAO = 200
JANELAS_DO_VISOR = ("mediastino", "pulmao", "osso", "cerebro", "auto")


def _no_threadpool(fn, *a, **kw):
    from starlette.concurrency import run_in_threadpool
    return run_in_threadpool(fn, *a, **kw)


def _corpo_da_folha_do_turno():
    import radai_ui
    campos = (
        u'<div class="ov-campo">'
        u'<label class="ov-rot" for="ov_root" data-radai-frase>Pasta que o '
        u'turno varre</label>'
        u'<div id="ov_roots"><div class="ov-root"><input type="text" id="ov_root" data-ov-root="1" spellcheck="false" '
        u'autocomplete="off" aria-describedby="ov_root_laudo">'
        + radai_ui.botao_favorita(u"ov_root") +
        u'<button type="button" class="ui-bt" id="ov_root_bt" '
        u'aria-haspopup="dialog">Procurar…</button>'
        u'</div></div>'
        u'<button type="button" class="ui-bt" id="ov_root_add" '
        u'aria-label="Adicionar pasta">+</button>'
        u'<button type="button" class="ui-bt" id="ov_testar" data-radai-frase>Testar</button>'
        u'<div class="ov-laudo" id="ov_root_laudo" role="status" '
        u'aria-live="polite"></div>'
        u'<div class="ov-estacoes" id="ov_estacoes" role="status" hidden></div>'
        u'</div>'
        u'<div class="ov-dois">'
        u'<div class="ov-campo">'
        u'<span class="ov-rot" id="ov_mod_rot" data-radai-frase>Modalidades'
        u'</span>'
        u'<div class="ov-seg" id="ov_mod" role="radiogroup" '
        u'aria-labelledby="ov_mod_rot">'
        u'<button type="button" role="radio" data-ov-mod="CT" '
        u'aria-checked="true">TC</button>'
        u'<button type="button" role="radio" data-ov-mod="MR" '
        u'aria-checked="false" tabindex="-1">RM</button>'
        u'<button type="button" role="radio" data-ov-mod="CT,MR" '
        u'aria-checked="false" tabindex="-1">TC e RM</button>'
        u'</div></div>'
        u'<div class="ov-campo">'
        u'<label class="ov-rot" for="ov_dias" data-radai-frase>Dias para '
        u'trás</label>'
        u'<div class="ov-num">'
        u'<button type="button" class="ui-bt" data-ov-dias="-1" '
        u'aria-label="menos um dia">&#8722;</button>'
        u'<input id="ov_dias" type="number" min="0" max="3650" step="1" '
        u'inputmode="numeric" value="0">'
        u'<button type="button" class="ui-bt" data-ov-dias="1" '
        u'aria-label="mais um dia">+</button></div>'
        u'<span class="ov-dica" data-radai-frase>0 = todo o histórico, pela '
        u'data da série</span>'
        u'</div></div>')
    return (
        u'<template id="ov_folha_corpo"><div class="ov-form">'
        u'<p data-radai-frase>O turno entra como <b>último card da fila</b>. '
        u'Quando ela chegar nele, esta estação passa a varrer sozinha e a '
        u'pegar o caso mais recente primeiro.</p>'
        u'%(campos)s'
        u'%(fronteira)s'
        u'</div></template>'
        % {"campos": campos, "fronteira": tag_da_fronteira()})


PAGINA_VIGIA = u"""<!doctype html><html><head><meta charset="utf-8">
<title>Vigia &amp; Ronda Automática · Local Suite</title>
<style>
.ov-pagina{max-width:1320px;margin:0 auto;padding-bottom:30px}
.ov-controle{margin:0 28px 16px;padding:20px;background:var(--panel);
 border:1px solid var(--line);border-radius:var(--r-xl,18px)}
.ov-acoes{display:flex;gap:10px;flex-wrap:wrap}
.ov-acoes .ui-bt{display:inline-flex;gap:8px;align-items:center}
.ov-acoes .ui-bt:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#cd_night_tx{margin:12px 0 0;color:var(--text-muted);line-height:1.45}
@VIGIACSS@
</style></head><body><main class="ov-pagina">
@CABECA@
@WATCHER@
<section class="ov-controle" aria-labelledby="ov_h">
 <h2 class="wt-tit" id="ov_h" data-radai-frase>Ronda Automática</h2>
 <div class="ov-acoes">
  <button id="cd_night" type="button" class="ui-bt pri" onclick="folhaOvernight()">
   @ICO_LUA@<span id="cd_night_acao" data-radai-frase>Incluir Ronda Automática</span>
  </button>
  <button id="ov_interromper" type="button" class="ui-bt perigo" hidden
   onclick="ovInterromper()" data-radai-frase>Interromper Ronda Automática</button>
 </div>
 <p id="cd_night_tx" role="status" data-radai-frase>Entra como último card da fila: quando ela chegar nele, a estação passa a varrer sozinha.</p>
</section>
@ALERTA@
@FOLHA_TURNO@
<script>@VIGIAJS@</script></main></body></html>"""


CSS_VIGIA = u""".ov-form .rc-fronteira{margin-top:16px}
.ov-estacoes{margin:8px 0 0;font-size:12px;line-height:1.5;color:var(--text-dim)}
.ov-estacoes[hidden]{display:none}
.ov-estacoes p{margin:0}
.ov-estacoes .aviso{color:var(--warn,#E1B23B)}
.ov-est-titulo{color:var(--text-muted);font-weight:600}
.ov-est{margin:6px 0}
.ov-est b{color:var(--text)}
.ov-est.velha{padding:10px 12px;border-radius:var(--r-md);
 border:1px solid var(--borda-aviso,#4a3a18);background:var(--fundo-aviso,#1c1608);color:var(--text-muted)}
.ov-est-acoes{display:flex;gap:8px;flex-wrap:wrap;margin-top:9px}
.ov-form button{margin:0}
.ov-campo{margin:14px 0 0}
.ov-rot{display:block;margin:0 0 6px;font:600 10.5px/1.3 var(--font-mono);
 letter-spacing:.5px;text-transform:uppercase;color:var(--text-dim)}
.ov-root{display:flex;gap:8px;align-items:stretch}
.ov-root input{flex:1 1 auto;min-width:0}
#ov_roots{display:flex;flex-direction:column;gap:8px}
#ov_interromper[hidden]{display:none}
.ov-laudo{margin:6px 0 0;min-height:16px;font-size:11.5px;line-height:1.45;
 color:var(--text-dim)}
.ov-laudo.ok{color:var(--success,#5BC57F)}
.ov-laudo.ruim{color:var(--error,#E96A5C)}
.ov-laudo.aviso{color:var(--warn,#E1B23B)}
.ov-dois{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}
.ov-seg{display:inline-flex;border:1px solid var(--line-strong);
 border-radius:var(--r-md);overflow:hidden}
.ov-seg button{border:0;border-radius:0;padding:7px 12px;font-size:12px;
 font-weight:600;background:var(--panel-2);color:var(--text-muted);cursor:pointer}
.ov-seg button + button{border-left:1px solid var(--line-strong)}
.ov-seg button[aria-checked="true"]{background:var(--accent-soft,rgba(77,163,255,.10));
 color:var(--text);box-shadow:inset 0 -2px 0 var(--accent)}
.ov-seg button:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.ov-num{display:inline-flex;align-items:stretch}
.ov-num button{width:34px;padding:0;font-size:15px;line-height:1}
.ov-num button:first-child{border-radius:var(--r-md) 0 0 var(--r-md)}
.ov-num button:last-child{border-radius:0 var(--r-md) var(--r-md) 0}
.ov-num input{width:76px;text-align:center;border-radius:0;
 border-left:0;border-right:0}
.ov-dica{display:block;margin:6px 0 0;font-size:11px;color:var(--text-dim)}
.ov-aviso{margin:14px 0 2px;padding:9px 11px;border-radius:var(--r-md);
 border:1px solid var(--borda-aviso,#4a3a18);background:var(--fundo-aviso,#1c1608);
 color:var(--aviso,#E8A33D);font-size:12px;line-height:1.5}
.ov-aviso[hidden]{display:none}
@media (max-width:520px){.ov-dois{grid-template-columns:minmax(0,1fr)}}
"""


JS_VIGIA = u"""var NIGHT_ON = false;

var OV = {cfg: null, painel: null, laudo: null, t: null, pai: '', pasta: '',
          escuta: null, turno: false, pendente: false, rootAdiado: false,
          tremerAoAbrir: false,
          estCtl: null, estEspera: 0, vivas: {}};
function _ovQ(sel){ return document.querySelector('.ui-pnl ' + sel) }
function _ovMod(v){
 v = String(v || 'CT').toUpperCase().replace(/;/g, ',').replace(/ /g, ',')
     .split(',').filter(function(x){ return x }).sort().join(',');
 return (v === 'CT' || v === 'MR' || v === 'CT,MR') ? v : 'CT';
}
function _ovValores(){
 var r = _ovQ('#ov_root'), d = _ovQ('#ov_dias'), m = _ovQ('#ov_mod [aria-checked="true"]');
 var dias = Math.max(0, Math.min(3650, parseInt((d && d.value) || '0', 10) || 0));
 var pastas = [];
 Array.prototype.forEach.call(document.querySelectorAll('.ui-pnl [data-ov-root]'), function(e){
  var p = String(e.value || '').trim();
  if(p && !pastas.some(function(q){ return p.toLowerCase() === q.toLowerCase() })) pastas.push(p);
 });
 if(!pastas.length && r && r.value.trim()) pastas.push(r.value.trim());
 return {ROOT: pastas[0] || '', ROOTS: JSON.stringify(pastas),
         MODALITIES: m ? m.getAttribute('data-ov-mod') : 'CT',
         DAYS_BACK: String(dias)};
}
function _ovEscolherMod(v){
 Array.prototype.forEach.call(document.querySelectorAll('.ui-pnl #ov_mod [data-ov-mod]'), function(b){
  var sel = (b.getAttribute('data-ov-mod') === v);
  b.setAttribute('aria-checked', sel ? 'true' : 'false');
  b.tabIndex = sel ? 0 : -1;
 });
}
function _ovLaudo(txt, cls){
 var l = _ovQ('#ov_root_laudo'); if(!l) return;
 l.className = 'ov-laudo' + (cls ? (' ' + cls) : '');
 uiTexto(l, txt);
}
// Apenas "Testar" confere os destinos. Editar ou restaurar a lista só invalida o laudo anterior.
function _ovAlterouRaizes(){
 if(OV.teste) OV.teste.abort();
 OV.teste=null; OV.laudo=null;
 _ovLaudo('', ''); _ovEstado(); _ovVerEstacoes(600);
}
function _ovTestar(){
 _ovAlterouRaizes();
  var valores = _ovValores(), v = valores.ROOT, pastas = JSON.parse(valores.ROOTS || JSON.stringify(v ? [v] : []));
  if(!v){
   OV.laudo = {vazio: true}; _ovLaudo('Sem pasta, o turno não tem o que varrer.', 'aviso'); _ovEstado();
   if(OV.tremerAoAbrir){ OV.tremerAoAbrir = false; _ovTremerRoot() }
   return;
  }
  OV.tremerAoAbrir = false;
  _ovLaudo('conferindo a pasta…', '');
  var ctl=OV.teste=new AbortController();
  _ovEstado();
  return pastas.reduce(function(anteriores,p){
   return anteriores.then(function(laudos){
    if(ctl.signal.aborted) throw new DOMException('Abort','AbortError');
    if(laudos.some(function(l){return !l || !l.existe || !l.leitura})) return laudos;
    return fetch('/api/lote/conferir_pasta', {method:'POST',signal:ctl.signal,headers:{'Content-Type':'application/json'},
     body: JSON.stringify({caminho:p})}).then(function(r){if(!r.ok)throw Error(r.status);return r.json()})
     .then(function(d){laudos.push(d);return laudos});
   });
  },Promise.resolve([])).then(function(laudos){
   if(ctl.signal.aborted || _ovValores().ROOTS !== valores.ROOTS) return;
   var d = laudos.filter(function(l){ return !(l && l.existe && l.leitura) })[0];
   OV.laudo = d || {existe:true, leitura:true};
   if(!d) _ovLaudo('As pastas existem e leem. A escrita será conferida ao salvar.', 'ok');
   else _ovLaudo((d && (d.erro || d.aviso)) || 'Não consegui conferir a pasta.', 'ruim');
   _ovEstado();
  }).catch(function(){ if(!ctl.signal.aborted){OV.laudo = {}; _ovLaudo('Não consegui conferir a pasta.', 'ruim'); _ovEstado()} })
  .finally(function(){if(OV.teste===ctl)OV.teste=null;_ovEstado()});
}
function _ovLaudoBom(){ var l = OV.laudo; return !!(l && l.existe && l.leitura) }
function _ovTremerRoot(){
 var r = _ovQ('#ov_root');
 if(r && window.uiTremer) window.uiTremer(r);
}
function _ovConferirEscrita(v){
 if(!v.ROOT) return Promise.resolve(true);
 var pastas; try{ pastas = JSON.parse(v.ROOTS || '[]') }catch(e){ pastas = [] }
 if(!pastas.length) pastas = [v.ROOT];
 return Promise.all(pastas.map(function(p){ return fetch('/api/config/testar', {method:'POST', headers:{'Content-Type':'application/json'},
   body: JSON.stringify({caminho: p})})
  .then(function(r){ return r.json() }).then(function(d){
   if(d && d.existe && d.leitura && d.escrita) return true;
   throw new Error((d && (d.erro || d.aviso)) || 'A pasta não grava: o turno não foi salvo.');
  }) }));
}
// GUARDA: Salvar e iniciar so com o config lido e a pasta boa.
function _ovEstado(){
 var sim = document.getElementById('ui-pnl-sim');
 if(sim) sim.disabled = !(OV.cfg && _ovValores().ROOT && !OV.teste && (!OV.laudo || _ovLaudoBom()));
}
function _ovPreencher(){
 var campo=_ovQ('#ov_root');
 fetch('/api/config').then(function(r){ return r.json() }).then(function(d){
  if(!OV.escuta || !campo || _ovQ('#ov_root')!==campo) return;
  var v = (d && d.valores) || {}, p = (d && d.padroes) || {};
  var root = String(v.ROOT != null ? v.ROOT : (p.ROOT || '')).trim();
  var mod = _ovMod(v.MODALITIES != null ? v.MODALITIES : p.MODALITIES);
  var dias = String(Math.max(0, parseInt(v.DAYS_BACK != null ? v.DAYS_BACK : (p.DAYS_BACK || '0'), 10) || 0));
  var roots; try{ roots = JSON.parse(v.ROOTS || p.ROOTS || '[]') }catch(e){ roots = [] }
  if(!Array.isArray(roots)) roots = [];
  roots = [root].concat(roots).filter(function(x, i, a){ return x && a.indexOf(x) === i });
  OV.cfg = {ROOT: root, ROOTS: JSON.stringify(roots), MODALITIES: mod, DAYS_BACK: dias};
  var r = _ovQ('#ov_root'), di = _ovQ('#ov_dias');
  if(r) r.value = root;
  roots.filter(function(x){ return x !== root }).forEach(_ovAdicionarRaiz);
  if(di) di.value = dias;
  OV.tremerAoAbrir = !root;
  _ovEscolherMod(mod);
  _ovAlterouRaizes();
 }).catch(function(){
  if(OV.escuta && _ovQ('#ov_root')===campo) _ovLaudo('Não consegui ler a configuração desta estação.', 'ruim');
 });
}
function _ovAdicionarRaiz(valor){
 var lista = _ovQ('#ov_roots'); if(!lista) return;
 var linha = document.createElement('div'); linha.className = 'ov-root';
 var input = document.createElement('input'); input.type = 'text'; input.setAttribute('data-ov-root', '1');
 input.setAttribute('aria-label', 'Pasta adicional'); input.spellcheck = false; input.autocomplete = 'off';
 input.value = typeof valor === 'string' ? valor : '';
 var procurar = document.createElement('button'); procurar.type = 'button'; procurar.className = 'ui-bt';
 procurar.setAttribute('data-ov-procurar', '1'); uiTexto(procurar, 'Procurar…');
 var tirar = document.createElement('button'); tirar.type = 'button'; tirar.className = 'ui-bt';
 uiTexto(tirar, 'Remover'); tirar.onclick = function(){ linha.remove(); _ovAlterouRaizes() };
 linha.appendChild(input); linha.appendChild(procurar); linha.appendChild(tirar); lista.appendChild(linha);
 if(!valor) input.focus();
 _ovAlterouRaizes();
}
function _ovAbrirPastas(alvo){
 if(!window.uiExplorador) return;
 uiExplorador({titulo: 'Pasta que o turno varre', inicial: (alvo && alvo.value) || _ovValores().ROOT || '',
  origem: _ovQ('#ov_root_bt'),
  aoUsar: function(c){
   var r = alvo || _ovQ('#ov_root'); if(!r || !c) return;
   r.value = c; _ovAlterouRaizes();
  }});
}
function _ovLigar(){
 var v = document.querySelector('.ui-pnl-veu'); if(!v) return;
 _ovSoltar();
 var tecla = function(ev){
  if(ev.key === 'Enter'){
   ev.stopPropagation();
   var alvo = ev.target;
   if(!_ovValores().ROOT && !(alvo && alvo.matches && alvo.matches('button,a,[role]')))
    _ovTremerRoot();
   return;
  }
  var r = ev.target && ev.target.closest && ev.target.closest('#ov_mod [data-ov-mod]');
  if(r && (ev.key === 'ArrowLeft' || ev.key === 'ArrowRight')){
   ev.preventDefault();
   var bs = Array.prototype.slice.call(document.querySelectorAll('.ui-pnl #ov_mod [data-ov-mod]'));
   var k = (bs.indexOf(r) + (ev.key === 'ArrowRight' ? 1 : bs.length - 1)) % bs.length;
   _ovEscolherMod(bs[k].getAttribute('data-ov-mod')); bs[k].focus(); _ovEstado();
  }
 };
 var clique = function(ev){
  var t = ev.target; if(!t || !t.closest) return;
  var m = t.closest('#ov_mod [data-ov-mod]');
  if(m){ _ovEscolherMod(m.getAttribute('data-ov-mod')); _ovEstado(); return }
  var dd = t.closest('[data-ov-dias]');
  if(dd){
   var di = _ovQ('#ov_dias');
   if(di) di.value = String(Math.max(0, Math.min(3650,
     (parseInt(di.value, 10) || 0) + parseInt(dd.getAttribute('data-ov-dias'), 10))));
   _ovEstado(); return;
  }
  if(t.closest('#ov_root_bt')){ _ovAbrirPastas(); return }
  if(t.closest('#ov_root_add')){ _ovAdicionarRaiz(); return }
  if(t.closest('#ov_testar')){ _ovTestar(); return }
  var procurar = t.closest('[data-ov-procurar]');
  if(procurar){ _ovAbrirPastas(procurar.closest('.ov-root').querySelector('[data-ov-root]')); return }
 };
 var digito = function(ev){
  var t = ev.target; if(!t) return;
  if(t.id === 'ov_root' || t.hasAttribute('data-ov-root')) _ovAlterouRaizes();
  else if(t.id === 'ov_dias') _ovEstado();
 };
 v.addEventListener('keydown', tecla, true);
 v.addEventListener('click', clique);
 v.addEventListener('input', digito);
 OV.escuta = {v: v, tecla: tecla, clique: clique, digito: digito};
}
function _ovSoltar(){
 if(OV.teste){ OV.teste.abort(); OV.teste=null }
 _ovPararEstacoes();
 var e = OV.escuta; if(!e) return;
 e.v.removeEventListener('keydown', e.tecla, true);
 e.v.removeEventListener('click', e.clique);
 e.v.removeEventListener('input', e.digito);
 OV.escuta = null;
}
function _ovTravarSalvar(){
 var sim = document.getElementById('ui-pnl-sim');
 if(sim) sim.disabled = true;
}
function _ovSemBotao(){
 var sim = document.getElementById('ui-pnl-sim');
 if(sim) sim.disabled = false;
 _ovSoltar();
}
function folhaOvernight(){
 if(NIGHT_ON){ _ovJaNaFila(); return }
 var corpo = document.getElementById('ov_folha_corpo');
 OV.cfg = null; OV.laudo = null; OV.tremerAoAbrir = false; OV.vivas = {};
 OV.painel = uiPainel({
  titulo: 'Incluir Ronda Automática',
  html: corpo ? corpo.innerHTML : '',
  ok: 'Salvar e incluir na fila',
  cancelar: 'Cancelar',
  debaixo: true,
  fecharFora: false,
  aoSim: function(){ var v = _ovValores();
                     _ovSemBotao(); ovIniciar(true, v) },
  aoNao: function(){ _ovSemBotao() }
 });
 _ovTravarSalvar();
 _ovLigar();
 var fav = _ovQ('[data-ui-fav]');
 if(fav && window.uiFavoritaLigar) uiFavoritaLigar(fav);
 _ovPreencher();
 if(window.uiRevelar) window.uiRevelar(_ovQ('.ov-form'), true);
 try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(x){}
}
function _ovPararEstacoes(){
 clearTimeout(OV.estEspera);
 if(OV.estCtl) OV.estCtl.abort();
 OV.estCtl = null;
}
// GUARDA: aqui só se lê a pasta de presença das estações; a pasta do turno só é conferida pelo «Testar».
function _ovVerEstacoes(espera, tentativa){
 _ovPararEstacoes();
 var alvo = _ovQ('#ov_estacoes'); if(!alvo) return;
 var pastas = JSON.parse(_ovValores().ROOTS);
 alvo.hidden = !pastas.length;
 if(!pastas.length || document.hidden) return;
 _ovEstacoesFrase(alvo, 'Conferindo se há outra estação rodando nesta pasta…');
 OV.estEspera = setTimeout(function(){ _ovPedirEstacoes('', {raizes: pastas}, tentativa || 0) }, espera);
}
function _ovPedirEstacoes(rota, pedido, tentativa){
 var alvo = _ovQ('#ov_estacoes'), ctl = OV.estCtl = new AbortController();
 return fetch('/api/overnight/estacoes' + rota, {method:'POST', signal:ctl.signal,
  headers:{'Content-Type':'application/json'}, body: JSON.stringify(pedido)})
 .then(function(r){ if(!r.ok) throw Error(r.status); return r.json() }).catch(function(){ return {} })
 .then(function(d){
  if(ctl.signal.aborted || OV.estCtl !== ctl || !alvo.isConnected) return;
  OV.estCtl = null;
  if(d.codigo === 'ocupado' && tentativa < 3){ _ovVerEstacoes(1200, tentativa + 1); return }
  d.limpar = pedido.estacoes;
  _ovPintarEstacoes(alvo, pedido, d);
 });
}
function _ovEstacoesFrase(alvo, frase, classe){
 var p = document.createElement('p');
 p.className = classe || ''; uiTexto(p, frase); alvo.replaceChildren(p);
 if(window.radaiRetraduzir) window.radaiRetraduzir();
}
function _ovTempoSemSinal(min){
 return min < 60 ? Math.round(min) + ' min' : min < 2880 ? Math.round(min / 60) + ' h' : Math.round(min / 1440) + ' d';
}
function _ovPintarEstacoes(alvo, pedido, d){
 var es = d.estacoes || [], varias = pedido.raizes.length > 1;
 if(!d.ok || (!es.length && (d.sem_acesso || []).length)){
  _ovEstacoesFrase(alvo, 'Não consegui abrir a pasta para ver as outras estações.', 'aviso'); return;
 }
 if(!es.length && (d.nuvem || []).length){
  _ovEstacoesFrase(alvo, 'Esta pasta sincroniza com a nuvem. Nela, uma estação não avisa a outra.', 'aviso'); return;
 }
 if(!es.length){
  _ovEstacoesFrase(alvo, varias ? 'Nenhuma outra estação está rodando nestas pastas.'
                                : 'Nenhuma outra estação está rodando nesta pasta.'); return;
 }
 function por(pai, tag, frase, classe){
  var e = document.createElement(tag); e.className = classe || ''; uiTexto(e, frase); pai.append(e, ' '); return e;
 }
 function duvidosa(m){ return m.confirmar && !OV.vivas[m.maquina] }
 function identificar(m){
  var li = por(alvo, 'div', '', 'ov-est'), linha = por(li, 'p', '');
  por(linha, 'b', m.maquina);
  if(m.turno_desde){
   por(linha, 'span', 'desde');
   por(linha, 'span', new Date(m.turno_desde * 1000).toLocaleString(document.documentElement.lang || navigator.language,
    {day:'2-digit', month:'2-digit', hour:'2-digit', minute:'2-digit'}));
  }
  if(m.parada){ por(linha, 'span', 'sem sinal há'); por(linha, 'span', _ovTempoSemSinal(m.muda_min)) }
  if(varias) por(linha, 'span', m.raiz);
  return li;
 }
 alvo.replaceChildren();
 var rodando = es.filter(function(m){ return !duvidosa(m) });
 if(rodando.length){
  por(alvo, 'p', varias ? 'Outras estações rodando nestas pastas' : 'Outras estações rodando nesta pasta', 'ov-est-titulo');
  rodando.forEach(identificar);
  por(alvo, 'p', 'Elas dividem o trabalho: a série que uma começou, a outra não pega.');
 }
 es.filter(duvidosa).forEach(function(m){
  var li = identificar(m); li.className = 'ov-est velha';
  por(li, 'p', 'O Vigia desta estação foi aberto há mais de 24 horas e parou de dar sinal. Ela ainda está rodando, ou é resquício de um encerramento e posso limpar?');
  if((d.limpar || []).indexOf(m.maquina) >= 0)
   por(li, 'p', 'Não consegui limpar: a estação voltou a dar sinal ou a pasta não aceita a exclusão.', 'aviso');
  var acoes = por(li, 'div', '', 'ov-est-acoes');
  var viva = por(acoes, 'button', 'Ainda está rodando', 'ui-bt'), limpar = por(acoes, 'button', 'É resquício, limpar', 'ui-bt');
  viva.type = limpar.type = 'button';
  viva.onclick = function(){ OV.vivas[m.maquina] = true; _ovPintarEstacoes(alvo, pedido, d) };
  limpar.onclick = function(){
   viva.disabled = limpar.disabled = true; _ovPararEstacoes();
   _ovPedirEstacoes('/limpar', {raizes: pedido.raizes, estacoes: [m.maquina]}, 3);
  };
 });
 if(window.radaiRetraduzir) window.radaiRetraduzir();
}
document.addEventListener('ui-fechar-leituras', function(ev){
 if(ev.target.contains(_ovQ('#ov_estacoes'))) _ovPararEstacoes();
});
document.addEventListener('visibilitychange',function(){
 if(!OV.escuta) return;
 if(document.hidden){ _ovPararEstacoes(); if(OV.teste)_ovAlterouRaizes() }
 else _ovVerEstacoes(0);
});
window.addEventListener('pagehide',_ovSoltar);
function _ovCard(txt){ var tx = document.getElementById('cd_night_tx'); if(tx && txt) uiTexto(tx, txt) }
function _ovErro(msg){
 var fala = window.radaiFala, motivo = String(msg || '');
 function caixa(){ uiPainel({titulo: 'Ronda Automática', corpo: motivo, ok: 'Fechar', so_ok: true}) }
 if(!fala || !fala.dizer) return caixa();
 fala.dizer('vigia.falhou', {motivo: window.radaiFrase ? radaiFrase(motivo) : motivo})
  .then(function(disse){ if(!disse) caixa() }, caixa);
}
function _ovCalarErro(){ if(window.radaiFala) radaiFala.calar('vigia.falhou') }
function ovIniciar(salvar, valores){
 var v = valores || _ovValores();
 _ovCard('Preparando a Ronda Automática…');
 _ovCalarErro();
 var passo = Promise.resolve(true);
 if(salvar){
  passo = _ovConferirEscrita(v).then(function(){
   return fetch('/api/config', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({valores: v, confirmar_root: true})});
  })
  .then(function(r){ return r.json() }).then(function(r){
   if(!r || !r.ok) throw new Error((r && r.erro) || 'Não consegui gravar a configuração.');
   if(!(r.salvos || []).length) return true;
   return fetch('/api/reiniciar', {method:'POST'}).then(function(){ return true });
  });
 }
 passo.then(function(){ return _ovPorNaFila(v) })
  .catch(function(e){ filaEstado(); _ovErro((e && e.message) || e) });
}
function _ovPorNaFila(temporarios){
 return filaOvernight(true,temporarios).then(function(d){
  if(!d || d.erro) throw new Error((d && d.erro) || 'Não consegui incluir o turno na fila.');
  _ovCard('Na fila, aguardando INICIAR.');
  clearTimeout(OV.lembrete);
  OV.lembrete = setTimeout(function(){
   if(OV.semIniciar && window.radaiFala) radaiFala.dizer('vigia.falta_iniciar');
  }, 20000);
 });
}
function _ovTextoAberto(){
 if(OV.rootAdiado)
  return 'Ronda Automática aberta: a pasta nova vale a partir do próximo turno, e este segue na pasta em que abriu. Clique para encerrar.';
 return OV.pendente
  ? 'Ronda Automática aberta: a configuração nova vale quando a série em curso terminar. Clique para encerrar.'
  : 'Ronda Automática aberta: a estação está varrendo sozinha. Clique para encerrar.';
}
function _ovJaNaFila(){
 fetch('/api/status').then(function(r){ return r.json() }).catch(function(){ return {} })
 .then(function(st){
  if(!(st && st.overnight)){ filaOvernight(false); return }
  uiConfirmar({
   fala: 'vigia.encerrar_turno', sim: 'encerrar',
   titulo: 'Encerrar a Ronda Automática',
   corpo: 'A série em curso termina e a estação deixa de varrer sozinha.',
   ok: 'Encerrar o turno',
   aoSim: function(){
    fetch('/api/overnight/encerrar', {method:'POST'}).then(function(r){ return r.json() })
    .catch(function(){ return {} }).then(function(){ OV.turno = false; filaOvernight(false) });
   }
  });
 });
}
function ovInterromper(){
 uiConfirmar({fala:'vigia.interromper_turno', sim:'interromper', titulo:'Interromper Ronda Automática',
  corpo:'A série em curso será interrompida; as concluídas serão preservadas.',
  ok:'Interromper', perigo:true, aoSim:function(){
   _ovCalarErro();
   fetch('/api/overnight/interromper', {method:'POST'}).then(function(r){return r.json()})
    .then(function(d){ if(d && d.ok){ OV.turno=false; filaOvernight(false) } })
    .catch(function(e){ _ovErro(String(e)) });
  }});
}

function filaOvernight(){
 var quero = (arguments.length ? !!arguments[0] : !NIGHT_ON);
 var corpo = {ligado:quero};
 if(quero && arguments[1])corpo.temporarios=arguments[1];
 return fetch('/api/fila/overnight',{method:'POST',
  headers:{'Content-Type':'application/json'},
  body:JSON.stringify(corpo)})
 .then(function(r){return r.json()}).then(function(d){
  filaEstadoPintar(d);
  if(typeof radaiFilaPintar === 'function') radaiFilaPintar(d);
  return d;
 }).catch(function(){ return null });
}
function filaEstadoPintar(d){
 var L = (d && d.cards) || [], r = (d && d.resumo) || {};
 var cardTurno = null;
 L.forEach(function(c){ if(c.tipo === 'overnight') cardTurno = c });
 NIGHT_ON = !!cardTurno;
 if(!NIGHT_ON){ OV.turno = false; OV.pendente = false; OV.rootAdiado = false }
 if(cardTurno && cardTurno.estado === 'rodando') OV.turno = true;
 OV.semIniciar = !!(cardTurno && cardTurno.estado === 'esperando' && !cardTurno.iniciar_pedido);
 if(!OV.semIniciar && window.radaiFala) radaiFala.calar('vigia.falta_iniciar');
 var parar = document.getElementById('ov_interromper'); if(parar) parar.hidden = !(NIGHT_ON && OV.turno);
 var acao = document.getElementById('cd_night_acao'), tx = document.getElementById('cd_night_tx');
 if(acao) uiTexto(acao, OV.turno ? 'Encerrar o turno'
   : (NIGHT_ON ? 'Retirar da fila' : 'Incluir Ronda Automática'));
 if(tx) uiTexto(tx, (NIGHT_ON && OV.turno)
   ? _ovTextoAberto()
   : (cardTurno && cardTurno.estado === 'falhou'
      ? 'O turno não abriu: o motivo está no card da fila e no log. Clique para tirar.'
      : (NIGHT_ON
         ? (!cardTurno.iniciar_pedido ? 'Na fila, aguardando INICIAR.' : 'Na fila, como último card. Clique para tirar.')
         : 'Entra como último card da fila: quando ela chegar nele, a '
           + 'estação passa a varrer sozinha.')));
}
var filaVigiaCtl=null, filaVigiaPendente=false;
function pararEstadoTurno(){filaVigiaPendente=false;if(filaVigiaCtl)filaVigiaCtl.abort();filaVigiaCtl=null;}
document.addEventListener('visibilitychange',function(){if(document.hidden)pararEstadoTurno();else filaEstado()});
window.addEventListener('pagehide',pararEstadoTurno);
function filaEstado(){
 if(document.hidden)return;
 if(filaVigiaCtl){filaVigiaPendente=true;return}
 var ctl=filaVigiaCtl=new AbortController();
 fetch('/api/fila',{signal:ctl.signal}).then(function(r){return r.json()})
  .then(function(d){
   if(ctl.signal.aborted)return;
   filaEstadoPintar(d);
   if(ctl.signal.aborted||!NIGHT_ON) return;
   return fetch('/api/status',{signal:ctl.signal}).then(function(r){ return r.json() }).then(function(st){
    if(ctl.signal.aborted)return;
    OV.turno = !!(st && st.overnight);
    OV.pendente = !!(st && st.overnight && st.recarga_pendente);
    OV.rootAdiado = !!(st && st.overnight && st.root_no_proximo_turno);
    filaEstadoPintar(d);
   });
  }).catch(function(){}).finally(function(){
   if(filaVigiaCtl!==ctl)return;
   filaVigiaCtl=null;
   if(filaVigiaPendente){filaVigiaPendente=false;filaEstado()}
  });
}
document.addEventListener('radai-estado-mudou',function(e){
 if(!e.detail || e.detail.includes('fila') || e.detail.includes('config'))filaEstado();
});
filaEstado();
"""


def pagina_vigia():
    import radai_review
    import radai_ui

    cabeca = radai_ui.cabeca_de_funcao(
        radai_ui.icone(u"lua"), u"Vigia & Ronda Automática",
        u"O Vigia prepara as estruturas. A Ronda Automática pega o que ele segmentou e grava sozinha o RTSTRUCT do AUTO.",
        radai_ui.ajuda(
            u"Escolha as pastas, as modalidades e o período dos exames.",
            u"O turno entra no fim da fila e começa quando chegar a vez dele."),
        u"autocontorno",
    )
    import radai_watcher_tela
    pagina = (PAGINA_VIGIA.replace(u"@CABECA@", cabeca)
              .replace(u"@WATCHER@", radai_watcher_tela.tela_html())
              .replace(u"@ALERTA@", _alerta_da_tela())
              .replace(u"@FOLHA_TURNO@", _corpo_da_folha_do_turno())
              .replace(u"@VIGIACSS@", CSS_VIGIA)
              .replace(u"@VIGIAJS@", JS_VIGIA))
    return radai_review.aplicar(radai_menu.aplicar(pagina, "vigia"))


TETO_PASTAS = 1500
_UNIDADES = {"quando": 0.0, "lista": []}
_TRAVA_UNIDADES = threading.Lock()

def _letras_montadas():
    try:
        import ctypes
        mapa = int(ctypes.windll.kernel32.GetLogicalDrives())
        return [chr(65 + i) for i in range(26) if mapa & (1 << i)]
    except Exception:
        return []


def unidades_do_explorador(teto_s=1.5, validade_s=20.0):
    if os.name != "nt":
        return [{"raiz": "/", "tipo": "fixa", "ok": True}]
    agora = time.time()
    with _TRAVA_UNIDADES:
        if _UNIDADES["lista"] and agora - _UNIDADES["quando"] < validade_s:
            return [dict(u) for u in _UNIDADES["lista"]]
    raizes = ["%s:\\" % l for l in _letras_montadas()]


    fora = [{"raiz": r, "tipo": "", "ok": True} for r in raizes]
    with _TRAVA_UNIDADES:
        _UNIDADES["quando"] = time.time()
        _UNIDADES["lista"] = [dict(u) for u in fora]
    return fora


def _sem_acento(s):
    import unicodedata
    return u"".join(c for c in unicodedata.normalize("NFD", str(s or "").lower())
                    if unicodedata.category(c) != "Mn")


_OCULTAS = frozenset(("$recycle.bin", "system volume information",
                      "$windows.~bt", "$windows.~ws", "$sysreset"))


def listar_pastas_do_explorador(caminho="", busca="", ordem="nome",
                                sentido="asc", teto=TETO_PASTAS, teto_s=8.0, dias=0, referencia=None, com_zip=False):
    ordem = "data" if str(ordem or "").lower() == "data" else "nome"
    sentido = "desc" if str(sentido or "").lower() == "desc" else "asc"
    r = {"caminho": "", "pai": "", "pastas": [], "erro": "", "busca": "",
         "achados": -1, "total": 0, "ordem": ordem, "sentido": sentido,
         "mostrando": 0, "dica": ""}
    bruto = str(caminho or "").strip().strip('"')
    if not bruto:
        return r
    if com_zip and bruto.lower().endswith(".zip") and os.path.isfile(bruto):
        r.update(caminho=os.path.abspath(bruto), pai=os.path.dirname(os.path.abspath(bruto)),
                 dica=u"Arquivo .zip escolhido. Clique em Usar esta pasta.")
        return r
    import heapq
    from radai_varrer import intervalo_da_data
    corte, fim = intervalo_da_data(dias, referencia)
    r.update(ocultas_data=0, sem_data=0)
    termo = _sem_acento(busca).strip()
    limite = max(0, int(teto))
    total = 0

    def data(entrada):
        try:
            return float(entrada.stat(follow_symlinks=False).st_mtime)
        except OSError:
            return None

    def correspondentes(entradas):
        nonlocal total
        for entrada in entradas:
            if entrada.name.lower() in _OCULTAS or (termo and termo not in _sem_acento(entrada.name)):
                continue
            try:
                if not entrada.is_dir() and not (com_zip and entrada.name.lower().endswith(".zip")):
                    continue
            except OSError:
                continue
            mt = data(entrada) if corte is not None or ordem == "data" else None
            if corte is not None:
                if mt is None:
                    r["sem_data"] += 1
                    continue
                if not corte <= mt < fim:
                    r["ocultas_data"] += 1
                    continue
            total += 1
            yield entrada, mt

    def chave_data(item):
        entrada, mt = item
        if mt is None:
            return True, 0, entrada.name.lower()
        return False, -mt if sentido == "desc" else mt, ""

    try:
        if not os.path.isdir(bruto):
            r["erro"] = u"não é uma pasta acessível desta máquina"
            return r
        with os.scandir(bruto) as entradas:
            registros = correspondentes(entradas)
            if not limite:
                for _ in registros:
                    pass
                itens = []
            elif ordem == "data":
                itens = heapq.nsmallest(limite, registros, key=chave_data)
            else:
                selecionar = heapq.nlargest if sentido == "desc" else heapq.nsmallest
                itens = selecionar(limite, registros, key=lambda item: item[0].name.lower())
            r["caminho"] = os.path.abspath(bruto)
            for entrada, mt in itens:
                if ordem == "nome" and corte is None:
                    mt = data(entrada)
                try:
                    data_texto = datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M") if mt is not None else ""
                except (OverflowError, OSError, ValueError):
                    data_texto = ""
                r["pastas"].append({
                    "nome": entrada.name, "caminho": os.path.join(r["caminho"], entrada.name),
                    "data": data_texto})
    except PermissionError:
        r["erro"] = u"sem permissão para listar esta pasta"
        return r
    except OSError as e:
        r["erro"] = u"a pasta não pôde ser listada"
        r["tipo"] = type(e).__name__
        return r
    pai = os.path.dirname(r["caminho"])
    if pai and os.path.abspath(pai) != r["caminho"]:
        r["pai"] = pai
    if termo:
        r["busca"] = str(busca or "").strip()
        r["achados"] = total
    r["total"] = total
    if total > limite:
        r["mostrando"] = int(teto)
        r["dica"] = (u"refine a busca" if termo else
                     u"use a busca ou a ordem por data")
    return r


def consultar_explorador(dados):
    resposta = listar_pastas_do_explorador(dados.get("caminho") or "", dados.get("busca") or "",
                                           dados.get("ordem") or "nome", dados.get("sentido") or "asc",
                                           dias=dados.get("dias", 0), referencia=dados.get("referencia"),
                                           com_zip=dados.get("com_zip") is True)
    if dados.get("unidades"):
        resposta["unidades"] = unidades_do_explorador()
    return resposta


def conferencia_das_series(series, lista_explicita=None):
    import radai_axila, radai_pelve
    md = _md()
    tasks, mot = [], dict((m, False) for m in MOTORES_DO_LOTE)
    modos, problemas = {}, []
    for s in series or ():
        u8 = str((s or {}).get("uid") or "")[-8:]
        try:
            _so_estudo = set(tasks_so_do_estudo(s))
            for t in tasks_previstas(s, lista_explicita):
                if t not in tasks and t not in _so_estudo:
                    tasks.append(t)
        except Exception as e:
            problemas.append({"uid8": u8, "o_que": "tasks",
                              "erro": "%s: %s" % (type(e).__name__,
                                                  str(e)[:160])})
        try:
            m, _ = motores_da_serie(s)
            for k in mot:
                mot[k] = mot[k] or bool(m.get(k))
        except Exception as e:
            problemas.append({"uid8": u8, "o_que": "motores",
                              "erro": "%s: %s" % (type(e).__name__,
                                                  str(e)[:160])})
        if quem_decide_as_tasks(lista_explicita, s) == "lista":
            modos[""] = modos.get("", 0) + 1
            continue
        e = escolha_da_serie(s)
        if e_estudo(s):
            modos[md.ESTUDO] = modos.get(md.ESTUDO, 0) + 1
            continue
        modos[e["modo"]] = modos.get(e["modo"], 0) + 1
        if e["modo"] == md.MODO_AUTO and e["modalidade"] == "CT":
            mot["hnlnl"] = True
        if e["modo"] == md.MODO_PERSO:
            for p in radai_axila.protocolos_pedidos(radai_pelve.protocolos_pedidos(e["protocolos"], e.get("pelve_c19")), e.get("mama_drenagens")):
                k = u"perso:%s" % p
                modos[k] = modos.get(k, 0) + 1
            for p in (e.get("protocolos_3d") or ()):
                k = u"perso3d:%s" % p
                modos[k] = modos.get(k, 0) + 1
    return tasks, mot, modos, problemas


def montar(app, opcoes=None):
    from fastapi import Request
    from fastapi.responses import HTMLResponse, RedirectResponse

    cfg = dict(opcoes or {})
    _CFG.clear()
    _CFG.update(cfg)

    def _erro(e):
        import radai_pelve
        if str(e) == radai_pelve.CONFLITO:
            return {"erro": radai_pelve.CONFLITO}
        return {"erro": "%s: %s" % (type(e).__name__, str(e)[:300])}

    import radai_estudo_pagina
    radai_estudo_pagina.montar(app)

    @app.get("/lote", response_class=HTMLResponse)
    def _tela(protocolo_3d: str = ""):
        if protocolo_3d == "anatomia_toracica":
            return RedirectResponse("/estudo/rodar", 307)
        pag = radai_menu.aplicar(_pagina(), "lote")
        try:
            import radai_review
            pag = radai_review.aplicar(pag)
        except Exception:
            pass
        return pag

    async def _varredura(alvo):
        try:
            if alvo.lower().endswith(".zip") and os.path.isfile(alvo):
                alvo, erro = await _no_threadpool(preparar_zip, alvo)
                if erro:
                    return {"series": [], "erro": erro}
            piso = int(cfg.get("min_cortes", 20))
            curtas = []
            series = await _no_threadpool(
                varrer, alvo, modalidades=MODALIDADES_DA_TELA, min_cortes=piso,
                marcadores=cfg.get("marcadores"), incluir_zips=True,
                descartadas=curtas)
            return completar_da_tela(series, alvo, piso, curtas)
        except Exception as e:
            return _erro(e)

    try:
        import radai_varrer
        uso_lote = radai_varrer.registrar("lote", _lote_ler, _lote_linhas,
                                         fechar=_lote_fechar, iniciar=_lote_iniciar,
                                         pular=pulada_no_lote)
        uso_lote.paralela = True
    except Exception as e:
        if callable(cfg.get("log")):
            cfg["log"](u"a varredura em segundo plano do Rodar agora nao "
                       u"subiu: %s: %s" % (type(e).__name__, e))

    @app.post("/api/lote/selecao")
    async def _selecao(request: Request):
        try:
            c = await request.json() or {}
        except Exception:
            c = {}
        series = normalizar_selecao(c)
        if not series:
            return {"ok": False, "erro": u"nenhuma série na seleção"}
        import radai_fichas
        return {"ok": True, "ficha": radai_fichas.guardar(
            {"tipo": "lote_selecao", "series": series}), "n": len(series)}

    @app.post("/api/lote/rascunho")
    async def _rascunho(request: Request):
        pedidas = normalizar_selecao(await request.json() or {})
        achadas = []
        for pasta in dict.fromkeys(p['pasta'] for p in pedidas):
            r = await _varredura(pasta)
            achadas.extend(r.get('series') or [])
        return {'series': series_da_selecao(pedidas, achadas)}

    @app.post("/api/lote/selecao/abrir")
    async def _selecao_abrir(request: Request):
        try:
            c = await request.json() or {}
        except Exception:
            c = {}
        import radai_fichas
        d = radai_fichas.ler(str((c or {}).get("ficha") or ""))
        if not isinstance(d, dict) or d.get("tipo") != "lote_selecao":
            return {"ok": False, "series": [],
                    "erro": u"a seleção não está mais disponível — escolha "
                            u"as séries de novo no DicomBridge"}
        pedidas = d.get("series") or []
        achadas, pastas, erros = [], [], []
        for p in pedidas:
            if p["pasta"] not in pastas:
                pastas.append(p["pasta"])
        for pasta in pastas:
            r = await _varredura(pasta)
            if r.get("erro"):
                erros.append(r["erro"])
            achadas.extend(r.get("series") or [])
        series = series_da_selecao(pedidas, achadas)
        fora = {"ok": True, "series": series, "pedidas": len(pedidas),
                "pasta": pastas[0] if len(pastas) == 1 else u""}
        if len(series) < len(pedidas):
            fora["aviso"] = u"%s série(s) da seleção não foram achadas" \
                % (len(pedidas) - len(series))
        if erros and not series:
            fora["erro"] = erros[0]
        return fora

    @app.api_route("/api/lote/miniatura", methods=["GET", "HEAD"])
    async def _miniatura(request: Request, b: str = ""):
        from fastapi.responses import Response
        from radai_leitura_ativa import executar, LeituraCancelada, bilhete_de_rede
        import radai_thumbnail
        try:
            dados, info = await executar(request, radai_thumbnail.png_central, b, rede=bilhete_de_rede(b), prazo=20)
        except LeituraCancelada:
            return Response(status_code=408)
        except RuntimeError:
            return Response(status_code=503)
        except Exception:
            return Response(status_code=500)
        if not dados:
            return Response(status_code=204 if info.get("sem_imagem") else 404)
        headers = {"Cache-Control": "private, no-cache",
                   "X-RadAI-Cortes": str(info.get("cortes", 0))}
        if info.get("etag"):
            headers["ETag"] = info["etag"]
            if request.headers.get("if-none-match") == info["etag"]:
                return Response(status_code=304, headers=headers)
        return Response(content=dados, media_type="image/png", headers=headers)

    @app.post("/api/lote/sentido")
    async def _sentido_do_visor(request: Request):
        try:
            c = await request.json() or {}
        except Exception:
            c = {}
        b = str((c or {}).get("b") or "")
        try:
            from radai_leitura_ativa import executar, bilhete_de_rede, LeituraCancelada
            return {"cranial": await executar(request, sentido_do_bilhete, b, rede=bilhete_de_rede(b), prazo=12)}
        except (LeituraCancelada, RuntimeError) as e:
            return {"cranial": 0, "erro": str(e)}
        except Exception as e:
            import radai_thumbnail
            radai_thumbnail.registrar_falha(u"Rodar agora, sentido do visor",
                                            e, bilhete=b)
            return {"cranial": 0}

    @app.get("/api/lote/corte")
    async def _corte_do_visor(request: Request, b: str = "", corte: int = 0, janela: str = "mediastino", preparar: bool = False):
        from fastapi.responses import Response
        import radai_thumbnail
        if preparar:
            with _TRAVA:
                rodando = bool(_JOB.get("rodando"))
            try:
                ocupado = cfg.get("ocupado")
                if rodando or (callable(ocupado) and await _no_threadpool(ocupado)):
                    return Response(status_code=204, headers={"Cache-Control": "no-store"})
            except Exception:
                return Response(status_code=204, headers={"Cache-Control": "no-store"})
        if janela not in JANELAS_DO_VISOR:
            janela = "mediastino"
        try:
            from radai_leitura_ativa import executar, bilhete_de_rede, LeituraCancelada
            dados, info = await executar(request, radai_thumbnail.png, b, corte, janela, radai_thumbnail.LADO_VISOR,
                                         rede=bilhete_de_rede(b), prazo=20)
        except LeituraCancelada:
            return Response(status_code=408)
        except RuntimeError:
            return Response(status_code=503)
        except Exception as e:
            radai_thumbnail.registrar_falha(u"Rodar agora, visor da série", e,
                                            bilhete=b)
            return Response(status_code=500)
        if not dados:
            return Response(status_code=204 if info.get("sem_imagem") else 404)
        return Response(content=dados, media_type="image/png", headers={
            "X-RadAI-Cortes": str(info.get("cortes", 0)),
            "Cache-Control": "no-store"})

    @app.post("/api/lote/pixels/limpar")
    async def _soltar_pixels(request: Request):
        from radai_pixels_lote import pixels
        dados = await request.json()
        busca = dados.get("v") if isinstance(dados, dict) else None
        if isinstance(busca, str) and busca:
            await _no_threadpool(pixels.limpar, busca)
        return {"ok": True}

    @app.post("/api/lote/favorita")
    async def _favorita(request: Request):
        try:
            c = await request.json() or {}
        except Exception:
            c = {}
        alvo = str((c or {}).get("caminho") or "").strip().strip('"')
        import radai_config
        if not alvo:
            return {"favorita": await _no_threadpool(radai_config.pasta_favorita)}
        from radai_consulta_isolada import conferir_pasta
        validacao = await conferir_pasta(request, alvo)
        if not validacao.get("leitura"):
            return {"erro": validacao["erro"], "codigo": validacao["codigo"]}
        ok, erro = await _no_threadpool(radai_config.escrever, radai_config.caminho_padrao(),
                                        {"PASTA_FAVORITA": alvo})
        if not ok:
            return {"erro": erro or u"nao consegui gravar o config"}
        reg = cfg.get("log")
        if callable(reg):
            await _no_threadpool(reg, u"pasta favorita do «Rodar agora» trocada pela tela")
        return {"favorita": alvo}

    @app.get("/api/lote/opcoes")
    def _opcoes(modalidade: str = "CT"):
        try:
            return opcoes_da_tela(modalidade)
        except Exception as e:
            reg = cfg.get("log")
            if callable(reg):
                try:
                    reg(u"as opcoes do «Rodar agora» nao foram montadas: "
                        u"%s: %s" % (type(e).__name__, str(e)[:400]))
                except Exception:
                    pass
            return _erro(e)

    @app.get("/api/lote/ajuda/{figura}")
    def _figura_da_task(figura: str, request: Request):
        from fastapi.responses import FileResponse, Response
        import radai_pelve
        if figura in radai_pelve.CHAVES:
            return Response(radai_pelve.esquema_de_entrega(figura), media_type="image/svg+xml")
        if figura in CAPTURAS_LOCAIS:
            if request.client and request.client.host in ("127.0.0.1", "::1"):
                dados = _captura_local(figura)
                if dados:
                    return Response(dados, media_type="image/png", headers={"Cache-Control":"private, no-store"})
            return Response(status_code=404)
        if figura not in FONTES_DAS_FIGURAS:
            return Response(status_code=404)
        for tipo in ("webp", "png"):
            caminho = os.path.join(os.path.dirname(__file__), "data", "ajuda-tasks", figura + "." + tipo)
            if os.path.isfile(caminho):
                return FileResponse(caminho, media_type="image/" + tipo)
        return Response(status_code=404)

    @app.post("/api/lote/previa_da_entrega")
    async def _previa_da_entrega(request: Request):
        try:
            c = await request.json() or {}
        except Exception:
            c = {}
        try:
            ser = c.get("serie") if isinstance(c.get("serie"), dict) else c
            s = (_com_escolhas_da_tela({"series": [ser or {}]}) or [{}])[0]
            return await radai_web.no_threadpool(previa_da_entrega, s)
        except Exception as e:
            return _erro(e)

    @app.post("/api/lote/neuro_sequencias")
    async def _neuro_sequencias(request: Request):
        """Quais sequências do estudo cada tarefa do NEURO RT vai usar nesta série."""
        import radai_neuro_rodar
        try:
            c = await request.json() or {}
            s = (_com_escolhas_da_tela({"series": [c.get("serie") or {}]}) or [{}])[0]
            tarefas = neuro_da_escolha(escolha_da_serie(s))
            servico = getattr(app.state, "neuro_rt", None)
            if not tarefas or not radai_neuro_rodar.disponiveis():
                return {"linhas": []}
            if servico is None:
                return {"linhas": [], "espera": True}
            return {"linhas": await radai_web.no_threadpool(
                radai_neuro_rodar.sequencias, servico, s, s.get("neuro_series") or (), tarefas)}
        except Exception as e:
            return _erro(e)

    def _pausar_vigia(valor):
        f = cfg.get("pausar_vigia")
        if not callable(f):
            return None
        try:
            return f(valor)
        except Exception:
            return None

    @app.post("/api/pipeline/pausar")
    def _pipeline_pausar():
        import radai_queue_state as fila
        fila.pausar_neuro(True)
        vig = _pausar_vigia(True)
        lote = pausar(True)
        return {"ok": True, "pausado": True, "lote": lote, "vigia": vig}

    @app.post("/api/pipeline/cancelar")
    def _pipeline_cancelar():
        try:
            oc = cfg["ocupado"]() if callable(cfg.get("ocupado")) else None
        except Exception:
            oc = None
        if oc and oc.get("quem") == "vigia" and callable(
                cfg.get("cancelar_vigia")):
            lote_espera = bool(andamento().get("rodando"))
            try:
                r = dict(cfg["cancelar_vigia"](not lote_espera) or {})
            except Exception as e:
                return dict(_erro(e), ok=False)
            r.setdefault("ok", True)
            r["lote_segue"] = lote_espera
            return r
        vig = _pausar_vigia(True)
        r = cancelar()
        r["vigia"] = vig
        return r

    @app.post("/api/lote/pastas")
    async def _pastas(request: Request):
        try:
            c = await request.json() or {}
        except Exception:
            c = {}
        from radai_consulta_isolada import consultar_pastas
        return await consultar_pastas(request, c, "pastas")

    @app.get("/api/pipeline/revisao")
    def _pipeline_revisao():
        try:
            import radai_queue_state as _fila
            series = _fila.series_esperando()
        except Exception:
            series = []
        try:
            import radai_queue_state as _fila
            neuro = _fila.neuro_esperando()
        except Exception:
            neuro = []
        try:
            import radai_review
        except Exception:
            return {"ok": True, "revisao": None}
        _tasks, _mot, _modos, _problemas = conferencia_das_series(series)
        return {"ok": True, "n": len(series),
                "revisao": radai_review.montar(
                    series, neuro=neuro,
                    tasks=(tuple(_tasks) if series
                           else () if neuro else tuple(cfg.get("tasks") or ())),
                    device=cfg.get("device", "auto"),
                    incluir_nv=_mot["nv"], incluir_cads=_mot["cads"],
                    incluir_moose=_mot["mse"],
                    incluir_hnlnl=_mot["hnlnl"], origem="lote",
                    estudos=_modos, problemas=_problemas)}

    @app.post("/api/pipeline/iniciar")
    def _pipeline_iniciar():
        return _iniciar_o_pedido()

    def _iniciar_o_pedido(permitidos=None):
        _pausar_vigia(False)
        pausar(False)
        try:
            import radai_queue_state as _fila
            escopo = {"permitidos": permitidos} if permitidos is not None else {}
            series = _fila.series_esperando(**escopo)
            _fila.pausar_neuro(False)
            neuro = _fila.autorizar_neuro(**escopo)
            turno = _fila.autorizar_turno(**escopo)
        except Exception as e:
            return dict(_erro(e), ok=False)
        if andamento().get("rodando") and (turno or permitidos is not None):
            return {"ok": True, "turno_agendado": turno}
        if not series:
            if permitidos is None and not andamento().get("terminando") and _proxima_da_fila():
                return {"ok": True}
            if turno:
                with _TRAVA:
                    _JOB.update({"cancelar": False, "pausar": False, "erro": ""})
                resposta = _turno_na_vez(cfg.get("log"), **escopo)
                return resposta or {"ok": True, "turno_agendado": True}
            if neuro:
                return {"ok": True, "neuro_agendado": True}
            return {"ok": False, "vazia": True,
                    "erro": u"a fila está vazia — use «Adicionar as selecionadas à fila»"}
        return iniciar(series, ja_na_fila=True, **escopo,
                       incluir_nv=None,
                       tasks=None, device=cfg.get("device", "auto"),
                       python_exe=cfg.get("python_exe"),
                       timeout_task_s=cfg.get("timeout_task_s", 10800),
                       timeout_nv_s=cfg.get("timeout_task_s", 10800),
                       log=cfg.get("log"), marcadores=cfg.get("marcadores"),
                       maquina=cfg.get("maquina", ""),
                       heartbeat_s=cfg.get("heartbeat_s", 300),
                       suavizar_mm=cfg.get("suavizar_mm", 1.0),
                       ocupado=cfg.get("ocupado"))

    import radai_dedicado
    radai_dedicado.montar(app, cfg, _iniciar_o_pedido, _pipeline_pausar)

    @app.post("/api/lote/enfileirar")
    async def _enfileirar(request: Request):
        try:
            return por_na_fila(exigir_achado_marcado(_com_escolhas_da_tela(await request.json() or {})))
        except Exception as e:
            return _erro(e)

    @app.post("/api/lote/refazer_pos")
    async def _refazer_pos(request: Request):
        from fastapi.responses import JSONResponse as _JR
        try:
            corpo = await request.json() or {}
            series = exigir_achado_marcado(_com_escolhas_da_tela(corpo))
            if any(map(e_estudo, series)):
                return _JR({"ok": False, "erro": ESTUDO_SEM_SO_POS}, status_code=409)
            marc = cfg.get("marcadores") or {}
            ler = marc.get("read_marker") or (lambda *a: None)
            prontas = []
            for original, s in zip(corpo.get("series", ()), series):
                done = ler(s.get("pasta"), s.get("uid"), "done") or {}
                pos = pos_refazivel(done)
                if not pos["refazivel"]:
                    return _JR({"ok": False, "erro": pos["motivo"]},
                               status_code=409)
                from radai_velocidade_tc import incompatibilidade_do_cache
                escolha = escolha_da_serie(s)
                if neuro_da_escolha(escolha):
                    import radai_neuro_rodar
                    return _JR({"ok": False, "erro": radai_neuro_rodar.SEM_CACHE}, status_code=409)
                if escolha.get("pelve_c19"):
                    # GUARDA: a rede da pelve não roda no refazer, e a drenagem pedida agora ficaria de fora sem aviso.
                    import radai_pelve
                    return _JR({"ok": False, "erro": radai_pelve.SEM_CACHE}, status_code=409)
                divergencia = incompatibilidade_do_cache(
                    escolha, done.get("base_tc_mm", "1.5"), done.get("body_ultra", False))
                if divergencia:
                    return _JR({"ok": False, "erro": divergencia}, status_code=409)
                cache_motores = done.get("cache_dos_motores") or {}
                motores = set(done.get("motores_fora_do_ts") or ())
                motores.update(cod for cod in COMPLEMENTOS_CT if cache_motores.get(cod))
                if not prv_da_solicitado(escolha):
                    motores.discard("prv_da")
                d = dict(s, substituir=True, so_pos=True,
                         so_pos_base_mm=done.get("base_tc_mm", "1.5"),
                         so_pos_body_ultra=done.get("body_ultra", False),
                         modo=s["modo"] if original.get("modo") or corpo.get("modo") else done.get("modo", s["modo"]),
                         so_pos_motores={m: cache_motores.get(m) for m in motores},
                         so_pos_falharam=_falharam_do_done(done))
                prontas.append(d)
            if not prontas:
                return _JR({"ok": False, "erro": u"nenhuma serie"},
                           status_code=409)
            return por_na_fila(prontas)
        except Exception as e:
            return _erro(e)

    @app.post("/api/lote/conferir_pasta")
    async def _conferir_pasta(request: Request):
        try:
            c = await request.json() or {}
        except Exception:
            c = {}
        from radai_consulta_isolada import conferir_pasta
        return await conferir_pasta(request, (c or {}).get("caminho", u""))

    return app
