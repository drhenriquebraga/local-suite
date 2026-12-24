# -*- coding: utf-8 -*-
"""PRV da descendente anterior por regras anatômicas, sem pesos treinados.

O traçado é o do PRV LAD Coronary (app/prv_lad_coronary): um caminho contínuo que sai do
óstio, na raiz da aorta, contorna o tronco pulmonar num arco quase horizontal e desce pelo
sulco interventricular anterior até o ápice, sobre as câmaras do MOOSE clin_ct_cardiac e
dentro do Heart_ai acabado. O PRV é um tubo que começa no óstio e inclui o tronco da coronária
esquerda, com margem de 2 mm no trecho horizontal (tronco e arco) e 3 mm na descida. Aqui só se montam
as entradas na grade da TC e se devolve a máscara.
Toda máscara entregue é rascunho sujeito a revisão médica.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

CHAVE = "prv_da"
REFERENCIA = "Braga"
AUTOR = "Dr. Henrique Braga"
NOME = "PRV LAD Coronary"
REPOSITORIO = "https://github.com/drhenriquebraga/prv-lad-coronary"
DESCRICAO_DICOM = ("PRV_DA, rascunho: %s por regras anatômicas sobre "
                   "as câmaras do MOOSE (Braga, PRV LAD Coronary), sem pesos treinados. Sujeito a revisão médica.")
COM_TRONCO = "tronco da coronária esquerda e descendente anterior"
SEM_TRONCO = "descendente anterior, sem o tronco da coronária esquerda,"
PASTA = Path(__file__).resolve().parent / "prv_lad_coronary"
SCRIPT = PASTA / "da_sulco.py"

MARGEM_DESCIDA_MM = 3.0
MARGEM_HORIZONTAL_MM = 2.0
BORDA_CAMARAS_VOXELS = 1
MARGEM_MOOSE_MM = 40.0
VERSAO_CACHE = "MOOSE-Dataset888-PRV-RAS-v2"
MOTOR_CACHE = CHAVE


CAMARAS = {"heart_myocardium": 1, "heart_atrium_left": 2, "heart_atrium_right": 3,
           "heart_ventricle_left": 4, "heart_ventricle_right": 5, "aorta": 6, "pulmonary_artery": 13}


def instalado():
    """O traçado não tem peso; depende só do MOOSE cardíaco nesta estação."""
    try:
        import radai_moose_engine as moose
        peso = moose.pasta_do_peso("cardiac")
    except Exception:
        return False
    return bool(peso) and os.path.isfile(os.path.join(peso, "fold_all", "checkpoint_final.pth"))


class SemPRV(ValueError):
    """Faltou uma entrada anatômica; a série segue sem o PRV_DA."""


def _caixa(mascara, esp_zyx, margem_mm, forma):
    caixa = []
    for eixo in range(3):
        idx = np.flatnonzero(mascara.any(axis=tuple(i for i in range(3) if i != eixo)))
        folga = int(np.ceil(margem_mm / esp_zyx[eixo]))
        caixa.append(slice(max(0, int(idx[0]) - folga), min(forma[eixo], int(idx[-1]) + folga + 1)))
    return tuple(caixa)


def _densa(m):
    return np.asarray(m, dtype=bool)


def _imagem(arr, ref_recorte, dtype):
    import SimpleITK as sitk
    img = sitk.GetImageFromArray(np.ascontiguousarray(arr.astype(dtype, copy=False)))
    img.CopyInformation(ref_recorte)
    return img


def _camaras_moose(recorte, caixa, dispositivo, python_exe, log):
    """Mapa do MOOSE cardíaco no recorte, já com os rótulos que o da_sulco espera."""
    import SimpleITK as sitk
    import radai_cache_tasks as cache
    import radai_moose_engine as moose
    ok, motivo = moose.disponivel("cardiac")
    if not ok:
        raise SemPRV("MOOSE cardíaco indisponível: " + motivo)
    tabela = moose.rotulos("cardiac")
    para = {v: CAMARAS[n] for v, n in tabela.items() if n in CAMARAS}
    if len(set(para.values())) != len(CAMARAS):
        raise SemPRV("O mapa de rótulos do MOOSE cardíaco não tem todas as câmaras.")
    forma = tuple(reversed(recorte.GetSize()))

    def fontes():
        peso = Path(moose.pasta_do_peso("cardiac"))
        return [peso / "fold_all" / "checkpoint_final.pth", peso / "plans.json", peso / "dataset.json",
                Path(moose.__file__)]

    def executar():
        trab = tempfile.mkdtemp(prefix="radai_prv_moose_")
        try:
            entrada, saida = os.path.join(trab, "tc_0000.nii.gz"), os.path.join(trab, "camaras.nii.gz")


            from radai_v9_motores import reorientar, voltar_grade
            entrada_modelo = reorientar(recorte, "RAS")
            sitk.WriteImage(entrada_modelo, entrada)
            ok, motivo = moose.rodar("cardiac", entrada, saida, python_exe=python_exe,
                                     dispositivo=dispositivo or "cpu", log=log)
            if not ok:
                raise RuntimeError(motivo)
            pred = voltar_grade(sitk.ReadImage(saida), entrada_modelo, recorte, False)
            arr = sitk.GetArrayFromImage(pred)
            if arr.shape != forma:
                raise ValueError("O MOOSE devolveu forma %s para o recorte %s." % (arr.shape, forma))
            return arr.astype(np.uint8, copy=False)
        finally:
            shutil.rmtree(trab, ignore_errors=True)

    dados = {}
    bruto = cache.rotulos_de_motor(MOTOR_CACHE, [s.start for s in caixa] + [s.stop for s in caixa], forma,
                                   dispositivo, VERSAO_CACHE, fontes, executar, dados=dados)
    if bruto.shape != forma:
        raise ValueError("Mapa do MOOSE cardíaco incompatível com o recorte.")
    camaras = np.zeros(forma, np.uint8)
    for v, alvo in para.items():
        camaras[bruto == v] = alvo
    return camaras, bool(dados.get("do_cache"))


def tracar(ref, masks, dispositivo=None, python_exe=None, log=None, estudo=None):
    """Devolve (máscara na grade da TC, ficha). `ref` é a TC SimpleITK; `masks` já tem o coração acabado.

    `estudo`, quando vem um dicionário, recebe as câmaras e a linha para o estudo cardíaco."""
    import SimpleITK as sitk
    log = log or (lambda *_: None)
    forma = tuple(reversed(ref.GetSize()))
    if "pericardium" not in masks or "heart" not in masks:
        raise SemPRV("Sem pericárdio e coração nesta série: o PRV_DA não sai.")
    peri = _densa(masks["pericardium"]) | _densa(masks["heart"])
    if peri.shape != forma or not peri.any():
        raise SemPRV("Pericárdio vazio ou fora da grade da TC.")
    # GUARDA: a linha e o tubo só podem usar o Heart_ai acabado; o pericárdio serve apenas para o recorte da rede.
    limite = _densa(masks["heart"])
    if not limite.any():
        raise SemPRV("Heart_ai vazio nesta série: o PRV_DA não sai.")
    esp = tuple(reversed(ref.GetSpacing()))
    caixa = _caixa(peri, esp, MARGEM_MOOSE_MM, forma)
    recorte = ref[tuple(slice(s.start, s.stop) for s in reversed(caixa))]
    camaras, do_cache = _camaras_moose(recorte, caixa, dispositivo, python_exe, log)
    if not all(np.any(camaras == k) for k in (1, 4, 5)):
        raise SemPRV("O MOOSE não encontrou miocárdio e ventrículos neste campo.")
    apendice = _densa(masks["atrial_appendage_left"]) if "atrial_appendage_left" in masks else None
    apendice = apendice[caixa] if apendice is not None and apendice.shape == forma else None
    if estudo is not None:
        estudo.update(recorte=recorte, camaras=camaras, apendice=apendice)

    trab = tempfile.mkdtemp(prefix="radai_prv_da_")
    try:
        caminhos = {"tc": os.path.join(trab, "tc.nii.gz"), "camaras": os.path.join(trab, "camaras.nii.gz"),
                    "pericardio": os.path.join(trab, "pericardio.nii.gz")}
        sitk.WriteImage(sitk.Cast(recorte, sitk.sitkInt16), caminhos["tc"])
        sitk.WriteImage(_imagem(camaras, recorte, np.uint8), caminhos["camaras"])
        sitk.WriteImage(_imagem(limite[caixa], recorte, np.uint8), caminhos["pericardio"])
        cmd = [python_exe or sys.executable, "-B", str(SCRIPT), "--tc", caminhos["tc"],
               "--camaras", caminhos["camaras"], "--pericardio", caminhos["pericardio"], "--saida", trab,
               "--margem-mm", str(MARGEM_DESCIDA_MM), "--margem-horizontal-mm", str(MARGEM_HORIZONTAL_MM),
               "--borda-camaras-voxels", str(BORDA_CAMARAS_VOXELS), "--autoria", "Local Suite, traçado automático"]
        if apendice is not None and apendice.any():
            caminhos["apendice"] = os.path.join(trab, "apendice.nii.gz")
            sitk.WriteImage(_imagem(apendice, recorte, np.uint8), caminhos["apendice"])
            cmd += ["--apendice", caminhos["apendice"]]
        from radai_devices import opcoes_de_prioridade_da_inferencia
        ambiente = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=ambiente, timeout=900,
                              **opcoes_de_prioridade_da_inferencia(getattr(subprocess, "CREATE_NO_WINDOW", 0)))
        if proc.returncode != 0:
            raise SemPRV("Traçado do PRV_DA não saiu: " + (proc.stderr or proc.stdout).strip()[-300:])
        saida = os.path.join(trab, "PRV_DA_rascunho.nii.gz")
        arr = sitk.GetArrayFromImage(sitk.ReadImage(saida)) > 0
        if arr.shape != camaras.shape:
            raise ValueError("O PRV_DA voltou numa grade diferente do recorte.")
        with open(os.path.join(trab, "ficha_prv.json"), encoding="utf-8") as f:
            ficha = json.load(f)
        if estudo is not None:
            with open(os.path.join(trab, "linha_central.json"), encoding="utf-8") as f:

                estudo["linha"] = np.array(json.load(f)["linha_mm"], float) * (-1, -1, 1)
            estudo["dados"] = {k: ficha.get(k) for k in ("comprimento_mm", "tronco_mm")}
    finally:
        shutil.rmtree(trab, ignore_errors=True)
    if not arr.any():
        raise SemPRV("O traçado não produziu PRV_DA neste campo.")
    final = np.zeros(forma, dtype=np.uint8)
    final[caixa] = arr
    # GUARDA: a bifurcação pode cair junto do óstio, com tronco_mm perto de zero; quem diz se o tronco entrou é o começo da linha
    trechos = ficha["metodo"]["trechos"]
    com_tronco = trechos["origem"].startswith("óstio")
    ficha = {k: ficha.get(k) for k in ("estrutura", "status", "referencia", "autor_do_metodo", "comprimento_mm",
                                        "arco_horizontal_mm", "tronco_mm", "volume_ml", "lacunas_axiais", "componentes",
                                        "linha_dentro_do_prv",
                                        "fracao_da_linha_sobre_evidencia")}
    ficha.update(repositorio=REPOSITORIO, camaras_do_cache=do_cache, com_tronco=com_tronco,
                 sulco_tapado=bool(trechos.get("sulco_tapado")), recorte_zyx=[[s.start, s.stop] for s in caixa],
                 aviso="Rascunho sujeito a revisão médica.")
    return final, ficha


def preparar(saida, dispositivo, python_exe, enriquecimento, meta, entregar=True):
    """Adia o traçado até o coração e o pericárdio terem passado pelo acabamento da série.

    Com `entregar` falso, o protocolo excluiu o PRV_DA: as câmaras e a linha vão só para o estudo cardíaco."""
    def tracar_da(masks):
        progresso = getattr(saida, "informar_tarefa", None) if entregar else None
        progresso = progresso or (lambda *_: None)
        progresso(CHAVE, "running")
        inicio = time.monotonic()
        estudo = {}
        try:
            import radai_cache_tasks as cache
            ref = getattr(saida, "_img_lida", None)
            if ref is None:
                saida.serie_lida()
                ref = getattr(saida, "_img_lida", None)
            if ref is None:
                raise ValueError("TC indisponível na grade original")
            mascara, ficha = tracar(ref, masks, dispositivo, python_exe, saida.log, estudo)
            if not entregar:
                return None, None
            progresso(CHAVE, "completed")
            meta.setdefault("modelos_study", {})[CHAVE] = ficha
            saida.log("PRV_DA: %.1f mL, %s mm de linha (rascunho)." % (ficha.get("volume_ml") or 0,
                                                                     ficha.get("comprimento_mm")))
            avisos = []
            if ficha["sulco_tapado"]:
                avisos.append("PRV_DA: as câmaras encostam na borda do coração e tapam parte do sulco da descendente "
                              "anterior. Ali a linha corre por essa borda. Confira o trecho.")
            if not ficha["com_tronco"]:
                avisos.append("PRV_DA sem o tronco da coronária esquerda: a raiz da aorta não foi encontrada nesta série.")
            for aviso in avisos:
                enriquecimento["avisos"].append(aviso)
                saida.log("Aviso: " + aviso)
            return mascara, DESCRICAO_DICOM % (COM_TRONCO if ficha["com_tronco"] else SEM_TRONCO)
        except SemPRV as exc:
            if not entregar:
                saida.log("Estudo cardíaco: " + str(exc))
                return None, None
            progresso(CHAVE, "empty")
            enriquecimento["avisos"].append(str(exc))
            saida.log("Aviso: " + str(exc))
            return None, None
        except (MemoryError, cache.ReprocessamentoSemMapa):
            raise
        except Exception as exc:
            if not entregar:
                saida.log("Estudo cardíaco indisponível (%s)." % str(exc)[:180])
                return None, None
            aviso = "PRV_DA indisponível (%s)." % str(exc)[:180]
            progresso(CHAVE, "failed")
            enriquecimento.setdefault("falhas", []).append(aviso)
            enriquecimento["avisos"].append(aviso)
            saida.log("Aviso: " + aviso)
            return None, None
        finally:
            if estudo:
                saida.estudo_cardiaco = estudo
            meta.setdefault("tempos_modelos_finais", []).append(
                ("PRV_DA" if entregar else "Estudo cardíaco", time.monotonic() - inicio))
    return tracar_da
