"""Transporte local dos acervos públicos conferidos no catálogo."""
import sys
sys.stdout.reconfigure(encoding="utf-8")

import argparse
import csv
import json
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))
from forge_integridade import atlas_ok, copia_tecnica, dentro, licenca_publica, pasta_local, trava, validar_id
from forge_servidor import gravar_json, ler_json, sha
from forge_acervo import indexar

FONTES = {f["id"]: f for f in ler_json(APP / "forge_fontes.json")["fontes"]
          if f["tipo"] in ("zenodo", "tcia", "http") and licenca_publica(f["licenca"])}
CAMPOS = ("id", "nome", "formato", "tc", "pasta_caso", "estruturas", "licenca", "classe_licenca",
          "atribuicao", "fonte", "segmentacao", "modalidade", "regiao")


def autorizado(ac):
    f = FONTES.get(ac.get("id"))
    return f and ac.get("origem") in ("baixado pela The Forge", "bundle offline da The Forge") and all(
        f.get(k) == ac.get(k) for k in ("licenca", "classe_licenca", "formato", "fonte"))


def passo(n, texto):
    """Uma linha a cada tanto. GUARDA: o servidor encerra o pacote que passa horas sem escrever nada; etapa longa e calada seria morta."""
    if n % 200 == 0:
        print(f"{texto}: {n}", flush=True)


def copiar_caso(raiz, alvo, f, item):
    cid = validar_id(item["id"])
    if not atlas_ok(f["id"], cid) or item.get("licenca") != f["licenca"]:
        return False
    if f["tipo"] == "tcia":
        ficha = ler_json(dentro(raiz, cid + "/ficha.json"), {})
        if ficha.get("colecao") != f["colecao"] or not licenca_publica(ficha.get("licenca")):
            return False
        gravar_json(alvo / cid / "ficha.json", {k: ficha[k] for k in ("colecao", "licenca")})
    if f["formato"] == "nnunet":
        for tipo, chave in (("images", "arquivo_imagem"), ("labels", "arquivo_rotulos")):
            rel = item.get(chave)
            if not rel and tipo == "labels":
                continue
            if not rel or rel not in {f"{tipo}{sub}/{cid}{canal}.nii.gz" for sub in ("Tr", "Ts", "Va")
                                      for canal in (("", "_0000") if tipo == "images" else ("",))}:
                raise ValueError("Arquivo de canal fora do padrão.")
            copia_tecnica(dentro(raiz, rel), dentro(alvo, rel))
    else:
        rel = f["tc"].format(id=cid)
        copia_tecnica(dentro(raiz, rel), dentro(alvo, rel))
        sub = f.get("estruturas", "{id}/segmentations").format(id=cid)
        for p in dentro(raiz, sub).glob("*.nii.gz"):
            nome = validar_id(p.name[:-7])
            if nome in item.get("estruturas", []) or (f["formato"] == "totalsegmentator" and nome in item.get("publicadas", [])):
                copia_tecnica(dentro(raiz, Path(sub) / p.name), dentro(alvo, Path(sub) / p.name))
    return True


def reindexar(pasta, ids):
    indexar(argparse.Namespace(dados=pasta, acervo=ids, limite=0, processos=2))
    idx = ler_json(pasta / "acervo/indice.json")
    if any(erro["acervo"] in ids for erro in idx["falhas"]):
        raise ValueError("Falha ao reindexar a seleção pública.")
    return idx


def montar(dados, destino):
    dados, destino = pasta_local(dados), pasta_local(destino)
    destino.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(prefix=".montando_", dir=destino) as temporaria:
        return _montar(dados, destino, Path(temporaria))


