# -*- coding: utf-8 -*-
"""Enriquecimentos locais, depois de resolver o destino e antes de construir o STUDY."""
import time

GRUPOS_COSTAIS = frozenset(("ribs_left", "ribs_right"))
COSTELAS = GRUPOS_COSTAIS | frozenset(
    "rib_%s_%d" % (lado, numero) for lado in ("left", "right") for numero in range(1, 13)
)

PRV_DA = "prv_da"


def entregar_da(protocolo, tem_coracao, no_protocolo, marcada_na_serie):
    """A lista de um protocolo antigo não trazia a preferência de excluir o PRV_DA."""
    if marcada_na_serie:
        return True
    return (protocolo or {}).get("da_com_coracao") is not False and (tem_coracao or no_protocolo)


def preparar_prv_da(saida, dispositivo, python_exe, enriquecimento, meta, entregar=True):
    import radai_prv_da
    return radai_prv_da.preparar(saida, dispositivo, python_exe, enriquecimento, meta, entregar)




ILHA_COLON_MAX_MM3 = 100.0


def repartir_intestino(engine, reto, colon, delgado, quadris, grade):
    import numpy as np
    from scipy import ndimage
    forma = reto.shape
    compacta = engine.MascaraCompacta.de
    vazio = engine.MascaraCompacta(forma, None, None)
    def preparar(m):
        if m is None:
            return vazio
        r = compacta(m)
        if r.shape != forma:
            raise ValueError("máscaras de pelve em grades diferentes")
        return r

    delgado = preparar(delgado)
    reto = engine._diferenca_compacta(reto, delgado)
    ilhas = vazio
    colon = preparar(colon)
    if grade is not None and colon.any() and reto.any():
        caixa = colon.caixa
        local = colon[caixa]


        encontro = tuple(slice(max(c.start, r.start-1), min(c.stop, r.stop+1))
                         for c, r in zip(caixa, reto.caixa))
        if all(v.start < v.stop for v in encontro):
            margem = tuple(slice(max(0, s.start-1), min(f, s.stop+1))
                           for s, f in zip(encontro, forma))
            interior = tuple(slice(s.start-m.start, s.stop-m.start) for s,m in zip(encontro,margem))
            contato = colon[encontro] & ndimage.binary_dilation(reto[margem])[interior]
            if contato.any():
                rotulos, n = ndimage.label(local, structure=np.ones((3,3,3), bool))
                if n > 1:
                    volumes = np.bincount(rotulos.ravel())
                    pequenos = volumes * grade.volume_voxel_mm3 <= ILHA_COLON_MAX_MM3
                    pequenos[0] = False
                    pequenos[1 + volumes[1:].argmax()] = False

                    for eixo, trecho in enumerate(caixa):
                        if trecho.start == 0:
                            pequenos[np.unique(rotulos.take(0, axis=eixo))] = False
                        if trecho.stop == forma[eixo]:
                            pequenos[np.unique(rotulos.take(-1, axis=eixo))] = False
                    janela = tuple(slice(s.start-c.start, s.stop-c.start) for s,c in zip(encontro,caixa))
                    ids = np.unique(rotulos[janela][contato])
                    ids = ids[pequenos[ids]]
                    if ids.size:
                        partes = engine.MascaraCompacta(forma, caixa, np.isin(rotulos, ids))
                        ilhas = engine._diferenca_compacta(partes, delgado)
                        reto = engine._uniao_compacta((reto, ilhas), forma)
                        colon = engine._diferenca_compacta(colon, ilhas)

    caudal, bilateral = vazio, None
    if grade is not None and all(p is not None for p in quadris):
        eixo, sinal = grade.eixo_sinal("sup")
        lados = []
        for p in quadris:
            p = preparar(p)
            planos = np.zeros(forma[eixo], bool)
            if p.any():
                planos[p.caixa[eixo]] = p[p.caixa].any(axis=tuple(i for i in range(3) if i != eixo))
            lados.append(planos[::sinal])
        comuns = np.flatnonzero(lados[0] & lados[1])
        if comuns.size and not (lados[0][0] or lados[1][0]):
            bilateral = int(comuns[0])
            if reto.any():
                plano = bilateral if sinal > 0 else forma[eixo]-1-bilateral
                local = reto[reto.caixa].copy()
                indices = np.arange(reto.caixa[eixo].start, reto.caixa[eixo].stop)
                np.moveaxis(local,eixo,0)[(indices-plano)*sinal >= 0] = False
                caudal = engine.MascaraCompacta(forma,reto.caixa,local)
                reto = engine._diferenca_compacta(reto, caudal)
                ilhas = engine._diferenca_compacta(ilhas, caudal)
    return reto, colon, ilhas, caudal, bilateral


