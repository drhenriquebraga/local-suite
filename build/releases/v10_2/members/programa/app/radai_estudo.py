# -*- coding: utf-8 -*-
"""Rotas do Estudo de caso: a lista da estação, abrir, malhas, capa, projeção e exportar.

O caso aberto é uma sessão do editor que só mostra (`radai_contour_edit.Session.leitura`); os planos, os contornos e o
coração saem pelas rotas do editor. Aqui nenhuma resposta traz caminho de pasta.
"""
import base64
import copy
import errno
import io
import logging
import os
import secrets
import threading

import numpy as np

import radai_contour_edit as core
import radai_estudo_formato as F
from radai_dicom import nome_de_pessoa

PREFIXO = "/api/estudo"
LAJE_MM = (1., 120.)
CAPA_BYTES, CAPA_LADO, CAPA_PIXELS = 1024 ** 2, 640, 4096 ** 2
DENSIDADE, PARTES = "densidade:", 64
# GUARDA: somada às estruturas do estudo, a superfície inteira passaria do limite de triângulos da cena.
TETOS_JUNTO = dict(osso=200000, pele=80000)
_MONTANDO, _TRAVA, _UMA, _EXPORTANDO = {}, threading.Lock(), threading.Lock(), threading.Lock()


def _anotar(o_que, erro):
    # GUARDA: o texto do erro de disco traz a pasta, que pode ter o nome do paciente; no registro vai só o tipo.
    logging.getLogger(__name__).warning("%s (%s).", o_que, type(erro).__name__)


def regioes_do_caso(anotadas, estruturas):
    """As regiões que o estudo reconheceu, de cima para baixo. O marco de cada uma e o piso em cm³ são os do motor."""
    import engine
    from radai_modes import ROTULO_REGIAO
    volume = {}
    for e in estruturas:
        volume[e["chave"]] = volume.get(e["chave"], 0) + e["volume_ml"]
    for lado in ("left", "right"):
        volume.setdefault("lung_" + lado, sum(v for c, v in volume.items() if c.startswith("lung_") and "_lobe_" in c and c.endswith(lado)))
    tem = set(anotadas) | {regiao for regiao, marcos, piso in engine.MARCOS_DE_REGIAO
                           if regiao != "cabeca_pescoco" and sum(volume.get(m, 0) for m in marcos) >= piso}
    pescoco = (all(volume.get(c, 0) >= engine.VOLUME_MINIMO_VERTEBRA_CERVICAL_CM3 for c in engine.VERTEBRAS_DO_PESCOCO)
               and volume.get("mandible", 0) >= engine.VOLUME_MINIMO_DA_MANDIBULA_CM3)
    if pescoco:
        tem.add("cabeca_pescoco")
    elif "cabeca_pescoco" not in tem and volume.get("brain", 0) >= dict((r, p) for r, _m, p in engine.MARCOS_DE_REGIAO)["cabeca_pescoco"]:
        tem.add("cranio")
    return [r for r in ROTULO_REGIAO if r in tem]


def _serie(b):
    import radai_thumbnail
    pasta, uid = radai_thumbnail.resolver(b)
    if not pasta or not uid:
        core.fail("INVALID_TICKET", "A seleção expirou. Escolha a série novamente.")
    return str(pasta), str(uid)


def _capa(pasta, uid):
    raiz = F.base(pasta, uid)
    return os.path.join(raiz, F._atual(raiz)["conjunto"], "capa.png")




def casos(limite=200, parar=None):
    """Os estudos do índice da estação, do mais novo ao mais velho, sem abrir pasta nenhuma; `caso` completa cada cartão."""
    import radai_estudo_indice
    import radai_thumbnail
    fora = []
    for reg in radai_estudo_indice.listar(limite, parar):
        fora.append(dict(b=radai_thumbnail.bilhete(reg["pasta"], reg["uid"]), id=reg.get("pid") or "", data=reg.get("date") or "",
                         **{k: reg.get(k) for k in ("quando", "modalidade", "regioes", "modos", "estruturas", "cortes")}))
    return dict(casos=fora)


