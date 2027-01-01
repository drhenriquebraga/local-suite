# -*- coding: utf-8 -*-
"""Tarefas de neuroanatomia e de achados do encéfalo do NEURO RT dentro do Rodar agora.

Quem escolhe as sequências, roda as redes e desenha o contorno é o serviço de estudos do NEURO RT instalado.
Aqui ficam só a lista de tarefas da tela e a chamada desse serviço num processo à parte.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

SIMPLES, AVANCADO, ATLAS = "snc_rm_simples", "snc_rm_avancado", "anatomy_cerebra_ants"
SYNTHSEG = "anatomy_synthseg"
PREFIXO = "neuro:"
INDISPONIVEL = "Requer o patch NEURO RT com os recursos dele."
ONDE_INSTALAR = " Configurações → 8 · Plugins e Patchs."
SEM_CACHE = "A neuroanatomia e os achados do NEURO RT não ficam guardados. Refaça a série inteira."
SEM_TERMO = "O NEURO RT ainda pede o aceite do primeiro uso. Abra o NEURO RT uma vez e rode de novo."
CANCELADO = "Neuroanatomia interrompida pelo operador."
TETO_S = 4 * 3600
SEQUENCIAS = {"T1": "T1", "T1c": "T1 com contraste", "T2": "T2", "FLAIR": "FLAIR"}

_SIMPLES = "Brainstem Hippocampus_L Hippocampus_R Cerebellum Ventricles Thalamus_L Thalamus_R Amygdala_L Amygdala_R GlobusPallidus"
_LADOS_AVANCADO = ("cerebral_white_matter=CerebrWM cerebral_cortex=CerebrCtx lateral_ventricle=LatVent inferior_lateral_ventricle=InfLatVent "
                   "cerebellum_white_matter=CerebelWM cerebellum_cortex=CerebelCtx thalamus=Thalamus caudate=Caudate putamen=Putamen "
                   "pallidum=Pallidum hippocampus=Hippocamp amygdala=Amygdala accumbens_area=Accumbens ventral_DC=VentDC")
_MEIO_AVANCADO = "3rd_ventricle=Vent3 4th_ventricle=Vent4 brain-stem=Brainstem CSF=CSF"
_LADOS_ATLAS = (
    "accumbens_area=Accumbens amygdala=Amygdala basal_forebrain=BasalFore brainstem=Brainstem caudal_anterior_cingulate=CaudAntCng "
    "caudal_middle_frontal=CaudMidFr caudate=Caudate cerebellum_gray_matter=CerebelGM cerebellum_white_matter=CerebelWM cuneus=Cuneus "
    "entorhinal=Entorhinal fourth_ventricle=Vent4 fusiform=Fusiform hippocampus=Hippocamp inferior_lateral_ventricle=InfLatVent "
    "inferior_parietal=InfPariet inferior_temporal=InfTemp insula=Insula isthmus_cingulate=IsthmCng lateral_occipital=LatOccip "
    "lateral_orbitofrontal=LatOrbFr lateral_ventricle=LatVent lingual=Lingual medial_orbitofrontal=MedOrbFr middle_temporal=MidTemp "
    "optic_chiasm=Chiasm pallidum=Pallidum paracentral=Paracent parahippocampal=Parahipp pars_opercularis=ParsOper "
    "pars_orbitalis=ParsOrbit pars_triangularis=ParsTriang pericalcarine=PeriCalc postcentral=Postcentr posterior_cingulate=PostCng "
    "precentral=Precentr precuneus=Precuneus putamen=Putamen rostral_anterior_cingulate=RostAntCng rostral_middle_frontal=RostMidFr "
    "superior_frontal=SupFront superior_parietal=SupPariet superior_temporal=SupTemp supramarginal=Supramarg thalamus=Thalamus "
    "third_ventricle=Vent3 transverse_temporal=TransvTemp ventral_diencephalon=VentDC vermal_lobules_i_v=Verm1to5 "
    "vermal_lobules_vi_vii=Verm6to7 vermal_lobules_viii_x=Verm8to10")


def _pares(texto):
    return [tuple(p.split("=")) for p in texto.split()]


def _dois_lados(texto, frente=""):
    return [("%s_%s" % (lado, ident), frente + nome + sufixo) for ident, nome in _pares(texto)
            for lado, sufixo in (("left", "_L"), ("right", "_R"))]


# GUARDA: a classe é o nome que o catálogo do NEURO RT dá; o segundo é o nome da ROI sem o _ai. Um teste compara as duas listas.
CLASSES = {
    SIMPLES: [("oar_" + n, "GlobPallidus" if n == "GlobusPallidus" else n) for n in _SIMPLES.split()],
    AVANCADO: _dois_lados(_LADOS_AVANCADO) + _pares(_MEIO_AVANCADO),
    ATLAS: _dois_lados(_LADOS_ATLAS, "C"),
    "MRI_Metastasis": [("tumor", "Metastasis"), ("vessels", "BrainVessels")],
    "MRI_Meningioma": [("tumor", "Meningioma")],
    "MRI_GBM": [("tumor", "GBM_Pre")],
    "MRI_LGGlioma": [("tumor", "LGGlioma")],
    "glioma_attention_unet3d": [("whole_tumor", "GliomaWhole"), ("tumor_core", "GliomaCore"), ("enhancing_tumor", "GliomaEnh")],
    "MRI_GBM_Postop_FV_1p": [("tumor", "GBM_Post1seq")],
    "MRI_GBM_Postop_FV_3p": [("tumor", "GBM_Post3seq")],
}
ANATOMIAS = (SIMPLES, AVANCADO, ATLAS)
_MOTOR = {SYNTHSEG: "synthseg", ATLAS: "cerebra_ants", "glioma_attention_unet3d": "attention_unet",
          "MRI_GBM_Postop_FV_1p": "raidionics_postop", "MRI_GBM_Postop_FV_3p": "raidionics_postop"}
RASCUNHO = " Rascunho sujeito a revisão médica."
AUSENCIA = " A ausência de contorno não exclui lesão."


def _tarefa(rotulo, opcao, papeis, ajuda, classes=None, achado=False):
    return dict(rotulo=rotulo, opcao=opcao, papeis=papeis, ajuda=ajuda, achado=achado,
                classes=[c for c in CLASSES[opcao] if classes is None or c[0] in classes])


TAREFAS = {
    "neuro_oars": _tarefa("Órgãos de risco do encéfalo", SIMPLES, ("T1",),
        "Tronco encefálico, hipocampos, cerebelo, ventrículos, tálamos, amígdalas e globos pálidos, a partir de uma T1 com ou sem contraste."),
    "neuro_hipocampos": _tarefa("Hipocampos", SIMPLES, ("T1",),
        "Os dois hipocampos, a partir de uma T1 com ou sem contraste.", {"oar_Hippocampus_L", "oar_Hippocampus_R"}),
    "neuro_quiasma": _tarefa("Quiasma óptico", ATLAS, ("T1",),
        "O quiasma óptico pelo atlas anatômico, um contorno de cada lado. Confira o contorno na imagem. A hipófise não sai em RM.",
        {"left_optic_chiasm", "right_optic_chiasm"}),
    "neuro_anatomia": _tarefa("Córtex, substância branca, núcleos e ventrículos", AVANCADO, ("T1",),
        "32 estruturas do encéfalo, uma por lado, a partir de uma T1 com ou sem contraste."),
    "neuro_atlas": _tarefa("Regiões do encéfalo pelo atlas", ATLAS, ("T1",),
        "102 regiões do encéfalo pelo atlas anatômico: giros, lobos, núcleos, cerebelo e quiasma óptico."),
    "neuro_metastases": _tarefa("Metástases cerebrais", "MRI_Metastasis", ("T1c",),
        "Procura metástases em T1 com contraste, antes da cirurgia. Cada lesão entra na mesma estrutura.", {"tumor"}, True),
    "neuro_vasos": _tarefa("Vasos em volta das metástases", "MRI_Metastasis", ("T1c",),
        "Vasos do encéfalo em volta de cada metástase, calculados da T1 com contraste. Só saem quando há metástase contornada.",
        {"vessels"}, True),
    "neuro_meningioma": _tarefa("Meningiomas", "MRI_Meningioma", ("T1c",),
        "Procura meningioma em T1 com contraste, antes da cirurgia.", None, True),
    "neuro_gbm": _tarefa("Glioblastoma antes da cirurgia", "MRI_GBM", ("T1c",),
        "Contorna o glioblastoma em T1 com contraste, antes da cirurgia.", None, True),
    "neuro_glioma_baixo_grau": _tarefa("Glioma de baixo grau antes da cirurgia", "MRI_LGGlioma", ("FLAIR",),
        "Contorna o glioma de baixo grau em FLAIR, antes da cirurgia.", None, True),
    "neuro_glioma_4seq": _tarefa("Glioma com quatro sequências", "glioma_attention_unet3d", ("T1c", "T1", "T2", "FLAIR"),
        "Separa o glioma inteiro, o núcleo do tumor e a parte que capta contraste. Usa quatro sequências do mesmo estudo.", None, True),
    "neuro_gbm_pos": _tarefa("Glioblastoma depois da cirurgia", "MRI_GBM_Postop_FV_1p", ("T1c",),
        "Contorna o tumor que restou depois da cirurgia, em T1 com contraste.", None, True),
    "neuro_gbm_pos3": _tarefa("Glioblastoma depois da cirurgia, três sequências", "MRI_GBM_Postop_FV_3p", ("T1c", "T1", "FLAIR"),
        "Contorna o tumor que restou depois da cirurgia. Usa três sequências do mesmo estudo.", None, True),
}
CHAVES = frozenset(TAREFAS)
ACHADOS = frozenset(t for t, d in TAREFAS.items() if d["achado"])
AMARELAS = frozenset(("Metastasis_ai",))


def modelo_da(tarefa):
    opcao = TAREFAS[tarefa]["opcao"]
    return SYNTHSEG if opcao in (SIMPLES, AVANCADO) else opcao


def e_neuro(chave):
    return str(chave).startswith(PREFIXO)


def nome_da_roi(chave):
    return str(chave)[len(PREFIXO):] + "_ai"


def _quem_entrega():
    """{chave: (identificador da classe, tarefas que a entregam)}, na ordem da tela."""
    fora = {}
    for t, d in TAREFAS.items():
        for ident, nome in d["classes"]:
            fora.setdefault(PREFIXO + nome, (ident, []))[1].append(t)
    return fora


ESTRUTURAS = _quem_entrega()
# GUARDA: a estrutura que duas tarefas entregam sai da rede mais curta, que vem primeiro em TAREFAS.


def tarefas_das_estruturas(chaves):
    """As tarefas que entregam estas estruturas, sem repetir rede quando uma já basta."""
    pedidas = [k for k in ESTRUTURAS if k in set(chaves or ())]
    escolhidas = {ESTRUTURAS[k][1][0] for k in pedidas if len(ESTRUTURAS[k][1]) == 1}
    for k in pedidas:
        if not escolhidas.intersection(ESTRUTURAS[k][1]):
            escolhidas.add(ESTRUTURAS[k][1][0])
    return tuple(t for t in TAREFAS if t in escolhidas)


def nome_anatomico(chave, idioma, tabela):
    """Nome por extenso para a lista de Configurações."""
    if chave not in ESTRUTURAS:
        return ""
    from radai_neuro_rodar_i18n import NOMES, IDIOMAS, LADOS, REGIOES
    ident = ESTRUTURAS[chave][0]
    lingua = IDIOMAS.index(idioma) if idioma in IDIOMAS else 0
    linha = NOMES.get(chave[len(PREFIXO):])
    if linha:
        return linha[lingua]
    if ident.startswith("oar_"):
        ident = ident[4:]
        lado = {"_L": "left_", "_R": "right_"}.get(ident[-2:], "")
        ident = lado + (ident[:-2] if lado else ident).lower()
    d = tabela.get(ident) or tabela.get(ident.replace("-", "_")) or {}
    if d:
        return d.get(idioma) or d.get("pt-BR") or ""
    if ident in REGIOES:
        return REGIOES[ident][lingua]
    lado, _, raiz = ident.partition("_")
    if raiz not in REGIOES:
        return ident.replace("_", " ").capitalize()
    return LADOS[lado][lingua] % REGIOES[raiz][lingua]


def estruturas(tarefas, oar_fora=()):
    """{chave: nome da ROI} do que as tarefas entregam, sem o que a pessoa tirou da lista."""
    fora = {str(k).casefold() for k in oar_fora or ()}
    saida = {}
    for t in TAREFAS:
        if t in tarefas:
            for _ident, nome in TAREFAS[t]["classes"]:
                if (PREFIXO + nome).casefold() not in fora:
                    saida[PREFIXO + nome] = nome + "_ai"
    return saida


def _raiz(raiz_suite=None):
    return Path(raiz_suite or os.environ.get("RADAI_RAIZ_INSTALACAO") or Path(__file__).parent).resolve()


def _recursos(raiz_suite=None):
    import radai_plugins as plugins
    try:
        root = _raiz(raiz_suite)
        estado = plugins._json(plugins._inside(root, "Plugins/NEURO RT/installation.json"))
        if estado.get("schema") != "neuro-rt/installation/1" or estado.get("state") not in ("ready", "installed_pending_restart"):
            return None, {}
        versao = estado["active_version"]
        plugins._version(versao)
        if not (plugins._inside(root, "Plugins/NEURO RT/versions/" + versao) / "module.json").is_file():
            return None, {}
        return root, estado.get("resources") or {}
    except (OSError, ValueError, TypeError, KeyError):
        return None, {}


def disponiveis(raiz_suite=None):
    """As tarefas que esta estação consegue rodar. Lê só o recibo da instalação e a pasta de cada modelo."""
    import radai_plugins as plugins
    root, recursos = _recursos(raiz_suite)
    if root is None:
        return frozenset()
    motores, pastas, prontos = recursos.get("capabilities") or {}, recursos.get("model_relative_paths") or {}, {}
    for modelo in {modelo_da(t) for t in TAREFAS}:
        try:
            pasta = plugins._inside(root / "Plugins/NEURO RT", pastas[modelo])
            prontos[modelo] = ((motores.get(_MOTOR.get(modelo, "raidionics")) or {}).get("available") is True
                               and pasta.is_dir() and any(pasta.iterdir()))
        except (OSError, ValueError, TypeError, KeyError):
            prontos[modelo] = False
    return frozenset(t for t in TAREFAS if prontos[modelo_da(t)])


def bloqueio_da_estrutura(chave, prontas):
    return "" if prontas.intersection(ESTRUTURAS[chave][1]) else INDISPONIVEL + ONDE_INSTALAR



INICIAIS = {SYNTHSEG: (90, 300), ATLAS: (1200, 1200), "MRI_Metastasis": (120, 480), "MRI_Meningioma": (120, 480), "MRI_GBM": (120, 480),
            "MRI_LGGlioma": (120, 480), "glioma_attention_unet3d": (90, 360), "MRI_GBM_Postop_FV_1p": (150, 600),
            "MRI_GBM_Postop_FV_3p": (180, 720)}
PREPARO, PREPARO_S, ULTIMAS = "preparo", 45, 5


def _arquivo_dos_tempos():
    import radai_archive
    return radai_archive.raiz() / "neuro-tempos.json"


def _tempos():
    try:
        dados = json.loads(_arquivo_dos_tempos().read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def _placa(dispositivo):
    d = str(dispositivo or "").lower()
    return "gpu" if d.startswith(("gpu", "cuda")) else "cpu" if d == "cpu" else ""


def guardar_tempos(medidos, dispositivo):
    """Guarda os segundos de cada modelo nesta estação. Só o nome do modelo e o número, nada do exame."""
    placa = _placa(dispositivo) or "cpu"
    dados = _tempos()
    for modelo, segundos in (medidos or {}).items():
        if (modelo in INICIAIS or modelo == PREPARO) and segundos and segundos > 0:
            lista = dados.setdefault(modelo, {}).setdefault(placa, [])
            lista.append(int(round(segundos)) or 1)
            del lista[:-ULTIMAS]
    try:
        alvo = _arquivo_dos_tempos()
        alvo.parent.mkdir(parents=True, exist_ok=True)
        parte = alvo.with_suffix(".parte")
        parte.write_text(json.dumps(dados), encoding="utf-8")
        os.replace(parte, alvo)
    except OSError:
        pass


def tempo(tarefas, dispositivo="auto"):
    """{"segundos", "medido"} das tarefas numa série. Medido só quando a estação já cronometrou todos os modelos pedidos."""
    opcoes = dict.fromkeys(TAREFAS[t]["opcao"] for t in tarefas)
    return tempo_dos_modelos([SYNTHSEG if o in (SIMPLES, AVANCADO) else o for o in opcoes], dispositivo)


def minutos(segundos):
    return max(1, int(round(segundos / 60)))


def tempo_dos_modelos(modelos, dispositivo="auto"):
    modelos = [m for m in modelos if m in INICIAIS]
    dados, placa = _tempos(), _placa(dispositivo)
    if not placa:

        placa = "gpu" if any("gpu" in v for v in dados.values() if isinstance(v, dict)) else "cpu"
    total, medido = 0, True
    for modelo in [PREPARO] * bool(modelos) + modelos:
        vezes = sorted((dados.get(modelo) or {}).get(placa) or ())
        if vezes:
            total += vezes[len(vezes) // 2]
        else:
            medido = medido and modelo == PREPARO
            total += PREPARO_S if modelo == PREPARO else INICIAIS[modelo][placa == "cpu"]
    return {"segundos": total, "medido": bool(modelos) and medido}


def do_protocolo(cods):
    import radai_modes as md
    return tuple(dict.fromkeys(t for c in cods or () for t in (md.PROT_POR_COD.get(c) or {}).get("neuro", ())))


def selecao(protocolos, tasks):
    """Tarefas ligadas: as dos protocolos que ninguém desligou e as marcadas à mão, na ordem da tela."""
    tasks = tasks or {}
    pedidas = {t for t in do_protocolo(protocolos) if tasks.get(t, 1)} | {t for t, on in tasks.items() if on and t in CHAVES}
    return tuple(t for t in TAREFAS if t in pedidas)


def itens_da_tela(protocolos):
    prontas, itens = disponiveis(), []
    for t, d in TAREFAS.items():
        ok = t in prontas
        motivo = "" if ok else INDISPONIVEL + ONDE_INSTALAR
        multiplas = len(d["papeis"]) > 1
        itens.append(dict(
            task=t, rotulo=d["rotulo"], caixa=d["rotulo"], neuro=True, motor=True, achado=d["achado"], permitida=ok, instalado=ok,
            bloqueio_do_peso=motivo, ajuda=d["ajuda"] + (AUSENCIA if d["achado"] else "") + RASCUNHO,
            estruturas=[nome + "_ai" for _i, nome in d["classes"]], estruturas_fonte="motor", alimenta="entrega", arquivo="RTSTRUCT STUDY",
            modelo={"nome": "NEURO RT", "versao": None, "task": modelo_da(t)}, papeis=list(d["papeis"]),
            avisos=([motivo] if motivo else []) + ([
                "As outras sequências vêm do mesmo estudo, escolhidas pela regra do NEURO RT. A linha da série mostra quais."] if multiplas else []),
            protocolos=[p["cod"] for p in protocolos if t in (p.get("tasks") or ())], arrasta=[], velocidade=None,
            velocidade_rotulo="", travada=False,
            ficha=[{"rot": "sequência", "val": " · ".join(SEQUENCIAS[p] for p in d["papeis"]), "frase": False}]))
    return itens


def acertar_protocolos(protocolos):
    """Apaga o protocolo que não tem nenhuma tarefa pronta e diz onde instalar."""
    prontas = disponiveis()
    for p in protocolos:
        proprias = [t for t in p.get("tasks") or () if t in CHAVES]
        if proprias and not prontas.intersection(proprias):
            p.update(disponivel=False, bloqueio=INDISPONIVEL + ONDE_INSTALAR)


def papeis_validos(valor):
    """{sequência: uid} da troca feita à mão na linha da série."""
    if not isinstance(valor, dict):
        return {}
    return {p: str(valor[p])[:64] for p in SEQUENCIAS if valor.get(p) and set(str(valor[p])) <= set("0123456789.")}


def _trocar(ligacoes, papeis, trocas, descritas):
    """Aplica a escolha da pessoa sobre a sugestão. A série que ela pôs num canal deixa o outro."""
    from neuro_rt.study_types import InputBinding
    tem = {d.ticket for d in descritas}
    valem = {p: b for p, b in (trocas or {}).items() if p in papeis and b in tem}
    ficam = [b for b in ligacoes if b.role not in valem and b.series_ticket not in valem.values()]
    return ficam + [InputBinding(p, b, "certain", "manual", []) for p, b in valem.items()]


def _ligar(resolver, catalogo, bilhetes, referencia, modelos, trocas=None):
    """A regra de sequências do NEURO RT, igual na tela e na execução. Exige o código do plugin carregado."""
    from neuro_rt.series_selection import describe_resolved_series, evaluate_eligibility, suggest_protocol_bindings
    descritas = []
    for b in dict.fromkeys(bilhetes):
        try:
            descritas.append(describe_resolved_series(b, resolver(b)))
        except (KeyError, ValueError, OSError):
            if b == referencia:
                raise
    ancora = next(d for d in descritas if d.ticket == referencia)
    saida = {}
    for modelo in modelos:
        spec = catalogo[modelo]
        ligacoes = suggest_protocol_bindings(descritas, spec, ancora)
        if trocas:
            papeis = {p for t in TAREFAS if modelo_da(t) == modelo for p in TAREFAS[t]["papeis"]}
            ligacoes = _trocar(ligacoes, papeis, trocas, descritas)
        conta = evaluate_eligibility(spec, ligacoes, {"series": {d.ticket: d for d in descritas}})
        saida[modelo] = {"ligacoes": [b.to_dict() for b in ligacoes], "faltam": [str(p) for p in conta.missing_roles],
                         "erros": [r.message for r in conta.technical_reasons
                                   if r.code.startswith(("invalid_", "inconsistent_", "unreadable_", "duplicate_"))]}
    return saida


def com_os_nomes_da_estacao(feito):
    """Leva aos RTSTRUCT do NEURO RT o nome e a cor que a estação deu às estruturas em Configurações."""
    import radai_config
    import radai_sets
    guardado = radai_config.ler_nomes()
    if guardado.get("modo") != "proprios" or not feito["nomes"]:
        return feito
    aceitos, _recusas = radai_sets.validar_nomes_proprios(radai_sets.nomes_proprios_em_vigor(), feito["nomes"].values())
    cores = {n: c for n in feito["nomes"].values() if (c := radai_config.cor_propria(n, cfg=guardado))}
    if not aceitos and not cores:
        return feito
    import pydicom
    for rt in feito["rts"]:
        ds = pydicom.dcmread(str(rt))
        cor_do_numero = {}
        for roi in ds.StructureSetROISequence:
            nome = str(roi.ROIName)
            if nome in cores:
                cor_do_numero[int(roi.ROINumber)] = list(cores[nome])
            if nome in aceitos:
                roi.ROIName = aceitos[nome]
        for rc in ds.ROIContourSequence:
            if int(rc.ReferencedROINumber) in cor_do_numero:
                rc.ROIDisplayColor = cor_do_numero[int(rc.ReferencedROINumber)]
        ds.save_as(str(rt))
    return dict(feito, nomes={k: aceitos.get(n, n) for k, n in feito["nomes"].items()})


def frase_da_falta(papeis):
    if len(papeis) > 1:
        return "Faltam no estudo sequências que esta tarefa usa."
    return "Falta a sequência: %s." % SEQUENCIAS.get(papeis[0], papeis[0])


def _trocas(papeis, bilhete_do_uid):
    return {p: bilhete_do_uid[u] for p, u in papeis_validos(papeis).items() if u in bilhete_do_uid}


def sequencias(servico, serie, companheiras, tarefas):
    """O que cada tarefa vai usar, para a linha da série."""
    import radai_thumbnail
    host = servico.host_services
    ref = radai_thumbnail.bilhete(str(serie["pasta"]), str(serie["uid"]))
    fontes = {ref: serie}
    for c in companheiras or ():
        fontes.setdefault(radai_thumbnail.bilhete(str(c["pasta"]), str(c["uid"])), c)
    tarefas = [t for t in TAREFAS if t in tarefas]
    feito = _ligar(host.resolve_series_ticket, servico.studies.catalog, fontes, ref, sorted({modelo_da(t) for t in tarefas}),
                   _trocas(serie.get("neuro_papeis"), {str(f["uid"]): b for b, f in fontes.items()}))
    linhas = []
    for t in tarefas:
        r = feito[modelo_da(t)]
        linhas.append({"task": t, "rotulo": TAREFAS[t]["rotulo"], "faltam": r["faltam"], "erro": (r["erros"] or [""])[0],
                       "papeis": list(TAREFAS[t]["papeis"]),
                       "usa": [{"papel": b["role"], "uid": str(fontes[b["series_ticket"]]["uid"]),
                                "esta": b["series_ticket"] == ref} for b in r["ligacoes"]]})
    return linhas


def _planos(tarefas, oar_fora, insumos=()):
    """Um plano do NEURO RT por anatomia pedida; os achados vão no primeiro.

    `insumos` são as estruturas de que uma união, margem ou subtração precisa: são desenhadas mesmo fora da entrega.
    """
    fora, anatomias, achados = {str(k).casefold() for k in oar_fora or ()}, {}, {}
    for t in TAREFAS:
        if t not in tarefas:
            continue
        d = TAREFAS[t]
        classes = [i for i, nome in d["classes"] if (PREFIXO + nome).casefold() not in fora or PREFIXO + nome in insumos]
        if classes:
            (anatomias if d["opcao"] in ANATOMIAS else achados).setdefault(d["opcao"], []).extend(classes)
    planos = [{"anatomia": a, "classes": c, "achados": {}} for a, c in anatomias.items()] or [
        {"anatomia": None, "classes": [], "achados": {}}]
    planos[0]["achados"] = achados
    return [p for p in planos if p["anatomia"] or p["achados"]]


def rodar(stage, uid, tarefas, trabalho, *, companheiras=(), oar_fora=(), dispositivo="auto", log=None, cancelado=None,
          progresso=None, raiz_suite=None, papeis=None, placa=None, insumos=()):
    """Roda o serviço do NEURO RT num processo à parte e devolve os RTSTRUCT dele, sem nada na pasta do paciente.

    `insumos` são as estruturas que entram em união, margem ou subtração: as máscaras delas voltam em `mascaras`.
    """
    from engine import Cancelado
    root = _raiz(raiz_suite)
    job = Path(trabalho) / "neuro"
    job.mkdir(parents=True, exist_ok=False)
    pedido = dict(stage=str(Path(stage).resolve()), uid=str(uid or ""), tarefas=[t for t in TAREFAS if t in tarefas],
                  oar_fora=[str(k) for k in oar_fora or ()], dispositivo=str(dispositivo or "auto"), raiz_suite=str(root),
                  papeis=papeis_validos(papeis), insumos=[k for k in ESTRUTURAS if k in set(insumos)],
                  companheiras=[{"pasta": str(c["pasta"]), "uid": str(c["uid"])} for c in companheiras or ()])
    (job / "entrada.json").write_text(json.dumps(pedido), encoding="utf-8")
    python = root / "python/python.exe"
    comando = [str(python if python.is_file() else sys.executable), "-I", "-B", str(Path(__file__).resolve()), str(job)]
    fim, visto = time.monotonic() + TETO_S, {}

    def acompanhar():
        try:
            agora = json.loads((job / "andamento.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for modelo, estado in agora.items():
            if visto.get(modelo) != estado:
                visto[modelo] = estado
                if progresso:
                    progresso([t for t in pedido["tarefas"] if modelo_da(t) == modelo], estado)

    with (job / "processo.log").open("wb") as saida, subprocess.Popen(
            comando, stdout=saida, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as filho:
        while True:
            try:
                codigo = filho.wait(timeout=.5)
                break
            except subprocess.TimeoutExpired:
                acompanhar()
                if (cancelado and cancelado()) or time.monotonic() > fim:
                    filho.kill()
                    if cancelado and cancelado():
                        raise Cancelado(CANCELADO) from None
                    raise RuntimeError("O NEURO RT passou do tempo limite nesta série.") from None
    acompanhar()
    if codigo:
        motivo = job / "erro.txt"
        raise RuntimeError(motivo.read_text(encoding="utf-8") if motivo.is_file() else "O processo do NEURO RT foi interrompido.")
    feito = json.loads((job / "resultado.json").read_text(encoding="utf-8"))
    if log:
        for linha in feito["log"]:
            log("NEURO RT: " + linha)
    guardar_tempos(feito.get("tempos"), placa or dispositivo)
    falhas, prontas, vazias = [], [], []
    for t in pedido["tarefas"]:
        r = feito["tarefas"][t]
        if r["estado"] == "falhou":
            falhas.append({"task": t, "classe": r["classe"], "erro": r["motivo"],
                           "estruturas": [n for n in estruturas((t,), oar_fora).values()]})
        else:
            (prontas if r["estado"] == "pronta" else vazias).append(t)
    return {"rts": feito["rts"], "nomes": estruturas(prontas, oar_fora), "falhas": falhas, "prontas": prontas, "vazias": vazias,
            "versao": feito["versao"], "mascaras": feito.get("mascaras") or ""}


def guardar_mascaras(arquivo, pecas):
    """Grava as peças das uniões, na grade da série (corte, linha, coluna)."""
    import numpy as np
    formas = {m.shape for m in pecas.values()}
    if len(formas) != 1:
        raise ValueError("As estruturas do NEURO RT vieram em grades diferentes.")
    np.savez_compressed(arquivo, forma=np.array(formas.pop()),
                        **{k[len(PREFIXO):]: np.packbits(m) for k, m in pecas.items()})


def ler_mascaras(arquivo):
    """{chave: máscara (corte, linha, coluna)} do que `guardar_mascaras` gravou, sem as vazias."""
    import numpy as np
    if not arquivo:
        return {}
    with np.load(str(arquivo), allow_pickle=False) as z:
        forma = tuple(int(n) for n in z["forma"])
        lidas = {PREFIXO + n: np.unpackbits(z[n], count=int(np.prod(forma))).reshape(forma).astype(bool) for n in z.files if n != "forma"}
    return {k: m for k, m in lidas.items() if m.any()}


def _pecas_do_estudo(pasta, resultados, tarefas, insumos):
    """{chave: máscara} dos insumos entre as máscaras que este estudo do NEURO RT deixou no disco."""
    import SimpleITK as sitk
    from neuro_rt.scientific_io import read_image
    caminhos = {(m["model_id"], str(m["class_id"])): m["path"] for r in resultados.values() for m in r.get("masks") or ()}
    pecas = {}
    for t in TAREFAS:
        if t not in tarefas:
            continue
        for ident, nome in TAREFAS[t]["classes"]:
            alvo = caminhos.get((modelo_da(t), ident))
            if alvo and PREFIXO + nome in insumos and PREFIXO + nome not in pecas:
                pecas[PREFIXO + nome] = sitk.GetArrayFromImage(read_image(str(Path(pasta) / alvo))) > 0
    return pecas


class _Fila:
    """A vez já é da série no Rodar agora: aqui só se anota o andamento de cada modelo."""

    def __init__(self, arquivo):
        self.arquivo, self.estados, self.inicios, self.tempos = arquivo, {}, {}, {}

    def enqueue_study(self, _pedido, _item):
        from types import SimpleNamespace
        return SimpleNamespace(id="rodar-agora", finish=lambda _fim: None)

    def await_turn(self, bilhete, _sinal=None):
        return bilhete

    def report(self, _bilhete, valor):
        modelo, estado = (valor or {}).get("model_id"), (valor or {}).get("status")
        traduz = {"preparing": "running", "running": "running", "restoring": "running", "completed": "completed",
                  "empty": "empty", "partial": "failed", "failed": "failed", "interrupted": "failed"}
        if modelo and estado in traduz:
            self.estados[modelo] = traduz[estado]
            if traduz[estado] == "running":
                self.inicios.setdefault(modelo, time.monotonic())
            elif modelo in self.inicios:
                gasto = time.monotonic() - self.inicios.pop(modelo)
                if traduz[estado] != "failed":
                    self.tempos.setdefault(modelo, []).append(gasto)
            novo = self.arquivo.with_suffix(".parte")
            novo.write_text(json.dumps(self.estados), encoding="utf-8")
            try:
                os.replace(novo, self.arquivo)
            except OSError:
                pass

    def cancel(self, _bilhete):
        pass

    finish = close = cancel


def _copia_da_referencia(stage, destino):
    # GUARDA: o serviço grava o RTSTRUCT na pasta que recebe. Ela é uma cópia à parte, nunca a do paciente nem a que o motor lê.
    destino.mkdir(parents=True)
    for item in Path(stage).iterdir():
        if item.is_file():
            try:
                os.link(item, destino / item.name)
            except OSError:
                shutil.copyfile(item, destino / item.name)


def _achados_em_amarelo(rt):
    import pydicom
    ds = pydicom.dcmread(str(rt))
    numeros = {int(r.ROINumber) for r in ds.StructureSetROISequence if str(r.ROIName) in AMARELAS}
    if numeros:
        for rc in ds.ROIContourSequence:
            if int(rc.ReferencedROINumber) in numeros:
                rc.ROIDisplayColor = [255, 255, 0]
        ds.save_as(str(rt))


def _executar(job, pedido):
    import uuid
    comecou = time.monotonic()
    from types import SimpleNamespace
    import radai_plugins as plugins
    import radai_thumbnail
    root = Path(pedido["raiz_suite"])
    instalacao = plugins.discover_plugin(root, host_info=plugins._host_info(root, {}))
    if instalacao["state"] != "ready":
        raise RuntimeError(instalacao.get("reason") or INDISPONIVEL + ONDE_INSTALAR)
    code = Path(instalacao["code_dir"])
    sys.path.insert(0, str(code))
    from integration.default_host_services import bindings_for_host
    from neuro_rt import plugin_consent
    from neuro_rt.plugin_paths import resolve_plugin_paths
    from neuro_rt.service import Settings
    from neuro_rt.study_protocols import plan_outputs
    from neuro_rt.study_service import StudyService
    paths = resolve_plugin_paths(root, instalacao["installation_state"], host_python=sys.executable)
    if not (plugin_consent.accepted(paths.config_dir, "first_use") or plugin_consent.accepted(paths.config_dir, "installation")):
        raise RuntimeError(SEM_TERMO)
    settings = Settings(code, plugin_paths=paths)
    settings.data_dir = job / "dados"
    settings.data_dir.mkdir()
    preferencia = pedido["dispositivo"].lower()
    preferencia = "cuda" if preferencia.startswith(("gpu", "cuda")) else "cpu" if preferencia == "cpu" else "auto"
    fila = _Fila(job / "andamento.json")
    host = SimpleNamespace(**{**bindings_for_host({}, {}), "queue_bridge": fila, "device_preference": lambda: preferencia,
                              "register_result": lambda _recibo: None})
    servico = StudyService(settings, host)
    # GUARDA: os cortes do visualizador do NEURO RT não servem à entrega e dobrariam o tempo.
    servico.build_views = lambda *_a: None
    referencia = job / "referencia"
    _copia_da_referencia(pedido["stage"], referencia)
    ref = radai_thumbnail.bilhete(str(referencia), pedido["uid"])
    bilhetes, diario, do_uid = [ref], [], {pedido["uid"]: ref}
    for c in pedido["companheiras"]:
        if c["uid"] != pedido["uid"] and os.path.isdir(c["pasta"]):
            bilhetes.append(radai_thumbnail.bilhete(c["pasta"], c["uid"]))
            do_uid[c["uid"]] = bilhetes[-1]
    tarefas = pedido["tarefas"]
    trocas = _trocas(pedido.get("papeis"), do_uid)
    ligadas = _ligar(host.resolve_series_ticket, servico.catalog, bilhetes, ref, sorted({modelo_da(t) for t in tarefas}), trocas)
    estado = {}
    if len(trocas) < len(pedido.get("papeis") or {}):
        diario.append("uma série escolhida à mão não foi encontrada; a regra automática decidiu no lugar dela")
    for modelo, r in ligadas.items():
        if r["faltam"] or r["erros"]:
            estado[modelo] = ("falhou", "sem_sequencia", frase_da_falta(r["faltam"]) if r["faltam"] else r["erros"][0])
    saidas, rts, pecas = plan_outputs("MR", servico.catalog), [], {}
    for plano in _planos([t for t in tarefas if modelo_da(t) not in estado], pedido["oar_fora"], pedido["insumos"]):
        anatomia = plano["anatomia"]
        rois = {m: [i for i in classes if i in {r["class_id"] for r in saidas[m]}] for m, classes in plano["achados"].items()}
        if anatomia:
            rois[SYNTHSEG if anatomia in (SIMPLES, AVANCADO) else anatomia] = list(dict.fromkeys(plano["classes"]))
        # GUARDA: o plano do NEURO RT só aceita os vasos junto da lesão. Quem pediu só os vasos perde a lesão depois, pelo nome.
        if rois.get("MRI_Metastasis") and "tumor" not in rois["MRI_Metastasis"]:
            rois["MRI_Metastasis"].insert(0, "tumor")
        rois = {m: c for m, c in rois.items() if c}
        if not rois:
            continue
        estudo = uuid.uuid4().hex
        try:
            servico.submit({"schema": "neuro-rt/request/2", "request_id": uuid.uuid4().hex, "explicit_request": True,
                            "device": "auto", "export_rtstruct": True, "studies": [{
                                "study_id": estudo, "reference": ref, "model_ids": list(rois),
                                "bindings_by_model": {m: ligadas[m]["ligacoes"] for m in rois},
                                "plan": {"anatomy": anatomia, "findings": [m for m in rois if m in plano["achados"]], "rois": rois}}]})
        except ValueError as erro:
            for m in rois:
                estado[m] = ("falhou", "recusado", str(erro)[:300])
            continue
        servico._jobs[estudo]["thread"].join()
        if servico._jobs[estudo]["status"] == "partial" and not any((servico._jobs[estudo]["directory"] / "exports").glob("*.dcm")):
            try:
                servico.retry(estudo, explicit_request=True, export_partial=True)
                servico._jobs[estudo]["thread"].join()
            except (ValueError, RuntimeError, KeyError) as erro:
                diario.append("exportação parcial recusada (%s)" % type(erro).__name__)
        trabalho = servico._jobs[estudo]
        pasta, resultados = trabalho["directory"], {}
        if (pasta / "study-manifest.json").is_file():
            dados = json.loads((pasta / "study-manifest.json").read_text(encoding="utf-8"))
            resultados = {r["model_id"]: r for r in dados["results"]}
        gravados = sorted((pasta / "exports").glob("*.dcm")) if (pasta / "exports").is_dir() else []
        gravado = dados.get("export_status") == "completed" if resultados else False
        for m in rois:
            r = resultados.get(m) or {}
            if r.get("status") in ("completed", "partial") and r.get("masks") and gravado:
                estado[m] = ("pronta", "", "")
            elif r.get("status") == "empty":
                estado[m] = ("vazia", "", "")
            else:
                erros = [str(e.get("message") or "") for e in r.get("errors") or ()]
                estado[m] = ("falhou", "falhou", (erros or [str(trabalho.get("message") or "O modelo não terminou.")])[0][:300])
            diario.append("%s: %s" % (m, estado[m][0]))
        if pedido["insumos"]:
            pecas.update({k: m for k, m in _pecas_do_estudo(pasta, resultados, tarefas, pedido["insumos"]).items() if k not in pecas})
        if gravado and gravados:
            _achados_em_amarelo(gravados[-1])
            rts.append(str(gravados[-1]))
    resposta = {t: dict(zip(("estado", "classe", "motivo"), estado.get(modelo_da(t), ("vazia", "", "")))) for t in tarefas}

    tempos = {m: sum(v) / len(v) for m, v in fila.tempos.items()}
    if tempos:
        tempos[PREPARO] = max(1, time.monotonic() - comecou - sum(map(sum, fila.tempos.values())))
    if pecas:
        guardar_mascaras(job / "pecas.npz", pecas)
    (job / "resultado.json").write_text(json.dumps(
        {"tempos": tempos, "rts": rts, "mascaras": str(job / "pecas.npz") if pecas else "", "tarefas": resposta, "log": diario, "versao": instalacao["active_version"]}), encoding="utf-8")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    pasta = Path(sys.argv[1]).resolve()
    try:
        import radai_job
        # GUARDA: quem cancela derruba só este processo; é o Job que leva junto os motores que ele abriu.
        radai_job.armar_motor()
        _executar(pasta, json.loads((pasta / "entrada.json").read_text(encoding="utf-8")))
    except Exception as exc:
        import traceback
        traceback.print_exc()
        (pasta / "erro.txt").write_text(str(exc)[:500], encoding="utf-8")
        raise SystemExit(1)
