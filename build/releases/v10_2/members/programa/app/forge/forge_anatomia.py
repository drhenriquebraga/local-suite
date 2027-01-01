"""A anatomia guardada de cada TC, num lugar só para todos os projetos: <dados>/anatomia/<acervo>/<caso>/.

Toda estrutura gravada em qualquer projeto entra aqui na hora de salvar, na grade da TC, com quem fez, quando e em que projeto. O projeto
seguinte abre a mesma TC com ela na tela e, se for contornar a mesma estrutura, parte dela. O que o médico revisou só sai do lugar por outra
revisão; a versão que cede fica em versoes/.

Uso: python forge_anatomia.py --dados <raiz FORGE_RT_DADOS> juntar
     python forge_anatomia.py --dados <raiz> publicadas [--processos N]
     python forge_anatomia.py --dados <raiz> indice [--saida <pasta>] [--nuvem <pasta THE FORGE>]
     python forge_anatomia.py --dados <raiz> copiar --destino <pasta THE FORGE> [--folga-gb N] [--limite-gb N]
"""
import argparse
import csv
import html
import io
import json
import os
import re
import shutil
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from forge_integridade import dentro, licenca_publica, trava, validar_id

ESTADOS = ("automatica", "rascunho", "duvida", "revisada")
DO_PROJETO = dict(rascunho="rascunho", duvida="duvida", revisado="revisada")


def _s():
    import forge_servidor
    return forge_servidor


def agora():
    return datetime.now().isoformat(timespec="seconds")


def pasta_da_tc(dados, aid, cid):
    return dentro(dados, Path("anatomia") / validar_id(aid) / validar_id(cid))


def ler(dados, aid, cid):
    ficha = _s().ler_json(pasta_da_tc(dados, aid, cid) / "ficha.json", {})
    return dict(ficha, estruturas=ficha.get("estruturas", {}))


def copiar_arquivo(de, para):
    _s().gravar_atomico(Path(para), lambda p: shutil.copyfile(de, p), ".nii.gz")


def vale_mais(novo, atual):
    """Revisada, com dúvida, rascunho, automática; entre iguais, a mais nova. No mesmo projeto vale o último juízo do médico."""
    a, b = ESTADOS.index(novo["estado"]), ESTADOS.index(atual["estado"])
    if novo["projeto"] == atual["projeto"] and min(a, b) >= 2:
        a = b
    return a > b or a == b and novo["em"] >= atual["em"]


def guardar(dados, aid, cid, origem, *, nome, estado, projeto, volume_ml, em=None, sha256_tc="", **mais):
    """Guarda na TC a máscara `origem`, que está na grade dela. A chave é o nome da estrutura, igual em qualquer projeto."""
    s, origem = _s(), Path(origem)
    chave = s.slug(nome)
    novo = dict(nome=nome, estado=estado, projeto=projeto, volume_ml=volume_ml, em=em or agora(), arquivo=f"{chave}.nii.gz", sha256=s.sha_do_arquivo(origem), **mais)
    with trava(dados, "anatomia"):
        pasta, ficha = pasta_da_tc(dados, aid, cid), ler(dados, aid, cid)
        if sha256_tc and ficha.get("sha256_tc", sha256_tc) != sha256_tc:
            raise ValueError("a imagem desta TC mudou desde a última estrutura guardada")
        atual = ficha["estruturas"].get(chave)
        if atual and all(atual[k] == novo[k] for k in ("sha256", "estado", "projeto")):
            return
        fica, sai = (novo, atual) if not atual or vale_mais(novo, atual) else (atual, novo)
        versoes = (atual or {}).get("versoes", [])
        mesmo_desenho = sai and fica["projeto"] == sai["projeto"] and sai["estado"] == "rascunho"

        if sai and sai["estado"] != "automatica" and not mesmo_desenho:
            quando = "rascunho" if sai["estado"] == "rascunho" else re.sub(r"\D", "", sai["em"])
            velho = {**{k: v for k, v in sai.items() if k != "versoes"}, "arquivo": f"versoes/{chave}/{sai['projeto']}_{quando}.nii.gz"}
            copiar_arquivo(origem if sai is novo else pasta / atual["arquivo"], pasta / velho["arquivo"])
            versoes = [v for v in versoes if v["arquivo"] != velho["arquivo"]] + [velho]
        if fica is novo:
            copiar_arquivo(origem, pasta / novo["arquivo"])
        ficha["estruturas"][chave] = dict(fica, versoes=versoes)
        ficha.update(esquema=1, acervo=aid, caso=cid, **(dict(sha256_tc=sha256_tc) if sha256_tc else {}))
        s.gravar_json(pasta / "ficha.json", ficha)


def dizer(i):
    """De onde veio, em uma linha, para a tela."""
    dia = "/".join(reversed(i["em"][:10].split("-")))
    como = {"revisada": f"revisada por {i.get('revisor')}", "duvida": "com dúvida", "rascunho": "desenho em curso", "automatica": "rascunho automático"}[i["estado"]]
    return f"{como}, {dia}, projeto {i.get('nome_projeto') or i['projeto']}"


def presentes(dados, aid, cid):
    """{rótulo: mL} do mapa de órgãos da TC, contado uma vez por versão do mapa."""
    import nibabel as nib
    import numpy as np
    s, mapa, ficha = _s(), _s().pasta_derivada(dados, aid, cid) / "orgaos.nii.gz", pasta_da_tc(dados, aid, cid) / "orgaos_presentes.json"
    if not mapa.is_file():
        return {}
    st = mapa.stat()
    tem, marca = s.ler_json(ficha, {}), [st.st_size, st.st_mtime_ns]
    if tem.get("marca") != marca:
        img = nib.load(str(mapa))
        n = np.bincount(np.asanyarray(img.dataobj).astype(np.uint8).ravel(), minlength=256)
        ml = float(np.prod(img.header.get_zooms()[:3])) / 1000
        tem = dict(marca=marca, ml={str(v): round(int(k) * ml, 2) for v, k in enumerate(n) if v and k})
        s.gravar_json(ficha, tem)
    return tem["ml"]


