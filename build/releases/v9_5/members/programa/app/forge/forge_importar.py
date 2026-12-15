"""Importa imagens e estruturas próprias para o Banco local da The Forge.

Aceita uma pasta com:
- DICOM: séries de TC ou RM, com ou sem RTSTRUCT ou SEG. Cada série vira um caso, e as estruturas que a referenciam
  viram uma máscara por estrutura (forge_dicom.py);
- NIfTI: uma pasta por caso (ou a própria pasta, para um caso só) com a imagem (imagem, ct, image ou mr .nii.gz) e as
  máscaras binárias numa subpasta (estruturas, segmentations, masks, labels ou STRUCTURES), uma por estrutura.

As cópias NIfTI são independentes e guardam somente geometria, unidades e intensidades.
O código de caso é um pseudônimo. Pixels e nomes de estruturas exigem revisão antes de qualquer transferência.

Uso: python forge_importar.py --dados <raiz> --pasta <origem> --nome "<nome do acervo>" [--licenca "..."]
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
# GUARDA: o Python embarcado da Local Suite usa ._pth e não põe a pasta do script no sys.path.
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

import nibabel as nib
import numpy as np

from forge_integridade import copia_tecnica, pasta_local, trava
from forge_baixar import gravar_json, ler_json, tamanho_em_disco
from forge_dicom import casar, converter_caso, nome_de_arquivo, varrer

IMAGENS = ("imagem.nii.gz", "ct.nii.gz", "image.nii.gz", "mr.nii.gz", "CT.nii.gz", "IMAGES/CT.nii.gz", "imagem.nii", "ct.nii",
           "image.nii", "mr.nii", "CT.nii", "IMAGES/CT.nii")
PASTAS_ESTRUTURAS = ("estruturas", "segmentations", "masks", "labels", "mascaras", "STRUCTURES")
LICENCA_PADRAO = "Própria do serviço: não distribuir"


def slug(texto):
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")[:40] or "proprio"


def casos_nifti(pasta):
    """(nome, imagem, pasta de estruturas ou None) para a própria pasta e cada subpasta de primeiro nível."""
    achados = []
    for d in [pasta] + sorted(p for p in pasta.iterdir() if p.is_dir()):
        img = next((d / n for n in IMAGENS if (d / n).is_file()), None)
        if img is None:
            continue
        est = next((d / n for n in PASTAS_ESTRUTURAS if (d / n).is_dir()), None)
        achados.append((d.name, img, est))
    return achados


class Andamento:
    def __init__(self, arquivo, acervo):
        self.arquivo = arquivo
        self.d = dict(acervo=acervo, inicio=datetime.now().isoformat(timespec="seconds"), fim=None, estado="lendo a pasta",
                      feitos=0, total=0, falhas=[], erro=None)
        self.gravar()

    def gravar(self, **campos):
        self.d.update(campos)
        gravar_json(self.arquivo, self.d)


def main(a):
    dados = pasta_local(a.dados)
    with trava(dados / "acervo", "importacao"):
        return importar(a, dados)


def importar(a, dados):
    origem = Path(a.pasta)
    importados = set()
    nome = a.nome.strip()
    if not nome:
        raise ValueError("Informe um nome para o acervo.")
    acervo = "proprio_" + hashlib.sha256(nome.encode("utf-8")).hexdigest()[:20]
    antigo = "proprio_" + slug(nome)
    registro = ler_json(dados / "acervo" / "acervos.json", {})
    if any(x.get("id") == antigo and x.get("nome") == nome and x.get("classe_licenca") == "propria"
           for x in registro.get("acervos", [])):
        acervo = antigo
    raiz = dados / "acervo" / "proprio" / acervo
    andamento = Andamento(dados / "acervo" / "importacao.json", acervo)
    mapa_arq = raiz / "_casos.json"
    mapa = ler_json(mapa_arq, {})
    raiz.mkdir(parents=True, exist_ok=True)

    def id_do_caso(chave):
        h = hashlib.sha256(chave.encode("utf-8")).hexdigest()[:20]
        if h not in mapa:
            mapa[h] = f"{acervo}_{len(mapa) + 1:04d}"
            gravar_json(mapa_arq, mapa)
        return mapa[h]

    try:
        if not origem.is_dir():
            raise SystemExit(f"Pasta não encontrada: {origem}")
        nifti = casos_nifti(origem)
        falhas = []
        if nifti:
            andamento.gravar(estado="importando NIfTI", total=len(nifti))
            for n, (nome, img_path, est) in enumerate(nifti, 1):
                cid = id_do_caso("nifti:" + str(img_path.resolve()))
                destino = raiz / cid
                img = nib.load(str(img_path))
                copia_tecnica(img_path, destino / "imagem.nii.gz")
                estruturas = {}
                for m in sorted(est.glob("*.nii*")) if est else []:
                    mi = nib.load(str(m))
                    if mi.shape != img.shape or not np.allclose(mi.affine, img.affine, rtol=0, atol=1e-4):
                        falhas.append(f"{cid}: {m.name} fora da grade da imagem")
                        continue
                    arquivo = nome_de_arquivo(m.name.split(".nii")[0])
                    if arquivo.casefold() in {k.casefold() for k in estruturas}:
                        raise ValueError("Nomes de máscaras indistinguíveis após normalização.")
                    copia_tecnica(m, destino / "estruturas" / f"{arquivo}.nii.gz")
                    estruturas[arquivo] = m.name.split(".nii")[0]
                gravar_json(destino / "ficha.json", dict(origem="NIfTI importado", forma=[int(s) for s in img.shape[:3]],
                                                        estruturas=estruturas))
                importados.add(cid)
                andamento.gravar(feitos=n, falhas=falhas[-20:])
        else:
            andamento.gravar(estado="lendo o DICOM")
            imagens, conjuntos = varrer(origem)
            pares = casar(imagens, conjuntos)
            if not pares:
                raise SystemExit("Nenhuma série de TC ou RM nem NIfTI reconhecido na pasta.")
            andamento.gravar(estado="convertendo o DICOM", total=len(pares))
            for n, (uid, serie, ligados) in enumerate(pares, 1):
                cid = id_do_caso("dicom:" + uid)
                try:
                    ficha = converter_caso(serie, ligados, raiz / cid)
                    importados.add(cid)
                    falhas.extend(f"{cid}: {erro}" for erro in ficha["falhas"])
                except (ValueError, RuntimeError, OSError) as e:
                    falhas.append(f"{cid}: {str(e)[:200]}")
                andamento.gravar(feitos=n, falhas=falhas[-20:])
        arq = dados / "acervo" / "acervos.json"
        with trava(arq.parent, "registro", espera=3600):
            reg = ler_json(arq, {"acervos": []})
            anterior = next((x for x in reg["acervos"] if x["id"] == acervo), {})
            novo = dict(id=acervo, nome=a.nome.strip(), formato="pastas", raiz=str(raiz),
                        tc="{id}/imagem.nii.gz",
                        pasta_caso="{id}", estruturas="{id}/estruturas", licenca=a.licenca or anterior.get("licenca") or LICENCA_PADRAO,
                        classe_licenca="propria", atribuicao=anterior.get("atribuicao", ""), origem="importado no Banco local",
                        importado_em=datetime.now().isoformat(timespec="seconds"), tamanho_bytes=tamanho_em_disco(raiz))
            reg["acervos"] = [x for x in reg["acervos"] if x["id"] != acervo] + [novo]
            gravar_json(arq, reg)
        andamento.gravar(estado="indexando")
        subprocess.run([sys.executable, "-B", str(APP / "forge_acervo.py"), "--dados", str(dados), "--acervo", acervo],
                       check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        indice = ler_json(arq.parent / "indice.json", {})
        indexados = {i["id"] for i in indice.get("imagens", []) if i["acervo"] == acervo}
        andamento.gravar(importados=len(importados), recusados=andamento.d["total"] - len(importados),
                         indexados=len(importados & indexados))
        if not importados or importados - indexados:
            raise ValueError("A importação não conferiu com o índice. Confira as falhas.")
        andamento.gravar(estado="pronto com avisos" if falhas else "pronto")
    except (SystemExit, OSError, ValueError, subprocess.CalledProcessError) as e:
        andamento.gravar(estado="falhou", erro=str(e))
        print("Falhou:", e)
        return 1
    finally:
        andamento.gravar(fim=datetime.now().isoformat(timespec="seconds"))
    print("Pronto:", acervo)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dados", required=True)
    ap.add_argument("--pasta", required=True)
    ap.add_argument("--nome", required=True)
    ap.add_argument("--licenca", default="")
    sys.exit(main(ap.parse_args()))
