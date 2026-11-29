"""Campos do STUDY C&P. O FULL e as tasks avulsas conservam todos os rótulos."""
import math
import json
from pathlib import Path
from functools import lru_cache

import numpy as np

import radai_v9_caixas as campos
from radai_modes import MODO_AUTO, normalizar_modo


# Só estes pares de tarefa e grupo têm inferências de referência com o
# localizador desligado. As demais caixas conservam o localizador nativo.
CAMPOS_SEM_LOCALIZADOR = frozenset({
    ("head_glands_cavities", "olhos_cristalinos"), ("head_glands_cavities", "orbitas"),
    ("head_glands_cavities", "hipofaringe"), ("headneck_bones_vessels", "laringe"),
})


def perfil(escolha, regioes, task):
    if escolha.get("modalidade", "CT") != "CT":
        return ()
    avulsa = task in escolha.get("tasks_marcadas", ())
    full = escolha.get("anatomia_geral_full")
    if (task == "headneck_muscles" and escolha.get("modo") == "perso"
            and "cabeca_pescoco" in escolha.get("protocolos", ())):
        from radai_hnlnl import ESCALENOS, MUSCULOS_STUDY_AVANCADO
        if escolha.get("oar_fora") and not (full or avulsa or (escolha.get("comparacao") or {}).get("ts")):
            from radai_output import permitidos_do_oar
            permitidos, _ = permitidos_do_oar(escolha["oar_fora"], adicionais=MUSCULOS_STUDY_AVANCADO)
            pedidos = MUSCULOS_STUDY_AVANCADO.intersection(permitidos)
            if not pedidos:
                return (("musculos_dispensados", ()),)
            if pedidos.isdisjoint(ESCALENOS):
                return (("musculos_p1", (1, 2, 8, 9)),)
        return (("musculos_completos", ()),)
    if full or avulsa:
        return ()
    auto = normalizar_modo(escolha.get("modo")) == MODO_AUTO
    protocolos = set((regioes if auto else escolha.get("protocolos")) or ())
    cp = bool(protocolos & {"cabeca_pescoco", "cabeca_pescoco_simples"})
    if task == "headneck_bones_vessels" and cp:
        return (("laringe", (1, 2, 3, 4)),)
    if task != "head_glands_cavities" or not (cp or "cranio" in protocolos):
        return ()
    cranio = "cranio" in protocolos and not (auto and cp)
    fora = set(escolha.get("oar_fora") or ())
    grupos = []
    from totalsegmentator.map_to_binary import class_map
    tabela = class_map[task]
    def grupo(nome, ids):
        pedidos = tuple(i for i in ids if tabela[i] not in fora)
        if pedidos:
            grupos.append((nome, pedidos))
    if cp:
        grupo("olhos_cristalinos", (1, 2, 3, 4))
        if "larynx" not in fora:
            grupos.append(("hipofaringe", (13,)))
    else:
        grupo("orbitas", (1, 2, 3, 4, 5, 6))
    if cranio:
        grupo("condutos_nativos", (16, 17))
    return tuple(grupos)


@lru_cache(maxsize=8)
def _janela(arquivo, atualizacao):
    with Path(arquivo).open(encoding="utf8") as entrada:
        plano = json.load(entrada)
    cfg = plano["configurations"]["3d_fullres"]
    return cfg["patch_size"], cfg["spacing"], plano["transpose_forward"]


