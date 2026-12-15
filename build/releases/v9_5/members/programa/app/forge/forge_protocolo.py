"""Protocolo da Forge. A lista e as dependências vêm dos Protocolos próprios da estação."""
import hashlib
import json
import os
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

import forge_modelos

APP = Path(__file__).resolve().parent
ADIAR = "Decidir depois"
LICENCAS = (ADIAR, "Apache-2.0", "MIT", "CC BY 4.0", "CC BY-SA 4.0",
            "CC BY-NC 4.0", "CC BY-NC-SA 4.0", "Pesquisa não comercial")


def validar_licenca(valor, exportar=False):
    if valor not in LICENCAS or (exportar and valor == ADIAR):
        raise ValueError("Escolha e salve uma licença válida para o modelo antes da exportação.")
    return valor


def codigo_suite(ls):
    for raiz in (APP.parent, APP.parents[1] / "app", ls):
        if raiz and (raiz / "radai_config.py").is_file() and (raiz / "engine.py").is_file():

            from forge_integridade import pasta_local
            try:
                temporaria = pasta_local(os.environ.get("RADAI_TMP") or tempfile.gettempdir())
            except PermissionError:
                temporaria = pasta_local(os.environ.get("RADAI_TEMP_DO_USUARIO") or Path.home() / "AppData/Local/Temp")
            os.environ["RADAI_TMP"] = str(temporaria)
            if str(raiz) not in sys.path:
                sys.path.insert(0, str(raiz))
            if ls and (ls / "ts_weights").is_dir():
                os.environ.setdefault("TOTALSEG_WEIGHTS_PATH", str(ls / "ts_weights"))
            if ls and (ls / "modelos").is_dir():
                os.environ.setdefault("RADAI_MODELOS_DIR", str(ls / "modelos"))
            return raiz
    return None


