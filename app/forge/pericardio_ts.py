"""Pericárdio corrigido, montado como o Heart_ai da Local Suite monta o dele.

1. Roda a task aberta `trunk_cavities` do TotalSegmentator (rótulo 3, pericárdio) num recorte em volta do coração,
   com o envio de estatística de uso desligado. Usa os pesos da Local Suite quando ela está instalada; senão, os do
   próprio TotalSegmentator.
2. Une o coração e o apêndice atrial esquerdo (o coração fica dentro do pericárdio).
3. Tira pulmões, vias aéreas, esôfago, ossos, fígado, estômago, baço e a aorta descendente, e devolve o coração.

As máscaras dos passos 2 e 3 vêm da task `total` do TotalSegmentator: a pasta de saída dela, com um arquivo por
estrutura (heart.nii.gz, aorta.nii.gz, lung_*.nii.gz...). A TC pode vir em qualquer orientação: o cálculo corre em RAS
e as máscaras voltam para a grade original.

Uso: python pericardio_ts.py --tc ct.nii.gz --segmentacoes <saída da task total> --saida <pasta>
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import json
import os
import secrets
import time
from datetime import datetime
from pathlib import Path

import nibabel as nib
import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parent))  # GUARDA: Python embarcado com ._pth ignora a pasta do script
from canonico import gravar_como_original, ler, mascara_ras, sha  # noqa: E402

FORA_DO_PERICARDIO = ("lung_", "trachea", "esophagus", "vertebrae_", "sternum", "rib_", "scapula_", "clavicula_",
                      "liver", "stomach", "spleen", "costal_cartilages")
MARGEM_RECORTE_MM = 50.0
ROTULO_PERICARDIO = 3


def raiz_por_marca(inicio, marca):
    for p in [inicio, *inicio.parents]:
        if (p / marca).exists():
            return p
    return None


def preparar_totalsegmentator(pesos, casa):
    """GUARDA: o config.json com send_usage_stats=false precisa existir antes do import, e as funções de envio
    são trocadas depois dele; o TotalSegmentator, de fábrica, manda um relatório a cada predição."""
    casa.mkdir(parents=True, exist_ok=True)
    cfg_arq = casa / "config.json"
    cfg = {}
    if cfg_arq.exists():
        cfg = json.loads(cfg_arq.read_text(encoding="utf-8-sig") or "{}")
    cfg.setdefault("totalseg_id", "totalseg_" + secrets.token_hex(4))
    cfg.setdefault("prediction_counter", 0)
    cfg["send_usage_stats"] = False
    cfg["statistics_disclaimer_shown"] = True
    cfg_arq.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    os.environ["TOTALSEG_HOME_DIR"] = str(casa)
    if pesos:
        os.environ["TOTALSEG_WEIGHTS_PATH"] = str(pesos)
    import totalsegmentator.config as tsc
    import totalsegmentator.python_api as api

    def nada(*a, **k):
        return None

    for mod in (tsc, api):
        for fn in ("send_usage_stats", "send_usage_stats_application"):
            if hasattr(mod, fn):
                setattr(mod, fn, nada)
    return api


def carregar(seg, nome, tc0):
    arq = seg / f"{nome}.nii.gz"
    return mascara_ras(arq, tc0, arq.name) > 0 if arq.exists() else None


def uniao_por_prefixo(seg, prefixos, forma, tc0):
    m = np.zeros(forma, bool)
    usados = []
    for arq in sorted(seg.glob("*.nii.gz")):
        nome = arq.name[:-7]
        if any(nome == p or (p.endswith("_") and nome.startswith(p)) or nome.startswith(p + "_") or nome == p.rstrip("_")
               for p in prefixos):
            m |= mascara_ras(arq, tc0, arq.name) > 0
            usados.append(nome)
    return m, usados


def aorta_descendente(aorta, coracao, sp):
    """Por corte axial: o componente da aorta que fica atrás do coração (mais de 20 mm posterior ao centro dele)."""
    desc = np.zeros(aorta.shape, bool)
    if not aorta.any() or not coracao.any():
        return desc
    y_cor = np.argwhere(coracao)[:, 1].mean()
    for z in np.flatnonzero(aorta.any(axis=(0, 1))):
        lab, n = ndi.label(aorta[:, :, z])
        for k in range(1, n + 1):
            comp = lab == k
            if (y_cor - np.argwhere(comp)[:, 1].mean()) * sp[1] > 20:  # GUARDA: em RAS, +y é anterior
                desc[:, :, z] |= comp
    return desc


def main(a):
    t0 = time.time()
    ct0, ct = ler(a.tc)
    sp = np.asarray(ct.header.get_zooms()[:3], float)
    forma = ct.shape[:3]
    coracao = carregar(a.segmentacoes, "heart", ct0)
    if coracao is None or not coracao.any():
        raise SystemExit("Sem coração do modelo neste caso: o pericárdio corrigido não sai.")
    api = preparar_totalsegmentator(pesos_ts(a), casa_ts(a))

    mg = np.ceil(MARGEM_RECORTE_MM / sp).astype(int)
    caixa = []
    for d in range(3):
        ix = np.flatnonzero(coracao.any(axis=tuple(i for i in range(3) if i != d)))
        caixa.append(slice(max(int(ix[0]) - mg[d], 0), min(int(ix[-1]) + mg[d] + 1, forma[d])))
    caixa = tuple(caixa)
    o = np.array([c.start for c in caixa])
    aff = ct.affine.copy()
    aff[:3, 3] = ct.affine[:3, :3] @ o + ct.affine[:3, 3]
    recorte = nib.Nifti1Image(np.asarray(ct.dataobj)[caixa].astype(np.int16), aff, ct.header)
    t1 = time.time()
    res = api.totalsegmentator(recorte, None, ml=True, task="trunk_cavities", device="cpu", quiet=True,
                               nr_thr_saving=1)
    t_pred = time.time() - t1
    cav = np.asarray(res.dataobj)
    peri = np.zeros(forma, bool)
    peri[caixa] = cav == ROTULO_PERICARDIO

    laa = carregar(a.segmentacoes, "atrial_appendage_left", ct0)
    cor = coracao | (laa if laa is not None else False)
    uniao = peri | cor
    viz, usados = uniao_por_prefixo(a.segmentacoes, FORA_DO_PERICARDIO, forma, ct0)
    ao = carregar(a.segmentacoes, "aorta", ct0)
    desc = aorta_descendente(ao, coracao, sp) if ao is not None else np.zeros(forma, bool)
    tirar = viz | desc
    corrigido = (uniao & ~tirar) | cor
    lab, n = ndi.label(corrigido, np.ones((3, 3, 3)))
    if n > 1:
        corrigido = lab == (int(np.argmax(ndi.sum(corrigido, lab, range(1, n + 1)))) + 1)
    corrigido = ndi.binary_fill_holes(corrigido)

    dest = a.saida / "pericardio_corrigido.nii.gz"
    gravar_como_original(corrigido, ct0, dest)
    cru = np.zeros(forma, np.uint8)
    cru[caixa] = cav.astype(np.uint8)
    gravar_como_original(cru, ct0, a.saida / "TS_trunk_cavities.nii.gz")
    ml = lambda m: round(float(m.sum() * np.prod(sp) / 1000), 1)
    ficha = dict(
        estrutura="pericardio_corrigido", gerado_em=datetime.now().isoformat(timespec="seconds"),
        metodo="pericárdio da task trunk_cavities (TotalSegmentator 2.18, Dataset343, pesos Apache-2.0) unido ao "
               "coração e ao apêndice atrial esquerdo da task total, menos pulmões, vias aéreas, esôfago, ossos, fígado, "
               "estômago, baço e aorta descendente; o coração fica dentro. Como o pericardio_corrigido da Local Suite.",
        volumes_ml=dict(pericardio_task=ml(peri), coracao=ml(coracao), corrigido=ml(corrigido),
                        ganho_do_coracao=ml(corrigido & ~peri), tirado_dos_vizinhos=ml(uniao & ~corrigido)),
        vizinhos_tirados=usados, recorte=[[int(c.start), int(c.stop)] for c in caixa], segundos_predicao=round(t_pred, 1),
        tc=a.tc.name, sha256_tc=sha(a.tc), arquivo=dest.name, sha256=sha(dest),
        licenca="TotalSegmentator: código Apache-2.0; task trunk_cavities fora da lista comercial (pesos abertos).",
        aviso="Rascunho de IA sujeito a revisão médica.")
    (a.saida / "pericardio.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(dict(ficha["volumes_ml"], segundos=round(time.time() - t0, 1)), ensure_ascii=False))


def pesos_ts(a):
    """Pesos do TotalSegmentator: os informados, os da Local Suite instalada ou, sem ela, os do próprio pacote."""
    if a.pesos_ts:
        return Path(a.pesos_ts)
    suite = Path(a.local_suite) if a.local_suite else None
    if suite is None:
        try:
            from forge_servidor import achar_local_suite
            suite = achar_local_suite()
        except ImportError:
            suite = None
    return suite / "ts_weights" if suite and (suite / "ts_weights").is_dir() else None


def casa_ts(a):
    """Pasta do config.json do TotalSegmentator, onde o envio de estatística fica desligado."""
    if a.casa_ts:
        return Path(a.casa_ts)
    dados = raiz_por_marca(a.saida.resolve(), "forge_projetos.json")
    if dados:
        return dados / "totalseg_casa"
    return Path(os.environ.get("TOTALSEG_HOME_DIR") or Path.home() / ".totalsegmentator")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tc", type=Path, required=True)
    ap.add_argument("--segmentacoes", type=Path, required=True)
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--local-suite", help="pasta da Local Suite, para usar os pesos dela; sem ela, procura a instalada")
    ap.add_argument("--pesos-ts", help="pasta de pesos do TotalSegmentator (TOTALSEG_WEIGHTS_PATH)")
    ap.add_argument("--casa-ts", help="pasta do config.json do TotalSegmentator; padrão: totalseg_casa na raiz de dados "
                                     "da The Forge, senão TOTALSEG_HOME_DIR ou ~/.totalsegmentator")
    main(ap.parse_args())