def caso(b, parar=None):
    """O que o cartão mostra além do índice: Paciente e ID lidos das imagens, os modos, a capa e se o caso abre."""
    import pydicom
    import radai_rt
    pasta, uid = _serie(b)
    fora = dict(b=b, situacao="", texto="", capa=False)
    sumiu = core.folder_gone(pasta)
    if sumiu:
        return dict(fora, situacao=sumiu.code, texto=str(sumiu))
    imagem = radai_rt.fatias_da_serie(pasta, uid, primeira=True, parar=parar)
    if imagem:
        h = pydicom.dcmread(imagem[0], stop_before_pixels=True, force=True, specific_tags=[
            "PatientName", "PatientID", "StudyDescription", "SeriesDescription", "StudyDate", "Modality"])
        fora.update({k: str(h.get(tag, "")) for k, tag in (
            ("paciente", "PatientName"), ("id", "PatientID"), ("exame", "StudyDescription"), ("serie", "SeriesDescription"),
            ("data", "StudyDate"), ("modalidade", "Modality"))})
        fora["paciente"] = nome_de_pessoa(fora["paciente"])
    try:
        if not imagem:
            raise F.Recusa("SEM_IMAGENS")
        capa, texto = _capa(pasta, uid), F.resumo(pasta, uid, tabela=True)
        arquivos = set(os.listdir(os.path.dirname(capa))) if texto else ()
        if not texto or any(F._nome_da_camada(n, texto["camadas"]) + ".nii.gz" not in arquivos for n in range(1, texto["camadas"] + 1)):
            raise F.Recusa("INCOMPLETO")
        fora.update({k: texto[k] for k in ("cortes", "modos", "gravado")}, capa=os.path.isfile(capa),
                    regioes=regioes_do_caso(texto["regioes"], texto["estruturas"]))
    except F.Recusa as recusa:
        fora.update(situacao=recusa.codigo, texto=str(recusa))
    return fora




def _coracao(estudo):
    """[(chave, cor)] do arquivo do coração, com o prefixo dos modos; vazio quando o caso não tem ou o arquivo não abre."""
    import gzip
    import json
    import radai_estudo_cardiaco as cardiaco
    from radai_estudo_modos import CORACAO, LINHA_DA
    if not estudo.coracao:
        return []
    try:
        bruto = gzip.decompress(estudo.ler_coracao())
        texto = json.loads(bruto[360:352 + int.from_bytes(bruto[352:356], "little")].rstrip(b"\0"))
        cores = {k: c for _r, k, _f, c in cardiaco.ESTRUTURAS}
        fora = [(CORACAO + e["chave"], cores[e["chave"]]) for e in texto["estruturas"] if e["chave"] in cores]
        return fora + ([(LINHA_DA, cardiaco.COR_DA_LINHA)] if len(texto["linha_da"]["pontos"]) > 1 else [])
    except (OSError, ValueError, *F._DANOS) as erro:
        _anotar("Coração do estudo não aberto", erro)
        return []


