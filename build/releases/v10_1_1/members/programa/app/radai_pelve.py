"""Perfis pélvicos opcionais de TC e contrato das estruturas de revisão."""
PERFIS = {
    "prostata_pelve": ("prostata", "Próstata com Pelve", "lnl_pelvis_m",
                       "Drenagens Pélvicas - Masculino", "ProstateSV_ai"),
    "pelve_ginecologica": ("pelve", "Pelve Ginecológica", "lnl_pelvis_f",
                           "Drenagens Pélvicas - Feminina", "UterusRef_ai"),
    "reto_pelve": ("pelve", "Reto", "lnl_pelvis_reto",
                   "Drenagens Pélvicas - Reto", "Mesorectum_ai"),
    "loja_prostatica": ("pelve", "Loja Prostática", "lnl_pelvis_loja",
                        "Drenagens Pélvicas - Loja Prostática", "ProstateBed_ai"),
}
CHAVES = frozenset(p[2] for p in PERFIS.values())
RESULTADOS = ("PELVIS_UNION_ai", "LNL_PELVIS_ai")

CADEIAS = ("LN_IliacCom_R_ai", "LN_IliacCom_L_ai", "LN_IliacExt_R_ai", "LN_IliacExt_L_ai",
           "LN_IliacInt_R_ai", "LN_IliacInt_L_ai", "LN_Obturat_R_ai", "LN_Obturat_L_ai", "LN_Presacral_ai")
CADEIAS_DO_RETO = CADEIAS[4:]

ALVO_MONTADO = {"reto_pelve": "RECTUM_UNION_ai", "loja_prostatica": "BED_UNION_ai"}

NAO_SAEM = dict.fromkeys(("loja_prostatica", "pelve_ginecologica"), frozenset(("prostate", "seminal_vesicles")))
INDISPONIVEL = "Requer o patch Pelve C19 e os componentes de TC do bundle."
CONFLITO = "Escolha um só perfil de drenagem pélvica por série."
SEM_CACHE = "As drenagens pélvicas não ficam guardadas em cache. Refaça a série inteira."
ONDE_INSTALAR = " Configurações → 8 · Plugins e Patchs."
SEM_COMPOSICAO = "A anatomia desta TC não fecha com as regras da composição."

INCOMPLETA = "Incompleta: o campo termina antes do limite "
VASO_ESTIMADO = "Montada em volta de ilíaca com trecho completado por código: conferir ali."
RETO_NO_UTERO = "O contorno do reto avança %s mL sobre o útero. O mesorreto foi montado sem esse pedaço: conferir o reto."




SAIDAS_PESSOAIS = {
    cod: {RESULTADOS[0]: "PelvisUnion_" + lado + "_ai",
          RESULTADOS[1]: "LNL_PELVIS_" + lado + "_ai", PERFIS[cod][4]: PERFIS[cod][4]}
    for cod, lado in (("prostata_pelve", "M"), ("pelve_ginecologica", "F"))
}
SAIDAS_PESSOAIS.update({cod: {uniao: uniao, PERFIS[cod][4]: PERFIS[cod][4]} for cod, uniao in ALVO_MONTADO.items()})

SEM_PERFIL = "cadeias"
CHAVES_PESSOAIS = {nome[:-3]: cod for cod, mapa in SAIDAS_PESSOAIS.items()
                   for nome in mapa.values()}
CHAVES_PESSOAIS.update({nome[:-3]: SEM_PERFIL for nome in CADEIAS})
_NOMES = frozenset([*RESULTADOS, *CADEIAS, *ALVO_MONTADO.values(), *(p[4] for p in PERFIS.values()),
                    *(chave + "_ai" for chave in CHAVES_PESSOAIS)])

_VOLUMES = _NOMES - {p[4] for cod, p in PERFIS.items() if cod not in ALVO_MONTADO}


