# -*- coding: utf-8 -*-
"""O RTSTRUCT que sai direto do que o Watcher já preparou, sem rodar rede nem acabamento.

`achar` diz se a escolha está pronta, `entregar` grava como a entrega de sempre, `previa` conta para a tela o que falta
rodar e `salvar_da_sessao` leva a edição do Click AI Studio ao NIfTI e ao RTSTRUCT das estruturas pedidas.
Tudo aqui é rascunho sujeito a revisão médica.
"""
import gzip
import json
import os
import shutil
import tempfile
import time

COLUNA = frozenset(("coluna", "coluna_rm"))
AVISO = u"Saiu do que o Vigia já tinha preparado."
PREFIXO_DA_EDICAO = "RS_LOCAL_SUITE_EDIT_"
# GUARDA: estes são de cada entrega; copiados da guarda, o marcador diria a data e a estação de outra.
_DA_VEZ = frozenset(("uid", "pid", "date", "rs", "machine", "finished", "secs", "origem", "ver", "structures", "dry_run"))




def _fora_da_guarda(s):
    return bool(s.get("do_zero") or s.get("preparar") or s.get("so_pos") or s.get("estudo_anatomico"))


def _uma(serie):
    """A entrega guardada desta escolha, na receita de agora, sem abrir as imagens. `recolorir`: vértebras a pintar."""
    import engine
    import radai_guarda
    s = dict(serie or {})
    if not s.get("uid") or not s.get("pasta") or _fora_da_guarda(s):
        return None
    tentativas = [(s, ())]
    alvo = _so_as_cores(s)
    if alvo:
        tentativas.append((dict(s, vertebras_alvo=[]), alvo))
    for escolha, recolorir in tentativas:
        assinatura = radai_guarda.assinatura_da_escolha(escolha)
        pronta = assinatura and radai_guarda.entrega_pronta(s["pasta"], s["uid"], assinatura)
        dados = (pronta or {}).get("dados") or {}
        campos = dados.get("campos") or {}
        # GUARDA: o que ficou de fora por memória pode caber agora; a entrega incompleta não sai como pronta.
        if not pronta or dados.get("receita") != engine.VERSAO_DA_RECEITA_POS or campos.get("tasks_puladas_por_memoria") \
                or campos.get("parcial"):
            continue
        if recolorir and not _tem_as_vertebras(dados, recolorir):
            continue
        return dict(pronta, recolorir=list(recolorir))
    return None


def _so_as_cores(s):
    """As vértebras marcadas, quando a escolha só muda a cor e a descrição delas; vazio nos outros casos."""
    import radai_batch
    import radai_vertebras
    if not s.get("vertebras_alvo"):
        return ()
    e = radai_batch.escolha_da_serie(s)
    alvo = tuple(e.get("vertebras_alvo") or ())
    if not alvo or e.get("vertebras_so_marcadas") or radai_vertebras.corpos(alvo) or not COLUNA.intersection(e["protocolos"]):
        return ()
    return alvo


def _tem_as_vertebras(dados, codigos):
    import radai_vertebras
    chaves = (dados.get("nomes") or {}).get("chaves") or {}
    return all(k in chaves for k in radai_vertebras.chaves(codigos))


def _mesmas_imagens(serie, dados):
    import radai_estudo_formato as F
    imagem = dados.get("imagem")
    soma = imagem.get("cortes_soma") if isinstance(imagem, dict) else imagem
    return bool(soma) and soma == F._soma_dos_cortes(F.serie(serie["pasta"], serie["uid"]))


def achar(serie):
    """A entrega pronta desta escolha, conferida contra as imagens da pasta, ou None."""
    try:
        pronta = _uma(serie)
        return pronta if pronta and _mesmas_imagens(serie, pronta["dados"]) else None
    except Exception as erro:
        # GUARDA: a guarda é atalho. Qualquer dúvida sobre ela vira execução normal, nunca falha do pedido.
        print("[entrega pronta] serie ...%s: %s" % (str((serie or {}).get("uid") or "")[-8:], type(erro).__name__))
        return None




