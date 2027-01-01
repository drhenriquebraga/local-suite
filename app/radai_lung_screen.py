import json
import os
import secrets
import threading
import time

import radai_lung as L

_TRAVA = threading.RLock()
_SELECAO = {}
_ESTADO = {"ativo": False, "mensagem": ""}
GUARDAR_S = 1800
_FIM = threading.Event()


def _estado(**valores):
    with _TRAVA:
        _ESTADO.update(valores)
        return dict(_ESTADO)


def _trabalho(tipo, selecao, cfg):
    import radai_queue_state as fila
    ultimo_passo = None
    def registrar(texto):
        nonlocal ultimo_passo
        if ultimo_passo != texto and callable(cfg.get("log")):
            cfg["log"]("[Pulmão] " + texto)
            ultimo_passo = texto

    def avancar(molde, *valores):
        texto = molde % valores if valores else molde
        _estado(mensagem=texto, mensagem_molde=molde, mensagem_valores=list(valores))
        registrar(texto)

    try:
        registrar({"uma": "Contorno de nódulo aguardando na fila.", "4d": "4D CT aguardando na fila.",
                   "exportar": "Gravação do ITV aguardando na fila."}[tipo])
        if not fila.esperar_a_vez(L.DONO, parar=_FIM.is_set):
            avancar("Execução encerrada.")
            return
        try:
            if tipo == "uma":
                avancar("Processando a série de tórax.")
                serie = selecao["series"][0]
                if selecao["protocolo"] == "nodulos":
                    tem = L.rodar_nodulos(serie, cfg)
                    mensagem = ("RTSTRUCT de nódulos gravado ao lado da série." if tem
                                else "A tarefa terminou sem produzir contornos de nódulos.")
                else:
                    assinatura = L._inspecionar(serie)[2]
                    tem = L.processar_com_protocolo(serie, cfg, selecao["protocolo"],
                                                    selecao["esforco"], assinatura)
                    mensagem = ("STUDY gravado com anatomia e nódulos." if tem else
                                "STUDY gravado com anatomia. Nenhum nódulo gerou contorno.")
                _estado(feitas=1, achados=int(tem))
                avancar(mensagem)
            elif tipo == "4d":
                feitas = []
                def ao_terminar(s, fase):
                    selecao["resultado"].receber(s["_lung_id"], fase)
                    feitas.append(fase["estado"])
                    _estado(feitas=len(feitas), achados=feitas.count("positivo"), falhas=feitas.count("falha"),
                            revisao=selecao["resultado"].revisao)
                inteiro = L.rodar_4d(selecao["series"], selecao["sbrt"], dict(cfg, refazer=selecao["refazer"]), _FIM, avancar, ao_terminar,
                                     selecao["adicionais"], protocolo=selecao["protocolo"], esforco=selecao["esforco"])
                fim = ("Busca cancelada. As fases que terminaram ficaram na lista." if not inteiro else
                       "Busca terminada, com falha em parte das fases. O motivo está em Séries do exame." if "falha" in feitas else
                       "Busca terminada. Nenhum nódulo gerou contorno. Isso não exclui nódulo: confira as imagens." if "positivo" not in feitas else
                       "Busca terminada. Confira cada nódulo antes de montar o ITV.")
                avancar(fim)
            elif tipo == "exportar":
                avancar("Gravando o ITV na série de referência.")
                caminho = L.exportar(*selecao["entrega"][:3], cfg, *selecao["entrega"][3:])
                selecao["resultado"].gravada = selecao["revisao"]
                # GUARDA: o caminho pode ter o nome do paciente. Ele vai para a tela, nunca para a mensagem, que entra no registro.
                _estado(gravado={"ficha": selecao["ficha"], "arquivo": os.path.basename(caminho or ""), "pasta": os.path.dirname(caminho or "")})
                avancar("ITV gravado. É rascunho para revisão médica.")
        finally:
            fila.soltar_a_vez(L.DONO)
    except Exception as e:
        L.registrar_erro(e, cfg)
        registrar("O processamento falhou.")
        _estado(**_erro(e), mensagem="Não foi possível concluir.", mensagem_molde="", mensagem_valores=[])
    finally:
        with _TRAVA:
            if _SELECAO:
                _SELECAO["ate"] = time.monotonic() + GUARDAR_S
        _estado(ativo=False, parando=False)


def _erro(e):
    """A frase pronta e, à parte, o molde e os valores: a tela traduz o molde."""
    dito = L.explicar(e)
    return {"erro": str(dito), "erro_molde": dito.molde, "erro_valores": dito.valores}


def _origem_ok(request):
    return request.headers.get("origin") == "%s://%s" % (request.url.scheme, request.url.netloc)