def camadas(dados, aid, cid, chaves_do_mapa=(), menos=()):
    """O que a TC tem guardado, para a tela listar: o que os projetos fizeram e o que a base publicou fora do mapa de órgãos."""
    pasta, saida = pasta_da_tc(dados, aid, cid), []
    for k, i in sorted(ler(dados, aid, cid)["estruturas"].items(), key=lambda x: (-ESTADOS.index(x[1]["estado"]), x[1]["nome"].casefold())):
        if k not in menos and i["volume_ml"]:
            saida.append(dict(id=f"guardada:{k}", nome=i["nome"], cor=i.get("cor") or "", ml=i["volume_ml"], fonte=dizer(i), arquivo=str(pasta / i["arquivo"]), valor=1))
    for k, i in _s().ler_json(pasta / "publicadas.json", {}).get("estruturas", {}).items():
        if k not in chaves_do_mapa:
            saida.append(dict(id=f"publicada:{k}", nome=k, cor="", ml=i["ml"], fonte="publicada pela base", arquivo=str(pasta / i["mapa"]), valor=i["valor"]))
    return saida


def volumes(dados, aid, cid, orgaos):
    """{estrutura: mL} do que a TC tem guardado, para o filtro de TCs do projeto novo. Não abre imagem."""
    s, pasta = _s(), pasta_da_tc(dados, aid, cid)
    if not pasta.is_dir():
        return {}
    tem = {orgaos[v]["nome"]: ml for v, ml in s.ler_json(pasta / "orgaos_presentes.json", {}).get("ml", {}).items() if v in orgaos}
    return {**tem, **{i["nome"]: i["volume_ml"] for i in ler(dados, aid, cid)["estruturas"].values() if i["volume_ml"]}}




def redes_de(pasta, rel):
    """As redes por trás de um rascunho, pela ficha ao lado dele. A receita deve às do rascunho de que partiu."""
    s = _s()
    if rel and rel.startswith("segmentacao/"):
        f = s.ler_json((Path(pasta) / rel).parent / "ficha.json", {})
        return [dict(nome=f.get("tarefa", ""), uso="alvo", licenca=f.get("licenca_modelo", ""), fonte="")]
    for _ in range(8):
        ficha = next((f for f in (s.ler_json(p, {}) for p in sorted((Path(pasta) / rel).parent.glob("ficha*.json"))) if f.get("arquivo") == Path(rel).name), {}) if rel else {}
        if not ficha.get("partiu_de") or ficha.get("do_zero"):
            return ficha.get("redes", [])
        rel = ficha["partiu_de"]
    return []


def arquivo_da_partida(est):
    return f"guardada/guardada_{est['id']}.nii.gz"


def partida(pasta, est):
    """(caminho relativo, foi o médico que fez?) do que veio da anatomia guardada para o caso, ou (None, False)."""
    rel = arquivo_da_partida(est)
    ficha = _s().ler_json(Path(pasta) / "guardada" / f"ficha_{est['id']}.json", {})
    return (rel, ficha.get("estado") != "automatica") if ficha and (Path(pasta) / rel).is_file() else (None, False)


def trazer(dados, proj, caso, pasta, estruturas):
    """Põe na pasta do caso o que a TC já tem das estruturas que ninguém desenhou neste projeto: é daí que o desenho parte.

    Vem o que outro projeto guardou ou, na falta, o órgão de mesmo nome do mapa da TC.
    """
    import nibabel as nib
    import numpy as np
    from forge_exportar import restricao
    from forge_protocolo import ADIAR
    s, aid, cid, pasta = _s(), caso["acervo"], caso.get("original", caso["id"]), Path(pasta)
    itens, derivada, mapa = ler(dados, aid, cid)["estruturas"], s.pasta_derivada(dados, aid, cid), None
    orgaos = {s.slug(o["nome"]): (int(v), o) for v, o in s.ler_json(Path(dados) / "derivados/orgaos.json", {}).items()}
    for est in estruturas:
        chave, ficha = s.slug(est["nome"]), pasta / "guardada" / f"ficha_{est['id']}.json"
        i, (valor, orgao) = itens.get(chave), orgaos.get(chave, (0, None))
        if i and (i["projeto"] == proj["id"] or not i["volume_ml"]):
            continue
        if i:
            origem = pasta_da_tc(dados, aid, cid) / i["arquivo"]
            novo = dict(sha256=i["sha256"], estado=i["estado"], projeto=i["projeto"], redes=i.get("redes", []),
                        autoria=dict(desenho=dizer(i), revisao_medica=i["revisor"] if i["estado"] == "revisada" else "pendente"))
        elif orgao and (derivada / "orgaos.nii.gz").is_file():
            origem = derivada / "orgaos.nii.gz"
            fonte = s.ler_json(derivada / "ficha.json", {}).get("fontes", {}).get(orgao["chave"], "mapa de órgãos da TC")
            novo = dict(sha256=f"{s.sha_do_arquivo(origem)}:{valor}", estado="automatica", projeto="", redes=[dict(nome=orgao["nome"], uso="mapa de órgãos", licenca=fonte, fonte="")],
                        autoria=dict(desenho=f"mapa de órgãos da TC: {fonte}", revisao_medica="pendente"))
        else:
            continue
        # GUARDA: rascunho que nasceu de peso com licença mais restrita não entra num projeto que promete licença aberta.
        presa = {restricao(r.get("licenca")) for r in novo["redes"]} - {""}
        if presa and proj.get("licenca_alvo") not in (ADIAR, "CC BY-SA 4.0") or "nao_comercial" in presa or s.ler_json(ficha, {}).get("sha256") == novo["sha256"]:
            continue
        g = s.gravado(pasta, est, s.arquivos_da_estrutura(proj, est))
        if g["vivo"] or g["ficha"] or not origem.is_file():
            continue
        if i:
            copiar_arquivo(origem, pasta / arquivo_da_partida(est))
        else:
            img = nib.load(str(origem))
            mapa = np.asanyarray(img.dataobj) if mapa is None else mapa
            if not (mapa == valor).any():
                continue
            s.gravar_atomico(pasta / arquivo_da_partida(est), lambda p: nib.save(nib.Nifti1Image((mapa == valor).astype(np.uint8), img.affine), str(p)), ".nii.gz")
        s.gravar_json(ficha, dict(novo, arquivo=Path(arquivo_da_partida(est)).name, em=agora()))