@lru_cache(maxsize=2)
def tabela(ls):
    raiz = codigo_suite(ls)
    if not raiz:
        return {}
    import engine
    import radai_config as cfg
    import radai_names
    import radai_fontes_v9 as fontes
    import radai_sets
    import radai_tasks as rt
    import radai_v9_motores as motores

    lic = json.loads((raiz / "data/licencas_suite.json").read_text(encoding="utf-8-sig"))
    nomes = {i["id"]: i.get("titulo") or i["id"] for i in lic["itens"]}
    pesos = {i["id"]: i.get("licenca_pesos") or "" for i in lic["itens"]}
    estado = {t["task"]: t for t in rt.estado()}
    grupos = {}
    for mod in cfg.MODALIDADES:
        linhas, erro = cfg.linhas_da_tabela(mod)
        if erro:
            raise ValueError(erro)
        disp, base = radai_sets._disponiveis(mod)
        for linha in linhas:
            task, chave = linha["task"], linha["chave_anatomica"]
            dados = disp.get(chave, {}) if not linha["achado"] else {}
            deps = set(dados.get("tasks", ())) | set(dados.get("motores", ())) | {task}
            if deps.intersection(motores.MODELOS) or deps.intersection({"cranio_ct", "hnlnl"}):
                deps.add(base)
            tasks = sorted(deps, key=lambda t: (t != base, t in motores.MODELOS, t))
            classes, licencas, restricoes = set(), {}, []
            instalada = True
            brutas, modelos = {}, {}
            for t in tasks:
                if t in motores.MODELOS:
                    mid = motores.MODELOS[t][0]
                    instalada &= bool(ls and motores.disponivel(t, ls / "modelos")[0])
                    if chave in motores.estruturas(t):
                        brutas[t] = chave
                elif t == "cranio_ct":
                    import radai_cranio_engine as cranio
                    mid = "cranio_buti"
                    instalada &= cranio.disponivel()[0]
                elif t == "hnlnl":
                    import radai_hnlnl
                    mid = "hnlnl"
                    instalada &= radai_hnlnl.disponivel()[0]
                elif t in estado:
                    mid = "ts-" + t.replace("_", "-")
                    item = estado[t]
                    instalada &= item["baixado"] and item.get("disponivel", True)
                    if not item["permitida"]:
                        restricoes.append(item.get("porque_nao") or "Tarefa não autorizada")
                    mapa = engine.TS_CLASS_MAP.get(rt.nome_na_biblioteca(t), {})
                    for rotulo in mapa.values():
                        if radai_names.canonico(rotulo) == chave:
                            brutas[t] = rotulo
                        if linha["achado"] and rotulo in (chave, "liver_lesions" if t == "liver_lesions_mr" else chave):
                            brutas[t] = rotulo
                else:
                    mid = t
                    restricoes.append("Requer o fluxo completo do Rodar Agora (" + t + ")")
                modelos[t] = nomes.get(mid) or ("TotalSegmentator" if t in estado else mid)
                licencas[t] = pesos.get(mid, "")
                classes.add(forge_modelos.classificar_licenca(licencas[t])["classe"])
            classe = ("verificar" if classes - {"aberta", "compartilha_igual"} else
                      "compartilha_igual" if "compartilha_igual" in classes else "aberta")
            if classe == "verificar" and not restricoes:
                restricoes.append("Licença dos pesos a verificar")

            tid = "suite_" + mod + "_" + task + "_" + hashlib.sha256("|".join(tasks).encode()).hexdigest()[:10]
            grupo = grupos.setdefault(tid, dict(tarefa=tid, nome=task, modalidade="TC" if mod == "CT" else "RM",
                motor="suite", instalada=instalada, licenca=" + ".join(dict.fromkeys(licencas.values())), classe=classe,
                licencas=licencas, estruturas=[], tasks=tasks, modelos=list(dict.fromkeys(modelos.values()))))
            nome = cfg.nome_anatomico(chave) or linha["nome_padrao"]
            direto = brutas.get(task)
            eid = ("achado_" if linha["achado"] else "") + chave
            fonte = fontes.TS if task in estado else task
            def posicao(ordem):
                alternativas = ordem.get(chave, ())
                return alternativas.index(fonte) if fonte in alternativas else 100
            grupo["estruturas"].append(dict(id=eid, nome=nome, chave=chave, padrao=linha["nome_padrao"],
                prioridade=posicao(fontes.ORDEM_CP), prioridade_cranio=posicao(fontes.ORDEM_CRANIO),
                tasks=tasks, somente_pos=not direto, bruta=direto, bloqueio=" · ".join(restricoes)))
    return grupos


def catalogo(ls):
    lista = list(tabela(ls).values())
    for m in forge_modelos.catalogo(ls):
        if m.get("bancada") or not m.get("instalado") or not m["serve_aberto"]:
            continue
        rot = sorted(m["rotulos"].items(), key=lambda kv: int(kv[0]))
        def estrutura(n):
            e = dict(id=n, nome=n)
            if codigo_suite(ls):
                import radai_names
                import radai_fontes_v9 as fontes
                e["chave"] = radai_names.canonico(n) or n
                for k, ordem in (("prioridade", fontes.ORDEM_CP), ("prioridade_cranio", fontes.ORDEM_CRANIO)):
                    op = ordem.get(e["chave"], ())
                    e[k] = op.index(m["id"]) if m["id"] in op else 100
            return e
        lista.append(dict(tarefa=m["id"], nome=m["nome"], motor="nnunet", instalada=True, modalidade="TC",
                          licenca=m["licenca_pesos"], classe=m["classe"], regiao=m.get("regiao", ""),
                          modelos=[m["nome"]], estruturas=[estrutura(n) for _v, n in rot]))
    return dict(via="forge", pos_processamento_disponivel=bool(codigo_suite(ls)), nv_disponivel=False, tarefas=lista)