def da_tela(session, idioma="pt-BR"):
    """Modos, grupos e nomes do caso, já por número de estrutura.

    A câmara tem o id `coracao:<chave>` e a casca do hemisfério tem o próprio nome; as duas só existem no 3D."""
    import radai_estudo_export
    import radai_estudo_modos as modos
    from radai_config import nome_anatomico
    from radai_names import canonico
    estudo, itens = session.estudo, {i: roi["estudo"] for i, roi in session.rois.items()}
    chave = {i: e["chave"] for i, e in itens.items()}
    camaras = _coracao(estudo)
    chave.update((c, c) for c, _cor in camaras)
    cascas = [(casca, next(e["cor"] for e in itens.values() if e["chave"] in partes))
              for casca, partes in F.CASCAS.items() if any(e["chave"] in partes for e in itens.values())]
    chave.update((c, c) for c, _cor in cascas)
    donos = {}
    for i, c in chave.items():
        donos.setdefault(c, []).append(i)
    regras = modos.regras(donos)
    so_no_3d = {c for c, _cor in cascas}
    for m in regras["modos"]:
        m["opacidades"] = {i: v for c, v in m["opacidades"].items() for i in donos[c]}
        m["camera"]["foco"] = [i for c in m["camera"]["foco"] for i in donos[c]]
    grupos = [dict(codigo=g["codigo"], nome=g["nome"], estruturas=[i for c in g["chaves"] if c not in so_no_3d for i in donos[c]])
              for g in regras["grupos"]]
    por_chave = {e["chave"]: i for i, e in itens.items()}
    raiz = {i: c[len(modos.CORACAO):] if c.startswith(modos.CORACAO) else c for i, c in chave.items()}
    return dict(
        abre=regras["abre"], modos=regras["modos"], grupos=[g for g in grupos if g["estruturas"]],

        nomes={i: nome_anatomico(canonico(c), idioma) or itens.get(i, {}).get("nome", "") for i, c in raiz.items()},
        so_ver=[dict(id=c, cor=list(cor)) for c, cor in camaras + cascas], densidade=_densidades(session),

        juntas={por_chave[a]: [por_chave[b]] for a, b in radai_estudo_export.PRV.items() if a in por_chave and b in por_chave},
        capa=os.path.isfile(os.path.join(estudo.pasta, "capa.png")),
        regioes=regioes_do_caso(estudo.texto["regioes"], estudo.estruturas),
        **{k: estudo.texto[k] for k in ("faltou", "gravado", "modalidade")})


def _modalidade(session):
    return str(session.geo["headers"][0].get("Modality", "")).upper()


def _densidades(session):
    """As superfícies que saem da densidade da própria TC, com ou sem segmentação."""
    import radai_recon3d as recon
    # GUARDA: o limiar é de Hounsfield; em RM ele não quer dizer nada.
    if _modalidade(session) != "CT":
        return []
    return [dict(id=DENSIDADE + c, cor=list(recon.CORES_3D[c]), opacidade=recon.OPACIDADE_CAMADA[c]) for c in ("osso", "pele")]


def _do_exame(session):
    """O mesmo que `da_tela`, para a série que ainda não tem estudo: os planos e, em TC, osso e pele pela densidade."""
    from radai_estudo_modos import MODOS
    modo, densidade = MODOS[0], _densidades(session)
    lao, cra = modo["camera"]
    return dict(sem_estudo=True, abre=modo["codigo"], grupos=[], nomes={}, so_ver=[], juntas={}, capa=True, densidade=densidade,
                regioes=[], faltou=[], gravado="", modalidade=_modalidade(session), modos=[dict(
                    codigo=modo["codigo"], nome=modo["nome"], tem=True, falta="", recuo=modo["recuo"], borda=False,
                    opacidades={d["id"]: d["opacidade"] for d in densidade}, camera=dict(lao=lao, cra=cra, foco=[]))])


def abrir(b, idioma="pt-BR", exame=False):
    estado = core.open_session(b, "exame" if exame else "estudo")
    try:
        session = core.get_session(estado["session"], "estudo")
        return dict(estado, estudo=_do_exame(session) if exame else da_tela(session, idioma))
    except BaseException:
        core.close_session(estado["session"])
        raise




def _montar(session, trabalho):
    # GUARDA: gravar_malhas relê as camadas e mexe na tabela; a cópia deixa a tela ler a dela sem esperar.
    estudo = copy.copy(session.estudo)
    estudo.estruturas = [dict(e) for e in estudo.estruturas]

    def conferir():
        if getattr(session, "closed", False):
            raise InterruptedError()
        trabalho["feitos"] += 1
    teste = os.path.join(estudo.pasta, "malhas.%s.parcial" % secrets.token_hex(4))
    try:
        with _UMA:
            # GUARDA: a montagem leva minutos num caso grande; a pasta que não deixa gravar tem de ser descoberta antes.
            try:
                F._escrever(teste, b"")
            finally:
                if os.path.exists(teste):
                    os.remove(teste)
            F.gravar_malhas(estudo, conferir)
        trabalho["pronto"] = True
    except InterruptedError:
        pass
    except F.Recusa as recusa:
        trabalho["erro"] = core.study_error(recusa, session.folder)
    except Exception as erro:
        _anotar("Malhas do estudo não gravadas", erro)
        trabalho["erro"] = core.folder_gone(session.folder) or core.EditError("MALHAS", "Não foi possível montar o 3D deste estudo.", 409)
    finally:
        with _TRAVA:
            _MONTANDO.pop(estudo.pasta, None)


