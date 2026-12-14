"""Catálogo dos modelos de pesos publicados que a Local Suite instalada traz, para a The Forge usar de duas formas:

- partida: o modelo roda no caso e o rótulo escolhido vira o rascunho que a pessoa corrige;
- ajuste fino: os pesos dele são o ponto inicial do treino do modelo novo, em vez de começar do zero.

A licença vem do catálogo de licenças da própria Local Suite (data/licencas_suite.json), lido na hora. O que a
licença dos pesos permite ao modelo derivado decide se ele serve a um projeto de licença aberta.
"""
import json
import os
import re
from pathlib import Path


MODELOS = [
    dict(id="moose-cardiac", nome="MOOSE cardíaco", pasta=("modelos", "moose", "Dataset888_Cardiac"),
         regiao="tórax", repositorio="https://github.com/ENHANCE-PET/MOOSE"),
    dict(id="moose-body-composition", nome="MOOSE composição corporal", pasta=("modelos", "moose", "Dataset778_Body_composition"),
         regiao="corpo", repositorio="https://github.com/ENHANCE-PET/MOOSE"),
    dict(id="moose_ribs", nome="MOOSE arcos costais", pasta=("modelos", "moose_ribs", "Dataset444_Ribs"),
         regiao="tórax", repositorio="https://github.com/ENHANCE-PET/MOOSE"),
    dict(id="cads_open", nome="CADS open, Dataset556", pasta=("modelos", "cads_open", "Dataset556_GC256"),
         regiao="corpo", repositorio="https://github.com/murong-xu/CADS"),
    dict(id="cads_558", nome="CADS open, Dataset558", pasta=("modelos", "cads_558", "Dataset558_OAR258"),
         regiao="cabeça e pescoço", repositorio="https://github.com/murong-xu/CADS"),
    dict(id="cubero_hn", nome="Cubero, 25 OAR de cabeça e pescoço", pasta=("modelos", "cubero_hn", "Dataset355_CuberoCT"),
         regiao="cabeça e pescoço", repositorio="https://doi.org/10.5281/zenodo.17303778"),
    dict(id="cranio_buti", nome="Encéfalo para radioterapia", pasta=("modelos", "cranio_buti"),
         regiao="crânio", repositorio=""),
    dict(id="ts-trunk-cavities", nome="TotalSegmentator trunk_cavities (pericárdio)",
         pasta=("ts_weights", "Dataset343_mediastinum_1786subj"), regiao="tronco",
         repositorio="https://github.com/wasserth/TotalSegmentator"),
]


def arquivo_bancada():
    """Modelos de referência só desta estação: pesos que servem à comparação e não saem com o app."""
    if os.environ.get("FORGE_MODELOS_BANCADA"):
        return Path(os.environ["FORGE_MODELOS_BANCADA"])
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ForgeRT" / "modelos_bancada.json"


def bancada():
    """Lê a bancada local. Cada entrada traz a própria licença, porque o catálogo da Local Suite não a lista."""
    arq = arquivo_bancada()
    if not arq.is_file():
        return []
    try:
        d = json.loads(arq.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return []
    saida = []
    for e in d.get("modelos", []) if isinstance(d, dict) else []:
        if isinstance(e, dict) and e.get("id") and e.get("pasta"):
            saida.append(dict(e, pasta=tuple(e["pasta"]), bancada=True))
    return saida


def _todos():
    ids = {m["id"] for m in MODELOS}
    return MODELOS + [m for m in bancada() if m["id"] not in ids]


def classificar_licenca(texto):
    """O que a licença dos pesos permite ao modelo derivado (ajuste fino) e ao rascunho que ele gera."""
    t = (texto or "").lower()
    if re.search(r"\bnc\b|non-?commercial|by-nc", t):
        return dict(classe="nao_comercial", serve_aberto=False,
                    nota="Não comercial: o derivado herda a restrição e não pode sair com licença aberta comercial.")
    if "by-sa" in t or "sharealike" in t:
        return dict(classe="compartilha_igual", serve_aberto=True,
                    nota="CC BY-SA: o derivado sai sob a mesma licença, com atribuição.")
    if re.search(r"\bcc0\b|\bmit\b|apache|cc by 4\.0|cc-by-4\.0", t):
        return dict(classe="aberta", serve_aberto=True, nota="Aberta: o derivado pode sair sob qualquer licença, com atribuição.")
    return dict(classe="verificar", serve_aberto=False,
                nota="Licença dos pesos não declarada ou própria do fabricante: verificar antes de usar.")


def achar_treinador(base):
    """O treinador é a pasta que tem dataset.json e um fold com checkpoint_final.pth: acha por marca, não por nome."""
    if not base.is_dir():
        return None, []
    for ds in sorted(base.rglob("dataset.json")):
        folds = sorted(p.parent.name for p in ds.parent.glob("fold_*/checkpoint_final.pth"))
        if folds:
            return ds.parent, folds
    return None, []


def catalogo(local_suite):
    licencas = {}
    if local_suite:
        arq = Path(local_suite) / "data" / "licencas_suite.json"
        if arq.is_file():
            d = json.loads(arq.read_text(encoding="utf-8-sig"))
            licencas = {e.get("id"): e for e in d.get("itens", []) if isinstance(e, dict)}
    saida = []
    for m in _todos():
        lic = licencas.get(m["id"]) or m
        trein, folds = achar_treinador(Path(local_suite).joinpath(*m["pasta"])) if local_suite else (None, [])
        rotulos = {}
        if trein:
            ds = json.loads((trein / "dataset.json").read_text(encoding="utf-8-sig"))
            rotulos = {str(v): k for k, v in ds.get("labels", {}).items() if str(v) != "0" and k != "background"}
        classe = classificar_licenca(lic.get("licenca_pesos"))
        saida.append(dict(id=m["id"], nome=m["nome"], regiao=m.get("regiao", ""), repositorio=m.get("repositorio", ""),
                          bancada=bool(m.get("bancada")),
                          instalado=bool(trein), folds=folds, rotulos=rotulos,
                          licenca_pesos=lic.get("licenca_pesos") or "não informada no catálogo da Local Suite",
                          licenca_codigo=lic.get("licenca_codigo") or "", autoria=lic.get("autoria") or "", **classe))
    return saida


def treinador(local_suite, modelo_id):
    m = next((m for m in _todos() if m["id"] == modelo_id), None)
    if m is None:
        raise KeyError(f"Modelo desconhecido: {modelo_id}")
    trein, folds = achar_treinador(Path(local_suite).joinpath(*m["pasta"]))
    if trein is None:
        raise FileNotFoundError(f"Pesos de {m['nome']} não instalados na Local Suite.")
    return trein, folds