def juntar(dados, avisar=print):
    """Põe na anatomia de cada TC o que os projetos já têm: a revisão, o desenho em curso ou o rascunho automático, o que houver de melhor.
    Do projeto arquivado vem só o que o médico fez."""
    s, dados = _s(), Path(dados)
    forge, feitas, falhas = s.Forge(dict(dados=dados, revisor="")), 0, []
    registro = forge.registro()
    for p in registro["projetos"]:
        info = s.ler_json(dados / p["pasta"] / "projeto.json", {})
        if p["pasta"] in registro.get("fontes_proibidas_padrao", []) or not info.get("casos"):
            continue
        proj = dict(info, id=p["id"], _pasta=dados / p["pasta"])
        for caso in info["casos"]:
            for est in s.estruturas_do_projeto(proj):
                try:
                    feitas += _juntar_uma(forge, proj, caso, proj["_pasta"] / "casos" / caso["id"], est, not p.get("arquivado"))
                except (ValueError, OSError) as erro:
                    falhas.append(f"{p['id']} {caso.get('original', caso['id'])} {est['id']}: {erro}")
        avisar(f"{p['id']}: {len(info['casos'])} TCs, {feitas} estruturas até aqui")
    return feitas, falhas


def _juntar_uma(forge, proj, caso, pasta, est, com_automatica):
    import nibabel as nib
    import numpy as np
    s = _s()
    g, rel = s.gravado(pasta, est, s.arquivos_da_estrutura(proj, est)), forge.partida_da_estrutura(proj, pasta, caso, est)
    ficha, feitas = g["ficha"], 0
    achados = [(g["revisao"], DO_PROJETO.get(ficha.get("status")), ficha), (g["rascunho"], "rascunho", g["em_curso"])]
    if com_automatica and rel and not rel.startswith("guardada/"):
        achados.append((pasta / rel, "automatica", {}))
    for arq, estado, f in achados:
        if not arq or not estado:
            continue
        atual = ler(forge.dados, caso["acervo"], caso.get("original", caso["id"]))["estruturas"].get(s.slug(est["nome"]), {})
        em = f.get("fim") or datetime.fromtimestamp(Path(arq).stat().st_mtime).isoformat(timespec="seconds")
        if atual.get("sha256") == s.sha_do_arquivo(arq) or atual and not vale_mais(dict(estado=estado, projeto=proj["id"], em=em), atual) and estado == "automatica":
            continue
        img = nib.load(str(arq))
        ml = round(float(np.count_nonzero(np.asanyarray(img.dataobj))) * float(np.prod(img.header.get_zooms()[:3])) / 1000, 2)
        if ml or f.get("vazio_confirmado"):
            guardar(forge.dados, caso["acervo"], caso.get("original", caso["id"]), arq, nome=est["nome"], estado=estado, projeto=proj["id"], nome_projeto=proj.get("nome", ""),
                    cor=est.get("cor", ""), revisor=f.get("revisor") or "", volume_ml=ml, redes=redes_de(pasta, rel), sha256_tc=f.get("sha256_tc") or "", em=em)
            feitas += 1
    return feitas


def _corpo(arq):
    """O gzip sem o cabeçalho, que leva o nome do arquivo: duas máscaras iguais têm o mesmo corpo."""
    b = arq.read_bytes()
    return b[b.index(0, 10) + 1:] if b[:4] == b"\x1f\x8b\x08\x08" else b


def _mascaras_da_base(origem, rotulos):
    """(nome, imagem, onde) de cada estrutura publicada: um arquivo por estrutura ou, no nnU-Net, um valor por estrutura no mesmo arquivo."""
    import nibabel as nib
    import numpy as np
    if rotulos:
        img = nib.load(str(origem))
        mapa = np.asanyarray(img.dataobj).ravel(order="F")
        for nome, valor in sorted(rotulos.items(), key=lambda x: x[1]):
            yield nome, img, np.flatnonzero(mapa == valor)
        return
    vazia = None
    for arq in sorted(Path(origem).glob("*.nii.gz")):

        corpo = _corpo(arq)
        if corpo == vazia:
            continue
        img = nib.load(str(arq))
        onde = np.flatnonzero(np.asanyarray(img.dataobj).ravel(order="F"))
        if not onde.size:
            vazia = corpo
        yield arq.name[:-7], img, onde