def _do_estudo(session):
    if not session.estudo:
        core.fail("SEM_ESTUDO", "Este exame ainda não tem estudo.", 404)
    return session.estudo


def malhas(session, parar=None, camadas=True):
    """(arquivo aberto, None) quando `malhas.bin` serve; (None, andamento) enquanto ele é refeito em segundo plano.

    Sem `camadas`, o 3D sai antes de as camadas serem lidas; quem pede assim confere depois."""
    _do_estudo(session)
    for numero in list(session.rois) if camadas else ():
        if parar and parar():
            raise InterruptedError()
        # GUARDA: só com todas as camadas lidas se sabe se outro programa mudou uma máscara depois da malha.
        with session.lock:
            session.study_layer(numero)
    pasta = session.estudo.pasta
    with _TRAVA:
        trabalho = _MONTANDO.get(pasta)
    if trabalho is None:

        vista, session.montagem = getattr(session, "montagem", None), None
        alvo = F.malhas_prontas(session.estudo)
        if alvo:
            return F._insistir(open, alvo, "rb"), None
        if vista and vista["erro"]:
            raise vista["erro"]
        if vista and vista["pronto"]:
            # GUARDA: a malha nova saiu de uma máscara que outro programa salvou depois de esta sessão lê-la; montar de novo não acabaria.
            raise core.study_error(F.Recusa("TROCADO"), session.folder)
        with _TRAVA:
            trabalho = _MONTANDO.get(pasta)
            if trabalho is None:
                trabalho = _MONTANDO[pasta] = dict(feitos=0, total=session.estudo.camadas + len(session.rois), erro=None, pronto=False)
                threading.Thread(target=_montar, args=(session, trabalho), daemon=True).start()
    session.montagem = trabalho
    return None, dict(estado="montando", feito=round(min(.99, trabalho["feitos"] / trabalho["total"]), 2))


def lista(session, camadas, parar=None):
    """O que há em `malhas.bin`, para a tela pedir primeiro o que está à vista; ou o andamento da montagem."""
    arquivo, andamento = malhas(session, parar, camadas)
    if arquivo is None:
        return andamento
    with arquivo:
        texto = F.lista_das_malhas(arquivo.name)
    return dict(soma=texto["soma"], conjunto=texto["conjunto"], sem_malha=texto["sem_malha"], itens=[
        {k: i[k] for k in ("chave", "nome", "camada", "rotulo", "mascara_lida", "nv", "nt", "min", "max")} for i in texto["itens"]])


def partes(session, soma, quais):
    """Vértices e triângulos das estruturas pedidas, pela posição na lista que a tela recebeu."""
    alvo = os.path.join(_do_estudo(session).pasta, "malhas.bin")
    try:
        texto = F.lista_das_malhas(alvo)
        mudou = texto["soma"] != soma
        if not mudou:
            if not 0 < len(quais) <= PARTES or not all(0 <= n < len(texto["itens"]) for n in quais):
                raise core.EditError("INVALID_INPUT", "Solicitação inválida.")
            return F.partes_das_malhas(alvo, texto, quais)
    except core.EditError:
        raise
    except (OSError, ValueError, *F._DANOS):
        pass
    # GUARDA: outra tela pode ter remontado o 3D entre a lista e a parte; quem pediu recomeça pela lista.
    core.fail("MALHAS_NOVAS", "O 3D deste estudo foi montado de novo.", 409)


def densidade(session, camada):
    """Osso ou pele pela densidade da TC, com a conta das Reconstruções 3D: quantidades, vértices em mm e triângulos."""
    import radai_recon3d as recon
    if DENSIDADE + str(camada) not in [d["id"] for d in _densidades(session)]:
        core.fail("INVALID_INPUT", "Solicitação inválida.")
    with session.lock:
        prontas = session.__dict__.setdefault("densidades", {})
        if camada not in prontas:
            geo = session.geo
            v, f, _info = recon.malha_da_camada(geo["volume"], geo["spacing"], geo["origin"], geo["direction"], camada,
                                                 TETOS_JUNTO[camada] if session.estudo else None)
            prontas[camada] = (np.array([len(v), len(f)], "<u4").tobytes() + np.asarray(v, "<f4").tobytes()
                               + np.asarray(f, "<u4").tobytes())
        return prontas[camada]




