"""Motor de nódulos pulmonares por comando: entra a pasta de uma série de TC, saem as máscaras e as medidas.

    python radai_lung_motor.py <pasta da série> <pasta de saída vazia> [--quadros] [--dispositivo auto|cpu|cuda] [--limite s]

Código 0 só quando a busca terminou. `nodulos.json` é a última coisa gravada e tem outro nome até ficar pronto. Em
qualquer outro fim ele não existe, e a última linha impressa traz o motivo em código. Sem tela, sem banco e sem rede
externa; nada do paciente é impresso nem vai para nome de arquivo. Saída: rascunho para revisão médica.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

AQUI = str(Path(__file__).resolve().parent)
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

ESQUEMA = 1
CORTES_MIN = 20
AR_MIN_ML = 300.0
CODIGOS = {"uso": 2, "serie_invalida": 20, "mais_de_uma_serie": 21, "corte_faltando": 22, "fase_de_4d": 23,
           "nao_e_torax": 24, "peso_faltando": 25, "motor_ocupado": 26, "saida_ocupada": 27, "falha": 30}
AVISO = ("Rascunho de busca automática, sujeito a revisão médica. Um resultado sem nódulo não exclui nódulo na imagem.")


class Recusa(Exception):
    """Fim sem busca terminada. `motivo` é o código estável; o texto é para a pessoa e não cita o paciente."""

    def __init__(self, motivo, texto):
        super().__init__(texto)
        self.motivo, self.texto = motivo, texto


def sem_rede():
    """Fecha a saída para fora da máquina neste processo e nos que ele abrir."""
    import ipaddress
    import socket
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", RADAI_URL_VERSOES="0", RADAI_NOTIFICACAO="0",
                      http_proxy="http://127.0.0.1:9", https_proxy="http://127.0.0.1:9", no_proxy="127.0.0.1,localhost")
    ligar = socket.socket.connect

    def connect(self, endereco):
        if isinstance(endereco, tuple):
            try:
                daqui = endereco[0] == "localhost" or ipaddress.ip_address(endereco[0]).is_loopback
            except ValueError:
                daqui = False
            if not daqui:
                raise OSError("O motor de nódulos não usa a rede.")
        return ligar(self, endereco)

    socket.socket.connect = connect


class Vez:
    """Um motor por vez na máquina. A trava é do sistema e se solta sozinha se o processo cair."""

    def __init__(self, pasta=None):
        self.caminho, self.arquivo = Path(pasta or tempfile.gettempdir()) / "radai_motor_de_nodulos.trava", None

    def __enter__(self):
        import msvcrt
        self.arquivo = open(self.caminho, "a+b")
        try:
            self.arquivo.seek(0)
            msvcrt.locking(self.arquivo.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self.arquivo.close()
            raise Recusa("motor_ocupado", "Outra busca de nódulos está rodando nesta máquina.") from None
        return self

    def __exit__(self, *_):
        import msvcrt
        self.arquivo.seek(0)
        msvcrt.locking(self.arquivo.fileno(), msvcrt.LK_UNLCK, 1)
        self.arquivo.close()


def ler_serie(pasta):
    """Os arquivos da única série de TC da pasta, o que o JSON diz dela e o UID de cada corte pela posição."""
    import numpy as np
    import pydicom
    import radai_dicom
    import radai_lung
    import radai_lung_4d
    por_serie = {}
    for p in sorted(Path(pasta).iterdir()):
        if not p.is_file() or not radai_dicom.vale_abrir(str(p))[0]:
            continue
        try:
            ds = pydicom.dcmread(p, stop_before_pixels=True, force=True, specific_tags=["Modality", "SeriesInstanceUID"])
        except Exception:
            continue
        if str(ds.get("Modality", "")) == "CT":
            por_serie.setdefault(str(ds.get("SeriesInstanceUID", "")), []).append(p)
    if not por_serie:
        raise Recusa("serie_invalida", "A pasta não tem imagem de TC.")
    if len(por_serie) > 1:
        raise Recusa("mais_de_uma_serie", "A pasta tem %d séries de TC. Entregue uma por vez." % len(por_serie))
    arquivos = next(iter(por_serie.values()))
    if len(arquivos) < CORTES_MIN:
        raise Recusa("serie_invalida", "A série tem %d cortes; a busca pede pelo menos %d." % (len(arquivos), CORTES_MIN))
    cabecas = []
    for p in arquivos:
        try:
            cabecas.append(radai_lung.ler_ct(str(p)))
        except ValueError as erro:
            raise Recusa("serie_invalida", str(erro)) from None
    unico = lambda *nomes: len({tuple(str(d.get(n, "")) for n in nomes) for d in cabecas}) == 1
    if (not unico("PatientID", "IssuerOfPatientID", "StudyInstanceUID", "FrameOfReferenceUID")
            or not unico("Rows", "Columns", "PixelSpacing", "ImageOrientationPatient")
            or len({str(d.SOPInstanceUID) for d in cabecas}) != len(cabecas)):
        raise Recusa("serie_invalida", "A série mistura identificações, instâncias ou geometrias diferentes.")
    d0 = cabecas[0]
    if radai_lung_4d.fase_respiratoria(d0) is not None:
        raise Recusa("fase_de_4d", "A série é uma fase da TC 4D. Entregue a TC convencional.")
    iop = np.asarray(d0.ImageOrientationPatient, float)
    normal = np.cross(iop[:3], iop[3:])
    if abs(normal[2]) < .98:
        raise Recusa("serie_invalida", "A série não é axial.")
    posicoes = np.array([d.ImagePositionPatient for d in cabecas], float)
    ordem = np.argsort(posicoes @ normal)
    passos = np.diff((posicoes @ normal)[ordem])
    passo = float(np.median(passos))
    if passo > .001 and passos.max() > 1.5 * passo:
        raise Recusa("corte_faltando", "Faltam cortes: há um vão de %.1f mm numa série de %.1f mm." % (passos.max(), passo))
    if passos.min() <= .001 or not np.allclose(passos, passo, rtol=.01, atol=.05):
        raise Recusa("serie_invalida", "A série tem cortes repetidos ou espaçamento irregular.")
    lado = posicoes - posicoes[0] - ((posicoes - posicoes[0]) @ normal)[:, None] * normal
    if np.linalg.norm(lado, axis=1).max() > .1:
        raise Recusa("serie_invalida", "A série tem inclinação do gantry.")
    texto = lambda nome: str(d0.get(nome, "") or "")
    varios = lambda v: "\\".join(str(x) for x in v) if isinstance(v, (list, pydicom.multival.MultiValue)) else str(v or "")
    data = next((n for n in ("AcquisitionDate", "SeriesDate", "StudyDate") if texto(n)), "")
    pid, emissor, estudo = texto("PatientID"), texto("IssuerOfPatientID"), texto("StudyInstanceUID")
    sha = lambda t: hashlib.sha256(t.encode("utf-8")).hexdigest()

    paciente = (dict(chave=sha(pid + "\0" + emissor), origem="paciente", entre_datas=True) if pid.strip()
                else dict(chave=sha("estudo\0" + estudo), origem="estudo", entre_datas=False))
    serie = dict(estudo_uid=estudo, serie_uid=texto("SeriesInstanceUID"), referencial_uid=texto("FrameOfReferenceUID"),
                 data=texto(data) if data else "", data_de=data, cortes=len(arquivos),
                 espessura_mm=float(d0.SliceThickness) if d0.get("SliceThickness") not in (None, "") else None,
                 entre_cortes_mm=round(passo, 4), pixel_mm=[float(v) for v in d0.PixelSpacing],
                 filtro=varios(d0.get("ConvolutionKernel")), contraste=bool(texto("ContrastBolusAgent").strip()),
                 fabricante=texto("Manufacturer"), aparelho=texto("ManufacturerModelName"))
    uids = [(posicoes[i], str(cabecas[i].SOPInstanceUID)) for i in ordem]
    return [str(p) for p in arquivos], paciente, serie, uids


def pesos_da_busca():
    """Os pesos de que a busca precisa, com o SHA-256 de cada um. Falta algum: recusa dizendo qual, sem baixar."""
    import radai_tasks
    base, saida = Path(radai_tasks.pasta_pesos()), []
    pastas = {radai_tasks._numero_do_dataset(p): p for p in radai_tasks._pastas_no_disco(str(base))}
    for numero in sorted(radai_tasks.datasets_necessarios("lung_nodules", recorte_no_corpo=False)):
        nome = pastas.get(numero)
        arquivos = sorted((base / nome).glob("*/fold_*/checkpoint_final.pth")) if nome else []
        if not arquivos:
            raise Recusa("peso_faltando", "Falta o peso %s, usado na busca de nódulos." % (nome or "Dataset%03d" % numero))
        for a in arquivos:
            h = hashlib.sha256()
            with open(a, "rb") as f:
                for bloco in iter(lambda: f.read(1 << 22), b""):
                    h.update(bloco)
            saida.append(dict(dataset=nome, dobra=a.parent.name, bytes=a.stat().st_size, sha256=h.hexdigest()))
    return saida


def ar_do_pulmao_ml(hu, sp):
    """Volume de densidade de pulmão fechado dentro do corpo, numa grade de 4 mm: separa o tórax antes de gastar a rede."""
    import numpy as np
    from scipy import ndimage
    passo = [max(1, int(round(4 / s))) for s in sp]
    r = np.asarray(hu[::passo[0], ::passo[1], ::passo[2]])
    lab, n = ndimage.label((r > -980) & (r < -500))
    if not n:
        return 0.0
    borda = np.unique(np.concatenate([lab[:, [0, -1]].ravel(), lab[:, :, [0, -1]].ravel()]))
    tam = np.bincount(lab.ravel())
    tam[0] = 0
    tam[borda] = 0
    return float(tam[tam > 200].sum() * np.prod([p * s for p, s in zip(passo, sp)]) / 1000)


def buscar(arquivos, dispositivo="auto", limite=None):
    """Roda a rede na série. Devolve a imagem, os nódulos, os pulmões, os lobos e os pontos fora da conta. A pasta temporária some no fim."""
    import engine
    import numpy as np
    import radai_archive
    import radai_lung
    import SimpleITK as sitk
    achado = {}
    with radai_archive.TemporariaDaSerie():
        stage = tempfile.mkdtemp(prefix="radai_lung_")
        engine.copy_sorted(arquivos, stage)
        try:
            ref = engine.load_sitk(stage)
            engine.conferir_volume_contornavel(ref, min_cortes=CORTES_MIN, modalidade="CT")
        except Exception as erro:
            raise Recusa("serie_invalida", "A série não forma um volume de TC (%s)." % type(erro).__name__) from None
        if ref.GetSize()[2] != len(arquivos):
            raise Recusa("corte_faltando", "O volume leu %d de %d cortes." % (ref.GetSize()[2], len(arquivos)))
        sp = ref.GetSpacing()[::-1]
        if ar_do_pulmao_ml(sitk.GetArrayViewFromImage(ref), sp) < AR_MIN_ML:
            raise Recusa("nao_e_torax", "A série não mostra os pulmões.")
        try:
            nod = radai_lung.inferir(ref, dict(device=dispositivo, timeout_task_s=limite,
                                               receber_pulmoes=lambda m: achado.update(pulmoes=m),
                                               receber_lobos=lambda m: achado.update(lobos=m),
                                               receber_pontos_fora=lambda n: achado.update(fora=n)))
        except (engine.TaskTravada, engine.RecursoPrevisto) as erro:
            raise Recusa("motor_ocupado", "A máquina não tem memória ou processador livre agora (%s)." % type(erro).__name__) from None
    pulmoes = achado.get("pulmoes")
    if pulmoes is None or float(np.count_nonzero(pulmoes)) * float(np.prod(sp)) / 1000 < engine.VOLUME_MINIMO_PULMAO_CM3:
        raise Recusa("nao_e_torax", "A rede não achou os pulmões nesta série.")
    return ref, nod, pulmoes, achado.get("lobos"), int(achado.get("fora") or 0)


def quadros(pasta, itens, aneis, hu, ref):
    """Para cada nódulo, o corte do maior eixo num quadro de 10 cm, com a direita do paciente à esquerda, com e sem contorno."""
    import cv2
    import numpy as np
    import radai_lung_medidas as M
    ex, saida = M.Eixos(ref), {}
    por_corte = M.aneis_da_serie(aneis, None)
    (pasta / "quadros").mkdir()
    for it in itens:
        m = ex.vista(it["centro_no_corte"], M.QUADRO_MM, M.QUADRO_PX)
        limpo = M.quadro(hu[it["corte"]], m, M.QUADRO_PX)
        riscado = M.riscar(np.repeat(limpo[:, :, None], 3, 2).copy(), por_corte.get(it["corte"], []), m, 2)
        saida[it["id"]] = nomes = dict(limpo="quadros/%s.png" % it["id"], contorno="quadros/%s_contorno.png" % it["id"])
        for nome, img in ((nomes["limpo"], limpo), (nomes["contorno"], cv2.cvtColor(riscado, cv2.COLOR_RGB2BGR))):
            certo, dados = cv2.imencode(".png", img)
            if not certo:
                raise RuntimeError("quadro não codificado")
            (pasta / nome).write_bytes(dados.tobytes())
    return saida


def _gravar_mapa(caminho, mapa, ref):
    import SimpleITK as sitk
    imagem = sitk.GetImageFromArray(mapa)
    imagem.CopyInformation(ref)
    sitk.WriteImage(imagem, str(caminho), True)


def rodar(entrada, saida, com_quadros=False, dispositivo="auto", limite=None):
    """A busca inteira. Devolve o conteúdo de `nodulos.json`, já gravado."""
    from datetime import datetime, timezone
    from importlib import metadata
    t0, saida = time.time(), Path(saida)
    if not Path(entrada).is_dir():
        raise Recusa("uso", "A pasta da série não existe.")
    if saida.exists() and (not saida.is_dir() or any(saida.iterdir())):
        raise Recusa("saida_ocupada", "A pasta de saída precisa estar vazia.")
    arquivos, paciente, serie, uids = ler_serie(entrada)
    pesos = pesos_da_busca()
    ref, nod, pulmoes, lobos, fora = buscar(arquivos, dispositivo, limite)
    import numpy as np
    import radai_lung_medidas as M
    import radai_lung_vasos as V
    import radai_version
    import SimpleITK as sitk
    hu = sitk.GetArrayViewFromImage(ref)
    vazio = np.zeros(hu.shape, bool) if nod is None else nod
    itens, aneis = M.medir(vazio, hu, ref, pulmoes, lobos) if nod is not None else ([], [])
    ids = {tuple(it["indice_zyx"]): i for i, it in enumerate(itens, 1)}
    mapa = np.zeros(hu.shape, np.uint8 if len(itens) < 256 else np.uint16)
    for centro, caixa, m in V.nodulos_da_mascara(vazio):
        mapa[caixa][m] = ids[tuple(round(float(v), 2) for v in centro)]
    for it in itens:
        for k in ("vasos", "arteria", "veia"):
            it.pop(k)
        aqui = np.array(ref.TransformIndexToPhysicalPoint((0, 0, it["corte"])))
        it["media_dos_eixos_mm"] = round((it["eixo_longo_mm"] + it["eixo_curto_mm"]) / 2, 1)
        it["sop_uid"] = min(uids, key=lambda u: float(((u[0] - aqui) ** 2).sum()))[1]
    zs = np.flatnonzero(pulmoes.any((1, 2)))
    cabeca = ref.GetDirection()[8] > 0
    corta = [nome for toca, nome in ((zs[0] == 0, "pes" if cabeca else "cabeca"),
                                     (zs[-1] == len(pulmoes) - 1, "cabeca" if cabeca else "pes")) if toca]
    saida.mkdir(parents=True, exist_ok=True)
    try:
        _gravar_mapa(saida / "nodulos.nii.gz", mapa, ref)
        _gravar_mapa(saida / "pulmoes.nii.gz", np.asarray(pulmoes, np.uint8), ref)
        imagens = quadros(saida, itens, aneis, hu, ref) if com_quadros and itens else {}
        n = len(itens)
        r = dict(esquema=ESQUEMA, estado="terminada",
                 frase="a busca não encontrou nódulo" if not n else "a busca encontrou %d nódulo%s" % (n, "s" * (n > 1)),
                 aviso=AVISO,
                 motor=dict(produto="Local Suite", versao=radai_version._entrega_txt(), rede="TotalSegmentator lung_nodules",
                            totalsegmentator=metadata.version("TotalSegmentator"), pesos=pesos),
                 busca=dict(menor_mm=M.MICRONODULO_MM, pontos_fora=fora),
                 paciente=paciente, serie=serie,
                 grade=dict(tamanho_xyz=list(ref.GetSize()), espacamento_xyz_mm=[round(v, 5) for v in ref.GetSpacing()],
                            origem_lps_mm=[round(v, 3) for v in ref.GetOrigin()], direcao=[round(v, 6) for v in ref.GetDirection()]),
                 pulmoes=dict(volume_ml=round(float(np.count_nonzero(pulmoes)) * float(np.prod(ref.GetSpacing())) / 1000, 1),
                              cortado_em=corta, lobos=lobos is not None),
                 nodulos=[dict(it, quadros=imagens[it["id"]]) if it["id"] in imagens else it for it in itens],
                 arquivos=dict(nodulos="nodulos.nii.gz", pulmoes="pulmoes.nii.gz",
                               rotulos="em nodulos.nii.gz o valor 1 é o nódulo N1, o 2 é o N2, e assim por diante"),
                 segundos=round(time.time() - t0, 1), criado_em=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        parcial = saida / "nodulos.json.parcial"
        parcial.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(parcial, saida / "nodulos.json")
        return r
    except BaseException:

        for p in sorted(saida.rglob("*"), reverse=True):
            p.rmdir() if p.is_dir() else p.unlink()
        raise


def main(argumentos=None):
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser(description="Busca de nódulos pulmonares numa série de TC.")
    a.add_argument("serie")
    a.add_argument("saida")
    a.add_argument("--quadros", action="store_true")
    a.add_argument("--dispositivo", default="auto", choices=("auto", "cpu", "cuda"))
    a.add_argument("--limite", type=int, default=None, help="segundos para a rede terminar")
    o = a.parse_args(argumentos)
    sem_rede()
    try:
        with Vez():
            r = rodar(o.serie, o.saida, o.quadros, o.dispositivo, o.limite)
        fim = dict(estado="terminada", nodulos=len(r["nodulos"]), texto=r["frase"], segundos=r["segundos"])
        codigo = 0
    except Recusa as erro:
        fim, codigo = dict(estado="recusada", motivo=erro.motivo, texto=erro.texto), CODIGOS[erro.motivo]
    except Exception as erro:

        import traceback
        onde = traceback.extract_tb(erro.__traceback__)[-1]
        fim = dict(estado="falhou", motivo="falha", texto="%s em %s:%d" % (type(erro).__name__, Path(onde.filename).name, onde.lineno))
        codigo = CODIGOS["falha"]
    print(json.dumps(fim, ensure_ascii=False), flush=True)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