def _uma_publicada(args):
    """As máscaras que vieram com a base, num mapa só, conferido voxel a voxel. O que se sobrepõe vai para um segundo mapa, e assim por diante."""
    import nibabel as nib
    import numpy as np
    dados, aid, cid, origem, credito, rotulos_da_base = args
    s, pasta, derivada = _s(), pasta_da_tc(dados, aid, cid), _s().pasta_derivada(dados, aid, cid)
    if (pasta / "publicadas.json").is_file():
        return cid, None
    mapas, rotulos, ref = [], {}, None
    for nome, img, onde in _mascaras_da_base(origem, rotulos_da_base):
        ref = ref or img
        if img.shape != ref.shape or not np.allclose(img.affine, ref.affine, atol=1e-2):
            return cid, f"{nome}.nii.gz fora da grade"
        if not onde.size:
            continue
        qual = next((k for k, x in enumerate(mapas) if not x[onde].any()), None)
        if qual is None:
            mapas.append(np.zeros(int(np.prod(ref.shape)), np.uint8))
            qual = len(mapas) - 1
        valor = 1 + max((r["valor"] for r in rotulos.values() if r["mapa"] == qual), default=0)
        if valor > 255:
            return cid, "mais de 255 estruturas num mapa"
        mapas[qual][onde] = valor
        rotulos[nome] = dict(mapa=qual, valor=valor, voxels=onde.size, ml=round(onde.size * float(np.prod(img.header.get_zooms()[:3])) / 1000, 2))
    if ref is None:
        return cid, "sem máscara publicada"
    conta = [np.bincount(m, minlength=256) for m in mapas]
    for nome, r in rotulos.items():
        if conta[r["mapa"]][r["valor"]] != r["voxels"]:
            return cid, f"{nome} não confere no mapa"
    mapas = [m.reshape(ref.shape, order="F") for m in mapas]
    nomes = [f"publicadas{'' if k == 0 else '_' + str(k + 1)}.nii.gz" for k in range(len(mapas))]
    for nome, m in zip(nomes, mapas):
        s.gravar_atomico(pasta / nome, lambda p, m=m: nib.save(nib.Nifti1Image(m, ref.affine), str(p)), ".nii.gz")
    valores = {o["chave"]: int(v) for v, o in s.ler_json(Path(dados) / "derivados/orgaos.json", {}).items()}
    conhecidos = [k for k in sorted(rotulos, key=lambda k: -rotulos[k]["voxels"]) if k in valores]

    if conhecidos and not (derivada / "orgaos.nii.gz").is_file():
        orgaos = np.zeros(ref.shape, np.uint8, order="F")
        for k in conhecidos:
            orgaos[mapas[rotulos[k]["mapa"]] == rotulos[k]["valor"]] = valores[k]
        s.gravar_atomico(derivada / "orgaos.nii.gz", lambda p: nib.save(nib.Nifti1Image(orgaos, ref.affine), str(p)), ".nii.gz")
        s.gravar_json(derivada / "ficha.json", dict(fontes={k: credito for k in conhecidos}))
    s.gravar_json(pasta / "publicadas.json", dict(mapas=nomes, estruturas={k: dict(mapa=nomes[r["mapa"]], valor=r["valor"], ml=r["ml"]) for k, r in rotulos.items()}))
    return cid, None


def publicadas(dados, processos=2, avisar=print):
    from concurrent.futures import ProcessPoolExecutor
    s, tarefas, falhas = _s(), [], []
    for ac in s.ler_json(Path(dados) / "acervo/acervos.json", {}).get("acervos", []):
        nnunet = ac.get("formato") == "nnunet"
        rotulos = s.indice(dados)["acervos"].get(ac["id"], {}).get("rotulos") if nnunet else None
        for x in s.indice(dados)["imagens"]:
            if x["acervo"] != ac["id"] or nnunet and not (rotulos and x.get("arquivo_rotulos")):
                continue
            pasta = s.pasta_do_caso_no_acervo(ac, x["id"])
            origem = Path(ac["raiz"]) / ac["estruturas"].format(id=x["id"]) if ac.get("estruturas") else pasta / (x["arquivo_rotulos"] if rotulos else "segmentations")
            if origem.exists():
                tarefas.append((str(dados), ac["id"], x["id"], str(origem), f"publicado por {ac.get('nome', ac['id'])}, {ac.get('licenca')}", rotulos))
    with ProcessPoolExecutor(max(1, processos)) as ex:
        for n, (cid, erro) in enumerate(ex.map(_uma_publicada, tarefas), 1):
            if erro:
                falhas.append(f"{cid}: {erro}")
            if n % 25 == 0 or n == len(tarefas):
                avisar(f"{n} de {len(tarefas)} TCs")
    return len(tarefas), falhas