def gravar_capa(session, png):
    """Regrava a imagem recebida, sem nada do que ela trazia junto. Falta de permissão não é erro: a capa é descartável."""
    from PIL import Image
    try:
        bruto = base64.b64decode(png, validate=True)
        if len(bruto) > CAPA_BYTES:
            core.fail("PAYLOAD_LIMIT", "Imagem grande demais.", 413)
        imagem = Image.open(io.BytesIO(bruto), formats=("PNG",))
        if imagem.width * imagem.height > CAPA_PIXELS:
            core.fail("PAYLOAD_LIMIT", "Imagem grande demais.", 413)
        imagem = imagem.convert("RGB")
    except core.EditError:
        raise
    except Exception:
        core.fail("INVALID_INPUT", "Imagem inválida.")
    imagem.thumbnail((CAPA_LADO, CAPA_LADO))
    # GUARDA: a cópia dos pontos deixa para trás texto, perfil e o que mais viesse no arquivo.
    limpa, dados = Image.fromarray(np.asarray(imagem)), io.BytesIO()
    limpa.save(dados, "PNG", optimize=True)
    alvo = os.path.join(_do_estudo(session).pasta, "capa.png")
    parcial = "%s.%s.parcial" % (alvo, secrets.token_hex(4))
    try:
        F._escrever(parcial, dados.getvalue())
        F._insistir(os.replace, parcial, alvo)
        return True
    except OSError as erro:
        _anotar("Capa do estudo não gravada", erro)
        return False
    finally:
        if os.path.exists(parcial):
            os.remove(parcial)