def entregas(cod, avulsa=False):
    """Nomes que o perfil pode gravar, na ordem da tela."""
    primario = PERFIS[cod][4]
    if cod == "reto_pelve":
        return (ALVO_MONTADO[cod], primario, *CADEIAS_DO_RETO)
    if cod == "loja_prostatica":
        return (ALVO_MONTADO[cod], primario, RESULTADOS[1], *CADEIAS)
    return (*RESULTADOS, *(() if avulsa else (primario,)), *CADEIAS)


def contem(nomes):
    """Se a entrega traz alguma estrutura montada aqui."""
    return not _NOMES.isdisjoint(nomes or ())


def e_volume(chave):
    """Se a estrutura é drenagem ou alvo montado; o DICOM a grava como CONTROL, igual aos níveis do pescoço."""
    return chave + "_ai" in _VOLUMES


def faltas(pedido, adicionais, fora=()):
    """O que o perfil escolhido promete e não saiu. O primário que só sai quando confiável não conta."""
    cod = pedido.get("perfil")
    if pedido.get("destinos"):
        return []
    if cod not in PERFIS:

        return [n for n in CADEIAS if pedido.get("auto") and RESULTADOS[1] in adicionais
                and n not in adicionais and n[:-3] not in fora]
    condicional = () if cod in ALVO_MONTADO else (PERFIS[cod][4],)
    return [n for n in entregas(cod, bool(pedido.get("avulsa")))
            if n not in adicionais and n not in condicional and n[:-3] not in fora]


def ao_redor_dos_vasos(nomes, estimadas):
    """Quais destas estruturas se apoiam em ilíaca com trecho estimado. A de um lado só olha os vasos desse lado."""
    lados = ["_R_" if k.endswith("_right") else "_L_" for k in estimadas]
    sem_vaso = {p[4] for p in PERFIS.values()}
    return [n for n in nomes if lados and n not in sem_vaso
            and (any(lado in n for lado in lados) or not ("_R_" in n or "_L_" in n))]


def protocolos_pedidos(protocolos, pedido):
    """Os códigos como a pessoa escolheu, com o perfil pélvico no lugar da base dele."""
    cod = (pedido or {}).get("perfil")
    if cod not in PERFIS or pedido.get("avulsa"):
        return list(protocolos or ())
    return [cod if p == PERFIS[cod][0] else p for p in protocolos or ()]


def saidas_da_copia(cod):
    """Nomes do perfil num protocolo pessoal, com as cadeias separadas."""
    return [*SAIDAS_PESSOAIS[cod].values(), *(n for n in entregas(cod) if n in CADEIAS)]


def tarefa_da_chave(chave):
    return PERFIS.get(CHAVES_PESSOAIS[chave], PERFIS["prostata_pelve"])[2]


def pedidos_pessoais(protocolo):
    if not protocolo or protocolo.get("modalidade") != "CT":
        return []
    import radai_sets
    nomes = set(radai_sets._itens_do_protocolo(protocolo))
    pedidos = [dict(perfil=cod, avulsa=False, destinos={k: n for k, n in mapa.items() if n in nomes})
               for cod, mapa in SAIDAS_PESSOAIS.items() if nomes.intersection(mapa.values())]
    soltas = {n: n for n in CADEIAS if n in nomes}
    if soltas:

        junto = next((p for p in pedidos if soltas.keys() <= set(entregas(p["perfil"]))), None)
        if junto is None:
            pedidos.append(dict(perfil=None, avulsa=True, destinos=soltas))
        else:
            junto["destinos"].update(soltas)
    return pedidos


def pastas():
    import radai_models
    modelos = radai_models.raiz_modelos()
    ts = modelos.parent / "ts_weights"
    return (modelos / "pelve_c19",
            ts / "Dataset343_mediastinum_1786subj/nnUNetTrainer__nnUNetPlans__3d_fullres",
            ts / "Dataset305_vertebrae_discs_1559subj/nnUNetTrainer_DASegOrd0__nnUNetPlans__3d_fullres",
            modelos / "moose/Dataset778_Body_composition/nnUNetTrainer_2000epochs__nnUNetPlans__3d_fullres")


_conferido = None


