import hashlib
import itertools
import os
from pathlib import Path
import tempfile
import threading
from contextlib import contextmanager

TASK = "lung_nodules"
MAX_FASES = 20
DONO = "lung"
TETO_VIZINHAS = 300
VAO_MAXIMO_MM = 10.0


class Explicado(ValueError):
    """Erro que a tela mostra como está: o que houve e o que fazer. Os valores ficam à parte para a frase ter tradução."""

    def __init__(self, molde, *valores):
        super().__init__(molde % valores if valores else molde)
        self.molde, self.valores = molde, [str(v) for v in valores]


def explicar(exc):
    """Troca qualquer falha por um Explicado. O que não foi escrito para a tela sai com o ponto do programa, sem dado do exame."""
    import traceback
    if isinstance(exc, Explicado):
        return exc
    molde = getattr(exc, "molde", None)
    if molde:
        return Explicado(molde, *getattr(exc, "valores", ()))
    if getattr(exc, "tela", None):
        return Explicado(str(exc.tela))
    quadros = traceback.extract_tb(exc.__traceback__)
    ultimo = quadros[-1] if quadros else None
    arquivo = Path(ultimo.filename).name if ultimo else ""
    if (isinstance(exc, (ValueError, RuntimeError)) and (ultimo.line if ultimo else "").startswith("raise ") and
            arquivo in ("radai_lung.py", "radai_lung_screen.py", "radai_lung_4d.py", "radai_lung_cine.py", "radai_consulta_isolada.py")):
        import radai_batch
        return Explicado(radai_batch._sem_caminho_nem_uid(str(exc))[:240])
    if isinstance(exc, TimeoutError):
        return Explicado("A leitura demorou demais e parou. Aponte só a pasta deste exame ou copie o exame para o computador.")
    if isinstance(exc, PermissionError):
        return Explicado("O Windows não deixou usar esta pasta. Confira a permissão ou copie o exame para uma pasta de trabalho.")
    if isinstance(exc, OSError):
        return Explicado("Um arquivo do exame não abriu. Confira se a pasta ou a unidade de rede está acessível e tente de novo.")
    if isinstance(exc, MemoryError) or type(exc).__name__ == "RecursoPrevisto":
        return Explicado("Falta memória no computador agora. Feche outros programas ou marque menos fases e tente de novo.")
    onde = "%s · %s:%s" % (type(exc).__name__, arquivo, ultimo.lineno) if ultimo else type(exc).__name__
    return Explicado("A leitura ou o processamento parou por um motivo que a suíte não previu. Abra a pasta de novo. "
                     "Se repetir, informe este código: %s", onde)


def pasta_valida(valor, cfg=None):
    if not isinstance(valor, str) or not os.path.isabs(valor):
        raise ValueError("Escolha uma pasta absoluta da estação.")
    pasta = os.path.realpath(valor)
    import radai_batch
    if radai_batch._destino_pode_receber_paciente(pasta):
        raise ValueError("Escolha uma pasta de trabalho fora do programa e de pastas sincronizadas.")
    if not os.path.isdir(pasta):
        raise ValueError("A pasta não está disponível.")
    return pasta


def varrer(pasta, cfg):
    import radai_batch
    series = radai_batch.varrer(pasta_valida(pasta, cfg), modalidades=("CT",),
                               min_cortes=max(5, int(cfg.get("min_cortes", 20))),
                               incluir_zips=False)
    return [conhecer(s) for s in series if s.get("axial") and s.get("uid")]


# GUARDA: vinte fases na mesma pasta são milhares de arquivos. Cada cabeçalho é lido uma vez; relido a cada série, a leitura passa do prazo.
_DONA_DO_ARQUIVO = {}


