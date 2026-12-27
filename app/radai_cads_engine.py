# -*- coding: utf-8 -*-
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

from radai_devices import repete_sem_a_placa

TAREFA = "556"
PASTA_PESO = "Dataset556_GC256"
TREINADOR = "nnUNetTrainerNoMirroring__nnUNetResEncUNetLPlans__3d_fullres"


def pasta_do_peso(base=None):
    if base is None:
        try:
            import radai_models
            base = str(radai_models.pasta_do_modelo("cads_open"))
        except Exception:
            return ""
    p = os.path.join(base, PASTA_PESO, TREINADOR)
    return p if os.path.isdir(p) else ""


def disponivel(base=None):
    p = pasta_do_peso(base)
    if not p:
        return False, "os pesos do CADS não estão nesta estação"
    ck = os.path.join(p, "fold_all", "checkpoint_final.pth")
    if not os.path.isfile(ck):
        return False, "a pasta do CADS existe mas falta o checkpoint"
    try:
        import nnunetv2
    except Exception as e:
        return False, "nnU-Net não importa neste Python (%s)" % type(e).__name__
    return True, ""


def rotulos(base=None):
    import radai_cads
    p = pasta_do_peso(base)
    if not p:
        return {}
    try:
        with open(os.path.join(p, "dataset.json"), encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return {}
    fora = {}
    for nome, idx in (d.get("labels") or {}).items():
        try:
            i = int(idx)
        except Exception:
            continue
        if i <= 0:
            continue
        fora[i] = radai_cads.normalizar(nome)
    return fora


def _torch_device(d):
    d = str(d or "").strip().lower()
    if d in ("gpu", "cuda"):
        return "cuda"
    if d.startswith(("gpu:", "cuda:")) and d.partition(":")[2].isdigit():
        return "cuda:" + d.partition(":")[2]
    return "cpu"


_SCRIPT = r'''
import os, sys, json, multiprocessing
# GUARDA: no Windows o filho do predict_from_files re-importa este script (spawn); sem o guarda __main__ com freeze_support() ele re-executa tudo e fica parado, sem sair.
def _principal():
    # GUARDA: as variaveis do nnU-Net se definem aqui, no filho; definidas na maquina, mudariam o TotalSegmentator.
    for k in ("nnUNet_raw", "nnUNet_preprocessed", "nnUNet_results"):
        os.environ.setdefault(k, sys.argv[4])
    print("Carregando a rede de inferência.", flush=True)
    from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor
    import torch
    pasta_peso, entrada, saida, _tmp, dispositivo = sys.argv[1:6]
    if os.environ.get("RADAI_EXECUTOR"):
        sys.path.insert(0, sys.argv[8])
        from radai_ts_runner import ligar_executor
        ligar_executor()
    # GUARDA: espelhar na inferencia troca esquerda por direita sem erro no log; o padrao do nnUNetPredictor e use_mirroring=True, entao o False e literal.
    p = nnUNetPredictor(
        tile_step_size=0.5, use_gaussian=True, use_mirroring=False,
        device=torch.device(dispositivo), verbose=False,
        verbose_preprocessing=False, allow_tqdm=False)
    p.initialize_from_trained_model_folder(pasta_peso, use_folds=(("all",) if sys.argv[6] == "all" else (int(sys.argv[6]),)),
                                           checkpoint_name="checkpoint_final.pth")
    print("Pesos carregados. Iniciando o processamento da imagem.", flush=True)
    # Prefixo explícito: o nnU-Net continua usando a extensão registrada no peso.
    destino = [os.path.join(saida, "serie")]
    medidas = {}
    arquivo_medidas = sys.argv[7] if len(sys.argv) > 7 else ""
    slicers = getattr(p, "_internal_get_sliding_window_slicers", None)
    if arquivo_medidas and slicers is not None:
        def medir_janelas(*args, **kwargs):
            janelas = slicers(*args, **kwargs)
            medidas["janelas"] = medidas.get("janelas", 0) + len(janelas)
            print("Janelas da rede neste campo: %d." % len(janelas), flush=True)
            return janelas
        p._internal_get_sliding_window_slicers = medir_janelas
    if (os.environ.get("RADAI_PREDICAO_SEQUENCIAL", "1").strip().lower() in ("1", "sim", "true", "yes", "on")
            and hasattr(p, "predict_from_files_sequential")
            and p.configuration_manager.previous_stage_name is None):
        p.predict_from_files_sequential([[entrada]], destino, save_probabilities=False, overwrite=True)
    else:
        p.predict_from_files([[entrada]], destino, save_probabilities=False, overwrite=True,
                             num_processes_preprocessing=1, num_processes_segmentation_export=1)
    if arquivo_medidas:
        try:
            sys.path.insert(0, sys.argv[8])
            from radai_ts_runner import pico_do_processo_mb
            commit,ws = pico_do_processo_mb()
            if commit:
                medidas["commit_mb"] = commit
            if ws:
                medidas["ws_mb"] = ws
        except Exception:
            pass
        with open(arquivo_medidas, "w", encoding="utf-8") as f:
            json.dump(medidas, f)
    print("CADS_OK")


if __name__ == "__main__":
    multiprocessing.freeze_support()
    _principal()
'''


TETO_S = 3600

BATIDA_S = 10

SILENCIO_S = 120


def _tamanho(caminho):
    try:
        return os.path.getsize(caminho)
    except Exception:
        return -1


@repete_sem_a_placa
def rodar(nifti_entrada, destino_nii, python_exe=None, dispositivo="cpu",
          timeout_s=None, log=None, base=None, cancelado=None, *, pasta_treinada=None, dobra="all", nome="CADS", medidas=None,
          ambiente=None):
    if pasta_treinada is None:
        ok, motivo = disponivel(base)
        if not ok:
            return False, motivo
    peso = pasta_treinada or pasta_do_peso(base)
    trab = tempfile.mkdtemp(prefix="radai_cads_")
    script = os.path.join(trab, "roda.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(_SCRIPT)
    saida_dir = os.path.join(trab, "out")
    os.makedirs(saida_dir, exist_ok=True)
    log_path = os.path.join(trab, "cads.log")
    cmd = [python_exe or sys.executable, "-u", script, peso, nifti_entrada,
           saida_dir, trab, _torch_device(dispositivo), str(dobra)]
    arquivo_medidas = os.path.join(trab,"medidas.json")
    cmd.extend((arquivo_medidas if medidas is not None else "",
                os.path.dirname(os.path.abspath(__file__))))
    teto = int(timeout_s or TETO_S)
    try:
        with open(log_path, "wb") as saida:
            from radai_devices import opcoes_de_prioridade_da_inferencia
            proc = subprocess.Popen(cmd, stdout=saida, stderr=subprocess.STDOUT, env=ambiente or os.environ,
                                    **opcoes_de_prioridade_da_inferencia())
            t0 = time.time()
            ultimo = 0
            visto, mudou_em = -1, 0.0
            while proc.poll() is None:
                secs = int(time.time() - t0)
                agora = _tamanho(log_path)
                if agora != visto:
                    visto, mudou_em = agora, time.time()
                if secs - ultimo >= BATIDA_S:
                    ultimo = secs
                    parado = int(time.time() - mudou_em)
                    extra = ""
                    if parado >= SILENCIO_S:
                        extra = " · sem saida nova ha %ds" % parado
                    if log:
                        log("   %s rodando... %ds (still working, please wait)"
                            " · log %.1f KB%s"
                            % (nome, secs, max(agora, 0) / 1024.0, extra))
                if cancelado is not None and cancelado():
                    try:
                        from engine import _encerrar_arvore
                        _encerrar_arvore(proc)
                    except Exception:
                        pass
                    return False, "o CADS foi interrompido a pedido, aos %ds" % secs
                if secs > teto:
                    try:
                        from engine import _encerrar_arvore
                        _encerrar_arvore(proc)
                    except Exception:
                        pass
                    return False, ("o CADS passou do teto de %d s e foi "
                                   "encerrado (aos %ds)" % (teto, secs))
                time.sleep(2)
        if proc.returncode != 0:
            cauda = ""
            try:
                with open(log_path, encoding="utf-8", errors="replace") as f:
                    f.seek(0, os.SEEK_END)
                    fim = f.tell()
                    f.seek(max(0, fim-1800))
                    cauda = f.read()[-1600:]
            except Exception:
                pass
            return False, "o CADS terminou com codigo %s: %s" % (proc.returncode, cauda)
        gerados = [x for x in os.listdir(saida_dir) if x.endswith(".nii.gz")]
        if not gerados:
            return False, "o CADS rodou mas nao gravou saida"
        if medidas is not None:
            try:
                with open(arquivo_medidas, encoding="utf-8") as f:
                    medido = json.load(f)
                for chave in ("janelas","ws_mb","commit_mb"):
                    if isinstance(medido.get(chave), int) and medido[chave] >= 0:
                        medidas[chave] = medido[chave]
            except (OSError, ValueError):
                pass
        shutil.copy2(os.path.join(saida_dir, gerados[0]), destino_nii)
        return True, ""
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, str(e)[:200])
    finally:
        if log:
            try:
                with open(log_path, encoding="utf-8", errors="replace") as f:
                    for linha in f.read().splitlines()[-6:]:
                        log("   cads: " + linha[:160])
            except Exception:
                pass
        shutil.rmtree(trab, ignore_errors=True)


def contornar(stage, python_exe=None, dispositivo="cpu", timeout_s=None,
              log=None, base=None, cancelado=None, *, ref=None):
    import os as _os, time as _t, tempfile as _tmp, shutil as _sh
    ok, motivo = disponivel(base)
    if not ok:
        if log:
            log(u"CADS: %s — o conjunto dele nao sai nesta serie" % motivo)
        return {}
    import SimpleITK as sitk
    import engine as _m
    if ref is None:
        ref = _m.load_sitk(str(stage))
    forma = tuple(int(v) for v in reversed(ref.GetSize()))
    trab = _tmp.mkdtemp(prefix="radai_cads_in_")
    try:
        entrada = _os.path.join(trab, "serie_0000.nii")
        saida = _os.path.join(trab, "saida.nii.gz")
        from radai_v9_motores import reorientar, voltar_grade
        entrada_ras = reorientar(ref, "RAS")
        sitk.WriteImage(entrada_ras, entrada)
        t0 = _t.time()
        ok, motivo = rodar(entrada, saida, python_exe=python_exe,
                           dispositivo=dispositivo, timeout_s=timeout_s,
                           log=log, base=base, cancelado=cancelado)
        if not ok:
            raise RuntimeError(motivo)
        pred = voltar_grade(sitk.ReadImage(saida), entrada_ras, ref)
        masks = masks_da_saida(pred, forma, base=base, ref=ref)
        if log:
            log("CADS: %d estrutura(s) em %ds" % (len(masks), int(_t.time() - t0)))
        return masks
    finally:
        _sh.rmtree(trab, ignore_errors=True)


def conferir_rotulos(nomes, base=None):
    import radai_cads

    permitidos = set(radai_cads.estruturas())
    fora = sorted(set(n for n in (nomes or ()) if n not in permitidos))
    if fora:
        raise ValueError(
            u"o CADS devolveu %d rotulo(s) que nao estao na lista conferida "
            u"deste motor: %s. A lista e de PERMITIDOS -- rotulo novo cai fora "
            u"por omissao, ate alguem olhar o que ele desenha e acrescenta-lo "
            u"a `radai_cads.DE_PARA`. Isto importa mais aqui que nos outros "
            u"motores: o CADS ALIMENTA o RTSTRUCT entregue, por "
            u"`engine.MELHOR_FONTE`." % (len(fora), u", ".join(fora[:8])))


def masks_da_saida(caminho_nii, forma, base=None, *, ref=None):
    import SimpleITK as sitk
    img = caminho_nii if isinstance(caminho_nii, sitk.Image) else sitk.ReadImage(str(caminho_nii))
    if ref is not None:
        from engine import _mesma_grade_para_rotulos
        if not _mesma_grade_para_rotulos(img, ref):
            raise ValueError("O CADS devolveu uma grade física diferente da TC.")
    arr = sitk.GetArrayViewFromImage(img)
    if tuple(int(v) for v in arr.shape) != tuple(int(v) for v in forma):
        raise ValueError("o CADS devolveu forma %s e a serie e %s"
                         % (arr.shape, tuple(forma)))
    tabela = rotulos(base)
    conferir_rotulos(tabela.values(), base=base)
    from radai_rotulos import mascaras_compactas
    return mascaras_compactas(arr, tabela)
