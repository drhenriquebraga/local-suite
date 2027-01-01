# -*- coding: utf-8 -*-
"""Leva a The Forge para a montagem da Local Suite, por manifesto, com a versão carimbada.

O código da The Forge mora na oficina, em forge/app. A montagem acha a pasta pela marca
(forge_servidor.py e web/index.html lado a lado): RADAI_FORGE_FONTE, forge/app da oficina ou a
app/forge/ de um pacote já montado. Só entram os arquivos do manifesto: treino, publicação e
documentos da Forge ficam na oficina.
"""
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

# GUARDA: este módulo é importado pela montagem com a saída capturada (StringIO), que não tem reconfigure.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

MARCA = "forge_servidor.py"
MANIFESTO = (
    "forge_servidor.py", "forge_anatomia.py", "forge_bancada.py", "forge_protocolo.py", "forge_lote.py", "forge_acervo.py", "forge_modelos.py", "forge_baixar.py",
    "forge_dicom.py", "forge_importar.py", "forge_exportar.py", "forge_integridade.py", "forge_offline.py",
    "forge_fontes.json", "Forge-Offline.ps1", "Abrir-Forge.cmd",
    "da_sulco.py", "pericardio_ts.py", "canonico.py",
    "web/index.html", "web/forge.js", "web/forja.js", "web/puxar.js", "web/forge.css",
    "web/portal.js", "web/portal.css", "web/validacao.js",
    "web/img/forge-hero.png", "web/img/icone.svg",
    "web/fontes/Anton-Regular.ttf", "web/fontes/OFL-Anton.txt",
    "docs/GPU_NA_NUVEM.md",
)


def _tem_marca(p):
    return p is not None and (Path(p) / MARCA).is_file() and (Path(p) / "web" / "index.html").is_file()


def achar(raiz):
    """A pasta app/ da The Forge, ou None."""
    env = os.environ.get("RADAI_FORGE_FONTE")
    if env:
        return Path(env) if _tem_marca(env) else None
    raiz = Path(raiz).resolve()
    for pasta in (raiz / "forge" / "app", raiz / "app" / "forge"):
        if _tem_marca(pasta):
            return pasta
    return None


def versao(pasta):
    m = re.search(r'^VERSAO\s*=\s*"([^"]+)"', (Path(pasta) / MARCA).read_text(encoding="utf-8"), re.M)
    if not m:
        raise RuntimeError("forge_servidor.py sem VERSAO")
    return m.group(1)


def itens(raiz):
    """(caminho relativo, caminho absoluto) de cada arquivo do manifesto; recusa se faltar algum."""
    pasta = achar(raiz)
    if pasta is None:
        raise RuntimeError("The Forge não encontrada: aponte RADAI_FORGE_FONTE para a pasta app/ dela.")
    faltam = [rel for rel in MANIFESTO if not (pasta / rel).is_file()]
    if faltam:
        raise RuntimeError("The Forge incompleta: falta " + ", ".join(faltam))
    return [(rel, pasta / rel) for rel in MANIFESTO]


def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def carimbo(raiz):
    lista = itens(raiz)
    return {"produto": "The Forge", "versao": versao(achar(raiz)),
            "arquivos": {rel: _sha(p) for rel, p in lista}}


def copiar(destino, raiz, log=print):
    destino = Path(destino)
    lista = itens(raiz)
    for rel, origem in lista:
        alvo = destino / rel
        alvo.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(origem), str(alvo))
    c = carimbo(raiz)
    (destino / "VERSAO.json").write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log("  forge/  The Forge %s, %d arquivo(s)" % (c["versao"], len(lista)))
    return c