def _seletor_de_series(quatro):
    import radai_tabela_acervo
    import radai_ui

    cartao = radai_ui.cartao_de_serie(
        "lung_cartao", "lung_escolha", "Escolher o exame 4D" if quatro else "Escolher a série",
        chave_modulo="autocontorno" if quatro else "lung")
    ajuda = radai_ui.ajuda(
        "Se o exame estiver numa pasta protegida, abra uma cópia numa pasta de trabalho.",
        direita=True,
    )
    lista = ('<p class="lung-aba"><span data-radai-frase>São os exames que a suíte já contornou neste computador.</span>'
             + (' <span data-radai-frase>Escolha uma fase e a suíte traz as outras do mesmo exame. Exame novo se abre em Aponte uma pasta.</span>' if quatro else '')
             + '</p>' + radai_tabela_acervo.html("lung_acervo"))
    pasta = ('<p class="lung-aba"><span data-radai-frase>%s</span>%s</p><input id="pasta" type="hidden">' % ((
        "Abra a pasta que reúne as fases do 4D. A média e a série completa podem estar junto."
        if quatro else "Ao apontar uma pasta, escolha a série axial de TC na lista."),
        " <span data-radai-frase>Um exame novo ou um que já tenha o nódulo contornado: os dois servem.</span>" if quatro else ""))
    abas = radai_ui.abas_de_serie("lung_origem", [
        ("acervo", "Exames deste computador", lista),
        ("pasta", "Aponte uma pasta", pasta),
    ], padrao="pasta" if quatro else "acervo")
    popup = radai_ui.popup_de_serie(
        "lung_escolha",
        '<div class="lung-ajuda">%s</div>%s'
        '<p id="lung_escolha_msg" role="status" aria-live="polite"></p>' % (ajuda, abas),
        titulo="Escolher o exame 4D" if quatro else radai_ui.TITULO_DO_POPUP_DE_SERIE, sozinho=True,
    )
    return cartao, popup + radai_ui.formulario_carregar_imagens("lung_add", dias="0", titulo="Lendo a pasta do exame")


def montar(app, opcoes=None):
    from fastapi import Request
    from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
    from starlette.concurrency import run_in_threadpool

    cfg = dict(opcoes or {})

    def tela(tipo):
        import radai_menu
        import radai_ui
        import radai_review
        import radai_lung_4d_ui as ui4d
        quatro = tipo == "4d"
        titulo = "4D CT &amp; ITV" if quatro else "Contorno de Nódulo Pulmonar"
        cartao, popup = _seletor_de_series(quatro)
        html = PAGINA.replace("@CSS@", ui4d.CSS if quatro else "").replace("@CORPO@", ui4d.HTML if quatro else CORPO)
        html = html.replace("@JS@", ui4d.JS if quatro else JS).replace("@INTRO@", json.dumps(
            "Abra um exame novo, ainda sem contorno, ou um que já tenha o nódulo contornado. A suíte reconhece as fases e põe em ordem. O ITV é rascunho para revisão médica."
            if quatro else "Selecione uma TC. Inclua um protocolo de tórax para gravar os nódulos e a anatomia no mesmo STUDY.", ensure_ascii=False))
        html = html.replace("@TITULO@", titulo).replace("@MODO@", tipo)
        from radai_fast_ui import page as pagina_com_esforco
        from radai_velocidade_tc import esforco_atual
        html = html.replace("@ESFORCO@", esforco_atual())
        html = html.replace("@AVISO@", radai_review.FRASE_DA_FRONTEIRA)
        html = html.replace("@CARTAO@", cartao).replace("@POPUP@", popup)
        html = html.replace("@CABECA@", radai_ui.cabeca_de_funcao(
            radai_ui.icone("pulmoes"), "4D CT & ITV" if quatro else "Contorno de Nódulo Pulmonar",
            "Veja o nódulo se mexer com a respiração, contorne-o em cada fase e monte o ITV." if quatro
            else "Escolha as séries e confira os resultados antes de exportar.",
            chave_modulo="autocontorno" if quatro else "lung"))
        return radai_menu.aplicar(
            radai_ui.com_portao(pagina_com_esforco(html, caso=True)), "lung_4d" if quatro else "lung_nodulos")

    @app.get("/lung/nodulos")
    def _tela_nodulos():
        # GUARDA: endereço antigo, que atalhos e favoritos ainda usam.
        return RedirectResponse("/lote?achados=" + L.TASK, status_code=303)

    @app.get("/lung/4d", response_class=HTMLResponse)
    @app.get("/contourlab/4d", response_class=HTMLResponse)
    def _tela_4d():
        return tela("4d")

    @app.get("/api/lung/estado")
    def _ver():
        return _estado()

    @app.get("/api/lung/4d/imagem")
    def _imagem(ficha: str, serie: str, plano: str, mm: float, lado: int = 512):
        try:
            aberta = _selecao(ficha)
            cine = aberta["cines"].get((aberta["ids"].get(serie) or {}).get("_lung_grupo"))
            if cine is None:
                raise L.Explicado(NAO_ABERTA)
            a, onde = cine.imagem(serie, plano, mm, lado)
        except Exception as e:
            L.registrar_erro(e, cfg)
            return JSONResponse(_erro(e), status_code=404)
        return Response(a.tobytes(), media_type="application/octet-stream", headers={
            "Cache-Control": "no-store", "X-Forma": "%d,%d" % a.shape, "X-Posicao-Mm": "" if onde is None else "%.2f" % onde})

    @app.get("/api/lung/4d/nodulos")
    def _nodulos(ficha: str, grupo: int):
        try:
            return JSONResponse(_resultado(ficha, grupo).resumo(), headers={"Cache-Control": "no-store"})
        except Exception as e:
            return JSONResponse(_erro(e), status_code=404)

    @app.get("/api/lung/4d/malhas")
    def _malhas(ficha: str, grupo: int, fase: str = None, itv: str = None):
        try:
            return JSONResponse({"malhas": _resultado(ficha, grupo).malhas(fase, itv)}, headers={"Cache-Control": "no-store"})
        except Exception as e:
            L.registrar_erro(e, cfg)
            return JSONResponse(_erro(e), status_code=404)

    @app.post("/api/lung/acao")
    async def _acao(request: Request):
        if not _origem_ok(request):
            return JSONResponse({"erro": "Pedido fora da tela local."}, status_code=403)
        try:
            d = await request.json()
            if not isinstance(d, dict):
                raise ValueError("Pedido inválido.")
            if d.get("acao") == "carregar":
                import radai_consulta_isolada
                import radai_thumbnail
                dados = {"pedido": d, "cfg": {"min_cortes": cfg.get("min_cortes", 20)}}
                if "bilhete" in d:
                    pasta, uid = radai_thumbnail.resolver(d["bilhete"])
                    if not pasta or not uid:
                        raise L.Explicado("Este exame não está mais na lista deste computador. Escolha outro ou aponte a pasta dele.")
                    dados["referencia"] = (pasta, uid)
                series = await radai_consulta_isolada.ler(request, "lung_series", dados, prazo=300)
                if await request.is_disconnected():
                    return JSONResponse({}, status_code=499)
                return _acao_local(d, cfg, series)
            return await run_in_threadpool(_acao_local, d, cfg)
        except ConnectionAbortedError:
            return JSONResponse({}, status_code=499)
        except Exception as e:
            L.registrar_erro(e, cfg)
            return JSONResponse(_erro(e), status_code=400)