def custo_janelas(task, ref, caixa):
    import radai_tasks
    ids = radai_tasks.POR_NOME.get(task,{}).get("datasets",[])
    if not ids:
        return None
    pasta = Path(radai_tasks.pasta_pesos())
    if not pasta.is_dir():
        return None
    for arq in pasta.glob("Dataset%03d_*/*__3d_fullres/plans.json" % ids[0]):
        try:
            patch, spacing, order = _janela(str(arq),arq.stat().st_mtime_ns)
            mm = [(b-a)*sp for (a,b),sp in zip(caixa,reversed(ref.GetSpacing()))]
            voxels = [int(round(mm[j]/sp)) for j,sp in zip(order,spacing)]
            return math.prod(1+max(0,math.ceil((n-p)/(p*.5))) for n,p in zip(voxels,patch))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def campos_para(ref, base, grupos, task, habitual=None):
    # As duas redes musculares conservam o localizador nativo até a primeira costela.
    if not base or not grupos or task == "headneck_muscles":
        return []
    shape = tuple(reversed(ref.GetSize()))
    saidas = []
    for grupo, ids in grupos:
        if grupo == "condutos_nativos":
            # Não há validação dos condutos na caixa das órbitas. Conservam
            # o campo habitual e o localizador da rede nesta mesma TC.
            c = dict(habitual or {"zyx": tuple((0,n) for n in shape), "fracao": 1.0,
                                  "ancora": "campo completo", "eixos": "zyx"})
            c.update(task=task, sem_localizador=False, rotulos_vigiados=tuple(ids))
            saidas.append(c)
            continue
        if (task, grupo) not in CAMPOS_SEM_LOCALIZADOR:
            return []
        cx = campos.caixa_de_grupo(ref,base,grupo)
        if cx is None:
            return []
        frac = math.prod(hi-lo for lo,hi in cx)/math.prod(shape)
        saidas.append({"zyx":cx,"ancora":grupo,"eixos":"zyx","margem_mm":campos.margem_do_grupo(grupo),
                       "fracao":round(frac,5),"vigiar_faces":True,"sem_localizador":True,
                       "rotulos_vigiados":tuple(ids),"rotulos_obrigatorios":tuple(ids),"task":task})
    # A equivalência da D62 foi medida na caixa de olhos com exatamente 15 mm.
    # Unir essa caixa à hipofaringe mudaria o campo apresentado à rede.
    if len(saidas)>1 and all(c["sem_localizador"] and c["ancora"] != "olhos_cristalinos" for c in saidas):
        u=campos.unir([c["zyx"] for c in saidas])
        individuais = [custo_janelas(task,ref,c["zyx"]) for c in saidas]
        juntas = custo_janelas(task,ref,u)
        volume = lambda b: math.prod(hi-lo for lo,hi in b)
        if all(individuais) and juntas:
            for c,n in zip(saidas,individuais):
                c["janelas"] = n
            unir = juntas <= sum(individuais)
        else:
            unir = volume(u) <= sum(volume(c["zyx"]) for c in saidas)
        if unir:
            alvos = tuple(sorted({i for c in saidas for i in c["rotulos_vigiados"]}))
            c = dict(saidas[0],zyx=u,ancora="+".join(c["ancora"] for c in saidas),
                     rotulos_vigiados=alvos, rotulos_obrigatorios=alvos,
                     fracao=round(volume(u)/math.prod(shape),5))
            if juntas:
                c["janelas"] = juntas
            saidas = [c]
    return saidas


def rodar_grupos(rodar,ref,task,device,jid,kw,caixas):
    import engine
    import radai_recortes_ct
    cruas = kw["cruas"]
    shape=tuple(reversed(ref.GetSize()))
    combinado=np.zeros(shape,dtype=np.uint8)
    tabela=engine.TS_CLASS_MAP[engine._nome_biblioteca(task)]
    for c in caixas:
        locais={}
        rodar(ref,task,device,jid,**dict(kw,caixa=c,cruas=locais,suavizar=False))
        if task not in locais or not hasattr(locais[task],"_arr"):
            raise radai_recortes_ct.CampoCompletoNecessario("A rede não devolveu rótulos no recorte.")
        orig=locais[task]._arr
        sub=tuple(slice(a,b) for a,b in c["zyx"])
        rec=orig[sub]
        use=np.isin(rec,c["rotulos_vigiados"])
        combinado[sub][use]=rec[use]
        # O cache da task por campo só pode conter as classes deste campo.
        with engine._CACHE_ENTREGA_LOCK:
            ctx=engine._CACHE_ENTREGA.get(jid,{}).get("pendentes",{}).pop(task,None)
        if ctx:
            keep=np.zeros(256,dtype=np.uint8)
            for i in c["rotulos_vigiados"]:
                keep[i]=i
            engine._gravar_no_cache(ctx[0],keep[orig],task,jid,ctx[1],ctx[2])
    return engine._mascaras_do_arr(combinado,task,jid,cruas,kw.get("suavizar",True))