def linhas(dados):
    """(uma linha por TC, uma linha por TC e estrutura) de tudo o que a Forja conhece."""
    s, dados = _s(), Path(dados)
    acervos = {a["id"]: a for a in s.ler_json(dados / "acervo/acervos.json", {}).get("acervos", [])}
    orgaos = s.ler_json(dados / "derivados/orgaos.json", {})
    nomes, projetos, tcs, ests = {o["chave"]: o["nome"] for o in orgaos.values()}, {}, [], []
    for p in s.ler_json(dados / "forge_projetos.json", {}).get("projetos", []):
        if not p.get("arquivado"):
            for c in s.ler_json(dados / p["pasta"] / "projeto.json", {}).get("casos", []):
                projetos.setdefault((c["acervo"], c.get("original", c["id"])), []).append(p["id"])
    for x in s.indice(dados)["imagens"]:
        aid, cid = x["acervo"], x["id"]
        if aid not in acervos:
            continue
        pasta, onde, minhas = pasta_da_tc(dados, aid, cid), f"CASOS/{aid}/{cid}", []

        def estrutura(chave, nome, estado, ml, arquivo, valor=1, fonte="", projeto="", revisor="", em=""):
            minhas.append(dict(acervo=aid, caso=cid, estrutura=chave, nome=nome, estado=estado, volume_ml=ml, projeto=projeto, revisor=revisor, em=em[:16], arquivo=f"{onde}/{arquivo}", valor=valor, fonte=fonte))
        for k, r in s.ler_json(pasta / "publicadas.json", {}).get("estruturas", {}).items():
            estrutura(k, nomes.get(k, k), "publicada", r["ml"], r["mapa"], r["valor"], acervos[aid].get("nome", aid))
        de_onde = s.ler_json(s.pasta_derivada(dados, aid, cid) / "ficha.json", {}).get("fontes", {})
        for v, ml in presentes(dados, aid, cid).items():
            o = orgaos.get(v) or dict(chave=f"rotulo_{v}", nome=f"rótulo {v}")
            estrutura(o["chave"], o["nome"], "automatica", ml, "orgaos.nii.gz", int(v), de_onde.get(o["chave"], ""))
        for k, i in ler(dados, aid, cid)["estruturas"].items():
            estrutura(k, i["nome"], i["estado"], i["volume_ml"], f"anatomia/{i['arquivo']}", 1, ", ".join(r["nome"] for r in i.get("redes", [])), i["projeto"], i.get("revisor", ""), i["em"])
        esp = x.get("espacamento_mm") or [None] * 3
        conta = lambda estado: sum(e["estado"] == estado for e in minhas)
        tcs.append(dict(acervo=aid, caso=cid, modalidade=x.get("modalidade"), regioes=" ".join(x.get("topografias") or []), contraste=x.get("contraste"), fase=x.get("fase") or "",
                        sexo=x.get("sexo") or "", idade=x.get("idade") or "", pixel_mm=esp[0], corte_mm=esp[2], extensao_z_mm=x.get("extensao_z_mm"), estudo=x.get("estudo") or "",
                        patologia=x.get("patologia") or "", licenca=acervos[aid].get("licenca", ""), publicadas=conta("publicada"), automaticas=conta("automatica"), revisadas=conta("revisada"),
                        projetos=" ".join(projetos.get((aid, cid), [])), pasta=onde))
        ests += minhas
    return tcs, ests


def linhas_da_nuvem(nuvem, menos=()):
    """As linhas das bases que foram direto para o Drive, de INDICE/bases/<base>.json, sem as TCs de `menos`: do que também está aqui vale o daqui."""
    tcs, ests = [], []
    for arq in sorted((Path(nuvem) / "INDICE/bases").glob("*.json")) if nuvem else []:
        try:
            d = _s().ler_json(arq)
            minhas, delas = [], []
            for cid, c in sorted(d["casos"].items()):
                if (d["base"], cid) not in menos:
                    tc = dict(zip(d["colunas"]["casos"], c["linha"]))
                    minhas.append(tc)
                    for x in c["estruturas"]:
                        e = dict(zip(d["colunas"]["estruturas"], x))
                        delas.append({"acervo": d["base"], "caso": cid, **e, "arquivo": f"{tc['pasta']}/{e['arquivo']}"})
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as erro:
            print(f"{arq.name} ficou fora do índice: {type(erro).__name__} {erro}", flush=True)
            continue
        tcs, ests = tcs + minhas, ests + delas
    return tcs, ests


def nuvem_configurada():
    try:
        return _s().carregar_config(None)["nuvem"]
    except SystemExit:
        return ""


def fontes(dados, de_fora=()):
    """As bases públicas: as que já estão aqui e as que a Forja sabe baixar."""
    s, aqui = _s(), Path(__file__).resolve().parent
    tem = {a["id"]: a for a in s.ler_json(Path(dados) / "acervo/acervos.json", {}).get("acervos", [])}
    n = {}
    for x in [*s.indice(dados)["imagens"], *de_fora]:
        n[x["acervo"]] = n.get(x["acervo"], 0) + 1
    saida = []
    for f in s.ler_json(aqui / "forge_fontes.json", {}).get("fontes", []):
        saida.append(dict(fonte=f["id"], nome=f["nome"], modalidade=" ".join(f.get("modalidade", [])), regioes=" ".join(f.get("regiao", [])), casos_na_fonte=f.get("casos"), casos_aqui=n.get(f["id"], 0),
                          estruturas="; ".join(f.get("estruturas_publicadas", [])), licenca=f.get("licenca"), baixar_gb=round((f.get("tamanho_download") or 0) / 1e9, 1),
                          link=f.get("fonte"), credito=f.get("atribuicao")))
    for aid, a in tem.items():
        if aid not in {x["fonte"] for x in saida}:
            saida.append(dict(fonte=aid, nome=a.get("nome", aid), modalidade=" ".join(a.get("modalidade", [])), regioes=" ".join(a.get("regiao", [])), casos_na_fonte="", casos_aqui=n.get(aid, 0),
                              estruturas="", licenca=a.get("licenca"), baixar_gb="", link=a.get("fonte"), credito=a.get("atribuicao")))
    return saida