def _pintar(ds, chaves, codigos):
    """Cor de cada vértebra e descrição das marcadas, como o protocolo de coluna as grava."""
    import radai_vertebras
    cores, textos = radai_vertebras.cores(codigos), radai_vertebras.observacoes(codigos)
    numeros = {str(r.ROIName).strip(): int(r.ROINumber) for r in ds.get("StructureSetROISequence", ())}
    por_numero = {numeros[str(nome).strip()]: k for k, nome in chaves.items() if k in cores and str(nome).strip() in numeros}
    for c in ds.get("ROIContourSequence", ()):
        k = por_numero.get(int(c.ReferencedROINumber))
        if k:
            c.ROIDisplayColor = [int(v) for v in cores[k]]
    for o in ds.get("RTROIObservationsSequence", ()):
        k = por_numero.get(int(o.ReferencedROINumber))
        if k in textos:
            o.ROIObservationDescription = _como_no_arquivo(ds, textos[k])


def _como_no_arquivo(ds, texto):
    import engine
    return texto if "192" in str(ds.get("SpecificCharacterSet") or "") else engine.texto_ascii(texto)


def _conferir(caminho, uid, esperadas):
    import pydicom
    ds = pydicom.dcmread(str(caminho))
    series = {str(s.SeriesInstanceUID) for q in ds.get("ReferencedFrameOfReferenceSequence", ())
              for e in q.get("RTReferencedStudySequence", ()) for s in e.get("RTReferencedSeriesSequence", ())}
    nomes = [str(r.ROIName) for r in ds.get("StructureSetROISequence", ())]
    if str(ds.get("Modality")) != "RTSTRUCT" or series != {str(uid)} or nomes != esperadas \
            or not any(c.get("ContourSequence") for c in ds.get("ROIContourSequence", ())):
        raise ValueError("O RTSTRUCT preparado não confere com a série.")
    return nomes


def publicar(serie, pronta, destino, nome, conferir=None, log=None, protocolo=None):
    """Grava `nome` em `destino` com UID e data novos. Devolve {"rs", "estruturas", "campos", "corrigidas"}; levanta se não gravar."""
    import engine
    import pydicom
    import radai_corrigidas
    import radai_sets
    from pydicom.uid import generate_uid
    dados = pronta["dados"]
    alvo = os.path.join(str(destino), nome)
    with tempfile.TemporaryDirectory(prefix="radai_pronta_") as estagio:
        cru, novo = os.path.join(estagio, "guardada.dcm"), os.path.join(estagio, "nova.dcm")
        with gzip.open(pronta["arquivo"], "rb") as de, open(cru, "wb") as para:
            shutil.copyfileobj(de, para, 1 << 20)
        corretor, corrigidas = radai_corrigidas.da_serie(serie, protocolo, log), None
        if corretor:
            try:
                shutil.copyfile(corretor(cru, alvo, dados.get("nomes")), novo)
                os.replace(novo, cru)
                corrigidas = corretor.feito()
            finally:
                corretor.fechar()
        ds = pydicom.dcmread(cru)
        esperadas = [str(r.ROIName) for r in ds.get("StructureSetROISequence", ())]
        ds.SOPInstanceUID, ds.SeriesInstanceUID = generate_uid(), generate_uid()
        ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID
        agora = time.localtime()
        ds.StructureSetDate, ds.StructureSetTime = time.strftime("%Y%m%d", agora), time.strftime("%H%M%S", agora)
        for data, hora in (("InstanceCreationDate", "InstanceCreationTime"), ("SeriesDate", "SeriesTime")):
            if data in ds:
                setattr(ds, data, ds.StructureSetDate)
            if hora in ds:
                setattr(ds, hora, ds.StructureSetTime)
        if pronta.get("recolorir"):
            _pintar(ds, (dados.get("nomes") or {}).get("chaves") or {}, pronta["recolorir"])
        sintaxe = ds.file_meta.TransferSyntaxUID
        engine.gravar_dicom_em_fluxo(ds, novo, implicit_vr=sintaxe.is_implicit_VR, little_endian=sintaxe.is_little_endian)
        del ds
        _conferir(novo, serie["uid"], esperadas)
        parcial, tamanho = radai_sets.nome_parcial(alvo), os.path.getsize(novo)
        try:
            shutil.copy2(novo, parcial)
            radai_sets.conferir_tamanho(parcial, tamanho)
            if conferir:
                conferir()
            os.replace(parcial, alvo)
        finally:
            if os.path.exists(parcial):
                os.remove(parcial)
        radai_sets.conferir_tamanho(alvo, tamanho)
    if log:
        log("entrega pronta do Watcher: %d estruturas em %s, sem rodar rede" % (len(esperadas), nome))
    return dict(rs=nome, estruturas=esperadas, campos=dict(dados.get("campos") or {}), corrigidas=corrigidas)


