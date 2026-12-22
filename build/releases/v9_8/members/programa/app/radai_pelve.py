"""Perfis pélvicos opcionais de TC e contrato das estruturas de revisão."""
PERFIS = {
    "prostata_pelve": ("prostata", "Próstata com Pelve", "lnl_pelvis_m",
                       "Drenagens Pélvicas - Masculino", "ProstateSV_ai"),
    "pelve_ginecologica": ("pelve", "Pelve Ginecológica", "lnl_pelvis_f",
                           "Drenagens Pélvicas - Feminina", "UterusRef_ai"),
}
CHAVES = frozenset(p[2] for p in PERFIS.values())
RESULTADOS = ("PELVIS_UNION_ai", "LNL_PELVIS_ai")
INDISPONIVEL = "Requer o patch Pelve C19 e os componentes de TC do bundle."




SAIDAS_PESSOAIS = {
    cod: {RESULTADOS[0]: "PelvisUnion_" + lado + "_ai",
          RESULTADOS[1]: "LNL_PELVIS_" + lado + "_ai", PERFIS[cod][4]: PERFIS[cod][4]}
    for cod, lado in (("prostata_pelve", "M"), ("pelve_ginecologica", "F"))
}
CHAVES_PESSOAIS = {nome[:-3]: cod for cod, mapa in SAIDAS_PESSOAIS.items()
                   for nome in mapa.values()}


def pedidos_pessoais(protocolo):
    if not protocolo or protocolo.get("modalidade") != "CT":
        return []
    import radai_sets
    nomes = set(radai_sets._itens_do_protocolo(protocolo))
    return [dict(perfil=cod, avulsa=False, destinos={k: n for k, n in mapa.items() if n in nomes})
            for cod, mapa in SAIDAS_PESSOAIS.items() if nomes.intersection(mapa.values())]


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


def selecao(codigos, tasks):
    bases, pedidos = [], []
    for cod in codigos:
        if cod in PERFIS:
            pedidos.append(cod)
            cod = PERFIS[cod][0]
        if cod not in bases:
            bases.append(cod)
    ativos = [c for c,v in PERFIS.items() if tasks.get(v[2], int(c in pedidos))]
    for chave in CHAVES:
        tasks.pop(chave, None)
    if len(ativos) != 1 or not disponivel():
        return bases, None
    return bases, dict(perfil=ativos[0], avulsa=ativos[0] not in pedidos)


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


def estruturas(perfil, *, avulsa, primario_confiavel, cadeias, uniao=None, primario=None):
    """Montar só os adicionais válidos, na mesma grade e sem criar máscaras vazias."""
    import numpy as np
    if not isinstance(cadeias, np.ndarray) or cadeias.ndim != 3 or cadeias.dtype != bool or not cadeias.any():
        return {}
    d = {RESULTADOS[1]: cadeias}
    def valida(a):
        return isinstance(a,np.ndarray) and a.shape == cadeias.shape and a.dtype == bool and a.any()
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


def juntar(extras, adicionais):
    import engine
    resultado = dict(extras or {})
    for campo in ("alvos", "origem", "observacoes"):
        resultado[campo] = dict(resultado.get(campo) or {})
    chaves = list(resultado.get("pelve_c19", ()))
    for nome, mascara in adicionais.items():
        if nome not in (*RESULTADOS, "ProstateSV_ai", "UterusRef_ai") and nome not in {k + "_ai" for k in CHAVES_PESSOAIS}:
            raise ValueError("Nome pélvico não reconhecido.")
        chave = nome[:-3]
        chaves.append(chave)
        resultado["alvos"][chave] = engine.MascaraCompacta.de(mascara)
        resultado["origem"][chave] = "pelve_c19"
        resultado["observacoes"][chave] = "Pelve C19. Rascunho para revisão médica."
    resultado["pelve_c19"] = tuple(chaves)
    return resultado


def esquema_de_entrega(tarefa):
    """Guia local das saídas. Só utiliza os identificadores constantes do perfil."""
    _, _, chave, _, primario = next(p for p in PERFIS.values() if p[2] == tarefa)
    lado = "M" if chave == "lnl_pelvis_m" else "F"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 650 240" width="650" height="240">
    <rect width="650" height="240" rx="18" fill="#0c192c"/>
    <g font-family="Segoe UI, sans-serif" text-anchor="middle">
    <text x="113" y="49" font-size="17" fill="#aac2e2">PELVIS · {lado}</text>
    <rect x="34" y="77" width="158" height="86" rx="18" fill="#133452" stroke="#5789c5"/>
    <text x="113" y="131" font-size="32" fill="#d3eaff">C19</text>
    <path d="M192 120H241V52H286 M241 120H286" fill="none" stroke="#5adfcb" stroke-width="3"/>
    <path d="M241 120V188H286" fill="none" stroke="#82a8e2" stroke-width="3" stroke-dasharray="6 6"/>
    <g fill="#103733" stroke="#4ecab8"><rect x="286" y="26" width="330" height="52" rx="10"/>
    <rect x="286" y="94" width="330" height="52" rx="10"/></g>
    <rect x="286" y="162" width="330" height="52" rx="10" fill="#132b48" stroke="#82a8e2" stroke-dasharray="6 5"/>
    <g fill="#d8fff8" font-family="Consolas, monospace" font-size="22">
    <text x="451" y="60">{RESULTADOS[1]}</text><text x="451" y="128">{RESULTADOS[0]}</text>
    <text x="451" y="196" fill="#b3d2ff">{primario}</text></g>
    <text x="113" y="201" font-size="16" fill="#aac2e2">RTSTRUCT</text></g></svg>"""


def estender(protos, tasks):
    ok = disponivel()
    motivo = "" if ok else INDISPONIVEL
    basicos = {p["cod"]:p for p in protos}
    for cod, (base, titulo, chave, tarefa, primario) in PERFIS.items():
        if base not in basicos:
            continue
        ajuda = (("Monte o patch Pelve C19 no instalador e importe em Configurações. " if not ok else "") +
                 "A tarefa avulsa acrescenta PELVIS_UNION_ai e LNL_PELVIS_ai ao STUDY. "
                 "O protocolo completo prevê também " + primario + " quando confiável. "
                 "Todos os contornos são rascunhos para revisão médica.")
        pos = next(i for i,p in enumerate(protos) if p["cod"] == base)
        protos.insert(pos+1,dict(basicos[base],cod=cod,rotulo=titulo,ajuda=ajuda,
                      tasks=[*basicos[base]["tasks"],chave],disponivel=ok,bloqueio=motivo))
        for t in tasks:
            if t.get("complemento") and base in t.get("protocolos", ()):
                t["protocolos"] = [*t["protocolos"], cod]
        tasks.append(dict(task=chave,rotulo=tarefa,caixa=tarefa,motor=True,achado=False,
                          alerta_anatomico=True,pelve=True,permitida=ok,instalado=ok,
                          bloqueio_do_peso=motivo,ajuda=ajuda,estruturas=list(RESULTADOS),
                          estruturas_fonte="motor",alimenta="entrega",arquivo="RTSTRUCT",
                          modelo={"nome":"Pelve", "versao":"C19","task":chave},avisos=[] if ok else [motivo],
                          protocolos=[cod],arrasta=[],velocidade=None,velocidade_rotulo="",
                          ficha=[],travada=False))