PAGINA = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>THE FORGE · busca no acervo</title>
<style>:root{color-scheme:light dark}body{font:15px/1.45 system-ui,sans-serif;margin:0;padding:20px 24px;max-width:1200px}h1{font-size:22px;margin:0 0 4px}
form{display:flex;flex-wrap:wrap;gap:10px 14px;margin:16px 0}label{display:grid;gap:3px;font-size:13px}select,input{font:inherit;padding:6px 8px;min-width:150px}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:6px 8px;border-bottom:1px solid #8884;vertical-align:top}td.n{font-variant-numeric:tabular-nums}
.e{font-size:13px;opacity:.85}</style>
<h1>THE FORGE · busca no acervo</h1><div class="e">__QUANDO__ · __TOTAL__ TCs. Rascunho sujeito a revisão médica.</div>
<form id="f"><label>Estruturas, separadas por vírgula<input name="q" list="l" size="34" placeholder="reto, bexiga"></label><datalist id="l"></datalist>
<label>Estado<select name="estado"><option value="">qualquer</option><option value="revisada">revisada pelo médico</option><option value="publicada">publicada pela base</option></select></label>
<label>Região<select name="regiao"></select></label><label>Sexo<select name="sexo"><option value="">todos</option><option value="f">feminino</option><option value="m">masculino</option></select></label>
<label>Contraste<select name="contraste"><option value="">todos</option><option>com</option><option>sem</option><option>indeterminado</option></select></label>
<label>Base<select name="acervo"></select></label><label>Corte até (mm)<input name="corte" type="number" step="0.1" min="0"></label></form>
<div id="r" aria-live="polite"></div><script>const D=__DADOS__;
const sem=t=>String(t||'').normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase(),f=document.getElementById('f'),r=document.getElementById('r');
const op=(n,v)=>{f[n].innerHTML='<option value="">todas</option>';[...new Set(v)].sort().forEach(x=>f[n].add(new Option(x,x)))};
op('regiao',D.tcs.flatMap(t=>t.regioes.split(' ')).filter(Boolean));op('acervo',D.tcs.map(t=>t.acervo));
D.nomes.forEach(n=>l.append(new Option(n[1],n[0])));const EST=D.nomes.map(n=>sem(n[0]+' '+n[1]));
function ver(){const q=sem(f.q.value).split(',').map(x=>x.trim()).filter(Boolean),c=parseFloat(f.corte.value);
const quais=q.map(x=>new Set(EST.map((n,i)=>n.includes(x)?i:-1).filter(i=>i>=0)));
const a=D.tcs.filter(t=>(!f.regiao.value||t.regioes.split(' ').includes(f.regiao.value))&&(!f.sexo.value||t.sexo===f.sexo.value)&&(!f.contraste.value||t.contraste===f.contraste.value)
&&(!f.acervo.value||t.acervo===f.acervo.value)&&(!(c>0)||t.corte_mm<=c)&&quais.every(s=>t.e.some(e=>s.has(e[0])&&(!f.estado.value||D.estados[e[1]]===f.estado.value)))
&&(q.length||!f.estado.value||t.e.some(e=>D.estados[e[1]]===f.estado.value)));
r.replaceChildren();const p=document.createElement('p');p.textContent=a.length+(a.length===1?' TC encontrada':' TCs encontradas')+(a.length>300?'. As primeiras 300:':'');r.append(p);
const t=document.createElement('table');t.innerHTML='<tr><th>Pasta no Drive<th>Região<th>Sexo<th>Contraste<th>Corte<th>Estruturas<th>Projetos';
a.slice(0,300).forEach(x=>{const l=t.insertRow();[x.pasta,x.regioes,x.sexo,x.contraste,x.corte_mm+' mm',x.e.length+' ('+x.revisadas+' revisadas)',x.projetos].forEach(v=>{l.insertCell().textContent=v})});r.append(t)}
f.oninput=ver;f.onsubmit=e=>e.preventDefault();ver();</script></html>"""


def gravar_indice(dados, saida, nuvem=None):
    """O índice e a busca do que está neste computador e, com `nuvem`, também do que só está na pasta do Drive."""
    s, saida = _s(), Path(saida)

    def gravar(nome, texto, codificacao="utf-8"):

        novo = texto.encode(codificacao)
        if not (saida / nome).is_file() or (saida / nome).read_bytes() != novo:
            s.gravar_atomico(saida / nome, lambda p: p.write_bytes(novo))
    tcs, ests = linhas(dados)
    so_na_nuvem, estruturas_da_nuvem = linhas_da_nuvem(nuvem, {(t["acervo"], t["caso"]) for t in tcs})
    tcs, ests = tcs + so_na_nuvem, ests + estruturas_da_nuvem
    for nome, L in (("casos.csv", tcs), ("estruturas.csv", ests), ("fontes.csv", fontes(dados, so_na_nuvem))):
        t = io.StringIO()
        w = csv.DictWriter(t, list(L[0]) if L else ["vazio"], delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(L)
        gravar(nome, t.getvalue(), "utf-8-sig")
    nomes, por = {}, {}
    for e in ests:
        k = nomes.setdefault(e["estrutura"], (len(nomes), e["nome"]))[0]
        por.setdefault((e["acervo"], e["caso"]), []).append([k, ("publicada", *ESTADOS).index(e["estado"])])
    dados_da_pagina = dict(estados=["publicada", *ESTADOS], nomes=[[k, v[1]] for k, v in nomes.items()], tcs=[dict(
        {k: t[k] for k in ("acervo", "regioes", "sexo", "contraste", "corte_mm", "revisadas", "projetos", "pasta")}, e=por.get((t["acervo"], t["caso"]), [])) for t in tcs])
    texto = PAGINA.replace("__QUANDO__", html.escape(datetime.now().strftime("%d/%m/%Y"))).replace("__TOTAL__", str(len(tcs)))
    texto = texto.replace("__DADOS__", json.dumps(dados_da_pagina, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"))
    gravar("buscar.html", texto)
    return len(tcs), len(ests)




LEIA_ME = """THE FORGE