def _em_paralelo(funcao, itens):
    """O tempo de ler cabeçalho é quase todo espera de disco e do antivírus."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(funcao, itens))


def _dona(caminho):
    import pydicom
    try:
        ds = pydicom.dcmread(caminho, stop_before_pixels=True, force=True, specific_tags=["SeriesInstanceUID", "Modality"])
        return str(ds.get("Modality", "")).upper(), str(ds.get("SeriesInstanceUID", ""))
    except Exception:
        return "", ""


def _donas(pasta):
    """Cada arquivo DICOM da pasta com a modalidade e a série dele."""
    if len(_DONA_DO_ARQUIVO) > 60000:
        _DONA_DO_ARQUIVO.clear()
    with os.scandir(pasta) as itens:
        chaves = [(i.path, st.st_size, st.st_mtime_ns) for i in itens if i.is_file() for st in (i.stat(),)]
    novos = [c for c in chaves if c not in _DONA_DO_ARQUIVO]
    _DONA_DO_ARQUIVO.update(zip(novos, _em_paralelo(lambda c: _dona(c[0]), novos)))
    return [(c[0], _DONA_DO_ARQUIVO[c]) for c in chaves]


def _arquivos_da_serie(pasta, uid):
    return sorted(caminho for caminho, dona in _donas(pasta) if dona == ("CT", str(uid)))


def conhecer(s):
    """Lê os cabeçalhos de uma série já achada: fase, papel no estudo, posição de cada corte no paciente e o que impede contornar.

    Série com defeito entra com a frase em `problema`. Uma série ruim nunca derruba o estudo.
    """
    import numpy as np
    import radai_lung_4d as four
    s = dict(s, fase_respiratoria=None, papel="outra", problema=None, arquivos=[], regular=False)
    try:
        cabecas = _em_paralelo(ler_ct, _arquivos_da_serie(s["pasta"], s["uid"]))
        if not cabecas:
            raise Explicado("Esta série mudou ou não está mais aberta. Abra a pasta de novo.")
        d0 = cabecas[0]
        fase, certa = four.ler_fase(d0)
        s.update(fase_respiratoria=fase, fase_certa=certa, sentido=four.sentido_da_fase(d0), papel=four.papel(d0),
                 kernel=str(d0.get("ConvolutionKernel", "")), data_do_estudo=str(d0.get("StudyDate", "") or ""))
        identidade, plano, eixo = _geometria(cabecas, s["uid"])
        z = np.array([float(d.ImagePositionPatient[2]) for d in cabecas])
        ordem = np.argsort(z)
        passo = float(np.median(np.diff(z[ordem])))
        s.update(arquivos=[[Path(cabecas[i].filename).name, round(z[i], 3)] for i in ordem],
                 plano=dict(plano, canto=[float(v) for v in cabecas[ordem[0]].ImagePositionPatient]),
                 referencial=identidade[3], passo_mm=round(passo, 3))
        s["regular"] = _conferir_passo(eixo, preencher=True)
    except Exception as exc:
        dito = explicar(exc)
        s["problema"] = [dito.molde, dito.valores]
    return s


ROTULO_DO_ITV = "4D CT & ITV"


def contornos_do_estudo(series, raiz=None):
    """RTSTRUCTs que apontam para estas séries: ao lado delas ou numa pasta vizinha da que foi aberta.

    Em cada série, o que a pessoa desenhou ou corrigiu vem antes do automático (`da_suite`), e o mais recente primeiro.
    """
    import re
    import pydicom
    pastas = {os.path.realpath(s["pasta"]) for s in series}
    if raiz and os.path.isdir(raiz):
        with os.scandir(raiz) as itens:
            vizinhas = [i.path for i in itertools.islice((i for i in itens if i.is_dir()), TETO_VIZINHAS)]
        for vizinha in [raiz] + vizinhas:
            with os.scandir(vizinha) as itens:

                if sum(1 for _ in itertools.islice((i for i in itens if i.is_file()), 21)) <= 20:
                    pastas.add(os.path.realpath(vizinha))
    uids, fora = {s["uid"] for s in series}, {}
    for pasta in sorted(pastas):
        for caminho, (modalidade, _) in _donas(pasta):
            if modalidade != "RTSTRUCT":
                continue
            try:
                ds = pydicom.dcmread(caminho, force=True, specific_tags=[
                    "StructureSetROISequence", "ReferencedFrameOfReferenceSequence", "Manufacturer", "StructureSetLabel",
                    "StructureSetDate", "StructureSetTime"])
                alvos = {str(x.get("SeriesInstanceUID", "")) for f in ds.get("ReferencedFrameOfReferenceSequence") or ()
                         for e in f.get("RTReferencedStudySequence") or () for x in e.get("RTReferencedSeriesSequence") or ()}
                nomes = [str(r.get("ROIName", "")) for r in ds.get("StructureSetROISequence") or ()]
                rotulo = str(ds.get("StructureSetLabel", "") or "")
                quando = (str(ds.get("StructureSetDate", "") or "") + str(ds.get("StructureSetTime", "") or "").split(".")[0]).ljust(14, "0")
                da_suite = str(ds.get("Manufacturer", "")) in ("Local Suite", "Radioterapia.AI") and rotulo != "RADAI_EDIT"
            except Exception:
                continue
            for uid in alvos & uids:
                fora.setdefault(uid, []).append({
                    "arquivo": caminho, "nomes": nomes, "rotulo": rotulo, "quando": quando, "da_suite": da_suite,

                    "nodulos": [] if da_suite and rotulo == ROTULO_DO_ITV else
                               [n for n in nomes if re.search(r"n[oó]dul|\b[gi]tv|lesion|les[aã]o|metast", n, re.I)]})
    for lista in fora.values():
        lista.sort(key=lambda c: c["quando"], reverse=True)
        lista.sort(key=lambda c: c["da_suite"])
    return fora


def grade_da_serie(s):
    """A grade em que o motor abre a série, tirada só dos cabeçalhos. Mesmo formato de geometria()."""
    import numpy as np
    p, zs = s["plano"], [z for _, z in s["arquivos"]]
    u, v = np.array(p["orientacao"][:3]), np.array(p["orientacao"][3:])
    normal, canto = np.cross(u, v), np.array(p["canto"])
    n = int(round((zs[-1] - zs[0]) / s["passo_mm"])) + 1
    passo = (zs[-1] - zs[0]) / (n - 1) / abs(normal[2])
    # GUARDA: de bruços ou com os pés primeiro a normal pode apontar para os pés, e o corte 0 é então o mais alto.
    if normal[2] < 0:
        canto = canto - normal * passo * (n - 1)
    return {"size_xyz": [p["colunas"], p["linhas"], n], "spacing_xyz": [p["pixel_mm"][1], p["pixel_mm"][0], passo],
            "origin_lps": [float(c) for c in canto], "direction": [float(c) for c in np.column_stack([u, v, normal]).ravel()]}


def mesma_grade(a, b):
    import numpy as np
    return a["size_xyz"] == b["size_xyz"] and all(
        np.allclose(a[k], b[k], atol=t) for k, t in (("spacing_xyz", .002), ("origin_lps", .02), ("direction", 1e-3)))


def contornos_do_nodulo(s, qual=None):
    """Os RTSTRUCTs desta série que valem para o nódulo. qual é a posição na lista, quando a pessoa escolheu um.

    Sem escolha, valem todos os desenhados pela pessoa. O automático só entra quando não há desenhado, e só o mais recente.
    """
    com = [c for c in s.get("contornos") or () if any("ITV" not in n.upper() for n in c["nodulos"])]
    if qual is not None:
        return [c for c in com if c is s["contornos"][qual]]
    return [c for c in com if not c.get("da_suite")] or com[:1]


def nodulos_contornados(s, qual=None):
    """O nódulo que já está no RTSTRUCT desta série: lista de recortes, cada um com o nome da estrutura."""
    import numpy as np
    import SimpleITK as sitk
    import radai_lung_4d as four
    import radai_viewseg
    grade = grade_da_serie(s)
    ref = sitk.Image(grade["size_xyz"], sitk.sitkUInt8)
    ref.SetSpacing(grade["spacing_xyz"])
    ref.SetOrigin(grade["origin_lps"])
    ref.SetDirection(grade["direction"])
    lugar = {int(round(ref.TransformPhysicalPointToContinuousIndex((*grade["origin_lps"][:2], z))[2])) for _, z in s["arquivos"]}
    geo, pecas, ocupado = radai_viewseg._geometria(ref), [], np.zeros(ref.GetSize()[::-1], bool)
    for contorno in contornos_do_nodulo(s, qual):

        nomes = [n for n in contorno["nodulos"] if "ITV" not in n.upper()]
        for roi in radai_viewseg._ler_rs(contorno["arquivo"], geo)["rois"] if nomes else ():
            if roi["nome"] not in nomes or not roi["cortes"]:
                continue
            m = radai_viewseg._mascara_dos_cortes(roi["cortes"], ref.GetSize()[::-1], np.zeros(ref.GetSize()[::-1], bool))
            zs = np.flatnonzero(m.any(axis=(1, 2)))
            for k in range(zs[0], zs[-1]) if len(zs) else ():
                if k not in lugar and not m[k].any():
                    m[k] = m[k - 1]
            novas = []
            for peca in four.recortar(m, ref) if len(zs) else ():
                x, y, z = (int(v) + 1 for v in ref.TransformPhysicalPointToIndex(peca["imagem"].GetOrigin()))
                dentro = sitk.GetArrayViewFromImage(peca["imagem"])[1:-1, 1:-1, 1:-1] > 0
                lugar_dela = ocupado[z:z + dentro.shape[0], y:y + dentro.shape[1], x:x + dentro.shape[2]]

                if not (lugar_dela & dentro).any():
                    novas.append((lugar_dela, dentro, peca))
            for lugar_dela, dentro, peca in novas:
                lugar_dela |= dentro
                pecas.append(dict(peca, componente=len(pecas) + 1, nome=roi["nome"],
                                  grupo="%s|%s|%s" % (contorno["arquivo"], roi["nome"], peca["grupo"])))
    return pecas


def fases_vizinhas(s, cfg):
    """O tomógrafo costuma exportar cada fase numa pasta: procura o mesmo estudo nas pastas ao lado da série escolhida."""
    import pydicom
    pasta = os.path.realpath(s["pasta"])
    achadas = []
    with os.scandir(os.path.dirname(pasta)) as itens:
        irmas = [i.path for i in itertools.islice((i for i in itens if i.is_dir()), TETO_VIZINHAS)]
    for irma in sorted(set(irmas) - {pasta}):
        try:
            with os.scandir(irma) as itens:
                primeiros = [i.path for i in itertools.islice((i for i in itens if i.is_file()), 5)]
            estudos = {str(pydicom.dcmread(f, stop_before_pixels=True, force=True, specific_tags=["StudyInstanceUID"])
                           .get("StudyInstanceUID", "")) for f in primeiros}
        except Exception:
            continue
        if s["estudo"] in estudos:
            achadas += varrer(irma, cfg)
    return achadas


def resolver_series(linhas, cfg):
    if not isinstance(linhas, list) or len(linhas) > 500:
        raise ValueError("Seleção de séries inválida.")
    import pydicom
    resolved, seen = [], set()
    for item in linhas:
        if not isinstance(item, dict) or not item.get('uid'):
            continue
        pasta = pasta_valida(item.get('pasta'), cfg)
        uid = str(item['uid'])
        if uid in seen:
            continue
        seen.add(uid)
        files = _arquivos_da_serie(pasta, uid)
        if len(files) < max(5, int(cfg.get('min_cortes', 20))):
            continue
        ds = pydicom.dcmread(files[0], stop_before_pixels=True, force=True)
        resolved.append(conhecer(dict(
            uid=uid, pasta=pasta, cortes=len(files), modalidade='CT', axial=True,
            pid=str(ds.get('PatientID', '')), estudo=str(ds.get('StudyInstanceUID', '')),
            desc=str(ds.get('SeriesDescription', '')), numero=int(ds.get('SeriesNumber') or 0))))
    return resolved


def ler_ct(caminho, pixels=False):
    import numpy as np
    import pydicom
    from pydicom.errors import InvalidDicomError
    import radai_dicom
    if not radai_dicom.vale_abrir(str(caminho))[0]:
        raise ValueError("Arquivo auxiliar não é uma imagem de TC.")
    try:
        ds = pydicom.dcmread(caminho, stop_before_pixels=not pixels)
    except InvalidDicomError:
        ds = pydicom.dcmread(caminho, stop_before_pixels=not pixels, force=True)
    try:
        iop = np.asarray(ds.ImageOrientationPatient, dtype=float)
        pos = np.asarray(ds.ImagePositionPatient, dtype=float)
        spacing = np.asarray(ds.PixelSpacing, dtype=float)
        valid = (str(ds.SOPClassUID) == "1.2.840.10008.5.1.4.1.1.2"
                 and str(ds.Modality) == "CT"
                 and all(pydicom.uid.UID(str(ds.get(k, ""))).is_valid for k in
                         ("SOPInstanceUID", "SeriesInstanceUID", "StudyInstanceUID", "FrameOfReferenceUID"))
                 and 0 < int(ds.Rows) <= 8192 and 0 < int(ds.Columns) <= 8192
                 and iop.shape == (6,) and pos.shape == (3,) and spacing.shape == (2,)
                 and np.isfinite(iop).all() and np.isfinite(pos).all()
                 and np.isfinite(spacing).all() and (spacing > 0).all()
                 and np.allclose(iop.reshape(2, 3) @ iop.reshape(2, 3).T, np.eye(2), atol=1e-4))
    except (AttributeError, ValueError, TypeError):
        valid = False
    if not valid:
        raise Explicado("Esta série tem imagem sem identificação completa ou que não é TC axial. Exporte a série de novo do tomógrafo.")
    return ds


def _geometria(cabecas, uid):
    """Identidade, geometria do plano e posição de cada corte no eixo do exame (mm, na ordem recebida)."""
    import numpy as np
    ident = {tuple(str(ds.get(t, "")) for t in ("PatientID", "IssuerOfPatientID", "StudyInstanceUID",
                                                "SeriesInstanceUID", "FrameOfReferenceUID")) for ds in cabecas}
    geometrias = {(int(ds.Rows), int(ds.Columns), tuple(float(v) for v in ds.PixelSpacing),
                   tuple(float(v) for v in ds.ImageOrientationPatient)) for ds in cabecas}
    if len(ident) != 1 or len(geometrias) != 1 or len({str(ds.SOPInstanceUID) for ds in cabecas}) != len(cabecas):
        raise Explicado("Esta série mistura imagens de tamanhos ou exames diferentes, ou tem cópias repetidas. "
                        "Exporte a série de novo do tomógrafo.")
    paciente, emissor, estudo, serie, frame = next(iter(ident))
    if not paciente or not estudo or not frame or serie != uid:
        raise Explicado("Falta nesta série o ID do paciente, o estudo ou a referência espacial. Exporte a série de novo do tomógrafo.")
    linhas, cols, espac, iop = next(iter(geometrias))
    normal = np.cross(iop[:3], iop[3:])
    if abs(normal[2]) < .98:
        raise Explicado("Esta série não é axial. Escolha a reconstrução axial.")
    p = np.asarray([ds.ImagePositionPatient for ds in cabecas], dtype=float)
    eixo = p @ normal
    deslocamento = p - p[0] - (eixo - eixo[0])[:, None] * normal
    if np.max(np.linalg.norm(deslocamento, axis=1)) > .1:
        raise Explicado("Esta série foi feita com o gantry inclinado ou com a mesa deslocada. Escolha outra reconstrução.")
    return ((paciente, emissor, estudo, frame),
            {"linhas": linhas, "colunas": cols, "pixel_mm": list(espac), "orientacao": list(iop)}, eixo)


def _conferir_passo(eixo, preencher=False):
    """Diz se os cortes estão a distâncias iguais. Na fase de 4D (preencher) aceita vão de até VAO_MAXIMO_MM."""
    import numpy as np
    diffs = np.diff(np.sort(eixo))
    if not len(diffs) or diffs.min() <= .001:
        raise Explicado("Esta série tem dois cortes na mesma posição. Exporte-a de novo, sem cópias repetidas.")
    regular = bool(np.allclose(diffs, np.median(diffs), rtol=.01, atol=.05))
    if not regular and not (preencher and diffs.max() <= VAO_MAXIMO_MM):
        raise Explicado("Faltam cortes nesta série: há um vão de %s mm. Dá para ver o cine, mas não contornar. "
                        "Exporte a série completa do tomógrafo.", "%.1f" % diffs.max())
    return regular


def _inspecionar(s, preencher=False):
    pasta = pasta_valida(s["pasta"])
    arquivos = _arquivos_da_serie(pasta, s["uid"])
    if len(arquivos) != s["cortes"] or len(arquivos) < 5:
        raise Explicado("Esta série mudou ou não está mais aberta. Abra a pasta de novo.")
    hash_ = hashlib.sha256()
    cabecas, hashes_instancias = [], []
    for f in arquivos:
        ds = ler_ct(f)
        cabecas.append(ds)
        with open(f, "rb") as entrada:
            hash_instancia = hashlib.sha256()
            for bloco in iter(lambda: entrada.read(1024 * 1024), b""):
                hash_instancia.update(bloco)
            hashes_instancias.append((str(ds.SOPInstanceUID), hash_instancia.hexdigest()))
    identidade, plano, eixo = _geometria(cabecas, s["uid"])
    _conferir_passo(eixo, preencher)
    hash_.update(repr((sorted(hashes_instancias), plano["linhas"], plano["colunas"], tuple(plano["pixel_mm"]),
                       tuple(plano["orientacao"]), identidade[3])).encode())
    return arquivos, identidade, hash_.hexdigest()


def validar_grupo(series, sbrt=None, alvo=None, adicionais=()):
    """sbrt é a série do STUDY e alvo a de referência; as duas são opcionais."""
    import radai_lung_4d as four
    if not 1 <= len(series) <= MAX_FASES:
        raise Explicado("Marque de 1 a 20 fases da respiração.")
    ids = {s["uid"] for s in series}
    catalogo = {s["uid"]: s for s in list(series) + list(adicionais)}
    if len(ids) != len(series) or not {sbrt, alvo} - {None} <= set(catalogo):
        raise Explicado("Escolha as fases, a série para o STUDY e a série de referência.")
    verificados, grupo, porcentagens = {}, None, set()
    for uid, s in catalogo.items():
        try:
            # GUARDA: só a fase aceita vão preenchido. A série do STUDY e a de referência recebem contorno, e cada um precisa do corte dele.
            arquivos, id_, assinatura = _inspecionar(s, preencher=uid not in (sbrt, alvo))
        except Explicado as exc:
            raise Explicado("%s: %s", s.get("desc") or s["uid"][-8:], exc) from exc
        if grupo is None:
            grupo = id_
        if grupo[:3] != id_[:3]:
            raise Explicado("%s é de outro paciente ou de outro exame. Marque só séries do mesmo 4D.", s.get("desc") or "")
        if grupo != id_:
            raise Explicado("%s tem outra referência espacial, e o contorno sairia deslocado. "
                            "Escolha a média ou uma fase deste 4D como referência.", s.get("desc") or "")
        if uid in ids:
            d0 = ler_ct(arquivos[0])
            lida = {"fase_respiratoria": four.fase_respiratoria(d0), "sentido": four.sentido_da_fase(d0)}
            if lida["fase_respiratoria"] is None:
                raise Explicado("%s não é uma fase da respiração. Desmarque-a e tente de novo.", s.get("desc") or "")
            if four.momento(lida) in porcentagens:
                raise Explicado("A fase %s está marcada duas vezes. Deixe só uma.", four.rotulo_da_fase(lida))
            porcentagens.add(four.momento(lida))
        verificados[uid] = assinatura
    return verificados


def _igualar_passo(ref, zs):
    """Volume com cortes a distâncias iguais. O corte que falta sai da interpolação dos dois vizinhos."""
    import numpy as np
    import SimpleITK as sitk
    a, zs = sitk.GetArrayViewFromImage(ref), np.asarray(zs)
    passo = float(np.median(np.diff(zs)))
    alvo = zs[0] + np.arange(int(round((zs[-1] - zs[0]) / passo)) + 1) * passo
    fora = np.empty((len(alvo),) + a.shape[1:], a.dtype)
    for k, z in enumerate(np.clip(alvo, zs[0], zs[-1])):
        j = min(int(np.searchsorted(zs, z, "right")), len(zs) - 1)
        peso = (z - zs[j - 1]) / (zs[j] - zs[j - 1])
        fora[k] = np.rint(a[j - 1] * (1 - peso) + a[j] * peso)
    novo = sitk.GetImageFromArray(fora)
    novo.SetOrigin(ref.GetOrigin())
    novo.SetDirection(ref.GetDirection())
    novo.SetSpacing(ref.GetSpacing()[:2] + (passo,))
    novo.SetMetaData("passo_igualado", "1")
    return novo


@contextmanager
def _serie(s, esperado=None, preencher=False):
    import engine
    import radai_archive

    arquivos, _, assinatura = _inspecionar(s, preencher)
    if esperado is not None and assinatura != esperado:
        raise Explicado("Esta série mudou ou não está mais aberta. Abra a pasta de novo.")
    with radai_archive.TemporariaDaSerie():
        stage = tempfile.mkdtemp(prefix="radai_lung_")
        engine.copy_sorted(arquivos, stage)
        ref = engine.load_sitk(stage)
        engine.conferir_volume_contornavel(ref, min_cortes=5, modalidade="CT")
        if preencher:
            eixo = _geometria([ler_ct(f) for f in arquivos], s["uid"])[2]
            if not _conferir_passo(eixo, True):
                ref = _igualar_passo(ref, sorted(eixo))
        yield stage, ref, assinatura


@contextmanager
def _trava_serie(s, cfg):
    import radai_archive
    import radai_batch

    pasta, uid = pasta_valida(s["pasta"], cfg), s["uid"]
    radai_archive.conferir_escrita_no_destino(pasta)
    m = cfg.get("marcadores") or {}
    obrig = ("claim", "renovar", "unclaim", "lock_e_meu")
    if not all(callable(m.get(k)) for k in obrig):
        raise RuntimeError("A coordenação de séries não está disponível.")
    if not m["claim"](pasta, uid, {"machine": cfg.get("maquina", ""), "origem": "Nódulos pulmonares"}):
        raise RuntimeError("A série está em uso em outra estação.")
    fim = threading.Event()
    hb = threading.Thread(target=radai_batch.bater_lock, daemon=True,
                          args=(m["renovar"], pasta, uid, fim, cfg.get("heartbeat_s", 300)))
    hb.start()
    try:
        def confirmar():
            if not lock_proprio(m["lock_e_meu"](pasta, uid)):
                raise RuntimeError("A reserva da série deixou de pertencer a esta estação.")
        yield confirmar
    finally:
        fim.set()
        hb.join()
        if lock_proprio(m["lock_e_meu"](pasta, uid)):
            m["unclaim"](pasta, uid)


def lock_proprio(resultado):
    return resultado[0] is True if isinstance(resultado, tuple) else resultado is True


def inferir(ref, cfg):
    import engine
    import numpy as np

    jid = engine._job_new()
    fim = threading.Event()
    log = cfg.get("log")
    t = None
    try:
        cancelar = cfg.get("cancel_event")
        if cancelar is not None and cancelar.is_set():
            raise RuntimeError("Processamento cancelado.")
        def vigiar_cancelamento():
            while not fim.wait(.2):
                if cancelar is not None and cancelar.is_set():
                    engine._set(jid, cancelar=True)
                    return
        if cancelar is not None:
            threading.Thread(target=vigiar_cancelamento, daemon=True).start()
        if callable(log):
            log("Nódulos pulmonares · ACHADO: executando somente lung_nodules por pedido explícito.")
            t = threading.Thread(target=engine.drenar_log, args=(jid, log, fim), daemon=True)
            t.start()
        cruas = {}
        m = engine._por_serie(engine.run_ts_task)(
            ref, TASK, engine._resolve_device(cfg.get("device", "auto")), jid, cruas=cruas,
            timeout_s=cfg.get("timeout_task_s"), suavizar=False, recorte_no_corpo=False)
        if cancelar is not None and cancelar.is_set():
            raise RuntimeError("Processamento cancelado.")
        if not isinstance(m, dict):
            raise RuntimeError("O motor não devolveu uma resposta válida.")
        # GUARDA: achado nunca entra na lista de órgãos que o motor devolve. O nódulo e o pulmão da busca vêm só da resposta crua,
        # e busca sem resposta crua é falha: não pode sair como nenhum nódulo.
        if TASK not in cruas and not isinstance(m, engine.SemEstrutura):
            raise RuntimeError("O motor não devolveu a resposta da busca de nódulos.")
        crua = cruas.get(TASK) if TASK in cruas else {}
        receber = cfg.get("receber_pulmoes")
        if callable(receber):
            lungs = crua.get("lung")
            if lungs is not None:
                lungs = np.asarray(lungs, bool)
                if lungs.shape != tuple(reversed(ref.GetSize())):
                    raise ValueError("A máscara pulmonar não corresponde à grade da fase.")
            receber(lungs)
        if callable(cfg.get("receber_lobos")):
            cfg["receber_lobos"](getattr(cruas.get(TASK), "lobos", None))
        if callable(cfg.get("receber_pontos_fora")):
            cfg["receber_pontos_fora"](getattr(cruas.get(TASK), "pontos_fora", 0))
        a = crua.get(TASK)
        if a is None:
            return None
        a = np.asarray(a, dtype=bool)
        if a.shape != tuple(reversed(ref.GetSize())):
            raise ValueError("A máscara não corresponde à série que foi processada.")
        return a if a.any() else None
    finally:
        fim.set()
        if t is not None:
            t.join(timeout=3)
        engine._job_del(jid)


def vasos_em_volta(ref, mask, pulmoes, cfg):
    """Artérias e veias no cubo de 10 cm em volta de cada nódulo. Devolve as máscaras cruas da tarefa ou None.

    É um complemento do nódulo: se a rede faltar ou falhar, o RTSTRUCT de nódulos sai do mesmo jeito.
    """
    import engine
    import radai_lung_vasos as vasos
    jid, fim, log = engine._job_new(), threading.Event(), cfg.get("log")
    leitor = threading.Thread(target=engine.drenar_log, args=(jid, log, fim), daemon=True) if callable(log) else None
    if leitor:
        leitor.start()
    cancelar = cfg.get("cancel_event")
    achados = {TASK: mask} if pulmoes is None else {TASK: mask, "lung": pulmoes}
    cruas = {TASK: achados}
    try:
        vasos.rodar_no_nodulo(engine.run_ts_task, ref, engine._resolve_device(cfg.get("device", "auto")), jid,
                              dict(cruas=cruas, timeout_s=cfg.get("timeout_task_s"), recorte_no_corpo=False),
                              lambda m: engine._log(jid, m))
        return cruas[vasos.TAREFA]
    except Exception as exc:
        if cancelar is not None and cancelar.is_set():
            raise
        registrar_erro(exc, cfg)
        if callable(log):
            log("Nódulos pulmonares: os vasos em volta não saíram (%s). Os nódulos seguem na entrega." % type(exc).__name__)
        return None
    finally:
        fim.set()
        if leitor:
            leitor.join(timeout=3)
        engine._job_del(jid)


def gravar_nodulos(saida, mask, vasos=None):
    """RTSTRUCT dos nódulos, com os vasos em volta deles quando houver."""
    from radai_lung_vasos import observacao
    masks, notas, aneis = {TASK: mask}, {TASK: "ACHADO; sugestão de IA não aprovada."}, None
    if vasos is not None:
        masks.update((k, vasos[k]) for k in ("lung_arteries", "lung_veins") if k in vasos)
        notas.update((k, observacao(k)) for k in masks if k != TASK)
        aneis = {k: v for k, v in vasos.no_nodulo["aneis"].items() if k in masks}
    if not saida.conjunto("nod", masks, "nosso", suavizar_mm=0.0, observacoes=notas, aneis_prontos=aneis):
        raise RuntimeError("Não foi possível gravar o RTSTRUCT de nódulos.")


def transportar(mask, fonte, alvo):
    import numpy as np
    import SimpleITK as sitk
    from scipy import ndimage

    if mask is None:
        return None
    mask = np.asarray(mask, dtype=bool)
    if mask.shape != tuple(reversed(fonte.GetSize())):
        raise ValueError("A máscara não está na grade da fase de origem.")
    if not mask.any():
        return None
    if fonte.IsSameImageGeometryAs(alvo):
        return mask
    caixa = ndimage.find_objects(mask.view(np.uint8), max_label=1)[0]
    for zyx in itertools.product(*[(s.start, s.stop - 1) for s in caixa]):
        ponto = fonte.TransformIndexToPhysicalPoint(tuple(reversed(zyx)))
        indice = alvo.TransformPhysicalPointToContinuousIndex(ponto)
        if any(i < -0.499 or i > n - .501 for i, n in zip(indice, alvo.GetSize())):
            raise ValueError("Um contorno fica fora do campo da referência; escolha outra série.")
    imagem = sitk.GetImageFromArray(mask.view(np.uint8))
    imagem.CopyInformation(fonte)
    novo = sitk.Resample(imagem, alvo, sitk.Transform(3, sitk.sitkIdentity),
                         sitk.sitkNearestNeighbor, 0, sitk.sitkUInt8)
    a = np.array(sitk.GetArrayViewFromImage(novo), dtype=bool, copy=True)
    from radai_geom import rotular
    if rotular(mask)[1] != rotular(a)[1]:
        raise ValueError("A grade de referência perde, divide ou funde contornos desta fase.")
    return a


def _saida(stage, s, cfg, tipo):
    import engine
    import radai_sets
    import radai_output
    import radai_version

    import secrets
    nome = "RS_RadAI_%s_%s_%s_%s.dcm" % (
        tipo, radai_sets.data_do_nome(s), secrets.token_hex(5), s["uid"][-8:])
    return radai_output.Saida(engine, stage, s["pasta"], nome, tasks=(TASK,),
                              versao=radai_version._entrega_txt(),
                              log=cfg.get("log"), modalidade="CT")


def rodar_nodulos(s, cfg, esperado=None, destino=None):
    if destino is None:
        return processar_serie(s, cfg, esperado)["estado"] == "positivo"
    with _trava_serie(s, cfg) as confirmar, _serie(s, esperado) as (stage, ref, _):
        mask = inferir(ref, cfg)
        if mask is not None:
            confirmar()
            gravar_nodulos(_saida(stage, s, cfg, "LUNG"), mask)
        if destino is not None:
            return transportar(mask, ref, destino)
        return mask is not None


def geometria(ref):
    return {"size_xyz": list(ref.GetSize()), "spacing_xyz": list(ref.GetSpacing()),
            "origin_lps": list(ref.GetOrigin()), "direction": list(ref.GetDirection())}


def medir_lesoes(mask, ref, lobos=None):
    import numpy as np
    from radai_lung_4d import componentes
    if mask is None:
        return []
    spacing = np.asarray(ref.GetSpacing())
    lesions = []
    for n, center, quantos, pedaco in componentes(mask, ref):
        extent = np.array(pedaco._sub.shape[::-1]) * spacing
        lobe = 'indeterminado'
        if isinstance(lobos, dict):
            overlaps = []
            for name, m in lobos.items():
                if np.shape(m) != mask.shape:
                    continue
                local = (m[pedaco.caixa] if hasattr(type(m), "recorte")
                         else np.asarray(m)[pedaco.caixa])
                overlaps.append((int(np.count_nonzero(np.asarray(local, bool) & pedaco._sub)), name))
            if overlaps and max(overlaps)[0] > quantos / 2:
                lobe = max(overlaps)[1]
        lesions.append({"id": "N%03d" % n, "volume_mm3": float(quantos * spacing.prod()),
                        "centro_lps_mm": list(center), "extensao_xyz_mm": extent.tolist(),
                        "lobo": lobe, "origem_lobo": "mascara_lobar" if lobe != 'indeterminado' else None,
                        "origem": TASK, "grade": "nativa"})
    return lesions


def serie_volume(s):
    import SimpleITK as sitk
    with _serie(s) as (_, ref, _):
        return sitk.GetArrayFromImage(ref), tuple(ref.GetSpacing())


abrir_serie = _serie


def registrar_erro(exc, cfg):
    import traceback
    log = (cfg or {}).get('log')
    if callable(log):
        frames = traceback.extract_tb(exc.__traceback__)
        log('LUNG: %s; %s' % (type(exc).__name__, ' > '.join(
            '%s:%d:%s' % (Path(f.filename).name, f.lineno, f.name) for f in frames)))


def _tem_estrutura(caminho):
    import pydicom
    try:
        ds = pydicom.dcmread(caminho, stop_before_pixels=True)
        return any(c.get("ContourSequence") for c in ds.get("ROIContourSequence") or ())
    except (OSError, pydicom.errors.InvalidDicomError):
        return False


def processar_serie(s, cfg, esperado=None):
    import numpy as np
    import radai_lung_receipts as receipts
    from datetime import datetime, timezone
    with _trava_serie(s, cfg) as confirmar:
        preencher = bool(cfg.get('preencher'))
        arquivos, identidade, assinatura = _inspecionar(s, preencher)
        if esperado is not None and esperado != assinatura:
            raise Explicado("Esta série mudou ou não está mais aberta. Abra a pasta de novo.")
        cached = None if cfg.get('refazer') else receipts.ler(s, assinatura)
        receber = cfg.get('receber_resultado')
        nativas = None
        if cached:

            completo = cached['estado'] == 'vazio' or (cached.get('vasos') == 'ok') == bool(cfg.get('vasos'))
            nativas = receipts.ler_mascaras(s, cached) if callable(receber) or not completo else None
            if completo and (not callable(receber) or nativas is not None):
                if nativas is not None:
                    with _serie(s, assinatura, preencher) as (_, ref, _):
                        receber(ref, *nativas)
                confirmar()
                return dict(cached, reutilizado=True)
        paciente, emissor, estudo, frame = identidade
        r = {"schema": receipts.SCHEMA, "recipe": receipts.RECIPE, "task": TASK,
             "series_uid": s['uid'], "study_uid": estudo, "frame_uid": frame,
             "paciente_chave": hashlib.sha256((paciente + '\0' + emissor).encode()).hexdigest(),
             "assinatura": assinatura, "estado": "falha", "lesoes": [], "outputs": [],
             "created_at": datetime.now(timezone.utc).isoformat(), "reutilizado": False}
        try:
            with _serie(s, assinatura, preencher) as (stage, ref, _):
                r['passo_igualado'] = ref.HasMetaDataKey("passo_igualado")
                lungs, vasos = {}, None
                def receber_pulmoes(m):
                    lungs['mask'] = m
                    if callable(cfg.get('receber_pulmoes')):
                        cfg['receber_pulmoes'](m)
                if nativas is None:
                    mask = inferir(ref, dict(cfg, receber_pulmoes=receber_pulmoes))
                else:
                    mask = nativas[0]
                    receber_pulmoes(nativas[1])
                confirmar()
                r.update(geometria=geometria(ref), lesoes=medir_lesoes(mask, ref),
                         estado="positivo" if mask is not None else "vazio")
                if mask is not None:
                    vasos = vasos_em_volta(ref, mask, lungs.get('mask'), cfg) if cfg.get('vasos') else None
                    r['vasos'] = 'ok' if vasos is not None else 'falha' if cfg.get('vasos') else 'nao_pedido'
                    confirmar()
                    # GUARDA: corte preenchido não existe no exame. O contorno da fase fica na máscara guardada, sem RTSTRUCT próprio.
                    if not r['passo_igualado']:
                        out = _saida(stage, s, cfg, "LUNG")
                        if preencher:
                            # GUARDA: nódulo encostado na parede fina da fase não pode ser recortado pela busca do corpo.
                            out._externo = np.broadcast_to(True, tuple(reversed(ref.GetSize())))
                        path = Path(out._alvo('NOD_'))
                        try:
                            gravar_nodulos(out, mask, vasos)
                        except RuntimeError:

                            if not preencher:
                                raise
                        if preencher and not _tem_estrutura(path):
                            path.unlink(missing_ok=True)
                            r['sem_arquivo'] = True
                        else:
                            r['outputs'] = [{"name": path.name, "sha256": receipts.sha256(path)}]
                r['mascaras_nativas'] = receipts.guardar_mascaras(
                    s, mask, lungs.get('mask'), tuple(reversed(ref.GetSize())))
                confirmar()
                receipts.gravar(s, r)
                if callable(receber):
                    receber(ref, mask, lungs.get('mask'))
                return r
        except Exception as exc:
            import radai_batch
            r.update(estado="adiado" if type(exc).__name__ in ('TaskTravada', 'RecursoPrevisto') else "falha",
                     erro=type(exc).__name__, outputs=[])
            registrar_erro(exc, cfg)
            confirmar()
            receipts.gravar(s, r)
            raise


def opcoes_study(protocolo, esforco, quatro=False):
    from radai_velocidade_tc import NIVEIS, esforco_atual
    if protocolo is None:
        protocolo = "sbrt_pulmao" if quatro else "nodulos"
    if protocolo not in (("torax_mama", "sbrt_pulmao") if quatro else
                         ("nodulos", "torax_mama", "sbrt_pulmao")):
        raise ValueError("Escolha um protocolo de tórax disponível.")
    if esforco is None:
        esforco = esforco_atual()
    if not isinstance(esforco, str) or esforco not in NIVEIS:
        raise ValueError("Escolha um esforço de processamento disponível.")
    return protocolo, esforco


def processar_com_protocolo(s, cfg, protocolo, esforco, assinatura, receber=None):
    import radai_batch
    protocolo, esforco = opcoes_study(protocolo, esforco, quatro=True)
    pedido = dict(s, modo="perso", protocolos=[protocolo], protocolos_3d=[],
                  tasks={TASK: True}, tasks_marcadas=[TASK], achado_declarado=True,
                  esforco=esforco, comparacao={}, anatomia_geral_full=False)
    possui_nodulo = None

    def conferir(ref, mask):
        nonlocal possui_nodulo
        possui_nodulo = mask is not None and bool(mask.any())

    resultado = radai_batch._uma_serie(
        pedido, False, None, cfg.get("device", "auto"), cfg.get("python_exe"),
        cfg.get("timeout_task_s", 10800), 10800, cfg.get("log"),
        cfg["marcadores"], cfg.get("maquina", ""), cfg.get("heartbeat_s", 300),
        cfg.get("suavizar_mm", 1.5), ao_receber_nodulos=conferir,
        ao_receber_4d=receber, assinatura_lung=assinatura)
    if (resultado.get("erro") or resultado.get("pulada") or possui_nodulo is None or
            "oar" not in (resultado.get("conjuntos") or ())):
        raise RuntimeError(resultado.get("erro") or resultado.get("pulada")
                           or "O protocolo de tórax não entregou o STUDY solicitado.")
    if possui_nodulo and not resultado.get("nodulo_no_study"):
        raise RuntimeError("O STUDY foi gravado, mas o nódulo não gerou contorno válido.")
    return possui_nodulo


def rodar_4d(series, uid_sbrt, cfg, parar, avancar, ao_terminar, adicionais=(), protocolo="sbrt_pulmao", esforco=None):
    """Procura o nódulo em cada fase. ao_terminar(série, resultado) recebe cada uma assim que fica pronta.

    Fase que falha não derruba as outras: chega com estado 'falha' e o motivo. Devolve False quando a pessoa cancela.
    """
    import radai_lung_4d as four

    chaves = validar_grupo(series, uid_sbrt, None, adicionais)
    prontas = set()

    def entregar(s, estado, ref=None, mask=None, lungs=None, motivo=None, sem_arquivo=False):
        prontas.add(s["uid"])
        ao_terminar(s, {"estado": estado, "motivo": motivo, "sem_arquivo": sem_arquivo, "pecas": [] if mask is None else four.recortar(mask, ref),
                        "pulmoes": None if ref is None else four.guardar_pulmoes(lungs, ref)})

    if uid_sbrt:
        s = next(s for s in list(series) + list(adicionais) if s["uid"] == uid_sbrt)
        avancar("Processando o STUDY na série escolhida.")
        acabou = threading.Event()

        def vigiar():
            import radai_batch
            while not acabou.wait(.3):
                if parar.is_set():
                    radai_batch.cancelar_serie(uid_sbrt)

        threading.Thread(target=vigiar, daemon=True).start()
        try:
            processar_com_protocolo(s, cfg, protocolo, esforco, chaves[uid_sbrt],
                (lambda ref, mask, lungs: entregar(s, "vazio" if mask is None else "positivo", ref, mask, lungs)) if s in series else None)
        except Exception:
            if parar.is_set():
                return False
            raise
        finally:
            acabou.set()
    falhas = 0
    for i, s in enumerate(series, 1):
        if parar.is_set():
            return False
        if s["uid"] in prontas:
            continue
        avancar("Procurando o nódulo na fase %s · %s de %s", four.rotulo_da_fase(s), str(i), str(len(series)))
        try:
            achado = []
            r = processar_serie(s, dict(cfg, cancel_event=parar, preencher=s["uid"] != uid_sbrt,
                                        receber_resultado=lambda *a: achado.append(a)), chaves[s["uid"]]) or {}
            for ref, mask, lungs in achado:
                entregar(s, "vazio" if mask is None else "positivo", ref, mask, lungs,
                         sem_arquivo=mask is not None and bool(r.get("sem_arquivo") or r.get("passo_igualado")))
        except Exception as exc:
            if parar.is_set():
                return False
            registrar_erro(exc, cfg)
            dito = explicar(exc)
            entregar(s, "falha", motivo=[dito.molde, dito.valores])
            falhas += 1

            if falhas == 2 == i:
                raise
    return True


def _ao_lado_do_zip(pasta):
    """A pasta que recebe o ITV quando o exame veio de um .zip; None quando ele já estava numa pasta.

    GUARDA: o conteúdo do .zip aberto mora numa pasta temporária, que a suíte apaga.
    """
    import radai_series_source
    origem = radai_series_source.zip_de(pasta)
    return origem and Path(origem).with_suffix("")


def exportar(s, grade, masks, cfg, observacoes, cores=None):
    """Grava os contornos na série de referência e devolve o caminho do arquivo. grade é a que foi usada para montá-los."""
    import engine
    import numpy as np
    import radai_archive
    import radai_output

    ao_lado = _ao_lado_do_zip(s["pasta"])
    if ao_lado:
        try:
            pasta_valida(str(ao_lado.parent), cfg)
        except ValueError:
            raise Explicado("Este exame veio de um .zip que está numa pasta sincronizada ou protegida. Copie o .zip para uma pasta de "
                            "trabalho, abra-o de novo e monte o ITV.") from None
        ao_lado.mkdir(exist_ok=True)
        radai_archive.conferir_escrita_no_destino(str(ao_lado))
    with _trava_serie(s, cfg) as confirmar, _serie(s) as (stage, ref, _):
        if not mesma_grade(geometria(ref), grade):
            raise Explicado("Esta série mudou ou não está mais aberta. Abra a pasta de novo.")
        saida = _saida(stage, s, cfg, "ITV4D")
        rt, nomes = engine.build_rtstruct(
            stage, masks, tasks=(TASK,), versao_worker=saida.versao,
            origem={k: "nosso" for k in masks}, suavizar_mm=0.0,
            rotulo=ROTULO_DO_ITV, derivar=False, modalidade="CT",
            exigir_grade=True, cores_por_roi=cores,
            # GUARDA: o contorno já foi conferido na tela. Com parede torácica fina, a busca do corpo perde o pulmão e tiraria o ITV.
            externo=np.broadcast_to(True, tuple(reversed(grade["size_xyz"]))),
            observacoes=observacoes)
        try:
            if len(nomes) != len(masks):
                raise RuntimeError("A exportação não preservou todos os contornos.")
            confirmar()
            destino = os.path.join(ao_lado or s["pasta"], saida.rs_name)
            saida._gravar_arquivo(rt, destino)
            return destino
        finally:
            radai_output._apagar_temp_do_rs(rt, engine)