def projecao(session, modo, eixo, laje, pos, janela, parar=None):
    """MIP, MinIP ou média da laje, sobre o volume já aberto. A conta é a mesma da projeção das Reconstruções 3D."""
    import radai_recon3d as recon
    if modo not in ("mip", "minip", "media") or eixo not in (0, 1, 2) or not np.isfinite([laje, pos]).all():
        core.fail("INVALID_INPUT", "Solicitação inválida.")
    if janela != "auto" and janela not in recon.JANELAS:
        core.fail("INVALID_WINDOW", "Janela inválida.")
    grade, volume = session.display, session.geo["volume"]
    n = grade.shape[eixo]
    laje = float(np.clip(laje, *LAJE_MM))
    espessura = max(1, min(n, int(round(laje / grade.spacing[eixo]))))
    centro = int(round(float(np.clip(pos, 0., 1.)) * (n - 1)))
    inicio = max(0, centro - espessura // 2)
    fim = min(n, inicio + espessura)
    fora = -1024. if _modalidade(session) == "CT" else 0.
    junta = {"mip": np.maximum, "minip": np.minimum, "media": np.add}[modo]
    a = grade.sample(volume, eixo, inicio, order=1, fill=fora)
    # GUARDA: a soma de cortes em int16 estoura.
    a = a.astype(np.float32) if modo == "media" else a
    for i in range(inicio + 1, fim):
        if parar and parar():
            raise InterruptedError()
        junta(a, grade.sample(volume, eixo, i, order=1, fill=fora), out=a)
    if modo == "media":
        a /= fim - inicio
    a = recon.plano_para_a_tela(a, eixo, grade.spacing, ("sup", "post", "esq"))
    return recon.para_png(a, *(recon.JANELAS[janela] if janela != "auto" else (session.window["center"], session.window["width"])))


def _erro_de_disco(erro):
    codigo = getattr(erro, "errno", None)
    if codigo in (errno.EACCES, errno.EPERM, errno.EROFS):
        return core.EditError("SEM_PERMISSAO", "A pasta da série não permite gravar. Nada foi gravado.", 409)
    if codigo in (errno.ENOSPC, errno.EDQUOT):
        return core.EditError("DISCO_CHEIO", "O disco está cheio. Nada foi gravado.", 409)
    return core.EditError("EXPORTAR", "Não foi possível gravar o RTSTRUCT. Nada foi gravado.", 409)


def exportar(session, rois, parar=None):
    """Grava as estruturas pedidas, por número, num RTSTRUCT novo ao lado da série."""
    import radai_estudo_export
    from engine import EstruturasRecusadas
    _do_estudo(session)
    if not isinstance(rois, list) or not rois:
        core.fail("INVALID_INPUT", "Escolha uma estrutura.")
    if any(type(i) is not int or i not in session.rois for i in rois):
        core.fail("INVALID_ROI", "Estrutura não encontrada.")

    def conferir():
        if parar and parar():
            raise InterruptedError()
    # GUARDA: a gravação monta o RTSTRUCT inteiro na memória; duas ao mesmo tempo derrubariam a estação.
    if not _EXPORTANDO.acquire(blocking=False):
        core.fail("EXPORTANDO", "Já há uma exportação em andamento.", 409)
    try:
        itens = [session.rois[i]["estudo"] for i in rois]
        return radai_estudo_export.exportar(session.folder, session.geo["uid"], [(e["camada"], e["rotulo"]) for e in itens],
                                            session.estudo.conjunto, conferir=conferir)
    except F.Recusa as recusa:
        raise core.study_error(recusa, session.folder) from recusa
    except (InterruptedError, EstruturasRecusadas, core.EditError):
        raise
    except Exception as erro:
        _anotar("Exportação do estudo não gravada", erro)
        raise core.folder_gone(session.folder) or _erro_de_disco(erro) from None
    finally:
        _EXPORTANDO.release()




def montar(app, body, same_origin, error):
    """`body`, `same_origin` e `error` são os do editor: a mesma conferência de origem e a mesma forma de erro."""
    from fastapi import Request
    from fastapi.responses import JSONResponse, Response, StreamingResponse
    from starlette.concurrency import run_in_threadpool
    from radai_leitura_ativa import LeituraCancelada, executar
    SEM_GUARDAR = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}

    def erro(exc):
        from engine import EstruturasRecusadas
        if isinstance(exc, InterruptedError):
            return error(LeituraCancelada())
        if isinstance(exc, EstruturasRecusadas):
            return JSONResponse(dict(error="ESTRUTURAS_RECUSADAS", erro=str(exc),
                                     estruturas=[dict(nome=n, motivo=m) for n, m in exc.estruturas]), 409)
        if isinstance(exc, core.EditError):
            return error(exc)
        _anotar("Estudo de caso", exc)
        return error(core.EditError("ESTUDO", "Não foi possível concluir. Tente de novo.", 500))

    async def do_corpo(request, limite=64 * 1024):
        """O corpo do pedido e a sessão do estudo, com a chave e a revisão conferidas."""
        d = await body(request, limite)
        return d, await run_in_threadpool(aberta, d.get("s"), d)

    def numero(tipo, texto):
        try:
            return tipo(texto)
        except ValueError:
            core.fail("INVALID_INPUT", "Solicitação inválida.")

    def aberta(s, d=None):
        session = core.get_session(s, "estudo")
        if not session.leitura:
            core.fail("INVALID_OPERATION", "Operação inválida.")
        if d is not None:
            session.check(d.get("csrf"), d.get("revision"))
        return session

    @app.get(PREFIXO + "/casos")
    async def _casos(request: Request, limite: str = "200"):
        try:
            same_origin(request)
            return JSONResponse(await executar(request, casos, max(1, min(numero(int, limite), 1000))), headers=SEM_GUARDAR)
        except Exception as exc:
            return erro(exc)

    @app.get(PREFIXO + "/caso")
    async def _caso(request: Request, b: str = ""):
        try:
            same_origin(request)
            from radai_leitura_ativa import servidor_da_pasta
            return JSONResponse(await executar(request, caso, b, rede=servidor_da_pasta(_serie(b)[0])), headers=SEM_GUARDAR)
        except Exception as exc:
            return erro(exc)

    @app.post(PREFIXO + "/abrir")
    async def _abrir(request: Request):
        try:
            d = await body(request)
            idioma = d.get("idioma")
            return JSONResponse(await run_in_threadpool(abrir, d.get("b"), idioma if isinstance(idioma, str) else "pt-BR", d.get("exame") is True),
                                headers=SEM_GUARDAR)
        except Exception as exc:
            return erro(exc)

    @app.get(PREFIXO + "/malhas")
    async def _malhas(request: Request, s: str = ""):
        try:
            same_origin(request)
            arquivo, andamento = await executar(request, malhas, await run_in_threadpool(aberta, s))
            if arquivo is None:
                return JSONResponse(andamento, 202, headers=SEM_GUARDAR)

            def blocos():
                with arquivo:
                    while b := arquivo.read(1 << 20):
                        yield b
            return StreamingResponse(blocos(), media_type="application/octet-stream",
                                     headers=dict(SEM_GUARDAR, **{"Content-Length": str(os.fstat(arquivo.fileno()).st_size)}))
        except Exception as exc:
            return erro(exc)

    @app.get(PREFIXO + "/malhas/lista")
    async def _lista(request: Request, s: str = "", conferir: str = ""):
        try:
            same_origin(request)
            r = await executar(request, lista, await run_in_threadpool(aberta, s), conferir == "1")
            return JSONResponse(r, 202 if "estado" in r else 200, headers=SEM_GUARDAR)
        except Exception as exc:
            return erro(exc)

    @app.get(PREFIXO + "/malhas/partes")
    async def _partes(request: Request, s: str = "", soma: str = "", i: str = ""):
        try:
            same_origin(request)
            session, quais = await run_in_threadpool(aberta, s), [numero(int, n) for n in i.split(",")]
            return Response(await run_in_threadpool(partes, session, numero(int, soma), quais),
                            media_type="application/octet-stream", headers=SEM_GUARDAR)
        except Exception as exc:
            return erro(exc)

    @app.get(PREFIXO + "/densidade")
    async def _densidade(request: Request, s: str = "", camada: str = ""):
        try:
            same_origin(request)
            return Response(await run_in_threadpool(densidade, await run_in_threadpool(aberta, s), camada),
                            media_type="application/octet-stream", headers=SEM_GUARDAR)
        except Exception as exc:
            return erro(exc)

    @app.get(PREFIXO + "/capa")
    def _ler_capa(request: Request, b: str = ""):
        try:
            same_origin(request)
            with open(_capa(*_serie(b)), "rb") as f:
                return Response(f.read(), media_type="image/png", headers=SEM_GUARDAR)
        except (OSError, F.Recusa):
            return Response(status_code=404, headers=SEM_GUARDAR)
        except Exception as exc:
            return erro(exc)

    @app.post(PREFIXO + "/capa")
    async def _gravar_capa(request: Request):
        try:
            d, session = await do_corpo(request, 2 * CAPA_BYTES)
            return dict(gravada=await run_in_threadpool(gravar_capa, session, d.get("png")))
        except Exception as exc:
            return erro(exc)

    @app.get(PREFIXO + "/projecao")
    async def _projecao(request: Request, s: str = "", modo: str = "mip", eixo: str = "0", laje: str = "10", pos: str = "0.5",
                        janela: str = "auto"):
        try:
            same_origin(request)
            png = await executar(request, projecao, await run_in_threadpool(aberta, s), modo, numero(int, eixo), numero(float, laje),
                                 numero(float, pos), janela)
            return Response(png, media_type="image/png", headers=SEM_GUARDAR)
        except Exception as exc:
            return erro(exc)

    @app.post(PREFIXO + "/exportar")
    async def _exportar(request: Request):
        try:
            d, session = await do_corpo(request)
            return await executar(request, exportar, session, d.get("rois"))
        except Exception as exc:
            return erro(exc)

    @app.post(PREFIXO + "/pasta")
    async def _pasta(request: Request):
        try:
            _d, session = await do_corpo(request)
            sumiu = await run_in_threadpool(core.folder_gone, session.folder)
            if sumiu:
                raise sumiu
            await run_in_threadpool(os.startfile, str(session.folder))
            return dict(aberta=True)
        except Exception as exc:
            return erro(exc)
