"""Os músculos do ombro e do tronco alto que limitam as drenagens da mama, pela rede aberta MuscleMap 1.4 (MIT).

A rede trabalha corte a corte no plano axial, a 1 mm, e separa 113 músculos e ossos. Aqui ela só vê a altura da axila, e só roda quando
uma drenagem da mama é pedida. Os contornos não saem na entrega: servem de limite para os níveis da axila.
A Local Suite e a Forja usam este mesmo módulo. Saída de IA é rascunho sujeito a revisão médica.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

# GUARDA: o Python embutido do Windows usa python310._pth e ignora o diretório do script.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

from radai_devices import repete_sem_a_placa

IDENT = "musculos_ombro"
MODELO = "contrast_agnostic_wholebody_model"
ARQUIVOS = {MODELO + ".pth": dict(bytes=104884148, sha256="45dfa2843d2e0b1fd842152d6a79bfd4bcb90899c076ceb6346c59da9a79a16c"),
            MODELO + ".json": dict(bytes=10555, sha256="82c74f854ab74d8770e6e2b9a240bd23ccc646a7b71b13e6cfd8f9919d2acb26")}
FONTE = "https://zenodo.org/records/21929873"
CLASSES = 113
JANELA, LOTE, SOBRA = 256, 4, 0.5
MARCOS, FOLGA_MM = ("scapula_left", "scapula_right", "clavicula_left", "clavicula_right", "sternum"), 40
# GUARDA: muda junto com qualquer conta que altere o mapa; é ela que invalida o que está no cache.
VERSAO = "musclemap-1.4-axila-v1"

CHAVE, LADOS = "mama_drenagens", ("left", "right")
LADOS_DO_PROTOCOLO = {"mama": LADOS, "mama_esquerda": ("left",), "mama_direita": ("right",)}

RAM_MB, VRAM_MB = 3000, 2500
SEGUNDOS_POR_CORTE = {"cpu": 6.0, "intel": 1.8, "cuda": 0.7}
TETO_S = 4 * 3600
INDISPONIVEL = "As drenagens da mama usam a rede de músculos do ombro, que não está nesta estação."
COMO_TRAZER = " Para trazer: rode o instalador desta versão com internet ou com o pacote completo no pendrive."


def lados_validos(protocolos, pedidos):
    """Os lados com drenagem pedida que o protocolo Mama escolhido irradia, na ordem de LADOS."""
    irradia = {lado for p in protocolos or () for lado in LADOS_DO_PROTOCOLO.get(p, ())}
    pedidos = pedidos if isinstance(pedidos, (list, tuple, set, frozenset)) else ()
    return tuple(lado for lado in LADOS if lado in irradia and lado in pedidos)


def _pasta(pasta_pesos=None):
    if pasta_pesos is not None:
        return Path(pasta_pesos)
    import radai_models
    return Path(radai_models.pasta_do_modelo(IDENT))


def disponivel(pasta_pesos=None):
    pasta = _pasta(pasta_pesos)
    for nome, ficha in ARQUIVOS.items():
        arq = pasta / nome
        if not arq.is_file() or arq.stat().st_size != ficha["bytes"]:
            return False, INDISPONIVEL + COMO_TRAZER
    return True, ""


def conferir_pesos(pasta):
    for nome, ficha in ARQUIVOS.items():
        soma = hashlib.sha256()
        with (Path(pasta) / nome).open("rb") as f:
            for bloco in iter(lambda: f.read(1 << 20), b""):
                soma.update(bloco)
        if soma.hexdigest() != ficha["sha256"]:
            raise ValueError("Integridade dos pesos do MuscleMap: %s." % nome)


def rotulos(pasta):
    """{valor no mapa: 'nome da estrutura, lado'} na ordem em que a rede devolve os canais."""
    itens = sorted(json.loads((Path(pasta) / (MODELO + ".json")).read_text(encoding="utf-8"))["labels"], key=lambda x: x["value"])
    return {n: "_".join(x["anatomy"].split()) + ("_" + x["side"] if x.get("side") in LADOS else "") for n, x in enumerate(itens, 1)}


def estruturas():
    """Os músculos que as regras da axila leem, com o lado."""
    from radai_axila_vizinhas import DA_ESCAPULA, DAS_DUAS
    return tuple(n + "_" + lado for n in (*DA_ESCAPULA, *DAS_DUAS) for lado in LADOS)


class Rede:
    """Recebe [LOTE, 1, JANELA, JANELA] em float32 e devolve os canais no mesmo dispositivo em que as janelas são somadas."""

    def __init__(self, pasta, dispositivo="cpu"):
        import torch
        from monai.networks.layers import Norm
        from monai.networks.nets import UNet
        conferir_pesos(pasta)
        m = json.loads((Path(pasta) / (MODELO + ".json")).read_text(encoding="utf-8"))["model"]
        rede = UNet(spatial_dims=2, in_channels=1, out_channels=m["out_channels"], channels=m["channels"], act=m["act"],
                    strides=m["strides"], num_res_units=m["num_res_units"], norm=Norm.INSTANCE)
        peso = Path(pasta) / (MODELO + ".pth")
        rede.load_state_dict(torch.load(str(peso), map_location="cpu", weights_only=True))
        self.torch, self.canais, self.onde = torch, m["out_channels"], torch.device(dispositivo)
        rede = rede.eval().to(self.onde)
        if self.onde.type == "cpu" and os.environ.get("RADAI_EXECUTOR"):
            from radai_ts_runner import embrulhar
            rede = embrulhar(rede, "MuscleMap", peso)
        self.rede = rede

    def __call__(self, x):
        with self.torch.no_grad():
            return self.rede(self.torch.from_numpy(x).to(self.onde))


def passos(tam, sobra):
    if tam <= JANELA:
        return [0]
    n = int(np.ceil((tam - JANELA) / (JANELA * (1 - sobra)))) + 1
    return [int(round(x)) for x in np.linspace(0, tam - JANELA, n)]


def segmentar(hu, sp, rede, sobra=SOBRA, avisar=None):
    """hu [x, y, z] em RAS e em HU. Devolve o mapa de rótulos na mesma grade."""
    import torch
    import torch.nn.functional as F
    saida = np.zeros(hu.shape, np.uint8)
    corpo = hu > -300
    if not corpo.any():
        return saida
    # GUARDA: a normalização da rede ignora o zero e usa o volume inteiro; média de um corte só muda o resultado.
    v = hu[hu != 0].astype(np.float64)
    media, desvio = v.mean(), v.std()
    x0, x1 = np.flatnonzero(corpo.any((1, 2)))[[0, -1]]
    y0, y1 = np.flatnonzero(corpo.any((0, 2)))[[0, -1]]
    f = (int(20 / sp[0]), int(20 / sp[1]))
    x0, x1, y0, y1 = max(x0 - f[0], 0), min(x1 + f[0] + 1, hu.shape[0]), max(y0 - f[1], 0), min(y1 + f[1] + 1, hu.shape[1])
    cortes = np.flatnonzero(corpo[x0:x1, y0:y1].any((0, 1)))
    del v, corpo
    forma = (x1 - x0, y1 - y0)
    fina = tuple(max(int(round(n * s)), 1) for n, s in zip(forma, sp[:2]))
    cheia = tuple(max(n, JANELA) for n in fina)
    aqui = getattr(rede, "onde", torch.device("cpu"))
    g = np.exp(-0.5 * ((np.arange(JANELA) - (JANELA - 1) / 2) / (JANELA / 8)) ** 2)
    peso = torch.from_numpy(np.maximum(np.outer(g, g), 1e-3).astype(np.float32)).to(aqui)
    onde = [(i, j) for i in passos(cheia[0], sobra) for j in passos(cheia[1], sobra)]
    conta = torch.zeros(cheia, device=aqui)
    for i, j in onde:
        conta[i:i + JANELA, j:j + JANELA] += peso
    abertos, fila = {}, []

    def passar():
        x = np.zeros((LOTE, 1, JANELA, JANELA), np.float32)
        for k, (*_, janela) in enumerate(fila):
            x[k, 0] = janela
        y = rede(x)
        if not isinstance(y, torch.Tensor):
            y = torch.from_numpy(np.array(y, np.float32))
        for k, (z, i, j, _) in enumerate(fila):
            corte = abertos[z]
            corte[0][:, i:i + JANELA, j:j + JANELA] += y[k] * peso
            corte[1] -= 1
            if not corte[1]:
                soma = (abertos.pop(z)[0] / conta)[None, :, :fina[0], :fina[1]]
                saida[x0:x1, y0:y1, z] = F.interpolate(soma, size=forma, mode="bilinear", align_corners=False)[0].argmax(0).cpu().numpy()
        fila.clear()

    for n, z in enumerate(cortes, 1):
        corte = hu[x0:x1, y0:y1, z].astype(np.float32)
        corte = np.where(corte != 0, (corte - media) / desvio, 0).astype(np.float32)
        t = F.interpolate(torch.from_numpy(corte)[None, None], size=fina, mode="bilinear", align_corners=False)
        t = F.pad(t, (0, cheia[1] - fina[1], 0, cheia[0] - fina[0]))[0, 0].numpy()
        abertos[z] = [torch.zeros((rede.canais, *cheia), device=aqui), len(onde)]

        for i, j in onde:
            fila.append((z, i, j, t[i:i + JANELA, j:j + JANELA]))
            if len(fila) == LOTE:
                passar()
        if avisar:
            avisar(n, len(cortes))
    if fila:
        passar()
    return saida


def so_a_maior(rot):
    """Uma peça por músculo, como a caixa de ferramentas da rede entrega."""
    from scipy import ndimage as ndi
    for n, c in enumerate(ndi.find_objects(rot), 1):
        if c is None:
            continue
        m = rot[c] == n
        pecas, quantas = ndi.label(m)
        if quantas > 1:
            t = np.bincount(pecas.ravel())
            t[0] = 0
            rot[c][m & (pecas != t.argmax())] = 0
    return rot


def altura(marcos, sp_z, cortes):
    """(início, fim) dos cortes da axila: do que os ossos ocupam, com a folga dos dois lados. marcos: índices com osso, de baixo para cima."""
    return max(0, int(min(marcos) - FOLGA_MM / sp_z)), min(cortes, int(max(marcos) + FOLGA_MM / sp_z) + 1)


def caixa_da_axila(ref, base):
    """A faixa da TC que a rede vê, em índices [z, y, x] de ref; None quando os ossos do ombro não estão no campo."""
    from radai_geom import Grade
    from radai_v9_caixas import limites_indices
    if not any(n in base for n in MARCOS[:4]):
        return None
    grade, forma = Grade.de_sitk(ref), tuple(reversed(ref.GetSize()))
    eixo, sinal = grade.eixo_sinal("sup")
    limites = [b[eixo] for b in (limites_indices(base, n) for n in MARCOS) if b is not None]
    if not limites:
        return None
    n = forma[eixo]
    marcos = [i if sinal > 0 else n - 1 - i for par in limites for i in par]
    ini, fim = altura(marcos, grade.spacing[eixo], n)
    return tuple((0, t) if e != eixo else (ini, fim) if sinal > 0 else (n - fim, n - ini) for e, t in enumerate(forma))


def tempo_previsto(cortes, dispositivo):
    """Segundos que a rede deve levar nesta estação."""
    from radai_devices import placa_cuda
    onde = "cuda" if placa_cuda(dispositivo) else "intel" if os.environ.get("RADAI_EXECUTOR") else "cpu"
    return 30 + cortes * SEGUNDOS_POR_CORTE[onde]


def _conferir_memoria():
    import engine
    estado, texto = engine.decidir_ram({"precisa_mb": RAM_MB, "conta_mb": RAM_MB, "regiao": "axila"}, engine.memoria_e_commit())
    if estado == "adiar":
        memoria = engine.memoria_e_commit() or {}
        raise engine.RecursoPrevisto(IDENT, RAM_MB, memoria.get("livre_mb"), memoria.get("commit_livre_mb"), "Músculos do ombro: " + texto)


@repete_sem_a_placa
def rodar(entrada, saida, medidas, pasta, python_exe=None, dispositivo="cpu", log=None, cancelado=None, timeout_s=None, ambiente=None):
    """A rede em processo separado. Devolve (ok, motivo); o que ela mediu entra em medidas."""
    from engine import _encerrar_arvore
    from radai_cads_engine import _torch_device
    from radai_devices import opcoes_de_prioridade_da_inferencia
    with tempfile.TemporaryDirectory(prefix="radai_ombro_") as tmp:
        ficha, registro = Path(tmp) / "medidas.json", Path(tmp) / "rede.log"
        cmd = [str(python_exe or sys.executable), "-u", str(Path(__file__).resolve()), str(entrada), str(saida), str(ficha), str(pasta),
               _torch_device(dispositivo)]
        inicio, lido = time.monotonic(), 0

        def repassar(lido):
            with registro.open("rb") as f:
                f.seek(lido)
                novo = f.read()
            inteiro = novo[:novo.rfind(b"\n") + 1]
            if log:
                for linha in inteiro.decode("utf-8", "replace").splitlines():
                    if linha.strip():
                        log("   músculos do ombro: " + linha.strip()[:160])
            return lido + len(inteiro)

        with registro.open("wb") as canal:
            proc = subprocess.Popen(cmd, stdout=canal, stderr=subprocess.STDOUT, env=dict(ambiente or os.environ, PYTHONIOENCODING="utf-8:replace"),
                                    cwd=tmp, **opcoes_de_prioridade_da_inferencia(getattr(subprocess, "CREATE_NO_WINDOW", 0)))
            while proc.poll() is None:
                if cancelado and cancelado():
                    _encerrar_arvore(proc)
                    proc.wait(30)
                    return False, "a rede de músculos do ombro foi interrompida a pedido"
                if time.monotonic() - inicio > (timeout_s or TETO_S):
                    _encerrar_arvore(proc)
                    proc.wait(30)
                    return False, "a rede de músculos do ombro passou do tempo limite"
                try:
                    proc.wait(1)
                except subprocess.TimeoutExpired:
                    pass
                lido = repassar(lido)
        repassar(lido)
        if proc.returncode or not ficha.is_file() or not Path(saida).is_file():
            fim = registro.read_text(encoding="utf-8", errors="replace").strip()[-1200:]
            return False, "a rede de músculos do ombro terminou com codigo %s: %s" % (proc.returncode, fim)
        medidas.update(json.loads(ficha.read_text(encoding="utf-8")))
        return True, ""


def _mapa_da_rede(rec, pasta, dispositivo, python_exe, log, cancelado, dados):
    """O mapa de rótulos na grade do recorte, [z, y, x]."""
    import SimpleITK as sitk
    from radai_hnlnl_engine import erro_de_placa
    from radai_v9_motores import reorientar, voltar_grade
    _conferir_memoria()
    entrada = sitk.Cast(reorientar(rec, "RAS"), sitk.sitkInt16)
    with tempfile.TemporaryDirectory(prefix="radai_ombro_tc_") as tmp:
        tc, saida = Path(tmp) / "tc.nii", Path(tmp) / "rotulos.nii.gz"
        sitk.WriteImage(entrada, str(tc))
        opcoes = dict(python_exe=python_exe, log=log, cancelado=cancelado)
        ok, motivo = rodar(tc, saida, dados, pasta, dispositivo=dispositivo, **opcoes)
        if not ok and str(dispositivo).lower() != "cpu" and not (cancelado and cancelado()) and erro_de_placa(RuntimeError(motivo)):
            if log:
                log("Músculos do ombro: a placa de vídeo recusou a rede; repetindo no processador.")
            dados["recuo_cpu"] = True
            ok, motivo = rodar(tc, saida, dados, pasta, dispositivo="cpu", **opcoes)
        if not ok:
            raise RuntimeError(motivo)
        mapa = sitk.GetArrayFromImage(voltar_grade(sitk.ReadImage(str(saida)), entrada, rec))
    if mapa.dtype != np.uint8 or mapa.max(initial=0) > CLASSES:
        raise ValueError("Rótulos do MuscleMap incompatíveis com esta versão.")
    return mapa


def contornar(ref, base, *, python_exe=None, dispositivo="cpu", log=None, cancelado=None, pasta_pesos=None, destinos=None):
    """{músculo com o lado: máscara compacta na grade de ref}. base: a anatomia do TotalSegmentator desta TC."""
    import radai_cache_tasks as cache
    import radai_records
    from radai_rotulos import mascaras_compactas
    from radai_v9_motores import AnatomiaAusente, PesoIncompleto
    ok, motivo = disponivel(pasta_pesos)
    if not ok:
        raise PesoIncompleto(motivo)
    caixa = caixa_da_axila(ref, base) if base is not None else None
    if caixa is None:
        raise AnatomiaAusente("O ombro não está no campo desta TC: as drenagens da mama não podem ser desenhadas.")
    pasta = _pasta(pasta_pesos).resolve()
    rec = ref[tuple(slice(a, b) for a, b in reversed(caixa))]
    forma, inteira = tuple(b - a for a, b in caixa), tuple(reversed(ref.GetSize()))
    cortes = rec.GetSize()[2]
    if log:
        log("Músculos do ombro: %d cortes na altura da axila, cerca de %d min." % (cortes, math.ceil(tempo_previsto(cortes, dispositivo) / 60)))
    dados, inicio = {}, time.monotonic()
    mapa = cache.rotulos_de_motor(IDENT, [v for par in caixa for v in par], forma, dispositivo, VERSAO, lambda: [pasta / n for n in ARQUIVOS],
                                  lambda: _mapa_da_rede(rec, pasta, dispositivo, python_exe, log, cancelado, dados), dados=dados)
    cache.registrar_fonte_v9(IDENT)
    do_cache = bool(dados.get("do_cache"))
    segundos = time.monotonic() - inicio
    radai_records.medir_task(IDENT, caixa={"zyx": caixa, "fracao": math.prod(forma) / math.prod(inteira), "margem_mm": FOLGA_MM,
                                           "inferencia_s": 0.0 if do_cache else round(segundos, 2)},
                             dispositivo=str(dados.get("dispositivo", dispositivo)).split(":")[0], recuo=dados.get("recuo_cpu") and not do_cache,
                             pico=None if do_cache else dados, cache={"lido": do_cache})
    quais = set(estruturas() if destinos is None else destinos)
    saiu = mascaras_compactas(mapa, {v: n for v, n in rotulos(pasta).items() if n in quais}, inteira, tuple(a for a, _ in caixa))
    if log:
        log("Músculos do ombro: %d estruturas, %s." % (len(saiu), "do cache" if do_cache else "%d s" % segundos))
    return saiu


def _worker(entrada, saida, ficha, pasta, dispositivo):
    import SimpleITK as sitk
    import torch
    from radai_ts_runner import pico_do_processo_mb
    if dispositivo == "cpu":
        torch.set_num_threads(max(1, min(8, torch.get_num_threads())))
    tc = sitk.ReadImage(entrada)
    inicio = time.monotonic()
    rede = Rede(pasta, dispositivo)
    print("rede pronta em %d s" % (time.monotonic() - inicio), flush=True)

    def avisar(n, total):
        if n % 25 == 0 or n == total:
            print("corte %d de %d, %d s" % (n, total, time.monotonic() - inicio), flush=True)

    hu = sitk.GetArrayViewFromImage(tc).transpose(2, 1, 0)
    rot = so_a_maior(segmentar(hu, tc.GetSpacing(), rede, SOBRA, avisar))
    img = sitk.GetImageFromArray(np.ascontiguousarray(rot.transpose(2, 1, 0)))
    img.CopyInformation(tc)
    sitk.WriteImage(img, saida)
    commit, ws = pico_do_processo_mb()
    medidas = {"dispositivo": dispositivo, "cortes": tc.GetSize()[2], "rede_s": round(time.monotonic() - inicio, 1), "commit_mb": commit, "ws_mb": ws}
    if dispositivo != "cpu":
        medidas.update(torch_peak_mib=torch.cuda.max_memory_allocated() >> 20, torch_reserved_peak_mib=torch.cuda.max_memory_reserved() >> 20)
    Path(ficha).write_text(json.dumps(medidas), encoding="utf-8")


if __name__ == "__main__":
    _worker(*sys.argv[1:])
