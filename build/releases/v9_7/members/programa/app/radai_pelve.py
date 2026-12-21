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
    chaves = []
    for nome, mascara in adicionais.items():
        if nome not in (*RESULTADOS, "ProstateSV_ai", "UterusRef_ai"):
            raise ValueError("Nome pélvico não reconhecido.")
        chave = nome[:-3]
        chaves.append(chave)
        resultado["alvos"][chave] = engine.MascaraCompacta.de(mascara)
        resultado["origem"][chave] = "pelve_c19"
        resultado["observacoes"][chave] = "Pelve C19. Rascunho para revisão médica."
    resultado["pelve_c19"] = tuple(chaves)
    return resultado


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