def _series_da_escolha(d, cfg):
    pasta, series = _achar_series(d, cfg)
    if d.get("modo") == "4d" and series:
        contornos = L.contornos_do_estudo(series, d.get("raiz") or pasta)
        for s in series:
            s["contornos"] = contornos.get(s["uid"], [])
    return pasta, series


def _achar_series(d, cfg):
    if isinstance(d.get('series'), list):
        series = L.resolver_series(d['series'], cfg)
        return (series[0]['pasta'] if series else ''), series
    bilhete = d.get("bilhete")
    if bilhete is None:
        pasta = L.pasta_valida(d.get("pasta"), cfg)
        return pasta, L.varrer(pasta, cfg)

    import radai_tabela_acervo

    if not isinstance(bilhete, str) or not bilhete or len(bilhete) > 200:
        raise L.Explicado("Este exame não está mais na lista deste computador. Escolha outro ou aponte a pasta dele.")
    pasta, uid = radai_tabela_acervo.resolver(bilhete)
    if not pasta or not uid:
        raise L.Explicado("Este exame não está mais na lista deste computador. Escolha outro ou aponte a pasta dele.")
    try:
        pasta = L.pasta_valida(pasta, cfg)
    except ValueError as e:
        raise L.Explicado("A pasta deste exame não está acessível ou é protegida. "
                          "Em Aponte uma pasta, abra uma cópia dele numa pasta de trabalho.") from e
    series = L.varrer(pasta, cfg)
    escolhida = next((s for s in series if s["uid"] == uid), None)
    if escolhida is None:
        raise L.Explicado("A TC não está mais na pasta em que a suíte a viu. Em Aponte uma pasta, abra a pasta atual dela.")
    if d.get("modo") != "4d":
        return pasta, [escolhida]

    grupo = escolhida.get("pid"), escolhida.get("estudo")
    if not all(grupo):
        raise L.Explicado("Falta nesta série o ID do paciente, o estudo ou a referência espacial. Exporte a série de novo do tomógrafo.")
    fases = [s for s in series if (s.get("pid"), s.get("estudo")) == grupo]
    if sum(s.get("fase_respiratoria") is not None for s in fases) < 2:
        vistas = {s["uid"] for s in fases}
        fases += [s for s in L.fases_vizinhas(escolhida, cfg)
                  if (s.get("pid"), s.get("estudo")) == grupo and s["uid"] not in vistas]
    if len(fases) < 2:
        raise L.Explicado("Só esta série do exame foi achada. Em Aponte uma pasta, abra a pasta que reúne as fases do 4D.")
    return pasta, fases


def _soltar_selecao():
    for cine in (_SELECAO.get("cines") or {}).values():
        if cine:
            cine.fechar()
    _SELECAO.clear()