Acervo de TCs públicas com a anatomia já segmentada, para treinar qualquer tarefa.

INDICE/buscar.html      abre no navegador e acha as TCs por estrutura, estado, região, sexo, contraste, base e espessura de corte
INDICE/casos.csv        uma linha por TC
INDICE/estruturas.csv   uma linha por TC e estrutura: arquivo, valor no mapa, estado, volume, projeto e fonte
INDICE/fontes.csv       as bases públicas: licença, link, tamanho e crédito
INDICE/bases/           um arquivo por base baixada pelo Google Colab, com as TCs e estruturas dela
CASOS/<base>/<TC>/      tc.nii.gz, publicadas.nii.gz (o que veio da base), orgaos.nii.gz (mapa da Forja) e anatomia/ (uma máscara por estrutura)
PROJETOS/<projeto>/     o projeto inteiro, com desenhos, revisões e histórico
FERRAMENTAS/            o caderno do Google Colab que baixa as bases públicas direto para esta pasta

Só entram bases públicas, com a licença anotada em fontes.csv. Exame da clínica não entra.
Toda segmentação automática é rascunho sujeito a revisão médica.
"""


def acervos_publicos(dados):
    return {a["id"]: a for a in _s().ler_json(Path(dados) / "acervo/acervos.json", {}).get("acervos", []) if licenca_publica(a.get("licenca"))}


def mascaras_da_tc(dados, aid, cid):
    """[(origem, destino relativo)] do que está guardado para uma TC, sem a imagem."""
    s, pasta, onde = _s(), pasta_da_tc(dados, aid, cid), f"CASOS/{aid}/{cid}"
    lista = []
    for a in sorted(pasta.rglob("*")) if pasta.is_dir() else []:
        if a.is_file() and not a.name.startswith(s.EM_ESCRITA) and a.name != "orgaos_presentes.json":
            rel = a.relative_to(pasta).as_posix()
            lista.append((a, f"{onde}/{rel}" if rel.startswith("publicadas") else f"{onde}/anatomia/{rel}"))
    mapa = s.pasta_derivada(dados, aid, cid) / "orgaos.nii.gz"
    return lista + ([(mapa, f"{onde}/orgaos.nii.gz")] if mapa.is_file() else [])


class Nuvem:
    """Leva para a pasta do exame no Drive as estruturas guardadas na TC, um minuto depois da última gravação."""
    ESPERA_S = 60
    TENTATIVAS = 3

    def __init__(self, dados, destino):
        self.dados, self.destino, self.trava, self.fila, self.vivo = Path(dados), Path(destino), threading.Lock(), {}, False

    def pedir(self, aid, cid):
        # GUARDA: só sai deste computador a TC de base pública registrada.
        if aid not in acervos_publicos(self.dados):
            return
        with self.trava:
            self.fila[aid, cid] = time.monotonic(), 1
            if not self.vivo:
                self.vivo = True
                threading.Thread(target=self._rodar, daemon=True).start()

    def _rodar(self):
        while True:
            with self.trava:
                prontas = [k for k, (t, _) in self.fila.items() if time.monotonic() - t >= self.ESPERA_S]
                prontas = {k: self.fila.pop(k)[1] for k in prontas}
                if not prontas and not self.fila:
                    self.vivo = False
                    return
            for k, vez in prontas.items():
                try:
                    self.levar(*k)
                except (OSError, MemoryError) as erro:


                    if vez < self.TENTATIVAS:
                        with self.trava:
                            self.fila.setdefault(k, (time.monotonic(), vez + 1))
                    print(f"cópia para o Drive adiada: {str(erro) or 'faltou memória'}", flush=True)
            time.sleep(min(2, self.ESPERA_S / 4))

    def levar(self, aid, cid):
        if not self.destino.is_dir():
            raise OSError(f"{self.destino} não está acessível")
        n = 0
        for origem, rel in mascaras_da_tc(self.dados, aid, cid):
            d = self.destino / rel
            if not d.is_file() or d.stat().st_size != origem.stat().st_size or d.stat().st_mtime < origem.stat().st_mtime:
                _s().gravar_atomico(d, lambda p: shutil.copyfile(origem, p))
                n += 1
        return n


def lista_da_copia(dados):
    """[(origem, destino relativo)] na ordem do que faz mais falta: o trabalho do médico, as máscaras, as TCs dos projetos e as outras TCs."""
    s, dados = _s(), Path(dados)
    acervos = acervos_publicos(dados)
    projetos, mascaras, ativas, outras, em_uso = [], [], [], [], set()
    for p in (s.ler_json(dados / "forge_projetos.json", {}) or {}).get("projetos", []):
        info = s.ler_json(dados / p["pasta"] / "projeto.json", {}) or {}
        # GUARDA: projeto feito com TC que não está nas bases públicas registradas não sai deste computador.
        if p.get("arquivado") or not info.get("casos") or any(c.get("acervo") not in acervos for c in info["casos"]):
            continue
        em_uso |= {(c["acervo"], c.get("original", c["id"])) for c in info["casos"]}
        raiz = dados / p["pasta"]
        projetos += [(a, f"PROJETOS/{p['id']}/{a.relative_to(raiz).as_posix()}") for a in sorted(raiz.rglob("*")) if a.is_file() and not a.name.startswith(s.EM_ESCRITA) and a.suffix != ".lock"]
    for x in s.indice(dados)["imagens"]:
        aid, cid = x["acervo"], x["id"]
        if aid not in acervos:
            continue
        mascaras += mascaras_da_tc(dados, aid, cid)
        try:
            tc = s.caminho_imagem(dados, acervos[aid], cid)
        except (ValueError, PermissionError):
            continue
        if tc.is_file():
            (ativas if (aid, cid) in em_uso else outras).append((tc, f"CASOS/{aid}/{cid}/tc.nii.gz"))
    mascaras.append((dados / "derivados/orgaos.json", "INDICE/orgaos.json"))
    return projetos + mascaras + ativas + outras


def na_nuvem(arq):
    """True quando o Google Drive já enviou o arquivo, False quando ainda está na fila, None quando não dá para saber (pasta comum)."""
    try:
        with open(str(arq) + ":user.drive.id", encoding="utf-8") as f:
            return not f.read().strip().lower().startswith("local")
    except OSError:
        return None


def copiar(dados, destino, folga_gb=5.0, limite_gb=0.0, na_fila_mb=400, espera_s=60, avisar=print):
    """Copia o que mudou para a pasta do Drive. O programa do Drive guarda no C: o que ainda não enviou: a cópia espera por ele."""
    s, dados, destino = _s(), Path(dados), Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "LEIA-ME.txt").write_text(LEIA_ME, encoding="utf-8")
    registro = dados / "anatomia/copiados.json"
    feitos = s.ler_json(registro, {}) or {}
    gravar_indice(dados, dados / "anatomia/INDICE", destino)
    lista = [(a, f"INDICE/{a.name}") for a in sorted((dados / "anatomia/INDICE").iterdir())] + lista_da_copia(dados)
    fila, enviados, faltam, copiados, ultimo = [], 0, [], 0, time.monotonic()
    for origem, rel in lista:
        st, d = origem.stat(), destino / rel
        marca = [st.st_size, st.st_mtime_ns]
        if feitos.get(rel, {}).get("marca") != marca or not d.is_file():
            faltam.append((origem, rel, marca))
    total = sum(m[0] for _o, _r, m in faltam)
    avisar(f"{len(lista)} arquivos no acervo, {len(faltam)} a copiar, {total / 1e9:.2f} GB")
    for n, (origem, rel, marca) in enumerate(faltam, 1):
        if limite_gb and enviados / 1e9 >= limite_gb:
            avisar(f"parou no limite de {limite_gb:g} GB")
            break
        while True:

            fila = [(p, t) for p, t in fila if na_nuvem(p) is False]
            livre = shutil.disk_usage(str(dados)).free / 1e9
            if sum(t for _p, t in fila) < na_fila_mb * 1e6 and livre > folga_gb:
                break
            time.sleep(10)
        for vez in range(1, Nuvem.TENTATIVAS + 1):
            try:
                s.gravar_atomico(destino / rel, lambda p: shutil.copyfile(origem, p))
                if (destino / rel).stat().st_size != marca[0]:
                    raise OSError(f"{rel} não ficou do mesmo tamanho no destino.")
                feitos[rel] = dict(marca=marca, sha256=s.sha_do_arquivo(origem), em=datetime.now().isoformat(timespec="seconds"))
                break
            except (OSError, MemoryError) as erro:
                s.gravar_json(registro, feitos)
                if vez == Nuvem.TENTATIVAS:
                    raise
                avisar(f"{rel}: {str(erro) or 'faltou memória'}. Tento de novo em {espera_s:g} s.")
                time.sleep(espera_s)
        fila.append((destino / rel, marca[0]))
        enviados, copiados = enviados + marca[0], copiados + 1
        if n % 50 == 0 or n == len(faltam) or time.monotonic() - ultimo > 60:
            s.gravar_json(registro, feitos)
            ultimo = time.monotonic()
            avisar(f"{datetime.now():%H:%M} {n} de {len(faltam)}, {enviados / 1e9:.2f} de {total / 1e9:.2f} GB")
    s.gravar_json(registro, feitos)
    return copiados, enviados


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Anatomia guardada de cada TC.")
    p.add_argument("--dados", required=True)
    sub = p.add_subparsers(dest="fazer", required=True)
    sub.add_parser("juntar")
    sub.add_parser("publicadas").add_argument("--processos", type=int, default=2)
    i = sub.add_parser("indice")
    i.add_argument("--saida")
    i.add_argument("--nuvem", help="pasta THE FORGE do Drive; sem ela vale a da configuração da Forja")
    c = sub.add_parser("copiar")
    c.add_argument("--destino", required=True)
    c.add_argument("--folga-gb", type=float, default=5.0)
    c.add_argument("--limite-gb", type=float, default=0.0)
    a = p.parse_args()
    if a.fazer in ("juntar", "publicadas"):
        n, falhas = juntar(a.dados) if a.fazer == "juntar" else publicadas(a.dados, a.processos)
        print(f"{n} {'estruturas guardadas' if a.fazer == 'juntar' else 'TCs'}, {len(falhas)} falhas")
        print("\n".join(falhas[:40]))
        return 1 if falhas else 0
    if a.fazer == "indice":
        nuvem = nuvem_configurada() if a.nuvem is None else a.nuvem
        print("%d TCs, %d estruturas" % gravar_indice(a.dados, a.saida or Path(a.dados) / "anatomia/INDICE", nuvem))
        return 0
    n, bytes_ = copiar(a.dados, a.destino, a.folga_gb, a.limite_gb, avisar=lambda t: print(t, flush=True))
    print(f"copiados {n} arquivos, {bytes_ / 1e9:.2f} GB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