def entregar(serie, pronta, marcadores, maquina, log=None, inicio=None):
    """A entrega inteira a partir do que está guardado: reserva, RTSTRUCT, marcador de pronta e acervo.

    Quem chama já tem a trava da série e o sinal de vida. Devolve o que entra em `res` de `_uma_serie`.
    """
    import radai_archive
    import radai_batch as B
    import radai_sets
    import radai_topography
    s, inicio, dados = dict(serie), inicio or time.time(), pronta["dados"]
    e = B.escolha_da_serie(s)
    codigo = str(pronta.get("codigo") or dados.get("codigo") or "oar")
    infixo = (radai_sets.POR_COD.get(codigo) or {}).get("infixo") or ""
    nome = "RS_RadAI_%s%s_%s.dcm" % (infixo, radai_sets.data_do_nome(s), s.get("curto") or str(s["uid"])[-8:])
    velhos = radai_topography.entregas_a_substituir(B._rs_da_serie(s["pasta"], s["uid"]))
    lado, entregou, reservada = None, False, False
    try:
        if s.get("substituir") is True:
            lado = B._afastar_o_done(marcadores, s["pasta"], s["uid"], maquina)
        pode, reservada, porque = B.reservar_a_entrega(marcadores, s["pasta"], s["uid"], log)
        if not pode:
            raise B.PrimeiraEntregaValeu(porque)
        dono = (marcadores or {}).get("conferir_dono_entrega") if reservada else None
        recibo = publicar(s, pronta, s["pasta"], nome, log=log, protocolo=B.protocolo_proprio_da_escolha(e), conferir=dono and (lambda: dono(s["pasta"], s["uid"])))
        entregou = True
        for velho in velhos:
            if velho != nome:
                try:
                    os.remove(os.path.join(s["pasta"], velho))
                except OSError as erro:
                    if log:
                        log("nao consegui apagar a entrega anterior (%s)" % type(erro).__name__)
        campos, segundos = recibo["campos"], int(time.time() - inicio)
        tasks = list(campos.get("tasks") or campos.get("tasks_da_serie") or ())
        B._marcar_done(s, marcadores, maquina, nome, sorted(recibo["estruturas"]),
                       campos.get("cortes") or s.get("cortes") or 0, tasks, segundos, log,
                       tasks_ok=campos.get("tasks_ok"), tasks_falharam=campos.get("tasks_falharam"), modo=e["modo"],
                       campos=dict({k: v for k, v in campos.items() if k not in _DA_VEZ and k != "tasks_falharam"},
                                   entrega_pronta=True, **({"corrigidas": recibo["corrigidas"]} if recibo["corrigidas"] else {})))
        try:
            radai_archive.registrar_serie(uid=s["uid"], pasta=s["pasta"], rs=nome, date=s.get("date", ""), pid=s.get("pid", ""),
                                          estruturas=len(recibo["estruturas"]), modalidade=e["modalidade"], esforco=e["esforco"],
                                          secs=segundos, maquina=maquina, ver="lote " + B.VERSAO_LOTE)
        except Exception as erro:
            if log:
                log("nao anotei a serie no acervo (%s) — o RTSTRUCT esta gravado" % type(erro).__name__)
    finally:
        B._devolver_o_done(marcadores, s["pasta"], s["uid"], lado, entregou, log)
        if reservada:
            B._soltar_a_entrega(marcadores, s["pasta"], s["uid"])
    return dict(rs=nome, estruturas=len(recibo["estruturas"]), conjuntos=[codigo], lados=list(dados.get("lados") or ()),
                faltou=[dict(f) for f in dados.get("faltou") or () if isinstance(f, dict)], aviso_pronto=AVISO,
                **({"corrigidas": recibo["corrigidas"]} if recibo["corrigidas"] else {}))




def tarefas_guardadas(pasta, uid):
    """Os nomes das tarefas que já têm mapa guardado ao lado da série."""
    import radai_guarda
    fora, raiz = set(), os.path.join(radai_guarda.base(pasta, uid), "redes")
    try:
        nomes = os.listdir(raiz)
    except OSError:
        return fora
    for nome in nomes:
        try:
            with open(os.path.join(raiz, nome, "meta.json"), encoding="utf-8") as f:
                meta = json.load(f)
            fora.add(str(meta.get("tarefa") or meta.get("task") or ""))
        except (OSError, ValueError, AttributeError):
            continue
    return fora - {""}