def disponivel():
    global _conferido
    try:
        from radai_pelve_patch import catalogo, _verificado
        patch, cav, disco, musculo = pastas()
        if not patch.is_dir():
            return False
        from radai_pelve_compor import REGRAS_SHA
        from pathlib import Path
        import radai_v9_motores
        if not radai_v9_motores.disponivel("cads_556_prostate", patch.parent)[0]:
            return False
        for pasta, fold in ((cav, "0"), (disco, "0"), (musculo, "all")):
            for nome in ("plans.json", "dataset.json", "fold_"+fold+"/checkpoint_final.pth"):
                if not (pasta/nome).is_file():
                    return False
        jhu = patch.parent / "jhu_rectum"
        import radai_rectum_jhu
        if not radai_rectum_jhu.disponivel(jhu)[0]:
            return False
        lista = [(patch/n, t, sha) for n,(t,sha,_) in catalogo().items()]
        regras = Path(__file__).parent / "data/pelve-regras.json"
        lista.append((regras, regras.stat().st_size, REGRAS_SHA))
        chave = tuple((p, t, sha, st.st_size, st.st_mtime_ns, st.st_ino)
                      for p,t,sha in lista for st in (p.stat(),))
        if _conferido != chave:
            if not all(_verificado(p,t,sha) for p,t,sha in lista):
                return False
            _conferido = chave
        return True
    except Exception:
        return False


def selecao(codigos, tasks, guardado=None):
    """As bases dos protocolos e o pedido pélvico. guardado é o pedido que a série já levou para a fila."""
    bases, pedidos = [], []
    for cod in codigos:
        if cod in PERFIS:
            pedidos.append(cod)
            cod = PERFIS[cod][0]
        if cod not in bases:
            bases.append(cod)
    ativos = [c for c,v in PERFIS.items() if tasks.get(v[2], int(c in pedidos))]
    cod = guardado.get("perfil") if isinstance(guardado, dict) and not ativos else None
    if cod in PERFIS and tasks.get(PERFIS[cod][2], 1):
        pedido = dict(perfil=cod, avulsa=guardado.get("avulsa") is True)
    elif len(ativos) > 1:
        pedido = dict(perfil=None, conflito=True)
    else:
        pedido = dict(perfil=ativos[0], avulsa=ativos[0] not in pedidos) if ativos else None
    for chave in CHAVES:
        tasks.pop(chave, None)
    return bases, pedido


def escolher_perfil(dicom, *, prostata_confirmada=False, anatomia_ginecologica_confirmada=False):
    """Só aceitar evidência anatômica inequívoca. Ausência de útero não implica próstata."""
    if prostata_confirmada and anatomia_ginecologica_confirmada:
        return None
    anatomia = ("prostata_pelve" if prostata_confirmada else
                "pelve_ginecologica" if anatomia_ginecologica_confirmada else None)
    declarado = {"prostata": "prostata_pelve", "ginecologica": "pelve_ginecologica"}.get(dicom)
    if declarado and anatomia and declarado != anatomia:
        return None
    return declarado or anatomia


