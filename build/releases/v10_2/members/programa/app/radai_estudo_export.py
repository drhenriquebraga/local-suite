# -*- coding: utf-8 -*-
"""Exportar RTSTRUCT do Estudo Anatômico: as estruturas escolhidas, com o traço do estudo, num arquivo novo ao lado da série.

O arquivo é rascunho não aprovado. Ele não conta como entrega: nada é apagado, marcado como concluído nem enviado ao TPS.
"""
import os
import secrets
import shutil
import time

import numpy as np

import radai_estudo_formato as F

PRV = {"heart": "prv_da"}
APAGADA = "a máscara foi apagada em outro programa"
SEM_CONTORNO = "sem contorno"
ALTERADA = "Local Suite / mascara alterada em outro programa"


def _pacote(aneis):
    """O traço no formato que o motor recebe em `aneis_prontos`."""
    return dict(z=np.array([z for z, _ in aneis], np.int32), fim=np.cumsum([len(q) for _, q in aneis]),
                area=np.zeros(len(aneis)), xy=np.concatenate([q for _, q in aneis]))


def _escolher(estudo, escolhidas, juntas=True):
    """Os itens da tabela pedidos, na ordem das chaves. Com `juntas`, a PRV do coração vai com ele."""
    pedidas = {(int(c), int(r)) for c, r in escolhidas}
    itens = [e for e in estudo.estruturas if (e["camada"], e["rotulo"]) in pedidas]
    if len(itens) != len(pedidas):
        raise F.Recusa("TROCADO", "estrutura fora da tabela")
    if not itens:
        raise ValueError("Escolha uma estrutura.")
    juntas = {PRV.get(e["chave"]) for e in itens} - {None} if juntas else ()
    itens += [e for e in estudo.estruturas if e["chave"] in juntas and e not in itens]
    return sorted(itens, key=lambda e: (e["chave"] or e["nome"], e["camada"], e["rotulo"]))


def _conferir_arquivo(caminho, geo, nomes):
    """Relê o RTSTRUCT gravado: as estruturas pedidas, nenhuma a mais, todas com contorno nos cortes desta série."""
    import pydicom
    import engine
    ds = pydicom.dcmread(str(caminho))
    series = [str(s.SeriesInstanceUID) for q in ds.get("ReferencedFrameOfReferenceSequence", ())
              for e in q.get("RTReferencedStudySequence", ()) for s in e.get("RTReferencedSeriesSequence", ())]
    cortes = {str(h.SOPInstanceUID) for h in geo["headers"]}
    contornos = {int(c.ReferencedROINumber): c.get("ContourSequence") or () for c in ds.get("ROIContourSequence", ())}
    lidas = {str(r.ROIName): contornos.get(int(r.ROINumber), ()) for r in ds.get("StructureSetROISequence", ())}
    faltam = [(n, SEM_CONTORNO) for n in nomes if not any(int(c.NumberOfContourPoints) >= 3 for c in lidas.get(n, ()))]
    if faltam:
        raise engine.EstruturasRecusadas(faltam)
    if series != [geo["uid"]] or set(lidas) != set(nomes) or len(ds.StructureSetROISequence) != len(nomes) or any(
            str(i.ReferencedSOPInstanceUID) not in cortes for a in lidas.values() for c in a for i in c.ContourImageSequence):
        raise ValueError("O RTSTRUCT gerado não confere com o pedido. Nada foi gravado.")


def _nome(prefixo, quando, uid):
    import radai_sets
    if prefixo:
        return "%s%s_%s.dcm" % (prefixo, time.strftime("%Y%m%d_%H%M%S", time.localtime(quando)), secrets.token_hex(4))
    return "RS_RadAI_%s%s_%s.dcm" % (radai_sets.INFIXO_DO_ESTUDO, time.strftime("%Y%m%d-%H%M%S", time.localtime(quando)), uid[-8:])


def _publicar(rt, pasta, uid, prefixo=""):
    import radai_sets
    from radai_bridge_entrada import no_disco
    quando = time.time()
    while True:
        nome = _nome(prefixo, quando, uid)
        alvo = os.path.join(no_disco(os.path.abspath(str(pasta))), nome)
        parcial = radai_sets.nome_parcial(alvo)
        try:
            with open(rt, "rb") as f:
                F._escrever(parcial, f.read())
            radai_sets.conferir_tamanho(parcial, os.path.getsize(rt))
            # GUARDA: no Windows, os.rename recusa o nome que já existe; os.replace apagaria a exportação anterior.
            F._insistir(os.rename, parcial, alvo)
            return nome
        except FileExistsError:
            quando += 1
        finally:
            if os.path.exists(parcial):
                os.remove(parcial)