def _cine_do_estudo(series):
    """O cine junta as séries no lugar do paciente: as fases, também as que têm vão, e as que dividem a referência espacial com elas."""
    import radai_lung_cine
    fases = [s for s in series if s["no_cine"]]
    if len(fases) < 2:
        return None
    referencias = {s["referencial"] for s in fases}
    return radai_lung_cine.Cine([s for s in series if s["no_cine"] or s.get("papel") != "fase" and s.get("referencial") in referencias])


NAO_ABERTA = "Esta série mudou ou não está mais aberta. Abra a pasta de novo."


def _selecao(ficha):
    with _TRAVA:
        if not _SELECAO or ficha != _SELECAO["ficha"]:
            raise L.Explicado(NAO_ABERTA)
        _SELECAO["ate"] = time.monotonic() + GUARDAR_S
        return _SELECAO


def _vale_guardar():
    """Há busca em curso, fase já procurada ou trabalho por gravar no exame aberto."""
    return bool(_SELECAO) and (_ESTADO["ativo"] or time.monotonic() <= _SELECAO["ate"] and any(
        r.fases for r in (_SELECAO.get("resultados") or {}).values()))


def _resultado(ficha, grupo):
    with _TRAVA:
        r = _selecao(ficha)["resultados"].get(grupo)
    if r is None:
        raise L.Explicado(NAO_ABERTA)
    return r


def _contornos_prontos(resultado, series, outras, escolhas):
    """O ponto de partida é o nódulo que a pessoa já contornou: nas fases ele entra; nas outras séries empresta o nome."""
    def ler(s):
        qual, contornos = escolhas.get(s["_lung_id"]), s.get("contornos") or ()
        if qual is not None and not (type(qual) is int and 0 <= qual < len(contornos)):
            raise ValueError("Escolha de contorno inválida.")
        return L.nodulos_contornados(s, qual) if L.contornos_do_nodulo(s, qual) else []

    for s in series:
        pecas = ler(s)
        if pecas:
            resultado.receber(s["_lung_id"], {"estado": "contorno", "motivo": None, "pecas": pecas, "pulmoes": None})
    for s in outras:
        if s.get("regular") and L.contornos_do_nodulo(s) and s["referencial"] == series[0]["referencial"]:
            resultado.vizinhos(ler(s))


def _das_fases(series):
    """As fases do estudo para a soma, também as que têm defeito. Reconstrução repetida da mesma fase não conta duas vezes."""
    import radai_lung_4d
    escolhidas = {}
    for s in series:
        if s["fase_respiratoria"] is not None:
            k = radai_lung_4d.momento(s)
            if k not in escolhidas or s["no_cine"] and not escolhidas[k]["no_cine"]:
                escolhidas[k] = s
    return [escolhidas[k] for k in sorted(escolhidas)]