def estruturas(perfil, *, avulsa, primario_confiavel, cadeias, uniao=None, primario=None, separadas=None):
    """Montar só os adicionais válidos, na mesma grade e sem criar máscaras vazias.

    separadas: mapa de rótulos na ordem de CADEIAS. Só reparte a união dos
    linfonodos, então vale mesmo quando o perfil fica sem confirmação.
    """
    import numpy as np
    if perfil in ALVO_MONTADO and cadeias is None:

        return ({PERFIS[perfil][4]: primario} if isinstance(primario, np.ndarray) and primario.dtype == bool
                and primario.any() else {})
    if not isinstance(cadeias, np.ndarray) or cadeias.ndim != 3 or cadeias.dtype != bool or not cadeias.any():
        return {}
    d = {RESULTADOS[1]: cadeias}
    def valida(a):
        return isinstance(a,np.ndarray) and a.shape == cadeias.shape and a.dtype == bool and a.any()
    partes = {}
    if separadas is not None and separadas.shape == cadeias.shape and cadeias[separadas > 0].all():
        import engine
        for i, nome in enumerate(CADEIAS, 1):

            parte = engine.MascaraCompacta.de(separadas == i)
            if parte.caixa is not None:
                partes[nome] = parte
    d.update(partes)
    if perfil in ALVO_MONTADO:

        if valida(uniao) and valida(primario) and not (primario & ~uniao).any():
            d.update({ALVO_MONTADO[perfil]: uniao, PERFIS[perfil][4]: primario})
        return {n: d[n] for n in entregas(perfil) if n in d}
    if perfil not in PERFIS or not valida(uniao) or (cadeias & ~uniao).any():
        return d
    if perfil == "prostata_pelve" and not primario_confiavel:
        return d
    if primario_confiavel and (not valida(primario) or (primario & ~uniao).any()):
        return d
    if not primario_confiavel and primario is not None:
        return d
    d[RESULTADOS[0]] = uniao
    if not avulsa and primario_confiavel:
        d[PERFIS[perfil][4]] = primario
    return d


def juntar(extras, adicionais, notas=None, da_tela=False):
    """notas é o que conferir em cada estrutura; vai para a descrição da ROI.

    da_tela: pedido marcado na tela, que sai também sobre um protocolo próprio que não o lista."""
    import engine
    resultado = dict(extras or {})
    for campo in ("alvos", "origem", "observacoes"):
        resultado[campo] = dict(resultado.get(campo) or {})
    chaves = list(resultado.get("pelve_c19", ()))
    for nome, mascara in adicionais.items():
        if nome not in _NOMES:
            raise ValueError("Nome pélvico não reconhecido.")
        chave = nome[:-3]
        chaves.append(chave)
        resultado["alvos"][chave] = engine.MascaraCompacta.de(mascara)
        resultado["origem"][chave] = "pelve_c19"
        resultado["observacoes"][chave] = " ".join(filter(None, (
            "Pelve C19.", (notas or {}).get(nome), "Rascunho para revisão médica.")))
    resultado["pelve_c19"] = tuple(chaves)
    if da_tela:
        resultado["pelve_da_tela"] = tuple(nome[:-3] for nome in adicionais)
    return resultado