def validar_fonte(ls, ref):
    tid = ref["tarefa"]
    if tid.startswith("suite_"):
        g = tabela(ls).get(tid)
        if not g:
            raise ValueError("Esta tarefa não está no catálogo de protocolos.")
        if ref.get("estrutura"):
            e = next((e for e in g["estruturas"] if e["id"] == ref["estrutura"]), None)
            if not e or e.get("bloqueio"):
                raise ValueError("Estrutura indisponível para esta tarefa.")
            if e["somente_pos"] and not ref.get("pos_processamento"):
                raise ValueError("Esta estrutura exige pós-processamento.")
            ref.update(nome_original=e["nome"], tasks=g["tasks"], modelo=" + ".join(g["modelos"]), motor="suite")
        return dict(classe=g["classe"], licenca_pesos=g["licenca"], instalado=g["instalada"])
    m = next((m for m in forge_modelos.catalogo(ls) if m["id"] == tid), None)
    if m and ref.get("estrutura") and "rotulos" in m:
        if ref["estrutura"] not in m["rotulos"].values():
            raise ValueError("A estrutura não pertence ao modelo selecionado.")
        ref.update(nome_original=ref["estrutura"], modelo=m["nome"], motor="nnunet")
    return m


def verificar_modalidade(dados, caso, modalidade):
    from forge_servidor import item_do_indice
    item = item_do_indice(dados, caso["acervo"], caso.get("original", caso["id"])) or {}
    if item.get("modalidade") != modalidade:
        raise ValueError(f"A tarefa exige {modalidade}. Confira a modalidade na DataBase Local.")


def arquivos_pesos(tasks):
    import radai_tasks as rt
    import radai_v9_motores as motores
    for t in tasks:
        if t in motores.MODELOS:
            yield motores.pasta(t) / ("fold_" + motores.MODELOS[t][2]) / "checkpoint_final.pth"
        elif t == "cranio_ct":
            from radai_cranio_engine import pasta_do_peso
            yield Path(pasta_do_peso()) / "fold_all/checkpoint_final.pth"
        elif t == "hnlnl":
            from radai_models import pasta_do_modelo
            arquivos = sorted(Path(pasta_do_modelo("hnlnl")).rglob("model_final_checkpoint.model"))
            if not arquivos:
                raise ValueError("Pesos HNLNL ausentes.")
            yield from arquivos
        else:
            for num in rt.datasets_necessarios(t):
                arquivos = sorted(Path(rt.pasta_pesos()).glob(f"Dataset{num:03d}_*/**/checkpoint_final.pth"))
                if not arquivos:
                    raise ValueError(f"Instale o Dataset{num:03d} antes de segmentar.")
                yield from arquivos


@lru_cache(maxsize=256)
def hash_peso(arquivo, mtime, tamanho):
    from forge_servidor import sha
    return sha(arquivo)


def assinatura(tasks):
    h = hashlib.sha256()
    arquivos = sorted(set(arquivos_pesos(tasks)))
    if not arquivos:
        raise ValueError("Nenhum peso conferido.")
    for p in arquivos:
        stat = p.stat()
        h.update(hash_peso(p, stat.st_mtime_ns, stat.st_size).encode())
    return h.hexdigest()


def acabamento(mascaras, chaves, ref, modalidade):
    """Acabamento volumétrico da Suite na grade z,y,x. Não há conversão para contornos de TPS."""
    import engine
    import numpy as np
    import radai_geom
    import SimpleITK as sitk

    grade = radai_geom.Grade.de_sitk(ref)
    hu = sitk.GetArrayViewFromImage(ref) if modalidade == "TC" else None
    resultado, _ = engine.preparar_full(mascaras, grade=grade, volume_hu=hu,
                                        modalidade="CT" if modalidade == "TC" else "MR", para=set(chaves))
    for nome in chaves:
        if nome not in resultado:
            continue
        m = np.asarray(resultado[nome], dtype=bool)
        yield nome, radai_geom.suavizar(m, engine.suavizacao_de(nome), grade)