def exportar(pasta, uid, escolhidas, conjunto="", log=None, conferir=None, rotulo="", prefixo="", juntas=True):
    """Grava `escolhidas`, [(camada, rotulo)], num RTSTRUCT novo na pasta da série.

    `conjunto` é o que a tela abriu; se o estudo foi refeito depois, recusa. `conferir` é chamada entre as etapas e cancela
    levantando exceção. `rotulo` e `prefixo` trocam o StructureSetLabel e o começo do nome do arquivo. Levanta engine.EstruturasRecusadas com os nomes e os motivos, Recusa, EditError, ValueError ou OSError;
    em todos os casos nada fica gravado.
    """
    import engine
    import radai_sets
    log, conferir, inicio = log or (lambda _t: None), conferir or (lambda: None), time.time()
    F._recusar_destino(pasta)
    estudo = F.abrir(pasta, uid)
    if conjunto and conjunto != estudo.conjunto:
        raise F.Recusa("TROCADO")
    itens = _escolher(estudo, escolhidas, juntas)
    # GUARDA: o motor grava o nome em ASCII; dois nomes que só diferem no acento virariam um.
    nomes = [engine.texto_ascii(e["nome"]).strip() for e in itens]
    repetidas = [(e["nome"], "nome repetido: %s" % (e["chave"] or e["nome"])) for e, n in zip(itens, nomes) if nomes.count(n) > 1]
    if repetidas:
        raise engine.EstruturasRecusadas(repetidas)
    vazia = engine.MascaraCompacta(F._forma(estudo.geo), None, None)
    masks, aneis, textos, recusadas = dict.fromkeys(nomes), {}, {}, []
    por_camada = {}
    for e, n in zip(itens, nomes):
        por_camada.setdefault(e["camada"], {})[e["rotulo"]] = n
    for c, quais in sorted(por_camada.items()):
        conferir()
        camada = estudo.ler(c)
        for e in camada.estruturas:
            n = quais.get(e["rotulo"])
            if n is None:
                continue
            textos[n] = {k: e[k] for k in ("descricao", "descricao_roi", "tipo_rt")}
            masks[n] = vazia
            if e["alterada"]:
                masks[n], textos[n]["descricao"] = camada.mascara(e), ALTERADA
                if e["caixa"] is None:
                    recusadas.append((n, APAGADA))
            elif e["traco"][1]:
                aneis[n] = _pacote(camada.aneis(e))
            else:
                recusadas.append((n, SEM_CONTORNO))
        del camada
    if recusadas:
        raise engine.EstruturasRecusadas(recusadas)
    conferir()
    cortes = estudo.geo["headers"]
    rt, _gravadas = engine.build_rtstruct(
        str(pasta), masks, rotulo=rotulo or radai_sets.ROTULO_DO_ESTUDO, modalidade=estudo.texto["modalidade"], suavizar_mm=0, derivar=False,
        descontar=False, nomes_por_roi={n: n for n in nomes}, cores_por_roi={n: e["cor"] for e, n in zip(itens, nomes)},
        observacoes={n: e["observacao"] for e, n in zip(itens, nomes)}, aneis_prontos=aneis, aneis_literais=True, textos_por_roi=textos,
        # GUARDA: o corte do traço é contado na ordem destes cabeçalhos; relidos pelo motor, eles poderiam vir na ordem inversa.
        cabecalhos_rt=dict(imagens=cortes, meio=(0., cortes[len(cortes) // 2], None)), log=log)
    try:
        conferir()
        _conferir_arquivo(rt, estudo.geo, nomes)
        conferir()
        arquivo = _publicar(rt, pasta, str(uid), prefixo)
    finally:
        shutil.rmtree(os.path.dirname(rt), ignore_errors=True)
    log("Estudo exportado em RTSTRUCT: %d estruturas." % len(nomes))
    return dict(arquivo=arquivo, estruturas=nomes, alteradas=[n for n in nomes if n not in aneis], secs=round(time.time() - inicio, 1))