def previa(series):
    """Por série da lista do Rodar agora: {uid: {"rodada", "prontas", "editadas", "direto", "faltam"}}."""
    import radai_batch
    import radai_guarda
    fora = {}
    for s in series or ():
        uid, pasta = str(s.get("uid") or ""), s.get("pasta")
        if not uid:
            continue
        item = dict(rodada=0, prontas=[], editadas=0, direto=False)
        try:
            tarefas = list(radai_batch.tasks_previstas(s))
        except Exception:
            tarefas = []
        try:
            if pasta and not s.get("zip") and not s.get("do_zero"):
                resumo = radai_guarda.resumo(pasta, uid) or {}
                item.update({k: resumo[k] for k in ("rodada", "prontas", "editadas") if k in resumo})
                item["direto"] = bool(resumo and _uma(s))
                if resumo:
                    guardadas = tarefas_guardadas(pasta, uid)
                    tarefas = [t for t in tarefas if t not in guardadas]
        except Exception as erro:
            print("[entrega pronta] previa ...%s: %s" % (uid[-8:], type(erro).__name__))
        fora[uid] = dict(item, faltam=[] if item["direto"] else tarefas)
    return fora




def identidade(item):
    """Quem é a estrutura dentro do NIfTI: a chave do motor ou, sem ela, o nome."""
    return str(item.get("chave") or item.get("nome") or "")


def quem_e(roi):
    """A identidade da estrutura da sessão, com o nome que ela tem agora."""
    return str(roi.get("estudo", {}).get("chave") or roi["name"])


def _medir_de_novo(sessao):
    import radai_guarda
    try:
        radai_guarda.medir_de_novo(str(sessao.folder), sessao.geo["uid"])
    except Exception as erro:
        print("[entrega pronta] a lista do Watcher ficou com os números de antes (%s)" % type(erro).__name__)


def _levar_ao_estudo(sessao, estagio, numeros, chaves):
    """Soma ao NIfTI da série as estruturas `numeros` da sessão, marcadas como editadas."""
    import radai_estudo_formato as F
    import radai_estudo_modos as modos
    anterior = F.abrir(sessao.folder, sessao.geo["uid"], sessao.geo)
    antigas = {i: identidade(sessao.rois[i]["estudo"]) for i in numeros if "estudo" in sessao.rois[i]}
    novas = {i: quem_e(sessao.rois[i]) for i in numeros}
    vazias = [i for i in numeros if i in sessao.dirty and not sessao.mask(i).any()]
    cheias = [i for i in numeros if i not in vazias]
    do_codigo = {i for i in cheias if sessao.is_from_code(i)}
    tirar = {antigas[i] for i in vazias if i in antigas} | {antigas[i] for i in cheias if i in antigas and antigas[i] != novas[i]}
    # GUARDA: a editada só dá lugar a outra edição; a que voltou ao desenho do código sai antes e entra sem a marca.
    tirar |= {antigas[i] for i in do_codigo if i in antigas}
    if not cheias and not tirar:
        return anterior
    fontes = []
    if cheias:
        rt = sessao.compor(estagio, cheias)
        fontes = [dict(rt=str(rt), chaves={chaves[i]: sessao.rois[i]["name"] for i in cheias if chaves.get(i)},
                       origem={chaves[i]: "Click AI Studio" for i in cheias if chaves.get(i)})]
    todas = [e["chave"] for e in anterior.estruturas if e["chave"]] + [c for c in chaves.values() if c]
    F.gravar(sessao.folder, sessao.geo["uid"], fontes, anterior.texto["modos"] or modos.modos_do_caso(todas),
             regioes=anterior.texto["regioes"], manter="tudo", trocar=True, 
             editadas=[sessao.rois[i]["name"] for i in cheias if i not in do_codigo],
             tirar=sorted(tirar), tps=anterior.texto["tps"], versao="Click AI Studio", malhas=False)
    _medir_de_novo(sessao)
    return F.abrir(sessao.folder, sessao.geo["uid"], sessao.geo)