def _acao_local(d, cfg, selecao_lida=None):
    import radai_lung_4d
    import radai_lung_itv
    acao = d.get("acao")
    if acao in ("contornos", "associar", "nomear", "montar"):

        r, ids = _resultado(d.get("ficha"), d.get("grupo")), _selecao(d.get("ficha"))["ids"]
        if _estado()["ativo"]:
            raise L.Explicado("Espere a busca terminar ou cancele.")
        if acao == "contornos":
            fases = [r.series[k] for k in d.get("ids") or () if k in r.series]
            if not fases:
                raise L.Explicado("Marque de 1 a 20 fases da respiração.")
            _contornos_prontos(r, fases, [s for s in ids.values() if s["_lung_grupo"] == d["grupo"] and s["_lung_id"] not in r.series],
                               d.get("arquivos") if isinstance(d.get("arquivos"), dict) else {})
        elif acao == "associar":
            r.associar(d.get("fase"), d.get("componente"), d.get("destino") or "", d.get("em_diante") is True, d.get("trocar") is True)
        elif acao == "nomear":
            r.nomear(d.get("nodulo"), d.get("nome") or "")
        else:
            if d.get("alvo") not in ids:
                raise L.Explicado("Escolha a série de referência que vai receber o ITV.")
            r.montar(d.get("nodulo"), set(d.get("fases") or ()), d.get("margem"), ids[d["alvo"]])
        return r.resumo()
    if acao == "fechar":
        with _TRAVA:
            if d.get("ficha") and d["ficha"] == _SELECAO.get("ficha"):
                if _vale_guardar():

                    for cine in _SELECAO["cines"].values():
                        if cine:
                            cine.fechar()
                else:
                    _soltar_selecao()
        return {"ok": True}
    if acao == "retomar":
        with _TRAVA:
            if not _vale_guardar() or _SELECAO["modo"] != d.get("modo"):
                return {}
            _SELECAO["ate"] = time.monotonic() + GUARDAR_S
            return dict(_SELECAO["abertura"], ativo=_ESTADO["ativo"], pendente=any(r.pendente() for r in _SELECAO["resultados"].values()))
    if acao == "abrir_pasta":
        gravado = _estado().get("gravado") or {}
        if gravado.get("ficha") != d.get("ficha") or not os.path.isdir(gravado["pasta"]):
            raise L.Explicado("A pasta não está disponível.")
        import subprocess
        subprocess.Popen(["explorer.exe", gravado["pasta"]])
        return {"ok": True}
    if acao == "parar":
        if _estado()["ativo"]:
            _FIM.set()
            _estado(parando=True, mensagem="Cancelando…", mensagem_molde="", mensagem_valores=[])
        return _estado()
    if acao == "carregar":
        pasta, series = selecao_lida if selecao_lida is not None else _series_da_escolha(d, cfg)
        if not series:
            if any(isinstance(x, dict) and x.get("arquivo_unico") for x in d.get("series") or ()):
                import radai_multiquadro
                raise ValueError(radai_multiquadro.FRASE_ABRIR)
            raise L.Explicado("Nenhuma TC axial com cortes suficientes nesta pasta. Abra a pasta que tem as imagens do exame.")
        ids, grupos = {}, {}
        with _TRAVA:
            if _ESTADO["ativo"]:
                raise ValueError("Aguarde a execução em andamento.")
            _soltar_selecao()
            ficha = secrets.token_urlsafe(18)
            for s in series:
                id_ = secrets.token_urlsafe(9)
                ids[id_] = s
                grupo = grupos.setdefault((s.get("pid"), s.get("estudo")), len(grupos) + 1)
                s["_lung_id"] = id_
                s["_lung_grupo"] = grupo
            estudos, cines, resultados = [], {}, {}
            for grupo in dict.fromkeys(s["_lung_grupo"] for s in series):
                dele, avisos, cine = [s for s in series if s["_lung_grupo"] == grupo], [], None
                if d.get("modo") == "4d":
                    dele, avisos = radai_lung_4d.organizar(dele, L.MAX_FASES)
                    ids.update((s["_lung_id"], s) for s in dele)
                    cine = _cine_do_estudo(dele)
                    if cine:
                        resultados[grupo] = radai_lung_itv.Resultado(_das_fases(dele))
                        ao_lado = L._ao_lado_do_zip(dele[0]["pasta"])
                        if ao_lado:
                            avisos.append(["O exame veio de um .zip. O ITV será gravado na pasta %s, criada ao lado dele. Para guardar também o "
                                           "contorno de cada fase, marque essa opção ao gravar.", [ao_lado.name]])
                cines[grupo] = cine
                estudos.append({"grupo": grupo, "avisos": avisos, "cine": cine and dict(cine.descrever(), series=list(cine.series)), "series": dele,
                                "paciente": dele[0].get("pid") or "", "data": dele[0].get("data_do_estudo") or ""})
            _SELECAO.update(ficha=ficha, pasta=pasta, ids=ids, cines=cines, resultados=resultados, modo=d.get("modo"),
                            ate=time.monotonic() + GUARDAR_S)
        abertura = {"ficha": ficha, "estudos": [{k: e[k] for k in ("grupo", "avisos", "cine", "paciente", "data")} for e in estudos], "series": [
            {"id": s["_lung_id"], "grupo": s["_lung_grupo"], "numero": s.get("numero"),
             "cortes": s["cortes"], "descricao": s.get("desc"), "fase": s.get("fase_respiratoria"),
             "papel": s.get("papel"), "marcada": s.get("marcada", False), "nota": s.get("nota"), "problema": s.get("problema"),
             "regular": s.get("regular", False), "passo_mm": s.get("passo_mm"),
             "rotulo": None if s.get("fase_respiratoria") is None else radai_lung_4d.rotulo_da_fase(s), "no_cine": s.get("no_cine", False),
             "contornos": [{k: c.get(k) for k in ("nomes", "nodulos", "rotulo", "quando", "da_suite")} for c in s.get("contornos") or ()]}
            for e in estudos for s in e["series"]]}
        with _TRAVA:
            if _SELECAO.get("ficha") == ficha:
                _SELECAO["abertura"] = abertura
        return abertura
    if acao not in ("uma", "4d", "exportar") or d.get("confirmado") is not True:
        raise ValueError("Confirme o pedido na tela para prosseguir.")
    with _TRAVA:
        if _ESTADO["ativo"]:
            raise ValueError("Aguarde a execução em andamento.")
        if acao == "exportar":
            r = _resultado(d.get("ficha"), d.get("grupo"))
            selecao = {"entrega": r.entrega(d.get("com_as_fases") is True), "resultado": r, "revisao": r.revisao, "ficha": d["ficha"]}
        else:
            if not _SELECAO or d.get("ficha") != _SELECAO["ficha"] or time.monotonic() > _SELECAO["ate"]:
                raise ValueError("Carregue as séries novamente.")
            ids = d.get("ids")
            catalogo = _SELECAO["ids"]
            if (not isinstance(ids, list) or not all(isinstance(k, str) and k in catalogo for k in ids)
                    or len(set(ids)) != len(ids)):
                raise ValueError("Seleção de séries inválida.")
            protocolo, esforco = L.opcoes_study(d.get("protocolo"), d.get("esforco"), acao == "4d")
            series = [catalogo[k] for k in ids]
            selecao = {"series": series, "protocolo": protocolo, "esforco": esforco}
            if acao == "uma":
                if len(series) != 1:
                    raise ValueError("Selecione exatamente uma série.")
            else:
                sbrt = catalogo.get(d.get("sbrt"))
                if not 1 <= len(series) <= L.MAX_FASES or len({s["_lung_grupo"] for s in series}) != 1:
                    raise L.Explicado("Marque de 1 a 20 fases da respiração.")
                selecao.update(series=sorted(series, key=radai_lung_4d.momento), sbrt=sbrt and sbrt["uid"],
                               refazer=d.get("refazer") is True, adicionais=[sbrt] if sbrt else [], resultado=_resultado(d["ficha"], series[0]["_lung_grupo"]))
        _FIM.clear()
        _estado(ativo=True, parando=False, modo=acao, gravado=None, feitas=0, total=len(selecao.get("series", ())), achados=0, falhas=0,
                erro="", erro_molde="", erro_valores=[], mensagem="Aguardando a fila local.", mensagem_molde="", mensagem_valores=[])
        threading.Thread(target=_trabalho, args=(acao, selecao, cfg),
                         daemon=True, name="radai-lung").start()
        return _estado()