def esquema_de_entrega(tarefa):
    """Guia local das saídas. Só utiliza os identificadores constantes do perfil."""
    cod = next(c for c, p in PERFIS.items() if p[2] == tarefa)
    lado = {"prostata_pelve": "PELVIS · M", "pelve_ginecologica": "PELVIS · F",
            "reto_pelve": "RECTUM", "loja_prostatica": "PROSTATE BED"}[cod]
    primario = PERFIS[cod][4]

    caixas = [(n, n == primario and cod not in ALVO_MONTADO) for n in entregas(cod) if n not in CADEIAS]
    partes = list(dict.fromkeys(n[:-3].removesuffix("_R").removesuffix("_L") for n in entregas(cod) if n in CADEIAS))
    alto = 26 + 68 * len(caixas) + 30 * len(partes) + 34
    meio = 52 + 34 * (len(caixas) - 1)
    desenho = []
    for i, (nome, condicional) in enumerate(caixas):
        y = 26 + 68 * i
        caixa = 'fill="#132b48" stroke="#82a8e2" stroke-dasharray="6 5"' if condicional else 'fill="#103733" stroke="#4ecab8"'
        fio = 'stroke="#82a8e2" stroke-dasharray="6 6"' if condicional else 'stroke="#5adfcb"'
        desenho.append(f'<path d="M192 {meio}H241V{y + 26}H286" fill="none" stroke-width="3" {fio}/>'
                       f'<rect x="286" y="{y}" width="330" height="52" rx="10" {caixa}/>'
                       f'<text x="451" y="{y + 34}" fill="{"#b3d2ff" if condicional else "#d8fff8"}">{nome}</text>')
    y0 = 26 + 68 * len(caixas)
    desenho.append(f'<path d="M241 {meio}V{y0 + 15 * len(partes)}H286" fill="none" stroke-width="3" stroke="#5adfcb"/>'
                   f'<rect x="286" y="{y0}" width="330" height="{30 * len(partes) + 8}" rx="10" fill="#103733" stroke="#4ecab8"/>')
    for i, nome in enumerate(partes):
        par = "" if nome == "LN_Presacral" else "_R / _L"
        desenho.append(f'<text x="451" y="{y0 + 27 + 30 * i}" font-size="18" fill="#d8fff8">{nome}{par}</text>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 650 {alto}" width="650" height="{alto}">
    <rect width="650" height="{alto}" rx="18" fill="#0c192c"/>
    <g font-family="Segoe UI, sans-serif" text-anchor="middle">
    <text x="113" y="{meio - 57}" font-size="17" fill="#aac2e2">{lado}</text>
    <rect x="34" y="{meio - 43}" width="158" height="86" rx="18" fill="#133452" stroke="#5789c5"/>
    <text x="113" y="{meio + 11}" font-size="32" fill="#d3eaff">C19</text>
    <text x="113" y="{meio + 81}" font-size="16" fill="#aac2e2">RTSTRUCT</text>
    <g font-family="Consolas, monospace" font-size="22">{"".join(desenho)}</g></g></svg>"""



AJUDAS = {
    "prostata_pelve": "A tarefa avulsa acrescenta PELVIS_UNION_ai, LNL_PELVIS_ai e as cadeias separadas ao STUDY. "
                      "O protocolo completo prevê também ProstateSV_ai quando confiável.",
    "pelve_ginecologica": "A tarefa avulsa acrescenta PELVIS_UNION_ai, LNL_PELVIS_ai e as cadeias separadas ao STUDY. "
                          "O protocolo completo prevê também UterusRef_ai quando confiável.",
    "reto_pelve": "Mesorreto montado pelo reto, pelo sacro, pela parede pélvica e pelo elevador do ânus. RECTUM_UNION_ai soma as cadeias "
                  "ilíacas internas, obturatórias e pré-sacral, sem ilíacas comuns, ilíacas externas e inguinais. Decúbito dorsal ou ventral.",
    "loja_prostatica": "Para próstata já operada. ProstateBed_ai fica entre o púbis, a bexiga, o reto e a parede pélvica, da anastomose ao leito "
                       "das vesículas. BED_UNION_ai soma as drenagens pélvicas, que também saem separadas. Não procura próstata nem vesículas.",
}


def estender(protos, tasks):
    ok = disponivel()
    motivo = "" if ok else INDISPONIVEL + ONDE_INSTALAR
    basicos = {p["cod"]:p for p in protos}

    for cod, (base, titulo, chave, tarefa, primario) in reversed(PERFIS.items()):
        if base not in basicos:
            continue
        ajuda = AJUDAS[cod] + " Todos os contornos são rascunhos para revisão médica."
        pos = next(i for i,p in enumerate(protos) if p["cod"] == base)
        protos.insert(pos+1,dict(basicos[base],cod=cod,rotulo=titulo,ajuda=ajuda,
                      tasks=[*basicos[base]["tasks"],chave],disponivel=ok,bloqueio=motivo))
        for t in tasks:
            if t.get("complemento") and base in t.get("protocolos", ()):
                t["protocolos"] = [*t["protocolos"], cod]
        tasks.append(dict(task=chave,rotulo=tarefa,caixa=tarefa,motor=True,achado=False,
                          alerta_anatomico=True,pelve=True,permitida=ok,instalado=ok,
                          bloqueio_do_peso=motivo,ajuda=ajuda,estruturas=list(entregas(cod, True)),
                          estruturas_fonte="motor",alimenta="entrega",arquivo="RTSTRUCT",
                          modelo={"nome":"Pelve", "versao":"C19","task":chave},avisos=[] if ok else [motivo],
                          protocolos=[cod],arrasta=[],velocidade=None,velocidade_rotulo="",
                          ficha=[],travada=False))