def _montar(dados, destino, pasta):
    lista = []
    selecionados = set()
    idx = ler_json(dados / "acervo/indice.json", {"imagens": [], "acervos": {}})
    for ac in ler_json(dados / "acervo/acervos.json", {"acervos": []})["acervos"]:
        if not autorizado(ac) or not Path(ac["raiz"]).is_dir():
            continue
        f = FONTES[ac["id"]]
        aid = f["id"]
        raiz = pasta_local(ac["raiz"])
        alvo = pasta / "acervos" / aid
        itens = []
        for i in idx["imagens"]:
            if i["acervo"] != aid:
                continue
            item = dict(i, publicadas=idx["acervos"][aid].get("estruturas", []))
            if copiar_caso(raiz, alvo, f, item):
                itens.append(item)
                selecionados.add((aid, i["id"]))
                print(f"Casos copiados: {len(selecionados)}", flush=True)
        if not itens:
            continue
        if f["formato"] == "nnunet":
            ds = ler_json(dentro(raiz, "dataset.json"))
            gravar_json(alvo / "dataset.json", {k: ds[k] for k in ("labels", "channel_names", "modality") if k in ds})
        if f["formato"] == "totalsegmentator":
            with (alvo / "meta.csv").open("w", encoding="utf-8", newline="") as arq:
                csv.writer(arq, delimiter=";").writerows([["image_id", "split"]] + [[i["id"], i.get("divisao")] for i in itens])
        lista.append(dict({k: f[k] for k in CAMPOS if k in f}, raiz=str(alvo), origem="bundle offline da The Forge"))
    if not lista:
        raise ValueError("Sem casos de origem pública verificada para transportar.")
    with tempfile.TemporaryDirectory() as tmp:
        gravar_json(Path(tmp) / "acervo/acervos.json", dict(acervos=lista))
        indice = reindexar(Path(tmp), [a["id"] for a in lista])
    if {(i["acervo"], i["id"]) for i in indice["imagens"]} != selecionados:
        raise ValueError("O índice não corresponde aos casos públicos selecionados.")
    for a in lista:
        a["raiz"] = "acervos/" + a["id"]
    gravar_json(pasta / "indice.json", indice)
    gravar_json(pasta / "acervos_bundle.json", dict(acervos=lista))
    hashes = {}
    for p in pasta.rglob("*"):
        if p.is_file():
            hashes[p.relative_to(pasta).as_posix()] = sha(p)
            passo(len(hashes), "Arquivos somados")
    gravar_json(pasta / "manifesto.json", dict(acervos=[a["id"] for a in lista], sha256=hashes, casos=indice["total"]))
    shutil.copyfile(APP / "Forge-Offline.ps1", pasta / "Forge-Offline.ps1")
    fim = destino / datetime.now().strftime("TheForge_Offline_%Y%m%d_%H%M%S_%f")
    pasta.rename(fim)
    return fim


def instalar(dados, bundle):
    criadas = []
    try:
        return _instalar(dados, bundle, criadas)
    except Exception:
        for pasta in criadas:
            shutil.rmtree(pasta, ignore_errors=True)
        raise