def executar_tarefas(ref, grupo, pedidos):
    import engine
    import radai_output
    import radai_v9_motores as motores
    import radai_geom
    import uuid
    cruas, extras = {}, {}
    jid = "forge_" + uuid.uuid4().hex
    for task in grupo["tasks"]:
        if task in motores.MODELOS:
            cruas[task] = motores.contornar(task, ref, cruas, dispositivo="cpu")
        elif task == "cranio_ct":
            import radai_cranio_engine
            extras.update(radai_cranio_engine.segmentar_serie(ref, radai_output.cruas_da_base(cruas),
                                                             radai_geom.Grade.de_sitk(ref)))
        elif task == "hnlnl":
            extras.update(radai_output.niveis_cervicais_da_serie(ref, cruas))
        else:
            engine.run_ts_task(ref, task, "cpu", jid, cruas=cruas, suavizar=False)
    alvos = {e["chave"] for e in pedidos}
    vocab = radai_output.vocabulario_do_full(cruas, engine.TS_MAP, tasks_marcadas=grupo["tasks"],
                                             destinos_proprios=alvos, extras=extras)
    reunidas = {k: vocab[k] for k in vocab}
    reunidas.update(extras)
    return cruas, reunidas


def segmentar(lote, caso, etapa):
    import nibabel as nib
    import numpy as np
    import SimpleITK as sitk
    from forge_servidor import sha
    from datetime import datetime

    tid = etapa["modelo"]
    grupo = tabela(lote.ls)[tid]
    if not grupo["instalada"] or grupo["classe"] not in ("aberta", "compartilha_igual"):
        raise ValueError("Tarefa indisponível para o treino.")
    verificar_modalidade(lote.dados, caso, grupo["modalidade"])
    lotes = {e["id"]: e for e in grupo["estruturas"]}
    pos = etapa.get("pos_por_estrutura", {})
    pedidos = [lotes[n] for n in etapa.get("rotulos") or lotes]
    for e in pedidos:
        lote.forge.conferir_licenca_derivado(dict(tarefa=tid, estrutura=e["id"], pos_processamento=pos.get(e["id"], False)),
                                            lote.proj, e["nome"])
    ac, _, caminho = lote.caminhos(caso)
    antes = sha(caminho)
    ct = nib.load(str(caminho))
    ref = sitk.ReadImage(str(caminho))
    if len(ct.shape) != 3 or tuple(ref.GetSize()) != ct.shape:
        raise ValueError("Grade incompatível com a imagem.")
    marcas = assinatura(grupo["tasks"])
    cruas, mapa = executar_tarefas(ref, grupo, pedidos)
    alvos = [e["chave"] for e in pedidos if pos.get(e["id"])]
    tratadas = dict(acabamento(mapa, alvos, ref, grupo["modalidade"])) if alvos else {}
    if antes != sha(caminho) or marcas != assinatura(grupo["tasks"]):
        raise ValueError("Os pesos ou a imagem mudaram durante o lote.")
    rotulos = {str(i): e["id"] for i, e in enumerate(pedidos, 1)}
    ficha = dict(caso=caso["id"], projeto=lote.proj["id"], motor=grupo["nome"], modelo=tid, tasks=grupo["tasks"],
                 licenca_modelo=grupo["licenca"], licencas=grupo["licencas"], sha256_pesos=marcas,
                 acervo=caso["acervo"], licenca_tc=ac.get("licenca"), sha256_tc=antes,
                 rotulos=rotulos, gerado_em=datetime.now().isoformat(timespec="seconds"), gerado_por="THE FORGE · Local Suite")

    def mascaras():
        for valor, e in enumerate(pedidos, 1):
            if pos.get(e["id"]):
                m = tratadas.get(e["chave"])
            else:
                origem = cruas.get(grupo["nome"], {})
                m = origem[e["bruta"]] if e["bruta"] in origem else None
            arr = np.asarray(m, dtype=bool).T if m is not None else np.zeros(ct.shape, dtype=bool)
            if arr.shape != ct.shape:
                raise ValueError("A máscara não coincide com a grade da imagem.")
            yield valor, e["id"], arr
    return mascaras(), ct, ficha