PAGINA = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>@TITULO@ · Local Suite</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:var(--bg-0,#060d1a);color:var(--text,#e6edf7);font:15px/1.55 Inter,system-ui,sans-serif}
main.lung-page{width:min(1000px,calc(100% - 32px));margin:48px auto;padding-bottom:48px}
a{color:var(--accent,#82b9ff)} h1{font-size:clamp(26px,5vw,44px);line-height:1.12;margin:12px 0}
.lung-page>fieldset,.lung-page>section{border:1px solid var(--line,#344256);padding:20px;margin:16px 0;border-radius:12px}
legend,label,strong{font-weight:600} p{margin:8px 0}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0}
.lung-ajuda{display:flex;justify-content:flex-end}
.lung-aba{margin:0 0 12px;max-width:72ch;color:var(--text-dim,#a9b8cc)}
.lung-nota{display:block;font-size:13px;line-height:1.45;color:var(--text-dim,#a9b8cc)}
.lung-nota.aviso,#avisos p{color:var(--aviso,#efbb56)}
#avisos p{margin:0 0 6px}
input[type=text]{flex:1;min-width:200px}
input,select,button{font:inherit;padding:8px 12px;color:inherit;background:var(--panel,#101c2d);border:1px solid var(--line,#46566d);border-radius:8px}
button{cursor:pointer;font-weight:600}
button.primary{background:var(--accent,#82b9ff);color:var(--bg-0,#060d1a)}
button:disabled{opacity:.45;cursor:default}
table{width:100%;border-collapse:collapse} td,th{text-align:left;padding:7px 5px;border-bottom:1px solid var(--line,#344256)}
.note{border-left:3px solid var(--accent,#82b9ff);padding-left:12px}
#erro{color:var(--warn,#efbb56)} [hidden]{display:none!important}
@CSS@</style></head><body><main class="lung-page">
@CABECA@
<p id="intro"></p>
@CARTAO@
<p id="erro" role="alert"></p>
@CORPO@
</main>@POPUP@
<script>
'use strict';
const get=id=>document.getElementById(id), modo='@MODO@', quatro=modo==='4d', tela={};
let esforco='@ESFORCO@';
let dados=[], estudos=[], ficha='', ativo=false, viu=!quatro, carregando=false, msgLocal='', guardado=null;
texto(get('intro'),@INTRO@);
window.addEventListener('radai-esforco-caso',ev=>{esforco=ev.detail.valor;});
function texto(e,key,values){
 e.setAttribute('data-radai-frase','');
 const value=window.uiMolde?uiMolde(key,values||[]):key;
 if(window.uiTexto)uiTexto(e,value);else e.textContent=value;
 // GUARDA: traduzir percorre a página inteira; numa tela que pinta dezenas de textos de uma vez, uma passada só basta.
 if(!texto.marcado){texto.marcado=true;queueMicrotask(()=>{texto.marcado=false;if(window.radaiRetraduzir)window.radaiRetraduzir();});}
}
function molde(key,values){return window.uiMolde?uiMolde(key,values):key;}
function dito(m,valores){return molde(m,(valores||[]).map(v=>molde(v,[])));}
function erro(e){
 msgLocal=e?(e.molde?dito(e.molde,e.valores):e.message||String(e)):'';texto(get('erro'),msgLocal);
}
async function pedir(d,signal){
 const r=await fetch('/api/lung/acao',{method:'POST',signal,headers:{'Content-Type':'application/json'},body:JSON.stringify(d)});
 const j=await r.json(); if(!r.ok || j.erro) throw Object.assign(Error(j.erro||'O programa não aceitou o pedido.'),{molde:j.erro_molde,valores:j.erro_valores});return j;
}
function el(tag,t){const e=document.createElement(tag);if(t!=null)e.textContent=t;return e;}
function habilitar(){get('lung_cartao').disabled=ativo||carregando;tela.habilitar();}
get('grupo').onchange=()=>tela.render();
function mensagemEscolha(texto){
 const msg=get('lung_escolha_msg');
 if(window.uiTexto) window.uiTexto(msg,texto); else msg.textContent=texto;
}
function limparSelecao(){
 ficha='';dados=[];estudos=[];viu=!quatro;guardado=null;get('series').replaceChildren();get('selecao').hidden=true;tela.limpar();
 if(window.uiCartaoRotulo) window.uiCartaoRotulo('lung_cartao','nenhuma série aberta',true);
 habilitar();
}
let leituraSerie=null;
function cancelarLeituraSerie(){if(leituraSerie) leituraSerie.abort();}
window.addEventListener('pagehide',()=>{
 cancelarLeituraSerie();
 if(ficha){
  const body=JSON.stringify({acao:'fechar',ficha});
  if(navigator.sendBeacon)navigator.sendBeacon('/api/lung/acao',new Blob([body],{type:'application/json'}));
  else fetch('/api/lung/acao',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json'},body}).catch(()=>{});
 }
});
function abrir(r){
 dados=r.series;estudos=r.estudos||[];ficha=r.ficha;guardado=null;
 get('grupo').replaceChildren(...[...new Set(dados.map(s=>s.grupo))].map(g=>{
  const e=estudos.find(x=>x.grupo===g)||{},d=/^\d{8}$/.test(e.data||'')&&new Date(+e.data.slice(0,4),e.data.slice(4,6)-1,+e.data.slice(6));
  const op=el('option',[molde('Estudo %s',[g]),e.paciente,d&&d.toLocaleDateString(document.documentElement.lang||'pt-BR')].filter(Boolean).join(' · '));op.value=g;return op;}));
 get('selecao').hidden=false;tela.render();
 if(window.uiCartaoRotulo){
  const descricao=!quatro&&dados.length===1&&dados[0].descricao;
  const resumo=quatro&&estudos.some(e=>e.cine)?'Fases do estudo carregadas':(dados.length===1?'Série carregada':'Séries da pasta carregadas');
  window.uiCartaoRotulo('lung_cartao',descricao||resumo,!descricao);
 }
}
/* Quem recarrega a página ou volta a ela encontra a busca em curso, ou a oferta de continuar o exame que ficou aberto. */
async function retomar(){
 if(!quatro||ficha)return;
 try{const r=await pedir({acao:'retomar',modo});if(!r.ficha||ficha||carregando)return;
  if(r.ativo){abrir(r);viu=true;atualizar();}else{guardado=r;get('retomar').hidden=false;}}catch(e){erro(e);}
}
async function carregar(origem){
 if(ativo||carregando) return;
 if(tela.podeTrocar&&!await tela.podeTrocar()){mensagemEscolha('');return;}
 const ctl=leituraSerie=new AbortController();
 carregando=true;limparSelecao();erro('');
 mensagemEscolha('Procurando séries de TC…');
 try{
  const r=await pedir({acao:'carregar',modo,...origem},ctl.signal);
  if(ctl.signal.aborted)return;
  abrir(r);
  mensagemEscolha('');
  if(window.uiPopupSerie) window.uiPopupSerie('lung_escolha').fechar();
 }catch(e){
  if(!ctl.signal.aborted){erro(e);mensagemEscolha(msgLocal);}
 }finally{
  leituraSerie=null;carregando=false;habilitar();
 }
}
let seletorComum;
window.varrer=()=>{
 seletorComum.pasta(get('pasta').value);get('pasta').value='';
 window.uiPopupSerie('lung_escolha').fechar();seletorComum.abrir(get('lung_cartao'));seletorComum.varrer();
};
document.addEventListener('DOMContentLoaded',()=>{
 window.uiPopupSerie('lung_escolha',{aoFechar:cancelarLeituraSerie});
 seletorComum=window.uiCarregarImagens('lung_add',{uso:'lote',chave:'lung_add',aoFechar:cancelarLeituraSerie,
  aoFim:(linhas,d,contexto)=>{if(d.final&&!d.parado){
   carregar({series:linhas,raiz:contexto.pasta}).then(()=>seletorComum.fechar());}},aoErro:m=>erro(m)});
});
document.addEventListener('DOMContentLoaded',()=>{
 if(window.uiTabelaAcervo){
  window.uiTabelaAcervo('lung_acervo',{
   filtro:linha=>!linha.modalidade||String(linha.modalidade).toUpperCase()==='CT',
   aoAbrir:linha=>{
    if(linha&&linha.bilhete) carregar({bilhete:linha.bilhete});
   }
  });
 }
});
async function executar(d, frase, valores, fala, sim, itens){
 erro('');
 if(!await new Promise(r=>window.uiConfirmar({fala,sim,valores,itens,titulo:quatro?'4D CT & ITV':'Contorno de Nódulo Pulmonar',
  corpo:molde(frase,valores||[]),aoSim:()=>r(true),aoNao:()=>r(false)})))return;
 try{viu=true;await pedir({...d,confirmado:true});await atualizar();}catch(e){erro(e);}
}
get('parar').onclick=async()=>{try{await pedir({acao:'parar'});await atualizar();}catch(e){erro(e);}};
let estadoCtl=null,tempoEstado=null;
async function atualizar(){
 if(document.hidden||estadoCtl)return;
 const ctl=estadoCtl=new AbortController();
 clearTimeout(tempoEstado);
 try{const d=await (await fetch('/api/lung/estado',{cache:'no-store',signal:ctl.signal})).json();if(ctl.signal.aborted)return;const antes=ativo;ativo=!!d.ativo;
  // No 4D o resultado vive com o exame aberto: o fim de uma busca anterior não fala do exame que acabou de abrir.
  viu=viu||ativo;if(!viu)Object.assign(d,{mensagem:'',mensagem_molde:'',erro:'',gravado:null});
  texto(get(quatro&&d.modo==='exportar'?'statusGravar':'status'),d.mensagem_molde?dito(d.mensagem_molde,d.mensagem_valores):d.mensagem||'');
  if(!msgLocal)texto(get('erro'),d.erro?dito(d.erro_molde||d.erro,d.erro_valores):'');
  get('parar').hidden=!ativo;get('parar').disabled=!!d.parando;
  habilitar();tela.estado(d);if(antes&&!ativo)tela.fim();
 }catch(_){}finally{
  if(estadoCtl===ctl)estadoCtl=null;
  if(!ctl.signal.aborted&&!document.hidden&&ativo)tempoEstado=setTimeout(atualizar,1500);
 }
}
function pausarLung(){clearTimeout(tempoEstado);if(estadoCtl)estadoCtl.abort();estadoCtl=null;}
document.addEventListener('visibilitychange',()=>{if(document.hidden)pausarLung();else atualizar();});
window.addEventListener('pagehide',pausarLung);
window.addEventListener('pageshow',e=>{if(e.persisted){limparSelecao();atualizar();retomar();}});
@JS@
atualizar();retomar();
</script></body></html>"""



CORPO = """<section id="selecao" hidden>
<select id="grupo" hidden></select>
<table><thead><tr><th data-radai-frase>Incluir</th><th data-radai-frase>Série</th><th data-radai-frase>Cortes</th></tr></thead><tbody id="series"></tbody></table>
</section>
<section aria-label="Execução">
<div class="row"><label for="protocolo" data-radai-frase>Protocolo</label>
<select id="protocolo"><option value="nodulos" data-radai-frase>Somente nódulos</option>
<option value="torax_mama" data-radai-frase>Tórax / Mama</option><option value="sbrt_pulmao" data-radai-frase>SBRT de tórax</option></select></div>
<div id="esforco" hidden></div>
<p class="note" data-radai-frase>@AVISO@</p>
<p data-radai-frase>Os resultados exigem revisão médica. A ausência de contorno não exclui nódulos.</p>
<div class="row"><button id="rodar" class="ui-bt pri" type="button" data-radai-frase disabled>Processar a série selecionada</button>
<button id="parar" type="button" data-radai-frase>Encerrar depois da série</button></div>
<p id="status" role="status" aria-live="polite"></p>
</section>"""

JS = """function ajustarEsforco(){
 const cont=get('esforco');cont.hidden=get('protocolo').value==='nodulos';
 if(!cont.hidden && !cont.firstChild && window.radaiMiniEsforco) cont.innerHTML=window.radaiMiniEsforco(0,esforco);
}
get('protocolo').addEventListener('change',ajustarEsforco);
document.addEventListener('DOMContentLoaded',ajustarEsforco);
const campos=()=>({ids:[...get('series').querySelectorAll('[name=incluir]:checked')].map(x=>x.value),protocolo:get('protocolo').value,esforco});
tela.habilitar=()=>{
 get('protocolo').disabled=ativo||carregando;get('esforco').inert=ativo||carregando;
 get('rodar').disabled=ativo||carregando||!ficha||campos().ids.length!==1;
};
tela.limpar=tela.estado=tela.fim=()=>{};
tela.render=()=>{
 get('series').replaceChildren(...dados.map((s,i)=>{
  const linha=el('tr'),c=el('td'),incluir=el('input'),nome=s.descricao||molde('Série %s',[s.numero||i+1]);
  incluir.type='radio';incluir.name='incluir';incluir.checked=i===0;incluir.value=s.id;incluir.onchange=habilitar;
  incluir.setAttribute('aria-label',molde('Incluir %s',[nome]));c.append(incluir);linha.append(c,el('td',nome),el('td',s.cortes));return linha;
 }));habilitar();
};
get('rodar').onclick=()=>executar({acao:'uma',ficha,...campos()},
 get('protocolo').value==='nodulos'?'Rodar somente a tarefa de nódulos nesta série?':'Processar a série com o protocolo selecionado?');"""