def _instalar(dados, bundle, criadas):
    dados, bundle = pasta_local(dados), pasta_local(bundle)
    manifesto = ler_json(bundle / "manifesto.json")
    if not isinstance(manifesto, dict) or not isinstance(manifesto.get("sha256"), dict):
        raise ValueError("Manifesto inválido.")
    hashes = manifesto["sha256"]
    vistos = set()
    for rel in hashes:
        partes = rel.split("/")
        if (not rel or any(not p or p.endswith((".", " ")) or ":" in p or chr(92) in p for p in partes)
                or rel.casefold() in vistos or dentro(bundle, rel) != bundle / rel):
            raise ValueError("Caminho inválido ou duplicado no pacote.")
        vistos.add(rel.casefold())
    if not {"acervos_bundle.json", "indice.json"}.issubset(hashes):
        raise ValueError("Manifesto de transporte incompleto.")
    for n, (rel, digest) in enumerate(hashes.items(), 1):
        passo(n, "Arquivos conferidos")
        if sha(dentro(bundle, rel)) != digest:
            raise ValueError("Bundle alterado ou incompleto.")
    novos = ler_json(bundle / "acervos_bundle.json")["acervos"]
    if not novos or any(not autorizado(ac) for ac in novos) or [a["id"] for a in novos] != manifesto["acervos"]:
        raise ValueError("Fonte não autorizada no bundle.")
    imagens = dentro(dados, "acervo/imagens")
    imagens.mkdir(exist_ok=True, parents=True)
    if len(set(manifesto["acervos"])) != len(novos):
        raise ValueError("Registro duplicado no transporte.")
    declarados = ler_json(bundle / "indice.json")["imagens"]
    esperados = {(i["acervo"], validar_id(i["id"])) for i in declarados}
    if len(declarados) != len(esperados):
        raise ValueError("Caso duplicado no pacote.")
    if any(rel not in ("acervos_bundle.json", "indice.json") and not any(
            rel.startswith("acervos/" + aid + "/") for aid in manifesto["acervos"]) for rel in hashes):
        raise ValueError("Arquivo sem origem autorizada no pacote.")
    if len(esperados) != manifesto["casos"] or {aid for aid, _ in esperados} != set(manifesto["acervos"]):
        raise ValueError("Índice de transporte inconsistente.")
    for ac in novos:
        aid = ac["id"]
        ac.clear()
        ac.update({k: FONTES[aid][k] for k in CAMPOS if k in FONTES[aid]}, origem="bundle offline da The Forge")
        alvo = Path(tempfile.mkdtemp(prefix=aid + "_", dir=imagens))
        criadas.append(alvo)
        for n, (rel, digest) in enumerate(hashes.items(), 1):
            passo(n, "Arquivos copiados")
            if not rel.startswith("acervos/" + aid + "/"):
                continue
            caminho = dentro(alvo, rel.split("/", 2)[2])
            if caminho.name not in ("meta.csv", "dataset.json", "ficha.json") and not caminho.name.endswith(".nii.gz"):
                raise ValueError("Arquivo não permitido no bundle.")
            caminho.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(dentro(bundle, rel), caminho)
            if sha(caminho) != digest:
                raise ValueError("Falha ao validar a cópia.")
        ac["raiz"] = str(alvo)
    with trava(dados / "acervo", "registro", espera=3600):
        arq = dados / "acervo/acervos.json"
        anterior = ler_json(arq, {"acervos": []})
        idx = arq.parent / "indice.json"
        indice_anterior = ler_json(idx)
        manter = [a for a in anterior["acervos"] if a["id"] not in manifesto["acervos"]]
        if any(a["id"] in manifesto["acervos"] and not autorizado(a) for a in anterior["acervos"]):
            raise ValueError("A estação já usa este identificador em outra origem.")
        antigos = {(i["acervo"], i["id"]) for i in (indice_anterior or {}).get("imagens", [])
                   if i["acervo"] in manifesto["acervos"]}
        if antigos - esperados:
            raise ValueError("Este pacote retiraria casos da estação. Use um pacote com todos os casos existentes.")
        gravar_json(arq, dict(anterior, acervos=manter + novos))
        try:
            atual = reindexar(dados, manifesto["acervos"])
            recebidos = {(i["acervo"], i["id"]) for i in atual["imagens"] if i["acervo"] in manifesto["acervos"]}
            grupos_anteriores = {(i["acervo"], i["id"]): i["grupo"] for i in (indice_anterior or {}).get("imagens", [])
                                 if i["acervo"] in manifesto["acervos"] and i.get("grupo")}
            for i in atual["imagens"]:
                grupo = grupos_anteriores.get((i["acervo"], i["id"]))
                if grupo and grupo != i.get("grupo"):
                    raise ValueError("O pacote trocaria uma imagem já registrada. Importação cancelada.")
            if recebidos != esperados:
                raise ValueError("Os casos instalados divergem do índice de transporte.")
        except Exception:
            gravar_json(arq, anterior)
            if indice_anterior is None:
                idx.unlink(missing_ok=True)
            else:
                gravar_json(idx, indice_anterior)
            raise
    return imagens


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("modo", choices=["montar", "instalar"])
    ap.add_argument("dados", type=Path)
    ap.add_argument("pasta", type=Path)
    args = ap.parse_args()
    with trava(pasta_local(args.dados) / "acervo", "transporte", espera=0):
        print((montar if args.modo == "montar" else instalar)(args.dados, args.pasta))