def aplicar(saida, masks, origem, destinos, regioes, grade, dispositivo, python_exe,
            usar_arcos=True, usar_reto=True, full=False, base_ts=None, marcadas=(), conferir_reto=None):
    import radai_cache_tasks as cache
    engine = saida.engine
    resultado = {"limites": {}, "pelve_jhu": False, "tempos": [], "avisos": [], "detalhes": {}}
    if saida.modalidade != "CT":
        return resultado
    if full:


        usar_arcos = usar_arcos and "moose_ribs" in marcadas
        usar_reto = usar_reto and "jhu_rectum" in marcadas
    arcos = set(destinos) & COSTELAS if usar_arcos else set()
    intestino = {"rectum", "colon", "bag_bowel", "bag_bowel_oar", "anus"}


    planejar = getattr(engine, "plano_de_rotulos", None)
    plano = planejar(destinos, set(masks) | {"rectum"}) if destinos and planejar else set()
    pede_reto = bool(intestino.intersection(set(destinos) | plano))
    pelve = False
    if pede_reto:
        anatomia = set(regioes or ())
        if not anatomia and hasattr(engine, "regioes_no_campo"):
            anatomia = set(engine.regioes_no_campo(masks, grade)[0])
        pelve = "pelve" in anatomia
    if not arcos and not pelve:
        return resultado

    progresso = getattr(saida, "informar_tarefa", lambda *_: None)
    def aviso(texto, falhou=False):
        if falhou:
            resultado.setdefault("falhas", []).append(texto)
        resultado["avisos"].append(texto)
        saida.log("Aviso: " + texto)

    def imagem():
        ref = getattr(saida, "_img_lida", None)
        if ref is None:
            saida.serie_lida()
            ref = getattr(saida, "_img_lida", None)
        if ref is None:
            raise RuntimeError("TC indisponível na grade original")
        return ref

    if arcos:
        progresso("moose_ribs", "running")
        from radai_ribs_posterior import refinar
        inicio = time.monotonic()
        try:
            vetos = {}
            alteradas, dados = refinar(imagem(), base_ts if base_ts is not None else masks, arcos,
                dispositivo=dispositivo, python_exe=python_exe, log=saida.log, vetos=vetos)
            if vetos:
                resultado["vetos_costais"] = vetos
            resultado["detalhes"]["moose_ribs"] = dados
            for k, m in alteradas.items():
                masks[k] = m
                origem[k] = "moose_ribs"
                grupo = "ribs_left" if k.startswith("rib_left_") else "ribs_right"
                origem[grupo] = "moose_ribs"
            falhou = dados["estado"] == "falha"
            progresso("moose_ribs", "failed" if falhou else "completed" if alteradas else "empty")
            if dados["estado"] in ("falha", "ignorado", "parcial"):
                aviso("Arcos costais MOOSE: %s. As porções sem complemento conservam a base TS."
                      % dados["motivo"].rstrip(". "), falhou)
        except cache.ReprocessamentoSemMapa:
            raise
        except Exception as exc:
            progresso("moose_ribs", "failed")
            aviso("Complemento MOOSE indisponível (%s). Mantidas as costelas do TS." % str(exc)[:120], True)
        resultado["tempos"].append(("Arcos costais MOOSE", time.monotonic() - inicio))
    if not pelve:
        return resultado
    resultado["pelve_jhu"] = True
    if "rectum" in masks:
        del masks["rectum"]
    origem.pop("rectum", None)
    if not usar_reto:
        return resultado
    progresso("jhu_rectum", "running")
    inicio = time.monotonic()
    from radai_rectum_jhu import SemLocalizacao
    try:
        from radai_rectum_jhu import segmentar
        ref = imagem()
        auxiliares = {}
        opcoes = {}
        if ("seminal_vesicles" in destinos and origem.get("seminal_vesicles") in ("cads_556_prostate", "cads")
                and "seminal_vesicles" in masks and "prostate" in masks):
            opcoes["auxiliares"] = auxiliares
        mask, detalhes = segmentar(ref, dispositivo=dispositivo, python_exe=python_exe, log=saida.log,
                                   base_ts=base_ts, **opcoes)
        if tuple(mask.shape) != tuple(reversed(ref.GetSize())):
            raise ValueError("reto incompatível com a grade da TC")
        if not mask.any():
            raise SemLocalizacao("A rede não produziu contorno de reto neste campo.")


        def base(chave):
            if base_ts is not None and chave in base_ts:
                return base_ts.compacta(chave) if hasattr(base_ts, "compacta") else base_ts[chave]
            return masks.get(chave)

        if grade is not None:
            import radai_reto_limite
            pedido = conferir_reto or {}
            mask, conferido = radai_reto_limite.conferir(
                mask, base, grade, cortar=not pedido.get("tumor"), utero=pedido.get("utero"))
            mask = radai_reto_limite.liso(mask, base, grade, pedido.get("utero"))
            nota = conferido.pop("aviso", None)
            if nota:
                aviso(nota)
                resultado["observacoes"] = {"rectum": nota}
            detalhes = dict(detalhes, **conferido)
        reto = engine.MascaraCompacta.de(mask)
        del mask
        colon = base("colon")
        delgado = base("small_intestine")
        if delgado is None:
            delgado = base("small_bowel")
        reto, grosso, ilhas, anal, marco = repartir_intestino(
            engine, reto, colon, delgado, (base("hip_left"), base("hip_right")), grade)
        limites = {"rectum": reto}
        if colon is not None:
            limites["colon"] = grosso
            origem["colon"] = "ts_jhu_colon"
        masks.update(limites)
        origem["rectum"] = "jhu_rectum"
        resultado["limites"] = limites
        resultado["sobreposicao_reto_jhu"] = ilhas
        resultado["pelve_terminal"] = {"anal": anal, "bilateral": marco,
                                        "interface": engine._intersecao_compacta(grosso, reto),
                                        "entregar_anus": "anus" in set(destinos) | plano}
        detalhes.update({"ilha_colon_vx": int(ilhas.sum()), "transferido_anus_vx": int(anal.sum()),
                         "ultimo_isquio_bilateral_canonico": marco})
        if marco is None:
            aviso("Limite inferior bilateral do reto indeterminado no campo; mantido o limite da rede.")
        saida.log("Junção pélvica: %d voxels das ilhas para o reto, %d do reto para o ânus." %
                  (int(ilhas.sum()), int(anal.sum())))
        resultado.update(auxiliares)
        resultado["detalhes"]["jhu_rectum"] = detalhes
        progresso("jhu_rectum", "completed")
    except SemLocalizacao as exc:
        progresso("jhu_rectum", "empty")
        aviso(str(exc))
    except (cache.ReprocessamentoSemMapa, MemoryError):
        raise
    except Exception as exc:
        progresso("jhu_rectum", "failed")
        aviso("Reto Johns Hopkins indisponível (%s). O reto não foi derivado do cólon." % str(exc)[:120], True)
    resultado["tempos"].append(("Reto Johns Hopkins", time.monotonic() - inicio))
    return resultado