def salvar_da_sessao(sessao, rois=None):
    """Grava no NIfTI o que foi editado na sessão e o RTSTRUCT das estruturas pedidas. Devolve o recibo de `save`."""
    import engine
    import radai_contour_edit as core
    import radai_estudo_export
    import radai_estudo_formato as F
    pedidas = sorted(sessao.rois) if rois is None else [int(r) for r in rois]
    if not pedidas or len(set(pedidas)) != len(pedidas) or any(i not in sessao.rois for i in pedidas):
        core.fail("NO_SELECTION", "Deixe à vista pelo menos uma estrutura para gravar.")
    # GUARDA: o que já foi ao NIfTI vai de novo. Desfazer depois de gravar tira a marca de mudada, e a versão antiga não voltaria.
    mudadas = sorted((sessao.dirty | sessao.renamed | sessao.recolored | sessao.in_study) & set(sessao.rois))
    sessao._verify_sources()
    try:
        with tempfile.TemporaryDirectory(prefix="radai_edit_writer_") as estagio:
            chaves = {i: str(sessao.rois[i]["estudo"].get("chave") or "") for i in mudadas if "estudo" in sessao.rois[i]}
            if mudadas:
                sessao.trocar_estudo(_levar_ao_estudo(sessao, estagio, mudadas, chaves))
                sessao.in_study |= set(mudadas)
            elif F._atual(F.base(sessao.folder, sessao.geo["uid"]))["conjunto"] != sessao.estudo.conjunto:
                sessao.trocar_estudo(F.abrir(sessao.folder, sessao.geo["uid"], sessao.geo))
        por_quem = {identidade(e): e for e in sessao.estudo.estruturas}
        itens = [e for e in (por_quem.get(quem_e(sessao.rois[i])) for i in pedidas if i in sessao.rois) if e]
        feito, fora = None, []
        while feito is None:
            if not itens:
                core.fail("EMPTY_RESULT", "Todas as estruturas estão vazias; nenhum RTSTRUCT foi gravado.")
            try:
                feito = radai_estudo_export.exportar(
                    sessao.folder, sessao.geo["uid"], [(e["camada"], e["rotulo"]) for e in itens], conjunto=sessao.estudo.conjunto,
                    rotulo="RADAI_EDIT", prefixo=PREFIXO_DA_EDICAO, juntas=False)
            except engine.EstruturasRecusadas as recusadas:

                nomes = {engine.texto_ascii(str(n)).strip() for n, _motivo in recusadas.estruturas}
                restam = [e for e in itens if engine.texto_ascii(e["nome"]).strip() not in nomes]
                if len(restam) == len(itens):
                    raise
                fora += [e["nome"] for e in itens if e not in restam]
                itens = restam
    except F.Recusa as recusa:
        raise core.study_error(recusa, sessao.folder) from recusa
    destino = sessao.folder / feito["arquivo"]
    return dict(sessao.recibo(destino, len(feito["estruturas"]), rois=True), left_out=fora)


def levar_do_rtstruct(sessao, caminho, mudadas):
    """Depois de gravar uma edição aberta de um RTSTRUCT, leva as estruturas mudadas ao NIfTI, quando a série tem um."""
    import radai_estudo_formato as F
    if not mudadas or not F.existe(sessao.folder, sessao.geo["uid"]):
        return False
    import pydicom
    import radai_sets
    estudo = F.abrir(sessao.folder, sessao.geo["uid"], sessao.geo)
    por_nome = {e["nome"].strip(): e["chave"] for e in estudo.estruturas if e["chave"]}
    ds = pydicom.dcmread(str(caminho))
    for seq, numero in (("StructureSetROISequence", "ROINumber"), ("ROIContourSequence", "ReferencedROINumber"),
                        ("RTROIObservationsSequence", "ReferencedROINumber")):
        ds[seq].value = pydicom.sequence.Sequence([r for r in ds.get(seq, ()) if int(getattr(r, numero)) in mudadas])
    chaves = {}
    for i in mudadas:
        original = sessao.rois[i].get("original")
        antes = [str(original.get("ROIName", "")) if original is not None else "", sessao.rois[i]["name"],
                 radai_sets.nome_padrao_da_descricao(original.get("ROIDescription", "")) if original is not None else ""]
        chave = next((por_nome[n.strip()] for n in antes if n and n.strip() in por_nome), "")
        if chave and chave not in chaves:
            chaves[chave] = sessao.rois[i]["name"]
    with tempfile.TemporaryDirectory(prefix="radai_edit_estudo_") as estagio:
        parte = os.path.join(estagio, "mudadas.dcm")
        ds.save_as(parte)
        F.gravar(sessao.folder, sessao.geo["uid"], [dict(rt=parte, chaves=chaves, origem=dict.fromkeys(chaves, "Click AI Studio"))],
                 estudo.texto["modos"], regioes=estudo.texto["regioes"], manter="tudo", trocar=True,
                 editadas=[sessao.rois[i]["name"] for i in mudadas], tps=estudo.texto["tps"], versao="Click AI Studio", malhas=False)
    _medir_de_novo(sessao)
    return True
